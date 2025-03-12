# bL.Bean Counter UI classes

import beanVars as bVars
from beanFormatting import *
from beanStyles import *
import beanLogic as bL

# PySide2
import PySide6.QtWidgets as QtW
from PySide6.QtCore import Qt, Slot, Signal

# Misc
from pathlib import Path
from hashlib import md5
import clipboard
import logging
import time

_log = logging.getLogger('BeanCounter.UI')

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
        self._layout_main.setContentsMargins(5, 5, 5, 5)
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

        _log.debug \
            ("Widget initialized with PROJ: %s | ALT: %s | JOBS: %d | ID: %s" % (proj, alt, job_count, conflict_id))

        self._proj = proj
        self._alt = alt
        self._job_count = job_count
        self._id = conflict_id
        self._use_alt = True

        # Widget construction (keep it simple)
        self._btn_proj = QtW.QPushButton()
        self._btn_alt = QtW.QPushButton()
        self._lbl_mid1 = QtW.QLabel("<-")
        self._lbl_mid2 = QtW.QLabel("%d Jobs" % self._job_count)
        self._lbl_mid3 = QtW.QLabel("->")

        layout = QtW.QHBoxLayout()
        layout.addWidget(self._btn_proj)
        layout.addStretch()
        layout.addWidget(self._lbl_mid1)
        layout.addWidget(self._lbl_mid2)
        layout.addWidget(self._lbl_mid3)
        layout.addStretch()
        layout.addWidget(self._btn_alt)

        self.setLayout(layout)

        # Widget Styling, as needed
        layout.setContentsMargins(0, 0, 0, 0)
        self._btn_proj.setFixedSize(50, 35)
        self._btn_alt.setFixedSize(50, 35)
        self._lbl_mid1.hide()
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
            self._lbl_mid1.hide()
            self._lbl_mid3.show()
        else:
            self._use_alt = False
            self._btn_proj.setChecked(True)
            self._btn_alt.setChecked(False)
            self._lbl_mid3.hide()
            self._lbl_mid1.show()

        self.state_changed.emit(self._id, self._use_alt)


class BCTableWidget(QtW.QTableWidget):
    """
    Add some context menu actions to the QTableWidget
    """

    request_job_details = Signal(bL.Bean)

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
        bL.Bean = self.item(self._menu_cell.row(), 0).job_bean
        if bL.Bean is not None:
            self.request_job_details.emit(bL.Bean)
            _log.info("Getting details for %s" % bL.Bean.name)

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
    Works with a corresponding bL.BeanProject to generate project reports, etc.
    """

    merge_pressed = Signal(bL.BeanProject)
    job_details_pressed = Signal(bL.BeanProject)
    node_details_pressed = Signal(bL.BeanProject)

    def __init__(self, project, parent=None):
        """
        :type project: bL.BeanProject
        :param project: The corresponding bL.BeanProject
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
        self._layout_main.setContentsMargins(0, 0, 0, 0)
        self._layout_collapse.setSpacing(5)
        self._layout_collapse.setContentsMargins(5, 5, 5, 5)
        self._layout_details.setSpacing(0)
        self._layout_details.setContentsMargins(5, 5, 5, 5)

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
    # TODO: Add column for resolution
    # TODO: Add column visibility selector

    def __init__(self, project, default_watts, power_cost, default_threads, default_ghz, main_ui):
        """
        :type project: bL.BeanProject
        :param project: The bL.BeanProject to break down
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
        self._tbl_jobs.setHorizontalHeaderLabels \
            (["Job Name", "Date", "Frames", "Avg Time", "GHz-Hrs", "Cost", "$/Frame"])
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
        :type dataset: bL.Bean or bL.BeanProject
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

        if isinstance(dataset, bL.BeanProject):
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

        elif isinstance(dataset, bL.Bean):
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
            raise TypeError("Expected either a bL.Bean or bL.BeanProject, got %s" % type(dataset))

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
        :type proj_main: bL.BeanProject, str
        :param proj_main: The project which initiated the merge, either a bL.BeanProject or its name as a string.
        Will be excluded from the selection list.
        :type proj_list: list[bL.BeanProject], list[str]
        :param proj_list: A list of projects to offer as options, either as BeanProjects or strings.
        :param parent:
        """

        super().__init__(parent)
        self.setWindowFlags(self.windowFlags()
                            & ~Qt.WindowContextHelpButtonHint)
        self.setWindowTitle("Merge Projects")

        self._selection = None
        self._mode = None

        if isinstance(proj_main, bL.BeanProject):
            self._proj_main = proj_main.name
        elif type(proj_main) is str:
            self._proj_main = proj_main
        else:
            raise TypeError("Was expecting a string or bL.BeanProject, got %s" % type(proj_main))

        self.setWindowTitle("Merge %s" % self._proj_main)

        self._proj_list = []
        for item in proj_list:
            if isinstance(item, bL.BeanProject):
                if item.name == self._proj_main:
                    continue
                self._proj_list.append(item.name)
            elif type(item) is str:
                if item == self._proj_main:
                    continue
                self._proj_list.append(item)
            else:
                raise TypeError("Was expecting a string or bL.BeanProject, got %s" % type(proj_main))

        # ---------------------------------------------------
        #                 Widget Construction
        # ---------------------------------------------------

        self._list_widget = QtW.QListWidget()
        self._list_widget.addItems(self._proj_list)
        self._btn_merge = QtW.QPushButton("Select Projects...")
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

        self._btn_merge.setDisabled(True)
        self._list_widget.setSortingEnabled(True)
        self._list_widget.sortItems()
        self._list_widget.setSelectionMode(QtW.QAbstractItemView.SelectionMode.ExtendedSelection)

        # ---------------------------------------------------
        #                 Widget Connections
        # ---------------------------------------------------

        self._list_widget.itemSelectionChanged.connect(self._selection_handler)
        self._btn_merge.clicked.connect(self._merge_handler)
        self._btn_cancel.clicked.connect(self.reject)

        # ---------------------------------------------------
        #                   End of Init

    def _selection_handler(self):
        items = self._list_widget.selectedItems()
        count = len(items)
        if count == 0:
            self._btn_merge.setDisabled(True)
            self._btn_merge.setText("Select Projects...")
        elif count == 1:
            self._btn_merge.setDisabled(False)
            self._btn_merge.setText("Merge %s into %s" % (self._proj_main, items[0].text()))
            self._mode = 0
        else:
            self._btn_merge.setDisabled(False)
            self._btn_merge.setText("Merge Selection into %s" % self._proj_main)
            self._mode = 1

    def _merge_handler(self):
        self._selection = []
        for item in self._list_widget.selectedItems():
            self._selection.append(item.text())

        self.accept()

    @property
    def selection(self) -> list:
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
        layout.setObjectName("mainLayout")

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
        scroll_wrapper.setContentsMargins(10, 10, 10, 10)
        scroll_wrapper.setSpacing(10)
        self._scroll.setWidgetResizable(True)
        self._scroll.setMinimumSize(250, 300)

        self.setStyleSheet(style_main)

        # ---------------------------------------------------
        #                 Widget Connections
        # ---------------------------------------------------

        self._btn_apply.clicked.connect(self._apply_handler)
        self._btn_cancel.clicked.connect(self.reject)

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
        :type jobs: list[bL.Bean]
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

        self._progress_bar_flag = False
        self._locked_flag = False

        # ---------------------------------------------------
        #                 Widget Construction
        # ---------------------------------------------------

        # Main Widget
        main_widget = QtW.QWidget()
        self.setCentralWidget(main_widget)
        self._status_bar = self.statusBar()
        self._status_major = QtW.QLabel()
        self._progress_bar = QtW.QProgressBar()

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
        self._tab_widget.addTab(self._page_database, "Database Stats")
        self._tab_widget.addTab(self._page_settings, "Settings")
        self._tab_widget.setObjectName("navMain")
        self._page_scan_jobs.setObjectName("Page")
        self._page_database.setObjectName("Page")
        self._page_settings.setObjectName("Page")

        # Projects
        # ---------------------------------------------------
        self._btn_scan = QtW.QPushButton("Scan Pulze Jobs")
        self._btn_send_to_db = QtW.QPushButton("Send Jobs to Database")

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
        self._status_bar.addPermanentWidget(self._progress_bar, 2)
        # self._status_bar.addWidget(self._status_major)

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

        # Fixed location for buttons
        proj_btn_layout = QtW.QVBoxLayout()
        proj_btn_layout.addWidget(self._btn_scan)
        proj_btn_layout.addWidget(self._btn_send_to_db)

        # Use outer layout so we can add a stretch after our project list contents
        proj_scroll_wrapper = QtW.QVBoxLayout()
        self._proj_scroll_widget.setLayout(proj_scroll_wrapper)
        self._proj_scroll_layout = QtW.QVBoxLayout()
        proj_scroll_wrapper.addLayout(self._proj_scroll_layout)
        proj_scroll_wrapper.addStretch()
        self._proj_scroll.setWidget(self._proj_scroll_widget)

        proj_layout.addLayout(proj_btn_layout)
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
        self.setWindowTitle("Bean Counter - v%s" % bVars.version)
        self._progress_bar.setAlignment(Qt.AlignCenter)
        self._progress_bar.hide()

        self.setStyleSheet(style_main)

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
        proj_layout.setContentsMargins(0, 0, 0, 0)
        proj_layout.setSpacing(0)
        proj_btn_layout.setContentsMargins(10, 10, 10, 10)
        proj_btn_layout.setSpacing(10)
        proj_scroll_wrapper.setContentsMargins(10, 0, 10, 10)
        proj_scroll_wrapper.setSpacing(10)
        self._proj_scroll.setWidgetResizable(True)
        self._proj_scroll.setMinimumSize(200, 150)
        self._btn_send_to_db.setFixedHeight(25)
        self._btn_send_to_db.hide()
        self._btn_send_to_db.setEnabled(False)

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
        power_scroll_wrapper.setContentsMargins(10, 10, 10, 10)
        power_scroll_wrapper.setSpacing(10)
        self._power_scroll.setWidgetResizable(True)
        self._power_scroll.setMinimumSize(200, 150)

        # Resize window to default
        self.resize(300, 400)

        # ---------------------------------------------------
        #                 Widget Connections
        # ---------------------------------------------------

        self._btn_scan.clicked.connect(self._scan_dir_handler)
        self._btn_send_to_db.clicked.connect(self._send_db_handler)
        self._btn_count.clicked.connect(self._list_ui_projects)

        self._btn_export.clicked.connect(self._export_db_handler)

        self._btn_browse_pulze.clicked.connect(self._browse_pulze_handler)
        self._btn_browse_db.clicked.connect(self._browse_db_handler)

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
        if self._progress_bar_flag:
            self._progress_bar.setFormat(text)
        else:
            self._status_bar.showMessage(text)

    @Slot(int, int)
    def status_progress_show(self, maximum, value):
        self._progress_bar.setValue(value)
        self._progress_bar.setMaximum(maximum)
        self._progress_bar_flag = True
        self._progress_bar.show()

    def status_progress_hide(self):
        self._progress_bar.hide()
        self._progress_bar_flag = False
        self._progress_bar.setValue(0)
        self._progress_bar.setMaximum(0)

    @Slot(int)
    def status_prog_set_value(self, value):
        self._progress_bar.setValue(value)

    @Slot(bL.BeanProject)
    def add_proj(self, project):
        new_proj = BeanProjectWidget(project)
        new_proj.setProperty("Title", "project")
        new_proj.merge_pressed.connect(self.open_merge_dialog)
        new_proj.job_details_pressed.connect(self.open_job_details)
        new_proj.node_details_pressed.connect(self.open_node_details)

        self._proj_scroll_layout.addWidget(new_proj)

    @Slot(bL.BeanProject)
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

    @Slot(bL.BeanProject)
    def open_merge_dialog(self, proj_main):
        """
        :type proj_main: bL.BeanProject
        :param proj_main: The Project which initiated the merge
        """
        merge_dialog = BCMergeDialog(proj_main, self._beancounter.projects.values(), parent=self)

        dialog_return = merge_dialog.exec_()
        if dialog_return:
            merge_selection = merge_dialog.selection
            merge_mode = merge_dialog.mode
            self._beancounter.merge_projects(proj_main.name, merge_selection, merge_mode)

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

    @Slot(bL.BeanProject)
    def open_job_details(self, proj):
        """
        :type proj: bL.BeanProject
        :param proj: The bL.BeanProject to show a job breakdown for.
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

    @Slot(bL.BeanProject)
    @Slot(bL.Bean)
    def open_node_details(self, dataset):
        """
        :type dataset: bL.Bean or bL.BeanProject
        :param dataset: The bL.Bean or bL.BeanProject to show a performance breakdown for.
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

    @Slot(bool)
    def set_lock(self, state):
        """
        Sets flag for UI lock, used by button handlers etc before executing.  Also manually locks / unlocks a few
        textboxes.
        :type state: bool
        """
        self._locked_flag = state

        self._le_setting_pulze.setDisabled(state)
        self._le_setting_db.setDisabled(state)
        self._le_path_db.setDisabled(state)
        self._le_path_pulze.setDisabled(state)
        self._le_threads.setDisabled(state)
        self._le_cpu_speed.setDisabled(state)
        self._le_power_avg.setDisabled(state)
        self._le_power_cost.setDisabled(state)

    @Slot()
    def enable_send_to_db(self):
        self._btn_send_to_db.show()
        self._btn_send_to_db.setEnabled(True)

    # Event Handlers
    # --------------------------

    def _scan_dir_handler(self):
        if self._locked_flag is True:
            return

        self._btn_scan.setDisabled(True)
        self._btn_scan.hide()
        self.scan_dir.emit()

    @Slot()
    def scan_dir_reset(self):
        self._btn_scan.show()
        self._btn_scan.setDisabled(False)

    def _send_db_handler(self):
        if self._locked_flag is True:
            return

        pass

    def _export_db_handler(self):
        if self._locked_flag is True:
            return

        self.export_db.emit()

    def _list_ui_projects(self):
        count = self._proj_scroll_layout.count()
        widgets = []
        for i in range(count -1):
            widgets.append(self._proj_scroll_layout.itemAt(i))
        _log.debug("UI has %d project widgets \n %s" % (count, widgets))

    def _browse_pulze_handler(self):
        if self._locked_flag is True:
            return

        pulze_path = self.open_file_browser(dir_mode=True,
                                            message="Select Pulze Repository",
                                            current_path=self._beancounter.pulze_path)

        if pulze_path is None:
            return

        self._beancounter.pulze_path = pulze_path
        self.update_pulze_path(pulze_path)
        _log.info("Pulze Repository set to %s" % pulze_path.absolute())

    def _browse_db_handler(self):
        if self._locked_flag is True:
            return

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