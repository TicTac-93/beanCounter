
# Bean Counter
# A way to generate reports from Pulze Render Manager jobs, including CPU hours, avg frame times, etc.

# This will blossom into a beautiful, useful app.  Just you wait.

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

def main():
    # This should point to the root Pulze server directory
    pulze_dir = Path(r"D:\Josh\Documents\_BDF\Dev\python\beanCounter\testDir")
    archive_dir = pulze_dir / r"PulzeRepository\jobs\archive"

    print('Checking for jobs in "%s"...' % archive_dir)
    jobs = collect_jobs(archive_dir)

    for job in jobs:
        print("Found: %s" % job.name)

    job_json = None
    with open(jobs[0], "r") as file:
        job_json = json.load(file)

    return job_json

main()
