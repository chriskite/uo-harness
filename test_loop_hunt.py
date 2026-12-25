"""Offline end-to-end test of the hunt loop runner (harness/loop_hunt.py).

A simulated New Player Dungeon behind the real proxy, with the packet shapes of the
live mongbat fights (session 20261001_214649; docs/NOTES.md "World model keeps dead
and out-of-range mobiles"):

- the character starts on the exit tile (5535,529); the exit is the step south
  (deny + teleport to 1911,2556, as live), the entrance the step north from
  (1912,2557) (confirm, then the teleport to 5536,530)
- mongbat S swings at us and is then killed by someone else: only 0xFF sub 0xDEAD,
  no 0x1D. It must never be targeted (nor its corpse looted)
- mongbat A (3 tiles off) answers the attack: it flies adjacent and hits hard once
  (the heal path: Greater Heal on self), then dies to Lightning or melee:
  corpse item, 0xAF + 0x1D + 0xDEAD; its corpse holds gold
- after A's loot two mongbats D and E come in swinging: two attackers below 80 %
  hits trigger the leave rule (`threat` juncture), the runner rests outside with a
  Greater Heal and goes back in. The server re-sends only D; E (pruned from the
  world model on leaving) must never be targeted again
- D dies; its gold is looted; with --kills 2 the runner leaves and ends outside
- the backpack holds a bag of the Heal / Greater Heal / Lightning reagents (the runner
  casts only what they pay for); the server answers the first Lightning with cliloc
  502630 "More reagents are needed" anyway: no Lightning again that visit, again after
  re-entering

Every attack/cast/target/loot packet is compared byte-wise with the combat.py /
actions.py builders.

Then the same NPD once more wielding the prismatic staff (an arcane staff whose casts put it in
the pack): melee only, potions before heal spells inside, re-equipped before going back in.

Then once more with --fight-spot FIGHT, 6 tiles SE of the exit spot, the mobs around it: attacks
only on the fight spot, both leaves walk back to the spot before the exit step, the episode rows
hold the route margin.

In every run the arrival tile (5536,530) is a teleporter (store and sim, as live) and the server
applies the Stationary Penalty as live (0xFF sub 8, icon 277, byte for byte as capture
20261003_123614; each step that changes our tile counts it down, the 5th removes it with sub 9):
at login, and in the fight-spot run once more when we first hurt A and after 14 s without a
step (--reposition-s 6). No attack goes out while it is on; the runner walks it off (5 + 1
steps out and back) without stepping onto a teleporter, and repositions before it comes.

Then a crawl (--crawl) through a multi-room NPD (CRAWL_FLOOR, walls deny steps; the store's walk
memory knows the floor): patrol through the rooms, room R2 entered with no zone to open first, a
troll there fled from (a survival leave from deep, back to the exit spot) and avoided afterwards,
room R1 left as depleted after its mongbat, two mongbats killed and looted (docs/HUNT_LOOP.md).

Then a recall run (--enter-recall / --leave-recall / --bank-gold): from town by the tome's rune to a
landing by a golden gate, out at once from a red in view and from "X is attacking you!", a refused
recall walked to the arrival, gold banked at home, back in after --pk-wait (notes above RECALL_S).

Then the default NPD once more with the agent gate paused right after the first attack (`pause`): the run ends
at once (exit 1, the visit row written) and sends nothing more.

Then, in process (no proxy), the loot-rights run: a blue corpse skipped without a packet, a refused
open with no lift, a rejected lift not counted (docs/HUNT_LOOP.md "Loot rights"). And the pet team run
(--pets, notes above GRAVEBUG; docs/HUNT_LOOP.md "Pets").

Then, in process, the arrival: a store of tens of thousands of hunt events read at the run's start, the visit's start
on the landing reading none of them (docs/HUNT_LOOP.md "The visit's start").

Run: python test_loop_hunt.py [rights|pets|default|staff|fight|crawl|recall|pause|gates|arrival]   (about a minute for all:
     the proxy runs go in parallel child processes, output in this order; private ports and log
     dirs; safe while the live proxy runs)
"""
import asyncio
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import struct
import tempfile
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
sys.path.insert(0, f"{ROOT}/harness")

import actions  # noqa: E402
import aggro  # noqa: E402
import combat  # noqa: E402
import tamer  # noqa: E402
import escape as escape_mod  # noqa: E402
import memory  # noqa: E402
import nav  # noqa: E402
from uo.packets import packet_length, C2S_OVERRIDES  # noqa: E402
from uo.s2c import encode_packet  # noqa: E402
from world.parsers import parse_packet  # noqa: E402


def _free_ports(n):
    socks = [socket.socket() for _ in range(n)]
    for s in socks:
        s.bind(("127.0.0.1", 0))
    ports = [s.getsockname()[1] for s in socks]
    for s in socks:
        s.close()
    return ports


# private ports and log dir per process: a parallel run hands each scenario child its own ports
# (HUNT_PORTS, picked together so they never collide)
PROXY_PORT, UPSTREAM_PORT, CONTROL_PORT, STATE_PORT = (
    [int(p) for p in os.environ["HUNT_PORTS"].split(",")] if os.environ.get("HUNT_PORTS") else _free_ports(4))
LOGDIR = tempfile.mkdtemp(prefix="logs_test_hunt_")
C2S_KEY, S2C_KEY = 0x0F, 0x5A
PRELUDE = bytes([0xFF, 0x00, 0x0D] + [0] * 7 + [0x0C, S2C_KEY, C2S_KEY])
SELF, BACKPACK, PACK_GOLD = 0x00094375, 0x44ADA059, 0x44AD0001
BODY, MONGBAT = 0x190, 0x27
SPOT, EXIT_TILE, OUTSIDE = (5535, 529), (5535, 530), (1911, 2556)
ENTRY, INSIDE = (1912, 2557), (5536, 530)
FIGHT = (5541, 535)        # the fight-spot run: SE of the spot, the straight route crosses INSIDE
A, S, D, E = 0x002C1001, 0x002C1E27, 0x002C3FB9, 0x002C3FE9
POS = {A: (5536, 526), S: (5534, 527), D: (5534, 528), E: (5536, 528)}
HITS = {A: 80, S: 80, D: 200, E: 80}       # D lasts past the potion cooldown after re-entering
CORPSE = {A: 0x4FE00001, S: 0x4FE00003, D: 0x4FE00002}
GOLD = {A: (0x4FE10001, 21), D: (0x4FE10002, 23)}
LIGHTNING, GREATER_HEAL = combat.spell_id("lightning"), combat.spell_id("greater heal")
HEAL = combat.spell_id("heal")
POT_BAG, POTION = 0x44ADA100, 0x44ADA101            # a bag in the pack holding 3 heal potions
REG_BAG = 0x44ADA200                                # a bag in the pack holding reagents
STAFF, STAFF_GRAPHIC = 0x57064E05, 31038            # the prismatic staff (arcane staff), staff run only
REGS = sorted(set(combat.SPELL_REAGENTS[HEAL]) | set(combat.SPELL_REAGENTS[GREATER_HEAL])
              | set(combat.SPELL_REAGENTS[LIGHTNING]))
GHEAL_MIN = 25                                      # --gheal-min-missing (the sim sends no Magery)
DD = nav.DIR_DELTA
FAILURES = []

# The crawl run (--crawl): a multi-room NPD. The hall around the exit spot, a corridor north to
# room R1, a corridor west to room R2 (deep: 20+ route steps from the exit). Mongbat M1 in R1;
# a troll T in R2's corner that hits hard (too strong: the crawl flees, then avoids it); mongbat
# M2 comes into the west corridor once we are back in and M1 is dead. Steps off the floor are
# denied; the store's walk memory knows the floor (the runner plans with --no-map).
M1, M2, T = 0x002C5001, 0x002C5002, 0x002C5003
TROLL = 0x36
T_HOME = (5503, 521)
CRAWL_POS = {M1: (5538, 509), M2: (5528, 527), T: T_HOME}
CRAWL_HITS = {M1: 60, M2: 60, T: 3000}
HITS.update(CRAWL_HITS)
CORPSE.update({M1: 0x4FE00011, M2: 0x4FE00012})
GOLD.update({M1: (0x4FE10011, 20), M2: (0x4FE10012, 22)})
NAMES = {T: "a troll"}
BODIES = {T: TROLL}

# The recall run (--enter-recall / --leave-recall / --bank-gold): start in town at HOME (the tome's
# default rune, next to the banker), recall in by the tome's row "Urukton Bluffs" to URUK, fight at
# U_FIGHT. As live (2026-10-03) the arrival is near a golden gate (GATE): the server refuses a recall
# farther than 8 tiles from it (RunUO's cliloc 501802, [INFERENCE] for Outlands) after the cast.
# Each recall knocks the prismatic staff into the pack (live: the recall in by a tome charge did).
# Visit 1: A dies, is looted, then the red BASTET comes into view: recall at once (refused at the
# fight spot, walk to the arrival, recall), bank the gold, wait --pk-wait, recall in. Visit 2: D
# attacks; when we first hurt it the server says "Bastet is attacking you!" (Bastet hidden): recall
# at once (walking to the arrival first: refused near there before). Visit 3: D is killed and
# looted: --kills 2, recall home, bank.
UTOME = 0x57C3DEB6                                  # the blessed rune tome "New Player Locations"
HOME, URUK, GATE = (1752, 3001), (5248, 2821), (5246, 2822)
U_FIGHT = (5236, 2821)                              # 10 tiles from GATE: recall refused there
BANKER, BANKBOX, BANK_PILE = 0x000001EA, 0x40000B0B, 0x40000B0C
BANK_POS, BANK_START = (1755, 3001), 177            # the banker; gold coins in the box before the run
BASTET = 0x0001E2B7
RECALL_S = 1.2                                      # power words -> arrival (live 1.95-2.09 s)
TOME_LAYOUT = ("{ gumppic 10 10 116 }{ text 165 29 2655 0 18 0 1 0 0 0 }{ text 97 59 2655 1 18 0 1 0 0 0 }"
               "{ button 185 55 9721 9724 1 0 3 }{ gumppic 364 32 2271 }{ text 429 32 2655 2 18 0 1 0 0 0 }"
               "{ button 88 96 2118 2117 1 0 100 }{ button 109 94 210 211 1 0 200 }"
               "{ text 133 95 63 3 18 0 1 0 0 0 }"
               "{ button 88 120 2118 2117 1 0 101 }{ button 109 118 210 211 1 0 201 }"
               "{ text 133 119 2655 4 18 0 1 0 0 0 }")
TOME_LINES = ["New Player Locations", "Manage Runes", "36/50", "Cambria", "Urukton Bluffs"]


def rect(x0, x1, y0, y1):
    return {(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)}


HALL, NORTH, R1, WEST, R2 = (rect(5530, 5540, 524, 529), rect(5534, 5536, 515, 523), rect(5530, 5540, 507, 514),
                             rect(5514, 5529, 526, 528), rect(5500, 5513, 519, 533))
CRAWL_FLOOR = HALL | NORTH | R1 | WEST | R2
VIEW = 18                  # the server sends a mobile once it is this close (ClassicUO view range)


def check(name, cond, extra=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


def u16(v):
    return (v & 0xFFFF).to_bytes(2, "big")


def u32(v):
    return (v & 0xFFFFFFFF).to_bytes(4, "big")


def var(pid, body):
    return bytes([pid]) + u16(3 + len(body)) + body


def login_pkt(x=SPOT[0], y=SPOT[1]):
    body = u32(SELF) + bytes(4) + u32(BODY) + u32(x) + u32(y) + u32(0) + bytes([0x80])
    return b"\x1b" + body + bytes(42 - len(body))


def seed_pkt(token):
    return bytes.fromhex("bf001d0001") + u32(token) + bytes(20)


def self_at(x, y, d=0):
    return b"\x20" + u32(SELF) + u32(BODY) + b"\x01\x83\xea\x20" + u32(x) + u32(y) + b"\x00\x00" \
        + bytes([d]) + u32(0)


def mob_pkt(serial, x, y, body=MONGBAT):        # 0x20 for a grey (3) monster
    return b"\x20" + u32(serial) + u32(body) + b"\x03\x00\x00\x00" + u32(x) + u32(y) + b"\x00\x00\x04" + u32(0)


def mob_move(serial, x, y):        # 0x77 V10
    return b"\x77" + u32(serial) + u32(x) + u32(y) + u32(0) + b"\x04"


def name_pkt(serial, name):
    return b"\x98\x00\x25" + u32(serial) + name.encode().ljust(30, b"\x00")


def hits_pkt(serial, cur, top):
    return b"\xa1" + u32(serial) + u16(top) + u16(cur)


def mana_pkt(cur, top):
    return b"\xa2" + u32(SELF) + u16(top) + u16(cur)


def swing(attacker, defender):
    return b"\x2f\x00" + u32(attacker) + u32(defender)


def damage(serial, amount):
    return b"\x0b" + u32(serial) + u16(amount)


def warmode_pkt(on):
    return bytes([0x72, 1 if on else 0, 0, 0x32, 0])


def cursor(cid, cursor_type):
    return b"\x6c\x00" + u32(cid) + bytes([cursor_type]) + bytes(20)


def equip(item, graphic, layer):
    return b"\x2e" + u32(item) + u32(graphic) + u32(0) + bytes([layer]) + u32(SELF) + u16(0)


def contained(serial, graphic, amount, container, x=50, y=60):
    return b"\x25" + u32(serial) + u32(graphic) + b"\x00" + u16(amount) + u16(x) + u16(y) + b"\x00" \
        + u32(container) + u16(0) + u32(0)


def ground_item(serial, graphic, amount, x, y):
    return b"\xf3\x00\x01\x00" + u32(serial) + u32(graphic) + b"\x00" + u16(amount) + b"\x00\x00" \
        + u32(x) + u32(y) + u32(0) + b"\x00" + u16(0) + u32(0) + u16(0)


def open_container(serial, gump):
    return b"\x24" + u32(serial) + u32(gump) + u16(0x7D)


def delete(serial):
    return b"\x1d" + u32(serial)


def display_death(serial, corpse):
    return b"\xaf" + u32(serial) + u32(corpse) + u32(0)


def corpse_flags(corpse, serial, name="a mongbat corpse", noto=3):   # Outlands 0xFF sub 0xDEAD
    body = u32(0xDEAD) + u32(corpse) + u32(serial) + bytes([noto]) + name.encode() + b"\x00"
    return var(0xFF, body)


def system_text(text):            # 0xAE from "System" (serial 0xFFFFFFFF), as live
    return var(0xAE, u32(0xFFFFFFFF) + b"\xff\xff\x00" + u16(0x3B2) + u16(3) + b"ENU\x00"
               + b"System".ljust(30, b"\x00") + text.encode("utf-16-be") + b"\x00\x00")


def cliloc(number, args=b""):
    return var(0xC1, u32(0xFFFFFFFF) + b"\xff\xff\x00" + u16(0x3B2) + u16(3) + u32(number)
               + b"System".ljust(30, b"\x00") + args + b"\x00\x00")


def gump(serial, gump_id, layout, lines=()):
    body = u32(serial) + u32(gump_id) + u32(50) + u32(50) + u16(len(layout)) + layout.encode()
    body += u16(len(lines)) + b"".join(u16(len(t.encode("utf-16-be"))) + t.encode("utf-16-be") for t in lines)
    return var(0xB0, body)


def says(serial, name, text, kind=0, hue=0x3B2):
    """0x1C ASCII speech from `serial` (kind 6: a click label)."""
    return var(0x1C, u32(serial) + u16(0x190) + bytes([kind]) + u16(hue) + u16(3)
               + name.encode().ljust(30, b"\x00") + text.encode() + b"\x00")


def human_pkt(serial, x, y, noto, player=False):
    """0x20 for a human: an NPC (notoriety 7) or a player (flag 0x20; 6: a red)."""
    return (b"\x20" + u32(serial) + u32(0x190) + bytes([noto]) + u16(0x83EA) + (b"\x20" if player else b"\x00")
            + u32(x) + u32(y) + b"\x00\x00\x02" + u32(0))


def penalty_buff(steps):
    """Outlands 0xFF sub 8 "Stationary Penalty" as live (capture 20261003_123614 byte for
    byte, our serial and a zero timestamp): icon 277, f1 4620, f2 1, one timer whose value
    is the steps left."""
    return var(0xFF, u32(8) + u32(SELF) + u16(277) + u16(4620) + u16(1) + u16(0) + u16(0) + u16(1)
               + struct.pack(">f", steps) + bytes(8) + bytes(8) + b"Stationary Penalty\x00"
               + b"All damage is reduced to 1. Move {value} more steps to remove this effect\x00"
               + u16(0) + u16(1) + bytes(4))


def penalty_remove():              # 0xFF sub 9 (OutlandsRemoveBuff), live length 13
    return var(0xFF, u32(9) + u32(SELF) + u16(277))


def cheb(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


class World:
    def __init__(self, staff=False, fight=None, still_after=None, midfight=False, crawl=False, recall=False):
        self.crawl = crawl                   # the crawl run: the multi-room NPD (CRAWL_FLOOR)
        self.recall = recall                 # the recall run: HOME <-> URUK by the tome (RECALL notes above)
        self.staff = staff                   # wielding the prismatic staff (the arcane-staff run)
        self.staff_worn = staff
        self.melee = 40 if staff else 10     # per hit (the staff's Arcane Buildup hits hard)
        self.loot_hit_t = None               # the hit while A's corpse is being looted (time)
        self.cast_log = []                   # (spell, time, inside?, potions in the pack)
        self.disarms, self.rearms = [], []   # staff put in the pack by a cast (time) / (time, lift, 0x13)
        self.staff_lift = None
        self.fight = fight or SPOT           # --fight-spot (the mobs come at it)
        self.pos = list(HOME if recall else SPOT)
        self.facing = 0
        self.writer = None
        self.c2s, self.c2s_t = [], []
        self.hits, self.hits_max = 100, 100
        self.mana, self.mana_max = 100, 100
        self.warmode = False
        self.alive = {A: True, S: not recall, D: False, E: False}
        self.mob_hits = dict(HITS)
        dx, dy = self.fight[0] - SPOT[0], self.fight[1] - SPOT[1]
        self.mob_pos = {s: (x + dx, y + dy) for s, (x, y) in POS.items()}
        if crawl:
            self.alive = {M1: True, M2: False, T: True}
            self.mob_pos = dict(CRAWL_POS)
        self.in_view = set()                 # crawl: mobiles the server has sent (within VIEW)
        self.trace = []                      # crawl: (time, x, y) after every step / teleport
        self.m2_t = None                     # crawl: when M2 came
        self.kill_t = {}                     # serial -> (time, tile) of its death
        self.walls_hit = []                  # crawl: steps the sim denied as walls ((from, dir))
        self.engaged = None                  # last 0x05 serial
        self.swingers = {}                   # serial -> damage per swing
        self.cid = 0x7000
        self.cursors = {}                    # cid -> (spell, cursor_type)
        self.targets = []                    # (spell, packet, expected bytes, time, our hits before)
        self.cancels = []                    # 0x6C cancels: (packet, the stock cancel for that cursor)
        self.casts = []                      # spell ids
        self.lifted = None
        self.pack_gold = 100
        self.looted = {}                     # corpse -> gold dropped into the pack
        self.drops_refused = 0
        self.corpse_items = {}               # corpse serial -> (gold serial, amount) still inside
        self.dclicks = []
        self.spawn_t = None                  # D/E arrival time
        self.loot_a_t = None                 # A's gold dropped into the pack
        self.exits, self.entries = [], []
        self.reentered = None                # time the character came back in
        self.potions = 3
        self.drinks, self.refused = [], []   # potion double-clicks: accepted / refused (cooling down)
        self.client_drank_t = None           # a potion drunk in the client (the runner can't know)
        self.client_drink_due = False        # came_in scheduled it and it hasn't happened yet
        self.light_t = []                    # Lightning cast requests (time)
        self.reagent_refusals = []           # Lightning casts answered with 502630 (time)
        self.exit_from = []                  # where the step onto the exit teleporter came from
        self.arrival_steps = []              # steps onto the arrival tile (an exit too, as live)
        self.attack_pos = []                 # where we stood for each 0x05
        # the Stationary Penalty as measured live: on at login, after still_after s without a
        # step (live 300; None: off), and (midfight) once when we first hurt A (alive after);
        # each step that changes our tile counts one down, the 5th removes it
        self.penalty = 0                     # steps left (0: off)
        self.still_after, self.midfight = still_after, midfight
        self.last_step_t = time.time()
        self.penalty_log = []                # (time, "apply" / "remove", why, inside?)
        self.attacks_on = []                 # (time, packet) attacks we got while it was on
        # the recall run
        self.recalls = []                    # {t, button, from, ok}: tome presses (100 home, 101 Urukton)
        self.recall_ins = 0                  # arrivals at URUK
        self.arrivals = []                   # (time, dest)
        self.tome_opens = 0
        self.gump_n = 0x7700
        self.red_t = self.notice_t = None    # BASTET came into view / "Bastet is attacking you!"
        self.bank_gold = BANK_START
        self.bank_opens, self.bank_drops = [], []   # times "bank" opened the box / (time, amount) dropped in
        self.far_bank_speech = 0
        self.labels_sent = 0
        self.said = []                       # 0xAD texts

    def apply_penalty(self, why):
        self.penalty = 5
        self.penalty_log.append((time.time(), "apply", why, self.inside))
        self.send(penalty_buff(5))

    def stepped(self):
        """A step that changed our tile (teleports aren't steps: live they never reset it)."""
        self.last_step_t = time.time()
        if not self.penalty:
            return
        self.penalty -= 1
        if self.penalty:
            self.send(penalty_buff(self.penalty))
        else:
            self.penalty_log.append((time.time(), "remove", "steps", self.inside))
            self.send(penalty_remove())

    @property
    def inside(self):
        return self.pos[0] > 5000

    def send(self, pkt):
        self.writer.write(encode_packet(pkt, S2C_KEY))

    def later(self, delay, fn):
        async def go():
            await asyncio.sleep(delay)
            fn()
            await self.writer.drain()
        asyncio.get_running_loop().create_task(go())

    def hurt_self(self, attacker, amount):
        if not self.inside or not self.alive.get(attacker):
            return
        self.hits = max(1, self.hits - amount)
        self.send(swing(attacker, SELF))
        self.send(damage(SELF, amount))
        self.send(hits_pkt(SELF, self.hits, self.hits_max))

    def show_mob(self, serial):
        x, y = self.mob_pos[serial]
        self.send(mob_pkt(serial, x, y, BODIES.get(serial, MONGBAT)))
        self.send(name_pkt(serial, NAMES.get(serial, "a mongbat")))
        self.send(hits_pkt(serial, self.mob_hits[serial], HITS[serial]))

    def update_view(self):
        """Crawl: send a live mobile once it comes within VIEW of us, as the server does."""
        if not self.inside:
            self.in_view.clear()
            return
        for s, alive in self.alive.items():
            near = alive and cheb(self.pos, self.mob_pos[s]) <= VIEW
            if near and s not in self.in_view:
                self.in_view.add(s)
                self.show_mob(s)
            elif not near:
                self.in_view.discard(s)

    def beside(self):
        """A floor tile next to us for a mob to come to (crawl)."""
        x, y = self.pos
        taken = {p for s, p in self.mob_pos.items() if self.alive.get(s)}
        return next((x + dx, y + dy) for dx, dy in DD if (x + dx, y + dy) in CRAWL_FLOOR
                    and (x + dx, y + dy) not in taken)

    def come(self, serial):
        if cheb(self.pos, self.mob_pos[serial]) > 1:
            self.mob_pos[serial] = self.beside()
            self.send(mob_move(serial, *self.mob_pos[serial]))

    def kill(self, serial):
        """In-view death as live (214649): corpse item, 0xAF, 0x1D, 0xFF sub 0xDEAD."""
        self.alive[serial] = False
        self.swingers.pop(serial, None)
        x, y = self.mob_pos[serial]
        self.kill_t[serial] = (time.time(), (x, y))
        corpse = CORPSE[serial]
        self.send(ground_item(corpse, combat.CORPSE_GRAPHIC, MONGBAT, x, y))
        self.send(display_death(serial, corpse))
        self.send(delete(serial))
        self.send(corpse_flags(corpse, serial))
        if serial in GOLD:
            self.corpse_items[corpse] = GOLD[serial]

    def hurt_mob(self, serial, amount):
        if not self.alive.get(serial):
            return
        if self.penalty:
            amount = 1                       # "All damage is reduced to 1."
        if serial == D and self.client_drink_due:
            # D must outlive the scripted client drink (came_in): a runner that kills faster (hotkey-paced casts since
            # 2026-10-17) ended the run on D's kill first, and the cooldown refusal this tests never came
            amount = min(amount, self.mob_hits[serial] - 1)
        self.mob_hits[serial] = max(0, self.mob_hits[serial] - amount)
        self.send(damage(serial, amount))
        self.send(hits_pkt(serial, self.mob_hits[serial], HITS[serial]))
        if self.mob_hits[serial] == 0:
            self.kill(serial)
        elif self.midfight and serial == A:
            self.midfight = False
            self.apply_penalty("mid-fight")
        elif self.recall and serial == D and self.recall_ins == 2 and self.notice_t is None:
            # Bastet attacks hidden: only the server's notice, overhead from our serial as live
            self.notice_t = time.time()
            self.send(says(SELF, "Shackleworth", "Bastet is attacking you!", hue=34))

    # ---- the recall run ----
    def red_appears(self):
        """Visit 1, after A's loot: the red Bastet comes into view 15 tiles east (beyond the 12-tile
        hostile-player rule: only recall mode's 'a red anywhere in view' sees it)."""
        if not self.inside:
            return
        self.red_t = time.time()
        self.send(human_pkt(BASTET, self.pos[0] + 15, self.pos[1], 6, player=True))
        self.send(name_pkt(BASTET, "Bastet"))

    def disarm(self):
        """Live: a cast (a recall by a tome charge too) puts the prismatic staff in the pack."""
        if self.staff_worn:
            self.staff_worn = False
            self.disarms.append(time.time())
            self.send(delete(STAFF))
            self.send(contained(STAFF, STAFF_GRAPHIC, 1, BACKPACK))

    def recall_press(self, button):
        """The tome's row button: 100 the default (Cambria: HOME), 101 Urukton Bluffs. The
        staff goes to the pack at once; inside, more than 8 tiles from GATE the cast is
        refused when it completes (501802), else we land RECALL_S later."""
        dest = {100: HOME, 101: URUK}.get(button)
        if dest is None:
            return
        ok = not (self.inside and cheb(self.pos, GATE) > 8)
        self.recalls.append({"t": time.time(), "button": button, "from": tuple(self.pos), "ok": ok})
        self.disarm()
        self.send(says(SELF, "Shackleworth", "Kal Ort Por", kind=10))
        self.later(RECALL_S, (lambda: self.land(dest)) if ok else (lambda: self.send(cliloc(501802))))

    def land(self, dest):
        self.swingers.clear()
        self.teleport(*dest)
        self.arrivals.append((time.time(), dest))
        self.apply_penalty("recall")         # live: at once after most recalls
        if dest == HOME:
            self.send(human_pkt(BANKER, *BANK_POS, 7))
            return
        self.recall_ins += 1
        self.reentered = time.time()
        if self.recall_ins == 1:
            self.show_mob(A)
        else:                                # D waits beside the fight spot (it swings once attacked)
            self.alive[D] = True
            self.show_mob(D)

    def spawn_pair(self):
        self.spawn_t = time.time()
        for s in (D, E):
            self.alive[s] = True
            self.show_mob(s)
        self.swingers[D] = 8
        self.later(0.4, lambda: self.swingers.__setitem__(E, 8))

    def teleport(self, x, y):
        self.pos = [x, y]
        self.send(self_at(x, y, self.facing))
        if self.crawl:
            self.trace.append((time.time(), x, y))
            self.update_view()

    def came_in(self):
        first = self.reentered is None
        self.reentered = time.time()
        if self.crawl:                       # T went back to its corner while we were out
            self.mob_pos[T] = T_HOME
            self.swingers.clear()
            self.in_view.clear()
            self.update_view()
            return
        self.show_mob(D)                     # E wandered off while we were out: never re-sent
        self.swingers.pop(E, None)
        if not first:
            return
        self.swingers[D] = 2                 # back inside D only grazes us (no leave rule before the hit)

        def client_drinks_then_hit():
            # the player drank a potion in the client (the runner can't know), then D hits
            # hard: below --heal-at, above --leave-at. The runner's own clock says ready,
            # the server refuses (500235)
            self.client_drank_t = time.time()
            self.client_drink_due = False
            self.hurt_self(D, 25)
        ready_at = (self.drinks[-1] + 10.5) if self.drinks else time.time()
        self.client_drink_due = True
        self.later(max(0.5, ready_at - time.time()), client_drinks_then_hit)

    def drink(self):
        """A heal potion double-clicked: refused within 10 s of the last drink (the
        runner's or the client's), else +25 hits, as live (cliloc 1008158 + amount)."""
        now = time.time()
        last = max([t for t in self.drinks + [self.client_drank_t] if t is not None], default=None)
        if last is not None and now - last < 10.0:
            self.refused.append(now)
            self.send(cliloc(500235))
            return
        self.drinks.append(now)
        self.hits = min(self.hits_max, self.hits + 25)
        self.potions -= 1
        self.send(hits_pkt(SELF, self.hits, self.hits_max))
        self.send(cliloc(1008158, "25".encode("utf-16-le")))
        self.send(contained(POTION, 0x0F0C, self.potions, POT_BAG) if self.potions else delete(POTION))

    # ---- packets ----
    def on_packet(self, p):
        self.c2s.append(p)
        self.c2s_t.append(time.time())
        pid = p[0]
        if self.penalty and (pid == 0x05 or (pid == 0xFF and p[3:7] == u32(4)
                                             and parse_packet("c2s", p)["spell_id"] == LIGHTNING)
                             or (pid == 0x6C and parse_packet("c2s", p).get("serial") in self.mob_pos)):
            self.attacks_on.append((time.time(), p))
        if pid == 0x02:
            seq, d = p[2], p[1] & 7
            if d != self.facing:
                self.facing = d
                self.send(bytes([0x22, seq, 0x01]))
                return
            nx, ny = self.pos[0] + DD[d][0], self.pos[1] + DD[d][1]
            if (nx, ny) == EXIT_TILE or (self.inside and (nx, ny) == INSIDE):
                # the exit teleporter denies the step, then moves you; live the arrival tile too
                (self.exit_from if (nx, ny) == EXIT_TILE else self.arrival_steps).append(tuple(self.pos))
                self.exits.append(time.time())
                self.send(b"\x21" + bytes([seq]) + u32(self.pos[0]) + u32(self.pos[1]) + bytes([self.facing]) + u32(0))
                self.swingers.clear()
                self.teleport(*OUTSIDE)
                return
            if self.inside and any(self.alive[s] and self.mob_pos[s] == (nx, ny) for s in self.alive):
                self.send(b"\x21" + bytes([seq]) + u32(self.pos[0]) + u32(self.pos[1]) + bytes([self.facing]) + u32(0))
                return
            if self.crawl and self.inside and (nx, ny) not in CRAWL_FLOOR:     # a wall
                self.walls_hit.append((tuple(self.pos), d))
                self.send(b"\x21" + bytes([seq]) + u32(self.pos[0]) + u32(self.pos[1]) + bytes([self.facing]) + u32(0))
                return
            self.pos = [nx, ny]
            self.send(bytes([0x22, seq, 0x01]))
            self.stepped()
            if self.crawl:
                self.trace.append((time.time(), nx, ny))
                self.update_view()
            if (nx, ny) == (ENTRY[0], ENTRY[1] - 1):    # the entrance: confirm, then the teleport
                self.entries.append(time.time())

                def go_in():
                    self.teleport(*INSIDE)
                    self.came_in()
                self.later(0.1, go_in)
        elif pid == 0x72:
            self.warmode = bool(p[1])
            self.send(warmode_pkt(self.warmode))
        elif pid == 0x05:
            serial = int.from_bytes(p[1:5], "big")
            self.engaged = serial
            self.attack_pos.append(tuple(self.pos))
            if self.recall and serial == D and self.alive[D]:
                self.swingers[D] = 3
            elif self.crawl and self.alive.get(serial) and self.inside:
                self.come(serial)            # mongbats fly in and stay on us; the troll walks up
                self.swingers[serial] = 15 if serial == T else 3
            elif serial == A and A not in self.swingers and self.alive[A]:
                self.mob_pos[A] = (self.fight[0], self.fight[1] - 1)    # flies to us and hits hard once
                self.send(mob_move(A, *self.mob_pos[A]))
                self.hurt_self(A, 30)
                self.swingers[A] = 3
        elif pid == 0xFF and p[3:7] == u32(4):
            f = parse_packet("c2s", p)
            self.casts.append(f["spell_id"])
            self.cast_log.append((f["spell_id"], time.time(), self.inside, self.potions))
            self.disarm()                    # live: 0x1D + 0x25 into the pack right after the request
            if f["spell_id"] == LIGHTNING:
                self.light_t.append(time.time())
                if not self.reagent_refusals:            # the server's count differs from ours
                    self.reagent_refusals.append(time.time())
                    self.send(cliloc(combat.CLILOC_NO_REAGENTS))
                    return
            self.mana -= combat.spell_mana(f["spell_id"])
            self.send(mana_pkt(self.mana, self.mana_max))
            self.cid += 1
            ctype = 2 if f["spell_id"] in (GREATER_HEAL, HEAL) else 1
            self.cursors[self.cid] = (f["spell_id"], ctype)
            cid = self.cid
            self.later(0.3, lambda: self.send(cursor(cid, ctype)))
        elif pid == 0x6C:
            f = parse_packet("c2s", p)
            spell, ctype = self.cursors.pop(f["cursor_id"], (None, None))
            if spell is None:
                return
            esc = actions.target_cancel(f["cursor_id"], 0, ctype)
            if p == esc or f.get("serial") in (0, None):
                self.cancels.append((p, esc))
                return
            if f.get("serial") == SELF:
                want = actions.target_object(f["cursor_id"], SELF, self.pos[0], self.pos[1], 0, BODY, ctype)
            elif f.get("serial") in self.mob_pos:
                x, y = self.mob_pos[f["serial"]]
                want = actions.target_object(f["cursor_id"], f["serial"], x, y, 0, MONGBAT, ctype)
            else:
                want = None
            self.targets.append((spell, p, want, time.time(), self.hits))
            if spell in (GREATER_HEAL, HEAL) and f.get("serial") == SELF:
                self.hits = min(self.hits_max, self.hits + (40 if spell == GREATER_HEAL else 7))
                self.send(hits_pkt(SELF, self.hits, self.hits_max))
            elif spell == LIGHTNING and f.get("serial") in self.alive:
                self.hurt_mob(f["serial"], 40)
        elif pid == 0x06:
            serial = int.from_bytes(p[1:5], "big")
            self.dclicks.append(serial)
            if serial == BACKPACK:
                self.send(open_container(BACKPACK, 0x3C))
            elif serial == UTOME and self.recall:
                self.tome_opens += 1
                self.gump_n += 1
                self.send(gump(self.gump_n, escape_mod.RUNETOME_GUMP, TOME_LAYOUT, TOME_LINES))
            elif serial == POT_BAG:
                self.send(open_container(POT_BAG, 0x3D))
            elif serial == POTION:
                self.drink()
            elif serial in self.corpse_items:
                self.send(open_container(serial, 0x09))
                g, n = self.corpse_items[serial]
                self.send(contained(g, combat.GOLD_GRAPHIC, n, serial))
                if serial == CORPSE[A] and not self.staff and self.loot_hit_t is None:
                    # live 2026-10-03: hits fell below --heal-at while looting, and the runner
                    # left without a drink; here a hit to 70 (below 75 %, above 60 %) as it loots
                    self.loot_hit_t = time.time()
                    self.hits = min(self.hits, 70)
                    self.send(hits_pkt(SELF, self.hits, self.hits_max))
        elif pid == 0xB1 and self.recall:
            f = parse_packet("c2s", p)
            if f["serial"] == self.gump_n:
                self.recall_press(f["button_id"])
        elif pid == 0x09 and self.recall and int.from_bytes(p[1:5], "big") == BANKER:
            self.labels_sent += 1                        # the click label, as the server says it
            self.send(says(BANKER, "Jon", "Jon the banker", kind=6))
        elif pid == 0xAD:
            text = parse_packet("c2s", p).get("text")
            self.said.append(text)
            if self.recall and text == "bank":
                if self.inside or cheb(self.pos, BANK_POS) > 12:
                    self.far_bank_speech += 1
                    return
                self.bank_opens.append(time.time())
                self.send(equip(BANKBOX, 0x0E7C, 0x1D))
                self.send(b"\x24" + u32(BANKBOX) + bytes.fromhex("0000004a007d"))
                self.send(contained(BANK_PILE, combat.GOLD_GRAPHIC, self.bank_gold, BANKBOX))
        elif pid == 0x07:
            self.lifted = parse_packet("c2s", p)
            if self.lifted["serial"] == STAFF:
                self.staff_lift = p
                self.send(delete(STAFF))
        elif pid == 0x13:
            f = parse_packet("c2s", p)
            self.rearms.append((time.time(), self.staff_lift, p))
            if f["serial"] == STAFF and self.staff_lift is not None and f["layer"] == 2:
                self.staff_worn, self.staff_lift = True, None
                self.send(equip(STAFF, STAFF_GRAPHIC, 2))
        elif pid == 0x08:
            f = parse_packet("c2s", p)
            lf, self.lifted = self.lifted, None
            if self.recall and f["container"] == BANKBOX:
                if lf is None or lf["serial"] != PACK_GOLD or not self.bank_opens or self.inside:
                    self.drops_refused += 1
                    return
                self.bank_drops.append((time.time(), self.pack_gold))
                self.bank_gold += self.pack_gold                  # RunUO merges the pile
                self.pack_gold = 0
                self.send(delete(PACK_GOLD))
                self.send(contained(BANK_PILE, combat.GOLD_GRAPHIC, self.bank_gold, BANKBOX))
                return
            corpse = next((c for c, (g, _) in self.corpse_items.items() if lf and g == lf["serial"]), None)
            if corpse is None or f["serial"] != lf["serial"] or f["container"] != BACKPACK:
                self.drops_refused += 1
                return
            g, n = self.corpse_items.pop(corpse)
            self.looted[corpse] = n
            self.pack_gold += n                                   # RunUO merges the pile
            self.send(delete(g))
            self.send(contained(PACK_GOLD, combat.GOLD_GRAPHIC, self.pack_gold, BACKPACK))
            if corpse == CORPSE[A]:
                self.loot_a_t = time.time()
                if self.recall:
                    self.later(1.0, self.red_appears)
                else:
                    self.later(2.0, self.spawn_pair)

    async def ticker(self):
        """Mobs swing at us (0x2F + damage) about every 0.8 s; we melee the engaged mob
        when adjacent in war mode (10 a hit)."""
        n = 0
        while True:
            await asyncio.sleep(0.4)
            n += 1
            if self.writer is None:
                continue
            if self.inside and n % 2 == 0:
                for s, dmg in list(self.swingers.items()):
                    if self.crawl and s != T:
                        self.come(s)                    # a mongbat keeps up with us
                    if self.crawl and s == T and cheb(self.pos, self.mob_pos[T]) > 1:
                        continue                        # the troll only hits what stands next to it
                    self.hurt_self(s, dmg)
            if self.crawl and self.m2_t is None and self.reentered and M1 in self.kill_t and self.inside:
                self.m2_t = time.time()                 # M2 comes once we are back in and M1 is dead
                self.alive[M2] = True
                self.update_view()
            if self.inside and n % 3 == 0 and self.warmode and self.engaged and self.alive.get(self.engaged) \
                    and cheb(self.pos, self.mob_pos[self.engaged]) <= 1:
                self.hurt_mob(self.engaged, self.melee)
            if self.still_after and not self.penalty and time.time() - self.last_step_t >= self.still_after:
                self.apply_penalty("still")
            await self.writer.drain()

    async def handle(self, reader, writer):
        await reader.readexactly(5)
        self.writer = writer
        writer.write(PRELUDE)
        self.send(login_pkt(*self.pos))
        for token in (5, 6, 7, 8):
            self.send(seed_pkt(token))
        self.send(self_at(*self.pos))
        self.send(equip(BACKPACK, 0x0E75, 0x15))
        if self.staff:
            self.send(equip(STAFF, STAFF_GRAPHIC, 2))
        self.send(contained(PACK_GOLD, combat.GOLD_GRAPHIC, self.pack_gold, BACKPACK))
        self.send(contained(POT_BAG, 0x0E76, 1, BACKPACK))
        self.send(contained(POTION, 0x0F0C, self.potions, POT_BAG))
        self.send(contained(REG_BAG, 0x0E76, 1, BACKPACK))
        for i, g in enumerate(REGS):
            self.send(contained(REG_BAG + 1 + i, g, 20, REG_BAG))
        self.send(hits_pkt(SELF, self.hits, self.hits_max))
        self.send(mana_pkt(self.mana, self.mana_max))
        if self.recall:                                # in town: the banker by the rune, the tome in the pack
            self.send(human_pkt(BANKER, *BANK_POS, 7))
            self.send(contained(UTOME, 0x71AF, 1, BACKPACK))
        elif self.crawl:
            self.update_view()
        else:
            for s in (A, S):
                self.show_mob(s)
            self.send(swing(S, SELF))                      # S was on us...
            self.alive[S] = False                          # ...and someone else killed it: 0xDEAD only
            self.send(ground_item(CORPSE[S], combat.CORPSE_GRAPHIC, MONGBAT, *self.mob_pos[S]))
            self.send(corpse_flags(CORPSE[S], S))
        self.apply_penalty("login")                    # live: on at every login
        await writer.drain()
        buf = bytearray()
        while True:
            d = await reader.read(65536)
            if not d:
                break
            buf += bytes(b ^ C2S_KEY for b in d)
            while buf:
                n = packet_length(bytes(buf), overrides=C2S_OVERRIDES)
                if n <= 0 or n > len(buf):
                    break
                self.on_packet(bytes(buf[:n]))
                del buf[:n]
            await writer.drain()


def state_req(req):
    import socket
    with socket.create_connection(("127.0.0.1", STATE_PORT), timeout=5) as s:
        s.sendall((json.dumps(req) + "\n").encode())
        return json.loads(s.makefile("rb").readline())


def refs(p):
    """The entity serial a combat/loot C2S packet is about, else None."""
    pid = p[0]
    if pid in (0x05, 0x06, 0x07, 0x09):
        return int.from_bytes(p[1:5], "big")
    if pid == 0x34:
        return int.from_bytes(p[6:10], "big")
    if pid == 0x6C:
        return parse_packet("c2s", p).get("serial")
    return None


def check_staff(world, text, rc):
    """The arcane-staff run (World(staff=True)): Shackleworth's prismatic staff, Arcane /
    Magery below 80 (the sim sends no skills), so a cast puts it in the pack (live
    2026-10-03: 0x1D + 0x25 right after the cast request)."""
    print("== arcane staff in hand ==")
    check("staff run: exited 0 after 2 kills, outside", rc == 0 and "hunt complete: 2 kill(s)" in text
          and not world.inside, f"rc {rc}")
    check("no attack spell with the staff in hand (melee: its Arcane Buildup is the damage)",
          not world.light_t and "no attack spell" in text, str(world.light_t))
    inside_heals = [(t, p) for s, t, inside, p in world.cast_log if s in (HEAL, GREATER_HEAL) and inside and p]
    check("inside, no heal spell while a heal potion is in the pack (potions first)", not inside_heals,
          str(inside_heals))
    outside = [t for s, t, inside, p in world.cast_log if not inside]
    check("outside, heal spells while resting: the cast put the staff in the pack", outside and world.disarms
          and any(d >= outside[0] for d in world.disarms), f"casts out {outside} disarms {world.disarms}")
    want = (actions.lift(STAFF, 1), actions.equip_request(STAFF, 2, SELF))
    rearm = [t for t, lift, eq in world.rearms if (lift, eq) == want]
    check("re-equipped after the rest, before going back in: the stock lift + drag pause + 0x13 on layer 2 "
          "(combat.equip_packets, as `ctl act equip`)",
          world.entries and rearm and world.disarms and any(world.disarms[-1] < t < world.entries[0] for t in rearm)
          and all((lift, eq) == want for t, lift, eq in world.rearms),
          f"rearms {[(t, lift.hex(), eq.hex()) for t, lift, eq in world.rearms]} entries {world.entries}")
    check("the staff is worn at the end", world.staff_worn)


def check_fight(world, text, rc, rows, js):
    """The fight-spot run (World(fight=FIGHT), --fight-spot): the mobs come at FIGHT, 6
    tiles SE of the exit spot; the arrival tile INSIDE, on the straight route, is an exit
    teleporter as live, known to the memory store's `teleporters` table."""
    print("== fight spot ==")
    check("fight-spot run: exited 0 after 2 kills, outside", rc == 0 and "hunt complete: 2 kill(s)" in text
          and not world.inside, f"rc {rc} at {world.pos}")
    check("every attack sent standing on the fight spot (walked there on each visit)",
          world.attack_pos and all(p == FIGHT for p in world.attack_pos), str(world.attack_pos))
    threat = [j for j in js if j["kind"] == "threat"]
    check("the two-attacker rule fired at the fight spot; both leaves walked back to the spot, then the exit step",
          len(threat) == 1 and threat[0]["data"]["why"].startswith("2 attackers")
          and world.exit_from == [SPOT, SPOT] and len(world.entries) == 1,
          f"exits from {world.exit_from} entries {len(world.entries)} {str(threat)[:200]}")
    check("never stepped onto the arrival tile (a known teleporter: the Mover routes around it)",
          not world.arrival_steps, str(world.arrival_steps))
    check("both corpses looted at the fight spot", world.looted == {CORPSE[A]: 21, CORPSE[D]: 23}, str(world.looted))
    ok = len(rows) == 2 and all(r["spot"] == list(SPOT) and r["fight_spot"] == list(FIGHT) and r["route_steps"] >= 6
                                and r["leave_at"] == round(min(0.60 + 0.004 * r["route_steps"], 0.70), 3)
                                for r in rows)
    check("episode rows: the spot, the fight spot, the route back (>= 6 steps) and --leave-at + 0.004 per step",
          ok, str([{k: r.get(k) for k in ("spot", "fight_spot", "route_steps", "leave_at")} for r in rows]))


def check_penalty(world, text, rows, name, fight=False):
    """The Stationary Penalty in every run (World.penalty_*): on at login as live. The
    fight-spot run also gets it once more when we first hurt A, and after 14 s without a
    step (live 300 s) while the runner repositions after at most 6 (--reposition-s 6)."""
    print(f"== stationary penalty ({name}) ==")
    log = world.penalty_log
    applies = [(t, why) for t, kind, why, inside in log if kind == "apply"]
    removes = [t for t, kind, why, inside in log if kind == "remove"]
    attacks = [t for p, t in zip(world.c2s, world.c2s_t) if p[0] == 0x05]
    check("on at login; walked off (the 5th step removed it) before the first attack",
          applies and applies[0][1] == "login" and removes and attacks and removes[0] < attacks[0],
          f"log {log} first attack {attacks[:1]}")
    check("no attack (0x05, a Lightning cast, a target on a mob) sent while it was on",
          not world.attacks_on, str([(t, p.hex()) for t, p in world.attacks_on][:3]))
    check("no teleporter stepped on: the exit tile only from the spot when leaving (2), never the arrival tile",
          not world.arrival_steps and world.exit_from == [SPOT, SPOT], f"exits from {world.exit_from} "
          f"arrival steps {world.arrival_steps}")
    took = [int(n) for n in re.findall(r"Stationary Penalty cleared after (\d+) step", text)]
    check("one clear walked by the runner (at the spot: the login one; at the fight spot the walk there "
          "clears that, the mid-fight one): the 5 steps + 1, out and back; the rows count it",
          len(took) == 1 and took[0] >= 6 and sum(r.get("stationary_clears") or 0 for r in rows) == 1,
          f"took {took} rows {[r.get('stationary_clears') for r in rows]}")
    if fight:
        mid = [t for t, why in applies if why == "mid-fight"]
        after = [r for r in removes if mid and r > mid[0]]
        nxt = [t for p, t in zip(world.c2s, world.c2s_t) if mid and t > mid[0] and (
            p[0] == 0x05 or (p[0] == 0x6C and refs(p) in world.mob_pos)
            or (p[0] == 0xFF and p[3:7] == u32(4) and parse_packet("c2s", p)["spell_id"] == LIGHTNING))]
        check("mid-fight (we first hurt A): walked off at once, removed before our next attack",
              mid and after and nxt and after[0] < nxt[0], f"applied {mid} removed {after} next attack {nxt[:1]}")
        still = [(t, why, inside) for t, kind, why, inside in log if kind == "apply" and why == "still" and inside]
        n = sum(r.get("repositions") or 0 for r in rows)
        check("standing still inside, it repositioned before the penalty (never applied inside); rows count it",
              not still and n >= 1, f"still applies inside {still} repositions {n}")


AREAS = {"hall": HALL, "north corridor": NORTH, "R1": R1, "west corridor": WEST, "R2": R2}


def area_of(p):
    return next((name for name, tiles in AREAS.items() if tuple(p) in tiles), None)


def seed_floor(store):
    """The crawl run's floor in the store's walk memory (as if walked before): every step
    between floor tiles confirmed, every step into a wall denied (the runner plans with
    --no-map, so the crawl's floor comes from walk memory)."""
    t, rows = time.time() - 3600, []
    for x, y in CRAWL_FLOOR:
        for d, (dx, dy) in enumerate(DD):
            n = (x + dx, y + dy)
            if n in (EXIT_TILE, INSIDE):
                continue
            rows.append((0, x, y, 0, d, 1 if n in CRAWL_FLOOR else 0, t))
    memory._upsert_walk(store.con.cursor(), rows)
    store.con.commit()


def check_crawl(world, text, rc, rows, js, evs):
    """The crawl run (World(crawl=True), --crawl): patrol through the rooms, R2 with no zone
    to open first, the troll fled from deep in R2 and avoided afterwards, an area left
    as depleted, the survival leave walked back to the exit spot."""
    print("== crawl ==")
    check("crawl run: exited 0 after 2 kills, outside", rc == 0 and "hunt complete: 2 kill(s)" in text
          and not world.inside, f"rc {rc} at {world.pos}")
    seen = {area_of((x, y)) for t, x, y in world.trace} - {None}
    wps = set(re.findall(r"patrol to \((\d+), (\d+)\): route", text))
    check("patrolled waypoint to waypoint (>= 4) through the hall, both corridors and both rooms",
          seen == set(AREAS) and len(wps) >= 4, f"areas {sorted(seen)} waypoints {sorted(wps)}")
    fought = {area_of(p) for p in world.attack_pos}
    check("fought where it met them (attacks in >= 2 areas), not on one spot", len(fought) >= 2, str(fought))
    opened = [e for e in evs if e["kind"] == "crawl_zone" and e["data"].get("open")]
    deep = [t for t, x, y in world.trace if (x, y) in R2]
    check("room R2 (deep) entered in the first visit, with no zone opened first: every zone is open from the start",
          not opened and deep and world.exits and deep[0] < world.exits[0],
          f"opened {[e['t'] for e in opened]} first in R2 {deep[:1]} exits {world.exits}")
    at_t = [t for p, t in zip(world.c2s, world.c2s_t) if refs(p) == T]
    check("the troll fought in the first visit only", at_t and world.exits and all(t < world.exits[0] for t in at_t),
          f"troll packets {at_t[:3]}.. exits {world.exits}")
    fled = [e for e in evs if e["kind"] == "fight" and "troll" in (e["data"].get("name") or "")]
    check("its fight recorded as fled (job event), and the crawl learned to avoid it",
          [e["data"]["outcome"] for e in fled] == ["fled"] and "crawl: avoiding troll" in text, str(fled)[:300])
    back = [(x, y) for t, x, y in world.trace if world.reentered and t > world.reentered]
    closest = min((cheb(p, T_HOME) for p in back), default=None)
    check("back inside, the troll was never in reach (routes and areas kept away from it)",
          back and closest is not None and closest > 2 and not any(
              t > world.reentered for t in at_t), f"closest {closest}")
    lines = text.splitlines()
    dep = next((i for i, ln in enumerate(lines) if "depleted (" in ln), None)
    m = re.search(r"area \((\d+), (\d+)\) depleted", lines[dep]) if dep is not None else None
    nxt = next((re.search(r"patrol to \((\d+), (\d+)\): route", ln) for ln in lines[dep + 1:]
                if "patrol to" in ln and ": route" in ln), None) if dep is not None else None
    check("an area where a kill came, then nothing for --crawl-depleted-s, left as depleted for another one",
          m and nxt and nxt.groups() != m.groups() and any(r.get("crawl", {}).get("depleted") for r in rows),
          f"{lines[dep] if dep is not None else None} next {nxt and nxt.groups()}")
    leaves = [e for e in evs if e["kind"] == "leave"]
    threat = [j for j in js if j["kind"] == "threat"]
    first = leaves[0] if leaves else None
    check("the survival leave from deep in R2: >= 20 route steps out, --leave-at raised, a threat juncture, the walk "
          "back to the exit spot, then the exit step (never the arrival tile)",
          first and area_of((first["x"], first["y"])) == "R2" and first["data"]["route_steps"] >= 20
          and len(threat) == 1 and world.exit_from == [SPOT, SPOT] and not world.arrival_steps
          and rows and rows[0]["route_steps"] >= 20 and rows[0]["leave_at"] > 0.6,
          f"leave {first and (first['x'], first['y'], first['data'].get('route_steps'))} exits {world.exit_from} "
          f"rows {[(r.get('route_steps'), r.get('leave_at')) for r in rows]}")
    kills = [e["data"] for e in evs if e["kind"] == "fight" and e["data"]["outcome"] == "kill"]
    check("M1 and M2 killed and looted (20 + 22 gold); their fights recorded with time and zone",
          world.looted == {CORPSE[M1]: 20, CORPSE[M2]: 22}
          and sorted(k["serial"] for k in kills) == [f"0x{M1:08X}", f"0x{M2:08X}"]
          and all(k["fight_s"] > 0 and k.get("zone") == 1 for k in kills), f"{world.looted} {kills}")
    c = [r.get("crawl") or {} for r in rows]
    check("episode rows carry the crawl block: dungeon level 1, troll avoided, zone time, the survival leave, and the "
          "waypoints hunted with their times (the next run's 'hunted longest ago')",
          len(rows) == 2 and "troll" in c[0].get("avoided", {}) and c[0].get("floor") == 1
          and sum(v.get("leaves", 0) for v in c[0]["zones"].values()) == 1
          and sum(v.get("s", 0) for r in c for v in r.get("zones", {}).values()) > 0
          and len(c[0].get("hunted", {})) >= 3 and all(re.fullmatch(r"\d+,\d+", k) and v > 1.7e9
                                                       for k, v in c[0]["hunted"].items()), str(c)[:500])


PK_WAIT = 2.0             # the recall run's --pk-wait


def check_recall(world, text, rc, rows, js, evs):
    """The recall run (World(recall=True), --enter-recall / --leave-recall / --bank-gold;
    the scenario above the constants): in by the tome's Urukton row, out at once from a
    red in view and from "Bastet is attacking you!", the refused recall walked to the
    arrival, the gold banked at home, back in after --pk-wait, the staff back in hand and
    the Stationary Penalty walked off after every recall before any attack."""
    print("== recall in, recall out ==")
    c2s, ts = world.c2s, world.c2s_t
    check("recall run: exited 0 after 2 kills, at home", rc == 0 and "hunt complete: 2 kill(s)" in text
          and tuple(world.pos) == HOME, f"rc {rc} at {world.pos}")
    presses = [(r["button"], r["ok"]) for r in world.recalls]
    check("tome presses: in by row 'Urukton Bluffs' (101), home by the default (100); one home refused",
          presses == [(101, True), (100, False), (100, True), (101, True), (100, True), (101, True), (100, True)],
          str(world.recalls))
    refused = [r for r in world.recalls if not r["ok"]]
    home_ok = [r for r in world.recalls if r["button"] == 100 and r["ok"]]
    check("the refused recall was cast at the fight spot (> 8 tiles from the gate); every recall home that "
          "landed went out within 1 tile of the arrival (the recall spot)",
          refused and cheb(refused[0]["from"], GATE) > 8
          and all(cheb(r["from"], URUK) <= 1 for r in home_ok), str(world.recalls))
    attack = [t for p, t in zip(c2s, ts) if p[0] == 0x05 or (p[0] == 0x6C and refs(p) in world.mob_pos)]
    homes = [t for t, d in world.arrivals if d == HOME]
    ins = [t for t, d in world.arrivals if d == URUK]
    dclick_tome = [t for p, t in zip(c2s, ts) if p[0] == 0x06 and refs(p) == UTOME]
    red = world.red_t
    first = next((t for t in dclick_tome if red and t > red), None)
    check("red in view: the tome double-clicked within 1.5 s; no attack after it until home",
          red and first and first - red < 1.5 and homes
          and not [t for t in attack if red < t < homes[0]], f"red {red} tome {first} home {homes[:1]}")
    note = world.notice_t
    steps = [t for p, t in zip(c2s, ts) if p[0] == 0x02]
    moved = next((t for t in steps + dclick_tome if note and t > note), None)
    home2 = next((t for t in homes if note and t > note), None)
    check("'Bastet is attacking you!' (no one in view): moving within 1 s (to the recall spot, refused near "
          "there before), home by recall, no attack in between",
          note and moved and moved - note < 1.0 and home2
          and not [t for t in attack if note < t < home2], f"notice {note} moved {moved} home {home2}")
    check("back in only after --pk-wait at home each time",
          len(ins) == 3 and len(homes) == 3 and all(ins[i + 1] - homes[i] >= PK_WAIT - 0.2 for i in range(2)),
          f"in {ins} home {homes}")
    arm = [t for t, lift, eq in world.rearms if lift is not None]
    ok = all(any(i < t < nxt for t in arm) for i in ins
             for nxt in [next((a for a in attack if a > i), None)] if nxt is not None)
    check("every recall with the staff in hand knocked it into the pack; after each arrival in it was "
          "re-equipped before the first attack", len(world.disarms) >= len(ins) and ok and world.staff_worn,
          f"disarms {len(world.disarms)} rearms {arm} arrivals {ins}")
    applied = [t for t, kind, why, inside in world.penalty_log if kind == "apply" and why == "recall" and inside]
    removed = [t for t, kind, why, inside in world.penalty_log if kind == "remove" and inside]
    check("the Stationary Penalty after each recall in was walked off before the first attack; no attack while on",
          len(applied) == 3 and not world.attacks_on
          and all(any(a < r < (next((x for x in attack if x > a), 1e18)) for r in removed) for a in applied),
          f"applied {applied} removed {removed} attacks_on {len(world.attacks_on)}")
    check("A and D looted; the gold banked twice by saying 'bank' next to the banker found by a click: "
          f"100 + 21, then 23; the box holds {BANK_START} + 144",
          world.looted == {CORPSE[A]: 21, CORPSE[D]: 23} and [a for _, a in world.bank_drops] == [121, 23]
          and world.bank_gold == BANK_START + 144 and len(world.bank_opens) == 2 and world.far_bank_speech == 0
          and world.labels_sent >= 1 and world.said == ["bank", "bank"] and world.drops_refused == 0,
          f"looted {world.looted} drops {world.bank_drops} box {world.bank_gold} said {world.said}")
    banks = [e["data"] for e in evs if e["kind"] == "bank"]
    check("job events `bank`: amounts 121, 23; the box's gold after each",
          [(b["amount"], b["box_gold"]) for b in banks] == [(121, BANK_START + 121), (23, BANK_START + 144)],
          str(banks))
    legs = [(e["data"]["leg"], e["data"]["ok"], e["data"].get("failure")) for e in evs if e["kind"] == "travel"]
    check("job events `travel`: in, home refused ('restricted', cliloc 501802), home, in, home, in, home",
          legs == [("in", True, None), ("home", False, "restricted"), ("home", True, None), ("in", True, None),
                   ("home", True, None), ("in", True, None), ("home", True, None)], str(legs))
    threat = [j for j in js if j["kind"] == "threat"]
    check("two urgent `threat` junctures: the red in view, the server's notice",
          [j["severity"] for j in threat] == ["urgent", "urgent"]
          and "red player Bastet in view at 15 tiles" in threat[0]["data"]["why"]
          and "Bastet is attacking" in threat[1]["data"]["why"], str([j["summary"] for j in threat]))
    leaves = [e["data"] for e in evs if e["kind"] == "leave"]
    check("leave events carry the recall: the first refused at the fight spot then landed, the others walked first",
          len(leaves) == 3 and leaves[0]["recall"]["ok"] and leaves[0]["recall"]["refused"]["failure"] == "restricted"
          and leaves[1]["recall"]["walked_first"] and leaves[2]["recall"]["walked_first"],
          str([lv.get("recall") for lv in leaves]))
    check("three visit rows: kills 1, 0, 1; spot = the arrival, fight spot as given",
          [r["kills"] for r in rows] == [1, 0, 1] and all(r["spot"] == list(URUK) and r["fight_spot"] == list(U_FIGHT)
                                                         for r in rows),
          str([{k: r.get(k) for k in ("kills", "spot", "fight_spot", "ended")} for r in rows]))


async def main(staff=False, fight=None, crawl=False, recall=False, pause=False):
    os.makedirs(LOGDIR, exist_ok=True)
    for f in os.listdir(LOGDIR):
        os.remove(os.path.join(LOGDIR, f))
    tmp = tempfile.mkdtemp()
    db = os.path.join(tmp, "harness.db")
    store = memory.Memory(db)
    # live: the NPD arrival tile is itself an exit teleporter, learned by walking onto it
    store.teleporter_record(0, INSIDE[0], INSIDE[1], 0, 1912, 2556, -20)
    if crawl:
        seed_floor(store)
    store.close()

    if recall:
        world = World(staff=True, fight=U_FIGHT, recall=True)
    else:
        world = World(staff=staff, fight=fight, still_after=14 if fight else None, midfight=bool(fight), crawl=crawl)
    server = await asyncio.start_server(world.handle, "127.0.0.1", UPSTREAM_PORT)
    ticker = asyncio.create_task(world.ticker())
    proxy = subprocess.Popen(
        [PY, f"{ROOT}/harness/proxy.py", "--listen-port", str(PROXY_PORT),
         "--upstream-host", "127.0.0.1", "--upstream-port", str(UPSTREAM_PORT),
         "--control-port", str(CONTROL_PORT), "--state-port", str(STATE_PORT), "--logdir", LOGDIR,
         "--memory-db", db],
        stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    try:
        await asyncio.sleep(1.0)
        reader, writer = await asyncio.open_connection("127.0.0.1", PROXY_PORT)
        writer.write(bytes.fromhex("ef0000000c"))
        await writer.drain()

        async def drain_client():
            while await reader.read(65536):
                pass
        drainer = asyncio.create_task(drain_client())
        await asyncio.sleep(1.0)
        before = state_req({"op": "state", "since": 1 << 62})["world"]
        runner_out = os.path.join(LOGDIR, "runner.out")
        with open(runner_out, "wb") as fh:
            runner = await asyncio.create_subprocess_exec(
                PY, f"{ROOT}/harness/loop_hunt.py", "--kills", "2", "--timeout", "240" if crawl or recall else "150",
                *(["--leave-at", "0.4"] if staff else []),
                *(["--fight-spot", str(fight[0]), str(fight[1]), "--reposition-s", "6"] if fight else []),
                *(["--crawl", "--pull-range", "8", "--target-name", "", "--crawl-depleted-s", "4", "--crawl-dwell", "2"]
                  if crawl else []),
                *(["--enter-recall", f"0x{UTOME:08X}", "--enter-rune", "Urukton Bluffs",
                   "--leave-recall", f"0x{UTOME:08X}", "--fight-spot", str(U_FIGHT[0]), str(U_FIGHT[1]),
                   "--bank-gold", "1", "--pk-wait", str(PK_WAIT),
                   # the mock server has no Aspect Mastery menu, its pack no trapped pouch
                   "--no-armor-aspect", "--no-pouch-check"] if recall else []),
                "--gheal-min-missing", str(GHEAL_MIN),
                "--control-port", str(CONTROL_PORT), "--state-port", str(STATE_PORT), "--memory", db,
                "--entry", str(ENTRY[0]), str(ENTRY[1]), "0",
                "--human", "normal", "--seed", "7", "--human-fast", "0.2", "--no-map",
                stdout=fh, stderr=asyncio.subprocess.STDOUT)
            try:
                if pause:
                    # the user takes over mid-fight: the gate paused right after the first attack
                    t0 = time.monotonic()
                    while not any(p[0] == 0x05 for p in world.c2s) and time.monotonic() - t0 < 60 \
                            and runner.returncode is None:
                        await asyncio.sleep(0.05)
                    state_req({"op": "gate", "action": "pause"})
                    paused_t = time.monotonic()
                    await asyncio.sleep(0.3)      # what the gate let through just before the pause reaches the server
                    paused_at = len(world.c2s)
                await asyncio.wait_for(runner.wait(), timeout=60 if pause else 300 if crawl or recall else 200)
                ended_t = time.monotonic()
            except TimeoutError:
                runner.kill()
                await runner.wait()
                ended_t = time.monotonic()
        text = open(runner_out, encoding="utf-8", errors="replace").read()
        print("---- runner output ----\n" + text + "-----------------------")
        after = state_req({"op": "state", "since": 1 << 62})["world"]
        writer.close()
        drainer.cancel()
        ticker.cancel()

        await asyncio.sleep(1.0)
        store = memory.Memory(db)
        rows = store.episodes("hunt")
        js = store.junctures()
        evs = store.job_events("hunt")
        log = [json.loads(ln) for f in os.listdir(LOGDIR) if f.endswith(".jsonl")
               for ln in open(os.path.join(LOGDIR, f), encoding="utf-8")]
        srcs = {e.get("src") for e in log if e.get("dir") == "c2s"}
        c2s = world.c2s
        if recall:
            import known_pks
            pks = known_pks.load(store)
            check("'Bastet is attacking you!': Bastet a known PK from now on (the runner's pk mark in the store)",
                  "bastet" in pks and pks["bastet"].get("source") == "runner", str(pks))
            check_recall(world, text, runner.returncode, rows, js, evs)
            return
        if pause:
            took = ended_t - paused_t
            check("gate paused mid-fight: the run ends at once (exit 1, 'the agent gate was paused')",
                  runner.returncode == 1 and "stopped: the agent gate was paused" in text and took < 15,
                  f"rc {runner.returncode} {took:.1f} s after the pause")
            check("...nothing more sent after the pause", len(world.c2s) == paused_at,
                  str([p.hex() for p in world.c2s[paused_at:]][:5]))
            check("...and the visit row is written", len(rows) == 1 and rows[0].get("ended") == "stopped", str(rows))
            return
        check_penalty(world, text, rows, "crawl" if crawl else "fight spot" if fight else "staff" if staff
                      else "default", fight=bool(fight))
        if staff:
            check_staff(world, text, runner.returncode)
            return
        if fight:
            check_fight(world, text, runner.returncode, rows, js)
            return
        if crawl:
            check_crawl(world, text, runner.returncode, rows, js, evs)
            return

        check("runner exited 0 after 2 kills, outside",
              runner.returncode == 0 and "hunt complete: 2 kill(s)" in text and not world.inside,
              f"rc {runner.returncode} at {world.pos}")
        check("S (died to someone else: 0xDEAD only) left the live world model before the run",
              f"0x{S:08X}" not in before["mobiles"] and f"0x{S:08X}" not in (before.get("swings") or {}),
              str(sorted(before["mobiles"])))
        check("never a packet at the dead mongbat S, nor at its corpse",
              not [p.hex() for p in c2s if refs(p) in (S, CORPSE[S])])
        i = next((k for k, p in enumerate(c2s) if p[0] == 0x05), None)
        check("first attack: war mode on, then the stock 0x34 + 0x05 on A (combat.attack_packets), back to back",
              i is not None and c2s[i - 1] == actions.status_request(A) and c2s[i] == actions.attack(A)
              and actions.war_mode(True) in c2s[:i - 1]
              and world.c2s_t[i] - world.c2s_t[i - 1] < 0.05, str([p.hex() for p in c2s[max(0, (i or 0) - 3):(i or 0) + 1]]))
        att_a = [k for k, p in enumerate(c2s) if p == actions.attack(A)]
        check("A re-attacked once when it came adjacent, without 0x34 (status request still outstanding)",
              len(att_a) == 2 and c2s[att_a[1] - 1] != actions.status_request(A), str(att_a))
        casts = [p for p in c2s if p[0] == 0xFF and p[3:7] == u32(4)]
        spells = (actions.cast_spell(LIGHTNING), actions.cast_spell(GREATER_HEAL), actions.cast_spell(HEAL))
        check("casts are the stock 0xFF sub 4 for Lightning, Heal and Greater Heal",
              casts and all(p in spells for p in casts) and LIGHTNING in world.casts, str(world.casts))
        light = [(p, w) for s, p, w, t, h in world.targets if s == LIGHTNING]
        heals = [(s, p, w, t, h) for s, p, w, t, h in world.targets if s in (GREATER_HEAL, HEAL)]
        check("every Lightning 0x6C byte-equal to target_object on the mob's current tile (harmful cursor)",
              light and all(p == w for p, w in light), str([(p.hex(), w and w.hex()) for p, w in light][:3]))
        check("every heal spell's 0x6C on self byte-equal (beneficial cursor)",
              heals and all(p == w for s, p, w, t, h in heals), str([(p.hex(), w and w.hex()) for s, p, w, t, h in heals]))
        ref_t = world.reagent_refusals[0] if world.reagent_refusals else None
        check("Lightning answered 'more reagents needed' (502630): not cast again that visit, cast again after "
              "re-entering",
              ref_t is not None and world.exits and world.reentered
              and not [t for t in world.light_t if ref_t < t < world.exits[0]]
              and [t for t in world.light_t if t > world.reentered],
              f"refused {world.reagent_refusals} lightning {world.light_t} exits {world.exits} in {world.reentered}")
        chosen = [(m.group(1), int(m.group(2))) for m in re.finditer(r"\b(greater heal|heal): (\d+) -> ", text)]
        check("each heal spell by the missing hits when chosen: Greater Heal from --gheal-min-missing, else Heal",
              chosen and all((name == "greater heal") == (100 - h >= GHEAL_MIN) for name, h in chosen),
              str(chosen))
        check("any cursor the runner dropped (the leave rule fired while aiming) got the stock Esc 0x6C",
              all(p == esc for p, esc in world.cancels), str([(p.hex(), esc.hex()) for p, esc in world.cancels]))
        first_cast = next((t for s, p, w, t, h in heals), None)
        check("in the fight, the first heal after A's 30-point hit is a potion (+25), not a spell",
              world.drinks and world.exits and world.drinks[0] < world.exits[0]
              and (first_cast is None or world.drinks[0] < first_cast), f"drinks {world.drinks} heals {heals[:1]}")
        check("the potion double-clicked where it sits, its bag never opened (the user's Razor 'Drink Heal Potion')",
              POTION in world.dclicks and POT_BAG not in world.dclicks,
              str([hex(s) for s in world.dclicks]))
        lt_, la = world.loot_hit_t, world.loot_a_t
        check("hit below --heal-at while looting A: a heal (potion or spell) before the gold is taken",
              lt_ is not None and la is not None
              and (any(lt_ < t < la for t in world.drinks) or any(lt_ < t < la for s, p, w, t, h in heals)),
              f"hit {lt_} gold {la} drinks {world.drinks} heals {[t for s, p, w, t, h in heals]}")
        check("no potion double-clicked again within 10 s of a drink (the runner's own clock)",
              all(b - a >= 10.0 for a, b in zip(world.drinks, world.drinks[1:]))
              and not [t for t in world.refused if any(0 <= t - d < 10.0 for d in world.drinks)],
              f"drinks {world.drinks} refused {world.refused}")
        out_pots = [t for t in world.drinks + world.refused if world.exits[0] < t < world.entries[0]] \
            if world.exits and world.entries else None
        check("no potions while resting outside (spells only)", out_pots == [], str(out_pots))
        ref = world.refused[0] if world.refused else None
        check("after re-entering, the potion the client's drink made cool down was refused (500235) and a heal "
              "spell went out within 3 s instead",
              ref is not None and world.reentered is not None and ref > world.reentered
              and any(0 <= t - ref < 3.0 for s, p, w, t, h in heals), f"refused {world.refused}")
        check("A and D died; both corpses opened and their gold looted into the pack (0x07+0x08 per GrabItem)",
              world.looted == {CORPSE[A]: 21, CORPSE[D]: 23} and world.drops_refused == 0
              and all(any(c2s[k] == want[0] and c2s[k + 1] == want[1] for k in range(len(c2s) - 1))
                      for want in (combat.grab_packets(GOLD[A][0], 21, BACKPACK),
                                   combat.grab_packets(GOLD[D][0], 23, BACKPACK))),
              f"{world.looted} refused {world.drops_refused}")
        check("the backpack was opened (stock dclick) before the first corpse",
              BACKPACK in world.dclicks and CORPSE[A] in world.dclicks
              and world.dclicks.index(BACKPACK) < world.dclicks.index(CORPSE[A]),
              str([hex(s) for s in world.dclicks]))
        off_t = [t for p, t in zip(c2s, world.c2s_t) if p == actions.war_mode(False)]
        check("war mode off when nothing was near (after A's loot, before D and E came)",
              world.loot_a_t is not None and world.spawn_t is not None
              and any(world.loot_a_t < t < world.spawn_t for t in off_t), str(off_t))
        threat = [j for j in js if j["kind"] == "threat"]
        check("two attackers below 80 %: one `threat` juncture (attention) naming both, then out through the exit",
              len(threat) == 1 and threat[0]["severity"] == "attention"
              and {a["serial"] for a in threat[0]["data"]["attackers"]} == {f"0x{D:08X}", f"0x{E:08X}"}
              and len(world.exits) == 2, f"{threat} exits {len(world.exits)}")
        check("the multi-attacker rule (not --leave-at 0.60) made it leave",
              threat and threat[0]["data"]["why"].startswith("2 attackers"), str(threat[:1])[:200])
        check("rested outside with a heal spell and went back in through the entrance (one entry)",
              len(world.entries) == 1 and world.reentered is not None
              and any(world.exits[0] < t < world.entries[0] for s, p, w, t, h in heals),
              f"entries {len(world.entries)}")
        check("E (out of range since we left) was never targeted after re-entering",
              world.reentered is not None
              and not [p.hex() for p, t in zip(c2s, world.c2s_t) if t > world.reentered and refs(p) == E])
        check("E is in last_seen (why range), not in mobiles",
              f"0x{E:08X}" not in after["mobiles"]
              and (after.get("last_seen") or {}).get(f"0x{E:08X}", {}).get("why") == "range",
              str((after.get("last_seen") or {}).get(f"0x{E:08X}")))
        check("no death, no low_supplies; junctures: the one threat only",
              {j["kind"] for j in js} == {"threat"}, str([j["kind"] for j in js]))
        kills = [e for e in evs if e["kind"] == "kill"]
        loots = [e for e in evs if e["kind"] == "loot"]
        check("job events: 2 kills (A, D), 2 loots with the gold, xp = the corpse's gold, the mob's name; 1 leave per exit",
              [e["data"]["serial"] for e in kills] == [f"0x{A:08X}", f"0x{D:08X}"]
              and [e["data"]["gold"] for e in loots] == [21, 23] and [e["data"]["xp"] for e in loots] == [21, 23]
              and [e["data"]["mob"] for e in loots] == [f"0x{A:08X}", f"0x{D:08X}"]
              and all("mongbat" in e["data"]["name"] for e in loots)
              and len([e for e in evs if e["kind"] == "leave"]) == 2, str([(e["kind"], e["data"]) for e in evs])[:400])
        check("two episode rows (visits): 1 kill each, gold and xp 21 / 23, hits lost counted, ends recorded",
              len(rows) == 2 and [r["kills"] for r in rows] == [1, 1] and [r["gold"] for r in rows] == [21, 23]
              and [r["xp"] for r in rows] == [21, 23]
              and rows[0]["hits_lost"] >= 30 and "attackers" in rows[0]["ended"] and rows[1]["ended"] == "done",
              str(rows)[:500])
        check("default (no --fight-spot): the rows' fight spot is the spot, no route margin (--leave-at as given)",
              rows and all(r["fight_spot"] == list(SPOT) and r["route_steps"] == 0 and r["leave_at"] == 0.6
                           for r in rows), str([{k: r.get(k) for k in ("fight_spot", "route_steps", "leave_at")}
                                                for r in rows]))
        check("nothing said in game", not [p for p in c2s if p[0] in (0xAD, 0x03)])
        check("every C2S packet came from the client or the agent (none from the proxy)",
              srcs <= {"client", "agent"}, str(srcs))
        intents = [e["intent"] for e in log if e.get("ev") == "agent_intent" and e.get("intent")]
        kinds = {i.get("kind") for i in intents}
        check("intents: attack, cast, heal, loot, leave, enter, done (loop hunt)",
              {"attack", "cast", "heal", "loot", "leave", "enter", "done"} <= kinds
              and intents[-1]["kind"] == "done" and intents[-1].get("loop") == "hunt", str(sorted(kinds)))
    finally:
        proxy.terminate()
        proxy.wait()
        server.close()


# The loot-rights run (in process, no proxy): HuntLoop.loot over a WorldRuntime fed with the
# packets above. Four of our kills lie beside the spot, each corpse holding gold (live the
# contents come with the corpse, before any open): BLUE's 0xDEAD says notoriety 1 (another
# player did the most damage), REFUSE's open is answered with the server's refusal text,
# REJECT opens but its lift gets 27 05 + the gold back in the corpse + a 0x1D (capture
# 20261003_125556), GOOD is looted as usual.
REFUSAL = "Players cannot commit aggressive actions in that location."
BLUE_C, REFUSE_C, REJECT_C, GOOD_C = 0x4FE00021, 0x4FE00022, 0x4FE00023, 0x4FE00024
RIGHTS = {BLUE_C: (0x002C6001, 0x4FE10021, 30, 1), REFUSE_C: (0x002C6002, 0x4FE10022, 31, 3),
          REJECT_C: (0x002C6003, 0x4FE10023, 32, 3), GOOD_C: (0x002C6004, 0x4FE10024, 25, 3)}


class RightsLink:
    """The runner's Link over an in-process WorldRuntime (the proxy's state shape): act()
    feeds our C2S packet, then the server's answer, into it."""

    save_t0 = None               # Link.wait's world-save state (no world saves here), as sim.link.SimLink has it

    def __init__(self):
        from world.runtime import WorldRuntime
        self.rt = WorldRuntime()
        self.events, self.event_t, self.last, self.sent = [], [], None, []
        self.gold, self.lifted = 100, None
        self.save_t0 = None              # Link.wait's world-save state (none here)

    def feed(self, *pkts):
        for p in pkts:
            self.rt.feed_packet("s2c", p)

    def act(self, p):
        self.sent.append(p)
        self.rt.feed_packet("c2s", p)
        s = int.from_bytes(p[1:5], "big") if len(p) >= 5 else None
        if p[0] == 0x06 and s == BACKPACK:
            self.feed(open_container(BACKPACK, 0x3C))
        elif p[0] == 0x06 and s in RIGHTS:
            self.feed(system_text(REFUSAL) if s in (BLUE_C, REFUSE_C) else open_container(s, 0x09))
        elif p[0] == 0x07:
            self.lifted = s
        elif p[0] == 0x08:
            corpse = next(c for c, (_, g, _, _) in RIGHTS.items() if g == self.lifted)
            _, g, n, _ = RIGHTS[corpse]
            if corpse == REJECT_C:
                self.feed(system_text(REFUSAL), b"\x27\x05", contained(g, combat.GOLD_GRAPHIC, n, corpse), delete(g))
            else:
                self.gold += n
                self.feed(delete(g), contained(PACK_GOLD, combat.GOLD_GRAPHIC, self.gold, BACKPACK))

    def state(self):
        evs = json.loads(json.dumps(self.rt.drain_events()))
        self.events += evs
        self.event_t += [time.time()] * len(evs)
        s = self.rt.state
        self.last = {"movement": {"pos": [s.self.x, s.self.y, s.self.z], "self_serial": s.self.serial,
                                  "stalled": False, "rejects_in_row": 0, "inflight": 0},
                     "world": json.loads(json.dumps(s.snapshot()))}
        return self.last

    movement = state

    def intent(self, *a, **k):
        pass


def rights():
    print("\n== loot rights (in process): blue corpse skipped, refused open, lift reject ==")
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(RightsLink, name, getattr(Link, name))
    db = os.path.join(tempfile.mkdtemp(), "harness.db")
    store = memory.Memory(db)
    link = RightsLink()
    link.feed(login_pkt(), equip(BACKPACK, 0x0E75, 0x15), contained(PACK_GOLD, combat.GOLD_GRAPHIC, 100, BACKPACK))
    for corpse, (mob, g, n, noto) in RIGHTS.items():
        link.feed(mob_pkt(mob, SPOT[0], SPOT[1] - 1), ground_item(corpse, combat.CORPSE_GRAPHIC, MONGBAT, SPOT[0], SPOT[1] - 1),
                  display_death(mob, corpse), delete(mob), corpse_flags(corpse, mob, noto=noto),
                  contained(g, combat.GOLD_GRAPHIC, n, corpse))
    args = loop_hunt.arg_parser().parse_args(["--human", "off", "--no-map",
                                              "--memory", db])
    loop = loop_hunt.HuntLoop(link, store, args)
    loop.state()
    for corpse, (mob, _, _, _) in RIGHTS.items():          # four kills of ours (on_kill)
        loop.count("kills")
        loop.corpses.append({"mob": mob, "name": "a mongbat", "x": SPOT[0], "y": SPOT[1] - 1, "t": time.monotonic()})
    sent = {}
    while loop.corpses:
        c, n0 = loop.corpses[0], len(link.sent)
        loop.loot(c)
        sent[c["corpse"]] = link.sent[n0:]
    loots = {int(e["data"]["corpse"], 16): e["data"] for e in store.job_events("hunt") if e["kind"] == "loot"}
    store.close()

    def to(corpse):
        return [(p[0], int.from_bytes(p[1:5], "big")) for p in sent[corpse] if p[0] in (0x06, 0x07, 0x08)]
    check("blue corpse: no packet at all (no walk, no open, no lift); refused 'blue', no gold, no xp",
          sent[BLUE_C] == [] and loots[BLUE_C].get("refused") == "blue" and loots[BLUE_C]["xp"] == 0,
          f"{sent[BLUE_C]} {loots.get(BLUE_C)}")
    check("refused open: the one 0x06 at it and no lift; the refusal text recorded",
          [x for x in to(REFUSE_C) if x != (0x06, BACKPACK)] == [(0x06, REFUSE_C)]
          and loots[REFUSE_C].get("refused") == REFUSAL and loots[REFUSE_C]["items"] == []
          and loots[REFUSE_C]["xp"] == 0, f"{to(REFUSE_C)} {loots.get(REFUSE_C)}")
    check("lift rejected (27 05, back in the corpse, then 0x1D): not taken, no gold",
          [k for k, _ in to(REJECT_C)][-2:] == [0x07, 0x08] and loots[REJECT_C]["items"] == []
          and loots[REJECT_C]["lift_rejects"] == 1 and loots[REJECT_C]["gold"] == 0, str(loots.get(REJECT_C)))
    check("the good corpse: its gold taken and counted",
          [i["serial"] for i in loots[GOOD_C]["items"]] == [f"0x{RIGHTS[GOOD_C][1]:08X}"] and loots[GOOD_C]["gold"] == 25,
          str(loots.get(GOOD_C)))
    t = loop.totals
    check("totals: the two refused kills taken back, xp only from the opened corpses (32 + 25), gold 25",
          (t["kills"], t["lost_kills"], t["xp"], t["gold"]) == (2, 2, 57, 25), str(t))
    check("every corpse handled once (never retried)", loop.looted == set(RIGHTS) and not loop.corpses, str(loop.looted))


# several --leave-gate (in process): three corridors from Logan's tile, each to a gate at its end
GATES_AT = (200, 200)
GATE_E, GATE_S, GATE_W = (230, 200), (200, 245), (150, 200)        # 30, 45 and 50 route steps
GATES_FLOOR = rect(150, 230, 200, 200) | rect(200, 200, 200, 245)


def gates_loop(gates, more=()):
    """A HuntLoop (RightsLink, --no-map) at GATES_AT on GATES_FLOOR (its walk memory), with these --leave-gate and the
    arguments `more`."""
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(RightsLink, name, getattr(Link, name))
    db = os.path.join(tempfile.mkdtemp(), "harness.db")
    store = memory.Memory(db)
    t, rows = time.time() - 3600, []
    for x, y in GATES_FLOOR:
        for d, (dx, dy) in enumerate(DD):
            rows.append((0, x, y, 0, d, 1 if (x + dx, y + dy) in GATES_FLOOR else 0, t))
    memory._upsert_walk(store.con.cursor(), rows)
    store.con.commit()
    link = RightsLink()
    link.feed(login_pkt(*GATES_AT), equip(BACKPACK, 0x0E75, 0x15))
    argv = ["--human", "off", "--no-map", "--memory", db, "--leave-recall", "0x40000001", "--gate-dest", "Totem"]
    for g in gates:
        argv += ["--leave-gate", str(g[0]), str(g[1])]
    loop = loop_hunt.HuntLoop(link, store, loop_hunt.arg_parser().parse_args(argv + list(more)))
    return loop, store


def vm_steps(con, fn) -> int:
    """The thousands of SQLite VM steps `fn` makes on `con` (the rows it reads, give or take)."""
    n = [0]

    def tick():
        n[0] += 1
        return 0
    con.set_progress_handler(tick, 1000)
    try:
        fn()
    finally:
        con.set_progress_handler(None, 0)
    return n[0]


def arrival_run():
    print("\n== the arrival (in process): the store read at the run's start, the visit's start at once ==")
    import hunt_return
    loop, store = gates_loop([GATE_E], ["--crawl"])
    # a store of a long career (live 2026-12-16: 86,642 hunt events since LIVE_SINCE, the first visit's start 13-27 s
    # after the landing, the pets unguarded on the teleporter's landing): 13,000 fights, kills and loots by the spot
    t0, evs, eps = hunt_return.LIVE_SINCE + 3600, [], []
    for i in range(13000):
        t, s = t0 + i * 30.0, f"0x{0x100000 + i:08X}"
        evs += [(t, "hunt", "fight", 0, 205, 205, json.dumps({"serial": s, "name": "a mongbat", "fight_s": 12.0,
                                                               "outcome": "kill", "hits_lost": 3})),
                (t, "hunt", "kill", 0, 205, 205, json.dumps({"serial": s, "name": "a mongbat"})),
                (t + 2, "hunt", "loot", 0, 205, 205, json.dumps({"mob": s, "corpse": f"0x{0x400000 + i:08X}",
                                                                  "gold": 40, "items": []}))]
        if i % 50 == 0:
            evs.append((t + 5, "hunt", "leave", 0, 205, 205, json.dumps({"why": "a red in view", "out_s": 60.0})))
            eps.append(("hunt", t - 1400, t + 10, json.dumps({"loop": "hunt", "spot": list(GATES_AT), "t_start": t - 1400,
                                                               "t_end": t + 10, "gold": 2000, "in_s": 150.0})))
    store.con.executemany("INSERT INTO job_events(t, job, kind, facet, x, y, data) VALUES(?,?,?,?,?,?,?)", evs)
    store.con.executemany("INSERT INTO episodes(loop, t_start, t_end, data) VALUES(?,?,?,?)", eps)
    store.con.commit()
    whole = vm_steps(store.con, lambda: store.job_events("hunt", hunt_return.LIVE_SINCE))
    try:
        loop.read_store(loop.state())                                    # the run's start, at home
        loop.spot = loop.fight_spot = loop.recall_spot = GATES_AT        # the landing (enter_by_recall)

        def arrive():                                                    # run()'s arrival: the crawl, hunt()'s start
            loop.crawl = loop.new_crawl()
            loop.start_visit(loop.state())
            loop.to_spot()
        t = time.monotonic()
        steps = vm_steps(store.con, arrive)
        took = time.monotonic() - t
        check(f"the visit's start reads none of the store's {len(evs)} hunt events (the run's start did): "
              f"{steps}k VM steps against {whole}k for them, {took:.2f} s", steps * 10 < whole and took < 1.0,
              f"{steps}k vs {whole}k, {took:.2f} s")
        want = hunt_return.model(store.episodes("hunt", since=hunt_return.LIVE_SINCE),
                                 store.job_events("hunt", hunt_return.LIVE_SINCE), GATES_AT, 0)
        check("the return threshold is the whole store's (r, h, T over every visit and leave)",
              loop.return_model == want and want["visits"] == len(eps), f"{loop.return_model} vs {want}")
        check("the crawl's model holds every fight of the store",
              len(loop.crawl.model.fights["mongbat"]) == 13000, len(loop.crawl.model.fights["mongbat"]))
        loop.end_visit("test")                                           # this run's own visit and death: the next
        store.job_event("hunt", "death", {"cause": "monster"}, facet=0, x=201, y=201)    # visit's model has them
        loop.start_visit(loop.state())
        m = loop.return_model
        check("the next visit's threshold adds the run's own visit and death",
              (m["visits"], m["deaths"]) == (want["visits"] + 1, want["deaths"] + 1), m)
    finally:
        store.close()


def leave_gates():
    print("\n== several --leave-gate (in process): the easiest, a red on one's way, the dead end judged against all ==")
    import contextlib
    import io

    def leaving(loop):
        """leave_by_recall's LEAVING line and what it handed leave_by_gate (stopped there: called off), with the
        Mover's plans counted up to it."""
        seen, plans, real = {}, [0], loop.mover.plan

        def plan(*a, **k):
            plans[0] += 1
            return real(*a, **k)

        def gate(severity, picked=False):
            seen.update(severity=severity, picked=picked, gate=loop.leave_gate, plans=plans[0])
            return {"ok": False, "called_off": "test", "from": list(GATES_AT), "dest": "Totem"}
        loop.mover.plan, loop.leave_by_gate = plan, gate
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            res = loop.leave_by_recall(loop.state(), "time up", "info")
        loop.mover.plan = real
        return res, next((ln for ln in buf.getvalue().splitlines() if "LEAVING" in ln), ""), seen

    loop, store = gates_loop([GATE_E])
    try:
        res, line, seen = leaving(loop)
        check("one --leave-gate: as before (no choice, no plan before the walk, the LEAVING line unchanged)",
              res == "called off" and line.endswith("LEAVING by the moongate: time up") and seen.get("gate") == GATE_E
              and seen.get("picked") is False and seen.get("plans") == 0, f"{line!r} {seen}")
    finally:
        store.close()

    loop, store = gates_loop([GATE_S, GATE_W, GATE_E])
    try:
        st = loop.state()
        way, pick = loop.pick_gate(st)
        check("three: the nearest by route (30 steps east, not 45 south or 50 west)",
              way is not None and way["gate"] == GATE_E and way["steps"] == 30 and way["near"] == (229, 200)
              and pick == f"the easiest of 3 (30 steps; {GATE_S} 45, {GATE_W} 50)", f"{way and way['gate']} {pick!r}")
        res, line, seen = leaving(loop)
        check("three: the LEAVING line names the choice; leave_by_gate walks to it, picked",
              line.endswith(f"LEAVING by the moongate at {GATE_E}: time up; the easiest of 3 (30 steps; {GATE_S} 45, "
                            f"{GATE_W} 50)") and seen.get("gate") == GATE_E and seen.get("picked") is True,
              f"{line!r} {seen}")
        loop.mover.danger["test"] = ((215, 200), 3)            # a soft zone across the east corridor
        way, pick = loop.pick_gate(st)
        check("the walk's danger counts: a danger zone on the east way -> south (45 steps) instead",
              way is not None and way["gate"] == GATE_S and "danger" in pick, pick)
        del loop.mover.danger["test"]
        red = {0x1234: (225, 200)}                               # a red on the east way, 25 from us
        way, pick = loop.pick_gate(st, red)
        # the race (2026-11-09): a red who chases cuts the south way off 17 steps on (5 for a Teleport, then 1.2 tiles a
        # step); the west way runs from him and is through before he can: before the race the south gate ("passes none")
        check("a red on the east way: the west gate, the way he can't cut off (the south one he can, 25 steps before it)",
              way is not None and way["gate"] == GATE_W and way["passes"] is None and way["exposed"] == 0
              and f"{GATE_E} 30 past them" in pick and f"{GATE_S} 45 cut off" in pick, pick)
        near_e = (229, 200)
        tile = (170, 200)                                        # a flee tile west, the red east of us
        spots = {0x1234: (210, 200)}
        check("dead end judged against every gate: the west gate's way from the flee tile passes none -> not one",
              not loop.dead_end(st, tile, near_e, spots, [GATE_S, GATE_W]))
        check("...the east gate alone (one --leave-gate, as before): a dead end", loop.dead_end(st, tile, near_e, spots))
        spots = {0x1234: (210, 200), 0x1235: (200, 240), 0x1236: (155, 200)}
        check("...a red on every gate's way: a dead end", loop.dead_end(st, tile, near_e, spots, [GATE_S, GATE_W]))
        loop.gate_no_dest.add(GATE_E)                           # its menu had no Totem
        way, pick = loop.pick_gate(st)
        check("a gate whose menu lacked --gate-dest: left out, the next easiest (south)",
              way is not None and way["gate"] == GATE_S and pick == f"the easiest of 2 (45 steps; {GATE_W} 50)", pick)
    finally:
        store.close()


def weight_guard():
    print("\n== a pack at its weight limit less LOOT_WEIGHT_MARGIN: no lift, then no more corpses opened ==")
    # live 2026-10-28 20:08-20:11 (hunt-20261028-184111-a3b8): the leave at 447/450, then four more corpses looted on
    # the way out to 462/450, "You are carrying too much weight and are unable to move": the guards read a top-level
    # weight_max the world model doesn't have (it is under stats) and never fired
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(RightsLink, name, getattr(Link, name))
    db = os.path.join(tempfile.mkdtemp(), "harness.db")
    store = memory.Memory(db)
    link = RightsLink()
    link.feed(login_pkt(), equip(BACKPACK, 0x0E75, 0x15), contained(PACK_GOLD, combat.GOLD_GRAPHIC, 100, BACKPACK))
    for corpse in (GOOD_C, REJECT_C):
        mob, g, n, noto = RIGHTS[corpse]
        link.feed(mob_pkt(mob, SPOT[0], SPOT[1] - 1), ground_item(corpse, combat.CORPSE_GRAPHIC, MONGBAT, SPOT[0], SPOT[1] - 1),
                  display_death(mob, corpse), delete(mob), corpse_flags(corpse, mob, noto=noto),
                  contained(g, combat.GOLD_GRAPHIC, n, corpse))
    me = link.rt.state.self
    me.weight, me.stats["weight_max"] = 450 - loop_hunt.LOOT_WEIGHT_MARGIN, 450
    args = loop_hunt.arg_parser().parse_args(["--human", "off", "--no-map", "--memory", db])
    loop = loop_hunt.HuntLoop(link, store, args)
    loop.state()
    for corpse in (GOOD_C, REJECT_C):
        loop.corpses.append({"mob": RIGHTS[corpse][0], "name": "a mongbat", "x": SPOT[0], "y": SPOT[1] - 1,
                             "t": time.monotonic()})
    while loop.corpses:
        loop.loot(loop.corpses[0])
    store.close()
    lifts = [p for p in link.sent if p[0] == 0x07]
    opened = [int.from_bytes(p[1:5], "big") for p in link.sent if p[0] == 0x06]
    check("no lift at 440/450; the second corpse never opened; no gold counted",
          lifts == [] and REJECT_C not in opened and loop.totals["gold"] == 0,
          f"lifts {len(lifts)} opened {[hex(o) for o in opened]} gold {loop.totals['gold']}")


def own_corpse():
    print("\n== the corpse run's corpse: ours by the server's 0xDEAD naming us (or our name on the death tile), never "
          "another player's; the crook first, the hair left ==")
    # live 20261014_221341 22:17:57.76: Logan's corpse 0x4804F666 (0x2006, amount 0x190) and 0xFF sub 0xDEAD naming
    # his serial, "the remains of Logan Wolf"; its 0x3C held his hair 0x2044 and beard 0x204B
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(RightsLink, name, getattr(Link, name))
    db = os.path.join(tempfile.mkdtemp(), "harness.db")
    store = memory.Memory(db)
    link = RightsLink()
    tile = (SPOT[0], SPOT[1] - 1)
    OURS, THEIRS, NAMED, LOOKALIKE = 0x4804F666, 0x4804F777, 0x4804F888, 0x4804F999
    link.feed(login_pkt(), name_pkt(SELF, "Logan Wolf"), equip(BACKPACK, 0x0E75, 0x15),
              ground_item(THEIRS, combat.CORPSE_GRAPHIC, BODY, *tile),
              corpse_flags(THEIRS, 0x00012345, "the remains of Lord Phaze", noto=1),
              ground_item(LOOKALIKE, combat.CORPSE_GRAPHIC, BODY, *tile),
              name_pkt(LOOKALIKE, "the remains of Logan Wolfe"))
    args = loop_hunt.arg_parser().parse_args(["--human", "off", "--no-map", "--memory", db])
    loop = loop_hunt.HuntLoop(link, store, args)
    none = loop.own_corpse(link.state(), tile, THEIRS)
    link.feed(ground_item(NAMED, combat.CORPSE_GRAPHIC, BODY, *tile), name_pkt(NAMED, "the remains of Logan Wolf"))
    named = loop.own_corpse(link.state(), tile)
    far = loop.own_corpse(link.state(), (tile[0] + 5, tile[1]))
    link.feed(ground_item(OURS, combat.CORPSE_GRAPHIC, BODY, tile[0] + 3, tile[1]),
              corpse_flags(OURS, SELF, "the remains of Logan Wolf", noto=2))
    st = link.state()
    ours = loop.own_corpse(st, tile)
    check("another player's corpse (0xDEAD names him) is never ours, even as the recorded serial; a lookalike name "
          "neither", none is None, str(none))
    check("...a human corpse named for us on the death tile is (no 0xDEAD seen), not one 5 tiles off",
          named is not None and named[0] == NAMED and far is None, f"{named and hex(named[0])} {far}")
    check("...the one whose 0xDEAD names us is, wherever it lies", ours is not None and ours[0] == OURS
          and st["world"]["items"][f"0x{OURS:08X}"].get("owner") == SELF, f"{ours and hex(ours[0])}")
    kit = [(0x40000001, 0x2044), (0x40000002, 0x0EED), (0x40000003, 0x1415), (0x40000004, 0x0EB2),
           (0x40000005, 0x0EFA), (0x40000006, 0x0E81), (0x40000007, 0x204B)]
    link.feed(*(contained(s, g, 300 if g == combat.GOLD_GRAPHIC else 1, OURS) for s, g in kit))
    st = link.state()
    order = [it["graphic"] for _, it in loop_hunt.corpse_run_order(combat.corpse_contents(st["world"], OURS),
                                                                   st["world"]["items"])]
    store.close()
    check("...its order: the crook, the spellbook, the harp, the platemail, the gold; hair and beard never lifted",
          order == [0x0E81, 0x0EFA, 0x0EB2, 0x1415, 0x0EED], str([hex(g) for g in order]))


def own_corpse_bag():
    print("\n== the corpse run: a bag of ours the server sends back (the pack's item cap) is opened and emptied, gold "
          "first ==")
    # live hunt-20261222-091902-e773 09:29:05: the bag 0x4996A932 (trapped pouches, the visit's gold) lifted off our
    # corpse and sent back into it ("That container cannot hold more ..."); "took 1 item(s) ... (1 taken, 0 left)"
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(RightsLink, name, getattr(Link, name))
    OURS, BAG, GOLD, BOTTLE = 0x4785FD8B, 0x4996A932, 0x4996B000, 0x478284BC

    class BagLink(RightsLink):
        def act(self, p):
            s = int.from_bytes(p[1:5], "big") if len(p) >= 5 else None
            if p[0] == 0x06 and s == OURS:
                self.sent.append(p)
                self.rt.feed_packet("c2s", p)
                self.feed(open_container(OURS, 0x09))
            elif p[0] == 0x06 and s == BAG:
                self.sent.append(p)
                self.rt.feed_packet("c2s", p)
                self.feed(open_container(BAG, 0x3C), contained(GOLD, combat.GOLD_GRAPHIC, 9035, BAG))
            elif p[0] == 0x08 and self.lifted == BAG:
                self.sent.append(p)
                self.rt.feed_packet("c2s", p)
                self.feed(system_text("That container cannot hold more items."), contained(BAG, 0x0E76, 1, OURS))
            elif p[0] == 0x08 and self.lifted in (GOLD, BOTTLE):
                self.sent.append(p)
                self.rt.feed_packet("c2s", p)
                g = 0x0EED if self.lifted == GOLD else 0x0F0E
                self.feed(delete(self.lifted), contained(self.lifted, g, 9035 if self.lifted == GOLD else 2, BACKPACK))
            else:
                super().act(p)
    db = os.path.join(tempfile.mkdtemp(), "harness.db")
    store = memory.Memory(db)
    link = BagLink()
    tile = (SPOT[0], SPOT[1] - 1)
    link.feed(login_pkt(), name_pkt(SELF, "Logan Wolf"), equip(BACKPACK, 0x0E75, 0x15),
              ground_item(OURS, combat.CORPSE_GRAPHIC, BODY, *tile),
              corpse_flags(OURS, SELF, "the remains of Logan Wolf", noto=2),
              contained(BAG, 0x0E76, 1, OURS), contained(BOTTLE, 0x0F0E, 2, OURS))
    args = loop_hunt.arg_parser().parse_args(["--human", "off", "--no-map", "--memory", db])
    loop = loop_hunt.HuntLoop(link, store, args)
    loop.corpse_run = {"t": time.time() - 600, "x": tile[0], "y": tile[1], "corpse": f"0x{OURS:08X}"}
    st = loop.state()
    loop.loot_own(OURS, st["world"]["items"][f"0x{OURS:08X}"])
    rows = [json.loads(d) for (d,) in store.con.execute("SELECT data FROM job_events WHERE kind = 'corpse_run'")]
    store.close()
    items = link.state()["world"]["items"]
    gold = items.get(f"0x{GOLD:08X}") or {}
    check("the bag sent back: opened, its gold taken into the pack; the bag itself counted left",
          gold.get("container") is not None and int(gold["container"], 16) == BACKPACK
          and any("gold" in t for t in rows[-1]["taken"]) and [w for w, _ in rows[-1]["left"]] == ["bag"],
          f"gold {gold.get('container')} taken {rows[-1].get('taken')} left {rows[-1].get('left')}")


def gold_no_room():
    print("\n== a gold pile with no room in the pack short of LOOT_WEIGHT_MARGIN: left, the next corpse still opened for "
          "its items, the leave fires ==")
    # live 2026-11-12 11:10-11:12 (hunt-20261112-102724-f592): 435/450, "no room for gold coin (~14 stones); leaving
    # it" on four corpses running, no leave: the pack-full rule waited for 440. Live 2026-12-19 13:48-13:50
    # (hunt-20261219-133617-976d, TT 3): at 413/450 after a pile found no room, five corpses "not looted", items too
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(RightsLink, name, getattr(Link, name))
    db = os.path.join(tempfile.mkdtemp(), "harness.db")
    store = memory.Memory(db)
    link = RightsLink()
    link.feed(login_pkt(), equip(BACKPACK, 0x0E75, 0x15), contained(PACK_GOLD, combat.GOLD_GRAPHIC, 100, BACKPACK))
    for corpse in (GOOD_C, REJECT_C):
        mob, g, _, noto = RIGHTS[corpse]
        link.feed(mob_pkt(mob, SPOT[0], SPOT[1] - 1), ground_item(corpse, combat.CORPSE_GRAPHIC, MONGBAT, SPOT[0], SPOT[1] - 1),
                  display_death(mob, corpse), delete(mob), corpse_flags(corpse, mob, noto=noto),
                  contained(g, combat.GOLD_GRAPHIC, 1600, corpse))
    me = link.rt.state.self
    me.weight, me.stats["weight_max"] = 435, 450
    args = loop_hunt.arg_parser().parse_args(["--human", "off", "--no-map", "--memory", db, "--leave-recall", "0x1"])
    loop = loop_hunt.HuntLoop(link, store, args)
    before = loop.return_reason(loop.state())
    for corpse in (GOOD_C, REJECT_C):
        loop.corpses.append({"mob": RIGHTS[corpse][0], "name": "a mongbat", "x": SPOT[0], "y": SPOT[1] - 1,
                             "t": time.monotonic()})
    while loop.corpses:
        loop.loot(loop.corpses[0])
    after = loop.return_reason(loop.state())
    me.weight = 120                                      # home: the drop-off
    home = loop.return_reason(loop.state())
    store.close()
    lifts = [p for p in link.sent if p[0] == 0x07]
    opened = [int.from_bytes(p[1:5], "big") for p in link.sent if p[0] == 0x06]
    check("435/450: no leave before; 1600 gold (~16 stones) not lifted on either corpse; the second still opened (its "
          "items fit); then 'no room for gold'; none at 120/450",
          before is None and lifts == [] and REJECT_C in opened and after is not None
          and "no room for gold" in after[0] and home is None,
          f"before {before} lifts {len(lifts)} opened {[hex(o) for o in opened]} after {after} home {home}")


def gold_no_room_core():
    print("\n== the gold not fitting, a 1-stone aspect core behind it on the same corpse is still taken ==")
    # live 2026-12-18 21:22:14 (hunt-20261218-210505-c482, Time 1): 427/450, "no room for gold coin (~28 stones);
    # leaving it", "looted 0 item(s)": the arcane aspect core (0x0F91) on that greater air elemental stayed on the corpse
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(RightsLink, name, getattr(Link, name))
    db = os.path.join(tempfile.mkdtemp(), "harness.db")
    store = memory.Memory(db)
    CORE = 0x4FE1C0E1

    class CoreLink(RightsLink):
        def act(self, p):
            if p[0] == 0x08 and self.lifted == CORE:
                self.sent.append(p)
                self.rt.feed_packet("c2s", p)
                self.feed(contained(CORE, 0x0F91, 1, BACKPACK)[:-6] + u16(2609) + u32(0))
                return
            super().act(p)
    link = CoreLink()
    mob, g, _, noto = RIGHTS[GOOD_C]
    link.feed(login_pkt(), equip(BACKPACK, 0x0E75, 0x15), contained(PACK_GOLD, combat.GOLD_GRAPHIC, 100, BACKPACK),
              mob_pkt(mob, SPOT[0], SPOT[1] - 1),
              ground_item(GOOD_C, combat.CORPSE_GRAPHIC, MONGBAT, SPOT[0], SPOT[1] - 1),
              display_death(mob, GOOD_C), delete(mob), corpse_flags(GOOD_C, mob, noto=noto),
              contained(g, combat.GOLD_GRAPHIC, 2800, GOOD_C),
              contained(CORE, 0x0F91, 1, GOOD_C)[:-6] + u16(2609) + u32(0))
    me = link.rt.state.self
    me.weight, me.stats["weight_max"] = 427, 450
    args = loop_hunt.arg_parser().parse_args(["--human", "off", "--no-map", "--memory", db, "--leave-recall", "0x1"])
    loop = loop_hunt.HuntLoop(link, store, args)
    loop.corpses.append({"mob": mob, "name": "a greater air elemental", "x": SPOT[0], "y": SPOT[1] - 1,
                         "t": time.monotonic()})
    loop.loot(loop.corpses[0])
    after = loop.return_reason(loop.state())
    store.close()
    lifted = [int.from_bytes(p[1:5], "big") for p in link.sent if p[0] == 0x07]
    check("427/450: the gold (~28 stones) not lifted, the core (1 stone) lifted; then 'no room for gold'",
          lifted == [CORE] and after is not None and "no room for gold" in after[0],
          f"lifted {[hex(s) for s in lifted]} after {after}")


def leave_before_loot():
    print("\n== a survival leave rule firing: no walk to a corpse out of reach; a planned leave doesn't stop it ==")
    # live hunt-20261222-084608-5b36 09:17:42, TT 3: "pets wiped twice ... leaving a losing fight" and "to the corpse:
    # route 21 steps" in the same second; 84 -> 40 on the way, Logan dead 6 s later
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(RightsLink, name, getattr(Link, name))
    db = os.path.join(tempfile.mkdtemp(), "harness.db")
    store = memory.Memory(db)
    link = RightsLink()
    mob, g, _, noto = RIGHTS[GOOD_C]
    at = (SPOT[0], SPOT[1] - 6)
    link.feed(login_pkt(), equip(BACKPACK, 0x0E75, 0x15), mob_pkt(mob, *at),
              ground_item(GOOD_C, combat.CORPSE_GRAPHIC, MONGBAT, *at),
              display_death(mob, GOOD_C), delete(mob), corpse_flags(GOOD_C, mob, noto=noto),
              contained(g, combat.GOLD_GRAPHIC, 300, GOOD_C))
    args = loop_hunt.arg_parser().parse_args(["--human", "off", "--no-map", "--memory", db, "--leave-recall", "0x1"])
    loop = loop_hunt.HuntLoop(link, store, args)

    class Team:                       # loot_tile's answer marks that the loot got past the leave check
        def loot_tile(self, st, spot):
            return None, "past the leave check"

        def __getattr__(self, name):  # the rest of the team's hooks the look calls: nothing to do
            return lambda *a, **k: None
    loop.team = Team()
    seen = {}
    for sev in ("attention", "return"):
        loop.corpses[:] = [{"mob": mob, "name": "a mongbat", "x": at[0], "y": at[1], "t": time.monotonic()}]
        loop.leave_reason = lambda st, sev=sev: ("pets wiped twice at the x, 2 of it still awake: leaving a losing "
                                                 "fight", sev)
        loop.loot(loop.corpses[0])
        seen[sev] = (loop.corpses[0].get("deferred") if loop.corpses else None, tuple(loop.pos(loop.state())[:2]))
    store.close()
    check("a survival leave (attention): kept queued as 'a leave rule', no step; a planned one (return): on to the "
          "loot walk's own checks",
          seen["attention"] == ("a leave rule", SPOT) and seen["return"][0] == "past the leave check", str(seen))


def gold_room_leave():
    print("\n== room in the pack for less than one kill's gold here: home before the kill, V* capped at the pack ==")
    # run review hunt-20261219-130056-6097 finding 2: TT 3 at 437/450 with V* 102,780 gp, "no room for gold coin (~29
    # stones); leaving it" on a greater razorfin, the leave only after; that run's level 3 piles below
    loop, store = gates_loop([GATE_E])
    t = time.time() - 3600
    piles = (2771, 3048, 2495, 2707, 3522, 2698, 2747, 2914, 2892, 1459, 1722)
    store.con.executemany("INSERT INTO job_events(t, job, kind, facet, x, y, data) VALUES(?,?,?,?,?,?,?)",
                          [(t + 30 * i, "hunt", "loot", 0, *GATES_AT, json.dumps({"mob": f"0x{0x100000 + i:08X}",
                                                                                  "gold": g, "items": []}))
                           for i, g in enumerate(piles)]
                          + [(t + 400, "hunt", "loot", 0, *GATES_AT, json.dumps({"gold": 0, "refused": "blue"}))])
    store.con.commit()
    me = loop.link.rt.state.self
    try:
        loop.spot = loop.fight_spot = loop.recall_spot = GATES_AT
        me.weight, me.stats["weight_max"] = 120, 450
        loop.start_visit(loop.state())
        m = loop.return_model
        check("one kill's gold here: 3048 (nine in ten of the 11 piles, the refusal not one), 31 stones kept; V* capped "
              "at the 28,900 gold from 120 to 409 stones",
              (m.get("gold_pile"), getattr(loop, "gold_room", None), m["v_star"]) == (3048, 31, 28900), m)
        me.weight = 409
        stay = loop.return_reason(loop.state())
        me.weight = 437
        home = loop.return_reason(loop.state())
        check("409/450 (31 stones of room): no leave; 437/450 (live, 3 stones): home before the next kill",
              stay is None and home is not None and "under one kill's here (31 stones, 3048 gold a kill)" in home[0],
              f"{stay} {home}")
        # the kills on the way home too (GOLD_ROOM_HOME_KILLS): live hunt-20261219-144506-d5fc 15:10-15:15, from ~344/450
        # 228+ route steps from the way out, ten kills on the oxygen leg and the hunt home, seven piles left
        import types
        steps = [228]
        me.weight = 245
        half_st = json.loads(json.dumps(loop.state(), default=str))    # both before the stand-in crawl: the state's
        me.weight = 350                                                # read updates a real one
        st = loop.state()
        loop.crawl = types.SimpleNamespace(floor=True, route_steps=lambda pos: steps[0])
        try:
            far = loop.return_reason(st)
            steps[0] = 100
            near = loop.return_reason(st)
            # live 2026-12-25 15:38:59 (hunt-20261225-153133-56f1): home from here, 195 stones of room left
            steps[0] = 231
            half = loop.return_reason(half_st)
        finally:
            loop.crawl = None
        check("350/450 228 route steps from the way out: home, room kept for ~2.2 more kills on the way (98 stones); "
              "100 steps off (inside crawl.HOME_R): not yet, one kill's room left",
              far is not None and "~2.2 more on the 228 route steps home (98 stones" in far[0] and near is None,
              f"{far} {near}")
        check("245/450 231 steps off: the pack half empty, no leave", half is None, str(half))
    finally:
        store.close()
    for more in (["--xp-farm"], ["--gold-reserve", "60"]):
        loop, store = gates_loop([GATE_E], more)
        store.con.executemany("INSERT INTO job_events(t, job, kind, facet, x, y, data) VALUES(?,?,?,?,?,?,?)",
                              [(t + 30 * i, "hunt", "loot", 0, *GATES_AT, json.dumps({"gold": g, "items": []}))
                               for i, g in enumerate(piles)])
        store.con.commit()
        me = loop.link.rt.state.self
        try:
            loop.spot = loop.fight_spot = loop.recall_spot = GATES_AT
            me.weight, me.stats["weight_max"] = 437, 450
            loop.start_visit(loop.state())
            why = loop.return_reason(loop.state())
            check(f"{more[0]} (no gold looted / gold stopped for items): no room kept, no leave at 437/450",
                  not getattr(loop, "gold_room", 0) and why is None, f"{getattr(loop, 'gold_room', 0)} {why}")
        finally:
            store.close()


def leave_walk_rush():
    print("\n== the leave walk with no room for one kill's gold: an idle monster off the way to the gate isn't pulled ==")
    # run review hunt-20261219-161551-c22a finding 3: Aegis 3, the V* leave at 16:39:38, a doppelganger 8 off pulled at
    # 16:40:09 on the walk to the gate after the malform's gold put the pack at 434/450, the chaos knight's gold left
    import loop_hunt
    loop, store = gates_loop([GATE_E], ["--pull-range", "8"])
    off, on = 0x002C7101, 0x002C7102
    keep = loop_hunt.LEAVE_WEIGHT_RUSH
    loop_hunt.LEAVE_WEIGHT_RUSH = True
    try:
        me = loop.link.rt.state.self
        loop.link.feed(mobile20(off, GATES_AT[0], GATES_AT[1] + 6, MONGBAT), name_pkt(off, "a mongbat"))
        me.weight, me.stats["weight_max"] = 300, 450
        loop.gold_room = 12
        st = loop.state()
        loop.walk_rush = loop.leave_rush(st, GATE_E)
        room = loop.pick_target(st)
        me.weight = 434                      # 434 + 12 over 440 (LOOT_WEIGHT_MARGIN): no room for its gold
        st = loop.state()
        loop.walk_rush = loop.leave_rush(st, GATE_E)
        full = loop.pick_target(st)
        check("300/450: the idle mongbat 6 off the way east is pulled; 434/450 (one kill's 12 stones won't fit): the "
              "walk's rush, walked past, counted",
              room == off and loop.walk_rush and full is None and loop.totals.get("leave_rush") == 1
              and loop.totals.get("leave_rush_past") == 1, f"room {room} rush {loop.walk_rush} full {full} {loop.totals}")
        loop.link.feed(mobile20(on, GATES_AT[0] + 6, GATES_AT[1], MONGBAT), name_pkt(on, "a mongbat"))
        st = loop.state()
        check("434/450: one idle on the way to the gate is still fought", loop.pick_target(st) == on,
              f"{loop.pick_target(st)}")
        loop.gold_room, loop.visit = 0, {"kills": 4, "gold": 4800}
        loop.walk_rush = False
        check("no gold_room from the store: this visit's 1,200 gold a kill (12 stones) is the measure",
              loop.leave_rush(st, GATE_E), f"{loop.totals}")
    finally:
        loop_hunt.LEAVE_WEIGHT_RUSH = keep
        store.close()


class HeavyLink(RightsLink):
    """Gold dropped on the ground leaves the pack's pile and the weight (gold ~0.01 a stone, combat.GOLD_WEIGHT_PER)."""

    def act(self, p):
        self.sent.append(p)
        self.rt.feed_packet("c2s", p)
        if p[0] == 0x07:
            self.lifted = (int.from_bytes(p[1:5], "big"), int.from_bytes(p[5:7], "big"))
        elif p[0] == 0x08 and int.from_bytes(p[18:22], "big") == 0xFFFFFFFF:
            s, n = self.lifted
            self.gold -= n
            x, y = int.from_bytes(p[5:9], "big"), int.from_bytes(p[9:13], "big")
            self.feed(contained(s, combat.GOLD_GRAPHIC, self.gold, BACKPACK),
                      ground_item(0x4FE20001, combat.GOLD_GRAPHIC, n, x, y))
            self.rt.state.self.weight -= int(n * combat.GOLD_WEIGHT_PER)


def overweight_drop():
    print("\n== over the weight limit (462/450): drop gold at our feet, enough to move ==")
    # user 2026-10-28: "Have it drop gold when its overweight" (live 20:09-20:11 Logan at 462/450 with 40k gold, every
    # step denied: "You are carrying too much weight and are unable to move")
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(HeavyLink, name, getattr(Link, name))
    db = os.path.join(tempfile.mkdtemp(), "harness.db")
    store = memory.Memory(db)
    link = HeavyLink()
    link.gold = 40000
    link.feed(login_pkt(), equip(BACKPACK, 0x0E75, 0x15), contained(PACK_GOLD, combat.GOLD_GRAPHIC, 40000, BACKPACK))
    me = link.rt.state.self
    me.weight, me.stats["weight_max"] = 462, 450
    args = loop_hunt.arg_parser().parse_args(["--human", "off", "--no-map", "--memory", db])
    loop = loop_hunt.HuntLoop(link, store, args)
    ok = loop.drop_gold(loop.state())
    st = loop.state()
    store.close()
    lifts = [(int.from_bytes(p[1:5], "big"), int.from_bytes(p[5:7], "big")) for p in link.sent if p[0] == 0x07]
    drops = [(int.from_bytes(p[5:9], "big"), int.from_bytes(p[9:13], "big"), int.from_bytes(p[18:22], "big"))
             for p in link.sent if p[0] == 0x08]
    check("1,300 gold lifted from the pile and dropped on our tile; 449/450 after; counted",
          ok and lifts == [(PACK_GOLD, 1300)] and drops == [(SPOT[0], SPOT[1], 0xFFFFFFFF)]
          and st["world"]["self"]["weight"] == 449 and loop.totals.get("gold_dropped") == 1300,
          f"ok {ok} lifts {lifts} drops {drops} weight {st['world']['self']['weight']} totals {loop.totals.get('gold_dropped')}")


def ally_courtesy():
    print("\n== a monster an ally (green) is fighting: not our target, its corpse not looted even though it's grey ==")
    # user 2026-10-28: "detect when a player already killing a mob is an ally (member of DTF or an allied guild, a
    # 'green' player) and not attack that mob ... we can loot the corpse, but we shouldn't as that is rude"
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(RightsLink, name, getattr(Link, name))
    mob, ally, corpse, gold = 0x002C7001, 0x0001F0F0, 0x4FE00031, 0x4FE10031
    stranger, other = 0x0001F0F1, 0x002C7002
    db = os.path.join(tempfile.mkdtemp(), "harness.db")
    store = memory.Memory(db)
    link = RightsLink()
    link.feed(login_pkt(), equip(BACKPACK, 0x0E75, 0x15), contained(PACK_GOLD, combat.GOLD_GRAPHIC, 100, BACKPACK),
              mobile20(mob, SPOT[0], SPOT[1] - 2, MONGBAT, noto=3, flags=0x40), name_pkt(mob, "a mongbat"),  # in war
              mobile20(ally, SPOT[0] + 1, SPOT[1] - 3, 0x190, noto=2, flags=0x60),    # mode beside a green player
              name_pkt(ally, "Friendly Fred"),
              mobile20(other, SPOT[0] - 4, SPOT[1], MONGBAT, noto=3, flags=0x40), name_pkt(other, "a mongbat"),
              mobile20(stranger, SPOT[0] - 5, SPOT[1], 0x190, noto=1, flags=0x60))    # ...beside a blue one
    args = loop_hunt.arg_parser().parse_args(["--human", "off", "--no-map", "--memory", db, "--pull-range", "8"])
    loop = loop_hunt.HuntLoop(link, store, args)
    st = loop.state()
    picked = loop.pick_target(st)
    check("the ally's monster isn't picked; the one on a blue player still is (Team.elsewhere's rules)",
          picked == other and loop.ally_fought == {mob: "Friendly Fred"},
          f"picked {picked and hex(picked)} ally_fought {loop.ally_fought}")
    link.feed(display_death(mob, corpse), delete(mob), corpse_flags(corpse, mob, noto=3),     # grey: the server would
              ground_item(corpse, combat.CORPSE_GRAPHIC, MONGBAT, SPOT[0], SPOT[1] - 2),     # let us open it
              contained(gold, combat.GOLD_GRAPHIC, 40, corpse))
    loop.state()
    loop.count("kills")
    loop.corpses.append({"mob": mob, "name": "a mongbat", "x": SPOT[0], "y": SPOT[1] - 2, "t": time.monotonic()})
    loop.loot(loop.corpses[0])
    store.close()
    opened = [int.from_bytes(p[1:5], "big") for p in link.sent if p[0] == 0x06]
    check("the ally's kill: its grey corpse never opened, the kill credit taken back",
          corpse not in opened and not loop.corpses and (loop.totals["kills"], loop.totals["lost_kills"]) == (0, 1),
          f"opened {[hex(o) for o in opened]} totals {loop.totals['kills']}/{loop.totals['lost_kills']}")


def hands_off_courtesy():
    print("\n== a hands-off player's monster (blue, named in `ctl hands-off`): not ours, nor once he steps off it ==")
    # user 2026-12-21: "avoid attacking a mob a specific named player has already attacked or is attacking. Start with
    # the player Sylvester [COOL]"
    import hands_off
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(RightsLink, name, getattr(Link, name))
    mob, sly, stranger, other = 0x002C7101, 0x0001F1F0, 0x0001F1F1, 0x002C7102
    db = os.path.join(tempfile.mkdtemp(), "harness.db")
    store = memory.Memory(db)
    hands_off.add(store, "Sylvester [COOL]", "test")
    link = RightsLink()
    link.feed(login_pkt(), equip(BACKPACK, 0x0E75, 0x15), contained(PACK_GOLD, combat.GOLD_GRAPHIC, 100, BACKPACK),
              mobile20(mob, SPOT[0], SPOT[1] - 2, MONGBAT, noto=3, flags=0x40), name_pkt(mob, "a mongbat"),  # in war
              mobile20(sly, SPOT[0] + 1, SPOT[1] - 3, 0x190, noto=1, flags=0x60),     # mode beside him (blue)
              name_pkt(sly, "Lord Sylvester"),
              mobile20(other, SPOT[0] - 4, SPOT[1], MONGBAT, noto=3, flags=0x40), name_pkt(other, "a mongbat"),
              mobile20(stranger, SPOT[0] - 5, SPOT[1], 0x190, noto=1, flags=0x60))    # ...beside another blue one
    args = loop_hunt.arg_parser().parse_args(["--human", "off", "--no-map", "--memory", db, "--pull-range", "8"])
    loop = loop_hunt.HuntLoop(link, store, args)
    picked = loop.pick_target(loop.state())
    check("his monster isn't picked (the name matched without the title and the tag); the other blue's still is",
          picked == other and mob in loop.theirs, f"picked {picked and hex(picked)} theirs {loop.theirs}")
    link.feed(mobile20(sly, SPOT[0] + 12, SPOT[1] - 12, 0x190, noto=1, flags=0x20),      # he steps off, out of war
              delete(other))
    picked = loop.pick_target(loop.state())
    check("...and with him gone from it, it's still his: not picked", picked is None, f"picked {picked and hex(picked)}")
    # from range (user 2026-12-21: "tell if a listed player or their pets are damaging a mob from range > 2"): his arrow
    # at one 10 off him, the other blue's arrow at another; then a bonded pet that keeps beside him fights a third
    from sim import packets as SP
    far, free, pet, third = 0x002C7103, 0x002C7104, 0x002C7105, 0x002C7106
    link.feed(mobile20(far, SPOT[0] + 2, SPOT[1], MONGBAT, noto=3, flags=0x40), name_pkt(far, "a mongbat"),
              mobile20(free, SPOT[0] - 2, SPOT[1] + 1, MONGBAT, noto=3, flags=0x40), name_pkt(free, "a mongbat"),
              SP.effect(0, sly, far, 0xF42, SPOT[0] + 12, SPOT[1] - 12, 0, SPOT[0] + 2, SPOT[1], 0),
              SP.effect(0, stranger, free, 0xF42, SPOT[0] - 5, SPOT[1], 0, SPOT[0] - 2, SPOT[1] + 1, 0))
    st = loop.state()
    check("his arrow from 10 off: his fight (the world's shots); the other blue's arrow doesn't make one theirs",
          loop.ally_fight(st, st["world"]["mobiles"][f"0x{far:08X}"], far) == "Lord Sylvester"
          and loop.ally_fight(st, st["world"]["mobiles"][f"0x{free:08X}"], free) is None,
          str((st["world"].get("shots") or {})))
    link.feed(mobile20(pet, SPOT[0] + 13, SPOT[1] - 12, 0x0C, noto=1, flags=0x40), name_pkt(pet, "a dragon"),
              mobile20(third, SPOT[0] + 14, SPOT[1] - 12, MONGBAT, noto=3, flags=0x40), name_pkt(third, "a mongbat"))
    link.rt.state.update_mobile(pet, pet="bonded")
    clock = [time.monotonic()]
    real = loop_hunt.time.monotonic
    try:
        loop_hunt.time.monotonic = lambda: clock[0]
        for _ in range(9):                                     # 9 notes over 12 s, the pet 1 off him each time
            clock[0] += 1.5
            loop.hands_off_pets(loop.state())
        st = loop.state()
        who = loop.ally_fight(st, st["world"]["mobiles"][f"0x{third:08X}"], third)
    finally:
        loop_hunt.time.monotonic = real
    store.close()
    check("a bonded creature that keeps beside him is his pet: the monster it fights is his",
          who == "Lord Sylvester's a dragon", f"{who!r} owners {loop.pet_owners}")


def empty_corpses():
    print("\n== a pincer crab's kill (a nest crab's broodling, its corpse always empty): never queued for the loot ==")
    # user 2026-10-28: "its corpse cannot be looted, but the runner keeps stopping for a while trying to loot them";
    # 245 of 245 opened were empty, each ~4-5 s (the open, then CONTAINER_WAIT_S for contents that never come)
    import loop_hunt
    db = os.path.join(tempfile.mkdtemp(), "harness.db")
    store = memory.Memory(db)
    link = RightsLink()
    link.feed(login_pkt(), equip(BACKPACK, 0x0E75, 0x15))
    args = loop_hunt.arg_parser().parse_args(["--human", "off", "--no-map", "--memory", db])
    loop = loop_hunt.HuntLoop(link, store, args)
    st = loop.state()
    for serial, name in ((0x002C7101, "a pincer crab"), (0x002C7102, "a giant pincer crab")):
        loop.on_kill(st, serial, {"name": name, "x": SPOT[0], "y": SPOT[1] - 1})
    store.close()
    check("the pincer crab counted as a kill but its corpse not queued; the giant pincer crab's queued",
          [c["name"] for c in loop.corpses] == ["a giant pincer crab"] and loop.totals["kills"] == 2,
          f"queued {[c['name'] for c in loop.corpses]} kills {loop.totals['kills']}")


class SoulLink(RightsLink):
    """A forgotten soul's corpse: a monster on a human body (0x190), its corpse unnamed when we reach it."""
    SOUL, SOUL_C, SOUL_G, PLAYER_C, PLAYER_G = 0x0008EF35, 0x4275218A, 0x4275218B, 0x4275F19D, 0x4275F19E

    def act(self, p):
        self.sent.append(p)
        self.rt.feed_packet("c2s", p)
        s = int.from_bytes(p[1:5], "big") if len(p) >= 5 else None
        if p[0] == 0x06 and s == BACKPACK:
            self.feed(open_container(BACKPACK, 0x3C))
        elif p[0] == 0x06 and s in (self.SOUL_C, self.PLAYER_C):
            self.feed(open_container(s, 0x09))
        elif p[0] == 0x07:
            self.lifted = s
        elif p[0] == 0x08:
            self.gold += 900
            self.feed(delete(self.lifted), contained(PACK_GOLD, combat.GOLD_GRAPHIC, self.gold, BACKPACK))


def soul_corpse():
    print("\n== a monster on a human body (forgotten soul): our kill's corpse looted; an unlinked human corpse not ==")
    # live 2026-10-17 22:21:37 and 22:22:18 (hunt-20261017-220821-bd55): "0x4275218A (None) is a human corpse: not
    # looted" right after "killed forgotten soul"
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(SoulLink, name, getattr(Link, name))
    L = SoulLink
    db = os.path.join(tempfile.mkdtemp(), "harness.db")
    store = memory.Memory(db)
    link = SoulLink()
    link.feed(login_pkt(), equip(BACKPACK, 0x0E75, 0x15), contained(PACK_GOLD, combat.GOLD_GRAPHIC, 100, BACKPACK),
              human_pkt(L.SOUL, SPOT[0], SPOT[1] - 1, 3), ground_item(L.SOUL_C, combat.CORPSE_GRAPHIC, 0x190, SPOT[0], SPOT[1] - 1),
              display_death(L.SOUL, L.SOUL_C), delete(L.SOUL), corpse_flags(L.SOUL_C, L.SOUL, name=""),
              contained(L.SOUL_G, combat.GOLD_GRAPHIC, 900, L.SOUL_C),
              ground_item(L.PLAYER_C, combat.CORPSE_GRAPHIC, 0x190, SPOT[0] + 1, SPOT[1] - 1),
              contained(L.PLAYER_G, combat.GOLD_GRAPHIC, 900, L.PLAYER_C))
    args = loop_hunt.arg_parser().parse_args(["--human", "off", "--no-map", "--memory", db])
    loop = loop_hunt.HuntLoop(link, store, args)
    loop.state()
    loop.corpses.append({"mob": L.SOUL, "name": "forgotten soul", "x": SPOT[0], "y": SPOT[1] - 1, "t": time.monotonic()})
    loop.corpses.append({"mob": 0x0008F000, "name": "a vampire", "x": SPOT[0] + 1, "y": SPOT[1] - 1,
                         "corpse": L.PLAYER_C, "t": time.monotonic()})
    while loop.corpses:
        loop.loot(loop.corpses[0])
    opened = [int.from_bytes(p[1:5], "big") for p in link.sent if p[0] == 0x06]
    store.close()
    check("the soul's corpse (linked by 0xDEAD) opened and its gold taken; the unlinked human-bodied one never opened",
          L.SOUL_C in opened and L.PLAYER_C not in opened and loop.totals["gold"] == 900,
          f"opened {[hex(o) for o in opened]} gold {loop.totals['gold']}")


# The pet team (--pets, tamer.py), in process: Logan Wolf's Mausoleum fighting (capture 20261012_210013)
# against a scripted server. Our pets GraveRobber (gravebug) and AlaFlambe (phoenix) next to us; shade wolf
# W1 5 tiles off, idle. Once the pets are told to guard, W1 comes on and fights the gravebug ("-N" over
# both, the gravebug hurt). When W1 is discorded, W2 joins against the phoenix: W2 is incited onto W1 and
# both die (W2 a kill of the pets though never our target). W3 then hits us and the pets leave it alone:
# "All Kill" at it, then it is discorded and pacified, and dies. Then the phoenix dies: leave, never back in.
GRAVEBUG, PHOENIX = 0x000DDEFE, 0x0026EF56
W1, W2, W3 = 0x00061DAB, 0x000607BE, 0x00061D88
VET_BAG, VET = 0x534B72E6, 0x41B5E844
SHADE_WOLF = 739


def mobile20(serial, x, y, body, noto=3, flags=0):
    """0x20 for any mobile (notoriety, flags: 0x40 war mode), human_pkt's layout."""
    return (b"\x20" + u32(serial) + u32(body) + bytes([noto]) + u16(0) + bytes([flags])
            + u32(x) + u32(y) + b"\x00\x00\x02" + u32(0))


class TamerLink(RightsLink):
    """The server side of the pet fight: answers our pet commands, skills and vet supplies, and plays
    the phases (module notes above GRAVEBUG) on its own clock."""

    def __init__(self):
        super().__init__()
        self.t0, self.timers, self.log, self.cid = time.monotonic(), [], [], 0x500
        self.phase, self.hp, self.pending_skill, self.provo_first = "idle", {SELF: 100, GRAVEBUG: 100}, None, None
        self.dead_mobs, self.swing_t = set(), 0.0

    def at(self, delay, fn):
        self.timers.append((time.monotonic() + delay, fn))

    def note(self, kind, *data):
        self.log.append((time.monotonic() - self.t0, kind, *data))

    def cursor(self):
        self.cid += 1
        self.feed(cursor(self.cid, 1))

    def hurt(self, serial, name, n):
        if serial in self.hp:
            self.hp[serial] = max(1, self.hp[serial] - n)
            self.feed(hits_pkt(serial, self.hp[serial], 100))
        self.feed(says(serial, name, f"-{n}"))

    def tick(self):
        """Recurring damage of the phase (a round every 0.5 s), then due timers."""
        now = time.monotonic()
        if now - self.swing_t >= 0.5:
            self.swing_t = now
            if self.phase in ("fight", "pair"):
                self.hurt(W1, "a shade wolf", 12)
                self.hurt(GRAVEBUG, "GraveRobber", 4)
            if self.phase == "pair":
                self.hurt(W2, "a shade wolf", 9)
                self.feed(says(PHOENIX, "AlaFlambe", "-6"))
            if self.phase == "on_us":
                self.hurt(SELF, "Logan Wolf", 8)
            if self.phase == "kill":
                self.hurt(W3, "a shade wolf", 15)
                self.hurt(SELF, "Logan Wolf", 4)
        now = time.monotonic()
        due = [f for t, f in self.timers if t <= now]
        self.timers = [(t, f) for t, f in self.timers if t > now]
        for f in due:
            f()

    def die(self, serial, corpse):
        self.dead_mobs.add(serial)
        self.feed(display_death(serial, corpse), ground_item(corpse, combat.CORPSE_GRAPHIC, SHADE_WOLF, SPOT[0] + 2, SPOT[1]),
                  delete(serial), corpse_flags(corpse, serial, "a shade wolf corpse"))

    def engage_w1(self):
        self.note("w1 engages")
        self.phase = "fight"
        self.feed(mobile20(W1, SPOT[0] + 2, SPOT[1], SHADE_WOLF, flags=0x40))
        self.hurt(GRAVEBUG, "GraveRobber", 20)

    def join_w2(self):
        self.note("w2 joins")
        self.phase = "pair"
        self.feed(mobile20(W2, SPOT[0] + 1, SPOT[1] + 2, SHADE_WOLF, flags=0x40), name_pkt(W2, "a shade wolf"),
                  says(PHOENIX, "AlaFlambe", "-6"))

    def both_die(self):
        self.note("w1 w2 die")
        self.phase = "after"
        self.die(W1, 0x4FE00101)
        self.die(W2, 0x4FE00102)
        self.at(1.0, self.w3_on_us)

    def w3_on_us(self):
        self.note("w3 on us")
        self.phase = "on_us"
        self.feed(mobile20(W3, SPOT[0], SPOT[1] - 1, SHADE_WOLF, flags=0x40), name_pkt(W3, "a shade wolf"))

    def w3_dies(self):
        self.note("w3 dies")
        self.phase = "done"
        self.die(W3, 0x4FE00103)

    def act(self, p):
        self.sent.append(p)
        self.rt.feed_packet("c2s", p)
        if p[0] == 0xAD:
            text = p[12:].rstrip(b"\x00").decode("utf-8", "replace")
            text = next((c for c in tamer.COMMANDS.values() if text.endswith(c)), text)
            self.note("say", text, p)
            if text == "All Guard Me" and self.phase == "idle":
                self.at(1.0, self.engage_w1)
            elif text == "All Kill":
                self.pending_skill = "kill"
                self.cursor()
            elif text.endswith(" Kill"):                    # one pet by name ("GraveRobber Kill")
                self.pending_skill = ("kill", re.search(r"(\w+) Kill$", text).group(1))
                self.cursor()
        elif p[0] == 0x12 and p[3] == 0x24:
            sid = int(p[4:-1].decode().split()[0])
            self.note("skill", sid)
            self.pending_skill = sid
            self.cursor()
        elif p[0] == 0x6C:
            target = int.from_bytes(p[7:11], "big")
            self.note("target", self.pending_skill, target)
            sid = self.pending_skill
            if sid == tamer.SKILL_PROVO and self.provo_first is None:
                self.provo_first = target
                self.feed(system_text(tamer.TEXT_INCITE_SECOND))
                self.cursor()
                return
            self.pending_skill, self.provo_first = None, None
            if sid == tamer.SKILL_DISCORD:
                self.feed(system_text("You play successfully, disrupting your opponent and weakening them "
                                      "significantly. (1m)"))
                if target == W1 and self.phase == "fight":
                    self.join_w2()
            elif sid == tamer.SKILL_PEACE:
                self.feed(system_text("You play successfully, pacifying your target. (38s)"))
                if target == W3:
                    self.at(0.5, self.w3_dies)
            elif sid == tamer.SKILL_PROVO:
                self.feed(system_text("You play successfully, provoking your targets. (30s)"))
                self.at(0.5, self.both_die)
            elif sid == "kill" and target == W3:
                self.phase = "kill"
        elif p[0] == 0x06 and int.from_bytes(p[1:5], "big") == VET:
            self.note("vet")
            if self.hp[GRAVEBUG] >= 95 and self.hp[SELF] >= 80:
                self.feed(system_text(tamer.TEXT_VET_NEEDLESS))
                return
            self.feed(system_text(tamer.TEXT_VET_BEGIN))

            def finish():
                self.hp[GRAVEBUG] = 100
                self.hp[SELF] = min(100, self.hp[SELF] + 15)
                self.feed(system_text(tamer.TEXT_VET_FINISH), hits_pkt(GRAVEBUG, 100, 100),
                          hits_pkt(SELF, self.hp[SELF], 100))
            self.at(0.4, finish)

    def state(self):
        self.tick()
        return super().state()

    movement = state


def pets_run():
    print("\n== pets (in process): guard first, bard skills only at what the pets fight, vet, All Kill, pet down ==")
    import loop_hunt
    from agent_link import Abort, Link
    for name in ("wait", "pos", "open_containers"):
        setattr(TamerLink, name, getattr(Link, name))
    fast = {"SKILL_GAP_S": 0.3, "CALM_SUCCESS_S": 0.6, "KILL_AFTER_S": 0.8, "GUARD_REPEAT_S": 0.5,
            "VET_BUSY_S": 1.0, "VET_IDLE_S": 0.3, "RES_TRY_S": 0.5}
    saved = {k: getattr(tamer, k) for k in fast}
    for k, v in fast.items():
        setattr(tamer, k, v)
    db = os.path.join(tempfile.mkdtemp(), "harness.db")
    store = memory.Memory(db)
    link = TamerLink()
    link.feed(login_pkt(), hits_pkt(SELF, 100, 100), equip(BACKPACK, 0x0E75, 0x15),
              contained(VET_BAG, 0x0E76, 1, BACKPACK), contained(VET, tamer.VET_SUPPLIES_GRAPHIC, 59, VET_BAG),
              mobile20(GRAVEBUG, SPOT[0] + 1, SPOT[1], 387, noto=2), name_pkt(GRAVEBUG, "GraveRobber"),
              hits_pkt(GRAVEBUG, 100, 100),
              mobile20(PHOENIX, SPOT[0], SPOT[1] + 1, 832, noto=2), name_pkt(PHOENIX, "AlaFlambe"),
              hits_pkt(PHOENIX, 100, 100),
              mobile20(W1, SPOT[0] + 5, SPOT[1], SHADE_WOLF), name_pkt(W1, "a shade wolf"))
    args = loop_hunt.arg_parser().parse_args(["--pets", "--pet", "GraveRobber", "--pet", "alaflambe", "--no-loot",
                                              "--retreat-at", "0.3", "--no-songs",
                                              "--human", "off", "--no-map",
                                              "--spot", str(SPOT[0]), str(SPOT[1]), "--memory", db])
    loop = loop_hunt.HuntLoop(link, store, args)
    try:
        st = loop.state()
        loop.team.setup(st)
        loop.start_visit(st)
        end = time.monotonic() + 40
        while link.phase != "done" and time.monotonic() < end:
            loop.tick()
        for _ in range(6):                                  # W3's death and the guard after it
            loop.tick()
        link.feed(var(0xBF, u16(0x19) + b"\x00" + u32(PHOENIX) + b"\x01"))   # bf 000b 0019 00 <serial> 01
        st = loop.state()
        waiting = loop.leave_reason(st)                     # vet supplies in the pack: its ghost is vetted first
        time.sleep(0.6)                                     # ...for RES_TRY_S
        st = loop.state()
        reason = loop.leave_reason(st)
        try:
            loop.go_back(reason or ("?", "attention"))
            back = "went back"
        except Abort as e:
            back = str(e)
    finally:
        for k, v in saved.items():
            setattr(tamer, k, v)
    juncs = store.junctures(limit=50)
    store.close()
    log = link.log
    t_of = {e[1]: e[0] for e in reversed(log) if e[1] in ("w1 engages", "w2 joins", "w1 w2 die", "w3 on us", "w3 dies")}
    says_ = [(x[0], x[2], x[3]) for x in log if x[1] == "say"]
    first_c2s = next((p for p in link.sent if p[0] in (0xAD, 0x12, 0x06, 0x05, 0x72)), None)
    check("the first act is 'All Guard Me', Razor-shaped (hue 0x03B1, double NUL) as the capture",
          first_c2s == bytes.fromhex("ad0020c003b10003454e550000300716b199416c6c204775617264204d650000"),
          first_c2s.hex() if first_c2s else None)
    aggressive = [x for x in log if (x[1] == "skill" or (x[1] == "say" and x[2] == "All Kill"))]
    check("nothing aggressive before the pets engaged W1 (no skill, no 'All Kill'): W1 waited for, not pulled",
          "w1 engages" in t_of and all(x[0] >= t_of["w1 engages"] for x in aggressive),
          f"{t_of} {aggressive[:2]}")
    skills = [(x[2], next((y[3] for y in log[i + 1:] if y[1] == "target"), None))
              for i, x in enumerate(log) if x[1] == "skill"]
    check("Discordance at W1 first (alone in the fight), then Provocation once W2 joins; no Peacemaking at the provoked "
          "W1; W3 discorded, then pacified",
          skills[:2] == [(tamer.SKILL_DISCORD, W1), (tamer.SKILL_PROVO, W1)] and (tamer.SKILL_PEACE, W1) not in skills
          and skills[2:] == [(tamer.SKILL_DISCORD, W3), (tamer.SKILL_PEACE, W3)], str(skills))
    targets = [(x[2], x[3]) for x in log if x[1] == "target"]
    i = next((k for k, (s, _) in enumerate(targets) if s == tamer.SKILL_PROVO), None)
    check("Provocation of the pair (tamer.PROVOKE_FIRST 'pairs'): our target W1 incited onto W2, fighting the phoenix "
          "(two cursors)",
          i is not None and targets[i:i + 2] == [(tamer.SKILL_PROVO, W1), (tamer.SKILL_PROVO, W2)], str(targets))
    vets = [x[0] for x in log if x[1] == "vet"]
    check("vet supplies for the hurt gravebug after W1 engaged, and for us while W3 hit us",
          any(t_of["w1 engages"] <= t < t_of.get("w1 w2 die", 1e9) for t in vets)
          and any(t_of.get("w3 on us", 1e9) <= t for t in vets), f"{vets} {t_of}")
    guards = [t for t, text, _ in says_ if text == "All Guard Me"]
    check("'All Guard Me' again after the kills", any(t > t_of.get("w1 w2 die", 1e9) for t in guards), str(guards))
    kills_said = [t for t, text, _ in says_ if text == "All Kill"]
    kill_target = next((x[3] for x in log if x[1] == "target" and x[2] == "kill"), None)
    check(f"'All Kill' at W3 only after it hit us for {fast['KILL_AFTER_S']} s; its cursor answered with W3",
          len(kills_said) == 1 and kills_said[0] >= t_of["w3 on us"] + fast["KILL_AFTER_S"] and kill_target == W3,
          f"{kills_said} {t_of} {kill_target:#x}" if kill_target else str(kills_said))
    check("three kills: W1 (target), W2 (the pets' fight, never our target), W3",
          loop.totals["kills"] == 3, str(loop.totals))
    sent_ids = {p[0] for p in link.sent}
    check("never war mode, an attack or a context menu pick (0x72, 0x05, 0xBF sub 0x15)",
          not sent_ids & {0x72, 0x05} and not any(p[0] == 0xBF and p[3:5] == b"\x00\x15" for p in link.sent),
          str(sorted(hex(i) for i in sent_ids)))
    check("every speech is a pet command, Razor-shaped",
          all(p == tamer.command(text) for _, text, p in says_), str([t for _, t, _ in says_]))
    check("the dead phoenix: no leave while the vet supplies may resurrect it (RES_TRY_S), then a leave; "
          "no going back in, a pet_down juncture",
          waiting is None and reason == ("AlaFlambe is dead", "attention") and "AlaFlambe is dead" in back
          and any(j["kind"] == "pet_down" for j in juncs), f"{reason} {back!r}")
    refused = []
    for text in ("GraveRobber release", "all release", "All Transfer", "release"):
        try:
            tamer.command(text)
        except ValueError:
            refused.append(text)
    check("pet commands that release or transfer are refused", len(refused) == 4 and tamer.irreversible("Release"),
          str(refused))


def elsewhere_run():
    print("\n== pets: a monster already fighting another player: 'All Kill' at it, no waiting for it to come on ==")
    # user 2026-10-17: "It 'waits for them to come on' but the mob is already aggro'd on something else"
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(TamerLink, name, getattr(Link, name))
    W4, OTHER = 0x00061E01, 0x00099001
    out = {}
    for case in ("busy", "busy, pets in war mode", "idle", "busy, winterlands"):
        busy, pets_war = case != "idle", 0x40 if "pets in war" in case else 0
        db = os.path.join(tempfile.mkdtemp(), "harness.db")
        store = memory.Memory(db)
        link = TamerLink()
        link.phase = "after"                                # no scripted fight of its own
        # live 2026-10-19 10:10:57-10:11:28: the guarding pets stay in war mode between fights, 7 tiles from a
        # tormented soul on Lord Phaze; read as "the pets are on it", no 'All Kill', and 15 s waiting for it twice.
        # Vet supplies in the pack: with none the runner leaves (HuntLoop.vet_leave), no fight
        link.feed(login_pkt(), hits_pkt(SELF, 100, 100), equip(BACKPACK, 0x0E75, 0x15),
                  contained(VET, tamer.VET_SUPPLIES_GRAPHIC, 59, BACKPACK),
                  mobile20(GRAVEBUG, SPOT[0] + 1, SPOT[1], 387, noto=2, flags=pets_war), name_pkt(GRAVEBUG, "GraveRobber"),
                  mobile20(PHOENIX, SPOT[0], SPOT[1] + 1, 832, noto=2, flags=pets_war), name_pkt(PHOENIX, "AlaFlambe"),
                  mobile20(W4, SPOT[0] + 5, SPOT[1], SHADE_WOLF, flags=0x40 if busy else 0), name_pkt(W4, "a shade wolf"),
                  human_pkt(OTHER, SPOT[0] + 6, SPOT[1], 1, player=True), name_pkt(OTHER, "Someone Else"))
        args = loop_hunt.arg_parser().parse_args(["--pets", "--pet", "GraveRobber", "--pet", "alaflambe", "--no-loot",
                                                  "--no-songs", "--human", "off", "--no-map",
                                                  "--spot", str(SPOT[0]), str(SPOT[1]), "--memory", db]
                                                 + (["--winterlands", "normal"] if "winterlands" in case else []))
        loop = loop_hunt.HuntLoop(link, store, args)
        try:
            loop.team.setup(loop.state())
            for _ in range(3):
                loop.team.fight(W4)
        finally:
            store.close()
        out[case] = [x[3] for x in link.log if x[1] == "target" and x[2] == "kill"]
    check("in war mode beside another player: 'All Kill' answered with it (the pets in war mode at our side too); "
          "idle beside him: no 'All Kill'",
          out["busy"] == [W4] and out["busy, pets in war mode"] == [W4] and out["idle"] == [], str(out))
    # user 2026-12-18: in Winterlands only allies' fights are theirs; "Someone Else" is no ally (no guild, notoriety 1)
    check("--winterlands: a monster fighting another (non-allied) player is ours: 'All Kill' at it",
          out["busy, winterlands"] == [W4], str(out))


def guard_first_run():
    print("\n== pets on 'All Follow Me', guard due, a monster swinging on us: 'All Guard Me' before any step ==")
    # live 2026-12-19 17:31:06-19 (hunt-20261219-173007-1e60): the Winterlands run-out ended beside a tundra shaman and
    # a tree spirit, the pets on follow; "keeping off the tank" every tick, no guard, Logan dead in 13 s
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(TamerLink, name, getattr(Link, name))
    W4 = 0x00061E01
    db = os.path.join(tempfile.mkdtemp(), "harness.db")
    store = memory.Memory(db)
    link = TamerLink()
    link.phase = "after"
    link.feed(login_pkt(), hits_pkt(SELF, 80, 100), equip(BACKPACK, 0x0E75, 0x15),
              contained(VET, tamer.VET_SUPPLIES_GRAPHIC, 59, BACKPACK),
              mobile20(GRAVEBUG, SPOT[0] + 1, SPOT[1], 387, noto=2), name_pkt(GRAVEBUG, "GraveRobber"),
              mobile20(PHOENIX, SPOT[0], SPOT[1] + 1, 832, noto=2), name_pkt(PHOENIX, "AlaFlambe"),
              mobile20(W4, SPOT[0] - 1, SPOT[1], SHADE_WOLF, flags=0x40), name_pkt(W4, "a shade wolf"))
    args = loop_hunt.arg_parser().parse_args(["--pets", "--pet", "GraveRobber", "--pet", "alaflambe", "--no-loot",
                                              "--no-songs", "--human", "off", "--no-map", "--spot", str(SPOT[0]),
                                              str(SPOT[1]), "--memory", db, "--winterlands", "normal"])
    loop = loop_hunt.HuntLoop(link, store, args)
    try:
        loop.team.setup(loop.state())
        loop.team.on_follow = True
        loop.team.arrived()
        link.feed(swing(W4, SELF), hits_pkt(SELF, 72, 100))
        loop.team.care(loop.state())
    finally:
        store.close()
    said = [x[2] for x in link.log if x[1] == "say"]
    check("the care's first act is 'All Guard Me'", said[:1] == ["All Guard Me"], str(said))


def wl_incoming_run():
    print("\n== --winterlands: an awake monster coming at us or on us with no pet near it: 'All Kill' before any step ==")
    # live 2026-12-19 22:24:00-22 (hunt-20261219-221815-f2ba): a slush in war mode came on while the pets fought
    # elsewhere; one hit on it at 22:24:01 made it `engaged` (a pet within 12) for 10 s, the steps off the tank walked
    # toward it, 100 -> 50, and 'All Kill' only at 22:24:22 (user: "not having the pets attack it")
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(TamerLink, name, getattr(Link, name))
    W4 = 0x00061E01
    out = {}
    for case, at, pet_dx, swings, hurt in (("coming, 3 off", 3, 8, False, False),
                                           ("hit once lately, the pets 8 off", 3, 8, False, True),
                                           ("on us, the pets 8 off", 1, 8, True, True),
                                           ("coming, 6 off", 6, 8, False, False),
                                           ("coming, a pet beside it", 3, 4, False, False)):
        db = os.path.join(tempfile.mkdtemp(), "harness.db")
        store = memory.Memory(db)
        link = TamerLink()
        link.phase = "after"
        link.feed(login_pkt(), hits_pkt(SELF, 100, 100), equip(BACKPACK, 0x0E75, 0x15),
                  contained(VET, tamer.VET_SUPPLIES_GRAPHIC, 59, BACKPACK),
                  mobile20(GRAVEBUG, SPOT[0] + pet_dx, SPOT[1], 387, noto=2), name_pkt(GRAVEBUG, "GraveRobber"),
                  mobile20(PHOENIX, SPOT[0] + pet_dx, SPOT[1] + 1, 832, noto=2), name_pkt(PHOENIX, "AlaFlambe"),
                  mobile20(W4, SPOT[0] + at, SPOT[1], SHADE_WOLF, flags=0x40), name_pkt(W4, "a shade wolf"))
        args = loop_hunt.arg_parser().parse_args(["--pets", "--pet", "GraveRobber", "--pet", "alaflambe", "--no-loot",
                                                  "--no-songs", "--human", "off", "--no-map", "--spot", str(SPOT[0]),
                                                  str(SPOT[1]), "--memory", db, "--winterlands", "normal"])
        loop = loop_hunt.HuntLoop(link, store, args)
        try:
            loop.team.setup(loop.state())
            loop.team.arrived()
            if swings:
                link.feed(swing(W4, SELF), hits_pkt(SELF, 80, 100))
            if hurt:
                loop.hurt_t[W4] = time.monotonic()
            out[case] = loop.team.wl_on_us_kill(loop.state())
        finally:
            store.close()
        out[case] = (out[case], [x[3] for x in link.log if x[1] == "target" and x[2] == "kill"])
    check("'All Kill' at one coming within 4 or on us with no pet within 3 of it, hit lately or not; not at 6 off, not "
          "with a pet beside it",
          out["coming, 3 off"] == (True, [W4]) and out["hit once lately, the pets 8 off"] == (True, [W4])
          and out["on us, the pets 8 off"] == (True, [W4]) and out["coming, 6 off"] == (False, [])
          and out["coming, a pet beside it"] == (False, []), str(out))


def wl_prize_run():
    print("\n== --winterlands: a corpse seen holding an item worth 3k+ is walked back to and kept queued ==")
    # user 2026-12-20: "When there's a loot item worth more than 3k on a corpse in winterlands we should loot it as a
    # priority; I went back to get a chromatic core"
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(TamerLink, name, getattr(Link, name))
    CORPSE, CORE, DYE = 0x40EE0001, 0x40EE0002, 0x40EE0003
    out = {}
    for case, inside in (("a chromatic core", {CORE: 0x0FB9}), ("a cheap dye", {DYE: 0x0EFF}), ("unopened", {})):
        db = os.path.join(tempfile.mkdtemp(), "harness.db")
        store = memory.Memory(db)
        link = TamerLink()
        link.feed(login_pkt(), hits_pkt(SELF, 100, 100))
        args = loop_hunt.arg_parser().parse_args(["--no-loot", "--no-songs", "--human", "off", "--no-map", "--spot",
                                                  str(SPOT[0]), str(SPOT[1]), "--memory", db, "--winterlands", "normal"])
        loop = loop_hunt.HuntLoop(link, store, args)
        loop.prices = {"loot:chromatic core": {"price_gp": 9000}, "loot:dye": {"price_gp": 50}}
        try:
            st = loop.state()
            st["world"]["items"].update({f"0x{s:08X}": {"graphic": g, "container": CORPSE, "amount": 1}
                                         for s, g in inside.items()})
            c = {"x": SPOT[0] + 20, "y": SPOT[1], "t": time.monotonic(), "corpse": CORPSE, "mob": 1,
                 "name": "a winterlands worker"}
            loop.corpses = [c]
            out[case] = (loop.wl_loot_ok(st, c), c in loop.corpses)
        finally:
            store.close()
    check("20 off: the core's corpse looted (kept queued); a dye's or an unopened one left the queue",
          out == {"a chromatic core": (True, True), "a cheap dye": (False, False), "unopened": (False, False)}, str(out))


def rejoin_level_run():
    print("\n== the walk back to a pet on another level (under a bridge) ends on its level ==")
    # live 2026-12-20 22:01:48-59: the pets at z 1 under the workshop bridge, the walk back ended on the deck at z 46
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(TamerLink, name, getattr(Link, name))
    out = {}
    for case, pz in (("45 below", -45), ("same level", 0)):
        db = os.path.join(tempfile.mkdtemp(), "harness.db")
        store = memory.Memory(db)
        link = TamerLink()
        link.feed(login_pkt(), hits_pkt(SELF, 100, 100),
                  mobile20(GRAVEBUG, SPOT[0] + 9, SPOT[1], 387, noto=2), name_pkt(GRAVEBUG, "GraveRobber"))
        args = loop_hunt.arg_parser().parse_args(["--pets", "--pet", "GraveRobber", "--no-loot", "--no-songs", "--human",
                                                  "off", "--no-map", "--spot", str(SPOT[0]), str(SPOT[1]), "--memory",
                                                  db, "--vet-range", "5"])
        loop = loop_hunt.HuntLoop(link, store, args)
        calls = []
        loop.mover.walk_to = lambda *a, **k: calls.append(k.get("z_ok"))
        pets = loop.team.pets
        loop.team.pets = lambda st: [{**p, "z": pz} for p in pets(st)]
        try:
            loop.team.setup(loop.state())
            st = loop.state()
            st["movement"]["pos"] = [*st["movement"]["pos"][:2], 0, *st["movement"]["pos"][3:]]
            loop.team.rejoin(st)
        finally:
            store.close()
        z_ok = calls[0] if calls else "no walk"
        out[case] = None if z_ok is None else "no walk" if z_ok == "no walk" else (z_ok(pz), z_ok(0))
    check("45 below: the walk's z_ok takes the pet's level, not ours; same level: no z_ok",
          out == {"45 below": (True, False), "same level": None}, str(out))


def left_behind_leave_run():
    print("\n== a leave's teleporter leaves a pet on the level behind: out of the roster for the leave, back at home ==")
    # live hunt-20261222-091902-e773 09:43:48-09:44:30, TT 3 -> 2: FlUOrencePugh left on level 3, the leave called off
    # at level 2's gate "the pets aren't with us", walked back among five awake monsters for her, Logan dead
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(TamerLink, name, getattr(Link, name))
    db = os.path.join(tempfile.mkdtemp(), "harness.db")
    store = memory.Memory(db)
    link = TamerLink()
    link.phase = "after"
    link.feed(login_pkt(), hits_pkt(SELF, 100, 100),
              mobile20(GRAVEBUG, SPOT[0] + 1, SPOT[1], 387, noto=2), name_pkt(GRAVEBUG, "GraveRobber"))
    args = loop_hunt.arg_parser().parse_args(["--pets", "--pet", "GraveRobber", "--no-loot", "--no-songs", "--human",
                                              "off", "--no-map", "--spot", str(SPOT[0]), str(SPOT[1]), "--memory", db])
    loop = loop_hunt.HuntLoop(link, store, args)
    try:
        loop.team.setup(loop.state())
        loop.team.arrived()
        link.feed(delete(GRAVEBUG))                 # through the teleporter: the pet stayed behind
        loop.team.landed(loop.state(), "in", leaving=True)
        on_leave = (dict(loop.team.roster), loop.team.together(loop.state()), loop.team.leave_reason(loop.state()))
        loop.team.landed(loop.state(), "home")
        at_home = dict(loop.team.roster)
        n = store.con.execute("SELECT COUNT(*) FROM junctures WHERE kind = 'pet_left_behind'").fetchone()[0]
    finally:
        store.close()
    check("left on the leave: off the roster (together, no 'out of view' leave for it); home: back on it, one juncture",
          on_leave[0] == {} and on_leave[1] and on_leave[2] is None and at_home == {GRAVEBUG: "GraveRobber"} and n == 1,
          f"leave {on_leave} home {at_home} junctures {n}")


def wl_guard_not_kill_run():
    print("\n== --winterlands: no 'All Kill' at a monster already on the pets ('All Guard Me' instead), nor at one no pet "
          "sees ==")
    # user 2026-12-20: "If a mob is aggo'd on the pets we don't need to issue a new 'All Kill' for it, we just need 'All
    # Guard Me'"; "it keeps all killing things the pets can't see"
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(TamerLink, name, getattr(Link, name))
    W4 = 0x00061E11
    out, sent, we_see = {}, {}, aggro.View.we_see
    for case in ("on the pets", "no pet sees it", "neither"):
        db = os.path.join(tempfile.mkdtemp(), "harness.db")
        store = memory.Memory(db)
        link = TamerLink()
        link.phase = "after"
        pet_dx = 4 if case == "on the pets" else 8
        link.feed(login_pkt(), hits_pkt(SELF, 100, 100),
                  mobile20(GRAVEBUG, SPOT[0] + pet_dx, SPOT[1], 387, noto=2), name_pkt(GRAVEBUG, "GraveRobber"),
                  mobile20(W4, SPOT[0] + 5, SPOT[1], SHADE_WOLF, flags=0x40), name_pkt(W4, "a shade wolf"))
        args = loop_hunt.arg_parser().parse_args(["--pets", "--pet", "GraveRobber", "--no-loot", "--no-songs", "--human",
                                                  "off", "--no-map", "--spot", str(SPOT[0]), str(SPOT[1]), "--memory",
                                                  db, "--winterlands", "normal"])
        loop = loop_hunt.HuntLoop(link, store, args)
        try:
            loop.team.setup(loop.state())
            loop.team.arrived()
            loop.team.guard_t = -1e9
            if case == "on the pets":
                loop.hurt_t[GRAVEBUG] = time.monotonic()
            if case == "no pet sees it":
                loop.team.pet_sight_step = lambda s: False
                aggro.View.we_see = lambda *a: False
            n = len(link.log)
            loop.team.all_kill(W4)
            sent[case] = not loop.team.kill_unseen(loop.state(), W4, time.monotonic())
        finally:
            aggro.View.we_see = we_see
            store.close()
        out[case] = ([x[2] for x in link.log[n:] if x[1] == "say"],
                     [x[3] for x in link.log[n:] if x[1] == "target" and x[2] == "kill"])
    # live 2026-12-24 14:44:14-33 (hunt-20261224-143106-ff17): fight's 'All Kill' again on every tick, all_kill sending
    # nothing, Logan standing there 19 s
    check("...and right after, the rules hold their next 'All Kill' at it (kill_unseen) and go on to something else",
          sent == {"on the pets": False, "no pet sees it": False, "neither": True}, str(sent))
    check("on the pets: 'All Guard Me', no 'All Kill'; no pet sees it: nothing said; else 'All Kill' at it",
          out["on the pets"] == (["All Guard Me"], []) and out["no pet sees it"] == ([], [])
          and out["neither"] == (["All Kill"], [W4]), str(out))


def wl_retry_run():
    print("\n== --winterlands: an 'All Kill' no pet took goes again after 3 s, at most 3 times ==")
    # live 2026-12-20 00:02:07-25 and 00:04:31-50 (hunt-20261219-235642-dccf): 'All Kill' at a workshop overseer and an
    # enforcer, the pets never went to them, the next 'All Kill' 18 s later; the enforcer killed Logan
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(TamerLink, name, getattr(Link, name))
    W4 = 0x00061E01
    out = {}
    # the pets 5 off it: 3 s + 0.4 s for each of the 2 tiles beyond ALONE_R = 3.8 s
    for case, pet_dx, ago, tries in (("4 s ago, no pet on it", 8, 4.0, 1), ("3.5 s ago, the pets 5 off", 8, 3.5, 1),
                                     ("4 s ago, a pet beside it", 4, 4.0, 1), ("3 tries spent", 8, 4.0, 3),
                                     ("13 s ago", 8, 13.0, 3)):
        db = os.path.join(tempfile.mkdtemp(), "harness.db")
        store = memory.Memory(db)
        link = TamerLink()
        link.phase = "after"
        link.feed(login_pkt(), hits_pkt(SELF, 100, 100), equip(BACKPACK, 0x0E75, 0x15),
                  contained(VET, tamer.VET_SUPPLIES_GRAPHIC, 59, BACKPACK),
                  mobile20(GRAVEBUG, SPOT[0] + pet_dx, SPOT[1], 387, noto=2), name_pkt(GRAVEBUG, "GraveRobber"),
                  mobile20(PHOENIX, SPOT[0] + pet_dx, SPOT[1] + 1, 832, noto=2), name_pkt(PHOENIX, "AlaFlambe"),
                  mobile20(W4, SPOT[0] + 3, SPOT[1], SHADE_WOLF, flags=0x40), name_pkt(W4, "a shade wolf"))
        args = loop_hunt.arg_parser().parse_args(["--pets", "--pet", "GraveRobber", "--pet", "alaflambe", "--no-loot",
                                                  "--no-songs", "--human", "off", "--no-map", "--spot", str(SPOT[0]),
                                                  str(SPOT[1]), "--memory", db, "--winterlands", "normal"])
        loop = loop_hunt.HuntLoop(link, store, args)
        try:
            st = loop.team.setup(loop.state()) or loop.state()
            now = time.monotonic()
            loop.team.kill_t[W4], loop.team.kill_tries[W4] = now - ago, tries
            mob = st["world"]["mobiles"][f"0x{W4:08X}"]
            out[case] = loop.team.wl_kill_due(st, W4, mob, now)
        finally:
            store.close()
    check("again once 3 s and 0.4 s a tile the pets still have to go have passed with no pet on it; not sooner, not with "
          "a pet beside it, not past 3 tries; any after 12 s",
          out == {"4 s ago, no pet on it": True, "3.5 s ago, the pets 5 off": False, "4 s ago, a pet beside it": False,
                  "3 tries spent": False, "13 s ago": True}, str(out))


def wl_brood_run():
    print("\n== --winterlands: 'All Kill' at a gripping tentacle goes at its wintergrip; none in sight: no 'All Kill' ==")
    # user 2026-12-20: "don't target the tentacles, only the wintergrip; once it dies so do the tentacles"
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(TamerLink, name, getattr(Link, name))
    T1, WG = 0x00061E01, 0x00061E02
    out = {}
    for case in ("its wintergrip 3 off", "no wintergrip"):
        db = os.path.join(tempfile.mkdtemp(), "harness.db")
        store = memory.Memory(db)
        link = TamerLink()
        link.phase = "after"
        pkts = [login_pkt(), hits_pkt(SELF, 100, 100), equip(BACKPACK, 0x0E75, 0x15),
                contained(VET, tamer.VET_SUPPLIES_GRAPHIC, 59, BACKPACK),
                mobile20(GRAVEBUG, SPOT[0] + 1, SPOT[1], 387, noto=2), name_pkt(GRAVEBUG, "GraveRobber"),
                mobile20(PHOENIX, SPOT[0], SPOT[1] + 1, 832, noto=2), name_pkt(PHOENIX, "AlaFlambe"),
                mobile20(T1, SPOT[0] + 2, SPOT[1], SHADE_WOLF, flags=0x40), name_pkt(T1, "a gripping tentacle")]
        if case == "its wintergrip 3 off":
            pkts += [mobile20(WG, SPOT[0] + 5, SPOT[1], SHADE_WOLF, flags=0x40), name_pkt(WG, "a wintergrip")]
        link.feed(*pkts)
        args = loop_hunt.arg_parser().parse_args(["--pets", "--pet", "GraveRobber", "--pet", "alaflambe", "--no-loot",
                                                  "--no-songs", "--human", "off", "--no-map", "--spot", str(SPOT[0]),
                                                  str(SPOT[1]), "--memory", db, "--winterlands", "normal"])
        loop = loop_hunt.HuntLoop(link, store, args)
        try:
            loop.team.setup(loop.state())
            loop.team.all_kill(T1)
            picked = loop.pick_target(loop.state())
        finally:
            store.close()
        out[case] = ([x[3] for x in link.log if x[1] == "target" and x[2] == "kill"], picked)
    check("the wintergrip gets the 'All Kill', the tentacle never is the target; no wintergrip: no 'All Kill'",
          out["its wintergrip 3 off"] == ([WG], WG) and out["no wintergrip"] == ([], None), str(out))


def break_home_run():
    print("\n== the gate's break: due in a visit winds it down; at home it is started and waited out ==")
    # user 2026-12-20: "you can't take a break inside a dungeon, fix that" (live 14:42:42 in Tidal Tomb level 3)
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(TamerLink, name, getattr(Link, name))
    db = os.path.join(tempfile.mkdtemp(), "harness.db")
    store = memory.Memory(db)
    link = TamerLink()
    link.feed(login_pkt(), hits_pkt(SELF, 100, 100))
    calls, answers = [], [{"state": "break", "break_until": time.time() + 1}, {"state": "running", "break_until": None}]

    def gate(action=None):
        calls.append(action)
        return answers.pop(0) if answers else {"state": "running"}
    link.gate = gate
    args = loop_hunt.arg_parser().parse_args(["--no-loot", "--human", "off", "--no-map", "--spot", str(SPOT[0]),
                                              str(SPOT[1]), "--memory", db])
    loop = loop_hunt.HuntLoop(link, store, args)
    saved = loop_hunt.BREAK_POLL_S
    loop_hunt.BREAK_POLL_S = 0.01
    try:
        st = loop.state()
        far = loop.break_at_home({**st, "gate": {"next_break_in_s": 3600}})
        due = loop.break_watch({**st, "gate": {"break_due_at": time.time(), "break_starts_in_s": 600}})
        taken = loop.break_at_home({**st, "gate": {"break_due_at": time.time()}})
        soon = loop.break_at_home({**st, "gate": {"next_break_in_s": 600}})
        # the daily budget (live 23:49:55: spent mid-visit on Aegis Keep level 3, every act refused till midnight)
        budget = (loop.budget_watch({**st, "gate": {"daily_remaining_s": 3600}}),
                  loop.budget_watch({**st, "gate": {"daily_remaining_s": 600}}), loop.budget_low)
        # it reopens at midnight (live 2026-12-21 23:17: 49 min left with midnight 43 min off)
        old_mid = loop_hunt.to_local_midnight
        try:
            loop_hunt.to_local_midnight = lambda: 300.0
            near_mid = (loop.budget_left({**st, "gate": {"daily_remaining_s": 600, "daily_cap_s": 50400}}),
                        loop.budget_left({**st, "gate": {"daily_remaining_s": 200, "daily_cap_s": 50400}}))
        finally:
            loop_hunt.to_local_midnight = old_mid
    finally:
        loop_hunt.BREAK_POLL_S = saved
        store.close()
    check("the daily budget: an hour left goes on; 10 min left winds the visit down",
          budget == (False, True, True), str(budget))
    check("5 min to midnight: 10 min left can't run out today (midnight + the new cap); 3 min left still can",
          near_mid == (300.0 + 50400, 200.0), str(near_mid))
    check("an hour off: none; due: the visit winds down, at home 'break' sent and waited out (break_due cleared); "
          "10 min off at home: taken now", (far, due, taken, loop.break_due, soon, calls[0])
          == (False, True, True, False, True, "break"), str((far, due, taken, loop.break_due, soon, calls)))


def wl_low_pay_run():
    print("\n== --winterlands: an idle tree spirit is pulled only when nothing better is in reach ==")
    # user 2026-12-20: "I feel like fighting tree spirits is a trap"; winterlands.LOW_PAY
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(TamerLink, name, getattr(Link, name))
    TS, WK = 0x00062001, 0x00062002
    out = {}
    for case in ("a worker farther", "the tree spirit alone"):
        db = os.path.join(tempfile.mkdtemp(), "harness.db")
        store = memory.Memory(db)
        link = TamerLink()
        pkts = [login_pkt(), hits_pkt(SELF, 100, 100),
                mobile20(GRAVEBUG, SPOT[0] + 1, SPOT[1], 387, noto=2), name_pkt(GRAVEBUG, "GraveRobber"),
                mobile20(TS, SPOT[0] + 3, SPOT[1], SHADE_WOLF), name_pkt(TS, "a tree spirit")]
        if case == "a worker farther":
            pkts += [mobile20(WK, SPOT[0] + 6, SPOT[1], SHADE_WOLF), name_pkt(WK, "a winterlands worker")]
        link.feed(*pkts)
        args = loop_hunt.arg_parser().parse_args(["--pets", "--pet", "GraveRobber", "--no-loot", "--no-songs", "--human",
                                                  "off", "--no-map", "--spot", str(SPOT[0]), str(SPOT[1]),
                                                  "--memory", db, "--winterlands", "normal"])
        loop = loop_hunt.HuntLoop(link, store, args)
        try:
            loop.team.setup(loop.state())
            out[case] = loop.pick_target(loop.state())
        finally:
            store.close()
    check("the worker 6 off before the tree spirit 3 off; the tree spirit when it is all there is",
          out == {"a worker farther": WK, "the tree spirit alone": TS}, str(out))


def wl_shared_run():
    print("\n== --winterlands: another player's hurt monster is passed over; an untouched one comes first ==")
    # a kill pays full score x (our damage share)^2 (know #17418); user 2026-12-21: "pass on mobs below 66% that aren't
    # attacking us or the pets and that we haven't damaged, and prefer untouched mobs"
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(TamerLink, name, getattr(Link, name))
    HURT, FULL = 0x00062101, 0x00062102
    out = {}
    for case, hurt_hits, full_too, ours in (("40 %, a full one farther", 40, True, False),
                                            ("40 % alone", 40, False, False),
                                            ("80 %, a full one farther", 80, True, False),
                                            ("80 % alone", 80, False, False),
                                            ("40 % ours already, a full one farther", 40, True, True)):
        db = os.path.join(tempfile.mkdtemp(), "harness.db")
        store = memory.Memory(db)
        link = TamerLink()
        pkts = [login_pkt(), hits_pkt(SELF, 100, 100),
                mobile20(GRAVEBUG, SPOT[0] + 1, SPOT[1], 387, noto=2), name_pkt(GRAVEBUG, "GraveRobber"),
                mobile20(HURT, SPOT[0] + 3, SPOT[1], SHADE_WOLF), name_pkt(HURT, "a winterlands worker"),
                hits_pkt(HURT, hurt_hits, 100)]
        if full_too:
            pkts += [mobile20(FULL, SPOT[0] + 6, SPOT[1], SHADE_WOLF), name_pkt(FULL, "a winterlands worker"),
                     hits_pkt(FULL, 100, 100)]
        link.feed(*pkts)
        args = loop_hunt.arg_parser().parse_args(["--pets", "--pet", "GraveRobber", "--no-loot", "--no-songs", "--human",
                                                  "off", "--no-map", "--spot", str(SPOT[0]), str(SPOT[1]),
                                                  "--memory", db, "--winterlands", "normal"])
        loop = loop_hunt.HuntLoop(link, store, args)
        try:
            loop.team.setup(loop.state())
            if ours:
                loop.hurt_t[HURT] = time.monotonic()
            out[case] = loop.pick_target(loop.state())
        finally:
            store.close()
    want = {"40 %, a full one farther": FULL, "40 % alone": None, "80 %, a full one farther": FULL,
            "80 % alone": HURT, "40 % ours already, a full one farther": HURT}
    check("under 66 % and not ours: passed over; over 66 %: only when no untouched one is in reach; ours: kept",
          out == want, str(out))


def unseen_moved_run():
    print("\n== a 'cannot be seen' target that moved into our sight is no longer blocked ==")
    # live 2026-12-20 09:11:25-36: refused behind the workshop wall, it came round and carved Logan 6 s unanswered
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(TamerLink, name, getattr(Link, name))
    E = 0x00061F01
    db = os.path.join(tempfile.mkdtemp(), "harness.db")
    store = memory.Memory(db)
    link = TamerLink()
    link.feed(login_pkt(), hits_pkt(SELF, 100, 100),
              mobile20(GRAVEBUG, SPOT[0] + 1, SPOT[1], 387, noto=2), name_pkt(GRAVEBUG, "GraveRobber"),
              mobile20(E, SPOT[0] + 6, SPOT[1], SHADE_WOLF, flags=0x40), name_pkt(E, "a winterlands enforcer"))
    args = loop_hunt.arg_parser().parse_args(["--pets", "--pet", "GraveRobber", "--no-loot", "--no-songs", "--human",
                                              "off", "--no-map", "--spot", str(SPOT[0]), str(SPOT[1]),
                                              "--memory", db, "--winterlands", "normal"])
    loop = loop_hunt.HuntLoop(link, store, args)
    try:
        team, now = loop.team, time.monotonic()
        st = loop.state()
        team.effects[E] = {"los": now + tamer.LOS_BLOCK_S, "los_at": team.sight_pair(st, E)}
        before = team.kill_unseen(st, E, now)
        link.feed(mobile20(E, SPOT[0] + 1, SPOT[1] + 1, SHADE_WOLF, flags=0x40))
        after = team.kill_unseen(loop.state(), E, now)
    finally:
        store.close()
    check("blocked where it was refused; beside us and in sight 1 s later: not blocked", (before, after) == (True, False),
          str((before, after)))


def wl_loot_run():
    print("\n== --winterlands: gold looted only while the pets' fight leaves us the time ==")
    # user 2026-12-19: "there is time where Logan is not busy when he could be looting gold in Winterlands and lose no
    # time"
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(TamerLink, name, getattr(Link, name))
    W4 = 0x00061E01
    out = {}
    for case, hits, pet_dx, engaged, corpse_dx in (("fight at 80 %, corpse 4 off", 80, 3, True, -4),
                                                    ("fight at 20 %, corpse 4 off", 20, 3, True, -4),
                                                    ("no fight, corpse 4 off", 80, 3, False, -4),
                                                    ("fight, the pets 6 off it", 80, 9, True, -4),
                                                    ("no fight, corpse in reach", 80, 3, False, -1),
                                                    ("corpse 15 off", 80, 3, True, -15)):
        db = os.path.join(tempfile.mkdtemp(), "harness.db")
        store = memory.Memory(db)
        link = TamerLink()
        link.phase = "after"
        link.feed(login_pkt(), hits_pkt(SELF, 100, 100), equip(BACKPACK, 0x0E75, 0x15),
                  contained(VET, tamer.VET_SUPPLIES_GRAPHIC, 59, BACKPACK),
                  mobile20(GRAVEBUG, SPOT[0] + pet_dx, SPOT[1], 387, noto=2), name_pkt(GRAVEBUG, "GraveRobber"),
                  mobile20(PHOENIX, SPOT[0] + pet_dx, SPOT[1] + 1, 832, noto=2), name_pkt(PHOENIX, "AlaFlambe"),
                  mobile20(W4, SPOT[0] + 3, SPOT[1] + 1, SHADE_WOLF, flags=0x40), name_pkt(W4, "a shade wolf"),
                  hits_pkt(W4, hits, 100))
        args = loop_hunt.arg_parser().parse_args(["--pets", "--pet", "GraveRobber", "--pet", "alaflambe",
                                                  "--no-songs", "--human", "off", "--no-map", "--spot", str(SPOT[0]),
                                                  str(SPOT[1]), "--memory", db, "--winterlands", "normal"])
        loop_hunt.winterlands_args(args)
        loop = loop_hunt.HuntLoop(link, store, args)
        try:
            loop.team.setup(loop.state())
            loop.engaged = W4 if engaged else None
            c = {"mob": 0x00061E09, "name": "a tree spirit", "x": SPOT[0] + corpse_dx, "y": SPOT[1],
                 "t": time.monotonic()}
            loop.corpses.append(c)
            out[case] = (loop.wl_loot_ok(loop.state(), c), c in loop.corpses)
        finally:
            store.close()
    check("looted 4 off while a pet is on the target at 30 %+; not at 20 %, not with no fight, not with the pets off "
          "it; in reach at any time; 15 off left behind",
          out == {"fight at 80 %, corpse 4 off": (True, True), "fight at 20 %, corpse 4 off": (False, True),
                  "no fight, corpse 4 off": (False, True), "fight, the pets 6 off it": (False, True),
                  "no fight, corpse in reach": (True, True), "corpse 15 off": (False, False)}, str(out))


def step_in_fight_run():
    print("\n== the step-in's hold ends once the monster is in war mode and the pets are on it, not at 10 s ==")
    # live 2026-12-19 16:19:19-24 (hunt-20261219-161551-c22a, run review finding 2): the chaos knight in war mode taking
    # the pets' -152 ... -581, the hold ran to 'in war mode after 10 s with no act'; the Discordance only at 16:19:27
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(TamerLink, name, getattr(Link, name))
    W4 = 0x00061E01
    out = {}
    for case in ("a number on it", "a pet at it in war mode", "awake, no pet near"):
        db = os.path.join(tempfile.mkdtemp(), "harness.db")
        store = memory.Memory(db)
        link = TamerLink()
        link.phase = "after"
        far = case == "awake, no pet near"
        at = (SPOT[0] + 5, SPOT[1])
        bug = (at[0] - 1, at[1]) if case == "a pet at it in war mode" else (SPOT[0] - 1, SPOT[1])
        link.feed(login_pkt(), hits_pkt(SELF, 100, 100), equip(BACKPACK, 0x0E75, 0x15),
                  contained(VET, tamer.VET_SUPPLIES_GRAPHIC, 59, BACKPACK),
                  mobile20(GRAVEBUG, *bug, 387, noto=2, flags=0x40 if case == "a pet at it in war mode" else 0),
                  name_pkt(GRAVEBUG, "GraveRobber"),
                  mobile20(PHOENIX, SPOT[0], SPOT[1] + 1, 832, noto=2), name_pkt(PHOENIX, "AlaFlambe"),
                  mobile20(W4, *(at if not far else (SPOT[0] + 13, SPOT[1])), SHADE_WOLF, flags=0x40),
                  name_pkt(W4, "a shade wolf"))
        args = loop_hunt.arg_parser().parse_args(["--pets", "--pet", "GraveRobber", "--pet", "alaflambe", "--no-loot",
                                                  "--no-songs", "--human", "off", "--no-map", "--spot", str(SPOT[0]),
                                                  str(SPOT[1]), "--memory", db])
        loop = loop_hunt.HuntLoop(link, store, args)
        try:
            loop.team.setup(loop.state())
            now = time.monotonic()
            loop.team.stepin = {"serial": W4, "kind": "shade wolf", "tile": SPOT, "t": now - 2.0, "pet": "GraveRobber"}
            if case == "a number on it":
                loop.hurt_t[W4] = now                    # the pets' "-152" over it, 2 s after the step-in
            held = loop.team.step_in_watch(loop.state())
            out[case] = (held, loop.team.stepin is None)
        finally:
            store.close()
    check("2 s after the step-in, in war mode: a number on it or a pet in war mode beside it ends the hold; awake with "
          "no pet near, it holds (STEP_IN_WAIT_S)",
          out == {"a number on it": (False, True), "a pet at it in war mode": (False, True),
                  "awake, no pet near": (True, False)}, str(out))


def winterlands_death_run():
    print("\n== --winterlands: a death in a session goes to the wandering healer (WinterlandsDeath), elsewhere an Abort ==")
    # user 2026-12-19: "the winterlands run should do that [resurrect at the healer] when it dies instead of exiting"
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(TamerLink, name, getattr(Link, name))
    out = {}
    for case, more in (("winterlands", ["--winterlands", "normal"]), ("dungeon", [])):
        db = os.path.join(tempfile.mkdtemp(), "harness.db")
        store = memory.Memory(db)
        link = TamerLink()
        link.phase = "after"
        link.feed(login_pkt(), hits_pkt(SELF, 0, 100), equip(BACKPACK, 0x0E75, 0x15),
                  mobile20(GRAVEBUG, SPOT[0] + 1, SPOT[1], 387, noto=2), name_pkt(GRAVEBUG, "GraveRobber"),
                  mobile20(PHOENIX, SPOT[0], SPOT[1] + 1, 832, noto=2), name_pkt(PHOENIX, "AlaFlambe"))
        args = loop_hunt.arg_parser().parse_args(["--pets", "--pet", "GraveRobber", "--pet", "alaflambe", "--no-loot",
                                                  "--no-songs", "--human", "off", "--no-map", "--spot", str(SPOT[0]),
                                                  str(SPOT[1]), "--memory", db] + more)
        loop = loop_hunt.HuntLoop(link, store, args)
        loop.visit = {"visit": 1}
        try:
            loop.died(loop.link.state(), "ghost body")
            out[case] = "returned"
        except loop_hunt.WinterlandsDeath:
            out[case] = "WinterlandsDeath"
        except loop_hunt.Abort:
            out[case] = "Abort"
        finally:
            store.close()
    check("in a Winterlands session the death goes on to the healer; in a dungeon it ends the run",
          out == {"winterlands": "WinterlandsDeath", "dungeon": "Abort"}, str(out))


class RosterLink(RightsLink):
    """Answers a single click on one of `tags` with the server's pet line under its label (type 0, hue 946)."""

    def __init__(self, tags):
        super().__init__()
        self.tags, self.clicked = tags, []

    def act(self, p):
        super().act(p)
        if p[0] == 0x09:
            s = int.from_bytes(p[1:5], "big")
            self.clicked.append(s)
            if s in self.tags:
                self.feed(says(s, self.tags[s][0], self.tags[s][1], kind=0, hue=946))


def roster_run():
    print("\n== pets: the roster is whatever tamed pets stand beside us, whichever were remembered ==")
    # live 2026-10-24 21:11: the user brought GirthyEarthy, fireminion and a searing imp instead of GraveRobber and
    # AlaFlambe; no "(tame)" line had come for them (the server sends it on a click), so the remembered pair, not in
    # view, left no roster: "--pets: no pet of ours in view" (user: "so I can bring whatever pets I want")
    import loop_hunt
    from agent_link import Link
    for name in ("wait", "pos", "open_containers"):
        setattr(RosterLink, name, getattr(Link, name))
    GIRTHY, FIRE, IMP, OTHERS = 0x000E820F, 0x001D17E6, 0x006C15F9, 0x00731001
    out = {}
    for case in ("new pets, untagged", "a remembered pet in view and a new one beside us"):
        db = os.path.join(tempfile.mkdtemp(), "harness.db")
        store = memory.Memory(db)
        if case.startswith("new"):
            link = RosterLink({GIRTHY: ("GirthyEarthy", "(bonded)"), FIRE: ("fireminion", "(tame)"),
                               IMP: ("a searing imp", "(tame)")})
            link.feed(login_pkt(), name_pkt(SELF, "Logan Wolf"), hits_pkt(SELF, 100, 100), equip(BACKPACK, 0x0E75, 0x15),
                      mobile20(GIRTHY, SPOT[0], SPOT[1], 12, noto=2), name_pkt(GIRTHY, "GirthyEarthy"),
                      mobile20(FIRE, SPOT[0] + 1, SPOT[1], 776, noto=2), name_pkt(FIRE, "fireminion"),
                      mobile20(IMP, SPOT[0], SPOT[1] + 2, 74, noto=2), name_pkt(IMP, "a searing imp"),
                      mobile20(W1, SPOT[0] + 2, SPOT[1], SHADE_WOLF), name_pkt(W1, "a shade wolf"),
                      mobile20(OTHERS, SPOT[0] + 6, SPOT[1], 387, noto=1), name_pkt(OTHERS, "a gravebug"),
                      says(OTHERS, "a gravebug", "(bonded)", kind=0, hue=946))
        else:
            link = RosterLink({})
            link.feed(login_pkt(), name_pkt(SELF, "Logan Wolf"), hits_pkt(SELF, 100, 100), equip(BACKPACK, 0x0E75, 0x15),
                      mobile20(GRAVEBUG, SPOT[0] + 8, SPOT[1], 387, noto=2), name_pkt(GRAVEBUG, "GraveRobber"),
                      mobile20(GIRTHY, SPOT[0] + 1, SPOT[1], 12, noto=2), name_pkt(GIRTHY, "GirthyEarthy"),
                      says(GIRTHY, "GirthyEarthy", "(bonded)", kind=0, hue=946))
        args = loop_hunt.arg_parser().parse_args(["--pets", "--no-loot", "--no-songs", "--human", "off", "--no-map",
                                                  "--spot", str(SPOT[0]), str(SPOT[1]), "--memory", db])
        loop = loop_hunt.HuntLoop(link, store, args)
        try:
            character = loop.state()["world"]["self"].get("name")
            tamer.remember(store, character, {GRAVEBUG: "GraveRobber", PHOENIX: "AlaFlambe"})
            try:
                loop.team.setup(loop.state())
                roster = sorted(loop.team.roster)
            except Exception as e:                      # the old resolve: Abort, no pet of ours in view
                roster = repr(e)
            out[case] = (character, roster, sorted(link.clicked), sorted(tamer.remembered(store, character)))
        finally:
            store.close()
    check("new pets beside us, no pet line yet: each clicked once (not the shade wolf, not another's pet), all three "
          "the roster, and remembered for the next run",
          out["new pets, untagged"] == ("Logan Wolf", sorted([GIRTHY, FIRE, IMP]), sorted([GIRTHY, FIRE, IMP]),
                                        sorted([GIRTHY, FIRE, IMP])), str(out["new pets, untagged"]))
    check("a remembered pet in view 8 tiles off and a new tamed one beside us: both, no click",
          out["a remembered pet in view and a new one beside us"]
          == ("Logan Wolf", sorted([GRAVEBUG, GIRTHY]), [], sorted([GRAVEBUG, GIRTHY])),
          str(out["a remembered pet in view and a new one beside us"]))


SCENARIOS = {"default": {}, "staff": {"staff": True}, "fight": {"fight": FIGHT}, "crawl": {"crawl": True},
             "recall": {"recall": True}, "pause": {"pause": True}}


def run_parallel(names):
    """The proxy runs are independent (own ports, DB, log dir, sim): run each in a child process
    (`--child NAME`) at once, rights in process meanwhile, then print every run's output in the
    serial order, byte for byte; a child's check failures come back through HUNT_FAILURES_OUT."""
    ports = _free_ports(4 * len(names))               # held together: distinct across the children
    tmp = tempfile.mkdtemp(prefix="test_hunt_par_")
    kids = []
    for k, name in enumerate(names):
        out = os.path.join(tmp, f"{name}.json")
        env = dict(os.environ, HUNT_PORTS=",".join(map(str, ports[4 * k:4 * k + 4])), HUNT_FAILURES_OUT=out)
        kids.append((subprocess.Popen([PY, os.path.abspath(__file__), "--child", name], env=env,
                                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT), out))
    return kids, tmp


def reap(kids, tmp):
    """Stop the children still running (with their proxy and runner) and drop the scratch dir."""
    for p, _ in kids:
        if p.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
            else:
                p.kill()
            p.wait()
    shutil.rmtree(tmp, ignore_errors=True)


def collect(kids, tmp):
    try:
        for p, out in kids:
            data = p.communicate()[0]
            sys.stdout.flush()
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()
            if not os.path.exists(out):               # the child died (a traceback, as serial would)
                sys.exit(p.returncode or 1)
            FAILURES.extend(json.load(open(out, encoding="utf-8")))
    finally:
        reap(kids, tmp)


if __name__ == "__main__":
    only = sys.argv[1:]               # e.g. `crawl`: just that run (iterating); none: all of them
    import cpu_budget
    cpu_budget.limit()                # the scenario children inherit it: off the game's chiplet
    if only[:1] == ["--child"]:                       # one proxy run (run_parallel's child)
        try:
            asyncio.run(main(**SCENARIOS[only[1]]))
        except BaseException:
            print(f"(logs kept in {LOGDIR})")
            raise
        with open(os.environ["HUNT_FAILURES_OUT"], "w", encoding="utf-8") as fh:
            json.dump(FAILURES, fh)
        if FAILURES:
            print(f"(logs kept in {LOGDIR})")
        else:
            shutil.rmtree(LOGDIR, ignore_errors=True)
        sys.exit(0)
    shutil.rmtree(LOGDIR, ignore_errors=True)         # unused here: the children have their own
    kids, tmp = run_parallel([n for n in SCENARIOS if not only or n in only])
    try:
        if not only or "rights" in only:
            rights()
            soul_corpse()
            own_corpse()
            own_corpse_bag()
            weight_guard()
            gold_no_room()
            gold_no_room_core()
            leave_before_loot()
            gold_room_leave()
            leave_walk_rush()
            ally_courtesy()
            hands_off_courtesy()
            empty_corpses()
            overweight_drop()
        if not only or "pets" in only:
            pets_run()
            elsewhere_run()
            winterlands_death_run()
            wl_incoming_run()
            wl_loot_run()
            wl_retry_run()
            wl_brood_run()
            unseen_moved_run()
            wl_low_pay_run()
            wl_shared_run()
            break_home_run()
            wl_guard_not_kill_run()
            left_behind_leave_run()
            rejoin_level_run()
            wl_prize_run()
            guard_first_run()
            step_in_fight_run()
            roster_run()
        if not only or "gates" in only:
            leave_gates()
        if not only or "arrival" in only:
            arrival_run()
    except BaseException:                             # serial: the runs after it never started
        reap(kids, tmp)
        raise
    collect(kids, tmp)
    print("\n" + ("ALL PASS" if not FAILURES else f"FAILURES: {FAILURES}"))
    sys.exit(0 if not FAILURES else 1)
