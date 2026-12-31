import { describe, expect, it } from "bun:test";
import {
  GUMP_SHIP_ABILITIES,
  GUMP_SHIP_CONTROLS,
  GUMP_SHIP_CREW,
  GUMP_SHIP_STATUS,
  GUMP_SPYGLASS,
  classifyMultis,
  classifySpyglassHit,
  compassBearing,
  detectFishingOverlay,
  isBoatLandNpc,
  isShipMulti,
  oceanDistance,
  parseShipHud,
  parseSpyglassGump,
  radarHitMatchesExact,
  stepPlayerShipAlarm,
  type SpyglassHit,
} from "./boating.ts";
import type { Gump, Snapshot } from "./types.ts";

function emptyWorld(): Snapshot {
  return {
    self: {
      serial: "0x00104A60",
      name: "Logan Wolf",
      x: 256,
      y: 826,
      z: -2,
      direction: 2,
      position_absolute: true,
      position_changes: 1,
      warmode: false,
      stats: {},
      skills: {},
      skill_names: [],
      map: 0,
    },
    characters: [],
    mobiles: {},
    items: {},
    gumps: [],
    target: { active: false, target_type: null, cursor_id: null, cursor_type: null },
    census: {},
    names: {},
    buffs: {},
    containers: [],
  };
}

const SAMPLE_SPYGLASS_GUMP: Gump = {
  serial: "0x081F34DD",
  gump_id: `0x${GUMP_SPYGLASS.toString(16).toUpperCase()}`,
  x: 20,
  y: 30,
  open: true,
  compressed: true,
  responses: 0,
  lines: [
    "a fishing spot",
    "60 Tiles North",
    "a galleon",
    "52 Tiles East",
    "a raider ship of the line",
    "96 Tiles Southwest",
    "Ships",
    "Fishing Spots",
    "Bosses",
    "Search Radius",
    "Player",
    "82",
    "Other",
    "164",
    "Continuous Search",
  ],
  layout: [
    "{ button 71 53 2118 2117 1 0 100 }",
    "{ tilepic 148 44 28837 }",
    "{ text 197 40 2603 0 18 0 1 0 0 0 }",
    "{ text 197 60 2603 1 18 0 1 0 0 0 }",
    "{ button 71 103 2118 2117 1 0 101 }",
    "{ tilepichue 145 95 5363 1256 }",
    "{ text 197 90 1256 2 18 0 1 0 0 0 }",
    "{ text 197 110 1256 3 18 0 1 0 0 0 }",
    "{ button 71 153 2118 2117 1 0 102 }",
    "{ tilepichue 145 145 5363 2102 }",
    "{ text 197 140 2102 4 18 0 1 0 0 0 }",
    "{ text 197 160 2102 5 18 0 1 0 0 0 }",
    "{ button 221 508 2154 2151 1 0 12 }",
  ].join(""),
};

describe("boating helpers", () => {
  it("separates ship multis from land houses and identifies own ship + components", () => {
    expect(isShipMulti(0x0d, -5, false)).toBe(true);
    expect(isShipMulti(0x154, 0, false)).toBe(false);
    expect(isShipMulti(0x154, 0, true)).toBe(true);

    const w = emptyWorld();
    w.items["0x753A1A16"] = { data_type: 2, graphic: 0x0d, x: 255, y: 827, z: -5 };
    w.items["0x742B4858"] = { data_type: 2, graphic: 0x4c, x: 280, y: 840, z: -5 };
    w.items["0x4034A8E1"] = { data_type: 2, graphic: 0x1d5, x: 4144, y: 1439, z: 0 };
    w.items["0x753A1A19"] = { data_type: 0, graphic: 0x3eb9, x: 259, y: 827, z: -5, name: "[12/125 items]" };
    w.items["0x753A1A18"] = { data_type: 0, graphic: 0x3e4b, x: 250, y: 827, z: -5 };
    w.boats = {
      "0x753A1A16": {
        facing: 2,
        moving: 2,
        speed: 16,
        x: 255,
        y: 827,
        z: -5,
        t: 1000,
        passengers: ["0x00104A60", "0x753A1A19", "0x753A1A18"],
      },
    };

    const res = classifyMultis(w, "0x00104A60", [256, 826], 1001);
    expect(res.houses).toHaveLength(1);
    expect(res.houses[0]!.serial).toBe("0x4034A8E1");
    expect(res.ships).toHaveLength(2);
    expect(res.ownShip?.serial).toBe("0x753A1A16");
    expect(res.ownShip?.facing).toBe(2);
    expect(res.ownShip?.speedTps).toBeCloseTo(6.25, 2);
    expect(res.ownShip?.holdPos).toEqual([259, 827]);
    expect(res.ownShip?.tillermanPos).toEqual([250, 827]);
  });

  it("parses Spyglass 0xAC42384C continuous-tracking contacts, hues, radii, and midpoints", () => {
    const spy = parseSpyglassGump(SAMPLE_SPYGLASS_GUMP, { x: 1000, y: 500, z: -2, t: 100 }, 104);
    expect(spy.continuous).toBe(true);
    expect(spy.playerRadius).toBe(82);
    expect(spy.otherRadius).toBe(164);
    expect(spy.stale).toBe(false);
    expect(spy.hits).toHaveLength(3);

    expect(spy.hits[0]).toMatchObject({ kind: "fishing_spot", distance: 60, dirShort: "N" });
    expect(spy.hits[0]!.estX).toBeCloseTo(1000, 3);
    expect(spy.hits[0]!.estY).toBeCloseTo(440, 3);

    expect(spy.hits[1]).toMatchObject({ kind: "player_unknown", name: "a galleon", distance: 52, dirShort: "E" });
    expect(spy.hits[1]!.estX).toBeCloseTo(1052, 3);
    expect(spy.hits[1]!.estY).toBeCloseTo(500, 3);

    expect(spy.hits[2]).toMatchObject({ kind: "npc_ship", shortName: "raider SotL", distance: 96, dirShort: "SW" });

    // Staleness past 15s
    const staleSpy = parseSpyglassGump(SAMPLE_SPYGLASS_GUMP, { x: 1000, y: 500, z: -2, t: 100 }, 120);
    expect(staleSpy.stale).toBe(true);

    // Friendly/infamous player ship hues & boss fallback
    expect(classifySpyglassHit(5363, 68, "friendly sloop")).toBe("player_friendly");
    expect(classifySpyglassHit(5363, 38, "red dreadnought")).toBe("player_infamous");
    expect(classifySpyglassHit(9999, 2500, "kraken boss")).toBe("boss");
  });

  it("deduplicates Spyglass radar hits against exact tracked arrow and visible ships", () => {
    const origin = { x: 1000, y: 500, z: -2, t: 100 };
    const spy = parseSpyglassGump(SAMPLE_SPYGLASS_GUMP, origin, 102);
    const arrow = { arrow_id: 1, serial: "0x00104A60", x: 1004, y: 442, z: -5, text: "[Spyglass] A Fishing Spot" };
    expect(radarHitMatchesExact(spy.hits[0]!, origin, arrow, [])).toBe(true);
    expect(radarHitMatchesExact(spy.hits[1]!, origin, arrow, [])).toBe(false);

    const visibleNpc = [
      { serial: "0x742B4858", id: 0x4c, x: 932, y: 568, facing: 0, own: false, speedTps: 0, movingDir: null, label: "raider" },
    ];
    expect(radarHitMatchesExact(spy.hits[2]!, origin, null, visibleNpc)).toBe(true);
  });

  it("parses Ship HUD hotbars, crew HP, castaway escort, and Ship's Hold loot", () => {
    const w = emptyWorld();
    w.items["0x753A1A16"] = { data_type: 2, graphic: 0x0d, x: 255, y: 827, z: -5 };
    w.items["0x753A1A19"] = { data_type: 0, graphic: 0x3eb9, x: 259, y: 827, z: -5, name: "[12/125 items]" };
    w.items["0x753EC32B"] = { container: "0x753A1A19", graphic: 0x0eed, amount: 6861 };
    w.items["0x753EC32C"] = { container: "0x753A1A19", graphic: 0x0f33, amount: 6680 };
    w.items["0x75412B85"] = { container: "0x753A1A19", graphic: 0x44d1, amount: 18 };
    w.mobiles["0x0085A2ED"] = { name: "Yenene", hits: 1100, hits_max: 1220, x: 255, y: 827, z: -2 };
    w.mobiles["0x008128D3"] = { name: "Kelsey the castaway", x: 256, y: 827, z: -2, notoriety: 7 };
    w.labels = { "0x008128D3": "Kelsey (Corpse Creek)" };
    w.boats = {
      "0x753A1A16": {
        facing: 2,
        moving: 2,
        speed: 16,
        x: 255,
        y: 827,
        z: -5,
        t: 1000,
        passengers: ["0x00104A60", "0x0085A2ED", "0x008128D3", "0x753A1A19"],
      },
    };
    w.gumps = [
      {
        serial: "0x1",
        gump_id: `0x${GUMP_SHIP_STATUS.toString(16)}`,
        x: 10,
        y: 10,
        layout: "",
        lines: ["Prom Night", "Hull", "2961/3290", "90%", "Sails", "2670/2809", "95%", "Guns", "2869/2869", "100%"],
        open: true,
        compressed: true,
        responses: 0,
      },
      {
        serial: "0x2",
        gump_id: `0x${GUMP_SHIP_ABILITIES.toString(16)}`,
        x: 10,
        y: 10,
        layout: "",
        lines: ["No Ability Installed", "2m 26s"],
        open: true,
        compressed: true,
        responses: 0,
      },
      {
        serial: "0x3",
        gump_id: `0x${GUMP_SHIP_CONTROLS.toString(16)}`,
        x: 10,
        y: 10,
        layout: "",
        lines: ["Targeting Mode", "Sails", "0"],
        open: true,
        compressed: true,
        responses: 0,
      },
      {
        serial: "0x4",
        gump_id: `0x${GUMP_SHIP_CREW.toString(16)}`,
        x: 10,
        y: 230,
        layout: "",
        lines: ["Yenene", "Bess"],
        open: true,
        compressed: true,
        responses: 0,
      },
      SAMPLE_SPYGLASS_GUMP,
    ];

    const { ownShip } = classifyMultis(w, "0x00104A60", [256, 826], 1001);
    const hud = parseShipHud(w, "0x00104A60", [256, 826], 1001, ownShip);
    expect(hud).not.toBeNull();
    expect(hud!.name).toBe("Prom Night");
    expect(hud!.hull).toEqual({ cur: 2961, max: 3290, pct: 90 });
    expect(hud!.sails).toEqual({ cur: 2670, max: 2809, pct: 95 });
    expect(hud!.repairStatus).toBe("2m 26s");
    expect(hud!.targetingMode).toBe("Sails");
    expect(hud!.crew[0]).toEqual({ name: "Yenene", serial: "0x0085A2ED", hp: 1100, hpMax: 1220 });
    expect(hud!.castaway).toEqual({ serial: "0x008128D3", name: "Kelsey the castaway", town: "Corpse Creek" });
    expect(hud!.hold).toMatchObject({ itemCount: 12, itemCap: 125, gold: 6861, doubloons: 6680, fishCount: 18 });
    expect(hud!.spyglass?.hits).toHaveLength(3);
  });

  it("clusters in-view Fishing Spots, detects 3x3 nets, and handles ocean world wrap distance", () => {
    const w = emptyWorld();
    w.items["0x7565718A"] = { graphic: 0x0dca, x: 262, y: 829, z: -5 };
    w.items["0x75657187"] = { graphic: 0x0dd2, x: 261, y: 828, z: -5 };
    w.items["0x74D5E7E6"] = { graphic: 0x683e, x: 262, y: 828, z: -6 };
    w.items["0x74D5E7EB"] = { graphic: 0x683b, x: 263, y: 830, z: -5 };
    w.items["0x74D5E7E7"] = { graphic: 0x685f, x: 263, y: 827, z: -5 }; // nearby decor absorbed

    const ov = detectFishingOverlay(w, null);
    expect(ov.netTiles).toHaveLength(2);
    expect(ov.netCenter).toEqual([262, 829]);
    expect(ov.spots).toHaveLength(1);
    expect(ov.absorbedSerials.has("0x74D5E7E7")).toBe(true);

    expect(oceanDistance([4690, 325], [30, 325])).toEqual({ tiles: 40, wrapped: true });
    expect(oceanDistance([256, 826], [262, 829])).toEqual({ tiles: 7, wrapped: false });
  });

  it("filters land NPCs in boat mode while preserving castaways, crew, monsters, and ocean bearings", () => {
    // Land invulnerable NPCs (notoriety 7, off-boat, not castaway) are hidden
    expect(isBoatLandNpc(7, "Amiel the stablemaster", false)).toBe(true);
    expect(isBoatLandNpc(7, "oAOGo the dockmaster", false)).toBe(true);
    // Castaways (even off-boat on wreckage) and anyone carried aboard a ship are kept
    expect(isBoatLandNpc(7, "Kelsey the castaway", false)).toBe(false);
    expect(isBoatLandNpc(7, "Kelsey the castaway", true)).toBe(false);
    expect(isBoatLandNpc(7, "Some NPC", true)).toBe(false);
    // Non-invulnerable mobiles (crew, players, sea monsters, enemy ship crew) are kept
    expect(isBoatLandNpc(2, "Yenene", false)).toBe(false);
    expect(isBoatLandNpc(3, "sea serpent", false)).toBe(false);
    expect(isBoatLandNpc(6, "PK player", false)).toBe(false);

    // Compass bearing handles normal and East-West ocean wrap directions
    expect(compassBearing([1000, 1000], [1000, 900])).toBe("N");
    expect(compassBearing([1000, 1000], [1100, 1100])).toBe("SE");
    expect(compassBearing([4680, 500], [20, 500])).toBe("E");
    expect(compassBearing([20, 500], [4680, 500])).toBe("W");
  });

  it("triggers player-ship alarm on new contact, count rise, close-in <=60t, and re-arms after 15s clear", () => {
    const mkHit = (kind: SpyglassHit["kind"], distance: number, name = "a galleon"): SpyglassHit => ({
      name,
      shortName: name,
      kind,
      distance,
      direction: "Southwest",
      dirShort: "SW",
      angleRad: 0,
      icon: 5363,
      hue: kind === "player_unknown" ? 1256 : 2102,
      estX: 100,
      estY: 100,
    });
    let st = { active: false, count: 0, closest: null as number | null, lastSeenT: null as number | null };

    // NPC and friendly player ships do not fire the alarm
    let r = stepPlayerShipAlarm(st, [mkHit("npc_ship", 40), mkHit("player_friendly", 50)], 100);
    expect(r.fire).toBe(false);
    st = r.next;

    // First unknown player ship fires immediately
    r = stepPlayerShipAlarm(st, [mkHit("player_unknown", 152)], 106);
    expect(r.fire).toBe(true);
    st = r.next;

    // Next 6s scan still seeing the same ship >60t does NOT spam
    r = stepPlayerShipAlarm(st, [mkHit("player_unknown", 119)], 112);
    expect(r.fire).toBe(false);
    st = r.next;

    // Crossing inside 60 tiles triggers urgent re-alert
    r = stepPlayerShipAlarm(st, [mkHit("player_unknown", 55)], 118);
    expect(r.fire).toBe(true);
    st = r.next;

    // Second player ship appearing triggers again
    r = stepPlayerShipAlarm(st, [mkHit("player_unknown", 55), mkHit("player_infamous", 90, "a carrack")], 124);
    expect(r.fire).toBe(true);
    st = r.next;

    // Brief 6s gap keeps active, then >=15s clear re-arms
    r = stepPlayerShipAlarm(st, [], 130);
    expect(r.fire).toBe(false);
    st = r.next;
    r = stepPlayerShipAlarm(st, [], 140);
    expect(r.fire).toBe(false);
    st = r.next;
    r = stepPlayerShipAlarm(st, [mkHit("player_unknown", 140)], 146);
    expect(r.fire).toBe(true);
  });
});
