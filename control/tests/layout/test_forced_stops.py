"""The trains stopped under a throttle, on `state/forced_stops` (#1972).

A train a throttle holds whose speed asked is not 0 is listed as `layout` stops
it: at its far sensor, at a head coming in with that sensor `occupied` already,
at a wrong report of a point, and at a changed leading end. The row goes out
before the train's `0.0`. The train stands until its throttle sends `0`, and
leaves the row where that wait ends.

The trains are the bench's (`railroad.stock`), `single` crossing from `up_w`
into `dn_e` over `12`, a reported point, unless a test says otherwise.
"""

from collections.abc import Callable

import pytest
from bus.bus import InProcessBus, Payload
from bus.clock import Clock
from bus.inventory import AUTOMATIC, MANUAL

from tc49.layout import LayoutInterface
from tc49.lib.payload import ForcedStop, forced_stops
from tests.layout.railroad import (
    FORCED_STOPS,
    NEVER_SILENT_S,
    POWER_WANTED,
    WANTED_TRACTION,
    align,
    energised,
    faces,
    gives,
    leads,
    lies,
    move,
    reads,
    removed,
    runs,
    stand,
    switches,
    takes,
    turns,
    unhurried,
)

ENTRY = "dn_e.A"
FAR = "dn_e.B"
STOPPED = ("3", 0.0)
STARTED = ("3", 0.002)
"""What the first step of a start writes."""


def entry(reason: str, at: str, train: str = "single") -> Payload:
    return {"train": train, "reason": reason, "at": at}


class Rig:
    """`single` in `up_w` with a move granted into `dn_e`, over live rails in
    `automatic`.

    `said` is every row of `state/forced_stops`, as its list of trains, and
    every traction write, as its address and speed, in the order they were
    published since the rig was built or `clear` was called."""

    def __init__(self) -> None:
        self.bus: InProcessBus
        self.app: LayoutInterface
        self.clock: Clock
        self.bus, self.app, self.clock = unhurried()
        energised(self.bus)
        stand(self.bus, "single", "up_w")
        faces(self.bus, single="up_w.A-to-B")
        align(self.bus, "crossover", "to_dn", reported=("12",))
        lies(self.bus, "12", "thrown")
        self.said: list[object] = []
        self.bus.subscribe(FORCED_STOPS, self._row)
        self.bus.subscribe(WANTED_TRACTION + "/#", self._write)
        self.bus.drain()
        self.said.clear()

    def _row(self, _topic: str, payload: Payload) -> None:
        self.said.append(payload["trains"])

    def _write(self, _topic: str, payload: Payload) -> None:
        self.said.append((payload["addr"], payload["speed"]))

    def moves(self) -> None:
        move(self.bus, "single", "crossover", "to_dn", "dn_e", last=True)

    def runs(self, seconds: float) -> None:
        runs(self.bus, self.app, self.clock, seconds)

    def clear(self) -> None:
        self.said.clear()

    def listed(self) -> object:
        """What the retained row lists."""
        return self.bus.last_values[FORCED_STOPS]["trains"]


def driven(kmh: float = 50) -> Rig:
    """`single` held and run up to `kmh` on its move, nothing said kept."""
    rig = Rig()
    takes(rig.bus, "single")
    rig.moves()
    turns(rig.bus, "single", kmh)
    rig.runs(5.0)
    rig.clear()
    return rig


# -- the four reasons --------------------------------------------------------------


def test_the_far_sensors_first_report_lists_the_train_before_its_0() -> None:
    rig = driven()
    reads(rig.bus, ENTRY, "occupied")
    assert rig.said == []

    reads(rig.bus, FAR, "occupied")

    assert rig.said == [[entry("far_sensor", "dn_e")], STOPPED]
    assert forced_stops(rig.bus.last_values[FORCED_STOPS]) == {
        "single": ForcedStop("far_sensor", "dn_e")
    }


def test_a_train_taken_after_the_far_sensors_first_report_is_listed_at_the_arrival() -> (
    None
):
    """`layout` drove the train at the first report, which wrote it nothing, so
    the arrival stops it."""
    rig = Rig()
    rig.moves()
    rig.runs(5.0)
    reads(rig.bus, ENTRY, "occupied")
    rig.runs(1.0)
    reads(rig.bus, FAR, "occupied")
    takes(rig.bus, "single")
    turns(rig.bus, "single", 50)
    rig.clear()

    rig.runs(1.0)

    assert rig.said[-2:] == [[entry("far_sensor", "dn_e")], STOPPED]


def test_a_head_coming_in_with_the_far_sensor_occupied_lists_the_train() -> None:
    rig = driven()
    reads(rig.bus, FAR, "occupied")
    assert rig.said == []

    reads(rig.bus, ENTRY, "occupied")

    assert rig.said == [[entry("occupied", "dn_e")], STOPPED]


def test_a_wrong_point_report_lists_the_train_with_the_points_address() -> None:
    rig = driven()

    lies(rig.bus, "12", "closed")

    assert rig.said == [[entry("point", "12")], STOPPED]


def test_a_changed_leading_end_lists_the_train_with_the_block_it_stands_in() -> None:
    """No move was granted, so the train stands in `up_w`."""
    rig = Rig()
    takes(rig.bus, "single")
    turns(rig.bus, "single", 50)
    rig.runs(5.0)
    rig.clear()

    leads(rig.bus, {"single": "up_w.B-to-A"}, {"single": "rear"})

    assert rig.said == [[entry("turned", "up_w")], STOPPED]


def test_a_braked_train_with_the_slider_up_is_listed_at_its_far_sensor() -> None:
    """The speed asked is the slider's (#1913)."""
    rig = driven()
    reads(rig.bus, ENTRY, "occupied")
    turns(rig.bus, "single", 50, braking=True)
    rig.clear()

    reads(rig.bus, FAR, "occupied")

    assert rig.said == [[entry("far_sensor", "dn_e")], STOPPED]


def test_a_wrong_point_report_holds_the_train_until_its_throttle_sends_0() -> None:
    """Each nonzero frame writes `0.0` and leaves the train listed. The frame
    after the `0` drives it, over the point too, and the same report again
    stops nothing."""
    rig = driven()
    lies(rig.bus, "12", "closed")
    rig.clear()

    turns(rig.bus, "single", 50)
    turns(rig.bus, "single", -50)
    assert rig.said == [STOPPED, STOPPED]
    assert rig.listed() == [entry("point", "12")]

    turns(rig.bus, "single", 0)
    turns(rig.bus, "single", 50)
    assert rig.said[2:] == [[], STARTED]
    rig.runs(5.0)
    rig.clear()

    lies(rig.bus, "12", "closed")
    rig.runs(1.0)
    assert rig.said == []


# -- not listed ----------------------------------------------------------------------


def far(rig: Rig) -> None:
    """The train at its far sensor."""
    reads(rig.bus, ENTRY, "occupied")
    reads(rig.bus, FAR, "occupied")


def blocked(rig: Rig) -> None:
    """The train's head in with its far sensor `occupied` already."""
    reads(rig.bus, FAR, "occupied")
    reads(rig.bus, ENTRY, "occupied")


def wrong_point(rig: Rig) -> None:
    lies(rig.bus, "12", "closed")


def turned(rig: Rig) -> None:
    """The train's leading end changed."""
    leads(rig.bus, {"single": "dn_e.B-to-A"}, {"single": "rear"})


CAUSES = [far, blocked, wrong_point, turned]


@pytest.mark.parametrize("cause", CAUSES)
@pytest.mark.parametrize("coasted", [1.0, 15.0], ids=["slowing", "standing"])
def test_a_train_whose_lever_is_at_0_is_not_listed(
    cause: Callable[[Rig], None], coasted: float
) -> None:
    """Slowing to the `0` or standing at it."""
    rig = driven()
    turns(rig.bus, "single", 0)
    rig.runs(coasted)
    rig.clear()

    cause(rig)
    rig.runs(1.0)

    assert all(isinstance(said, tuple) for said in rig.said)
    assert rig.listed() == []


def taken_over() -> Rig:
    """`single` taken while `layout` drives it on its move."""
    rig = Rig()
    rig.moves()
    rig.runs(5.0)
    takes(rig.bus, "single")
    rig.clear()
    return rig


def taken_again() -> Rig:
    """`single` run up by its throttle, released and taken again, running on
    throughout."""
    rig = driven()
    gives(rig.bus, "single")
    takes(rig.bus, "single")
    rig.clear()
    return rig


@pytest.mark.parametrize("cause", [far, blocked, wrong_point])
@pytest.mark.parametrize("taken", [taken_over, taken_again])
def test_a_train_whose_throttle_has_sent_no_speed_since_the_take_is_not_listed(
    cause: Callable[[Rig], None], taken: Callable[[], Rig]
) -> None:
    """The panel's slider is at 0. The train is stopped, and the first lever
    frame drives it."""
    rig = taken()

    cause(rig)
    assert rig.said[-1] == STOPPED
    rig.clear()
    turns(rig.bus, "single", 50)

    assert rig.said == [STARTED]
    assert rig.listed() == []


@pytest.mark.parametrize("taken", [taken_over, taken_again])
def test_a_train_turned_before_its_throttle_has_sent_a_speed_is_not_listed(
    taken: Callable[[], Rig],
) -> None:
    """Stopped too, and the first lever frame drives it, signed with the
    leading end held then."""
    rig = taken()

    turned(rig)
    turns(rig.bus, "single", 50)

    addr, speed = STARTED
    assert rig.said == [STOPPED, (addr, -speed)]
    assert rig.listed() == []


@pytest.mark.parametrize(
    ("cause", "stop"),
    [
        (far, entry("far_sensor", "dn_e")),
        (blocked, entry("occupied", "dn_e")),
        (wrong_point, entry("point", "12")),
    ],
)
@pytest.mark.parametrize("taken", [taken_over, taken_again])
def test_a_train_whose_throttle_has_sent_a_speed_since_the_take_is_listed(
    cause: Callable[[Rig], None], stop: Payload, taken: Callable[[], Rig]
) -> None:
    rig = taken()
    turns(rig.bus, "single", 50)

    cause(rig)

    assert rig.said[-2:] == [[stop], STOPPED]


@pytest.mark.parametrize("cause", [None, *CAUSES])
def test_a_refused_reversal_is_not_listed(cause: Callable[[Rig], None] | None) -> None:
    """Nor where another cause comes after it, a changed leading end, which
    puts the train in the wait, among them."""
    rig = driven()

    turns(rig.bus, "single", -50)
    if cause is not None:
        cause(rig)
    rig.runs(1.0)

    assert rig.said[0] == STOPPED
    assert set(map(str, rig.said)) == {str(STOPPED)}
    assert rig.listed() == []


def test_a_refused_reversal_then_a_changed_leading_end_waits_unlisted() -> None:
    rig = driven()
    turns(rig.bus, "single", -50)
    turned(rig)
    rig.clear()

    turns(rig.bus, "single", -50)
    turns(rig.bus, "single", 0)
    turns(rig.bus, "single", -50)

    assert rig.said == [STOPPED, STARTED]


@pytest.mark.parametrize("cause", CAUSES)
@pytest.mark.parametrize("driving", [AUTOMATIC, MANUAL])
def test_a_train_no_throttle_holds_is_not_listed(
    cause: Callable[[Rig], None], driving: str
) -> None:
    """One `layout` drives in `automatic`, and one nobody drives in
    `manual`."""
    rig = Rig()
    switches(rig.bus, driving)
    rig.moves()
    rig.runs(5.0)
    rig.clear()

    cause(rig)
    rig.runs(1.0)

    assert all(isinstance(said, tuple) for said in rig.said)
    assert rig.listed() == []


# -- what takes a train off ------------------------------------------------------------


def zero(rig: Rig) -> None:
    turns(rig.bus, "single", 0)


def zero_at_once(rig: Rig) -> None:
    turns(rig.bus, "single", 0, at_once=True)


def release(rig: Rig) -> None:
    gives(rig.bus, "single")


def release_and_take(rig: Rig) -> None:
    gives(rig.bus, "single")
    takes(rig.bus, "single")


def take_of_another(rig: Rig) -> None:
    """The throttle takes a second train, which releases the first
    (ADR-0089)."""
    takes(rig.bus, "topped")


def silence(rig: Rig) -> None:
    rig.clock.advance(rig.clock.now + 2 * NEVER_SILENT_S)
    rig.app.settle()
    rig.bus.drain()


def placement(rig: Rig) -> None:
    stand(rig.bus, "single", "up_w")


def removal(rig: Rig) -> None:
    removed(rig.bus, "single")


def power_off(rig: Rig) -> None:
    rig.bus.publish(POWER_WANTED, {"power": "off"})
    rig.bus.drain()


@pytest.mark.parametrize(
    "ends",
    [
        zero,
        zero_at_once,
        release,
        release_and_take,
        take_of_another,
        silence,
        placement,
        removal,
        power_off,
    ],
)
def test_the_end_of_the_wait_takes_the_train_off(ends: Callable[[Rig], None]) -> None:
    """Published once, in the turn the wait ends."""
    rig = driven()
    far(rig)
    assert rig.listed() == [entry("far_sensor", "dn_e")]
    rig.clear()

    ends(rig)

    assert [said for said in rig.said if isinstance(said, list)] == [[]]


def test_the_arrival_leaves_the_train_listed() -> None:
    """The wait for a `0` carries on past it (#1421)."""
    rig = driven()
    far(rig)
    rig.clear()

    rig.runs(1.0)

    assert rig.said == []
    assert rig.listed() == [entry("far_sensor", "dn_e")]


# -- more than one ---------------------------------------------------------------------


def test_a_second_cause_leaves_the_first_reason() -> None:
    """The second stop is written as ever, and no row."""
    rig = driven()
    wrong_point(rig)
    rig.clear()

    far(rig)
    turned(rig)

    assert rig.said == [STOPPED]
    assert rig.listed() == [entry("point", "12")]


def test_two_trains_are_sorted_and_leave_one_at_a_time() -> None:
    """`topped` is held by a second throttle, and stopped first."""
    rig = driven()
    stand(rig.bus, "topped", "up_e")
    facing = {"single": "dn_e.A-to-B", "topped": "up_e.A-to-B"}
    leads(rig.bus, facing, {"single": "head", "topped": "head"})
    takes(rig.bus, "topped", "t-2")
    turns(rig.bus, "topped", 50, "t-2")
    rig.clear()

    leads(rig.bus, facing, {"single": "head", "topped": "rear"})
    assert rig.listed() == [entry("turned", "up_e", "topped")]
    far(rig)
    assert rig.listed() == [
        entry("far_sensor", "dn_e"),
        entry("turned", "up_e", "topped"),
    ]

    turns(rig.bus, "single", 0)
    assert rig.listed() == [entry("turned", "up_e", "topped")]
    turns(rig.bus, "topped", 0, "t-2")
    assert rig.listed() == []
