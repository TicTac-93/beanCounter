import sys

# Check if the program has been compiled by PyInstaller
if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
    compiled = True
else:
    compiled = False

version = "DEV" if not compiled else "0.1"