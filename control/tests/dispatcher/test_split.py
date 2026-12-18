"""A person marks a standing train "Split" (#2127).

`tc49/dispatch/split_wanted` sets or clears the mark. The dispatcher keeps it
with the train in the block it stands in, lists the marked trains on
`state/allocation` as `split`, and clears the mark wherever the train gives
that block up.
"""

from typing import Any

import pytest
from bus.bus import Payload
from bus.inventory import OFF

from tc49.bench.runner import Assembly, assemble_live
from tc49.dispatcher import FullRoute
from tc49.lib.scenario import TrainSpec
from tests.harness import events, load, power, press, stock, ticks

SPLIT_WANTED = "tc49/dispatch/split_wanted"
PLACEMENT_WANTED = "tc49/dispatch/placement_wanted"
REQUEST_WANTED = "tc49/schedule/request_wanted"

STOCK = stock(freight_1=1100, leviathan=2000, shunter=600)


def standing() -> dict[str, TrainSpec]:
    return {
        "freight_1": TrainSpec("yard_w", "A-to-B"),
        "leviathan": TrainSpec("dn_e", "B-to-A"),
    }


@pytest.fixture
def off() -> Assembly:
    layout, _roster, _ = load("crossover-yard/meet")
    assembly = assemble_live(layout, STOCK, standing())
    press(assembly, *power(OFF))
    return assembly


def on() -> Assembly:
    layout, _roster, _ = load("crossover-yard/meet")
    return assemble_live(layout, STOCK, standing(), FullRoute)


def mark(assembly: Assembly, train: str, split: object = True) -> None:
    press(assembly, SPLIT_WANTED, {"train": train, "split": split})


def picture(assembly: Assembly) -> dict[str, Any]:
    return events(assembly.trace, "allocation")[-1]


def rows(assembly: Assembly) -> int:
    return len(events(assembly.trace, "allocation"))


def test_a_mark_set_on_a_standing_train_is_listed_and_cleared(off: Assembly) -> None:
    assert picture(off)["split"] == []

    mark(off, "freight_1")
    assert picture(off)["split"] == ["freight_1"]

    mark(off, "leviathan")
    assert picture(off)["split"] == ["freight_1", "leviathan"]

    mark(off, "freight_1", False)
    assert picture(off)["split"] == ["leviathan"]


def test_setting_a_set_mark_or_clearing_a_clear_one_changes_nothing(
    off: Assembly,
) -> None:
    mark(off, "freight_1", False)
    mark(off, "freight_1")
    before = rows(off)

    mark(off, "freight_1")

    assert rows(off) == before
    assert picture(off)["split"] == ["freight_1"]


def test_a_train_with_a_waiting_request_is_marked(off: Assembly) -> None:
    press(off, REQUEST_WANTED, {"train": "freight_1", "dest": ["yard_e.A"]})
    assert picture(off)["requests"], "the request is not waiting"

    mark(off, "freight_1")

    assert picture(off)["split"] == ["freight_1"]


def test_a_train_with_a_started_request_and_no_move_granted_is_marked() -> None:
    assembly = on()
    press(assembly, REQUEST_WANTED, {"train": "freight_1", "dest": ["yard_e.A"]})
    press(assembly, *power(OFF))
    ticks(assembly, 8)
    [request] = picture(assembly)["requests"]
    assert "route" in request, "the request has not started"
    assert picture(assembly)["crossing"] == {}, "a move is outstanding"

    mark(assembly, "freight_1")

    assert picture(assembly)["split"] == ["freight_1"]


@pytest.mark.parametrize(
    "payload",
    [
        {"train": "freight_1", "split": "yes"},
        {"train": "freight_1"},
        {"train": "ghost", "split": True},
        {"train": "shunter", "split": True},  # off the layout
        "freight_1",
    ],
    ids=["not-a-boolean", "no-split", "unknown", "off-the-layout", "no-object"],
)
def test_a_mark_the_dispatcher_cannot_take_changes_no_row(
    off: Assembly, payload: Payload
) -> None:
    before = rows(off)

    press(off, SPLIT_WANTED, payload)

    assert rows(off) == before


def test_a_train_with_a_move_outstanding_is_not_marked() -> None:
    assembly = on()
    press(assembly, REQUEST_WANTED, {"train": "freight_1", "dest": ["yard_e.A"]})
    press(assembly, *power(OFF))
    assert picture(assembly)["crossing"]["freight_1"], "no move is outstanding"
    before = rows(assembly)

    mark(assembly, "freight_1")

    assert rows(assembly) == before


def test_a_marked_train_placed_in_another_block_loses_the_mark(
    off: Assembly,
) -> None:
    mark(off, "freight_1")

    press(off, PLACEMENT_WANTED, {"train": "freight_1", "block": "up_w"})

    assert picture(off)["split"] == []
    assert picture(off)["locks"] == {"dn_e": "leviathan", "up_w": "freight_1"}


def test_a_marked_train_placed_in_its_own_block_keeps_the_mark(
    off: Assembly,
) -> None:
    mark(off, "freight_1")

    press(off, PLACEMENT_WANTED, {"train": "freight_1", "block": "yard_w"})

    assert events(off.trace, "train_placed")
    assert picture(off)["split"] == ["freight_1"]


def test_a_marked_train_removed_loses_the_mark(off: Assembly) -> None:
    mark(off, "freight_1")

    press(off, PLACEMENT_WANTED, {"train": "freight_1", "block": None})

    assert picture(off)["split"] == []
    assert picture(off)["locks"] == {"dn_e": "leviathan"}


def test_a_marked_train_loses_the_mark_when_its_block_is_released_behind_it() -> None:
    assembly = on()
    mark(assembly, "freight_1")
    press(assembly, REQUEST_WANTED, {"train": "freight_1", "dest": ["yard_e.A"]})
    assert picture(assembly)["split"] == ["freight_1"], "lost at the grant"

    ticks(assembly, 12)

    released = [
        line
        for line in events(assembly.trace, "lock_released")
        if line["train"] == "freight_1" and "yard_w" in line["resources"]
    ]
    assert released, "yard_w was never released"
    assert "yard_w" not in picture(assembly)["locks"]
    assert picture(assembly)["split"] == []


def test_turning_a_marked_train_or_its_leading_end_keeps_the_mark(
    off: Assembly,
) -> None:
    mark(off, "freight_1")

    press(off, "tc49/schedule/reversal_wanted", {"train": "freight_1"})
    press(off, "tc49/schedule/leading_end_wanted", {"train": "freight_1"})

    assert picture(off)["split"] == ["freight_1"]
