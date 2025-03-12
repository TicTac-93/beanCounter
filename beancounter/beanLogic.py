# Bean Counter
# A way to generate reports from Pulze Render Manager jobs.

# Beans
# import beanUI as bUI
import beanVars as bVars

# PySide2
from PySide6.QtCore import QObject, Slot, Signal

# Misc
import xml.etree.ElementTree as ETree
from pathlib import Path
import threading
import logging
import time
import yaml
import json
import os

_log = logging.getLogger('BeanCounter.Logic')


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
#          Main Class
# ------------------------------
class BeanCounter(QObject):

    _projects: dict[str, BeanProject]
    status_minor = Signal(str)
    add_proj = Signal(BeanProject)
    sort_proj_list = Signal()
    scan_dir_failed = Signal()
    scan_dir_changed = Signal()
    init_multi_merge = Signal(dict)
    prog_show = Signal(int, int)
    prog_hide = Signal()
    prog_set_value = Signal(int)
    set_ui_lock = Signal(bool)
    enable_send_to_db = Signal()

    def __init__(self, app):
        super().__init__()
        import beanUI as bUI

        # ---------------------------------------------------
        #                    Logger Setup
        # ---------------------------------------------------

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
        if bVars.compiled:
            self._beancounter_directory = Path(os.path.expandvars(r"%LocalAppData%"), "BDF", "BeanCounter")
        else:
            self._beancounter_directory = Path(__file__).parent

        self._load_settings()
        self._load_node_config()

        self._app = app
        self._beancounter_ui = bUI.BeanCounterUI(self, app)
        self._beancounter_ui.scan_dir.connect(self.scan_dir)
        self._beancounter_ui.export_db.connect(self.export_database)
        self.scan_dir_failed.connect(self._beancounter_ui.scan_dir_reset)
        self.scan_dir_changed.connect(self._beancounter_ui.scan_dir_reset)
        self.status_minor.connect(self._beancounter_ui.status_minor)
        self.prog_show.connect(self._beancounter_ui.status_progress_show)
        self.prog_hide.connect(self._beancounter_ui.status_progress_hide)
        self.set_ui_lock.connect(self._beancounter_ui.set_lock)
        self.enable_send_to_db.connect(self._beancounter_ui.enable_send_to_db)
        self.prog_set_value.connect(self._beancounter_ui.status_prog_set_value)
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
        self.set_ui_lock.emit(True)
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
        self.prog_show.emit(len(jobs), 0)
        _log.info("Found %d jobs" % len(jobs))

        review_queue = {}

        i = 0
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

            i += 1
            self.prog_set_value.emit(i)

        self.prog_hide.emit()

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

        if len(review_queue.keys()) > 0:
            self.init_multi_merge.emit(review_queue)

        _log.info("Done in %.2f seconds" % (scan_dir_end - scan_dir_start))
        self.status_minor.emit("Found %d Projects in %.2f seconds" % (len(self._projects.keys()), scan_dir_end - scan_dir_start))

        self.set_ui_lock.emit(False)
        self.enable_send_to_db.emit()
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

        _log.debug("merge_projects called with proj_main=%s, proj_list=%s, mode=%d" % (proj_main, proj_list, mode))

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

            for job in proj.jobs.values():
                job.proj = merge_target.name
                merge_target.add_job(job)

            # Remove the merged project from memory / UI
            self._beancounter_ui.remove_proj(proj)
            del self._projects[proj.name]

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

