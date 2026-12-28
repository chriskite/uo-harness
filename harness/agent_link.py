"""Shared plumbing for closed-loop agent runners (errand_bank.py, loop_lumber.py).

- Link: the proxy's control port (actions) + state port (movement truth, world
  model, events), with an event cursor. Actions refused by the agent gate
  while it is paused or on a scheduled break wait for it to reopen; a kill or
  an exhausted daily budget aborts.
- Mover: server-confirmed walking. On facets with map data (harness/uomap.py)
  it plans in 3D with the client's walkability rules (harness/pathfind.py);
  elsewhere (the blank rental-room facet) it falls back to 2D walk memory
  (harness/nav.py). Either way it learns blocked moves from server denies and
  replans. Doors: like the client's auto-open (PlayerMobile.TryOpenDoors) it
  sends the stock open-door request when it faces a door on the next tile,
  before stepping into it; a door that still denies the step gets one more
  request after a player's reaction time. Mobiles are not walls: UOO lets you
  shove through them with enough stamina (user, 2026-09-29), so a mobile's
  tile only costs extra; a denied shove blocks that tile for a while.
  Moongates are walkable: stepping onto one opens its gump (destinations, or the
  renounce-Young prompt) and nothing more. A gate the route only passes over is
  a stray: the Mover closes its gump like a player would (stock 0xB1, button 0).
"""
import collections
import json
import os
import socket
import time

import actions
import charsel
import guards
import nav
import pathfind
import uomap
import winterlands
from uo.gumps import parse_layout

HOST = "127.0.0.1"
GATE_WAIT = ("ERR agent paused", "ERR scheduled break")  # reopen on their own
GATE_POLL_S = 5.0
INTENT_TEXT_MAX = 200   # the proxy's limit on an intent's text (proxy.INTENT_TEXT_MAX); longer is refused, not shown
# Movement gates that clear on their own within seconds (pacing, a client resync's reply,
# an expired walk's grace period, the stock 5-unconfirmed-steps limit); a stall does not.
MOVE_GATE = "ERR walk gated:"
MOVE_GATE_WAIT_S = 10.0
# A walk's outcome: confirm or deny, else the proxy's CONFIRM_TIMEOUT_S (3 s) rejection.
OUTCOME_WAIT_S = 5.0
# Polling the outcome with light movement queries: the confirm takes ~57 ms (live 2026-10-02),
# and a mounted step is due 100 ms after the last one.
OUTCOME_POLL_S = 0.01
# A full state the last step ended with stands in for a new one this long (Mover.fresh_state).
STATE_REUSE_S = 0.1
# Classic UO door art (0x0675-0x06F4). Shelter's inn doors in the demonstration
# capture (0x06A5, 0x06AD, 0x06ED, 0x06EF) and the rental-room door (0x06E5) are in it.
DOOR_GRAPHICS = range(0x0675, 0x06F5)
# The server's answer to an open-door request at a door we may not use (live 2026-10-11 16:43:37,
# a foreign house's door on an escape route): 500024 "Opening door..." then 1061637 "You are not
# allowed to access this.", and the step stays denied. The door is a wall for the rest of the walk.
DOOR_REFUSED_CLILOC = 1061637
# Spell fields on the ground: walls for the planner (Mover.plan), dispelled when they cut the route
# (Mover dispel). Wall of Stone ("In Sanct Ylem") is art 0x4D1B on Outlands, tiledata "wall of stone"
# (live 2026-10-11 16:46:04: three in a row at 4186-4188,799 1.5 s after Jimii Hendrix's words, all
# deleted 15.9 s later); not RunUO's 0x0080-0x0082 [INFERENCE: none of those seen]. The field spells'
# art by tiledata name: "Field of Poison" 0x3914-0x3929, "field of energy" 0x3946-0x3964 (Impassable),
# "field of paralysis" 0x3967-0x398A, "Field of fire" 0x398C-0x399F (the server lets you walk into
# fire, poison and paralysis fields; tiledata doesn't flag them). Some are lasting decoration (fire
# field art at 1176-1182,1340-1349, seen 12:54-13:29 the same day): they count too.
# 0x3735: the glow on every tile of a lava pool, what a dead lava elemental leaves in Inferno for 30 s (live 2026-12-14
# 12:41:42.7, capture 20261214_103906: 14 tiles within 3 of the corpse, each blood art hue 2839 with a 0x3735; Logan
# stepped in at 12:41:56.7 and took 6, then 10, 14, 13, 12 a second, dead at 12:42:01.5; 111 of them in the day's three
# Inferno captures, none in its ten hours of Ossuary and Mount Petram; docs/NOTES.md "Inferno: dead in a lava pool").
# A plan with no way round a pool goes through it (Mover.plan, `through_pool`): it forms round whoever stood within 3
# of the dying elemental, and a spot with pool tiles on every way off it is no route for 30 s (simulated 2026-12-15, a
# time-up leave 2 tiles from one's corpse: "recall home failed (moongate: to the moongate: no route from (7867,
# 2245))", 1 run of 16); two or three tiles of it at a run cost one tick.
LAVA_POOL = 0x3735
FIELD_GRAPHICS = frozenset([0x4D1B, LAVA_POOL, *range(0x3914, 0x392A), *range(0x3946, 0x3965), *range(0x3967, 0x398B),
                            *range(0x398C, 0x39A0)])
# After a dispel went out: how long to look for the field's delete before replanning.
FIELD_GONE_WAIT_S = 1.0
# Mobiles: shoving through one takes full stamina and costs 10 (user 2026-10-22; the captures: 83 of 83 shoves into
# monsters 25 -> 15, below full refused; sim/shove_scan.py). Plans prefer going around (entering a mobile's tile
# costs MOBILE_COST_X normal steps); after a denied shove that tile is a wall for
# SHOVE_RETRY_S. A route cut only by such tiles is waited out up to MOBILE_WAIT_S.
MOBILE_COST_X = 4.0
SHOVE_RETRY_S = 15.0
MOBILE_WAIT_S = 90.0
# A step the server refused where the map has it walkable (a mobile we didn't see in time: live 2026-10-17 11:12:45 a
# player, King Vitaman, showed on the tile 0.4 s after the refusal) blocks that move only for DENY_RETRY_S, and is tried again at once when nothing else gets through.
DENY_RETRY_S = 30.0
# A route that a refused step or a denied shove (a mobile in the way) made far longer than the way through it
# (more than DETOUR_WAIT_X times it plus DETOUR_WAIT_SLACK steps) is not taken at once. Short of stamina, a stamina
# potion (the host's refresh) makes the shove possible and the way is tried again at once; otherwise the walk waits up
# to DETOUR_WAIT_S in all, trying the way again once stamina is full or (DETOUR_RETRY_S after its refusal) the tile
# shows no mobile. Live 2026-12-05 22:44:34 (hunt-20261205-203625-63ab, Ossuary level 2's
# flight from a red): a mummy stepped into the way 11 steps from the leave gate, Logan's step was refused at 24/25
# stamina, the 210-step replan ran him back through three awake lich magi, dead 30 s later; the mummy had moved
# off and his stamina was full 5 s after the refusal, and 5 Total Refreshes were in his pack.
DETOUR_WAIT_X = 2.0
DETOUR_WAIT_SLACK = 10
DETOUR_WAIT_S = 10.0
DETOUR_RETRY_S = 2.0
DETOUR_POLL_S = 0.25
# Danger zones (Mover.danger, set by guards: creatures we must not walk past): entering a
# tile inside one costs DANGER_COST_X normal steps, so routes bend around monster groups
# when a way around exists (live 2026-10-03: a straight map route through a harpy nest).
DANGER_COST_X = 30.0
# Zones worth a short swing and no more (Mover.aside: an idle monster by a leave's way): this many extra steps for a tile
# at the zone's centre, falling to the rim. Across the middle of one of radius 7 that is ~55 steps, the longest detour
# taken round it (DANGER_COST_X took ones of 200, and corridors shut by it another way out altogether)
ASIDE_COST_X = 7.0
# A change of direction costs a walk this many steps on top of the step (the planners' `turn_cost`): a walk in a new
# direction is a turn first, and the server takes a move slot for it. Measured in Dan's PK flight (capture
# session_20261102_174945, 2026-11-02 20:59:30-21:00:10): a move after a direction change came 0.228 s after the last
# vs 0.110 s straight on (Bert's 0.202 vs 0.100). The planner scored every move 1 and picked saw-tooth routes among the
# equally short ones: 50 direction changes in 272 moves, while Bert rode straight and closed the gap (user: "we let
# Bert close the gap by taking slower zig zags while he ran in a straight line")
TURN_COST = 1.0
# A step down more than pathfind.FALL_DROP_Z costs a walk this many steps on top: a fall takes hits (5 of 100 at a 23 z
# drop, live 2026-11-02 forge_1173_2397) and the runner's "taking damage, no creature in view" sent the leg home
FALL_COST = 20.0
# A map search with danger zones in its costs may expand this many tiles (pathfind.MAX_EXPAND without).
# A* under DANGER_COST_X expands far more before it settles: live 2026-11-01 (mining-20261101-204544-16a2) a wolf's
# zone by forge_2564_535 made the forge walk from (2594, 535) end "no route" and the run abort, where the map has
# a 32-step route; offline the same zone needs 30k-120k expansions (a 32-step route through it, or 321 round it),
# ~0.5 s
DANGER_MAX_EXPAND = 120000
# A walk replanned round danger zones this many times in a row without its route getting shorter
# is boxed in and given up (live 2026-10-05, witcher_137: 178 replans in 4.5 min swinging between
# two routes round creatures on every side, while the user watched Dan run back and forth).
DANGER_STALL_REPLANS = 10
# A walk that stands on one tile this many times without arriving is going round in circles and is given up
# (live 2026-11-02 19:13-19:14, mining-20261102-185222-6714, user: "Dan is looping again": the walk to the forge at
# (2620, 561) through a market swung between a 383-step loop east and 161-192-step routes west, ~25 s a round,
# objects arriving on the route and moved zones replanning it each time; no bound ended it)
WALK_REVISITS = 3
# After a danger replan, tiles off the route we were on cost this much more: a creature that moves
# a tile shouldn't flip the route to the other side of it and back (live 2026-10-05, witcher_36: a
# wandering wisp swung the walk between routes of 31 and 93 steps every second or two).
STICKY_X = 1.25
# A teleport no walk aimed at (Mover.step_back): step back through a known teleporter within STEP_BACK_R
# that leads within STEP_BACK_R of where we were; jumps under STEP_BACK_MIN tiles on the same facet are
# short hops a walk just carries on from.
STEP_BACK_R = 4
STEP_BACK_MIN = 8
# A walk with no route from where it stands (the planner never routes over a teleporter): the known teleporters within
# TELE_WAY_R tiles that a route of at most TELE_WAY_STEPS reaches, nearest first, the first whose landing has a route
# to the goal stepped through (Mover.teleporter_way; live 2026-11-04 21:35:33-21:37:10, Maus 3's mini-boss room)
TELE_WAY_R = 20
TELE_WAY_STEPS = 30
TELEPORTER_SEEDS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "teleporters.json")
_SEEDS = None
# A creature's zone that moved asks for a replan only when it touches the next this many tiles of
# the route; farther ahead the walk goes on and looks again as it gets there (live 2026-10-05,
# witcher_46: wolves and a wolfhound moving round a reaper swung the walk between routes of 62 and
# 86 steps on every step; whole-route checks replanned on every far-off zone move).
DANGER_LOOKAHEAD = 8
# After a danger replan the new route is kept for this many steps unless a zone covers the next
# DANGER_NEXT tiles: a fresh route abandoned after one step swings back and forth (live 2026-10-05,
# witcher_253: one wolf, the walk alternating between (861,834) and (865,833), routes 74 and 56)
DANGER_COMMIT_STEPS = 5
DANGER_NEXT = 2
# Some teleporters deny the step and then move you (S2C 0x21 at the current tile, then the
# new position; the New Player Dungeon exit, live 2026-09-30). After a deny, look this long
# for such a jump before calling the step blocked.
DENY_TELEPORT_GRACE_S = 0.4
# Heights (z units). A body is 16 high (ClassicUO DEFAULT_CHARACTER_HEIGHT); a
# storey is ~20 (Shelter inn: ground floor planks z 0-1, upstairs boards z 20-21).
BODY_HEIGHT = 16
FLOOR_SPAN = 22
# Moongates (tiledata name "moongate"; this art without tiledata). Stepping onto one only opens a
# gump, sent before the step's confirm and never closed by the server: "Moongate Destinations"
# 0xE0E675B8, or for a Young character the renounce prompt 0xE2544541 (captures 20260930_100200
# ... 20261001_191355). Nothing moves you until it's answered (user, 2026-10-01).
MOONGATE_GRAPHICS = frozenset([*range(0x0DDA, 0x0DDF), *range(0x0F6C, 0x0F71)])
GATE_GUMP_WAIT_S = 1.0       # after landing on a gate, how long to look for its gump
CAPTCHA_GUMP_ID = 0x00000001  # never closed here (ANTICHEAT.md §8.8)
# A world save (every ~15 min live: "The world is saving, please wait." ... "World save complete. ...") stops the
# server for 2-4 s; it answers what came in meanwhile only afterwards. A wait's deadline doesn't run during one
# (Deadline), at most WORLD_SAVE_MAX_S past its start line in case the end line is missed.
WORLD_SAVE_MAX_S = 15.0
# A server hitch: the server sends nothing at all (the proxy's movement.server_quiet_s, seconds since its last packet;
# it answers the client's ping every ~1.05 s). Live 2026-11-27 23:19:38-20:14 (lumber-20261127-231800-2aed): 36 s of
# silence with no save line, the book's gump came 9 s after the escape's wait had given up ("didn't open"). A wait's
# deadline doesn't run during one either (Deadline), at most SERVER_HITCH_MAX_S. Mirrors proxy.SERVER_QUIET_S.
SERVER_QUIET_S = 2.0
SERVER_HITCH_MAX_S = 60.0
# Held in place by a monster: a vampire countess' transfix on us, live 2026-10-20 19:23:23.04 (hunt-20261020-183232-1def)
# and 2026-10-17 15:27:03, both 11.1 s to the end line, every step denied and item use refused meanwhile. A walk waits
# it out (Mover.held) instead of counting the denied steps (19:23:23-30: 21 in 7 s, "too many blocked moves", the run
# aborted with Logan left on Maus 3); at most HELD_MAX_S when the end line is missed.
HELD_TEXT = "The creature overpowers your will and transfixes you!"
HELD_END_TEXT = "You are no longer hindered."
HELD_SILENCED_TEXT = "You have been silenced and cannot speak."   # speech while held (live 2026-10-17 15:27:06.20,
#                                                                  2026-10-21 09:49:20.89: the pet command lost)
HELD_MAX_S = 13.0
# Over the weight limit the server refuses every step: "You are carrying too much weight and are unable to move
# (462/450)." with each walk_deny (live 2026-10-28 20:08-20:11, 58 times; "Weight limit exceeded (454/450)." at the loot)
OVERWEIGHT_TEXT = "You are carrying too much weight and are unable to move"
# Hinder, Entangle, Paralyze buff icons: every step refused while they last (62 captures; docs/NOTES.md "Hinder, Hamstring
# and the rope"). Live 2026-10-24 00:40:29.17 (hunt-20261024-000844-30b5): "Your feet stick to a strange substance!" and
# icon 20 with the step's confirm, the next step denied 0.2 s later beside a door; read as the door's denial, the door
# was walled and the walk in aborted ("no route") with Logan on the Mausoleum's second level.
HOLD_ICONS = (19, 20, 135)
# A knockback moves us 2-4 tiles in a few 0x77s with no walk of ours (Time Dungeon: the greater headless's and greater
# earth elemental's slams, the greater air elemental's gust; docs/NOTES.md "Time Dungeon: level 1 by hand (2026-12-17)"),
# with one of these lines or the Hinder buff (KNOCK_ICON): a jump during a step with either is no teleporter.
KNOCK_TEXTS = frozenset(("*The ground slam knocks you back!*", "*you are knocked off your feet!*",
                         "*The elemental buffets you with a gust of wind!*"))
KNOCK_ICON = 19
SYSTEM_SERIALS = (None, 0, 0xFFFFFFFF, "0xFFFFFFFF")
LAWLESS_TRAIL_EVERY = 4      # inside a lawless region a tile is recorded every this many tiles walked (Mover.lawless)


def world_save(ev: dict) -> str | None:
    """'start' / 'done' for the server's world save lines, else None."""
    if ev.get("ev") != "speech_heard":
        return None
    text = (ev.get("text") or "").strip()
    if text.startswith("The world is saving"):
        return "start"
    if text.startswith("World save complete"):
        return "done"
    return None


class Deadline:
    """A wait's deadline that a world save doesn't use up: `see` the new events, then `over()`. While a save is
    under way (its start line seen, not its end; `save_t0`: the monotonic time a save began before the wait, e.g.
    Link.save_t0) the wait goes on, for at most WORLD_SAVE_MAX_S; its end adds the part of the save inside the wait
    (from the later of its start and the wait's) to the deadline.
    Live 2026-10-20 11:58:04-07 (mining-20261020-114825-eee6): a rune library tome's double-clicks went out 0.6 s
    into a save, its gump came 0.1 s after "World save complete", and the 2.5 s wait had already given up ("the
    book's gump didn't open"): the run aborted.
    Live 2026-11-05 23:37:12.39-16.63 (hunt-20261105-223546-b3bd, a 4.2 s save): a cover walk's turn went out 0.06 s
    into it, the proxy gave it up at 15.48 and Mover.step's 0.4 s wait for a teleporter's move began then; the save's
    end added all 4.24 s to it, not the 1.15 s it had waited, and the next step went out at 20.33, 3.1 s late, with
    Logan in two calamities' shot (-27 at 20.22; docs/NOTES.md "Dead on Maus 2's walk in (2026-11-05 23:37)").
    A server hitch (`see(evs, quiet_s)` with the state's movement.server_quiet_s over SERVER_QUIET_S) holds the wait
    the same way, for at most SERVER_HITCH_MAX_S; when the server speaks again the silence inside the wait is added."""

    def __init__(self, timeout: float, save_t0: float | None = None):
        self.t0 = time.monotonic()
        self.end = self.t0 + timeout
        self.save_t0 = save_t0
        self.hitch_t0 = None         # monotonic time the server went silent (a hitch under way)

    def see(self, evs, quiet_s: float | None = None):
        for ev in evs:
            kind = world_save(ev)
            if kind == "start" and self.save_t0 is None:
                self.save_t0 = time.monotonic()
            elif kind == "done" and self.save_t0 is not None:
                self.end += time.monotonic() - max(self.save_t0, self.t0)
                self.save_t0 = None
        if quiet_s is None:
            return
        now = time.monotonic()
        if quiet_s > SERVER_QUIET_S:
            if self.hitch_t0 is None:
                self.hitch_t0 = now - quiet_s
        elif self.hitch_t0 is not None:
            self.end += max(0.0, now - quiet_s - max(self.hitch_t0, self.t0))   # the silence ended quiet_s ago
            self.hitch_t0 = None

    @property
    def saving(self) -> bool:
        return self.save_t0 is not None and time.monotonic() - self.save_t0 < WORLD_SAVE_MAX_S

    @property
    def hitching(self) -> bool:
        return self.hitch_t0 is not None and time.monotonic() - self.hitch_t0 < SERVER_HITCH_MAX_S

    @property
    def held(self) -> bool:
        """The server isn't answering now (a save or a hitch): no reclick, and the wait goes on."""
        return self.saving or self.hitching

    def over(self) -> bool:
        return not self.held and time.monotonic() > self.end + (WORLD_SAVE_MAX_S if self.save_t0 else 0.0)



def reach_z(obj_z: int, obj_height: int):
    """z_ok for working an object (a tree): the standing body must overlap it
    vertically, i.e. stand on its level, as a player who can see and click it
    would. A cave below it or a floor above it doesn't count (live 2026-09-29:
    the agent chopped surface trees at z 5 from a cave at z -20)."""
    return lambda z: obj_z - BODY_HEIGHT < z < obj_z + max(obj_height, 1)


def same_floor(ref_z: int):
    """z_ok for dealing with an NPC: at most one storey above or below it."""
    return lambda z: abs(z - ref_z) <= FLOOR_SPAN


def not_above(obj_z: int):
    """z_ok for using an object that stands above the floor, like a tome on a bookshelf: on a floor at
    or below it, at most two storeys down, never on a floor above it. The server refuses an object it
    judges out of sight with "That cannot be seen." (live 2026-10-19: the walk to the DTF rune library
    ended on the floor above the shelves, z 26 over tomes at z 7-22, and no tome opened; Cambria's
    tomes stand at z 25-37 over a floor at z 0-6)."""
    return lambda z: obj_z - 2 * FLOOR_SPAN <= z <= obj_z


class Abort(Exception):
    pass


class WalkFailed(Abort):
    """A walk_to that couldn't get there (no route, too many blocked moves or replans, boxed in, cut by mobiles, over
    its move bound): the character stands where it was, so a host may carry on from there (the hunt runner: live
    2026-10-20 19:23:30 "too many blocked moves" ended the run on Maus 3 and Logan died standing 7 min later)."""


class WalkShut(WalkFailed):
    """No route only because of ground items on the way (Mover.shut_by: a lowered portcullis): the map alone has one, so
    the way may open again. `what`: the items, as the log names them. Live 2026-12-16 02:18:11, 02:24:29, 02:29:41
    (hunt-20261216-014104-377b, -022057-429d, -022636-a9fa): Inferno level 1's gateway shut by a portcullis across
    (7585-7591, 2103), "no route" and the escape home three runs in a row (docs/NOTES.md "Inferno: the gateway's
    portcullis")."""

    def __init__(self, msg: str, what: str):
        super().__init__(msg)
        self.what = what


class GatePaused(BaseException):
    """The agent gate was paused while Link.end_on_pause (the hunt runner: user 2026-10-18, after the run walked on
    out of the Mausoleum while he played Logan, "have the run end once I pause the agent gate"). A BaseException,
    as KeyboardInterrupt for `ctl stop`, so no `except Exception` / `except Abort` on the way takes it for a failed
    action."""


def log(msg: str):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def teleporter_seeds() -> list:
    """harness/data/teleporters.json's known teleporters (loaded once)."""
    global _SEEDS
    if _SEEDS is None:
        try:
            with open(TELEPORTER_SEEDS, encoding="utf-8") as f:
                _SEEDS = json.load(f)["teleporters"]
        except OSError:
            _SEEDS = []
    return _SEEDS


def cheb(a, b) -> int:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def serial_of(v) -> int:
    return int(v, 16) if isinstance(v, str) else int(v)


def stamina_ok(st) -> bool:
    """Whether the stock client would run now: PlayerMobile.Walk drops a run to a
    walk at stamina <= 1 (e.g. hamstrung: stamina 0 for 3 s)."""
    stam = st["world"]["self"].get("stam")
    return stam is None or stam > 1


LAYER_BANK = 0x1D
OPEN_WAIT_S = 3.0                # double-click -> the server's 0x24 container open


def containers_to_open(world: dict, serial: int, itself: bool = False) -> list[int]:
    """Containers the stock client must show before it can lift, use or target
    `serial`, outermost first, that the server hasn't opened this session.
    A player only reaches an item through an open container gump (the
    backpack, then the bag inside it...), and opening one is the stock
    double-click answered by the server's 0x24, which the world model records
    in world.containers. The server can't see a gump being closed, so opened
    once is open as far as it knows. With itself=True `serial` (a drop
    destination: you drag into its open gump) is included. Mobiles end the
    chain (worn items, your backpack on you)."""
    items = world["items"]
    opened = {serial_of(s) for s in world.get("containers") or []}
    chain, seen = [], set()
    ent = items.get(f"0x{serial:08X}")
    if itself and ent is not None:
        chain.append(serial)
    while ent is not None and ent.get("container") is not None:
        parent = serial_of(ent["container"])
        ent = items.get(f"0x{parent:08X}")
        if ent is None or parent in seen:      # a mobile (you, a vendor) or unknown
            break
        seen.add(parent)
        chain.append(parent)
    return [s for s in reversed(chain) if s not in opened]


def opens_as_container(world: dict, serial: int) -> bool:
    """Whether a drop destination is dragged into through its own container gump.
    Books (runebook, rune tome, spellbook, atlas, codex) carry the tiledata
    container flag, but a double-click opens their gump, never a 0x24. A rune
    or scroll is dropped onto the book itself (live 2026-10-02: waiting for the
    runebook's 0x24 refused `drop <rune> <runebook>`)."""
    ent = world["items"].get(f"0x{serial:08X}") or {}
    graphic = ent.get("graphic")
    if graphic is None:
        return True
    name = (uomap.tiledata().item(serial_of(graphic)).name or "").lower()
    return not (name.endswith("book") or any(w in name for w in ("tome", "atlas", "codex")))


def closed_bank(world: dict, serials) -> int | None:
    """The bank box among `serials`, if any: a double-click can't open it (only
    saying `bank` near a banker does), so callers refuse instead."""
    for s in serials:
        if (world["items"].get(f"0x{s:08X}") or {}).get("layer") == LAYER_BANK:
            return s
    return None


def bank_opened(world: dict, self_serial: int, events) -> int | None:
    """The bank box serial when `events` hold the server's 0x24 for it (the
    layer-0x1D item on `self_serial`), which saying `bank` near a banker gets."""
    for ev in events:
        if ev.get("ev") != "container_open":
            continue
        serial = serial_of(ev["serial"])
        it = world["items"].get(f"0x{serial:08X}") or {}
        if it.get("layer") == LAYER_BANK and it.get("container") is not None \
                and serial_of(it["container"]) == self_serial:
            return serial
    return None


BANKER_HUMAN_BODIES = (0x190, 0x191)


def banker_from_labels(world: dict):
    """(serial, label, (x, y)) of a positioned mobile whose latest click label
    (world.labels) names it a banker, else None."""
    for key, text in world.get("labels", {}).items():
        m = world["mobiles"].get(key)
        if "the banker" in text.lower() and m and m.get("x") is not None:
            return serial_of(key), text, (m["x"], m["y"])
    return None


def look_at(link, serial: int, known_name: bool):
    """Single-click an entity exactly like the stock client: 0x09, then 0x34
    status request, plus 0x98 name request when the name is unknown."""
    link.act(actions.single_click(serial))
    link.act(actions.status_request(serial))
    if not known_name:
        link.act(actions.name_request(serial))


def label_since(link, serial: int, since_idx: int):
    """The first text `serial` said (its click label) since link.events[since_idx]."""
    for ev in link.events[since_idx:]:
        if ev.get("ev") == "speech_heard" and ev.get("serial") in (serial, f"0x{serial:08X}"):
            return ev.get("text")
    return None


def find_banker(link, human, radius: int, max_clicks: int, log=print):
    """(serial, label, (x, y)) of a banker: one whose click label is already known,
    else single-click the human NPCs within `radius` (nearest first, human pace)
    until one's label says banker. Abort when none does (errand_bank.py, loop_hunt.py)."""
    st = link.state()
    known = banker_from_labels(st["world"])
    if known:
        return known
    me = tuple(link.pos(st)[:2])
    cands = []
    for key, m in st["world"]["mobiles"].items():
        if m.get("x") is None or m.get("graphic") not in BANKER_HUMAN_BODIES:
            continue
        serial = serial_of(key)
        if serial == st["movement"]["self_serial"]:
            continue
        dist = cheb(me, (m["x"], m["y"]))
        if dist <= radius:
            cands.append((dist, serial, m.get("name")))
    cands.sort()
    log(f"banker search: {len(cands)} nearby NPCs to look at")
    for dist, serial, name in cands[:max_clicks]:
        human.wait("use")
        mark = len(link.events)
        look_at(link, serial, known_name=bool(name))
        link.wait(lambda s: label_since(link, serial, mark) is not None, timeout=1.5)
        label = label_since(link, serial, mark)
        log(f"  looked at {name or hex(serial)} ({dist} tiles): {label!r}")
        if label and "banker" in label.lower():
            m = link.state()["world"]["mobiles"].get(f"0x{serial:08X}") or {}
            return serial, label, (m.get("x"), m.get("y"))
    raise Abort("no banker found nearby")


class Link:
    """Control-port actions + state-port feedback, with an event cursor. `char`
    (name or 0xSERIAL, harness/charsel.py) picks the character when several are
    logged in through the proxy: the control connection is bound to it with an
    `@char` frame and every state/intent request names it."""

    def __init__(self, control_port: int, state_port: int, char: str | None = None):
        self.char = char
        self.ctl = socket.create_connection((HOST, control_port), timeout=10)
        if char:
            r = self.send(charsel.CONTROL_PREFIX + char.encode("utf-8"))
            if not r.startswith("OK"):
                self.ctl.close()
                raise Abort(f"control port: {r}")
        self.state_port = state_port
        self.st = socket.create_connection((HOST, state_port), timeout=10)
        self.st_file = self.st.makefile("rb")
        self.since = 0
        self.events = []
        self.event_t = []            # each event's time (envelope t), parallel to events
        self.last = None
        self.end_on_pause = False    # the agent gate paused (the user took over): raise GatePaused, don't wait
        self.on_gate_wait = None     # called with the seconds a paused or break gate held an action, once it's sent
        self.save_t0 = None          # monotonic start of the world save under way (its end line not seen yet)

    def _req(self, req: dict) -> bytes:
        if self.char:
            req["char"] = self.char
        return (json.dumps(req) + "\n").encode()

    def send(self, pkt: bytes) -> str:
        """One control-port frame; the proxy's reply ("OK" or "ERR ...")."""
        self.ctl.sendall(len(pkt).to_bytes(2, "big") + pkt)
        n = int.from_bytes(self._recv(self.ctl, 2), "big")
        return self._recv(self.ctl, n).decode()

    def act(self, pkt: bytes):
        """Send an action; wait out a paused/break gate (a pause raises GatePaused under end_on_pause), abort on any
        other refusal."""
        gated_t0 = None
        while True:
            resp = self.send(pkt)
            if resp == "OK":
                if gated_t0 is not None:
                    self.gate_reopened(gated_t0)
                return
            self.check_pause(resp)
            if resp.startswith(GATE_WAIT):
                if gated_t0 is None:
                    log(f"agent gate closed ({resp[4:]}); waiting")
                    gated_t0 = time.monotonic()
                time.sleep(GATE_POLL_S)
                continue
            raise Abort(f"action 0x{pkt[0]:02X} refused: {resp}")

    def gate_reopened(self, t0: float):
        """The gate let through an action it had held since monotonic `t0`: on_gate_wait gets the seconds."""
        waited = time.monotonic() - t0
        log(f"agent gate open again after {waited:.0f} s; resuming")
        if self.on_gate_wait is not None:
            self.on_gate_wait(waited)

    def check_pause(self, resp: str):
        """end_on_pause and the gate refused us as paused: GatePaused."""
        if self.end_on_pause and resp.startswith(GATE_WAIT[0]):
            raise GatePaused("the agent gate was paused (the user took over)")

    @staticmethod
    def _recv(sock, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = sock.recv(n - len(buf))
            if not chunk:
                raise Abort("proxy closed the control connection")
            buf += chunk
        return buf

    def _query(self, snapshot: bool) -> dict:
        self.st.sendall(self._req({"op": "state", "since": self.since, "snapshot": snapshot}))
        resp = json.loads(self.st_file.readline())
        if not resp.get("ok"):
            raise Abort(f"state port: {resp.get('error')}")
        if self.end_on_pause and (resp.get("gate") or {}).get("paused"):
            raise GatePaused("the agent gate was paused (the user took over)")
        world = [env for env in resp["events"] if env["origin"] == "world"]
        self.events.extend(env["data"] for env in world)
        for env in world:
            kind = world_save(env["data"])
            if kind == "start":
                self.save_t0 = time.monotonic()
            elif kind == "done":
                self.save_t0 = None
        self.event_t.extend(env.get("t", 0.0) for env in world)
        self.since = resp["next"]
        return resp

    def gate(self, action: str | None = None) -> dict:
        """The proxy's agent gate on the state port ({"op": "gate"}[, action]: "break" starts the break now): its
        status dict after the action ({} when the proxy answers none)."""
        self.st.sendall(self._req({"op": "gate", **({"action": action} if action else {})}))
        resp = json.loads(self.st_file.readline() or b"{}")
        return resp.get("gate") or {}

    def state(self) -> dict:
        """Movement truth, the world model and new events (`last` keeps it)."""
        self.last = self._query(True)
        return self.last

    def movement(self) -> dict:
        """Movement truth and new events without the world snapshot: a few ms where
        a full state takes 20-60 ms with a busy screen (live 2026-10-02, 600 kB).
        For waiting on a step's outcome at the mounted cadence. `last` is untouched."""
        return self._query(False)

    def intent(self, text: str | None, kind: str | None = None, target=None, **extra):
        """Report what the agent is trying to do now (the visualizer shows it).
        Proxy-side only: nothing reaches the server. None clears it. A display
        failure never stops the agent: it's logged and ignored. If the proxy
        drops the state connection (one that can't take an optional field such
        as target_serial), this reconnects and retries without the extras."""
        body = None
        if text is not None:
            if len(text) > INTENT_TEXT_MAX:   # a long leave reason: shown clipped, not dropped
                text = text[:INTENT_TEXT_MAX - 1] + "…"
            body = {"text": text, **{k: v for k, v in extra.items() if v is not None}}
            if kind is not None:
                body["kind"] = kind
            if target is not None and None not in tuple(target)[:2]:
                body["target"] = [int(target[0]), int(target[1])]
        plain = None if body is None else {k: v for k, v in body.items()
                                          if k in ("text", "kind", "target", "loop", "trip", "trips")}
        for b in ([body, plain] if body != plain else [body]):
            try:
                self.st.sendall(self._req({"op": "intent", "intent": b}))
                line = self.st_file.readline()
            except OSError:
                line = b""
            if line:
                resp = json.loads(line)
                if not resp.get("ok"):
                    log(f"intent not shown: {resp.get('error')}")
                return
            self.st.close()
            self.st = socket.create_connection((HOST, self.state_port), timeout=10)
            self.st_file = self.st.makefile("rb")
        log("intent not shown: the proxy dropped the state connection")

    def wait(self, pred, timeout: float, poll: float = 0.05, full: bool = True):
        """Poll until pred(state) holds; None on timeout (a world save or a server hitch doesn't count: Deadline).
        full=False polls `movement()` (pred may only read `movement` and the events)."""
        deadline, mark = Deadline(timeout, self.save_t0), len(self.events)
        while True:
            st = self.state() if full else self.movement()
            if pred(st):
                return st
            deadline.see(self.events[mark:], (st.get("movement") or {}).get("server_quiet_s"))
            mark = len(self.events)
            if deadline.over():
                return None
            time.sleep(poll)

    def pos(self, st=None):
        st = st or self.state()
        p = st["movement"]["pos"]
        if p is None:
            raise Abort("player position unknown (no login/anchor seen by the proxy)")
        return p

    def open_containers(self, serials, human) -> list[int]:
        """Open each container (containers_to_open order) with the stock
        double-click and wait for the server's 0x24, then a moment to find the
        item in the gump. Abort if one doesn't open."""
        for s in serials:
            log(f"opening container 0x{s:08X}")
            self.act(actions.dclick(s))
            if self.wait(lambda st: s in {serial_of(c) for c in st["world"].get("containers") or []},
                         OPEN_WAIT_S) is None:
                raise Abort(f"container 0x{s:08X} didn't open")
            human.wait("find")
        return list(serials)


class Mover:
    """Server-confirmed walking with human texture from a humanize.Human:
    routes with few corners (the planners' TURN_COST), the stock held-key step
    cadence, run/walk routes, pauses and sidesteps. Plans on map data when the
    facet has it (use_map), else on walk memory.

    guard(st) is called after every step outcome (timeouts, HP, stalls...); a truthy return says it acted
    (seconds may have gone by): the walk reads the state again before its stop and plan.

    Spell fields (FIELD_GRAPHICS) are walls for every plan. `dispel(serial, item) -> bool`, when
    given, is called when fields cut the route and no way round exists within the walk's bound
    (max_route): once per field serial per walk_to, True when the cast went out (the walk then
    looks briefly for the field to go and replans). Without it a cut route fails as before."""

    def __init__(self, link: Link, memory: nav.WalkMemory, human,
                 max_blocked: int = 12, guard=None, doors: bool = False, use_map: bool = True, dispel=None):
        self.link = link
        self._source = memory        # memory.Memory (per-facet projection) or a fixed nav.WalkMemory
        self._mems = {}
        self.mem = self.mem_for(0)
        self.human = human
        self.max_blocked = max_blocked
        self.guard = guard or (lambda st: None)
        self.doors = doors
        self.use_map = use_map
        self.dispel = dispel
        self.walkers = pathfind.Walkers(no_sinks=True)   # never a drop into a pit with no way out (pathfind.SINK_TILES)
        self.through_pool = set()    # lava pool tiles the last plan had to cross: no way round them (plan)
        self.denied = set()          # (x, y, d) server denies seen this session (map planner)
        self.denied_t = {}           # the ones of them on map-walkable steps -> monotonic time (expire: DENY_RETRY_S)
        self.denied_short = set()    # the ones of denied_t refused short of stamina (a shove: _retry_refused)
        self.shove_denied = {}       # (x, y) -> monotonic time a shove into it was denied
        self.refresh = None          # host's stamina potion: () -> True when it drank (walk_to, a denied shove)
        self.unload = None           # host's (state) -> True when it shed weight so we can move (walk_to, overweight)
        self.weight_mark = 0         # link.events before it are spent for overloaded (shed)
        self.no_idle = None          # host's (state) -> True: no walk pause or sidestep now (walk_to)
        self.steps = 0
        self.blocked_count = 0
        self.doors_opened = 0
        self.sent_at = 0.0           # monotonic time the last walk went out (step cadence)
        self.plan_z = {}             # the last map plan's z per (x, y) (plan; walk memory plans: none)
        self.fell = None             # (monotonic time, (x, y), z dropped) of the last fall on a walk's route
        self.refused_steps = 0       # steps not sent: the map with current objects refused them
        self.teleports = 0
        self._teleporters = {}       # facet -> {(x, y)} known teleporter tiles (seeds + store + session)
        self._tele_to = {}           # facet -> {(x, y): (to_facet, x, y, z)} where each one puts us
        self._one_way = {}           # facet -> {(x, y): (dirs, (z0, z1))} the seeds' one-way ones (pathfind.fires)
        self._back_to = None         # ((x, y), facet) a step back aims for: a teleport there on the way is the way back
        self.gate_gumps_closed = 0
        self.step_mark = 0           # len(link.events) when the last walk went out
        self._after = None           # (full state, monotonic time) fetched at the end of the last step
        self.danger = {}             # key -> ((x, y), radius): tiles to route around (danger_cost)
        self.aside = {}              # key -> ((x, y), radius): zones the routes swing round for a few steps (ASIDE_COST_X)
        self.sticky = set()          # tiles of the route a danger replan left: cost STICKY_X (walk_to)
        self.route = None            # walk_to's planned route, (x, y) tiles from its start (the walks' stops look ahead)
        self.walks = 0               # walk_to calls under way (a walk inside a walk's stop or guard counts too)
        self.danger_tiles = set()    # (x, y) around remembered monster sightings (travel_guard.remembered)
        self.avoid = {}              # key -> {(x, y)}: tiles to route around, DANGER_COST_X flat (tamer.Team.spray_watch)
        self.traps = set()           # (x, y) known spike traps: walls but as the goal (tamer.Team.traps_avoid)
        self.replan_requested = False   # set by a guard (new danger): replan after this step
        self.walled = set()          # (x, y) walls for this walk_to only: doors that refused us (walk_to)
        self.locked_doors = []       # [(door tile, its leaves)]: dungeon doors that stayed shut (_wall_door), in order
        self.locked_walls = set()    # their leaves: walls for every walk from then on (Crawl.lock_doors drops the floor)
        self.held_until = 0.0        # monotonic end of a hold on us (held): HELD_TEXT seen, HELD_END_TEXT not yet
        self._held_upto = len(link.events)   # link.events scanned for them (earlier ones are history)
        # lawless regions (guards.LAWLESS_ENTER / LAWLESS_LEFT with a step; recall is refused there): _lawless_notices
        self.lawless = None          # True inside one, False outside, None before the first notice (taken as outside)
        self.lawful_tile = None      # ((x, y), facet): the last tile walked outside one (the way out of it)
        self.lawless_tiles = set()   # (x, y) recorded inside one this session (the store's lawless_points too)
        self._lawless_upto = len(link.events)   # link.events scanned for the notices
        self._lawless_last = None    # the last inside tile recorded (every LAWLESS_TRAIL_EVERY tiles walked there)

    def in_danger(self, tile) -> bool:
        return tile in self.danger_tiles or any(tile in s for s in self.avoid.values()) \
            or any(cheb(tile, c) <= r for c, r in self.danger.values())

    def held(self, st=None) -> bool:
        """A hold on us now: a transfix (HELD_TEXT seen and neither HELD_END_TEXT nor HELD_MAX_S since), or, given the
        state `st`, a HOLD_ICONS buff on us before the end the server gave it."""
        evs = self.link.events
        for ev in evs[self._held_upto:]:
            if ev.get("ev") != "speech_heard" or ev.get("serial") not in SYSTEM_SERIALS:
                continue
            text = (ev.get("text") or "").strip()
            if text == HELD_TEXT:
                self.held_until = time.monotonic() + HELD_MAX_S
            elif text == HELD_END_TEXT:
                self.held_until = 0.0
        self._held_upto = len(evs)
        if time.monotonic() < self.held_until:
            return True
        me = (st or {}).get("movement", {}).get("self_serial")
        if me is None:
            return False
        buffs = (st.get("world", {}).get("buffs") or {}).get(f"0x{me:08X}") or {}
        now = time.time()
        return any((b := buffs.get(str(i)) or buffs.get(i)) is not None and b.get("ends_t") is not None
                   and b["ends_t"] > now for i in HOLD_ICONS)

    def wait_held(self, label: str, stop=None) -> str | None:
        """While held: no steps (each would be denied), the guard and `stop` still checked; `stop`'s reason if it
        fires."""
        log(f"{label}: held in place; waiting it out")
        t0 = time.monotonic()
        while self.held(self.link.state()):
            st = self.link.state()
            self.guard(st)
            if stop is not None and (why := stop(st)):
                return why
            time.sleep(0.1)
        log(f"{label}: free to move again after {time.monotonic() - t0:.1f} s")
        return None

    def overloaded(self, st) -> bool:
        """Over the weight limit, so a step would be denied: the state's weight above `stats.weight_max`, or the
        server's OVERWEIGHT_TEXT since the last step went out and since the last unload (`weight_mark`)."""
        me = st["world"]["self"]
        wmax = (me.get("stats") or {}).get("weight_max")
        if wmax and (me.get("weight") or 0) > wmax:
            return True
        return any(ev.get("ev") == "speech_heard" and ev.get("serial") in SYSTEM_SERIALS
                   and (ev.get("text") or "").strip().startswith(OVERWEIGHT_TEXT)
                   for ev in self.link.events[max(self.step_mark, self.weight_mark):])

    def shed(self, st) -> bool:
        """The host's unload once overloaded; the server lines before it are spent (overloaded reads past them)."""
        ok = self.unload(st)
        self.weight_mark = len(self.link.events)
        return ok

    def danger_cost(self, tile) -> float:
        """A tile's cost factor from the danger zones: inside a zone half of DANGER_COST_X flat
        (a detour of up to ~15 steps per zone tile still beats entering) and half by depth, from
        the rim to the centre, summed over overlapping zones; so a route that can't stay out keeps
        to the rims, as far from the creatures as it can (user, 2026-10-05: "he kept trying to go
        that way instead of going around"; a flat factor made any crossing as good as straight
        through the middle). Remembered sightings (danger_tiles) and the `avoid` sets cost DANGER_COST_X flat."""
        f = DANGER_COST_X if tile in self.danger_tiles or any(tile in s for s in self.avoid.values()) else 1.0
        for c, r in self.danger.values():
            d = cheb(tile, c)
            if d <= r:
                f += DANGER_COST_X * (0.5 + 0.5 * (r + 1 - d) / (r + 1))
        for c, r in self.aside.values():
            d = cheb(tile, c)
            if d <= r:
                f += ASIDE_COST_X * (r + 1 - d) / (r + 1)
        return f

    def step(self, d: int, run: bool = True, st=None) -> str:
        """Send one walk; wait for its outcome. Returns 'moved', 'turned',
        'blocked', 'teleported' (the step landed us somewhere other than the
        next tile: an invisible server teleporter, remembered and avoided) or
        'steered' (such a jump with the client's own walks among ours: the user
        moved us; nothing remembered).
        `st`: a current full state (the caller's, fetched before pacing), so the
        walk goes out right when it is due. The outcome is polled with light
        movement queries; one full state follows (guard, facet, and `fresh_state`
        for the next step), so a step fits the mounted 0.1 s cadence."""
        st = st or self.link.state()
        before = self.link.pos(st)
        facet_before = st["world"]["self"].get("map")
        pkt = actions.walk(d, run=run)
        self.step_mark = len(self.link.events)
        deadline = time.monotonic() + MOVE_GATE_WAIT_S
        gated_t0 = None
        while True:
            resp = self.link.send(pkt)
            if resp == "OK":
                self.sent_at = time.monotonic()
                if gated_t0 is not None:
                    self.link.gate_reopened(gated_t0)
                break
            if resp.startswith(MOVE_GATE) and "stalled" not in resp:
                if time.monotonic() > deadline:
                    raise Abort(f"walk gated too long ({resp[4:]})")
                time.sleep(0.02 if "pacing" in resp else 0.1)
                continue
            if resp.startswith(GATE_WAIT):
                if getattr(self.link, "end_on_pause", False):
                    self.link.check_pause(resp)
                # paused or on a break: wait it out, as Link.act does (live 2026-10-17 17:26:28-17:29:48 the user
                # took over mid-walk to fill a soul jar; the old 40-poll cap aborted the run in the Mausoleum). The
                # hunt runner ends on a pause instead (Link.end_on_pause)
                if gated_t0 is None:
                    log(f"agent gate closed ({resp[4:]}); waiting")
                    gated_t0 = time.monotonic()
                time.sleep(GATE_POLL_S)
                deadline = time.monotonic() + MOVE_GATE_WAIT_S
                continue
            raise Abort(f"walk refused: {resp}")
        mv = self.link.wait(lambda s: s["movement"]["inflight"] == 0, timeout=OUTCOME_WAIT_S,
                            poll=OUTCOME_POLL_S, full=False)
        if mv is None:
            raise Abort("walk outcome never arrived")
        after = self.link.pos(mv)
        if after[:2] == before[:2] and after[3] != before[3]:
            # a turn: the move goes out at the cadence, no full state read or guard first
            # (live hunt-20261215-235554-940b, the step off a Charge's landing: the move 0.35-0.79 s after its turn,
            # the cadence 0.2 s; the guard runs with the move's outcome)
            self._after = None
            return "turned"
        if after[:2] == before[:2] and after[3] == before[3]:
            # denied: a teleporter may be about to move us (its position packet follows the deny)
            self.link.wait(lambda s: tuple(self.link.pos(s)[:2]) != tuple(before[:2]),
                           timeout=DENY_TELEPORT_GRACE_S, poll=0.05, full=False)
        st = self.link.state()
        self._after = (st, time.monotonic())
        after = self.link.pos(st)
        # the walks that went out this step: ours, and any the client sent meanwhile (the user steering; live
        # 2026-11-03 23:21:14-25, hunt-20261103-224044-73bd: the user ran Logan north while the cover walk went on,
        # and two of his own steps were remembered as teleporters at (5512, 646) and (5514, 642))
        walks = sum(1 for e in self.link.events[self.step_mark:] if e.get("ev") == "walk")
        if after[:2] != before[:2] and nav.chebyshev(tuple(before[:2]), tuple(after[:2])) == 1 \
                and st["world"]["self"].get("map") == facet_before:
            self._guard_entries(facet_before, before, after)   # before guard(): a flight stops on it
            self._lawless_notices(facet_before, before, after)
        if self.guard(st):
            self._after = None                   # the guard acted (seconds may have gone by): no reuse of this state
        if after[:2] != before[:2]:
            self.steps += 1
            facet_after = st["world"]["self"].get("map")
            if nav.chebyshev(tuple(before[:2]), tuple(after[:2])) > 1 or facet_after != facet_before:
                self._lawless_jump()
                if walks > 1 and facet_after == facet_before:
                    log(f"moved to {tuple(after[:3])} by {walks - 1} walk(s) from the client (the user steering); "
                        f"not a teleporter")
                    return "steered"
                if facet_after == facet_before and self._knocked(st):
                    log(f"knocked back from {tuple(before[:2])} to {tuple(after[:3])}; not a teleporter")
                    return "steered"
                # a Winterlands session's end puts us out of the island from wherever we stand (live
                # hunt-20261222-081415-616d 08:30:13: (6704, 263) "remembered" as a teleporter to (1570, 1583))
                if winterlands.to_frame(*before[:2], facet_before) is not None \
                        and winterlands.to_frame(*after[:2], facet_after) is None:
                    log(f"put out of the Winterlands at {tuple(after[:3])} from {tuple(before[:2])} (the session's "
                        f"end); not a teleporter")
                    return "steered"
                # from a one-way strip's tile (Shadowspire's): the move from it fired it (pathfind.fires), not the tile
                # it went for, which is floor (level 2's landing, level 1's pocket)
                here = tuple(before[:2])
                fired = here if here in self.one_way(facet_before) else nav.step(here, d)
                self._teleported(facet_before, fired, facet_after, after)
                return "teleported"
            return "moved"
        if after[3] != before[3]:
            return "turned"
        return "blocked"

    def _knocked(self, st) -> bool:
        """A knockback since this step went out: a KNOCK_TEXTS line or the Hinder buff on us (KNOCK_ICON)."""
        me = (st["world"].get("self") or {}).get("serial")
        me = int(me, 16) if isinstance(me, str) else me
        for e in self.link.events[self.step_mark:]:
            if e.get("ev") == "speech_heard" and e.get("text") in KNOCK_TEXTS:
                return True
            if e.get("ev") == "buff_update" and e.get("icon_id") == KNOCK_ICON:
                s = e.get("serial")
                if (int(s, 16) if isinstance(s, str) else s) == me:
                    return True
        return False

    def _guard_entries(self, facet, before, after):
        """A one-tile step: remember the tile if the server said since it went out
        that we're under the guards' protection (guards.entries)."""
        if not hasattr(self._source, "guard_point_record"):
            return
        events = [{"ev": "step", "from": list(before[:2]), "to": list(after[:2])}]
        events += [e for e in self.link.events[self.step_mark:] if e.get("ev") == "cliloc"]
        for x, y in guards.entries(events):
            self._source.guard_point_record(facet, x, y)

    def _lawless_notices(self, facet, before, after):
        """A one-tile step: a lawless-region notice since the last look (guards.lawless_crossing; the server sends it
        with the step that crossed) sets `lawless`. The way out, `lawful_tile`: the step's start when it entered, else
        every tile walked outside. Inside, the tile is recorded (`lawless_tiles`, the store's lawless_points) on
        entering and every LAWLESS_TRAIL_EVERY tiles walked there, so the runners' stand choice keeps out of it."""
        evs = self.link.events
        texts = [e.get("text") for e in evs[self._lawless_upto:] if e.get("ev") == "speech_heard"
                 and e.get("text") in (guards.LAWLESS_ENTER, guards.LAWLESS_LEFT)]
        self._lawless_upto = len(evs)
        entered = False
        for text in texts:
            self.lawless = guards.lawless_crossing(before, after, text)[2]
            entered = self.lawless
        here = tuple(after[:2])
        if not self.lawless:
            self.lawful_tile, self._lawless_last = (here, facet), None
            return
        if entered:
            self.lawful_tile, self._lawless_last = (tuple(before[:2]), facet), None
        if self._lawless_last is not None and nav.chebyshev(self._lawless_last, here) < LAWLESS_TRAIL_EVERY:
            return
        self._lawless_last = here
        self.lawless_tiles.add(here)
        if hasattr(self._source, "lawless_point_record"):
            self._source.lawless_point_record(facet, here[0], here[1])

    def _lawless_jump(self):
        """A move that wasn't a one-tile step (a teleporter, the user steering): a lawless-region notice since the last
        look sets `lawless` without a tile to record; inside, the way out is unknown."""
        evs = self.link.events
        texts = [e.get("text") for e in evs[self._lawless_upto:] if e.get("ev") == "speech_heard"
                 and e.get("text") in (guards.LAWLESS_ENTER, guards.LAWLESS_LEFT)]
        self._lawless_upto = len(evs)
        if texts:
            self.lawless = texts[-1] == guards.LAWLESS_ENTER
        self.lawful_tile, self._lawless_last = (None if self.lawless else self.lawful_tile), None

    def fresh_state(self) -> dict:
        """The full state the last step ended with while it is still current
        (STATE_REUSE_S), else a new one: one world snapshot per step."""
        if self._after is not None and time.monotonic() - self._after[1] <= STATE_REUSE_S:
            return self._after[0]
        return self.link.state()

    def _teleported(self, facet, tile, to_facet, after):
        """Walking onto `tile` put us at `after`: remember the teleporter so
        plans stop walking over it by accident."""
        self.teleports += 1
        self.teleporter_tiles(facet).add(tuple(tile))
        self._tele_to.setdefault(0 if facet is None else facet, {})[tuple(tile)] = (to_facet, *after[:3])
        if hasattr(self._source, "teleporter_record"):
            self._source.teleporter_record(facet, tile[0], tile[1], to_facet, after[0], after[1], after[2])
        log(f"teleported: stepping onto {tuple(tile)} put us at {tuple(after[:3])} (facet {to_facet}); "
            f"remembered, replanning")

    def teleporter_tiles(self, facet) -> set:
        """Known teleporter tiles on facet: TELEPORTER_SEEDS, the memory store's, this session's."""
        facet = 0 if facet is None else facet
        s = self._teleporters.get(facet)
        if s is None:
            seeds = [t for t in teleporter_seeds() if t["facet"] == facet]
            to = {tuple(t["from"]): tuple(t["to"]) for t in seeds}
            src = self._source
            if hasattr(src, "teleporters"):
                to.update({tuple(k): tuple(v) for k, v in src.teleporters(facet).items()})
            self._tele_to[facet] = to
            # a seed's `dirs` / `z` say it fires one way only; the store's rows (learnt by a step that fired) don't
            # carry that, so the seed's rule stands for its tile
            self._one_way[facet] = {tuple(t["from"]): (set(t["dirs"]) if t.get("dirs") is not None else None,
                                                       tuple(t["z"]) if t.get("z") is not None else None)
                                    for t in seeds if t.get("dirs") is not None or t.get("z") is not None}
            s = self._teleporters[facet] = set(to)
        return s

    def landings(self, facet) -> dict:
        """{(x, y): (to_facet, x, y, z)}: where each known teleporter on facet puts us (teleporter_tiles' sources)."""
        self.teleporter_tiles(facet)
        return self._tele_to[0 if facet is None else facet]

    def one_way(self, facet) -> dict:
        """The known one-way teleporter tiles on facet: {(x, y): (dirs, (z0, z1))} (pathfind.fires). A walk crosses
        one the way it doesn't fire; only a walk aimed at it steps onto it the way it fires."""
        self.teleporter_tiles(facet)
        return self._one_way[0 if facet is None else facet]

    def teleporter_walls(self, facet) -> set:
        """The known teleporter tiles no walk crosses: all but the one-way ones (Mover.plan passes those to the
        planner as one-way)."""
        return self.teleporter_tiles(facet) - set(self.one_way(facet))

    def step_fires(self, facet, tile, d: int, z) -> bool:
        """Whether a step in direction `d` onto `tile`, landing at `z` (None: not known), would teleport us, as far as
        we know: a one-way tile by its rule (an unknown height: it may), any other known teleporter always."""
        tile = tuple(tile)
        if tile not in self.teleporter_tiles(facet):
            return False
        rule = self.one_way(facet).get(tile)
        if rule is None:
            return True
        return pathfind.fires(rule, d, z) if z is not None else (rule[0] is None or d in rule[0])

    def step_back(self, before, before_facet, label) -> bool:
        """After a teleport the walk didn't aim at: a known teleporter within STEP_BACK_R of where it put us
        whose destination is within STEP_BACK_R of where we were, stepped onto at once (live 20261015_115604:
        a Stationary Penalty walk took Logan up the Mausoleum stairs; the walk found no route on level 2,
        the run stopped there and an abomination killed him). None known: the tile it put us on is tried, a step
        off it and back on, as a player finds a room's way out (live 2026-10-24 12:22:36: a step off the tank
        onto (5242, 612) put Logan in Maus 3's mini-boss room at (5242, 587), "no known way back", and he stood
        there under the custodian until the user stepped him off and back onto it, out at (5243, 612)). A tile
        we stand on is stepped off and back onto. True when we are back."""
        st = self.link.state()
        here, facet = self.link.pos(st), st["world"]["self"].get("map")
        if facet == before_facet and cheb(here, before) < STEP_BACK_MIN:
            return False
        tiles = self.teleporter_tiles(facet)
        back = [t for t, to in self._tele_to.get(0 if facet is None else facet, {}).items()
                if cheb(t, here) <= STEP_BACK_R and to[0] == (before_facet or 0) and cheb(to[1:3], before) <= STEP_BACK_R]
        probe = not back
        if probe:
            t = tuple(here[:2])
            log(f"{label}: teleported to {t}; no known way back: stepping off it and back on")
            tiles.add(t)                        # the walk onto it means to go through: no step back from there
        else:
            t = min(back, key=lambda t: cheb(t, here))
            log(f"{label}: an unplanned teleport to {tuple(here[:2])}; stepping back through {t}")
        sticky, walled, outer = self.sticky, self.walled, self._back_to
        self._back_to = (tuple(before[:2]), before_facet or 0)
        try:
            if tuple(here[:2]) == t:
                self.walk_to(None, 0, f"{label}: off {t}", goal_fn=lambda p: cheb(p, t) == 1, max_moves=2,
                             urgent=True)
            self.walk_to(lambda: t, 0, f"{label}: back", max_moves=2 * STEP_BACK_R, urgent=True)
        except Abort as e:
            log(f"{label}: stepping back: {e}")
        finally:
            self.sticky, self.walled, self._back_to = sticky, walled, outer
            if probe and t not in self._tele_to.get(0 if facet is None else facet, {}):
                tiles.discard(t)                # it didn't teleport us: an ordinary tile
        now = self.link.pos(self.link.state())
        return cheb(now, before) <= STEP_BACK_R

    def teleporter_way(self, st, goal, skip=()):
        """No route from where we stand to `goal` (the planner never routes over a teleporter): a way out through a
        known one, as a player leaves a side room by its door. The known teleporters within TELE_WAY_R landing on this
        facet (none in `skip`) that a route of at most TELE_WAY_STEPS reaches (the one we stand on: off it and back on,
        2 steps), nearest by route first; the first whose landing has a route to `goal` -> (its tile, its
        landing (facet, x, y, z)), else None. Live 2026-11-04 21:35:33-21:37:10 (hunt-20261104-211543-d101, then the
        --go-home run hunt-20261104-213625-eb1f): Logan in Maus 3's mini-boss room at (5242, 587), "patrol to (5258,
        628): no route", the recall refused there, the custodian killed him; (5243, 587) beside him led to (5243, 612)."""
        here = tuple(self.link.pos(st)[:2])
        facet = st["world"]["self"].get("map")
        f = 0 if facet is None else facet
        self.teleporter_tiles(facet)
        near = []
        for t, to in self._tele_to.get(f, {}).items():
            if t in skip or to[0] != f or cheb(t, here) > TELE_WAY_R:
                continue
            if t == here:
                near.append((2, t, to))
            elif (path := self.plan(st, nav.within(t, 0), mobiles=False, max_steps=TELE_WAY_STEPS)[0]) is not None:
                near.append((len(path) - 1, t, to))
        for _, t, to in sorted(near):
            there = {**st, "movement": {**st["movement"], "pos": [to[1], to[2], to[3]]}}
            if self.plan(there, goal, mobiles=False)[0] is not None:
                return t, to
        return None

    def through_teleporter(self, way, label: str, urgent: bool = False) -> bool:
        """Onto the known teleporter of `way` (teleporter_way), off it first when we stand on it (a teleporter fires on
        the step onto it; live 2026-10-24 12:23:00 the user stepped Logan off (5242, 587) and back on, out at (5243,
        612)). The calling walk's sticky route and walled doors are kept. True when it put us within STEP_BACK_R of its
        landing."""
        t, to = way
        here = tuple(self.link.pos(self.link.state())[:2])
        log(f"{label}: no route from {here}; out through the teleporter at {t} (to {tuple(to[1:3])})")
        sticky, walled = self.sticky, self.walled
        try:
            if here == t:
                self.walk_to(None, 0, f"{label}: off {t}", goal_fn=lambda p: cheb(p, t) == 1, max_moves=2,
                             urgent=urgent, max_route=2)
            self.walk_to(lambda: t, 0, f"{label}: out", max_moves=TELE_WAY_STEPS + 2, urgent=urgent,
                         max_route=TELE_WAY_STEPS)
        except Abort as e:
            log(f"{label}: out through {t}: {e}")
        finally:
            self.sticky, self.walled = sticky, walled
        now = self.link.state()
        return (now["world"]["self"].get("map") or 0) == to[0] and cheb(self.link.pos(now), to[1:3]) <= STEP_BACK_R

    def occupied(self, st=None) -> set:
        """Tiles currently occupied by other mobiles."""
        st = st or self.link.state()
        me = st["movement"]["self_serial"]
        return {(m["x"], m["y"]) for key, m in st["world"]["mobiles"].items()
                if m.get("x") is not None and serial_of(key) != me}

    # ---------------------------------------------------------------- map
    def walk_map(self, st, skip=()):
        """pathfind.Walk for the player's facet, or None (no map data there).
        Ground items from the world model are added as dynamic objects (but those whose
        world key is in `skip`); the doors of houses we're not shut in are locked
        (Walkers.get `inside`)."""
        if not self.use_map:
            return None
        items = st["world"]["items"]
        return self.walkers.get(st["world"]["self"].get("map"),
                                pathfind.ground_items(v for k, v in items.items() if k not in skip),
                                inside=tuple(self.link.pos(st)[:3]))

    @staticmethod
    def fields(st) -> dict:
        """Spell fields on the ground now (FIELD_GRAPHICS): world key -> item."""
        return {k: it for k, it in st["world"]["items"].items()
                if it.get("graphic") in FIELD_GRAPHICS and it.get("container") is None and it.get("x") is not None}

    @staticmethod
    def fields_on(path, fields: dict) -> list:
        """[(key, item)] of the `fields` a route of (x, y) tiles runs into, in route order: on a
        tile it steps onto, or on a corner tile of a diagonal step (an Impassable field there
        refuses the diagonal, pathfind.Walk.can_walk)."""
        at = {}
        for k, it in fields.items():
            at.setdefault((it["x"], it["y"]), []).append((k, it))
        out, seen = [], set()
        for a, b in zip(path, path[1:]):
            tiles = [tuple(b)]
            if a[0] != b[0] and a[1] != b[1]:
                tiles += [(b[0], a[1]), (a[0], b[1])]
            for t in tiles:
                for k, it in at.get(t, ()):
                    if k not in seen:
                        seen.add(k)
                        out.append((k, it))
        return out

    def step_walkable(self, st, cur, z, d) -> bool:
        """The client's own check right before a step: walkable from (cur, z) in
        direction d with the ground items the world model has *now* (objects that
        arrived after the plan count). True when there is no map for the facet."""
        walk = self.walk_map(st)
        return walk is None or walk.can_walk(cur[0], cur[1], z, d) is not None

    def door_at(self, tile, st=None, z=None) -> bool:
        """A ground item that is a door (tiledata Door flag, or classic door art)
        stands on `tile` (world model), within 15 z of `z` when given (the
        client's auto-open test)."""
        st = st or self.link.state()
        td = uomap.tiledata() if self.use_map else None
        for it in st["world"]["items"].values():
            if it.get("container") is None and (it.get("x"), it.get("y")) == tuple(tile):
                if z is not None and it.get("z") is not None and abs(it["z"] - z) > 15:
                    continue
                g = it.get("graphic")
                if g in DOOR_GRAPHICS or (td is not None and g is not None and td.item(g)
                                          and td.item(g).flags & uomap.DOOR):
                    return True
        return False

    def moongate_at(self, tile, st=None, z=None) -> bool:
        """A moongate (moongate_item) stands on `tile` (world model), within 15 z of `z` when given. Player-cast
        gates come and go, so this reads the world model of the moment."""
        st = st or self.link.state()
        for it in st["world"]["items"].values():
            if it.get("container") is None and (it.get("x"), it.get("y")) == tuple(tile):
                if z is not None and it.get("z") is not None and abs(it["z"] - z) > 15:
                    continue
                if self.moongate_item(it):
                    return True
        return False

    def moongate_item(self, it: dict) -> bool:
        """`it` is a moongate: tiledata name "moongate", or MOONGATE_GRAPHICS without tiledata."""
        td = uomap.tiledata() if self.use_map else None
        g = it.get("graphic")
        return g in MOONGATE_GRAPHICS or (td is not None and g is not None and td.item(g)
                                          and "moongate" in (td.item(g).name or "").lower())

    def close_gate_gumps(self, mark: int, tile, label: str) -> int:
        """The route passed over the moongate on `tile`: close the gump(s) it
        opened since event `mark` (the step that landed there), as a player
        right-clicks a popup away after a look: the stock 0xB1 with button 0
        (actions.gump_reply; the proxy closes the client's copy). Only gumps still
        open that a client can close: never the captcha, a noclose gump or one
        without reply buttons (the decoy shape). Returns how many were closed."""
        def opened():
            return [ev for ev in self.link.events[mark:] if ev.get("ev") == "gump_open"]
        if self.link.wait(lambda s: opened(), timeout=GATE_GUMP_WAIT_S) is None:
            return 0
        self.human.wait("menu")
        live = {(serial_of(g["serial"]), serial_of(g["gump_id"])): g
                for g in self.link.state()["world"].get("gumps") or [] if g.get("open")}
        closed = 0
        for ev in opened():
            key = (serial_of(ev["serial"]), serial_of(ev["gump_id"]))
            g = live.pop(key, None)              # pop: one reply per gump
            if g is None:                        # answered in the client meanwhile, or gone
                continue
            layout = g.get("layout") or ""
            if key[1] == CAPTCHA_GUMP_ID or "noclose" in layout.lower() or not parse_layout(layout)["buttons"]:
                continue
            log(f"{label}: closing gump 0x{key[1]:08X} from the moongate at {tuple(tile)} (passing through)")
            self.link.act(actions.gump_reply(key[0], key[1], 0, layout, g.get("lines") or []))
            self.gate_gumps_closed += 1
            closed += 1
        return closed

    def _open_ahead(self, tile, z, opened: dict, label: str, st=None):
        """The client's auto-open: facing a door on the next tile (right after the
        turn or step that faces it), the stock open-door request, once per door per
        route (PlayerMobile.TryOpenDoors on direction/position change). The client's
        own Auto Open Doors must be off: it follows the character (per-step
        re-anchor) and would send a second request that shuts the door again.
        `opened`: door tile -> len(link.events) when its request went out (door_refused)."""
        if not self.doors or tile in opened or not self.door_at(tile, st, z):
            return
        opened[tile] = len(self.link.events)
        log(f"{label}: facing the door at {tile}; opening it")
        self.link.act(actions.open_door())
        self.doors_opened += 1

    def door_refused(self, mark: int) -> bool:
        """The server refused an open-door request since event `mark` (DOOR_REFUSED_CLILOC)."""
        return any(ev.get("ev") == "cliloc" and ev.get("cliloc") == DOOR_REFUSED_CLILOC
                   for ev in self.link.events[mark:])

    def _wall_door(self, tile, label: str, why: str):
        """A door we may not use: its tile, and the door leaves next to it (a double door; a
        house's doors share its access rule [INFERENCE: RunUO BaseHouse.CheckAccess]), are walls
        for the rest of this walk_to. Not remembered past it (user, 2026-10-11). Inside a known dungeon
        (escape.dungeon_at) it is a locked cell door, the same for everyone: a wall for every walk from now on
        (locked_walls; live 2026-12-18 21:06-21:29 Time Dungeon 1's cells at (7338, 1166) and (7346-7347, 1182) were
        tried on every patrol to the waypoints behind them)."""
        import escape                   # escape imports this module
        st = self.link.state()
        leaves = {tile} | {n for n in (nav.step(tuple(tile), d) for d in range(8)) if self.door_at(n, st)}
        self.walled |= leaves
        if escape.dungeon_at(tile, st["world"]["self"].get("map")) is not None:
            self.locked_doors.append((tuple(tile), frozenset(leaves)))
            self.locked_walls |= leaves
            log(f"{label}: the door at {tuple(tile)} {why}; a locked dungeon door: a wall from now on "
                f"({sorted(leaves)})")
            return
        log(f"{label}: the door at {tuple(tile)} {why}; a wall for this walk ({sorted(leaves)})")

    def pace(self, run: bool, st=None):
        """Wait until the next step is due at the stock held-key cadence, mounted or
        not as the proxy's world model says (state `movement.mounted`, the same
        source as its pacing floor)."""
        st = st or self.link.state()
        self.human.pace_step(run, self.sent_at, bool(st["movement"].get("mounted")))

    def _try_door(self, cur, d, run, urgent: bool = False) -> bool:
        """A door still denied the step (closed again, or unseen): after a player's
        reaction time (none in an urgent walk), send the open-door request once more and
        retry the move. True if the retry moved. A retry that only turned us (the denial
        left us facing elsewhere: live 2026-10-24 00:40:30.78, the server's 0x21 kept the
        old facing) is sent once more."""
        log(f"move {d} from {cur} blocked by a door; opening it")
        if not urgent:
            self.human.wait("read")
        self.link.act(actions.open_door())
        self.doors_opened += 1
        self.pace(run)
        outcome = self.step(d, run)
        if outcome == "turned":
            self.pace(run)
            outcome = self.step(d, run)
        return outcome == "moved"

    def _sidestep(self, cur, avoid, run, walk=None, z=0) -> bool:
        """Human wander: one step onto a walkable neighbour off the route."""
        occupied = self.occupied()
        if walk is not None:
            options = [(x, y) for x, y, _ in filter(None, (walk.can_walk(cur[0], cur[1], z, d)
                                                             for d in range(8)))]
        else:
            options = [nav.step(cur, d) for d in range(8)
                       if (cur, d) not in self.mem.blocked and nav.step(cur, d) in self.mem.tiles]
        st = self.link.state()
        tele = self.teleporter_tiles(st["world"]["self"].get("map"))
        options = [t for t in options if t not in occupied and t not in avoid and t not in tele
                   and not self.moongate_at(t, st)]
        if not options:
            return False
        side = self.human.choice(options)
        d = nav.direction(cur, side)
        outcome = self.step(d, run)
        if outcome == "turned":
            self.pace(run, st)
            outcome = self.step(d, run)
        if outcome == "moved":
            self.mem.add_step(cur, tuple(self.link.pos()[:2]))
            return True
        return outcome in ("teleported", "steered")

    def mem_for(self, facet) -> nav.WalkMemory:
        """Session walk memory for the 2D fallback planner on `facet`: the durable
        store's projection (docs/MEMORY.md) plus what this session learned."""
        facet = 0 if facet is None else facet
        m = self._mems.get(facet)
        if m is None:
            src = self._source
            m = src.walk_memory(facet) if hasattr(src, "walk_memory") else src
            self._mems[facet] = m
        return m

    def plan(self, st, goal, mobiles: bool = True, max_steps: int | None = None, through_fields: bool = False,
             refused: bool = True, items: bool = True):
        """(path of (x, y) tiles including the start, walk or None). Also points
        self.mem at the current facet's walk memory. Mobiles' tiles cost
        MOBILE_COST_X (shove through them if going around is longer); tiles
        where a shove was denied in the last SHOVE_RETRY_S are walls unless
        mobiles=False (is the route only temporarily cut?). A change of direction costs
        TURN_COST more (from our facing on), so straight runs win among equal routes.
        `max_steps`: the map planner looks only for routes that short (None when there's
        none). A long map search runs the guard every pathfind.TICK_EVERY expansions, so a
        threat raises out of it instead of waiting for the search to end. Spell fields
        (fields) and doors that refused us (walled) are walls; `through_fields`: as if the
        fields weren't there (would a dispel open the way?). `refused=False`: as if the steps the
        server refused on walkable tiles (denied_t) hadn't been (the way past a mobile that stopped us). `items=False`: the
        map alone, as if no ground item lay anywhere (shut_by)."""
        pos = st["movement"]["pos"]
        cur = (pos[0], pos[1])
        occ = self.occupied(st) - {cur}
        now = time.monotonic()
        hard = {t for t in occ if now - self.shove_denied.get(t, -1e9) < SHOVE_RETRY_S} if mobiles else set()
        facing = pos[3] if len(pos) > 3 else None
        sticky = self.sticky

        def cost(a, b):
            return ((MOBILE_COST_X if b in occ else 1.0)
                    * (self.danger_cost(b) if self.danger or self.danger_tiles or self.avoid or self.aside else 1.0)
                    * (STICKY_X if sticky and b not in sticky else 1.0))

        facet = st["world"]["self"].get("map")
        self.mem = self.mem_for(facet)
        # never walk over a known teleporter tile by accident (only onto one as the goal)
        goal_tile = getattr(goal, "center", None) if getattr(goal, "radius", None) == 0 else None
        # one-way teleporters (Shadowspire's strips) go to the map planner as such: crossed the way they don't fire
        one_way = self.one_way(facet)
        hard = hard | (self.teleporter_walls(facet) - {goal_tile}) | self.walled | self.locked_walls \
            | (self.traps - {goal_tile, cur})
        fields = self.fields(st)
        if not through_fields and items:
            hard |= {(it["x"], it["y"]) for it in fields.values()}
        walk = self.walk_map(st, skip=st["world"]["items"] if not items else fields if through_fields else ())
        if walk is not None:
            for edge in [e for e, t in self.denied_t.items() if now - t > DENY_RETRY_S]:
                self.denied.discard(edge)
                del self.denied_t[edge]
            start = (pos[0], pos[1], pos[2])
            moves = self.denied if refused else self.denied - self.denied_t.keys()
            expand = DANGER_MAX_EXPAND if self.danger or self.danger_tiles or self.avoid or self.aside \
                else pathfind.MAX_EXPAND
            path = pathfind.plan(walk, start, goal,
                                 blocked_moves=moves, occupied=hard, cost_scale=cost, max_steps=max_steps,
                                 tick=lambda: self.guard(self.link.state()), max_expand=expand,
                                 turn_cost=TURN_COST, facing=facing, fall_cost=FALL_COST,
                                 one_way=one_way, aim=goal_tile)
            if path is None and self.denied_t:
                # live 2026-10-17 11:12:45: one step south refused at a one-tile passage (a player stepped onto it),
                # kept as a wall, and no route anywhere for minutes; the map says those steps go: try them again
                log(f"no route from {cur} past {len(self.denied_t)} step(s) the server refused on walkable "
                    f"tiles; trying them again")
                self.denied.difference_update(self.denied_t)
                self.denied_t.clear()
                path = pathfind.plan(walk, start, goal,
                                     blocked_moves=self.denied, occupied=hard, cost_scale=cost, max_steps=max_steps,
                                     tick=lambda: self.guard(self.link.state()), max_expand=expand,
                                     turn_cost=TURN_COST, facing=facing, fall_cost=FALL_COST,
                                     one_way=one_way, aim=goal_tile)
            pool = set() if through_fields else {(it["x"], it["y"]) for it in fields.values()
                                                 if it.get("graphic") == LAVA_POOL}
            if path is None and pool:
                # no way round a lava pool (LAVA_POOL): through it, the other fields still walls
                path = pathfind.plan(walk, start, goal,
                                     blocked_moves=self.denied, occupied=hard - pool, cost_scale=cost,
                                     max_steps=max_steps, tick=lambda: self.guard(self.link.state()), max_expand=expand,
                                     turn_cost=TURN_COST, facing=facing, fall_cost=FALL_COST,
                                     one_way=one_way, aim=goal_tile)
                if path is not None and any(cheb(path[-1], t) <= 1 for t in pool):
                    path = None                          # a goal in the pool itself (its corpse): not into it
                if path is not None and not self.through_pool:
                    log(f"no route from {cur} round the lava pool ({len(pool)} tiles in view): through it")
                self.through_pool = pool if path is not None else set()
            elif not through_fields:
                self.through_pool = set()
            if path is None:
                return None, walk
            self.plan_z = {(x, y): z for x, y, z in path}
            return [(x, y) for x, y, _ in path], walk
        # walk memory has no heights or step rules: a one-way teleporter is a wall there, as any other
        path = nav.plan(self.mem, cur, goal, extra_blocked=hard | (set(one_way) - {goal_tile}), cost_scale=cost,
                        turn_cost=TURN_COST, facing=facing)
        if path is None:
            return None, None
        self.plan_z = {}
        return path, None

    def walk_to(self, center_fn, radius: int, label: str, max_moves: int | None = None, z_ok=None, gate=None,
                goal_fn=None, urgent: bool = False, stop=None, max_route: int | None = None,
                mobile_wait: float | None = None, run: bool = True, retarget: bool = False):
        """Walk until within `radius` (Chebyshev) of center_fn(), re-evaluated
        on every replan (NPCs wander); `retarget`: also before every step, and a new center plans the route to it from
        where we stand with no stop (the crawl's patrol going on to its next waypoint, crawl.Crawl.chain); such a
        replan resets the walk's step, replan and circling counts, a new walk in all but the pause. `z_ok(z)` also
        requires the standing
        height (same level as the target, not a cave below or a floor above);
        only the map planner can honour it. `gate`: the (x, y) whose moongate this
        walk means to use (a gate there or not: the caller may not see it yet); its
        gump is left for the caller. Every other moongate the route steps onto gets
        its gump closed (close_gate_gumps).
        `goal_fn`: a goal predicate (e.g. nav.any_of) used instead of
        center_fn/radius; center_fn may then be None. `urgent`: a flight, with no
        pauses, sidesteps or reading waits, running whenever stamina allows.
        `stop(state)`: checked before planning and before every step; a truthy
        answer ends the walk there (a patrol meeting something to do), and is
        returned. `max_moves`: abort after this many steps; None (the default,
        user decision 2026-10-03) walks as far as the route goes; the replan
        cap still ends walks that make no progress. `max_route`: a map-planned route longer than
        this many steps raises Abort("... detour ...") before a step of it is taken (a walk-memory
        route keeps to tiles walked before, so its length says nothing about a detour). None when
        the walk arrived. A danger replan favours the route it leaves (sticky, STICKY_X); a walk
        that keeps replanning round creatures without getting nearer is boxed in (Abort). A door
        the server refuses (DOOR_REFUSED_CLILOC, or still denied after a second open request) is a
        wall until the walk ends (walled); spell fields are walls, dispelled when they cut the
        route and there's no way round (Mover `dispel`). `mobile_wait`: how long a route cut only by
        mobiles we can't shove waits for them to move (after a stamina potion when short; None:
        MOBILE_WAIT_S), then WalkFailed; 0 fails at once (a fight's step away: standing there waiting is
        the worst of it, live 2026-10-15 22:57:56 and simulator fight1822 seed 5, a retreat 'waiting'
        until dead). `run`: False walks every step (the Hunting Grounds' stealth: a running step reveals; runs are
        the default, the client's Always Run)."""
        self.sticky = set()
        self.walled = set()
        outer = self.route
        self.walks += 1
        try:
            return self._walk_to(center_fn, radius, label, max_moves, z_ok, gate, goal_fn, urgent, stop, max_route,
                                 MOBILE_WAIT_S if mobile_wait is None else mobile_wait, run, retarget)
        finally:
            self.walks -= 1
            self.sticky = set()
            self.walled = set()
            self.route = outer

    def shut_by(self, st, goal, max_route: int | None = None) -> str | None:
        """What shuts every route to `goal` when the map alone has one: the impassable ground items (tiledata) on the
        route the map alone gives, as "a portcullis on (7585, 2103), (7586, 2103)"; None when the map alone has no
        route either (or no map here), or no such item lies on it."""
        path, walk = self.plan(st, goal, mobiles=False, max_steps=max_route, items=False)
        if path is None or walk is None:
            return None
        on = set()
        for a, b in zip(path, path[1:]):
            on.add(tuple(b))
            if a[0] != b[0] and a[1] != b[1]:
                on |= {(b[0], a[1]), (a[0], b[1])}       # a diagonal's corners (pathfind.Walk.can_walk)
        names = collections.defaultdict(set)
        for it in st["world"]["items"].values():
            if it.get("container") is None and it.get("x") is not None and (it["x"], it["y"]) in on \
                    and it.get("graphic") is not None:
                tile = walk.td.item(it["graphic"])
                if tile is not None and tile.flags & uomap.IMPASSABLE:
                    names[tile.name or f"0x{it['graphic']:04X}"].add((it["x"], it["y"]))
        if not names:
            return None
        return "; ".join(f"a {n} on {', '.join(map(str, sorted(ts)))}" for n, ts in sorted(names.items()))

    def _clear_fields(self, st, goal, max_route, cur, label: str, dispelled: set) -> bool:
        """No route (within max_route): if one runs through spell fields, dispel the first field on
        it not tried in this walk_to (Mover `dispel`), then look for it to go (FIELD_GONE_WAIT_S).
        True when a dispel went out (replan); False: fields aren't what cuts the route, none is left
        to try, or the cast didn't go out."""
        if self.dispel is None:
            return False
        fields = self.fields(st)
        if not fields:
            return False
        path, _ = self.plan(st, goal, mobiles=False, max_steps=max_route, through_fields=True)
        if path is None:
            return False
        todo = [(k, it) for k, it in self.fields_on(path, fields)
                if serial_of(k) not in dispelled and it.get("graphic") != LAVA_POOL]    # a pool is no spell field
        if not todo:
            return False
        key, it = todo[0]
        serial = serial_of(key)
        dispelled.add(serial)
        log(f"{label}: route from {cur} cut by a field at ({it['x']}, {it['y']}) (0x{serial:08X}, graphic "
            f"0x{it['graphic']:04X}); {len(path) - 1} steps through it; dispelling it")
        if not self.dispel(serial, it):
            log(f"{label}: the dispel didn't go out")
            return False
        gone = self.link.wait(lambda s: key not in s["world"]["items"], timeout=FIELD_GONE_WAIT_S, poll=0.05)
        log(f"{label}: the field at ({it['x']}, {it['y']}) {'is gone' if gone is not None else 'is still there'}; "
            f"replanning")
        return True

    def _walk_to(self, center_fn, radius, label, max_moves, z_ok, gate, goal_fn, urgent, stop, max_route, mobile_wait,
                 run=True, retarget=False):
        gate = tuple(gate) if gate is not None else None
        replans = 0
        best_route, stalled = None, 0  # danger replans since the planned route last got shorter (boxed in)
        committed_until = 0            # self.steps up to which a danger replan's route is kept (DANGER_COMMIT_STEPS)
        start_steps = self.steps
        start_blocked = self.blocked_count   # --max-blocked is per walk: a run's total grows for hours
        opened = {}                  # door tile -> event mark of its open request in this walk (_open_ahead)
        dispelled = set()            # field serials a dispel was tried on in this walk (_clear_fields)
        # run: the client's Always Run is on, so a player never walks a route (except a stealth walk: walk_to's run)
        mobile_wait_until = None
        detour_since = None          # monotonic time this walk began waiting on a way a mobile cut (DETOUR_WAIT_S)
        visits = collections.Counter()   # tile -> times this walk stepped onto it (WALK_REVISITS)
        took = set()                 # teleporters this walk took (or tried) for want of a route (teleporter_way)
        while True:
            st = self.link.state()
            if self.guard(st):
                st = self.link.state()           # the guard acted (the hunt's potion on the way out): read again
            self.replan_requested = False        # this plan sees whatever the guard just set
            if stop is not None and (why := stop(st)):
                return why
            cur = tuple(self.link.pos(st)[:2])
            aim = tuple(center_fn()[:2]) if retarget and goal_fn is None else None
            goal = goal_fn if goal_fn is not None else nav.within(tuple(center_fn()), radius, z_ok)
            if goal(cur) and (z_ok is None or self.walk_map(st) is None or z_ok(self.link.pos(st)[2])):
                log(f"{label}: arrived at {cur}")
                return
            path, walk = self.plan(st, goal, max_steps=max_route)
            route_z = self.plan_z         # the route's map z per tile (a fall: fell), before a stop() plans again
            if path is None:
                if self.plan(st, goal, mobiles=False, max_steps=max_route)[0] is None:
                    if self._clear_fields(st, goal, max_route, cur, label, dispelled):
                        continue
                    # a side room whose way back is a known teleporter (Maus 3's mini-boss room): through it, then on;
                    # not for a short walk (max_route) nor inside a step back (its own aim)
                    if max_route is None and self._back_to is None \
                            and (way := self.teleporter_way(st, goal, took)) is not None:
                        took.add(way[0])
                        self.through_teleporter(way, label, urgent)
                        continue
                    if (what := self.shut_by(st, goal, max_route)) is not None:
                        raise WalkShut(f"{label}: no route from {cur}: shut by {what}", what)
                    if max_route is not None and walk is not None:
                        raise WalkFailed(f"{label}: no route within {max_route} steps from {cur} (a longer detour, "
                                         f"if any)")
                    raise WalkFailed(f"{label}: no route from {cur}")
                now = time.monotonic()
                if self._refreshed(label):
                    continue                 # full stamina: the denied tiles are tried again
                hits = (st["world"].get("self") or {}).get("hits")
                if mobile_wait_until is None:
                    if mobile_wait <= 0:
                        raise WalkFailed(f"{label}: route from {cur} cut by mobiles we couldn't shove")
                    mobile_wait_until, wait_hits = now + mobile_wait, hits
                    log(f"{label}: route from {cur} cut by mobiles we couldn't shove; waiting")
                elif now > mobile_wait_until:
                    raise WalkFailed(f"{label}: route from {cur} cut by mobiles for {mobile_wait:.0f} s")
                elif not urgent and hits is not None and wait_hits is not None and hits < wait_hits:
                    # hit while standing there: the caller's ticks (heals, the pets, a leave) come first
                    raise WalkFailed(f"{label}: route from {cur} cut by mobiles; hurt waiting ({wait_hits} -> {hits})")
                if urgent:
                    time.sleep(0.05)         # a poll interval, not a player's pause
                else:
                    self.human.wait("between")
                continue
            if walk is not None and mobile_wait > 0 and (self.denied_t or any(
                    time.monotonic() - t < SHOVE_RETRY_S for t in self.shove_denied.values())) \
                    and (detour_since is None or time.monotonic() - detour_since < DETOUR_WAIT_S) \
                    and self.blocked_count - start_blocked < self.max_blocked // 2:
                short = self.plan(st, goal, mobiles=False, max_steps=max_route, refused=False)[0]
                if short is not None and len(path) - 1 > DETOUR_WAIT_X * (len(short) - 1) + DETOUR_WAIT_SLACK:
                    now = time.monotonic()
                    if detour_since is None:
                        detour_since = now
                        log(f"{label}: a {len(path) - 1}-step detour from {cur} round a mobile on the "
                            f"{len(short) - 1}-step way; waiting up to {DETOUR_WAIT_S:.0f} s for the way to clear")
                    # short of stamina: a stamina potion first, so the shove through makes the short way (user
                    # 2026-12-05: "It should have just drunk to make the shortest path walkable")
                    if self._refreshed(label) or self._retry_refused(st, now, label):
                        continue
                    if urgent:
                        time.sleep(DETOUR_POLL_S)    # a poll interval, not a player's pause
                    else:
                        self.human.wait("between")
                    continue
            mobile_wait_until = None
            self.route = [tuple(t[:2]) for t in path]
            if max_route is not None and walk is not None and len(path) - 1 > max_route:
                raise WalkFailed(f"{label}: only a {len(path) - 1}-step detour from {cur} (more than {max_route})")
            if best_route is None or len(path) < best_route:
                best_route, stalled = len(path), 0
            log(f"{label}: route {len(path) - 1} steps from {cur}{'' if run else ' (walking)'}"
                f"{'' if walk is not None else ' [walk memory]'}")
            replan = False
            danger_replan = False
            retargeted = False            # the center moved (retarget): a new walk from here, no failure counted
            zone_moved = False            # a guard reported a new or moved zone since this plan
            for i, nxt in enumerate(path[1:], start=1):
                st = self.fresh_state()
                if stop is not None and (why := stop(st)):
                    return why
                pos = self.link.pos(st)
                cur, z = (pos[0], pos[1]), pos[2]
                if aim is not None and tuple(center_fn()[:2]) != aim:
                    retargeted = replan = True
                    break
                if cheb(cur, nxt) != 1:
                    # moved off the plan by something other than this walk (live 20261015_171928
                    # 18:57:40: the user's own client steps mid-walk); plan again from here
                    log(f"{label}: at {cur}, off the planned route (next {nxt}); replanning")
                    replan = True
                    break
                d = nav.direction(cur, nxt)
                occupied_at_step = self.occupied(st)       # who stood there when we tried (a shove)
                if walk is not None and not self.step_walkable(st, cur, z, d):
                    # an object arrived after the plan (live 20260930_182751: a barrel). The stock
                    # client checks every step (PlayerMobile.Walk -> CanWalk) and sends nothing
                    self.refused_steps += 1
                    self.denied.add((cur[0], cur[1], d))           # plan around it (nothing was sent)
                    log(f"{label}: step {d} from {cur} now blocked (an object arrived after the plan); "
                        f"replanning without sending it")
                    replan = True
                    break
                if nxt in {(it["x"], it["y"]) for it in self.fields(st).values()} - self.through_pool:
                    # a field cast on the route after the plan: it goes away, so no lasting deny
                    self.refused_steps += 1
                    log(f"{label}: a field lies on {nxt} now; replanning without stepping into it")
                    replan = True
                    break
                if nxt in opened and self.door_refused(opened[nxt]):
                    self._wall_door(nxt, label, "refused to open (cliloc 1061637)")
                    replan = True
                    break
                if pos[3] == d:              # already facing it (e.g. at the start of a route)
                    self._open_ahead(nxt, z, opened, label, st)
                if self.held(st):            # held in place: the step would be denied; wait, then plan again
                    if why := self.wait_held(label, stop):
                        return why
                    replan = True
                    break
                if self.unload is not None and self.overloaded(st) and self.shed(st):
                    # over the weight limit every step is denied: weight shed (the host's unload), plan again. Nothing
                    # shed: the step goes out and its denial counts as before (the walk's blocked limit ends it)
                    replan = True
                    break
                if urgent:
                    run = stamina_ok(st)
                self.pace(run, st)
                zp, zn = route_z.get(tuple(cur)), route_z.get(tuple(nxt))
                tele_known = self.step_fires(st["world"]["self"].get("map"), nxt, d, zn)
                drop = zp - zn if zp is not None and zn is not None else 0
                if drop > pathfind.FALL_DROP_Z:
                    # before the step: its hits arrive with the step's outcome, and the guard reads them in step()
                    self.fell = (time.monotonic(), tuple(nxt), drop)
                    log(f"{label}: a fall onto {tuple(nxt)} (z {zp} -> {zn}; no way down round it on this route)")
                outcome = self.step(d, run, st)
                if outcome == "turned":      # facing it now: the client's auto-open fires on the turn
                    self._open_ahead(nxt, z, opened, label)
                    self.pace(run, st)
                    outcome = self.step(d, run)
                walled = False               # the step was denied by a door we may not use
                if outcome == "blocked" and self.held(self.link.state()):
                    # the hold came with this step's denial: not a blocked tile or door (no deny memory, no count)
                    if why := self.wait_held(label, stop):
                        return why
                    replan = True
                    break
                if outcome == "blocked" and self.unload is not None and self.overloaded(self.link.state()) \
                        and self.shed(self.link.state()):
                    # the server said why with this step's denial: the weight, not the tile (no deny memory, no count)
                    replan = True
                    break
                if outcome == "blocked" and self.doors and self.door_at(nxt):
                    if nxt in opened and self.door_refused(opened[nxt]):
                        self._wall_door(nxt, label, "refused to open (cliloc 1061637)")
                        walled = True
                    else:
                        mark = len(self.link.events)
                        if self._try_door(cur, d, run, urgent):
                            outcome = "moved"
                        else:
                            self._wall_door(nxt, label, "refused to open (cliloc 1061637)" if self.door_refused(mark)
                                            else "still denies the step after opening it")
                            walled = True
                if outcome == "teleported":
                    # the walk's goal was a teleporter it knew (a walk-in, a step back): no undo. A goal tile that
                    # only turned out to be one (live 2026-10-24 12:22:36: an off-the-tank tile on a door) is undone
                    aimed = tele_known and goal_fn is None and radius == 0 and center_fn is not None \
                        and tuple(center_fn()[:2]) == tuple(nxt)
                    if aimed:
                        log(f"{label}: through the teleporter at {tuple(nxt)}")
                        return                          # replanning would aim back onto it from its far side
                    st_now = self.link.state()
                    here_now, facet_now = self.link.pos(st_now), st_now["world"]["self"].get("map") or 0
                    if self._back_to is not None and facet_now == self._back_to[1] \
                            and cheb(here_now, self._back_to[0]) <= STEP_BACK_R:
                        # a step back's walk crossed another teleporter that put us where the step back aims (live
                        # 2026-11-04 21:35:33: (5243, 587) put Logan at (5243, 612) beside where he was; a second
                        # step back through (5242, 612) took him into the mini-boss room again)
                        log(f"{label}: the teleporter at {tuple(nxt)} put us back at {tuple(here_now[:2])}")
                        return
                    self.step_back(cur, st["world"]["self"].get("map"), label)
                    if goal_fn is None and center_fn is not None and tuple(center_fn()[:2]) == tuple(nxt):
                        # a replan would take us onto it again, now as a teleporter it knows
                        raise WalkFailed(f"{label}: {tuple(nxt)} is a teleporter (it put us at "
                                         f"{tuple(self.link.pos(self.link.state())[:2])})")
                    replan = True
                    break
                if outcome == "steered":
                    replan = True                       # from where the user put us; no step memory, no visit
                    break
                if outcome == "moved":
                    after = self.fresh_state()
                    here = self.link.pos(after)
                    new = tuple(here[:2])
                    if cheb(cur, new) != 1:
                        # our step and the client's walks in one look (live hunt-20261130-151317-af02 16:50:11: the
                        # user steering Logan away from reds, (6946, 2060) -> (6948, 2059)): no step to remember
                        log(f"{label}: at {new} after the step from {cur}, moved by the client too; replanning")
                        replan = True
                        break
                    self.mem.add_step(cur, new)
                    visits[new] += 1
                    if visits[new] >= WALK_REVISITS:
                        raise WalkFailed(f"{label}: going round in circles (stood on {new} {visits[new]} times in "
                                         f"{self.steps - start_steps} steps)")
                    if new != gate and self.moongate_at(new, after, z=here[2]):
                        self.close_gate_gumps(self.step_mark, new, label)
                    if self.replan_requested:
                        zone_moved, self.replan_requested = True, False
                    ahead = DANGER_NEXT if self.steps < committed_until else DANGER_LOOKAHEAD
                    if zone_moved and new == nxt and any(
                            self.in_danger(t) or any(cheb(t, c) <= r for c, r in self.aside.values())
                            for t in path[i + 1:i + 1 + ahead]):
                        self.replan_requested = True      # a zone that moved since the plan is close ahead
                    if new != nxt or self.replan_requested:
                        if self.replan_requested:
                            log(f"{label}: danger ahead changed; replanning from {new}")
                            danger_replan = True      # not a failure: don't count it as one
                            self.sticky = set(path[i:])
                            self.sticky.add(new)
                            committed_until = self.steps + DANGER_COMMIT_STEPS
                        else:
                            log(f"{label}: landed on {new}, expected {nxt}; replanning")
                        self.replan_requested = False
                        replan = True
                        break
                    if max_moves is not None and self.steps - start_steps > max_moves:
                        raise WalkFailed(f"{label}: exceeded {max_moves} moves")
                    if i + 1 < len(path) and nav.direction(new, path[i + 1]) == d:
                        # landed facing the next tile: the client's auto-open fires on the step
                        self._open_ahead(path[i + 1], here[2], opened, label, after)
                    if urgent or self.danger or self.avoid or (self.no_idle is not None and self.no_idle(after)):
                        # no idling or sidesteps with a creature's zone set (live 2026-10-05, witcher_23: an
                        # 8.9 s walk pause with an air dragon closing in 10 tiles off, then its breath), or when
                        # the host says so (live 2026-10-17 19:04:08-15: ~7 s still 2 tiles from the leave gate
                        # while an apparition in war mode came 6 tiles onto us; dead at 19:04:18.7)
                        continue
                    self.human.after_step()
                    if len(path) - i > 3 and self.human.wander():
                        st = self.link.state()
                        if self._sidestep(new, set(path[i:i + 2]), run, walk, self.link.pos(st)[2]):
                            log(f"{label}: sidestepped at {new}; replanning")
                            break
                    continue
                self.blocked_count += 1
                if nxt in occupied_at_step:
                    self.shove_denied[nxt] = time.monotonic()
                    me = self.link.state()["world"]["self"]
                    log(f"{label}: shove into {nxt} denied (stamina {me.get('stam')}/{me.get('stam_max')}); "
                        f"replanning")
                    self._refreshed(label)
                elif not walled:
                    me = st["world"]["self"]
                    short = me.get("stam") is not None and bool(me.get("stam_max")) and me["stam"] < me["stam_max"]
                    if short and self._refreshed(label):
                        # refused short of stamina on a walkable tile: a mobile the world model didn't show yet, a
                        # shove the server refused; full now, the same step again (user 2026-12-05: "he should just
                        # drink to make the short route walkable", live 22:44:34 a mummy on the way to the gate)
                        log(f"{label}: move {d} from {cur} refused at stamina {me['stam']}/{me['stam_max']} "
                            f"({self.blocked_count} total); trying it again")
                    elif walk is not None:
                        edge = (cur[0], cur[1], d)               # z-aware plans; don't pollute 2D memory
                        self.denied.add(edge)
                        self.denied_t[edge] = time.monotonic()   # the map has it walkable: a mobile, likely (DENY_RETRY_S)
                        if short:
                            self.denied_short.add(edge)          # no potion: full stamina passes (_retry_refused)
                        log(f"{label}: move {d} from {cur} blocked ({self.blocked_count} total); replanning")
                    else:
                        self.mem.add_blocked(cur, d)
                        log(f"{label}: move {d} from {cur} blocked ({self.blocked_count} total); replanning")
                if self.blocked_count - start_blocked > self.max_blocked:
                    raise WalkFailed(f"{label}: too many blocked moves ({self.blocked_count - start_blocked} in this "
                                     "walk)")
                if not urgent:
                    self.human.wait("read")
                replan = True
                break
            if retargeted:
                replans, best_route, stalled, start_steps = 0, None, 0, self.steps
                visits.clear()
            elif replan and not danger_replan:
                replans += 1
            if danger_replan:
                stalled += 1
                if stalled > DANGER_STALL_REPLANS:
                    raise WalkFailed(f"{label}: boxed in by creatures ({stalled} replans round them without getting "
                                     f"nearer than {best_route - 1} steps)")
            if replans > 30:
                raise WalkFailed(f"{label}: too many replans")

    def _refreshed(self, label) -> bool:
        """Short of stamina to shove (live 22:57:56: a retreat denied at 15/25, 'cut by mobiles … waiting',
        dead a second later; user: "We carry stamina potions so if we get stamina limited and need to shove
        we can drink a pot"): the host's `refresh` (a stamina potion) when stamina is below max. True when
        it drank: the tiles a shove was denied into are tried again."""
        me = self.link.state()["world"]["self"]
        stam, top = me.get("stam"), me.get("stam_max")
        if self.refresh is None or stam is None or not top or stam >= top or not self.refresh():
            return False
        self.shove_denied.clear()
        log(f"{label}: drank for stamina to shove ({stam}/{top} -> "
            f"{self.link.state()['world']['self'].get('stam')})")
        return True

    def _retry_refused(self, st, now: float, label: str) -> bool:
        """Waiting on a way a mobile cut (DETOUR_WAIT_S): with full stamina (the server's shove rule) forget
        the denied shoves and the steps refused short of stamina at once; the other steps refused on
        walkable tiles DETOUR_RETRY_S ago once their tile shows no mobile or stamina is full (a step refused
        at full stamina is no shove we can win: tried again at once, a blocker the world model never shows
        would use up the walk's blocked moves). True when something is to be tried again (replan)."""
        me = st["world"]["self"]
        stam, top = me.get("stam"), me.get("stam_max")
        full = stam is not None and bool(top) and stam >= top
        occ = self.occupied(st)
        tried = []
        if full and self.shove_denied:
            tried += sorted(self.shove_denied)
            self.shove_denied.clear()
        for edge, t in list(self.denied_t.items()):
            tile = nav.step(edge[:2], edge[2])
            if (full and edge in self.denied_short) or (now - t >= DETOUR_RETRY_S and (full or tile not in occ)):
                self.denied.discard(edge)
                del self.denied_t[edge]
                tried.append(tile)
        self.denied_short &= self.denied_t.keys()
        if tried:
            log(f"{label}: trying the way through {', '.join(map(str, tried))} again "
                f"({'stamina full' if full else 'no mobile on it now'})")
        return bool(tried)


DIR_NAMES = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
# Live human right-click spins (2026-12-27, session_20261227_221215 00:18:56-00:20:09):
# 2.5-3.4 revolutions in ~1.0 s, 0x02 run=1 at ClassicUO's 100 ms TURN_DELAY (measured 99-105 ms, n=31),
# advancing 1-3 octants per 100 ms tick (mean 2.2).
SPIN_DEFAULT_TURNS = 3
SPIN_MAX_TURNS = 6
SPIN_TURN_S = 0.100
SPIN_STEP_WEIGHTS = (1, 2, 2, 3, 3)
SPIN_DIRS = {"cw": 1, "clockwise": 1, "right": 1,
             "ccw": -1, "counterclockwise": -1, "counter-clockwise": -1, "anticlockwise": -1, "left": -1}


def spin(io, human=None, *, direction: str = "cw", turns: int = SPIN_DEFAULT_TURNS, run: bool = True,
         wait_gate: bool = False, cut=None) -> dict:
    """Spin in place at ClassicUO's 100 ms turn cadence (cw = +1..3 mod 8, ccw = -1..3 mod 8), matching a
    human circling the mouse (~3 revolutions in ~1 s; live 2026-12-27 session_20261227_221215).
    `io` is any object with `send(pkt) -> str` and `state() -> dict` (e.g. an `agent_link.Link`, or
    `SimpleNamespace(send=ctl.send, state=stc.state)` from `ctl.py`); with a `movement()` (Link) that light read
    is used instead. `cut()`: asked before every turn; a truthy answer ends the spin there (`stopped`).
    Every 0x02 advances 1-3 octants (never 0, never 4/180°), so direction is unambiguous and the server
    only turns us without stepping off our tile (RunUO Mobile.Move; proxy MoveAuthority)."""
    tok = (direction or "").strip().lower()
    if tok not in SPIN_DIRS:
        raise ValueError(f"direction {direction!r}: must be cw/clockwise or ccw/counterclockwise")
    if not isinstance(turns, int) or isinstance(turns, bool) or not 1 <= turns <= SPIN_MAX_TURNS:
        raise ValueError(f"turns {turns!r} out of range 1-{SPIN_MAX_TURNS}")
    step = SPIN_DIRS[tok]
    if human is None:
        from humanize import Human
        human = Human("normal")
    read_state = getattr(io, "movement", None) or io.state
    pos = (read_state().get("movement") or {}).get("pos")
    if pos is None or len(pos) < 4:
        raise ValueError("player position or facing unknown")
    start, target, accum, turned, facings, stop = list(pos), turns * 8, 0, 0, [], None
    sent_at = 0.0
    while accum < target:
        if cut is not None and (stop := cut()):
            break
        before = list(pos)
        mag = human.rng.choice(SPIN_STEP_WEIGHTS) if human.p.enabled else 2
        d = (before[3] + step * mag) % 8
        if d == before[3]:
            stop = "invariant: target direction equals current facing"
            break
        if human.p.enabled and sent_at > 0:
            wait = sent_at + SPIN_TURN_S + human.rng.uniform(0.0, 0.003) - time.monotonic()
            if wait > 0:
                time.sleep(wait)
        pkt = actions.walk(d, run=run)
        deadline = time.monotonic() + MOVE_GATE_WAIT_S
        gated_t0 = None
        while True:
            resp = io.send(pkt)
            if resp == "OK":
                if gated_t0 is not None and hasattr(io, "gate_reopened"):
                    io.gate_reopened(gated_t0)
                break
            if resp.startswith(MOVE_GATE) and "stalled" not in resp and time.monotonic() <= deadline:
                time.sleep(OUTCOME_POLL_S if "pacing" in resp else 0.1)
                continue
            if wait_gate and resp.startswith(GATE_WAIT):
                if getattr(io, "end_on_pause", False) and hasattr(io, "check_pause"):
                    io.check_pause(resp)
                if gated_t0 is None:
                    log(f"agent gate closed ({resp[4:]}); waiting")
                    gated_t0 = time.monotonic()
                time.sleep(GATE_POLL_S)
                deadline = time.monotonic() + MOVE_GATE_WAIT_S
                continue
            break
        if resp != "OK":
            stop = resp
            break
        sent_at = time.monotonic()
        end = time.monotonic() + OUTCOME_WAIT_S
        while True:
            st = read_state()
            if (st.get("movement") or {}).get("inflight", 0) == 0 or time.monotonic() > end:
                break
            time.sleep(OUTCOME_POLL_S)
        pos = (st.get("movement") or {}).get("pos") or before
        if list(pos[:2]) != before[:2]:
            stop = "moved off tile unexpectedly"
            break
        if pos[3] != d:
            stop = f"turn to {DIR_NAMES[d]} not confirmed (still {DIR_NAMES[pos[3]]})"
            break
        accum += mag
        turned += 1
        facings.append(DIR_NAMES[d])
    return {"ok": accum >= target, "direction": "cw" if step > 0 else "ccw", "turns": turns,
            "octants": accum, "turned": turned, "facings": facings, "from": start, "to": pos, "stopped": stop}
