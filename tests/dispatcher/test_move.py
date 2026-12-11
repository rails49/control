"""`tc49/layout/move`: the dispatcher publishes it right after each grant at
`caution` or `clear` (#1664).

It carries the grant's train and block, and the grant's qualified transit
split into `connection` and `transit`. No speed: `layout` works that out
itself (#1659). A grant at `stop` gets no `move`.

Driven at the bus on `crossover-yard/meet`, the trace read back.
"""

from typing import Any

from tc49.bench.runner import Assembly, assemble_live
from tc49.lib.scenario import TrainSpec
from tests.harness import events, load, press, settled

REQUEST_WANTED = "tc49/schedule/request_wanted"
MOVE_WITHDRAWN = "tc49/layout/move_withdrawn"

STOOD = {
    "freight_1": TrainSpec("yard_w", "A-to-B"),
    "express_2": TrainSpec("up_e", "B-to-A"),
}


def running_on() -> Assembly:
    """`freight_1` run from `yard_w` into `dn_w` and granted its move on into
    `dn_e`."""
    layout, roster, _ = load("crossover-yard/meet")
    assembly = assemble_live(layout, roster, STOOD)
    for sensor in ("dn_w.B", "dn_e.A", "dn_e.B"):
        press(assembly, *settled(sensor, False))
    press(assembly, REQUEST_WANTED, {"train": "freight_1", "dest": ["yard_e.A"]})
    press(assembly, *settled("dn_w.A"))
    return assembly


def grants_and_moves(assembly: Assembly) -> list[dict[str, Any]]:
    """Each `move_granted` and `move` in trace order, without the stamps."""
    return [
        {key: value for key, value in line.items() if key not in ("time", "at")}
        for line in events(assembly.trace)
        if line["event"] in ("move_granted", "move")
    ]


def moved(grant: dict[str, Any]) -> dict[str, Any]:
    """The `move` a grant is owed, from the grant alone."""
    connection, _, transit = grant["transit"].partition(".")
    return {
        "event": "move",
        "train": grant["train"],
        "connection": connection,
        "transit": transit,
        "into": grant["into"],
    }


def test_each_grant_is_followed_by_its_move() -> None:
    """Two grants, each at `caution` or `clear`, each followed at once by one
    `move` with the four fields and no other."""
    lines = grants_and_moves(running_on())

    assert [line["event"] for line in lines] == [
        "move_granted",
        "move",
        "move_granted",
        "move",
    ]
    assert lines[1] == {
        "event": "move",
        "train": "freight_1",
        "connection": "west_ladder",
        "transit": "to_dn",
        "into": "dn_w",
    }
    for grant, move in zip(lines[::2], lines[1::2], strict=True):
        assert grant["aspect"] in ("caution", "clear")
        assert move == moved(grant)


def test_a_move_granted_again_after_move_withdrawn_gets_another_move() -> None:
    """`layout` takes the move into `dn_e` back. When the sensor reads clear
    the move is granted again, and a second `move` follows it."""
    assembly = running_on()
    press(assembly, *settled("dn_e.A"))
    press(
        assembly,
        MOVE_WITHDRAWN,
        {"train": "freight_1", "transit": "crossover.dn_straight", "into": "dn_e"},
    )
    press(assembly, *settled("dn_e.A", False))

    lines = grants_and_moves(assembly)

    assert [line["event"] for line in lines] == ["move_granted", "move"] * 3
    assert lines[-1] == lines[3] == moved(lines[-2])
    assert lines[-1]["into"] == "dn_e"
