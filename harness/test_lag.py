"""Tests of the lag measure and guard (harness/lag.py): the proxy's round trips (the client's keepalive, walk confirms)
in the state's movement.lag, and LagGuard's on/off against the live day's shapes (lag.py's evidence).

Run: python harness/test_lag.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import actions  # noqa: E402
import lag  # noqa: E402
import proxy  # noqa: E402
import viz_feed  # noqa: E402

FAILURES = []


def check(name, cond, extra=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


def test_proxy_round_trips():
    print("== the proxy times the client's keepalive (0xFF sub 3) and each walk (0x02 -> 0x22) into movement.lag ==")
    t = proxy.SessionTap(viz_feed._Null(), viz_feed._Null(), viz_feed._Null())
    t.key = 0
    t.mono = lambda: now
    pong = bytes.fromhex("ff000f000000030000000e353e9489")       # live 20261216_084141 20:08:23.89
    now = 100.0
    for i in range(4):                                          # pings 0.7 s round, 1.05 s apart
        t._c2s_packet(bytearray(lag.PING), "client", now)
        now += 0.7
        t._s2c_packet(pong, pong, now)
        now += 0.35
    t._c2s_packet(bytearray(actions.walk(2, run=True)), "agent", now)
    seq = next(iter(t.moveauth.inflight))
    now += 1.5
    t._s2c_packet(bytes([0x22, seq, 0]), bytes([0x22, seq, 0]), now)
    t._c2s_packet(bytearray(lag.PING), "client", now)            # out 0.9 s, not answered yet
    now += 0.9
    r = t.state(snapshot=False)["movement"]["lag"]
    check("4 pings at 700 ms, a walk at 1500 ms, a ping out 900 ms: median 700 of 6, max 1500",
          r == {"ms": 700, "n": 6, "max_ms": 1500}, str(r))
    now += lag.WINDOW_S
    r = t.state(snapshot=False)["movement"]["lag"]
    check(f"{lag.WINDOW_S:.0f} s on, nothing answered: the old round trips gone, the ping still out shows its "
          f"{lag.WINDOW_S + 0.9:.1f} s, too few for a median", r == {"ms": None, "n": 1, "max_ms": 10900}, str(r))


def test_guard():
    print("== LagGuard: on past ON_MS held ON_HOLD_S, not on a one-second hitch; off under OFF_MS held OFF_HOLD_S, "
          "not on the death's 5 s dips ==")
    g, flips = lag.LagGuard(), []

    def feed(ms, seconds, t0):
        for k in range(int(seconds * 2)):
            f = g.update({"ms": ms, "n": 10, "max_ms": ms}, t0 + k / 2)
            if f:
                flips.append((f, t0 + k / 2))
        return t0 + seconds

    t = feed(42, 10, 0.0)
    t = feed(1669, 1, t)                   # 18:00:05: one window over ON_MS for a second
    t = feed(42, 10, t)
    check("a 1 s hitch (18:00:05's): never on", flips == [] and not g.on, str(flips))
    t = feed(820, 10, t)                   # 20:08:29-: 538-990 ms
    on = [x for x in flips if x[0] == "on"]
    check(f"20:08:29's lag: on {lag.ON_HOLD_S:.0f} s into it", on == [("on", 21.0 + lag.ON_HOLD_S)], str(flips))
    t = feed(236, 5, t)                    # 20:08:50-55's dip
    t = feed(900, 10, t)
    check("a 5 s dip under OFF_MS: still on, held from its start", g.on and g.held(t) == t - 21.0 - lag.ON_HOLD_S,
          f"{g.held(t)}")
    t0 = t
    t = feed(None, 3, t)                   # a few seconds without a reading (the client starved too)
    t = feed(42, lag.OFF_HOLD_S + 1, t)
    check(f"under OFF_MS (or no reading) {lag.OFF_HOLD_S:.0f} s: off, the spell's length and worst kept",
          flips[1:] == [("off", t0 + lag.OFF_HOLD_S)] and not g.on and g.peak == 900
          and g.lasted == t0 + lag.OFF_HOLD_S - 21.0 - lag.ON_HOLD_S, f"{flips} lasted {g.lasted} peak {g.peak}")


def main():
    for t in (test_proxy_round_trips, test_guard):
        t()
    print("\n" + ("ALL PASS" if not FAILURES else f"FAILED: {FAILURES}"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
