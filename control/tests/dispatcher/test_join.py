"""A request that names a train to join (#2132).

A request may carry `join`, the train it is to join, with `dest` the ends of
the one block that train stands in. The dispatcher admits it where that train
stands there with no move outstanding and is not crossing, routes the joining
train as far as the block before and holds it there at `stop`. The move into
the held block is not granted here.

Driven at the bus on `crossover-yard`, with the invariants checked: `ore`
stands in the terminal block `yard_w`, the siding, and `goods` in `up_e`, two
blocks away. Its route runs by `dn_w`, the block before, and `yard_w` is
entered by its B end alone.
"""

from typing import Any

import pytest
from bus.bus import Payload

from tc49.bench.runner import Assembly, assemble_live
from tc49.dispatcher import FullRoute, Incremental
from tc49.lib.scenario import TrainSpec
from tests.harness import events, load, press, stock, ticks
from tests.invariants import check

REQUESTS = "tc49/dispatch/request_submitted"
ALLOCATION = "tc49/dispatch/state/allocation"
PLACEMENT_WANTED = "tc49/dispatch/placement_wanted"
SETTINGS_WANTED = "tc49/layout/settings_wanted"
CANCEL_WANTED = "tc49/dispatch/cancel_wanted"
ARRIVAL_WANTED = "tc49/dispatch/arrival_wanted"
ASPECTS = "tc49/dispatch/state/aspects"

SIDING = ["yard_w.A", "yard_w.B"]
JOIN: Payload = {
    "id": "goods-1",
    "train": "goods",
    "depart": "up_e.A",
    "dest": SIDING,
    "join": "ore",
}
ROUTE = ["up_e", "crossover.dn_to_up", "dn_w", "west_ladder.to_dn", "yard_w"]


def railroad(strategy: type[Incremental | FullRoute] = Incremental) -> Assembly:
    """`ore` in `yard_w` and `goods` in `up_e`, the invariants checked."""
    layout, _, _ = load("crossover-yard/meet")
    assembly = assemble_live(
        layout,
        stock(ore=600, goods=600),
        {
            "ore": TrainSpec("yard_w", "A-to-B"),
            "goods": TrainSpec("up_e", "B-to-A"),
        },
        strategy,
    )
    check(assembly, strategy)
    return assembly


def submit(assembly: Assembly, payload: Payload) -> None:
    press(assembly, REQUESTS, payload)


def reason(assembly: Assembly) -> str:
    [rejected] = events(assembly.trace, "request_rejected", rid="goods-1")
    return str(rejected["reason"])


def picture(assembly: Assembly) -> dict[str, Any]:
    return assembly.bus.last_values[ALLOCATION]


def test_a_join_is_admitted_and_its_route_ends_in_the_held_block() -> None:
    """`route_chosen` carries the route whole, into `yard_w`, which stays
    locked to `ore`. The request is listed with `join`."""
    assembly = railroad()
    submit(assembly, JOIN)

    [admitted] = events(assembly.trace, "request_admitted", rid="goods-1")
    assert admitted["dest"] == ["yard_w.B"]
    [chosen] = events(assembly.trace, "route_chosen", rid="goods-1")
    assert chosen["route"] == ROUTE
    assert picture(assembly)["locks"]["yard_w"] == "ore"
    [row] = picture(assembly)["requests"]
    assert row["join"] == "ore"
    assert row["route"] == chosen["route"]


def test_the_joining_train_is_held_in_the_block_before() -> None:
    """`goods` is granted its moves as far as `dn_w` and stands there: no
    move is granted into `yard_w`, the signal at `dn_w.A` shows `stop` and
    the request stays listed with its route."""
    assembly = railroad()
    submit(assembly, JOIN)
    ticks(assembly, 20)

    granted = [line["into"] for line in events(assembly.trace, "move_granted")]
    assert granted == ["dn_w"]
    assert picture(assembly)["trains"]["goods"] == "dn_w"
    assert assembly.bus.last_values[ASPECTS]["aspects"]["dn_w.A"] == "stop"
    [row] = picture(assembly)["requests"]
    assert row["id"] == "goods-1"
    assert row["route"] == ROUTE
    assert row["standing"] == 2
    [move] = events(assembly.trace, "move")
    assert move["last"] is False


@pytest.mark.parametrize(
    "changed",
    [
        {"dest": ["up_w.A", "up_w.B"]},  # a block `ore` does not stand in
        {"join": "goods"},  # the request's own train
        {"join": "ghost"},  # a train the dispatcher does not know
    ],
)
def test_a_join_that_names_no_train_standing_there_is_rejected(
    changed: Payload,
) -> None:
    assembly = railroad()
    submit(assembly, {**JOIN, **changed})

    assert reason(assembly) == "no_join"


def test_a_join_of_a_crossing_train_is_rejected() -> None:
    """`ore` comes up listed crossing, as a restart leaves it (#1326)."""
    layout, _, _ = load("crossover-yard/meet")
    assembly = assemble_live(
        layout,
        stock(ore=600, goods=600),
        retained={
            ALLOCATION: {
                "trains": {"ore": "yard_w", "goods": "up_e"},
                "crossing": {"ore": "west_ladder.to_dn"},
                "occupied": {},
                "locks": {},
                "requests": [],
            }
        },
    )
    assembly.bus.drain()
    check(assembly)
    assert picture(assembly)["trains"]["ore"] == "yard_w"
    assert picture(assembly)["crossing"] == {"ore": "west_ladder.to_dn"}
    submit(assembly, JOIN)

    assert reason(assembly) == "no_join"


def test_a_join_that_is_not_a_train_name_is_malformed() -> None:
    assembly = railroad()
    submit(assembly, {**JOIN, "join": 3})

    assert reason(assembly) == "malformed"


ORE: Payload = {"id": "ore-1", "train": "ore", "depart": "yard_w.B", "dest": ["up_e.A"]}


def test_the_train_named_waits_until_the_join_ends() -> None:
    """A request for `ore` is admitted while the join is listed, and nothing
    is published for it until a cancel ends the join."""
    assembly = railroad()
    submit(assembly, JOIN)
    submit(assembly, ORE)
    ticks(assembly, 20)

    assert events(assembly.trace, "request_admitted", rid="ore-1")
    assert not events(assembly.trace, "route_chosen", rid="ore-1")
    assert not events(assembly.trace, "grant_refused", rid="ore-1")

    press(assembly, CANCEL_WANTED, {"id": "goods-1"})

    assert events(assembly.trace, "request_cancelled", rid="goods-1")
    assert events(assembly.trace, "route_chosen", rid="ore-1")


@pytest.mark.parametrize("block", ["up_w", None])
def test_the_train_named_moved_by_hand_cancels_the_join(block: str | None) -> None:
    """`ore` placed in another block, or removed: the join is cancelled
    `no_join`, after the placement."""
    assembly = railroad()
    submit(assembly, JOIN)
    ticks(assembly, 20)
    press(assembly, PLACEMENT_WANTED, {"train": "ore", "block": block})

    [cancelled] = events(assembly.trace, "request_cancelled", rid="goods-1")
    assert cancelled["reason"] == "no_join"
    assert picture(assembly)["requests"] == []
    said = [line["event"] for line in events(assembly.trace)]
    placed = "train_placed" if block else "train_removed"
    assert said.index(placed) < said.index("request_cancelled")


def test_the_train_named_placed_in_its_own_block_leaves_the_join() -> None:
    assembly = railroad()
    submit(assembly, JOIN)
    ticks(assembly, 20)
    press(assembly, PLACEMENT_WANTED, {"train": "ore", "block": "yard_w"})

    assert not events(assembly.trace, "request_cancelled")
    [row] = picture(assembly)["requests"]
    assert row["id"] == "goods-1"


def test_a_cancel_ends_the_join_as_any_request() -> None:
    """Held in `dn_w`, the join is cancelled `revoked`. `goods` keeps
    `dn_w` and `ore` keeps `yard_w`."""
    assembly = railroad()
    submit(assembly, JOIN)
    ticks(assembly, 20)
    press(assembly, CANCEL_WANTED, {"id": "goods-1"})

    [cancelled] = events(assembly.trace, "request_cancelled", rid="goods-1")
    assert cancelled["reason"] == "revoked"
    assert picture(assembly)["requests"] == []
    assert picture(assembly)["locks"] == {"dn_w": "goods", "yard_w": "ore"}


@pytest.mark.parametrize("strategy", [Incremental, FullRoute])
def test_without_sensors_the_launch_locks_all_but_the_held_block(
    strategy: type[Incremental | FullRoute],
) -> None:
    """Every block of the route but `yard_w`, and every transit, are locked
    to `goods`, and each transit is aligned. No move is granted."""
    assembly = railroad(strategy)
    press(assembly, SETTINGS_WANTED, {"without_sensors": True})
    submit(assembly, JOIN)

    [chosen] = events(assembly.trace, "route_chosen", rid="goods-1")
    assert chosen["route"] == ROUTE
    locks = picture(assembly)["locks"]
    assert locks == {**dict.fromkeys(ROUTE[:-1], "goods"), "yard_w": "ore"}
    aligned = [
        f"{line['connection']}.{line['transit']}"
        for line in events(assembly.trace, "align")
    ]
    assert aligned == ["crossover.dn_to_up", "west_ladder.to_dn"]
    assert not events(assembly.trace, "move_granted")


def test_without_sensors_arrived_does_not_end_a_join() -> None:
    """The move into the held block is not granted, so "arrived" for the
    join is dropped: the request stays under way."""
    assembly = railroad()
    press(assembly, SETTINGS_WANTED, {"without_sensors": True})
    submit(assembly, JOIN)
    press(assembly, ARRIVAL_WANTED, {"id": "goods-1"})

    assert not events(assembly.trace, "request_completed")
    [row] = picture(assembly)["requests"]
    assert row["route"] == ROUTE
