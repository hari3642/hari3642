"""Local scheduling policy for GPU 0. No fan, power or driver settings are changed."""
import csv
import math
import socket
import subprocess
import threading
import time
from contextlib import contextmanager

HOLD = 80
RELEASE = 70
STOP = 85
COOL_SECONDS = 30
STALE_SECONDS = 5


class ThermalHold(RuntimeError):
    """The request has not been issued. It may remain in the queue."""


class ThermalStop(RuntimeError):
    """An in-flight request was interrupted. Do not replay it automatically."""


def read_gpu():
    fields = "name,temperature.gpu,utilization.gpu,memory.used,memory.total,pstate,power.draw"
    try:
        line = subprocess.check_output(
            ["nvidia-smi", "-i", "0", "--query-gpu=" + fields, "--format=csv,noheader,nounits"],
            text=True, timeout=3, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            stderr=subprocess.DEVNULL)
        name, temp, util, used, size, pstate, watts = next(csv.reader(line.splitlines(), skipinitialspace=True))
    except (OSError, subprocess.SubprocessError, StopIteration, csv.Error, ValueError):
        return {}
    stats = {"name": name, "state": pstate}
    for key, value in zip(("temp", "gpu", "used", "cap", "watts"), (temp, util, used, size, watts)):
        try:
            number = float(value)
        except ValueError:
            continue
        if math.isfinite(number) and number >= 0:
            stats[key] = number
    return stats


class ThermalGuard:
    """Use monotonic time and independent manual and thermal pause states."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self._lock = threading.RLock()
        self._sampled = threading.Condition(self._lock)
        self._sampler = None
        self._stats = {}
        self._time = None
        self._cooling = False
        self._cool_since = None
        self._after = -math.inf
        self._active = False
        self._socket = None
        self._interrupted = False

    def _trip(self):
        self._cooling = True
        self._cool_since = None
        if self._active:
            self._interrupted = True
            if self._socket is not None:
                try:
                    self._socket.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def _fresh(self, now):
        if self._time is None:
            return False
        if now - self._time > STALE_SECONDS:
            self._trip()
            return False
        return True

    def observe(self, stats, started=None):
        with self._sampled:
            self._sampled.notify_all()
            now = self.clock()
            self._fresh(now)
            temp = stats.get("temp")
            self._stats = stats.copy()
            self._time = now if started is None else started
            if (type(temp) not in (int, float) or not math.isfinite(temp) or
                    not 0 < temp <= 150 or now - self._time > STALE_SECONDS):
                self._stats.pop("temp", None)
                self._time = None
                self._trip()
                return
            if temp >= STOP:
                self._trip()
            elif temp >= HOLD:
                self._cooling = True
                self._cool_since = None
            elif self._cooling:
                if temp > RELEASE:
                    self._cool_since = None
                elif self._cool_since is None:
                    self._cool_since = now
                elif now - self._cool_since >= COOL_SECONDS:
                    self._cooling = False
                    self._cool_since = None

    def status(self):
        with self._lock:
            now = self.clock()
            fresh = self._fresh(now)
            if not fresh:
                mode = "sensor"
            elif self._cooling:
                mode = "cooling"
            elif self._time <= self._after:
                mode = "checking"
            else:
                mode = "ready"
            seconds = COOL_SECONDS
            if self._cool_since is not None:
                seconds = max(0, math.ceil(COOL_SECONDS - (now - self._cool_since)))
            return dict(mode=mode, temp=self._stats.get("temp") if fresh else None,
                        hold=HOLD, stop=STOP, release=RELEASE, seconds=COOL_SECONDS,
                        remaining=seconds, timing=self._cool_since is not None)

    def stats(self):
        with self._lock:
            snapshot = self._stats.copy()
            if not self._fresh(self.clock()):
                snapshot.pop("temp", None)
            return snapshot

    def ready(self):
        with self._lock:
            return self.status()["mode"] == "ready" and not self._active

    def check(self):
        with self._lock:
            if not self._fresh(self.clock()) or self._interrupted:
                raise ThermalStop("Temperature limit or missing GPU telemetry")

    def attach(self, sock):
        with self._lock:
            self.check()
            self._socket = sock

    @contextmanager
    def request(self):
        with self._sampled:
            # A script can issue another call immediately after a successful one.
            # Wait only for its post-job reading. A real cooldown still raises.
            if self._sampler and self.status()["mode"] == "checking":
                self._sampled.wait_for(lambda: self.status()["mode"] != "checking",
                                       timeout=STALE_SECONDS)
            if not self.ready():
                raise ThermalHold("Wait for a fresh cool GPU reading and a free slot")
            self._active = True
            self._interrupted = False
        try:
            yield self
        finally:
            with self._lock:
                self._fresh(self.clock())
                interrupted = self._interrupted
                self._socket = None
                self._active = False
                # Do not dispatch back-to-back based on a pre-completion reading.
                self._after = self.clock()
            if interrupted:
                raise ThermalStop("Temperature limit or missing GPU telemetry")

    def start(self):
        with self._lock:
            if self._sampler and self._sampler.is_alive():
                return
            self._sample()
            self._sampler = threading.Thread(target=self._watch, name="Pulse-GPU", daemon=True)
            self._sampler.start()

    def _sample(self):
        started = self.clock()
        self.observe(read_gpu(), started)

    def _watch(self):
        while True:
            time.sleep(1)
            self._sample()


gpu = ThermalGuard()
