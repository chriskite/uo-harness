"""The ability audit's reading of its sources (harness/sim/ability_audit.py): how a creature's wiki specials, kb stats,
scenario entries and capture emotes become one row an ability, which runner rule is kept for which ability, and the gap
each row gets. Synthetic scenario / kb / emote inputs and a synthetic copy of the runner's tables; the capture replay
and the read of the runner's modules are exercised on the live data (the module's own run)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from sim import ability_audit as aa  # noqa: E402

FAILURES = []


def check(name, cond, extra=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {'' if cond else extra}")
    if not cond:
        FAILURES.append(name)


TAMED = "[tamed-version follower ability, knowledge #1; that the wild creature uses it is [INFERENCE]] "
KB = {
    "bone lord": {"ai": "meleemage", "magery": 100, "spell_damage": [20, 30], "poison": "Deadly", "poisoning": 50,
                  "specials": [TAMED + "Fiery Charge (Cooldown): Teleports to a location up to 12 tiles away.",
                               TAMED + "Frenzy (Passive): Has a 15% chance on melee attack to speed up.",
                               TAMED + "Poison Dig (Cooldown): Teleports and applies greater poison."]},
    "wide lord": {"ai": "melee", "specials": []},
    "grave mage": {"ai": "mage", "magery": 100, "spell_damage": [20, 30], "specials": []},
    "bone rat": {"ai": "melee", "specials": []},
}
SC = {
    "spawns": [{"key": "bone lord", "at": [15, 15, 0]}, {"key": "bone lord", "at": [115, 15, 0]},
               {"key": "wide lord", "at": [15, 20, 0]}, {"key": "grave mage", "at": [500, 500, 0]},
               {"key": "bone rat", "at": [16, 16, 0]}, {"key": "nameless", "at": [17, 17, 0]}],
    "specials": {
        "note": "a note, not a list",
        "bone lord": [
            {"kind": "charge", "cooldown_s": 8.0, "range": 12, "targets": 3, "delay_s": [0.5, 0.6], "damage": [30, 35]},
            {"kind": "burst", "id": "rain", "text": "*begins rain of death*", "every_s": 8.4, "delay_s": 2.25,
             "radius": 4, "damage_player": [35, 38, 37],
             "bleed": {"tick_player": [12, 12], "every_s": 3.0, "seconds": 15.0, "text": "You bleed!"}},
            {"kind": "burst", "id": "strike", "text": "*ritual strike*", "every_s": 7.8, "delay_s": 0.75,
             "center": "target", "reach": 2, "radius": 0, "damage_player": [29, 53, 48]},
            {"kind": "brood", "key": "bone rat", "max": 3, "every_s": [2.0, 7.0], "cue": "", "text": ""}],
        "wide lord": [{"kind": "burst", "id": "quake", "text": "*stomps*", "every_s": 9.0, "delay_s": 1.0, "radius": 6,
                       "damage_player": [40, 50]}]},
    "ranged_observed": {"bone lord": {"range": 14, "every_s": 3.4, "damage_player": [20, 30, 25], "cast_action": 4}},
    "melee_observed": {"bone rat": {"melee": [3, 7, 4], "swing_s": 3.0}},
}
AREAS = [("2", [100, 0, 200, 100]), ("3", [0, 0, 99, 100])]


def emote(n=5, followed=0, near=0):
    return {"n": n, "creatures": 2, "captures": 1, "period_s": 8.1, "period_n": 3, "near": near, "followed": followed,
            "lead_s": 1.5 if followed else None, "on_logan": [24, 30, 26] if followed else None,
            "dist": [2, 9] if followed else None}


EMOTES = {"bone lord": {"*charges*": emote(), "*begins rain of death*": emote(7, 3, 6), "*howls*": emote(4, 2, 4)}}
CALLS = {"shy": False, "caster": False, "ranged": False, "melee": True, "stealthy": False, "respawn_r": None,
         "melee_reach": 1, "shot_r": 12, "shot_holds": False, "shot_sight": True}
TABLES = {"named": {"bone lord": {"tamer.AREA_R": 5}, "wide lord": {"tamer.AREA_R": 5},
                    "grave mage": {"aggro.SHY_EXTRA": True}},
          "texts": {"*charges*": "tamer.TEXT_CHARGES"},
          "graphics": {"tamer.FIRE_GRAPHICS": (frozenset([0x6D70]), None),
                       "tamer.POOL_GRAPHICS": (range(0x1220, 0x1230), 77)},
          "ground": {"tamer.GROUND_MARKS": {"strike": "a ritual strike"}},
          "calls": {"bone lord": CALLS, "wide lord": CALLS, "bone rat": CALLS,
                    "grave mage": {**CALLS, "shy": True, "caster": True, "melee": False}}}
OBS = {"bone lord": {"damage_to_us": {"n": 4, "mean": 30.0}}, "wide lord": {"damage_to_us": {"n": 10, "mean": 40.0}},
       "bone rat": {"damage_to_us": {"n": 0}}, "grave mage": {}}


def run(level=None, sim_ranged=("bone lord", "grave mage"), tables=TABLES):
    return aa.audit(SC, KB, OBS, EMOTES, AREAS, tables=tables, level=level, sim_ranged=set(sim_ranged))


def row(a, creature, name):
    return next((r for r in a["rows"] if r["creature"] == creature and r["name"] == name), None)


def test_merge():
    print("== a creature's sources become one row an ability: the emote, the scenario entry and the wiki special of "
          "one name are one row; a kb stat merges on its own name only")
    a = run()
    lord = [r["name"] for r in a["rows"] if r["creature"] == "bone lord"]
    check("the bone lord has nine abilities, none twice", sorted(lord) == sorted(
        ["*charges*", "*begins rain of death*", "*ritual strike*", "brood", "spells", "*howls*", "Frenzy", "poison",
         "Poison Dig"]), str(lord))
    c = row(a, "bone lord", "*charges*")
    check("'*charges*', the scenario's charge and the wiki's Fiery Charge are one row, in the simulator as a charge",
          c is not None and [s.split(" (")[0] for s in c["sources"]] == ["specials", "captures", "wiki"]
          and c["sim"] == ["charge"] and "Fiery Charge" in c["aka"], str(c))
    check("...its fields the scenario's where it says them (who, the lead, the period), the capture's count beside",
          c["who"] == "up to 3 of us where it lands, from up to 12 off"
          and c["warning"] == "'*charges*' 0.5-0.6 s before"
          and c["period"] == "every 8 s" and "5 by 2 in 1 capture(s)" in c["sources"][1], str(c))
    r = row(a, "bone lord", "*begins rain of death*")
    check("the rain: the emote's text joins the capture's emote to the scenario entry; radius, delay, numbers, bleed",
          r is not None and r["sim"] == ["burst"] and r["who"] == "everyone within 4 of it"
          and r["warning"] == "'*begins rain of death*' 2.25 s before"
          and r["on_logan"] == "35-38 (median 37); bleed: tick 12 every 3 s for 15 s" and "rain" in r["aka"], str(r))
    s = row(a, "bone lord", "spells")
    check("the kb's magery and the scenario's ranged_observed are one 'spells' row with the measured numbers",
          s is not None and [x.split(" (")[0] for x in s["sources"]] == ["ranged_observed", "kb stats"]
          and s["sim"] == ["ranged_observed", "kb spell damage"] and s["on_logan"] == "20-30 (median 25)"
          and s["who"].startswith("one of us up to 14 off") and s["period"] == "every 3.4 s", str(s))
    p, d = row(a, "bone lord", "poison"), row(a, "bone lord", "Poison Dig")
    check("the kb's poison stat is its own row, not the wiki's 'Poison Dig'",
          p is not None and d is not None and p["sources"] == ["kb stats"] and d["sources"][0].startswith("wiki"),
          str(p))
    h = row(a, "bone lord", "*howls*")
    check("an emote no source knows is a row of its own, its numbers over Logan worded as a guess",
          h is not None and h["sources"] == ["captures (4 by 2 in 1 capture(s))"] and not h["sim"]
          and "after 2 of 4" in h["on_logan"] and "guess" in h["on_logan"] and h["who"] is None, str(h))
    b = row(a, "bone lord", "brood")
    check("a special with an empty `text` has no emote (no '*digs*' made up for it); it brings its type in",
          b is not None and b["emote"] is None and b["who"] == "brings in 3 bone rat"
          and b["warning"] == "none (no emote)", str(b))
    two = aa.merge(aa.scenario_abilities("x", {"specials": {"x": [{"kind": "burst", "radius": 2},
                                                                   {"kind": "burst", "radius": 9}]}}))
    check("two scenario entries of one kind stay two rows", [t["radius"] for t in two] == [2, 9], str(two))


def test_gaps():
    print("== each gap: unmodelled (seen, not simulated), no rule (simulated, no runner rule about that ability), "
          "unseen (the wiki's word alone), blank")
    a = run()
    gaps = {(r["creature"], r["name"]): r["gap"] for r in a["rows"]}
    check("an emote in the captures the scenario doesn't have: unmodelled",
          gaps[("bone lord", "*howls*")] == "unmodelled")
    check("a wiki special nothing measured, and a kb stat the simulator doesn't play: unseen",
          gaps[("bone lord", "Frenzy")] == "unseen" and gaps[("bone lord", "poison")] == "unseen", str(gaps))
    r = row(a, "bone lord", "*begins rain of death*")
    check("the rain (radius 4) is covered by the area rule's keep of 5",
          r["gap"] == "" and len(r["rules"]) == 1 and r["rules"][0].startswith("tamer.AREA_R 5"), str(r["rules"]))
    w = row(a, "wide lord", "*stomps*")
    check("a keep of 5 doesn't cover a radius of 6: no rule", w["gap"] == "no rule" and w["rules"] == [],
          str(w["rules"]))
    check("the area rule is about the area hit, not the same creature's strike on its target: no rule",
          gaps[("bone lord", "*ritual strike*")] == "no rule" and gaps[("bone lord", "brood")] == "no rule", str(gaps))
    k = row(a, "bone lord", "*ritual strike*")
    check("...a ground-mark entry of the strike's own name is shown as the guess it is, and doesn't clear the gap",
          len(k["rules"]) == 1 and k["rules"][0].startswith("tamer.GROUND_MARKS 'strike': a ritual strike")
          and k["rules"][0].endswith(aa.GUESS), str(k["rules"]))
    sw = aa.special_ability({"kind": "burst", "id": "riposte", "text": "*ripostes*", "center": "target", "reach": 1,
                             "radius": 0, "damage_player": [20, 33, 28]})
    check("a hit on its target from 1 tile with no area (the swashbuckler's riposte) is a swing: the melee rules' shape",
          sw["shape"] == "melee" and aa.special_ability({"kind": "burst", "center": "target", "reach": 1,
                                                         "radius": 1})["shape"] == "target", str(sw))
    c = row(a, "bone lord", "*charges*")
    check("the charge is covered by the emote the runner reads: off every pet within its jump",
          c["gap"] == "" and c["rules"] == [f"tamer.TEXT_CHARGES: {aa.EMOTE_RULES['tamer.TEXT_CHARGES']}"],
          str(c["rules"]))
    s = row(a, "bone lord", "spells")
    check("the measured spells of a type no caster rule names (an area rule is not one): no rule",
          s["gap"] == "no rule", str(s["rules"]))
    g = row(a, "grave mage", "spells")
    check("a mage the simulator plays by the wiki's spell damage, a shy caster to the runner: unseen; the shy and the "
          "caster rule named, the list behind aggro.shy not a third",
          g["gap"] == "unseen" and g["sim"] == ["kb spell damage"] and len(g["rules"]) == 2
          and g["on_logan"] == "wiki: spell damage 20-30", str(g))
    g2 = row(run(sim_ranged=()), "grave mage", "spells")
    check("...and unseen too where the simulator doesn't turn the row into shots",
          g2["gap"] == "unseen" and not g2["sim"])
    m = row(a, "bone rat", "melee")
    check("a measured swing: in the simulator, the runner's melee answer its rule",
          m["gap"] == "" and m["sim"] == ["melee_observed"] and m["on_logan"] == "3-7 (median 4) on a pet", str(m))
    order = [r["gap"] for r in a["rows"]]
    check("rows sorted unmodelled, no rule, unseen, blank",
          order == sorted(order, key=aa.GAPS.index) and order[0] == "unmodelled" and order[-1] == "", str(order))
    norule = [r["creature"] for r in a["rows"] if r["gap"] == "no rule"]
    check("...and within a gap by the creature's damage to us (the wide lord's 400 before the bone lord's 120)",
          norule[0] == "wide lord" and set(norule[1:]) == {"bone lord"}, str(norule))
    check("the counts by gap add up to the rows",
          a["counts"] == {"unmodelled": 1, "no rule": 4, "unseen": 4, "none": 3} and len(a["rows"]) == 12,
          str(a["counts"]))
    fire = {"name": "fire", "shape": None, "radius": None, "emote": None, "graphic": [0x6D70]}
    check("a special's ground art in a _GRAPHICS table is a rule; art in none is not",
          aa.rules_for("x", fire, TABLES) == ["tamer.FIRE_GRAPHICS: its ground art is kept off"]
          and aa.rules_for("x", {**fire, "graphic": [0x1234]}, TABLES) == [])
    pool = {**fire, "graphic": [0x122A], "hue": 77}
    check("...and where the table has a hue, only art of that hue (the same blood art in another hue is another's)",
          aa.rules_for("x", pool, TABLES) == ["tamer.POOL_GRAPHICS: its ground art is kept off"]
          and aa.rules_for("x", {**pool, "hue": 78}, TABLES) == [])
    new = {**TABLES, "named": {"x": {"tamer.SOME_NEW_TABLE": True}}}
    check("a runner table the audit has no words for is still shown, for any ability of the type",
          aa.rules_for("x", {**fire, "graphic": None}, new) == ["tamer.SOME_NEW_TABLE"])


def test_levels():
    print("== levels from the spawns' tiles; --level keeps a level's creatures; the lists under the table")
    lv = aa.spawn_levels(SC, AREAS)
    check("a type's levels are the areas its spawns stand in, 'other' outside every area",
          lv["bone lord"] == ["2", "3"] and lv["wide lord"] == ["3"] and lv["grave mage"] == ["other"], str(lv))
    two = aa.spawn_levels({"spawns": [{"key": "a", "at": [150, 5, 0]}],
                           "specials": {"a": [{"kind": "brood", "key": "b"}]}}, AREAS)
    check("a type only a special brings in stands where its bringer does", two == {"a": ["2"], "b": ["2"]}, str(two))
    a = run(level="2")
    check("--level 2 keeps the bone lord (the one type with a spawn there) and the bone rat its brood brings in",
          {r["creature"] for r in a["rows"]} == {"bone lord", "bone rat"} and a["creatures"] == 2, str(a["creatures"]))
    a = run()
    check("a spawned type with no kb row and no observed data is listed, and has no ability row",
          a["no_kb"] == ["nameless"] and a["no_observed"] == ["nameless"] and a["plain"] == ["nameless"],
          str(a["plain"]))


def test_emotes():
    print("== the captures' emotes: the period within one creature, the numbers over Logan after a near one")
    def e(t, serial=1, d=5, after=(), tag="A", text="*howls*"):
        return {"tag": tag, "t": float(t), "key": "bone lord", "serial": serial, "text": text, "d": d,
                "after": [list(x) for x in after]}
    rows = [e(0, after=[(1.4, 24)]), e(8, after=[(1.6, 30), (3.0, 9)]), e(16.2), e(200),
            e(4, serial=2, d=20, after=[(0.5, 99)]), e(5, serial=1, tag="B", after=[(1.5, 26)]),
            e(1, text="*hisses*"), {"tag": "C", "error": "no such capture"}]
    s = aa.emote_summary(rows)["bone lord"]
    h = s["*howls*"]
    check("the period is the median gap of one creature in one capture (8, 8.2), not across creatures, captures or a "
          "pause over a minute", (h["period_s"], h["period_n"]) == (8.1, 2), str(h))
    check("counts: 6 emotes by 3 creatures in 2 captures", (h["n"], h["creatures"], h["captures"]) == (6, 3, 2), str(h))
    check("a number after an emote made 20 tiles from Logan isn't counted with it: 3 of 5 near ones followed, by their "
          "first number", (h["near"], h["followed"], h["on_logan"], h["lead_s"], h["dist"]) == (5, 3, [24, 30, 26], 1.5,
                                                                                         [5, 5]), str(h))
    check("another emote of the type is its own entry, with no period from one sighting",
          s["*hisses*"]["n"] == 1 and s["*hisses*"]["period_s"] is None and s["*hisses*"]["on_logan"] is None)


def test_entries():
    print("== a scenario entry's wording: an on-hit effect, a victim's line that is no emote, the engine's own emote")
    on_hit = frozenset(("bleed", "ensnare"))
    b = aa.special_ability({"kind": "bleed", "chance": 0.15, "tick": [8, 10], "every_s": 3.0, "seconds": 15.0}, on_hit)
    check("a bleed rolled on its hits: `every_s` is the ticks', not the ability's period",
          b["period"] == "on its hits, 15% of them" and b["on_logan"].startswith("tick 8-10")
          and "every 3 s for 15 s" in b["on_logan"] and b["who"] == "who it hits", str(b))
    bleed = aa.merge([b])[0]
    check("...and it is covered as the swings it rides are: by the melee answer for a melee type, by the caster's for "
          "one that casts, by nothing for a type neither names",
          aa.rules_for("bone rat", bleed, TABLES)[0].startswith("aggro.melee")
          and [r.split(":")[0] for r in aa.rules_for("grave mage", bleed, TABLES)] == ["aggro.shy", "aggro.caster"]
          and aa.rules_for("nameless", bleed, TABLES) == [], str(aa.rules_for("grave mage", bleed, TABLES)))
    check("a `per_player` or `chance_player` key is no number on Logan",
          aa.special_ability({"kind": "size", "per_player": 40000, "chance_player": 0.5})["on_logan"] is None)
    n = aa.special_ability({"kind": "ensnare", "chance": 0.28, "hold_s": 2.05, "text": "You have been ensnared!",
                            "tick_player": [21, 25, 24], "every_s": 5.0, "ticks": 4}, on_hit)
    check("the line to the victim is not an emote; the hold and the ticks are told",
          n["emote"] is None and n["name"] == "ensnare" and "held 2.05 s" in n["on_logan"]
          and "tick 21-25 (median 24) every 5 s, 4 times" in n["on_logan"], str(n))
    c = aa.special_ability({"kind": "blink", "range": 12, "cooldown_s": [7.8, 8.6]})
    check("an entry with no text takes the emote the engine shows for its kind",
          c["emote"] == "*phases*" and c["period"] == "every 7.8-8.6 s", str(c))
    check("names compare by their words: plural and filler words dropped, one inside another",
          aa.norm("*charges*") == aa.norm("charge") and aa.norm("*prepares execution*") == aa.norm("execution")
          and aa.norm("*frenzies*") == aa.norm("Frenzy")
          and aa.norm("large_swing") < aa.norm("*takes large swing*") | {"x"}
          and not (aa.norm("Air Breath") <= aa.norm("Air Shield")))
    w = aa.wiki_abilities({"specials": [TAMED + "Vanish (Cooldown): Creature immediately enters stealth.",
                                        "Bone Storm: hits everyone near."]})
    check("a wiki special's name, its kind's period, and whether it is the tamed creature's (a guess for the wild one)",
          [(x["name"], x["period"], bool(x["detail"])) for x in w] == [("Vanish", "on a cooldown (wiki)", True),
                                                                      ("Bone Storm", None, False)]
          and w[0]["shape"] == "stealth", str(w))
    st = aa.stat_abilities({"ai": "melee", "stealth": True})
    check("the kb's stealth flag and the wiki's Vanish are one ability",
          len(aa.merge(st + w[:1])) == 1, str(aa.merge(st + w[:1])))


def main():
    test_merge()
    test_gaps()
    test_levels()
    test_emotes()
    test_entries()
    print(f"\n{len(FAILURES)} failure(s)" + (": " + "; ".join(FAILURES) if FAILURES else ""))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
