"""Automated ocean ship fishing runner (docs/FISHING_LOOP.md).

    python harness/loop_fishing.py [--dock dtf|"Winter Harbor"] [--ship "Prom Night"]
        [--max-nets 8] [--hold-cap 100] [--max-spots 0] [--max-min 0] [--max-crates 0]
        [--no-cut-exotic] [--no-castaways] [--dry-run] [--char "Logan Wolf"]
    (normally started via `./ctl.cmd --char "Logan Wolf" run fishing -- [args]`)

Drives Logan Wolf aboard Prom Night for one voyage (the run ends at home after its Dock Ship):
  1. Launch from any friendly Dockmaster (DTF BigDockEnergy or any DTF-tome dockmaster),
     handling the 3-minute post-travel launch cooldown and running Boat Startup.
  2. Sweep the ocean with Continuous Spyglass (0xAC42384C), lock exact Fishing Spot
     coordinates (button 100+i -> 0xFF sub 0x1A), and sail there via East-West wrap A*
     while steering around islands and NPC ships.
  3. Throw crafted Leather Fishing Nets until fished out; fight spawned sea monsters
     (termite > sea serpent > other) with Trident/Harpoon + MVP Pooner sustain & Ship Repair Kit;
     loot corpses (Special Fishing Nets first), cut exotic fish with scissors, dump loot to Hold,
     and rescue Castaways to their listed town.
  4. On Orange/Red player ship spotted: sail an escape route away from it until clear >= 6 s
     (EVADE_CLEAR_S).
  5. At >= 8 Special Fishing Nets (or >= 100/125 Hold items): sail to nearest friendly non-lawless
     Dockmaster, send a Shipping Crate (250 gp, no launch cooldown) to Logan's House, and keep
     sailing; Dock Ship + recall home, which ends the run, only when supplies run low, the hull is
     critical, a shift limit or `ctl stop --after-trip` asks for it, or the agent gate winds down.
"""
from __future__ import annotations

import argparse
import math
import os
import sys
import time
from collections import OrderedDict
from dataclasses import dataclass, field, replace

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import actions  # noqa: E402
from agent_link import SERVER_QUIET_S, Abort, GatePaused, Link, Mover, WalkFailed, log, serial_of  # noqa: E402
from humanize import Human  # noqa: E402
import alerts  # noqa: E402
import boat_alarm  # noqa: E402
import boat_ctl  # noqa: E402
import boat_dock  # noqa: E402
import captcha  # noqa: E402
import combat  # noqa: E402
import dockmasters as dockmasters_mod  # noqa: E402
import dropoff as dropoff_mod  # noqa: E402
import escape as escape_mod  # noqa: E402
import fishing_combat as fc  # noqa: E402
import fishing_spot as fs  # noqa: E402
import healing  # noqa: E402
import hull as hull_mod  # noqa: E402
import home as home_mod  # noqa: E402
from memory import DEFAULT_DB, Memory  # noqa: E402
import nav  # noqa: E402
import ocean_nav  # noqa: E402
import places  # noqa: E402
import shelf as shelf_mod  # noqa: E402
import speech_guard
import task_wrap as tw  # noqa: E402
from uo.gumps import parse_layout  # noqa: E402

TICK_S = 0.25
EVADE_CLEAR_S = 6.0
PLAYER_EVADE_DIST = 100
PLAYER_MEMORY_TTL_S = 120.0
PLAYER_SPOT_AVOID_R = 100.0
HULL_TURN_R = 16.0                # the ship turns its bow with another ship's origin no nearer than this
ESCAPE_NPC_R = 45.0               # an escape from one ship heeds the NPC ships this near, and the player ships
ESCAPE_PLAYER_R = 130.0           # this near (_plan_escape). [INFERENCE]: twice the cannons' reach; a Spyglass scan's
SPOT_SEEN_MARGIN = 10.0           # a spot this much farther from a sighted player ship than we are is given up too
SPOT_ARRIVAL_R = 5.5
CORPSE_LOOT_REACH = 3.5
DOCK_ARRIVAL_R = 5.0
LANDING_ARRIVAL_R = 3.0           # a castaway's landing (fs.CASTAWAY_LANDINGS) lies 5 tiles and more past the zone's line
LANDING_WAIT_S = 1.5              # 'arrived home!' comes within a tile of the line: the ship lies still this long for it
WAYPOINT_ARRIVAL_R = 8.0
RECENT_SPOTS_MAX = 18
VISITED_PATROL_MAX = 24
STALL_ABORT_LIMIT = 6
# Patrol: a leg given up at the helm's stall limit with the ship less than DEAD_LEG_MOVE tiles from where the leg
# began is a dead leg; DEAD_LEGS_MAX of them in a row (DEAD_LEGS_MAX * STALL_ABORT_LIMIT stalls, far more than a
# world save's one unconfirmed turn) end the run stuck at sea
DEAD_LEG_MOVE = 8.0
DEAD_LEGS_MAX = 4
IN_VIEW_NPC_RADIUS = 32.0
# NPC cannons reach 21 tiles, Chebyshev, between the ships' origins: of 118 volleys that hit us (two of hull, sails
# and guns down in one hotbar refresh, captures 20261230_181501 to 20261231_213615) the nearest ship was at most 21
# off in the 5 s before every one, 20-21 before 14 of them, though ships are seen out to 27-30. The dodge begins at 25
# (a turn takes ~1 s, two ships close at up to 12 tiles/s). Measured as a straight line, as it was, a ship on the
# diagonal was let in to 16.
NPC_CLOSE_DANGER_R = 25.0
# A dodge, once begun, goes on until every NPC ship is this far off, and a Fishing Spot the ship was driven off
# SPOT_DODGES_MAX times on the way to it is given up. Live 20261231 22:17:00-22:17:35: four dodges in 35 s on the
# leg to one spot, each ended the moment the NPC ship was 22 tiles off and the leg went back at it, under its
# cannons (guns to 59 %). [INFERENCE] 30 tiles, Chebyshev: 9 beyond the cannons' reach.
NPC_CLEAR_R = 30.0
DOCK_RUN_R = 45.0                 # this near its dock a run for it goes on past an NPC ship. [INFERENCE] ~7 s of sailing
NPC_DODGE_MAX_S = 60.0            # a ship that keeps pace inside NPC_CLEAR_R is not fled from for ever
# A breakout: past an NPC ship that has us against the shore. An escape must end this far from every NPC ship or it
# is none (they follow to about 28 tiles: docs/NOTES.md "The ocean simulator: what its numbers come from")
NPC_LEASH_R = 30.0
BREAKOUT_DISTS = (56, 80, 112)    # how far off its ends are looked for
BREAKOUT_REPLAN_S = 4.0           # the NPC ships follow, so the way past them is planned again this often
BREAKOUT_HULL_R = 9.0             # centre to centre, two medium hulls side by side with room between them
SPOT_DODGES_MAX = 2
NPC_ROUTE_LOOKAHEAD_TILES = 75.0
ROUTE_REVERSAL_GAP_S = 20.0       # a replan turns the ship about once in this long, unless its route runs at a ship;
ROUTE_REVERSAL_GAP_MAX_S = 320.0  # the gap doubles with every turn about on the way to one goal, up to this
# NPC ships the Spyglass placed and no longer does (_remember_npc_ships). [INFERENCE] tuning values but the first
NPC_PLACED_MAX = 130              # fs.spyglass_hazards places the rows up to this distance
NPC_MEMORY_TTL_S = 180.0
NPC_MEMORY_NEAR = 90.0            # this near its remembered place a ship still there would be placed by the scan
NPC_MEMORY_SAME_R = 60.0          # a placing of the same name this near is the same ship
NPC_MEMORY_FIT = 40.0             # its row's distance may differ this much from that of its remembered place
ROUTE_HEADING_MIN_TILES = 6.0     # a route's heading is read from its first waypoint at least this far off
NPC_ROUTE_REPLAN_R = 26.0
DEFAULT_MAX_NETS = 8
DEFAULT_HOLD_CAP = 100
DEFAULT_SHIP_NAME = "Prom Night"
ENROUTE_MIN_DEST_DIST = 35.0
ENROUTE_MAX_DETOUR = 95.0
ENROUTE_MAX_BACKTRACK = 25.0
ENROUTE_EXTRA_NET_CAP = 4
# Our ship absent from the world (both world.boats and world.items; a stationary turn's 0x1D + 0xF3 pair is back
# within one packet) or the character off its deck for this long: the ship is lost. A few ticks, so one torn read
# never ends a voyage.
SHIP_GONE_CONFIRM_S = 1.0
SHIP_FIND_S = 10.0                # a ship never yet identified under the character is given this long to show up
OFF_SHIP_TILES = 8                # the deck reaches 4 tiles from the ship's origin; farther than this isn't aboard
# "You must be closer to that fishing spot": refusals per spot before it is given up (recent_spots), and the ship's
# close-in move (a real move: at least CLOSE_IN_MIN_MOVE tiles, arrival within CLOSE_IN_ARRIVAL_R, at most CLOSE_IN_MAX_S)
CLOSE_IN_MAX = 3
CLOSE_IN_ARRIVAL_R = 1.0
CLOSE_IN_MIN_MOVE = 2.5
CLOSE_IN_NUDGE = 3.0
CLOSE_IN_MAX_S = 20.0
SPOT_KEEP_OFF = 5.0               # the ship's origin stays this far from a spot's centre (its props are solid)
SPOT_SIGHT_R = 24                 # a spot prop farther than fs.FISHING_RANGE but within this is in view, out of reach
# Evasion with no waypoint or route (straits, harbours): straight away from the nearest threat for up to
# EVADE_DIRECT_RUN tiles of clear water, at least EVADE_DIRECT_MIN, re-planned every EVADE_DIRECT_REPLAN_S
EVADE_DIRECT_RUN = 48
EVADE_DIRECT_MIN = 12
EVADE_DIRECT_REPLAN_S = 1.5
# The agent gate (harness/agent_gate.py). Its daily budget at or below GATE_CAP_MARGIN_S of active time winds the
# voyage down (sail to a dock, crate, dock, home: more than loop_lumber's CAP_MARGIN_S recall home); a break about to
# start by itself within GATE_BRAKE_S, or the budget down to GATE_LAST_S, stops the ship first: a closed gate holds
# or refuses every action, [Stop too
GATE_CAP_MARGIN_S = 900.0
GATE_BRAKE_S = 20.0
GATE_LAST_S = 45.0
CRATE_TRIES = 2                   # a Shipping Crate that failed at a dock we needn't dock at is tried this often
# No dock with a route though water reaches one (a search's budget, hard hazards in the way): the ship stops and
# the pick is retried every NO_DOCK_RETRY_S for NO_DOCK_GRACE_S before the run ends stuck
NO_DOCK_RETRY_S = 5.0
NO_DOCK_GRACE_S = 60.0
SHIP_UI_RETRY_S = 8.0             # between tries to bring a missing ship hotbar back up (doubling, to 5 min)
SPYGLASS_RETRY_S = 5.0
SEEN_EVENTS_MAX = 4096            # events remembered by identity, so one is never observed twice
# The staff queue holds only what speech_guard reads (speech and our own 0x09 clicks). It is scanned by the sink
# itself at most every STAFF_SCAN_S, whoever polled (a helper's wait loop, a walk), and at once at HEARD_MAX
# lines: no line is ever dropped unscanned
STAFF_EVENT_KINDS = ("speech_heard", "query")
STAFF_SCAN_S = 1.0
HEARD_MAX = 2000
LIFTS_PER_TICK = 3                # drag-drops and fish cuts one tick may spend (~1 s each): the rest wait a tick
LOOT_TICK_S = 2.0                 # no new drag-drop or cut starts later than this into a tick
HEAVY_SETTLE_S = 3.0              # after an unload at sea, for the server's new weight, before a dock is the answer
CORPSE_DIRECT_MAX = 12.0          # a straight leg beside a corpse only this short, over water checked tile by tile
DOCK_SHIP_TRIES = 3               # a Dock Ship that errors is tried this often, the state re-read between
TOWN_CLICK_TRIES = 3              # clicks on a castaway whose town stays unknown before it is skipped
FIGHT_ABOARD_DOCK_S = 60.0        # with a reason to dock, a boarder not hurt for this long is fought under way
BOARDER_STALL_S = 180.0           # a boarder nothing has hurt for this long: the ship heads for a dock with it
# Half-width and half-length (tiles) of the box a ship's crew stand in around its multi's origin, for a ship
# that has sent no 0xF6 passenger list. [INFERENCE] sized for the largest player ship; no capture measures it.
HULL_HALF_WIDTH = 3
HULL_HALF_LENGTH = 8
# Names (the server names an item only when asked): the unnamed loot is looked for at most every NAME_CHECK_S and
# asked about dropoff.NAME_BATCH serials a query, NAME_BATCHES_MAX queries a pass; a serial is asked once
NAME_CHECK_S = 5.0
NAME_BATCHES_MAX = 3
LIFT_FAILS_MAX = 3                # passes on which a corpse's or a Hold-bound item's lift may be refused before it is left
# A fight with a monster off our ship: no damage either way for FIGHT_STALL_S and it is left alone for
# FIGHT_IGNORE_S; a deck walk toward one beyond fc.WEAPON_REACH at most every FIGHT_STEP_S; a fight counts as the
# spot's spawn only within FIGHT_SPOT_R tiles of the spot
FIGHT_STALL_S = 20.0
FIGHT_IGNORE_S = 120.0
FIGHT_STEP_S = 2.0
FIGHT_SPOT_R = 16.0
WAR_OFF_RETRY_S = 3.0             # between tries to leave war mode after a fight (WAR_OFF_TRIES of them)
WAR_OFF_TRIES = 3
# Backpack weight within this of the cap is a reason to unload: one more unique catch can weigh that much
# (docs/BOATING.md §3.4: a Barracuda, 198.4 stones) and an overweight character can't walk the deck
PACK_WEIGHT_MARGIN = 200
# The harvest captcha (ANTICHEAT.md §8.8/§8.13): the knowledge loop_lumber and loop_mining use, and their waits
ABILITY_PRESS_GAP_S = 6.0         # after a Mariner's Fortune press, for the hotbar (refreshed every ~3 s) to show it
ABILITY_PRESS_MAX = 3
ABILITY_GIVE_UP_S = 300.0         # [INFERENCE] tuning values, no capture of a refused press
CAPTCHA_KNOWLEDGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "loops", "lumber.json")
CAPTCHA_TIMEOUT_S = 600.0
CAPTCHA_BEEP_S = 30.0
CAPTCHA_MAX_STRIKES = 2
CAPTCHA_REPLY_WAIT_S = 12.0
CAPTCHA_MODE_READ_S = 1.0         # how often the store's captcha mode is read again while the human is waited for
# end reasons main() reports as a failed task (exit 1, "ABORTED: ..."): task_wrap.post_end posts task_failed
FAILED_END_REASONS = ("dead", "stalled", "ship_sunk", "staff_hold", "out_of_supplies")
_captcha_knowledge: dict | None = None


def captcha_knowledge() -> dict:
    """The harvest captcha's shape (gump id, answer entry, Guide button, the solved line), read once."""
    global _captcha_knowledge
    if _captcha_knowledge is None:
        import json
        with open(CAPTCHA_KNOWLEDGE, encoding="utf-8") as f:
            cap = json.load(f)["captcha"]
        _captcha_knowledge = {**cap, "gump_id": int(cap["gump_id"], 16)}
    return _captcha_knowledge


class EndAshore(Exception):
    """The run ends ashore without launching: `reason` is its end_reason (out_of_supplies, break_due, daily_cap)."""

    def __init__(self, reason: str, text: str):
        super().__init__(text)
        self.reason = reason


@dataclass
class FishingConfig:
    ship_name: str = DEFAULT_SHIP_NAME
    launch_dock: str = "dtf"
    max_nets: int = DEFAULT_MAX_NETS
    hold_cap: int = DEFAULT_HOLD_CAP
    max_spots: int = 0          # 0 = unlimited until stop/low supplies
    max_min: float = 0.0        # 0 = unlimited
    max_crates: int = 0         # 0 = unlimited
    cut_exotic: bool = True
    rescue_castaways: bool = True
    hull_repair_at: float = 85.0
    sails_repair_at: float = 75.0
    guns_repair_at: float = 75.0
    hull_retreat_at: float = 45.0
    evade_clear_s: float = EVADE_CLEAR_S
    dry_run: bool = False


@dataclass
class FishingStats:
    spots_fished: int = 0
    serpents_killed: int = 0
    kills: int = 0
    special_nets_looted: int = 0
    crates_sent: int = 0
    castaways_rescued: int = 0
    player_evasions: int = 0
    net_breaks: int = 0
    repairs: int = 0
    stalls: int = 0
    corpses_looted: int = 0
    exotic_cut: int = 0

    def tally(self) -> dict[str, int]:
        return {
            "spots": self.spots_fished,
            "serpents": self.serpents_killed,
            "kills": self.kills,
            "special_nets": self.special_nets_looted,
            "crates": self.crates_sent,
            "castaways": self.castaways_rescued,
            "evasions": self.player_evasions,
            "repairs": self.repairs,
        }


class _TapIO:
    """The runner's IO: the given one, with every poll's events handed to `sink(evs, times)` first, so no wait loop
    here or in a helper that polls it (boat_dock, escape, dropoff, shelf) can drop a world event. `times`: each
    event's own time (agent_link.Link.event_t) when the IO is over a Link, else None."""

    def __init__(self, inner, sink):
        self._inner = inner
        self._sink = sink
        self.at_sea = lambda: False

    def arm_gate(self, pkt: bytes | bool | None = None):
        """At sea an action the user's pause refuses is dropped with the rest of its tick (Link.end_on_pause:
        GatePaused, caught in run()), not sent when the gate reopens: by then he may have sailed or docked the ship.
        Live 20270101 01:15:48 the runner asked for Terran's Dockmaster and the Hold from Logan's House. The drop of a
        lifted item (0x08, 0x13) is waited out, or the item would stay on the cursor. False: not armed."""
        link = getattr(self._inner, "link", None)
        if hasattr(link, "end_on_pause"):
            link.end_on_pause = pkt is not False and self.at_sea() and (pkt is None or pkt[0] not in (0x08, 0x13))

    def send(self, pkt: bytes):
        self.arm_gate(pkt)
        self._inner.send(pkt)

    def poll(self):
        st, evs = self._inner.poll()
        times = getattr(getattr(self._inner, "link", None), "event_t", None) if evs else None
        self._sink(evs, times[-len(evs):] if times is not None and len(times) >= len(evs) else None, st)
        return st, evs

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(self._inner, name)


class _EventFeed:
    """The `events=` list a helper fills (boat_dock.paced_drag_drop), handed straight to the runner's sink."""

    def __init__(self, sink):
        self._sink = sink

    def extend(self, evs):
        self._sink(list(evs))


class FishingLoop:
    """End-to-end closed-loop ocean fishing runner."""
    TOWN_DOCK_R = 14.0                # with its Dockmaster in view, a castaway's town is reached this near him

    def __init__(
        self,
        io,
        ocean_map: ocean_nav.OceanMap,
        cfg: FishingConfig,
        *,
        mem: Memory | None = None,
        task_id: str | None = None,
        clock=time.monotonic,
        wall=time.time,
        sleep=time.sleep,
        intent_fn=None,
        human: Human | None = None,
    ):
        self.io = _TapIO(io, self.observe_events)
        self.om = ocean_map
        self.cfg = cfg
        self.mem = mem
        self.task_id = task_id or os.environ.get("UO_TASK_ID")
        self.clock = clock
        self.wall = wall
        self.sleep = sleep
        self._intent_fn = intent_fn
        self.human = human if human is not None else Human("normal")

        self.helm = boat_ctl.BoatHelm()
        self.fisher = fs.SpotFisher()
        self.sustain = fc.BoaterSustain()
        self.repair_clock = fc.RepairClock()      # one per voyage: no kit opened while a repair is at work
        self.stats = FishingStats()

        self.started_wall: float = wall()
        self.started_mono: float = clock()
        self.phase: str = "init"
        self.own_ship_serial: int | None = None
        self.hold_serial: int | None = None
        self.route: list[tuple[int, int]] = []
        self.route_idx: int = 0
        self.route_goal: tuple[int, int] | None = None
        self.target_dock: dict | None = None
        self.target_spot: tuple[int, int] | None = None
        self.want_dock_after_crate: bool = False
        self.enroute_fish_ok: bool = False
        self.enroute_spot_active: bool = False
        self.end_reason: str = "done"

        self.recent_spots: list[tuple[float, float]] = []
        self.visited_patrol: list[tuple[float, float]] = []
        self.looted_corpses: set[int] = set()
        self.looted_items: set[int] = set()
        self.corpse_attempts: dict[int, int] = {}
        self.corpse_nudge_blocked: set[int] = set()
        self.corpse_deck_walk_failed: set[tuple[int, tuple[int, int], int]] = set()
        self.target_corpse: tuple[int, tuple[int, int]] | None = None
        self.fish_entered_t: float = 0.0
        self._fish_deck_positioned: bool = False
        self.evade_clear_since: float | None = None
        self.evade_target: tuple[int, int] | None = None
        self.player_memory: list[tuple[float, tuple[float, float]]] = []  # [(expires_t, (x, y)), ...]
        self.npc_evade_until: float = 0.0
        self._npc_dodging = False                # a dodge is under way: it ends at NPC_CLEAR_R, not where it began
        self._npc_dodge_t0 = 0.0
        self._breakout_goal: tuple[int, int] | None = None   # where we are breaking out to, past the NPC ships
        self._breakout_t = 0.0
        self._breakout_failed_t = -math.inf
        self._hull_room: hull_mod.HullRoom | None = None     # the room round our ship, this tick's
        self._spot_dodges: tuple[tuple[int, int] | None, int] = (None, 0)   # (spot, dodges on the way to it)
        self.last_spy_scan_t: float | None = None
        self.last_replan_t: float = 0.0
        self._route_reversed_t: float = -1e9     # when a replan last turned the ship about (_replan_route)
        self._route_reversals: tuple[tuple[int, int] | None, int] = (None, 0)   # (goal, turns about on the way to it)
        self._npc_memory: list[tuple[float, str, tuple[float, float]]] = []     # (expires, name, place)
        self._npc_memory_scan_t: float | None = None
        self._npc_placed: list[tuple[float, float]] = []    # where the last scan placed NPC ships (in the hazards)
        self.castaway_escort_town: str | None = None
        self.castaway_dest: tuple[int, int] | None = None
        self.castaway_dock: dict | None = None
        self.castaway_serial: int | None = None
        self.castaway_towns: dict[int, str] = {}
        self.skipped_castaways: set[int] = set()
        self._boarded_castaways: set[int] = set()   # taken aboard by us: the ship's passenger list lags (_castaways)
        self._dead_docks: set[str] = set()          # listed docks found with no Dockmaster (_dock_without_dockmaster)
        self.castaway_board_attempts: dict[int, int] = {}
        self._spawned_spot_xy: tuple[int, int] | None = None
        self.last_opportunistic_crate_t: dict[str, float] = {}
        self.last_attack_serial: int | None = None
        self.last_attack_t: float = 0.0
        self.last_track_click_t: float = 0.0
        self.last_spy_open_t: float = 0.0
        self._spy_pending: tuple[int, int, float] | None = None  # (spy_serial, btn, ready_at)
        self.last_repair_t: float = 0.0
        self.last_ability_t: float = 0.0         # no Mariner's Fortune press before this time
        self._ability_presses = 0                # presses in a row that left it reading Ready
        self.last_intent_key = None
        self._logged_plan = None          # what the log last said the runner is doing (_set_intent)
        self._prev_special_nets: int | None = None
        self._nets_hold_known: tuple | None = None   # (Hold serial, its contents loaded) the net count was last read with
        self._dumped = 0                             # items put in the Hold since the last "Hold dump" log line
        # the event sink (observe_events) and the staff check it feeds
        self.speech = speech_guard.SpeechGuard(now=wall)
        self.speech.upto = 0                 # the sink only ever holds events polled by this run: none is history
        self._seen_events: OrderedDict[int, dict] = OrderedDict()
        self._last_batch = None              # the list last observed: handed in again, it is skipped whole
        self._last_st: dict | None = None    # the state of the last poll (the staff scan's world)
        self._heard: list[dict] = []
        self._heard_t: list[float] = []
        self._staff_who: list[dict] = []
        self._staff_reason: str | None = None   # possible staff seen or heard this run (latched)
        self._staff_scan_t: float = -1e9
        self._ship_confirmed: bool = False   # a 0xF6 carrying us has named own_ship_serial
        self._ashore: bool = False           # on land or launching: no ship is ours yet
        self._impacts: int = 0               # ship impacts the helm's watch saw (observe_events)
        self._helm_pos: tuple[int, int] | None = None
        self._helm_facing: int = 0
        # ship lost / agent gate
        self._ship_missing_since: float | None = None
        self.wind_down: str | None = None    # why the gate ends the voyage at home ("break due", "daily cap near")
        self._gate_held: str | None = None   # the gate state ("paused", "break") that holds or last held us
        self._stop_memo: tuple[float, tuple[bool, bool]] | None = None
        # "must be closer" close-in, per spot
        self._closer_spot: tuple[int, int] | None = None
        self._closer_n: int = 0
        self._closing_in: bool = False
        self._close_in_t: float = 0.0
        self._spot_done: bool = False        # this spot's fished-out bookkeeping is done
        # evasion without a waypoint, ship UI upkeep, the dock's crate
        self._evade_direct: bool = False
        self._evade_plan_t: float = -1e9
        self._ui_next_t: float = 0.0
        self._ui_tries: int = 0
        self._spy_retry_s: float = SPYGLASS_RETRY_S
        self._crate_fails: int = 0
        self._dock_retry_t: float = 0.0
        self._no_dock_since: float | None = None
        self._no_dock_retry_t: float = 0.0
        # item names, lifts
        self._event_feed = _EventFeed(self.observe_events)
        self._names_asked: set[int] = set()
        self._names_checked_t: float = -1e9
        self._lift_fails: dict[int, int] = {}       # corpse or item serial -> passes with a refused lift
        # the fight under way
        self._fight_from: str = "sail"
        self._hits_seen: int | None = None          # our own hits at the last tick that looked for a fight
        self._boarder_stuck: str | None = None      # a boarder nothing has hurt for BOARDER_STALL_S: dock with it
        self._fight_step_t: float = -1e9
        self._fight_ignore: dict[int, float] = {}   # serial -> ignored until
        self._ignored_in_reach: set[int] = set()    # of those: ignored while within the weapon's reach
        self._war_off_t: float = -1e9
        self._war_off_tries: int = 0
        # the harvest captcha that is up
        self._captcha: dict | None = None
        self._captcha_ok: bool = False              # the server's "Captcha successful." was heard (the sink)
        self._captcha_strikes: int = 0              # rejected answers since the last success
        self._captcha_resume_t: float = 0.0
        self.captchas: int = 0
        # this tick's budgets (step_once)
        self._in_tick: bool = False
        self._tick_lifts: int = LIFTS_PER_TICK
        self._item_used: bool = False               # an item was used this tick: the next use waits a tick
        self._loot_progress: set[int] = set()       # corpses this tick's pass took something from or was cut on
        self._loot_took: set[int] = set()           # corpses something was taken from on any pass
        self._loot_cut: bool = False                # this tick's corpse loot stopped at the tick's budget
        self._dock_crated: bool = False             # this stop at a dock has sent its Shipping Crate
        self._castaway_arrived: bool = False        # stopped at the castaway's town dock (its dump under way)
        self._castaway_stalls: dict[int, int] = {}  # castaway -> deliveries given up at the helm's stall limit
        self._castaway_stops: dict[int, int] = {}   # castaway -> stops made for it (its dock, then the landings)
        self._tick_t0: float = 0.0                  # when this tick began (the loot's time budget)
        self._cut_tries: dict[int, int] = {}        # exotic fish -> cuts that left it whole
        self._heavy_unloaded_t: float | None = None  # a heavy pack was unloaded at sea at this time
        self._unloading: bool = False               # that unload is under way (a few items a tick)
        self._town_clicks: dict[int, int] = {}
        self._fight_track: dict[int, list] = {}     # serial -> [last damage either way, its last hits, last dealt]
        self._aboard_last: bool = False
        self._gate_blocked_last: bool = False
        self._break_seen: bool = False              # the break `wind_down` was latched for has begun
        self._wind_down_lifted: bool = False        # ... and is over: the dock trip it started is dropped
        self._hold_tried: int | None = None         # the Hold serial the at-sea upkeep has tried to open
        self._hold_last: tuple[int | None, int, int] = (None, 0, 0)   # (Hold, its special nets, its items): _note_hold
        self._escape_route: bool = False            # self.route is OceanMap.evasion_route's legs: kept as they are
        self._escape_threats: list = []             # what those legs flee, and how far: to plan them again
        self._escape_dist: int = 0
        self._server_quiet: bool = False            # movement.server_quiet_s says the server is silent
        self._dead_leg_at: tuple[int, int] | None = None    # where the last dead patrol leg ended
        self._leg_from: tuple[int, int] | None = None   # where the patrol leg under way began
        self._dead_legs: int = 0                    # patrol legs in a row aborted without the ship moving
        self._break_expected: bool = False
        self._docked_heard: bool = False            # the server's "You dock the ship ..." line (the sink)
        link = getattr(io, "link", None)
        if link is not None and hasattr(link, "on_gate_wait"):
            link.on_gate_wait = self._on_gate_wait   # a pause or break that held an action inside a tick

    # ------------------------------------------------------------ intent & stop helpers
    def _set_intent(self, text: str, kind: str, target: tuple[int, int] | None = None,
                    target_serial: int | None = None, spot: str | None = None):
        if self._intent_fn is None:
            return
        route_pts = [[int(x), int(y)] for x, y in self.route[self.route_idx : self.route_idx + 48]] if self.route else None
        key = (text, kind, target, target_serial, spot, tuple(tuple(p) for p in (route_pts or ())))
        if key == self.last_intent_key:
            return
        self.last_intent_key = key
        # the log says what the runner turned to: one line per phase, monster, dock and destination (not per
        # route replan or countdown second), so a run that stops moving shows where it was
        plan = (kind, target_serial, spot, target if kind in ("to_spot", "to_dock", "castaway", "loot_corpse") else None)
        if plan != self._logged_plan:
            self._logged_plan = plan
            log(f"{kind}: {text}")
        extra = {"loop": "fishing", "started": self.started_wall, "tally": self.stats.tally()}
        if spot:
            extra["spot"] = spot
        if target_serial is not None:
            extra["target_serial"] = target_serial
        if route_pts:
            extra["route"] = route_pts
        self._intent_fn(text, kind=kind, target=list(target) if target else None, **extra)

    def _stop_requested(self, now: float | None = None) -> tuple[bool, bool]:
        """Return `(hard_stop, finish_after_trip)` from task_wrap meta keys (read once per tick `now`)."""
        if self.mem is None or not self.task_id:
            return False, False
        if now is not None and self._stop_memo is not None and self._stop_memo[0] == now:
            return self._stop_memo[1]
        hard = bool(tw.meta_get(self.mem, tw.stop_key(self.task_id)))
        finish = bool(tw.meta_get(self.mem, tw.finish_key(self.task_id)))
        if now is not None:
            self._stop_memo = (now, (hard, finish))
        return hard, finish

    def _time_up(self, now: float) -> bool:
        if self.cfg.max_min > 0 and (now - self.started_mono) >= self.cfg.max_min * 60.0:
            return True
        if self.cfg.max_spots > 0 and self.stats.spots_fished >= self.cfg.max_spots:
            return True
        if self.cfg.max_crates > 0 and self.stats.crates_sent >= self.cfg.max_crates:
            return True
        return False

    def _job_event(self, kind: str, pos: tuple[int, int] | None = None, **data):
        if self.mem is None:
            return
        x, y = pos if pos else (None, None)
        self.mem.job_event("fishing", kind, data=data, facet=0, x=x, y=y)

    def _juncture(self, kind: str, severity: str, summary: str, **data):
        if self.mem is None:
            return
        self.mem.juncture("loop_fishing", kind, summary, severity=severity, data=data)

    # ------------------------------------------------------------ the one event sink
    def observe_events(self, evs, times=None, st: dict | None = None) -> None:
        """The one place every world event of the run passes, once each and in arrival order: the tick's own poll,
        every inner wait loop of this file and every poll a helper makes on `self.io` (_TapIO). It feeds the
        observers that keep state across ticks (kills, spot and castaway cues, sustain, the net thrower, the helm's
        impact watch), queues what speech_guard reads, each line with its own time (`times`, else the event's `t`,
        else now), and has the staff queue scanned (_staff_scan: throttled, with the poll's own state `st`), so a
        staff line is acted on whichever wait loop polled it. A list of events polled elsewhere may be fed in as
        it is: an event already seen is skipped, and so is a whole list handed in a second time."""
        if st is not None:
            self._last_st = st
        if evs and evs is not self._last_batch:
            self._last_batch = evs
            seen = self._seen_events
            fresh: list[dict] = []
            for i, ev in enumerate(evs):
                if id(ev) in seen:
                    continue
                seen[id(ev)] = ev
                fresh.append(ev)
                if ev.get("ev") in STAFF_EVENT_KINDS:
                    t = times[i] if times is not None and i < len(times) else ev.get("t")
                    self._heard.append(ev)
                    self._heard_t.append(float(t) if isinstance(t, (int, float)) and t else self.wall())
            # never evicted within the batch being fed (it may be handed in again by the tick)
            while len(seen) > max(SEEN_EVENTS_MAX, 2 * len(evs)):
                seen.popitem(last=False)
            if fresh:
                now = self.clock()
                self._note_deaths(fresh)
                self.sustain.observe(fresh, now)
                if self.fisher.observe(fresh, now).net_broke:
                    self.stats.net_breaks += 1
                    log(f"a fishing net broke ({self.stats.net_breaks} this run)")
                if self.helm.observe(fresh, self._helm_pos, self._helm_facing, now):
                    self._impacts += 1
        self._staff_scan()

    def _staff_scan(self, world: dict | None = None, *, force: bool = False) -> None:
        """Possible staff, read as the other loops read it (speech_guard.SpeechGuard; loop_lumber.staff_in_view /
        staff_said): a mobile with a staff mark come into view, or a queued line said by one sighted this run or
        that is itself a staff check, each judged at its event's own time. Run at most every STAFF_SCAN_S (`force`
        or a full queue: now) with the last poll's world; a find is alerted at once (_staff_alert) and latched in
        `_staff_reason` for whoever drives the run to end it."""
        now = self.clock()
        if not force and (now - self._staff_scan_t) < STAFF_SCAN_S and len(self._heard) < HEARD_MAX:
            return
        world = world if world is not None else (self._last_st or {}).get("world")
        if world is None or not world.get("self"):
            return
        self._staff_scan_t = now
        seen = self.speech.sightings(world)
        heard, times = self._heard, self._heard_t
        self._heard, self._heard_t = [], []
        self.speech.upto = 0
        said = []
        for who in self.speech.scan(world, heard, times):
            if who["serial"] in self.speech.sighted or speech_guard.staff_check_speech(who):
                self.speech.sighted.add(who["serial"])
                said.append(who)
        if not seen and not said:
            return
        self._staff_who += seen + said
        first = (seen + said)[0]
        name = first.get("label") or first.get("name") or first.get("serial")
        reason = f"{'sighting' if first.get('type') == 'sighting' else 'speech'}: {name} {speech_guard.what(first)}"
        if self._staff_reason is None:
            self._staff_reason = reason
        self._staff_alert(reason, self._char_xy(self._last_st, None) if self._last_st else None)

    # ------------------------------------------------------------ agent gate & ship lost
    def _check_gate(self, st: dict) -> str | None:
        """The agent gate as this state read shows it (harness/agent_gate.py; st["gate"]). A break announced
        (break_due_at) or the daily budget down to GATE_CAP_MARGIN_S latches `wind_down`: the voyage ends at a dock
        and at home (_must_dock), as loop_lumber's check_gate ends a trip. What this tick may send:
          None     anything
          "brake"  the break starts by itself within GATE_BRAKE_S: [Stop, then nothing, so a held Link.act never
                   leaves the ship under way
          "last"   the budget is down to GATE_LAST_S: [Stop and the run ends
          "hold"   paused or on its break: nothing (Link.act would block until it reopens)
          "end"    killed or budget exhausted: nothing, every action is refused; the run ends"""
        gate = st.get("gate") or {}
        left = gate.get("daily_remaining_s")
        if self.wind_down is None:
            if gate.get("break_due_at") is not None:
                self.wind_down = "break due"
                soon = gate.get("break_starts_in_s")
                log("break due" + (f" (it starts in {soon:.0f} s)" if soon is not None else "")
                    + ": ending the voyage at a dock and at home")
            elif left is not None and left <= GATE_CAP_MARGIN_S:
                self.wind_down = "daily cap near"
                log(f"daily cap near ({left / 60:.0f} min of agent time left): ending the voyage at a dock and at home")
        if self.wind_down == "break due":
            # the latch is the announced break's: taken (the gate seen on it, or an action of ours held through
            # it: _on_gate_wait), with the gate running again and no new one announced, it is over
            if gate.get("blocked") and gate.get("state") == "break":
                self._break_seen = True
            elif (not gate.get("blocked") and gate.get("break_due_at") is None
                  and (self._break_seen or self._gate_held == "break")):
                log("the break has been taken: the voyage goes on")
                self.wind_down, self._break_seen = None, False
                self._wind_down_lifted = True
        self._gate_blocked_last = bool(gate.get("blocked"))
        self._break_expected = gate.get("break_due_at") is not None
        if gate.get("blocked"):
            return "hold" if gate.get("state") in ("paused", "break") else "end"
        if left is not None and left <= GATE_LAST_S:
            return "last"
        soon = gate.get("break_starts_in_s")
        if soon is not None and soon <= GATE_BRAKE_S:
            return "brake"
        return None

    def _on_gate_wait(self, waited: float) -> None:
        """Link.on_gate_wait: the gate (a pause, a break) held one of our actions for `waited` s inside a tick
        and has let it through. The same as a hold seen at a tick's start: the next tick drops the latched helm
        command and the route, and a ship gone meanwhile is the gate holder's doing, not a sinking. A break was
        announced beforehand (break_due_at); a hold with none announced is the user's pause."""
        if self._gate_held is None:
            self._gate_held = "break" if self._break_expected else "paused"
        log(f"agent gate held an action for {waited:.0f} s ({self._gate_held})")

    def _gate_ashore(self, st: dict) -> None:
        """Before and while launching: a break already due or a daily budget nearly spent ends the run ashore
        (EndAshore), and a gate closed for good aborts it, rather than a launch, its 3-minute cooldown and a
        voyage that would turn straight back for the dock."""
        mode = self._check_gate(st)
        if mode == "end":
            raise Abort(f"agent gate closed ({(st.get('gate') or {}).get('reason') or 'closed'})")
        if self.wind_down is not None:
            reason = "break_due" if self.wind_down == "break due" else "daily_cap"
            log(f"{self.wind_down}: not launching")
            raise EndAshore(reason, f"{self.wind_down}: not launching")

    def _ashore_guard(self) -> dict:
        """Between the steps ashore (home unpack, recalls, walks): a fresh state with the stop key, possible
        staff and the gate checked, so none of them waits for the first tick at sea."""
        st, _ = self.io.poll()
        hard, _ = self._stop_requested()
        if hard:
            raise Abort("stop requested")
        staff = self._check_staff(st["world"], 0, (), self.clock())
        if staff is not None:
            raise Abort(f"staff suspected: {staff}")
        self._gate_ashore(st)
        return st

    def _walk_watch(self, st) -> None:
        """Mover's guard during a walk ashore: the events its own state reads brought in go through the sink (and
        its staff scan) step by step, not in one batch when the walk is over."""
        inner = self.io._inner
        link = getattr(inner, "link", None)
        if link is None or not hasattr(inner, "cursor"):
            return
        new, times = link.events[inner.cursor:], link.event_t[inner.cursor:]
        inner.cursor = len(link.events)
        self.observe_events(new, times, st)
        if self._staff_reason is not None:
            raise Abort(f"staff suspected: {self._staff_reason}")

    @staticmethod
    def _char_xy(st: dict, pos: tuple[int, int] | None) -> tuple[int, int] | None:
        """The character's own tile (movement truth, else world.self), which the server measures ranges from;
        `pos` (the ship's origin) only when neither is known."""
        mpos = (st.get("movement") or {}).get("pos")
        if mpos and len(mpos) >= 2:
            return int(mpos[0]), int(mpos[1])
        s = (st.get("world") or {}).get("self") or {}
        if s.get("x") is not None and s.get("y") is not None:
            return int(s["x"]), int(s["y"])
        return pos

    def _ship_lost(self, s_xy: tuple[int, int] | None, own_boat: dict | None, now: float) -> tuple[bool, str | None]:
        """`(pending, why)`: our ship is gone from the world (sunk, or we were taken out of its view) or the
        character stands off its deck. `pending` while that has lasted less than SHIP_GONE_CONFIRM_S (send nothing
        meanwhile), then `why`. Docking and the recall home are the runner's own and end the run before the next
        tick; death is checked before this."""
        why = None
        window = SHIP_GONE_CONFIRM_S
        if own_boat is None:
            # only a ship a 0xF6 has confirmed as ours can be lost; before that there is merely none found yet
            why = "the ship is gone from the world" if self._ship_confirmed else "no ship under us"
            if not self._ship_confirmed:
                window = SHIP_FIND_S
        elif s_xy is not None and own_boat.get("x") is not None and own_boat.get("y") is not None:
            off = ocean_nav.ocean_cheb((int(own_boat["x"]), int(own_boat["y"])), s_xy)
            if off > OFF_SHIP_TILES:
                why = f"off the ship, {off:.0f} tiles from it"
        if why is None:
            self._ship_missing_since = None
            return False, None
        if self._ship_missing_since is None:
            self._ship_missing_since = now
        if now - self._ship_missing_since < window:
            return True, None
        return False, why

    # ------------------------------------------------------------ names, cursors, war mode
    def _name_loot(self, st: dict, me: int, now: float, *, force: bool = False) -> dict:
        """Ask the server for the names the nets and gear in the pack and the Hold lack (fs.unnamed_loot), as the
        client's hover does: actions.item_query, dropoff.NAME_BATCH serials a query, each waited for at most
        dropoff.NAME_WAIT_S, NAME_BATCHES_MAX queries a pass. A net is special or crafted, and gear
        `unidentified`, only by its name, so this runs before nets are counted and a Hold dump is planned; the
        look for unnamed items is one pass over the world's items, made at most every NAME_CHECK_S (`force`: now),
        and a serial is asked about once. Returns the state, re-read when something was asked."""
        if not force and (now - self._names_checked_t) < NAME_CHECK_S:
            return st
        self._names_checked_t = now
        unnamed = fs.unnamed_loot(st["world"], me, self.hold_serial)
        self._names_asked.intersection_update(unnamed)
        ask = [ser for ser in unnamed if ser not in self._names_asked][:dropoff_mod.NAME_BATCH * NAME_BATCHES_MAX]
        if not ask or self.cfg.dry_run:
            return st
        for i in range(0, len(ask), dropoff_mod.NAME_BATCH):
            batch = ask[i:i + dropoff_mod.NAME_BATCH]
            self._names_asked.update(batch)
            self.io.send(actions.item_query(*batch))
            end = self.clock() + dropoff_mod.NAME_WAIT_S
            answered = False
            while not answered and self.clock() < end:
                self.sleep(0.05)
                _, evs = self.io.poll()
                answered = any(
                    ev.get("ev") == "names"
                    and any(combat._serial(e.get("serial") or 0) in batch for e in ev.get("entries") or ())
                    for ev in evs
                )
        st, _ = self.io.poll()
        return st

    def _await_new_cursor(self, prev_id, timeout_s: float) -> tuple[dict | None, dict | None]:
        """`(cursor, state)`: the target cursor that came up after our click, within `timeout_s`. One that was
        already up before it (`prev_id`, None when none was) is never ours to answer."""
        end = self.clock() + timeout_s
        while self.clock() < end:
            self.sleep(0.1)
            st, evs = self.io.poll()
            for ev in evs:
                if ev.get("ev") == "target" and ev.get("active") and ev.get("cursor_id") is not None:
                    return ev, st
            cur = st["world"].get("target") or {}
            if cur.get("active") and cur.get("cursor_id") is not None and cur["cursor_id"] != prev_id:
                return cur, st
        return None, None

    @staticmethod
    def _cursor_up(world: dict):
        cur = world.get("target") or {}
        return cur.get("cursor_id") if cur.get("active") else None

    def _leave_war_mode(self, world: dict, now: float) -> None:
        """Out of war mode once nothing is being fought, as a player's own toggle (0x72): in war mode a
        double-click on a mobile attacks it, so nothing after a fight may count on being at peace."""
        if not (world.get("self") or {}).get("warmode"):
            self._war_off_tries = 0
            return
        if self._war_off_tries >= WAR_OFF_TRIES or (now - self._war_off_t) < WAR_OFF_RETRY_S:
            return
        if (now - self.last_attack_t) < self.human.reaction("hotkey"):
            return
        self._war_off_t = now
        self._war_off_tries += 1
        if not self.cfg.dry_run:
            self.io.send(actions.war_mode(False))

    def _pack_heavy(self, world: dict) -> str | None:
        """The backpack within PACK_WEIGHT_MARGIN stones of the cap (world.self weight, stats.weight_max)."""
        s = world.get("self") or {}
        weight, cap = s.get("weight"), (s.get("stats") or {}).get("weight_max")
        if weight is None or not cap or weight < cap - PACK_WEIGHT_MARGIN:
            return None
        return f"backpack {weight}/{cap} stones"

    # ------------------------------------------------------------ the harvest captcha
    @staticmethod
    def _open_captcha(world: dict) -> dict | None:
        """The real harvest captcha when it is open: the captcha gump id with its answer entry and a reply
        button besides Guide. The decoys every harvest opens (same words, no buttons) never match."""
        cap = captcha_knowledge()
        for g in reversed(world.get("gumps") or ()):
            if not g.get("open") or fs.gump_id_int(g) != cap["gump_id"]:
                continue
            lay = parse_layout(g.get("layout") or "")
            if cap["answer_entry_id"] in lay["entries"] and any(b != cap["guide_button"] for b in lay["buttons"]):
                return g
        return None

    def _captcha_step(self, world: dict, pos: tuple[int, int], now: float) -> str | None:
        """The captcha rail of loop_lumber (captcha_handoff / captcha_auto), a tick at a time. None when no
        captcha is pending; "wait" while one is (the tick then sends only what keeps the ship and the character
        alive); "timeout" when it stayed unsolved for CAPTCHA_TIMEOUT_S: the run ends.

        A captcha is over only on the server's own word ("Captcha successful.", heard by the sink): the world
        model closes the gump on any reply, ours or the user's, so a gump gone means answered, not solved. A fresh
        captcha gump after an answer is a rejection: a strike, counted until the next success. Who answers is the
        store's captcha mode, read at every captcha: `human` (the default) posts the urgent `captcha` juncture and
        beeps (alerts.handoff) until it is solved in the client; `auto` answers from the layout (captcha.solve)
        after a person's solving time; an unreadable layout, more than CAPTCHA_MAX_STRIKES strikes or an answer
        the server says nothing to for CAPTCHA_REPLY_WAIT_S fall back to the human. While the human is waited
        for the mode is read again: switched to auto, the open captcha goes to the solver."""
        g = self._open_captcha(world)
        c = self._captcha
        if self._captcha_ok:
            self._captcha_ok = False
            self._captcha_strikes = 0
            if c is not None:
                log(f"captcha solved after {now - c['t0']:.0f} s ({c['mode']}); resuming")
                if self.mem is not None:
                    for jid in (c.get("jid"), c.get("threat_jid")):
                        if jid is not None:
                            self.mem.juncture_ack(jid)
                self._captcha = c = None
                self._captcha_resume_t = now + self.human.reaction("read")
        if c is None:
            if g is None:
                return "wait" if now < self._captcha_resume_t else None
            self.captchas += 1
            mode = self.mem.captcha_mode() if self.mem is not None else "human"
            if self.cfg.dry_run:
                mode = "human"                     # a dry run answers nothing
            c = self._captcha = {"t0": now, "mode": mode, "serial": None, "jid": None, "threat_jid": None,
                                 "answer_at": None, "answered_t": None, "next_beep": now, "auto_failed": False,
                                 "mode_read_t": now, "hits": (world.get("self") or {}).get("hits")}
            self._job_event("captcha", pos, mode=mode)
        elif (c["mode"] == "human" and not c["auto_failed"] and g is not None and self.mem is not None
              and not self.cfg.dry_run and (now - c["mode_read_t"]) >= CAPTCHA_MODE_READ_S):
            # the mode is read again while the human is waited for (loop_lumber.captcha_handoff does on every
            # poll): switched to auto, the open captcha goes to the solver
            c["mode_read_t"] = now
            if self.mem.captcha_mode() == "auto":
                log("captcha mode switched to auto while waiting")
                c.update(mode="auto", serial=None, answered_t=None)
        serial = combat._serial(g["serial"]) if g is not None else None
        if g is not None and serial != c["serial"]:
            # a new captcha gump: the first, or the server's answer to a wrong reply
            if c["answered_t"] is not None:
                self._captcha_strikes += 1
                log(f"captcha answer rejected (strike {self._captcha_strikes})")
            c.update(serial=serial, answer_at=None, answered_t=None)
            if c["mode"] == "auto":
                layout = g.get("layout") or ""
                digits = captcha.solve(layout)
                submit = captcha.submit_button(layout, captcha_knowledge()["guide_button"])
                if digits is None or submit is None or self._captcha_strikes > CAPTCHA_MAX_STRIKES:
                    log("captcha auto-solve gave up: "
                        + ("too many rejected answers" if self._captcha_strikes > CAPTCHA_MAX_STRIKES
                           else "no submit button" if submit is None else "layout unreadable"))
                    c.update(mode="human", auto_failed=True)
                else:
                    c.update(digits=digits, submit=submit, answer_at=now + self.human.reaction("captcha"))
        elif g is None and c["answered_t"] is None:
            c["answered_t"] = now                  # answered in the client: its verdict is awaited like ours
        if c["mode"] == "auto":
            if g is not None and c["answered_t"] is None and now >= c["answer_at"]:
                cap = captcha_knowledge()
                c["answered_t"] = now
                log(f"captcha answered {c['digits']!r} (auto-solved from the layout)")
                self.io.send(actions.gump_reply(serial, cap["gump_id"], c["submit"], g.get("layout") or "",
                                                g.get("lines") or [], texts={cap["answer_entry_id"]: c["digits"]}))
            elif c["answered_t"] is not None and (now - c["answered_t"]) > CAPTCHA_REPLY_WAIT_S:
                # neither "Captcha successful." nor a new captcha: the human is asked (the juncture below), with
                # potions and evasion going on, rather than the run ended at sea
                log(f"captcha answer got no server reply within {CAPTCHA_REPLY_WAIT_S:.0f} s: over to the human")
                c.update(mode="human", auto_failed=True)
        if c["mode"] == "human":
            if c["jid"] is None and not c.get("told"):
                c["told"] = True
                log("CAPTCHA up: fishing paused, waiting for the solve in the client")
                if self.mem is not None:
                    c["jid"] = self.mem.juncture(
                        "loop_fishing", "captcha",
                        ("Captcha up; auto-solve did not get it through. " if c["auto_failed"] else "Captcha up; ")
                        + "fishing paused until it is solved in the client. Meanwhile only potions, "
                        "evasion and hull repair go out (no bandage: its target cursor would come up in the "
                        "client you are clicking in)",
                        severity="urgent", data={"mode": "human", "phase": self.phase,
                                                 "auto_failed": c["auto_failed"]})
            if now >= c["next_beep"]:
                c["next_beep"] = now + CAPTCHA_BEEP_S
                alerts.handoff()
        self._set_intent("Captcha up: fishing paused until it is solved", self.phase)
        return "timeout" if (now - c["t0"]) > CAPTCHA_TIMEOUT_S else "wait"

    def _captcha_threat(self, world: dict, me: int, own_ser: int | None, pos: tuple[int, int],
                        hazards: list[ocean_nav.Hazard], player_threats: list, now: float) -> None:
        """Human captcha mode: an attack on us or a threat while the gump waits for the user raises one urgent
        juncture saying so (loop_lumber's captcha wait looks for threats the same way)."""
        c = self._captcha
        if c is None or c["mode"] != "human" or c.get("threat_jid") is not None:
            return
        hits = (world.get("self") or {}).get("hits")
        what = None
        if player_threats:
            what = f"{len(player_threats)} player ship(s) near: evading"
        elif any(hz.kind == "npc_ship" and ocean_nav.ocean_cheb(pos, (hz.x, hz.y)) <= NPC_CLOSE_DANGER_R
                 for hz in hazards):
            what = "an NPC ship within cannon range: steering clear"
        elif hits is not None and c.get("hits") is not None and hits < c["hits"]:
            what = f"under attack (hits {c['hits']} -> {hits}): drinking potions, not fighting back"
        else:
            mob = self._pick_fight_target(world, me, own_ser, now)
            if mob is not None:
                what = f"{mob[2]} in reach: not fighting back"
        if hits is not None and (c.get("hits") is None or hits > c["hits"]):
            c["hits"] = hits
        if what is None:
            return
        log(f"CAPTCHA up and {what}")
        c["threat_jid"] = True
        if self.mem is not None:
            c["threat_jid"] = self.mem.juncture(
                "loop_fishing", "captcha", f"Captcha still up and {what}. Solve it in the client now",
                severity="urgent", data={"mode": "human", "phase": self.phase, "threat": what, "pos": list(pos)})

    def _hull_retreat(self, world: dict, me: int, now: float) -> bool:
        """fc.emergency_hull_retreat on the repair clock plan_ship_repair keeps (one time base)."""
        return fc.emergency_hull_retreat(world, me, hull_floor=self.cfg.hull_retreat_at,
                                         clock=self.repair_clock, now=now)

    def _repair_at_work(self) -> bool:
        """A ship repair is under way: it needs the character to stand still (~10 s) and fails when he walks,
        so no deck walk starts meanwhile."""
        return bool(self.repair_clock.working and self.repair_clock.holding(self.clock()))

    def _crate_again(self) -> bool:
        """A Shipping Crate was refused and the ship is to be docked. True: another try first (loop_ocean)."""
        return False

    def _sail_again(self) -> bool:
        """The ship is docked. True: and launched again, the voyage goes on (loop_ocean); False: home."""
        return False

    def _must_dock(self, world: dict, me: int, now: float) -> str | None:
        """Why the ship has to be docked and the run ended at home, else None: finish requested, the shift's
        limit, the agent gate's wind-down, a critical hull, low supplies."""
        _, finish = self._stop_requested(now)
        if finish or self._time_up(now):
            return "shift limit / finish requested"
        if self.wind_down is not None:
            return self.wind_down
        if self._hull_retreat(world, me, now):
            return "critical hull"
        if self._boarder_stuck is not None:
            return self._boarder_stuck
        sup = boat_dock.supply_check(world, me)
        if not sup.ok:
            return "low supplies: " + ", ".join(sup.missing)
        return None

    # ------------------------------------------------------------ world state helpers
    def _me_and_boat(self, st: dict) -> tuple[int, tuple[int, int] | None, int | None, dict | None]:
        w = st["world"]
        s = w.get("self") or {}
        items = w.get("items") or {}
        me = combat._serial(s["serial"]) if s.get("serial") else 0
        me_key = f"0x{me:08X}" if me else None
        mpos = (st.get("movement") or {}).get("pos")
        self_pos = (
            (int(mpos[0]), int(mpos[1])) if (mpos and len(mpos) >= 2)
            else ((int(s["x"]), int(s["y"])) if (s.get("x") is not None and s.get("y") is not None) else None)
        )

        own_ser = None
        own_boat = None
        boats = w.get("boats") or {}
        known = self.own_ship_serial if self._ship_confirmed else None

        def from_multi(it: dict) -> dict:
            # a ship with no 0xF6 yet: its multi graphic's low 2 bits are its facing (N/E/S/W)
            return {
                "facing": (int(it.get("graphic") or 0) & 3) * 2, "moving": 0, "speed": 0,
                "x": it.get("x"), "y": it.get("y"), "z": it.get("z"),
                "passengers": [me_key] if me_key else [],
            }

        if known is not None:
            # Our ship, once a 0xF6 carrying us has named it, is that serial: gone from both world.boats and
            # world.items it is gone (sunk, or we were taken away from it), and no other ship is taken for it.
            bk = f"0x{known:08X}"
            if bk in boats:
                own_ser = known
                own_boat = dict(boats[bk])
            elif bk in items and items[bk].get("data_type") == 2:
                own_ser = known                  # first seen stationary, or re-sent after leaving view
                own_boat = from_multi(items[bk])
        if me_key and (own_boat is None or me_key not in (own_boat.get("passengers") or ())):
            # A 0xF6 that carries us names the ship we ride: it confirms the serial
            for bk, b in boats.items():
                if me_key in (b.get("passengers") or ()):
                    own_ser = combat._serial(bk)
                    own_boat = dict(b)
                    if not self._ship_confirmed:
                        self._ship_confirmed = True
                        # its passenger list names our Hold too: a Hold guessed before now is looked for again
                        listed = fs.find_hold(w, own_ser, None)
                        if listed is not None and listed != self.hold_serial:
                            if self.hold_serial is not None:
                                log(f"our Hold is 0x{listed:08X} (the ship's 0xF6), not 0x{self.hold_serial:08X}")
                            self.hold_serial = listed
                    break
        if own_ser is None and not self._ship_confirmed and self_pos is not None:
            # No 0xF6 has carried us yet (aboard a ship that hasn't moved since we saw it): the ship multi whose
            # deck we stand on. A guess, made afresh on every read until a 0xF6 confirms it, and never a ship we
            # merely stand beside (another's at the same dock).
            for k, it in items.items():
                if it.get("container") is not None or it.get("data_type") != 2 or it.get("z") != -5:
                    continue
                if (it.get("graphic") or 0) >= 0x60:
                    continue
                if it.get("x") is None or it.get("y") is None:
                    continue
                guess = from_multi(it)
                x0, x1, y0, y1 = self._deck_bounds(guess)
                if x0 <= self_pos[0] <= x1 and y0 <= self_pos[1] <= y1:
                    own_ser, own_boat = combat._serial(k), guess
                    break
        if own_ser is not None:
            if self._ship_confirmed or not self._ashore:
                self.own_ship_serial = own_ser   # ashore or launching, a guess is never kept
            it = items.get(f"0x{own_ser:08X}")
            if own_boat is not None and it and it.get("data_type") == 2 and it.get("graphic") is not None:
                # 0xF3 graphic updates immediately on stationary turns even if world['boats'] lags
                own_boat["facing"] = (int(it["graphic"]) & 3) * 2

        # Position: prefer boat origin when onboard, else movement truth / self
        pos = None
        if own_boat and own_boat.get("x") is not None and own_boat.get("y") is not None:
            pos = (int(own_boat["x"]), int(own_boat["y"]))
        else:
            pos = self_pos
        if self.hold_serial is None and self_pos is not None and own_ser is not None and not self._ashore:
            # our own ship's (its 0xF6 list, else the hatch on the footprint of the ship under our tile), never
            # one seen from the shore or on a ship alongside; None until the world model has it
            self.hold_serial = boat_dock.find_own_hold(w, self_pos)
        return me, pos, own_ser, own_boat

    def _in_view_ship_hazards(self, world: dict, own_ser: int | None) -> list[ocean_nav.Hazard]:
        """Hostile in-view ships only: prefer live `world.boats` (`0xF6`) coordinates over initial
        `world.items` (`0xF3`) spawn coords so moving NPC ships are tracked accurately; ship multis
        have graphic < 0x60 (stilt houses >= 0x60 are excluded)."""
        hazards: list[ocean_nav.Hazard] = []
        own_key = f"0x{own_ser:08X}" if own_ser is not None else None
        boats = world.get("boats") or {}
        items = world.get("items") or {}
        seen: set[str] = set()
        # 1. Live moving/tracked boats from S2C 0xF6
        mobiles = world.get("mobiles") or {}
        for k, b in boats.items():
            if k == own_key:
                continue
            x, y = b.get("x"), b.get("y")
            if x is None or y is None:
                continue
            seen.add(k)
            hazards.append(ocean_nav.Hazard(x, y, radius=14.0, weight=250.0, hard=True, kind="ship_hull"))
            # A ship carrying a friendly player (notoriety 2: our guild or alliance, green) and no hostile one
            # (3 gray, 4 criminal, 5 enemy, 6 murderer) is a friend's: its hull is in the way, its cannons aren't
            # a danger to keep clear of or flee from
            players = [m for m in (mobiles.get(p) for p in b.get("passengers") or ())
                       if m and (m.get("flags") or 0) & 0x20]
            if self._friends_ship(players):
                continue
            hazards.append(ocean_nav.Hazard(x, y, radius=IN_VIEW_NPC_RADIUS, weight=85.0, hard=False, kind="npc_ship"))
        # 2. Stationary ship multis seen via S2C 0xF3 that haven't sent 0xF6 yet
        for k, it in items.items():
            if k == own_key or k in seen or it.get("container") is not None or it.get("data_type") != 2:
                continue
            g = it.get("graphic") or 0
            if g < 0x60:
                x, y = it.get("x"), it.get("y")
                if x is not None and y is not None:
                    hazards.append(ocean_nav.Hazard(x, y, radius=14.0, weight=250.0, hard=True, kind="ship_hull"))
                    # no 0xF6, so no passenger list: its crew are the players standing within its hull (a box
                    # along the facing its multi graphic's low 2 bits give)
                    hw, hl = HULL_HALF_WIDTH, HULL_HALF_LENGTH
                    rx, ry = (hw, hl) if (g & 1) == 0 else (hl, hw)
                    crew = [m for m in mobiles.values()
                            if (m.get("flags") or 0) & 0x20 and m.get("x") is not None and m.get("y") is not None
                            and abs(ocean_nav.wrap_dx(x, m["x"])) <= rx and abs(ocean_nav.wrap_dy(y, m["y"])) <= ry]
                    if self._friends_ship(crew):
                        continue
                    hazards.append(ocean_nav.Hazard(x, y, radius=IN_VIEW_NPC_RADIUS, weight=85.0, hard=False, kind="npc_ship"))
        return hazards

    @staticmethod
    def _friends_ship(players: list[dict]) -> bool:
        """A ship's players make it a friend's: one of ours aboard (notoriety 2: guild or alliance, green) and
        no attackable one (3 gray, 4 criminal, 5 enemy, 6 murderer)."""
        return (any(m.get("notoriety") == 2 for m in players)
                and not any(m.get("notoriety") in combat.ATTACKABLE_NOTORIETY for m in players))

    @staticmethod
    def _route_hits_npc(
        pos: tuple[float, float],
        route: list[tuple[int, int]],
        route_idx: int,
        hazards: list[ocean_nav.Hazard],
        *,
        lookahead_tiles: float = NPC_ROUTE_LOOKAHEAD_TILES,
        danger_r: float = NPC_ROUTE_REPLAN_R,
    ) -> bool:
        """True if the upcoming `lookahead_tiles` of `route` pass within `danger_r` tiles of any NPC ship."""
        if not route:
            return False
        npcs = [(hz.x, hz.y) for hz in hazards if hz.kind in ("npc_ship", "ship_hull")]
        if not npcs:
            return False
        pts: list[tuple[float, float]] = [(float(pos[0]), float(pos[1]))]
        rem = lookahead_tiles
        cur = pts[0]
        for wp in route[min(route_idx, len(route) - 1):]:
            seg = ocean_nav.ocean_dist(cur, wp)
            if seg <= 1e-6:
                continue
            if seg >= rem:
                frac = rem / seg
                dx, dy = ocean_nav.ocean_offset(cur, wp)
                pts.append((cur[0] + dx * frac, cur[1] + dy * frac))
                break
            pts.append((float(wp[0]), float(wp[1])))
            rem -= seg
            cur = pts[-1]
        for a, b in zip(pts, pts[1:]):
            dx, dy = ocean_nav.ocean_offset(a, b)
            seg_len2 = dx * dx + dy * dy
            for nx, ny in npcs:
                if seg_len2 <= 1e-6:
                    d = ocean_nav.ocean_dist(a, (nx, ny))
                else:
                    adx, ady = ocean_nav.ocean_offset(a, (nx, ny))
                    t = max(0.0, min(1.0, (adx * dx + ady * dy) / seg_len2))
                    d = math.hypot(adx - t * dx, ady - t * dy)
                if d <= danger_r:
                    return True
        return False

    @staticmethod
    def _spot_prop_tiles(world: dict) -> list[tuple[int, int]]:
        """The tiles of the Fishing Spot props in view (`FISHING_SPOT_GRAPHICS`, z <= 3): solid to a hull."""
        pts: list[tuple[int, int]] = []
        for it in (world.get("items") or {}).values():
            if it.get("container") is not None or it.get("data_type") == 2:
                continue
            if it.get("graphic") not in fs.FISHING_SPOT_GRAPHICS:
                continue
            x, y, z = it.get("x"), it.get("y"), it.get("z")
            if x is not None and y is not None and (z is None or z <= 3):
                pts.append((int(x), int(y)))
        return pts

    def _in_view_spot_hazards(self, world: dict) -> list[ocean_nav.Hazard]:
        """Cluster in-view Fishing Spot water props into hard navigation obstacles so the ship routes
        AROUND Fishing Spots instead of running aground on them."""
        pts = self._spot_prop_tiles(world)
        clusters: list[list[tuple[int, int]]] = []
        for p in pts:
            placed = False
            for cl in clusters:
                if max(abs(p[0] - cl[0][0]), abs(p[1] - cl[0][1])) <= 4:
                    cl.append(p)
                    placed = True
                    break
            if not placed:
                clusters.append([p])
        out: list[ocean_nav.Hazard] = []
        for cl in clusters:
            cx = sum(p[0] for p in cl) / len(cl)
            cy = sum(p[1] for p in cl) / len(cl)
            out.append(ocean_nav.Hazard(cx, cy, radius=5.0, weight=200.0, hard=True, kind="fishing_spot"))
        return out

    def _remember_npc_ships(self, spy: fs.SpyglassParsed | None, origin: tuple[float, float], scan_t: float | None,
                            now: float) -> list[ocean_nav.Hazard]:
        """The danger rings of NPC ships the Spyglass placed (rows within 130 tiles) and no longer does: the plan
        that gave way to them must not forget them as the ship sails off. Live 20261231 23:41:00-23:41:52: three
        ships plugged the channel west at 118-125 tiles, the route turned south, at 136 tiles they were no hazard
        any more and the route turned back to them, again and again (the same place at 22:49:52, before Logan died).
        A remembered ship keeps the place of its last placing for NPC_MEMORY_TTL_S after the last row that fits it
        (its name at its distance); it is dropped when another placing of that name is near, when its row no
        longer fits, and when we are so near its place that it would be placed afresh."""
        mem = [m for m in self._npc_memory if m[0] > now]
        if spy is not None and scan_t is not None and scan_t != self._npc_memory_scan_t:
            self._npc_memory_scan_t = scan_t
            rows = [r for r in spy.rows if r.kind == "npc_ship"]
            placed = [(r.name, r.est_pos(origin)) for r in rows if r.distance <= NPC_PLACED_MAX]
            kept = []
            for exp, name, xy in mem:
                d = ocean_nav.ocean_cheb(origin, xy)            # as a row's distance
                if d <= NPC_MEMORY_NEAR or any(
                        n == name and ocean_nav.ocean_dist(p, xy) <= NPC_MEMORY_SAME_R for n, p in placed):
                    continue
                listed = [r.distance for r in rows if r.name == name]
                if listed and d <= (spy.other_radius or NPC_PLACED_MAX):
                    if min(abs(f - d) for f in listed) > NPC_MEMORY_FIT:
                        continue                                # it is elsewhere now
                    exp = now + NPC_MEMORY_TTL_S
                kept.append((exp, name, xy))
            mem = kept + [(now + NPC_MEMORY_TTL_S, n, p) for n, p in placed]
            self._npc_placed = [p for _, p in placed]
        self._npc_memory = mem
        return [ocean_nav.Hazard(x, y, radius=28.0, weight=45.0, hard=False, kind="npc_ship")
                for _, _, (x, y) in mem if (x, y) not in self._npc_placed]

    def _remember_player_ships(self, threats: list[tuple[float, float]], now: float) -> None:
        """Record live player-ship sightings with a 2-minute TTL so we don't bounce right back
        into a player-occupied Fishing Spot as soon as evade_clear_s expires."""
        self.player_memory = [(exp, xy) for exp, xy in self.player_memory if exp > now]
        exp_new = now + PLAYER_MEMORY_TTL_S
        for tx, ty in threats:
            updated = False
            for i, (_, old_xy) in enumerate(self.player_memory):
                if ocean_nav.ocean_dist((tx, ty), old_xy) <= 35.0:
                    self.player_memory[i] = (exp_new, (float(tx), float(ty)))
                    updated = True
                    break
            if not updated:
                self.player_memory.append((exp_new, (float(tx), float(ty))))

    def _near_player_hazard(self, xy: tuple[float, float], hazards: list[ocean_nav.Hazard]) -> bool:
        return any(
            hz.kind.startswith("player_") and ocean_nav.ocean_dist(xy, (hz.x, hz.y)) < PLAYER_SPOT_AVOID_R
            for hz in hazards
        )

    def _collect_hazards_and_threats(self, world: dict, pos: tuple[int, int], own_ser: int | None, now: float):
        hazards = (
            self._in_view_ship_hazards(world, own_ser)
            + self._in_view_spot_hazards(world)
            + self.helm.blocked_hazards(now)
        )
        threats: list[tuple[float, float]] = []
        spy_g = fs.find_spyglass_gump(world)
        spy = fs.parse_spyglass_gump(spy_g) if spy_g is not None else None
        origin, scan_t = pos, None
        if spy is not None:
            sc = world.get("spyglass_scan")
            if sc and sc.get("x") is not None and sc.get("y") is not None:
                origin, scan_t = (sc["x"], sc["y"]), sc.get("t")
            shz, sth = fs.spyglass_hazards(spy, origin)
            hazards.extend(shz)
            threats.extend(sth)
        hazards.extend(self._remember_npc_ships(spy, origin, scan_t, now))
        for x, y in self._players_on_water(world, own_ser):
            threats.append((x, y))
            hazards.append(ocean_nav.Hazard(x, y, radius=PLAYER_SPOT_AVOID_R, weight=120.0, hard=False, kind="player_unknown"))
        self._remember_player_ships(threats, now)
        for _, (px, py) in self.player_memory:
            hazards.append(ocean_nav.Hazard(px, py, radius=PLAYER_SPOT_AVOID_R, weight=140.0, hard=False, kind="player_recent"))
        return spy, hazards, threats

    @staticmethod
    def _players_on_water(world: dict, own_ser: int | None) -> list[tuple[int, int]]:
        """Any non-friendly player mobile visually in view on water, not aboard our ship."""
        out = []
        s = world.get("self") or {}
        own_key = f"0x{own_ser:08X}" if own_ser is not None else None
        own_pass = set(((world.get("boats") or {}).get(own_key) or {}).get("passengers") or ())
        for k, m in (world.get("mobiles") or {}).items():
            if k == s.get("serial") or k in own_pass:
                continue
            if not ((m.get("flags") or 0) & 0x20) or m.get("notoriety") in (2, 7):
                continue
            x, y, z = m.get("x"), m.get("y"), m.get("z")
            if x is not None and y is not None and (z is None or z <= -1):
                out.append((x, y))
        return out

    def _humanized_spyglass_click(self, spy: fs.SpyglassState, spy_g: dict, btn: int, now: float) -> bool:
        """Non-blocking humanized reaction delay before clicking a Spyglass gump button
        (matches user's measured 0.38-5.15s / median 2.25s gump->click latency without blocking evasion/combat)."""
        pend = self._spy_pending
        if pend is None or pend[0] != spy.serial or pend[1] != btn:
            delay = self.human.reaction("spyglass_track")
            if self.human.p.enabled:
                delay = max(0.65, min(4.8, delay))
            self._spy_pending = (spy.serial, btn, now + delay)
            return False
        if now < pend[2]:
            return False
        self._spy_pending = None
        if not self.cfg.dry_run:
            # the Spyglass gump is re-sent every 6 s under a new serial, and this tick's state may be older than
            # the last one (a bandage's cursor wait, a name query): a reply to a replaced gump is one the server
            # drops and no client sends, so the click waits for a tick that sees the gump it is for
            live = self._live_gump(fs.GUMP_SPYGLASS)
            if live is None or combat._serial(live.get("serial") or 0) != spy.serial:
                return False
            self.io.send(actions.gump_reply(
                spy.serial, fs.GUMP_SPYGLASS, btn,
                spy_g.get("layout") or "", spy_g.get("lines") or (),
            ))
        return True

    def _live_gump(self, gump_id: int) -> dict | None:
        """The open gump `gump_id` in a state read now (its events go to the sink like any poll's)."""
        st, _ = self.io.poll()
        for g in reversed(st["world"].get("gumps") or ()):
            if g.get("open") and fs.gump_id_int(g) == gump_id:
                return g
        return None

    # ------------------------------------------------------------ routing & helm execution
    def _plan_route(self, pos: tuple[int, int], goal: tuple[int, int], hazards: list[ocean_nav.Hazard]) -> bool:
        """Plan `self.route` to `goal`. One OceanMap.route call: its min_clearance is a cost, not a wall, so it
        takes a one-cell channel where that is the way, and a failure is remembered there (asking again is a
        lookup). A search that soft zones (ships' danger rings, remembered player ships) spent its budget on is
        asked once more with the hard obstacles only: a way through a zone to keep clear of beats none."""
        far_cost = self._far_cost()
        pts = self.om.route(pos, goal, hazards=hazards, min_clearance=2, allow_wrap=True, far_cost=far_cost)
        if not pts:
            hard = [hz for hz in hazards if hz.hard]
            if len(hard) != len(hazards):
                pts = self.om.route(pos, goal, hazards=hard, min_clearance=2, allow_wrap=True, far_cost=far_cost)
        if not pts:
            return False
        self.route = pts
        self.route_idx = 1 if len(pts) > 1 and ocean_nav.ocean_dist(pos, pts[0]) <= WAYPOINT_ARRIVAL_R else 0
        self.route_goal = goal
        self._escape_route = False
        return True

    def _far_cost(self) -> float:
        """What a cell of the far side costs a route more than one of ours."""
        return ocean_nav.FAR_COST

    def _replan_route(self, pos: tuple[int, int], goal: tuple[int, int], hazards: list[ocean_nav.Hazard],
                      now: float) -> bool:
        """_plan_route for a route already being sailed (a fresh Spyglass scan, an NPC ship near its legs). The
        new plan is taken unless it turns the ship about for the second time within ROUTE_REVERSAL_GAP_S while
        the route in hand still keeps NPC_CLOSE_DANGER_R off every NPC ship: then the route in hand is kept.
        Spyglass rows give a ship's place by a distance and one of eight compass words, so its estimate jumps
        from scan to scan, and two ways round an island of near equal cost swap with it. Live 20261231
        22:49:52-22:52:17: the plan to a dock 320 tiles west swung between west and south-east, and the helm
        sent some 130 commands within ten tiles of one place."""
        old_route, old_idx, old_escape = self.route, self.route_idx, self._escape_route
        if not self._plan_route(pos, goal, hazards):
            return False

        def heading(route, idx):
            for wp in route[idx:]:
                dx, dy = ocean_nav.ocean_offset(pos, wp)
                n = math.hypot(dx, dy)
                if n >= ROUTE_HEADING_MIN_TILES:
                    return dx / n, dy / n
            return None

        h_old = heading(old_route, old_idx) if old_route else None
        h_new = heading(self.route, self.route_idx)
        if h_old is None or h_new is None or (h_old[0] * h_new[0] + h_old[1] * h_new[1]) >= 0.0:
            return True
        turns = self._route_reversals[1] if self._route_reversals[0] == goal else 0
        gap = min(ROUTE_REVERSAL_GAP_S * 2 ** max(0, turns - 1), ROUTE_REVERSAL_GAP_MAX_S)
        if (now - self._route_reversed_t) < gap and not self._route_hits_npc(
                pos, old_route, old_idx, hazards, lookahead_tiles=45.0, danger_r=NPC_CLOSE_DANGER_R):
            self.route, self.route_idx, self._escape_route = old_route, old_idx, old_escape
            return True
        self._route_reversed_t = now
        self._route_reversals = (goal, turns + 1)
        log(f"new route to {goal[0]},{goal[1]} turns the ship about at {pos[0]},{pos[1]} "
            f"({turns + 1} on the way there, {self.phase})")
        return True

    def _route_to(self, pos: tuple[int, int], goal: tuple[int, int], hazards: list[ocean_nav.Hazard]) -> bool:
        """Water connects us to `goal` (OceanMap.reachable: a label lookup) and a route to it is planned: it is
        `self.route` then. The `reachable=` of the dock pickers, so the dock picked is one we can sail to; the
        ship is never pointed straight at a goal no route reaches."""
        return bool(self.om.reachable(pos, goal)) and self._plan_route(pos, goal, hazards)

    def _corpse_leg(self, boat_xy: tuple[int, int], goal: tuple[int, int], hazards: list[ocean_nav.Hazard]) -> bool:
        """The ship's move beside a corpse: a planned route; where the planner has none (its start or goal inside
        a spot's hard zone), one straight leg, but only up to CORPSE_DIRECT_MAX tiles and with every tile of its
        line on sailable water. False when neither is to be had: the caller leaves the corpse."""
        if self._plan_route(boat_xy, goal, hazards):
            return True
        dist = ocean_nav.ocean_dist(boat_xy, goal)
        if dist > CORPSE_DIRECT_MAX:
            return False
        dx, dy = ocean_nav.ocean_offset(boat_xy, goal)
        steps = max(1, int(math.ceil(dist)))
        for i in range(1, steps + 1):
            if not self.om.is_sailable(boat_xy[0] + dx * i / steps, boat_xy[1] + dy * i / steps):
                return False
        self.route, self.route_idx, self.route_goal = [goal], 0, goal
        return True

    def _unreachable_spot(self, xy: tuple[int, int]) -> None:
        """No route to this Fishing Spot: into recent_spots at once, so its arrow isn't planned for every tick."""
        log(f"no route to Fishing Spot {xy}: skipping it")
        self.recent_spots = (self.recent_spots + [xy])[-RECENT_SPOTS_MAX:]

    def _stuck(self, pos: tuple[int, int], now: float, why: str) -> str:
        """The ship cannot be sailed from here: stop and hand over (`stuck_at_sea`, end_reason `stalled`)."""
        self._stop_ship(now)
        log(f"stuck at {pos} ({why}): stopped")
        self._juncture("stuck_at_sea", "attention",
                       f"{self.cfg.ship_name} is stuck at {pos[0]},{pos[1]}: {why}; stopped",
                       pos=list(pos), why=why, phase=self.phase)
        self._job_event("stuck_at_sea", pos, why=why, phase=self.phase)
        self.end_reason = "stalled"
        self._set_intent("Stopped: stuck at sea", "stopped")
        return "stopped"

    def _no_dock(self, pos: tuple[int, int], now: float, why: str) -> str:
        """No friendly dock can be sailed to from here: stop and hand over, never sail blind at one."""
        self._stop_ship(now)
        log(f"no reachable dock from {pos} ({why}): stopped")
        self._juncture("stuck_at_sea", "attention",
                       f"No friendly dock is reachable from {pos[0]},{pos[1]} ({why}); {self.cfg.ship_name} stopped",
                       pos=list(pos), why=why, phase=self.phase)
        self.end_reason = "stalled"
        self._set_intent("Stopped: no reachable dock", "stopped")
        return "stopped"

    def _spot_standoff_goal(
        self,
        pos: tuple[int, int],
        spot_xy: tuple[int, int],
        hazards: list[ocean_nav.Hazard],
        *,
        min_dist: float = 6.5,
        max_dist: float = 10.5,
        ideal_dist: float = 7.5,
    ) -> tuple[int, int]:
        """Pick an open-water standoff tile beside a Fishing Spot so the 5x13 ship stops cleanly
        clear of the solid 3x3 spot props rather than ramming its center."""
        # Include the target spot itself as a hard obstacle so standoff never picks its center
        spot_hz = [ocean_nav.Hazard(spot_xy[0], spot_xy[1], radius=5.0, weight=200.0, hard=True, kind="fishing_spot")]
        st_pt = self.om.spot_standoff_point(
            spot_xy,
            min_dist=min_dist,
            max_dist=max_dist,
            ideal_dist=ideal_dist,
            min_clearance=2,
            prefer_from=pos,
            hazards=list(hazards) + spot_hz,
        )
        if st_pt is not None:
            return st_pt
        return self.om.approach_point(spot_xy, min_clearance=2, max_radius=12, prefer_from=pos) or spot_xy

    def _sail_along_route(
        self,
        pos: tuple[int, int],
        boat: dict | None,
        hazards: list[ocean_nav.Hazard],
        now: float,
        *,
        final_arrival_r: float = SPOT_ARRIVAL_R,
    ) -> tuple[bool, bool]:
        """Advance along `self.route`. Returns `(arrived, stalled_abort)`."""
        if not self.route:
            return False, False
        if self._server_quiet:
            # the server is silent (a hitch: 36 s seen live): what the helm sent is neither refused nor confirmed,
            # so nothing is sent into it and no stall is counted; the tick that hears it again resets the helm
            return False, False
        if (self._escape_route and self._breakout_goal is None and self._escape_threats
                and (now - self._evade_plan_t) >= EVADE_DIRECT_REPLAN_S
                and self._legs_covered(pos, self.route[self.route_idx:], hazards)):
            # a hull has come to lie on the escape's legs (any hull: a friend's is as solid): the escape is
            # planned again with it known, since these legs are not replanned like an ordinary route's
            if not self._plan_escape(pos, self._escape_threats, hazards, now, dist=self._escape_dist):
                self._stop_ship(now)
                return False, False
        facing = int((boat or {}).get("facing") or 0)
        speed = boat_ctl.boat_speed_tps(boat)
        while self.route_idx < len(self.route) - 1 and ocean_nav.ocean_dist(pos, self.route[self.route_idx]) <= WAYPOINT_ARRIVAL_R:
            self.route_idx += 1
        wp = self.route[self.route_idx]
        is_last = self.route_idx == len(self.route) - 1
        arr_r = final_arrival_r if is_last else WAYPOINT_ARRIVAL_R
        # Obstacle-aware clearance: include nearby hard hazards (Fishing Spots, other ship hulls, blocked)
        # so we strafe cleanly instead of swinging a 13-tile hull into an obstacle!
        cl_tiles = self.om.clearance_tiles(pos[0], pos[1])
        for hz in hazards:
            if hz.hard:
                d_hz = ocean_nav.ocean_dist(pos, (hz.x, hz.y))
                # another ship's hull: our bow sweeps 6 tiles and its own reaches at most 9 from its origin, so from
                # 16 tiles on the ship may turn. Its 14-tile zone plus the 12 tiles a shore needs forbade it under 26:
                # live 20270101 00:06:34-00:07:07 we fled an NPC ship backward at half speed, 13-20 tiles ahead of it
                hd = int(max(0.0, d_hz - HULL_TURN_R + boat_ctl.TURN_CLEARANCE_TILES if hz.kind == "ship_hull"
                             else d_hz - hz.radius))
                if hd < cl_tiles:
                    cl_tiles = hd
        # Port/starboard open-water clearance 8 tiles out (guides lateral unstick if repeatedly bumped)
        ldx, ldy = ocean_nav.DIR_DELTAS[((facing & 6) - 2) & 7]
        rdx, rdy = ocean_nav.DIR_DELTAS[((facing & 6) + 2) & 7]
        left_cl = self.om.clearance_tiles(pos[0] + ldx * 8, pos[1] + ldy * 8)
        right_cl = self.om.clearance_tiles(pos[0] + rdx * 8, pos[1] + rdy * 8)
        act = self.helm.step(
            pos, facing, wp,
            arrival_r=arr_r,
            speed_tps=speed,
            shore_clearance_tiles=cl_tiles,
            side_clearances=(left_cl, right_cl),
            is_final=is_last,
            hull=self._hull_room,
            legs=self.route[self.route_idx:],
            now=now,
        )
        if act.command and not self.cfg.dry_run:
            boat_ctl.send_cmd(self.io, act.command)
        if act.stalled and self.cfg.dry_run:
            # nothing was sent, so a ship that did not do what the helm wanted has not stalled
            self.helm.reset()
        elif act.stalled:
            self.stats.stalls += 1
            log(f"helm stall {self.helm.stall_count} of {STALL_ABORT_LIMIT} at {pos[0]},{pos[1]} ({self.phase})")
            if self.helm.stall_count >= STALL_ABORT_LIMIT:
                return False, True
            # (an escape's legs each keep their distance from the threat: a route planned afresh to their end
            # would not; the evade phase plans the escape again itself)
            if self.route_goal is not None and not self._escape_route:
                self._plan_route(pos, self.route_goal, hazards + self.helm.blocked_hazards(now))
        if act.arrived and is_last:
            self.route = []
            self.route_idx = 0
            return True, False
        return False, False

    @staticmethod
    def _legs_covered(pos: tuple[int, int], legs: list[tuple[int, int]], hazards: list[ocean_nav.Hazard]) -> bool:
        """A hard hazard we are not already inside of lies on the way from `pos` along `legs`."""
        hard = [hz for hz in hazards if hz.hard and ocean_nav.ocean_dist(pos, (hz.x, hz.y)) > hz.radius]
        if not hard:
            return False
        a = (float(pos[0]), float(pos[1]))
        for b in legs:
            dx, dy = ocean_nav.ocean_offset(a, b)
            seg2 = dx * dx + dy * dy
            for hz in hard:
                adx, ady = ocean_nav.ocean_offset(a, (hz.x, hz.y))
                t = 0.0 if seg2 <= 1e-6 else max(0.0, min(1.0, (adx * dx + ady * dy) / seg2))
                if math.hypot(adx - t * dx, ady - t * dy) <= hz.radius:
                    return True
            a = (float(b[0]), float(b[1]))
        return False

    def _stop_ship(self, now: float):
        cmd = self.helm.stop(now)
        if cmd and not self.cfg.dry_run:
            boat_ctl.send_cmd(self.io, cmd)

    # ------------------------------------------------------------ evasion without a waypoint
    def _escape_heading(
        self,
        pos: tuple[int, int],
        threats: list[tuple[float, float]],
        hazards: list[ocean_nav.Hazard],
    ) -> tuple[int, int] | None:
        """A waypoint straight away from the nearest of `threats`, for when there is no evasion waypoint or no
        route to it (a strait, a harbour): the 8-way heading directly away, else the one 45 degrees to either
        side, the first with EVADE_DIRECT_MIN tiles of sailable water clear of hard hazards ahead, as far along
        it as that holds (to EVADE_DIRECT_RUN). None when all three run into land."""
        nearest = min(threats, key=lambda t_xy: ocean_nav.ocean_dist(pos, t_xy))
        away = ocean_nav.ocean_dir(nearest, pos)
        hard = [hz for hz in hazards if hz.hard]
        x_max, y_max = self.om.w * self.om.cell, self.om.h * self.om.cell
        here = None
        for d in (away, (away + 1) & 7, (away - 1) & 7):
            dx, dy = ocean_nav.DIR_DELTAS[d]
            run = 0
            for step in range(4, EVADE_DIRECT_RUN + 1, 4):
                px, py = self.om.place(pos[0] + dx * step, pos[1] + dy * step)
                if not (0 <= px < x_max and 0 <= py < y_max) or not self.om.is_sailable(px, py):
                    break
                if any(ocean_nav.ocean_dist((px, py), (hz.x, hz.y)) <= hz.radius for hz in hard):
                    break
                run, here = step, (int(px), int(py))
            if run >= EVADE_DIRECT_MIN:
                return here
        return None

    def _plan_escape(
        self,
        pos: tuple[int, int],
        threats: list[tuple[float, float]],
        hazards: list[ocean_nav.Hazard],
        now: float,
        *,
        dist: int,
    ) -> bool:
        """Plan the route away from `threats`: the legs of OceanMap.evasion_route, followed as they are (each
        keeps its distance from every threat; a route of our own to their end point knows the threats only as a
        cost and may pass them), else straight along _escape_heading (`_evade_direct`). False, with the route
        emptied, when neither is to be had: the caller stops the ship rather than keep its last heading.
        The way out keeps its distance from the other ships about as well (NPC ships within ESCAPE_NPC_R, player
        ships within ESCAPE_PLAYER_R), unless no such way exists. Live 20270101 00:06:30: the escape from a carrack
        112 tiles off led from 36 to 13 tiles of an NPC ship, which then kept beside us for 40 s."""
        self._evade_plan_t = now
        self._escape_route = True
        self._escape_threats, self._escape_dist = list(threats), dist
        # (a player ship fled from is not heeded a second time at the places it was seen at before)
        players = any(hz.kind.startswith("player_") and (hz.x, hz.y) in threats for hz in hazards)
        others = [(hz.x, hz.y) for hz in hazards
                  if (hz.x, hz.y) not in threats and ocean_nav.ocean_cheb(pos, (hz.x, hz.y)) <= (
                      ESCAPE_NPC_R if hz.kind == "npc_ship"
                      else ESCAPE_PLAYER_R if hz.kind.startswith("player_") and not players else -1.0)]
        legs = self.om.evasion_route(pos, list(threats) + others, hazards=tuple(hazards), dist=dist) if others else None
        if not legs:
            legs = self.om.evasion_route(pos, threats, hazards=tuple(hazards), dist=dist)
        if legs:
            self.route = [(int(x), int(y)) for x, y in legs]
            # the first point is the start cell's centre: behind us already
            self.route_idx = 1 if (len(legs) > 1
                                   and ocean_nav.ocean_dist(pos, self.route[0]) <= WAYPOINT_ARRIVAL_R) else 0
            self.route_goal = self.route[-1]
            self._evade_direct = False
            return True
        self._evade_direct = True
        wp = self._escape_heading(pos, threats, hazards)
        if wp is None:
            self.route, self.route_idx, self.route_goal = [], 0, None
            return False
        self.route, self.route_idx, self.route_goal = [wp], 0, wp
        return True

    def _room(self, world: dict, me: int, own_ser: int | None, pos: tuple[int, int]) -> hull_mod.HullRoom | None:
        """The room round our ship, or None while its multi isn't in the world model."""
        g = ((world.get("items") or {}).get(f"0x{own_ser:08X}") or {}).get("graphic") if own_ser is not None else None
        if g is None:
            return None
        return hull_mod.HullRoom(self.om, int(g), pos, hull_mod.other_ship_hulls(world, me, own_ser),
                                 self._spot_prop_tiles(world))

    def _plan_breakout(self, pos: tuple[int, int], npcs: list[tuple[float, float]],
                       hazards: list[ocean_nav.Hazard], now: float) -> bool:
        """The route out past NPC ships that have us boxed in: to open water beyond their leash, with their hulls
        as the only walls. Their guns reach us wherever we lie in the box, so going past costs a volley or two and
        staying costs the ship (13 of 50 simulated voyages ended so). The goal is kept while it can be reached."""
        if now - self._breakout_failed_t < BREAKOUT_REPLAN_S:
            self.route, self.route_idx, self.route_goal = [], 0, None
            return False
        self._breakout_t = now
        walls = [replace(hz, radius=BREAKOUT_HULL_R) if hz.kind == "ship_hull" else hz
                 for hz in hazards if hz.hard and hz.kind != "blocked"]
        if self._breakout_goal is not None and ocean_nav.ocean_dist(pos, self._breakout_goal) > 16.0 \
                and self._plan_route(pos, self._breakout_goal, walls):
            self._escape_route = True
            return True
        best, best_len = None, math.inf
        for dist in BREAKOUT_DISTS:
            for a in range(16):
                gx, gy = self.om.place(pos[0] + dist * math.cos(a * math.pi / 8), pos[1] + dist * math.sin(a * math.pi / 8))
                if not self.om.is_sailable(gx, gy, 3) or any(ocean_nav.ocean_dist((gx, gy), n) < NPC_LEASH_R + 10 for n in npcs):
                    continue
                goal = (int(gx), int(gy))
                if not self._route_to(pos, goal, walls):
                    continue
                track = [pos] + self.route[self.route_idx:]
                length = sum(ocean_nav.ocean_dist(p, q) for p, q in zip(track, track[1:]))
                if length < best_len:
                    best, best_len = (self.route, self.route_idx, goal), length
            if best is not None:
                break
        if best is None:
            self._breakout_failed_t = now
            self.route, self.route_idx, self.route_goal = [], 0, None
            return False
        self.route, self.route_idx, self.route_goal = best
        if self._breakout_goal is None:
            log(f"boxed in by {len(npcs)} NPC ship(s) at {pos[0]},{pos[1]}: breaking out to {best[2][0]},{best[2][1]}")
        self._breakout_goal = best[2]
        self._escape_route = True
        return True

    # ------------------------------------------------------------ a spot out of reach
    def _pick_spot(self, spy: fs.SpyglassParsed, origin: tuple[float, float], **kw) -> fs.SpyglassRow | None:
        """The Spyglass row of the Fishing Spot to track (fs.pick_fishing_spot)."""
        return fs.pick_fishing_spot(spy, origin, **kw)

    def _patrol_to(self, pos: tuple[int, int], hazards: list[ocean_nav.Hazard]) -> tuple[int, int] | None:
        """Where to search for Fishing Spots next."""
        return self.om.patrol_waypoint(pos, visited=self.visited_patrol, hazards=hazards)

    def _can_fish_here(self, w: dict, pos: tuple[int, int], s_xy: tuple[int, int]) -> bool:
        """On the way to the spot: near enough, with a prop in reach, to stop short of the standoff."""
        return (fs.find_spot_target(w, s_xy, spot_pos=self.target_spot) is not None
                and (ocean_nav.ocean_dist(pos, self.target_spot) <= 9.5 or self.helm.stall_count >= 1))

    def _spot_phase(self) -> str:
        """Back to the spot we hold (its fish phase also closes a fished-out one, with the bookkeeping), else sail."""
        return "fish" if self.target_spot is not None else "sail"

    def _abandon_spot(self) -> None:
        """Give the spot up: into recent_spots so the Spyglass doesn't pick it again, and back to sailing."""
        if self.target_spot is not None:
            self.recent_spots = (self.recent_spots + [self.target_spot])[-RECENT_SPOTS_MAX:]
        self.target_spot = None
        self._spawned_spot_xy = None
        self._closing_in = False
        self._spot_done = False
        self.fisher.reset()
        self.route, self.route_idx, self.route_goal = [], 0, None
        self.phase = "sail"

    def _closer_standoff(
        self,
        pos: tuple[int, int],
        spot: tuple[int, int],
        hazards: list[ocean_nav.Hazard],
    ) -> tuple[int, int] | None:
        """Where the ship moves to bring the character into reach of `spot`: a standoff tile nearer the spot than
        we are, else CLOSE_IN_NUDGE tiles straight toward it; a real move either way (CLOSE_IN_MIN_MOVE tiles from
        here) and never within SPOT_KEEP_OFF of the spot's centre. None when the ship can't get closer."""
        d_now = ocean_nav.ocean_dist(pos, spot)
        ring_max = min(7.5, d_now - CLOSE_IN_MIN_MOVE)
        if ring_max >= SPOT_KEEP_OFF:
            pt = self.om.spot_standoff_point(
                spot, min_dist=SPOT_KEEP_OFF, max_dist=ring_max, ideal_dist=min(6.0, ring_max),
                min_clearance=2, prefer_from=pos, hazards=hazards,
            )
            if pt is not None and ocean_nav.ocean_dist(pos, pt) >= CLOSE_IN_MIN_MOVE:
                return pt
        step = min(CLOSE_IN_NUDGE, d_now - SPOT_KEEP_OFF)
        if step >= CLOSE_IN_MIN_MOVE:
            dx, dy = ocean_nav.ocean_offset(pos, spot)
            gx, gy = int(round(pos[0] + dx / d_now * step)), int(round(pos[1] + dy / d_now * step))
            if self.om.is_sailable(gx, gy):
                return gx, gy
        return None

    def _close_in_on_spot(
        self,
        w: dict,
        pos: tuple[int, int],
        s_xy: tuple[int, int],
        own_boat: dict | None,
        hazards: list[ocean_nav.Hazard],
        now: float,
    ) -> str:
        """The spot is out of the character's reach (the server's "You must be closer", or its props in view
        beyond fs.FISHING_RANGE of his tile). At most CLOSE_IN_MAX times per spot, then it is given up: a few deck
        steps toward the prop first; when those don't bring him nearer, the ship to a closer standoff (`to_spot`
        with `_closing_in`, which hands back only after the ship moved, stalled or timed out)."""
        if self._repair_at_work():
            return self.phase                  # a repair needs him still: the close-in waits, uncounted
        spot = self.target_spot
        if self._closer_spot != spot:
            self._closer_spot, self._closer_n = spot, 0
        self._closer_n += 1
        self.fisher.need_closer = False
        if self._closer_n >= CLOSE_IN_MAX:
            log(f"Fishing Spot {spot} still out of reach on try {self._closer_n}: leaving it")
            self._abandon_spot()
            return self.phase
        far = fs.find_spot_target(w, s_xy, max_range=SPOT_SIGHT_R, spot_pos=spot)
        aim = (int(far[1]["x"]), int(far[1]["y"])) if far is not None else spot
        d_before = max(abs(aim[0] - s_xy[0]), abs(aim[1] - s_xy[1]))
        p_after = self._step_on_deck_toward(aim, own_boat=own_boat, max_steps=6, allow_sidestep=True, stop_dist=4)
        if p_after is not None and max(abs(aim[0] - p_after[0]), abs(aim[1] - p_after[1])) < d_before:
            return self.phase
        goal = self._closer_standoff(pos, spot, hazards)
        if goal is None:
            log(f"Fishing Spot {spot} out of reach and no closer water for the ship: leaving it")
            self._abandon_spot()
            return self.phase
        if not self._plan_route(pos, goal, hazards):
            self.route, self.route_idx, self.route_goal = [goal], 0, goal
        self._closing_in = True
        self._close_in_t = now
        self.phase = "to_spot"
        return self.phase

    # ------------------------------------------------------------ ship hotbars, Hold & Spyglass upkeep
    @staticmethod
    def _gump_open(world: dict, gump_id: int) -> bool:
        return any(g.get("open") and fs.gump_id_int(g) == gump_id for g in world.get("gumps") or ())

    def _ready_ship_aboard(self, st: dict) -> dict:
        """Started aboard: bring up what boat_dock.startup_ship does after a launch and is missing now. The ship
        hotbars (Hull/Sails/Guns and the repair cooldown are read from them) only when their gumps aren't open,
        and the Hold opened once so its contents are known; the Spyglass and Continuous Search are the per-tick
        upkeep's (_ship_ui_upkeep)."""
        if self.cfg.dry_run:
            return st
        for cmd, gump_id in (("[ShipHotbars", fc.GUMP_SHIP_STATUS), ("[AbilitiesHotbar", fc.GUMP_SHIP_ABILITIES)):
            if self._gump_open(st["world"], gump_id):
                continue
            boat_ctl.send_cmd(self.io, cmd)
            self.sleep(0.3 + self.human.reaction("hotkey"))
            st, _ = self.io.poll()
        st = self._open_pack(st)
        return self._open_hold(st)

    def _open_pack(self, st: dict) -> dict:
        """The backpack opened, as a player opens it (its double-click, answered by the server's 0x24), when the
        client has neither opened it this session nor been sent anything in it: until then the world model shows
        an empty pack, and every supply would read as missing."""
        w = st["world"]
        me = combat._serial((w.get("self") or {}).get("serial") or 0)
        items = w.get("items") or {}
        pack = combat.backpack(items, me)
        if pack is None or self.cfg.dry_run:
            return st
        pk = f"0x{pack:08X}"
        if pk in (w.get("containers") or ()) or any(it.get("container") == pk for it in items.values()):
            return st
        log("backpack not opened this session: opening it")
        return boat_dock._open_container_wait(self.io, pack, clock=self.clock, sleep=self.sleep)

    def _hold_loaded(self, world: dict) -> bool:
        """The Ship's Hold was opened this session, so the world model has its contents (world.containers)."""
        return self.hold_serial is not None and f"0x{self.hold_serial:08X}" in (world.get("containers") or ())

    # What the Hold held when its contents were last known. The world model drops the ship and all in it when the
    # character crosses the East-West ocean wrap a packet ahead of his ship (prune_range's distances are flat, like
    # the client's); the ship is re-sent, what is in its Hold only when that is opened again. Live 20261231 23:20
    # and 23:22: with 11 Special Fishing Nets aboard the count read 8 at most and the 8-net trigger came and lapsed.
    def _hold_last_known(self) -> tuple[int, int]:
        serial, nets, n_items = self._hold_last
        return (nets, n_items) if serial == self.hold_serial else (0, 0)

    def _nets_aboard(self, world: dict, me: int) -> int:
        """Special Fishing Nets in the pack and the Hold; while the Hold's contents are not known, at least the
        pack's plus what the Hold last held."""
        total = fs.count_special_nets(world, me, self.hold_serial)
        if self.hold_serial is None or self._hold_loaded(world):
            return total
        return max(total, fs.count_special_nets(world, me) + self._hold_last_known()[0])

    def _hold_count(self, world: dict) -> tuple[int, int]:
        """(items, cap) of the Hold, never below what it last held while its contents are not known."""
        cnt, cap = fs.hold_item_count(world, self.hold_serial)
        return (cnt if self._hold_loaded(world) else max(cnt, self._hold_last_known()[1])), cap

    def _note_hold(self, world: dict, me: int) -> None:
        """Every at-sea tick with the Hold's contents known: remember them, and let the upkeep open it again
        should they be lost."""
        if self._hold_loaded(world):
            self._hold_tried = None
            self._hold_last = (self.hold_serial,
                               fs.count_special_nets(world, me, self.hold_serial) - fs.count_special_nets(world, me),
                               fs.hold_item_count(world, self.hold_serial)[0])

    def _open_hold(self, st: dict) -> dict:
        """The Ship's Hold opened (a deck walk to within 2 tiles of its hatch, its double-click) when it never
        was: an unopened Hold is not an empty one, its nets and loot are merely unknown. Returns the state;
        _hold_loaded tells whether it opened."""
        hold = self.hold_serial
        if hold is None or self.cfg.dry_run or self._hold_loaded(st["world"]):
            return st
        _, _, _, own_boat = self._me_and_boat(st)
        hit = (st["world"].get("items") or {}).get(f"0x{hold:08X}") or {}
        if hit.get("x") is not None and hit.get("y") is not None:
            self._step_on_deck_toward((int(hit["x"]), int(hit["y"])), own_boat=own_boat, max_steps=10)
        st = boat_dock._open_container_wait(self.io, hold, clock=self.clock, sleep=self.sleep)
        if not self._hold_loaded(st["world"]):
            log(f"the Ship's Hold 0x{hold:08X} did not open")
        return st

    def _ship_ui_upkeep(self, w: dict, me: int, spy, now: float) -> bool:
        """Every at-sea tick, at most one packet: the Spyglass reopened when its gump is gone and Continuous
        Search turned back on (the 82-tile player-ship radar), then a missing ship hotbar brought back up (tries
        SHIP_UI_RETRY_S apart, doubling). True when it used an item (the Spyglass's double-click)."""
        if spy is None:
            self._spy_pending = None
            if (now - self.last_spy_open_t) >= self._spy_retry_s:
                spies = healing.in_pack(w, me, fs.SPYGLASS_GRAPHIC)
                if spies:
                    self.last_spy_open_t = now
                    self._spy_retry_s = SPYGLASS_RETRY_S + self.human.reaction("use")
                    if not self.cfg.dry_run:
                        self.io.send(actions.dclick(spies[0][0]))
                    return True
        elif not spy.continuous and (now - self.last_spy_open_t) >= self._spy_retry_s:
            spy_g = fs.find_spyglass_gump(w)
            if spy_g and self._humanized_spyglass_click(spy, spy_g, spy.toggle_continuous_button, now):
                self.last_spy_open_t = now
                self._spy_retry_s = SPYGLASS_RETRY_S + self.human.reaction("use")
            return False
        if now < self._ui_next_t:
            return False
        for cmd, gump_id in (("[ShipHotbars", fc.GUMP_SHIP_STATUS), ("[AbilitiesHotbar", fc.GUMP_SHIP_ABILITIES)):
            if not self._gump_open(w, gump_id):
                self._ui_tries += 1
                self._ui_next_t = (now + min(300.0, SHIP_UI_RETRY_S * 2 ** (self._ui_tries - 1))
                                   + self.human.reaction("use"))
                if not self.cfg.dry_run:
                    boat_ctl.send_cmd(self.io, cmd)
                return False
        self._ui_tries = 0
        self._ui_next_t = now + 2.0
        return False

    # ------------------------------------------------------------ Castaway rescue & opportunistic crate
    def _resolve_castaway_town(self, ca: fs.CastawayInfo, world: dict) -> str | None:
        """Read a Castaway's destination town via cached value, existing label, or 0x09 single-click (#12655)."""
        if ca.town:
            self.castaway_towns[ca.serial] = ca.town
            return ca.town
        if ca.serial in self.castaway_towns:
            return self.castaway_towns[ca.serial]
        if self.cfg.dry_run:
            return None
        ck = f"0x{ca.serial:08X}"
        # A click on a mobile as the stock client sends it (agent_link.look_at): 0x09 with its 0x34 status
        # request, and the 0x98 name request while the client has no name for it
        self.io.send(actions.single_click(ca.serial))
        self.io.send(actions.status_request(ca.serial))
        if not ((world.get("mobiles") or {}).get(ck) or {}).get("name"):
            self.io.send(actions.name_request(ca.serial))
        deadline = self.clock() + 1.2
        while self.clock() < deadline:
            self.sleep(0.15)
            st2, evs2 = self.io.poll()
            w2 = st2["world"]
            lbl = (w2.get("labels") or {}).get(ck)
            town = fs.parse_castaway_town(lbl)
            if town is None:
                for ev in evs2:
                    if ev.get("ev") == "speech_heard" and ev.get("serial") is not None:
                        if combat._serial(ev["serial"]) == ca.serial:
                            town = fs.parse_castaway_town(ev.get("text"))
                            if town:
                                break
            if town:
                self.castaway_towns[ca.serial] = town
                return town
        # still unknown: a bounded number of clicks, then this castaway is left alone
        clicks = self._town_clicks[ca.serial] = self._town_clicks.get(ca.serial, 0) + 1
        if clicks >= TOWN_CLICK_TRIES:
            log(f"castaway 0x{ca.serial:08X} names no town after {clicks} clicks: skipping it")
            self.skipped_castaways.add(ca.serial)
        return None

    def _dock_ship(self, st: dict, dm_xy: tuple[int, int] | None, own_boat: dict | None, now: float) -> None:
        """Dock Ship at the Dockmaster, DOCK_SHIP_TRIES times at most. A DockError that is not about range (a
        reply or a menu lost in a world save) must not end the run with the ship afloat: the state is read again
        first, for the server may have docked the ship all the same (its line heard by the sink, or our ship gone
        from the world), and only otherwise is the click made again."""
        self._docked_heard = False
        for attempt in range(1, DOCK_SHIP_TRIES + 1):
            try:
                self._dock_action_with_close_in(
                    lambda: boat_dock.dock_ship(self.io, clock=self.clock, sleep=self.sleep),
                    st, dm_xy, own_boat, now,
                )
                return
            except boat_dock.DockTooFarError:
                raise
            except boat_dock.DockError as e:
                st, _ = self.io.poll()
                if self._docked_heard or self._me_and_boat(st)[3] is None:
                    log(f"Dock Ship: {e}; the ship is docked all the same")
                    return
                if attempt == DOCK_SHIP_TRIES:
                    raise
                log(f"Dock Ship failed ({e}); trying again ({attempt + 1} of {DOCK_SHIP_TRIES})")
                self.sleep(2.0 + self.human.reaction("between"))

    def _start_castaway_delivery(
        self,
        ca: fs.CastawayInfo,
        town: str,
        pos: tuple[int, int],
        hazards: list[ocean_nav.Hazard],
    ) -> bool:
        """Route to the closest safe (non-Corpse-Creek) Dockmaster for `town` (the crate leaves there), and after a
        stop that did not bring the castaway home to the town's landings (fs.CASTAWAY_LANDINGS), one after the
        other; after the last one the delivery is off."""
        if fs.is_lawless_town(town):
            self.skipped_castaways.add(ca.serial)
            log(f"skipping castaway 0x{ca.serial:08X} bound for lawless {town}")
            return False
        stop = self._castaway_stop(ca, town, pos, hazards)
        if stop is None:
            return False
        town_dm, ap = stop
        where = town_dm["name"] if town_dm is not None else f"guard zone at {ap[0]},{ap[1]}"
        self._castaway_arrived = False
        self.castaway_escort_town = town
        self.castaway_dock = town_dm
        self.castaway_dest = ap
        self.castaway_serial = ca.serial
        self.target_spot = None
        self.fisher.reset()
        self.phase = "castaway"
        log(f"escorting castaway 0x{ca.serial:08X} -> {town} ({where})")
        return True

    def _castaway_stop(self, ca: fs.CastawayInfo, town: str, pos: tuple[int, int], hazards) -> tuple[dict | None, tuple[int, int]] | None:
        """The stop to make for it next, routed to: (the Dockmaster when it is a dock, where to sail to)."""
        stops = self._castaway_stops.get(ca.serial, 0)
        if stops == 0:
            return self._castaway_dock_stop(town, pos, hazards)
        landings = fs.CASTAWAY_LANDINGS.get(town, ())
        while stops <= len(landings) and not self._route_to(pos, landings[stops - 1], hazards):
            stops += 1
        self._castaway_stops[ca.serial] = stops
        if stops > len(landings):
            self._castaway_off(ca, town)
            return None
        return None, landings[stops - 1]

    def _castaway_dock_stop(self, town: str, pos: tuple[int, int], hazards) -> tuple[dict, tuple[int, int]] | None:
        pick = boat_dock.pick_town_dock(
            town, pos, self.om, mem_con=self.mem.con if self.mem else None, exclude_lawless=True,
            reachable=lambda ap_c: self._route_to(pos, ap_c, hazards),
        )
        if pick is None or ((self.route_goal != pick[1] or not self.route) and not self._route_to(pos, pick[1], hazards)):
            return None
        return pick

    def _castaway_off(self, ca: fs.CastawayInfo, town: str) -> None:
        log(f"castaway 0x{ca.serial:08X} did not go home at {town}: delivery off")
        self.skipped_castaways.add(ca.serial)

    def _castaway_home(self, pos: tuple[int, int], own_ser: int | None) -> bool:
        """True when the castaway being delivered has gone home: 'arrived home!' was heard (the sink has counted it)
        or it has left the ship, counted here."""
        st, _ = self.io.poll()
        if self.castaway_serial is None or self.castaway_escort_town is None:
            return True
        if self.castaway_serial in {c.serial for c in self._castaways(st["world"], pos, own_ser) if c.aboard}:
            return False
        self.stats.castaways_rescued += 1
        self._job_event("castaway_rescued", town=self.castaway_escort_town)
        self.castaway_escort_town = self.castaway_serial = None
        return True

    def _dock_without_dockmaster(self, dm: dict, pos: tuple[int, int], now: float) -> str:
        """We lie at the listed dock and no Dockmaster is in view: the list is wrong about it. The dock is left out
        for the rest of the run and another is picked from `sail`; nothing is tried at the empty place. Live
        20261231 22:33: `pub_sunken_city` (447, 572) is open water with no Dockmaster; two crates and three Dock
        Ships were tried there and the run aborted with the ship afloat and eight Special Fishing Nets aboard."""
        log(f"no Dockmaster in view at {dm.get('name')} ({dm.get('x')},{dm.get('y')}) from {pos}: "
            f"leaving this dock out and picking another")
        self._dead_docks.add(dm.get("id"))
        self._job_event("dock_without_dockmaster", pos, dock=dm.get("name"), dock_id=dm.get("id"))
        self.target_dock = None
        self.route, self.route_idx, self.route_goal = [], 0, None
        self._crate_fails = 0
        self._stop_ship(now)
        self.phase = "sail"
        return self.phase

    def _castaways(self, world: dict, pos, own_ser: int | None) -> list[fs.CastawayInfo]:
        """fs.find_castaways, with the Castaways we took aboard counted as aboard. The ship's passenger list is
        the last 0xF6's, and a ship stopped at a spot sends none: live 20261231 22:28:40 a Castaway who had
        answered 'I thank thee! Let us return to Anchor's Rest!' was asked three more times and then skipped."""
        found = fs.find_castaways(world, pos, own_ship_serial=own_ser)
        self._boarded_castaways.intersection_update({c.serial for c in found})
        if not self._boarded_castaways:
            return found
        out = [replace(c, aboard=True) if c.serial in self._boarded_castaways else c for c in found]
        out.sort(key=lambda c: 0 if c.aboard else 1)
        return out

    def _try_board_castaway(
        self,
        ca: fs.CastawayInfo,
        st: dict,
        pos: tuple[int, int],
        own_ser: int | None,
        own_boat: dict | None,
        hazards: list[ocean_nav.Hazard],
        now: float,
    ) -> tuple[bool, str | None, dict]:
        """Verify destination town (skipping Corpse Creek), step/nudge within 8 tiles (#12655),
        say 'I will take thee', and confirm the Castaway boarded our ship."""
        w = st["world"]
        aboard_cnt = sum(1 for c in self._castaways(w, pos, own_ser) if c.aboard)
        if aboard_cnt >= 2:
            return False, None, st
        town = self._resolve_castaway_town(ca, w)
        if town and fs.is_lawless_town(town):
            self.skipped_castaways.add(ca.serial)
            log(f"skipping Corpse Creek castaway 0x{ca.serial:08X}")
            return False, town, st
        if town is None:
            # Unknown destination -> don't blindly board (could be Corpse Creek!)
            self.skipped_castaways.add(ca.serial)
            return False, None, st

        # Check 8-tile pickup reach from Logan; deck-walk first, then nudge hull once if still > 8t
        mpos = (st.get("movement") or {}).get("pos")
        s_xy = (int(mpos[0]), int(mpos[1])) if (mpos and len(mpos) >= 2) else pos
        d_self = max(abs(ca.x - s_xy[0]), abs(ca.y - s_xy[1]))
        if d_self > 8:
            p_deck = self._step_on_deck_toward((ca.x, ca.y), own_boat=own_boat, max_steps=6, allow_sidestep=True, stop_dist=6)
            if p_deck is not None:
                s_xy = p_deck
                d_self = max(abs(ca.x - s_xy[0]), abs(ca.y - s_xy[1]))
        if d_self > 8 and not self.cfg.dry_run:
            facing = int((own_boat or {}).get("facing") or 0)
            des_dir = ocean_nav.ocean_dir(s_xy, (ca.x, ca.y))
            nudge = boat_ctl.relative_command(facing, des_dir, leg_tiles=0.0, can_turn=False)
            boat_ctl.send_cmd(self.io, nudge)
            self.sleep(0.8)
            boat_ctl.send_cmd(self.io, "[Stop")
            self.sleep(0.3)
            st, _ = self.io.poll()

        if self.cfg.dry_run:
            return True, town, st

        self.io.send(actions.say_ascii("I will take thee"))
        ck = f"0x{ca.serial:08X}"
        own_key = f"0x{own_ser:08X}" if own_ser is not None else None
        deadline = self.clock() + 1.8
        while self.clock() < deadline:
            self.sleep(0.2)
            st, evs = self.io.poll()
            for ev in evs:
                if ev.get("ev") != "speech_heard":
                    continue
                said = (ev.get("text") or "").lower()
                if "danger still lurks" in said:
                    # Spot hasn't triggered a qualifying creature spawn yet; wait for the next spawn.
                    self._spawned_spot_xy = None
                    return False, town, st
                if "i thank thee" in said and combat._serial(ev.get("serial") or 0) == ca.serial:
                    self._boarded_castaways.add(ca.serial)      # its own word for it: it is aboard
                    return True, town, st
            w2 = st["world"]
            pass_set = set(((w2.get("boats") or {}).get(own_key) or {}).get("passengers") or ()) if own_key else set()
            if ck in pass_set:
                self._boarded_castaways.add(ca.serial)
                return True, town, st
            cm = (w2.get("mobiles") or {}).get(ck)
            if cm and cm.get("x") is not None and cm.get("y") is not None:
                cx_now, cy_now = int(cm["x"]), int(cm["y"])
                # Castaways on Fishing Spot rafts already stand at z=4, so require actual movement
                # onto our deck (changed coords + within 3t of ship center), not merely z >= -3.
                if (cx_now, cy_now) != (ca.x, ca.y) and max(abs(cx_now - pos[0]), abs(cy_now - pos[1])) <= 3:
                    self._boarded_castaways.add(ca.serial)
                    return True, town, st
        return False, town, st

    def _dock_action_with_close_in(self, action_fn, st: dict, dm_xy: tuple[int, int] | None, own_boat: dict | None, now: float):
        """Run a Dockmaster action (Shipping Crate / Dock Ship), walking Logan to the deck rail facing
        the Dockmaster first and nudging the hull closer if the server replies 'too far away'."""
        dm_now = boat_dock.find_dockmaster_mobile(st["world"])
        if dm_now is not None and dm_now[1].get("x") is not None and dm_now[1].get("y") is not None:
            dm_xy = (int(dm_now[1]["x"]), int(dm_now[1]["y"]))
        if dm_xy is not None:
            self._step_on_deck_toward(dm_xy, own_boat=own_boat, max_steps=10, allow_sidestep=True, stop_dist=4)
        last_err = None
        for attempt in range(3):
            try:
                return action_fn()
            except boat_dock.DockTooFarError as e:
                last_err = e
                if dm_xy is None or attempt >= 2:
                    raise
                st_c, _ = self.io.poll()
                _, pos_c, _, boat_c = self._me_and_boat(st_c)
                if pos_c is None:
                    raise
                facing = int((boat_c or own_boat or {}).get("facing") or 0)
                des_dir = ocean_nav.ocean_dir(pos_c, dm_xy)
                nudge = boat_ctl.relative_command(facing, des_dir, leg_tiles=0.0, can_turn=False)
                log(f"dockmaster too far ({pos_c} -> {dm_xy}); nudging {nudge}")
                boat_ctl.send_cmd(self.io, nudge)
                self.sleep(0.85)
                boat_ctl.send_cmd(self.io, "[Stop")
                self.sleep(0.35)
                st_c, _ = self.io.poll()
                _, _, _, boat_c = self._me_and_boat(st_c)
                self._step_on_deck_toward(dm_xy, own_boat=boat_c, max_steps=10, allow_sidestep=True, stop_dist=4)
        raise last_err

    def _crate_left(self, me: int) -> None:
        """A Shipping Crate has emptied the Hold: what a full Hold refused may go in now (the refusal counts are
        dropped), and the nets still with us are the count the next ones are new against."""
        self._lift_fails.clear()
        st, _ = self.io.poll()
        self._hold_last = (self.hold_serial, 0, 0)
        self._nets_hold_known = None                # the next count is a new baseline

    def _piggyback_shipping_crate(self, st: dict, me: int, pos: tuple[int, int], dm: dict,
                                  now: float) -> bool | None:
        """Whenever already stopped beside a friendly (non-lawless) Dockmaster, dump backpack loot
        to Hold and fire a Shipping Crate (250 gp, zero launch cooldown) if Hold has loot. True: a crate left;
        False: none did; None: the dump is not finished (a few items a tick), call again next tick: the crate
        goes out with everything in it, not part-filled."""
        if dm.get("id") in boat_dock.LAWLESS_DOCK_IDS:
            return False
        w = st["world"]
        if self._organize_loot(w, me):
            return None
        if not self.cfg.dry_run:
            st, _ = self.io.poll()
            st = self._open_hold(st)            # an unopened Hold is not an empty one
            w = st["world"]
        hold_cnt = fs.hold_item_count(w, self.hold_serial)[0] if self.hold_serial is not None else 0
        nets = fs.count_special_nets(w, me, self.hold_serial)
        if hold_cnt <= 0 and nets <= 0:
            return False
        if dm.get("id"):
            self.last_opportunistic_crate_t[dm["id"]] = now
        if self.cfg.dry_run:
            log(f"[dry-run] would send a Shipping Crate at {dm.get('name')} ({hold_cnt} hold items, {nets} nets)")
            return False
        _, _, _, boat_now = self._me_and_boat(st)
        dm_xy = (int(dm["x"]), int(dm["y"])) if (dm.get("x") is not None and dm.get("y") is not None) else None
        try:
            res = self._dock_action_with_close_in(
                lambda: boat_dock.send_shipping_crate(self.io, clock=self.clock, sleep=self.sleep),
                st, dm_xy, boat_now, now,
            )
        except Exception as e:
            log(f"piggyback shipping crate skipped at {dm.get('name')}: {e}")
            return False
        if not self._crate_sent(res):
            log(f"piggyback shipping crate at {dm.get('name')}: nothing sent ({self._crate_refusal(res)})")
            return False
        self.stats.crates_sent += 1
        self._job_event("shipping_crate", pos, dock=dm.get("name"), crates=self.stats.crates_sent,
                        special_nets=self.stats.special_nets_looted, opportunistic=True)
        self._crate_left(me)
        log(f"piggyback Shipping Crate sent at {dm.get('name')} ({hold_cnt} hold items, {nets} nets)")
        return True

    @staticmethod
    def _crate_sent(res) -> bool:
        """boat_dock.send_shipping_crate's result is a crate that left: `ok` and not `empty`."""
        return bool(res) and bool(res.get("ok")) and not res.get("empty")

    @staticmethod
    def _crate_refusal(res) -> str:
        res = res or {}
        return ("the Hold is empty" if res.get("empty") else "no gold for it" if res.get("no_gold")
                else res.get("message") or "no confirmation")

    def _try_enroute_fishing_spot(
        self,
        world: dict,
        pos: tuple[int, int],
        dest_xy: tuple[float, float],
        spy: fs.SpyglassParsed | None,
        hazards: list[ocean_nav.Hazard],
        now: float,
    ) -> bool:
        """Dandori en-route fishing: while sailing toward a non-urgent dock or castaway town,
        lock and fish safe Fishing Spots that lie roughly along our path instead of sailing past them."""
        d_now = ocean_nav.ocean_dist(pos, dest_xy)
        if d_now <= ENROUTE_MIN_DEST_DIST:
            return False

        # 1. If a tracking arrow already points to a safe, unvisited Fishing Spot along our way, lock it!
        arrow = (world.get("tracking") or {}).get("arrow")
        if arrow and "fishing spot" in (arrow.get("text") or "").lower():
            ax, ay = int(arrow["x"]), int(arrow["y"])
            if (
                not any(ocean_nav.ocean_dist((ax, ay), prev) <= 24.0 for prev in self.recent_spots)
                and not self._near_player_hazard((ax, ay), hazards)
            ):
                d_to = ocean_nav.ocean_dist(pos, (ax, ay))
                d_rem = ocean_nav.ocean_dist((ax, ay), dest_xy)
                extra = d_to + d_rem - d_now
                if extra <= ENROUTE_MAX_DETOUR and d_rem <= d_now + ENROUTE_MAX_BACKTRACK:
                    ap = self._spot_standoff_goal(pos, (ax, ay), hazards)
                    if self._plan_route(pos, ap, hazards):
                        self.target_spot = (ax, ay)
                        self.enroute_spot_active = True
                        self.phase = "to_spot"
                        log(f"en-route Fishing Spot {(ax, ay)} ({d_to:.0f}t, +{extra:.0f}t detour)")
                        return True
                    self._unreachable_spot((ax, ay))

        # 2. Otherwise click Track on the best on-route Spyglass Fishing Spot (keeps sailing while delay ticks!)
        if spy is not None and spy.continuous and (now - self.last_track_click_t) >= 2.5:
            sc = world.get("spyglass_scan")
            origin = (sc["x"], sc["y"]) if (sc and sc.get("x") is not None) else pos
            spot_row = self._pick_spot(
                spy, origin,
                recent_spots=self.recent_spots,
                ship_hazards=hazards,
                toward=dest_xy,
                max_detour=ENROUTE_MAX_DETOUR,
                max_backtrack=ENROUTE_MAX_BACKTRACK,
            )
            if spot_row is not None:
                spy_g = fs.find_spyglass_gump(world)
                if spy_g and self._humanized_spyglass_click(spy, spy_g, spot_row.track_button, now):
                    self.last_track_click_t = now
            else:
                self._spy_pending = None
        return False

    # ------------------------------------------------------------ bank trigger & loot helpers
    def _needs_bank(self, world: dict, me: int, now: float) -> tuple[bool, bool, str]:
        """Return `(should_head_to_dock, must_dock_after_crate, reason)`."""
        must = self._must_dock(world, me, now)
        if must is not None:
            return True, True, must
        nets = self._nets_aboard(world, me)
        if nets >= self.cfg.max_nets:
            return True, False, f"{nets} special nets (>= {self.cfg.max_nets})"
        if self.hold_serial is not None:
            cnt, cap = self._hold_count(world)
            if cnt >= self.cfg.hold_cap:
                return True, False, f"hold {cnt}/{cap} (>= {self.cfg.hold_cap})"
        # a heavy pack is a dock's business only once an unload at sea (step_once: cut, Hold dump) left it heavy
        heavy = self._pack_heavy(world)
        if (heavy is not None and self._heavy_unloaded_t is not None
                and (now - self._heavy_unloaded_t) >= HEAVY_SETTLE_S):
            return True, False, heavy
        return False, False, ""

    def _pick_bank_dock(self, pos: tuple[int, int], avoid_pts: list[tuple[float, float]], can_sail_to):
        docks = [d for d in dockmasters_mod.load_dockmasters(self.mem.con if self.mem else None)
                 if d.get("id") not in self._dead_docks]
        return boat_dock.pick_nearest_dock(
            pos, self.om, dock_list=docks, avoid_points=avoid_pts, reachable=can_sail_to,
        )

    def _run_sustain_and_repair(self, world: dict, me: int, evs: list[dict], now: float,
                                captcha: str | None = None) -> bool:
        """Run one sustain or ship-repair action if due. Returns True if an action was sent.
        `captcha` ("human" / "auto"): a harvest captcha is open. Only survival goes out then: the cure and heal
        potions, [Holylight and the refresh potion (no cursor, no gump), the bandage only in auto mode (its
        target cursor comes up in the client the user is solving the captcha in), and the hull's repair."""
        self.observe_events(evs)
        sus = self.sustain
        before = (sus.last_action_t, dict(sus.last_drink), sus.holy_light_ready_t, sus.bandaging_until,
                  sus.bandage_sent_t)
        act = sus.step(world, me, now)
        if act is not None and captcha is not None and act.kind not in (
                ("cure", "heal_pot", "holy_light", "refresh") + (("bandage",) if captcha == "auto" else ())):
            # not sent: what step() noted for it is taken back, so it is due again once the captcha is solved
            (sus.last_action_t, sus.last_drink, sus.holy_light_ready_t, sus.bandaging_until,
             sus.bandage_sent_t) = before
            act = None
        if act is not None:
            if self.cfg.dry_run:
                if act.needs_self_target:
                    self.sustain.cancel_bandage()       # nothing was clicked: nothing is pending
                return True
            prev_cursor = self._cursor_up(world)        # a cursor already up isn't the bandage's
            for p in act.packets:
                self.io.send(p)
            if act.needs_self_target:
                # The bandage's own cursor, answered with ourselves where we stand now (the ship moves us)
                cur, st2 = self._await_new_cursor(prev_cursor, fc.BANDAGE_RETRY_S)
                if cur is not None and cur.get("cursor_type") != 1:      # 1: a harmful cursor is no bandage's
                    s2 = st2["world"].get("self") or {}
                    mpos = (st2.get("movement") or {}).get("pos") or ()
                    at = (tuple(int(v) for v in mpos[:3]) if len(mpos) >= 3
                          else (s2.get("x") or 0, s2.get("y") or 0, s2.get("z") or 0))
                    self.io.send(combat.target_self(cur, me, at, s2.get("body") or 400))
                    self.sustain.confirm_bandage(self.clock())
                else:
                    self.sustain.cancel_bandage()       # the click came to nothing: the next step may click again
            return True

        if (now - self.last_repair_t) >= 2.0:
            hull_at, sails_at, guns_at = self._repair_at(world, captcha, now)
            rep = fc.plan_ship_repair(
                world, me,
                hull_at=hull_at,
                sails_at=sails_at,
                guns_at=guns_at,
                clock=self.repair_clock,
                now=now,
            )
            if rep is not None:
                what, pkt = rep                         # `close_repair_kit` is sent like the rest, and is no repair
                self.last_repair_t = now
                if not self.cfg.dry_run:
                    self.io.send(pkt)
                    if what.startswith("repair_"):
                        self.stats.repairs += 1
                        log(f"ship repair: {what[7:]}")
                return True
        return False

    def _repair_at(self, world: dict, captcha: str | None, now: float) -> tuple[float, float, float]:
        """Below how many percent Hull, Sails and Guns are repaired, the first of them that is (-1: not now)."""
        cfg = self.cfg
        return cfg.hull_repair_at, *((cfg.sails_repair_at, cfg.guns_repair_at) if captcha is None else (-1.0, -1.0))

    def _attack(self, w: dict, tser: int, now: float) -> None:
        """The attack on `tser` (war mode on, then 0x05), said again every 2.5 s and at once for a new target."""
        if not self.cfg.dry_run and (tser != self.last_attack_serial or (now - self.last_attack_t) >= 2.5):
            for pkt in fc.attack_sequence(w, tser):
                self.io.send(pkt)
            self.last_attack_serial = tser
            self.last_attack_t = now

    def _pick_fight_target(self, w: dict, me: int, own_ser: int | None, now: float, *,
                           s_xy: tuple[int, int] | None = None, hurt: bool = False, aboard_only: bool = False):
        """fc.pick_sea_target, without the monsters given up on a while ago (FIGHT_IGNORE_S). The ignore is
        lifted as soon as one has come aboard our ship, COMES within the weapon's reach of the character
        (`s_xy`: it was outside when ignored, or has been outside since), or is in combat range when we lose
        hits (`hurt`): it is never left to bite unanswered. One ignored while already in reach (behind the mast,
        not aggressive) stays ignored for its time: lifting it at once would be the endless fight again.
        `aboard_only`: among what rides our own ship only (a boarder, whatever swims beside us)."""
        own_key = f"0x{own_ser:08X}" if own_ser is not None else None
        aboard = set(((w.get("boats") or {}).get(own_key) or {}).get("passengers") or ())
        if self._fight_ignore:
            self._fight_ignore = {ser: t for ser, t in self._fight_ignore.items() if t > now}
            self._ignored_in_reach &= self._fight_ignore.keys()
        if self._fight_ignore and s_xy is not None:
            mobs = w.get("mobiles") or {}
            for ser in list(self._fight_ignore):
                m = mobs.get(f"0x{ser:08X}") or {}
                if m.get("x") is None or m.get("y") is None:
                    continue
                d = max(abs(int(m["x"]) - s_xy[0]), abs(int(m["y"]) - s_xy[1]))
                if d > fc.WEAPON_REACH:
                    self._ignored_in_reach.discard(ser)
                if ((d <= fc.WEAPON_REACH and ser not in self._ignored_in_reach)
                        or (hurt and d <= fc.COMBAT_RANGE)):
                    del self._fight_ignore[ser]
                    self._ignored_in_reach.discard(ser)
        if self._fight_ignore or aboard_only:
            skip = {f"0x{ser:08X}" for ser in self._fight_ignore} - aboard
            w = {**w, "mobiles": {k: m for k, m in (w.get("mobiles") or {}).items()
                                  if k not in skip and (not aboard_only or k in aboard)}}
        return fc.pick_sea_target(w, me, own_ship_serial=own_ser)

    def _find_distant_corpse(self, world: dict, pos: tuple[int, int]) -> tuple[int, tuple[int, int]] | None:
        """Return `(corpse_serial, (x, y))` for the closest unlooted sea-monster corpse within 20 tiles."""
        items = world.get("items") or {}
        for cser in fs.find_sea_corpses(world, pos, max_range=20):
            if cser in self.looted_corpses:
                continue
            it = items.get(f"0x{cser:08X}")
            if it and it.get("x") is not None and it.get("y") is not None:
                return cser, (int(it["x"]), int(it["y"]))
        return None

    # Exact walkable deck tile offsets in canonical North-facing (facing=0) coordinates for
    # Prom Night (Medium Dragonship), verified live 2026-12-31 from 0xF6 passenger telemetry:
    # bow (0,-4)..(0,-2), 3-wide waist (-1..+1, -1..+2) EXCEPT main mast (0,0), aft (0,+3)..(0,+4).
    _CANONICAL_DECK_N: tuple[tuple[int, int], ...] = (
        (0, -4), (0, -3), (0, -2),
        (-1, -1), (0, -1), (1, -1),
        (-1, 0),           (1, 0),
        (-1, 1),  (0, 1),  (1, 1),
        (-1, 2),  (0, 2),  (1, 2),
        (0, 3),   (0, 4),
    )

    @classmethod
    def _deck_offsets(cls, facing: int) -> tuple[tuple[int, int], ...]:
        """Exact walkable deck tile offsets relative to ship center for Prom Night (Medium Dragonship),
        rotated for ship `facing` (0=N, 2=E, 4=S, 6=W), excluding the impassable main mast at (0,0)."""
        f = int(facing) & 6
        if f == 0:
            return cls._CANONICAL_DECK_N
        if f == 2:  # E: bow +x, starboard +y
            return tuple((-y, x) for x, y in cls._CANONICAL_DECK_N)
        if f == 4:  # S: bow +y, starboard -x
            return tuple((-x, -y) for x, y in cls._CANONICAL_DECK_N)
        return tuple((y, -x) for x, y in cls._CANONICAL_DECK_N)  # W: bow -x, starboard -y

    @staticmethod
    def _deck_bfs_path(
        start: tuple[int, int],
        target_xy: tuple[int, int],
        deck_set: set[tuple[int, int]],
        *,
        blocked: set[tuple[int, int]] | None = None,
        stop_dist: int = 2,
    ) -> list[tuple[int, int]]:
        """Shortest legal UO walk path on `deck_set` from `start` to the closest reachable deck tile
        to `target_xy` (stopping as soon as Chebyshev distance <= `stop_dist`).
        Enforces UO's diagonal corner-cut rule: stepping diagonally (dx, dy) requires BOTH orthogonal
        neighbors (x+dx, y) and (x, y+dy) to be walkable deck tiles (never cutting across water/mast)."""
        from collections import deque
        walkable = set(deck_set) - (blocked or set())
        walkable.add(start)
        tx, ty = target_xy
        dirs = ((0, -1), (1, 0), (0, 1), (-1, 0), (1, -1), (1, 1), (-1, 1), (-1, -1))

        def can_step(a: tuple[int, int], b: tuple[int, int]) -> bool:
            if b not in walkable:
                return False
            dx, dy = b[0] - a[0], b[1] - a[1]
            if dx != 0 and dy != 0:
                if (a[0] + dx, a[1]) not in deck_set or (a[0], a[1] + dy) not in deck_set:
                    return False
            return True

        parent: dict[tuple[int, int], tuple[int, int] | None] = {start: None}
        q = deque([start])
        while q:
            cur = q.popleft()
            for dx, dy in dirs:
                nxt = (cur[0] + dx, cur[1] + dy)
                if nxt in parent or not can_step(cur, nxt):
                    continue
                parent[nxt] = cur
                q.append(nxt)

        # Pick the best reachable tile: prefer any tile within stop_dist (fewest steps), else closest to target_xy
        def path_len(node: tuple[int, int]) -> int:
            n = 0
            c = node
            while parent[c] is not None:
                c = parent[c]  # type: ignore[assignment]
                n += 1
            return n

        in_reach = [p for p in parent if max(abs(p[0] - tx), abs(p[1] - ty)) <= stop_dist]
        if in_reach:
            goal = min(in_reach, key=lambda p: (path_len(p), max(abs(p[0] - tx), abs(p[1] - ty)), abs(p[0] - tx) + abs(p[1] - ty)))
        else:
            goal = min(parent, key=lambda p: (max(abs(p[0] - tx), abs(p[1] - ty)), abs(p[0] - tx) + abs(p[1] - ty), path_len(p)))
        path: list[tuple[int, int]] = []
        c: tuple[int, int] | None = goal
        while c is not None and c != start:
            path.append(c)
            c = parent[c]
        path.reverse()
        return path

    @staticmethod
    def _deck_bounds(own_boat: dict | None) -> tuple[int, int, int, int] | None:
        """Walkable deck bounding box `(x_min, x_max, y_min, y_max)` for Prom Night (Medium Dragonship)."""
        if not own_boat or own_boat.get("x") is None or own_boat.get("y") is None:
            return None
        bx, by = int(own_boat["x"]), int(own_boat["y"])
        f = int(own_boat.get("facing") or 0) & 6
        if f in (0, 4):  # N / S
            return (bx - 1, bx + 1, by - 4, by + 4)
        return (bx - 4, bx + 4, by - 1, by + 1)  # E / W

    @classmethod
    def _deck_can_reach(cls, boat_xy: tuple[int, int], facing: int, target_xy: tuple[int, int], reach: int = 2) -> bool:
        bx, by = boat_xy
        tx, ty = target_xy
        return any(max(abs(bx + dx - tx), abs(by + dy - ty)) <= reach for dx, dy in cls._deck_offsets(facing))

    def _plan_corpse_boat_center(
        self,
        boat_xy: tuple[int, int],
        facing: int,
        cpos: tuple[int, int],
        world: dict,
        hazards: list[ocean_nav.Hazard],
        *,
        reach_offsets: tuple[tuple[int, int], ...] | None = None,
        exclude_current: bool = False,
    ) -> tuple[tuple[int, int], bool] | None:
        """Pick the best collision-free ship-center `(tx, ty)` that puts a walkable deck tile (or
        explicit `reach_offsets`, e.g. Logan's current standing offset when deck-walk is blocked) within
        2 tiles of water corpse `cpos`. Prefers a straight, unobstructed shift along the ship's current
        facing (e.g. sliding 3 tiles `[Forward` past a Fishing Spot) over turning or wide detours.
        Returns `(target_boat_xy, is_direct_line_clear)` or `None`."""
        bx, by = int(boat_xy[0]), int(boat_xy[1])
        cx, cy = int(cpos[0]), int(cpos[1])
        f = int(facing) & 6
        hx, hy = (2, 5) if f in (0, 4) else (5, 2)
        offs = reach_offsets if reach_offsets is not None else self._deck_offsets(f)

        spot_tiles: set[tuple[int, int]] = set()
        for it in (world.get("items") or {}).values():
            if it.get("container") is not None or it.get("data_type") == 2:
                continue
            if it.get("graphic") in fs.FISHING_SPOT_GRAPHICS:
                x, y, z = it.get("x"), it.get("y"), it.get("z")
                if x is not None and y is not None and (z is None or z <= 3):
                    spot_tiles.add((int(x), int(y)))
        non_spot_hard = [hz for hz in hazards if hz.hard and hz.kind != "fishing_spot"]

        def hull_clear(tx: int, ty: int) -> bool:
            if self.om.clearance_tiles(tx, ty) < 1:
                return False
            for dx in (-hx, 0, hx):
                for dy in (-hy, -hy // 2, 0, hy // 2, hy):
                    if self.om.clearance_tiles(tx + dx, ty + dy) < 1:
                        return False
            for px, py in spot_tiles:
                if abs(px - tx) <= hx and abs(py - ty) <= hy:
                    return False
            for hz in non_spot_hard:
                if ocean_nav.ocean_dist((tx, ty), (hz.x, hz.y)) < hz.radius:
                    return False
            return True

        def line_clear(x0: int, y0: int, x1: int, y1: int) -> bool:
            steps = max(abs(x1 - x0), abs(y1 - y0), 1)
            for i in range(1, steps + 1):
                ix = round(x0 + (x1 - x0) * i / steps)
                iy = round(y0 + (y1 - y0) * i / steps)
                if not hull_clear(ix, iy):
                    return False
            return True

        best = None
        for tx in range(cx - 7, cx + 8):
            for ty in range(cy - 7, cy + 8):
                if exclude_current and (tx, ty) == (bx, by):
                    continue
                if not any(max(abs(tx + odx - cx), abs(ty + ody - cy)) <= 2 for odx, ody in offs):
                    continue
                if not hull_clear(tx, ty):
                    continue
                dist = ocean_nav.ocean_dist((bx, by), (tx, ty))
                direct = dist <= 10.0 and line_clear(bx, by, tx, ty)
                same_axis = (tx == bx) or (ty == by)
                score = dist - (20.0 if direct else 0.0) - (5.0 if (direct and same_axis) else 0.0)
                if best is None or score < best[0]:
                    best = (score, (tx, ty), direct)
        return (best[1], best[2]) if best is not None else None

    def _step_on_deck_toward(
        self,
        target_xy: tuple[int, int],
        *,
        own_boat: dict | None = None,
        max_steps: int = 12,
        allow_sidestep: bool = True,
        stop_dist: int = 2,
    ) -> tuple[int, int] | None:
        """Walk across our own ship's deck toward `target_xy` via BFS on the exact Prom Night deck
        graph (avoiding the main mast at (0,0), obeying UO diagonal corner-cut rules, routing around
        blocking crewmembers, and always reading fresh state per `Mover.step` call)."""
        if self.cfg.dry_run:
            return None
        if self._repair_at_work():
            # a ship repair fails when the character moves: he stays where he is until it has landed
            return self._char_xy(self._last_st, None) if self._last_st is not None else None
        link = getattr(self.io, "link", None)
        if link is None:
            return None
        # the deck's own graph plans these steps, so the Mover gets an empty walk memory: handed the store it
        # reads every walk move of the facet on each call (about a minute; the first live run crawled on it)
        mover = Mover(link, nav.WalkMemory(), Human(), max_blocked=8, doors=False)
        tx, ty = target_xy
        st0 = link.state()
        if own_boat is None and self.own_ship_serial is not None:
            own_boat = ((st0.get("world") or {}).get("boats") or {}).get(f"0x{self.own_ship_serial:08X}")
        deck_set: set[tuple[int, int]] | None = None
        if own_boat is not None and own_boat.get("x") is not None and own_boat.get("y") is not None:
            bx, by = int(own_boat["x"]), int(own_boat["y"])
            deck_set = {(bx + dx, by + dy) for dx, dy in self._deck_offsets(int(own_boat.get("facing") or 0))}
        dir_of = {(0, -1): 0, (1, -1): 1, (1, 0): 2, (1, 1): 3, (0, 1): 4, (-1, 1): 5, (-1, 0): 6, (-1, -1): 7}
        hard_blocked: set[tuple[int, int]] = set()

        for _ in range(max_steps):
            st = link.state()
            mpos = (st.get("movement") or {}).get("pos")
            if not mpos or len(mpos) < 2:
                return None
            px, py = int(mpos[0]), int(mpos[1])
            if max(abs(tx - px), abs(ty - py)) <= stop_dist:
                return (px, py)
            if deck_set is not None:
                # Re-anchor deck_set if boat moved slightly
                cur_boat = ((st.get("world") or {}).get("boats") or {}).get(f"0x{self.own_ship_serial:08X}") if self.own_ship_serial is not None else own_boat
                if cur_boat and cur_boat.get("x") is not None and cur_boat.get("y") is not None:
                    bx, by = int(cur_boat["x"]), int(cur_boat["y"])
                    deck_set = {(bx + dx, by + dy) for dx, dy in self._deck_offsets(int(cur_boat.get("facing") or 0))}
                me_ser = ((st.get("world") or {}).get("self") or {}).get("serial")
                crew_tiles: set[tuple[int, int]] = set()
                for mk, m in ((st.get("world") or {}).get("mobiles") or {}).items():
                    try:
                        if me_ser is not None and int(mk, 16) == int(me_ser):
                            continue
                    except Exception:
                        pass
                    mx, my = m.get("x"), m.get("y")
                    if mx is not None and my is not None and (int(mx), int(my)) in deck_set:
                        crew_tiles.add((int(mx), int(my)))
                path = self._deck_bfs_path(
                    (px, py), (tx, ty), deck_set,
                    blocked=hard_blocked | crew_tiles, stop_dist=stop_dist,
                )
                if not path and crew_tiles:
                    # Try again without crew_tiles (friendly crew can sometimes be pushed at full stam)
                    path = self._deck_bfs_path(
                        (px, py), (tx, ty), deck_set,
                        blocked=hard_blocked, stop_dist=stop_dist,
                    )
                if not path:
                    return (px, py)
                nx, ny = path[0]
                d_idx = dir_of.get((nx - px, ny - py))
                if d_idx is None:
                    return (px, py)
                # NEVER pass stale `st` across retries: `mover.step(d_idx, run=False)` fetches fresh pos/dir
                res = mover.step(d_idx, run=False, st=st)
                if res == "turned":
                    res = mover.step(d_idx, run=False)
                if res != "moved":
                    hard_blocked.add((nx, ny))
                continue

            # Fallback when own_boat is unknown: orthogonal-first greedy with fresh state every step
            dirs = ((0, -1), (1, 0), (0, 1), (-1, 0), (1, -1), (1, 1), (-1, 1), (-1, -1))
            cur_d = max(abs(tx - px), abs(ty - py))
            cman = abs(tx - px) + abs(ty - py)
            scored = []
            for dx, dy in dirs:
                nx, ny = px + dx, py + dy
                if (nx, ny) in hard_blocked:
                    continue
                nd = max(abs(tx - nx), abs(ty - ny))
                nman = abs(tx - nx) + abs(ty - ny)
                if nd < cur_d or (allow_sidestep and nd <= cur_d and nman <= cman + 1):
                    scored.append((nd, nman, dir_of[(dx, dy)], (nx, ny)))
            scored.sort()
            moved = False
            for _, _, d_idx, nxy in scored:
                res = mover.step(d_idx, run=False)
                if res == "turned":
                    res = mover.step(d_idx, run=False)
                if res == "moved":
                    moved = True
                    break
                hard_blocked.add(nxy)
            if not moved:
                return (px, py)
        st = link.state()
        mpos = (st.get("movement") or {}).get("pos")
        return (int(mpos[0]), int(mpos[1])) if (mpos and len(mpos) >= 2) else None

    def _may_act(self) -> bool:
        """One more drag-drop or fish cut now? Inside a tick they come out of the tick's budget (LIFTS_PER_TICK,
        about a second each), so stop key, gate, staff, sustain and evasion are looked at between a few of them
        and never after a 13 s dump; and none starts once `ctl stop` has asked (the stop key is read before each,
        so the tick ends with nothing on the cursor and `[Stop` is said well inside task_wrap's SELF_STOP_S)."""
        if self._in_tick:
            # by items and by time: a lift refused for coming too soon is lifted again inside one drag-drop
            # (up to ~2.5 s), so a new one starts only in the tick's first LOOT_TICK_S
            if self._tick_lifts <= 0 or (self.clock() - self._tick_t0) >= LOOT_TICK_S:
                return False
            self._tick_lifts -= 1
        hard, _ = self._stop_requested()
        return not hard

    def _corpse_tries(self, cser: int) -> int:
        """One more try at corpse `cser`, unless this tick's pass finished it, took something from it, never got
        to it (the tick's budget, a repair that kept the character from walking). A pass the server refused
        every lift of counts."""
        tries = self.corpse_attempts.get(cser, 0)
        if cser not in self.looted_corpses and cser not in self._loot_progress and not self._repair_at_work():
            tries += 1
        self.corpse_attempts[cser] = tries
        return tries

    def _loot_nearby_corpses(self, world: dict, me: int, pos: tuple[int, int]) -> int:
        """With the ship stopped, walk along our deck to within 2 tiles of nearby sea-monster corpses, open them
        (confirming 0x24 container_open), and loot Special Fishing Nets + doubloons + gold into pack, a few items
        a tick (_may_act; `_loot_cut` says the pass stopped there and goes on next tick)."""
        if not self._in_tick:
            self._loot_cut = False
        pack = combat.backpack(world.get("items") or {}, me)
        if pack is None:
            return 0
        items = world.get("items") or {}
        moved = 0
        for cser in fs.find_sea_corpses(world, pos, max_range=10):
            if cser in self.looted_corpses:
                continue
            cit = items.get(f"0x{cser:08X}") or {}
            cx, cy = cit.get("x"), cit.get("y")
            if cx is None or cy is None:
                continue
            if self.cfg.dry_run:
                self.looted_corpses.add(cser)
                continue
            if self._repair_at_work() or (self._in_tick and self._tick_lifts <= 0):
                self._loot_cut = True          # no deck walk during a repair, no lift past the tick's budget
                self._loot_progress.add(cser)  # not tried: no try counted against it
                break
            self._stop_ship(self.clock())      # never loot under way: the tick is ours for seconds
            # Walk across deck (safely clamped to our own ship's deck tiles) to reach the closest rail tile
            p_now = self._step_on_deck_toward(
                (int(cx), int(cy)),
                max_steps=10,
                allow_sidestep=True,
            )
            if p_now is not None and max(abs(int(cx) - p_now[0]), abs(int(cy) - p_now[1])) > 2:
                continue
            st = boat_dock._open_container_wait(self.io, cser, timeout_s=2.0, clock=self.clock, sleep=self.sleep)
            ck = f"0x{cser:08X}"
            if ck not in (st["world"].get("containers") or ()):
                tries = self.corpse_attempts.get(cser, 0) + 1
                self.corpse_attempts[cser] = tries
                if tries >= 3:
                    self.looted_corpses.add(cser)
                continue
            # One paced drag-drop an item (boat_dock.paced_drag_drop: no drop after a refused lift, its own
            # pacing). A refusal (the lift, or a drop the pack bounced) is the item's own, counted as it happens
            # and so before the tick's budget cuts the pass: it is tried on LIFT_FAILS_MAX passes, the least
            # refused first, then left. The corpse is done when nothing of it is left to try.
            fails_of = self._lift_fails
            loot = sorted((mv for mv in fs.plan_corpse_loot(st["world"], cser)
                           if fails_of.get(mv[0], 0) < LIFT_FAILS_MAX), key=lambda mv: fails_of.get(mv[0], 0))
            taken = refused = left = 0
            for i, (iser, amt) in enumerate(loot):
                if not self._may_act():
                    self._loot_cut = True
                    left += len(loot) - i
                    break
                if boat_dock.paced_drag_drop(self.io, iser, amt, pack, human=self.human,
                                             events=self._event_feed, clock=self.clock, sleep=self.sleep):
                    self.looted_items.add(iser)
                    fails_of.pop(iser, None)
                    taken += 1
                else:
                    fails_of[iser] = fails_of.get(iser, 0) + 1
                    refused += 1
                    left += fails_of[iser] < LIFT_FAILS_MAX
            moved += taken
            if taken:
                self._loot_took.add(cser)
            if taken or (self._loot_cut and not refused):
                self._loot_progress.add(cser)  # a pass that took something, or was cut before any refusal
            if refused:
                log(f"{refused} of {len(loot)} lift(s) refused on sea corpse 0x{cser:08X}"
                    + (f"; {left} left to try" if left else ""))
            if self._loot_cut:
                break
            if left:
                continue                       # refused items stay for a later pass
            self.looted_corpses.add(cser)
            if cser in self._loot_took:
                self.stats.corpses_looted += 1
                log(f"looted sea corpse 0x{cser:08X}")
        return moved

    def _organize_loot(self, world: dict, me: int) -> int:
        """With the ship stopped, cut exotic fish with scissors and dump loot from backpack into Ship's Hold, a
        few items a tick (_may_act). Returns how many cuts and moves are left for a later tick: 0 when there is
        nothing more this can do here."""
        if self.cfg.dry_run:
            return 0
        # 1. Cut exotic fish into fillets (Cut Exotic Fish.razor). A cut that leaves its fish whole is counted
        # against the fish: after LIFT_FAILS_MAX of them it goes to the Hold as it is, so fish the scissors
        # won't cut never keep the dump below from starting.
        scissors = fs.find_scissors(world, me) if self.cfg.cut_exotic else None
        cut_tries = self._cut_tries
        pending = 0                              # cuts still to be made (or made again) on a later tick
        if scissors is not None:
            # Only fish the client can see: in the backpack itself or a container opened this session
            items = world.get("items") or {}
            pack = combat.backpack(items, me)
            opened = set(world.get("containers") or ()) | ({f"0x{pack:08X}"} if pack is not None else set())
            fishes = [
                fser for fser in fs.find_exotic_fish(world, me)
                if (items.get(f"0x{fser:08X}") or {}).get("container") in opened
                and (items.get(f"0x{fser:08X}") or {}).get("graphic") is not None
                and cut_tries.get(fser, 0) < LIFT_FAILS_MAX
            ]
            tried: list[int] = []
            cut_short = 0
            for i, fser in enumerate(fishes):
                if not self._may_act():
                    cut_short = len(fishes) - i
                    break
                if i == 0:
                    self._stop_ship(self.clock())
                fish = items.get(f"0x{fser:08X}") or {}
                prev_cursor = self._cursor_up(world)
                self.io.send(actions.dclick(scissors))
                cur, st2 = self._await_new_cursor(prev_cursor, 1.5)
                cut_tries[fser] = cut_tries.get(fser, 0) + 1
                tried.append(fser)
                if cur is None:
                    continue
                world = st2["world"]
                fish = (world.get("items") or {}).get(f"0x{fser:08X}") or fish
                # the fish as the client knows it: its container-local x/y, its z and its graphic
                self.io.send(actions.target_object(
                    cur["cursor_id"], fser, fish.get("x") or 0, fish.get("y") or 0, fish.get("z") or 0,
                    int(fish["graphic"]), cur.get("cursor_type") or 0,
                ))
                self.sleep(fc.ACTION_GAP_S + self.human.reaction("hotkey"))
            if tried:
                st, _ = self.io.poll()
                world = st["world"]
                now_items = world.get("items") or {}
                for fser in tried:               # a fish that is gone was cut; one still there may be cut again
                    if f"0x{fser:08X}" not in now_items:
                        self.stats.exotic_cut += 1
                        cut_tries.pop(fser, None)
                    elif cut_tries[fser] < LIFT_FAILS_MAX:
                        pending += 1
                    else:
                        log(f"exotic fish 0x{fser:08X} still whole after {cut_tries[fser]} cuts: to the Hold uncut")
            if cut_short:
                return pending + cut_short

        # 2. Dump allowlisted sea loot to Ship's Hold (stepping on deck within 2 tiles of the Hold hatch first!)
        if self.hold_serial is not None:
            # names first: a single net is special or crafted, and gear `unidentified`, only by its name
            world = self._name_loot({"world": world}, me, self.clock(), force=True)["world"]
            w_items = world.get("items") or {}
            # without scissors the uncut fish go to the Hold too, not left to weigh the pack down; with them,
            # only the fish the scissors gave up on
            moves = [
                mv for mv in fs.plan_hold_dump(
                    world, me, self.hold_serial, looted_serials=self.looted_items, include_exotic_fish=True,
                )
                if self._lift_fails.get(mv[0], 0) < LIFT_FAILS_MAX
                and (scissors is None or cut_tries.get(mv[0], 0) >= LIFT_FAILS_MAX
                     or (w_items.get(f"0x{mv[0]:08X}") or {}).get("graphic") not in fs.EXOTIC_FISH_GRAPHICS)
            ]
            if moves:
                if self._in_tick and self._tick_lifts <= 0:
                    return pending + len(moves)
                self._stop_ship(self.clock())
                hit = w_items.get(f"0x{self.hold_serial:08X}")
                if hit and hit.get("x") is not None and hit.get("y") is not None:
                    p_now = self._step_on_deck_toward((int(hit["x"]), int(hit["y"])), max_steps=10)
                    if p_now is not None and max(abs(int(hit["x"]) - p_now[0]), abs(int(hit["y"]) - p_now[1])) > 2:
                        # out of reach of the Hold: don't bounce items; during a repair the walk only waits
                        return pending + len(moves) if self._repair_at_work() else 0
                again = 0
                for i, (iser, amt, dest) in enumerate(moves):
                    if not self._may_act():
                        return pending + again + len(moves) - i
                    # a refused lift leaves the item in the pack: it is planned again on the next pass
                    if boat_dock.paced_drag_drop(self.io, iser, amt, dest, human=self.human,
                                                 events=self._event_feed, clock=self.clock, sleep=self.sleep):
                        self.looted_items.discard(iser)
                        self._lift_fails.pop(iser, None)
                        self._dumped += 1
                    else:
                        fails = self._lift_fails[iser] = self._lift_fails.get(iser, 0) + 1
                        again += fails < LIFT_FAILS_MAX
                if pending + again == 0 and self._dumped:
                    log(f"Hold dump: {self._dumped} items into the Hold")
                    self._dumped = 0
                return pending + again
        return pending

    def _track_special_nets_delta(self, world: dict, me: int):
        """Special Fishing Nets gained: the rise of the count in pack plus Hold. When the Hold's contents first
        become known (or stop being known) the count jumps by what was in it all along, which is no gain: live
        20261231 22:43 a run started aboard read its Hold for the first time and counted its 11 nets as looted.
        While the Hold's contents are not known only the pack counts (every net goes through it): a net dropped on
        a stack there brings the whole stack back into the world model (15 counted for 11, 23:30)."""
        loaded = self._hold_loaded(world)
        cur = fs.count_special_nets(world, me, self.hold_serial if loaded else None)
        known = (self.hold_serial, loaded)
        if known != self._nets_hold_known:
            self._nets_hold_known = known
        elif self._prev_special_nets is not None and cur > self._prev_special_nets:
            self.stats.special_nets_looted += (cur - self._prev_special_nets)
        self._prev_special_nets = cur

    def _note_deaths(self, evs: list[dict]):
        for ev in evs:
            if ev.get("ev") == "mobile_death":
                self.stats.kills += 1
                if "sea serpent" in (ev.get("name") or "").lower():
                    self.stats.serpents_killed += 1
            elif ev.get("ev") == "speech_heard":
                raw_txt = ev.get("text") or ""
                txt = raw_txt.lower()
                if "something emerges from the water" in txt and self.target_spot is not None:
                    self._spawned_spot_xy = self.target_spot
                if "you dock the ship" in txt:
                    self._docked_heard = True
                if self._captcha is not None and raw_txt.strip() == captcha_knowledge()["ok_text"]:
                    self._captcha_ok = True
                if "arrived home!" in txt and self.castaway_escort_town:
                    self.stats.castaways_rescued += 1
                    self._job_event("castaway_rescued", town=self.castaway_escort_town)
                    self.castaway_escort_town = None
                    self.castaway_dest = None
                    self.castaway_dock = None
                    self.castaway_serial = None
                elif ev.get("serial") is not None and ("(" in raw_txt or "take me" in txt):
                    try:
                        s_id = combat._serial(ev["serial"])
                    except Exception:
                        s_id = 0
                    if s_id and s_id not in (0xFFFFFFFF,):
                        town = fs.parse_castaway_town(raw_txt)
                        if town:
                            self.castaway_towns[s_id] = town

    def _check_staff(self, world: dict, me: int, evs: list[dict], now: float) -> str | None:
        """Possible staff seen or heard this run: the reason, else None. `evs` are events not yet through
        observe_events; the queue is scanned now (_staff_scan), which also alerts on a find."""
        self.observe_events(evs)
        self._staff_scan(world, force=True)
        return self._staff_reason

    def _staff_alert(self, reason: str, pos: tuple[int, int] | None) -> None:
        """Possible staff (_staff_scan found `reason`): the alert path of the other loops. One gm_suspected
        juncture with the staff alarm (alerts.post_gm, which stamps the alarm time `ctl wait` repeats it from)
        unless one is open already, an urgent `staff_speech` juncture per line said, and the job events."""
        who, self._staff_who = self._staff_who, []
        log(f"POSSIBLE STAFF: {reason}; staff alarm")
        if self.mem is None:
            alerts.staff()
            return
        x, y = pos if pos else (None, None)
        data = {"task": "fishing", "phase": self.phase, "speakers": who, "facet": 0, "x": x, "y": y}
        if not alerts.open_gm(self.mem):
            alerts.post_gm(self.mem, "loop_fishing", reason, data)
        else:
            alerts.staff_alarm_due(self.mem)
        for one in who:
            if one.get("type") == "sighting":
                self._job_event("staff_sighting", pos, who=one, phase=self.phase)
                continue
            name = one.get("label") or one.get("name") or one.get("serial")
            self.mem.juncture("loop_fishing", "staff_speech", f"{name} said {one.get('text')!r}"[:300],
                              severity="urgent", data={**data, "speaker": one})
            self._job_event("staff_speech", pos, speaker=one, phase=self.phase)

    # ------------------------------------------------------------ land launch & home restock
    def _home_unpack_and_dropoff(self, h: dict) -> None:
        # The dropoff's tomes and the shelf are in reach from the landing tile only. A recall ends on it; a run
        # started elsewhere in the house walks there first (live 20261231 23:09:33, two tiles off it: the dropoff
        # and the Resupply were both skipped)
        landing = tuple(int(v) for v in (h.get("landing") or ())[:2])
        st, _ = self.io.poll()
        if landing and self._char_xy(st, None) != landing:
            try:
                self._walk_land(landing, 0, "to the home landing")
            except WalkFailed as e:
                log(f"home landing not reached: {e}")       # what is in reach from here is still done

        def _run_dropoff():
            if not h.get("dropoff"):
                return
            try:
                dropoff_mod.run(self.io, Human(), h["dropoff"])
            except Exception as e:
                log(f"home dropoff skipped: {e}")

        try:
            res = boat_dock.unpack_home_shipping_crates(
                self.io,
                h,
                cut_exotic=self.cfg.cut_exotic,
                dropoff_fn=_run_dropoff,
                clock=self.clock,
                sleep=self.sleep,
            )
            log(
                f"home unpack: nets={res['nets']} currency={res['currency_stacks']} "
                f"crate_items={res['crate_items_moved']} carved={res['carved']} "
                f"exotic_cut={res['exotic_cut']} batches={res['batches']}"
            )
        except Exception as e:
            log(f"home unpack skipped: {e}")

        # Final Storage Shelf Restock (backpack -> shelf) + Resupply so sea-looted reagents/scrolls/
        # spare supplies go into the shelf and Logan walks away with his exact loadout.
        shelf_ser = None
        for step in ((h.get("dropoff") or {}).get("steps") or ()):
            if "storage shelf" in (step.get("name") or "").lower() and step.get("serial"):
                shelf_ser = combat._serial(step["serial"])
                break
        try:
            sres = shelf_mod.resupply(self.io, Human(), shelf_ser, restock=True)
            log(
                f"home shelf restock+resupply: ok={sres.get('ok')} "
                f"restocked={sres.get('restocked') or []} added={shelf_mod.summary(sres.get('added') or [])}"
            )
        except Exception as e:
            log(f"home shelf restock+resupply skipped: {e}")

    def _recall_own_rune(self, st: dict, rune_name: str | None) -> dict:
        """Recall using one of our backpack runebooks/runetomes (preferring the remembered book holding `rune_name`)."""
        w = st["world"]
        s = w.get("self") or {}
        me = combat._serial(s["serial"]) if s.get("serial") else 0
        books = escape_mod.find_books(w, me)
        if not books:
            raise boat_dock.DockError("no runebook or runetome in backpack to recall")
        book = books[0][0]
        if rune_name and self.mem is not None:
            held = {b for b, _ in books}
            for kb in places.known_books(self.mem, s.get("name")):
                bs = int(kb["serial"], 16)
                if bs in held and any(escape_mod.rune_matches(r.get("name") or "", rune_name) for r in (kb.get("runes") or ())):
                    book = bs
                    break
        res = escape_mod.escape(self.io, book, attempts=3, log=log, rune=rune_name)
        if not res.get("ok"):
            raise boat_dock.DockError(f"recall to {rune_name!r} failed: {res.get('failure')}")
        st2, _ = self.io.poll()
        return st2

    def _walk_land(self, goal: tuple[int, int], radius: int, label: str):
        """Walk on land via `Mover` when running against a live `LinkIO`."""
        link = getattr(self.io, "link", None)
        if link is None or self.mem is None:
            return
        mover = Mover(link, self.mem, Human(), max_blocked=20, doors=True, guard=self._walk_watch)
        mover.walk_to(lambda: goal, radius, label, max_moves=220)

    def _ensure_launched(self, st: dict) -> dict:
        """If starting on land, launch `cfg.ship_name` from `cfg.launch_dock` (DTF or any DTF-tome dock)
        and execute `Boat Startup`."""
        me, pos, own_ser, own_boat = self._me_and_boat(st)
        if own_boat is not None:
            log(f"already onboard ship 0x{own_ser:08X} at {pos}")
            return self._ready_ship_aboard(st)

        target = boat_dock.resolve_launch_dock(self.cfg.launch_dock, mem_con=self.mem.con if self.mem else None)
        self._set_intent(f"Launching {self.cfg.ship_name} at {target.dock['name']}", "launch",
                         target=(target.dock["x"], target.dock["y"]), spot=target.dock["name"])
        if self.cfg.dry_run:
            log(f"[dry-run] would launch {self.cfg.ship_name} from {target.dock['name']} ({target.method})")
            return st

        # Ashore no ship is ours yet (a guess is never kept, least of all another's ship at this dock), and the
        # gate, the stop key and possible staff are read before the launch and between its steps
        self._ashore = True
        self.own_ship_serial, self._ship_confirmed, self.hold_serial = None, False, None
        self._gate_ashore(st)

        # If starting at Logan's House, unpack any Shipping Crates (nets, gold/doubloons, carve/cut fish)
        # and run full dropoff + Storage Shelf resupply before departing
        h = home_mod.for_character((st["world"].get("self") or {}).get("name"))
        s_now = st["world"].get("self") or {}
        if h and home_mod.at_home((s_now.get("x"), s_now.get("y")), s_now.get("map"), h):
            self._home_unpack_and_dropoff(h)
            st = self._ashore_guard()

        # Supplies for a voyage, after the resupply and before any travel: short of them a launch would only
        # start the 3-minute launch cooldown and come straight back. A pack never opened this session is opened
        # first: unopened it reads as empty.
        st = self._open_pack(st)
        st = self._name_loot(st, me, self.clock(), force=True)
        sup = boat_dock.supply_check(st["world"], me, min_scissors=1 if self.cfg.cut_exotic else 0)
        if not sup.ok:
            short = ", ".join(sup.missing)
            log(f"OUT OF SUPPLIES: {short}; not launching")
            self._juncture("out_of_supplies", "attention",
                           f"Not launching {self.cfg.ship_name}: short of {short} after the home resupply",
                           missing=sup.missing, counts=sup.counts)
            self._job_event("out_of_supplies", self._char_xy(st, None), missing=sup.missing, counts=sup.counts)
            raise EndAshore("out_of_supplies", short)

        # If not positioned at the target dock's launch spot yet, travel via home/DTF library and walk out
        _, pos, _, _ = self._me_and_boat(st)
        if target.method == "dtf_walk" and target.landing is not None:
            # At DTF Guild House, BigDockEnergy is inside the house; Logan must stand right on the NE shoreline.
            at_target_dock = (
                pos is not None
                and max(abs(pos[0] - target.landing[0]), abs(pos[1] - target.landing[1])) <= 1
                and boat_dock.find_dockmaster_mobile(st["world"]) is not None
            )
        else:
            at_target_dock = (
                pos is not None
                and max(abs(pos[0] - target.dock["x"]), abs(pos[1] - target.dock["y"])) <= boat_dock.DOCKMASTER_RANGE
                and boat_dock.find_dockmaster_mobile(st["world"]) is not None
            )
        if not at_target_dock:
            lib_rune = home_mod.library_rune(h)
            if lib_rune and (pos is None or max(abs(pos[0] - lib_rune["landing"][0]), abs(pos[1] - lib_rune["landing"][1])) > 45):
                self._set_intent(f"Recalling to {lib_rune['name']}", "travel", target=tuple(lib_rune["landing"][:2]))
                st = self._recall_own_rune(st, lib_rune["name"])
                st = self._ashore_guard()
            if target.method == "dtf_tome_recall" and target.tome_serial and target.rune_name:
                if target.tome_pos is not None:
                    self._set_intent(f"Walking to {target.tome_title}", "travel", target=target.tome_pos)
                    self._walk_land(target.tome_pos, 2, f"to {target.tome_title}")
                    st = self._ashore_guard()
                self._set_intent(f"Recalling to {target.dock['name']}", "travel", target=(target.dock["x"], target.dock["y"]))
                res_r = escape_mod.escape(self.io, int(target.tome_serial, 16), attempts=3, log=log, rune=target.rune_name)
                if not res_r.get("ok"):
                    raise boat_dock.DockError(f"library recall to {target.rune_name!r} failed: {res_r.get('failure')}")
                st = self._ashore_guard()
                if boat_dock.find_dockmaster_mobile(st["world"]) is None:
                    self._walk_land((target.dock["x"], target.dock["y"]), 6, f"to {target.dock['name']}")
                    st = self._ashore_guard()
            elif target.method == "dtf_walk" and target.landing is not None:
                self._set_intent("Ejecting from DTF Guild House", "travel", target=target.landing)
                ej = boat_dock.eject_from_house(self.io, clock=self.clock, sleep=self.sleep)
                if ej.get("ejected"):
                    log(f"ejected from DTF Guild House: {ej.get('from')} -> {ej.get('to')}")
                self._ashore_guard()
                self._set_intent(f"Walking to DTF NE shore ({target.landing[0]},{target.landing[1]})", "travel", target=target.landing)
                self._walk_land(target.landing, 1, f"to {target.dock['name']} NE shore")
                st = self._ashore_guard()

        def _on_launch_wait(rem: float, st_w: dict, evs_w: list[dict]):
            hard, _ = self._stop_requested()
            if hard:
                raise Abort("stop requested during launch cooldown")
            me_w, _, _, _ = self._me_and_boat(st_w)
            staff = self._check_staff(st_w["world"], me_w, evs_w, self.clock())
            if staff is not None:
                raise Abort(f"staff suspected: {staff}")
            self._gate_ashore(st_w)
            self._set_intent(f"Launch cooldown ({int(rem)}s) at {target.dock['name']}", "launch",
                             target=(target.dock["x"], target.dock["y"]), spot=target.dock["name"])

        # If standing under a dockhouse roof or behind walls (e.g. Saltshore Docks), step to an open pier edge.
        # Skip for DTF Guild House where target.landing (DTF_LAUNCH_STAND) is already the verified NE shore tile.
        dm_hit = boat_dock.find_dockmaster_mobile(st["world"])
        mpos = (st.get("movement") or {}).get("pos")
        if target.method != "dtf_walk" and dm_hit is not None and mpos and len(mpos) >= 3:
            stand = boat_dock.find_launch_stand_tile(
                (int(mpos[0]), int(mpos[1]), int(mpos[2])),
                (int(dm_hit[1]["x"]), int(dm_hit[1]["y"])),
                self.om,
                world=st["world"],
            )
            if stand is not None and stand != (int(mpos[0]), int(mpos[1])):
                self._set_intent(f"Walking to open dock edge ({stand[0]},{stand[1]})", "launch", target=stand)
                self._walk_land(stand, 0, f"to open dock edge {stand[0]},{stand[1]}")
                st = self._ashore_guard()

        res = boat_dock.launch_ship(
            self.io, self.cfg.ship_name, ocean_map=self.om, on_wait=_on_launch_wait, clock=self.clock, sleep=self.sleep,
        )
        st = res["state"]
        start_res = boat_dock.startup_ship(self.io, clock=self.clock, sleep=self.sleep)
        # aboard now: the ship is looked for afresh (the one whose deck we stand on, until a 0xF6 names it)
        self._ashore = False
        self.own_ship_serial, self._ship_confirmed = None, False
        # and its Hold with it (startup_ship opened it if the world model had it by then; its `hold` may be None)
        st = start_res["state"]
        self.hold_serial = None
        self._me_and_boat(st)
        return self._open_hold(st)

    # ------------------------------------------------------------ single tick step (testable!)
    def step_once(self, st: dict, evs: list[dict], now: float) -> str:
        """Advance the ocean state machine by one tick. Returns current phase or `'done'`/`'stopped'`."""
        self._in_tick = True
        self._tick_t0 = self.clock()
        self._tick_lifts = LIFTS_PER_TICK
        self._item_used = False
        self._loot_cut = False
        self._loot_progress.clear()
        try:
            return self._tick(st, evs, now)
        finally:
            self._in_tick = False
            if self.phase != "dock":
                self._dock_crated = False       # the next stop at a dock ships its own crate

    def _tick(self, st: dict, evs: list[dict], now: float) -> str:
        w = st["world"]
        s = w.get("self") or {}
        if s.get("dead"):
            self.end_reason = "dead"
            where = [s.get("x"), s.get("y"), s.get("z")]
            log(f"DEAD at {where} (phase {self.phase}): the run ends, the ship stays where it lies")
            self._juncture("death", "urgent", f"Logan died while fishing at {where[0]},{where[1]} ({self.phase})",
                           pos=where, facet=s.get("map"), phase=self.phase)
            return "stopped"

        # Every event reaches the observers through the one sink (those polled inside the last tick's waits and
        # inside helpers already have; `evs` not seen yet go in now)
        self.observe_events(evs, None, st)
        gate_mode = self._check_gate(st)
        may_send = gate_mode not in ("hold", "end")   # a closed gate holds or refuses every action, [Stop too

        hard_stop, _ = self._stop_requested(now)
        if hard_stop:
            if may_send:
                self._stop_ship(now)
            self.end_reason = "stopped"
            return "stopped"

        me, pos, own_ser, own_boat = self._me_and_boat(st)
        if pos is None:
            return self.phase
        s_xy = self._char_xy(st, pos)
        if self.phase != "to_spot":
            self._closing_in = False

        # Our ship gone (sunk under us, or we were taken off it): the run ends, nothing more is sent. Not judged
        # while the gate holds us (what happens then is the gate holder's play), and a ship gone over the user's
        # pause, or never found at all, ends the run as an abort, not as a sinking.
        if gate_mode == "hold":
            self._ship_missing_since = None
            pending, lost = False, None
        else:
            pending, lost = self._ship_lost(s_xy, own_boat, now)
        self._aboard_last = own_boat is not None
        if lost is not None and (self._gate_held == "paused" or not self._ship_confirmed):
            why = f"{lost} after the agent gate's pause" if self._gate_held == "paused" else "not aboard a ship"
            log(f"no ship to sail: {why}")
            self.end_reason = f"abort: {why}"
            self._set_intent(f"Stopped: {why}", "stopped")
            return "stopped"
        if lost is not None:
            who = s.get("name") or "the character"
            self.end_reason = "ship_sunk"
            log(f"SHIP LOST: {lost}; {who} at {s_xy} (phase {self.phase})")
            self._juncture("ship_sunk", "urgent",
                           f"{self.cfg.ship_name} lost mid-voyage ({lost}); {who} is at {s_xy[0]},{s_xy[1]}",
                           pos=list(s_xy), phase=self.phase, why=lost,
                           ship=f"0x{self.own_ship_serial:08X}" if self.own_ship_serial is not None else None)
            self._job_event("ship_sunk", s_xy, why=lost, phase=self.phase)
            self._set_intent(f"Ship lost: {lost}", "stopped")
            return "stopped"
        if pending:
            return self.phase

        self._helm_pos, self._helm_facing = pos, int((own_boat or {}).get("facing") or 0)
        self._track_special_nets_delta(w, me)
        # A server silence: no stall is counted through it (_sail_along_route), and when the server speaks again
        # the helm starts afresh, so a turn sent into the silence is no refused turn
        quiet_s = (st.get("movement") or {}).get("server_quiet_s")
        quiet = quiet_s is not None and quiet_s > SERVER_QUIET_S
        if self._server_quiet and not quiet:
            self.helm.reset()
        self._server_quiet = quiet
        # Dead patrol legs are counted "in a row" only where they happened: sailed away from there, in any
        # phase, the ship is not stuck
        if (self._dead_legs and self._dead_leg_at is not None
                and ocean_nav.ocean_dist(pos, self._dead_leg_at) >= DEAD_LEG_MOVE):
            self._dead_legs = 0

        # Staff on sight/speech safety rail (speech_guard.SpeechGuard over everything the sink queued)
        staff_reason = self._check_staff(w, me, (), now)
        if staff_reason is not None:
            if may_send:
                self._stop_ship(now)
            self.end_reason = "staff_hold"
            return "stopped"

        # The agent gate: closed for good ends the run, closed for a while holds it, about to close stops the ship
        if gate_mode == "end":
            reason = (st.get("gate") or {}).get("reason") or "closed"
            self.end_reason = f"abort: agent gate closed ({reason})"
            self._set_intent(f"Stopped: agent gate closed ({reason})", "stopped")
            return "stopped"
        if gate_mode == "hold":
            if self._gate_held is None:
                log(f"agent gate closed ({(st.get('gate') or {}).get('reason')}): sending nothing until it reopens")
            self._gate_held = (st.get("gate") or {}).get("state")
            return self.phase
        if self._gate_held is not None:
            # Whoever held the gate may have moved the ship: no latched helm command, no old route
            self._gate_held = None
            self.helm.reset()
            self.route, self.route_idx = [], 0
            self._spy_pending = None
            self._castaway_arrived = False
            log("agent gate open again; resuming")
        if self._wind_down_lifted:
            # the break is behind us: the dock trip it alone was for is off (another reason picks its dock again
            # in section 3, this tick)
            self._wind_down_lifted = False
            self.want_dock_after_crate = False
            if self.phase == "to_dock":
                self.target_dock = None
                self.route, self.route_idx, self.route_goal = [], 0, None
                self.phase = "sail"
        if gate_mode == "last" and self.phase != "dock":
            self._stop_ship(now)
            self._juncture("stuck_at_sea", "attention",
                           f"Daily agent budget ran out at sea; {self.cfg.ship_name} stopped at {pos[0]},{pos[1]}",
                           pos=list(pos), phase=self.phase)
            self.end_reason = "abort: daily agent budget exhausted at sea"
            self._set_intent("Stopped: daily agent budget exhausted", "stopped")
            return "stopped"
        if gate_mode == "brake" and self.phase != "dock":
            self._stop_ship(now)
            self._set_intent("Stopped for the agent gate's break", self.phase)
            return self.phase

        # The harvest captcha. While one is pending nothing of the fishing goes out (no throw, loot, name query
        # or ship-UI upkeep), but what keeps ship and character alive does: [Stop once if under way, potions,
        # evasion through the helm, the hull's repair and the run for a dock on a critical hull.
        cap_state = self._captcha_step(w, pos, now)
        if cap_state == "timeout":
            self._stop_ship(now)
            self.end_reason = "abort: captcha not solved within %.0f s" % CAPTCHA_TIMEOUT_S
            self._set_intent("Stopped: captcha not solved", "stopped")
            return "stopped"
        captcha_up = cap_state is not None
        captcha_mode = (self._captcha or {}).get("mode", "human") if captcha_up else None
        # with a captcha pending the ship is stopped (below) unless a critical hull keeps it running for a dock
        captcha_stop = captcha_up and not self._hull_retreat(w, me, now)

        # Sustain & ship repair always run first. One item use a tick: after one here, the Spyglass and the net
        # wait for a later tick (the server's action delay would refuse them)
        if self._run_sustain_and_repair(w, me, (), now, captcha=captcha_mode):
            self._item_used = True

        spy, hazards, player_threats = self._collect_hazards_and_threats(w, pos, own_ser, now)
        self._hull_room = self._room(w, me, own_ser, pos)
        self._note_hold(w, me)
        if captcha_up:
            self._captcha_threat(w, me, own_ser, pos, hazards, player_threats, now)
        elif self.phase != "dock" and not self._item_used:
            if self._ship_ui_upkeep(w, me, spy, now):
                self._item_used = True
            elif (self.hold_serial is not None and self.hold_serial != self._hold_tried and not self.cfg.dry_run
                  and not self._hold_loaded(w) and not player_threats and not self._repair_at_work()
                  and self.phase == "fish"):
                # our Hold as now known (found late, or put right by the first 0xF6) was never opened, or its
                # contents were lost over the ocean wrap (_note_hold): one try each time,
                # so its nets and loot count; a dock stop opens it again if this did not. Only at a spot with
                # the ship lying stopped: its deck walk and its wait for the hatch are seconds without steering.
                if self.helm.is_stationary(now):
                    self._hold_tried = self.hold_serial
                    st = self._open_hold(st)
                    w = st["world"]
                    self._item_used = True
                else:
                    self._stop_ship(now)

        sc_now = w.get("spyglass_scan")
        scan_t = sc_now.get("t") if isinstance(sc_now, dict) else None
        spy_refreshed = scan_t is not None and scan_t != self.last_spy_scan_t
        if self._evade_players(pos, own_boat, hazards, player_threats, captcha_stop, scan_t, spy_refreshed, now):
            return self.phase
        self._keep_route(w, pos, hazards, spy, captcha_up, scan_t, spy_refreshed, now)
        if self._avoid_npcs(pos, own_boat, hazards, now):
            return self.phase
        return self._work(st, me, pos, s_xy, own_ser, own_boat, spy, hazards, captcha_up, captcha_stop, now)

    def _evade_players(self, pos: tuple[int, int], own_boat: dict | None, hazards: list[ocean_nav.Hazard],
                       player_threats: list, captcha_stop: bool, scan_t: float | None, spy_refreshed: bool,
                       now: float) -> bool:
        """True when this tick went to getting away from a player ship."""
        # 1. Player ship evasion overrides everything except survival
        #    Exception: if already sprinting to a nearby friendly dock that moves us AWAY from every
        #    player threat (never toward/through them), finish docking immediately instead of diverting!
        if player_threats and self.phase == "to_dock" and self.target_dock is not None and not captcha_stop:
            # (not when a pending captcha is about to stop us: the exemption counts on the sprint going on)
            dock_xy = self.route_goal or (self.target_dock["x"], self.target_dock["y"])
            vx, vy = ocean_nav.ocean_offset(pos, dock_xy)
            vlen = math.hypot(vx, vy)
            if vlen <= 140.0:
                dock_moves_away = True
                for t_xy in player_threats:
                    ax, ay = ocean_nav.ocean_offset(t_xy, pos)
                    alen = math.hypot(ax, ay)
                    if ocean_nav.ocean_dist(dock_xy, t_xy) < 75.0:
                        dock_moves_away = False
                        break
                    if vlen > 1.0 and (alen < 1.0 or (vx * ax + vy * ay) / (vlen * alen) < 0.45):
                        dock_moves_away = False
                        break
                if dock_moves_away:
                    self.enroute_fish_ok = False
                    player_threats = []
        if player_threats:
            entering_evade = self.phase != "evade"
            if entering_evade:
                self.stats.player_evasions += 1
                self._job_event("player_ship_evade", pos, count=len(player_threats))
                # Always discard any previous spot/dock route immediately so we NEVER keep sailing toward a player!
                self.route = []
                self.route_idx = 0
                self.route_goal = None
                self.evade_target = None
                self._evade_direct = False
                self._closing_in = False
            # a spot no farther from the player ship than we are is in its sight from there as from here: sailed
            # back to, it only starts the next evasion. Live 20270101 00:02:17-00:04:18: five evasions in two
            # minutes round one spot 112 tiles from a carrack that lay still, each seen at 118-126 tiles
            if self.target_spot is not None and (self._near_player_hazard(self.target_spot, hazards) or any(
                    ocean_nav.ocean_cheb(self.target_spot, t_xy) <= ocean_nav.ocean_cheb(pos, t_xy) + SPOT_SEEN_MARGIN
                    for t_xy in player_threats)):
                log(f"giving up Fishing Spot {self.target_spot[0]},{self.target_spot[1]}: a player ship sees it")
                self.recent_spots = (self.recent_spots + [self.target_spot])[-RECENT_SPOTS_MAX:]
                self.target_spot = None
                self.fisher.reset()
            self.phase = "evade"
            self.evade_clear_since = None
            if spy_refreshed:
                self.last_spy_scan_t = scan_t
            if self._evade_direct or not self.route:
                # no waypoint or route last time: keep re-planning, a way out may open as we move
                replan = entering_evade or (now - self._evade_plan_t) >= EVADE_DIRECT_REPLAN_S
            else:
                replan = spy_refreshed or ocean_nav.ocean_dist(pos, self.route[-1]) <= 24
            if replan:
                self._plan_escape(pos, player_threats, hazards, now, dist=PLAYER_EVADE_DIST)
                self.evade_target = self.route_goal
            self._set_intent(f"Evading player ship ({len(player_threats)})", "evade", target=self.evade_target)
            if self.route:
                _, stall_abort = self._sail_along_route(pos, own_boat, hazards, now,
                                                        final_arrival_r=4.0 if self._evade_direct else 16.0)
                if stall_abort:
                    # blocked on this escape: a new helm leg and a new plan from where the ship is now (the
                    # helm's blocked hazards with it), not the same strafing for ever
                    self.helm.reset()
                    self._plan_escape(pos, player_threats, hazards + self.helm.blocked_hazards(now), now,
                                      dist=PLAYER_EVADE_DIST)
                    self.evade_target = self.route_goal
            else:
                # land every way out: stop, never keep the heading we had (it may lead at the threat)
                self._stop_ship(now)
            return True

        if self.phase == "evade":
            if self.evade_clear_since is None:
                self.evade_clear_since = now
            if (now - self.evade_clear_since) < self.cfg.evade_clear_s:
                self._set_intent("Clearing player ship", "evade", target=self.evade_target)
                _, stall_abort = self._sail_along_route(pos, own_boat, hazards, now,
                                                        final_arrival_r=4.0 if self._evade_direct else 16.0)
                if stall_abort:
                    # blocked while clearing: away from where the threat was last seen, planned afresh
                    self.helm.reset()
                    last_seen = [xy for _, xy in self.player_memory]
                    if not last_seen or not self._plan_escape(
                            pos, last_seen, hazards + self.helm.blocked_hazards(now), now, dist=PLAYER_EVADE_DIST):
                        self.route, self.route_idx, self.route_goal = [], 0, None
                        self._stop_ship(now)
                    self.evade_target = self.route_goal
                return True
            self.evade_clear_since = None
            self.route = []
            self.phase = "sail"

        # An escape's legs are kept as planned only while the escape is on: once the NPC-evade window has passed
        # (the player evade has its own phase, returned from above) the route is an ordinary one again
        if self._escape_route and now >= self.npc_evade_until:
            self._escape_route = False
        return False

    def _keep_route(self, w: dict, pos: tuple[int, int], hazards: list[ocean_nav.Hazard], spy: fs.SpyglassParsed | None,
                    captcha_up: bool, scan_t: float | None, spy_refreshed: bool, now: float) -> None:
        """The route under way planned again as the picture changes, and a nearer spot tracked."""
        sc_now = w.get("spyglass_scan")
        # 1b. Dynamic route replanning whenever a fresh Spyglass scan arrives OR an NPC ship blocks
        #     our upcoming path (including during open-ocean `sail` patrol!).
        if spy_refreshed:
            self.last_spy_scan_t = scan_t
            if (
                self.phase in ("sail", "to_spot", "to_dock", "castaway")
                and self.route_goal is not None
                and ocean_nav.ocean_dist(pos, self.route_goal) > 16.0
                and (now - self.last_replan_t) >= 5.0
                and not self._escape_route          # an escape's legs are kept as planned
            ):
                self._replan_route(pos, self.route_goal, hazards, now)
                self.last_replan_t = now
        elif (
            self.phase in ("sail", "to_spot", "to_dock", "castaway")
            and self.route
            and self.route_goal is not None
            and ocean_nav.ocean_dist(pos, self.route_goal) > 16.0
            and (now - self.last_replan_t) >= 1.5
            and not self._escape_route
            and self._route_hits_npc(pos, self.route, self.route_idx, hazards)
        ):
            self._replan_route(pos, self.route_goal, hazards, now)
            self.last_replan_t = now
        # If sailing far to a spot and a much closer safe Fishing Spot pops up on Spyglass, switch to it
        # (polled outside `spy_refreshed` so the humanized reaction timer fires cleanly on a later tick).
        if (
            self.phase == "to_spot"
            and self.target_spot is not None
            and spy is not None
            and spy.continuous
            and not captcha_up
            and (now - self.last_track_click_t) >= 5.0
        ):
            cur_d = ocean_nav.ocean_dist(pos, self.target_spot)
            origin = (sc_now["x"], sc_now["y"]) if (sc_now and sc_now.get("x") is not None and sc_now.get("y") is not None) else pos
            better = self._pick_spot(spy, origin, recent_spots=self.recent_spots, ship_hazards=hazards)
            if better is not None and better.distance + 40 < cur_d:
                spy_g = fs.find_spyglass_gump(w)
                if spy_g and self._humanized_spyglass_click(spy, spy_g, better.track_button, now):
                    self.last_track_click_t = now
            elif self._spy_pending is not None and self._spy_pending[1] >= 100:
                self._spy_pending = None

    def _avoid_npcs(self, pos: tuple[int, int], own_boat: dict | None, hazards: list[ocean_nav.Hazard],
                    now: float) -> bool:
        """True when this tick went to keeping clear of an NPC ship."""
        # 1c. Break off & steer cleanly away if any hostile NPC ship is within close danger (NPC_CLOSE_DANGER_R);
        #     beyond it, proactive A* replanning (1b) curves smoothly around them without fleeing backward. On a run
        #     for a dock too, until the dock is near: there the crate and Dock Ship end the danger sooner. Live
        #     20270101 00:25:29-00:25:54 the run for Saltshore sailed beside a tradesman ship: hull 100 -> 85 %.
        docking_now = self.phase == "dock" or (
            self.phase == "to_dock" and self.target_dock is not None
            and ocean_nav.ocean_cheb(pos, (self.target_dock["x"], self.target_dock["y"])) <= DOCK_RUN_R)
        close_npcs: list[tuple[float, float]] = []
        npc_r = (NPC_CLEAR_R if self._npc_dodging and (now - self._npc_dodge_t0) < NPC_DODGE_MAX_S
                 else NPC_CLOSE_DANGER_R)
        for hz in hazards:
            if hz.kind == "npc_ship" and ocean_nav.ocean_cheb(pos, (hz.x, hz.y)) <= npc_r:
                close_npcs.append((hz.x, hz.y))
        if not close_npcs or docking_now:
            self._npc_dodging = False
            self._breakout_goal = None
        if close_npcs and not docking_now:
            self.npc_evade_until = now + 4.0
            if not self._npc_dodging:
                self._npc_dodging = True
                self._npc_dodge_t0 = now
                if self.target_spot is not None:
                    spot = (int(self.target_spot[0]), int(self.target_spot[1]))
                    n = self._spot_dodges[1] + 1 if self._spot_dodges[0] == spot else 1
                    self._spot_dodges = (spot, n)
                    if n >= SPOT_DODGES_MAX:
                        log(f"driven off the way to Fishing Spot {spot[0]},{spot[1]} {n} times by NPC ships: "
                            f"giving the spot up")
                        self.recent_spots = (self.recent_spots + [self.target_spot])[-RECENT_SPOTS_MAX:]
                        self.target_spot = None
                        self.fisher.reset()
            if self.target_spot is not None and any(ocean_nav.ocean_dist(self.target_spot, np) <= 24.0 for np in close_npcs):
                self.recent_spots = (self.recent_spots + [self.target_spot])[-RECENT_SPOTS_MAX:]
                self.target_spot = None
                self.fisher.reset()
            # Check whether our current route actually heads away from `close_npcs`; if not (e.g. an active
            # long patrol or to_spot leg pointing straight into them!), immediately replace it with a fresh
            # evasion route long enough (>= 18t) for BoatHelm to turn the bow and sprint away at full speed!
            if self._breakout_goal is not None:
                if (not self.route or now - self._breakout_t >= BREAKOUT_REPLAN_S
                        or ocean_nav.ocean_dist(pos, self._breakout_goal) <= 16.0):
                    if ocean_nav.ocean_dist(pos, self._breakout_goal) <= 16.0:
                        self._breakout_goal = None          # out, and still followed: on from here
                    if not self._plan_breakout(pos, close_npcs, hazards, now):
                        self._breakout_goal = None
                        self._stop_ship(now)
                self._set_intent(f"Breaking out past NPC ship ({len(close_npcs)})", "sail", target=self.route_goal)
                _, stall_abort = self._sail_along_route(pos, own_boat, hazards, now, final_arrival_r=10.0)
                if stall_abort:
                    self.helm.reset()
                    self._breakout_goal, self.route = None, []
                return True
            need_fresh_evade = (
                self.phase == "fish"
                or not self.route
                or ocean_nav.ocean_dist(pos, self.route[-1]) <= 14.0
                or self._route_hits_npc(pos, self.route, self.route_idx, hazards, lookahead_tiles=45.0, danger_r=NPC_CLOSE_DANGER_R)
            )
            if not need_fresh_evade and self.route:
                nxt = self.route[min(self.route_idx, len(self.route) - 1)]
                rdx, rdy = ocean_nav.ocean_offset(pos, nxt)
                rlen = math.hypot(rdx, rdy)
                nearest = min(close_npcs, key=lambda np_xy: ocean_nav.ocean_dist(pos, np_xy))
                adx, ady = ocean_nav.ocean_offset(nearest, pos)
                alen = math.hypot(adx, ady)
                if rlen > 1e-3 and alen > 1e-3 and (rdx * adx + rdy * ady) / (rlen * alen) < 0.2:
                    need_fresh_evade = True
            if need_fresh_evade:
                self._closing_in = False
                # an escape that ends within their leash (a few tiles deeper into a cove) is none
                away = self._plan_escape(pos, close_npcs, hazards, now, dist=48) and all(
                    ocean_nav.ocean_dist(self.route[-1], n) >= NPC_LEASH_R for n in close_npcs)
                if away or self._plan_breakout(pos, close_npcs, hazards, now):
                    self.phase = "sail"
                else:
                    self._stop_ship(now)       # no water away from it: at least not on toward it
            self._set_intent(f"Steering clear of NPC ship ({len(close_npcs)})", "sail", target=self.route_goal)
            self._sail_along_route(pos, own_boat, hazards, now, final_arrival_r=10.0)
            return True
        if now < self.npc_evade_until and self.route and self.phase == "sail":
            self._set_intent("Clearing NPC ship", "sail", target=self.route_goal)
            arrived, stall_abort = self._sail_along_route(pos, own_boat, hazards, now, final_arrival_r=10.0)
            if arrived or stall_abort:
                self.npc_evade_until = 0.0
                self.route = []
            return True
        return False

    def _work(self, st: dict, me: int, pos: tuple[int, int], s_xy: tuple[int, int], own_ser: int | None,
              own_boat: dict | None, spy: fs.SpyglassParsed | None, hazards: list[ocean_nav.Hazard], captcha_up: bool,
              captcha_stop: bool, now: float) -> str:
        """The rest of the tick, with no ship to run from: fight, loot, bank, deliver, fish, search."""
        w = st["world"]
        s = w.get("self") or {}
        # A harvest captcha is pending: from here on only a critical hull's run for a dock goes on (the helm
        # alone); otherwise the ship is stopped, once, and the tick ends
        only_dock = captcha_up
        if captcha_stop:
            self._stop_ship(now)
            return self.phase

        # A reason to dock for good, read once a tick: no fight off our ship, no loot and no unload at sea
        # stands between it and section 3
        must_now = self._must_dock(w, me, now)

        # 2. Active sea-monster combat (termite > sea serpent > other)
        my_hits = s.get("hits")
        hurt = my_hits is not None and self._hits_seen is not None and my_hits < self._hits_seen
        self._hits_seen = my_hits
        # with a dock to reach (on the way to one, or a reason to go), only what rides our ship is fought: a
        # boarder is attacked under way whatever outranks it in the water beside us
        target_mob = None if only_dock else self._pick_fight_target(
            w, me, own_ser, now, s_xy=s_xy, hurt=hurt,
            aboard_only=self.phase in ("to_dock", "castaway") or must_now is not None)
        aboard = (target_mob is not None
                  and f"0x{target_mob[0]:08X}" in ((own_boat or {}).get("passengers") or ()))
        if not aboard and self._boarder_stuck is not None:
            # the boarder we were docking for is dead or gone: with no other reason to dock for good, the latch
            # it set is dropped and the voyage goes on (a crate-only need picks its dock again in section 3)
            self._boarder_stuck = None
            must_now = self._must_dock(w, me, now)
            if must_now is None:
                log("the boarder is gone: no need to dock for it")
                self.want_dock_after_crate = False
                if self.phase == "to_dock":
                    self.target_dock = None
                    self.route, self.route_idx, self.route_goal = [], 0, None
                    self._stop_ship(now)
                    self.phase = "sail"
        attack_under_way = False
        if target_mob is not None and (self.phase in ("fish", "fight", "to_spot", "sail")
                                       or (aboard and self.phase in ("to_dock", "castaway"))):
            tser, tmob, tlbl = target_mob
            txy = (int(tmob["x"]), int(tmob["y"]))
            if self.phase not in ("fight", "to_dock", "castaway"):
                self._fight_from = self.phase
            # Progress is damage, kept per monster, and its timers start when it is first fought: two that take
            # turns as the target don't keep each other's fight alive.
            #   [0] damage either way. A monster off our ship with none for FIGHT_STALL_S (out of the weapon's
            #       reach, behind the mast, not aggressive) is left alone for a while and the phase we came from
            #       goes on.
            #   [2] damage we dealt it. A boarder is fought, ship stopped, as long as that goes on.
            t_hits = tmob.get("hits")
            mobs = w.get("mobiles") or {}
            self._fight_track = {ser: v for ser, v in self._fight_track.items() if f"0x{ser:08X}" in mobs}
            track = self._fight_track.setdefault(tser, [now, t_hits, now])
            if t_hits is not None and track[1] is not None and t_hits < track[1]:
                track[0] = track[2] = now
            elif hurt:
                track[0] = now
            if t_hits is not None:
                track[1] = t_hits
            # A reason to dock for good outranks a fight (the dock checks below are never starved by one): at
            # once for a monster off our ship. A boarder can't be left behind: it is fought on while we hurt it,
            # and FIGHT_ABOARD_DOCK_S after the last damage dealt the ship sails for the dock with the attack
            # kept up on the way. One that nothing has hurt for BOARDER_STALL_S is itself the reason to dock.
            must_why = must_now
            since_dealt = now - track[2]
            if aboard and must_why is None and since_dealt >= BOARDER_STALL_S:
                if self._boarder_stuck is None:
                    log(f"{tlbl} (0x{tser:08X}) aboard has taken no damage for {since_dealt:.0f} s: "
                        "heading for a dock with it")
                must_why = self._boarder_stuck = f"{tlbl} aboard that takes no damage"
            yield_to_dock = must_why is not None and (not aboard or since_dealt >= FIGHT_ABOARD_DOCK_S)
            stalled = not aboard and (now - track[0]) >= FIGHT_STALL_S
            if aboard and (yield_to_dock or self.phase in ("to_dock", "castaway")):
                # attacking needs no ship stop: the helm is left to the phase, war mode stays on
                if self.phase == "fight":
                    log(f"sailing on with {tlbl} aboard: {must_why}")
                    back = self._fight_from
                    self.phase = back if (back == "sail" or self.target_spot is not None) else "sail"
                self._attack(w, tser, now)
                attack_under_way = True
                target_mob = None
            elif stalled or yield_to_dock:
                if stalled:
                    log(f"no damage either way on {tlbl} (0x{tser:08X}) for {FIGHT_STALL_S:.0f} s: leaving it")
                    self._fight_ignore[tser] = now + FIGHT_IGNORE_S
                    if max(abs(txy[0] - s_xy[0]), abs(txy[1] - s_xy[1])) <= fc.WEAPON_REACH:
                        self._ignored_in_reach.add(tser)    # in reach and still no damage: not lifted by reach
                    self._fight_track.pop(tser, None)
                elif self.phase == "fight":
                    log(f"breaking off the fight with {tlbl}: {must_why}")
                self.last_attack_serial = None
                target_mob = None
                if self.phase == "fight":
                    back = self._fight_from
                    self.phase = back if (back == "sail" or self.target_spot is not None) else "sail"
            else:
                if (self.target_spot is not None
                        and ocean_nav.ocean_dist(txy, self.target_spot) <= FIGHT_SPOT_R):
                    self._spawned_spot_xy = self.target_spot      # the spot's own spawn: its Castaways unlock
                self.phase = "fight"
                self._stop_ship(now)
                self._set_intent(f"Fighting {tlbl}", "fight", target=txy, target_serial=tser)
                if (max(abs(txy[0] - s_xy[0]), abs(txy[1] - s_xy[1])) > fc.WEAPON_REACH
                        and (now - self._fight_step_t) >= FIGHT_STEP_S):
                    # beyond the weapon's reach from this tile: the deck edge nearest it
                    self._fight_step_t = now
                    self._step_on_deck_toward(txy, own_boat=own_boat, max_steps=4, allow_sidestep=True,
                                              stop_dist=fc.WEAPON_REACH)
                self._attack(w, tser, now)
                return self.phase

        if self.phase == "fight" and target_mob is None and not only_dock:
            self.last_attack_serial = None
            self._leave_war_mode(w, now)
            self._loot_nearby_corpses(w, me, pos)
            if must_now is None:
                if self._loot_cut or self._organize_loot(w, me):
                    return self.phase          # the rest of the loot on the next tick
                far_c = self._find_distant_corpse(w, pos)
                if far_c is not None:
                    cser, cpos = far_c
                    self.target_corpse = (cser, cpos)
                    self.route, self.route_idx, self.route_goal = [], 0, None    # loot_corpse plans its approach
                    self.phase = "loot_corpse"
                    return self.phase
            # back to what the fight interrupted: the leg to the spot when it wasn't reached yet, else the spot
            self.phase = ("to_spot" if (self._fight_from == "to_spot" and self.target_spot is not None and self.route)
                          else self._spot_phase())
        if self.phase != "fight" and not only_dock and not attack_under_way:
            self._leave_war_mode(w, now)

        # 2b. Always check for any unlooted sea-monster corpse in view before leaving or patrolling
        if self.phase in ("sail", "fish") and self.target_corpse is None and not only_dock and must_now is None:
            far_c = self._find_distant_corpse(w, pos)
            if far_c is not None:
                cser, cpos = far_c
                self._loot_nearby_corpses(w, me, pos)
                if cser not in self.looted_corpses:
                    self.target_corpse = (cser, cpos)
                    self.route, self.route_idx, self.route_goal = [], 0, None
                    self.phase = "loot_corpse"
                    return self.phase

        # 2c. Sail / deck-walk / hull-nudge right beside a sea-monster corpse to loot its Special Fishing Net!
        if self.phase == "loot_corpse" and must_now is not None:
            self.target_corpse = None          # a dock for good comes before a corpse: section 3 reads it now
            self.phase = self._spot_phase()
        if self.phase == "loot_corpse" and not only_dock:
            if self._repair_at_work():
                self._stop_ship(now)           # the deck walk waits for the repair (it fails when he moves)
                return self.phase
            if self.target_corpse is None or self.target_corpse[0] in self.looted_corpses:
                self.target_corpse = None
                self.phase = self._spot_phase()
            else:
                cser, cpos = self.target_corpse
                ck = f"0x{cser:08X}"
                cit = (w.get("items") or {}).get(ck)
                if cit is None or cit.get("x") is None or cit.get("y") is None:
                    self.looted_corpses.add(cser)
                    self.target_corpse = None
                    self.phase = self._spot_phase()
                else:
                    # Refresh live corpse coordinates (corpses on our deck ride along with the boat!)
                    cpos = (int(cit["x"]), int(cit["y"]))
                    self.target_corpse = (cser, cpos)
                    on_our_deck = (
                        (cit.get("z") is not None and int(cit["z"]) >= -3)
                        or ck in ((own_boat or {}).get("passengers") or ())
                    )
                    self._set_intent(f"Reaching sea corpse 0x{cser:08X}", "loot_corpse", target=cpos)
                    mpos_c = (st.get("movement") or {}).get("pos")
                    s_xy = (int(mpos_c[0]), int(mpos_c[1])) if (mpos_c and len(mpos_c) >= 2) else pos
                    d_self = max(abs(cpos[0] - s_xy[0]), abs(cpos[1] - s_xy[1]))
                    if on_our_deck:
                        # Deck corpses (like sea hags / termites) ride with the ship -> ONLY walk on deck!
                        self._stop_ship(now)
                        self._loot_nearby_corpses(w, me, pos)
                        st_l, _ = self.io.poll()
                        self._organize_loot(st_l["world"], me)
                        tries = self._corpse_tries(cser)
                        self.corpse_attempts[cser] = tries
                        if cser in self.looted_corpses or tries >= 6:
                            self.looted_corpses.add(cser)
                            self.target_corpse = None
                            self.phase = self._spot_phase()
                    else:
                        boat_xy = (
                            (int(own_boat["x"]), int(own_boat["y"]))
                            if (own_boat and own_boat.get("x") is not None and own_boat.get("y") is not None)
                            else pos
                        )
                        facing = int((own_boat or {}).get("facing") or 0)
                        deck_key = (cser, boat_xy, facing & 6)
                        deck_walk_failed_here = deck_key in self.corpse_deck_walk_failed
                        already_in_deck_reach = (
                            d_self <= 2
                            or (not deck_walk_failed_here and self._deck_can_reach(boat_xy, facing, cpos, reach=2))
                        )
                        if already_in_deck_reach:
                            self._stop_ship(now)
                            p_after = self._step_on_deck_toward(cpos, own_boat=own_boat, max_steps=12, allow_sidestep=True)
                            st_l, _ = self.io.poll()
                            _, pos_l, _, _ = self._me_and_boat(st_l)
                            if pos_l is not None:
                                self._loot_nearby_corpses(st_l["world"], me, pos_l)
                            st_l, _ = self.io.poll()
                            self._organize_loot(st_l["world"], me)
                            if cser in self.looted_corpses:
                                self.target_corpse = None
                                self.phase = self._spot_phase()
                                return self.phase
                            # Check whether Logan actually got within 2 tiles of the corpse!
                            mpos_a = (st_l.get("movement") or {}).get("pos")
                            after_xy = (
                                (int(mpos_a[0]), int(mpos_a[1]))
                                if (mpos_a and len(mpos_a) >= 2)
                                else (p_after or s_xy)
                            )
                            d_after = max(abs(cpos[0] - after_xy[0]), abs(cpos[1] - after_xy[1]))
                            if d_after > 2:
                                # Deck-walk couldn't reach within 2 tiles from this ship pose (e.g. crew
                                # standing on the rail). Do NOT abandon the corpse — fall through to
                                # sliding the boat closer so Logan's own standing tile reaches it!
                                self.corpse_deck_walk_failed.add(deck_key)
                                log(f"deck-walk left Logan {d_after}t from corpse 0x{cser:08X}; shifting boat closer")
                            else:
                                tries = self._corpse_tries(cser)
                                if tries >= 5:
                                    self.looted_corpses.add(cser)
                                    self.target_corpse = None
                                    self.phase = self._spot_phase()
                                return self.phase

                        # If deck-walk already failed at this boat pose, plan a boat shift that brings
                        # the corpse within 2 tiles of Logan's OWN current standing offset on deck!
                        reach_offs = None
                        if deck_key in self.corpse_deck_walk_failed:
                            rel = (s_xy[0] - boat_xy[0], s_xy[1] - boat_xy[1])
                            if abs(rel[0]) <= 4 and abs(rel[1]) <= 4:
                                reach_offs = (rel,)
                        plan = self._plan_corpse_boat_center(
                            boat_xy, facing, cpos, w, hazards, reach_offsets=reach_offs,
                            exclude_current=(reach_offs is not None),
                        )
                        if plan is None and reach_offs is not None:
                            plan = self._plan_corpse_boat_center(
                                boat_xy, facing, cpos, w, hazards, exclude_current=True,
                            )
                        if plan is not None and plan[1] and cser not in self.corpse_nudge_blocked:
                            # Clear straight-line hull shift (e.g. sliding [Forward / [Right beside corpse)
                            target_bc, _ = plan
                            shift_dist = ocean_nav.ocean_dist(boat_xy, target_bc)
                            des_dir = ocean_nav.ocean_dir(boat_xy, target_bc)
                            nudge = boat_ctl.relative_command(facing, des_dir, leg_tiles=0.0, can_turn=False)
                            impacts_before = self._impacts
                            if not self.cfg.dry_run:
                                boat_ctl.send_cmd(self.io, nudge)
                                self.sleep(min(1.15, max(0.35, shift_dist * 0.28)))
                                boat_ctl.send_cmd(self.io, "[Stop")
                                self.sleep(0.25)
                            st_l, _ = self.io.poll()
                            _, pos_l, _, own_boat_l = self._me_and_boat(st_l)
                            boat_xy_l = (
                                (int(own_boat_l["x"]), int(own_boat_l["y"]))
                                if (own_boat_l and own_boat_l.get("x") is not None and own_boat_l.get("y") is not None)
                                else (pos_l or pos)
                            )
                            impacted = self._impacts != impacts_before   # the sink's helm watch saw an impact line
                            if not self.cfg.dry_run and (impacted or boat_xy_l == boat_xy):
                                # Direct shift was blocked -> fall back to routed approach around obstacle
                                self.corpse_nudge_blocked.add(cser)
                                self.route = []
                            elif pos_l is not None and self._deck_can_reach(boat_xy_l, int((own_boat_l or {}).get("facing") or facing), cpos, reach=2):
                                self._step_on_deck_toward(cpos, own_boat=own_boat_l, max_steps=12, allow_sidestep=True)
                                st_l, _ = self.io.poll()
                                _, pos_l, _, _ = self._me_and_boat(st_l)
                                if pos_l is not None:
                                    self._loot_nearby_corpses(st_l["world"], me, pos_l)
                                st_l, _ = self.io.poll()
                                self._organize_loot(st_l["world"], me)
                            tries = self._corpse_tries(cser)
                            self.corpse_attempts[cser] = tries
                            if cser in self.looted_corpses or tries >= 10:
                                self.looted_corpses.add(cser)
                                self.target_corpse = None
                                self.phase = self._spot_phase()
                        else:
                            if not self.route:
                                ap_c = (
                                    plan[0]
                                    if plan is not None
                                    else (self.om.spot_standoff_point(
                                        cpos, min_dist=2.5, max_dist=5.5, ideal_dist=3.5,
                                        min_clearance=1, prefer_from=boat_xy, hazards=hazards,
                                    ) or cpos)
                                )
                                if not self._corpse_leg(boat_xy, ap_c, hazards):
                                    # no route beside it and no short clear line: the corpse is left
                                    log(f"no way beside sea corpse 0x{cser:08X}: leaving it")
                                    self.looted_corpses.add(cser)
                                    self.target_corpse = None
                                    self.phase = self._spot_phase()
                                    return self.phase
                            arrived, stall_abort = self._sail_along_route(
                                boat_xy, own_boat, hazards, now, final_arrival_r=1.2,
                            )
                            if arrived or stall_abort:
                                self._stop_ship(now)
                                if arrived:
                                    self._step_on_deck_toward(cpos, own_boat=own_boat, max_steps=12, allow_sidestep=True)
                                    st_l, _ = self.io.poll()
                                    _, pos_l, _, _ = self._me_and_boat(st_l)
                                    if pos_l is not None:
                                        self._loot_nearby_corpses(st_l["world"], me, pos_l)
                                    st_l, _ = self.io.poll()
                                    self._organize_loot(st_l["world"], me)
                                tries = self._corpse_tries(cser)
                                self.corpse_attempts[cser] = tries
                                if stall_abort or cser in self.looted_corpses or tries >= 10:
                                    self.looted_corpses.add(cser)
                                    self.target_corpse = None
                                    self.phase = self._spot_phase()
                    return self.phase

        if not only_dock:
            # Names before anything counts nets or supplies (a net is special or crafted only by its name)
            st = self._name_loot(st, me, now)
            w = st["world"]
            # A pack near its weight cap is unloaded here first, as a player does it in seconds: stop, cut the
            # fish, dump to the Hold (a few items a tick). Only one still heavy afterwards is a dock's business.
            heavy = self._pack_heavy(w)
            if heavy is None and not self._unloading:
                self._heavy_unloaded_t = None
            elif ((self._unloading or self._heavy_unloaded_t is None) and must_now is None
                  and self.phase in ("sail", "fish", "to_spot")):
                self._unloading = True          # once begun, the whole pack is stowed, not just down to the margin
                self._stop_ship(now)
                self._set_intent("Unloading the pack" + (f" ({heavy})" if heavy else ""), self.phase)
                if self._organize_loot(w, me) == 0:
                    self._unloading = False
                    self._heavy_unloaded_t = self.clock()
                return self.phase

        # 3. Check bank / dock / restock triggers whenever not mid-docking
        if self.phase not in ("to_dock", "dock"):
            need_dock, must_dock, why = self._needs_bank(w, me, now)
            if not need_dock:
                self._no_dock_since, self._no_dock_retry_t = None, 0.0     # the grace is this need's, not the next's
            if need_dock:
                nets_cur = self._nets_aboard(w, me)
                urgent_dock = (must_dock or ("hold " in why) or ("backpack " in why)
                               or (nets_cur >= self.cfg.max_nets + ENROUTE_EXTRA_NET_CAP))
                # Don't yank Logan away before he can board an unlocked Castaway standing at this spot,
                # or away from an active safe-town Castaway delivery (which piggybacks Shipping Crate on arrival).
                castaway_waiting = (
                    self.cfg.rescue_castaways
                    and self.phase == "fish"
                    and self.target_spot is not None
                    and self._spawned_spot_xy == self.target_spot
                    and any(
                        not ca.aboard and ca.serial not in self.skipped_castaways
                        for ca in self._castaways(w, pos, own_ser)
                    )
                )
                castaway_crate_on_route = (
                    self.phase == "castaway"
                    and not urgent_dock
                    and self.castaway_dock is not None
                    and self.castaway_dock.get("id") not in boat_dock.LAWLESS_DOCK_IDS
                )
                # Let an active en-route Fishing Spot finish unless banking just became urgent!
                if not castaway_waiting and not castaway_crate_on_route and not (
                    self.enroute_spot_active and self.phase in ("to_spot", "fish", "loot_corpse") and not urgent_dock
                ):
                    if now < self._no_dock_retry_t:
                        self._stop_ship(now)            # waiting to ask again for a dock we can sail to
                        return self.phase
                    avoid_pts = [xy for _, xy in self.player_memory]
                    # The best-scored dock a route reaches (planned as it is asked about), never one behind land
                    connected: list[tuple[int, int]] = []

                    def can_sail_to(ap_c) -> bool:
                        if not self.om.reachable(pos, ap_c):
                            return False
                        connected.append(ap_c)
                        return self._plan_route(pos, ap_c, hazards)

                    pick = self._pick_bank_dock(pos, avoid_pts, can_sail_to)
                    if (pick is not None and (self.route_goal != pick[1] or not self.route)
                            and not can_sail_to(pick[1])):
                        pick = None
                    if pick is None:
                        if self._no_dock_since is None:
                            self._no_dock_since = now
                        if not connected or (now - self._no_dock_since) >= NO_DOCK_GRACE_S:
                            # no water leads to any dock, or none could be routed to for the whole grace
                            return self._no_dock(pos, now, why)
                        # water reaches a dock but no route was found now (hazards in the way, the search's
                        # budget): stopped, and asked again shortly, as we drift and the hazards move
                        self._stop_ship(now)
                        self._no_dock_retry_t = now + NO_DOCK_RETRY_S
                        self._set_intent(f"No route to a dock yet ({why}); holding", self.phase)
                        return self.phase
                    self._no_dock_since = None
                    self.target_dock, ap = pick
                    self.want_dock_after_crate = must_dock
                    self.enroute_fish_ok = not urgent_dock
                    self.enroute_spot_active = False
                    self.phase = "to_dock"
                    self._set_intent(f"Heading to {self.target_dock['name']} ({why})", "to_dock",
                                     target=ap, spot=self.target_dock["name"])

        # 4. Deliver Castaway aboard -> fish spots along the way, open town Dockmaster (#12655) & piggyback Shipping Crate
        if self.phase == "castaway" and self.castaway_dest is not None and not only_dock:
            dm = self.castaway_dock
            if self._castaway_arrived:
                arrived, stall_abort = True, False      # stopped at the town's dock, stowing the pack
            else:
                if (not self.want_dock_after_crate
                        and self._try_enroute_fishing_spot(w, pos, self.castaway_dest, spy, hazards, now)):
                    return self.phase
                if not self.route and not self._route_to(pos, self.castaway_dest, hazards):
                    # no way to that town's dock from here any more: the delivery is off, not sailed at blind
                    log(f"no route to {dm['name'] if dm else self.castaway_escort_town} for the castaway: delivery off")
                    if self.castaway_serial is not None:
                        self.skipped_castaways.add(self.castaway_serial)
                    self.castaway_escort_town = self.castaway_dest = self.castaway_dock = self.castaway_serial = None
                    self._stop_ship(now)
                    self.phase = "sail"
                    return self.phase
                self._set_intent(f"Delivering castaway -> {self.castaway_escort_town}", "castaway",
                                 target=self.castaway_dest, spot=dm["name"] if dm else self.castaway_escort_town)
                dm_in_view = boat_dock.find_dockmaster_mobile(w, pos, of=dm) if dm is not None else None
                at_town_dm = (dm is not None and dm_in_view is not None
                              and ocean_nav.ocean_dist(pos, (dm["x"], dm["y"])) <= self.TOWN_DOCK_R)
                arrived, stall_abort = (True, False) if at_town_dm else self._sail_along_route(
                    pos, own_boat, hazards, now,
                    final_arrival_r=DOCK_ARRIVAL_R if dm is not None else LANDING_ARRIVAL_R,
                )
            if stall_abort and not arrived and self.castaway_serial is not None:
                # given up at the helm's stall limit: planned once more (section 8), then this delivery is off,
                # so a ship that cannot move ends on patrol's stuck count, not in a delivery tried for ever
                n_stalls = self._castaway_stalls[self.castaway_serial] = (
                    self._castaway_stalls.get(self.castaway_serial, 0) + 1)
                if n_stalls >= 2:
                    log(f"stalled twice delivering castaway 0x{self.castaway_serial:08X}: delivery off")
                    self.skipped_castaways.add(self.castaway_serial)
            if arrived or stall_abort:
                self._stop_ship(now)
                if arrived and dm is None:
                    self.sleep(LANDING_WAIT_S)
                elif arrived:
                    # Wait briefly in case Guard Zone already completed escort; then open town Dockmaster (#12655)
                    if not self.cfg.dry_run:
                        # the pack goes to the Hold first, a few items a tick: the crate this stop ships leaves
                        # with all of it
                        self._castaway_arrived = True
                        if dm.get("id") not in boat_dock.LAWLESS_DOCK_IDS and self._organize_loot(w, me):
                            return self.phase
                        self.sleep(0.8)
                        self.io.poll()          # 'arrived home!' goes through the sink (_note_deaths)
                        try:
                            boat_dock.open_dockmaster(self.io, clock=self.clock, sleep=self.sleep)
                        except Exception as e:
                            log(f"castaway town dockmaster open failed: {e}")
                        self.sleep(0.4)
                        self._castaway_home(pos, own_ser)
                        st_d, _ = self.io.poll()
                        self._piggyback_shipping_crate(st_d, me, pos, dm, now)
                        # the town Dockmaster's gump we opened for the escort, when no crate closed it: left
                        # open it would be answered at the next dock, from far away
                        st_g, _ = self.io.poll()
                        if boat_dock.find_dockmaster_gump(st_g["world"]) is not None:
                            boat_dock._close_dockmaster_gump(self.io, human=self.human, clock=self.clock,
                                                             sleep=self.sleep)
                    else:
                        if self.castaway_escort_town is not None:
                            self.stats.castaways_rescued += 1
                            self._job_event("castaway_rescued", town=self.castaway_escort_town)
                        self._piggyback_shipping_crate(st, me, pos, dm, now)
                if arrived and not self.cfg.dry_run and not self._castaway_home(pos, own_ser):
                    # still aboard: on to the town's next landing (_start_castaway_delivery, section 8)
                    self._castaway_stops[self.castaway_serial] = self._castaway_stops.get(self.castaway_serial, 0) + 1
                self._castaway_arrived = False
                self.castaway_escort_town = None
                self.castaway_dest = None
                self.castaway_dock = None
                self.castaway_serial = None
                self.phase = "sail"
            return self.phase

        # 5. Navigate to Dockmaster -> fish spots along the way (if non-urgent), then Shipping Crate / Dock
        if self.phase == "to_dock" and self.target_dock is not None:
            dm = self.target_dock
            ap = self.route_goal or (dm["x"], dm["y"])
            dm_in_view = boat_dock.find_dockmaster_mobile(w, pos, of=dm)
            dm_xy = (
                (int(dm_in_view[1]["x"]), int(dm_in_view[1]["y"]))
                if (dm_in_view is not None and dm_in_view[1].get("x") is not None and dm_in_view[1].get("y") is not None)
                else (int(dm["x"]), int(dm["y"]))
            )
            # A reason to dock for good that came up on the way (hull, supplies, time, finish, the gate) ends the
            # en-route fishing and makes this stop a Dock Ship, not a crate-and-continue
            must_why = self._must_dock(w, me, now)
            if must_why is not None and (self.enroute_fish_ok or not self.want_dock_after_crate):
                log(f"docking for good at {dm['name']}: {must_why}")
                self.want_dock_after_crate = True
                self.enroute_fish_ok = False
            dm_cheb = max(abs(s_xy[0] - dm_xy[0]), abs(s_xy[1] - dm_xy[1]))
            # Outlands Dockmaster interaction range is <= 12t (14t triggers 'That dockmaster is too far away.')
            if dm_in_view is not None and dm_cheb <= 11:
                self._stop_ship(now)
                self.phase = "dock"
                return self.phase
            if self.enroute_fish_ok and self._try_enroute_fishing_spot(w, pos, ap, spy, hazards, now):
                return self.phase
            if not self.route and not self._route_to(pos, ap, hazards):
                # no way to this dock from here any more: another is picked (section 3), or the run stops there
                log(f"no route to {dm['name']} from {pos}: picking another dock")
                self.target_dock = None
                self.route_goal = None
                self._stop_ship(now)
                self.phase = "sail"
                return self.phase
            self._set_intent(f"Sailing to {dm['name']}", "to_dock", target=ap, spot=dm["name"])
            arrived, stall_abort = self._sail_along_route(pos, own_boat, hazards, now, final_arrival_r=DOCK_ARRIVAL_R)
            if stall_abort:
                if dm_in_view is not None:
                    self._stop_ship(now)
                    self.phase = "dock"
                    return self.phase
                self._juncture("stuck_at_sea", "attention", f"Stalled sailing to dock {dm['name']}", pos=list(pos))
                self.end_reason = "stalled"
                return "stopped"
            if arrived:
                if dm_in_view is not None and dm_cheb <= 12:
                    self._stop_ship(now)
                    self.phase = "dock"
                else:
                    # Approach point was still outside Dockmaster interaction range: close onto tighter water
                    tight = self.om.approach_point(dm_xy, min_clearance=1, max_radius=11, prefer_from=pos)
                    if not (tight and tight != self.route_goal and self._route_to(pos, tight, hazards)):
                        if dm_in_view is None:
                            return self._dock_without_dockmaster(dm, pos, now)
                        self._stop_ship(now)
                        self.phase = "dock"
            return self.phase

        if self.phase == "dock":
            if only_dock:
                self._stop_ship(now)            # at the dock with a captcha pending: its gumps wait for the solve
                return self.phase
            if now < self._dock_retry_t:
                return self.phase
            dock_name = self.target_dock["name"] if self.target_dock else None
            if self.cfg.dry_run:
                # where the real run unloads and docks, a dry run has nothing more to plan: it ends
                log(f"[dry-run] would send a Shipping Crate at {dock_name} and dock: ending the dry run")
                self.end_reason = "dry_run_dock"
                self._set_intent("Dry run: at the dock", "done")
                return "done"
            self._set_intent(f"Unloading at {dock_name or 'dock'}", "dock", spot=dock_name)
            if self._organize_loot(w, me):
                return self.phase               # the rest of the pack goes to the Hold on the next tick
            dm_xy = (
                (int(self.target_dock["x"]), int(self.target_dock["y"]))
                if (self.target_dock and self.target_dock.get("x") is not None and self.target_dock.get("y") is not None)
                else None
            )
            # The Shipping Crate: only with something in the Hold, counted only when it left, and never in the
            # way of a Dock Ship we have to make (a refusal or error is logged, the docking goes on)
            must_why = self._must_dock(w, me, now)
            docking = self.want_dock_after_crate or must_why is not None    # Dock Ship follows the crate at once
            crate_sent, crate_failed = False, None
            if not self._dock_crated:                   # one crate a stop
                st, _ = self.io.poll()                  # the Hold after the dump
                st = self._open_hold(st)                # an unopened Hold is not an empty one: open it first
                w = st["world"]
                # empty only when its contents are loaded and there are none; one that would not open is left to
                # the server to answer for
                hold_cnt = fs.hold_item_count(w, self.hold_serial)[0] if self._hold_loaded(w) else None
                if hold_cnt == 0:
                    log(f"the Hold is empty at {dock_name}: no Shipping Crate")
                else:
                    try:
                        res = self._dock_action_with_close_in(
                            lambda: boat_dock.send_shipping_crate(
                                self.io, keep_open=docking, clock=self.clock, sleep=self.sleep),
                            st, dm_xy, own_boat, now,
                        )
                        crate_sent = self._crate_sent(res)
                        if not crate_sent and not (res or {}).get("empty"):
                            crate_failed = self._crate_refusal(res)
                    except boat_dock.DockError as e:
                        crate_failed = str(e)
            if crate_sent:
                self._dock_crated = True
                self._crate_fails = 0
                self.stats.crates_sent += 1
                log(f"Shipping Crate sent at {dock_name} (crate {self.stats.crates_sent} of this run)")
                self._job_event("shipping_crate", pos, dock=dock_name,
                                crates=self.stats.crates_sent, special_nets=self.stats.special_nets_looted)
                # what the full Hold refused goes in now that the crate has emptied it, before the pack's
                # weight is judged (the stop's one crate has left: the dump is all the next ticks do here)
                items_now = w.get("items") or {}
                pack_now = combat.backpack(items_now, me)
                refused_here = pack_now is not None and any(
                    (items_now.get(f"0x{ser:08X}") or {}).get("container") == f"0x{pack_now:08X}"
                    for ser in self._lift_fails)
                self._crate_left(me)
                if refused_here and not docking:
                    return self.phase
            elif crate_failed is not None and "no dockmaster mobile" in crate_failed and self.target_dock is not None:
                return self._dock_without_dockmaster(self.target_dock, pos, now)
            elif crate_failed is not None:
                self._crate_fails += 1
                log(f"Shipping Crate at {dock_name} not sent ({crate_failed}); try {self._crate_fails}")
            crate_sent = self._dock_crated
            if not crate_sent and must_why is None and not self.want_dock_after_crate:
                if crate_failed is not None and self._crate_fails < CRATE_TRIES:
                    self._dock_retry_t = self.clock() + 2.0 + self.human.reaction("between")
                    return self.phase
                if self._needs_bank(w, me, now)[0]:
                    # what brought us here still holds and nothing left the ship: sailing out again would only
                    # bring us straight back
                    must_why = f"could not unload at {dock_name} ({crate_failed or 'nothing shipped'})"
                    log(f"docking for good: {must_why}")
            if crate_sent and must_why is None and not self.want_dock_after_crate:
                # a pack still at its weight cap after the dump and the crate can't be unloaded at sea
                st, _ = self.io.poll()
                w = st["world"]
                heavy = self._pack_heavy(w)
                if heavy is not None:
                    must_why = f"{heavy} after unloading"
                    log(f"docking for good: {must_why}")

            if crate_failed is not None and not crate_sent and self._crate_again():
                self._dock_retry_t = self.clock() + self.human.reaction("between")
                return self.phase

            # Dock + go home, or sail straight back out!
            if self.want_dock_after_crate or must_why is not None:
                self._dock_ship(st, dm_xy, own_boat, now)
                if self._sail_again():
                    return self.phase
                # possible staff is looked for after each step ashore too: a find ends the run there
                st, _ = self.io.poll()
                h = home_mod.for_character(s.get("name"))
                if h and self._check_staff(st["world"], me, (), self.clock()) is None:
                    st_home = self._recall_own_rune(st, h.get("rune"))
                    if self._check_staff(st_home["world"], me, (), self.clock()) is None and home_mod.at_home(
                        (st_home["world"]["self"].get("x"), st_home["world"]["self"].get("y")),
                        st_home["world"]["self"].get("map"), h
                    ):
                        self._home_unpack_and_dropoff(h)
                st, _ = self.io.poll()
                if self._check_staff(st["world"], me, (), self.clock()) is not None:
                    self.end_reason = "staff_hold"
                    return "stopped"
                _, finish = self._stop_requested(now)
                self.end_reason = (
                    "done" if (finish or self._time_up(now))
                    else "break_due" if self.wind_down == "break due"
                    else "daily_cap" if self.wind_down is not None
                    else "restock"
                )
                self._set_intent(f"Docked & home ({self.end_reason})", "done")
                return "done"
            # Crate-and-continue: zero launch cooldown!
            self._crate_fails = 0
            self.target_dock = None
            self.want_dock_after_crate = False
            self.route = []
            self.phase = "sail"
            return self.phase

        if only_dock:
            self._stop_ship(now)                # a captcha is pending and this phase is no run for a dock
            return self.phase

        # 6. Fishing an active Fishing Spot
        if self.phase == "fish":
            # The thrower's cues ("completely fished out", "must be closer", a broken net) reach it through the
            # sink whatever phase or wait they arrived in
            if self.fisher.fished_out:
                if not self._spot_done:
                    # once per spot: this block runs again after a corpse run from the fished-out spot
                    self._spot_done = True
                    self.stats.spots_fished += 1
                    if self.target_spot is not None:
                        self.recent_spots = (self.recent_spots + [self.target_spot])[-RECENT_SPOTS_MAX:]
                self._loot_nearby_corpses(w, me, pos)
                if self._loot_cut or self._organize_loot(w, me):
                    return self.phase           # the rest of the loot on the next tick
                # Before leaving a fished-out spot, sail to any remaining out-of-reach sea-monster corpse!
                far_c = self._find_distant_corpse(w, pos)
                if far_c is not None:
                    cser, cpos = far_c
                    self.target_corpse = (cser, cpos)
                    self.route, self.route_idx, self.route_goal = [], 0, None    # loot_corpse plans its approach
                    self.phase = "loot_corpse"
                    return self.phase
                # Check for any Castaway still at the spot OR already boarded mid-spot!
                if self.cfg.rescue_castaways:
                    for ca in self._castaways(w, pos, own_ser):
                        if ca.serial in self.skipped_castaways:
                            continue
                        if ca.aboard:
                            town = self._resolve_castaway_town(ca, w)
                            if town and self._start_castaway_delivery(ca, town, pos, hazards):
                                return self.phase
                            continue
                        boarded, town, st = self._try_board_castaway(ca, st, pos, own_ser, own_boat, hazards, now)
                        if boarded and town:
                            if self._start_castaway_delivery(ca, town, pos, hazards):
                                return self.phase
                        break
                self.target_spot = None
                self._spawned_spot_xy = None
                self._spot_done = False
                self.fisher.reset()
                self.phase = "sail"
                return self.phase

            # Board any Castaway waiting on the Fishing Spot raft as soon as the FIRST creature spawn has
            # been triggered & cleared — BEFORE the final throw fishes out the spot and despawns them!
            if (
                self.cfg.rescue_castaways
                and self.target_spot is not None
                and self._spawned_spot_xy == self.target_spot
            ):
                found = self._castaways(w, pos, own_ser)
                full = sum(1 for c in found if c.aboard) >= 2       # two aboard is the most a ship takes (#12656)
                for ca in found:
                    if full or ca.aboard or ca.serial in self.skipped_castaways:
                        continue
                    prev_spawned = self._spawned_spot_xy
                    boarded, town, st = self._try_board_castaway(ca, st, pos, own_ser, own_boat, hazards, now)
                    if boarded and town:
                        log(f"boarded castaway 0x{ca.serial:08X} -> {town} mid-spot (finishing spot before delivery)")
                        self.castaway_escort_town = town
                        self.castaway_serial = ca.serial
                    elif self._spawned_spot_xy == prev_spawned and ca.serial not in self.skipped_castaways:
                        tries = self.castaway_board_attempts.get(ca.serial, 0) + 1
                        self.castaway_board_attempts[ca.serial] = tries
                        if tries >= 3:
                            self.skipped_castaways.add(ca.serial)
                            log(f"skipping castaway 0x{ca.serial:08X} after {tries} failed boarding attempts")
                    return self.phase

            # Walk Logan to the closest deck edge facing the Fishing Spot once on arrival (free +4-6t reach!)
            if not self._fish_deck_positioned and self.target_spot is not None:
                self._fish_deck_positioned = True
                self._step_on_deck_toward(self.target_spot, own_boat=own_boat, max_steps=6, allow_sidestep=True, stop_dist=6)

            if self.fisher.need_closer and self.target_spot is not None:
                # "You must be closer": deck steps first, then the ship to a tighter standoff, a bounded number
                # of times per spot
                return self._close_in_on_spot(w, pos, s_xy, own_boat, hazards, now)

            # Activate Mariner's Fortune on Ship Abilities Hotbar (0x69C42589) whenever Ready before fishing.
            # The hotbar refreshes about every 3 s, so a press is given ABILITY_PRESS_GAP_S to show; one that
            # still reads Ready after ABILITY_PRESS_MAX presses is left alone for ABILITY_GIVE_UP_S, so a button
            # the server does not take never keeps the nets in the pack.
            if not self.cfg.dry_run and now >= self.last_ability_t:
                mf = fc.find_ready_ship_ability(w, "mariner's fortune")
                if mf is not None:
                    # the hotbar is re-sent every 3 s under a new serial: the press answers the one open now, not
                    # this tick's (live 20261231: a press 1.2 s after a refresh named the old serial and was dropped)
                    st_now, _ = self.io.poll()
                    mf = fc.find_ready_ship_ability(st_now["world"], "mariner's fortune")
                if mf is None:
                    self._ability_presses = 0
                elif self._ability_presses >= ABILITY_PRESS_MAX:
                    log(f"Mariner's Fortune still reads Ready after {self._ability_presses} presses: leaving it "
                        f"for {ABILITY_GIVE_UP_S:.0f} s")
                    self._ability_presses = 0
                    self.last_ability_t = now + ABILITY_GIVE_UP_S
                else:
                    mf_g, mf_btn = mf
                    self.io.send(actions.gump_reply(
                        combat._serial(mf_g["serial"]), fc.GUMP_SHIP_ABILITIES, mf_btn,
                        mf_g.get("layout") or "", mf_g.get("lines") or (),
                    ))
                    self._ability_presses += 1
                    self.last_ability_t = now + ABILITY_PRESS_GAP_S
                    log(f"activated Mariner's Fortune (button {mf_btn})")
                    return self.phase

            if self._item_used:
                return self.phase               # one item use a tick: the throw waits, uncounted
            # The server measures a throw's range from the character's tile, not the ship's origin
            dser = self.fisher.next_throw(w, s_xy, now, spot_pos=self.target_spot)
            self._set_intent(f"Fishing spot ({self.fisher.throws} throws, {self.stats.special_nets_looted} nets)",
                             "fish", target=self.target_spot)
            if dser is not None and not self.cfg.dry_run:
                self.io.send(actions.dclick(dser))
            elif dser is None and fs.find_spot_target(w, s_xy, spot_pos=self.target_spot) is None:
                if self.target_spot is not None and ocean_nav.ocean_dist(pos, self.target_spot) > 12.5:
                    # Drifted/slid out of spot-item sight range (e.g. looting a corpse) -> sail back first
                    ap_back = self._spot_standoff_goal(pos, self.target_spot, hazards)
                    if self._plan_route(pos, ap_back, hazards):
                        self.phase = "to_spot"
                        return self.phase
                if self.target_spot is not None and fs.find_spot_target(
                    w, s_xy, max_range=SPOT_SIGHT_R, spot_pos=self.target_spot,
                ) is not None:
                    # its props are in view, only beyond his reach from this tile: not fished out
                    return self._close_in_on_spot(w, pos, s_xy, own_boat, hazards, now)
                if self.fisher.throws > 0:
                    # Spot items vanished -> treated as fished out (handled on very next tick via self.fisher.fished_out)
                    self.fisher.fished_out = True
                elif (now - self.fish_entered_t) >= 6.0:
                    # Arrived at a spot with no clickable water prop (already fished out or out of range)
                    if self.target_spot is not None:
                        self.recent_spots = (self.recent_spots + [self.target_spot])[-RECENT_SPOTS_MAX:]
                    self.target_spot = None
                    self.fisher.reset()
                    self.phase = "sail"
            return self.phase

        # 6b. Opportunistic Shipping Crate whenever passing within interaction range of a friendly (non-lawless) Dockmaster
        if self.phase in ("sail", "to_spot"):
            near_dm = boat_dock.is_friendly_dockmaster_nearby(
                w, pos, mem_con=self.mem.con if self.mem else None, max_dist=11.0, exclude_lawless=True,
            )
            if near_dm is not None and (now - self.last_opportunistic_crate_t.get(near_dm["id"], -1e9)) >= 60.0:
                hold_cnt = self._hold_count(w)[0] if self.hold_serial is not None else 0
                nets_now = self._nets_aboard(w, me)
                if nets_now >= 1 or hold_cnt >= 20:
                    self._stop_ship(now)
                    if self._piggyback_shipping_crate(st, me, pos, near_dm, now) is None:
                        return self.phase       # stopped here until the pack is in the Hold

        # 7. Sailing to locked Fishing Spot (also adopt a newly locked closer Fishing Spot arrow if we switched)
        if self.phase == "to_spot" and self.target_spot is not None:
            closing = self._closing_in
            arrow = (w.get("tracking") or {}).get("arrow")
            if not closing and arrow and "fishing spot" in (arrow.get("text") or "").lower():
                ax, ay = int(arrow["x"]), int(arrow["y"])
                if (
                    ocean_nav.ocean_dist((ax, ay), self.target_spot) > 16.0
                    and ocean_nav.ocean_dist(pos, (ax, ay)) + 25.0 < ocean_nav.ocean_dist(pos, self.target_spot)
                    and not any(ocean_nav.ocean_dist((ax, ay), prev) <= 24.0 for prev in self.recent_spots)
                    and not self._near_player_hazard((ax, ay), hazards)
                ):
                    ap = self._spot_standoff_goal(pos, (ax, ay), hazards)
                    if self._plan_route(pos, ap, hazards):
                        self.target_spot = (ax, ay)
                        self.last_replan_t = now
                    else:
                        self._unreachable_spot((ax, ay))
            if not self.route and not closing:
                # a plan that failed or a route dropped on the way (gate hold, NPC escape): plan again; a spot
                # no route reaches is given up, not sailed at in a straight line
                ap = self._spot_standoff_goal(pos, self.target_spot, hazards)
                if not self._plan_route(pos, ap, hazards):
                    log(f"no route to Fishing Spot {self.target_spot}: leaving it")
                    self._abandon_spot()
                    return self.phase
            self._set_intent(f"Sailing to Fishing Spot {self.target_spot[0]},{self.target_spot[1]}",
                             "to_spot", target=self.target_spot)
            arrived, stall_abort = self._sail_along_route(
                pos, own_boat, hazards, now, final_arrival_r=CLOSE_IN_ARRIVAL_R if closing else 4.0,
            )
            if stall_abort:
                self.helm.reset()
                self._abandon_spot()
                return self.phase
            if closing:
                # A close-in hands back to `fish` only once the ship has moved onto its tighter standoff, stalled
                # trying, or run out of time. The thrower keeps its count and the refusals stay counted
                # (_close_in_on_spot), so the same spot can't bounce us between the two phases.
                if (arrived or not self.route or self.helm.stall_count >= 1
                        or (now - self._close_in_t) >= CLOSE_IN_MAX_S):
                    self._stop_ship(now)
                    self.helm.stall_count = 0
                    self._closing_in = False
                    self.route, self.route_idx = [], 0
                    self.fisher.need_closer = False
                    self._fish_deck_positioned = False
                    self.phase = "fish"
                return self.phase
            # Stop and fish as soon as we're at the standoff tile OR comfortably within 9.5t with a prop the
            # character can reach from his tile
            if arrived or self._can_fish_here(w, pos, s_xy):
                self._stop_ship(now)
                self.helm.stall_count = 0
                self.fisher.reset()
                self._spot_done = False
                self.fish_entered_t = now
                self._fish_deck_positioned = False
                self.phase = "fish"
            return self.phase

        # 8. SailSearch: deliver any Castaway already aboard (e.g. after restart or 2nd castaway),
        #    else lock a Fishing Spot from Spyglass or patrol fresh ocean
        self.phase = "sail"
        self.enroute_spot_active = False
        if self.cfg.rescue_castaways:
            for ca in self._castaways(w, pos, own_ser):
                if not ca.aboard or ca.serial in self.skipped_castaways:
                    continue
                town = self._resolve_castaway_town(ca, w)
                if town and self._start_castaway_delivery(ca, town, pos, hazards):
                    return self.phase
        # Check if a Spyglass tracking arrow just locked an exact Fishing Spot
        arrow = (w.get("tracking") or {}).get("arrow")
        if arrow and "fishing spot" in (arrow.get("text") or "").lower():
            ax, ay = int(arrow["x"]), int(arrow["y"])
            if (
                not any(ocean_nav.ocean_dist((ax, ay), prev) <= 24.0 for prev in self.recent_spots)
                and not self._near_player_hazard((ax, ay), hazards)
            ):
                ap = self._spot_standoff_goal(pos, (ax, ay), hazards)
                if self._plan_route(pos, ap, hazards):
                    self.target_spot = (ax, ay)
                    self.phase = "to_spot"
                    return self.phase
                self._unreachable_spot((ax, ay))

        # The Spyglass is kept open with Continuous Search on by the upkeep of every at-sea tick
        # (_ship_ui_upkeep); the Track button is ours only while it is
        if spy is not None and spy.continuous:
            # Pick closest safe Fishing Spot and click track button (100+i) after a humanized reaction delay
            if (now - self.last_track_click_t) >= 2.5:
                sc = w.get("spyglass_scan")
                origin = (sc["x"], sc["y"]) if (sc and sc.get("x") is not None) else pos
                spot_row = self._pick_spot(spy, origin, recent_spots=self.recent_spots, ship_hazards=hazards)
                if spot_row is not None:
                    spy_g = fs.find_spyglass_gump(w)
                    if spy_g and self._humanized_spyglass_click(spy, spy_g, spot_row.track_button, now):
                        self.last_track_click_t = now
                        self._set_intent(f"Tracking Fishing Spot ({spot_row.distance}t {spot_row.direction})", "sail")
                        return self.phase
                else:
                    self._spy_pending = None

        # No Fishing Spot on Spyglass -> patrol fresh open ocean
        if not self.route:
            self.visited_patrol = (self.visited_patrol + [pos])[-VISITED_PATROL_MAX:]
            pwp = self._patrol_to(pos, hazards)
            if pwp is not None and not self._plan_route(pos, pwp, hazards):
                # counted as visited, so the next pick is another waypoint
                self.visited_patrol = (self.visited_patrol + [pwp])[-VISITED_PATROL_MAX:]
            self._leg_from = pos
        self._set_intent("Patrolling ocean for Fishing Spots", "sail", target=self.route_goal)
        if not self.route:
            self._stop_ship(now)        # nowhere planned: don't run on under the last phase's helm command
            return self.phase
        if self._leg_from is None:
            self._leg_from = pos        # a route another phase left us: its patrol leg starts here
        arrived, stall_abort = self._sail_along_route(pos, own_boat, hazards, now, final_arrival_r=18.0)
        if arrived or stall_abort:
            # a leg aborted at the helm's stall limit with the ship where the leg began is a dead leg; a ship
            # that can neither move nor turn makes nothing but those, and says so instead of trying for ever
            # (never in a dry run: its ship lies still unless someone else sails it)
            moved = ocean_nav.ocean_dist(pos, self._leg_from) >= DEAD_LEG_MOVE
            dead = stall_abort and not moved and not self.cfg.dry_run
            self._dead_legs = self._dead_legs + 1 if dead else 0
            self._dead_leg_at = pos if dead else None
            self._leg_from = None
            self.route = []
            self.helm.reset()
            if self._dead_legs >= DEAD_LEGS_MAX:
                return self._stuck(pos, now, f"{self._dead_legs} patrol legs in a row given up without the ship moving")
        return self.phase

    # ------------------------------------------------------------ full run loop
    def _stop_after_abort(self) -> None:
        """[Stop after an abort, when it can still be sent and there is a helm to stop. Never a second Abort out
        of run()'s handler, nothing into a closed gate (Link.act waits out a pause or a break there, and a kill or
        a spent budget refuses it), and no `[Stop` said on land after a failed launch."""
        if self.cfg.dry_run:
            return
        # the gate and whether we are aboard, read afresh; as last seen when the state can't be read any more
        blocked, aboard = self._gate_blocked_last, self._aboard_last
        try:
            st, _ = self.io.poll()
            blocked = bool((st.get("gate") or {}).get("blocked"))
            aboard = self._me_and_boat(st)[3] is not None
        except (Abort, OSError) as e:
            log(f"no state after the abort ({e}): going by the last one read")
        if blocked:
            log("agent gate closed: the ship's helm is left as it is")
            return
        if not aboard:
            return
        # said whatever the helm believes: a raw nudge ([Left, [Right, [Forward) goes around the helm, so its
        # latched "[Stop" is no proof the ship is stopped
        try:
            self.helm.reset()
            boat_ctl.send_cmd(self.io, "[Stop")
        except (Abort, OSError) as e:
            log(f"could not stop the ship after the abort: {e}")

    def run(self) -> dict:
        t0 = self.wall()
        try:
            st, evs = self.io.poll()
            st = self._ensure_launched(st)
            if self.cfg.dry_run and self._me_and_boat(st)[3] is None:
                # a dry run sends no launch: ashore there is no ship to plan for, and nothing would ever change
                log("[dry-run] not aboard a ship: nothing to plan at sea; ending")
                self.end_reason = "dry_run_ashore"
            else:
                self.phase = "sail"
                self.io.at_sea = lambda: self.phase != "dock"      # dock: its steps and the home's wait a pause out
                try:
                    while True:
                        now = self.clock()
                        self.io.arm_gate()
                        try:
                            res = self.step_once(st, evs, now)
                        except GatePaused:
                            log("agent gate paused: the action it refused is dropped; sending nothing until it reopens")
                            self._gate_held = "paused"
                            res = self.phase
                        if res in ("done", "stopped"):
                            break
                        self.sleep(TICK_S)
                        # (nothing is sent between two ticks: a pause read here is the next one's to hold for. Live 2027-01-02
                        # 12:10:30 it ended the run, and the next, as the user took the helm from a player ship)
                        self.io.arm_gate(False)
                        st, evs = self.io.poll()
                finally:
                    self.io.at_sea = lambda: False
                    self.io.arm_gate()
        except EndAshore as e:
            self.end_reason = e.reason
            self._set_intent(f"Not launching ({e.reason.replace('_', ' ')}): {e}", "stopped")
        except (Abort, boat_dock.DockError, OSError) as e:
            # OSError: the state or control port failed (a TimeoutError out of a poll). The ship is stopped if
            # it still can be, and the run is recorded as aborted, not as done.
            self.end_reason = f"abort: {str(e) or type(e).__name__}"
            log(f"fishing loop aborted: {self.end_reason[7:]}")
            self._stop_after_abort()
            try:
                self._set_intent(f"Stopped: {self.end_reason[7:]}", "stopped")
            except OSError:
                pass
        except KeyboardInterrupt:
            # `ctl stop` / Ctrl-C: the run was stopped, it did not fail
            self.end_reason = "stopped"
            log("fishing loop interrupted (stop)")
            self._stop_after_abort()
            self._set_intent("Stopped", "stopped")
        finally:
            t1 = self.wall()
            summary = {
                "t_start": t0,
                "t_end": t1,
                "ship": self.cfg.ship_name,
                "launch_dock": self.cfg.launch_dock,
                "end_reason": self.end_reason,
                "duration_s": round(t1 - t0, 1),
                **self.stats.tally(),
                "net_breaks": self.stats.net_breaks,
                "stalls": self.stats.stalls,
                "exotic_cut": self.stats.exotic_cut,
            }
            if self.mem is not None:
                self.mem.episode("fishing", summary)
        return summary


def main(argv=None, runner=FishingLoop):
    p = argparse.ArgumentParser(description="Automated Outlands ocean ship fishing runner (docs/FISHING_LOOP.md)")
    p.add_argument("--dock", default="dtf", help="Launch dockmaster (default: dtf; or any friendly/DTF-tome dockmaster)")
    p.add_argument("--ship", default=DEFAULT_SHIP_NAME, help="Ship name in Dockmaster menu (default: Prom Night)")
    p.add_argument("--max-nets", type=int, default=DEFAULT_MAX_NETS, help="Special Fishing Nets before Shipping Crate")
    p.add_argument("--hold-cap", type=int, default=DEFAULT_HOLD_CAP, help="Ship's Hold item count before Shipping Crate")
    p.add_argument("--max-spots", type=int, default=0, help="Stop after fishing this many spots (0 = unlimited)")
    p.add_argument("--max-min", type=float, default=0.0, help="Stop after this many minutes (0 = unlimited)")
    p.add_argument("--max-crates", type=int, default=0, help="Stop after sending this many Shipping Crates (0 = unlimited)")
    p.add_argument("--no-cut-exotic", action="store_true", help="Keep aquarium/exotic fish whole instead of cutting")
    p.add_argument("--no-castaways", action="store_true", help="Skip Castaway rescues")
    p.add_argument("--dry-run", action="store_true", help="Read state and plan routes without sending C2S packets")
    p.add_argument("--char", default=os.environ.get("UO_CHAR"), help="Character name or serial")
    p.add_argument("--memory", "--db", dest="db", default=DEFAULT_DB, help="Harness memory SQLite path")
    p.add_argument("--control-port", type=int, default=25941)
    p.add_argument("--state-port", type=int, default=25942)
    args = p.parse_args(argv)

    cfg = FishingConfig(
        ship_name=args.ship,
        launch_dock=args.dock,
        max_nets=args.max_nets,
        hold_cap=args.hold_cap,
        max_spots=args.max_spots,
        max_min=args.max_min,
        max_crates=args.max_crates,
        cut_exotic=not args.no_cut_exotic,
        rescue_castaways=not args.no_castaways,
        dry_run=args.dry_run,
    )
    om = ocean_nav.OceanMap.load()
    link = Link(args.control_port, args.state_port, char=args.char)
    mem = Memory(args.db)
    try:
        io = escape_mod.LinkIO(link)
        st, _ = io.poll()
        me_ser = (st.get("world") or {}).get("self", {}).get("serial")
        if me_ser:
            mem.char_serial = serial_of(me_ser)
        loop = runner(io, om, cfg, mem=mem, intent_fn=link.intent)
        res = loop.run()
        log(f"fishing finished: {res}")
        return exit_code(res.get("end_reason"))
    finally:
        mem.close()


def exit_code(end_reason: str | None) -> int:
    """The process exit code for a run's end reason: 1, after an 'ABORTED: ...' line (task_wrap.summary_line picks
    it up and post_end posts task_failed), for an abort, a death, a stall or a lost ship; else 0 (task_done)."""
    reason = str(end_reason or "")
    if reason.startswith("abort:"):
        log(f"ABORTED: {reason[len('abort:'):].strip()}")
        return 1
    if reason in FAILED_END_REASONS:
        log(f"ABORTED: {reason}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
