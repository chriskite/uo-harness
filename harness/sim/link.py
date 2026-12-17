"""SimLink: the agent_link.Link API over the simulated server, in process (docs/SIM.md "Link").

The runner talks to it exactly as to the proxy: `act(pkt)` / `send(pkt)` (walks get their sequence
number here, as the proxy's MoveAuthority stamps them), `state()` / `movement()` (the movement truth,
the client's world model snapshot, new world events), `wait`, `pos`, `open_containers`, `intent`.
The client side is the real `world.runtime.WorldRuntime`, fed with our C2S packets and the
simulated server's S2C packets, so the runner sees what it would see live.

Time: every call advances the virtual clock a little (READ_COST_S per state read, SEND_COST_S per
packet: the live round trip), and the clock's advance runs the world (World.run_until).
"""
from __future__ import annotations

import random

import agent_link
import lag as lagmod
from world.runtime import WorldRuntime

READ_COST_S = 0.02          # a state read (live 20-60 ms with a busy screen)
MOVE_COST_S = 0.005         # a movement-only read
SEND_COST_S = 0.002
# The runner's live lag from a monster's emote to its answer, which the simulator's runner, costing no time to think,
# lacks (0.0-0.2 s here): each emote ('*...*') reaches the runner one of these seconds late, its event time its own.
# Live hunt-20261215-235554-940b, the step on each of 12 '*charges*' went out 0.33-1.84 s after it (docs/NOTES.md
# "Inferno: the charge step comes after the landing (2026-12-16)"): `--set "sim.link.EMOTE_LAG_S=(...)"` with those
# less the simulator's own 0.05. () (the default): none, as every batch before it.
EMOTE_LAG_S: tuple = ()
# ...and each animation (a wind-up's cue: the crag daemon's action 13, the ocean bedrock's 18): live 2026-12-12
# (captures 20261212_124143, 20261212_135714, Tidal Tomb), the step out of the ocean bedrock's cone went out 0.05-1.94 s
# after its action 18 (median 1.37, n=32), here at once: the reactive step out of a crag daemon's wave (ring 3 at 0.96 s)
# saved Logan in the simulator and not live (docs/SIM.md "Cavernam: the crag daemon's first wave"). `--set
# "sim.link.ANIM_LAG_S=(...)"` with those 32 (docs/SIM.md); () (the default): none, as every batch before it.
ANIM_LAG_S: tuple = ()
# ...and a monster's war flag: the runner's moves on a waking monster (the stand-off out of an awake crag daemon's band,
# whose first wave comes 0.6-2.5 s after its war flag) start a live lag late too, its think time and busy ticks, which
# the simulator's runner lacks; with the same draws `--set "sim.link.WAR_LAG_S=(...)"`. () (the default): none.
WAR_LAG_S: tuple = ()
PING_EVERY_S = 1.05         # the client's keepalive, which the proxy's LagMeter times (live every ~1.05 s)


class SimLink:
    def __init__(self, world, clock):
        self.world, self.clock = world, clock
        clock.on_advance = world.run_until
        self.rt = WorldRuntime(clock=clock.time)
        self.events, self.event_t = [], []
        self.last = None
        self.char = None
        self.seq = 0
        self.intents = []           # (time, kind, text): what the runner said it was doing
        self.sent = []              # (time, packet) every C2S packet
        self.held = []              # (due, event time, event): emotes and animations held back (EMOTE_LAG_S, ANIM_LAG_S)
        self.war_seen = {}          # monster serial -> time its war flag shows the runner (WAR_LAG_S)
        self.lag = random.Random(world.seed)     # its own draws: the world's stay those of a batch without it
        # the round trip of each walk and keepalive (s), as the proxy's LagMeter times them into movement.lag: 0 (the
        # default) none; more, each walk reaches the server this late (a slowed step: test_sim's lag guard)
        self.lag_s = 0.0
        self.meter = lagmod.LagMeter()
        self.ping_t = clock.monotonic()
        world.login_packets()
        self._pump()

    # ------------------------------------------------------------ plumbing
    def _pump(self):
        for p in self.world.drain():
            self.rt.feed_packet("s2c", p)
        evs = self.rt.drain_events()
        t = self.clock.time()
        for lags, late in ((EMOTE_LAG_S, lambda e: e.get("ev") == "speech_heard"
                            and (e.get("text") or "").startswith("*")),
                           (ANIM_LAG_S, lambda e: e.get("ev") == "animation")):
            if lags and evs:
                held = [e for e in evs if late(e)]
                self.held += [(t + self.lag.choice(lags), t, e) for e in held]
                evs = [e for e in evs if not any(e is h for h in held)]
        if any(d <= t for d, _t, _e in self.held):
            due = [h for h in self.held if h[0] <= t]
            self.held = [h for h in self.held if h[0] > t]
            self.events.extend(e for _d, _t, e in due)
            self.event_t.extend(et for _d, et, _e in due)
        if evs:
            self.events.extend(evs)
            self.event_t.extend([t] * len(evs))

    def send(self, pkt: bytes) -> str:
        """One C2S packet: into the client's world model and to the server, at once."""
        if pkt[0] == 0x02 and len(pkt) == 7:
            self.seq = self.seq % 255 + 1
            pkt = pkt[:2] + bytes([self.seq]) + pkt[3:]
            self.clock.advance(self.lag_s)
            self.meter.sample(self.lag_s + SEND_COST_S, self.clock.monotonic())
        self.sent.append((self.clock.time(), pkt))
        self.rt.feed_packet("c2s", pkt)
        self.world.c2s(pkt)
        self._pump()
        self.clock.advance(SEND_COST_S)
        self._pump()
        return "OK"

    def act(self, pkt: bytes):
        self.send(pkt)

    def _movement(self) -> dict:
        pl = self.world.player
        now = self.clock.monotonic()
        while self.ping_t + PING_EVERY_S <= now:      # the keepalives since the last read, each lag_s round
            self.ping_t += PING_EVERY_S
            self.meter.sample(self.lag_s, self.ping_t)
        return {"pos": [pl.x, pl.y, pl.z, pl.d], "self_serial": pl.serial, "inflight": 0, "next_seq": self.seq,
                "resync_pending": False, "rejects_in_row": 0, "z_misses": 0, "stalled": False,
                "client_stale": False, "mounted": False, "lag": self.meter.readout(now)}

    def state(self) -> dict:
        self.clock.advance(READ_COST_S)
        self._pump()
        world = self.rt.state.snapshot()
        if WAR_LAG_S:
            self._war_lag(world)
        self.last = {"movement": self._movement(), "world": world, "events": []}
        return self.last

    def _war_lag(self, world: dict):
        """A monster's war flag off in `world` (a snapshot) till WAR_LAG_S (a draw) after it came on."""
        now, ours = self.clock.time(), {self.world.player.serial} | {p.serial for p in self.world.pets()}
        for key, m in world["mobiles"].items():
            s = int(key, 16)
            if s in ours or not (m.get("flags") or 0) & 0x40:
                self.war_seen.pop(s, None)
                continue
            if now < self.war_seen.setdefault(s, now + self.lag.choice(WAR_LAG_S)):
                m["flags"] &= ~0x40

    def movement(self) -> dict:
        self.clock.advance(MOVE_COST_S)
        self._pump()
        return {"movement": self._movement(), "events": []}

    def intent(self, text, kind=None, target=None, **extra):
        if text is not None:
            self.intents.append((self.clock.time(), kind, text))
            self.world._ev("intent", kind=kind, text=text, target=extra.get("target_serial"))
            self.world.intent(kind, text)

    # the proxy-independent helpers, as Link has them
    save_t0 = None               # Link.wait's world-save state (the sim has no world saves)
    wait = agent_link.Link.wait
    pos = agent_link.Link.pos
    open_containers = agent_link.Link.open_containers
