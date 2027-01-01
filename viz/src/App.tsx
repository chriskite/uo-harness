import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { Panel } from "./components/common.tsx";
import { CensusPanel } from "./components/CensusPanel.tsx";
import { ContainerTree } from "./components/ContainerTree.tsx";
import { CrawlPanel } from "./components/CrawlPanel.tsx";
import { DiagnosticsPanel } from "./components/DiagnosticsPanel.tsx";
import { EntityInspector } from "./components/EntityInspector.tsx";
import { EventLog } from "./components/EventLog.tsx";
import { EVENT_TABS, EventsPage, type EventTab } from "./components/EventsPage.tsx";
import { GumpViewer } from "./components/GumpViewer.tsx";
import { Header, type Page } from "./components/Header.tsx";
import { HuntJobPanel } from "./components/HuntJobPanel.tsx";
import { IntentPanel } from "./components/IntentPanel.tsx";
import { JobsPage } from "./components/JobsPage.tsx";
import type { JobKind } from "./components/JobsCommon.tsx";
import { LivePanel } from "./components/LivePanel.tsx";
import { LumberJobPanel } from "./components/LumberJobPanel.tsx";
import { MapGrid } from "./components/MapGrid.tsx";
import { MiningJobPanel } from "./components/MiningJobPanel.tsx";
import { FishingJobPanel } from "./components/FishingJobPanel.tsx";
import { MovementPanel } from "./components/MovementPanel.tsx";
import { NystulChat, useNystul } from "./components/NystulChat.tsx";
import { NystulPage } from "./components/NystulPage.tsx";
import { OverseerPanel, useOverseer } from "./components/OverseerPanel.tsx";
import { PaperdollPanel } from "./components/PaperdollPanel.tsx";
import { RazorPage } from "./components/RazorPage.tsx";
import { SelfPanel } from "./components/SelfPanel.tsx";
import { ShipPanel } from "./components/ShipPanel.tsx";
import { SimPage } from "./components/SimPage.tsx";
import { TrafficPanel } from "./components/TrafficPanel.tsx";
import {
  classifyMultis,
  fetchDockmasters,
  fetchOceanBelief,
  parseShipHud,
  playFoghorn,
  stepPlayerShipAlarm,
  type Dockmaster,
  type PlayerShipAlarmState,
} from "./boating.ts";
import { useChar } from "./character.ts";
import { runnerActive } from "./crawl.ts";
import { truePosition } from "./walk.ts";
import { runningHunt } from "./huntjob.ts";
import { localDay, parseRange, rangeQuery, routeQuery, routeRange, type DateRange } from "./jobs.ts";
import { runningLumber } from "./lumberjob.ts";
import { runningMining } from "./miningjob.ts";
import { runningFishing } from "./fishingjob.ts";
import { useViz } from "./store.ts";
import type { OceanBeliefResponse } from "./types.ts";

const TABS = ["Inspector", "Gumps", "Census", "Diagnostics", "Movement", "Events"] as const;
type Tab = (typeof TABS)[number];

/** Which view fills the centre; the other sits in the left column. */
type MainView = "map" | "live";
const MAIN_VIEW_KEY = "uo-viz-main";
const NYSTUL_OPEN_KEY = "uo-viz-nystul-open";
const TRACKED_DOCK_KEY = "uo-viz-tracked-dock";
const BOAT_ALARM_KEY = "uo-viz-boat-alarm";
const BOAT_KEY = "viz.mapBoat";
const BELIEF_POLL_MS = 2000;
const LEFT_HIDDEN_KEY = "uo-viz-left-hidden";
const RIGHT_HIDDEN_KEY = "uo-viz-right-hidden";
const JOB_KEY = "uo-viz-job";
const RIGHT_TAB_KEY = "uo-viz-right-tab";

const RIGHT_TABS = ["Avatar", "Seer", "Nystul"] as const;
type RightTab = (typeof RIGHT_TABS)[number];

/** Wide enough for the desktop grid but too short to stack the right column's panels (an unfolded
 *  phone, a landscape tablet): the column shows one panel at a time. App.css has the same query. */
const shortScreen = window.matchMedia("(min-width: 901px) and (max-height: 780px)");
function subscribeShort(l: () => void): () => void {
  shortScreen.addEventListener("change", l);
  return () => shortScreen.removeEventListener("change", l);
}

/** The Jobs tab last shown (lumber when none): the job the Jobs page opens on from another page. */
function storedJob(): JobKind {
  const v = localStorage.getItem(JOB_KEY);
  return v === "hunt" || v === "mining" || v === "fishing" ? v : "lumber";
}

/** The strip beside a side column that hides and shows it. On a desktop it is a thin
 *  full-height bar (the label shows only while the column is hidden); on a phone it is a
 *  full-width bar above the column. */
function SideRail({ side, hidden, label, onToggle }: { side: "left" | "right"; hidden: boolean; label: string; onToggle: () => void }) {
  const action = `${hidden ? "Show" : "Hide"} ${label}`;
  return (
    <button
      type="button"
      className={`side-rail side-rail-${side}${hidden ? " collapsed" : ""}`}
      aria-expanded={!hidden}
      aria-label={action}
      title={action}
      onClick={onToggle}
    >
      <span className="rail-caret">▸</span>
      <span className="rail-label">{label}</span>
    </button>
  );
}

/** The ocean belief and spot skill of the shown character, polled while `on`; null when off or unreachable. */
function useOceanBelief(on: boolean): OceanBeliefResponse | null {
  const char = useChar();
  const [belief, setBelief] = useState<OceanBeliefResponse | null>(null);
  useEffect(() => {
    if (!on) return;
    let alive = true;
    let timer: number | undefined;
    const load = async () => {
      const b = await fetchOceanBelief().catch(() => null);
      if (!alive) return;
      setBelief(b);
      timer = window.setTimeout(load, BELIEF_POLL_MS);
    };
    void load();
    return () => {
      alive = false;
      clearTimeout(timer);
      setBelief(null);
    };
  }, [on, char]);
  return belief;
}

/** The page and the Jobs date range live in the URL hash (#jobs, #jobs/hunt, #jobs/mining, #jobs/fishing, #events/winterlands-2026,
 *  #nystul, #razor, #sim, with ?from=YYYY-MM-DD&to=YYYY-MM-DD, or ?all; #sim?trace=…&t=…), so they survive reloads and
 *  can be linked. No dates = today. Off the Jobs page the job is the last one shown (storedJob), so the header's Jobs
 *  button returns to it. #events alone is the first event's tab. */
function routeFromHash(): { page: Page; job: JobKind; range: DateRange; event: EventTab } {
  const [path = "", query = ""] = location.hash.split("?", 2);
  const range = routeRange(query, localDay(Date.now() / 1000));
  const event = EVENT_TABS.find((t) => path === `#events/${t.key}`)?.key ?? EVENT_TABS[0].key;
  if (path === "#events" || path.startsWith("#events/")) return { page: "Events", job: storedJob(), range, event };
  return { ...routeJob(path, range), event };
}

function routeJob(path: string, range: DateRange): { page: Page; job: JobKind; range: DateRange } {
  if (path === "#jobs/hunt") return { page: "Jobs", job: "hunt", range };
  if (path === "#jobs/mining") return { page: "Jobs", job: "mining", range };
  if (path === "#jobs/fishing") return { page: "Jobs", job: "fishing", range };
  if (path === "#nystul") return { page: "Nystul", job: storedJob(), range };
  if (path === "#razor") return { page: "Razor", job: storedJob(), range };
  if (path === "#sim") return { page: "Sim", job: storedJob(), range };
  return path === "#jobs" ? { page: "Jobs", job: "lumber", range } : { page: "Live", job: storedJob(), range };
}

export function App() {
  const viz = useViz();
  const overseer = useOverseer();
  const nystul = useNystul();
  const [nyOpen, setNyOpen] = useState(() => localStorage.getItem(NYSTUL_OPEN_KEY) === "1");
  const [leftHidden, setLeftHidden] = useState(() => localStorage.getItem(LEFT_HIDDEN_KEY) === "1");
  const [dockmasters, setDockmasters] = useState<Dockmaster[]>([]);
  const [trackedDockId, setTrackedDockId] = useState<string | null>(() => localStorage.getItem(TRACKED_DOCK_KEY) || null);
  useEffect(() => {
    let alive = true;
    void fetchDockmasters()
      .then((d) => alive && setDockmasters(d.dockmasters ?? []))
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, []);
  const trackedDock = trackedDockId ? (dockmasters.find((d) => d.id === trackedDockId) ?? null) : null;
  const handleTrackDock = (dm: Dockmaster | null) => {
    const next = dm ? dm.id : null;
    setTrackedDockId(next);
    if (next) localStorage.setItem(TRACKED_DOCK_KEY, next);
    else localStorage.removeItem(TRACKED_DOCK_KEY);
  };
  const [boatAlarmOn, setBoatAlarmOn] = useState(() => localStorage.getItem(BOAT_ALARM_KEY) !== "0");
  const toggleBoatAlarm = () => {
    const next = !boatAlarmOn;
    setBoatAlarmOn(next);
    localStorage.setItem(BOAT_ALARM_KEY, next ? "1" : "0");
  };
  const alarmRef = useRef<PlayerShipAlarmState>({ active: false, count: 0, closest: null, lastSeenT: null });
  const lastProxyAlarmRef = useRef<{ seq: number; wallMs: number }>({ seq: 0, wallMs: 0 });
  const [rightHidden, setRightHidden] = useState(() => localStorage.getItem(RIGHT_HIDDEN_KEY) === "1");
  const tabbed = useSyncExternalStore(subscribeShort, () => shortScreen.matches);
  const [rightTab, setRightTab] = useState<RightTab>(() => RIGHT_TABS.find((t) => t === localStorage.getItem(RIGHT_TAB_KEY)) ?? "Avatar");
  const toggleLeft = () => {
    localStorage.setItem(LEFT_HIDDEN_KEY, leftHidden ? "0" : "1");
    setLeftHidden(!leftHidden);
  };
  const toggleRight = () => {
    localStorage.setItem(RIGHT_HIDDEN_KEY, rightHidden ? "0" : "1");
    setRightHidden(!rightHidden);
  };
  const lumber = runningLumber(viz.state?.intent);
  const hunt = runningHunt(viz.state?.intent);
  const mining = runningMining(viz.state?.intent);
  const fishing = runningFishing(viz.state?.intent);
  const [route, setRoute] = useState(routeFromHash);
  const page = route.page;
  const [tab, setTab] = useState<Tab>("Inspector");
  // The bottom drawer (containers, inspector, events, …) starts hidden: the map,
  // intent, self, live view and the overseer chat are the primary surface.
  const [detailsOpen, setDetailsOpen] = useState(false);
  const world = viz.state?.world ?? null;
  const truth = truePosition(viz.state?.movement, world?.self);
  const nowT = viz.state?.viz?.playback?.t ?? (viz.state?.viz?.mode === "live" ? Date.now() / 1000 : null);
  const { ownShip } = classifyMultis(world ?? undefined, world?.self?.serial ?? null, truth, nowT);
  const shipHud = parseShipHud(world ?? undefined, world?.self?.serial ?? null, truth, nowT, ownShip);

  // Browser nautical alarm for live player-ship sightings (skips duplicate on localhost when proxy already alarmed).
  const spyHits = shipHud?.spyglass?.hits ?? null;
  const spyScanT = shipHud?.spyglass?.scanOrigin?.t ?? null;
  useEffect(() => {
    if (viz.state?.viz?.mode !== "live" || !shipHud) return;
    const wallNow = Date.now();
    let proxyAlarmed = false;
    for (let i = viz.events.length - 1; i >= 0 && i >= viz.events.length - 30; i--) {
      const ev = viz.events[i];
      if (!ev || ev.seq <= lastProxyAlarmRef.current.seq) break;
      if (ev.data?.ev === "player_ship_spotted") {
        lastProxyAlarmRef.current = { seq: ev.seq, wallMs: wallNow };
        proxyAlarmed = true;
      }
    }
    let spyFire = false;
    if (spyHits) {
      const nowS = spyScanT ?? wallNow / 1000;
      const { fire, next } = stepPlayerShipAlarm(alarmRef.current, spyHits, nowS);
      alarmRef.current = next;
      spyFire = fire;
    }
    const isLocalHost = location.hostname === "127.0.0.1" || location.hostname === "localhost";
    const proxyHandledLocally = isLocalHost && wallNow - lastProxyAlarmRef.current.wallMs < 5000;
    if (boatAlarmOn && (spyFire || proxyAlarmed) && !proxyHandledLocally) {
      playFoghorn();
    }
  }, [viz.state?.viz?.mode, viz.events, shipHud, spyHits, spyScanT, boatAlarmOn]);
  const [boatOn, setBoatOn] = useState(() => localStorage.getItem(BOAT_KEY) !== "off");
  const toggleBoat = () => {
    localStorage.setItem(BOAT_KEY, boatOn ? "off" : "on");
    setBoatOn(!boatOn);
  };
  const [mainView, setMainView] = useState<MainView>(() => (localStorage.getItem(MAIN_VIEW_KEY) === "live" ? "live" : "map"));
  // The live view exists only in live mode; a replay always centres the map.
  const hasLive = viz.state?.viz?.mode === "live";
  const liveMain = hasLive && mainView === "live";
  // Aboard, with something on the page that shows it: the Ship panel (left column) or the centred map's boat layer.
  const ocean = useOceanBelief(page === "Live" && shipHud !== null && (!leftHidden || (!liveMain && boatOn)));
  const belief = ocean?.available ? ocean : null;
  const swap = () => {
    const next: MainView = liveMain ? "map" : "live";
    localStorage.setItem(MAIN_VIEW_KEY, next);
    setMainView(next);
  };

  useEffect(() => {
    if (viz.selected) {
      setTab("Inspector");
      setDetailsOpen(true);
    }
  }, [viz.selected]);

  useEffect(() => {
    const onHash = () => setRoute(routeFromHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  useEffect(() => {
    if (route.page === "Jobs") localStorage.setItem(JOB_KEY, route.job);
  }, [route.page, route.job]);

  const go = (p: Page, job: JobKind = route.job, range: DateRange = route.range, event: EventTab = route.event) => {
    const q = routeQuery(range);
    location.hash =
      p === "Live"
        ? ""
        : p === "Nystul"
          ? "nystul"
          : p === "Razor"
            ? "razor"
            : p === "Sim"
              ? "sim"
              : p === "Events"
                ? `events/${event}`
                : (job === "lumber" ? "jobs" : `jobs/${job}`) + (q ? `?${q}` : "");
    setRoute({ page: p, job, range, event });
  };

  if (page === "Jobs") {
    return (
      <div className="app-jobs">
        <Header viz={viz} page={page} onPage={(p) => go(p)} />
        <JobsPage job={route.job} onJob={(j) => go("Jobs", j)} range={route.range} onRange={(r) => go("Jobs", route.job, parseRange(rangeQuery(r)))} />
      </div>
    );
  }

  if (page === "Events") {
    return (
      <div className="app-jobs">
        <Header viz={viz} page={page} onPage={(p) => go(p)} />
        <EventsPage tab={route.event} onTab={(t) => go("Events", route.job, route.range, t)} />
      </div>
    );
  }

  if (page === "Nystul") {
    return (
      <div className="app-nystul">
        <Header viz={viz} page={page} onPage={(p) => go(p)} />
        <NystulPage feed={nystul} />
      </div>
    );
  }

  if (page === "Razor") {
    return (
      <div className="app-razor">
        <Header viz={viz} page={page} onPage={(p) => go(p)} />
        <RazorPage />
      </div>
    );
  }

  if (page === "Sim") {
    return (
      <div className="app-sim">
        <Header viz={viz} page={page} onPage={(p) => go(p)} />
        <SimPage />
      </div>
    );
  }

  return (
    <div className={`app${leftHidden ? " left-hidden" : ""}${rightHidden ? " right-hidden" : ""}`}>
      <Header viz={viz} page={page} onPage={(p) => go(p)} />
      {/* A hidden column isn't rendered, so a live view parked there stops streaming. */}
      <SideRail side="left" hidden={leftHidden} label={liveMain ? "Self · Map · Paperdoll · Jobs" : "Self · Live · Paperdoll · Jobs"} onToggle={toggleLeft} />
      {!leftHidden && (
        <aside className="left">
          <SelfPanel viz={viz} />
          {shipHud && (
            <ShipPanel
              hud={shipHud}
              truth={truth}
              belief={belief}
              fisher={ocean?.fisher ?? null}
              trackedDock={trackedDock}
              onClearDock={() => handleTrackDock(null)}
              alarmOn={boatAlarmOn}
              onToggleAlarm={toggleBoatAlarm}
              onTestAlarm={playFoghorn}
            />
          )}
          {liveMain ? (
            <Panel title="Map" className="side-map">
              <MapGrid
                viz={viz}
                onSwap={swap}
                boatOn={boatOn}
                onToggleBoat={toggleBoat}
                belief={belief}
                dockmasters={dockmasters}
                trackedDockId={trackedDockId}
                onTrackDock={handleTrackDock}
              />
            </Panel>
          ) : (
            <LivePanel viz={viz} onSwap={swap} />
          )}
          <PaperdollPanel viz={viz} />
          {lumber && <LumberJobPanel intent={lumber} viz={viz} />}
          {hunt && <HuntJobPanel intent={hunt} viz={viz} />}
          {mining && <MiningJobPanel intent={mining} viz={viz} />}
          {fishing && <FishingJobPanel intent={fishing} />}
          {!runnerActive(viz.state?.intent) && <CrawlPanel viz={viz} />}
        </aside>
      )}
      {liveMain ? (
        <main className="map">
          <LivePanel viz={viz} big onSwap={swap} />
        </main>
      ) : (
        <main className="map panel">
          <MapGrid
            viz={viz}
            onSwap={hasLive ? swap : undefined}
            boatOn={boatOn}
            onToggleBoat={toggleBoat}
            belief={belief}
            dockmasters={dockmasters}
            trackedDockId={trackedDockId}
            onTrackDock={handleTrackDock}
          />
        </main>
      )}
      <SideRail side="right" hidden={rightHidden} label="Avatar · Seer · Nystul" onToggle={toggleRight} />
      {!rightHidden && (
        <aside className={tabbed ? `right tabbed show-${rightTab.toLowerCase()}` : "right"}>
          {tabbed && (
            <nav className="page-switch right-tabs">
              {RIGHT_TABS.map((t) => (
                <button
                  key={t}
                  type="button"
                  className={t === rightTab ? "active" : ""}
                  aria-pressed={t === rightTab}
                  onClick={() => {
                    localStorage.setItem(RIGHT_TAB_KEY, t);
                    setRightTab(t);
                  }}
                >
                  {t}
                  {t === "Seer" && overseer.state.openIds.length > 0 && <span className="ov-open">{overseer.state.openIds.length}</span>}
                </button>
              ))}
            </nav>
          )}
          <IntentPanel viz={viz} />
          <div className="panel right-overseer">
            <OverseerPanel feed={overseer} />
          </div>
          {/* A section, not <details>: details content sits in a slot box outside the flex
              layout, so the chat grew past the panel and couldn't scroll. */}
          <section className={`panel right-nystul${nyOpen || tabbed ? " open" : ""}`}>
            <div className="panel-head">
              <h2>
                {tabbed ? (
                  "Nystul the Wizard"
                ) : (
                  <button
                    type="button"
                    className="ny-toggle"
                    aria-expanded={nyOpen}
                    onClick={() => {
                      localStorage.setItem(NYSTUL_OPEN_KEY, nyOpen ? "0" : "1");
                      setNyOpen(!nyOpen);
                    }}
                  >
                    <span className="ny-caret">{nyOpen ? "▾" : "▸"}</span> Nystul the Wizard
                  </button>
                )}
              </h2>
              <a href="#nystul" className="ny-full">
                full page
              </a>
            </div>
            {(nyOpen || tabbed) && <NystulChat feed={nystul} compact />}
          </section>
        </aside>
      )}
      <details
        className="details-row"
        open={detailsOpen}
        onToggle={(e) => setDetailsOpen(e.currentTarget.open)}
      >
        <summary className="details-bar">details — containers · inspector · gumps · census · diagnostics · movement · events</summary>
        <div className="details-inner">
          <div className="details-containers panel">
            <ContainerTree state={viz.state} selected={viz.selected} />
          </div>
          <div className="details-tabs panel">
            <nav className="tabs">
              {TABS.map((t) => (
                <button key={t} className={t === tab ? "tab active" : "tab"} onClick={() => setTab(t)}>
                  {t}
                </button>
              ))}
            </nav>
            <div className="tab-body">
              {tab === "Inspector" && <EntityInspector viz={viz} />}
              {tab === "Gumps" && <GumpViewer world={world} />}
              {tab === "Census" && <CensusPanel world={world} streamLabels={viz.agg.labels} selected={viz.selected} />}
              {tab === "Diagnostics" && <DiagnosticsPanel state={viz.state} />}
              {tab === "Movement" && (
                <div className="tab-stack">
                  <MovementPanel state={viz.state} agg={viz.agg} />
                  <TrafficPanel traffic={viz.state?.traffic} lastAgent={viz.agg.lastAgent} world={world} />
                </div>
              )}
              {tab === "Events" && <EventLog events={viz.events} world={world} selected={viz.selected} />}
            </div>
          </div>
        </div>
      </details>
    </div>
  );
}
