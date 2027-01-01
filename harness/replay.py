"""Offline session replay through the full world-model pipeline.

Replays a raw proxy capture (logs/session_*.{c2s,s2c}.raw):

  S2C: 13-byte cleartext prelude `ff 00 0d | 7x 00 | 0c <s2c_key> <c2s_key>`
       (itself the 0xFF sub-0 dialect handshake frame), then every byte XOR
       s2c_key and UO static Huffman, one flush segment per packet
       (harness/uo/s2c.py, docs/CIPHER.md)
  C2S: 5-byte cleartext preamble (skipped) -> single-byte XOR with c2s_key
       (prelude byte 12) -> packets.py framing with C2S_OVERRIDES

Feed order: the raw captures carry no timestamps, so interleaving is not
recoverable. Order is: prelude frame, all C2S, all S2C. C2S-first is the
semantically safe choice — the login burst establishes identity (account,
character name, self serial) before S2C packets confirm/update it; the
server's absolute positions (0x1B/0x20/0x77) then overwrite C2S dead
reckoning, so the final self position is the server's. The runtime's clock
gives None (no time), so `seen_t`/`last_seen` times are absent.

Timed order (timed_packets / replay_timed): captures by the fixed proxy have a
jsonl row per packet in the proxy's processing order (viz_feed.py "exact");
each row's `t` and `src` are paired with the raw packet, so the replay sees
the session as the live proxy's WorldRuntime did, clock included.

S2C needs no framing heuristics: each Huffman flush segment is exactly one
packet. `stats["s2c_length_mismatch"]` counts segments whose length disagrees
with outlands_length (0 on every capture so far) as a table-regression canary.

replay_session() returns the final StateStore, the drained event list, and
the runtime (with counters) — the assertion surface for the replay tests.
"""
import collections
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from uo.packets import packet_length, C2S_OVERRIDES
from uo.outlands_table import outlands_length
from uo.s2c import PRELUDE_LEN, S2CStream, prelude_keys

from world.runtime import WorldRuntime, C2S, S2C

CLIENT_PREAMBLE_LEN = 5

ReplayResult = collections.namedtuple("ReplayResult",
                                      ["state", "events", "runtime"])


def _xor_table(key):
    """bytes.translate table XORing every byte with `key` (one byte)."""
    return bytes(b ^ key for b in range(256))


def _frame_c2s(buf, stats):
    """Consume buf into C2S packets; drop-byte resync on implausible lengths."""
    pkts = []
    while buf:
        plen = packet_length(buf, overrides=C2S_OVERRIDES)
        if plen == 0:
            stats["c2s_leftover"] = len(buf)
            break
        if plen < 0:
            stats["c2s_desyncs"] += 1
            del buf[0]
            continue
        pkts.append(bytes(buf[:plen]))
        del buf[:plen]
    return pkts


def s2c_packets(s2c_raw):
    """(s2c_key, c2s_key, [packet, ...]) from a raw S2C capture."""
    s2c_key, c2s_key = prelude_keys(s2c_raw[:PRELUDE_LEN])
    stream = S2CStream(s2c_key)
    pkts = [p for _, p in stream.feed(s2c_raw[PRELUDE_LEN:])]
    return s2c_key, c2s_key, pkts


def replay_session(c2s_path, s2c_path, on_s2c=None):
    """Replay a capture pair; c2s_path=None replays the server side only
    (proves state derivable from S2C alone). `on_s2c(rt, pkt)`, when given,
    runs after each S2C packet is fed (the state mid-session)."""
    c2s_raw = open(c2s_path, "rb").read() if c2s_path else b""
    s2c_raw = open(s2c_path, "rb").read()

    rt = WorldRuntime(clock=lambda: None)
    stats = {"c2s_desyncs": 0, "c2s_leftover": 0, "s2c_length_mismatch": 0}

    s2c_key, c2s_key, s2c_pkts = s2c_packets(s2c_raw)
    stats["s2c_key"] = s2c_key
    stats["c2s_key"] = c2s_key
    # the prelude IS a 0xFF sub-0 dialect frame (docs/WORLDMODEL.md §5)
    rt.feed_packet(S2C, s2c_raw[:PRELUDE_LEN])

    # C2S: skip the 5-byte preamble, XOR with the c2s key, frame
    c2s_plain = c2s_raw[CLIENT_PREAMBLE_LEN:].translate(_xor_table(c2s_key))
    for pkt in _frame_c2s(bytearray(c2s_plain), stats):
        rt.feed_packet(C2S, pkt)

    # S2C: one flush segment == one packet
    for pkt in s2c_pkts:
        if outlands_length(pkt, version=rt.state.protocol_version) != len(pkt):
            stats["s2c_length_mismatch"] += 1
        rt.feed_packet(S2C, pkt)
        if on_s2c is not None:
            on_s2c(rt, pkt)

    events = rt.drain_events()
    rt.replay_stats = stats
    return ReplayResult(rt.state, events, rt)


# a packet's row as the proxy writes it (viz_feed.py); any other row, and one of another shape, goes through json
_ROW = re.compile(rb'\{"dir": "(c2s|s2c)", (?:"src": "(\w+)", )?"id": "0x([0-9A-F]{2})", "len": (\d+), "hex": "([0-9a-f]*)", '
                  rb'"t": ([0-9.]+)\}\s*\Z')
_CHUNK = 1 << 20        # wire bytes decoded at a time: a replay that stops early never decodes the rest


def _s2c_stream(raw):
    """The packets of a raw S2C capture, decoded as they are asked for."""
    stream = S2CStream(prelude_keys(raw[:PRELUDE_LEN])[0])
    for i in range(PRELUDE_LEN, len(raw), _CHUNK):
        for _, p in stream.feed(raw[i:i + _CHUNK]):
            yield p


def iter_packets(base, until=math.inf):
    """(t, direction, src, packet) for capture `base` (logs/session_<tag> without extension) before the first row at
    `until` or later: the raw packets in the jsonl's row order, each with its row's time and sender ("client"/"agent"
    for C2S, "server" for S2C). Rows of packets the proxy fabricated for the client (src "proxy") are skipped like the
    live WorldRuntime never saw them. Raises ValueError if a row doesn't match its raw packet (id, length, hex prefix)."""
    with open(base + ".s2c.raw", "rb") as f:
        s2c_raw = f.read()
    with open(base + ".c2s.raw", "rb") as f:
        c2s_raw = f.read()
    _, c2s_key = prelude_keys(s2c_raw[:PRELUDE_LEN])
    s2c = _s2c_stream(s2c_raw)
    c2s = iter(_frame_c2s(bytearray(c2s_raw[CLIENT_PREAMBLE_LEN:].translate(_xor_table(c2s_key))), {}))
    with open(base + ".jsonl", "rb") as f:
        for n, line in enumerate(f):
            m = _ROW.match(line)
            if m is not None:
                d, src, pid, size, head, t = m.groups()
                d, src, t = d.decode(), src and src.decode(), float(t)
                pid, size, head = int(pid, 16), int(size), bytes.fromhex(head.decode())
            else:
                try:
                    row = json.loads(line)
                except ValueError:
                    return    # capture still being written
                if row.get("ev") == "s2c_prelude":
                    if row["t"] >= until:
                        return
                    yield row["t"], S2C, "server", s2c_raw[:PRELUDE_LEN]
                    continue
                d, src, t = row.get("dir"), row.get("src"), row.get("t")
                if d not in (C2S, S2C):
                    continue
                pid, size, head = int(row.get("id") or "-1", 16), row.get("len"), bytes.fromhex(row.get("hex", ""))
            if d == C2S:
                pkt, src = next(c2s, None), src or "client"
            elif src != "proxy":
                pkt, src = next(s2c, None), "server"
            else:
                continue
            if pkt is None:
                return
            if pid != pkt[0] or size != len(pkt) or not pkt.startswith(head):
                raise ValueError(f"{base}.jsonl row {n}: {d} row 0x{pid:02X}/{size} "
                                 f"doesn't match raw packet {pkt[:1].hex()}/{len(pkt)}")
            if t >= until:
                return
            yield t, d, src, pkt


def timed_packets(base):
    """Every packet of capture `base` as a list (iter_packets)."""
    return list(iter_packets(base))


# S2C packets that neither move Logan nor bring anything nearer or farther: no reason to prune
_STILL = frozenset((0x11, 0x1C, 0x1D, 0x2D, 0x54, 0x6D, 0x6E, 0x73, 0x98, 0xA1, 0xA2, 0xA3, 0xAE, 0xC0, 0xC1, 0xCC))
_PLACED = {0x20: 13, 0x77: 5, 0xF3: 17}     # ...and those that put one thing on a tile: where its x and y (u32) stand
_PRUNE = b"\x00\x00\x00\x05"                # 0xFF sub 5: World.ProcessDeletes


class ReplayRuntime(WorldRuntime):
    """A WorldRuntime for replaying hours of a capture: the same state and events, without the prunes that can't drop
    anything. The server asks for one after nearly every fourth packet (0xFF sub 5: 1,388,773 of the 5,931,096 packets of
    capture 20261224_105200, 32 of the 72 s its replay took); one is due only when something may stand out of view: since
    the last prune Logan moved, or a thing was put on a tile beyond his view range."""

    def __init__(self, clock=None):
        super().__init__(clock)
        self._far = True

    def prune(self):
        s = self.state.self
        super().prune()
        if s.serial is not None and s.position_absolute:
            self._far = False

    def feed_packet(self, direction, payload):
        if direction != S2C:
            self._far = self._far or payload[:1] != b"\x02"    # a walk moves him only when confirmed
        elif payload:
            pid = payload[0]
            if pid == 0xFF:
                sub = payload[3:7]
                if sub == _PRUNE and not self._far:
                    self.packet_counts[(direction, pid)] += 1
                    self.state.now = self.clock()
                    self.state.expire_last_seen()
                    return
            elif pid not in _STILL and not self._far:
                s, i = self.state.self, _PLACED.get(pid)
                r = self.state.view_range
                self._far = i is None or not (
                    abs(int.from_bytes(payload[i:i + 4], "big") - s.x) <= r
                    and abs(int.from_bytes(payload[i + 4:i + 8], "big") - s.y) <= r)
        super().feed_packet(direction, payload)


def replay_timed(base, packets=None):
    """Replay a capture in timed order (timed_packets) with the row clock."""
    now = [None]
    rt = WorldRuntime(clock=lambda: now[0])
    for t, d, _src, pkt in packets if packets is not None else timed_packets(base):
        now[0] = t
        rt.feed_packet(d, pkt)
    return ReplayResult(rt.state, rt.drain_events(), rt)


if __name__ == "__main__":
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    tag = sys.argv[1] if len(sys.argv) > 1 else "20260928_141253"
    result = replay_session(f"{root}/logs/session_{tag}.c2s.raw",
                            f"{root}/logs/session_{tag}.s2c.raw")
    import json
    print(json.dumps(result.state.snapshot(), indent=1))
    rt = result.runtime
    print(f"events: {len(result.events)}  stats: {rt.replay_stats}")
    print(f"parse_failures: {rt.parse_failures}  anomalies: {dict(rt.anomalies)}")
    print("unhandled:", {f"{d}:0x{p:02x}": n
                         for (d, p), n in sorted(rt.unhandled.items())})
