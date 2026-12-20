"""Tests of the CPU watchdog (harness/cpu_watch.py): which busy python processes it moves off the game's chiplet and
which it never touches.

Run: python harness/test_cpu_watch.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cpu_watch as cw  # noqa: E402
from cpu_watch import Proc  # noqa: E402

FAILURES = []
GAME = list(range(16))
HARNESS = list(range(16, 32))
ALL = (1 << 32) - 1
OLD = ALL & ~3                                  # the old cpu_budget.limit mask: every CPU but 0-1
PY = '"C:\\Python313\\python.exe"'
WORKER = f'{PY} -c "from multiprocessing.spawn import spawn_main; spawn_main(parent_pid=1)" --multiprocessing-fork'


def check(name, cond, extra=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


class World:
    """A fake process list: each step every busy process gains `rate` CPU seconds a wall second."""

    def __init__(self, procs, rates):
        self.procs = {p.pid: p for p in procs}
        self.rates = rates
        self.t = 0.0
        self.moves = []

    def snap(self):
        return dict(self.procs)

    def advance(self, dt):
        self.t += dt
        for pid, p in self.procs.items():
            self.procs[pid] = p._replace(cpu=p.cpu + self.rates.get(pid, 0.0) * dt)

    def mover(self, pid, created, cpus):
        p = self.procs.get(pid)
        if p is None or p.created != created:
            return False
        self.procs[pid] = p._replace(mask=sum(1 << c for c in cpus))
        self.moves.append(pid)
        return True


def watch(world, **kw):
    said = []
    w = cw.Watch(snap=world.snap, mover=world.mover, say=said.append, game=GAME, target=HARNESS, me=999, **kw)
    return w, said


def run(world, w, windows):
    """`windows` windows of WATCH_S, a reading at the end of each: the pids moved."""
    moved = []
    for _ in range(windows):
        world.advance(cw.WATCH_S)
        moved += [p.pid for p in w.step(world.t)]
    return moved


def test_moves():
    print("== a busy batch worker on the game's CPUs moves after STREAK windows; idle, confined or brief ones don't ==")
    procs = [Proc(10, 1, 100, 0.0, OLD, f"{PY} harness/sim/run.py --runs 64"),
             Proc(11, 10, 101, 0.0, OLD, WORKER),                         # busy, old mask
             Proc(12, 10, 102, 0.0, OLD, WORKER),                         # idle
             Proc(13, 10, 103, 0.0, cw.cpu_budget.mask(HARNESS), WORKER),  # busy, already off the game's CPUs
             Proc(999, 1, 50, 0.0, ALL, f"{PY} harness/cpu_watch.py run"),
             Proc(20, 1, 200, 0.0, ALL, f"{PY} harness/play_review.py --task t")]
    world = World(procs, {11: 0.95, 12: 0.05, 13: 0.95, 999: 0.9, 20: 0.9})
    w, said = watch(world)
    w.step(world.t)
    check("one window busy: nothing moves yet", run(world, w, 1) == [])
    moved = run(world, w, 1)
    check("the second busy window: the busy worker and the review move", sorted(moved) == [11, 20], str(moved))
    check("onto the harness's CPUs", world.procs[11].mask == cw.cpu_budget.mask(HARNESS))
    check("the idle one, the confined one and the watchdog itself stay", world.procs[12].mask == OLD
          and world.procs[999].mask == ALL and 13 not in world.moves)
    check("each move said once, with its command line", len(said) == 2 and "play_review.py" in " ".join(said))
    check("moved: never again", run(world, w, 2) == [])

    world = World([Proc(30, 1, 300, 0.0, OLD, f"{PY} x.py")], {30: 0.9})
    w, _ = watch(world)
    w.step(world.t)
    run(world, w, 1)
    world.rates[30] = 0.0
    run(world, w, 1)
    world.rates[30] = 0.9
    check("a broken streak starts again", run(world, w, 1) == [] and run(world, w, 1) == [30])


def test_protected():
    print("== never moved: the proxy, task_wrap and the runners with their children, the stack itself ==")
    boot = f'{PY} -u -c "import os, runpy, signal, sys; runpy.run_path(sys.argv[0])"'
    procs = [Proc(1, 0, 10, 0.0, ALL, f"{PY} harness/stack.py up"),
             Proc(2, 1, 11, 0.0, ALL, f"{boot} harness/proxy.py --nat-lookup-port 25943"),
             Proc(3, 2, 12, 0.0, ALL, WORKER),                                  # a pool under the proxy
             Proc(4, 0, 13, 0.0, ALL, f'{PY} "C:\\h\\harness\\task_wrap.py" --spec "{{}}"'),
             Proc(5, 4, 14, 0.0, ALL, f"{PY} -u C:\\h\\harness\\loop_hunt.py --char Logan"),
             Proc(6, 1, 15, 0.0, ALL, f"{boot} harness/viz_server.py --live"),   # the stack's, not the game's path
             Proc(7, 0, 16, 0.0, ALL, f"{PY} harness/test_proxy.py"),            # a test named after it
             Proc(8, 9, 5, 0.0, ALL, WORKER),                                   # its parent pid reused later:
             Proc(9, 0, 17, 0.0, ALL, f"{PY} harness/proxy.py")]                # no longer its parent
    world = World(procs, {p.pid: 0.9 for p in procs})
    w, _ = watch(world)
    w.step(world.t)
    moved = run(world, w, cw.STREAK)
    check("only the viz, the test and the reused-pid orphan move", sorted(moved) == [6, 7, 8], str(sorted(moved)))


def test_identity():
    print("== a reused pid is a new process; a refused move is said once, not retried ==")
    world = World([Proc(40, 1, 400, 0.0, OLD, f"{PY} x.py")], {40: 0.9})
    w, _ = watch(world)
    w.step(world.t)
    run(world, w, 1)
    world.procs[40] = Proc(40, 1, 401, world.procs[40].cpu, OLD, f"{PY} y.py")    # the pid reused
    check("the new process starts its own streak", run(world, w, 2) == [] and run(world, w, 1) == [40])

    world = World([Proc(50, 1, 500, 0.0, OLD, f"{PY} z.py")], {50: 0.9})
    world.mover = lambda pid, created, cpus: False
    w, said = watch(world)
    w.step(world.t)
    run(world, w, cw.STREAK + 3)
    check("refused: one line, no retries", len(said) == 1 and said[0].startswith("could not move"), str(said))


def test_dry_run():
    print("== --dry-run: says what would move, moves nothing ==")
    world = World([Proc(60, 1, 600, 0.0, OLD, f"{PY} x.py")], {60: 0.9})
    w, said = watch(world, dry_run=True)
    w.step(world.t)
    moved = run(world, w, cw.STREAK)
    check("listed, not moved", moved == [60] and world.moves == [] and said[0].startswith("would move"), str(said))


def main():
    for t in (test_moves, test_protected, test_identity, test_dry_run):
        t()
    print(f"\n{'FAILED: ' + ', '.join(FAILURES) if FAILURES else 'all passed'}")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
