# The playbook: how Logan plays a dungeon

**Status: a draft by the agent for the user's correction (2026-12-15).** Each principle says where it comes from:
**[user]** with the user's words, or **[genre]**: what players of games like this do, written from general knowledge
and not yet confirmed for Outlands. The user's corrections replace the text; a corrected line loses its [genre] tag.

**What it is for** (user 2026-12-15: "how do I get you to use your own judgement ... to where you think about the game
more like a human to play better"; "Yes a principle justifies a change"):

- A principle here is reason enough to change the runner. Nobody has to report the case first, and no capture has to
  show it first. Captures set the numbers (a radius, a delay, a reach) and prove the result (the same seeds before and
  after in the simulator, then the next live run's review).
- The review after every run (docs/HUNT_LOOP.md "The run review") reads the run against these principles and names
  the one each finding breaks. A runner rule's comment and its doc paragraph name its principle (P7, P12).
- When two principles pull apart, the earlier section wins: staying alive, then keeping the pets fighting, then
  killing fast, then the gold.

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
  out of danger while a vet channel runs, step into range only right as the heal lands (or to loot once clear), and
  step out immediately after. [user: "you can walk up to the injured pet right as a vet supply tick is about to land,
  you don't have to hang out next to a reanimated demon very long" 2026-10-26; "Vet supplies and songs do not root
  Logan" 2026-12-15]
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
- **P7. A monster on Logan goes back onto the pets, at once.** Put the pets on it (`All Kill` / `All Guard Me`) and
  move so they stand between while kiting out of its swing. Don't stand still dying on an earlier level when walking
  through to a target level, and don't leave the whole level just because Logan caught aggro: shed it onto the pets
  or fall back toward cleared ground, leaving through a gate only if the fight truly can't be reset or recovered.
  [user: "We need to just 'all kill' if the mob is already aggro'd on something else" 2026-10-17; user 2026-12-15:
  keep moving through transit levels and don't abandon the whole level just for aggro]
- **P8. Don't share the pet's hits.** A monster's area hit lands round the pet it fights: heal from range, on the
  side away from the monster, not beside the pet. [genre; the runner's vet tile and target-area rules already aim at
  this]
- **P9. One fight at a time, of a size the team wins.** Pull what the pets can kill; don't wake a second group
  mid-fight; when one joins anyway, fall back toward where you came from rather than deeper. [user: "It's fine for our
  pets to fight 2 purgers and a bound soul, they can handle it"; "we should be able to handle everything on Maus 3
  with enough care"]

## C. Where to stand

- **P10. Use the walls.** A caster must see you to begin a spell, and a spell begun lands though you step away, so the
  walk that crosses its sight is the hit. Stand where the monster being fought can't see Logan and the pets can be
  reached. Floors above and below count as walls. [user 2026-10-26, docs/NOTES.md "How the user plays the casters and
  purgers"; "it doesn't understand the z-levels put the creatures out of sight above it" 2026-10-17]
- **P11. Not where things appear.** Don't stand on a spawn spot, in the doorway everything walks through, or where a
  respawn would see you first. [user: "I move to spots where if a mob respawns ... I won't be standing in its sight"
  2026-10-26]
- **P12. Keep a way out.** Know the nearest gate and the way to it, don't fight with the way out on the monsters'
  side, and with a load aboard work back toward the gate rather than away. A room entered with no way out but the
  door is a room to leave. [user: "Logan went into the Maus mini boss room and stood there while the custodian was
  killing him"; the crawl's reach rule, 2026-12-14]

## D. What comes from outside the fight

- **P13. Reds: gone on sight.** A red player, or a known killer of ours, in view or tracked near: leave, by the
  fastest way, and count it in the level's risk. Grays are left alone. [user: "Do we flee known PKs on sight? If not
  we should"; "I don't think we need to escape from a gray player. Only reds."; "count red escapes as part of the
  risk" 2026-10-17]
- **P14. A player running at you with monsters behind is bringing them to you.** Get off their line before they
  arrive, don't let their pack become yours, and if it does treat it as a pull over the team's size (P9). [user
  2026-12-15: "spotting incoming threats like a player dragging mobs to us"]
- **P15. A monster that arrives already angry is a new pull.** Whoever sent it, it is in the fight now: the pets on
  it before it reaches Logan (P7), or back off if the fight is already full (P9). [genre]
- **P16. Other players' fights are theirs, except passing through.** Don't take their kills or stand in what their
  monsters throw, though walking past or through another player's engaged monster is fine as long as it won't AOE
  Logan. [user 2026-12-15; the loot-rights rule covers the kills]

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
- **P21. The dangerous one first.** Of several awake, the pets go to the one that hurts Logan most from where it
  stands (the caster, the one with the area hit), not the nearest. [genre]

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

## Questions for the user

Where the draft guesses, or where two readings are possible:

1. P21, kill order: when a caster and a melee monster are both awake, which do you put the pets on first, and do you
   ever switch targets mid-fight?
2. P9, a second group joining: do you fall back and fight on, still one of them with Peacemaking, or leave?
3. P14, a dragged pack: do you step aside and carry on, or leave the level when it happens?
4. P7, shedding a monster on Logan: how do you break aggro when "All Kill" isn't enough — running back through the
   pets, breaking line of sight, or kiting to a cleared room?
5. P3, stepping into a monster's reach right as a vet channel finishes: when is the pet worth that step in, and when
   do you let it die?
6. P13: does a criminal (gray-flagged attacker) or an orange (guild-war) player get the red treatment?
7. Is there a distance from the fight you like to stand at when nothing forces another, and do you keep moving or
   stand still between heals?
8. Anything you do by habit that no section covers.
