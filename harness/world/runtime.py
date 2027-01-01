"""WorldRuntime: dispatch framed packets into the StateStore + event queue.

feed_packet(direction, payload) is the single entry point. Packets with no
registered handler are counted in `unhandled` (visibility into coverage gaps)
and otherwise ignored; truncated/corrupt packets increment `parse_failures`
and are dropped — neither is ever fatal.

C2S is a first-class input: walk requests are held as pending and move the
player only when the server confirms them (0x22; a walk in a new direction only
turns), entity queries feed the census (salience), and the login-time
self-status query establishes the player's serial (see _adopt_self_serial).

Identity: 0x1B LoginConfirm names the player serial (the C2S login-burst
query adopts it earlier in replay order; a disagreeing 0x1B is counted in
`anomalies`). 0x20 MobileUpdate and 0x77 MobileMove carry ANY mobile (the
client's handlers look non-self serials up in the mobile table), so they
update self only when the serial matches and otherwise upsert a mobile.

Pruning (docs/WORLDMODEL.md "Pruning"): `state.mobiles` holds only what the
stock client still has. Mobiles leave on 0x1D, on a death (0xFF sub 0xDEAD,
0xAF), beyond the 0xC8 view range from self (World.ProcessDeletes: run on
0xFF sub 5 and whenever self's position changes) and on a facet change;
each lands in `state.last_seen` (kept LAST_SEEN_S; a town NPC also in
`state.npcs`, kept for the session) and emits `prune`. Packets without a
position update only mobiles the model still has.
"""
import collections
import re
import time

from . import parsers
from .state import _PLAYER_FLAG, SHOT_KEEP_S, StateStore, GumpState

# direction constants
C2S = "c2s"
S2C = "s2c"

# UO direction deltas: 0=N 1=NE 2=E 3=SE 4=S 5=SW 6=W 7=NW
_DELTAS = ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1))
PENDING_WALKS_MAX = 64  # unconfirmed walk requests kept for confirm matching
CORPSES_MAX = 1000      # corpse serials remembered for one `mobile_death` per corpse
# the server's line under a pet's click label ("(bonded)" etc., type 0 hue 946): RunUO
# BaseCreature.OnSingleClick; 681 bonded / 573 tame / 116 summoned in the store by 2026-10-03
PET_TAGS = {"(tame)": "tame", "(bonded)": "bonded", "(summoned)": "summoned"}
# Outlands title lines under a player's click label (type 0): an active faction member's tag
# ("Elite Mercenary [Cambria]", or the bare "Cambria" when no title) in the faction's hue
# (357 lines in the store by 2026-10-06, each faction one hue; wiki.uooutlands.com/Factions:
# only "Participate in Factions" members show it), and the guild tag "[Officer, LoK]" / "[LoK]".
FACTION_HUES = {"Cambria": 50, "Andaria": 2603, "Terran": 2127, "Prevalia": 38}
_FACTION_TAG = re.compile(r"(?:^|\s)\[(Cambria|Andaria|Terran|Prevalia)\]$|^(Cambria|Andaria|Terran|Prevalia)$")
_GUILD_TAG = re.compile(r"^\[(?:[^\[\]/]*, )?([^\[\],/]+)\]$")
SYSTEM_HUE = 946                      # plain server text ("[3/5 ...]" slot lines, a "Prevalia" sign)
MOBILE_SERIAL_MAX = 0x3FFFFFFF
# Location effects (0xC0 type 2) and sounds (0x54) within this many tiles of self become events:
# a trapped pouch in our pack going off plays its sound on our tile and its five explosions on the
# tiles around it (live 2026-10-04, session 20261004_113229; RunUO TrapableContainer MagicTrap)
NEAR_SELF = 2
EFFECT_AT_LOCATION = 2
EFFECT_MOVING = 0
EFFECT_LIGHTNING = 1
EFFECT_FIXED = 3
# damage spells fixed on their victim alone: flamestrike's column, explosion's burst (a lightning bolt is its own type)
STRIKE_GRAPHICS = frozenset((0x3709, 0x36B0, 0x36BD))
# Moving effects from a location to a location (0xC0 type 0, no source or target) ending within this many tiles of self
# become events: a combustive zoa's scorch wind-up, aimed at (its tile +1, +1) 3-4 s before it lands on everyone within 3
# of that tile (docs/NOTES.md "Tidal Tomb: the combustive zoas' spells"); a blightwalker's gore, on the tile it bursts on
# 2.1-3.0 s later, blighting everyone within 1 (docs/NOTES.md "The Ossuary: the blightwalker's disease (2026-12-15)")
WINDUP_R = 5
# A player's spin: turns in place, each within SPIN_GAP_S of the last, that come to a full turn (SPIN_OCTANTS) with
# SPIN_SHARE of all their turning one way. Two turns at least that aren't about-faces: an about-face has no direction,
# and a player flipping back and forth isn't spinning. Measured over the 60 newest captures to 2026-12-28 (the client
# turns every 100 ms, 1-4 octants at a time, so a mouse spin is seen in ~0.3 s): docs/NOTES.md "Players' spins"
SPIN_GAP_S = 0.6
SPIN_OCTANTS = 8
SPIN_SHARE = 0.75


def title_tags(text: str, hue: int | None) -> dict:
    """{"faction": name} or {"guild": abbreviation} from one title line, else {}."""
    m = _FACTION_TAG.search(text or "")
    if m:
        name = m.group(1) or m.group(2)
        return {"faction": name} if FACTION_HUES[name] == hue else {}
    m = _GUILD_TAG.match(text or "")
    return {"guild": m.group(1).strip()} if m and hue != SYSTEM_HUE else {}


def damage_amount(ev: dict) -> int | None:
    """Positive damage magnitude from either a `damage` event (V13 0xFF sub 0x25 / classic 0x0B)
    or a pre-V13 `speech_heard` '-N' overhead number. Returns None for heals and non-damage."""
    kind = ev.get("ev")
    if kind == "damage":
        amt = ev.get("amount")
        return int(amt) if amt is not None and int(amt) > 0 else None
    if kind == "speech_heard":
        text = ev.get("text") or ""
        if len(text) >= 2 and text[0] == "-" and text[1:].isdigit():
            amt = int(text[1:])
            return amt if amt > 0 else None
    return None


def heal_amount(ev: dict) -> int | None:
    """Positive healing magnitude from either a V13 `heal` event (0xFF sub 0x25 kind in {8,14,15})
    or a pre-V13 `speech_heard` '+N' overhead number."""
    kind = ev.get("ev")
    if kind == "heal":
        amt = ev.get("amount")
        return int(amt) if amt is not None and int(amt) > 0 else None
    if kind == "speech_heard":
        text = ev.get("text") or ""
        if len(text) >= 2 and text[0] == "+" and text[1:].isdigit():
            amt = int(text[1:])
            return amt if amt > 0 else None
    return None


class WorldRuntime:
    def __init__(self, clock=time.time):
        self.clock = clock               # wall time of the packet being fed (replay: the row's t)
        self.state = StateStore()
        self.events: list[dict] = []
        self.packet_counts = collections.Counter()   # (direction, pid) -> n
        self.unhandled = collections.Counter()       # ids with no handler
        self.dialect_unhandled = collections.Counter()  # (direction, subId)
        self.parse_failures = 0
        self.anomalies = collections.Counter()
        # walk requests awaiting the server's 0x22 confirm: [(seq, direction)]
        self.pending_walks: list[tuple[int, int]] = []
        # corpses already reported by `mobile_death` (0xDEAD repeats per corpse)
        self.corpses: collections.OrderedDict[int, None] = collections.OrderedDict()
        # players turning in place: serial -> [last turn's t, net octants (+ clockwise), all octants, turns that
        # aren't about-faces, the spin was reported] (_note_turn)
        self.turning: dict[int, list] = {}
        # most recently double-clicked serial (for identifying which dockmaster opened 0xC3F338D5)
        self._last_dclick: int | None = None
        # A ship's turn is a 0x1D for the multi and, as the very next S2C packet, a 0xF3 with the multi of its new
        # facing: all 449 turns in captures 20261230_173243 to 20261230_233551 (48 of them our ship's, most of them
        # under way), the two <= 1 ms apart. A ship that left the server's range and came back is re-sent after
        # other packets (16 times there, 0.12 to 145 s later), a docked or sunk one never. So the `state.boats` entry
        # of a ship the packet being applied deletes waits in `deleted_boat`, (serial, entry), and is in `turned_boat`
        # for the next packet alone (feed_packet): one entry at most, whatever the clock
        self.deleted_boat: tuple[int, dict] | None = None
        self.turned_boat: tuple[int, dict] | None = None

    def drain_events(self):
        out, self.events = self.events, []
        return out

    def _emit(self, ev, **fields):
        self.events.append({"ev": ev, **fields})

    def prune(self):
        """World.ProcessDeletes from self's server position (needs both)."""
        s = self.state.self
        if s.serial is None or not s.position_absolute:
            return
        for serial in self.state.prune_range(s.x, s.y, s.map):
            self._emit("prune", serial=serial, why="range")

    def remove_dead(self, serial):
        """A mobile died. The stock 0xAF handler re-keys the dead mobile to
        serial | 0x80000000, so its serial stops resolving: it leaves `mobiles`
        (last_seen why "dead")."""
        if serial == self.state.self.serial:
            return
        if self.state.remove_mobile(serial, "dead", self.state.self.map) is not None:
            self._emit("prune", serial=serial, why="dead")
        else:
            self.state.npcs.pop(serial, None)
            if serial in self.state.last_seen:   # it left the view earlier, then died
                e = self.state.last_seen[serial]
                if e["why"] != "dead":
                    e.update(why="dead", dead_t=self.state.now)

    def mobile_death(self, serial, corpse, name, notoriety=None):
        """Outlands 0xFF sub 0xDEAD: a corpse's data (owner serial, notoriety,
        corpse name). It follows 0xAF + 0x1D when a mobile dies in view, and
        comes alone whenever a corpse is (re)sent or its notoriety changes, e.g.
        on walking up to a mobile that died out of view (live 20261001_214649).
        The latest notoriety is kept on the corpse item (`notoriety`; 1 = blue:
        someone else's kill, opening it is refused; 3 = grey: ours to loot,
        captures 20261003_*). The owner is dead either way; one `mobile_death`
        per corpse, with the notoriety it first came with. The owner's serial is kept on the corpse item
        (`owner`): our own corpse comes with one naming us, "the remains of Logan Wolf" (live
        20261014_221341 22:17:57.76 and each time it came back into view), and no `mobile_death`."""
        it = self.state.items.get(corpse)
        if it is not None:   # 0xDEAD came after the corpse item in all 1435 of 20261003_*
            it.notoriety = notoriety
            it.owner = serial
        if serial == self.state.self.serial:
            return
        m = self.state.mobiles.get(serial)
        if m is None or not m.dead:
            self.remove_dead(serial)
        # else a bonded pet's ghost: live 20261014_221341 22:35:53.2 GraveRobber's 0xAF, then the server
        # re-sent it (0x20, 0xA1 0, 0xBF sub 0x19 dead) before this 0xDEAD; removing it here dropped the
        # dead flag, and the next 0x77 brought it back as a live pet of unknown hits
        if corpse in self.corpses:
            return
        self.corpses[corpse] = None
        if len(self.corpses) > CORPSES_MAX:
            self.corpses.popitem(last=False)
        self._emit("mobile_death", serial=serial, corpse=corpse, name=name, notoriety=notoriety)

    def _adopt_self_serial(self, serial):
        """The client's login burst queries its own serial before anything
        else (both captures: 09/34/98 on 0x00094375 straight after char
        select; the same serial appears as the clicked serial in the C2S
        target response). The first queried serial is therefore self."""
        if self.state.self.serial is None:
            self.state.self.serial = serial

    # ------------------------------------------------------------------
    def feed_packet(self, direction, payload):
        if not payload:
            self.parse_failures += 1
            return
        pid = payload[0]
        self.packet_counts[(direction, pid)] += 1
        if direction == S2C:
            self.turned_boat, self.deleted_boat = self.deleted_boat, None
        handler = (_C2S_HANDLERS if direction == C2S
                   else _S2C_HANDLERS).get(pid)
        if handler is None:
            self.unhandled[(direction, pid)] += 1
            return
        try:
            fields = parsers.parse_packet(direction, payload)
        except parsers.PacketIncomplete:
            self.parse_failures += 1
            return
        if fields is None:  # no parser for a registered id — defensive
            self.parse_failures += 1
            return
        if direction == S2C:
            self.state.now = self.clock()
            self.state.expire_last_seen()
        handler(self, fields)


# ---------------------------------------------------------------------------
# S2C handlers
# ---------------------------------------------------------------------------

def _h_damage(rt, f):
    rt._emit("damage", serial=f["serial"], amount=f["amount"])


def _h_confirm_walk(rt, f):
    """S2C 0x22: the server accepted walk `seq`. Apply it to self: a walk in a
    new direction only turns, otherwise it moves one tile. Pending walks sent
    before the confirmed one got no confirm, so the server rejected them:
    they are dropped without moving self."""
    s = rt.state.self
    noto = f["notoriety"] & 0xBF
    if noto == 0 or noto > 7:
        noto = 1
    s.notoriety = noto
    moved = False
    idx = next((i for i, (seq, _) in enumerate(rt.pending_walks) if seq == f["seq"]), None)
    if idx is not None:
        direction = rt.pending_walks[idx][1]
        del rt.pending_walks[:idx + 1]
        if s.direction != direction:
            s.direction = direction
        else:
            dx, dy = _DELTAS[direction]
            s.x += dx
            s.y += dy
            s.position_changes += 1
            moved = True
    rt._emit("walk_confirm", seq=f["seq"], notoriety=noto, x=s.x, y=s.y,
             direction=s.direction, moved=moved)
    if moved:
        rt.prune()


def _h_deny_walk(rt, f):
    """S2C 0x21: walk rejected; snap to the server position. The server resets
    its walker, so walks still pending will not be confirmed."""
    s = rt.state.self
    s.x, s.y, s.z = f["x"], f["y"], f["z"]
    s.direction = f["dir"] & 7
    s.position_absolute = True
    rt.pending_walks.clear()
    rt._emit("walk_deny", seq=f["seq"], x=s.x, y=s.y, z=s.z,
             direction=s.direction)
    rt.prune()


def _route_vitals(rt, serial, **vitals):
    if rt.state.self.serial == serial:
        for k, v in vitals.items():
            setattr(rt.state.self, k, v)
    else:
        rt.state.update_mobile(serial, **vitals)


def _h_mobile_attributes(rt, f):
    _route_vitals(rt, f["serial"], hits_max=f["hits_max"], hits=f["hits"],
                  mana_max=f["mana_max"], mana=f["mana"],
                  stam_max=f["stam_max"], stam=f["stam"])


def _h_swing(rt, f):
    """0x2F: `attacker` swings at `defender`. The latest swing per attacker the
    client has (or self) is kept in state.swings."""
    a = f["attacker"]
    if a == rt.state.self.serial or rt.state.update_mobile(a) is not None:
        rt.state.swings[a] = {"defender": f["defender"], "t": rt.state.now}
    rt._emit("swing", attacker=a, defender=f["defender"])


def _stat_handler(cur_attr, max_attr):
    def h(rt, f):
        _route_vitals(rt, f["serial"],
                      **{cur_attr: f["current"], max_attr: f["max"]})
    return h


def _h_warmode(rt, f):
    rt.state.self.warmode = f["flag"] != 0


def _set_self_position(s, f):
    s.x, s.y, s.z = f["x"], f["y"], f["z"]
    s.direction = f["dir"] & 7
    s.position_absolute = True


def _note_turn(rt, f):
    """Before a mobile's new position and facing are stored: a player's turn in place, and `spin {serial, direction}`
    once when they come to a full turn (SPIN_OCTANTS). A step, a pause or a turn back past where it began starts over."""
    s, now = f["serial"], rt.state.now
    m = rt.state.mobiles.get(s)
    if m is None or now is None or not (m.flags or 0) & _PLAYER_FLAG or (m.x, m.y) != (f["x"], f["y"]):
        rt.turning.pop(s, None)
        return
    k = ((f["dir"] & 7) - m.direction) % 8 if m.direction is not None else 0
    if k == 0:
        return
    e = rt.turning.get(s)
    if e is None or now - e[0] > SPIN_GAP_S:
        e = rt.turning[s] = [now, 0, 0, 0, False]
    about = k == 4
    k = (4 if e[1] >= 0 else -4) if about else k - 8 if k > 4 else k
    if e[1] * k < 0 and abs(k) >= abs(e[1]):
        e[1:] = [0, 0, 0, False]
    e[0] = now
    e[1] += k
    e[2] += abs(k)
    e[3] += not about
    if not e[4] and e[3] >= 2 and abs(e[1]) >= max(SPIN_OCTANTS, SPIN_SHARE * e[2]):
        e[4] = True
        rt._emit("spin", serial=s, direction="cw" if e[1] > 0 else "ccw")


def _h_update_player(rt, f):
    """0x20: self when the serial matches, otherwise a nearby mobile. For self
    it carries the body: a change to or from a ghost body emits `death` /
    `resurrect` (ClassicUO Mobile.IsDead)."""
    s = rt.state.self
    if s.serial == f["serial"]:
        was_dead = s.dead if s.body is not None else None
        _set_self_position(s, f)
        s.stats["graphic"] = f["graphic"]
        s.stats["hue"] = f["hue"]
        s.stats["flags"] = f["flags"]
        s.notoriety = f["notoriety"]
        if was_dead is not None and was_dead != s.dead:
            rt._emit("resurrect" if was_dead else "death", body=s.body, x=s.x, y=s.y, z=s.z)
        rt.prune()
        return
    _note_turn(rt, f)
    rt.state.upsert_mobile(f["serial"], graphic=f["graphic"], hue=f["hue"],
                           flags=f["flags"], notoriety=f["notoriety"],
                           x=f["x"], y=f["y"], z=f["z"],
                           direction=f["dir"] & 7)


def _h_mobile_move(rt, f):
    """0x77: position/direction update for self or a nearby mobile."""
    s = rt.state.self
    if s.serial == f["serial"]:
        _set_self_position(s, f)
        rt.prune()
    else:
        _note_turn(rt, f)
        rt.state.upsert_mobile(f["serial"], x=f["x"], y=f["y"], z=f["z"],
                               direction=f["dir"] & 7)


def _h_mobile_equip(rt, f):
    """0x78: a mobile's equipment list (items parented to the mobile)."""
    if rt.state.self.serial != f["serial"]:
        rt.state.upsert_mobile(f["serial"])
    for e in f["equipment"]:
        rt.state.upsert_item(e["serial"], graphic=e["graphic"],
                             layer=e["layer"], hue=e["hue"], v12=e["v12"],
                             container=f["serial"])
        rt.state.note_worn(e["serial"], e["layer"], f["serial"])


def _h_talk(rt, f):
    """0x1C / 0xAE: speech or system text heard by the client. Type 6 is a
    click label (the server's answer to 0x09, e.g. "Len the banker"); the
    latest one per entity is kept in state.labels. A pet's "(tame)" /
    "(bonded)" / "(summoned)" line sets Mobile.pet; a player's faction or guild
    tag line (title_tags) sets its `faction` / `guild` (ours on state.self)."""
    if f["type"] == 6 and f["serial"] not in (0, 0xFFFFFFFF):
        rt.state.labels[f["serial"]] = f["text"]
        rt.state.update_mobile(f["serial"], label_hue=f["hue"])
    elif f["text"] in PET_TAGS:
        rt.state.update_mobile(f["serial"], pet=PET_TAGS[f["text"]])
    elif f["type"] == 0 and 0 < f["serial"] <= MOBILE_SERIAL_MAX and (tags := title_tags(f["text"], f["hue"])):
        if f["serial"] == rt.state.self.serial:
            for k, v in tags.items():
                setattr(rt.state.self, k, v)
        else:
            rt.state.update_mobile(f["serial"], **tags)
    rt.state.tracking.on_text(f["serial"], f["text"], rt.state.self.serial)
    rt._emit("speech_heard", serial=f["serial"], name=f["name"],
             type=f["type"], hue=f["hue"], text=f["text"], body=f.get("graphic"))


def _h_cliloc(rt, f):
    """0xC1 / 0xCC: cliloc message. Consumers match on the number; the text is
    rendered on demand from Cliloc.enu (uo/cliloc.py)."""
    rt._emit("cliloc", serial=f["serial"], name=f["name"], type=f["type"],
             hue=f["hue"], cliloc=f["cliloc"], args=f["args"],
             affix=f["affix"], affix_flags=f["affix_flags"])


def _h_update_name(rt, f):
    rt.state.apply_names([{"serial": f["serial"], "name": f["name"]}])


def _h_character_list(rt, f):
    rt.state.characters = [n for n in f["names"] if n]
    rt._emit("character_list", names=rt.state.characters)


def _h_update_item_sa(rt, f):
    it = rt.state.upsert_item(
        f["serial"], graphic=f["graphic"], amount=f["amount"] or 1,
        x=f["x"], y=f["y"], z=f["z"], dir=f["dir"], hue=f["hue"],
        flags=f["flags"], container=None, data_type=f["data_type"],
        v11=f["v11"])
    # A tracked ship's multi, re-sent or re-created by a turn (WorldRuntime.turned_boat): the multi graphic's low
    # 2 bits are its facing (N/E/S/W)
    if f["data_type"] == 2 and f["z"] == -5:
        bser = f["serial"]
        prev = rt.state.boats.get(bser)
        if prev is None and rt.turned_boat is not None and rt.turned_boat[0] == bser:
            prev = rt.turned_boat[1]
        if prev is not None:
            rt.state.boats[bser] = {
                "facing": (f["graphic"] & 3) * 2,
                "moving": 0,
                "speed": 0,
                "x": f["x"],
                "y": f["y"],
                "z": f["z"],
                "t": rt.state.now,
                "passengers": list(prev.get("passengers") or ()),
            }
    rt._emit("item_seen", serial=it.serial, graphic=it.graphic,
             container=None)


def _h_equip_item(rt, f):
    rt.state.update_mobile(f["parent"])
    it = rt.state.upsert_item(f["item"], graphic=f["graphic"],
                              layer=f["layer"], container=f["parent"],
                              hue=f["hue"])
    rt.state.note_worn(f["item"], f["layer"], f["parent"])
    rt._emit("item_seen", serial=it.serial, graphic=it.graphic,
             container=f["parent"])


def _h_delete(rt, f):
    boat = rt.state.boats.get(f["serial"])
    if boat is not None:
        rt.deleted_boat = (f["serial"], boat)
    rt.state.delete(f["serial"])
    rt.state.status_requested.discard(f["serial"])
    rt._emit("delete", serial=f["serial"])


def _h_open_container(rt, f):
    rt.state.containers.add(f["serial"])
    rt._emit("container_open", serial=f["serial"], gump_id=f["gump_id"])


def _h_contained_item(rt, f):
    it = rt.state.upsert_item(
        f["serial"], graphic=f["graphic"], amount=max(f["amount"], 1),
        x=f["x"], y=f["y"], grid=f["grid"], container=f["container"],
        hue=f["hue"], v12=f["v12"])
    rt._emit("item_seen", serial=it.serial, graphic=it.graphic,
             container=f["container"])


def _h_container_content(rt, f):
    """0x3C: items of one or more containers. The client clears the first
    container and re-adds the items in packet order (ClassicUO
    UpdateContainedItems / AddItemToContainer), so that order is the
    container's display order, which e.g. a vendor's 0x74 price list refers to.
    The event carries it per container: [[container, [serials...]], ...]."""
    order = {}
    for rec in f["items"]:
        rt.state.upsert_item(
            rec["serial"], graphic=rec["graphic"], amount=rec["amount"],
            x=rec["x"], y=rec["y"], grid=rec["grid"],
            container=rec["container"], hue=rec["hue"], v11=rec["v11"],
            v12=rec["v12"])
        order.setdefault(rec["container"], []).append(rec["serial"])
    rt._emit("container_content", count=len(f["items"]), containers=[[c, s] for c, s in order.items()])


def _h_target_cursor(rt, f):
    """S2C 0x6C, or since V13 0xFF sub 0x19. A cursor is up only while cursor_type < 3; type 3 is the
    server cancelling it (ClassicUO TargetManager.SetTargeting:
    IsTargeting = cursorType < TargetType.Cancel)."""
    t = rt.state.target
    t.active, t.target_type = f["cursor_type"] < 3, f["target_type"]
    t.cursor_id, t.cursor_type = f["cursor_id"], f["cursor_type"]
    rt._emit("target", target_type=t.target_type, cursor_id=t.cursor_id,
             cursor_type=t.cursor_type, active=t.active)


def _h_animation(rt, f):
    rt._emit("animation", serial=f["serial"], action=f["action"],
             frames=f["frames"], repeat=f["repeat"],
             backward=f["backward"], repeat_flag=f["repeat_flag"],
             delay=f["delay"])


def _near_self(rt, x, y, r: int = NEAR_SELF) -> bool:
    s = rt.state.self
    return (s.serial is not None and s.position_absolute
            and max(abs(x - s.x), abs(y - s.y)) <= r)


def _h_effect(rt, f):
    """S2C 0xC0: a graphic effect. The ones with self as source or target (type 0 moving,
    1 lightning, 3 fixed on a mobile; graphic 0 is a cast start), location effects
    (type 2, source and target 0) within NEAR_SELF tiles of us, and moving ones from a
    location to a location (type 0, source and target 0) ending within WINDUP_R of us
    become an `effect` event: the threat checks read a spell landing on us from the first
    (harness/threats.py spell_on_us), the pouch alarm an explosion around us from the
    second (harness/pouch.py), the hunt a combustive zoa's scorch wind-up and a blightwalker's
    gore from the third (harness/tamer.py Team.spray_watch, GROUND_MARKS). Everyone else's
    effects are noise."""
    me = rt.state.self.serial
    if me is None:
        return
    _note_shot(rt, f, me)
    located = f["source"] == 0 and f["target"] == 0
    if me not in (f["source"], f["target"]) and not (
            located and f["type"] == EFFECT_AT_LOCATION and _near_self(rt, f["x"], f["y"])) and not (
            located and f["type"] == EFFECT_MOVING and _near_self(rt, f["tx"], f["ty"], WINDUP_R)):
        return
    rt._emit("effect", type=f["type"], source=f["source"], target=f["target"],
             graphic=f["graphic"], x=f["x"], y=f["y"], z=f["z"],
             tx=f["tx"], ty=f["ty"], tz=f["tz"], hue=f["hue"])


def _note_shot(rt, f, me):
    """Others' ranged attacks (State.shots, casts, struck; HuntLoop.ally_fight reads whose fight a monster is): a moving
    effect from one mobile to another (an arrow 0xF42, a bolt 0x1BFE, a fireball 0x36D4: 265 player -> monster shots in
    capture 20261221_081633), a cast start (graphic 0 on the caster alone) and a spell fixed on a mobile (on the victim
    alone: lightning, flamestrike). Not ours (self is an event above)."""
    src, tgt, now = f["source"], f["target"], rt.state.now
    if not src or not tgt or me in (src, tgt) or now is None:
        return
    if src != tgt and f["type"] == EFFECT_MOVING:
        if src in rt.state.mobiles and tgt in rt.state.mobiles:
            shots = rt.state.shots.setdefault(tgt, {})
            shots[src] = now
            for a in [a for a, t in shots.items() if now - t > SHOT_KEEP_S]:
                del shots[a]
    elif src == tgt:
        if f["graphic"] == 0:
            rt.state.casts[src] = now
        elif (f["type"] == EFFECT_LIGHTNING or f["graphic"] in STRIKE_GRAPHICS) and tgt in rt.state.mobiles:
            rt.state.struck[tgt] = now


def _h_sound(rt, f):
    """S2C 0x54: a sound played at a location. Only sounds within NEAR_SELF tiles of us
    become a `sound {sound, x, y, z}` event (harness/pouch.py: a trapped pouch going off
    in our pack plays 0x0307 on our tile); the rest are noise."""
    if _near_self(rt, f["x"], f["y"]):
        rt._emit("sound", sound=f["sound"], x=f["x"], y=f["y"], z=f["z"])


def _h_login_confirm(rt, f):
    s = rt.state.self
    if s.serial is None:
        s.serial = f["serial"]
    elif s.serial != f["serial"]:
        rt.anomalies["login_confirm_mismatch"] += 1
        return
    _set_self_position(s, f)
    s.stats["graphic"] = f["graphic"]
    rt.prune()
    rt._emit("login_confirm", serial=s.serial)


def _h_character_status(rt, f):
    s = rt.state.self
    if s.serial == f["serial"]:
        if f["name"]:
            s.name = f["name"]
        s.hits, s.hits_max = f["hits"], f["hits_max"]
        for k, v in f.items():
            # str/dex/int go to stats (exported); SelfState has no fields for them, so the
            # old setattr kept them out of every snapshot
            if k in ("stam", "stam_max", "mana", "mana_max", "gold", "weight"):
                setattr(s, k, v)
            elif k not in ("serial", "name", "hits", "hits_max", "renamable",
                           "type"):
                s.stats[k] = v
    else:
        rt.state.update_mobile(f["serial"], name=f["name"] or None,
                               hits=f["hits"], hits_max=f["hits_max"])


def _h_skills(rt, f):
    s = rt.state.self
    if f["type"] == 0xFE:
        s.skill_names = [n["name"] for n in f["names"]]
    else:
        for sk in f["skills"]:
            s.skills[sk["id"]] = {k: v for k, v in sk.items() if k != "id"}


def _h_world_item(rt, f):
    fields = {k: f[k] for k in ("graphic", "amount", "x", "y", "z", "dir",
                                "hue", "flags") if k in f}
    it = rt.state.upsert_item(f["serial"], container=None, data_type=f.get("subtype", 0), **fields)
    rt._emit("item_seen", serial=it.serial, graphic=it.graphic,
             container=None)


def _h_corpse_equipment(rt, f):
    for e in f["equipment"]:
        rt.state.upsert_item(e["serial"], container=f["corpse"],
                             layer=e["layer"])


def _h_healthbar(rt, f):
    """0x16/0x17 health-bar flags: type 1 = poisoned. Outlands sends them for the player too
    (session_20261003_170434: `17000c0020f1270001000105` then `...0100` for self 0x0020F127),
    so self's lands in state.self.poisoned; anyone else's on the mobile."""
    if f["serial"] == rt.state.self.serial:
        for e in f["entries"]:
            if e["type"] == 1:
                rt.state.self.poisoned = bool(e["enabled"])
    m = rt.state.update_mobile(f["serial"])
    if m is None:
        return
    for e in f["entries"]:
        if e["type"] == 1:  # hits-bar poisoned flag (doc §2)
            m.poisoned = bool(e["enabled"])


def _h_display_death(rt, f):
    """0xAF: a mobile died in view (0x1D and 0xFF sub 0xDEAD follow; the
    latter emits `mobile_death`)."""
    rt.remove_dead(f["serial"])


def _h_death_screen(rt, f):
    """0x2C DeathScreen (RunUO DeathStatus): consumed, deliberately no event or
    state. The server's Mobile.OnDeath sends action 0, then the ghost body
    (the self 0x20 that emits `death`), then action 2, all in one flush after
    the 0x11 with hits 0 (all 4 captured deaths, 2026-09-30 to 10-03: 0x2C 00
    is 1-2 packets and <1 ms before the ghost 0x20). It adds nothing the body
    change doesn't already give; the stock client answers each one with a C2S
    0x72 war-mode-off request (docs/WORLDMODEL.md)."""


def _h_boat_move(rt, f):
    """S2C 0xF6: move a boat multi and every mobile/item carried aboard it together.
    Updates all carried entities BEFORE pruning so neither the ship nor its crew/deck
    components get falsely dropped when self advances (docs/BOATING.md §2.1)."""
    bser = f["boat_serial"]
    rt.state.upsert_item(
        bser, x=f["x"], y=f["y"], z=f["z"], dir=f["facing_dir"],
        container=None, data_type=2)
    entities = f["entities"]
    rt.state.boats[bser] = {
        "facing": f["facing_dir"],
        "moving": f["moving_dir"],
        "speed": f["speed"],
        "x": f["x"],
        "y": f["y"],
        "z": f["z"],
        "t": rt.state.now,
        "passengers": [e["serial"] for e in entities],
    }
    s = rt.state.self
    self_moved = False
    for e in entities:
        es, ex, ey, ez = e["serial"], e["x"], e["y"], e["z"]
        if es == s.serial:
            s.x, s.y, s.z = ex, ey, ez
            s.position_absolute = True
            s.position_changes += 1
            self_moved = True
        elif es in rt.state.mobiles:
            rt.state.update_mobile(es, x=ex, y=ey, z=ez)
        elif es in rt.state.items:
            rt.state.upsert_item(es, x=ex, y=ey, z=ez, container=None)
    if self_moved:
        rt.prune()


def _h_view_range(rt, f):
    """0xC8: the client's view range; World.ProcessDeletes prunes beyond it."""
    rt.state.view_range = f["range"]
    rt.prune()


_DOCKMASTER_GUMP_ID = 0xC3F338D5


def _nearest_dockmaster(rt):
    """Best-matching dockmaster mobile within 22 tiles of self (preferring the last
    double-clicked serial if it is a dockmaster)."""
    s = rt.state.self
    if s.x is None or s.y is None:
        return None
    best = None
    best_rank = None
    for ser, m in rt.state.mobiles.items():
        if m.x is None or m.y is None:
            continue
        dist = max(abs(m.x - s.x), abs(m.y - s.y))
        if dist > 22:
            continue
        lbl = rt.state.labels.get(ser) or m.name or ""
        if "dockmaster" not in lbl.lower():
            continue
        rank = (0 if ser == rt._last_dclick else 1, dist)
        if best_rank is None or rank < best_rank:
            best_rank = rank
            best = (ser, lbl, m)
    return best


def _gump_open(rt, f):
    g = GumpState(serial=f["serial"], gump_id=f["gump_id"], x=f["x"],
                  y=f["y"], layout=f["layout"], lines=f["lines"], open=True,
                  compressed=bool(f.get("compressed")))
    rt.state.open_gump(g)
    rt._emit("gump_open", serial=g.serial, gump_id=g.gump_id, x=g.x, y=g.y,
             layout=g.layout, lines=g.lines)
    if g.gump_id == _DOCKMASTER_GUMP_ID:
        hit = _nearest_dockmaster(rt)
        if hit is not None:
            ser, lbl, m = hit
            rt._emit("dockmaster_used", serial=ser, name=lbl, x=m.x, y=m.y,
                     z=m.z, facet=rt.state.self.map or 0)


def _h_open_menu(rt, f):
    """0x7C item/question menu (Tracking categories on classic servers). The
    menu is reported as an event; answering it (C2S 0x7D) is not built."""
    rt._emit("menu", serial=f["serial"], menu_id=f["menu_id"], title=f["title"],
             gray=f["gray"], entries=f["entries"])


def _h_quest_arrow(rt, f):
    """0xBA quest arrow on/off (display 0 = remove)."""
    rt._emit("quest_arrow", display=bool(f["display"]), x=f["x"], y=f["y"],
             serial=f["serial"])


# ---------------------------------------------------------------------------
# 0xFF dialect sub-dispatch
# ---------------------------------------------------------------------------

def _d_s2c(rt, f):
    sub = f["sub"]
    if sub == 0:
        rt.state.protocol_version = f["version"]
        rt._emit("dialect_handshake", version=f["version"],
                 flag1=f["flag1"], flag2=f["flag2"])
    elif sub == 3:
        # the server's millisecond clock against ours: buff timer ends are on it
        rt.state.server_time = {"ms": f["timestamp"], "t": rt.state.now}
        rt._emit("keepalive", direction=S2C, timestamp=f["timestamp"])
    elif sub == 8:
        buffs = rt.state.buffs.setdefault(f["serial"], {})
        buffs[f["icon_id"]] = {k: v for k, v in f.items()
                               if k not in ("sub", "serial")}
        rt._emit("buff_update", serial=f["serial"], icon_id=f["icon_id"],
                 title=f["title"])
    elif sub == 9:
        rt.state.buffs.get(f["serial"], {}).pop(f["buff_id"], None)
        rt._emit("buff_remove", serial=f["serial"], buff_id=f["buff_id"])
    elif sub == 5:
        rt.prune()   # World.ProcessDeletes (decompiled/process_deletes.c)
    elif sub == 0x15:
        rt.state.apply_names(f["entries"])
        rt._emit("names", count=len(f["entries"]), entries=f["entries"])
    elif sub == 0xDEAD:
        rt.mobile_death(f["serial"], f["corpse"], f["name"], f["notoriety"])
    elif sub == 0x1A and f.get("mode") == 0:
        rt.state.tracking.on_arrow_set(f)
        rt._emit("quest_arrow_set", **{k: f[k] for k in (
            "arrow_id", "type", "v16", "serial", "x", "y", "z", "text")})
    elif sub == 0x1A and f.get("mode") == 1:
        rt.state.tracking.on_arrow_cancel(f["arrow_id"])
        rt._emit("quest_arrow_cancel", arrow_id=f["arrow_id"])
    elif sub == 0x1A and f.get("mode") == 2:
        rt.state.tracking.on_arrow_cancel()
        rt._emit("quest_arrow_clear")
    elif sub == 0x19:
        _h_target_cursor(rt, f)
    elif sub == 0x24:
        rt.state.action_delay = {"kind": f["kind"], "delay_ms": f["delay_ms"], "t": rt.state.now}
        rt._emit("action_delay", kind=f["kind"], delay_ms=f["delay_ms"])
    elif sub == 0x25:
        kind_id = f["kind"]
        kind_name = parsers.DAMAGE_NUMBER_KINDS.get(kind_id, kind_id)
        ev_name = "heal" if kind_id in parsers.HEALING_NUMBER_KINDS else "damage"
        rt._emit(ev_name, serial=f["serial"], amount=f["amount"],
                 kind=kind_name, kind_id=kind_id, flags=f["flags"],
                 source=f["source"] or None)
    else:
        rt.dialect_unhandled[(S2C, sub)] += 1


def _d_c2s(rt, f):
    sub = f["sub"]
    if sub == 3:
        rt._emit("keepalive", direction=C2S)
    elif sub == 4:
        rt._emit("spell_cast", spell_id=f["spell_id"], flag=f["flag"])
    elif sub == 9:
        rt.state.census.add(f["serial"], "0xff09")
        rt._emit("item_query", serial=f["serial"])
    else:
        rt.dialect_unhandled[(C2S, sub)] += 1


def _h_dialect_s2c(rt, f):
    _d_s2c(rt, f)


def _h_dialect_c2s(rt, f):
    _d_c2s(rt, f)


# ---------------------------------------------------------------------------
# C2S handlers
# ---------------------------------------------------------------------------

def _h_walk(rt, f):
    """C2S 0x02: a walk REQUEST. Self does not move yet: the walk is recorded
    as pending and applied when the server confirms its seq (_h_confirm_walk),
    the same rule as the proxy's MoveAuthority (docs/MOVEMENT.md)."""
    s = rt.state.self
    direction = f["dir"] & 7
    rt.pending_walks.append((f["seq"], direction))
    if len(rt.pending_walks) > PENDING_WALKS_MAX:
        del rt.pending_walks[0]
    s.walk_seq = f["seq"]
    rt._emit("walk", dir=direction, run=bool(f["dir"] & 0x80), seq=f["seq"],
             x=s.x, y=s.y, moved=False)


def _h_dclick(rt, f):
    rt._last_dclick = f["serial"]
    rt._emit("dclick", serial=f["serial"])


def _query_handler(pid):
    def h(rt, f):
        rt._adopt_self_serial(f["serial"])
        rt.state.census.add(f["serial"], f"0x{pid:02x}")
        if pid == 0x34 and f.get("type") == 4:
            # ClassicUO RequestMobileStatus: HitsRequest Pending -> Received; the client
            # won't send another 0x34 for it until a close-status (bf 000c) resets it
            rt.state.status_requested.add(f["serial"])
        rt._emit("query", serial=f["serial"], kind=pid)
    return h


def _h_char_select(rt, f):
    rt.state.self.name = f["name"]
    rt._emit("char_select", name=f["name"])


def _h_login(rt, f):
    rt.state.self.account = f["account"]
    rt._emit("login", account=f["account"])


def _h_speech(rt, f):
    extra = {"origin": f["origin"]} if "origin" in f else {}
    rt._emit("speech", type=f["type"], hue=f["hue"], font=f["font"],
             lang=f["lang"], text=f["text"], **extra)


def _h_gump_response(rt, f):
    """C2S 0xB1: the client (or agent) answered a gump, which closes it (the
    stock client disposes the gump when it sends the response)."""
    g = rt.state.gumps.get((f["serial"], f["gump_id"]))
    if g is not None:
        g.responses += 1
        g.open = False
        rt.state.forget_closed_gumps()
    rt._emit("gump_response", serial=f["serial"], gump_id=f["gump_id"],
             button_id=f["button_id"], switches=f["switches"],
             texts=f["texts"])


def _h_target_response(rt, f):
    rt.state.target.active = False
    rt._emit("target_response", serial=f["serial"], cursor_id=f["cursor_id"],
             target_type=f["target_type"], x=f["x"], y=f["y"], z=f["z"],
             graphic=f["graphic"])


def _h_lift(rt, f):
    rt._emit("lift", serial=f["serial"], amount=f["amount"])


def _h_lift_reject(rt, f):
    """S2C 0x27: the server refused a 0x07 lift (V13 includes the rejected item serial);
    the item goes back where it was (0x25 follows)."""
    extra = {"serial": f["serial"]} if "serial" in f else {}
    rt._emit("lift_reject", reason=f["reason"], **extra)


def _h_drop(rt, f):
    rt._emit("drop", serial=f["serial"], x=f["x"], y=f["y"], z=f["z"],
             grid=f["grid"], container=f["container"])


def _h_equip_request(rt, f):
    rt._emit("equip_request", serial=f["serial"], layer=f["layer"],
             container=f["container"])


def _h_buy_list(rt, f):
    rt._emit("buy_list", container=f["container"], items=f["items"])


def _h_buy_request(rt, f):
    rt._emit("buy", vendor=f["vendor"], items=f["items"])


def _h_text_command(rt, f):
    rt._emit("command", type=f["type"], text=f["text"])


def _extended_handler(direction):
    """0xBF: context menu subs become events; other subs are counted as
    unhandled 0xBF (as before this parser existed)."""
    def h(rt, f):
        sub = f["sub"]
        if sub == 0x14 and direction == S2C:
            rt._emit("popup", serial=f["serial"], entries=f["entries"])
        elif sub == 0x08 and direction == S2C and "map" in f:
            # ClassicUO World.MapIndex: a different facet clears every mobile but
            # self and every item self doesn't carry (EnterWorld sets 0 first)
            prev = rt.state.self.map if rt.state.self.map is not None else 0
            rt.state.self.map = f["map"]
            if f["map"] != prev:
                for serial in rt.state.clear_facet(prev):
                    rt._emit("prune", serial=serial, why="facet")
            rt._emit("map_change", map=f["map"])
        elif sub == 0x04 and direction == S2C and "gump_id" in f:
            closed = 0
            for g in rt.state.gumps.values():
                if g.gump_id == f["gump_id"] and g.open:
                    g.open = False
                    closed += 1
            rt.state.forget_closed_gumps()
            rt._emit("gump_close", gump_id=f["gump_id"], button=f["button"], closed=closed, by="server")
        elif sub == 0x13 and direction == C2S:
            rt._emit("popup_request", serial=f["serial"])
        elif sub == 0x15 and direction == C2S:
            rt._emit("popup_select", serial=f["serial"], index=f["index"])
        elif sub == 0x0C and direction == C2S and "serial" in f:
            rt.state.status_requested.discard(f["serial"])   # SendCloseStatus: HitsRequest -> None
        elif sub == 0x19 and direction == S2C and "dead" in f:
            rt.state.update_mobile(f["serial"], dead=f["dead"] or None)
            rt._emit("pet_status", serial=f["serial"], dead=f["dead"])
        else:
            rt.unhandled[(direction, 0xBF)] += 1
    return h


_S2C_HANDLERS = {
    0x0B: _h_damage,
    0x22: _h_confirm_walk,
    0x21: _h_deny_walk,
    0x2D: _h_mobile_attributes,
    0x2F: _h_swing,
    0xA1: _stat_handler("hits", "hits_max"),
    0xA2: _stat_handler("mana", "mana_max"),
    0xA3: _stat_handler("stam", "stam_max"),
    0x72: _h_warmode,
    0x20: _h_update_player,
    0xF3: _h_update_item_sa,
    0x2E: _h_equip_item,
    0x1D: _h_delete,
    0x24: _h_open_container,
    0x25: _h_contained_item,
    0x27: _h_lift_reject,
    0x3C: _h_container_content,
    0x6C: _h_target_cursor,
    0x6E: _h_animation,
    0xC0: _h_effect,
    0x54: _h_sound,
    0x1B: _h_login_confirm,
    0x11: _h_character_status,
    0x3A: _h_skills,
    0x1A: _h_world_item,
    0x89: _h_corpse_equipment,
    0x16: _h_healthbar,
    0x17: _h_healthbar,
    0xB0: _gump_open,
    0xDD: _gump_open,
    0xFF: _h_dialect_s2c,
    0x77: _h_mobile_move,
    0x78: _h_mobile_equip,
    0x1C: _h_talk,
    0xAE: _h_talk,
    0x98: _h_update_name,
    0xA9: _h_character_list,
    0xC1: _h_cliloc,
    0xCC: _h_cliloc,
    0x74: _h_buy_list,
    0xBF: _extended_handler(S2C),
    0x7C: _h_open_menu,
    0xBA: _h_quest_arrow,
    0xAF: _h_display_death,
    0x2C: _h_death_screen,
    0xC8: _h_view_range,
    0xF6: _h_boat_move,
}

_C2S_HANDLERS = {
    0x02: _h_walk,
    0x03: _h_speech,
    0x06: _h_dclick,
    0x09: _query_handler(0x09),
    0x34: _query_handler(0x34),
    0x98: _query_handler(0x98),
    0x5D: _h_char_select,
    0x91: _h_login,
    0xAD: _h_speech,
    0xB1: _h_gump_response,
    0x6C: _h_target_response,
    0x07: _h_lift,
    0x08: _h_drop,
    0x13: _h_equip_request,
    0x3B: _h_buy_request,
    0x12: _h_text_command,
    0xBF: _extended_handler(C2S),
    0xFF: _h_dialect_c2s,
}
