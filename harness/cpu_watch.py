"""The CPU watchdog (user 2026-12-19; docs/NOTES.md "The game's chiplet"): a harness Python process that runs busy on
the game's chiplet is moved off it.

Every WATCH_S it lists the python processes (IMAGES) with their CPU time and affinity mask. One that used BUSY of a
thread or more in each of STREAK windows in a row, with a mask that reaches into `cpu_budget.game_cpus()`, gets the
mask `cpu_budget.cpus()` (SetProcessAffinityMask; the children it starts later inherit it; its priority is left as it
is). That catches what skips cpu_budget: an agent's one-off script, a pool without `cpu_budget.worker_init`, a batch of
older code. Never moved: the game's path, i.e. the proxy, task_wrap and the runners (PROTECT_TREE) with every process
under them, and the stack supervisor and this watchdog themselves (PROTECT_SELF: the services the stack restarts would
inherit its mask). Only python processes: never the client (it runs elevated, so it can't be opened anyway) and never
another program. Each move is one line on stdout (the stack's logs/stack/cpuwatch.log), with the command line, so the
script can be fixed to confine itself.

    python harness/cpu_watch.py run                  # the loop (the stack's `cpuwatch` service)
    python harness/cpu_watch.py once [--dry-run]     # STREAK windows, then what it moved (or would)
"""
from __future__ import annotations

import argparse
import datetime
import os
import re
import sys
import time
from typing import NamedTuple

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import cpu_budget  # noqa: E402

WATCH_S = 10.0            # one window
BUSY = 0.25               # CPU seconds per wall second over a window: a quarter of a thread
STREAK = 2                # busy windows in a row before a move (a short burst, a ctl call, never moves)
IMAGES = frozenset({"python.exe", "pythonw.exe"})
_SEP = r"(?:^|[\\/\s\"'])"
PROTECT_TREE = re.compile(_SEP + r"(?:proxy|task_wrap|loop_[a-z]+)\.py\b", re.I)
PROTECT_SELF = re.compile(_SEP + r"(?:stack|cpu_watch)\.py\b", re.I)


class Proc(NamedTuple):
    pid: int
    ppid: int
    created: int          # FILETIME ticks: with the pid, the process's identity (pids are reused)
    cpu: float            # kernel + user seconds so far
    mask: int             # affinity mask
    cmd: str


def protected(pid: int, procs: dict[int, Proc]) -> bool:
    """Whether `pid` is never moved: its own command line is PROTECT_SELF's or PROTECT_TREE's, or a python ancestor's
    is PROTECT_TREE's (an ancestor created after its child is a reused pid, not its parent)."""
    p = procs[pid]
    if PROTECT_SELF.search(p.cmd) or PROTECT_TREE.search(p.cmd):
        return True
    seen = {pid}
    while (up := procs.get(p.ppid)) is not None and up.pid not in seen and up.created <= p.created:
        if PROTECT_TREE.search(up.cmd):
            return True
        seen.add(up.pid)
        p = up
    return False


def span(cpus: list[int]) -> str:
    """CPUs 16..31 as "16-31", anything else comma-separated."""
    cpus = sorted(cpus)
    if cpus and cpus == list(range(cpus[0], cpus[-1] + 1)):
        return f"{cpus[0]}-{cpus[-1]}"
    return ",".join(map(str, cpus))


# ---- Windows: the process list, a process's times, mask and command line, a move
if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _ntdll = ctypes.WinDLL("ntdll")
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    PROCESS_SET_INFORMATION = 0x0200
    TH32CS_SNAPPROCESS = 0x2
    STATUS_INFO_LENGTH_MISMATCH = ctypes.c_long(0xC0000004).value
    ProcessCommandLineInformation = 60

    class _Entry(ctypes.Structure):          # PROCESSENTRY32W
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", wintypes.WCHAR * 260)]

    class _UString(ctypes.Structure):        # UNICODE_STRING
        _fields_ = [("Length", ctypes.c_ushort), ("MaximumLength", ctypes.c_ushort), ("Buffer", ctypes.c_void_p)]

    _k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _k32.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    _k32.Process32FirstW.argtypes = _k32.Process32NextW.argtypes = (wintypes.HANDLE, ctypes.POINTER(_Entry))
    _k32.OpenProcess.restype = wintypes.HANDLE
    _k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    _k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    _k32.GetProcessTimes.argtypes = (wintypes.HANDLE,) + (ctypes.POINTER(ctypes.c_ulonglong),) * 4
    _k32.GetProcessAffinityMask.argtypes = (wintypes.HANDLE, ctypes.POINTER(ctypes.c_size_t),
                                            ctypes.POINTER(ctypes.c_size_t))
    _k32.SetProcessAffinityMask.argtypes = (wintypes.HANDLE, ctypes.c_size_t)
    _ntdll.NtQueryInformationProcess.restype = ctypes.c_long
    _ntdll.NtQueryInformationProcess.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.ULONG,
                                                 ctypes.POINTER(wintypes.ULONG))

    def _entries() -> list[tuple[int, int, str]]:
        """(pid, parent pid, image) of every process."""
        h = _k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if not h or h == ctypes.c_void_p(-1).value:
            return []
        out = []
        try:
            e = _Entry()
            e.dwSize = ctypes.sizeof(_Entry)
            ok = _k32.Process32FirstW(h, ctypes.byref(e))
            while ok:
                out.append((e.th32ProcessID, e.th32ParentProcessID, e.szExeFile))
                ok = _k32.Process32NextW(h, ctypes.byref(e))
        finally:
            _k32.CloseHandle(h)
        return out

    def _created(h) -> tuple[int, float] | None:
        c, x, k, u = (ctypes.c_ulonglong() for _ in range(4))
        if not _k32.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(x), ctypes.byref(k), ctypes.byref(u)):
            return None
        return c.value, (k.value + u.value) / 1e7

    def _cmdline(h) -> str:
        n = wintypes.ULONG(0)
        _ntdll.NtQueryInformationProcess(h, ProcessCommandLineInformation, None, 0, ctypes.byref(n))
        if not n.value:
            return ""
        buf = ctypes.create_string_buffer(n.value)
        if _ntdll.NtQueryInformationProcess(h, ProcessCommandLineInformation, buf, n, ctypes.byref(n)) != 0:
            return ""
        us = _UString.from_buffer(buf)
        return ctypes.wstring_at(us.Buffer, us.Length // 2) if us.Buffer and us.Length else ""

    def snapshot() -> dict[int, Proc]:
        """The python processes this user can open: {pid: Proc}."""
        out = {}
        for pid, ppid, image in _entries():
            if image.lower() not in IMAGES:
                continue
            h = _k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not h:
                continue
            try:
                times = _created(h)
                pm, sm = ctypes.c_size_t(), ctypes.c_size_t()
                if times is None or not _k32.GetProcessAffinityMask(h, ctypes.byref(pm), ctypes.byref(sm)):
                    continue
                out[pid] = Proc(pid, ppid, times[0], times[1], pm.value, _cmdline(h))
            finally:
                _k32.CloseHandle(h)
        return out

    def move(pid: int, created: int, cpus: list[int]) -> bool:
        """Set the process's mask to `cpus` if it is still the process created at `created`."""
        h = _k32.OpenProcess(PROCESS_SET_INFORMATION | PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h:
            return False
        try:
            times = _created(h)
            if times is None or times[0] != created:
                return False
            return bool(_k32.SetProcessAffinityMask(h, cpu_budget.mask(cpus)))
        finally:
            _k32.CloseHandle(h)


def log(msg: str) -> None:
    print(f"{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')} {msg}", flush=True)


class Watch:
    """The watchdog's state between windows: each process's last CPU reading and its busy streak."""

    def __init__(self, snap=None, mover=None, say=log, game: list[int] | None = None,
                 target: list[int] | None = None, me: int | None = None, dry_run: bool = False):
        self.snap = snap if snap is not None else snapshot
        self.mover = mover if mover is not None else move
        self.say = say
        self.game = cpu_budget.game_cpus() if game is None else game
        self.game_mask = cpu_budget.mask(self.game)
        self.target = cpu_budget.cpus() if target is None else target
        self.me = os.getpid() if me is None else me
        self.dry_run = dry_run
        self.last: dict[tuple[int, int], tuple[float, float]] = {}     # (pid, created) -> (time, cpu seconds)
        self.streak: dict[tuple[int, int], int] = {}
        self.failed: set[tuple[int, int]] = set()

    def step(self, now: float) -> list[Proc]:
        """One reading: the processes moved (or, dry, that would be)."""
        procs = self.snap()
        last, streak, moved = {}, {}, []
        for pid, p in procs.items():
            key = (pid, p.created)
            last[key] = (now, p.cpu)
            if pid == self.me or not p.mask & self.game_mask or key in self.failed:
                continue
            before = self.last.get(key)
            if before is None or now <= before[0]:
                continue
            busy = (p.cpu - before[1]) / (now - before[0])
            if busy < BUSY:
                continue
            n = self.streak.get(key, 0) + 1
            if n < STREAK:
                streak[key] = n
                continue
            if protected(pid, procs):
                continue
            what = (f"pid {pid} to CPUs {span(self.target)}, off the game's {span(self.game)}: {busy:.0%} of a thread "
                    f"for {n} windows of {WATCH_S:.0f} s, mask {p.mask:#x}: {p.cmd[:300]}")
            if self.dry_run:
                self.say(f"would move {what}")
                moved.append(p)
            elif self.mover(pid, p.created, self.target):
                self.say(f"moved {what}")
                moved.append(p)
            else:
                self.say(f"could not move {what}")
                self.failed.add(key)
        self.last, self.streak = last, streak
        self.failed &= set(last)
        return moved


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run", help="watch until stopped")
    once = sub.add_parser("once", help=f"{STREAK} windows of {WATCH_S:.0f} s, then exit")
    once.add_argument("--dry-run", action="store_true", help="say what would move; move nothing")
    a = ap.parse_args(argv)
    if os.name != "nt":
        print("cpu_watch: Windows only")
        return 1
    w = Watch(dry_run=getattr(a, "dry_run", False))
    log(f"cpu watch: python processes busy {BUSY:.0%} of a thread or more for {STREAK} windows of {WATCH_S:.0f} s on "
        f"CPUs {span(w.game)} move to {span(w.target)}" + (" (dry run)" if w.dry_run else ""))
    try:
        if a.cmd == "once":
            moved = []
            for i in range(STREAK + 1):
                if i:
                    time.sleep(WATCH_S)
                moved += w.step(time.monotonic())
            log(f"cpu watch: {len(moved)} process(es) {'to move' if w.dry_run else 'moved'}")
            return 0
        while True:
            w.step(time.monotonic())
            time.sleep(WATCH_S)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
