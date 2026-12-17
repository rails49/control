"""A route that holds a block or a transit more than once (#2097).

The route is built by hand on `reversing-loops`: no request can ask for one
yet. `t` leaves A1 and runs once round the loop A1, CE1, C2, CW and on into
CE1, so the route comes to A1, to CE1 and to the transit `OUT` twice.
"""

from collections.abc import Sequence

from bus.inventory import ON

from tc49.dispatcher import Incremental
from tc49.dispatcher.dispatch import State, aspect_of
from tc49.dispatcher.locking import Move, Refused
from tc49.dispatcher.table import (
    Active,
    Route,
    Table,
    granting,
    locked_ahead,
)
from tests.harness import load

OUT = "j1.A1_A__CE1_B"
UP = "j5.C2_A__CE1_A"
DOWN = "j4.C2_B__CW_B"
BACK = "j1.A1_B__CW_A"

LOOP = Route(("A1", "CE1", "C2", "CW", "A1", "CE1"), (OUT, UP, DOWN, BACK, OUT))


def standing(at: int, occupying: Sequence[str], ahead: Sequence[str] = ()) -> State:
    """`t` on `LOOP`, standing at position `at` of it with no move, occupying
    `occupying` tail to head and holding `ahead` beyond. The power is on and
    every transit set. No sensor has reported."""
    layout, _, _ = load("reversing-loops/positions")
    return State(
        layout,
        {"t": 250},
        Table(
            layout,
            dict.fromkeys([*occupying, *ahead], "t"),
            {"t": LOOP.blocks[at]},
            {"t": Active("t-1", LOOP, at, None)},
            occupied={"t": list(occupying)},
        ),
        power=ON,
        set=frozenset(LOOP.transits),
    )


def grant(state: State) -> Move | Refused:
    return Incremental(state.layout, 2).grant("t", state)


def test_a_block_is_granted_a_second_time_once_it_is_released() -> None:
    """`t` stands in CW with its tail still in A1. The move into A1 is
    refused `held`, naming A1 and no holder. With the tail out of A1 it is
    granted."""
    tail_in = standing(3, ["A1", OUT, "CE1", UP, "C2", DOWN, "CW"])

    assert grant(tail_in) == Refused("held", [{"resource": "A1", "holder": ""}])

    tail_out = standing(3, ["C2", DOWN, "CW"])

    assert grant(tail_out) == Move("CW", BACK, "A1", [BACK, "A1"], [OUT, "CE1"])


def test_a_transit_is_granted_a_second_time_once_it_is_released() -> None:
    """`t` stands in A1 the second time with its tail still on `OUT`. The
    move over `OUT` is refused `held`, naming `OUT` and no holder. With the
    tail off `OUT` and out of CE1 it is granted."""
    tail_on = standing(4, [OUT, "CE1", UP, "C2", DOWN, "CW", BACK, "A1"])

    assert grant(tail_on) == Refused("held", [{"resource": OUT, "holder": ""}])

    tail_off = standing(4, ["CW", BACK, "A1"])

    assert grant(tail_off) == Move("A1", OUT, "CE1", [OUT, "CE1"], [])


def test_a_block_held_from_the_first_time_is_not_locked_ahead() -> None:
    """`t` stands in C2 with its tail still in A1, the second block ahead.
    The move into CW locks nothing beyond CW, and is granted at `caution`."""
    state = standing(2, ["A1", OUT, "CE1", UP, "C2"])

    move = grant(state)

    assert move == Move("C2", DOWN, "CW", [DOWN, "CW"], [])
    assert isinstance(move, Move)
    table, _ = granting(state.table, "t", move)
    assert BACK not in table.locks
    depth = locked_ahead(table, "t", LOOP, 2, frozenset(LOOP.transits))
    assert aspect_of(depth) == "caution"
