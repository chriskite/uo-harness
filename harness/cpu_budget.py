"""CPU budget: the harness's CPU-heavy work stays off the game's chiplet (user 2026-12-19: "the game never gets lag from
contention on its chiplet"; docs/NOTES.md "The game's chiplet").

The 7950X has two chiplets, each with its own 32 MB L3: cores 0-7 (logical CPUs 0-15) and cores 8-15 (CPUs 16-31),
`GetLogicalProcessorInformation` (`cores()`). Windows runs the game on the first. `game_cpus()` is the lower half of
the cores, `cpus()` the upper half: every simulator batch, test run, scanner pool, review and nightly agent runs on
`cpus()` whether a live task plays or not. Idle priority alone doesn't keep the game whole: an idle worker on the
other thread of the game's core still takes half that core (two workers on one core's threads run 41 % slower each,
docs/NOTES.md "Simulator speed"), shares its L3 and pulls the boost clock down. 2026-12-19 22:36, no task running:
45 sim workers on CPUs 2-31 (the old mask, every CPU but 0-1) and a run review at normal priority on all 32 had every
CPU at 89-100 % beside the client.

`limit()`: this process (and every child it starts: Windows and Linux children inherit the mask) on `cpus()`.
`background()`: idle priority (or below normal), inherited by children on Windows too. `confine()`: both, at the top
of an entry point. `worker_init()`: a pool's initializer (dies with its parent, confined). `workers()`: the pool size
to match. Never call these from code that plays live (the proxy, task_wrap and the runners it starts): `unconfine()`
puts such a process back on every CPU at normal priority when it inherited a confined parent's. Processes that skip
all this are moved by the watchdog (harness/cpu_watch.py).
"""
import os

SMT = True                # cpus(): both threads of each upper-half core (16 here), else the first (8)
_cores = None             # cores(), once read

IDLE_PRIORITY_CLASS = 0x00000040
BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
NORMAL_PRIORITY_CLASS = 0x00000020


def die_with_parent() -> None:
    """Exit when the process that made this pool worker goes. On Windows a killed parent leaves its workers blocked on
    the call queue for good: on 2026-12-17 eight of a killed simulator batch's sat idle for hours with their cwd in the
    nightly's worktree, which then could not be removed (docs/NOTES.md "Nightly sim review")."""
    import multiprocessing
    import threading
    parent = multiprocessing.parent_process()
    if parent is None:
        return

    def watch():
        parent.join()
        os._exit(1)
    threading.Thread(target=watch, daemon=True, name="die-with-parent").start()


def worker_init(idle: bool = True) -> None:
    """A pool worker's initializer (ProcessPoolExecutor / multiprocessing.Pool `initializer=`): it dies with its
    parent and runs on `cpus()` at idle priority (`idle` False, `initargs=(False,)`: below normal, for one somebody waits
    for), whatever its parent's mask."""
    die_with_parent()
    confine(idle)


def _win_cores() -> list[list[int]] | None:
    """GetLogicalProcessorInformation's RelationProcessorCore entries: each core's logical CPUs (this processor
    group's); None when the call fails."""
    import ctypes
    from ctypes import wintypes

    class Info(ctypes.Structure):           # SYSTEM_LOGICAL_PROCESSOR_INFORMATION
        _fields_ = [("ProcessorMask", ctypes.c_size_t), ("Relationship", ctypes.c_int),
                    ("Reserved", ctypes.c_ulonglong * 2)]
    try:
        fn = ctypes.WinDLL("kernel32", use_last_error=True).GetLogicalProcessorInformation
    except (OSError, AttributeError):
        return None
    fn.argtypes = (ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD))
    fn.restype = wintypes.BOOL
    size = wintypes.DWORD(0)
    fn(None, ctypes.byref(size))
    count = size.value // ctypes.sizeof(Info)
    if not count:
        return None
    buf = (Info * count)()
    if not fn(buf, ctypes.byref(size)):
        return None
    out = []
    for e in buf[:size.value // ctypes.sizeof(Info)]:
        if e.Relationship == 0:             # RelationProcessorCore
            out.append([i for i in range(e.ProcessorMask.bit_length()) if e.ProcessorMask >> i & 1])
    return sorted(out) or None


def cores() -> list[list[int]]:
    """The logical CPUs of each physical core, sorted. Without the Windows call: pairs (2k, 2k+1) for an even CPU
    count, else one CPU a core."""
    global _cores
    if _cores is None:
        found = _win_cores() if os.name == "nt" else None
        if not found:
            n = os.cpu_count() or 1
            found = [[2 * k, 2 * k + 1] for k in range(n // 2)] if n % 2 == 0 else [[k] for k in range(n)]
        _cores = found
    return _cores


def _all_cpus() -> bool:
    """Headless worker (e.g. a remote Modal container): no game client shares this machine."""
    return os.environ.get("UO_ALL_CPUS") == "1"


def _split() -> tuple[list[list[int]], list[list[int]]]:
    """(the game's cores, the harness's): the lower and the upper half; one core is the harness's alone."""
    cs = cores()
    if _all_cpus():
        return [], cs
    k = len(cs) - max(1, len(cs) // 2)
    return cs[:k], cs[k:]


def game_cpus() -> list[int]:
    """The logical CPUs of the lower half of the cores: the game's chiplet, which no harness work runs on."""
    return [t for c in _split()[0] for t in c]


def cpus() -> list[int]:
    """The logical CPUs the harness's CPU-heavy work runs on: the upper half of the cores, both threads (or the first
    with SMT off). 16 threads of the second chiplet ran a 96-run batch beside a hunt in 5.3 min against 6.8 for its 8
    first threads, the lag the same (user 2026-12-19; docs/NOTES.md "Simulator speed")."""
    return [t for c in _split()[1] for t in (c if SMT else c[:1])]


def workers() -> int:
    """The pool size that fills `cpus()`."""
    return len(cpus())


def mask(cpu_list) -> int:
    return sum(1 << c for c in set(cpu_list))


def _kernel32():
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.GetCurrentProcess.restype = ctypes.c_void_p
    k.SetProcessAffinityMask.argtypes = (ctypes.c_void_p, ctypes.c_size_t)
    k.GetProcessAffinityMask.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t),
                                         ctypes.POINTER(ctypes.c_size_t))
    k.SetPriorityClass.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
    k.GetPriorityClass.argtypes = (ctypes.c_void_p,)
    k.GetPriorityClass.restype = ctypes.c_uint32
    return k


def set_affinity(cpu_list) -> bool:
    """Confine this process to the logical CPUs `cpu_list` (its children inherit it). True when the mask was set."""
    if _all_cpus():
        return False
    cpu_list = sorted(set(cpu_list))
    if not cpu_list:
        return False
    if hasattr(os, "sched_setaffinity"):
        os.sched_setaffinity(0, cpu_list)
        return True
    if os.name == "nt" and cpu_list[-1] < 64:     # one processor group: SetProcessAffinityMask covers it
        k = _kernel32()
        return bool(k.SetProcessAffinityMask(k.GetCurrentProcess(), mask(cpu_list)))
    return False


def background(idle: bool = True) -> bool:
    """Run this process (and the children it starts) at idle priority (`idle` False: below normal), below the game's.
    Never Windows' background mode (PROCESS_MODE_BACKGROUND_BEGIN), which cuts the I/O and memory priority too."""
    if _all_cpus():
        return False
    if os.name == "nt":
        k = _kernel32()
        return bool(k.SetPriorityClass(k.GetCurrentProcess(),
                                       IDLE_PRIORITY_CLASS if idle else BELOW_NORMAL_PRIORITY_CLASS))
    try:
        os.nice(19 if idle else 10)
        return True
    except OSError:
        return False


def limit() -> bool:
    """Keep this process (and its children) on `cpus()`, off the game's chiplet. True when the mask was set."""
    return set_affinity(cpus())


def confine(idle: bool = True) -> bool:
    """limit() and background(idle): an entry point's first call. True when the mask was set."""
    background(idle)
    return limit()


def unconfine() -> bool:
    """Back on every CPU of the system at normal priority, when this process inherited a confined parent's mask or
    priority (a live task started from a confined process). True when anything changed."""
    if os.name == "nt":
        import ctypes
        k = _kernel32()
        me = k.GetCurrentProcess()
        mine, system = ctypes.c_size_t(), ctypes.c_size_t()
        changed = False
        if k.GetProcessAffinityMask(me, ctypes.byref(mine), ctypes.byref(system)) and mine.value != system.value:
            changed = bool(k.SetProcessAffinityMask(me, system.value))
        if k.GetPriorityClass(me) in (IDLE_PRIORITY_CLASS, BELOW_NORMAL_PRIORITY_CLASS):
            changed = bool(k.SetPriorityClass(me, NORMAL_PRIORITY_CLASS)) or changed
        return changed
    if hasattr(os, "sched_setaffinity"):
        every = set(range(os.cpu_count() or 1))
        if os.sched_getaffinity(0) != every:
            os.sched_setaffinity(0, every)
            return True
    return False
