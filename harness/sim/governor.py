"""The lag governor: how many of a simulator batch's workers run, and on which CPUs, while a live task plays (AGENTS.md;
user 2026-12-18/19: 16 workers on both threads of the upper half of the cores, at idle priority, down to 4 when the
proxy's lag median passes 150 ms).

The batch process (sim/run.py) runs a `Governor`: every POLL_S while a live task plays (the store's task list, every
TASKS_POLL_S) it reads the game's round trips from the proxy's state port (`movement.lag`, harness/lag.py) and sets
the shared `[allowed, mode, running]`: no live task, every worker on `cpu_budget.cpus_per_core()` (or every CPU but the
game's two, `cpus_smt()`, for more workers than cores); a live task, at most `cpu_budget.live_workers()` workers on
`cpu_budget.live_cpus()`, FLOOR of them from a lag of PAUSE_MS, none from STOP_MS, all again after RESUME_HOLD_S under
RESUME_MS (`Shed`). With `others_fn` (run.py: not --force-parallel, more than SMALL_RUNS runs), a live task also
stops every worker while a batch started before this one still runs (`others_fn() > 0`, read every TASKS_POLL_S): the
start-time batch guard only holds a batch that starts while a task plays, and a task that starts mid-batch found four
batches running at once (2026-12-19 22:17: CPU 96 % beside a live Winterlands run). A worker holds a slot for a whole
career (`enter`, `leave`); `gate`, called by the simulated clock on every advance (clock.GATE), gives the slot up and
waits while more workers run than are allowed, and moves the worker to the mode's CPUs. A paused worker's simulated
time stands still, so its runs give the results they give unpaused.

`from time import ...`, never `import time`: clock.install points every harness module's `time` at the simulated clock.
"""
import json
import multiprocessing
import socket
import sqlite3
import statistics
import subprocess
import sys
import threading
from time import perf_counter, sleep

import cpu_budget
import lag
from sim import clock

STATE_PORT = 25942        # the proxy's state port (every runner's default)
FLOOR = 4                 # workers while the lag is at or over PAUSE_MS
PAUSE_MS = 150            # a lag (the proxy's median round trip) at or over this: FLOOR workers
RESUME_MS = 100           # under this for RESUME_HOLD_S: all the workers again
RESUME_HOLD_S = 20.0
STOP_MS = lag.ON_MS       # at or over this (the hunt runner's own lag hold): no worker runs
POLL_S = 2.0              # the lag read this often while a live task plays
TASKS_POLL_S = 10.0       # the store's task list read this often
WAIT_S = 0.25             # a waiting worker looks at the slots this often
MODE_SMT, MODE_CORES, MODE_LIVE = 0, 1, 2


def _worst(reading: dict) -> int | None:
    """A reading's lag: its median, or under lag.MIN_SAMPLES (median None) its worst round trip."""
    return reading["ms"] if reading["ms"] is not None else reading["max_ms"]


class Shed:
    """The lag state: "full", "floor" (FLOOR workers) or "stop" (none), from the proxy's readings."""

    def __init__(self):
        self.level = "full"
        self.calm_since = None

    def update(self, reading: dict | None, now: float) -> str:
        worst = _worst(reading) if reading is not None and reading.get("n") else None
        if worst is not None and worst >= STOP_MS:
            self.level, self.calm_since = "stop", None
        elif worst is not None and worst >= PAUSE_MS:
            if self.level != "stop":
                self.level = "floor"
            self.calm_since = None
        elif worst is None or worst < RESUME_MS:
            if self.calm_since is None:
                self.calm_since = now
            if now - self.calm_since >= RESUME_HOLD_S:
                self.level = "full"
        else:
            self.calm_since = None
        return self.level


def allowed(workers: int, live: bool, level: str) -> int:
    """The workers that may run: all with no live task, else the lag level's share."""
    if not live:
        return workers
    return {"full": min(workers, cpu_budget.live_workers()), "floor": min(workers, FLOOR), "stop": 0}[level]


def mode(workers: int, live: bool) -> int:
    if live:
        return MODE_LIVE
    return MODE_CORES if workers <= len(cpu_budget.cores()) - 1 else MODE_SMT


def cpus(m: int) -> list[int]:
    return {MODE_LIVE: cpu_budget.live_cpus, MODE_CORES: cpu_budget.cpus_per_core, MODE_SMT: cpu_budget.cpus_smt}[m]()


class ProxyLag:
    """The worst `movement.lag` reading of the characters connected to the proxy, over one kept state connection;
    None with no session or no proxy (it connects again on the next read)."""

    def __init__(self, port: int = STATE_PORT):
        self.port = port
        self.sock = self.f = None

    def close(self):
        for c in (self.f, self.sock):
            if c is not None:
                try:
                    c.close()
                except OSError:
                    pass
        self.sock = self.f = None

    def _ask(self, req: dict) -> dict:
        self.f.write((json.dumps(req) + "\n").encode())
        self.f.flush()
        line = self.f.readline()
        if not line:
            raise OSError("state port closed")
        return json.loads(line)

    def read(self) -> dict | None:
        try:
            if self.sock is None:
                self.sock = socket.create_connection(("127.0.0.1", self.port), timeout=2.0)
                self.f = self.sock.makefile("rwb")
            best = None
            for s in self._ask({"op": "sessions"}).get("sessions") or ():
                if not s.get("name"):
                    continue
                resp = self._ask({"op": "state", "since": 1 << 62, "snapshot": False, "char": s["name"]})
                r = (resp.get("movement") or {}).get("lag")
                if r and (best is None or (_worst(r) or 0) > (_worst(best) or 0)):
                    best = r
            return best
        except (OSError, ValueError):
            self.close()
            return None


def _ms(r: dict | None) -> str:
    if not r or not r.get("n"):
        return "no reading"
    if r["ms"] is None:
        return f"max {r['max_ms']} ms (n {r['n']})"
    return f"{r['ms']} ms (n {r['n']}, max {r['max_ms']} ms)"


class Governor:
    """The batch side: `state` = [allowed, mode, running], shared with the workers (`initargs`)."""

    def __init__(self, workers: int, tasks_fn, lag_fn=None, others_fn=None):
        self.workers = workers
        self.tasks_fn = tasks_fn
        self.others_fn = others_fn
        self.others = 0
        self.lag_fn = lag_fn if lag_fn is not None else ProxyLag().read
        self.state = multiprocessing.RawArray("i", 3)
        self.lock = multiprocessing.Lock()
        self.shed = Shed()
        self.live: list[dict] = []
        self.tasks_t = None
        self.allowed = self.mode = None
        self.last_t = None
        self.ever_live = False
        self.medians: list[int] = []
        self.max_ms = 0
        self.readings = 0
        self.floor_s = self.stop_s = 0.0
        self._stop = threading.Event()
        self._thread = None

    def initargs(self) -> tuple:
        return self.state, self.lock

    def step(self, now: float):
        if self.last_t is not None and self.live:
            if self.shed.level == "floor":
                self.floor_s += now - self.last_t
            elif self.shed.level == "stop":
                self.stop_s += now - self.last_t
        self.last_t = now
        if self.tasks_t is None or now - self.tasks_t >= TASKS_POLL_S:
            self.tasks_t = now
            try:
                self.live = self.tasks_fn()
            except (OSError, sqlite3.Error, ValueError) as e:      # the last list stands till the next read
                print(f"lag governor: the task list unread ({type(e).__name__}: {e})", file=sys.stderr, flush=True)
            if not self.live or self.others_fn is None:
                self.others = 0
            else:
                try:
                    self.others = self.others_fn()
                except (OSError, ValueError, subprocess.SubprocessError) as e:     # the last count stands
                    print(f"lag governor: the batches uncounted ({type(e).__name__}: {e})", file=sys.stderr,
                          flush=True)
        reading, before = None, self.shed.level
        if self.live:
            self.ever_live = True
            reading = self.lag_fn()
            if reading and reading.get("n"):
                self.readings += 1
                self.max_ms = max(self.max_ms, reading["max_ms"] or 0)
                if reading["ms"] is not None:
                    self.medians.append(reading["ms"])
            level = self.shed.update(reading, now)
        else:
            self.shed, level = Shed(), "full"
        n = 0 if self.others else allowed(self.workers, bool(self.live), level)
        m = mode(self.workers, bool(self.live))
        if m != self.mode:
            cpu_budget.set_affinity(cpus(m))
        self.state[0], self.state[1] = n, m
        if (n, m) != (self.allowed, self.mode) and (self.live or self.allowed is not None):
            if not self.live:
                why = f"no live task: {n} workers"
            elif self.others:
                ids = ", ".join(f"{e.get('task_id') or e.get('task')}" for e in self.live)
                why = f"{self.others} simulator batch(es) started before this one run while {ids} plays: no worker " \
                      f"until they end"
            elif level != "full":
                why = f"proxy lag {_ms(reading)}: {n} workers until it is under {RESUME_MS} ms for {RESUME_HOLD_S:.0f} s"
            elif before != "full":
                why = f"lag cleared ({'no reading' if not reading or not reading.get('n') else f'{_worst(reading)} ms'}):" \
                      f" {n} workers"
            else:
                ids = ", ".join(f"{e.get('task_id') or e.get('task')}" for e in self.live)
                why = f"{ids} plays: {n} of {self.workers} workers on CPUs {','.join(map(str, cpus(m)))}"
            print(f"lag governor: {why}", file=sys.stderr, flush=True)
        self.allowed, self.mode = n, m

    def start(self):
        self.step(perf_counter())

        def loop():
            while not self._stop.wait(POLL_S if self.live else TASKS_POLL_S):
                self.step(perf_counter())
        self._thread = threading.Thread(target=loop, daemon=True, name="lag-governor")
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=10.0)
        if self.ever_live:
            med = f"{statistics.median(self.medians):.0f}" if self.medians else "-"
            print(f"lag governor: lag median {med} ms, max {self.max_ms} ms over {self.readings} readings; at {FLOOR} "
                  f"workers {self.floor_s:.0f} s, stopped {self.stop_s:.0f} s", file=sys.stderr, flush=True)


# ---- the worker side (a pool worker, or the batch process itself when it runs the careers in process)
_state = _lock = None
_mode = -1
_held = False


def attach(state, lock):
    global _state, _lock
    _state, _lock = state, lock
    clock.GATE = gate


def detach():
    global _state, _lock, _mode, _held
    clock.GATE = None
    _state = _lock = None
    _mode, _held = -1, False


def worker_init(state, lock):
    """The pool's initializer."""
    cpu_budget.die_with_parent()
    cpu_budget.background()
    attach(state, lock)


def _apply_mode():
    global _mode
    m = _state[1]
    if m != _mode:
        _mode = m
        cpu_budget.set_affinity(cpus(m))


def enter():
    """Take a slot (a career starts), waiting while `allowed` run."""
    global _held
    if _state is None or _held:
        return
    while True:
        _apply_mode()
        with _lock:
            if _state[2] < _state[0]:
                _state[2] += 1
                _held = True
                return
        sleep(WAIT_S)


def leave():
    global _held
    if _state is None or not _held:
        return
    with _lock:
        _state[2] -= 1
    _held = False


def gate():
    """clock.GATE: the mode's CPUs; with more workers running than allowed, give the slot up and wait for one (the
    wait off the run's wall time: clock.PAUSED_S)."""
    global _held
    if _state[1] != _mode:
        _apply_mode()
    if _held and _state[2] > _state[0]:
        with _lock:
            if _state[2] > _state[0]:
                _state[2] -= 1
                _held = False
        if not _held:
            t0 = perf_counter()
            enter()
            clock.PAUSED_S += perf_counter() - t0
