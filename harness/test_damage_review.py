"""The damage review's reading of incidents (harness/damage_review.py classify / summarize): which signature a number
gets, which numbers are a mechanic's ticks, and the flags a fix starts from. Synthetic incidents; the capture side is
exercised on live captures (docs/NOTES.md "The Ossuary: standing in area mechanics")."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import damage_review as dr  # noqa: E402

FAILURES = []


def check(name, cond, extra=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {'' if cond else extra}")
    if not cond:
        FAILURES.append(name)


def inc(t, n, still=5.0, cues=(), lines=(), ground=None, fx=(), melee=(), shots=(), casts=(), hostiles=(), ill=(),
        sc="oss"):
    return {"t": float(t), "n": n, "at": [10, 10], "hits": 50, "scenario": sc, "level": "3", "still_s": still,
            "hostiles": [list(h) for h in hostiles], "cues": [dict(c) for c in cues], "lines": list(lines),
            "ground": ground, "fx": [list(f) for f in fx], "melee": list(melee), "shots": list(shots),
            "casts": list(casts), "ill": [dict(s) for s in ill], "timeline": []}


def ill(lead, line, cue=None):
    return {"lead": lead, "line": line, "cue": cue}


def cue(lead, kind, text, dist):
    return {"lead": lead, "kind": kind, "text": text, "dist": dist}


RAIN = "*begins rain of death*"
KNOWN = {"texts": {RAIN: {"owner": "deathbringer", "kind": "burst", "delay_s": 2.25, "radius": 4, "center": None},
                   "*plumbs*": {"owner": "seer", "kind": "burst", "delay_s": 1.03, "radius": 12, "center": None}},
         "owners": {"deathbringer", "seer"}}


def known(_scenario):
    return KNOWN


def row(summary, sig):
    return next((r for r in summary["rows"] if r["sig"] == sig), None)


def test_cue_and_ticks():
    print("== a known emote's hit by its delay; the bleed after it is its ticks, an emote of the next cast beside one "
          "of them is no cue ==")
    # live 2026-12-15 11:41:35 (hunt-20261215-113523-b1c8): 38 on Logan 2.26 s after '*begins rain of death*' with the
    # line 'A rain of deadly strikes hit you, causing you to bleed!', 5 off a deathbringer whose radius the scenario
    # had as 4; then 12 every 3 s, the next cast's emote 3.05 s before the third tick
    bleed = "A rain of deadly strikes hit you, causing you to bleed!"
    incs = [inc(100.0, 38, still=2.9, cues=[cue(2.26, "deathbringer", RAIN, 5)], lines=[bleed]),
            inc(103.0, 12, still=0.3),
            inc(106.1, 10, still=0.2, cues=[cue(0.05, "deathbringer", RAIN, 6)]),
            inc(109.1, 12, still=4.0, cues=[cue(3.05, "deathbringer", RAIN, 8)]),
            inc(112.0, 12, still=1.0)]
    dr.classify(incs, known)
    s = dr.summarize(incs, {("oss", "3"): 360})
    r = row(s, f"deathbringer: {RAIN}")
    check("one signature: 1 hit and 4 ticks, 84 damage, 840 an hour, the cue 2.26 s before",
          r is not None and (r["hits"], r["ticks"], r["damage"], r["per_hour"], r["lead_s"]) == (1, 4, 84, 840, 2.26),
          str(s["rows"]))
    check("flagged telegraphed, stood (on the tile since before the cue), and hit beyond the scenario's radius 4",
          r is not None and r["flags"] == ["telegraphed", "stood 1/1", "beyond radius 4"], str(r and r["flags"]))
    check("all of it counts as telegraphed damage, none unknown",
          (s["telegraphed"], s["unknown"], s["telegraphed_per_hour"]) == (84, 0, 840), str(s))


def test_new_and_ground():
    print("== an emote the scenario doesn't have is a new mechanic; art put down round him before a number is a ground "
          "one; a monster's state emote and Logan's own lines are neither ==")
    # live 2026-12-15: the firebrand's '*ignites*' 1.2 s before 'An explosion knocks you off your feet!' (11:40:46);
    # the embalmer's blood art of hue 2417 4.19 s before 33 on Logan, who stood on it (11:38:38)
    art = {"n": 4, "lead": 4.19, "art": [0x122C, 2417], "own_tile": True}
    incs = [inc(10.0, 28, still=3.5, cues=[cue(1.84, "embalmer", "*prepares mixture*", 9),
                                           cue(1.2, "firebrand", "*ignites*", 6)],
                lines=["An explosion knocks you off your feet!"]),
            inc(50.0, 33, still=7.5, ground=art, fx=[(0x3709, 0)], hostiles=[(5, "embalmer", True)]),
            inc(90.0, 20, still=0.1, ground={"n": 1, "lead": 0.0, "art": [0x122D, 2052], "own_tile": False},
                hostiles=[(3, "seer", True)]),
            inc(130.0, 9, melee=[{"lead": 0.4, "kind": "skeleton"}], hostiles=[(1, "skeleton", True)]),
            inc(170.0, 31, shots=[{"lead": 0.5, "kind": "seer"}], hostiles=[(9, "seer", True)]),
            inc(210.0, 14, casts=[{"lead": 1.1, "kind": "pyromancer"}], hostiles=[(8, "pyromancer", True)]),
            inc(250.0, 7)]
    dr.classify(incs, known)
    s = dr.summarize(incs, {("oss", "3"): 3600})
    fire, blood = row(s, "firebrand: *ignites*"), row(s, "ground art 0x122C hue 2417")
    check("the explosion goes to the latest emote before it (1.2 s), flagged new and telegraphed",
          fire is not None and fire["lead_s"] == 1.2 and "new" in fire["flags"] and "telegraphed" in fire["flags"]
          and fire["dist"] == [6, 6], str(s["rows"]))
    check("the blood art: a ground mechanic of the embalmer 5 off, 4.19 s of warning, stood, new",
          blood is not None and blood["cls"] == "ground" and blood["owners"] == ["embalmer"]
          and blood["flags"] == ["telegraphed", "stood 1/1", "new"], str(blood))
    check("one tile of art at the instant is no ground mechanic: unknown; melee, shot and cast by the monster",
          [i["cls"] for i in incs[2:]] == ["unknown", "melee", "shot", "shot", "unknown"]
          and incs[5]["sig"] == "pyromancer: cast (by its animation)", str([(i["cls"], i["sig"]) for i in incs[2:]]))
    check("telegraphed 61 of 142, unknown 27", (s["telegraphed"], s["unknown"], s["damage"]) == (61, 27, 142), str(s))
    check("a state emote and a line about Logan's own act are filtered at the capture",
          "*looks calmed*" in dr.STATE_EMOTES and "You fail to discord your opponent.".startswith(dr.OWN_LINES)
          and not "An explosion knocks you off your feet!".startswith(dr.OWN_LINES))


def test_unowned_ticks_and_delay():
    print("== numbers a steady period apart with no hit before them are one mechanic (the blight's ticks); a known "
          "emote too long before a number is not its cue ==")
    # live 2026-12-15 11:39:41-57: 17, 20, 20, 20 on Logan 5 s apart, each with effect 0x376A hue 2051 on his tile
    fx = [(0x376A, 2051)]
    incs = [inc(0.0, 17, fx=fx, hostiles=[(3, "blightwalker", True)]), inc(5.03, 20, fx=fx),
            inc(10.02, 20, fx=fx, ground={"n": 3, "lead": 5.0, "art": [0x122B, 2052], "own_tile": False}),
            inc(15.06, 20, fx=fx),
            inc(60.0, 25, cues=[cue(4.0, "seer", "*plumbs*", 10)]),
            inc(61.0, 9), inc(64.5, 30)]
    dr.classify(incs, known)
    s = dr.summarize(incs, {("oss", "3"): 3600})
    blight = row(s, "effect 0x376A hue 2051 on his tile")
    check("the four are one signature: 1 hit, 3 ticks, 77, the blightwalker's",
          blight is not None and (blight["hits"], blight["ticks"], blight["damage"]) == (1, 3, 77)
          and blight["owners"] == ["blightwalker"], str(s["rows"]))
    check("'*plumbs*' (delay 1.03 s) 4 s before a number is not its cue: unknown; two unlike numbers are no ticks",
          [i["cls"] for i in incs[4:]] == ["unknown", "unknown", "unknown"], str([(i["cls"], i["sig"]) for i in incs[4:]]))


def test_disease_ticks():
    print("== a disease's ticks are the emote's or the hit's that gave it, not the effect each tick shows ==")
    # live hunt-20261215-171318-3fd4: 17:22:39.81 an anubite '*exhales*', 17:22:40.93 'You have been struck by an
    # ancient blight!' with '*looks violently ill*' over Logan, then 24 every 5 s from 17:22:46.02, each with effect
    # 0x376A hue 2051 on his tile; 17:27:43.18 12 from a mummy's swing, 17:27:43.65 'Your body begins to decay under a
    # horrific curse!' and '*looks violently ill*', then 7-8 every 5 s from 17:27:48.74
    fx = [(0x376A, 2051)]
    blight = "You have been struck by an ancient blight!"
    exhale = cue(1.12, "anubite", "*exhales*", 2)
    incs = [inc(0.0, 24, fx=fx, still=8.4, hostiles=[(2, "anubite", True)], ill=[ill(5.1, blight, exhale)],
                cues=[cue(6.22, "anubite", "*exhales*", 2)]),
            inc(5.01, 24, fx=fx, cues=[cue(3.43, "anubite", "*exhales*", 2)]), inc(10.04, 24, fx=fx),
            inc(15.01, 24, fx=fx),
            inc(294.44, 12, melee=[{"lead": 0.01, "kind": "mummy"}], hostiles=[(0, "mummy", True)]),
            inc(300.0, 7, fx=fx, hostiles=[(3, "mummy", True)],
                ill=[ill(5.09, "Your body begins to decay under a horrific curse!")]),
            inc(305.01, 8, fx=fx), inc(310.03, 8, fx=fx), inc(314.92, 8, fx=fx),
            inc(600.0, 20, fx=fx, hostiles=[(3, "blightwalker", True)], ill=[ill(5.0, "You have been blighted!")]),
            inc(605.0, 20, fx=fx), inc(610.0, 20, fx=fx)]
    dr.classify(incs, known)
    s = dr.summarize(incs, {("oss", "3"): 3600})
    anubite, mummy = row(s, "anubite: *exhales*"), row(s, "mummy: melee")
    check("the blight's four: the anubite's exhale 1.12 s before it landed, 1 hit and 3 ticks, telegraphed and new",
          anubite is not None and (anubite["hits"], anubite["ticks"], anubite["damage"], anubite["lead_s"])
          == (1, 3, 96, 1.12) and anubite["owners"] == ["anubite"] and "telegraphed" in anubite["flags"]
          and "new" in anubite["flags"], str(s["rows"]))
    check("the curse's ticks: the mummy's swing 0.47 s before its start, 1 hit and 4 ticks",
          mummy is not None and (mummy["hits"], mummy["ticks"], mummy["damage"]) == (1, 4, 43), str(s["rows"]))
    check("no hit and no emote before it: the disease's line, the blightwalker's",
          row(s, "line: You have been blighted!") is not None
          and row(s, "line: You have been blighted!")["owners"] == ["blightwalker"], str(s["rows"]))
    check("no row of the tick's effect", row(s, "effect 0x376A hue 2051 on his tile") is None, str(s["rows"]))


def test_action_specials():
    print("== a special the scenario names by its animation: the number its delay after that animation is its, the "
          "effect on his tile with it too ==")
    # live hunt-20261215-204214-a552 (capture 20261215_170803): 21:52:25.33 a boiler 6 off animated (action 4), 1.33 s
    # later -34 on Logan; 21:33:44.99 a burning ash tree 14 off animated (action 23, the second of a run of four),
    # 0.58 s later -11 on Logan with 0x3709 hue 2838 on his tile
    acts = {("boiler", 4): {"owner": "boiler", "kind": "burst", "id": "cast", "delay_s": 1.31, "radius": 2,
                            "center": "target", "reach": 12, "repeat": 1, "repeat_s": 0.0},
            ("burning ash tree", 23): {"owner": "burning ash tree", "kind": "burst", "id": "volley", "delay_s": 1.5,
                                       "radius": 15, "center": None, "reach": None, "repeat": 3, "repeat_s": 1.02}}
    k = {"texts": {}, "actions": acts, "owners": {"boiler", "burning ash tree"}}

    def act(lead, kind, action, dist):
        return {"lead": lead, "kind": kind, "action": action, "dist": dist}
    fx = [(0x3709, 2838)]
    incs = [inc(0.0, 34, still=1.0, casts=[{"lead": 1.33, "kind": "boiler"}], hostiles=[(6, "boiler", True)]),
            inc(100.0, 11, still=4.0, fx=fx, hostiles=[(14, "burning ash tree", True)]),
            inc(200.0, 20, casts=[{"lead": 0.3, "kind": "boiler"}], hostiles=[(6, "boiler", True)])]
    incs[0]["acts"] = [act(1.33, "boiler", 4, 6)]
    incs[1]["acts"] = [act(1.6, "burning ash tree", 23, 14), act(0.58, "burning ash tree", 23, 14)]
    incs[2]["acts"] = [act(0.3, "boiler", 4, 6)]
    dr.classify(incs, lambda _sc: k)
    s = dr.summarize(incs, {("inferno", "2"): 3600})
    cast, volley = row(s, "boiler: cast (action 4)"), row(s, "burning ash tree: volley (action 23)")
    check("the boiler's -34: its cast, its animation 1.33 s before (not 0 s), telegraphed, known",
          cast is not None and cast["lead_s"] == 1.33 and "telegraphed" in cast["flags"] and "new" not in cast["flags"],
          str(s["rows"]))
    check("the tree's -11 with the effect on his tile is its volley's (the first animation of the run 1.6 s before), "
          "not 'effect 0x3709 hue 2838 on his tile'",
          volley is not None and (volley["hits"], volley["damage"], volley["dist"]) == (1, 11, [14, 14])
          and row(s, "effect 0x3709 hue 2838 on his tile") is None, str(s["rows"]))
    check("an animation 0.3 s before is not the cast's: the old reading",
          incs[2]["sig"] == "boiler: cast (by its animation)", str(incs[2]["sig"]))


def test_kind_emotes_and_unknown():
    print("== a charge the scenario has by its kind (no `text`, delay_s a range) is known, not new; a number nothing "
          "before explains has the signature 'unknown', not null; an animation from 13 off is a cast's ==")
    # live hunt-20261215-235554-940b (its review's tools note): the firestorm's, bullvore's and hellhound's '*charges*'
    # flagged new though inferno.json `specials` has them (kind "charge", delay_s [1.01, 1.04]); 00:40:36 -5 and
    # 01:37:12 -24 with sig null in damage.json; 00:44:45 -32 with a bonfire wisp 13 off animating
    sp = dr.specials_of("inferno")
    incs = [inc(0.0, 38, still=2.2, cues=[cue(1.14, "bullvore", "*charges*", 1)], sc="inferno"),
            inc(50.0, 17, still=2.0, cues=[cue(1.13, "firestorm", "*charges*", 1)], sc="inferno"),
            inc(100.0, 5, sc="inferno"),
            inc(150.0, 32, still=7.0, sc="inferno")]
    incs[2]["acts"] = [{"lead": 4.1, "kind": "boiler", "action": 4, "dist": 1}]
    incs[3]["acts"] = [{"lead": 3.03, "kind": "bonfire wisp", "action": 3, "dist": 13},
                       {"lead": 1.49, "kind": "bonfire wisp", "action": 3, "dist": 13}]
    dr.classify(incs, lambda _sc: sp)
    s = dr.summarize(incs, {("inferno", "2"): 3600})
    bull, fire = row(s, "bullvore: *charges*"), row(s, "firestorm: *charges*")
    check("'*charges*' in the scenario's specials by its kind, each type its own",
          sp["owner_texts"].get(("firestorm", "*charges*"), {}).get("owner") == "firestorm"
          and sp["owner_texts"].get(("bullvore", "*charges*"), {}).get("owner") == "bullvore", str(sp["texts"]))
    check("the bullvore's and the firestorm's charges: telegraphed, not new",
          bull is not None and fire is not None and "new" not in bull["flags"] + fire["flags"]
          and "telegraphed" in bull["flags"], str(s["rows"]))
    check("the -5 with only an animation 4.1 s before: sig 'unknown', class unknown",
          (incs[2]["sig"], incs[2]["cls"]) == ("unknown", "unknown"), str(incs[2]))
    check("the -32 with the wisp animating 13 off 1.49 s before: its cast, 13 off",
          (incs[3]["sig"], incs[3]["dist"]) == ("bonfire wisp: cast (by its animation)", 13), str(incs[3]))
    check("no incident with a null sig", all(i["sig"] for i in incs), str([i["sig"] for i in incs]))


def test_spray_breath():
    print("== a spray the scenario names by its animation (the white wyrm's chill breath, action 4): its number 1.5-1.6 s "
          "later is the breath's, telegraphed and known; one 0.3 s after is not ==")
    # live hunt-20261216-210157-0554 (its review's tools note): 21:07:25.74 -38 on Logan 6 off a white wyrm, its action 4
    # 1.59 s before, and 21:07:48.57 -31 1.57 s after: both read "cue to number 0 s / not telegraphed"
    sp = dr.specials_of("cavernam")
    incs = [inc(0.0, 38, still=6.2, hostiles=[(6, "white wyrm", True)], sc="cavernam"),
            inc(23.0, 31, still=0.5, hostiles=[(5, "white wyrm", True)], sc="cavernam"),
            inc(60.0, 20, still=0.5, hostiles=[(5, "white wyrm", True)], sc="cavernam")]
    incs[0]["acts"] = [{"lead": 1.59, "kind": "white wyrm", "action": 4, "dist": 6}]
    incs[1]["acts"] = [{"lead": 1.57, "kind": "white wyrm", "action": 4, "dist": 5}]
    incs[2]["acts"] = [{"lead": 0.3, "kind": "white wyrm", "action": 4, "dist": 5}]
    dr.classify(incs, lambda _sc: sp)
    s = dr.summarize(incs, {("cavernam", "3"): 3600})
    breath = row(s, "white wyrm: spray (action 4)")
    check("the scenario's breath read by its animation: delay [1.33, 1.58]",
          sp["actions"].get(("white wyrm", 4), {}).get("delay_s") == [1.33, 1.58], str(sp["actions"]))
    check("the -38 and -31: the breath, 1.57-1.59 s after its animation, telegraphed, known",
          breath is not None and (breath["hits"], breath["damage"]) == (2, 69) and "telegraphed" in breath["flags"]
          and "new" not in breath["flags"], str(s["rows"]))
    check("the -20 0.3 s after an animation: not the breath", incs[2]["sig"] != "white wyrm: spray (action 4)",
          str(incs[2]["sig"]))


def test_bleed_line_ticks():
    print("== a bleed with no number of its own (the barbed prowler's swarm): its ticks start from its line and read as "
          "its special, cued by its 6-frame action 2 the delay before the line; a 2-frame one is no cue ==")
    # live hunt-20261217-184831-d91d (its review's tools note): 19:05:00.42 the prowler 9 off animated (action 2, 6
    # frames), 19:05:02.39 'Barbs rain down, causing you to bleed!', then -24 every ~3 s from 05.45: all five read
    # "barbed prowler: cast (by its animation)", 0 s, unknown
    sp = dr.specials_of("cavernam")
    line = "Barbs rain down, causing you to bleed!"

    def act(lead, frames, dist=9):
        return {"lead": lead, "kind": "barbed prowler", "action": 2, "frames": frames, "dist": dist}
    swing = {"lead": 0.3, "kind": "barbed prowler"}
    incs = [inc(-3.5, 9, melee=[swing], hostiles=[(1, "barbed prowler", True)], sc="cavernam"),   # 0.44 s before its line
            inc(0.0, 24, still=7.2, casts=[{"lead": 0.34, "kind": "barbed prowler"}],
                hostiles=[(9, "barbed prowler", True)], sc="cavernam"),
            inc(2.95, 24, casts=[{"lead": 0.5, "kind": "barbed prowler"}], sc="cavernam"),
            inc(6.08, 20, sc="cavernam"), inc(9.08, 20, sc="cavernam"), inc(12.06, 24, sc="cavernam")]
    incs[0]["said"] = []
    incs[1]["said"] = [{"lead": 3.06, "text": line}]
    incs[1]["acts"] = [act(5.03, 6), act(0.34, 6, 3)]
    incs[2]["acts"] = [act(2.0, 2)]                       # its 2-frame action 2 the delay before a tick
    dr.classify(incs, lambda _sc: sp)
    s = dr.summarize(incs, {("cavernam", "3"): 3600})
    r = row(s, "barbed prowler: barb swarm (action 2)")
    check("the scenario's swarm by its bleed line: its action 2 of 6 frames, delay 2.0, no number of its own",
          sp["bleeds"].get(line, {}).get("action") == 2 and sp["bleeds"][line]["frames"] == 6
          and sp["bleeds"][line]["number"] is False, str(sp["bleeds"].get(line)))
    check("the five: 1 hit and 4 ticks, 112, its action 2 1.97 s before its line, telegraphed, stood, known",
          r is not None and (r["hits"], r["ticks"], r["damage"], r["lead_s"], r["dist"]) == (1, 4, 112, 1.97, [9, 9])
          and r["flags"] == ["telegraphed", "stood 1/1"], str(s["rows"]))
    check("the swing before the line owns none of them; the 2-frame action 2 is no cue",
          incs[0]["sig"] == "barbed prowler: melee" and incs[2]["sig"] == "barbed prowler: barb swarm (action 2)"
          and s["unknown"] == 0, str([(i["sig"], i["cls"]) for i in incs]))


def test_dot_ticks():
    print("== a number a DoT buff's tick came with is that DoT's, by the source that put its stack on, before any cue or "
          "animation by it: a blood trap's bleed is no elemental's fist ==")
    # live 2026-12-18 21:32:57-21:33:09 (hunt-20261218-212553-f4fb, capture 20261218_190918): a blood trap's pulse put
    # buff 21 'Damage Every 3 Seconds' (5 x 40) on Logan at 57.94 and again at 06.00; -40 at 00.95 (an elemental's
    # animation 14 off), -40 at 04.05 (0.08 s after its '*draws stone into a crushing fist*', the fist's delay met: it
    # hit AlaFlambe), -40 at 06.99 (nothing), -22 at 09.05: the old review read them as the elemental's and 'unknown'
    fist = "*draws stone into a crushing fist*"
    ele = "greater earth elemental"
    sp = {"texts": {fist: {"owner": ele, "kind": "burst", "delay_s": [0.0, 1.0], "radius": 1, "center": None}},
          "owners": {ele}}

    def window(dot):
        incs = [inc(1000.95, 40, still=1.35, casts=[{"lead": 1.0, "kind": ele}], hostiles=[(14, ele, False)], sc="time"),
                inc(1004.05, 40, still=0.2, cues=[cue(0.08, ele, fist, 6)], hostiles=[(6, ele, True)], sc="time"),
                inc(1006.99, 40, still=0.5, hostiles=[(5, ele, True)], sc="time"),
                inc(1009.05, 22, still=0.3, hostiles=[(4, ele, True)], sc="time")]
        if dot:
            for i, put in zip(incs, (997.94, 997.94, 997.94, 1006.0)):
                i["dot"] = {"icon": 21, "what": "bleed", "text": "Damage Every 3 Seconds", "value": 40.0,
                            "src": dr._dot_source(put + 0.1, (10, 10), [(put, "fx_me", None, (10, 10), (0x5683, 0))],
                                                  [])}
        dr.classify(incs, lambda _sc: sp)
        return incs, dr.summarize(incs, {("time", "1"): 392})
    old, _ = window(False)
    check("without the buff: the elemental's animation, its fist (0.08 s), unknown",
          [i["sig"] for i in old[:3]] == [f"{ele}: cast (by its animation)", f"{ele}: {fist}", "unknown"],
          str([i["sig"] for i in old]))
    incs, s = window(True)
    r = row(s, "blood trap: bleed tick")
    check("with it: all four the blood trap's bleed, 0 hits and 4 ticks, 142, nothing else, none unknown",
          r is not None and (r["hits"], r["ticks"], r["damage"]) == (0, 4, 142) and len(s["rows"]) == 1
          and s["unknown"] == 0 and r["owners"] == ["blood trap"], str(s["rows"]))
    # a bleed a monster's hit put on (no trap, no line): its ticks read as that hit's
    hit = inc(2000.0, 30, melee=[{"lead": 0.2, "kind": "barbed prowler"}], sc="time")
    tick = inc(2003.0, 10, cues=[cue(0.1, ele, fist, 6)], sc="time")
    tick["dot"] = {"icon": 21, "what": "bleed", "text": "Damage Every 3 Seconds", "value": 10.0,
                   "src": {"hit": 2000.0, "t": 2000.0}}
    dr.classify([hit, tick], lambda _sc: sp)
    check("a hit's bleed: '<the hit's signature> bleed tick', its monster the owner",
          tick["sig"] == "barbed prowler: melee bleed tick" and tick["owner"] == "barbed prowler"
          and tick["cls"] == "tick", str((tick["sig"], tick["owner"], tick["cls"])))
    # the bleed follows him: its ticks 3 off a razorfin whose spin reaches 2 are no hit beyond that radius, the spin's
    # own number from 3 off is (live 2026-12-27 19:46:40-53, hunt-20261227-191651-c8d6)
    spin = {"owner": "razorfin", "kind": "burst", "delay_s": 0.0, "radius": 2, "center": None}

    def far(cls, sig):
        return {**inc(3000.0, 10), "cls": cls, "sig": sig, "lead": 0.0, "dist": 3, "known": spin, "owner": "razorfin"}
    rows = dr.summarize([far("tick", "razorfin: spin bleed tick"), far("shot", "razorfin: spin")],
                        {("tidal_tomb", "2"): 3600})
    flags = {k: row(rows, k)["flags"] for k in ("razorfin: spin bleed tick", "razorfin: spin")}
    check("a bleed's ticks alone are not 'beyond radius', the hit itself is",
          flags == {"razorfin: spin bleed tick": [], "razorfin: spin": ["beyond radius 2"]}, str(flags))


def test_trap_effect_elsewhere():
    print("== the blood trap's pulse 0x5683 is a trap's only in Time Dungeon: in Tidal Tomb the drowned buccaneer's hook "
          "sends it with its line, and a zoa's with none is no blood trap ==")
    # live 2026-12-19 15:10:05.44 (hunt-20261219-144506-d5fc, its review's tools note): 'They strike out with their
    # hook, causing you to bleed!' and 0x5683 on Logan, buff 21 value 24, four ticks 67: read 'blood trap: bleed tick'
    sp = dr.specials_of("tidal_tomb")
    line = "They strike out with their hook, causing you to bleed!"
    put = 1000.0
    hook = dr._dot_source(put + 0.05, (10, 10), [(put, "fx_me", None, (10, 10), (0x5683, 0)),
                                                 (put, "line", line, None, None)], [])
    zoa = dr._dot_source(put + 0.05, (10, 10), [(put, "fx_me", None, (10, 10), (0x5683, 0))], [])
    incs = [inc(put + 3.0 * k, 16, sc="tidal_tomb") for k in range(1, 5)] + [inc(put + 20.0, 9, sc="tidal_tomb")]
    for i in incs[:4]:
        i["dot"] = {"icon": 21, "what": "bleed", "text": "Damage Every 3 Seconds", "value": 24.0, "src": hook}
    incs[4]["dot"] = {"icon": 21, "what": "bleed", "text": "Damage Every 3 Seconds", "value": 24.0, "src": zoa}
    dr.classify(incs, lambda _sc: sp)
    check("the hook's four: the buccaneer's bleed, not the blood trap",
          all(i["sig"] == "drowned buccaneer: bleed bleed tick" and i["owner"] == "drowned buccaneer"
              for i in incs[:4]), str([i["sig"] for i in incs]))
    check("a 0x5683 with no line in Tidal Tomb: no blood trap", "blood trap" not in incs[4]["sig"], incs[4]["sig"])


def test_smallshell_claws_and_ooze():
    print("== Tidal Tomb level 1 by their animations: the smallshells' claws (action 5, 0.5 s) and the oozing "
          "noughtilus' aura bursts (action 10, 4 bursts 0.3 s apart from 0.5 s) ==")
    # run review hunt-20261219-182310-3522's unknowns: 18:25:52.55 'A watery strike lowers your defense!' -24 0.47 s after
    # an aquamarine smallshell's animation 5; 18:58:35.79 -6 1.15 s after an oozing noughtilus' animation 10 (read
    # "unknown" before: the aura's later bursts out of its one delay's window)
    sp = dr.specials_of("tidal_tomb")
    claw = inc(100.0, 24, lines=["A watery strike lowers your defense!"], sc="tidal_tomb",
               hostiles=[(1, "aquamarine smallshell", False)])
    claw["acts"] = [{"lead": 0.47, "kind": "aquamarine smallshell", "action": 5, "frames": 8, "dist": 1}]
    ooze = inc(200.0, 6, sc="tidal_tomb", hostiles=[(1, "oozing noughtilus", True)])
    ooze["acts"] = [{"lead": 1.15, "kind": "oozing noughtilus", "action": 10, "frames": 8, "dist": 1}]
    dr.classify([claw, ooze], lambda _sc: sp)
    check("the watery strike: the aquamarine smallshell's claw by its animation",
          claw["sig"] == "aquamarine smallshell: claw (action 5)" and claw["known"] is not None, claw["sig"])
    check("the -6 1.15 s after the noughtilus' animation 10: its ooze", ooze["sig"] == "oozing noughtilus: ooze (action 10)",
          ooze["sig"])
    # 19:17:56.31 -34 (read "unknown"): the clearwater grouper 4 off, its bubbles' art 0xDD8F hue 2880 put down on 2
    # tiles within 2 of him 1.88 s before (they pop 1.88-2.04 s after landing)
    pop = inc(300.0, 34, sc="tidal_tomb", hostiles=[(4, "clearwater grouper", True)],
              ground={"n": 2, "lead": 1.88, "art": [0xDD8F, 2880], "own_tile": False})
    early = inc(400.0, 30, sc="tidal_tomb", hostiles=[(4, "clearwater grouper", True)],
                ground={"n": 2, "lead": 0.3, "art": [0xDD8F, 2880], "own_tile": False})
    dr.classify([pop, early], lambda _sc: sp)
    check("the -34: the grouper's bubbles popping, 4 off; art just landed is not its pop",
          pop["sig"] == "clearwater grouper: bubbles (its art popping)" and pop["dist"] == 4 and early["cls"] == "unknown",
          f"{pop['sig']} {pop['dist']} {early['sig']}")


def test_own_lines_no_cause():
    print("== the vet supplies' resurrection and the free cure potion are Logan's own lines, never a number's cause; a "
          "monster's line still is ==")
    # run review hunt-20261219-182310-3522: 'line: You are able to resurrect your follower.' took the scorch's 43 at
    # 19:39:19 (flagged new) and 'You receive a free cure potion consumption (next available in 30 seconds).' a poison
    # tick's 5 at 18:24:35
    check("filtered at the capture: the resurrection and the free cure potion",
          all(s.startswith(dr.OWN_LINES) for s in (
              "You are able to resurrect your follower.",
              "You receive a free cure potion consumption (next available in 30 seconds).")))
    check("...not a monster's lines", not any(s.startswith(dr.OWN_LINES) for s in (
        "A watery strike lowers your defense!", "The creature grips you and begins to feed!",
        "The creature scorches you and you become more susceptible to damage from them!")))


def test_feed_on_a_pet_and_dig():
    print("== an emote its monster spends on a pet is no cue of Logan's number; a mobile resent with no name keeps its "
          "type; the nest crab's '*digs*' by its telegraph, a brood's '*emerges*' no cue ==")
    # live 2026-12-19 21:20:52.82-55.85 (hunt-20261219-211737-e1ca, its review's tools notes): the bottomfeeder's
    # '*feeds*' 2 off at 50.87, its action 15 with each -8/-9 on FlUOrencePugh; the pincer crab's pinch -6, -6 at 52.82,
    # then the nest crab up from its dig on Logan's tile (no name packet yet) -31 at 55.85: all three read '*feeds*'
    from types import SimpleNamespace as NS
    me = NS(x=10, y=12, hits=80)
    feeder = NS(x=10, y=10, name="a bottomfeeder", flags=0x40, pet=None, notoriety=4)
    nest = NS(x=10, y=12, name=None, flags=0x40, pet=None, notoriety=4)
    st = NS(mobiles={1: feeder, 2: nest})
    hostile = lambda m: m is not None and not m.pet       # noqa: E731

    def at(t, pet_hits=True):
        seen = [(100.0, "emote", "*feeds*", (10, 10), (1, "bottomfeeder")),
                (100.65, "anim", "bottomfeeder", (10, 10), (15, 10, 1))]
        if pet_hits:
            seen.append((100.65, "pet_hit", "-8", (10, 11), (9, "FlUOrencePugh")))
        seen += [(101.0, "emote", "*digs*", (10, 10), (2, "dungeon-nest crab")),
                 (101.4, "emote", "*emerges*", (10, 10), (3, "pincer crab"))]
        return dr._incident(t, 6, me, st, ("tidal_tomb", "Tidal Tomb", "1"), [r for r in seen if r[0] <= t], [],
                            hostile, lambda s, o: dr.key(o.name or {2: "a dungeon-nest crab"}[s]))
    pinch = at(100.78)
    pinch["lines"] = ["Claws pinch you in place, piercing your armor and applying pressure buildup!"]
    alone = at(100.78, pet_hits=False)
    dig = at(102.82)
    sp = dr.specials_of("tidal_tomb")
    dr.classify([pinch, alone, dig], lambda _sc: sp)
    check("the feed on the pet: its cue marked, the pinch read by its line",
          pinch["cues"][0].get("on") == "FlUOrencePugh"
          and pinch["sig"] == "line: Claws pinch you in place, piercing your armor and applying pressure buildup!",
          f"{pinch['cues']} {pinch['sig']}")
    check("no number on a pet with its animation: still the feed's", alone["sig"] == "bottomfeeder: *feeds*",
          alone["sig"])
    check("the nest crab with no name packet keeps its type",
          ["dungeon-nest crab"] == [h[1] for h in dig["hostiles"] if h[0] == 0], str(dig["hostiles"]))
    check("the -31: the nest crab's dig 1.82 s after '*digs*', known; not the brood's '*emerges*'",
          dig["sig"] == "dungeon-nest crab: *digs*" and dig["known"] is not None, dig["sig"])


def test_dive_strike():
    print("== the voidfin's dive strike: its animation 5 and the number at once from up to strike_r 2 is the dive, "
          "not 'melee'; from 3 it is not ==")
    # live 2026-12-19 21:15:11.78, 15.07, 16.12 (hunt-20261219-203304-a3c8, its review's tools note): -17, -26, -20
    # with the voidfin's animation 5 at once 2, 2, 1 off: read 'voidfin: melee'
    sp = dr.specials_of("tidal_tomb")
    incs = []
    for t, d in ((100.0, 2), (200.0, 1), (300.0, 3)):
        i = inc(t, 20, sc="tidal_tomb", hostiles=[(d, "voidfin", True)], melee=[{"lead": 0.0, "kind": "voidfin"}])
        i["acts"] = [{"lead": 0.0, "kind": "voidfin", "action": 5, "frames": 6, "dist": d}]
        incs.append(i)
    dr.classify(incs, lambda _sc: sp)
    check("2 and 1 off: the dive's strike, a swing for the play review",
          all(i["sig"] == "voidfin: dive (action 5)" and i.get("strike") for i in incs[:2]), str([i["sig"] for i in incs]))
    check("3 off: no strike", incs[2]["sig"] != "voidfin: dive (action 5)", incs[2]["sig"])


def test_hit_marks():
    print("== the Winterlands' hit_marks: the winter storm's strike art on Logan's tile, the wintergrip's spell on him and a "
          "gift's trap line name the number, whatever emote is near ==")
    # live 2026-12-23 18:08:29 (hunt-20261223-174647-13a3): -14 with the storm's art on his tile, read as an overseer's
    # '*readies gifts*'; 18:16:11 -27 with the effect 0x3709 hue 2233 on him 0.5 s before, read as a winter storm's 9 off
    cue = [{"lead": 1.06, "kind": "winterlands overseer", "text": "*readies gifts*", "dist": 10}]

    def inc(t, n, marks=(), hostiles=(), cues=(), **kw):
        return {"t": t, "n": n, "at": [6670, 250], "hits": 80, "scenario": "winterlands", "level": "normal", "still_s": 1.0,
                "hostiles": [list(h) for h in hostiles], "cues": [dict(c) for c in cues], "lines": [], "ground": None,
                "fx": [], "melee": [], "shots": [], "casts": [], "acts": [], "ill": [], "said": [],
                "marks": [list(m) for m in marks], "timeline": [], **kw}
    storm, grip = (4, "winter storm", True), (14, "wintergrip", True)
    incs = [inc(100.0, 14, [("art", 0xB23F, 2875)], [storm, (10, "winterlands overseer", True)], cue),
            inc(200.0, 27, [("fx", 0x3709, 2233)], [(9, "winter storm", True), grip]),
            inc(300.0, 59, gift=True, hostiles=[(12, "winter storm", False)]),
            inc(400.0, 14, [("art", 0xB23F, 2874)], [(10, "winterlands overseer", True)], cue),
            inc(500.0, 70, [("art", 0xB23F, 2875)], [storm])]
    dr.classify(incs)
    got = [(i["owner"], i["cls"]) for i in incs]
    check("the storm's, the wintergrip's, the gift's", got[:3] == [("winter storm", "shot"), ("wintergrip", "shot"),
                                                                   (None, "gift")], str(got))
    check("...not another hue's art nor a number the strike can't be", got[3] == ("winterlands overseer", "cue")
          and "strike" not in incs[4]["sig"], f"{got[3:]} {incs[4]['sig']}")


def test_zoa_spell_from_afar():
    print("== a zoa's single spell on Logan, its column on him half a second before the number: the zoa's, though it stands "
          "20 off and nothing is near him ==")
    # live 2026-12-22 14:38:57.90 (hunt-20261222-134734-d3b7): 0x3709 hue 1593 on him at 57.40, -41 as he walked out at
    # level 3's west arrival (7164, 2214), the giant astral zoa 20 off: read 'unknown', as four more there to 2026-12-23
    def row(t, n, spells, hostiles=()):
        return {"t": t, "n": n, "at": [7164, 2214], "hits": 100, "scenario": "tidal_tomb", "level": "3", "still_s": 0.2,
                "hostiles": [list(h) for h in hostiles], "cues": [], "lines": [], "ground": None, "fx": [], "melee": [],
                "shots": [], "casts": [], "acts": [], "ill": [], "said": [], "marks": [], "spells": spells, "timeline": []}
    mine = [{"lead": 0.5, "kind": "giant astral zoa", "dist": 20}]
    incs = [row(100.0, 41, mine), row(200.0, 40, mine, [(3, "tidal krait", True)]), row(300.0, 41, [])]
    dr.classify(incs)
    check("the zoa's, 20 off, whatever is nearer", all((i["sig"], i["owner"], i["dist"]) == (
        "giant astral zoa: spell", "giant astral zoa", 20) for i in incs[:2]), str([(i["sig"], i["owner"]) for i in incs]))
    check("...without its column: unknown", incs[2]["sig"] == "unknown", incs[2]["sig"])


def test_monster_without_article():
    """Cavernam's frozen dead, frozen remains, winterglass and winter tendrils carry no article; the 20261031_170158 and
    20261217_130323 captures' '*raises frozen remains*' came from 'frozen dead' (notoriety 3-4), and both scans dropped
    it as a player's (NIGHTLY_TODO seen-cues-raise-remains). Players' names begin with a capital."""
    sys.path.insert(0, os.path.join(HERE, "sim"))
    import default_scan
    for mod in (dr, default_scan):
        check(f"{mod.__name__}: monsters with and without an article are creatures",
              all(mod.creature(n) for n in ("frozen dead", "winter tendrils", "winterglass", "a lemura",
                                            "an icy dracolisk", "the frozen dead")))
        check(f"{mod.__name__}: players and the nameless are not",
              not any(mod.creature(n) for n in ("Sho Nuff", "S H A D Y", "Logan Wolf", "", None)))


# ---------------------------------------------------------------- the packets of a live moment through scan
ME, MOB, MOB2, OTHER, SERVER = 0x104A60, 0x45AC54, 0x45AA33, 0x35A43, 0xFFFFFFFF
T0 = 1_000_000.0
CLOCK = 5_000_000       # the server's millisecond clock at T0


def packet(pid, **fields):
    """A server packet of the fixed-layout kind `pid` (world/layouts.py), the fields not given 0."""
    from world.parsers import LAYOUTS_S2C
    size = {"u8": 1, "i8": 1, "u16be": 2, "u32be": 4, "i32be": 4}
    out = bytearray([pid])
    for name, kind, off in LAYOUTS_S2C[pid]:
        n = int(kind[5:]) if kind.startswith("skip:") else size[kind]
        out[off:off + n] = (0 if kind.startswith("skip:") else fields.get(name, 0)).to_bytes(n, "big", signed=kind[0] == "i")
    return bytes(out)


def seen(serial, name, at, body=0x300, noto=3, flags=0x40):
    """A mobile coming into view and, with `name`, its name: [packets]."""
    out = [packet(0x20, serial=serial, graphic=body, notoriety=noto, flags=flags, x=at[0], y=at[1])]
    return out + ([named(serial, name)] if name else [])


def named(serial, name):
    return b"\x98\x00\x25" + serial.to_bytes(4, "big") + name.encode().ljust(30, b"\0")


def says(serial, text):
    body = serial.to_bytes(4, "big") + bytes(37) + text.encode() + b"\0"
    return b"\x1c" + (len(body) + 3).to_bytes(2, "big") + body


def acts(serial, action, frames=6):
    return packet(0x6E, serial=serial, action=action, frames=frames)


def effect(kind, graphic, hue, source=0, target=0, to=(0, 0)):
    return packet(0xC0, type=kind, source=source, target=target, graphic=graphic, hue=hue, tx=to[0], ty=to[1], x=to[0],
                  y=to[1])


_ITEMS = iter(range(0x50000000, 0x5F000000))


def art(graphic, hue, at):
    return packet(0xF3, serial=next(_ITEMS), graphic=graphic, amount=1, x=at[0], y=at[1], hue=hue)


def bleeding(value, ends, icon=21):
    """The update of a 'Damage Every 3 Seconds' buff on Logan: a timer of `value` ending each of `ends` (s from T0)."""
    import struct
    body = struct.pack(">IIhHhHhh", 8, ME, icon, 0, 0, 0, 0, len(ends)) \
        + b"".join(struct.pack(">fQ", value, CLOCK + round(e * 1000)) for e in ends) \
        + struct.pack(">Q", CLOCK) + b" \0Damage Every 3 Seconds\0" + struct.pack(">hhf", 0, 0, 1.0)
    return struct.pack(">BH", 0xFF, len(body) + 3) + body


def replayed(rows, at, start=()):
    """The incidents damage_review reads from server packets: `rows` [(seconds, packet)], Logan standing on `at`."""
    import replay
    from world.runtime import S2C
    first = [b"\xc8\x12", packet(0x1B, serial=ME, graphic=400, x=at[0], y=at[1]),
             packet(0xA1, serial=ME, max=100, current=100), *start]
    packets = [(T0 - 1.0, S2C, "server", p) for p in first] \
        + [(T0, S2C, "server", b"\xff\x00\x0f\x00\x00\x00\x03" + CLOCK.to_bytes(8, "big"))] \
        + [(T0 + t, S2C, "server", p) for t, p in rows]
    was, replay.iter_packets = replay.iter_packets, lambda _base, _until: packets
    try:
        incs, _ = dr.scan("a live moment", T0 - 4.0, T0 + 3600.0)
    finally:
        replay.iter_packets = was
    return dr.classify(incs)


def reads(incs):
    return [(i["n"], i["sig"], i["cls"]) for i in incs]


def test_replay_runtime():
    print("== the replay's runtime skips the prunes that can't drop anything: the same events and world as the live one's "
          "after every packet; a capture read only up to a time ==")
    import json
    import random
    import tempfile
    import replay
    from world.runtime import C2S, S2C, WorldRuntime
    rnd, prune = random.Random(5), b"\xff\x00\x07\x00\x00\x00\x05"
    at, rows = [7000, 2000], [b"\xc8\x12", packet(0x1B, serial=ME, graphic=400, x=7000, y=2000)]
    for k in range(3000):
        far = lambda c: c + rnd.randint(-21, 21)                       # noqa: E731  in view and out of it (18)
        rows.append(rnd.choice((
            lambda: packet(0x77, serial=rnd.randint(1, 40), x=far(at[0]), y=far(at[1])),
            lambda: packet(0x20, serial=rnd.randint(1, 40), graphic=1, x=far(at[0]), y=far(at[1])),
            lambda: packet(0xF3, serial=0x50000000 + rnd.randint(1, 40), graphic=9, x=far(at[0]), y=far(at[1])),
            lambda: packet(0x1D, serial=rnd.randint(1, 40)), lambda: says(rnd.randint(1, 40), "-5"),
            lambda: packet(0x6E, serial=rnd.randint(1, 40), action=4), lambda: prune, lambda: prune, lambda: prune))())
        if rnd.random() < 0.05:
            at = [at[0] + rnd.randint(-3, 3), at[1] + rnd.randint(-3, 3)]
            rows.append(packet(0x77, serial=ME, x=at[0], y=at[1]))
        elif rnd.random() < 0.02:
            rows.append(bytes((0xC8, rnd.randint(12, 20))))
    now, dropped, off = [0.0], 0, []
    a, b = WorldRuntime(clock=lambda: now[0]), replay.ReplayRuntime(clock=lambda: now[0])
    for k, p in enumerate(rows):
        now[0] = k / 10
        a.feed_packet(S2C, p), b.feed_packet(S2C, p)
        ea, eb = a.drain_events(), b.drain_events()
        dropped += sum(1 for e in ea if e["ev"] == "prune")
        if ea != eb or a.state.mobiles != b.state.mobiles or a.state.items != b.state.items \
                or a.state.last_seen != b.state.last_seen or a.state.now != b.state.now:
            off.append(k)
    check(f"{len(rows)} packets, {dropped} mobiles pruned: no difference", not off and dropped > 100, str(off[:5]))
    # the rows of a capture: the proxy's own shape, one with a sender, one of another shape, one the proxy made up
    with tempfile.TemporaryDirectory() as d:
        base = os.path.join(d, "session_x")
        wire, was = [b"\x54" + bytes(11), b"\x1d\x00\x00\x00\x07"], (replay._s2c_stream, replay._frame_c2s, replay.prelude_keys)
        walk = b"\x02\x86\x00\x00\x00\x00\x08"
        with open(base + ".s2c.raw", "wb") as f, open(base + ".c2s.raw", "wb") as g:
            f.write(b"\xff" * 13), g.write(b"\0" * 9)
        with open(base + ".jsonl", "w", encoding="utf-8") as f:
            for r in ({"ev": "open", "t": 1.0}, {"ev": "s2c_prelude", "hex": "ff", "t": 1.5},
                      {"dir": "s2c", "id": "0x54", "len": 12, "hex": wire[0].hex(), "t": 2.0},
                      {"dir": "c2s", "src": "agent", "id": "0x02", "len": 7, "hex": walk.hex(), "t": 3.25},
                      {"dir": "s2c", "src": "proxy", "id": "0x1C", "len": 9, "hex": "1c", "t": 3.5},
                      {"dir": "s2c", "id": "0x1D", "len": 5, "hex": "1d00", "t": 4.0, "note": "x"}):
                f.write(json.dumps(r) + "\n")
        replay._s2c_stream, replay._frame_c2s = lambda _raw: iter(wire), lambda _buf, _stats: [walk]
        replay.prelude_keys = lambda _raw: (0, 0)
        try:
            whole, part = replay.timed_packets(base), list(replay.iter_packets(base, 3.25))
            wire[1] = b"\x1d\x00\x00\x00"
            try:
                replay.timed_packets(base)
                torn = False
            except ValueError:
                torn = True
        finally:
            replay._s2c_stream, replay._frame_c2s, replay.prelude_keys = was
    check("each row its packet, time and sender; the made-up one skipped", [(t, d, s) for t, d, s, _ in whole] == [
        (1.5, S2C, "server"), (2.0, S2C, "server"), (3.25, C2S, "agent"), (4.0, S2C, "server")], str(whole))
    check("up to a time: the rows before it", part == whole[:2], str(part))
    check("a row that doesn't match its packet: refused", torn)


def test_last_tick():
    print("== a bleed's last tick, whose timer runs out with no update, is the bleed's; its stale timer is not the next "
          "bleed's first hit ==")
    # live 2026-12-25 17:21:42.61-57.68 (hunt-20261225-164730-17c5): an enforcer's carve, then 10 every 3 s, the update
    # after each of the first four; the fifth, 60 ms after the last timer's end, read as an overseer's '*readies gifts*'.
    # 17:26:08.85, 266 s later: a gift trap's -16 read as the enforcer's tick
    carve, shards = "The creature carves into you, causing you to bleed!", dr.GIFT_BLEED
    at = (6701, 238)
    rows = [(0.0, acts(MOB, 4, 4)), (0.003, says(ME, "-9")), (0.003, effect(3, 0x5683, 0, ME, ME)), (0.003, says(SERVER, carve)),
            (0.005, bleeding(12, [3, 6, 9, 12, 15]))]
    for k in range(1, 6):
        rows.append((3 * k + 0.06, says(ME, "-10")))
        if k < 5:
            rows.append((3 * k + 0.062, bleeding(12, [3 * j for j in range(k + 1, 6)])))
    rows.insert(-1, (13.3, says(MOB2, "*readies gifts*")))
    rows += [(200.0, says(ME, "-14")), (266.2, says(ME, dr.GIFT_TRAP)), (266.2, says(SERVER, shards)), (266.2, says(ME, "-16")),
             (266.202, bleeding(16, [269.2]))]
    incs = replayed(rows, at, seen(MOB, "a winterlands enforcer", (6701, 237))
                    + seen(MOB2, "a winterlands overseer", (6701, 245)))
    got = reads(incs)
    check("the carve, five ticks of its bleed", got[0][1] == "winterlands enforcer: melee"
          and [(g[1], g[2]) for g in got[1:6]] == [("winterlands enforcer: bleed bleed tick", "tick")] * 5, str(got))
    check("a number long after the last timer's end is no tick of it", "bleed" not in got[6][1], str(got[6]))
    check("the gift trap's hit 266 s later: the trap's, no tick", got[7] == (16, "mysterious gift: trap", "gift"), str(got[7]))
    # his death takes the buff off with its timers still to run: no tick
    dead = replayed([(0.0, bleeding(12, [3, 6, 9])), (3.05, says(ME, "-10")), (3.06, bleeding(12, [6, 9])),
                     (4.0, says(ME, "-40")), (4.01, b"\xff\x00\x0d\x00\x00\x00\x09" + ME.to_bytes(4, "big") + b"\x00\x15")],
                    at, seen(MOB, "a winterlands enforcer", (6701, 237)))
    check("a buff taken off before its timers end: the hit is no tick", dead[0]["cls"] == "tick" and dead[1]["cls"] != "tick",
          str(reads(dead)))


def test_mechanical_charge():
    print("== a mechanical minion's charge: the four numbers 0.58 s apart from its emote over Logan are one signature ==")
    # live 2026-12-25 12:47:50.45-52.10 (hunt-20261225-123925-8a79): -20 its swing, then -16, -17, -18, -18 read as its
    # melee, a miscreant's cast and a worker's '*readies gifts*'
    rows = [(0.0, acts(MOB, 4)), (0.001, says(ME, "-20")), (0.001, says(ME, "*mechanical charge*")), (0.018, says(ME, "-16")),
            (0.585, says(ME, "-17")), (0.95, acts(MOB2, 27)), (1.03, says(MOB2, "*readies gifts*")), (1.172, says(ME, "-18")),
            (1.653, says(ME, "-18")), (2.4, says(ME, "-9"))]
    incs = replayed(rows, (6704, 233), seen(MOB, "a mechanical minion", (6702, 231))
                    + seen(MOB2, "a winterlands worker", (6710, 233)))
    got = reads(incs)
    check("the swing, then the charge's hit and three ticks", got[0][1:] == ("mechanical minion: melee", "melee")
          and [g[1] for g in got[1:5]] == ["mechanical minion: shock"] * 4 and [g[2] for g in got[2:5]] == ["tick"] * 3, str(got))
    check("a number off its beat is not the charge's", got[5][1] != "mechanical minion: shock", str(got[5]))


def test_anothers_gift():
    print("== a gift trap another player set off names the number by its art, plain or bleed; a gift lying there and a corpse "
          "are no ground marks ==")
    # live 2026-12-25 12:45:51.65 (hunt-20261225-123925-8a79): -55 with art 0xAC09 hue 2929 one tile south-east of him, no
    # line; 13:05:04.70 (hunt-20261225-125526-0afa): -11 with the bleed's; 12:57:33 the gift 0x46A2 on his own tile
    at = (6766, 248)
    incs = replayed([(0.0, art(0xAC09, 2929, (6767, 248))), (0.0, art(0xAC09, 2929, (6767, 249))), (0.0, says(ME, "-55")),
                     (20.0, says(SERVER, dr.GIFT_BLEED)), (20.0, art(0x54F7, 2227, (6767, 249))), (20.0, says(ME, "-11")),
                     (40.0, art(0x46A2, 2174, at)), (40.0, art(0x2006, 1579, at)), (42.3, says(ME, "-26"))], at)
    check("both the other player's trap", reads(incs[:2]) == [(55, "mysterious gift: another player's trap", "gift"),
                                                              (11, "mysterious gift: another player's trap", "gift")], str(reads(incs)))
    check("a gift and a corpse on his tile: no ground art", incs[2]["ground"] is None, str(incs[2]["ground"]))


def test_player_masked():
    print("== a player's explosion on Logan is the player's, and no player's name is written; a pet's hostile copy keeps "
          "its name ==")
    # live 2026-12-25 15:19:16.23 (hunt-20261225-151014-e2c3): 0x36BD hue 0 on him and -28, an ocean bedrock 1 off, a
    # criminal player 4 off: read 'ocean bedrock: melee', and the player listed by name
    at = (6887, 1938)
    start = seen(MOB, "ocean bedrock", (6886, 1939), 179, 4) + seen(OTHER, "Zed Example", (6885, 1935), 400, 4, 0x20)
    incs = replayed([(0.0, acts(MOB, 5)), (0.5, effect(3, 0x36BD, 0, ME, ME)), (0.503, says(ME, "-28")),
                     (9.0, acts(OTHER, 11)), (9.2, says(ME, "-7"))], at, start)
    check("the explosion: a player's", reads(incs)[0][1] == "a player: explosion" and incs[0]["owner"] == "a player",
          str(reads(incs)))
    check("no name anywhere", "zed" not in str(incs).lower(), str(incs))
    pet = seen(MOB2, "FlUOrencePugh", (6888, 1938), 0x300, 2, 0) + [says(MOB2, "(bonded)")]
    copy = replayed([(0.0, acts(MOB, 5)), (0.01, says(ME, "-9"))], at, pet + seen(MOB, "FlUOrencePugh", (6886, 1938)))
    check("a mirror ice's copy of the pet", copy[0]["owner"] == "fluorencepugh", str(reads(copy)))
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        os.mkdir(os.path.join(d, "tasks"))
        with open(os.path.join(d, "tasks", "t.log"), "w", encoding="utf-8") as f:
            f.write("10:00:00 LEAVING by the moongate: red player Zed Example in view at 18 tiles\n")
        got = dr.task_log(d, "t", T0)
    check("...nor in the runner's log lines", got[0][1] == "LEAVING by the moongate: red player in view at 18 tiles", str(got))


def test_dive_told_and_spin():
    print("== a voidfin's dive strike is told by its going under; its spin by its splash; one up with no name yet gets it "
          "from its label ==")
    # live 2026-12-25 16:40:23.93-27.20 (hunt-20261225-160834-3511): the spin's -28 (splash 0xB23F hue 1063) read as melee;
    # the voidfin off the map 0.2 s later, up 3.06 s after that with animation 5 and -28: 'cue to number 0 s'. 18:51:47.79
    # (hunt-20261225-180559-ba32): one new in view, its name 0.04 s after the -29: ': melee'
    at = (6907, 2054)
    rows = [(0.0, art(0x8B16, 1063, (6908, 2057))), (0.0, art(0xB23F, 1063, (6908, 2055))), (0.0, says(ME, "-28")),
            (0.2, packet(0x1D, serial=MOB)), *((3.26, p) for p in seen(MOB, "a voidfin", (6907, 2056), noto=4)),
            (3.27, acts(MOB, 5)), (3.27, says(ME, "-28")),
            *((20.0, p) for p in seen(MOB2, None, (6907, 2052), noto=4)), (20.0, acts(MOB2, 5)), (20.003, says(ME, "-29")),
            (20.04, named(MOB2, "a voidfin")), (20.04, says(MOB2, "a voidfin"))]
    incs = replayed(rows, at, seen(MOB, "a voidfin", (6907, 2056), noto=4))
    got = reads(incs)
    check("the spin by its splash", got[0][1] == "voidfin: spin", str(got))
    check("the dive's strike, told 3.07 s before by its going under", got[1][1] == "voidfin: dive (action 5)"
          and incs[1]["lead"] == 3.07 and incs[1]["strike"], f"{got[1]} {incs[1]['lead']}")
    check("...telegraphed", "telegraphed" in row(dr.summarize(incs[1:2], {("tidal_tomb", "2"): 60}),
                                                 "voidfin: dive (action 5)")["flags"])
    check("the nameless one: a voidfin's dive", got[2][1] == "voidfin: dive (action 5)" and "#" not in str(incs[2]), str(got[2]))


def test_lines_name_the_special():
    print("== the server's line names the special that struck him, whoever is nearer; a timer of our song is no cue ==")
    # live 2026-12-25 18:21:53.12 (hunt-20261225-180559-ba32): the biolumen shellpod's barrage read as the combustive zoa's
    pod = replayed([(0.0, acts(MOB, 4)), (0.6, says(SERVER, "Searing light burns your skin! (penalty to healing)")),
                    (0.6, says(ME, "-22"))], (6854, 2049),
                   seen(MOB, "a biolumen shellpod", (6852, 2041), noto=4) + seen(MOB2, "a combustive zoa", (6848, 2053), noto=4))
    check("the shellpod's barrage, 8 off", reads(pod) == [(22, "biolumen shellpod: barrage", "line")] and pod[0]["dist"] == 8,
          str(reads(pod)))
    # 17:39:02.97 (hunt-20261225-164730-17c5): the vines' -14 and -22 as the tree spirit came up beside him, 0.19 s after a
    # wolfrider's '*fires volley*'
    vines = replayed([(0.0, says(MOB, "*fires volley*")), (0.19, acts(MOB2, 5)), (0.191, says(ME, "-14")),
                      (0.192, says(SERVER, "You are caught in wintervines!")), (0.192, says(ME, "-22"))], (6773, 265),
                     seen(MOB, "a winter wolfrider", (6775, 271)) + seen(MOB2, "a tree spirit", (6773, 264)))
    check("both the tree spirit's vines", [r[1] for r in reads(vines)] == ["tree spirit: wintervines"] * 2, str(reads(vines)))


def test_told_spells():
    print("== spells read by their own signs: the wintergrip's animation 6, the soulcatcher's flying mark, a lightning of a "
          "zoa just out of view, a greater air elemental's volley ==")
    # live 2026-12-25 12:53:09.46 and 12:41:43.38 (hunt-20261225-123925-8a79): the wintergrip's action 6 1.76 s before the
    # number with its effect, 1.45 s before one with none, which read as a storm's '*discord 48s*'
    at = (6688, 270)
    grip = replayed([(0.0, acts(MOB, 6)), (1.26, effect(3, 0x3709, 2233, ME, ME)), (1.76, says(ME, "-26")),
                     (30.0, says(MOB2, "*discord 48s*")), (33.0, acts(MOB, 6)), (34.45, says(ME, "-23")),
                     (60.0, acts(MOB, 6)), (61.45, says(ME, "-9"))], at,
                    seen(MOB, "a wintergrip", (6688, 284)) + seen(MOB2, "a winter storm", (6688, 283)))
    check("the grip's spell, told 1.76 and 1.45 s before", [(i["owner"], i["cls"], i["lead"]) for i in grip[:2]]
          == [("wintergrip", "cue", 1.76), ("wintergrip", "cue", 1.45)], str([(i["sig"], i["lead"]) for i in grip]))
    check("...not a number it doesn't put on him", grip[2]["cls"] != "cue", str(reads(grip)[2]))
    # 15:43:23.86 (hunt-20261225-153133-56f1): -34, the mark flown to the tile beside his 1.89 s before, a shellpod 2 off
    at = (6849, 2084)
    start = seen(MOB, "a soulcatcher", (6848, 2087), noto=4) + seen(MOB2, "a biolumen shellpod", (6851, 2083), noto=4)
    soul = [replayed([(0.0, effect(0, 0x23E, 2073, to=to)), (1.85, acts(MOB2, 5)), (1.89, says(ME, "-34"))], at, start)[0]
            for to in ((6848, 2084), (6845, 2084))]
    check("the soulcatcher's mark, told 1.89 s before", (soul[0]["owner"], soul[0]["lead"]) == ("soulcatcher", 1.89),
          soul[0]["sig"])
    check("...not one 4 off him", soul[1]["owner"] == "biolumen shellpod", soul[1]["sig"])
    # 16:26:03.04 (hunt-20261225-160834-3511): the giant astral zoa cast, went out of view, its lightning on him: 'unknown'
    zoa = replayed([(0.0, acts(MOB, 4)), (0.1, packet(0x77, serial=MOB, x=7162, y=2190)), (0.1, b"\xff\x00\x07\x00\x00\x00\x05"),
                    (1.2, effect(1, 0, 0, ME, ME)), (1.45, says(ME, "-39"))], (7162, 2214),
                   seen(MOB, "a giant astral zoa", (7162, 2197), noto=4))
    check("the zoa's, though out of view", reads(zoa) == [(39, "giant astral zoa: spell", "shot")], str(reads(zoa)))
    # 22:38:08.53-11.28, by hand in Time Dungeon: read as the greater earth elemental's 3 off
    at = (7396, 1249)
    air = replayed([(0.0, acts(MOB, 18)), (0.37, effect(0, 0x5476, 2498, to=at)), (0.8, acts(MOB2, 10)),
                    (0.83, effect(3, 0x3779, 2823, ME, ME)), (0.834, says(ME, "-21")), (0.94, effect(3, 0x3779, 2823, ME, ME)),
                    (0.945, says(ME, "-22")), (1.28, acts(MOB, 6)), (2.49, effect(1, 0, 0, ME, ME)), (2.74, says(ME, "-25"))],
                   at, seen(MOB, "a greater air elemental", (7390, 1239)) + seen(MOB2, "a greater earth elemental", (7395, 1253)))
    check("the air elemental's volley and its lightning", [r[1] for r in reads(air)] == [
        "greater air elemental: volley"] * 2 + ["greater air elemental: lightning"], str(reads(air)))


def main():
    test_cue_and_ticks()
    test_new_and_ground()
    test_unowned_ticks_and_delay()
    test_disease_ticks()
    test_action_specials()
    test_kind_emotes_and_unknown()
    test_spray_breath()
    test_bleed_line_ticks()
    test_dot_ticks()
    test_trap_effect_elsewhere()
    test_feed_on_a_pet_and_dig()
    test_dive_strike()
    test_own_lines_no_cause()
    test_smallshell_claws_and_ooze()
    test_monster_without_article()
    test_hit_marks()
    test_zoa_spell_from_afar()
    test_replay_runtime()
    test_last_tick()
    test_mechanical_charge()
    test_anothers_gift()
    test_player_masked()
    test_dive_told_and_spin()
    test_lines_name_the_special()
    test_told_spells()
    print("\n" + ("ALL PASS" if not FAILURES else f"FAILED: {FAILURES}"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
