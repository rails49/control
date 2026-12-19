"""PROTOTYPE, throwaway (#2165, extended for #2172). Never merged.

Drives the real lock table (`tc49.dispatcher.table`) and the real
`Incremental` strategy through seven scenarios and records the table after
each event. The rule list of #2170 (`rules.Listed`) is fed the same events:
what today's code locks it keeps, what today's code grants it tells, and
each reading it judges by its own rules. The page draws what is recorded
here and holds no rule of its own.

Run in `control/`:

    uv run python prototypes/lock-rules-page/generate.py

It writes `index.html` beside `page.html`.
"""

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import sweep
from rules import Listed

import tc49.dispatcher.table as T
from tc49.dispatcher import locking
from tc49.dispatcher.dispatch import Request
from tc49.dispatcher.locking import Incremental, Launched
from tc49.dispatcher.safety import safe
from tc49.dispatcher.table import Move, Table
from tc49.lib.layout import Layout, block_of

HERE = Path(__file__).parent


# -- the track as a strip, and what stands on it -----------------------------


@dataclass
class Piece:
    id: str  # block name, transit id, or "" for track the layout does not name
    kind: str  # "block" | "transit" | "beyond"
    start: int
    end: int
    label: str
    left: str = ""  # a block's end letter at `start`


class Strip:
    """Pieces in a row, cut at the sensors, in mm. A block is the track
    between its two sensors."""

    def __init__(self, spec: list[tuple[str, str, int, str, str]]) -> None:
        self.pieces: list[Piece] = []
        self.sensors: dict[str, int] = {}
        at = 0
        for ident, kind, length, label, left in spec:
            self.pieces.append(Piece(ident, kind, at, at + length, label, left))
            if kind == "block":
                right = "B" if left == "A" else "A"
                self.sensors[f"{ident}.{left}"] = at
                self.sensors[f"{ident}.{right}"] = at + length
            at += length
        self.length = at

    def dump(self) -> dict[str, Any]:
        return {
            "length": self.length,
            "pieces": [vars(piece) for piece in self.pieces],
            "sensors": [{"name": n, "pos": p} for n, p in self.sensors.items()],
        }


@dataclass
class Stock:
    """Something on the rails: a train, or cars a hand left."""

    head: float
    length: float
    direction: int  # +1 towards higher mm
    label: str

    @property
    def tail(self) -> float:
        return self.head - self.direction * self.length

    def covers(self, pos: float) -> bool:
        return min(self.head, self.tail) <= pos <= max(self.head, self.tail)


# -- safe(), with its working written down ------------------------------------


def traced_safe(
    cur: dict[str, str],
    rem: dict[str, list[str]],
    idle: list[str],
    held: dict[str, list[str]],
) -> dict[str, Any]:
    """`safety.safe` step for step, keeping each try. The answer is checked
    against the real function."""
    active = frozenset(cur)
    idle_blocks = frozenset(idle)
    dest = {t: (rem[t][-1] if rem[t] else cur[t]) for t in active}
    memo: dict[frozenset[str], bool] = {}
    tries: list[dict[str, Any]] = []

    def feasible(t: str, done: frozenset[str]) -> bool:
        frozen: dict[str, str] = {}
        for u in sorted(active - done - {t}):
            frozen[cur[u]] = f"{u} is frozen there"
            for b in held[u]:
                frozen.setdefault(b, f"{u} is frozen and holds it ahead")
        parked = {dest[u]: f"{u} has finished and is parked there" for u in done}
        walk: list[dict[str, Any]] = []
        ok = True
        for b in rem[t]:
            why = (
                frozen.get(b)
                or parked.get(b)
                or ("an idle train stands there" if b in idle_blocks else "")
            )
            walk.append({"block": b, "ok": not why, "why": why})
            if why:
                ok = False
                break
        tries.append({"done": sorted(done), "train": t, "walk": walk, "feasible": ok})
        return ok

    def safe_from(done: frozenset[str]) -> bool:
        if done == active:
            return True
        if done not in memo:
            memo[done] = any(
                feasible(t, done) and safe_from(done | {t})
                for t in sorted(active - done)
            )
        return memo[done]

    result = safe_from(frozenset())
    assert result == safe(cur, rem, idle, held)
    return {
        "cur": cur,
        "rem": rem,
        "idle": sorted(idle),
        "held": held,
        "tries": tries,
        "safe": result,
    }


# -- driving the real table ----------------------------------------------------


class View:
    """What a strategy reads of the dispatcher's `State`: the table, and the
    four things `State` holds beside it."""

    short_blocks = True
    named_by_join: frozenset[str] = frozenset()

    def __init__(self, sim: "Sim") -> None:
        self._sim = sim

    def __getattr__(self, name: str) -> Any:
        return getattr(self._sim.table, name)

    @property
    def roster(self) -> dict[str, int]:
        return self._sim.lengths

    @property
    def requested(self) -> frozenset[str]:
        return frozenset(self._sim.requests)


def is_block(resource: str) -> bool:
    return "." not in resource


class Sim:
    def __init__(
        self,
        layout: Layout,
        strip: Strip,
        lengths: dict[str, int],
        labels: dict[str, str],
    ) -> None:
        self.layout = layout
        self.strip = strip
        self.lengths = lengths
        self.labels = labels  # transit id -> short name
        self.table = Table(layout, {}, {}, {})
        self.strategy = Incremental(layout, 4)
        self.view = View(self)
        self.requests: dict[str, Request] = {}
        self.stock: dict[str, Stock] = {}
        self.levels: dict[str, bool] = {}
        self.frames: list[dict[str, Any]] = []
        self.listed = Listed()
        self.said: list[str] = []  # what the rule list did at this event
        self.sensor_at = {pos: name for name, pos in strip.sensors.items()}
        self.checks: list[dict[str, Any]] = []
        self.taken: list[tuple[str, T.Following, Any]] = []
        self.count = 0

    # names -----------------------------------------------------------------

    def name(self, resource: str) -> str:
        return self.labels.get(resource, resource)

    def names(self, resources: Any) -> str:
        return ", ".join(self.name(r) for r in resources)

    # the rule list, fed the same events --------------------------------------

    def edges(self, piece: str, d: int) -> tuple[str, str]:
        """The sensor behind `piece` and the one ahead of it, the way d."""
        at = next(p for p in self.strip.pieces if p.id == piece)
        lo, hi = self.sensor_at[at.start], self.sensor_at[at.end]
        return (lo, hi) if d > 0 else (hi, lo)

    def list_keep(self, train: str, effects: list[Any]) -> None:
        """What today's code locked for `train` is kept for it."""
        order = {p.id: i for i, p in enumerate(self.strip.pieces)}
        new = [
            resource
            for effect in effects
            if isinstance(effect, T.Granted) and effect.train == train
            for resource in effect.resources
            if resource not in self.listed.chains[train].pieces
        ]
        if new:
            self.said.append(f"Kept for {train}: {self.names(new)} (rule 1).")
        if train not in self.stock:  # a train the strip does not draw
            chain = self.listed.chains[train]
            chain.pieces += new
            chain.sensors += [f"{piece}?" for piece in new]
        else:
            d = self.stock[train].direction
            for piece in sorted(new, key=lambda r: d * order[r]):
                behind, ahead = self.edges(piece, d)
                self.listed.keep(train, piece, ahead, behind)

    def list_shown(self, train: str) -> str:
        chain = self.listed.chains[train]
        if chain.void:
            return ""
        return chain.sensors[chain.reached]

    def turn(self, train: str) -> None:
        """The train is told to reverse: its old tail is its nose."""
        stock = self.stock[train]
        stock.head, stock.direction = stock.tail, -stock.direction
        self.listed.turn(train, self.levels)
        self.said.append(
            f"{train} is told to reverse. Rule 15: nothing shown of its nose "
            "counts, and the sensor behind its new tail counts as passed."
        )
        self.say_under(train)

    def say_under(self, train: str) -> None:
        chain = self.listed.chains[train]
        if chain.under:
            due = chain.sensors[len(chain.under) + 1 :][:1]
            self.said.append(
                f"Rule 16: taken as under the train, reading occupied in a run "
                f"from the tail: {', '.join(sorted(chain.under))}."
                + (f" The nose is due next at {due[0]}." if due else "")
            )

    # the rails ---------------------------------------------------------------

    def put(self, name: str, head: float, length: float, direction: int = 1) -> None:
        self.stock[name] = Stock(head, length, direction, name)

    def level(self, sensor: str) -> bool:
        pos = self.strip.sensors[sensor]
        return any(each.covers(pos) for each in self.stock.values())

    def start(self) -> None:
        """Every sensor's first reading, as at the dispatcher's start."""
        for sensor in self.strip.sensors:
            self.levels[sensor] = self.level(sensor)
            self.table, _ = T.reading(self.table, sensor, self.levels[sensor])

    # events ------------------------------------------------------------------

    def place(self, train: str, block: str, note: str = "") -> None:
        before = self.table
        assert self.table.free(block, train), (block, train)
        self.table, effects = T.placing(self.table, train, block)
        opened = self.listed.rule_8_placed(train, block, (f"{block}.A", f"{block}.B"))
        self.said.append(
            f"Rule 8: {block} is kept for {train}."
            + (f" {self.names(opened)} opens." if opened else "")
        )
        self.frame("person", f"{train} is placed in {block}", before, effects, note)

    def request(
        self, train: str, depart: str, arrival: str, note: str = "", show: bool = True
    ) -> bool:
        before = self.table
        self.count += 1
        req = Request(f"r{self.count}", train, depart, (arrival,), 0)
        self.checks = []
        origin = self.table.block_of[train]
        result = self.strategy.launch(req, origin, depart, self.view)
        wanted = f"{train} asks for {origin} → {block_of(arrival)}"
        if isinstance(result, Launched):
            self.table, effects = T.committing(
                self.table, train, req.id, result.route, result.locked
            )
            self.requests[train] = req
            title = f"{wanted}: route committed"
            self.list_keep(train, effects)
        else:
            assert result is not None
            effects = []
            obstacle = result.obstacles[0]
            title = f"{wanted}: refused, {result.reason}"
            note = (
                f"grant_refused: {result.reason}, naming "
                f"{self.name(obstacle['resource'])}"
                + (f" held by {obstacle['holder']}. " if obstacle["holder"] else ". ")
                + note
            )
            into = block_of(arrival)
            reads = [
                sensor
                for sensor in (f"{into}.A", f"{into}.B")
                if self.levels.get(sensor, False)
            ]
            if reads:
                self.said.append(
                    f"Rule 4: no train is told into {into} while "
                    f"{' or '.join(reads)} reads occupied."
                )
        if show:
            self.frame("dispatcher", title, before, effects, note)
        return isinstance(result, Launched)

    def grant(self, train: str, note: str = "", show: bool = True) -> None:
        before = self.table
        self.checks = []
        move = self.strategy.grant(train, self.view)
        assert isinstance(move, Move), move
        self.table, effects = T.granting(self.table, train, move)
        self.list_keep(train, effects)
        fresh = self.listed.chains[train].placed
        self.listed.tell(train, move.into, self.levels)
        self.said.append(f"{train} is told it may run into {move.into} (rule 2).")
        if fresh:
            self.said.append(
                "Rule 15: the first telling after a placement. Nothing is shown "
                "of the nose, and the block's sensor behind the train counts as "
                "passed."
            )
            self.say_under(train)
        if show:
            self.frame(
                "dispatcher",
                f"Move granted to {train}: {move.from_block} → {move.into}",
                before,
                effects,
                note,
            )

    def reach(self, train: str, note: str = "", show: bool = True) -> None:
        before = self.table
        self.checks = []
        ahead = self.strategy.reach_ahead(train, self.view)
        if not ahead:
            return
        self.table, effects = T.locking(self.table, train, ahead)
        self.list_keep(train, effects)
        if show:
            self.frame(
                "dispatcher",
                f"Second block locked ahead for {train}: {self.names(ahead)}",
                before,
                effects,
                note,
            )

    def read(
        self, sensor: str, occupied: bool, note: str = "", show: bool = True
    ) -> None:
        before = self.table
        self.levels[sensor] = occupied
        self.taken = []
        explained = occupied and T._explained(before, sensor, frozenset())
        self.table, effects = T.reading(self.table, sensor, occupied)
        self.table, opened = T.opening(self.table)
        effects = [*effects, *opened]
        shown = {train: self.list_shown(train) for train in self.listed.chains}
        opened = self.listed.reading(sensor, occupied, self.levels)
        for train in self.listed.chains:
            if self.list_shown(train) != shown[train]:
                self.said.append(f"Rule 9: the nose of {train} is shown at {sensor}.")
        for each in opened:
            if each.pieces:
                self.said.append(
                    f"The whole of {each.train} is shown beyond a sensor: "
                    f"{self.names(each.pieces)} opens, by {each.rules}."
                )
        completed: list[str] = []
        for effect in effects:
            if isinstance(effect, T.MoveEnded):
                active = self.table.active.get(effect.train)
                if (
                    active is not None
                    and active.outstanding is None
                    and active.cur_index == len(active.route.blocks) - 1
                ):
                    self.table, _ = T.completing(self.table, effect.train)
                    del self.requests[effect.train]
                    completed.append(effect.train)
        if not show:
            return
        level = "occupied" if occupied else "clear"
        self.frame(
            "reading",
            f"{sensor} reads {level}",
            before,
            effects,
            note,
            facts=self.facts(before, sensor, occupied, explained),
            completed=completed,
        )

    def advance(
        self,
        name: str,
        to: float,
        notes: dict[str, str] | None = None,
        show: bool = True,
        each: Any = None,
    ) -> None:
        """The train runs until its head is at `to`. Each sensor it changes
        is one reading, in the order they come. `each` is called after every
        reading."""
        notes = notes or {}
        stock = self.stock[name]
        h0, t0, d = stock.head, stock.tail, stock.direction
        run = (to - h0) * d
        events: list[tuple[float, int, str]] = []
        for sensor, pos in self.strip.sensors.items():
            reach = (pos - h0) * d
            if 0 < reach <= run:
                events.append((reach, 0, sensor))
            leave = (pos - t0) * d + 1
            if 0 < leave <= run and (pos - t0) * d >= 0:
                events.append((leave, 1, sensor))
        for dist, _, sensor in sorted(events):
            stock.head = h0 + d * dist
            level = self.level(sensor)
            if level != self.levels[sensor]:
                key = f"{sensor} {'occupied' if level else 'clear'}"
                self.read(sensor, level, notes.get(key, ""), show)
                if each is not None:
                    each()
        stock.head = to

    def still(self, title: str, note: str = "") -> None:
        self.frame("train", title, self.table, [], note)

    def remove(self, train: str, note: str = "") -> None:
        before = self.table
        effects: list[Any] = []
        keep = self.table.kept(train)
        if train in self.table.active:
            self.table, effects = T.retiring(self.table, train, keep)
            self.requests.pop(train, None)
        self.table, more = T.removing(self.table, train)
        gone = self.listed.rule_8_removed(train)
        self.said.append(
            f"Rule 8: everything kept for {train} opens: {self.names(gone)}."
        )
        self.frame(
            "person",
            f"{train} is dragged to the roster: taken off the layout",
            before,
            [*effects, *more],
            note,
        )

    def lift(self, name: str, notes: dict[str, str] | None = None) -> None:
        """A hand lifts the stock off the rails. Each sensor it covered reads
        clear, one reading each."""
        notes = notes or {}
        del self.stock[name]
        for sensor in self.strip.sensors:
            if self.levels[sensor] and not self.level(sensor):
                self.read(sensor, False, notes.get(f"{sensor} clear", ""))

    # what a frame shows --------------------------------------------------------

    def effect_lines(self, before: Table, effects: list[Any]) -> list[str]:
        lines: list[str] = []
        for effect in effects:
            match effect:
                case T.Granted(train, resources):
                    lines.append(f"lock_granted: {train} takes {self.names(resources)}")
                case T.Released(train, resources):
                    lines.append(
                        f"lock_released: {train} gives up {self.names(resources)}"
                    )
                case T.Opened(train, resources):
                    lines.append(
                        f"lock_released: residue of {train} opens, "
                        f"{self.names(resources)}"
                    )
                case T.HeadIn(train, block):
                    lines.append(f"Head in: {train} is now recorded in {block}")
                case T.MoveEnded(train):
                    lines.append(f"The newest move of {train} has ended")
                case T.Placed(train, block):
                    lines.append(f"train_placed: {train} in {block}")
                case T.Removed(train):
                    lines.append(f"train_removed: {train}")
                case T.WithdrawWanted(train, _, into):
                    lines.append(f"withdraw_wanted: the move of {train} into {into}")
                case _:
                    pass
        was, now = before.disputed_blocks, self.table.disputed_blocks
        for block in sorted(now - was):
            lines.append(f"Disputed: {block}")
        for block in sorted(was - now):
            lines.append(f"Dispute ended: {block}")
        return lines

    def facts(
        self, before: Table, sensor: str, occupied: bool, explained: bool
    ) -> list[str]:
        """What each record that expects the sensor made of the reading."""
        lines: list[str] = []
        for _train, each, facts in self.taken:
            role = {each.exit: "exit", each.entry: "entry", each.far: "far"}.get(sensor)
            if role is None:
                continue
            move = f"{each.move.from_block} → {each.move.into}"
            said: list[str] = []
            if facts.head_in:
                said.append(f"the head is in {each.move.into}")
            if facts.tail_out:
                said.append(f"the tail has left {each.move.from_block}")
            if facts.whole_in:
                said.append(f"the whole train is in {each.move.into}")
            if facts.at_far:
                said.append("the nose is at the far sensor")
            if facts.out_of_order:
                said.append("out of order, so not this train")
            if not said:
                if role == "exit" and occupied:
                    said.append("noted, exit_read. No fact yet")
                elif role == "exit" and each.exit_read and not each.head_in:
                    said.append(
                        "noted, exit_clear. No fact until the head is in "
                        f"{each.move.into}"
                    )
                elif role == "exit" and not each.exit_read:
                    said.append(
                        "no fact: this sensor has not read occupied since the grant"
                    )
                elif role == "entry":
                    said.append("no fact: the head is not in")
                else:
                    said.append("no fact")
            lines.append(f"Record {move}, its {role} sensor: {'; '.join(said)}.")
        if not lines:
            lines.append(f"No Following record expects {sensor}.")
            if occupied:
                lines.append(
                    "A train explains the reading."
                    if explained
                    else "No train explains the reading."
                )
        return lines

    def lock_rows(self) -> list[dict[str, Any]]:
        table = self.table
        rows: list[dict[str, Any]] = []
        order = {p.id: i for i, p in enumerate(self.strip.pieces)}
        for resource, holder in sorted(
            table.locks.items(), key=lambda item: order.get(item[0], 99)
        ):
            listed = list(table.occupied.get(holder, ()))
            records = list(table.following.get(holder, ()))
            active = table.active.get(holder)
            ends: list[str] = []
            later: list[str] = []
            warn = False
            if resource in table.residue:
                kind = "residue"
                if is_block(resource):
                    why = f"{holder} was taken off while a sensor here read occupied"
                    ends = ["both its sensors read clear, or a train is placed here"]
                else:
                    why = "kept with the residue block at its end"
                    ends = ["neither of its blocks is residue"]
            elif resource in listed:
                kind = "occupied"
                at = listed.index(resource)
                standing = resource == table.block_of.get(holder)
                if standing:
                    why = "the block the train is recorded in"
                elif resource == table.crossing.get(holder):
                    why = "the transit the train is crossing"
                else:
                    why = "behind the train, not yet seen to be left"
                for record in records:
                    transit = record.move.transit
                    whole = (
                        f"whole train in {record.move.into}: {record.entry} "
                        "clear after the head is in"
                    )
                    if record.move.from_block == resource:
                        reads = table.readings.get(record.exit) is True
                        if not record.exit_read and (reads or record.head_in):
                            ends.append(
                                f"tail out will not come: {record.exit} has not "
                                "changed to occupied since the grant"
                            )
                        else:
                            ends.append(
                                f"tail out: {record.exit} occupied then clear, and "
                                f"the head in {record.move.into}"
                            )
                    if transit == resource:
                        ends.append(whole)
                    elif transit in listed and listed.index(transit) > at:
                        later.append(whole)
                if not ends:
                    if standing and holder not in table.crossing:
                        ends = ["the train's next move, a placement or a removal"]
                    else:
                        warn = True
            else:
                kind = "ahead"
                move = active.outstanding if active is not None else None
                if move is not None and resource == move.into:
                    why = "the block the outstanding move enters"
                    ends = ["joins the occupied list when the head is in"]
                elif move is not None and resource == move.transit:
                    why = "the transit of the outstanding move"
                    ends = ["joins the occupied list"]
                else:
                    why = "held ahead: locked, the move over it not yet granted"
                    ends = ["joins the occupied list as the train moves over it"]
            rows.append(
                {
                    "resource": resource,
                    "name": self.name(resource),
                    "holder": holder,
                    "kind": kind,
                    "why": why,
                    "ends": ends,
                    "later": later,
                    "warn": warn,
                }
            )
        return rows

    def record_rows(self, before: Table, kind: str) -> list[dict[str, Any]]:
        def key(record: T.Following) -> tuple[str, ...]:
            return (record.move.from_block, record.move.transit, record.move.into)

        rows: list[dict[str, Any]] = []
        whole_in = any(facts.whole_in for _, _, facts in self.taken)
        for train in sorted(set(before.following) | set(self.table.following)):
            now = list(self.table.following.get(train, ()))
            kept = [key(record) for record in now]
            for record in before.following.get(train, ()):
                if key(record) in kept:
                    kept.remove(key(record))
                    continue
                if kind == "dispatcher":
                    reason = (
                        "deleted at this grant: its nose had reached the far "
                        "sensor (at_far)"
                    )
                elif kind == "person":
                    reason = "deleted: a person said where the train is"
                elif whole_in:
                    reason = "ended: the whole train is in, at this move or a later one"
                else:
                    reason = "deleted: the tail left the block this move entered"
                rows.append(self.record_row(train, record, reason))
            for record in now:
                rows.append(self.record_row(train, record, ""))
        return rows

    def record_row(
        self, train: str, record: T.Following, dropped: str
    ) -> dict[str, Any]:
        return {
            "train": train,
            "move": f"{record.move.from_block} → {record.move.into}",
            "exit": record.exit,
            "entry": record.entry,
            "far": record.far,
            "exit_read": record.exit_read,
            "exit_clear": record.exit_clear,
            "head_in": record.head_in,
            "at_far": record.at_far,
            "dropped": dropped,
        }

    def frame(
        self,
        kind: str,
        title: str,
        before: Table,
        effects: list[Any],
        note: str,
        facts: list[str] | None = None,
        completed: list[str] | None = None,
    ) -> None:
        table = self.table
        assert not T.broken(table), T.broken(table)
        lines = self.effect_lines(before, effects)
        for train in completed or []:
            lines.append(f"request_completed: {train} is at its route's last block")
        frame: dict[str, Any] = {
            "kind": kind,
            "title": title,
            "note": note,
            "facts": facts or [],
            "effects": lines,
            "stock": {
                name: {
                    "lo": min(each.head, each.tail),
                    "hi": max(each.head, each.tail),
                    "dir": each.direction,
                    "placed": name in table.block_of,
                }
                for name, each in self.stock.items()
            },
            "sensors": dict(self.levels),
            "locks": self.lock_rows(),
            "records": self.record_rows(before, kind),
            "state": {
                "block_of": dict(table.block_of),
                "occupied": {
                    t: [self.name(r) for r in l] for t, l in table.occupied.items()
                },
                "crossing": {t: self.name(r) for t, r in table.crossing.items()},
                "active": {
                    train: {
                        "route": list(active.route.blocks),
                        "at": active.cur_index,
                        "outstanding": (
                            f"{active.outstanding.from_block} → {active.outstanding.into}"
                            if active.outstanding
                            else ""
                        ),
                    }
                    for train, active in table.active.items()
                },
                "by_move": {
                    train: [
                        {
                            "block": block_of(each.entry),
                            "entry": each.entry,
                            "far": each.far,
                            "tail_in": each.tail_in,
                            "far_read": each.far_read,
                        }
                        for each in blocks
                    ]
                    for train, blocks in table.by_move.items()
                },
                "residue": sorted(self.name(r) for r in table.residue),
                "disputed": sorted(table.disputed_blocks),
            },
            "checks": self.checks,
            "where": {
                train: {"block": block, "crossing": table.crossing.get(train, "")}
                for train, block in table.block_of.items()
            },
        }
        if not self.frames:
            frame["effects"] = [l for l in lines if not l.startswith("Dispute")]
        self.checks = []
        before_disputed = self.frames[-1]["list"]["disputed"] if self.frames else []
        disputed = self.listed.disputed(self.levels)
        for block in disputed:
            if block not in before_disputed:
                self.said.append(
                    f"Rule 20: a reading in {block} is unexplained. {block} is disputed."
                )
        for block in before_disputed:
            if block not in disputed:
                self.said.append(f"Rule 20: the dispute of {block} ends.")
        frame["list"] = {
            "kept": self.listed.kept(),
            "ahead": [
                piece
                for chain in self.listed.chains.values()
                for piece in chain.pieces[chain.told :]
            ],
            "chains": {
                train: {
                    "pieces": [self.name(p) for p in chain.pieces],
                    "shown": "" if chain.void else chain.sensors[chain.reached],
                    "under": sorted(chain.under),
                }
                for train, chain in self.listed.chains.items()
            },
            "disputed": disputed,
            "said": self.said,
        }
        self.said = []
        self.frames.append(frame)
        self.taken = []


# -- the spies: what the real code was asked and what it answered --------------

SIM: list[Sim] = []
_followed = T._followed
_safe = locking.safe


def followed_spy(draft: Any, train: str, each: Any, sensor: str, occupied: bool) -> Any:
    _, facts = T._taken(draft, train, each, sensor, occupied)
    SIM[-1].taken.append((train, each, facts))
    return _followed(draft, train, each, sensor, occupied)


def safe_spy(cur: Any, rem: Any, idle: Any, held: Any) -> bool:
    trace = traced_safe(
        dict(cur),
        {t: list(b) for t, b in rem.items()},
        list(idle),
        {t: list(b) for t, b in held.items()},
    )
    # Rule 6 (#2174): `held` is every block kept for the train besides the one
    # it is in. Transits are left out here: `rem` does not carry them yet.
    chains = SIM[-1].listed.chains
    also = {
        t: [
            piece
            for piece in (chains[t].pieces if t in chains else [])
            if is_block(piece) and piece != cur[t] and piece not in held[t]
        ]
        for t in cur
    }
    trace["list_also"] = {t: blocks for t, blocks in also.items() if blocks}
    trace["list_safe"] = _safe(cur, rem, idle, {t: [*held[t], *also[t]] for t in cur})
    SIM[-1].checks.append(trace)
    return trace["safe"]


T._followed = followed_spy
locking.safe = safe_spy


def sim(*args: Any, **kwargs: Any) -> Sim:
    SIM.append(Sim(*args, **kwargs))
    return SIM[-1]


# -- the railroads ---------------------------------------------------------------


def line() -> Layout:
    """U, X, Y and Z in a row, each joined to the next by one transit."""
    return Layout.from_document(
        {
            "layout": "line",
            "blocks": {b: {"length": 1000} for b in "UXYZ"},
            "connections": {
                "ux": {"transits": {"t": ["U.B", "X.A"]}},
                "xy": {"transits": {"t": ["X.B", "Y.A"]}},
                "yz": {"transits": {"t": ["Y.B", "Z.A"]}},
            },
        }
    )


LINE = {"ux.t": "U–X", "xy.t": "X–Y", "yz.t": "Y–Z"}


def station_c() -> Layout:
    """The four blocks of #2155, with the bench drawing's transit ids."""
    return Layout.from_document(
        {
            "layout": "station-c",
            "blocks": {b: {"length": 1000} for b in ("C3b", "C3a", "CW", "A1")},
            "connections": {
                "j3": {"transits": {"C3a_A__C3b_B": ["C3a.A", "C3b.B"]}},
                "j4": {"transits": {"C3a_B__CW_B": ["C3a.B", "CW.B"]}},
                "j1": {"transits": {"A1_A__CW_A": ["A1.A", "CW.A"]}},
            },
        }
    )


STATION_C = {
    "j3.C3a_A__C3b_B": "C3b–C3a",
    "j4.C3a_B__CW_B": "C3a–CW",
    "j1.A1_A__CW_A": "CW–A1",
}


def single_line() -> Layout:
    """Two stations of two tracks each, joined by a single line of three
    blocks."""
    return Layout.from_document(
        {
            "layout": "single-line",
            "blocks": {
                b: {"length": 1000} for b in ("W1", "W2", "M1", "M2", "M3", "E1", "E2")
            },
            "connections": {
                "west": {"transits": {"w1": ["W1.B", "M1.A"], "w2": ["W2.B", "M1.A"]}},
                "m12": {"transits": {"t": ["M1.B", "M2.A"]}},
                "m23": {"transits": {"t": ["M2.B", "M3.A"]}},
                "east": {"transits": {"e1": ["M3.B", "E1.A"], "e2": ["M3.B", "E2.A"]}},
            },
        }
    )


SINGLE = {
    "west.w1": "W1–M1",
    "west.w2": "W2–M1",
    "m12.t": "M1–M2",
    "m23.t": "M2–M3",
    "east.e1": "M3–E1",
    "east.e2": "M3–E2",
}


# -- the scenarios -----------------------------------------------------------------


def short_train() -> dict[str, Any]:
    strip = Strip(
        [
            ("X", "block", 1000, "X", "A"),
            ("xy.t", "transit", 300, "X–Y", ""),
            ("Y", "block", 1000, "Y", "A"),
        ]
    )
    s = sim(line(), strip, {"t": 450}, LINE)
    s.put("t", 700, 450)
    s.start()
    s.place(
        "t",
        "X",
        "A placement takes the block's lock. Both sensors of X read clear: the "
        "lock rests on the person's word, not on a reading.",
    )
    s.request(
        "t",
        "X.B",
        "Y.A",
        "The launch locks the first transit and the first block of the route. "
        "Nothing moves yet. Both are on no occupied list: held ahead.",
    )
    s.grant(
        "t",
        "The grant adds one Following record. It names three sensors: the exit "
        "X.B, the entry Y.A and the far sensor Y.B. The transit joins the head "
        "of the occupied list. From here on only this record turns readings "
        "into releases.",
    )
    s.advance(
        "t",
        2310,
        {
            "X.B occupied": "The nose is at the exit sensor. The record notes "
            "that the exit has read occupied. Nothing is released.",
            "Y.A occupied": "The entry sensor reads occupied, in order: the "
            "head is in Y. The train is now recorded in Y, and Y joins the "
            "occupied list. X stays locked: its exit sensor still reads "
            "occupied, the tail is over it.",
            "X.B clear": "The exit read occupied and now clear, and the head "
            "is in Y. That is tail out. X is released, and only X.",
            "Y.A clear": "The entry sensor reads clear after the head came "
            "in: the whole train is in Y. The transit is released with "
            "anything of the train's still held behind it. The record is "
            "deleted. The request ends, since Y is the route's last block.",
            "Y.B occupied": "The train stops at the far sensor. No record is "
            "left to take the reading, and nothing changes. The train "
            "explains it: Y.B is the far sensor of the move that brought it "
            "in.",
        },
    )
    return {
        "id": "short-train",
        "tab": "One move",
        "title": "A short train over one move",
        "about": "A 450 mm train goes from X to Y. It is longer than the 300 mm "
        "between X's exit sensor and Y's entry sensor, and shorter than a "
        "block. Watch the one record: the exit sensor clearing releases X, "
        "the entry sensor clearing releases the transit.",
        "view": "strip",
        "strip": strip.dump(),
        "frames": s.frames,
    }


def long_train() -> dict[str, Any]:
    strip = Strip(
        [
            ("", "beyond", 1300, "track behind C3b", ""),
            ("C3b", "block", 550, "C3b", "A"),
            ("j3.C3a_A__C3b_B", "transit", 400, "C3b–C3a", ""),
            ("C3a", "block", 1060, "C3a", "A"),
            ("j4.C3a_B__CW_B", "transit", 400, "C3a–CW", ""),
            ("CW", "block", 1500, "CW", "B"),
            ("j1.A1_A__CW_A", "transit", 350, "CW–A1", ""),
            ("A1", "block", 2000, "A1", "A"),
        ]
    )
    s = sim(station_c(), strip, {"Zug": 1741}, STATION_C)
    s.put("Zug", 1830, 1741)
    s.start()
    s.place(
        "Zug",
        "C3b",
        "The issue does not say how the train came to C3b. The page places it "
        "there by hand. A placement names one block, so the track behind C3b "
        "that the train also covers is kept for nobody. That is outside this "
        "scenario.",
    )
    s.request(
        "Zug",
        "C3b.B",
        "C3a.A",
        "The earlier request of the issue: C3b to C3a. The train is longer "
        "than C3a.",
    )
    s.grant("Zug", "One record: exit C3b.B, entry C3a.A, far C3a.B.")
    s.advance(
        "Zug",
        3320,
        {
            "C3b.B occupied": "The nose is at the exit sensor.",
            "C3a.A occupied": "The head is in C3a.",
            "C3b.A clear": "The tail has come into C3b. No record names C3b.A.",
            "C3a.B occupied": "The nose is at C3a's far sensor while C3a.A "
            "still reads occupied: the train does not fit. The record is "
            "marked at_far, the move ends and so does the request. The record "
            "stays, because it still waits for two readings: C3b.B clear, "
            "which releases C3b, and C3a.A clear, which releases the transit.",
        },
    )
    s.request(
        "Zug",
        "C3a.B",
        "A1.A",
        "The request of the issue: on to A1 over CW. The launch locks the "
        "transit C3a–CW and CW.",
    )
    s.grant(
        "Zug",
        "16:45:42 in the recorded run. The grant deletes every older record "
        "marked at_far (#1171). That was the only record waiting for C3b.B "
        "clear and C3a.A clear. C3b and the transit C3b–C3a are still locked, "
        "and from here no record releases them. The rule assumes a train fits "
        "its block.",
    )
    s.advance(
        "Zug",
        5220,
        {
            "C3b.B clear": "16:45:46.8. The tail has left C3b. No record "
            "expects C3b.B, so today nothing is released. Under the rule "
            "list the nose was shown further on, at C3a.B, so C3b opens.",
            "CW.B occupied": "The head is in CW.",
            "C3a.A clear": "16:45:51.2. The tail has left the transit "
            "C3b–C3a. Again no record expects the sensor. The rule list "
            "opens the transit.",
            "C3a.B clear": "The tail has left C3a. The record C3a → CW takes "
            "this one: its exit read occupied at the grant, reads clear now, "
            "and the head is in CW. C3a is released under both rules. C3b and "
            "C3b–C3a stay locked today, behind track that is already free.",
            "CW.A occupied": "16:46:02.9. The nose is at CW's far sensor "
            "while CW.B still reads occupied. The record C3a → CW is marked "
            "at_far. It still waits for CW.B clear.",
        },
    )
    s.grant(
        "Zug",
        "16:46:25. In the recorded run the grant into A1 came 22 s after the "
        "nose reached CW.A. The page does not show what it waited for. The "
        "grant deletes the record C3a → CW, which was at_far. Now nothing "
        "waits for CW.B clear either.",
    )
    s.advance(
        "Zug",
        7570,
        {
            "CW.B clear": "16:46:35.9. The tail has left the transit C3a–CW. "
            "No record expects CW.B. The rule list opens the transit.",
            "A1.A occupied": "The head is in A1.",
            "CW.A clear": "The tail has left CW. The record CW → A1 takes it: "
            "CW is released under both rules.",
            "A1.A clear": "16:47:03.2. The whole train is in A1. The record "
            "CW → A1 releases its transit and everything of the train's still "
            "on the list behind it: C3b, C3b–C3a and C3a–CW go now. C3b was "
            "held 76 s after its sensor read clear.",
            "A1.B occupied": "The train stops at A1's far sensor.",
        },
    )
    return {
        "id": "long-train",
        "tab": "#2155",
        "title": "The #2155 run: a 1741 mm train, C3b → C3a → CW → A1",
        "about": "The run recorded on 2026-12-18. Piece lengths are "
        "chosen so the readings come in the order the issue records. They are "
        "not measured, and A1 is drawn long enough to hold the train.",
        "view": "strip",
        "strip": strip.dump(),
        "frames": s.frames,
    }


def reversal() -> dict[str, Any]:
    strip = Strip(
        [
            ("U", "block", 500, "U", "A"),
            ("ux.t", "transit", 300, "U–X", ""),
            ("X", "block", 1000, "X", "A"),
            ("xy.t", "transit", 300, "X–Y", ""),
            ("Y", "block", 700, "Y", "A"),
        ]
    )
    s = sim(line(), strip, {"t": 900}, LINE)
    s.put("t", 1750, 900)
    s.start()
    s.place("t", "X", "A 900 mm train stands in X. Y is 700 mm long.")
    s.request("t", "X.B", "Y.A", "", show=False)
    s.grant("t", "The request X to Y, launched and granted.")
    s.advance(
        "t",
        2810,
        {
            "X.B occupied": "The nose is at X's exit sensor.",
            "Y.A occupied": "The head is in Y.",
            "X.B clear": "Tail out: X is released.",
            "Y.B occupied": "The nose is at Y's far sensor and the tail is "
            "still on the transit, over Y.A. The record is marked at_far and "
            "the request ends. The record stays: it waits for Y.A clear, "
            "which would mean the whole train is in Y. The train stands "
            "across Y's entry end.",
        },
    )
    s.turn("t")
    s.request(
        "t",
        "Y.A",
        "X.B",
        "A new request sends the train back to X. It leaves Y through Y.A, "
        "the end it came in by. The launch locks X again. The transit is "
        "already the train's.",
    )
    s.grant(
        "t",
        "Two things happen at this grant. The old at_far record is deleted. "
        "If it stayed, Y.A reading clear would count as its whole train in "
        "and release the transit under the train. And the new record starts "
        "with exit_read false although Y.A reads occupied: an older record "
        "entered Y by this end, so only an occupied reading after the grant "
        "counts (#1336). The transit moves to the head of the occupied list.",
    )
    s.advance(
        "t",
        790,
        {
            "Y.B clear": "The old nose, now the tail, leaves Y's far sensor. "
            "No record names Y.B in this direction.",
            "X.B occupied": "The head is in X.",
            "Y.A clear": "The whole train has left Y. The record's exit "
            "sensor is Y.A, but exit_read is false and stays false: the "
            "sensor read occupied the whole time, so no reading came. No "
            "tail out. Y stays locked.",
            "X.B clear": "The whole train is in X. The transit is released "
            "with everything behind it on the list, and that is where Y "
            "goes. A train too long to fit in X would keep Y.",
            "X.A occupied": "The train stops at X's far sensor.",
        },
    )
    return {
        "id": "reversal",
        "tab": "Reversal",
        "title": "A reversal out of a block through its entry end",
        "about": "A 900 mm train runs into Y, which is 700 mm long, and "
        "stands across Y's entry sensor. Then it is sent back the way it "
        "came. Watch the grant of the move back, and what Y.A reading clear "
        "does not do.",
        "view": "strip",
        "strip": strip.dump(),
        "frames": s.frames,
    }


def between_sensors() -> dict[str, Any]:
    strip = Strip(
        [
            ("X", "block", 1000, "X", "A"),
            ("xy.t", "transit", 300, "X–Y", ""),
            ("Y", "block", 1000, "Y", "A"),
        ]
    )
    s = sim(line(), strip, {"loco": 150}, LINE)
    s.put("loco", 600, 150)
    s.start()
    s.place(
        "loco",
        "X",
        "A 150 mm loco stands in the middle of X. Both sensors read clear. "
        "The lock on X does not depend on a reading.",
    )
    s.request("loco", "X.B", "Y.A", "", show=False)
    s.grant("loco", "The request X to Y, launched and granted.")
    s.advance(
        "loco",
        1200,
        {
            "X.B occupied": "The nose is at X's exit sensor.",
            "X.B clear": "The loco is wholly past X.B and short of Y.A. It "
            "stands on the points, and every sensor reads clear. The record "
            "notes exit_clear and gives no fact: the tail counts as out only "
            "once the head is in Y (#1492). Until then a clear exit sensor "
            "could be something that was not this train. X, the transit and "
            "Y all stay locked.",
        },
    )
    s.still(
        "The loco stops on the points. No reading.",
        "Say track power is cut here. Nothing reads occupied anywhere, and "
        "all three locks hold for as long as the loco stands. What holds "
        "them is the occupied list and the record, not a sensor level.",
    )
    s.advance(
        "loco",
        1900,
        {
            "Y.A occupied": "The head is in Y, and the exit had already read "
            "occupied and clear. Head in and tail out come at the same "
            "reading: X is released now.",
            "Y.A clear": "The whole train is in Y. The transit is released, "
            "the record is deleted, the request ends.",
        },
    )
    s.still(
        "The loco stops in the middle of Y. No reading.",
        "Both sensors of Y read clear again. Y stays locked: it is the block "
        "the train is recorded in, and no record is left that a reading "
        "could act on. Only the train's next move, a placement or a removal "
        "ends this lock.",
    )
    return {
        "id": "between-sensors",
        "tab": "Between sensors",
        "title": "A short train standing between two clear sensors",
        "about": "A 150 mm loco is shorter than the 300 mm between X's exit "
        "sensor and Y's entry sensor. It stands twice where no sensor sees "
        "it: on the points, and in the middle of a block.",
        "view": "strip",
        "strip": strip.dump(),
        "frames": s.frames,
    }


def residue() -> dict[str, Any]:
    strip = Strip(
        [
            ("X", "block", 1000, "X", "A"),
            ("xy.t", "transit", 300, "X–Y", ""),
            ("Y", "block", 1000, "Y", "A"),
            ("yz.t", "transit", 300, "Y–Z", ""),
            ("Z", "block", 1000, "Z", "A"),
        ]
    )
    s = sim(line(), strip, {"freight": 600, "loco": 150}, LINE)
    s.put("freight", 800, 600)
    s.put("loco", 3200, 150)
    s.start()
    s.place("loco", "Z", "")
    s.frames.clear()
    s.place(
        "freight",
        "X",
        "A 600 mm train stands in X. A 150 mm loco stands in the middle of Z, "
        "between its sensors.",
    )
    s.request("freight", "X.B", "Y.A", "", show=False)
    s.grant("freight", "The request X to Y, launched and granted.")
    s.advance(
        "freight",
        1500,
        {
            "X.B occupied": "The nose is at X's exit sensor.",
            "Y.A occupied": "The head is in Y. The train stands across the "
            "points: X.B and Y.A both read occupied.",
        },
    )
    s.remove(
        "freight",
        "A person drags the train to the roster while it stands there. The "
        "request is cancelled first. Then everything the train held is "
        "released, except each block it held that reads occupied, and the "
        "transit between them (Table.kept). Those stay locked to the removed "
        "train as residue. The train is in no block and on no list, and no "
        "record is left.",
    )
    s.lift(
        "freight",
        {
            "X.B clear": "A hand lifts the cars. X.B reads clear, so neither "
            "sensor of X reads occupied: X opens. The transit stays, because "
            "Y is still residue.",
            "Y.A clear": "Y reads clear and opens. The transit opens with "
            "it: neither of its blocks is residue any more.",
        },
    )
    s.remove(
        "loco",
        "The loco in Z is dragged to the roster too, and nobody lifts it. "
        "Neither sensor of Z reads occupied, so nothing is kept. Z is "
        "released at once with the loco still standing in it. Residue "
        "protects only stock that covers a sensor.",
    )
    return {
        "id": "residue",
        "tab": "Residue",
        "title": "A removal leaving residue",
        "about": "Residue as the code has it today. One train is taken off "
        "the layout while it stands over two sensors, another while it "
        "stands between them.",
        "view": "strip",
        "strip": strip.dump(),
        "frames": s.frames,
    }


def yard() -> Layout:
    """C5 and C6, joined by one transit."""
    return Layout.from_document(
        {
            "layout": "yard",
            "blocks": {b: {"length": 1000} for b in ("C5", "C6")},
            "connections": {"j": {"transits": {"t": ["C5.B", "C6.A"]}}},
        }
    )


YARD = {"j.t": "C5–C6"}


def placement() -> dict[str, Any]:
    strip = Strip(
        [
            ("C5", "block", 1000, "C5", "A"),
            ("j.t", "transit", 300, "C5–C6", ""),
            ("C6", "block", 1000, "C6", "A"),
        ]
    )
    s = sim(yard(), strip, {"Zug 2": 400, "Köf": 180, "Lok": 200}, YARD)
    s.put("Zug 2", 2300, 400)
    s.put("Lok", 700, 200)
    s.start()
    s.place("Lok", "C5", "")
    s.frames.clear()
    s.said = []
    s.place(
        "Zug 2",
        "C6",
        "Zug 2 is cars with no loco. A person dragged it into C6. The cars "
        "stand over C6.B, which reads occupied. A loco, Lok, stands in C5.",
    )
    s.remove(
        "Zug 2",
        "The person drags Zug 2 back to the roster. The cars stay on the "
        "rails. Today C6 stays locked to Zug 2 as residue, because C6.B reads "
        "occupied. Under the rule list everything kept for Zug 2 opens, and "
        "the reading on C6.B, which no train explains any more, disputes C6.",
    )
    s.request(
        "Lok",
        "C5.B",
        "C6.A",
        "Lok asks to run into C6. Both rule sets refuse it, for different "
        "reasons. Today the lock table refuses: C6 is locked to Zug 2. Under "
        "the rule list C6 is open, and rule 4 refuses: no train is told into "
        "a block while one of its sensors reads occupied.",
    )
    s.put("Köf", 1890, 180, -1)
    s.place(
        "Köf",
        "C6",
        "The person puts the loco Köf on the track in C6, against the cars, "
        "and drags Köf onto C6. This is the placement of #2153. Today it is "
        "accepted because another train's residue is free to a placement "
        "(Table.free), and the lock passes from Zug 2 to Köf. Under the rule "
        "list C6 is open, so the placement needs no exception. C6 is kept "
        "for Köf, and a placed train explains every occupied sensor of its "
        "block, so the dispute ends.",
    )
    return {
        "id": "placement",
        "tab": "#2153",
        "title": "The placement of #2153: a train placed where cars were left",
        "about": "Cars are taken off the roster while they stand over a "
        "sensor, and a loco is then placed in their block. Today this is "
        "residue and one exception to the free-block rule, known at two "
        "places. Under the rule list it is a removal, a dispute and a "
        "placement, with no rule of its own.",
        "view": "strip",
        "strip": strip.dump(),
        "frames": s.frames,
    }


def deadlock_check() -> dict[str, Any]:
    strip = Strip(
        [
            ("W1", "block", 1000, "W1", "A"),
            ("west.w1", "transit", 300, "W1–M1", ""),
            ("M1", "block", 1000, "M1", "A"),
            ("m12.t", "transit", 300, "M1–M2", ""),
            ("M2", "block", 1000, "M2", "A"),
            ("m23.t", "transit", 300, "M2–M3", ""),
            ("M3", "block", 1000, "M3", "A"),
            ("east.e1", "transit", 300, "M3–E1", ""),
            ("E1", "block", 1000, "E1", "A"),
        ]
    )
    s = sim(single_line(), strip, {"a": 400, "b": 400}, SINGLE)
    s.put("a", 700, 400)
    s.start()
    s.place("b", "E2", "")
    s.frames.clear()
    s.place(
        "a",
        "W1",
        "Train a stands in W1 and train b in E2. Neither has a request, so "
        "both are idle. An idle train's block is a permanent obstacle to the "
        "check.",
    )
    s.request(
        "a",
        "W1.B",
        "E1.A",
        "A launch is checked as if its first move were already under way: a "
        "in M1, with M2, M3 and E1 still to run. b is idle in E2, which a "
        "does not need. One order exists, a alone. The launch locks W1–M1 "
        "and M1.",
    )
    s.grant(
        "a",
        "The grant of the first move asks the same check again and gets the "
        "same answer.",
    )
    s.reach(
        "a",
        "While the move runs, a asks for its second block. The check is "
        "asked with a in M1 and holding M2. It passes, and M1–M2 and M2 are "
        "locked ahead.",
    )
    s.request(
        "b",
        "E2.A",
        "W2.B",
        "b wants to go west to W2. Its first transit and M3 are free in the "
        "lock table: nothing there refuses it. The check is asked with b in "
        "M3. It tries a first: a needs M3, where b would be frozen. It tries "
        "b first: b needs M2, which a holds. No train can finish first, so "
        "the state is unsafe and the launch is refused. Locked into M3, b "
        "would meet a head-on on the single line.",
    )

    def sweep() -> None:
        active = s.table.active.get("a")
        if (
            active is not None
            and active.outstanding is None
            and active.cur_index < len(active.route.blocks) - 1
        ):
            s.grant("a", show=False)
            s.reach("a", show=False)

    readings = [0]

    def counted() -> None:
        readings[0] += 1
        sweep()

    s.advance("a", 6210, show=False, each=counted)
    s.still(
        f"a runs to E1. {readings[0]} readings, not shown one by one.",
        "a is granted each next move as its head comes in, and each block "
        "and transit behind it is released as in the first scenario. Its "
        "request has ended. a is idle in E1.",
    )
    s.request(
        "b",
        "E2.A",
        "W2.B",
        "Every sweep asks again. Now a is idle in E1, which b does not need, "
        "and nothing b needs is held. One order exists, b alone, and the "
        "launch goes through.",
    )
    drawing = {
        "blocks": {
            "W1": [0, 0],
            "W2": [0, 1],
            "M1": [1, 0.5],
            "M2": [2, 0.5],
            "M3": [3, 0.5],
            "E1": [4, 0],
            "E2": [4, 1],
        },
        "transits": {
            "west.w1": ["W1", "M1"],
            "west.w2": ["W2", "M1"],
            "m12.t": ["M1", "M2"],
            "m23.t": ["M2", "M3"],
            "east.e1": ["M3", "E1"],
            "east.e2": ["M3", "E2"],
        },
        "labels": SINGLE,
    }
    for frame in s.frames:
        frame["trains"] = frame["where"]
    return {
        "id": "deadlock-check",
        "tab": "safe()",
        "title": "safe() working through two trains on a single line",
        "about": "Two stations of two tracks each, joined by a single line "
        "of three blocks. The lock table keeps two trains off one piece of "
        "track. safe() grants nothing. It only refuses a lock the table "
        "would give, where giving it could leave no order in which every "
        "train finishes. Here each press is one question put to the check, "
        "not one reading.",
        "view": "schematic",
        "drawing": drawing,
        "frames": s.frames,
    }


def main() -> None:
    scenarios = [
        short_train(),
        long_train(),
        reversal(),
        between_sensors(),
        residue(),
        placement(),
        deadlock_check(),
    ]
    for scenario in scenarios:
        scenario["compare"] = scenario["view"] == "strip"
    # The commit of the code that ran: where this branch left main.
    commit = subprocess.run(
        ["git", "merge-base", "HEAD", "origin/main"],
        capture_output=True,
        text=True,
        check=True,
        cwd=HERE,
    ).stdout.strip()[:9]
    found = sweep.summary()
    for key in ("without_drop", "with_drop"):
        example = found[key]["example"]
        if example:
            del example["left_list"], example["left_per_move"]
    data = json.dumps(
        {"commit": commit, "scenarios": scenarios, "sweep": found}, ensure_ascii=False
    )
    page = (HERE / "page.html").read_text()
    (HERE / "index.html").write_text(
        page.replace("/*DATA*/", data.replace("</", "<\\/"))
    )
    for scenario in scenarios:
        print(scenario["id"], len(scenario["frames"]), "frames")


if __name__ == "__main__":
    main()
