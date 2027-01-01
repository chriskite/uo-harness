import { useCallback, useEffect, useMemo, useRef, useState, type PointerEvent } from "react";
import { entityCaption, labelOf, type LiveWalk } from "../events.ts";
import { DIR_NAMES, NOTORIETY, UNKNOWN_NOTORIETY_COLOR } from "../format.ts";
import { FacetChunks, chunksInView, fetchFacetMeta, type FacetMeta } from "../facet.ts";
import { cellOutline, fetchGrove, groveQuery, treeAt, treeText, type GroveResponse, type TreeState } from "../grove.ts";
import { runningLumber } from "../lumberjob.ts";
import { runningMining } from "../miningjob.ts";
import { fetchOre, oreText, type BlockState, type OreResponse } from "../ore.ts";
import { MultiFootprints, houseAt, type FootprintTile, type House } from "../multis.ts";
import {
  BELIEF_LOST_TILES,
  BELIEF_PINNED_TILES,
  DOCKMASTER_COLORS,
  FISHING_CAST_RANGE,
  HOSTILE_RING_TILES,
  OCEAN_WRAP_JUMP,
  OCEAN_WRAP_THRESHOLD,
  PASSIVE_RING_TILES,
  SPYGLASS_COLORS,
  classifyMultis,
  compassBearing,
  detectFishingOverlay,
  isBoatLandNpc,
  matchTracks,
  oceanDistance,
  parseShipHud,
  radarHitMatchesExact,
  seamX,
  infamyText,
  shortenSpyglassName,
  spotShownExactly,
  trackHeading,
  ghostHull,
  type Dockmaster,
  type FishingOverlay,
  type ShipHud,
  type ShipMulti,
  type SpyglassKind,
} from "../boating.ts";
import { escapeColor, escapeLabel } from "../fishingjob.ts";
import { fieldTimer } from "../fieldtimer.ts";
import { VERDICT_COLORS, buckCaption, groundsView, type GroundsStatus } from "../grounds.ts";
import { hex } from "../serial.ts";
import {
  NEAR_FIELD,
  POOL,
  REAPER_POLL_MS,
  cellText,
  fetchReapers,
  heatCells,
  heatColor,
  instanceAt,
  type HeatCell,
  type ReaperMap,
  type ReaperMode,
} from "../reapers.ts";
import { fetchSectors, sectorColor, type SectorMap, sectorSpans, sectorText } from "../sectors.ts";
import { screenDeltaToWorld, toScreen, toWorld, worldBounds, type Projection } from "../projection.ts";
import { hpColor, hpFraction, intentGoal } from "../intent.ts";
import { vizStore, type VizSnapshot } from "../store.ts";
import type { BeliefTrack, FishingAi, HexSerial, OceanBelief, Tile, TrackingArrow } from "../types.ts";
import { DIR_DELTAS, buildWalkLayer, divergence, truePosition, type WalkLayer } from "../walk.ts";

export const MIN_ZOOM = 0.5;
export const MAX_ZOOM = 64;
export const DEFAULT_ZOOM = 16;
export const CLICK_SLOP_PX = 4;
const PROJECTION_KEY = "viz.mapProjection";
const TERRAIN_KEY = "viz.mapTerrain";
const GROVE_KEY = "viz.mapGrove";
const ORE_KEY = "viz.mapOre";
const SPOT_POLL_MS = 15_000;
const REAPERS_KEY = "viz.mapReapers";
const REAPER_MODE_KEY = "viz.mapReaperMode";
const SECTORS_KEY = "viz.mapSectors";
const SECTORS_POLL_MS = 30_000;
const GROUNDS_KEY = "viz.mapGrounds";
const NO_LIVE: LiveWalk = { steps: [], blocked: [] };

/** Grove layer tree colours per harvest-memory state (legend: .lg-tree-*). */
const TREE_COLORS: Record<TreeState, string> = {
  ready: "#22c55e",
  depleted: "#f97316",
  unreachable: "#a855f7",
  not_tree: "#6b7280",
};

/** Ore layer block fill and edge per mine_blocks state (legend: .lg-block-*). */
const BLOCK_COLORS: Record<BlockState, { fill: string; edge: string }> = {
  ready: { fill: "rgba(34, 197, 94, 0.10)", edge: "rgba(34, 197, 94, 0.55)" },
  depleted: { fill: "rgba(249, 115, 22, 0.16)", edge: "rgba(249, 115, 22, 0.65)" },
  no_harvest: { fill: "rgba(107, 114, 128, 0.30)", edge: "rgba(156, 163, 175, 0.65)" },
};

interface Dot {
  serial: HexSerial;
  x: number;
  y: number;
}

interface MobileDot extends Dot {
  color: string;
  caption: string;
  /** Health 0..1 (other mobiles' hits arrive as percentages), or null when unknown. */
  hp: number | null;
  /** Not in the client any more: where it was last seen (world `last_seen`). */
  stale: boolean;
}

/** Map marker colours per intent kind (the rest use the default blue). */
const GOAL_COLORS: Record<string, { ring: string; line: string; text: string }> = {
  attack: { ring: "#ef4444", line: "rgba(239, 68, 68, 0.8)", text: "#fca5a5" },
};
const DEFAULT_GOAL_COLOR = { ring: "#60a5fa", line: "rgba(96, 165, 250, 0.8)", text: "#93c5fd" };

/** The Field of Souls reaper heatmap as drawn: its cells, the instances' offsets and (spawns mode) the spawns. */
interface ReaperLayer {
  map: ReaperMap;
  mode: ReaperMode;
  cells: HeatCell[];
  /** The scale's top, per hour. */
  top: number;
  offsets: [number, number][];
  spawns: [number, number][];
}

interface Scene {
  truth: Tile | null;
  facing: number | null;
  selfSerial: HexSerial | null;
  selfName: string | null;
  selfHp: number | null;
  /** world.self position when it disagrees with the truth. */
  ghost: Tile | null;
  /** Walk memory (built once per file) and the live steps/blocks since; drawn together, not merged, so a
   *  live event doesn't re-dedupe the file's tens of thousands of tiles. */
  layers: WalkLayer[];
  trail: Tile[];
  mobiles: MobileDot[];
  items: Dot[];
  /** Player houses (multis), drawn as their footprint instead of an item dot. */
  houses: House[];
  /** Ships (own ship + NPC/other player ships), drawn with heading & distinct hull styling. */
  ships: ShipMulti[];
  /** Active boating HUD & Spyglass continuous-tracking state when onboard a ship, else null. */
  shipHud: ShipHud | null;
  /** In-view Fishing Spot clusters and active 3x3 fishing net tiles. */
  fishing: FishingOverlay;
  /** Active quest/tracking arrow (Spyglass destination or Tracking skill, 0xFF sub 0x1A). */
  tracking: TrackingArrow | null;
  /** Friendly dockmasters (owned/allied/public) on this facet when boat overlay is active. */
  dockmasters: Dockmaster[];
  /** Currently clicked/pinned friendly dockmaster for bearing line & off-screen chevron. */
  trackedDock: Dockmaster | null;
  /** Whether the boating/spyglass radar overlay is enabled. */
  boatOverlay: boolean;
  /** What the ocean belief follows (/api/ocean/belief) while the overlay is on; empty without a belief. */
  tracks: BeliefTrack[];
  selected: HexSerial | null;
  /** The agent intent's target tile, phase kind, and optional planned waypoint route. */
  goal: Tile | null;
  goalKind: string | null;
  intentRoute: Tile[];
  /** The ocean runner's helm: its target pose and the courses it weighs (boat overlay only). */
  helm: NonNullable<FishingAi["helm"]> | null;
  /** Its way out from a player ship, and an NPC ship it draws off a spot (boat overlay only). */
  escape: NonNullable<FishingAi["escape"]> | null;
  lure: NonNullable<FishingAi["lure"]> | null;
  /** The Fishing Spots it means to fish next, in order. */
  tour: Tile[];
  /** The running lumber job's grove (/api/lumber/grove) when on this facet, else null. */
  grove: GroveResponse | null;
  /** The running mining job's spot (/api/mining/ore) when on this facet, else null. */
  ore: OreResponse | null;
  /** On facet 0, the only one with a facet picture and walk memory; elsewhere (rental rooms: facet 3) the map is blank. */
  mainFacet: boolean;
  /** The Field of Souls reaper heatmap (/api/fos/reapers) while shown in or near the field, else null. */
  reapers: ReaperLayer | null;
  /** What past fishing voyages found in each part of the ocean (/api/fishing/plan) while shown, else null. */
  sectors: SectorMap | null;
  /** The Hunting Grounds run (state `grounds`) while in it with the overlay on, else null. */
  grounds: GroundsStatus | null;
}

function buildScene(
  viz: VizSnapshot,
  layers: WalkLayer[],
  grove: GroveResponse | null,
  ore: OreResponse | null,
  reapers: ReaperLayer | null,
  grounds: GroundsStatus | null,
  boatOn: boolean,
  allDockmasters: Dockmaster[],
  trackedDockId: string | null,
  belief: OceanBelief | null,
  sectors: SectorMap | null,
): Scene {
  const st = viz.state;
  const world = st?.world;
  const self = world?.self;
  const truth = truePosition(st?.movement, self);
  const div = divergence(st?.movement, self);
  const selfSerial = self?.serial ?? null;
  const nowT = st?.viz?.playback?.t ?? (st?.viz?.mode === "live" ? Date.now() / 1000 : null);
  const { houses, ships, ownShip } = classifyMultis(world, selfSerial, truth, nowT);
  const shipHud = parseShipHud(world, selfSerial, truth, nowT, ownShip);
  const boatOverlay = boatOn && (shipHud !== null || ships.length > 0);
  const boatPassengers = new Set<HexSerial>();
  if (boatOverlay && world?.boats) {
    for (const b of Object.values(world.boats)) {
      for (const ps of b.passengers ?? []) boatPassengers.add(ps);
    }
  }
  const mobiles: MobileDot[] = [];
  for (const [serial, m] of Object.entries(world?.mobiles ?? {})) {
    if (serial === selfSerial || m.x === undefined || m.y === undefined) continue;
    const caption = entityCaption(m.name, labelOf(world, viz.agg.labels, serial)) ?? serial;
    if (boatOverlay && isBoatLandNpc(m.notoriety, caption, boatPassengers.has(serial))) continue;
    const noto = m.notoriety !== undefined ? NOTORIETY[m.notoriety] : undefined;
    mobiles.push({
      serial,
      x: m.x,
      y: m.y,
      color: noto?.color ?? UNKNOWN_NOTORIETY_COLOR,
      caption,
      hp: hpFraction(m.hits, m.hits_max),
      stale: false,
    });
  }
  // Mobiles the client dropped (out of view or deleted; not dead, not on another facet), the last
  // 30 s of them plus the town NPCs of the session: drawn hollow and dimmed where they were last seen.
  // In boat mode, drop accumulated town/land NPCs (world.npcs) and stale invulnerable land NPCs.
  const stalePool = boatOverlay ? { ...world?.last_seen } : { ...world?.npcs, ...world?.last_seen };
  for (const [serial, m] of Object.entries(stalePool)) {
    if (serial === selfSerial || m.x === undefined || m.y === undefined || world?.mobiles[serial]) continue;
    if (m.why === "dead" || m.why === "facet" || (m.facet ?? null) !== (self?.map ?? null)) continue;
    const caption = entityCaption(m.name, labelOf(world, viz.agg.labels, serial)) ?? serial;
    if (boatOverlay && isBoatLandNpc(m.notoriety, caption, boatPassengers.has(serial))) continue;
    const noto = m.notoriety !== undefined ? NOTORIETY[m.notoriety] : undefined;
    mobiles.push({
      serial,
      x: m.x,
      y: m.y,
      color: noto?.color ?? UNKNOWN_NOTORIETY_COLOR,
      caption: `${caption} (last seen)`,
      hp: null,
      stale: true,
    });
  }
  const facetId = self?.map ?? 0;
  const dockmasters = boatOverlay ? allDockmasters.filter((d) => d.facet === facetId) : [];
  const trackedDock = boatOverlay && trackedDockId ? (dockmasters.find((d) => d.id === trackedDockId) ?? null) : null;
  const fishing = boatOverlay
    ? detectFishingOverlay(world, ownShip)
    : { spots: [], netTiles: [], netCenter: null, absorbedSerials: new Set<HexSerial>() };
  const items: Dot[] = [];
  for (const [serial, it] of Object.entries(world?.items ?? {})) {
    if (it.data_type === 2) continue;
    if (boatOverlay && fishing.absorbedSerials.has(serial)) continue;
    if (it.container === undefined && it.x !== undefined && it.y !== undefined) items.push({ serial, x: it.x, y: it.y });
  }
  return {
    truth,
    facing: st?.movement?.pos ? st.movement.pos[3] & 7 : self?.position_absolute ? self.direction & 7 : null,
    selfSerial,
    selfName: self?.name ?? null,
    selfHp: hpFraction(self?.hits, self?.hits_max),
    ghost: div.diverged && self ? [self.x, self.y] : null,
    layers,
    trail: viz.agg.trail,
    mobiles,
    items,
    houses,
    ships,
    shipHud,
    fishing,
    tracking: world?.tracking?.arrow ?? null,
    dockmasters,
    trackedDock,
    boatOverlay,
    tracks: boatOverlay && belief ? belief.tracks : [],
    selected: viz.selected,
    goal: intentGoal(st?.intent, world),
    goalKind: st?.intent && intentGoal(st.intent, world) ? (st.intent.kind ?? "target") : null,
    intentRoute: Array.isArray(st?.intent?.route) ? st.intent.route : [],
    helm: boatOverlay ? (st?.intent?.ai?.helm ?? null) : null,
    escape: boatOverlay ? (st?.intent?.ai?.escape ?? null) : null,
    lure: boatOverlay ? (st?.intent?.ai?.lure ?? null) : null,
    tour: boatOverlay ? (st?.intent?.ai?.tour ?? []) : [],
    grove: grove?.spot && (grove.spot.facet ?? 0) === (self?.map ?? 0) ? grove : null,
    ore: ore?.spot && (ore.spot.facet ?? 0) === (self?.map ?? 0) ? ore : null,
    mainFacet: (self?.map ?? 0) === 0,
    reapers,
    sectors: boatOverlay && (self?.map ?? 0) === 0 ? sectors : null,
    grounds,
  };
}

interface View {
  /** Continuous tile coordinates at the canvas centre (tile x spans [x, x+1)). */
  camX: number;
  camY: number;
  zoom: number;
  proj: Projection;
  follow: boolean;
  hover: { mx: number; my: number } | null;
  drag: { x: number; y: number; moved: boolean } | null;
  /** Canvas size in CSS pixels, as of the last draw. */
  w: number;
  h: number;
}

/** Where to centre when following: truth, else any walk-memory tile, else origin. */
function followTarget(s: Scene): Tile {
  if (s.truth) return s.truth;
  const t = s.layers.find((l) => l.tiles.length > 0)?.tiles[0];
  return t ?? [0, 0];
}

/** The camera across a remount (the map moving between the centre and the side); not across reloads. */
let keptView: Pick<View, "camX" | "camY" | "zoom" | "follow"> | null = null;

/** A spot layer's answer (grove, ore), polled every SPOT_POLL_MS while `key` names a running job's spot (null:
 *  cleared, nothing polled). The query is read fresh at each poll, so a position-based one follows us. */
function useSpotPoll<T extends { error?: string }>(
  key: string | null,
  query: string | null,
  fetcher: (q: string) => Promise<T>,
): [T | null, string | null] {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const queryRef = useRef(query);
  queryRef.current = query;
  useEffect(() => {
    setData(null);
    setError(null);
    if (!key) return;
    let live = true;
    const load = () => {
      const q = queryRef.current;
      if (!q) return;
      fetcher(q).then(
        (d) => {
          if (!live) return;
          setData(d);
          setError(d.error ?? null);
        },
        (e: unknown) => live && setError(String(e)),
      );
    };
    load();
    const t = setInterval(load, SPOT_POLL_MS);
    return () => {
      live = false;
      clearInterval(t);
    };
  }, [key, fetcher]);
  return [data, error];
}

/** `onSwap`, when given, adds a button that swaps the map with the live view (App). */
export function MapGrid({
  viz,
  onSwap,
  boatOn,
  onToggleBoat,
  belief,
  dockmasters = [],
  trackedDockId = null,
  onTrackDock,
}: {
  viz: VizSnapshot;
  onSwap?: () => void;
  /** The boat layer's switch, kept by App (it polls the belief only while something shows it). */
  boatOn: boolean;
  onToggleBoat: () => void;
  belief: OceanBelief | null;
  dockmasters?: Dockmaster[];
  trackedDockId?: string | null;
  onTrackDock?: (dm: Dockmaster | null) => void;
}) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const initialProj: Projection = localStorage.getItem(PROJECTION_KEY) === "iso" ? "iso" : "topdown";
  const view = useRef<View>({
    camX: 0.5,
    camY: 0.5,
    zoom: DEFAULT_ZOOM,
    proj: initialProj,
    follow: true,
    hover: null,
    drag: null,
    w: 0,
    h: 0,
    ...keptView,
  });
  const [follow, setFollow] = useState(view.current.follow);
  const [proj, setProj] = useState<Projection>(initialProj);
  const initialTerrain = localStorage.getItem(TERRAIN_KEY) !== "off";
  const terrainOn = useRef(initialTerrain);
  const [terrain, setTerrain] = useState(initialTerrain);
  const facet = useRef<FacetMeta>({ available: false });
  const [facetInfo, setFacetInfo] = useState<FacetMeta | null>(null);
  const chunks = useRef<FacetChunks | null>(null);
  const footprints = useRef<MultiFootprints | null>(null);
  const footprint = useCallback((id: number) => footprints.current?.get(id) ?? null, []);

  // Grove and ore layers: polled only while a lumber / mining run is going (the intent's spot, else the spot around us).
  const [groveOn, setGroveOn] = useState(localStorage.getItem(GROVE_KEY) !== "off");
  const [oreOn, setOreOn] = useState(localStorage.getItem(ORE_KEY) !== "off");
  const lumber = runningLumber(viz.state?.intent);
  const mining = runningMining(viz.state?.intent);
  const self = viz.state?.world?.self;
  const here = truePosition(viz.state?.movement, self);
  const groveQ = groveQuery(lumber, here, self?.map);
  const [grove, groveError] = useSpotPoll(lumber && groveQ ? (lumber.spot ?? "around") : null, groveQ, fetchGrove);
  const oreQ = groveQuery(mining, here, self?.map);
  const [ore, oreError] = useSpotPoll(mining && oreQ ? (mining.spot ?? "around") : null, oreQ, fetchOre);

  const mainFacet = (self?.map ?? 0) === 0;
  const memLayer = useMemo(() => buildWalkLayer(mainFacet ? viz.walkmem : null, NO_LIVE), [mainFacet, viz.walkmem]);
  const liveLayer = useMemo(() => buildWalkLayer(null, mainFacet ? viz.agg.live : NO_LIVE), [mainFacet, viz.agg.live]);
  const layers = useMemo(() => [memLayer, liveLayer], [memLayer, liveLayer]);

  // Field of Souls reaper heatmap (§2.17): loaded once for the field's geometry, then polled while shown there.
  const [reaperMap, setReaperMap] = useState<ReaperMap | null>(null);
  const [reaperError, setReaperError] = useState<string | null>(null);
  const [reapersOn, setReapersOn] = useState(localStorage.getItem(REAPERS_KEY) !== "off");
  const [reaperMode, setReaperMode] = useState<ReaperMode>(localStorage.getItem(REAPER_MODE_KEY) === "deaths" ? "deaths" : "spawns");
  const inField = mainFacet && here !== null && instanceAt(reaperMap, here[0], here[1], NEAR_FIELD) !== null;
  useEffect(() => {
    let live = true;
    const load = () =>
      fetchReapers().then(
        (m) => {
          if (!live) return;
          setReaperMap(m);
          setReaperError(null);
        },
        (e: unknown) => live && setReaperError(String(e)),
      );
    void load();
    const t = reapersOn && inField ? setInterval(load, REAPER_POLL_MS) : undefined;
    return () => {
      live = false;
      clearInterval(t);
    };
  }, [reapersOn, inField]);
  const reaperLayer = useMemo<ReaperLayer | null>(() => {
    if (!reapersOn || !inField || !reaperMap) return null;
    return {
      map: reaperMap,
      mode: reaperMode,
      ...heatCells(reaperMap, reaperMode),
      offsets: (reaperMap.instances ?? []).map((i) => i.offset),
      spawns: reaperMode === "spawns" ? reaperMap.spawns : [],
    };
  }, [reapersOn, inField, reaperMap, reaperMode]);

  // Hunting Grounds advice (§2.22): the proxy state's `grounds` while in a run; the overlay can be switched off.
  const groundsState = viz.state?.grounds ?? null;
  const [groundsOn, setGroundsOn] = useState(localStorage.getItem(GROUNDS_KEY) !== "off");

  // The ocean's sectors (docs/FISHING_AI.md §5.2): polled while the pill is on.
  const [sectorMap, setSectorMap] = useState<SectorMap | null>(null);
  const [sectorsOn, setSectorsOn] = useState(localStorage.getItem(SECTORS_KEY) === "on");
  useEffect(() => {
    if (!sectorsOn) return;
    let live = true;
    const load = () =>
      fetchSectors().then(
        (m) => live && setSectorMap(m),
        () => {},               // the last picture stays
      );
    load();
    const t = setInterval(load, SECTORS_POLL_MS);
    return () => {
      live = false;
      clearInterval(t);
    };
  }, [sectorsOn]);

  const scene = useMemo(
    () =>
      buildScene(
        viz,
        layers,
        groveOn ? grove : null,
        oreOn ? ore : null,
        reaperLayer,
        groundsOn ? groundsState : null,
        boatOn,
        dockmasters,
        trackedDockId,
        belief,
        sectorsOn ? sectorMap : null,
      ),
    [viz, layers, groveOn, grove, oreOn, ore, reaperLayer, groundsOn, groundsState, boatOn, dockmasters, trackedDockId, belief, sectorsOn, sectorMap],
  );
  const boatingActive = scene.shipHud !== null || scene.ships.length > 0;
  // Field of Souls: the time left before the ejection (§2.18; the proxy state's `field`, null outside the field).
  const fieldView = fieldTimer(viz.state?.field);
  const groundsBadge = groundsView(groundsState);
  const sceneRef = useRef(scene);
  sceneRef.current = scene;

  const draw = useCallback(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const s = sceneRef.current;
    const v = view.current;
    const dpr = window.devicePixelRatio || 1;
    const W = canvas.width / dpr;
    const H = canvas.height / dpr;
    v.w = W;
    v.h = H;
    if (v.follow) {
      const [fx, fy] = followTarget(s);
      v.camX = fx + 0.5;
      v.camY = fy + 0.5;
    }
    const z = v.zoom;
    const P = (x: number, y: number) => toScreen(v.proj, v, x, y); // continuous coord -> screen
    const C = (x: number, y: number) => P(x + 0.5, y + 0.5); // tile centre
    const { x0, x1, y0, y1 } = worldBounds(v.proj, v);
    const visible = (x: number, y: number) => x >= x0 && x <= x1 && y >= y0 && y <= y1;

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = "#0a0705";
    ctx.fillRect(0, 0, W, H);

    // Underlay: the client's own 1 px/tile facet picture (/api/facet), chunk by chunk.
    if (s.mainFacet && terrainOn.current && chunks.current && facet.current.chunk) {
      const c = facet.current.chunk;
      ctx.imageSmoothingEnabled = z < 1;
      for (const [cx, cy] of chunksInView(facet.current, { x0, x1, y0, y1 })) {
        const img = chunks.current.get(cx, cy);
        if (!img) continue;
        ctx.save();
        ctx.translate(...P(cx * c, cy * c));
        if (v.proj === "iso") ctx.rotate(Math.PI / 4); // same 45° clockwise as toScreen
        // +0.5 px hides hairline seams between neighbouring chunks
        ctx.drawImage(img, 0, 0, img.naturalWidth * z + 0.5, img.naturalHeight * z + 0.5);
        ctx.restore();
      }
    }

    if (z >= 10) {
      // top-down lines snap to the pixel grid; rotated lines can't
      const snap = (n: number) => (v.proj === "topdown" ? Math.round(n) + 0.5 : n);
      ctx.strokeStyle = "#1e150c";
      ctx.lineWidth = 1;
      ctx.beginPath();
      for (let x = x0; x <= x1; x++) {
        const [ax, ay] = P(x, y0);
        const [bx, by] = P(x, y1 + 1);
        ctx.moveTo(snap(ax), snap(ay));
        ctx.lineTo(snap(bx), snap(by));
      }
      for (let y = y0; y <= y1; y++) {
        const [ax, ay] = P(x0, y);
        const [bx, by] = P(x1 + 1, y);
        ctx.moveTo(snap(ax), snap(ay));
        ctx.lineTo(snap(bx), snap(by));
      }
      ctx.stroke();
    }

    // Underlay: walk memory (tiles shaded, edges faint, blocked red ticks; skipped at wide ocean zoom or while boating).
    if (z >= 2 && !s.boatOverlay) {
      ctx.fillStyle = "rgba(45, 212, 191, 0.14)";
      ctx.beginPath();
      for (const layer of s.layers) {
        for (const [x, y] of layer.tiles) {
          if (!visible(x, y)) continue;
          ctx.moveTo(...P(x, y));
          ctx.lineTo(...P(x + 1, y));
          ctx.lineTo(...P(x + 1, y + 1));
          ctx.lineTo(...P(x, y + 1));
          ctx.closePath();
        }
      }
      ctx.fill();
      ctx.strokeStyle = "rgba(45, 212, 191, 0.35)";
      ctx.lineWidth = Math.max(1, z / 16);
      ctx.beginPath();
      for (const layer of s.layers) {
        for (const [ax, ay, bx, by] of layer.edges) {
          if (!visible(ax, ay) && !visible(bx, by)) continue;
          ctx.moveTo(...C(ax, ay));
          ctx.lineTo(...C(bx, by));
        }
      }
      ctx.stroke();
      ctx.strokeStyle = "#ef4444";
      ctx.lineWidth = Math.max(1.5, z / 8);
      ctx.beginPath();
      for (const layer of s.layers) {
        for (const [x, y, d] of layer.blocked) {
          if (!visible(x, y)) continue;
          const [dx, dy] = DIR_DELTAS[d & 7] ?? [0, 0];
          ctx.moveTo(...C(x + dx * 0.2, y + dy * 0.2));
          ctx.lineTo(...C(x + dx * 0.5, y + dy * 0.5));
        }
      }
      ctx.stroke();
    }

    // Player houses: walls on the ground storey solid, foundation/steps/upper floors faint.
    for (const h of s.houses) {
      const tiles = footprint(h.id);
      if (!tiles) continue;
      for (const kind of ["floor", "wall"] as const) {
        ctx.fillStyle = kind === "wall" ? "rgba(217, 160, 102, 0.75)" : "rgba(217, 160, 102, 0.22)";
        ctx.beginPath();
        for (const [dx, dy, k] of tiles) {
          const x = h.x + dx;
          const y = h.y + dy;
          if (k !== kind || !visible(x, y)) continue;
          ctx.moveTo(...P(x, y));
          ctx.lineTo(...P(x + 1, y));
          ctx.lineTo(...P(x + 1, y + 1));
          ctx.lineTo(...P(x, y + 1));
          ctx.closePath();
        }
        ctx.fill();
      }
    }

    // Ships: own ship in teal/cyan hull + bow heading; NPC/other ships in coral/slate hull.
    for (const ship of s.ships) {
      const tiles = footprint(ship.id);
      const wallCol = ship.own ? "rgba(56, 189, 248, 0.85)" : "rgba(248, 113, 113, 0.75)";
      const deckCol = ship.own ? "rgba(14, 165, 233, 0.28)" : "rgba(248, 113, 113, 0.18)";
      if (tiles && z >= 1) {
        for (const kind of ["floor", "wall"] as const) {
          ctx.fillStyle = kind === "wall" ? wallCol : deckCol;
          ctx.beginPath();
          for (const [dx, dy, k] of tiles) {
            const x = ship.x + dx;
            const y = ship.y + dy;
            if (k !== kind || !visible(x, y)) continue;
            ctx.moveTo(...P(x, y));
            ctx.lineTo(...P(x + 1, y));
            ctx.lineTo(...P(x + 1, y + 1));
            ctx.lineTo(...P(x, y + 1));
            ctx.closePath();
          }
          ctx.fill();
        }
      } else if (visible(ship.x, ship.y)) {
        // At wide ocean zoom (or while multi.mul footprint loads), draw a clean ship chevron
        const [sx, sy] = C(ship.x, ship.y);
        const r = Math.max(5, z * 3);
        ctx.fillStyle = wallCol;
        ctx.beginPath();
        ctx.arc(sx, sy, r, 0, Math.PI * 2);
        ctx.fill();
      }
      if (visible(ship.x, ship.y)) {
        const [dx, dy] = DIR_DELTAS[ship.facing & 7] ?? [0, -1];
        const [sx, sy] = C(ship.x, ship.y);
        const [tx, ty] = C(ship.x + dx * 6, ship.y + dy * 6);
        const len = Math.hypot(tx - sx, ty - sy);
        if (len > 0) {
          const ux = (tx - sx) / len;
          const uy = (ty - sy) / len;
          const arrowLen = Math.max(10, Math.min(len, z * 5.5));
          const ax = sx + ux * arrowLen;
          const ay = sy + uy * arrowLen;
          ctx.strokeStyle = ship.own ? "#e0f2fe" : "#fecaca";
          ctx.lineWidth = Math.max(1.5, Math.min(3, z * 0.18));
          ctx.beginPath();
          ctx.moveTo(sx, sy);
          ctx.lineTo(ax, ay);
          ctx.stroke();
          ctx.fillStyle = ship.own ? "#e0f2fe" : "#fecaca";
          const head = Math.max(4, Math.min(8, z * 0.45));
          ctx.beginPath();
          ctx.moveTo(ax + ux * head, ay + uy * head);
          ctx.lineTo(ax - uy * head * 0.6, ay + ux * head * 0.6);
          ctx.lineTo(ax + uy * head * 0.6, ay - ux * head * 0.6);
          ctx.closePath();
          ctx.fill();
        }
        if (ship.own && z >= 6) {
          if (ship.holdPos) {
            const [hx, hy] = C(ship.holdPos[0], ship.holdPos[1]);
            const hr = Math.max(3, z * 0.25);
            ctx.fillStyle = "#fbbf24";
            ctx.fillRect(hx - hr, hy - hr, hr * 2, hr * 2);
          }
          if (ship.tillermanPos) {
            const [kx, ky] = C(ship.tillermanPos[0], ship.tillermanPos[1]);
            ctx.fillStyle = "#38bdf8";
            ctx.beginPath();
            ctx.arc(kx, ky, Math.max(2.5, z * 0.22), 0, Math.PI * 2);
            ctx.fill();
          }
        }
      }
    }

    // Field of Souls reaper heatmap: per cell, spawns or deaths per hour we watched it, drawn on every
    // instance of the island (one shared field frame); the spawn points as green rings.
    const rp = s.reapers;
    if (rp) {
      for (const [dx, dy] of rp.offsets) {
        for (const c of rp.cells) {
          const col = heatColor(c);
          const x = c.x + dx;
          const y = c.y + dy;
          if (!col || x + c.size - 1 < x0 || x > x1 || y + c.size - 1 < y0 || y > y1) continue;
          ctx.fillStyle = col;
          ctx.beginPath();
          ctx.moveTo(...P(x, y));
          ctx.lineTo(...P(x + c.size, y));
          ctx.lineTo(...P(x + c.size, y + c.size));
          ctx.lineTo(...P(x, y + c.size));
          ctx.closePath();
          ctx.fill();
        }
        ctx.strokeStyle = "#4ade80";
        ctx.lineWidth = Math.max(1.5, z / 10);
        for (const [sx, sy] of rp.spawns) {
          if (!visible(sx + dx, sy + dy)) continue;
          ctx.beginPath();
          ctx.arc(...C(sx + dx, sy + dy), Math.max(3, z * 0.35), 0, Math.PI * 2);
          ctx.stroke();
        }
      }
    }

    // The ocean's sectors: gold where past voyages found more Fishing Spots than on average, blue where fewer, a red
    // rim where a player ship came for us.
    if (s.sectors) {
      const n = s.sectors.size;
      const refX = s.truth ? s.truth[0] : v.camX;
      for (const [sx, sy, worth, , , hunted] of s.sectors.sectors) {
        const y = sy * n;
        for (const [a, b] of sectorSpans(n, sx, refX)) {
          if (b < x0 || a > x1 || y + n < y0 || y > y1) continue;
          ctx.beginPath();
          ctx.moveTo(...P(a, y));
          ctx.lineTo(...P(b, y));
          ctx.lineTo(...P(b, y + n));
          ctx.lineTo(...P(a, y + n));
          ctx.closePath();
          const col = sectorColor(worth);
          if (col) {
            ctx.fillStyle = col;
            ctx.fill();
          }
          if (hunted >= 0.2) {
            ctx.strokeStyle = "rgba(248, 113, 113, 0.7)";
            ctx.lineWidth = 2;
            ctx.stroke();
          }
        }
      }
    }

    // Lumber grove: the spot's area (its square, a forest spot's cells) and its trees by
    // harvest-memory state; trees past the edge faint and hollow, tree-named statics the runner
    // doesn't count as small squares.
    const g = s.grove;
    if (g?.spot) {
      const { center, radius: r, cells, cell } = g.spot.area;
      const [cx, cy] = center;
      ctx.beginPath();
      if (cells?.length && cell) {
        ctx.fillStyle = "rgba(250, 204, 21, 0.05)";
        for (const [gx, gy] of cells) {
          ctx.moveTo(...P(gx * cell, gy * cell));
          ctx.lineTo(...P(gx * cell + cell, gy * cell));
          ctx.lineTo(...P(gx * cell + cell, gy * cell + cell));
          ctx.lineTo(...P(gx * cell, gy * cell + cell));
          ctx.closePath();
        }
        ctx.fill();
        ctx.beginPath();
        for (const [x0, y0, x1, y1] of cellOutline(cells, cell)) {
          ctx.moveTo(...P(x0, y0));
          ctx.lineTo(...P(x1, y1));
        }
      } else {
        ctx.moveTo(...P(cx - r, cy - r));
        ctx.lineTo(...P(cx + r + 1, cy - r));
        ctx.lineTo(...P(cx + r + 1, cy + r + 1));
        ctx.lineTo(...P(cx - r, cy + r + 1));
        ctx.closePath();
        ctx.fillStyle = "rgba(250, 204, 21, 0.05)";
        ctx.fill();
      }
      ctx.setLineDash([8, 5]);
      ctx.strokeStyle = "#facc15";
      ctx.lineWidth = 2;
      ctx.stroke();
      ctx.setLineDash([]);
      const sq = Math.max(2, z * 0.3);
      ctx.lineWidth = 1;
      for (const t of g.trees ?? []) {
        if (t.kind !== "excluded" || !visible(t.x, t.y)) continue;
        const [tx, ty] = C(t.x, t.y);
        ctx.globalAlpha = t.inside ? 0.8 : 0.4;
        ctx.strokeStyle = "#cbd5e1";
        ctx.strokeRect(tx - sq / 2, ty - sq / 2, sq, sq);
      }
      const tr = Math.max(2, z * 0.3);
      for (const t of g.trees ?? []) {
        if (t.kind !== "tree" || !visible(t.x, t.y)) continue;
        const [tx, ty] = C(t.x, t.y);
        const col = TREE_COLORS[t.state ?? "ready"];
        ctx.beginPath();
        ctx.arc(tx, ty, tr, 0, Math.PI * 2);
        if (t.inside) {
          ctx.globalAlpha = 1;
          ctx.fillStyle = col;
          ctx.fill();
          ctx.lineWidth = 1;
          ctx.strokeStyle = "#0a0705";
          ctx.stroke();
        } else {
          ctx.globalAlpha = 0.5;
          ctx.lineWidth = Math.max(1, z / 16);
          ctx.strokeStyle = col;
          ctx.stroke();
        }
        if (t.state === "not_tree") {
          ctx.strokeStyle = "#e5e7eb";
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.moveTo(tx - tr, ty - tr);
          ctx.lineTo(tx + tr, ty + tr);
          ctx.moveTo(tx + tr, ty - tr);
          ctx.lineTo(tx - tr, ty + tr);
          ctx.stroke();
        }
      }
      ctx.globalAlpha = 1;
    }

    // Mining ore: the spot's area (its square, an ore field's cells), the ore blocks its stands reach by mine_blocks
    // state, the stands (greener: more blocks with ore; grey: none), rings on the stands dug at within the window, and
    // the forge.
    const o = s.ore;
    if (o?.spot) {
      const quad = (x: number, y: number, w: number) => {
        ctx.moveTo(...P(x, y));
        ctx.lineTo(...P(x + w, y));
        ctx.lineTo(...P(x + w, y + w));
        ctx.lineTo(...P(x, y + w));
        ctx.closePath();
      };
      const { center, radius: r, cells, cell } = o.spot.area;
      const b = o.block ?? 8;
      ctx.lineWidth = 1;
      for (const k of o.blocks ?? []) {
        const bx = k.bx * b;
        const by = k.by * b;
        if (bx + b - 1 < x0 || bx > x1 || by + b - 1 < y0 || by > y1) continue;
        const col = BLOCK_COLORS[k.state];
        ctx.beginPath();
        quad(bx, by, b);
        ctx.fillStyle = col.fill;
        ctx.fill();
        ctx.strokeStyle = col.edge;
        ctx.stroke();
      }
      ctx.beginPath();
      if (cells?.length && cell) {
        for (const [sx0, sy0, sx1, sy1] of cellOutline(cells, cell)) {
          ctx.moveTo(...P(sx0, sy0));
          ctx.lineTo(...P(sx1, sy1));
        }
      } else {
        quad(center[0] - r, center[1] - r, 2 * r + 1);
      }
      ctx.setLineDash([8, 5]);
      ctx.strokeStyle = "#818cf8";
      ctx.lineWidth = 2;
      ctx.stroke();
      ctx.setLineDash([]);
      const sr = Math.max(1, z * 0.12);
      for (const [sx, sy, , ready] of o.stands ?? []) {
        if (!visible(sx, sy)) continue;
        const [tx, ty] = C(sx, sy);
        ctx.fillStyle = ready ? `rgba(74, 222, 128, ${0.35 + 0.16 * Math.min(ready, 4)})` : "rgba(148, 163, 184, 0.4)";
        ctx.fillRect(tx - sr, ty - sr, 2 * sr, 2 * sr);
      }
      ctx.lineWidth = Math.max(1.5, z / 12);
      for (const d of o.dug ?? []) {
        if (!visible(d.x, d.y)) continue;
        ctx.strokeStyle = d.end === "nothing_near" ? "#f97316" : d.end === "no_harvest" ? "#9ca3af" : "#f8fafc";
        ctx.beginPath();
        ctx.arc(...C(d.x, d.y), Math.max(3, z * 0.4), 0, Math.PI * 2);
        ctx.stroke();
      }
      const f = o.spot.forge;
      if (f && visible(f.x, f.y)) {
        const [fx, fy] = C(f.x, f.y);
        const fr = Math.max(5, z * 0.5);
        ctx.beginPath();
        ctx.moveTo(fx, fy - fr);
        ctx.lineTo(fx + fr, fy);
        ctx.lineTo(fx, fy + fr);
        ctx.lineTo(fx - fr, fy);
        ctx.closePath();
        ctx.fillStyle = "#ef4444";
        ctx.fill();
        ctx.lineWidth = 1.5;
        ctx.strokeStyle = "#0a0705";
        ctx.stroke();
      }
    }

    // Walk-step trail (ev === "step"; hidden while boating so deck steps don't leave walk paths in the ocean).
    if (s.trail.length > 1 && !s.boatOverlay) {
      ctx.lineWidth = Math.max(1.5, Math.min(3, z / 10));
      for (let i = 1; i < s.trail.length; i++) {
        const a = s.trail[i - 1]!;
        const b = s.trail[i]!;
        if (Math.max(Math.abs(b[0] - a[0]), Math.abs(b[1] - a[1])) > OCEAN_WRAP_JUMP) continue;
        ctx.strokeStyle = `rgba(251, 191, 36, ${0.15 + (0.75 * i) / s.trail.length})`;
        ctx.beginPath();
        ctx.moveTo(...C(a[0], a[1]));
        ctx.lineTo(...C(b[0], b[1]));
        ctx.stroke();
      }
    }

    // Ground items (hidden at wide ocean zoom < 2 px/tile to keep ocean radar clean).
    if (z >= 2) {
      ctx.fillStyle = "#8b949e";
      const ir = Math.max(1.5, z * 0.14);
      for (const it of s.items) {
        if (!visible(it.x, it.y)) continue;
        ctx.beginPath();
        ctx.arc(...C(it.x, it.y), ir, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    const label = (text: string, x: number, y: number, color = "#e5e7eb") => {
      ctx.font = "11px ui-sans-serif, system-ui, sans-serif";
      ctx.lineWidth = 3;
      ctx.strokeStyle = "rgba(10, 7, 5, 0.9)";
      ctx.strokeText(text, x, y);
      ctx.fillStyle = color;
      ctx.fillText(text, x, y);
    };

    // Draw a world-space circle or arc via screen projection (works identically in topdown and iso).
    const traceWorldArc = (cx: number, cy: number, radius: number, a0: number, a1: number, segs: number) => {
      ctx.beginPath();
      for (let i = 0; i <= segs; i++) {
        const a = a0 + ((a1 - a0) * i) / segs;
        const [sx, sy] = C(cx + Math.cos(a) * radius, cy + Math.sin(a) * radius);
        if (i === 0) ctx.moveTo(sx, sy);
        else ctx.lineTo(sx, sy);
      }
    };

    // Edge-clamped directional indicator when an important target (tracked spot or player ship) is off-screen.
    const drawOffscreenChevron = (wx: number, wy: number, text: string, color: string) => {
      const [sx, sy] = C(wx, wy);
      const pad = 28;
      if (sx >= pad && sx <= W - pad && sy >= pad && sy <= H - pad) return;
      const cx0 = W / 2;
      const cy0 = H / 2;
      const dx = sx - cx0;
      const dy = sy - cy0;
      const len = Math.hypot(dx, dy);
      if (len < 1) return;
      const ux = dx / len;
      const uy = dy / len;
      const tx = ux !== 0 ? ((ux > 0 ? W - pad : pad) - cx0) / ux : Infinity;
      const ty = uy !== 0 ? ((uy > 0 ? H - pad : pad) - cy0) / uy : Infinity;
      const t = Math.min(Math.abs(tx), Math.abs(ty));
      const ex = cx0 + ux * t;
      const ey = cy0 + uy * t;
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.moveTo(ex + ux * 8, ey + uy * 8);
      ctx.lineTo(ex - ux * 4 - uy * 5, ey - uy * 4 + ux * 5);
      ctx.lineTo(ex - ux * 4 + uy * 5, ey - uy * 4 - ux * 5);
      ctx.closePath();
      ctx.fill();
      const alignRight = ex > W * 0.65;
      const tw = ctx.measureText(text).width;
      label(text, alignRight ? ex - tw - 10 : ex + 10, ey + 4, color);
    };

    // Boating overlay: in-view Fishing Spots, active 3x3 nets, and Spyglass continuous-tracking radar.
    if (s.boatOverlay) {
      // Active 3x3 fishing net in water
      if (s.fishing.netTiles.length > 0) {
        ctx.fillStyle = "rgba(34, 211, 238, 0.25)";
        ctx.strokeStyle = "#22d3ee";
        ctx.lineWidth = Math.max(1.2, z * 0.1);
        ctx.beginPath();
        for (const [nx, ny] of s.fishing.netTiles) {
          if (!visible(nx, ny)) continue;
          ctx.moveTo(...P(nx, ny));
          ctx.lineTo(...P(nx + 1, ny));
          ctx.lineTo(...P(nx + 1, ny + 1));
          ctx.lineTo(...P(nx, ny + 1));
          ctx.closePath();
        }
        ctx.fill();
        ctx.stroke();
      }

      // In-view Fishing Spot clusters + 12-tile cast range ring
      for (const sp of s.fishing.spots) {
        if (z >= 1.5) {
          traceWorldArc(sp.x, sp.y, FISHING_CAST_RANGE, 0, Math.PI * 2, 48);
          ctx.setLineDash([5, 4]);
          ctx.strokeStyle = "rgba(56, 189, 248, 0.4)";
          ctx.lineWidth = 1.25;
          ctx.stroke();
          ctx.setLineDash([]);
        }
        if (visible(sp.x, sp.y)) {
          const [fx, fy] = C(sp.x, sp.y);
          const fr = Math.max(5.5, Math.min(12, z * 0.55));
          ctx.beginPath();
          ctx.moveTo(fx, fy - fr);
          ctx.lineTo(fx + fr, fy);
          ctx.lineTo(fx, fy + fr);
          ctx.lineTo(fx - fr, fy);
          ctx.closePath();
          ctx.fillStyle = "rgba(56, 189, 248, 0.85)";
          ctx.fill();
          ctx.lineWidth = 1.5;
          ctx.strokeStyle = "#0a0705";
          ctx.stroke();
          const trackedHere = s.tracking && Math.max(Math.abs(s.tracking.x - sp.x), Math.abs(s.tracking.y - sp.y)) <= 5;
          if (!trackedHere) label("Fishing Spot", fx + fr + 4, fy + 4, "#7dd3fc");
        }
      }

      // A radar contact's marker by kind: diamond, double ring, circle or triangle. -> how far right its label starts
      const contactMarker = (kind: SpyglassKind, mx: number, my: number, hollow = false): number => {
        const col = SPYGLASS_COLORS[kind];
        const danger = kind === "player_unknown" || kind === "player_infamous" || kind === "boss";
        const mr = danger ? 6.5 : 5;
        ctx.beginPath();
        if (kind === "fishing_spot") {
          ctx.moveTo(mx, my - mr);
          ctx.lineTo(mx + mr, my);
          ctx.lineTo(mx, my + mr);
          ctx.lineTo(mx - mr, my);
          ctx.closePath();
        } else if (kind === "npc_ship") {
          ctx.moveTo(mx, my - mr);
          ctx.lineTo(mx + mr * 0.9, my + mr * 0.8);
          ctx.lineTo(mx - mr * 0.9, my + mr * 0.8);
          ctx.closePath();
        } else {
          ctx.arc(mx, my, mr, 0, Math.PI * 2);
        }
        if (!hollow) {
          ctx.fillStyle = col.fill;
          ctx.fill();
        }
        ctx.strokeStyle = col.stroke;
        ctx.lineWidth = kind === "fishing_spot" ? 1.75 : kind === "npc_ship" ? 1.5 : 2;
        ctx.stroke();
        if (kind === "player_unknown" || kind === "player_infamous" || kind === "player_friendly") {
          ctx.beginPath();
          ctx.arc(mx, my, mr + 4, 0, Math.PI * 2);
          ctx.lineWidth = 1.25;
          ctx.stroke();
          return mr + 7;
        }
        return mr + (kind === "boss" ? 5 : 4);
      };
      const contactCaption = (kind: SpyglassKind, shortName: string) =>
        kind === "fishing_spot" ? "Spot" : kind === "npc_ship" ? shortName : `${SPYGLASS_COLORS[kind].tag}: ${shortName}`;
      const priority = (k: SpyglassKind) =>
        k === "player_infamous" ? 4 : k === "player_unknown" || k === "boss" ? 3 : k === "fishing_spot" || k === "player_friendly" ? 2 : 1;
      const pendingLabels: Array<{ text: string; x: number; y: number; color: string; prio: number; alpha: number }> = [];

      // Spyglass continuous-tracking radar: search-radius rings + 45-degree contact arcs
      const spy = s.shipHud?.spyglass;
      const beliefOf = spy ? matchTracks(spy.hits, s.tracks) : [];
      const origin = spy?.scanOrigin ?? (s.truth ? { x: s.truth[0], y: s.truth[1], z: -2, t: null } : null);
      if (spy && origin) {
        ctx.save();
        if (spy.stale) ctx.globalAlpha = 0.5;
        if (spy.otherRadius) {
          traceWorldArc(origin.x, origin.y, spy.otherRadius, 0, Math.PI * 2, 96);
          ctx.setLineDash([8, 6]);
          ctx.strokeStyle = "rgba(56, 189, 248, 0.35)";
          ctx.lineWidth = 1.25;
          ctx.stroke();
          ctx.setLineDash([]);
        }
        if (spy.playerRadius) {
          traceWorldArc(origin.x, origin.y, spy.playerRadius, 0, Math.PI * 2, 72);
          ctx.setLineDash([6, 4]);
          ctx.strokeStyle = "rgba(249, 115, 22, 0.5)";
          ctx.lineWidth = 1.5;
          ctx.stroke();
          ctx.setLineDash([]);
        }

        // Only the contacts the belief has no track for; the rest are drawn below.
        const halfSector = Math.PI / 8; // 22.5 deg each side of 8-way compass ray (45 deg sector)
        const orderedHits = spy.hits
          .filter((_, i) => !beliefOf[i])
          .sort((a, b) => priority(a.kind) - priority(b.kind) || b.distance - a.distance);

        for (const hit of orderedHits) {
          if (hit.estX === null || hit.estY === null) continue;
          if (radarHitMatchesExact(hit, origin, s.tracking, s.ships)) continue;
          const col = SPYGLASS_COLORS[hit.kind];
          const isDanger = hit.kind === "player_unknown" || hit.kind === "player_infamous" || hit.kind === "boss";

          // 45-degree uncertainty arc at exact spyglass distance around scan origin
          traceWorldArc(origin.x, origin.y, hit.distance, hit.angleRad - halfSector, hit.angleRad + halfSector, 20);
          ctx.strokeStyle = col.stroke;
          ctx.lineWidth = isDanger ? 2.5 : 1.75;
          ctx.setLineDash(isDanger ? [] : [5, 3]);
          ctx.stroke();
          ctx.setLineDash([]);

          const [mx, my] = C(hit.estX, hit.estY);
          const onView = mx >= -20 && mx <= W + 20 && my >= -20 && my <= H + 20;
          if (onView) {
            const off = contactMarker(hit.kind, mx, my);
            if (hit.kind !== "npc_ship" || z >= 1.2 || hit.distance <= 90) {
              pendingLabels.push({
                text: `${contactCaption(hit.kind, hit.shortName)} ${hit.distance}t`,
                x: mx + off,
                y: my + 4,
                color: col.text,
                prio: priority(hit.kind),
                alpha: ctx.globalAlpha,
              });
            }
          } else if (isDanger) {
            drawOffscreenChevron(hit.estX, hit.estY, `${col.tag} ${hit.distance}t`, col.stroke);
          }
        }
        ctx.restore();
      }

      // The ocean belief's contacts: where each may be (its cloud), its likeliest place, its course, the NPC ships'
      // reach. A ship in view is drawn from its multi, so it gets its ring only.
      if (s.tracks.length > 0) {
        ctx.save();
        const refX = s.truth ? s.truth[0] : v.camX;
        const exactSpots = s.tracking && /fishing spot/i.test(s.tracking.text) ? [...s.fishing.spots, s.tracking] : s.fishing.spots;
        const shown = s.tracks
          .filter((t) => t.spread <= BELIEF_LOST_TILES && !spotShownExactly(t, exactSpots))
          .sort((a, b) => priority(a.kind) - priority(b.kind) || b.distance - a.distance);
        for (const t of shown) {
          const col = SPYGLASS_COLORS[t.kind];
          const isDanger = t.kind === "player_unknown" || t.kind === "player_infamous" || t.kind === "boss";
          // unseen for some searches: remembered, and dimmer
          const alpha = t.age_s <= 15 ? 1 : 0.55;
          const px = seamX(t.pos[0], refX);
          const py = t.pos[1];
          ctx.globalAlpha = alpha;
          const reach = t.tier === "hostile_npc" ? HOSTILE_RING_TILES : t.tier === "passive_npc" ? PASSIVE_RING_TILES : 0;
          // a ring round a ship whose place is less certain than the ring is wide would mislead
          if (reach > 0 && t.spread <= reach) {
            traceWorldArc(px, py, reach, 0, Math.PI * 2, 48);
            ctx.strokeStyle = t.tier === "hostile_npc" ? "#ff7f6e" : "#94a3b8";
            ctx.lineWidth = 1;
            ctx.stroke();
          }
          const infamy = infamyText(t);
          const caption = `${contactCaption(t.kind, shortenSpyglassName(t.name, t.kind))} ${t.distance}t${infamy ? ` · ${infamy}` : ""}`;
          if (t.in_view) {
            // its hull is drawn already; a player's still gets its caption
            if (infamy !== null) {
              const [lx, ly] = C(px, py);
              pendingLabels.push({ text: caption, x: lx + 12, y: ly + 4, color: col.text, prio: priority(t.kind), alpha });
            }
            continue;
          }

          ctx.fillStyle = col.stroke;
          ctx.globalAlpha = alpha * 0.45;
          const dr = Math.max(1.75, Math.min(3, z * 0.5));
          for (const [x, y] of t.cloud) {
            const [sx, sy] = C(seamX(x, refX), y);
            ctx.beginPath();
            ctx.arc(sx, sy, dr, 0, Math.PI * 2);
            ctx.fill();
          }
          if (t.spread > BELIEF_PINNED_TILES) {
            // the wider the cloud, the fainter its ring
            ctx.globalAlpha = alpha * Math.max(0.12, 0.5 - t.spread / 150);
            traceWorldArc(px, py, t.spread, 0, Math.PI * 2, 48);
            ctx.strokeStyle = col.stroke;
            ctx.lineWidth = 1.25;
            ctx.stroke();
          }
          ctx.globalAlpha = alpha;

          const [mx, my] = C(px, py);
          const heading = trackHeading(t);
          if (heading) {
            const [hx, hy] = C(px + heading[0] - t.pos[0], heading[1]);
            const a = Math.atan2(hy - my, hx - mx);
            ctx.strokeStyle = col.stroke;
            ctx.lineWidth = 1.75;
            ctx.beginPath();
            ctx.moveTo(mx, my);
            ctx.lineTo(hx, hy);
            ctx.moveTo(hx - 7 * Math.cos(a - 0.45), hy - 7 * Math.sin(a - 0.45));
            ctx.lineTo(hx, hy);
            ctx.lineTo(hx - 7 * Math.cos(a + 0.45), hy - 7 * Math.sin(a + 0.45));
            ctx.stroke();
          }
          if (mx >= -20 && mx <= W + 20 && my >= -20 && my <= H + 20) {
            const off = contactMarker(t.kind, mx, my, t.kind === "fishing_spot" && t.spread > BELIEF_PINNED_TILES);
            if (t.kind !== "npc_ship" || z >= 1.2 || t.distance <= 90) {
              pendingLabels.push({
                text: caption,
                x: mx + off,
                y: my + 4,
                color: col.text,
                prio: priority(t.kind),
                alpha,
              });
            }
          } else if (isDanger) {
            drawOffscreenChevron(px, py, `${col.tag} ${t.distance}t${infamy ? ` · ${infamy}` : ""}`, col.stroke);
          }
        }
        ctx.restore();
      }

      // Place Spyglass contact labels highest-priority first, stacking vertically to avoid overlap.
      if (pendingLabels.length > 0) {
        ctx.save();
        const radarPlaced: Array<[number, number, number, number]> = [];
        ctx.font = "11px ui-sans-serif, system-ui, sans-serif";
        for (const pl of pendingLabels.sort((a, b) => b.prio - a.prio)) {
          const tw = ctx.measureText(pl.text).width;
          for (const dy of [0, -14, 14, -28, 28, -42, 42]) {
            const ly = pl.y + dy;
            const free = radarPlaced.every(([x, y, pw, ph]) => pl.x + tw < x || pl.x > x + pw || ly < y || ly - 11 > y + ph);
            if (free || (pl.prio >= 3 && dy === 42)) {
              radarPlaced.push([pl.x, ly - 11, tw, 13]);
              ctx.globalAlpha = pl.alpha;
              label(pl.text, pl.x, ly, pl.color);
              break;
            }
          }
        }
        ctx.restore();
      }

      // Friendly dockmasters (owned / allied / public): always shown across ocean zoom levels, clickable to track.
      if (s.mainFacet && s.dockmasters.length > 0) {
        const hoveredDock = hitTestDockmaster(s, v);
        const dockPlaced: Array<[number, number, number, number]> = [];
        ctx.font = "11px ui-sans-serif, system-ui, sans-serif";
        const kindRank = (d: Dockmaster) =>
          s.trackedDock?.id === d.id ? 0 : hoveredDock?.id === d.id ? 1 : d.kind === "owned" ? 2 : d.kind === "allied" ? 3 : 4;
        const orderedDocks = [...s.dockmasters].sort((a, b) => kindRank(a) - kindRank(b));
        for (const dm of orderedDocks) {
          if (!visible(dm.x, dm.y)) continue;
          const col = DOCKMASTER_COLORS[dm.kind];
          const [dx, dy] = C(dm.x, dm.y);
          const isTracked = s.trackedDock?.id === dm.id;
          const isHovered = hoveredDock?.id === dm.id;
          const dr = isTracked || isHovered ? 7 : dm.kind === "public" ? 5.5 : 6.5;

          ctx.beginPath();
          ctx.arc(dx, dy, dr, 0, Math.PI * 2);
          ctx.fillStyle = col.fill;
          ctx.fill();
          ctx.lineWidth = isTracked || isHovered ? 2.25 : 1.75;
          ctx.strokeStyle = col.stroke;
          ctx.stroke();

          // Anchor glyph inside the marker: vertical shank + top crossbar + lower fluke arc
          ctx.lineWidth = 1.25;
          ctx.strokeStyle = col.text;
          ctx.beginPath();
          ctx.moveTo(dx, dy - dr * 0.55);
          ctx.lineTo(dx, dy + dr * 0.55);
          ctx.moveTo(dx - dr * 0.4, dy - dr * 0.2);
          ctx.lineTo(dx + dr * 0.4, dy - dr * 0.2);
          ctx.stroke();
          ctx.beginPath();
          ctx.arc(dx, dy + dr * 0.08, dr * 0.45, Math.PI * 0.2, Math.PI * 0.8);
          ctx.stroke();

          if (isHovered && !isTracked) {
            ctx.beginPath();
            ctx.arc(dx, dy, dr + 3.5, 0, Math.PI * 2);
            ctx.strokeStyle = col.text;
            ctx.lineWidth = 1.25;
            ctx.stroke();
          }

          // Label: always for tracked/hovered/owned/allied; for public when readable or uncrowded
          if (!isTracked && (isHovered || dm.kind !== "public" || z >= 1.1)) {
            const tw = ctx.measureText(dm.name).width;
            const lx = dx + dr + 4;
            for (const oy of [4, -10, 16]) {
              const ly = dy + oy;
              const free = dockPlaced.every(([x, y, pw, ph]) => lx + tw < x || lx > x + pw || ly < y || ly - 11 > y + ph);
              if (free || isHovered) {
                dockPlaced.push([lx, ly - 11, tw, 13]);
                label(dm.name, lx, ly, col.text);
                break;
              }
            }
          }
        }
      }

      // Click-pinned friendly dockmaster tracking line + crosshair / off-screen chevron.
      if (s.trackedDock) {
        const dm = s.trackedDock;
        const col = DOCKMASTER_COLORS[dm.kind];
        const [tx, ty] = C(dm.x, dm.y);
        const distInfo = s.truth ? oceanDistance(s.truth, [dm.x, dm.y]) : null;
        const wrapped = Boolean(s.truth && Math.abs(dm.x - s.truth[0]) > OCEAN_WRAP_THRESHOLD);
        const caption = `${dm.name}${distInfo ? ` ${distInfo.tiles}t` : ""}${wrapped ? " (wrap)" : ""}`;
        if (s.truth && !wrapped) {
          ctx.setLineDash([7, 4]);
          ctx.strokeStyle = col.stroke;
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.moveTo(...C(s.truth[0], s.truth[1]));
          ctx.lineTo(tx, ty);
          ctx.stroke();
          ctx.setLineDash([]);
        }
        if (visible(dm.x, dm.y)) {
          const pr = Math.max(9, Math.min(15, z * 0.7));
          ctx.strokeStyle = col.stroke;
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.arc(tx, ty, pr, 0, Math.PI * 2);
          ctx.moveTo(tx - pr * 1.4, ty);
          ctx.lineTo(tx + pr * 1.4, ty);
          ctx.moveTo(tx, ty - pr * 1.4);
          ctx.lineTo(tx, ty + pr * 1.4);
          ctx.stroke();
          ctx.font = "11px ui-sans-serif, system-ui, sans-serif";
          const tw = ctx.measureText(caption).width;
          const lx = tx + pr + 5 + tw > W - 6 ? tx - pr - 5 - tw : tx + pr + 5;
          label(caption, lx, ty - pr * 0.5, col.text);
        } else {
          drawOffscreenChevron(dm.x, dm.y, caption, col.stroke);
        }
      }
    }

    // Active quest / Spyglass tracking arrow (0xFF sub 0x1A): exact world destination.
    if (s.tracking) {
      const tr = s.tracking;
      const [tx, ty] = C(tr.x, tr.y);
      const distInfo = s.truth ? oceanDistance(s.truth, [tr.x, tr.y]) : null;
      const wrapped = Boolean(s.truth && Math.abs(tr.x - s.truth[0]) > OCEAN_WRAP_THRESHOLD);
      const caption = `${tr.text.replace(/^\[Spyglass\]\s*/i, "")}${distInfo ? ` ${distInfo.tiles}t` : ""}${wrapped ? " (wrap)" : ""}`;
      if (s.truth && !wrapped) {
        ctx.setLineDash([7, 4]);
        ctx.strokeStyle = "rgba(56, 189, 248, 0.85)";
        ctx.lineWidth = 1.75;
        ctx.beginPath();
        ctx.moveTo(...C(s.truth[0], s.truth[1]));
        ctx.lineTo(tx, ty);
        ctx.stroke();
        ctx.setLineDash([]);
      }
      if (visible(tr.x, tr.y)) {
        const pr = Math.max(7, Math.min(14, z * 0.65));
        ctx.strokeStyle = "#38bdf8";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(tx, ty, pr, 0, Math.PI * 2);
        ctx.moveTo(tx - pr * 1.4, ty);
        ctx.lineTo(tx + pr * 1.4, ty);
        ctx.moveTo(tx, ty - pr * 1.4);
        ctx.lineTo(tx, ty + pr * 1.4);
        ctx.stroke();
        label(caption, tx + pr + 5, ty - pr * 0.6, "#bae6fd");
      } else {
        drawOffscreenChevron(tr.x, tr.y, caption, "#38bdf8");
      }
    }

    // Hunting Grounds (§2.22): the bands' mean points, the recommended zone, the line beyond which the run
    // home no longer fits, the warden, and our shooting distance (inside the range, outside the nervous radius).
    const hg = s.grounds;
    if (hg) {
      const [rx0, ry0, rx1, ry1] = hg.region;
      const rect = (ax: number, ay: number, bx: number, by: number) => {
        ctx.moveTo(...P(ax, ay));
        ctx.lineTo(...P(bx + 1, ay));
        ctx.lineTo(...P(bx + 1, by + 1));
        ctx.lineTo(...P(ax, by + 1));
        ctx.closePath();
      };
      ctx.lineWidth = 1;
      ctx.strokeStyle = "rgba(232, 220, 192, 0.25)";
      ctx.beginPath();
      for (const b of hg.bands) {
        if (b.y[0] <= ry0) continue;
        ctx.moveTo(...P(rx0, b.y[0]));
        ctx.lineTo(...P(rx1 + 1, b.y[0]));
      }
      ctx.stroke();
      for (const b of hg.bands) {
        const ly = Math.max(b.y[0], ry0) + 3;
        if (ly < y0 || ly > y1) continue;
        const [sx, sy] = P(Math.max(rx0, x0), ly);
        label(`~${b.points} pts a buck`, Math.max(sx, 0) + 6, sy, "#c4b292");
      }
      const zone = hg.plan?.zone;
      if (zone) {
        ctx.beginPath();
        rect(rx0, zone[0], rx1, zone[1]);
        ctx.fillStyle = "rgba(34, 197, 94, 0.08)";
        ctx.fill();
        ctx.setLineDash([8, 5]);
        ctx.strokeStyle = "#22c55e";
        ctx.lineWidth = 2;
        ctx.stroke();
        ctx.setLineDash([]);
      }
      const [lx, ly] = hg.lodge;
      const r = hg.no_return_r;
      if (r < Math.max(lx - rx0, rx1 - lx, ry1 - ly)) {
        ctx.beginPath();
        rect(Math.max(rx0, lx - r), Math.max(ry0, ly - r), Math.min(rx1, lx + r), Math.min(ry1, ly + r));
        ctx.setLineDash([6, 4]);
        ctx.strokeStyle = "#ef4444";
        ctx.lineWidth = 2;
        ctx.stroke();
        ctx.setLineDash([]);
        if (ly + r <= ry1 && visible(lx, ly + r)) label("too far to get back in time", ...P(lx + 1, ly + r + 2.5), "#fca5a5");
      }
      if (visible(lx, ly)) {
        const [wx, wy] = C(lx, ly);
        const wr = Math.max(5, z * 0.5);
        ctx.beginPath();
        ctx.moveTo(wx, wy - wr);
        ctx.lineTo(wx + wr, wy);
        ctx.lineTo(wx, wy + wr);
        ctx.lineTo(wx - wr, wy);
        ctx.closePath();
        ctx.fillStyle = "#f5d77a";
        ctx.fill();
        label("warden", wx + wr + 3, wy + 4, "#f5d77a");
      }
      if (s.truth && hg.plan?.min_points != null) {
        const [tx, ty] = s.truth;
        const [near, far] = hg.weapon.shoot_from;
        ctx.beginPath();
        rect(tx - far, ty - far, tx + far, ty + far);
        ctx.setLineDash([4, 4]);
        ctx.strokeStyle = "rgba(34, 211, 238, 0.7)";
        ctx.lineWidth = 1.5;
        ctx.stroke();
        ctx.beginPath();
        rect(tx - near + 1, ty - near + 1, tx + near - 1, ty + near - 1);
        ctx.strokeStyle = "rgba(245, 158, 11, 0.45)";
        ctx.stroke();
        ctx.setLineDash([]);
      }
    }

    // Mobiles: dots first, then captions placed without overlapping each other
    // (selected and hovered first; a caption with no free slot shows on hover).
    const mr = Math.max(3.5, z * 0.34);
    const hoveredDock = hitTestDockmaster(s, v);
    canvas.style.cursor = hoveredDock ? "pointer" : "";
    const hovered = hoveredDock ? null : hitTest(s, v, footprint);
    const onScreen = s.mobiles.filter((m) => visible(m.x, m.y));
    for (const m of onScreen) {
      ctx.beginPath();
      ctx.arc(...C(m.x, m.y), mr, 0, Math.PI * 2);
      if (m.stale) {
        ctx.globalAlpha = 0.55;
        ctx.lineWidth = 1.5;
        ctx.strokeStyle = m.color;
        ctx.stroke();
        ctx.globalAlpha = 1;
        continue;
      }
      ctx.fillStyle = m.color;
      ctx.fill();
      ctx.lineWidth = 1;
      ctx.strokeStyle = "#0a0705";
      ctx.stroke();
      // healthbar under the dot: always when hurt, at readable zoom when full
      if (m.hp !== null && (m.hp < 1 || z >= 8)) healthbar(ctx, ...C(m.x, m.y), mr, m.hp);
    }
    // Hunting Grounds bucks: a ring in the verdict's colour (shoot / wait / skip) and the points and mood
    // under the dot; dashed when the wind carries our scent to it.
    if (hg) {
      for (const b of hg.bucks) {
        if (!visible(b.x, b.y)) continue;
        const [bx, by] = C(b.x, b.y);
        ctx.strokeStyle = VERDICT_COLORS[b.verdict];
        ctx.lineWidth = b.verdict === "shoot" ? 3 : 2;
        if (b.downwind) ctx.setLineDash([3, 2]);
        ctx.beginPath();
        ctx.arc(bx, by, mr * 1.9, 0, Math.PI * 2);
        ctx.stroke();
        ctx.setLineDash([]);
        if (z >= 4) label(buckCaption(b), bx - mr, by + mr * 1.9 + 12, VERDICT_COLORS[b.verdict]);
      }
    }
    const rank = (m: MobileDot) => (m.serial === s.selected ? 0 : m.serial === hovered ? 1 : 2);
    const placed: Array<[number, number, number, number]> = [];
    ctx.font = "11px ui-sans-serif, system-ui, sans-serif";
    for (const m of [...onScreen].sort((a, b) => rank(a) - rank(b))) {
      const pinned = rank(m) < 2;
      if (z < 6 && !pinned) continue;
      const [mx, my] = C(m.x, m.y);
      const lx = mx + mr + 3;
      const w = ctx.measureText(m.caption).width;
      for (const dy of [4, -8, 16, -20, 28]) {
        const ly = my + dy;
        const free = placed.every(([x, y, pw, ph]) => lx + w < x || lx > x + pw || ly < y || ly - 11 > y + ph);
        if (free || (pinned && dy === 4)) {
          placed.push([lx, ly - 11, w, 13]);
          label(m.caption, lx, ly);
          break;
        }
      }
    }

    // Ghost: the world model's (dead-reckoned) position when it diverges.
    if (s.ghost && s.truth) {
      const [gx, gy] = C(s.ghost[0], s.ghost[1]);
      ctx.setLineDash([4, 3]);
      ctx.strokeStyle = "#f59e0b";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(gx, gy);
      ctx.lineTo(...C(s.truth[0], s.truth[1]));
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(gx, gy, Math.max(4, z * 0.4), 0, Math.PI * 2);
      ctx.stroke();
      label("world model", gx + Math.max(4, z * 0.4) + 3, gy + 4, "#f59e0b");
    }

    // Self at the true position with a facing arrow.
    if (s.truth) {
      const [px, py] = C(s.truth[0], s.truth[1]);
      const r = Math.max(4.5, z * 0.4);
      if (s.facing !== null) {
        const [dx, dy] = DIR_DELTAS[s.facing] ?? [0, -1];
        const [tx, ty] = C(s.truth[0] + dx, s.truth[1] + dy); // facing direction on screen
        const len = Math.hypot(tx - px, ty - py);
        const ux = (tx - px) / len;
        const uy = (ty - py) / len;
        const tip = r + Math.max(6, z * 0.55);
        ctx.fillStyle = "#22d3ee";
        ctx.beginPath();
        ctx.moveTo(px + ux * tip, py + uy * tip);
        ctx.lineTo(px + ux * r * 0.6 - uy * r * 0.8, py + uy * r * 0.6 + ux * r * 0.8);
        ctx.lineTo(px + ux * r * 0.6 + uy * r * 0.8, py + uy * r * 0.6 - ux * r * 0.8);
        ctx.closePath();
        ctx.fill();
      }
      ctx.beginPath();
      ctx.arc(px, py, r, 0, Math.PI * 2);
      ctx.fillStyle = "#22d3ee";
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = "#ecfeff";
      ctx.stroke();
      label(s.selfName ?? "self", px + r + 3, py - r, "#a5f3fc");
      if (s.selfHp !== null) healthbar(ctx, px, py, r, s.selfHp);
    }

    // Planned multi-waypoint route from runner intent (e.g. fishing ocean A* path; breaks across East-West wrap).
    if (s.intentRoute.length > 0) {
      const col = GOAL_COLORS[s.goalKind ?? ""] ?? DEFAULT_GOAL_COLOR;
      const pts: Tile[] = s.truth ? [s.truth, ...s.intentRoute] : s.intentRoute;
      ctx.save();
      ctx.setLineDash([8, 5]);
      ctx.strokeStyle = s.goalKind === "evade" ? "rgba(249, 115, 22, 0.9)" : col.line;
      ctx.lineWidth = 2;
      ctx.beginPath();
      let startedSeg = false;
      for (let i = 0; i < pts.length; i++) {
        const pt = pts[i]!;
        const prev = i > 0 ? pts[i - 1]! : null;
        if (prev && (Math.abs(pt[0] - prev[0]) > OCEAN_WRAP_THRESHOLD || Math.abs(pt[1] - prev[1]) > OCEAN_WRAP_THRESHOLD)) {
          startedSeg = false;
        }
        const [rx, ry] = C(pt[0], pt[1]);
        if (!startedSeg) {
          ctx.moveTo(rx, ry);
          startedSeg = true;
        } else {
          ctx.lineTo(rx, ry);
        }
      }
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = s.goalKind === "evade" ? "#fdba74" : col.ring;
      for (const wp of s.intentRoute) {
        if (!visible(wp[0], wp[1])) continue;
        const [rx, ry] = C(wp[0], wp[1]);
        ctx.beginPath();
        ctx.arc(rx, ry, 2.5, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    }

    // The ocean runner's helm: the courses it weighed (faint), the one it took, and the ship as it will lie.
    if (s.helm && s.truth) {
      const refX = s.truth[0];
      const trace = (way: Tile[]) => {
        ctx.beginPath();
        way.forEach((p, i) => {
          const [wx, wy] = C(seamX(p[0], refX), p[1]);
          if (i === 0) ctx.moveTo(wx, wy);
          else ctx.lineTo(wx, wy);
        });
        ctx.stroke();
      };
      ctx.save();
      ctx.lineWidth = 1;
      ctx.strokeStyle = "rgba(148, 163, 184, 0.35)";
      for (const way of s.helm.rejected) trace(way);
      if (s.helm.chosen.length > 1) {
        ctx.lineWidth = 3;
        ctx.strokeStyle = "#22d3ee";
        trace(s.helm.chosen);
      }
      if (s.helm.pose) {
        const [x0, y0, x1, y1] = ghostHull(s.helm.pose);
        const gx = seamX(x0, refX);
        const corners: Tile[] = [
          [gx, y0],
          [gx + x1 - x0, y0],
          [gx + x1 - x0, y1],
          [gx, y1],
        ];
        ctx.beginPath();
        corners.forEach(([x, y], i) => {
          // the outline runs round the tiles, half a tile outside their middles
          const [cx, cy] = C(x - 0.5, y - 0.5);
          if (i === 0) ctx.moveTo(cx, cy);
          else ctx.lineTo(cx, cy);
        });
        ctx.closePath();
        ctx.setLineDash([5, 4]);
        ctx.lineWidth = 1.5;
        ctx.strokeStyle = "rgba(34, 211, 238, 0.8)";
        ctx.fillStyle = "rgba(34, 211, 238, 0.08)";
        ctx.fill();
        ctx.stroke();
      }
      ctx.restore();
    }

    // The spots it means to fish next, numbered, a thin line from one to the next.
    if (s.tour.length > 0 && s.truth) {
      const refX = s.truth[0];
      ctx.save();
      ctx.strokeStyle = "rgba(34, 211, 238, 0.45)";
      ctx.fillStyle = "#22d3ee";
      ctx.lineWidth = 1.5;
      ctx.setLineDash([2, 5]);
      ctx.beginPath();
      ctx.moveTo(...C(s.truth[0], s.truth[1]));
      for (const p of s.tour) ctx.lineTo(...C(seamX(p[0], refX), p[1]));
      ctx.stroke();
      ctx.font = "bold 13px system-ui, sans-serif";
      s.tour.forEach((p, i) => {
        const [x, y] = C(seamX(p[0], refX), p[1]);
        ctx.fillText(String(i + 1), x + 7, y - 7);
      });
      ctx.restore();
    }

    // Its way out from a player ship, labelled with what it gains, and an NPC ship being drawn off a spot.
    if ((s.escape || s.lure) && s.truth) {
      const refX = s.truth[0];
      const line = (way: Tile[]) => {
        ctx.beginPath();
        way.forEach((p, i) => {
          const [wx, wy] = C(seamX(p[0], refX), p[1]);
          if (i === 0) ctx.moveTo(wx, wy);
          else ctx.lineTo(wx, wy);
        });
        ctx.stroke();
      };
      ctx.save();
      ctx.lineWidth = 2.5;
      if (s.escape) {
        const col = escapeColor(s.escape);
        ctx.strokeStyle = col;
        line([[s.truth[0], s.truth[1]], ...s.escape.way]);
        const [ex, ey] = C(seamX(s.escape.to[0], refX), s.escape.to[1]);
        ctx.fillStyle = col;
        ctx.beginPath();
        ctx.arc(ex, ey, 5, 0, 2 * Math.PI);
        ctx.fill();
        ctx.font = "12px system-ui, sans-serif";
        ctx.fillText(escapeLabel(s.escape), ex + 8, ey + 16); // the goal's own label stands above
      }
      if (s.lure) {
        ctx.setLineDash([3, 4]);
        ctx.strokeStyle = "#a78bfa";
        line([s.lure.spot, ...s.lure.drawn, s.lure.foe]);
      }
      ctx.restore();
    }

    // Agent intent: where it's heading / what it's working on.
    if (s.goal && visible(s.goal[0], s.goal[1])) {
      const col = GOAL_COLORS[s.goalKind ?? ""] ?? DEFAULT_GOAL_COLOR;
      const [gx, gy] = C(s.goal[0], s.goal[1]);
      if (s.truth) {
        ctx.setLineDash([6, 4]);
        ctx.strokeStyle = col.line;
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.moveTo(...C(s.truth[0], s.truth[1]));
        ctx.lineTo(gx, gy);
        ctx.stroke();
        ctx.setLineDash([]);
      }
      const gr = Math.max(6, z * 0.6);
      ctx.strokeStyle = col.ring;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(gx, gy, gr, 0, Math.PI * 2);
      for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]] as const) {
        ctx.moveTo(gx + dx * gr * 0.5, gy + dy * gr * 0.5);
        ctx.lineTo(gx + dx * gr * 1.4, gy + dy * gr * 1.4);
      }
      ctx.stroke();
      // above-right, clear of mobile captions (which sit right of their dot)
      label(s.goalKind ?? "target", gx + gr * 1.1, gy - gr * 1.4 - 3, col.text);
    }
    // Selection ring.
    const sel = s.selected ? findDot(s, s.selected) : null;
    if (sel) {
      ctx.strokeStyle = "#ffffff";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(...C(sel[0], sel[1]), Math.max(8, z * 0.7), 0, Math.PI * 2);
      ctx.stroke();
    }

    // HUD.
    const hud = [
      s.truth ? `true ${s.truth[0]},${s.truth[1]}${s.facing !== null ? " " + DIR_NAMES[s.facing] : ""}` : "no position",
      `${z < 2 ? z.toFixed(1) : z.toFixed(0)} px/tile`,
    ];
    if (v.hover) {
      const [hx, hy] = toWorld(v.proj, v, v.hover.mx, v.hover.my);
      hud.push(`cursor ${Math.floor(hx)},${Math.floor(hy)}`);
    }
    const extra: string[] = [];
    if (v.hover && (s.grove || s.ore || s.reapers || s.sectors)) {
      const [hx, hy] = toWorld(v.proj, v, v.hover.mx, v.hover.my);
      const t = s.grove ? treeAt(s.grove, Math.floor(hx), Math.floor(hy)) : null;
      if (t) extra.push(treeText(t, Date.now() / 1000));
      if (s.ore) extra.push(...oreText(s.ore, Math.floor(hx), Math.floor(hy), Date.now() / 1000));
      const r = s.reapers ? cellText(s.reapers.map, Math.floor(hx), Math.floor(hy)) : null;
      if (r) extra.push(r);
      const sea = s.sectors ? sectorText(s.sectors, hx, hy, s.truth ? s.truth[0] : v.camX) : null;
      if (sea) extra.push(sea);
    }
    if (hoveredDock) {
      const dInfo = s.truth ? oceanDistance(s.truth, [hoveredDock.x, hoveredDock.y]) : null;
      const dDir = s.truth ? compassBearing(s.truth, [hoveredDock.x, hoveredDock.y]) : null;
      const isTracked = s.trackedDock?.id === hoveredDock.id;
      hud.push(
        `dockmaster (${hoveredDock.kind}): ${hoveredDock.name} (${hoveredDock.x},${hoveredDock.y})` +
          (dInfo ? ` · ${dInfo.tiles}t ${dDir ?? ""}${dInfo.wrapped ? " wrap" : ""}` : "") +
          (isTracked ? " · click to untrack" : " · click to track"),
      );
    } else if (hovered) {
      const m = s.mobiles.find((mm) => mm.serial === hovered);
      const sh = s.ships.find((ss) => ss.serial === hovered);
      const h = s.houses.find((hh) => hh.serial === hovered);
      hud.push(
        m
          ? `${m.caption} ${hovered}`
          : sh
            ? `${sh.own ? "ship" : "other ship"} ${sh.label} (multi ${hex(sh.id, 4)}) ${hovered}`
            : h
              ? `house (multi ${hex(h.id, 4)}) ${hovered}`
              : hovered,
      );
    }
    ctx.font = "12px ui-monospace, Consolas, monospace";
    extra.unshift(hud.join("  ·  "));
    extra.forEach((line, i) => {
      ctx.fillStyle = "rgba(12, 8, 5, 0.8)";
      ctx.fillRect(6, 6 + 22 * i, ctx.measureText(line).width + 12, 20);
      ctx.fillStyle = "#e8dcc0";
      ctx.fillText(line, 12, 20 + 22 * i);
    });
  }, [footprint]);

  useEffect(() => {
    chunks.current = new FacetChunks(draw);
    footprints.current = new MultiFootprints(draw);
    void fetchFacetMeta().then((m) => {
      facet.current = m;
      setFacetInfo(m);
      draw();
    });
  }, [draw]);

  useEffect(draw, [scene, draw]);

  useEffect(
    () => () => {
      const { camX, camY, zoom, follow } = view.current;
      keptView = { camX, camY, zoom, follow };
    },
    [],
  );

  // Size the backing store to the container (device pixels).
  useEffect(() => {
    const wrap = wrapRef.current;
    const canvas = canvasRef.current;
    if (!wrap || !canvas) return;
    const ro = new ResizeObserver(() => {
      const dpr = window.devicePixelRatio || 1;
      const { width, height } = wrap.getBoundingClientRect();
      canvas.width = Math.max(1, Math.floor(width * dpr));
      canvas.height = Math.max(1, Math.floor(height * dpr));
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      draw();
    });
    ro.observe(wrap);
    return () => ro.disconnect();
  }, [draw]);

  // Zoom by `factor`, keeping the world point under the screen point fixed (the centre while following).
  const zoomAt = useCallback(
    (factor: number, clientX: number, clientY: number) => {
      const canvas = canvasRef.current;
      if (!canvas) return;
      const v = view.current;
      const rect = canvas.getBoundingClientRect();
      const ox = v.follow ? 0 : clientX - rect.left - rect.width / 2;
      const oy = v.follow ? 0 : clientY - rect.top - rect.height / 2;
      const [ax, ay] = screenDeltaToWorld(v.proj, v.zoom, ox, oy);
      const px = v.camX + ax;
      const py = v.camY + ay;
      v.zoom = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, v.zoom * factor));
      const [bx, by] = screenDeltaToWorld(v.proj, v.zoom, ox, oy);
      v.camX = px - bx;
      v.camY = py - by;
      draw();
    },
    [draw],
  );

  // Wheel zoom (non-passive so the page doesn't scroll), anchored at the cursor.
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      zoomAt(Math.pow(1.0015, -e.deltaY), e.clientX, e.clientY);
    };
    canvas.addEventListener("wheel", onWheel, { passive: false });
    return () => canvas.removeEventListener("wheel", onWheel);
  }, [zoomAt]);

  // Active pointers (touch: one finger pans, two pinch-zoom around their midpoint).
  const pointers = useRef(new Map<number, { x: number; y: number }>());

  const local = (e: PointerEvent<HTMLCanvasElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    return { mx: e.clientX - rect.left, my: e.clientY - rect.top };
  };

  return (
    <div className={viz.state?.world?.self?.dead ? "mapgrid dead" : "mapgrid"} ref={wrapRef}>
      {viz.state?.world?.self?.dead && (
        <div className="map-dead" title="the character's body is a ghost (the client's Mobile.IsDead rule)">
          You are dead
        </div>
      )}
      {fieldView && (
        <div className={fieldView.urgent ? "fos-timer urgent" : "fos-timer"} title={fieldView.title}>
          <span className="fos-left">{fieldView.left}</span>
          <span className="fos-what">
            left in the field
            <br />
            {fieldView.text}
          </span>
        </div>
      )}
      {groundsBadge && (
        <div className={`hg-panel${groundsBadge.urgent ? " urgent" : groundsBadge.warn ? " warn" : ""}`} title={groundsBadge.title}>
          <div className="hg-top">
            <span className="fos-left">{groundsBadge.left}</span>
            <span className="hg-headline">{groundsBadge.headline}</span>
          </div>
          {groundsBadge.lines.map((l) => (
            <div key={l} className="hg-line">
              {l}
            </div>
          ))}
        </div>
      )}
      <canvas
        ref={canvasRef}
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId);
          pointers.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
          view.current.drag = pointers.current.size > 1 ? null : { x: e.clientX, y: e.clientY, moved: false };
        }}
        onPointerMove={(e) => {
          const v = view.current;
          const me = pointers.current.get(e.pointerId);
          if (me && pointers.current.size === 2) {
            const other = [...pointers.current.entries()].find(([id]) => id !== e.pointerId)![1];
            const d0 = Math.hypot(me.x - other.x, me.y - other.y);
            const d1 = Math.hypot(e.clientX - other.x, e.clientY - other.y);
            me.x = e.clientX;
            me.y = e.clientY;
            if (d0 > 0 && d1 > 0) zoomAt(d1 / d0, (e.clientX + other.x) / 2, (e.clientY + other.y) / 2);
            return;
          }
          if (me) {
            me.x = e.clientX;
            me.y = e.clientY;
          }
          v.hover = local(e);
          if (v.drag) {
            const dx = e.clientX - v.drag.x;
            const dy = e.clientY - v.drag.y;
            if (v.drag.moved || Math.abs(dx) + Math.abs(dy) > CLICK_SLOP_PX) {
              if (v.follow) setFollow(false);
              v.drag.moved = true;
              v.follow = false;
              const [wdx, wdy] = screenDeltaToWorld(v.proj, v.zoom, dx, dy);
              v.camX -= wdx;
              v.camY -= wdy;
              v.drag.x = e.clientX;
              v.drag.y = e.clientY;
            }
          }
          draw();
        }}
        onPointerUp={(e) => {
          const v = view.current;
          const wasPinch = pointers.current.size > 1;
          pointers.current.delete(e.pointerId);
          if (wasPinch) {
            // the finger left over carries on as a pan, never as a tap
            const rest = [...pointers.current.values()][0];
            v.drag = rest ? { x: rest.x, y: rest.y, moved: true } : null;
            return;
          }
          const wasClick = v.drag && !v.drag.moved;
          v.drag = null;
          if (wasClick) {
            v.hover = local(e);
            const dmHit = hitTestDockmaster(sceneRef.current, v);
            if (dmHit && onTrackDock) {
              onTrackDock(sceneRef.current.trackedDock?.id === dmHit.id ? null : dmHit);
              return;
            }
            const hit = hitTest(sceneRef.current, v, footprint);
            if (hit) vizStore.select(hit);
          }
        }}
        onPointerCancel={(e) => {
          pointers.current.delete(e.pointerId);
          view.current.drag = null;
        }}
        onPointerLeave={() => {
          view.current.hover = null;
          draw();
        }}
      />
      <div className="map-controls">
        <button
          type="button"
          className={follow ? "active" : ""}
          title="keep the true position centred"
          onClick={() => {
            view.current.follow = true;
            setFollow(true);
            draw();
          }}
        >
          follow
        </button>
        <button
          type="button"
          onClick={() => {
            view.current.zoom = DEFAULT_ZOOM;
            draw();
          }}
        >
          reset zoom
        </button>
        <button
          type="button"
          className={proj === "iso" ? "active" : ""}
          title="rotate 45° clockwise to UO's own isometric view (north up-right)"
          onClick={() => {
            const next: Projection = view.current.proj === "iso" ? "topdown" : "iso";
            view.current.proj = next;
            localStorage.setItem(PROJECTION_KEY, next);
            setProj(next);
            draw();
          }}
        >
          iso
        </button>
        <button
          type="button"
          className={terrain && facetInfo?.available ? "active" : ""}
          disabled={!facetInfo?.available}
          title={
            facetInfo?.available
              ? `terrain from the client's ${facetInfo.source} (1 px/tile, file dated ${new Date((facetInfo.mtime ?? 0) * 1000).toISOString().slice(0, 10)})${facetInfo.fill ? `; areas it lacks from ${facetInfo.fill}` : ""}`
              : `no facet picture: ${facetInfo?.error ?? "loading"}`
          }
          onClick={() => {
            const next = !terrainOn.current;
            terrainOn.current = next;
            localStorage.setItem(TERRAIN_KEY, next ? "on" : "off");
            setTerrain(next);
            draw();
          }}
        >
          terrain
        </button>
        {lumber && (
          <button
            type="button"
            className={groveOn ? "active" : ""}
            title="the lumber spot's area and its trees as the runner sees them (harvest memory)"
            onClick={() => {
              localStorage.setItem(GROVE_KEY, groveOn ? "off" : "on");
              setGroveOn(!groveOn);
            }}
          >
            grove
          </button>
        )}
        {mining && (
          <button
            type="button"
            className={oreOn ? "active" : ""}
            title="the mining spot's area, ore blocks, stands and forge as the runner sees them (mining memory)"
            onClick={() => {
              localStorage.setItem(ORE_KEY, oreOn ? "off" : "on");
              setOreOn(!oreOn);
            }}
          >
            ore
          </button>
        )}
        {inField && (
          <button
            type="button"
            className={reapersOn ? "active" : ""}
            title="Field of Souls: where reapers spawn or die per hour we watched each part of the field (all our runs, both instances)"
            onClick={() => {
              localStorage.setItem(REAPERS_KEY, reapersOn ? "off" : "on");
              setReapersOn(!reapersOn);
            }}
          >
            reapers
          </button>
        )}
        {boatingActive && (
          <button
            type="button"
            className={sectorsOn ? "active" : ""}
            title="the ocean as past fishing voyages found it: gold where Fishing Spots lay thicker than on average, blue where thinner, a red rim where a player ship came for us"
            onClick={() => {
              localStorage.setItem(SECTORS_KEY, sectorsOn ? "off" : "on");
              setSectorsOn(!sectorsOn);
            }}
          >
            sectors
          </button>
        )}
        {boatingActive && (
          <button
            type="button"
            className={boatOn ? "active" : ""}
            title="Boating: ships, Fishing Spots, active 3x3 nets, Spyglass search radii and where its contacts are and head"
            onClick={onToggleBoat}
          >
            boat
          </button>
        )}
        {groundsState && (
          <button
            type="button"
            className={groundsOn ? "active" : ""}
            title="Hunting Grounds: the recommended zone, points by band, where the run home stops fitting, the warden, our shooting distance and which bucks to shoot"
            onClick={() => {
              localStorage.setItem(GROUNDS_KEY, groundsOn ? "off" : "on");
              setGroundsOn(!groundsOn);
            }}
          >
            hunt
          </button>
        )}
        {onSwap && (
          <button type="button" title="swap the map and the live view" onClick={onSwap}>
            ⇄ swap
          </button>
        )}
      </div>
      <div className="map-legend">
        {!scene.boatOverlay && (
          <>
            <span className="lg lg-walk" /> walked
            <span className="lg lg-blocked" /> blocked
            <span className="lg lg-trail" /> trail
          </>
        )}
        <span className="lg lg-self" /> true pos
        <span className="lg lg-ghost" /> world model
        <span className="lg lg-item" /> ground item
        <span className="lg lg-house" /> house
      </div>
      {lumber && groveOn && <GroveLegend grove={scene.grove} error={groveError} loaded={grove !== null} />}
      {mining && oreOn && <OreLegend ore={scene.ore} error={oreError} loaded={ore !== null} />}
      {inField && reapersOn && (
        <ReaperLegend
          layer={scene.reapers}
          error={reaperError}
          onMode={(m) => {
            localStorage.setItem(REAPER_MODE_KEY, m);
            setReaperMode(m);
          }}
        />
      )}
      {boatingActive && boatOn && (
        <div className="map-legend reaper-legend" title="docs/BOATING.md">
          <b>boat</b>
          <span className="lg lg-own-ship" /> own ship
          <span className="lg lg-npc-ship" /> NPC ship
          <span className="lg lg-player-ship" /> player ship
          <span className="lg lg-fish-spot" /> fishing spot
          <span className="lg lg-fish-net" /> net
          <span className="lg lg-dock-owned" /> owned dock
          <span className="lg lg-dock-allied" /> allied dock
          <span className="lg lg-dock-public" /> public dock
          {scene.tracks.length > 0 && (
            <>
              <span title="a Spyglass contact followed over the searches: the dots are the places it may be, the arrow 15 s of its course">
                <span className="lg lg-cloud" /> may be here
              </span>
              <span title={`room for the hull (${PASSIVE_RING_TILES} tiles): its crew never fires`}>
                <span className="lg lg-ring-passive" /> passive NPC
              </span>
              <span title={`${HOSTILE_RING_TILES} tiles: as far as their shots have been seen from; they may reach farther`}>
                <span className="lg lg-ring-hostile" /> hostile NPC, {HOSTILE_RING_TILES} tiles
              </span>
            </>
          )}
          {scene.helm && (
            <span title="the fishing runner's helm: the course it chose, faintly the ones it weighed, and the ship as it will lie at the end of its way">
              <span className="lg lg-helm" /> course and berth
            </span>
          )}
          {scene.tour.length > 1 && (
            <span title="the Fishing Spots the runner means to fish next, in this order">
              <b style={{ color: "#22d3ee" }}>1 2 3</b> tour
            </span>
          )}
          {scene.escape && (
            <span title="the way out from the player ship after us, and by how long we are ahead of her guns on it (red: caught on the way)">
              <span className="lg lg-helm" style={{ borderColor: escapeColor(scene.escape), background: "none" }} /> way out
            </span>
          )}
          {scene.lure && (
            <span title="an NPC ship being drawn off the Fishing Spot it lies on">
              <span className="lg lg-helm" style={{ borderColor: "#a78bfa", background: "none" }} /> drawn off
            </span>
          )}
        </div>
      )}
      {groundsState && groundsOn && (
        <div className="map-legend reaper-legend" title="docs/VISUALIZER.md §2.22">
          <b>hunt</b>
          <span className="lg lg-hg-zone" /> zone
          <span className="lg lg-hg-return" /> run home stops fitting
          <span className="lg lg-hg-range" /> shooting distance
          <span className="lg lg-hg-shoot" /> shoot
          <span className="lg lg-hg-wait" /> wait (nervous / no label)
          <span className="lg lg-hg-skip" /> skip
        </div>
      )}
    </div>
  );
}

/** The reaper heatmap's mode switch, colour scale and how much it rests on. */
function ReaperLegend({ layer, error, onMode }: { layer: ReaperLayer | null; error: string | null; onMode: (m: ReaperMode) => void }) {
  if (!layer) {
    return (
      <div className="map-legend reaper-legend">
        <span className="dim">reapers: {error ?? "loading"}</span>
      </div>
    );
  }
  const { map, mode, top } = layer;
  const total = map.cells.reduce((n, row) => n + (mode === "spawns" ? row[5] : row[4]), 0);
  const r = mode === "spawns" ? map.spawn_r : map.view_r;
  const span = (2 * POOL + 1) * (map.cell ?? 0);
  return (
    <div className="map-legend reaper-legend">
      <b>reapers</b>
      {(["spawns", "deaths"] as const).map((m) => (
        <button
          key={m}
          type="button"
          className={m === mode ? "active" : ""}
          title={
            m === "spawns"
              ? `reapers that appeared within ${map.spawn_r} tiles of us (not walking in at the view's edge), per hour we watched each ${span}x${span}-tile area`
              : `reapers that died within our view (${map.view_r} tiles), per hour we watched each ${span}x${span}-tile area`
          }
          onClick={() => onMode(m)}
        >
          {m}/h
        </button>
      ))}
      <span className="lg lg-heat" /> 0–{top.toFixed(top < 10 ? 1 : 0)}+/h
      <span className="lg lg-heat-none" /> watched, none
      {mode === "spawns" && (
        <>
          <span className="lg lg-spawn" /> spawn
        </>
      )}
      <span className="dim">
        · {total} {mode} over {map.runs} {map.runs === 1 ? "run" : "runs"}, {((map.watched_s ?? 0) / 60).toFixed(0)} min watched{" "}
        (within {r} tiles); per {span}x{span}-tile area; blank: watched under a minute
      </span>
    </div>
  );
}

/** The ore layer's key and counts (the spot's blocks by state, its stands, what was dug lately), or why there is none. */
function OreLegend({ ore, error, loaded }: { ore: OreResponse | null; error: string | null; loaded: boolean }) {
  if (!ore?.spot || !ore.counts) {
    return (
      <div className="map-legend ore-legend">
        <span className="dim">ore: {error ?? (loaded ? "no mining spot here (or on another facet)" : "loading")}</span>
      </div>
    );
  }
  const c = ore.counts;
  return (
    <div className="map-legend ore-legend">
      <span className="lg lg-ore" />
      <b>{ore.spot.name ?? ore.spot.id}</b> {c.blocks} ore blocks in reach:
      <span className="lg lg-block-ready" /> {c.ready} with ore
      <span className="lg lg-block-depleted" /> {c.depleted} dug out
      <span className="lg lg-block-no_harvest" /> {c.no_harvest} no mining
      <span className="lg lg-stand" /> {c.stands_ready} of {c.stands} stands reach ore
      <span className="lg lg-dug" /> {c.dug_stands} dug ({c.dug_ore} ore)
      <span className="lg lg-forge" /> forge
      <span className="dim">· regrowth {ore.regrow_min} min (the runner's default)</span>
    </div>
  );
}

/** The grove layer's key and counts (the area's trees by state), or why there is no grove. */
function GroveLegend({ grove, error, loaded }: { grove: GroveResponse | null; error: string | null; loaded: boolean }) {
  if (!grove?.spot || !grove.counts) {
    return (
      <div className="map-legend grove-legend">
        <span className="dim">grove: {error ?? (loaded ? "no lumber spot here (or on another facet)" : "loading")}</span>
      </div>
    );
  }
  const c = grove.counts;
  return (
    <div className="map-legend grove-legend">
      <span className="lg lg-grove" />
      <b>{grove.spot.name ?? grove.spot.id}</b> {c.trees} trees in the area:
      <span className="lg lg-tree lg-tree-ready" /> {c.ready} choppable
      <span className="lg lg-tree lg-tree-depleted" /> {c.depleted} depleted
      <span className="lg lg-tree lg-tree-unreachable" /> {c.unreachable} unreachable
      <span className="lg lg-tree lg-tree-not_tree" /> {c.not_tree} not a tree
      <span className="lg lg-tree-excluded" /> {c.excluded} not counted
      <span className="lg lg-tree lg-tree-outside" /> {c.outside} past the edge
      <span className="dim">
        · regrowth {grove.regrow_min} min{grove.regrow_fitted ? "" : " (default)"}
      </span>
    </div>
  );
}

/** A small game-style healthbar centred under a dot of radius r at (x, y). */
export function healthbar(ctx: CanvasRenderingContext2D, x: number, y: number, r: number, hp: number) {
  const w = Math.max(10, r * 2.6);
  const h = Math.max(2.5, r * 0.35);
  const left = x - w / 2;
  const top = y + r + 2;
  ctx.fillStyle = "rgba(10, 14, 19, 0.85)";
  ctx.fillRect(left - 1, top - 1, w + 2, h + 2);
  ctx.fillStyle = "#3f1d1d";
  ctx.fillRect(left, top, w, h);
  ctx.fillStyle = hpColor(hp);
  ctx.fillRect(left, top, w * hp, h);
}

function findDot(s: Scene, serial: HexSerial): Tile | null {
  if (serial === s.selfSerial && s.truth) return s.truth;
  const m =
    s.mobiles.find((d) => d.serial === serial) ??
    s.items.find((d) => d.serial === serial) ??
    s.ships.find((d) => d.serial === serial) ??
    s.houses.find((d) => d.serial === serial);
  return m ? [m.x, m.y] : null;
}

/** Friendly dockmaster under the hover point in screen space (clickable across all zoom levels). */
function hitTestDockmaster(s: Scene, v: View): Dockmaster | null {
  if (!v.hover || !s.boatOverlay || !s.mainFacet || s.dockmasters.length === 0) return null;
  const hitRadiusPx = 12;
  let best: Dockmaster | null = null;
  let bestD = hitRadiusPx;
  for (const dm of s.dockmasters) {
    const [sx, sy] = toScreen(v.proj, v, dm.x + 0.5, dm.y + 0.5);
    const d = Math.hypot(sx - v.hover.mx, sy - v.hover.my);
    if (d <= bestD) {
      bestD = d;
      best = dm;
    }
  }
  return best;
}

/** Entity under the hover point: self, then mobiles, then ground items (nearest within
 * reach), then the ship or house whose footprint covers the tile. */
function hitTest(s: Scene, v: View, footprint: (id: number) => FootprintTile[] | null): HexSerial | null {
  if (!v.hover) return null;
  const [wx, wy] = toWorld(v.proj, v, v.hover.mx, v.hover.my);
  const reach = Math.max(0.6, 8 / v.zoom);
  const nearest = (dots: Array<{ serial: HexSerial; x: number; y: number }>) => {
    let best: HexSerial | null = null;
    let bestD = reach;
    for (const d of dots) {
      const dist = Math.hypot(d.x + 0.5 - wx, d.y + 0.5 - wy);
      if (dist <= bestD) {
        bestD = dist;
        best = d.serial;
      }
    }
    return best;
  };
  const self = s.truth && s.selfSerial ? [{ serial: s.selfSerial, x: s.truth[0], y: s.truth[1] }] : [];
  return (
    nearest(self) ??
    nearest(s.mobiles) ??
    nearest(s.items) ??
    houseAt(s.ships, footprint, Math.floor(wx), Math.floor(wy))?.serial ??
    houseAt(s.houses, footprint, Math.floor(wx), Math.floor(wy))?.serial ??
    null
  );
}
