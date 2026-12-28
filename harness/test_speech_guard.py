"""Tests for harness/speech_guard.py: who counts as a character speaking near
us during a harvest job. Cases are shapes seen in the captures (2026-10-01
survey): player speech ("bank" from Kanbalt), Outlands' click echoes (title and
guild tag 0.04-0.06 s after a 0x09), vendor lines, pets' "(bonded)", damage
numbers, item messages. Also the staff marks on sight (SpeechGuard.sightings):
the invulnerable player (notoriety 7 + player flag 0x20), flag 0x10, click
label hue 0x0B and a worn GM robe 0x204F, each alone (Owyn, live 2026-12-13).

Run: python harness/test_speech_guard.py   (pure, < 1 s)
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import alerts  # noqa: E402
from memory import Memory  # noqa: E402
from speech_guard import (AFK_CHECK_HINT, CLEAR_S, GM_ROBE_EVIDENCE, IGNORE_MOBILES_EVIDENCE,  # noqa: E402
                          INVULNERABLE_EVIDENCE, KNOWN_STAFF_HINT, STAFF_HUE_EVIDENCE, SpeechGuard,
                          afk_check, pet_command, shard_line, speaker, staff_check_speech, staff_hints, what)

FAILURES = []
ME, PLAYER, VENDOR, PET, MOB, STAFF = 0x00094375, 0x0000ABCD, 0x00000B8D, 0x0000C001, 0x0000C002, 0x0000D00D


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'} {name} {'' if cond else detail}")
    if not cond:
        FAILURES.append(name)


def world():
    return {"self": {"serial": f"0x{ME:08X}"},
            "mobiles": {
                f"0x{PLAYER:08X}": {"graphic": 0x190, "notoriety": 1, "flags": 0x20, "x": 5, "y": 5},
                f"0x{VENDOR:08X}": {"graphic": 0x191, "notoriety": 7, "flags": 0x02},
                f"0x{PET:08X}": {"graphic": 0x2CB, "notoriety": 1, "flags": 0},
                f"0x{MOB:08X}": {"graphic": 0x27, "notoriety": 4, "flags": 0x40},
                f"0x{STAFF:08X}": {"graphic": 0x3DB, "notoriety": 7, "flags": 0x20},
            },
            "labels": {f"0x{VENDOR:08X}": "Jamie the provisioner", f"0x{PLAYER:08X}": "Kanbalt"}}


def said(serial, text, type_=0, name="x", hue=0x3B2):
    return {"ev": "speech_heard", "serial": serial, "name": name, "type": type_, "hue": hue, "text": text}


def test_speaker():
    print("== speaker: a character speaking, or not ==")
    w = world()
    who = speaker(w, said(PLAYER, "bank", name="Kanbalt"))
    check("a player saying something counts (Kanbalt 'bank')", who is not None and who["serial"] == "0x0000ABCD"
          and who["type"] == "say" and who["on_screen"] and "player flag 0x20" in who["evidence"], str(who))
    check("emote / whisper / yell count", all(speaker(w, said(PLAYER, "hey", t)) for t in (2, 8, 9)))
    for ev, why in ((said(VENDOR, "The total of thy purchase is 10 gold."), "a vendor (notoriety 7, no player flag)"),
                    (said(PET, "(bonded)"), "a pet (non-human body)"),
                    (said(MOB, "-57"), "a damage number"),
                    (said(PLAYER, "12"), "a bare number"),
                    (said(PLAYER, "Kanbalt", 6), "a click label (type 6)"),
                    (said(PLAYER, "In Vas Mani", 10), "spell words (type 10)"),
                    (said(PLAYER, "guild chat", 13), "guild chat"),
                    (said(0xFFFFFFFF, "Welcome TestWorth!"), "the server"),
                    (said(0x45CE64A1, "Emptying"), "an item"),
                    (said(ME, "room"), "our own speech"),
                    (said(PLAYER, "   "), "blank text")):
        check(f"ignored: {why}", speaker(w, ev) is None, str(speaker(w, ev)))
    w["mobiles"][f"0x{PLAYER:08X}"]["flags"] = 0
    w["labels"][f"0x{PLAYER:08X}"] = "Raynor the herbalist"
    check("ignored: a human with a 'Name the <title>' label and no player flag (an NPC)",
          speaker(w, said(PLAYER, "Hail adventurer")) is None)
    w["labels"][f"0x{PLAYER:08X}"] = "Alden of Grere's Magi"
    check("ignored: a human with a '<Name> of <Owner>'s <Group>' label and no player flag (a Time Quest Hub NPC, "
          "live 2026-10-20 'You like dags?')", speaker(w, said(PLAYER, "You like dags?", name="Alden")) is None)
    w["mobiles"][f"0x{PLAYER:08X}"]["flags"] = 0x20
    check("the same label with the player flag still counts (a player is a player whatever his name)",
          speaker(w, said(PLAYER, "You like dags?", name="Alden")) is not None)
    w["mobiles"][f"0x{PLAYER:08X}"]["flags"] = 0
    w["labels"].pop(f"0x{PLAYER:08X}")
    check("a human body without npc evidence counts (the conservative reading)",
          speaker(w, said(PLAYER, "hello")) is not None)
    w["mobiles"][f"0x{PLAYER:08X}"].update(flags=0x40, notoriety=1)   # live 2026-10-06 (witcher_265): war mode, no 0x20
    w["labels"][f"0x{PLAYER:08X}"] = "an andarian footman"
    check("ignored: a creature-named human, no player flag, innocent (an andarian footman's '*shield bash*')",
          speaker(w, said(PLAYER, "*shield bash*", name="an andarian footman")) is None)
    w["mobiles"][f"0x{PLAYER:08X}"]["notoriety"] = 6
    check("a creature-named human at notoriety 6 still counts (a red stays a player whatever his name)",
          speaker(w, said(PLAYER, "die", name="an andarian footman")) is not None)
    w["labels"].pop(f"0x{PLAYER:08X}")
    w["mobiles"][f"0x{PLAYER:08X}"].update(flags=0, notoriety=1)
    gone = 0x005F0B9D                     # live 2026-10-06 15:13: deleted 1 s after its bark, no longer in mobiles
    check("ignored: a soldier's bark when it has left the world by the time we look (its name, body 0x191)",
          speaker(w, {**said(gone, "*charges*", name="an andarian captain"), "body": 0x191}) is None)
    check("ignored: an off-screen speaker whose speech header has a creature body",
          speaker(w, {**said(gone, "Grrr", name="Rex"), "body": 0xE4}) is None)
    check("an off-screen speaker with a human body and a player's name still counts (hidden staff)",
          speaker(w, {**said(gone, "What are you doing?", name="Ann"), "body": 0x190}) is not None)
    staff = speaker(w, said(STAFF, "Hello there", name="GM Kemp"))
    check("player flag at notoriety 7 still counts (staff may be invulnerable), with staff hints",
          staff is not None and "GM body 0x03DB" in staff["evidence"] and "staff-like name" in staff["evidence"],
          str(staff))
    hidden = speaker(w, said(0x00001234, "What are you doing?", name="Seer Ann"))
    check("a speaker the client doesn't have (hidden or out of view) counts",
          hidden is not None and not hidden["on_screen"] and "staff-like name" in hidden["evidence"], str(hidden))


def test_scan():
    print("== SpeechGuard.scan: history, click echoes, all-clear ==")
    now = [1000.0]
    g = SpeechGuard(now=lambda: now[0])
    w = world()
    events, times = [said(PLAYER, "said before the job started")], [1.0]
    check("the first scan only marks history", g.scan(w, events, times) == [])
    events += [{"ev": "query", "serial": PLAYER, "kind": 0x09}, said(PLAYER, "Viceroy"), said(PLAYER, "[Veteran, J4F]")]
    times += [10.0, 10.05, 10.05]
    check("Outlands' click echo (title, guild tag 0.05 s after a 0x09) is not speech",
          g.scan(w, events, times) == [], str(g.upto))
    events.append(said(PLAYER, "bank"))
    times.append(29.2)
    got = g.scan(w, events, times)
    check("the same player speaking 19 s later counts", [x["text"] for x in got] == ["bank"], str(got))
    check("a scan only reports new events", g.scan(w, events, times) == [])
    g.clear(["0x0000ABCD"])
    events.append(said(PLAYER, "anyone selling logs?"))
    times.append(40.0)
    check("an all-clear covers that speaker", g.scan(w, events, times) == [])
    now[0] += CLEAR_S + 1
    events.append(said(PLAYER, "hello?"))
    times.append(50.0)
    check("until it runs out", [x["text"] for x in g.scan(w, events, times)] == ["hello?"])


def test_context():
    print("== SpeechGuard.scan: each line carries the recent speech around it (triage.py) ==")
    now = [1000.0]
    g = SpeechGuard(now=lambda: now[0])
    w = world()
    w["self"]["name"] = "TestWorth"
    events, times = [], []
    g.scan(w, events, times)
    events += [said(PLAYER, "old news"), said(STAFF, "anyone selling logs?", name="GM Kemp"),
               said(ME, "no sorry"), {"ev": "query", "serial": PLAYER, "kind": 0x09}, said(PLAYER, "Viceroy"),
               said(VENDOR, "The total of thy purchase is 10 gold.")]
    times += [1.0, 200.0, 201.0, 202.0, 202.05, 203.0]
    g.scan(w, events, times)
    g.clear(["0x0000D00D"])
    events += [said(STAFF, "hm"), said(PLAYER, "what are you doing?")]
    times += [204.0, 205.0]
    got = g.scan(w, events, times)
    ctx = [(c["name"], c["text"]) for c in got[0]["context"]] if got else []
    check("context: lines within RECENT_S, ours and a cleared speaker's included, no click echo or vendor, "
          "ending with the line itself",
          [x["text"] for x in got] == ["what are you doing?"]
          and ctx == [("GM Kemp", "anyone selling logs?"), ("TestWorth", "no sorry"), ("x", "hm"),
                      ("Kanbalt", "what are you doing?")], str(ctx))


def test_staff():
    print("== staff hints and the repeating staff alarm ==")
    w = world()
    check("no staff hints for an ordinary player", staff_hints(speaker(w, said(PLAYER, "hi"))) == [])
    check("GM body, the invulnerable player (notoriety 7 + player flag) and a staff-like name are hints",
          staff_hints(speaker(w, said(STAFF, "Hello there", name="GM Kemp")))
          == [INVULNERABLE_EVIDENCE, "GM body 0x03DB", "staff-like name"])
    check("a vendor speaking (notoriety 7, no player flag) is no speaker, so no hint",
          speaker(w, said(VENDOR, "Hail")) is None)
    check("a speaker not on screen is a hint (hidden staff speak without a body)",
          staff_hints(speaker(w, said(0x00001234, "hm"))) == ["not on screen (hidden or out of view)"])
    # live 2026-11-10 20:12:39 (mining-20261110-200529-985e): the Time Quest Hub NPC "Lazric of Grere's Fighters"
    # (notoriety 1, no player flag) spoke in view; the server deleted him 25 s later, before the runner's scan
    gone = {**w, "mobiles": {}, "labels": {"0x0000B383": "Lazric of Grere's Fighters"},
            "last_seen": {"0x0000B383": {"graphic": 0x190, "notoriety": 1, "flags": 0, "name": "Lazric",
                                         "why": "delete", "facet": 0, "t": 1000.0}}}
    lazric = {**said(0x0000B383, "Every man dies. Not every man really lives.", name="Lazric", hue=852), "body": 0x190}
    check("an NPC the client dropped after it spoke is no speaker (judged by its last_seen record)",
          speaker(gone, lazric) is None)
    gone["last_seen"]["0x0000B383"]["flags"] = 0x20
    check("a player the client dropped (a GM going hidden is deleted from view) still counts as not on screen",
          staff_hints(speaker(gone, lazric)) == ["not on screen (hidden or out of view)"])
    # live 2026-11-11 22:31:07 (mining-20261111-222430-cd52): Lady Glitter Goon said "All Kill" during Dan's recall
    # away; the client pruned her for range at the landing 1.5 s later, before the runner's scan
    goon = {**w, "mobiles": {}, "labels": {"0x00007ECA": "Lady Glitter Goon"},
            "last_seen": {"0x00007ECA": {"graphic": 0x191, "notoriety": 1, "flags": 0x20, "name": "Glitter Goon",
                                         "why": "range", "facet": 0, "t": 1009.2}}}
    g = SpeechGuard(now=lambda: 1012.0)
    g.scan(goon, [], [])
    kill = {**said(0x00007ECA, "All Kill", name="Glitter Goon"), "body": 0x191}
    check("a player's pet command, then pruned for range as we recalled away: in view when said, so no hint "
          "and no hold", g.scan(goon, [kill], [1007.7]) == [])
    check("... a line of hers is judged on screen (the player flag), not as not on screen",
          speaker(goon, said(0x00007ECA, "hi", name="Glitter Goon"), 1007.7)["evidence"] == ["player flag 0x20"])
    check("... pruned before the line was said: still not on screen",
          staff_hints(speaker(goon, said(0x00007ECA, "hi", name="Glitter Goon"), 1010.0))
          == ["not on screen (hidden or out of view)"])
    # live 2026-11-12 21:04:01 (mining-20261112-210357-b8fc): Zie, a blue player 16 tiles from Dan's house, used the
    # Hike ("*hiking to destination*" in hue 946 every 2 s), and the server deleted him 1 s after the last line
    zie = {**w, "mobiles": {}, "labels": {"0x0028928B": "Zie"},
           "last_seen": {"0x0028928B": {"graphic": 0x190, "notoriety": 1, "flags": 0x20, "name": "Zie",
                                        "why": "delete", "facet": 0, "t": 1042.7}}}
    g = SpeechGuard(now=lambda: 1046.0)
    g.scan(zie, [], [])
    hike = {**said(0x0028928B, "*hiking to destination*", name="Zie", hue=946), "body": 0x190}
    check("a player's Hike emote, then deleted by the server as the hike sent him away: in view when said, a shard "
          "line, no hold", g.scan(zie, [hike], [1041.7]) == [])
    check("... deleted before a line he said (a GM gone hidden): still not on screen",
          staff_hints(speaker(zie, said(0x0028928B, "hi", name="Zie"), 1043.0))
          == ["not on screen (hidden or out of view)"])
    os.environ[alerts.QUIET_ENV] = "1"
    m = Memory(os.path.join(tempfile.mkdtemp(), "harness.db"))
    check("nothing open: no alarm", alerts.staff_alarm_due(m, now=1000.0) is False)
    jid = alerts.post_gm(m, "lumber", "GM Kemp: GM body", {})
    t0 = float(alerts.tw.meta_get(m, alerts.LAST_STAFF_KEY))
    check("posting sounds it at once (no repeat right after)", alerts.staff_alarm_due(m, now=t0 + 1) is False)
    check("repeats after STAFF_REPEAT_S", alerts.staff_alarm_due(m, now=t0 + alerts.STAFF_REPEAT_S) is True)
    check("and not again within the next interval",
          alerts.staff_alarm_due(m, now=t0 + alerts.STAFF_REPEAT_S + 5) is False)
    m.juncture_ack(jid)
    check("acked: silent", alerts.staff_alarm_due(m, now=t0 + 10 * alerts.STAFF_REPEAT_S) is False)
    m.close()


def test_pet_commands():
    print("== tamer pet commands are not a character speaking to us (NPD, 2026-10-02) ==")
    w = world()
    w["self"]["name"] = "Hackworth"
    w["mobiles"][f"0x{PET:08X}"]["name"] = "Fluffy"
    w["mobiles"][f"0x{MOB:08X}"]["name"] = "Hackworth"     # a pet named like us: our name still wins
    live = ["all guard", "All Stop", "All Guard Me", "All Kill", "ALL KILL"]   # junctures 52/56/57/58/60
    check("the five live lines are pet commands", all(pet_command(t, w) for t in live))
    check("trailing punctuation and spaces ignored", pet_command("  all follow me!! ", w))
    check("a pet on screen by name ('Fluffy kill')", pet_command("fluffy kill", w))
    for text, why in (("Hackworth stop", "our own name in the name slot"), ("hackworth come", "our name, lower case"),
                      ("stop", "a bare command"), ("all guard me please", "an extra word after"),
                      ("can you all stop", "words before"), ("please stop", "a name slot that is no pet on screen"),
                      ("Kanbalt stop", "a human's name in the name slot"), ("all dance", "not a pet command")):
        check(f"not a pet command: {why} ({text!r})", not pet_command(text, w))
    g = SpeechGuard(now=lambda: 1000.0)
    events, times = [], []
    g.scan(w, events, times)
    events += [said(PLAYER, t, name="Kanbalt") for t in live]
    times += [10.0, 11.0, 12.0, 13.0, 14.0]
    check("scan: the live lines hold nothing", g.scan(w, events, times) == [])
    events += [said(PLAYER, t, name="Kanbalt") for t in ("Hackworth stop", "stop", "all guard me please")]
    events.append(said(STAFF, "all kill", name="GM Kemp"))
    events.append(said(0x00001234, "All Stop", name="Ann"))
    times += [20.0, 21.0, 22.0, 23.0, 24.0]
    got = g.scan(w, events, times)
    check("scan: own name, bare command, extra words, GM body and not-on-screen speakers still hold",
          [x["text"] for x in got] == ["Hackworth stop", "stop", "all guard me please", "all kill", "All Stop"]
          and staff_hints(got[3]) and staff_hints(got[4]), str([(x["text"], x["evidence"]) for x in got]))
    check("the pet commands are still in a later line's context",
          [c["text"] for c in got[0]["context"]] == live + ["Hackworth stop"], str(got[0]["context"]))


def test_shard_lines():
    print("== lines the shard speaks over a player are not a character speaking to us (juncture 532, 2026-10-07) ==")
    w = world()
    shard = [("*hiking to destination*", 946), ("*regens*", 946), ("*shield bash*", 946), ("*area taunt*", 946),
             ("*herds followers*", 2117), ("*You begin to feel pain throughout your body!*", 33),
             ("**PREVALIAN FORTRESS**", 68)]
    check("the live shard lines are shard lines", all(shard_line(t, h) for t, h in shard))
    for text, hue, why in (("*waves*", 0x2B2, "a typed emote in a player's own hue"),
                           ("hiking to destination", 946, "no asterisks"),
                           ("*herds followers*", 946 + 1, "a fixed line in another hue"),
                           ("**", 946, "asterisks only"), ("*hi there", 946, "not closed")):
        check(f"not a shard line: {why} ({text!r} hue {hue})", not shard_line(text, hue))
    g = SpeechGuard(now=lambda: 1000.0)
    events, times = [], []
    g.scan(w, events, times)
    events += [said(PLAYER, t, name="Unstabled", hue=h) for t, h in shard]
    times += [10.0 + i for i in range(len(shard))]
    check("scan: the shard lines hold nothing", g.scan(w, events, times) == [])
    events += [said(PLAYER, "*waves*", name="Unstabled", hue=0x2B2), said(STAFF, "*hiking to destination*", name="GM Kemp")]
    times += [30.0, 31.0]
    got = g.scan(w, events, times)
    check("scan: a typed emote and a staff-hinted speaker's shard line still hold; shard lines stay in context",
          [x["text"] for x in got] == ["*waves*", "*hiking to destination*"] and staff_hints(got[1])
          and "**PREVALIAN FORTRESS**" in [c["text"] for c in got[0]["context"]],
          str([(x["text"], x["evidence"]) for x in got]))


def test_sightings():
    print("== SpeechGuard.sightings: an invulnerable player in view is a staff hint without a word ==")
    now = [1000.0]
    g = SpeechGuard(now=lambda: now[0])
    w = world()
    skey, vkey = f"0x{STAFF:08X}", f"0x{VENDOR:08X}"
    staff = w["mobiles"].pop(skey)
    w["mobiles"][vkey].update(x=6, y=5)                   # a vendor next to us (1 tile)
    w["mobiles"][f"0x{ME:08X}"] = {"graphic": 0x190, "notoriety": 7, "flags": 0x20, "x": 5, "y": 5}
    check("nobody invulnerable with the player flag: nothing (the vendor at 1 tile, our own mobile, players)",
          g.sightings(w) == [], str(g.in_view))
    staff.update(x=9, y=5, z=0, hue=0x83EA, name="Kemp")
    w["mobiles"][skey] = staff
    w["items"] = {"0x40000A01": {"graphic": 0x204F, "layer": 0x16, "hue": 0x0481, "container": skey},
                  "0x40000A02": {"graphic": 0x1F03, "layer": 0x05, "container": skey},
                  "0x40000A03": {"graphic": 0x0EED, "amount": 5, "container": skey},       # no layer: not worn
                  "0x40000A04": {"graphic": 0x0F43, "layer": 0x01, "container": f"0x{PLAYER:08X}"}}
    got = g.sightings(w)
    s = got[0] if got else {}
    check("it comes into view: one sighting, first this session, with what it looks like",
          len(got) == 1 and s["serial"] == skey and s["first"] is True and s["type"] == "sighting"
          and s["text"] is None and (s["body"], s["hue"], s["notoriety"], s["flags"]) == ("0x03DB", 0x83EA, 7, "0x20")
          and (s["x"], s["y"], s["z"], s["name"]) == (9, 5, 0, "Kemp")
          and [(e["serial"], e["layer"], e["graphic"]) for e in s["worn"]]
          == [("0x40000A02", 0x05, 0x1F03), ("0x40000A01", 0x16, 0x204F)], str(got))
    check("its staff hints: the invulnerable player, the GM robe, then the GM body",
          staff_hints(s) == [INVULNERABLE_EVIDENCE, GM_ROBE_EVIDENCE, "GM body 0x03DB"], str(staff_hints(s)))
    check("the hold summary says it is in view", what(s).startswith("is in view (invulnerable player"), what(s))
    check("staying in view: reported once", g.sightings(w) == [])
    del w["mobiles"][skey]
    check("gone: nothing", g.sightings(w) == [])
    w["mobiles"][skey] = staff
    again = g.sightings(w)
    check("back in view (not cleared): reported again, not first", [(x["serial"], x["first"]) for x in again]
          == [(skey, False)], str(again))
    g.clear([skey])
    del w["mobiles"][skey]
    g.sightings(w)
    w["mobiles"][skey] = staff
    check("an all-clear covers it while it lasts", g.sightings(w) == [])
    del w["mobiles"][skey]
    g.sightings(w)
    now[0] += CLEAR_S + 1
    w["mobiles"][skey] = staff
    check("until it runs out", [x["serial"] for x in g.sightings(w)] == [skey])
    g2 = SpeechGuard()
    check("one already in view when the job starts counts", [x["serial"] for x in g2.sightings(w)] == [skey])


def test_staff_marks():
    print("== staff marks on sight, each alone: flag 0x10, label hue 0x0B, GM robe (Owyn, live 2026-12-13) ==")
    okey, pkey = "0x00002881", f"0x{PLAYER:08X}"
    robe = {"0x660F998C": {"graphic": 0x204F, "layer": 0x05, "hue": 0x0808, "container": okey}}

    def seen(mob, items=None, label_of_player=None, name="Vorn", label=None):
        w = world()
        del w["mobiles"][f"0x{STAFF:08X}"]
        w["mobiles"][f"0x{VENDOR:08X}"]["flags"] = 0x08               # yellow-bar NPC guard: invulnerable, no mark
        if label_of_player is not None:
            w["mobiles"][pkey]["label_hue"] = label_of_player
        w["mobiles"][okey] = {"graphic": 0x190, "hue": 0x83EA, "notoriety": 3, "x": 7, "y": 5, "name": name, **mob}
        w["items"] = items or {}
        w["labels"][okey] = name if label is None else label
        return w, SpeechGuard().sightings(w)

    w, got = seen({"flags": 0x38, "label_hue": 0x0B}, robe, name="Owyn")
    check("Owyn as sent (notoriety 3, flags 0x38, label hue 0x0B, robe 0x204F): one sighting with marks + known name",
          [x["serial"] for x in got] == [okey] and staff_hints(got[0])
          == [IGNORE_MOBILES_EVIDENCE, STAFF_HUE_EVIDENCE, GM_ROBE_EVIDENCE, f"{KNOWN_STAFF_HINT} (Owyn)"], str(got))
    check("... and his speech carries them too",
          staff_hints(speaker(w, said(0x2881, "GOOD LUCK EVERYONE!", name="Owyn")))
          == [IGNORE_MOBILES_EVIDENCE, STAFF_HUE_EVIDENCE, GM_ROBE_EVIDENCE, f"{KNOWN_STAFF_HINT} (Owyn)"])
    for mob, items, hint, why in (({"flags": 0x30}, None, IGNORE_MOBILES_EVIDENCE, "flag 0x10"),
                                  ({"flags": 0x20, "label_hue": 0x0B}, None, STAFF_HUE_EVIDENCE, "label hue 0x0B"),
                                  ({"flags": 0x20}, robe, GM_ROBE_EVIDENCE, "the GM robe worn"),
                                  ({"flags": 0x20, "graphic": 0x3DB}, None, "GM body 0x03DB", "GM body 0x03DB")):
        w, got = seen(mob, items)
        check(f"{why} alone: a sighting with that one hint, and the hold summary names it",
              [staff_hints(x) for x in got] == [[hint]] and what(got[0]) == f"is in view ({hint})", str(got))
    for staff_name in ("Secretman", "Secret man", "Owyn", "Luthius"):
        _, got = seen({"flags": 0x20, "notoriety": 1}, name=staff_name)
        check(f"known staff name {staff_name!r} alone (plain blue player): caught on sight",
              len(got) == 1 and staff_hints(got[0]) == [f"{KNOWN_STAFF_HINT} ({staff_name})"], str(got))
    _, got = seen({"flags": 0x28, "label_hue": 0x59}, label_of_player=0x59)
    check("no mark: a blessed player (0x08) in the innocent hue, a yellow-bar guard, a blue player: nothing",
          got == [], str(got))
    _, got = seen({"flags": 0x20}, {"0x660F998C": {"graphic": 0x204F, "hue": 0x0808, "container": okey}})
    check("a GM robe in the pack (no layer) is no mark", got == [], str(got))


def test_afk_check_speech():
    print("== AFK-check speech and known staff speech (Secretman, hidden or unmarked GMs) ==")
    w = world()
    positives = (
        "Could you both spin around for me at the same time please",
        "spin clockwise please",
        "spin counterclockwise",
        "what script are you using?",
        "which razor script are u running?",
        "how are you moving?",
        "how do you move between trees?",
        "what do you want to do with your gold?",
        "what are you going to do with all that gold?",
        "are you afk?",
        "u there?",
        "please respond",
    )
    for line in positives:
        who = speaker(w, said(PLAYER, line, name="Kanbalt"))
        check(f"AFK check caught on unmarked player: {line!r}",
              afk_check(line) is not None and staff_check_speech(who)
              and any(e.startswith(AFK_CHECK_HINT) for e in staff_hints(who)), str(who))
    for line in ("sup", "room", "in a guild?", "SAFE DAN", "what are you up to?", "selling 1000 iron ingots, pst"):
        who = speaker(w, said(PLAYER, line, name="Kanbalt"))
        check(f"ordinary player line ignored by staff_check_speech: {line!r}",
              afk_check(line) is None and not staff_check_speech(who), str(who))
    hidden_secret = speaker(w, said(0x00001234, "hello", name="Secretman"))
    check("hidden Secretman saying plain 'hello': staff_check_speech fires via known staff name",
          staff_check_speech(hidden_secret) and f"{KNOWN_STAFF_HINT} (Secretman)" in staff_hints(hidden_secret),
          str(hidden_secret))
    hidden_plain = speaker(w, said(0x00001234, "what are you up to?", name="Ann"))
    check("hidden unknown speaker saying ordinary text: not staff_check_speech (no false alarms)",
          not staff_check_speech(hidden_plain), str(hidden_plain))


if __name__ == "__main__":
    test_speaker()
    test_scan()
    test_context()
    test_staff()
    test_pet_commands()
    test_shard_lines()
    test_sightings()
    test_staff_marks()
    test_afk_check_speech()
    print("ALL PASS" if not FAILURES else f"FAILED: {len(FAILURES)}: {FAILURES}")
    sys.exit(1 if FAILURES else 0)
