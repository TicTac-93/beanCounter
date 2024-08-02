# The Logger classes for BeanCounter

import logging
import threading

# --------------------------------------------------
#                  Logging Classes
# --------------------------------------------------


class NullHandler(logging.Handler):
    def __init__(self):
        super(NullHandler, self).__init__()

    def emit(self, record):
        pass


class LogToConsole(logging.Handler):
    def __init__(self):
        super(LogToConsole, self).__init__()

        # Set up format for this handler
        self.setFormatter(logging.Formatter('[%(asctime)s] %(name)s %(levelname)s - %(message)s',
                                            '%y%m%d %H:%M:%S'))

        self._emit_lock = threading.Lock()

    def emit(self, record):
        with self._emit_lock:
            output = self.format(record)
            print(output)


class LogToFile(logging.FileHandler):
    def __init__(self, file_path):
        super(LogToFile, self).__init__(file_path)

        # Set up format for this handler
        self.setFormatter(logging.Formatter('[%(asctime)s] %(levelname)s - %(module)s.%(funcName)s - %(name)s %(message)s',
                                            '%y%m%d %H:%M:%S'))
