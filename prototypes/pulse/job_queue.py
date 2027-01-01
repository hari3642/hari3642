"""Single-consumer, bounded, memory-only queue for the private Pulse dashboard."""
from collections import deque
from concurrent.futures import Future
from dataclasses import dataclass, field
from threading import Condition, Thread
from time import monotonic

from thermal import ThermalHold, ThermalStop


class QueueFull(Exception):
    pass


@dataclass
class Job:
    id: int
    state: str = "Waiting"
    future: Future = field(default_factory=Future, repr=False)
    finished: float = 0
    tokens: int = 0


class JobQueue:
    def __init__(self, run, capacity=8, keep=10, ttl=900, guard=None, available=None):
        self.available = available
        self.guard = guard
        self.run = run
        self.capacity = capacity
        self.keep = keep
        self.ttl = ttl
        self.waiting = deque()
        self.recent = deque(maxlen=keep)
        self.active = None
        self.sequence = 0
        self.paused = False
        self.checking = False
        self.cv = Condition()
        self.closed = False
        self.thread = Thread(target=self._loop, daemon=True, name="Pulse-local")

    def start(self):
        self.thread.start()

    def _expire(self):
        cutoff = monotonic() - self.ttl
        while self.recent and self.recent[-1].finished <= cutoff:
            self.recent.pop()

    def _blocked(self):
        return ((self.available is not None and not self.available()) or
                (self.guard is not None and not self.guard.ready()))

    def submit(self, prompt, limit=None):
        if limit is not None and (type(limit) is not int or not 1 <= limit <= 512):
            raise ValueError("Output limit must be between 1 and 512 tokens.")
        if not isinstance(prompt, str) or not 0 < len(prompt.strip()) <= 5000 or len(prompt) > 5000:
            raise ValueError("Enter 1 to 5,000 characters.")
        with self.cv:
            if self.closed or len(self.waiting) >= self.capacity:
                raise QueueFull
            self.sequence += 1
            job = Job(self.sequence)
            self.waiting.append((job, prompt, limit))
            self.cv.notify_all()
            return job

    def set_paused(self, value):
        with self.cv:
            self.paused = value
            self.cv.notify_all()

    def cancel(self, job_id):
        with self.cv:
            for item in self.waiting:
                job = item[0]
                if job.id == job_id:
                    self.waiting.remove(item)
                    job.state = "Cancelled"
                    job.future.set_result(None)
                    return True
            return False

    def _loop(self):
        while True:
            with self.cv:
                self._expire()
                while not self.closed and (self.paused or self.checking or not self.waiting or self._blocked()):
                    delay = self.recent[-1].finished + self.ttl - monotonic() if self.recent else None
                    if self.waiting and not self.paused and not self.checking:
                        delay = 0.5 if delay is None else min(delay, 0.5)
                    self.cv.wait(delay)
                    self._expire()
                if self.closed:
                    return
                job, prompt, limit = self.waiting.popleft()
                self.active = job
                job.state = "Running"
            failed = "Failed"
            try:
                result = self.run(prompt) if limit is None else self.run(prompt, limit=limit)
            except ThermalHold:
                # A reading changed between admission and opening the socket.
                # No inference has started, so return it to the front.
                with self.cv:
                    self.active = None
                    if self.closed:
                        job.future.set_result(None)
                    else:
                        job.state = "Waiting"
                        self.waiting.appendleft((job, prompt, limit))
                    self.cv.notify_all()
                continue
            except ThermalStop:
                failed = "Interrupted"
                result = None
            except Exception:
                # Do not keep tracebacks or put private inputs in HTTP error messages.
                result = None
            finally:
                del prompt
            with self.cv:
                job.state = "Complete" if result is not None else failed
                job.tokens = result["tokens"] if result is not None else 0
                job.finished = monotonic()
                self.recent.appendleft(job)
                self.active = None
                job.future.set_result(result)
                del result, job
                self.cv.notify_all()

    def benchmark(self, callback):
        """Reserve the same execution slot without recording a replacement job."""
        with self.cv:
            if self.closed or self.paused or self.checking or self.active or self.waiting or self._blocked():
                return False
            self.checking = True

        def check():
            try:
                callback()
            finally:
                with self.cv:
                    self.checking = False
                    self.cv.notify_all()

        Thread(target=check, daemon=True, name="Pulse-check").start()
        return True

    def status(self):
        with self.cv:
            self._expire()
            jobs = ([self.active] if self.active else []) + [j for j, _, _ in self.waiting] + list(self.recent)
            return dict(thermal=self.guard.status() if self.guard is not None else None,
                        paused=self.paused, checking=self.checking, waiting=len(self.waiting),
                        capacity=self.capacity, active=self.active is not None,
                        jobs=[dict(id=j.id, state=j.state, tokens=j.tokens) for j in jobs])

    def answer(self, job_id):
        with self.cv:
            self._expire()
            for job in self.recent:
                if job.id == job_id:
                    return job.future.result()
        return None

    def clear(self):
        with self.cv:
            self.recent.clear()
            self.cv.notify_all()

    def stop_if_idle(self):
        with self.cv:
            if self.active or self.waiting or self.checking:
                return False
            self.close()
            return True

    def close(self):
        with self.cv:
            self.closed = True
            for job, _, _ in self.waiting:
                job.future.set_result(None)
            self.waiting.clear()
            self.recent.clear()
            self.cv.notify_all()
