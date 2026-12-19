"""PROTOTYPE, throwaway (#2172). Never merged.

Two rule sets that say what track is kept for a train and when it opens.
Neither knows the table, the layout or the page.

`Listed` is the rule list of #2170: what the readings show is told per
sensor. Each rule that reads a sensor is one function named for it.

`PerMove` is today's rules as #2170 left them after the deletion test, still
told per move: one record for each telling, followed on its three sensors.
It is here to test one row of that answer, which was read and not run.

The track kept for a train is a chain, tail to head. `sensors[i]` is behind
`pieces[i]` and `sensors[i + 1]` is ahead of it. A sensor ahead of a transit
is the next block's entry sensor. A sensor ahead of a block is its far
sensor.
"""

from dataclasses import dataclass, field

Levels = dict[str, bool]  # sensor -> reads occupied


def is_block(piece: str) -> bool:
    return "." not in piece


# -- the list of #2170 ---------------------------------------------------------


@dataclass
class Chain:
    pieces: list[str] = field(default_factory=list[str])
    sensors: list[str] = field(default_factory=list[str])
    told: int = 0  # the train was placed on or told onto pieces[:told]
    reached: int = 0  # the sensor its nose was last shown at
    void: bool = True  # nothing was shown of its nose since a placement or reversal
    under: set[str] = field(default_factory=set[str])  # rule 16
    beyond: bool = False  # the whole train was shown beyond sensors[0]
    placed: bool = True  # placed, and told no move since

    def entry(self, i: int) -> bool:
        """`sensors[i]` is an entry sensor for the way the train runs."""
        return i < len(self.pieces) and is_block(self.pieces[i])


@dataclass
class Opened:
    train: str
    pieces: list[str]
    rules: str


class Listed:
    def __init__(self) -> None:
        self.chains: dict[str, Chain] = {}

    def kept(self) -> dict[str, str]:
        return {p: t for t, chain in self.chains.items() for p in chain.pieces}

    # rules 7 and 8: track given back without the train passing ---------------

    def rule_8_placed(self, train: str, block: str, ends: tuple[str, str]) -> list[str]:
        """A placement keeps the named block and opens the rest."""
        old = self.chains.get(train)
        opened = [p for p in old.pieces if p != block] if old else []
        self.chains[train] = Chain([block], list(ends), told=1)
        return opened

    def rule_8_removed(self, train: str) -> list[str]:
        """A removal opens everything kept for the train."""
        return self.chains.pop(train).pieces

    def rule_7_cancelled(self, train: str) -> list[str]:
        """A piece the train was not yet told onto opens at once."""
        chain = self.chains[train]
        opened = chain.pieces[chain.told :]
        del chain.pieces[chain.told :]
        del chain.sensors[chain.told + 1 :]
        return opened

    # keeping and telling -----------------------------------------------------

    def keep(self, train: str, piece: str, ahead: str, leaves_by: str) -> None:
        """`piece` joins the head of the chain. `ahead` is the sensor at its
        far side. `leaves_by` is the sensor between it and the piece before,
        which turns a placed block the way the train will run."""
        chain = self.chains[train]
        if chain.sensors[-1] != leaves_by:
            assert chain.placed and len(chain.pieces) == 1
            chain.sensors.reverse()
        chain.pieces.append(piece)
        chain.sensors.append(ahead)

    def tell(self, train: str, upto: str, levels: Levels) -> None:
        """The train is told it may run onto the chain up to `upto`."""
        chain = self.chains[train]
        chain.told = chain.pieces.index(upto) + 1
        if chain.placed:
            chain.placed = False
            self.rule_15_void(chain, levels)

    def turn(self, train: str, levels: Levels) -> None:
        """The train is told to reverse. Rule 14, at rest with its last
        request ended, is the caller's."""
        chain = self.chains[train]
        chain.pieces.reverse()
        chain.sensors.reverse()
        chain.placed = False
        self.rule_15_void(chain, levels)

    # rules 9 to 16: what the readings show -----------------------------------

    def rule_15_void(self, chain: Chain, levels: Levels) -> None:
        """What was shown of the nose no longer counts. The sensor behind
        the new tail counts as passed."""
        chain.reached, chain.void, chain.beyond = 0, True, False
        chain.under = self.rule_16_under(chain, levels)

    def rule_16_under(self, chain: Chain, levels: Levels) -> set[str]:
        """The sensors that read occupied in an unbroken run from the new
        tail are under the train."""
        under: set[str] = set()
        for sensor in chain.sensors[1:]:
            if not levels.get(sensor, False):
                break
            under.add(sensor)
        return under

    def rule_9_nose(self, chain: Chain, sensor: str, levels: Levels) -> bool:
        """An occupied reading shows the nose at a sensor when it is the next
        sensor ahead of where the nose was last shown."""
        if sensor not in chain.sensors:
            return False
        at = chain.sensors.index(sensor)
        return at > chain.reached and all(
            levels.get(between, False) or between in chain.under
            for between in chain.sensors[chain.reached + 1 : at]
        )

    def rule_11_tail(self, chain: Chain, i: int, levels: Levels) -> bool:
        """The whole train is beyond a sensor that reads clear once the nose
        was shown further on."""
        return i < chain.reached and not levels.get(chain.sensors[i], False)

    def rule_12_own_clear(self, chain: Chain, i: int, levels: Levels) -> bool:
        """The whole train is beyond an entry sensor that reads clear after
        the nose was shown at it. Not so for a far sensor."""
        return (
            i == chain.reached
            and not chain.void
            and chain.entry(i)
            and not levels.get(chain.sensors[i], False)
        )

    def rule_13_open(self, chain: Chain, i: int) -> list[str]:
        """Every piece kept behind `sensors[i]` opens."""
        opened = chain.pieces[:i]
        del chain.pieces[:i]
        del chain.sensors[:i]
        chain.told = max(chain.told - i, 0)
        chain.reached -= i
        chain.beyond = True
        return opened

    def reading(self, sensor: str, occupied: bool, levels: Levels) -> list[Opened]:
        """One reading, after `levels` has it."""
        out: list[Opened] = []
        for train, chain in self.chains.items():
            if occupied and self.rule_9_nose(chain, sensor, levels):
                chain.reached = chain.sensors.index(sensor)
                chain.void, chain.under = False, set()
            for i in range(len(chain.sensors) - 1, 0, -1):
                by_11 = self.rule_11_tail(chain, i, levels)
                if by_11 or self.rule_12_own_clear(chain, i, levels):
                    rules = "rules 11 and 13" if by_11 else "rules 12 and 13"
                    out.append(Opened(train, self.rule_13_open(chain, i), rules))
                    break
        return out

    # rule 20: what explains a reading ----------------------------------------

    def rule_20_explained(self, sensor: str) -> bool:
        """The sensor is one a train may be at: on track kept for it, not
        ahead of where its nose was last shown, and not one the whole train
        was shown beyond."""
        for chain in self.chains.values():
            if sensor not in chain.sensors:
                continue
            at = chain.sensors.index(sensor)
            if chain.void or (at <= chain.reached and not (at == 0 and chain.beyond)):
                return True
        return False

    def disputed(self, levels: Levels) -> list[str]:
        """A reading is judged for as long as it stands."""
        return sorted(
            {
                sensor.split(".")[0]
                for sensor, occupied in levels.items()
                if occupied and not self.rule_20_explained(sensor)
            }
        )


# -- today's rules, told per move ---------------------------------------------


@dataclass
class Record:
    """One telling: out of `origin` by `exit`, over `transit`, into `into`
    by `entry`."""

    origin: str
    transit: str
    into: str
    exit: str
    entry: str
    far: str
    head_in: bool = False
    at_far: bool = False


class PerMove:
    """Each telling is followed on its three sensors, and a reading counts
    only for the record that expects it. The rules #2170's deletion test
    removed are left out: the exit sensor need not have read occupied first.
    `drop_at_far` keeps the rule of #2155 or leaves it out."""

    def __init__(self, drop_at_far: bool) -> None:
        self.drop_at_far = drop_at_far
        self.pieces: dict[str, list[str]] = {}  # tail to head
        self.records: dict[str, list[Record]] = {}

    def kept(self) -> dict[str, str]:
        return {p: t for t, pieces in self.pieces.items() for p in pieces}

    def placed(self, train: str, block: str) -> None:
        self.pieces[train], self.records[train] = [block], []

    def removed(self, train: str) -> None:
        del self.pieces[train], self.records[train]

    def keep(self, train: str, piece: str) -> None:
        self.pieces[train].append(piece)

    def tell(self, train: str, record: Record) -> None:
        records = self.records[train]
        if self.drop_at_far:
            records[:] = [each for each in records if not each.at_far]
        records.append(record)

    def turn(self, train: str) -> None:
        self.pieces[train].reverse()
        self.records[train] = []

    def reading(self, train: str, sensor: str, occupied: bool, levels: Levels) -> None:
        pieces, records = self.pieces[train], self.records[train]
        for record in list(records):
            if record not in records:
                continue
            tail_out = whole_in = False
            if occupied and sensor == record.entry and not record.head_in:
                record.head_in = True
                tail_out = not levels.get(record.exit, False)
            elif occupied and sensor == record.far and record.head_in:
                record.at_far = True
            elif not occupied and sensor == record.exit:
                tail_out = record.head_in
            elif not occupied and sensor == record.entry:
                whole_in = record.head_in
            if tail_out and record.origin in pieces:
                pieces.remove(record.origin)
                # Tail out of a block ends an older move into that block.
                records[:] = [each for each in records if each.into != record.origin]
            if whole_in and record.transit in pieces:
                del pieces[: pieces.index(record.transit) + 1]
                del records[: records.index(record) + 1]
