"""Speech guard for automated harvest jobs (user request 2026-10-01).

When a character speaks near us during a harvest job, the job stops acting and
hands control to the overseer (a `speech_nearby` juncture). It acts again only
after the all-clear (the overseer acks the juncture), or the overseer stops it
and talks to the speaker (a GM, say). Only harvest jobs use it: walking through
town with the overseer, people talk all the time (PLAN.md, 2026-09-29).

What counts as "a character speaking" (measured on the 27 captures, 2026-10-01):
- speech types say/emote/focus/whisper/yell (0, 2, 7, 8, 9). Click labels (6),
  system text (1), spell words (10) and guild/alliance chat (13, 14) don't.
- not the server (serial 0 / 0xFFFFFFFF), not us, not an item (serial
  >= 0x40000000: tool uses, "Emptying"), not a bare number (damage numbers
  over mobs, "-57").
- not a click echo: Outlands answers a 0x09 click on a player with type-0
  lines (title "Viceroy", guild tag "[Veteran, J4F]") 0.04-0.06 s later
  (all 66 in the captures); real speech came 19-235 s after any click. A line
  within CLICK_ECHO_S of a click on its speaker is ignored.
- the speaker isn't an NPC or a creature: the player flag 0x20 (threats.py
  heuristic) always counts as a character, even at notoriety 7 (staff may be
  invulnerable [INFERENCE]); without it, notoriety 7, a "Name the <title>" label,
  a creature-style name ("an andarian footman", notoriety 1-3: threats.identify)
  or a non-human body (pets: "(bonded)") is an NPC or a creature.
- a speaker the client doesn't have (hidden or out of view) counts: a hidden
  GM speaks without a body on screen [INFERENCE].
- not a tamer's pet command (`pet_command`): at the New Player Dungeon tamers
  say "all guard me", "All Kill" all the time (junctures 52/56/57/58/60,
  2026-10-02). Such a line still goes into `context`; one from a speaker with
  staff hints still counts.
- not a line the shard speaks over a player (`shard_line`, 2026-10-07): status
  lines wrapped in asterisks in the system hue 946 ("*hiking to destination*",
  "*regens*", "*inspired*", "*shield bash*", "*area taunt*", "*charges*"), a few
  fixed ones in other hues ("*herds followers*", the poison stages), and "**…**"
  region banners. 23 of the first 76 holds were such lines (juncture 532 held
  24 s on "*hiking to destination*"). Typed emotes come in the player's own hue
  ("*flips through the pages of her book*" 25) and still count; so do plain
  lines in hue 946, which NPCs and title echoes use too. Like pet commands they
  stay in `context`, and a speaker with staff hints still counts.

Every line is also judged by Laya (triage.py) from the recent speech around
it (`context`); a likely attendance check is a staff hint.

Staff on sight (docs/PLAN.md "Staff alarm on an invulnerable player in view"):
each of these staff marks (`staff_marks`) is a staff hint without a word said,
and each one alone raises the alarm:
- an "invulnerable player", notoriety 7 with the player flag 0x20. Across
  every capture to 2026-10-04 notoriety 7 never carried 0x20 (2,607 sightings:
  NPCs, vendors, player vendors, criers) and the flag was on every player
  (docs/research/THREATS.md §1.1). Notoriety 7 without the flag (vendors,
  NPCs) stays ignored.
- flag 0x10 (ClassicUO IgnoreMobiles), a click label in hue 0x0B (ServUO's
  staff name hue), a worn GM robe (graphic 0x204F). All three were on Owyn,
  the first staff member seen live (2026-12-13, notoriety 3, not 7), and on no
  other mobile in 345 captures (83.8M S2C packets) to 2026-12-14 (docs/NOTES.md
  "What staff look like to the client"; user decision 2026-12-14).
`SpeechGuard.sightings` reports each marked mobile coming into view, shaped
like a speaker (type "sighting", no text), so the runners hold and alarm
through the speech-hold path.
"""
from __future__ import annotations

import re
import time
from collections import deque

import threats

SPEECH_TYPES = {0: "say", 2: "emote", 7: "focus", 8: "whisper", 9: "yell"}
CLICK_ECHO_S = 1.0
CLEAR_S = 15 * 60.0          # an all-clear covers that speaker this long
RECENT_N = 6                 # lines of context kept for a speaker's line (triage.py)
RECENT_S = 120.0
ITEM_SERIAL_MIN = 0x40000000
_NUMBER = re.compile(r"^\s*[-+]?\d+\s*$")
# names staff are often given on UO shards [INFERENCE: Owyn, the one Outlands staff member seen, had a plain name]
_STAFF_NAME = re.compile(r"\b(gm|game ?master|seer|counselor|admin|staff|developer|dev)\b", re.I)
STAFF_BODIES = threats.STAFF_BODIES
# GM AFK-check questions and instructions (user 2026-12-27: Secretman asks what script you use, how you move,
# what you want to do with your gold, and asks players to spin clockwise/counterclockwise; plus standard
# attendance checks). Measured over 4.77M captured speech_heard rows in harness.db: 1 hit ("you there?").
_AFK_CHECK = re.compile(
    r"\b("
    r"afk\s*check|"
    r"(?:are\s+you|r\s+u|are\s+u|u|you)\s+(?:afk|there|here|alive|awake|macroing|botting|a\s+bot"
    r"|at\s+(?:your|the)\s+(?:kb|keyboard|pc|computer))|"
    r"at\s+(?:your|the)\s+(?:kb|keyboard|pc|computer)|"
    r"please\s+(?:respond|reply|answer|spin)|"
    r"(?:what|which)\s+(?:razor\s+)?(?:script|macro)s?|"
    r"(?:script|macro)s?\s+(?:are\s+|do\s+)?(?:you|u|you're|ur)\s+(?:using|running|use|run)|"
    r"(?:using|running)\s+(?:a|any|what|which)\s+(?:razor\s+)?(?:script|macro)|"
    r"how\s+(?:are\s+)?(?:you|u)\s+(?:moving|walking|getting\s+around)|"
    r"how\s+do\s+(?:you|u)\s+(?:move|walk|get\s+around)|"
    r"(?:do|doing|(?:want|wanna|plan|planning|going|gonna)\s+to\s+do)\s+with\s+(?:all\s+)?"
    r"(?:your|ur|the|that|this)\s+gold|"
    r"saving\s+(?:your\s+|ur\s+|the\s+)?gold\s+for|"
    r"what(?:'s|\s+is)\s+(?:all\s+)?(?:the|your|ur|that)\s+gold\s+for|"
    r"spin\s+(?:around|for\s+me|clockwise|counter[- ]?clockwise|ccw|cw|in\s+a\s+circle|your\s+char\w*)|"
    r"(?:can|could|would)\s+(?:you|u)\s+(?:\w+\s+){0,2}spin|"
    r"do\s+a\s+(?:spin|360)|"
    r"clockwise|counter[- ]?clockwise|"
    r"turn\s+(?:in\s+a\s+circle|around\s+for\s+me|360)|"
    r"say\s+the\s+word|"
    r"this\s+is\s+(?:a\s+)?(?:gm|staff|admin)"
    r")\b",
    re.I,
)


def afk_check(text: str) -> str | None:
    """The matched GM AFK-check question or instruction in `text`, else None."""
    m = _AFK_CHECK.search(text or "")
    return m.group(0) if m else None
# a server-spawned mobile's name: a lowercase article ("an andarian captain"; threats._CREATURE ignores case)
_SPAWN_NAME = re.compile(r"^(a|an) ")

# Pet command words: the English pet keywords of speech.mul (0x155-0x170, read
# 2026-10-02: come drop fetch get bring follow friend guard kill attack patrol
# report stop "follow me" release transfer stay; "all guard me"), plus unfriend.
PET_COMMANDS = frozenset({
    "kill", "attack", "guard", "guard me", "follow", "follow me", "come", "stop", "stay", "drop",
    "patrol", "release", "transfer", "friend", "unfriend", "fetch", "get", "bring", "report"})
_TRAILING = re.compile(r"[\s.!?,;:]+$")
# The shard's own lines over a mobile (speech_heard type 0, measured in the memory store 2026-10-07):
# asterisk-wrapped in the system hue, a few fixed ones in other hues, region banners in BANNER_HUE
SYSTEM_HUE = 0x3B2
BANNER_HUE = 68
SHARD_LINES = frozenset({(2117, "*herds followers*"), (33, "*You begin to feel pain throughout your body!*"),
                         (33, "*You feel a bit nauseous*"), (33, "*begins to spasm uncontrollably*")})


def shard_line(text: str, hue) -> bool:
    """`text` (in `hue`) is a line the shard speaks over a mobile, not one a player typed: wrapped in
    asterisks and in SYSTEM_HUE, a "**…**" banner in BANNER_HUE, or one of SHARD_LINES."""
    t = (text or "").strip()
    if len(t) < 3 or not (t.startswith("*") and t.endswith("*")):
        return False
    if hue == SYSTEM_HUE:
        return True
    if hue == BANNER_HUE and t.startswith("**") and t.endswith("**"):
        return True
    return (hue, t) in SHARD_LINES


def pet_command(text: str, world: dict) -> bool:
    """`text` is a whole pet command: "all <command>", or "<name> <command>"
    where <name> is one word, the first word of the name of a non-human mobile
    on screen (a pet), and not a word of our own name ("Hackworth stop" is
    someone talking to us). Case-insensitive, trailing punctuation ignored; a
    bare command ("stop") or any extra word ("all stop please") is not one."""
    words = _TRAILING.sub("", text.strip()).lower().split()
    if len(words) < 2 or " ".join(words[1:]) not in PET_COMMANDS:
        return False
    slot = words[0]
    if slot == "all":
        return True
    if slot in (world["self"].get("name") or "").lower().split():
        return False
    labels = world.get("labels") or {}
    for key, mob in world["mobiles"].items():
        if mob.get("graphic") in threats.HUMAN_BODIES:
            continue
        for name in (mob.get("name"), labels.get(key)):
            if name and name.split()[0].lower() == slot:
                return True
    return False


def _serial(v) -> int:
    return int(v, 16) if isinstance(v, str) else int(v)


def is_character(mob: dict, label: str | None, robe: bool = False) -> bool:
    """A player character, not an NPC or a creature: the player flag 0x20, a staff
    mark (threats.staff_marked; `robe`: it wears a GM robe), or a
    human body with no NPC evidence: not notoriety 7, and not what
    threats.identify calls an NPC or a monster (a "Name the <title>" label, or a
    creature-style name, "an andarian footman", at notoriety 1-3: spawned
    soldiers whose battle barks held a lumber job five times, live 2026-10-06)."""
    if (mob.get("flags") or 0) & threats.FLAG_PLAYER_HINT or threats.staff_marked(mob, robe, label):
        return True
    if mob.get("notoriety") == 7 or mob.get("graphic") not in threats.HUMAN_BODIES:
        return False
    kind, player, _ = threats.identify(mob, label)
    return player is not False and kind != "monster"


def speaker(world: dict, ev: dict, t: float | None = None) -> dict | None:
    """Who is speaking, when `ev` (a world `speech_heard` event, heard at `t`: its envelope time) is a
    character speaking near us; else None."""
    if ev.get("ev") != "speech_heard" or ev.get("type") not in SPEECH_TYPES:
        return None
    s = ev.get("serial")
    if s is None:
        return None
    s = _serial(s)
    me = world["self"].get("serial")
    if s in (0, 0xFFFFFFFF) or s >= ITEM_SERIAL_MIN or (me is not None and s == _serial(me)):
        return None
    text = ev.get("text") or ""
    if not text.strip() or _NUMBER.match(text):
        return None
    key = f"0x{s:08X}"
    mob = world["mobiles"].get(key)
    gone = (world.get("last_seen") or {}).get(key) or (world.get("npcs") or {}).get(key)
    if (mob is None and gone is not None and t is not None and gone.get("why") in ("range", "facet", "delete")
            and (gone.get("t") or 0) >= t):
        # in view when it spoke: the client dropped it afterwards, because we moved off (live 2026-11-11 22:31:07,
        # mining-20261111-222430-cd52: a player's "All Kill" during our recall away, pruned at the landing 1.5 s
        # later, read as "not on screen" and so a staff hint that also beat the pet-command rule) or the server deleted
        # it (live 2026-11-12 21:04:01, mining-20261112-210357-b8fc: a blue player's Hike emote "*hiking to
        # destination*" by Dan's house, deleted 1 s later as the hike sent him away; a staff alarm). Judged as it was:
        # one deleted before its line (a GM gone hidden) still counts as not on screen
        mob = gone
    label = (world.get("labels") or {}).get(key)
    robe = mob is not None and key in threats.robed(world)
    info = {"serial": key, "name": ev.get("name") or None, "label": label, "text": text,
            "type": SPEECH_TYPES[ev["type"]], "hue": ev.get("hue"), "on_screen": mob is not None}
    if mob is None:
        # gone from the world by the time we look (live 2026-10-06 15:13, witcher_265: "an andarian captain"
        # barked "*charges*" and was deleted 1 s later): the speech header's own body and name still tell
        body = ev.get("body")
        if (body is not None and body not in threats.HUMAN_BODIES) or _SPAWN_NAME.match(info["name"] or ""):
            return None
        # one the client had and dropped since (world last_seen: left the view, deleted, died in the last 30 s; npcs:
        # a town NPC dropped this session) is judged as it was
        # (live 2026-11-10 20:12:39, mining-20261110-200529-985e: the Time Quest Hub NPC "Lazric of Grere's Fighters"
        # spoke in view, the server deleted him 25 s later and the runner's scan 6 s after that raised the staff
        # alarm); a character seen before still counts as not on screen (a GM gone hidden is deleted from view)
        if gone is not None and not is_character(gone, label):
            return None
        info["evidence"] = ["not on screen (hidden or out of view)"]
    else:
        body, noto, flags = mob.get("graphic"), mob.get("notoriety"), mob.get("flags") or 0
        player = bool(flags & threats.FLAG_PLAYER_HINT)
        if not is_character(mob, label, robe):
            return None
        info.update(body=None if body is None else f"0x{body:04X}", notoriety=noto,
                    flags=f"0x{flags:02X}", x=mob.get("x"), y=mob.get("y"),
                    evidence=["player flag 0x20"] if player else ["human body, no npc evidence"])
    info["evidence"] += staff_marks(mob or {"graphic": ev.get("body")}, robe, label, info["name"])
    if _STAFF_NAME.search(f"{info['name'] or ''} {label or ''}"):
        info["evidence"].append("staff-like name")
    if hit := afk_check(text):
        info["evidence"].append(f"{AFK_CHECK_HINT} ({hit!r})")
    return info


INVULNERABLE_HINT = "invulnerable player"
INVULNERABLE_EVIDENCE = f"{INVULNERABLE_HINT} (notoriety 7 + player flag 0x20)"
IGNORE_MOBILES_EVIDENCE = "ignore-mobiles flag 0x10"
STAFF_HUE_EVIDENCE = "staff name hue 0x0B"
GM_ROBE_EVIDENCE = "GM robe 0x204F"
KNOWN_STAFF_HINT = "known staff name"
AFK_CHECK_HINT = "AFK check"
STAFF_HINTS = ("GM body", "staff-like name", KNOWN_STAFF_HINT, AFK_CHECK_HINT, "not on screen",
               "attendance check", INVULNERABLE_HINT, IGNORE_MOBILES_EVIDENCE, STAFF_HUE_EVIDENCE,
               GM_ROBE_EVIDENCE)
# Hints on a spoken line strong enough to raise the staff alarm & hold even without an on-sight sighting
# (excludes bare "not on screen" and generic "staff-like name", which caused false holds on passers-by).
SPEECH_CHECK_HINTS = (KNOWN_STAFF_HINT, AFK_CHECK_HINT, "GM body", INVULNERABLE_HINT,
                      IGNORE_MOBILES_EVIDENCE, STAFF_HUE_EVIDENCE, GM_ROBE_EVIDENCE)


def invulnerable_player(mob: dict) -> bool:
    """Notoriety 7 with the player flag 0x20: never an NPC, vendor or player
    vendor in our captures; a GM [INFERENCE] (module docstring)."""
    return mob.get("notoriety") == 7 and bool((mob.get("flags") or 0) & threats.FLAG_PLAYER_HINT)


def staff_marks(mob: dict, robe: bool, label: str | None = None, name: str | None = None) -> list[str]:
    """The staff marks on `mob` (`robe`: it wears a GM robe, threats.robed), each a
    reason for the staff alarm on its own: the invulnerable player, flag 0x10,
    the staff label hue 0x0B, the GM robe, a GM body, or a known Outlands staff name
    (threats.staff_marked: any of them)."""
    out = [INVULNERABLE_EVIDENCE] if invulnerable_player(mob) else []
    if (mob.get("flags") or 0) & threats.FLAG_IGNORE_MOBILES:
        out.append(IGNORE_MOBILES_EVIDENCE)
    if mob.get("label_hue") == threats.STAFF_LABEL_HUE:
        out.append(STAFF_HUE_EVIDENCE)
    if robe:
        out.append(GM_ROBE_EVIDENCE)
    body = mob.get("graphic")
    if body in STAFF_BODIES:
        out.append(f"GM body 0x{body:04X}")
    if known := threats.known_staff_name(mob, label, name):
        out.append(f"{KNOWN_STAFF_HINT} ({known})")
    return out


def worn(world: dict, key: str) -> list[dict]:
    """What the world model has on mobile `key` (items parented to it with a
    layer, from 0x78 / 0x2E), by layer."""
    s = _serial(key)
    out = [{"serial": k, "layer": it["layer"], "graphic": it.get("graphic"), "hue": it.get("hue"),
            "name": it.get("name")}
           for k, it in (world.get("items") or {}).items()
           if it.get("layer") is not None and it.get("container") is not None and _serial(it["container"]) == s]
    return sorted(out, key=lambda e: e["layer"])


def sighting(world: dict, key: str) -> dict:
    """A mobile in view with staff marks as a speaker-shaped entry (type
    "sighting", text None): what it looks like, for the staff_sighting record."""
    mob = world["mobiles"][key]
    label = (world.get("labels") or {}).get(key)
    name = mob.get("name") or (world.get("names") or {}).get(key)
    body, flags = mob.get("graphic"), mob.get("flags") or 0
    info = {"serial": key, "name": name, "label": label,
            "text": None, "type": "sighting", "hue": mob.get("hue"), "on_screen": True,
            "body": None if body is None else f"0x{body:04X}", "notoriety": mob.get("notoriety"),
            "flags": f"0x{flags:02X}", "x": mob.get("x"), "y": mob.get("y"), "z": mob.get("z"),
            "worn": worn(world, key),
            "evidence": (["player flag 0x20"] if flags & threats.FLAG_PLAYER_HINT else [])
            + staff_marks(mob, key in threats.robed(world), label, name)}
    if _STAFF_NAME.search(f"{info['name'] or ''} {label or ''}"):
        info["evidence"].append("staff-like name")
    return info


def what(who: dict) -> str:
    """What a held-for entry did: said its line, or came into view."""
    if who.get("type") == "sighting":
        return f"is in view ({', '.join(staff_hints(who))})"
    return f"said {who['text']!r}"


def staff_hints(who: dict) -> list[str]:
    """The evidence entries that suggest staff (a GM body, a staff-like name, a
    known Outlands staff name, an AFK-check question/spin request, a speaker not
    on screen, a line Laya scores as an attendance check, or the staff marks)."""
    return [e for e in who.get("evidence") or [] if e.startswith(STAFF_HINTS)]


def staff_check_speech(who: dict) -> bool:
    """True when a spoken line itself signals a staff check (known staff name,
    AFK-check question/spin request, GM body, or a staff mark), even if the
    speaker was hidden or not previously sighted."""
    return any(e.startswith(SPEECH_CHECK_HINTS) for e in who.get("evidence") or ())


class SpeechGuard:
    """Scans a runner's world events (agent_link.Link.events / .event_t) for
    characters speaking near us, and its world for mobiles with staff marks in view."""

    def __init__(self, now=time.time):
        self.upto = None             # first scan: what was said before the job started is history
        self.clicked = {}            # serial -> event time of the last 0x09 click on it
        self.cleared = {}            # serial key -> wall time until which it's all-clear
        self.recent = deque(maxlen=RECENT_N)  # {t, name, text}: character lines and ours, cleared or not
        self.names = {}              # serial key -> the name a character spoke under (triage.nearby)
        self.in_view = set()         # serial keys of the mobiles with staff marks in view at the last sightings()
        self.sighted = set()         # ... seen at all this session (each logged once: staff_sighting)
        self.now = now

    def scan(self, world: dict, events: list, times: list) -> list[dict]:
        """New speakers since the last scan (cleared ones left out). Each
        carries `context`: the recent lines up to and including its own."""
        if self.upto is None:
            self.upto = len(events)
            return []
        me = world["self"].get("serial")
        out = []
        for i in range(self.upto, len(events)):
            ev, t = events[i], times[i]
            if ev.get("ev") == "query" and ev.get("kind") == 0x09 and ev.get("serial") is not None:
                self.clicked[_serial(ev["serial"])] = t
                continue
            if t - self.clicked.get(_serial(ev["serial"]) if ev.get("serial") is not None else -1, -1e18) \
                    <= CLICK_ECHO_S:
                continue
            if (me is not None and ev.get("ev") == "speech_heard" and ev.get("type") in SPEECH_TYPES
                    and ev.get("serial") is not None and _serial(ev["serial"]) == _serial(me)
                    and (ev.get("text") or "").strip()):
                self.recent.append({"t": t, "name": world["self"].get("name") or "me", "text": ev["text"]})
                continue
            who = speaker(world, ev, t)
            if who is None:
                continue
            self.recent.append({"t": t, "name": who["label"] or who["name"] or who["serial"], "text": who["text"]})
            if who["name"]:
                self.names[who["serial"]] = who["name"]
            if self.cleared.get(who["serial"], 0) > self.now() and who["serial"] not in self.sighted:
                continue                 # an all-clear never silences staff sighted this session
            if (pet_command(who["text"], world) or shard_line(who["text"], who["hue"])) and not staff_hints(who):
                continue
            who["t"] = t
            who["context"] = [{"name": ln["name"], "text": ln["text"]} for ln in self.recent if t - ln["t"] <= RECENT_S]
            out.append(who)
        self.upto = len(events)
        return out

    def clear(self, serials):
        until = self.now() + CLEAR_S
        for s in serials:
            self.cleared[s] = until

    def sightings(self, world: dict) -> list[dict]:
        """Mobiles with staff marks that came into view since the last call (one
        already in view when the job starts counts), as `sighting` entries; one
        that stays in view is reported once, one cleared (clear()) is left out.
        Each carries `first`: True on its first sighting this session."""
        me = world["self"].get("serial")
        me = None if me is None else _serial(me)
        robes = threats.robed(world)
        labels = world.get("labels") or {}
        names = world.get("names") or {}
        now_in = {k for k, m in (world.get("mobiles") or {}).items()
                  if _serial(k) != me and staff_marks(m, k in robes, labels.get(k), names.get(k))}
        out = []
        for k in sorted(now_in - self.in_view):
            first = k not in self.sighted
            self.sighted.add(k)
            if not first and self.cleared.get(k, 0) > self.now():
                continue
            out.append({**sighting(world, k), "first": first})
        self.in_view = now_in
        return out
