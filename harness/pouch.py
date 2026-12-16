"""Trapped pouches: where the lumber runner keeps its logs, and the thief alarm
(docs/PLAN.md "Keep thieves off the logs"; docs/NOTES.md "A trapped pouch popped by its owner").

    pack_pouches(world, pack) -> {serial: {hue, container, live}}   pouches in the pack, any depth
    live(world, pack) -> [serial]          trapped (hue 38) ones, shallowest first
    contents(world, container, graphics=None) -> [(serial, item)]   items directly inside
    holding(world, pack, graphics) -> [serial]   live pouches holding any of `graphics`
    PopWatch().observe(world, pack, pos, events, now) -> [pop]
    captured_loot_bag(char_serial) -> {container, tag, t} | None   the user's latest grid-loot drop (captures)
    loot_bag_setting(memory, char) -> (serial | None, why)   the loot bag: the store's, else the captures'
    loot_into(world, pack, want) -> serial          where a loot drop goes now: `want` while in the pack, else the pack
    in_bag(items, serial, bag) -> bool               an item inside `bag` at any depth
    open_container(io, human, world, serial)        open like the client, a live trapped pouch with two double-clicks

A trapped pouch is a pouch (graphic 0x0E79) with hue 38, as Errol the provisioner sells it
("Trapped Pouch", 25 gp; live 2026-10-04, session 20261004_113229 at 1:25). A double-click sets
the trap off instead of opening it [INFERENCE: RunUO TrapableContainer.OnDoubleClick runs
ExecuteTrap and opens only when no trap went off; live, no 0x24 followed either pop], whoever
double-clicks it: the owner, or a thief snooping it. After that it is an ordinary pouch (hue 0)
that opens on the next double-click.

A pop shows as, in one flush (live 2026-10-04 2:31 and 2:52, the owner's pops):
  - `sound` 0x0307 on the pouch's tile, which is ours while it is in our pack (S2C 0x54),
  - five location explosions 0x36BD (S2C 0xC0 type 2, no source or target) on the tiles around
    it: x-1, x+1, y-1, y+1 and x+1,y+1 at z+11, exactly RunUO's MagicTrap,
  - the pouch re-sent (0x25) with hue 0,
  - for the owner's pop also 1 hit lost ("-1" over our head, 0xA1) and the system line "You now
    have N trapped pouches remaining." [INFERENCE: RunUO damages the one who opened it, so a
    thief's pop costs the thief the hit, not us; the line's recipient is unmeasured.]
The trap does not re-arm: a spent pouch opened at once 27 min later (20261214_215529 0x4BBC05E7), and both pouches the
client reopened at its next login (20261214_173716) opened at once.

The loot bag (docs/HUNT_LOOP.md "Loot"; docs/ANTICHEAT.md "The loot bag"): the user loots through ClassicUO's grid loot
gump with "Set loot bag" on a trapped pouch in his bag. The captures (the 2026-12-16 nightly, 10 manual stretches
20261214_103906 .. 20261215_103515) hold 503 such drops from a corpse into a pouch (0x0E79 inside a 0x0E76 bag, 214 of
them gold, 5 pouches, about one a session): the client's 0x07 lift of the whole stack and its 0x08 drop in the same
instant (0-1 ms), 22 bytes, x and y 0x7FFFFFFF, z 0, grid 0, the pouch as the container, 0.55-1.11 s apart (median
0.89; the runner's drops into the backpack: 0.85). The pouch stays closed: the server takes the drop and answers with a
0x25 of the new item in it (or, merged into a pile there, a 0x1D of the dropped serial and a 0x25 of the pile), so the
world model knows what we dropped in. At the drop-off the Razor script's "from backpack" entries (the tomes' Add All,
the bank deposit's gold, the stockpile's Restock, the shelf) take items out of the closed pouch too: 20261214_103906
8144.4-8144.5 the pouch's aspect cores, gems and its gold pile 0x48CC0874 went with the entries' picks, and the user's
single-click then named it "(1 items)"; three drop-offs left 1, 3 and 1 item(s), runes 0x9BD3-0x9BD9 and a map
0x1120A, all of `to_chest`, which the user moved into the chest after opening the pouch: its first double-click set it
off (-1 hit on Logan, "You now have 3 trapped pouches remaining."), the second opened it (0x24, 0x3C), 0.34-0.42 s
apart.
The world model turns the sound and the explosions within 2 tiles of us into `sound` and
`effect` events (harness/world/runtime.py NEAR_SELF); the hue is in world.items.

PopWatch sorts each signal into ours or not. Ours: a double-click (C2S 0x06, the `dclick` event,
the agent's or the client's) on that pouch while it was live, for the hue change; any such
double-click within OWN_POP_S before it, for an explosion or the sound (they don't name the
pouch). Anything else is a pop we didn't cause: the thief alarm. An explosion potion or spell
going off next to us also reads as one [INFERENCE: RunUO's explosion potion uses 0x36BD and
0x0307 too]; the response (leave) is right for those as well.
"""
from __future__ import annotations

import json
import os
import time

import actions
import ledger

POUCH_GRAPHIC = 0x0E79
TRAPPED_HUE = 38
EXPLOSION = 0x36BD              # the location effect, five per pop
EXPLOSION_SOUND = 0x0307
EFFECT_AT_LOCATION = 2          # S2C 0xC0 type
POP_NEAR = 2                    # tiles from us an explosion or the sound may be (they ring our tile)
OWN_POP_S = 3.0                 # an explosion this soon after our double-click on a live pouch is ours
OWN_SKEW_S = 0.5                # the signal may carry a time slightly before the runner's own note
CARRY = 3                       # pouches a run carries: one used up a trip (lumber_opt plan, low_supplies)
LOOT_BAG_KEY = "loot_bag"       # store meta, per character (charsel.meta_key): the loot bag `ctl lootbag set` names
LOOT_BAG_SCAN_KEY = "loot_bag_scan"   # store meta, per character: {through: the newest closed capture read, found}
CAPTURE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
CAPTURE_SCAN_FILES = 20         # the newest session captures of the character read for its latest grid-loot drop
GRID_DROP_S = 0.05              # the grid loot's lift -> drop (0-1 ms live; a dragged item's drop comes 0.4 s+ later)
DROP_ANY = "7fffffff7fffffff"   # the drop's x and y (0x7FFFFFFF): "anywhere in the container"
POP_WAIT_S = 4.0                # our double-click on a live pouch -> its hue 0 (convert.POP_WAIT_S)
OPEN_WAIT_S = 3.0               # a double-click -> the server's 0x24


def _serial(v) -> int:
    return int(v, 16) if isinstance(v, str) else int(v)


def pack_pouches(world: dict, pack: int) -> dict[int, dict]:
    """{serial: {hue, container, depth, live}} for every pouch in the pack, nested ones too."""
    items = ledger.pack_items({"world": world}, pack)
    out = {}
    for s, it in items.items():
        if it["graphic"] != POUCH_GRAPHIC:
            continue
        depth, c = 1, it["container"]
        while c != pack and c in items:
            depth, c = depth + 1, items[c]["container"]
        out[s] = {"hue": it["hue"], "container": it["container"], "depth": depth,
                  "live": it["hue"] == TRAPPED_HUE}
    return out


def live(world: dict, pack: int) -> list[int]:
    """The trapped (hue 38) pouches in the pack, shallowest first, then by serial."""
    pp = pack_pouches(world, pack)
    return sorted((s for s, p in pp.items() if p["live"]), key=lambda s: (pp[s]["depth"], s))


def contents(world: dict, container: int, graphics=None) -> list[tuple[int, dict]]:
    """[(serial, item)] directly inside `container` (of `graphics` when given)."""
    out = []
    for key, it in (world.get("items") or {}).items():
        c = it.get("container")
        if c is not None and _serial(c) == container and (graphics is None or it.get("graphic") in graphics):
            out.append((_serial(key), it))
    return sorted(out, key=lambda x: x[0])


def holding(world: dict, pack: int, graphics) -> list[int]:
    """The live pouches with any of `graphics` directly inside, in live() order."""
    return [s for s in live(world, pack) if contents(world, s, graphics)]


class PopWatch:
    """Pops of the trapped pouches in our pack, ours or not (module docstring)."""

    def __init__(self, own_s: float = OWN_POP_S):
        self.own_s = own_s
        self.live: set | None = None       # live pouches at the last observe (None before the first)
        self.own: dict[int, float] = {}    # pouch serial -> time we double-clicked it while live
        self.last_own_t: float | None = None

    def own_pop(self, serial: int, t: float):
        """We are about to double-click this live pouch (the runner says so before sending)."""
        self.own[serial] = t
        self.last_own_t = t if self.last_own_t is None else max(self.last_own_t, t)

    def _ours(self, t) -> bool:
        return (self.last_own_t is not None and t is not None
                and -OWN_SKEW_S <= t - self.last_own_t <= self.own_s)

    def observe(self, world: dict, pack: int | None, pos, events, now: float) -> list[dict]:
        """Fold the world events since the last call ([(t, event)]) and the pack now into
        pops: [{signal: 'hue' | 'explosion' | 'sound', t, own, serial (hue), x, y}].
        `pos`: our (x, y) for the explosion/sound distance (None: any distance)."""
        cur = set(live(world, pack)) if pack is not None else set()
        known = cur | (self.live or set())
        pops = []
        for t, ev in events:
            kind = ev.get("ev")
            if kind == "dclick" and ev.get("serial") in known:
                self.own_pop(ev["serial"], t)
                continue
            if kind == "effect" and ev.get("type") == EFFECT_AT_LOCATION and ev.get("graphic") == EXPLOSION:
                sig = "explosion"
            elif kind == "sound" and ev.get("sound") == EXPLOSION_SOUND:
                sig = "sound"
            else:
                continue
            x, y = ev.get("x"), ev.get("y")
            if pos is not None and (x is None or max(abs(x - pos[0]), abs(y - pos[1])) > POP_NEAR):
                continue
            pops.append({"signal": sig, "t": t, "own": self._ours(t), "serial": None, "x": x, "y": y})
        if self.live is not None and pack is not None:
            pouches = pack_pouches(world, pack)
            for s in sorted(self.live - cur):
                if s in pouches:                   # still ours, no longer trapped: it went off
                    pops.append({"signal": "hue", "t": now, "own": s in self.own, "serial": s,
                                 "x": None, "y": None, "hue": pouches[s]["hue"]})
        self.live = cur if pack is not None else self.live
        return pops


def _login_serial(path: str) -> int | None:
    """The character a session capture logged in (the server's first 0x1B), from its first rows."""
    with open(path, encoding="utf-8", errors="replace") as f:
        for n, line in enumerate(f):
            if n > 400:
                return None
            if '"id": "0x1B"' in line and '"s2c"' in line:
                return int(json.loads(line)["hex"][2:10], 16)
    return None


def _grid_drops(path: str):
    """(t, container) of every grid-loot drop the user's client sent in one capture: the client's 0x07 and its 0x08 of
    the same serial within GRID_DROP_S, x and y 0x7FFFFFFF."""
    lift = None
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if '"src": "client"' not in line:
                continue
            if '"id": "0x07"' in line:
                r = json.loads(line)
                lift = (r["t"], r["hex"][2:10])
            elif '"id": "0x08"' in line:
                r = json.loads(line)
                h = r["hex"]
                if lift is not None and lift[1] == h[2:10] and r["t"] - lift[0] <= GRID_DROP_S \
                        and h[10:26] == DROP_ANY and len(h) == 44:
                    yield r["t"], int(h[36:44], 16)
                lift = None


def captured_loot_bag(char_serial: int | None = None, log_dir: str | None = None,
                      files: int = CAPTURE_SCAN_FILES, after: str | None = None) -> dict | None:
    """The container of the user's latest grid-loot drop by the captures ({container, tag, t}), reading the newest
    `files` session captures of `char_serial` (any character's when None) newest first, only those named after
    `after` when given; None when none holds one. Its container is the client's loot bag, or the backpack itself when
    no loot bag was set."""
    read = 0
    for name in _captures(log_dir):
        if after is not None and name <= after:
            return None
        path = os.path.join(log_dir or CAPTURE_DIR, name)
        if char_serial is not None and _login_serial(path) not in (char_serial, None):
            continue
        last = None
        for last in _grid_drops(path):
            pass
        if last is not None:
            return {"container": last[1], "tag": name[len("session_"):-len(".jsonl")], "t": last[0]}
        read += 1
        if read >= files:
            return None
    return None


def _captures(log_dir: str | None = None) -> list[str]:
    """The session capture files (session_<tag>.jsonl), newest first."""
    try:
        return sorted((n for n in os.listdir(log_dir or CAPTURE_DIR)
                       if n.startswith("session_") and n.endswith(".jsonl")), reverse=True)
    except OSError:
        return []


def loot_bag_setting(memory, char_serial: int | None, log_dir: str | None = None) -> tuple[int | None, str]:
    """Character `char_serial`'s loot bag and where it comes from: the store meta LOOT_BAG_KEY (`ctl lootbag set`),
    else the user's latest grid-loot drop in the captures (captured_loot_bag). (None, why) when neither names one
    ("pack" set, no capture)."""
    import charsel
    import task_wrap
    raw = task_wrap.meta_get(memory, charsel.meta_key(LOOT_BAG_KEY, char_serial))
    if raw:
        if raw == "pack":
            return None, "the store's setting: the backpack (ctl lootbag set pack)"
        return _serial(raw), "the store's setting (ctl lootbag set)"
    # the captures read before (LOOT_BAG_SCAN_KEY) aren't read again: only the newer ones and the newest, which the
    # proxy may still be writing (a full read of the newest 20 is up to ~5 GB)
    key = charsel.meta_key(LOOT_BAG_SCAN_KEY, char_serial)
    cached = json.loads(task_wrap.meta_get(memory, key) or "{}")
    names = _captures(log_dir)
    got = captured_loot_bag(char_serial, log_dir, after=cached.get("through")) or cached.get("found")
    if len(names) > 1:
        task_wrap.meta_set(memory, key, json.dumps({"through": names[1], "found": got}))
    if got is None:
        return None, "no grid-loot drop in the captures"
    return got["container"], f"the captures: your grid loot's latest drop ({got['tag']})"


def in_bag(items: dict, serial, bag: int) -> bool:
    """Whether item `serial` lies inside container `bag` at any depth (not `bag` itself)."""
    it, seen = items.get(f"0x{_serial(serial):08X}"), set()
    while it is not None and it.get("container") is not None:
        c = _serial(it["container"])
        if c == bag:
            return True
        if c in seen:
            return False
        seen.add(c)
        it = items.get(f"0x{c:08X}")
    return False


def loot_into(world: dict, pack: int, want: int | None) -> int:
    """Where a loot drop goes now: the loot bag `want` while the world model has it in the pack, else the pack."""
    if want is None or want == pack or not in_bag(world["items"], want, pack):
        return pack
    return want


def open_container(io, human, world: dict, serial: int, *, log=None) -> str | None:
    """Open container `serial` as the client does: a double-click, the server's 0x24. A live trapped pouch (hue 38) only
    goes off on the first (its hue 0, a hit on us, "You now have N trapped pouches remaining."); the second double-click
    opens it (the user's drop-offs: 0.34-0.42 s apart). `io`: send(pkt), poll() -> (state, events). None once open,
    else why not."""
    def wait(done, timeout):
        end = time.monotonic() + timeout
        while True:
            st, evs = io.poll()
            if done(st, evs):
                return st
            if time.monotonic() > end:
                return None
            time.sleep(0.05)

    def opened(_st, evs):
        return any(e.get("ev") == "container_open" and _serial(e.get("serial") or 0) == serial for e in evs)
    key = f"0x{serial:08X}"
    it = world["items"].get(key) or {}
    if it.get("graphic") == POUCH_GRAPHIC and it.get("hue") == TRAPPED_HUE:
        human.wait("use")
        io.poll()
        io.send(actions.dclick(serial))
        if wait(lambda st, _e: (st["world"]["items"].get(key) or {}).get("hue") != TRAPPED_HUE, POP_WAIT_S) is None:
            return f"trapped pouch {key} didn't go off on our double-click"
        if log is not None:
            log(f"set off the trapped pouch {key} (its trap: a hit) to open it")
    human.wait("use")
    io.poll()
    io.send(actions.dclick(serial))
    if wait(opened, OPEN_WAIT_S) is None:
        return f"container {key} didn't open"
    human.wait("find")
    return None


def thief_pops(pops: list[dict]) -> list[dict]:
    """The pops that are a thief at our logs: not ours, and one of our live pouches went off (its
    hue 38 -> 0). An explosion or its sound near us alone is someone else's pouch: live 2026-10-06
    (lumber-20261006-111829-94a3) a sound at the busy guild-house landing right after our recall
    stopped the run as a thief while our pouch was still armed. With the hue change, the sound and
    explosion come along as evidence."""
    alarm = [p for p in pops if not p["own"]]
    return alarm if any(p["signal"] == "hue" for p in alarm) else []
