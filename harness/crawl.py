"""Dungeon crawl for the hunt runner (`loop_hunt.py --crawl`; docs/HUNT_LOOP.md "Crawl").

Instead of standing on one fight spot, the runner patrols the dungeon floor: waypoints
covering the walkable area, visited in a staleness-by-distance order at the Mover's
human pace, fighting what it meets within --pull-range of where it stands.

- **The floor** (`Floor`): one dungeon level (floor), numbered from 1 as in the game: the
  tiles reachable from where we stand without crossing a known teleporter (the Mover's
  set: the store's `teleporters` table and the exit tile), from the map (pathfind.Walk,
  the client's own walk rules) or, without one, from walk memory. Route steps to the exit
  spot come from one BFS (`dist_exit`). The crawl stays on the floor it entered
  (`FLOOR`): the NPD is dungeon level 1 only (no teleporter to another part; docs), and
  floor transitions through a teleporter aren't built.
- **Zones** (bands of ZONE_BAND route steps from the arrival, numbered from 1; not game
  levels): the bookkeeping unit of the visit rows (minutes, hits lost, gold, kills,
  survival leaves). Every zone is open from the start (user 2026-12-14: the opening rules,
  time observed in the zone before and its predicted hits lost a minute, kept the crawl by
  the arrival; docs/HUNT_LOOP.md "Crawl"); one that forces `max_leaves` survival leaves in
  a run is closed for the rest of it.
- **Reach** (`Crawl.bound`, set by the hunt loop): how far from the way out
  (`dist_out`: route steps to --leave-gate's moongate, round the --crawl-avoid boxes) the
  patrol may go. A run with --timeout: what the time left covers at HOME_S_PER_STEP a
  step, never under HOME_R. A planned leave due from farther than HOME_R (the loot to take
  home, --kills, a stop request): the hunt goes on toward the way out, waypoint by
  waypoint, and the leave starts inside HOME_R (HuntLoop.hunt_home).
- **Waypoints** (`waypoints`): greedy coverage, roomiest tile first (clearance from the
  walls), each covering the floor tiles within `radius` route steps (never through a
  wall), none next to a teleporter. Each floor tile belongs to its nearest waypoint by
  route (`cells`): the waypoint's area.
- **The efficiency model** (`Model`): per creature type the fights (time, hits lost,
  outcome) and the value a kill (gold and the loot items at their `loot:<name>` price,
  the big drops pooled over every kill: BIG_GP), per zone the minutes, hits lost and gold,
  and per waypoint when it was
  last hunted, persisted as `fight` job events and the episode rows' `crawl` block and
  loaded back from the store at the start (`load_prior`; kills before `fight` events
  existed are rebuilt from the event log). A type's estimates are shrunk toward the pool
  of all fights (`PRIOR_N` pseudo-fights). A type is avoided when its estimated hits
  lost per fight exceed `max_hits` x our max hits, its fights take longer than
  `max_fight_s`, or it made us flee in more than MAX_FLEE of its fights.
- **Avoided creatures** become Mover danger zones (AVOID_R, also from where they were last
  seen, for DANGER_S) and their areas are skipped; they are fought only when they attack.
- **Choosing the next waypoint** (`Crawl.choose`): the one hunted longest ago, earlier
  runs' visits included (the store), compared in steps of STALE_STEP_S, one never hunted
  first; among equals staleness / (1 + route steps / D0), with a little noise; one where
  players or pets were seen lately (they steal kills) only when no other is left. Depleted
  areas (targets came, then none for `depleted_s`) rest for RESPAWN_S. Out of reach (above):
  the nearest waypoint nearer the way out.
- **At a waypoint**: a glance of about `dwell` s when nothing showed up; while targets
  keep coming, stay until none for `depleted_s` (then the area is depleted). LOOK_ON: one
  looked at from SEEN_R with no monster in view, neither: on at once. STAY_OVER: no wait for
  `depleted_s` either once nothing may still come of the stay.

Run: python harness/crawl.py floor [--spot X Y]   (the NPD floor graph from the map)
     python harness/crawl.py priors              (the per-creature and per-zone priors)
"""
import argparse
import bisect
import collections
import contextlib
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import aggro  # noqa: E402
import combat  # noqa: E402
import hunt_return  # noqa: E402
import nav  # noqa: E402
import pathfind  # noqa: E402
import tamer  # noqa: E402
import threats  # noqa: E402
from agent_link import Abort, log  # noqa: E402

# measured in the NPD (memory store 2026-10-03, docs/HUNT_LOOP.md "Crawl"): used when the
# store has no fights at all
DEFAULT_FIGHT = {"fight_s": 63.0, "hits": 34.6, "value": 13.7}
FLOOR = 1               # the dungeon level crawled: the one entered (the NPD has only level 1)
ZONE_BAND = 40          # route steps from the arrival per zone (the visit rows' bookkeeping unit)
PRIOR_N = 2.0           # pseudo-fights: a type's estimate starts at the pool of all fights
FLEE_PRIOR = 0.05       # the pool's share of fights we fled from
MAX_FLEE = 0.3          # avoid a type we fled from in more than this share (estimate)
AVOID_R = 6             # tiles: danger zone around an avoided creature [INFERENCE: aggro range]
DANGER_S = 300.0        # an avoided creature's last sighting shapes routes this long
CROWD_S = 300.0         # players / pets seen at a waypoint put it behind every other this long (choose)
RESPAWN_S = 600.0       # a depleted area rests this long [INFERENCE: spawn timers unknown]
# A --crawl-prefer box's waypoints come before every other (choose), and one depleted there rests only this long: a
# camp where the spawn is dense (user 2026-12-19: "a target rich environment in the southwest part of the Winterlands
# area, a Santa's workshop themed compound"; winterlands.WORKSHOP_BOX): the workshop kinds' respawn measured live
# 2026-12-20, a new one of the kind within 3 tiles of a kill 113-1,279 s later, median 276 (110 gaps; NIGHTLY_TODO.md)
PREFER_REST_S = 276.0
CHAIN = True            # a patrol leg goes on to the next waypoint without a stop (Crawl.chain); the simulator's switch
CLOSED_WP = True        # no waypoint by a live vampiric consort's spawn spot (closed_wp; the batch's test variant: False)
AWAKE_SHY_REST_S = 60.0  # a waypoint whose way runs into an awake purger's or blightmare's shot rests this long (one
#                         on another player's pets is killed or gone within a minute or two [INFERENCE])
PATROL_ROUND_SHOT = True  # a patrol walk's route keeps out of the awake shooters' shots its waypoint was chosen clear of
#                           (Crawl.round_shot)
SHOT_BOX_N = 2            # ...and once patrol walks stopped this many times in an awake one's shot within SHOT_BOX_S, a
SHOT_BOX_S = 15.0         #    way round through a --crawl-avoid box counts as none (Crawl.shot_tiles); N 0: never so
SHOT_WAIT_S = 60.0      # the most the crawl waits out of an awake shooter's shot that covers every way on, with no kill
#                         between; then on past it with the pets on guard (Team.waited). Live 2026-11-22 20:07:44-20:17
#                         (hunt-20261122-190724-5bf4, TT level 2): a soulcatcher on the stairs south of the arrival nook,
#                         woken by the pets' mariner fight beside it, stayed in war mode 14 tiles off and out of sight
#                         (no 0x20 peace in 9 min); "waiting out of it" had no end. Its other holds that day: 2-8 s
SHOT_WAIT_GAP_S = 60.0  # ...a shooter not holding us this long starts its count again
SPOT_SAME_R = 80        # earlier crawl visits from a start this close count as the same floor (load_prior; live the
#                         Mausoleum runs started 21, then 53 tiles from each other and twice began with no history)
STALE_STEP_S = 600.0    # "hunted longest ago" in steps of this (choose): RESPAWN_S, an area older than it is full again
STALE_MAX_S = 7 * 86400.0   # ...and beyond this, or never hunted, the same
D0 = 20.0               # route steps that halve a waypoint's score among those equally stale
HOME_R = 120            # route steps from the way out within which a planned leave starts its walk, and the reach a
#                         timed run keeps to its end. Simulator 2026-12-14 (Ossuary level 3, 283 time-up leaves, docs/SIM.md
#                         "The Ossuary: zones, reach and the way home"): from 0-60 steps 0 of 62 died (34-70 s to the gate),
#                         from 61-120 10 of 206 (378 s, inside the leave's fought leg), from farther 9 of 15 (690-907 s,
#                         past it). At 60 Maus 3, whose loot leaves start 61-110 steps off, hunted home 88 times in 160
#                         runs for a median 198 s each: kills 161 -> 151 an hour, banked 147k -> 134k; at 120 none, 161
HOME_S_PER_STEP = 4.0   # seconds a route step of the way out takes with its fights (the same leaves: 378 s from 61-120)
HOME_STRIDE = 40        # heading back toward the way out, the patrol's legs go up to this many route steps (choose):
#                         with the nearest waypoint nearer it each time, 4 of 19 hunts home from 180-338 steps were
#                         still 249+ steps off after 20 min, 67 s a leg (simulator, 90-minute visits, 2026-12-14)
TELEPORT_GAP = 2        # no waypoint within this many tiles of a teleporter
MAX_ROUTE = 400         # floor BFS bound (route steps from the start)
MAX_TILES = 60000
SEEK_R = 18             # a monster in view this close (the client's view range) is patrolled toward (Crawl.seek)
SEEK_KILL_S = 20.0      # ...scored by its value a kill over the time the kill costs: the fight, this much more (the loot,
#                         the care, the next pull: live 37.9 s on Maus 3 per kill 2026-10-22..25 against a 15.7 s mean fight)
SEEK_STEP_S = 0.3       # ...and the walk there by route (live patrols ~0.28 s a step with the pets)
VALUE_ITEMS = True      # a kill's value counts its loot items at their `loot:<name>` price (Model.add_value), not its gold
#                         coins alone (live the items are 20-36 % of what the visits carried home; docs/NIGHTLY_TODO.md
#                         Done "most-gold-an-hour"). On since 2026-12-16 (user: "I'm not concerned about pet deaths"): the
#                         simulator's full value banked an hour rose with it on every level and seed block (Maus 3,
#                         Ossuary 3, Inferno 2 at seed 17; Inferno 2 at 113 and 209: +0.3 to +1.5 %) and runs with a death
#                         never rose; Inferno 2's pet deaths went 44 -> 54 in 288 runs (docs/SIM.md "Value a kill")
AVOID_TYPES_FLAG = True # --no-crawl-avoid-types (--pets' default) pulls a type unless a fight with it costs more than all our
#                         hits, and keeps the patrol off such a one (Crawl.type_avoided). Until 2026-12-24 the flag only took
#                         away the danger zone and the "crawl: avoiding" line, and the pull was refused in silence: live
#                         2026-12-23 14:25:31-42 (hunt-20261223-140109-e67f) the black ice, 55 hits a fight over the store's
#                         30, was never a target, the patrol went on to 3 off it with the pets 13 behind, and it woke on
#                         Logan, -64. Of the store's types then the hoary wyrm alone stays refused (119 over 7 fights)
KILL_COST = False       # the seek's value a kill less its cost: the heal potions for its hits lost (POTION_GP a POTION_HEAL
#                         hits), and a type in DEATH_AVOID_N+ of our monster deaths at this place at a rate a kill over
#                         the place's avoided (Model.death_avoid). Off: Maus 3 banked 2.1 % less value an hour with it
#                         (its runs with a death 27 -> 21 of 96), Ossuary 3 and Inferno 2 the same (docs/SIM.md "Value a
#                         kill")
POTION_GP = 10.0        # gold a heal potion: the only potion price on record, a lesser heal at the Shelter healer (store
#                         #29); the prices table has none
POTION_HEAL = 27.5      # hits a heal potion heals: 20-35 since the 2025-06-06 patch (store #4909)
DEATH_AVOID_N = 2       # our monster deaths (not PK) a type took part in at this place before it may be avoided for them
DEATH_LINK_S = 30.0     # a fight spanning a death or ended this long before it took part in it (sim/value_scan.py)
FIGHT_GAP_S = 3600.0    # a kill's rebuilt fight starts at the serial's intents chained to it by shorter gaps than this
                        # (fights_from_events: a reused serial's intent weeks before was another monster's; live the
                        # longest rebuilt fight otherwise 845 s)
BIG_GP = 10_000         # an item worth this much a piece is a big drop (aspect and chromatic cores, research materials,
#                         the dearer maps): live a chance a kill the same for every type of a level (the store to
#                         2026-12-16: Maus 3 101 in 5,020 kills, chi-square 18.5 on 18 df; Ossuary 2 14 in 1,545, 16.6
#                         on 17; Inferno 2 6 in 556, 4.0 on 7; Tidal Tomb 2 150 in 6,538, 17.4 on 15), so a type's own
#                         few say nothing of it: the Model pools them over every kill (sim/value_scan.py `pooled`)
SEEK_EVERY_S = 1.0      # the patrol's look for one (interrupt) at most this often
SEEN_R = 7              # a waypoint in our line of sight this near counts as looked at (Crawl.glimpse, interrupt)
LOOK_ON = True          # a waypoint looked at from SEEN_R (interrupt's stop) with no monster in view (Crawl.in_view):
#                         no glance and no --crawl-depleted-s wait there, the next leg in the same tick (run review
#                         hunt-20261219-161551-c22a finding 1: Aegis 3, 32 such stops of ~2 s a run, nothing in view).
#                         Simulator, 32 runs a seed, off -> on: Aegis 3 (seeds 17, 117) value banked 141.3k -> 143.5k an
#                         hour, no Logan death in either; Aegis 4 163.2k -> 163.0k, 13 -> 13 runs with one; Ossuary 3
#                         176.2k -> 183.1k, 3 -> 2 (docs/SIM.md "Aegis Keep")
STAY_OVER = True        # --pets: ...and a productive waypoint stood on is left as depleted at once, --crawl-depleted-s not
#                         stood out, when nothing may still come of the stay (Crawl.stay_over: nothing in view, no corpse
#                         queued, nothing gone alive, no channel running or needed). Live 2026-12-26 08:23:01-08:23:04
#                         (hunt-20261226-081758-9dad finding 3, Tidal Tomb 3; 08:22:12 the same): the corpse looted, both
#                         pets at 100 %, nothing within 14, 2-3 s stood to the clock's end; ~140 such stops in 30 hunts.
#                         Playbook P19, P0
HOME_DROP = True        # the waypoint held from before is dropped once it is out of the reach the next choice is put to
#                         (Crawl.in_reach: hunting home, a --timeout bound; idle). Live 2026-12-26 09:55:37-09:57:28
#                         (hunt-20261226-093631-e5ea finding 1, Tidal Tomb 3): hunting home from (7153, 2146) he went on
#                         toward (7113, 1986), picked a minute before, a route of 164 steps away from the way out, 111 s;
#                         8 of 158 hunts home since 2026-12-19. Playbook P12, P0
PASSED_KEEP = True      # a monster the fight passed over (HuntLoop.skip) while awake: the patrol drops a goal at it (idle)
PASSED_NEAR_R = 10      # ...and no monster this near it is sought (seek: aggro.AGGRO, the room round their fight)
PASSED_KEEP_R = 3       # ...and its routes keep this far off it (observe's danger zone; an area hitter: its area). Live
                        # 2026-12-18 22:55:42 the patrol went on to the tile of an apostate captain another player's pet
                        # fought, the off-tank steps from there woke the room behind it; dead 22:57:08 (test_sim
                        # test_time_passed_over_patrol; off: the batch's switch)
HIT_KEEP = True         # ...the same for an awake area hitter (Team.area_r, pacified ones of tamer.CALM_HITS too) left to other
#                         players (HuntLoop.left_alone): its keep no-go for the patrol, which stops as one comes within it (hit_near).
#                         Live 2026-12-25 (hunt-20261225-125526-0afa finding 2) 13:06:07 four steps of patrol past an awake
#                         winter storm on another player, 2 off it, -14 -13; 13:10:29 at one closing from 12 off, 1 off it,
#                         100 -> 71: neither was in HuntLoop.skip (wl_leftover). Playbook P2, P6 (a switch for the simulator)
LEFT_R = 15             # a patrol leg to a waypoint LEFT_FAR+ from every monster we passed over or keep off within
LEFT_FAR = 20           # this many tiles leaves them (left_behind: logged and counted `walk_aways`; live 2026-12-13
#                         00:04:16, Maus 3, 119 steps from a corpse purger and three bound souls never fought)
LEFT_STAY = False       # ...instead a waypoint within LEFT_FAR of them, once a monster per RESPAWN_S (stayed). Off: Maus 3,
#                         2 x 98 runs, walk-aways 20.5 -> 10.7 an hour but kills 136.5 -> 134.6, banked 135.2k -> 133.1k,
#                         damage on Logan 939 -> 1,008 an hour (docs/SIM.md "Maus 3: the patrol at a purger's neighbours")
ARTICLE = re.compile(r"^(a|an|the)\s+", re.I)


def type_key(name) -> str:
    """'a giant rat' -> 'giant rat' (a creature type: its name without the article)."""
    return ARTICLE.sub("", (name or "").strip().lower()) or "?"


def cheb(a, b) -> int:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


# --------------------------------------------------------------------------- the floor
class Floor:
    """Walkable tiles (2D) with their neighbours, and route steps to `exit_tile`."""

    def __init__(self, adj: dict, exit_tile):
        self.adj = adj
        self.exit = tuple(exit_tile)
        self.dist_exit = self.bfs(self.exit)

    def __contains__(self, t) -> bool:
        return tuple(t[:2]) in self.adj

    def __len__(self) -> int:
        return len(self.adj)

    def bfs(self, src, limit: int | None = None, blocked=frozenset(), goals=None) -> dict:
        """{tile: route steps from src} over the floor (up to `limit` steps), never onto a `blocked` tile. `goals`: stop
        once every one of these tiles has its steps (Crawl.seek: a whole floor's BFS is 0.1-0.16 s on Winterlands'
        26,000 tiles, and seek's every second was the walk's slowest step, simulator profile 2026-12-19)."""
        src = tuple(src[:2])
        if src not in self.adj:
            return {}
        dist, q = {src: 0}, collections.deque([src])
        left = set(goals) - {src} if goals is not None else None
        while q:
            if left is not None and not left:
                break
            c = q.popleft()
            dc = dist[c]
            if limit is not None and dc >= limit:
                continue
            for n in self.adj[c]:
                if n not in dist and n not in blocked:
                    dist[n] = dc + 1
                    q.append(n)
                    if left is not None:
                        left.discard(n)
        return dist

    def nearest(self, pos, reach: int = 3):
        """The floor tile nearest `pos` (pos itself when on the floor), or None."""
        pos = tuple(pos[:2])
        if pos in self.adj:
            return pos
        near = [(cheb(pos, (pos[0] + dx, pos[1] + dy)), (pos[0] + dx, pos[1] + dy))
                for dx in range(-reach, reach + 1) for dy in range(-reach, reach + 1)
                if (pos[0] + dx, pos[1] + dy) in self.adj]
        return min(near)[1] if near else None


def floor_from_map(walk, start, exit_tile, teleporters, one_way=None) -> Floor:
    """The floor from the map: BFS over (x, y, z) with walk.can_walk (pathfind.Walk)
    from `start` (x, y, z), never onto a tile in `teleporters` except `exit_tile`. A one-way
    teleporter's tile (`one_way` {(x, y): rule}, pathfind.fires) is floor where a step onto it
    doesn't fire (Shadowspire's strips: each landing's way off crosses the other strip)."""
    one_way = one_way or {}
    tele = set(teleporters) - {tuple(exit_tile)} - set(one_way)
    s = (int(start[0]), int(start[1]), int(start[2]))
    seen, q, adj, depth = {s}, collections.deque([s]), {}, {s: 0}
    while q and len(adj) < MAX_TILES:
        cur = q.popleft()
        x, y, z = cur
        here = adj.setdefault((x, y), set())
        if (x, y) == tuple(exit_tile) and cur != s:
            continue                       # the exit tile ends a route: nothing beyond it
        for d in range(8):
            n = walk.can_walk(x, y, z, d)
            if n is None or n[:2] in tele:
                continue
            if n[:2] in one_way and n[:2] != tuple(exit_tile) and pathfind.fires(one_way[n[:2]], d, n[2]):
                continue
            here.add(n[:2])
            adj.setdefault(n[:2], set()).add((x, y))
            if n not in seen and depth[cur] < MAX_ROUTE:
                seen.add(n)
                depth[n] = depth[cur] + 1
                q.append(n)
    return Floor({t: tuple(sorted(v)) for t, v in adj.items()}, exit_tile)


def cut_floor(floor: Floor, walls) -> Floor:
    """`floor` less the `walls` tiles (a locked door's leaves) and every tile reached only through them."""
    walls = set(walls)
    cut = Floor({t: tuple(n for n in ns if n not in walls) for t, ns in floor.adj.items() if t not in walls},
                floor.exit)
    cut.adj = {t: ns for t, ns in cut.adj.items() if t in cut.dist_exit}
    return cut


def floor_ahead(mover, landing, exit_tile) -> dict | None:
    """The floor from the map for a landing known before we stand on it (`landing`: (facet, x, y, z), where the last
    --enter-via teleporter puts us), built at the run's start, before the recall in (HuntLoop.read_store), with
    the teleporters known then and none of the level's ground items (none in view yet; live 2026-12-16 the Ossuary 3,
    Cavernam 3 and Inferno 2 floors held 10,829, 14,752 and 27,482 tiles built either way). Crawl.setup takes it when
    we land there with the same teleporters known. None without the map. Its own Walk: the mover's keeps its ground
    items and caches (its sight, los.sight_for, takes them as they are)."""
    facet, start = landing[0] or 0, tuple(landing[1:4])
    walk = pathfind.Walkers(no_sinks=mover.walkers.no_sinks).get(facet, (), inside=start) if mover.use_map else None
    if walk is None:
        return None
    tele, one_way, t0 = set(mover.teleporter_tiles(facet)), dict(mover.one_way(facet)), time.monotonic()
    floor = floor_from_map(walk, start, exit_tile, tele, one_way)
    return {"facet": facet, "start": start, "exit": tuple(exit_tile), "tele": tele, "one_way": one_way, "floor": floor,
            "s": time.monotonic() - t0}


def floor_from_memory(mem: nav.WalkMemory, start, exit_tile, teleporters) -> Floor:
    """The floor from walk memory (no map): its confirmed moves, both ways, from the
    tiles reachable from `start`, never through a tile in `teleporters` but `exit_tile`."""
    tele = set(teleporters) - {tuple(exit_tile)}
    nb = collections.defaultdict(set)
    for a, b in mem.edges:
        if a in tele or b in tele:
            continue
        nb[a].add(b)
        nb[b].add(a)
    start = tuple(start[:2])
    adj, q = {}, collections.deque([start])
    seen = {start}
    while q:
        c = q.popleft()
        adj[c] = tuple(sorted(nb[c]))
        for n in nb[c]:
            if n not in seen:
                seen.add(n)
                q.append(n)
    return Floor(adj, exit_tile)


# --------------------------------------------------------------------------- waypoints
def clearance(floor: Floor) -> dict:
    """{tile: steps to the nearest tile with a missing neighbour (a wall or the edge)}."""
    edge = [t for t, ns in floor.adj.items() if len(ns) < 8]
    dist, q = {t: 0 for t in edge}, collections.deque(edge)
    while q:
        c = q.popleft()
        for n in floor.adj[c]:
            if n not in dist:
                dist[n] = dist[c] + 1
                q.append(n)
    return dist


def waypoints(floor: Floor, radius: int, teleporters=()) -> list:
    """Greedy coverage of the floor: the roomiest uncovered tile (clearance, then nearest
    the exit) becomes a waypoint covering every tile within `radius` route steps of it
    (route, not straight line: never through a wall). No waypoint within TELEPORT_GAP of a
    teleporter (a tile only those could cover stays uncovered). Ordered by route steps
    from the exit."""
    clear = clearance(floor)
    tele = list(teleporters)
    order = sorted(floor.adj, key=lambda t: (-clear.get(t, 0), floor.dist_exit.get(t, 1 << 30), t))
    covered, out = set(), []
    for t in order:
        if t in covered or t not in floor.dist_exit or any(cheb(t, p) <= TELEPORT_GAP for p in tele):
            continue
        out.append(t)
        covered.update(floor.bfs(t, radius))
    return sorted(out, key=lambda t: (floor.dist_exit[t], t))


def cells(floor: Floor, wps: list) -> dict:
    """{tile: index of its nearest waypoint by route} (multi-source BFS)."""
    own = {w: i for i, w in enumerate(wps)}
    q = collections.deque(wps)
    while q:
        c = q.popleft()
        for n in floor.adj[c]:
            if n not in own:
                own[n] = own[c]
                q.append(n)
    return own


def tour(floor: Floor, wps: list) -> list:
    """A loop through every waypoint (`--crawl-loop`): from the one nearest the exit, always on to
    the nearest unvisited one by route steps; the last leads back to the first. -> indices."""
    if not wps:
        return []
    dist = [floor.bfs(w) for w in wps]
    left = set(range(len(wps)))
    cur = min(left, key=lambda i: (floor.dist_exit.get(wps[i], 1 << 30), i))
    order = [cur]
    left.discard(cur)
    while left:
        cur = min(left, key=lambda i: (dist[cur].get(wps[i], 1 << 30), i))
        order.append(cur)
        left.discard(cur)
    return order


# --------------------------------------------------------------------------- the model
class Model:
    """Per creature type: fights [(fight_s or None, hits lost, outcome)], value per kill (gold and the items under
    BIG_GP; the big drops pooled over every kill). Per zone: seconds, hits lost, gold, kills, survival leaves (store +
    this run). `hunted`: {waypoint tile: the time (time.time) we last hunted there} from earlier runs."""

    def __init__(self, fights=(), zones=None, hunted: dict | None = None):
        self.fights = collections.defaultdict(list)     # type -> [(fight_s, hits, outcome)]
        self.value = collections.defaultdict(list)      # type -> [gold + small items a kill; 0: no corpse / taken]
        self.big_gp = 0.0                               # the big drops (BIG_GP) of every kill in `value`
        self.death_avoid = {}                           # type -> why: its share of our deaths here (KILL_COST)
        self._pool_cache = None                         # _pool() until the next fight or value
        for f in fights:
            self.add_fight(f["name"], f.get("fight_s"), f.get("hits") or 0, f.get("outcome") or "kill")
            if f.get("gold") is not None:
                self.add_value(f["name"], f["gold"], f.get("items_gp") or 0.0, f.get("big_gp") or 0.0)
        self.zones = collections.defaultdict(lambda: {"s": 0.0, "hits": 0, "gold": 0, "kills": 0, "leaves": 0})
        for k, v in (zones or {}).items():
            row = self.zones[int(k)]
            for f in row:
                row[f] += v.get(f) or 0
        self.hunted = dict(hunted or {})

    # ---- creature types
    def add_fight(self, name, fight_s, hits, outcome):
        self.fights[type_key(name)].append((fight_s, hits, outcome))
        self._pool_cache = None

    def add_value(self, name, gold, items_gp=0.0, big_gp=0.0):
        """A kill's loot: its gold, its items' value (hunt_return.price) and of that the big drops' (BIG_GP a piece),
        which go to the pool of every kill. VALUE_ITEMS off: its gold alone."""
        if not VALUE_ITEMS:
            items_gp = big_gp = 0.0
        self.value[type_key(name)].append(gold + items_gp - big_gp)
        self.big_gp += big_gp
        self._pool_cache = None

    def _pool(self):
        """The prior means over every fight (DEFAULT_FIGHT when there are none); `big`: the big drops a kill."""
        if self._pool_cache is None:
            all_f = [f for fs in self.fights.values() for f in fs]
            timed = [f[0] for f in all_f if f[0] is not None and f[2] == "kill"]
            vals = [v for vs in self.value.values() for v in vs]
            self._pool_cache = {
                "fight_s": sum(timed) / len(timed) if timed else DEFAULT_FIGHT["fight_s"],
                "hits": sum(f[1] for f in all_f) / len(all_f) if all_f else DEFAULT_FIGHT["hits"],
                "value": sum(vals) / len(vals) if vals else DEFAULT_FIGHT["value"],
                "big": self.big_gp / len(vals) if vals else 0.0,
                "flee": FLEE_PRIOR}
        return self._pool_cache

    def estimate(self, name) -> dict:
        """Shrunk estimates for a type: fights `n`, `fight_s` (kills only), `hits` lost per fight, `value` per kill
        (gold and small items shrunk to the pool, 0 for a kill a pet or player looted, and the pool's big drops a kill),
        `flee` share."""
        fs, vs, pool = self.fights.get(type_key(name), []), self.value.get(type_key(name), []), self._pool()

        def shrink(vals, prior):
            return (PRIOR_N * prior + sum(vals)) / (PRIOR_N + len(vals))
        timed = [f[0] for f in fs if f[0] is not None and f[2] == "kill"]
        est = {"n": len(fs), "kills": sum(1 for f in fs if f[2] == "kill"),
               "fight_s": shrink(timed, pool["fight_s"]),
               "hits": shrink([f[1] for f in fs], pool["hits"]),
               "value": shrink(vs, pool["value"]) + pool["big"],
               "flee": shrink([1.0 if f[2] == "fled" else 0.0 for f in fs], pool["flee"])}
        est["cost"] = est["hits"] * POTION_GP / POTION_HEAL       # the heal potions for its hits lost (KILL_COST)
        return est

    def avoid(self, name, hits_max, max_hits: float, max_fight_s: float) -> str | None:
        """Why a type is too strong or too slow for us now, or None."""
        if KILL_COST and type_key(name) in self.death_avoid:
            return self.death_avoid[type_key(name)]
        e = self.estimate(name)
        if not e["n"]:
            return None                       # never fought: the pool says nothing about it
        if e["flee"] > MAX_FLEE:
            return f"fled from it in {e['flee']:.0%} of fights (est.)"
        if hits_max and e["hits"] > max_hits * hits_max:
            return f"{e['hits']:.0f} hits lost per fight (est.) > {max_hits:.0%} of {hits_max}"
        if e["fight_s"] > max_fight_s:
            return f"{e['fight_s']:.0f} s per kill (est.) > {max_fight_s:.0f} s"
        return None

    # ---- zones
    def add_zone(self, k, **inc):
        row = self.zones[k]
        for f, v in inc.items():
            row[f] += v


# --------------------------------------------------------------------------- the store
def kill_loot(con) -> list:
    """[(the `loot` job event, (gold, items gp, big drops gp) or None for a refused corpse: not our kill's)] of the
    store: each item priced by hunt_return.loot_item_gp (its own `name`, else the store's `names` events for the older
    events), the big drops those of BIG_GP a piece."""
    rows = [json.loads(d) for (d,) in con.execute("SELECT data FROM job_events WHERE job='hunt' AND kind='loot'")]
    gold_g = f"0x{combat.GOLD_GRAPHIC:04X}"
    need = {int(it["serial"], 16) for e in rows if not e.get("refused") for it in e.get("items") or ()
            if not it.get("name") and it.get("graphic") != gold_g and isinstance(it.get("serial"), str)}
    names, prices = hunt_return.store_names(con, need), hunt_return.store_prices(con)
    out = []
    for e in rows:
        if e.get("refused"):
            out.append((e, None))
            continue
        items = big = 0.0
        for it in e.get("items") or ():
            if it.get("graphic") == gold_g:
                continue
            gp, _ = hunt_return.loot_item_gp(it, names, prices)
            items += gp
            if gp >= BIG_GP * (it.get("amount") or 1):
                big += gp
        out.append((e, (e.get("gold") or 0, items, big)))
    return out


def death_avoid(con, spot) -> dict:
    """{type: why} of the types in DEATH_AVOID_N+ of our monster deaths (not PK) within hunt_return.PLACE_R of `spot`
    at a rate a kill over the place's: a death's types are the fights spanning it (or ended DEATH_LINK_S before it),
    its attackers and the hostile monsters among its threats (sim/value_scan.py's rule); kills: the `kill` events
    there."""
    if spot is None:
        return {}

    def near(x, y):
        return x is not None and y is not None and cheb((x, y), spot) <= hunt_return.PLACE_R
    kills = collections.Counter()
    for x, y, d in con.execute("SELECT x, y, data FROM job_events WHERE job='hunt' AND kind='kill'"):
        if near(x, y):
            kills[type_key(json.loads(d).get("name"))] += 1
    spans = []
    for t, x, y, d in con.execute("SELECT t, x, y, data FROM job_events WHERE job='hunt' AND kind='fight'"):
        if near(x, y):
            e = json.loads(d)
            spans.append((t - (e.get("fight_s") or 0.0), t + DEATH_LINK_S, type_key(e.get("name"))))
    deaths, last = collections.Counter(), None
    n = 0
    for t, x, y, d in con.execute("SELECT t, x, y, data FROM job_events WHERE job='hunt' AND kind='death' ORDER BY t"):
        e = json.loads(d)
        if (last is not None and t - last <= 60.0) or not near(x, y):
            continue
        last = t
        if (e.get("cause") or "") == "pk":
            continue
        n += 1
        took = {ty for a, b, ty in spans if a <= t <= b}
        took |= {type_key(a if isinstance(a, str) else a.get("name")) for a in e.get("attackers") or ()}
        took |= {type_key(h.get("name")) for h in ((e.get("threats") or {}).get("threats") or ())
                 if h.get("hostile") and h.get("kind") == "monster"}
        deaths.update(took)
    rate = n / max(1, sum(kills.values()))
    return {ty: f"in {k} of our {n} deaths here, {k / kills[ty]:.2%} a kill against the place's {rate:.2%}"
            for ty, k in deaths.items() if k >= DEATH_AVOID_N and kills[ty] and k / kills[ty] > rate}


def _hunt_windows(con):
    return [(a, b, json.loads(d)) for a, b, d in con.execute(
        "SELECT t_start, t_end, data FROM episodes WHERE loop='hunt' AND t_end IS NOT NULL ORDER BY t_start")]


def fights_from_events(con, windows, skip=frozenset(), loot=None) -> list:
    """Fights rebuilt from the event log for `kill` job events without a `fight` event
    (before the crawl recorded them): the attack/cast intents at the serial up to the kill, each less than FIGHT_GAP_S
    after the one before and the last as near the kill, start it at the first of them; the kill ends it (live
    2026-12-18 the server had given one pincer crab the serial of a monster attacked 37 days before, and from that
    intent the fight was 3,230,264 s and 195,393 hits, which took the pool from 10.6 to 161.2 s a kill and from 3.27
    to 8.51 hits a fight); hits lost = the '-N' overhead numbers on us in between (us: the
    attackers of the 0x2F swings, all our own on Outlands; threats.py); gold and items from the loot
    event (its `mob`, else the corpse named by the 0xDEAD event; `loot`: kill_loot's, else read).
    The event log is read only where the result looks (live 2026-12-17 the hunt windows since 2026-10-02 held 1.3M
    intents and 3.3M speech events, 15-23 s of every run's start at home, HuntLoop.read_store): the hunt's attack/cast
    intents picked by SQLite, the overhead numbers only between a fight's start and its kill, the deaths only of
    the corpses a loot event names without its mob."""
    if not windows:
        return []
    lo, hi = windows[0][0] - 60, windows[-1][1] + 60
    kills = [(t, json.loads(d)) for t, d in con.execute(
        "SELECT t, data FROM job_events WHERE job='hunt' AND kind='kill' ORDER BY t")]
    kills = [(t, d) for t, d in kills if d.get("serial") not in skip]
    if not kills:
        return []
    intents = collections.defaultdict(list)     # serial -> the times of the hunt's attack/cast intents at it
    for t, s in con.execute("SELECT t, json_extract(data, '$.intent.target_serial') FROM events "
                            "WHERE ev='agent_intent' AND t BETWEEN ? AND ? AND data LIKE '%target_serial%' "
                            "AND json_extract(data, '$.intent.loop') = 'hunt' "
                            "AND json_extract(data, '$.intent.kind') IN ('attack', 'cast') ORDER BY t", (lo, hi)):
        if s:
            intents[int(s, 16)].append(t)

    def start(t, s):
        """The fight's start: the first of the serial's intents chained to the kill by gaps under FIGHT_GAP_S (None:
        no intent at it in the FIGHT_GAP_S before the kill)."""
        ts = intents.get(s) or ()
        k = bisect.bisect_right(ts, t) - 1
        if k < 0 or t - ts[k] >= FIGHT_GAP_S:
            return None
        while k > 0 and ts[k] - ts[k - 1] < FIGHT_GAP_S:
            k -= 1
        return ts[k]
    t0s = [start(t, int(d["serial"], 16)) for t, d in kills]
    selfs = {json.loads(d).get("attacker") for (d,) in con.execute(
        "SELECT data FROM events WHERE ev='swing' AND t BETWEEN ? AND ?", (lo, hi))}
    spans = []                                   # [t0, t] of the fights with a start, merged
    for a, b in sorted((t0, t) for (t, _), t0 in zip(kills, t0s) if t0 is not None):
        if spans and a <= spans[-1][1]:
            spans[-1][1] = max(spans[-1][1], b)
        else:
            spans.append([a, b])
    hurt = []
    for a, b in spans:
        for t, d in con.execute(
            "SELECT t, data FROM events WHERE t BETWEEN ? AND ? "
            "AND (ev='damage' OR (ev='speech_heard' AND data LIKE '%\"text\": \"-%')) ORDER BY t",
            (a, b),
        ):
            e = json.loads(d)
            if e.get("serial") not in selfs:
                continue
            if e.get("ev") == "damage":
                amt = int(e.get("amount") or 0)
                if amt > 0:
                    hurt.append((t, amt))
            elif (e.get("text") or "")[1:].isdigit():
                hurt.append((t, int(e["text"][1:])))
    hurt_t = [t for t, _ in hurt]
    loot = loot if loot is not None else kill_loot(con)
    corpses = sorted({int(e.get("corpse") or "0", 16) for e, _ in loot if not e.get("mob")})
    corpse_mob = {}
    for i in range(0, len(corpses), 500):        # SQLite's bound parameters per statement
        part = corpses[i:i + 500]
        for c, s in con.execute(f"SELECT json_extract(data, '$.corpse'), json_extract(data, '$.serial') FROM events "
                                f"WHERE ev='mobile_death' AND t BETWEEN ? AND ? "
                                f"AND json_extract(data, '$.corpse') IN ({','.join('?' * len(part))}) ORDER BY t",
                                (lo, hi, *part)):
            corpse_mob[c] = s
    value = {}
    for e, v in loot:
        mob = int(e["mob"], 16) if e.get("mob") else corpse_mob.get(int(e.get("corpse") or "0", 16))
        if mob is not None:
            value[mob] = v                       # None (refused): not our kill's loot
    out = []
    for (t, d), t0 in zip(kills, t0s):
        s = int(d["serial"], 16)
        hits = sum(v for _, v in hurt[bisect.bisect_left(hurt_t, t0):bisect.bisect_right(hurt_t, t)]) \
            if t0 is not None else None
        out.append({"name": d.get("name"), "fight_s": (t - t0) if t0 is not None else None,
                    "hits": hits or 0, "outcome": "kill", **_loot_fields(value.get(s, (0, 0.0, 0.0)))})
    return out


def _loot_fields(v) -> dict:
    """A fight's `gold`, `items_gp`, `big_gp` for Model from kill_loot's triple (None: no sample)."""
    return {"gold": None} if v is None else {"gold": v[0], "items_gp": v[1], "big_gp": v[2]}


def prior_fights(con) -> list:
    """load_prior's fights: every `fight` job event (gold and items joined from the loot events by mob serial:
    kill_loot) and the older kills rebuilt from the event log. The slow part of the crawl's model, the spot's or not
    (live 2026-12-16: 87k hunt events and the event log's intents and overhead numbers since 2026-10-02, 13-27 s of the
    first visit's start on the hunt level): read at the run's start, before the recall in (HuntLoop.read_store)."""
    loot = kill_loot(con)
    value = {e["mob"]: v for e, v in loot if e.get("mob")}        # None (refused): no sample
    fights, seen = [], set()
    for (d,) in con.execute("SELECT data FROM job_events WHERE job='hunt' AND kind='fight' ORDER BY id"):
        e = json.loads(d)
        seen.add(e.get("serial"))
        fights.append({"name": e.get("name"), "fight_s": e.get("fight_s") if e.get("outcome") == "kill" else None,
                       "hits": e.get("hits_lost") or 0, "outcome": e.get("outcome"),
                       **(_loot_fields(value.get(e.get("serial"), (0, 0.0, 0.0))) if e.get("outcome") == "kill"
                          else {"gold": None})})
    return fights + fights_from_events(con, _hunt_windows(con), frozenset(seen), loot)


def load_prior(con, spot=None, fights=None) -> Model:
    """The model the crawl starts from: the store's fights (`fights`: prior_fights', read before; None: read now), and
    from the earlier crawl visits from `spot` their zone stats (rows from before the rename keep them as 0-based
    `levels`: level k is zone k + 1) and when each waypoint was last hunted (`hunted`). `con`: the store's sqlite
    connection."""
    if fights is None:
        fights = prior_fights(con)
    windows = _hunt_windows(con)
    zones, hunted = collections.defaultdict(dict), {}
    for _, _, row in windows:
        c = row.get("crawl") or {}
        # the same floor from a start within SPOT_SAME_R: live 20261015 the Mausoleum runs started at (5200, 737),
        # then (5207, 737), and the second crawl began from no zone history at all
        if spot is not None and c.get("spot") is not None and cheb(tuple(c["spot"]), tuple(spot)) > SPOT_SAME_R:
            continue
        bands = [(int(k), v) for k, v in (c.get("zones") or {}).items()] \
            + [(int(k) + 1, v) for k, v in (c.get("levels") or {}).items()]
        for z, v in bands:
            for f, x in v.items():
                zones[z][f] = zones[z].get(f, 0) + x
        for k, t in (c.get("hunted") or {}).items():
            tile = tuple(int(v) for v in k.split(","))
            hunted[tile] = max(t, hunted.get(tile, t))
    m = Model(fights, zones, hunted)
    if KILL_COST:
        m.death_avoid = death_avoid(con, spot)
    return m


# --------------------------------------------------------------------------- the crawl
def behind_boxes(floor: Floor, wps: list, boxes) -> list:
    """The waypoints `wps` reached from the way out only through a --crawl-avoid box (x0, y0, x1, y1): walking there is a
    visit to the box. Live 2026-12-24 13:36:06-37:29 (hunt-20261224-132939-b452) the patrol to (7170, 1914), reached only
    across Tidal Tomb 3's north-east room, fought in it (a pet at 33 %). None when the way out lies in a box (the
    Winterlands' station), or when that would leave no waypoint."""
    boxed = {t for t in floor.adj if any(b[0] <= t[0] <= b[2] and b[1] <= t[1] <= b[3] for b in boxes)}
    if not boxed or floor.exit in boxed:
        return []
    free = floor.bfs(floor.exit, blocked=boxed)
    behind = [w for w in wps if w not in free]
    return behind if len(behind) < len(wps) else []


class Crawl:
    """Patrol state for one runner. `hunt` is the HuntLoop (its args, mover, human,
    pick_target, attackers, leave_reason); the floor is built on the first `setup`."""

    def __init__(self, hunt, model: Model):
        self.h = hunt
        self.a = hunt.args
        self.model = model
        self.floor = None
        self.wps, self.cell_of, self.zone = [], {}, []    # waypoints, tile -> waypoint, waypoint -> zone
        self.boxes = []              # --crawl-avoid: (x0, y0, x1, y1) never patrolled into, nothing in them pulled
        self.box_tiles = frozenset()  # the floor tiles in them: no way round a shooter's shot (shot_tiles)
        self.shot_stops = []         # monotonic: patrol walks stopped in an awake shooter's shot (shot_tiles)
        self.shot_boxed_until = -1e9
        self.keep_in = []            # --crawl-box: (x0, y0, x1, y1) the crawl's bounds; a tile outside all is as boxed
        self.prefer = set()          # --crawl-prefer: the waypoints in those boxes, chosen before the rest (choose)
        self.closed = set()          # zones closed this run (--crawl-max-leaves survival leaves from them)
        self.leaves = collections.Counter()   # zone -> survival leaves from it this run
        self.bound = None            # reach: the most route steps from the way out a waypoint may be (None: any)
        self.seen = set()            # waypoints hunted this visit (summary: the row's `hunted`)
        self.nothing_t = None        # since when there has been nothing to patrol to (idle), else None
        self.rush = False            # hunting home with the pack full for gold (the hunt loop's home_rush): no seek, no
        #                              wait at a waypoint
        self.wp = None               # the waypoint index we are heading to / holding at
        self.arrived_t = None        # when we got to it
        self.leg_t = 0.0             # when we set out for it (targets met on the way count for it)
        self.glance_s = 0.0
        self.pets_held = None        # why the last patrol waited for the pets (HuntLoop.patrol_hold), logged once
        self.shot_held = None        # the awake shy kinds whose shot covers every way on (idle holds), logged once
        self.shot_wait = {}          # serial -> (first, last monotonic it held every way on, the run's kills then)
        self.stop_last = None        # (waypoint, why) of the last patrol walk's stop: refused again before a step, a hold
        self.seek_for = None         # serial of the monster in view the patrol is heading for (seek), else None
        self.seek_off = {}           # serial -> monotonic: not sought (seek) until then: its way ran into a shy one's sight
        self.ahead_at = None         # ((x, y), monotonic) of the last patrol stop before a kept one's sight (Team.shy_ahead)
        self.looked = None           # the waypoint a patrol leg saw from within SEEN_R and stopped short of (interrupt)
        self.seek_t = -1e9           # the patrol's last look for one (interrupt)
        self.visited = {}            # waypoint -> monotonic time of our last stay
        self.depleted = {}           # waypoint -> monotonic time it may be chosen again
        self.target_t = {}           # waypoint -> monotonic time a target was last in reach there
        self.kills_at = collections.Counter()
        self.crowd_t = {}            # waypoint -> monotonic time a player or pet was seen there
        self.danger = {}             # serial -> (tile, monotonic time, type, radius) of avoided creatures
        self.avoided = {}            # type -> why (logged once)
        self.hits_near = set()       # serials of the area hitters whose keep the patrol was in at its last look (hit_near)
        self.tick_t = None
        self.visit_zones = collections.defaultdict(lambda: {"s": 0.0, "hits": 0, "gold": 0, "kills": 0, "leaves": 0})
        self.counts = collections.Counter()
        self.stayed = {}            # serial -> monotonic of the last patrol kept by it after its pass-over (LEFT_STAY)
        self.order, self.tour_at = [], -1    # --crawl-loop: the tour (waypoint indices), our place in it
        self.goal = None            # (x, y) walked to ahead of the waypoints (to_goal: the hunt's corpse run)
        self.locked = 0             # the mover's locked_doors the floor is cut at (lock_doors)

    # ---- setup
    def setup(self, st):
        """Build the floor (map, else walk memory) from where we stand, the waypoints,
        their areas and zones; the map's floor built before the recall in (the hunt's `floor_ahead`, floor_ahead) when
        we stand on its start. Called inside, once per run."""
        if self.floor is not None:
            return
        m = self.h.mover
        facet = st["world"]["self"].get("map")
        tele = m.teleporter_tiles(facet)
        pos = self.h.pos(st)
        walk = m.walk_map(st)
        t0 = time.monotonic()
        ahead = getattr(self.h, "floor_ahead", None)
        if walk is not None and ahead is not None and (ahead["facet"], ahead["start"], ahead["exit"]) \
                == (facet or 0, tuple(pos[:3]), tuple(self.h.spot)) \
                and (ahead["tele"], ahead["one_way"]) == (tele, m.one_way(facet)):
            self.floor = ahead["floor"]
            log(f"crawl: the floor built before the recall in ({ahead['s']:.1f} s)")
        elif walk is not None:
            self.floor = floor_from_map(walk, pos[:3], self.h.spot, tele, m.one_way(facet))
        else:
            self.floor = floor_from_memory(m.mem_for(facet), self.h.spot, self.h.spot, tele)
        import escape
        for door in (escape.dungeon_at(pos, facet) or {}).get("locked_doors") or ():
            leaves = frozenset(tuple(t) for t in door["leaves"])
            if not leaves <= m.locked_walls:             # the scenario's known cells (user 2026-12-18: "It's still
                m.locked_doors.append((tuple(door["at"]), leaves))   # trying to go into the locked room")
                m.locked_walls |= leaves
        self.locked = len(m.locked_doors)
        if m.locked_walls & self.floor.adj.keys():       # an earlier run's or the scenario's locked doors
            self.floor = cut_floor(self.floor, m.locked_walls)
            log(f"crawl: the floor walled off at the locked door(s) "
                f"{', '.join(str(t) for t, _ in m.locked_doors)} ({len(self.floor)} tiles left)")
        if self.h.spot not in self.floor.dist_exit or len(self.floor) < 2:
            raise ValueError(f"no floor around the exit spot {self.h.spot} ({len(self.floor)} tiles)")
        self.boxes = [tuple(b) for b in (self.a.crawl_avoid or [])]
        self.keep_in = [tuple(b) for b in (getattr(self.a, "crawl_box", None) or [])]
        self.wps = [w for w in waypoints(self.floor, self.a.pull_range, tele) if not self.boxed(w)]
        keep_out = {t for t in self.floor.adj if self.boxed(t)}
        if keep_out:
            m.danger_tiles |= keep_out                    # routes keep out where they can (Mover.danger_cost)
            log(f"crawl: keeping out of {len(self.boxes)} box(es)"
                + (f" and outside {len(self.keep_in)} crawl box(es)" if self.keep_in else "")
                + f", {len(keep_out)} floor tiles")
        self.box_tiles = frozenset(t for t in keep_out if any(b[0] <= t[0] <= b[2] and b[1] <= t[1] <= b[3]
                                                              for b in self.boxes))
        if behind := behind_boxes(self.floor, self.wps, self.boxes):
            self.wps = [w for w in self.wps if w not in behind]
            log(f"crawl: {len(behind)} waypoint(s) reached only through a kept-out box dropped: {behind}")
        self.cell_of = cells(self.floor, self.wps)
        self.zone = [self.floor.dist_exit[w] // ZONE_BAND + 1 for w in self.wps]
        prefer = [tuple(b) for b in (getattr(self.a, "crawl_prefer", None) or [])]
        self.prefer = {i for i, w in enumerate(self.wps)
                       if any(b[0] <= w[0] <= b[2] and b[1] <= w[1] <= b[3] for b in prefer)}
        if prefer:
            log(f"crawl: {len(self.prefer)} waypoint(s) in the preferred box(es) {prefer} come first "
                f"(resting {PREFER_REST_S:.0f} s once depleted)")
        log(f"crawl: dungeon level {FLOOR} floor: {len(self.floor)} tiles "
            f"({'map' if walk is not None else 'walk memory'}, {time.monotonic() - t0:.1f} s), "
            f"{len(self.wps)} waypoints, zones 1-{max(self.zone)}, every one open ({ZONE_BAND} route steps each; "
            f"farthest {max(self.floor.dist_exit.values())} steps from the exit)")
        if self.a.crawl_loop:
            self.order = tour(self.floor, self.wps)
            log(f"crawl: looping the floor: {len(self.order)} waypoints, from {self.wps[self.order[0]]}")
        gates = [tuple(g) for g in self.a.leave_gate or []]
        on = [g for g in gates if self.floor.nearest(g) is not None]
        off = [g for g in gates if g not in on]
        if on and off and not self.a.leave_via:
            raise ValueError(f"the leave gates {on} are on this floor and {off} not: give --leave-gate moongates of one "
                             f"level, or --leave-via for the others")
        ups, beyond = [], 0
        if off:            # a gate a level off: its way starts on a --leave-via tile and goes on beyond it
            ups = [(v, t) for v in (tuple(v[:2]) for v in self.a.leave_via or [])
                   if (t := self.floor.nearest(v)) is not None]
            steps = getattr(self.h, "off_level_steps", None)
            if steps is not None and ups:
                beyond = min((n for g in off if (n := steps(st, g)) is not None), default=0)
        starts = [(self.floor.nearest(g), 0) for g in on] + [(t, beyond) for _, t in ups] or [(self.floor.exit, 0)]
        self.dist_out = {}
        for out, extra in starts:                 # several: the route steps to the nearest
            plain = self.floor.bfs(out)
            free = self.floor.bfs(out, blocked=keep_out) if keep_out else plain    # round the boxes, as the routes go
            for t, n in plain.items():
                n = free.get(t, n) + extra        # a tile reached only through a box: its plain steps
                if n < self.dist_out.get(t, n + 1):
                    self.dist_out[t] = n
        if gates:
            where = f"{', '.join(str(g) for g in off)} off this floor" if on else "off this floor"
            how = (f"steps to the --leave-via teleporter{'s' if len(ups) > 1 else ''} at "
                   f"{', '.join(str(v) for v, _ in ups)}" + (f", +{beyond} beyond" if beyond else "")) if ups \
                else "steps to the exit"
            log(f"crawl: the way out is the moongate{'s' if len(gates) > 1 else ''} at "
                f"{', '.join(str(g) for g in gates)}" + (f" ({where}: {how})" if off else ""))
        self.recent_kills(st)
        self.seed_hunted()

    def lock_doors(self):
        """A dungeon door that still denied the step after opening it (Mover._wall_door: locked_doors) is a wall for
        the rest of the run, as a player learns a locked cell once: its leaves and every floor tile reached only through
        them leave the floor, the waypoints there are dropped, the areas and zones rebuilt (live 2026-12-18 21:06-21:29
        Time Dungeon 1: the patrol tried the cell door (7338, 1166) to the waypoint (7338, 1164) every 10 min)."""
        m = self.h.mover
        if len(m.locked_doors) <= self.locked:
            return
        new, self.locked = m.locked_doors[self.locked:], len(m.locked_doors)
        walls = set().union(*(leaves for _, leaves in new))
        self.floor = cut_floor(self.floor, walls)
        keep = [i for i, w in enumerate(self.wps) if w in self.floor.dist_exit]
        gone = [w for i, w in enumerate(self.wps) if w not in self.floor.dist_exit]
        log(f"crawl: the door{'s' if len(new) > 1 else ''} at {', '.join(str(t) for t, _ in new)} "
            f"{'are' if len(new) > 1 else 'is'} locked: {len(gone)} waypoint(s) behind "
            f"{'them' if len(new) > 1 else 'it'} dropped{f' ({gone})' if gone else ''}, "
            f"{len(self.floor)} floor tiles left")
        if not gone:
            return
        at = {o: n for n, o in enumerate(keep)}
        self.wps = [self.wps[i] for i in keep]
        for d in (self.visited, self.depleted, self.target_t, self.crowd_t):
            moved = {at[i]: v for i, v in d.items() if i in at}
            d.clear()
            d.update(moved)
        self.kills_at = collections.Counter({at[i]: v for i, v in self.kills_at.items() if i in at})
        self.seen = {at[i] for i in self.seen if i in at}
        self.prefer = {at[i] for i in self.prefer if i in at}
        if self.order:
            here = self.order[self.tour_at] if 0 <= self.tour_at < len(self.order) else None
            self.order = [at[i] for i in self.order if i in at]
            self.tour_at = self.order.index(at[here]) if here in at else -1
        self.wp = at.get(self.wp)
        if self.wp is None:
            self.arrived_t = None
        self.looked = at.get(self.looked)
        self.stop_last = None
        self.cell_of = cells(self.floor, self.wps)
        self.zone = [self.floor.dist_exit[w] // ZONE_BAND + 1 for w in self.wps]
        self.dist_out = {t: n for t, n in self.dist_out.items() if t in self.floor.adj}

    def seed_hunted(self):
        """The waypoints' last visits of earlier runs (the model's `hunted`, time.time) as ours (`visited`,
        time.monotonic): choose's "hunted longest ago" begins where the last run left off."""
        now_w, now_m = time.time(), time.monotonic()
        at = {w: i for i, w in enumerate(self.wps)}
        for tile, t in self.model.hunted.items():
            if (i := at.get(tile)) is not None:
                self.visited[i] = now_m - (now_w - t)

    def boxed(self, t) -> bool:
        """`t` (x, y) lies in a --crawl-avoid box, or outside every --crawl-box when there are any."""
        def inside(boxes):
            return any(b[0] <= t[0] <= b[2] and b[1] <= t[1] <= b[3] for b in boxes)
        return inside(self.boxes) or bool(self.keep_in) and not inside(self.keep_in)

    def recent_kills(self, st):
        """Areas where the store has kills from the last RESPAWN_S rest the rest of it (the user 2026-10-15:
        "still just wandering around zone 1 where we know mobs we just killed take a while to respawn": each
        run began with every area fresh)."""
        mem = getattr(self.h, "memory", None)
        if mem is None or not hasattr(mem, "job_events"):
            return
        now_t, now_m = time.time(), time.monotonic()
        facet = (st["world"].get("self") or {}).get("map")
        n = 0
        for e in mem.job_events("hunt", since=now_t - RESPAWN_S, kinds=("kill",)):
            if e.get("x") is None or (e.get("facet") or 0) != (facet or 0):
                continue
            t = self.floor.nearest((e["x"], e["y"]))
            i = self.cell_of.get(t) if t is not None else None
            if i is None:
                continue
            until = now_m + RESPAWN_S - (now_t - e["t"])
            if until > self.depleted.get(i, 0):
                self.depleted[i] = until
                n += 1
        if n:
            log(f"crawl: {n} area(s) cleared in the last {RESPAWN_S / 60:.0f} min (the store's kills) rest first")

    def zone_at(self, pos):
        """The zone of the area we stand in; off the floor (the arrival tile is a
        teleporter, so not a floor tile) the nearest floor tile's."""
        t = self.floor.nearest(pos) if self.floor is not None else None
        i = self.cell_of.get(t)
        return self.zone[i] if i is not None else None

    def route_steps(self, pos) -> int | None:
        """Route steps from `pos` to the way out: --leave-gate's moongate (the nearest of several), else the exit spot."""
        if self.floor is None:
            return None
        t = self.floor.nearest(pos)
        return self.dist_out.get(t) if t is not None else None

    # ---- reach
    def homeward(self, start) -> int | None:
        """Our route steps to the way out from the floor tile `start` when they exceed `bound` (the hunt heads back
        toward it: choose, seek), else None."""
        n = self.dist_out.get(start) if self.bound is not None and start is not None else None
        return n if n is not None and n > self.bound else None

    def in_reach(self, i, home: int | None) -> bool:
        """Waypoint `i` may be patrolled to: within `bound` of the way out; heading back (`home`: homeward's steps),
        nearer the way out than we stand."""
        n = self.dist_out.get(self.wps[i])
        if home is not None:
            return n is not None and n < home
        return self.bound is None or n is None or n <= self.bound

    # ---- per state read
    def account(self, st, lost: int):
        """Time and hits lost go to the zone we stand in; creatures in view update the
        danger zones, the crowd marks and the areas' last target time."""
        if self.floor is None:
            return
        now = time.monotonic()
        pos = self.h.pos(st)
        k = self.zone_at(pos)
        if k is not None:
            dt = now - self.tick_t if self.tick_t is not None else 0.0
            if 0 < dt < 30:
                self.model.add_zone(k, s=dt)
                self.visit_zones[k]["s"] += dt
            if lost:
                self.model.add_zone(k, hits=lost)
                self.visit_zones[k]["hits"] += lost
        self.tick_t = now
        self.observe(st, pos, now)
        self.glimpse(st, pos)

    def in_sight(self, st, i) -> bool:
        """Waypoint `i` in our line of sight (aggro.View's los.Sight, its surface z); False without the pets' view."""
        team = getattr(self.h, "team", None)
        if team is None:
            return False
        v = team.view(st)
        if v.sight is None:
            return False
        w = self.wps[i]
        return v.sight.can_see(v.pos, (w[0], w[1], v.z_at(w)))

    def in_view(self, st) -> bool:
        """A monster in view that could come at us (LOOK_ON keeps the stand at a looked-at waypoint for it): one in our
        line of sight within SEEK_R (not a --never-aggro kind), or one awake within SEEK_R; not one the fight passed
        over (HuntLoop.skip: out of our sight from its approach, pinned, another player's)."""
        v, mono = self.h.team.view(st), time.monotonic()
        skip = getattr(self.h, "skip", {})
        return any(skip.get(m["serial"], 0) <= mono and (
            (m["war"] and cheb(m["pos"], v.pos) <= SEEK_R) or (not m["never"] and v.we_see(m, v.pos, SEEK_R)))
            for m in v.mobs)

    def glimpse(self, st, pos):
        """Every waypoint in our sight within SEEN_R counts as visited now (choose: its staleness starts over): a monster
        there would be in view (seek, pick_target), so the patrol needn't come back to walk to the end of a hallway it
        has looked down (user 2026-10-24: "patrolling to the ends of hallways when we've already killed the monsters
        there"). Before, only a waypoint stood on was."""
        now = time.monotonic()
        for i, w in enumerate(self.wps):
            if cheb(pos, w) <= SEEN_R and self.in_sight(st, i):
                self.visited[i] = now
                self.seen.add(i)

    def observe(self, st, pos, now):
        world = st["world"]
        labels = world.get("labels") or {}
        me = st["movement"]["self_serial"]
        hits_max = world["self"].get("hits_max")
        danger_zones, awake = {}, set()
        never = set(getattr(self.a, "never_aggro", None) or aggro.NEVER_AGGRO)
        for key, mob in world["mobiles"].items():
            s = int(key, 16) if isinstance(key, str) else key
            if s == me or mob.get("x") is None or s in self.h.dead:
                continue
            tile = (mob["x"], mob["y"])
            kind, player, _ = threats.identify(mob, labels.get(key))
            i = self.cell_of.get(self.floor.nearest(tile) or tile)
            if player or mob.get("pet"):
                team = getattr(self.h, "team", None)     # our own pets aren't a crowd (--pets)
                if i is not None and not (team is not None and s in team.roster):
                    self.crowd_t[i] = now
                continue
            if kind != "monster" or not self.h.wanted(world, key, mob):
                continue
            name = labels.get(key) or mob.get("name")
            if type_key(name) in never:
                # --never-aggro (aggro.py): its sight is no-go for the patrol and the routes
                if type_key(name) not in self.avoided:
                    self.avoided[type_key(name)] = "never aggro it alone (user 2026-10-13)"
                    log(f"crawl: keeping out of sight of the {type_key(name)} at {tile}")
                # a flee type (the spectral pontiff): out to its reach (aggro.FLEE_R), not only its waking range
                r = aggro.FLEE_R if type_key(name) in aggro.FLEE else aggro.AGGRO_MAX + aggro.NEVER_MARGIN
                self.danger[s] = (tile, now, type_key(name), r)
                continue
            war = (mob.get("flags") or 0) & aggro.WAR
            kept = (getattr(getattr(self.h, "team", None), "kept_off", None) or {}).get(s, 0)
            if kept > now and war:
                self.h.team.kept_off.pop(s, None)         # awake now: the fight's rules (reposition out of its sight)
            elif kept > now:
                # an idle corpse purger backed off from (tamer.Team.back_off): its sight is no-go for the patrol and
                # the routes until then (live 2026-10-18 12:05:09-25: the patrol walked back into it four times)
                if self.danger.get(s, (None, 0, None))[2] != "kept":
                    log(f"crawl: keeping out of sight of the {type_key(name)} at {tile} for {kept - now:.0f} s")
                self.danger[s] = (tile, now, "kept", aggro.aggro_range(type_key(name)) + 1)
                continue
            if war and aggro.shy(type_key(name)):
                # an awake purger or blightmare shoots from where it stands, it doesn't come on: its reach is no-go for
                # the patrol and the routes while it is awake (live 2026-10-21 18:21:09: after the loot the patrol went
                # on toward a blightmare that had cast at Logan from 12 two seconds before, 12 -> 10 tiles; dead)
                awake.add(s)
                if self.danger.get(s, (None, 0, None))[2] != "awake":
                    log(f"crawl: keeping out of the reach of the awake {type_key(name)} at {tile}")
                reach = aggro.shot_reach(type_key(name), tamer.CASTER_R if aggro.caster(type_key(name))
                                         else tamer.RANGED_R)
                self.danger[s] = (tile, now, "awake", reach)
                continue
            area = (self.h.team.area_r if self.h.team is not None else tamer.AREA_R).get(type_key(name))
            if PASSED_KEEP and not area:
                area = PASSED_KEEP_R
            if war and area and getattr(self.h, "skip", {}).get(s, 0) > now:
                # an awake area hitter the fight passed over (pinned, or out of our sight on another player): its hit's
                # reach is no-go for the patrol and the routes while it is skipped (live 2026-10-23 23:29:34-23:30:19,
                # hunt-20261023-220741-f118: the patrol went on to (5243, 698), 3 tiles from a dropped reanimated daemon,
                # its bone burst came (-34, -41) and the stand-off took Logan back out: six rounds between the two);
                # since 2026-12-19 any awake one passed over, PASSED_KEEP_R round one with no area hit
                awake.add(s)
                if self.danger.get(s, (None, 0, None))[2] != "area":
                    log(f"crawl: keeping out of the reach of the passed-over {type_key(name)} at {tile}")
                self.danger[s] = (tile, now, "area", area)
                continue
            hit_r = self.h.team.area_r.get(type_key(name)) if HIT_KEEP and self.h.team is not None else None
            if hit_r and self.h.team.still_hits(s, mob, type_key(name)) and self.h.left_alone(st, s, mob):
                awake.add(s)
                if self.danger.get(s, (None, 0, None))[2] != "hits":
                    log(f"crawl: keeping {hit_r} off the awake {type_key(name)} at {tile}, another player's fight")
                self.danger[s] = (tile, now, "hits", hit_r)
            why = self.type_avoided(name, hits_max)
            if why:
                if type_key(name) not in self.avoided:
                    self.avoided[type_key(name)] = why
                    log(f"crawl: avoiding {type_key(name)}: {why}")
                self.danger[s] = (tile, now, type_key(name), AVOID_R)
            elif i is not None and cheb(pos, tile) <= self.a.pull_range and not self.boxed(tile) \
                    and getattr(self.h, "skip", {}).get(s, 0) <= now \
                    and (not hasattr(self.h, "on_our_floor") or self.h.on_our_floor(st, s, mob)):
                # one the runner passed over (HuntLoop.skip: it can't see us, or pinned), or one on another floor
                # (HuntLoop.on_our_floor), isn't a target in reach: live 2026-10-17 21:10:42-21:11:38 a vampire at z 45
                # over Logan at z 25 kept (5198, 642) "productive", and he stood there until its 60 s skip ran out
                self.target_t[i] = now
        for s, (tile, t, name, r) in list(self.danger.items()):
            if now - t > DANGER_S or (name == "kept" and (getattr(self.h.team, "kept_off", None) or {}).get(s, 0) <= now) \
                    or (name in ("awake", "area", "hits") and s not in awake):
                del self.danger[s]
                continue
            danger_zones[f"crawl:{s:08X}"] = (tile, r)
        mv = self.h.mover
        stale = [k for k in mv.danger if k.startswith("crawl:") and k not in danger_zones]
        new = [k for k, z in danger_zones.items() if mv.danger.get(k) is None or cheb(mv.danger[k][0], z[0]) >= 3]
        for k in stale:
            del mv.danger[k]
        mv.danger.update(danger_zones)
        if new and self.h.patrolling:
            mv.replan_requested = True

    def avoid(self, st, key, mob) -> bool:
        """Don't pull this one: it stands in a --crawl-avoid box or outside the --crawl-boxes (fought only once it
        attacks: simulator 2026-12-14, Ossuary level 3 seed 2014, a cryptwing pulled from the walkway took the fight
        down into the two-layer room and Logan died there), or its type is too strong or too slow for us (type_avoided)."""
        if mob.get("x") is not None and self.boxed((mob["x"], mob["y"])):
            return True
        name = (st["world"].get("labels") or {}).get(key) or mob.get("name")
        hits_max = st["world"]["self"].get("hits_max")
        if not AVOID_TYPES_FLAG:
            return self.model.avoid(name, hits_max, self.a.crawl_max_hits, self.a.crawl_max_fight_s) is not None
        return self.type_avoided(name, hits_max) is not None

    def type_avoided(self, name, hits_max) -> str | None:
        """Why the type is neither pulled (avoid) nor walked up to (observe's danger zone), or None: the store's fights with
        it (Model.avoid at --crawl-max-hits, --crawl-max-fight-s); with --no-crawl-avoid-types (--pets' default) only one
        that costs more than all our hits a fight."""
        if getattr(self.a, "crawl_avoid_types", True) is not False:
            return self.model.avoid(name, hits_max, self.a.crawl_max_hits, self.a.crawl_max_fight_s)
        e = self.model.estimate(name)
        if AVOID_TYPES_FLAG and e["n"] and hits_max and e["hits"] > hits_max:
            return f"{e['hits']:.0f} hits lost per fight (est.) > our {hits_max}"
        return None

    # ---- outcomes
    def on_kill(self, pos):
        k, i = self.zone_at(pos), self.cell_of.get(tuple(pos[:2]))
        if k is not None:
            self.model.add_zone(k, kills=1)
            self.visit_zones[k]["kills"] += 1
        if i is not None:
            self.kills_at[i] += 1
            self.target_t[i] = time.monotonic()

    def on_gold(self, pos, gold):
        k = self.zone_at(pos)
        if k is not None and gold:
            self.model.add_zone(k, gold=gold)
            self.visit_zones[k]["gold"] += gold

    def on_leave(self, pos, survival: bool):
        """A leave from `pos`. A survival leave counts for its zone: --crawl-max-leaves of them in a run close it
        (not the arrival's) until the run ends."""
        k = self.zone_at(pos) if pos is not None else None
        if survival and k is not None:
            self.leaves[k] += 1
            self.visit_zones[k]["leaves"] += 1
            if k > 1 and k not in self.closed and self.leaves[k] >= self.a.crawl_max_leaves:
                self.closed.add(k)
                why = f"{self.leaves[k]} survival leave(s)"
                log(f"crawl: zone {k} closed for this run: {why}")
                self.h.memory.job_event("hunt", "crawl_zone", {"zone": k, "floor": FLOOR, "open": False, "why": why})
        self.wp, self.arrived_t = None, None

    # ---- patrol
    def interrupt(self, st) -> str | None:
        """Why the patrol walk should stop now (the hunt loop takes over), or None."""
        h = self.h
        if h.attackers(st):
            return "under attack"
        if h.leave_reason(st):
            return "a leave rule"
        if h.pick_target(st) is not None:
            return "a target in reach"
        if HIT_KEEP and (why := self.hit_near(st)) is not None:
            return why
        now = time.monotonic()
        if self.goal is not None:
            return None                  # on the way to the goal (to_goal): no seeking, no waypoint looked at
        if self.seek_for is None and not self.rush and now - self.seek_t >= SEEK_EVERY_S:
            self.seek_t = now
            if (found := self.seek(st, h.pos(st))) is not None and found[0] != self.wp:
                return f"{found[1]} in view at {found[2]} tiles"
        if self.wp is not None and (self.seek_for is None or cheb(h.pos(st), self.wps[self.wp]) <= 1):
            # the waypoint in sight from SEEN_R: arrived (idle), not on to its tile (the end of a hallway); on to the
            # next one without a stop when the stay there would end at once (chain)
            pos = h.pos(st)
            d = cheb(pos, self.wps[self.wp])
            if d <= 1 or (d <= SEEN_R and self.seek_for is None and self.in_sight(st, self.wp)):
                if d > 1:
                    self.looked = self.wp
                if self.chain(st, pos, now):
                    return None
                return f"looked at it from {d} tiles" if d > 1 else None
        return None

    def hit_near(self, st) -> str | None:
        """An awake area hitter that isn't our target came within its keep of us on the patrol (HIT_KEEP): the walk stops
        and the tick's stand-off takes us off it. Once a coming: standing in its keep already, the walk out goes on. Not one
        the fight passed over (HuntLoop.skip): its zone shapes the routes (observe), and where the only way on leads by
        it we walk past (user 2026-10-24: "We can just walk past when one is fighting someone else"; a stop there and the
        stand-off took turns for good, test_sim test_walk_past_purger_on_another)."""
        team, near = getattr(self.h, "team", None), set()
        if team is None:
            return None
        pos, labels, why = self.h.pos(st), st["world"].get("labels") or {}, None
        for s in team.zone_hitters(st):
            key = f"0x{s:08X}"
            mob = st["world"]["mobiles"].get(key) or {}
            kind = type_key(labels.get(key) or mob.get("name"))
            r = team.area_r.get(kind)
            if r is None or mob.get("x") is None or s == self.h.engaged or cheb(pos, (mob["x"], mob["y"])) >= r \
                    or getattr(self.h, "skip", {}).get(s, 0) > time.monotonic():
                continue
            near.add(s)
            if s not in self.hits_near and why is None:
                why = f"an awake {kind} {cheb(pos, (mob['x'], mob['y']))} off, its hit on everyone near it"
        self.hits_near = near
        return why

    def seek(self, st, pos):
        """A monster in view worth patrolling toward rather than away from (user 2026-10-17: "We're constantly
        'patrolling' away or 'hunting for monsters' when there are high value mobs on screen we could go fight";
        live 22:08-22:40, 102 of 159 patrol starts had one within 18 tiles, 68 of them walked away from all):
        a monster we'd fight (wanted, attackable, not --never-aggro, not a type we avoid, on our floor) within
        SEEK_R, beyond --pull-range and not passed over (HuntLoop.skip; pick_target has the rest), whose area is in an
        open zone, in reach of the way out (in_reach), not near an avoided creature, and not where we stand. The best
        by its value a kill (the store's estimate: gold and items, Model.estimate) over the time it costs: the fight,
        SEEK_KILL_S, the walk by route.
        -> (waypoint index, kind, tiles, serial) or None. The patrol to that
        waypoint stops on the usual rules (a target in reach, the hold when it sees us, the pull budget)."""
        h, world = self.h, st["world"]
        labels = world.get("labels") or {}
        me = st["movement"]["self_serial"]
        never = set(getattr(self.a, "never_aggro", None) or aggro.NEVER_AGGRO)
        roster = set(getattr(getattr(h, "team", None), "roster", {}) or {})
        mono = time.monotonic()
        start = self.floor.nearest(pos)
        if start is None:
            return None
        here = self.cell_of.get(start)
        home = self.homeward(start)
        found = []           # (waypoint index, name, serial, tiles): the route steps only to these (bfs goals)
        skip = getattr(h, "skip", {})
        passed = [(m["x"], m["y"]) for k, m in world["mobiles"].items()
                  if PASSED_KEEP and m.get("x") is not None and (m.get("flags") or 0) & aggro.WAR
                  and skip.get(int(k, 16) if isinstance(k, str) else k, 0) > mono]
        for key, mob in world["mobiles"].items():
            s = int(key, 16) if isinstance(key, str) else key
            if s == me or s in roster or s in h.dead or mob.get("x") is None or mob.get("pet"):
                continue
            tile = (mob["x"], mob["y"])
            if any(cheb(tile, p) <= PASSED_NEAR_R for p in passed):
                continue                  # beside an awake one passed over (another player's fight): theirs, and the
                # walk to it passes that fight (live 2026-12-18 22:55: the room behind an apostate captain they fought)
            d = cheb(pos, tile)
            if d > SEEK_R or d <= self.a.pull_range or getattr(h, "skip", {}).get(s, 0) > mono \
                    or self.seek_off.get(s, 0) > mono or s in getattr(h, "theirs", ()):
                # one passed over (out of our sight from its approach, pinned, another player's) isn't sought: until
                # 2026-10-24 it was, and the patrol went back to the souls in their cells over and over (simulator:
                # gold an hour +1.5 %, kills +1.4 % without). Nor one left to an ally or a hands-off player
                # (HuntLoop.theirs): live 2026-12-21 16:07:20 the patrol turned straight back toward the tidal sea serpent
                # it had just left to Lord Semtele, and after the call-off walked to it and off it again for 38 s
                continue
            name = labels.get(key) or mob.get("name")
            if type_key(name) in never or not h.wanted(world, key, mob) or not combat.attackable(world, key)[0] \
                    or self.avoid(st, key, mob) or aggro.shy(type_key(name)) \
                    or (hasattr(h, "wl_leftover") and h.wl_leftover(s, mob)):
                # a corpse purger or blightmare (aggro.shy) isn't sought: it shoots from where it stands, so walking
                # up to it puts us in its shot before the pets (user 2026-10-21: "stay out of their aggro range and
                # patrol the pets into them"; simulator 2026-10-21: 5 of 15 blightmare deaths in one batch came within
                # 2 minutes of a seek toward one)
                continue
            i = self.cell_of.get(self.floor.nearest(tile) or tile)
            if i is None or i == here or self.zone[i] in self.closed or not self.in_reach(i, home) \
                    or self.dangerous(i):
                continue
            if hasattr(h, "on_our_floor") and not h.on_our_floor(st, s, mob):
                continue
            found.append((i, name, s, d))
        if not found:
            return None
        dist = self.floor.bfs(start, goals={self.wps[i] for i, _, _, _ in found})
        best, best_s = None, 0.0
        for i, name, s, d in found:
            if self.wps[i] not in dist:
                continue
            # gold per kill over the time the kill costs (SEEK_KILL_S, the walk): gold per fighting minute alone put a
            # tormented soul (857 gp in 13 s) 21 steps off ahead of a reanimated daemon (1,491 gp in 35 s) 15 off, and the
            # patrol walked away from the daemon to the soul and on (live 2026-10-25 22:02:08; user: "walked away from a
            # freshly spawned reanimated demon to patrol elsewhere which makes no sense")
            # (items too with VALUE_ITEMS: Model.add_value)
            e = self.model.estimate(name)
            score = max(e["value"] - (e["cost"] if KILL_COST else 0.0), 1.0) \
                / (e["fight_s"] + SEEK_KILL_S + SEEK_STEP_S * dist[self.wps[i]])
            if score > best_s:
                best, best_s = (i, type_key(name), d, s), score
        return best

    def dangerous(self, i) -> bool:
        w = self.wps[i]
        return any(cheb(w, tile) <= r + 2 or self.cell_of.get(tile) == i
                   for tile, _, _, r in self.danger.values()) or self.closed_wp(w)

    def closed_wp(self, w) -> bool:
        """A waypoint the closed area takes (aggro.STEALTH_CLOSED_R): within it plus 1 (the patrol stops a tile off its
        waypoint, the pets behind) of a live vampiric consort's spawn spot (tamer.Team.spot_live). A patrol walk's route
        bends round it as the Mover's danger zone (Team.around_stealth)."""
        team = getattr(self.h, "team", None)
        live = getattr(team, "spot_live", None) if CLOSED_WP else None
        return live is not None and any(k in aggro.STEALTH_CLOSED and cheb(w, s) <= aggro.STEALTH_CLOSED_R + 1
                                        and live(s) for s, k in getattr(team, "backspawn", {}).items())

    def choose(self, pos, blocked=frozenset(), near=()):
        """The next waypoint index (or None): not in a closed zone, not near an avoided creature, reachable (without
        stepping on a `blocked` tile: shot_tiles), in reach of the way out (in_reach), not depleted; with `near`
        (tiles), only one within LEFT_FAR of one of them. Of those the one hunted longest ago, the store's visits of
        earlier runs included (user 2026-12-14: each run began on the arrival's rooms again), in steps of STALE_STEP_S,
        never hunted first; among equals staleness / (1 + route steps / D0), a little noise; one where players or
        pets were seen within CROWD_S only when no other is left; one in a --crawl-prefer box before all of these, crowd
        or not (prefer: the camp; Winterlands' other players' monsters are ours too). Heading back (homeward: we stand
        beyond `bound`):
        of those nearer the way out, depleted or not, the one within HOME_STRIDE route steps that brings us nearest
        it, else the nearest by route. --crawl-loop: the next waypoint of the tour after the last one set out for."""
        if self.a.crawl_loop:
            return self.next_in_tour(pos, blocked)
        now = time.monotonic()
        start = self.floor.nearest(pos)
        dist = self.floor.bfs(start, blocked=blocked) if start is not None else {}
        here = self.cell_of.get(start)
        home = self.homeward(start)
        best, best_key = None, None
        for i, w in enumerate(self.wps):
            if self.zone[i] in self.closed or i == here or w not in dist or not self.in_reach(i, home):
                continue
            if self.dangerous(i) or (near and all(cheb(w, t) >= LEFT_FAR for t in near)):
                continue
            if home is None and self.depleted.get(i, 0) > now:
                continue
            noise = self.h.human.rng.uniform(0.85, 1.15)
            if home is not None:
                far = dist[w] > HOME_STRIDE
                key = (far, 0 if far else self.dist_out[w], dist[w] * noise)
            else:
                stale = min(now - self.visited[i], STALE_MAX_S) if i in self.visited else STALE_MAX_S
                key = (i not in self.prefer, now - self.crowd_t.get(i, -1e9) < CROWD_S, -int(stale // STALE_STEP_S),
                       -max(stale, 1.0) / (1.0 + dist[w] / D0) * noise)
            if best_key is None or key < best_key:
                best, best_key = i, key
        return best

    def next_in_tour(self, pos, blocked=frozenset()):
        """--crawl-loop: on round the tour from our place in it, past areas cleared within
        RESPAWN_S, near an avoided creature, unreachable, or where we stand (a human clearing
        one pack after another, roughly in a loop: user 2026-10-13)."""
        now = time.monotonic()
        start = self.floor.nearest(pos)
        dist = self.floor.bfs(start, blocked=blocked) if start is not None else {}
        n = len(self.order)
        for k in range(1, n + 1):
            j = (self.tour_at + k) % n
            i = self.order[j]
            w = self.wps[i]
            if w not in dist or cheb(pos, w) <= 1 or self.depleted.get(i, 0) > now or self.dangerous(i):
                continue
            self.tour_at = j
            return i
        return None

    def shot_tiles(self, st) -> tuple[frozenset, list, list]:
        """(the floor tiles an awake corpse purger or blightmare in view shoots, tamer.Team.shot_at, their kinds, their
        serials): not one fighting someone else (Team.shy_threats; user 2026-10-24: "We can just walk past when one is
        fighting someone else"). The patrol chooses only waypoints it reaches without stepping on one (user 2026-10-21:
        "stay out of their aggro range"). After SHOT_BOX_N stops in a shot within SHOT_BOX_S the --crawl-avoid boxes' tiles
        too (we outside them): no way round through a kept-out room. Live 2026-12-24 20:30:54-20:31:22
        (hunt-20261224-202436-f8d4, Tidal Tomb 3): the way round a giant combustive zoa led through the north-east room,
        the waypoints beyond counted as reached clear of its shot, and the walk, the room's tiles dear, crossed one tile
        of the shot: stopped on it ten times in 28 s."""
        team = getattr(self.h, "team", None)
        if team is None:
            return frozenset(), [], []
        v = team.view(st)
        shy = team.shy_threats(st, v)
        out = set()
        for m in shy:
            r = tamer.shot_r(m)
            cx, cy = m["pos"][:2]
            out.update(t for t in ((x, y) for x in range(cx - r, cx + r + 1) for y in range(cy - r, cy + r + 1))
                       if t in self.floor.adj and team.shot_at(v, [m], t))
        now = time.monotonic()
        if SHOT_BOX_N and self.shot_boxed_until <= now:
            self.shot_stops = [t for t in self.shot_stops if now - t <= SHOT_BOX_S]
            if len(self.shot_stops) >= SHOT_BOX_N:
                self.shot_boxed_until = now + SHOT_WAIT_S + SHOT_BOX_S      # past the wait out of its shot (shot_wait_over)
        if out and self.shot_boxed_until > now and v.pos[:2] not in self.box_tiles:
            out |= self.box_tiles
        return frozenset(out), sorted({m["kind"] for m in shy}), [m["serial"] for m in shy]

    def round_shot(self, tiles):
        """The Mover's routes keep out of `tiles` (shot_tiles) where they can, till the next call; none: no more. choose
        takes a waypoint with a way clear of an awake shooter's shot, but the walk took the shortest, through it. Live
        2026-12-24 19:35:38-55 (hunt-20261224-192936-0025, Tidal Tomb 3), another player's giant astral zoa awake 14 off:
        nine waypoints in 13 s, each walk 3-4 steps into its sight, stopped, the cover back out; its spells begun in
        those moments landed after, -43 -43 -48, dead."""
        mv = getattr(self.h, "mover", None)
        if mv is None or not hasattr(mv, "avoid"):
            return
        if tiles and PATROL_ROUND_SHOT:
            mv.avoid["shot"] = tiles
        else:
            mv.avoid.pop("shot", None)

    def kept_tiles(self, st) -> tuple[frozenset, list]:
        """The floor tiles where an idle monster we keep off (tamer.Team.kept_off: back_off stepped out of its sight, or
        a walk stopped a step before it, Team.shy_ahead) would see us, out to its range + 1 (first_on_us's margin): the
        patrol chooses only waypoints it reaches without stepping on one while any is left (live 2026-12-16
        17:38:24-28, hunt-20261216-173348-4685: after "keeping out of sight of the hierarch for 60 s" the next patrol's
        route ran into its sight again, three times, until it woke on Logan; dead). The Mover's routes keep out of them
        where they can (`avoid["kept"]`). -> (the tiles, [(serial, kind)] of the monsters)."""
        team = getattr(self.h, "team", None)
        kept = getattr(team, "kept_off", None) or {}
        now = time.monotonic()
        out, who = set(), []
        if any(t > now for t in kept.values()):
            v = team.view(st)
            for m in v.mobs:
                if m["war"] or kept.get(m["serial"], 0) <= now:
                    continue
                who.append((m["serial"], m["kind"]))
                r = m["r"] + 1
                cx, cy = m["pos"][:2]
                out.update(t for t in ((x, y) for x in range(cx - r, cx + r + 1) for y in range(cy - r, cy + r + 1))
                           if t in self.floor.adj and v.sees(m, t, r))
        mv = getattr(self.h, "mover", None)
        if mv is not None and hasattr(mv, "avoid"):
            if out:
                mv.avoid["kept"] = out
            else:
                mv.avoid.pop("kept", None)
        return frozenset(out), who

    def passed_near(self, st, pos, now: float) -> list:
        """[(serial, (x, y), kind)]: the monsters we'd fight within LEFT_R of us passed over (HuntLoop.skip) or kept out
        of sight of (Team.kept_off)."""
        world = st["world"]
        skip = getattr(self.h, "skip", {})
        kept = getattr(getattr(self.h, "team", None), "kept_off", None) or {}
        out = []
        for key, mob in world["mobiles"].items():
            s = int(key, 16) if isinstance(key, str) else key
            if mob.get("x") is None or s in self.h.dead or (skip.get(s, 0) <= now and kept.get(s, 0) <= now) \
                    or cheb(pos, (mob["x"], mob["y"])) > LEFT_R:
                continue
            if threats.identify(mob, (world.get("labels") or {}).get(key))[0] == "monster" \
                    and self.h.wanted(world, key, mob):
                out.append((s, (mob["x"], mob["y"]), type_key(mob.get("name")) or "monster"))
        return out

    def left_behind(self, pos, w, near: list):
        """A patrol leg to waypoint `w` LEFT_FAR+ from every monster of `near` (passed_near): logged and counted
        (`walk_aways`), the measure of the patrol walking away from monsters it knows (docs/NOTES.md "Maus 3: the patrol
        walked away from two corpse purgers and their bound souls")."""
        if not near or any(cheb(w, at) < LEFT_FAR for _, at, _ in near):
            return
        self.h.count("walk_aways")
        log(f"crawl: the patrol to {w} leaves {len(near)} monster(s) we passed over within {LEFT_R}: "
            + ", ".join(f"{k} 0x{s:08X} {cheb(pos, at)} off" for s, at, k in near[:4]))

    def shot_wait_over(self, st, serials: list, now: float) -> list:
        """The shooters (of `serials`, those whose shot covers every way on now) we have waited out of for SHOT_WAIT_S
        with no kill between and nothing on us: the crawl goes on past them (Team.waited). A shooter's count starts
        again after SHOT_WAIT_GAP_S of not holding us, or at a kill."""
        team, kills = self.h.team, self.h.team.kills()
        over = []
        for s in serials:
            first, last, k = self.shot_wait.get(s, (now, now, kills))
            if now - last > SHOT_WAIT_GAP_S or k != kills:
                first = now
            self.shot_wait[s] = (first, now, kills)
            if now - first >= SHOT_WAIT_S:
                over.append(s)
        return over if over and not self.h.attackers(st) else []

    def arrive(self, st, pos, now: float) -> tuple:
        """At the waypoint we head for (within 1, or looked at from SEEN_R): its stay begins (`arrived_t`, the glance,
        `visited`, `seen`). -> (waypoint, until when to stay there, productive: a target met since we set out for it,
        tiles off it, looked: seen from afar with nothing in view)."""
        i = self.wp
        if self.arrived_t is None:
            self.arrived_t = now
            self.glance_s = self.a.crawl_dwell * self.h.human.rng.uniform(0.6, 1.4)
            self.counts["waypoints"] += 1
        productive = self.target_t.get(i, -1e9) >= self.leg_t
        # looked at from up to SEEN_R on the walk with nothing in view: a stand there sees nothing the walk didn't,
        # so on at once (LOOK_ON); one in view keeps the glance or the wait for more as before
        far = cheb(pos, self.wps[i])
        looked = LOOK_ON and far > 1 and not self.in_view(st)
        if self.a.crawl_loop or self.rush or looked or (productive and self.stay_over(st, now)):
            until = now
        else:
            until = (self.target_t[i] + self.a.crawl_depleted_s) if productive else self.arrived_t + self.glance_s
        self.visited[i] = now
        self.seen.add(i)
        return i, until, productive, far, looked

    def stay_over(self, st, now: float) -> bool:
        """STAY_OVER: nothing may still come of the stay at a productive waypoint, so --crawl-depleted-s isn't stood out:
        no monster in view (in_view), no corpse queued, no monster gone alive within that clock (HuntLoop.lost_alive) or
        under the ground (Team.digs, divers), no vet channel running, no pet that needs one (Team.busy_healing). Without
        the pets the clock is a wait for the respawn, and stays."""
        h, team = self.h, getattr(self.h, "team", None)
        if not STAY_OVER or team is None or h.corpses or now < team.vet_busy_until or team.digs:
            return False
        if any(now - t < self.a.crawl_depleted_s for _, t in h.lost_alive.values()) \
                or any(d["under"] is not None for d in team.divers.values()):
            return False
        return not self.in_view(st) and not team.busy_healing(st)

    def move_on(self, i, productive: bool, far: int, looked: bool, now: float):
        """The stay at waypoint `i` is over: rested if it was productive (PREFER_REST_S in a --crawl-prefer box, else
        RESPAWN_S); no waypoint now."""
        if productive:
            self.depleted[i] = now + (PREFER_REST_S if i in self.prefer else RESPAWN_S)
            self.counts["depleted"] += 1
            log(f"crawl: area {self.wps[i]} " + (f"cleared ({self.kills_at[i]} kill(s)); moving on"
                                                 if self.a.crawl_loop else
                                                 f"depleted ({self.kills_at[i]} kill(s), looked at from {far} tiles "
                                                 f"with nothing in view); moving on" if looked else
                                                 f"depleted ({self.kills_at[i]} kill(s), no target for "
                                                 f"{now - self.target_t[i]:.0f} s); moving on"))
        self.wp, self.arrived_t, self.seek_for, self.looked = None, None, None, None

    def chain(self, st, pos, now: float) -> bool:
        """The waypoint we walk to is reached or looked at (interrupt) and its stay would end at once (arrive: looked at
        with nothing in view, --crawl-dwell 0, a rush): the next one is chosen now and the walk goes on to it without a
        stop (Mover.walk_to `retarget`), as a player runs on past a spot he has seen is empty. Until 2026-12-19 each leg
        ended there and the hunt's tick, the choice and the route came between (user: "the runner still walks slowly
        and stops frequently whereas players flat out run from place to place"; live hunt-20261219-221815-f2ba 22:20:28-
        22:20:56: seven legs of 8-32 steps, each "stopped (looked at it from 7 tiles)"). The next one is chosen as idle
        chooses it: a monster in view sought (seek), else choose round the shot and kept tiles; none, one in a trap field
        or near an avoided creature: False, and the walk stops as before. True when the walk goes on."""
        if not CHAIN or self.a.crawl_loop or self.goal is not None:
            return False
        h = self.h
        team = getattr(h, "team", None)
        if team is not None and team.spray_wait(st):
            return False                 # a sprayer's wave due beside us: the walk stops, idle waits it out
        if (due := getattr(h, "patrol_due", None)) is not None and due(st) is not None:
            return False                 # the tick has something to do though nothing is in view: the walk stops for it
        i, until, productive, far, looked = self.arrive(st, pos, now)
        if now < until:
            return False
        self.move_on(i, productive, far, looked, now)
        shot = self.shot_tiles(st)[0]
        kept = self.kept_tiles(st)[0]
        off = shot | kept
        self.seek_t = now
        found = None if self.rush else self.seek(st, pos)
        if found is not None and off:
            start = self.floor.nearest(pos)
            if start is None or self.wps[found[0]] not in self.floor.bfs(start, blocked=off):
                found = None
        nxt = found[0] if found is not None else self.choose(pos, off)
        if nxt is None or self.dangerous(nxt) or self.wps[nxt] in (h.mover.avoid.get("traps") or ()):
            return False
        self.wp, self.seek_for = nxt, (found[3] if found is not None else None)
        self.round_shot(shot)
        self.leg_t, self.looked, self.nothing_t = now, None, None
        w = self.wps[nxt]
        if found is not None:
            log(f"crawl: {found[1]} 0x{found[3]:08X} in view at {found[2]} tiles: on toward it ({w}) without stopping")
        else:
            log(f"patrol: {self.wps[i]} looked at from {far} tiles, nothing there; on to {w} without stopping")
            self.left_behind(pos, w, self.passed_near(st, pos, now))
        self.counts["chained"] += 1
        h.doing("patrol", f"Patrolling to {w[0]},{w[1]} (zone {self.zone[nxt]})", w)
        return True

    def idle(self, st):
        """Nothing to fight or loot: hold at the waypoint (a glance, or while targets keep
        coming), else walk to the next one; the walk stops when something comes up.
        --crawl-loop: no hold; on at once (respawns run on a timer, nothing comes back within
        seconds: user 2026-10-13)."""
        self.lock_doors()
        h, now = self.h, time.monotonic()
        pos = h.pos(st)
        if self.wp is not None and (cheb(pos, self.wps[self.wp]) <= 1 or (
                self.looked == self.wp and cheb(pos, self.wps[self.wp]) <= SEEN_R and self.in_sight(st, self.wp))):
            i, until, productive, far, looked = self.arrive(st, pos, now)
            if now < until:
                if not self.a.crawl_loop and now - self.seek_t >= SEEK_EVERY_S:
                    self.seek_t = now
                    if (found := self.seek(st, pos)) is not None:
                        # don't stand here "hunting" with one worth fighting in view elsewhere (user 2026-10-17)
                        log(f"crawl: {found[1]} in view at {found[2]} tiles; not waiting here")
                        self.wp, self.arrived_t = None, None
                        return
                what = self.a.target_name.strip() or "monsters"
                h.doing("wait", f"Hunting for {what} around {self.wps[i][0]},{self.wps[i][1]} "
                                f"(zone {self.zone[i]}, {h.totals['kills']} killed)", self.wps[i])
                time.sleep(0.4)
                return
            self.move_on(i, productive, far, looked, now)
        if PASSED_KEEP and self.wp is not None and self.seek_for is not None \
                and getattr(h, "skip", {}).get(self.seek_for, 0) > now:
            # the monster patrolled toward was passed over (another player's fight, out of our sight, ...): not on to
            # its tile (live 2026-12-18 22:55:42 "passing over an apostate captain ... its fight and loot are theirs",
            # then "patrol to (7388, 1185): route 8 steps", 2 off it, the room behind it woken, dead 22:57:08)
            log(f"crawl: the monster 0x{self.seek_for:08X} we patrolled toward is passed over; not on to "
                f"{self.wps[self.wp]}")
            self.depleted[self.wp] = h.skip[self.seek_for]
            self.wp, self.arrived_t, self.seek_for = None, None, None
        if self.wp is not None and self.dangerous(self.wp):
            log(f"crawl: {self.wps[self.wp]} is near a creature we avoid now; choosing another")
            self.wp, self.arrived_t = None, None
        if HOME_DROP and self.wp is not None and self.bound is not None and not self.a.crawl_loop \
                and not self.in_reach(self.wp, self.homeward(self.floor.nearest(pos))):
            # picked before the hunt home began, or before the time left shrank the reach (the tour of --crawl-loop has no
            # such test)
            log(f"crawl: {self.wps[self.wp]} is out of reach of the way out now "
                f"({self.dist_out.get(self.wps[self.wp])} route steps from it); choosing another")
            self.wp, self.arrived_t, self.seek_for = None, None, None
        if self.wp is None:
            shot, kinds, shooters = self.shot_tiles(st)
            kept, keepers = self.kept_tiles(st)
            off = shot | kept
            found = None if self.a.crawl_loop or self.rush else self.seek(st, pos)
            if found is not None and off:
                start = self.floor.nearest(pos)
                if start is None or self.wps[found[0]] not in self.floor.bfs(start, blocked=off):
                    found = None                         # its waypoint only through the shot or a kept one's sight
            if found is not None:
                self.wp, self.seek_for = found[0], found[3]
                log(f"crawl: {found[1]} 0x{found[3]:08X} in view at {found[2]} tiles: patrolling toward it "
                    f"({self.wps[found[0]]})")
            else:
                self.seek_for = None
                near = self.passed_near(st, pos, now)
                stay = [(s, at, k) for s, at, k in near if self.stayed.get(s, -1e9) + RESPAWN_S <= now] \
                    if LEFT_STAY else []
                self.wp = self.choose(pos, off, near=[at for _, at, _ in stay]) if stay else None
                if self.wp is not None:
                    for s, _, _ in stay:
                        self.stayed[s] = now
                    self.h.count("stays_near")
                    log(f"crawl: staying by the {len(stay)} monster(s) we passed over within {LEFT_R} "
                        f"({', '.join(f'{k} 0x{s:08X}' for s, _, k in stay[:3])}): patrolling to {self.wps[self.wp]}, "
                        f"within {LEFT_FAR} of them")
                else:
                    # out of a kept one's sight where a waypoint is left that way, else through it (pull_check's
                    # stops before it, AHEAD_REPEAT, then back_off's rules)
                    self.wp = self.choose(pos, off)
                    if self.wp is None and off != shot:
                        self.wp = self.choose(pos, shot)
                        if self.wp is not None and h.team is not None:
                            # no way on round them: the walk goes on into their sight (Team.shy_ahead lets it) and
                            # back_off's rules take them, as before; stopped before each, the patrol tried every
                            # waypoint in turn in one second and rested them all (simulator 2026-12-16)
                            h.team.ahead_through(keepers)
                            log(f"crawl: every way on runs through the sight of the idle "
                                f"{', '.join(sorted({k for _, k in keepers}))} we keep off; going on")
                    if self.wp is not None:
                        self.left_behind(pos, self.wps[self.wp], near)
            if self.wp is None and shot and self.choose(pos) is not None:
                # every way on runs through an awake purger's or blightmare's shot: out of it until it ends, at most
                # SHOT_WAIT_S (one 14 off out of its sight stays awake: live 2026-11-22, 9 min); then on past it
                if over := self.shot_wait_over(st, shooters, now):
                    for s in over:
                        h.team.waited[s] = h.team.kills()
                    h.team.count("waited_out")
                    log(f"crawl: {SHOT_WAIT_S:.0f} s out of the awake {', '.join(kinds)}'s shot with every way on "
                        "through it and no kill; going on past it with the pets on guard")
                    self.shot_held = None
                    return
                if self.shot_held != kinds:
                    log(f"crawl: every way on runs through the awake {', '.join(kinds)}'s shot; waiting out of it")
                self.shot_held = kinds
                h.doing("wait", f"Waiting out of the {', '.join(kinds)}'s shot", tuple(pos[:2]))
                time.sleep(0.4)
                return
            self.shot_held = None
            if self.wp is None:
                self.depleted.clear()                    # nothing left: rest periods end early
                self.wp = self.choose(pos, shot)
            if self.wp is None:
                self.nothing_t = self.nothing_t or now
                h.doing("wait", "Nothing to patrol to; waiting", tuple(pos[:2]))
                time.sleep(0.4)
                return
            self.leg_t, self.looked, self.nothing_t = now, None, None
        w = self.wps[self.wp]
        if (why := h.patrol_hold(st)) is not None:
            # the pets fighting or left behind: no patrol (user 2026-10-17, Logan off on 101 steps at 17:11:55 while
            # they fought a tormented soul); left behind, back to them (Team.rejoin), else wait while they fight
            if why != self.pets_held:
                log(f"crawl: not patrolling yet: {why}")
            self.pets_held = why
            if h.pets_busy(st) is None and h.team.rejoin(st):
                return
            h.doing("wait", f"Waiting for the pets ({why})", tuple(pos[:2]))
            time.sleep(0.4)
            return
        self.pets_held = None
        if w in (h.mover.avoid.get("traps") or ()):
            # a waypoint in a trap field (tamer.Team.traps_avoid: a spike-trap field, a blood trap's pools): no patrol into
            # it (live 2026-12-18 21:32:56 the patrol to (7394, 1243) by the junction's blood trap)
            log(f"patrol to {w}: in a trap field; skipping it for {RESPAWN_S:.0f} s")
            self.depleted[self.wp] = now + RESPAWN_S
            self.wp = None
            return
        team = getattr(h, "team", None)
        if team is not None and (why := team.spray_wait(st)):
            h.doing("wait", why, tuple(pos[:2]))  # a sprayer's wave due beside us: no patrol step into it
            time.sleep(0.4)
            return
        h.doing("patrol", f"Patrolling to {w[0]},{w[1]} (zone {self.zone[self.wp]})", w)
        h.patrolling = True
        start, hold = tuple(pos[:2]), False
        self.round_shot(self.shot_tiles(st)[0])
        try:
            around = getattr(team, "around_stealth", None)
            with around() if around is not None else contextlib.nullcontext():   # its route round a consort's spot
                # the goal follows `self.wp`: chain sets the next waypoint mid-walk and the walk goes on to it
                why = h.mover.walk_to(lambda: self.wps[self.wp] if self.wp is not None else w, 1, f"patrol to {w}",
                                      stop=h.patrol_stop, retarget=True,
                                      max_moves=max(250, 2 * max(self.floor.dist_exit.values())))
            # refused again before a step, the same waypoint for the same reason: one the tick's other rules don't take
            # up ("would wake 0.4 more onto 3.0 (budget 3)", a fight on): a hold here, not the walk again at once (live
            # 2026-10-29 12:35:39-42 and 12:36:42-43, 329 and 100 "stopped" lines, the tick spinning on the same walk)
            last = h.link.last
            again = bool(why) and self.stop_last == (self.wp, why) and last is not None \
                and tuple(h.pos(last)[:2]) == start
            self.stop_last = (self.wp, why) if why else None
            if why:
                if not again:
                    log(f"patrol to {w}: stopped ({why})")
                if " in view at " in why:
                    self.wp = None          # Crawl.seek chooses the waypoint by it on the next idle
                if "at once" in why:
                    # this way in shows us to more than the pull budget together (aggro.View.overpull): the
                    # waypoints around here rest, the patrol goes elsewhere (sim fight1949: the next one chosen
                    # was in the same banshee room, and both woke)
                    here = tuple(h.pos(h.link.state())[:2])
                    r = aggro.AGGRO_MAX + aggro.WAKE_MARGIN
                    for i, p in enumerate(self.wps):
                        if cheb(p, here) <= r:
                            self.depleted[i] = now + RESPAWN_S
                    self.wp = None
                    log(f"crawl: more than the pull budget would see us together near {here}; patrolling elsewhere")
                elif why.endswith("would see us"):
                    # the way to it goes nearer a --never-aggro monster in sight (Team.pull_check): another waypoint
                    # (live 2026-10-17 21:12-21:16 the patrol to the same one stopped thousands of times); past an awake
                    # purger's or blightmare's shot only while it fights there (live 2026-10-24 19:01:21-19:02:07)
                    if why.startswith("an awake "):
                        self.shot_stops.append(time.monotonic())
                    self.depleted[self.wp] = now + (AWAKE_SHY_REST_S if why.startswith("an awake ") or " ahead " in why
                                                    else RESPAWN_S)
                    if " ahead " in why and h.team is not None:
                        # a second waypoint's way stopped before the sight at once from the same tile: no way on round
                        # it from here that the routes take; into its sight, back_off's rules (Team.ahead_through)
                        if self.ahead_at is not None and self.ahead_at[0] == start and now - self.ahead_at[1] < 5.0:
                            keepers = self.kept_tiles(st)[1]
                            h.team.ahead_through(keepers)
                            log(f"crawl: every way on from {start} runs through the sight of the idle "
                                f"{', '.join(sorted({k for _, k in keepers}))} we keep off; going on")
                            self.ahead_at = None
                        else:
                            self.ahead_at = (start, now)
                    if self.seek_for is not None:
                        # nor the monster sought there: seek doesn't heed the rest, and its way stopped again at once
                        # (simulator 2026-12-16, Ossuary 3: "patrolling toward" a blightwalker past an idle hierarch's
                        # sight and "patrolling elsewhere", several times a second; live 17:38:24-28 three times)
                        self.seek_off[self.seek_for] = now + AWAKE_SHY_REST_S
                    log(f"crawl: the way to {w} goes nearer {why.split(' ', 1)[1][:-len(' would see us')]}; "
                        f"patrolling elsewhere")
                    self.wp = None
            hold = again and self.wp is not None
        except Abort as e:
            if "no route" not in str(e) and "cut by mobiles" not in str(e):
                raise
            log(f"patrol to {w}: {e}; skipping it for {RESPAWN_S:.0f} s")
            self.depleted[self.wp] = now + RESPAWN_S
            if self.seek_for is not None:
                self.seek_off[self.seek_for] = now + AWAKE_SHY_REST_S    # nor the monster sought there, at once again
            self.wp = None
        finally:
            h.patrolling = False
            self.round_shot(None)
        if hold:
            h.doing("hold", f"Holding: {why}", start)
            time.sleep(0.4)

    def to_goal(self, st, r: int, label: str) -> str | None:
        """A patrol walk to `self.goal` (within `r`) ahead of the waypoints, as idle walks to one: no walk while the
        pets fight or lag (HuntLoop.patrol_hold: back to them, else wait) or a sprayer's wave is due beside us; the walk
        stops on the patrol's rules (HuntLoop.patrol_stop: under attack, a leave rule, a target in reach, an advance
        that pulls too much, the pets) and the hunt's tick takes over; refused again before a step for the same reason,
        a hold. -> why it stopped or held, None on arrival. A walk with no route raises (Mover's Abort)."""
        h, w = self.h, self.goal
        pos = h.pos(st)
        if (why := h.patrol_hold(st)) is not None:
            if why != self.pets_held:
                log(f"{label}: not yet: {why}")
            self.pets_held = why
            if h.pets_busy(st) is None and h.team.rejoin(st):
                return why
            h.doing("wait", f"Waiting for the pets ({why})", tuple(pos[:2]))
            time.sleep(0.4)
            return why
        self.pets_held = None
        team = getattr(h, "team", None)
        if team is not None and (why := team.spray_wait(st)):
            h.doing("wait", why, tuple(pos[:2]))
            time.sleep(0.4)
            return why
        h.doing("patrol", label[:1].upper() + label[1:], w)
        h.patrolling = True
        start = tuple(pos[:2])
        try:
            why = h.mover.walk_to(lambda: w, r, label, stop=h.patrol_stop,
                                  max_moves=max(250, 2 * max(self.floor.dist_exit.values())))
        finally:
            h.patrolling = False
        last = h.link.last
        again = bool(why) and self.stop_last == (w, why) and last is not None and tuple(h.pos(last)[:2]) == start
        self.stop_last = (w, why) if why else None
        if why and not again:
            log(f"{label}: stopped ({why})")
        if again:
            h.doing("hold", f"Holding: {why}", start)
            time.sleep(0.4)
        return why

    def summary(self) -> dict:
        """The episode row's `crawl` block: the dungeon level (`floor`), this visit's zone
        stats (load_prior sums them across runs), the zones closed, the types avoided,
        waypoints held and depleted, and `hunted`: {"x,y": time.time} of the waypoints hunted this visit (load_prior:
        the next runs' "hunted longest ago")."""
        now_w, now_m = time.time(), time.monotonic()
        out = {"spot": list(self.h.spot), "floor": FLOOR, "band": ZONE_BAND,
               "closed": sorted(self.closed), "avoided": dict(self.avoided),
               "waypoints": self.counts["waypoints"], "depleted": self.counts["depleted"],
               "zones": {str(k): {f: round(v, 1) if f == "s" else v for f, v in row.items()}
                          for k, row in self.visit_zones.items()},
               "hunted": {f"{self.wps[i][0]},{self.wps[i][1]}": round(now_w - (now_m - self.visited[i]))
                          for i in sorted(self.seen)}}
        self.seen.clear()
        self.visit_zones.clear()
        self.counts["waypoints"] = self.counts["depleted"] = 0
        return out


# --------------------------------------------------------------------------- CLI
def _ro(path):
    """The store read-only (never created, never written)."""
    import sqlite3
    if not os.path.exists(path):
        raise SystemExit(f"no memory store at {path}")
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def _cli_floor(args):
    import uomap
    con = _ro(args.memory) if args.memory else None
    tele = {(x, y) for x, y in con.execute("SELECT x, y FROM teleporters WHERE facet = 0")} if con else set()
    tele.add(nav.step(tuple(args.spot), 4))
    walk = pathfind.Walk(uomap.UoMap(0))
    start = (args.start[0], args.start[1], args.z)
    floor = floor_from_map(walk, start, tuple(args.spot), tele)
    wps = waypoints(floor, args.radius, tele)
    zs = [floor.dist_exit[w] // ZONE_BAND + 1 for w in wps]
    print(f"dungeon level {FLOOR} floor from {start}: {len(floor)} tiles; farthest {max(floor.dist_exit.values())} "
          f"route steps from the exit spot {tuple(args.spot)}; teleporters avoided: {sorted(tele)}")
    xs = [t[0] for t in floor.adj]
    ys = [t[1] for t in floor.adj]
    print(f"bbox x {min(xs)}-{max(xs)}, y {min(ys)}-{max(ys)}; {len(wps)} waypoints (radius {args.radius})")
    per = collections.Counter(floor.dist_exit[t] // ZONE_BAND + 1 for t in floor.adj)
    for z in sorted(per):
        ws = [w for w, wz in zip(wps, zs) if wz == z]
        print(f"zone {z}: route steps {(z - 1) * ZONE_BAND}-{z * ZONE_BAND - 1}, {per[z]} tiles, "
              f"{len(ws)} waypoints: {' '.join(f'{x},{y}' for x, y in ws)}")


def _cli_priors(args):
    m = load_prior(_ro(args.memory), None)
    for name in sorted(m.fights, key=lambda n: -len(m.fights[n])):
        e = m.estimate(name)
        print(f"{name}: {e['n']} fights ({e['kills']} kills), {e['fight_s']:.0f} s/kill, {e['hits']:.1f} hits/fight, "
              f"{e['value']:.1f} gp/kill, flee {e['flee']:.0%}; avoid at 94 hits: "
              f"{m.avoid(name, 94, 0.5, 180) or 'no'}")
    for k in sorted(m.zones):
        print(f"zone {k}: {m.zones[k]}")


def main(argv=None):
    from memory import DEFAULT_DB
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("floor", help="the floor graph from the map (read-only)")
    f.add_argument("--spot", type=int, nargs=2, default=[5535, 529])
    f.add_argument("--start", type=int, nargs=2, default=[5536, 528])
    f.add_argument("--z", type=int, default=0)
    f.add_argument("--radius", type=int, default=8)
    f.add_argument("--memory", default=DEFAULT_DB, help="store for the teleporters (read-only; '' = none)")
    p = sub.add_parser("priors", help="per-creature fights and per-zone stats from the store (read-only)")
    p.add_argument("--memory", default=DEFAULT_DB)
    args = ap.parse_args(argv)
    {"floor": _cli_floor, "priors": _cli_priors}[args.cmd](args)


if __name__ == "__main__":
    main()
