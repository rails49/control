""" "Joined": `layout` reads the roster again and drives the joined train with
every locomotive on its new list (#2136, docs/layout/README.md, *Joined*).

`single`, one locomotive at address 3, stands in `up_w` with its nose to
`up_w.B`, held by a throttle in `manual`. The roster read again gives it a
second locomotive at address 11, coupled `reverse`, and drops `freight_1`,
the train joined. The events reach `layout` in the dispatcher's order:
`train_removed` for `freight_1`, `train_joined`, `train_placed` for `single`.
"""

from collections.abc import Callable

from bus.bus import InProcessBus
from bus.clock import Clock
from bus.inventory import MANUAL

from tc49.layout import LayoutInterface
from tc49.lib.roster import REVERSE, Colour, Coupled, Roster, Train
from tests.layout.railroad import (
    NEVER_SILENT_S,
    commanded,
    energised,
    faces,
    loco,
    removed,
    runs,
    speeds,
    stand,
    takes,
    turns,
    wired,
)

JOINED = "tc49/dispatch/train_joined"

READ_AGAIN = Roster(
    "bench",
    {
        "single": Train(
            (Coupled(loco("3")), Coupled(loco("11"), REVERSE)), colour=Colour.ORANGE
        ),
    },
)


def rig(
    reread: Callable[[], Roster | None],
) -> tuple[InProcessBus, LayoutInterface, Clock]:
    """`single` and `freight_1` standing, `single` held and facing `up_w.B`."""
    bus, app, clock = wired(
        driving=MANUAL,
        reread=reread,
        sensor_silence_s=NEVER_SILENT_S,
        throttle_silence_s=NEVER_SILENT_S,
    )
    energised(bus)
    stand(bus, "single", "up_w")
    stand(bus, "freight_1", "up_e")
    faces(bus, single="up_w.A-to-B")
    takes(bus, "single")
    return bus, app, clock


def joins(bus: InProcessBus) -> None:
    """The dispatcher's events at "joined", in its order."""
    removed(bus, "freight_1")
    bus.publish(JOINED, {"train": "single", "joined": "freight_1", "block": "up_w"})
    bus.drain()
    stand(bus, "single", "up_w")


def test_after_joined_a_lever_writes_to_both_locomotives() -> None:
    """Each by its own orientation: the `reverse` one is told the other sign."""
    bus, app, clock = rig(lambda: READ_AGAIN)
    joins(bus)
    written = commanded(bus)
    turns(bus, "single", 100)
    runs(bus, app, clock, 10.0)

    assert speeds(written)[-2:] == [("3", 0.4), ("11", -0.4)]


def test_before_joined_a_lever_writes_to_the_first_locomotive_only() -> None:
    bus, app, clock = rig(lambda: READ_AGAIN)
    written = commanded(bus)
    turns(bus, "single", 100)
    runs(bus, app, clock, 10.0)

    assert speeds(written)[-1:] == [("3", 0.4)]
    assert {addr for addr, _speed in speeds(written)} == {"3"}


def test_a_store_that_does_not_answer_leaves_the_train_it_had() -> None:
    bus, app, clock = rig(lambda: None)
    joins(bus)
    written = commanded(bus)
    turns(bus, "single", 100)
    runs(bus, app, clock, 10.0)

    assert speeds(written)[-1:] == [("3", 0.4)]
    assert {addr for addr, _speed in speeds(written)} == {"3"}


def test_joined_reads_the_roster_once_and_nothing_else_does() -> None:
    """`single` and `freight_1` are trains `layout` has, so their placements,
    the take and the removal read nothing."""
    asked: list[None] = []

    def reread() -> Roster | None:
        asked.append(None)
        return READ_AGAIN

    bus, _app, _clock = rig(reread)
    removed(bus, "freight_1")
    assert asked == []

    bus.publish(JOINED, {"train": "single", "joined": "freight_1", "block": "up_w"})
    bus.drain()
    stand(bus, "single", "up_w")

    assert len(asked) == 1
