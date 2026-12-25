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
                            hostile, {2: "a dungeon-nest crab"})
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
    print("\n" + ("ALL PASS" if not FAILURES else f"FAILED: {FAILURES}"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
