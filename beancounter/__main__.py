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

import PySide2.QtWidgets as QtW
from PySide2.QtCore import Qt

import beanVars as bVars
import beanLogic as bL
import bean_loggers

import logging
import sys

print("Done")

print("Setting up the logger...")

# Base logger setup
_log_root = logging.getLogger('BeanCounter')
_log_root.setLevel(logging.DEBUG)
if bVars.compiled:
    _log_root.addHandler(bean_loggers.NullHandler())
else:
    _log_root.addHandler(bean_loggers.LogToConsole())
_log = logging.getLogger('BeanCounter.Main')
_log.info('Bean Logger reporting for duty')

# Enable high-DPI scaling
QtW.QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
QtW.QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

_log.info("Setting up QApplication...")
# Create the Qt Application
app = QtW.QApplication(sys.argv)

_log.info("Setting up BeanCounter...")
# Create and show the UI
beancounter = bL.BeanCounter(app)

print("You should be seeing BeanCounter logs by now")
_log.info("Running QApplication")
# Run the main Qt Loop
sys.exit(app.exec_())
