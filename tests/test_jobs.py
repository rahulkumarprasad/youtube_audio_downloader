import os
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import database
from jobs import DownloadCancelled, JobManager


class JobManagerTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tempdir.name, "test.db")
        self.db_patch = patch.object(database, "DB_NAME", self.db_path)
        self.db_patch.start()
        database.init_db()
        self.manager = JobManager(max_workers=1)

    def tearDown(self):
        self.db_patch.stop()
        self.tempdir.cleanup()

    def test_job_is_persisted_and_restored(self):
        job_id = self.manager.create_job({
            "url": "https://youtu.be/dQw4w9WgXcQ",
            "canonical_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "mode": "single",
            "max_songs": 1,
        })
        self.manager.update(job_id, status="completed", progress=100, message="Download complete")
        restored = JobManager(max_workers=1)
        job = restored.get(job_id)
        self.assertIsNotNone(job)
        self.assertEqual(job["status"], "completed")
        self.assertEqual(job["progress"], 100)

    def test_cancel_marks_running_job(self):
        started = threading.Event()
        job_id = self.manager.create_job({
            "url": "https://youtu.be/dQw4w9WgXcQ",
            "mode": "single",
            "max_songs": 1,
        })

        def worker(current_job_id):
            started.set()
            while not self.manager.is_cancelled(current_job_id):
                time.sleep(0.05)
            raise DownloadCancelled()

        self.manager.submit(job_id, worker)
        self.assertTrue(started.wait(2))
        self.manager.cancel(job_id)
        deadline = time.time() + 2
        job = self.manager.get(job_id)
        while time.time() < deadline and job["status"] not in {"cancelled", "failed"}:
            time.sleep(0.05)
            job = self.manager.get(job_id)
        self.assertEqual(job["status"], "cancelled")

    def test_interrupted_jobs_are_marked_failed(self):
        job_id = self.manager.create_job({
            "url": "https://youtu.be/dQw4w9WgXcQ",
            "mode": "single",
            "max_songs": 1,
        })
        self.manager.update(job_id, status="running", message="Download started")
        restored = JobManager(max_workers=1)
        restored.mark_interrupted()
        job = restored.get(job_id)
        self.assertEqual(job["status"], "failed")
        self.assertIn("restart", job["message"].lower())


if __name__ == "__main__":
    unittest.main()
