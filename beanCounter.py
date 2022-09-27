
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
            print(frametime_raw)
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
            print(frametime_raw)
            if len(str(frametime_raw)) > 3:
                frametime = int(str(frametime_raw)[:-3])
            else:
                frametime = 1

        self._job_info["frame time"] = frametime

    frame_time = property(_get_frame_time, _set_frame_time)


def main():
    # This should point to the root Pulze server directory
    pulze_dir = Path(r"D:\Josh\Documents\_BDF\Dev\python\beanCounter\testDir")
    archive_dir = pulze_dir / r"PulzeRepository\jobs\archive"

    print('Checking for jobs in "%s"...' % archive_dir)
    jobs = collect_jobs(archive_dir)

    jobs_data = {}
    for job in jobs:
        job = Bean(job)
        jobs_data[job.job_id] = job

    return jobs_data
