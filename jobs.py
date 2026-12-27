import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from config import MAX_ACTIVE_JOBS


class JobManager:
    def __init__(self, max_workers=MAX_ACTIVE_JOBS):
        self._jobs = {}
        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="download-job")

    def create_job(self, payload):
        job_id = uuid.uuid4().hex
        job = {
            "id": job_id,
            "url": payload.get("url"),
            "canonical_url": payload.get("canonical_url"),
            "mode": payload.get("mode"),
            "playlists": payload.get("mode") == "playlist",
            "max_songs": payload.get("max_songs"),
            "status": "queued",
            "progress": 0,
            "message": "Queued",
            "started_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "finished_at": None,
            "playlist": None,
            "skipped": [],
            "error": None,
        }
        with self._lock:
            self._jobs[job_id] = job
        return job_id

    def submit(self, job_id, fn):
        self._executor.submit(self._run, job_id, fn)

    def _run(self, job_id, fn):
        self.update(job_id, status="running", message="Download started", progress=1)
        try:
            fn(job_id)
        except Exception as exc:
            self.update(
                job_id,
                status="failed",
                message=str(exc),
                error=str(exc),
                finished_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            )

    def update(self, job_id, **fields):
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            job.update(fields)

    def get(self, job_id):
        with self._lock:
            job = self._jobs.get(job_id)
            return dict(job) if job else None

    def list_active(self):
        with self._lock:
            return [
                dict(job)
                for job in self._jobs.values()
                if job["status"] in {"queued", "running"}
            ]

    def find_active_by_key(self, duplicate_key):
        with self._lock:
            for job in self._jobs.values():
                if job.get("duplicate_key") == duplicate_key and job["status"] in {"queued", "running"}:
                    return dict(job)
        return None
