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
# End Notes

# Beans
import bean_loggers

# PySide2
import PySide2.QtWidgets as QtW
from PySide2.QtCore import Qt, QObject, Slot, Signal

# Misc
# from memory_profiler import profile
# from datetime import datetime
from sys import argv, exit
from pathlib import Path
# import threading
import logging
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
_log.info('Pumpkin Logger reporting for duty')

version = "DEV"


class BeanCounterUI(QtW.QMainWindow):

    scan_dir = Signal(Path)

    def __init__(self, beancounter, app, parent=None):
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

        # Path Selection
        self._btn_browse = QtW.QPushButton("Browse...")
        self._le_directory = QtW.QLineEdit(r"Path\To\PulzeRepository")
        self._le_directory.setObjectName("scanPath")

        # Projects
        self._lbl_projects = QtW.QLabel("Projects:")
        self._lbl_projects.setObjectName("projectLabel")
        self._btn_scan = QtW.QPushButton("Scan Directory")
        self._btn_scan.setObjectName("scanBtn")

        # Project Scroll Area
        self._proj_scroll = QtW.QScrollArea()
        self._proj_scroll_widget = QtW.QWidget()
        self._proj_scroll_layout = QtW.QVBoxLayout()

        self._btn_count = QtW.QPushButton("Count Beans")

        # ---------------------------------------------------
        #                   Widget Layout
        # ---------------------------------------------------

        # Main Layout
        layout = QtW.QVBoxLayout(main_widget)
        layout.setObjectName("mainLayout")

        # Path Layout
        path_layout = QtW.QHBoxLayout()
        path_layout.addWidget(self._btn_browse)
        path_layout.addWidget(self._le_directory)
        layout.addLayout(path_layout)

        # Projects Layout
        proj_layout = QtW.QVBoxLayout()
        proj_layout.setObjectName("projLayout")
        proj_layout.addWidget(self._btn_scan)
        layout.addWidget(self._lbl_projects)

        # Projects Scroll
        # Use second layout so we can add a stretch after our layout contents
        proj_scroll_layout2 = QtW.QVBoxLayout()
        self._proj_scroll_widget.setLayout(proj_scroll_layout2)
        proj_scroll_layout2.addLayout(self._proj_scroll_layout)
        proj_scroll_layout2.addStretch()
        self._proj_scroll.setWidget(self._proj_scroll_widget)
        self._proj_scroll.show()

        proj_layout.addWidget(self._proj_scroll)
        layout.addLayout(proj_layout)
        # layout.addStretch()

        # Run Layout
        run_layout = QtW.QHBoxLayout()
        run_layout.addStretch()
        run_layout.addWidget(self._btn_count)
        run_layout.addStretch()
        layout.addLayout(run_layout)

        # Status Layout
        layout.addWidget(self._status_bar)

        # ---------------------------------------------------
        #                   Widget Styling
        # ---------------------------------------------------

        # Window Setup
        self.setWindowTitle("Bean Counter - v%s" % version)

        self._btn_count.setDisabled(True)

        # Main Style Sheet
        style = """
        
        QLayout {
            margin: 0px;
            spacing: 5px;
        }
        
        #mainLayout {
            margin: 10px;
        }
        
        #scanPath {
            min-width: 150px;
        }
        
        #projLayout {
        }
        
        #projectLabel {
            font: 14px;
        }
        
        #scanBtn {
        }
        
        """
        self.setStyleSheet(style)

        self._proj_scroll.setWidgetResizable(True)
        self._proj_scroll.setMinimumSize(200, 150)

        self.resize(0, 0)

        # ---------------------------------------------------
        #                 Widget Connections
        # ---------------------------------------------------

        self._btn_scan.pressed.connect(self.scan_dir_handler)

        # ---------------------------------------------------
        #                     End of Init

    # ---------------------------------------------------
    #                  Methods / Slots
    # ---------------------------------------------------

    def scan_dir_handler(self):
        self._btn_scan.setDisabled(True)
        # self._btn_scan.hide()
        # self._proj_scrollarea.show()
        self.scan_dir.emit(Path(r"D:\Josh\Documents\_BDF\Dev\python\beanCounter\testDir\PulzeRepository"))

    @Slot(str)
    def add_proj(self, text):
        new_proj = QtW.QLabel(text)
        new_proj.setProperty("Title", "project")
        self._proj_scroll_layout.addWidget(new_proj)

    # ---------------------------------------------------
    #                Properties / Slots
    # ---------------------------------------------------


class BeanCounter(QObject):

    def __init__(self, app):
        super().__init__()

        self._app = app
        self._beancounter_ui = BeanCounterUI(self, app)
        self._beancounter_ui.scan_dir.connect(self._scan_dir)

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

    def _scan_dir(self, path):
        """
        :type path: Path
        :param path: Path to the PulzeRepository directory to be scanned
        """
        pulze_dir = path
        archive_dir = pulze_dir / r"jobs\archive"

        _log.info('Checking for jobs in "%s"...' % archive_dir)
        jobs = self._collect_jobs(archive_dir)
        _log.info("Found %d jobs" % len(jobs))

        jobs_data = {}
        for job in jobs:
            job = Bean(job)
            try:
                jobs_data[job.proj][job.job_id] = job
            except KeyError:
                jobs_data[job.proj] = {}
                jobs_data[job.proj][job.job_id] = job

        projects = []
        projects_log = "\nProjects:\n"
        for proj in jobs_data:
            projects.append(proj)
            self._beancounter_ui.add_proj(proj)

            projects_log += "  - %s\n" % proj

        _log.info("Found %d Projects" % len(projects))
        _log.debug(projects_log)

        _log.info("Done")

        return jobs_data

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

    # ---------------------------------------------------
    #                     Properties
    # ---------------------------------------------------


class Bean:
    """
    Stores Pulze job information that we care about
    """

    def __init__(self, job):
        """
        :type job: Path
        :param job: Path to a Pulze Job JSON file
        """

        self._job_path = job
        self._job_info = {"id": None,
                          "name": None,
                          "proj": None,
                          "submitted": None,
                          "completed": None,
                          "render time": None,
                          "frame time": None}

        with open(job, "r") as file:
            data = json.load(file)
            self.job_id = data["id"]
            self.name = data["name"]
            self.proj = data["metadata"]["project"]["number"]
            self.submitted = data["time"]["submited"]
            self.completed = data["time"]["end"]
            self.render_time = data
            self.frame_time = data

    # ---------------------------------------------------
    #                    Properties
    # ---------------------------------------------------
    def _get_job_id(self):
        return self._job_info["id"]

    def _set_job_id(self, job_id):
        """
        :type job_id: str
        :param job_id: The Job's Pulze ID
        """
        self._job_info["id"] = job_id

    job_id = property(_get_job_id, _set_job_id)

    def _get_name(self):
        return self._job_info["name"]

    def _set_name(self, name):
        """
        :type name: str
        :param name: The Job's human-readable name
        """
        self._job_info["name"] = name

    name = property(_get_name, _set_name)

    def _get_proj(self):
        return self._job_info["proj"]

    def _set_proj(self, proj):
        """
        :type proj: str
        :param proj: The Job's project code
        """
        self._job_info["proj"] = proj

    proj = property(_get_proj, _set_proj)

    def _get_submitted(self):
        return self._job_info["submitted"]

    def _set_submitted(self, timestamp):
        """
        :type timestamp: int
        :param timestamp: A UNIX timestamp for when the job was submitted
        """
        # If we have ms in the timestamp, toss 'em
        if len(str(timestamp)) > 10:
            timestamp = int(str(timestamp)[:10])
        self._job_info["submitted"] = timestamp

    submitted = property(_get_submitted, _set_submitted)

    def _get_completed(self):
        return self._job_info["completed"]

    def _set_completed(self, timestamp):
        """
        :type timestamp: int
        :param timestamp: A UNIX timestamp for when the job completed
        """
        # If we have ms in the timestamp, toss 'em
        if len(str(timestamp)) > 10:
            timestamp = int(str(timestamp)[:10])
        self._job_info["completed"] = timestamp

    completed = property(_get_completed, _set_completed)

    def _get_render_time(self):
        return self._job_info["render time"]

    def _set_render_time(self, data):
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
            frames = data["statistic"]["t_all"]
            rendertime = frametime * frames

        self._job_info["render time"] = rendertime

    render_time = property(_get_render_time, _set_render_time)

    def _get_frame_time(self):
        return self._job_info["frame time"]

    def _set_frame_time(self, data):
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

        self._job_info["frame time"] = frametime

    frame_time = property(_get_frame_time, _set_frame_time)


def main():
    # Create the Qt Application
    app = QtW.QApplication(argv)

    # Create and show the UI
    beancounter = BeanCounter(app)

    # Run the main Qt Loop
    exit(app.exec_())


main()
