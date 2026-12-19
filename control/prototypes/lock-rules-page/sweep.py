"""PROTOTYPE, throwaway (#2172). Never merged.

Tests one row of the #2170 answer that was read and not run: with today's
other rules deleted, following each move on its own opens the same pieces at
the same readings as the per-sensor rule.

One train on a straight line of blocks. It is told a number of blocks one
way, reverses at rest, and is told a number of blocks back. Every reading is
the train's own. After each reading the pieces `Listed` keeps are compared
with those `PerMove` keeps.

Run in `control/`:

    uv run python prototypes/lock-rules-page/sweep.py
"""

import itertools
from dataclasses import dataclass
from typing import Any

from rules import Levels, Listed, PerMove, Record

STOP = 10  # a train stopped at a far sensor has its nose this far past it
T = "t"


@dataclass
class Line:
    """Blocks b0, b1, ... joined by transits t0, t1, ... Sensor `bN.A` is at
    the low end of block N and `bN.B` at its high end."""

    blocks: list[int]
    transit: int

    def __post_init__(self) -> None:
        self.span: dict[str, tuple[int, int]] = {}
        self.sensors: dict[str, int] = {}
        at = 0
        for n, length in enumerate(self.blocks):
            self.span[f"b{n}"] = (at, at + length)
            self.sensors[f"b{n}.A"] = at
            self.sensors[f"b{n}.B"] = at + length
            at += length
            if n < len(self.blocks) - 1:
                self.span[f"t.{n}"] = (at, at + self.transit)
                at += self.transit

    def entry(self, n: int, d: int) -> str:
        return f"b{n}.{'A' if d > 0 else 'B'}"

    def far(self, n: int, d: int) -> str:
        return f"b{n}.{'B' if d > 0 else 'A'}"

    def transit_id(self, n: int, d: int) -> str:
        """The transit out of block n the way d."""
        return f"t.{n if d > 0 else n - 1}"


class World:
    def __init__(self, line: Line, length: int, drop_at_far: bool) -> None:
        self.line, self.length = line, length
        self.d = 1
        self.goal = 0  # the block the train was last told into
        self.nose = line.sensors["b0.B"] + STOP
        self.listed, self.permove = Listed(), PerMove(drop_at_far)
        self.levels: Levels = {s: self.covers(p) for s, p in line.sensors.items()}
        self.listed.rule_8_placed(T, "b0", ("b0.A", "b0.B"))
        self.permove.placed(T, "b0")
        self.log: list[str] = []
        self.differs: list[dict[str, Any]] = []

    def covers(self, pos: int) -> bool:
        tail = self.nose - self.d * self.length
        return min(self.nose, tail) <= pos <= max(self.nose, tail)

    def tell(self) -> None:
        """The next transit and block are kept, and the train is told on."""
        line, d, x = self.line, self.d, self.goal
        y = x + d
        transit = line.transit_id(x, d)
        if transit not in self.listed.chains[T].pieces:
            self.listed.keep(T, transit, line.entry(y, d), line.far(x, d))
        self.listed.keep(T, f"b{y}", line.far(y, d), line.entry(y, d))
        for piece in (transit, f"b{y}"):
            if piece not in self.permove.pieces[T]:
                self.permove.keep(T, piece)
        self.listed.tell(T, f"b{y}", self.levels)
        record = Record(
            f"b{x}", transit, f"b{y}", line.far(x, d), line.entry(y, d), line.far(y, d)
        )
        self.permove.tell(T, record)
        self.goal = y
        self.log.append(f"told b{x} → b{y}")

    def turn(self) -> None:
        self.nose -= self.d * self.length
        self.d = -self.d
        self.listed.turn(T, self.levels)
        self.permove.turn(T)
        # The train is next told from the last block of its kept track.
        blocks = [p for p in self.listed.chains[T].pieces if "." not in p]
        self.goal = int(blocks[-1][1:])
        self.log.append("told to reverse")

    def run(self, hops: int, through: bool) -> None:
        """The train is told `hops` blocks on. `through`: each next move is
        told as the nose comes into a block. Otherwise at rest at the far
        sensor."""
        line = self.line
        last = self.goal + self.d * hops
        self.tell()
        while True:
            limit = line.sensors[line.far(self.goal, self.d)] + self.d * STOP
            step = self.next_change(limit)
            if step is None:
                self.nose = limit
                if self.goal == last:
                    return
                self.tell()
                continue
            self.nose, sensor = step
            occupied = self.covers(line.sensors[sensor])
            self.levels[sensor] = occupied
            self.listed.reading(sensor, occupied, self.levels)
            self.permove.reading(T, sensor, occupied, self.levels)
            self.log.append(f"{sensor} {'occupied' if occupied else 'clear'}")
            a, b = set(self.listed.kept()), set(self.permove.kept())
            if a != b:
                self.differs.append(
                    {
                        "at": len(self.log),
                        "reading": self.log[-1],
                        "list_only": sorted(a - b),
                        "per_move_only": sorted(b - a),
                    }
                )
            if (
                through
                and occupied
                and sensor == line.entry(self.goal, self.d)
                and self.goal != last
            ):
                self.tell()

    def next_change(self, limit: int) -> tuple[int, str] | None:
        """The nearest nose position, up to `limit`, where a sensor's level
        differs from what was last read."""
        d = self.d
        best: tuple[int, int, str] | None = None
        for sensor, pos in self.line.sensors.items():
            if self.levels[sensor]:
                at = pos + d * (self.length + 1)  # the tail has left it
                order = 1
            else:
                at = pos  # the nose reaches it
                order = 0
            run = (at - self.nose) * d
            if run < 0 or (at - limit) * d > 0:
                continue
            if run == 0 and self.covers(pos) == self.levels[sensor]:
                continue
            if best is None or (run, order) < best[:2]:
                best = (run, order, sensor)
        if best is None:
            return None
        return self.nose + d * best[0], best[2]


def cases() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for (
        blocks,
        transit,
        length,
        out_hops,
        back_hops,
        through,
        drop,
    ) in itertools.product(
        ([1000] * 5, [500] * 5, [1000, 400, 1500, 600, 1000]),
        (200, 700),
        (100, 450, 900, 1300, 1741, 2600, 3900),
        (1, 2, 3),
        (0, 1, 2),
        (False, True),
        (False, True),
    ):
        line = Line(list(blocks), transit)
        world = World(line, length, drop)
        world.run(out_hops, through)
        if back_hops:
            world.turn()
            if world.goal - back_hops < 0:
                continue
            world.run(back_hops, through)
        out.append(
            {
                "blocks": blocks,
                "transit": transit,
                "length": length,
                "out": out_hops,
                "back": back_hops,
                "through": through,
                "drop_at_far": drop,
                "readings": sum(1 for line_ in world.log if "told" not in line_),
                "differs": world.differs,
                "log": world.log,
                "left_list": sorted(world.listed.kept()),
                "left_per_move": sorted(world.permove.kept()),
            }
        )
    return out


def summary() -> dict[str, Any]:
    ran = cases()
    result: dict[str, Any] = {"cases": len(ran)}
    for drop in (False, True):
        mine = [c for c in ran if c["drop_at_far"] == drop]
        differing = [c for c in mine if c["differs"]]
        result["with_drop" if drop else "without_drop"] = {
            "cases": len(mine),
            "differing": len(differing),
            "forward_only_differing": sum(1 for c in differing if not c["back"]),
            "example": differing[0] if differing else None,
        }
    return result


if __name__ == "__main__":
    found = summary()
    print(found["cases"], "cases")
    for key in ("without_drop", "with_drop"):
        each = found[key]
        print(
            key,
            each["cases"],
            "cases,",
            each["differing"],
            "differ,",
            each["forward_only_differing"],
            "of them with no reversal",
        )
        if each["example"]:
            ex = each["example"]
            print(
                "  first:",
                {
                    k: ex[k]
                    for k in ("blocks", "transit", "length", "out", "back", "through")
                },
            )
            for line in ex["log"]:
                print("   ", line)
            for diff in ex["differs"][:6]:
                print("   differs", diff)
