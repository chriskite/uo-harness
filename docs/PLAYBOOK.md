# The playbook: how Logan plays a dungeon

**Status: reviewed by the user (2026-12-15); P15, P23, P24, P27 remain `[genre]`.** Each principle says where it comes from:
**[user]** with the user's words, or **[genre]**: what players of games like this do, written from general knowledge
and not yet confirmed for Outlands. The user's corrections replace the text; a corrected line loses its [genre] tag.

**What it is for** (user 2026-12-15: "how do I get you to use your own judgement ... to where you think about the game
more like a human to play better"; "Yes a principle justifies a change"):

- A principle here is reason enough to change the runner. Nobody has to report the case first, and no capture has to
  show it first. Captures set the numbers (a radius, a delay, a reach) and prove the result (the same seeds before and
  after in the simulator, then the next live run's review).
- The review after every run (docs/HUNT_LOOP.md "The run review") reads the run against these principles and names
  the one each finding breaks. A runner rule's comment and its doc paragraph name its principle (P7, P12).
- **P0 comes first: it is the measure every other principle serves.** When two other principles pull apart, the
  earlier section wins: staying alive, then keeping the pets fighting, then killing fast, then the gold. A death is
  the largest efficiency loss there is (the ghost run, the corpse run, the gear), so the safety principles stay; a
  caution that costs gold an hour and saves no death breaks P0.

## 0. Efficiency

- **P0. Efficiency is #1.** Gold (or XP, on an XP farm) per hour is what a shift is judged by. Every second not
  killing, looting or walking to the next kill is a cost:
  - **Reduce delays**: no pause, settle, wait or re-check that the server or the fight doesn't need.
  - **Kill faster**: the pets on the target at once, songs up before the fight, no idle pets.
  - **Move fast**: run, take the direct route, don't stop-and-start a patrol, don't hesitate at monsters the team
    handles.
  - **Kill the highest-reward monsters the team handles reliably**: rank targets by value an hour, skip the ones that
    pay little for their time, and box off only what kills Logan whatever he does (P25).
  - **Reduce downtime**: short drop-offs, no avoidable trips home, and no time at home between runs, including the
    Seer's and the agents' own: a run starts as soon as the last one ends; a fix ships fast, and a held farm resumes
    the moment it is safe.

  [user 2026-12-16: "Efficiency is #1. Reduce delays, optimize gold per hour, kill mobs faster, move fast, kill the
  highest reward mobs we can handle reliably, reduce downtime (including Seer/agent actions that keep us stuck at
  home between runs)"]

## Who Logan is

A tamer and a bard. Two pets do the killing and take the hits. Logan heals them with vet supplies, weakens or stills
monsters with his songs, loots, and carries the gold home. He has about 100 hits and the dungeons' monsters hit for
20-50: three or four hits he didn't need to take are a death. A pet's death costs seconds ("pets dying is not a big
deal, they ressurect quickly with vet supplies", user 2026-12-15); Logan's ends the shift ("a shift effectively ends
when Logan dies", user 2026-12-13). So every choice below trades the pets' comfort for Logan's distance, never the
other way round.

## A. Damage you can see coming

- **P1. Don't stand in it.** Marked ground, a field, a monster winding up (an emote, a cast, things flying to the tiles
  round you): leave first, find out what it was afterwards. This holds for a mechanic nobody has seen before: ground
  that changes under you and a monster by you announcing something are warnings whatever they turn out to be. [user:
  "learning not to stand in fire" 2026-10-14; "Standing in the clearwater group's exploding bubbles is no good"
  2026-10-28; "Logan is still standing directly in ocean bedrock spray"; "The runner lets Logan stand in many AOE
  mechanics and take damage unnecessarily" 2026-12-15]
- **P2. Know every monster's reach and stand outside it.** Its swing, its area hit, its spell. The reach is the
  farthest it has ever hit one of us plus a tile, not the first distance someone saw. A hit from beyond what we
  believed means the belief is wrong: widen it now, in the run, and in the data after. [user: "we should treat all
  these 'area hitters' the same and avoid standing in their range" 2026-10-28; "stay out of their aggro range"
  2026-10-21]
- **P3. Don't linger in reach to vet, bard, or loot.** Vet supplies and barding songs do not root Logan: keep moving
  out of danger while a vet channel runs, stay within `--vet-range` (5 tiles) when safe, and step into danger right
  as the heal lands only when a pet genuinely needs it (down ~25 %+ health, around < 75 %) and can't be reached from
  outside; step out immediately after (or loot once clear). [user: "you can walk up to the injured pet right as a
  vet supply tick is about to land, you don't have to hang out next to a reanimated demon very long" 2026-10-26; "Vet
  supplies and songs do not root Logan", Q5 2026-12-15]
- **P4. Running damage is damage.** A bleed, a disease, a poison keeps taking hits after the hit: cure it, drink
  through it, and don't take the next hit while it runs. [user: "the runner seems not to use cure potions when Logan
  is poisoned" 2026-10-26]

## B. Aggro: whom the monsters are hitting

- **P5. The pets take the hits.** Keep the pets between Logan and the monsters, send them in first, and never be the
  first thing a monster sees. [user: "I keep the pets between me and mobs so mobs aggro on the pets"; "stay out of
  their aggro range and patrol the pets into them" 2026-10-21]
- **P6. Don't go near other monsters while the pets are busy.** A walk to loot, to heal or to a better tile that
  crosses an idle monster's sight is a second fight Logan starts alone. [user: "I don't walk over to other mobs while
  our pets are fighting (i.e. I avoid being sighted by hostiles)" 2026-10-26]
- **P7. A monster on Logan goes back onto the pets, at once.** Put the pets on it (`All Kill`), kite away from it
  (getting behind a wall if it is ranged), and move so the pets stand between; if Logan still risks dying, call
  `All Follow Me` and run away to a safe area. Don't stand still dying on an earlier level when walking through to a
  target level, and don't leave the whole level just because Logan caught aggro unless the fight cannot be recovered.
  [user: "We need to just 'all kill' if the mob is already aggro'd on something else" 2026-10-17; Q4 2026-12-15]
- **P8. Stand at vet range (~5 tiles) out of AOE.** A monster's area hit lands round the pet it fights: stand within
  `--vet-range` (5 tiles) on the side away from the monster so vet supplies reach without stepping into its AOE or
  swing, and don't worry about rushing into range until a pet has lost ~25 % of its health. [user Q5, Q7 2026-12-15;
  the runner's vet tile and target-area rules already aim at this]
- **P9. One fight at a time, of a size the team wins.** Pull what the pets can kill; don't wake a second group
  mid-fight. When extra mobs join anyway, fight on if the pets can handle them; if they are being overwhelmed, fall
  back to a safe area (cleared ground toward the way out) rather than deeper. [user: "It's fine for our pets to fight
  2 purgers and a bound soul, they can handle it"; Q2 2026-12-15] Pets dying to hard monsters is routine: a dead pet
  comes back to Logan by itself, so say nothing at its death ('All Follow Me' would call the live pets off their fight
  and bring it over to him); keep channeling vet supplies so the ghost is raised as it arrives, then 'All Guard Me'
  (or 'All Kill' at a chosen monster). The live pets keep cycling back into the fight while the dead ones come to
  him; don't walk into the fight's reach for a channel's finish. [user 2026-12-20: "When a pet dies it already
  returns to its owner so there is no need for 'All Follow Me' ... especially since that will bring a still-fighting
  pet and the mob(s) on it over to us dangerously"; this replaces the [genre] "pull back with them, raise and heal
  them out of its reach"] A monster on Logan when he has to leave: the pets on guard take it before he walks out; it
  follows at his pace. [user 2026-12-20]

## C. Where to stand

- **P10. Use the walls.** A caster must see you to begin a spell, and a spell begun lands though you step away, so the
  walk that crosses its sight is the hit. Stand where the monster being fought can't see Logan and the pets can be
  reached. Floors above and below count as walls. [user 2026-10-26, docs/NOTES.md "How the user plays the casters and
  purgers"; "it doesn't understand the z-levels put the creatures out of sight above it" 2026-10-17]
- **P11. Not where things appear.** Don't stand on a spawn spot, in the doorway everything walks through, or where a
  respawn would see you first; keep moving around so Logan stays out of respawn sight rather than sitting still on one
  tile. [user: "I move to spots where if a mob respawns ... I won't be standing in its sight" 2026-10-26; Q7
  2026-12-15]
- **P12. Keep a way out.** Know the nearest gate and the way to it, don't fight with the way out on the monsters'
  side, and with a load aboard work back toward the gate rather than away. A room entered with no way out but the
  door is a room to leave. [user: "Logan went into the Maus mini boss room and stood there while the custodian was
  killing him"; the crawl's reach rule, 2026-12-14]

## D. What comes from outside the fight

- **P13. Reds: gone on sight; criminals and oranges: only if they attack.** A red player, or a known killer of ours, in
  view or tracked near: leave by the fastest way and count it in the level's risk. Grays (criminals) and oranges
  (guild-war) are left alone unless they attack us. [user: "Do we flee known PKs on sight? If not we should"; "I don't
  think we need to escape from a gray player. Only reds."; Q6 2026-12-15]
- **P14. A player running at you with monsters behind is bringing them to you.** Get off their line before they
  arrive and avoid taking their pack; if the pack does get onto you, fight on if the pets can handle them, or fall
  back to a safe area if overwhelmed (P9). [user Q3 2026-12-15]
- **P15. A monster that arrives already angry is a new pull.** Whoever sent it, it is in the fight now: the pets on
  it before it reaches Logan (P7), or back off if the fight is already full (P9). [genre]
- **P16. Other players' fights are theirs, except passing through.** Don't take their kills or stand in what their
  monsters throw, though walking past or through another player's engaged monster is fine as long as it won't AOE
  Logan. [user 2026-12-15; the loot-rights rule covers the kills] Event zones scored by kills (Winterlands) are the
  exception: only allies' (green) fights are theirs, every other player's monster is fair game. [user 2026-12-18]
  There an ally who joins a fight Logan started doesn't take it over: he finishes it, and never starts on one an ally
  had first. [user 2026-12-25]

- **P27. Don't walk straight back into what just drove you off.** Once a threat has made us break off (a ship's
  cannons, a mechanic, a pull), the plan that led into it is not picked up again until the threat is out of its
  reach, not merely out of the radius that triggered the retreat, and the second time the same plan is broken off
  the plan is dropped. Fishing 2026-12-31: four dodges in 35 s on one leg to a Fishing Spot. [genre]

## E. Supplies and time

- **P17. Heal early and on the move.** A potion needs no stop, vet supplies work while fleeing, songs go up before
  the fight, not in it. [user: "'Potion stop'? You don't have to stop to drink potions." 2026-12-14; "We absolutely
  must vet while fleeing" 2026-10-17; "I forgot to buff us with our bard songs" 2026-10-13]
- **P18. Leave for what can't be mended in place, not for what can.** [user: "leave less and heal in place"
  2026-10-13]
- **P19. Don't wait for nothing.** No standing to top up a pet that is missing a few hits, no waiting on a monster
  that can't see us, no idling with nothing in view. Time not fighting, walking to a fight or looting is lost. [user:
  "waiting to heal before moving on when a pet is just missing a few HP"; "waiting for <mob> to come on when the mob
  can't see Logan through walls"]
- **P20. Songs are for what the pets are fighting, in sight.** Weaken the one being killed, still the one that would
  be too many, and never spend a song on something Logan can't see. [user: "A lot of times it tries to bard a mob that
  cannot be seen and fails" 2026-10-17]
- **P21. Pull the nearest isolated one first.** Of several targets, take or pull whichever is closest or easiest to
  engage without pulling other monsters. [user Q1 2026-12-15]

## F. What we don't know

- **P22. Read before entering.** For a new level: every creature there, what each can do, and what Logan does about
  it. An ability with no answer is found before the run, not in it (`harness/sim/ability_audit.py`).
- **P23. A stranger is dangerous until seen otherwise.** A monster type never fought has a ranged attack and an area
  hit as far as Logan's standing goes, until the captures say what it has. The first fights are from the farthest
  tile that still heals the pets. [genre]
- **P24. Hurt and don't know why: move, then find out.** Unexplained damage on a tile is a reason to leave the tile.
  The run review explains it afterwards. [genre]

## G. Beyond us

- **P25. Some things are not ours to fight.** What the user has ruled out stays out, and a room or creature the
  reviews show killing Logan whatever he does is boxed off (`--crawl-avoid`) until someone finds the way. [user:
  "handling pontiffs is beyond what the runner will be capable of, it should just avoid them"]
- **P26. Both pets down: vet on the move, re-guard on raise, peace threats on Logan.** If both pets die, channel vet
  supplies while stepping away from danger (and prioritize peacemaking any monster aggro'd on Logan); as soon as the
  pets come back alive, send `All Guard Me` and keep channeling vets to keep them up. [user Q8 2026-12-15]
