"""Thread-based job queue with persistent job records."""
import os
import threading
import time
import uuid
from typing import Dict, List

from .command import build_plan
from .probe import probe
from . import runner


class Job:
    def __init__(self, path, options):
        self.id = uuid.uuid4().hex[:10]
        self.path = path
        self.options = dict(options or {})
        self.status = "queued"       # queued | running | done | failed | cancelled
        self.percent = 0.0
        self.frame = 0
        self.fps = 0.0
        self.speed = ""
        self.eta = None
        self.size = 0
        self.note = ""
        self.error = ""
        self.info = None
        self.plan = None
        self.created = time.time()
        self.started = None
        self.finished = None
        self.cancel_event = threading.Event()
        self.used_fallback = False

    def to_dict(self):
        return {
            "id": self.id, "path": self.path, "name": os.path.basename(self.path),
            "options": self.options, "status": self.status, "percent": self.percent,
            "frame": self.frame, "fps": self.fps, "speed": self.speed, "eta": self.eta,
            "size": self.size, "note": self.note, "error": self.error,
            "info": self.info.to_dict() if self.info else None,
            "plan": self.plan.to_dict() if self.plan else None,
            "created": self.created, "started": self.started, "finished": self.finished,
            "used_fallback": self.used_fallback,
            "elapsed": (self.finished or time.time()) - self.started if self.started else 0,
        }


class JobQueue:
    def __init__(self, concurrency=2):
        self.jobs: Dict[str, Job] = {}
        self.order: List[str] = []
        self.lock = threading.Lock()
        self.concurrency = max(1, int(concurrency))
        self.wake = threading.Event()
        self.workers = []
        self._stop = False
        for i in range(self.concurrency):
            t = threading.Thread(target=self._worker, daemon=True, name=f"enc-{i}")
            t.start()
            self.workers.append(t)

    def set_concurrency(self, n):
        n = max(1, min(8, int(n)))
        with self.lock:
            while len(self.workers) < n:
                t = threading.Thread(target=self._worker, daemon=True, name=f"enc-{len(self.workers)}")
                t.start()
                self.workers.append(t)
            self.concurrency = n   # extra workers idle via slot check
        self.wake.set()

    def add(self, path, options):
        job = Job(path, options)
        try:
            job.info = probe(path)
            job.plan = build_plan(job.info, options)
        except Exception as e:
            job.status = "failed"
            job.error = str(e)
            job.finished = time.time()
        with self.lock:
            self.jobs[job.id] = job
            self.order.append(job.id)
        self.wake.set()
        return job

    def cancel(self, job_id):
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                return None
            if job.status == "queued":
                job.status = "cancelled"
                job.finished = time.time()
            elif job.status == "running":
                job.cancel_event.set()
        return job

    def remove(self, job_id):
        with self.lock:
            job = self.jobs.get(job_id)
            if job and job.status != "running":
                del self.jobs[job_id]
                self.order.remove(job_id)
                return True
        return False

    def clear_finished(self):
        with self.lock:
            for jid in list(self.order):
                if self.jobs[jid].status in ("done", "failed", "cancelled"):
                    del self.jobs[jid]
                    self.order.remove(jid)

    def list(self):
        with self.lock:
            return [self.jobs[j].to_dict() for j in self.order]

    def get(self, job_id):
        with self.lock:
            j = self.jobs.get(job_id)
            return j.to_dict() if j else None

    def _next_job(self):
        with self.lock:
            running = sum(1 for j in self.jobs.values() if j.status == "running")
            if running >= self.concurrency:
                return None
            for jid in self.order:
                j = self.jobs[jid]
                if j.status == "queued":
                    j.status = "running"
                    j.started = time.time()
                    return j
        return None

    def _worker(self):
        while not self._stop:
            job = self._next_job()
            if job is None:
                self.wake.wait(timeout=1.0)
                self.wake.clear()
                continue
            self._run_job(job)
            self.wake.set()

    def _run_job(self, job: Job):
        def on_progress(p):
            job.percent = p.get("percent", job.percent)
            job.frame = p.get("frame", job.frame)
            job.fps = p.get("fps", job.fps)
            job.speed = p.get("speed", job.speed)
            job.eta = p.get("eta", job.eta)
            job.size = p.get("size", job.size)
            if p.get("note"):
                job.note = p["note"]
        try:
            os.makedirs(os.path.dirname(job.plan.video_out), exist_ok=True)
            if job.plan.pipeline:
                res = runner.run_pipeline(job.plan.pipeline, job.info.duration, job.info.nb_frames,
                                          on_progress, job.cancel_event)
            else:
                res = runner.run(job.plan.args, job.info.duration, on_progress, job.cancel_event,
                                 fallback_args=job.plan.fallback_args)
            job.used_fallback = res.used_fallback
            if res.ok:
                job.status = "done"
                job.percent = 100.0
                job.eta = 0
            elif job.cancel_event.is_set():
                job.status = "cancelled"
                for out in job.plan.outputs:
                    try:
                        if os.path.exists(out):
                            os.remove(out)
                    except Exception:
                        pass
            else:
                job.status = "failed"
                job.error = res.error
                job.note = res.stderr[-2000:]
        except Exception as e:
            job.status = "failed"
            job.error = str(e)
        job.finished = time.time()
