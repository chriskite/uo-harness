"""Where the Castaways go home, by town: what the captures showed, and what every voyage since has found out.

A Castaway aboard goes home as the ship crosses a line by his town ("Thank the gods, I've arrived home!"), never at a dock by any
capture. So the ocean runner sails to a place that has worked, the nearest of the town's (user 2027-01-01: Anchor's Rest was tried
at its north dock first every time, and then sailed round to the south). Each arrival and each stop that brought nobody home is
kept (`castaway_landings` in the memory store); a place that fails more often than it works is left out, a guessed one at once.
"""
from __future__ import annotations

from fishing_spot import CASTAWAY_GUESSED, CASTAWAY_LANDINGS
from ocean_nav import ocean_cheb

SAME_PLACE_R = 12                  # tiles: one crossing of the line and the next are the same place


class Places:
    def __init__(self, con=None):
        self._at: dict[str, list[list]] = {
            town: [[xy, int(town not in CASTAWAY_GUESSED), 0] for xy in at] for town, at in CASTAWAY_LANDINGS.items()}
        self._new: list[tuple] = []
        for town, x, y, home in con.execute("SELECT town, x, y, home FROM castaway_landings ORDER BY t") if con is not None else ():
            self._count(town, (x, y), home)

    def _count(self, town: str, xy: tuple[int, int], home: bool) -> None:
        here = self._at.setdefault(town, [])
        near = min(here, key=lambda p: ocean_cheb(p[0], xy), default=None)
        if near is None or ocean_cheb(near[0], xy) > SAME_PLACE_R:
            if not home:
                return
            near = [xy, 0, 0]
            here.append(near)
        near[1 if home else 2] += 1

    def note(self, t: float, town: str, xy: tuple[int, int], home: bool) -> None:
        self._count(town, xy, home)
        self._new.append((t, town, *xy, int(home)))

    def of(self, town: str) -> list[tuple[tuple[int, int], bool]]:
        """(place, whether anyone went home there yet) of each that is worth a stop."""
        return [(xy, homes > 0) for xy, homes, fails in self._at.get(town, ()) if fails <= homes and (homes or not fails)]

    def store(self, con) -> None:
        with con:
            con.executemany("INSERT OR REPLACE INTO castaway_landings(t, town, x, y, home) VALUES(?,?,?,?,?)", self._new)
        self._new = []
