import { describe, expect, it } from "bun:test";
import {
  COMPASS_ANGLES,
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
  matchTracks,
  oceanDistance,
  overSeam,
  parseShipHud,
  parseShipRepairStatus,
  parseSpyglassGump,
  radarHitMatchesExact,
  seamTile,
  skillBar,
  spotShownExactly,
  stepPlayerShipAlarm,
  trackChips,
  trackHeading,
  type PlayerShipAlarmState,
  type SpyglassHit,
  ghostHull,
} from "./boating.ts";
import { bankMeter, fishingPhase, salvageMeter } from "./fishingjob.ts";
import captured from "./fixtures/boating_gumps.json";
import type { BeliefTrack, FisherState, Gump, Snapshot } from "./types.ts";

/** A gump as the server sent it (fixtures/boating_gumps.json: live captures 20261230_*). */
function capturedGump(id: number, g: { lines: string[]; layout: string }): Gump {
  return { serial: "0x081F34DD", gump_id: `0x${id.toString(16)}`, x: 20, y: 30, open: true, compressed: true, responses: 0, lines: g.lines, layout: g.layout };
}

const HOTBARS = captured.ship_abilities_0x69C42589;
const SPYGLASS = captured.spyglass_0xAC42384C;
/** The 8-row gump's rows as harness/fishing_spot.py parse_spyglass_gump reads them (JSON widens `kind` to string). */
type SpyglassRow = Pick<SpyglassHit, "kind" | "name" | "distance" | "direction" | "icon" | "hue">;
const EIGHT_ROWS = SPYGLASS.eight_rows.rows as SpyglassRow[];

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
    w.items["0x753A1A19"] = { data_type: 0, graphic: 0x3e65, x: 259, y: 827, z: -5, name: "[12/125 items]" };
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

  it("finds the Ship's Hold whichever way the ship faces", () => {
    // Hatch graphic and offset from the ship per facing, as capture 20261230_233551 has them (multi 0x0C..0x0F)
    const facings: Array<[facing: number, multi: number, hatch: number, dx: number, dy: number]> = [
      [0, 0x0c, 0x3eae, 0, -4],
      [2, 0x0d, 0x3e65, 4, 0],
      [4, 0x0e, 0x3eb9, 0, 4],
      [6, 0x0f, 0x3e93, -4, 0],
    ];
    for (const [facing, multi, hatch, dx, dy] of facings) {
      const w = emptyWorld();
      w.self.x = 3430;
      w.self.y = 2628;
      w.items["0x76416B22"] = { data_type: 2, graphic: multi, x: 3429, y: 2629, z: -5 };
      w.items["0x76416B25"] = { data_type: 0, graphic: hatch, x: 3429 + dx, y: 2629 + dy, z: -5, name: "[7/125 items]" };
      w.items["0x753EC32B"] = { container: "0x76416B25", graphic: 0x0eed, amount: 500 };
      w.boats = {
        "0x76416B22": { facing, moving: facing, speed: 16, x: 3429, y: 2629, z: -5, t: 1000, passengers: ["0x00104A60", "0x76416B25"] },
      };
      const { ownShip } = classifyMultis(w, "0x00104A60", [3430, 2628], 1001);
      expect(ownShip?.holdPos).toEqual([3429 + dx, 2629 + dy]);
      const hud = parseShipHud(w, "0x00104A60", [3430, 2628], 1001, ownShip);
      expect(hud?.hold).toMatchObject({ serial: "0x76416B25", itemCount: 7, itemCap: 125, gold: 500 });

      // Before the first 0xF6 lists the ship's parts, the hatch is found on the deck
      w.boats = {};
      const early = classifyMultis(w, "0x00104A60", [3430, 2628], 1001);
      expect(early.ownShip?.holdPos).toEqual([3429 + dx, 2629 + dy]);
      expect(parseShipHud(w, "0x00104A60", [3430, 2628], 1001, early.ownShip)?.hold?.serial).toBe("0x76416B25");
    }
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
    expect(classifySpyglassHit(5363, 68)).toBe("player_friendly");
    expect(classifySpyglassHit(5363, 38)).toBe("player_infamous");
    expect(classifySpyglassHit(9999, 2500)).toBe("boss");
  });

  it("classes every Spyglass row as the table shared with harness/test_boat_alarm.py says", () => {
    // fixtures/boating_gumps.json spyglass_row_classes: the Python test holds boat_alarm.py's hue sets to the same
    // table (and the two copies of the file to each other), so the sides cannot drift apart unnoticed
    const { hue_range, ship_hues, rows } = captured.spyglass_row_classes;
    const kindOf = new Map<number, string>();
    for (const [kind, hues] of Object.entries(ship_hues)) for (const hue of hues) kindOf.set(hue, kind);
    const wrong: number[] = [];
    for (let hue = hue_range[0]!; hue <= hue_range[1]!; hue++) {
      if (classifySpyglassHit(5363, hue) !== (kindOf.get(hue) ?? "player_unknown")) wrong.push(hue);
    }
    expect(wrong).toEqual([]);
    // A ship icon is a ship whatever its hue (2603 is the fishing spots' blue); any other icon never is
    expect(rows.map((r): string => classifySpyglassHit(r.icon, r.hue))).toEqual(rows.map((r) => r.kind));
  });

  it("parses the rows of a captured Spyglass gump as the Python parser does", () => {
    // 8 rows whose equal strings share a line; `rows` is harness/fishing_spot.py parse_spyglass_gump's reading
    const spy = parseSpyglassGump(capturedGump(GUMP_SPYGLASS, SPYGLASS.eight_rows), { x: 1000, y: 500, z: -2, t: 100 }, 104);
    expect(spy.hits.map(({ kind, name, distance, direction, icon, hue }): SpyglassRow => ({ kind, name, distance, direction, icon, hue }))).toEqual(
      EIGHT_ROWS,
    );
    expect(spy.hits).toHaveLength(8);
    expect(spy.continuous).toBe(true);
    expect([spy.playerRadius, spy.otherRadius]).toEqual([82, 164]);
  });

  it("parses Spyglass rows past the 20th and rows laid out with croppedtext at any x", () => {
    const lines: string[] = [];
    const layout: string[] = [];
    for (let i = 0; i < 24; i++) {
      const y = 40 + i * 50;
      const hue = i === 22 ? 1256 : 2102;
      lines.push(i === 22 ? "a galleon" : `a small raider ship ${i}`, `${30 + i} Tiles ${i % 2 ? "West" : "North"}`);
      layout.push(`{ tilepic 33 ${y + 11} 5365 }{ button 71 ${y + 13} 2118 2117 1 0 ${100 + i} }{ tilepic 82 ${y + 12} 5357 }`);
      layout.push(`{ tilepichue 145 ${y + 5} 5363 ${hue} }{ text 197 ${y} ${hue} ${2 * i} 18 0 1 0 0 0 }{ text 197 ${y + 20} ${hue} ${2 * i + 1} 18 0 1 0 0 0 }`);
    }
    const spy = parseSpyglassGump(capturedGump(GUMP_SPYGLASS, { lines, layout: layout.join("") }), null, null);
    expect(spy.hits).toHaveLength(24);
    expect(spy.hits[22]).toMatchObject({ kind: "player_unknown", name: "a galleon", distance: 52, dirShort: "N" });
    expect(spy.hits[23]).toMatchObject({ kind: "npc_ship", distance: 53, dirShort: "W" });

    // The layout harness/boat_alarm.py and fishing_spot.py also read: icon at x 40, croppedtext name, no buttons
    const cropped = capturedGump(GUMP_SPYGLASS, {
      lines: ["Spyglass", "a ship of the line", "75 Tiles East", "a fishing spot", "120 Tiles South"],
      layout:
        "{ tilepic 40 60 5363 }{ croppedtext 110 60 160 20 38 1 }{ text 110 78 2036 2 }" +
        "{ tilepic 40 104 28837 }{ croppedtext 110 104 160 20 2603 3 }{ text 110 122 2036 4 }",
    });
    expect(parseSpyglassGump(cropped, null, null).hits.map((h) => [h.kind, h.name, h.distance, h.dirShort, h.hue])).toEqual([
      ["player_infamous", "a ship of the line", 75, "E", 38],
      ["fishing_spot", "a fishing spot", 120, "S", 2603],
    ]);
  });

  it("reads Ship Repair's status from the repair control, not from an ability's line", () => {
    const status = (g: { lines: string[]; layout: string }) => parseShipRepairStatus(capturedGump(GUMP_SHIP_ABILITIES, g));
    // Mariner's Fortune on cooldown, repair ready: lines [..., "3m 42s", "Ready"]
    expect(HOTBARS.fortune_cooldown_repair_ready.lines).toEqual(["No Ability Installed", "Mariner's Fortune", "3m 42s", "Ready"]);
    expect(status(HOTBARS.fortune_cooldown_repair_ready)).toBe("Ready");
    // Mariner's Fortune ready, repair on cooldown: lines [..., "Ready", "36s"]
    expect(HOTBARS.fortune_ready_repair_cooldown.lines).toEqual(["No Ability Installed", "Mariner's Fortune", "Ready", "36s"]);
    expect(status(HOTBARS.fortune_ready_repair_cooldown)).toBe("36s");
    // Both ready share the one "Ready" line; both cooling down; no ability installed
    expect(status(HOTBARS.fortune_ready_repair_ready)).toBe("Ready");
    expect(status(HOTBARS.fortune_cooldown_repair_cooldown)).toBe("2m 9s");
    expect(status(HOTBARS.none_installed_repair_ready)).toBe("Ready");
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
    w.items["0x753A1A19"] = { data_type: 0, graphic: 0x3e65, x: 259, y: 827, z: -5, name: "[12/125 items]" };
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
      capturedGump(GUMP_SHIP_ABILITIES, HOTBARS.fortune_ready_repair_cooldown),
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
    expect(hud!.repairStatus).toBe("36s");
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

    expect(oceanDistance([256, 826], [262, 829])).toEqual({ tiles: 7, wrapped: false });
  });

  it("marks the Fishing Spot props the runner throws at (harness/fishing_spot.py find_spot_target)", () => {
    // Props seen in capture 20261230_233551: a spot's items float anywhere up to z 3
    const w = emptyWorld();
    w.items["0x78C2A001"] = { graphic: 0x34ac, x: 207, y: 1757, z: 0 };
    w.items["0x78C2A002"] = { graphic: 0x0e77, x: 224, y: 1750, z: 2 };
    w.items["0x78C2A003"] = { graphic: 0x99b1, x: 460, y: 1128, z: -1 };
    w.items["0x78C2A004"] = { graphic: 0x6bf5, x: 700, y: 900, z: -5 };
    w.items["0x78C2A005"] = { graphic: 0x1f03, x: 900, y: 900, z: -5, name: "a fishing spot" };
    w.items["0x78C2A006"] = { graphic: 0x0e77, x: 3589, y: 3259, z: 5 }; // a barrel on a dock
    const ov = detectFishingOverlay(w, null);
    expect(ov.spots.map((s) => s.serial).sort()).toEqual(["0x78C2A001", "0x78C2A002", "0x78C2A003", "0x78C2A004", "0x78C2A005"]);
    expect(ov.absorbedSerials.has("0x78C2A006")).toBe(false);
  });

  it("measures across the East-West seam with the 4668-tile wrap of harness/ocean_nav.py", () => {
    // x 4699 steps to x 31: 4690 -> 4699 is 9 tiles, the seam, 31 -> 40 is 9 more (test_ocean_nav wrap_dx == 18)
    expect(oceanDistance([4690, 325], [40, 325])).toEqual({ tiles: 18, wrapped: true });
    expect(oceanDistance([40, 325], [4690, 325])).toEqual({ tiles: 18, wrapped: true });
    expect(oceanDistance([4690, 325], [30, 325])).toEqual({ tiles: 8, wrapped: true });
    // Half the wrap is the farthest two points can be: 2334 tiles apart is not across the seam, 2335 is
    expect(oceanDistance([100, 500], [2434, 500])).toEqual({ tiles: 2334, wrapped: false });
    expect(oceanDistance([100, 500], [2435, 500])).toEqual({ tiles: 2333, wrapped: true });
    expect(compassBearing([100, 500], [2435, 500])).toBe("W");
  });

  it("measures across the North-South seam with the 6081-tile wrap of harness/ocean_nav.py", () => {
    // y 30 steps to y 6111 (live 2027-01-02 02:12:33): 50 -> 30 is 20 tiles, the seam, 6111 -> 6091 is 20 more
    expect(oceanDistance([4176, 50], [4176, 6091])).toEqual({ tiles: 40, wrapped: true });
    expect(oceanDistance([4690, 50], [40, 6091])).toEqual({ tiles: 44, wrapped: true });
    expect(oceanDistance([4176, 100], [4176, 3100])).toEqual({ tiles: 3000, wrapped: false });
    expect(compassBearing([4176, 50], [4176, 6091])).toBe("N");
    expect(compassBearing([4176, 6091], [4176, 50])).toBe("S");
    // the course line breaks there and nowhere else
    expect(overSeam([4176, 34], [4174, 6110])).toBe(true);
    expect(overSeam([4176, 34], [4176, 3000])).toBe(false);
  });

  it("gives every intent kind of the fishing runner its own phase", () => {
    const phase = (kind: string) => fishingPhase({ text: "", kind, loop: "fishing", since: 0 });
    expect(["travel", "launch", "sail", "to_spot", "fish", "fight", "loot_corpse", "evade", "castaway", "to_dock", "dock"].map(phase)).toEqual([
      "travel",
      "launch",
      "sail",
      "to_spot",
      "fish",
      "fight",
      "loot",
      "evade",
      "castaway",
      "to_dock",
      "dock",
    ]);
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
    let st: PlayerShipAlarmState = { active: false, count: 0, closest: null, lastSeenT: null };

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

  it("rings for a new player ship when another leaves in the same scan", () => {
    const idle: PlayerShipAlarmState = { active: false, count: 0, closest: null, lastSeenT: null };
    const run = (scans: SpyglassHit[][]) => {
      let st = idle;
      return scans.map((hits, i) => {
        const r = stepPlayerShipAlarm(st, hits, 100 + 6 * i);
        st = r.next;
        return r.fire;
      });
    };
    // An orange ship 50 t north leaves as a red one arrives 55 t south: one contact before, one after
    expect(
      run([
        [mkHit("player_unknown", 50, "a carrack", "North")],
        [mkHit("player_infamous", 55, "a carrack", "South")],
        [mkHit("player_infamous", 52, "a carrack", "South")],
      ]),
    ).toEqual([true, true, false]);
    // Same hue, another ship type
    expect(run([[mkHit("player_unknown", 120, "a galleon", "West")], [mkHit("player_unknown", 130, "a carrack", "West")]])).toEqual([true, true]);
    // A red ship appears beside a known orange one, which stays
    const orange = mkHit("player_unknown", 54, "a galleon", "South");
    expect(run([[orange], [orange], [orange, mkHit("player_infamous", 75, "a ship of the line", "East")], [orange, mkHit("player_infamous", 75, "a ship of the line", "East")]])).toEqual([
      true,
      false,
      true,
      false,
    ]);
    // One of two orange ships gives way to a red one
    const west = mkHit("player_unknown", 90, "a galleon", "West");
    const east = mkHit("player_unknown", 140, "a carrack", "East");
    expect(run([[west, east], [west, east], [west, mkHit("player_infamous", 150, "a galleon", "North")]])).toEqual([true, false, true]);
    // The same name where the known ship cannot be 6 s on (at least 205 tiles away), then that ship sailing on
    expect(
      run([
        [mkHit("player_unknown", 150, "a galleon", "Southwest")],
        [mkHit("player_unknown", 140, "a galleon", "Northeast")],
        [mkHit("player_unknown", 118, "a galleon", "North")],
        [mkHit("player_unknown", 151, "a galleon", "Northwest")],
      ]),
    ).toEqual([true, true, false, false]);
    // A second ship closing inside 60 tiles beside one already there
    expect(
      run([
        [mkHit("player_unknown", 40, "a galleon", "North"), mkHit("player_unknown", 100, "a carrack", "East")],
        [mkHit("player_unknown", 42, "a galleon", "North"), mkHit("player_unknown", 58, "a carrack", "East")],
      ]),
    ).toEqual([true, true]);
  });

  /** The indexes of the scans that ring: each scan is the orange ships [name, distance, direction] of one
   *  Continuous Search refresh, 6 s after the one before. */
  function ringScans(scans: Array<Array<[name: string, distance: number, direction: string]>>): number[] {
    let st: PlayerShipAlarmState = { active: false, count: 0, closest: null, lastSeenT: null };
    const rang: number[] = [];
    scans.forEach((rows, i) => {
      const r = stepPlayerShipAlarm(st, rows.map(([name, distance, direction]) => mkHit("player_unknown", distance, name, direction)), 100 + 6 * i);
      st = r.next;
      if (r.fire) rang.push(i);
    });
    return rang;
  }
  const galleons = (...at: Array<[distance: number, direction: string]>) =>
    at.map(([distance, direction]): [string, number, string] => ["a galleon", distance, direction]);

  it("rings for a ship taking a departed one's place a scan later", () => {
    // The galleon 150 t east leaves; a scan later another shows 140 t south
    expect(ringScans([galleons([70, "North"], [150, "East"]), galleons([70, "North"]), galleons([70, "North"], [140, "South"])])).toEqual([0, 2]);
    // ...or where the departed one could be: more threats than the last scan showed rings all the same
    expect(ringScans([galleons([70, "North"], [150, "East"]), galleons([70, "North"]), galleons([70, "North"], [140, "East"])])).toEqual([0, 2]);
    // A lone contact that misses one scan and is back where it was stays quiet
    expect(ringScans([galleons([143, "Southeast"]), [], galleons([143, "Southeast"])])).toEqual([0]);
    expect(ringScans([galleons([50, "North"]), [], galleons([48, "North"])])).toEqual([0]);
  });

  it("rings for another ship already inside 60 tiles", () => {
    expect(ringScans([galleons([50, "North"]), [], galleons([45, "South"])])).toEqual([0, 2]);
    expect(ringScans([galleons([50, "North"]), galleons([50, "South"])])).toEqual([0, 1]);
    expect(ringScans([galleons([50, "North"]), galleons([55, "West"])])).toEqual([0, 1]);
    // The same ship passing close by swings through the compass without ringing again (capture 233551)
    const pass: Array<[number, string]> = [[33, "Northwest"], [8, "West"], [19, "Northwest"], [37, "Northeast"], [50, "East"], [61, "Southeast"]];
    expect(ringScans(pass.map((at) => galleons(at)))).toEqual([0]);
  });

  it("rings once for a contact hovering at 60 tiles", () => {
    // A galleon steady at 40 t and a carrack wobbling between 61 and 60 t: its first sighting, its first crossing
    const scans = Array.from({ length: 8 }, (_, i): Array<[string, number, string]> => [
      ["a galleon", 40, "North"],
      ["a carrack", 61 - (i % 2), "East"],
    ]);
    expect(ringScans(scans)).toEqual([0, 1]);
    // Alone: rings again only after it has been out past 70 tiles
    expect(ringScans([61, 60, 61, 60, 75, 58].map((d) => galleons([d, "East"])))).toEqual([0, 1, 5]);
  });

  it("rings on the captured player-ship pass where harness/boat_alarm.py does", () => {
    // Capture 20261230_233551: a galleon closes from 115 t to 8 t and passes, one empty scan, a carrack appears
    let st: PlayerShipAlarmState = { active: false, count: 0, closest: null, lastSeenT: null };
    const rang: number[] = [];
    SPYGLASS.player_ship_pass.scans.forEach((scan, i) => {
      const spy = parseSpyglassGump(capturedGump(GUMP_SPYGLASS, scan), { x: 0, y: 0, z: -2, t: scan.t }, scan.t);
      // The effect in App.tsx steps on every render: the same scan again must not ring
      for (const again of [false, true]) {
        const r = stepPlayerShipAlarm(st, spy.hits, scan.t);
        st = r.next;
        if (r.fire) rang.push(again ? 1000 + i : i);
      }
    });
    // 0 first sighting, 4 inside 60 tiles, 12 the carrack, 15 a galleon 151 t NW 6 s after one 118 t NE
    expect(rang).toEqual([0, 4, 12, 15]);
  });
});

function mkTrack(over: Partial<BeliefTrack>): BeliefTrack {
  return {
    id: 1,
    kind: "player_unknown",
    name: "a galleon",
    pos: [1000, 500],
    vel: [0, 0],
    spread: 0.3,
    still: 1,
    distance: 100,
    rows: 3,
    range_rate: null,
    age_s: 1,
    in_view: false,
    tier: null,
    why: "",
    infamy: 0,
    cpa: null,
    cpa_s: null,
    cloud: [],
    ...over,
  };
}

describe("ocean belief", () => {
  it("pairs rows with tracks of the same name and kind, nearest distances first, each track once", () => {
    const hits = [mkHit("npc_ship", 50, "a medium pirate ship"), mkHit("npc_ship", 90, "a medium pirate ship"), mkHit("player_unknown", 90)];
    const tracks = [
      mkTrack({ id: 1, kind: "npc_ship", name: "a medium pirate ship", distance: 88 }),
      mkTrack({ id: 2, kind: "npc_ship", name: "a medium pirate ship", distance: 70 }),
      mkTrack({ id: 3, kind: "npc_ship", name: "a galleon", distance: 90 }),
    ];
    expect(matchTracks(hits, tracks).map((t) => t?.id ?? null)).toEqual([2, 1, null]);
    // Two rows, one track: the nearer reading has it
    expect(matchTracks(hits, [tracks[0]!]).map((t) => t?.id ?? null)).toEqual([null, 1, null]);
  });

  it("says what the belief adds to a row", () => {
    const texts = (over: Partial<BeliefTrack>) => trackChips(mkTrack(over)).map((c) => c.text);
    expect(texts({})).toEqual(["INF ?"]);
    expect(texts({ tier: "evade", why: "closing, 12 s off", infamy: 4, range_rate: -5.8, spread: 11.6 })).toEqual([
      "EVADE",
      "INF ≥ 4",
      "-5.8/s",
      "±12",
    ]);
    expect(texts({ tier: "watch", range_rate: 2.1 })).toEqual(["WATCH", "INF ?", "+2.1/s"]);
    expect(texts({ kind: "player_friendly", tier: "friendly" })).toEqual([]);
    expect(trackChips(mkTrack({}))[0]!.title).toContain("does not make it safe");
    expect(texts({ kind: "npc_ship", tier: "passive_npc", range_rate: -0.4 })).toEqual(["PASSIVE"]);
    expect(texts({ kind: "npc_ship", tier: "hostile_npc" })).toEqual([]);
    const [evade, infamy] = trackChips(mkTrack({ tier: "evade", why: "red", infamy: 30 }));
    expect(evade!.title).toBe("red");
    expect(infamy!.title).toContain("inferred");
  });

  it("points an arrow 15 s along the course of a ship under way only", () => {
    expect(trackHeading(mkTrack({ vel: [4, -2], still: 0.1 }))).toEqual([1060, 470]);
    expect(trackHeading(mkTrack({ vel: [4, -2], still: 0.6 }))).toBeNull();
    expect(trackHeading(mkTrack({ vel: [0.5, 0.5], still: 0 }))).toBeNull();
  });

  it("carries places across the ocean seam to our side", () => {
    expect(seamTile([40, 500], [4690, 500])).toEqual([4708, 500]);
    expect(seamTile([4690, 500], [40, 500])).toEqual([22, 500]);
    expect(seamTile([1200, 900], [1000, 500])).toEqual([1200, 900]);
    expect(seamTile([4176, 6100], [4176, 40])).toEqual([4176, 19]);
    expect(seamTile([4176, 40], [4176, 6100])).toEqual([4176, 6121]);
  });

  it("leaves a fishing spot to its exact marker, across the seam too", () => {
    const spot = mkTrack({ kind: "fishing_spot", pos: [33, 500] });
    expect(spotShownExactly(spot, [{ x: 4699, y: 503 }])).toBe(true);
    expect(spotShownExactly(spot, [{ x: 60, y: 500 }])).toBe(false);
    expect(spotShownExactly(mkTrack({ kind: "fishing_spot", pos: [4176, 33] }), [{ x: 4176, y: 6111 }])).toBe(true);
    expect(spotShownExactly(mkTrack({ pos: [33, 500] }), [{ x: 33, y: 500 }])).toBe(false);
  });
});

describe("spot skill bar", () => {
  const fisher = (values: Array<number | null>, age_s = 60): FisherState => ({
    skill: null,
    with_fortune: null,
    target: 205,
    fortune: false,
    aspect_full: false,
    net: null,
    parts: (["fishing", "links", "harvest", "ship", "net"] as const).map((part, i) => ({
      part,
      value: values[i]!,
      age_s: values[i] === null ? null : age_s,
    })),
  });

  it("stacks the known parts against the target and names the unknown ones", () => {
    const bar = skillBar(fisher([102.5, null, 8, 20.5, null]))!;
    expect(bar.segments.map((s) => [s.part, Math.round(s.pct * 10) / 10])).toEqual([["fishing", 50], ["harvest", 3.9], ["ship", 10]]);
    expect(bar.unknown).toEqual(["links", "net"]);
    expect(bar.targetPct).toBe(100);
  });

  it("keeps a sum over the target on the bar, with the target inside it", () => {
    const bar = skillBar(fisher([120, 40, 13, 57, 20]))!;
    expect(bar.segments.reduce((n, s) => n + s.pct, 0)).toBeCloseTo(100);
    expect(bar.targetPct).toBeCloseTo(82);
  });

  it("marks parts read over an hour ago, and is nothing without a part", () => {
    expect(skillBar(fisher([120, 40, 13, 57, 20], 3601))!.segments.every((s) => s.old)).toBe(true);
    expect(skillBar(fisher([120, 40, 13, 57, 20], 3600))!.segments.some((s) => s.old)).toBe(false);
    expect(skillBar(fisher([null, null, null, null, null]))).toBeNull();
  });
});

function mkHit(kind: SpyglassHit["kind"], distance: number, name = "a galleon", direction = "Southwest"): SpyglassHit {
  return {
    name,
    shortName: name,
    kind,
    distance,
    direction,
    dirShort: direction,
    angleRad: COMPASS_ANGLES[direction.toLowerCase()]!,
    icon: 5363,
    hue: kind === "player_unknown" ? 1256 : 2102,
    estX: 100,
    estY: 100,
  };
}

describe("ghostHull", () => {
  // multi.mul 0xC..0xF: 5 tiles by 12, the longer end astern
  it("turns with the bow", () => {
    expect(ghostHull([100, 50, 0])).toEqual([98, 45, 103, 57]);
    expect(ghostHull([100, 50, 2])).toEqual([94, 48, 106, 53]);
    expect(ghostHull([100, 50, 4])).toEqual([98, 44, 103, 56]);
    expect(ghostHull([100, 50, 6])).toEqual([95, 48, 107, 53]);
  });
});

describe("salvageMeter", () => {
  it(" stays hidden with no pending salvage and lights up when Touch-and-Go pays", () => {
    expect(salvageMeter({ bank: { aboard: 40_000, salvage: 0, at: 116_000, tng_at: 190_000 } })).toBeNull();
    const m1 = salvageMeter({
      bank: { aboard: 90_000, salvage: 40_000, contracts: 2, at: 116_000, tng_at: 190_000, salv_inc_at: 55_000, tng_dock_s: 15, mode: null },
    })!;
    expect(m1.text).toBe("40k / 100k");
    expect(m1.share).toBeCloseTo(0.4, 2);
    expect(m1.title).toContain("2 contracts");

    // Once Hold already clears the Crate bar, incremental salvage threshold governs upgrading to Touch-and-Go
    const m2 = salvageMeter({
      bank: { aboard: 170_000, salvage: 40_000, upgrades: 1, at: 116_000, tng_at: 190_000, salv_inc_at: 55_000, tng_dock_s: 15, mode: "crate" },
    })!;
    expect(m2.text).toBe("40k / 55k");
    expect(m2.share).toBeLessThan(1);

    const m3 = salvageMeter({
      bank: { aboard: 140_000, salvage: 60_000, contracts: 1, upgrades: 1, at: 116_000, tng_at: 190_000, salv_inc_at: 55_000, tng_dock_s: 15, mode: "tng" },
    })!;
    expect(m3.share).toBe(1);
    expect(bankMeter({ bank: { aboard: 140_000, at: 116_000, dock_s: 15 } })?.share).toBe(1);
  });
});
