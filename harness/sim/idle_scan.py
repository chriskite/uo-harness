"""Yellow-bar and named idle mobiles in the live captures: replay each capture and, for every mobile carrying flag
0x08 (ClassicUO Flags.YellowBar: blessed) or matching --types, whether it ever acted: names and click labels, bodies,
flags, notoriety, war mode, swings (0x2F), animations (0x6E), speech (its click lines, emotes), effects from it (0xC0),
health-bar entries (0x16/0x17), hits (0xA1), death (0xAF), deletes, its first and last tiles (docs/NOTES.md "Inferno:
the yellow-bar pack animals by level 1's gateway", the evidence behind threats.FLAG_YELLOW_BAR).

python harness/sim/idle_scan.py <tag> [<tag> ...] [--types REGEX]   -> logs/idle_scan/<tag>.json
"""
import json, os, re, sys, collections

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(REPO, "logs", "idle_scan")
sys.path.insert(0, os.path.join(REPO, "harness"))
from replay import timed_packets                      # noqa: E402
from world.runtime import WorldRuntime, S2C           # noqa: E402
from world import parsers                             # noqa: E402

TYPES = re.compile(r"llama|demolition ox", re.I)


def run(tag):
    base = os.path.join(REPO, "logs", f"session_{tag}")
    now = [None]
    rt = WorldRuntime(clock=lambda: now[0])
    st = rt.state
    mobs = {}

    def rec(s):
        m = st.mobiles.get(s)
        if m is None:
            return None
        r = mobs.get(s)
        if r is None:
            r = mobs[s] = {"serial": f"0x{s:08X}", "first_t": now[0], "names": [], "bodies": [], "flags": [],
                           "noto": [], "war": False, "swings": 0, "swung_at": collections.Counter(), "anims": collections.Counter(),
                           "speech": [], "effects": 0, "healthbar": [], "hits": [], "died": None, "deleted": 0,
                           "pos": [], "last_t": now[0], "pet": None}
        r["last_t"] = now[0]
        for k, v in (("names", m.name), ("names", st.labels.get(s)), ("bodies", m.graphic), ("flags", m.flags),
                     ("noto", m.notoriety)):
            if v is not None and v not in r[k]:
                r[k].append(v)
        if (m.flags or 0) & 0x40:
            r["war"] = True
        if m.pet:
            r["pet"] = m.pet
        p = (m.x, m.y)
        if m.x is not None and (not r["pos"] or r["pos"][-1][1:] != list(p)):
            r["pos"].append([round(now[0], 1), *p])
        return r

    for t, d, src, p in timed_packets(base):
        now[0] = t
        rt.feed_packet(d, p)
        if d != S2C:
            continue
        pid = p[0]
        try:
            f = parsers.parse_packet(S2C, p) if pid in (0x2F, 0x6E, 0xC0, 0x16, 0x17, 0xAF, 0xA1, 0x1D, 0x1C, 0xAE) else None
        except Exception:
            f = None
        if pid in (0x20, 0x78, 0x77, 0x11, 0x98) and len(p) >= 7:
            s = int.from_bytes(p[1:5], "big") if pid not in (0x78, 0x11, 0x98) else int.from_bytes(p[3:7], "big")
            rec(s)
        if not f:
            continue
        if pid == 0x2F:
            r = rec(f["attacker"])
            if r:
                r["swings"] += 1
                r["swung_at"][f"0x{f['defender']:08X}"] += 1
        elif pid == 0x6E:
            r = rec(f["serial"])
            if r:
                r["anims"][f["action"]] += 1
        elif pid == 0xC0:
            r = rec(f["source"]) if f["source"] else None
            if r:
                r["effects"] += 1
        elif pid in (0x16, 0x17):
            r = rec(f["serial"])
            if r:
                for e in f["entries"]:
                    v = [e["type"], e["enabled"]]
                    if v not in r["healthbar"]:
                        r["healthbar"].append(v)
        elif pid == 0xAF:
            r = mobs.get(f["serial"])
            if r:
                r["died"] = t
        elif pid == 0x1D:
            r = mobs.get(f["serial"])
            if r:
                r["deleted"] += 1
        elif pid == 0xA1:
            r = rec(f["serial"])
            if r and (not r["hits"] or r["hits"][-1][1:] != [f["current"], f["max"]]):
                r["hits"].append([round(t, 1), f["current"], f["max"]])
        elif pid in (0x1C, 0xAE):
            r = rec(f["serial"]) if f["serial"] not in (0, 0xFFFFFFFF) else None
            if r and f["type"] != 6 and len(r["speech"]) < 20:
                r["speech"].append([round(t, 1), f["type"], f["text"]])
    out = {"tag": tag, "self": f"0x{st.self.serial:08X}" if st.self.serial else None, "mobs": {}}
    for s, r in mobs.items():
        name = " / ".join(str(n) for n in r["names"])
        hit = TYPES.search(name) or any(fl & 0x08 for fl in r["flags"] if fl is not None)
        if not hit or s == st.self.serial:
            continue
        r = dict(r, swung_at=dict(r["swung_at"]), anims=dict(r["anims"]), pos=r["pos"][:3] + r["pos"][-2:],
                 npos=len(r["pos"]), hits=r["hits"][:6])
        out["mobs"][r["serial"]] = r
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, f"{tag}.json"), "w") as fh:
        json.dump(out, fh, indent=1, default=str)


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--types" in args:
        i = args.index("--types")
        TYPES = re.compile(args[i + 1], re.I)
        del args[i:i + 2]
    for tag in args:
        run(tag)
        print("done", tag)
