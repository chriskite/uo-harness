"""Who is fishing: Logan's spot skill from its parts as the game shows them, and every net throw with what it brought
(docs/FISHING_AI.md §2, policy 5).

    python harness/fisher.py CAPTURE [CAPTURE ...] [--db PATH]     # read the throws of captures (in time order); --db: store them

Spot skill = Fishing + Harvest links + (Harvest tier + 3) + the ship's Effective Fishing Skill + the net's bonus, and 10
more while Mariner's Fortune runs (the calculator at outlandsbutler.com/fishing). Every part changes over time (tier,
links, crew, leather), so none is a constant: each is read from the game where it shows, kept with the time it was read,
and `skill` is None until all have been seen once.
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import os
import re
import sys
from dataclasses import dataclass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fishing_spot as fs  # noqa: E402
from aspects import ASPECT_GUMP  # noqa: E402

LINKS_GUMP, SHIP_GUMP = 0xA604B6E2, 0xFB541B76
SKILL_FISHING = "18"                    # world.self.skills key; values in tenths
FORTUNE_SKILL, FORTUNE_S = 10.0, 180.0
TARGET_SKILL = 205.0                    # the calculator's: small fish stop (1,675 throws put it at 194-198)
LEATHERS = {"leather": 0, "dullhide": 2, "shadowhide": 4, "copperhide": 6, "bronzehide": 8, "goldenhide": 10, "rosehide": 12,
            "verehide": 14, "valehide": 16, "avarhide": 18}
EXCEPTIONAL_SKILL, MASTERCRAFTED_SKILL = 4, 8
NET_USES, NET_USES_A_SKILL = 100, 6.25  # a net's throws: 100 in plain leather, the more the better its leather
XP_A_TIER, XP_TIER_MAX = 500, 10        # the xp line's cap is 500 x (tier + 1) on tiers 0-4; higher ones unseen

OUTCOMES = {"You catch a fish.": "small", "You catch a large fish.": "large", "You catch a crab.": "crab",
            "You catch a lobster.": "lobster", "You have caught something unique.": "unique",
            "Something emerges from the water!": "spawn"}

_LINKS = re.compile(r"^Effective Harvest Skill \(\+([\d.]+)\)$")
_TIER = re.compile(r"^Tier (\d+)$")
_XP = re.compile(r"\(Harvest Aspect ([\d,.]+)/([\d,]+) xp\)")
_PLUS = re.compile(r"^\+([\d.]+)$")
_NET = re.compile(r"^(exceptional )?(?:(\w+) )?fishing net\b", re.I)


@dataclass
class Reading:
    value: float
    t: float


class FisherProfile:
    """The parts of the spot skill, each as last read."""

    def __init__(self):
        self.fishing: Reading | None = None
        self.links: Reading | None = None
        self.tier: Reading | None = None
        self.ship: Reading | None = None
        self.leather: str | None = None
        self.exceptional = False
        self.mastercrafted: bool | None = None      # shown only by a click on the net
        self.net_t = 0.0
        self.aspect_xp: tuple[float, float] | None = None
        self.fortune_until = -math.inf
        self._nets: set[int] = set()
        self._net_was: Reading | None = None        # its bonus as last stored (recall)

    def recall(self, con, char_serial: int | None = None):
        """Each part as the throws on record last had it, until it is read again: no runner opens the Mastery Chain or the
        ship's page, so what was read while someone played is all there is."""
        for part, attr in (("fishing", "fishing"), ("links", "links"), ("harvest", "tier"), ("ship", "ship"), ("net", "_net_was")):
            row = con.execute("SELECT t, json_extract(parts, ?1) FROM fishing_throws WHERE (?2 IS NULL OR char_serial = ?2) "
                              "AND json_extract(parts, ?1) IS NOT NULL ORDER BY t DESC LIMIT 1", (f"$.{part}", char_serial)).fetchone()
            if row is not None:
                setattr(self, attr, Reading(row[1] - 3 * (part == "harvest"), row[0]))

    def observe(self, world: dict, events, now: float):
        """Take in a state snapshot (its open gumps too) and the events since the last one."""
        sk = ((world.get("self") or {}).get("skills") or {}).get(SKILL_FISHING)
        if sk and sk.get("value") is not None:
            self.fishing = Reading(sk["value"] / 10.0, now)
        pack_nets = [(k, it) for k, it in (world.get("items") or {}).items()
                     if it.get("graphic") == fs.NET_GRAPHIC and it.get("name")]
        for k, it in pack_nets:
            self._net(int(k, 16), it["name"], now)
        for g in world.get("gumps") or ():
            if g.get("open"):
                self.hear({"ev": "gump_open", "gump_id": g.get("gump_id"), "lines": g.get("lines")}, now)
        for e in events:
            self.hear(e, now)

    def _net(self, serial: int, name: str, now: float):
        m = _NET.match(name.strip())
        leather = (m[2] or "leather").lower() if m else None
        if leather not in LEATHERS or (m[2] is None and not m[1]):
            return                                  # a special net, or one the shop made ("fishing net")
        self._nets.add(serial)
        if (leather, bool(m[1])) != (self.leather, self.exceptional):
            self.leather, self.exceptional, self.mastercrafted = leather, bool(m[1]), None
        self.net_t = now

    def hear(self, e: dict, now: float):
        """One world event: a gump opened, a line heard."""
        ev = e.get("ev")
        if ev == "gump_open":
            gid, lines = e.get("gump_id"), e.get("lines") or ()
            gid = int(gid, 0) if isinstance(gid, str) else gid
            if gid == LINKS_GUMP:
                got = [float(m[1]) for m in map(_LINKS.match, lines) if m]
                if got:
                    self.links = Reading(got[0], now)
            elif gid == ASPECT_GUMP:
                for a, b in zip(lines, lines[1:]):
                    if a == "Harvest" and (m := _TIER.match(b)):
                        self.tier = Reading(int(m[1]), now)
            elif gid == SHIP_GUMP:
                for a, b in zip(lines, lines[1:]):
                    if a == "Effective Fishing Skill" and (m := _PLUS.match(b)):
                        self.ship = Reading(float(m[1]), now)
        elif ev == "speech_heard":
            text = e.get("text") or ""
            if m := _XP.search(text):
                xp, cap = float(m[1].replace(",", "")), float(m[2].replace(",", ""))
                self.aspect_xp = (xp, cap)
                tier = cap / XP_A_TIER - 1
                if tier == int(tier) and 0 <= tier <= XP_TIER_MAX:
                    self.tier = Reading(int(tier), now)
            elif text.startswith("[mastercrafted") and e.get("serial") is not None:
                s = e["serial"]
                if (int(s, 16) if isinstance(s, str) else s) in self._nets:
                    self.mastercrafted = True
            elif "using mariner's fortune" in text.lower():
                self.fortune_until = now + FORTUNE_S

    def net_bonus(self) -> float | None:
        was = self._net_was.value if self._net_was is not None else None
        if self.leather is None:
            return was
        bonus = LEATHERS[self.leather] + EXCEPTIONAL_SKILL * self.exceptional
        if self.mastercrafted or (self.mastercrafted is None and was == bonus + MASTERCRAFTED_SKILL):
            bonus += MASTERCRAFTED_SKILL        # (only a click shows it: the same net as on record, which had it)
        return bonus

    def parts(self) -> dict[str, float | None]:
        v = lambda r: None if r is None else r.value    # noqa: E731
        return {"fishing": v(self.fishing), "links": v(self.links), "harvest": None if self.tier is None else self.tier.value + 3,
                "ship": v(self.ship), "net": self.net_bonus()}

    def fortune(self, now: float) -> bool:
        return now < self.fortune_until

    def skill(self, now: float, fortune: bool | None = None) -> float | None:
        """The spot skill of a throw at `now`; `fortune`: with or without Mariner's Fortune instead of as it is."""
        p = self.parts().values()
        if any(v is None for v in p):
            return None
        on = self.fortune(now) if fortune is None else fortune
        return round(sum(p) + FORTUNE_SKILL * on, 1)

    def aspect_full(self) -> bool:
        """The Harvest tier is at its cap and earns nothing until it is upgraded (know 13296)."""
        return self.aspect_xp is not None and self.aspect_xp[0] >= self.aspect_xp[1]

    def to_json(self, now: float) -> dict:
        """The Live page's spot skill (docs/FISHING_AI.md §5.2)."""
        times = {"fishing": self.fishing and self.fishing.t, "links": self.links and self.links.t,
                 "harvest": self.tier and self.tier.t, "ship": self.ship and self.ship.t,
                 "net": self.net_t or (self._net_was and self._net_was.t)}
        return {"skill": self.skill(now, False), "with_fortune": self.skill(now, True), "target": TARGET_SKILL,
                "fortune": self.fortune(now), "aspect_full": self.aspect_full(),
                "net": None if self.leather is None else {"leather": self.leather, "exceptional": self.exceptional,
                                                          "mastercrafted": self.mastercrafted},
                "parts": [{"part": k, "value": v, "age_s": None if times[k] is None else round(now - times[k])}
                          for k, v in self.parts().items()]}


@dataclass
class Throw:
    t: float
    x: int | None                   # the spot, as its prop's tile
    y: int | None
    n: int                          # the spot's how many'th throw
    outcome: str                    # OUTCOMES' values
    skill: float | None
    fortune: bool
    parts: dict


class ThrowWatch:
    """Net throws out of the world's events: what each brought, at which spot and with what skill."""

    def __init__(self, profile: FisherProfile):
        self.profile = profile
        self.spot: tuple[int, int] | None = None
        self.n = 0

    def at(self, xy: tuple[int, int]):
        """A net is thrown at a Fishing Spot's prop at `xy`. (Not where a runner is bound: it may have left for the next
        spot before the last throw's outcome comes.)"""
        if self.spot is None or max(abs(xy[0] - self.spot[0]), abs(xy[1] - self.spot[1])) > 6:
            self.spot, self.n = xy, 0

    def hear(self, e: dict, now: float) -> Throw | None:
        if e.get("ev") != "speech_heard":
            return None
        text = e.get("text") or ""
        out = OUTCOMES.get(text)
        if out is None:
            if text == "You have completely fished out that location.":
                self.spot = None
            return None
        self.n += 1
        x, y = self.spot or (None, None)
        p = self.profile
        return Throw(now, x, y, self.n, out, p.skill(now), p.fortune(now), p.parts())


def store(con, char_serial: int | None, throws, source: str):
    """Add throws to fishing_throws; one already there (same character and moment) is left as it is."""
    with con:           # (rolled back when the store is locked: a transaction left open reads the store as it was from then on)
        con.executemany(
            "INSERT OR IGNORE INTO fishing_throws(t, char_serial, x, y, n, outcome, skill, fortune, parts, source) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            [(th.t, char_serial or 0, th.x, th.y, th.n, th.outcome, th.skill, int(th.fortune), json.dumps(th.parts), source)
             for th in throws])


def fit_small(rows) -> tuple[float, float] | None:
    """(slope, skill at which small fish stop) of `share = slope * (zero - skill)`, the likeliest for rows
    [(skill, was it a small fish)]; None under 50 rows or without a range of skills to fit."""
    by = collections.defaultdict(lambda: [0, 0])
    for s, small in rows:
        by[round(s)][0] += bool(small)
        by[round(s)][1] += 1
    if sum(n for _, n in by.values()) < 50 or len(by) < 3:
        return None
    best, best_ll = None, -math.inf
    for zero10 in range(1600, 2400, 5):
        for slope4 in range(10, 161, 2):
            zero, slope, ll = zero10 / 10, slope4 / 10_000, 0.0
            for s, (k, n) in by.items():
                p = min(0.95, max(0.003, slope * (zero - s)))
                ll += k * math.log(p) + (n - k) * math.log(1 - p)
            if ll > best_ll:
                best, best_ll = (slope, zero), ll
    return best


def throws_in(base: str, profile: FisherProfile) -> tuple[int | None, list[Throw]]:
    """(character serial, the net throws) of a capture, the profile carried on through it."""
    import replay
    from world.runtime import WorldRuntime
    now = [0.0]
    rt = WorldRuntime(clock=lambda: now[0])
    watch, out, looked = ThrowWatch(profile), [], 0.0
    for t, d, _src, p in replay.iter_packets(base):
        now[0] = t
        if d == "c2s" and p[0] == 0x06:
            it = rt.state.items.get(int.from_bytes(p[1:5], "big"))
            if it is not None and it.graphic in fs.FISHING_SPOT_GRAPHICS and it.container is None and it.x is not None:
                watch.at((it.x, it.y))
        try:
            rt.feed_packet(d, p)
        except Exception:  # noqa: BLE001 - a packet the model can't read costs the log nothing
            continue
        evs = rt.drain_events()
        if evs and t - looked >= 5.0:
            looked = t
            profile.observe(rt.state.snapshot(), (), t)
        for e in evs:
            profile.hear(e, t)
            th = watch.hear(e, t)
            if th is not None:
                out.append(th)
    return rt.state.self.serial, out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("captures", nargs="+", help="session paths without suffix, in time order")
    ap.add_argument("--db", default=None, help="store the throws in this memory store")
    a = ap.parse_args(argv)
    profile, rows = FisherProfile(), []
    con, sailed = None, []
    if a.db:
        import fishing_opt
        import memory
        con = memory.connect(a.db)
        sailed = fishing_opt.voyages(con)
    for base in a.captures:
        me, ths = throws_in(base, profile)
        rows += ths
        if con is not None:
            # the runner's own voyages are captured too, and stored by itself
            store(con, me, [th for th in ths if not any(t0 <= th.t <= t1 for t0, t1 in sailed)], os.path.basename(base))
        end = ths[-1].t if ths else 0.0
        n = len(ths)
        c = collections.Counter(th.outcome for th in ths)
        print(f"{os.path.basename(base)}: {n} throws, small {c['small'] / max(1, n):.1%}, spawn {c['spawn'] / max(1, n):.1%}, unique "
              f"{c['unique'] / max(1, n):.1%}; skill at the end {profile.skill(end, False)} / {profile.skill(end, True)} {profile.parts()}")
    known = [(th.skill, th.outcome == "small") for th in rows if th.skill is not None]
    print(f"{len(rows)} throws, {len(known)} at a known skill; small fish end at (slope, skill): {fit_small(known)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
