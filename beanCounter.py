
# Bean Counter
# A way to generate reports from Pulze Render Manager jobs, including CPU hours, avg frame times, etc.

# This will blossom into a beautiful, useful app.  Just you wait.

# ----------------
# Production Notes
# ----------------
# Duration times are stored as ms
# Timestamps are UNIX standard, but with 3 extra integers at the end??
# -- This seems to be ms, which is unnecessarily precise tbh
#
# End Notes

import os
# import sys
import json
# import threading
from pathlib import Path
# from zipfile import ZipFile
# from datetime import datetime

def collect_jobs(tgt_dir):
    """
    Scans a directory and its subdirectories for Pulze Render Manager JSON files
    :param tgt_dir:
    :return: A List of Paths to the discovered jobs
    """

    jobs = []

    with os.scandir(tgt_dir) as entries:
        for entry in entries:

            entry = Path(entry)
            print('Checking "%s"...' % entry.name)

            # Recurse into subdirectories
            if entry.is_dir():
                jobs = jobs + collect_jobs(entry)

            elif entry.suffix == ".json":
                jobs.append(entry)

    return jobs

class Bean:
    """
    Stores Pulze job information
    Initializes with minimal info, and optionally loads more detail later
    """

    def __init__(self, job):
        """
        :type job: Path
        :param job: Path to a Pulze Job JSON file
        """

        # ---------------------------------------------------
        #                    Properties
        # ---------------------------------------------------
        self._job_path = job
        self._job_info = {"name": "",
                          "proj": "",
                          "submitted": ""}



def main():
    # This should point to the root Pulze server directory
    pulze_dir = Path(r"D:\Josh\Documents\_BDF\Dev\python\beanCounter\testDir")
    archive_dir = pulze_dir / r"PulzeRepository\jobs\archive"

    print('Checking for jobs in "%s"...' % archive_dir)
    jobs = collect_jobs(archive_dir)

    jobs_data = []
    for job in jobs:
        with open(job, "r") as file:
            jobs_data.append(json.load(file))
            print("Loaded: %s" % job.name)

    return jobs_data


main()
