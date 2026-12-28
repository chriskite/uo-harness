"""Friendly spins with allies on a hunt run (user 2026-12-28): the first time an ally is within GREET_R of us on a
run we spin for them, and whenever an ally in view spins we spin back, each a person's reaction after it was seen.
docs/HUNT_LOOP.md "Spins with allies".

An ally is a player of our guild or alliance (threats.ally: green to us, or our guild's tag), not a pet, a ghost or
staff. A spin of theirs is the world model's `spin` event (world/runtime.py `_note_turn`: a full turn in place).
`Greeter` only keeps what is owed; HuntLoop.ally_spin decides when it is safe and does the spin (agent_link.spin)."""
from __future__ import annotations

import time

import threats
from agent_link import cheb, serial_of

GREET_R = 14                # tiles (user 2026-12-28)
REPLY_KEEP_S = 15.0         # a spin we couldn't answer for this long (a fight) goes unanswered
RETRY_S = 5.0               # after a spin that was cut short, before the greeting is tried again


class Greeter:
    def __init__(self, human):
        self.human = human
        self.upto = 0           # Link.events read up to here
        self.greeted = set()    # serials we have spun for this run
        self.due = {}           # serial -> when to greet them (they are within GREET_R)
        self.reply = None       # {serial, name, direction, seen, due}: the first spin not answered yet

    @staticmethod
    def allies(st: dict) -> dict:
        """{serial: (name, distance)} of the allied players in view."""
        world, pos = st["world"], st["movement"].get("pos")
        me, mine = world["self"], st["movement"].get("self_serial")
        labels, out = world.get("labels") or {}, {}
        if not pos:
            return out
        for key, m in world["mobiles"].items():
            if m.get("x") is None or m.get("pet") or not threats.ally(m, me) or serial_of(key) == mine:
                continue
            if threats.identify(m, labels.get(key))[1]:
                out[serial_of(key)] = (labels.get(key) or m.get("name") or key, cheb(pos, (m["x"], m["y"])))
        return out

    def see(self, st: dict, events: list, times: list):
        """Read a state and the events since the last call: who is owed a spin, and from when."""
        now, allies = time.monotonic(), self.allies(st)
        for ev, t in zip(events[self.upto:], times[self.upto:]):
            if ev.get("ev") != "spin" or self.reply is not None or time.time() - t > REPLY_KEEP_S:
                continue                     # an older one: from before the run, or a long act
            s = serial_of(ev["serial"])
            if s in allies:
                self.reply = {"serial": s, "name": allies[s][0], "direction": ev["direction"], "seen": now,
                              "due": now + self.human.reaction("read")}
        self.upto = len(events)
        if self.reply is not None and (self.reply["serial"] not in allies or now - self.reply["seen"] > REPLY_KEEP_S):
            self.reply = None
        near = {s for s, (_, d) in allies.items() if d <= GREET_R and s not in self.greeted}
        self.due = {s: self.due[s] if s in self.due else now + self.human.reaction("read") for s in near}

    def next_due(self) -> float | None:
        """When the next owed spin is due (monotonic), None with none owed."""
        return min([*self.due.values(), *([self.reply["due"]] if self.reply else [])], default=None)

    def ready(self, st: dict) -> dict | None:
        """The spin due now: {why: "reply" | "greet", serial, name, direction (None: ours to choose)}, else None."""
        now = time.monotonic()
        if self.reply is not None and self.reply["due"] <= now:
            return {"why": "reply", **{k: self.reply[k] for k in ("serial", "name", "direction")}}
        s = min((s for s, t in self.due.items() if t <= now), key=self.due.get, default=None)
        if s is None:
            return None
        return {"why": "greet", "serial": s, "name": self.allies(st).get(s, (f"0x{s:08X}",))[0], "direction": None}

    def spun(self, st: dict):
        """We spun: it answers the spin seen before it, and greets every ally within GREET_R (they all saw it)."""
        self.greeted |= {s for s, (_, d) in self.allies(st).items() if d <= GREET_R}
        self.due, self.reply = {}, None

    def cut_short(self):
        """Our spin was cut short: the answer is dropped, the greetings tried again RETRY_S later."""
        self.reply = None
        self.due = {s: time.monotonic() + RETRY_S for s in self.due}
