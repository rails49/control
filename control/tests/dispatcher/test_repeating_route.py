"""A route that holds a block or a transit more than once (#2097).

The route is built by hand on `reversing-loops`: no request can ask for one
yet. `t` leaves A1 and runs once round the loop A1, CE1, C2, CW and on into
CE1, so the route comes to A1, to CE1 and to the transit `OUT` twice.
"""

from collections.abc import Sequence
from dataclasses import replace

from bus.inventory import ON

from tc49.dispatcher import Incremental
from tc49.dispatcher.dispatch import State, aspect_of, aspects
from tc49.dispatcher.locking import Move, Refused
from tc49.dispatcher.table import (
    Active,
    Disputed,
    Following,
    MoveEnded,
    Released,
    Route,
    Table,
    granting,
    locked_ahead,
    reading,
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


def test_a_block_held_from_the_first_time_adds_nothing_to_the_depth() -> None:
    """`t` stands in A1 the second time, still holding CE1 and `OUT` from the
    first: nothing is locked ahead, and the signal out of A1 shows `stop`.
    Holding them ahead instead, it shows `caution`."""
    behind = standing(4, [OUT, "CE1", UP, "C2", DOWN, "CW", BACK, "A1"])

    assert locked_ahead(behind.table, "t", LOOP, 4, behind.set) == 0
    assert aspects(behind, frozenset())["A1.A"] == "stop"

    ahead = standing(4, ["CW", BACK, "A1"], ahead=[OUT, "CE1"])

    assert locked_ahead(ahead.table, "t", LOOP, 4, ahead.set) == 1
    assert aspects(ahead, frozenset())["A1.A"] == "caution"


def test_the_tail_leaving_a_block_the_first_time_releases_it() -> None:
    """`t` is in C2, its tail still on `OUT` and in CE1, and holds CW ahead.
    The route comes to CE1 again over `OUT`. With the whole train in C2,
    CE1 and what lies behind it are released, and CW is not."""
    move = Move("CE1", UP, "C2", [], [])
    state = standing(2, [OUT, "CE1", UP, "C2"], ahead=[DOWN, "CW"])
    table = replace(
        state.table,
        readings={"C2.A": True},
        following={
            "t": [
                Following(move, "CE1.A", "C2.A", "C2.B", exit_read=True, head_in=True)
            ]
        },
    )

    new, effects = reading(table, "C2.A", False)

    assert effects == [
        Disputed(frozenset()),
        Released("t", (OUT, "CE1", UP)),
        MoveEnded("t"),
    ]
    assert new.occupied["t"] == ["C2"]
    assert set(new.locks) == {"C2", DOWN, "CW"}
