"""Parity's live side names the damage on Logan as the simulator does (harness/sim/parity.py live_sources): the damage
review's reading of each number (damage_review.classify) mapped onto the simulator's `player_damage_by` keys, a
Winterlands gift trap's number by its line. Synthetic incidents, read by the damage review's own classify."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import damage_review as dr  # noqa: E402
from sim import parity  # noqa: E402
from sim.world import WL_BLEED_TEXT  # noqa: E402

FAILURES = []
OURS = {"Logan Wolf", "FlUOrencePugh", "ScarletUOhansson"}


def check(name, cond, extra=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {'' if cond else extra}")
    if not cond:
        FAILURES.append(name)


def inc(t, n, sc, hostiles=(), lines=(), melee=(), cues=()):
    return {"t": float(t), "n": n, "at": [10, 10], "hits": 50, "scenario": sc, "level": "1", "still_s": 1.0,
            "hostiles": [list(h) for h in hostiles], "cues": [dict(c) for c in cues], "lines": list(lines),
            "ground": None, "fx": [], "melee": list(melee), "shots": [], "casts": [], "ill": [], "timeline": []}


def dot(value, src):
    return {"icon": 21, "what": "bleed", "text": "Damage Every 3 Seconds", "value": float(value), "src": src}


def test_blood_trap():
    print("== Time Dungeon: a blood trap's bleed ticks are the simulator's 'blood trap', not the nearest elemental's "
          "nor 'unknown' ==")
    # live 2026-12-18 21:32:57-21:33:09 (capture 20261218_190918): the pulse 0x5683 on Logan put buff 21 (5 x 40) on
    # him; the 40 at 21:33:06.99 had no monster in war mode near ('unknown' before), the others an elemental's
    ele = "greater earth elemental"
    put = 997.94
    src = dr._dot_source(put + 0.1, (10, 10), [(put, "fx_me", None, (10, 10), (0x5683, 0))], [])
    incs = [inc(1000.95, 40, "time", hostiles=[(5, ele, True)]), inc(1006.99, 40, "time")]
    for i in incs:
        i["dot"] = dot(40, src)
    dr.classify(incs, lambda _sc: {"texts": {}, "owners": set()})
    nums = [(1000.95, 40, ele, False), (1006.99, 40, None, False)]
    got = parity.live_sources(nums, incs, OURS)
    check("both ticks 'blood trap' (80), none the elemental's or unknown", got == {"blood trap": 80}, str(got))
    check("without the review's reading: the nearest monster, else unknown",
          parity.live_sources(nums, [], OURS) == {ele: 40, "unknown": 40}, str(parity.live_sources(nums, [], OURS)))


def test_gift_trap_and_bleed():
    print("== Winterlands: a gift trap's number is 'gift trap', its bleed's ticks 'gift bleed', a monster's bleed "
          "'bleed' ==")
    # live 2026-12-19 13:28:24.51 (capture 20261219_115610): 'The gift is a trap!' over Logan, 'Shard fragments cause
    # you to bleed!', -27, buff 21; then -20 every 3 s, an enforcer 4 off in war mode
    enf = "winterlands enforcer"
    put = 2000.0
    src = dr._dot_source(put + 0.001, (10, 10), [(put, "line", WL_BLEED_TEXT, None, None)], [])
    hit = inc(put, 27, "winterlands", hostiles=[(4, enf, True)], lines=[WL_BLEED_TEXT])
    ticks = [inc(put + 3.0 * k, 20, "winterlands", hostiles=[(4, enf, True)]) for k in (1, 2, 3)]
    for i in ticks:
        i["dot"] = dot(20, src)
    # an enforcer's carve: its melee hit put a bleed on, ticking 6 s later with a wolfrider nearest
    carve = inc(2100.0, 30, "winterlands", hostiles=[(1, enf, True)], melee=[{"lead": 0.2, "kind": enf}])
    bleed = inc(2106.0, 8, "winterlands", hostiles=[(3, "winter wolfrider", True)])
    bleed["dot"] = dot(8, {"hit": 2100.0, "t": 2100.0})
    # a mirror ice's copies of a pet and of Logan hitting him (live 2026-12-20 22:17:03 'logan wolf: melee')
    copy = inc(2200.0, 9, "winterlands", hostiles=[(1, "fluorencepugh", True)],
               melee=[{"lead": 0.1, "kind": "fluorencepugh"}])
    logan = inc(2210.0, 7, "winterlands", hostiles=[(1, "logan wolf", True)], melee=[{"lead": 0.0, "kind": "logan wolf"}])
    # another player's trap beside him (live 2026-12-25 12:45:51.65): no line over him, its art, an enforcer 4 off
    other = inc(2300.0, 55, "winterlands", hostiles=[(4, enf, True)])
    other["marks"] = [["art_se", 0xAC09, 2929]]
    incs = [hit, *ticks, carve, bleed, copy, logan, other]
    dr.classify(incs, lambda _sc: {"texts": {}, "owners": set()})
    nums = [(put, 27, enf, True)] + [(i["t"], 20, enf, False) for i in ticks] + \
        [(2100.0, 30, enf, False), (2106.0, 8, "winter wolfrider", False), (2200.0, 9, None, False),
         (2210.0, 7, None, False), (2300.0, 55, enf, False)]
    got = parity.live_sources(nums, incs, OURS)
    want = {"gift trap": 82, "gift bleed": 60, enf: 30, "bleed": 8, "transfixed copy": 16}
    check("the simulator's keys: gift trap, gift bleed, the enforcer's hit, bleed, transfixed copy", got == want,
          str(got))


def test_torn_capture():
    print("== a capture the PC went down on (NULs after its last whole row: live 20261221_154232, 166 KB of them) keeps its "
          "last row's time, so its visits have their live damage ==")
    import tempfile
    rows = b"".join(b'{"dir": "s2c", "id": "0x73", "t": %d.5}\r\n' % (1000 + i) for i in range(3000))
    with tempfile.TemporaryDirectory() as d:
        for name, tail, want in (("whole", b"", 3999.5), ("nuls", b"\0" * 166297, 3999.5),
                                 ("torn", b'{"dir": "s2c", "id"' + b"\0" * 70000, 3999.5)):
            p = os.path.join(d, name)
            with open(p, "wb") as f:
                f.write(rows + tail)
            got = parity.last_row_t(p)
            check(f"{name}: the last whole row's time", got == want, str(got))
        p = os.path.join(d, "empty")
        with open(p, "wb") as f:
            f.write(b"\0" * 100)
        check("nothing but NULs: none", parity.last_row_t(p) is None)


def main():
    test_blood_trap()
    test_gift_trap_and_bleed()
    test_torn_capture()
    print("\n" + ("ALL PASS" if not FAILURES else f"FAILED: {FAILURES}"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
