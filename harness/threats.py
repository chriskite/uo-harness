"""Threat assessment over one proxy state-port response (pure, no I/O).

    assess(state, *, recall_s, margin_s, now=None, params=Params(),
           hits_history=(), first_seen=None) -> Assessment
    Watch(params).update(state, *, recall_s, margin_s, now=None) -> Assessment
        (the same, keeping the self-hits history and first sightings
        between calls)

`state` is a state-port response: `movement.pos`, `world.self`,
`world.mobiles`, `world.items`, `world.labels`, `events` (envelopes
`{seq, t, origin, data: {ev, ...}}`; bare `{ev, ...}` dicts work too).

Notoriety (byte from S2C 0x20, stored raw by harness/world/runtime.py
_h_update_player; the self copy also from 0x22): ClassicUO
Game/Data/NotorietyFlag.cs:9-16 and its hue/HTML-colour switch at :21-60:

    0 unknown     1 innocent (blue)   2 ally (green)     3 gray (attackable)
    4 criminal (gray)   5 enemy (orange)   6 murderer (red)
    7 invulnerable (yellow: vendors, bankers, guards)

Kinds: `red` (6), `grey` (3, 4), `orange` (5), `blue` (1, 2), `npc`,
`monster` (any non-human body: animals too), `ghost`, `unknown` (0 or none).

Yellow bar (flags bit 0x08, ClassicUO Flags.YellowBar; ServUO GetPacketFlags sets it for Blessed or
YellowHealthbar, and Outlands' 0x16/0x17 health-bar entry type 2 came on with it on every such mobile): a
mobile that isn't a player and carries it outside war mode is `npc`, never a monster: nothing hurts it, so
it is scenery to the runner (no target, hold, front, step-in, duck, pull-budget weight or danger zone; they
all go through combat.attackable). Live 2026-12-16, Inferno level 1 by its gateway (7588, 2100): 'a
questionably trained explosive pack llama' (0x08) and two 'a highly trained demolition ox' (0x09, frozen too),
gray (3), held the walk in for minutes over 4 runs and 9 step-ins and never acted; across 13 captures the 12
yellow-bar mobiles (those three, 'Lord Woofington III', town soldiers and envoys) never went into war mode
(docs/NOTES.md "Inferno: the yellow-bar pack animals by level 1's gateway").

Player vs NPC (heuristic where marked). Evidence, strongest first:
  - notoriety 7 -> npc. Across the 27 captures, all 47 notoriety-7 mobiles
    were human-bodied "Name the <title>" vendors, bankers or guards.
  - body: ClassicUO Mobile.IsHuman (GameObjects/Mobile.cs:153-166) lists the
    human bodies (0x190-0x193, 0xB7-0xBA, 0x25D-0x260, ...). Anything else
    is a creature (`monster`) unless the flag below says player.
  - [HEURISTIC] mobile flags bit 0x20. ClassicUO calls it `Movable`
    (Game/Data/EntityFlags.cs:17). Of the 96 mobiles seen in 0x20 packets
    across the 27 captures, it was set on all 9 players (flags 0x20/0x22/0x60)
    and on none of the 87 NPCs or creatures. So a set bit counts as "player",
    which also catches a polymorphed player with a non-human body.
  - [HEURISTIC] label (S2C 0x1C type 6, `world.labels`): a "(Young)" suffix
    means player. "Name the <title>" ("Len the banker", "Riane the battle
    trainer", notoriety 3) means npc when the 0x20 bit is clear. "a ..." or
    "an ..." means creature.
  - A human body with no other evidence is taken as a player: the
    conservative reading.
  - Label grace (Params.label_grace_s, 1 s): the click label lags the first
    0x20 by ~60 ms (the client asks with 0x09/0x98 on sight). In that gap a
    gray battle trainer (notoriety 3, war mode while sparring) reads as a
    hostile grey player: juncture 44, 2026-10-01, docs/NOTES.md. So a hostile
    assumed player with no label gets `watch` until it has been in view
    label_grace_s (first sighting from `first_seen`, which Watch keeps). Then
    the conservative reading applies. Plain assess() calls without
    first_seen get no grace.

Ghost bodies: ClassicUO Mobile.IsDead (Mobile.cs:132-140): 0x192, 0x193,
0x25F, 0x260, 0x2B6, 0x2B7. Ghosts can't harm us, so they are ignored.
Mounted: the mobile has an item on layer 0x19 (Layers.cs:32; captured mounts
0x3E9F and 0x3EA6).

Movement and ETA (all in Params):
  run_s_per_tile      0.2  ClassicUO STEP_DELAY_RUN 200 ms (MovementSpeed.cs:11)
  mounted_s_per_tile  0.1  STEP_DELAY_MOUNT_RUN 100 ms (MovementSpeed.cs:9)
  monster_s_per_tile  0.4  [INFERENCE] the on-foot walk delay
                           (STEP_DELAY_WALK, :12). Creature speed on Outlands
                           is unsourced.
  player_strike_range 12   [INFERENCE] the RunUO pre-ML spell range. Archers
                           are similar. The Outlands value is unsourced.
  monster_strike_range 1   melee. Ranged creatures: see Reach below.
  eta_s = max(0, distance - strike_range) * s_per_tile. The Chebyshev tile
  distance is the UO move metric, since a diagonal step costs one step.
  Running is assumed: the world model drops the 0x77 run bit.

Reach (Threat.reach, creature_reach; 2026-10-03): the tiles from which a
creature can damage us. Melee: monster_strike_range. Ranged or caster
creatures: CREATURE_SPELL_RANGE, 12 tiles (user decision 2026-10-03: "spell
range is 12 tiles"), raised (never lowered) to the farthest distance a hit from
that body was recorded at (Params.body_reach, learned from `monster_hit` job
events by travel_guard.learned_params). Ranged bodies: RANGED_BODIES (the
gazer, body 22: live 2026-10-03 it hit us 4 s after a melee-sized walk-away
left us 11-12 tiles from it) plus every body that hit us with no creature
adjacent. BODY_REACH seeds body_reach with what the wiki and a live hit say a
body reaches beyond a swing (the antlion's Dig). Reach doesn't change the flee
radius or the action below; the lumber runner uses it for how far to walk away
and which trees to leave alone.

Flee radius: flee_radius = strike_range + floor((recall_s + margin_s) /
s_per_tile). A hostile mobile inside it, i.e. with eta_s <= recall_s +
margin_s, gets action `flee`. For example, recall 4 s + margin 1 s against a
red on foot gives 12 + 25 = 37 tiles. That is beyond the ~18-tile update range
([INFERENCE]; docs/LUMBER_LOOP.md §11), so any visible red means flee.

Hostile means kind red/grey/orange (Params.hostile_kinds), or a monster judged
aggressive. [INFERENCE] Creature notoriety doesn't show aggression: captured
blood apes were 1 (innocent), sheep and zombies were both 3. So aggression
comes, in order, from (_aggressive):
  1. swinging at us (S2C 0x2F with us as defender within damage_window_s, in
     world.swings or a `swing` event), or casting at us (a spell on us within
     the window whose moving effect came from it, "Spells on us"): aggressive,
     whatever else holds
  2. a pet (Mobile.pet: the server's "(tame)" / "(bonded)" / "(summoned)" line
     under its click label): aggressive only with notoriety 6
     (`aggressive_notoriety`; a pet's notoriety is its owner's [INFERENCE:
     RunUO]), else not, war mode and body notwithstanding. Notoriety 2 (green,
     ALLY_NOTORIETY) on a creature is the same: only a guildmate's or ally's pet
     shows it, and it comes in the mobile's first packet, ~70 ms before the pet
     line (live 2026-11-10 20:27:40/55, mining-20261110-202729-c70e: the bonded
     war-mode pets Cutie and GoodDream at the DTF guild-house landing, escaped
     from twice in that gap, 45 steps out of the house each time)
  3. war-mode flag 0x40 (EntityFlags.cs:18), unless the body is in
     `passive_bodies` or the label in `passive_names`
  4. `passive_bodies`/`passive_names`, then `aggressive_bodies`, notoriety 6,
     then `monster_default_aggressive`. A passive name beats an aggressive body: bodies are
     shared (body 400 is the brigands' and a quarry miner's, 2026-10-19), the label isn't.
The default is False (2026-09-30): a creature that goes for you enters war
mode. In the NPD capture 20260930_110946, 10 of 15 mongbats (the ones that
fought) showed 0x40, while sheep, giant rats, hinds, an eagle, a great hart,
zombies and a harpy never did and never attacked. Treating every unknown
creature as dangerous stopped lumber trips for a wandering goat and a walrus.
The HP-damage guard still catches anything the flag misses.

Pets and war-mode passive bodies (2026-10-03, session 20261003_111419 on
Shelter Island): a guarded goto avoided 'a phoenix' (body 832) and 'a
gravebug' (387), stacked one tile from the player Lord Arlabunakti, both
notoriety 1, flags 0x40 from their first 0x20, each announced "(bonded)"; and
two sheep (body 207, passive) whose 0x20 turned 0x40 while 'Billiam Gatherer
(Young)' (flags 0x60, war mode) stood next to them, killing them [INFERENCE:
both became "a sheep corpse" within 31 s and 17 s]. War mode was the only
aggression evidence for all four (no learned bodies yet, notoriety 1 and 3),
none came for us, and the sheep made a 44-step walk 142. The pet line is a
steady signal: the memory store holds 681 "(bonded)", 573 "(tame)" and 116
"(summoned)" lines, always type 0, hue 946.

Swings seen live: every one of the 2172 0x2F swings in the memory store
(sessions 20260929-20261003) is our own; Outlands has never sent one with us as
the defender, nor any 0x0B damage packet (damage shows as "-N" overhead text).
So rule 1 and the swing paths below fire only on servers that send them (and
in the test sims); live, the hits trend is the damage signal.

Fighting someone else (2026-10-01, knowledge #89): a creature whose only
aggression evidence is war mode is `watch`, not `flee`, while it is busy with
another mobile. That takes all of: its latest S2C 0x2F swing in `world.swings`
({attacker_hex: {defender, t}}, the world model's latest swing per attacker)
is at someone other than us and no older than damage_window_s; no `swing`
event in the window has it swinging at us; and it is not within its strike
range of us (eta_s > 0). Live, the lumber runner stopped for 'a great hart'
and 'an eagle' in war mode 8 tiles away that were fighting other players and
never touched Hackworth. A creature swinging at us, a stale fight, or one in
striking range keeps the flee path, and damage to us is under_attack as
before. Captures older than world.swings have no such key: read as no swings.

Other actions:
  - a known PK (Params.known_pks: his name or serial; harness/known_pks.py, user
    2026-10-10) in view: `flee` at any distance and hostile, whatever his notoriety,
    unless the server shows him green (an ally).
  - non-hostile players (blue) within watch_radius: `watch`. They could be
    thieves; harness/ledger.py catches actual theft.
  - any player that isn't hostile or an ally (notoriety 2, green: our guild or alliance; user 2026-10-09)
    within Params.steal_guard tiles (0 = off, the
    default; the lumber runner sets 2 while harvesting): `thief`. Thieves look blue
    until the steal turns them grey (live 2026-10-03, docs/NOTES.md "A pickpocket,
    not an attack"; user 2026-10-04), the steal needs 1 tile, and nobody else has a
    reason to stand on top of a lumberjack (docs/research/THREATS.md §7 T3). The
    caller decides the response (loop_lumber: step away, recall if they close again).
    Hostile players keep their flee/watch action.
  - npcs, ghosts, passive creatures: `ignore`
  - mobiles farther than max_range (32): `ignore`. Kept for captures from
    before the world model pruned mobiles beyond 24 tiles (2026-10-01); a
    replay of capture 20260928_164548 with the old model ended with 28
    mobiles held 35-74 tiles away.

under_attack: any of
  - self hits dropped by >= damage_threshold within damage_window_s
    (hits_history samples plus the current value)
  - an S2C 0x0B `damage` event on self within the window
  - a 0x2F `swing` event with self as defender within the window
  - a spell landing on us within the window (spell_on_us, "Spells on us" below)
Assessment.action is `flee` if any threat says flee, or if under_attack and
Params.flee_on_attack. Watch.acknowledge() marks the damage so far as dealt with
(the lumber runner walked away from it, or set off its own trapped pouch): from
then on only new drops, damage, swings and spells count.

Spells on us (spell_on_us; live 2026-10-03, witcher_280, session
20261003_213125): a gazer larva (body 778, war mode, 10 tiles) cast at
Hackworth at 22:17:32.136. Magic Reflection took it, so no hit points were lost:
the only signs were an S2C 0xC0 fixed effect 0x37B9 on us, the reflected
lightning (0xC0 type 1) on the larva and the System line "Magic reflect
removed.". Its next spell hit at 22:17:35.869 (effect 0x374A on us, "Spell siphon
active.", the "-14" 0.5 s later). Across the 2026-09-30..10-03 captures, every
0xC0 on us that our own cast didn't make came with an attack: lightning (type 1)
on us, fixed effects 0x37B9 (reflect, absorb or parry), 0x374A, 0x3779, 0x3709
(flame strike), 0x36BD (explosion), 0x5683 (a hamstring special), and moving
effects (type 0) at us from the attacker (arrows 0xF42, a fireball 0x36D4). Our
own casts make graphic 0 (the cast start), 0x375A (Magic Reflection up), 0x3735
(a fizzle); heals, cures and buffs are 0x376A, 0x373A, 0x375A (RunUO's
graphics; 0x376A is also Paralyze). Those are BENIGN_EFFECTS and never count, and so
is 0x37BE (hue 0x8A0): the Harvest aspect's proc on us with "Harvest double yield/loot
triggered." (live 2026-10-04 22:05:37, session 20261004_220218, Outland Dan at
Horseshoe Bay with nothing in view; counted as a spell, it sent the trip home).
So a spell on us is: a lightning effect on us, a fixed effect on us with a graphic
outside BENIGN_EFFECTS, a moving effect at us (its source is the caster), or one
of the server's SPELL_TEXTS ("Magic reflect removed.", "You absorb their
spell.", "Spell siphon active.", all System lines, all captured with such an
effect). Sounds (0x54) aren't used: they carry a position, not a target. The
"Spell Siphon" debuff (icon 167) arrives with the "Spell siphon active." line,
no earlier, and the server resends buffs on login, so the line stands for it. A
caster named by its moving effect counts as swinging at us (aggression "casting
at us"); an unnamed one is found like a ranged hit (hit_attackers).

Who hit us (hit_attackers): Outlands names no attacker (no 0x2F at us, no
0x0B), so on damage (or a spell on us) the attackers are inferred from the
creatures in view: the ones swinging or casting at us, else those in melee
range, else (nothing adjacent: the hit came from afar, so it was ranged) those
within their reach, at least CREATURE_SPELL_RANGE. Candidates are hostile
creatures and creatures of unknown aggression (`default`); pets and passive
bodies/names never are. From afar, an unknown-aggression creature is blamed only
when no hostile one is within reach: juncture 222 (witcher_280) said "2
creatures attacking" for the war-mode larva at 10 tiles plus a calm cougar at 8
that never moved at us. A non-hostile creature's reason names its aggression
("passive creature (default)"), so the threat list shows which ones could be blamed.
With no candidate in view, a creature that left the view within UNSEEN_HIT_S
(pruned for range or deleted by the server), last seen within the view range +
UNSEEN_SLACK of us, is one (unseen_attackers, at its last tile): live 2026-10-08
(witcher_86, session events 10:55:58-10:56:00) a gargoyle's cast animation came
0.3 s before the world model pruned it at the 18-tile view edge, and its
Flamestrike (0xC0 0x3709 on us, sound 0x208, -27) landed 1.1 s later.
"""
from __future__ import annotations

import math
import re
import time
from dataclasses import asdict, dataclass, field

from world.state import GHOST_BODIES, LAST_SEEN_S  # ClassicUO Mobile.IsDead; how long world last_seen keeps one

NOTORIETY = {0: "unknown", 1: "innocent", 2: "ally", 3: "gray", 4: "criminal",
             5: "enemy", 6: "murderer", 7: "invulnerable"}
KIND_BY_NOTORIETY = {1: "blue", 2: "blue", 3: "grey", 4: "grey", 5: "orange",
                     6: "red", 7: "npc"}

# ClassicUO Mobile.IsHuman (GameObjects/Mobile.cs:153-166)
HUMAN_BODIES = frozenset([*range(0x190, 0x194), *range(0xB7, 0xBB),
                          *range(0x25D, 0x261), 0x29A, 0x29B, 0x2B6, 0x2B7,
                          0x3DB, 0x3DF, 0x3E2, 0x2E8, 0x2E9, 0x4E5])
LAYER_MOUNT = 0x19               # ClassicUO Game/Data/Layers.cs:32
FLAG_PLAYER_HINT = 0x20          # EntityFlags.Movable; players only in captures
FLAG_WARMODE = 0x40              # EntityFlags.WarMode (EntityFlags.cs:18)
FLAG_YELLOW_BAR = 0x08           # ClassicUO Flags.YellowBar: blessed, invulnerable (module docstring)
# Event mobiles nothing can hurt, by name, whatever their notoriety, flags or war mode: the Winterlands Courier (the
# 2026 post: "Winterlands Couriers are invulnerable and cannot be harmed"; user 2026-12-18). Kind "npc", so never a
# target, hold, front or attacker (combat.attackable). Its label and flags are unseen: should it be yellow (notoriety 7
# or the yellow bar out of war mode) the rules below already make it one; in war mode, or gray, they wouldn't
UNHARMABLE = re.compile(r"\bwinterlands courier\b", re.IGNORECASE)
# Staff marks (docs/NOTES.md "What staff look like to the client"; seen on Owyn 2026-12-13, on no other mobile in
# any capture). A staff member is never a threat, a thief or a player to leave from (identify's kind "staff"):
# the staff alarm handles him (speech_guard.staff_marks; user 2026-12-14). Owyn came grey (notoriety 3), which
# before this sent the lumber runner running and recalling away from him.
FLAG_IGNORE_MOBILES = 0x10       # ClassicUO EntityFlags.IgnoreMobiles (walks through mobiles)
STAFF_LABEL_HUE = 0x0B           # the click label's (0x1C type 6) hue: ServUO's name hue for staff
GM_ROBE = 0x204F                 # the staff robe's graphic, worn
STAFF_BODIES = (0x3DB, 0x3DF)    # ClassicUO Mobile.IsHuman includes the GM body 0x3DB
# Known Outlands staff names (live 2026-12-13: Owyn; user 2026-12-27: Secretman / Secret man; Luthius).
# Checked on sight and on speech: zero non-staff matches across 4.77M captured speech rows in harness.db.
KNOWN_STAFF_NAMES = re.compile(r"\b(secret ?man|owyn|luthius)\b", re.IGNORECASE)

ALLY_NOTORIETY = 2               # green: our guild or alliance (friendly; never a thief, never fled from)
# "Len the banker", "Riane the battle trainer"; never an article-led label ("a cultist of the enchantress", live
# 2026-11-19: five of them read as titled NPCs and ignored, one hit Dan for 35 in war mode at 2 tiles)
_TITLE = re.compile(r"^(?!(?i:an?) )\S.* the [A-Za-z][A-Za-z' -]*$")
# A named NPC of a faction or company, "<Name> of <Owner>'s <Group>": the Time Quest Hub's "Roan of Grere's Fighters",
# "Delric of Grere's Rangers", "Alden of Grere's Magi" (live 2026-10-20: innocent, human body, no player flag; their
# idle lines held mining twice and one, "You like dags?", read as an attendance check; the user: "Just another NPC")
_COMPANY_NPC = re.compile(r"^[A-Z][A-Za-z'-]* of [A-Z][A-Za-z'-]*'s [A-Z][A-Za-z' -]*$")
ASSUMED_PLAYER = "human body, no npc evidence (assumed player)"
_CREATURE = re.compile(r"^(a|an) ", re.IGNORECASE)
# a server-spawned name without an article: two or more all-lowercase words ("ghostly footman", live 2026-10-08)
_LOWER_NAME = re.compile(r"^[a-z][a-z'-]*( [a-z][a-z'-]*)+$")
_YOUNG = re.compile(r"\(Young\)\s*$")

ACTIONS = ("flee", "thief", "watch", "ignore")
CREATURE_SPELL_RANGE = 12       # tiles: a ranged/caster creature's reach (user decision 2026-10-03)
RANGED_BODIES = frozenset({22})  # gazer (live 2026-10-03: hit us from 11-12 tiles, LUMBER_LOOP.md §13)
# ((body, tiles), ...) a body reaches beyond melee, known before any hit (Params.body_reach's seed). The antlion (body
# 787): its Dig "teleports to a location up to 12 tiles away, hitting up to 3 targets within 2 tiles" (wiki.uooutlands.com
# /Antlion); live 2026-11-03 16:41:52-54 (mining-20261103-160706-cc7d, session_20261103_134648) one 10 tiles off at
# z 59 ("*digs*", gone from view 0.5 s) came up on Dan's tile 1.3 s later: -48 hits in one blow
BODY_REACH = ((787, 14),)
UNSEEN_HIT_S = LAST_SEEN_S      # a creature that left the view this recently may still hit us (unseen_attackers)
UNSEEN_SLACK = 6                # ... from this many tiles past the view range
# Spells on us (module docstring "Spells on us")
SPELL_TEXTS = frozenset({"Magic reflect removed.", "You absorb their spell.", "Spell siphon active."})
EFFECT_MOVING, EFFECT_LIGHTNING, EFFECT_FIXED = 0, 1, 3      # S2C 0xC0 effect types
BENIGN_EFFECTS = frozenset({0x0000, 0x3735, 0x373A, 0x375A, 0x376A, 0x37BE})
SYSTEM_SERIAL = 0xFFFFFFFF
# Magery power words of the spells that harm or trap another player (uo.com/wiki/ultima-online-wiki/
# skills/magery/magery-spells; Meteor Swarm in both word orders, RunUO's and uo.com's). A player
# saying one near us out in the field is read as a precast held for us: live 2026-10-06 (witcher_66)
# "In Por Ylem" and "Vas Ort Flam" came 6.6 and 5.2 s before "... is attacking you!", Bastet's
# 1.4 s, khiizriel's 3.9 s; over 75 lumber trips 6 had such words from players, 3 then an attack.
HARMFUL_WORDS = {
    "uus jux": "Clumsy", "rel wis": "Feeblemind", "in por ylem": "Magic Arrow", "des mani": "Weaken",
    "an mani": "Harm", "vas flam": "Fireball", "in nox": "Poison", "des sanct": "Curse",
    "in flam grav": "Fire Field", "por ort grav": "Lightning", "ort rel": "Mana Drain",
    "in sanct ylem": "Wall of Stone", "in jux hur ylem": "Blade Spirits", "por corp wis": "Mind Blast",
    "an ex por": "Paralyze", "in nox grav": "Poison Field", "corp por": "Energy Bolt",
    "vas ort flam": "Explosion", "vas des sanct": "Mass Curse", "in ex grav": "Paralyze Field",
    "vas ort grav": "Chain Lightning", "in sanct grav": "Energy Field", "kal vas flam": "Flamestrike",
    "ort sanct": "Mana Vampire", "flam kal des ylem": "Meteor Swarm", "kal des flam ylem": "Meteor Swarm",
    "in vas por": "Earthquake", "vas corp por": "Energy Vortex"}
SPELL_WORDS_RANGE = 12          # tiles: a caster this near can reach us (RunUO spell range)


def harmful_spell(text: str | None) -> str | None:
    """The harmful spell whose power words `text` is (HARMFUL_WORDS), else None."""
    return HARMFUL_WORDS.get(" ".join((text or "").lower().split()))


def pk_key(name: str | None) -> str:
    """A player's name as known_pks matches it: lowercase, without the "Lord "/"Lady " the click label adds for
    fame and karma (the server's "<name> is attacking you!" has "Saisho Hakai", the label "Lord Saisho Hakai")."""
    key = (name or "").strip().lower()
    for title in ("lord ", "lady "):
        if key.startswith(title):
            return key[len(title):]
    return key


def friendly(t, me: dict) -> bool:
    """A player of our guild or alliance: notoriety 2 (the server shows them green to us), or their guild
    tag is ours, or their faction tag is ours (their tags against world.self's). User 2026-10-09: guild and
    alliance members are always allies and never run from."""
    return bool(t.notoriety == ALLY_NOTORIETY or (t.guild and t.guild == me.get("guild"))
                or (t.faction and t.faction == me.get("faction")))


def ally(mob: dict, me: dict) -> bool:
    """A mobile of our guild or alliance, whose fights and kills we leave alone (user 2026-10-28: "a player already
    killing a mob is an ally (member of DTF or an allied guild, a 'green' player)"): notoriety 2 (green; an ally's pet
    too [INFERENCE: the server shows a guildmate's pet green, as it does ours]), or its guild tag ours. Not a faction
    mate of another guild (friendly counts those for the flight rules)."""
    return mob.get("notoriety") == ALLY_NOTORIETY or bool(mob.get("guild") and mob.get("guild") == me.get("guild"))


@dataclass(frozen=True)
class Params:
    run_s_per_tile: float = 0.2          # MovementSpeed.cs:11
    mounted_s_per_tile: float = 0.1      # MovementSpeed.cs:9
    monster_s_per_tile: float = 0.4      # [INFERENCE]
    player_strike_range: int = 12        # [INFERENCE] RunUO pre-ML spell range
    monster_strike_range: int = 1        # melee
    watch_radius: int = 18               # [INFERENCE] ~ the update range
    max_range: int = 32                  # [INFERENCE] beyond = stale entry
    hostile_kinds: frozenset = frozenset({"red", "grey", "orange"})
    # creature aggression (see module docstring)
    aggressive_bodies: frozenset = frozenset()
    # [INFERENCE] passive in stock UO, captured on Outlands: sheep 0xCF,
    # hind 0xED, great hart 0xEA, eagle/seagull 0x05, magpie/crow 0x06;
    # observed harmless near lumber trips (2026-09-30): goat 0xD1, walrus 0xDD
    passive_bodies: frozenset = frozenset({0xCF, 0xED, 0xEA, 0x05, 0x06, 0xD1, 0xDD})
    # lower-case labels; RunUO's farm and wild grazers fight only when attacked (FightMode.Aggressor)
    # [INFERENCE for Outlands]; live 2026-10-05 a llama, a forest ostard and a bison got aggro zones
    passive_names: frozenset = frozenset({
        "a llama", "a pack llama", "a forest ostard", "a desert ostard", "a bison", "a hind", "a great hart",
        "a horse", "a pack horse", "a cow", "a bull", "a pig", "a sheep", "a goat", "a mountain goat",
        "a rabbit", "a jack rabbit", "a cat", "a dog", "a chicken",
        # user 2026-10-05: Dan stood right on a wisp unharmed ("IIRC wisps are passive"; RunUO's Wisp is
        # FightMode.Aggressor); its 13-tile zone boxed in witcher_36 (lumber-20261005-203104-4d45)
        "a wisp",
        # user 2026-10-19: a decorative NPC at Prevalia Quarry ("*digs*", knowledge k4090), grey (notoriety 3)
        # on the human body 400 the brigands taught as aggressive; the mining run walked away from it
        # (mining-20261019-215055-990f, forge_1193_1066)
        "a quarry miner"})
    # lower-case labels of weak melee animals a walk to a stand or tree runs past instead of fleeing, while mounted
    # and that goal is past where a chase gives up (LumberLoop.run_past; user 2026-11-01: "we can run past weak
    # animal mobs like 'a cougar' rather than recalling away"). Stock-UO melee animals with low damage
    # [INFERENCE for Outlands' numbers]; no caster, breather or archer
    run_past_names: frozenset = frozenset({
        "a cougar", "a panther", "a wolf", "a grey wolf", "a timber wolf", "a black bear", "a brown bear",
        "a giant rat", "a sewer rat", "a rat", "a snake", "a bullfrog"})
    aggressive_notoriety: frozenset = frozenset({6})
    monster_default_aggressive: bool = False
    # creature reach (module docstring "Reach"): ranged bodies, and the farthest
    # tiles a hit from a body came from ((body, tiles), ...; learned)
    ranged_bodies: frozenset = RANGED_BODIES
    body_reach: tuple = BODY_REACH
    # an unlabeled human that would be hostile only by the assumed-player
    # reading is watched this long after first sight (see module docstring)
    label_grace_s: float = 1.0
    # players (not hostile) this close are suspected thieves (`thief`); 0 = off (module docstring)
    steal_guard: int = 0
    # known PKs (harness/known_pks.py; user 2026-10-10): lowercase names and serials, fled on sight
    known_pks: frozenset = frozenset()
    # our own pets' serials (mount.own_serials; live 2026-10-13 Dan's resting horse was blamed for a spell
    # at the guild-house landing and its body learned aggressive): never a threat, a thief or an attacker
    own_pets: frozenset = frozenset()
    # self damage
    damage_window_s: float = 10.0
    damage_threshold: int = 1
    flee_on_attack: bool = True


@dataclass
class Threat:
    serial: int
    name: str | None
    body: int | None
    notoriety: int | None
    kind: str
    player: bool | None          # None = no opinion (creatures)
    evidence: list = field(default_factory=list)   # why player/npc/creature
    mounted: bool = False
    aggressive: bool | None = None                 # creatures only
    aggression: str = ""                           # creatures: why (aggressive) or not, _aggressive's order
    hostile: bool = False
    distance: int = 0
    s_per_tile: float = 0.0
    strike_range: int = 0
    eta_s: float = 0.0
    flee_radius: int = 0
    reach: int = 0                                 # creatures: tiles from which it can hit us (creature_reach)
    action: str = "ignore"
    reason: str = ""
    faction: str | None = None                     # players: Outlands faction tag (world runtime.title_tags)
    guild: str | None = None                       # players: guild tag

    def to_dict(self):
        return asdict(self)


@dataclass
class Assessment:
    t: float
    pos: tuple | None
    action: str                  # flee | watch | ignore (the worst over all)
    threats: list                # [Threat], flee first, then by eta
    under_attack: bool
    damage: dict                 # {hits, hits_max, lost, window_s, damage_events, swings}
    dead: bool                   # self body is a ghost
    reasons: list

    @property
    def flee(self):
        return [t for t in self.threats if t.action == "flee"]

    @property
    def thieves(self):
        return [t for t in self.threats if t.action == "thief"]

    @property
    def watch(self):
        return [t for t in self.threats if t.action == "watch"]

    def to_dict(self):
        return {"t": self.t, "pos": list(self.pos) if self.pos else None,
                "action": self.action, "under_attack": self.under_attack,
                "damage": self.damage, "dead": self.dead,
                "reasons": list(self.reasons),
                "threats": [t.to_dict() for t in self.threats]}


def _serial(v) -> int:
    return int(v, 16) if isinstance(v, str) else int(v)


def cheb(a, b) -> int:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def flee_radius(s_per_tile: float, strike_range: int, recall_s: float,
                margin_s: float) -> int:
    """Tiles within which a hostile reaches striking range before a recall
    (recall_s + margin_s) completes."""
    return strike_range + int(math.floor((recall_s + margin_s) / s_per_tile))


def creature_reach(body, params: Params, ranged: bool = False) -> int:
    """Tiles from which a creature can damage us (module docstring "Reach"):
    melee monster_strike_range; a ranged body (or `ranged`: it hit us from afar)
    CREATURE_SPELL_RANGE; never below the farthest hit learned for its body."""
    far = dict(params.body_reach).get(body, 0)
    ranged = ranged or body in params.ranged_bodies or far > params.monster_strike_range
    return max(CREATURE_SPELL_RANGE if ranged else params.monster_strike_range, far)


def self_pos(state):
    mv = (state.get("movement") or {}).get("pos")
    if mv:
        return tuple(mv[:2])
    me = (state.get("world") or {}).get("self") or {}
    if me.get("position_absolute"):
        return (me.get("x"), me.get("y"))
    return None


def self_serial(state):
    s = (state.get("movement") or {}).get("self_serial")
    if s is None:
        s = ((state.get("world") or {}).get("self") or {}).get("serial")
    return None if s is None else _serial(s)


def self_body(state):
    me = (state.get("world") or {}).get("self") or {}
    return (me.get("stats") or {}).get("graphic")


def is_dead(state) -> bool:
    return self_body(state) in GHOST_BODIES


def _events(state):
    for env in state.get("events") or ():
        data = env.get("data") if "data" in env and isinstance(env.get("data"), dict) else env
        yield env.get("t"), data


def _mounted_serials(world):
    out = set()
    for it in (world.get("items") or {}).values():
        if it.get("layer") == LAYER_MOUNT and it.get("container") is not None:
            out.add(_serial(it["container"]))
    return out


def robed(world: dict) -> set[str]:
    """Keys of the mobiles wearing a GM robe (an item of graphic GM_ROBE with a layer, parented to the mobile)."""
    return {f"0x{_serial(it['container']):08X}" for it in (world.get("items") or {}).values()
            if it.get("graphic") == GM_ROBE and it.get("layer") is not None and it.get("container") is not None}


def known_staff_name(mob: dict, label: str | None = None, name: str | None = None) -> str | None:
    """Matched known Outlands staff name on `mob`, `label`, or `name`, else None."""
    m = KNOWN_STAFF_NAMES.search(f"{name or ''} {mob.get('name') or ''} {label or ''}")
    return m.group(1) if m else None


def staff_marked(mob: dict, robe: bool = False, label: str | None = None, name: str | None = None) -> bool:
    """Any staff mark on `mob` (`robe`: it wears a GM robe, robed): notoriety 7 with the player flag, flag 0x10,
    the label hue 0x0B, the robe, a GM body, or a known Outlands staff name (speech_guard.staff_marks names them)."""
    flags = mob.get("flags") or 0
    return bool(robe or flags & FLAG_IGNORE_MOBILES or mob.get("label_hue") == STAFF_LABEL_HUE
                or (mob.get("notoriety") == 7 and flags & FLAG_PLAYER_HINT)
                or mob.get("graphic") in STAFF_BODIES
                or known_staff_name(mob, label, name))


def identify(mob: dict, label: str | None, monster_before: bool = False,
             robe: bool = False) -> tuple[str, bool | None, list]:
    """(kind, player?, evidence) for one mobile dict from world.mobiles. `monster_before`: this
    serial was identified as a monster earlier (Watch.monsters); `robe`: it wears a GM robe (robed).
    A mobile with a staff mark is kind "staff", not a player: never fled from or kept away from.
    A non-player with the yellow bar (flag 0x08) out of war mode is kind "npc": invulnerable scenery."""
    body = mob.get("graphic")
    noto = mob.get("notoriety")
    flags = mob.get("flags") or 0
    text = label or mob.get("name") or ""
    ev = []
    if body in GHOST_BODIES:
        return "ghost", None, ["ghost body"]
    if staff_marked(mob, robe, label):
        return "staff", False, ["staff marks (the staff alarm's, never a threat)"]
    if noto == 7:
        return "npc", False, ["notoriety 7 (invulnerable)"]
    player_flag = bool(flags & FLAG_PLAYER_HINT)
    young = bool(_YOUNG.search(text))
    human = body in HUMAN_BODIES
    if player_flag:
        ev.append("flags 0x20 (heuristic: players only in captures)")
    if young:
        ev.append("label (Young)")
    if player_flag or young:
        return KIND_BY_NOTORIETY.get(noto, "unknown"), True, ev
    if text and UNHARMABLE.search(text):
        return "npc", False, [f"label {text!r}: invulnerable by name (UNHARMABLE)"]
    if flags & FLAG_YELLOW_BAR and not flags & FLAG_WARMODE:
        # P19 (don't wait for nothing; the suggested principle: what can't be hurt is scenery): the yellow bar, not
        # fighting, is no monster to hold, front, duck or target (module docstring)
        return "npc", False, ["flags 0x08 (yellow bar: invulnerable), not in war mode"]
    if text and _CREATURE.match(text) and not human:
        return "monster", None, [f"creature label {text!r}"]
    if not human:
        return "monster", None, [f"non-human body 0x{body:X}" if body is not None
                                 else "body unknown"]
    if text and _TITLE.match(text):
        return "npc", False, [f"title label {text!r} (heuristic)"]
    if text and _COMPANY_NPC.match(text):
        return "npc", False, [f"company label {text!r} (heuristic)"]
    if text and (_CREATURE.match(text) or _LOWER_NAME.match(text)):
        # A human body named like a creature ("an orc hunter", "a prevalian footman", "ghostly
        # footman") with no player flag is a server-spawned mobile, not a player (live 2026-10-03
        # Urukton Bluffs: orc hunters, body 400, notoriety 3, flags 0, came out as grey players).
        # Attackable (3), criminal (4) and enemy (5) ones are monsters: live 2026-10-05 "a norse
        # bear rider" went 3 -> 4 as it attacked and Dan died recalling from a "grey player";
        # 2026-10-08 "a rime spirit soldier" (4, body 401) and "a brigand hedge mage" (4, body 400)
        # were first seen at 4 and sent trips home as players. Every named player sighting on
        # record (20, 2026-10-02..08) carried the 0x20 flag, which wins above. Innocent ones
        # (soldiers, guards) are NPCs; reds (6) stay players whatever their name.
        if noto in (3, 4, 5):
            why = f"creature label {text!r} on a human body, no player flag"
            return "monster", None, [why + (f", a monster before notoriety {noto}" if monster_before else "")]
        if noto in (1, 2):
            return "npc", False, [f"creature label {text!r} on a human body, no player flag"]
    return KIND_BY_NOTORIETY.get(noto, "unknown"), True, [ASSUMED_PLAYER]


def swinging_at_us(serial: int, key: str, swings: dict, state, *, me, now: float, params: Params) -> bool:
    """A 0x2F with us as defender within damage_window_s: the latest swing in
    world.swings or any `swing` event."""
    if me is None:
        return False
    lo = now - params.damage_window_s
    last = swings.get(key)
    if last and _serial(last["defender"]) == me and last.get("t") is not None and last["t"] >= lo:
        return True
    return any(ev.get("ev") == "swing" and ev.get("attacker") == serial and ev.get("defender") == me
               and (t is None or t >= lo) for t, ev in _events(state))


def spell_on_us(ev: dict, me) -> tuple[bool, int | None]:
    """(landed, caster) for one world event: whether it shows a spell (or a special
    attack) landing on us, and the caster's serial when the packet names one (a
    moving effect's source); the module docstring "Spells on us"."""
    if me is None:
        return False, None
    kind = ev.get("ev")
    if kind == "effect" and ev.get("target") == me:
        typ, src = ev.get("type"), ev.get("source")
        if typ == EFFECT_LIGHTNING:
            return True, None                  # the bolt has no graphic (0)
        if ev.get("graphic") in BENIGN_EFFECTS:
            return False, None
        if typ == EFFECT_MOVING and src not in (None, 0, me):
            return True, src
        if typ == EFFECT_FIXED:
            return True, None
    elif (kind == "speech_heard" and ev.get("serial") == SYSTEM_SERIAL
          and (ev.get("text") or "").strip() in SPELL_TEXTS):
        return True, None
    return False, None


def casting_at_us(serial: int, state, *, me, now: float, params: Params) -> bool:
    """A spell on us within damage_window_s whose effect names `serial` as the caster."""
    lo = now - params.damage_window_s
    return any((t is None or t >= lo) and spell_on_us(ev, me) == (True, serial) for t, ev in _events(state))


def _aggressive(mob, text, params: Params, at_us: bool = False, how: str = "swinging") -> tuple[bool, str]:
    """(aggressive, why) for a creature: the order in the module docstring;
    `at_us`: it is swinging or (`how` "casting") casting at us."""
    body, noto, flags = mob.get("graphic"), mob.get("notoriety"), mob.get("flags") or 0
    if at_us:
        return True, f"{how} at us"
    if noto == ALLY_NOTORIETY:
        return False, "allied (notoriety 2: a guildmate's pet)" + (", war mode" if flags & FLAG_WARMODE else "")
    pet = mob.get("pet")
    if pet:
        if noto in params.aggressive_notoriety:
            return True, f"{pet} pet, notoriety {noto}"
        return False, f"{pet} pet" + (", war mode" if flags & FLAG_WARMODE else "")
    passive_name = bool(text) and text.lower() in params.passive_names
    if flags & FLAG_WARMODE and body not in params.passive_bodies and not passive_name:
        return True, "war mode"
    if body in params.passive_bodies or passive_name:
        why = "passive body" if body in params.passive_bodies else "passive name"
        return False, why + (", war mode (fighting someone else)" if flags & FLAG_WARMODE else "")
    if body in params.aggressive_bodies:
        return True, "aggressive body"
    if noto in params.aggressive_notoriety:
        return True, f"notoriety {noto}"
    return params.monster_default_aggressive, "default"


def fighting_other(serial: int, key: str, mob: dict, text, swings: dict, state, *, me,
                   now: float, params: Params) -> str | None:
    """Why a war-mode creature counts as busy with someone else (module
    docstring), or None. Only for creatures whose sole aggression evidence is
    war mode; the caller checks the strike range."""
    if not (mob.get("flags") or 0) & FLAG_WARMODE:
        return None
    calm = {**mob, "flags": (mob.get("flags") or 0) & ~FLAG_WARMODE}
    if _aggressive(calm, text, params)[0]:
        return None
    last = swings.get(key)
    if not last or me is None or _serial(last["defender"]) == me:
        return None
    age = now - last["t"]
    if age > params.damage_window_s:
        return None
    if swinging_at_us(serial, key, swings, state, me=me, now=now, params=params):
        return None
    return f"fighting 0x{_serial(last['defender']):08X} (last swing {age:.1f}s ago), not us"


def damage_signal(state, *, now: float, params: Params, hits_history=(), since: float | None = None):
    """(under_attack, detail) from the self hits trend and damage/swing/spell events;
    nothing before `since` (Watch.acknowledge) counts."""
    me = (state.get("world") or {}).get("self") or {}
    hits, hits_max = me.get("hits"), me.get("hits_max")
    me_serial = self_serial(state)
    lo = now - params.damage_window_s if since is None else max(now - params.damage_window_s, since)
    samples = [h for t, h in hits_history if t >= lo and h is not None]
    peak = max(samples) if samples else hits
    lost = max(0, peak - hits) if (peak is not None and hits is not None) else 0
    dmg = swings = spells = 0
    for t, ev in _events(state):
        if t is not None and t < lo:
            continue
        kind = ev.get("ev")
        if kind == "damage" and me_serial is not None and ev.get("serial") == me_serial:
            # Classic 0x0B has no `kind`; V13 0xFF sub 0x25 carries `kind` and `source` (None on
            # unattributed environmental / fall / own-pouch damage, mobile serial on attacks).
            if "kind" not in ev or ev.get("source"):
                dmg += 1
        elif kind == "swing" and me_serial is not None and ev.get("defender") == me_serial:
            swings += 1
        elif spell_on_us(ev, me_serial)[0]:
            spells += 1
    under = lost >= params.damage_threshold or dmg > 0 or swings > 0 or spells > 0
    return under, {"hits": hits, "hits_max": hits_max, "lost": lost,
                   "window_s": params.damage_window_s,
                   "damage_events": dmg, "swings": swings, "spells": spells}


def assess(state: dict, *, recall_s: float, margin_s: float, now: float | None = None,
           params: Params = Params(), hits_history=(), first_seen=None, since: float | None = None,
           monsters=frozenset()) -> Assessment:
    """first_seen: {serial: time first in view} for the label grace (Watch);
    since: damage before it is dealt with (Watch.acknowledge); monsters: serials identified as
    monsters before (identify's monster_before)."""
    now = time.time() if now is None else now
    world = state.get("world") or {}
    labels = world.get("labels") or {}
    me = self_serial(state)
    pos = self_pos(state)
    mounted = _mounted_serials(world)
    robes = robed(world)
    budget = recall_s + margin_s
    swings = world.get("swings") or {}       # absent in captures from before world.swings
    threats = []
    for key, mob in (world.get("mobiles") or {}).items():
        serial = _serial(key)
        if serial == me or serial in params.own_pets or mob.get("x") is None or mob.get("y") is None:
            continue
        label = labels.get(key) or labels.get(f"0x{serial:08X}")
        kind, player, evidence = identify(mob, label, serial in monsters, key in robes)
        th = Threat(serial=serial, name=label or mob.get("name"), body=mob.get("graphic"),
                    notoriety=mob.get("notoriety"), kind=kind, player=player,
                    evidence=evidence, mounted=serial in mounted,
                    faction=mob.get("faction"), guild=mob.get("guild"))
        if th.faction:
            th.evidence.append(f"faction tag [{th.faction}]")
        if kind == "monster":
            th.s_per_tile = params.monster_s_per_tile
            th.strike_range = params.monster_strike_range
            swinging = swinging_at_us(serial, key, swings, state, me=me, now=now, params=params)
            casting = not swinging and casting_at_us(serial, state, me=me, now=now, params=params)
            at_us = swinging or casting
            th.aggressive, th.aggression = _aggressive(mob, th.name, params, at_us,
                                                       "casting" if casting else "swinging")
            th.evidence.append(f"aggressive={th.aggressive} ({th.aggression})")
            th.hostile = th.aggressive
            th.reach = creature_reach(th.body, params)
            busy = fighting_other(serial, key, mob, th.name, swings, state, me=me, now=now,
                                  params=params) if th.hostile and not at_us else None
        else:
            busy = None
            th.s_per_tile = params.mounted_s_per_tile if th.mounted else params.run_s_per_tile
            th.strike_range = params.player_strike_range
            th.hostile = kind in params.hostile_kinds
        th.flee_radius = flee_radius(th.s_per_tile, th.strike_range, recall_s, margin_s)
        if pos is None:
            th.distance, th.eta_s = -1, 0.0
            th.action = "watch" if th.hostile else "ignore"
            th.reason = "own position unknown"
            threats.append(th)
            continue
        th.distance = cheb(pos, (mob["x"], mob["y"]))
        th.eta_s = round(max(0, th.distance - th.strike_range) * th.s_per_tile, 3)
        if th.distance > params.max_range:
            th.action, th.reason = "ignore", f"beyond max_range {params.max_range} (stale?)"
        elif kind in ("npc", "ghost", "staff"):
            th.action, th.reason = "ignore", kind
        elif player and th.notoriety != ALLY_NOTORIETY and (
                serial in params.known_pks or pk_key(th.name) in params.known_pks):
            th.hostile = True
            th.action, th.reason = "flee", f"known PK {th.name or f'0x{serial:08X}'} (attacked us before)"
        elif (th.hostile and label is None and ASSUMED_PLAYER in evidence
              and first_seen is not None
              and now - first_seen.get(serial, now) < params.label_grace_s):
            th.action = "watch"
            th.reason = (f"{kind} unlabeled, in view {now - first_seen.get(serial, now):.2f}s;"
                         f" awaiting label (grace {params.label_grace_s:.1f}s)")
        elif busy is not None and th.distance > th.strike_range:
            th.action, th.reason = "watch", f"war mode, {busy}"
        elif th.hostile and th.eta_s <= budget:
            th.action = "flee"
            th.reason = f"{kind} eta {th.eta_s:.1f}s <= recall {recall_s:.1f}s + margin {margin_s:.1f}s"
        elif th.hostile:
            th.action = "watch"
            th.reason = f"{kind} eta {th.eta_s:.1f}s > {budget:.1f}s"
        elif kind == "monster":
            th.action, th.reason = "ignore", f"passive creature ({th.aggression})"
        elif player and th.distance <= params.steal_guard and th.notoriety != ALLY_NOTORIETY:
            th.action = "thief"
            th.reason = (f"{kind} player within {params.steal_guard} tiles (steal range; "
                         f"thieves look blue until the steal)")
        elif th.distance <= params.watch_radius:
            th.action, th.reason = "watch", f"{kind} player within {params.watch_radius}"
        else:
            th.action, th.reason = "ignore", f"{kind} beyond watch radius"
        threats.append(th)
    order = {a: i for i, a in enumerate(ACTIONS)}
    threats.sort(key=lambda t: (order[t.action], t.eta_s, t.distance))
    under, damage = damage_signal(state, now=now, params=params, hits_history=hits_history, since=since)
    reasons = [f"{t.kind} 0x{t.serial:08X} {t.name or ''}: {t.reason}".replace("  ", " ")
               for t in threats if t.action == "flee"]
    action = "flee" if reasons else next((a for a in ("thief", "watch") if any(t.action == a for t in threats)),
                                         "ignore")
    if under:
        reasons.append(f"under attack: lost {damage['lost']} hits, "
                       f"{damage['damage_events']} damage / {damage['swings']} swing / "
                       f"{damage['spells']} spell events")
        if params.flee_on_attack:
            action = "flee"
        elif action == "ignore":
            action = "watch"
    return Assessment(t=now, pos=pos, action=action, threats=threats, under_attack=under,
                      damage=damage, dead=is_dead(state), reasons=reasons)


def hit_attackers(a: Assessment, params: Params, swung=()) -> tuple[list, bool]:
    """(attackers, ranged) for damage just taken (module docstring "Who hit us"):
    creatures swinging or casting at us (`swung` serials) or in melee range, plus
    known-ranged ones within their reach; with none of those, every candidate
    within its reach (at least CREATURE_SPELL_RANGE), the likeliest first (a ranged
    body, then hostile, then nearest), where a hostile one in reach leaves out the
    unknown-aggression ones that aren't known to be ranged. ranged: no attacker is
    in melee range."""
    melee = params.monster_strike_range
    mons = [t for t in a.threats if t.kind == "monster" and 0 <= t.distance <= params.max_range]
    cands = [t for t in mons if t.hostile or t.aggression == "default"]
    close = [t for t in mons if t.serial in swung] + [t for t in cands if t.distance <= melee]
    if close:
        out = list({t.serial: t for t in close}.values())
        out += [t for t in cands if t not in out and t.reach > melee and t.distance <= t.reach]
    else:
        out = [t for t in cands if t.distance <= max(t.reach, CREATURE_SPELL_RANGE)]
        if any(t.hostile for t in out):
            out = [t for t in out if t.hostile or t.reach > melee]
        out.sort(key=lambda t: (t.reach <= melee, not t.hostile, t.distance))
    return out, all(t.distance > melee for t in out)


def unseen_attackers(state: dict, params: Params, *, now: float | None = None, monsters=frozenset(),
                     recent_s: float = UNSEEN_HIT_S, slack: int = UNSEEN_SLACK) -> list:
    """Candidates for a hit nothing in view could have made (module docstring "Who hit us"): monsters
    that left the view within recent_s (world last_seen: pruned for range or deleted by the server) on
    our facet, last seen within the view range + slack of us, hostile or of unknown aggression; as
    assess makes their Threats at the last-seen tile, hostile first, then nearest."""
    now = time.time() if now is None else now
    world = state.get("world") or {}
    live = world.get("mobiles") or {}
    facet = (world.get("self") or {}).get("map")
    gone = {k: m for k, m in (world.get("last_seen") or {}).items()
            if m.get("why") in ("range", "delete") and k not in live and m.get("facet") in (facet, None)
            and now - (m.get("t") or 0) <= recent_s}
    if not gone:
        return []
    a = assess({**state, "world": {**world, "mobiles": gone, "swings": {}}}, recall_s=0.0, margin_s=0.0,
               now=now, params=params, monsters=monsters)
    far = int(world.get("view_range") or 18) + slack
    out = [t for t in a.threats if t.kind == "monster" and (t.hostile or t.aggression == "default")
           and 0 <= t.distance <= far]
    for t in out:
        t.reason = f"out of view {now - gone[f'0x{t.serial:08X}']['t']:.1f} s, last seen {t.distance} tiles off"
    out.sort(key=lambda t: (not t.hostile, t.distance))
    return out


class Watch:
    """assess() plus the self-hits history and first sightings across calls
    (for under_attack and the label grace)."""

    def __init__(self, params: Params = Params()):
        self.params = params
        self.hits: list[tuple[float, int]] = []
        self.first_seen: dict[int, float] = {}
        self.monsters: set[int] = set()      # serials ever identified as monsters (identify's monster_before)
        self.since: float | None = None      # acknowledge(): damage before this is dealt with

    def update(self, state, *, recall_s: float, margin_s: float,
               now: float | None = None) -> Assessment:
        now = time.time() if now is None else now
        present = {_serial(k) for k in (state.get("world") or {}).get("mobiles") or ()}
        self.first_seen = {s: self.first_seen.get(s, now) for s in present}
        a = assess(state, recall_s=recall_s, margin_s=margin_s, now=now,
                   params=self.params, hits_history=self.hits,
                   first_seen=self.first_seen, since=self.since, monsters=self.monsters)
        self.monsters |= {t.serial for t in a.threats if t.kind == "monster"}
        hits = ((state.get("world") or {}).get("self") or {}).get("hits")
        if hits is not None:
            self.hits.append((now, hits))
        lo = now - self.params.damage_window_s
        self.hits = [s for s in self.hits if s[0] >= lo]
        return a

    def acknowledge(self, now: float | None = None, hits: int | None = None):
        """The damage so far is dealt with: only new drops (below the hits seen at
        the last update, or `hits` when given: the value now, e.g. right after our own
        trapped pouch took one), damage and swings count."""
        self.since = time.time() if now is None else now
        last = hits if hits is not None else (self.hits[-1][1] if self.hits else None)
        self.hits = [(self.since, last)] if last is not None else []
