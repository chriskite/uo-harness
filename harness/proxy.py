"""UO Outlands agent-harness proxy.

TCP relay between the stock Outlands ClassicUO client and the game server:

  client preamble (5B, cleartext)    -> logged, relayed
  server prelude (13B, cleartext)    -> byte 11 = S2C XOR key, byte 12 = C2S XOR key
  C2S (XOR c2s_key)                  -> decrypted, framed, walks rewritten, agent speech hue
                                        stamped, logged
  S2C (XOR s2c_key + per-packet      -> split into packets (uo/s2c.py), logged;
       Huffman, one flush = 1 packet)   movement packets filtered/rewritten

Agent injection: a localhost control listener (default 127.0.0.1:25941) accepts
length-prefixed (u16be) PLAINTEXT action packets (built by harness/actions.py).
Each accepted packet is processed exactly like client traffic (walk rewrite,
logging, XOR) and written into the client->server relay. Every frame gets a
u16be-prefixed reply: `OK`, or `ERR <reason>` (agent gate closed / no session /
key unknown / malformed packet / agent walk gated). Malformed frames also close
the control connection; the game relay is never affected.

Several clients (characters) may be connected at once. A control connection
picks its character with a frame `@char <selector>` (harness/charsel.py: a
0xSERIAL or a name) -> `OK <label>` / `ERR <reason>`; it stays bound to that
selector, which is re-resolved per frame. State requests carry `"char"`. With
one session no selector is needed; with several, a request without one fails
with `several sessions (A, B); pass char`.

Agent gate (harness/agent_gate.py): pause, kill switch, mandatory jittered
breaks (~2 h of agent activity) and the 8 h/day agent budget. It is checked
first for every injected frame, except the drop/equip that finishes an item
the agent lifted (not when killed). It is controlled and inspected on the state
port (`{"op": "gate", "action": ...}`), and every state response carries the
gate status. Persisted to `<logdir>/agent_budget.json` (--budget-file).

Movement (docs/MOVEMENT.md): the MoveAuthority owns seq + fastwalk key of every
walk from both senders and follows the server's own movement packets (0xBF
sub1 seeds, 0x22 confirms, 0x21 denies). ConfirmWalks for agent walks are
hidden from the client (it would treat them as bad steps and freeze its
walker); confirms for client walks are mapped back to the client's own seq.
Each hidden agent confirm is replaced, toward the client, by a fabricated S2C
0x21 at the player's server-true position, so the client's display follows the
character step by step (and, after quiet, once more if a rejection or late
confirm left it behind). It never sends a packet of its own to the server.

Speech: agent 0xAD built with actions.SPEECH_HUE_OWN gets the character's own
speech hue (`speech_hue`), so it matches the client's typing and Razor macros.

Client-only fixes after an agent answer (ANTICHEAT.md §8.11, §8.18): a gump the
agent answered gets a fabricated 0xBF sub 4 close; a target cursor the agent
answered gets a fabricated 0x6C cancel, and the client's reply to that spent
cursor is dropped (the only client packet the proxy ever drops).

Field of Souls alarms (soul_jar.py; user requests 2026-10-17), live sessions only (replays
never sound), each on its own thread:
- the first time an eerie corpse comes into view (any session; once per corpse) the proxy
  plays alerts.eerie (a ghostly wail) and emits proxy event `eerie_corpse` {serial, map, x, y, z};
- the first time this session's name-match eerie spirit comes into view in the Field of
  Souls it plays alerts.spirit (a rising chime) and emits `spirit_seen` {serial, name, x, y, z}.
The field map's record and clock (fos_field.FieldLog, per session, silent, replays too; the viz's
reaper heatmap and countdown): proxy events `fos_session`, `fos_mob`, `fos_corpse` and `fos_warning`
(90 s before the ejection, which a live session sounds with alerts.toll), and the state's `field`
{instance, spirit, named, ends, left_s, warn_s} while in the field (null otherwise).
Hunting Grounds (hunting_grounds.GroundsLog, per session, silent, replays too; the viz's badge and map
overlay): the state's `grounds` {left_s, held, turned_in, weapon, plan, bucks, ...} during a run (null otherwise).

Usage:
  python proxy.py [--listen-host 127.0.0.1] [--listen-port 2593]
                  [--upstream-host play.uooutlands.com] [--upstream-port 2593]
                  [--control-host 127.0.0.1] [--control-port 25941]
                  [--state-port 25942] [--logdir logs] [--budget-file PATH]
"""
import argparse
import asyncio
import collections
import json
import math
import os
import re
import time

from uo.packets import packet_length, C2S_OVERRIDES
from uo.s2c import PRELUDE_LEN, S2CStream, encode_packet, prelude_keys
from agent_gate import AgentGate
import actions
import alerts
import boat_alarm
import charsel
import cuo_profile
from memory import MemoryWriter
import pathfind
import fos_field
import hunting_grounds
import lag
import soul_jar
from world.runtime import WorldRuntime, C2S, S2C

CONTROL_MAX_FRAME = 4096
CLIENT_PREAMBLE_LEN = 5
RESYNC = b"\x22\x00\x00"
EVENT_CAP = 5000  # event envelopes kept for state-port readers
DIAG_TOP = 20     # packet_counts entries in the state response's diagnostics
INTENT_TEXT_MAX = 200  # chars of an agent intent's text (set_intent)
INTENT_HISTORY = 30    # recent agent intents kept in the state (set_intent)
INTENT_AI_MAX = 6000         # bytes of JSON in an intent's `ai` (set_intent)
INTENT_SPOT_MAX = 64        # chars of a lumber spot id (set_intent)
INTENT_WOODS_MAX = 32       # entries in an intent's per-wood log tally / run tally (set_intent)
INTENT_WOOD_NAME_MAX = 40   # chars of a wood name / tally key in it

# Movement timing (docs/MOVEMENT.md, sessions 20260929_142237/_143051/_144541):
RESYNC_REPLY_TIMEOUT_S = 1.5  # client resync: no 0xBF sub1 seed by then -> the server ignored it
REANCHOR_IDLE_S = 0.5         # timer re-anchor (after rejections/late confirms): quiet this long first
CONFIRM_TIMEOUT_S = 3.0       # walk unconfirmed this long -> treated as rejected (live max 2.31 s,
                              # server hitches; 20260930_123206, 091704)
LATE_CONFIRM_GRACE_S = 5.0    # a "rejected" walk's confirm is still recognized this long after
MAX_STEPS_IN_FLIGHT = 5       # stock client: Constants.MAX_STEP_COUNT unconfirmed steps at most
STALL_REJECTS = 3             # this many rejections in a row -> stop agent walks
SERVER_QUIET_S = 2.0          # no S2C packet this long -> the server is hitching, not rejecting walks (it
                              # answers the client's 0xFF ping every ~1.05 s; live 20261127_185204 23:19:38-20:14:
                              # 36 s of silence from the server, 3 walks "rejected", the lumber run aborted stalled)
SERVER_HITCH_MAX_S = 60.0     # a walk unconfirmed this long is rejected even while the server is silent
RUN_STEP_S = 0.2              # minimum agent step spacing, on-foot run / walk
WALK_STEP_S = 0.4             # (the server has a Speedhack violation category)
MOUNTED_RUN_STEP_S = 0.1      # mounted run / walk: the stock client's mounted cadence
MOUNTED_WALK_STEP_S = 0.2     # (user ride 20261002_153718: 53 steps, median 0.100 s, all confirmed)
TURN_STEP_S = 0.1             # ClassicUO TURN_DELAY: 100 ms on foot or mounted (user spin 20261227_221215: 99-105 ms)

# UO direction -> (dx, dy): 0=N 1=NE 2=E 3=SE 4=S 5=SW 6=W 7=NW
DIR_DELTA = ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1))


def hexd(b, limit=64):
    return b[:limit].hex()


def _u32(b: bytes, off: int) -> int:
    return int.from_bytes(b[off:off + 4], "big")


def close_gump_packet(gump_id: int) -> bytes:
    """S2C 0xBF sub 4 close generic gump: `bf 000d 0004 <gump id u32> <button u32 = 0>`."""
    return bytes.fromhex("bf000d0004") + gump_id.to_bytes(4, "big") + bytes(4)


# S2C 0x6C target cancel, byte-identical to the server's own (session 20260930_123206):
# `6c 00 00000000 03` + zero padding to the version-12 length of 27
TARGET_CANCEL_S2C = bytes.fromhex("6c000000000003") + bytes(20)
CURSOR_CANCEL = 3                 # 0x6C cursor type byte: 3 = cancel
CURSOR_V13 = b"\x00\x00\x00\x19"    # 0xFF sub: the server's target cursor since protocol 13 (world/parsers.py)


def _i32(b: bytes, off: int) -> int:
    return int.from_bytes(b[off:off + 4], "big", signed=True)


def _int_map(d, least: int | None) -> bool:
    """Whether `d` is an intent tally: {name: int} with at most INTENT_WOODS_MAX entries,
    names of 1..INTENT_WOOD_NAME_MAX chars, ints (not bools) of at least `least` (None: any)."""
    return isinstance(d, dict) and len(d) <= INTENT_WOODS_MAX and all(
        isinstance(k, str) and 0 < len(k) <= INTENT_WOOD_NAME_MAX
        and isinstance(n, int) and not isinstance(n, bool) and (least is None or n >= least)
        for k, n in d.items())


class MoveAuthority:
    """Owns the session's movement state: seq ladder, fastwalk key, walk
    confirmation routing, the player's server-true position, agent pacing and
    client re-anchoring. Sends nothing to the server on its own.

    - seq: every C2S walk (client + agent) is rewritten onto one ladder
      (last+1, wrap 0xFF -> 1). A server 0xBF sub1 seed (login / honored
      client resync) resets it to 0, and so does a server 0x21 deny. A rejected walk
      (no confirm within CONFIRM_TIMEOUT_S) leaves the server's expectation
      unchanged (session 142237), so the ladder rewinds to that walk's seq.
      The expired walks stay in `late` for LATE_CONFIRM_GRACE_S: a server hitch
      can confirm them after the timeout (20260930_123206: 2.0-2.3 s). While the
      server sends nothing at all (SERVER_QUIET_S, on_s2c) no walk times out (up to
      SERVER_HITCH_MAX_S); once it speaks again they get CONFIRM_TIMEOUT_S more
      (live 2026-11-27 23:19:38-20:14: a 36 s freeze read as 3 rejections). A late
      confirm is hidden from the client (its walker was reset by the re-anchor, so
      it would be a bad step and a resync) and moves the ladder past that seq.
      Agent walks wait while `late` is non-empty, so the agent never re-sends a
      seq the server may still confirm (091704: seq 109 went out twice).
    - key: the first walk after a seed must carry the seed's token (single
      use). A walk with key 0 in that position gets it stamped in. The client
      then still holds its own copy (`stale_token`), which is zeroed once when
      the client presents it, so the server never sees a spent token.
    - client walker resets: a client seq 0 after a client walk since the last
      deny/seed/re-anchor (the client does this after a teleporter) goes out as
      sent, the walks in flight become late confirms, and the client is
      re-anchored to the server-true tile (docs/MOVEMENT.md, 20261014_210020).
    - confirms: the server confirms every accepted walk (S2C `22 <seq> ..`).
      The client treats a confirm for a step it never sent as a bad step
      (frozen walker), so agent confirms are hidden, and client confirms are
      rewritten to the client's own seq.
    - position: anchored by the server's self 0x1B/0x20/0x77/0x21, advanced by
      each confirmed walk (a walk in a new direction only turns). Confirms
      carry no z, so `z_fn(x, y, z, direction)` (the client's walk rules on the
      map, SessionTap._step_z) gives the z after each step, as the client
      computes it itself (Pathfinder CalculateNewZ). Without it (no map for the
      facet, or the rules disagree with the server) z keeps its last value
      until the next server anchor.
    - re-anchor: hidden confirms mean the client doesn't see agent movement.
      In place of each hidden agent confirm (nothing else in flight), the
      proxy hands the CLIENT a fabricated 0x21 DenyWalk with the true position
      and facing; the movement timer does the same after REANCHOR_IDLE_S of
      quiet when a rejection or late confirm left the client stale. The
      client's DenyWalk handler resets its walker and places the player there.
      Nothing reaches the server. z is the tracked z above.
    """

    __slots__ = ("next_seq", "armed_token", "stale_token", "inflight", "late", "late_until",
                 "resync_sent_at", "last_walk_at", "client_stale", "rejects_in_row", "self_serial",
                 "pos", "z_fn", "z_misses", "client_seq", "heard_at", "quiet_end")

    def __init__(self):
        self.next_seq = 0
        self.armed_token = None      # token the next walk must carry (latest seed/push)
        self.stale_token = None      # client's copy of a token the proxy already spent
        self.inflight = {}           # ladder seq -> (src, sender's own seq, direction, sent_at)
        self.late = {}               # expired in-flight walks whose confirm may still come
        self.late_until = None       # when `late` is dropped (then they were rejected)
        self.resync_sent_at = None   # a client resync awaits the server's seed
        self.last_walk_at = None
        self.client_stale = False    # client display may differ from the server position
        self.rejects_in_row = 0
        self.self_serial = None
        self.pos = None              # [x, y, z, facing 0-7], server truth
        self.z_fn = None             # (x, y, z, direction) -> z after the step, or None
        self.z_misses = 0            # confirmed moves the map rules couldn't place
        self.client_seq = None       # the client's own seq on its last walk since the last deny/seed
        self.heard_at = None         # monotonic time of the server's last packet (on_s2c)
        self.quiet_end = None        # when the server last spoke again after a silence (SERVER_QUIET_S)

    # ---- C2S ----
    def on_c2s_walk(self, pkt: bytearray, src: str, now: float) -> tuple[str, str] | None:
        """Rewrite a plaintext 7-byte walk in place (seq + key); record it in flight.

        Returns (log_event, note) when the key decision is worth logging.

        A client walk with its own seq 0 after a client walk since the last deny/seed means the
        client reset its walker on its own (live 20261014_210020 21:09:31.55: seq 0 twice 9 ms
        apart right after a teleporter's 0x77/seed and the pets' 0x20s; the client dropped the first
        step, the server had taken it, so the client stood a tile behind the server and couldn't walk
        back through the door for a minute). A native client's server would see that seq 0 and judge
        it (a deny re-syncs both), so it goes out as sent: seq 0, its own key, nothing in flight; and
        the client is marked stale for the movement timer's re-anchor if no deny comes.
        """
        if src == "client" and pkt[2] == 0 and self.client_seq is not None:
            prev = self.client_seq
            # the walks still in flight may yet be confirmed (the server took them; the client dropped
            # them): late confirms, hidden from the client and counted in the tracked position
            self.late.update(self.inflight)
            self.late_until = now + LATE_CONFIRM_GRACE_S
            self.inflight.clear()
            self.armed_token = None
            self.stale_token = None
            self.next_seq = 1
            self.inflight[0] = (src, 0, pkt[1] & 7, now)
            self.last_walk_at = now
            self.client_seq = 0
            self.client_stale = True
            return ("c2s_client_reset",
                    f"client walker reset itself (seq 0 after its seq {prev}): sent as seq 0 with its own key")
        s = self.next_seq
        self.next_seq = s + 1 if s < 0xFF else 1
        self.inflight[s] = (src, pkt[2], pkt[1] & 7, now)
        if src == "client":
            self.client_seq = pkt[2]
        pkt[2] = s
        self.last_walk_at = now
        if src != "client":
            self.client_stale = True
        sent = int.from_bytes(pkt[3:7], "big")
        tok = self.armed_token
        if tok is not None:  # first walk after a seed/push
            self.armed_token = None
            if src == "client" and sent != 0:
                if sent != tok:
                    return ("c2s_token_mismatch",
                            f"client walk carries key {sent}, armed token was {tok}")
                return None
            pkt[3:7] = tok.to_bytes(4, "big")
            self.stale_token = tok
            return ("c2s_token_stamped", f"walk stamped with token {tok}")
        if sent == 0:
            return None
        if src != "client":
            pkt[3:7] = b"\x00\x00\x00\x00"
            return ("c2s_agent_key_cleared", f"agent key {sent} forced to 0 (no token armed)")
        if sent == self.stale_token:
            pkt[3:7] = b"\x00\x00\x00\x00"
            self.stale_token = None
            return ("c2s_stale_token_dropped",
                    f"client re-presented spent token {sent}; forced to 0")
        return ("c2s_token_passthrough", f"client key {sent} passed (no token armed)")

    def on_c2s_resync(self, now: float):
        self.resync_sent_at = now
        self.client_seq = None

    # ---- S2C ----
    def on_s2c(self, now: float):
        """Any server packet: the server is alive. One after a silence of SERVER_QUIET_S or more ends a
        hitch: the walks in flight get CONFIRM_TIMEOUT_S from now (their confirms come in the burst that
        follows), and the late-confirm grace is extended by the silence."""
        if self.heard_at is not None and now - self.heard_at > SERVER_QUIET_S:
            self.quiet_end = now
            if self.late_until is not None:
                self.late_until += now - self.heard_at
        self.heard_at = now

    def quiet_s(self, now: float) -> float:
        """Seconds since the server's last packet (0.0 before the first)."""
        return now - self.heard_at if self.heard_at is not None else 0.0

    def on_self_position(self, x: int, y: int, z: int, direction: int):
        """Server-reported player position (0x1B/0x20/0x77/0x21 about self)."""
        self.pos = [x, y, z, direction & 7]

    def on_seed(self, token: int | None):
        """0xBF sub1: the server reset the walker (login / honored resync)."""
        self.next_seq = 0
        self.armed_token = token
        self.stale_token = None
        self.inflight.clear()
        self.late.clear()
        self.resync_sent_at = None
        self.client_stale = False  # the seed arrives with the server's own re-anchor
        self.rejects_in_row = 0
        self.client_seq = None

    def on_push(self, token: int):
        """0xBF sub2: one more token; the next walk must carry it."""
        if self.armed_token is None:
            self.armed_token = token

    def on_confirm(self, seq: int) -> tuple[str, int | None]:
        """Route a server ConfirmWalk ("forward"|"hide"|"rewrite", client seq)
        and advance the tracked position."""
        entry = self.inflight.pop(seq, None)
        late = entry is None and seq in self.late
        if late:
            entry = self.late.pop(seq)
            if self.next_seq == seq:             # accepted after all: the ladder moves past it
                self.next_seq = seq + 1 if seq < 0xFF else 1
            self.client_stale = True             # the client must see the step it moved
        if entry is None:
            return ("forward", None)
        src, sent_seq, direction, _ = entry
        self.rejects_in_row = 0
        if self.pos is not None:
            if self.pos[3] != direction:
                self.pos[3] = direction           # turn only
            else:
                x, y, z = self.pos[0], self.pos[1], self.pos[2]
                nz = self.z_fn(x, y, z, direction) if self.z_fn is not None else None
                dx, dy = DIR_DELTA[direction]
                self.pos[0] += dx
                self.pos[1] += dy
                if nz is not None:
                    self.pos[2] = nz
                elif self.z_fn is not None:
                    self.z_misses += 1
        if src != "client" or late:
            return ("hide", None)
        if sent_seq != seq:
            return ("rewrite", sent_seq)
        return ("forward", None)

    def on_deny(self):
        """Server 0x21: rejected walk; both walkers reset (the client also
        repositions itself from the deny)."""
        self.next_seq = 0
        self.inflight.clear()
        self.late.clear()
        self.client_stale = False
        self.client_seq = None

    # ---- timers / gates ----
    def expire(self, now: float) -> list[tuple[str, str]]:
        """Time out client-resync replies and walk confirms; returns log notes."""
        notes = []
        if self.resync_sent_at is not None and now - self.resync_sent_at > RESYNC_REPLY_TIMEOUT_S:
            self.resync_sent_at = None
            notes.append(("resync_ignored", "no fastwalk seed in reply; server state unchanged"))
        silent = self.quiet_s(now) > SERVER_QUIET_S   # a hitch: nothing is rejected while the server says nothing
        if self.late_until is not None and now >= self.late_until and not silent:
            self.late.clear()
            self.late_until = None
        after = self.quiet_end or 0.0
        late = [(t, s, src) for s, (src, _, _, t) in self.inflight.items()
                if now - t > SERVER_HITCH_MAX_S or (not silent and now - max(t, after) > CONFIRM_TIMEOUT_S)]
        if late:
            _, s, src = min(late)
            # the server did not advance past the rejected walk, so later walks
            # in flight were sent with seqs it will reject too
            dropped = len(self.inflight)
            self.late.update(self.inflight)
            self.late_until = now + LATE_CONFIRM_GRACE_S
            self.inflight.clear()
            self.next_seq = s
            self.rejects_in_row += 1
            self.client_stale = True  # also clears the client's stuck pending steps
            notes.append(("walk_rejected",
                          f"{src} walk seq {s} got no confirm; ladder rewound to {s} "
                          f"({dropped} in flight dropped, {self.rejects_in_row} in a row)"))
        return notes

    def agent_walk_block(self, now: float, run: bool, mounted: bool = False,
                         direction: int | None = None) -> str | None:
        """Reason an agent walk must be refused right now, or None if allowed.
        `mounted`: the server has a mount equipped on the player (world model).
        `direction`: 0-7; when it differs from current facing, this is a turn in place (TURN_STEP_S)."""
        if self.resync_sent_at is not None:
            return "walk gated: awaiting the server's reply to a client resync"
        if self.rejects_in_row >= STALL_REJECTS:
            return f"walk gated: movement stalled ({self.rejects_in_row} walks in a row rejected)"
        if self.late and self.late_until is not None and now < self.late_until:
            return "walk gated: an expired walk may still be confirmed"
        if len(self.inflight) >= MAX_STEPS_IN_FLIGHT:
            return f"walk gated: {MAX_STEPS_IN_FLIGHT} walks unconfirmed (the stock client's limit)"
        if direction is not None and self.pos is not None and self.pos[3] != direction:
            step = TURN_STEP_S
        elif mounted:
            step = MOUNTED_RUN_STEP_S if run else MOUNTED_WALK_STEP_S
        else:
            step = RUN_STEP_S if run else WALK_STEP_S
        if self.last_walk_at is not None and now - self.last_walk_at < step:
            return f"walk gated: pacing ({step:.1f}s between steps)"
        return None

    def reanchor_packet(self, now: float, quiet_s: float = REANCHOR_IDLE_S) -> bytes | None:
        """A fabricated S2C 0x21 placing the client at the server-true position,
        when due (client stale, position known, no walk or resync in flight,
        walking quiet for quiet_s), else None. Marks the client fresh."""
        if not self.client_stale or self.pos is None or self.inflight or self.resync_sent_at is not None:
            return None
        if self.last_walk_at is not None and now - self.last_walk_at < quiet_s:
            return None
        self.client_stale = False
        self.client_seq = None     # the fabricated deny resets the client's walker: its next walk is seq 0
        x, y, z, facing = self.pos
        return (b"\x21\x00" + (x & 0xFFFFFFFF).to_bytes(4, "big") + (y & 0xFFFFFFFF).to_bytes(4, "big")
                + bytes([facing]) + z.to_bytes(4, "big", signed=True))


class InjectionHub:
    """Tracks the active game sessions (one per connected client) for
    control-channel injection and state reads; `pick(char)` resolves a
    character selector to one of them."""

    def __init__(self, gate: AgentGate):
        self.sessions = []   # [(SessionTap, upstream StreamWriter, client StreamWriter or None)], attach order
        self.gate = gate

    def attach(self, tap, upstream_writer, client_writer=None):
        self.sessions.append((tap, upstream_writer, client_writer))

    def detach(self, tap):
        self.sessions = [s for s in self.sessions if s[0] is not tap]

    @staticmethod
    def _who(tap):
        s = tap.world.state.self
        return s.serial, s.name

    def pick(self, char: str | None):
        """(session, None) or (None, reason). No selector: the only session, else an
        error naming them; a selector matching several (an old connection not yet
        closed): the most recently attached."""
        if not self.sessions:
            return None, "no active session"
        if not char:
            if len(self.sessions) == 1:
                return self.sessions[0], None
            names = ", ".join(charsel.label(*self._who(s[0])) for s in self.sessions)
            return None, f"several sessions ({names}); pass char"
        try:
            p = charsel.parse(char)
        except ValueError as e:
            return None, f"bad char selector: {e}"
        for s in reversed(self.sessions):
            if charsel.matches(p, *self._who(s[0])):
                return s, None
        return None, f"no session for character '{char}'"

    def sessions_info(self) -> list[dict]:
        """[{tag, serial: "0x%08X"|None, name}] in attach order (no account: login
        names don't leave the proxy)."""
        out = []
        for tap, _, _ in self.sessions:
            serial, name = self._who(tap)
            out.append({"tag": tap.tag, "serial": charsel.hex_serial(serial), "name": name})
        return out

    async def inject(self, payload: bytes, char: str | None = None) -> str | None:
        """Process payload like client traffic and relay it upstream on the
        session `char` selects (see pick).

        Returns None on success, or a rejection reason string. A closed gate
        (pause, break, budget; not kill) still lets through the drop (0x08) or
        equip (0x13) of the item the agent is holding: a pause between lift and
        drop left a hatchet on the agent's cursor for 6 minutes and the next
        run's lift was refused "already holding an item" (live 2026-10-31,
        session 20261031_215812, S2C 0x27 code 4).
        """
        blocked = self.gate.block_reason()
        session, err = self.pick(char)
        if blocked is not None and not (session is not None and not self.gate.killed
                                        and session[0].completes_agent_drag(payload)):
            return blocked
        if err is not None:
            return err
        tap, writer, client = session
        if tap.key is None or not tap.c2s_preamble_done:
            return "session key not known yet"
        now = time.monotonic()
        tap.tick(now)
        if payload[0] == 0x02 and len(payload) == 7:
            block = tap.moveauth.agent_walk_block(now, run=bool(payload[1] & 0x80),
                                                  mounted=tap.world.state.mounted(),
                                                  direction=payload[1] & 7)
            if block is not None:
                return block
        writer.write(tap.inject_c2s(payload, "agent", now))
        tap.note_agent_drag(payload)
        await writer.drain()
        if payload[0] == 0xB1 and len(payload) >= 11 and client is not None:
            # the agent answered a gump the client still shows: close the client's copy
            close = tap.close_gump_client(_u32(payload, 7))
            if close:
                client.write(close)
                await client.drain()
        elif payload[0] == 0x6C and len(payload) >= 6 and client is not None:
            # the agent answered the cursor the client still shows: cancel the client's copy
            cancel = tap.release_client_cursor(_u32(payload, 2))
            if cancel:
                client.write(cancel)
                await client.drain()
        self.gate.record_activity()
        return None


async def handle_control(reader, writer, hub):
    """One control connection: u16be-length-prefixed plaintext action packets,
    or a `@char <selector>` frame binding the connection to a character."""
    peer = writer.get_extra_info("peername")
    sel = None

    def reply(msg: bytes):
        writer.write(len(msg).to_bytes(2, "big") + msg)

    try:
        while True:
            hdr = await reader.readexactly(2)
            n = int.from_bytes(hdr, "big")
            if n == 0 or n > CONTROL_MAX_FRAME:
                reply(b"ERR bad frame length")
                break
            payload = await reader.readexactly(n)
            if payload.startswith(charsel.CONTROL_PREFIX):
                # bound even after an ERR: the character may log in later
                sel = payload[len(charsel.CONTROL_PREFIX):].decode("utf-8", "replace").strip() or None
                session, err = hub.pick(sel)
                reply(f"ERR {err}".encode() if err is not None
                      else f"OK {charsel.label(*hub._who(session[0]))}".encode())
                continue
            plen = packet_length(payload, overrides=C2S_OVERRIDES)
            if plen <= 0 or plen != n:
                reply(b"ERR malformed packet")
                break
            err = await hub.inject(payload, sel)
            if err is not None:
                reply(f"ERR {err}".encode())
                continue  # clean rejection; connection stays usable
            reply(b"OK")
    except (asyncio.IncompleteReadError, ConnectionResetError, BrokenPipeError):
        pass
    finally:
        try:
            writer.close()
        except Exception:
            pass
        print(f"[proxy] control {peer} closed")


class SessionTap:
    """Per-connection protocol processor for both directions.

    Also runs the world model live: every C2S packet (after rewrite, as the
    server sees it) and every S2C packet (as the server sent it, before
    client-side filtering) is fed to a WorldRuntime. Its events, plus the
    proxy's own movement decisions and agent-sent packet summaries, are kept
    in one event log of envelopes `{"seq", "t", "origin": "world"|"proxy",
    "data"}` for state-port readers (`state()`; docs/VISUALIZER.md §1.4).

    `wall`/`mono` are the clocks (time.time / time.monotonic); an offline
    driver (viz_feed.ReplayDriver) substitutes a simulated clock.
    """

    def __init__(self, logf, raw_c2s, raw_s2c, walkers=None):
        self.logf = logf
        self.raw_c2s = raw_c2s
        self.raw_s2c = raw_s2c
        self.wall = time.time
        self.mono = time.monotonic
        self.key = None                  # C2S XOR key (prelude byte 12)
        self.c2s_buf = bytearray()       # client preamble accumulator
        self.c2s_preamble_done = False
        self.agent_held = None           # serial the agent lifted (0x07) and hasn't dropped/equipped yet
        self.c2s_wire = bytearray()      # encrypted bytes of an incomplete C2S packet
        self.s2c_head = bytearray()      # S2C prelude accumulator
        self.s2c = None                  # S2CStream once the prelude is parsed
        self.s2c_passthrough = False     # unexpected prelude: relay S2C undecoded
        self.moveauth = MoveAuthority()
        self.lag = lag.LagMeter()        # keepalive and walk round trips: the state's movement.lag
        self.world = WorldRuntime(clock=lambda: self.wall())   # self.wall may be swapped (viz replay)
        self.walkers = walkers           # pathfind.Walkers: z per confirmed step, or None
        if walkers is not None:
            self.moveauth.z_fn = self._step_z
        self.events = []                 # envelopes; seq = events_base + list index
        self.events_base = 0
        self.sink = None                 # durable event sink (memory.MemoryWriter), or None
        self.world_errors = 0
        # cumulative since session start, so late readers don't depend on the event ring
        self.traffic_events = collections.Counter()   # proxy event name -> count
        self.traffic_c2s = collections.Counter()      # (src, "0xNN") -> count, src != client
        self.intent = None               # the agent's current intent (set_intent), or None
        self.intents = collections.deque(maxlen=INTENT_HISTORY)   # recent intents, oldest first
        # target cursors (0x6C, 0xFF sub 0x19): the id the client currently shows (last server cursor it
        # hasn't answered), and ids the agent answered while the client still showed them
        self.client_cursor = None
        self.spent_cursors = set()
        # re-anchor the client on each hidden agent confirm (ANTICHEAT.md §10 A11); replays of
        # captures made before that switch it off to reproduce what the proxy did then
        self.reanchor_on_confirm = True
        self.tag = None                  # session log tag (handle_client), for the `sessions` op
        # agent speech hue (speech_hue): the client's last typed hue, else its ClassicUO profile's
        self.client_speech_hue = None
        self.profile_hue_key = None      # (account, name) the profile hue was read for
        self.profile_hue = None
        self.eerie = None                # live sessions: soul_jar.EerieSeen shared by all (eerie corpse alarm)
        self.spirit = None               # live sessions: this character's soul_jar.SpiritWatch (spirit alarm)
        self.field = None                # this character's fos_field.FieldLog (field map record and clock)
        self.grounds = None              # this character's hunting_grounds.GroundsLog (run clock and advice)
        self.boat_alarm = None           # live sessions: boat_alarm.PlayerShipWatch (nautical foghorn alarm)
        self.alarms = False              # live sessions: play the sounds (fos_warning's toll, foghorn); never in replays

    def _log(self, **kw):
        kw["t"] = round(self.wall(), 3)
        self.logf.write(json.dumps(kw) + "\n")
        self.logf.flush()

    def _append(self, origin: str, items, t: float):
        """Append event data dicts to the event log as envelopes."""
        for data in items:
            env = {"seq": self.events_base + len(self.events), "t": t, "origin": origin, "data": data}
            self.events.append(env)
            if self.sink is not None:
                self.sink(env, self.world.state.self.map)
        over = len(self.events) - EVENT_CAP
        if over > 0:
            del self.events[:over]
            self.events_base += over

    def _step_z(self, x: int, y: int, z: int, direction: int) -> int | None:
        """z after a server-confirmed step from (x, y, z), by the client's walk
        rules on the map with the ground items the world model knows (doors
        excluded). None: no map for the facet, or the rules say the step can't
        be walked (the server knows better; z stays until its next anchor)."""
        items = self.world.state.items.values()
        walk = self.walkers.get(self.world.state.self.map, (
            (it.x, it.y, it.graphic, it.z, it.data_type == 2) for it in items if it.container is None))
        if walk is None:
            return None
        nxt = walk.can_walk(x, y, z, direction, door_corners=False)   # the server already accepted it
        return None if nxt is None else nxt[2]

    def _proxy_event(self, ev: str, **fields):
        """A proxy decision for state-port readers (the jsonl log is separate)."""
        self.traffic_events[ev] += 1
        if ev == "c2s":
            self.traffic_c2s[(fields["src"], fields["id"])] += 1
        self._append("proxy", ({"ev": ev, **fields},), round(self.wall(), 3))

    def tick(self, now: float):
        for ev, note in self.moveauth.expire(now):
            self._log(ev=ev, note=note)
            self._proxy_event(ev, note=note)
        if self.field is not None:      # the field clock between world events (the 90 s warning)
            try:
                self._field_events(self.field.timer(self.wall(), self.world.state))
            except Exception as e:  # noqa: BLE001 - never let the clock touch the relay
                self._log(ev="alarm_error", note=f"{type(e).__name__}: {e}")

    def set_intent(self, intent) -> str | None:
        """The agent's current intent, for readers only (never sent anywhere):
        {"text": str, "kind"?: str, "target"?: [x, y], "target_serial"?: "0x..." (an entity
        the viz follows, e.g. the mob being fought), "loop"?: str, "trip"?: int,
        "trips"?: int, "spot"?: str (the lumber spot id), "woods"?: {wood: logs} (this
        trip's logs by wood), "tally"?: {counter: int} (the run's totals so far, e.g. a
        hunt's kills and gold), "started"?: epoch s (when the run began), "ai"?: {...} (the
        ocean runner's reasoning, shown as it is)} or None to clear.
        Stamped with `since`, logged to the jsonl (so replays reproduce it) and emitted as
        proxy event `agent_intent`.

        Also kept in `intents` (the last INTENT_HISTORY, oldest first) so late
        readers see recent history. An update of the same step (same kind,
        target, loop and trip; e.g. the log count while chopping) replaces the
        text and keeps `since`; any other intent (or None) closes the previous
        entry with `until`. Returns an error string for a malformed intent."""
        now = round(self.wall(), 3)
        if intent is not None:
            if not isinstance(intent, dict) or not isinstance(intent.get("text"), str) \
                    or not 0 < len(intent["text"]) <= INTENT_TEXT_MAX:
                return f"intent needs a 'text' string of 1..{INTENT_TEXT_MAX} chars"
            clean = {"text": intent["text"]}
            for k, typ in (("kind", str), ("loop", str), ("trip", int), ("trips", int)):
                if isinstance(intent.get(k), typ):
                    clean[k] = intent[k]
            tgt = intent.get("target")
            if isinstance(tgt, list) and len(tgt) == 2 and all(isinstance(v, int) for v in tgt):
                clean["target"] = tgt
            ts = intent.get("target_serial")                 # an entity to follow (e.g. the mob being fought)
            if isinstance(ts, int) and 0 < ts <= 0xFFFFFFFF:
                clean["target_serial"] = f"0x{ts:08X}"
            elif isinstance(ts, str) and re.fullmatch(r"0x[0-9A-Fa-f]{1,8}", ts):
                clean["target_serial"] = f"0x{int(ts, 16):08X}"
            spot = intent.get("spot")                        # the lumber spot id
            if isinstance(spot, str) and 0 < len(spot) <= INTENT_SPOT_MAX:
                clean["spot"] = spot
            woods = intent.get("woods")                      # this trip's logs by wood; all or nothing
            if _int_map(woods, 0):
                clean["woods"] = dict(woods)
            tally = intent.get("tally")                      # the run's counters so far; all or nothing
            if _int_map(tally, None):
                clean["tally"] = dict(tally)
            started = intent.get("started")                  # when the run began (epoch s)
            if isinstance(started, (int, float)) and not isinstance(started, bool) \
                    and math.isfinite(started) and started > 0:
                clean["started"] = started
            route = intent.get("route")                      # planned waypoints [[x, y], ...] (e.g. ocean route)
            if isinstance(route, list) and 0 < len(route) <= 64 and all(
                isinstance(p, list) and len(p) == 2 and all(isinstance(v, int) for v in p) for p in route
            ):
                clean["route"] = route
            ai = intent.get("ai")                            # what the ocean runner weighs (viz/src/types.ts FishingAi)
            if isinstance(ai, dict) and len(json.dumps(ai)) <= INTENT_AI_MAX:
                clean["ai"] = ai
            cur = self.intent
            same = (cur is not None and clean.get("kind") is not None
                    and all(cur.get(k) == clean.get(k) for k in ("kind", "target", "target_serial", "loop", "trip")))
            clean["since"] = cur["since"] if same else now
            intent = clean
        else:
            same = False
        if self.intents and "until" not in self.intents[-1] and not same:
            self.intents[-1] = {**self.intents[-1], "until": now}
        if intent is not None:
            if same:
                self.intents[-1] = dict(intent)
            else:
                self.intents.append(dict(intent))
        self.intent = intent
        self._log(ev="agent_intent", intent=intent)
        self._proxy_event("agent_intent", intent=intent)
        return None

    # ---- live world model ----
    def _world(self, direction: str, pkt: bytes):
        """Feed the world model; never lets a model bug touch the relay."""
        t = round(self.wall(), 3)
        try:
            self.world.feed_packet(direction, pkt)
        except Exception as e:  # noqa: BLE001 - relay must survive any model bug
            self.world_errors += 1
            if self.world_errors <= 20:
                self._log(ev="world_error", note=f"{direction} 0x{pkt[0]:02X}: {type(e).__name__}: {e}")
        new = self.world.drain_events()
        if new:
            self._append("world", new, t)
            if self.eerie is not None or self.spirit is not None or self.field is not None:
                try:
                    self._field_of_souls(new, t)
                except Exception as e:  # noqa: BLE001 - nor an alarm bug
                    self._log(ev="alarm_error", note=f"{type(e).__name__}: {e}")
            if self.grounds is not None:
                try:
                    self.grounds.feed(new, t)
                except Exception as e:  # noqa: BLE001 - nor an advice bug
                    self._log(ev="grounds_error", note=f"{type(e).__name__}: {e}")
            if self.boat_alarm is not None:
                try:
                    hit = self.boat_alarm.feed(new, t, self.world.state)
                    if hit is not None:
                        self._proxy_event("player_ship_spotted", **hit)
                        who = self.world.state.self.name or f"session {self.tag}"
                        where = f" {hit['distance']}t {hit['direction'] or ''}".rstrip() if hit.get("distance") is not None else ""
                        print(f"[proxy] {who}: PLAYER SHIP spotted ({hit['source']}): {hit['name']}{where}", flush=True)
                        if self.alarms:
                            alerts.foghorn()
                except Exception as e:  # noqa: BLE001 - nor an alarm bug
                    self._log(ev="alarm_error", note=f"{type(e).__name__}: {e}")

    def _field_of_souls(self, new, t):
        """Field of Souls: an eerie corpse first seen (soul_jar.EerieSeen): proxy event `eerie_corpse` and the
        wail; our name-match spirit first in view (soul_jar.SpiritWatch): `spirit_seen` and the chime; the field
        map's record (fos_field.FieldLog): `fos_session` / `fos_mob` / `fos_corpse`."""
        st = self.world.state
        who = st.self.name or f"session {self.tag}"
        for serial in self.eerie.new(new) if self.eerie is not None else ():
            it = st.items.get(serial)
            where = {"x": it.x, "y": it.y, "z": it.z} if it is not None else {}
            self._proxy_event("eerie_corpse", serial=f"0x{serial:08X}", map=st.self.map, **where)
            print(f"[proxy] {who}: an eerie corpse 0x{serial:08X} at {where.get('x')},{where.get('y')} "
                  f"(map {st.self.map})", flush=True)
            alerts.eerie()
        if self.spirit is not None and (serial := self.spirit.feed(new, t, st)) is not None:
            m = st.mobiles[serial]
            self._proxy_event("spirit_seen", serial=f"0x{serial:08X}", name=self.spirit.name, x=m.x, y=m.y, z=m.z)
            print(f"[proxy] {who}: our spirit {self.spirit.name} (0x{serial:08X}) in view at {m.x},{m.y}", flush=True)
            alerts.spirit()
        self._field_events(self.field.feed(new, t, st) if self.field is not None else ())

    def _field_events(self, events):
        """FieldLog's proxy events; `fos_warning` (90 s left in the field) also tolls in a live session."""
        for e in events:
            ev = e.pop("ev")
            self._proxy_event(ev, **e)
            if ev == "fos_warning":
                print(f"[proxy] {self.world.state.self.name or 'session ' + str(self.tag)}: "
                      f"{e['left_s']:.0f} s left in the Field of Souls", flush=True)
                if self.alarms:
                    alerts.toll()

    def diagnostics(self) -> dict:
        """World-model coverage counters (meta-information, not world state)."""
        w = self.world
        return {
            "packet_counts": [[d, f"0x{pid:02X}", n] for (d, pid), n in w.packet_counts.most_common(DIAG_TOP)],
            "unhandled": [[d, f"0x{pid:02X}", n] for (d, pid), n in w.unhandled.most_common()],
            "parse_failures": w.parse_failures,
            "anomalies": dict(w.anomalies),
            "world_errors": self.world_errors,
        }

    def state(self, since: int = 0, snapshot: bool = True) -> dict:
        """Response for state-port readers: movement truth, world model (unless
        snapshot=False), event envelopes with seq >= since, diagnostics."""
        ma = self.moveauth
        start = max(since - self.events_base, 0)
        out = {
            "movement": {
                "pos": ma.pos, "self_serial": ma.self_serial,
                "inflight": len(ma.inflight), "next_seq": ma.next_seq,
                "resync_pending": ma.resync_sent_at is not None,
                "rejects_in_row": ma.rejects_in_row,
                "z_misses": ma.z_misses,
                "stalled": ma.rejects_in_row >= STALL_REJECTS,
                "client_stale": ma.client_stale,
                "server_quiet_s": round(ma.quiet_s(self.mono()), 2),   # a server hitch (agent_link.Deadline)
                "lag": self.lag.readout(self.mono()),    # round trips: the hunt runner's lag guard (lag.LagGuard)
                "mounted": self.world.state.mounted(),   # the agent pace and the proxy floor
            },
        }
        if snapshot:
            out["world"] = self.world.state.snapshot()
        out.update({
            "events": self.events[start:],
            "next": self.events_base + len(self.events),
            "world_errors": self.world_errors,
            "diagnostics": self.diagnostics(),
            "traffic": {
                "proxy_events": dict(self.traffic_events),
                "c2s": [[src, pid, n] for (src, pid), n in sorted(self.traffic_c2s.items())],
            },
            "intent": self.intent,
            "intents": list(self.intents),
            "field": self.field.status(self.wall()) if self.field is not None else None,
            "grounds": self._grounds_status(),
        })
        return out

    def _grounds_status(self):
        """hunting_grounds.GroundsLog.status from the world model (None with no GroundsLog or outside a run)."""
        if self.grounds is None:
            return None
        ws = self.world.state
        me = (ws.self.x, ws.self.y) if ws.self.x is not None else None

        def where(serial):
            m = ws.mobiles.get(serial)
            return (m.x, m.y) if m is not None and m.x is not None else None
        return self.grounds.status(self.wall(), me, where)

    # ---- client -> server ----
    def _learn_speech_hue(self, pkt: bytearray):
        """Remember the hue of the client's own manually typed say. Skipped: other message types
        (own hues), V13 automated speech (origin trailer != SPEECH_MANUAL, e.g. 0x03 from hotkeys,
        scripts, or Razor), V12 Razor encoded double-NUL shape, and Razor's default hues."""
        if pkt[3] & ~actions.SPEECH_ENCODED & 0xFF:
            return
        if pkt[3] & actions.SPEECH_ENCODED:
            if pkt.endswith(b"\x00\x00") or pkt.endswith(b"\x00\x03"):
                return
        elif len(pkt) >= 15 and ((len(pkt) - 12) & 1) and pkt[-1] != actions.SPEECH_MANUAL:
            return
        hue = int.from_bytes(pkt[4:6], "big")
        if hue in (actions.SPEECH_HUE_OWN, actions.RAZOR_SPEECH_HUE, actions.RAZOR_SYS_HUE):
            return
        if hue != self.client_speech_hue:
            self.client_speech_hue = hue
            self._log(ev="speech_hue", hue=hue, source="client")

    def speech_hue(self) -> int:
        """The character's own speech hue: what the client last typed in, else its ClassicUO
        profile `speech_hue` (read once per account and character), else ClassicUO's default."""
        if self.client_speech_hue is not None:
            return self.client_speech_hue
        me = self.world.state.self
        key = (me.account, me.name)
        if key != self.profile_hue_key and None not in key:
            self.profile_hue_key = key
            self.profile_hue = cuo_profile.speech_hue(*key)
            self._log(ev="speech_hue", hue=self.profile_hue, source="profile")
        return self.profile_hue or actions.CUO_SPEECH_HUE

    def _c2s_packet(self, pkt: bytearray, src: str, now: float) -> bytes:
        """Rewrite/log one plaintext C2S packet; return its encrypted wire bytes."""
        if pkt[0] == 0xAD and len(pkt) >= 12:
            if src == "client":
                self._learn_speech_hue(pkt)
            elif pkt[4:6] == actions.SPEECH_HUE_OWN.to_bytes(2, "big"):
                pkt[4:6] = self.speech_hue().to_bytes(2, "big")
        elif pkt[0] == 0x5D:
            self.client_speech_hue = None      # another character: its own hue
        if pkt[0] == 0x02 and len(pkt) == 7:
            note = self.moveauth.on_c2s_walk(pkt, src, now)
            if note is not None:
                self._log(ev=note[0], src=src, note=note[1])
                self._proxy_event(note[0], src=src, note=note[1])
        elif bytes(pkt) == RESYNC:
            self.moveauth.on_c2s_resync(now)
            self._log(ev="c2s_resync_seen", src=src)
            self._proxy_event("c2s_resync_seen", src=src)
        elif src == "client" and pkt == lag.PING:
            self.lag.ping_out(now)
        self._log(dir="c2s", src=src, id=f"0x{pkt[0]:02X}", len=len(pkt), hex=hexd(bytes(pkt)))
        if src != "client":
            self._proxy_event("c2s", src=src, id=f"0x{pkt[0]:02X}")
        self._world(C2S, bytes(pkt))
        enc = bytes(b ^ self.key for b in pkt)
        self.raw_c2s.write(enc)
        return enc

    def inject_c2s(self, payload: bytes, src: str, now: float | None = None) -> bytes:
        """Process one complete plaintext packet from a non-client sender.

        Independent of the client's partial-packet buffer: only complete client
        packets are ever forwarded, so an injection never splits one.
        """
        out = self._c2s_packet(bytearray(payload), src, self.mono() if now is None else now)
        self.raw_c2s.flush()
        return out

    def note_agent_drag(self, payload: bytes):
        """Track the agent's drag: a lift (0x07) holds its serial until that
        serial's drop (0x08) or equip (0x13) goes out."""
        if len(payload) < 5:
            return
        if payload[0] == 0x07:
            self.agent_held = _u32(payload, 1)
        elif payload[0] in (0x08, 0x13) and _u32(payload, 1) == self.agent_held:
            self.agent_held = None

    def completes_agent_drag(self, payload: bytes) -> bool:
        """`payload` drops or equips the item the agent is holding."""
        return (self.agent_held is not None and len(payload) >= 5 and payload[0] in (0x08, 0x13)
                and _u32(payload, 1) == self.agent_held)

    def tap_c2s(self, data: bytes) -> bytes:
        """Frame + normalize client traffic; returns the bytes to forward upstream.
        Raw capture is flushed every call so a killed proxy loses nothing."""
        out = self._tap_c2s(data)
        self.raw_c2s.flush()
        return out

    def _tap_c2s(self, data: bytes) -> bytes:
        out = bytearray()
        if not self.c2s_preamble_done:
            need = CLIENT_PREAMBLE_LEN - len(self.c2s_buf)
            head, data = data[:need], data[need:]
            self.c2s_buf += head
            out += head
            self.raw_c2s.write(head)
            if len(self.c2s_buf) < CLIENT_PREAMBLE_LEN:
                return bytes(out)
            self._log(ev="c2s_preamble", hex=self.c2s_buf.hex())
            self.c2s_preamble_done = True
            self.c2s_buf.clear()
        self.c2s_wire += data
        if self.key is None:
            if self.c2s_wire:
                self._log(ev="c2s_prekey", note=f"{len(self.c2s_wire)}B buffered until session key arrives")
            return bytes(out)
        plain = bytes(b ^ self.key for b in self.c2s_wire)
        now = self.mono()
        i = 0
        while i < len(plain):
            plen = packet_length(plain[i:], overrides=C2S_OVERRIDES)
            if plen == 0:
                break  # incomplete packet; wait for more bytes
            if plen < 0:
                self._log(ev="c2s_desync", at=plain[i],
                          note="implausible length; forwarding 1 byte anyway")
                out.append(self.c2s_wire[i])
                self.raw_c2s.write(self.c2s_wire[i:i + 1])
                i += 1
                continue
            pkt = plain[i:i + plen]
            if not (pkt[0] == 0x6C and len(pkt) >= 6 and self._spent_cursor_reply(pkt)):
                out += self._c2s_packet(bytearray(pkt), "client", now)
            i += plen
        del self.c2s_wire[:i]
        return bytes(out)

    # ---- server -> client ----
    def tap_s2c(self, data: bytes) -> bytes:
        """Decode server traffic packet by packet; returns the bytes to forward
        to the client (an incomplete trailing packet is held until complete)."""
        self.raw_s2c.write(data)
        self.raw_s2c.flush()
        if self.s2c_passthrough:
            return data
        out = bytearray()
        if self.s2c is None:
            self.s2c_head += data
            if len(self.s2c_head) < PRELUDE_LEN:
                return b""
            head = bytes(self.s2c_head)
            self.s2c_head.clear()
            try:
                s2c_key, c2s_key = prelude_keys(head)
            except ValueError:
                self._log(ev="s2c_prelude_unexpected", hex=head[:PRELUDE_LEN].hex(),
                          note="relaying S2C undecoded")
                self.s2c_passthrough = True
                return head
            self.key = c2s_key
            self.s2c = S2CStream(s2c_key)
            self._log(ev="s2c_prelude", hex=head[:PRELUDE_LEN].hex(),
                      s2c_key=f"0x{s2c_key:02X}", c2s_key=f"0x{c2s_key:02X}")
            out += head[:PRELUDE_LEN]
            self._world(S2C, head[:PRELUDE_LEN])
            data = head[PRELUDE_LEN:]
        now = self.mono()
        if data:
            self.moveauth.on_s2c(now)
        for wire, pkt in self.s2c.feed(data):
            out += self._s2c_packet(wire, pkt, now)
        return bytes(out)

    def _s2c_packet(self, wire: bytes, pkt: bytes, now: float) -> bytes:
        """Log one S2C packet, update movement state; return the wire bytes to forward."""
        pid = pkt[0]
        self._log(dir="s2c", id=f"0x{pid:02X}", len=len(pkt), hex=hexd(pkt))
        self._world(S2C, pkt)
        ma = self.moveauth
        if pid == 0x22 and len(pkt) == 3:
            before = tuple(ma.pos) if ma.pos is not None else None
            if (sent := ma.inflight.get(pkt[1]) or ma.late.get(pkt[1])) is not None:
                self.lag.sample(now - sent[3], now)
            action, client_seq = ma.on_confirm(pkt[1])
            if before is not None and (ma.pos[0], ma.pos[1]) != before[:2]:
                self._log(ev="step", **{"from": list(before[:2])}, to=ma.pos[:2], z=ma.pos[2])
                self._proxy_event("step", **{"from": list(before[:2])}, to=ma.pos[:2], z=ma.pos[2])
            if action == "hide":
                self._log(ev="s2c_confirm_hidden", note=f"agent walk seq {pkt[1]} confirmed")
                self._proxy_event("s2c_confirm_hidden", seq=pkt[1])
                # keep the client's display on the character, step by step (ANTICHEAT.md §10 A11):
                # a client left behind drops the mobiles it is shown and closes their status at once
                return self.reanchor_client(now, on_confirm=True) if self.reanchor_on_confirm else b""
            if action == "rewrite":
                self._log(ev="s2c_confirm_rewritten", note=f"seq {pkt[1]} -> client seq {client_seq}")
                self._proxy_event("s2c_confirm_rewritten", seq=pkt[1], client_seq=client_seq)
                return encode_packet(bytes([0x22, client_seq, pkt[2]]), self.s2c.key)
        elif pid == 0x21 and len(pkt) == 15:
            entry = ma.inflight.get(pkt[1])
            if entry is not None and ma.pos is not None:
                self._log(ev="blocked", **{"from": ma.pos[:2]}, dir=entry[2], src=entry[0], z=ma.pos[2])
                self._proxy_event("blocked", **{"from": ma.pos[:2]}, dir=entry[2], src=entry[0], z=ma.pos[2])
            ma.on_deny()
            ma.on_self_position(_u32(pkt, 2), _u32(pkt, 6), _i32(pkt, 11), pkt[10])
            self._log(ev="s2c_deny", note="walk denied; ladder reset to 0")
        elif pid == 0x1B and len(pkt) >= 26:
            ma.self_serial = _u32(pkt, 1)
            ma.on_self_position(_u32(pkt, 13), _u32(pkt, 17), _i32(pkt, 21), pkt[25])
        elif pid == 0x20 and len(pkt) == 28 and _u32(pkt, 1) == ma.self_serial:
            ma.on_self_position(_u32(pkt, 13), _u32(pkt, 17), _i32(pkt, 24), pkt[23])
        elif pid == 0x77 and len(pkt) == 18 and _u32(pkt, 1) == ma.self_serial:
            ma.on_self_position(_u32(pkt, 5), _u32(pkt, 9), _i32(pkt, 13), pkt[17])
        elif pid == 0xF6 and len(pkt) >= 24 and ma.self_serial is not None:
            # Boat smooth movement: keep MoveAuthority anchored to self's carried tile
            cnt = int.from_bytes(pkt[22:24], "big")
            end = min(len(pkt), 24 + cnt * 16)
            for off in range(24, end - 15, 16):
                if _u32(pkt, off) == ma.self_serial:
                    facing = ma.pos[3] if ma.pos is not None else pkt[9]
                    ma.on_self_position(_u32(pkt, off + 4), _u32(pkt, off + 8), _i32(pkt, off + 12), facing)
                    break
        elif pid == 0xBF and len(pkt) >= 9:
            sub = int.from_bytes(pkt[3:5], "big")
            if sub == 1:
                keys = [int.from_bytes(pkt[5 + 4 * i:9 + 4 * i], "big")
                        for i in range(min(5, (len(pkt) - 5) // 4))]
                token = next((k for k in keys if k), None)
                ma.on_seed(token)
                self._log(ev="s2c_fastwalk_seed", note=f"walker reset; token {token}")
            elif sub == 2:
                token = int.from_bytes(pkt[5:9], "big")
                ma.on_push(token)
                self._log(ev="s2c_fastwalk_push", note=f"token {token}")
        elif pid == 0xFF and len(pkt) == 15 and pkt[:7] == lag.PONG_HEAD:
            self.lag.ping_back(now)
        elif pid == 0x27 and len(pkt) >= 2:
            if len(pkt) == 2 or (len(pkt) >= 6 and _u32(pkt, 2) == self.agent_held):
                self.agent_held = None
        elif pid == 0x6C and len(pkt) >= 7 or pid == 0xFF and len(pkt) >= 13 and pkt[3:7] == CURSOR_V13:
            at = 2 if pid == 0x6C else 8        # the cursor id, its type after it
            cursor = _u32(pkt, at)
            if pkt[at + 4] < CURSOR_CANCEL:     # a new cursor: the client shows it
                self.client_cursor = cursor
                self.spent_cursors.discard(cursor)
            else:                               # server cancel: the client drops its cursor
                self.client_cursor = None
        return wire

    def release_client_cursor(self, cursor_id: int) -> bytes:
        """Wire bytes of a fabricated S2C 0x6C target cancel for the CLIENT, after the
        agent answered the cursor the client still shows, else b"".

        The stock client clears its cursor when it answers one itself. When the agent
        answers, the client keeps the cursor, and its next cancel or click would be a
        second reply to a cursor the server already consumed (session 20260930_123206:
        4 late client cancels). The client answers this cancel with its own C2S cancel
        for the old cursor id (TargetManager.SetTargeting -> CancelTarget); that reply,
        and any other client 0x6C for the id, is dropped (`_spent_cursor_reply`).
        Client-only like the 0x21 re-anchor: logged src=proxy, never in raw_s2c."""
        if self.s2c is None or cursor_id != self.client_cursor:
            return b""
        self.client_cursor = None
        if len(self.spent_cursors) >= 64:  # replies that never came (client not targeting)
            self.spent_cursors.clear()
        self.spent_cursors.add(cursor_id)
        pkt = TARGET_CANCEL_S2C
        self._log(ev="target_cancel_client", note=f"fabricated 0x6C cancel to client: cursor 0x{cursor_id:08X}")
        self._proxy_event("target_cancel_client", cursor_id=cursor_id)
        self._log(dir="s2c", src="proxy", id="0x6C", len=len(pkt), hex=hexd(pkt))
        return encode_packet(pkt, self.s2c.key)

    def _spent_cursor_reply(self, pkt: bytes) -> bool:
        """A client C2S 0x6C: True if it answers a cursor the agent already answered
        (dropped: the server never sees a second reply), else False (forward it)."""
        cursor = _u32(pkt, 2)
        if cursor in self.spent_cursors:
            self.spent_cursors.discard(cursor)
            self._log(ev="c2s_spent_cursor_dropped", src="client", hex=hexd(bytes(pkt)),
                      note=f"client reply to cursor 0x{cursor:08X} the agent already answered")
            self._proxy_event("c2s_spent_cursor_dropped", cursor_id=cursor)
            return True
        if cursor == self.client_cursor:
            self.client_cursor = None
        return False

    def close_gump_client(self, gump_id: int) -> bytes:
        """Wire bytes of a fabricated S2C 0xBF sub 4 (close generic gump, button 0)
        for the CLIENT, after the agent answered that gump: without it the
        client keeps drawing a gump the server already closed (seen live
        2026-09-30, the moongate menu). Button 0 only disposes the client's
        copy; no packet goes back (ClassicUO PacketHandlers.cs:4154-4183).
        Client-only like the 0x21 re-anchor: logged src=proxy, never in raw_s2c."""
        if self.s2c is None:
            return b""
        pkt = close_gump_packet(gump_id)
        self._log(ev="gump_close_client", note=f"fabricated 0xBF/4 to client: gump 0x{gump_id:08X}")
        self._proxy_event("gump_close_client", gump_id=gump_id)
        self._log(dir="s2c", src="proxy", id="0xBF", len=len(pkt), hex=hexd(pkt))
        return encode_packet(pkt, self.s2c.key)

    def reanchor_client(self, now: float, on_confirm: bool = False) -> bytes:
        """Wire bytes of a fabricated S2C 0x21 re-anchoring the client, or b"".

        on_confirm: right after a hidden agent confirm, with nothing else in flight
        (no quiet period): the client follows the character step by step, so its
        view range, the mobiles it keeps and its own auto-open of doors match a
        client that walked there itself (ANTICHEAT.md §10 A11). Otherwise the
        movement timer's call after REANCHOR_IDLE_S of quiet (rejections, late
        confirms). Client-only: logged as src=proxy, never written to raw_s2c."""
        if self.s2c is None:
            return b""
        pkt = self.moveauth.reanchor_packet(now, 0.0 if on_confirm else REANCHOR_IDLE_S)
        if pkt is None:
            return b""
        x, y, z, facing = self.moveauth.pos
        extra = {"on": "confirm"} if on_confirm else {}
        self._log(ev="reanchor_client", note=f"fabricated 0x21 to client: x={x} y={y} z={z} dir={facing}", **extra)
        self._proxy_event("reanchor_client", x=x, y=y, z=z, dir=facing, **extra)
        self._log(dir="s2c", src="proxy", id="0x21", len=len(pkt), hex=hexd(pkt))
        return encode_packet(pkt, self.s2c.key)


async def _relay(reader: asyncio.StreamReader, writer: asyncio.StreamWriter, tap):
    try:
        while True:
            data = await reader.read(65536)
            if not data:
                break
            out = tap(data)
            if out:
                writer.write(out)
                await writer.drain()
    except (ConnectionResetError, asyncio.IncompleteReadError, BrokenPipeError):
        pass
    finally:
        try:
            writer.close()
        except Exception:
            pass


async def _movement_timer(tap: SessionTap, client_writer: asyncio.StreamWriter):
    """Expire movement timeouts; re-anchor the client (fabricated S2C 0x21) when due.

    Writes land between whole S2C packets: tap_s2c only ever emits complete ones.
    """
    while True:
        await asyncio.sleep(0.1)
        now = time.monotonic()
        tap.tick(now)
        pkt = tap.reanchor_client(now)
        if pkt:
            client_writer.write(pkt)
            await client_writer.drain()


async def _nat_upstream(port: int, client_port: int) -> str:
    """Original server IP of a NAT-diverted client connection (divert_nat.py lookup), or ''."""
    reader, writer = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", port), 2)
    try:
        writer.write(f"{client_port}\n".encode())
        await writer.drain()
        return (await asyncio.wait_for(reader.readline(), 2)).decode().strip()
    finally:
        writer.close()


async def handle_client(client_reader, client_writer, args):
    peer = client_writer.get_extra_info("peername")
    upstream_host = args.upstream_host
    if args.nat_lookup_port:
        try:
            upstream_host = await _nat_upstream(args.nat_lookup_port, peer[1])
        except (OSError, asyncio.TimeoutError) as e:
            upstream_host = ""
            print(f"[proxy] NAT lookup failed for {peer}: {e!r}")
        if not upstream_host:
            client_writer.close()
            print(f"[proxy] no NAT entry for {peer}; dropped")
            return
    upstream_reader = upstream_writer = None
    last_err = None
    for port in range(args.upstream_bind_port, args.upstream_bind_port + 21):
        try:
            upstream_reader, upstream_writer = await asyncio.open_connection(
                upstream_host, args.upstream_port,
                local_addr=(args.upstream_bind, port) if args.upstream_bind else None)
            break
        except OSError as e:
            last_err = e
            continue
    if upstream_writer is None:
        client_writer.close()
        print(f"[proxy] upstream connect failed for {peer}: {last_err}")
        return

    os.makedirs(args.logdir, exist_ok=True)
    # unique per session: two clients may connect within the same second
    stamp = time.strftime("%Y%m%d_%H%M%S")
    tag, n = stamp, 1
    while tag in args.tags_used or os.path.exists(os.path.join(args.logdir, f"session_{tag}.jsonl")):
        n += 1
        tag = f"{stamp}_{n}"
    args.tags_used.add(tag)
    logf = open(os.path.join(args.logdir, f"session_{tag}.jsonl"), "a", encoding="utf-8")
    tap = SessionTap(
        logf,
        open(os.path.join(args.logdir, f"session_{tag}.c2s.raw"), "ab"),
        open(os.path.join(args.logdir, f"session_{tag}.s2c.raw"), "ab"),
        walkers=args.walkers,
    )
    tap.tag = tag
    tap._log(ev="open", peer=str(peer), upstream=f"{upstream_host}:{args.upstream_port}")
    if args.memory_writer is not None:
        args.memory_writer.open_session(tag)
        tap.sink = lambda env, facet: args.memory_writer.record(tag, env, facet)
    tap.eerie = args.eerie
    tap.spirit = soul_jar.SpiritWatch()
    tap.field = fos_field.FieldLog()
    tap.grounds = hunting_grounds.GroundsLog()
    tap.boat_alarm = boat_alarm.PlayerShipWatch()
    tap.alarms = True
    print(f"[proxy] {peer} connected -> {upstream_host}:{args.upstream_port} (log session_{tag}.jsonl)")

    timer = asyncio.create_task(_movement_timer(tap, client_writer))
    try:
        args.hub.attach(tap, upstream_writer, client_writer)
        await asyncio.gather(
            _relay(client_reader, upstream_writer, tap.tap_c2s),
            _relay(upstream_reader, client_writer, tap.tap_s2c),
        )
    finally:
        timer.cancel()
        args.hub.detach(tap)
        tap._log(ev="close")
        if args.memory_writer is not None:
            args.memory_writer.close_session(tag)
        logf.close()
        tap.raw_c2s.close()
        tap.raw_s2c.close()
        print(f"[proxy] {peer} closed")


async def handle_state(reader, writer, hub):
    """One state connection: JSON-lines request/response (localhost only).

    Request  `{"op": "state", "since": N, "snapshot": true, "char": SEL}`
             -> SessionTap.state(N, snapshot) + {"ok": true}
             (`snapshot: false` omits `world`: movement + new events only;
             `char` picks the character, needed when several are connected:
             InjectionHub.pick)
    No session -> `{"ok": false, "error": "no active session"}`; several and no
    `char` -> `several sessions (A, B); pass char`; no match -> `no session for
    character 'SEL'`.
    Request  `{"op": "sessions"}` -> `{"sessions": [{tag, serial, name}]}`, the
             connected characters (works with none).
    Request  `{"op": "gate"}` -> gate status only; with
             `"action": "pause"|"resume"|"kill"|"rearm"|"break"` -> applied first
             (`{"ok": false, "error": ...}` if refused, e.g. resume while killed;
             `break` starts the scheduled break now, e.g. once a due break's
             character is somewhere safe). The gate is shared by every character.
    Request  `{"op": "intent", "intent": {"text": ..., ...} | null, "char": SEL}`
             -> the agent's current intent for readers (SessionTap.set_intent);
             never reaches the server. Needs a session.
    Every response carries `"gate"`: the agent gate status (harness/agent_gate.py).
    """
    try:
        while True:
            line = await reader.readline()
            if not line:
                break
            try:
                req = json.loads(line)
            except json.JSONDecodeError:
                resp = {"ok": False, "error": "bad json"}
            else:
                op = req.get("op")
                if op == "gate":
                    err = hub.gate.apply(req["action"]) if "action" in req else None
                    resp = {"ok": True} if err is None else {"ok": False, "error": err}
                elif op == "sessions":
                    resp = {"ok": True, "sessions": hub.sessions_info()}
                elif op not in ("state", "intent"):
                    resp = {"ok": False, "error": f"unknown op {op!r}"}
                elif (picked := hub.pick(req.get("char")))[1] is not None:
                    resp = {"ok": False, "error": picked[1]}
                elif op == "intent":
                    try:
                        err = picked[0][0].set_intent(req.get("intent"))
                    except Exception as e:  # noqa: BLE001  (a display-only op must never drop the connection)
                        err = f"intent failed: {type(e).__name__}: {e}"
                    resp = {"ok": True} if err is None else {"ok": False, "error": err}
                else:
                    tap = picked[0][0]
                    tap.tick(time.monotonic())
                    resp = {"ok": True, **tap.state(int(req.get("since", 0)),
                                                    snapshot=bool(req.get("snapshot", True)))}
            resp["gate"] = hub.gate.status()
            writer.write((json.dumps(resp) + "\n").encode())
            await writer.drain()
    except (ConnectionResetError, BrokenPipeError):
        pass
    finally:
        try:
            writer.close()
        except Exception:
            pass


async def amain(args):
    args.hub = InjectionHub(AgentGate(args.budget_file or os.path.join(args.logdir, "agent_budget.json")))
    args.tags_used = set()
    args.memory_writer = MemoryWriter(args.memory_db) if args.memory_db else None
    args.eerie = soul_jar.EerieSeen()
    args.walkers = None if args.no_map_z else pathfind.Walkers()
    print(f"[proxy] agent gate: {args.hub.gate.status()['state']} ({args.hub.gate.path}); "
          f"memory: {args.memory_db or 'off'}; map z: {'off' if args.no_map_z else 'on'}")
    control = await asyncio.start_server(
        lambda r, w: handle_control(r, w, args.hub),
        args.control_host, args.control_port)
    state = await asyncio.start_server(
        lambda r, w: handle_state(r, w, args.hub),
        args.control_host, args.state_port)
    server = await asyncio.start_server(
        lambda r, w: handle_client(r, w, args), args.listen_host, args.listen_port)
    print(f"[proxy] listening on {args.listen_host}:{args.listen_port}, "
          f"upstream {'<NAT lookup :%d>' % args.nat_lookup_port if args.nat_lookup_port else args.upstream_host}:{args.upstream_port}, "
          f"control {args.control_host}:{args.control_port}, state {args.control_host}:{args.state_port}")
    try:
        async with server, control, state:
            await server.serve_forever()
    finally:
        args.hub.gate.save(force=True)
        if args.memory_writer is not None:
            args.memory_writer.flush()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--listen-host", default="127.0.0.1")
    p.add_argument("--listen-port", type=int, default=2593)
    p.add_argument("--upstream-host", default="play.uooutlands.com")
    p.add_argument("--upstream-port", type=int, default=2593)
    p.add_argument("--nat-lookup-port", type=int, default=0,
                   help="dial the server each client originally connected to, as reported by "
                        "divert_nat.py on this localhost port (25943); overrides --upstream-host. "
                        "0 = off (tests)")
    p.add_argument("--upstream-bind", default="",
                   help="local IP to bind the upstream connection to (NAT loop prevention)")
    p.add_argument("--upstream-bind-port", type=int, default=0,
                   help="local port for the upstream connection (NAT loop prevention)")
    p.add_argument("--control-host", default="127.0.0.1")
    p.add_argument("--control-port", type=int, default=25941,
                   help="localhost control listener for agent action injection")
    p.add_argument("--state-port", type=int, default=25942,
                   help="localhost JSON-lines state endpoint (movement + world model)")
    p.add_argument("--logdir", default="logs")
    p.add_argument("--budget-file", default=None,
                   help="agent gate state (breaks, daily budget, pause/kill); default <logdir>/agent_budget.json")
    p.add_argument("--memory-db", default="",
                   help="durable harness memory (SQLite, docs/MEMORY.md), e.g. harness/data/harness.db; "
                        "off when empty (tests)")
    p.add_argument("--no-map-z", action="store_true",
                   help="don't compute z per confirmed step from the map (z then changes only on server "
                        "anchors); for tests on synthetic coordinates")
    args = p.parse_args()
    try:
        asyncio.run(amain(args))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
