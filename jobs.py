import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from config import MAX_ACTIVE_JOBS
from database import load_jobs, save_job

ACTIVE_STATUSES = {"queued", "running", "cancelling"}
FINISHED_STATUSES = {"completed", "failed", "cancelled"}


class DownloadCancelled(Exception):
    def __init__(self, message="Download cancelled.", results=None, skipped=None, folder_name=None):
        super().__init__(message)
        self.results = results or []
        self.skipped = skipped or []
        self.folder_name = folder_name


class JobManager:
    def __init__(self, max_workers=MAX_ACTIVE_JOBS):
        self._jobs = {}
        self._cancel_events = {}
        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="download-job")
        self._restore()

    def _public(self, job):
        payload = dict(job)
        payload.pop("cancel_event", None)
        return payload

    def _restore(self):
        try:
            stored = load_jobs()
        except Exception:
            stored = []
        with self._lock:
            for job in stored:
                job_id = job.get("id")
                if not job_id:
                    continue
                self._jobs[job_id] = job
                self._cancel_events[job_id] = threading.Event()

    def mark_interrupted(self):
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._lock:
            for job in self._jobs.values():
                if job.get("status") in ACTIVE_STATUSES:
                    job["status"] = "failed"
                    job["message"] = "Interrupted by server restart."
                    job["error"] = "Interrupted by server restart."
                    job["finished_at"] = now
                    save_job(job)

    def create_job(self, payload):
        job_id = uuid.uuid4().hex
        job = {
            "id": job_id,
            "url": payload.get("url"),
            "canonical_url": payload.get("canonical_url"),
            "mode": payload.get("mode"),
            "playlists": payload.get("mode") == "playlist",
            "max_songs": payload.get("max_songs"),
            "duplicate_key": payload.get("duplicate_key"),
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
            self._cancel_events[job_id] = threading.Event()
            save_job(job)
        return job_id

    def submit(self, job_id, fn):
        self._executor.submit(self._run, job_id, fn)

    def _run(self, job_id, fn):
        if self.is_cancelled(job_id):
            self.update(
                job_id,
                status="cancelled",
                message="Download cancelled.",
                error="Download cancelled.",
                finished_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            )
            return
        self.update(job_id, status="running", message="Download started", progress=1)
        try:
            fn(job_id)
        except DownloadCancelled:
            self.update(
                job_id,
                status="cancelled",
                message="Download cancelled.",
                error="Download cancelled.",
                finished_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            )
        except Exception as exc:
            if self.is_cancelled(job_id):
                self.update(
                    job_id,
                    status="cancelled",
                    message="Download cancelled.",
                    error="Download cancelled.",
                    finished_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                )
                return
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
            if job.get("status") == "cancelled" and fields.get("status") not in {None, "cancelled"}:
                return
            job.update(fields)
            save_job(job)

    def get(self, job_id):
        with self._lock:
            job = self._jobs.get(job_id)
            return self._public(job) if job else None

    def get_cancel_event(self, job_id):
        with self._lock:
            event = self._cancel_events.get(job_id)
            if event is None:
                event = threading.Event()
                self._cancel_events[job_id] = event
            return event

    def is_cancelled(self, job_id):
        event = self.get_cancel_event(job_id)
        job = self.get(job_id) or {}
        return event.is_set() or job.get("status") in {"cancelling", "cancelled"}

    def cancel(self, job_id):
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return None
            if job.get("status") in FINISHED_STATUSES:
                return self._public(job)
            event = self._cancel_events.get(job_id)
            if event is None:
                event = threading.Event()
                self._cancel_events[job_id] = event
            event.set()
            job["status"] = "cancelling"
            job["message"] = "Cancelling download..."
            save_job(job)
            return self._public(job)

    def list_active(self):
        with self._lock:
            return [
                self._public(job)
                for job in self._jobs.values()
                if job["status"] in ACTIVE_STATUSES
            ]

    def list_recent(self, limit=12):
        with self._lock:
            jobs = [self._public(job) for job in self._jobs.values()]
        jobs.sort(key=lambda item: item.get("started_at") or "", reverse=True)
        active = [job for job in jobs if job["status"] in ACTIVE_STATUSES]
        finished = [job for job in jobs if job["status"] not in ACTIVE_STATUSES]
        return active + finished[: max(0, limit - len(active))]

    def find_active_by_key(self, duplicate_key):
        with self._lock:
            for job in self._jobs.values():
                if job.get("duplicate_key") == duplicate_key and job["status"] in ACTIVE_STATUSES:
                    return self._public(job)
        return None
