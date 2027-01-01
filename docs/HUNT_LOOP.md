# Hunt loop (`harness/loop_hunt.py`)

A programmatic task like the lumber loop: fight monsters at one spot, heal, loot, leave when
hurt. Built for New Player Dungeon mongbats (user decision 2026-10-01: the thresholds are task
arguments). With `--crawl` it patrols the dungeon floor instead of standing on one spot ("Crawl"
below). With `--enter-recall` / `--leave-recall` it hunts at a place reached and left by recall,
banking its gold at home ("Recall in, recall out" below). With `--pets` the character's pets do the
fighting, a tamer's way ("Pets" below). Start it with `ctl run hunt [args…]`
(docs/OVERSEER.md) or directly:

```
python harness/loop_hunt.py --kills 5                 # standing in the NPD
python harness/loop_hunt.py --enter --kills 5         # from outside the entrance
python harness/loop_hunt.py --enter --fight-spot 5536 509   # deeper in, away from the crowded exit
python harness/loop_hunt.py --enter --crawl --pull-range 8  # patrol the floor ("Crawl")
python harness/loop_hunt.py --enter-recall 0x57C3DEB6 --enter-rune "Urukton Bluffs" \
    --leave-recall 0x57C3DEB6 --bank-gold 1             # Urukton Bluffs from town ("Recall in, recall out")
```

## Arguments

| Argument | Default | Meaning |
|---|---|---|
| `--spot X Y` | `5535 529`; recall mode: the arrival | The exit spot (the NPD exit tile): leaving walks here, then takes the exit step. With `--enter-recall` the first arrival; with only `--leave-recall` where the run starts. |
| `--fight-spot X Y` | `--spot` | The tile to fight on. Each visit walks there; the pull range, the corpse range and the idle return are measured from it. Candidates below ("Fight spots"). |
| `--crawl` | off | Patrol the floor instead of one fight spot ("Crawl"); not with `--fight-spot`. The pull range, the corpse range and Stationary Penalty walks are measured from where we stand. |
| `--crawl-avoid X0 Y0 X1 Y1` | none | A box (repeat) the crawl never patrols into; nothing standing in it is pulled; routes keep out where they can ("Crawl"). |
| `--crawl-dwell` / `--crawl-depleted-s` | `6` / `90` (`--pets` 1.5 / 5) | A waypoint where nothing showed up is looked over for about this long (× 0.6–1.4; 0: on to the next at once, the Cavernam shifts' since 2026-12-18); an area where targets came is left as depleted after this long without one. |
| `--crawl-max-leaves` | `2` | Survival leaves from a zone in one run that close it until the run ends (never the arrival's). Every zone is open from the start: the flags that opened them one at a time (`--crawl-learn-s`, `--crawl-dry-s`, `--crawl-max-dmg`, `--crawl-depth-risk`, `--crawl-deep-x`, `--crawl-band`, `--crawl-zones`) are gone since 2026-12-14 ("Crawl": "Zones", "Reach and the way home"). |
| `--crawl-max-hits` / `--crawl-max-fight-s` | `0.5` / `180` | Avoid a creature type costing more than this share of our max hits per fight, or taking longer than this per kill (estimated). |
| `--exit-dir D` | `4` (south) | The step from the spot onto the exit teleporter. |
| `--enter` | off | Start outside: walk to `--entry`, step `--entry-dir` to teleport in. |
| `--entry X Y Z` / `--entry-dir D` | `1912 2557 -20` / `0` | The tile before the NPD entrance teleporter and the step that triggers it. |
| `--enter-recall BOOK` / `--enter-rune NAME` | off / the book's default rune | Start anywhere: recall with this runebook / rune tome (serial) to the tome row `NAME`, hunt at the arrival; also how the runner goes back in. Needs `--leave-recall`. |
| `--leave-recall BOOK` | off | Leave by recalling to this book's default rune (home) instead of the exit walk; a hostile player close, a red in view or "X is attacking you!" recalls at once. |
| `--recall-spot X Y` | the arrival / `--spot` | A recall home refused where we stand (dungeons: only near a golden gate) walks here and recalls again. The route margin is measured to it. |
| `--bank-gold N` | `0` (off) | At home after a recall: with N gold or more in the pack, bank all of it. Needs `--leave-recall`. |
| `--pk-wait S` | `600` | Recall mode: after leaving from a hostile player, stay home this long before going back in. A `ctl stop --after-trip` (or `--kills` reached) ends the wait and the run at home within 2 s (live 2026-11-01: hunt-20261101-103630-fadc sat out all 596 s under one). |
| `--return-at` | `auto` | Recall mode: take the loot home once this visit's carried value reaches V\* = r·sqrt(2T/h) (`auto`), a fixed gold value, or never (`off`); a full pack always ("Taking the loot home"). |
| `--drop-off` / `--no-drop-off` | on | Home after a recall (Logan's default rune is the house): the walk to the landing tile and the drop-off (homes.json `dropoff`), then back in from there; a drop-off that can't run (not at home, an item out of reach) ends the run at home. |
| `--repair` / `--no-repair` | on | Before each recall in from home: double-click the house's repair bench (homes.json `repair_bench`): worn armor and the pack's instruments repaired; an empty bench (or no answer) ends the run at home ("Recall in, recall out"). |
| `--regear` / `--no-regear` | on (`--pets`) | At home before each recall in, and for the pets at the run's start: put back what is missing of the kit (the saved outfit and armor, the spellbook in hand, the aspects, an instrument from the magic item vault, a new crook activated, pets fetched from the stablemaster, dead pets resurrected and healed to full); nothing missing, nothing sent ("The re-gear at home"). |
| `--go-home` | off | No hunting: from wherever the character stands, home, then the drop-off; exit 0 at home. Inside a dungeon that allows no recall, the escape's way out ("Guards": an error inside escapes home); elsewhere the recall with `--leave-recall`; at home already, the drop-off only. Give it the hunt's own arguments (the Seer: docs/OVERSEER.md §5's command plus `--go-home`). No pet in view: it goes without them. |
| `--no-ghost-home` | off | After a death the run ends where the ghost stands. Default since 2026-11-29: the ghost run home ("After a death: the ghost home"), with `--gate-dest` and `--leave-recall`. |
| `--no-oxygen` | off | No oxygen rule under water (Tidal Tomb's levels 2+; "Oxygen" below): no refill legs to the dolphins, `--heal-at` as given while deprived. |
| `--heal-at` | `0.75` (`--pets` 0.80) | Heal below this share of max hits (healing.py: a heal potion if one can be drunk, else a spell). |
| `--gheal-min-missing` | the mana break-even for your Magery (19 at 60) | Missing hits from which the heal spell is Greater Heal; below it, Heal. |
| `--leave-at` | `0.60` (`--pets` 0.50) | Leave below this share of max hits (plus the fight spot's route margin). |
| `--leave-per-step` | `0.004` | The route margin: `--leave-at` + this × the steps of the route from the fight spot back to `--spot`, at most `--heal-at` − 0.05. |
| `--leave-multi-at` | `0.80` (`--pets` 0.55) | Leave below this share when two or more mobs are attacking. |
| `--mana-reserve` | `22` | Mana kept for heals (two Greater Heals): the attack spell only while mana ≥ reserve + its cost. |
| `--spell` | `lightning` | Attack spell (Magery name or 1-64). |
| `--target-name` | `mongbat` (`--pets`: any monster) | Words the monster's name (or click label) must contain. |
| `--pull-range` | `3` (`--pets` 8) | Engage mobs within this many tiles of the spot. At most 10 (the spell range): a larger value is capped, with a log line. |
| `--kills N` | `0` | Stop after N kills (0: no limit). |
| `--timeout S` | `0` | Seconds from the run's start, all its visits together: then finish the fights on us, loot, and leave; 180 s past it the runner aborts wherever it is. 0 = no limit (user 2026-10-17: the return rule takes the loot home); the run ends by `--kills`, `ctl stop --after-trip` or a leave that doesn't go back in. |
| `--rest-to` | `0.95` | After leaving: Heal / Greater Heal when one can be cast (no potions; else natural regeneration) outside to this share of hits (and `--mana-reserve` mana), then go back in. `0`: stop after leaving. `--rest-timeout` (900 s) bounds the rest. Recall mode: a `ctl stop --after-trip` during the rest ends it and the run at home ("the run is over: not resting"). |
| `--reposition-s` | `240` | No step for this long: walk 2–4 steps out and back to the fight spot before the Stationary Penalty comes (300 s); with nothing on us already from a draw in 0.8–1 × it. |
| `--loot` / `--no-loot`, `--loot-max` | on, 25 | Loot our kills' corpses (items per corpse). |
| `--soul-jars` / `--no-soul-jars` | on | Field of Souls: with an empty soul jar in the pack, walk to an eerie corpse in view and fill the jar there ("Soul jars" below). |
| `--human`, `--seed`, `--human-fast`, `--no-map`, ports, `--memory` | | As in the lumber runner. |

## What it does

Each tick re-reads the proxy state and decides, in this order:

1. **Leave** when a rule fires (`threat` juncture, job event `leave`):
   - a red player (threats.py) within 12 tiles: urgent; the run stops outside (greys and oranges no leave
     since 2026-10-15, the user: "I don't think we need to escape from a gray player. Only reds."; one first
     seen without its name waits the 1 s label grace: a tormented soul, human body, notoriety 3, sent a live
     run home as a "grey player" at 21:28:21);
   - a time rift (Time Dungeon only, `rift_threat`; user 2026-12-18: "when that time rift thing happens and the iron
     automaton spawns the runner should just run away to the gate"): '*The barrier between times starts to tear around
     you...*' over us (its spawns come 1.93 s later) or '*Emerges from another time!*' over a monster (the spawns
     themselves, an iron or bronze automaton and a skeletal lord). Severity attention, by the moongate (the easiest of
     `--leave-gate`), the pets on 'All Follow Me' and never gathered first; held for the rest of the visit, so no heal
     calls it off. Logged "LEAVING by the moongate: a time rift spawned an iron automaton 0x... 2 off, ..." (docs/NOTES.md
     "Time Dungeon: a time rift's iron automaton (live 2026-12-18 23:16)");
   - two or more attackers and hits below `--leave-multi-at`;
   - hits below `--leave-at`, raised for a fight spot away from the exit (below).
   Leaving is war mode off (if on), the walk back to `--spot`, then the step in `--exit-dir`. The
   runner expects a teleport: a deny followed by the move (the NPD exit, live), or a confirmed step
   and the move right after. Outside it rests and goes back in (except after a hostile player).
   With `--leave-recall` leaving is a recall home instead ("Recall in, recall out").
2. **Speech hold** (speech_guard.py, as in the lumber runner) once no fight is on: nothing is sent
   until the overseer acks `speech_nearby`. Leaving to survive overrides the hold.
3. **Heal** below `--heal-at`, one heal per tick (`harness/healing.py`, shared with `ctl act heal`;
   user decision 2026-10-02):
   **Poisoned first** (`HuntLoop.cure`, since 2026-10-26; the tick, the walk's fight and the walk out): with the
   server's poison flag on us (0x17, `world.self.poisoned`) and a cure potion (`0x0F07`) in the pack at any depth,
   one double-click on it, as the heal potion's, then "cure potion: cured" or "still poisoned"; again after 1.5 s
   at the soonest. User 2026-10-26: "the runner seems not to use cure potions when Logan is poisoned" (live 22:31:09-49
   on Tidal Tomb level 1 he stayed poisoned 40 s until the user drank one: "You feel cured of poison!", cliloc
   500231). The simulator sends the flag and takes the potion; test_sim `test_cure_potion`.
   - **A heal potion whenever one can be drunk**: any heal potion (graphic `0x0F0C`) in the
     backpack at any bag depth, smallest stack first, its bags opened first, the stock
     double-click. "Can be drunk" means not at full health and 10 s since the last drink (the
     runner's own clock). If the server still refuses (cliloc 500235, e.g. after a drink in the
     client, or Outlands' "You must wait N second(s) before using another healing potion."), the clock
     is set to the wait it names (500235: a full cooldown) and a spell goes out in the same tick.
     "You are already at full health." (cliloc 1049547: a heal, e.g. a vet finish, landed between the
     choice and the click) is no drink: the clock stays where it was ("heal potion not drunk: already at
     full health"; ServUO's potion lock is taken only on a drink). Before 2026-10-25 it counted as one,
     and live 00:38:38.9 it left Logan without a potion at 65 and 45 hits for the 6 s to his death.
    "You must wait to perform another action." (cliloc 500119: an item use just before, the server's action delay)
    is no drink either: "heal potion: 'You must wait to perform another action.' (an item use just before); clicking it
    again in 0.6 s", `loop_hunt.DRINK_TRIES` 2 clicks in all, then "heal potion not drunk: 'You must wait to perform
    another action.' 2 times (N/M hits); the potion clock as it was". Before 2026-10-29 it was logged as a drink ("heal
    potion: 56 -> 56 hits") and counted on the clock: live 12:36:47.56, 0.26 s after the vet supplies' click, Logan went
    without a potion through 56 -> 23 -> 62 hits to his death 7.6 s later.
   - **Otherwise a spell by the missing hits**: Greater Heal ((40–50) × Magery/100 for 11 mana)
     once the missing hits reach `--gheal-min-missing`, else Heal ((10–12) × Magery/100 for 4
     mana; wiki Magery). The default threshold is the mana break-even, where Greater Heal
     restores more hits per mana than Heal: Heal's average × 11 / 4 (19 at Magery 60). A spell
     is only chosen when it can be paid for: its mana and its reagents (one each: Heal garlic,
     ginseng, spiders' silk; Greater Heal those plus mandrake root) in the backpack at any bag
     depth, or a spellstone (an item named "…spellstone…" or "…bauble…") instead of reagents
     (`combat.can_cast`, also used by `ctl act heal` and the recall escape). If the chosen spell
     can't be paid for, the other one is cast.
   - **No potion and no castable heal spell** (mana, reagents): one `low_supplies` juncture per
     visit (`need` lists the missing Heal reagents); nothing is cast.
   - **Resting outside:** spells only, when one can be cast; otherwise natural regeneration
     (no cast attempts). Mana regenerates for free there, while potions cost gold.
   - **"More reagents are needed for this spell."** (cliloc 502630: the server disagrees with
     our count): that spell isn't cast again until the next visit (heals and the attack spell).
4. **Stationary Penalty** (below): when it is on, walk it off at once (mid-fight too); when no
   step was taken for `--reposition-s`, reposition.
5. **Soul jar** (`--soul-jars`, "Soul jars" below) when nothing is attacking us: an empty soul jar in the pack
   and an eerie corpse in view: walk within 2 tiles of it and double-click the jar. Mid-fight only one that
   needs no step.
6. **Loot** our kills' corpses when nothing is attacking us, like `ctl act loot`: human corpses
   refused (our own is the corpse run's, "The corpse run" below), except the one Outlands' 0xDEAD names as our kill's (a forgotten or tormented soul, a reanimated
   knight: human bodies; 59 such corpses were left on 2026-10-17 before this), walk within 2 tiles, open the backpack (stock dclick) and the corpse, then lift + drop
   each item into the **loot bag**, gold first, up to the weight limit. See "Loot rights" below:
   blue corpses are skipped, a refused open stops at once, only items that reach the bag count.
   **The pace** (nightly 2026-12-17, TODO loot-faster; the user 2026-12-16: "looting should be faster"): the corpse's
   double-click goes at once on arrival, and none goes when the client's Auto Open Corpses (Logan's profile, range 2)
   already opened it with its contents seen (`client_opened`: 426 of the runner's 428 loots on 2026-12-16); the first
   lift comes a humanize `find` pause later (median 1.2 s; the user's first lift 1.27 s after his corpse's open, n 18),
   the next ones a `drag` pause apart (lift to lift: the runner 0.78 s, the user 0.70-0.83 s). Before, a `use` pause
   (0.9 s) went before the open and a `drag` before the first lift: 2.17 s median from the last step to the first lift,
   the user's 1.60 s (ANTICHEAT.md "The corpse loot's pace").
   **The loot bag** (since 2026-12-16, user 2026-12-15: "in the client I would use the 'Set loot bag' button on the
   grid loot interface and have the loot and gold go into a trapped pouch in my bag"): the client's grid loot drops
   each item into the pouch closed, the lift and the drop in one instant, x and y 0x7FFFFFFF (ANTICHEAT.md "The loot
   bag"; 503 such drops in the captures), and so does the runner (`loot_bag`, `loot_into`, `grab`). `--loot-bag`
   (default `auto`): the store's setting per character (`ctl lootbag set <serial>|pack`), else **any live trapped
   pouch** in the pack (user 2026-12-16: "pick any trapped pouch, it won't be the same one after we pop it and resupply
   them from the shelf"; `pouch.loot_into`): the one in use while it stays live and in the pack, else the next one
   (`pouch.live`: the shallowest, then by serial); none: the backpack. A serial: that container while the world model
   has it in the pack. `pack`: the backpack's root as before. The run's start logs "loot bag: any live trapped pouch,
   now 0x…", each change "loot bag now: any live trapped pouch: 0x…". Never opened to loot into: its trap stays for
   thieves and Paralyze; `pop_pouch` sets the bag in use off last. The corpse run's own gear (`loot_own`) goes to the
   backpack, where the re-gear looks. Every pouch the loot went into is noted (store meta `loot_bags`, the last 8,
   `pouch.remember_loot_bag`), so a popped one still counts: what reads the loot reads those still in the pack and the
   one in use at any depth (`loot_bags`): `hunt_return.carried` (the return rule, the drop-off's "gp carried"), the
   drop-off; `pack_gold` reads any depth anyway, and `drop_gold` takes a pile the client shows without a live trapped
   pouch on the way first (one only in a live loot bag is reached by opening it, its trap going off,
   `pouch.open_container`). The drop-off: "Taking the loot home".
   **Not while chased** (since 2026-11-17): a war-mode monster within `CHASE_R` 3 tiles with a hit on us in the last
   `tamer.HIT_ON_US_S` 5 s holds the loot ("not looting yet: <name> <serial> in war mode N off, a hit on us N s ago"),
   though `attackers()` sees nothing (no swing packet; not beside us after a step away), and the fight takes it up.
   A hit on us during the walk to a corpse ends the walk ("to the corpse: stopped (hit on the way, A -> B hits);
   looting it after"). Live 2026-11-17 14:52:44-49 a vampire bat bit Logan to death on the 6 steps to a corpse
   (docs/NOTES.md "Maus 3: bitten to death on a loot walk").
7. **Fight** the target:
   - Targets come only from the live world model (`world.mobiles` holds what the stock client still
     has; docs/WORLDMODEL.md) and pass the `ctl act attack` guard (`combat.attackable`: threats.py
     monster, notoriety 3-6, on screen). Serials the server reported dead (`mobile_death`) are never
     targeted. A creature with the yellow bar (flags 0x08: blessed, nothing hurts it) out of war mode is no
     monster (`threats.FLAG_YELLOW_BAR`, P19): never a target, a hold, a front, a step-in, a duck or pull-budget
     weight (live 2026-12-16 Inferno level 1's gateway: a pack llama and two oxen held the walk in for minutes;
     docs/NOTES.md "Inferno: the yellow-bar pack animals by level 1's gateway").
   - A mob attacking us comes first: the current one, else the one with the lowest hits.
     Otherwise the nearest within `--pull-range` of the fight spot. "Attacking us" (`attackers()`,
     within 10 s): a `0x2F` swing at us in `world.swings`, **or the mob our own latest swing is
     at while it is within 3 (`CHASE_R`), or a war-mode creature within its melee reach of us
     (`aggro.melee_reach`: 1; the frenzyfin's, scourgeon's, ironscale grouper's and giant pincer
     crab's 2) while we take damage** ("-N" overhead text or a `0x0B`). Outlands has never sent a
     `0x2F` with us as the defender (all 2172 stored swings are our own, no `0x0B` either), so live
     only the last two work: the server turns our swings on whoever attacks us. Since 2026-11-24
     (docs/NOTES.md "Tidal Tomb level 2: dead to a frenzyfin from 2 tiles"): before, only an
     adjacent one counted, so a frenzyfin's swings from 2 never made it "on us", and our swings
     at a zoa we had walked 15 tiles from kept that one "on us" for 10 s.
   - Attack once (war mode on, `0x34` unless the client has a status request outstanding, `0x05`),
     and once more when the mob first comes adjacent (the overseer's NPD procedure).
   - The attack spell while mana ≥ `--mana-reserve` + its cost, its reagents (Lightning:
     mandrake root, sulfurous ash; table `combat.SPELL_REAGENTS`, ClassicUO SpellsMagery.cs) or a
     spellstone are in the backpack, and the mob is within 10 tiles; else melee (the visit start
     logs "melee only" when the reagents are missing). Cast, wait for the cursor, a human aim
     pause, **re-read the state**, then `0x6C` on the mob's current tile. If the mob is gone
     meanwhile, or a leave rule fired while aiming, the cursor gets the stock Esc `0x6C` instead
     (ANTICHEAT.md §10 A12). "That is too far away" / "cannot be seen" means melee only at that
     mob for 10 s.
   - **A pinned target is dropped:** one that is neither adjacent nor took damage for 15 s
     (`PIN_S`) is disengaged and passed over for 60 s (`SKIP_S`) unless it attacks us. The runner
     never walks to melee.
8. **Idle**: war mode off when nothing is near, back to the fight spot, wait.

**A fight spot away from the exit** (`--fight-spot`, user request 2026-10-03: the exit tile is
crowded). Each visit (at the start and after every re-entry) walks from the arrival to the
fight spot with the Mover (map route) before fighting; leaving walks back to `--spot` and
takes the exit step there.
- **Teleporter tiles**: the Mover never routes over a known teleporter tile (except as the goal
  tile itself): the memory store's `teleporters` table, learned whenever a step lands somewhere
  else, plus, for the session, the tile one `--exit-dir` step from `--spot` (the exit, known
  from the arguments). The NPD arrival tile (5536,530) is an exit teleporter too (Live below)
  and in the table since 2026-10-02, with (5535,530) and (5537,530).
  **Not a jump the user made** (since 2026-11-03): a step whose jump comes with the client's own walks among ours
  (more than one world `walk` event since the step went out) is the user steering in the client, not a teleporter:
  nothing remembered, no step back, the walk replans from there ("moved to (x, y, z) by N walk(s) from the client
  (the user steering); not a teleporter", `Mover.step` outcome `steered`). Live 2026-11-03 23:21:17-18
  (hunt-20261103-224044-73bd): the user ran Logan north out of the calamities' crossfire on Maus 2 and two of his
  steps went into the table; 12 more such rows from user takeovers since 2026-10-16 (every short hop with n 1, each
  with client walks in the capture around it) were deleted with them. test_mover `test_user_steering`.
  **Nor a Winterlands session's end** (since 2026-12-22): a step from a tile inside a Winterlands instance
  (`winterlands.to_frame`) that lands outside every instance is the session putting us out, not a teleporter
  ("put out of the Winterlands at (x, y, z) from (x, y) (the session's end); not a teleporter", outcome `steered`).
  Live hunt-20261222-081415-616d 08:30:13 remembered (6704, 263) as one; 9 such island tiles, each a wall for the
  route planner, were deleted from the table then. test_mover `test_winterlands_ejection`.
  **Nor a crash** (since 2026-11-30): a step whose next look has us more than a tile from where it started (the
  guard drank or healed after it and the user walked meanwhile) remembers no step and replans ("<label>: at (x, y)
  after the step from (x, y), moved by the client too; replanning"); a pet-first step-in path (`Team.step_tiles`) we
  were walked off stops ("step-in: at (x, y), off the path (next (x, y)); stopping"). Before, both raised
  "(a) -> (b) is not a single step" and ended the run (docs/NOTES.md "Tidal Tomb level 2: the user's red escape
  crashed the run"). test_mover `test_user_steering_during_guard`, `test_step_tiles_steered`.
- **A teleport the walk didn't mean** (`Mover.step_back`): a step onto a tile not known as a teleporter that moves
  us anyway, the walk's goal tile included (since 2026-10-24; before, a goal tile counted as meant), steps straight
  back through a known teleporter within 4 tiles leading within 4 of where we were; none known, it steps off the
  tile it landed on and back onto it ("teleported to (x, y); no known way back: stepping off it and back on"), as
  the user got out of the room below [INFERENCE: other doors may lead back the same way]. A walk whose goal was that
  tile then ends ("<label>: (x, y) is a teleporter (it put us at
  …)") rather than replanning onto it; a walk through a teleporter it knew ends there ("through the teleporter
  at …"). Live 2026-10-24 12:22:36: the step off the tank onto (5242, 612), Maus 3's mini-boss room door, put Logan
  in the room at (5242, 587) under its custodian; the walk took the tile as meant, found "no route", and he stood
  there until the user stepped him off the arrival and back on (out at (5243, 612)). Both tiles are seeds now
  (`harness/data/teleporters.json`); test_sim `test_boss_room_door`.
  **A teleporter on the way back that already puts us back** (since 2026-11-04): if the step back's own walk crosses
  another teleporter that lands within 4 of where the first teleport took us from, the step back is done ("<label>:
  back: the teleporter at (x, y) put us back at (x, y)"); before, that landing counted as a second unplanned teleport
  and the step back went back again, through the room's door. Live 2026-11-04 21:35:31-33 (hunt-20261104-211543-d101):
  off the tank onto (5244, 612) put Logan in the room at (5244, 587); the step back toward (5242, 587) crossed
  (5243, 587), out at (5243, 612); a second step back through (5242, 612) put him in the room again, where the custodian
  killed him after a plain stop. test_mover `test_step_back_lands_home`.
  **A side room whose way back is a teleporter** (since 2026-11-04; `Mover.teleporter_way`, `through_teleporter`): a
  walk with no route from where it stands (no `max_route`, not a step back's own walk) takes the known teleporters
  within `TELE_WAY_R` 20 tiles that a route of at most `TELE_WAY_STEPS` 30 reaches (the one it stands on: a step off and
  back on, 2), nearest by route first, and steps through the first whose landing has a route to its goal, then walks
  on ("<label>: no route from (x, y); out through the teleporter at (x, y) (to (x, y))"); each at most once a walk. The
  crawl's patrol, the leave's and the escape's walks get out of the room this way; the escape, which chooses its way
  by a plan first, steps through before choosing (`HuntLoop.out_of_room`, "Guards" below), and the leave by the gate
  when its plan to the gate finds no route, before its fought walk (`leave_by_one_gate`). Live
  2026-11-04 21:35:34 after the double step back: "patrol to (5258, 628): no route from (5242, 587); skipping it for
  600 s", and the run stood in the room for 46 s, (5243, 587) beside him a known way out. The door strip's seeds since
  then: (5242, 612), (5244, 612) and (5243, 612) [INFERENCE] in, (5242, 587) and (5243, 587) out. test_sim
  `test_out_of_boss_room`.
  **One-way teleporters** (since 2026-11-08; `Mover.one_way`, `pathfind.fires`): a `harness/data/teleporters.json`
  seed with `dirs` (the step directions it fires on) and/or `z` (the heights of the step's landing it fires at) is no
  wall. The map planner crosses it on a step that doesn't fire, and steps onto it the way it fires only when the walk
  aims at that tile (`aim`, an `--enter-via` / `--leave-via` / a step back). The crawl's floor
  (`crawl.floor_from_map`) takes it in the same way, and so do `on_our_floor`'s reach plans and the walk's "through
  the teleporter" ending (`Mover.step_fires`). The seed's rule stands over the store's row for its tile, so a stray
  step that fired and was learnt no longer walls it. Walk memory without a map has no heights: one-way tiles stay walls
  there. Shadowspire Cathedral's strips: level 1's (5132-5133, 2653) fires on a step S, SE or SW; level 2's (5276-5277,
  2641) only at its floor's height (-30..0), not from the stair over it. Each strip's landing is a 2-tile pocket whose
  way off crosses the other strip. Before, a known tile was a wall to every walk, so only one tile per strip was seeded,
  and a learnt twin closed that landing for every later run of the store (2 of 32 simulated level 2 runs: "no route
  from (5277, 2641)"). With all four seeded as walls, the crawl found a 2-tile floor at level 2's landing and crashed.
  test_sim `test_ssc_strip_routes` (every strip tile in the store: off each landing, onto each strip only aimed).
  **They fire on the move FROM the strip** (since 2026-11-15; live, all 17 crossings in five captures: the step onto
  it confirmed, the next walk request from it denied with the teleport; the runner's first level 2 run stood 2 s on
  (5132, 2653) and aborted "the step in direction 4 moved without a teleport"). `dirs` / `z` are the direction of that
  move and the height stood at; level 2's strip fires on N, NE (NW [INFERENCE]) from its floor. The planner never
  leaves a strip's tile the way it fires and steps onto it that way only when aimed; once on it, `HuntLoop.teleport`
  sends the firing move ("the teleporter at 5132,2653: on it at (x, y, z), no teleport on the step onto it; the move
  from it (direction 4) fires it"), and `Mover.step` remembers the strip's tile as the one that fired, not the floor
  the move went for. test_sim `test_ssc_strips`.
  Mount Petram's teleporters follow the same rule (seeds since 2026-11-26): level 1's north strip (5516-5518, 2780)
  fires on N, level 2's (5569-5571, 2865) on S, each landing a pocket off which the walk crosses the other strip; level
  2's marked tile (5571, 2879) to level 3 fires on every direction [INFERENCE], so no walk crosses it unaimed.
  test_sim `test_petram_strips`, `test_petram_routes`.
  Inferno's teleporters (seeds since 2026-12-15) are ordinary ones, as the Ossuary's: the entrance row outside
  (1997-2000, 3218), level 1's gateway (7587-7589, 2100), level 2's (7993, 2193-2194) and (7961, 2118), level 3's to
  level 4 and its side room; each fires on the step onto it, and level 1's arrival tile (7598, 2219) is the way back
  out. test_sim `test_inferno_teleporters`.
  **A lava pool is a field** (since 2026-12-15; `agent_link.LAVA_POOL` in `FIELD_GRAPHICS`): Inferno's dead lava
  elementals leave 13-14 burning tiles within 3 of the corpse for 30 s, each with ground art 0x3735 (live 2026-12-14
  12:42:01 Logan died standing in one: 6, then 10-14 a second; docs/NOTES.md "Inferno: dead in a lava pool"). Every
  plan takes its tiles for walls, as a spell field's, and a step onto one that appeared after the plan is replanned
  ("a field lies on (x, y) now; replanning without stepping into it"). **No way round it: through it.** A pool forms
  round whoever stood near the dying elemental, so a plan that finds nothing plans again without the pool's tiles (the
  other fields still walls; `Mover.through_pool` lets those steps go): "no route from (x, y) round the lava pool (N
  tiles in view): through it". Never to a goal within 1 of a pool tile: its corpse inside the pool waits ("to the
  corpse: no route within 12 steps ...; leaving it"). Simulated, level 2, 16 runs: the pool's damage on Logan 183 an
  hour before the rule, 32 after; a leave that ended "no route from (7867, 2245)" beside a fresh pool goes through.
  A pool is never dispelled (`Mover._clear_fields` skips it: tiledata calls the art 'fizzle', no spell field; only the
  lumber runner's Mover has a dispel). test_sim `test_inferno_lava_pool`, `test_inferno_pool_route`; test_mover
  `test_fields` ("a lava pool cutting the corridor", "a goal beside the pool").
  **No drop into a sink** (since 2026-11-26; `pathfind.Walk(no_sinks=True)`, the Mover's Walkers): a step down with no
  step straight back, onto a region that every walk from it keeps within `SINK_TILES` 100 nodes and that doesn't hold
  the tile stepped from, is no step for the runner: the planner, the crawl's floor and every tactical tile search
  (`Team.tiles_within`, the front's and the step-in's plans) read the same Walk. The proxy's z tracking and the
  simulator's world keep the client's rules (they take the drop). Mount Petram level 3's water channel (5737,
  2838-2840, z -5) under the floor at 15: the simulated front walk went in ("front at the minotaur runesmith ...: 4
  steps to (5737, 2838)") and the run ended "no route from (5737, 2838)". It also closes a 12-tile pit on Cavernam's
  level 3 (5954-5957, 1070-1075). test_pathfind "no drop into a sink".
- **The leave margin**: nothing heals during the walk out, and mobs follow. On reaching the
  fight spot the runner plans the route back to `--spot` and leaves below
  `min(--leave-at + --leave-per-step × steps, max(--leave-at, --heal-at − 0.05))` for that
  visit; the cap keeps a band where heals still go out. Defaults: 20 steps → 68 %, 49 steps
  → 70 % (capped; raise `--heal-at` with it for deep spots). 0.004 per step is ~0.4 hits per
  running step for 100 hits [INFERENCE: about two mongbats on us while running]. The episode
  row records `route_steps` and `leave_at`. The other rules are unchanged: a hostile player
  is urgent at once, and two attackers leave below `--leave-multi-at`.
- **A survival leave from a fight spot runs** (Mover `urgent`: no pauses, sidesteps or
  reading waits); the planned end (`done`, time up) walks as usual.

### Fight spots (map0, from the exit spot 5535,529)

Map routes with the known teleporter tiles avoided (`pathfind.plan`, 2026-10-03); none
crosses the arrival tile (all come in from the north, via 5536,528):

| Fight spot | Steps out | Leave below (defaults) | Where |
|---|---|---|---|
| `5536 509` | 20 | 68 % | North corridor |
| `5539 507` | 22 | 69 % | North corridor, a little further |
| `5515 518` | 49 | 70 % (capped) | The west room |

(5537,505), further up the north corridor, is a wall / skull pile: no route. Not yet hunted
live; how many mongbats come by each is unknown.

**The weapon** (since 2026-10-03): the item on layer 1 or 2 at the start stays in hand.
- **An arcane staff takes casting skill.** Wiki [Arcane](https://wiki.uooutlands.com/Arcane):
  "Players with at least 80 skill in Arcane, Wrestling, and Magery can continue to cast spells
  while wielding an Arcane Staff". Live 2026-10-03 (capture 20261003_113952) each Lightning
  cast by Shackleworth (Arcane 60, Magery 60, Wrestling 80) moved his prismatic staff
  (graphic 31038, the only arcane staff known: `ARCANE_STAFF_GRAPHICS`) from layer 2 into the
  pack, `0x1D` + `0x25` about 50 ms after the cast request, without any message.
- With an arcane staff and Arcane (skill 8), Magery or Wrestling below 80 (unknown counts as
  below), or once any cast of ours put the weapon in the pack: **no attack spell** (melee with
  the weapon; the staff's Arcane Buildup is the damage), and **inside, no heal spell while a
  heal potion is in the pack**: it waits for the potion cooldown. With no potion left a heal
  spell still goes out. Outside, the rest casts heals as before.
- **Re-equip**: whenever the weapon is in the pack (not mid-cast), and after the rest before
  going back in, it is put back on with the stock drag `ctl act equip` sends
  (`combat.equip_packets`: its containers opened first, `0x07` lift, a human drag pause,
  `0x13` on its layer; the prismatic staff's tiledata layer is 0, so the layer comes from
  `world.worn_layers` or `combat.KNOWN_LAYERS`).

A kill is our target's `prune` (why dead) or `0x1D`, or its `mobile_death` (S2C `0xFF` sub `0xDEAD`,
which also names the corpse). Live, an in-view kill is `0xAF` + `0x1D` + `0xDEAD` at once
(capture 20261001_214649).

Packets come from `harness/combat.py`, shared with `ctl act attack/target/loot/cast` so the two can't
drift: `attack_packets`, `target_mobile`, `target_self`, `grab_packets`, `loot_order`,
`human_corpse`, `attackable`, `spell_id`.

## Recall in, recall out (`--enter-recall`, `--leave-recall`; user request 2026-10-03)

For hunting grounds reached by recall, first Urukton Bluffs (the rune in Shackleworth's blessed
tome "New Player Locations", 0x57C3DEB6; its default rune is Cambria, by the bankers).

- **In** (`--enter-recall BOOK --enter-rune NAME`): from anywhere (town), `escape.escape` to the
  tome row `NAME` (charges first, else the spell; the red escape's retry rules, at most 3 casts
  for this planned leg). The first arrival is the hunt: `--spot`, `--fight-spot` and
  `--recall-spot` default to it. Then the weapon goes back on (live 2026-10-03: the recall in, by
  a tome charge, put Shackleworth's prismatic staff in the pack like a cast; the runner notes it
  as a cast that disarms) before any walk or attack, and the visit starts as in the NPD (walk to
  the fight spot, Stationary Penalty, fight).
  **Not without the way home** (since 2026-10-25, `HuntLoop.check_charges`, before every recall in): the
  `--enter-recall` and `--leave-recall` books are glanced at (`escape.check_ready`) and each needs a charge per
  recall of the visit (one tome for both: 2), unless Recall can be cast (mana and reagents). Short: a `low_supplies`
  juncture (item `recall charges`) and the run ends at home ("… has N recall charge(s) and Recall can't be cast
  (mana/reagents): not going in"). Else "runetome 0x…: N recall charge(s)". Live 2026-10-25 17:53 the recall home
  took Logan's tome's last charge and the recall in failed ("reagents"); one fewer and he'd have stood at Totem
  with the loot. With --pets and a bard skill on, no instrument in the pack ends the run there too (`check_instrument`).
  **The armor aspect** (`--armor-aspect`, on by default since 2026-10-25; `check_aspect`, user: "make the runner check
  aspect before a trip and refuse to leave home without it"): before each recall in, the Aspect Mastery menu is read
  ("[aspect", one gump, `aspects.read`) and the worn armor checked (`aspects.armor_check`): Arcane Essence left and a
  worn armor piece in the armor section's aspect hue (Command: 1782, the menu's icon hue too). Off: a `low_supplies`
  juncture (item `armor aspect`) and the run ends at home ("armor aspect off: …; not going in"); on: "armor aspect:
  Command on arms, chest, …; N Arcane Essence". Live 2026-10-25 21:16:06 the essence ran out mid-run ("Your aspect
  items revert to normal (no arcane essence remaining).", the platemail 1782 -> 2207) and two hours of runs went
  without it. Characters without an armor aspect run with `--no-armor-aspect`; the simulator passes it (no menu).
  **The essence for a trip** (since 2026-11-05, after hunt-20261105-185811-1dd8 went in with 20 and ran dry mid-visit):
  each home reading is kept (`essence_reading`); the run's rate is the drop between consecutive readings over the kills
  between, pooled (`essence_rate`; a rise, essence added, doesn't count), `ESSENCE_PER_KILL` 5.0 until measured (live
  4.5-5.3 a kill: the drain follows damage dealt, the pets' included, not time). At home it refuses under
  (`ESSENCE_MIN_KILLS` 10 + `ESSENCE_LEAVE_KILLS` 5) kills' worth: "Arcane Essence 20, under the 75 a trip needs (15
  kills x 5.0): not going in (--no-armor-aspect to go without)", a `low_supplies` juncture with item `arcane essence`
  (have, need, rate); on, the log line adds "(a trip needs 75: 15 kills x 5.0)". In the dungeon the projection is the
  reading - rate x the kills since (`essence_leave`, one of `leave_reason`'s rules after the survival ones, severity
  `return`: a planned leave with the loot): under `ESSENCE_LEAVE_KILLS` kills' worth (the walk out is fought and burns
  some) it leaves, "LEAVING by the moongate: Arcane Essence about 20 left (100 at home - 5.0 x 16 kills), under 5
  kills' worth (25)"; the server's revert line ("Your aspect items revert to normal", `aspects.REVERT_TEXT`) leaves at
  once ("the aspect reverted, no Arcane Essence left (…)"). Either posts one `low_supplies` juncture a visit (item
  `arcane essence`: have, projected, rate, kills, reverted). The next home check then refuses. The simulator models
  the drain when a scenario's `player.essence` is `{charges, per_kill}` (the revert line at 0; test_sim
  `test_essence_sim`).
  **The refill asked for a trip early** (nightly 2026-12-26, `ESSENCE_TRIPS` 2, 1 is before; run review
  hunt-20261225-151014-e2c3 finding 5): enough for this trip but not for two, the runner goes in and posts the
  `low_supplies` juncture at once, `going_in` true ("Arcane Essence 186: enough for this trip, not for the next (125 a
  trip: 15 kills x 8.4); going in"), once until it is refilled. The rate of a measured trip is kept (job event `essence`:
  place, used, kills, have) and the next run at the same rune, or in the Winterlands, starts from it (the last 100 kills
  of 14 days): 7-8.5 a kill on Tidal Tomb 3, 4-5 in the Winterlands, where each run began at 5.0 again. Live it went in
  with 186 at "75 a trip", used 142 on 17 kills and stood at home 11 min. test_sim `test_essence_two_trips`.
  **Vet supplies for a trip** (`--pets`, since 2026-12-08, after hunt-20261208-175504-fd50 went into Tidal Tomb 2 with
  14 and hunted on with none): counted in the pack (`vet_count`, every stack); the run's rate is its own uses over its
  kills from `VET_RATE_KILLS` 20 kills on, the rests' uses included (`vet_rate`), `VET_PER_KILL` 1.5 until then (live
  0.6-1.8 a kill, 2026-12-05..08). At home (`check_vet`, after the instrument check) it refuses under (`VET_MIN_KILLS`
  10 + `VET_LEAVE_KILLS` 5) kills' worth: "vet supplies 14, under the 22 a trip needs (15 kills x 1.50): not going in",
  a `low_supplies` juncture with item `veterinary supplies` (have, need, rate); else "vet supplies: N (a trip needs
  M: 15 kills x R)". In the dungeon (`vet_leave`, after `essence_leave` in `leave_reason`, severity `return`) under
  `VET_LEAVE_KILLS` kills' worth it leaves with the loot: "LEAVING by the moongate: vet supplies 7 left, under 5
  kills' worth (8 at 1.50 a kill)", one `low_supplies` juncture a visit. The next home check then refuses unless the
  drop-off's Resupply refilled them. test_sim `test_vet_supplies`.
  **A trapped pouch** (`--pouch-check`, on by default since 2026-12-24; `HuntLoop.check_pouch`, user: refuse to enter a
  dungeon with no live trapped pouch in the pack): before each recall into a dungeon, after the drop-off and the re-gear,
  the pack must hold a live one (graphic 0x0E79, hue 38, any bag depth): it breaks a Paralyze (`pop_pouch`). None: one
  storage shelf Resupply at home ("trapped pouches: none live in the pack; the storage shelf's Resupply: …"). Still
  none: a `low_supplies` juncture (item `trapped pouch`) and the run ends at home, "ABORTED: trapped pouches: no live
  trapped pouch in the pack, and the storage shelf's Resupply brought none; not going in (--no-pouch-check to go
  without)". A corpse run is refused the same way. Not for `--winterlands`, which is no dungeon. test_sim
  `test_pouch_check`.
  **The repair bench** (`--repair`, on by default since 2026-10-27; `HuntLoop.repair_gear`, user: "double click the
  repair bench before each trip into a dungeon to repair our equipment (instrument and armor)"): first of the checks
  before each recall in, at home with a homes.json `repair_bench` (Logan Wolf's 0x5B3BF0CF, 1 tile off the landing;
  from the landing tile when it's out of reach), one double-click (`repair.run`): the worn armor and the pack's
  instruments (their uses back to full; an instrument at 0 uses is lost) repaired. Logs "repair bench: Repaired N
  items." / "… in need of repairs." and writes a `repair` job event (`ok`, `repaired`, `line`, `elapsed_s`). Out of
  charges: a `low_supplies` juncture (item `repair bench charges`) and the run ends at home ("the repair bench is
  out of charges …: not going in"); a bench that doesn't answer in 8 s (one more click after 0.6 s of silence)
  ends it there too. Away from home (no bench): "repair: not at home …: going in without the house's repair
  bench". `--no-repair` goes without; the simulator has no home, so it only logs that line.
- **Out** (`--leave-recall BOOK`): every leave rule (hits, two attackers, hostile player, time up,
  done) recalls to the book's default rune instead of walking to an exit. A survival leave
  recalls at once from where it stands: no war-mode toggle, no walk, a spell cursor that is up is
  cancelled first (Esc `0x6C`), and the escape recasts until it lands or its 20 s budget is
  spent; the planned end turns war mode off first and tries 3 casts.
- **Hostile players** (recall mode adds to the NPD rule "a hostile player within 12 tiles"): a red
  anywhere in view (Bastet struck 4.6 s after sight, docs/PLAN.md "Red sighting") and a player
  named in "<name> is attacking you!" (seen or not: Bastet attacked hidden; that notice came 4/4
  times from players and never from a monster in the store). Not just once per tick: every state
  read, every human pause (every 0.2 s and at its end, as loop_lumber's `pause`) and every wait
  for a server answer (`wait_for`) checks, so the recall goes out at once (`PlayerThreat`). A
  drag (lift → drop) is never interrupted.
  **Known PKs** (since 2026-11-30, user: "have runner mark players attacking us as known PKs", after TAZZY and Tazo
  Corleone went for Logan on Tidal Tomb level 2): every player named in "<name> is attacking you!" is marked in the
  store (`known_pks.mark`, source runner; "known PK from now on: <name> (attacked us)"), his serial when in view or
  last seen. The hunt runs from a known PK as from a red, whatever his notoriety but an ally's green (`hostile_player`:
  the leave on sight in recall mode, the flight's hostile spots), in this run and every later one; the lumber runner
  reads the same list (`ctl pk`). A line starting lowercase ("a shade wolf …") or naming a monster in view is none.
- **Refused recall** (`--recall-spot X Y`, default the arrival): Outlands dungeons allow
  Recall/Gate only within 8 tiles of a golden gate (docs/research/TRAVEL_DEATH.md). When the
  recall home fails where we stand (escape's new `restricted`: RunUO's 501802 "Thy spell doth not
  appear to work..." / 1019004; Outlands' own, live: "Magical travel from inside a dungeon is only possible near golden
  moongates." (a tome charge recall in a dungeon, 0.05 s after the button; 2026-10-17, 2026-11-04) and "Magical travel
  is not allowed in this location."; no retry on either; or any other failure but death,
  mana, reagents), the runner walks to the recall spot (running on a survival leave) and recalls
  again; from then on it walks there first when it stands within 2 tiles of a refused tile. The
  route margin (`--leave-per-step`) is measured to the recall spot. A recall that still doesn't
  land stops the run (urgent `threat` juncture with the failure).
- **At home**: the weapon back on, then `--bank-gold N`: with N gold or more in the pack, find a
  banker (a known "the banker" click label, else single-click the human NPCs within 18 tiles,
  nearest first: the bank errand's search, now `agent_link.find_banker`), walk within 3 tiles,
  say "bank" and drag every gold pile from the pack into the box right after it opened (job
  event `bank`: `amount`, `piles`, `box_gold` = the gold coins in the box afterwards, checks not
  counted, `banked_run`). Then rest as in the NPD; after a hostile player wait until `--pk-wait`
  has passed since the leave; past `--timeout` or `--kills` the run ends at home; else recall in.
- **Stationary Penalty**: it comes at once after most recalls (above), so on arrival the walk to
  the fight spot or the penalty walk clears it before the first attack. The 60 s travel lockout
  after a recall stops harvesting only [INFERENCE: nothing in the captures shows it limiting
  combat]; the runner doesn't wait for it.
- **Crawl** works with it: the floor graph builds from the landing (Urukton offline, map0: 4,789
  tiles, 178 route steps deep, 74 waypoints; `crawl.py floor --spot 5248 2821 --start 5248 2821
  --z 33 --memory ''`). Not recommended there (below).
- **The visit's start** (user 2026-12-16: "After stepping through to level 3 of a dungeon, Logan stands there for
  several seconds doing nothing"; `HuntLoop.read_store`, `start_visit`, `new_crawl`): what a visit's start takes from
  the store is read once at the run's start, at home before the recall in ("the store, read before the way in: N
  visit(s) and M event(s) for the return threshold, K fight(s) for the crawl, the floor from (x, y, z) (s: visits s,
  fights s, floor s)"):
  - the return threshold's visit rows and `death` / `leave` / `dropoff` / `oxygen` events since
    `hunt_return.LIVE_SINCE` (`memory.job_events(..., kinds=...)`: 1,849 of the store's 86,642 hunt events);
    each visit's start adds only the run's own rows since then, so every visit's threshold is still the whole
    store's;
  - the crawl's fights (`crawl.prior_fights`: every `fight` event priced by its loot, and the older kills rebuilt
    from the event log, the slow part); on the landing `crawl.load_prior` adds only the spot's zone stats from the
    visit rows;
  - the crawl's floor from the map, when the last `--enter-via` teleporter's landing is known (the store's or the
    seeds' teleporters): `crawl.floor_ahead` builds it from there without the level's ground items (none in view
    yet), and `Crawl.setup` takes it when we land on that tile with the same teleporters known ("crawl: the floor
    built before the recall in (s)"); else it is built on the landing as before (0.7-3.6 s live).

  Live 2026-12-16 the first visit's start read all of it on the landing: 12 runs, 13-27 s from "the hunt: arrival"
  to "return threshold" (median 14.5) and 15-29 s to the first act ("All Guard Me", the first patrol), Logan and the
  pets standing on the teleporter's landing where monsters and players arrive; the later visits 0-2 s
  (docs/NOTES.md "The arrival stall").
- **Memory**: `travel` job events per recall leg (`leg` in / home, the escape result: ok, method,
  rune, from, to, elapsed_s, attempts, tries, charges, failure); the `leave` event's `recall`
  (ok, method, from, to, attempts, failure, `refused` = the first try's failure and tile,
  `walked_first`), `react_s` (rule fired → recall start) and `cursor_cancelled`.

**Urukton Bluffs** (2026-10-03, the overseer's scouting, docs/NOTES.md): the rune lands at
(5248,2821,z33) on a raised landing inside the sanctuary ("You are entering a sanctuary
dungeon."), a golden moongate at (5246,2822) where recall is allowed (the recall spot default,
the arrival, is 2 tiles from it). Orcs, orc mages, an orc lord and a cave bear are on lower
levels with innocent prevalian soldiers fighting them; Shackleworth died in a manual fight ~85
steps from the landing, losing ~94 hits in 15 s (about 6 hits/s). So: fight at the landing (the
default), a small pull range, no crawl, and leave early: a recall takes ~2.1 s and a hit can
disturb it. Overseer command:

```
run hunt --enter-recall 0x57C3DEB6 --enter-rune "Urukton Bluffs" --leave-recall 0x57C3DEB6 --bank-gold 1 --target-name "" --pull-range 4 --heal-at 0.85 --leave-at 0.7 --leave-multi-at 0.9 --mana-reserve 999 --gheal-min-missing 1 --timeout 3600
```

### Taking the loot home (`--return-at`, `--drop-off`; user request 2026-10-17)

User, after two deaths to reds with a full pack: "modify the runner to leave and drop off loot once the value of our
loot exceeds the risk/reward of being killed by reds or mobs, like the lumber runner does" (`harness/hunt_return.py`).

- **The rule** (the lumber runner's, LUMBER_LOOP §6 "Return trigger"): the carried value grows at `r` gold a minute
  on the level, a death (reds or monsters, `h` a minute) loses all of it, a round trip costs `T` minutes; the cost
  per gold banked, rT/V + hV/(2r), is least at **V\* = r·sqrt(2T/h)**. A visit leaves once what it added reaches
  V\* (the value carried at the visit's start is a load a drop-off didn't take: it doesn't count), or when the pack
  is within `LOOT_WEIGHT_MARGIN` of full, or a gold pile had no room in it (`gold_no_room`, until we are lighter:
  "taking the loot home: no room for gold (w/max stones)"; live 2026-11-12 at 435/450 every pile of ~14 stones was
  left on its corpse, the leave waiting for 440). A gold pile without room ends neither the loot nor the corpses:
  the lighter items behind it are still taken (since 2026-12-18), and since 2026-12-19 the next corpses are still
  looted for theirs (live hunt-20261219-133617-976d at 413/450 after "no room for gold coin (~34 stones)": five
  corpses on the way out "not looted", their items with them). Only a pack within `LOOT_WEIGHT_MARGIN` of full walks
  to no more corpses ("weight w/max: not looting <name>").
- **Room for one kill's gold** (run review hunt-20261219-130056-6097, P0/P18): the visit also leaves once the room
  left in the pack (the limit less `LOOT_WEIGHT_MARGIN` less our weight) is under one kill's gold here, before the kill
  whose gold would stay on its corpse. One kill's gold is `hunt_return.GOLD_PILE_Q` (nine in ten since 2026-12-21:
  three in four left "no room for gold coin" on 18 of 22 live full-pack visits, docs/NIGHTLY_TODO.md) of the place's
  `loot` events with gold (5 or more, `GOLD_PILE_MIN_N`; refusals and empty corpses don't count), at
  `combat.GOLD_WEIGHT_PER` a coin. Live 2026-12-19 13:11 on Tidal Tomb 3 the pack stood at 437/450 with V\* 102,780 gp,
  and a greater razorfin's ~2,900 gold (29 stones) stayed on its corpse before the leave. Its 69 level-3 kills in the
  store: three in four 3,001 gold or less, so 31 stones kept and the leave from 410/450. V\* (`--return-at auto`) is
  capped at what the pack holds: its gold from the visit's start to that weight, with the items in the model's share
  of the value. Off with `--xp-farm` (no gold looted) and `--gold-reserve` (the gold stops for the items, their own
  leave). The log at the visit's start: "return threshold: home too once the pack has room for less than one kill's
  gold here, at 410/450 stones (75% of 69 kills here brought 3001 gold or less: 31 stones); V* capped at 38874 from
  102780: the pack holds ~30900 gold more" (from 100 stones); the leave: "taking the loot home: room for 29 stones of
  gold, under one kill's here (31 stones, 3001 gold a kill) (411/450 stones)".
- **The way home's kills** (live hunt-20261219-144506-d5fc 15:10-15:15, TT 3: the pack passed the gold-room leave on
  an oxygen leg's loot, the leg fought on 2.5 min and the hunt home after it 2 min more, ten kills, seven piles left):
  - Room for them too (`GOLD_ROOM_HOME_KILLS` 0.02 kills a route step beyond `crawl.HOME_R`, each at the gold nine in ten
    kills here stay under): 228 route steps off, room for one kill's gold and ~2.2 more, so the leave and
    its hunt home start with room for what the way home kills. "taking the loot home: room for 90 stones of gold,
    under one kill's here and ~2.2 more on the 228 route steps home (95 stones, 3001 gold a kill) (350/450 stones)".
    A hunt home for the loot goes on to its own end (inside `HOME_R`, `HOME_MAX_S`, nothing to patrol to) though that
    reason lapses as the steps shrink (`loot_home`).
    **0.07 (nightly 2026-12-21, no batch; live for four trips on 2026-12-25) is undone.** The simulator likes it: 192
    paired seeds, the same gold a trip in 10.9 min for 13.3, banked an hour 149,192 -> 181,998. But its level 3 is nearly
    empty of players (one in view 2 % of the time; its rates are level 1's of October), live over the five runs of
    2026-12-24/25 another player is in view 7 % of the time on level 3 (0-16 % a run, 13 % on 2026-12-25) and 15 % on
    level 2 (8-24 %) (user: "TT is somewhat crowded now so I'd expect fewer mobs to be up on the walk to the gate"). Live the way
    home brought 6.3 kills (84 trips at 0.02, ~110 stones' worth, 3.4
    piles left), on 2026-12-25 3.7; 0.07 kept 290 stones 231 steps off and 325 at 246: home at 245/450 with 28,047 gold
    banked and at 128/450 with 13,098. Don't settle a rule about how many monsters stand somewhere in the simulator before
    its crowd is the level's (docs/NIGHTLY_TODO.md tt3-crowd).
    With the live crowd (nightly 2026-12-26; docs/SIM.md "Tidal Tomb: other players on every level") 0.045 brings no more
    than 0.02 (48 pairs: -1,864 +- 7,583 an hour), nor does 0.07 (+1,689 +- 3,352); they leave with under 300/450 stones on
    25 of 188 and 42 of 201 trips against 2 of 185.
  - Hunting on from an empty way home, once a visit (`HOME_AGAIN_KILLS`, built 2026-12-26, **off**: 0; run review
    hunt-20261225-153133-56f1 finding 2): the hunt home over, its reason lapsed, room for more than that many kills' gold.
    With 0.02 it fired on 2 of 184 simulated trips and changed nothing.
  - The hunt home's end and its reach are looked at on each step of a patrol walk too (`HuntLoop.patrol_stop`, since
    2026-12-24), not only at the tick: a walk runs on from waypoint to waypoint without one (`Crawl.chain`). Live
    hunt-20261224-132939-b452 14:07:37 he was 10 tiles from the exit teleporter, ran a lap of 15 waypoints and left from
    the same place 57 s later.
  - The pack full for gold on the hunt home (no room for one kill's gold, `HOME_WEIGHT_RUSH`): no seek toward a
    monster in view, no wait at the waypoints, no 'All Patrol' pull: what is on us, the pets or in reach is fought,
    nothing else taken on. "hunting home with the pack full for gold (425/450 stones): no seeking, no waiting at the
    waypoints, no pull; fighting only what is on us, the pets or in reach". The hunt home itself stays (user
    2026-12-14: far leaves die more).
  - **A patrol walk keeps out of the awake shooter's shot its waypoint was chosen clear of** (`Crawl.round_shot`,
    `PATROL_ROUND_SHOT`, since 2026-12-24). Live hunt-20261224-192936-0025 19:35:38-55, Tidal Tomb 3: another player
    fought a giant astral zoa 14 off, our pets by it without a fight, 'All Guard Me' after 10 s. `choose` took waypoints
    with a way round its shot, the walks took the short way through it: nine walks in 13 s, each 3-4 steps into its
    sight, stopped, the cover back. Spells begun in those moments landed after: 43, 43, then 48 after a step into its
    sight at 57 hits for a Discordance; dead. That step is refused now below --heal-at at a caster not on our pets
    (`BARD_STEP_HURT_UNSHOT`). Nor nearer an awake melee monster no pet holds yet, to within its reach + 4
    (`BARD_STEP_NO_NEARER`, since 2026-12-27; playbook P2, P3, P20; "... nearer an awake melee monster no pet holds yet";
    live 19:46:36 a step from 4 to 3 off a razorfin closing on him: -27, -31 and 48 of bleed; test_sim
    `test_bard_step_coming`; docs/SIM.md "Tidal Tomb: the run review of 2026-12-27"). Simulator, Tidal Tomb 3, 192 paired seeds: 8 runs played differently, 6 to 5 with a Logan
    death, 122,233 to 122,378 an hour; the step's rule never came up. test_sim `test_patrol_round_awake_shot` (the live
    nine walks on the old code, none on the new), `test_bard_step_hurt`.
    **A way round through a kept-out room is none** once two walks stopped in such a shot within 15 s (`SHOT_BOX_N`,
    `SHOT_BOX_S`, `Crawl.shot_tiles`, for 75 s): the crawl takes a waypoint on this side or waits out of the shot. Live
    hunt-20261224-202436-f8d4 20:30:54-20:31:22: the only way round a giant combustive zoa led through the --crawl-avoid
    room; the planner counted it, the walk (the room's tiles cost 30 each) crossed one tile of the shot instead and was
    stopped on it, ten rounds in 28 s. test_sim `test_patrol_round_one_shot_tile`: 10 stops to 2. Simulator, Tidal Tomb 3,
    384 paired seeds: 18 runs played differently, 11 and 11 with a Logan death, 122,301 to 122,143 an hour, damage on
    Logan 432 to 429 an hour. Not kept: the room closed from the first (50 runs in 192 differ, 12 with a death) and a shot tile
    priced at 1,000 (13).
  - Tried and not kept (2026-12-24, run reviews hunt-20261224-141006-5bb5 findings 2-3, -162139-9c0d finding 3), Tidal
    Tomb 3, 96 paired seeds each, against 3 runs with a Logan death, 124,738 an hour, 117 damage on Logan a run: a bard
    cursor answered though a potion is due (at 40 % hits or more): 4, 123,553, 122; no loot walk over 2 steps while a
    fighting pet is under 40 %: 2, 124,401, 124; the loot tile judged again on the way and on arrival: 3, 124,971, 120.
  - Tried and not kept (2026-12-24, run review hunt-20261224-132939-b452 finding 1: seven idle monsters fought with the
    pack full, their gold left, up to 214 s of three trips): no `front` at an idle monster off the route home, walked
    past instead. Simulator, Tidal Tomb 3, `--at-hunt --minutes 60 --others`, `PACK_WEIGHT=(100,450)`, 96 paired seeds;
    front at all / only at those within 3 of the route / only at those on it: value an hour 127,009 / 126,741 /
    128,744, damage on Logan a run 140 / 151 / 147, 2 runs with a Logan death each, pet deaths 17 / 27 / 19. They wake
    as he passes and are fought anyway. A batch without `PACK_WEIGHT` never fills the pack and shows none of this.
  - The same on the leave walk, whatever the leave's reason (`LEAVE_WEIGHT_RUSH`, the V* leave too; run review
    hunt-20261219-161551-c22a finding 3: Aegis 3, past one kill's gold at 434/450 on the walk to the gate, a doppelganger
    8 off pulled, a chaos knight's ~1,191 gold left): once the pack has no room for one kill's gold (`gold_full`: the
    weight leave's "full" read on its own; with no gold-room estimate from the store yet, this visit's gold a kill after
    3 kills), no 'All Patrol' pull, and the pull takes only an idle monster within 3 tiles (`LEAVE_RUSH_R`) of the route
    on to the gate; what is on us or the pets is fought and the pets finish what they have. "leaving with the pack full
    for gold (434/450 stones): no pull; fighting only what is on us, the pets or in the way to the gate", "walking past
    a doppelganger 0x0009691F at 8 tiles, off the way to the gate: no room for its gold".
  - The weight leave due on an oxygen leg (between its fights): logged once a leg; with the gate's fought walk inside
    the air (`OXY_WEIGHT_BAIL`, the leave for air's own test) the leg stops short and the tick leaves for air ("taking
    the loot home for air: ... (the pack full for gold: 425/450 stones)"), else the refill first. "oxygen: taking the
    loot home: no room for gold (425/450 stones); the gate 45 steps off within the air: leaving the leg for it" /
    "...; the refill first, the leave after it".
  - Simulator, TT 3 live-like, 192 runs, the three off / on: runs with a death 9 / 7, value an hour 113,259 / 120,193,
    damage on Logan an hour 621 / 580, pet deaths 84 / 68 (docs/SIM.md).
  Only between fights: nothing on us, nothing engaged, no corpse to loot.
  The leave is planned (severity `return`: no `threat` juncture, the walk to the gate at a normal pace with the
  pets following and waited for, the crawl doesn't mark the place) and the run goes back in.
- **The inputs**, from the store at each visit's start, this character's within 120 tiles of the spot since the first
  live-server run (2026-10-15 21:07; the test shard had no player killers):
  - `r`: the loot's value a minute from the visit rows: their gold plus the priced items of the `loot` events inside
    them (priced as the carried value is). Until 2026-12-18 gold only, which left early: the carried value counts the
    items, and live since 2026-10-15 they were 9.28M against 19.03M gold (user 2026-12-18 chose this). The log line
    says it: "return threshold: home once this visit adds N gp (V* = r sqrt(2T/h): R gp/min, I of G in items; ...)".
  - V\* lies within 40,000-250,000 (the floor 5,000 until 2026-12-18; user: "raise the floor to 40k", after the first
    live Time Dungeon run went home 2.5 min in at V\* 25,646 from the priors). From the live store that day, gold-only
    V\* → this rule: Maus 3 40,912 → 58,690, Petram 3 58,225 → 81,712, Cavernam 3 72,718 → 101,100, Tidal Tomb 2
    81,768 → 122,080, Inferno 2 116,337 → 132,661; Time 1, Shadowspire 1, Maus 2, Ossuary 2 and 3 at the floor.
  - `h` (user 2026-10-17: "count red escapes as part of the risk"), split as the lumber runner splits it: player
    encounters a minute × P(death | encounter), plus monster deaths a minute. An encounter is a `leave` for a player
    (red in view, hostile grey, "… is attacking you!"), or a PK death with no such leave. The encounter rate is
    Gamma-Poisson, (1 + encounters) / (60 + minutes); P(death) is Beta(1, 3) with PK deaths against escapes. A
    death is a PK death by its cause, or a player leave within 300 s of it: both of 2026-10-17's were logged
    "unknown"/"pk" with the leave for the red a moment after. Monster deaths: (0.5 + deaths) / (60 + minutes).
    Priors [INFERENCE].
  - `T`, measured since 2026-10-17 and in three parts, each the mean of its samples with a prior worth one sample:
    - the way out: the `leave` event's `out_s`, from the leave firing to home; prior 1 min;
    - the drop-off: the `dropoff` event's `elapsed_s`; prior 0.5 min;
    - the way in: the visit row's `in_s`, from the recall in to the arrival; prior 3 min.

    The priors come from that day's logs: a red leave home in 9 s, the steward and the drop-off 29 s, walk-ins of
    3.5 and 2.2 min. Waiting out `--pk-wait` and resting to heal aren't a return's cost, so they aren't counted.
  - Live 2026-10-17 15:40: 1314 gold/min. 6 player encounters, 2 fatal (P(death) 0.30), and 1 monster death in
    78 min: h 0.026, a death every 38 min. T 4.5 min, all priors so far. **V\* ≈ 24,400**; the deaths-only
    model with T 6 min gave 26,700.
- **The carried value**: the pack's top level and the loot bag at any depth (where loot lands, "Loot" above; our bags
  of supplies aside): its gold plus every item
  priced in the store under `loot:<name>` (the client's name, lower case, no " : N" or article), else a kind's row
  (`loot:aspect core` 10k for an unseen core, `loot:skill scroll`). Priced 2026-10-17: the user's (research materials
  25k, 23k since 2026-12-18, plant chemicals 1k, chromatic core 35k, gold ore map 12k, avarhide skinning map 15k, blood aspect core 14k,
  arcane scroll 1k, other cores 10k), the wiki's gem prices (citrine 20 ... diamond 100), the Discord #buy ladders
  for the other ore, skinning and lumber maps (2026-10-04), distillations 1k, phylacteries 1.5k, skill scrolls 5k.
  Treasure maps since 2026-12-24 (the user's, buy offers): level 1 4.5k, 2 9.5k, 3 20k, 4 32.5k, 5 58k, 6 80k; level 7
  has no buyers and stays unpriced. A map whose level the client hasn't shown (graphic 0x14EC, "map") counts
  `loot:treasure map`, 18k: the mean of the 51 maps the store has a level for (9/15/17/7/3 of levels 1-5; the user:
  level 1s really do drop less in higher-level content like Tidal Tomb 2 and 3).
  A full house chest gives the item back ("That container cannot hold more ..."): the drop-off then logs
  "drop-off incomplete: not moved into the chest: ..." and the run goes on with it in the pack (`dropoff.REFUSED`,
  `MERGED_S`; live 2026-12-25 00:53:43 three refused items were logged as stored). The user makes room.
  A skill mastery orb 7k (user 2026-12-24). A bouncing air bubble 550k (user 2026-12-24; Tidal Tomb's rare, graphic
  0xDD8F, valued by it: nobody asks a looted item's name before the drop-off). In homes.json's `to_chest` since that
  day: live 20:12:47 (hunt-20261224-195224-f0e6) the drop-off asked its name, found no rule for it and left it in the
  pack, unlogged; the user put it away by hand.
  Aspect cores by kind from the Discord posts since September (NOTES "Loot prices for the return rule").
  `ctl lumber price "loot:<name>" <gp>` adds one.
- **The drop-off** (`--drop-off`, default on; homes.json `dropoff`): home after any recall (since 2026-10-21 Logan
  Wolf's house, his tome's default rune; before, the rental room through the house steward): `home.at_home` → the walk
  to the landing tile → `dropoff.run` (the user's Razor drop-off and the chest); the run then rests there and recalls
  back in from the house. The tomes sit in the wooden shelf (homes.json step `in`): back from a trip the client has
  forgotten its contents, so the drop-off opens it and waits for them. **The loot bag** (since 2026-12-16): the
  script's "from backpack" entries take from it closed, as they take from the pack (the user's drop-offs: the
  pouch's aspect cores, gems and gold went with the picks, 20261214_103906 8144.4-8144.5). **Since 2026-12-17 everything
  the entries leave in a loot pouch goes into the chest** (user: "We should really be dropping off ALL the loot gathered
  ... just drop off everything that isn't our own instrument or crook"; `dropoff.bag_loot`), named or not: only the kit
  stays, a crook, the pouches and the instruments our loots didn't take. A looted instrument is told from ours by its
  serial in the hunt's `loot` events (`HuntLoop.loot_items`: 14 days of them at the run's start, then the run's own),
  as the world model has no names for a closed pouch's items (live 2026-12-17 a looted drum and the user's gemshorn,
  both nameless). With no instrument of ours left in the pack one looted instrument stays to play, as the vault can be
  empty. A loot bag that is not a pouch (one the user set with `ctl lootbag set`) keeps the homes.json `to_chest` rule; so
  does the pack's top level, which holds the user's own things. The bard skills play ours first too
  (`tamer.pack_instrument`: the graphic order put the looted drum ahead of the gemshorn). Items left are lifted into
  the chest after the bag is opened as the user opens it: its first double-click sets a live trap off (a hit, "You now
  have N trapped pouches remaining."), the second opens it (`pouch.open_container`; log "; opened the loot bag 0x… for
  them"). A non-pouch loot bag is also opened for an item left in it that the world model can't name (no client hovers
  a closed pouch's items; live 2026-12-16 14:04 a carpet dye stayed in the opened pouch, nameless): once open, the
  nameless ones are named by the item query a hover sends and go to the chest when `to_chest` names them
  (`dropoff.unnamed_in`). The trap is spent only then: a bag the entries emptied is never double-clicked. A spent pouch stays spent
  (it opened at once 27 min later). A drop-off that can't run (not at home, an
  item out of reach, a container that won't open) ends the run at home with the load (`Abort`, task_failed; a
  `dropoff` job event with the error): until 2026-10-21 the run went back in with it (live 22:32:36, 25.5k gp back
  to Maus Near 2). A refused step still lets the run go on. The simulator has no home (`--no-drop-off` in run.py's
  defaults); it counts what we carried at each landing home as banked (docs/SIM.md "Red players", "Gold banked").
- `--return-at auto` (default) | `off` | `GOLD` (a fixed value).

### Gold kept off the pack for items (`--gold-reserve`; user request 2026-12-19, off by default)

The user (2026-12-19): "it should probably stop looting gold earlier to leave more carrying weight available for loot
and so it can stay longer in the deeper level and waste less time going home" (a check can't be made in a dungeon: the
gold is carried). `--gold-reserve N` keeps N stones for items: a gold pile that would eat into them stays on its corpse
("weight W/450: keeping N stones for items (--gold-reserve): gold stays on the corpses from here"), the items are still
looted, and no "no room for gold" leave follows. The visit then leaves by the marginal value theorem: once the items
alone, since the gold stopped (`GOLD_CUT_MIN_S` 120 s of them first), bring less a minute than the load has since the
recall in (the walk in's gold too) with the way out and the drop-off still to come: "taking the loot home: the items
alone R gp/min since the gold stopped (M min), under the visit's A gp/min with the trip". A full pack and V* still
send it home.

**Why it's off, for now** (simulator, Tidal Tomb level 3, `--runs 16 --minutes 60 --seed 17 --jobs 4 --others --prior
harness/data/harness.db --set "sim.world.PACK_WEIGHT=(61,450)"`, the level 3 arguments, the -- `--vet-range 5`; the
first pair with `--team "AlaFlambe, Bussin"` while the simulator's defaults were being changed under it, the second on
32993da's defaults, the widows, Command 15, 19 links, back to back):

| | banked an hour | net of deaths | gold looted an hour | kills an hour | runs with a death | deaths an hour |
|---|---|---|---|---|---|---|
| off, AlaFlambe and Bussin | 72.9k | 54.3k | 106.5k | 174 | 10 of 16 | 0.98 |
| `--gold-reserve 60`, AlaFlambe and Bussin | 50.1k | 39.7k | 63.4k | 137 | 8 of 16 | 0.75 |
| off, the widows (the default) | 84.5k | 55.8k | 113.5k | 189 | 13 of 16 | 1.47 |
| `--gold-reserve 60`, the widows | 61.7k | 50.3k | 66.3k | 145 | 7 of 16 | 0.65 |

Less value an hour, but fewer runs with a death: the user's point that the trips cost something besides minutes
holds in the simulator, where each load means a fought walk back across levels 1 and 2 (the second pair's deaths
fell 13 -> 7). The default stays off because value an hour fell in both pairs and the simulator's level 3 kills far
more often than live: hunt-20261218-234847-ee7b ran four loads with no death, and the simulator's 0 of 8 without pack
weight (docs/SIM.md, 32993da) came from the same team. The trade-off is the user's to call.

The simulator prices no items (its loot is gold), which favours the default. Live, the items are a small share:
hunt-20261218-234847-ee7b's first two loads were 37.9k gold + 5.9k items, then 35.9k + 4.6k, about 0.9k gp a minute
from the items against ~3.6k a minute for the whole trip with its 4-minute run home. While the items earn less a
minute than the trip average, staying for them loses value, and leaving gold on the corpses loses it too. The pack is
full of gold (~0.01 stone a coin: ~380 of Logan's 450 stones after his 61 of kit) before V* (~50k), so the weight
decides when a visit ends.

### XP farming (`--xp-farm`; user request 2026-12-12)

User: "a new 'XP Farming' mode to the hunt runner where it doesn't loot gold, only items until it is getting close to
full weight", gold "skipped entirely so we can gather more valuable loot", and "withdraw more vet supplies and GHeal
potions than the usual loadout, and of course it needs to go home to resupply once it runs low". A kill's mastery-chain
XP is the creature's gold value times our damage share, looted or not (docs/NOTES.md "Experience"), so the gold costs
no XP; at ~0.01 stone a coin it was what filled the pack (~38k gold a Tidal Tomb 2 visit).
- **Loot:** corpses are opened and their items taken as before (`worth_looting`); gold piles are left. The XP tally
  still reads the corpse's gold.
- **Home:** only for a full pack (`the pack is full (w/max stones)`), low supplies or a leave rule. No V\*, no "no room
  for gold", no home for air (`oxygen_return` off: the refill legs instead). Breaks stay the Seer's `ctl stop
  --after-trip` (user: no runner-timed break).
- **Supplies:** before each recall in at home (`top_up`), the vet supplies are topped up to `--carry-vet` (default
  `XP_CARRY_VET` 400) and the heal potions to `--carry-heal` (`XP_CARRY_HEAL` 90) from the house's storage shelf, beyond
  the loadout the drop-off's Resupply gave (`shelf.retrieve`: the shelf's stock pane paged to the item's row, "Retrieve
  Items" 0xBEC6217A answered with the amount). It takes `CARRY_PROBE` 10 first to learn the weight a unit, then the rest
  as far as the pack keeps `CARRY_ROOM` 150 stones free for the loot. "top-up: vet supplies 140 -> 400 (target 400; 260
  from the shelf 0x6CEB65CD; weight w/450)" and a `topup` job event; a shelf that is short or silent only logs it, and
  the trip goes with what it has.
- **Running low:** the vet supplies' leave as always (`vet_leave`, under 5 kills' worth); with `--carry-heal` also the
  heal potions': "low supplies: heal potions N left, under M" (`potion_leave`: under `POTION_FLOOR` 8 or 5 kills'
  worth at the run's rate, potions drunk a kill, a prior of `POTION_PER_KILL` 0.2; Total Refresh counts as drunk too,
  the safe side), and no trip in under that plus 10 kills' worth (`check_potions`), a `low_supplies` juncture (item
  `heal potions`) either way. Gold runs without `--carry-heal` keep neither rule (the loadout's 45 outlast a visit).
- **Simulator:** `--set "sim.world.RESUPPLY={'vet':400,'heal_potion':90}"` refills those stacks at each landing home (the
  simulator has no shelf); its summaries count `xp` (the kills' gold value times our share). docs/SIM.md "XP farming".
  test_sim `test_xp_farm`, test_ctl `test_shelf_retrieve`.

### The winter amulet (`--until-amulet`; user request 2026-12-12)

User, during the winter amulet event: "I'd like the runner to be able to farm a dungeon until it gets an amulet drop."
The server says it over our head (serial ours, type 0, hue 946), live 2026-12-12 17:54:29 on Tidal Tomb: "You have
received a winter amulet! It has been placed in your backpack." (the item "tidal tomb winter amulet", graphic 6289).
- `scan_events` takes a `speech_heard` starting `AMULET_TEXT` ("You have received a winter amulet") from our serial or
  the system's (a player saying it doesn't count): "the server: '…'", a job event and an `amulet` juncture (info),
  with or without the flag.
- `--until-amulet`: from then `finished()`, the wind-down of `--kills` / `ctl stop --after-trip` (the fights on us, our
  kills looted, out with the pets, home, the drop-off, exit 0): "LEAVING by the moongate: done: a winter amulet
  dropped", the intent "Finished: …, a winter amulet". On the walk in, the way back by the first level's gold gate.
  test_sim `test_until_amulet`.
- One per dungeon (user 2026-12-13: "once we have an amulet for a dungeon another will not drop"): the drop's clicked
  name is "<dungeon> winter amulet" ("mausoleum winter amulet", "tidal tomb winter amulet"; the tiledata's "winter
  amulet" alone). `held_amulet`: the run's dungeon (`escape.dungeon_at` of where we stand, else of the first
  `--leave-gate` / `--enter-via`) and an item in the pack at any bag depth or worn whose name less " winter amulet" is
  in the dungeon's name less "the" or around it [INFERENCE for the four dungeons with none seen yet: Ossuary,
  Cavernam, Mount Petram, Shadowspire]. With `--until-amulet` and it held, `run` refuses at home ("ABORTED:
  --until-amulet: the … winter amulet is ours already and the dungeon drops no other: not going in …") and from
  inside winds down as after a drop ("--until-amulet: the … is ours already: out with the pets, home, then done").
  test_sim `test_until_amulet_held`.

### After a death: the ghost home (user request 2026-11-29; `HuntLoop.ghost_home`, `harness/healer.py`)

The user, after Logan's death on Tidal Tomb level 2 (docs/NOTES.md "Tidal Tomb level 2: dead to a red mage on the
dead-end flight"): "from now on when we die on a run, the runner should extract our ghost from the dungeon (either via
ghost gate, crimson gate, yellow gate) and resurrect at Totem. Then when it has enough mana it should recall home. Oh
and it should resurrect the pets at Totem too if they're dead." Before, a death ended the run where the ghost lay
(`died`: the `death` juncture, halt "dead") and the user walked it by hand.

Now `on_error` runs the ghost run after the death juncture when the run has `--gate-dest` and `--leave-recall` (not
with `--no-ghost-home`). The guards are off for it (`check_guards`: a ghost drinks nothing, flees nobody, nothing hurts
it), and so are the monsters' danger zones on the routes. Its log lines start "ghost: ".
1. **Out** (`ghost_out`): "All Follow Me" and Team.follow's wait (a bonded ghost pet follows its master anyway; whether
   a live pet obeys a dead master was never seen [INFERENCE]: on without it). The nearest moongate by route
   (`ghost_gate_way`, one search to the nearest of them all; user 2026-12-14: "The runner should just take the nearest
   gate out when dead, including ghost gates") among the moongates in view (a ghost is also sent the **death gates**,
   wiki Moongates: "Monochrome. Seen only by dead players, scattered throughout dungeons much more than Dungeon Gates";
   live 0x40049EB9, hue 2825, at (6863, 1982, -88) on Tidal Tomb level 2), **every moongate known in the dungeon** of
   any hue and level (`known_gates`: `escape.dungeon_gates`, the scenarios' `gates` and `death_gates` and the captures'
   `harness/data/moongates.json`, plus the store's learned ones; a gate on another level has no route) and the
   `--leave-gate` ones. A known gate whose tile comes within `GHOST_GATE_SEE_R` (12) with no moongate on it: "ghost:
   the moongate at (x, y): none there, its tile N tiles off in view; the next nearest" (not counted among the 4).
   Before 2026-12-14 only the dungeon's gold gates were known: on Mount Petram level 2's arrival pocket the ghost found
   "no moongate in reach of (5570, 2866)" (NOTES "Mount Petram: the ghost on level 2 with no gate known"); now it walks
   93 steps to level 2's crimson gate (5639, 2888), out through the pocket's north strip (it fires only on a step S).
   **Learned gates** (`learn_gates`, every read): a moongate in view inside a known dungeon that neither the data nor
   the store knows is kept in the store's meta `moongates:<dungeon>` (tile, z, hue, serial, seen only as a ghost), for
   every later run: "moongates: learned the one at (x, y) in <dungeon> (hue H, 0x..., seen as a ghost)". Hue 0 gates
   (a player's Gate Travel) are left out. `python harness/sim/gate_scan.py` rebuilds `moongates.json` from every
   capture. None in reach with spell fields in view (a red's Wall of Stone: live 2026-12-13 02:19:42 the ghost gave up 2 s
   after the death, "no moongate in reach of (5216, 669)"): "ghost: no moongate in reach with N spell field(s) in view
   (a Wall of Stone): waiting up to S s for them to fall" (their `FIELD_LIFE_S` left + 2 s, `GHOST_FIELD_WAIT_S` 20 at
   most), then the way again. None in reach: the `--leave-via` teleporters up first. Beside it the pets again, then the step onto it (a
   ghost's step opens the menu: NOTES "Corpse run"; no menu: a double-click), `moongate.travel` to `--gate-dest`. No
   menu or no `--gate-dest` on it: the next nearest, 4 gates stepped onto at most. "ghost: to the moongate at (x, y): N steps, the
   nearest of M". [INFERENCE: a death gate's menu is the gold gates' one with Totem; never opened.] A Report Murder
   gump up meanwhile: Decline (user 2026-10-10).
2. **The healer** (`ghost_resurrect`): `healer.HEALERS[--gate-dest]` (Totem: Jacinda at (3862, 2883); a gate's Totem
   row lands on one of 13 tiles, 6-27 route steps from her). The walk stops the moment the "Resurrection" gump
   0xB04C9A31 opens, then Accept (button 1). The gump comes on the ghost's step into 4 tiles of her, from any side, her
   sight not needed, but never within 2 s of her last offer to anyone (docs/NOTES.md "Jacinda's offer, measured": 71
   live offers, 29 of them behind her hut's walls by our map; the 4 steps in without one came 0.16-1.26 s after another
   ghost's offer or ours). Moving off after it can void the Accept: "You have moved too far from your original location
   to be resurrected." came live from 5 tiles off, while 3 still worked. No offer or no resurrection: off 8 tiles and
   back, no sooner than `GHOST_OFFER_GAP_S` (2 s) after the walk off began, 3 walks (live 2026-12-05 16:02: walk 1
   stepped in 1.26 s after another ghost's offer, and walk 2 got it). "ghost: resurrected at (x, y, z): hits 100/100,
   mana 10".
3. **The pets** (`ghost_pets`): dead pets in view get the healer's "Resurrect Followers" gump 0x4C1DAFEB, which comes
   as we (alive, dead pets with us) move into his range, not while we stand there (live 17:19:02: the user walked 9
   tiles off and back). The walk off (`ghost_away`) goes `GHOST_AWAY` out on the gate landing's side (the way in, where
   the resurrection's offer came), east only without a route there, and comes back no sooner than `GHOST_OFFER_GAP_S`
   after it began: from Totem's nearest landings, (3857, 2878) and (3859, 2890), it is 3 steps each way, and the
   healer's 2 s since the resurrection's offer would not have passed [INFERENCE: the gap holds for the pets' offer too;
   live the shortest seen was 2.39 s]. A run started as a ghost (the go-home run
   after a death) claims the roster before its first guarded read, so its dead pets are known (live 2026-12-13 02:21:22
   "ghost: no dead pet with us" with both pets dead beside him). Off 8 tiles, back, every pet's toggle (button 10, 11, …) pressed, Accept (2): "ghost: the healer
   resurrected NightmareB, a volt wisp". Still dead after 3 walks: on home, named in the result.
4. **Home** (`ghost_recall`): mana 10 after the resurrection; the wait for `escape.RECALL_MANA` (11: a tome charge
   costs it too; ~3 s at the live 0.4 a second), "All Follow Me", the recall home, `home_landed` (the drop-off).

The run then ends as a death does (exit 1, task_failed) with the outcome on its last line: "ABORTED: died (pk): …
(the ghost out by the moongate at (x, y), resurrected at Totem; pets resurrected: …; home)", or "ghost home failed
at the <stage>: …". A `ghost_home` job event and juncture (attention home, urgent when it stopped; docs/OVERSEER.md).
A live pet left in the dungeon shows in neither `pets_dead` nor `pets_resurrected`, and home's landing check posts its
`pet_left_behind`. Simulator: docs/SIM.md "The ghost run home". The next run re-gears at home and fetches the pets
("The re-gear at home"), then goes to the corpse first after a death to monsters ("The corpse run").

### The re-gear at home (user 2026-12-13; `--regear`, `harness/regear.py`, `harness/vault.py`)

The user: "Right now a shift effectively ends when Logan dies, because I have to manually regear him with an
instrument, and manually re-aspect his armor. I'd like the runner to be able to pull a new supremely melodious
instrument from the magic item vault at home, put it and the crook in the bag within the backpack, activate the crook
and play the instrument so it is set as our default, aspect his armor with Command, put the spellbook in his hand and
re-aspect it to the last aspect it used, put his blessed clothes and amulet back on, retrieve the pets if they were left
behind and then heal them to full, then resume the appropriate dungeon crawl." The steps follow the user's own re-gear
(capture 20261213_125400, docs/NOTES.md "The re-gear at home").

**When** (`HuntLoop.regear`, with `--pets`, `--regear` on by default): at home (homes.json, `home.at_home`) first thing in
`recall_in`, ahead of the repair bench and the kit checks (`check_aspect`, `check_instrument`, `check_vet`), which then
pass. `regear.needs` reads the state for what is missing; nothing missing: nothing is opened or sent, the run is as
before. Its reasons are logged in one line: "re-gear at home: mausoleum winter amulet not worn; no armor on the gloves;
no spellbook in hand; the armor aspect off (no piece in hue 1782); no instrument in the pack; a crook in the backpack
(or, with pets, "no crook": none in hand, bag or pack); pets not here: Bussin; dead pets: AlaFlambe". Then a walk to
the landing tile (the vault and the shelf are within 2 of
it) and the steps, each only when its part is missing, each logged "re-gear: …":
1. **The outfit**: the saved outfit's worn items (clothes, the winter amulet on 0x3A, every worn layer but the hands,
   the armor, hair, beard, backpack, mount and bank) found in the pack go on by double-click ("re-gear: wearing
   mausoleum winter amulet 0x43EE3ABC (layer 0x3A)"); a death robe on the layer is taken off first (the server deletes
   it as it comes off: "re-gear: the death robe off 0x…: the server deleted it", live 2026-12-13 18:03:44); another item there
   stays ("not wearing …: layer 0x3A holds …"), the user's swap, and is no need either (live 2026-12-13 20:10:53 the
   Mausoleum amulet worn for the saved Shadowspire one ran an empty re-gear). Then every empty layer of the saved outfit's armor: the saved piece, else a pack item whose
   tiledata layer is that layer (the shelf's replacement); none in the pack: one storage shelf Resupply first ("re-gear:
   the storage shelf's Resupply: …"). A layer still empty: the run ends (below). Each double-click waits for the
   `2E`; cliloc 500119 "You must wait to perform another action." clicks the same item again (3 tries).
2. **The hands**: a crook held goes into the bag ("re-gear: the crook out of the hand 0x… into 0x445BD9FB"); the saved
   spellbook (else a spellbook in the pack) is lifted and equipped on layer 0x01 ("re-gear: the spellbook 0x42235568
   in hand (layer 0x01)"). The weapon the runner keeps in hand (`rearm`) becomes the book.
3. **The aspects**: the aspect to put back is the one the gear wore last (user 2026-12-15: "my original instruction was
   to reapply whatever the last aspect was after death"). Gear in another aspect's hue than the saved one is the
   user's choice: kept, nothing activated, and saved into the outfit as the aspect to put back from now on
   (`regear.adopt`, before `needs`: "re-gear at home: the spellbook in hue 2599, not the saved 2843: the user's aspect,
   kept"; the book's aspect named only when the menu shows its hue). An aspect is off only on **plain** gear, which is
   what a death leaves (docs/NOTES.md "A death takes the aspects off"): the book in hand in hue 0, the armor in its
   material's hue (`regear.PLAIN_ARMOR_HUES`, agapite 2425; `regear.suit_hue`: the aspect hue is a non-material hue on
   more than half the saved suit's worn pieces, so a piece that never takes an aspect, the command aspect helm, is
   outvoted). Then, or when step 1 or 2 put armor or the book on and no outfit is saved, the menu ("[aspect"): a plain
   suit gets the saved armor aspect, the armor section stepped to its hue ("re-gear: the armor aspect Command: Command
   aspect armor activated. (2387 -> 2382 essence)"; no outfit saved: the menu's when `aspects.armor_check` fails); a
   plain book gets the saved spellbook aspect, the section stepped to it (by name when the outfit has it, else to the
   one the menu shows in that hue) and Activate ("re-gear: the spellbook aspect …: … activated."). Never the aspect the
   menu happens to show: live 2026-12-14 17:53:59 that put Artisan on a book the user had aspected by hand (hue 2843;
   "the spellbook aspect off (hue 2843, not 2096)"), and never the saved one over the user's: live 2026-12-15 11:35:57
   and 20:42:56 Fortune went over the user's Void (5 essence each, the Void levelling lost). An outfit whose book was
   plain with no earlier aspect saved: the book stays as it is ("re-gear: no spellbook aspect known …"). No outfit
   saved at all: the menu's spellbook aspect, as before. No Arcane Essence: the run ends (item `arcane essence`).
4. **The instrument** (the bard skills or songs on): none in the pack (`tamer.pack_instrument`): the magic item vault
   (`vault.withdraw_instrument`: its category pages to the instruments, the Artistry filter "Supremely" unless selected,
   the first row whose graphic is an instrument; "re-gear: vault: withdrawing graphic 0x0E9C (row 301, 1 in the
   vault)"), into the bag, double-clicked once ("re-gear: played the instrument 0x… once: the default"). The vault out
   of them: the run ends (item `instrument`).
5. **The crook**: one in the backpack root (the shelf's replacement) goes into the bag, then a single click, its
   context menu and "Activate this item" (cliloc 1011034; "re-gear: the crook 0x…: Activate this item: <the server's
   line>"). A crook in the bag already is left alone (the user's field deaths kept it there, never re-activated).
   With pets and no crook anywhere (hand, bag, pack): one storage shelf Resupply ("re-gear: no crook in hand or pack:
   the storage shelf's Resupply"); still none: the run ends (item `crook`). Live 2026-12-13 18:03 the crook went
   with the 18:00 corpse, the shelf was out of them, and the re-gear went in without one (the user stopped the run).
   **The active crook** is remembered per character (store meta `regear_crook:0x<serial>`). When it isn't in hand or
   pack ("no crook known active": after a death, or never seen), each crook's menu is read, those in a bag first: the
   one showing "Deactivate this item" (cliloc 1011035; the user: an active crook's menu says so) is the active one
   and is kept ("re-gear: the crook 0x… is active (its menu: Deactivate this item)"); none: "Activate this item" on
   the    first. Every other crook is a spare ("re-gear: a spare crook 0x… (not the active one): left in the pack"). After the
   repair bench answered (`repair_gear`: everything worn and in the pack at full), `shelve_spares` puts each spare
   onto the home's storage shelf by drag and drop: lifted from the pack and dropped on the shelf (the shelf's serial
   as the drop container; `shelf.restock_item`; user 2026-12-16: "Full durability (i.e. it has been repaired) armor
   single pieces can just be dragged and dropped onto the shelf"; the shelf's Restock cursor wants a container: live
   2026-12-16 16:42:27 aimed at the item it said "That is not a container."): "spare crook 0x… onto the storage
   shelf: <what the server said>"; a rejected lift (0x27) or the item still in the pack is logged ("; still in the
   pack") and the crook stays. The same for **spare armor** (`spare_armor`, since
   2026-12-16; user: "After a corpse run the runner needs to repair the gear in the backpack and restock it to the
   supply shelf. Right now the platemail set is sitting in our backpack"): the pieces the corpse run took back (armor
   in the pack at any depth, once every layer of the saved suit is worn from the shelf's re-gear) are repaired by the
   same bench click and dropped onto the shelf one by one: "spare armor 0x… onto the storage shelf: …". Live 2026-12-13 20:20 the
   drop-off's Resupply put the new crook straight into the new bag and the re-gear, which activated only a crook loose
   in the root, never activated it.
6. **The pets**: the run's roster (at a run's start the saved outfit's) not in view: the stable trip ("re-gear: pets
   not here (Bussin): to the stablemaster by 'DTF Loot Chest'"): `--enter-recall`'s book to homes.json `stable.rune`,
   the stablemaster in view (`stable.serial`, else a click label with "stablemaster") within 6 tiles (else a walk), his
   menu's "Access Stables", the Stablemaster gump's "More Options" and "Retrieve Lost Followers" ("re-gear: the
   stablemaster: You retrieve 2 of your followers."), "All Follow Me", `--leave-recall`'s default rune home ("re-gear:
   home with Bussin, AlaFlambe"). Retrieved or dead pets: the vet supplies (no target) until every pet is alive at full
   hits ("re-gear: vet supplies x3: Bussin 100/100, AlaFlambe 100/100").

"re-gear done (N s): M step(s)" and a `regear` job event (needs, done) close it. **A step that leaves the kit short**
ends the run at home: "ABORTED: re-gear: …; not going in (--no-regear to go without)", a `regear` job event with the
error, and a `low_supplies` juncture naming the item (`instrument`, `armor gloves`, `arcane essence`, `veterinary
supplies`, `spellbook`, `crook`) or, for the pets, `pet_left_behind` (urgent). The crook's activation failing (no such menu entry)
is only logged.

**At the run's start** (`setup`, before the team claims its pets): the saved outfit's pets not in view are fetched first
(`regear.fetch_pets`, the same step 6; "re-gear at the start: pets not here: …"); a failure there is a
`pet_left_behind` juncture (attention) and the run goes on with the pets in view. **Not when another pet stands beside
him** (one not in the saved roster: tamed within 3 tiles, or an untagged one the claim would look at; since 2026-12-18,
user: "it's supposed to go with whatever pets I have with Logan"): the user brought another team, the saved roster's
stay where they are: "re-gear at the start: the pets beside us are this run's; not fetching the saved roster's …". Part
of the saved roster beside him and none else (one pet back after a death): the rest is fetched. Live hunt-20261218-234847-ee7b fetched
Bussin and AlaFlambe with ScarletUOhansson and FlUOrencePugh beside him and left the two loose at the DTF stable.

**The outfit** (`HuntLoop.save_outfit`, `regear.outfit_of`): saved per character in the store's meta
(`regear_outfit:0x<serial>`) after the checks pass at home with the kit whole (the armor aspect on, an instrument when
the bard skills are on, the spellbook in hand): the worn layers' serials and names, the armor and the armor aspect's
hue from the menu, the spellbook with the book's own hue (its aspect; named from the menu's spellbook section only when
that shows the same hue; a plain book keeps the hue and name saved before for that book), the bag, the pet roster.
Logged when it changed:
"re-gear: the outfit saved: 5 worn (…), 6 armor pieces (aspect hue 1782), spellbook 0x42235568 (hue 1060), bag
0x445BD9FB, pets Bussin 0x000EA04F, AlaFlambe 0x0026EF56". Without one (before the first whole start) the re-gear only
does what needs no memory (the crooks, the instrument, the run's or the remembered pets). Nothing at all while the
world model doesn't know the backpack yet (the login burst not seen: everything would look missing).

`ctl act regear` runs the same steps for the Seer or the user at home with no run going (docs/OVERSEER.md §2).
Tests: `harness/test_vault.py` (the vault's captured gumps), `harness/test_regear.py` (each step's decision and order,
the crook's menu pick, the outfit's memory, the pets' trip and vet).

### The corpse run (user 2026-12-13; `HuntLoop.corpse_record`, `corpse_start`, `corpse_on_way`, `corpse_step`, `corpse_away`, `loot_own`)

The user: "Home, re-gear (vault instrument, shelf armor, pets healed), then the next run walks to the corpse first,
loots it and hunts on … The run fights to the corpse, not just walks to it. Then it loots as much as it can from the
corpse, prioritizing the weapon and crook. It should not loot itself over the weight limit." Given up "if it's gone or
its more than 15 mins since death"; "not worth doing if we die to a red; they'll probably have already taken our good
stuff". docs/PLAN.md has the decision.

1. **The record** (`died` → `corpse_record`, once a run): a death of cause "mob" (attackers, no hostile player in view
   or seen within `RED_RECENT_S`, no "… is attacking you!") writes the store meta `corpse_run:0x<our serial>`
   (`CORPSE_RUN_KEY`, `charsel.meta_key`) as JSON `{x, y, z, facet, t (epoch s), corpse ("0x…" or null), dungeon
   (escape.dungeon_at's name), spot (the run's), cause}`: "corpse run: recorded the death at (5216, 669) in the
   Mausoleum, our corpse 0x60000006". Our corpse is the 0x2006 the server sent on our tile with an 0xFF sub 0xDEAD
   naming us its owner (live 20261014_221341 22:17:57.76: 0x4804F666, amount 0x190, "the remains of Logan Wolf"; the
   world model keeps the owner on the item, `owner`); not seen yet: null, found on arrival. Cause "pk" or "unknown":
   the record cleared, "corpse run: none (a red at the death)" / "(the cause of the death unknown)". One record: the
   latest death's.
2. **The next run** (a new `ctl run hunt` after the ghost run home; its re-gear at home first, as always): at the walk
   in's start (`walk_in`), else its first tick inside (`corpse_start`), it takes the record up when the death was in
   this dungeon (`dungeon` and `facet`), on whatever floor (user 2026-12-13: "It should do a corpse run no matter what
   floor the corpse is on"), younger than `CORPSE_RUN_S` 900 s: "corpse run: to our corpse at (5216, 669) first, 5.0 min
   since the death (0x…), fighting on the way". "This dungeon" is the run's (`run_dungeon`: the one we stand in, else
   the one its `--leave-gate`/`--enter-via` lie in), so the check at the recall's landing outside takes it up too (live
   2026-12-16 14:35:47 it read the outside landing as no dungeon and skipped it). Another dungeon or facet: "… isn't in this dungeon; not now", the record
   kept for a run there. Without `--crawl`: none. Its floor decides the way:
   - **a floor the walk in passes** (`corpse_on_way`; a route to it from where a walk in's leg starts, the planner never
     crossing a teleporter): before that leg's teleporter, "corpse run: our corpse at (5555, 2776) lies on this floor,
     before the teleporter at 5517,2780: to it first", fought to as a `--fight-via` leg is (`walk_in_fought`: what's in
     reach killed, the shy ones' rules, the pets with us; label "corpse run: to our corpse at x,y"), looted (4.-5.),
     then the leg. Live 2026-12-13 20:17:08 Logan died on Mount Petram level 1 on a level 3 run's walk in;
   - **the crawl's floor:** as below (3.);
   - **any other floor** (one deeper than the crawl's, or off the run's way; `corpse_away`): the known teleporters of
     the dungeon to it (`floor_route`: the seeds, the store's and this session's, breadth first, at most `CORPSE_HOPS`
     4), each leg fought through to beside it, the pets with us (never through one without them), "corpse run: our
     corpse at (5705, 2808) lies on another floor: through the teleporter(s) at 5571,2879"; the corpse fought to and
     looted; then back to the crawl's floor the same way, "corpse run: back on the hunt's floor at (5516, 2779); hunting
     on". No way back by the known teleporters (Mount Petram's level 3 has none up): "corpse run: no way back to the
     hunt's floor from (5705, 2808) by the known teleporters; out by the nearest moongate, (5690, 2885) (85 steps)" (the
     nearest by route of those in view, the dungeon's known ones but its death gates (`known_gates`: its scenario's
     `gates`, the captures' and the store's) and `--leave-gate`), put first among the leave gates, and the run's planned
     leave (home, the run over). No way to its
     floor: "corpse run: given up: no way from (x, y) to its floor by the known teleporters".
3. **The way** (`corpse_step`, the tick's step before the crawl's patrol): the tick fights, heals, loots and cares for
   the pets first as always; with nothing of that to do, the crawl walks a patrol leg to the corpse (`Crawl.to_goal`:
   no step while the pets fight or lag, a sprayer's wave due; `patrol_stop`'s stops: under attack, a leave rule, a
   target in reach, a pull budget; no seeking a monster in view meanwhile): "to our corpse at 5216,669: stopped (corpse
   eater ahead at 10 tiles: the pets first)". The age is checked every tick: past 15 min, "corpse run: given up: 15 min
   since the death", and the crawl goes on. No route to it: "corpse run: given up: <the walk's error>".
4. **There** (within `LOOT_RANGE` 2 of its tile): our corpse is the recorded serial, else the one whose 0xDEAD names us
   (the nearest the tile), else a human-bodied 0x2006 on the tile or beside it named "the remains of <our name>" or
   "<our name>" with no 0xDEAD seen (`own_corpse`; a bones graphic 0x0ECD on the same serial counts: live the corpse's
   serial came back as bones 11.7-18 min after the death). **Never one whose 0xDEAD names another player**, whatever
   its name or tile (ANTICHEAT.md rule 17). None within `CORPSE_WAIT_S`: "corpse run: the corpse is gone".
5. **The loot** (`loot_own`): open it (a refusal or no answer: "corpse run: opening … refused (…); leaving it"), then
   in `corpse_run_order`: the crook, the other hand items (tiledata or worn layer 0x01/0x02: the weapon, the
   spellbook), instruments, armor (aspects.ARMOR_LAYERS), the rest (gold too); within each the lightest for its value
   (gold its coins, `loot:<name>` prices) first, the unpriced after, lightest first. Hair and beard (regear.SKIP_LAYERS)
   are never lifted. Each item into the backpack (`grab`, the kills' loot's lift rules) when our weight plus its stones
   (a bag with what it holds) stays within the limit less `LOOT_WEIGHT_MARGIN`; one too heavy is left and the next
   tried. A leave rule stops it. "corpse run: took 4 item(s) from our corpse: shepherd's crook,
   spellbook, gold coin x300, empty bottle x3", "corpse run: left 2: lap harp (weight 434/450, ~10 stones), platemail
   (…)", "corpse run: looted (4 taken, 2 left); hunting on". The drop-off and the next re-gear sort the pack.
   **A bag the server sends back** (since 2026-12-22, `open_own_bag`): a container of ours that doesn't come whole
   (the drop bounced back into the corpse, "That container cannot hold more ...": the pack's item cap counts what is
   in it) is opened (a trapped pouch the way the client does) and its contents go on the list right after it, in the
   same order, one by one; the bag itself counts as left ("corpse run: bag didn't come whole (the server sent it
   back): taking its N item(s) one by one"). An item that didn't come for another reason is counted left too ("it
   didn't come"). Live hunt-20261222-091902-e773 09:29:05: the bag with the trapped pouches and the visit's gold was
   sent back and stayed on the corpse, "(1 taken, 0 left)". test_loop_hunt `own_corpse_bag`.
6. **Single use**: taken, given up or gone, the record is cleared and a `corpse_run` job event written (`outcome`
   looted / expired / gone / refused / no_route, the record, `taken`, `left`). The hunt goes on.

[INFERENCE, not seen live yet]: whether the server's 0xDEAD comes for our corpse each time it comes into view on a
corpse run (it did for the user's hand run 2026-10-14: at 22:20:32 as he came back); the name fallback covers it.
Simulator: docs/SIM.md "The corpse run". Tests: test_sim `test_corpse_run_record`, `test_corpse_run`,
`test_corpse_run_expired`, `test_corpse_run_weight`, `test_corpse_run_not_theirs`, `test_corpse_run_floors` (Mount
Petram: level 1's corpse on a level 3 run's walk in; level 2's from a level 1 run and back; level 3's from a level 2
run, out by level 3's moongate); test_loop_hunt `own_corpse`.

## Soul jars (`--soul-jars`; `harness/soul_jar.py`; user request 2026-10-17)

Outlands' Field of Souls event (2026-10-17 to 10-24, docs/NOTES.md "Field of Souls"): an empty soul jar
double-clicked within 4 tiles of an eerie corpse becomes a filled jar, the ticket into the event (+30 score).
Eerie corpses are rare and players race for them: in about 4.5 hours of play on 2026-10-17, 5 came into Logan's view
in the Mausoleum area and he used 2 (the store's `item_seen`). The user:
"I'd like the hunt runner to be able to fill soul jars on its own when we have a jar and an eerie corpse is found".

- **When**: each tick, after the heal, the pets' care and the Stationary Penalty and before looting, when nothing is
  attacking us, an empty soul jar (`0xA99F`) is in the pack at any bag depth (the runner loots the ones monsters drop:
  `combat.worth_looting` takes them) and an eerie corpse (`soul_jar.eerie_corpses`: "dead" corpse art with its eerie
  whispers a few serials on, docs/NOTES.md "Field of Souls") is in the world model (in view) on
  our floor (`same_floor`) and not tried yet: the nearest. While a target is engaged (the pets mid-fight), and with
  `--pets` while the pets fight or lag (`patrol_hold`: `pets_busy`, `pets_lagging`), only a corpse within 2 tiles
  counts, so the runner never walks away from a fight or from the pets for one. A crawl's patrol walk stops for one
  (`patrol_stop`).
- **How**: the Mover walks within `soul_jar.FILL_WALK_R` = 2 tiles (Logan filled from 2; the event post says 4).
  The walk stops when something attacks us, a leave rule fires or the corpse goes, and with `--pets` on the
  patrol's guards: the pets fighting or behind (`patrol_hold`), or a step that would pull more than the budget or
  a monster in sight to let come (`Team.pull_check`; the corpse then waits `JAR_DEFER_S` = `tamer.AT_ONCE_S`
  120 s, past the pull check's "no other way on" memory, while the crawl takes those monsters). Since 2026-10-20 a
  wait for a monster to come (the hold, "...: letting it come") ends at our next kill: "an eerie corpse's walk
  waited for: <why>; a kill since: trying it again" (the pull check names no monster; a retry that still finds
  one to hold for stops and waits again). A deferred corpse within 2 tiles is tried at once: no step, nothing to
  pull. Live 2026-10-20 23:02:03-23:04:10 the bat held for died 12 s after the stop, Logan later looted one tile
  from the corpse, and the user filled the jar by hand. The next tick
  decides again; a walk that can't get there gives the corpse up, and so does one whose route is longer than twice
  the distance plus 8 steps, like a loot walk (since 2026-10-24: in the simulator a corpse 18 tiles off by a 143-step
  way round left the view on the way, "the eerie corpse is gone", and was walked to again every 3 s for 2 minutes).
  Live 2026-10-20 18:22 the unguarded walk went
  16 steps alone into an idle vampire countess, corpsebride and vampire bat by the corpse and Logan died
  (docs/NOTES.md "Field of Souls"). Then the jar's bags are opened like a player
  (`containers_to_open`), the jar double-clicked, and the runner waits up to 3 s for a filled jar (`0xA9A3`) in
  the pack (live it came 44 ms after the click).
- **One try per corpse** (`jar_tried`), filled or not. Live, nothing was ever seen of a fill that failed, so a miss
  logs whatever the server said and moves on.
- **Memory**: a `soul_jar` job event: `corpse`, `at` (x, y, z), `jar`, `spirit` (from "spirit energy"'s "'My name
  was …'"), `filled`, `filled_jar` or `heard` (the server's lines on a miss); the run's tally counts `soul_jars`.
- **Not done by the runner**: taking the filled jar to an Occult Merchant (Prevalia or Corpse Creek). It decays 60
  minutes after the fill; the log line says so.
- **The sound**: the proxy plays a ghostly wail the first time any of our characters sees each eerie corpse,
  runner or not (`alerts.eerie`; docs/NOTES.md "Field of Souls").
- Test: `test_sim.py` `test_soul_jar` (the simulator's eerie corpse and jar: walk, fill, no jar no walk, mid-fight),
  `test_soul_jar_guards` (the 18:22 room: no walk while the pets fight, the walk stops short of the idle monsters).
  The simulator spawns eerie corpses with `run.py --eerie`, and `harness/sim/fight1822.py` replays the minute
  (docs/SIM.md).

## Winterlands (`--winterlands normal|hard`, `--tickets N`; `harness/winterlands.py`; user 2026-12-18)

The holiday event (2026-12-19 to 12-26; docs/PLAN.md "Winterlands", docs/NOTES.md "Winterlands"). One visit is one
15-minute session bought with a ticket:

1. At home, before the recall (`winterlands_ticket`): a ticket in the pack, else one lifted out of the house chest
   (homes.json `chest`; the drop-off puts tickets there). None: Abort, the run ends at home.
2. The recall to `--enter-rune` (default "Prev Bank", 1606,1524), the walk to Gaston the train conductor (1610,1528),
   his menu's "Enter Winterlands" (button 3), the instance's button (1 Normal, 2 Hard), in once our position is on
   that copy of the island (`winterlands_enter`; three tries, then Abort). The pets come along. Then straight off the
   station into the open (`winterlands_run_out`; user 2026-12-19: "The first thing it should do is run out into the
   open area before hunting"): every player lands on the platform, so its spawn is fought over; the walk goes to
   `winterlands.OPEN_SPOTS` (west (6764, 144), south (6786, 200): where the user's own sessions ran in their first
   45 s), the next one each session, and the hunt's spot and the crawl start there. The walk ends early where the first
   monster off the platform comes within `tamer.WL_KILL_R` or one hits us (its `stop`; simulator seed 24, the live 17:31
   death's layout), then 'All Guard Me'. A run started inside a session hunts from where Logan stands (`run`), no
   ticket; on the platform it runs out first.
3. Inside: the crawl over the island (`--crawl`, `--crawl-box` its land: `winterlands_args`; the floor is ~26,400
   tiles, 3 s to build, 276 route steps across). Every mysterious gift within `winterlands.GIFT_R` 16, a fight on or
   not (user 2026-12-21), is opened while Logan would outlive the worst trap seen (`winterlands.gift_unsafe`,
   `outlives`: `TRAPS`' 60 hit and 17 + 5 bleed ticks of 20, `TRAP_MARGIN` 10 to spare, his heal potions counted as
   the runner drinks them under `--heal-at`, 20 each, one every 10 s; a running bleed's ticks left on top; no poison;
   in practice 88+ hits with a potion due within ~5 s; user 2026-12-21: "open gifts as long as we can survive whatever
   the strongest trap we've seen so far would do to us"; full hits only until then), and not one whose tile is in an
   awake monster's swing or area hit + 1, or an awake shy caster's shot (`walk_unclear`, shared with the reindeer:
   "mysterious gift at …: not now, …"; run review hunt-20261221-223719-7293 finding 1, a wintergrip's -47 at the end of
   a gift walk), nor one with an awake monster within `WL_GIFT_CALM_R` (14) of it or of us (`gift_fight`, since
   2026-12-22: "…: not now, a fight on: an awake <kind> N off"; three deaths that day to a trap's hit and bleed on top of
   a fight: 12:31:14, 17:37:52, 17:41:13 (a wintergrip's -54 from 12 off on the gift's tile); this overrules the user's
   2026-12-21 "go for gifts during fights up to 16 tiles" on Logan's deaths; simulator 48 seeds with the pull hold below:
   damage on Logan 385 -> 340, points 33,671 -> 33,683, gifts 215 -> 187), nor one where an idle monster would see us before a pet (`aggro.View.first_on_us`: "…: not now, an
   idle <kind> N off it would wake on us there before a pet"; since 2026-12-22: live 12:31:03-14,
   hunt-20261222-120246-7977, a 14-step walk to a gift 10 off the pets, two winterlands enforcers woke beside it on the
   trap's bleed, 100 -> 4 in 4 s, dead; the simulator, which places no idle monster by its gifts, 48 seeds: gifts 222
   -> 215, points 33,553 -> 33,639, no death either way). Nor does the bard step walk into the shot of its own target when that is an awake shy caster, the
   wintergrip (`tamer.BARD_STEP_TARGET_SHY_WL`, refusal "in the wintergrip's own shot"; the same review: 4 of its 9
   casts on Logan came a second after "to see the bard target: arrived") (`gift_near`, `open_gift`, a
   `gift` job event). **Looked at again on the walk and before the double-click** (since 2026-12-25; `WL_GIFT_RECHECK`,
   `gift_unclear`): the same tests, and a ground mark on the way; held then, not given up, up to `WL_GIFT_WALKS` 3 walks.
   A monster counts as awake for 5 s after its war flag or a number of ours on it, and while our song calms it
   (`lately_awake`: Peacemaking takes the flag off one the pets go on fighting); and none with another player within
   `WL_GIFT_PLAYER_R` 2 of it, whose trap bleeds us too. Run reviews hunt-20261222-123859-64b5 finding 1 (3/100 and
   21/100), 20261224-124544-11ae 2, -143106-ff17 2 (104 and 114 from another's gifts), -150253-9531 3, -175004-a7d8 3;
   test_sim `test_winterlands_gift_recheck`. Its price: live 2026-12-25, 7 sessions, 2.6 gifts opened a session against
   4.8 in the 40 before (4 of 40 at once against 60 of 156 on 2026-12-24), gift points 3,000 against 5,250; simulator, 384
   paired sessions, off -> on: runs with a Logan death 23 -> 16, points -485 (95 % interval ±482): kept. Fast (user
   2026-12-19: "we gotta go fast"; `winterlands_args`): no hold for a
   monster to come on (`--no-hold-first-sight`), targets from `WL_PULL_RANGE` 12, `--pull-budget` 6, gold looted
   only in time the fight leaves us (`HuntLoop.wl_loot_ok`: a corpse within `WL_LOOT_R` 6 while a pet is on our target
   at `WL_LOOT_FRAC` 30 % of its hits or more, one in reach at any calm moment, one 14 behind or 120 s old left; gold
   first, then the items worth taking while the pets' target has `WL_LOOT_ITEMS_FRAC` 15 % left and, with no fight,
   while nothing is there to pull (`wl_loot_hurry`; user: "have him take loot items too (e.g. aspect cores) if there's
   time"); the event's items come to the pack by themselves; user 2026-12-19: "looting gold in Winterlands and lose no
   time"; simulator 24 seeds: 5,560 gold a session, points 36,317 against 35,847), the
   pets sent at a target within `tamer.WL_KILL_R` 12 at once ('All Kill', idle or awake; the pull range not cut to the
   spell range: the pets do the killing), a monster hitting us, or awake and within `tamer.WL_INCOMING_R` 4 coming at
   us, with no pet within `ALONE_R` 3 of it (one hitting us: no pet within `WL_HELD_R` 1, beside it; live death
   01:25:15 hunt-20261220-005701-ddc2, an enforcer carved Logan 28 s with the pets fighting 2-3 off it; simulator
   48 seeds +69 ± 346 points, −16 ± 12 damage on Logan a run) 'All Kill' before any step (`Team.wl_on_us_kill`,
   `free_threats`; the
   step off the tank stops for one, `free_stop`, and never goes nearer an awake monster no pet is on: live 22:24:00-22,
   hunt-20261219-221815-f2ba, a slush came on from 15 tiles, the steps off the tank walked toward it, 100 -> 50 before
   'All Kill'), no target of a kind that pays no score (`winterlands.NO_SCORE`: the broods), not even one on us: an
   'All Kill' at a brood goes at its maker (`winterlands.BROOD_MAKER`, `Team.all_kill`/`brood_maker`: a gripping
   tentacle's wintergrip, a slush water's slush, a transfixed copy's mirror ice; the broods die with it; user
   2026-12-20: "don't target the tentacles, only the wintergrip"), none in sight: no 'All Kill' (formerly: unless it hits
   us, nothing pulled and no patrol while a pet's ghost waits for the vet supplies (`pick_target`, `patrol_hold`),
   no pets-first step-in or
   stop before an idle monster (`Team.front`, `front_stop`, `step_back` off: each cost ~5 s live, 16:47:03-08 and
   16:48:12-17), the patrol held for a pet only beyond `WL_PET_LAG_R` 12, no look-over at a waypoint and no wait
   where one came (`--crawl-dwell 0`, `--crawl-depleted-s 0`: 181 of 528 s went from a kill to the next target in
   the second session). Both pets on one target: the split pull (one pet sent by name at the next monster while the
   other finished) is gone (user 2026-12-19: "splitting our dps doesn't help"). The
   packed snow's '*packs snow*' (`harness/data/sim/winterlands.json`, read like a dungeon's specials) can land on
   Logan: his own tile is kept 2 off in its window as the pets' are (`TARGET_SELF`), the packed snow out of view
   (it rolls) included. The black ice's ice shards are a sprayer's cone (`SPRAY_R` 22 since 2026-12-25, 18 since 2026-12-22: -69 with it
   17 off, live hunt-20261222-164001-8c07 16:55:39 and 17:04:48; 12 until 2026-12-21, then 15), the shardling's crystal shard
   and the kobold engineer's ticking device ground marks from the item (`ITEM_MARKS`), both below. A monster
   another player fights is ours unless an ally fights it (`Team.fight` drops its pass-over; `ally_fight` stays).
   An 'All Kill' the pets don't take (no pet within `ALONE_R` 3 of it) goes again after `tamer.WL_KILL_RETRY_S` 3 s
   plus `WL_KILL_RETRY_TILE_S` 0.4 s a tile the nearest pet still has to walk to it (live 00:20:00-06: a worker 9 off
   got two early repeats while they walked), up to `WL_KILL_TRIES` 3 within `KILL_REPEAT_S` ("'All Kill' at 0x... again, N s after the last with no pet on it
   (try N of 3)"; `Team.wl_kill_due`); one hitting us after the third gets 'All Guard Me' ("... brought no pet to it:
   'All Guard Me'"). With no live pet within `tamer.WL_UNHEARD_R` 14 (a spoken command's reach; `Team.heard`) no 'All Kill' from any rule
   and no walk toward a target: back to the pets first, in view or where last seen (since 2026-12-26; "no 'All Kill' at
   0x...: no pet within 14 to hear it; back to them first", counters `wl_unheard_kills`, `wl_unheard_rejoins`; live
   07:25:52-07:26:19, hunt-20261226-071931-1884: 12 steps out of a black ice's cone left both pets 23 off at it, four
   'All Kill's got "no target cursor", 2 s each, and the walk toward the next target put Logan alone 6 off an arctic
   arachnid, dead; test_sim `test_winterlands_pets_unheard`; docs/SIM.md "Winterlands: orders no pet hears").
   No fresh 'All Kill' (a target on neither us nor the pets) while `Team.approach_unsafe` holds (a bleed
   that would take us under its floor, or hurt with no potion ready; since 2026-12-22: "no 'All Kill' at <name>: <why>;
   the pets on guard till it is over"; live 17:37:08 a snow serpent pulled 12 off on a gift trap's bleed brought a
   wintergrip, a shardling and an outrider, dead at 17:37:52). No steps off the tank from a monster no pet is on (`spacing` counts only the pets' fights), and a
   passed-over one coming at us has its pass-over ended before the 'All Kill' (live 2026-12-20 00:02:07-25 and
   00:04:31-50, hunt-20261219-235642-dccf: a workshop overseer and an enforcer the pets never went to, seven and ten
   steps off the tank, the second 'All Kill' 14-18 s later; the enforcer killed Logan). A stop request, `--kills` or
   `--timeout` inside a session plays it to its ejection and ends the run at home (`tick`: no `winding` in a visit; live
   00:05:41 `ctl stop --after-trip` mid-session tried the recall, which Winterlands refuses, and aborted). Resurrected
   by the wandering healer: the outfit, the spellbook and the aspects back from the pack (`regear_field`,
   `regear.regear_field`; user 2026-12-20: "the runner needs to re-aspect Logan's armor after he gets ressed").
   Pulled at once, so only what we see (`Team.seen`, aggro.View.we_see by the server's targeting rule): `pick_target`
   takes no unseen monster to pull, `fight`'s 'All Kill' at once and `free_threats`' "coming at us" skip one behind a
   wall (live 23:23:18-23:24:14, hunt-20261219-231747-fc08: six 'All Kill's through Santa's workshop's log walls, each
   "Target cannot be seen."; harness/test_los.py has them). The pets need their own sight too: an 'All Kill' the
   server takes from our tile is ignored while no pet's tile sees the target (live 00:43:48-00:44:47,
   hunt-20261220-003701-ceb2: three targets past the workshop's wall ends, the pets a tile off behind them, never
   moved; know #17408). So before each 'All Kill', with no live pet seeing it, Logan steps up to `WL_SIGHT_STEPS` 4 to
   the tile that sees it with the most tiles round it seeing it too (`tamer.sight_tile`, `Team.pet_sight_step`: out
   of area hits and fire, off any other awake monster's melee), then waits up to `WL_SIGHT_WAIT_S` for a pet there.
   The simulator's pets take an order without sight, so it shows only the steps' cost: 48 seeds from 17, paired
   against `WL_SIGHT_STEPS=0`, −397 ± 458 points a session over 47 (seed 56 aborted on a circling patrol in the
   batch and finished clean alone), no death either way, about 12 steps a run.
   A monster hitting Logan from its melee reach gets 'All Guard Me' before any step, a pet near it or not
   (`Team.on_us_guard`, `WL_ON_US_GUARD`; not one a pet beside it is on by our 'All Kill'), and the spacing walks on
   away from it. User 2026-12-20: "He should 'All Guard Me' and keep moving away from the attacking mob". Live
   21:40:49-21:41:06, hunt-20261220-212737-ca6e: an enforcer carved Logan for 13 s under an 'All Kill' the pets, 2-3
   tiles off it, hadn't finished. Three bleeds stacked and he died. A rule that held him still instead (39d911b) was
   reverted on the user's word.
   No 'All Kill' at a monster already fighting the pets (`Team.on_pets`: in war mode, a live pet within `PET_NEAR`,
   either hurt within `ENGAGED_S`). It gets 'All Guard Me' instead (`WL_PETS_FOE_GUARD`; user 2026-12-20: "If a mob
   is aggo'd on the pets we don't need to issue a new 'All Kill' for it, we just need 'All Guard Me'"). A monster
   shooting a pet from range still gets 'All Kill' (lone_fight's ranged case). No 'All Kill' at one no pet sees, once
   the monster is on Logan or coming at him with no pet on it (no step nor wait then, `SIGHT_COMING`, since 2026-12-26), or
   the sight step (`pet_sight_step`) found no tile or the pets still didn't see it after it (`WL_PET_SIGHT_ONLY`; a
   pet beside it counts as seeing it). One hitting Logan gets 'All Guard Me' instead, and the target isn't tried again
   for `WL_PET_UNSEEN_S` (4 s). User: "I had to keep manually 'All Guard Me'ing since it keeps all killing things the
   pets can't see"; hunt-20261220-212737-ca6e 21:52-21:53 had six hand guards in 7 min. test_loop_hunt
   `wl_guard_not_kill_run`. For those 4 s every rule that would say 'All Kill' at it passes it by (`Team.pets_unseen` in
   `kill_unseen`; over at once when a pet sees it) and the tick goes on: the approach, another target, the wait. Before
   2026-12-24 the tick ended at the withheld order: hunt-20261223-225156-4b7f 23:05:28-32 "'All Kill' at a kobold
   engineer" 268 times, Logan idle. test_sim `test_winterlands_pets_unseen_no_spin`.
   Three more since 2026-12-24 for a monster on Logan or about to be (playbook P5, P7, P15). An idle one within
   `DUCK_KILL_R` (5) with no pet nearer and no tile behind the pets (`Team.duck`: "no tile behind the pets within 4
   steps") gets 'All Kill' at once and he steps away from it (`Team.duck_kill`); he had stood there till it hit him, 3 of
   3 in hunt-20261223-132432-3976, ~160; the step keeps 3+ off every other monster.
   One in war mode within `WL_INCOMING_R` gets it though he is hurt or bleeding: it is no fresh pull (hunt-20261223-140109-e67f 14:19:51, a snow serpent 3 off, 35/100). An 'All Kill' that got no target
   cursor may be said again after `KILL_NO_CURSOR_S` (3 s), not 12. And one hitting Logan gets the pets though an ally or
   a hands-off player fights it, with no call-off till it is off him (`THEIRS_ON_US`; hunt-20261223-132432-3976
   13:49:52, a carving enforcer, ~50). The user's rule of 2026-12-21 ("call off even if they come attack our mob")
   stands for every other one. test_sim `test_winterlands_duck_kill`, `test_winterlands_on_us_first`.
   Since 2026-12-25, one coming at us from farther off too (`WL_CLOSING_R` 8, `Team.closing`): in war mode, `WL_CLOSING_BY`
   2 tiles nearer by its own steps within `WL_CLOSING_S` 1.5 s, no pet as near to it as we are. At 4 off the order came with
   the bite (hunt-20261224-124544-11ae 12:52:44, a mechanical minion that had walked up in view for 5 s: dead). An order at
   one that is only coming doesn't call the pets off another such one they were sent at within `WL_KILL_RETRY_S`.
   **A wintergrip our 'All Kill' went at is waited for out of its shot** (since 2026-12-25; `WL_KILL_WAIT`,
   `Team.kill_wait`; P10, P8): for `SPRAY_VIEW_S` (10 s) no step toward it, no pass-over, no patrol (`order_out`), and the
   order stands with it out of our view. Before, the approach left the cover toward it, stopped at "an awake wintergrip
   would see us" (the target itself), passed it over for 60 s and said 'All Guard Me': 39 of 49 pulls in eight runs from
   2026-12-23 22:51. **No patrol bleeding out or hurt with the potion down** (`WL_PATROL_UNSAFE`: "not patrolling yet:
   bleeding out"; the pull's own `approach_unsafe`; P4): hunt-20261224-150253-9531 15:07:58, 66 steps on a crystal's bleed,
   100 -> 23, the potion 0.4 s before the last tick. **No step into a ground mark's reach** (`MARK_AHEAD`): a walk's
   `spray_stop` ends it one step short of the reach, not on the first tile inside it, and the step to see a bard target
   goes by no tile inside it: five of the window's crystals burst on Logan walking back in (110650-07a4 three, 360 damage;
   150253-9531 130). test_sim `test_winterlands_closing`, `test_winterlands_kill_wait`, `test_winterlands_patrol_unsafe`,
   `test_winterlands_mark_ahead`.
   While the pets run at a black ice no patrol goes on past it (`Team.order_out`: "not patrolling yet: the pets are on
   their way to a monster we keep out of the reach of"), at most `SPRAY_VIEW_S` after the 'All Kill'.
   Simulator, 32 runs seed 17, `DUCK_KILL_R` and `THEIRS_ON_US` off -> on: runs with a death 3 -> 2, points 196,379 ->
   197,708 an hour, damage on Logan 22,485 -> 22,263. The same for an awake black ice 5-12 off (the pets at it though he
   is hurt) went 2 -> 5 with a death and was not kept.
   Loot worth `WL_LOOT_PRIORITY_GP` (3,000) or more by the price table (`hunt_return.price`; a chromatic core is 35k)
   comes first on a corpse, ahead of the gold. The items rule's "leaving the rest" (`wl_loot_hurry`) never leaves one
   behind. A corpse seen holding one (its contents known: opened by us or the client) is walked back to from any
   distance, unless a monster is on us, and never drops out of the queue (`HuntLoop.wl_prize`, `wl_prize_on`,
   `wl_loot_ok`: "... holds a chromatic core (worth 3000+): looting it first"). User 2026-12-20: "When there's a loot
   item worth more than 3k on a corpse in winterlands we should loot it as a priority; I went back to get a chromatic
   core". test_loop_hunt `wl_prize_run`.
   The walk back to a pet on another level ends on its level (`Team.rejoin`: with a pet more than `REJOIN_LEVEL_DZ`
   (10) above or below us, the walk's `z_ok` takes that pet's level; all hunts). Live 2026-12-20 22:01:48-59,
   hunt-20261220-215926-76a0: the pets were at z 1 under the workshop bridge. The walk back ended 4 tiles from them on
   the deck at z 46, three times, and each time the patrol went on without them (user: "the runner lost the pets off a
   bridge"). The map route down was 15 steps. test_loop_hunt `rejoin_level_run`.
   Hard: hoary wyrms are never pulled (`--never-aggro`). Normal's hoary wyrms (the east-tip nests, know #17413) are
   fought, with Logan kept 12+ off an awake one for its winter storm (`tamer.CLOCK_KEEP_KINDS`, the clock rule: vet
   channels begun only after a storm ends, `clock_after_s`; know #17414; test_sim `test_winterlands_wyrm_storm`).
   Pay a second (harness/winterlands_efficiency.py, docs/NOTES.md "Winterlands: seconds per point"; user 2026-12-20):
   the south band (`winterlands.SOUTH_BOX`, x 6680-6799 y 240-319) is a second `--crawl-prefer` camp beside the
   workshop (`WL_SOUTH_CAMP`), and an idle tree spirit or miscreant (`winterlands.LOW_PAY`) is pulled only when
   nothing else is in reach (`WL_SKIP_LOW_PAY`, `pick_target`; on us or the pets it is fought). Simulator, 48 seeds
   paired against both off: the skip +18 ± 199 points a session; with the south camp −920 ± 554 and one death (seed 52,
   a gift trap at the workshop). The simulator's spawns come from where we had played (14 in the south box, 54 round
   the station) and it has no other players taking the station's kills, so the live sessions decide: compare them with
   `winterlands_efficiency.py --who runner`.
   Somebody else's monster: a kill pays the kind's full score × (our side's damage share)² (know #17418; docs/NOTES.md
   "Winterlands: a shared kill pays the share squared"). So a monster under `WL_SHARED_MIN_FRAC` 66 % of its hits
   with no number of ours on it (`hurt_t`) is neither pulled nor patrolled toward (`wl_leftover`, `pick_target`,
   `Crawl.seek`), and of the rest one at full hits (or ours already) is pulled before one someone else has hurt
   (`WL_PREFER_UNTOUCHED`); one on us or the pets is fought whatever its hits (user 2026-12-21). The simulator pays
   the square too since then, but its other players fight out of our view (0 of 333 of their kills in view), so it
   can't price the rule: test_loop_hunt `wl_shared_run`, and the live sessions.
   A depleted waypoint in a `--crawl-prefer` camp rests `crawl.PREFER_REST_S` 276 s before it is chosen again: the
   workshop kinds' respawn live (2026-12-20, capture 20261220_113238: a new one of the kind within 3 tiles of a kill
   113-1,279 s later in the same session, median 276 s over 110 gaps; 120 s before, a guess). Simulator, 96 sessions
   seed 17, 120 -> 276: points a session 34,312 -> 34,116, runs with a Logan death 2 -> 0.
   Not riding, a reindeer mount (a killed boreal outrider's,
   `winterlands.reindeers`) within `REINDEER_R` is walked to and double-clicked (`reindeer_near`, `ride_reindeer`, a
   `reindeer` job event), mid-fight too: the ride lasts the session, at twice the pace. Not into a fight for it: no
   walk while `Team.approach_unsafe` holds (a bleed or hurt with no potion), nor to a reindeer within an awake monster's
   swing or area hit (`tamer.Team.no_pet_reach`) + `REINDEER_CLEAR_X` 1 ("reindeer at …: not now, …"; live
   2026-12-21 21:11:20, a 13-step walk to a reindeer 1 off an awake winter storm under a boreal outrider's harpoons
   killed Logan, `ctl know get 17420`). The Mover paces mounted
   steps by itself (`movement.mounted`). Not riding, the reindeer pen at the south tip (`winterlands.REINDEER_PEN`
   (6694, 307), where riderless reindeer stand for hours) is the patrol's goal ahead of the waypoints (`pen_step`,
   `Crawl.to_goal`: the fights on the way first), the run out of the station taking the south open spot for it; there
   within `PEN_R` 4 with none to ride, not again that session ("reindeer pen at …: none to ride", a `reindeer_pen`
   job event). After a death's dismount it goes back (user 2026-12-21: "fight through to the reindeer spot at the
   south tip of the map as our first action"). The simulator has no reindeer: it prices only the walk (48 seeds:
   −1,808 ± 978 points a session); riding must save ~32 s of a session to pay for it, and the live sessions decide.
4. No leave but the session's end (`winterlands_over`, from `survival_reason`; `supplies_leave`, `return_reason` and
   the hostile-player look are off in a visit): the server's end line or our position off the island
   (`winterlands.WinterLog`) gives the "return" leave, the recall home from where the ejection put us (1607,1532,
   the pets on our tile), the drop-off, then step 1 again until `--tickets` sessions are played (0: until the
   tickets run out). A `winterlands_session` job event per session.

5. Dead in a session (`died` raises `WinterlandsDeath`, caught by `hunt`; the ghost first waits off her while an
   awake monster stands within `WL_RES_CLEAR_R` 8 of her, up to 45 s: `res_clear`): the ghost walks to the wandering healer
   (`winterlands.healer_at`: Kineta at (6789, 142) in Normal, Baxter on the same frame tile in Hard), stops at her
   resurrection offer and accepts (`winterlands_ghost`, `walk_for_offer`), then the session goes on; no corpse run
   (all is blessed there). Ejected a ghost, or no offer after `GHOST_RES_TRIES` walks: Abort. The user's own death
   2026-12-19 14:35:43: 57 s from the death to the offer.

Not yet: the order of targets by points a second (docs/PLAN.md), fresh monsters before another player's worn-down
one, the hoary wyrm's storm in the simulator.

## Pets (`--pets`; `harness/tamer.py`; user request 2026-10-12)

**A monster on us with no pet beside it: 'All Guard Me' first** (`Team.on_us_guard`, `ON_US_GUARD`; dungeons, not
Winterlands, which has `wl_on_us_kill`). A monster hitting Logan with no live pet within `WL_HELD_R` (1) of it gets
'All Guard Me' at once, ahead of every step in `Team.care` (retreat, stand-off, the walk to a hurt pet). On guard the
pets defend him, off any kill order elsewhere. It skips one the pets were sent at within `KILL_REPEAT_S`, and
`GUARD_REPEAT_S` limits the repeats. The case: live 2026-12-20 18:23:15-29, a greater earth elemental killed Logan
in Time level 1 while the pets fought another (docs/NOTES.md "Time Dungeon: dead with a greater earth elemental on
him"). The simulator, Time level 1, 48 seeds, AlaFlambe and Bussin, paired against off:

| | off | on |
|---|---|---|
| runs with a Logan death | 32 | 25 |
| banked a run | 29,299 | 42,843 |
| pet deaths | 301 | 266 |
| damage on Logan a run | 431 | 404 |

The user's tamer, **Logan Wolf**, fights with pets; this style is learned from his Mausoleum trip of
2026-10-12 (capture `20261012_210013`, 21:16–21:31; analysis in docs/NOTES.md "Logan Wolf's tamer
fighting at the Mausoleum"). He is a tribard tamer (Taming, Lore, Veterinary, Herding 120;
Peacemaking, Discordance, Provocation 80; Tactics 18) with a bonded phoenix "AlaFlambe" (4 control
slots) and a bonded gravebug "GraveRobber" (1 slot, the tank). On the trip he never turned war mode
on nor swung, and killed 25 creatures in 14 minutes (his Society job "Kill 25,000 Gold Worth of
Creatures" went 290 → 24,243).

```
run hunt --pets --leave-recall <TOME> --crawl              # standing on the hunting level, pets out
run hunt --pets --pet GraveRobber --pet AlaFlambe --enter-recall <TOME> --enter-rune "Mausoleum Inside" --leave-recall <TOME>
```

| Argument | Default | Meaning |
|---|---|---|
| `--pets` | off | The pet team fights; never war mode, an attack or a spell (not even a heal spell without Magery). |
| `--pet NAME\|SERIAL` | the tamed pets within 3 tiles, plus the remembered ones in view | One of our pets (repeat). Without it the roster is whatever pets the user brought (since 2026-10-24): every pet within 3 tiles with a "(tame)" / "(bonded)" line (a non-human, non-attackable mobile there without one yet is single-clicked first, as the client does, so its line comes: "looked at N untagged mobile(s) beside us: …"), and the pets remembered from earlier runs in view anywhere (a start inside the dungeon). Remembered per character (memory meta `own_pets`). The run won't start without one. A pet of ours standing out in view that shouldn't hunt: stable it. |
| `--pet-heal-at` | `0.95` | Veterinary supplies when a pet within `--vet-range` is below this share of hits (or poisoned), in a fight (`aggro.View.engaged`). With no fight on only below `tamer.CALM_HEAL_AT` 0.80, and only that (or a ghost, or us below `--heal-at`) holds the crawl's patrol, a channel included (`Team.busy_healing`; since 2026-10-24, user: "waiting to heal before moving on when a pet is just missing a few HP"; the next fight's vets top it up; test_sim `test_calm_heal`). Resting outside still waits for this share. |
| `--pet-leave-at` | `0.20` | Leave when a pet is below this. |
| `--vet-range` | `2` | Tiles the supplies reach. The Healer's Codex perk "Without Borders" adds 1/2/3 tiles (knowledge #11343); the user is levelling it (2026-10-12), so raise this with its tier. |
| `--retreat-at` | `0.55` | Below this share of hits with a mob on us within its melee reach (beside us until 2026-12-12; a frenzyfin's 2): run 7 tiles from every attacker and let the pets hold it; the tile the fewest idle monsters see, then within `--vet-range` - 1 of a pet (since 2026-10-31), then the nearest. Since 2026-12-16, off by default (`tamer.RETREAT_DRY`: with the other two run-review rules more runs with a death, docs/SIM.md "The Ossuary: the run-review rules' per-rule ablation (2026-12-16)"); run review hunt-20261216-144044-ce82 finding 2; playbook P17, P4, P2) with no heal potion ready (its cooldown running or none left) and a hit on us within 5 s also from every monster in war mode within its melee reach + 2 and from every awake area hitter within 12 whose zone we stand in. The retreat comes in the care, before the fight's bard skills. Not below `--heal-at` as the review asked: in the simulator that walked Logan off at 63-79 hits from melee monsters that followed (docs/SIM.md "The Ossuary: four run-review rules"). test_sim `test_retreat_dry`. |
| `--discord` / `--peace` / `--provoke` | on | Each bard skill (`--no-…` turns one off). |
| `--songs` | on | Keep the three barding songs up (`--no-songs` turns them off). |
| `--heal-at`, `--leave-at`, `--leave-multi-at`, `--pull-range`, `--target-name`, `--crawl-dwell`, `--crawl-depleted-s` | `0.80`, `0.50`, `0.55`, `8`, any monster, `1.5`, `5` | The pets style's own defaults (STYLE_DEFAULTS; the mage defaults are unchanged). The leave at 50 % came with moving on at once from a cleared area (docs/SIM.md "Faster from one fight to the next"). |

**The rules** (each from the capture or a user statement):

1. **Guard, don't pull.** "All Guard Me" at every arrival (guarding stops at a recall or a level
   transition, wiki Animal Taming) and after every kill; Logan said it 26 times for 25 kills. Also at once,
   past the 8 s between guards (`GUARD_REPEAT_S`), when a pet comes out of a vampire countess' transfix with
   something on us (an attacker, or a hit on us within 5 s; `Team.free_pets`: her `*transfixed*` over a hostile
   copy named as the pet, the pet free when the copy leaves the view, at most 12 s): "<pet> free of the transfix
   after N s, <who> on us: 'All Guard Me'" (user 2026-10-21: "once the tank is transfixed and the countess
   aggros on our character ... 'All Guard Me' to get the aggro back on the tank once it is un-transfixed"; live
   hunt-20261021-091743-38b6 09:48:53-09:49:53 none in six releases). And once the target of an "All Kill" the
   pets took (no "Target cannot be seen.") is dropped, passed over, out of view or dead (`Team.kill_order_over`,
   since 2026-10-24): "All Kill" ends guarding (guarding pets keep war mode on, live; after an "All Kill" at a
   monster they can't reach they went out of it within 1 s and followed), so "'All Kill' target 0x… dropped: the
   pets off guard since; 'All Guard Me' due", then the guard in care's order. Live 2026-10-23 23:29:07-32 three
   "All Kill"s at a reanimated daemon, dropped 23:29:34, no "All Guard Me" after; at 23:30:22.5 a blightmare woke on
   Logan and cast at him with both pets beside him out of war mode until 2.4 s after the next "All Kill" (23:30:30.6),
   dead at 36.96 (docs/NOTES.md "Dead with the pets off guard"; `sim/fight2330.py` 3 of 96 seeds dead before, 0
   after). The
   user (2026-10-12): a mob aggroes on what comes into its aggro range and line of sight; pets on
   guard engage it before it engages the character, while an aggressive act of ours (Discordance,
   "All Kill") makes the mob aggro on the character. So a target the pets haven't engaged is only
   approached to 6 tiles (`APPROACH_R`, [INFERENCE] aggro range) and waited for, stopping short of the closed area round
   a live vampiric consort's spawn spot with no pet beside us (since 2026-10-31, "Aggro" below); one that neither
   fights the pets nor us for 15 s is dropped for 60 s. An idle target within 6 tiles that can't see
   us there (a Wall-flagged static blocks too, as for the hold) is passed over at once for those 60 s
   (`Team.unseen`; live 20261017_181210: three targets 6 tiles off behind walls were waited for 15 s
   each and dropped; user: "waiting for <mob> to come on when the mob can't see Logan through walls").
   The patrol meets it later the usual way (the hold, the pull spot). Walking on into its sight instead
   cost the simulator 9 more runs with a death in 48 (NOTES "Targets behind walls").
   A monster at another height (its surface more than `FLOOR_Z_TOL` 10 off our z) that only a long way round on
   foot reaches (no walk to beside it at its height within `FLOOR_DETOUR` 4 steps more than the beeline:
   a ledge or a floor above or below, `HuntLoop.on_our_floor`) isn't a target at all unless it attacks us (one
   hitting a pet from up there doesn't count, nor does it make the pets "busy" for the patrol: live 2026-10-19
   19:34:43-35:50 an insane reanimator at z 30 over GraveRobber at z 5 was picked, dropped and picked again every
   15 s while the walk in stood its whole 90 s), and doesn't hold a crawl waypoint either; neither does a passed-over
   one (user 2026-10-17: "it doesn't understand the z-levels put the creatures out of sight above it"). One the
   short way reaches is approached **on its floor**: the walk ends within 6 tiles standing within `FLOOR_Z_TOL` of
   its surface (`Team.approach`, `HuntLoop.floor_z_ok`). The beeline to within 6 tiles ended on the ledge above it,
   where it was off our floor again, and the patrol's next step made it a target again: live 2026-10-21
   22:27:28-22:28:42, 40 rounds between (5180, 684) and (5181, 685) over two shade wolves 28 z below (user: "stuck
   bumping into a wall trying to approach a shade wolf"; `sim/fight2227.py`).
   **Someone else's fight**: a target in war mode within `ELSEWHERE_R` 2 of another player or a pet not ours,
   not on us or our pets, with neither pet in war mode beside it (within 2; the guarding pets keep war mode between
   fights: live 2026-10-19 10:10:57-10:11:28 two tormented souls on other players were waited for 15 s each while
   the pets stood at our side in war mode 7 tiles off, the old "within 12" rule) (`Team.elsewhere`), won't come on and
   is theirs: **passed over for 60 s at once, whatever its hits** ("passing over <it>: <who> is fighting it at N %, its
   fight and loot are theirs"; since 2026-12-17, playbook P16: "Other players' fights are theirs ... Don't take their
   kills"; the Seer's note on hunt-20261216-213850-725a 22:03:55, "a barbed prowler is fighting Lord WillowH: All Kill
   at it"). One on us or on the pets is fought as any other. Until then the pets got "All Kill" at it from 96 % of its
   hits up (user 2026-10-17 and 2026-11-05) and Logan walked round a wall to see it (`walk_to_see`); the lone-pet "All
   Kill" (`lone_fight`) likewise goes at one another player fights only while it hits that pet. test_sim
   `test_theirs_passed_over`, `test_cavernam_theirs_prowler` (the live layout).
   **...from range too** (nightly 2026-12-25, `ELSEWHERE_RANGED`; run review hunt-20261224-192936-0025 finding 2): one
   reading, `HuntLoop.fighters`, for strangers (`Team.elsewhere`) and allies (`ally_fight`): whoever stands within 2 of
   the monster in war mode, else whoever traded a shot, a spell or a swing with it, either way, in the last `RANGED_S`
   8 s at any distance. Live 2026-12-24 19:35:26-55 a crossbowman 7-9 off shot a giant astral zoa every 3.6 s; it stayed
   ours, 'All Patrol' went at it, and Logan died to it. Now it is passed over, no 'All Patrol' goes at it (one under way
   ends with 'All Guard Me' when somebody else turns out to fight it), and its volley's reach is kept round him. Still
   ours: one our pets hurt or that fights beside them (`pets_fight`: a volley at them that also hits a passer-by isn't
   his fight), one on Logan or that shot at him in those 8 s (its reach round the other player is kept all the same),
   and every stranger's ranged fight in Winterlands (P16: fair game there). How common: docs/SIM.md "Tidal Tomb: other
   players shoot from range". test_sim `test_theirs_from_range`.
   **From the first sight** (`tamer.THEIRS_SIGHT`, `Team.their_sight`, since 2026-12-27; playbook P16, P2; run review
   hunt-20261226-093631-e5ea finding 2): an awake monster with a hit round its target (`TARGET_AREA_FAR`: the zoas,
   the drowned mariner) that our pets neither fight nor are sent at is another player's before any blow is seen, when he
   (or a pet not ours) is in its reach and sight and nearer it than Logan and each of our pets; it stays his while he is in
   its reach, until it takes one of us. And what is on someone else no longer counts as our fight against the pull budget
   (`Team.theirs_near`, `aggro.View.overpull`). Live 09:47:37-50 an astral zoa 4 off a blue player was "ours" till its
   volley hit him and Logan, 6 off him, held by "would wake 0.4 more onto 5.3", both monsters that player's. Not in
   Winterlands. test_sim `test_their_zoa_first_sight`, `test_their_zoa_ours`.
   **What their monster throws is kept off** (since 2026-12-17, playbook P16; run review hunt-20261216-213850-725a
   finding 3): a monster in war mode on another player whose type has a hit round its target (any scenario `burst`
   with `center` "target", `TARGET_AREA_FAR`, however rare) makes the one it fights and its own tile zones of that
   radius + 1 (`Team.target_zone`, `THEIRS_KEEP`): the routes bend round them, the stand-off and the step off the
   tank keep off them. Live 22:38:50-52 the patrol and the step off the tank took Logan 2 off a silicite Beattleguise
   fought, its shards -19 and the bleed. test_sim `test_cavernam_theirs_silicite`. **And no keep round our own pets for
   it** (`tamer.THEIRS_PETS_FREE`, `Team.theirs_alone`, since 2026-12-27; playbook P16, P0; run review
   hunt-20261226-075135-c3cb finding 2) while no pet of ours fights it, it isn't on us and no shot of its went at one of
   ours within `RANGED_S` 8 s. Live 2026-12-26 07:53:42-46 a combustive zoa on a blue player, 12 off our pets, stopped
   the loot walk 3 tiles short, and three steps off our own pets, who follow, took Logan 15 off the corpse. test_sim
   `test_their_zoa_corpse`.
   **Past their melee monsters, not between them** (`tamer.THEIRS_ASIDE`, `Team.theirs_aside`, since 2026-12-28; playbook
   P16, P2): on every walk that asks `pull_check` (a patrol, a fought leg, an approach) each awake melee monster in another
   player's fight that no pet of ours fights is a zone of its keep (its reach + `MELEE_MARGIN`) in `Mover.aside`: the route
   swings round it for a few steps, it never stops there. Live 2026-12-27 20:09:37-40 (hunt-20261227-195643-72a9, Tidal
   Tomb level 2) the walk on went 1 off a frenzyfin and a razorfin, both passed over as a blue player's: the razorfin's
   spin -22 and 50 of bleed. test_sim `test_past_their_fins`.
   **An ally's fight is left alone** (since 2026-10-28; user: "detect when a player already killing a mob is an ally
   (member of DTF or an allied guild, a 'green' player) and not attack that mob. Goal is to avoid 'kill stealing'
   allies or looting their kills"): a monster in war mode within `ELSEWHERE_R` 2 of an ally (`threats.ally`: notoriety
   2, green to us, or our guild's tag; or a green pet not ours) is never a target (`HuntLoop.ally_fight`, in
   `pick_target`) unless it attacks us or a pet of ours, so no "All Kill", no bard skill, no approach: "leaving <it>
   0x… to <ally> (an ally is fighting it)". The serial is remembered (`ally_fought`) and its corpse is never looted,
   whoever killed it and whatever the server allows: "corpse of <it>: <ally> (an ally) was fighting it; not looted",
   the kill credit taken back. A blue player's fight is still taken as above. test_loop_hunt `ally_courtesy`, test_sim `test_ally_left_alone`.
   **A hands-off player's fight too** (since 2026-12-21; user: "avoid attacking a mob a specific named player has
   already attacked or is attacking. Start with the player Sylvester [COOL]"): a player named in `ctl hands-off`
   (`harness/hands_off.py`, the store's `hands_off` job events; matched by name, case-insensitive, without "Lord"/
   "Lady" and a trailing guild tag) counts as an ally in `ally_fight` (his pets don't: they aren't his by name), with
   "(a hands-off player is fighting it)". A monster seen in his fight stays his for the run (`theirs`), whether he
   is still beside it or not: never our target unless it attacks us or a pet, and under --winterlands never the
   incoming 'All Kill' (`Team.free_threats`); its corpse is never looted. `ctl hands-off list|add NAME…|rm NAME…`;
   runs started afterwards read it. test_loop_hunt `hands_off_courtesy`.
   **From range, and their pets** (since 2026-12-21; user: "tell if a listed player or their pets are damaging a mob
   from range > 2"): `ally_fight(st, mob, serial)` also counts, for an ally or a hands-off player at any distance, a
   shot between him and the monster within `RANGED_S` 8 s (`fighters`, above; 10 s until 2026-12-25; the world model's `shots`: moving effects between two other
   mobiles, an arrow 0xF42, a bolt 0x1BFE, a fireball, a breath), or a damage spell fixed on it (`struck`: lightning,
   flamestrike, explosion, which name only the victim) `CAST_STRIKE_S` 3 s or less after he began a cast (`casts`,
   the graphic-0 effect on the caster) within `CAST_R` 12 of it. A hands-off player's pet: the server names no owner,
   so `hands_off_pets` takes the tame, bonded or summoned creature that stays within `PET_OWNER_R` 5 of him in 75 % of
   its once-a-second notes over the last minute (8 notes, 10 s at least): "leaving … to Sylvester's a dragon". Limits:
   a melee player more than 2 off his monster still isn't seen (the server sends nobody's swings but ours), nor a
   spell with no effect on the victim. The world-model part (`shots`, `casts`, `struck`) runs in the proxy: live only
   after a proxy restart.
   **Under --winterlands one we fought first is ours to finish** (`HuntLoop.we_started`, `WL_FINISH_OURS`; user
   2026-12-25: "finish monsters he started"; the points go by damage): our 'All Kill' went at it or the pets fought it
   before the ally was seen on it: "<who> joins our fight with …: ours first, we finish it", no call-off, its corpse ours.
   One an ally had first stays his, a hands-off player's his either way, and in a dungeon nothing changes. Why: over 100
   sessions 10 or more monsters left to allies went with 32,162 points a session, fewer than 5 with 41,669. test_sim
   `test_winterlands_finish_ours`; the simulator's Winterlands has no allies, so no batch shows it.
   Other players cost points anyway: over 31 sessions of 2026-12-24/25 the points fall with the players in view on average
   (0.24-0.97 of them, correlation -0.57).
   **The pets called off** (since 2026-12-21; user: "for allies and named players let's call off even if they come
   attack our mob"): a monster seen in an ally's or a hands-off player's fight is `theirs` for the run and is never our
   target, even on us or the pets, and no rule sends 'All Kill' at it (`Team.all_kill` refuses: "no 'All Kill' at
   0x…: <who>'s fight"). With a live pet in war mode within `CALL_OFF_R` 2 of it (`HuntLoop.call_off`, ahead of the
   tick's target pick, once per `CALL_OFF_REPEAT_S` 8 s a monster): 'All Guard Me' doesn't take pets off a monster
   they attack (user), so 'All Kill' at another monster we may fight ("calling the pets off <it> (<who>'s fight):
   'All Kill' at 0x…"), else 'All Follow Me' and a walk of up to `CALL_OFF_MOVES` 12 steps to `CALL_OFF_AWAY_R` 8 off
   it, stopped once no pet is within 3 of it; the pets stay on follow while it still fights one of us
   (`call_off_hold`; guarding pets fight back a monster on them), then 'All Guard Me' ("0x… fights none of us now").
   test_sim `test_ally_call_off`.
   **Not one whose hit on everyone near it takes Logan** (the winter storm; `HuntLoop.leave_to_them`, `THEIRS_STRIKE_S` 10,
   `Team.their_strike`, `STRIKE_KILL`; since 2026-12-25): ours to fight too until 10 s after its last hit, 'All Kill' at it
   at once under --winterlands, and he steps off it. Live hunt-20261225-113638-d3eb 12:28:20-12:29:12: six call-offs from
   two storms and an outrider an ally had fought; the pets came back on guard with the storms behind them, 2 off him
   wherever he stepped, 'All Kill' refused as the ally's: 13 strikes in 10 s, dead. test_sim
   `test_winterlands_their_storms` (that layout: 249 damage in 20 s before, 56 after). 'All Kill' at once at every storm on
   the pets, an ally's or not: 384 paired sessions, runs with a Logan death 16 -> 23, points level, not kept; an ally's
   alone changes none of them (the simulator has no allies there).
2. **Bard skills at a target the pets fight** (`engaged`: hurt within 10 s, a pet within 12
   tiles, the phoenix's reach; when it gets none, at another monster on the pets, "The others on the pets" below).
   **Provocation first when two monsters are in the fight** (since 2026-10-26,
   `tamer.PROVOKE_FIRST` "pairs", `Team.provoke_first`: the target onto the one nearest it). The user on Tidal Tomb's
   level 2: "In that area I'm generally able to keep the mobs provo'd onto each other". In the simulator, level 3 runs
   with a death went 12 -> 5 of 24, level 2's damage on Logan 2,192 -> 1,708 an hour, and Maus 3 was no worse.
   **A monster on the pets counts for a pair before it hurts one** (since 2026-12-20, `tamer.PROVOKE_ON_PETS`,
   `Team.provoke_pool`): in war mode within `PROVOKE_ON_PETS_R` 3 of a live pet (its melee reach + 1 where farther), on
   our floor, in nobody else's fight, while no other monster is on Logan. User 2026-12-20: "when there are 2 mobs we
   could provoke ... they're already aggro'd on the pets ... it should prefer provocation". **A pair ends with the death
   of either** (`PAIR_END_ON_KILL`): the survivor is no longer held calm for the rest of the 40 s.
   Built, off (--winterlands only, `tamer.PROVOKE_WIDE` "any"/"awake", `PROVOKE_PAIR_R`, `PROVOKE_WIDE_HITS`,
   `PROVOKE_EARLY`; `Team.provoke_victims`, `Team.provoke_early`; user 2026-12-20: "it's had plenty of opportunities to
   provoke mobs onto each other"): the victim any monster in our sight within 10 of us and 6 of the target, not only one
   in the fight; the one on us when one is (it isn't left free); none while the target is dying; `PROVOKE_EARLY` the
   target onto its neighbour before the pets reach it. The simulator: no gain and 4 runs with a death against 0 in 140
   (docs/SIM.md "Provoking more: built, off"); in Tidal Tomb level 3 far worse, so never in a dungeon. Then
   Discordance, then **Discordance at every other monster on the pets** (since 2026-11-15, `Team.bard_others` with
   `discord_only`, under its rules below; user: "Discordance on every monster fighting the pets before Peacemaking or
   Provocation on the current target": live Shadowspire 7 of 46 kills waited 9-25 s for a first skill as the second
   monster on the pets), then Provocation of another mob in the fight (the other onto a second other, or onto our
   target), then Peacemaking on the target (it stops hitting the pets while they kill it). A provoked target isn't
   pacified. 51 of
   Logan's 60 bard/"All Kill" target answers on the trip were at such a target by this rule; the other 9 were
   openers the user now advises against. Cooldowns: one bard skill every 5 s, peace/provoke 10 s
   after a success (wiki Peacemaking); "You must wait a few moments to use another skill."
   (cliloc 500118) moves the clock; "beyond your skill" stops that skill on that creature type;
   a Barding Break or "That target is currently under a barding break effect." makes it immune to
   peace/provoke for 20 s [INFERENCE: difficulty / 10 s]; "Target cannot be seen." blocks it 10 s. An "All Kill"
   answered so isn't sent at that monster again while we and it stay on the tiles it was refused from, past the 10 s
   too ("'All Kill' at 0x…: cannot be seen; not again from here while it stays put"; `Team.kill_unseen`; live
   2026-10-23 23:29:47 and 23:29:59 a reanimated daemon behind a wall on Logan was refused twice from (5241, 693);
   user: "keeps trying to 'All Kill' a reanimated demon that is not in line of sight"; test_sim `test_kill_unseen_once`).
   Once it has moved off the refused tiles into our sight, it is free at once, `LOS_BLOCK_S` or not (live 2026-12-20
   09:11:25-36, hunt-20261220-085944-860d: an enforcer refused behind the workshop wall came round and carved Logan
   6 s with no 'All Kill' at it; he bled to death at 09:11:41; test_loop_hunt `unseen_moved_run`).
   **In sight first** (user 2026-10-17: "A lot of times it tries to bard a mob that cannot be seen and
   fails"): a skill goes only at a target we see by the server's rule (`Team.bard_sees`, `aggro.View.we_see`:
   from us to it, within 10), a provoked pair both seen. One due but unseen: a step (up to 2, at most every
   3 s, mid-channel too since 2026-11-15, the pets kept within --vet-range: the vet supplies and the bard skills share
   no timer) to the tile that sees it with the fewest eyes on us, fewer than here (a step costs 0.3),
   under the reposition's rules (`Team.bard_step`) but not the fight's spacing: only off a monster in the fight's
   melee (1) and out of a live stealther's spawn spot's closed area whatever the pets (since 2026-11-15; the spacing
   took every seeing tile of 129 of the simulator's 338 never-barded Shadowspire kills); none: no skill this tick.
   **A target not on us** (on a pet), a
   peek: up to 4 steps (`PEEK_STEPS`), only the eyes that would wake to us counted (idle monsters before a pet, a
   --never-aggro one, the backspawn; not those already fighting, the target included) and no more of them than here,
   the pets kept within --vet-range only while a vet channel runs; the skill goes from the new tile at once and the
   cover or the reposition walks us back out next tick (since 2026-10-25: the cover and the caster reposition keep us
   out of the sight of a blightmare, purger or caster the pets fight, so no tile ever counted as good enough: 0 skills
   at 96 shy kills 2026-10-22..25; round a corner from two awake purgers, 23:31, one skill in 50 s with four monsters
   on the pets, the only seeing tile 4 steps off; docs/NOTES.md "No bard skill at a caster or shy monster").
   **Never into a channelling hierarch's sight** (`tamer.BARD_STEP_CHANNEL`, since 2026-12-16): no bard step or peek
   onto a tile in the sight of an awake channeller (`tamer.CHANNELLERS`: a target-centred burst that repeats, the
   hierarch's) within its reach while it channels (its `TARGET_EMOTES` window) or with no pet nearer it in its sight
   there. Live 14:47:06 and 14:47:12 (hunt-20261216-144044-ce82) two steps into a channelling hierarch's sight for a
   Discordance and a Peacemaking, -15 x3 to 47/100. "no bard at X: the tiles within N steps that see it are ... in the
   sight of a channelling hierarch or as its likely target". test_sim `test_bard_step_channel`.
   **Never into an awake shooter's shot** (`tamer.BARD_STEP_UNSHOT`, built 2026-12-16, off: Inferno level 2 runs with a
   death 0 -> 2 in the simulator, and on it ends the peek above at a blightmare or purger on the pets; P10, P20): no step
   or peek onto a
   tile in the shot of an awake shy monster ours to keep out of (`Team.shy_threats`, its pets-side exemption judged from
   the tile as the cover's), the target included: seeing a caster is its sight of us, and a spell begun lands though we
   step back. No other tile: no skill this tick, "no bard at X: the tiles within N steps that see it are in an awake
   shooter's shot". Live 2026-12-16 01:55:56 (hunt-20261216-014104-377b) "infernal mage ... out of our sight: stepping to
   (7832, 2262)", its shot -28 before the Discordance failed; 2026-12-15 20:26:48 (hunt-20261215-201614-e095) the cover
   out of a phantasm's shot, the step straight back into it to bard, '*laments*' -33 (docs/NOTES.md "Review findings
   2026-12-16: barding into a caster's sight"). test_sim `test_bard_step_shot`.
   **Never into a held burst caster's sight for a song** (`tamer.BARD_STEP_HELD`, built 2026-12-19, off; P20, P10,
   P5): no step or peek onto a tile in the shot of the bard target itself when it is a caster with a target-centred
   burst of reach 11+ (`aggro.shy`, `tamer.TARGET_AREA_FAR`, not an `AT_PETS` type: the giant zoas, the drowned
   mariner, raw fire, the hierarch) that the pets hold (it fights them) while every pet is alive at
   `TO_PET_CASTER_AT` 75 % or more: the song from where we stand or none. "no bard at giant astral zoa 0x...: the tiles
   within 4 steps that see it are in the shot of the giant astral zoa the pets hold (every pet at 75 %+)". Not the
   purger's or blightmare's (no such burst): the peeks at them above stand. Live 2026-12-19 13:05:59
   (hunt-20261219-130056-6097) "giant astral zoa 0x00051293 out of our sight: stepping to (7166, 2194)" 10 off it with
   the pets at 88/83 %, its spells -36 and -35 on him after. Off: the simulator has no turn of a held zoa onto Logan
   after a Discordance and sees only the lost songs (docs/SIM.md "Tidal Tomb level 3: the bard step and the cover at a
   held giant zoa (2026-12-19)"; docs/NIGHTLY_TODO.md `giant-zoa-discord-aggro`). test_sim `test_bard_step_held_zoa`.
   **No step that isn't worth the shot** (`tamer.BARD_STEP_SAFE`, nightly 2026-12-26, built and off; P10, P20; the narrow form of
   the rule above): no step or peek onto a tile (1) in the shot of a monster the cover or the reposition walked us out of
   within `BARD_LEFT_S` 10 s ("in the shot of the drowned mariner we just stepped out of"), unless a pet is under
   `BARD_LEFT_PET` 50 %; (2) within the reach + 1 of another awake caster or shooter that no pet is on, whatever our map's
   sight says; and for a target already discorded (3) none at `BARD_DOWN_AT` a third of its hits or less, nor (4) from
   outside a rare wide hit's reach round the pets (`area_zone` `far`: a zoa's volley, 7 off them) into it. The songs from
   where he stands go on. Live 2026-12-25 15:11:43-45 (hunt-20261225-151014-e2c3 finding 2) "cover: the drowned mariner
   shoots us here; to (6849, 2084)", a second later "out of our sight: stepping to (6845, 2082)", -32 on the way; 15:34:02
   (hunt-20261225-153133-56f1 finding 4) from 7 off the pets to 6 for a Peacemaking on a discorded scourgeon: a combustive
   zoa 14 off him sent its volley at both pets and him, -35. test_sim `test_bard_step_safe` (both layouts step as live
   with it off).
   **Beyond 10 too** (since 2026-11-15): a target up to 10 + `PEEK_STEPS` off gets the same peek, to a tile within 10
   that sees it ("no bard at …: N tiles off, beyond 10; <why no tile>" when none). Live Shadowspire level 1
   (hunt-20261115-193909-8e17, 19:43-19:45): the pets patrolled onto four gargoyles and a winged hulk while the stand-off
   held Logan 14 off, out of their sight, and none got a skill (user: "patrolled the pets up to some mobs and then stood
   back and never discorded or provoked that mob"). test_sim `test_ssc_bard_beyond_range`.
   **No peek while another monster is on us** (since 2026-11-24): with a monster other than the target attacking us
   (`attackers()`) or chasing us (`HuntLoop.chaser`: war mode within 3, a hit on us within 5 s) there is no peek step
   ("no bard at …: … out of our sight, and another monster on us: no step off to see it"). Live 14:22:47
   (hunt-20261124-135129-ffbb) the peek walked Logan 4 steps toward a toxic zoa 14 off with a frenzyfin hitting him
   from 2, into the zoa's area hit round Bussin (its war flag read off between its casts, so no area zone): dead on
   arrival (docs/NOTES.md "Tidal Tomb level 2: dead to a frenzyfin from 2 tiles"). test_sim `test_frenzyfin_reach`.
   **The others on the pets** (since 2026-11-05; user: "Why is the runner letting the pets fight several mobs without
   trying to bard?"): when the target gets no skill this round (nothing due at it, or due and unseen with no step, out
   of range, the server's out-of-sight block, shy and not yet hurt), Discordance, else Peacemaking, goes at another
   monster fighting the pets (`Team.pet_attackers`, or hurt by them) that we see within 10, under the target's rules
   (its own effect timers, "beyond your skill", a barding break, the out-of-sight block, a shy one only once the pets
   hurt it or it is on us); the heaviest by `aggro.weight` first, then the nearest (`Team.bard_others`; logged
   "Discordance at bound soul 0x000EB5AF: on the pets, not the target (bound soul 0x000EB3B4)"). The target keeps
   priority: its step and skill come first. The same while the pets haven't engaged the target yet and others already
   fight them ("Pets on guard; waiting for ..."). Live 2026-11-05 10:16:45-10:17:30 a corpse purger and a second bound
   soul fought the pets beside the target with no skill at either (docs/NOTES.md "No bard skill from the vet pocket").
   test_sim `test_bard_other_on_pets`.
   **Why no skill, logged** (since 2026-11-05): when the target gets no skill for a reason other than the skill timers
   and its own effects running, one line per target and reason (`Team.no_bard`), e.g. "no bard at bound soul
   0x000EB3B4: no tile within 4 steps sees it better than here (9.2 vs 0.0)"; the others: "the tiles within 4 steps
   that see it are out of --vet-range 5 of a pet" (or "in an area hitter's reach", "in fire", "beside a monster in the
   fight", "by a lurking stealther's spawn spot", joined by "or"), "no tile within 4 steps sees it",
   "the server's last answer was out of sight or reach; no try for 10 s", "11 tiles off, beyond 10", "shy
   and the pets haven't hurt it yet (our skill would draw it)", "Discordance and Peacemaking beyond our skill at it",
   "no instrument in the pack". test_sim `test_bard_skip_logged`. That stop ends once an instrument is in the pack
   again (`Team.no_instrument`, a property that looks at the pack: "an instrument in the pack again: the bard skills
   and songs are back on"). Before, it lasted the run: live 2026-12-20 18:47:39-18:52, hunt-20261220-184514-4214, the
   re-gear after a death fetched a lap harp from the vault at 18:48:13 and every skill and song stayed off; test_sim
   `test_instrument`.
   **Barding songs** (`--songs`; user 2026-10-13, capture 20261013_173449): the same skills at a
   ground tile beside us play the Songs of Discordance, Peacemaking and Provocation on us and the
   pets for 15 minutes (live 15.0 % each: less damage taken from creatures, more healing received,
   more damage). One song every 10 s whenever nothing more urgent is due, fights included (a care
   action after the retreat, vet supplies, guard and walk to a hurt pet), each again a minute before
   it ends. The user sang them mid-fight too. **Provocation's song first** (`tamer.SONG_ORDER`, user
   2026-12-20: "song of provocation ... should be effectively mandatory for hunt runs"; the Winterlands
   session of 17:37 had it from 17:48 only): every visit starts with each song that has under 12 min
   left (`SONG_VISIT_RENEW_S`) sung again, Provocation first, and inside, the provocation song comes
   ahead of the reposition in `Team.care`. **Where**: with a walk in (`--enter-via`) on the walk
   (`tamer.SONGS_ON_WALK`, user 2026-12-24: "go back to playing songs on the run in"): one before each
   leg, the rest in its quiet stretches (`walk_in_stop`'s last stop, `SONG_DUE`: nothing on us or coming,
   no pet lagging) and in its fights' care; at home they took 50 of the ~56 s of a Tidal Tomb 3 trip
   between the drop-off and the recall in. With no walk in (the Winterlands, whose 15 min don't run at
   home) at home, after the break, before the recall in (`HuntLoop.songs_at_home`). The 10 s between
   songs run from the server's answer: from our key, every second song got "wait" and lost 10 s (live
   2026-12-24 00:14:14, 00:27:43, 00:46:28). test_sim `test_songs_on_walk`. Simulator, Tidal Tomb 3 from
   home, 48 seeds paired, at home against on the walk: banked 99,304 to 111,669 a run, runs with a Logan
   death 5 to 1, damage on Logan 179 to 195.
   Simulator for the songs at home, Winterlands 48 seeds paired against both off (`SONG_PROVO_FIRST`,
   `SONGS_AT_HOME`): +316 ± 712 points a session, damage on Logan +65 ± 78 a run, runs with a Logan
   death 1 to 2 (both a gift trap's bleed and a wolfrider); test_sim `test_songs_at_home`.
  **The song's ground tile** (`Team.song_spot`, since 2026-10-26): the nearest tile 1-3 off with a floor within 10 z
  of ours that we see (los.Sight, eye to the floor). Where that floor is the tile's land and the land is valid: the
  land (graphic 0), as every Mausoleum song live. Graphic 0 is the land at its own height (RunUO LandTarget), out of
  sight wherever a floor stands over it: the invalid land 0x244 (Tidal Tomb, z -100; live 2026-10-26 21:52-21:54 every
  song got "Target cannot be seen.", now logged "<song>: (x, y, z) graphic 0x0000 cannot be seen"), and valid land
  under a raised floor (since 2026-10-27: live 01:04:42-01:05:22 on Tidal Tomb level 1's ledge, land at z 19 under the
  stone 0x71E and the floor 0x51E at 24, four songs refused so). There it names the flat floor static (height 0) on
  top, as the user's 7 songs did; not a block under it (22:08:16-38 three songs named the stone 0x71E/0x71F under the
  pavers and got no answer), and not a tile with something taller on it. No such tile (the Mausoleum arrival's stairs
  top): "<song>: no floor tile within 3 tiles in our sight; not singing here", the cursor cancelled. The simulator
  answers graphic 0 at the land's own height too. test_sim `test_songs_tidal_floor` (the arrival and the ledge).
   **The instrument**: when the one last played is gone (after a death, the lute left on the corpse; worn out:
   "You broke your instrument trying to play it.", cliloc 502079, logged as "the instrument broke") the
   server asks "What instrument shall you play?" (cliloc 500617) with a cursor before every bard skill
   and song; the runner answers it with an instrument from the pack (`Team.instrument`: by graphic,
   `tamer.INSTRUMENT_GRAPHICS`, else by name, `INSTRUMENT_NAME`; any bag depth) and then the skill's own
   cursor. With none in the pack it cancels, posts a
   `low_supplies` juncture and stops the bard skills and songs (`Team._instrument`). Live
   20261015_171928 after the 18:40 death the runner answered the prompt with the skill's target ("That
   is not a musical instrument.", 54 times): two runs without one bard skill or song. **No recall in
   without one** (since 2026-10-25, `HuntLoop.check_instrument`): with any bard skill or song on, a run at
   home with no instrument in the pack posts `low_supplies` (item `instrument`) and ends there ("no instrument
   in the pack: not going in"); `--no-discord --no-peace --no-provoke --no-songs` go without. Live 2026-10-25
   17:24:23 Logan's durable psaltery (0x4E2A, unknown by graphic then) broke at a Discordance and the visit went
   on without bard skills; the user's replacement, a bamboo flute (0x2805), is why names count too.
   A bard skill's cursor is cancelled when Logan is below `--heal-at` with a heal potion ready
   (`Team.potion_first`; live 19:19:30.9-35.2 a Discordance answered at 42 hits, the potion 3.6 s later).
   **Logan's hits before the pets' comfort** (`tamer.VET_US_FIRST`, since 2026-12-16; P3, P17): while a number landed
   on him within 1.5 s or a hit announced onto his tile is due (`Team.landing`), no vet channel on a live pet at 75 %
   or more, so the item-use slot stays free for his potion; a dead pet or one under 75 % still gets it. Live
   hunt-20261216-134533-0090: a vet on Bussin at 92 % at 14:31:21.80 under a hierarch's channel, "heal potion refused"
   at 53/100, dead 0.9 s later; at 14:00:37 a vet on Bussin at 87 %, then "You must wait to perform another action." at
   45/100, down to 9. test_sim `test_vet_waits_for_us`.
   **Area Peacemaking in a jam** (user 2026-10-15: "in a jam you can peace the area around you by
   activating Peacemaking and targeting yourself. It puts a short duration peace on mobs close to you. Good
   if you are walking through a group of mobs or get ganged up on"; wiki: a check per non-tamed creature
   within 8 tiles, 2 s pacified each, the usual cooldowns; live 20261015_171928 17:22:01 the user's own
   answered "You play successfully, briefly pacifying one or more nearby creatures."): `Team.area_peace`
   when two or more attack us within 3, or one while we're below `--retreat-at`, or on the walk out to the
   gate past anything in war mode within 3 (first in the care order; on the walk out between steps; since 2026-10-28
   not on a planned walk out, which stops and fights what attacks it: "Something coming on the plain walk out" below).
   fight1949, 24 seeds: deaths 1 -> 0, damage on Logan 147 -> 83, lowest hits 0 -> 39.
3. **"All Kill" only at a mob already on us** that the pets leave alone for 4 s (its aggro is on us
   anyway), or at the pets' target when a live pet within 12 of it stands out of war mode for 5 s
   (`Team.idle_pet`; live 20261015_210709 21:19:51-20:43 the phoenix came out of a countess' transfix and
   stood 45 s while the gravebug fought her alone), at most every 12 s per mob; the target cursor is
   answered after an aim pause and a fresh read (the monsters-only guard). Not re-guarded until the kill,
   unless a pet comes out of a transfix with something on us (rule 1).
   **One pet fighting alone** (`Team.lone_fight`, in the care order after the guard; user 2026-11-01: "If only one
   pet is off fighting a mob, the runner should go 'All Kill' it rather than stand around indefinitely while GR chips
   away slowly at a mobs health by himself"): a monster in war mode within 1 of exactly one live pet, it or that pet
   hurt within 10 s, while every other live pet stays out of it (not hurt within 10 s, not within 2 of a monster in
   war mode, beyond 12 of it or out of war mode, and within 12 of us to hear the command), nothing is on us and no
   'All Patrol' or 'All Follow Me' runs, for `LONE_FIGHT_S` 3 s: "GraveRobber fights the drowned mariner 0x… alone
   (13 tiles off): 'All Kill' at it". It needn't be our target: the live mariner wasn't (pick_target's floor rule),
   and the speech needs no walk, so the area hitters' and shooters' reach stays the stand-off's and cover's. Not at
   one an ally fights, nor one on another player below 80 % (their loot); 12 s between sends and the "cannot be seen"
   memory as for every 'All Kill'; a fight both pets are in never qualifies. Live 2026-11-01 11:53:33-11:55:32
   (hunt-20261101-114614-f76c, docs/NOTES.md "Tidal Tomb: GraveRobber alone on a drowned mariner") the gravebug fought
   one 2 min alone 13 off while the phoenix guarded Logan; test_sim `test_lone_pet_kill`. **A ranged fight**
   (since 2026-12-18): with no pet within 1 of it, a monster with the pets' hits on it (`Team.pets_hurt`) and exactly
   one live pet hurt within 10 s within 12 of it counts as that pet's lone fight; the other pet's war mode near it
   doesn't rule it out (guarding pets keep war mode on). Live 2026-12-18 21:30:22-21:31:33 (hunt-20261218-212553-f4fb,
   Time 1) an apostate scout shot Bussin from up to 8 off for over a minute, vet supplies on him every 6-14 s, AlaFlambe
   on guard by Logan, no 'All Kill' until the user sent it by hand ("It needs to 'All Kill' in this case as only 1 pet
   is fighting the mob"); test_sim `test_time_scout_lone_kill`.
   **A grip on Logan** (`Team.grip_kill`, `tamer.GRIP_KILL`, since 2026-12-19; run review hunt-20261219-182310-3522
   finding 3): a scenario special's `grip` line (`tamer.GRIPPERS`, from harness/data/sim: Tidal Tomb's bottomfeeder,
   "The creature grips you and begins to feed!", 4 feed ticks of 7-10 on him while he is held) is answered in the care
   order after the Winterlands kill and before the area peace and any step: 'All Kill' at the gripper, the
   nearest of the line's types within `GRIP_R` 4 (a step off the tank may have taken him 2-3 off it before the fight tick
   reads the line), else the nearest monster within 1; once a grip, within `GRIP_S` 8 s of the line, not with no live
   pet within 12, and 12 s between sends as for every 'All Kill'. Log: "gripped by the bottomfeeder 0x… 1 off: 'All
   Kill' at it". Live 2026-12-19 18:58:58.8-19:01 (Tidal Tomb level 1) a potion and an area peace answered the grip with
   the pets on 'All Guard Me' and no 'All Kill' at it: 16 of 16 feed ticks of the run on Logan, 136. test_sim
   `test_tidal_grip_kill`.
   **No walk on beside an awake melee monster** (`loop_hunt.WALK_ON_HOLD`, `WALK_ON_MARGIN` 0, since 2026-12-19; the
   same finding): the walk in's (and a planned walk out's) stand, "attacked on the way in; the pets guard", doesn't end
   with 'All Follow Me' while an awake melee monster (war mode, no caster or shooter; an area peace's pacified ones too)
   is within its melee reach (at least 1) of Logan (`HuntLoop.melee_beside`); it waits on, up to `WALK_IN_FIGHT_S`.
   Log: "<leg>: no walk on yet: the pincer crab 0x… awake 1 off". Live 18:59:08 the stand ended 7 s after the grip
   with the bottomfeeder and a dungeon-nest crab pacified 3-5 off and a pincer crab coming; 6 s on, "attacked on the
   way in" by the three again.
4. **Vet supplies** (graphic `0x6496`, one double-click, no target): every pet within range and us
   at 25 % (patch 2023-08-14); a 5.0–5.3 s channel (43 on the trip) with the range checked at the
   finish, so no step during it. Used for a hurt or poisoned pet in range, or for us below
   `--heal-at` whatever the potions and the pets' distance (they heal us with no pet in reach: live
   09:16:36-41 on 2026-10-15, +22; the user: "Logan should have vet supply-bandaged himself when he got
   low even though he wasn't close enough to heal the pets"), ahead of the stand-off and spacing steps;
   a hurt pet out of range is walked to when nothing is on us and we're at `--heal-at` or more ourselves (since
   2026-12-22, `TO_PET_HURT_HOLD`: "to a hurt pet: <pet> (P%) N off; not at H/100 (below --heal-at): us first"; live
   hunt-20261222-164001-8c07 17:04:56 a 30-step walk at 67/100 past an awake winter wolfrider, 67 -> 21, the potion,
   the walk back 69 -> 0; simulator, Winterlands and TT 3 48 seeds each, unchanged). Since the nightly 2026-12-26
   (docs/SIM.md "Tidal Tomb: the walk to a hurt pet and the channel at a giant zoa"): with a fight on only for a pet under
   80 % (`TO_PET_WALK_AT`; a channel from where he stands keeps `--pet-heal-at`), sooner for one losing hits by what it
   loses on the way (`TO_PET_AHEAD`, its channel begun on arrival); "too late" judged over 10 s of its hits (`PET_RATE_S`);
   "nothing is on us" leaves out a caster or ranged monster only guessed to be (a number on us within 10 s) while its shot
   doesn't reach our tile (`TO_PET_GUESSED`; a hold is logged once: "to a hurt pet: <pet> (P%) N off; not with the <kind>
   on us (<how>)"); and from inside a caster's shot no walk nearer it for a pet at 75 % or more (`TO_PET_NO_NEARER`:
   "... only in reach N from the awake <kind>, M off it here (75% or more); no nearer it"). Under `--winterlands` an awake
   monster that roots one of us from range (`aggro.root_reach`: a `specials` burst with a `root` and a reach of 3+,
   the arctic arachnid's web, 10) with no pet within 3 of it and us the nearest of us to it is backed off from, to
   its reach + 2 toward the pets (`Team.wl_root_keep`, since 2026-12-23: "the awake arctic arachnid 0x… N off roots
   from 10 and no pet is on it: back to (x, y), 12+ off it by the pets"); and held where he stands, a monster hitting
   Logan gets 'All Guard Me' even under our 'All Kill' at it (live hunt-20261222-233635-3153 01:03:43-56: webbed ~8 off
   an arachnid no pet was on, it walked up, -40 and -48 bites, 87 -> 0 in 7 s; simulator, Winterlands 48 seeds: 3
   back-offs, points and damage unchanged). **A mechanical minion's charge on us** (`Team.shock_step`, since
   2026-12-24): "*mechanical charge*" over Logan, or over a pet with a number on him within 0.5 s, is up to 4 numbers of
   16-18, 0.58 s apart, on the tile he stands on (knowledge #17429): a step off it at once, ahead of the potion and
   every order ("mechanical charge on us at (x, y): stepping off it to (x, y)"). Live hunt-20261224-124544-11ae
   12:52:44-48: 'All Kill', a potion, 'All Guard Me' and the vet supplies on the tile through two of them, 100 -> 0 in
   3.5 s. Simulator, Winterlands 48 seeds paired: unchanged (rare there); test_sim `test_winterlands_mechanical_charge`:
   1-2 numbers instead of 4. Without the Healer's Codex "Without Borders"
   (`--vet-range` below 4) next to it (1 tile: bandaging reaches 2 only after 5 s stationary); with it to the
   vet tile (`Team.vet_tile`): within `--vet-range` of the pet, 3+ off every pet and monster in war mode (the
   spacing rule), out of fire, the least deep in an area hitter's reach, then within `--vet-range` - 1 (a step
   of the pet's during the channel), the fewest idle monsters seeing it: "to a hurt pet: (x, y), N from <pet>
   (--vet-range 5), D into an area hit's reach" (user 2026-10-21: "we seem to go stand directly on our tank which
   is getting us wallopped by the demon's AOE, but our Without Borders healing codex perk lets us heal from 5
   tiles away"; live 09:53:52-56 the walk went to 1 of the gravebug, beside the reanimated daemon, and its bone
   burst hit Logan -41; test_sim `test_vet_tile_off_tank`). No such tile: within `--vet-range` - 1 of it. The vet
   tile, the dip's tile, the duck, the reposition and the step off the tank also keep out of every awake melee
   monster's keep (`Team.melee_zone`, `MELEE_KEEP`, since 2026-12-12): a monster in war mode (its flag's drops held,
   `aggro.WAR_HOLD_S`) that is no caster or ranged monster and not on us, at its melee reach (`aggro.melee_reach`) +
   `MELEE_MARGIN` (2): 4 off a greater frenzyfin (reach 2), 3 off one that swings from 1; the walks to the pets and the
   dip's walk route round it (`around_melee`). Log "awake melee monster: the ... swings from R; keeping K+ off it ...",
   once a monster, and "to a hurt pet: (x, y), ..., N off the awake ...". No tile in the supplies' reach of the pet out
   of it: no walk ("to a hurt pet: <pet> (P%): no tile in the vet supplies' reach of it K+ off the awake ... within N
   steps; staying out of it"; the dip: "dip: no tile ... out of the awake ...'s keep (K+ off it); the channel finishes
   without it"). The tile is looked for within the pet's distance + 3 steps, and, with none there, by a way round of up to
   2 x the distance + 10 (`TO_PET_TILE_ROUND`, since 2026-12-27): of the tiles within 3 steps of the nearest such one, the
   walk's moves allowed as far (18 before), whether the pet lasts that long judged by `Team.pet_too_late`. Live 2026-12-26
   09:11:24-47 (hunt-20261226-084514-34cc) FlUOrencePugh 9 off at 60 %, the tile 13 steps round and 12 looked at: 23 s
   unvetted, dead; 09:39:20 (hunt-20261226-093631-e5ea) the same at 62 %, vetted at 26 % (test_sim
   `test_to_pet_tile_round`). Live
   2026-12-12 16:24:43-16:25:16 the vet walks and dips stood Logan 7, 5, 5 and 3 off a greater frenzyfin on the pets;
   LayMore died and it killed him from 3 in 2.7 s (docs/NOTES.md "Tidal Tomb level 3: first live run"; test_sim
   `test_vet_walk_off_melee`). No
   supplies: a `low_supplies`
   juncture (item `veterinary supplies`). Resting outside waits for every pet to reach
   `--pet-heal-at`, by the supplies or, with none, by natural regeneration; past `--rest-timeout`
   the run stops rather than go back in with a hurt pet (that pet's leave rule would fire on arrival). The same rest
   comes before the first recall in when a run starts with a pet below `--pet-heal-at` (since 2026-11-10, live 22:39
   after a death: Clicquot 13 %, Borealish 17 % at home, and the Seer has no way to vet them; past `--rest-timeout`:
   "ABORTED: the pets aren't healed after 900 s of rest: not going in").
5. **Self care**: heal potions double-clicked where they sit in the pack, no bag opened, as the user's
   Razor "Drink Heal Potion" hotkey does (2026-10-15; ANTICHEAT.md "Exception: potions ... like Razor"); the retreat above (live 21:27:50 a bleed took Logan from 72
   to 35 hits in 2 s; he ran 18 tiles while drinking and the pets held the mob). The retreat goes to
   the tile 7+ from every attacker within 14 steps that the fewest idle monsters would see
   (`Team.retreat_tile`; live 20261015_090607 the straight-away tile was in a second apparition's
   sight and it came for Logan: user 2026-10-15, a monster that sees us while the pets fight aggroes
   on us directly). Since 2026-12-24 also 7+ from every other monster in war mode within 14, the walk out of their
   swings' reach where there is such a way (`RETREAT_PACK`; P7, P9, P12: live 2026-12-20 18:52:12 a retreat from the
   apostate medic beside him went 1-2 past her pack to its far side, dead there; docs/SIM.md "Time Dungeon: the retreat
   through the apostate pack (nightly 2026-12-24)"). A step away in a fight (the retreat, the stand-off, the back-off, the
   fall-back, back to the pets, and since 2026-10-22 the spacing off the tank, the pull spot, out of the fire, the
   reposition, the bard step and the cover) whose route only mobiles block gives up at once (`Mover.walk_to`
   `mobile_wait=0`; after a stamina potion when short): the tick goes on to the potion and the vet.
   Before 2026-10-20 it waited up to `MOBILE_WAIT_S` 90 s where it stood (live 2026-10-15 22:57:56 dead
   a second after "cut by mobiles … waiting"; simulator fight1822 seed 5, dead in the countess
   corridor while "waiting"). Any other walk that isn't a flight (a loot walk, to a hurt pet, an approach, a
   patrol) ends its wait for mobiles as soon as our hits fall below where they were when it began ("cut by
   mobiles; hurt waiting (A -> B)"); the leave's urgent walk to the gate keeps waiting and drinking (simulator
   2026-10-21: 29 of 84 deaths stood "cut by mobiles we couldn't shove; waiting", 13 of them "off the tank", 11 of
   those at (5192, 672, 25) in the countess corridor).
   **Out of a Charge's reach** (user 2026-10-13). A charger is a nightstalker (knowledge #14625:
   it teleports up to 12 tiles next to its target and hits up to 3 within 1 tile), or any type seen
   to say "*charges*". While one is in war mode, the runner keeps 3 tiles from it and from the pet
   beside it (`tamer.Team.stand_off`, up to 6 steps, running); on the "*charges*" itself, 2+ off every pet within
   its jump till it lands ("A Charge" below). Other area hitters likewise
   (`tamer.AREA_R`): an apparition 3 (its hit lands on everyone within 2: 20261015_090607 and _115604),
   a reanimated daemon 6 (its bone burst reached Logan at 5, 20261014_221341), since 2026-10-26 a corpse purger 3 (its
   barrage lands on the ground round its target's tile, spread 2, and the disease stacks) and a master reanimator 3
   (its chain lightning jumps from its target to everyone near, through walls; [INFERENCE] the 3), and an oozing
   noughtilus 3 (Tidal Tomb: its Ooze Aura, 4 bursts on everyone within 2 every 7-12 s; user 2026-10-26: "We should
   not stand next to oozing noughtiluses, they do AOE poison bursts"; simulator level 1, 8 runs: its damage on Logan
   1,118 -> 421, all damage on him 2,868 -> 1,886). **Since 2026-10-28 every area hitter alike** (user: "we should
   treat all these 'area hitters' the same and avoid standing in their range"): `AREA_R` also takes every type whose
   hit lands on everyone within r of itself in the simulator's scenarios (burst, ooze, wail and bleed_area specials,
   not one centred on its target), at r + 1. That adds the razorfin, voidfin, frenzyfin, greater razorfin and greater
   frenzyfin 3 (their spins), the colossal scourgeon 3, the tidal sea serpent 4 (the drowned buccaneer left it on
   2026-12-19 21:00: its hook lands on its target up to 11 off and each of us within 1 of that one, so `TARGET_AREA`
   (11, 2) keeps Logan 2+ off the pets it may hook; live 21:00:31 it hooked him 8 off as its target), the
   corpsebride 3 and the bound soul 2; **its far ring** (since 2026-10-31, `AREA_FAR`: a special's `far_r` hit at
   `far_chance` 0.5+, far_r + 1 round the monster's own tile, its pets' tiles keeping `AREA_R`): the corpsebride 5 (its
   wail hit 47 of 61 of us at 3-4 tiles; live 2026-10-31 11:23 twice on Logan from 4; sim/fight1031.py 1123 wail hits on
   him 58 -> 0). Hits reaching beyond `AREA_MAX_R` 5 (the phantasm's lament 12) are left to the
   caster rules. Simulator 2026-10-28 (24 runs, 96 on Maus 3): level 2 damage on Logan 2,017 -> 1,644 an hour, deaths 7
   -> 5; level 3 3,379 -> 1,971; Maus 3 deaths 7 -> 5, banked +5 %. **Since 2026-10-28 22:53** (Logan dead on Tidal Tomb
   level 1 beside both) also a hit on everyone within r of its target beside it or of where it comes up on its target:
   the lowtide scavenger's large swing (everyone within 1 of the tile it faces) and the dungeon-nest crab's Dig (it goes
   under and comes up on its target's tile 1.5-2.1 s later, a hit within 1), both `AREA_R` 2 (docs/NOTES.md "Tidal
   Tomb: dead on level 1 on the way out"). **A hit centred on its target, a pet up to 12 off** (since 2026-10-29; Logan
   dead on Tidal Tomb level 2, docs/NOTES.md "Tidal Tomb: level 2 death 2026-10-29 12:36"): the combustive zoas' scorch
   and the astral zoas' spell land on the pet they target and on each of us within 3 of it, wherever the zoa stands
   and whether or not it sees us. `tamer.TARGET_AREA` takes every scenario `burst` with `center` "target" and a radius
   (reach 12 or 11, keep 4); `Team.target_zone` makes each live pet within that reach of one in war mode a zone of 4,
   logged once a monster: "area hit on its target: the awake combustive zoa 0x... at (x, y) hits each of us within 3
   of the pet it targets; keeping 4+ off the pets within 12 of it". The stand-off steps out of it, the routes bend
   round its tiles (the Mover's `avoid` "target_area", as the cone), and the cover, the reposition and the bard step
   no longer pick a tile inside any area zone (they checked only its centres, so the stand-off walked us back out of
   where they put us). With `--vet-range` 5 the vet supplies reach the pets from 4-5. **The Tidal Tomb shooters' target
   areas** (since 2026-10-29 evening; docs/NOTES.md "Tidal Tomb: the zoas' lightning, the scorch's susceptibility, the
   shooters' hits"): the drowned mariner's shot and the soulcatcher's spell land on their target, a pet 1-11 off, and on
   each of us within 1 of it, so `TARGET_AREA` also takes every scenario `ranged_observed` entry with an `area_r` (reach
   its `range` 11, keep 2): "area hit on its target: the awake drowned mariner 0x... at (x, y) hits each of us within 1
   of the pet it targets; keeping 2+ off the pets within 11 of it". Only a hit coming at least every
   `TARGET_AREA_EVERY_S` 15 s makes a zone: the zoas' lightning (everyone within 4 of its target, one every 22-87 s)
   does not, since keeping 5 off the pets of every awake zoa cost more than the hits it saved (simulator level 2, 144
   runs: runs with a death 24 -> 33, pet deaths 223 -> 271). A special that says `"area_keep": true` is taken whatever
   its period: Cavernam's silicite's shards (every 15.9 s, three crashes within 2 of its target, each a bleed; since
   2026-12-17, docs/NOTES.md "Cavernam: the silicite's shards (2026-12-17)"): keep 3 off the pets within 12 of an
   awake one, and on its cast (action 12, `action_step`) off them at once. In the simulator (level 3, seeds 17 and 113)
   runs with a death 7 -> 4 and damage on Logan about 1,170 -> 170 an hour. The fixed spot's walk back ("back to the
   spot") no longer goes into an area hit's reach. **Its crashes stay where its target stood** (since 2026-12-17
   evening; docs/NOTES.md "Cavernam: the silicite's shards land where its target stood"): they land round the tile its
   target stood on at the cast's first frame and don't follow it, and its target can be Logan (8 casts live, each with
   him the nearest of us at its wake: 8 of 13 such wakes). Its special says `cue_tile` (`tamer.CUE_TILES`): at that
   first frame the tiles of ours within its 12, Logan's own among them, are zones of 3 for its 3.8 s window
   (`Team.cue_tiles`), in place of the pets' tiles as they move, so the stand-off steps him 3+ off where he stood at
   once and no walk takes him back. Logged once a cast: "the silicite 0x... 6 off winds up (action 12): its hits land
   round the tile its target stands on now and stay there ((6007, 1029), (6004, 1031), ours among them); 3+ off them
   for 3.8 s". test_sim `test_cavernam_shards_on_logan` (live 14:11:51: three crashes on him before, none after).
   Since the nightly 2026-12-18 (docs/SIM.md "Cavernam: the day's shards and barb swarms replayed"): those tiles are
   ours from 0.6 s before the first frame's event time up to it (`CUE_TILE_THEN`, `Team.pos_hist`), not where we stand
   when the tick reads it 0.05-1.94 s later, so a walk under way at the cast doesn't leave the real tile out; while
   the window runs no walk but the stand-off's starts within 3 of a held tile (`CUE_WAIT`, in `spray_wait`: "the
   silicite 0x...'s hits round the tiles it holds: no walk within 3 of them till they are past"), the crawl's patrol
   toward it included; and a bard skill's or a song's cursor isn't answered with a hit due on our tile
   (`BARD_LANDING`, `Team.landing`): "not answering the cursor with 0x...: ... a hit is due on our tile; cancelling".
   test_sim `test_cavernam_shards_cue_then`, `test_cavernam_shards_cue_wait`, `test_cavernam_shards_bard_cursor`.
   Results: docs/SIM.md "Cavernam: the silicite's shards land where its target stood". **The barbed prowler's Barb
   Swarm** (since 2026-12-17; run review hunt-20261217-184831-d91d, finding 1, half the damage on Logan that run;
   docs/NOTES.md "Cavernam: the barbed prowler's Barb Swarm") is the same `area_keep`: its action 2, 2.0 s later a bleed
   on each of us within 2 of its target's tile then (it follows its target till it lands), once a fight mostly, so
   `TARGET_AREA` keeps 3 off the pets within 12 of an awake one ("area hit on its target: the awake barbed prowler
   0x... at (x, y) hits each of us within 2 of the pet it targets; keeping 3+ off the pets within 12 of it"), and its
   keep 3 is past `STEP_IN_AREA_MAX` 2, so no front walk at an idle one: "no front at the barbed prowler 0x... at
   (x, y) (ahead): its hit lands up to 2 round the pet it takes", the pets sent alone ('All Patrol') or a duck out of
   its eyes. Live the front walk had ended 1 off the pets in all three prowler fights, 5 ticks of 20-24 each time.
   No `cue_tile` (it follows) and no `action_step` (the keep is on whenever it is awake). test_sim
   `test_cavernam_barb_swarm` (the World), `test_cavernam_prowler_front` (live 19:04:55: the front walk and 5 ticks on
   him before, none after). **Ablation** (level 2, 432
   runs, seeds 1-432, the new model): with neither rule 85 runs with a death; this one alone 101, the next one alone
   93, both 69; Logan's damage an hour 1,512 / 1,584 / 1,321 / 1,328 (docs/SIM.md "Tidal Tomb: the zoas' lightning,
   ..."). Kept together only.
   Inferno's infernal giant joins it by its data since 2026-12-16 (`inferno.json` `ranged_observed`: its cast on its
   target and each of us within 1, every 2.05 s, range 10): keep 2 off the pets within 10 of an awake one; with it and
   the giant and flame purger in `AT_PETS` (`at_player_p` 0.01 and 0), level 2, two blocks of 96: runs with a death
   4 -> 2, pet deaths 33 -> 35, the giant on Logan 76 -> 11 an hour (docs/SIM.md "Inferno: level 2 parity on Logan").
   **A target-centred hit with no radius: the pet's own tile** (`tamer.TARGET_TILE`, since 2026-12-14): a scenario
   `burst` with `center` "target", `radius` 0, a number on Logan and a reach of 2 or more (the hierarch's channelled
   fire, the idols' volley, the earth dragons' breath, the gargoyles' sprays, the charoite's crush, the biolumen
   shellpod's barrage) still lands on everyone on its target's tile, and a pet that casts from where it stands
   fights from ours. Each live pet within the reach of an awake one is a zone of 1: "area hit on its target: the awake
   hierarch 0x... at (x, y) hits each of us within 0 of the pet it targets; keeping 1+ off the pets within 12 of it",
   and the stand-off steps off the pet's tile. Simulator, Ossuary level 3: two hierarchs' channels at AlaFlambe on
   Logan's tile, 12 ticks on him in 2.2 s, 100 -> 0. test_sim `test_target_tile` (the ticks on Logan 10 -> 0). A melee
   one (reach 1: the jackal spirit's ritual strike, the executioner's execution) is the tank's, which the spacing
   keeps us 3 off.
   **An ocean bedrock's spray** (since 2026-10-26; user: "I stand
   behind the ocean bedrock so it doesn't do its spray attack on me"; docs/NOTES.md "The ocean bedrock's spray"). Its
   frontal cone is in the zone at 1 a tile (`Team.spray_cone`, `nav.in_cone`): 90°, 8 tiles, along its 0x77 direction
   and toward each pet beside it. That holds while it is awake, unless it is pacified or provoked onto a monster still
   alive. Its wind-up (animation action 18, `spray_due`) with us in the cone starts the stand-off at once, past the
  repeat gap: the wave reaches ring k 0.71 + 0.1·(k−1) s later. **Out of its cone whatever the walk** (since
  2026-10-28; user, live hunt-20261028-215803-e48f: "Logan is still standing directly in ocean bedrock spray";
  docs/NOTES.md "Tidal Tomb: Logan in the bedrock's spray"). Every awake bedrock's cone (`Team.sprayers`: neither
  pacified nor provoked onto a live monster) is among the Mover's `avoid` tiles (`Team.spray_watch`, each tick and on
  every step from the hunt's Mover guard), so every route (patrol, approach, loot, vet, spacing, stand-off) bends round
  it at 30x a tile and crosses it only when there is no other way. A wind-up with us in the cone or a step from it
  ends a walk under way (`Team.spray_stop`: the stand-off, the walk to a pet, off the tank, the loot walk ("to the
  corpse: stopped (…); looting it after the wave") and every advance through `pull_check`), and no such walk starts
  then (`Team.spray_wait`: "ocean bedrock's spray: no walk beside its cone till its wave is past"). On the wind-up the
  stand-off takes the clear tile the fewest steps off, of those no worse for idle eyes than here: "ocean bedrock's
  spray: stepping out of its cone to (x, y), N step(s)". Otherwise its tile ranks one within 2 tiles more of a cone
  (`SPRAY_AHEAD`, the bedrock walks at its target) below one beside or behind the bedrock, as the user stands. An awake
  bedrock within `HOLD_R` that fights no one else holds an advance like an idle monster that sees us ("holding here:
  an awake ocean bedrock at N tiles, out of its spray cone: letting it come", `HOLD_S` from first sight): it comes on
  facing what it fights. A corpse whose every tile within 2 that we reach lies in a cone waits: "not looting X yet: the
  corpse at (x, y) lies in the ocean bedrock's spray cone, every tile within 2 of it we reach too; …". test_sim
  `test_spray_windup_fewest_steps`, `test_spray_loot_wait`, `test_spray_hold_awake`. **The white wyrm's and white
  wyrmling's chill breath** (since 2026-12-16; run review hunt-20261216-210157-0554, finding 1; docs/NOTES.md
  "Cavernam: the white wyrms' chill breath") is the same rule (`SPRAY_R` 6, `SPRAY_ACTION` per kind: the wyrm's
  action 4, the wyrmling's 5, its rings 1.33 + 0.05·(k−1) s later): out of its cone, the line from it to what it
  fights, or 7+ off it, and out of it at the wind-up. It breathes from range, so its cone points at each live pet
  within `SPRAY_AIM_R` 6 of it as well as along its facing (the bedrock's only at a pet beside it). `SPRAY_WARN_S` is
  1.7 s for both. test_sim `test_cavernam_wyrm_breath`. **The crag daemon's wave** (since 2026-12-17; run review
  hunt-20261216-213850-725a, finding 1, a third of the damage on Logan that run; docs/NOTES.md "Cavernam: the crag
  daemon's wave") is the same rule with a band for a cone (`SPRAY_BAND`, `nav.in_band`): its action 13, rings from
  0.76 s a 0.1 s, 12 tiles down the line to what it fights, 1-3 tiles either side; the runner keeps a tile wider and
  longer (13), aims it at each live pet within `SPRAY_AIM_R` 12 of it and along its facing, and keeps `SPACING_R` 3 off
  the daemon itself (the stand-off's nearest tile off the line was the one beside it). Its wave is past 2.0 s after
  the wind-up (`SPRAY_WARN`). So Logan stands to the side of the line from it through the pets, not beside or behind
  them on it. test_sim `test_cavernam_crag_wave`. Its first wave comes 0.6-2.5 s after its war flag, sooner than the
  live step out (median 1.37 s after a cue), at the pets it woke on; so (`BAND_KEEP`, since 2026-12-17, docs/NOTES.md
  "Cavernam: the crag daemon's first wave") no front walk or step-in at a band sprayer (`pet_keep` is its `SPRAY_R`):
  the pets go alone ('All Patrol') or Logan ducks out of its eyes, the band of the one the pets patrol at counts before
  it wakes (aimed at the patrol's spot), and a pacified one keeps its band. test_sim `test_cavernam_crag_first_wave`.
  **The Winterlands black ice's ice shards** (since 2026-12-20; user: "keep Logan out of range of the AOE attacks of the
  black ice"; docs/NOTES.md "Winterlands: the black ice's shards, the shardling's crystal, the kobold's device
  (2026-12-20)"): its action 5 (10 frames), 0.6 s later 'Ice shards pierce your armor!' (61-86) on each of ours down
  its 90-degree cone toward what it fights, from range too; live every hit on Logan was 4-5 behind the pets on its line.
  A sprayer like the bedrock (`SPRAY_R` 12, `SPRAY_ACTION` (5, 10), `SPRAY_AIM_R` 12): its cone toward each live pet
  within 12 and along its facing is kept all fight long, so Logan stands beside or behind it. test_sim
  `test_winterlands_black_ice`. Its cone is 18 long (since 2026-12-22), so 'All Kill' from 12 off leaves Logan 7-11
  behind the pets in it with no tile out of it within the stand-off's 6 steps; then the stand-off looks up to
  `STANDOFF_CONE_MOVES` (12) steps, toward or past an awake melee monster too, the fewest steps first, for its flank
  (any sprayer whose cone is kept all fight long; not the earth elemental's, `SPRAY_CUE_ONLY`). Before, "every clear tile
  within 6 steps is in an awake melee monster's reach, toward or past it; staying" and wave after wave on him
  (docs/NOTES.md "Winterlands: staying in the black ice's cone (live 2026-12-22/23)"). test_sim
  `test_winterlands_black_ice_far_cone`. **Since 2026-12-24** its cone is kept a tile wider than 90 degrees
  (`SPRAY_PAD`), and from our own 'All Kill' at one on, before it wakes (`SPRAY_ORDER`): toward the tile the pets will
  stand on beside it (`Team.pet_end`), Logan out of it by the fewest steps while they run there. One awake with him in
  its cone and the pets by him gets the 'All Kill' first (`Team.sprayer_kill`), and he never walks up to one within
  `WL_KILL_R` ("toward a target"). docs/NOTES.md "Winterlands: the black ice's cone is a tile wider than 90 degrees";
  test_sim `test_winterlands_black_ice_order`.
  **Since nightly 2026-12-25** its cone is 22 long, past our view (18), so an awake one that left it stays where it was
  last seen for the longest gap between its waves (`SPRAY_CYCLE_S` 10.5 s, `Team.spray_gone`), its cone kept, forgotten
  once that tile is in view without it; the pets sent at it fight on, no 'All Guard Me' for it "left the client's world"
  (`Team.stepped_off`). The step out of its cone takes a tile out of its sight before one in it up to
  `SPRAY_SIGHT_STEPS` (2) steps nearer; with its wave wound up and no tile out of it within 6 steps it goes on to the
  nearest within 12. Live 2026-12-24 22:22:29 (hunt-20261224-215418-906b) the step out of the first wave ended 19 off it,
  the second 8.2 s later took 75 there. test_sim `test_winterlands_black_ice_second_wave`; docs/SIM.md "Winterlands: the
  black ice's second wave".
  **Time Dungeon's slams, gusts and traps** (since 2026-12-18; docs/NOTES.md "Time Dungeon: level 1 by hand
  (2026-12-17)", docs/SIM.md "Time Dungeon"): the greater headless's '*slams the ground*' (action 5, 12 frames) is the
  same rule with a 4-tile 90-degree cone (`SPRAY_R` 4), kept before it wakes as a band sprayer's (`SPRAY_WAKE`); the
  greater earth elemental's '*raises fists for a ground slam*' (action 6, 10 frames) has a 12-tile cone (11 before
  2026-12-18: docs/NOTES.md "Time Dungeon: first live run (2026-12-18)") and its own 2 (`SPRAY_NEAR`; the headless's
  own 4 since 2026-12-21: its slam lands within 4 of it out of its cone too, a third of the time, so while it is awake
  the vet walk and the stand-offs keep Logan 5+ off it; docs/SIM.md "Time Dungeon: the slams round the slammer"),
  aimed at each pet within 12 (`SPRAY_AIM_R`), but kept so only from its cue until its wave is past (`SPRAY_CUE_ONLY`,
  `SPRAY_WARN` 1.4 s), and its first 7 tiles between cues (`SPRAY_IDLE_R`). Its whole cone kept all fight long put Logan beyond the
  vet supplies' reach of the pets (19 of 24 simulated runs with a death against 14 of 48; between cues, 25 of 48 against
  16 on 2026-12-18; its 12 along its facing alone won on 41f51fe but lost once the storm's `PLAYER_AREA` came: docs/SIM.md
  "Time Dungeon: the slam still found Logan"). **Its wake is
  its cue** (`SLAM_WAKE`): its first slam comes 0.3-1.15 s after its war flag, so from the war flag the runner sees its
  whole cone is due, "the greater earth elemental 0x... at (x, y) awake: its first slam due in 0.3-1.15 s, its whole cone
  kept from now", and the step-out goes then, its hit judged from the soonest cue (`spray_cue`). **The front's hold
  steps out of its first slam before it wakes** (`Team.apart`, `SLAM_APART_STEPS` 6, `slam_shape`): the front leaves
  Logan a tile behind the pets on its line 9-11 off it; once they have closed up, 'All Stay' and to the nearest tile out
  of its cone toward each pet (13 long: `SPRAY_LAG`) and its own 2, out of its sight and every idle monster's eyes,
  "step-in: out of the greater earth elemental's first slam toward the pets (its cone 13 long, its own 2): to (x, y), n
  step(s), d off it, the pets on 'All Stay'", and 'All Guard Me' once its first slam is past (its latest 1.15 s after the
  war flag and its hit 12 off). Out of its sight is no shelter: the slam goes through walls (the simulator's `sight`
  false). test_sim `test_time_earth_slam_front`. **The front's hold at a greater headless**
  (`SLAM_MEET`, `Team.slam_apart`, since 2026-12-25; docs/SIM.md "Time Dungeon: the headless slams what stands beside
  it"): it slams only what stands beside it, 0.3-1.0 s after its first swing, so where the pets wait: 'All Stay', Logan 6
  off the tile it will stand on beside them ("step-in: out of the greater headless's first slam beside the pets: to (x,
  y), n step(s), 6 off where it will stand"), 'All Kill' at it from its war flag on ("awake: the pets sent to meet it"),
  and the hold there till that slam is past. test_sim `test_time_headless_slam_apart`. **The step out on a
  slam's cue judges where its hit would leave us** (`SPRAY_KNOCK`, `SPRAY_HIT_S`, `SPRAY_LAG`, `SLAM_STEP_S`,
  `Team.slam_landings`, `knock_tile`): from 9 off on its line no tile out of its 12 is in time (4 steps; its hit
  reaches 12 off 1.06 s after the cue), so each tile's route is walked against the hit's ring (0.785 s + 0.023 s a
  tile, a step 0.3 s): the tile we would stand on when it lands, in its cone a tile longer, pushed `SPRAY_KNOCK` tiles
  straight away from it (ServUO's octant), counts with the tile itself in the idle monsters' eyes, and a tile out of
  it in time ranks first: "greater earth elemental's spray: stepping out of its cone to (x, y), n step(s), its hit on
  the way knocking us to (x, y)". **A heavy idle monster** (weight 3.0, a whole `--pull-budget`: the earth
  elementals) counts in every stand-off out to its aggro range + 3 (`STANDOFF_HEAVY`), after the idle eyes at + 1, and
  on a slam's cue before the fewest steps: live 10:36:26 the step-out stood Logan 12 off a second, idle earth
  elemental, the hit's push took him to 10 and it woke. test_sim `test_time_earth_slam_reach`. Their pushes (2-4
  tiles, the air elemental's gust 3) are **knockbacks, not teleporters**: a 0x77 or
  position correction a step brings with "*The ground slam knocks you back!*", "*you are knocked off your feet!*",
  "*The elemental buffets you with a gust of wind!*" or the Hinder icon (19) (`agent_link.KNOCK_TEXTS`, `KNOCK_ICON`,
  `Mover._knocked`) is "knocked back from (x, y) to (x, y, z); not a teleporter" and the route goes on from there;
  before, such a jump taught the Mover a teleporter on that tile. test_sim `test_time_knock_not_teleporter`. An
  apostate scout's '*sets spike traps*' puts 1-2 markers (0x0F3F hue 1109, then 2406, `tamer.SCOUT_TRAP_ART`,
  `SCOUT_TRAP_HUES`) on tiles 1-2 off the one of us nearest it, then they hide: "a scout's spike trap at (x, y): kept
  off by the routes for 15 min" (`SCOUT_TRAP_S` 900, in `Mover.traps` as a wall but to a route ending on it, no stand
  tile); one that goes off on Logan ("You trigger a spike trap!") is spent. test_sim `test_time_spike_traps`,
  `test_time_slam_knockback`. The greater air elemental's storm, a fireball at Logan and
  one at each of ours within 4 of him at once with no cue of its own, is answered by where he stands (`PLAYER_AREA`,
  `PLAYER_AREA_ON`, in `Team.target_zone`): while an awake one has him within its 12, each live pet is an area zone of
  5, "area hit on us: the awake greater air elemental 0x... at (x, y) hits us and each one within 4 of us; keeping 5+
  off the pets" (docs/SIM.md "The air elemental's storm (2026-12-18)": 33 of 96 simulated runs with a Logan death
  against 38). test_sim `test_time_storm_keep`.
  **Aegis Keep** (since 2026-12-19; docs/NOTES.md "Aegis Keep: levels 1-4 by hand (2026-12-18/19)", docs/SIM.md "Aegis
  Keep"): most of its rules come from the scenario's specials by the tables above: the decaying dragon's Flesheater
  (a bleed on each of ours within 3 of it, each cast a stack of its own; what killed Logan by hand) and the rage
  daemon's '*rage grows*' (a bleed round it within 3) make each an area hitter kept 4 off (`AREA_R`), the sanguine
  effigy's aura 2, the malform's vomit 3; the aegis deep miner's bomb (on a pet, each of ours within 3) keeps 4 off the
  pets within 8 of an awake one (`TARGET_AREA`); the aegis bloodrider is a charger from the start (`CHARGERS`). **The
  blood curdler's scream has its own rule, switched off** (`CLOCK_AREA`, `CLOCK_KEEP` False, `CLOCK_BEGIN_S`; a
  special's `clock_keep`; on, level 4 batches had 17 runs of 32 with a Logan death against 15 and less gold an hour:
  the corridors leave no tile 13 off within the stand-off's reach, docs/SIM.md "Aegis Keep: the curdler's clock"). On:
  '*bloodcurdle*' and its numbers come in one packet on every one of ours within 12 of it every 7.6 s, too wide to
  stand out of and vet from and with no cue before the hit. While one is awake its tile is a zone of 13
  (`Team.clock_zone`, in `target_zone`: the stand-off, the bard step and the reposition keep out of it), no walk to a
  hurt pet in it (`to_pet`), and a vet channel for a pet in it begins only within 0.5 s after a scream heard
  (`clock_ready` in `vet_needed`, `clock_hold` in `vet` and `dip`), so the dip's step in for the finish and the walk back
  out come before the next: "vet supplies: the blood curdler 0x...'s scream reaches 12 round it and the pets are in it;
  its last 3.1 s ago, the channel waits for the next (begun within 0.5 s of one)". test_sim `test_aegis_curdler_keep`
  (with the switch on). Off, the curdler is fought as any monster and its scream taken (docs/NIGHTLY_TODO.md
  `aegis-l4-parity`).
  The blood creatures' self-buff emotes and the aegis knight's states are `aggro.STATE_EMOTES`.
  **The walk back to the pets round a sprayer's line** (`REJOIN_SPRAY`, since 2026-12-17; run review
  hunt-20261217-184831-d91d, finding 2): `Team.rejoin` (the crawl's "not patrolling yet: Bussin 10 tiles off", the
  fight's, the leave's gather) with an awake sprayer's cone or band in view (`sprayers`: the one the pets patrol at too)
  and the straight way to the pet crossing it goes to the nearest tile within `--vet-range` - 1 of the pet reached
  without a step into any (`tiles_within` through the tiles out of them, at most 2 x the distance + 10 steps): "back to
  AlaFlambe at (x, y) (9 tiles); to (x, y), round the crag daemon's line". No such way and one of them on its clock
  (`spray_clock`: the pets sent at it and it not yet awake; a band sprayer within `SPRAY_FIRST_S` 2.5 + its `SPRAY_WARN`
  of the war flag we saw with no wind-up yet, its first wave, know #17254; a wind-up whose wave isn't past): it holds
  its tile, logged once a hold, "back to AlaFlambe at (x, y) (9 tiles): held on (x, y), every way within 28 steps runs
  into the crag daemon's line (awake 0.3 s, its first wave due)". Off its clock with no way round, the walk goes as
  before (the cones costed in its route). Live 2026-12-17 19:38:33 the stand-off had put him 14 off the daemon, 9 off
  the pets running at it; it woke, and the walk back went 5 steps up its line into its first wave, -44. That stand-off
  and the walk back pulled against each other: the stand-off keeps out of the band, which runs through the pets once
  they are on it, and the walk back went to 4 off a pet on it; now the walk back's tile is out of the band where one is
  within reach, and it waits on the stand-off's tile while the first wave is due. test_sim `test_cavernam_crag_rejoin`
  (that layout: the walk and -57 before, the hold after).
  **...and past a hit about to land** (`REJOIN_MARK`, `Team.rejoin_landing`, nightly 2026-12-25; run review
  hunt-20261224-215418-906b, finding 2): while a ground mark, a wound-up hit or an emote's landing (`landing_zone`)
  covers the pet's tile or the straight way to it, the walk back waits on its tile, logged once a hit: "back to
  ScarletUOhansson at (x, y) (9 tiles): held on (x, y), a hit is about to land on (x, y), 7+ off it is clear"; one that
  comes on the way stops the walk ("a hit is about to land on (x, y) on the way"). With him in one already the
  stand-off steps out first. Live 2026-12-24 22:48:01 he had just stepped 7 off a shardling's crystal and went back past
  it to the pets; its shards 1.3 s later took 130 by their bleed, lowest 23. test_sim
  `test_winterlands_crystal_rejoin` (docs/SIM.md "Winterlands: the walk back past a crystal").
  **An apparition's blink**
   (since 2026-10-17; user: "when an apparition vanishes we know its going to pop out on the player/pet it
   was aggro'd on ... right now we just wait there to get hit for like -47"): on its "*phases*" the pet it
   fights (its latest swing's defender, else the nearest pet within 2 of it) is where it lands 1.1-1.6 s
   later with the hit, so that pet's tile is in the zone for 2 s (`Team.blink_tiles`) and the stand-off goes at
   once, past its 2 s repeat gap and the tank's heal; one blinking onto Logan follows him, so nothing to step
   from. **A telegraphed melee special** (since 2026-12-13, `tamer.TELEGRAPHED`, emote -> reach and delay; only the
   ossuarian executioner's `*prepares execution*`, reach 1, 2.01 s: docs/NOTES.md "The Ossuary: dead to an
   executioner's executions, level 2"): the monster stands on its tile through the wind-up and the hit lands on the one
   of us within its reach. With Logan within it, `Team.windup_step` steps at once (the first thing in
   `HuntLoop.combat_step` and `care_step`: ahead of the weapon, the potion, the stand-off, the vet supplies and the bard
   skills, mid-channel too) to a tile within 3 steps out of its reach, out of fire and the area hits, every pet within
   `--vet-range` - 1 first, out of a shooter's shot on us where one is, the fewest steps: "the ossuarian executioner
   0x… winds up its execution (2.0 s to the hit) with us within 1: out of its execution's reach to (x, y), 1 step(s)".
   Again each tick while it is due; a bard skill's cursor that comes up meanwhile is cancelled (`Team._aim`); its tile
   is in the area zone (reach + 1) till the hit, so no other walk steps back in. test_sim `test_ossuary_execution_step`
   (sim/fight1800.py). **A Charge** (since 2026-12-15, the same rule: `TELEGRAPHED`'s `*charges*` row, a jump of 12;
   docs/NOTES.md "Inferno: the first live level 2 run (2026-12-15)"): on `*charges*` over a monster (any type: the
   Inferno's, the Mausoleum's nightstalker and reanimated knight, the Ossuary's, Mount Petram's) it lands on or beside
   whichever of us it fights `CHARGE_LAND_S` (1.2 s) later and hits up to 3 within 1 of the landing. Its target
   unknown, the tile of each live pet within 12 of it is a wind-up tile at reach 1 till then; Logan's own never is (one
   on him lands on him wherever he goes). With him within 1 of such a pet `Team.windup_step` steps him 2+ off every one
   of them, within `--vet-range` - 1 of them as above, and then to a tile farther from the charger than every pet, in
   tiles and in straight-line distance: it lands beside its target on its own side, and the pets on guard follow him,
   so only behind them does the landing stay 2+ off (simulator: by the step's fewest steps alone he went sideways or
   toward it and was hit more often than standing). Again each tick till the landing: "the firestorm 0x… charges (1.2
   s to the landing): off the pets to (x, y), 1 step(s)" (", on its side of the pets" where no tile behind them is in
   reach). The learnt charger's `CHARGE_SAFE_R` keep ("Out of a Charge's reach" above) stays. test_sim
   `test_inferno_charge_step`. **Faster, and before the cue** (since 2026-12-16; docs/NOTES.md "Inferno: the charge
   step comes after the landing"): live the step's tile was 2 off the pets but the move went out 1.0-1.6 s after the
   emote, after the landing (a turn first, 0.35-0.79 s more). The tiles rank by walk requests (a turn counts) before
   steps, a one-step move goes straight out, and a turn returns at once from `Mover.step`; the wind-up's clock runs
   from the emote's arrival: "charges (0.4 s to the landing, heard 0.8 s ago)". `tamer.CHARGE_KEEP`: while a charger
   (Inferno's six are known from the start) is in war mode, each live pet within 12 of it is in the area zone at 2, so
   the stand-off keeps him 2+ off them before any cue. test_sim `test_inferno_charge_keep`. **A wider Charge**
   (`tamer.CHARGE_R`, since 2026-12-16): a scenario `charge` with a `radius` hits each of us within it of the pet it
   jumps at: the Ossuary's colossal blazing beetle, 3 (of ours 2 off that pet 3 of 3 hit, 3 off 4 of 5, 4+ off 0 of 13;
   docs/NOTES.md "The Ossuary: dead to a hierarch's channel 2 off the pets (2026-12-16 14:31)"). Such a type is a
   charger from the start; `CHARGE_KEEP`'s zone round each pet in its jump and the step on its cue (`windup_hits`) are
   radius + 1, 4, and with a keep past `STEP_IN_AREA_MAX` (`tamer.pet_keep`) no front walk or step-in goes at it while
   it is idle: the pets go alone. test_sim `test_beetle_charge_keep`. **A combustive zoa's scorch wind-up** (since 2026-11-01; user: "Do the runner rule that uses the warning to
   step off the tile"; docs/NOTES.md "Tidal Tomb: the combustive zoas' spells"): its 0x7B7F hue 1590 effect from (zoa
   +1, +1) to (tile +1, +1) names the tile it lands on 3.0-4.0 s later, on each of us within 3. The world model passes it
   when it ends within 5 of us (`world/runtime.py` `WINDUP_R`); `Team.spray_watch` keeps the tile 4.3 s
   (`mark_tiles`: "scorch wind-up on (x, y): a scorch lands there in 3-4 s on each of us within 3"), in the zone at 4,
   its reach among the Mover's `avoid` tiles; with us within 3 of it (`mark_due`) the stand-off goes at once, past its
   repeat gap and the tank's heal, by the fewest steps among tiles no worse for idle eyes: "scorch on (x, y): stepping
   off it to (x, y), N step(s), D from it, a scorch landing in S s"; a walk under way stops (`spray_stop`), and none
   starts within 4 of the tile till it has landed (`spray_wait`: "scorch on (x, y): no walk beside its reach till it
   has landed"; the stationary hunt's walk back to its spot too). The pets, its target, take it. test_sim
   `test_scorch_windup_step`. **The astral zoas' burst the same** (since 2026-12-24, `GROUND_MARKS` "astral"): 0x7B7F in
   hue 1987, 479 marks in 6 captures, a Backlash on 712 of ours 3.06-3.69 s later (p5-p95), 702 within 3 of the tile.
   Unread until then: live 19:35:51.9 (hunt-20261224-192936-0025) the cover and a step for a song took Logan 3 off a
   marked tile, 57 -> 9, dead 2 s on. Simulator, Tidal Tomb 3 with its burst marked, 384 paired seeds: runs with a Logan
   death 16 -> 10, pet deaths 177 -> 149, value an hour 121,348 -> 121,231. test_sim `test_astral_mark`.
   On since 2026-12-24 (`STANDOFF_HIT_ONLY`; run review hunt-20261219-182310-3522 finding 1): with
   such a spray or ground mark due and no tile within 6 steps clear of every area hit's reach, the stand-off steps off
   that hit alone (`Team.landing_zone`): "stand-off: no tile within 6 steps out of every area hit's reach; off the
   scorch on (x, y) alone". Without it the walk to a tile clear of them all is tried every tick and refused ("stand-off cut
   short: ... no route within 6 steps", 13 times live 19:39:16-20 under a zoa's scorch, -43). Off until then (a run more
   with a death in two batches of three on level 3, docs/SIM.md "Tidal Tomb level 3: the regroup past the zoa's reach");
   with the astral mark 2 of 384 paired runs differ, none in a death; test_sim `test_standoff_scorch_hit_only`,
   `test_standoff_follow_hops`. 
   **A tile a caster has just shot Logan on** (since 2026-12-24; playbook P2, P10, P24) is in its shot for
   `tamer.SHOT_ON_S` (15 s) while it stands within 2 of where it shot from (`Team.shot_on`), a pet nearer it or not: the
   zoas mostly shoot the pets (`AT_PETS`), so the stand-off had read such a tile as "here out of it; staying" (live
   2026-12-23 16:14:10-14, hunt-20261223-152505-36b8: 121 in 4 s on (6852, 2049), 100 -> 10). The cover and the stand-off
   leave it, and no stand-off, step off a scorch or walk back after a dip ends on one while another tile is left (live
   2026-12-24 01:24:02, hunt-20261224-001353-5d2f: back onto a drowned mariner's tile after the dip, -38). test_sim
   `test_shot_tile_left`. With the no-route step-off, simulator 32 runs seed 17, off -> on: level 3 runs with a death
   6 -> 6, value 327,485 -> 341,728 an hour, damage on Logan 298 -> 293; level 2 no death in either, 253,806 ->
   251,933. Not on a leave (`fleeing`): there the way on matters, and a stand-off off the tile walked him back among them
   (the fought leave of 2026-11-10, 48 seeds: through alive 38 with the rule, 46 without). **A blightwalker's gore** (since 2026-12-15; user: "Logan just stood in the disease shot
   the blightwalker puts out and got diseased which is bad"; docs/NOTES.md "The Ossuary: the blightwalker's disease
   (2026-12-15)"): the same rule, a second row of `tamer.GROUND_MARKS` (each row: the effect's graphic or any, its hue,
   its offset from the named tile, the reach, how long the tile is kept): five pieces in hue 2910 from the blightwalker
   onto tiles within 1 of its target, each bursting 2.1-3.0 s later on each of us within 1 (a 4-tick disease, Logan
   17-21 a tick); each tile is kept 3.4 s, in the zone at 2. The log: "blight wind-up on (x, y), (x, y), ...: the
   blightwalker's blight, a disease lands there in 2.1-3.0 s on each of us within 1", then "blight on (x, y): stepping
   off it to (x, y), N step(s), D from it, the blightwalker's blight, a disease landing in S s" and "blight on (x, y):
   no walk beside its reach till it has landed". test_sim    `test_blightwalker_blight_step`. **An anubite's spray**
   (since 2026-12-15 evening; run review hunt-20261215-171318-3fd4, finding 1; docs/NOTES.md "The Ossuary: the
   anubite's blight, the firebrand's bomb, the pyromancer's fire (2026-12-15)"): a third row, `"anubite"`: 18
   effects 0xAC00 in hue 2914 onto the tiles within 1 of the one it targets, 0.2-1.3 s before its blight lands there
   (radius 1, a 4-tick disease, Logan 20-24 a tick); each tile kept 1.4 s. Its blight is also a hit on its target
   (`ossuary.json`: `center` "target", radius 1, every 7.6 s), so `tamer.TARGET_AREA` keeps Logan 2+ off every pet
   within 12 of an awake anubite ("area hit on its target: the awake anubite ... keeping 2+ off the pets within 12 of
   it"). test_sim `test_anubite_blight_spread`. **A hit announced onto its target** (`tamer.TARGET_EMOTES`,
   `TARGET_EMOTE`; since 2026-12-15 evening; finding 2; playbook P1, P8): a scenario special that is a `burst` on its
   target with a radius, a `'*...*'` emote, a delay, a number or disease on us, and `"emote_step": true`: the
   anubite's `*exhales*` and, since 2026-12-16, the ossuarian deathbringer's `*begins rain of death*` (radius 2 round
   the pet it fights, 2.25 s; docs/NOTES.md "The Ossuary: the deathbringer's rain of death lands on its target
   (2026-12-16)"; the user: off outside the Ossuary until measured there; Mount Petram's ankheg and
   Shadowspire's gargans qualify but aren't marked). From the emote until its hit is past (its delay, its flight from
   its reach, 0.3 s) each live pet within its reach is an area zone of radius + 1, and the stand-off steps off them at
   once, mid-channel too, as for an apparition's `*phases*`. Its target can't be told at the emote and is a pet most
   often. The log: "the anubite 0x... says *exhales*: its hit lands on the one of us it targets and each of us within
   1 of that one in 2.0 s or less; 2+ off the pets within 12 of it till then" (once a monster). While such a hit is
   due on our tile (`Team.landing`) a ready potion waits for the step (`Team.potion_first` is false), so the step goes
   first in the tick, mid step-in hold too; the potion follows. The deathbringer's rain is also in `TARGET_AREA`
   (every 8.4 s): 3+ off the pets within 12 of an awake one before any emote; it left `AREA_R` (its keep of 6 round
   itself, which stood Logan 6 off it and 1 off the pets it rained on, live 2026-12-16 08:52:42). Not the ossuarian
   firebrand's `*ignites*` (a bomb, radius 2): with the step Ossuary level 3 lost more runs to a death in the
   simulator (20 -> 26 of 320) for 9 % less of its damage on Logan, because the pets on guard follow him off (docs/SIM.md).
   test_sim `test_firebrand_bomb_step`. **A dig** (`tamer.DIG_MARKS`, `DIG_MARK`; since 2026-12-16; run review
   hunt-20261216-144044-ce82 finding 1; docs/NOTES.md "The Ossuary: the radiant burrowbug's Fiery Dig (2026-12-16)"):
   a scenario special with `dig` (the radiant burrowbug's `*digs*`) comes up 1.75-2.03 s after its emote on the tile
   its target stood on at the emote, hitting each of us within 2. At the emote the tile of each of ours within its
   reach (12), Logan's own too, becomes a ground mark (`GROUND_MARKS["radiant burrowbug's dig"]`, radius 2) for 2.33 s:
   the stand-off steps 3+ off all of them at once, walks stop short of them and routes bend round them, as for a
   scorch's wind-up. One aimed at Logan lands where he stood. Log: "the radiant burrowbug 0x... N off digs: it comes up
   on the tile of the one of us it targets ((x, y), ...) in 1.8-2.0 s, hitting each of us within 2; 3+ off them till
   then". test_sim `test_burrowbug_dig_step`. **The dungeon-nest crab's Dig** the same way since 2026-12-19 (run review
   hunt-20261219-144506-d5fc finding 2; its `dig` burst in tidal_tomb.json: up 1.52-2.06 s after `*digs*` on the tile
   its target stood on at the emote, each of us within 1 hit; reach 16): at the emote the tiles of ours within 16 of it
   are marks of radius 1 for 2.36 s, the stand-off steps 2+ off them, also inside the walk in's "the pets guard" hold
   (`walk_in_fight` runs the stand-off first). Live it hit Logan 3 of 3 digs, twice standing through that hold (-21,
   -18) and once a step off the tile (-30). test_sim `test_tidal_dig_step`. **A dig read late** (`tamer.DIG_GONE`, since
   nightly 2026-12-20): a digger goes under (0x1D) ~0.5 s after its emote and the tick reads an emote 0.45-0.82 s late,
   so the crab is often gone from the world when the emote is read, and an unnamed one has no kind; then the marks are
   the tiles we and the pets stood on at the emote (`pos_hist`, as `CUE_TILE_THEN`) and the kind its label or the
   widest digger of that emote. Log: "the dungeon-nest crab 0x... gone, digs: it comes up on ...". test_sim
   `test_tidal_dig_gone` (the 18:38:37 layout, the damage review's worst dig). **Since nightly 2026-12-24** the nest
   crab's marks are the tiles we and the pets stand on as it goes under, `lock_s` 0.5 s after its emote
   (`tamer.DIG_LOCK`, `Team.dig_watch`, read on every step of a walk too): that is where it comes up, 127 of 135 digs; a
   step off before then only moved the mark along, so the stand-off waits for it (`dig_hold`). **An item on the ground that goes off**
   (`tamer.ITEM_MARKS`, `ITEM_MARK`; since 2026-12-20; user: "keep Logan out of range of ... the other mob that drops
   the crystals that explode"; docs/NOTES.md "Winterlands: the black ice's shards, the shardling's crystal, the
   kobold's device (2026-12-20)"): a scenario burst whose `art` has `mark_s` (the item's time to the hit) names its
   landing tile with that item. The Winterlands shardling's 'crystal shard' (0xA248 hue 2259) lies on its target's tile
   from its '*crystalizes*' till its shards impale each of ours within 6 of it 2.92-3.20 s later; the kobold
   engineer's 'ticking device' (0x241C hue 2963) 2.85-3.22 s before a number on each of ours within 1. Each such item
   seen is a ground mark (`GROUND_MARKS["shardling's crystal shard"]`, radius 6; `["kobold engineer's ticking device"]`,
   radius 1) from its arrival (`heard_age`) for its time + 0.3 s: the stand-off steps radius + 1 off it at once
   (reaching `standoff_moves` steps: 7 off a crystal on his own tile, as live 10 of 48 times), walks stop short of it
   and routes bend round it. Log: "shardling's crystal shard wind-up on (x, y): the shardling's crystal shard lands
   there in 2.9-3.2 s on each of us within 6". The shardling's `TARGET_AREA` keep is 7 off the pets within 11 of an
   awake one (its radius 6 + 1). test_sim `test_winterlands_crystal`. **A spell that marks its target's tile as it is
   cast** (`tamer.CAST_MARKS`, `CAST_MARK`, since the nightly 2026-12-26; P1): the soulcatcher's effect (0x023E hue 2073;
   a scenario `ranged_observed` `mark`) names the tile its spell lands on 1.1-2.7 s later: a ground mark of radius 1, so the
   stand-off steps 2 off it and the cover takes no tile in it (docs/NOTES.md "Tidal Tomb: the soulcatcher marks its
   target's tile (nightly 2026-12-26)"). test_sim `test_soulcatcher_mark`. **A hierarch's channelled fire** reaches 2
   off its target since 2026-12-16
   (`ossuary.json` radius 2; Logan's death at 14:31 2 off the pets under the 2+ that radius 1 gave; of ours 2 off its
   target 59 of 62 hit a tick, 3 off 2 of 79; docs/NOTES.md "The Ossuary: dead to a hierarch's channel 2 off the pets
   (2026-12-16 14:31)"): `TARGET_AREA` keeps him 3+ off the pets within 12 of an awake hierarch, and its `*channels
   ancient fire*` is a `TARGET_EMOTES` emote (`emote_step`, its window to the sixth tick: 1.0 + 5 x 0.5 + 0.3 s), so
   the step 3+ off the pets goes at the emote ahead of the vet and bard skills and a potion. With a keep of 3 past
   `STEP_IN_AREA_MAX` no step-in or front walk goes at an idle hierarch: the pets go alone ('All Patrol', as at the
   boiler). Its ticks follow its target and land where our map has it out of the hierarch's sight, so the cover is no
   way out of them; with Logan its target (no pet in its reach) no step is. **Spike traps** (`tamer.SPIKE_ART`, since 2026-12-16; docs/NOTES.md "The Ossuary: the spike-trap field"): a trap going off puts its spikes (0x119B) 1 east and 1 south of its tile for 1 s; that tile is remembered (the store's job_events `hunt` / `trap`, loaded at every run's setup with `TRAPS_KNOWN`, level 3's 18), our own tile only for a "You trigger a spike trap!" with no spikes (`TRAP_ART_S`); "spike trap at (x, y): its tile and those within 1 kept off by the routes from here on (N known)". A known trap is a wall to every route but one ending on it (`Mover.traps`); its field (traps within `TRAP_FIELD_R` 3 of each other, their bounding box + `TRAP_R` 1, less `TRAPS_SAFE`: the user's lane x 5535 across level 3's field) costs routes `DANGER_COST_X` a tile (`Mover.avoid["traps"]`) and is never a tile to stand on: `Team.tiles_within` gives no field tile and walks through no trap, so the spacing step, the front, the stand-offs, the cover, the vet and loot tiles all keep out; standing in one, `out_of_fire` steps out by the fewest steps (`TRAP_OUT_STEPS` 5; "standing in a trap field at (x, y): stepping out to (x, y)"); a corpse whose loot tiles all lie in one is waited on and left ("the corpse at (x, y) lies in a spike-trap field, ..."). test_sim `test_spike_trap_field`, `test_spike_trap_world`. **Blood traps** (Time Dungeon, `tamer.BLOOD_TRAPS`, since 2026-12-18; docs/NOTES.md "Time Dungeon: dead to a blood trap by the junction earth elemental (live 2026-12-18 21:33:09)"): a gore patch's pools (`BLOOD_POOL_ART` in hue 2846) are read as they come into view (and at the setup): every tile within `BLOOD_TRAP_R` 2 of one is the trap field's for 15 min after its last sighting ("a blood trap's pool at (x, y): its tiles within 2 kept off by the routes for 15 min"); one gone off (its art 0x7C69 hue 2227 1 east and 1 south of one of ours) adds every tile within `BLOOD_PULSE_R` 4 of the one it hit for 30 s ("a blood trap went off on (x, y): ..."). The same field as the spike traps' (`Mover.avoid["traps"]`): routes round it, no stand tile (the vet tile to a hurt pet from out of its reach, else no walk: "to a hurt pet: X (n%) stands in a trap field at (x, y), no tile in the vet supplies' reach of it out of it; staying out of it"), out of it at once, a waypoint in it skipped for a respawn's wait ("patrol to (x, y): in a trap field; skipping it for N s"). test_sim `test_time_blood_trap`. **Defaults for the unknown** (since 2026-12-15; playbook P1, P2, P23, P24;
   docs/NOTES.md "The runner's defaults for the unknown (2026-12-15)"): four defaults for mechanics no rule names,
   each with its switch, a `default (P..)` log line and a run counter (`default_ground`, `default_emote`,
   `default_reach`, `default_p24`), each giving way to a coded rule for the same thing. **Ground that changes under him**
   (`tamer.DEFAULT_GROUND`, P1): tinted ground art put down or moving location effects ending within 4 of us in an
   unseen hue (`harness/data/seen_cues.json`, written by `sim/default_scan.py --write`; not fire, a spell field, a
   corpse, a known mark/pop, or art seen within 3 s of a jump of ours), 4 or more tiles within 2 of us in 0.6 s with
   one on or beside our tile, an awake monster within 12, and no number over anyone within 1 of a piece within 0.3 s
   of it (a hit's own splash comes with its number), make every piece's tile a `GROUND_MARKS["unknown"]` mark of
   reach 1 for 5 s (`mark_tiles`, `mark_due`, `spray_stop`, `spray_wait`, the stand-off's tile choice; `test_sim`
   `test_default_unknown_ground`). **A monster announcing something** (`tamer.DEFAULT_EMOTE`, P1, P23): a hostile
   creature within 2 of us emotes an unseen wind-up (`DEFAULT_EMOTE_WORDS`, not a state emote `aggro.STATE_EMOTES`,
   not a past participle, not a scenario special or coded rule) — its tile joins `area_zone` and `zone_hitters` at
   radius 3 for 3 s, and the stand-off goes at once (`test_default_unknown_emote`). **A reach that failed**
   (`tamer.DEFAULT_REACH`, P2): a number larger than 15 (past bleeds and poisons) on us at the delay (`-0.4..+0.5 s`)
   of a known special's emote (`SPECIAL_EMOTES`) from a monster farther off than the radius believed for its type
   (within `DEFAULT_REACH_MAX` 3, using the minimum distance over `_pos_snap` within 0.35 s of the hit so walking
   away after a hit does not widen it) widens `Team.area_r[kind]` to distance + 1 for the rest of the run, logged
   once and written to `Memory.job_event`
   (`hunt` / `reach`; `test_default_reach`). **A repeating hit on our own tile** (`tamer.DEFAULT_P24`, P24, P4; since
   2026-12-17, run review hunt-20261217-170930-113f finding 1 (b)): a number over us within 1.0 s after a ground item
   was put down on our own tile (or 0.3 s before it), with an awake monster within its reach whose hit centred on its
   target comes again (`tamer.REPEAT_BURSTS`: a scenario `burst`, `center` "target", `repeat` 2+, a radius, not
   `homing`: the silicite, the fungaloid, the raw fire, the hierarch, the gargan stoneshaper), makes our tile a
   `GROUND_MARKS["<type>'s repeats"]` mark of its radius for the rest of its repeats; the stand-off steps off it ahead of
   the potion, the song and the vet supplies. The log: "default (P24): -N on us with ground art 0x.... on our tile (x,
   y), the awake <type> 0x... D off (its hit comes N times, round its target): our tile a ground mark of reach R for S
   s, off it before anything else", then "<type>'s repeats on (x, y): stepping off it to ...". For a hit a rule
   believed on a pet that came down on Logan himself: the fungaloid's spores and the raw fire's fire rain have no cue
   rule for his own tile, the silicite's shards one (`CUE_TILES`) that a missed cue leaves out. The first step comes
   about 0.5 s after the number, so of the silicite's crashes 1.0 s apart it spares the third (`test_sim`
   `test_cavernam_shards_p24`). **A
   clearwater grouper's bubble** within 1 of us (since 2026-10-28; "Fire and
   bubbles on the ground"
   below): out of its reach before anything else in the stand-off, every tick (`Team.out_of_pops`). The stand-off
   comes first
   in each decision, mid-channel too, after only a heal potion that is ready (it goes at once) (live
   20261015_171928 18:57:09-19.5: an apparition came onto Logan's tile, -59; he stood there through the
   potion and a vet channel and took -60 more; a step doesn't stop a channel healing us, it only shortens
   its reach to a pet to 1). It goes to the clear tile within 6 steps that the fewest idle monsters would
   see before a pet, then the one farthest from the nearest of them, then the fewest steps, then the lowest (x, y, z)
   (`Team.standoff_tile`; the walk order's ties cost the pets in the simulator, docs/SIM.md "Tidal Tomb: Logan in the
   bedrock's spray"), within `--vet-range` of the pets when such a tile is out of their sight, else beyond it; when
   every clear tile is seen by more of them, or nearer one, than here, it stays (live 19:49:40 the nearest clear
   tile was 10 from a second apparition in its sight, and it came onto Logan 5 s later; 20261015_204514 21:02:02 it
   went 3 tiles from an idle reanimated knight, which woke and hit him -46: the user, "Logan went and stood
   right in front of a reanimated knight while the pets were fighting another mob"; test_sim
   test_standoff_sight: 35e7f83 went from 8 to 6 tiles of it, now 8 to 13). That stay leaves out the area hitters'
   own sight (`Team.zone_hitters`, `aggro.View.stand_score(ignore=)`): out of their sight is no shelter in their hit's
   reach (since 2026-11-01: live 16:54:52 every clear tile was in the combustive zoa's sight, ours not behind an
   Invisible Wall 2 from it, and Logan stayed 1 from the pets it scorched, 100 -> 21 in 8 s; docs/NOTES.md "Tidal Tomb
   level 2: standing in the combustive zoa's scorch"). **An awake monster with no target yet counts as the idle**
   (since 2026-12-17, `aggro.AWAKE_FIRST`, `aggro.View.awake_first`; playbook P5, the pets the nearest of us to what
   wakes): one in war mode (or within `WAR_HOLD_S` of it) that isn't seen fighting us or a pet and has no live pet
   within 1 of it (just woke, or lost its target; its target can't be seen, so a shooter on a pet from afar counts too)
   takes the nearest of us it sees, so a tile it would see before a pet
   weighs its weight as an idle one's in `stand_score` (every tile picker that ranks by it: the stand-off, the
   reposition and the peek, off the tank, the loot and vet tiles, the retreat, the cover, the bard's step), and the
   stand-off's shallower tile (`shallow_tile`) takes none such. Live 2026-12-17 17:12:43 (hunt-20261217-170930-113f,
   run review finding 1 (c)) the stand-off walked Logan to (6005, 1030), 10 off a silicite that had just gone to war
   mode, the pets 11; it cast at him, -168 (docs/NOTES.md "Cavernam: the stand-off nearer an awake silicite than the
   pets"; `test_sim` `test_cavernam_standoff_awake`). The log: "stand-off to (x, y): N step(s), seen by X idle[ and A
   awake with no target] before a pet[ and K shooter(s) in war mode][, the pets nearer than us to the awake <kind>
   0x... (D off it, the nearest pet P; here H)]". **The cover's shot** (since 2026-12-12, `tamer.STANDOFF_UNSHOT`,
   `Team.cover_shot`): no tile the cover would walk us back out of (an awake shy monster's shot, judged as the cover
   would standing there) while a clear one out of it is in reach; none, and here out of it: "stand-off: every clear
   tile is in the awake <kind>'s shot, here out of it; staying" (the shallower tile out of it too). A cover walk off
   the stand-off's last tile within 10 s, no kill between, is a round; after 3 (`tamer.STANDOFF_COVER_REPEAT`) the
   stand-off holds until a kill or those shooters are gone: "stand-off: the cover took us back out of the awake
   <kind>'s shot 3 times with no kill; holding here out of it" (live 2026-12-12 13:42:03-17 four round trips in 8 s
   between (6848, 2011) in an astral zoa's shot and the cover's (6849, 2014), dead; docs/NOTES.md "Tidal Tomb level 2:
   dead in a cover/stand-off shuttle by an astral zoa"). **A shooter no pet fights** (since 2026-12-25,
   `tamer.STANDOFF_LOOSE`, `Team.loose_shot`; playbook P2, P24): with every clear tile in some awake shy one's shot and here
   too, any tile had been as good as here, so a cover in a soulcatcher's sight (at us 3 shots of 100, `AT_PETS`) was left for
   a tile in a drowned mariner's. Now no stand-off ends on, or goes through, a tile that more loose shooters reach than
   here: awake, no live pet of ours in war mode within 2 of it now, an `AT_PETS` one only once it has shot us. None left:
   "stand-off: every clear tile within N steps, or the way there, is in the shot of the awake <kind> no pet fights;
   staying". Not off a spray or a mark due, nor on a leave (live 2026-12-25 02:49:57-50:12, hunt-20261225-023259-8ea5:
   three rounds between (6875, 2020) and the cover's (6871, 2017), dead; test_sim `test_standoff_loose_shooter`). **A
   melee monster** (`tamer.STANDOFF_AWAY`,
   `Team.standoff_keep`): the tiles keep out of an awake one's keep (`melee_zone`, its reach + 2); one on us within its
   reach (`HuntLoop.attackers`): only a tile farther from it than here, one with a live pet between first ("..., N off
   the monster on us, a pet between"), the route never nearer it than its reach + 1 or than here, the dip's shallower
   tile in it passed over for the stand-off's own; none: "stand-off: every clear tile within 6 steps is in an awake
   melee monster's reach, toward or past it; staying" (a wave or scorch due on us still steps off, those tiles last).
   Live 2026-12-12 16:25:15 the stand-off walked 2 off a greater frenzyfin on Logan and on toward a zoa; it followed,
   dead in 2.7 s (docs/NOTES.md "Tidal Tomb level 3: first live run"). Its routes don't pass beside an area hitter
   (`Team.hitter_tiles`) unless they start there. **The pets on 'All Follow Me'** (`tamer.STANDOFF_FOLLOW_GUARD`): one
   beside us in the zone and 'All Guard Me' due, the stand-off says it first ("stand-off: the pets on 'All Follow Me'
   bring the area hit's reach round them along; 'All Guard Me' first"): on follow they come along and so does the zone
   round them. Still on follow (closing up, a pontiff's flight): after `tamer.STANDOFF_HOPS` (4) such walks in a row,
   each within 10 s, no kill, "stand-off: 4 walks in a row and the area hit's reach round the pets beside us still on
   us; holding here" until they are off us, a kill or 10 s (live 2026-12-12 18:34:51-18:35:17 14 hops in 26 s round
   an astral zoa, 1 off it twice, 100 -> 12; docs/NOTES.md "Tidal Tomb level 2: stand-off hops with the pets on
   follow"). **The shallower tile** (no clear tile in reach, `Team.shallow_tile`): at most 2 steps for each tile of
   depth gained (`tamer.STANDOFF_SHALLOW_STEPS`), by a route never deeper in the zone than here nor nearer an area
   hitter than here (the walk's Mover routes round both); none: we stay. "stand-off: no clear tile within 6 steps; to
   (x, y), D into an area hit's reach (here H)" (live 2026-12-12 19:46:06 6 steps for 1, by tiles beside the astral
   zoa's target and 2 off the zoa, -42). When the tank in the zone needs the
   vet and the zone reaches farther than `--vet-range` (the daemon's 6 against 5), the stand-off steps in to the
   same vet tile ("to heal the tank: (x, y), N from <pet> ..."), never mid-channel; before, it stayed wherever it
   stood (beside the tank too). Healthy again, the tank's stand-off goes out of the zone (beyond the vet's reach
   when no clear tile is in it) and a hurt tank brings it back to the vet tile: live 09:53:44 out, 09:53:52 in,
   09:54:06 out.
   **A caster on us**: a caster in war mode within 10 while we take damage, nothing swinging at us, is
   an attacker (`HuntLoop.attackers`; live 19:49:58-50:22 a banshee 5 tiles off, -21..-28 every 3.3 s, never
   a swing); with no pet within `--vet-range` + 2 the runner goes back to the pets (`Team.rejoin`), and
   the reposition out of a war caster's sight runs mid-channel too, up to 4 steps.
   **Off the tank** (user 2026-10-15: "Since our healing distance is 5 now I don't see a good reason to be
   standing next to the tank while it's fighting"): with `--vet-range` 4+, in a fight (`aggro.View.engaged`: a
   monster in war mode on us or the pets, or within 8), a pet that stood next to a monster in war mode within the
   last 8 s (`FIGHT_LINGER_S`), or the monster, within 2 of us sends us up to 4 steps to a tile 3 from both
   and within `--vet-range` - 1 of every pet, the one the fewest idle monsters see (`Team.spacing`,
   before the vet supplies). Mid-channel only with a monster in war mode within its melee reach of us (since
   2026-12-13, `SPACING_ON_US`; a step keeps the channel and its reach, and every pet stays within `--vet-range` - 1):
   live 2026-12-13 17:59:49-18:00:05 an executioner stood beside Logan through two vet channels and he never stepped off
   it (docs/NOTES.md "The Ossuary: dead to an executioner's executions, level 2"). The way there too keeps out of every awake
   melee monster's swing (its reach + 1, off at once from one that reaches us where we stand), any way when there is none
   (`SPACING_WAY`, since 2026-12-28; playbook P2; live 2026-12-27 20:02:20 the step off a scourgeon beside him went round
   it, 1 and 2 off it: -25 and a Pressure stack; test_sim `test_spacing_way`). Not once the fight is over: until 2026-10-24 it went on for
   `FIGHT_LINGER_S` after the last monster, so after every kill Logan stepped off the guarding pets as they came back
   to him, every 1.5 s, before looting (user: "stepping off the tank repeatedly when there are no monsters around";
   simulator 170 such steps a game hour, now 92, all in fights; test_sim `test_no_spacing_after_fight`). The crawl
   doesn't walk on meanwhile after a target left the view alive, until it is back in view or `FIGHT_LINGER_S` is up
   (until 2026-10-24 always the full 8 s). Since 2026-12-27 those 8 s are for a kind that comes back
   (`aggro.comes_back`: a scenario special that hides it or digs, the wiki's stealthers, a kind no wiki file knows) or
   while the pets fight; any other kind can hold him `loop_hunt.LOST_HOLD_S` 3 s (`HuntLoop.vanish_wait`; built, **off**:
   8 s; no simulated Tidal Tomb 3 or Ossuary 3 run has such a target, so a batch can't judge it,
   docs/NIGHTLY_TODO.md reviews-20261226-morning; playbook P19;
   live 2026-12-25 19:54:21, hunt-20261225-190814-f004: 8 s for a winterlands enforcer). A tree spirit blinks (with no
   emote) and keeps the 8 s.
   - It steps in only to heal that pet: below `--standoff-vet-at` (0.7) instead of `--pet-heal-at`.
   - `--vet-range` 3+ (the Healer's Codex "Without Borders") heals from outside, so no step-in is
     needed.
   - The first Charge of a fight can't be dodged this way: it lands on the guarding pet, which
     follows 1 tile from us. Live, Logan took exactly that one (-42 at 21:21:15) and none after.
6. **Pets come along**: "All Follow Me" before every recall or walk out (user directive
   2026-10-11, knowledge #17043). A planned leave, or one for a pet while we aren't hurt, waits up
   to 10 s for every pet within 3 tiles; a leave because we are hurt falls back from the attackers
   (up to 10 steps / 4 s, until the pets are near) instead of standing, and a hostile player
   recalls at once (the simulator's trade-off: standing killed us, not waiting stranded pets,
   docs/SIM.md). Hurt beside the leave gate: "All Follow Me" and through at once, the pets with us or
   not (live 20261015_090607 a banshee killed Logan in the 7 s he stood there; user 2026-10-15: pets left
   in the dungeon are retrieved at the stablemaster, "Retrieve Lost Followers"). The waits read the
   state through the runner's guards, so a due potion is drunk. After a recall a missing pet is an
   urgent `pet_left_behind` juncture. **Said once** (since 2026-11-17, user: "More than once is a waste of time"):
   no "All Follow Me" again while our last pet command is one said within `tamer.FOLLOW_FRESH_S` 15 s and every pet
   is within 3 (`Team.together`); a pet out of reach still gets it again. Before, a planned leave said it twice
   beside Maus 3's and Tidal Tomb's gates, 1 s apart (the fought walk's end, then the gate's own). test_sim
   `test_gate_one_follow`.
   - **A survival leave with a melee monster on Logan: the pets fight it off first** (`HuntLoop.leave_hold`,
     `LEAVE_HOLD`, since 2026-12-20). A leave of severity attention (our hits, a pet's sake; not a hostile player's
     flight nor a time rift's) with an awake melee monster within its reach + `LEAVE_HOLD_X` (1) of Logan, not
     pacified, and a live pet in view (`Team.melee_near`; the reach is the swing's or the area hit's round it, a fin's
     spin 3): "holding the leave (<why>): the <type> 0x… N off; the pets on it first". The tick runs its fight meanwhile
     (`combat_step`, no pull: 'All Guard Me' with one on us, a potion, the vet supplies, peace, the stand-off and the
     retreat), up to `LEAVE_HOLD_S` (30 s): "leave held N s: nothing on us now; leaving" or "...: <what> still;
     leaving", then the leave with 'All Follow Me'; healed past the leave rule meanwhile, no leave at all. It holds too
     while the pets fight after a pet command said by hand within 30 s (`Team.user_said`). A melee monster follows at
     our pace, so a walk out takes it along with the pets called off it. Live 2026-12-20 12:21:38-49
     (hunt-20261220-115911-f669, Tidal Tomb level 3): the hits leave at 1/100 (38 after the vet supplies' finish), 'All
     Follow Me' with a greater frenzyfin 2 off and the pets at 96 and 77 %; it followed 2-7 off until the user's own
     'All Guard Me', then the pets did 1297 to it in a second (user: let the pets fight the attacking mobs). test_sim
     `test_leave_hold_melee`.
   - **No leave that isn't to survive walks off from a live pet** (`HuntLoop.gather_pets`, since 2026-10-31; user,
     after the 19:14:58 V* leave went without the pets fighting out of view: "you should fix whatever is causing us
     to leave the pets behind"; docs/NOTES.md "Tidal Tomb level 2: the leave without the pets"). Time up, the loot
     home, a walk's trouble, or a leave for a pet's sake with Logan at `--heal-at` or more and nothing on him: a live
     pet out of view or beyond 8 tiles first sends him back toward it ("time is up: Bussin out of view; back to the
     pets before leaving"; `Team.rejoin` to it, or to where it was last seen alive), then holds the leave with the
     care only (`care_step`: vet supplies, heal, stand-off; no target taken up) while their fight lasts, up to
     `GATHER_S` 90 s (at time up not past `--timeout` + 60 s). No way back within the route bound, nowhere to look, or
     out of time: "leaving without the pets (Bussin out of view): <why>" and a `pet_left_behind` juncture
     (attention), then the leave. Such a leave's walk out calls itself off instead of "... going on" ("leave called
     off at (x, y): the pets aren't with us (Bussin out of view); back to the pets"), and beside the gate after its
     10 s too. Unchanged: a hurt leave, a hostile player's, the dash within `GATE_DASH_R` of the gate, the walk in's
     teleporter dash (a simulator arm that gathered for our own hits too had 6 of 24 deaths within 3 min of such a
     gather at 5-10 hits; docs/SIM.md "Tidal Tomb: the leave without the pets"). test_sim
     `test_leave_pet_out_of_view`.
   - **Not into the pets' fight, and not past our own hits** (since 2026-12-11; live 00:28:43 Logan died on the
     stop's walk from his stand-off to Bussin on a combustive zoa; docs/NOTES.md "Tidal Tomb level 2: dead on the
     stop's walk back to the pets"). The pets apart all in view and one fighting (`pets_busy`): no walk back. The leave
     is held from where he stands with the care only ("time is up: Bussin is fighting, Bussin at 12; waiting out of
     their fight, then back to them"), then the walk once the fight ends, all within `GATHER_S`. The walk back stopped
     by its own stop (`gather_stop`: a hostile player, a monster on us, our hits under `--heal-at`): that tick runs the
     whole `combat_step` (heal, fight) with the leave held, instead of ending the tick on the stopped walk. test_sim
     `test_leave_pets_fight_in_view`, `test_leave_pet_hurt_held`.
   - **The walk back to the pets has a route bound** (`Team.rejoin`, since 2026-10-31): a route longer than twice
     the distance + `REJOIN_DETOUR_STEPS` 10 isn't walked; "Bussin: no walk round to it; 'All Follow Me' instead"
     (they come to us; `rejoin_why` tells `gather_pets`). test_sim `test_rejoin_detour`.
   - **Back to the pets out of the area hits** (`REJOIN_CLEAR`, built 2026-12-12, **off**: in the simulator it raised the
     damage on Logan, level 2 XP 16 runs 419 -> 572 an hour; test_sim `test_pets_fighting_hold` turns it on to keep it
     checked): with an area hit's reach round the
     pets (`area_zone`: an awake zoa's round the pet it targets) or an awake melee monster's keep, the walk back goes to
     the vet tile (`vet_tile`: within `--vet-range`, out of them, the least deep in the volley's far reach) by a route
     round them: "back to Bussin at (x, y) (12 tiles); to (x, y), out of the area hits' reach". Live 2026-12-12
     19:48:30-34 (hunt-20261212-192913-259c) the walk ended at (6850, 2029) with Bussin coming to 1 off it, in the astral
     zoa's reach round him, 87 -> 27 (test_sim `test_pets_fighting_hold`; the end tile is still fixed at the walk's start,
     a pet walking onto us after it isn't followed).
   - **Back to the pets out of a shooter's shot** (`Team.rejoin_shot`, `REJOIN_SHOT`, since 2026-12-19; run review
     hunt-20261219-133617-976d finding 3; P8, P10, P5): from out of the shot of an awake shy monster (a caster or
     shooter in war mode, `shy_threats` with every one: the zoas, the drowned mariner, the soulcatcher, the purger)
     whose shot reaches the pet, the walk back goes to a tile within `--vet-range` - 1 of the pet out of every such shot,
     clear of every area hit's reach (`area_zone`) and melee keep, reached by tiles out of the shots: "back to Bussin at
     (x, y) (12 tiles); to (x, y), out of the combustive zoa's shot". No such tile: no walk, "back to Bussin at (x, y)
     (14 tiles): it stands in the combustive zoa's shot, no tile within 4 of it out of that shot and the area hits;
     holding out of it" (once a hold; the vet walks stay `to_pet`'s and the dip's); after `REJOIN_SHOT_HOLD_S` 10 s
     held with no fight of theirs (`pets_busy`), or at once when it is the gather before a leave, "...; 'All Follow
     Me' instead (held 10 s, no fight of theirs)" / "(leaving)". A live pet below `--pet-leave-at`: the walk as
     before. Live 2026-12-19 13:40:28 "back to ScarletUOhansson at (6852, 2059) (10 tiles)" from 13 off an awake
     combustive zoa, out of its shot, ended at (6853, 2059), 5 off it and 1 off her: its scorch -34. Simulator, Tidal
     Tomb level 3, 80 runs: runs with a death 33 -> 25, value an hour +20 %, damage on Logan 419 -> 396 an hour
     (docs/SIM.md "Tidal Tomb: the walk back to the pets out of a zoa's shot (2026-12-19)"). test_sim
     `test_rejoin_shot_zoa`. **The way there too** (`REJOIN_WAY`, since 2026-12-27; run review hunt-20261226-093631-e5ea
     finding 3): the pet out of the shot but a tile of the walk to it in it, the same tile search, and the routes keep out
     of the shot for the walk; no such tile: "the way runs through the combustive zoa's shot, ...; 'All Follow Me' instead"
     at once with no fight of theirs. Live 2026-12-26 09:48:55 the walk back to the idle pets crossed an awake zoa's line:
     -29. test_sim `test_rejoin_way_zoa`.
   - **No approach while the pets fight** (`Team.fight`, `HuntLoop.pets_busy`, `PETS_BUSY_HOLD`, since 2026-12-12): a
     target they haven't engaged isn't walked to ("toward a target"), nor passed over, while they fight another; we hold
     with them (a skill at what they fight meanwhile). Live 2026-12-12 19:48:16 (hunt-20261212-192913-259c) after 'All
     Patrol' at an astral zoa the pets fought a biolumen shellpod 5 off it; the zoa, unhurt, wasn't `engaged`, and
     "toward a target: route 57 steps" took Logan 12 off them past an idle lighthouse shellpod and combustive zoa (test_sim
     `test_pets_fighting_hold`). HEAD 829ad9c walked too (8 approaches, each stopped within 2 steps by `front_stop`);
     since 88f6167 `front_stop` needs the pets within `--vet-range`, so the walk went 15 off.
7. **Leaving for the pets**: a pet below `--pet-leave-at`, or out of view for 30 s, or dead (a bonded
   ghost) for `RES_TRY_S` (30 s) with vet supplies in the pack (at once without). With a pet dead or
   gone the run never goes back in (`pet_down` juncture).
   - **A dead pet is vetted back** (live 20261014_221341: GraveRobber died at 22:35:53.1 and the channel
     Logan had begun finished 2.0 s later with "You are able to resurrect your follower.", 31 % hits,
     no gump; knowledge #11547: 80 Veterinary). At its death **no command**: the ghost comes back to us by itself, and
     'All Follow Me' would call the live pets off their fight and bring it, and the monsters on them, over to us (user
     2026-12-20, knowledge #17409: "alive pet(s) keep cycling back to the fight while dead ones automatically come to
     me for resurrection"; until then the runner said 'All Follow Me' at each death). The vet supplies for a ghost
     within `--vet-range`, a walk to one beyond it, no crawl walk meanwhile; back alive: "All Guard Me" **at once,
     before any step** (`Team.guard_raised`, first in `combat_step` and `care_step` after the weapon: "a pet raised:
     'All Guard Me' before anything else"): raised it is on follow, and on follow a pet neither fights nor keeps off
     us, so every stand-off, step off the tank or walk to a hurt pet brings it beside us into the area hits of what
     fights it. Live 2026-11-13 18:26:14-24 (hunt-20261113-164941-3212, Tidal Tomb level 2) the guard waited in care
     behind six such acts, the pets 1 off Logan, an astral zoa's volley and backlash and a razorfin's bleed on all
     three: dead with both pets (docs/NOTES.md "Tidal Tomb level 2: dead with the pets on follow after a
     resurrection"). test_sim `test_pet_res`, `test_guard_after_res`.
   - **Pets wiped twice at one group: no dip** (`Team.wiped`, `no_dip_end`; `NO_DIP_WIPED`, run review
     hunt-20261218-234847-ee7b finding 2; playbook P9, P26). A pet's group at its death is every monster in war mode
     within `WIPE_GROUP_R` (10) of it. A second pet death (either pet) at a group sharing a monster with one within
     `WIPE_WINDOW_S` (60 s): "pets wiped twice at the <types> in N s (<pet>, <pet>): no dip into its reach till they are
     healed (--pet-heal-at 95%) or after 45 s; the pets fight on" (a `hunt` / `no_dip` job event). No dip and no
     channel begun in the group's reach until every live pet is at its heal threshold with no ghost left, the group is
     dead or out of view, or `NO_DIP_MAX_S` (45 s) is up ("dips again after N s: <why>"). The pets stay on guard and
     keep fighting; the ghosts come to Logan and are raised there. Live 2026-12-19 at a greater frenzyfin + giant
     combustive zoa pair on Tidal Tomb level 3 Logan walked into the zoa's reach for every channel's finish (about 140
     on him in three minutes). **Until 2026-12-20 this was the regroup**: 'All Follow Me' and a walk 12+ off the group,
     the pets held on follow till healed (with `REGROUP_CLEAR`, `REGROUP_ON`, `REGROUP_RAISE`, `REGROUP_REACH`,
     `REGROUP_APART` refining its tile and walks). Live 2026-12-20 12:20:55-12:21:21 (hunt-20261220-115911-f669, Tidal
     Tomb level 3) five regroups in 26 s at a giant toxic zoa and a greater voidfin, each ended within 3 s by the
     zoa's shot on Logan from 13-18 tiles, each 'All Guard Me' after it sending a half-healed pet back to die (6 pet
     deaths in 44 s); the pets were still on follow when a greater frenzyfin walked in at 12:21:33 and took Logan to 1
     hit (docs/NOTES.md "Tidal Tomb level 3: 1 hit with the pets on follow"). The user overruled the regroup's
     principle (playbook P9). Simulator: docs/SIM.md "Tidal Tomb level 3: no 'All Follow Me' for the pets, the leave
     held (2026-12-20)"; test_sim `test_no_dip_after_two_wipes`.
     **And the visit is left** while `LEAVE_WIPED_N` (2) or more of that group are still awake (`LEAVE_WIPED`,
     `Team.leave_reason`: "pets wiped twice at the <types>, N of it still awake: leaving a losing fight"); since
     2026-12-23 only as the last resort, after the fall backs below. The cases:
     live 2026-12-20, Time Dungeon level 1 with Clicquot and Borealish. At 18:22:47 the pets were wiped twice at three
     greater earth elementals and Logan died at 18:23:29. At 18:44:13 they were wiped twice at an apostate captain, a
     soldier and two mages, and he died at 18:44:25. Simulator, 48 seeds, paired against off:

     | | off | on |
     |---|---|---|
     | Time 1 (AlaFlambe, Bussin): runs with a Logan death | 25 | 20 |
     | Time 1: banked a run | 42,843 | 50,144 |
     | Time 1: damage on Logan a run | 404 | 471 |
     | Time 1: pet deaths | 266 | 286 |
     | Tidal Tomb 3: runs with a Logan death | 9 | 9 |
     | Tidal Tomb 3: banked a run | 91,211 | 89,204 |

     **First a fall back and a regroup** (`WIPE_FALLBACK`, `Team.wipe_fallback`, `regroup_over`, since 2026-12-22; user:
     "the more sane thing to do in that situation would have been to fall back somewhere safer and regroup (res/heal the
     pets) before continuing on", after the 11:22 leave on TT 3 ran 220 steps past the level with FlUOrencePugh left
     behind): to `no_pet_tile`'s tile `NO_PET_R` (12) off each of the group still awake, our trail first, the pets on
     'All Follow Me' ("pets wiped twice: falling back to (x, y), 12+ off the <kinds>…; regrouping there"); then up to
     `WIPE_FALLBACK_HOLD_S` (45 s) there with the tick's fight and no pull (`combat_step`: the vet supplies raise and heal
     the pets, a potion, the stand-off out of a scorch, the cover out of a shot), over when every pet is alive at
     `--pet-heal-at`, the time is up, something is on us, a hit lands on us twice there, or one of the group comes within
     12 ("pets wiped twice: regrouped, the pets up; the leave goes on with them" / "regroup over (<why>)"; a
     `wipe_fallback` job event). Then the leave, "…; regrouped first", never called off as healed (`leave_called_off`:
     the group out of view isn't a fight won; without that the simulator looped leave/call-off to the run's timeout).
     Another survival reason (a hostile player, our hits) goes first. Simulator, paired against off:

     | | off | on |
     |---|---|---|
     | Time 1 (AlaFlambe, Bussin), seed 17: runs with a Logan death | 18 | 13 |
     | Time 1: damage on Logan a run | 409 | 296 |
     | Time 1: pet deaths | 234 | 155 |
     | Time 1: banked a run | 51,209 | 46,671 |
     | Time 1: runs ended at home with a pet dead ("not going back in") | 0 | 7 |
     | Tidal Tomb 3, seeds 17 + 117 (96 runs): runs with a Logan death | 11 | 12 |
     | Tidal Tomb 3: banked a run | 97,826 | 97,882 |
     | Tidal Tomb 3: fall backs | 0 | 5 |

     The TT 3 death more is seed 136's walk in on level 1 a visit later (a level 1 noughtilus), not the fall back. The 7
     Time runs ended with a pet dead at home (it died on the leave's walk after a short regroup, its ghost not raised
     before the recall) are the open issue.

     **Then the hunt goes on, no leave** (since 2026-12-23; the leave after the regroup above is gone). User, after
     hunt-20261223-232703-2cd5 left TT 3 at 23:37:47: "it was supposed to just regroup somewhere safe if possible and
     keep ressing the pets and sending them to fight mobs via "All Guard Me" to keep Logan from taking damage". After the
     regroup ("pets wiped twice: regrouped, the pets up; the hunt goes on" / "regroup over (<why>)") the hunt goes on
     from there. The group after us (one of it on us or within 12: `Team.wipe_chased`) calls for another fall back
     (`wipe_fallback_due`, "(fall back 2 of 3)"). The leave comes only when `WIPE_FALLBACK_LEGS` (3) fall backs at one
     group were made and it is still after us ("… still awake and after us through 3 fall backs: leaving a losing
     fight"); that one is never called off as healed. While a regroup holds, no step to see a bard target
     (`Team.regrouping`, `bard_step`): at 23:37:46 such a step, 2 tiles off the fall back's tile, put Logan 10 from the
     toxic zoa and ended the regroup after 3 s. test_sim `test_wipe_regroup_no_leave`. Simulator, 48 seeds, paired
     against the leave after the regroup:

     | | leave after it | hunt goes on |
     |---|---|---|
     | Tidal Tomb 3: runs with a Logan death | 9 | 7 |
     | Tidal Tomb 3: banked a run | 90,308 | 95,974 |
     | Tidal Tomb 3: damage on Logan a run | 199 | 184 |
     | Tidal Tomb 3: pet deaths | 43 | 41 |
     | Time 1 (AlaFlambe, Bussin): runs with a Logan death | 14 | 27 |
     | Time 1: banked a run | 45,572 | 37,515 |
     | Time 1: pet deaths | 171 | 212 |

     **Known cost: Time 1.** User decision 2026-12-24: Time Dungeon level 1 is not important and doesn't decide this
     rule, the runner does too poorly there to be used at all today; judge it on the dungeons played, such as Tidal
     Tomb 3. No tuning of `WIPE_FALLBACK_LEGS` against Time 1. Before Time 1 is hunted again, look at this rule first.

     **With a pet up again, the fight goes on where he regrouped** (`Team.pet_up`, since 2026-12-24). User: "it
     successfully falls back from a fight and gets the pets ressed, and then runs out past every mob on TT3 to leave via
     the crimson gate anyway". Live hunt-20261224-141006-5bb5 14:28:18-23: both pets raised at 14:28:19, but a giant
     kelpdweller 9 off (within 12) ended three regroups of 4-5 steps in 4 s, each next fall back's 'All Follow Me' took
     the pets off guard, and the third was the leave, 133 steps past the level's monsters. Now a group that follows him
     with a pet alive ends the regroup with 'All Guard Me' ("regroup over (…); a pet up: on guard, the fight goes on
     here"); another fall back, and after `WIPE_FALLBACK_LEGS` of them the leave, only with no pet up. The other survival
     leaves (his hits, the vet supplies, a hostile player) stand. test_sim `test_wipe_regroup_followed`. Simulator, Tidal
     Tomb 3, 96 paired seeds: 7 runs played differently, no Logan death in them before or after; 9 and 9 runs with a
     Logan death, 104,621 and 104,740 banked, 61 and 65 pet deaths. The simulator meets the case rarely: the next live
     "regroup over (…); a pet up" is what to look at. The echo by its arrival (next item), the hunt home's end on a
     patrol walk and the swashbuckler's rope from 9 (the last in both batches), the same 96 seeds: 9 to 8 runs with a
     Logan death, 104,740 to 106,245 banked, 65 to 64 pet deaths.
   - **...nor at an ally's monster or a brood whose maker is out of sight** (`Team.not_ours`, `kill_unseen`, since
     2026-12-25; the first in every dungeon). `all_kill` refuses both, and the rule asking (`lone_fight`) took the tick for
     an order sent: live hunt-20261225-113638-d3eb 12:20:46-12:21:25, FlUOrencePugh alone on an overseer called off as Lord
     Lutabor's, 1,884 such ticks, 39 s of no step and no other target. Now the tick goes on to the next rule. test_sim
     `test_time_scout_lone_kill`.
   - **Winterlands: no 'All Kill' rule repeats while the order wouldn't go** (`Team.kill_unseen`, since 2026-12-24).
     `all_kill` sends nothing at a monster no pet saw within `WL_PET_UNSEEN_S`, nor at one already on the pets after
     their 'All Guard Me'; the rules asked again every tick and nothing else had its turn. Live
     hunt-20261224-143106-ff17 14:44:14-33: "'All Kill' at a tree spirit" ~40 times a second, Logan standing 12 off it
     till it was dropped; the same under four rules' lines in most sessions since 2026-12-22. Now they hold and the walk
     toward it, the wait or a bard skill goes on. Simulator, 96 paired seeds: 32,720 to 33,161 points a session (+441,
     95 % interval ±655), 2 to 0 runs with a Logan death.
   - **Shot from afar with the pets idle beside us** (`HuntLoop.shot_from`, `SHOT_AT_US`; `Team.kill_idle`, since
     2026-12-24). User: "Logan stood there getting attacked by an arboreal outrider and did not 'All Guard Me' he just kept
     taking damage standing still". Live hunt-20261224-215418-906b 22:09:11-27: 'All Kill' at a boreal outrider didn't
     take, the pets came back to his side, off guard since; its harpoons (0x257B, 8 tiles, every 3.3 s, a bleed each) took
     him 100 -> 11. Three faults: its data said melee, so it was "on neither the pets nor us" and dropped after 15 s; the
     bleed held a new 'All Kill' and the log claimed the pets on guard; 'All Guard Me' had gone 0.6 s before the 'All Kill',
     inside its 8 s repeat gap. Now a monster whose shot goes at us is attacking us though its data say it doesn't shoot
     (10 s in war mode, 4.5 s else); with one on us, or a new 'All Kill' held back, the pets all within 2 of us and none
     beside it 2 s after an 'All Kill': 'All Guard Me' at once, past the gap ("... is on us and the pets stand idle beside us
     since the last 'All Kill': 'All Guard Me'"). The outrider's data are ranged now (winterlands_kb.json,
     `ranged_observed`, its bleed). Simulator, 192 paired Winterlands sessions: 8 played differently, runs with a death
     3 -> 2, points level (32,681 / 32,685); Tidal Tomb 3, 192 seeds: none differs. Counting every shooter's shot so, known
     casters too: 3 -> 5, not kept. test_sim `test_shot_at_us_guard`.
   - **Chased with the pets idle beside us** (`Team.idle_pets`, `IDLE_PETS_GUARD`, nightly 2026-12-25; the melee half of
     the above, run review hunt-20261224-215418-906b finding 1). Live 22:57:55-22:58:18 'All Kill' at a winterlands
     enforcer 10 off didn't take: the pets went into war mode for 0.2 s, out of it again, and came on to Logan's side; it
     hit him at 22:57:59, 58:02 and 58:06, a bleed each, 100 -> 17, the next command at 58:10. `kill_idle` took the pets
     within 2 of it for being on it, but they stood by him and so did it. Now only a blow counts (`pets_idle`: a number on
     it, or on a pet beside it, since the order), and the look comes before every step, also at one he has just stepped
     off (`HuntLoop.chaser`): 'All Guard Me' 0.2 s after its first hit in the replay, before: nothing in 7 s. Not a shooter
     or caster known by its type alone (the 3 -> 5 above). Simulator,
     Winterlands, 48 paired seeds: 17 differ, runs with a death 7 -> 6, value an hour 20,362 -> 21,011, event points 4.60 M
     -> 4.57 M, damage on Logan an hour 1,631 -> 1,667, pet deaths 7 -> 7, 19 such guards. Tidal Tomb 3, 48 runs: none
     came up. test_sim `test_idle_pets_chased`.
   - **Pet commands said by hand** (`Team.heard_command`). The server sends our own speech back (the 0xAE from our
     serial ~40 ms after the 0xAD): a pet command heard so within `SAY_ECHO_S` (5 s, by the event's arrival, not the tick
     that reads it: until 2026-12-24 a walk of more than 5 s made our own commands "by hand") of the same one said by `say` is its
     echo; any other was typed in the client by the user, and the pet state follows it ("the pets told "All Guard Me" by
     hand": on follow no more, the guard fresh). A hurt leave's walk out stops for one that isn't 'All Follow Me'
     ("the pets told "All Guard Me" by hand": called off, no 'All Guard Me' of ours over it), and the leave then holds
     while the pets fight (`HuntLoop.leave_hold`). Live 12:21:43 (same task) the user's 'All Guard Me' during the walk
     out went unnoticed and the walk left the pets 15 tiles behind, into a giant astral zoa's reach (-43). test_sim
     `test_hand_command`, `test_hand_guard_stops_leave`.
   - **No live pet and a melee monster coming on: out of its reach** (`Team.no_pet_flee`; `NO_PET_FLEE`, on since
     2026-12-19; playbook P7, P12, P26; run review hunt-20261219-203304-a3c8 finding 1). With a pet dead and none alive
     in view, not on a leave's own walk (it takes him away), an awake melee
     monster (in war mode, not a shooter or caster, not pacified) within its reach + `NO_PET_X` (2) of Logan, its reach
     the wider of its swing (`aggro.melee_reach`) and the area hit round it (`AREA_R`: a voidfin's spin 3), is answered
     before the stand-off and the care, unless a landing hit's step off is due: Peacemaking on the nearest first, once a
     walk (`NO_PET_PEACE`; "no live pet: Peacemaking on the <type> 0x… N off first"), then a walk with the ghosts on
     'All Follow Me' to `Team.no_pet_tile`: within 36 steps, 12+ (`NO_PET_R`) off each such monster, ranked by the
     awake monsters whose reach takes it, the area hits, the idle eyes, the steps, then our trail, the walk never nearer
     to one within its reach than he stands, and the Mover routing round each one's reach ("no live pet: the <type> 0x…
     N off; out of its reach to (x, y), 12+ off, out of every awake monster's reach[, on our trail]; the ghosts raised
     there"). A --leave-gate moongate, or on the walk in its next teleporter, within `NO_PET_EXIT_STEPS` (12) route steps
     with none of them within its reach of it and no farther than that tile goes first: the moongate by the leave ("no
     live pet: …; out by the moongate at (x, y), N steps"), the teleporter through it at once (`HuntLoop.no_pet_hop`). Clear
     of them the care's vet supplies raise the ghosts; a live pet in view again ends it. Still coming on after
     `NO_PET_LEGS` (3) walks, no tile and no way off, or no vet supplies to raise them: the visit's leave ("no live pet:
     … still coming on after 3 walks off it; leaving", "…; no vet supplies to raise them: leaving",
     `Team.leave_reason`). Live 2026-12-19 21:15:06-16.70 on Tidal Tomb level 2 both pets died at a
     combustive zoa and a voidfin; the then regroup fired but its walk never came (the stand-off's walks took every tick),
     and the stand-off's 4-6 step walks kept Logan 1-3 off the voidfin, then a second one: their strikes as they came
     up and their spins, 83 -> 0 in 1.6 s (docs/NOTES.md "Tidal Tomb: dead on level 2 with both pets down"). Simulator:
     docs/SIM.md "Tidal Tomb level 2: dead with both pets down (2026-12-19 21:15)"; test_sim `test_no_pet_flee`.
   - **The pets alive, but none in hearing** (`tamer.PET_AWAY`, `Team.away_flee`; built 2026-12-27, **off**:
     docs/NIGHTLY_TODO.md reviews-20261226-morning; playbook P7, P26; run review hunt-20261226-071931-1884 finding 2). With
     no live pet within `PET_AWAY_R` (14, a command's reach) for `PET_AWAY_S` (3 s), an awake melee monster of nobody
     else's on Logan (its reach + 2) or coming at him within 10: Peacemaking on it when it is on him, then the walk to the
     nearest live pet, in view or where last seen, till one is within 12, when the way goes no nearer an awake monster and
     through no idle one's sight; else out of its reach as above. 3 walks at most till a pet hears him again; it never
     calls a leave. Not on a leave's walk, nor in the Winterlands. Live 2026-12-26 07:26:12-19 both pets fought 23 tiles off
     out of view, none dead, so the rule above did nothing: 100 -> 0. test_sim `test_pets_out_of_hearing`.
8. **Kills**: the engaged target, and any mob the pets fought (in war mode next to a pet that was
   hurt, or engaged) that dies within 60 s; their corpses are looted like the mage's. A target that
   leaves the view alive (0x1D without the 0xAF of a death) is no kill: a shade wolf's stealth
   mid-fight; the pets are put back on guard, and its death within 30 s still counts.
   **What's looted** (user 2026-10-15, first "only loot gold, gems, instruments, and high-value loot like
   cores, maps, distills, etc. I wouldn't grab reagents or scrolls or heavy magic armor/weps"; then, after
   that whitelist left research materials, "quite valuable", in a corpse at 20:55:18: "it's probably better
   to just _not_ take the regs scrolls and armor/weapons"): with the pets style (`--no-loot-all`) gold
   first, then everything but reagents (graphics 0x0F78-0x0F91), spell scrolls (0x1F2D-0x1F72,
   0x2260-0x227C, or "scroll" in the name) and anything worn other than jewellery (a tiledata layer
   outside ring, talisman, necklace, bracelet, earrings: weapons, shields, spellbooks, armour, clothing)
   and Outlands' own weapon and armour art, which tiledata marks Wearable on layer 0 ("unidentified cestus" in the
   client; since 2026-10-17, the user: "I don't really loot unidentified items much since they're heavy. I just loot
   the instruments"), and ore of any metal (0x19B7-0x19BA or "ore" in the name, hued or not; since 2026-12-20, the
   user: "stop looting ore from mobs (it's picking it up from greater earth eles)")
   (`combat.worth_looting`; `--loot-keep WORD` takes an item with that word anyway); the rest stays in
   the corpse. **Outlands' hued valuables on those graphics are taken** (user 2026-10-17, all three left live
   in 20261017_110506): an arcane scroll (a pink blank scroll, 0x0EF3 in hue 2609), a blood aspect core (0x0F91,
   the wyrm's heart graphic, in hue 2087), a skill scroll (0x227A "scroll of calling" in hue 2291): any hue but
   0 on a reagent, spell-scroll or blank-scroll graphic, or "arcane scroll" / "aspect core" in the name
   (`combat.worth_looting`, test_combat.py). **Weight**: an item that would bring us
   within 10 stones of the limit (`LOOT_WEIGHT_MARGIN`; tiledata weight, gold ~0.01 a coin
   [INFERENCE]) is left; at the limit looting stops until the weight drops. A gold pile that doesn't fit doesn't stop
   the corpse's lighter items (since 2026-12-18: the gold comes first, and live 21:22:14 on Time 1 at 427/450 its
   28 stones ended the loot and left an arcane aspect core, 8k and 1 stone, on the corpse; the user looted it by hand;
   test_loop_hunt `gold_no_room_core`). Live 20261015_181807 the
   take-everything loot reached 471/450 and Logan couldn't move. The weight limit is the world model's
   `self.stats.weight_max` (`loop_hunt.weight_max`): until 2026-10-28 the guard read a top-level `weight_max` that
   doesn't exist and never fired; live 2026-10-28 20:08-20:09 Logan looted four corpses on the leave's walk from
   447/450 to 462/450, and the server refused every step ("You are carrying too much weight and are unable to move").
   **Over the limit anyway, gold is dropped** (since 2026-10-28; user: "Have it drop gold when its overweight"): the
   Mover's walk checks before each step (and on a denied one) whether we are over (`Mover.overloaded`: the state's
   weight above `weight_max`, or the server's "You are carrying too much weight and are unable to move" since the last
   step) and calls the runner's `drop_gold` (`Mover.unload`): from the largest pile in the pack, enough coins to come to
   `weight_max - 1` at `combat.GOLD_WEIGHT_PER`, lifted and dropped on our own tile ("overweight (462/450): dropping
   1300 gold at our feet so we can move", then "dropped N gold: weight W/450"; `gold_dropped` in the totals and a
   `gold_dropped` job event), then the walk plans again; still over, it drops more. No gold: the steps go out and
   their denials count as before. test_mover `test_overweight_unload`, test_loop_hunt `overweight_drop`.
9. **Never a pet's release or transfer** (user 2026-10-12: the pets are expensive): the commands
   are a fixed list (`tamer.COMMANDS`: All Guard Me, All Follow Me, All Kill, All Stop, All Stay,
   All Come), Razor-shaped (`actions.razor_say`), and anything matching `release`/`transfer` is
   refused by the runner and by `ctl act say` / `ctl act menu_pick`.

**Aggro** (`aggro.py`; user 2026-10-13: "positioning and managing aggro is the number one most
important thing in dungeon PvM in Outlands"). Line of sight is `los.Sight` (ServUO's rules, checked
live), monster z from the map surface, aggro range per type as the captures measured it (`aggro.aggro_range`,
mausoleum.json `aggro_observed`: 10, the shadow minion and the calamity too since 2026-10-29; 210 of 211 wakes at 10
or less, 102 idle monsters in our sight at 11-13 for over 5 s; the user first "12 or 13", then "smaller than 14"). **Whoever it sees
first** (user 2026-10-15: "Any mob that 'sees' Logan before it sees a pet is going to aggro on him
directly and that's pretty much a death sentence with this build"): a tile is scored by the idle
monsters that would see us there before a pet (`View.first_on_us`: in range and sight, no pet nearer
them), so the reposition, the spacing off the tank and the retreat pick tiles out of their sight or with
the pets between; the pull spot steps back so the pets, a tile or two behind us, end up between us and
what comes.

**Corpse purgers, blightmares and the standing casters** (`aggro.shy`: since 2026-10-26 any mage or ranged AI in the wiki
data from difficulty 60 up, plus the shadowguard: on the Mausoleum the purger, the blightmare, the master and insane
reanimators, the banshee, the shadow minion, the calamity, the fleshweaver and the muddled vampire hunter; on Tidal
Tomb the drowned mariner and buccaneer, the soulcatcher and every zoa (user: they are "conceptually similar to the
ranger attackers and casters in Mausoleum 3"; docs/SIM.md "Level 2's shooters"); since 2026-11-09 Shadowspire's mud,
golden, iron and crimson gargoyles, meleemages whose spray reaches 12 (user: "we keep taking the first shot to the face
from crimson gargoyles, iron gargoyles"; docs/NOTES.md "Shadowspire Cathedral: the first live run"); since 2026-12-13
Mount Petram's watcher and broken idols, mages of difficulty 45 and 37 that stand round level 1's north strip and cast
and volley from 5-12 tiles (live 20:17:08 Logan waited for the pets in all four's shots, dead; docs/NOTES.md "Mount
Petram: dead to the idols at level 1's strip"). User 2026-10-26: "I
keep the pets
between me and mobs so mobs
aggro on the pets ... I avoid being sighted by hostiles"; his fight of the reanimator's room with "All Patrol" from out
of sight against two deaths there where they saw Logan first, docs/NOTES.md "How the user plays the casters and
purgers"; user 2026-10-17: "We're frequently getting diseased by the corpse
purgers"; the blightmare since 2026-10-21, after two live deaths in its spells and Spellblight disease from 10-12 tiles
at its spawn (5243, 687), docs/NOTES.md "Dead in a blightmare's reach again"): they shoot from where they stand, and
about 2 s after one of us comes into their range and sight (never under 1.5 s live) they take the nearest of us in
their sight then, not the first seen (measured 2026-10-29, docs/NOTES.md "Shooters' and casters' first target"); their
barrage or spells reach us wherever the pets stand. None is held for (none comes on to the pets in time).
**The step-in** (since 2026-10-29; user: "'All Guard', walk up, then walk away from the mob slightly so the pets end
up between Logan and the mob"; `tamer.Team.step_in`, `step_back`, `step_in_watch`): one idle shy monster, nothing
fighting, the pets on guard and with us ('All Guard Me' first if due), and not one whose hit on a pet reaches 3 or more
round it (the zoas, the purger, the master reanimator: their patrol stays, `STEP_IN_AREA_MAX`). Before the step into
its sight the runner plans the walk up (up to 4 steps) and the step back; the steps and turns after the onset must fit
in 1.5 s less a 0.75 s margin at 0.2 s each (`WAKE_FLOOR_S`, `STEP_IN_MARGIN_S`), and the tile back has a pet a tile
inside its range and sight (the pets followed step by step) with Logan out of its sight or a clear tile (Euclidean,
`STEP_IN_GAP`) farther than that pet; not into an area zone, fire, or another idle monster's sight. The steps go out
without a route planned between ("step-in on the soulcatcher 0x… at (x, y): up 2 steps to (x, y), back to (x, y) in 3
steps, out of its sight, Bussin in it" / "…, AlaFlambe nearer by 1.4"); the runner then holds there until its first
act lands ("step-in: the soulcatcher 0x… took AlaFlambe 6.0 s after the step-in"; or on us, gone, 10 s with no act),
out of an area hit's zone first, and fights as before. **The hold also ends once it is in war mode with the fight
visibly on** (`STEP_IN_FIGHT`, since 2026-12-19; run review hunt-20261219-161551-c22a finding 2; P0, P20): a number
on it since the step-in with a live pet within `PET_REACH`, or a pet in war mode within `STEP_IN_FIGHT_R` (2) of it
("step-in: the chaos knight 0x… in war mode, a number on it, 2.1 s after the step-in; the hold ends" / "…, FlUOrencePugh
at it in war mode, …"). A miss on a pet left the hold to its 10 s with the pets already on it (live 16:19:19-24 the
chaos knight took -152 … -581 and the Discordance came at 16:19:27; 6 such timeouts that run). The 10 s stays for one
awake with no pet near it; not in the hold apart from the pets (its first hit's wait). Simulator: docs/SIM.md "Aegis
Keep", "The step-in's hold once the pets are on it". Two step-ins at one monster with no kill, then not again. When the
walk has already brought us into its first sight, the same plan from there (`step_back`). No such tile ("no step-in at
the … : no step-back tile within 3 steps"): the back-off below. Simulator (docs/SIM.md "The shy monsters' wake, and
the step-in"): level 2 runs with a death 21 -> 19, pet deaths 326 -> 264, Maus 3 damage on Logan -10 %.
An advance (patrol, approach) stops on a step into an idle one's sight before the
pets ("a corpse purger would see us", "a blightmare would see us"; the crawl then patrols elsewhere), and the runner
steps back (up to 3, out of its sight first, then, with `--patrol-pull`, to a tile from which a patrol spot is in
reach, else farther from it, the pets within vet range; `Team.back_off`: "back to … out of its sight, in reach to send
the pets at it"). Until 2026-10-25 a back-off from a purger seeing us at 11 went to 14, where no spot 1-2 from it was
within 11 of us, so no patrol went out and the crawl walked away (live 15:57:40; 30 of 38 such back-offs 10-22..25 had
none); spots 3 off (the demo's) now reach from 14 (docs/NOTES.md "Backed off from a purger, never patrolled at"). One
backed off from is kept off for 60 s (`Team.kept_off`, `KEEP_OFF_S`): its sight is a crawl danger zone (no waypoint
near it, routes bend round, not sought; live 2026-10-18 12:05:09-25 the patrol and an approach walked back into a
purger four times, then its barrage). **Before the step** (since 2026-12-16 evening, `tamer.AHEAD_STOP`,
`Team.shy_ahead`): for a shy kind the step-in doesn't take (`step_kind` false: its hit on the pet it takes reaches
round that pet, the hierarch's channel; the purger), the stop comes a tile early, when the walk's next route tile is in
its first sight and ours isn't ("holding here: a hierarch ahead would see us"), outside fought legs, so the patrol,
the corpse walk and "patrolling elsewhere" never step in; it is kept off from then (`kept_off`). While one is kept
off, the crawl chooses and seeks only waypoints it reaches without its sight (`Crawl.kept_tiles`, as the awake
shooters' `shot_tiles`), the Mover's routes cost its sight tiles (`avoid["kept"]`), a waypoint whose way stopped
before it rests 60 s, and the monster the patrol sought there isn't sought again for 60 s (`Crawl.seek_off`; before,
seek took it again at once: live 17:38:24-28 three times, the simulator several times a second). No way round
(no such waypoint, or a second waypoint's way stopped at once from the same tile): "crawl: every way on ... runs
through the sight of the idle hierarch we keep off; going on", and the walk goes into its sight as before
(`Team.ahead_through`; also after `AHEAD_REPEAT` 3 stops at one with no kill between). Live 2026-12-16 17:38:24-28
and 17:46:44-51 (hunt-20261216-173348-4685, -173934-4085) the patrol and the corpse walk stopped only on the tile in
an idle hierarch's sight, backed off, and went again, three and four times, until it woke on Logan: dead both times.
Simulator (docs/SIM.md "The Ossuary: the stop before an idle hierarch's sight"): Ossuary level 3 runs with a death
15 -> 8 of 192; test_sim `test_hierarch_sight_ahead`. **A leg that must arrive** (`walk_in_fought`: the walk in with `--fight-via`,
the walk to the moongate after `--leave-via`, the oxygen legs) backs off from one idle shy monster 3 times
(`tamer.BACK_OFF_REPEAT`) with no kill between, then goes on past it (below). **The pass** (built 2026-10-29 evening,
**off by default since 2026-10-30**, `tamer.PASS = False`: the user's choice after the career batches' death rise
below; `test_walk_in_fought` turns it on; `Team.pass_by`, `pass_plan`) would instead plan one walk of up to 12 steps and turns (`PASS_WALK`) from where we stand with the
pets followed step by step, as the step-in's: its clock runs while one of us is in its range and sight (its onset; it
stops when none is), Logan's steps in its sight with no pet a tile nearer end within the step-in's budget after each
onset, and the walk ends out of its sight, or a tile farther from it than a pet, with a pet in its range and sight.
The steps before the onset go first, the pets close up there (2 s at most, `PASS_SETTLE_S`) and it is planned again
(3 times at most, `PASS_ROUNDS`); then the rest, and the step-in's hold till its first act. With its clock already on
us and no such walk, one more back-off and the pass from there. The step-in's conditions hold (`step_ready`: its
kind, the pets with us and on guard, 2 tries). Log: "pass by the drowned mariner 0x…: 4 steps to (x, y) before its
range and sight, the pets to close up there", "pass by the drowned mariner 0x… at (x, y): 3 steps to (x, y), its
onset at step 1, out of its sight, Bussin in it" (or "…, GraveRobber nearer by 1.1"), "no pass by the … with its
clock on us: back off, the pass from there", then the hold's "step-in: the … took Bussin 3.1 s after the step-in".
No such walk: on past it with the pets on guard as before ("…: backed off from the soulcatcher 0x… 3 times with no
kill and no pass by it (no walk by it within 12 steps); going on past it with the pets on guard"; `Team.faced`, until
a kill or the leg's end). Going on past, the pets trail 1-2 tiles: level 2's drowned mariner beside the way to level 3
woke with Logan 1 tile off it and both pets 1.4, a near tie that goes 2:1 to him (`test_walk_in_fought`). Live
2026-10-29 18:13:23-18:14:28 the oxygen leg to level 2's stairs and the back-off undid each other 18 times, the
soulcatcher between them and its 'All Patrol' refused (docs/NOTES.md "Tidal Tomb: the oxygen leg's back-off loop").
Not on the hunt level at the 4th back-off, where the crawl repeats them too: there the simulator had more deaths with
it. On the hunt level instead after `tamer.BACK_OFF_HOLD_S` (10 s since 2026-12-12; 120 s from 2026-11-25) of
back-offs from one idle shy monster with no kill between (the clock starts again after `KEEP_OFF_S` without one):
"crawl: backed off from the soulcatcher 0x… N times with no kill and no pass by it (held 10 s on the hunt level); going
on past it with the pets on guard" (live 2026-11-25 00:07-00:17 an idle soulcatcher on the stairs south of level 2's
arrival nook held the crawl 10 min, ~490 back-offs; 2026-12-11 23:42:39-23:43:30 the same stairs, another player's
party fighting by the arrival, 20 back-offs; test_sim `test_back_off_hold_nook`; docs/SIM.md "Tidal Tomb: the nook's
idle soulcatcher"). The user cut it to 10 s for the time it wasted (docs/PLAN.md "The back-off hold cut to 10 s").
An **awake** shooter in such a leg: the walk stops on a step into its shot ("holding here: an awake soulcatcher would
see us") and the cover walks back out of it; after 3 covers from it (`tamer.COVER_LEG_REPEAT`) with no kill between,
on past it with the pets on guard ("oxygen: to the teleporter up at 6943,2004: out of the awake soulcatcher's shot 3
times with no kill; going on past it with the pets on guard"; `Team.cover_leg_over`, `faced`). Live 2026-12-12
15:06:58-15:07:54 the two took turns 12 times in 56 s at 470+ s under water (docs/NOTES.md "Tidal Tomb level 2: an
oxygen leg's stop and the cover took turns by an awake soulcatcher").
**The same monster again** (since 2026-12-27; playbook P5, P10; run reviews hunt-20261226-081758-9dad finding 2 and
hunt-20261226-093631-e5ea finding 3), each a switch: the back-off's clock is each monster's own
(`tamer.BACK_OFF_EACH`, `Team.back_due`), and one the last back-off got out of the sight of is backed off from at once
when it sees Logan first again; the stop in an idle one's first sight ends only when the walk's next tile is out of that
sight or farther from it (`tamer.WAY_OUT`, `Team.into_sight`; not for one the back-off finds no tile from); and a fought
leg's routes go round the sight of the ones backed off from for `KEEP_OFF_S` (`tamer.LEG_ROUND`, `Team.leg_round`, as the
crawl's `kept_tiles`), through it only with no way round or once faced. Live 08:19:58 the step back from a combustive zoa
used up the one clock, the drowned mariner that saw Logan a second later got none and he ran five tiles past it 9 off,
the pets 2 behind: awake on him, -16. 09:48:51-53 the leg went back onto the tile it had backed off from and woke the zoa.
Batched with the night's other rules (docs/SIM.md "Tidal Tomb: the run reviews of 2026-12-26"). test_sim
`test_back_off_each`, `test_leg_round_zoa`.
Simulator
(docs/SIM.md "The shy monsters' wake, and the step-in"; three 144-run blocks of level 2): a mariner's or
soulcatcher's wake on Logan within 2.5 tiles 152 -> 118, damage on Logan -3 %, his deprivation -10 %, pet deaths 796
-> 746, but runs with a death 56 -> 71 (with no memory carried between runs 13 -> 13, the runs that differ 3 -> 3).
**Awake**, its reach is a crawl danger zone while it stays in war mode (12 for
the blightmare, `tamer.CASTER_R`; 13 for the purger, `RANGED_R`): no waypoint within 2 of it, routes bend round, a
patrol toward a waypoint there picks another ("crawl: keeping out of the reach of the awake blightmare at …", "… is
near a creature we avoid now; choosing another"; live 2026-10-21 18:21:09 the patrol went on toward a blightmare that
had cast at Logan from 12 two seconds before, 12 -> 10 tiles, dead). The same for an **area hitter passed over**
(`tamer.AREA_R`: a reanimated daemon 6, an apparition 3) while it is awake and skipped: its reach is a crawl danger zone
("crawl: keeping out of the reach of the passed-over reanimated daemon at …"; live 2026-10-23 23:29:34-23:30:19 the
patrol went on to a waypoint 3 tiles from a dropped daemon, its bone burst came and the stand-off took Logan back out,
six rounds; test_sim `test_patrol_off_passed_over_area_hitter`). Since 2026-12-19 **any awake monster passed over**
(`crawl.PASSED_KEEP`): one with no area hit is a danger zone of `PASSED_KEEP_R` 3, a patrol toward it drops its goal
at its tile ("crawl: the monster 0x… we patrolled toward is passed over; not on to (x, y)", that waypoint rested as long
as the skip), and no monster within `PASSED_NEAR_R` 10 of it is sought (the room round another player's fight is
theirs, and the walk to it passes that fight). Live 2026-12-18 22:55:42 the patrol went on to the tile of an apostate
captain another player's widow fought, 2 off it, and the steps off the tank from there woke the room behind it; dead
22:57:08 (docs/NOTES.md "Time Dungeon: the apostate room pulled at once"; test_sim `test_time_passed_over_patrol`). An
approach stopped by such a monster ("would
see us": a shy one before the pets, a never-aggro one) passes its target over for 60 s (`Team.approach`; the
simulator's runner backed off, approached the same way and held again within 1-3 s, 7 times an hour); one that comes
on is fought. Never an approach to an idle shy monster, no bard skill on one the pets haven't hurt and that isn't on
us, nor a provocation of one (our skill draws its aggro; once the pets fight it the skills go, as the user's
Discordance in the demo). A walk to a hurt pet stops on a step into an idle shy monster's sight before the pets.
Ranged monsters in war mode count as casters for the reposition (out of their sight within 13, even mid-channel); from
a shy one a step out of its reach counts too (13 tiles from a blightmare), though it still sees us there.

**A melee monster by a planned walk's way** (the planned walk to the leave gate; since 2026-10-30): the
same step back from its onset, so a pet is the nearest of us when it wakes (`HuntLoop.idle_ahead`, `lead_pets` with
`Team.step_plan`; "In and out of a dungeon": "The pets first by an idle melee monster"). Whom a melee monster takes
at its wake is the simulator's rule (the nearest it sees, Chebyshev, a pet on a tie) [INFERENCE: measured only for
the shy ones].

**An awake one on someone else is walked past** (since 2026-10-24; user: "Logan keeps getting stuck in a loop 'Out of
the <mob>'s shot' when a purger or blightmare is fighting someone else", then "We can just walk past when one is
fighting someone else"; live 19:01:21-19:02:07 nine rounds at a purger on Gix's pets in the corridor, 19:02:36-55 five
at a blightmare). One in war mode with another player or his pets beside it (`Team.elsewhere`), and neither on us nor
on a pet of ours (`attackers`, `pet_attackers`), isn't a shot to keep out of (`Team.shy_threats`): no cover from it,
no stop at its shot's edge, the patrol goes on past (its reach still bends routes: a soft crawl danger zone). In
reach and in sight it gets "All Kill" as any monster on someone else does. Every other awake one is fought by the
pets (on us: "All Kill" at once, below; on a pet: the guard; an idle one: "All Patrol" at it, `Team.patrol_pull`);
these rules only keep Logan's own tile and walks out of its shot while they do:
- **The patrol picks only waypoints it reaches without stepping into its shot** (`Crawl.shot_tiles`, the floor BFS
  with them blocked; seek's monster in view too). None left but through it: "crawl: every way on runs through the
  awake corpse purger's shot; waiting out of it", until the pets kill it, it leaves or calms, for at most
  `crawl.SHOT_WAIT_S` (60 s; since 2026-11-22) with no kill and nothing on us. Then "crawl: 60 s out of the awake
  soulcatcher's shot with every way on through it and no kill; going on past it with the pets on guard":
  `Team.waited` leaves it out of `shy_threats` (the cover, these two rules) until the next kill or until it hits one
  of us, and then the fight takes it. A shooter that hasn't held us for `SHOT_WAIT_GAP_S` (60 s) starts its count
  again. Live 2026-11-22 a soulcatcher on the stairs south of level 2's arrival nook stayed awake 9 minutes with
  Logan 14 off and out of its sight, and the wait had no end (docs/NOTES.md "Tidal Tomb level 2: stuck in the arrival
  nook by an awake soulcatcher"; test_sim `test_shot_wait_nook`).
- **An advance stops on a step into its shot** (`Team.pull_check`: "an awake corpse purger would see us"): the patrol
  rests that waypoint for 60 s (`crawl.AWAKE_SHY_REST_S`) and goes elsewhere; an approach to another target passes
  that target over. Simulator check 2026-10-24: an awake purger on a pet is killed in 14.5 s, the same as before
  these rules.

- **...on the last tile out of it, not the first in it** (`tamer.SHOT_STOP`, `Team.shot_ahead`, since 2026-12-27;
  playbook P2, P16; run review hunt-20261226-093631-e5ea finding 2): with nothing else holding him, the walk stops a step
  before an awake shy monster's shot ("holding here: an awake drowned mariner a step on would see us"), for
  `SHOT_STOP_S` 10 s from the first such stop with no kill between, then into it and the rules above as before; and a step
  before the reach round another player's fight that the routes find no way round ("an awake astral zoa on <player> a step
  on would see us"), for `THEIRS_STOP_S` 20 s, then on by them. A fought leg waits there without planning the walk again
  (`Team.shot_hold_on`). Live 09:47:39-50 Logan stood 11.5 s on the first tile inside an astral zoa's volley round a blue
  player, -33. test_sim `test_their_zoa_first_sight`.

**A pet beside a monster on someone else isn't fighting** (`HuntLoop.pets_busy`): guarding pets keep war mode on, so war
mode beside it counts only when no other player or pet of theirs is at it (`Team.elsewhere`) or a pet of ours swings
at it; live "GraveRobber is fighting" stopped every patrol within 2 of Gix's fight. test_sim
`test_walk_past_purger_on_another`.

**The pets fighting from range are fighting** (`HuntLoop.pets_busy`, `pet_on`, since 2026-12-13): a monster in war mode
the pets are on (`Team.engaged`: hurt within 10 s, a live pet within 12) with a pet in war mode on its floor within 12
holds the patrol ("crawl: not patrolling yet: Bussin is fighting the master reanimator 6 off") and is a fight of ours
to the stuck pet's 'All Follow Me' (`Team.rejoin`); before only war mode within 2 or a monster beside a hurt pet
counted, and the casting pets stand 4-12 off. Such a monster we had passed over (`HuntLoop.skip`) is ours again: "the
pets are on the passed-over master reanimator 0x...: its pass-over ends; ours to fight" (the pass-over ended only for
one on us or beside a hurt pet). Live 2026-12-13 00:08:48-54 (Maus 3) the pets cast at a passed-over master reanimator
from 4 off, 'All Follow Me' called them off it and the crawl patrolled 73 steps away (docs/NOTES.md "Maus 3: the pets
called off a master reanimator they fought"); test_sim `test_pets_fight_from_range`.

**The pets' hits on it count on any floor** (`HuntLoop.pets_busy`, `pet_on`, `war_foes`, `pets_locked`, since
2026-12-18): a monster in war mode with the pets' own hits on it (`Team.pets_hurt`: a number on it within 10 s, a live
pet within 12, in no provoked pair of ours) and a pet in war mode within 12 is their fight whatever the floor checks
say: neither Logan's floor (`on_our_floor`, from his tile) nor the pet's (`pet_reaches`, the map surfaces within 10)
drops it, and a pet beside it isn't locked off it (`pets_locked`, `Team.unlock`). So the patrol holds and the stuck
pet's 'All Follow Me' (`Team.rejoin`) never calls them off a monster they are hitting. One on another player's side
(`Team.elsewhere`) still isn't ours unless a pet swings at it, and with no hit on it the floors rule as before (the
black cat under the wall top, the insane reanimator over GraveRobber). Live 2026-12-18 21:09:41-59 (Time Dungeon level
1) the pets cast at an apostate scout up a land slope 7 off and 21 z above them, its hits 100 -> 55, Logan 9 off them
and 18 steps from it: both floor checks dropped it and 'All Follow Me' called them off it (docs/NOTES.md "Time Dungeon:
the pets called off the apostate scout"); test_sim `test_time_scout_uphill_fight`.

**Out of a shy monster's shot first** (`Team.cover`, since 2026-10-22; user 2026-10-21: "All you really have to do for
disease casters like corpse purgers and blightmares is stay out of their aggro range and patrol the pets into them. If
the pets are busy fighting something else just stay out of their aggro range or keep the pets between us and the
mob"). An awake purger or blightmare that sees us within its reach (12 / 13), not one on someone else (above): walk (up to 8 steps, at most every
2 s, mid-channel too) to the nearest tile out of every such shot, out of area hits and fire, the fewest idle eyes
first: "cover: the corpse purger shoots us here; to (x, y), N steps, out of its shot". **The way there too** (since
2026-11-01): the tile is one reached in up to 8 steps by tiles all out of area hits and fire, and the walk takes the
Mover's danger zones of those reaches (`Team.around_areas`); with no such tile there is no cover walk (live 14:32:36 the
cover to (6911, 2041) walked 1 off the pets an astral zoa fought, -43, dead: docs/NOTES.md "Tidal Tomb level 2: dead on
a cover walk past the pets"). **Never onto or through another mobile's tile** (since 2026-11-03; our pets' tiles aside:
they don't block): a step into a monster's or a player's tile is a shove, which needs full stamina, and a hit under fire
takes a stamina point; live 23:20:59 the cover chose (5511, 652), the tile a Discorded abomination stood on, the step
was refused (Entangle, then the shove at 24/25) and Logan stood 6 s at (5512, 652) in the insane reanimator's shot, 47
-> 8 (docs/NOTES.md "A cover onto an abomination"; test_sim `test_cover_not_onto_monster`, `sim/fight2321.py`).
**A short way a mobile cuts** (since 2026-12-05, `agent_link.DETOUR_WAIT_*`, every Mover walk, a flight's included):
a step refused below full stamina on a walkable tile (a shove into a mobile the world model may not show yet) gets a
stamina potion at once and the short way again (a way round wins only when at most 3 steps longer): "move 6 from (x, y) refused at stamina
24/25 (N total); trying it again". With no potion, a refused step or denied shove that leaves only a route longer than
2x the way through plus 10 steps waits up to 10 s for the way to clear before it takes the detour: "a 210-step
detour from (x, y) round a mobile on the 11-step
way; waiting up to 10 s for the way to clear". Live 22:44:34, a mummy on the one-tile way 11 steps from Ossuary level
2's gate sent the red flight 210 steps back through lich magi, and Logan died (docs/NOTES.md "The Ossuary: dead on a
210-step detour 11 steps from the gate").
**Held by the pets, but not from a disease shooter** (`tamer.COVER_NEAR_PETS`, since 2026-11-06; user: "Test it for the
whole hunt", then "Everything but purger/blightmare"): the tile is within --vet-range - 1 of every live pet in view (no
farther than now from one already beyond); with none out of the shot there is no walk, "cover: the calamity shoots us
here; no tile out of its shot within 4 of the pets; staying by them" (once for those shooters), and care goes on (vet
supplies, spacing, the reposition). When a corpse purger or blightmare (`aggro.SHOOTERS`) is among those shooting us,
any tile out of the shot as before: "... out of its shot (a disease shooter: not held by the pets)". Live 2026-11-05
23:37 three covers from calamities and an insane reanimator took Logan 20 off the pets, dead there (docs/NOTES.md "Dead
on Maus 2's walk in (2026-11-05 23:37)"); held by the pets in a purger's shot too, Maus 3 batches lost 2 -> 12 runs with
one in the last 15 s; with the exemption 2 -> 0, deaths 13 -> 11 of 392, Tidal Tomb level 2 13 -> 8 of 96 (docs/NOTES.md
"The cover by the pets, tried for the whole hunt"). **Nor while their shot is taking our hits** (`tamer.COVER_HURT_FREE`,
since 2026-12-14): below --heal-at with a hit on us within `HIT_ON_US_S` 5 s, any tile out of the shot within
`COVER_STEPS`: "... out of its shot (under fire at 56/100: not held by the pets)". The pets beside us at 94-100 % need
no vet supplies while three casters aim at Logan: simulator, Ossuary level 3, 12 of 14 deaths in the pillared hall
north of the arrival came so, "The pets are fighting a phantasm" through a hierarch's spell and its six ticks (docs/SIM.md
"The Ossuary: level 3 against Maus 3"). On the live 23:37 layout (`sim/fight2337.py`, 96 seeds) deaths 1 -> 0, runs
under 20 hits 25 -> 1, the farthest from the pets 4 -> 9 tiles (median; live 20, in three covers). The shooters a leg
faced or the crawl waited out of stay left out as before. test_sim `test_cover_by_pets`, `test_cover_disease_not_held`.
**Out the far way from a shooter the pets stand on** (`tamer.COVER_NO_NEARER`, since 2026-12-19; P5, P2/P24): when the
tile by the pets is nearer a shooter that sees us here, fights the pets and has a live pet within `COVER_HELD_R` 2 of
it, and every live pet is at `TO_PET_CASTER_AT` 75 % or more, the cover takes the best tile out of its shot no nearer
it, however far from the pets: "cover: the giant astral zoa shoots us here; to (7167, 2197), 3 steps, out of its shot
(the pets on it: out the far way, not held by the pets)". No such tile: the tile by the pets as before. Live
2026-12-19 13:06:01 (hunt-20261219-130056-6097) the cover held by the pets on a giant astral zoa walked Logan from 10
off it to 5 off, "a tile our sight model had out of its shot", then a tile nearer: -36 and -35. Simulator, Tidal Tomb
level 3, 80 runs: runs with a death 25 -> 24, value an hour +4.0 % (docs/SIM.md "Tidal Tomb level 3: the bard step and
the cover at a held giant zoa (2026-12-19)"). test_sim `test_bard_step_held_zoa`.
**A shot's reach as measured, and sight where our map fails** (`aggro.shot_reach`, `aggro.shot_sight`,
`tamer.shot_r`, `tamer.shot_sees`, since 2026-12-14): every shot rule (the cover, the cover's leg count, `shot_at` /
`shot_here`, the stand-off's and vet tile's shot, `casters_at` for the reposition, `to_pet`'s caster rule, the crawl's
danger zone round an awake shy monster and its shot tiles) takes a type's reach from a scenario's
`ranged_observed.range` where that is past `CASTER_R` 12 / `RANGED_R` 13 (never nearer): the witch harpy 14, the volt
wisp 15; and a type with `ranged_observed.sight` false (the witch harpy: 13 of its 48 numbers on Logan landed where our
map has no sight of him from it; Inferno's bonfire wisp since 2026-12-15, assumed on the user's word "to be safe", no
capture showing either way: docs/NIGHTLY_TODO.md "bonfire-wisp-sight") reaches by distance alone. The cover names
such a reach: "cover: the witch harpy
(reach 14) shoots us here; no tile out of its shot within 4 of the pets; staying by them". **Two harpies: not held by
the pets** (`tamer.COVER_UNHELD`, `COVER_UNHELD_N` 2): with two or more witch harpies shooting us here the cover takes
any tile out of their shot as for a disease shooter: "cover: the witch harpy (reach 14) shoots us here; to (5707,
2798), 8 steps, out of its shot (a burst from 2: not held by the pets)"; one harpy keeps the pets' hold. Live
2026-12-14 14:55:26-46 (hunt-20261214-145316-4913, Mount Petram level 3) four cover walks "out of its shot" ended 13 off
a witch harpy (12 in the rule), two vet channels on himself and two potions there, the last walk back into a second
harpy's sight 9 off; the two took him 100 -> 4 in 2.75 s (31, 33, 32); 13:58:47-13:59:07 a cover to (5712, 2808) "out
of its shot" (out of sight by our map, hit 3 s later), then 13 and 14 off two harpies, 100 -> 4 (docs/NOTES.md
"Mount Petram: the witch harpy's burst (2026-12-14)"). `sim/fight1455.py`, damage on Logan a replay (24 seeds): 14:55
176 -> 71, 13:58 137 -> 0; test_sim `test_petram_harpy_reach`. One harpy unheld too (14:55 24) cost the Petram batches
3 % kills and a pet death and a pet left more (a `to_pet` / cover shuttle beside a harpy the pets fight): not taken.
**A spell on all of us within its reach** (since the evening of 2026-12-14): the reach is also a scenario's
`ranged_observed.all_r` where farther (Mount Petram's harpy and volt wisp 16: their spell goes at every one of us within
it at once), and the volt wisp reaches by distance alone too (`sight` false). **A shot that holds us**
(`aggro.shot_holds`: `ranged_observed.shock.hold_s`, the volt wisp's shock, 3.1 s): the cover from it isn't held by the
pets while every pet is at `tamer.TO_PET_HOLD_AT` 70 % or more (`COVER_HOLDERS`): "cover: the volt wisp (reach 16)
shoots us here; to (5734, 2849), 8 steps, out of its shot (its shot holds us: not held by the pets)"; and `to_pet`
doesn't walk into its shot for a pet at 70 %+ (`TO_PET_HOLDERS`): "to a hurt pet: AlaFlambe (94%) is only in reach from
the volt wisp's shot; staying out of it"; below that it goes in and the cover holds by the pets again. Live 2026-12-14
18:47:57 (hunt-20261214-174001-302b) "to a hurt pet: AlaFlambe (78%) in reach from the volt wisp's shot, not a disease
shooter: going in" from 14 off it to 11, "no tile out of its shot within 4 of the pets; staying by them", two shocks
and two spells 100 -> 2 in 3.97 s (docs/NOTES.md "Mount Petram: the volt wisp's burst and the day's shots on Logan
(2026-12-14)"). `sim/fight1848.py` at the live cadence (24 seeds): deaths 3 -> 1, damage on Logan 164 -> 16 a seed;
Petram 3 batches kills +1.5 %, damage on Logan -10 % (docs/SIM.md); test_sim `test_petram_wisp_shot`. **A shot on a
tile the model has out of its shot** (`Team.shot_watch`, since 2026-12-15 evening; playbook P2, P24; run review
hunt-20261215-171318-3fd4, finding 3): an effect sent from a caster or ranged monster onto Logan while `shot_sees` says
its shot doesn't reach his tile from its tile means our sight model is wrong for that pair: (its serial, its tile, our
tile) goes into `Team.shot_seen`, which `aggro.View.shot_seen` hands to `shot_sees`, so the cover counts that tile as
in its shot and walks off it. The log: "shot at here: the ossuarian pyromancer 0x... at (x, y) hit us on (x, y), a tile
our sight model had out of its shot; in its shot from here on". Live 17:23:49-24:08 "cover: the ossuarian pyromancer
shoots us here; to (5668, 1071), 3 steps, out of its shot", then its fireball there (-23) and 'All Kill' at it "cannot
be seen" (the server's sight from Logan, not the pyromancer's), 18 s on that tile. test_sim `test_shot_seen_cover`.
**A number with no shot seen** (`Team.far_watch`, `FAR_SHOT`, since 2026-12-15 night; playbook P2, P24; run review
hunt-20261215-204214-a552, finding 1): a number on Logan with no monster within `FAR_SHOT_R` - 1 (9), no caster or
ranged monster whose shot the model has on his tile, and one awake caster or ranged monster in view 10+ off: that one's
shot reaches here, the pair goes into `shot_seen` as above ("shot at here: a number on us with the <kind> 0x... at
(x, y) the one shooter in view, N off, nothing nearer; our tile (x, y) in its shot from here on"). Not on fire or a pool
(`fire_tiles`) nor poisoned. A volley that falls with no source (the burning ash tree's) never shows the bolt
`shot_watch` reads. test_sim `test_far_shot`. **A spell at all of us at once as a shot's reach**: a scenario `burst`
round itself with `sight` (each of us in its sight within its radius: the burning ash tree's volley, 15) gives the
type's shot reach (`aggro.shot_reach`), so the cover keeps out of its sight or past 15 ("cover: the burning ash tree
(reach 15) shoots us here"); before, its CASTER_R 12 had Logan 12-14 off one, in its volleys (test_sim
`test_inferno_ash_tree_volley`).
**Fire and pools underfoot** (`Team.fire_tiles`, `out_of_fire`): a fire field in either hue (the pyromancer's 0x0B17,
since 2026-12-15 night the burning ash tree's hue 0: 48 burns on Logan live, none off one) and the boiler's boiling
pools (`BOILING_POOL` 0xCBC4 in `BOILING_POOL_HUE` 1185, 3 round where its cast lands for 5.6 s, 3-11 every 1.07 s) are
fire: never a tile to step to, and stood on, a step off at once, mid-channel too (docs/NOTES.md "Inferno: the boiler's
cast and the burning ash tree's volley (2026-12-15)"; test_sim `test_inferno_boiler_cast`, `test_fire_field_mid_channel`).
**No front walk at a target-area hitter** (`FRONT_AREA`): at an idle monster whose hit on the pet it takes reaches past
`STEP_IN_AREA_MAX` round it (TARGET_AREA's keep: the boiler's cast, 2 round its target, keep 3) the front walk in and
back would end with the pets a tile behind Logan at its wake ("no front at the boiler ...: its hit lands up to 2 round
the pet it takes"); the pets go alone ('All Patrol', `patrol_pull`), `front_stop` stopping the walk a tile sooner (its
range + 1, what the patrol wants) and, refused there, a duck a tile farther out first. Live 2026-12-15 21:26:18 "front at
the boiler ... 5 steps to (7917, 2243)": its first cast on the pets beside him, -41.
**The pets sent at a target-area hitter, Logan off them** (`AREA_KILL`, `Team.area_kill`, since 2026-12-16; run reviews
hunt-20261215-204214-a552 finding 2 and hunt-20261215-235554-940b finding 1): pets on 'All Guard Me' wait beside Logan
for a melee monster to close in and follow every stand-off walk, so a boiler's zone (3 round each pet within 12 of it)
comes along with him and its opening casts land on him too. In the stand-off, with an awake melee `TARGET_AREA` hitter
whose keep is past `STEP_IN_AREA_MAX` in view (`aggro.melee`, keep 3+: the boiler, the fungaloid, the white wyrmling;
not the casters and shooters, which guarding pets take on at once, nor the anubite's keep of 2, which has its emote
step), not engaged, and a live pet out of war mode within its keep
of us and its reach: 'All Kill' at it (the nearest such), with no wait for its answer (`all_kill(settle=False)`: a
"cannot be seen" is read in a later tick by `kill_order_over`, which then asks for 'All Guard Me'), and no 'All Guard
Me' over it until its kill (`on_kill`) or drop. The pets go and fight it where it is; the stand-off then keeps Logan its
keep off them, inside `--vet-range` 5. Not on 'All Follow Me' (a leave's walk), with an 'All Kill' or 'All Patrol' of
ours running, an awake pontiff seeing one of us, or at one 'All Kill'ed within `KILL_REPEAT_S`; nor with another monster
awake in view (`awake_other`: pets on 'All Kill' guard us no more), logged once a pair: "area hit on its target: no 'All
Kill' at the boiler 0x...: the molten mongbat 0x... is awake too; the pets stay on guard". The log: "area hit on its
target: the awake boiler 0x... 8 off, Bussin and AlaFlambe on guard within 2 of us out of the fight (they'd come along
with us): 'All Kill' at it, the pets fight it there and we keep 3+ off them". **Its cast's cue** (`TARGET_ACTION`): a
scenario special with an `action` and `"action_step": true` (the boiler's cast, action 4, 1.27-1.36 s to the landing)
goes into `TARGET_EMOTES` keyed `("action", 4)`; the animation (`spray_watch`, `target_action`) makes each live pet
within its reach a zone of its radius + 1 until the hit (`target_emote_tiles`), and the stand-off steps off them at once,
past its repeat gap, mid-channel too: "the boiler 0x... winds up (action 4): its hit lands on the pet it takes and each
of us within 2 of it in 1.6 s or less; 3+ off the pets within 12 of it till then". The loot walk keeps the same zone
(`loot_tile` reads `area_zone`). test_sim `test_inferno_boiler_keep_off`, `test_inferno_boiler_loot`; the numbers in
docs/SIM.md "Inferno".
In care the cover comes right after
the retreat, before the vet supplies on anyone, the spacing and the rest; the spacing off the tank and the vet tile
keep out of such shots too. The reposition's caster rule (4 steps, the pets kept in vet range, no more idle eyes)
found no tile at any of its tries in the purger room (simulator seed 1003: an awake purger 8 off took Logan 100 -> 13
in 13 s while he stepped off the tank and vetted). One on us gets "All Kill" at once (not after `KILL_AFTER_S`: its
aggro is on us already, and 4 s of its shot and stacking disease is 40-60 hits), and there is no walk back to
the pets through its shot (`Team.rejoin`; seed 2072 walked 12 steps under one, 100 -> 33). The crawl never seeks
one in view (`Crawl.seek`): walking up to it puts us in its shot before the pets. **No walk to a hurt pet into a
purger's or blightmare's shot** (`Team.to_pet`, since 2026-10-22): a pet above `--pet-leave-at` whose every vet tile is
in an awake corpse purger's or blightmare's shot (`aggro.SHOOTERS`) isn't walked to ("to a hurt pet: GraveRobber (70%)
is only in reach from the corpse purger's shot; staying out of it"); it is vetted once the shooter is dead or the pet
comes out. Below `--pet-leave-at`, or a ghost, the walk goes on as before. Live 19:39:36-53 four such walks went in,
and cover walked him out each time (docs/NOTES.md "Dead on the walk in to a red", the follow-up). **Any other shy
shooter doesn't hold the walk** (since 2026-11-07, user: "Yes make that change", after the cover's "Everything but
purger/blightmare"): "to a hurt pet: LayMore (44%) in reach from the lich magus's shot, not a disease shooter: going
in". Live 2026-11-06 on Ossuary level 2 the hold for every shy kind kept Logan at 100/100 off LayMore while lich magi
and a slinger took it 44 -> 20 % (dead at 8 %), 89 -> 21 % and 93 -> 27 % (docs/NOTES.md "The Ossuary: the runner's
first live run, level 2"). Simulator (docs/SIM.md "The Ossuary: the hold for the disease shooters only"): deaths
Ossuary level 2 1 -> 1 of 192, Maus 3 9 -> 7 of 196, banked within noise, damage on Logan +4-9 %. The "going in" line
is written only when the walk goes: a pet at `TO_PET_CASTER_AT` (75 %) or more with Logan out of the caster's sight
still gets that rule's "is only in reach N from the awake X, out of its sight ... staying out of it" alone (live
2026-11-07 23:32:31 both lines on one tick, four times; docs/NOTES.md "The Ossuary: the second live shift, level 2").
test_sim `test_to_pet_not_into_shot` (the purger), `test_to_pet_into_caster_shot` (a master reanimator; the 90 % hold).
**A shy monster that casts at the pets isn't a shot at us while it fights them** (`tamer.AT_PETS`, `Team.shy_on_us`,
since 2026-10-31; Logan dead on Tidal Tomb level 2, docs/NOTES.md "Tidal Tomb level 2: dead between two zoas"): a kind
whose measured share of shots at Logan (a scenario `ranged_observed` `at_player_p`) is under `AT_US_MIN_P` 0.04, in war
mode with a live pet of ours in war mode nearer it than Logan, is left out of the shot rules above: the cover, the walk
to a hurt pet, the spacing's and the vet tile's shot (and `shy_threats`, so the patrol's and the advance's). Today the
plain zoas (0.03: their spells land on the pet they target and those within 3-6 of it; their single spell went at
Logan 2 times of 64 live) and the soulcatcher (0.03); not the drowned mariner (0.05) or the giant zoas (no measured
share). The area zones (`TARGET_AREA`) still keep Logan 4+ off the pets. The walk logs "to a hurt pet: AlaFlambe (47%)
in reach from the astral zoa's shot, which goes at the pets (below 4% of its shots at us live): going in" where it
used to hold. Live 18:04:36-18:05:03 the hold ("is only in reach from the astral zoa, combustive zoa's shot; staying
out of it") kept Logan 11 off while AlaFlambe went 90 -> 19 % unvetted; a wandering biolumen shellpod woke on him
there, the walk in at 13 % met the zoa's volley (-36) and cover walked him back beside the shellpod (-39): dead.
`sim/fight1805.py` (seeds 1-24): deaths 9 -> 0; level 2 (96 runs, the live team): runs with a death 19 -> 14, pet
deaths 194 -> 111 (docs/SIM.md "Tidal Tomb: dead between two zoas"); test_sim `test_zoa_on_pets_vet`.
The loot tile judges it per tile (`Team.on_us_at`, `_reach_tile(per_tile=True)`, since 2026-10-31 evening): for a
loot tile the exemption holds only when a pet of ours in war mode stands nearer the monster than that tile, so a tile
beside it is in its shot again; cover, spacing, the vet tile and the hold above stay judged from where Logan stands
(per tile there too cost level-2 deaths, 14 -> 19 of 96). Live 19:14:46 (hunt-20261031-184304-5745), judged from where
Logan stood (one tile farther from a combustive zoa than the pets), a loot tile 3 from it counted out of its shot; the
loot walk left the pets and they and then he died (docs/NOTES.md "Tidal Tomb level 2: dead after a loot walk away from
the pets"); test_sim `test_loot_tile_zoa_per_tile`. **The reposition's bounds** (`Team.reposition`, since 2026-12-27, each
a switch): it judges the same exemption per tile (`tamer.REPOSITION_AT_PETS`), so a zoa the pets hold is no reason to step,
unless it shot Logan lately (`Team.shot_on`); it never ends deeper in the reach of the hits round the pets than it began
(`REPOSITION_NO_DEEPER`: 7 for a zoa's volley), nor nearer an awake caster or ranged monster no pet fights, within that
one's reach by distance (`REPOSITION_NO_NEARER`). Live 2026-12-26 (hunt-20261226-084514-34cc) 09:10:08 "reposition: astral
zoa ... 8 tiles off can cast at us here; to (6848, 2043)" took him from 7 off the pets to 5, its volley -31; 09:07:16 from 7
off an awake drowned mariner to 3; 09:11:22-36 five one-tile moves between it and the bard step; test_sim
`test_reposition_zoa_volley`, `test_reposition_loose_mariner`. **The walk to a hurt pet refuses a detour** (`TO_PET_DETOUR_STEPS`
10): a route longer than twice the pet's distance + 10 is not walked ("walk to AlaFlambe: to a hurt pet: no route
within N steps from ... (a longer detour, if any)"); live that walk's "route 156 steps" took 18 moves away from the
pets; test_sim `test_to_pet_detour`. **Nor a walk the pet doesn't outlive** (since 2026-12-25, `tamer.TO_PET_LASTS`,
`Team.pet_too_late`; P1): the planned route's steps at 0.28 s each and the 4.85 s channel after them against its hits at the
rate it lost them over the last 5 s (`PET_RATE_S`; two drops or more, one hit is no rate): "to a hurt pet: FlUOrencePugh
(13%): 21 steps and the channel take 11 s, it lasts 1 s at the rate it loses hits; no walk". A pet that dies on the way ends
the walk. Live 2026-12-25 02:30:49-55 (hunt-20261225-012423-c37b, Tidal Tomb level 2): 21 steps round the fight for her, 64 %
five seconds before; she died after 2 s, the walk went on into a frenzyfin and a razorfin, 100 -> 50, dead 3 s later;
test_sim `test_to_pet_too_late`.
**A monster beside us that the pets aren't fighting is the target** (`HuntLoop.pick_target`, `loop_hunt.LOOSE_R` 1, since
2026-10-29): a monster within 1 (or within its melee reach: the frenzyfin's 2, since 2026-11-24) attacking us that no
pet has hurt lately, while the current target isn't on us, takes
the target over, logged "a razorfin 0x... on us and the pets on 0x...: it is the target now". `Team.fight` then says
"All Kill" at it at once when the pets fight another monster (`KILL_AFTER_BUSY_S` 0, not `KILL_AFTER_S` 4: guarding,
they don't turn from their fight to it). Before, `pick_target` kept a target that fought the pets even with another
monster on us (its docstring said otherwise): in the simulator 7 of level 2's 24 deaths (144 runs) were a fin alone on
Logan, the pets at full hits 5-10 off on a zoa. Ablation with the target areas above.
**A target hitting a pet that the pets leave alone gets "All Kill"** (`Team.fight`, since 2026-11-24): a target in
`pet_attackers` (war mode within 1 of a pet hurt within 10 s) that isn't on us and that the pets haven't hurt
(`engaged`) gets "All Kill" after `KILL_AFTER_S` (4 s), logged "a frenzyfin 0x... hits a pet the pets leave alone:
'All Kill' at it"; and being on a pet keeps it from the fight's 15 s drop (`PIN_S`) as being on us does. Live
2026-11-24 14:22:17-32 (hunt-20261124-135129-ffbb) a frenzyfin hit AlaFlambe from 1 tile for 15 s while the pets
fought a kelpdweller, with no "All Kill" at it (no rule sent one at a target on a pet that isn't on us), then
"dropping a frenzyfin ...: neither fighting the pets nor us"; she died to it and a toxic zoa 10 s later, and Logan to
it and the zoa 8 s after that. test_sim `test_frenzyfin_on_pet`.
**Alone with a monster swinging on us: "All Kill" at once** (`Team.alone_kill`, in the care order after the retreat,
before the cover, the duck and the vet supplies; since 2026-12-14): below `--heal-at`, a monster on us within its melee
reach (`HuntLoop.attackers`, `aggro.melee_reach`) with no live pet within `ALONE_R` (3) of it, not `engaged` (hurt within
10 s with a pet within 12) unless our own swing is at it (`own_swing_at`: the server's 0x2F with us the attacker
within 10 s; then the numbers on it may be ours), a live pet within 12 of us in sight of it, no 'All Follow Me'
running, 12 s between sends and the "cannot be seen" memory as for every 'All Kill': "alone with a terathan broodguard
0x001D7D33: it swings on us from 2, the nearest pet 7 off it, the numbers on it ours (our own swings at it): 'All Kill'
at it". Guarding, the pets stay on their own fight; `Team.fight`'s rule for a monster on us they leave alone needs it
not `engaged` and a tick of the fight, and the self care (the potion, the cure, the vet supplies on us) comes first.
Live 2026-12-14 13:18:20-31 (hunt-20261214-125733-04ed, Mount Petram level 3) a broodguard swung on Logan from 2 for
8 s, the pets on a volt wisp 7 and 12 off it; Logan's own swings' numbers on it made it `engaged`, a Discordance and the
vet supplies on himself at 29/100 went instead, 90 -> 12 (docs/NOTES.md "Mount Petram: alone with a broodguard").
The broodguard swings from 2 (`petram.json` `melee_observed`, since 2026-12-14): the attackers, the retreat
(`retreat_from`), the melee keep and the loose-target rule read it on us at 2. `sim/fight1318.py`; test_sim
`test_petram_brood_alone`. Not above `--heal-at` (the vet supplies on us aren't due then, and the fight's rules have
their tick): in the simulator's Ossuary level 2 (32 runs) the ungated rule sent 29 'All Kill's and damage on Logan went
330 -> 406 an hour; gated, 2 and 349.
**No walk to a hurt pet from out of an awake caster's sight into its reach** (`Team.to_pet`, since 2026-10-25): with
an awake caster or ranged monster (not a corpse purger or blightmare: their shot rule above; the casters made shy on
2026-10-26 keep this rule, test_sim `test_to_pet_not_into_caster_reach`) that doesn't see us here (`CASTER_R` 12,
`RANGED_R` 13), a live pet at `tamer.TO_PET_CASTER_AT` (75 % since 2026-12-16, P3's "around < 75 %": live 05:12:34,
hunt-20261216-050641-e6a7, Bussin at 77 % took Logan out of cover to 7 off an awake burning ash tree, 17 s in its volley,
142 on him; Inferno level 2 in the simulator pet deaths 28 -> 21, runs with a death 0 -> 0; 80 % before; 50 % until
2026-10-25 21:49, when GraveRobber went
unvetted at 56-64 % for 20 s beside a reanimated daemon, user: "didn't use vet supplies on GR for quite a while") or more
isn't walked to when the vet tile (or the pet's tile) is within that reach of it by distance, sight or not, and nearer
it than here: "to a hurt pet: GirthyEarthy (92%) is only in reach 4 from the awake master reanimator, out of its
sight 12 off here (75% or more); staying out of it". Below 75 %, or a ghost, the walk goes on; so does one with us in
its sight already. Live 2026-10-25 00:38:27-45
the reposition had taken Logan out of a master reanimator's sight 12 off, and the walk took him to 4 of it for the
tank at 92 %; its spells and a shadowguard's landed on all of us at once, Logan behind a wall by our map, 100 -> 0 in
6 s (docs/NOTES.md "Dead vetting a pet in two casters' reach").

**"All Patrol" at a purger or a blightmare** (`--patrol-pull`, on by default since 2026-10-22; `Team.patrol_pull`,
user 2026-10-18 "We can send our pets to a spot away from us, e.g. to within aggro distance of a purger, while we're
not in aggro range"; the demo in docs/NOTES.md "All Patrol"; since 2026-10-21 at an idle blightmare too, as a shy
monster: untried live). Nothing fighting, nothing on us, both pets within vet range, and the purger (within 14)
not seeing us before the pets: the runner says "All Patrol" (his Razor macro's bytes, hue 0x0239) and clicks a tile
1-3 from it (3 since 2026-10-25, the demo's spot), within 11 of us and in our sight (los.Sight, as the server's 500237
check), which a walk from us reaches within 6 steps of its distance (`PATROL_DETOUR`, since 2026-11-26: live 23:04:21
on Mount Petram level 3 the spot by a witch harpy was in sight across a creek, 57 steps round; AlaFlambe stuck at 9
tiles and the patrol timed out; test_sim `test_petram_patrol_creek`), with no other monster within 4 of it nor seeing
where we'd stand to vet the pets there, and (`PATROL_FIGHT_R`, since 2026-12-12) no idle monster but the target with a
tile within 5 of the target in its aggro range and sight that is dangerous by itself (an area hitter, a shy shooter or
caster, a melee monster swinging from 2+; `Team.fight_eye`; below), nor such monsters together worth more than
`PATROL_EYES_W` (`aggro.weight`): a pet fights from range, from any side (live 16:24:36 on
Tidal Tomb level 3 AlaFlambe fought a giant combustive zoa from 4 off it and the spot, 9 off an idle greater frenzyfin,
which woke on her and killed both pets and Logan; capture 20261212_135714: her casts came within 5 of the nearest
awake monster 53 %). Such a monster: no patrol at that target, "no 'All Patrol' at the ... N tiles off: the pets would
fight it within 5 of it in the range and sight of the idle <kind> 0x... at (x, y) (an area hitter | a caster | a shooter
| it swings from R | N worth W, over 9 for the pets)" (`patrol_note`: once a reason, again after 30 s; test_sim
`test_patrol_spot_ranged_pet`). An idle one seen within `PATROL_EYE_KEEP_S` (60 s) whose tile has left the view still
counts among those eyes, where it stood, until it is seen dead or its tile is in view without it (`Team.idle_seen`,
since 2026-12-24; live 2026-12-23 23:36:49-54, hunt-20261223-232703-2cd5: refused for a giant toxic zoa 16 off, sent 3
steps farther back with the zoa out of view, three pet deaths; test_sim `test_patrol_eye_remembered`). **Such a refusal
holds for every monster until its cause changes** (`PATROL_HOLD`,
`Team.patrol_hold`, built 2026-12-19, on since 2026-12-24; run review hunt-20261219-203304-a3c8 finding 2): no patrol at a farther monster
past it while the refused one is idle within 14 of us and an idle one still sees its fight (`fight_eye` again): "no 'All
Patrol' at the <kind> 0x… N tiles off: the refusal at the <kind> 0x… holds: the pets would fight it within 5 of it in
the range and sight of the idle <kind> 0x… (<why>)". It ends when the refused one wakes, dies, falls past 14 or no eye
sees its fight. Live 21:13:01-07 on Tidal Tomb level 2 the patrol at the combustive zoa was refused for the idle
scourgeon, then 'All Patrol' went at a drowned mariner 14 off past it, the pets 11 tiles away; the scourgeon came on
Logan alone 8 s later (59 + 35) and seven monsters woke in the room within 70 s (test_sim `test_patrol_refusal_holds`). An 'All Guard Me' owed since the last kill waits for the patrol's end
(`Team.guard`, since 2026-12-24; live 00:10:06-17 it went out 2 s after 'All Patrol' and he stood 10 s for pets already
back beside him; test_sim `test_patrol_no_guard_over_it`), but not with something on us.
A lone weak monster the fight would wake too is no bar (simulator: one tormented soul kept
the patrol off a blightmare, test_sim `test_blightmare_first_sight`). **Nor the corpse purgers and bound souls round
it** (since 2026-12-13; user: "It's fine for our pets to fight 2 purgers and a bound soul, they can handle it"): an
eye whose area hit reaches no farther than 3 round it (`tamer.PATROL_EYE_AREA_R`: the purger 3, the bound soul 2) or a
shy shooter that casts no spells, each worth up to `PATROL_EYE_W` 2.0, is no bar; the eyes together up to
`PATROL_EYES_W` 9.0 (was `--pull-budget`'s 3.0): "... (N worth W, over 9 for the pets)". The eyes the pets take on are
no bar to a spot by them (`PATROL_CLEAR_R`) or seeing where we'd vet (`sees_fight`): their fight wakes them anyway.
Still a bar: an area hitter reaching past 3 or worth over 2.0 (the reanimated daemon, the Tidal Tomb fins), chargers,
the hits round a target, shy casters (the shadowguard, the blightmare), a shy shooter over 2.0, a melee monster swinging
from 2+. Live 2026-12-13 00:03:41 and 00:04:09 on Maus 3 the second purger and four bound souls kept every patrol off
each purger and the crawl walked 119 steps away (docs/NOTES.md "Maus 3: the patrol walked away from two corpse purgers
and their bound souls"); test_sim `test_patrol_purger_cluster`. At a monster whose hit lands round its target (the
zoas: `TARGET_AREA_FAR`'s keep 7) with us nearer it than keep + `PATROL_FIGHT_R` (12) and out of its wake range and
sight (`tamer.PATROL_FAR_BACK`, built 2026-12-12, **off**: no gain in the simulator, 5 walks back in 16 level 2 runs,
419 -> 437 on Logan an hour; test_sim `test_patrol_far_back` turns it on): first back to a tile 12+ off it within 8 steps
(`PATROL_BACK_STEPS`), out of fire, area hits and every idle monster's first sight, a spot in reach from it, by a route
never nearer it: "'All Patrol' at the <kind> 0x... N tiles off: its hit round the pets it fights would reach us within
12 of it; first back to (x, y), K step(s), D off it", then the patrol from there; no such tile: "...; sending them from
here" (once a monster) and the patrol as before. Inside its wake range and sight the patrol goes at once as before
(`PATROL_BACK_IN_RANGE` off: the walk back from 4 off doubled the damage on Logan in the simulator). test_sim
`test_patrol_far_back`. The click names the
tile as the client names a click on it (`tamer.ground_target`, the songs' rule): the land (graphic 0) where the land is
the floor, else the flat floor static on top (its graphic and z); a tile with neither is no spot (Shadowspire's
corridor block 0x65BE, whose top is the floor, isn't named: in the simulator naming it cost gold and a death). Until
2026-11-09 it was always graphic 0, which the server reads as the land at its own height: on Shadowspire level 1 (land
0x244 at -75
under the floor at 37-40) all seven patrols of the first live run came back "cannot be seen" (docs/NOTES.md
"Shadowspire Cathedral: the first live run"). It stands; once the purger is awake with a pet on it,
"All Guard Me" (they fight on: live), at once if something comes onto us, and after 10 s without it (the purger then
passed over for 60 s). A pass-over of the fight (`HuntLoop.skip`: "it can't see us", pinned, blocked on the way)
doesn't stop it; only its own refusal or timeout does (`patrol_failed`; live 2026-10-25 15:52:21-29 the "can't see
us" pass-over kept a purger 4 tiles off from ever being patrolled at). A purger or blightmare within 14 not patrolled
at logs why, on a new reason and every 30 s: "no 'All Patrol' at the corpse purger 0x… N tiles off: <why>" (something
is fighting / on us, it would see us before the pets, a pet out of view or beyond `--vet-range`, refused or timed out
lately, no spot within 11 of us and 3 of it, no spot beside it in our sight and a short walk away clear of other
monsters). Off by default
from 2026-10-18 to 10-22: then the simulator's loop crawl (144 runs) lost 71
runs to a death against 54 keeping off purgers (the second purger of the pair took Logan as the fight drew him in).
With the cover above it pays: deaths an hour 1.05 -> 0.41 and gold an hour +4 % in 200 runs as live (docs/NOTES.md
"Half the deaths in the simulator"). The §5 command doesn't name it, so live runs went without it until the default
changed (user 2026-10-22: "the overseer did not use the --patrol-flag").

| Argument | Default | Meaning |
|---|---|---|
| `--pull-budget` | `3.0` | While the pets fight monsters worth E, an advance (patrol, approach) stops where more would wake (W, idle monsters that would see us within 15 tiles) when E + W is above it. With nothing fighting, a step that shows us to two or more idle monsters worth more than it together stops the patrol and rests the waypoints within 15 tiles (`crawl`: "patrolling elsewhere"); walking out of such a spot goes on. The pull spot puts us where they don't all wake together. A patrol walk refused again before its first step for the same reason (the first, "would wake 0.4 more onto 3.0 (budget 3)", logged once) holds 0.4 s a time (`Crawl.stop_last`, since 2026-10-29: live 12:35:39-42 and 12:36:42-43 the tick walked again at once, 329 and 100 "stopped" lines). 0 = off. |
| `--never-aggro TYPE` | the elder vampire, the elder vampire countess, the spectral pontiff, the greater earth elemental, the winter tendrils | Never wake it alone (repeat for other types; any given replaces the default). The winter tendrils (Cavernam level 4) since 2026-12-24 (P25; docs/SIM.md "Cavernam: the winter tendrils never pulled (nightly 2026-12-24)"). The greater earth elemental (Time Dungeon) since 2026-12-23 (playbook P25; its slam the damage review's top row five nights running, every keep tried leaving it there; docs/SIM.md "Time Dungeon: the earth elementals never pulled (nightly 2026-12-23)"). The vampiric consort until 2026-10-15; the user then: "we don't need to avoid any mob specifically, we should be able to handle everything on Maus 3 with enough care. The consort and elder vampires areas can get a little sketchy but it's all doable" (the code still avoided the consort by default until the next change); after the eleventh live run (an elder vampire countess froze both pets and killed Logan): "I suppose the runner can avoid the elder vampires for now". One that attacks us or the pets is fought like any other (run from until 2026-10-24), except a flee type (`aggro.FLEE`, the spectral pontiff since 2026-11-15: "Never-aggro monsters" below). |
| `--avoid-backlash` / `--no-avoid-backlash` | on | When every attack pet of the team casts (`tamer.casters_only` from `harness/data/sim/tamer/<character>.json`: the phoenix team, the nightmares, the imp and fire minion; not the mantis team), the giant astral zoa (`aggro.BACKLASH_TYPES`) joins the never-aggro set: never pulled, its sight no-go, fought only if it attacks. Its spell stacks Backlash, a 0.3 chance a stack to fizzle each spellcast for 30 s; under it AlaFlambe lost 54 of 140 casts, and the giant's fight took 111 s against 47 (user 2026-10-27: "Maybe we should just avoid it when our pet team relies on caster(s)"; docs/NOTES.md "Backlash"). |
| `--crawl-avoid-types` / `--no-crawl-avoid-types` | on (`--pets` off) | The crawl avoids creature types the store's fights say cost too much or were fled from (live 20261015_171928 it set the vampire countess aside after one leave). Off, only a type whose fights cost more than all our hits is (until 2026-12-24 every one's pull was still refused, in silence: docs/NOTES.md "Winterlands: the black ice's cone is a tile wider than 90 degrees"). |
| `--reposition` / `--no-reposition` | on | In a fight, step to a better tile for line of sight. A caster in war mode within 12 (`tamer.CASTER_R`; a blightmare cast from 12 live) or a ranged monster within 13 with sight of us: up to 4 steps to a tile fewer of them see, that no more idle monsters see first, and that keeps the pets in vet range; out of a caster's sight is worth the steps by itself (before 2026-10-19 one caster's sight never beat a step's cost: live 19:54:39-57 a blightmare 12 off cast at Logan 18 s, 100 -> 4, dead). From a shy one (a purger, a blightmare: they don't come on) out of its reach counts as out of its sight (before 2026-10-21 a tile it still saw counted as an eye more: live 18:20:51-18:21:07 a blightmare 12 off cast at Logan 16 s while the step to 13 was refused; for the casters that come on the sim lost 43 runs to a death in 144 against 33, so not for them); logged "reposition: blightmare 0x… 12 tiles off can cast at us here; to (x, y) (1 -> 0 in reach)". Mid vet channel only while the channel heals us (our share of hits no higher than the pets': a step cuts its reach to the pets to 1). Since 2026-12-16 (`tamer.CASTER_CLOSE` 2; run review hunt-20261216-143248-b5b5 finding 1) a meleemage in war mode (it walks at us as it casts: the embalmer) is also counted from 2 steps nearer us along the walkable tiles (`tamer.closer`): of the tiles out of the casters' reach now, those out of its reach from there too come first ("..., N with a meleemage 2 steps nearer" in the log when none is); live 14:38:28-31 the reposition walked 4 steps to (5640, 1336), out of an embalmer's sight where it stood, while it closed 8 -> 6, and its spell landed at the arrival (-20). test_sim `test_embalmer_unseen_steps`. |
| `--hold-first-sight` / `--no-hold-first-sight` | on | Nothing fighting: stop where an idle monster sees us within its aggro range (its type's, 10 or 13; it was 14, the user's 13 plus a tile: live 21:34:05 a shadowguard 14 tiles off held the patrol 10 s and never woke), and let it come; the pull spot must stay in its sight. |

- **Weights** ("weighted by danger"): (wiki difficulty - 50) / 40, clamped to 0.25-3: a vampire bat
  0.43, a shadow minion 0.53, a shade wolf 0.92, a banshee 1.6, a nightstalker 1.8, a shadowguard 2.05,
  the countess 2.4.
- **Hold at first sight** (Logan at the nightstalker room's north edge: the wolves and the stalker came
  to him 5-10 s after first sight, the knight only when he moved on): with nothing fighting, the patrol,
  an approach and the idle tick stop as soon as an idle monster within 10 tiles would see us, for up to `HOLD_S` 5 s
  per monster (10 s until 2026-10-24: wakes take 1.4-2.6 s, median 2.2, n=188, and 11 of 13 holds in the 16:12 run
  woke within 3.5 s); one that hasn't come by then is passed over. **An awake one coming at us** (since 2026-12-16,
  `Team.coming`, `COMING_HOLD`; playbook P5, P15; run review hunt-20261216-210157-0554 finding 2: the hold for an idle
  white wyrm 10 off ended as it woke, the patrol and the approach walked Logan to 5 off it, 9 ahead of the pets, -31):
  in war mode, not shy, fighting no one else and a step nearer us by its own steps in the last `HOLD_S` (its first
  sight awake counts). It holds the patrol within `HOLD_R` ("holding here: an awake X coming on at N tiles: letting
  it come"), the fight waits for it rather than approaching ("Pets on guard; waiting for X to come on"), and an
  approach under way stops as it wakes ("X woke and comes on: the pets first"). One that stops coming is approached
  as before; `PIN_S` drops one that never fights. test_sim `test_cavernam_awake_held`. **Not for a shellpod**
  (`tamer.FAR_HIT_KEEP`, `FAR_HITS`, built in the nightly 2026-12-26, **off**: over whole runs the shellpods' damage on Logan
  doubled with it; P2, P5; docs/SIM.md "Tidal Tomb: four run-review rules (nightly 2026-12-26)"): a melee monster whose scenario burst hits its target alone from 5 tiles or more with nothing
  ahead of the number isn't held for, idle or awake: the pets go first (`front`, 'All Patrol') or the walk goes on. One
  awake that no pet fights, with us in its sight within its reach + 1 (`Team.far_out`, after the cover): 'All Kill' at it at
  once when nothing else is awake ("the awake lighthouse shellpod 0x... 8 off hits from 8, no pet on it: 'All Kill' at it"),
  else a step out of its reach or sight, no nearer it, twice a kill at most; and the vet and stand-off tiles out of its
  reach come first where there are any. It stays a melee monster for every other rule (loot, the walk to a pet, the cover).
  For the hold, a Wall-flagged static blocks its sight too:
  the Mausoleum's 0x00D1/0x00D9/0x00DA wall pieces carry Wall alone, no NoShoot (user 2026-10-17: "Logan is
  waiting for mobs that can't see him through walls to 'come on'"; NOTES "16:12 run's holds"). Targeting, the
  pull budget and the stand-off keep the server's rule.
- **No patrol without the pets** (user 2026-10-17, after Logan set out on a 101-step patrol at 17:11:55 while the
  pets fought a tormented soul: "he should check that his pets are not currently fighting something before
  starting a patrol, and check during a patrol that his pets are still near him"). `HuntLoop.patrol_hold`: a pet
  fighting (a monster on a pet, a pet in war mode within 2 of a monster in war mode, or since 2026-12-13 a monster in war
  mode the pets are on from up to 12: "The pets fighting from range are fighting") or a pet more than 8 tiles
  off or out of view. Before a patrol leg the crawl waits while they fight, or walks back to a pet left behind
  (`Team.rejoin`). During a leg the walk stops on either. Simulator, 48 seeds: deaths 32 to 29, pet deaths 35 to
  30, damage on Logan 40957 to 35624. Holds: 31 for a pet fighting, 18 for a pet 9-12 tiles off.
  **Pets standing locked off a fight** (since 2026-10-24, docs/NOTES.md "Pets locked on a fight they can't reach"):
  "All Guard Me" doesn't call pets off a monster they're on, and one on another player's side they can't reach isn't a
  fight of ours to `pets_busy`. So `Team.rejoin` checks the pet it walks back to. If that pet is in view within
  `tamer.COMMAND_R` (12), stands on the tile it stood on at the last walk back (within 30 s, `STUCK_REJOIN_S`), and
  `pets_busy` is None, it says "All Follow Me" instead of walking ("AlaFlambe at (5243, 692) (11 tiles) stands where
  it stood at our walk back 8 s ago, no fight of ours there: 'All Follow Me' instead of another walk back"). No walk back
  for 10 s (`STUCK_FOLLOW_S`), so the crawl waits for them. "All Guard Me" comes once they're within 3, after the 10 s,
  or at once if something attacks us ("after 'All Follow Me': the pets with us; 'All Guard Me' due"). Live
  21:40:56-21:41:30 the patrol, the reposition out of the daemon's reach and the walk back went round seven times in 45 s.
  In the Winterlands since 2026-12-26 the pets' own steps decide first (`tamer.PET_LAG_LOOK`, `Team.pet_look`; docs/SIM.md "Winterlands: pets
  behind, waits and ways round"): one coming nearer, with nothing awake within 8, is waited for where Logan stands till it
  is within 8 or has come no nearer for 1.5 s; one beyond `COMMAND_R` that hasn't moved for a second is walked back to
  once, called with "All Follow Me" on arrival, and the patrol waits until it moves (`Team.stuck_wait`, up to 10 s).
  Simulator (120 runs): repeat walks back 618 -> 175, no deaths added. A monster with the pets' hits on it is a fight of
  ours on any floor ("The pets' hits on it count on any floor", since 2026-12-18): the rule never fires on one.
  **Pets locked on a monster a floor above or below them** (since 2026-11-15, docs/NOTES.md "The Ossuary: the third
  live shift"). A pet in war mode within 2 of a war-mode monster is fighting it only on its floor (`HuntLoop.pet_reaches`:
  the map surfaces under the pet and the monster within `FLOOR_Z_TOL` 10) or with the pets' hits on it (since
  2026-12-18, `Team.pets_hurt`). On a wall top 20 above a black cat, the pets struck nothing for 6.5 min while
  "SlipAndSlide is fighting" held the patrol. `Team.unlock`, in the care step
  after the guard: a pet locked on such monsters only, on one tile for 8 s (`LOCKED_S`), gets "All Follow Me" ("<pet> at
  (x, y, z) stands locked on <monster> at (x, y, z), a floor below it, for N s: 'All Follow Me'"). "All Guard Me"
  after any "All Follow Me" now waits until the pets are within 3 **and on our floor** (`Team.on_our_floor`), or 10 s.
  test_sim `test_pets_locked_off_floor` (fails before).
  **A monster on us that no pet reaches** (since 2026-11-15, branch `oss3-deaths`; docs/SIM.md "Level 3's deaths: the
  two-layer room west of the arrival"). `Team.to_floor`, in the care step right after the fire: a monster beside us
  that no live pet in view is on the floor of (`HuntLoop.pet_reaches`), with a live pet within `TO_FLOOR_R` 8 on
  another floor than ours: walk onto that pet's floor beside it (`HuntLoop.floor_z_ok`), the monster after us, by a
  route of at most 2 x the pet's distance + `TO_FLOOR_DETOUR_STEPS` 24, once in `TO_FLOOR_S` 4 s ("<monster> at
  (x, y, z) on us at (x, y, z), no pet on its floor: to <pet> at (x, y, z), N off, on its floor"). Before the area
  peace and the retreat, which leave it on us. Ossuary level 3's first room west of the arrival has floors at z 0
  and 20 over each other; the pets stood under a jackal spirit on Logan and swung at nothing (docs/NOTES.md "The
  Ossuary: level 3's two-layer room"). Simulator, level 3, 96 runs: runs with a death 39 -> 25. test_sim
  `test_to_pets_floor` (fails before).
  **A passed-over monster that comes on** (same change): `pick_target` already takes a skipped monster that attacks
  us or the pets; it now ends its skip there too. Kept, `Team.kill_order_over` read every 'All Kill' at it as
  "dropped" a second later and sent 'All Guard Me' for the rest of the 60 s. test_sim `test_passed_over_then_on_us`
  (fails before).
  **The pull spot**: before holding, once per group, the runner steps (up to 3) to the tile where the
  fewest of them would see us before a pet, then the fewest by weight within their range, but at least one
  near enough to see the pets beside us; not in a Charge's reach or a never-aggro monster's sight; they
  come to the pets from there in stages instead of being walked into.
- **Never-aggro monsters**: their sight within 16 tiles is no-go: the patrol stops on a step into it or
  nearer one already seeing us (a step out of it goes on: `Team.pull_check`, live 21:12-21:16 the patrol
  stopped before every first step, 3225 times, standing in an elder vampire's sight), and the crawl then rests
  that waypoint; the crawl skips waypoints within 16 of one and routes keep out (`crawl.Crawl.observe`); the
  runner never pulls one. One that comes for us in war mode is fought like any other monster on us: the pets
  on guard, the target once it attacks us or a pet (`HuntLoop.pick_target`), the leave rules when we're hurt.
  Until 2026-10-24 it was run from (`Team.evade`: "All Follow Me", to the gate when that was away from it, else
  22 tiles beyond it, until it stopped chasing; "I run until the consort leashes and I'm in an area that I can
  manage"); the user then asked to remove the running (docs/NOTES.md "Elder vampires: no more running").
  **The spectral pontiff is run from** (since 2026-11-15, `aggro.FLEE`; Logan dead to one on Shadowspire level 2,
  22:05:40; user: "handling pontiffs is beyond what the runner will be capable of, it should just avoid them", "I also
  get away from pontiffs, that big purple ball attack does I think target everyone it can see"). It is in the default
  never-aggro set and its no-go zone reaches `aggro.FLEE_R` 21 (its spells reached 1-11, a lightning 20-21); it is never
  a target, even on us; a monster it sees within 16 that isn't on us or the pets is never picked (its fight would take
  the pets into its sight: the 22:05 pontiff woke so). Awake and seeing us or a pet within 21 (`Team.flee`, first in
  care after the fire): "All Follow Me" and a walk (up to 16 steps, again every 2 s) to the nearest tile it doesn't
  see whose neighbours it doesn't see either (the pets stand there on follow), the fewest idle eyes first ("flight from
  the awake spectral pontiff 0x… at (x, y): to (x, y), N steps, out of its sight, the pets on 'All Follow Me'"); no
  guard, 'All Kill' at a lone fight or walk to a hurt pet meanwhile; 'All Guard Me' once none of us is in its sight.
  No such tile: the leave ("… sees us, no tile within 16 steps out of its sight: leaving"). It doesn't chase (live: it
  stood still in war mode). test_sim `test_ssc_pontiff_flee`.
  - **Healing on the run** (user 2026-10-17: "We absolutely must vet while fleeing"). Between the steps of
    every flight (a red's, a walk out to the gate), the vet supplies start whenever we're hurt
    at all, no channel runs and no heal potion is on its way (`HuntLoop.drink_on_the_run`). The heal potion is the
    one every walk drinks on the move (**Heal potions on the move** below). A
    step doesn't stop the channel healing us. Live 16:38:32-41 a flight from an elder vampire countess had
    none of it: diseased, 87 to 11 hits in 9 s.
  - **Heal potions on the move** (user 2026-12-14: "'Potion stop'? You don't have to stop to drink potions."): on
    every walk (`Mover.walks`: the walk in and its dash and guarded walk, the walk out and a red's flight, a patrol, a
    fight's step away or retreat, a cover walk), below `heal_at_now` with a heal potion ready, the Mover guard sends it
    between two steps without stopping or replanning the walk (`HuntLoop.drink_on_the_move`, a `Sip`): its double-click
    goes out once the hotkey press is due (`Human.reaction("hotkey")`), and its answer is read by the guard on a
    later step (`sip_tick`), so no step waits for either. The answer as `drink()`'s: healed -> the potion clock
    started, "heal potion: A -> B hits" (A when decided, B when answered); "You must wait to perform another action."
    -> the click again `USE_RETRY_S` 0.6 s later (`DRINK_TRIES` 2 in all; then "heal potion not drunk: ..." and the
    clock as it was); a potion wait -> "heal potion refused: N s to wait" and the clock set to it; "You are already at
    full health." -> "heal potion not drunk: already at full health" and the clock as it was; no answer in
    `DRINK_ANSWER_S` 2 s -> counted as drunk. The clock counts it from the decision, so nothing decides another
    potion meanwhile; the walk-out's vet supplies wait for its answer (the server's item-use delay would refuse one of
    the two clicks). Not while held (`Mover.held`: the server refuses a potion transfixed). Standing (no walk) the
    drink is `drink()`'s as before (the hotkey press, the click, its answer waited for); a stand's `heal()` first
    waits out a potion still on its way. Live (docs/NOTES.md "Heal potions on the move"): the user's own 316
    double-clicks between his running steps, his steps round them 0.201 s apart (the run cadence) and the next
    one accepted as often as any; the answer 0.046 s after the click. test_sim `test_drink_on_the_move`.
  - **Vet supplies on the patrol's move** (`loop_hunt.VET_ON_PATROL`, since 2026-12-27; `HuntLoop.vet_on_the_move`,
    `Team.vet` `moving`): on a crawl patrol's walk or a fought leg's, a pet within `--vet-range` dead, poisoned or under
    `tamer.CALM_HEAL_AT` 80 %, with nothing awake near (`aggro.View.engaged`), gets a channel between two steps, the walk
    going on: the press and the answer are read by the guard on later steps, as the potion's (`tamer.VetPress`). When the
    press is due and by then the walk is over, something is awake, a potion is on its way or no such pet is in reach, no
    click. No 'All Patrol' waits for the channel (that was tried and cost value: docs/NIGHTLY_TODO.md). Live 2026-12-26
    08:23:04 (hunt-20261226-081758-9dad) a colossal scourgeon's Pressure let go on both pets on a patrol, 3 x 67 each: 6 s
    of running with them 1-2 behind him at 56 and 70 % and no channel, the first heal 16 s after. test_sim
    `test_vet_on_patrol`.
- **Backspawn** (user 2026-10-15: "We know nightstalkers spawn in that room though. When a mob respawns
  behind you we call it backspawn. A human knows not to stand out in the open when stealth mobs are going to
  respawn there"; live 20261015_171928 18:40:10 an unseen nightstalker hit Logan -58 from 2 tiles, the side
  away from the pets, and killed him in 2.7 s): the spawn spots of stealthers (the wiki's stealth: the
  nightstalker, the shade wolf, the vampiric consort; Tidal Tomb's voidfins and kelpdwellers) come from first
  sightings only: the Mausoleum's and Tidal Tomb's observed ones (harness/data/sim/mausoleum.json and tidal_tomb.json
  `spawns`, `tamer.SPAWNS_PATHS`) and where one is first seen idle this run (`Team.backspawn`); since 2026-10-26 a
  corpse purger's and a blightmare's too,
  within their reach of 12 (`aggro.respawn_r`; user: "I move to spots where if a mob respawns (like the dreaded
  blightmare) I won't be standing in its sight"; the other shy casters' spots too cost the simulator gold and deaths). A
  tile within 7 of a stealther's spot (12 of a purger's or blightmare's), in its sight, with no pet nearer the spot
  than the tile scores as that monster idle there (`aggro.View.backspawn_exposed`, in `stand_score` and the pull spot):
  the spacing, reposition and retreat tiles keep the pets between Logan and the spawns. Repositioning
  keeps spacing's 3 tiles off the tank. **Seeded on arrival** (since 2026-10-31, `Team.seed_near`): the files'
  spots are collected at the setup and each goes in when Logan comes within 200 tiles of it. Before, only those
  within 200 of the setup did, and a run sets up at home and recalls in: from the first `--enter-recall` runs (2026-10-21)
  the fight level's spots never went in (no "backspawn:" line live after 2026-10-20 23:04, none in the simulator's runs
  from home); live 2026-10-31 11:57:17 Logan was bitten -46 and -39 beside the vampiric consort's spot (5243, 633), 3
  ahead of the pets (docs/NOTES.md "Maus 3 near-deaths"). test_sim `test_backspawn_on_arrival`.
  **Not from the store's kills** (since 2026-11-05): until then the store's kills of a stealther seeded a spot at the
  kill record's tile, which is Logan's tile at the kill, not the monster's spawn. Live 2026-11-05 10:16:55-10:17:30 a
  shade wolf "spot" at (5259, 653), Logan's tile at a 2026-10-25 22:40 kill, made the only tiles that saw two bound
  souls on the pets score 9.2 against 0 at Logan's vet pocket: 35 s, no bard skill (docs/NOTES.md "No bard skill from
  the vet pocket"). The purger's and blightmare's spots never came from kills. Lost with it: the Mausoleum's level 3
  shade wolf, nightstalker and consort "spots" at kill tiles (the files keep the observed ones), and every Tidal Tomb
  spot, which only kills had seeded (now its file's 15 first sightings, levels 2 and 3). Ossuary and Cavernam had none
  either way: no stored kill of a stealther there, and their files (rag witch, sandshark, wendigo) aren't read. test_sim
  `test_bard_kill_tile_spot`.
- **The closed area round a vampiric consort's spawn spot** (since 2026-10-31; user after the 11:57 death: "I'm not
  going to stand unguarded near where the vampiric consort spawns since her stealth backstab + bleed is deadly";
  "getting hit by a weaker stealther like the shade wolf isn't a huge deal compared to 'forgotten soul and consort are
  on Logan at the same time' which spells death probably"). A tile within `aggro.STEALTH_CLOSED_R` 5 of a live spawn spot
  of an `aggro.STEALTH_CLOSED` type (the vampiric consort only) is closed to Logan unless a pet stands within
  `STEALTH_GUARD_R` 1 of it or nearer the spot than it (`aggro.View.stealth_closed`; by tiles, not sight: a hidden one
  walks round to its victim). 5: of the bites by a stealther coming out of hiding within 3 of its known spot over 43
  captures the victim stood 1-4 from the spot (the consort's 8: 2-4; sim/stealth_scan.py), plus a tile. Applied:
  - the approach ("toward a target") stops before a step onto a closed tile that is no farther from the spot than
    here (`Team.closed_step`, the walk's stop) and holds there, the target kept, while neither we, the pets nor the
    target move (`hold_key`); the fight's 15 s drop (`PIN_S`) ends it. Logged once: "toward a target: stopping at
    (5245, 637): (5245, 636) is 3 from the vampiric consort's spawn spot (5243, 633) with no pet beside us";
  - every tile picker that ranks by `stand_score` (the reposition, off the tank, the stand-off, the loot and vet tiles,
    the retreat, the cover, the bard's step and peek, the step-in's plan) costs a closed tile `STEALTH_CLOSED_COST` 100,
    as a --never-aggro monster's sight: taken only when no open tile is left;
  - the loot: a corpse with a closed tile within reach takes an open one (`Team.loot_tile`), else waits ("not looting
    ... yet: the corpse at ... lies within 5 of the vampiric consort's spawn spot ... with no pet beside us ...; waiting
    for the pets to stand by");
  - the patrol: no waypoint within 6 of a live spot (`crawl.Crawl.closed_wp` in `dangerous`), and during a patrol walk
    each live spot is a Mover danger zone (`stealth:x,y`, `Team.around_stealth`), so its route bends round it where it
    can. Not the fight's walks: as standing zones a vet walk to a pet 7 off went 101 steps round her spot in the replay,
    away from the pets. So a walk to a guarded tile inside the area (a loot, a vet tile) can cross unguarded ones.
  **Live**: a death of a consort seen within `tamer.STEALTH_DEAD_R` 12 of a known spot of hers opens the spots there for
  `STEALTH_RESPAWN_MIN_S` 180 s ("backspawn: the vampiric consort died at (x, y); its spawn spot(s) ... open for 180 s";
  `Team.spot_live`): live her one respawn seen came 346 s or less after the death (11:51:09 -> by 11:56:55), so half that
  [INFERENCE]. The shade wolf and the nightstalker keep the soft rule above only (`aggro.BACKSPAWN_OFF` takes a type out
  of it altogether: the batch's test variant). It helps where she is home; one pulled off her spot, or a spot not known,
  is not covered. Replay and batch: docs/SIM.md, docs/NOTES.md "Maus 3 near-deaths". test_sim
  `test_approach_short_of_consort` (fails before), `test_consort_lurk`, `test_consort_spot_open_after_death`; test_crawl
  `test_consort_spot`.
- **Line of sight in a fight** ("situational": between two rooms, stay out of sight of the room the
  pets aren't fighting in; "if it's easy to stand out of LoS of a caster like the banshee while still
  being able to heal our pets ... it's better"): every 3 s, a tile within 2 steps that keeps the pets
  near us within `--vet-range`, out of a Charge's reach, with a better score (idle monsters that would
  see us x 10 by weight, a never-aggro one x 100, casters in war mode with sight of us x 1; 0.3 a step);
  never mid-channel.

**In and out of a dungeon** (user 2026-10-13: you can't recall in a dungeon except near a gold
moongate, and never near a red one).

- **In:** `--enter-via X Y` (repeat) steps onto those teleporters in order after the recall in. The tile
  is the teleporter itself, the one whose step the server refuses before it moves you, not the tile
  you stand on when it does (live 2026-10-15 three of the four were one tile off; NOTES "Getting in
  and out of the Mausoleum").
  - The approach is the tile the route onto each one arrives from (a teleporter on stairs is entered
    from one side only).
  - **Through by another step** (`walk_in_through`, since 2026-10-18): within 3 tiles of a teleporter's known
    arrival (the store's teleporters), it and those before it count as passed. Live 21:05:41-43 the step off the
    tank under attack went onto (5522, 636), a teleporter beside the known (5522, 637), and out to Maus 3; the walk
    on to it aborted "no route from (5199, 736)". The tiles the fight steps choose from (`Team.tiles_within`:
    spacing, reposition, the pull spot, the back-off) leave out known teleporter tiles and the tiles beside them.
  - **Started inside** (`resume_inside`, since 2026-10-18): with `--enter-recall` where no recall is allowed
    (escape.recall_forbidden), the hunt is `--spot` or the last `--enter-via`'s known arrival; on its level (the
    crawl's floor from here holds it) the run hunts from where it stands, else it walks the rest in from the first
    `--enter-via` teleporter it can reach. Live 21:29:58 a restart 48 tiles from `--spot` tried to recall.
  - **The pets follow the whole way** (since 2026-10-15, as the user does it, capture 20261013_204518: one
    "All Follow Me" after the landing for all four teleporters, the first "All Guard Me" on the fight
    level; live 22:20:56 the runner's "All Guard Me" at the landing set the pets fighting there and Logan
    walked 75 steps to the first teleporter alone). A pet farther than 8 tiles or out of view stops the
    walk: 5 s for it to catch up, then "All Follow Me" again and 20 s more, else Abort. **A pet in view farther than
    `COMMAND_R` (12)** doesn't hear that command (since 2026-10-24; [INFERENCE] from the captures: a pet 11-13 off came
    on 9 of 15, one 15-17 off on 0 of 7), so first the walk to within 8 of it ("<label>: GraveRobber at 17, beyond a
    command's reach (12); going within 8 of it", `fetch_pet`), stopped by an attacker on us. Live 2026-10-24
    18:26:46-18:27:50 "All Guard Me" on the first level sent GraveRobber 17 off after a reanimator apprentice and a
    corpse eater; three "All Follow Me" didn't reach him, the walk aborted and the escape left him there. test_sim
    `test_walk_in_fetch_pet`.
  - **Attacked on the way** (something swinging at us, or our hits falling: a calamity casts from 13
    tiles): "All Guard Me" and the fight tick's order (stand-off, a potion, the pets' care, the pets at
    what is on us, our kills looted) until nothing attacks us for 4 s (at most 90 s), then "All Follow Me"
    and walk on. Live 22:33:39, with only the pets' care, Logan stood among the mobs dying.
    **While waiting for the pets too** (`_wait_together`, since 2026-10-26; the walk in's waits and the walk out to
    the gate's): a hit or an attacker ends the wait for that fight, then the wait starts over; still attacked when the
    fight's 90 s run out, the walk goes on its own way (the walk in: no pets, Abort; the walk out: back to the pets for
    a planned leave since 2026-10-31, "Pets" 6, else on to the gate).
    Simulator 2026-10-26 (tidal_tomb seed 3, the leave at time up): "to the moongate: waiting for the pets" with
    both 9 tiles off, an oozing noughtilus took Logan from 100 to dead in 18 s with no potion. test_sim
    `test_wait_pets_attacked`. **An awake shy monster's shot on us ends the wait too** (since 2026-12-13,
    `Team.shot_here`: one of `shy_threats` that sees us within `CASTER_R` / `RANGED_R`; once a wait): "<label>: the
    watcher idol awake and shooting at us here on the way in; the pets guard, out of its shot", and the walk's fight,
    whose care steps out of the shot (`Team.cover`, by the pets' vet reach; the pets-first rule for the teleporter itself
    as before: no step through it without them). Live 2026-12-13 20:16:58-20:17:08 Logan waited for the pets beside
    Mount Petram level 1's strip in four idols' shots until the first hit, then stood there 8 s, dead (docs/NOTES.md
    "Mount Petram: dead to the idols at level 1's strip"). sim/fight2017.py replays it; test_sim
    `test_petram_idols_strip`.
  - **Pet commands are spaced** (`tamer.SAY_GAP_S` 0.6 s after the last one said, since 2026-12-13): the server drops a
    speech within ~0.5 s of the last one it took ("Ignoring speech request (speech throttle)."; 98 commands lost so in
    22 captures). Live 20:16:53 the walk in's "All Follow Me" 0.27 s after an "All Guard Me" was dropped, the pets stayed
    guarding into the idols by the strip. With the commands delivered, the walk out's stand for a monster coming
    (`walk_in_fight`, way "out") now ends `WALK_IN_CALM_S` after the last tick one was coming, not the moment one stops
    closing in: in the simulator a duck put a giant pincer crab one tile farther, the stand ended with "All Follow Me"
    0.6 s after its "All Guard Me", the pets left the crab and it pinched Logan (test_sim `test_tidal_leave_crab` seed
    20); the throttle had dropped that follow before.
  - **Shot at on the walk to the teleporter: the pets guard, Logan walks on** (`walk_in_guarded`, since 2026-12-14;
    user 2026-12-14; the walk in's legs to an `--enter-via` teleporter only, not the walk out nor a red flight). Live
    2026-12-14 00:32:25-37 the walk to Mount Petram level 1's strip on "All Follow Me", the pets 1-2 tiles behind Logan:
    three idols woke 4-6 tiles off him, their volleys all on him, 100 -> 30 through the strip (docs/NOTES.md "Mount
    Petram: the four live strip passes of 2026-12-14"). Now, within `TELE_DASH_R` 15 route steps of the teleporter, the
    walk stops (`walk_in_stop`'s `SHOT_AT`) once an awake shy shooter's shot reaches us (`Team.shot_here`) or a hit or an
    attacker comes with nothing but such shooters on us (`guard_shooters`: every attacker `aggro.shy`, the idols by
    `aggro.SHY_EXTRA`); a melee monster on us goes the dash's way below, and farther out all goes as before (the
    simulator's Mausoleum walk in guarded at a calamity 58 steps out: the phoenix stayed casting there, out of a
    command's reach, and was left on Maus 2). Within `GUARD_FOLLOW_STEPS` 6 route steps there is no guard: the dash
    below ("<label>: the <kind> shooting at us N steps from it; through it now" for a shot without a hit; the guard's and the follow's
    0.6 s apart held Logan on the strip's row in the simulator, dead on it once). Farther out: "<label>: the <kind>
    shooting at us on the way in; the pets guard, walking on", "All Guard Me"
    (`Team.say` spaces it, `tamer.SAY_GAP_S`), and on to the tile before the teleporter at flight pace with no stand (a
    ready heal potion below `--heal-at` on the way; held on the way: "<label>: held on the way; the pets take what's on
    us", the stand, then on); "All Follow Me" `GUARD_FOLLOW_STEPS` route steps from the teleporter ("<label>: the pets
    guarded the way; 'All Follow Me' N steps from it"; no route count on the way: "... 'All Follow Me' beside it"); beside
    it the step through once both live pets are within `tamer.FOLLOW_R` of it, else after at most `GUARD_WAIT_S` (0 s:
    "<label>: the pets not all within 3 of it (Bussin at 9); through, they follow in view"; on "All Follow Me" a pet in
    view comes through with us, one left behind is claimed later). Tuned in sim/fight2017.py (the 20:17 and 00:32
    passes, Challenger week): a follow on the pets' first hit on an idol came 0.6 s after the guard (the casters hit
    from where they stand: the guard doesn't make them the idols' nearest), any wait beside the strip cost Logan more
    than it brought; against main's dash about even on the follow-taken passes (2-4 less idol damage a pass, a higher
    floor), much better with the follow lost (docs/SIM.md "Mount Petram: the pets guard on the walk to the strip").
    test_sim `test_petram_idols_strip`.
  - **An idle melee monster by the way ahead** with Logan in front: the same trap as the walk out's (below), but the
    pets-first rule is off here (`LEAD_IN` False): the walk in has no stop for a monster coming in war mode, so after
    the wake it walks on with the pets on follow and the monster on them. On Tidal Tomb 95 % of the leads were the walk
    in's, with no change in level 2's deaths, but with it on test_ossuary_hunt (one seed) went another way and timed out
    on its leave (a 2-min stand at a sand muck on the walk out) (docs/SIM.md "Tidal Tomb: the pets first by an idle
    melee monster").
  - **The transit walks: the pets first** (2026-12-19; P5, P6, P7, P15; run review
    hunt-20261219-133617-976d findings 1 and 2: 63 % of that run's damage on Logan came on the walks between levels).
    Every switch below is off: on Tidal Tomb level 3's batches the walk-in rules on all legs added 6-7 runs with a Logan
    death in 144, and the simulator can't judge the flight rules (docs/SIM.md "Tidal Tomb: the transit walks";
    docs/NIGHTLY_TODO.md `walk-in-pets-first`, `flight-guard-a-level-down`). **But the walk in's leg to each teleporter
    in `PETS_FIRST_VIA` has `WALK_IN_COMING`, `LEAD_IN` and `LEAD_KILL` on** (`HuntLoop.pets_first_leg`; since
    2026-12-19 `((6609, 2060),)`, Tidal Tomb level 1's leg to level 2 on the level 3 walk in; run review
    hunt-20261219-182310-3522 finding 2: the noughtilus by (6644, 2050) and the corridor nest woke on Logan on every
    crossing, ~660 of that run's 1908 on him; level 3 batches 33 -> 33 runs with a death in 144, value +0.9 %, level
    1's damage on Logan 154 -> 34 a crossing, its time 170 -> 343 s; docs/SIM.md "Tidal Tomb: level 1's leg pets
    first"). Its lines are those below ("for the pets to lead", "the pets at it from here ('All Kill')", "… coming on
    the way in; the pets guard"). With them on:
    - `WALK_IN_COMING`: the walk in's legs (not a planned leave's `--leave-via` legs) stop for a monster coming at us
      (`HuntLoop.coming`, the plain walk out's stop): "<label>: pincer crab in war mode 9 tiles off coming on the way
      in; the pets guard", the stand (`walk_in_fight`, on while one still comes); within `TELE_DASH_R` the dash unless
      a war-mode monster stands by the way ahead ("<label>: <kind> … coming N steps from it; through it now" / "…; no
      dash: the way there passes the <kind> at (x, y)"). Never while deprived of oxygen.
    - `LEAD_IN`: the lead above on the walk in's legs; `LEAD_KILL`: when the lead finds no step-back tile (the pets on
      follow trail Logan, out of its range while he is in it), 'All Kill' at it from where the walk stopped, short of
      its reach, and a hold up to `LEAD_HOLD_S` for the pets on it: "<label>: the idle bottomfeeder 0x… at (6646,
      2024) reaches step 6 of the route (reach 1) with us in front; no tile within 4 steps where a pet is the nearest
      of us to it (pets …); the pets at it from here ('All Kill'), holding short of it", then "<label>: the
      bottomfeeder gone" (or "… on us", "… still up after 6 s"). Live 13:37:21-31 the walk went past a pincer crab awake
      1 off Logan onto that bottomfeeder: its grip, five feeds, 100 -> 63.
    - `LEAD_GUARD` (since nightly 2026-12-24): no 'All Kill' at one no pet sees, they ignore it (docs/SIM.md "Tidal Tomb:
      the walk in's hold": 19 of 137 such leads ended with it on Logan, no pet seeing it in all 19). 'All Guard Me',
      the hold, and from its wake on the walk's fight: "…, none seeing it (they ignore 'All Kill'): 'All Guard Me', here
      till it comes".
    - `LEAD_EYES` (since nightly 2026-12-24): every one of the lead's holds (`HuntLoop.lead_wait`) reads the events and
      steps off a hit due on our tile (a dig, a wind-up) and out of an awake area hitter's reach (the oozing noughtilus's
      ooze), then holds on for its rest; the walk's fight does so before its 'All Guard Me' too.
    - `FLEE_FORGET`: through each teleporter of a flight (`walk_in_rush`) the hostile players out of view are dropped,
      they are on the level behind: "<label>: <name> last seen at (x, y), on the level behind: not fled from here".
      Live 13:51:11 the flight across level 2 still roped "281 -> 282 tiles from the nearest hostile player".
    - `FLIGHT_GUARD`: a flight with no hostile player tracked and a monster on us or coming: 'All Guard Me' and on at
      the flight's pace, no stop ("to the moongate: ironscale grouper in war mode 10 tiles off, no hostile player
      tracked; the pets guard, walking on"); no rope while it holds; 'All Follow Me' `FLIGHT_GUARD_CALM_S` 3 s after
      the last one on us or coming, with a pet `FLIGHT_GUARD_LEASH` 10 off (while it still hears it), `FLIGHT_FOLLOW_R`
      8 from the gate, or a hostile player tracked again ("to the moongate: <why>; 'All Follow Me'"); beside the gate
      up to `FLIGHT_REGROUP_S` 8 s for the pets while no hostile player is tracked and nothing is on us ("to the
      moongate: the pets guarded on the way and no hostile player is tracked; up to 8 s for them beside it (…)").
      `ROPE_AWAKE_CLOSE_R` 12 (0 off): no rope landing nearer than we stand to an awake melee monster within 12 of it
      (it closes on the landing within the cooldown). Live 13:51:10 the rope landed 4 off a grouper awake 12 off him.
      The same wait beside each teleporter of a flight's walk (`walk_in_rush`, since 2026-12-22: "<label>: no hostile
      player in view; up to 8 s for them beside it (…)"). Live hunt-20261222-091902-e773 09:43:48: the losing fight's
      leave stepped onto TT 3's 7161,2221 with FlUOrencePugh not beside it and she stayed on level 3.
    - **A pet left on the level behind is out of the leave** (`Team.landed(leaving=True)`, since 2026-12-22): a leave's
      teleporter leg (`walk_in_rush`, `walk_in_legs` kind leave) that lands without one drops it from the roster until
      home ("the leave goes on without <name> (on the level behind; the stablemaster's at home)"): no "out of view"
      leave for it, no call-off at the gate, no walk back to the pets for it. Home it is on the roster again (one
      `pet_left_behind` juncture, the run start's re-gear fetches it). Live 09:44:13-30 the same run: at level 2's gate
      "leave called off ... the pets aren't with us at the gate (FlUOrencePugh out of view); back to the pets", then 11
      steps back among five awake monsters for her, dead beside the gate. test_loop_hunt `left_behind_leave_run`.
  - **Attacked near the teleporter** (`walk_in_dash`, since 2026-10-20; live 22:57:15-31 Logan stood fighting 13
    steps from 5522,637 until the user walked him through to Maus 3): attacked within `TELE_DASH_R` 15 route steps
    of the teleporter walked to, no stand: "<label>: attacked N steps from it; through it now", "All Follow Me"
    without waiting for the pets, on to the tile before it at flight pace with no stop for the attackers (a ready
    heal potion below `--heal-at` on the move, no stop), then the step through with no wait for the pets beside it. Farther
    out it still stands. The leave gate's `GATE_DASH_R` below is the same rule. **Not past monsters ahead** (since
    2026-11-02; live 16:27:58 the dash on Tidal Tomb level 1 went in among a lowtide scavenger, a bottomfeeder and
    crabs by the teleporter, the bottomfeeder's grip held Logan 2.6 s, dead; docs/NOTES.md "Tidal Tomb: dead dashing for
    the teleporter"): a monster in war mode, not one already beside us, within `DASH_CLEAR_R` 1 of the way still ahead
    (`HuntLoop.dash_blocker`): "<label>: attacked N steps from it; no dash: the way there passes the <kind> at (x, y)",
    and the stand (`walk_in_fight`) instead. Nor past an idle gripper there (`DASH_IDLE_GRIP`, nightly 2026-12-25; live
    00:54:02-05, hunt-20261225-001254-9dd0: a noughtilus woke 13 steps from Tidal Tomb level 1's teleporter, the dash
    went into the bottomfeeder asleep beside it, 15 and 32 of feeds): the stand, then the pets at it first
    (test_sim `test_tidal_dash_idle_gripper`, `test_tele_dash_idle_gripper`); not every idle one (docs/SIM.md "the crowd
    at the teleporter down"). **The lead's hold hears what comes on behind it** (`LEAD_HEAR`, nightly 2026-12-25): the 6 s
    hold behind an 'All Kill' at the monster ahead ends on a hit on us or another awake monster coming, and the pets
    guard. On the tiles of 2026-12-19 18:24:56 (hunt-20261219-182310-3522) a bottomfeeder walked up in it: 'All Guard Me'
    at 4 s instead of 10, its feeds on Logan in 4 seeds 126 -> 70 (test_sim `test_tidal_walk_worst_moments`). **Held on
    the dash** (`Mover.held`: a grip, a net): the dash ends, "<label>:
    held on the dash; the pets take what's on us", the stand, then the walk on. sim/fight1627.py replays the live
    layout; test_sim `test_tele_dash_blocked`. **No potion stop on the dash** (since 2026-12-14; live 21:33:55-58 an
    amber elemental woke beside Logan 4 steps from Mount Petram's north strip, the dash's potion stop at 77 held him
    1.52 s beside it in its shards and a broken idol's volley, dead on the strip by 1 hit; docs/NOTES.md "Mount
    Petram: dead dashing past an amber elemental"): the dash's potion goes out between its steps (**Heal potions on
    the move** under "Pets"), as does the guarded walk's. **A one-way teleporter's firing move at once** (`teleport`):
    Shadowspire's and Mount Petram's strips (the seeds' `dirs` / `z` in harness/data/teleporters.json) never fire on
    the step onto them, only on the move from them; the move from it goes right after the step ("on it at ..., no
    teleport on the step onto it; the move from it (direction d) fires it") instead of `TELEPORT_WAIT_S` 1 s first.
    Any other teleporter keeps the wait. sim/fight2133.py replays the live layout; test_sim `test_petram_dash_melee`.
    **Tidal Tomb level 2's walk in is fought** (`--fight-via 6718 1984` in its command since 2026-11-13; live 16:19:15
    the route to the teleporter went through seven idle monsters by it, the
    dash's end beside an idle bottomfeeder that gripped Logan, 85 -> 0 in 1.2 s: neither rule above stops for idle
    ones). sim/fight1619.py, the live layout, 24 seeds: deaths 23 walked, 23 with idle monsters blocking the dash too,
    24 with `LEAD_IN`, 3 fought (docs/SIM.md "Tidal Tomb: the crowd at the teleporter down"). **Aegis Keep level 2's
    leg to (5874, 246) is fought too** (`--fight-via 5874 246` in the level 3 and 4 commands since 2026-12-19; live
    17:53:11 "attacked 14 steps from it; through it now" went down the one-tile stair past a chaos warrior and a
    skulker idle on it, a second warrior on him: four chaotic swings, each a bleed stack and 15 off his armor, at the
    live dash's 1.55 steps a second, dead on level 3's arrival with the bleed running; docs/NOTES.md "Aegis Keep: dead
    dashing for the level 3 teleporter"). sim/fight1753.py, the live layout and the live dash's step gaps, 24 seeds:
    deaths 7 walked, 1 fought (docs/SIM.md "Aegis Keep: the stair to level 3").
  - **A monster on the teleporter's tile** (since 2026-11-10; `HuntLoop.teleport`, `onto`; live 23:01:08.83,
    hunt-20261110-224149-29c6: a bottomfeeder stood idle on Tidal Tomb's (6718, 1984), the step onto it was refused at
    24/25 stamina, "no teleport after 3 steps" sent the run into the escape, whose two more tries of the same step it
    stood through gripped and fed on, dead at 23:01:23.6; docs/NOTES.md "Tidal Tomb: dead at the teleporter down,
    gripped"). A step onto a teleporter refused with a mobile on its tile (not ours: our pets never block) is no
    teleporter fault. Below full stamina (a shove needs full: "Shoving and stamina" in docs/SIM.md) a stamina potion,
    else up to `TELE_STAM_WAIT_S` 2.5 s for the regen, and the step again ("the teleporter at x,y: the step refused with
    a bottomfeeder on it at stamina 24/25; again at full (a shove)"), `TELE_SHOVES` 2 times. Still refused
    (`TeleporterOccupied`) with a monster on it: the stand (`walk_in_fight` with the tile as `clear`: what stands on it
    is the target, potions, vet supplies and the stand-off meanwhile) until the tile is free ("… is free"), whatever
    else is on us, then back beside it and the step again, `TELE_CLEAR_FIGHTS` 2 such fights. Every caller of the step
    takes it: the walk in's legs, the escape's and a red's rush (`walk_in_rush`), the leave up, the oxygen hop. No
    fight with a hostile player in view, without pets, or for a player or another's pet on the tile: the error as
    before. A hold with nothing on the tile: waited out, the step again (not a try). sim/fight2301.py replays the live
    layout; test_sim `test_tele_occupied`.
  - **A way shut by ground items** (since 2026-12-16; `agent_link.WalkShut`, `Mover.shut_by`, `HuntLoop.shut_wait`;
    live 02:18:11, 02:24:29 and 02:29:41 three runs ended "to the teleporter at 7588,2100: no route from (7578, 2121)"
    and the escape: Inferno level 1's gateway portcullis was down across (7585-7591, 2103); docs/NOTES.md "Inferno: the
    gateway's portcullis"). A walk with no route even past mobiles whose map alone has one names the impassable ground
    items on that route and raises `WalkShut` instead of the plain no route. A walk in's leg (the walked one and the
    fought one) then stands where the walk stopped, "to the teleporter at x,y: the way is shut (a portcullis on (7588,
    2103), …); waiting up to 120 s for it to open", tries the way again every `GATE_SHUT_POLL_S` 3 s (the fought leg's
    rounds in between: what comes is fought), and on arrival "… the way is open again after N s". Still shut after
    `GATE_SHUT_WAIT_S` 120 s: the leave by the gold moongate as for the run's end (`walk_in_shut_leave`, `walk_in_end`:
    "LEAVING the walk in by the gold moongate at (x, y): to the teleporter at x,y: the way still shut after 120 s (…)"),
    the recall home, the rest and back in, the visit counted towards `WALK_IN_SHUT_MAX` as "A leg with no route" below;
    with no gold moongate in reach, or on a leg that isn't the walk in's, the error as before. The leg's tile before the
    teleporter (`near`) comes from the map alone when the items shut the way already. A no route that no ground item in
    view explains is "A leg with no route" below. test_sim `test_inferno_gateway_shut`.
  - **Yellow-bar creatures out of war mode are scenery** (since 2026-12-16; docs/NOTES.md "Inferno: the yellow-bar pack
    animals by level 1's gateway"): the rule of the targets above (`threats.FLAG_YELLOW_BAR`, P19). A non-player with
    flag 0x08 (blessed: nothing hurts it) not in war mode is an `npc`, so `combat.attackable` and everything built on it
    skip it: no target, hold, front, step-in, duck or pull-budget weight (`aggro.View` takes attackable ones only).
    The walk goes past them or, wall to wall, through them with a shove as through any mobile. Before, Inferno level
    1's three gateway pack animals held each walk in 40 s to 6 min (step-ins, fronts, ducks, the pets sent at them
    15 s each). test_sim `test_inferno_gateway_blockers` (110 -> 26 s, and a wall of them before the strip: one
    shove).
  - Before each step onto a teleporter (not after a dash), every pet within 3 tiles of it, else the waits above.
    A caution: on "All Follow Me" pets come through with us while in view (user 2026-10-20, Outlands), not only
    from within 3 tiles. `--songs`: a song due before each leg.
  - **A hostile player on the way** (since 2026-10-22; live 18:53:48 the red Botan, in view from the first level
    on, killed Logan on the second while the pets guarded and he played Area Peace: docs/NOTES.md "Dead on the walk
    in to a red"). The threat checks of the hunt level run on the walk in too: a red in view or "… is attacking
    you!" ends it at once ("walk in: <why>"). The user's rule:
    - **A gold moongate within `GOLD_GATE_STEPS` 120 route steps** (the first level's three): "walk in: gold
      moongates from (x, y): …", "LEAVING the walk in by the gold moongate at (x, y): <why>". It is the gate's flight
      (`flee_out`: "All Follow Me" with no wait, away from them first when the way passes them, ropes, potions and
      the vet on the run, no bard skill), and it switches to another gold gate when the way to this one passes them
      ("to the moongate: the way to (x, y) passes them; to the one at (x, y) instead"). Then **through the gate** to
      `--gate-dest` ("moongate to Totem: arrived at …") and the recall home from there (`gold_gate_out`, `use_gate`:
      the click and menu the crimson leave uses), a `threat` juncture, the drop-off, `--pk-wait`, and back in. Never
      the recall beside the gate (user 2026-12-15, after the flight from Lady Apocrypha on Inferno level 1 at 23:02
      ended in a 2.57 s recall cast at the gate: "Recalling at the gold gate when running from a red gives them an
      extra 2.5s to attack and interrupt the recall cast, the runner should just use the gate to escape"); only when
      the gate won't take us (no `--gate-dest`, no such row, no menu): "the gold moongate at (x, y): …; the recall
      beside it instead".
    - **Past the first teleporter: any moongate for the living within 120 steps, nearer than the next teleporter**
      (since 2026-12-24; the deeper levels' crimson ones: `gold_gate_way` with `living`, `known_gates`; Mausoleum 2's
      teleporter is the nearer one, so it still dashes on): "walk in: moongates from (x, y): …", "LEAVING the walk
      in by the moongate at (x, y): <why>", the same flight and through the gate. No recall works beside those: one that
      won't take us, "on through the teleporters instead". Live hunt-20261224-001353-5d2f 02:34:32 on Tidal Tomb level 2:
      KOR KimSatgat (red) 3 off, the flight ran for the teleporter 171 steps off with the crimson gate (6913, 2071) 88
      off; dead 18 s and 75 steps later. test_sim `test_walk_in_red_deeper_gate`.
    - **Back up through the teleporter we came by** (`walk_in_up`, `WALK_IN_UP`; since nightly 2026-12-24): to the gold
      moongate on the level above, when that is at most 120 steps in all and nearer than each of the two above whose way
      doesn't pass them (the crimson gate's counted `WALK_IN_UP_K` 1.25 times: its way isn't cleared, the way back is the
      one just walked); not with him standing on it, nor past him unless he is within 3 tiles of us already: "walk in:
      back up through the teleporter at 6834,2079, 103 steps to the gold moongate at (6642, 2062) there", then the first
      level's flight. That same death replayed with the red's own path: the crimson gate, 90 steps past him, 4 of 6
      seeds dead (122 and 152 on Logan in the other two); back up 6 of 6 out alive, 28-58 on him. test_sim
      `test_walk_in_red_back_up`.
    - **None**: "walk in: no moongate within 120 steps and nearer than the teleporter; on through the teleporters at
      flight pace, then the leave gate". The rest of the teleporters go at flight pace with no stop for
      attackers and no wait for the pets. On Maus 3 the visit's first act is the red's leave by the crimson gate
      ("LEAVING by the moongate: <why>, on the walk in").
  - **The run's end asked for on the way** (`ctl stop --after-trip`, `--timeout`; since 2026-12-06): the walk in reads
    it at each leg's start and every step (`walk_in_over`). Live 2026-12-06 19:47:55 (hunt-20261206-165604-605f) the
    stop came on Tidal Tomb level 1's fought leg, which never read it, and was taken only at level 2's arrival at
    19:51:48, with the whole wind-down still to come and a break due at 19:57.
    - **A gold moongate within `GOLD_GATE_STEPS`** (the first level's): back to it, fought through as a walk in's leg
      (pets on guard, what's in reach killed), then the recall home, a `leave` job event (`walk_in: true`), the
      drop-off, and the run ends at home with exit 0: "walk in: gold moongates from (x, y): …", "LEAVING the walk in by
      the gold moongate at (x, y): done", "the run is over (--kills / --timeout): not resting or going back in".
    - **None** (past the first teleporter): "walk in: done; no gold moongate within 120 steps: on through the
      teleporters, the wind-down on the hunt level", as before.
    test_sim `test_walk_in_stop_turns_back`.
  - **A leg with no route** (since 2026-12-16; P18, P19), not a way shut by ground items in view (above, which waits
    for it to open): taken while safe (`walk_in_safe`: hits at least
    `WALK_IN_SAFE_HITS` 80 %, nothing on us, the pets neither fighting nor down, no hostile player in view or on us),
    the leg is planned again where he stands, `WALK_IN_NO_ROUTE_TRIES` 3 times `WALK_IN_NO_ROUTE_WAIT_S` 5 s apart
    ("<label>: no route from (x, y); safe here: planning again in 5 s (1/3)"). Not a step back to where the route was:
    what cuts it may be out of view from there. Still none: the way is shut, and with a gold moongate within
    `GOLD_GATE_STEPS` the walk in turns back to it as for the run's end above ("LEAVING the walk in by the gold moongate
    at (x, y): the way is shut (…)"), home, the drop-off, the rest and back in on a new visit; shut on
    `WALK_IN_SHUT_MAX` 2 visits in a row, the run ends at home ("ABORTED: left the walk in (…); not going back in: the
    way in was shut 2 visits in a row", exit 1). Unsafe (or no longer safe during a wait), or no gold moongate in reach:
    the error and its escape (below) as before. Live 2026-12-16 02:18:11, 02:24:29, 02:29:41: a portcullis lowered
    across Inferno level 1's gateway corridor (7585-7591, 2103) ended three runs in a row by the escape (docs/NOTES.md
    "Inferno: the gateway's portcullis"; that portcullis, in view, is now the shut way above and waited out; this rule
    takes what no item in view explains). test_sim `test_walk_in_shut`.
- **Out:** `--leave-gate X Y --gate-dest NAME` (`moongate.py`; repeat `--leave-gate` for several: the easiest, below).
  - A leave that isn't a planned one (a hurt leave, a pet's, a hostile player's) says "All Follow Me" and walks to the
    gate (user 2026-10-17, after a time-up walk out on "All Guard Me" left the pets fighting behind: "all follow me to
    run out, not all guard"), and says it again beside the gate. **A planned leave** (time up, `--kills`, the return
    rule) **fights its way to the gate** (below). Then it double-clicks the gate from that tile, as Logan did (the step
    onto it only when the gate item isn't in view), and picks the destination by its label. **Beside it a floor below**
    (since 2026-12-05): the click answered "That is too far away." (500446) or "Target cannot be seen." walks up beside
    the gate, within `GATE_USE_DZ` 10 of its item's height (`moongate.gate_z`), and clicks again: "the moongate: too far
    from (5372, 748, -15), its item at z 15; up beside it". Live 2026-12-05 17:32:59 (hunt-20261205-163346-de01) a walk
    along Maus 2's lower hall ended at (5372, 748, -15), beside the west gate on its dais at z 15 (the tile has both
    heights); the click got 500446 and the run failed (test_sim `test_maus2_gate_from_below`; before: three escape tries
    the same, ABORTED).
  - **A planned leave fights its way to the gate** (since 2026-11-03; user, after the Maus 3 death that night: "If
    we're not fleeing a red it sure seems like we should just fight as normal to the gate. We die so often when the
    runner 'walks out'."; docs/NOTES.md "Ensnared on the walk out": the plain walk took Logan ahead of the pets to 4
    tiles of an idle shadowguard, it woke on him and ensnared him twice). The whole way to the tile beside the gate is a
    fought leg (`HuntLoop.leave_fought`, `walk_in_fought`, as `--fight-via`'s below): the pets on 'All Guard Me', each
    round the hunt's fighting (`combat_step`: what's in reach pulled and killed, the step-in or back-off from a shy
    one's first sight, 'All Patrol' at one, the hold for what sees us, cover, songs, potions, the loot), the pets healed
    and with us before each advance, the walk on toward the gate stopping on the patrol's stops (`fought_stop`); at the
    end 'All Follow Me', beside the gate again. Log: "to the moongate: fought through", the fight's lines, "to the
    moongate: route N steps from …". It stops short ("to the moongate: <why>; stopping short"):
    - **a leave rule that isn't a planned one fires** (a hostile player, our hits below --leave-at with no heal coming,
      a pet dead, gone or too hurt; `leave_reason`): "a leave rule fired (…)", then "the rest of the way as a flight"
      (`flee_out`) or "as that leave" (the walk with no stops, called off once healed), as the hunt would leave; no wait
      for the pets at the leg's end. **Read on every step of the leg** (since 2026-12-05), not only between legs: live
      23:51:42 on Petram level 3 four mounted reds came into view 16 tiles ahead on a 55-step leg, the leg walked 8 more
      steps toward them and the rule fired at 1 tile when Maleficcarum's attack stopped it, dead 6 s later (docs/NOTES.md
      "Mount Petram: dead to four reds on the walk out"; test_sim `test_leave_fought_red_ahead`: the rule at 1-11 tiles
      -> at first sight, 17);
    - **attacked or hit within `GATE_DASH_R` 8 of the gate** (`GATE_DASH_HIT_S` 2 s): "attacked N tiles from it;
      through it now" (live 2026-10-17 19:04; user: "We were at the gate and Logan just stood there dying instead of
      going through"): no wait for the pets, onto the gate at its macro's pace;
    - **deprived of oxygen** under water, or **after `GATE_FOUGHT_S` 600 s** (0: no fought leg): the plain walk below.
    Simulator (docs/NOTES.md "Ensnared on the walk out", sim/fight2333.py): on the live layout, 96 seeds, Logan under 50
    hits in 5 runs -> 0, ensnared 27 times -> 2, the leave 30 -> 62 s; Maus 3 batches (2 x 192 runs) deaths 17 -> 9,
    none on a planned leave either side, banked an hour +1-3 %, the planned walk 89-92 -> 103-104 s (median); Tidal
    Tomb level 2 deaths 31 -> 33 of 192 runs (its block spread ~5), planned-leave deaths 6 -> 3; level 1 0 -> 0.
  - **The plain walk** (the leave's walk when the fought leg stopped short; the walk in's): attacked, the pets guard
    until it's over; a pet more than 8 tiles off or out of view, a wait for it (once it doesn't come in 25 s the walk
    goes on and waits beside the gate); an idle melee monster by the way ahead, the pets first (below).
  - **Several gates: `--leave-gate X Y` repeated** (since 2026-10-31; user: "the runner leaves by the yellow gate near
    the entrance, but if its time to leave it could leave by the easiest gate to get to"). One given is as before. Each
    with `--gate-dest` on its menu, on one level, or (with `--leave-via`, since 2026-12-05) on the hunt level and the
    one the teleporters lead to (below, "Down as well as up"); without `--leave-via` the crawl refuses gates on and off
    its floor ("crawl: the leave gates [...] are on this floor and [...] not: give --leave-gate moongates of one level,
    or --leave-via for the others"). The leave takes the easiest from where Logan stands (`HuntLoop.pick_gate`, `gate_ways`): in a red's
    flight first one whose way passes none of them (`passes_hostile`), then one not only through a spell field, then
    the least cost, the route steps plus the walk's danger (`way_danger`: what the Mover's soft zones add to its tiles,
    `Mover.danger_cost`, the planner's own weights; 20 steps, `GATE_AWAKE_COST`, for each awake monster and 10,
    `GATE_IDLE_COST`, for each unit of pull weight of each idle one whose aggro range takes in a tile of it in its sight,
    `GATE_IDLE_WEIGHTED`: since 2026-12-18 an idle Time Dungeon elemental (`aggro.weight` 3.0) 30 steps, before 10
    whatever it was; a fought walk out fights each one it passes). A planned leave names it
    in its first line: "LEAVING by the moongate at (6685, 2064): time is up; the easiest of 3 (34 steps; (6652, 2095)
    96, (6642, 2062) 71)" (after a gate's steps "+N danger", "past them", "through a field"; "no route"). A hurt leave
    or a red's chooses after its first acts (three routes take ~0.2 s on Tidal Tomb level 1): "to the moongate at
    (x, y): the easiest of 3 (…)". Chosen again on the way: when the walk fails ("to the moongate at (x, y): <why>; to
    the one at (x, y) instead, …"), and when a hostile player we didn't know of comes onto the way of a planned or hurt
    walk ("a hostile player on the way: <name> at (x, y)": to a gate whose way passes none, else on), and **on a planned
    (fought) walk when an idle monster comes into view on the way ahead** (since 2026-12-18; `gate_switch`,
    `GATE_SWITCH`; live 10:36 and 19:37 that day, Time Dungeon level 1: the walk from the south part to (7354, 1212),
    whose platform is reached only from the north-east round (7388, 1212), met an idle greater earth elemental by that
    approach, out of view at the leave's start, and it woke on Logan, the second time with an air elemental awake
    beside it: docs/NOTES.md "Time Dungeon: the leave walk into the gate approach's earth elemental (live 2026-12-18)").
    An idle monster not seen since the leave's pick whose aggro range and sight take in a tile of the route ahead prices
    the gates again from where Logan stands, the idle ones seen since then and out of view now where they were last
    seen; another gate whose way costs `GATE_SWITCH_STEPS` 10 less than the rest of this one's takes the walk, at most
    `GATE_SWITCH_MAX` 2 turns a leave: "to the moongate at (7354, 1212): the idle greater air elemental 0x… at (7391,
    1232) on its way ahead; to the one at (7338, 1220) instead, the easiest of 2 (84 steps; (7354, 1212) 79 +30
    danger)". The fought leg goes on to the new gate's tile (`walk_in_fought`'s `goal`), no 'All Follow Me' between.
    **So does a new plan of the route `GATE_REROUTE_STEPS` 20 longer than the rest of the last one's** (an awake
    monster's keep-out, a block; `gate_reroute`; live 2026-12-18 21:22:21, hunt-20261218-210505-c482: an awake apostate
    scout's reach made the 51-step way to (7354, 1212) 154 steps with (7338, 1220) ~72 off, and nothing priced the gates
    again): "to the moongate at (7354, 1212): its way planned again 38 -> 152 steps; to the one at (7338, 1220) instead,
    the easiest of 2 (65 steps; (7354, 1212) 152)". Not while the pets fight (`pets_busy`): the walk's stops hold for
    their fight and the keep-out of what they fight goes with it, so the fight comes first and the length before the
    detour is kept for the plan after it. test_sim `test_time_leave_reroute`.
    Only with several `--leave-gate`: Time Dungeon's command needs the arrival's own gate (7338, 1220) beside (7354,
    1212). Simulator (docs/SIM.md "Time Dungeon", "The walk out by the arrival's gate"): the walk out 234 -> 52 s
    (median), on Logan on it 88 -> 46 a leave, gold banked an hour +5.7 %, on Logan an hour -6.7 %, runs with a death
    33 -> 32 of 96. test_sim `test_time_leave_gate_switch`. The red's flight
    looks at every leg as the walk in's gold gates do (`flee_out`'s `choose`, `gate_choice`), and it is a dead end only
    when the way to every gate passes them (`dead_end`'s `others`). A menu without `--gate-dest` is closed again
    (`moongate.NoDestination`) and the leave walks to the next easiest ("the moongate at (x, y): no 'Totem' on its
    menu; to the next easiest of 2"), never to that gate again in the run. The leave margin and the crawl's route
    steps out (the return rule's T) are to the nearest. The `leave` event's `gate` holds the gate walked to and the
    walk's `walk_steps` and `walk_s`. Tidal Tomb level 1 gives its three golden gates (docs/OVERSEER.md §5); the
    simulator's level 1 (docs/SIM.md "Tidal Tomb: level 1's three golden gates"): the leave walk 139.5 -> 80 steps
    (median), 108 -> 57 s, banked an hour 111,229 -> 116,711, runs with a death 2 -> 2 of 288.
  - **Round the idle monsters on the way out** (`HuntLoop.leave_zones`, `LEAVE_IDLE_R` 12, `Mover.aside`, since
    2026-12-24; run review hunt-20261224-141006-5bb5 finding 1). The leave's walked legs (to the --leave-via teleporter,
    to the gate; planned or hurt) priced no idle monster: on Tidal Tomb 3 four leaves of the day went 0-2 tiles past the
    giant astral zoa idle at (7157, 2195), in a passage 20 wide, for 43, 42, 40 and 36. Now each idle monster seen on
    the leg has a zone of 8 the route swings round. The zone is cheap (`ASIDE_COST_X` 7 at its centre): a detour of ~55
    steps at most, else through. It is kept once the monster is out of view, to the leg's end. The first try, danger
    zones (`DANGER_COST_X` 30) only while in view, sent 7 of 96 leaves round in circles. Never a stop. Simulator, Tidal
    Tomb 3, `--at-hunt --minutes 60 --others`, `PACK_WEIGHT=(100,450)`, paired seeds, off / on:

    | | 96 from 17 | 192 from 113 |
    |---|---|---|
    | damage on Logan on the leaves | 2,757 / 666 | 6,786 / 1,202 |
    | damage on Logan a run | 140 / 117 | 148 / 120 |
    | runs with a Logan death | 2 / 3 | 10 / 8 |
    | pet deaths | 17 / 17 | 71 / 55 |
    | value an hour | 127,009 / 124,737 | 121,193 / 121,261 |

    (The death more at 17's seeds: seed 79, clean on its own.) 12 since the evening of 2026-12-24: live at 8 he passed
    the zoa at (7158, 2195) 9-10 off, it woke at 10 and hit him for 43 on the last steps (hunt-20261224-195224-f0e6
    20:02:23-27). 192 paired seeds from 17, 8 / 12: value an hour 122,045 / 123,642, runs with a Logan death 6 / 5, the
    giant astral zoa's damage on Logan 11,849 / 11,136, pet deaths 74 / 70. `FLEE_IDLE_R`, the same for a flight from a hostile
    player, stays off. test_sim `test_leave_round_idle`.
  - **The pets first by an idle melee monster** (since 2026-10-30, the user's "narrow rule" after the level 2 death at
    18:29: the walk to the gate took Logan, the pets 1-3 behind on follow, 2 tiles past an idle giant pincer crab; it
    struck from 2, pinched him in place 6 s, and a drowned mariner and a voidfin killed him in the hold; docs/NOTES.md
    "Tidal Tomb: level 2 death 2026-10-30 18:29"). Since 2026-11-03 the plain walk's only (the planned leave is fought
    first, above). The planned walk to the leave gate stops (`HuntLoop.idle_ahead`, in
    its stop; the walk in's `walk_in_stop` with `LEAD_IN` only) when one of its next 6 route tiles (`LEAD_LOOK`, the Mover's
    planned `route`) is within an idle melee monster's reach (`aggro.melee`: not shy, not a mage or ranged AI;
    `aggro.melee_reach`, the scenario's `melee_observed` `reach`: the giant pincer crab 2, else 1) plus 1
    (`LEAD_MARGIN`) in its sight, no pet as near it there (the pets followed step by step), and one of us already in
    its aggro range and sight (its wake under way: it takes the nearest of us it sees about 2 s later). Then
    `lead_pets`: the step-in's step-back tile (`tamer.Team.step_plan`, up to 4 steps and turns, `LEAD_STEPS`; a pet
    the nearest of us in its range and sight there, Logan out of its reach plus margin, not into the sight of an idle
    monster that doesn't see us already), stepped to, then a hold up to 6 s (`LEAD_HOLD_S`) for its wake, a hit or an
    attack. No such tile with a pet more than a tile off: up to 2 s (`LEAD_CLOSE_S`) for them to close up, planned
    again. The walk then goes on and its stops take what woke (a monster coming in war mode, an attack: the pets
    guard). No tile still (the pets trailing outside its range, dead, other monsters' sight): on past it as before.
    Once per monster a walk; never while deprived of oxygen. Log: "to the moongate: the idle giant pincer crab 0x… at
    (6911, 2060) reaches step 6 of the route (reach 2) with us in front; stopping at (6905, 2051) for the pets to lead:
    back to (6906, 2051) in 1 steps, out of its sight, Bussin in it" (or "…, AlaFlambe nearer by 1.3"), "…; stopping
    at (x, y) for the pets to close up", then "to the moongate: the giant pincer crab awake after 1.4 s, Bussin the
    nearest of us to it" (or "still idle after 6 s; walking on", "attacked or hit after N s holding for the …"); no
    tile: "…; no tile within 4 steps where a pet is the nearest of us to it (pets …); walking on". Simulator (docs/SIM.md
    "Tidal Tomb: the pets first by an idle melee monster"): on the live layout the crab woke on a pet 24 of 24 (on
    Logan 22 of 24 before), no pinch on him (7 before); level 2's runs with a death 51 -> 60 of 288 (two blocks, +5 and
    +4: within a block's spread of ~5; the batches diverge on any change), level 1 1 -> 3 of 96, Maus 3 1 -> 0. Not in
    the crawl's patrol or the fought legs (`walk_in_fought`, the oxygen legs): they stop for "a target in reach"
    (`pick_target`, the pull range: 8 with the pets) and fight it as the hunt does [from the code; not measured on the
    crab].
  - **The gate's approach fought** (2026-11-01 to 11-03; user on Tidal Tomb level 2: the walk out "run full bore past
    the combustive zoa to (near) the tile I mentioned earlier and get in a 3 way fight"; docs/NOTES.md "Tidal Tomb level
    2: the gate pocket's crossfire"): the planned walk's last 30 route steps were a fought leg, the rest walked. Since
    2026-11-03 the whole way is (above). Simulator then (docs/SIM.md "Tidal Tomb: the gate pocket's crossfire"): on the
    two live layouts Logan under 50 hits in 8 and 6 of 24 runs -> 0 and 0; with the whole walk fought 1 and 1 (fight1136,
    the ensnare model in). Level 2's live command also gives both crimson gates (docs/OVERSEER.md §5), so most leaves
    from the level's north half skip the pocket (banked an hour +21 %).
  - **The gate a level up: `--leave-via X Y`** (repeat, in order; since 2026-10-25). Tidal Tomb's level 3 has no
    gate known; the user leaves it "by going back to the crimson gate on lvl 2" (live 11:35:19 a step S onto
    (7161, 2221), 11:36:55 the gate at (6897, 1992)). While the walk rules find no route to the gate (the planner never
    routes over a teleporter), the leave first steps onto the `--leave-via` teleporter still ahead that they reach
    (`HuntLoop.leave_up`): a planned leave as the walk in goes (`walk_in_legs`, no song), a hurt leave or a hostile
    player's at flight pace (`walk_in_rush`). Then the gate as below. **With a hostile player known that leg is the gate's
    flight** (`FLEE_TELEPORTER`, `HuntLoop.rush_to`, since 2026-12-27; playbook P13, P12): `flee_out` with the teleporter
    as its goal, so never toward him, a leg away first, a rope when one is worth it; the walk in's `--enter-via` legs from
    a red too. Its lines are the gate's under the leg's label: "to the teleporter at 7161,2221: the way passes <red> at
    (x, y) (N tiles off): away from them first, toward (x, y)". The heat of battle doesn't hold it, as it holds a
    moongate [INFERENCE: no teleporter refused for it was seen]. Before, the leg knew nothing of him: live 2026-12-27
    19:55:16 it turned back into the red behind, dead (docs/NOTES.md "Tidal Tomb level 3: dead to a red on the way to the
    teleporter up"; docs/SIM.md, the same title; test_sim `test_tidal_red_leave_via`). Once through one, a hurt leave isn't called off
    for being healed: before that, the simulator's hurt leaves healed on level 2 and hunted there for the rest of the
    run. Level 3: `--enter-via 6609 2060 --enter-via 6884 1929 --fight-via 6884 1929 --leave-gate 6897 1992
    --leave-via 7161 2221 --gate-dest Totem`.
    **Down as well as up, and gates on both levels** (since 2026-12-05). Maus 2 has its own crimson gate in its west
    complex, (5371, 748) (the user took it live 2026-10-28), 241-281 route steps from the east room; from there
    (5522, 637) down to Maus 3 is 21-58 and Maus 3's crimson gate (5203, 703) 37 more. So Maus 2 gives both: `--enter-via
    5554 700 --enter-via 5507 701 --enter-via 5507 696 --leave-gate 5371 748 --leave-gate 5203 703 --leave-via 5522
    637`. `gate_ways` prices a gate with no route from here through the `--leave-via` teleporter still ahead
    (`teleporter_route`): the route to that tile plus the steps on the gate's level from the teleporter's known arrival
    (`off_level_steps`, the map from the store's arrival tile; Maus 3's gate: 37 from (5199, 737)), the walk's danger
    and the reds' checks on the leg on this level only; `via` holds the teleporter's index. `leave_up` with several
    gates takes `pick_gate`'s choice: on this level it is the leave's gate ("to the moongate at (5371, 748): the
    easiest of 2 (143 steps; (5203, 703) 210)"), on the other it goes through ("to the moongate at 5203,703: on another
    level, the easiest of 2 (95 steps; (5371, 748) 303); through the teleporters from 5522,637") and the leave picks
    again there. The escape says "escape: the leave gate is on another level, the easiest of 2 (…): …". The crawl's
    route steps out (the leave margin, the walks' move budget) count to the nearest way out: a gate on its floor, or a
    `--leave-via` tile on it plus the steps beyond ("crawl: the way out is the moongates at (5371, 748), (5203, 703)
    ((5203, 703) off this floor: steps to the --leave-via teleporter at (5522, 637), +38 beyond)"); before, with the
    gate off the floor, they counted to the arrival (test_sim `test_maus2_steps_out`, `test_go_home_maus2`).
  - **A leg fought through: `--fight-via X Y`** (repeat; each one also an `--enter-via`; since 2026-10-26, user: "in
    TT we'll always have to fight in 2 in order to get to 3"). The walk-in leg to that teleporter is fought, not
    walked (`HuntLoop.walk_in_fought`): the pets on 'All Guard Me' and each round the tick's fighting
    (`combat_step`: what's in reach pulled and killed, the back-off from a shy one's first sight, 'All Patrol' at
    one, the hold for what sees us). The pets are healed up and gathered before each advance (the crawl patrol's
    wait, or `Team.rejoin`), and the walk toward the tile before the teleporter stops on the patrol's stops
    (`fought_stop`). After `WALK_FOUGHT_S` (20 min) without getting there the leg aborts. Then 'All Follow Me' and
    through. Simulator: level 3 runs with a death 15 of 16 -> 9 of 16 (docs/SIM.md "Level 2's shooters").
    **The planned leave fights the same way** (since 2026-10-26 up through `--leave-via` onto a level the walk in fights
    through; since 2026-11-03 everywhere, above). The run's hard overall timeout (`--timeout` + 180 s) doesn't count the
    time spent in fought legs (`fought_s`). Tried 2026-10-30 on the hunt level and dropped then (docs/NOTES.md "Tidal
    Tomb: level 2 death 2026-10-30 18:29"): a fought leg from under water raised level 2's runs with a death in the
    simulator 21 -> 48 of 144 (docs/SIM.md "Tidal Tomb: the giant pincer crab's pinch"); the fought leave now stops
    short while deprived of oxygen, and level 2's 192-run block went 31 -> 33 (docs/NOTES.md "Ensnared on the walk out").
  - **A hurt leave is called off** once Logan is back at `--heal-at` on the way out and no leave rule
    fires any more (`HuntLoop.leave_called_off`; user 2026-10-15, live 20261015_171928 18:57:20-40: out
    at 8/100, 98 by the gate, then 10 s there waiting for the pets in a banshee's sight: "There's no point
    in running to the gate when he's fully healed"). "All Guard Me" at once (the pets were on "All Follow Me"
    for the leave; live 2026-10-21 09:49:34 none until the countess' kill 19 s later), then he walks back to
    within `--vet-range` - 1 of the nearest pet (`Team.rejoin`) and the hunt goes on.
  - **Through the gate on the way** (`HuntLoop.through_gate`): a jump from within 2 tiles of the gate to more
    than 30 tiles from it between two reads went through it and counts as the gate taken. Live 16:38:56 a hurt
    walk stepped onto the gate's tile and came out at Totem; its stop then read "healed" there, called the leave
    off, and the run hunted at Totem with the pets left in the Mausoleum. Until 2026-10-17 18:28 the distance
    alone counted, so a leave fired more than 30 tiles from the gate (most of zone 3) was "through" before a
    step and recalled inside the dungeon (live 18:28:22, the hits leave at 9/100: four recalls, then aborted).
  - **No recall inside the dungeon** (user 2026-10-17: "trying to recall out of the dungeon ... which is not
    allowed"): `escape.recall` refuses (RecallError, before the book opens) anywhere in a known dungeon box
    more than its `recall_r` from a gold moongate (`escape.recall_forbidden`, the Mausoleum's `dungeon` block
    in harness/data/sim/mausoleum.json, the simulator's rule too). Every recall goes through it: the hunt and
    lumber runners and `ctl recall`. The leave then fails as "unusable" and the run stops where it is.
  - **Attacked near the gate** (live 19:04, dead 2 tiles from it while the pets guarded): a planned walk out that is
    attacked within `GATE_DASH_R` 8 tiles of the gate doesn't stand and fight (`walk_in_fight`) but goes through at
    once: "All Follow Me" without waiting for the pets, the gate at its macro's pace. Farther out it still stands. The
    fought leave the same (`leave_fought`'s stop short, above).
  - **Something coming on the plain walk out** (since 2026-10-28; live 22:53 Logan died on Tidal Tomb level 1, docs/NOTES.md
    "Tidal Tomb: dead on level 1 on the way out"): the walk also stops for a monster in war mode within `COMING_R` 10
    that sees us, fights no one else and comes on (not a shy shooter) while it keeps coming nearer (`COMING_S` 5 s;
    `HuntLoop.coming`): "to the moongate: lowtide scavenger in war mode 9 tiles off coming on the way out; the pets
    guard". Then the stand as when attacked (`walk_in_fight`: 'All Guard Me', the fight tick's order), which on the
    way out also goes on while one still comes; within `GATE_DASH_R` of the gate, through it instead ("... coming 5
    tiles from it; through it now"). Live the route's first 3 steps went up a scavenger's way with the pets on follow
    behind Logan; in the simulator (test_sim `test_tidal_leave_coming`) the walk now stops at 9-10 tiles and the pets
    take it with Logan 8+ off (before: 1).
  - **The walk's guard stays out of the stand** (`walk_fighting`): `drink_on_the_run` (vet supplies, area
    peace between steps) doesn't run inside `walk_in_fight`, whose own order puts the stand-off and the retreat before
    the vet supplies on a pet (live 22:53:17.6-21.1 the guard drank and started the vet supplies on Bussin at 89 % with
    Logan at 29, then 6; the retreat came after his death). A planned walk out doesn't play the area peace "walking
    out past ..." (`walk_out_fought`): it stops for what attacks it anyway (live 22:53:08.8-14.6 the play cost 6 s
    beside the scavenger, -11, -33, -12, the pets on follow); a hurt leave or a flight still does. A guard that acted
    makes `HuntLoop.state()` and the Mover read the state again (live 22:53:22 "retreating ... at 31/100 hits" was read
    before the guard's potion and vet supplies, at 17.6).
  - **No walk pauses in a fight or on the way out** (`HuntLoop.no_idle` → `Mover.no_idle`): no humanize look-around
    or sidestep while walking out or with a monster in war mode in view (the same 19:04 death began with an 8.5 s
    pause 2 tiles from the gate).
  - **Hotkey pace**: pet commands, bard skills and their targets, songs, potions, vet supplies, war mode, the rope
    and the gate wait humanize `hotkey` 0.25 s / `hotkey_aim` 0.3 s / `gate_macro`, as Logan plays them off Razor
    hotkeys (ANTICHEAT.md §8.14).
  - **Fleeing a hostile player** (an urgent leave; `--rope`, default on): "All Follow Me" at once, then
    the run to the gate. An Adventurer's Rope jump only when one is ready **and no player is on us**
    (`rope_worth`, since 2026-10-17; user: "ropes are useful for getting through groups of mobs or getting a
    lead on a red while they're not currently hitting us ... its not good to just stand there and wait for the
    rope cast to resolve"): no player's "… is attacking you!" and no damage on us with a red within 12, in the
    last 3 s (`ROPE_CALM_S`); otherwise run. `[Rope` (0x03 speech, as Logan's client sends it), the farthest
    route tile within 9 in sight with no mobile on it (live jumps 7-10, an 11-tile target refused), its z walked
    along the route, named as the client names a click on it (`tamer.ground_at`, as the 'All Patrol' spot; until
    2026-11-09 graphic 0, and on Shadowspire level 1 all four ropes of the red leave came back 500237); a refusal
    ("That location is blocked.") ends the wait at once; 5 s cooldown. No bard skill
    on that walk (`pk_flight`). Logan fled reds this way three times (docs/NOTES.md "Logan Wolf's Mausoleum
    runs of 2026-10-14"); live 2026-10-17 13:40 the rope and a Peacemaking stood him 3 s under a red's
    Explosions (NOTES "Inn-room runs").
    At the gate: no second "All Follow Me", the gate's double-click and its menu's buttons at a macro's pace
    (humanize `gate_macro`, ~0.15 s; every leave but the planned end) (user 2026-10-15: "We do need to greatly
    speedup our activation of the red moongate though. My macro gets me out basically instantly"; live
    20261015_210709 21:57:21-25.4 the flight from Back Problems took 4.2 s from the gate's tile to Totem, while
    he hit Logan; in the simulator now 0.7 s). The click's answer is the gate's own (`moongate.answered`, since
    2026-12-07): its destinations menu, or a refusal (500119 "You must wait to perform another action.", the click
    again 0.6 s later, `GATE_CLICK_TRIES` 3; "That is too far away."; heat of battle). Any other gump is not it: under
    water the server's 'Oxygen' gump comes every 6 s (live 22:32:15.95, read as the answer, the 500119 after it unread).
  - **Never toward them** (`flee_out`, since 2026-10-21; live 10:35:13 Logan died roping and walking up the
    corridor two reds came down, NOTES "Dead leaving from two reds on Maus 3"). The hostile players (`hostile_spots`:
    reds in view, players in view named in "… is attacking you!", each kept where last seen for 20 s out of view)
    are noted on every hostile-player check, the leave's own included (`note_hostiles`; live 17:37:22 the leave's
    red was out of view before the flight's first look, NOTES "Dead from two reds on the gate's way"), and are
    danger zones on the Mover (`red:<serial>`, 6 tiles: the routes bend round them). Every 6 steps the way
    to the gate is looked at again, and at once when one not known before comes into view; when it comes within
    10 of one of them nearer than we stand and he can cut it off (`passes_hostile`, `cut_step`, below; one out of
    view: 5 tiles more for every second since, as far as he could have run), the flight runs away from them first
    (`flee_tile`: of the tiles the walk reaches within 24, the farthest from the nearest of them up to 22, 2+ farther
    than here; no teleporter tile), waits from
    22+ off, and only cornered, or after 60 s of it, goes to the gate past them as far round them as the way allows
    ("to the moongate: no way round …"). A rope lands only farther from every one of them than we stand (off the
    route when the route goes their way: the walkable tile within 9 farthest from them; none: no rope), and its
    cursor is answered with Esc when a player turns on us between the cursor and our target (live 10:35:06.07).
    **Not into a dead end** (since 2026-10-22; user: "Away first only outside dead ends"; live 20:01:02 the
    flight ran ahead of three reds down Maus 3's east wing into its south-west end, then back into them, NOTES
    "Dead in the east wing's dead end"). Before running away it asks whether the way to the gate from the flee tile
    would still pass them (`dead_end`). If so, every way out passes them, and it goes past them at once, round them
    as far as the zones bend the route: "… and every way from here does (a dead end): past them at once". No rope
    on such a leg: a rope lands only farther from them, back into the dead end. Once past them the way no longer
    passes them, and the flight goes on as above. Simulator `sim/fight2001.py`: 24 of 24 dead before, 0 after.
    **The race: the gate they can't cut off** (since 2026-11-09; live 12:57:11 on Shadowspire level 1 the rope landed
    Logan 6 steps from the crimson gate with the red 8 from it; "the way to (5157, 2647) passes them" turned the flight
    to the golden gate 167 steps north, the red ran and teleported after him, dead 21 s later 80 steps on, NOTES
    "Shadowspire Cathedral: dead to a red on the flight"). For each tile of a gate's way (to beside it), can a hostile
    player be within 1 of it (`RED_REACH_R`: a hit, a hamstring, his body across a corridor) before we step there
    (`cut_step`)? His steps there: the fewer of running (a tile for each of ours) and a Teleport or rope (10 tiles for
    a 1 s stand: 5 of our steps), then 1.2 tiles a step (`RED_CHASE_K`: the 12:57 chase, 46 tiles in 8.9 s against
    Logan's 37 in 8.6 s, two Teleports of 10 and 9). A way's `exposed` steps are those from the first he can cut off to
    beside the gate, less the 3 the gate's double-click and menu take (`GATE_USE_STEPS`: one arriving that late is on us
    there whichever gate). `pick_gate` (and the walk in's gold gate, `gold_gate_way`) takes the fewest exposed steps,
    then one that doesn't pass them, then the cheapest: "(6 steps; (5145, 2480) 171 cut off 160 before it, (5176,
    2489) 168 cut off 157 before it)". The flight switches only to a gate with fewer exposed steps ("the way to … is cut
    off N steps before it; to the one at … instead"). A way toward them that they can't cut off goes on ("to the
    moongate: 6 steps, there before … can cut it off"): no leg away, and a rope only along the route; the legs away
    and the off-route rope stay for a way they can cut off. Until 76cc388 a fixed 8 steps from the gate (the planned
    walk's `GATE_DASH_R`) stood in for the race (user: "seems arbitrary").
    **Out of view: a way clear of where they were last seen, not a stand** (since 2026-11-10; live 22:33:09-22 on Tidal
    Tomb level 2 the flight stood 13 s at (6852, 2012) "22+ tiles from them here, looking again" while the two reds,
    out of view 29 tiles north, killed a blue; a scourgeon on Logan the whole stand, 100 -> 46, its Pressure released
    on him 30 s later; Silent Assassin came back and chased him through the level's monsters, dead at 22:33:39, NOTES
    "Tidal Tomb level 2: dead fleeing reds"). One out of view counts RED_RUN_TPS tiles a second nearer, so a few seconds
    after they leave the view every way to every gate passes them and the hold above waits until they're forgotten
    (RED_RECENT_S) or back. Now, at that hold (far enough, the way passing them) with all of them out of view (last seen
    over `RED_UNSEEN_S` 1 s ago), the flight takes the easiest way to any leave gate (several `--leave-gate`; the walk
    in's gold gate alone) that passes none of them where they were last seen (`last_seen_way`: `passes_hostile` not aged;
    route steps plus `way_danger`, as `pick_gate`): "to the moongate: the way passes Silent Assassin at (6848, 1981), out
    of view; on, its way clear of where they were last seen" (or "to the one at (x, y) instead"). It keeps that gate,
    with no gate choice or leg away, while they stay out of view; one back in view and the flight looks again as above.
    No such way: the stand as before. Simulator `sim/fight2233.py` (the live layout and the reds' live steps): 10 of 24
    dead before (a 12-16 s stand in each, then the chase), 0 of 24 after (the north gate by its east way across the
    level's middle, 24 s; damage on Logan 4,547 -> 993); with the reds coming at once instead (`--chase`, not live) 12
    and 12 of 24 (a straight chase in view). Level 2 batches with reds at Maus 3's rate (2 x 96 runs) and Maus 3's (96):
    runs with a death 24/15/13 -> 25/14/13, red deaths 8/5/8 -> 8/5/8 (docs/SIM.md "Tidal Tomb: dead fleeing reds").
    test_sim `test_tidal_red_unseen`.
    **No route: out of their sight meanwhile** (since 2026-10-30; live 23:43:31-36 a red's Wall of Stone sealed the
    east wing's only corridor west and the flight stood 4.7 s "looking again (n of 6)" 1-3 tiles from three casters,
    NOTES "Walled in the east wing"). When the way to the gate has no route, the flight never waits where they see
    it. A spell field that alone cuts the way (`field_cut`; a Wall of Stone is one) is named and waited out without
    counting against the 6 looks: "… no route from (x, y): a wall of stone at (x, y) cuts the way; looking again till
    it goes". Meanwhile the leg goes to `cover_tile`'s tile, looking again from there: of the tiles the walk reaches
    within 24, from ranged reds the one fewest of them see, then the fewest steps; from melee ones the farthest ("…;
    out of their sight meanwhile, toward (x, y) (seen by 3 -> 0)"). None better: "…; nowhere better in reach". The
    danger zones are costs, not blocks, so relaxing them finds no route a hard block cuts. A leave walled from its
    start plans the gate's tile through the fields. This is no change to the dead-end rule: with no route there is no
    way past them. Simulator `sim/fight2343.py` (the walls as live): standing 1+ s in a red's sight after a "no route"
    26.9 s in 11 of 24 runs before, 1.2 s in 1 after; deaths 21 of 24 (3 more left alive by the 6 looks' abort) and 24
    of 24 after.
    **Blocked: the pets on the attacker, the heat of battle waited out** (since 2026-11-30; live 16:49:59-16:50:11 on
    Tidal Tomb level 2 an energy field across the only corridor west to both crimson gates held the flight "looking
    again till it goes" in TAZZY's spells, the pets following, until the user took over; NOTES "Tidal Tomb level 2:
    TAZZY's field across the way out"; user: "when escape is blocked, the runner should have the pets attack the player
    attacking us and keep running from him and healing"; "we can't gate out while we have 'heat of battle'"). A field
    across the way first sends the flight to another `--leave-gate` (or gold gate) whose way is open and passes none of
    them (`open_gate`: "…: a field of energy at (x, y) cuts the way; to the one at (x, y) instead, its way open and clear
    of them"). With none it is blocked, said once: "to the moongate: blocked (a field of energy at (x, y) across the way
    to (x, y), ~N s to go; no other gate's way open and clear of them): the pets on <name>, away from him meanwhile".
    - **The pets on him** (`pets_on_attacker`): "All Kill" at the nearest player in view and our sight who is red, or
      gray and named in "<name> is attacking you!" within 2 min (`lawful_attackers`; never a blue or a green; Logan
      himself never targets him): "the pets on TAZZY at 9 tiles (attacked us); no moongate till 30 s after their last
      hit on him (heat of battle)". Not on the way to a cover tile (out of his spells first; the cursor and aim stand
      us ~1 s), again only once the order is over (out of view and back, after 4 s) or 8 s on with no pet within 2 of
      him. With no such player and monsters on us, "All Guard Me". `BLOCKED_KILL_LEFT_S` (default 0): no order with a
      field due to go sooner (its life by art, 10 s a Wall of Stone, 30 s otherwise [INFERENCE: RunUO's]); 30 s lost 10
      of 24 runs in `sim/fight1649.py` against 0 (docs/SIM.md).
    - **Kiting and healing go on**: cover_tile's legs, its tiles now also kept out of idle monsters' wake (the least
      weight waking to us, none past `--pull-budget`) and preferring those that put idle monsters on his straight way
      after us, out of ours ("him first in its eyes", `lure_weight`: "…(seen by 1 -> 0; a soulcatcher on his way after
      us)"); every hold reads the state (`flee_hold`), so the potion and vet guards run in it (the potion first,
      `drink_on_the_move`, then the vet supplies: `drink_on_the_run`). Since 2026-12-12 (`FLIGHT_AREA`) the area hits too: cover_tile ranks its
      tiles by their depth in an area hit's reach (`Team.area_zone`: an awake shooter's hit on the pet it targets and
      those beside it) right after his sight, and with no cover tile better a stand in such a reach steps to the least
      deep tile within `FLIGHT_AREA_STEPS` (4) ("to the moongate: blocked, D into an area hit's reach here; to (x, y), K
      step(s), out of it"; `flight_area_step`). In the simulator (sim/fight1649.py seed 2, the pets casting from their
      reach) Logan stood 5 s "nowhere better in reach" 1 off both pets on a drowned mariner and a soulcatcher, -36, -32,
      -29, dead; over 24 seeds deaths 2 -> 1 (seeds 2 and 17 -> 17), lowest hits median 44 -> 52.
    - **Open again** (a route with the field's tile in view; out of view the client has no field, so a plan from there
      proves nothing): "to the moongate: the way from (x, y) is open again; 'All Follow Me', on to the gate". Then no
      more aggression: our Heat of Battle (30 s after the last act, patch 2020-09-28: a hostile act on a red, gray or
      orange player; the pets' hits counted [INFERENCE], or a buff on us titled so) is waited out away from him:
      "to the moongate: the heat of battle on us N s more (our pets on a player): no moongate till it's over; away
      from them meanwhile" (cover legs from him; with no one in view, beside the gate, the pets guarding if monsters
      are on us), "All Follow Me" 6 s before its end, then "to the moongate: the heat of battle over; on to the gate".
      A gate that refuses us anyway ("Wouldst thou flee during the heat of battle??", 1005564, `moongate.HeatOfBattle`)
      is no failure: "the moongate: …; away from them till the heat of battle is over, then again" (4 tries).
    Not done: dispelling (no Magery), the user's up-the-stairs-and-back juke, the walk out by the dungeon entrance
    (docs/PLAN.md "A blocked flight"). test_sim `test_tidal_blocked_flight`.
    **The rope while hamstrung, and its combat cooldown** (since 2026-10-22; NOTES "Hinder, Hamstring and the
    rope"). Hamstrung (buff icon 53: 3 s at a walk's pace, from a player's hit), the rope goes even with a player on
    us (user: rope when slowed even if attacked; live the rope jumped during one). A rope used within 20 s of a
    player's "… is attacking you!" makes the server refuse the next for 2 minutes ("You must wait another 1m 50s
    before you may use this again while in combat."). So such a jump sets the next try 120 s out, and a refusal's
    time left is read back. Hinder (icon 19) is a hold, not a slow walk. No rope during a hold (Hinder, Entangle,
    Paralyze, a transfix: `held_now`; user: "the 'hold' conditions don't let us rope").
    **From ranged reds, the rope even while they hit us** (since 2026-10-22; user: "expand caster to include ranged
    weapons like the bow, since being near them for a second while roping is no worse than being a few tiles away").
    A red is ranged (`ranged_player`) with harmful spell words from him in the last 10 s, a bow or crossbow in his
    hands, or nothing in them. When every red the flight runs from is ranged (`ranged_fight`), the rope goes with them
    on us, on a dead end's "past them at once" legs too, and lands along the way to the goal, the tile fewest of them
    see first, then the farthest along ("…, out of their sight (ranged)" / "in sight of N (ranged)"). A melee red keeps
    the rules above. Simulator replays: `sim/fight2203.py` (Flat Lander, 22:03) 3 of 24 dead before and after;
    `sim/fight2001.py` 0 of 24 before and after. Ranking every tile in reach "out of their sight first" instead lost 7
    of 24 in fight2001: the landings went back into the dead end. Then the simulated caster's spell landed even when
    Logan was out of its sight by then; since 2026-10-23 (docs/SIM.md "Red players") range and sight are checked when
    its cast ends and the spell is held while they fail, and reds hamstring: fight2203 0 of 24 dead with this runner,
    2 of 24 with the one before this rule; fight2001 0 of 24.
    **The rope's landing among monsters** (since 2026-12-16, `ROPE_CLEAR`; run review hunt-20261216-084456-552f, docs/NOTES.md
    "The Ossuary 3: the 08:57 flight past idle monsters"). A flight's rope lands only on a tile no idle monster in view
    sees within its aggro range (`aggro.View.sees`) and no nearer than `ROPE_AWAKE_R` 3 to an awake one: a landing is a
    stand among them for the rope's cooldown. And off the route only while the route passes them (`passes_hostile`):
    a way they don't pass is the one to rope along. Live 08:57:42 the off-route landing, the tile farthest from the red,
    was 2 off an idle fiery leaper and 9 tiles farther from the gate. Simulator replay `sim/fight0857.py` (24 seeds):
    8 -> 4 dead; test_sim `test_red_rope_quiet`. The flight's routes don't keep off idle monsters (`FLEE_IDLE_R` 0;
    at 3 the replays lost more: docs/SIM.md "The Ossuary: red players").
  - Then "Travel to Destination" on the re-sent menu, or on the first one when the menu opens with
    that destination already selected (it remembers the last one, live), and `--leave-recall` home
    from the town.
  - The leave margin's route steps are measured to the gate (the nearest of several).
- **For the Mausoleum:**
  `--enter-via 5554 700 --enter-via 5507 701 --enter-via 5507 696 --enter-via 5522 637
  --leave-gate 5203 703 --gate-dest Totem` (docs/NOTES.md "Getting in and out of the Mausoleum").
- **`--heal-in-place`** (user 2026-10-13: "leave less and heal in place"). With a long walk out, a leave
  is a last resort.
  - The character leaves only below `--leave-at`, with no route margin, and only with no heal coming (a
    heal potion ready within 3 s, or a vet channel running: `HuntLoop.heal_coming`) or below 15 %
    (user 2026-10-15, after a leave at 20/100 with a potion ready: "he could have just bandaged himself
    and positioned a little better"). The two-attacker rule fires only below `--leave-at` too.
  - A pet below `--pet-leave-at` is healed, not left for, while vet supplies last. The runner walks to
    it even with something on us.
  - Until then: the vet supplies, potions and the retreat.
  - Logan never left mid-trip: he vetted, drank and ran 18 tiles from the countess' copies.
- **Fire and bubbles on the ground** (`Team.fire_tiles`). Fire is `tamer.FIRE_GRAPHICS`, the forgotten souls' 0x6D70
  (user 2026-10-14: "learning not to stand in fire"; live it hurt no one standing on or beside it, docs/NOTES.md
  "Logan Wolf's run through Maus 4"), and since 2026-12-15 evening an ossuarian pyromancer's fire field
  (`FIRE_FIELD_GRAPHICS` 0x398C-0x399F in `FIRE_FIELD_HUE` 0x0B17: its fireball leaves one on the tile of each of us it
  hits, 1-8 every 1.1 s on whoever stands on it; the same art in hue 0 isn't fire). It is never a pull spot or a
  repositioning tile, it is a danger tile for routes, and the runner steps off it (`Team.out_of_fire`, within 2 steps,
  the pets kept within `--vet-range`) when it is under us, mid-channel too (`FIRE_MID_CHANNEL`; playbook P3: the vet
  supplies don't root Logan). Until 2026-12-15 never mid-channel: live 17:23:55-24:01 (hunt-20261215-171318-3fd4) Logan
  stood on a field through a channel, six burns (run review finding 3). test_sim `test_fire_field_mid_channel`.
  - **A clearwater grouper's bubbles** (Tidal Tomb level 2+, since 2026-10-28; user: "Standing in the clearwater
    group's exploding bubbles is no good"; docs/NOTES.md "Tidal Tomb: the clearwater grouper's bubbles"):
    - A bubble is a ground item, graphic 0xDD8F-0xDDAE (`BUBBLE_GRAPHICS`) with hue 0x0B40 (`BUBBLE_HUE`). It pops
      1.88-2.04 s after it lands and hits each of us within 1 (`BUBBLE_R`): 31-45 on Logan.
    - For that life, every tile within 1 of it (`Team.pop_tiles`) counts as fire. It is never a tile to step to,
      stand off to, loot from (`loot_tile`) or heal from (`vet_tile`), and routes go round it.
    - Standing in that reach, `Team.out_of_pops` takes a tile within 3 steps (`BUBBLE_STEPS`) out of every
      bubble's reach and fire, and off every area hit's centre tile. It ranks them by the depth in an area hit's reach
      (`area_zone`), then (`POPS_UNSHOT`, since 2026-12-16: docs/SIM.md "The Ossuary: four run-review rules (2026-12-16)") by the fewest casters in war mode whose spell reaches the
      tile, a meleemage counted from 2 steps nearer us too (`CASTER_CLOSE`: it walks at us as it casts), then by keeping
      the pets within `--vet-range` (and when looting, the corpse within 2), then by the fewest steps. `out_of_fire`
      ranks its tiles off fire the same way after the vet range. Live 2026-12-16 14:38:27-31 (hunt-20261216-143248-b5b5,
      run review finding 1) the step off an embalmer's puddle went 1 tile into its sight 8 off; test_sim
      `test_embalmer_unseen_steps`.
    - Never onto or through a tile another mobile stands on, and out of the swing of a melee monster on us where a tile is
      (`POPS_HELD`, `Team.held_tiles`, since 2026-12-28; `out_of_fire` the same for the held tiles). Live 2026-12-27
      20:22:50 (hunt-20261227-195643-72a9) "bubbles at (6883, 1966): stepping to (6883, 1968)", the tile of the grouper on
      him, the shove denied 23 times in 2 s: its bubble -37, its swing -30. test_sim `test_bubbles_held_tile`.
    - It runs first in `stand_off`: mid-fight, mid-channel, and before a potion unless one is ready (`potion_first`).
      It also runs between a loot's lifts, and from `out_of_fire` in the care.
    - Log: "bubbles at (x, y): stepping to (x, y)", the bubble's tile and ours. With no such tile, once per bubble:
      "bubbles at (x, y): no tile out of their reach within 3 steps; staying".
  - **An ossuarian embalmer's puddles** (the Ossuary, since 2026-12-15; docs/NOTES.md "The Ossuary: the embalmer's
    mixture catches fire (2026-12-15)"): the same rule, a second row of `tamer.GROUND_POPS` (graphics, hue, reach, the
    log's name). Its '*prepares mixture*' lays 6-31 puddles, 0x122A-0x122F in hue 0x0971 (`MIXTURE_HUE`; the same art
    in hue 0 is blood), within 4 of a tile by one of us, for 180 s. A fifth of the mixtures catch fire all at once with
    no warning, often just after the phoenix's own fire; Logan on a burning puddle was hit 8 of 8 times (16-35), 1+ off
    0 of 22. So each puddle's own tile (reach 0) is fire for the runner, and standing on one he steps off it. Log: "the
    embalmer's mixture at (x, y): stepping to (x, y)". test_sim `test_embalmer_puddle_step`.
- **`--crawl-avoid X0 Y0 X1 Y1`** (repeat): no waypoint in the box, its tiles cost routes
  `DANGER_COST_X` (they keep out where they can; the route steps to the way out are counted round it), and
  a monster standing in it is never pulled or patrolled toward: it is fought only once it attacks
  (`Crawl.avoid`; before 2026-12-14 a target in the box was still taken, and one pulled from the walkway took
  the fight down into the Ossuary's two-layer room). A waypoint reached from the way out only through the box is
  dropped with it (since 2026-12-24: "crawl: 13 waypoint(s) reached only through a kept-out box dropped: [...]"; not
  for a box the way out lies in, the Winterlands' station): live hunt-20261224-132939-b452 13:36 the patrol crossed
  Tidal Tomb 3's kept-out north-east room to the loop north of it and fought there; that loop is out of the patrol
  now too. For the Mausoleum, `5170 690 5188 718` is the
  nightstalker room Logan never went into (user 2026-10-13: stay out for now). For the Ossuary's level 3,
  `5618 1114 5640 1142` is the two-layer room west of the arrival and `5558 985 5605 1046` the big north-west
  room with its two approaches (user 2026-12-14: "super dangerous to human players too"), `5645 1078 5662 1102` the
  pillared hall north of the arrival with the corridor up to it (two hierarchs, a lich magus, phantasms; three live
  deaths 2026-12-16, docs/SIM.md "The Ossuary: the pillared hall boxed"), with
  `--fight-via 5683 1363` (level 2 fought through on the way in); the numbers are in docs/SIM.md "The Ossuary:
  level 3 against Maus 3" and "The Ossuary: zones, reach and the way home".
- **The pets first at every wake** (since 2026-11-12; user 2026-11-11: "position the pets between him and the mob so
  that when it aggros 2s after seeing us, it attacks the pets and not him"; evidence, numbers and what was tried and
  dropped: docs/NOTES.md "Tidal Tomb level 2: the pets first at every wake"). An idle monster wakes about 2 s after one
  of us is in its aggro range and sight, onto the nearest of us in them. Each rule has a switch in `tamer.py`.
  - **In front** (`Team.front`, `front_stop`; `FRONT`). With nothing fighting and the pets with us on guard, a walk
    (the patrol, an approach, a fought leg, the walk to a corpse) stops a step before a monster that comes on would
    have Logan in its range and sight with no pet as near. Then one walk: in until the pets trailing him are in its
    range and sight, back past them, his steps in its eyes within the type's wake floor (`aggro.wake_floor`), and the
    hold there until it has taken a pet (`step_in_watch`). It is the shy monsters' step-in (`step_in`, `pass_plan`)
    for every kind. Log: "... ahead at N tiles: the pets first", "front at the ... (ahead, N off): K steps to (x, y),
    out of its sight, <pet> in it". No such walk ("no front at ..."): the others of a pack may see it too inside
    `--pull-budget`, each with a pet as near at its end (`FRONT_PACK`); else 'All Patrol' at it, out of its eyes first
    when its clock is on him (`FRONT_PATROL`); after `FRONT_TRIES` (2) at one monster with no kill, the hold as before.
    Since 2026-12-12 the walk's tiles stay out of every other idle shy monster's range and sight, even one that sees us
    already with a pet nearer (the pets go to the front's monster and leave us its nearest: simulator, test_sim
    `test_blightmare_first_sight` seed 7, a blightmare woke on Logan at the front's end tile), and a walk isn't stopped
    for a front while a pet is beyond `--vet-range` (front can't walk then; the stop came back on every retry of the walk
    out, ~4,000 times in test_sim `test_ossuary_hunt` seed 1, and the leave timed out).
  - **Out of its eyes** (`Team.duck`; `DUCK`). With a fight on, something on us, or the pets sent off or apart, an
    idle monster that has Logan in its range and sight with no pet nearer gets a step (up to 4, at most once a
    second, mid-channel too) to the nearest tile no idle monster would take him on, in `--vet-range` of the pets where
    one is. Its clock stops, and it is still idle for the next fight's front. Log: "duck: the idle ... has us in its
    range and sight, N off, no pet nearer; to (x, y), K step(s)". 'All Patrol' is not sent while one has him so.
    Idle here, and in every wake and sight rule (`aggro.View`), is out of war mode for `aggro.WAR_HOLD_S` (2.0 s, since
    2026-12-12): a monster's war flag drops for a moment when the pet it fights dies or it switches targets (live
    16:25:13 a greater frenzyfin's for 0.62 s at LayMore's death; the duck called it "the idle greater frenzyfin" 3 off
    and it killed Logan 3 s later; capture 20261212_135714: 75 % of such drops by a pet within 1.31 s; test_sim
    `test_war_flicker_awake`). The zones round what it hits (`area_zone`, `target_zone`) hold through the drop the same
    (`tamer.ZONE_WAR_HOLD`, `Team.awake`, since 2026-12-28; docs/NOTES.md "The war flag's drops in a fight"; live
    2026-12-27 20:14:14 a cover ended 2 off the pets a giant astral zoa was on, no zone round them for the 0.4 s its flag
    was off: -43; test_sim `test_zone_dropped_flag`). At most `DUCK_REPEAT` (3) ducks from one monster with no kill between, then on past it
    ("duck: out of the idle ...'s eyes 3 times with no kill; going on past it"; since 2026-12-12: with a pet stuck 9 off
    the walk out and the duck took turns 44 times, simulator test_sim `test_ossuary_hunt`).
  - **Apart in the hold** (`Team.apart`; `APART`). Holding for a monster whose hit lands on everyone beside its target
    (`TARGET_AREA`: the drowned mariner, the soulcatcher): 'All Stay' once the pets have closed up, a tile 2+ from
    them out of its sight within 3 steps, 'All Guard Me' the moment it is in war mode or the hold ends. Since
    2026-12-16 (`APART_FAR`; docs/SIM.md "The Ossuary: four run-review rules (2026-12-16)"; run review hunt-20261216-143248-b5b5 finding 3) also a type whose only such hit is a rare
    one (`TARGET_AREA_FAR`: the ossuarian hunters' and huntresses' net, radius 1 every 15.3 s, thrown 0.3-1.3 s after
    the wake; the radiant burrowbug's dig; the firebrand's bomb), its keep from that hit, and the pets stay on 'All
    Stay' after its war flag until its first such hit is due past (`FIRST_HIT_S`: its `first_s` + delay + flight +
    0.3 s; the net's 3.1 s) or the hold ends: on guard at once they close up on him under its first net. Live 14:37:30.88
    the front's hold 1 off the pets out of a hunter's sight, its first net took Logan with them. test_sim
    `test_hunter_net_apart`.
  - **Skills only where a pet's hit is known** (`BARD_OTHERS_HURT`, `BARD_PAIR_HURT`; `Team.pets_hurt`,
    `hurt_watch`). A skill of ours at a monster no pet has hurt is the first act at it and brings it on us. So
    `bard_others`, a provocation's incited monster and the skills at the target go only at one that is on us or that
    was hurt with a pet in reach while in no provoked pair of ours: the two of a pair hurt each other, and the victim
    of our provocation used to read as "on the pets".
  - **The dip** (`Team.dip`; `DIP`; the user's tactic, docs/NOTES.md "Vet channels and steps"). A zoa's target and
    the pets in its reach are a zone of 7 (`TARGET_AREA_FAR`: its volley), wider than `--vet-range`. A pet there is
    vetted from `--standoff-vet-at`. The channel begins in reach; the stand-off then takes Logan out of the zone when
    a clear tile is near enough to be back in time (`DIP_OUT_STEPS`: 6 since the nightly 2026-12-26, 4 before), else to
    the least deep tile in reach; he is on
    the dip's tile `DIP_LEAD_S` before the channel's shortest finish and holds there for it. With Logan 6 or more hits
    short himself the channel begins from out of the zone, the pet up to `DIP_STEPS` steps out of the supplies' reach
    (`Team.begin_out`, `DIP_BEGIN_OUT`, since the nightly 2026-12-26); at full hits the server refuses that
    (docs/NOTES.md "Vet channels and steps"). A stand-off is logged only when it is walked. No loot walk
    while such a channel runs. The vet
    tile (`vet_tile`) and the dip's take the least depth in that zone: 5 off the target is out of the lightning.
    Where every clear tile is in an idle monster's eyes, the stand-off takes the least deep tile out of them
    (`shallow_tile`: "stand-off: no clear tile out of the idle monsters' eyes; to ...") instead of staying.
    - **Its clock** (since 2026-11-12, after the first live run: 5 of the 8 dips of 3+ steps came 0.2-0.5 s after the
      finish; docs/NOTES.md "Tidal Tomb level 2: the pets-first rules' first live run"). The channel's shortest is
      4.85 s on our clock (`VET_CHANNEL_S`; live 4.88-5.28 s between its two lines). The walk in is timed by the
      requests of the route the Mover plans (`Team.walk_requests`: a step each and a turn before each step in a new
      direction, 0.21 s a request, `DIP_REQ_S`) plus its start (`DIP_START_S` 0.15 s: live 0.07, 0.16 at most). A
      walk that would arrive after the finish gives way to the most hurt pet's tile when that one arrives in time;
      when neither does, he goes to the nearer one all the same (the next channel begins there) and the visit counts
      `dips_late`. Built 2026-12-27, **off** (`tamer.DIP_LATE_S` None; 192 pairs on Tidal Tomb 3 show no gain,
      docs/NIGHTLY_TODO.md reviews-20261226-morning): with
      0.4 no step in when that is more than 0.4 s after the shortest finish, unless a pet
      it is for is dead, poisoned or under `--standoff-vet-at`: "dip: no step in for <pet> (P%): S s after the channel's
      shortest finish" once a channel, counted `dips_skipped`. Live 2026-12-26 07:50:18 (hunt-20261226-073718-ee66) eight
      steps back for a pet at 91 %, 2.7 s late, the channel lost. Of 970 live dips those up to 0.4 s late lost 9 of 49
      channels, the later ones 59 of 102; test_sim `test_dip_too_late`.
    - **Mid-channel the stand-off walks only where the dip still comes in time**: the steps there and the way back
      into reach of the dip's pets at 0.28 s a tile (`DIP_TILE_S`: the live pace with its turns), for the tile out of
      the zone and for the "shallower" tile alike.
    - A channel begun for a pet above `--standoff-vet-at` before a zoa's zone was there is still left to finish out
      of reach: stepping in for those too was tried (2026-11-12) and cost Logan 41 an hour more in the simulator with
      as many pet deaths.
    - **For a pet that went out of reach in mid-channel too** (`DIP_FAR`, on since the nightly 2026-12-25; run review
      hunt-20261224-202436-f8d4 finding 2): the pets the channel was begun for (`Team.vet_for`), still dead, poisoned or
      below their threshold, get the same step in (tile, clock, refusals) when one is beyond `--vet-range` as the finish
      nears, wide hit about or not; once stepped in he holds there till the finish. The stand-off stays free meanwhile.
      No walk to a corpse whose looting tile may be out of such a pet's reach while the channel runs
      (`Team.vet_corpse`); one already in loot range is taken. Since the nightly 2026-12-26 (`tamer.VET_CORPSE_AT` 0.75,
      0 is before; run review hunt-20261225-153133-56f1 finding 1) only for a pet dead, poisoned or under 75 %, the next
      corpse in the queue is tried, and with nothing to fight Logan stays by the held one ("staying by a scourgeon's
      corpse at (6856, 2055): the vet channel first") `VET_CORPSE_HOLD_S` (12 s) at most: until then he walked off, live
      15:34:24 on a 139-step leg from two corpses 7 off him for a pet at 79 %, 15:56:24 on a 118-step patrol, ~10,600
      gold an hour (test_sim `test_loot_channel_hold`). Live 2026-12-18 to 12-25, 886 of 12,832 channels ended
      "too far from every pet at the finish" (6.9 %). `vet_too_far` counts them a visit. docs/SIM.md "Tidal Tomb: the
      vet channels that ended out of reach"; test_sim `test_vet_channel_drift`.
    - **No fight on: the pets come along to the corpse** (`tamer.VET_CORPSE_COME` 3, `Team.vet_calm`, since 2026-12-26; run
      review hunt-20261226-075135-c3cb finding 1): with nothing on us or them, no order out and the channel's live pets
      within 3 of us on guard, the walk goes at once and the channel heals on the way (it reached them 2 off on the run at
      07:59:38). Pets still on their way to us: he waits here ("Healing the pets before looting <mob>"), no pull nor
      patrol. Before, he stood the channel out, or patrolled off at 80 % and lost the corpse. docs/SIM.md "Tidal Tomb:
      the corpse during a vet channel"; test_sim `test_vet_corpse_company`.
    - Log: "dip: (x, y), K step(s), a walk of W s, N from <pet> (T s before the channel's finish)".
    - **Within `--vet-range` - 1 of the pets first** (`DIP_MARGIN`, built 2026-12-19, **off**; run review
      hunt-20261219-133617-976d finding 3, P3): the dip's tile ranked by its margin before its depth, so a step of a
      pet's before the finish keeps it in reach. Live 13:44:41-43 "dip: (7155, 2137), 4 step(s), a walk of 1.2 s, 5
      from ScarletUOhansson, FlUOrencePugh", a second dip as they moved, "vet supplies: too far from every pet at the
      finish": a channel for nothing and two walks into the giant combustive zoa's reach. Off: the simulator lost a few
      fewer channels after a dip (28 of 457 -> 25 of 510) but had 4 more runs with a death over level 3 and level 2
      (docs/SIM.md "Tidal Tomb: the walk back to the pets out of a zoa's shot (2026-12-19)"; docs/NIGHTLY_TODO.md
      `dip-edge-lost`). test_sim `test_dip_margin_zoa`.
  - Not built, each tried in the simulator and dropped: keeping off a melee monster that is on him (the pets never
    get it off him as he runs), 'All Kill' at a monster that woke on him before its first swing, standing behind the
    pets from every monster in war mode.

**Not built**: claiming or stabling the pets and Herding (Logan double-clicked
his shepherd's crook once). Never run live yet; run in the Mausoleum simulator (docs/SIM.md) since
2026-10-13.

## Oxygen (Tidal Tomb's levels 2+; `harness/oxygen.py`; user request 2026-10-28)

Under water, from 732 s since the last refill, Logan and the pets lose hits every 6 s down to 66 % of their max
(docs/NOTES.md "Oxygen, measured"). The user: "its going to need to either go back to level 1 for a breath or fight to
the dolphins on level 3", and, on the plan, "I would prefer it just fight normally to the easiest oxygen refill to get
to" (docs/PLAN.md "Oxygen"). Off with `--no-oxygen`.

- **The clock** (`oxygen.Clock`, fed by `scan_events` with every new event and our position):
  - Our seconds under water count from the last refill: dry ground (outside every `oxygen.underwater` box), or the
    system line "Your oxygen is refilled." (a Recovery Dolphin).
  - The server's 'Oxygen' gump 0xEC5F8754 (every 6 s under water) holds it to what its bars allow. The second bar's
    k-th step comes at (k - 1) x 30.1 + 10 s, ± 3 s (scenario `oxygen.gump`, fitted on the store's gumps). A count off
    by less than a step goes to the nearer edge, by more (a run started under water) to the middle.
  - The deprivation's warning line sets it to 726 s, its hit line to 732 s at least.
  - Replayed through the clock, the live stream of 2026-10-24 put the first hit at 733 s (live 732).
- **The refills** (`oxygen.sites`, from data/sim/tidal_tomb.json's `oxygen` block, as `tamer.py` reads the
  Mausoleum's spawn spots): each dolphin, and each `hops` entry without a `skip` (a teleporter to dry ground, or with a
  `dolphin` to another underwater box by a dolphin, and the one back). Only those whose teleporter or dolphin lies in
  our own underwater box count: a level 2 hunt never walks to a level 3 dolphin, but takes the strip down to one.
  - Level 2: **the arrival stairs** ((6943, 2004) up, a step N from (x, 2005); (6718, 1984) down, a step S from
    (x, 1983); walked by the user 2026-10-29). **The north strip** ((6884, 1929) down to level 3's arrival (7162, 2221),
    the dolphin 11 N of it at (7164, 2210), back up by the arrival tile; user 2026-11-12: "Logan was right next to a
    transition to level 3 where there's a recovery dolphin and could have just gotten oxygen there"). Its west strip
    ((6834, 2079) up, (6609, 2060) down) carries a `skip`: in the simulator its legs ran into the strip's arrival,
    where the shooters are, and cost deaths without sparing the deprivation (below). Deleting the `skip` takes it again.
- **The easiest** (`oxygen_site`): the map route to each (onto a hop's teleporter, to within 9 of a dolphin:
  `DOLPHIN_STAND_R`, live 90 of 96 refills at 7-9 tiles), its steps plus `OXY_MOB_STEPS` 25 for each attackable
  monster in view within `OXY_MOB_R` 6 of a route tile. A refill farther than a leg can walk before the deprivation
  ((732 - 120 - 300) / `OXY_STEP_S` = 104 route steps) is taken too, its leg due from `OXY_MIN_S`. Until 2026-11-12 it
  was out of reach: live hunt-20261112-102724-f592 the crawl hunted level 2's NW corner, ~170 steps from the stairs,
  with no leg at all, deprived on two visits (docs/NOTES.md "Tidal Tomb level 2: deprived in the NW corner").
- **When** (`oxygen_due`, in the tick after the fighting, the vet and the blink hold, before the patrol): from
  `OXY_MIN_S` 300 s under, once our time reaches 732 - `OXY_MARGIN_S` 120 - the route steps x `OXY_STEP_S` 3.0 (the
  simulator's fought legs: median 2.2 s a step, 75th percentile 3.0). Routes are planned again every `OXY_PLAN_S` 15 s.
- **The leg** (`oxygen_leg`) is a fought leg, never a leave's walk: `walk_in_fought` to the refill, the pets on 'All
  Guard Me', each round the tick's fighting (`combat_step`), the crawl's rejoin for a lagging pet. Unlike the walk in,
  the leave rules stay on (`oxygen_bail`: a leave rule, failed walks, the run's time up stop it short; the tick
  then leaves). An idle shy monster in the way is backed off from 3 times at most with no kill between, then passed
  by (a walk planned so it wakes on a pet), else gone on past with the pets on guard (the **leg that must arrive**
  rule under "Pets"; live 2026-10-29 18:13-18:14 the leg to the stairs went back and forth at a soulcatcher 19 south
  of them 18 times, 470 -> 560 s under water).
  - A hop (`oxygen_hop`): onto the teleporter with the pets beside it (`onto_teleporter`), `OXY_DRY_S` 2 s on dry
    ground (with a `dolphin`: `oxygen_dolphin`'s wait for that dolphin's refill instead), a step off the landing tile
    (itself the teleporter back) and back onto it, whatever came of the wait.
  - A dolphin (`oxygen_dolphin`): the tick's fighting until its refill line, `OXY_DOLPHIN_WAIT_S` 12 s; none, to
    within 4 and the same wait again.
  - A failed leg (an Abort) hunts on and tries again after `OXY_RETRY_S` 120 s. Every leg leaves an `oxygen` job event
    (refill kind, tile, seconds under at the start, route steps, monsters near it, seconds, outcome, hits).
- **Healing while deprived** (`heal_at_now`, `Team.heal_at`): `--heal-at` and `--pet-heal-at` go no higher than the
  deprivation's floor (66 %): the drain takes back every hit healed above it, a potion's 25-45 in 30-50 s.
- **The leave under water** (`leave_air`, user 2026-11-10: "Logan has oxygen deprivation and needs to leave but the
  runner is still hunting"): a planned leave's fought leg to the gate (leave_fought) ends once the gate's route (planned
  again every `OXY_PLAN_S`) at `OXY_STEP_S` a step would end less than `LEAVE_OXY_MARGIN_S` 60 s before the deprivation,
  or at the deprivation: "to the moongate: short of oxygen (N s under water, M steps to go); stopping short". The rest is
  the plain walk with its stops; its fights on the way loot no corpse. Live 2026-11-10 visit 3's leave began at ~531 s
  under water, 66 steps from the gate, and fought for 2.5 min with 148-step detours; the deprivation hit 3 min in
  (docs/NOTES.md "Tidal Tomb level 2: deprived on the leave").
- **Home for air instead of a leg** (`oxygen_return`, user 2026-12-08: "should have been taking the moongate home due
  to having so much gold and loot, but instead has been fighting its way back to the stairs"): with a leg due
  (`oxygen_due`), between fights, the run leaves by its gate when the visit's own leave would come before the leg
  ends, so the leg would be walked for nothing; the trip home refills the air too. The visit's leave is `left`
  minutes off: the pack full at the visit's own rate in stones a minute (`wmax - LOOT_WEIGHT_MARGIN`; the weight at
  the visit's start, `visit_w0`), or V* at `r` gold a minute, the sooner. The leg takes L minutes (its route steps at
  `oxy_leg_pace`: the store's refilled legs' seconds over their route steps, read at each visit's start, with a prior
  of `OXY_LEG_STEP_S` 2.2 s a step worth `OXY_LEG_PRIOR_STEPS` 100; live 233 legs went at 1.3 by 2026-12-08). The
  leave goes when left < L. From 2026-12-08 to 12-12 it went when left < L x added / (r x T) (per minute banked, the
  trip T sooner), a near tie that sent 18 visits home in four live runs at 255-421 stones, 0.7-8.9 min before the pack
  was full; user 2026-12-12: "There's no reason to go all the way home for air in Tidal Tomb" (docs/NOTES.md "Tidal
  Tomb level 2: home for air with half a pack"). The leave is planned (`return`) and the run goes back in: "LEAVING by
  the moongate at (x, y): taking the loot home for air: N s under water, the refill M steps off (~L min), the gate G;
  the visit's leave ~left min off (the pack full: w/max stones), before the leg would end; G gp carried". Live
  2026-12-08 23:14:33 (hunt-20261208-222850-7335)
  the leg to the stairs at 31.6k gold fought for 127 s and the pack-full leave came 32 s after the refill
  (docs/NOTES.md "Tidal Tomb level 2: an oxygen leg with the pack nearly full"). Simulator: docs/SIM.md "Tidal Tomb:
  home for air with the pack nearly full".
- **Not covered:** the fought walk in across level 2 to level 3 (11-20 game minutes in the simulator) has no refill
  leg of its own; it ends 11 tiles from the arrival's dolphin, which refills on the first leg there.
- **Simulator** (docs/SIM.md "Oxygen: the refill legs"; 48 runs a side, one tree): level 3, Logan's deprivation
  damage 4,452 -> 2,435 and the pets' 57,207 -> 29,657, runs with a death 28 -> 25, banked an hour +13 %. Level 2 by
  the arrival stairs (2026-10-29): Logan's deprivation damage 5,056 -> 520, the pets' 63,430 -> 6,374, runs deprived 36
  -> 4, runs with a death 14 -> 11 (none during a leg), banked an hour +3 %. Level 2 by the west strip (2026-10-28):
  runs with a death 12 -> 19 (10 during a leg), the deprivation no lower; hence its `skip`. The back-off limit in the
  legs (2026-10-29, docs/SIM.md "Tidal Tomb: the oxygen leg's back-off loop"; level 2, 144 runs a side, the patrol
  answered as live): legs ending past 732 s 55 -> 8, Logan's deprivation damage 30,873 -> 21,112, runs deprived 87 ->
  46, runs with a death 21 -> 18 (none during a leg), banked an hour +10 %. The pass by a shy monster instead of going
  on past (2026-10-29 evening, docs/SIM.md "The shy monsters' wake, and the step-in"): level 2 legs ending past 732 s
  6 -> 10, 10 -> 6, 16 -> 11 in three 144-run blocks, Logan's deprivation -10 %; on level 3 the crossing is slower
  (its first dolphin leg starts a median 23 and 48 s later under water) and Logan's deprivation there rose 12 % and
  34 % (48 runs a side, two blocks).

## Stationary Penalty (user request 2026-10-03; `harness/stationary.py`)

Outlands puts a debuff on a character that stands still: Outlands buff `0xFF` sub 8, icon 277,
title "Stationary Penalty", "All damage is reduced to 1. Move {value} more steps to remove this
effect" (the wiki's Mining page: it also stops mining "until they move more than 5 steps"). The
runner fought under it for most of some visits (live 2026-10-02: 99 of 165 min in the NPD).

**Measured** (2026-10-03, the timed replays of the captures in `logs/` with the penalty, 26
of them, and the memory store):
- **Standing still: 301.0–314.8 s after our last one-tile step**, in all 40 such cases (the
  ~15 s spread looks like a periodic server check [INFERENCE]). Fighting and casting don't count
  as activity: the runner got it at the exit spot mid-hunt (12:42, 12:56, 13:08, 13:22 on
  10-02, each 301–315 s after its last step). Teleports don't reset the clock either: 13:36:39
  on 10-02 it came 29 s after the NPD exit teleport, 310 s after the last step.
- **At login** (every login, ~1 s in, the update sent 4×) and **at once after most other
  teleports** (recalls, moongates and the like 23/28, leaving a rental room 21/22), **but never
  on the NPD entrance or exit** (0/73) or entering a rental room (0/22).
- **Clearing:** the buff's one timer value is `{value}`, the steps still to walk: 5 when it
  comes, then a re-send with 4, 3, 2, 1 on each step that changes our tile, and the removal
  (sub 9) on the 5th. f1 4620 and f2 1 never change (539 updates). 87 removals came after
  exactly 5 tile changes (runs count; the count survives the NPD teleport), one after 10 (a step
  after 13 min standing with 1 left set it back to 5), 3 at a jump into a rental room. A step
  back onto the tile just left counts: 10-02 14:00:54 (5535,528) → 14:01:31 (5535,529) went 2 → 1.
- **What it did to our damage doesn't show.** The overhead numbers on our Lightning's target
  within 2.5 s of the cast (10-02): 174 with it, 138 without, in both mostly 27–35 (plus "-2"s,
  likely disease ticks [INFERENCE]); "-1" 3 times with it. Shackleworth's staff melee with it:
  31–44 (10-03). Kills per minute in the NPD: 0.43 with it, 0.44 without (10-02, 99 / 66 min);
  0.48 / 0.40 (10-03); looted gold per minute 6.2 / 5.5 (10-02). Whether it bites only in PvP or
  on harvesting is unknown [INFERENCE]; the runner clears it anyway, 6 steps are cheap.

**The rule** (tick order: after the leave rules, the re-equip and the heal;
before loot and fight):
- **On:** walk it off at once, mid-fight too: the steps it asks for + 1, out to a tile
  ⌈(steps + 1) / 2⌉ (else one more) from the fight spot and straight back (Mover routes, human
  pacing). The out tile is never a known teleporter tile (the exit and arrival tiles, the
  `teleporters` table) nor occupied; tiles we have stood on before (walk memory) are tried
  first, and one whose whole route runs over them is taken (the Mover never routes over a known
  teleporter). Up to 3 such walks; if it is still on, again after 20 s.
- **Before it comes:** no step for `--reposition-s` (240 s, 60 s under the measured 301 s): 2 or
  4 steps out and back; with nothing on us and not engaged, already from a draw in 0.8–1 × it
  (192–240 s). The clock is the Mover's: a step that changed our tile; teleports don't count
  (they don't reset the server's either).
- A survival leave comes first (the leave rules are checked before it each tick).
- Logged ("Stationary Penalty: 5 step(s) to go…", "…cleared after 6 step(s)", "no step for
  N s: repositioning…"); the visit row counts `stationary_clears` and `repositions`.

The lumber runner does the same before each chop (docs/LUMBER_LOOP.md §2).

## The agent gate's breaks (user 2026-12-20: "you can't take a break inside a dungeon, fix that")

The gate's break (harness/agent_gate.py) used to start by itself wherever Logan stood once its 10 min of grace ran
out. The live 14:42:42 break began in Tidal Tomb level 3 with a sea serpent engaged, and nothing was sent for 4.5 min.
Now, in recall mode, the run takes it at home itself. Its `break_due` (`break_watch`, read from every state's `gate`)
winds the visit down like a stop request: the fights on us end, then out with the pets and home (the leave
"break due"). At home (`ready_to_go_back`, and before the first visit in `run`), `break_at_home` sends the gate's
"break" action (`Link.gate`), waits the break out, then goes back in. One due within `BREAK_SOON_S` (25 min of agent
time) is taken at home before a visit rather than met inside it. A Winterlands session can't be left: 15 min, plus
the way there. Test: test_loop_hunt `break_home_run`.

The gate's daily budget (`DAILY_CAP_S`, 14 h of agent time) is treated the same way. Once it is spent, the gate
refuses every act, the escape's included. Live 2026-12-20 23:49:55, hunt-20261220-233448-da5c: "walk refused: ERR
daily agent budget exhausted" mid-visit on Aegis Keep level 3, and Logan stood in the dungeon until midnight. Now,
with under `BUDGET_LEAVE_S` (12 min) left, the visit winds down (`budget_watch`, the leave "the daily budget nearly
spent"). No visit starts with under `BUDGET_SOON_S` (25 min) left: at home the run ends ("the run ends here at home"),
and before the first visit it aborts ("not going in").

## Lag (user 2026-12-16; `harness/lag.py`, `HuntLoop.lag_watch`, `lag_leave`, `lag_hold`)

A player who sees two seconds of lag stops taking fights and gets somewhere safe. Logan died on Ossuary 3 at 20:09:35
on 2026-12-16 while four simulator batches loaded the CPU to 76 %; the user: "Lag was showing as 2 full seconds in the
client and his steps were so slow, I'm sure the lag got him killed".

**The measure** (the proxy, `lag.LagMeter`; the state's `movement.lag` = `{ms, n, max_ms}`): the median round trip
over the last 10 s of the client's keepalive (C2S `0xFF` sub 3, ~1/s, answered by a 15-byte `0xFF` sub 3) and of each
walk (C2S `0x02` to the server's `0x22`, agent's and client's), a keepalive still out counted with its age so far; no
median under 5 of them. It is the client's own lag readout: the user saw 2 s, the keepalives peaked at 2.5 s. The
simulator's link gives the same readout (`SimLink.lag_s`: each walk and keepalive that long; 0 by default).

**The rule** (the numbers and their evidence in `lag.py`'s docstring):
- **On** at a median of 500 ms or more held 3 s (normal play: 42 ms, p99.9 300; the day's two other windows over 500
  lasted a second): `lag: step acks and pings N ms (median of n over 10 s, max M ms); holding: no new pull, no patrol,
  no corpse walk, the pets on guard`. While on: no target that isn't on us or the pets (`pick_target(pull=False)`), no
  step in, 'All Patrol' or pull spot, the patrol walk stops (`patrol_stop`), no corpse run, no loot walk (a corpse in
  reach is still looted), and the tick holds where it stands with 'All Guard Me' when the pets need it (`lag_hold`).
  Fights on us, heals, cures, the pets' care and the steps off area hits go on.
- **Leave** after 30 s of it with a monster within 12 tiles (`lag_leave`, a survival leave of severity attention by the
  existing leave path; once it fired it holds till the lag clears, so the walk out isn't called off when the monsters
  fall behind). Out of the dungeon the runner waits for the lag to clear before it goes back in (`wait_lag`).
- **Off** once the median is under 300 ms (or no reading) for 10 s (the death's dips to 236-451 lasted 5 s):
  `lag: cleared (...) after N s, at worst M ms; going on`, and the hunt goes on. The visit counts `lag_holds`.

Live 2026-12-16 (hunt-20261216-195014-f613): the medians were 300-990 ms from 20:08:12, at or over 500 from 20:08:29,
the runner's steps 1.5-2.2 s apart (0.2 s normally). The guard would have been on at 20:08:32, before the patrol toward
the radiant burrowbug (20:08:51) and the step in to it (20:09:12), and the leave due at 20:09:02. Test: test_sim
`test_lag_guard` (1.2 s round trips: the hold, cleared and on again, the leave with a corpse purger 9 off),
`test_lag.py` (the proxy's readout, the on/off against the day's shapes).

## Crawl (`--crawl`; `harness/crawl.py`; user request 2026-10-03)

Standing on one spot earns 0.4–0.5 kills/min and the Stationary Penalty comes for it; the user
asked for a dungeon crawl: roam each floor, fight what it meets, and go only as deep (each floor
more dangerous) as it can fight efficiently. The plan below was written before the code; the
decision and the rejected alternatives are in docs/PLAN.md "Hunt crawl".

**Vocabulary** (user, 2026-10-03; the Outlands/UO convention): a **floor** or **dungeon level**
is a real game level, numbered from 1 and up the deeper it goes; deeper floors would sit behind
teleporters. The NPD is **dungeon level 1** only, as far as the map shows. A **zone** is the
crawl's own depth band on one floor (route distance from the exit), also numbered from 1:
internal, not a game level.

### The NPD floor graph (dungeon level 1; map files and the store, 2026-10-03)

`python harness/crawl.py floor --memory harness/data/harness.db` (read-only) prints it.
- **One floor: dungeon level 1.** From the arrival side (5536,528, z 0), a BFS with the client's walk rules
  (pathfind.Walk) that never steps on a known teleporter reaches **10,829 tiles**, x 5448–5616,
  y 363–535, the farthest **182 route steps** from the exit spot (5535,529). One storey: no tile
  has two walkable heights; z is 0 (8,513 tiles) or 1 (1,714), with ramps and pits down to −21
  and a few raised tiles up to 22.
- **No deeper floor (dungeon level 2+) behind a teleporter is known.** The store's `teleporters` table holds the
  entrance (1912,2556/2557 → 5536,530) and the exit tiles (5535,529), (5535,530), (5536,530),
  (5537,530) → 1911/1912,2556 only. The client's Atlas packs (`ClassicUO/Data/Client/*.xml`)
  mark only the NPD's overworld entrance (Dungeons.xml, 1913,2566); `teleprts.txt` lists no
  places. The map has walkable areas next to it that the arrival can't reach (3,651 tiles at
  x 5595–5677, y 430–546; 2,601 at x 5380–5489, y 300–388): other dungeons, or NPD parts behind
  server teleporters nobody has stepped on [INFERENCE: which is unknown].
- **So "deeper" on level 1 is farther from the one exit**: zone z = the tiles `40 (z − 1)` to
  `40 z − 1` route steps out (`crawl.ZONE_BAND`). Every zone enters and leaves through the exit
  spot; its route to the exit is its band.

| Zone | Route steps to the exit | Tiles | Waypoints (radius 8) |
|---|---|---|---|
| 1 | 0–39 | 566 | 10: 5532,528 5541,528 5539,521 5534,517 5528,506 5545,506 5533,501 5554,506 5533,494 5542,492 |
| 2 | 40–79 | 2,765 | 38 |
| 3 | 80–119 | 2,885 | 41 |
| 4 | 120–159 | 3,148 | 43 |
| 5 | 160–182 | 1,465 | 15 |

Everything hunted before the crawl is zone 1: all 386 floor tiles of the box the runner has fought in
(x 5528–5547, y 498–530) are under 40 steps out.

### Measured priors (the store, 2026-10-03: 29 finished hunt visits, 213 min)

`python harness/crawl.py priors --memory harness/data/harness.db` prints the model's view of them.
- **Zone 1 base**: 8.3 gold/min and 23.4 hits lost/min (the visits' gold and `hits_lost` over
  their minutes); 20 of the 29 visits ended in a hits leave.
- **Per creature**, kills rebuilt from the event log (`crawl.fights_from_events`: the first attack
  or cast intent at the serial to its `kill` job event; hits lost = the "-N" overhead numbers on
  us in between, disease ticks included; gold from the loot event):

| Creature | Kills | Fight s (median / mean) | Hits lost per kill (median / mean) | Gold per kill (kills with gold) | Engaged, then died to someone else |
|---|---|---|---|---|---|
| mongbat | 153 | 29 / 60 | 7 / 29 | 13.8 (100 of 153) | 24 of 178 |
| giant rat | 10 | 20 / 73 | 10.5 / 36 | 14.4 (7 of 10) | 3 of 14 |
| headless | 10 | 29 / 25 | 1.5 / 5 | 23.1 (7 of 10) | 0 of 10 |
| skeleton, zombie, wounded harpy, giant frog | 1 each | | | | |

- **Where**: every engagement was within x 5525–5547, y 498–530 (zone 1). Deaths seen in view
  during hunts (`mobile_death`): mongbat 371, giant rat 84, headless 45, zombie ("rotting") 21,
  giant frog 21, skeleton 20, colossal frog 19, wounded harpy 14, rime guar 9 (pets among them
  [INFERENCE]). Nothing is known about zones 2–5.
- **Kill stealing**: 35 % of the mongbat kills brought no gold (no corpse, or a pet's owner
  looted it) and 13 % of the engaged mongbats died to someone else first.
- At 94 max hits the model avoids none of them (mongbat estimate: 60 s per kill, 29 hits lost per
  fight, 13.8 gold per kill).

### Design

- **Floor and waypoints.** On the first visit the runner builds the floor from where it stands
  (map BFS as above, never over a known teleporter; walk memory without a map) and covers it
  greedily with waypoints: the roomiest uncovered tile (clearance from the walls) becomes one and
  covers the tiles within `--pull-range` *route* steps, so rooms get centred waypoints and
  corridors a chain; none within 2 tiles of a teleporter. Each tile belongs to its route-nearest
  waypoint: that waypoint's area. Building the NPD floor takes ~1 s.
- **A locked door is learnt once** (user 2026-12-18: "The runner is trying to go through locked doors"). The map
  can't tell a locked cell door from an open one, so the floor goes through it. Inside a known dungeon
  (`escape.dungeon_at`), a door that still denies the step after opening it (or is refused, cliloc 1061637) is
  locked for everyone. It and its double-door leaf are walls for every walk from then on, not only that walk
  (`Mover.locked_walls`). The crawl cuts them out of the floor with every tile reached only through them, drops the
  waypoints there and rebuilds the areas and zones, logging it once: "crawl: the door at (x, y) is locked: N
  waypoint(s) behind it dropped". Later runs of the same task build their floor without it. A dungeon's known cells
  are also in its scenario (`dungeon.locked_doors`, e.g. `harness/data/sim/time.json`: (7338, 1166) and the double
  door (7346-7347, 1182)): `Crawl.setup` walls them off from the first run of every task ("crawl: the floor walled off
  at the locked door(s) ..."), since 2026-12-18 (user, after each new task tried (7338, 1166) once more: "It's still
  trying to go into the locked room"). A new cell found live goes into that list. The simulator's map has no doors.
  House doors keep the per-walk rule (access is per player). test_crawl `test_locked_door`, test_mover
  `test_locked_door`, test_sim `test_time_locked_cells_known`; docs/NOTES.md "Time Dungeon: a waypoint in a locked
  cell".
- **Patrol.** Nothing to fight or loot: walk to the next waypoint (Mover routes, human pacing:
  run, pauses, sidesteps). The walk stops as soon as there is something to do (`Mover.walk_to`
  `stop`): a target within `--pull-range` of us, an attacker, a leave rule, speech nearby. The
  next waypoint (`Crawl.choose`, since 2026-12-14) is the one **hunted longest ago, earlier runs'
  visits included**: the visit rows keep when each waypoint was last hunted (`hunted`) and the
  next run starts from them, so a run doesn't begin on the arrival's rooms as if nothing had been
  hunted (before, staleness was this run's own and capped at 10 min). "Longest ago" is compared in
  steps of 10 min (`STALE_STEP_S`, the area rest), one never hunted first; among equals staleness
  / (1 + route steps / 20) with ±15 % noise, so nearby ones first; one where players or pets were
  seen in the last 5 min (they take the kills) only when no other is left. Gone with the zone
  rules: the value of kills there this run, the zone's gold rate and `--crawl-deep-x`. A waypoint
  must be in reach of the way out ("Reach and the way home").
- **At a waypoint.** Nothing showed up: a glance of about `--crawl-dwell` s, then on (Cavernam: none, the next leg
  in the same tick, since 2026-12-18; not the default, the Ossuary's deaths: docs/NOTES.md "The patrol's pace"). Targets
  came (met on the way there or at it): stay while they keep coming; `--crawl-depleted-s` without
  one and the area is depleted, skipped for 10 min.
  - **Looked at counts** (`Crawl.glimpse`, `SEEN_R` 7; user 2026-10-24: "patrolling to the ends of hallways when
    we've already killed the monsters there"): every waypoint in our line of sight within 7 tiles counts as visited
    (its staleness starts over), wherever we stand; a patrol leg (not one toward a monster in view) stops as soon as
    its waypoint is in sight within 7 ("patrol to (x, y): stopped (looked at it from N tiles)") and that counts as
    arriving there. Before, only a waypoint stood on was visited, so a hallway walked past or looked down was walked
    to its end later.
  - **Looked at, nothing in view: on at once** (`crawl.LOOK_ON`, `Crawl.in_view`, since 2026-12-19; run review
    hunt-20261219-161551-c22a finding 1: Aegis 3, 32 "looked at it" stops a run, each followed by ~2 s of glance with
    nothing in view): a waypoint arrived at by that stop, with no monster in view, gets no glance and no
    `--crawl-depleted-s` wait for more. The next leg is routed in the same tick, and an area where a target came is
    left as depleted at once ("crawl: area (x, y) depleted (N kill(s), looked at from D tiles with nothing in view);
    moving on"). The stand stays when one is in view: a monster in our line of sight within 18 tiles (`SEEK_R`, not a
    `--never-aggro` kind), or an awake one within 18, but not one the fight passed over (`HuntLoop.skip`). It also
    stays at a waypoint reached on its tile, which the walk didn't see from afar. Simulator: Aegis 3 value banked
    +1.6 % an hour, Ossuary 3 +3.9 %, Aegis 4 flat, no more runs with a Logan death in any (docs/SIM.md
    "Aegis Keep").
  - **Nothing left to wait for: on at once** (`crawl.STAY_OVER`, `Crawl.stay_over`, `--pets`, since 2026-12-27; run
    review hunt-20261226-081758-9dad finding 3; playbook P19, P0): at a productive waypoint he stands on, the
    `--crawl-depleted-s` clock isn't stood out when nothing is in view (as above), and the area is left as depleted, as
    at the clock's end ("no target for 3 s": the time since the last target). The clock stays while something may still
    come: a corpse queued, a monster gone from view alive within the clock's length or under the ground, a vet channel
    running, a pet that needs one. Live 08:22:12 and 08:23:01: the corpse looted, both pets full, 2-3 s stood each time.
    Without `--pets` the clock is a wait for the respawn and stays.
  - **On without a stop** (`Crawl.chain`, `crawl.CHAIN`, since 2026-12-19; user: "the runner still walks slowly and
    stops frequently whereas players flat out run from place to place"): when the waypoint a leg walks to is looked at
    or reached and its stay would end at once (the rule above, `--crawl-dwell 0`, a rush), the next waypoint (a
    monster in view sought first, as idle chooses) is chosen in the walk's own stop check and the walk goes on to it,
    routed from where we stand with no pause (`Mover.walk_to` `retarget`: the goal follows `Crawl.wp`; the walk's step,
    replan and circling counts start again). Logged "patrol: (x, y) looked at from D tiles, nothing there; on to (x, y)
    without stopping". Before, each leg ended there and the hunt's tick, the choice and the route came between: live
    hunt-20261219-221815-f2ba 22:20:28-56, seven legs of 8-32 steps, ~1 s between each. None to go on to, one in a
    trap field or near an avoided creature: the walk stops as before. So it does when the tick has something to do though
    nothing is in view (`HuntLoop.patrol_due`, `loop_hunt.PATROL_DUE`, since 2026-12-26): the run's time up, a stop asked
    for, a break or the budget due, the loot due home, the air, the pets owed 'All Guard Me'. Until then those waited for
    the next monster, on an empty level till "overall timeout" ended the run in an error inside the dungeon (test_sim
    `test_patrol_due`). Tidal Tomb 3, normal week, 40 paired seeds from 17, off -> on: banked 198.8k -> 197.6k an hour
    (paired -1,091 +- 1,225), damage on Logan 142 -> 159 an hour hunted, runs with a Logan death 3 -> 4: level. The fourth
    (seed 36) died 39 minutes after its first difference, the walk to the dolphin at 362 s under water where the patrol had
    gone on for another lap [INFERENCE: chance]. The simulator charges a state read 20 ms
    (`sim/link.py` `READ_COST_S`) and the runner's computing nothing, so the tick between legs costs it ~0.1 s against
    ~1 s live: it can't show the gain, only that the play is no worse (docs/SIM.md "Winterlands").
  - **Monsters in view first** (`Crawl.seek`, user 2026-10-17): a monster we'd fight within 18 tiles beyond the
    pull range sets the next waypoint (its area: not in a closed zone, in reach of the way out, not near an avoided
    creature, and the monster not standing in a `--crawl-avoid` box; the best by its
    value a kill (the model's below: gold coins, with `crawl.VALUE_ITEMS` the loot items too) over the time the kill
    costs: the fight, `SEEK_KILL_S` 20 s more, 0.3 s a route step; by gold a
    fighting minute over the route until 2026-10-25, when a tormented soul won over a reanimated daemon at the same
    range and the patrol walked away from the daemon), stops a patrol elsewhere and ends a waypoint's dwell. Live
    before: 68 of 159 patrol starts walked away from every such monster in view. Not one the fight passed over
    (`HuntLoop.skip`: out of our sight, pinned, another player's): until 2026-10-24 such a one was sought too, and the
    patrol went back to the souls in their cells over and over.
  - **Legs away from what we passed over** (`Crawl.left_behind`, since 2026-12-13): a leg to a waypoint 20+
    (`LEFT_FAR`) from every monster we'd fight within 15 (`LEFT_R`) that the fight passed over or keeps out of sight of
    is logged and counted (`walk_aways` in the visit row): "crawl: the patrol to (x, y) leaves N monster(s) we passed over
    within 15: bound soul 0x... 6 off, ...". A waypoint within 20 of them instead (`crawl.LEFT_STAY`, once a monster per
    10 min: "crawl: staying by the N monster(s) we passed over ...") ships **off**: in the simulator it halved these legs
    and cost kills and damage on Logan (docs/SIM.md "Maus 3: the patrol at a purger's neighbours").
- **The efficiency model** (`crawl.Model`). Per creature type: its fights (time to kill, hits lost,
  outcome) and its value a kill; estimates are shrunk toward the pool of all fights with 2 pseudo-fights.
  - **Value a kill** (2026-12-16, docs/NIGHTLY_TODO.md Done "most-gold-an-hour"): the kill's gold coins. With
    `crawl.VALUE_ITEMS` (**on** since 2026-12-16) also the loot items taken from its corpse, each at its `loot:<name>` price
    (hunt_return.price, the carried value's lookup; unpriced: 0), an item of `BIG_GP` 10,000+ a piece (cores,
    research materials, the dearer maps) a big drop: live a chance a kill alike for every type of a level, so it goes
    to a pool and every type's value gets the pool's big drops a kill (Maus 3 ~300 gp) instead of its own few. Off
    because in the simulator it banked 0.3-1.5 % more value an hour on every level tried, no more runs with a death,
    but more pet deaths on Inferno 2 (44 -> 54 in 288 runs; docs/SIM.md "Value a kill"). The `loot` event's items
    carry the name the client showed (`name`) since then; load_prior prices the older ones by the store's `names`
    events (crawl.kill_loot).
  A type is **avoided** when its estimated hits lost per fight exceed `--crawl-max-hits` × our max
  hits, its kills take longer than `--crawl-max-fight-s`, or we fled in more than 30 % of its
  fights (one flee from a type never killed is enough; 153 mongbat kills absorb a bad fight).
  Avoided means: never pulled (fought only when it attacks us), a Mover danger zone of 6 tiles
  around it (also where it was last seen, for 5 min), and its area is not patrolled to.
  - **The cost of a kill** (`crawl.KILL_COST`, built 2026-12-16, **off**): the seek's value a kill less the heal
    potions for its hits lost (`POTION_GP` 10 gp a `POTION_HEAL` 27.5 hits), and a type in 2+ of our monster deaths
    within 120 tiles of the spot at a rate a kill over the place's avoided (`crawl.death_avoid`: "in 3 of our 20
    deaths here, 1.64% a kill against the place's 0.36%"). Off because Maus 3 banked 2.1 % less value an hour with it
    (its runs with a death 27 -> 21 of 96; Ossuary 3 and Inferno 2 the same; docs/SIM.md "Value a kill").
- **Zones** (user 2026-12-14). A zone is a band of 40 route steps from the arrival, and since
  2026-12-14 only the visit rows' bookkeeping unit (minutes, hits lost, gold, kills, survival
  leaves): **every zone is open from the start**. Before, a zone opened only once the one before
  had `--crawl-learn-s` of time observed in it and its own predicted hits lost a minute (the one
  before's × 1.5) were under `--crawl-max-dmg`: on the Ossuary's level 3 (11 zones) a career's
  first run got to zone 3.3 on average and its fifth to 5.8, zone 6 opened in 45 of 156 runs and
  zones 10-11 never. The damage rule stood in for the walk out when hurt (2026-10-13, before the
  heal in place), and it shut everything behind a costly band in every direction while that band
  stayed open: the Ossuary's north-west room, spread over zones 4-7, had 1.69 deaths an hour
  against 0.17 on the rest of the level. What closes a zone now: `--crawl-max-leaves` survival
  leaves from it in one run, for the rest of that run, and never the arrival's. A dangerous room
  is a `--crawl-avoid` box.
- **Reach and the way home** (user 2026-12-14). What limits how far in the crawl goes is the
  way out: the route steps to it (`Crawl.dist_out`: to `--leave-gate`'s moongate, round the
  `--crawl-avoid` boxes; the exit spot without a gate), not the steps from the arrival.
  - **Hunting home** (`HuntLoop.hunt_home`). A planned end due (the loot to take home, `--kills`,
    the amulet, a stop request, the Arcane Essence, vet supplies or heal potions running low) more
    than `crawl.HOME_R` (120) route steps from the way out: the
    hunt goes on, every rule of it in force, and the patrol goes only to waypoints nearer the way
    out than Logan has stood since (each time the one within `HOME_STRIDE` 40 route steps that
    brings him nearest it, cleared or not, else the nearest; a monster in view
    is patrolled toward only when its area is nearer too). The waypoint held from before is put to the same test at
    every choice of the patrol and dropped when it fails (`crawl.HOME_DROP`, since 2026-12-27, for the `--timeout` reach
    below too; "crawl: (x, y) is out of reach of the way out now (N route steps from it); choosing another"; playbook
    P12, P0): live 2026-12-26 09:55:37 (hunt-20261226-093631-e5ea finding 1) the hunt home began and he went on for
    111 s toward one picked a minute before, away from the way out. The leave starts inside 120 steps;
    after `HOME_MAX_S` (20 min) or 20 s with nothing nearer to patrol to, from where he stands.
    While it lasts `leave_reason` doesn't name the supplies (the walks, the loot and the bard
    skills would break off on it).
    Log: "hunting home: \<why\>; N route steps from the way out: the hunt goes on toward it, the
    leave from within 120", then "hunting home: N route steps from the way out after N s; leaving
    now"; the visit row counts `hunts_home`. Why: the leave's own fought leg ends after
    `GATE_FOUGHT_S` (10 min) and walks the rest; of the Ossuary's time-up leaves from over 120
    steps 9 of 15 died, from 61-120 10 of 206, from 60 or less none of 62. Survival leaves, the
    leave for air and a leave by recall from where he stands are as before. `HOME_R` is 120 and
    not 60 because of Maus 3 (docs/SIM.md "The Ossuary: zones, reach and the way home").
  - **A run with `--timeout`** keeps within what the time left covers at
    `crawl.HOME_S_PER_STEP` (4 s) a route step, never under 120 steps (`HuntLoop.out_bound`,
    `Crawl.bound`): waypoints farther from the way out aren't chosen, and from beyond it the
    patrol heads back as above, so its last minutes are hunted by the way out. Live runs have no
    `--timeout`; the simulator's have.
- **Safety.** The leave rules are unchanged and checked first every tick; the route margin
  follows us: `--leave-at` + `--leave-per-step` × the route steps from where we stand to the exit
  (capped at `--heal-at` − 0.05), so a survival leave from deep runs (Mover urgent) the shortest
  route back to the exit spot and takes the exit step; the Mover never steps on a known teleporter
  but the exit. The episode row's `route_steps`/`leave_at` are the ones at the leave.
- **Persistence.** Every engagement (both modes) is a `fight` job event; a zone's closing is a
  `crawl_zone` event; each visit row has a `crawl` block. The next run's model
  starts from them (`crawl.load_prior`), so a creature fled from stays avoided and the waypoints
  hunted lately aren't the first ones again. Rows written before the rename (0-based `levels`) are
  read as zones from 1.
- **`--crawl-loop`** (user 2026-10-13): fight the whole level the way a human does. A human clears
  a pack, moves straight on to the next and keeps going, roughly in a loop. Respawns run on a
  timer, so nothing comes back within seconds of a clear.
  - The waypoints form one tour: from the one nearest the exit, always on to the nearest unvisited
    one by route (`crawl.tour`), and the last leads back to the first.
  - The runner walks the tour in order, past areas it cleared within 10 min and areas of avoided
    creatures.
  - There's no hold at a waypoint: a cleared area is marked depleted and the walk goes on at once.
  - Built for the Mausoleum `--pets` hunt: the zone gating of then never got the crawl past x 5224,
    short of the bound souls and corpse purgers Logan fought (docs/SIM.md).
- **Moving keeps the Stationary Penalty away**: patrol walks are steps; the longest stay is a
  depleted-area hold (90 s), well under the 240 s reposition.

### Limits

- Zones are distance bands on dungeon level 1, not floors and not rooms: a room's own record
  (deaths, survival leaves) closing it, as a `--crawl-avoid` box learnt from the store, isn't
  built (docs/PLAN.md "Zones: open from the start; reach and the way home"). Floor transitions
  through a teleporter (to dungeon level 2+) aren't implemented (the NPD has none known).
- A survival leave is blamed on the target engaged at that moment, whatever else hit us.
- The avoid radius (6 tiles) and the 10 min area rest are guesses [INFERENCE: aggro ranges and
  spawn timers unknown]; mobs that stay out of reach are still dropped by the pin rule (the
  runner never walks to melee).
- Kill stealing is seen only as players or pets in an area and as kills without gold.

### Starting a crawl (overseer)

`run hunt --enter --crawl --pull-range 8 --mana-reserve 999 --target-name "" --gheal-min-missing 1 --timeout 3600`

The live fight-spot arguments plus `--crawl` (no `--fight-spot`). Every zone is open from the
start; watch the log for "crawl: zone N closed for this run", "hunting home", "avoiding" and
"depleted".

## Guards

Overall timeout, movement stall, the agent gate, death (`death` juncture with the attackers and threats, stop; a death
to monsters is recorded for the next run's corpse run, "The corpse run"). (A server-restriction text guard stopped runs until 2026-11-26; removed, ANTICHEAT.md §8 rule 4.) **A paused gate ends
the run** (since 2026-10-18; user: "have the run end once I pause the agent gate", after a run walked on out
of the Mausoleum while he played Logan): the first state read or refused action that shows it raises
`agent_link.GatePaused` (`Link.end_on_pause`, set in `main`), the visit row is written, "stopped: the agent
gate was paused (the user took over)", exit 1, and nothing more is sent. A scheduled break is still waited
out. test_loop_hunt `pause`.

**Transfixed: walks wait it out** (`agent_link.Mover.held`, since 2026-10-20). A vampire countess sometimes
transfixes Logan himself, not a pet: "The creature overpowers your will and transfixes you!", every step denied
and items refused ("You cannot use items while in this state.") until "You are no longer hindered." 11.1 s later
(live twice). Every walk (retreat, gate, patrol, back to the pets) stops stepping while that holds, still
runs its guard and `stop`, logs "<label>: held in place; waiting it out" and "free to move again
after N s", and plans again. The denied steps don't count toward `--max-blocked` and aren't remembered as
blocked tiles. At most `HELD_MAX_S` 13 s if the end line is missed. Before, a retreat at 19:23:23 counted 21
denials in 7 s and the run aborted ("too many blocked moves"), leaving Logan on Maus 3. test_sim
`test_transfixed_walk`. **The buff holds too** (since 2026-10-24): Hinder, Entangle or Paralyze on us
(`agent_link.HOLD_ICONS` 19/20/135 before their `ends_t`) is a hold for the walk's checks, and a step denied
while one holds is never taken for a door's denial. Live 2026-10-24 00:40:29 on the walk in, "Your feet
stick to a strange substance!" (Entangle) came as Logan stepped beside a door on Maus 2. The next step was denied
and read as the door's. The door's retry then only turned him: the denial had kept his facing. The door was
walled and the run aborted ("no route"), leaving him there. Now an open-door retry that only turns him steps
once more (`Mover._try_door`). test_mover `test_held_at_door`. Transfixed, Logan is silenced too: a pet command
then gets "You have been silenced and cannot speak." and the pets never take it (live 2026-10-17 15:27:06 an "All
Guard Me", 2026-10-21 09:49:20.84 the leave's "All Follow Me"), so `Team.say` waits the transfix out first ('saying
"All Guard Me": held in place; waiting it out'): nothing else can be done meanwhile (steps denied, items and skills
refused).
test_sim `test_countess_reguard`.

**A Paralyze: the trapped pouch** (`HuntLoop.pop_pouch`, `POUCH_PARALYZE`, since 2026-12-16). A Paralyze on Logan (buff
135 before its end) with a live trapped pouch (pouch 0x0E79, hue 38) anywhere in the pack: a hotkey's reaction later
the pouch is double-clicked; its blast's hit breaks the Paralyze (knowledge #1260, #9808, #16854; the user's 'PK
Getaway' script does it). Every `healing.RETRY_S["pouch"]` 1 s again while it holds. Log "paralyzed: set off the
trapped pouch 0x… to break it (N left)", job event `pouch`; with none, "paralyzed: no live trapped pouch in the pack
to break it; waiting it out" once a run. Live 2026-12-14 19:21 a red's Paralyze held Logan 6.0 s while three reds
readied their spells, all five landing together as it broke (docs/NOTES.md "The Ossuary: dead to three reds on level
2"). Any live trapped pouch but the loot bag first; the loot bag (the user's trapped pouch the loot goes into, "Loot")
last, its trap spent then. Spare pouches need Logan's shelf loadout (the drop-off's Resupply then keeps them topped
up). Simulator replay `sim/fight1921.py` (24 seeds): 22 dead before, 20 with the loot bag alone, 19 with three
pouches (paralyzed 86 -> 25 s). test_sim `test_pouch_breaks_paralyze`.

**A world save doesn't use up a wait** (`agent_link.Deadline`, `Link.save_t0`; the wait begun mid-save since
2026-11-06). The server answers nothing during a save ("The world is saving, please wait." ... "World save complete"),
so a wait doesn't count the save's time; a wait begun while one was under way counts only the part of it inside the
wait, not the save from its start line. Live 2026-11-05 23:37:12.39-16.63 (a 4.2 s save, docs/NOTES.md "Dead on Maus 2's
walk in (2026-11-05 23:37)") a cover walk's turn went out 0.06 s into it, the proxy gave it up at 15.48, and the step's
0.4 s wait for a teleporter's move from then got all 4.24 s added: the next step went out at 20.33, 3.1 s late, Logan
standing in two calamities' shot (-27). `sim/fight2337.py` (the live layout and save, 96 seeds): deaths 27 -> 0, the
first cover's arrival 9.8 -> 6.8 s (median). test_mover `test_turn_in_world_save`.

**A failed walk doesn't end the run** (`agent_link.WalkFailed`, `HuntLoop.walk_failed`, since 2026-10-20). A
walk the Mover gives up on (no route, too many blocked moves, too many replans, boxed in, cut by mobiles, over
its move bound) leaves Logan where he stood. Inside the hunt the ticks carry on from there (fight, heal, vet):
"a walk failed: <why>; carrying on from here (N in 300 s)". More than `WALK_FAIL_MAX` 3 within
`WALK_FAIL_WINDOW_S` 300 s and he goes home by the planned leave ("LEAVING by the moongate: 4 failed walks in
300 s (last: …)"); the run then ends at home (exit 0). `--max-blocked` (20) now counts one walk's denials, not
the run's: the run's total grows for hours (the 19:23 retreat's first denial was already the run's 8th), and
the abort names the walk ("retreat: too many blocked moves (21 in this walk)"), so the walks that catch their
own failures (the retreat: "retreat cut short") see it. Before, any of these ended the run in the dungeon:
live 2026-10-20 19:23:30 Logan was left on Maus 3, and he and both pets died standing by 19:30. test_sim
`test_walk_failed_carries_on`.

**An error inside the dungeon escapes home** (`HuntLoop.on_error`, `escape_home`, since 2026-10-24). User, after Logan
was left alive on Maus 2 by the walk in's "no route" (00:40:32) and a calamity killed him there 30 minutes later
(docs/NOTES.md "Entangled beside a door on the walk in"): "Overseers should escape from the dungeon and return home
when there is an erroneous stoppage like that." Any error that ends the run (an `Abort`, a `WalkFailed`, a crash)
while Logan is alive inside a dungeon where recall is forbidden (`escape.recall_forbidden`) and `--leave-recall` is
given now gets him home first, and the run still exits 1 (a walk in's leg with no route while safe is planned again
and left by the gold moongate first: "A leg with no route" above):
- `ERROR inside the dungeon at (x, y, z): <error>; escaping home`
- `escape: …` names the way out it takes (below); a way that fails is looked for again from where it left him,
  `ESCAPE_TRIES` 3 ways at most, `ESCAPE_RETRY_S` 5 s apart (`escape: <way>: <why>`). **Attacked between tries**
  (since 2026-11-10; something on us by `attackers()` or a hold on us, pets, no hostile player in view): the walk-in
  fight (`walk_in_fight`, "escape: attacked; fighting before looking for the way out again") instead of the 5 s wait.
  Live 23:01:15-21 (hunt-20261110-224149-29c6) Logan stood the 5 s gripped and fed on by a bottomfeeder and hit by a
  flying manta between two tries of the same teleporter step, and died in the third.
- **The walk to a gold moongate** (`escape_by_gold_gate`, since 2026-12-16; P7, P15): it ends on the first tile the
  recall is allowed from (`ESCAPE_RECALL_REACH`: `escape.recall_forbidden`, within 2 of the gate), not beside the gate;
  and with something on us or a monster in war mode coming at us (`coming`, the planned walk out's stop) and no hostile
  player tracked, the pets take it first (`walk_in_fight`: "escape: flamehound in war mode 10 tiles off at (x, y) on the
  way to the gold moongate at (x, y); the pets take it first (1 of 2)"), `ESCAPE_GATE_FIGHTS` 2 times at most, then
  on and the recall with nothing on us (a hit breaks a recall's cast). Live 2026-12-16 02:25:41-02:26:08
  (hunt-20261216-022057-429d, Inferno level 1): Logan stood 27 s at (7598, 2167), in the recall's reach, "to the
  moongate: route 1 steps" three times with no step, while a flamehound that came in already angry swung on him 47,
  the pets beside him on 'All Follow Me' and no 'All Kill' (docs/NOTES.md "Review findings 2026-12-16: the escape
  stood at the gold moongate"). test_sim `test_escape_gate_fight`.
- Home: `recalled home to …`, the bank and the drop-off as after a leave, `escaped home after: <error> (by <way>)`,
  then `ABORTED: <error> (escaped home by <way>)`, the line the wrapper's task_failed quotes. An `escape` juncture
  (severity attention) and an `escape` job event.
- Not home: `escape failed: <why>`, then `ABORTED: <error> (escape failed: <why>)`; the `escape` juncture is
  urgent ("… Logan still inside at (x, y, z)").

The way out by level (the planner never routes over a teleporter, so each level has the ways it can walk; docs/PLAN.md
"Escape home after an error"):
- **First level** (a gold moongate within `GOLD_GATE_STEPS` 120 route steps, `gold_gate_way`): the walk-in leave's
  flight to it (`flee_out`: a red's danger zones and ropes if one shows up) into the recall's reach, what comes at us
  fought first (above), "All Follow Me" again there, the recall home.
- **Hunt level** (a route to `--leave-gate`; of several, the easiest, `pick_gate`: "escape: the leave gate at x,y is in
  reach, the easiest of 3 (…)"): the leave by the crimson gate as on time up (`leave_by_gate` planned: the pets on "All
  Follow Me" waited for, attackers fought; a red's flight if one is in view), to `--gate-dest`, the recall home from
  there.
- **Middle level** (Maus 2 under Maus 3's command: no route to a gold moongate, none to the leave gate): the
  `--enter-via` teleporters still ahead, the nearest by route first, at flight pace (`walk_in_rush`), then the leave
  gate as above.
- **Hunt level off the gate's** (Tidal Tomb's level 3, the gate a level up: no route to the leave gate, one onto a
  `--leave-via` teleporter): the leave by the gate, through them first (`leave_up`; "escape: the leave gate is on
  another level: …"). Gates on both levels (Maus 2's command): the easiest of them all, `pick_gate` pricing the other
  level's by its teleporter leg ("escape: the leave gate is on another level, the easiest of 2 (95 steps; (5371, 748)
  303): …"). test_sim `test_go_home_maus2`: from the east room by (5522, 637) and Maus 3's gate, from the west complex
  by its own (143 steps against 210), home with both pets each time.
- A recall allowed where he stands (a try before got him out): the recall.
- **A side room off a level** (no route to any gold moongate, `--leave-gate`, `--leave-via` or `--enter-via` tile, but
  one through a known teleporter: Maus 3's mini-boss room): through it first (`out_of_room`, "escape: no route from
  (x, y); out through the teleporter at …"), then the level's way as above. The leave by the gate steps through when
  its plan to the gate finds no route, before its fought walk. Live 2026-11-04 21:36:27-49 (hunt-20261104-213625-eb1f):
  `--go-home` in that room recalled four times and aborted; the custodian killed Logan at 21:37:10.

"Inside a dungeon" is the scenario's `dungeon.boxes` (`escape.recall_forbidden`); the Mausoleum's has a second box for
the mini-boss room (x 5232-5255, y 549-599: the map's walkable tiles from (5242, 587)) since 2026-11-04: its first box
ends at y 600 and the --go-home run read the room as outside ("--go-home: at (5242, 587): the recall home").

No escape after a death (`death` juncture), on a
paused agent gate (`GatePaused`: the user took over) or `ctl stop`, outside a no-recall dungeon, or when the error came
from the escape itself. The overall timeout no longer aborts once the escape began. `--go-home` takes the same way out
on its own. test_sim `test_escape_after_walk_in_error` (the live walk in's failure at (5507, 691): home by the
teleporters and the leave gate, both pets along), `test_go_home` (from the first level, Maus 2, Maus 3 and its
mini-boss room), `test_go_home_tidal_level3` (up the arrival strip to level 2's crimson gate),
`test_no_escape_on_death_or_stop`; test_escape `test_no_recall_in_dungeon` (the room inside).

**No speech hold** (removed 2026-10-15; user: "GMs don't check attendance for dungeon crawling and
stopping because a player speaks will definitely get us killed"). The hunt doesn't read nearby speech
or invulnerable players in view: no `speech_nearby`, no `gm_suspected` from the runner, no Laya
triage, and `--quiet` / `--triage-url` are gone. The lumber runner keeps its hold. Store rows from
before still carry `speech_hold` / `speech_clear` events, and the Jobs page still counts them.

## Spins with allies (user 2026-12-28)

User: "the first time we see a given ally (e.g. Horsehoe Bae) within 14 tiles of us on a run, we give them a
friendly spin. Then, any time the runner sees an ally do a spin, we do a spin after a short human reaction delay."

- **Who:** a player of our guild or alliance (`threats.ally`), not a pet, a ghost or staff.
- **Owed** (`harness/greet.py` `Greeter`, fed by every state read): a hello per ally per run, within `GREET_R` (14);
  an answer to the world model's `spin` event of an ally anywhere in view (docs/NOTES.md "Players' spins"). Each is
  due a person's reaction later (`human.reaction("read")`). One spin of ours answers every spin seen before it and
  greets every ally within 14 tiles, who all saw it.
- **Done** (`HuntLoop.ally_spin`, `agent_link.spin`: three turns in ~1.1 s, the answer going their way round): in a tick,
  between two steps of any walk (`check_guards`, the walk goes on after), at home in `rest` and `wait_pk`, and just
  before the recall in (`spin_before_recall`).
- **Only when calm** (`spin_calm`): not fleeing, walking out, leaving, a ghost, held or lagged; nothing on us or the
  pets, no monster in war mode within `SPIN_CALM_R` (8), hits above `--heal-at`. Until then it waits: a hello for as
  long as the ally is within 14 tiles, an answer `REPLY_KEEP_S` (15 s). A hit, a swing or a spell on us cuts the spin
  short; the hello is tried again `RETRY_S` later.
- Job event `ally_spin`, total `ally_spins`. Test: test_sim `test_ally_spin`; the event: test_world_units
  `test_spin_event`.

## Memory

One episode per visit (loop `hunt`): `visit`, `t_start`/`t_end`, `spot`, `fight_spot`, `route_steps`
(the route back to `spot`; crawling, from where we stood at the leave), `leave_at` (with the route
margin), `spell`, `hits_start`, `kills`, `lost_kills` (kills taken back: someone else had the loot
rights), `gold`, `xp`, `hits_lost`, `casts`, `heals`, `leaves`,
`stationary_clears`, `repositions` (Stationary Penalty walks), `ended` (the leave reason, `done`,
`time is up` or `stopped`). Job events `kill`, `loot` (`mob`, `name`, `gold`, `xp`, items,
`lift_rejects`; `refused` = `blue` or the server's refusal text for a corpse not ours), `leave`, `soul_jar`
("Soul jars"), `escape` (`why`, `ok`, `way`, `from`, `to`, `failure`, `ways` tried, `escape_s`: "An error inside the
dungeon escapes home", and `--go-home`),
`death`, `speech_hold`, `speech_clear` (until 2026-10-15), and **`fight`** per engagement, both modes (`serial`, `name`,
`body`, `fight_s` from the first attack, `hits_lost` meanwhile, `outcome` kill / fled / dropped /
lost / switched / ended, `mode`, crawling also `zone`); `leave` has `route_steps`. Crawling:
`crawl_zone` (a zone closed, with `floor` and why; rows from before 2026-12-14 also openings, with
the rates) and the visit row's `crawl`
block (`spot`, `floor` = the dungeon level, `band`, `closed`,
`avoided` types with why, `waypoints` held, `depleted` areas, per-zone `s`, `hits`, `gold`,
`kills`, `leaves`, and `hunted`: {"x,y": the time each waypoint was hunted this visit}; rows from before
2026-12-14 have `unlocked`, the deepest open zone then, and no `hunted`); crawl.load_prior reads them back. Gold
looted is the backpack gold delta (or the status gold delta, whichever is larger; the loot act's
own reply was unreliable live).

**XP** is Outlands mastery-chain experience: a kill gives the creature's gold value × our damage
share ([wiki Experience_Gain](https://wiki.uooutlands.com/Experience_Gain); no mastery chain needed
to accumulate it). No capture shows a per-kill XP message (docs/NOTES.md "Experience"), so `xp` is the gold the corpse held when
opened, before looting [INFERENCE: equal to the creature's value for a solo kill; the weekly bonus
and Fortune scale gold and XP alike per the wiki]. Unlooted kills have no `xp`. The Jobs page's
Hunting dashboard shows kills, gold and XP (docs/VISUALIZER.md §2.4). While a run goes, the Live
page's Hunt job pane shows its totals, gold/hr and kills/hr over the last 5 min and damage per
second (§2.16): every intent carries the run's headline `totals` as `tally` (`INTENT_TALLY`: the pane's
counters, under the proxy's 32-entry cap), its start as `started` and the visit number as `trip`.

### Loot rights (2026-10-03)

Loot rights go to whoever did the most damage; looting another player's kill is a criminal act the
server blocks (user, 2026-10-03). The corpse's S2C `0xFF` sub `0xDEAD` carries its notoriety, kept
on the corpse item as `notoriety` (latest value; docs/WORLDMODEL.md). In captures 20261003_113952,
_123614 and _125556 (timed replay through `WorldRuntime`) the agent opened 125 corpses: all 35 refused
with "Players cannot commit aggressive actions in that location." were notoriety 1 (blue), all 90
opened were 3 (grey); in 125556 alone 29 / 65. Before this change the runner lifted anyway after a
refusal (a second refusal, `27 05`, the item back in the corpse, `0x1D` ~190 ms later), counted the
vanished item as taken ("looted 1 item(s) from a mongbat: +0 gold, ~21 xp", 125556 13:03:58) and
counted the corpse's gold as xp. Now (`loop_hunt.loot`):
- A **blue corpse** (notoriety 1) is skipped before any walk or open: no packet, logged "corpse of X
  is someone else's kill (blue): not looted".
- An **ally's kill** (the monster was seen in an ally's fight, `ally_fought`; "Someone else's fight" above) is skipped
  the same way even when its corpse is grey and the server would let us open it (user 2026-10-28: "we can loot the
  corpse, but we shouldn't as that is rude"), refused as "ally".
- A kill whose corpse is **always empty** (`EMPTY_CORPSES`: the pincer crab, a dungeon-nest crab's broodling; since
  2026-10-28) is never queued for the loot: no walk, no open (each cost ~4-5 s, 245 of 245 empty: docs/NOTES.md
  "Tidal Tomb: a pincer crab's corpse is always empty"). It still counts as a kill, with a gold-model sample of 0.
  test_loop_hunt `empty_corpses`.
- **No loot walk into an area hitter's reach or a shy monster's shot** (`--pets`, `Team.loot_tile`, since
  2026-10-21). With an area hitter (`tamer.AREA_R`, a charger) or an awake corpse purger or blightmare (in war mode,
  `Team.shy_awake`; its shot: sight within 12 or 13, `Team.shot_at`) in view, the corpse is looted from a tile clear
  of every area hit's reach (`area_zone`, the stand-off's model) and out of every such shot within `combat.LOOT_RANGE`
  2 of it, out of fire, the fewest monsters in war mode within 3, the fewest idle eyes, the fewest steps (the vet
  tile's chooser, which ranks the vet tile by the shots too): "to the corpse: looting from (x, y), N from it, out of
  the area hits' reach". Every loot walk's route is bounded to twice the distance + 8 steps (`LOOT_DETOUR_STEPS`;
  round an area hit's reach among the Mover's danger zones when that is a short detour, `Team.around_areas`, else the
  plain walk within the same bound): unbounded it planned 117-123-step detours to corpses 7 tiles off, and after a
  refused shove in the countess corridor at (5182-5184, 682) it walked 119-123 steps through two rooms away from the
  pets (simulator 2026-10-21: 14 of 41 deaths in one batch); longer, the corpse is left ("corpse of X at (x, y): to
  the corpse: only a N-step detour …; leaving it"). When every tile within 2 of the corpse is in reach or in a shot it
  stays queued (other players race us to loot): "not looting <name> yet: the corpse at (x, y) lies D into an area
  hit's reach, every tile within 2 of it too; waiting for the area hitter to die or go" (or "… lies in the shot of
  the awake corpse purger, every tile within 2 of it too; …"), looked at again every
  `LOOT_DEFER_S` 1 s (`HuntLoop.loot_next` passes it over meanwhile, so the fight goes on) and looted as soon as the
  hitter is dead, gone or out of war mode. Held `LOOT_HELD_MAX_S` (120 s, since 2026-11-22) it is left: "not looting
  <name>: held 121 s (…); leaving it". A wind-down and the leave rules wait for the loot queue, so live 2026-11-22 a
  corpse in an awake soulcatcher's shot held `ctl stop --after-trip` for good (test_sim `test_loot_held_left`).
  **Back to one we were put off** (`loop_hunt.LOOT_BACK_STEPS` 24, 0: off; `HuntLoop.loot_back`, since 2026-12-27;
  playbook P0; run review hunt-20261226-075135-c3cb finding 2): a kill's corpse beyond the loot range (10 tiles on a fought
  leg, 18 on the crawl) was left for good, though most often our own stand-off or step aside had made the distance. Now it
  is walked back to while the way is at most 24 route steps, `LOOT_BACK_TRIES` 2 walks a corpse, which stop as an advance
  does (`Team.pull_check`): "back to the corpse of a lighthouse shellpod at (x, y): 15 steps". An awake monster whose hit
  round its target would reach the pets by it (`Team.hitter_there`) keeps it queued meanwhile ("not looting ... yet: 15
  steps back to the corpse at (x, y), the awake combustive zoa would reach the pets by it"); he doesn't stand for it, the
  walk stops once it is clear (`HuntLoop.loot_back_due`), and it is left when the way back is longer by then or it is out of
  view. Not with a leave rule on, on an oxygen leg, in Winterlands or at a
  fixed fight spot. Live 07:53:46 the corpse was left 15 off; 19 left so 2026-12-23 to -26, all 11-17 off.
  test_sim `test_their_zoa_corpse`.
  **Nor to beside an awake monster** (since 2026-10-26): not to a tile
  within 2 of a monster in war mode near the corpse (not a shy one: their shot rule above), as the spacing off the
  tank. If no tile within 2 of the corpse is that clear it waits ("… lies beside the awake ocean bedrock, every tile
  within 2 of it too"). In the simulator, Tidal Tomb seed 6 walked "to the corpse" at 100 hits to beside a provoked
  ocean bedrock and was at 13 seven seconds later. Here clear and within reach: looted from here. User 2026-10-21; live
  hunt-20261021-091743-38b6 09:54:10 "to the corpse" walked to (5242, 676), a tile from the reanimated daemon
  fighting the pets, 8 s before its death. `ctl act loot` doesn't walk. test_sim `test_loot_off_area_hitter`.
  **Nor into an awake melee monster's keep** (since 2026-12-12, `MELEE_KEEP`, the vet walk's rule): the loot tile is
  `Team.melee_zone`'s reach + 2 off every awake monster that is no caster or ranged monster and not on us (4 off a giant
  pincer crab), and the loot walk routes round it (`around_areas(melee=True)`). Every tile within 2 of the corpse in
  it, or the corpse there with no tile found: the loot waits ("… lies beside the awake …" within 2, else "… lies within
  K of the awake <kind>, every tile within 2 of it we reach too"). In the simulator (test_sim `test_tidal_leave_crab`
  seed 8, the pets casting from their measured reach) "to the corpse: looting from (6906, 2051)" walked by a giant
  pincer crab fighting the pets: "stopped (hit on the way, 100 -> 65 hits)" and a pinch 6 s later; test_sim
  `test_loot_off_melee`.
  **Nor into an idle shy monster's first sight** (since 2026-10-26): when the loot tile (or the corpse) lies where an idle
  shy monster would see Logan before a pet (`Team.shy_first`), the loot waits ("not looting X yet: the corpse at (x, y)
  lies in an idle master reanimator's sight before the pets'"); the patrol pull or the fight wakes it on the pets first.
  Simulator, the live 19:30 room (test_sim `test_caster_room_pets_first`): the shadowguard patrolled and killed from the
  doorway, then "to the corpse" 9 steps into the room woke the reanimator onto Logan.
  **Nor from a clearwater grouper's bubbles' reach** (since 2026-10-28; "Fire and bubbles on the ground" above): a
  corpse with a bubble within 2 is looted from a tile out of every bubble's reach. When every tile within 2 is in reach,
  the loot waits ("… lies in a clearwater grouper's bubbles' reach, every tile within 2 too"); a bubble lasts ~2 s. A
  bubble landing beside us mid-loot steps us out between lifts, keeping the corpse within 2 (live 2026-10-28
  21:13:48-51: Logan looted from beside one, -40).
  **Out of every awake caster's and shooter's shot, close ones whatever our sight says** (`LOOT_SHOT_ALL`,
  `Team.loot_shooters`, since 2026-12-19; run review hunt-20261219-144506-d5fc finding 4; P16, P3): the loot tile's
  shots are every caster and ranged monster in war mode in view, not the shy ones alone, and a tile within
  `LOOT_SHOT_NEAR` (5) of one counts as in its shot even where our map's line of sight has it blind. Live 2026-12-19
  15:02:26 a drowned mariner at (6845, 2089, -68) cast at Logan on (6842, 2087), 3 off it and 20 z above it on the
  ledge, where `los.Sight` saw nothing: -23. Since 2026-12-25 an idle shy one that near the tile, no pet as near, holds
  the corpse too (`LOOT_IDLE_NEAR`: "lies N from an idle <kind>, nearer than the pets"; the same ledge again,
  hunt-20261225-001254-9dd0 00:41:59, -48; `test_loot_idle_near`), and the tile is looked at again on the way
  (`LOOT_REJUDGE`, `Team.loot_reached`): an area hit's reach or an awake melee monster's come over it ends the walk, the
  corpse kept (hunt-20261224-162139-9c0d 17:17:27 -32, hunt-20261223-232703-2cd5 00:09:45 -38; `test_loot_rejudge`).
  **Out of the rare wide hits round the pets too** (`LOOT_FAR`, nightly 2026-12-26, built and off; P2, P3): the area hits' reach
  the tile and the walk are judged by is `area_zone`'s `far` one, a zoa's volley 7 off each pet in its reach, not only the
  4 of its frequent spells; none clear: the corpse waits for the zoa's death. Live 2026-12-25 16:38:20
  (hunt-20261225-160834-3511 finding 3) "looting from (6839, 2081), 1 from it, out of the area hits' reach", 5 off the pet
  an astral zoa fought: its volley, -27. test_sim `test_loot_tile_volley`.
  **And no walk by a monster in war mode no pet fights**
  (`LOOT_PAST_AWAKE`, `Team.loot_past`; P6, P3): a monster in war mode that isn't fighting a pet (`pet_attackers`,
  `pets_hurt`), pacified or provoked onto another, within `SPACING_R` (3) of Logan or of the walk's planned route
  (`Mover.plan` round the area hits and melee keeps, as the walk goes), holds the walk: "not looting <name> yet: the walk
  to the corpse at (x, y) passes N off the awake <kind> (M off us), which no pet fights[; the pets on it first]". One on
  nobody (not on us, not another player's or an ally's fight) gets 'All Kill' first ("not looting yet: …; 'All Kill' at
  it first", `KILL_REPEAT_S`, `kill_unseen`); a wait for another reason (a shot, an area hit) still sends the pets at
  such a one beside us. Live 15:02:20-27 the walk "to the corpse: looting from (6842, 2087)" went 10 steps, 1 off a
  frenzyfin in war mode with FlUOrencePugh on guard beside Logan; it followed (-23, -15) and the mariner's cast came on
  the tile: 100 -> 39, the run's only dip under half. Simulator: docs/SIM.md "Tidal Tomb level 2: the loot walk by
  awake monsters"; test_sim `test_loot_walk_awake`.
  **And no loot away from the pets while they fight hurt** (`LOOT_PETS_CLEAR`, `Team.loot_pets_held`, built 2026-12-19, off;
  run review hunt-20261219-203304-a3c8 finding 2; P3 "loot once clear", P8, P9): while a live pet under
  `--pet-heal-at` fights (in war mode, or a monster in war mode beside it, with a monster awake in view), the tile
  we loot from (the loot tile, else here with the corpse in reach, else the corpse's) must lie within `--vet-range` of
  every fighting pet; else the corpse waits, kept queued, and is looted once the pets are clear: "not looting <name>
  yet: FlUOrencePugh fights under 95%[ and ScarletUOhansson fights], beyond --vet-range 5 of the tile we loot from; the
  corpse waits till the pets are clear". So does a pet's ghost in view with a monster awake ("… is dead with the <kind>
  awake; the corpse waits till the pets are clear"). Out of the area hits' reach alone is not enough. Live 21:14:10-24
  on Tidal Tomb level 2 "to the corpse: looting from (6890, 2014)" walked 15 steps and looted 8 s with FlUOrencePugh at
  57 % in war mode beside Logan on a woken lighthouse shellpod; the soulcatcher, the combustive zoa and a voidfin came
  on 16+ off him, she was at 8 % when he came back and dead at 21:14:36, the start of the wipe that killed him (1,063
  gold). Simulator: docs/SIM.md "Tidal Tomb: no loot walk off the hurt pets, a patrol refusal holds"; test_sim
  `test_loot_walk_pets_fighting`.
  **And the loot stops when the tile stops being clear** (`LOOT_AWAKE_STOP`, `HuntLoop.loot_unsafe`, built 2026-12-16,
  off: Ossuary level 3 runs with a death 6 -> 10 in the simulator; P3, P7): before each item, something on us
  (`attackers`), a chaser, a
  TELEGRAPHED wind-up with us in its reach
  (`Team.windup_on_us`), or our tile no longer clear by `Team.loot_tile`'s own rule (a monster woken within 2, an
  awake one's keep, an area hit's reach, a shy one's shot): "looting <name> stopped after N item(s): <why>; the rest
  once it is clear". The corpse goes back to the head of the queue (`LOOT_DEFER_S`), the tick's care or wind-up step
  goes first, and the rest is taken once the walk's rules allow it; the kill's gold model sample and its `loot` event
  come once, with the whole corpse. Live 2026-12-16 02:01:20-31 (hunt-20261216-014104-377b) a lesser molten daemon woke
  2 off the corpse and Logan looted on 6 s beside it, -26 and -27; 2026-12-15 11:41:49 (hunt-20261215-113523-b1c8) a
  sightless seer woke during a loot, its plumb -28; 2026-12-16 05:45:03 (hunt-20261216-050641-e6a7) a firestorm's
  '*charges*' came mid-loot, the step after the last item, -27. test_sim `test_loot_awake_stop`.
  **And no walk to a corpse while a survival leave rule fires** (`HuntLoop.loot`, since 2026-12-22, `--pets`): a
  corpse out of reach is kept queued ("not looting <name> yet: a leave rule (<why>)") while `leave_reason` gives a
  survival leave (any severity but the planned ones, `PLANNED`); the leave goes first. Live hunt-20261222-084608-5b36
  09:17:42 on TT 3: "pets wiped twice ... leaving a losing fight" and "to the corpse: route 21 steps" in the same
  second, a drowned buccaneer's barding-break shot and bleed 84 -> 40 on the way, Logan dead at 09:17:48.
  test_loop_hunt `leave_before_loot`.
- Our open answered by "Players cannot commit aggressive actions in that location." or "You may not
  loot this corpse." (the server's 0xAE system text; the client's Auto Open Corpses got the latter,
  ANTICHEAT.md A14) **stops at once**: no lift. The runner waits for the corpse's `0x24` or such a
  text after its `0x06` (the contents often arrive with the corpse, so they prove nothing). Every
  corpse is handled once: a refused one is never retried. [INFERENCE] The text carries no serial, so
  a client-made double-click answered in the same ~0.1 s would count as ours.
- An item counts as **taken only when it lands in the backpack** (its `0x25` into the pack, or gone
  with the pack's pile of that graphic grown: RunUO merges gold); a `0x27` lift reject (`lift_reject`
  event) means not taken (`lift_rejects` in the loot event).
- **Lifts 0.6 s apart at least** (`combat.LIFT_GAP_S`, after the human drag pause; since 2026-10-21). The server
  refuses a lift within ~0.5 s of the last one it took: "You must wait another moment before you may pick up an
  item from here." and `27 05` (the store: 144 refusals 0.06-0.50 s after the last taken lift, two at 0.511 and
  0.571; accepted from 0.387 s once, 0.467 s up; a refusal doesn't restart its clock). Such a refusal is tried
  again once the gap is over, `combat.LIFT_TRIES` 3 lifts in all, the leave rules and a heal below `--heal-at`
  checked before each retry: "lift of 0x…: 'You must wait another moment'; trying again in N s". So is a lift refused
  for the action before it (cliloc 500119 "You must wait to perform another action.", `combat.lift_action_refused`), a
  gap after the refusal: live 2026-12-24 12:45:18-21 a world save held the house chest's double-click and the
  Winterlands ticket's lift, answered both at its end, and the run aborted with a ticket left. Other refusals
  stay "not taken" at once. User 2026-10-21: "the runner loots items faster than the allowed delay, so we're
  leaving valuable loot behind"; live hunt-20261021-091743-38b6 left 5 items so (lifts 0.41-0.49 s apart).
  `ctl act loot` paces and retries the same way. test_sim `test_loot_lift_gap` (the simulator refuses lifts
  within `world.LIFT_GAP_S` 0.5 s).
- A blue or refused corpse is **someone else's kill**: its kill credit is taken back (`kills` - 1,
  `lost_kills` + 1; `--kills` counts only ours), it adds no xp, no gold and no value-model sample
  (`kill_value` isn't called). Its `loot` event has `refused` (`blue` or the text) with gold 0, and
  crawl.load_prior gives such kills no value sample (unknown, not 0), so the crawl's per-type
  value estimate doesn't learn 0 from another player's kill. The fight itself (time, hits lost) is
  still recorded: those costs were ours.

## The damage review (`harness/damage_review.py`; user 2026-12-15)

User, watching a live Ossuary run: "The runner lets Logan stand in many AOE mechanics and take damage unnecessarily
... I need a repeatable automated strategy for the coding agents to find issues like a human would who's looking at
the game, and fix them itself to make the runner play better."

**Why nobody saw it.** Changes were judged by runs with a death in the simulator. The simulator holds only the
mechanics someone measured, with the radii someone assumed, and the runner's rules read the same scenario file: a
radius one tile short or a mechanic never written down costs nothing there. Live, damage that didn't kill was never
looked at, and `sim/dmg_scan.py` names the attacker, not what Logan could have done about it.

**What the review is.** `python harness/damage_review.py --task <task_id>` (or `--window START/END`): every "-N" over
Logan in a dungeon is an incident with what a player watching would have seen in the 8 s before: monsters' emotes,
tinted art put down by him, effects on and flying to the tiles round him, the server's line at that instant, who
swung or shot, how long he had stood on the tile, and the runner's own log lines. Each gets a signature (a cue emote,
a line, ground art, a tick of one of those, melee, a shot), the signatures are ranked by damage, and four flags say
where a fix starts:

- `telegraphed`: the cue came 1 s or more before the number (five tiles of running);
- `stood N/M`: he was on that tile from the cue to the landing;
- `new`: the scenario's `specials` have nothing with that emote, or nothing for that monster;
- `beyond radius R`: it hit him farther from the monster than the radius the scenario and the area rule believe.

A disease's ticks (the server's "*looks violently ill*" over Logan a period before the first) go under what gave it:
the hit up to 1 s before that start, as a bleed's ticks go under the hit with its line; else the emote 0.3-6 s before
it (a cue, its lead the time from the emote to the start); else the start's line. The effect each tick shows on him
names a row only when none of these is there (since 2026-12-15: hunt-20261215-171318-3fd4 had an anubite's blight
after its "*exhales*" and a mummy's curse after its swing under "effect 0x376A hue 2051 on his tile"). A bleed's ticks
the same way from the server's line a period before the first when a scenario special's `bleed` has that `text`:
under that special, cued by its `action` animation its `delay_s` before the line (a special with `frames_only`: only an
animation of its `frames`), its lead the time from the animation to the line; no hit owns them when the special puts
no number of its own (since 2026-12-17: the barbed prowler's swarm, "Barbs rain down, causing you to bleed!" 3 s before
its first tick, read "barbed prowler: cast (by its animation)", 0 s, 337 unknown in hunt-20261217-184831-d91d; now
"barbed prowler: barb swarm (action 2)", 1.94 s, `telegraphed`).

A number a damage-over-time buff on Logan ticked with is that DoT's before anything else is read: no cue, animation,
line or chain of ticks can claim it. The DoT is buff 21 'Damage Every 3 Seconds', or any buff whose text starts
'Damage Every'. Each of its timers is one tick. The update that drops a timer arrives within 0.12 s of the number, and
the dropped timer's end names the stack it came from. The row is named after what put that stack on, seen in the 0.5 s
before the timers were added:
- the trap's effect on him or its art within 1: "blood trap: bleed tick" (effect 0x5683, art 0x7C69 hue 2227);
- the server's line: "spike trap: bleed tick", or a scenario special's `bleed` text as "<owner>: <id> bleed tick";
- a number on him up to 1 s before: "<that number's signature> bleed tick";
- none of these: the buff's own name.
Such rows are all ticks, with no hits of their own. Before 2026-12-18 hunt-20261218-212553-f4fb read a blood trap's
four ticks on Logan as "greater earth elemental: cast (by its animation)", the elemental's crushing fist (its cue
0.08 s before the number, under human reaction time; the fist hit AlaFlambe) and "unknown". That sent the first look at
the wrong monster (docs/NOTES.md "Time Dungeon: dead to a blood trap by the junction earth elemental"). Since then all
four read "blood trap: bleed tick".

A scenario special with no emote but an `action` is read by that animation: a number its `delay_s` after it is its
signature, as "boiler: cast (action 4)". A `spray` has no `delay_s`; its delay is from its first ring to its last,
`telegraph_s` to `telegraph_s` + `ring_s` × (radius − 1). That covers the ocean bedrock's and the white wyrms' breath,
"white wyrm: spray (action 4)". Before 2026-12-17 the breath's hits read "0 s, not telegraphed"; they read 1.58 s,
`telegraphed` since (run review hunt-20261216-210157-0554, tools). An `ooze`'s `bursts` `burst_s` apart are its
repeats from its `action` (the oozing noughtilus' aura: its later bursts read "unknown" or as its melee before). A
special's art that pops `lifetime_s` after it lands (`graphic`, `hue`: the clearwater grouper's bubbles) names a number
that comes then with that art within 2 of him, however few its pieces: "clearwater grouper: bubbles (its art popping)",
never `beyond radius` (its radius is round the art). Since 2026-12-19 (run review hunt-20261219-182310-3522, tools and
unknowns: 91 unknown -> 32, the bubble's -34 its worst). Logan's own server lines are never a number's cause
(`OWN_LINES`): the vet supplies' "You are able to resurrect your follower." took a scorch's 43 there.

The table's first line gives damage on Logan an hour and the telegraphed part of it: the figure a fix must move.
`--detail N` prints the worst incident's timeline for the top N signatures; read it before deciding what a row is.

**The loop.** After every run (the Seer by docs/OVERSEER.md §5 step 6, the shift skills' "Watch", the nightly
review's section 3) a row flagged `telegraphed`, `new` or `beyond radius` at 100 an hour or more is a bug, with no
death and no user report needed:

1. measure the mechanic over every capture that has it: the cue, the time to the number, who is hit by distance
   (hits and misses, Logan and the pets), the ticks after it;
2. put it into the scenario with those numbers (a new kind in `sim/world.py` where none fits), with its test;
3. give the runner the rule a player follows: out of its radius before it lands, or off the marked tiles when the cue
   shows and the time allows; with a test that fails before it;
4. prove it on the same seeds: that mechanic's damage on Logan an hour before and after, the mechanic in the
   simulator both times;
5. the next live run's review shows the row gone or small. Still there: the rule or the measurement is wrong.

**First run of it** (hunt-20261215-113523-b1c8, 417 s in the Ossuary, 446 on Logan, 3,850 an hour, 340 of it
telegraphed): docs/NOTES.md "The damage review: its first run".

**Whose number it was, once more (nightly 2026-12-26).** The run reviews of 2026-12-25 named what the tool got wrong; each
replayed from capture 20261224_105200, over whose 36 h the numbers left "unknown" are 111 of 17,660 damage now. The last tick
of every bleed comes with no buff update: read by its timer's end now, and the stale timer is no longer the next bleed's
first hit. A mechanical charge is one signature; a gift trap another player set off is named by its art (0xAC09 hue 2929,
0x54F7 hue 2227); the fins' spins by their splash, a dive's strike told by the voidfin's going under (3 s), the
soulcatcher's spell by the effect 0x023E it flies to the tile (1.9-2.5 s), the wintergrip's by its second action 6 (1.0-1.8
s), a greater air elemental's volley by its effect 0x3779 hue 2823. The marks are data: a scenario's `hit_marks`. Tests:
test_damage_review from `test_last_tick` on, on the packets of each moment.

## The run review (`harness/run_review.py`, the skill `run-review`; user 2026-12-15)

User: "how do I get you to use your own judgement to figure out the best ways to improve the runner? E.g. a human
looking at this would have said 'oh taking lots of damage for no reason is bad and likely to lead to death, in games
what we do is avoid AOE damage' and improved their play. Positioning, moving away from mechanics, managing aggro,
spotting incoming threats like a player dragging mobs to us... these are all things human players do." Then: "Yes a
principle justifies a change. Run the review after every run. I will read the playbook."

**The playbook** (`docs/PLAYBOOK.md`): the principles of how Logan plays a dungeon, numbered P1-P25 in seven groups
(damage you can see coming; aggro; where to stand; what comes from outside the fight; supplies and time; what we
don't know; what is beyond us), each from the user's words or, marked [genre], from how such games are played until
the user confirms it. A principle is reason enough to change the runner; captures set the numbers and prove the
result. A runner rule's comment and doc paragraph name its principle.

**After every hunt run** `task_wrap` starts `harness/run_review.py --task <id>` as its own process (when the store's
`run_review` switch is on: `python harness/run_review.py --enable` from the main checkout, `--status`, `--disable`):

1. **The pack**, into `logs/reviews/<task_id>/`: the damage review (above) and the play review
   (`harness/play_review.py`): a scorecard (damage on Logan an hour and its announced part, his lowest hits and each
   time under half, potions, vet channels, deaths), positioning (his distance to the awake monsters and to his pets,
   the seconds in front of the pets, an awake monster within `FRONT_R` 7 of him and he nearer to it than every pet,
   since 2026-12-19: before, one 10 off with the pets 12 off it was a "front", and inside a known reach), aggro (when a
   monster was on him and how that began),
   arrivals (what came from off screen already angry; other players and what they dragged), tempo (fighting, walking,
   looting, idle), each with its moments and, where the user played that level by hand in the last 7 days, his own
   numbers beside the runner's. `--moment HH:MM:SS` prints the seconds round a moment: how the reviewer watches it.
2. **The coach**: `omp -p` with the skill `run-review`, read-only, 20 minutes: it reads the run against the playbook
   and writes what a good player would have done differently: each finding with its time, the principle, what a
   player does there, the runner rule or scenario data to change and how to prove it, and its weight. A run with
   under 120 s in a dungeon is not reviewed.
3. **Where it goes**: `review.md` and `findings.json` in that directory, and the review as a `system` row in the Seer
   chat (Telegram with it). The Seer forwards it to the shift's session (docs/OVERSEER.md §5 step 6), which fixes the
   findings by its skill's section 4; the nightly review takes up the day's unfixed ones first after deaths.

The reviewer changes nothing: the orchestrator compares `git status` before and after and names any file that
changed. test_run_review (the hook and the post), test_play_review, test_damage_review.

**Before a level's first run: the read** (playbook P22; `python harness/sim/ability_audit.py --scenario S --level
L`): every creature there, each thing it can do (the wiki's specials, the scenario's, the emotes it has made in the
captures), and whether the simulator has it and which runner rule answers it. A row marked `unmodelled` or `no rule`
is settled before the run, not found in it.

## Test

Loot rights run (`python test_loop_hunt.py rights`, in process, ~1 s): `HuntLoop.loot` over a
`WorldRuntime` fed with the sim's packets. Four of our kills beside the spot, gold in each corpse
before any open: the blue one gets no packet at all, the refused open gets one `0x06` and no lift,
the lift answered `27 05` + back in the corpse + `0x1D` isn't counted, the fourth is looted; totals
kills 4 -> 2 (`lost_kills` 2), xp only from the two opened corpses, gold only the landed pile.

Pets run (`python test_loop_hunt.py pets`, in process, ~10 s; tamer clocks shortened): a scripted
server with our gravebug and phoenix beside us and an idle shade wolf W1 5 tiles off. The first
packet is "All Guard Me" byte for byte as Logan's Razor sent it; no skill or "All Kill" before the
pets engage W1; Discordance at W1 (alone in the fight), then once W2 joins against the phoenix the pair provoked,
W1 incited onto W2 with two cursors (`PROVOKE_FIRST` "pairs"), and no peace at the provoked W1; vet supplies for the
hurt gravebug and later for us; "All Guard
Me" after the kills; W3 hitting us gets "All Kill" only after 0.8 s, then Discordance and
Peacemaking; three kills (W2 never our target); no `0x72`, `0x05` or menu pick; every speech a
Razor-shaped pet command; the phoenix's ghost flag (`bf 0019`) is a leave reason, `go_back`
refuses with a `pet_down` juncture; release/transfer phrases refused.

`python test_loop_hunt.py [rights|pets|default|staff|fight|crawl|recall]` (a few minutes for all, private ports): a
simulated NPD behind the real proxy. A mongbat
that died to someone else (`0xDEAD` only) must never be touched; the first mongbat flies in and hits
hard (heal path), dies to Lightning, its gold is looted; two more come in swinging and trigger the
two-attacker rule; the runner rests outside with a Greater Heal and goes back in; the one the server
doesn't re-send (pruned, out of range) must never be targeted; the second kill ends the run outside.
Attack, cast, target, cancel and loot packets are compared byte-wise with the builders. The pack
holds the Heal / Greater Heal / Lightning reagents; the server answers the first Lightning with
502630 anyway, and Lightning must not go out again until the second visit. A second run wields
the prismatic staff (no skills sent, so below 80): no Lightning at all, no heal spell inside
while a potion is in the pack, the rest's heal cast puts the staff in the pack (as live), and
it is re-equipped with the stock lift + `0x13` on layer 2 before the runner goes back in. A third
run fights at `--fight-spot 5541 535`, 6 tiles SE of the exit spot, whose straight route crosses
the arrival tile: every attack goes out on the fight spot, both leaves walk back to the spot
before the exit step, and the episode rows hold the fight spot, the route length and
`--leave-at` + 0.004 per step. The default run's rows hold `fight_spot` = `spot`, 0 steps,
`--leave-at` as given.

A fourth run crawls (`--crawl`, `--no-map`: the floor comes from the store's walk
memory, seeded with the sim's rooms; steps into a wall are denied): a hall at the exit, a corridor
north to room R1 (a mongbat), a corridor west to room R2 (20+ route steps out) with a
troll in its corner that hits 15 every 0.8 s next to it. The server sends mobiles as they come
within 18 tiles. Checked: the runner patrols ≥ 4 waypoints through all five areas and fights in
more than one; R2 is entered only after the `crawl_zone` event opening zone 2 (floor 1); the troll is
fought once, the leave from R2 (≥ 20 route steps out, `--leave-at` raised) is a threat juncture,
runs back to the exit spot and steps out there (never the arrival tile); the troll's `fight` is
`fled` and the crawl avoids it: back inside it is never attacked or come within 2 tiles of; R1,
once its mongbat is dead, is left as depleted for another waypoint; the second mongbat (it comes
once we are back in) is killed, both looted, their `fight` events carry time and zone 1, and the
rows carry the `crawl` block (dungeon level 1, troll avoided, zone 2's leave). `python harness/test_crawl.py`
covers the geometry (coverage, areas and zones by route through a wall, the walk-memory floor),
the model's shrinkage and avoid rules, zone opening and closing, the waypoint choice and the
store prior.

A fifth run (`recall`) hunts by recall with the prismatic staff (`--enter-recall`/`--leave-recall`
with the sim's tome, `--fight-spot` 10 tiles from the golden gate, `--bank-gold 1`, `--pk-wait 2`):
it starts in town by the banker, recalls in by the tome row "Urukton Bluffs" (button 101), kills
and loots A; a red comes into view 15 tiles off (beyond the 12-tile rule): the tome is double-clicked within 1.5 s, the
recall at the fight spot is refused after the cast (501802, as RunUO), it runs to the arrival and
recalls home by the default row (100), finds the banker by a click label, says "bank", drags the
121 gold in, rests, waits out `--pk-wait`, recalls in. D attacks; when first hurt the server says
"Bastet is attacking you!" with nobody in view: it moves within 1 s, walking to the arrival first
(refused near the fight spot before), recalls home (nothing to bank), back in, kills and loots D,
recalls home ("done") and banks 23. Checked besides: no attack after either threat until home,
every recall knocks the staff into the pack and it is re-equipped after each arrival before the
first attack, the Stationary Penalty each recall brings is walked off before the first attack,
the `travel` (in / home, the refused one `restricted`), `bank` (amounts, box gold), `leave`
(`recall.refused`, `walked_first`) events, two urgent `threat` junctures, three visit rows.

In every run the arrival tile (5536,530) is a teleporter in the memory store and in the sim (as
live), and the sim applies the Stationary Penalty as live: the `0xFF` sub 8 byte for byte as in
capture 20261003_123614 (icon 277, f1 4620, f2 1, the timer = steps left), re-sent per step that
changes our tile, removed (sub 9) on the 5th; while it is on our damage is 1. It comes at login;
in the fight-spot run also when we first hurt the first mongbat (mid-fight), and after 14 s
without a step (live 300 s) with `--reposition-s 6`. Checked: no attack (`0x05`, a Lightning
cast, a target on a mob) goes out while it is on; the login one is gone before the first
attack; the mid-fight one is walked off before the next attack; the runner's clear took ≥ 6
steps and is counted in the rows; the exit tile is stepped on only from the spot when leaving
and the arrival tile never; standing still inside, the runner repositions (counted) and the
14 s penalty never comes inside.

## Live (2026-10-02, Hackworth, NPD, runs 1–11 under the overseer)

72 counted kills and ~980 gold in ~3 h 15 min. Leaving below `--leave-at`, the exit teleport, resting
outside and re-entering all worked; no deaths. Heal potions were drunk live (healing.py). Logs:
`logs/tasks/hunt-20261002-*.log` (local).

- **`--pull-range 3` idles** while bats sit 5–6 tiles from the exit tile; 8 engaged the room.
- **Non-target attackers are never fought.** `pick_target` filters every candidate, attackers
  included, by `--target-name` (`wanted()`); a wounded harpy and giant rats on the exit tile took
  ~45 hits in 10–15 s per visit while the runner waited for a mongbat. `status.attackers` stayed
  empty for them too. Workaround: `--target-name ''` (any monster the attack guard allows).
  Fix needed: attackers should bypass the name filter.
- **Heal isn't always in the spellbook.** healing.py picks Heal for small losses; Hackworth's book
  lacks it ("You do not have that spell!"). Workaround `--gheal-min-missing 1`. Fix needed: choose
  only spells the book holds.
- **A speech hold sends nothing, even mid-fight**: no heals and no swings. Hits fell 99 → 48 until
  the survival leave overrode the hold. (The hunt has had no speech hold since 2026-10-15; see Guards.)
- **The rest ends at the mana reserve.** With the default 22 it re-entered with ~24 mana, cast it
  away and bounced out in 25 s. `--mana-reserve 70` made visits last.
- **The arrival tile (5536,530) is also an exit teleporter.** Walking back from a corpse over it
  put the runner outside, and it aborted "back to the spot: no route" (it plans inside only).
- **Counted kills overstate income in a crowded room.** Tamers' pets take killing blows (loot is
  theirs), so 30–100 % of a run's kills were empty or had no corpse.
- Logged heal deltas often read +1 ("greater heal: 46 -> 47"): the hits are read before the heal
  lands.
- Many casts are ruined by hits (cliloc 500641) or spell recovery (502644). Mongbats inflict
  "Diseased" (damage every 5 s).

## Live (2026-10-03, NPD; the pin cases with Shackleworth)

- **No reagents, no spellstone** (Hackworth's spellstone stayed on his corpse; docs/NOTES.md):
  the runner cast without checking reagents, so every cast would have been refused with "More
  reagents are needed for this spell." and retried each tick, resting outside too (from the
  code; not run live that way). Fixed: it casts only what `combat.can_cast` pays for, and a
  502630 blocks the spell for the visit.
- **Pinned on an unreachable target:** with `--pull-range` above 10 it engaged a colossal frog
  at 12 tiles and did nothing for 2.5 min while a mongbat hit us (our own swings killed it:
  the server turned them on the mongbat). Then, with `--pull-range 10`, a wounded harpy at 10
  tiles answered every Lightning with "Target cannot be seen." for over a minute. Fixed by the
  pin rule, the pull-range cap and the live attacker signals above.

## Not yet

- The spell range (10) and the corpse wait (4 s) are [INFERENCE].
