# Bean Counter
# A way to generate reports from Pulze Render Manager jobs.

# ----------------
# Production Notes
# ----------------
# Duration times are stored as ms
# Timestamps are UNIX standard, but with 3 extra integers at the end??
# -- This seems to be ms, which is unsupported by the time library.  Off with their tails!
# I've profiled the Beans' memory footprint to be only 10MB/1000 JSON files, pretty good.
# ^^ This might be higher now, we've started storing a lot more data since then
#
# We will ultimately want to collect and cache data pertaining to:
# -- Rough amount of GHz Hrs spent on project (to be used in cost estimates)
# -- Ability to drill into a project's jobs, getting data on frame counts, avg frame times, est cost per job,
# ---- date submitted / started / completed, and a breakdown of how individual nodes performed per job
# -- Ability to add descriptive title to each project (instead of our shrt nms)
#
# End Notes

print("Importing modules...")

# Beans
print("Beans")
import bean_loggers
from beanFormatting import *

# PySide2
print("PySide")
import PySide2.QtWidgets as QtW
from PySide2.QtCore import Qt, QObject, Slot, Signal
from PySide2.QtGui import QContextMenuEvent

# Misc
print("Misc")
import xml.etree.ElementTree as ETree
# from memory_profiler import profile
from sys import argv, exit
from pathlib import Path
from hashlib import md5
import clipboard
import threading
import logging
# import socket
import time
import yaml
import json
import sys
import os

print("Done")

# Enable high-DPI scaling
QtW.QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
QtW.QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

# Check if the program has been compiled by PyInstaller
if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
    compiled = True
else:
    compiled = False

print("Setting up the real logger...")

# Base logger setup
_log_root = logging.getLogger('BeanCounter')
_log_root.setLevel(logging.DEBUG)
_log = logging.getLogger('BeanCounter.Main')
_log_root.addHandler(bean_loggers.NullHandler())
_log.info('Bean Logger reporting for duty')

print("Done")

version = "DEV" if not compiled else "0.1"


def ms_to_seconds(value):
    """
    Converts milliseconds to whole seconds, min 0
    :type value: int
    :return type: int
    """

    if type(value) is not int:
        raise TypeError()

    if len(str(value)) > 3:
        return int(str(value)[:-3])
    else:
        return 0


# ------------------------------
#      BeanCounter Classes
# ------------------------------
class Bean:
    """
    Stores and processes Pulze Job information that we care about
    """

    def __init__(self, job, node_configs):
        """
        :type job: Path
        :param job: Path to a Pulze Job JSON file
        :type node_configs: dict
        :param node_configs: Dictionary containing node config files, using their valid_on date as keys
        """

        self._job_path = job
        self._job_id = None
        self._name = None
        self._proj = None
        self._proj_alt = None
        self._submitted = None
        self._completed = None
        self._render_time = None
        self._frame_time_avg = None
        self._frame_count = None
        self._node_config = None
        self._node_stats = None

        # Read and parse the job's JSON file
        with open(job, "r") as file:
            data = json.load(file)

        self._job_id = data["id"]
        self._name = data["name"]
        self.proj = data["metadata"]["project"]["number"].upper()
        self.proj_alt = Path(data["description"]["setup"]["file"]).name.split("_")[0].upper()
        self.submitted = data["time"]["submited"]  # This typo appears in the JSON files
        self.completed = data["time"]["end"]

        # Pick the newest, valid node config
        # Use the submission date, since "completed" will be 0 if the job did not actually complete
        job_date = int(time.strftime("%Y%m%d", time.localtime(self.submitted)))
        # Config keys should be in YYYYMMDD format, we can sort them ascending so that our check returns the config from when the job ran
        config_dates = list(node_configs.keys())
        config_dates.sort(reverse=True)
        for valid_on in config_dates:
            if valid_on < job_date:
                self._node_config = node_configs[valid_on]
                # _log.debug("Using node config from %d" % valid_on)
                break

            # We don't need to worry about a fallback here, if the data is missing then BeanCounter will use defaults

        # In a perfect world we could trust the aggregated statistics in Pulze, but they're often missing (zeroed)
        # or deceptive due to frame batching.  So we'll tally them up as we calculate the node_stats
        self._process_node_stats(data)

    # ---------------------------------------------------
    #                    End of Init

    # ---------------------------------------------------
    #                    Properties
    # ---------------------------------------------------

    @property
    def node_config(self):
        """
        :rtype: dict or None
        :return: A Dict containing the selected node config, or None if unavailable
        """
        return self._node_config

    @property
    def job_path(self):
        """
        :rtype: Path
        :return: A Path object for this job's JSON file
        """
        return self._job_path

    @property
    def job_id(self):
        """
        :rtype: str
        """
        return self._job_id

    @property
    def name(self):
        """
        :rtype: str
        """
        return self._name

    @property
    def proj(self):
        """
        :rtype: str
        :return: The project code associated with this job
        """
        return self._proj

    @proj.setter
    def proj(self, project):
        self._proj = str(project)

    @property
    def submitted(self):
        """
        :rtype: int
        :return: UNIX timestamp in seconds for when this job was submitted
        """
        return self._submitted

    @submitted.setter
    def submitted(self, timestamp):
        """
        :type timestamp: int
        :param timestamp: A UNIX timestamp for when the job was submitted
        """
        # If we have ms in the timestamp, toss 'em
        if len(str(timestamp)) > 10:
            timestamp = int(str(timestamp)[:10])
        self._submitted = timestamp

    @property
    def completed(self):
        """
        :rtype: int
        :return: UNIX timestamp in seconds for when this job completed
        """
        return self._completed

    @completed.setter
    def completed(self, timestamp):
        """
        :type timestamp: int
        :param timestamp: A UNIX timestamp for when the job completed
        """
        # If we have ms in the timestamp, toss 'em
        if len(str(timestamp)) > 10:
            timestamp = int(str(timestamp)[:10])
        self._completed = timestamp

    @property
    def frame_count(self):
        """
        :rtype: int
        :return: This job's frame count
        """
        return self._frame_count

    @property
    def render_time(self):
        """
        :rtype: int
        :return: This job's total render time, in seconds
        """
        return self._render_time

    @property
    def frame_time(self):
        """
        :rtype: int
        :return: This job's average frame time, in seconds
        """
        return self._frame_time_avg

    @property
    def node_stats(self):
        """
        Returns a Dict of this job's node statistics, organized by IP.
        Entries may not have keys for "name" or "watts", if a config was unavailable or incomplete.
        :rtype: dict
        :return: A Dict containing stats on node performance within this job, using IPs as keys.
        """
        if self._node_stats is None:
            self._process_node_stats()
        return self._node_stats

    # ---------------------------------------------------
    #                      Methods
    # ---------------------------------------------------

    @staticmethod
    def _parse_frame_range(task_frames):
        """
        Tries to make sense of a frame range from Pulze, returning a list of individual frames.
        Should handle single frames, x-y ranges, and comma-separated lists.  Or a combination.
        :type task_frames: str or int
        :param task_frames: The frame range from this Job's data
        :rtype: list
        :return: The parsed frames, as a list
        """

        if type(task_frames) is int:
            task_frames = [task_frames]
        elif type(task_frames) is str:
            try:
                task_frames = [int(n) for n in task_frames.split(",")]

            except ValueError:
                # Assume we're dealing with "-" frame-ranges, eg "1-50,60-100"
                frame_ranges = task_frames.split(",")
                task_frames = []
                for x in frame_ranges:
                    x_range = x.split("-")
                    for i in range(int(x_range[0]), int(x_range[1]) + 1):
                        task_frames.append(i)

        else:
            raise TypeError("Trying to parse frame numbers from Pulze, expected str or int, got %s" % type(task_frames))

        return task_frames

    def _process_node_stats(self, data=None):
        """
        Combs through the tasks within this job, aggregating detailed statistics per-node.
        We'll also calculate some stats for the job as a whole, such as avg frame time, total render time, and frame count.
        :type data: dict
        :param data: Optional, data from the job's loaded JSON file.  If not passed we'll try to load it ourselves.
        :return: None
        """

        # TODO: Handle cases where the job's data has been moved to cold storage
        # TODO: Detect and correctly process GPU jobs
        # Description Modes: 0=Still Image / Animation, 1=?, 2=DR Image

        tasks = []
        temp_tasks = []
        tasks_sorted = {}
        tasks_skipped = 0
        render_time = 0
        frame_count = 0

        if data is None:
            # Read and parse the json file
            with open(self.job_path, "r") as file:
                data = json.load(file)

        # Pull tasks (frames) out of the json
        for task in data["tasks"]:
            tasks.append(task)
        for task in data["temp_tasks"]:
            tasks.append(task)

        # Possible DR job identifiers are Mode: 2 Method: 1
        # job_desc = data["description"]
        # if job_desc["mode"] != 0 or job_desc["type"] != 0 or job_desc["method"] != 0:

        for task in tasks:
            # Check if this task is a DR node
            if task["id"][:10] == "T_dr_slave":
                # TODO: Figure out a good way to determine if the work time is accurate.  Likely will require control testing
                task_time = ms_to_seconds(task["time"]["work"])
                task_elapsed = ms_to_seconds(task["progress"]["status"]["elapsed"])
                # If work time is 0, try falling back to the "elapsed time" value.  If THAT is 0, skip the task.
                if task_time == 0:
                    if task_elapsed != 0:
                        task_time = task_elapsed
                    else:
                        tasks_skipped += 1
                        continue

                task_ip = task["node"]
                task_frames = []  # These aren't technically rendering their own frames, so don't add to the total count
                # task_frames = task["setup"]["frame"]
                # try:
                #     task_frames = self._parse_frame_range(task_frames)
                # except Exception as e:
                #     _log.exception("JOB %s / TASK %s | Could not parse frame range %s, skipping" % (data["id"], task["id"], task_frames), e)
                #     continue

            # Guess it's not (or I need to make the checks more robust)
            else:
                # First things first, skip if the task is not marked as finished
                if task["finished"] is False:
                    # _log.debug("JOB %s / TASK %s | Not marked as finished, skipping" % (data["id"], task["id"]))
                    tasks_skipped += 1
                    continue

                # Pulze stores this as a list, but only ever seems to have one entry...
                try:
                    task_ip = task["history"][0]
                except IndexError:
                    # ... Unless they never finished rendering.
                    # _log.debug("JOB %s / TASK %s | No node associated, skipping" % (data["id"], task["id"]))
                    tasks_skipped += 1
                    continue

                # The "end" entry is the total time for the frame in ms, including any file load or updating
                # We could use "work" instead to get the render time, specifically
                task_time = ms_to_seconds(task["time"]["work"])
                if task_time == 0:
                    tasks_skipped += 1
                    continue

                task_frames = task["setup"]["frame"]
                try:
                    task_frames = self._parse_frame_range(task_frames)
                except Exception as e:
                    _log.exception("JOB %s / TASK %s | Could not parse frame range %s, skipping" % (data["id"], task["id"], task_frames), e)
                    continue

            frame_count += len(task_frames)
            # Avoid adding DR node times to the total job render time.
            if len(task_frames) != 0:
                render_time += task_time

            if task_ip not in tasks_sorted.keys():
                # Set up entries for incremental values
                tasks_sorted[task_ip] = {"frame_count": 0,
                                         "frames": [],
                                         "time_total": 0,
                                         "ip": task_ip}
                # Try to add node metadata from our node_config
                # If this info is missing, other functions should fall back to using IP address and the farm defaults
                if self.node_config is not None and task_ip in self.node_config.keys():
                    this_node = self.node_config[task_ip]
                    tasks_sorted[task_ip]["name"] = this_node["name"]
                    tasks_sorted[task_ip]["watts"] = this_node["watts"]
                    tasks_sorted[task_ip]["threads"] = this_node["threads"]
                    tasks_sorted[task_ip]["ghz"] = this_node["ghz"]

            tasks_sorted[task_ip]["frames"].extend(task_frames)
            tasks_sorted[task_ip]["frame_count"] += len(task_frames)
            tasks_sorted[task_ip]["time_total"] += task_time

        self._node_stats = tasks_sorted
        self._render_time = render_time
        self._frame_count = frame_count
        self._frame_time_avg = (render_time // max(frame_count, 1))  # We'll definitely have cases where a job never ran
        # _log.debug("JOB %s | %d frames, %d / %d total/avg time" % (self.name, self.frame_count, self.render_time, self.frame_time))

    def convert_to_xml(self):
        """
        Converts this Bean to an ETree XML element.
        Paired with load_from_xml()
        :rtype: ETree.Element
        :return: XML Element
        """

        # NOTE: The order that attributes are set determines the order they are written in the XML doc
        # This has been ordered to aid in human readability, in the event of database corruption

        el = ETree.Element("JOB")

        # Basic stats as attributes
        el.set("job_name", self.name)
        el.set("job_id", self.job_id)
        el.set("submitted", str(self.submitted))
        el.set("completed", str(self.completed))
        el.set("render_time", str(self.render_time))
        el.set("frame_time_avg", str(self.frame_time))
        el.set("frame_count", str(self.frame_count))
        el.set("proj_name", self.proj)
        el.set("job_path", str(self.job_path))

        # Node Stats as sub-element
        node_stats = self.node_stats
        el_stats = ETree.SubElement(el, "NODE_STATS")
        for node in node_stats.values():
            el_node = ETree.SubElement(el_stats, "NODE")

            # Some of these depend on what was in the nodeConfig, and may be missing.  Hence the try statements
            el_node.set("ip", node["ip"])
            el_node.set("frame_count", str(node["frame_count"]))
            el_node.set("time_total", str(node["time_total"]))

            try:
                el_node.set("name", node["name"])
            except KeyError:
                pass
            try:
                el_node.set("watts", str(node["watts"]))
            except KeyError:
                pass
            try:
                el_node.set("threads", str(node["threads"]))
            except KeyError:
                pass
            try:
                el_node.set("ghz", str(node["ghz"]))
            except KeyError:
                pass

            el_node.set("frames", str(node["frames"]))

        return el


class BeanProject:
    """
    Stores the job data for a given project, and provides methods for generating reports.
    """

    def __init__(self, name):
        """
        :type name: String
        :param name: The project name from Pulze
        """

        self.widget = None

        self.name = name
        self.description = ""
        self._jobs = {}
        self._job_count = 0
        self._time_start = None
        self._time_end = None
        self._time_farm = 0
        self._time_avg = 0

        self._stats_ready = False

    # ---------------------------------------------------
    #                    Properties
    # ---------------------------------------------------

    @property
    def job_count(self):
        return self._job_count

    @property
    def jobs(self):
        """
        :return: A Dict of this Project's Jobs, using their IDs as keys
        :rtype: dict[str, Bean]
        """
        return self._jobs

    @property
    def time_start(self):
        if self._stats_ready is False:
            self.update_stats()
        return self._time_start

    @property
    def time_end(self):
        if self._stats_ready is False:
            self.update_stats()
        return self._time_end

    @property
    def time_farm(self):
        if self._stats_ready is False:
            self.update_stats()
        return self._time_farm

    @property
    def time_avg(self):
        if self._stats_ready is False:
            self.update_stats()
        return self._time_avg

    # ---------------------------------------------------
    #                     Methods
    # ---------------------------------------------------

    def add_job(self, job):
        """
        Adds a job to this project.  Does not check for duplicate entries, as we use the Pulze ID hash as a key.
        :type job: Bean
        :param job: An initialized Bean, preferably from this project
        """
        self._jobs[job.job_id] = job
        self._job_count += 1
        self._stats_ready = False

    def get_job(self, job_id):
        """
        Returns a job from this project by its ID.  Does not remove it from the project.
        :type job_id: str
        :param job_id: ID of the job to be returned
        :return: A Bean, or None if the job is invalid
        """
        try:
            return self._jobs[job_id]
        except KeyError:
            _log.warning("Tried to get Job %s from Project %s, but it doesn't exist!" % (job_id, self.name))
            return None

    def remove_job(self, job_id):
        """
        Removes a job from this project by its ID.
        :type job_id: String
        :param job_id: ID of the job to be removed
        """
        try:
            del self._jobs[job_id]
            self._job_count -= 1
            self._stats_ready = False
        except KeyError:
            _log.warning("Tried to remove Job %s from Project %s, but it doesn't exist!" % job_id, self.name)

    def update_stats(self):
        """
        Updates statistics for the whole project using its jobs' data
        """
        time_start = None
        time_end = None
        time_farm = 0
        time_avg = 0
        rendered_frames = 0

        for job in self.jobs.values():
            if time_start is None or job.submitted < time_start:
                time_start = job.submitted

            if time_end is None or job.completed > time_end:
                time_end = job.completed

            time_farm += job.render_time

            time_avg += job.render_time
            rendered_frames += job.frame_count

        time_avg = time_avg / max(rendered_frames, 1)  # Just in case, this saves us from dividing by zero.

        self._time_start = time_start
        self._time_end = time_end
        self._time_farm = time_farm
        self._time_avg = time_avg

        self._stats_ready = True

    def convert_to_xml(self):
        """
        Converts this BeanProject to an ETree XML element.
        Paired with load_from_xml()
        :rtype: ETree.Element
        :return: XML Element
        """

        el = ETree.Element("PROJECT")

        # Basic stats as attributes
        el.set("proj_name", str(self.name))
        el.set("proj_description", str(self.description))
        el.set("proj_job_count", str(self.job_count))
        el.set("proj_time_start", str(self.time_start))
        el.set("proj_time_end", str(self.time_end))
        el.set("proj_time_farm", str(self.time_farm))
        el.set("proj_time_avg", str(self.time_avg))

        # Jobs as sub-elements
        jobs = self.jobs
        el_jobs = ETree.SubElement(el, "JOBS")
        for job in jobs.values():
            el_jobs.append(job.convert_to_xml())

        return el


# ------------------------------
#          UI Classes
# ------------------------------
class LineItem(QtW.QWidget):
    """
    A simple widget to display a pair of data on a single line in the format Key:  Value
    """
    def __init__(self, key="", value="", parent=None):
        """
        :param key: The first item, justified left
        :param value: The second item, justified right
        :param parent: Optional
        """
        super().__init__(parent)

        self.key = key
        self.value = value

        self._layout_main = QtW.QHBoxLayout()
        self._lbl_key = QtW.QLabel(self.key + ": ")
        self._lbl_value = QtW.QLabel(self.value)

        self._layout_main.addWidget(self._lbl_key)
        self._layout_main.addStretch()
        self._layout_main.addWidget(self._lbl_value)

        self.setLayout(self._layout_main)

        self.setObjectName("LineItem")
        self._layout_main.setMargin(5)
        self._layout_main.setSpacing(0)
        self.setAttribute(Qt.WA_StyledBackground, True)

    def set_key(self, key):
        self.key = key
        self._lbl_key.setText(key + ": ")

    def set_value(self, value):
        self.value = value
        self._lbl_value.setText(value)


class ConflictWidget(QtW.QWidget):
    """
    A widget to display two conflicting project codes, allowing the user to select which one to keep.
    Stores some metadata and allows for Signalling the parent GUI
    """

    state_changed = Signal(str, bool)

    def __init__(self, proj, alt, job_count, conflict_id, parent=None):
        """
        :type proj: str
        :param proj: Pulze-assigned Project code
        :type alt: str
        :param alt: Filename-derived Project code
        :type job_count: int
        :param job_count: Number of Jobs in this conflict
        :type conflict_id: str
        :param conflict_id: Hash ID unique to this set of proj/alt codes
        :param parent: Optional.  From the Qt Widget class, can immediately specify a parent widget.
        """
        super().__init__(parent)

        _log.debug("Widget initialized with PROJ: %s | ALT: %s | JOBS: %d | ID: %s" % (proj, alt, job_count, conflict_id))

        self._proj = proj
        self._alt = alt
        self._job_count = job_count
        self._id = conflict_id
        self._use_alt = True

        # Widget construction (keep it simple)
        self._btn_proj = QtW.QPushButton()
        self._btn_alt = QtW.QPushButton()
        lbl_mid = QtW.QLabel("<- %d Jobs ->" % self._job_count)

        layout = QtW.QHBoxLayout()
        layout.addWidget(self._btn_proj)
        layout.addStretch()
        layout.addWidget(lbl_mid)
        layout.addStretch()
        layout.addWidget(self._btn_alt)

        self.setLayout(layout)

        # Widget Styling, as needed
        self._btn_proj.setFixedSize(50, 50)
        self._btn_alt.setFixedSize(50, 50)
        # lbl_mid.setFixedHeight(50)

        # Button Text
        if len(self._proj) > 5:
            self._btn_proj.setText(self._proj[:4] + "...")
        else:
            self._btn_proj.setText(self._proj)
        self._btn_proj.setToolTip(self._proj)

        if len(self._alt) > 5:
            self._btn_alt.setText(self._alt[:4] + "...")
        else:
            self._btn_alt.setText(self._alt)
        self._btn_alt.setToolTip(self._alt)

        self._btn_proj.setCheckable(True)
        self._btn_alt.setCheckable(True)
        if self._use_alt is True:
            self._btn_alt.setChecked(True)
        else:
            self._btn_proj.setChecked(True)

        # Widget Connections
        self._btn_proj.toggled.connect(self._proj_handler)
        self._btn_alt.toggled.connect(self._alt_handler)

        # END OF INIT

    def _proj_handler(self):
        if self._btn_proj.isChecked():
            self._set_selection(False)
        else:
            self._set_selection(True)

    def _alt_handler(self):
        if self._btn_alt.isChecked():
            self._set_selection(True)
        else:
            self._set_selection(False)

    def _set_selection(self, alt):
        """
        :type alt: bool
        :param alt: Select the alt proj code
        """
        if alt is True:
            self._use_alt = True
            self._btn_proj.setChecked(False)
            self._btn_alt.setChecked(True)
        else:
            self._use_alt = False
            self._btn_proj.setChecked(True)
            self._btn_alt.setChecked(False)

        self.state_changed.emit(self._id, self._use_alt)


class BCTableWidget(QtW.QTableWidget):
    """
    Add some context menu actions to the QTableWidget
    """

    request_job_details = Signal(Bean)

    def __init__(self, rows=None, columns=None, parent=None, table_type=1):
        """
        :type rows: int
        :param rows: Optional, number of rows to initialize with
        :type columns: int
        :param columns: Optional, number of columns to initialize with
        :type parent: QWidget
        :param parent: Optional, set the parent of this widget
        :type table_type: int
        :param table_type: Defines the context menu actions based on what we're showing.  1=Jobs, 2=Nodes
        """
        super().__init__(rows, columns, parent)

        self._table_type = table_type
        self._menu = None
        self._menu_cell = None

    def contextMenuEvent(self, event):
        """
        Custom context menu for our TableWidget
        :type event: QContextMenuEvent
        :param event: The Qt event that called this
        """
        menu = QtW.QMenu(self)
        self._menu = menu

        # Get the cell that was right-clicked and store it for our handler methods
        # If this returns "None" we can just bail out, it means the user clicked on empty space
        self._menu_cell = self.itemAt(event.pos())
        if self._menu_cell is None:
            return
        _log.debug("Context menu opened on %s" % self._menu_cell.text())

        if self._table_type == 1:
            job_details = menu.addAction("View Job Details")
            job_details.triggered.connect(self._job_details_handler)
            job_id = menu.addAction("Copy Job ID to clipboard")
            job_id.triggered.connect(self._job_id_handler)
        elif self._table_type == 2:
            node_ip = menu.addAction("Copy Node IP to clipboard")
            node_ip.triggered.connect(self._node_ip_handler)

        menu.move(event.globalPos())
        menu.show()

    # Friendly reminder that the item() method is (row, column).  Most other methods are (x,y), this is confusing!
    def _job_details_handler(self):
        """
        Gets the job that was selected and requests a BCNodeDetailsUI be opened for it
        """
        bean = self.item(self._menu_cell.row(), 0).job_bean
        if bean is not None:
            self.request_job_details.emit(bean)
            _log.info("Getting details for %s" % bean.name)

    def _job_id_handler(self):
        """
        Copies the selected job's ID to the clipboard
        """
        ip = self.item(self._menu_cell.row(), 0).job_id
        if ip is not None:
            clipboard.copy(ip)
            _log.info("Copied %s" % ip)

    def _node_ip_handler(self):
        """
        Copies the selected node's IP to the clipboard
        """
        ip = self.item(self._menu_cell.row(), 0).node_ip
        if ip is not None:
            clipboard.copy(ip)
            _log.info("Copied %s" % ip)


class BeanProjectWidget(QtW.QWidget):
    """
    A GUI Widget for each Project entry.
    Works with a corresponding BeanProject to generate project reports, etc.
    """

    merge_pressed = Signal(BeanProject)
    job_details_pressed = Signal(BeanProject)
    node_details_pressed = Signal(BeanProject)

    def __init__(self, project, parent=None):
        """
        :type project: BeanProject
        :param project: The corresponding BeanProject
        :param parent: Optional.  From the Qt Widget class, can immediately specify a parent widget.
        """
        super().__init__(parent)

        self._parent = parent
        self._name = project.name
        self._project = project
        self._layout_main = QtW.QVBoxLayout()
        self.setLayout(self._layout_main)
        self.setObjectName("BeanProjectMain")

        self._expanded = False

        # ---------------------------------------------------
        #                 Widget Construction
        # ---------------------------------------------------

        self._btn_header = QtW.QPushButton()
        self._btn_header.setObjectName("Header")
        self._lbl_name = QtW.QLabel(self._name)

        # Options Menu
        self._btn_options = QtW.QToolButton()
        self._menu_options = QtW.QMenu()
        self._opt_node_details = self._menu_options.addAction("Node Details")
        self._opt_job_details = self._menu_options.addAction("Job Details")
        self._opt_merge = self._menu_options.addAction("Merge Project...")
        self._btn_options.setMenu(self._menu_options)

        # Rollout
        self._collapse_box = QtW.QWidget()
        self._collapse_box.setObjectName("Collapse")
        self._details_box = QtW.QWidget()
        self._details_box.setObjectName("Details")

        # Rollout Contents
        self._li_start = LineItem("Started", time.strftime("%Y-%m-%d %H:%M", time.gmtime(self._project.time_start)))
        self._li_end = LineItem("Ended", time.strftime("%Y-%m-%d %H:%M", time.gmtime(self._project.time_end)))
        self._li_jobs = LineItem("Jobs", str(self._project.job_count))
        self._li_hours = LineItem("Farm Time", str(round(self._project.time_farm / 3600, 2)) + " hours")
        self._li_frame_time = LineItem("Avg Frame Time", str(round(self._project.time_avg / 60, 2)) + " minutes")

        # ---------------------------------------------------
        #                   Widget Layout
        # ---------------------------------------------------

        header_layout = QtW.QHBoxLayout()
        self._btn_header.setLayout(header_layout)
        header_layout.addWidget(self._lbl_name)
        header_layout.addStretch()
        header_layout.addWidget(self._btn_options)
        self._layout_main.addWidget(self._btn_header)
        self._layout_main.addWidget(self._collapse_box)

        self._layout_collapse = QtW.QVBoxLayout()
        self._layout_details = QtW.QVBoxLayout()
        self._layout_details.addWidget(self._li_start)
        self._layout_details.addWidget(self._li_end)
        self._layout_details.addWidget(self._li_jobs)
        self._layout_details.addWidget(self._li_hours)
        self._layout_details.addWidget(self._li_frame_time)
        self._details_box.setLayout(self._layout_details)
        self._collapse_box.setLayout(self._layout_collapse)
        self._layout_collapse.addWidget(self._details_box)

        # ---------------------------------------------------
        #                   Widget Styling
        # ---------------------------------------------------

        self._collapse_box.setAttribute(Qt.WA_StyledBackground, True)

        style = """
            
            QPushButton#Header {
                height: auto;
                padding: 5px;
                margin: 0px;
                border-style: none;
                background-color: #CDCDCD;
            }
            
            #Header:hover {
                background-color: #DEDEDE;
            }
            
            #Header:pressed,
            #Header:checked,
            #Header:selected {
            }
            
            #Collapse {
                background-color: #DEDEDE;
            }
            
            #Details {
                background-color: #EFEFEF;
            }
            
            QToolButton::menu-indicator {
                image: none;
            }
        
        """

        # Layout margins have to be hardcoded
        self._layout_main.setSpacing(0)
        self._layout_main.setMargin(0)
        self._layout_collapse.setSpacing(5)
        self._layout_collapse.setMargin(5)
        self._layout_details.setSpacing(0)
        self._layout_details.setMargin(5)

        # Buttons
        self._btn_options.setFixedSize(30, 30)
        self._btn_options.setText("...")
        self._btn_options.setPopupMode(QtW.QToolButton.InstantPopup)
        self._btn_options.setArrowType(Qt.NoArrow)

        self.setStyleSheet(style)

        self._collapse_box.hide()

        # ---------------------------------------------------
        #                  Widget Connections
        # ---------------------------------------------------

        self._btn_header.clicked.connect(self._rollout_handler)
        self._opt_job_details.triggered.connect(self._job_details_handler)
        self._opt_node_details.triggered.connect(self._node_details_handler)
        self._opt_merge.triggered.connect(self._merge_handler)

        self._project.widget = self

        # ---------------------------------------------------
        #                    End of Init

    def _rollout_handler(self):
        state = self._expanded

        if state:
            self._collapse_box.hide()
            self._expanded = False
        else:
            self._collapse_box.show()
            self._expanded = True

    def _job_details_handler(self):
        self.job_details_pressed.emit(self._project)

    def _node_details_handler(self):
        self.node_details_pressed.emit(self._project)

    def _merge_handler(self):
        _log.debug("Merge %s" % self._name)
        self.merge_pressed.emit(self._project)

    def update_details(self):
        self._li_start.set_value(time.strftime("%Y-%m-%d %H:%M", time.gmtime(self._project.time_start)))
        self._li_end.set_value(time.strftime("%Y-%m-%d %H:%M", time.gmtime(self._project.time_end)))
        self._li_jobs.set_value(str(self._project.job_count))
        self._li_hours.set_value(str(round(self._project.time_farm / 3600, 2)) + " hours")
        self._li_frame_time.set_value(str(round(self._project.time_avg / 60, 2)) + " minutes")


class BCJobDetailsUI(QtW.QWidget):
    """
    A pop-up window used to display more detailed information about a project, per job.
    """

    def __init__(self, project, default_watts, power_cost, default_threads, default_ghz, main_ui):
        """
        :type project: BeanProject
        :param project: The BeanProject to break down
        :type default_watts: int
        :param default_watts: The default wattage set by the user, for when we don't have a node config.
        :type power_cost: float
        :param power_cost: The cost of electricity per kWh, in dollars, set by the user.
        :type default_threads: int
        :param default_threads: The default thread count set by the user, for when we don't have a node config.
        :type default_ghz: float
        :param default_ghz: The default CPU speed set by the user, for when we don't have a node config.
        :type main_ui: BeanCounterUI
        :param main_ui: The main BeanCounterUI
        """
        super().__init__(None)

        self._project = project
        self._default_watts = default_watts
        self._power_cost = power_cost
        self._default_threads = default_threads
        self._default_ghz = default_ghz
        self._main_ui = main_ui

        self._name = self._project.name
        self._layout_main = QtW.QVBoxLayout()
        self.setLayout(self._layout_main)
        self.setObjectName("ProjectDetailsMain")

        # ---------------------------------------------------
        #                 Widget Construction
        # ---------------------------------------------------

        self._tbl_jobs = BCTableWidget(table_type=1)
        self._tbl_jobs.setRowCount(self._project.job_count)
        self._tbl_jobs.setColumnCount(7)

        # ---------------------------------------------------
        #                   Widget Layout
        # ---------------------------------------------------

        self._layout_main.addWidget(self._tbl_jobs)

        # ---------------------------------------------------
        #                  Widget Styling
        # ---------------------------------------------------

        # Cell text alignment
        delegate = DelegateAlignRight(self._tbl_jobs)
        self._tbl_jobs.setItemDelegateForColumn(2, delegate)
        self._tbl_jobs.setItemDelegateForColumn(3, delegate)
        self._tbl_jobs.setItemDelegateForColumn(4, delegate)
        self._tbl_jobs.setItemDelegateForColumn(5, delegate)
        self._tbl_jobs.setItemDelegateForColumn(6, delegate)

        # Column titles and sizing
        self._tbl_jobs.setHorizontalHeaderLabels(["Job Name", "Date", "Frames", "Avg Time", "GHz-Hrs", "Cost", "$/Frame"])
        header = self._tbl_jobs.horizontalHeader()
        header.setSectionResizeMode(0, QtW.QHeaderView.Stretch)
        header.setSectionResizeMode(1, QtW.QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QtW.QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QtW.QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QtW.QHeaderView.ResizeToContents)
        header.setSectionResizeMode(5, QtW.QHeaderView.ResizeToContents)
        header.setSectionResizeMode(6, QtW.QHeaderView.ResizeToContents)

        self._tbl_jobs.setMinimumSize(500, 250)

        # ---------------------------------------------------
        #                    Connections
        # ---------------------------------------------------

        self._tbl_jobs.request_job_details.connect(self._main_ui.open_node_details)

        # ---------------------------------------------------
        #                  Table Population
        # ---------------------------------------------------

        # _log.debug("Widget constructed")

        # Disable sorting so we don't screw anything up (or lag the program)
        self._tbl_jobs.setSortingEnabled(False)

        i = 0
        jobs = self._project.jobs
        for job in jobs.values():
            job_stats = job.node_stats
            # Will need to iterate over the job's node stats to get power consumption
            kwh_total = 0
            ghz_hr_total = 0
            for node in job_stats.values():
                # Try to get watts from the node config, but if it's missing fall back on default
                try:
                    node_watts = node["watts"]
                except KeyError:
                    node_watts = self._default_watts
                # Try to get threads from the node config, but if it's missing fall back on default
                try:
                    node_threads = node["threads"]
                except KeyError:
                    node_threads = self._default_threads
                # Try to get CPU GHz from the node config, but if it's missing fall back on default
                try:
                    node_ghz = node["ghz"]
                except KeyError:
                    node_ghz = self._default_ghz

                watt_seconds = node_watts * node["time_total"]
                kwh_total += (watt_seconds / 3600000)  # Convert from watt-seconds to kWh
                ghz_hr_total += (node_threads * node_ghz * node["time_total"] / 3600)  # Convert from seconds to hours

            kwh_frame = kwh_total / max(1, job.frame_count)

            self._tbl_jobs.setItem(i, 0,
                                   BeanTableNameItem(job.name, job_id=job.job_id, job_bean=job))
            self._tbl_jobs.setItem(i, 1,
                                   BeanTableDateItem(job.submitted))
            self._tbl_jobs.setItem(i, 2,
                                   BeanTableFrameItem(job.frame_count))
            self._tbl_jobs.setItem(i, 3,
                                   BeanTableFrameTimeItem(job.frame_time))
            self._tbl_jobs.setItem(i, 4,
                                   BeanTableGHzHrItem(ghz_hr_total))
            self._tbl_jobs.setItem(i, 5,
                                   BeanTableCostItem(kwh_total * self._power_cost))
            self._tbl_jobs.setItem(i, 6,
                                   BeanTableCostItem(kwh_frame * self._power_cost, high_precision=True))

            i += 1

        # Now we can screw everything up by sorting it
        self._tbl_jobs.sortItems(1, Qt.SortOrder.AscendingOrder)
        self._tbl_jobs.setSortingEnabled(True)

        self.setWindowTitle("%s Job Details" % self._name)
        self.show()

        # ---------------------------------------------------
        #                    End of Init


class BCNodeDetailsUI(QtW.QWidget):
    """
    A pop-up window used to display more detailed information about node performance,
    either across a project or a specific job.
    """

    ip_resolved = Signal(QtW.QTableWidgetItem, str)

    def __init__(self, dataset, default_watts, power_cost, default_threads, default_ghz):
        """
        :type dataset: Bean or BeanProject
        :param dataset: The job or project to break down
        :type default_watts: int
        :param default_watts: The default wattage set by the user, for when we don't have a node config.
        :type power_cost: float
        :param power_cost: The cost of electricity per kWh, in dollars, set by the user.
        :type default_threads: int
        :param default_threads: The default thread count set by the user, for when we don't have a node config.
        :type default_ghz: float
        :param default_ghz: The default CPU speed set by the user, for when we don't have a node config.
        """
        super().__init__(None)

        self._dataset = dataset
        self._node_stats = {}
        self._default_watts = default_watts
        self._power_cost = power_cost
        self._default_threads = default_threads
        self._default_ghz = default_ghz

        if isinstance(dataset, BeanProject):
            for job in dataset.jobs.values():
                job_node_stats = job.node_stats
                # We need to somewhat tediously combine all of this project's jobs' node statistics, since they're
                # organized by IP address and we can't assume that that mapping was consistent across all jobs.
                # So we'll try to re-organize them by their name, falling back to IP if unavailable.
                for node in job_node_stats.values():
                    # _log.debug(node)
                    try:
                        node_name = node["name"]
                        node_watts = node["watts"]
                    except KeyError:
                        # Fallback in case this info was missing from the config
                        node_name = node["ip"]
                        node_watts = self._default_watts
                    # Try to get threads from the node config, but if it's missing fall back on default
                    try:
                        node_threads = node["threads"]
                    except KeyError:
                        node_threads = self._default_threads
                    # Try to get CPU GHz from the node config, but if it's missing fall back on default
                    try:
                        node_ghz = node["ghz"]
                    except KeyError:
                        node_ghz = self._default_ghz

                    # If we don't already have an entry for this node, just copy all of its data over
                    if node_name not in self._node_stats.keys():
                        # _log.debug("Adding %s to _node_stats" % node_name)
                        self._node_stats[node_name] = node
                        # And in case these were missing...
                        self._node_stats[node_name]["name"] = node_name
                        self._node_stats[node_name]["watts"] = node_watts
                        self._node_stats[node_name]["threads"] = node_threads
                        self._node_stats[node_name]["ghz"] = node_ghz
                    else:
                        # Otherwise, increment everything
                        # _log.debug("Incrementing stats for %s" % node_name)
                        self._node_stats[node_name]["frame_count"] += node["frame_count"]
                        self._node_stats[node_name]["frames"].extend(node["frames"])
                        self._node_stats[node_name]["time_total"] += node["time_total"]

        elif isinstance(dataset, Bean):
            # We still need to iterate over this data, making sure to clean up any missing fields
            # Slightly simplified, since we're only dealing with a single job
            for node in dataset.node_stats.values():
                # _log.debug(node)
                try:
                    node_name = node["name"]
                except KeyError:
                    # Fallback in case this info was missing from the config
                    node_name = node["ip"]
                try:
                    node_watts = node["watts"]
                except KeyError:
                    # Fallback in case this info was missing from the config
                    node_watts = self._default_watts
                try:
                    node_threads = node["threads"]
                except KeyError:
                    # Fallback in case this info was missing from the config
                    node_threads = self._default_threads
                try:
                    node_ghz = node["ghz"]
                except KeyError:
                    # Fallback in case this info was missing from the config
                    node_ghz = self._default_ghz

                # Just copy all of its data over
                # _log.debug("Adding %s to _node_stats" % node_name)
                self._node_stats[node_name] = node
                # And in case these were missing...
                self._node_stats[node_name]["name"] = node_name
                self._node_stats[node_name]["watts"] = node_watts
                self._node_stats[node_name]["threads"] = node_threads
                self._node_stats[node_name]["ghz"] = node_ghz
        else:
            raise TypeError("Expected either a Bean or BeanProject, got %s" % type(dataset))

        self._layout_main = QtW.QVBoxLayout()
        self.setLayout(self._layout_main)
        self.setObjectName("ProjectDetailsMain")

        # ---------------------------------------------------
        #                 Widget Construction
        # ---------------------------------------------------

        self._tbl_nodes = BCTableWidget(table_type=2)
        self._tbl_nodes.setRowCount(len(self._node_stats))
        self._tbl_nodes.setColumnCount(6)

        # ---------------------------------------------------
        #                   Widget Layout
        # ---------------------------------------------------

        self._layout_main.addWidget(self._tbl_nodes)

        # ---------------------------------------------------
        #                  Widget Styling
        # ---------------------------------------------------

        # Cell text alignment
        delegate = DelegateAlignRight(self._tbl_nodes)
        self._tbl_nodes.setItemDelegateForColumn(1, delegate)
        self._tbl_nodes.setItemDelegateForColumn(2, delegate)
        self._tbl_nodes.setItemDelegateForColumn(3, delegate)
        self._tbl_nodes.setItemDelegateForColumn(4, delegate)
        self._tbl_nodes.setItemDelegateForColumn(5, delegate)

        # Column titles and sizing
        self._tbl_nodes.setHorizontalHeaderLabels(["Node", "Frames", "Avg Time", "GHz-Hrs", "Cost", "$/Frame"])
        header = self._tbl_nodes.horizontalHeader()
        header.setSectionResizeMode(0, QtW.QHeaderView.Stretch)
        header.setSectionResizeMode(1, QtW.QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QtW.QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QtW.QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QtW.QHeaderView.ResizeToContents)
        header.setSectionResizeMode(5, QtW.QHeaderView.ResizeToContents)

        self._tbl_nodes.setMinimumSize(500, 250)

        # ---------------------------------------------------
        #                  Table Population
        # ---------------------------------------------------

        # Disable sorting so that we don't screw anything up (or lag the program)
        self._tbl_nodes.setSortingEnabled(False)

        i = 0
        for node in self._node_stats.values():
            avg_frame_time = node["time_total"] // max(1, node["frame_count"])  # In seconds
            kwh_total = node["time_total"] * node["watts"] / 3600000  # Convert from watt-seconds to kWh
            kwh_frame = kwh_total / max(1, node["frame_count"])
            ghz_hr_total = (node["threads"] * node["ghz"] * node["time_total"] / 3600)  # Convert from seconds to hours
            # _log.debug("Adding %s, avg frame time %d, %d frames" % (node["name"], avg_frame_time, node["frame_count"]))
            self._tbl_nodes.setItem(i, 0,
                                    BeanTableNameItem(node["name"], node_ip=node["ip"]))
            self._tbl_nodes.setItem(i, 1,
                                    BeanTableFrameItem(node["frame_count"]))
            self._tbl_nodes.setItem(i, 2,
                                    BeanTableFrameTimeItem(avg_frame_time))
            self._tbl_nodes.setItem(i, 3,
                                    BeanTableGHzHrItem(ghz_hr_total))
            self._tbl_nodes.setItem(i, 4,
                                    BeanTableCostItem(kwh_total * self._power_cost))
            self._tbl_nodes.setItem(i, 5,
                                    BeanTableCostItem(kwh_frame * self._power_cost, high_precision=True))

            i += 1

        # Now we can screw everything up by sorting the table
        self._tbl_nodes.sortItems(0, Qt.SortOrder.AscendingOrder)
        self._tbl_nodes.setSortingEnabled(True)

        self.setWindowTitle("%s Node Details" % self._dataset.name)
        self.show()

        # ---------------------------------------------------
        #                    End of Init

    @Slot(QtW.QTableWidgetItem, str)
    def update_cell(self, item, value):
        _log.debug("Updating cell (%d, %d) -- [%s] to [%s]" % (item.row(), item.column(), item.text(), value))
        item.setText(value)


class BCMergeDialog(QtW.QDialog):
    """
    Dialog window for merging multiple projects into one, for organization.
    """

    def __init__(self, proj_main, proj_list, parent=None):
        """
        :type proj_main: BeanProject, str
        :param proj_main: The project which initiated the merge, either a BeanProject or its name as a string.
        Will be excluded from the selection list.
        :type proj_list: list[BeanProject], list[str]
        :param proj_list: A list of projects to offer as options, either as BeanProjects or strings.
        :param parent:
        """

        super().__init__(parent)
        self.setWindowFlags(self.windowFlags()
                            & ~Qt.WindowContextHelpButtonHint)
        self.setWindowTitle("Merge Projects")

        self._selection = None
        self._mode = None

        if isinstance(proj_main, BeanProject):
            self._proj_main = proj_main.name
        elif type(proj_main) is str:
            self._proj_main = proj_main
        else:
            raise TypeError("Was expecting a string or BeanProject, got %s" % type(proj_main))

        self._proj_list = []
        for item in proj_list:
            if isinstance(item, BeanProject):
                if item.name == self._proj_main:
                    continue
                self._proj_list.append(item.name)
            elif type(item) is str:
                if item == self._proj_main:
                    continue
                self._proj_list.append(item)
            else:
                raise TypeError("Was expecting a string or BeanProject, got %s" % type(proj_main))

        # ---------------------------------------------------
        #                 Widget Construction
        # ---------------------------------------------------

        self._list_widget = QtW.QListWidget()
        self._list_widget.addItems(self._proj_list)
        self._btn_merge = QtW.QPushButton("Merge Into Selection")
        self._btn_cancel = QtW.QPushButton("Cancel")

        # ---------------------------------------------------
        #                   Widget Layout
        # ---------------------------------------------------

        layout = QtW.QVBoxLayout()
        layout.addWidget(self._list_widget)
        layout_buttons = QtW.QHBoxLayout()
        layout_buttons.addWidget(self._btn_merge)
        layout_buttons.addWidget(self._btn_cancel)
        layout.addLayout(layout_buttons)
        self.setLayout(layout)

        # ---------------------------------------------------
        #                   Widget Styling
        # ---------------------------------------------------

        self._list_widget.setSortingEnabled(True)

        # ---------------------------------------------------
        #                 Widget Connections
        # ---------------------------------------------------

        self._btn_merge.pressed.connect(self._merge_handler)
        self._btn_cancel.pressed.connect(self.reject)

        # ---------------------------------------------------
        #                   End of Init

    def _merge_handler(self):
        try:
            self._selection = self._list_widget.selectedItems()[0].text()
            self.accept()
        except IndexError:
            _log.warning("You must select a project to merge into!")

    @property
    def selection(self):
        return self._selection

    @property
    def mode(self):
        return self._mode


class BCMultiMergeDialog(QtW.QDialog):
    """
    Dialog window for merging multiple projects into one another, for resolving metadata conflicts.
    """

    def __init__(self, review_queue, parent=None):
        """
        Presents a GUI for resolving Project Name conflicts for multiple jobs simultaneously.
        proj_list MUST conform to this structure, where the first KEY is the pulze metadata proj code and
        the second KEY is the alternate code.  The second VALUE should be a list of jobs that match that pattern.
        {PROJ_CODE: {
        PROJ_A: [...], 
        PROJ_B: [...]
        ...}}
        :type review_queue: dict
        :param review_queue: A nested dictionary of jobs, grouped by project codes.
        :param parent:
        """

        super().__init__(parent)
        self.setWindowFlags(self.windowFlags()
                            & ~Qt.WindowContextHelpButtonHint)
        self.setWindowTitle("Resolve Project Conflicts")

        self._conflicts = {}

        # ---------------------------------------------------
        #                 Widget Construction
        # ---------------------------------------------------

        self._scroll_widget = QtW.QWidget()
        self._scroll = QtW.QScrollArea()
        self._btn_apply = QtW.QPushButton("Apply Changes")
        self._btn_cancel = QtW.QPushButton("Cancel")

        # ---------------------------------------------------
        #                   Widget Layout
        # ---------------------------------------------------

        layout = QtW.QVBoxLayout()

        # Use outer layout so we can add a stretch after our project list contents
        scroll_wrapper = QtW.QVBoxLayout()
        self._scroll_widget.setLayout(scroll_wrapper)
        self._scroll_layout = QtW.QVBoxLayout()
        scroll_wrapper.addLayout(self._scroll_layout)
        scroll_wrapper.addStretch()
        self._scroll.setWidget(self._scroll_widget)

        layout.addWidget(self._scroll)

        layout_buttons = QtW.QHBoxLayout()
        layout_buttons.addWidget(self._btn_apply)
        layout_buttons.addWidget(self._btn_cancel)
        layout.addLayout(layout_buttons)

        self.setLayout(layout)

        # ---------------------------------------------------
        #                   Widget Styling
        # ---------------------------------------------------

        # Layout margins have to be hardcoded
        layout.setMargin(0)
        scroll_wrapper.setMargin(10)
        scroll_wrapper.setSpacing(10)
        self._scroll.setWidgetResizable(True)
        self._scroll.setMinimumSize(200, 150)

        # ---------------------------------------------------
        #                 Widget Connections
        # ---------------------------------------------------

        self._btn_apply.pressed.connect(self._apply_handler)
        self._btn_cancel.pressed.connect(self.reject)

        # ---------------------------------------------------
        #                  GUI Population
        # ---------------------------------------------------

        for proj in review_queue.keys():
            for alt in review_queue[proj].keys():
                self._add_proj_conflict(proj, alt, review_queue[proj][alt])

        # ---------------------------------------------------
        #                   End of Init

    def _apply_handler(self):
        self.accept()

    def _add_proj_conflict(self, proj, alt, jobs):
        """
        Adds a GUI element for a specific Project name conflict.  It also adds the list of jobs to an internal registry,
        to be sent back to BeanCounter for merging.
        :type proj: str
        :param proj: Pulze-assigned Project code
        :type alt: str
        :param alt: Filename-derived Project code
        :type jobs: list[Bean]
        :param jobs: A list of jobs (as Beans) matching this naming pattern
        """

        # First, let's add an entry to the conflicts registry
        # We'll default to using the ALT code because, honestly, it's usually more accurate in these cases.
        entry = {"proj": proj,
                 "alt": alt,
                 "use_alt": True,
                 "jobs": jobs}
        conflict_id = self._get_conflict_id(proj, alt)
        self._conflicts[conflict_id] = entry

        widget = ConflictWidget(proj, alt, len(jobs), conflict_id)
        widget.state_changed.connect(self._update_state)
        self._scroll_layout.addWidget(widget)

    @staticmethod
    def _get_conflict_id(proj, alt):
        """
        Returns the internal ID code for the given proj/alt conflict.
        :type proj: str
        :param proj: Pulze-assigned Project code
        :type alt: str
        :param alt: Filename-derived Project code
        :rtype: str
        :return: Unique ID for the given name conflict
        """
        hash_in = "Pulze: %s Filename: %s" % (proj, alt)
        return md5(hash_in.encode("utf-8")).hexdigest()

    @Slot(str, bool)
    def _update_state(self, conflict_id, use_alt):
        """
        :type conflict_id: str
        :param conflict_id: Hash ID for the conflicting projects
        :type use_alt: bool
        :param use_alt: If True, use the ALT proj code
        """
        try:
            self._conflicts[conflict_id]["use_alt"] = use_alt
        except KeyError:
            _log.warning("Got an invalid ID! %s" % conflict_id)

    def get_results(self):
        return self._conflicts


class BeanCounterUI(QtW.QMainWindow):
    """
    The main UI for BeanCounter
    """

    scan_dir = Signal(Path)
    scan_dir = Signal()
    export_db = Signal()

    def __init__(self, beancounter, app, parent=None):
        """
        :type beancounter: BeanCounter
        :param beancounter: The BeanCounter instance that spawned this UI
        :param app: The Qt App
        :param parent: Qt Parent, typically None
        """
        super().__init__(parent)

        self._beancounter = beancounter
        self._proj_details_ui = None
        self._node_details_ui = None
        self._app = app

        # ---------------------------------------------------
        #                 Widget Construction
        # ---------------------------------------------------

        # Main Widget
        main_widget = QtW.QWidget()
        self.setCentralWidget(main_widget)
        self._status_bar = self.statusBar()
        self._status_major = QtW.QLabel()

        # Path Selection
        lbl_archive = QtW.QLabel("Pulze Repo:")
        self._le_path_pulze = QtW.QLineEdit()
        self._le_path_pulze.setObjectName("ReadOnly")
        lbl_db = QtW.QLabel("BeanCounter Database:")
        self._le_path_db = QtW.QLineEdit()
        self._le_path_db.setObjectName("ReadOnly")

        # Navigation
        self._tab_widget = QtW.QTabWidget()
        self._page_scan_jobs = QtW.QWidget()
        self._page_database = QtW.QWidget()
        self._page_settings = QtW.QWidget()
        self._tab_widget.addTab(self._page_scan_jobs, "Scan New Jobs")
        self._tab_widget.addTab(self._page_database, "Archived Stats")
        self._tab_widget.addTab(self._page_settings, "Settings")
        self._tab_widget.setObjectName("navMain")
        self._page_scan_jobs.setObjectName("Page")
        self._page_database.setObjectName("Page")
        self._page_settings.setObjectName("Page")

        # Projects
        # ---------------------------------------------------
        self._btn_scan = QtW.QPushButton("Scan Pulze Jobs")
        self._btn_scan.setObjectName("scanBtn")

        # Project Scroll Area
        self._proj_scroll = QtW.QScrollArea()
        self._proj_scroll_widget = QtW.QWidget()

        self._btn_count = QtW.QPushButton("Count Beans ->")

        # Archive
        # ---------------------------------------------------
        self._btn_export = QtW.QPushButton("Export to XML")

        # Settings
        # ---------------------------------------------------
        lbl_settings_paths = QtW.QLabel("Paths")
        lbl_settings_paths.setObjectName("h1")
        lbl_setting_pulze = QtW.QLabel("Pulze Repository:")
        self._le_setting_pulze = QtW.QLineEdit()
        self._btn_browse_pulze = QtW.QPushButton("Browse...")
        lbl_setting_db = QtW.QLabel("BeanCounter Database:")
        self._le_setting_db = QtW.QLineEdit()
        self._btn_browse_db = QtW.QPushButton("Browse...")
        lbl_settings_farm = QtW.QLabel("Farm Settings")
        lbl_settings_farm.setObjectName("h1")
        self._power_scroll = QtW.QScrollArea()
        self._power_scroll_widget = QtW.QWidget()
        lbl_power_avg = QtW.QLabel("Avg Power Draw:")
        self._le_power_avg = QtW.QLineEdit()
        lbl_watts_1 = QtW.QLabel("Watts")
        lbl_power_cost = QtW.QLabel("Cost of Electricity:")
        self._le_power_cost = QtW.QLineEdit()
        lbl_power_cost_2 = QtW.QLabel("$/kWh")
        lbl_threads_1 = QtW.QLabel("Avg CPU Threads:")
        self._le_threads = QtW.QLineEdit()
        lbl_threads_2 = QtW.QLabel("")
        lbl_cpu_speed_1 = QtW.QLabel("Avg CPU Speed:")
        self._le_cpu_speed = QtW.QLineEdit()
        lbl_cpu_speed_2 = QtW.QLabel("GHz")

        # ---------------------------------------------------
        #                   Widget Layout
        # ---------------------------------------------------

        # Main Layout
        layout = QtW.QVBoxLayout(main_widget)
        layout.setObjectName("mainLayout")
        self._status_bar.addWidget(self._status_major)

        lbl_repo_layout = QtW.QHBoxLayout()
        lbl_repo_layout.addWidget(lbl_archive)
        lbl_repo_layout.addWidget(self._le_path_pulze)
        lbl_bcdb_layout = QtW.QHBoxLayout()
        lbl_bcdb_layout.addWidget(lbl_db)
        lbl_bcdb_layout.addWidget(self._le_path_db)
        layout.addLayout(lbl_repo_layout)
        layout.addLayout(lbl_bcdb_layout)

        layout.addWidget(self._tab_widget)
        layout.addWidget(self._status_bar)

        # Projects Layout
        # ---------------------------------------------------
        proj_layout = QtW.QVBoxLayout()

        # Use outer layout so we can add a stretch after our project list contents
        proj_scroll_wrapper = QtW.QVBoxLayout()
        self._proj_scroll_widget.setLayout(proj_scroll_wrapper)
        self._proj_scroll_layout = QtW.QVBoxLayout()
        proj_scroll_wrapper.addWidget(self._btn_scan)
        proj_scroll_wrapper.addLayout(self._proj_scroll_layout)
        proj_scroll_wrapper.addStretch()
        self._proj_scroll.setWidget(self._proj_scroll_widget)

        proj_layout.addWidget(self._proj_scroll)
        self._page_scan_jobs.setLayout(proj_layout)

        # Projects Controls
        # proj_controls_layout = QtW.QHBoxLayout()
        # proj_controls_layout.addStretch()
        # proj_controls_layout.addWidget(self._btn_count)
        # layout.addLayout(proj_controls_layout)

        # Archive Layout
        # ---------------------------------------------------
        db_layout = QtW.QVBoxLayout()

        db_layout.addWidget(self._btn_export)

        self._page_database.setLayout(db_layout)

        # Settings Layout
        # ---------------------------------------------------
        settings_layout = QtW.QVBoxLayout()
        settings_layout.addWidget(lbl_settings_paths)
        settings_layout.addLayout(self._layout_horizontal(lbl_setting_pulze,
                                                          self._le_setting_pulze,
                                                          self._btn_browse_pulze))
        settings_layout.addLayout(self._layout_horizontal(lbl_setting_db,
                                                          self._le_setting_db,
                                                          self._btn_browse_db))
        settings_layout.addWidget(lbl_settings_farm)

        # Power Consumption ScrollArea
        power_scroll_wrapper = QtW.QVBoxLayout()
        self._power_scroll_widget.setLayout(power_scroll_wrapper)
        self._farmsettings_scroll_layout = QtW.QVBoxLayout()
        power_scroll_wrapper.addLayout(self._farmsettings_scroll_layout)
        power_scroll_wrapper.addStretch()
        self._power_scroll.setWidget(self._power_scroll_widget)
        settings_layout.addWidget(self._power_scroll)

        self._farmsettings_scroll_layout.addLayout(self._layout_horizontal(lbl_power_avg,
                                                                           self._le_power_avg,
                                                                           lbl_watts_1,
                                                                           stretch=1))
        self._farmsettings_scroll_layout.addLayout(self._layout_horizontal(lbl_power_cost,
                                                                           self._le_power_cost,
                                                                           lbl_power_cost_2,
                                                                           stretch=1))
        self._farmsettings_scroll_layout.addLayout(self._layout_horizontal(lbl_threads_1,
                                                                           self._le_threads,
                                                                           lbl_threads_2,
                                                                           stretch=1))
        self._farmsettings_scroll_layout.addLayout(self._layout_horizontal(lbl_cpu_speed_1,
                                                                           self._le_cpu_speed,
                                                                           lbl_cpu_speed_2,
                                                                           stretch=1))

        settings_layout.addStretch()
        self._page_settings.setLayout(settings_layout)

        # ---------------------------------------------------
        #                   Widget Styling
        # ---------------------------------------------------

        # Window Setup
        self.setWindowTitle("Bean Counter - v%s" % version)

        # Main Style Sheet
        style = """

            QLayout {
                margin: 0px;
            }

            #mainLayout {
                margin: 10px;
            }

            #h1 {
                font: 14px;
            }

            #ReadOnly {
                background: rgba(0,0,0,0);
                border: none;
                color: #111111;
                text-align: left;
            }
            
            QTabWidget #Page {
            }
            
            QTabWidget::pane {
                border: 1px solid #CCCCCC;
                background: #EFEFEF;
            }
            
            QTabWidget::tab-bar {
                bottom: -1px;
            }
            
            QTabBar::tab {
                border: 1px solid #CCCCCC;
                padding: 3px;
                padding-left: 7px;
                padding-right: 7px;
                margin-left: -1px;
                
                vertical-align: top;
            }
            
            QTabBar::tab:first {
                margin-left: 0px;
            }
            
            QTabBar::tab:selected {
                background: #EFEFEF;
                border-bottom: 0px;
            }
            
            QTabBar::tab:!selected {
                background: #DDDDDD;
                margin-top: 5px;
            }
            
            QScrollArea {
                border: 0px;
            }

        """
        self.setStyleSheet(style)

        # Directories
        self._le_path_pulze.setReadOnly(True)
        self._le_path_pulze.setText("Path/To/Pulze/Repository")
        self._le_path_pulze.setCursorPosition(0)
        self._le_path_db.setReadOnly(True)
        self._le_path_db.setText("Path/To/BeanCounter/Database.xml")
        self._le_path_db.setCursorPosition(0)

        # Projects Styling
        # ---------------------------------------------------

        # Layout margins have to be hardcoded
        proj_layout.setMargin(0)
        proj_scroll_wrapper.setMargin(10)
        proj_scroll_wrapper.setSpacing(10)
        self._proj_scroll.setWidgetResizable(True)
        self._proj_scroll.setMinimumSize(200, 150)

        # Settings Styling
        # ---------------------------------------------------

        self._le_power_avg.setFixedWidth(50)
        self._le_power_cost.setFixedWidth(50)
        self._le_threads.setFixedWidth(50)
        self._le_cpu_speed.setFixedWidth(50)
        lbl_watts_1.setFixedWidth(30)
        lbl_power_cost_2.setFixedWidth(30)
        lbl_threads_2.setFixedWidth(30)
        lbl_cpu_speed_2.setFixedWidth(30)
        self._le_setting_pulze.setReadOnly(True)
        self._le_setting_db.setReadOnly(True)

        # Layout margins have to be hardcoded
        power_scroll_wrapper.setMargin(10)
        power_scroll_wrapper.setSpacing(10)
        self._power_scroll.setWidgetResizable(True)
        self._power_scroll.setMinimumSize(200, 150)

        # Resize window to default
        self.resize(300, 400)

        # ---------------------------------------------------
        #                 Widget Connections
        # ---------------------------------------------------

        self._btn_scan.pressed.connect(self._scan_dir_handler)
        self._btn_count.pressed.connect(self._list_ui_projects)

        self._btn_export.pressed.connect(self._export_db_handler)

        self._btn_browse_pulze.pressed.connect(self._browse_pulze_handler)
        self._btn_browse_db.pressed.connect(self._browse_db_handler)

        self._le_power_avg.editingFinished.connect(self._default_wattage_handler)
        self._le_power_cost.editingFinished.connect(self._power_cost_handler)
        self._le_threads.editingFinished.connect(self._threads_handler)
        self._le_cpu_speed.editingFinished.connect(self._cpu_speed_handler)

        # ---------------------------------------------------
        #                Update User Settings
        # ---------------------------------------------------
        self.update_pulze_path(self._beancounter.pulze_path)
        self.update_database_path(self._beancounter.database_path)
        self._le_power_avg.setText(str(self._beancounter.default_wattage))
        self._le_power_cost.setText(str(self._beancounter.power_cost))
        self._le_threads.setText(str(self._beancounter.default_threads))
        self._le_cpu_speed.setText(str(self._beancounter.default_ghz))

        # ---------------------------------------------------
        #                     End of Init

    # ---------------------------------------------------
    #                   Methods / Slots
    # ---------------------------------------------------

    @staticmethod
    def _layout_horizontal(*args, stretch=0):
        """
        :type stretch: int
        :param stretch: 0: None. 1: Stretch at beginning. 2: Stretch at end. 3: Stretches between all itemes.
        :type args: QtW.QWidget or QtW.QLayout
        :param args: Items to be added to the horizontal layout
        :return: QtW.QHorizontalLayout
        """
        layout = QtW.QHBoxLayout()
        if stretch == 1:
            layout.addStretch()

        for item in args:
            if stretch == 3 and layout.count() != 0:
                layout.addStretch()
            if isinstance(item, QtW.QWidget):
                layout.addWidget(item)
            else:
                layout.addLayout(item)

        if stretch == 2:
            layout.addStretch()

        return layout

    @Slot(str)
    def status_minor(self, text):
        self._status_bar.showMessage(text)

    @Slot(str)
    def status_major(self, text):
        self._status_major.setText(text)

    @Slot(BeanProject)
    def add_proj(self, project):
        new_proj = BeanProjectWidget(project)
        new_proj.setProperty("Title", "project")
        new_proj.merge_pressed.connect(self.open_merge_dialog)
        new_proj.job_details_pressed.connect(self.open_job_details)
        new_proj.node_details_pressed.connect(self.open_node_details)

        self._proj_scroll_layout.addWidget(new_proj)

    @Slot(BeanProject)
    def remove_proj(self, project):
        project.widget.deleteLater()

    @Slot()
    def sort_proj_list(self):
        """
        Re-sorts the project list alphabetically
        :return: None
        """
        projects_list = self._beancounter.projects
        projects_keys = list(projects_list.keys())
        projects_keys.sort()

        # Clear the project layout
        for i in range(self._proj_scroll_layout.count() - 1):
            self._proj_scroll_layout.takeAt(0)

        for proj in projects_keys:
            self._proj_scroll_layout.addWidget(projects_list[proj].widget)

    @Slot(BeanProject)
    def open_merge_dialog(self, proj_main):
        """
        :type proj_main: BeanProject
        :param proj_main: The Project which initiated the merge
        """
        merge_dialog = BCMergeDialog(proj_main, self._beancounter.projects.values(), parent=self)

        dialog_return = merge_dialog.exec_()
        if dialog_return:
            merge_selection = merge_dialog.selection
            self._beancounter.merge_projects(proj_main.name, merge_selection)

    @Slot(dict)
    def open_multimerge_dialog(self, review_queue):
        merge_dialog = BCMultiMergeDialog(review_queue, parent=self)

        if merge_dialog.exec_():
            conflicts = merge_dialog.get_results()
        else:
            self.status_minor("Project Merge cancelled")
            return

        for conflict in conflicts.values():
            # We only need to worry about projects that are switching to their ALT name
            if conflict["use_alt"]:
                self._beancounter.move_jobs(conflict["jobs"], conflict["alt"], conflict["proj"])

        self.sort_proj_list()

    @Slot(BeanProject)
    def open_job_details(self, proj):
        """
        :type proj: BeanProject
        :param proj: The BeanProject to show a job breakdown for.
        """
        if self._proj_details_ui is not None:
            self._proj_details_ui.deleteLater()
        self._proj_details_ui = BCJobDetailsUI(proj,
                                               self._beancounter.default_wattage,
                                               self._beancounter.power_cost,
                                               self._beancounter.default_threads,
                                               self._beancounter.default_ghz,
                                               self)
        _log.debug("Opening job details for %s" % proj.name)

    @Slot(BeanProject)
    @Slot(Bean)
    def open_node_details(self, dataset):
        """
        :type dataset: Bean or BeanProject
        :param dataset: The Bean or BeanProject to show a performance breakdown for.
        """
        if self._node_details_ui is not None:
            self._node_details_ui.deleteLater()
        self._node_details_ui = BCNodeDetailsUI(dataset,
                                                self._beancounter.default_wattage,
                                                self._beancounter.power_cost,
                                                self._beancounter.default_threads,
                                                self._beancounter.default_ghz)
        _log.debug("Opening node details for %s" % dataset.name)

    def open_file_browser(self, dir_mode=False, message=None, current_path=None, sel_filter=None):
        """
        Opens a file/folder browser, returning the user's selection or None if canceled.
        :param dir_mode: When True, open a directory browser instead of a file browser.
        :type dir_mode: Bool
        :param message: Optional message to display in the dialog window.
        :type message: String
        :param current_path: Optional working directory to start the browser in.
        :type current_path: Path
        :param sel_filter: Optional filter to apply to the file browser, eg "Images (*.png *.xpm *.jpg);;Text files (*.txt);;XML files (*.xml)"
        :type sel_filter: String
        :rtype: Path or None
        :return: The selection as a Path, or None.
        """

        if current_path is None:
            current_path = ""
        else:
            current_path = str(current_path.resolve())

        if message is None:
            if dir_mode:
                message = "Select a Directory"
            else:
                message = "Select a File"

        if sel_filter is None:
            sel_filter = ""

        # Switch between browsing for Files and Directories
        if dir_mode:
            selection = Path(QtW.QFileDialog.getExistingDirectory(self, message, current_path))
        else:
            selection = Path(QtW.QFileDialog.getSaveFileName(self, message, current_path, filter=sel_filter)[0])

        # QFileDialog will return an empty path if canceled.  We want to return None instead.
        if selection == Path(""):
            return None
        else:
            return selection

    def update_pulze_path(self, pulze_path):
        """
        Updates UI elements displaying the current Pulze Repository path
        :param pulze_path: A Path pointing to the current Pulze Repository
        :type pulze_path: Path
        """
        path_string = str(pulze_path)
        self._le_path_pulze.setText(path_string)
        self._le_setting_pulze.setText(path_string)

    def update_database_path(self, db_path):
        """
        Updates UI elements displaying the current Pulze Repository path
        :param db_path: A Path pointing to the current BeanCounter Database
        :type db_path: Path
        """
        path_string = str(db_path)
        self._le_path_db.setText(path_string)
        self._le_setting_db.setText(path_string)

    def _scan_dir_handler(self):
        self._btn_scan.setDisabled(True)
        self._btn_scan.hide()
        # self._proj_scrollarea.show()
        self.scan_dir.emit()

    @Slot()
    def scan_dir_reset(self):
        self._btn_scan.show()
        self._btn_scan.setDisabled(False)

    def _export_db_handler(self):
        self.export_db.emit()

    def _list_ui_projects(self):
        count = self._proj_scroll_layout.count()
        widgets = []
        for i in range(count-1):
            widgets.append(self._proj_scroll_layout.itemAt(i))
        _log.debug("UI has %d project widgets \n %s" % (count, widgets))

    def _browse_pulze_handler(self):
        pulze_path = self.open_file_browser(dir_mode=True,
                                            message="Select Pulze Repository",
                                            current_path=self._beancounter.pulze_path)

        if pulze_path is None:
            return

        self._beancounter.pulze_path = pulze_path
        self.update_pulze_path(pulze_path)
        _log.info("Pulze Repository set to %s" % pulze_path.absolute())

    def _browse_db_handler(self):
        db_path = self.open_file_browser(message="Select existing BeanCounter database, or create a new one", sel_filter="BeanCounter Database (*.xml)")

        if db_path is None:
            return

        if db_path.suffix != ".xml":
            db_path = db_path.with_suffix(db_path.suffix + ".xml")

        self._beancounter.database_path = db_path
        self.update_database_path(db_path)
        _log.info("BeanCounter Database set to %s" % db_path.absolute())

    def _default_wattage_handler(self):
        self._beancounter.default_wattage = self._le_power_avg.text()

    def _power_cost_handler(self):
        self._beancounter.power_cost = self._le_power_cost.text()

    def _threads_handler(self):
        self._beancounter.default_threads = self._le_threads.text()

    def _cpu_speed_handler(self):
        self._beancounter.default_ghz = self._le_cpu_speed.text()

    def closeEvent(self, event):
        """
        Reimplementation of the PyQt close handler, to make sure we close any child windows.
        :type event: QtW.QCloseEvent
        :param event: The triggering event
        """
        if self._node_details_ui is not None:
            self._node_details_ui.close()
        if self._proj_details_ui is not None:
            self._proj_details_ui.close()

        self._beancounter.shutdown()

        event.accept()


# ------------------------------
#          Main Class
# ------------------------------
class BeanCounter(QObject):

    status_major = Signal(str)
    status_minor = Signal(str)
    add_proj = Signal(BeanProject)
    sort_proj_list = Signal()
    scan_dir_failed = Signal()
    scan_dir_changed = Signal()
    init_multi_merge = Signal(dict)

    def __init__(self, app):
        super().__init__()

        # ---------------------------------------------------
        #                    Logger Setup
        # ---------------------------------------------------

        # Attach the console logger (DEV ONLY) (JK)
        if not compiled or True:
            console_handler = bean_loggers.LogToConsole()
            console_handler.setLevel(logging.DEBUG)
            _log_root.addHandler(console_handler)

        # ---------------------------------------------------
        #                     App Setup
        # ---------------------------------------------------

        # These will potentially be overwritten by the user settings, when it's loaded
        # self._default_wattage = 200
        # self._default_threads = 30
        # self._default_ghz = 3.4
        # self._power_cost = 0.16
        self._default_wattage = 0
        self._default_threads = 0
        self._default_ghz = 0.0
        self._power_cost = 0.0
        self._config_nodes = {}

        self._projects = {}
        self._pulze_path = None
        self._database_path = None
        self._database = None
        if compiled:
            self._beancounter_directory = Path(os.path.expandvars("%LocalAppData%"), "BDF", "BeanCounter")
        else:
            self._beancounter_directory = Path("./").absolute()

        self._load_settings()
        self._load_node_config()

        self._app = app
        self._beancounter_ui = BeanCounterUI(self, app)
        self._beancounter_ui.scan_dir.connect(self.scan_dir)
        self._beancounter_ui.export_db.connect(self.export_database)
        self.scan_dir_failed.connect(self._beancounter_ui.scan_dir_reset)
        self.scan_dir_changed.connect(self._beancounter_ui.scan_dir_reset)
        self.status_major.connect(self._beancounter_ui.status_major)
        self.status_minor.connect(self._beancounter_ui.status_minor)
        self.add_proj.connect(self._beancounter_ui.add_proj)
        self.sort_proj_list.connect(self._beancounter_ui.sort_proj_list)
        self.init_multi_merge.connect(self._beancounter_ui.open_multimerge_dialog)

        self._beancounter_ui.show()
        # ---------------------------------------------------
        #                     End of Init

    # ---------------------------------------------------
    #                   Methods / Slots
    # ---------------------------------------------------

    def scan_dir(self, path=None):
        """
        Runs _scan_dir() in a thread
        :type path: Path
        :param path: Path to the PulzeRepository directory to be scanned.  If specified, override the path in memory.
        """

        if path is None:
            path = self.pulze_path

        thread_name = "SCAN_DIR"
        thread = threading.Thread(target=self._scan_dir, args=(path,), name=thread_name)
        thread.daemon = True
        thread.start()

    def _scan_dir(self, path):
        """
        Scans the given directory for an archive, then for .json files
        :type path: Path
        :param path: Path to the PulzeRepository directory to be scanned
        """
        pulze_dir = path
        archive_dir = pulze_dir / r"jobs\archive"
        self._projects = {}
        if not archive_dir.exists():
            _log.error("The specified Pulze Repository does not have an archive!")
            self.status_minor.emit("Could not find Pulze Job Archive!")
            self.scan_dir_failed.emit()
            return

        scan_dir_start = time.perf_counter()

        _log.info('Checking for jobs in "%s"...' % archive_dir)

        jobs = self._collect_jobs(archive_dir)
        _log.info("Found %d jobs" % len(jobs))

        review_queue = {}

        for job in jobs:
            job = Bean(job, self._config_nodes)
            try:
                self._projects[job.proj].add_job(job)
            except KeyError:
                self._projects[job.proj] = BeanProject(name=job.proj)
                self._projects[job.proj].add_job(job)
                self.status_minor.emit("Added %s" % job.proj)

            # Detect discrepancies in project code, flag for user review
            if job.proj != job.proj_alt:
                try:
                    review_queue[job.proj][job.proj_alt].append(job)
                except KeyError:
                    if job.proj in review_queue.keys():
                        review_queue[job.proj][job.proj_alt] = [job]
                    else:
                        review_queue[job.proj] = {job.proj_alt: [job]}

        projects_log = "\nProjects:\n"

        proj_keys = list(self._projects.keys())
        proj_keys.sort()
        for project in proj_keys:
            self.add_proj.emit(self._projects[project])

            projects_log += "  - %s\n" % project

        scan_dir_end = time.perf_counter()
        _log.info("Found %d Projects" % len(self._projects.keys()))
        _log.debug(projects_log)

        # Review Queue
        # Should indicate how many other jobs are in each project, if any
        for proj in review_queue.keys():
            for proj_alt in review_queue[proj].keys():
                _log.warning("%d Jobs with PROJ mis-match [%s / %s]!" % (len(review_queue[proj][proj_alt]), proj, proj_alt))
        self.init_multi_merge.emit(review_queue)

        _log.info("Done in %.2f seconds" % (scan_dir_end - scan_dir_start))
        self.status_minor.emit("Found %d Projects in %.2f seconds" % (len(self._projects.keys()), scan_dir_end - scan_dir_start))

        # self.sort_proj_list.emit()  # Redundant, since we are sorting the list before adding any projects to the UI

    def _collect_jobs(self, tgt_dir):
        """
        Scans a directory and its subdirectories for Pulze Render Manager JSON files
        :param tgt_dir:
        :return: A List of Paths to the discovered jobs
        """

        jobs = []

        with os.scandir(tgt_dir) as entries:
            for entry in entries:

                entry = Path(entry)
                # _log.info('Checking "%s"...' % entry.name)

                # Recurse into subdirectories
                if entry.is_dir():
                    jobs = jobs + self._collect_jobs(entry)

                elif entry.suffix == ".json":
                    jobs.append(entry)

        return jobs

    def merge_projects(self, proj_main, proj_list, mode=0):
        """
        :type proj_main: str
        :param proj_main: The name of the Project that initiated the merge
        :type proj_list: list or str
        :param proj_list: The names of Projects selected for merging
        :type mode: int 0-1
        :param mode: 0 = Merge proj_main into the selected project, 1 = Merge the selected project(s) into proj_main
        """

        if mode == 0:
            merge_target = proj_list
            merge_list = proj_main
        else:
            merge_target = proj_main
            merge_list = proj_list

        # Convert name of project to actual BeanProject, creating it if required
        try:
            merge_target = self._projects[merge_target]
        except KeyError:
            self._projects[merge_target] = BeanProject(merge_target)
            self.add_proj(self._projects[merge_target])

        # If we get passed a single project instead of a list, just stuff it in one
        if type(merge_list) is str:
            merge_list = [merge_list]

        for proj_name in merge_list:
            # Convert name of project to actual BeanProject
            proj = self._projects[proj_name]

            for job in proj.jobs:
                job.proj = merge_target.name
                merge_target.add_job(proj.get_job(job))

            # Remove the merged project from memory / UI
            self._beancounter_ui.remove_proj(proj)
            del(self._projects[proj.name])

        merge_target.update_stats()
        merge_target.widget.update_details()

    def move_jobs(self, jobs, proj_dest, proj_src=None):
        """
        Moves the job(s) to the Project specified in proj_dest.  If proj_src is unassigned, then try to find the job(s)
        in the current list of Projects (may be very slow!).
        :type jobs: Bean or list
        :param jobs: The Job or a list of Jobs to move
        :type proj_dest: BeanProject or str
        :param proj_dest: The Project to move jobs into
        :type proj_src: BeanProject or str
        :param proj_src: The Project the job(s) are currently in.  Optional but recommended.
        :return: None
        """
        # _log.debug("move_jobs called with:\njobs: %s\nproj_dest: %s\nproj_src: %s" % (jobs, proj_dest, proj_src))

        if type(jobs) is Bean:
            jobs = [jobs]

        if type(proj_src) is str:
            try:
                proj_src = self._projects[proj_src]
            except KeyError:
                _log.error("Project %s does not exist! Aborting move" % proj_src)
                return

        if type(proj_dest) is str:
            try:
                proj_dest = self._projects[proj_dest]
            except KeyError:
                _log.info("Creating Project %s..." % proj_dest)
                proj_dest = BeanProject(proj_dest)
                self._projects[proj_dest.name] = proj_dest
                self.add_proj.emit(proj_dest)

        if proj_src is None:
            # Maybe it'll be easy?
            try:
                proj_src = self.projects[jobs[0].proj]
            except KeyError:
                # Nope. Here we go...
                x = jobs[0]
                for proj in self.projects.values():
                    if proj.get_job(x.job_id) is None:
                        continue
                    proj_src = proj
                    break
                if proj_src is None:
                    _log.error("Could not find source project for job! Aborting move | %s" % x)
                    return

        for x in jobs:
            job = proj_src.get_job(x.job_id)
            if job is not None:
                job.proj = proj_dest.name
                proj_src.remove_job(x.job_id)
                proj_dest.add_job(job)

        proj_src.update_stats()
        proj_src.widget.update_details()
        proj_dest.update_stats()
        proj_dest.widget.update_details()

        if proj_src.job_count == 0:
            self._beancounter_ui.remove_proj(proj_src)
            del(self._projects[proj_src.name])

    # Saving / Loading

    def _save_settings(self, save_default=False):
        """
        This saves the current user settings to a YAML file
        :param save_default: When True, save as the 'default' (backup) config
        """

        _log.info('Saving Config')

        # Get Settings
        cfg = {"paths": {},
               "defaults": {}}

        # Must convert these to Strings before they can be written, safe_dump will not attempt to serialize complex objs
        cfg["paths"]["pulze_path"] = str(self.pulze_path)
        cfg["paths"]["database_path"] = str(self.database_path)

        # These should already be ints or floats
        cfg["defaults"]["default_wattage"] = self.default_wattage
        cfg["defaults"]["power_cost"] = self.power_cost
        cfg["defaults"]["default_threads"] = self.default_threads
        cfg["defaults"]["default_ghz"] = self.default_ghz

        # Save to disk, adding to manifest if it's a new file
        # Set filename depending on save_default arg
        cfg_name = "beanCounter_settings_default.yaml" if save_default else "beanCounter_settings.yaml"
        cfg_path = Path(self._beancounter_directory, cfg_name)
        add_to_manifest = False
        try:
            if not cfg_path.exists() and not save_default:
                add_to_manifest = True
            with open(file=cfg_path, mode="w") as file:
                yaml.safe_dump(data=cfg, stream=file)
        except IOError:
            _log.exception('Unable to write config to disk!')
            return
        except Exception:
            _log.exception('Unknown error while saving config to disk!')
            return

        # if add_to_manifest:
        #     manifest_path = Path(self._pumpkin_directory, "pumpkin_client.man")
        #     if manifest_path.exists():
        #         with open(manifest_path, "a+") as manifest:
        #             manifest.write("\n\n#%s|%s" % ("CONFIG", cfg_path))

        _log.info('Config saved to %s' % cfg_path)

    def _load_settings(self, path=None):
        """
        Loads the BeanCounter settings config file into memory.  If path is unspecified, try the default location.
        :param path: Optional Path to the settings config to be loaded.
        :type path: Path
        :return: None
        """

        if path is None:
            cfg_path = Path(self._beancounter_directory, "beanCounter_settings.yaml")
        else:
            cfg_path = path

        # Load the file into memory
        _log.info("Loading settings file [%s]" % cfg_path)
        with open(cfg_path) as file:
            cfg = yaml.safe_load(file)

        # Parse the settings
        _log.debug("Parsing settings...")
        try:
            paths = cfg["paths"]
        except KeyError:
            _log.warning("Could not load any Paths from settings file!")
            paths = None

        try:
            defaults = cfg["defaults"]
        except KeyError:
            _log.warning("Could not load any defaults from settings file!")
            defaults = None

        # Paths
        if paths is not None:
            try:
                self.pulze_path = Path(paths["pulze_path"])
            except(KeyError, ValueError):
                _log.warning("Could not load path to Pulze Repository from settings file!")

            try:
                self.database_path = Path(paths["database_path"])
            except(KeyError, ValueError):
                _log.warning("Could not load path to BeanCounter Database from settings file!")

        # Default Settings
        if defaults is not None:
            # WATTS
            try:
                self.default_wattage = defaults["default_wattage"]
            except(KeyError, ValueError):
                _log.warning("Error reading default wattage from settings file, should be an integer!")

            # POWER COST
            try:
                self.power_cost = defaults["power_cost"]
            except(KeyError, ValueError):
                _log.warning("Error reading the cost of power from settings file, should be a float or integer!")

            # THREADS
            try:
                self.default_threads = defaults["default_threads"]
            except(KeyError, ValueError):
                _log.warning("Error reading default threads from settings file, should be an integer!")

            # GHZ
            try:
                self.default_ghz = defaults["default_ghz"]
            except(KeyError, ValueError):
                _log.warning("Error reading default CPU speed from settings file, should be a float or integer!")

    def _load_node_config(self, path=None):
        """
        Loads the node config file into memory.  If path is unspecified, try the default location.
        :param path: Optional Path to the node config to be loaded.
        :type path: Path
        :return: None
        """

        if path is None:
            cfg_path = Path(self._beancounter_directory, "beanCounter_nodeConfig.yaml")
        else:
            cfg_path = path

        _log.info("Loading node config file [%s]" % cfg_path)
        # Load the file into memory
        with open(cfg_path) as file:
            cfg = yaml.load(file, yaml.SafeLoader)

        # Parse the config
        _log.debug("Parsing node config...")

        config_nodes = {}
        for entry in cfg:
            # Check Metadata (currently just the valid_on date)
            try:
                valid_on = int(entry["metadata"]["valid_on"])
                if len(str(valid_on)) != 8:
                    raise ValueError
            except ValueError:
                _log.warning("valid_on date is not a valid integer, should be YYYYMMDD!  Falling back to 20230609")
                valid_on = 20230609
            except KeyError:
                _log.warning("No valid_on date set in this config!  Falling back to 20230609")
                valid_on = 20230609

            # Check Nodes
            nodes = []
            for node in entry["nodes"]:
                # IP
                try:
                    node_ip = str(node["ip"])
                except(ValueError, KeyError):
                    # No point saving a config for a node we can't map
                    _log.warning("Config entry missing node IP!!  Skipping")
                    continue

                # NAME
                try:
                    node_name = str(node["name"])
                except(ValueError, KeyError):
                    _log.warning("Error reading name of %s, will fall back on IP" % node_ip)
                    node_name = node_ip

                # WATTS
                try:
                    node_watts = int(node["watts"])
                except(ValueError, KeyError):
                    _log.warning("Error reading wattage in config for node %s, should be a whole integer" % node_name)
                    node_watts = self._default_wattage

                # THREADS
                try:
                    node_threads = int(node["threads"])
                except(ValueError, KeyError):
                    _log.warning("Error reading threads in config for node %s, should be a whole integer" % node_name)
                    node_threads = self._default_threads

                # GHZ
                try:
                    node_ghz = float(node["ghz"])
                except(ValueError, KeyError):
                    _log.warning("Error reading GHz in config for node %s, should be a float or integer" % node_name)
                    node_ghz = self._default_ghz

                nodes.append({"ip": node_ip,
                              "name": node_name,
                              "watts": node_watts,
                              "threads": node_threads,
                              "ghz": node_ghz})

            for node in nodes:
                config_nodes[node["ip"]] = node

            self._config_nodes[valid_on] = config_nodes
            _log.info("Parsed config information for %d nodes, valid from %d" % (len(nodes), valid_on))

    def export_database(self):
        """
        TEMP
        Writes the currently scanned projects and jobs to an XML file, based on the user's BeanCounter Database setting
        """

        _log.info("Converting projects to XML...")

        db_tree = ETree.ElementTree(ETree.Element("BEANCOUNTER_DATABASE"))
        db_root = db_tree.getroot()
        el_projects = ETree.SubElement(db_root, "PROJECTS")
        for project in self.projects.values():
            el_projects.append(project.convert_to_xml())

        _log.info("Done.")

        self._xml_indent(db_root)

        db_tree.write(self.database_path, encoding="utf-8")

        _log.info("Database saved to %s" % self.database_path)

    def shutdown(self):
        """
        Take care of anything we need to before returning to the UI's closeEvent, such as updating configs or the DB
        :return: True
        """
        _log.info("Shutting down...")
        self._save_settings()
        _log.info("Done")
        return True

    # XML Utilities

    def _xml_indent(self, el, depth=0):
        """
        Formats an XML ETree with newlines and indents.
        :param el: Root element of XML tree.
        :param depth: Used for recursive calls, stores depth in tree.
        :return: None - Operates on existing tree.
        """
        # Prep newline and indent for child elements
        i = "\n" + depth * "\t"

        if len(el):
            # Add newline and additional indent before sub-elements
            if el.text:
                el.text = el.text + i + "\t"
            else:
                el.text = i + "\t"

            # Add newline after closing tag
            el.tail = i
            # Use same variable so that the last element in loop will remain accessible
            for el in el:
                self._xml_indent(el, depth + 1)
            # Done looping, de-indent the last child element in the loop
            el.tail = i

        # If there aren't sub-elements, just add a newline
        else:
            el.text = ""
            if not el.tail or not el.tail.strip():
                el.tail = i

    # ---------------------------------------------------
    #                     Properties
    # ---------------------------------------------------

    @property
    def pulze_path(self):
        return self._pulze_path

    @pulze_path.setter
    def pulze_path(self, path):
        """
        :type path: Path
        :param path: Path to the Desired/Pulze/Repository
        """
        if not isinstance(path, Path):
            _log.error("Expected type Path, but got %s" % type(path))
            return

        self._pulze_path = path
        _log.info("Updated Pulze Path to [%s]" % os.path.expandvars(path))
        self.status_minor.emit("Updated Pulze Path to [%s]" % os.path.expandvars(path))

        # Clear the Projects list, both internally and in the GUI
        for proj in self.projects.values():
            self._beancounter_ui.remove_proj(proj)
        self._projects = {}

        self.scan_dir_changed.emit()

    @property
    def database_path(self):
        return self._database_path

    @database_path.setter
    def database_path(self, path):
        """
        :type path: Path
        :param path: Path to the BeanCounter Database file
        """
        if not isinstance(path, Path):
            _log.error("Expected type Path, but got %s" % type(path))
            return

        self._database_path = path
        _log.info("Updated Database Path to [%s]" % os.path.expandvars(path))
        self.status_minor.emit("Updated Database Path to [%s]" % os.path.expandvars(path))

    @property
    def projects(self):
        return self._projects

    @property
    def default_wattage(self):
        return self._default_wattage

    @default_wattage.setter
    def default_wattage(self, watts):
        """
        :type watts: str or int
        :param watts: The wattage to use for nodes with no config, should be a whole number.
        """
        try:
            self._default_wattage = int(watts)
            _log.info("Updated default wattage to %d" % self.default_wattage)
            self.status_minor.emit("Default Wattage set to %d" % self.default_wattage)
        except ValueError:
            _log.warning("Could not update default wattage, failed to convert %s to int!" % watts)
            self.status_minor.emit("ERROR: Default wattage not an int!")

    @property
    def power_cost(self):
        return self._power_cost

    @power_cost.setter
    def power_cost(self, cost):
        """
        :type cost: float or str
        :param cost: The cost of power in $/kWh
        """
        try:
            self._power_cost = float(cost)
            _log.info("Updated cost of power to $%s/kWh" % str(self.power_cost))
            self.status_minor.emit("Cost of Power set to %s/kWh" % str(self.power_cost))
        except ValueError:
            _log.warning("Could not update power cost, failed to convert %s to float!" % cost)
            self.status_minor.emit("ERROR: Power cost not an int or float!")

    @property
    def default_threads(self):
        return self._default_threads

    @default_threads.setter
    def default_threads(self, threads):
        """
        :type threads: int or str
        :param threads: The CPU thread count to use for nodes with no config, should be a whole number.
        """
        try:
            self._default_threads = int(threads)
            _log.info("Updated default CPU Threads to %s" % str(self.default_threads))
            self.status_minor.emit("Default CPU Threads set to %d" % self.default_threads)
        except ValueError:
            _log.warning("Could not update default CPU Threads, failed to convert %s to int!" % threads)
            self.status_minor.emit("ERROR: CPU Threads not an int!")

    @property
    def default_ghz(self):
        return self._default_ghz

    @default_ghz.setter
    def default_ghz(self, ghz):
        """
        :type ghz: float or str
        :param ghz: The CPU speed to use for nodes with no config, in GHz
        """
        try:
            self._default_ghz = float(ghz)
            _log.info("Updated default CPU Speed to %.1f GHz" % self.default_ghz)
            self.status_minor.emit("Default CPU Speed set to %.1f GHz" % self.default_ghz)
        except ValueError:
            _log.warning("Could not update default CPU Speed, failed to convert %s to float!" % ghz)
            self.status_minor.emit("ERROR: CPU Speed not a float!")


print("Setting up QApplication...")
# Create the Qt Application
app = QtW.QApplication(argv)

print("Setting up BeanCounter...")
# Create and show the UI
beancounter = BeanCounter(app)

print("You should be seeing BeanCounter logs by now")
print("Running QApplication")
# Run the main Qt Loop
sys.exit(app.exec_())
