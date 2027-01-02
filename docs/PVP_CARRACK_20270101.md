# A player's carrack attacks Prom Night (2027-01-01, 21:14)

The first player attack at sea on record. All times are local, to a tenth of a second where the capture gives it.

- **Capture:** `logs/session_20270101_182223`, window 21:10:15-21:16:10.
- **Runner logs:** `logs/tasks/fishing-20270101-203118-4310.log` (to 21:14:15) and `fishing-20270101-211424-81de.log` (from 21:14:24).
- **Method:** `replay.iter_packets` fed to `WorldRuntime`. Cannon shots are S2C `0xC0`, read with the layout in `harness/world/layouts.py`.
- **Distances** are in tiles on the larger axis between the two ships' origins, as the runner measures them. "Hull gap" is the same measure between the nearest tiles of the two hulls (`hull.hull_tiles`; 1 = touching). Offsets are hers from ours, east and south positive.
- `[INFERENCE]` marks what the capture does not show. "know N" is a fact of the memory store.

## 1. Summary

- **Who:** the player Minevra ("Lady Minevra", title "Maester", guild tag `[F]`, notoriety 5, enemy) with three crew, aboard a carrack (serial `0x4311BB16`). Her ship's name never showed.
- **Where:** at the shore by (487,1202), where Prom Night had lain still since 21:10:29.7.
- **How long:** 24.4 s from the first hit (21:14:13.2) to the last shot at us (21:14:37.5). She followed for some 10 s more and was off the Spyglass by 21:15:01.7.
- **What she did:** came straight alongside, stopped with the hulls touching, and fired two ability salvos of 40 shots each, 18.1 s apart. Her people shot at our crew throughout.
- **Damage to us:** Hull 100 -> 57 %, Sails 100 -> 42 % (73 % after one repair), Guns 100 -> 30 %: 5,926 points in all. Two thirds of it fell in the second salvo, 7.4 s after the restarted runner had begun to steer.
- **People:** Logan lost 2 hits of 120. The crewman Cyrano fell to 22 % (19 % by 21:15:00, from poison). Nobody died.
- **Boarding:** her tillerman called us open to boarding at 21:14:37.0. We were out of boarding reach 1.1 s later. No attempt was seen.
- **Outcome:** we got away under sail. The castaway went home at 21:15:41.6. Our guns never fired.

## 2. The setting

- **Why she lay still.** At 21:10:28.2 the runner turned her to starboard on the way to a Fishing Spot. She ran on south-west and stopped at (487,1202), bow south. Her hull covered (486,1203) and (486,1205), which our map has as land and the server does not mind. No move "fitted" with land under her: "boxed in at 487,1202" (21:10:50). From the `[Stop` at 21:10:29.8 until 21:14:25.1 no steering command was sent, by anyone.
- **What was aboard.** The castaway Brent, bound for Terran, aboard since 20:49:14. **Three** special fishing nets in the Hold. The runner's "10 nets" counts the whole voyage; seven had gone home with the crate of 20:55:24.
- **The ships about.** The carrack had been on the Spyglass since 21:10:18 (108 tiles). NPC ships were listed 76 tiles off and more. A player's galleon appeared at 21:14:01.6, 96 tiles north-east, and never came nearer than 88 during the fight. **Only one foreign ship was ever in view: the carrack.**
- **Gauges before the fight** (21:14:14.6): Hull 3860/3860, Sails 3889/3889, Guns 2869/2869.

## 3. Play by play

### The approach

| Time | Her | Us and the runner |
|---|---|---|
| 21:10:18 | First listed: "a carrack", player, unknown, 108 tiles S | Under way |
| 21:10:30.9 | 73 tiles SW | At rest since 21:10:29.7 |
| 21:10:48.9-21:11:37.0 | Between 87 and 101 tiles SW | "Boxed in" (21:10:50). Nothing logged about her |
| 21:11:43.0-21:13:37.5 | 92 tiles SW in 20 searches running: lying still. An NPC "treasure fleet" is listed 79 tiles SW at the same time | |
| 21:13:43.6 | 102 tiles SW. The treasure fleet is gone from the list | |
| 21:13:49.6 | 96 tiles SW | |
| 21:13:55.6 | 79 tiles S: she has started for us (2.8 tiles a second nearer) | Still nothing logged |
| 21:14:01.6 | **53 tiles S**, 4.3 a second nearer | First alarm: "a carrack 56 tiles off: away over open water, good for 240 s". No command follows: no move fits |
| 21:14:07.6 | 29 tiles SE | |
| 21:14:10.6 | Comes into view at (508,1218), 21 tiles | |
| 21:14:10.8 | (507,1217), +20,+15. Bow N, sailing NW, speed byte 20 (0.22 s a tile) | |
| 21:14:10.8-11.5 | Her people show their names: Hilton, Carissa, Minevra, Francesca | |
| 21:14:12.1 | 14 tiles. No shot | |
| 21:14:13.2 | 9 tiles, still sailing. **First blow:** Minevra hits Cyrano for 94 | |
| 21:14:13.6 | 8 tiles E | "a carrack 8 tiles off: running for Meara, 57 s, 57 s of it in reach of her guns" |
| 21:14:13.9 | At rest at (493,1203), +6,+1, due E, bow N: her port side along ours, **hull gap 1** | (487,1202), bow S |
| 21:14:14.1 | "New crew attack orders received!"; "Ar, we've stopped sir" | |

### Alongside, first salvo

| Time | Her | Us and the runner |
|---|---|---|
| 21:14:15.0 | "Firing glass cannon!" **Salvo 1 begins**, 6 tiles, from the five port guns at x 490, y 1201-1205 | |
| 21:14:15.0-18.9 | 40 shots, eight a gun, about 0.1 s apart (graphics `0x223A`-`0x2249`). Splinters hurt our crew for 2-4 a time | The operator stops the run (21:14:15). Yenene "\*repairs ship\*" (15.3). Gauges at 17.6, after 26 shots: Hull 94, Sails 83, Guns 84 % |
| 21:14:17.1 | "Greater ability ready!" | |
| 21:14:20.6 | | **After salvo 1: Hull 3509 (91 %), Sails 2894 (74 %), Guns 2220 (77 %)** |
| 21:14:15.3-24.4 | Hilton, Carissa (arrows) and Francesca shoot at the crew. Minevra hits Cyrano again for 80 (16.0), 95 (19.4) and 88 (23.2) | Our crew shoot back: Carissa 50 and 47, Hilton 53, Minevra 9-10 a hit |
| 21:14:24 | Still at rest | The run is started again |

### Breaking free, second salvo

| Time | Her | Us and the runner |
|---|---|---|
| 21:14:25.1 | | **`[Backward` from the game client**, not the runner (marked automated: a hotkey or macro, not typed) |
| 21:14:25.4-27.2 | | The runner eats and takes potions between commands; the magic resistance potion works, strength is refused (wait 20 s) |
| 21:14:25.5 | +6,+2 | **First movement:** (487,1201), astern, speed byte 33 (0.35 s a tile) |
| 21:14:25.7, 26.1 | Francesca hits Cyrano for 57 (26.2) | `[Backward`, `[BackwardRight`. "a carrack 0 tiles off: running for Meara" (she is 6 off) |
| 21:14:26.5 | | Bess "\*prayer\*": the crew healed a little |
| 21:14:26.9 | Minevra: Cyrano 94 | `[Stop` at (485,1199) |
| 21:14:27.2 | | `[Backward` from the client again: two tiles astern |
| 21:14:28.0, 28.7 | | `[Forward` (three tiles back toward her and the shore), `[Stop` |
| 21:14:28.6 | | Logan "\*repairs sails\*" (button pressed 28.5) |
| 21:14:28.7 | Under way again, NE then NW | (485,1200), she 9 tiles E |
| 21:14:29.1 | **"Cannons ready!"** | |
| 21:14:29.3, 29.8 | 11, then 8 tiles | `[Backward`, `[Stop`: one tile made |
| 21:14:30.1 | At rest at (492,1196), 7 tiles, hull gap 2 | |
| 21:14:30.4 | Minevra: Cyrano 94 (30.7). Carissa: Yenene 49 | `[TurnLeft`: **refused, "Ar, can't turn sir"** (30.9). Her hull lay on three tiles the turn needed. "helm stall 1" (31) |
| 21:14:31.7, 32.3 | Hilton: Yenene 44 (32.3) | `[Backward`, `[BackwardRight`: four tiles N and NW |
| 21:14:33.1 | "Firing flak cannons!" **Salvo 2 begins**, 9 tiles, she at (492,1196), due E | (483,1196) |
| 21:14:33.1-37.1 | 40 shots (`0x0E73`) from the port guns, she sailing NE, NW and W beside us, 7-12 tiles. 28 strike (`0x54E3`), 7 splash (`0x352D`), 5 show no end | `[Stop` 33.4, `[ForwardLeft` 33.9, `[BackwardRight` 34.4, `[Stop` 35.1: back where she was at (483,1196) |
| 21:14:34.7 | Minevra: Cyrano 99 | |
| 21:14:35.3 | "Minevra is attacking you!" Logan hit for 1 | Logan starts a bandage on himself (35.6) |
| 21:14:35.7 | | Gauges after 25 shots: Hull 68, Sails 53, Guns 47 % |
| 21:14:35.8 | 8 tiles | `[TurnLeft`: **done at 36.3**, bow E |
| 21:14:36.3-36.4 | (490,1189), +7,-7. "Ar, we've stopped sir." **Hull gap 1** | Logan strikes Minevra once, 8 |
| 21:14:36.6 | | `[ForwardRight`. First step 36.9, speed byte 18 (0.20 s a tile) |
| 21:14:36.7 | Francesca: Bess 56. Logan hit for 1 | |
| 21:14:37.0 | **"Their guns are now damaged enough that we can attempt to board them!"** | (484,1197), hull gap 1 |
| 21:14:37.1 | Last shot of salvo 2, 9 tiles | |
| 21:14:37.5 | Carissa's last arrow, the last shot of the fight | (log, 21:14:37) "a carrack 13 tiles off: away over open water, good for 240 s" |
| 21:14:38.1 | Still at rest | (490,1203), 14 tiles, hull gap 5: **out of boarding reach** (4) |
| 21:14:38.7 | | **After salvo 2: Hull 2206 (57 %), Sails 1623 (42 %), Guns 863 (30 %)**. "You are no longer entangled." |

### The chase

| Time | Her | Us and the runner |
|---|---|---|
| 21:14:38.6-41.5 | Turns bow E and follows SE, 0.22 s a tile, 16-18 tiles behind. No shot | SE, 0.20 s a tile |
| 21:14:39.2 | | "Sails repaired for 1213 hit points (2836/3889)", 73 %. Speed byte 16 from 39.5 |
| 21:14:41.1, 41.9 | | `[TurnRight`, `[Forward`: bow S, due S along x 507 |
| 21:14:43.7 | Spyglass: 24 tiles N | |
| 21:14:44.7-46.6 | In view at (517,1216), sailing S to (517,1225), 20-22 tiles | (507,1236) to (507,1247) |
| 21:14:49.7 | Spyglass: 29 tiles NE | `[ForwardRight` 47.7: SW |
| 21:14:55.7 | **Spyglass: 83 tiles NE.** We made 33 tiles south in those 6 s, so she had gone the other way | `[Forward` 51.2, `[TurnRight` 56.0 |
| 21:15:01.7 | Not listed any more | Castaway's errand taken up again (21:15:02) |
| 21:15:41.6 | | Brent: "Thank the gods, I've arrived home!" |
| 21:16:05 | | "We're clear of the fray!" |

### Those aboard her

| Name | Notoriety | Shown as | Seen doing |
|---|---|---|---|
| Minevra, `0x273C80` | 5 (enemy) | "Lady Minevra", "Maester", guild `[F]` | A bolt (`0x79C2`) at Cyrano every 2.8-4.0 s: 7 hits, 644. The cannon splinters are credited to her too. Healed twice, from 82 to 110 and from 93 to 120 hits |
| Hilton, `0xA75FF` | 3 (gray) | "[Crewmember]" | Arrows, 44 and 52 |
| Carissa, `0xA7603` | 3 | "[Crewmember]" | Arrows, 44 and 49. Poison on Cyrano, 15 and later 1 every 5 s |
| Francesca, `0xA75FE` | 3 | "[Crewmember]" | Bolts, 56-59 |

- **Boarding:** none of them was ever listed aboard Prom Night, and no line told of an attempt. All four kept to their own deck.
- **Crew losses:** Cyrano 1,068 points, Yenene 205, Bess 190 (sums of the damage numbers).
- **Hers:** 59 on Minevra, 108 on Hilton, 97 on Carissa. Nothing was done to her ship.
- The start of the "entangled" effect is not in the events read.

## 4. Numbers, against what the code assumes

| What | Measured | Assumed | Verdict |
|---|---|---|---|
| Her speed | Byte 20, 0.22 s a tile. Over ground 14 tiles in 3.17 s = 4.4 a second in, 4.45 in the chase | `ocean_belief.SPEED_TPS["carrack"]` 4.55. Until she is in view `ocean_fields.UPGRADED` 1.15 makes it 5.2. `player_ships.types` carrack 21 | Right: a carrack without speed upgrades. `hunters.types` has **no carrack** at all |
| Our speed | Undamaged 5.7 a second; 4.9 at 42 % Sails; 5.4 at 73 %. Astern 0.35 s a tile, 2.9 a second | Speed read live. `ship.sail_damage_slow` 0.25 gives bytes 18 and 16: both seen | Right. `docs/FISHING_AI.md` still says 6.23, from an older capture |
| Range at the first shot | 6 tiles, hull gap 1, **after she had stopped**. She held fire from 14 tiles in | `ocean_fields.GUN_R` 14, `hunters.fire_range` 12 | Not contradicted: it shows what she chose, not how far her guns reach. Salvo 2 came from 7-12 |
| Interval between salvos | 18.1 s from first shot to first shot. "Cannons ready!" 14.1 s after the first shot, 10.2 s after the last; then she waited 4.0 s | `hunters.reload_s` 6.0 (`npc_ships.reload_s` 9-13) | The simulator's hunter fires three times as often |
| Length of a salvo | 3.9 s each, 40 shots from five guns | One blow | Simpler than life |
| Damage of a salvo | **1,995** (Hull 351, Sails 995, Guns 649), then **3,931** (1,303, 1,271, 1,357) | `hunters.volley` 420 x 0.6-1.4 | **5 and 9 times the simulator's** |
| The same over the 22.1 s from first to last shot | 5,926 | Four volleys, 1,680 | 3.5 times |
| Damage a shot fired | 50, then 98 | `npc_ships.ball_damage` 23 | NPC shots are no guide to a player's |
| Shares Hull / Sails / Guns | 18/50/33 %, then 33/32/35 % | `hunters.aims`: "sails" 20/60/20, "even" 33/33/33 | Both close. They follow from the ability: glass cannon 25/75/50 % of base damage (know 15942), flak 75/75/75 % (know 15949) |
| Boarding | Open at 30 % Guns. In reach (gap 4 or less) 1.1 s more | `hunters.board_below` 0.33, `board_r` 9 from origin to origin | The threshold is right. The reach depends on the facing: gap 4 was 9 tiles side by side, 13 here. By know 13941 the chance was about 9 % [INFERENCE: linear, no bonus] |
| Hits Logan lost | 2 in 24 s | `hunters.logan_dps` 6.0 | Far too high for this fight. The crew were shot at |
| How long she followed | 36 tiles of track seen, 38.6 to 46.6; gone about by 21:14:55.7 at the latest | `hunters.give_up_s` 240 | She gave up within about 15 s |
| Sails repair | 1,213 points, 10.6 s | `ship.repair_pct.sails` 0.3119, `repair_work_s` 10.3-11.1 | Right |
| Warning | Flagged at 53 tiles: 12.4 s before she lay alongside, 13.4 s before the first shot | `ocean_belief.CLOSE_R` 65 | Enough for a ship that can move: we do 5.7, she 4.5 [INFERENCE] |

- **Time under fire:** 7.9 s of cannon in all, 24.4 s of her people's shots.
- **Both salvos were abilities,** named aloud by her tillerman. No ordinary broadside was seen. Eight volleys from five guns is what know 15942 and 15949 say of both, and five guns a side is a carrack (know 11867).
- **Why she let go [INFERENCE].** She was 16-18 tiles behind and losing ground: we made 5.4 tiles a second after the repair, she 4.5. By the same 10.2 s reload her guns were ready again at about 21:14:47.2, when she was 23-24 tiles off.
- **What a third salvo like the second would have done [INFERENCE]:** Hull 903 (23 %) and no Guns, so a fourth would have sunk us. The third could have come from about 21:14:47.2 on.

## 5. What the runner did

**Right**

- 21:14:01.6: called her dangerous at the first search inside 65 tiles, and chose open water, the right answer to a slower ship.
- 21:14:28.5: spent the one repair on the Sails (74 %). When it came through at 39.2 they stood at 42 %, and the ship went from 0.20 to 0.18 s a tile.
- 21:14:36.6 onward: once under way it made no mistake: 22 tiles off in 10 s, with one turn.
- 21:15:02: took the castaway home first.

**Wrong**

- 21:10:29.8-21:14:15: lay "boxed in" for nearly four minutes, tried no command and said so once, in the log. The client's `[Backward` at 21:14:25.1 moved the ship 0.4 s after it was sent, so the server would have let her go all along [INFERENCE].
- 21:10:18-21:13:55: a player ship 73-108 tiles off while the ship could not move, and no word of it. The first alarm came with 13 s to go.
- 21:14:25.7-36.6: sixteen steering commands, five of them `[Stop`, for a net gain of six tiles. Salvo 2 fell in those seconds.
- 21:14:28.0: `[Forward`, back toward the shore and her guns.
- 21:14:30.4: a turn for which her hull left no room. It cost 1.3 s.
- 21:14:25: "a carrack 0 tiles off" when she was 6 off and at rest. [INFERENCE] The estimate for a ship not yet tied to one in view brought her on to our own tile.
- 21:14:13 and 21:14:25: "running for Meara" with 57 and 24 s under her guns. The answer that worked, open water, came at 21:14:37.

**Changes the data supports** (1, 2 and the salvos of 6 done the same night: docs/FISHING_AI.md "After that fight")

1. **Never lie boxed in without trying.** Send a move and see whether the ship goes. Evidence: one `[Backward` freed her. (Where the ship lies is now water to the runner, `_open_under`, which cures this case only.)
2. **Lying still is an alarm of its own when a player ship is listed.** Tell the user at once, at any distance. Evidence: 3.6 minutes' notice went unused.
3. **Alongside a hunter, pick one way out and hold it.** No `[Stop` between two moves, no step back toward her. Evidence: 16 commands, six tiles, 3,931 points.
4. **Ask for a turn only when the new outline is clear of her hull.** Evidence: refused at 30.4 with three tiles overlapped; granted at 35.8 with none.
5. **Within her guns' reach of a slower ship, still prefer open water.** Evidence: 11 s of chase were enough; Meara was 57 s away.
6. **Simulator, `hunters`:** add a carrack (speed 20, five guns a side), `volley` near 2,000-4,000 in place of 420, a salvo every 14-18 s in place of 6, and hunters who give up when they lose ground. Evidence: section 4. One fight is thin: keep the old values as a second setting.
7. **Simulator, `hunters`:** measure boarding from hull to hull, 4 tiles. Lower `logan_dps` and let the crew be hurt instead.
8. **Player ships' facing:** `WorldRuntime` reads it from the graphic's low two bits. Her carrack's four graphics begin at 82 (82 N, 83 E, 84 S), so at 21:14:38.58 the model had her bow W when she faced E, until her next step 0.24 s later.

## 6. Open questions

- How far a player's guns reach. She never fired from beyond 12 tiles, and had no loaded guns in the chase that we know of.
- What an ordinary broadside of hers would have done, and how often it comes.
- Whether she saw us lying there on her Spyglass for three minutes, or came upon us after the treasure fleet.
- Whether she wanted to board or to sink. She had 1.1 s for it and nothing was seen.
- Whether she turned back for the distance, for something else she saw, or because she had no second ability ready.
- Her hull, sails and upgrades. No gauge of hers is ever sent.
- Whether a ship steered without the stops would have been out of salvo 2. Her guns were ready at 29.1, 3.6 s after our first movement, and she is faster than we are astern.
