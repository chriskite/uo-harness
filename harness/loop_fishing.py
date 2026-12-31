"""Automated ocean ship fishing runner (docs/FISHING_LOOP.md).

    python harness/loop_fishing.py [--dock dtf|"Winter Harbor"] [--ship "Prom Night"]
        [--max-nets 8] [--hold-cap 100] [--max-spots 0] [--max-min 0] [--char "Logan Wolf"]
    (normally started via `./ctl.cmd --char "Logan Wolf" run fishing -- [args]`)

Drives Logan Wolf aboard Prom Night:
  1. Launch from any friendly Dockmaster (DTF BigDockEnergy or any DTF-tome dockmaster),
     handling the 3-minute post-travel launch cooldown and running Boat Startup.
  2. Sweep the ocean with Continuous Spyglass (0xAC42384C), lock exact Fishing Spot
     coordinates (button 100+i -> 0xFF sub 0x1A), and sail there via East-West wrap A*
     while steering around islands and NPC ships.
  3. Throw crafted Leather Fishing Nets until fished out; fight spawned sea monsters
     (termite > sea serpent > other) with Trident/Harpoon + MVP Pooner sustain & Ship Repair Kit;
     loot corpses (Special Fishing Nets first), cut exotic fish with scissors, dump loot to Hold,
     and rescue Castaways to their listed town.
  4. On Orange/Red player ship spotted: sail directly away into open water until clear >= 30 s.
  5. At >= 8 Special Fishing Nets (or >= 100/125 Hold items): sail to nearest friendly non-lawless
     Dockmaster, send a Shipping Crate (250 gp, no launch cooldown) to Logan's House, and keep
     sailing; only Dock Ship + recall home when supplies run low, hull is critical, or stop requested.
"""
from __future__ import annotations

import argparse
import math
import os
import sys
import time
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import actions  # noqa: E402
from agent_link import Abort, Link, Mover, log, serial_of  # noqa: E402
from humanize import Human  # noqa: E402
import alerts  # noqa: E402
import boat_alarm  # noqa: E402
import boat_ctl  # noqa: E402
import boat_dock  # noqa: E402
import combat  # noqa: E402
import dockmasters as dockmasters_mod  # noqa: E402
import dropoff as dropoff_mod  # noqa: E402
import escape as escape_mod  # noqa: E402
import fishing_combat as fc  # noqa: E402
import fishing_spot as fs  # noqa: E402
import healing  # noqa: E402
import home as home_mod  # noqa: E402
from memory import DEFAULT_DB, Memory  # noqa: E402
import ocean_nav  # noqa: E402
import places  # noqa: E402
import shelf as shelf_mod  # noqa: E402
import speech_guard
import threats  # noqa: E402
import task_wrap as tw  # noqa: E402

TICK_S = 0.25
EVADE_CLEAR_S = 6.0
PLAYER_EVADE_DIST = 100
PLAYER_MEMORY_TTL_S = 120.0
PLAYER_SPOT_AVOID_R = 100.0
SPOT_ARRIVAL_R = 5.5
CORPSE_LOOT_REACH = 3.5
DOCK_ARRIVAL_R = 5.0
WAYPOINT_ARRIVAL_R = 8.0
RECENT_SPOTS_MAX = 18
VISITED_PATROL_MAX = 24
STALL_ABORT_LIMIT = 6
IN_VIEW_NPC_RADIUS = 32.0
NPC_CLOSE_DANGER_R = 22.0
NPC_ROUTE_LOOKAHEAD_TILES = 75.0
NPC_ROUTE_REPLAN_R = 26.0
DEFAULT_MAX_NETS = 8
DEFAULT_HOLD_CAP = 100
DEFAULT_SHIP_NAME = "Prom Night"
ENROUTE_MIN_DEST_DIST = 35.0
ENROUTE_MAX_DETOUR = 95.0
ENROUTE_MAX_BACKTRACK = 25.0
ENROUTE_EXTRA_NET_CAP = 4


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


class FishingLoop:
    """End-to-end closed-loop ocean fishing runner."""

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
        self.io = io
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
        self.last_spy_scan_t: float | None = None
        self.last_replan_t: float = 0.0
        self.castaway_escort_town: str | None = None
        self.castaway_dest: tuple[int, int] | None = None
        self.castaway_dock: dict | None = None
        self.castaway_serial: int | None = None
        self.castaway_towns: dict[int, str] = {}
        self.skipped_castaways: set[int] = set()
        self.castaway_board_attempts: dict[int, int] = {}
        self._spawned_spot_xy: tuple[int, int] | None = None
        self.last_opportunistic_crate_t: dict[str, float] = {}
        self.last_attack_serial: int | None = None
        self.last_attack_t: float = 0.0
        self.last_track_click_t: float = 0.0
        self.last_spy_open_t: float = 0.0
        self._spy_pending: tuple[int, int, float] | None = None  # (spy_serial, btn, ready_at)
        self.last_repair_t: float = 0.0
        self.last_ability_t: float = 0.0
        self.last_intent_key = None
        self._prev_special_nets: int | None = None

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
        extra = {"loop": "fishing", "started": self.started_wall, "tally": self.stats.tally()}
        if spot:
            extra["spot"] = spot
        if target_serial is not None:
            extra["target_serial"] = target_serial
        if route_pts:
            extra["route"] = route_pts
        self._intent_fn(text, kind=kind, target=list(target) if target else None, **extra)

    def _stop_requested(self) -> tuple[bool, bool]:
        """Return `(hard_stop, finish_after_trip)` from task_wrap meta keys."""
        if self.mem is None or not self.task_id:
            return False, False
        hard = bool(tw.meta_get(self.mem, tw.stop_key(self.task_id)))
        finish = bool(tw.meta_get(self.mem, tw.finish_key(self.task_id)))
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
        for bk, b in (w.get("boats") or {}).items():
            if me_key and me_key in (b.get("passengers") or ()):
                own_ser = combat._serial(bk)
                own_boat = dict(b)
                break
        if own_ser is None and self.own_ship_serial is not None:
            bk = f"0x{self.own_ship_serial:08X}"
            if bk in (w.get("boats") or {}):
                own_ser = self.own_ship_serial
                own_boat = dict(w["boats"][bk])
            elif bk in items and items[bk].get("data_type") == 2:
                # Stationary turns send 0x1D + 0xF3: boat leaves world['boats'] until next 0xF6,
                # while world['items'][bk] holds the updated multi graphic (low 2 bits = N/E/S/W).
                it = items[bk]
                own_ser = self.own_ship_serial
                own_boat = {
                    "facing": (int(it.get("graphic") or 0) & 3) * 2,
                    "moving": 0,
                    "speed": 0,
                    "x": it.get("x"),
                    "y": it.get("y"),
                    "z": it.get("z"),
                    "passengers": [me_key] if me_key else [],
                }
        if own_ser is None and self_pos is not None:
            # First tick after starting already onboard a stopped ship: find our ship multi underneath us
            best_d = 9
            for k, it in items.items():
                if it.get("container") is not None or it.get("data_type") != 2 or it.get("z") != -5:
                    continue
                if (it.get("graphic") or 0) >= 0x60:
                    continue
                x, y = it.get("x"), it.get("y")
                if x is None or y is None:
                    continue
                d = max(abs(x - self_pos[0]), abs(y - self_pos[1]))
                if d < best_d:
                    best_d = d
                    own_ser = combat._serial(k)
                    own_boat = {
                        "facing": (int(it.get("graphic") or 0) & 3) * 2,
                        "moving": 0,
                        "speed": 0,
                        "x": x,
                        "y": y,
                        "z": -5,
                        "passengers": [me_key] if me_key else [],
                    }
        if own_ser is not None:
            self.own_ship_serial = own_ser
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
        if self.hold_serial is None and pos is not None:
            self.hold_serial = fs.find_hold(w, own_ser, pos)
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
        for k, b in boats.items():
            if k == own_key:
                continue
            x, y = b.get("x"), b.get("y")
            if x is None or y is None:
                continue
            seen.add(k)
            hazards.append(ocean_nav.Hazard(x, y, radius=14.0, weight=250.0, hard=True, kind="ship_hull"))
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
                    hazards.append(ocean_nav.Hazard(x, y, radius=IN_VIEW_NPC_RADIUS, weight=85.0, hard=False, kind="npc_ship"))
        return hazards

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
                dx = ocean_nav.wrap_dx(cur[0], wp[0])
                dy = wp[1] - cur[1]
                pts.append((cur[0] + dx * frac, cur[1] + dy * frac))
                break
            pts.append((float(wp[0]), float(wp[1])))
            rem -= seg
            cur = pts[-1]
        for a, b in zip(pts, pts[1:]):
            dx = ocean_nav.wrap_dx(a[0], b[0])
            dy = b[1] - a[1]
            seg_len2 = dx * dx + dy * dy
            for nx, ny in npcs:
                if seg_len2 <= 1e-6:
                    d = ocean_nav.ocean_dist(a, (nx, ny))
                else:
                    adx = ocean_nav.wrap_dx(a[0], nx)
                    ady = ny - a[1]
                    t = max(0.0, min(1.0, (adx * dx + ady * dy) / seg_len2))
                    d = math.hypot(adx - t * dx, ady - t * dy)
                if d <= danger_r:
                    return True
        return False

    def _in_view_spot_hazards(self, world: dict) -> list[ocean_nav.Hazard]:
        """Cluster in-view Fishing Spot water props (`FISHING_SPOT_GRAPHICS`, z <= 3) into hard
        navigation obstacles so the ship routes AROUND Fishing Spots instead of running aground on them."""
        pts: list[tuple[int, int]] = []
        for it in (world.get("items") or {}).values():
            if it.get("container") is not None or it.get("data_type") == 2:
                continue
            if it.get("graphic") not in fs.FISHING_SPOT_GRAPHICS:
                continue
            x, y, z = it.get("x"), it.get("y"), it.get("z")
            if x is not None and y is not None and (z is None or z <= 3):
                pts.append((int(x), int(y)))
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
        if spy is not None:
            sc = world.get("spyglass_scan")
            origin = (sc["x"], sc["y"]) if (sc and sc.get("x") is not None and sc.get("y") is not None) else pos
            shz, sth = fs.spyglass_hazards(spy, origin)
            hazards.extend(shz)
            threats.extend(sth)
        # Also include any non-friendly player mobile visually in view on water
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
                threats.append((x, y))
                hazards.append(ocean_nav.Hazard(x, y, radius=PLAYER_SPOT_AVOID_R, weight=120.0, hard=False, kind="player_unknown"))
        self._remember_player_ships(threats, now)
        for _, (px, py) in self.player_memory:
            hazards.append(ocean_nav.Hazard(px, py, radius=PLAYER_SPOT_AVOID_R, weight=140.0, hard=False, kind="player_recent"))
        return spy, hazards, threats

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
            self.io.send(actions.gump_reply(
                spy.serial, fs.GUMP_SPYGLASS, btn,
                spy_g.get("layout") or "", spy_g.get("lines") or (),
            ))
        return True

    # ------------------------------------------------------------ routing & helm execution
    def _plan_route(self, pos: tuple[int, int], goal: tuple[int, int], hazards: list[ocean_nav.Hazard]) -> bool:
        pts = self.om.route(pos, goal, hazards=hazards, min_clearance=2, allow_wrap=True)
        if not pts:
            pts = self.om.route(pos, goal, hazards=hazards, min_clearance=1, allow_wrap=True)
        if not pts:
            return False
        self.route = pts
        self.route_idx = 1 if len(pts) > 1 and ocean_nav.ocean_dist(pos, pts[0]) <= WAYPOINT_ARRIVAL_R else 0
        self.route_goal = goal
        return True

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
                hd = int(max(0.0, ocean_nav.ocean_dist(pos, (hz.x, hz.y)) - hz.radius))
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
            now=now,
        )
        if act.command and not self.cfg.dry_run:
            boat_ctl.send_cmd(self.io, act.command)
        if act.stalled:
            self.stats.stalls += 1
            if self.helm.stall_count >= STALL_ABORT_LIMIT:
                return False, True
            if self.route_goal is not None:
                self._plan_route(pos, self.route_goal, hazards + self.helm.blocked_hazards(now))
        if act.arrived and is_last:
            self.route = []
            self.route_idx = 0
            return True, False
        return False, False

    def _stop_ship(self, now: float):
        cmd = self.helm.stop(now)
        if cmd and not self.cfg.dry_run:
            boat_ctl.send_cmd(self.io, cmd)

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
        self.io.send(actions.single_click(ca.serial))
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
        return None

    def _start_castaway_delivery(
        self,
        ca: fs.CastawayInfo,
        town: str,
        pos: tuple[int, int],
        hazards: list[ocean_nav.Hazard],
    ) -> bool:
        """Route to the closest safe (non-Corpse-Creek) Dockmaster for `town`."""
        if fs.is_lawless_town(town):
            self.skipped_castaways.add(ca.serial)
            log(f"skipping castaway 0x{ca.serial:08X} bound for lawless {town}")
            return False
        pick = boat_dock.pick_town_dock(
            town, pos, self.om, mem_con=self.mem.con if self.mem else None, exclude_lawless=True,
        )
        if pick is None:
            return False
        town_dm, ap = pick
        if not self._plan_route(pos, ap, hazards):
            return False
        self.castaway_escort_town = town
        self.castaway_dock = town_dm
        self.castaway_dest = ap
        self.castaway_serial = ca.serial
        self.target_spot = None
        self.fisher.reset()
        self.phase = "castaway"
        log(f"escorting castaway 0x{ca.serial:08X} -> {town} ({town_dm['name']})")
        return True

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
        aboard_cnt = sum(1 for c in fs.find_castaways(w, pos, own_ship_serial=own_ser) if c.aboard)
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
                if ev.get("ev") == "speech_heard" and "danger still lurks" in (ev.get("text") or "").lower():
                    # Spot hasn't triggered a qualifying creature spawn yet; wait for the next spawn.
                    self._spawned_spot_xy = None
                    return False, town, st
            w2 = st["world"]
            pass_set = set(((w2.get("boats") or {}).get(own_key) or {}).get("passengers") or ()) if own_key else set()
            if ck in pass_set:
                return True, town, st
            cm = (w2.get("mobiles") or {}).get(ck)
            if cm and cm.get("x") is not None and cm.get("y") is not None:
                cx_now, cy_now = int(cm["x"]), int(cm["y"])
                # Castaways on Fishing Spot rafts already stand at z=4, so require actual movement
                # onto our deck (changed coords + within 3t of ship center), not merely z >= -3.
                if (cx_now, cy_now) != (ca.x, ca.y) and max(abs(cx_now - pos[0]), abs(cy_now - pos[1])) <= 3:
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

    def _piggyback_shipping_crate(self, st: dict, me: int, pos: tuple[int, int], dm: dict, now: float) -> bool:
        """Whenever already stopped beside a friendly (non-lawless) Dockmaster, dump backpack loot
        to Hold and fire a Shipping Crate (250 gp, zero launch cooldown) if Hold has loot."""
        if dm.get("id") in boat_dock.LAWLESS_DOCK_IDS:
            return False
        w = st["world"]
        self._organize_loot(w, me)
        if not self.cfg.dry_run:
            st, _ = self.io.poll()
            w = st["world"]
        hold_cnt = fs.hold_item_count(w, self.hold_serial)[0] if self.hold_serial is not None else 0
        nets = fs.count_special_nets(w, me, self.hold_serial)
        if hold_cnt <= 0 and nets <= 0:
            return False
        if not self.cfg.dry_run:
            _, _, _, boat_now = self._me_and_boat(st)
            dm_xy = (int(dm["x"]), int(dm["y"])) if (dm.get("x") is not None and dm.get("y") is not None) else None
            try:
                self._dock_action_with_close_in(
                    lambda: boat_dock.send_shipping_crate(self.io, clock=self.clock, sleep=self.sleep),
                    st, dm_xy, boat_now, now,
                )
            except Exception as e:
                log(f"piggyback shipping crate skipped at {dm.get('name')}: {e}")
                return False
        self.stats.crates_sent += 1
        self._job_event("shipping_crate", pos, dock=dm.get("name"), crates=self.stats.crates_sent,
                        special_nets=self.stats.special_nets_looted, opportunistic=True)
        self._prev_special_nets = 0
        if dm.get("id"):
            self.last_opportunistic_crate_t[dm["id"]] = now
        log(f"piggyback Shipping Crate sent at {dm.get('name')} ({hold_cnt} hold items, {nets} nets)")
        return True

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

        # 2. Otherwise click Track on the best on-route Spyglass Fishing Spot (keeps sailing while delay ticks!)
        if spy is not None and spy.continuous and (now - self.last_track_click_t) >= 2.5:
            sc = world.get("spyglass_scan")
            origin = (sc["x"], sc["y"]) if (sc and sc.get("x") is not None) else pos
            spot_row = fs.pick_fishing_spot(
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
        hard, finish = self._stop_requested()
        if finish or self._time_up(now):
            return True, True, "shift limit / finish requested"
        if fc.emergency_hull_retreat(world, me, hull_floor=self.cfg.hull_retreat_at):
            return True, True, "critical hull"
        sup = boat_dock.supply_check(world, me)
        if not sup.ok:
            return True, True, "low supplies: " + ", ".join(sup.missing)
        nets = fs.count_special_nets(world, me, self.hold_serial)
        if nets >= self.cfg.max_nets:
            return True, False, f"{nets} special nets (>= {self.cfg.max_nets})"
        if self.hold_serial is not None:
            cnt, cap = fs.hold_item_count(world, self.hold_serial)
            if cnt >= self.cfg.hold_cap:
                return True, False, f"hold {cnt}/{cap} (>= {self.cfg.hold_cap})"
        return False, False, ""

    def _run_sustain_and_repair(self, world: dict, me: int, evs: list[dict], now: float) -> bool:
        """Run one sustain or ship-repair action if due. Returns True if an action was sent."""
        self.sustain.observe(evs, now)
        act = self.sustain.step(world, me, now)
        if act is not None:
            if not self.cfg.dry_run:
                for p in act.packets:
                    self.io.send(p)
                if act.needs_self_target:
                    # Wait briefly for bandage 0x6C cursor and target self
                    s = world.get("self") or {}
                    end = self.clock() + 1.5
                    while self.clock() < end:
                        self.sleep(0.1)
                        st2, _ = self.io.poll()
                        cur = (st2["world"].get("target") or {})
                        if cur.get("active"):
                            self.io.send(actions.target_object(
                                cur["cursor_id"], me, s.get("x") or 0, s.get("y") or 0, s.get("z") or 0,
                                s.get("graphic") or 400, cur.get("cursor_type") or 0,
                            ))
                            break
            return True

        if (now - self.last_repair_t) >= 2.0:
            rep = fc.plan_ship_repair(
                world, me,
                hull_at=self.cfg.hull_repair_at,
                sails_at=self.cfg.sails_repair_at,
                guns_at=self.cfg.guns_repair_at,
            )
            if rep is not None:
                what, pkt = rep
                self.last_repair_t = now
                if not self.cfg.dry_run:
                    self.io.send(pkt)
                if what.startswith("repair_"):
                    self.stats.repairs += 1
                return True
        return False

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
        link = getattr(self.io, "link", None)
        if link is None or self.cfg.dry_run:
            return None
        mover = Mover(link, self.mem, Human(), max_blocked=8, doors=False)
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

    def _loot_nearby_corpses(self, world: dict, me: int, pos: tuple[int, int]) -> int:
        """Walk along our ship's deck to within 2 tiles of nearby sea-monster corpses, open them
        (confirming 0x24 container_open), and loot Special Fishing Nets + doubloons + gold into pack."""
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
            self.looted_corpses.add(cser)
            loot = fs.plan_corpse_loot(st["world"], cser)
            for iser, amt in loot:
                self.io.send(actions.lift(iser, amt))
                self.sleep(0.25)
                self.io.send(actions.drop(iser, combat.DROP_AUTO, combat.DROP_AUTO, 0, container_serial=pack))
                self.sleep(0.3)
                self.looted_items.add(iser)
                moved += 1
            if loot:
                self.stats.corpses_looted += 1
                log(f"looted {len(loot)} item(s) from sea corpse 0x{cser:08X}")
        return moved

    def _organize_loot(self, world: dict, me: int):
        """Cut exotic fish with scissors and dump loot from backpack into Ship's Hold."""
        if self.cfg.dry_run:
            return
        # 1. Cut exotic fish into fillets (Cut Exotic Fish.razor)
        if self.cfg.cut_exotic:
            scissors = fs.find_scissors(world, me)
            if scissors is not None:
                for fser in fs.find_exotic_fish(world, me):
                    self.io.send(actions.dclick(scissors))
                    end = self.clock() + 1.5
                    while self.clock() < end:
                        self.sleep(0.1)
                        st2, _ = self.io.poll()
                        cur = st2["world"].get("target") or {}
                        if cur.get("active"):
                            self.io.send(actions.target_object(cur["cursor_id"], fser, 0, 0, 0, 0, cur.get("cursor_type") or 0))
                            self.stats.exotic_cut += 1
                            self.sleep(0.6)
                            break
                st, _ = self.io.poll()
                world = st["world"]

        # 2. Dump allowlisted sea loot to Ship's Hold (stepping on deck within 2 tiles of the Hold hatch first!)
        if self.hold_serial is not None:
            moves = fs.plan_hold_dump(
                world, me, self.hold_serial,
                looted_serials=self.looted_items,
                include_exotic_fish=not self.cfg.cut_exotic,
            )
            if moves:
                hit = (world.get("items") or {}).get(f"0x{self.hold_serial:08X}")
                if hit and hit.get("x") is not None and hit.get("y") is not None:
                    p_now = self._step_on_deck_toward((int(hit["x"]), int(hit["y"])), max_steps=10)
                    if p_now is not None and max(abs(int(hit["x"]) - p_now[0]), abs(int(hit["y"]) - p_now[1])) > 2:
                        return  # out of reach of Ship's Hold -> don't bounce items!
                for iser, amt, dest in moves:
                    self.io.send(actions.lift(iser, amt))
                    self.sleep(0.25)
                    self.io.send(actions.drop(iser, combat.DROP_AUTO, combat.DROP_AUTO, 0, container_serial=dest))
                    self.sleep(0.3)
                    self.looted_items.discard(iser)

    def _track_special_nets_delta(self, world: dict, me: int):
        cur = fs.count_special_nets(world, me, self.hold_serial)
        if self._prev_special_nets is not None and cur > self._prev_special_nets:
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
        me_key = f"0x{me:08X}" if me else None
        robes = threats.robed(world)
        labels = world.get("labels") or {}
        names = world.get("names") or {}
        for k, m in (world.get("mobiles") or {}).items():
            if k == me_key:
                continue
            # Match SpeechGuard.sightings(): require an actual staff mark (GM body, 0x10 flag,
            # hue 0x0B, GM robe, noto=7+0x20, or known Outlands staff name) — never trigger on
            # plain monsters whose name happens to contain "seer" (e.g. "an ossuarian sightless seer").
            if speech_guard.staff_marks(m, k in robes, labels.get(k), m.get("name") or names.get(k)):
                si = speech_guard.sighting(world, k)
                who_lbl = si.get("name") or si.get("label") or k
                return f"sighting {who_lbl} {speech_guard.what(si)}"
        for ev in evs:
            who = speech_guard.speaker(world, ev, now)
            if who is not None and speech_guard.staff_check_speech(who):
                return f"speech {speech_guard.what(who)}"
        return None

    # ------------------------------------------------------------ land launch & home restock
    def _home_unpack_and_dropoff(self, h: dict) -> None:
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
        mover = Mover(link, self.mem, Human(), max_blocked=20, doors=True)
        mover.walk_to(lambda: goal, radius, label, max_moves=220)

    def _ensure_launched(self, st: dict) -> dict:
        """If starting on land, launch `cfg.ship_name` from `cfg.launch_dock` (DTF or any DTF-tome dock)
        and execute `Boat Startup`."""
        me, pos, own_ser, own_boat = self._me_and_boat(st)
        if own_boat is not None:
            log(f"already onboard ship 0x{own_ser:08X} at {pos}")
            return st

        target = boat_dock.resolve_launch_dock(self.cfg.launch_dock, mem_con=self.mem.con if self.mem else None)
        self._set_intent(f"Launching {self.cfg.ship_name} at {target.dock['name']}", "launch",
                         target=(target.dock["x"], target.dock["y"]), spot=target.dock["name"])
        if self.cfg.dry_run:
            log(f"[dry-run] would launch {self.cfg.ship_name} from {target.dock['name']} ({target.method})")
            return st

        # If starting at Logan's House, unpack any Shipping Crates (nets, gold/doubloons, carve/cut fish)
        # and run full dropoff + Storage Shelf resupply before departing
        h = home_mod.for_character((st["world"].get("self") or {}).get("name"))
        s_now = st["world"].get("self") or {}
        if h and home_mod.at_home((s_now.get("x"), s_now.get("y")), s_now.get("map"), h):
            self._home_unpack_and_dropoff(h)
            st, _ = self.io.poll()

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
            if target.method == "dtf_tome_recall" and target.tome_serial and target.rune_name:
                if target.tome_pos is not None:
                    self._set_intent(f"Walking to {target.tome_title}", "travel", target=target.tome_pos)
                    self._walk_land(target.tome_pos, 2, f"to {target.tome_title}")
                    st, _ = self.io.poll()
                self._set_intent(f"Recalling to {target.dock['name']}", "travel", target=(target.dock["x"], target.dock["y"]))
                res_r = escape_mod.escape(self.io, int(target.tome_serial, 16), attempts=3, log=log, rune=target.rune_name)
                if not res_r.get("ok"):
                    raise boat_dock.DockError(f"library recall to {target.rune_name!r} failed: {res_r.get('failure')}")
                st, _ = self.io.poll()
                if boat_dock.find_dockmaster_mobile(st["world"]) is None:
                    self._walk_land((target.dock["x"], target.dock["y"]), 6, f"to {target.dock['name']}")
                    st, _ = self.io.poll()
            elif target.method == "dtf_walk" and target.landing is not None:
                self._set_intent("Ejecting from DTF Guild House", "travel", target=target.landing)
                ej = boat_dock.eject_from_house(self.io, clock=self.clock, sleep=self.sleep)
                if ej.get("ejected"):
                    log(f"ejected from DTF Guild House: {ej.get('from')} -> {ej.get('to')}")
                st = ej["state"]
                self._set_intent(f"Walking to DTF NE shore ({target.landing[0]},{target.landing[1]})", "travel", target=target.landing)
                self._walk_land(target.landing, 1, f"to {target.dock['name']} NE shore")
                st, _ = self.io.poll()

        def _on_launch_wait(rem: float, st_w: dict, evs_w: list[dict]):
            hard, _ = self._stop_requested()
            if hard:
                raise Abort("stop requested during launch cooldown")
            me_w, _, _, _ = self._me_and_boat(st_w)
            staff = self._check_staff(st_w["world"], me_w, evs_w, self.clock())
            if staff is not None:
                self._juncture("gm_suspected", "urgent", f"Possible staff at launch dock: {staff}")
                alerts.staff()
                raise Abort(f"staff suspected: {staff}")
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
                st, _ = self.io.poll()

        res = boat_dock.launch_ship(
            self.io, self.cfg.ship_name, ocean_map=self.om, on_wait=_on_launch_wait, clock=self.clock, sleep=self.sleep,
        )
        st = res["state"]
        start_res = boat_dock.startup_ship(self.io, clock=self.clock, sleep=self.sleep)
        self.hold_serial = start_res["hold"]
        return start_res["state"]

    # ------------------------------------------------------------ single tick step (testable!)
    def step_once(self, st: dict, evs: list[dict], now: float) -> str:
        """Advance the ocean state machine by one tick. Returns current phase or `'done'`/`'stopped'`."""
        w = st["world"]
        s = w.get("self") or {}
        if s.get("dead"):
            self.end_reason = "dead"
            self._juncture("death", "urgent", "Logan died while fishing")
            return "stopped"

        hard_stop, _ = self._stop_requested()
        if hard_stop:
            self._stop_ship(now)
            self.end_reason = "stopped"
            return "stopped"

        me, pos, own_ser, own_boat = self._me_and_boat(st)
        if pos is None:
            return self.phase

        self._note_deaths(evs)
        self._track_special_nets_delta(w, me)
        self.helm.observe(evs, pos, int((own_boat or {}).get("facing") or 0), now)

        # Staff on sight/speech safety rail (speech_guard.sighting + speaker/staff_check_speech)
        staff_reason = self._check_staff(w, me, evs, now)
        if staff_reason is not None:
            self._stop_ship(now)
            self._juncture("gm_suspected", "urgent", f"Possible staff while fishing: {staff_reason}")
            alerts.staff()
            self.end_reason = "staff_hold"
            return "stopped"

        # Sustain & ship repair always run first
        self._run_sustain_and_repair(w, me, evs, now)

        spy, hazards, player_threats = self._collect_hazards_and_threats(w, pos, own_ser, now)

        # 1. Player ship evasion overrides everything except survival
        #    Exception: if already sprinting to a nearby friendly dock that moves us AWAY from every
        #    player threat (never toward/through them), finish docking immediately instead of diverting!
        sc_now = w.get("spyglass_scan")
        scan_t = sc_now.get("t") if isinstance(sc_now, dict) else None
        spy_refreshed = scan_t is not None and scan_t != self.last_spy_scan_t
        if player_threats and self.phase == "to_dock" and self.target_dock is not None:
            dock_xy = self.route_goal or (self.target_dock["x"], self.target_dock["y"])
            vx = ocean_nav.wrap_dx(pos[0], dock_xy[0])
            vy = dock_xy[1] - pos[1]
            vlen = math.hypot(vx, vy)
            if vlen <= 140.0:
                dock_moves_away = True
                for t_xy in player_threats:
                    ax = ocean_nav.wrap_dx(t_xy[0], pos[0])
                    ay = pos[1] - t_xy[1]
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
            if self.target_spot is not None and self._near_player_hazard(self.target_spot, hazards):
                self.recent_spots = (self.recent_spots + [self.target_spot])[-RECENT_SPOTS_MAX:]
                self.target_spot = None
                self.fisher.reset()
            self.phase = "evade"
            self.evade_clear_since = None
            if entering_evade or spy_refreshed or not self.route or ocean_nav.ocean_dist(pos, self.route[-1]) <= 24:
                if spy_refreshed:
                    self.last_spy_scan_t = scan_t
                ev_wp = self.om.evasion_waypoint(pos, player_threats, hazards=hazards, dist=PLAYER_EVADE_DIST)
                if ev_wp is not None:
                    self.evade_target = ev_wp
                    self._plan_route(pos, ev_wp, hazards)
            self._set_intent(f"Evading player ship ({len(player_threats)})", "evade", target=self.evade_target)
            self._sail_along_route(pos, own_boat, hazards, now, final_arrival_r=16.0)
            return self.phase

        if self.phase == "evade":
            if self.evade_clear_since is None:
                self.evade_clear_since = now
            if (now - self.evade_clear_since) < self.cfg.evade_clear_s:
                self._set_intent("Clearing player ship", "evade", target=self.evade_target)
                self._sail_along_route(pos, own_boat, hazards, now, final_arrival_r=16.0)
                return self.phase
            self.evade_clear_since = None
            self.route = []
            self.phase = "sail"

        # 1b. Dynamic route replanning whenever a fresh Spyglass scan arrives OR an NPC ship blocks
        #     our upcoming path (including during open-ocean `sail` patrol!).
        if spy_refreshed:
            self.last_spy_scan_t = scan_t
            if (
                self.phase in ("sail", "to_spot", "to_dock", "castaway")
                and self.route_goal is not None
                and ocean_nav.ocean_dist(pos, self.route_goal) > 16.0
                and (now - self.last_replan_t) >= 5.0
            ):
                self._plan_route(pos, self.route_goal, hazards)
                self.last_replan_t = now
        elif (
            self.phase in ("sail", "to_spot", "to_dock", "castaway")
            and self.route
            and self.route_goal is not None
            and ocean_nav.ocean_dist(pos, self.route_goal) > 16.0
            and (now - self.last_replan_t) >= 1.5
            and self._route_hits_npc(pos, self.route, self.route_idx, hazards)
        ):
            self._plan_route(pos, self.route_goal, hazards)
            self.last_replan_t = now
        # If sailing far to a spot and a much closer safe Fishing Spot pops up on Spyglass, switch to it
        # (polled outside `spy_refreshed` so the humanized reaction timer fires cleanly on a later tick).
        if (
            self.phase == "to_spot"
            and self.target_spot is not None
            and spy is not None
            and (now - self.last_track_click_t) >= 5.0
        ):
            cur_d = ocean_nav.ocean_dist(pos, self.target_spot)
            origin = (sc_now["x"], sc_now["y"]) if (sc_now and sc_now.get("x") is not None and sc_now.get("y") is not None) else pos
            better = fs.pick_fishing_spot(spy, origin, recent_spots=self.recent_spots, ship_hazards=hazards)
            if better is not None and better.distance + 40 < cur_d:
                spy_g = fs.find_spyglass_gump(w)
                if spy_g and self._humanized_spyglass_click(spy, spy_g, better.track_button, now):
                    self.last_track_click_t = now
            elif self._spy_pending is not None and self._spy_pending[1] >= 100:
                self._spy_pending = None

        # 1c. Break off & steer cleanly away if any hostile NPC ship is within close danger (<= 22t);
        #     beyond 22t, proactive A* replanning (1b) curves smoothly around them without fleeing backward.
        close_npcs: list[tuple[float, float]] = []
        for hz in hazards:
            if hz.kind == "npc_ship" and ocean_nav.ocean_dist(pos, (hz.x, hz.y)) <= NPC_CLOSE_DANGER_R:
                close_npcs.append((hz.x, hz.y))
        if close_npcs and self.phase not in ("to_dock", "dock"):
            self.npc_evade_until = now + 4.0
            if self.target_spot is not None and any(ocean_nav.ocean_dist(self.target_spot, np) <= 24.0 for np in close_npcs):
                self.recent_spots = (self.recent_spots + [self.target_spot])[-RECENT_SPOTS_MAX:]
                self.target_spot = None
                self.fisher.reset()
            # Check whether our current route actually heads away from `close_npcs`; if not (e.g. an active
            # long patrol or to_spot leg pointing straight into them!), immediately replace it with a fresh
            # evasion route long enough (>= 18t) for BoatHelm to turn the bow and sprint away at full speed!
            need_fresh_evade = (
                self.phase == "fish"
                or not self.route
                or ocean_nav.ocean_dist(pos, self.route[-1]) <= 14.0
                or self._route_hits_npc(pos, self.route, self.route_idx, hazards, lookahead_tiles=45.0, danger_r=NPC_CLOSE_DANGER_R)
            )
            if not need_fresh_evade and self.route:
                nxt = self.route[min(self.route_idx, len(self.route) - 1)]
                rdx = ocean_nav.wrap_dx(pos[0], nxt[0])
                rdy = nxt[1] - pos[1]
                rlen = math.hypot(rdx, rdy)
                nearest = min(close_npcs, key=lambda np_xy: ocean_nav.ocean_dist(pos, np_xy))
                adx = ocean_nav.wrap_dx(nearest[0], pos[0])
                ady = pos[1] - nearest[1]
                alen = math.hypot(adx, ady)
                if rlen > 1e-3 and alen > 1e-3 and (rdx * adx + rdy * ady) / (rlen * alen) < 0.2:
                    need_fresh_evade = True
            if need_fresh_evade:
                away = self.om.evasion_waypoint(pos, close_npcs, hazards=hazards, dist=48)
                if away is not None:
                    self._plan_route(pos, away, hazards)
                    self.phase = "sail"
            self._set_intent(f"Steering clear of NPC ship ({len(close_npcs)})", "sail", target=self.route_goal)
            self._sail_along_route(pos, own_boat, hazards, now, final_arrival_r=10.0)
            return self.phase
        if now < self.npc_evade_until and self.route and self.phase == "sail":
            self._set_intent("Clearing NPC ship", "sail", target=self.route_goal)
            arrived, stall_abort = self._sail_along_route(pos, own_boat, hazards, now, final_arrival_r=10.0)
            if arrived or stall_abort:
                self.npc_evade_until = 0.0
                self.route = []
            return self.phase

        # 2. Active sea-monster combat (termite > sea serpent > other)
        target_mob = fc.pick_sea_target(w, me, own_ship_serial=own_ser)
        if target_mob is not None and self.phase in ("fish", "fight", "to_spot", "sail"):
            tser, tmob, tlbl = target_mob
            if self.target_spot is not None:
                self._spawned_spot_xy = self.target_spot
            self.phase = "fight"
            self._stop_ship(now)
            self._set_intent(f"Fighting {tlbl}", "fight", target=(tmob["x"], tmob["y"]), target_serial=tser)
            if not self.cfg.dry_run and (tser != self.last_attack_serial or (now - self.last_attack_t) >= 2.5):
                for pkt in fc.attack_sequence(w, tser):
                    self.io.send(pkt)
                self.last_attack_serial = tser
                self.last_attack_t = now
            return self.phase

        if self.phase == "fight" and target_mob is None:
            self.last_attack_serial = None
            self._loot_nearby_corpses(w, me, pos)
            self._organize_loot(w, me)
            far_c = self._find_distant_corpse(w, pos)
            if far_c is not None:
                cser, cpos = far_c
                self.target_corpse = (cser, cpos)
                if not self._plan_route(pos, cpos, hazards):
                    self.route, self.route_idx, self.route_goal = [cpos], 0, cpos
                self.phase = "loot_corpse"
                return self.phase
            self.phase = "fish" if self.target_spot is not None and not self.fisher.fished_out else "sail"

        # 2b. Always check for any unlooted sea-monster corpse in view before leaving or patrolling
        if self.phase in ("sail", "fish") and self.target_corpse is None:
            far_c = self._find_distant_corpse(w, pos)
            if far_c is not None:
                cser, cpos = far_c
                self._loot_nearby_corpses(w, me, pos)
                if cser not in self.looted_corpses:
                    self.target_corpse = (cser, cpos)
                    if not self._plan_route(pos, cpos, hazards):
                        self.route, self.route_idx, self.route_goal = [cpos], 0, cpos
                    self.phase = "loot_corpse"
                    return self.phase

        # 2c. Sail / deck-walk / hull-nudge right beside a sea-monster corpse to loot its Special Fishing Net!
        if self.phase == "loot_corpse":
            if self.target_corpse is None or self.target_corpse[0] in self.looted_corpses:
                self.target_corpse = None
                self.phase = "fish" if self.target_spot is not None and not self.fisher.fished_out else "sail"
            else:
                cser, cpos = self.target_corpse
                ck = f"0x{cser:08X}"
                cit = (w.get("items") or {}).get(ck)
                if cit is None or cit.get("x") is None or cit.get("y") is None:
                    self.looted_corpses.add(cser)
                    self.target_corpse = None
                    self.phase = "fish" if self.target_spot is not None and not self.fisher.fished_out else "sail"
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
                        tries = self.corpse_attempts.get(cser, 0) + (0 if cser in self.looted_corpses else 1)
                        self.corpse_attempts[cser] = tries
                        if cser in self.looted_corpses or tries >= 6:
                            self.looted_corpses.add(cser)
                            self.target_corpse = None
                            self.phase = "fish" if self.target_spot is not None and not self.fisher.fished_out else "sail"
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
                                self.phase = "fish" if self.target_spot is not None and not self.fisher.fished_out else "sail"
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
                                tries = self.corpse_attempts.get(cser, 0) + 1
                                self.corpse_attempts[cser] = tries
                                if tries >= 5:
                                    self.looted_corpses.add(cser)
                                    self.target_corpse = None
                                    self.phase = "fish" if self.target_spot is not None and not self.fisher.fished_out else "sail"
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
                            if not self.cfg.dry_run:
                                boat_ctl.send_cmd(self.io, nudge)
                                self.sleep(min(1.15, max(0.35, shift_dist * 0.28)))
                                boat_ctl.send_cmd(self.io, "[Stop")
                                self.sleep(0.25)
                            st_l, evs_l = self.io.poll()
                            _, pos_l, _, own_boat_l = self._me_and_boat(st_l)
                            boat_xy_l = (
                                (int(own_boat_l["x"]), int(own_boat_l["y"]))
                                if (own_boat_l and own_boat_l.get("x") is not None and own_boat_l.get("y") is not None)
                                else (pos_l or pos)
                            )
                            impacted = self.helm.observe(evs_l, boat_xy_l, int((own_boat_l or {}).get("facing") or 0), now)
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
                            tries = self.corpse_attempts.get(cser, 0) + (0 if cser in self.looted_corpses else 1)
                            self.corpse_attempts[cser] = tries
                            if cser in self.looted_corpses or tries >= 10:
                                self.looted_corpses.add(cser)
                                self.target_corpse = None
                                self.phase = "fish" if self.target_spot is not None and not self.fisher.fished_out else "sail"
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
                                if not self._plan_route(boat_xy, ap_c, hazards):
                                    self.route, self.route_idx, self.route_goal = [ap_c], 0, ap_c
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
                                tries = self.corpse_attempts.get(cser, 0) + (0 if cser in self.looted_corpses else 1)
                                self.corpse_attempts[cser] = tries
                                if stall_abort or cser in self.looted_corpses or tries >= 10:
                                    self.looted_corpses.add(cser)
                                    self.target_corpse = None
                                    self.phase = "fish" if self.target_spot is not None and not self.fisher.fished_out else "sail"
                    return self.phase

        # 3. Check bank / dock / restock triggers whenever not mid-docking
        if self.phase not in ("to_dock", "dock"):
            need_dock, must_dock, why = self._needs_bank(w, me, now)
            if need_dock:
                nets_cur = fs.count_special_nets(w, me, self.hold_serial)
                urgent_dock = must_dock or ("hold " in why) or (nets_cur >= self.cfg.max_nets + ENROUTE_EXTRA_NET_CAP)
                # Don't yank Logan away before he can board an unlocked Castaway standing at this spot,
                # or away from an active safe-town Castaway delivery (which piggybacks Shipping Crate on arrival).
                castaway_waiting = (
                    self.cfg.rescue_castaways
                    and self.phase == "fish"
                    and self.target_spot is not None
                    and self._spawned_spot_xy == self.target_spot
                    and any(
                        not ca.aboard and ca.serial not in self.skipped_castaways
                        for ca in fs.find_castaways(w, pos, own_ship_serial=own_ser)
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
                    avoid_pts = [xy for _, xy in self.player_memory]
                    pick = boat_dock.pick_nearest_dock(
                        pos, self.om, mem_con=self.mem.con if self.mem else None, avoid_points=avoid_pts,
                    )
                    if pick is not None:
                        self.target_dock, ap = pick
                        self.want_dock_after_crate = must_dock
                        self.enroute_fish_ok = not urgent_dock
                        self.enroute_spot_active = False
                        if not self._plan_route(pos, ap, hazards):
                            self.route, self.route_idx, self.route_goal = [ap], 0, ap
                        self.phase = "to_dock"
                        self._set_intent(f"Heading to {self.target_dock['name']} ({why})", "to_dock",
                                         target=ap, spot=self.target_dock["name"])

        # 4. Deliver Castaway aboard -> fish spots along the way, open town Dockmaster (#12655) & piggyback Shipping Crate
        if self.phase == "castaway" and self.castaway_dest is not None:
            dm = self.castaway_dock
            if not self.want_dock_after_crate and self._try_enroute_fishing_spot(w, pos, self.castaway_dest, spy, hazards, now):
                return self.phase
            if not self.route:
                if not self._plan_route(pos, self.castaway_dest, hazards):
                    self.route, self.route_idx, self.route_goal = [self.castaway_dest], 0, self.castaway_dest
            self._set_intent(f"Delivering castaway -> {self.castaway_escort_town}", "castaway",
                             target=self.castaway_dest, spot=dm["name"] if dm else self.castaway_escort_town)
            dm_in_view = boat_dock.find_dockmaster_mobile(w, pos) if dm is not None else None
            at_town_dm = dm is not None and dm_in_view is not None and ocean_nav.ocean_dist(pos, (dm["x"], dm["y"])) <= 14.0
            arrived, stall_abort = (True, False) if at_town_dm else self._sail_along_route(
                pos, own_boat, hazards, now, final_arrival_r=DOCK_ARRIVAL_R,
            )
            if arrived or stall_abort:
                self._stop_ship(now)
                if arrived and dm is not None:
                    # Wait briefly in case Guard Zone already completed escort; then open town Dockmaster (#12655)
                    if not self.cfg.dry_run:
                        self.sleep(0.8)
                        st_d, evs_d = self.io.poll()
                        self._note_deaths(evs_d)
                        try:
                            boat_dock.open_dockmaster(self.io, clock=self.clock, sleep=self.sleep)
                        except Exception as e:
                            log(f"castaway town dockmaster open failed: {e}")
                        self.sleep(0.4)
                        st_d, evs_d = self.io.poll()
                        self._note_deaths(evs_d)
                        # If escort wasn't already tallied by 'arrived home!', count it when castaway left our ship
                        if self.castaway_escort_town is not None and self.castaway_serial is not None:
                            aboard_now = {c.serial for c in fs.find_castaways(st_d["world"], pos, own_ship_serial=own_ser) if c.aboard}
                            if self.castaway_serial not in aboard_now:
                                self.stats.castaways_rescued += 1
                                self._job_event("castaway_rescued", town=self.castaway_escort_town)
                        self._piggyback_shipping_crate(st_d, me, pos, dm, now)
                    else:
                        if self.castaway_escort_town is not None:
                            self.stats.castaways_rescued += 1
                            self._job_event("castaway_rescued", town=self.castaway_escort_town)
                        self._piggyback_shipping_crate(st, me, pos, dm, now)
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
            dm_in_view = boat_dock.find_dockmaster_mobile(w, pos)
            dm_xy = (
                (int(dm_in_view[1]["x"]), int(dm_in_view[1]["y"]))
                if (dm_in_view is not None and dm_in_view[1].get("x") is not None and dm_in_view[1].get("y") is not None)
                else (int(dm["x"]), int(dm["y"]))
            )
            s_xy = (
                (int(s["x"]), int(s["y"]))
                if (s.get("x") is not None and s.get("y") is not None)
                else pos
            )
            dm_cheb = max(abs(s_xy[0] - dm_xy[0]), abs(s_xy[1] - dm_xy[1]))
            # Outlands Dockmaster interaction range is <= 12t (14t triggers 'That dockmaster is too far away.')
            if dm_in_view is not None and dm_cheb <= 11:
                self._stop_ship(now)
                self.phase = "dock"
                return self.phase
            if self.enroute_fish_ok and self._try_enroute_fishing_spot(w, pos, ap, spy, hazards, now):
                return self.phase
            if not self.route:
                if not self._plan_route(pos, ap, hazards):
                    self.route, self.route_idx, self.route_goal = [ap], 0, ap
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
                    if tight and tight != self.route_goal:
                        self._plan_route(pos, tight, hazards)
                    else:
                        self._stop_ship(now)
                        self.phase = "dock"
            return self.phase

        if self.phase == "dock":
            self._set_intent(f"Unloading at {self.target_dock['name'] if self.target_dock else 'dock'}", "dock",
                             spot=self.target_dock["name"] if self.target_dock else None)
            self._organize_loot(w, me)
            dm_xy = (
                (int(self.target_dock["x"]), int(self.target_dock["y"]))
                if (self.target_dock and self.target_dock.get("x") is not None and self.target_dock.get("y") is not None)
                else None
            )
            if not self.cfg.dry_run:
                self._dock_action_with_close_in(
                    lambda: boat_dock.send_shipping_crate(self.io, clock=self.clock, sleep=self.sleep),
                    st, dm_xy, own_boat, now,
                )
            self.stats.crates_sent += 1
            self._job_event("shipping_crate", pos, dock=self.target_dock["name"] if self.target_dock else None,
                            crates=self.stats.crates_sent, special_nets=self.stats.special_nets_looted)
            self._prev_special_nets = 0

            # Re-check whether to Dock + go home or sail straight back out!
            _, finish = self._stop_requested()
            sup = boat_dock.supply_check(w, me)
            if self.want_dock_after_crate or finish or self._time_up(now) or not sup.ok:
                if not self.cfg.dry_run:
                    self._dock_action_with_close_in(
                        lambda: boat_dock.dock_ship(self.io, clock=self.clock, sleep=self.sleep),
                        st, dm_xy, own_boat, now,
                    )
                    h = home_mod.for_character(s.get("name"))
                    if h:
                        st_home = self._recall_own_rune(st, h.get("rune"))
                        if home_mod.at_home(
                            (st_home["world"]["self"].get("x"), st_home["world"]["self"].get("y")),
                            st_home["world"]["self"].get("map"), h
                        ):
                            self._home_unpack_and_dropoff(h)
                self.end_reason = "done" if (finish or self._time_up(now)) else "restock"
                self._set_intent(f"Docked & home ({self.end_reason})", "done")
                return "done"
            # Crate-and-continue: zero launch cooldown!
            self.target_dock = None
            self.want_dock_after_crate = False
            self.route = []
            self.phase = "sail"
            return self.phase

        # 6. Fishing an active Fishing Spot
        if self.phase == "fish":
            step = self.fisher.observe(evs, now)
            if step.net_broke:
                self.stats.net_breaks += 1
            if step.fished_out or self.fisher.fished_out:
                self.stats.spots_fished += 1
                if self.target_spot is not None:
                    self.recent_spots = (self.recent_spots + [self.target_spot])[-RECENT_SPOTS_MAX:]
                self._loot_nearby_corpses(w, me, pos)
                self._organize_loot(w, me)
                # Before leaving a fished-out spot, sail to any remaining out-of-reach sea-monster corpse!
                far_c = self._find_distant_corpse(w, pos)
                if far_c is not None:
                    cser, cpos = far_c
                    self.target_corpse = (cser, cpos)
                    if not self._plan_route(pos, cpos, hazards):
                        self.route, self.route_idx, self.route_goal = [cpos], 0, cpos
                    self.phase = "loot_corpse"
                    return self.phase
                # Check for any Castaway still at the spot OR already boarded mid-spot!
                if self.cfg.rescue_castaways:
                    for ca in fs.find_castaways(w, pos, own_ship_serial=own_ser):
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
                for ca in fs.find_castaways(w, pos, own_ship_serial=own_ser):
                    if ca.aboard or ca.serial in self.skipped_castaways:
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

            if (step.need_closer or self.fisher.need_closer) and self.target_spot is not None:
                # First try walking Logan closer on deck; only move the boat to a tighter standoff (never spot center!)
                mpos_f = (st.get("movement") or {}).get("pos")
                s_before = (int(mpos_f[0]), int(mpos_f[1])) if (mpos_f and len(mpos_f) >= 2) else pos
                p_after = self._step_on_deck_toward(self.target_spot, own_boat=own_boat, max_steps=6, allow_sidestep=True, stop_dist=4)
                if p_after is not None and p_after != s_before:
                    self.fisher.need_closer = False
                    return self.phase
                ap_close = self._spot_standoff_goal(pos, self.target_spot, hazards, min_dist=5.0, max_dist=7.5, ideal_dist=6.0)
                self._plan_route(pos, ap_close, hazards)
                self.phase = "to_spot"
                return self.phase

            # Activate Mariner's Fortune on Ship Abilities Hotbar (0x69C42589) whenever Ready before fishing
            if not self.cfg.dry_run and (now - self.last_ability_t) >= 3.0:
                mf = fc.find_ready_ship_ability(w, "mariner's fortune")
                if mf is not None:
                    mf_g, mf_btn = mf
                    self.io.send(actions.gump_reply(
                        combat._serial(mf_g["serial"]), fc.GUMP_SHIP_ABILITIES, mf_btn,
                        mf_g.get("layout") or "", mf_g.get("lines") or (),
                    ))
                    self.last_ability_t = now
                    log(f"activated Mariner's Fortune (button {mf_btn})")
                    return self.phase

            dser = self.fisher.next_throw(w, pos, now, spot_pos=self.target_spot)
            self._set_intent(f"Fishing spot ({self.fisher.throws} throws, {self.stats.special_nets_looted} nets)",
                             "fish", target=self.target_spot)
            if dser is not None and not self.cfg.dry_run:
                self.io.send(actions.dclick(dser))
            elif dser is None and fs.find_spot_target(w, pos, spot_pos=self.target_spot) is None:
                if self.target_spot is not None and ocean_nav.ocean_dist(pos, self.target_spot) > 12.5:
                    # Drifted/slid out of spot-item sight range (e.g. looting a corpse) -> sail back first
                    ap_back = self._spot_standoff_goal(pos, self.target_spot, hazards)
                    if self._plan_route(pos, ap_back, hazards):
                        self.phase = "to_spot"
                        return self.phase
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
                hold_cnt = fs.hold_item_count(w, self.hold_serial)[0] if self.hold_serial is not None else 0
                nets_now = fs.count_special_nets(w, me, self.hold_serial)
                if nets_now >= 1 or hold_cnt >= 20:
                    self._stop_ship(now)
                    self._piggyback_shipping_crate(st, me, pos, near_dm, now)

        # 7. Sailing to locked Fishing Spot (also adopt a newly locked closer Fishing Spot arrow if we switched)
        if self.phase == "to_spot" and self.target_spot is not None:
            arrow = (w.get("tracking") or {}).get("arrow")
            if arrow and "fishing spot" in (arrow.get("text") or "").lower():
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
            self._set_intent(f"Sailing to Fishing Spot {self.target_spot[0]},{self.target_spot[1]}",
                             "to_spot", target=self.target_spot)
            arrived, stall_abort = self._sail_along_route(pos, own_boat, hazards, now, final_arrival_r=4.0)
            if stall_abort:
                self.recent_spots = (self.recent_spots + [self.target_spot])[-RECENT_SPOTS_MAX:]
                self.target_spot = None
                self.route = []
                self.helm.reset()
                self.phase = "sail"
                return self.phase
            # Stop and fish as soon as we're at the standoff tile OR comfortably within 9.5t with a clickable prop
            if arrived or (
                fs.find_spot_target(w, pos, spot_pos=self.target_spot) is not None
                and (ocean_nav.ocean_dist(pos, self.target_spot) <= 9.5 or self.helm.stall_count >= 1)
            ):
                self._stop_ship(now)
                self.helm.stall_count = 0
                self.fisher.reset()
                self.fish_entered_t = now
                self._fish_deck_positioned = False
                self.phase = "fish"
            return self.phase

        # 8. SailSearch: deliver any Castaway already aboard (e.g. after restart or 2nd castaway),
        #    else lock a Fishing Spot from Spyglass or patrol fresh ocean
        self.phase = "sail"
        self.enroute_spot_active = False
        if self.cfg.rescue_castaways:
            for ca in fs.find_castaways(w, pos, own_ship_serial=own_ser):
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

        # Ensure Spyglass is open & Continuous Search on
        if spy is None:
            self._spy_pending = None
            if (now - self.last_spy_open_t) >= 5.0:
                spies = healing.in_pack(w, me, fs.SPYGLASS_GRAPHIC)
                if spies and not self.cfg.dry_run:
                    self.io.send(actions.dclick(spies[0][0]))
                    self.last_spy_open_t = now
        elif spy is not None:
            if not spy.continuous and (now - self.last_spy_open_t) >= 5.0:
                spy_g = fs.find_spyglass_gump(w)
                if spy_g and self._humanized_spyglass_click(spy, spy_g, spy.toggle_continuous_button, now):
                    self.last_spy_open_t = now
            # Pick closest safe Fishing Spot and click track button (100+i) after a humanized reaction delay
            elif (now - self.last_track_click_t) >= 2.5:
                sc = w.get("spyglass_scan")
                origin = (sc["x"], sc["y"]) if (sc and sc.get("x") is not None) else pos
                spot_row = fs.pick_fishing_spot(spy, origin, recent_spots=self.recent_spots, ship_hazards=hazards)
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
            pwp = self.om.patrol_waypoint(pos, visited=self.visited_patrol, hazards=hazards)
            if pwp is not None:
                self._plan_route(pos, pwp, hazards)
        self._set_intent("Patrolling ocean for Fishing Spots", "sail", target=self.route_goal)
        arrived, stall_abort = self._sail_along_route(pos, own_boat, hazards, now, final_arrival_r=18.0)
        if arrived or stall_abort:
            self.route = []
            self.helm.reset()
        return self.phase

    # ------------------------------------------------------------ full run loop
    def run(self) -> dict:
        t0 = self.wall()
        st, evs = self.io.poll()
        try:
            st = self._ensure_launched(st)
            self.phase = "sail"
            while True:
                now = self.clock()
                res = self.step_once(st, evs, now)
                if res in ("done", "stopped"):
                    break
                self.sleep(TICK_S)
                st, evs = self.io.poll()
        except (Abort, boat_dock.DockError) as e:
            self.end_reason = f"abort: {e}"
            log(f"fishing loop aborted: {e}")
            self._stop_ship(self.clock())
            self._set_intent(f"Stopped: {e}", "stopped")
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


def main(argv=None):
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
        runner = FishingLoop(io, om, cfg, mem=mem, intent_fn=link.intent)
        res = runner.run()
        log(f"fishing finished: {res}")
    finally:
        mem.close()


if __name__ == "__main__":
    main()
