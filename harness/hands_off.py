"""Hands-off players: named players whose fights we leave alone, as an ally's (user 2026-12-21: "avoid attacking a mob a
specific named player has already attacked or is attacking. Start with the player Sylvester [COOL]").

A monster one of them is fighting (HuntLoop.ally_fight: in war mode, one of them within tamer.ELSEWHERE_R) is never our
target or the pets' while it isn't on us or the pets, and once seen in such a fight it stays theirs for the run, its
corpse too (HuntLoop.ally_seen). Kept in the memory store as job events of job "hands_off": `add` {name, why} and
`clear` {name, why}; the newest event per name wins. Names match by `key`: threats.pk_key (case-insensitive, without
the "Lord "/"Lady " title) less a trailing guild tag ("Sylvester [COOL]" -> "sylvester"). `ctl hands-off`.
"""
import re

import threats

JOB = "hands_off"
TAG = re.compile(r"\s*\[[^\]]*\]\s*$")


def key(name: str | None) -> str:
    return threats.pk_key(TAG.sub("", name or ""))


def load(memory) -> dict[str, dict]:
    """{key(name): newest add's data + t}, cleared names dropped."""
    out = {}
    for e in memory.job_events(JOB):
        d = e["data"]
        k = key(d.get("name"))
        if not k:
            continue
        if e["kind"] == "add":
            out[k] = {**d, "t": e["t"]}
        elif e["kind"] == "clear":
            out.pop(k, None)
    return out


def add(memory, name: str, why: str = "") -> None:
    memory.job_event(JOB, "add", {"name": name.strip(), "why": why})


def clear(memory, name: str, why: str = "") -> None:
    memory.job_event(JOB, "clear", {"name": name.strip(), "why": why})
