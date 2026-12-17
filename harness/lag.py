"""Lag: the round trips the proxy times, and the hunt runner's guard against them (docs/HUNT_LOOP.md "Lag").

A player who sees two seconds of lag stops taking fights and gets somewhere safe (user 2026-12-16, after Logan died on
Ossuary 3 at 20:09:35 while four simulator batches loaded the CPU to 76 %: "Lag was showing as 2 full seconds in the
client and his steps were so slow, I'm sure the lag got him killed").

`LagMeter` (the proxy, SessionTap) times two round trips: the client's keepalive (C2S 0xFF sub 3, every ~1.05 s, which
the server answers with a 15-byte 0xFF sub 3) and each walk (C2S 0x02 to the server's 0x22 confirm, the agent's and the
client's). Its `readout` (the state's movement.lag) is their median over WINDOW_S. `LagGuard` (the hunt runner) turns
it on past ON_MS held ON_HOLD_S and off under OFF_MS held OFF_HOLD_S; HuntLoop holds while it is on (no new pull, no
patrol, no corpse walk, the pets on guard) and leaves after LEAVE_S of it with a monster within NEAR_R.

The numbers, from Logan's session 20261216_084141 (08:41-20:13, 39 671 pings, every one answered):
- normal play: a 10 s window's median 42 ms (p99 166, p99.9 300 over 41 638 windows outside 20:08-20:10); the
  run hunt-20261216-164216-c40f (16:42-17:30): pings p50 42, p90 53-79 a minute, walk confirms p50 42, max 220 ms; a
  server hitch every ~15 min (16:45, 17:00, 17:15) puts 2-3 pings at 2.9-3.6 s, one window's median not over 300.
  Two windows of the whole day reached ON_MS outside the death, for a second each (18:00:05, 19:13:53).
- the death, hunt-20261216-195014-f613: from 20:08:12 the medians went 300-990 ms (pings p50 675, p90 1290, max 2548
  in 20:08; walk confirms p90 1173, max 1523), at or over ON_MS from 20:08:29 with dips to 236-451 (20:08:50-55,
  20:09:25), till the death. The runner's own steps went out 1.5-2.2 s apart (median a minute; 0.2 s normally): the
  patrol's 34 steps at 20:08:19 had walked 10 by 20:08:49. The guard would have been on at 20:08:32, before the patrol
  toward the radiant burrowbug (20:08:51) and the step in to it (20:09:12), and the leave due at 20:09:02.
"""
from __future__ import annotations

import collections

PING = bytes.fromhex("ff000700000003")      # the client's keepalive (docs/NOTES.md: C2S 0xFF sub 3)
PONG_HEAD = bytes.fromhex("ff000f00000003")  # the server's answer: 15 bytes, these first

WINDOW_S = 10.0       # the median's window: 10 pings, more round trips while walking
MIN_SAMPLES = 5       # fewer in the window: no reading (the client starved too: 20:08:05-15 had 3-4)
PING_LOST_S = 60.0    # an unanswered keepalive this old is dropped (none was, 2026-12-16)
ON_MS = 500           # the median at or over this ON_HOLD_S: lag (normal p99.9 300; the death 538-990)
ON_HOLD_S = 3.0       # the day's two normal windows over ON_MS lasted a second
OFF_MS = 300          # under this OFF_HOLD_S: cleared (the death's dips to 236-451 lasted 5 s)
OFF_HOLD_S = 10.0
LEAVE_S = 30.0        # lag this long with a monster near: leave (the death: 63 s from the guard's start)
NEAR_R = 12           # a monster this near counts (the radiant burrowbug was 10-17 off from 20:08:49)
WAIT_POLL_S = 2.0     # out of the dungeon after a lag leave: a look at the lag this often until it clears


def median(xs) -> float:
    xs = sorted(xs)
    return xs[len(xs) // 2]


class LagMeter:
    """The proxy's round trips (keepalive pings, walk confirms) over the last WINDOW_S; times are monotonic seconds."""

    __slots__ = ("pings", "samples")

    def __init__(self):
        self.pings = collections.deque()     # send times of keepalives not answered yet, oldest first
        self.samples = collections.deque()   # (answered at, round trip s)

    def ping_out(self, now: float):
        self.pings.append(now)

    def ping_back(self, now: float):
        """The server's answer to the oldest keepalive out (one each, in order)."""
        while self.pings and now - self.pings[0] > PING_LOST_S:
            self.pings.popleft()
        if self.pings:
            self.sample(now - self.pings.popleft(), now)

    def sample(self, rtt: float, now: float):
        self.samples.append((now, rtt))
        while self.samples and now - self.samples[0][0] > WINDOW_S:
            self.samples.popleft()

    def readout(self, now: float) -> dict:
        """{ms: the window's median round trip (None under MIN_SAMPLES), n, max_ms}. A keepalive still out counts with
        its age so far, so a stall shows while it lasts."""
        rtts = [r for t, r in self.samples if now - t <= WINDOW_S]
        if self.pings and now - self.pings[0] <= PING_LOST_S:
            rtts.append(now - self.pings[0])
        if not rtts:
            return {"ms": None, "n": 0, "max_ms": None}
        return {"ms": round(median(rtts) * 1000) if len(rtts) >= MIN_SAMPLES else None, "n": len(rtts),
                "max_ms": round(max(rtts) * 1000)}


class LagGuard:
    """The runner's reading of movement.lag: on once its median is at or over ON_MS for ON_HOLD_S, off once it is under
    OFF_MS (or no reading) for OFF_HOLD_S. `update` -> "on" / "off" when it flips, else None."""

    def __init__(self):
        self.on_since = None      # monotonic time it went on
        self.over_since = None    # the reading at or over ON_MS since (while off)
        self.under_since = None   # under OFF_MS since (while on)
        self.reading = {}         # the last movement.lag
        self.peak = 0             # the highest median while on
        self.lasted = 0.0         # how long the last spell lasted (set when it goes off)

    @property
    def on(self) -> bool:
        return self.on_since is not None

    def held(self, now: float) -> float:
        return now - self.on_since if self.on_since is not None else 0.0

    def update(self, reading: dict | None, now: float) -> str | None:
        self.reading = reading or {}
        ms = self.reading.get("ms")
        if self.on_since is None:
            if ms is None or ms < ON_MS:
                self.over_since = None
                return None
            if self.over_since is None:
                self.over_since = now
            if now - self.over_since < ON_HOLD_S:
                return None
            self.on_since, self.under_since, self.peak = now, None, ms
            return "on"
        self.peak = max(self.peak, ms or 0)
        if ms is not None and ms >= OFF_MS:
            self.under_since = None
            return None
        if self.under_since is None:
            self.under_since = now
        if now - self.under_since < OFF_HOLD_S:
            return None
        self.lasted = now - self.on_since
        self.on_since = self.over_since = self.under_since = None
        return "off"

    def describe(self) -> str:
        r = self.reading
        return (f"step acks and pings {r.get('ms')} ms (median of {r.get('n', 0)} over {WINDOW_S:.0f} s, "
                f"max {r.get('max_ms')} ms)")
