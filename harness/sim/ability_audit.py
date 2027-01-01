"""The ability audit: every creature of a dungeon, every thing it can do to us, and whether the simulator and the
runner know it: the read a player does before going in.

    python harness/sim/ability_audit.py --scenario ossuary [--level 3] [--logs LOGS] [--json OUT] [--no-captures]

One row an ability. A creature is a type the scenario spawns (its `spawns`, and what a special brings in), a row of its
kb (`<S>_kb.json`: the wiki's creatures of the dungeon) or a type that made an emote in the captures; its levels are
where its spawns stand among the scenario's level areas (dungeon_day.places; `other`: the walk-in, `-`: no spawn in the
scenario). `--level` keeps the creatures of one level. An ability comes from every source that has it, and the sources
are merged by name (`norm`: the words of a name; one source's words inside another's are the same ability, so the
emote '*charges*', the scenario's `charge` and the wiki's "Fiery Charge" are one row):

- **wiki**: the kb row's `specials` (in these files each is the tamed creature's follower ability: that the wild one
  uses it is a guess, and the row says so);
- **kb stats**: `magery` or a mage AI (spells), an `ai` of ranged (ranged attack), `poison` / `poisoning`, `stealth`,
  any other `ai` but melee;
- **scenario**: its `specials` (a `rotation`'s moves one each, a spray's `alt` (the turn it does that instead) one of
  its own; an entry's `also` emotes are more lines of that ability, such as its hit's), `ranged_observed` and
  `melee_observed` entries: what was measured, and what the simulator plays;
- **captures**: the emotes ("*...*") that type made over itself while we stood in the scenario's region in its
  `calibration.tags` (each capture replayed through `WorldRuntime`, as damage_review.scan reads them; the server's
  state emotes, damage_review.STATE_EMOTES and OUR_MARKS, left out; a victim's name in one replaced by `<name>`),
  with the median time between two of one creature and the numbers over Logan within AFTER_S after one made within
  NEAR_R of him. That last is a guess, worded as one: whose number it was is not known.

The columns: **who is hit** (radius, centre, reach), **warning** (the emote or animation and its lead), **on Logan**
(the numbers), **period**; `?` where no source says. **simulator**: `yes` with the scenario entry's kind (or the kb
stat scenario.creature_spec turns into shots), else `no`. **runner**: the rules that name the ability, read from the
runner's own modules (`runner_tables`: every upper-case table of aggro, agent_link and tamer holding the type or the
emote, the `_GRAPHICS` tables holding the special's ground art in the table's `_HUE`, and aggro's helpers called for
the type), each kept only for the shape of ability it is about (RULES) and, where the table's value is a distance
kept, only when that is beyond the ability's radius; `none` otherwise. An entry of a `GROUND_*` table (the ground
marks and pops) under the ability's own name is shown too, as a guess. **gap**:

- `unmodelled`: seen in the captures, not in the simulator;
- `no rule`: in the simulator, nothing in the runner names it (a rule that is only such a guess doesn't count);
- `unseen`: never observed: a wiki special nothing has measured, or a kb stat the simulator plays by the wiki's
  numbers alone;
- blank: measured, simulated, and a rule names it. That is not "handled well": the table shows which rule, a reader
  judges whether it is enough.

Rows are sorted by gap, then by the creature's damage to us in `<S>_observed.json` (`damage_to_us`: n x mean). Under
the table: the count by gap, the spawned types with no kb row or no observed data, and the creatures with no ability
row at all. What the audit can't see: an ability with no emote and no wiki row (a hit announced only by an animation,
ground art or a line to the victim: damage_review.py finds those by their damage), and whether a rule is any good.
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures
import json
import os
import re
import statistics
import sys

HARNESS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(HARNESS)
DATA = os.path.join(HARNESS, "data", "sim")
if HARNESS not in sys.path:
    sys.path.insert(0, HARNESS)

AFTER_S = 4.0            # a number over Logan this long after an emote is counted with it (a guess)
NEAR_R = 14              # ...for an emote made within this of him (damage_review.CUE_R)
PERIOD_MAX_S = 60.0      # two emotes of one creature farther apart are two fights, not a period
GAPS = ("unmodelled", "no rule", "unseen", "")   # the table's order
# emotes over a monster that say what was done to it or how it defends, not what it does to us (left out with
# damage_review.STATE_EMOTES): our pets' poison on it (tamer.TEXT_POISONED), a song's break; then, by their passive
# form and their spread over unrelated types in the seven dungeons' captures [INFERENCE: that they are marks put on
# it], '*taunted*' (11 types), '*shield bashed*' (4), '*intimidated*' (3), '*chilled*' (2), '*cursed*' (1); and
# '*deflects*' (4 types), a defence as STATE_EMOTES' '*parries spell*'. An emote with a digit in it is a timer the
# client's overlay shows ('*discord 1m 8s*'), left out too.
OUR_MARKS = ("*looks violently ill*", "*barding break*", "*taunted*", "*shield bashed*", "*intimidated*", "*chilled*",
             "*cursed*", "*deflects*")
# a capitalised word in a creature's emote names its victim ('*entraps <a pet's name>*'): the emote is kept, the name
# is not (no pet's or player's name leaves a capture through this table)
NAMED = re.compile(r"\s[A-Z].*(?=\*$)")
# the emote sim/world.py puts over a monster for a special of this kind when the entry has no `text` / `cue` of its
# own (World._overhead in its specials): the name a capture's emote is matched to the scenario entry by
KIND_EMOTES = {"charge": "*charges*", "blink": "*phases*", "wail": "*wails*", "transfix": "*attempts to transfix*",
               "feed": "*attempts to feed*", "large_swing": "*takes large swing*", "dematerialize": "*dematerializes*",
               "lurk": "*emerges*", "brood": "*digs*"}
# ...and the emote that ends one (live over the rag witch and the banshee, coming back): the same ability's
KIND_ALSO = {"dematerialize": "*materializes*"}
STEALTH_WORDS = frozenset(("stealth", "vanish", "backstab", "lurk", "dematerialize", "dive"))
# a scenario entry's `<these>_player` keys are numbers on Logan (`per_player`, `chance_player` are not)
PLAYER_NUMBERS = ("damage", "tick", "strike", "first", "melee")
# filler words of an emote, dropped before names are compared ('*prepares execution*' is the `execution`)
STOP = frozenset(("a", "an", "the", "of", "to", "its", "begins", "prepares", "attempts", "takes", "readies"))
SOURCES = ("specials", "ranged_observed", "melee_observed", "captures", "kb stats", "wiki")   # a field's first sayer
AI_ABILITY = {"mage": "spells", "meleemage": "spells", "ranged": "ranged attack"}   # the kb's AI -> the ability's name
# A runner table -> (the shapes of ability it is about, None: any; whether its value is a distance kept, so that it
# covers only a radius under it; what the runner does by it). None: left out (another table or helper says it). A
# table found that is not here (a new one) is shown by its name for every ability of the type. The shapes: `area`
# (round itself), `target` (on its target, and round that one), `ranged` (a spell or shot), `melee` (its swing), `hit`
# (an effect rolled on its hits: covered as its swings are, and as its shots where it shoots), `charge`, `stealth`.
RULES = {
    "aggro.NEVER_AGGRO": (None, False, "never woken"),
    "aggro.FLEE": (None, False, "run from on sight"),
    "aggro.SHY_EXTRA": None,                     # aggro.shy answers
    "aggro.BACKLASH_TYPES": (("ranged",), False, "left alone when every attack pet casts (--avoid-backlash)"),
    "aggro.SHOOTERS": (("ranged",), False, "the shot rules; its respawn spot kept out of"),
    "aggro.STEALTH_CLOSED": (("stealth",), False, "the tiles by its spawn spot closed unless a pet guards them"),
    "aggro.BACKSPAWN_OFF": (("stealth",), False, "its spawn spot not kept out of"),
    "tamer.CHARGERS": (("charge",), False, "stand off it and the pet it fights"),
    "tamer.AREA_R": (("area",), True, "stand that far off it and the pet beside it"),
    "tamer.AREA_FAR": (("area",), True, "its far ring: that far off its own tile"),
    "tamer.TARGET_AREA": (("target", "ranged"), True, "(reach, keep): keep off each pet within its reach"),
    "tamer.TARGET_AREA_FAR": (("target", "ranged"), True, "(reach, keep): out of all of it between vet channels"),
    "tamer.TARGET_TILE": (("target",), False, "reach: step off the tile of a pet it can hit"),
    "tamer.PLAYER_AREA": (("target",), True, "(reach, keep): with us in its reach, that far off each pet"),
    "tamer.AT_PETS": (("ranged",), False, "its shots taken to go at the pets"),
    "tamer.COVER_UNHELD": (("ranged",), False, "cover from its shot not held by the pets"),
    "tamer.SPRAY_R": (("area",), False, "keep out of its cone"),
    "tamer.GRIPPERS": (None, False, "its grip line on Logan: 'All Kill' at it (Team.grip_kill, tamer.GRIP_KILL)"),
}
# an emote constant -> what the runner does on that emote (else: "the emote is read")
EMOTE_RULES = {"tamer.TEXT_CHARGES": "2+ off every pet within its jump till it lands (Team.windup_step)"}
# a rule found only by its name (a `GROUND_*` table's key equal to the ability's name): shown, worded as the guess it
# is, and not enough to clear `no rule`
GUESS = "(named alike: a guess that it is this)"
WORD = re.compile(r"[a-z]+")
WIKI = re.compile(r"^\s*([^(:]+?)\s*(?:\((\w+)\))?\s*:\s*(.*)$", re.S)
WIKI_PERIOD = {"Cooldown": "on a cooldown (wiki)", "Passive": "a chance on its hits or casts (wiki)",
               "Innate": "always (wiki)"}


def span(v) -> str:
    """A number or a [lo, hi(, median)] list as text: "8.4", "26-33", "26-33 (median 31)"; "?" for None."""
    if v is None or isinstance(v, bool):
        return "?"
    if not isinstance(v, (list, tuple)):
        return f"{v:g}" if isinstance(v, (int, float)) else str(v)
    if not v or any(not isinstance(x, (int, float)) for x in v):
        return "?"
    s = f"{v[0]:g}" if v[0] == v[1 if len(v) > 1 else 0] else f"{v[0]:g}-{v[1]:g}"
    return f"{s} (median {v[2]:g})" if len(v) > 2 and v[0] != v[1] else s


def norm(name: str) -> frozenset:
    """The name's words as a set, lower-case, a plural 's' and the filler words (STOP) dropped: what two sources'
    names are compared by."""
    out = set()
    for w in WORD.findall((name or "").lower().replace("_", " ")):
        if w in STOP:
            continue
        if len(w) > 4 and w.endswith("ies"):
            w = w[:-3] + "y"
        elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.add(w)
    return frozenset(out)


# ---------------------------------------------------------------------------------------------------------------
# The captures: a type's emotes
# ---------------------------------------------------------------------------------------------------------------

def scan(job) -> tuple[str, list[dict]]:
    """(tag, rows) of one capture: a row an emote a hostile creature made while we stood in the scenario's region,
    {tag, t, key, serial, text, d (Logan's distance from it), after: [[seconds later, the number over Logan], ...]};
    one {tag, error} row for a capture that is missing or doesn't replay."""
    logs, tag, scenario = job
    import damage_review as dr
    import replay
    from sim import calibrate
    from world.runtime import WorldRuntime
    calibrate.configure(scenario)
    now = [0.0]
    rt = WorldRuntime(clock=lambda: now[0])
    st = rt.state
    rows, recent = [], collections.deque()
    try:
        for t, d, _src, p in replay.timed_packets(os.path.join(logs, f"session_{tag}")):
            now[0] = t
            rt.feed_packet(d, p)
            events = rt.drain_events()
            me = st.self
            if not calibrate.in_region(me.x, me.y, me.map):
                continue
            for e in events:
                if e["ev"] == "damage":
                    if e["serial"] == me.serial and int(e.get("amount") or 0) > 0:
                        while recent and t - recent[0]["t"] > AFTER_S:
                            recent.popleft()
                        for r in recent:
                            r["after"].append([round(t - r["t"], 2), int(e["amount"])])
                    continue
                if e["ev"] != "speech_heard":
                    continue
                text = e["text"] or ""
                if e["serial"] == me.serial:
                    if text.startswith("-") and text[1:].isdigit():
                        while recent and t - recent[0]["t"] > AFTER_S:
                            recent.popleft()
                        for r in recent:
                            r["after"].append([round(t - r["t"], 2), int(text[1:])])
                    continue
                m = st.mobiles.get(e["serial"])
                if m is None or m.x is None or m.pet or m.notoriety not in dr.HOSTILE or not dr.creature(m.name):
                    continue
                if not (len(text) > 2 and text.startswith("*") and text.endswith("*")) or text in dr.STATE_EMOTES \
                        or text.lower() in OUR_MARKS or any(ch.isdigit() for ch in text):
                    continue
                row = {"tag": tag, "t": round(t, 3), "key": dr.key(m.name), "serial": e["serial"],
                       "text": NAMED.sub(" <name>", text),
                       "d": dr.cheb((m.x, m.y), (me.x, me.y)), "after": []}
                rows.append(row)
                recent.append(row)
    except (OSError, ValueError) as e:          # no such capture, or one whose rows don't match its raw packets
        return tag, [{"tag": tag, "error": str(e)[:200]}]
    return tag, rows


def scan_all(logs: str, scenario: str, tags: list[str]) -> list[dict]:
    """The emote rows of every capture of `tags`, each replayed in its own process (cpu_budget's count)."""
    import cpu_budget
    cpu_budget.limit()
    rows = []
    with concurrent.futures.ProcessPoolExecutor(max_workers=max(1, min(len(tags), cpu_budget.workers())),
                                                initializer=cpu_budget.worker_init) as ex:
        for _tag, got in ex.map(scan, [(logs, t, scenario) for t in tags]):
            rows += got
    return rows


def emote_summary(rows: list[dict]) -> dict:
    """{type: {emote: {n, creatures, captures, period_s, period_n, near, followed, lead_s, on_logan: [lo, hi,
    median], dist: [lo, hi]}}} of scan's rows. `period_s`: the median time between two of one creature's (gaps up to
    PERIOD_MAX_S; None with none). `near`: those made within NEAR_R of Logan; `followed`: those of them with a number
    over him within AFTER_S, `lead_s` the median time to the first such number, `on_logan` those first numbers,
    `dist` how far he stood from it at the emote."""
    by = collections.defaultdict(list)
    for r in rows:
        if "error" not in r:
            by[(r["key"], r["text"])].append(r)
    out = collections.defaultdict(dict)
    for (key, text), rs in sorted(by.items()):
        per = collections.defaultdict(list)
        for r in rs:
            per[(r["tag"], r["serial"])].append(r["t"])
        gaps = [b - a for ts in per.values() for a, b in zip(sorted(ts), sorted(ts)[1:]) if b - a <= PERIOD_MAX_S]
        near = [r for r in rs if r["d"] <= NEAR_R]
        hit = [r for r in near if r["after"]]
        first = sorted(r["after"][0][1] for r in hit)
        out[key][text] = {
            "n": len(rs), "creatures": len(per), "captures": len({r["tag"] for r in rs}),
            "period_s": round(statistics.median(gaps), 1) if gaps else None, "period_n": len(gaps),
            "near": len(near), "followed": len(hit),
            "lead_s": round(statistics.median(r["after"][0][0] for r in hit), 2) if hit else None,
            "on_logan": [first[0], first[-1], statistics.median(first)] if first else None,
            "dist": [min(r["d"] for r in hit), max(r["d"] for r in hit)] if hit else None}
    return dict(out)


# ---------------------------------------------------------------------------------------------------------------
# The sources: one record an ability a source knows
# ---------------------------------------------------------------------------------------------------------------

def _record(src: str, name: str, aliases=(), **fields) -> dict:
    """A source's record of an ability: its name, the word sets it is matched by, and what the source says of it
    (who, warning, on_logan, period: text or None; sim: the simulator's kind or None; shape; radius; emote;
    graphic: its ground art's graphics; seen: whether it was observed)."""
    rec = {"src": src, "name": name, "aliases": [a for a in (norm(name), *aliases) if a], "who": None,
           "warning": None, "on_logan": None, "period": None, "sim": None, "shape": None, "radius": None,
           "emote": None, "graphic": None, "hue": None, "seen": False, "exact": False, "detail": None}
    rec.update(fields)
    return rec


def wiki_abilities(row: dict) -> list[dict]:
    """The kb row's wiki specials, one record each: "Name (Cooldown): what it does", a leading "[...]" note read for
    whether it is the tamed creature's ability (then that the wild one has it is a guess)."""
    out = []
    for s in row.get("specials") or []:
        note, depth = "", 0
        if s.startswith("["):
            for i, ch in enumerate(s):
                depth += (ch == "[") - (ch == "]")
                if depth == 0:
                    note, s = s[1:i], s[i + 1:]
                    break
        m = WIKI.match(s)
        name, kind, text = (m.group(1), m.group(2), m.group(3)) if m else (s.strip()[:40], None, s.strip())
        words = norm(name)
        out.append(_record("wiki", name.strip(), who="wiki: " + " ".join(text.split())[:150],
                           period=WIKI_PERIOD.get(kind), shape="stealth" if words & STEALTH_WORDS else
                           "charge" if "charge" in words else None,
                           detail="the tamed creature's ability: a guess for the wild one" if "tamed" in note
                           else None))
    return out


def stat_abilities(row: dict, sim_ranged: bool = False) -> list[dict]:
    """The abilities the kb row's stats imply: spells (a mage AI or `magery`), a ranged attack (`ai` ranged), poison
    (`poison` / `poisoning`), stealth, any other `ai` but melee. `sim_ranged`: the simulator turns the row into
    shots (scenario.creature_spec's `ranged`). They merge with another source's on the same name only."""
    out = []
    ai = row.get("ai")
    name = AI_ABILITY.get(ai) or ("spells" if row.get("magery") else None)
    if name == "spells":
        out.append(_record("kb stats", name, who="one of us in its reach and sight",
                           on_logan=f"wiki: spell damage {span(row.get('spell_damage'))}",
                           detail=f"ai {ai}, magery {span(row.get('magery'))}", shape="ranged",
                           sim="kb spell damage" if sim_ranged else None))
    elif name:
        out.append(_record("kb stats", name, who="one of us in its reach and sight",
                           on_logan=f"wiki: melee damage {span(row.get('melee_damage'))}, from range",
                           detail=f"ai {ai}", shape="ranged", sim="kb melee damage as shots" if sim_ranged else None))
    elif ai not in (None, "melee"):
        out.append(_record("kb stats", f"ai: {ai}", detail=f"ai {ai}"))
    if row.get("poison") or row.get("poisoning"):
        strength = f"wiki: {row.get('poison') or '?'} poison (poisoning {span(row.get('poisoning'))})"
        out.append(_record("kb stats", "poison", who="who it hits", on_logan=strength))
    if row.get("stealth"):
        out.append(_record("kb stats", "stealth", aliases=[norm("vanish"), norm("backstab")], shape="stealth",
                           who="who stands where it comes out of hiding"))
    for r in out:
        r["exact"] = True
    return out


def _ticks(sp: dict) -> bool:
    """Whether a scenario entry's own numbers are ticks (then its `every_s` is the ticks' period, not the ability's,
    unless it has a `tick_s` for that)."""
    return any(k.startswith("tick") for k in sp)


def _on_logan(sp: dict, unnamed: str = "(the victim not told apart)") -> str | None:
    """What a scenario entry says lands on Logan: its `*_player` numbers, else its numbers with no victim named
    (worded `unnamed`), a hold, then the effects in its sub-entries (a bleed's ticks, a root's hold)."""
    parts = []
    for k, v in sp.items():
        if k.endswith("_player") and k.startswith(PLAYER_NUMBERS) and isinstance(v, (int, float, list)) \
                and span(v) != "?":
            label = k[:-len("_player")].replace("damage", "").strip("_")
            parts.append(f"{label} {span(v)}".strip())
    if not parts:
        parts = [f"{k} {span(sp[k])} {unnamed}" for k in ("damage", "tick", "opener") if span(sp.get(k)) != "?"]
    every = sp.get("tick_s") or sp.get("every_s")
    if parts and _ticks(sp) and every is not None:
        parts[-1] += f" every {span(every)} s" + (f" for {span(sp['seconds'])} s" if sp.get("seconds") is not None
                                                  else f", {span(sp['ticks'])} times" if sp.get("ticks") is not None
                                                  else "")
    if sp.get("hold_s"):
        parts.append(f"held {span(sp['hold_s'])} s")
    for k, v in sp.items():
        if isinstance(v, dict) and k not in ("ref", "effect", "summon"):
            sub = _on_logan(v)
            if sub:
                parts.append(f"{k}: {sub}")
    return "; ".join(parts) or None


def special_ability(sp: dict, on_hit=frozenset()) -> dict:
    """The record of one scenario `specials` entry. `on_hit`: the kinds rolled on a hit (sim.world.ON_HIT)."""
    kind = sp.get("kind") or "?"
    ident = sp.get("id") or kind
    emote = next((sp[k] for k in ("text", "cue") if str(sp.get(k) or "").startswith("*")), None) \
        or (KIND_EMOTES.get(kind) if "text" not in sp and "cue" not in sp else None)   # a `text` with no asterisks:
    #                                                                                    the line to the victim
    hit = kind in on_hit
    radius, centre = sp.get("radius"), sp.get("center")
    reach = next((sp[k] for k in ("reach", "range", "range_max", "r") if sp.get(k) is not None), None)
    words = norm(ident) | norm(kind)
    if hit:
        who = "who it hits" + (f" and everyone within {radius} of it" if radius else "")
    elif sp.get("key"):
        who = f"brings in {span(sp.get('count') or sp.get('max'))} {sp['key']}"
    elif kind == "charge" or "targets" in sp and "range" in sp:
        who = f"up to {span(sp.get('targets'))} of us where it lands, from up to {span(reach)} off"
    elif centre == "target":
        who = f"its target up to {span(reach)} off" + (f" and everyone within {radius} of that one" if radius
                                                      else " (that tile alone)")
    elif sp.get("graphic") is not None:
        who = f"who stands by the art it puts down (0x{sp['graphic']:04X})" + (f", radius {radius}" if radius else "")
    elif radius is not None:
        who = f"everyone within {radius} of it" + (f", {sp['targets']} at most" if sp.get("targets") else "") \
            + (f", each {sp['chance']:.0%} of the time" if isinstance(sp.get("chance"), float) else "")
    else:
        who = f"one of us within {span(reach)}" if reach is not None else None
    lead = next((sp[k] for k in ("delay_s", "telegraph_s", "land_s") if sp.get(k)), None)
    lead = f" {span(lead)} s before" if lead is not None else ""
    if emote:
        warning = f"'{emote}'{lead}"
    elif sp.get("action") is not None:
        warning = f"its animation {sp['action']}{lead}"
    elif sp.get("graphic") is not None:
        warning = "the art on the ground" + (f", {span(sp['lifetime_s'])} s" if sp.get("lifetime_s") else "")
    else:
        warning = "none (no emote)" if "text" in sp or hit else None
    every = sp.get("every_s") if not _ticks(sp) or sp.get("tick_s") else None
    every = every if every is not None else sp.get("cooldown_s")
    if hit:
        period = "on its hits" + (f", {sp['chance']:.0%} of them" if isinstance(sp.get("chance"), (int, float)) else "")
    elif kind.startswith("death"):
        period = "at its death"
    else:
        period = f"every {span(every)} s" if every is not None else None
    # a hit on its target from 1 tile with no area round it is a swing of its own (the drowned swashbuckler's
    # '*ripostes*'): the runner's melee rules answer it
    swing = centre == "target" and not radius and isinstance(reach, (int, float)) and reach <= 1
    shape = "charge" if "charge" in words else "stealth" if words & STEALTH_WORDS else "melee" if swing else \
        "target" if centre == "target" else "area" if radius is not None else "hit" if hit else None
    also = [norm(t) for t in [KIND_ALSO.get(kind, ""), *(sp.get("also") or ())]]
    return _record("specials", emote or ident, aliases=[norm(ident), *also], who=who,
                   warning=warning, on_logan=_on_logan(sp), period=period, sim=kind, shape=shape, radius=radius,
                   emote=emote, graphic=[sp[k] for k in ("graphic", "glow") if sp.get(k) is not None] or None,
                   hue=sp.get("hue"), seen=True, detail=None if ident == (emote or ident) else ident)


def scenario_abilities(key: str, sc: dict, caster: bool = False, on_hit=frozenset()) -> list[dict]:
    """The records of what scenario `sc` holds for type `key`: its `specials` (a `rotation`'s moves one each, on the
    rotation's period), its `ranged_observed` entry (named "spells" for a `caster`, else "ranged attack") and its
    `melee_observed` entry."""
    out = []
    sps = (sc.get("specials") or {}).get(key)
    for sp in sps if isinstance(sps, list) else ():
        if not isinstance(sp, dict):
            continue
        moves = [mv for mv in sp.get("moves") or [] if isinstance(mv, dict)]
        if not moves:
            out.append(special_ability(sp, on_hit))
        alt = sp.get("alt")
        if isinstance(alt, dict):
            # its other move, done on `p` of its turns (World: the entry with the alt's keys over it)
            rec = special_ability({**sp, **{k: v for k, v in alt.items() if k != "p"}, "alt": None, "also": None,
                                   "id": f"{sp.get('id') or sp.get('kind')} alt"}, on_hit)
            rec["period"] = f"{alt['p']:.0%} of its {sp.get('id') or sp.get('kind')} turns"
            out.append(rec)
        for mv in moves:
            sub = (mv.get("summon") or {})
            pool = {"key": "/".join(list(sub["pool"])[:3]) + ", ..."} if sub.get("pool") else {}
            out.append(special_ability({"every_s": sp.get("every_s"), **{k: v for k, v in sub.items() if k != "pool"},
                                        **mv, "kind": sp.get("kind"), "id": mv.get("id") or sp.get("kind"), **pool},
                                       on_hit))
    ro = (sc.get("ranged_observed") or {}).get(key)
    if isinstance(ro, dict) and not ro.get("none"):      # `none`: no shot of its own (its numbers a special's)
        who = (f"one of us up to {span(ro['range'])} off" if ro.get("range") else "one of us in its reach and sight") \
            + (f" and everyone within {ro['area_r']} of that one" if ro.get("area_r") else "") \
            + (f"; all of us within {ro['all_r']} at once" if ro.get("all_r") else "") \
            + (f"; at Logan {ro['at_player_p']:.0%} of the time" if ro.get("at_player_p") is not None else "") \
            + ("; walls not taken to block it" if ro.get("sight") is False else "")
        warning = None
        if ro.get("cast_action") is not None:
            warning = f"its animation {ro['cast_action']}" \
                + (f", {span(ro['cast_s'])} s cast" if ro.get("cast_s") else "") \
                + (f", {span(ro['flight_s'])} s flight" if ro.get("flight_s") else "")
        out.append(_record("ranged_observed", "spells" if caster else "ranged attack",
                           aliases=[norm("spells"), norm("ranged attack")], who=who, warning=warning,
                           on_logan=_on_logan(ro, "on the pet it was measured on"),
                           period=f"every {span(ro['every_s'])} s" if ro.get("every_s") is not None else None,
                           sim="ranged_observed", shape="ranged", radius=ro.get("area_r"), seen=True))
    mo = (sc.get("melee_observed") or {}).get(key)
    if isinstance(mo, dict):
        out.append(_record("melee_observed", "melee", who=f"who it swings at, from {mo.get('reach', 1)} tile(s)",
                           on_logan=f"{span(mo['melee'])} on a pet" if mo.get("melee") else "no plain swing seen",
                           period=f"every {span(mo['swing_s'])} s" if mo.get("swing_s") is not None else None,
                           sim="melee_observed", shape="melee", seen=True))
    return out


def emote_abilities(emotes: dict) -> list[dict]:
    """The records of one type's emotes in the captures (emote_summary's dict for it): the count, the period, and the
    numbers over Logan after it, worded as the guess they are."""
    out = []
    for text, e in emotes.items():
        on = None
        if e["near"]:
            on = f"a number over him within {AFTER_S:g} s after {e['followed']} of {e['near']} made within {NEAR_R}"
            if e["followed"]:
                on += f": {span(e['on_logan'])}, he {span(e['dist'])} off (a guess: whose number is not known)"
        out.append(_record("captures", text, emote=text, seen=True, on_logan=on,
                           warning=f"'{text}'" + (f" {e['lead_s']:g} s before that number (a guess)" if e["followed"]
                                                  else ""),
                           period=f"every {e['period_s']:g} s (captures, n={e['period_n']})" if e["period_n"] else None,
                           detail=f"{e['n']} by {e['creatures']} in {e['captures']} capture(s)"))
    return out


def _same(a: dict, b: dict) -> bool:
    """Whether two records name one ability: a word set of one equal to one of the other's, or (neither a kb stat's)
    inside it."""
    loose = not (a["exact"] or b["exact"])
    return any(x == y or loose and (x < y or y < x) for x in a["aliases"] for y in b["aliases"])


def merge(records: list[dict]) -> list[dict]:
    """The creature's abilities from its sources' records, those of one name merged: {name, aka, sources, who,
    warning, on_logan, period, sim: [kinds], shape, radius, emote, graphic, seen}. A field is the first source's that
    says it, in SOURCES' order; the name the emote's where a source has one. Two `specials` entries stay apart."""
    groups = []
    for rec in sorted(records, key=lambda r: SOURCES.index(r["src"])):
        g = None if rec["src"] == "specials" else next((g for g in groups if any(_same(rec, m) for m in g)), None)
        if g is None:
            groups.append([rec])
        else:
            g.append(rec)
    out = []
    for g in groups:
        def first(field):
            return next((r[field] for r in g if r[field] is not None), None)
        emote = first("emote")
        names = list(dict.fromkeys([emote] if emote else []) | dict.fromkeys(r["name"] for r in g))
        names += [r["detail"] for r in g if r["src"] == "specials" and r["detail"] and r["detail"] not in names]
        out.append({"name": names[0], "aka": names[1:],
                    "sources": [r["src"] + (f" ({r['detail']})" if r["detail"] and r["src"] != "specials" else "")
                                for r in g],
                    "who": first("who"), "warning": first("warning"), "on_logan": first("on_logan"),
                    "period": first("period"), "sim": [r["sim"] for r in g if r["sim"]], "shape": first("shape"),
                    "radius": first("radius"), "emote": emote, "graphic": first("graphic"), "hue": first("hue"),
                    "seen": any(r["seen"] for r in g)})
    return out


# ---------------------------------------------------------------------------------------------------------------
# The runner's rules
# ---------------------------------------------------------------------------------------------------------------

def runner_tables(kinds) -> dict:
    """What the runner's own modules hold for `kinds`, read by importing them: `named` {type: {table: its value for
    the type, True for a plain list}} over every public upper-case list, set or dict of aggro, agent_link and tamer
    (a leading underscore is a cache or a table another one is built from); `texts`
    {emote: table} for their "*...*" constants and keys; `graphics` {table: (the art, the hue of the table's `_HUE`
    twin or None)} for their `_GRAPHICS` tables; `ground` {table: {name: what it says of it}} for their `GROUND_*`
    dicts (the ground marks and pops, keyed by a name); `calls` {type: {shy, caster, ranged, melee, stealthy,
    respawn_r, melee_reach, shot_r, shot_holds, shot_sight}}, aggro's helpers (and tamer.shot_r) called for the
    type."""
    import agent_link
    import aggro
    import tamer
    kinds = set(kinds)
    named, texts, graphics, ground, done = collections.defaultdict(dict), {}, {}, {}, set()
    for mod in (aggro, agent_link, tamer):
        for name, v in vars(mod).items():
            if name.startswith("_") or not name.replace("_", "").isupper() or id(v) in done:
                continue
            full = f"{mod.__name__}.{name}"
            if isinstance(v, str):
                if len(v) > 2 and v.startswith("*") and v.endswith("*"):
                    texts.setdefault(v, full)
            elif isinstance(v, (set, frozenset, tuple, list, dict, range)):
                done.add(id(v))
                if name.endswith("_GRAPHICS"):
                    graphics[full] = (v, getattr(mod, name[:-len("GRAPHICS")] + "HUE", None))
                    continue
                if name.startswith("GROUND_") and isinstance(v, dict):   # an entry's last string: what it is
                    ground[full] = {k: next((x for x in reversed(e) if isinstance(x, str)), "")
                                    if isinstance(e, (tuple, list)) else ""
                                    for k, e in v.items() if isinstance(k, str)}
                    continue
                for k in v:
                    if not isinstance(k, str):
                        continue
                    if k.startswith("*") and k.endswith("*"):
                        texts.setdefault(k, full)
                    elif k in kinds:
                        named[k][full] = v[k] if isinstance(v, dict) else True
    calls = {k: {"shy": aggro.shy(k), "caster": aggro.caster(k), "ranged": aggro.ranged(k), "melee": aggro.melee(k),
                 "stealthy": aggro.stealthy(k), "respawn_r": aggro.respawn_r(k), "melee_reach": aggro.melee_reach(k),
                 "shot_r": tamer.shot_r({"kind": k, "caster": aggro.caster(k)}), "shot_holds": aggro.shot_holds(k),
                 "shot_sight": aggro.shot_sight(k)} for k in sorted(kinds)}
    return {"named": dict(named), "texts": texts, "graphics": graphics, "ground": ground, "calls": calls}


def rules_for(kind: str, ab: dict, tables: dict) -> list[str]:
    """The runner's rules that name ability `ab` (a merge row) of type `kind`, from runner_tables' dict: the tables
    holding the type that are about an ability of its shape (RULES; a distance kept only when beyond its radius),
    the emote a rule reads, the table its ground art is in (of the table's hue, where both have one), and what
    aggro's helpers answer for the type; a `GROUND_*` table's entry of the ability's own name where no art says it,
    marked GUESS."""
    out = []
    radius = ab.get("radius")
    c = tables["calls"].get(kind) or {}
    shapes = {ab.get("shape")}
    if shapes & {"melee", "hit"}:               # its swings, and its shots where its swing is a shot
        shapes = {"melee"} | ({"ranged"} if c.get("caster") or c.get("ranged") else set())
    for table, v in (tables["named"].get(kind) or {}).items():
        rule = RULES.get(table, (None, False, ""))
        if rule is None:
            continue
        about, keeps, what = rule
        if about is not None and not shapes & set(about):
            continue
        keep = v[-1] if isinstance(v, (tuple, list)) and v else v
        if keeps and radius is not None and isinstance(keep, (int, float)) and not isinstance(keep, bool) \
                and radius >= keep:
            continue
        val = "" if v is True else f" {tuple(v) if isinstance(v, list) else v}"
        out.append(f"{table}{val}" + (f": {what}" if what else ""))
    if ab.get("emote") in tables["texts"]:
        table = tables["texts"][ab["emote"]]
        out.append(f"{table}: {EMOTE_RULES.get(table, 'the emote is read')}")
    art = [f"{t}: its ground art is kept off" for t, (arts, hue) in tables["graphics"].items()
           if any(g in arts for g in ab.get("graphic") or ()) and (hue is None or ab.get("hue") in (None, hue))]
    names = {norm(n) for n in [ab.get("name") or "", *(ab.get("aka") or ())]}
    out += art or [f"{t} {k!r}{': ' + what if what else ''} {GUESS}"
                   for t, entries in (tables.get("ground") or {}).items()
                   for k, what in entries.items() if norm(k) in names]
    if c.get("shy"):
        out.append("aggro.shy: its wake put on the pets, Logan out of its sight")
    if "ranged" in shapes:
        if c.get("caster") or c.get("ranged"):
            out.append(f"aggro.{'caster' if c.get('caster') else 'ranged'}: taken to shoot us within "
                       f"{c.get('shot_r')} (tamer.shot_r)")
        if c.get("shot_holds"):
            out.append("aggro.shot_holds: no walk into a shot that holds us")
        if c.get("shot_sight") is False:
            out.append("aggro.shot_sight: walls not taken to shield us")
    if "melee" in shapes:
        if (c.get("melee_reach") or 1) > 1:
            out.append(f"aggro.melee_reach {c['melee_reach']}: its swings' reach kept")
        elif c.get("melee"):
            out.append("aggro.melee: one that comes to swing; the pets take it, Logan stands off")
    if "stealth" in shapes and c.get("respawn_r") is not None:
        out.append(f"aggro.respawn_r {c['respawn_r']}: its spawn spot kept out of unless a pet is nearer")
    return out


def gap_of(ab: dict) -> str:
    """The row's gap: `unmodelled` (seen, not in the simulator), `no rule` (in the simulator, no runner rule),
    `unseen` (never observed: the wiki's word alone), or "" (seen, simulated, a rule names it)."""
    if not ab["sim"]:
        return "unmodelled" if ab["seen"] else "unseen"
    if all(r.endswith(GUESS) for r in ab["rules"]):
        return "no rule"
    return "" if ab["seen"] else "unseen"


# ---------------------------------------------------------------------------------------------------------------
# The audit
# ---------------------------------------------------------------------------------------------------------------

def spawn_levels(sc: dict, areas: list) -> dict:
    """{type: [level names]} of the scenario's spawns: the first of `areas` [(name, [x0, y0, x1, y1])] holding a
    spawn's tile, "other" for one in none; a type a special brings in (its `key`, a move's summon pool) stands where
    its bringer does."""
    out = collections.defaultdict(set)
    for s in sc.get("spawns") or []:
        x, y = s["at"][0], s["at"][1]
        out[s["key"]].add(next((n for n, a in areas if a[0] <= x <= a[2] and a[1] <= y <= a[3]), "other"))
    for owner, sps in (sc.get("specials") or {}).items():
        for sp in sps if isinstance(sps, list) else ():
            brought = [sp["key"]] if sp.get("key") else []
            brought += [k for mv in sp.get("moves", []) for k in (mv.get("summon") or {}).get("pool", {})]
            for k in brought:
                out[k] |= out.get(owner, set())
                out.setdefault(k, set())
    return {k: sorted(v) for k, v in out.items()}


def audit(sc: dict, kb: dict, obs: dict, emotes: dict, areas: list, tables: dict | None = None,
          level: str | None = None, sim_ranged=frozenset(), on_hit=frozenset()) -> dict:
    """The audit of scenario `sc` (a raw scenario dict) against its kb creature rows, its observed creature rows and
    the captures' emotes (emote_summary's dict): {rows, counts {gap: n}, creatures, no_kb, no_observed, plain}.
    `areas`: the level areas (spawn_levels); `tables`: runner_tables' dict (None: built here for these types);
    `level`: only the creatures spawned on it; `sim_ranged`: the types the simulator makes shooters of by their kb
    row alone; `on_hit`: sim.world.ON_HIT."""
    levels = spawn_levels(sc, areas)
    named = {k for part in ("specials", "ranged_observed", "melee_observed") for k, v in (sc.get(part) or {}).items()
             if isinstance(v, (list, dict))}
    kinds = sorted(set(levels) | set(kb) | named | set(emotes))
    if level is not None:
        kinds = [k for k in kinds if level in levels.get(k, ())]
    if tables is None:
        tables = runner_tables(kinds)
    rows, plain = [], []
    for kind in kinds:
        row = kb.get(kind) or {}
        dmg = (obs.get(kind) or {}).get("damage_to_us") or {}
        total = round((dmg.get("n") or 0) * (dmg.get("mean") or 0))
        recs = scenario_abilities(kind, sc, row.get("ai") in ("mage", "meleemage"), on_hit) \
            + emote_abilities(emotes.get(kind) or {}) + stat_abilities(row, kind in sim_ranged) + wiki_abilities(row)
        abilities = merge(recs)
        if not abilities:
            plain.append(kind)
        for ab in abilities:
            ab.update(creature=kind, levels=levels.get(kind, []), damage_to_us=total,
                      rules=rules_for(kind, ab, tables))
            ab["gap"] = gap_of(ab)
            rows.append(ab)
    rows.sort(key=lambda r: (GAPS.index(r["gap"]), -r["damage_to_us"], r["creature"], r["name"]))
    spawned = sorted(k for k in levels if level is None or level in levels[k])
    return {"rows": rows, "counts": {g or "none": sum(1 for r in rows if r["gap"] == g) for g in GAPS},
            "creatures": len(kinds), "no_kb": [k for k in spawned if k not in kb],
            "no_observed": [k for k in spawned if k not in obs], "plain": plain}


def render(a: dict, scenario: str, level: str | None, notes: list[str]) -> str:
    """The audit as Markdown: the table, the count by gap, and the lists under it."""
    def cell(s):
        return (s or "?").replace("|", "/")
    out = [f"# {scenario}{' level ' + level if level else ''}: what its creatures do to us", ""]
    out += notes + [""] if notes else []
    out += ["| creature | levels | ability | sources | who is hit | warning | on Logan | period | simulator | runner "
            "| gap |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in a["rows"]:
        name = r["name"] + (f" ({', '.join(r['aka'])})" if r["aka"] else "")
        out.append(f"| {r['creature']} | {', '.join(r['levels']) or '-'} | {cell(name)} "
                   f"| {cell('; '.join(r['sources']))} "
                   f"| {cell(r['who'])} | {cell(r['warning'])} | {cell(r['on_logan'])} | {cell(r['period'])} "
                   f"| {'yes: ' + ', '.join(r['sim']) if r['sim'] else 'no'} | {cell('; '.join(r['rules']) or 'none')} "
                   f"| {r['gap']} |")
    c = a["counts"]
    out += ["", f"{len(a['rows'])} abilities of {a['creatures']} creatures: {c['unmodelled']} unmodelled, "
                f"{c['no rule']} no rule, {c['unseen']} unseen, {c['none']} with no gap.",
            "Spawned, no kb row: " + (", ".join(a["no_kb"]) or "none") + ".",
            "Spawned, no observed data: " + (", ".join(a["no_observed"]) or "none") + ".",
            f"No ability row (only its swing known): {len(a['plain'])}" + (": " + ", ".join(a["plain"]) if a["plain"]
                                                                          else "") + "."]
    return "\n".join(out)


def load(scenario: str) -> tuple[dict, dict, dict, list, set]:
    """(the scenario's dict with what it inherits, its kb creature rows, its observed creature rows, its level areas,
    the types the simulator makes shooters of by their kb row alone) from harness/data/sim."""
    import dungeon_day
    from sim import scenario as scn
    sc = scn._read(scenario, DATA)
    files = sc.get("evidence") or {}
    kb, obs = {}, {}
    for part, into in (("kb", kb), ("observed", obs)):
        path = os.path.join(DATA, files.get(part) or f"{scenario}_{part}.json")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                into.update(json.load(f).get("creatures") or {})
    areas = next((p["levels"] for p in dungeon_day.places() if p["scenario"] == sc.get("name")), [])
    bare = {**sc, "ranged_observed": {}}
    shooters = {k for k, row in kb.items() if scn.creature_spec(k, row, obs.get(k), bare)["ranged"] is not None}
    return sc, kb, obs, areas, shooters


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--scenario", required=True, help="a scenario of harness/data/sim (ossuary, inferno, petram, ...)")
    ap.add_argument("--level", help="only the creatures spawned on this level (a runner level's name, or 'other')")
    ap.add_argument("--logs", default=os.path.join(REPO, "logs"), help="the captures' directory (default: the repo's)")
    ap.add_argument("--json", help="write the rows and the lists here")
    ap.add_argument("--no-captures", action="store_true", help="skip the captures' replay: no emote evidence")
    a = ap.parse_args(argv)
    if not os.path.exists(os.path.join(DATA, f"{a.scenario}.json")):
        ap.error(f"no scenario {a.scenario!r} under {DATA}")
    from sim import world
    sc, kb, obs, areas, shooters = load(a.scenario)
    names = [n for n, _ in areas] + ["other"]
    if a.level is not None and a.level not in names:
        ap.error(f"scenario {a.scenario} has no level {a.level!r} (levels: {', '.join(names)})")
    tags = [] if a.no_captures else list((sc.get("calibration") or {}).get("tags") or [])
    rows = scan_all(a.logs, a.scenario, tags) if tags else []
    bad = [r for r in rows if "error" in r]
    notes = [f"Emotes from {len(tags) - len(bad)} capture(s) of the scenario's calibration tags"
             + (f"; not read: {', '.join(r['tag'] for r in bad)}" if bad else "") + "."] if tags else \
        ["No captures read: no emote evidence in this table."]
    result = audit(sc, kb, obs, emote_summary(rows), areas, level=a.level, sim_ranged=shooters, on_hit=world.ON_HIT)
    print(render(result, a.scenario, a.level, notes))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"scenario": a.scenario, "level": a.level, "captures": [t for t in tags
                                                                              if t not in {r["tag"] for r in bad}],
                       "not_read": bad, **result}, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
