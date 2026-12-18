"""A request that names a train to join (#2132), and its last move (#2134).

A request may carry `join`, the train it is to join, with `dest` the ends of
the one block that train stands in. The dispatcher admits it where that train
stands there with no move outstanding and is not crossing, and routes the
joining train as far as the block before. Once the move that brought it there
has ended, the move into the held block is granted at `caution`, and a person
drives it: nothing is released behind the train and it does not count as
moving until a placement or a removal ends the request.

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
from tc49.dispatcher.locking import state_view
from tc49.dispatcher.safety import safe
from tc49.lib.scenario import TrainSpec
from tests.harness import (
    POWER,
    POWER_WANTED,
    events,
    load,
    press,
    settled,
    stock,
    ticks,
)
from tests.invariants import check

REQUESTS = "tc49/dispatch/request_submitted"
ALLOCATION = "tc49/dispatch/state/allocation"
PLACEMENT_WANTED = "tc49/dispatch/placement_wanted"
SETTINGS_WANTED = "tc49/layout/settings_wanted"
CANCEL_WANTED = "tc49/dispatch/cancel_wanted"
ARRIVAL_WANTED = "tc49/dispatch/arrival_wanted"
ASPECTS = "tc49/dispatch/state/aspects"
MOVING = "tc49/dispatch/state/moving"
DISPUTED = "tc49/dispatch/state/disputed"
UNKNOWN_SENSORS = "tc49/layout/state/unknown_sensors"

SIDING = ["yard_w.A", "yard_w.B"]
JOIN: Payload = {
    "id": "goods-1",
    "train": "goods",
    "depart": "up_e.A",
    "dest": SIDING,
    "join": "ore",
}
ROUTE = ["up_e", "crossover.dn_to_up", "dn_w", "west_ladder.to_dn", "yard_w"]
LAST = "west_ladder.to_dn"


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


def granted(assembly: Assembly) -> list[str]:
    return [line["into"] for line in events(assembly.trace, "move_granted")]


def aspect(assembly: Assembly, end: str) -> str:
    return assembly.bus.last_values[ASPECTS]["aspects"][end]


def unknown(*sensors: str) -> Payload:
    """`state/unknown_sensors` listing `sensors`."""
    return {
        "sensors": [
            {"sensor": sensor, "reason": "no report for 10 s", "reported": True}
            for sensor in sensors
        ]
    }


def joining() -> Assembly:
    """`goods` on its join's last move: in `dn_w`, granted into `yard_w`."""
    assembly = railroad()
    submit(assembly, JOIN)
    ticks(assembly, 20)
    assert granted(assembly) == ["dn_w", "yard_w"]
    return assembly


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
    assert "join_granted" not in row


@pytest.mark.parametrize("turns", [0, 2])
def test_no_move_is_granted_into_the_held_block_while_the_move_before_runs(
    turns: int,
) -> None:
    """Its move into `dn_w` outstanding, then its head in `dn_w` and its tail
    on the crossover: the signal at `dn_w.A` shows `stop` and `goods` is
    granted nothing more. Its move into `dn_w` is not its last."""
    assembly = railroad()
    submit(assembly, JOIN)
    ticks(assembly, turns)

    assert granted(assembly) == ["dn_w"]
    assert aspect(assembly, "dn_w.A") == "stop"
    [move] = events(assembly.trace, "move")
    assert move["last"] is False
    [row] = picture(assembly)["requests"]
    assert "join_granted" not in row


def test_the_last_move_is_granted_into_the_held_block_at_caution() -> None:
    """Once the move into `dn_w` has ended, the last transit is locked to
    `goods` and aligned, and once it is on `state/set` the move into `yard_w`
    is granted at `caution`, `move` following with `join` and `last`.
    `yard_w` stays locked to `ore`."""
    assembly = joining()

    said = [
        (line["event"], line.get("into") or line.get("transits") or line.get("addr"))
        for line in events(assembly.trace)
        if line["event"] in ("settled/sensor", "set", "move_granted")
    ]
    assert said.index(("settled/sensor", "dn_w.B")) < said.index(
        ("set", ["crossover.dn_to_up", LAST])
    )
    assert said.index(("set", ["crossover.dn_to_up", LAST])) < said.index(
        ("move_granted", "yard_w")
    )
    last = events(assembly.trace, "move_granted")[-1]
    assert (last["id"], last["transit"], last["aspect"]) == ("goods-1", LAST, "caution")
    move = events(assembly.trace, "move")[-1]
    assert move == {
        **move,
        "train": "goods",
        "connection": "west_ladder",
        "transit": "to_dn",
        "into": "yard_w",
        "last": True,
        "join": True,
    }
    assert events(assembly.trace, "align")[-1]["transit"] == "to_dn"
    assert picture(assembly)["locks"] == {
        "dn_w": "goods",
        LAST: "goods",
        "yard_w": "ore",
    }
    assert aspect(assembly, "dn_w.A") == "caution"


def test_the_row_after_the_grant_keeps_the_train_in_the_block_before() -> None:
    """The request is listed with `join_granted`, `goods` in `dn_w` and on
    the last transit."""
    assembly = joining()

    [row] = picture(assembly)["requests"]
    assert row["join_granted"] is True
    assert row["route"] == ROUTE
    assert row["standing"] == 2
    assert picture(assembly)["trains"]["goods"] == "dn_w"
    assert picture(assembly)["crossing"] == {"goods": LAST}
    assert picture(assembly)["occupied"]["goods"] == ["dn_w", LAST]


def test_the_check_is_safe_with_the_last_move_granted() -> None:
    assembly = joining()

    assert safe(*state_view(assembly.dispatcher.state))


def test_a_held_block_out_of_use_gets_no_grant() -> None:
    """A sensor of `yard_w` not reporting: `goods` stands in `dn_w` at
    `stop`. Reporting again, the move is granted."""
    assembly = railroad()
    press(assembly, UNKNOWN_SENSORS, unknown("yard_w.A"))
    submit(assembly, JOIN)
    ticks(assembly, 20)

    assert granted(assembly) == ["dn_w"]
    assert aspect(assembly, "dn_w.A") == "stop"

    press(assembly, UNKNOWN_SENSORS, unknown())

    assert granted(assembly) == ["dn_w", "yard_w"]


def test_no_last_move_is_granted_without_power() -> None:
    """The power is stated `off` while `goods` waits on a sensor of `yard_w`
    that does not report: the sensor returning grants nothing until the
    power is `on` again."""
    assembly = railroad()
    press(assembly, UNKNOWN_SENSORS, unknown("yard_w.A"))
    submit(assembly, JOIN)
    ticks(assembly, 20)
    press(assembly, POWER, {"power": "off"})
    press(assembly, UNKNOWN_SENSORS, unknown())

    assert granted(assembly) == ["dn_w"]

    press(assembly, POWER, {"power": "on"})

    assert granted(assembly) == ["dn_w", "yard_w"]


def ore_driven_in() -> Assembly:
    """`ore` driven into `yard_w` from `up_w`, its tail seen in, and
    `goods` in `up_e`."""
    layout, _, _ = load("crossover-yard/meet")
    assembly = assemble_live(
        layout,
        stock(ore=600, goods=600),
        {
            "ore": TrainSpec("up_w", "B-to-A"),
            "goods": TrainSpec("up_e", "B-to-A"),
        },
    )
    check(assembly)
    submit(
        assembly, {"id": "ore-1", "train": "ore", "depart": "up_w.A", "dest": SIDING}
    )
    ticks(assembly, 20)
    assert events(assembly.trace, "request_completed", rid="ore-1")
    return assembly


def test_a_disputed_held_block_gets_no_grant() -> None:
    """`yard_w.B` reads occupied behind `ore`, which no train explains:
    `goods` stands in `dn_w` at `stop`. Once it reads clear, the move is
    granted."""
    assembly = ore_driven_in()
    press(assembly, *settled("yard_w.B"))
    assert assembly.bus.last_values[DISPUTED]["blocks"] == ["yard_w"]
    submit(assembly, JOIN)
    ticks(assembly, 20)

    assert granted(assembly) == ["yard_w", "dn_w"]
    assert aspect(assembly, "dn_w.A") == "stop"

    press(assembly, *settled("yard_w.B", False))

    assert granted(assembly) == ["yard_w", "dn_w", "yard_w"]


@pytest.mark.parametrize(
    "readings",
    [
        [("yard_w.B", True), ("yard_w.A", True), ("yard_w.B", False)],
        [("yard_w.A", True), ("yard_w.B", True), ("yard_w.A", False)],
        [("yard_w.B", True), ("yard_w.B", False), ("yard_w.A", True)],
        [("yard_w.A", True), ("yard_w.A", False), ("yard_w.B", True)],
    ],
)
def test_after_the_grant_readings_in_the_held_block_release_and_dispute_nothing(
    readings: list[tuple[str, bool]],
) -> None:
    """`goods` coupling: whatever `yard_w`'s sensors read, and `dn_w.A`
    clearing behind it, nothing is released and nothing disputed. `goods`
    stays in `dn_w` and on the last transit."""
    assembly = ore_driven_in()
    submit(assembly, JOIN)
    ticks(assembly, 20)
    assert granted(assembly)[-1] == "yard_w"
    released = len(events(assembly.trace, "lock_released"))

    for sensor, occupied in [*readings, ("dn_w.A", True), ("dn_w.A", False)]:
        press(assembly, *settled(sensor, occupied))

    assert len(events(assembly.trace, "lock_released")) == released
    assert assembly.bus.last_values[DISPUTED]["blocks"] == []
    assert picture(assembly)["trains"]["goods"] == "dn_w"
    assert picture(assembly)["crossing"] == {"goods": LAST}


def test_after_the_grant_nothing_is_moving_and_a_drain_ends() -> None:
    assembly = joining()

    assert assembly.bus.last_values[MOVING]["moving"] is False

    press(assembly, POWER_WANTED, {"power": "draining"})

    assert assembly.bus.last_values[POWER]["power"] == "off"


def test_after_the_grant_a_cancel_is_dropped() -> None:
    assembly = joining()
    before = picture(assembly)

    press(assembly, CANCEL_WANTED, {"id": "goods-1"})

    assert not events(assembly.trace, "request_cancelled")
    assert picture(assembly) == before


def test_after_the_grant_a_placement_in_the_block_before_ends_the_join() -> None:
    """The request ends `displaced`, and the last transit is released."""
    assembly = joining()

    press(assembly, PLACEMENT_WANTED, {"train": "goods", "block": "dn_w"})

    [cancelled] = events(assembly.trace, "request_cancelled", rid="goods-1")
    assert cancelled["reason"] == "displaced"
    assert LAST in events(assembly.trace, "lock_released")[-1]["resources"]
    assert picture(assembly)["locks"] == {"dn_w": "goods", "yard_w": "ore"}
    assert picture(assembly)["crossing"] == {}
    assert picture(assembly)["requests"] == []
    assert aspect(assembly, "dn_w.A") == "stop"


def test_after_the_grant_a_restart_revokes_the_join() -> None:
    """The restarted dispatcher cancels the request `revoked` and comes up
    with `goods` in `dn_w`, crossing the last transit."""
    kept = picture(joining())
    layout, _, _ = load("crossover-yard/meet")
    assembly = assemble_live(
        layout, stock(ore=600, goods=600), retained={ALLOCATION: kept}
    )
    assembly.bus.drain()
    check(assembly)

    [cancelled] = events(assembly.trace, "request_cancelled", rid="goods-1")
    assert cancelled["reason"] == "revoked"
    assert picture(assembly)["trains"] == {"goods": "dn_w", "ore": "yard_w"}
    assert picture(assembly)["crossing"] == {"goods": LAST}
    assert picture(assembly)["requests"] == []


def test_a_train_standing_in_the_block_before_is_granted_the_last_move() -> None:
    """`goods` already in `dn_w`, leaving by `dn_w.A`: the route is `dn_w`
    and the last transit into `yard_w`, and the last move is granted."""
    layout, _, _ = load("crossover-yard/meet")
    assembly = assemble_live(
        layout,
        stock(ore=600, goods=600),
        {
            "ore": TrainSpec("yard_w", "A-to-B"),
            "goods": TrainSpec("dn_w", "B-to-A"),
        },
    )
    check(assembly)
    submit(assembly, {**JOIN, "depart": "dn_w.A"})
    ticks(assembly, 5)

    [chosen] = events(assembly.trace, "route_chosen", rid="goods-1")
    assert chosen["route"] == ["dn_w", LAST, "yard_w"]
    assert granted(assembly) == ["yard_w"]
    [row] = picture(assembly)["requests"]
    assert (row["standing"], row["join_granted"]) == (0, True)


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
    is published for it until a placement of `goods` ends the join."""
    assembly = railroad()
    submit(assembly, JOIN)
    submit(assembly, ORE)
    ticks(assembly, 20)

    assert events(assembly.trace, "request_admitted", rid="ore-1")
    assert not events(assembly.trace, "route_chosen", rid="ore-1")
    assert not events(assembly.trace, "grant_refused", rid="ore-1")

    press(assembly, PLACEMENT_WANTED, {"train": "goods", "block": "dn_w"})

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


def test_a_cancel_before_the_grant_ends_the_join_as_any_request() -> None:
    """Asked with the head of `goods` in `dn_w`, the cancel ends the join
    `revoked` as its move ends, and no move into `yard_w` is granted.
    `goods` keeps `dn_w` and `ore` keeps `yard_w`."""
    assembly = railroad()
    submit(assembly, JOIN)
    ticks(assembly, 2)
    press(assembly, CANCEL_WANTED, {"id": "goods-1"})
    ticks(assembly, 20)

    [cancelled] = events(assembly.trace, "request_cancelled", rid="goods-1")
    assert cancelled["reason"] == "revoked"
    assert picture(assembly)["requests"] == []
    assert picture(assembly)["locks"] == {"dn_w": "goods", "yard_w": "ore"}
    assert granted(assembly) == ["dn_w"]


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
