"""The new ocean fishing runner (docs/FISHING_AI.md), its first version: it sees, avoids and sails its own way.

What it works with is the legacy runner's (loop_fishing.FishingLoop: gate, captcha, staff, sustain, repairs, fights,
loot, Castaways, docks). Its own here:

- the sea wraps north and south too: a way or an escape may lead over the north seam, and no spot, patrol leg or stop is
  picked south of `ocean_nav.SOUTH_Y`; a ship that finds herself there sails back first (`ocean_nav.OceanMap.ways_home`);
- who is where comes from `ocean_belief.OceanBelief`, pinned by search after search, not from one row's compass word;
- only a player ship the belief calls dangerous is fled from, and no fisherman ship is kept clear of;
- a Fishing Spot beside a hostile ship is fished from its far side, out of that ship's reach, or left alone;
- an NPC ship coming for us is run from before it fires, out of its leash, and never into a pocket;
- a player ship after us is outrun where there is water to do it in, else it runs for the dock with the least fire on
  the way and is docked there (`ocean_fields`); at the guild house or under town guards Logan waits ashore till she is
  gone and launches again, once a voyage;
- which spot is fished next, and when what is aboard is worth a way to a dock, is weighed in gold (`fishing_brain`);
- every throw is stored with the spot skill it was made with (`fisher`), and what each part of the ocean showed
  (`fishing_opt`), which later voyages' searches go by;
- with --lure, an NPC ship on the only spot known is drawn off it (`ocean_lure`; never tried at sea);
- the helm is `ocean_pilot.Pilot`.
"""
from __future__ import annotations

import math
import random
import re
import sqlite3
import sys
from collections import deque
from dataclasses import replace

import numpy as np

import actions
import alerts
import aspects
import boat_ctl
import boat_dock
import castaways
import combat
import dockmasters as dockmasters_mod
import fishing_brain as brain
import fisher
import fishing_combat as fc
import fishing_opt
import fishing_spot as fs
import hull
import loop_fishing as lf
import ocean_nav
from agent_link import WalkFailed, containers_to_open
from loop_fishing import FishingLoop, log
from ocean_belief import SPEED_TPS, OceanBelief, Threat, hull_class
from ocean_fields import GUN_R, SLOWER, Chaser, Escape, Waters, chase_tps
from ocean_lure import Lure
from ocean_nav import Hazard, far_side, ocean_cheb, ocean_dist, ocean_offset
from ocean_pilot import HAND_MIN_S, OPEN_TILES, Foe, Pilot, time_to

ENGAGE_R = 24                     # an NPC ship goes for us from here on, and lets go beyond LEASH_R (docs/NOTES.md)
LEASH_R = 28
CLEAR_R = LEASH_R + 2             # a dodge ends with every hostile ship this far off
KEEP_R = 26                       # a spot is fished from no nearer a hostile ship than this
RING_R = 37.0                     # a route keeps about this far from a hostile ship: its reach is a square (Chebyshev),
                                  # with corners 34 tiles off
SPOT_RING_W, SPOT_RING_TILES = 60.0, 60
SURE_TILES = 4.0
SHORT_COST_S = 2.0                # a tile nearer a hostile ship than we'd like costs a berth this
PINNED_TILES = 10.0               # a track with its cloud within this is a place to reckon with, above it a region
HOUSE_R = 5.0                     # the router keeps this clear of every 4th tile of a house in the water, as of a spot's props
HULL_R, SLIM_HULL_R = 11.0, 5.0   # another ship's hull as the router sees it, and where that leaves no way
RING_W = 10.0                     # what a 4-tile step costs more in the middle of it, a quarter of that at its rim
REGION_W = 5.0
WATCH_R = 70.0                    # a player ship that is no danger so far is given this much room
SPOT_NEAR, SPOT_FAR = 8, 12       # how far from a spot's middle our ship lies: clear of the props whichever way it lies,
                                  # and its rail within a 12-tile throw of them
SPOT_ARRIVAL_R = 2.0
LIE_TO_S = 4.0                    # from one spot to the next: a turn, and coming to lie where it is fished from
DOCK_ARRIVAL_R = 2.0              # the berth is up to 11 tiles from the Dockmaster, who answers within 12
DELIVERY_TRIES = 2                # a castaway who stays aboard at his own dock this often is not for it
EMPTY_MAX = 3                     # a spot we lay at this often with nothing to throw at is left
ROUTE_RISK_S = 5.0                # a way to a spot that spends longer than this in a hostile ship's reach is none
AI_EVERY_S = 1.0
TERMITE_S = 6.0                   # Hull lost this soon after a termite was about is its work: the hotbar that shows the
                                  # Hull comes every 3 s, and the termite may be dead by then
PASS_COST_S = 1.5                 # a second in reach, in seconds of sailing
REPOSE_MAX = 2                    # a spot is moved round this often for ships that come near, then left
PATROL_DISTS = (90, 180, 280, 400)
BOSS_RE = re.compile(r"^\[(?:mini )?boss\]$", re.I)     # what the server says over one as it comes into view, with its name
BOSS_R, BOSS_S = 60.0, 1200.0     # no spot this near where one was last seen, for this long: it comes after the ship, at 3-4 tiles a
                                  # second (The Insatiable Maw, 2027-01-02 03:58:30-03:58:42)
EMERGED_S, EMERGED_R = 1.5, 14     # a net's monsters are first seen within half a second of the game's line and 13 tiles (157 of 157)
NEARER_S, NEARER_SHARE = 5.0, 0.5    # a spot on the way to a dock or a town leaves at least this much less of it, and as much of the
                                  # sailing to it as this is way made good
NO_LEG_S = 20.0                  # with no patrol leg to sail for this long the Seer is told
PATROL_START_S = 15.0             # a leg costs this on top of its sailing: a turn, and the searches that see it
ESCAPE_DISTS = (40, 56, 76, 110, 160)
ESCAPE_TRIES = 6
DODGE_KEEP_S, DODGE_SAME_R = 5.0, 40.0    # another way out has to be this much quicker than one to about where we are bound
DODGE_FAR_S = 5.5                 # and one over the north seam this much quicker than one on our side (ocean_nav.SEAM_COST)
UNFISHED_COST = 1.0               # a cell of the far side costs a route twice one of ours while there is still fishing to do: on our
                                  # side the way to a town or a dock is fished as it goes (simulated voyage 3017: 6 spots in 520 s on
                                  # the way to Cambria, as many as ever), there it is not. In haste ocean_nav.FAR_COST
BERTH_R, BERTH_W = 20.0, 30.0     # an escape gives each hostile hull this wide a berth where there is room
ESCAPE_PLAN_S = 3.0
ESCAPE_RETRY_S = 1.0              # with no way out found it is looked for again this soon: a plan takes up to 0.4 s
SQUEEZE_AHEAD, SQUEEZE_TILES, SQUEEZE_R = 40, 12, 14
CROWD_R = 36
TURNBACK_MAX, TURNBACK_S = 4, 150.0       # turned back this often in this time, it is not drawn off: past it then
BOXED_CALL_S = 20.0
BOXED_TILES, BOXED_S = 5, 12.0    # a dodge that gets no farther than this in this time
ATTACK_AGAIN_S = 3.5, 7.5          # he attacks a monster again once no swing at it was seen for this long (a swing takes 2.6 s).
                                  # The user did so with 19 of 114; every 2.58 s it was a clock's (live 2027-01-01)
ASPECT_CORE, ASPECT_DISTILLATION = 0x0F91, 0x4516
ERRANDS_RESUMED_MAX = 2                 # a ship that keeps coming back is not to draw a voyage's end out
LANDING_PAST = 5                        # tiles past the line he went home at, for the ship stops up to 3 short of where it is sent
# Water by the map that the server lets no ship over: (x, y, its tiles from there). Anchor's Rest: over the undersea passage between
# the two buildings west of the bay (live 2027-01-01 21:23:44-21:24:32: each of 9 rows refused with the bow at 3720).
SERVER_WALLS = ((3720, 597, frozenset((dx, dy) for dx in (-2, -1, 0) for dy in range(-13, 9))),)
CLOSE_QUARTERS = 20.0                   # a player ship after us this near: ocean_pilot.INERTIA
SARGASSO_R = 12.0                       # tiles from ship to ship it reaches (live 2027-01-01 22:30:47, at 12)
SEAWEED = 0xB8AB                        # a patch of it, as the server shows it
STOW_CLEAR, STOW_FOES, STOW_LEFT = 16, 45.0, 24      # loot goes to the Hold under way with this much water round us, no hostile ship
                                        # nearer, and farther than this to go: an item takes the helm's eyes off it for a second
STUCK_S, STUCK_TILES = 6.0, 3         # under way for this long and no farther than this: she is stuck
MAYDAY_EVERY_S = 15.0
COMPASS = ("north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest")
LEVEL_DUE = "levelling the"              # the docking's reason when one is to be raised at home
ASPECT_CLEAR_R = 45.0
HAND_JITTER_S = 0.12              # no steering command goes out on the loop's tick itself
TILE_S = 0.172                    # our ship's seconds a tile, bow on (docs/NOTES.md)
FIGHT_THROW_HITS = 0.85           # nets are thrown through a fight with Logan's hits and the Hull no lower than this (at
                                  # 0.7 as many throws in 100 voyages, more hits lost, and more went home for potions)
FIGHT_THROW_MOBS = 1              # and no more monsters up than this
FLEE_PLAN_S = 6.0                 # a flight is planned again with every search, which comes this often
STILL_HUNTED_R, STILL_HUNTED_S = 80.0, 60.0     # a ship that was after us is after us yet, this near and this soon after
HOME_S = 20.0                     # a Shipping Crate's stop at a dock: lying to, the pack into the Hold, the gumps
BANK_EVERY_S = 5.0
KEEP_LOG_S = 300.0                # the voyage's throws and sectors are stored this often, and at its end
STEP_KNOWN_S = 30.0               # how fast she went in view is believed this long
SEARCH_S = 6.0                    # a player ship's place is up to this old: she has come on meanwhile
WAY_LEGS = 2                      # so many points of a flight's way are routed to one by one: 160 tiles, more than is sailed
                                  # before it is planned again
LEAD_SPARE_S = 1.0                # the router's own way is as good when it keeps the lead to within this
LAST_HULL = 0.05                  # under her guns at the dock with less Hull than this the ship is docked without the two seconds
                                  # of a crate first: what the Hold carries is gone then (docking empties it), as with her sunk
ENTER_GUARDS, LEAVE_GUARDS = 500112, 500113     # "You are now under the protection of the town guards." and out of it
GUARDS_R = 20                     # that notice counts no farther than this from where it came: of crossings back out some go
                                  # untold (docs/NOTES.md "Guard zone notices"). Prevalia South's comes 17 tiles before its dock
GUARDS_WAIT_S = 2.0               # it comes with the docking, in the same second
GUILD_DOCK = "allied_dtf_gh"
GUARDED_DOCK_IDS = frozenset({GUILD_DOCK, "pub_shelter_island", "pub_prevalia_south", "pub_terran"})
_SALVAGE_ADDED_RE = re.compile(r"^(\d+)\s+(crew contracts?|ship upgrades?)\s+added to pending salvage\.?$", re.I)
ASHORE_S, ASHORE_CLEAR_S = 180.0, 30.0    # ashore at least this long, and no player ship in view for the last of it: a launch is
                                  # refused for 60 s, and the Spyglass is of no use on land
ASHORE_MAX_S = 600.0
SECOND_LEG_S = 600.0              # less of the voyage than this left is not worth launching for
HURT_ASHORE = 0.1                 # Logan hurt by this much of his hits while he waits goes home
MEND_HULL, MEND_MAX_S = 60.0, 240.0       # she leaves the dock with no less Hull than this (docking repairs nothing)
WAIT_R, WAIT_MAX_S = 30.0, 180.0  # a slow ship that cannot be nearer than this yet may pass by: we lie at the dock and see,
                                  # this long. From here she needs 3 s to her guns, and a ship that has lain still is docked
                                  # in two
WORTH_A_CRATE = 20                # things in the Hold, or a single special net, that a Shipping Crate is sent for in passing
KEEP_LOG_WAIT_MS = 200            # another process writing to the store is waited for no longer under way: nothing steers meanwhile
HUNT_S, HUNT_GAP_S = 35.0, 10.0   # a flight this long was from a ship that hunts us: a passer-by's ended within 30 s (34 flights
                                  # in the simulator), a hunter's went on for 41 and more, all but one. A gap under the second: the same
HUNTED_REPAIR = "line"            # which gauge a chase's repair goes to: "line" (brain.repair_first; user 2027-01-01), "sails"
                                  # (the Hull only below HULL_LOW), "today" (the base's order: the Hull first below 85 %)
HULL_LOW = 45.0
RECOVER_HULL_AT, RECOVER_SAILS_AT, RECOVER_GUNS_AT = 60.0, 55.0, 55.0   # damaged past these: cruise clear water till mended
FALLS_S = 30.0                    # how fast a gauge falls is read over this long
DOCKING_S = 10.0                  # lying still till a ship in combat is docked (know 11892)
OPEN_NEED_S = 60.0                # a chase with no dock to end it lasts this much longer, as far as repairs go
LURE = False                      # draw an NPC ship off a spot (--lure)
HARBOUR_IN_R = 30                 # this near its dock a flight is a docking like any other


class _Thrower(fs.SpotFisher):
    """The base's, telling `thrown` the tile of each prop a net goes to."""

    def __init__(self, thrown):
        super().__init__()
        self._thrown = thrown

    def next_throw(self, world, *a, **kw):
        prop = super().next_throw(world, *a, **kw)
        if prop is not None:
            it = world["items"][f"0x{prop:08X}"]
            self._thrown((it["x"], it["y"]))
        return prop


class OceanLoop(FishingLoop):
    NETS_ASKED = False                # --max-nets was given: that number goes to a dock, whatever it is worth
    TOWN_DOCK_R = 9.0                 # (a straight line; he answers within 12 tiles of Logan, and Logan may stand 4 off)

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._say_intent, self._said, self._ai_t = self._intent_fn, None, -math.inf
        if self._say_intent is not None:
            self._intent_fn = self._with_ai
        self.helm = Pilot()
        self.belief = OceanBelief(self.om)
        self._water = self.om                    # the map for any ship; self.om becomes the one for our hull (_room)
        self._hull_multi: int | None = None
        self._own_ser: int | None = None
        self.foes: list[Foe] = []                # hostile NPC ships whose place is known
        self.threats: list[Threat] = []
        self._turned_hostile: set[str] = set()   # crews taken for passive that have fired on us this run
        self._hull_pct: float | None = None
        self._gauges: dict[str, float] = {}      # Hull, Sails and Guns in percent, as last read
        self._falls: list[tuple[float, str, float]] = []        # (when, which, points lost), the last FALLS_S
        self._recovering = False                 # holding off new Fishing Spots while heavy ship damage is mended
        self._termite_t = -math.inf              # when a termite was last in view
        self._held = False                       # a captcha holds the ship this tick: nothing but an escape sails it
        self._dodging = False
        self._dodge_goal: tuple[int, int] | None = None
        self._dodge_plan_t = -math.inf
        self._boxed_told = False
        self._turnbacks: list[float] = []        # when we turned back from narrows with a ship in them
        self._press_on_until = -math.inf
        self._box: tuple[tuple[int, int], float] | None = None          # (where a dodge got no farther, since when)
        self._reposed: tuple[tuple[int, int] | None, int] = (None, 0)   # (spot, times moved round it)
        self._places = castaways.Places(self.mem.con if self.mem is not None else None)
        self._stops_tried: dict[int, list] = {}         # castaway -> the places (and his docks, None) that did not bring him home
        self._stop_made: dict[int, tuple] = {}          # castaway -> (the place he is taken to, his stops made before)
        self._deliveries: dict[int, int] = {}    # castaway -> deliveries begun with his dock already beside us
        self._spot_goal: tuple[int, int] | None = None                  # where we lie to fish target_spot
        self._empty: tuple[tuple[int, int] | None, int] = (None, 0)     # (spot, times we lay there with nothing in reach)
        self._houses: dict[str, tuple[int, int, frozenset]] = {f"wall {i}": wall for i, wall in enumerate(SERVER_WALLS)}        # houses seen that stand in the water
        self._boss_ids: dict[str, str] = {}      # mobile -> its name, of the bosses that came into view
        self._bosses: dict[str, tuple[int, int, float]] = {}        # a boss of the sea -> where and when it was last seen
        self._emerged: deque[float] = deque(maxlen=8)        # when a throw last brought something up
        self._met: dict[str, tuple[float, float, bool]] = {}    # mobile -> (the look before, the first look at it, near him then)
        self._looked_t = -math.inf
        self._no_leg_t: float | None = None      # since when no patrol leg was to be had
        self._waters: Waters | None = None
        self._berths: list[tuple[dict, tuple[int, int]]] = []
        self._flight: Escape | None = None       # the way out we are on, from a player ship
        self._flight_t = -math.inf               # when it was planned
        self._hunters: dict[int, float] = {}     # track id -> when it was last after us
        self._hunted_t = -math.inf               # when any ship was
        self._wait: tuple[dict, float] | None = None    # (the dock we lie at till a slow ship is gone, since when)
        self._guards_at: tuple[int, int] | None = None  # where the town guards' protection began, while we are in it
        self._errand: int | None = None          # the castaway taken to his town's guard zone as the voyage's last thing
        self._docking_for_good = False           # by the last look at it: no more fishing on the way
        self._errands_resumed = 0                # times a chase was over and he was still to be taken there
        self._chaser_d = math.inf                # how near the nearest player ship after us is
        self._stowing = False                   # the Hold is being filled under way: no stop for it, and no walk
        self._ability_t = -math.inf              # no press of the ship's abilities before this
        self._underway: tuple | None = None      # (where, since, till) she has been meant to sail and got nowhere
        self._mayday_t: float | None = None      # when the user was last called for a stuck ship with a player about
        self._attack_again_s = ATTACK_AGAIN_S[0]
        self._aspects_left: set[str] = set()     # not to be tried again this run
        self._aspect_full: str | None = None     # the worn aspect whose level has all its XP, till it is raised
        self._level_due: str | None = None       # the one to raise at home, where the cores and distillations are
        self._relaunched = False                 # this voyage has been ashore from a player ship once
        self._guarded_docks: set[str] = set(GUARDED_DOCK_IDS)
        self._pending_contracts = 0
        self._pending_upgrades = 0
        self._tng_planned = False                # bound for a guarded dock to lock in Pending Salvage and relaunch
        self._mend_t: float | None = None        # launched again with a broken Hull: at the dock to repair, since when
        self._steps: dict[int, tuple[float, float]] = {}        # track id -> (the fastest it went in view, when)
        self._said_t = -math.inf                 # when the last steering command went out
        self._tile_s = TILE_S                    # our seconds a tile, bow on: damaged Sails slow the ship
        self._chaser_name = ""
        self._lure: Lure | None = None
        self._lured: tuple[int, int] | None = None      # the last spot it was thought of for
        if not self.NETS_ASKED and self.cfg.max_nets == lf.DEFAULT_MAX_NETS:
            self.cfg = replace(self.cfg, max_nets=10_000)       # no number of nets asked for: what they are worth decides
        self._bank: dict = {}                    # what is aboard against what makes a dock worth the way, as of `_bank_t`
        self._bank_t = -math.inf
        self._tour: list[tuple[int, int]] = []   # the spots to fish next, in order
        self._options: list[dict] = []           # what was weighed for it, best first
        self._angler = fisher.FisherProfile()
        self._throw_watch = fisher.ThrowWatch(self._angler)
        self.fisher = _Thrower(self._throw_watch.at)
        self._throws: list[fisher.Throw] = []    # not stored yet
        self._sectors = fishing_opt.SectorWatch(self._water)
        self._voyage, self._kept_t = f"voyage-{self.wall():.0f}", self.clock()
        self._rate = brain.RATE
        known = {}
        if self.mem is not None:
            try:
                now_wall = self.wall()
                known = fishing_opt.sectors(self.mem.con, now_wall)
                self._rate = fishing_opt.live_rate(self.mem.con, now_wall)
                self._angler.recall(self.mem.con, self.mem.char_serial)
            except sqlite3.Error as e:
                log(f"the ocean's record can't be read, searching as if there were none: {e}")
        self._rich = fishing_opt.richness(known, random.Random(self._voyage))
        self._fled: tuple = (None, -math.inf, -math.inf)    # the last flight: from where (None once it is noted), since, until

    # ------------------------------------------------------------ what later voyages go by
    def observe_events(self, evs, times=None, st=None) -> None:
        # (a helper's events come twice: from its poll, and in the list it fills)
        new = [(e, times and times[i] or self.wall()) for i, e in enumerate(evs or ()) if id(e) not in self._seen_events]
        super().observe_events(evs, times, st)
        for e, t in new:
            if e.get("ev") == "cliloc" and e.get("cliloc") in (ENTER_GUARDS, LEAVE_GUARDS):
                at = self._char_xy(st or self._last_st or {}, None)
                self._guards_at = at if e["cliloc"] == ENTER_GUARDS else None
                if e["cliloc"] == ENTER_GUARDS and at is not None:
                    for d, _ in self._berths:
                        did = d.get("id")
                        if did and did not in self._guarded_docks and ocean_cheb(at, (d["x"], d["y"])) <= GUARDS_R:
                            try:
                                boat_dock.resolve_launch_dock(did, mem_con=self.mem.con if self.mem else None)
                                self._guarded_docks.add(did)
                            except boat_dock.DockError:
                                pass
            if BOSS_RE.match(e.get("text") or "") and e.get("serial") is not None:
                self._boss_ids[f"0x{combat._serial(e['serial']):08X}"] = e.get("name") or "a boss"
            if "emerges from the water" in (e.get("text") or ""):
                self._emerged.append(self.clock())
            if e.get("ev") == "speech_heard":
                raw = (e.get("text") or "").strip()
                low = raw.lower()
                if "we're clear of the fray" in low and not self.repair_clock.working:
                    self.repair_clock.retry_t = 0.0
                elif "repair attempt fails" in low:
                    self.repair_clock.retry_t, self.repair_clock.working = 0.0, False
                if m := _SALVAGE_ADDED_RE.match(raw):
                    n_salv = int(m.group(1))
                    if "upgrade" in m.group(2).lower():
                        self._pending_upgrades += n_salv
                    else:
                        self._pending_contracts += n_salv
                    self._bank_t = -math.inf
                elif "you dock the ship" in low:
                    self._pending_contracts = self._pending_upgrades = 0
                    self._bank_t = -math.inf
            if e.get("ev") == "speech_heard" and aspects.full(e.get("text")) and combat._serial(e.get("serial") or 0) == self._me_serial():
                self._aspect_full = next(iter({aspects.full(e["text"])} - self._aspects_left), self._aspect_full)
            if "arrived home!" in (e.get("text") or "").lower() and e.get("serial") is not None:
                ser = combat._serial(e["serial"])
                self.skipped_castaways.add(ser)         # he is a moment longer on the deck: no new delivery
                if ser in self._boarded_castaways and self.castaway_towns.get(ser):
                    self._note_landing(self.castaway_towns[ser], st or self._last_st, t)
            self._angler.hear(e, t)
            th = self._throw_watch.hear(e, t)
            if th is not None:
                self._throws.append(th)

    def _tick(self, st, evs, now: float) -> str:
        res = super()._tick(st, evs, now)
        self._angler.observe(st["world"], (), self.wall())
        self._call_if_stuck(now)
        self._stow_under_way()
        self._keep_sargasso(st["world"], now)
        if self._flight is not None:
            at, since, until = self._fled
            if now - until > HUNT_GAP_S:
                at, since = self._helm_pos, now
            if at is not None and now - since >= HUNT_S:
                self._sectors.hunted.append(at)
                at = None
            self._fled = at, since, now
        elif now - self._kept_t >= KEEP_LOG_S:
            self._keep_log(KEEP_LOG_WAIT_MS)
        return res

    def _note_mobs(self, world: dict, now: float) -> None:
        """Which monsters our own net brought up: new in view, near him, as the game says so."""
        me = world.get("self") or {}
        for k, m in (world.get("mobiles") or {}).items():
            if k not in self._met and m.get("x") is not None and me.get("x") is not None:
                self._met[k] = self._looked_t, now, ocean_cheb((me["x"], me["y"]), (m["x"], m["y"])) <= EMERGED_R
        self._looked_t = now

    def _ours(self, k: str) -> bool:
        before, seen, near = self._met.get(k, (0.0, 0.0, False))
        return near and any(before - EMERGED_S <= t <= seen + EMERGED_S for t in self._emerged)

    def _pick_fight_target(self, w, me, own_ser, now, **kw):
        """Only what our net brought up, and what has come aboard (user 2027-01-02: "if a mob didn't spawn from our fishing net we don't
        need to fight it": a gargoyle on a beach, a troll and a reaper had held the ship for five, four and eight minutes)."""
        self._note_mobs(w, now)
        aboard = ((w.get("boats") or {}).get(f"0x{own_ser or 0:08X}") or {}).get("passengers") or ()
        mobs = w.get("mobiles") or {}
        ours = {k: m for k, m in mobs.items() if k in aboard or self._ours(k)}
        found = super()._pick_fight_target({**w, "mobiles": ours}, me, own_ser, now, **kw)
        if found is None and kw.get("hurt") and self.phase == "fish" and self.target_spot is not None:
            other = fc.pick_sea_target(w, me, own_ship_serial=own_ser)
            if other is not None:
                log(f"{other[2]}, not from our net, hurts him: leaving Fishing Spot {self.target_spot[0]},{self.target_spot[1]}")
                self._abandon_spot()
        return found

    def _organize_loot(self, world: dict, me: int) -> int:
        """At a Fishing Spot the loot stays in the pack, for the Hold is filled on the way to the next one (user 2027-01-01: it took
        258 s of an hour's voyage with the ship lying still, and the server takes it under way). A heavy pack and a dock don't wait."""
        if self.cfg.dry_run or self._stowing or self._unloading or self.phase not in ("fight", "fish", "loot_corpse") \
                or self.hold_serial is None or self._pack_heavy(world) is not None:
            return super()._organize_loot(world, me)
        if self.phase == "fish" and self.fisher.fished_out and not self._repair_at_work():
            hatch = (world.get("items") or {}).get(f"0x{self.hold_serial:08X}") or {}
            if hatch.get("x") is not None:
                self._stop_ship(self.clock())
                self._step_on_deck_toward((int(hatch["x"]), int(hatch["y"])), max_steps=10)      # in reach of it before we sail
        return 0

    def _stow_under_way(self) -> None:
        """One item (or one cut) a tick, between two looks at the helm."""
        if self.phase not in ("sail", "to_spot", "castaway", "to_dock") or self.cfg.dry_run or self.helm.is_stationary(self.clock()) \
                or self._flight is not None or self._dodging or self._captcha is not None or self._item_used or not self.route:
            return
        st = self._last_st
        me, pos, _, _ = self._me_and_boat(st)
        if pos is None or ocean_cheb(pos, self.route[-1]) < STOW_LEFT or self.om.clearance_tiles(*pos) < STOW_CLEAR or any(
                ocean_cheb(pos, (f.x, f.y)) <= STOW_FOES for f in self.foes):
            return
        self._tick_lifts, self._tick_t0, self._stowing = 1, self.clock(), True
        try:
            super()._organize_loot(st["world"], me)
        finally:
            self._stowing = False

    def _note_underway(self, pos, now: float) -> None:
        at = self._underway
        self._underway = (pos, now, now) if at is None or now - at[2] > STUCK_S / 2 or ocean_cheb(pos, at[0]) > STUCK_TILES else (*at[:2], now)

    def _call_if_stuck(self, now: float) -> None:
        """A ship that can't move with a player's about, however far: the user is called at once, and again till it is over (user
        2027-01-01: a carrack had been on the Spyglass for over three minutes before the first alarm)."""
        at = self._underway
        ships = [a.track for a in self.threats if a.track.group == "player" and a.tier != "friendly"]
        if at is None or now - at[2] > STUCK_S / 2 or at[2] - at[1] < STUCK_S or not ships:
            self._mayday_t = None
            return
        if self._mayday_t is not None and now - self._mayday_t < MAYDAY_EVERY_S:
            return
        her = min(ships, key=lambda tr: tr.distance)
        if self._mayday_t is None:
            x, y = her.mean()
            way = COMPASS[ocean_nav.ocean_dir(at[0], (x, y))]
            said = f"{self.cfg.ship_name} can't move at {at[0][0]},{at[0][1]}, and {her.name} is {her.distance:.0f} tiles {way}: take the helm"
            log(said)
            self._juncture("stuck_near_player", "urgent", said, pos=list(at[0]), phase=self.phase, ship=her.name, tiles=round(her.distance))
        self._mayday_t = now
        if self.mem is not None:
            alerts.mayday()

    def _keep_log(self, wait_ms: int | None = None) -> None:
        """Stores what this voyage has found. `wait_ms`: how long for another's write (None: as long as the store's other
        writes wait); what can't be stored now is stored the next time."""
        self._kept_t = self.clock()
        if self.mem is None or self.cfg.dry_run:
            return
        con = self.mem.con
        patience = con.execute("PRAGMA busy_timeout").fetchone()[0]
        try:
            if wait_ms is not None:
                con.execute(f"PRAGMA busy_timeout = {wait_ms}")
            me = ((self._last_st or {}).get("movement") or {}).get("self_serial")
            fisher.store(con, me, self._throws, self._voyage)
            self._throws = []
            self._places.store(con)
            fishing_opt.store(con, self._voyage, self.wall(), self._sectors.rows(self.belief.coverage.looked))
        except sqlite3.Error as e:
            log(f"this voyage's record is not stored{'' if wait_ms is None else ' yet'}: {e}")
        finally:
            con.execute(f"PRAGMA busy_timeout = {patience}")

    def run(self) -> dict:
        try:
            return super().run()
        except Exception:
            self._stop_after_abort()            # a crash leaves no ship sailing on
            raise
        finally:
            self._keep_log()

    # ------------------------------------------------------------ what is out there
    def _collect_hazards_and_threats(self, world: dict, pos, own_ser, now: float):
        t = self.wall()
        self._own_ser = own_ser
        if self.belief.update(world, t, own_ser):
            self._sectors.searched(self.belief)
        self.threats = self.belief.threats()
        self._note_shots(world, pos, now)
        by_serial = {a.track.serial: a for a in self.threats if a.track.serial is not None}
        hazards = self._in_view_spot_hazards(world) + self.helm.blocked_hazards(now) + self._house_hazards()
        foes, seen = [], []
        for hz in self._in_view_ship_hazards(world, own_ser):
            if hz.kind == "ship_hull":
                hazards.append(Hazard(hz.x, hz.y, radius=HULL_R, weight=250.0, hard=True, kind="ship_hull"))
                continue
            # (that hazard is there only for a ship that isn't a friend's)
            a = next((a for a in by_serial.values() if ocean_cheb(a.track.mean(), (hz.x, hz.y)) <= 1.5), None)
            seen.append((hz.x, hz.y))
            if a is None:
                foes.append(Foe(hz.x, hz.y))            # no search has named it yet
            elif self._is_hostile(a):
                foes.append(Foe(hz.x, hz.y, *a.track.velocity(), a.track.name))
        players = []
        for a in self.threats:
            tr = a.track
            x, y = tr.mean()
            if a.tier == "evade":
                players.append((x, y))
                hazards.append(Hazard(x, y, radius=lf.PLAYER_SPOT_AVOID_R, weight=120.0, hard=False, kind=tr.kind))
            elif a.tier == "watch":
                hazards.append(Hazard(x, y, radius=WATCH_R, weight=40.0, hard=False, kind="watched_ship"))
            elif self._is_hostile(a) and tr.serial is None \
                    and not any(ocean_cheb((x, y), s) <= 6 for s in seen):
                spread = tr.spread()
                if spread <= PINNED_TILES:
                    # (one that lies still for all we know is asleep: the pilot keeps from waking only those)
                    v = tr.velocity() if tr.still_share() < 0.5 else (0.0, 0.0)
                    foes.append(Foe(x, y, *v, tr.name, spread))
                else:
                    hazards.append(Hazard(x, y, radius=RING_R + min(spread, 30.0) / 3, weight=REGION_W, hard=False,
                                          kind="npc_region"))
        hazards += [Hazard(f.x, f.y, radius=RING_R, weight=RING_W, hard=False, kind="npc_ship") for f in foes]
        self._note_bosses(world, pos, now, foes, hazards)
        for x, y in self._players_on_water(world, own_ser):
            players.append((x, y))
            hazards.append(Hazard(x, y, radius=lf.PLAYER_SPOT_AVOID_R, weight=120.0, hard=False, kind="player_unknown"))
        self.foes = foes
        self._remember_player_ships(players, now)
        for _, (x, y) in self.player_memory:
            hazards.append(Hazard(x, y, radius=lf.PLAYER_SPOT_AVOID_R, weight=140.0, hard=False, kind="player_recent"))
        gump = fs.find_spyglass_gump(world)
        return fs.parse_spyglass_gump(gump) if gump is not None else None, hazards, players

    def _note_bosses(self, world: dict, pos, now: float, foes: list[Foe], hazards: list[Hazard]) -> None:
        """A boss in view is kept clear of as a hostile ship is, and where it was, by the Spyglass or our own eyes, for a while after.
        Live 2027-01-02 03:58:04 the runner sailed right over The Insatiable Maw (100,000 hits) and fished beside it till a quarter of
        the Hull was gone."""
        mobs, seen = world.get("mobiles") or {}, {}
        for k, name in list(self._boss_ids.items()):
            m = mobs.get(k) or {}
            if m.get("hits") == 0:
                del self._boss_ids[k]
                self._bosses.pop(name, None)
            elif m.get("x") is not None:
                seen[name] = m["x"], m["y"], now
                foes.append(Foe(m["x"], m["y"], name=name))
        for tr in self.belief.tracks.values():
            if tr.kind == "boss" and tr.name not in seen and tr.spread() <= BOSS_R / 2:
                seen[tr.name] = *map(round, tr.mean()), now - (self.wall() - tr.t)
        for name, (x, y, t) in seen.items():
            if name not in self._bosses:
                log(f"{name} at {x},{y}, {ocean_cheb(pos, (x, y))} tiles off: clear of it")
                self._juncture("boss_seen", "info", f"{name} at {x},{y}", pos=[x, y], name=name)
            self._bosses[name] = x, y, t
        self._bosses = {name: b for name, b in self._bosses.items() if now - b[2] <= BOSS_S}
        hazards += [Hazard(x, y, radius=BOSS_R, weight=RING_W, hard=False, kind="npc_region") for x, y, _ in self._bosses.values()]
        if self.target_spot is not None and self._near_boss(self.target_spot):
            log(f"leaving Fishing Spot {self.target_spot[0]},{self.target_spot[1]}: a boss is near it")
            self._abandon_spot()

    def _near_boss(self, xy) -> bool:
        return any(ocean_dist(xy, (x, y)) <= BOSS_R for x, y, _ in self._bosses.values())

    def _near_player_hazard(self, xy, hazards) -> bool:
        return super()._near_player_hazard(xy, hazards) or self._near_boss(xy)

    def _open_under(self, multi: int, pos) -> None:
        """Where the ship lies is water, whatever the map says: on a tile it has as land no move would fit, and she would lie
        there for good (live 2027-01-01 21:10:29, two tiles of the shore at 486,1203)."""
        water = self._water.tiles
        for dx, dy in hull.hull_tiles(multi):
            x, y = self._water.place(pos[0] + dx, pos[1] + dy)
            if 0 <= y < water.shape[0] and 0 <= x < water.shape[1] and not water[y, x]:
                log(f"the map has land at {x},{y}, and we lie on it: water")
                water[y, x] = True

    def _note_houses(self, world: dict) -> None:
        """Houses stand in the water by the shore, houseboats among them, and the map has none of them. They are as solid as
        land: in 58,749 live steps our hull never lay over one of their tiles."""
        water = self._water.tiles
        for k, it in (world.get("items") or {}).items():
            g = it.get("graphic")
            if it.get("data_type") != 2 or g is None or g < hull.SHIP_MULTI_MAX or k in self._houses or it.get("x") is None:
                continue
            x, y = it["x"], it["y"]
            self._houses[k] = x, y, frozenset(
                (dx, dy) for dx, dy in hull.hull_tiles(g)
                if 0 <= y + dy < water.shape[0] and 0 <= x + dx < water.shape[1] and water[y + dy, x + dx])

    def _house_hazards(self) -> list[Hazard]:
        return [Hazard(x + dx, y + dy, radius=HOUSE_R, weight=200.0, hard=True, kind="house")
                for x, y, tiles in self._houses.values() for dx, dy in tiles if dx % 4 == 0 and dy % 4 == 0]

    def _is_hostile(self, a: Threat) -> bool:
        return a.tier == "hostile_npc" or (a.tier == "passive_npc" and a.track.name in self._turned_hostile)

    def _note_shots(self, world: dict, pos, now: float):
        """Hull lost with nobody but a passive crew in cannon reach, and no termite to have gnawed it: that crew fires
        after all, for the rest of the run."""
        if any("termite" in (m.get("name") or "").lower() for m in (world.get("mobiles") or {}).values()):
            self._termite_t = now
        self._read_gauges(world, now)
        pct = self._gauges.get("hull")
        if pct is not None and self._hull_pct is not None and pct < self._hull_pct - 0.01 \
                and now - self._termite_t > TERMITE_S:
            near = [a for a in self.threats if ocean_cheb(pos, a.track.mean()) <= 21 + a.track.spread()]
            if near and all(a.tier == "passive_npc" for a in near):
                for a in near:
                    if a.track.name not in self._turned_hostile:
                        log(f"{a.track.name} fires on us: hostile from here on")
                        self._turned_hostile.add(a.track.name)
        self._hull_pct = pct

    def _room(self, world, me, own_ser, pos):
        room = super()._room(world, me, own_ser, pos)
        if room is not None:
            self._open_under(world["items"][f"0x{own_ser:08X}"]["graphic"], pos)
        if room is not None:
            mine = hull.hull_tiles(world["items"][f"0x{own_ser:08X}"]["graphic"])
            for it in world["items"].values():          # (what lies under us already slows us wherever we go)
                if it.get("graphic") == SEAWEED and it.get("container") is None and (it["x"] - pos[0], it["y"] - pos[1]) not in mine:
                    room.block(it["x"], it["y"], ((0, 0),))
        self._note_houses(world)
        for x, y, tiles in self._houses.values() if room is not None else ():
            room.block(x, y, tiles)
        if room is not None and room.multi != self._hull_multi:
            self._hull_multi = room.multi
            self.om = room.om = self._water.for_hull(room.multi, [hull.hull_tiles(room.multi + f) for f in range(4)])
        return room

    # ------------------------------------------------------------ routes
    def _plan_route(self, pos, goal, hazards) -> bool:
        # (a berth beside a house is come up to all the same: the helm goes by the house's own tiles)
        hazards = [hz for hz in hazards if hz.kind != "house" or ocean_dist(goal, (hz.x, hz.y)) > hz.radius]
        if self._flight is not None:
            hazards = self._raced(hazards)
        if goal == self._spot_goal:
            # a ship that goes for us on the way in comes along to the spot: clear of those near it, whatever the way round
            hazards = list(hazards) + [Hazard(f.x, f.y, radius=RING_R, weight=SPOT_RING_W, hard=False, kind="npc_ship")
                                       for f in self.foes if ocean_cheb(goal, (f.x, f.y)) <= SPOT_RING_TILES]
        if not super()._plan_route(pos, goal, hazards):
            # a ship in a strait's mouth is a wall a hull's length wide to the router; the pilot passes one closer
            slim = [replace(hz, radius=SLIM_HULL_R) if hz.kind == "ship_hull" else hz for hz in hazards]
            if slim == list(hazards) or not super()._plan_route(pos, goal, slim):
                return False
        if goal == self._spot_goal and not self._closing_in and (
                any(ocean_cheb(goal, (f.x, f.y)) < self._keep(f) for f in self._placed())
                or self._in_reach_s(pos, self.route[self.route_idx:]) > ROUTE_RISK_S):
            self.route, self.route_idx, self.route_goal = [], 0, None
            return False
        if ocean_cheb(self.route[-1], goal) <= self.om.cell:
            self.route[-1] = goal               # (the router ends on a cell's middle)
        return True

    def _placed(self) -> list[Foe]:
        """The hostile ships whose place is sure enough to give up a spot for. The others show theirs as we near."""
        return [f for f in self.foes if f.spread <= SURE_TILES]

    @staticmethod
    def _keep(f: Foe) -> float:
        """How far from it a berth has to be: less while the ship is out of view and its place may be out by some tiles
        (more than its cloud says: 4 tiles with a spread of 1.7), or a good spot is written off for a wrong guess."""
        return KEEP_R if f.spread == 0.0 else KEEP_R - 5.0 - f.spread

    def _unreachable_spot(self, xy) -> None:
        super()._unreachable_spot(xy)
        if self.phase == "to_spot" and self.route:
            self._spot_goal = self.route_goal       # a nearer spot had no way to it: still bound for the one we hold

    # ------------------------------------------------------------ player ships
    def _chasers(self, world, pos, own_ser, now: float) -> list[Chaser]:
        """The player ships after us, and those that were a moment ago: one that keeps its distance behind a ship that runs
        isn't closing, and is after her yet."""
        out = []
        for a in self.threats:
            tr = a.track
            if tr.group != "player" or a.tier == "friendly":
                continue
            at = tr.mean()
            if a.tier == "evade":
                self._hunters[tr.id] = now
            elif now - self._hunters.get(tr.id, -math.inf) > STILL_HUNTED_S or ocean_cheb(pos, at) > STILL_HUNTED_R:
                continue
            self._chaser_name = tr.name
            vx, vy = tr.velocity()
            went, step = max(abs(vx), abs(vy)), self._steps.get(tr.id)      # (ships go by the larger axis)
            if step is not None and now - step[1] > STEP_KNOWN_S:
                step = None
            if tr.serial is not None and went > 0 and (step is None or went >= step[0]):
                step = self._steps[tr.id] = went, now
            tps = chase_tps(tr.name, 0.0 if step is None else step[0])
            d = ocean_cheb(pos, at)
            if tr.serial is None and d > 0:
                on = min(1.0, (1 - tr.still_share()) * tps * min(max(0.0, self.wall() - tr.t), SEARCH_S) / d)
                dx, dy = ocean_offset(at, pos)
                at = self.om.place(at[0] + on * dx, at[1] + on * dy)
            out.append(Chaser(at[0], at[1], tps))
        # (one of her crew says no more than her ship does)
        ships = [a.track.mean() for a in self.threats if a.track.group == "player"]
        out += [Chaser(x, y, chase_tps("")) for x, y in self._players_on_water(world, own_ser)
                if not any(ocean_cheb((x, y), s) <= lf.OFF_SHIP_TILES for s in ships)]
        return out

    def _note_step(self, own_boat) -> None:
        """Our own speed from the ship's last step bow on, as the server tells it."""
        b = own_boat or {}
        cs, way = b.get("speed"), b.get("moving")
        if cs and way is not None and (int(way) - int(b.get("facing") or 0)) % 8 in (0, 1, 7):
            self._tile_s = cs / 100 + 0.02
            self.helm.slow = self._tile_s / TILE_S

    def _sea(self) -> tuple[Waters, list[tuple[dict, tuple[int, int]]]]:
        """(the floods for our hull's map, every friendly Dockmaster who answers with his berth)."""
        if self._waters is None or self._waters.om is not self.om:
            self._waters, self._berths = Waters(self.om), []
            for d in dockmasters_mod.load_dockmasters(self.mem.con if self.mem else None):
                if d.get("facet", 0) == 0 and d.get("id") not in boat_dock.LAWLESS_DOCK_IDS:
                    # (11.2 tiles at the guild house: no water is nearer its Dockmaster)
                    at = self.om.approach_point((d["x"], d["y"]), min_clearance=1, max_radius=12)
                    if at is not None:
                        self._berths.append((d, at))
        return self._waters, [(d, at) for d, at in self._berths if d.get("id") not in self._dead_docks]

    def _hull_share(self) -> float:
        return 1.0 if self._hull_pct is None else self._hull_pct / 100.0

    def _flee_plan(self, pos, chasers, hazards, now: float) -> Escape | None:
        """Open water or a dock; the one we are on is kept unless another gains enough."""
        waters, docks = self._sea()
        return waters.flee(pos, chasers, docks, tile_s=self._tile_s, on=self._flight,
                                 avoid=[(f.x, f.y, CLEAR_R) for f in self.foes])

    def _evade_players(self, pos, own_boat, hazards, player_threats, captcha_stop, scan_t, spy_refreshed, now) -> bool:
        """True when this tick went to getting away from a player ship."""
        self._held = captcha_stop
        world = self._last_st["world"]
        self._note_step(own_boat)
        chasers = self._chasers(world, pos, self._own_ser, now)
        fl = self._flight
        self._chaser_d = min((ocean_cheb(pos, (c.x, c.y)) for c in chasers), default=math.inf)
        if chasers:
            self._hunted_t = now
        if self._wait is not None and self._wait_at_dock(pos, chasers, now):
            return True
        if self.phase == "dock":
            # lying at the Dockmaster: done sooner than she is out of reach
            if not chasers and fl is not None:
                log("nobody after us any more: a Shipping Crate, and the voyage goes on")
                self._flight, self.want_dock_after_crate = None, False
            elif fl is not None and self._wait is None and self._passes_by(pos, chasers):
                log(f"{self._chaser_name} {min(ocean_cheb(pos, (c.x, c.y)) for c in chasers):.0f} tiles off may pass by: "
                    f"a Shipping Crate, and to see at {fl.dock['name']}")
                self._wait, self._flight, self.want_dock_after_crate = (fl.dock, now), None, False
            elif fl is not None and self._hull_share() < LAST_HULL and any(
                    ocean_cheb(pos, (c.x, c.y)) <= GUN_R for c in chasers):
                self._dock_crated = True
            return False
        if not chasers:
            if fl is None or fl.kind == "open":
                clearing = super()._evade_players(pos, own_boat, hazards, [], captcha_stop, scan_t, spy_refreshed, now)
                if not clearing:
                    self._flight = None             # (till then it is the same flight, should she show again)
                return clearing
            if now - self._hunted_t < self.cfg.evade_clear_s:
                return self._run_for_dock(pos, own_boat, hazards, now)
            self._flight, self.want_dock_after_crate = None, False
            me = int(world["self"]["serial"], 16)
            if self._errands_resumed < ERRANDS_RESUMED_MAX and self._ending(world, me, now) and any(
                    c.aboard and c.serial not in self.skipped_castaways for c in self._castaways(world, pos, self._own_ser)):
                # docked for good he is lost (live 2027-01-01 20:12:41, two at once): _end_at_castaways_town weighs the way anew
                log("nobody after us any more: the castaway aboard first, if his town is near enough")
                self._errands_resumed += 1
                self.target_dock, self.phase = None, "sail"
                self.route, self.route_idx, self.route_goal = [], 0, None
            elif self._nets_aboard(world, me) or (
                    self.hold_serial is not None and self._hold_count(world)[0] >= WORTH_A_CRATE):
                log(f"nobody after us any more: on to {fl.dock['name']} with what is aboard")
                self.enroute_fish_ok = True
            else:
                log("nobody after us any more: back to fishing")
                self.target_dock, self.phase = None, "sail"
                self.route, self.route_idx, self.route_goal = [], 0, None
            return False
        self.evade_clear_since = None
        if fl is None:
            self.stats.player_evasions += 1
            self._job_event("player_ship_evade", pos, count=len(chasers))
            self._lure = self.target_corpse = None
            self._tng_planned = False
            self._dodging, self._dodge_goal, self._closing_in, self._evade_direct = False, None, False, False
            self.route, self.route_idx, self.route_goal = [], 0, None
        if self.target_spot is not None and (self._near_player_hazard(self.target_spot, hazards) or any(
                ocean_cheb(self.target_spot, (c.x, c.y)) <= ocean_cheb(pos, (c.x, c.y)) + lf.SPOT_SEEN_MARGIN for c in chasers)):
            # sailed back to, a spot she sees as well as she sees us starts the next flight
            log(f"giving up Fishing Spot {self.target_spot[0]},{self.target_spot[1]}: a player ship sees it")
            self.recent_spots = (self.recent_spots + [self.target_spot])[-lf.RECENT_SPOTS_MAX:]
            self.target_spot = None
            self.fisher.reset()
        if spy_refreshed:
            self.last_spy_scan_t = scan_t
        self._entangle(pos, chasers, now)
        if fl is None or spy_refreshed or now - self._flight_t >= FLEE_PLAN_S or (
                not self.route and now - self._flight_t >= ESCAPE_RETRY_S):
            self._flee(pos, chasers, hazards, now, new=fl is None)
        if self._flight is not None and self._flight.kind == "dock":
            return self._run_for_dock(pos, own_boat, hazards, now)
        self.phase = "evade"
        self._set_intent(f"Evading {self._chaser_name or 'a player ship'}", "evade", target=self.route_goal)
        if not self.route:
            self._note_underway(pos, now)           # (no way out of here at all is as bad)
            self._stop_ship(now)
            return True
        _, given_up = self._sail_along_route(pos, own_boat, hazards, now, final_arrival_r=16.0)
        if given_up:
            self.helm.reset()
            self.route = []                         # planned again on the next tick
        return True

    def _press_ability(self, found, now: float) -> None:
        g, button = found
        self.io.send(actions.gump_reply(combat._serial(g["serial"]), fc.GUMP_SHIP_ABILITIES, button, g.get("layout") or "", g.get("lines") or ()))
        self._ability_t = now + self.human.reaction("between")

    def _entangle(self, pos, chasers, now: float) -> None:
        """Sargasso (user 2027-01-01) at a ship that is as fast as we are or faster, as she comes within its reach: 12 patches of
        seaweed within 12 tiles of her for a minute, and a hull that touches one goes at a quarter of its speed for 5 s, ours too
        (live 22:30:47-22:31:28; `_room` keeps us off them). The slower ships are outrun without it."""
        if self.cfg.dry_run or now < self._ability_t:
            return
        near = min((c for c in chasers), key=lambda c: ocean_cheb(pos, (c.x, c.y)))
        if near.tps * self._tile_s <= SLOWER or ocean_cheb(pos, (near.x, near.y)) > SARGASSO_R:
            return
        world = self.io.poll()[0]["world"]          # (the hotbar is sent anew every 3 s: a press answers the one open now)
        ready = fc.find_ready_ship_ability(world, "sargasso")
        if ready is not None:
            self._press_ability(ready, now)
            log(f"Sargasso at {self._chaser_name or 'a player ship'}, {ocean_cheb(pos, (near.x, near.y)):.0f} tiles off")
            self._job_event("sargasso", pos, tiles=round(ocean_cheb(pos, (near.x, near.y))))
            self._ability_t = now + 6.0
        elif fc.find_ready_ship_ability(world, "mariner's fortune") is not None and (swap := fc.find_ability_swap(world, "sargasso")):
            self._press_ability(swap, now)

    def _keep_sargasso(self, world, now: float) -> None:
        """It and Mariner's Fortune have one clock: with a player ship about that is no friend's, the Fortune waits. And when the
        sea is clear the hotbar is turned back to it."""
        if any(a.track.group == "player" and a.tier != "friendly" for a in self.threats):
            self.last_ability_t = max(self.last_ability_t, now + 1.0)
        elif self._flight is None and now >= self._ability_t and not self.cfg.dry_run and (
                swap := fc.find_ability_swap(world, "mariner's fortune")):
            self._press_ability(swap, now)
            self._ability_t = now + 4.0

    def _hull_retreat(self, world, me, now):
        return self._mend_t is None and super()._hull_retreat(world, me, now)       # (at a dock already, repairing)

    def _crate_again(self) -> bool:
        """Docking empties the Hold: a crate refused, for lying too far off as a rule, is asked for again from nearer."""
        return self._crate_fails < lf.CRATE_TRIES and self._hull_share() >= LAST_HULL

    def _sail_again(self) -> bool:
        """Docked to be rid of a player ship, or for a salvage Touch-and-Go. At the guild house, or where the town guards stand,
        a flight waits till she is gone and launches again (once a voyage); a Touch-and-Go launches as soon as the 60 s server
        cooldown is up. Anywhere else Logan goes home."""
        dock = self.target_dock
        tng = self._tng_planned and self._flight is None
        self._tng_planned = False
        self._pending_contracts = self._pending_upgrades = 0
        if (not tng and self._flight is None) or dock is None:
            return False
        self._ashore, self.own_ship_serial, self._ship_confirmed = True, None, False
        if not self._launch_again(dock, self._chaser_name or "a player ship", tng=tng):
            # (dead he goes nowhere: the next tick's business)
            return bool((self.io.poll()[0]["world"].get("self") or {}).get("dead"))
        self._job_event("relaunched", (int(dock["x"]), int(dock["y"])), dock=dock["name"], tng=tng)
        self._ashore = False                            # (launched by the user meanwhile, _ensure_launched had nothing to do)
        self._flight = self._wait = self.evade_clear_since = None
        self.target_dock = self.target_spot = self.target_corpse = self.castaway_dock = self._lure = None
        self.castaway_serial = self.castaway_escort_town = self.castaway_dest = None        # (docked, he is lost)
        self.want_dock_after_crate = self.enroute_fish_ok = self.enroute_spot_active = False
        self._dodging, self._dodge_goal, self._closing_in = False, None, False
        self.route, self.route_idx, self.route_goal = [], 0, None
        self._gauges, self._falls, self._hull_pct = {}, [], None
        self._recovering = False
        self._crate_fails, self._bank_t = 0, -math.inf
        self.fisher.reset()
        self.helm.reset()
        self._mend_t, self.phase = self.clock(), "sail"
        return True

    def _launch_again(self, dock, name, *, tng: bool = False) -> bool:
        """Waits ashore and launches. False: no next leg, and no ship of ours afloat."""
        try:
            self.sleep(GUARDS_WAIT_S)
            st = self._ashore_guard()
            why = self._no_second_leg(st, dock, tng=tng)
            if why is not None:
                if why == "no town guards here" and dock.get("id"):
                    self._guarded_docks.discard(dock["id"])
                log(f"docked at {dock['name']}, and home: {why}")
                return False
            if tng:
                self._job_event("touch_and_go", (int(dock["x"]), int(dock["y"])), dock=dock["name"])
                w = st["world"]
                self.belief.update(w, self.wall(), None)
                player_here = bool(self._players_on_water(w, None)) or any(
                    a.track.group == "player" and a.tier != "friendly" and a.track.serial is not None
                    for a in self.belief.threats()
                )
                if player_here:
                    log(f"Touch-and-Go at {dock['name']}: a player ship is in view, waiting till she is gone")
                    if not self._wait_ashore(st, dock, "a player ship", min_wait_s=ASHORE_CLEAR_S):
                        return False
                else:
                    log(f"Touch-and-Go at {dock['name']}: pending salvage locked in, relaunching after cooldown")
            else:
                self._relaunched = True
                self._job_event("ashore", (int(dock["x"]), int(dock["y"])), dock=dock["name"], chaser=name)
                log(f"docked at {dock['name']}: waiting ashore till {name} is gone, then out again")
                if not self._wait_ashore(st, dock, name):
                    return False
            cfg, self.cfg = self.cfg, replace(self.cfg, launch_dock=dock["id"])
            try:
                self._ensure_launched(self._ashore_guard())
            finally:
                self.cfg = cfg
        except (lf.EndAshore, boat_dock.DockError, WalkFailed) as e:
            log(f"no second leg from {dock['name']} ({e}): home")
            return False
        return True

    def _nearly_over(self, now: float, need_s: float) -> bool:
        """The voyage is to end, or ends within `need_s`."""
        return self._stop_requested(now)[1] or self.wind_down is not None or self._time_up(now) or \
            self.cfg.max_min > 0 and now - self.started_mono + need_s > self.cfg.max_min * 60.0

    def _no_second_leg(self, st, dock, *, tng: bool = False) -> str | None:
        """Why Logan goes home from here."""
        world = st["world"]
        if not tng and self._relaunched:
            return "ashore from a player ship once already"
        if self._level_due is not None:
            return f"{LEVEL_DUE} {self._level_due} aspect"
        if dock.get("id") != GUILD_DOCK and (self._guards_at is None or ocean_cheb(
                self._guards_at, self._char_xy(st, (dock["x"], dock["y"]))) > GUARDS_R):
            return "no town guards here"
        wait_s = brain.TNG_STOP_S if tng else ASHORE_S
        if self._nearly_over(self.clock(), wait_s + SECOND_LEG_S):
            return "the voyage is nearly over"
        sup = boat_dock.supply_check(world, int(world["self"]["serial"], 16), min_scissors=int(self.cfg.cut_exotic))
        kits = 1 + math.ceil(max(0.0, MEND_HULL - self._gauges.get("hull", 100.0)) / brain.REPAIRS["hull"])
        if not sup.ok or sup.counts["repair_kits"] < kits:
            return "short of " + (", ".join(sup.missing) or f"repair kits for the Hull ({kits} needed)")
        return None

    def _wait_ashore(self, st, dock, name, *, min_wait_s: float = ASHORE_S) -> bool:
        """Till no player ship has been in view for a while. False: he goes home instead (or is dead)."""
        since = seen = self.clock()
        well = 0
        while True:
            w, now = st["world"], self.clock()
            s = w.get("self") or {}
            hits = s.get("hits") or 0
            well = max(well, hits)
            if s.get("dead") or hits < well - HURT_ASHORE * (s.get("hits_max") or 100):
                log(f"hurt ashore at {dock['name']} ({hits} hits): home")
                return False
            self.belief.update(w, self.wall(), None)
            if self._players_on_water(w, None) or any(
                    a.track.group == "player" and a.tier != "friendly" and a.track.serial is not None for a in self.belief.threats()):
                seen = now
            over = self._nearly_over(now, SECOND_LEG_S)
            if over or now - since > ASHORE_MAX_S:
                log(f"{'the voyage is nearly over' if over else 'a player ship stays'} at {dock['name']}: home")
                return False
            if now - since >= min_wait_s and now - seen >= ASHORE_CLEAR_S:
                return True
            self._set_intent(f"Ashore at {dock['name']} till {name} is gone ({now - since:.0f} s)", "dock", spot=dock["name"])
            self.sleep(1.0)
            st = self._ashore_guard()

    def _attack(self, w, tser: int, now: float) -> None:
        """Said once: the server swings on by itself."""
        if tser == self.last_attack_serial:
            swing = (w.get("swings") or {}).get(f"0x{self._me_serial():08X}") or {}
            if now - self.last_attack_t < self._attack_again_s or swing.get("defender") == f"0x{tser:08X}" \
                    and self.wall() - swing["t"] < self._attack_again_s:
                return
        self._attack_again_s = random.uniform(*ATTACK_AGAIN_S)
        super()._attack(w, tser, now)

    def _loot_nearby_corpses(self, world, me, pos):
        if self.phase == "fight":
            self._set_intent("Looting what was killed", "loot_corpse")      # (the last monster's name stood there meanwhile)
        return super()._loot_nearby_corpses(world, me, pos)

    def _step_on_deck_toward(self, target_xy, *, own_boat=None, max_steps: int = 12, allow_sidestep: bool = True, stop_dist: int = 2):
        """To loot, only where a free tile of the deck is near enough: a corpse no tile reaches is the ship's business, and
        walking for it used up every tick's time for anything else (live 2027-01-01 17:44: round the mast for 113 s)."""
        if self._stowing:
            return self._char_xy(self.io.poll()[0], None)
        link = getattr(self.io, "link", None)
        if stop_dist == 2 and link is not None and not self.cfg.dry_run:
            st = link.state()
            w, at = st["world"], self._char_xy(st, None)
            boat = (w.get("boats") or {}).get(f"0x{self.own_ship_serial:08X}") if self.own_ship_serial is not None else own_boat
            if at is not None and boat and boat.get("x") is not None:
                deck = {(boat["x"] + dx, boat["y"] + dy) for dx, dy in self._deck_offsets(int(boat.get("facing") or 0))}
                taken = {(m["x"], m["y"]) for k, m in (w.get("mobiles") or {}).items()
                         if m.get("x") is not None and combat._serial(k) != self._me_serial()} & deck
                end = (self._deck_bfs_path(at, target_xy, deck, blocked=taken, stop_dist=2) or [at])[-1]
                if max(abs(end[0] - target_xy[0]), abs(end[1] - target_xy[1])) > 2:
                    return at
        return super()._step_on_deck_toward(target_xy, own_boat=own_boat, max_steps=max_steps, allow_sidestep=allow_sidestep,
                                            stop_dist=stop_dist)

    def _me_serial(self) -> int:
        s = ((self._last_st or {}).get("world") or {}).get("self") or {}
        return combat._serial(s["serial"]) if s.get("serial") else -1

    def _raise_aspect(self, world, me, pos, now: float) -> bool:
        """Raises the tier of the aspect he wears once its XP is full and the cores and distillations are in his pack (user
        2027-01-01). The menu takes some seconds: with the ship lying still at a spot, and nobody hostile about."""
        if self.phase != "fish" or not self.helm.is_stationary(now) or self._flight is not None or self.cfg.dry_run or any(
                ocean_cheb(pos, (f.x, f.y)) <= ASPECT_CLEAR_R for f in self.foes) or any(
                m.get("notoriety") in combat.ATTACKABLE_NOTORIETY and m.get("x") is not None
                and ocean_cheb(pos, (m["x"], m["y"])) <= fc.COMBAT_RANGE for m in (world.get("mobiles") or {}).values()):
            return False
        items = world.get("items") or {}
        carried = {it.get("graphic") for _, it in combat.pack_items(items, combat.backpack(items, me) or -1)}
        name, self._aspect_full = self._aspect_full, None
        if not {ASPECT_CORE, ASPECT_DISTILLATION} <= carried:
            self._aspects_left.add(name)
            self._level_due = name
            log(f"{name} aspect: the level's XP is full: home, for the cores and distillations to raise it")
            return False
        try:
            res = aspects.upgrade(self.io, name, self.human)
        except aspects.AspectError as e:
            res = {"ok": False, "error": str(e)}
        if not res["ok"]:
            self._aspects_left.add(name)
        log(f"{name} aspect: " + (f"raised to tier {res['tier'] + 1}" if res["ok"] else f"not raised ({res.get('error')})"))
        self._job_event("aspect_raised" if res["ok"] else "aspect_not_raised", pos, aspect=name, tier=res.get("tier"), texts=res.get("texts"))
        return True

    def _mend(self, world, me, now: float) -> bool:
        """Launched again with a broken Hull: she lies at the dock till it is whole enough to sail with."""
        hull_pct = self._gauges.get("hull")
        if self._flight is not None or now - self._mend_t > MEND_MAX_S or hull_pct is not None and hull_pct >= MEND_HULL \
                or self._must_dock(world, me, now) is not None:
            self._mend_t = None
            return False
        self._set_intent("Repairing at the dock before sailing on", "dock")
        self._stop_ship(now)
        return True

    def _passes_by(self, pos, chasers) -> bool:
        """None of them is so near or so fast that we could not see her come and be docked in time."""
        return all(c.tps * self._tile_s <= SLOWER and ocean_cheb(pos, (c.x, c.y)) > WAIT_R for c in chasers) and not any(
            ocean_cheb(pos, (f.x, f.y)) <= ENGAGE_R for f in self.foes)

    def _wait_at_dock(self, pos, chasers, now: float) -> bool:
        """Lying at a dock, the crate sent, with a slow ship about: most only pass by, and docked for good the voyage would
        be over for nothing. True: still waiting. When she comes after all, or stays, the ship is docked."""
        dock, since = self._wait
        if chasers and (now - since > WAIT_MAX_S or not self._passes_by(pos, chasers)):
            log(f"{self._chaser_name or 'a player ship'} {'stays' if self._passes_by(pos, chasers) else 'comes'}: docking at {dock['name']}")
            self._wait, self._flight = None, Escape("dock", [pos], 0.0, 0.0, dock=dock)
            self.target_dock, self.want_dock_after_crate, self.phase = dock, True, "dock"
            return False
        if self.phase == "dock":
            return False                            # the crate first
        if not chasers and now - self._hunted_t >= self.cfg.evade_clear_s:
            log("nobody after us any more: the voyage goes on")
            self._wait = None
            return False
        self._set_intent(f"Lying at {dock['name']} till {self._chaser_name or 'a player ship'} is gone", "dock", spot=dock["name"])
        self._stop_ship(now)
        return True

    def _flee(self, pos, chasers, hazards, now: float, *, new: bool) -> None:
        """Plans the flight and its route."""
        was, self._flight_t = self._flight, now
        plan = self._flight = self._flee_plan(pos, chasers, hazards, now)
        if plan is not None and (new or was is None or (plan.kind, plan.dock) != (was.kind, was.dock)):
            self._say_flight(pos, plan, chasers)
        if plan is not None and self._plan_way(pos, plan, hazards):
            return
        # nowhere we are first, or no way the router knows: the legacy's legs away from her
        self._flight = plan if plan is not None and plan.kind == "open" else Escape("open", [pos], 0.0, 0.0)
        self._plan_escape(pos, [(c.x, c.y) for c in chasers], hazards, now, dist=lf.PLAYER_EVADE_DIST)

    def _plan_way(self, pos, plan: Escape, hazards) -> bool:
        """The route to a flight's end: the router's own, which knows nothing of who is where first, or one by the next
        points of the flight's way, whichever is less under fire, and then the one that keeps the longer lead."""
        points = plan.points
        if not self._plan_route(pos, points[-1], hazards):
            return False
        own = self.route, self.route_idx, self.route_goal
        fire = self._waters.under_fire(pos, own[0][own[1]:], self._tile_s)
        if fire[0] == 0.0 and -fire[1] >= plan.margin_s - LEAD_SPARE_S:
            return True
        legs, at = [], pos
        for p in points[:WAY_LEGS]:
            if p == points[-1] or not self._plan_route(at, p, hazards):
                break
            legs += self.route[self.route_idx:]
            at = p
        if legs and self._plan_route(at, points[-1], hazards):
            legs += self.route[self.route_idx:]
            if self._waters.under_fire(pos, legs, self._tile_s) < fire:
                self.route, self.route_idx = legs, 0
                return True
        self.route, self.route_idx, self.route_goal = own
        return True

    @staticmethod
    def _raced(hazards) -> list[Hazard]:
        """What a flight's route is planned with: where the ships after us will be is weighed already, and the wide berth
        other routes give them would lead the long way round."""
        return [hz for hz in hazards if not hz.kind.startswith("player_") and hz.kind != "watched_ship"]

    def _say_flight(self, pos, plan: Escape, chasers) -> None:
        near = min(ocean_cheb(pos, (c.x, c.y)) for c in chasers)
        if plan.kind == "dock":
            log(f"{self._chaser_name or 'a player ship'} {near:.0f} tiles off: running for {plan.dock['name']}, {plan.eta_s:.0f} s"
                + (f", {plan.fire_s:.0f} s of it in reach of her guns" if plan.fire_s else f", {plan.margin_s:.0f} s ahead of her guns"))
        else:
            log(f"{self._chaser_name or 'a player ship'} {near:.0f} tiles off: away over open water, good for {plan.lasts_s:.0f} s")

    def _run_for_dock(self, pos, own_boat, hazards, now: float) -> bool:
        """Sails the flight to its dock; the last of the way is the dock phases' own (_work)."""
        dock, berth = self._flight.dock, self._flight.points[-1]
        self.target_dock, self.want_dock_after_crate, self.enroute_fish_ok = dock, True, False
        self.target_spot = self.target_corpse = None
        self.phase = "to_dock"
        if self._held and ocean_cheb(pos, berth) <= DOCK_ARRIVAL_R:
            self._stop_ship(now)                    # his gumps wait for the captcha to be solved
            return True
        if not self.route and not self._plan_route(pos, berth, hazards):
            self._flight = None
            return False
        if ocean_cheb(pos, berth) <= HARBOUR_IN_R and not self._held:
            return False
        self._set_intent(f"Running for {dock['name']} from {self._chaser_name or 'a player ship'}", "to_dock", target=berth, spot=dock["name"])
        _, given_up = self._sail_along_route(pos, own_boat, hazards, now, final_arrival_r=DOCK_ARRIVAL_R)
        if given_up:
            self.helm.reset()
            self.route = []
        return True

    def _read_gauges(self, world, now: float) -> None:
        status = fc.parse_ship_status(world)
        self._falls = [f for f in self._falls if now - f[0] <= FALLS_S]
        for part, v in (("hull", status.hull_pct), ("sails", status.sails_pct), ("guns", status.guns_pct)):
            if v is not None:
                if v < self._gauges.get(part, v):
                    self._falls.append((now, part, self._gauges[part] - v))
                self._gauges[part] = v

    def _repair_at(self, world, captcha, now):
        """In a chase, the gauge that decides it first; out of one, Sails or Guns near the boarding floor before routine Hull."""
        at = super()._repair_at(world, captcha, now)
        self._read_gauges(world, now)               # (repairs come before anything else in a tick)
        if captcha is not None or len(self._gauges) < 3 or HUNTED_REPAIR == "today":
            return at
        if self._flight is None and self._wait is None:
            first = brain.boarding_repair(self._gauges)
            return at if first is None else tuple(101.0 if p == first else -1.0 for p in ("hull", "sails", "guns"))
        if HUNTED_REPAIR == "sails":
            return HULL_LOW, at[1], at[2]
        under_fire = bool(self._falls)
        under = now - self._falls[0][0] + 3.0 if under_fire else 0.0       # (the hotbar tells of them every 3 s)
        rates = {p: brain.fall_rate(sum(n for _, q, n in self._falls if q == p), under) for p in brain.REPAIRS}
        first = brain.repair_first(self._gauges, rates, self._safe_in_s(),
                                   min_share=brain.HUNTED_REPAIR_SHARE if under_fire else brain.REPAIR_SHARE,
                                   under_fire=under_fire)
        return at if first is None else tuple(101.0 if p == first else -1.0 for p in ("hull", "sails", "guns"))

    def _update_recovery(self, world, me) -> bool:
        """True while ship damage is heavy enough to hold off new Fishing Spots and cruise clear water till mended."""
        g = self._gauges
        if len(g) < 3 or not fc.healing.in_pack(world, me, fc.REPAIR_KIT_GRAPHIC):
            self._recovering = False
            return False
        if g["hull"] < RECOVER_HULL_AT or g["sails"] < RECOVER_SAILS_AT or g["guns"] < RECOVER_GUNS_AT:
            self._recovering = True
        elif (g["hull"] >= self.cfg.hull_repair_at and g["sails"] >= self.cfg.sails_repair_at
              and g["guns"] >= self.cfg.guns_repair_at):
            self._recovering = False
        return self._recovering

    def _safe_in_s(self) -> float:
        """Seconds till the ship is docked, in a flight to a dock."""
        fl = self._flight
        if self.phase == "dock" or self._wait is not None:
            return DOCKING_S
        if fl is None or fl.kind != "dock":
            return OPEN_NEED_S
        pos = self._me_and_boat(self._last_st)[1]
        return self._sea()[0].sail_s(pos, fl.points[-1], self._tile_s) + DOCKING_S

    def _aboard_gp(self, world, me) -> float:
        """The gold what the pack and the Hold carry is worth."""
        items = world.get("items") or {}
        gold = {g: 0 for g in (fs.GOLD_GRAPHIC, fs.DOUBLOON_GRAPHIC)}
        for c in (combat.backpack(items, me), self.hold_serial):
            for _, it in combat.pack_items(items, c) if c is not None else ():
                if it.get("graphic") in gold:
                    gold[it["graphic"]] += int(it.get("amount") or 1)
        return brain.hold_gp(self._nets_aboard(world, me), gold[fs.GOLD_GRAPHIC], gold[fs.DOUBLOON_GRAPHIC], 0)

    def _salvage_gp(self) -> float:
        return brain.salvage_gp(self._pending_contracts, self._pending_upgrades)

    @staticmethod
    def _tng_stop_s(dock: dict) -> float:
        return brain.TNG_DTF_STOP_S if dock.get("id") == GUILD_DOCK else brain.TNG_STOP_S

    def _tng_docks(self) -> list[tuple[dict, tuple[int, int]]]:
        _, docks = self._sea()
        return [(d, at) for d, at in docks if d.get("id") in self._guarded_docks]

    def _pick_bank_dock(self, pos, avoid_pts, can_sail_to):
        if not self._tng_planned:
            return super()._pick_bank_dock(pos, avoid_pts, can_sail_to)
        waters, _ = self._sea()
        cands = []
        for d, ap in self._tng_docks():
            way = waters.sail_s(pos, ap, self._tile_s)
            if way == math.inf:
                continue
            pen = sum(450.0 for ax, ay in avoid_pts if ocean_dist(ap, (ax, ay)) < lf.PLAYER_SPOT_AVOID_R)
            cands.append((1.5 * way + self._tng_stop_s(d) + pen, d, ap))
        for _, d, ap in sorted(cands, key=lambda c: c[0]):
            if can_sail_to(ap):
                return d, ap
        return None

    def _loss_per_s(self, now: float) -> float:
        hunted = now - max(self._hunters.values(), default=-math.inf) < brain.WARY_S
        return brain.LOSS_SEEN_PER_S if hunted else brain.LOSS_PER_S

    def _far_cost(self) -> float:
        """In haste the far side costs little more than its length; with fishing still to do on the way, what isn't done there."""
        haste = self._flight is not None or self._dodging or self._docking_for_good or self.want_dock_after_crate \
            or self._errand is not None
        return ocean_nav.FAR_COST if haste else UNFISHED_COST

    def _needs_bank(self, world, me, now):
        if self._errand is not None and self.phase == "castaway" and self._ending(world, me, now):
            self._tng_planned = False
            return False, False, ""
        need = super()._needs_bank(world, me, now)
        self._docking_for_good = need[0] and need[1]
        if need[0] and need[1]:
            self._tng_planned = False
            return need
        pos = self._me_and_boat(self._last_st)[1]
        if now - self._bank_t >= BANK_EVERY_S and pos is not None:
            self._bank_t = now
            waters, docks = self._sea()
            way = min((waters.sail_s(pos, at, self._tile_s) for _, at in docks), default=math.inf)
            tng_cands = [(waters.sail_s(pos, at, self._tile_s), self._tng_stop_s(d)) for d, at in self._tng_docks()]
            tng_way, tng_stop = min(tng_cands, key=lambda ws: 1.5 * ws[0] + ws[1], default=(math.inf, brain.TNG_STOP_S))
            left = self.cfg.max_min * 60.0 - (now - self.started_mono) if self.cfg.max_min > 0 else math.inf
            aboard = self._aboard_gp(world, me)
            salvage = self._salvage_gp()
            plan = brain.plan_bank(
                aboard, salvage,
                1.5 * way + HOME_S if way < math.inf else math.inf,
                1.5 * tng_way + tng_stop if tng_way < math.inf else math.inf,
                self._loss_per_s(now), left, rate=self._rate,
            )
            self._bank = {
                "aboard": round(aboard),
                "salvage": round(salvage),
                "contracts": self._pending_contracts,
                "upgrades": self._pending_upgrades,
                "dock_s": round(way) if way < math.inf else None,
                "tng_dock_s": round(tng_way) if tng_way < math.inf else None,
                "at": round(plan.crate_at) if plan.crate_at < math.inf else None,
                "tng_at": round(plan.tng_at) if plan.tng_at < math.inf else None,
                "salv_inc_at": round(plan.salv_inc_at) if plan.salv_inc_at < math.inf else None,
                "salv_at": round(plan.salv_at) if plan.salv_at < math.inf else None,
                "mode": plan.action,
            }
        b = self._bank
        riders_aboard = pos is not None and any(
            c.aboard and c.serial not in self.skipped_castaways
            for c in self._castaways(world, pos, self._own_ser)
        )
        can_tng = (not riders_aboard and bool(b.get("salvage"))
                   and not self._nearly_over(now, brain.TNG_STOP_S + SECOND_LEG_S))
        if need[0]:
            if can_tng and b.get("salv_inc_at") is not None and b["salvage"] >= b["salv_inc_at"]:
                self._tng_planned = True
                return True, True, f"{need[2]} + {b['salvage'] / 1000:.0f}k pending salvage (Touch-and-Go)"
            self._tng_planned = False
            return need
        if self.target_spot is not None and self.phase in ("fish", "loot_corpse"):
            return need                     # a spot begun is fished out first: left, it was sailed to and begun again
        if can_tng and b.get("mode") == "tng":
            self._tng_planned = True
            tot_k = (b["aboard"] + b["salvage"]) / 1000
            alone = b["salvage"] >= b["salv_at"]
            return (True, True,
                    f"{b['salvage'] / 1000:.0f}k pending salvage, {tot_k:.0f}k at risk (Touch-and-Go from "
                    f"{b['salv_at' if alone else 'tng_at'] / 1000:.0f}k{' of it' if alone else ''}, dock {b['tng_dock_s']} s off)")
        self._tng_planned = False
        if b.get("at") is not None and b["aboard"] >= b["at"]:
            return True, False, f"{b['aboard'] / 1000:.0f}k gold's worth aboard (from {b['at'] / 1000:.0f}k a dock {b['dock_s']} s off pays)"
        return need

    def _dock_without_dockmaster(self, dm, pos, now) -> str:
        self._flight = None                         # the next one goes elsewhere: this dock is no harbour
        return super()._dock_without_dockmaster(dm, pos, now)

    def _crate_left(self, me) -> None:
        super()._crate_left(me)
        self._bank_t = -math.inf            # what was aboard has gone: weighed again at once

    def _must_dock(self, world, me, now):
        if self._flight is not None and self._flight.kind == "dock":
            return f"{self._chaser_name or 'a player ship'} after us"
        why = super()._must_dock(world, me, now)
        return f"{LEVEL_DUE} {self._level_due} aspect" if why is None and self._level_due is not None else why

    def _home_unpack_and_dropoff(self, h: dict) -> None:
        super()._home_unpack_and_dropoff(h)
        if not self.cfg.dry_run:
            try:
                self._raise_at_home(h)
            except Exception as e:             # (as its neighbours: no step at home keeps him from sailing)
                log(f"aspect level at home skipped: {e}")

    def _raise_at_home(self, h: dict) -> None:
        """A level with all its XP is raised with the cores and distillations it takes, out of the tome (user 2027-01-01: "go
        home and get the necessary cores and distills out of the tome and level it up"). After the dropoff, which puts
        into the tome whatever of them is in the pack."""
        tome = next((s for s in (h.get("dropoff") or {}).get("steps") or () if "aspect item tome" in s["name"]), None)
        ready = next((s for s in aspects.read(self.io, self.human)["sections"].values() if s["upgrade"] is not None and s["cost"]), None)
        if tome is None or ready is None:
            return
        name = ready["aspect"]
        self._set_intent(f"Raising the {name} aspect to tier {ready['tier'] + 1}", "home")
        world = self.io.poll()[0]["world"]
        serial = combat._serial(tome["serial"])
        for c in containers_to_open(world, serial) if f"0x{serial:08X}" in world["items"] else [combat._serial(tome["in"])]:
            self.human.wait("use")
            self.io.send(actions.dclick(c))
            self.sleep(1.0)
        res = aspects.take_from_tome(self.io, serial, name, ready["cost"], self.human)
        if res["ok"]:
            res = aspects.upgrade(self.io, name, self.human)
        if not res["ok"]:
            self._aspects_left.add(name)
        self._level_due = None
        log(f"{name} aspect: " + (f"raised to tier {ready['tier'] + 1} at home" if res["ok"] else f"not raised ({res.get('error')})"))
        self._job_event("aspect_raised" if res["ok"] else "aspect_not_raised", None, aspect=name, tier=ready["tier"], cost=ready["cost"],
                        error=res.get("error"))

    def _keep_route(self, w, pos, hazards, spy, captcha_up, scan_t, spy_refreshed, now) -> None:
        if self._dodging or self._lure is not None:
            # an escape's route is its own (_plan_dodge): planned here, it would know the ships as a small cost
            if spy_refreshed:
                self.last_spy_scan_t = scan_t
            return
        super()._keep_route(w, pos, hazards, spy, captcha_up, scan_t, spy_refreshed, now)
        if spy_refreshed and self.phase == "to_spot" and self.target_spot is not None and not self._closing_in \
                and any(ocean_cheb(self._spot_goal, (f.x, f.y)) < self._keep(f) for f in self._placed()):
            # a ship by the spot has shown where it lies: another side of the spot, or none
            at = self._lie_at(pos, self.target_spot, hazards)
            if at is not None:
                self._spot_goal = at
            if at is None and self._start_lure(pos, now):
                return
            if at is None or not self._plan_route(pos, at, hazards):
                log(f"no side of Fishing Spot {self.target_spot[0]},{self.target_spot[1]} is clear of the ships by it: leaving it")
                self._abandon_spot()

    def _in_reach_s(self, pos, legs) -> float:
        """Seconds of sailing `legs` from `pos` inside a hostile ship's reach, which it is not in already."""
        foes = [f for f in self._placed() if ocean_cheb(pos, (f.x, f.y)) > ENGAGE_R]
        if not foes:
            return 0.0
        a, n_in = (float(pos[0]), float(pos[1])), 0
        for b in legs:
            dx, dy = ocean_offset(a, b)
            n = max(1, int(max(abs(dx), abs(dy)) // 2))
            for i in range(1, n + 1):
                p = a[0] + dx * i / n, a[1] + dy * i / n
                n_in += any(ocean_cheb(p, (f.x, f.y)) <= ENGAGE_R - 1 for f in foes)
            a = (float(b[0]), float(b[1]))
        return n_in * 2 * self._tile_s

    def _steer(self, cmd: str) -> None:
        """Says a steering command as a hand would: never on the heels of the last one (the helm spaces them, but for a
        `[Stop`), nor to the loop's beat."""
        if self.cfg.dry_run:
            return
        self.sleep(max(self._said_t + HAND_MIN_S - self.clock(), 0.0) + random.uniform(0.0, HAND_JITTER_S))
        boat_ctl.send_cmd(self.io, cmd)
        self._said_t = self.clock()

    def _stop_ship(self, now: float):
        if self._stowing:
            return
        cmd = self.helm.stop(now)
        if cmd:
            self._steer(cmd)

    def _sail_along_route(self, pos, boat, hazards, now: float, *, final_arrival_r: float = lf.SPOT_ARRIVAL_R):
        """(arrived, given up): the pilot's command for this tick along `self.route`."""
        if not self.route or self._server_quiet:
            return False, False
        while self.route_idx < len(self.route) - 1 and self._past(pos, self.route_idx):
            self.route_idx += 1
        last = self.route_idx == len(self.route) - 1
        if self.phase in ("to_dock", "castaway"):
            final_arrival_r = min(final_arrival_r, DOCK_ARRIVAL_R)
        if self.phase == "to_spot" and self.route[-1] == self._spot_goal:
            final_arrival_r = SPOT_ARRIVAL_R if self._empty[0] != self.target_spot else 1.0
        self._note_underway(pos, now)
        self.helm.fled = self._flight is not None and self._flight.kind == "open" and self._chaser_d <= CLOSE_QUARTERS
        act = self.helm.step(pos, int((boat or {}).get("facing") or 0), self.route[self.route_idx:],
                             arrival_r=final_arrival_r, final=last, room=self._hull_room,
                             foes=self.foes if self._lure is None or self._lure.stage == "round" else [],
                             open_water=self.om.clearance_tiles(*pos) >= OPEN_TILES, now=now)
        boxed = self.helm.boxed_t is not None and now - self.helm.boxed_t >= BOXED_CALL_S
        if boxed and not self._boxed_told:
            log(f"boxed in at {pos[0]},{pos[1]}: no room to move the ship")
            self._juncture("stuck_at_sea", "attention", f"{self.cfg.ship_name} is boxed in at {pos[0]},{pos[1]}: no room "
                           "to move a tile; waiting for a gap", pos=list(pos), phase=self.phase)
        self._boxed_told = boxed
        if act.command:
            self._steer(act.command)
        if self._said is not None and now - self._ai_t >= AI_EVERY_S:
            self._with_ai(*self._said[0], **self._said[1])
        if act.stalled and self.cfg.dry_run:
            self.helm.reset()
        elif act.stalled:
            self.stats.stalls += 1
            log(f"helm stall {self.helm.stall_count} at {pos[0]},{pos[1]} ({self.phase})")
            if self.helm.stall_count >= lf.STALL_ABORT_LIMIT:
                return False, True
            # (the legs of an escape from a player ship each keep off it, a way planned to their end would not)
            if self.route_goal is not None and not self._escape_route:
                self._plan_route(pos, self.route_goal, hazards + self.helm.blocked_hazards(now))
        if act.arrived and last:
            self.route, self.route_idx = [], 0
            return True, False
        return False, False

    # ------------------------------------------------------------ what the Live page shows of it
    def _with_ai(self, *a, **kw):
        """The intent, with what the pilot weighs in `ai`; said again every AI_EVERY_S under way."""
        self._said, self._ai_t = (a, kw), self.clock()
        self._say_intent(*a, **kw, ai=self._ai())

    def _ai(self) -> dict:
        """viz/src/types.ts FishingAi."""
        look = self.helm.look

        def thin(way):
            return [[int(x), int(y)] for x, y in way[::3]] + ([[int(way[-1][0]), int(way[-1][1])]] if len(way) % 3 != 1 else [])
        helm = {"cmd": look.command, "chosen": thin(look.chosen) if look.chosen else [],
                "rejected": [thin(w) for w in look.rejected]}
        if self.route:
            helm["pose"] = [int(self.route[-1][0]), int(self.route[-1][1]), self._helm_facing & 6]
        fishing = self.phase in ("sail", "to_spot", "fish", "fight", "loot_corpse")
        ai: dict = {"helm": helm, "bank": self._bank, "tour": self._tour if fishing else [], "options": self._options if fishing else [],
                    "rate": round(self._rate, 1)}
        fl = self._flight
        if fl is not None and fl.points:
            sailed = [*self.route[self.route_idx::4], self.route[-1]] if self.route else fl.points
            ai["escape"] = {"kind": fl.kind, "to": [int(v) for v in fl.points[-1]], "dock": fl.dock["name"] if fl.dock else None,
                            "margin_s": round(fl.margin_s), "fire_s": round(fl.fire_s), "eta_s": round(fl.eta_s),
                            "lasts_s": round(fl.lasts_s), "way": [[int(x), int(y)] for x, y in sailed]}
        if self._lure is not None:
            ai["lure"] = {"stage": self._lure.stage, "foe": [round(v) for v in self._lure.foe], "spot": [int(v) for v in self._lure.spot],
                          "drawn": [[round(x), round(y)] for x, y in self._lure.track]}
        return ai

    def _past(self, pos, i: int) -> bool:
        """Waypoint `i` is reached, or lies behind us on the way to the one after it."""
        a, b = self.route[i], self.route[i + 1]
        if ocean_dist(pos, a) <= lf.WAYPOINT_ARRIVAL_R:
            return True
        lx, ly = ocean_offset(a, b)
        px, py = ocean_offset(a, pos)
        n2 = lx * lx + ly * ly
        along = (px * lx + py * ly) / n2 if n2 else 0.0
        return along > 0 and math.hypot(px - along * lx, py - along * ly) <= lf.WAYPOINT_ARRIVAL_R

    # ------------------------------------------------------------ Fishing Spots
    def _arrow(self) -> tuple[int, int] | None:
        """The Fishing Spot the last click on Track has the arrow point at: its exact place. None for one on the far side."""
        a = (self._last_st["world"].get("tracking") or {}).get("arrow")
        return (int(a["x"]), int(a["y"])) if a and "fishing spot" in (a.get("text") or "").lower() and not far_side(a["y"]) else None

    def _detour_s(self, pos, spot, toward) -> float:
        """Seconds `spot` costs on the way from `pos` to `toward`, all by water: a spot over a headland is not on the way,
        and where the way leads round one the spots along it are. inf for one that brings us no nearer: each priced from where we
        are, a row of short detours led away from the town for good (user 2027-01-02: with a castaway for Terran aboard, from 248
        tiles off it to 780 in 35 minutes)."""
        waters, _ = self._sea()
        straight, left, there = (waters.sail_s(a, b, self._tile_s, dear=True) for a, b in ((pos, toward), (spot, toward), (pos, spot)))
        if straight == math.inf or straight - left < max(NEARER_S, NEARER_SHARE * there):
            return math.inf
        return max(0.0, there + left - straight) + LIE_TO_S

    def _detour_pays(self, stop: brain.Stop, detour_s: float) -> bool:
        st, now = self._last_st, self.clock()
        riders = sum(c.aboard and c.serial not in self.skipped_castaways
                     for c in self._castaways(st["world"], self._me_and_boat(st)[1], self._own_ser))
        at_risk = self._bank.get("aboard", 0) + self._bank.get("salvage", 0)
        price = brain.wait_gp_s(at_risk, self._loss_per_s(now), riders, rate=self._rate)
        return stop.value > price * (stop.service_s + detour_s)

    def _try_enroute_fishing_spot(self, world, pos, dest_xy, spy, hazards, now) -> bool:
        """A spot on the way to a dock or a castaway's town, when it is worth what it costs of the way."""
        if self._recovering or self._errand is not None or ocean_dist(pos, dest_xy) <= lf.ENROUTE_MIN_DEST_DIST:
            return False
        at = self._arrow()
        if at is not None and not any(ocean_dist(at, p) <= 24.0 for p in self.recent_spots) and not self._near_player_hazard(at, hazards):
            extra = self._detour_s(pos, at, dest_xy)
            if self._detour_pays(brain.spot_stop(at, brain.SPOT_THROWS, brain.THROW_S), extra):
                if self._plan_route(pos, self._spot_standoff_goal(pos, at, hazards), hazards):
                    self.target_spot, self.enroute_spot_active, self.phase = at, True, "to_spot"
                    log(f"en-route Fishing Spot {at} ({ocean_cheb(pos, at):.0f}t, +{extra:.0f} s)")
                    return True
                self._unreachable_spot(at)
        # the click on Track is the legacy's (the arrow has had its turn)
        return super()._try_enroute_fishing_spot({**world, "tracking": None}, pos, dest_xy, spy, hazards, now)

    def _pick_spot(self, spy, origin, *, recent_spots=(), ship_hazards=(), toward=None, **_):
        """The row of the spot to track: the first of the tour that brings the most over what its time earns otherwise;
        with `toward`, the nearest of those worth their detour on the way there. By where the belief has them, each with a
        place to lie out of every hostile ship's reach. None too when the arrow points at it already: a click would bring
        the same arrow, for ever where the caller has its reasons not to follow it."""
        if self._recovering:
            self._tour, self._options = [], []
            return None
        rows, stops, places, first = [], [], [], []
        tracks, arrow, tracked = self.belief.spots(), self._arrow(), None
        players = [hz for hz in ship_hazards if hz.kind.startswith("player_")]
        watched = [hz for hz in ship_hazards if hz.kind == "watched_ship"]
        waters, _ = self._sea()
        for r in spy.rows:
            if r.kind != "fishing_spot":
                continue
            guess = r.est_pos(origin)
            tr = min((t for t in tracks if abs(t.distance - r.distance) <= 2),
                     key=lambda t: ocean_dist(t.mean(), guess), default=None)
            at, spread = (tr.mean(), tr.spread()) if tr is not None else (guess, r.distance * 0.25)
            if tr is not None:
                tracks.remove(tr)               # two spots may be as far off as each other: a track for each
            if arrow is not None and abs(ocean_cheb(origin, arrow) - r.distance) <= 2 and ocean_dist(arrow, at) <= 2.0 * spread + 8.0:
                at, spread, tracked, arrow = arrow, 0.0, arrow, None
            if far_side(at[1]) or self._near_boss(at) or any(ocean_dist(at, p) <= 28.0 for p in recent_spots):
                continue
            if any(ocean_dist(at, (hz.x, hz.y)) < lf.PLAYER_SPOT_AVOID_R for hz in players) or \
                    any(ocean_dist(at, (hz.x, hz.y)) < WATCH_R for hz in watched):
                continue
            if spread <= PINNED_TILES and self._lie_at(origin, at, ()) is None:
                continue
            s = time_to(*ocean_offset(origin, at), self._helm_facing & 6, self.helm.slow)
            s += 4.0 * sum(ocean_dist(at, (hz.x, hz.y)) < hz.radius for hz in ship_hazards if hz.kind in ("npc_ship", "npc_region"))
            place = int(at[0]), int(at[1])
            stop = brain.spot_stop(place, brain.SPOT_THROWS, brain.THROW_S)
            if toward is not None:
                extra = self._detour_s(origin, place, toward) if place != tracked else math.inf
                if not self._detour_pays(stop, extra):
                    continue
                s = extra + 0.35 * s
            rows.append(r)
            places.append(place)
            stops.append(stop)
            first.append(s)
        keep = sorted(range(len(rows)), key=first.__getitem__)[:brain.TOUR_MAX]
        rows, stops, places, first = ([v[i] for i in keep] for v in (rows, stops, places, first))
        if not rows:
            self._tour, self._options = [], []
            return None
        if toward is not None:
            self._tour, self._options = [places[0]], []
            return rows[0]
        first = [max(s, waters.sail_s(origin, at, self._tile_s)) for s, at in zip(first, places)]
        between = [[0.0 if i == j else waters.sail_s(places[i], places[j], self._tile_s) + LIE_TO_S for j in range(len(rows))]
                   for i in range(len(rows))]
        bound = None
        if self.phase == "to_spot" and self.target_spot is not None:
            near = min(places, key=lambda p: ocean_cheb(p, self.target_spot))
            bound = near if ocean_cheb(near, self.target_spot) <= 24 else None
        order = brain.tour(stops, first, between, rate=self._rate, bound_for=bound)
        self._tour = [places[i] for i in order]
        self._options = sorted(({"at": list(places[i]), "gp_s": round(stops[i].value / (stops[i].service_s + first[i]), 1)}
                                for i in range(len(rows)) if first[i] < math.inf), key=lambda o: -o["gp_s"])[:3]
        return rows[order[0]] if order and places[order[0]] != tracked else None

    def _lie_at(self, pos, spot, hazards, *, near: int = SPOT_NEAR, far: int = SPOT_FAR) -> tuple[int, int] | None:
        """Where our ship lies to fish `spot`: soonest reached, close by, and KEEP_R from every hostile ship. None when
        there is no such water."""
        r = far
        dx, dy = np.meshgrid(np.arange(-r, r + 1), np.arange(-r, r + 1))
        d = np.maximum(np.abs(dx), np.abs(dy))
        ok = (d >= near) & (np.hypot(dx, dy) <= far + 0.5)     # (the throw is given up beyond that: _work)
        dx, dy, d = dx[ok], dy[ok], d[ok]
        sx, sy = int(round(spot[0])), int(round(spot[1]))
        x, y = sx + dx, sy + dy
        cell = self.om.cell
        cx, cy = np.clip(x // cell, 0, self.om.w - 1), np.clip(y // cell, 0, self.om.h - 1)
        water = self.om.clearance[cy, cx] >= 2
        if self.om.wraps:                       # on the spot's own side of the seam: nothing is seen across it
            water &= (x < ocean_nav.WRAP_EAST_X) & (x >= ocean_nav.WRAP_WEST_X)
        if self.om.wraps_ns:
            water &= (y < ocean_nav.WRAP_SOUTH_Y) & (y >= ocean_nav.WRAP_NORTH_Y)
        for hz in hazards:
            if hz.hard and hz.kind != "fishing_spot":
                hx, hy = ocean_offset((sx, sy), (hz.x, hz.y))
                if max(abs(hx), abs(hy)) <= hz.radius + far + 2:
                    water &= np.hypot(dx - hx, dy - hy) > hz.radius + 2

        # clear of each ship by where it seems to be, and the better the more there is to spare for a wrong guess and for
        # where the ship comes to lie
        ok, short = water, np.zeros(len(dx))
        for f in self.foes:
            fx, fy = ocean_offset((sx, sy), (f.x, f.y))
            d_foe = np.maximum(np.abs(dx - fx), np.abs(dy - fy))
            if f.spread <= SURE_TILES:
                ok = ok & (d_foe >= self._keep(f))
            short = np.maximum(short, KEEP_R + SPOT_ARRIVAL_R + f.spread - d_foe)
        if not ok.any():
            return None
        px, py = ocean_offset((sx, sy), pos)
        way = np.maximum(np.abs(dx - px), np.abs(dy - py)) * self._tile_s
        score = np.where(ok, way + 0.35 * (d - near) + SHORT_COST_S * short - 0.3 * np.minimum(self.om.clearance[cy, cx], 4), np.inf)
        i = int(np.argmin(score))
        return int(x[i]), int(y[i])

    def _spot_standoff_goal(self, pos, spot_xy, hazards, **_) -> tuple[int, int]:
        at = None
        if self._empty[0] == spot_xy:
            # lain at a tile or two short of a far berth, its props were out of reach: nearer this time
            at = self._lie_at(pos, spot_xy, hazards, far=SPOT_FAR - 2)
        if at is None:
            at = self._lie_at(pos, spot_xy, hazards)
        if at is None:
            # nowhere out of reach: the route there is judged by what it costs (_plan_route)
            at = super()._spot_standoff_goal(pos, spot_xy, hazards)
            if any(ocean_cheb(at, (f.x, f.y)) < self._keep(f) for f in self._placed()):
                at = (int(spot_xy[0]), int(spot_xy[1]))
        self._spot_goal = at
        return at

    def _can_fish_here(self, w, pos, s_xy) -> bool:
        return super()._can_fish_here(w, pos, s_xy) and not any(ocean_cheb(pos, (f.x, f.y)) < KEEP_R for f in self.foes)

    def _patrol_to(self, pos, hazards) -> tuple[int, int] | None:
        """The leg that shows the most water not searched lately for its time, clear of the ships where it can be, of those a
        route leads to: `reachable` knows nothing of the walls and houses (live 2027-01-02 00:18:38: off Anchor's Rest the two
        best lay behind SERVER_WALLS, were picked in turn, and she lay there for four and a half minutes). None ends on the far
        side; a ship that lies there goes back to ours, the nearest way."""
        t, radius = self.wall(), self.belief.other_radius or 160
        far = far_side(pos[1])
        legs = [(-ocean_cheb(pos, at), at) for at in self.om.ways_home(pos)] if far else []
        x_max, y_max = self.om.w * self.om.cell, self.om.h * self.om.cell
        for dist in () if far else PATROL_DISTS:
            for k in range(16):
                dx, dy = dist * math.cos(k * math.pi / 8), dist * math.sin(k * math.pi / 8)
                x, y = self.om.place(pos[0] + dx, pos[1] + dy)
                if far_side(y) or not (0 <= x < x_max and 0 <= y < y_max) or not self.om.is_sailable(x, y, 3) \
                        or not self.om.reachable(pos, (x, y)):
                    continue
                if any(ocean_dist((x, y), v) < 20 for v in self.visited_patrol[-3:]):
                    continue                # one we were at
                new = self.belief.coverage.fresh((x, y), radius, t, worth=self._rich)
                s = new / (dist * self._tile_s + PATROL_START_S)
                if any(ocean_dist((x, y), (hz.x, hz.y)) < hz.radius for hz in hazards):
                    s -= 1.0
                legs.append((s, (int(x), int(y))))
        legs.sort(key=lambda leg: -leg[0])
        now = self.clock()
        for _, xy in legs:
            if self._plan_route(pos, xy, hazards):
                self._no_leg_t = None
                if far:
                    log(f"at {pos[0]},{pos[1]}, south of all we fish: back to our side by {xy[0]},{xy[1]}")
                return xy
        if self._no_leg_t is None:
            self._no_leg_t = now
        elif now - self._no_leg_t >= NO_LEG_S:
            self._no_leg_t = math.inf           # said once
            why = f"no way to any of the {len(legs)} places to search from here for {NO_LEG_S:.0f} s"
            log(f"lying still at {pos[0]},{pos[1]}: {why}")
            self._juncture("stuck_at_sea", "attention", f"{self.cfg.ship_name} lies still at {pos[0]},{pos[1]}: {why}",
                           pos=list(pos), why=why, phase=self.phase)
        return None

    def _work(self, st, me, pos, s_xy, own_ser, own_boat, spy, hazards, captcha_up, captcha_stop, now) -> str:
        if self._mend_t is not None and self._mend(st["world"], me, now):
            return self.phase
        if self._aspect_full is not None and not captcha_up and self._raise_aspect(st["world"], me, pos, now):
            return self.phase
        recovering = self._update_recovery(st["world"], me)
        if recovering and self.phase == "to_spot" and self.target_spot is not None:
            log(f"holding off Fishing Spot {self.target_spot[0]},{self.target_spot[1]} until ship damage is mended")
            self.target_spot = None
            self._closing_in = self.enroute_spot_active = False
            self.fisher.reset()
            self.route, self.route_idx, self.route_goal = [], 0, None
            self.phase = "sail"
        was, spot, throws = self.phase, self.target_spot, self.fisher.throws
        if now - self.sustain.last_action_t < fc.ACTION_GAP_S:
            self._item_used = True          # the server refuses a net clicked this soon after a potion
        if not captcha_up:
            self._end_at_castaways_town(st["world"], me, pos, own_ser, hazards, now)
        st_work = ({**st, "world": {**st["world"], "tracking": None}}
                   if recovering and self.phase == "sail" or self._arrow() is None else st)
        res = super()._work(st_work, me, pos, s_xy, own_ser, own_boat, spy, hazards, captcha_up, captcha_stop, now)
        if self._recovering and self.phase == "sail" and len(self._gauges) == 3:
            g = self._gauges
            self._set_intent(f"Mending ship damage (Hull {g['hull']:.0f}% Sails {g['sails']:.0f}% Guns {g['guns']:.0f}%)",
                             "sail", target=self.route_goal)
        if was == "fight" and self.phase == "fight" and not captcha_up:
            self._throw_in_fight(st["world"], me, pos, s_xy, own_ser, now)
        if self.fisher.throws > throws:
            # and a potion this soon after a net: of 24 items used within 0.45 s of one in five captures all were refused,
            # and a heal potion taken for drunk is not tried again for 10 s
            self.sustain.last_action_t = self.clock()
        if was == "fish" and self.phase == "to_spot" and self.target_spot == spot and self.fisher.throws == throws:
            n = self._empty[1] + 1 if self._empty[0] == spot else 1
            self._empty = spot, n
            if n >= EMPTY_MAX:
                log(f"nothing to throw at from here at Fishing Spot {spot[0]},{spot[1]}, {n} times: leaving it")
                self._abandon_spot()
                return self.phase
        return res

    def _end_at_castaways_town(self, w, me, pos, own_ser, hazards, now) -> None:
        """A voyage that ends with a castaway aboard ends by way of his town, where that is no more out of the way than he is
        worth: docked with him aboard he is lost. He goes home in the town's guard zone, never at its dock by any capture
        (live 2027-01-01 18:06: docked at Horseshoe Bay with two aboard, both lost); a town whose zone isn't known has only that."""
        if self.phase == "castaway" and self._errand is not None:
            return
        self._errand = None
        if self.phase not in ("sail", "to_spot", "fish", "castaway", "loot_corpse") or self._flight is not None:
            return
        riders = [c for c in self._castaways(w, pos, own_ser) if c.serial not in self.skipped_castaways]
        if not any(c.aboard for c in riders) or not self._ending(w, me, now):
            return
        self._docking_for_good = True
        if self.phase == "fish" and self._spawned_spot_xy == self.target_spot and not all(c.aboard for c in riders):
            return                              # another one to take aboard here first
        waters, docks = self._sea()

        def home_s(at) -> float:
            return min((waters.sail_s(at, d, self._tile_s) for _, d in docks), default=math.inf)
        nearest, ways = home_s(pos), []
        for c in riders:
            town = self.castaway_towns.get(c.serial) or c.town
            if not c.aboard or not town:
                continue
            at = next(iter(self._landings(c, town, pos)), None)
            if at is not None:
                ways.append((waters.sail_s(pos, at, self._tile_s) + home_s(at), 0, c, town, None))
            elif not self._stops_tried[c.serial] and not self._places.of(town):
                ways += [(waters.sail_s(pos, at, self._tile_s), 1, c, town, (d, at)) for d, at in self._town_docks(c)]
        for way, _, c, town, dock in sorted(ways, key=lambda v: v[:2]):
            if way - nearest > brain.CASTAWAY_GP / self._rate:
                return
            if dock is None:
                if self._start_castaway_delivery(c, town, pos, hazards):
                    log(f"the voyage ends by way of {town}'s guard zone, {way - nearest:.0f} s round, for the castaway bound for it")
                    self._errand = c.serial
                    self.enroute_spot_active, self.target_corpse, self.enroute_fish_ok = False, None, False
                    return
            elif self._route_to(pos, dock[1], hazards):
                log(f"the voyage ends: docking at {dock[0]['name']}, {way - nearest:.0f} s farther than the nearest, for the castaway bound for it")
                self.target_dock, self.want_dock_after_crate, self.enroute_fish_ok = dock[0], True, False
                self.enroute_spot_active, self.target_corpse, self.target_spot = False, None, None
                self.fisher.reset()
                self.phase = "to_dock"
                return

    def _ending(self, w, me, now: float) -> bool:
        """The ship is to be docked for good, and not in haste."""
        why = self._must_dock(w, me, now)
        return why is not None and why.startswith(("shift limit", "low supplies", LEVEL_DUE)) and "spyglass" not in why

    def _throw_in_fight(self, w, me, pos, s_xy, own_ser, now) -> None:
        """The nets go on flying while he shoots: a throw costs him no shot (245 of them between two shots in five captures,
        2.18 s apart as ever and as hard). Not with him or the ship in trouble or a dock to go to, and not at a Castaway's
        spot before he is aboard: the throw that fishes it out deletes him."""
        if (self._fight_from != "fish" or self.target_spot is None or self._spot_done or self.fisher.fished_out
                or self.fisher.need_closer or now < self.fisher.next_throw_t or self._item_used
                or self._flight is not None or self._dodging):
            return
        s = w.get("self") or {}
        hits, top = s.get("hits"), s.get("hits_max")
        if not hits or not top or hits < FIGHT_THROW_HITS * top or self._hull_share() < FIGHT_THROW_HITS:
            return
        up = sum(1 for m in (w.get("mobiles") or {}).values()
                 if m.get("notoriety") in combat.ATTACKABLE_NOTORIETY and (m.get("graphic") or 0) not in fc.HUMAN_BODY_GRAPHICS
                 and m.get("x") is not None and (m.get("z") or 0) < 0 and ocean_cheb(pos, (m["x"], m["y"])) <= fc.COMBAT_RANGE)
        if up > FIGHT_THROW_MOBS or self._must_dock(w, me, now) is not None:
            return
        if self.cfg.rescue_castaways and any(not c.aboard and c.serial not in self.skipped_castaways
                                             for c in self._castaways(w, pos, own_ser)):
            return
        prop = self.fisher.next_throw(w, s_xy, now, spot_pos=self.target_spot)
        if prop is not None and not self.cfg.dry_run:
            self.io.send(actions.dclick(prop))

    def _castaways(self, world, pos, own_ser):
        """Of two aboard the one whose town is nearer comes first: he is the one brought home."""
        found = super()._castaways(world, pos, own_ser)
        if sum(c.aboard for c in found) > 1:
            found.sort(key=lambda c: (not c.aboard, self._town_s(c, pos) if c.aboard else 0.0))
        return found

    def _town_docks(self, ca) -> list[tuple[dict, tuple[int, int]]]:
        town = (self.castaway_towns.get(ca.serial) or ca.town or "").lower()
        return [(d, at) for d, at in self._sea()[1] if town and town in d["name"].lower()]

    def _town_s(self, ca, pos) -> float:
        town = self.castaway_towns.get(ca.serial) or ca.town or ""
        at = [xy for xy, _ in self._places.of(town)] or [xy for _, xy in self._town_docks(ca)]
        return min((self._sea()[0].sail_s(pos, xy, self._tile_s) for xy in at), default=math.inf)

    def _landings(self, ca, town, pos) -> list[tuple[int, int]]:
        """The places for him not tried yet: where somebody of his town went home first, the nearest first."""
        last, made = self._stop_made.get(ca.serial), self._castaway_stops.get(ca.serial, 0)
        tried = self._stops_tried.setdefault(ca.serial, [])
        if last is not None and made > last[1]:
            del self._stop_made[ca.serial]
            tried.append(last[0])
            if last[0] is not None:
                self._places.note(self.wall(), town, last[0], False)
        sea = self._sea()[0]
        return [xy for _, _, xy in sorted((not worked, sea.sail_s(pos, xy, self._tile_s), xy)
                                          for xy, worked in self._places.of(town) if xy not in tried)]

    def _castaway_stop(self, ca, town, pos, hazards):
        """A place where his like have gone home; his town's dock only when none is known, or a guessed one was wrong."""
        at = next((xy for xy in self._landings(ca, town, pos) if self._route_to(pos, xy, hazards)), None)
        stop = (None, at) if at is not None else None
        if stop is None and None not in self._stops_tried[ca.serial] and not any(worked for _, worked in self._places.of(town)):
            stop = self._castaway_dock_stop(town, pos, hazards)
            if stop is None:
                return None
        if stop is None:
            self._castaway_off(ca, town)
            return None
        self._stop_made[ca.serial] = at, self._castaway_stops.get(ca.serial, 0)
        return stop

    def _note_landing(self, town: str, st, t: float) -> None:
        """He has gone home here: the place to sail to lies a little past the line he was taken over."""
        pos = self._me_and_boat(st)[1] if st else None
        if pos is None:
            return
        at, was = pos, self._helm_pos
        if was is not None and was != pos and ocean_cheb(was, pos) < 40:
            n = ocean_cheb(was, pos)
            dx, dy = (d / n for d in ocean_offset(was, pos))
            for i in range(1, LANDING_PAST + 1):
                on = self.om.place(round(pos[0] + dx * i), round(pos[1] + dy * i))
                if not self.om.is_sailable(*on):
                    break
                at = on
        self._places.note(t, town, (int(at[0]), int(at[1])), True)

    def _start_castaway_delivery(self, ca, town, pos, hazards) -> bool:
        if not super()._start_castaway_delivery(ca, town, pos, hazards):
            return False
        dm = self.castaway_dock                     # None: bound for the guard zone, where he goes home if not at the dock
        if dm is not None and ocean_dist(pos, (dm["x"], dm["y"])) <= 20:
            n = self._deliveries[ca.serial] = self._deliveries.get(ca.serial, 0) + 1
            if n > DELIVERY_TRIES:
                log(f"castaway 0x{ca.serial:08X} stays aboard at {dm['name']}: no more tries")
                self.skipped_castaways.add(ca.serial)
        return True

    # ------------------------------------------------------------ NPC ships
    def _avoid_npcs(self, pos, own_boat, hazards, now: float) -> bool:
        """A hostile ship about to come for us, or after us: under way the route and the pilot keep off it; a ship lying
        at its work goes round the spot, or runs until the last of them has let go. A ship held by a captcha isn't
        under way, whatever its phase: it runs."""
        if self._lure is not None:
            return self._draw_off(pos, own_boat, hazards, now)
        if self._flight is not None:
            return False                            # the last of the way into a dock from a player ship: no turning back
        dock = self.target_dock
        near = [f for f in self.foes if ocean_cheb(pos, (f.x, f.y)) <= (
            CLEAR_R if self._dodging else ENGAGE_R + (f.vx != 0 or f.vy != 0))]
        docking = self.phase == "dock" or (self.phase == "to_dock" and dock is not None and not self._held
                                           and ocean_cheb(pos, (dock["x"], dock["y"])) <= lf.DOCK_RUN_R
                                           and not (near and not self._dodging and now >= self._press_on_until
                                                    and self._squeezed(pos, near)))
        if not near or docking:
            if self._dodging:
                self._dodging, self._dodge_goal = False, None
                self.route, self.route_idx, self.route_goal = [], 0, None
            return False
        if not self._dodging:
            self._box = None
            bound = self.route[-1] if self.route else None
            tight = not self._held and self._squeezed(pos, near) and now >= self._press_on_until
            if tight:
                self._turnbacks = [t for t in self._turnbacks if now - t < TURNBACK_S] + [now]
                if len(self._turnbacks) >= TURNBACK_MAX:
                    self._turnbacks = []
                    if self.phase == "castaway" and self.castaway_serial is not None:
                        # nothing that is worth being shut in with it between the shores for
                        log("an NPC ship holds the way to the castaway's town: delivery off")
                        self.skipped_castaways.add(self.castaway_serial)
                    else:
                        self._press_on_until = now + TURNBACK_S
                log(f"no room past an NPC ship ahead at {pos[0]},{pos[1]}: turning back ({self.phase})")
            if not (tight or self._held):
                if self.phase in ("sail", "to_dock", "castaway") and bound is not None:
                    return False
                if self.phase == "to_spot" and self._spot_goal is not None and self.route \
                        and all(ocean_cheb(self._spot_goal, (f.x, f.y)) >= KEEP_R for f in self.foes):
                    return False
                if self.target_spot is not None and self.phase in ("fish", "fight", "to_spot") \
                        and self._move_round(pos, hazards):
                    return False
                if self.target_spot is not None and self.phase in ("fish", "to_spot") and self._start_lure(pos, now):
                    return self._draw_off(pos, own_boat, hazards, now)
            self._dodging = True
            self._sectors.npc.append(pos)
            self._dodge_goal, self._dodge_plan_t = None, -math.inf
            if self.target_spot is not None:
                log(f"leaving Fishing Spot {self.target_spot[0]},{self.target_spot[1]}: an NPC ship "
                    f"{min(ocean_cheb(pos, (f.x, f.y)) for f in near):.0f} tiles off")
                self._abandon_spot()
            self.target_corpse = None
            self.phase = "sail"
        since = now - self._dodge_plan_t
        if (since >= ESCAPE_RETRY_S if self._dodge_goal is None else not self.route or since >= ESCAPE_PLAN_S):
            self._plan_dodge(pos, hazards, now)
        if self._dodge_goal is None:
            if self._boxed_in(pos, now):
                return False
            self._set_intent(f"Steering clear of NPC ship ({len(near)}): no water to run to", "sail")
            return False                        # nowhere to run: go on with the work rather than lie under fire idle
        if self._boxed_in(pos, now):
            return False                        # the dock phase takes it from here
        self._set_intent(f"Steering clear of NPC ship ({len(near)})", "sail", target=self._dodge_goal)
        arrived, given_up = self._sail_along_route(pos, own_boat, hazards, now, final_arrival_r=8.0)
        if arrived or given_up:
            self._dodge_goal, self._dodge_plan_t = None, -math.inf
            if given_up:
                self.helm.reset()
        return True

    def _start_lure(self, pos, now: float) -> bool:
        """Begins to draw a hostile ship off our spot, if that is asked for, it can be done and there is no other spot: it
        takes as long as most spots lie apart."""
        spot = self.target_spot
        if not LURE or self._held or spot is None or not self.foes or self._lured == spot:
            return False
        foe, *others = sorted(self._placed(), key=lambda f: ocean_cheb(spot, (f.x, f.y))) or [None]
        if foe is None or any(ocean_cheb(t.mean(), spot) > 24 and not any(ocean_dist(t.mean(), p) <= 28 for p in self.recent_spots)
                              for t in self.belief.spots()):
            return False
        why = Lure.fits(spot, (foe.x, foe.y), [(f.x, f.y) for f in others], hull=self._hull_share(), our_tps=1 / self._tile_s,
                        its_tps=SPEED_TPS.get(hull_class(foe.name) or "", 9.0))
        self._lured = spot                          # once a spot
        if why is not None:
            log(f"not drawing {foe.name or 'the ship'} off Fishing Spot {spot[0]},{spot[1]}: {why}")
            return False
        log(f"drawing {foe.name or 'a ship'} off Fishing Spot {spot[0]},{spot[1]}")
        self._lure = Lure(spot, (foe.x, foe.y), now)
        self.phase, self._closing_in = "to_spot", False
        self.route, self.route_idx, self.route_goal = [], 0, None
        return True

    def _draw_off(self, pos, own_boat, hazards, now: float) -> bool:
        """One tick of the lure; the spot is sailed to again, or left, at its end."""
        lure, spot = self._lure, self.target_spot
        foe = min(self.foes, key=lambda f: ocean_cheb(lure.foe, (f.x, f.y)), default=None)
        at = self._lie_at(pos, spot, hazards) if foe is not None else None
        if foe is None:
            order = lure.off("it is out of sight")
        elif self._held:
            order = lure.off("a captcha is up")
        else:
            order = lure.step(pos, (foe.x, foe.y), now, far_side_clear=at is not None, hull=self._hull_share())
        if lure.stage in ("done", "off"):
            self._lure = None
            self.route, self.route_idx, self.route_goal = [], 0, None
            self._job_event("npc_lure", pos, result=lure.stage, why=order.why, s=round(now - lure.t0))
            log(f"the lure {'worked' if lure.stage == 'done' else 'is off: ' + order.why} after {now - lure.t0:.0f} s")
            self._spot_goal = at
            if at is None or not self._plan_route(pos, at, hazards):
                self._abandon_spot()
            return False
        self._set_intent(f"Drawing an NPC ship off the spot: {order.why}", "to_spot", target=spot)
        if order.to is None:
            self._stop_ship(now)
            self.route = []
            return True
        to = (int(order.to[0]), int(order.to[1]))
        if order.routed:
            if not self.route or ocean_cheb(self.route[-1], to) > 6:
                if not self._plan_route(pos, to, hazards):
                    lure.off("no way round it")
                    return True
        elif not self.om.is_sailable(*to, 2):
            lure.off("no water to draw it into")
            return True
        else:
            self.route, self.route_idx, self.route_goal = [to], 0, to
        self._sail_along_route(pos, own_boat, hazards, now, final_arrival_r=1.0)
        return True

    def _squeezed(self, pos, near) -> bool:
        """The way ahead passes close by one of the ships coming for us with no room to give way: between it and a pier, or
        between two of them, the ship is caught for good."""
        crowd = sum(ocean_cheb(pos, (f.x, f.y)) <= CROWD_R for f in self.foes) >= 2
        a, left = (float(pos[0]), float(pos[1])), SQUEEZE_AHEAD
        for b in self.route[self.route_idx:]:
            dx, dy = ocean_offset(a, b)
            n = max(1, int(max(abs(dx), abs(dy)) // 4))
            for i in range(1, n + 1):
                p = a[0] + dx * i / n, a[1] + dy * i / n
                if (crowd or self.om.clearance_tiles(*p) <= SQUEEZE_TILES) and any(ocean_cheb(p, (f.x, f.y)) <= SQUEEZE_R for f in near):
                    return True
                left -= 4
                if left <= 0:
                    return False
            a = (float(b[0]), float(b[1]))
        return False

    def _boxed_in(self, pos, now: float) -> bool:
        """Under fire and not getting away, with a Dockmaster beside us: the ship is docked, which ends the voyage with
        everything safe. (Two hulls can close on a ship that lies at a dock; no helm gets it out then.)"""
        if self._box is None or ocean_cheb(pos, self._box[0]) > BOXED_TILES:
            self._box = pos, now
        if now - self._box[1] < BOXED_S:
            return False
        dm = boat_dock.is_friendly_dockmaster_nearby(
            self._last_st["world"], pos, mem_con=self.mem.con if self.mem else None, max_dist=11.0, exclude_lawless=True)
        if dm is None:
            return False
        log(f"boxed in by NPC ships beside {dm['name']}: docking here")
        self._job_event("boxed_in", pos, dock=dm["name"])
        self.target_dock, self.want_dock_after_crate = dm, True
        self._dodging, self._dodge_goal, self._box = False, None, None
        self._stop_ship(now)
        self.phase = "dock"
        return True

    def _move_round(self, pos, hazards) -> bool:
        """To the side of our spot that the ships coming near don't reach. False: there is none."""
        spot = self.target_spot
        n = self._reposed[1] if self._reposed[0] == spot else 0
        at = self._lie_at(pos, spot, hazards) if n < REPOSE_MAX else None
        if at is None or not self._plan_route(pos, at, hazards):
            return False
        self._reposed = (spot, n + 1)
        self._spot_goal = at
        self._closing_in = False
        self.phase = "to_spot"
        log(f"round Fishing Spot {spot[0]},{spot[1]} to {at[0]},{at[1]}, off an NPC ship")
        return True

    def _plan_dodge(self, pos, hazards, now: float) -> bool:
        """The soonest way out of every hostile ship's leash, past them where there is no other."""
        self._dodge_plan_t = now
        was = self._dodge_goal

        def kept(goal) -> float:
            # (the ends move on with the ship: one near the last is the same way out. Going about in a pocket, now for this
            # end, now for that, is how a ship is shut in there)
            return (DODGE_KEEP_S if was is not None and ocean_cheb(goal, was) <= DODGE_SAME_R else 0.0) \
                - DODGE_FAR_S * (far_side(goal[1]) and not far_side(pos[1]))
        hard = [hz for hz in hazards if hz.hard] + [
            Hazard(f.x, f.y, radius=BERTH_R, weight=BERTH_W, hard=False, kind="npc_ship") for f in self.foes]
        ends = []
        for dist in ESCAPE_DISTS:
            for k in range(16):
                gx, gy = self.om.place(pos[0] + dist * math.cos(k * math.pi / 8), pos[1] + dist * math.sin(k * math.pi / 8))
                if not self.om.is_sailable(gx, gy, 3):
                    continue
                room = min(ocean_cheb((gx, gy), (f.x, f.y)) for f in self.foes)
                if room < CLEAR_R + 4:
                    continue
                goal = int(gx), int(gy)
                # the straight way there, and how long it lies in reach
                s = self._tile_s * dist + 2.0 * PASS_COST_S * self._reach_s(pos, goal)
                s += 30.0 * any(ocean_dist(goal, (hz.x, hz.y)) < hz.radius for hz in hazards if hz.kind.startswith("player_"))
                ends.append((s - kept(goal), goal))
        ends.sort()
        best, best_s = None, math.inf
        for s, goal in ends[:ESCAPE_TRIES]:
            if not (self.om.reachable(pos, goal) and self._plan_route(pos, goal, hard)):
                continue
            legs = self.route[self.route_idx:]
            track = [pos, *legs]
            s = sum(self._tile_s * ocean_cheb(a, b) + PASS_COST_S * self._reach_s(a, b) for a, b in zip(track, track[1:])) - kept(goal)
            if s < best_s:
                best, best_s = (self.route, self.route_idx, goal), s
        if best is None:
            self.route, self.route_idx, self.route_goal = [], 0, None
            self._dodge_goal = None
            return False
        self.route, self.route_idx, self.route_goal = best
        self._dodge_goal = best[2]
        return True

    def _reach_s(self, a, b) -> float:
        """Seconds a straight leg spends within ENGAGE_R of a hostile ship, more the nearer it passes."""
        dx, dy = ocean_offset(a, b)
        n = max(1, int(max(abs(dx), abs(dy)) // 3))
        total = 0.0
        for i in range(1, n + 1):
            p = a[0] + dx * i / n, a[1] + dy * i / n
            for f in self.foes:
                d = ocean_cheb(p, (f.x, f.y))
                if d <= ENGAGE_R:
                    total += 1.0 + (ENGAGE_R - d) / 12.0
        return total * self._tile_s * max(abs(dx), abs(dy)) / n

    def _find_distant_corpse(self, world, pos):
        """Not one that lies within a hostile ship's reach."""
        found = super()._find_distant_corpse(world, pos)
        if found is not None and any(ocean_cheb(found[1], (f.x, f.y)) < KEEP_R - 4 for f in self.foes):
            return None
        return found


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--lure" in argv:
        argv.remove("--lure")
        global LURE
        LURE = True
    OceanLoop.NETS_ASKED = any(a.startswith("--max-n") for a in argv)       # (argparse takes an option's first letters too)
    return lf.main(argv, runner=OceanLoop)


if __name__ == "__main__":
    sys.exit(main())
