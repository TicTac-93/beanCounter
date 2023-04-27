# Bean Counter
# A way to generate reports from Pulze Render Manager jobs, including CPU hours, avg frame times, etc.

# This will blossom into a beautiful, useful app.  Just you wait.

# ----------------
# Production Notes
# ----------------
# Duration times are stored as ms
# Timestamps are UNIX standard, but with 3 extra integers at the end??
# -- This seems to be ms, which is unnecessarily precise tbh
# I've profiled the Beans' memory footprint to be only 10MB/1000 JSON files, pretty good.
#
# We will ultimately want to collect and cache data pertaining to:
# -- Rough amount of GHz Hrs spent on project (to be used in cost estimates)
# -- Ability to drill into a project's jobs, getting data on frame counts, avg frame times, est cost per job,
# ---- date submitted / started / completed, and a breakdown of how individual nodes performed per job
# -- Ability to add descriptive title to each project (instead of our shrt nms)
#
# End Notes

# Beans
import bean_loggers

# PySide2
import PySide2.QtWidgets as QtW
from PySide2.QtCore import Qt, QObject, Slot, Signal

# Misc
# from memory_profiler import profile
from sys import argv, exit
from pathlib import Path
import threading
import logging
import time
import json
import sys
import os

# Enable high-DPI scaling
QtW.QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
QtW.QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

# Check if the program has been compiled by PyInstaller
if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
    compiled = True
else:
    compiled = False

# Base logger setup
_log_root = logging.getLogger('BeanCounter')
_log_root.setLevel(logging.DEBUG)
_log = logging.getLogger('BeanCounter.Main')
_log_root.addHandler(bean_loggers.NullHandler())
_log.info('Bean Logger reporting for duty')

version = "DEV"


class DelegateAlignRight(QtW.QStyledItemDelegate):
    """
    Used for styling QTableViews
    This will set cell text alignment to Right
    """
    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.displayAlignment = (Qt.AlignRight | Qt.AlignVCenter)


class BeanTableDateItem(QtW.QTableWidgetItem):
    """
    Custom QTableWidgetItem to handle sorting dates correctly.
    We can actually leave this as an alphanumeric sort so long as we use YYYY-MM-DD-HH-MM format,
    But we'll set this up in case we need it later.
    """
    def __init__(self, value):
        super().__init__(value)

        # We won't be modifying cell values at all, so we'll just keep the value handy in a new var
        self.value = value


class BeanTableFrameItem(QtW.QTableWidgetItem):
    """
    Custom QTableWidgetItem to handle sorting Frame Counts correctly.
    Simply converts the values to int before comparing.
    """
    def __init__(self, value):
        super().__init__(value)

        # We won't be modifying cell values at all, so we'll just keep the value handy in a new var
        self.value = value

    # Custom less-than comparison to make sure this gets turned back into a number
    def __lt__(self, other):
        if isinstance(other, BeanTableFrameItem):
            # Ideally compare it this way
            return int(self.value) < int(other.value)
        else:
            # Fallback to the default method
            return super(QtW.QTableWidgetItem, self).__lt__(other)


class BeanTableFrameTimeItem(QtW.QTableWidgetItem):
    """
    Custom QTableWidgetItem to handle sorting Avg Frame Times correctly.
    Drops any non-numeric chars and then performs a float comparison.
    """
    def __init__(self, value):
        super().__init__(value)

        # We won't be modifying cell values at all, so we'll just keep the value handy in a new var
        self.value = value

    # Custom less-than comparison to make sure this gets turned back into a number
    def __lt__(self, other):
        if isinstance(other, BeanTableFrameTimeItem):
            # Ideally compare it this way
            # Run through the two strings, only keeping numeric and . chars
            approved = "0123456789."
            this_value = ""
            that_value = ""

            for char in self.value:
                this_value += char if char in approved else ""
            for char in other.value:
                that_value += char if char in approved else ""

            return float(this_value) < float(that_value)

        else:
            # Fallback to the default method
            return super(QtW.QTableWidgetItem, self).__lt__(other)


class Bean:
    """
    Stores Pulze job information that we care about
    """

    # TODO: Detect when job statistics are corrupt and re-calculate
    # So far, we've seen jobs w/ aggregate statistics all saved as zero

    def __init__(self, job):
        """
        :type job: Path
        :param job: Path to a Pulze Job JSON file
        """

        self._job_path = job
        self._job_id = None
        self._name = None
        self.proj = None
        self._submitted = None
        self._completed = None
        self._render_time = None
        self._frame_time_avg = None

        with open(job, "r") as file:
            data = json.load(file)
            self._job_id = data["id"]
            self._name = data["name"]
            self.proj = data["metadata"]["project"]["number"]
            self.submitted = data["time"]["submited"]
            self.completed = data["time"]["end"]
            self._frame_count = data["statistic"]["t_completed"]
            self.render_time = data
            self.frame_time = data

    # ---------------------------------------------------
    #                    Properties
    # ---------------------------------------------------
    @property
    def job_id(self):
        return self._job_id

    @property
    def name(self):
        return self._name

    @property
    def submitted(self):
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
        return self._frame_count

    @property
    def render_time(self):
        return self._render_time

    @render_time.setter
    def render_time(self, data):
        """
        :type data: int, dict
        :param data: The render time in seconds or the job's JSON data
        """
        if isinstance(data, int):
            rendertime = data
        elif isinstance(data, dict):
            # Pulze stores times in ms, so we'll drop the last 3 digits
            # If there are only 3 digits... well, round up to 1
            frametime_raw = data["statistic"]["calc_job_work_time"]
            if len(str(frametime_raw)) > 3:
                frametime = int(str(frametime_raw)[:-3])
            else:
                frametime = 1

            rendertime = frametime * self.frame_count

        self._render_time = rendertime

    @property
    def frame_time(self):
        return self._frame_time_avg

    @frame_time.setter
    def frame_time(self, data):
        """
        :type data: int, dict
        :param data: The avg frame time in seconds or the job's JSON data
        """
        if isinstance(data, int):
            frametime = data
        elif isinstance(data, dict):
            # Pulze stores times in ms, so we'll drop the last 3 digits
            # If there are only 3 digits... well, round up to 1
            frametime_raw = data["statistic"]["calc_job_work_time"]
            if len(str(frametime_raw)) > 3:
                frametime = int(str(frametime_raw)[:-3])
            else:
                frametime = 1

        self._frame_time_avg = frametime


class BeanProject:
    """
    Stores the job data for a given project, and provides methods for generating reports.
    """

    def __init__(self, name):
        """
        :type name: String
        :param name: The project name from Pulze
        """
        self.name = name
        self.description = None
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
        :type job_id: String
        :param job_id: ID of the job to be returned
        :return: A Bean, or None if the job is invalid
        """
        try:
            return self._jobs[job_id]
        except KeyError:
            _log.warning("Tried to get Job %s from Project %s, but it doesn't exist!" % job_id, self.name)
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

        for job in self._jobs:
            job = self._jobs[job]

            if time_start is None or job.submitted < time_start:
                time_start = job.submitted

            if time_end is None or job.completed > time_end:
                time_end = job.completed

            time_farm += job.render_time

            time_avg += job.frame_time

        time_avg = time_avg / self.job_count

        self._time_start = time_start
        self._time_end = time_end
        self._time_farm = time_farm
        self._time_avg = time_avg

        self._stats_ready = True


class BPWidget(QtW.QWidget):
    """
    A GUI Widget for each Project entry.
    Works with a corresponding BeanProject to generate project reports, etc.
    """

    merge_toggled = Signal(bool, BeanProject)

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
        self._btn_merge = QtW.QPushButton("MRG")
        self._btn_merge.setObjectName("Merge")
        self._lbl_name = QtW.QLabel(self._name)
        self._collapse_box = QtW.QWidget()
        self._collapse_box.setObjectName("Collapse")
        self._details_box = QtW.QWidget()
        self._details_box.setObjectName("Details")
        self._li_start = LineItem("Started", time.strftime("%Y-%m-%d %H:%M", time.gmtime(self._project.time_start)))
        self._li_end = LineItem("Ended", time.strftime("%Y-%m-%d %H:%M", time.gmtime(self._project.time_end)))
        self._li_jobs = LineItem("Jobs", str(self._project.job_count))
        self._li_hours = LineItem("Farm Time", str(round(self._project.time_farm / 3600, 2)) + " hours")
        self._li_frame_time = LineItem("Avg Frame Time", str(round(self._project.time_avg / 60, 2)) + " minutes")
        self._btn_more = QtW.QPushButton("More Info...")

        # ---------------------------------------------------
        #                   Widget Layout
        # ---------------------------------------------------

        header_layout = QtW.QHBoxLayout()
        self._btn_header.setLayout(header_layout)
        header_layout.addWidget(self._btn_merge)
        header_layout.addWidget(self._lbl_name)
        header_layout.addStretch()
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

        layout_options = QtW.QHBoxLayout()
        layout_options.addStretch()
        layout_options.addWidget(self._btn_more)
        self._layout_collapse.addLayout(layout_options)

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
        
        """

        # Layout margins have to be hardcoded
        self._layout_main.setSpacing(0)
        self._layout_main.setMargin(0)
        self._layout_collapse.setSpacing(5)
        self._layout_collapse.setMargin(5)
        self._layout_details.setSpacing(0)
        self._layout_details.setMargin(5)

        # Buttons
        self._btn_merge.setFixedSize(30, 30)
        self._btn_merge.setCheckable(True)
        self._btn_merge.hide()

        self.setStyleSheet(style)

        self._collapse_box.hide()

        # ---------------------------------------------------
        #                  Widget Connections
        # ---------------------------------------------------

        self._btn_header.clicked.connect(self._rollout_handler)
        self._btn_more.clicked.connect(self._more_handler)
        self._btn_merge.toggled.connect(self._merge_btn_handler)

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

            # TEMP -- Log some info from the project
            # output = ("%s -- " % self._project.name)
            # output += ("Jobs: %d" % self._project.job_count)
            # output += (", Started: %s" % time.strftime("%Y-%m-%d %H:%M", time.gmtime(self._project.time_start)))
            # output += (", Ended: %s" % time.strftime("%Y-%m-%d %H:%M", time.gmtime(self._project.time_end)))
            # output += (", Farm Time: %s hours" % str(round(self._project.time_farm / 3600, 2)))
            # output += (", Avg Frame Time: %s minutes" % str(round(self._project.time_avg / 60, 2)))

            # _log.info(output)

    def _more_handler(self):
        self._more_details_window = BPDetailsUI(self._project)

    @Slot(bool)
    def set_merge_mode(self, state):
        if state:
            self._btn_merge.show()
        else:
            # Reset state when exiting Merge Mode
            self._btn_merge.setChecked(False)
            self.repaint()
            self._btn_merge.hide()

    def _merge_btn_handler(self):
        self.merge_toggled.emit(self._btn_merge.isChecked(), self._project)

    def _update_details(self):
        self._li_start.set_value(time.strftime("%Y-%m-%d %H:%M", time.gmtime(self._project.time_start)))
        self._li_end.set_value(time.strftime("%Y-%m-%d %H:%M", time.gmtime(self._project.time_end)))
        self._li_jobs.set_value(self._project.job_count)
        self._li_hours.set_value(str(round(self._project.time_farm / 3600, 2)) + " hours")
        self._li_frame_time.set_value(str(round(self._project.time_avg / 60, 2)) + " minutes")


class BPDetailsUI(QtW.QWidget):
    """
    A pop-up window used to display more detailed information about a project, such as
    statistics for individual jobs, node performance.
    """
    # TODO: Figure out how to make this window a child of the main GUI so it doesn't keep the app alive

    def __init__(self, project):
        """
        :type project: BeanProject
        :param project: The BeanProject to break down
        """
        super().__init__(None)

        self._project = project

        self._name = self._project.name
        self._layout_main = QtW.QVBoxLayout()
        self.setLayout(self._layout_main)
        self.setObjectName("ProjectDetailsMain")

        # ---------------------------------------------------
        #                 Widget Construction
        # ---------------------------------------------------

        self._tbl_jobs = QtW.QTableWidget()
        self._tbl_jobs.setRowCount(self._project.job_count)
        self._tbl_jobs.setColumnCount(6)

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

        # Column titles and sizing
        self._tbl_jobs.setHorizontalHeaderLabels(["Job Name", "Date", "Frames", "Avg Time", "Cost", "$/Frame"])
        header = self._tbl_jobs.horizontalHeader()
        header.setSectionResizeMode(0, QtW.QHeaderView.Stretch)
        header.setSectionResizeMode(1, QtW.QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QtW.QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QtW.QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QtW.QHeaderView.ResizeToContents)
        header.setSectionResizeMode(5, QtW.QHeaderView.ResizeToContents)

        self._tbl_jobs.setMinimumSize(500, 250)

        # ---------------------------------------------------
        #                  Table Population
        # ---------------------------------------------------

        i = 0
        self._tbl_jobs.setSortingEnabled(False)
        jobs = self._project.jobs
        for job in jobs:
            job = jobs[job]
            self._tbl_jobs.setItem(i, 0,
                                   QtW.QTableWidgetItem(job.name))
            self._tbl_jobs.setItem(i, 1,
                                   BeanTableDateItem(time.strftime("%Y-%m-%d %H:%M", time.gmtime(job.submitted))))
            self._tbl_jobs.setItem(i, 2,
                                   BeanTableFrameItem(str(job.frame_count)))
            self._tbl_jobs.setItem(i, 3,
                                   BeanTableFrameTimeItem("%.2f min" % (job.frame_time / 60.0)))
            self._tbl_jobs.setItem(i, 4,
                                   QtW.QTableWidgetItem("CALC COST"))
            self._tbl_jobs.setItem(i, 5,
                                   QtW.QTableWidgetItem("CALC COST"))

            i += 1

        self._tbl_jobs.setSortingEnabled(True)

        self.setWindowTitle("%s Job Details" % self._name)
        self.show()

        # ---------------------------------------------------
        #                    End of Init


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


# TODO: Spawn dialog when in Merge Mode to choose master project
class BeanCounterUI(QtW.QMainWindow):
    """
    The main UI for BeanCounter
    """

    scan_dir = Signal(Path)
    merge_mode = Signal(bool)

    def __init__(self, beancounter, app, parent=None):
        """
        :type beancounter: BeanCounter
        :param beancounter: The BeanCounter instance that spawned this UI
        :param app: The Qt App
        :param parent: Qt Parent, typically None
        """
        super().__init__(parent)

        self._beancounter = beancounter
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
        self._btn_browse_repo = QtW.QPushButton("Browse...")
        self._lbl_archive = QtW.QLabel("Pulze Job Archive:")
        self._le_path_archive = QtW.QLineEdit()
        self._le_path_archive.setObjectName("ReadOnly")
        self._lbl_db = QtW.QLabel("BeanCounter Database:")
        self._le_path_db = QtW.QLineEdit()
        self._le_path_db.setObjectName("ReadOnly")

        self._btn_scan = QtW.QPushButton("Scan Pulze Jobs")
        self._btn_scan.setObjectName("scanBtn")

        # Projects
        self._lbl_projects = QtW.QLabel("Projects:")
        self._lbl_projects.setObjectName("projectLabel")

        # Project Scroll Area
        self._proj_scroll = QtW.QScrollArea()
        self._proj_scroll_widget = QtW.QWidget()
        self._proj_scroll_widget.setObjectName("scrollWidget")
        self._proj_scroll_layout = QtW.QVBoxLayout()

        self._btn_merge = QtW.QPushButton("Merge Projects...")
        self._btn_count = QtW.QPushButton("Count Beans ->")

        # ---------------------------------------------------
        #                   Widget Layout
        # ---------------------------------------------------

        # Main Layout
        layout = QtW.QVBoxLayout(main_widget)
        layout.setObjectName("mainLayout")
        self._status_bar.addWidget(self._status_major)

        # Path Layout
        archive_layout = QtW.QHBoxLayout()
        archive_layout.addWidget(self._lbl_archive)
        archive_layout.addWidget(self._le_path_archive)
        db_layout = QtW.QHBoxLayout()
        db_layout.addWidget(self._lbl_db)
        db_layout.addWidget(self._le_path_db)
        layout.addLayout(archive_layout)
        layout.addLayout(db_layout)
        layout.addWidget(self._btn_scan)

        # Projects Layout
        proj_layout = QtW.QVBoxLayout()
        proj_layout.addWidget(self._lbl_projects)

        # Projects Scroll
        # Use second layout so we can add a stretch after our layout contents
        proj_scroll_layout2 = QtW.QVBoxLayout()
        proj_scroll_layout2.setObjectName("scrollLayout2")
        self._proj_scroll_widget.setLayout(proj_scroll_layout2)
        proj_scroll_layout2.addLayout(self._proj_scroll_layout)
        proj_scroll_layout2.addStretch()
        self._proj_scroll.setWidget(self._proj_scroll_widget)
        self._proj_scroll.show()

        proj_layout.addWidget(self._proj_scroll)
        layout.addLayout(proj_layout)
        # layout.addStretch()

        # Projects Controls
        proj_controls_layout = QtW.QHBoxLayout()
        proj_controls_layout.addWidget(self._btn_merge)
        proj_controls_layout.addStretch()
        proj_controls_layout.addWidget(self._btn_count)
        layout.addLayout(proj_controls_layout)

        # Status Layout
        layout.addWidget(self._status_bar)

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

            #ReadOnly {
                background: rgba(0,0,0,0);
                border: none;
                color: #111111;
                text-align: left;
            }

            #projectLabel {
                font: 14px;
            }
            
            #scrollWidget {
            }

            #scanBtn {
            }

        """
        self.setStyleSheet(style)

        # Layout margins have to be hardcoded
        proj_scroll_layout2.setMargin(10)
        proj_scroll_layout2.setSpacing(10)
        self._proj_scroll.setWidgetResizable(True)
        self._proj_scroll.setMinimumSize(200, 150)

        # Directories
        self._le_path_archive.setReadOnly(True)
        self._le_path_archive.setText("Path/To/Pulze/Repository")
        self._le_path_archive.setCursorPosition(0)
        self._le_path_db.setReadOnly(True)
        self._le_path_db.setText("Path/To/BeanCounter/Database.xml")
        self._le_path_db.setCursorPosition(0)

        # Buttons
        self._btn_count.setDisabled(True)
        self._btn_merge.setCheckable(True)

        # Resize window to default
        self.resize(300, 400)

        # ---------------------------------------------------
        #                 Widget Connections
        # ---------------------------------------------------

        self._btn_scan.pressed.connect(self.scan_dir_handler)
        self._btn_merge.toggled.connect(self.merge_mode_handler)

        # ---------------------------------------------------
        #                     End of Init

    # ---------------------------------------------------
    #                   Methods / Slots
    # ---------------------------------------------------

    def scan_dir_handler(self):
        self._btn_scan.setDisabled(True)
        # self._btn_scan.hide()
        # self._proj_scrollarea.show()
        self.scan_dir.emit(Path(r"D:\Josh\Documents\_BDF\Dev\python\beanCounter\testDir\PulzeRepository"))

    def merge_mode_handler(self):
        self.merge_mode.emit(self._btn_merge.isChecked())

    @Slot(BeanProject)
    def add_proj(self, project):
        new_proj = BPWidget(project)
        new_proj.setProperty("Title", "project")

        # Merge Mode connections
        self.merge_mode.connect(new_proj.set_merge_mode)
        new_proj.merge_toggled.connect(self._beancounter.merge_queuer)

        self._proj_scroll_layout.addWidget(new_proj)

    @Slot(str)
    def status_minor(self, text):
        self._status_bar.showMessage(text)

    @Slot(str)
    def status_major(self, text):
        self._status_major.setText(text)

    # ---------------------------------------------------
    #                Properties / Slots
    # ---------------------------------------------------


class BeanCounter(QObject):

    status_major = Signal(str)
    status_minor = Signal(str)
    add_proj = Signal(BeanProject)

    def __init__(self, app):
        super().__init__()

        self._app = app
        self._beancounter_ui = BeanCounterUI(self, app)
        self._beancounter_ui.scan_dir.connect(self.scan_dir)
        self.status_major.connect(self._beancounter_ui.status_major)
        self.status_minor.connect(self._beancounter_ui.status_minor)
        self.add_proj.connect(self._beancounter_ui.add_proj)

        self._merge_queue = {}

        self._projects = {}

        # ---------------------------------------------------
        #                    Logger Setup
        # ---------------------------------------------------

        # Attach the console logger (DEV ONLY)
        if not compiled:
            _log_root.addHandler(bean_loggers.LogToConsole())

        self._beancounter_ui.show()
        # ---------------------------------------------------
        #                     End of Init

    # ---------------------------------------------------
    #                   Methods / Slots
    # ---------------------------------------------------

    def scan_dir(self, path):
        """
        Runs _scan_dir() in a thread
        :type path: Path
        :param path: Path to the PulzeRepository directory to be scanned
        """

        thread_name = "SCAN_DIR"
        thread = threading.Thread(target=self._scan_dir, args=(path,), name=thread_name)
        thread.daemon = True
        thread.start()

    def _scan_dir(self, path):
        """
        :type path: Path
        :param path: Path to the PulzeRepository directory to be scanned
        """
        pulze_dir = path
        archive_dir = pulze_dir / r"jobs\archive"

        scan_dir_start = time.perf_counter()

        _log.info('Checking for jobs in "%s"...' % archive_dir)

        jobs = self._collect_jobs(archive_dir)
        _log.info("Found %d jobs" % len(jobs))

        for job in jobs:
            job = Bean(job)
            try:
                self._projects[job.proj].add_job(job)
            except KeyError:
                self._projects[job.proj] = BeanProject(name=job.proj)
                self._projects[job.proj].add_job(job)
                self.status_minor.emit("Added %s" % job.proj)

        projects_log = "\nProjects:\n"
        for project in self._projects:

            self.add_proj.emit(self._projects[project])

            projects_log += "  - %s\n" % project

        scan_dir_end = time.perf_counter()
        _log.info("Found %d Projects" % len(self._projects.keys()))
        _log.debug(projects_log)

        _log.info("Done in %.2f seconds" % (scan_dir_end - scan_dir_start))
        self.status_minor.emit("Found %d Projects in %.2f seconds" % (len(self._projects.keys()), scan_dir_end - scan_dir_start))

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

    @Slot(bool, BeanProject)
    def merge_queuer(self, state, project):
        """
        Adds and Removes projects from the merge queue
        :type state: bool
        :param state: If True, add the project to the merge queue.  Otherwise remove it.
        :type project: BeanProject
        :param project: The project to add/remove
        """

        if state:
            self._merge_queue[project.name] = project
            # _log.debug("Added %s to the Merge Queue %s" % (project.name, self._merge_queue.keys()))
        else:
            try:
                del(self._merge_queue[project.name])
                # _log.debug("Removed %s from the Merge Queue %s" % (project.name, self._merge_queue.keys()))
            except KeyError:
                _log.warning("Tried to remove %s from Merge Queue, but it wasn't there!" % project.name)

    # ---------------------------------------------------
    #                     Properties
    # ---------------------------------------------------


def main():
    # Create the Qt Application
    app = QtW.QApplication(argv)

    # Create and show the UI
    beancounter = BeanCounter(app)

    # Run the main Qt Loop
    exit(app.exec_())


main()
