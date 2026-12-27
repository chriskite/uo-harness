"""The play review's lenses (harness/play_review.py: scorecard, positioning, aggro_lens, arrivals, tempo and the hand
column's choice) on synthetic frames and rows; the capture side is exercised on live captures (the module docstring's
commands)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import play_review as pv  # noqa: E402

FAILURES = []
ME = (100, 100)


def check(name, cond, extra=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {'' if cond else extra}")
    if not cond:
        FAILURES.append(name)


def frame(t, at=ME, hostiles=(), pets=(), players=(), still=5.0, hits=100):
    return {"t": float(t), "at": list(at), "hits": hits, "hits_max": 100, "scenario": "oss", "level": "3",
            "still_s": still, "hostiles": [dict(h) for h in hostiles], "pets": [dict(p) for p in pets],
            "players": [dict(p) for p in players]}


def mob(s, kind, at, war=True):
    return {"s": s, "kind": kind, "at": list(at), "war": war}


def pet(at, s=7, name="Bussin", dead=False):
    return {"s": s, "name": name, "at": list(at), "hits": 90, "hits_max": 100, "dead": dead}


def player(who, at, noto="blue"):
    return {"who": who, "noto": noto, "at": list(at)}


def sight(t, at, role="hostile", s=None, kind="skeleton", who=None, war=False, left=None, track=(), noto="gray"):
    return {"t": float(t), "s": s, "role": role, "kind": kind, "who": who, "at": list(at), "me": list(ME), "war": war,
            "noto": noto, "left": left, "track": [list(x) for x in track]}


def test_positioning():
    print("== in front of the pets or behind them; the bands; a known reach and standing still in it ==")
    db = "ossuarian deathbringer"
    fs = [frame(t, hostiles=[mob(1, db, (100, 104))], pets=[pet((100, 103))]) for t in range(4)]       # behind
    fs += [frame(t, at=(100, 102), hostiles=[mob(1, db, (100, 104))], pets=[pet((100, 107))], still=0.5)
           for t in range(4, 7)]                                                                        # in front
    fs += [frame(7, hostiles=[mob(1, db, (100, 103))], pets=[pet((100, 106))], still=0.5),             # a tie
           frame(8, hostiles=[mob(1, db, (100, 103), war=False)], pets=[pet((100, 106))]),             # it is idle
           frame(9, hostiles=[mob(2, "lich", (100, 113))], pets=[pet((100, 106))]),                    # 13 off
           frame(10, hostiles=[mob(2, "lich", (100, 106))])]                                           # no pet in view
    p = pv.positioning(fs, {db: [("*begins rain of death* radius", 5)]})
    check("9 fighting seconds: an idle monster and one in war mode 13 off are none",
          p["seconds"] == 9 and sum(p["to_hostile"].values()) == 9 and sum(p["to_pet"].values()) == 9, str(p))
    check("the nearest war-mode hostile by band: 2 off 3 s, 3-4 off 5 s, 5-7 off 1 s",
          p["to_hostile"] == {"3-4": 5, "2": 3, "5-7": 1}, str(p["to_hostile"]))
    check("the nearest living pet by band, and the second with none in view",
          p["to_pet"] == {"3-4": 4, "5-7": 4, "none in view": 1}, str(p["to_pet"]))
    check("in front 4 s: 3 s nearer to the monster than the pet and the second with no pet; the tie and the pet "
          "between them are not", (p["front_s"], p["front_no_pet_s"]) == (4, 1), str(p))
    check("inside the rain's radius 8 s (not 6 off the lich, a type with no known reach), still there 4 s",
          (p["reach_s"], p["still_reach_s"]) == (8, 4) and p["reach"][0]["seconds"] == 8
          and p["reach"][0]["still_s"] == 4, str(p))
    m = p["moments"]
    check("moments, the longest first: 4 s still in the reach from 0, 3 s in front from 4, 1 s in front at 10",
          [(x["t"], x["seconds"], x["what"].split(":")[0]) for x in m]
          == [(0.0, 4, "still inside a reach"), (4.0, 3, "in front of the pets"), (10.0, 1, "in front of the pets")]
          and m[1]["at"] == [100, 102] and "2 off him, the nearest pet 3 off it" in m[1]["what"], str(m))
    check("a stretch broken by a gap in the frames is two", pv.runs([frame(0), frame(1), frame(9), frame(10)],
                                                                    [True] * 4) == [(0, 1), (2, 3)])


def test_front_range():
    print("== in front of the pets only within FRONT_R: a war-mode monster 10 off with the pet 12 off it is no front ==")
    # run review hunt-20261219-182310-3522: 19:35:27 "in front of the pets: ocean bedrock 10 off him, the nearest pet 12
    # off it", 16 s, the longest moment of the run
    bed = "ocean bedrock"
    fs = [frame(t, hostiles=[mob(1, bed, (100, 110))], pets=[pet((100, 98))]) for t in range(3)]         # 10 off
    fs += [frame(t, hostiles=[mob(1, bed, (100, 107))], pets=[pet((100, 98))]) for t in range(3, 5)]     # 7 off
    p = pv.positioning(fs)
    check("5 fighting seconds, in front only the 2 at 7 off", (p["seconds"], p["front_s"]) == (5, 2), str(p))
    check("the moment is the 7-off stretch", [(m["t"], m["seconds"]) for m in p["moments"]] == [(3.0, 2)],
          str(p["moments"]))


def test_aggro():
    print("== who is on Logan, by its swings and its bolts; how an episode began ==")
    fs = [frame(t, hostiles=[mob(1, "skeleton", (100, 101)), mob(2, "lich", (100, 108))], pets=[pet((100, 106))])
          for t in range(10)]
    signs = [{"t": 2.3, "s": 1, "how": "swings"}, {"t": 5.1, "s": 1, "how": "swings"},
             {"t": 4.0, "s": 2, "how": "bolts"}]
    wakes = [{"t": 0.5, "s": 1, "at": [100, 101], "d_me": 1, "d_pet": 5}]
    acts = [{"t": 3.0, "what": "target", "s": 2, "on": "hostile"}]
    a = pv.aggro_lens(fs, signs, wakes, acts)
    check("the skeleton is on him from its first swing to 3 s after its last, the lich 3 s from its bolt: 0, 1, 2 "
          "on him for 4, 2, 4 of the 10 fighting seconds",
          a["on"] == {"0": 4, "1": 2, "2": 4, "3+": 0} and a["seconds"] == 10 and a["outside_s"] == 0, str(a["on"]))
    eps = {e["kind"]: e for e in a["episodes"]}
    check("two episodes: the skeleton's 6 s by its swings, the lich's 4 s by its bolts",
          len(a["episodes"]) == 2 and (eps["skeleton"]["t"], eps["skeleton"]["seconds"], eps["skeleton"]["how"])
          == (3.0, 6, ["swings"]) and (eps["lich"]["t"], eps["lich"]["seconds"], eps["lich"]["how"])
          == (4.0, 4, ["bolts"]), str(a["episodes"]))
    check("the skeleton's began with Logan the nearest of us at its wake, the lich's with his target at it",
          eps["skeleton"]["began"] == [pv.BEGAN[0]] and eps["lich"]["began"] == [pv.BEGAN[2]],
          str([e["began"] for e in a["episodes"]]))
    check("a pet nearer than Logan at the wake, or a target at another monster: nothing seen",
          pv.aggro_lens(fs, signs, [{**wakes[0], "d_pet": 1}], [{**acts[0], "s": 9}])["began"] == {pv.BEGAN[5]: 2})
    check("the moments: the 4 s with two on him first, then the episodes by length",
          [(m["t"], m["seconds"]) for m in a["moments"]] == [(4.0, 4), (3.0, 6), (4.0, 4)]
          and a["moments"][0]["what"] == "2 on him at once: lich, skeleton"
          and "on Logan (by its swings)" in a["moments"][1]["what"], str(a["moments"]))
    gone = [frame(t, hostiles=[mob(1, "skeleton", (100, 101))] if t < 5 else [mob(1, "skeleton", (100, 101), False)])
            for t in range(10)]
    check("a monster out of war mode is no longer on him, whatever its last swing's 3 s",
          pv.aggro_lens(gone, signs[:1])["on"] == {"0": 3, "1": 2, "2": 0, "3+": 0},
          str(pv.aggro_lens(gone, signs[:1])["on"]))
    incs = [{"t": 2.3, "n": 12, "cls": "tick"}, {"t": 5.1, "n": 9, "cls": "melee"}]
    check("a 'swing' whose number the damage review calls a tick is dropped; the melee one and the bolt stay",
          [s["t"] for s in pv.melee_signs(signs, incs)] == [5.1, 4.0], str(pv.melee_signs(signs, incs)))


def test_strike_reach():
    print("== the voidfin's dive strike from 2: a swing at Logan for the aggro lens, a known reach for positioning ==")
    # run review hunt-20261219-203304-a3c8 (tools): its -17, -26 from 2 off read 'melee' and fell out of 'on Logan'
    # beyond melee reach 1; 'inside voidfin's spin radius 2' was its only reach
    check("its swings land from 2, a skeleton's from 1", (pv.swing_reach("voidfin"), pv.swing_reach("skeleton")) == (2, 1))
    check("the dive's strike among its reaches", ("dive strike", 2) in pv.reaches("tidal_tomb").get("voidfin", []),
          str(pv.reaches("tidal_tomb").get("voidfin")))
    signs = [{"t": 11.78, "s": 1, "how": "swings"}]
    incs = [{"t": 11.78, "n": 17, "cls": "cue", "sig": "voidfin: dive (action 5)", "strike": True}]
    check("the swing with the damage review's dive strike stays", pv.melee_signs(signs, incs) == signs)


def test_closing_and_pet_death():
    print("== closing on him past a nearer pet (a guess); the pet it fought died ==")
    def walk(pet_at):
        return [frame(t, hostiles=[mob(3, "ghoul", (100, 110 - 2 * t))], pets=[pet(pet_at)]) for t in range(3)]
    check("a ghoul that covers 4 tiles toward Logan while the pet beside its path gets no nearer: closing",
          pv.closing(walk((105, 110))) == [{"t": 2.0, "s": 3, "how": "closing"}], str(pv.closing(walk((105, 110)))))
    check("...walking at the pet that stands between them: not closing on him",
          pv.closing(walk((100, 104))) == [], str(pv.closing(walk((100, 104)))))
    check("...with no pet nearer to it than Logan: not this sign (it is his to begin with)",
          pv.closing(walk((100, 96))) == [], str(pv.closing(walk((100, 96)))))
    fs = [frame(t, hostiles=[mob(5, "ghoul", (100, 105))], pets=[pet((100, 106))]) for t in range(4)]
    fs += [frame(4, hostiles=[mob(5, "ghoul", (100, 105))], pets=[pet((100, 106), dead=True)])]
    fs += [frame(t, hostiles=[mob(5, "ghoul", (100, 101))], pets=[pet((100, 106), dead=True)]) for t in range(5, 9)]
    deaths = [{"t": 3.6, "who": "Bussin", "s": 7, "at": [100, 106]}]
    a = pv.aggro_lens(fs, [{"t": 5.5, "s": 5, "how": "swings"}], deaths=deaths)
    ep = a["episodes"][0]
    check("the ghoul comes for Logan when the pet it stood at dies: one episode from 5, by its swings and its "
          "closing, begun by the pet's death", len(a["episodes"]) == 1 and ep["t"] == 5.0
          and ep["how"] == ["swings", "closing"] and ep["began"] == [pv.BEGAN[4]], str(a["episodes"]))
    check("...and by nothing seen when the pet that died was another's fight",
          pv.aggro_lens(fs, [{"t": 5.5, "s": 5, "how": "swings"}],
                        deaths=[{**deaths[0], "s": 8}])["episodes"][0]["began"] == [pv.BEGAN[5]])
    beside = [frame(t, at=(100, 104), hostiles=[mob(5, "ghoul", (100, 107))], pets=[pet((100, 106))])
              for t in range(6)]
    check("Logan beside the pet the monster stands at when it turns on him: 'healed or stood beside'",
          pv.aggro_lens(beside, [{"t": 4.2, "s": 5, "how": "bolts"}])["began"] == {pv.BEGAN[3]: 1})


def test_arrivals():
    print("== what came from off screen; a dragged pack only when the monsters move with the player ==")
    sights = [sight(10, (112, 100), s=1, war=True, left=20.0),
              sight(25, (112, 100), s=1, war=True, left=30.0),                     # back 5 s after it left
              sight(100, (112, 100), s=1, war=True),                               # back 70 s after
              sight(12, (100, 112), s=2, track=[(0.5, 100, 110), (1.2, 100, 108), (1.8, 100, 107)]),
              sight(14, (88, 100), s=3, track=[(1.0, 90, 100), (1.9, 91, 100), (2.6, 93, 100)]),
              sight(16, (108, 100), s=4, war=True),
              {**sight(18, (100, 88), s=5, war=True), "jump": True}]             # Logan teleported in among it
    r = pv.arrivals([], sights)
    check("arrivals: in war mode 12 off, and again 70 s after it left (not 5 s after); idle but 5 tiles nearer in "
          "1.8 s; not 3 tiles in 2 s, nor in war mode 8 off, nor what he teleported in among",
          [(m["t"], m["war"], m["covered"]) for m in r["monsters"]] == [(10.0, True, 0), (12.0, False, 5),
                                                                        (100.0, True, 0)], str(r["monsters"]))
    fs = []
    for i, t in enumerate(range(100, 105)):          # A runs west, two monsters behind them, one stands
        fs.append(frame(t, players=[player("A", (120 - 2 * i, 100))],
                        hostiles=[mob(10, "ghoul", (122 - 2 * i, 100)), mob(11, "lich", (121 - 2 * i, 102)),
                                  mob(12, "mummy", (118, 103))]))
    for t in range(140, 144):                        # B stands and fights
        fs.append(frame(t, players=[player("B", (110, 110))],
                        hostiles=[mob(20, "ghoul", (111, 110 + t % 2)), mob(21, "ghoul", (109, 111))]))
    for i, t in enumerate(range(170, 172)):          # D steps east, the monster west past them
        fs.append(frame(t, players=[player("D", (110 + 2 * i, 90))], hostiles=[mob(30, "ghoul", (115 - 2 * i, 90))]))
    fs += [frame(t, players=[player("C", (118, 100), "red")]) for t in range(200, 202)]
    sights = [sight(99.6, (120, 100), role="player", who="A", noto="blue", left=108.0),
              sight(139.6, (110, 110), role="player", who="B", noto="blue"),
              sight(169.6, (110, 90), role="player", who="D", noto="blue", left=180.0),
              sight(183.0, (110, 90), role="player", who="D", noto="criminal", left=185.0),    # the same visit
              sight(199.8, (118, 100), role="player", who="C", noto="red", left=260.0),
              sight(300.0, (118, 100), role="player", who="C", noto="red")]                    # a new one
    numbers = [{"t": 105.0, "on": "Logan", "n": 9, "by": [12]}, {"t": 112.0, "on": "Bussin", "n": 30, "by": [11]}]
    log = [(150.0, "LEAVING by the moongate: done"),
           (203.0, "LEAVING by the moongate: red player in view at 18 tiles")]
    r = pv.arrivals(fs, sights, numbers, log)
    p = {(x["who"], x["t"]): x for x in r["players"]}
    a = p[("A", 99.6)]
    check("A drags 2 of the 3 war-mode monsters near them (the one standing is not dragged)",
          (a["near_war"], a["pack"], a["pack_kinds"]) == (3, 2, ["ghoul", "lich"]), str(a))
    check("...one of the two put a number on a pet 12 s later, the player gone by then; the standing monster's "
          "number is not the pack's", a["hit"] == {"t": 112.0, "on": "Bussin", "n": 30} and a["left_by_then"]
          and a["in_view_s"] == 8, str(a))
    check("B stands among fighting monsters: no pack; D's monster moves the other way: no pack",
          (p[("B", 139.6)]["near_war"], p[("B", 139.6)]["pack"], p[("D", 169.6)]["pack"]) == (2, 0, 0), str(p))
    check("D back 3 s after leaving is one visit, with the worst notoriety seen; C back after 40 s is two",
          len(r["players"]) == 6 - 1 and p[("D", 169.6)]["noto"] == "criminal" and p[("D", 169.6)]["in_view_s"] == 15
          and ("C", 300.0) in p, str(r["players"]))
    check("the red: the runner's next 'LEAVING' line 3 s after first sight; a blue gets no such figure",
          p[("C", 199.8)]["react_s"] == 3 and a["react_s"] is None, str(p[("C", 199.8)]))
    check("no log (a window, the hand column): no reaction figure",
          pv.arrivals(fs, sights, numbers)["players"][-1]["react_s"] is None)
    check("the moments: the dragged pack and both of the red's visits",
          [(m["t"], m["what"].split(" off")[0]) for m in r["moments"]]
          == [(99.6, "a blue player A 20"), (199.8, "a red player C 18"), (300.0, "a red player C 18")],
          str(r["moments"]))


def test_tempo():
    print("== every second is fighting, walking, looting or channelling, or idle ==")
    fs = [frame(t, hostiles=[mob(1, "lich", (100, 105))]) for t in range(5)]
    fs += [frame(t, still=0.4) for t in range(5, 9)]
    fs += [frame(t, still=3.0 + t) for t in range(9, 20)]
    acts = [{"t": 2.0, "what": "lift"}, {"t": 9.2, "what": "lift"}, {"t": 10.5, "what": "drop"},
            {"t": 9.0, "what": "say", "text": "'All Kill'"}]
    lines = [(5.5, "You begin using veterinary supplies."), (7.5, "You finish using veterinary supplies."),
             (11.8, "You begin using veterinary supplies."), (13.4, "You finish using veterinary supplies.")]
    log = [(15.0, "crawl: waiting out of it"), (30.0, "later")]
    t = pv.tempo(fs, lines, acts, 3, log)
    check("5 fighting (a lift in a fight is fighting), 4 walking (a channel on the move is walking), 5 looting or "
          "channelling, 6 idle: the whole 20",
          t["split"] == {"fighting": 5, "walking": 4, "looting or channelling": 5, "idle": 6}
          and sum(t["split"].values()) == t["seconds"] == len(fs), str(t["split"]))
    check("3 kills in 5 fighting seconds: 36 a fighting minute; none fighting: no rate",
          t["kills_per_fight_min"] == 36.0 and pv.tempo(fs[5:], lines, acts, 3)["kills_per_fight_min"] is None)
    check("the idle stretch: 6 s from 14, with the runner's line inside it",
          len(t["idle"]) == 1 and (t["idle"][0]["t"], t["idle"][0]["seconds"]) == (14.0, 6)
          and len(t["idle"][0]["log"]) == 1 and t["idle"][0]["log"][0].endswith("crawl: waiting out of it"),
          str(t["idle"]))
    t2 = pv.tempo(fs, lines, acts, 3, [(16.0, "looted 1 item(s) from a lich: +4 gold, ~4 xp")])
    check("the runner's 'looted' line makes the seconds round it looting: 2 idle left, the sum the same",
          t2["split"]["idle"] == 2 and sum(t2["split"].values()) == 20, str(t2["split"]))
    check("the fighting seconds are the positioning lens's", pv.positioning(fs)["seconds"] == t["split"]["fighting"])


DMG = {"seconds": 3600, "by_place": {"oss 3": 3600}, "numbers": 3, "damage": 100, "per_hour": 100, "telegraphed": 55,
       "telegraphed_per_hour": 55}


def test_scorecard():
    print("== the scorecard: the dips under 50 % and 30 % with what took him there; potions, vet, deaths, kills ==")
    vitals = [(0.0, 100, 100), (1.0, 45, 100), (2.0, 40, 100), (3.0, 60, 100), (4.0, 25, 100), (5.0, 80, 100)]
    incs = [{"t": -10.0, "n": 20, "sig": "lich: shot"}, {"t": 0.9, "n": 55, "sig": "deathbringer: *rain*"},
            {"t": 3.9, "n": 30, "sig": None}, {"t": 3.95, "n": 5, "sig": "deathbringer: *rain*"}]
    lines = [(1.0, "You drink a healing potion."), (2.0, "You drink a greater healing potion."),
             (3.0, "You drink a cure potion."), (4.0, "You begin using veterinary supplies."),
             (5.0, "You finish using veterinary supplies.")]
    deaths = [{"t": 9.0, "who": "Logan", "s": None}, {"t": 7.0, "who": "Bussin", "s": 7},
              {"t": 8.0, "who": "Bussin", "s": 7}]
    log = [(1.0, "killed a skeleton 0x002AE666 (kill 1)"), (2.0, "not killed"), (3.0, "killed a lich 0x1F (kill 2)")]
    c = pv.scorecard([frame(0)], vitals, DMG, incs, lines, deaths, [{"t": 1.0}], log)
    check("under 50 % twice (45 then 40 is one dip, lowest 40), under 30 % once",
          [(d["t"], d["hits"], d["low"]) for d in c["under"]["50"]] == [(1.0, 45, 40), (4.0, 25, 25)]
          and [d["t"] for d in c["under"]["30"]] == [4.0], str(c["under"]))
    check("what took him there: the numbers of the 5 s before by signature, the most damage first",
          c["under"]["50"][0]["took"] == [["deathbringer: *rain*", 55]]
          and c["under"]["50"][1]["took"] == [["deathbringer: *rain*", 60], ["unknown", 30]], str(c["under"]["50"]))
    check("the damage figures are the damage review's, untouched",
          (c["damage"], c["per_hour"], c["telegraphed"], c["telegraphed_per_hour"], c["seconds"])
          == (100, 100, 55, 55, 3600))
    check("2 heal potions (a cure is none), 1 vet channel, an hour by the review's seconds; the lowest hits 25",
          (c["potions"], c["potions_per_hour"], c["vet"], c["low"]["hits"]) == (2, 2, 1, 25), str(c))
    check("Logan's death and the pet's two", c["deaths"] == [9.0] and c["pet_deaths"] == {"Bussin": [7.0, 8.0]})
    check("kills: the runner's 2 'killed' lines beside the 1 seen dying; without a log only the latter",
          (c["kills_log"], c["kills_seen"]) == (2, 1)
          and pv.scorecard([frame(0)], vitals, DMG, incs, lines, deaths, [{"t": 1.0}])["kills_log"] is None)


def test_hand_column():
    print("== the hand column: only manual stretches on the same scenario and level; none: one column and a note ==")
    digest = {"stretches": [{"source": "runner", "scenario": "oss", "levels": {"3": 100}, "tag": "a"},
                            {"source": "manual", "scenario": "petram", "levels": {"3": 50}, "tag": "b"},
                            {"source": "manual", "scenario": "oss", "levels": {"1": 50, "3": 0}, "tag": "c"}]}
    check("the runner's own stretch, another dungeon's and another level's are no hand time",
          pv.manual_stretches(digest, {("oss", "3")}) == [])
    digest["stretches"].append({"source": "manual", "scenario": "oss", "levels": {"2": 9, "3": 40}, "tag": "d"})
    check("a manual stretch with seconds on the level is",
          [s["tag"] for s in pv.manual_stretches(digest, {("oss", "3")})] == ["d"])
    fs = [frame(t, hostiles=[mob(1, "lich", (100, 105))], pets=[pet((100, 104))]) for t in range(4)]
    def pack(frames):
        return {"scorecard": pv.scorecard(frames, [], DMG, [], [], [], []), "positioning": pv.positioning(frames),
                "aggro": pv.aggro_lens(frames, [{"t": 1.0, "s": 1, "how": "bolts"}]),
                "arrivals": pv.arrivals(frames, []), "tempo": pv.tempo(frames)}
    note = "no play by hand on oss 3 in the 3 day(s) before: this stretch's column alone"
    alone = pv.render("t", pack(fs), None, note)
    check("no hand time: the note, every table one column wide, all five sections",
          note[1:] in alone and "| measure | this stretch |\n|---|---|\n" in alone
          and all(f"## {n}. " in alone for n in range(1, 6)) and alone.count("| measure |") == 5, alone[:400])
    both = pv.render("t", pack(fs), pack(fs[:2] + [frame(9, hostiles=[mob(2, "ghoul", (100, 101))])]), "by hand")
    check("with it: a second column in every table, its own numbers in it",
          both.count("| measure | this stretch | by hand |") == 5
          and "| fighting seconds (a war-mode hostile within 12) | 4 s | 3 s |" in both, both[:600])
    check("a measure only one column has shows '-' in the other",
          "| lich on him | 3 s in 1 episode(s) (by its bolts 1) | 1 s in 1 episode(s) (by its bolts 1) |" in both
          and "| nearest war-mode hostile 0-1 off | 0 s (0 %) | 1 s (33 %) |" in both, both)


def test_names():
    print("== no player is named: the capture's names and the runner's 'player <name>' lines ==")
    text = "the pets on Zed Example at 3 tiles; Logan Wolf beside Bussin; Zed Examples"
    check("a player's name becomes 'a player', the user's characters and a longer word stay",
          pv.scrub(text, {"Zed Example", "Logan"}) == "the pets on a player at 3 tiles; Logan Wolf beside Bussin; "
                                                      "Zed Examples", pv.scrub(text, {"Zed Example", "Logan"}))
    sub = [pv.dr.PLAYER_LINE.sub(r"\1\3", s) for s in
           ("LEAVING by the moongate: red player Zed Example in view at 18 tiles",
            "LEAVING by the moongate: hostile player Zed (grey) at 3 tiles",
            "LEAVING by the moongate: red player 0x20df0e in view at 18 tiles")]
    check("the runner's leave lines lose the name, keep a serial",
          sub == ["LEAVING by the moongate: red player in view at 18 tiles",
                  "LEAVING by the moongate: hostile player (grey) at 3 tiles",
                  "LEAVING by the moongate: red player 0x20df0e in view at 18 tiles"], str(sub))
    check("the players' letters: A, Z, AA", [pv.letter(n) for n in (0, 25, 26)] == ["A", "Z", "AA"])


def test_moment():
    print("== the moment view: two hostiles at one distance from Logan ==")
    # live hunt-20261215-171318-3fd4 --moment 17:23:56: the sort of (distance, hostile) fell through to the dicts
    snap = frame(1000.0, hostiles=[mob(9, "skeleton", (102, 100)), mob(4, "mummy", (98, 101)),
                                   mob(5, "ghoul", (101, 101))])
    try:
        text = pv.moment_view({"snaps": [snap], "timeline": []}, [], [], 1000.0)
    except TypeError as e:
        text = f"TypeError: {e}"
    check("the nearest first, a tie by serial: ghoul, then mummy before skeleton",
          "hostiles within" in text and text.index("ghoul") < text.index("mummy") < text.index("skeleton"), text)


def main():
    test_positioning()
    test_aggro()
    test_front_range()
    test_strike_reach()
    test_closing_and_pet_death()
    test_arrivals()
    test_tempo()
    test_scorecard()
    test_hand_column()
    test_names()
    test_moment()
    print("\n" + ("ALL PASS" if not FAILURES else f"FAILED: {FAILURES}"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
