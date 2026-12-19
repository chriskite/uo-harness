"""CPU budget for tests and simulator batches: leave RESERVED logical CPUs to the game (user 2026-10-17: "We need
to reduce the number of cores used when testing by 2, it's lagging the game pretty badly").

`limit()` sets the calling process's CPU affinity to every logical CPU but the first RESERVED; child processes
(run_tests' test files, process pools, subprocess scenarios) inherit it on Windows and Linux, so the whole tree
stays off those cores whatever its pool sizes. `workers()` is the pool size to match: os.cpu_count() minus
RESERVED. Call `limit()` at the top of a test or batch entry point, never from runner code that plays live.

The simulator's batches place their workers by physical core (sim/governor.py): `cores()` lists each core's logical
CPUs (on the 7950X, core k = CPUs 2k and 2k+1); two workers on one core's two threads run 41 % slower each than on two
cores (2026-12-18, docs/NOTES.md "Simulator speed"). `live_cpus()`: both threads of the upper half of the cores (the
7950X's second chiplet, its own L3), where a batch runs while a live task plays; `background()`: idle priority, below
the game's.
"""
import os

RESERVED = 2
LIVE_SMT = True           # live_cpus: both threads of each upper-half core (16 workers here), else the first (8)
_cores = None             # cores(), once read


def die_with_parent() -> None:
    """A pool worker's initializer (ProcessPoolExecutor / multiprocessing.Pool `initializer=`): exit when the process
    that made the pool goes. On Windows a killed parent leaves its workers blocked on the call queue for good: on
    2026-12-17 eight of a killed simulator batch's sat idle for hours with their cwd in the nightly's worktree, which
    then could not be removed (docs/NOTES.md "Nightly sim review")."""
    import multiprocessing
    import threading
    parent = multiprocessing.parent_process()
    if parent is None:
        return

    def watch():
        parent.join()
        os._exit(1)
    threading.Thread(target=watch, daemon=True, name="die-with-parent").start()


def workers() -> int:
    """Logical CPUs a test run may use."""
    return max(1, (os.cpu_count() or 1) - RESERVED)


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


def cpus_smt() -> list[int]:
    """Every logical CPU but the first RESERVED (limit()'s)."""
    return list(range(RESERVED, os.cpu_count() or 1))


def cpus_per_core() -> list[int]:
    """The first logical CPU of every core but the first (the game's)."""
    cs = cores()
    return [c[0] for c in cs[1:]] if len(cs) > 1 else [cs[0][0]]


def live_cpus() -> list[int]:
    """The logical CPUs of the upper half of the cores (both threads, or the first with LIVE_SMT off): a batch's while a
    live task plays. 16 threads of the second chiplet ran a 96-run batch beside a hunt in 5.3 min against 6.8 for its 8
    first threads, the lag the same (user 2026-12-19; docs/NOTES.md "Simulator speed")."""
    cs = cores()
    upper = cs[len(cs) - max(1, len(cs) // 2):]
    return [t for c in upper for t in (c if LIVE_SMT else c[:1])]


def live_workers() -> int:
    return len(live_cpus())


def set_affinity(cpus) -> bool:
    """Confine this process to the logical CPUs `cpus` (its children inherit it). True when the mask was set."""
    cpus = sorted(set(cpus))
    if not cpus:
        return False
    if hasattr(os, "sched_setaffinity"):
        os.sched_setaffinity(0, cpus)
        return True
    if os.name == "nt" and cpus[-1] < 64:     # one processor group: SetProcessAffinityMask covers it
        import ctypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        kernel32.SetProcessAffinityMask.argtypes = (ctypes.c_void_p, ctypes.c_size_t)
        return bool(kernel32.SetProcessAffinityMask(kernel32.GetCurrentProcess(), sum(1 << c for c in cpus)))
    return False


def background() -> bool:
    """Run this process (and the children it starts) at idle priority, below the game's. Never Windows' background
    mode (PROCESS_MODE_BACKGROUND_BEGIN), which cuts the I/O and memory priority too."""
    if os.name == "nt":
        import ctypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        kernel32.SetPriorityClass.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
        return bool(kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), 0x00000040))    # IDLE_PRIORITY_CLASS
    try:
        os.nice(19)
        return True
    except OSError:
        return False


def limit() -> bool:
    """Keep this process (and its children) off the first RESERVED logical CPUs. True when the mask was set."""
    if (os.cpu_count() or 1) <= RESERVED:
        return False
    return set_affinity(cpus_smt())
