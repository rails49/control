"""A train with no further grant stops at its block's far sensor, with every app
that has a say in it on one bus (#1169).

`layout`, the scheduler, the dispatcher and the driver on a line of four blocks,
in `automatic`, with `tc49.lib.invariants` held throughout. The sensors are told
what the steel would make them read. What this measures is the case that was
stranded when the first sensor stopped the train: with its tail still on the
last exit sensor as its head reached the next block's entry, the train stopped
and its move never ended.

The stop is on the far sensor's first `occupied` report, the arrival when that
reading has stood for the confirm time, and a `clear` that stands for the clear
hold gives the train its speed back (rails49/.github#88).

A speed is reached under momentum, in steps (`test_momentum.py`,
rails49/.github#90): a test here lets the steps pass (`steps`) and reads the
speed reached. The far sensor's stop is at once on this line, no end of it
giving a stopping distance, bar the tests at the foot, which give one and
read the braking over it.
"""

from itertools import pairwise

import pytest

from tc49.bench.runner import DEFAULT_K, NONCE
from tc49.dispatcher import Dispatcher, Incremental
from tc49.driver import Driver
from tc49.layout import LayoutInterface
from tc49.lib.bus import InProcessBus, Payload
from tc49.lib.clock import Clock
from tc49.lib.inventory import AUTOMATIC
from tc49.lib.layout import Layout
from tc49.lib.roster import FORWARD, Colour, Coupled, Roster, Train
from tc49.scheduler import Scheduler
from tests.invariants import checked
from tests.layout.railroad import (
    MOVING,
    POWER_WANTED,
    SETTINGS_WANTED,
    alive,
    commanded,
    energised,
    gives,
    heard,
    levels,
    loco,
    reads,
    runs,
    settle,
    speeds,
    switches,
    takes,
    turns,
)

BLOCKS = ("a", "b", "c", "d")
TRAIN = "freight"
REQUEST_COMPLETED = "tc49/dispatch/request_completed"
MOVE_GRANTED = "tc49/dispatch/move_granted"


def line(stopping: dict[str, dict[str, int]] | None = None) -> Layout:
    """The line, with the stopping distances `stopping` gives, block to end to
    mm: none unless a test asks for one, so a far sensor stops a train at
    once."""
    return Layout.from_document(
        {
            "layout": "line",
            "blocks": {
                block: {"length": 1000, "stopping": (stopping or {}).get(block, {})}
                for block in BLOCKS
            },
            "connections": {
                "ab": {"transits": {"t": ["a.B", "b.A"]}},
                "bc": {"transits": {"t": ["b.B", "c.A"]}},
                "cd": {"transits": {"t": ["c.B", "d.A"]}},
            },
        }
    )


class Railroad:
    """Every app on one bus, `freight` standing in `a` nose to `a.B`, with its
    whole length at that end and the railroad live and in `automatic`. Its
    one locomotive is coupled `orientation`, `forward` unless given."""

    def __init__(
        self,
        stopping: dict[str, dict[str, int]] | None = None,
        orientation: str = FORWARD,
    ) -> None:
        layout = line(stopping)
        engine = Coupled(loco("3"), orientation)
        roster = Roster("line", {TRAIN: Train((engine,), colour=Colour.ORANGE)})
        self.clock = Clock()
        self.bus = InProcessBus(self.clock)
        stood = {TRAIN: "a"}
        self.app = LayoutInterface(
            self.bus, layout, roster, self.clock, position=stood, sensor_silence_s=60.0
        )
        Scheduler(self.bus, layout, {TRAIN: "a.A-to-B"}, nonce=NONCE)
        Dispatcher(self.bus, layout, roster, stood, Incremental(layout, DEFAULT_K))
        Driver(self.bus)
        checked(self.bus, layout, roster)
        switches(self.bus, AUTOMATIC)
        self.bus.publish(POWER_WANTED, {"power": "on"})
        energised(self.bus)
        for block in BLOCKS:
            reads(self.bus, f"{block}.A", "clear")
            reads(self.bus, f"{block}.B", "occupied" if block == "a" else "clear")
        self.settle()
        self.granted = heard(self.bus, MOVE_GRANTED)
        self.completed = heard(self.bus, REQUEST_COMPLETED)
        self.written: list[tuple[str, Payload]] = commanded(self.bus)
        self.bus.drain()
        self.written.clear()

    def settle(self) -> None:
        settle(self.bus, self.app, self.clock)

    def read(self, end: str, level: str = "occupied") -> None:
        reads(self.bus, end, level)
        self.settle()

    def requests(self, dest: str) -> None:
        self.bus.publish(
            "tc49/schedule/request_wanted", {"train": TRAIN, "dest": [dest]}
        )
        self.bus.drain()

    def stops(self) -> int:
        """How many times the train has been written `0.0`."""
        return sum(speed == 0.0 for _addr, speed in speeds(self.written))

    def moving(self) -> bool:
        return bool(self.bus.last_values[MOVING]["moving"])


def test_a_train_with_its_tail_on_the_exit_sensor_runs_on_to_its_far_sensor() -> None:
    railroad = Railroad()
    railroad.requests("b.A")
    assert railroad.written, "the train was given no speed"
    assert railroad.stops() == 0

    # The head reaches the next block's entry with the tail on the last exit
    # sensor: both blocks read occupied, and the train runs on.
    railroad.read("b.A")
    assert railroad.stops() == 0
    assert railroad.completed == []

    # The tail clears, and the tail clears the entry sensor behind it.
    railroad.read("a.B", "clear")
    assert railroad.stops() == 0
    railroad.read("b.A", "clear")
    assert railroad.stops() == 0

    # The far sensor stops it, standing at its signal.
    railroad.read("b.B")
    assert speeds(railroad.written)[-1] == ("3", 0.0)
    assert railroad.stops() == 1
    assert len(railroad.completed) == 1
    assert railroad.moving() is False


def test_a_train_with_its_next_move_granted_before_the_far_sensor_runs_through() -> (
    None
):
    railroad = Railroad()
    railroad.requests("c.A")

    railroad.read("b.A")
    railroad.read("a.B", "clear")
    # Its first move ended on those two, so its second is granted with the
    # train between the sensors of `b`.
    assert [payload["into"] for _topic, payload in railroad.granted] == ["b", "c"]
    railroad.read("b.A", "clear")
    railroad.read("b.B")
    assert railroad.stops() == 0

    railroad.read("c.A")
    assert railroad.stops() == 0
    railroad.read("b.B", "clear")
    assert railroad.stops() == 0
    railroad.read("c.A", "clear")
    assert railroad.stops() == 0

    railroad.read("c.B")
    assert speeds(railroad.written)[-1] == ("3", 0.0)
    assert railroad.stops() == 1
    assert len(railroad.completed) == 1
    assert railroad.moving() is False


def test_a_held_train_with_its_next_move_granted_runs_through_on_the_lever() -> None:
    """A person drives the train through `b` on the move into `c`. The far
    sensor of `b` owes no stop, and the far sensor of `c` stops the train."""
    railroad = Railroad()
    railroad.requests("c.A")
    takes(railroad.bus, TRAIN)
    turns(railroad.bus, TRAIN, 50)

    railroad.read("b.A")
    railroad.read("a.B", "clear")
    assert [payload["into"] for _topic, payload in railroad.granted] == ["b", "c"]
    railroad.read("b.A", "clear")
    railroad.read("b.B")
    assert railroad.stops() == 0

    railroad.read("c.A")
    railroad.read("b.B", "clear")
    railroad.read("c.A", "clear")
    assert railroad.stops() == 0

    railroad.read("c.B")
    assert speeds(railroad.written)[-1] == ("3", 0.0)
    assert railroad.stops() == 1
    assert len(railroad.completed) == 1
    assert railroad.moving() is False


# -- the stop on the far sensor's first report (rails49/.github#88) -----------

GRANTED = 0.12
"""What the dispatcher grants on this line writes once reached: the train's
far signal shows `stop`, so its move is at `caution`, 30 km/h by default, over
the 250 km/h assumed at full (rails49/.github#90)."""
FIRST_STEP = 0.002
"""What the first step of a start writes, in the turn the speed is given: 0.5
km/h."""
TO_GRANTED_S = 3.0
"""How long the grant's speed takes to reach from rest, at 10 km/h per
second."""


def passes(railroad: Railroad, seconds: float) -> None:
    settle(railroad.bus, railroad.app, railroad.clock, after=seconds)


def steps(railroad: Railroad, seconds: float) -> None:
    """Time passing as the loop makes it pass, a tenth of a second at a time,
    while a speed is reached under momentum."""
    runs(railroad.bus, railroad.app, railroad.clock, seconds)


def running_into_b(stopping: dict[str, dict[str, int]] | None = None) -> Railroad:
    """The train granted into `b` and running at its grant's speed, its head
    in the block and its tail still on the entry sensor, so only the far
    sensor ends its move. The steps up to that speed are taken out of
    `written`, which reads the speed reached and what follows."""
    railroad = Railroad(stopping)
    railroad.requests("b.A")
    railroad.read("b.A")
    railroad.read("a.B", "clear")
    steps(railroad, TO_GRANTED_S)
    del railroad.written[:-1]
    assert speeds(railroad.written) == [("3", GRANTED)]
    assert railroad.moving() is True
    return railroad


def test_the_far_sensors_first_occupied_report_stops_the_train_in_that_turn() -> None:
    railroad = running_into_b()

    reads(railroad.bus, "b.B", "occupied")

    assert speeds(railroad.written) == [("3", GRANTED), ("3", 0.0)]
    assert railroad.completed == []
    assert railroad.moving() is True


def test_the_move_ends_at_the_confirm_time_with_no_second_stop() -> None:
    railroad = running_into_b()
    settled = levels(railroad.bus)

    reads(railroad.bus, "b.B", "occupied")
    passes(railroad, 0.25)
    assert railroad.completed == []
    assert railroad.moving() is True
    assert settled == []

    passes(railroad, 0.05)
    assert settled == [("b.B", "occupied")]
    assert len(railroad.completed) == 1
    assert railroad.moving() is False
    assert speeds(railroad.written) == [("3", GRANTED), ("3", 0.0)]


def test_a_clear_that_stands_for_the_clear_hold_gives_the_speed_back() -> None:
    railroad = running_into_b()
    reads(railroad.bus, "b.B", "occupied")
    passes(railroad, 0.2)

    # The first `clear` report gives nothing, and neither does most of the
    # clear hold.
    reads(railroad.bus, "b.B", "clear")
    assert railroad.stops() == 1
    passes(railroad, 0.95)
    assert speeds(railroad.written) == [("3", GRANTED), ("3", 0.0)]

    passes(railroad, 0.05)
    assert speeds(railroad.written) == [("3", GRANTED), ("3", 0.0), ("3", FIRST_STEP)]
    steps(railroad, TO_GRANTED_S)
    assert speeds(railroad.written)[-1] == ("3", GRANTED)


def test_an_occupied_report_inside_the_clear_hold_starts_both_counts_again() -> None:
    railroad = running_into_b()
    reads(railroad.bus, "b.B", "occupied")
    passes(railroad, 0.2)
    reads(railroad.bus, "b.B", "clear")
    passes(railroad, 0.9)

    # The clear hold starts again: 0.9 s of the first `clear` count for nothing.
    reads(railroad.bus, "b.B", "occupied")
    passes(railroad, 0.2)
    reads(railroad.bus, "b.B", "clear")
    passes(railroad, 0.95)
    assert speeds(railroad.written) == [("3", GRANTED), ("3", 0.0)]
    assert railroad.completed == []

    # And so does the confirm time: 0.2 s of the first `occupied` count and
    # 0.25 s of the third do not add up to an arrival.
    reads(railroad.bus, "b.B", "occupied")
    passes(railroad, 0.25)
    assert railroad.completed == []
    passes(railroad, 0.05)
    assert len(railroad.completed) == 1
    assert speeds(railroad.written) == [("3", GRANTED), ("3", 0.0)]


def test_unknown_after_the_first_report_changes_neither_the_stop_nor_the_count() -> (
    None
):
    railroad = running_into_b()
    reads(railroad.bus, "b.B", "occupied")
    passes(railroad, 0.1)

    reads(railroad.bus, "b.B", "unknown", "a test")
    passes(railroad, 0.15)
    assert speeds(railroad.written) == [("3", GRANTED), ("3", 0.0)]
    assert railroad.completed == []

    # The count ran on from the first report: 0.3 s after it, not after the
    # `unknown`.
    passes(railroad, 0.05)
    assert len(railroad.completed) == 1
    assert speeds(railroad.written) == [("3", GRANTED), ("3", 0.0)]


def test_unknown_inside_the_clear_hold_does_not_start_it_again() -> None:
    railroad = running_into_b()
    reads(railroad.bus, "b.B", "occupied")
    passes(railroad, 0.1)
    reads(railroad.bus, "b.B", "clear")
    passes(railroad, 0.5)

    reads(railroad.bus, "b.B", "unknown", "a test")
    passes(railroad, 0.45)
    assert railroad.stops() == 1

    passes(railroad, 0.05)
    assert speeds(railroad.written) == [("3", GRANTED), ("3", 0.0), ("3", FIRST_STEP)]
    steps(railroad, TO_GRANTED_S)
    assert speeds(railroad.written)[-1] == ("3", GRANTED)


def test_the_speed_given_back_is_at_caution_where_the_drop_is_due() -> None:
    """The entry sensor has reported, so the head is in and the far signal
    shows `stop`: a `caution` a person lowers while the train stands is what
    it is given."""
    railroad = running_into_b()
    reads(railroad.bus, "b.B", "occupied")
    railroad.bus.publish(SETTINGS_WANTED, {"speeds": {"caution": 20}})
    railroad.bus.drain()

    reads(railroad.bus, "b.B", "clear")
    railroad.settle()
    steps(railroad, TO_GRANTED_S)

    assert speeds(railroad.written)[:2] == [("3", GRANTED), ("3", 0.0)]
    assert max(speeds(railroad.written)[2:]) == ("3", 0.08)
    assert speeds(railroad.written)[-1] == ("3", 0.08)


def test_the_speed_given_back_is_the_grants_where_no_drop_is_due() -> None:
    """No report from the entry sensor, so the head does not count as in for
    the drop. The entry sensor is unknown, so the far sensor's report counts
    (#1492)."""
    railroad = Railroad()
    railroad.requests("b.A")
    steps(railroad, TO_GRANTED_S)
    assert speeds(railroad.written)[-1] == ("3", GRANTED)
    reads(railroad.bus, "b.A", "unknown", "a test")
    railroad.settle()
    reads(railroad.bus, "b.B", "occupied")
    assert speeds(railroad.written)[-1] == ("3", 0.0)
    railroad.bus.publish(SETTINGS_WANTED, {"speeds": {"caution": 20}})
    railroad.bus.drain()

    reads(railroad.bus, "b.B", "clear")
    railroad.settle()
    steps(railroad, TO_GRANTED_S)

    assert speeds(railroad.written)[-1] == ("3", GRANTED)
    assert railroad.stops() == 1


def test_an_occupied_that_did_not_stand_publishes_no_row_and_ends_no_move() -> None:
    railroad = running_into_b()
    settled = levels(railroad.bus)

    reads(railroad.bus, "b.B", "occupied")
    passes(railroad, 0.25)
    reads(railroad.bus, "b.B", "clear")
    railroad.settle()
    steps(railroad, TO_GRANTED_S)

    assert settled == []
    assert railroad.completed == []
    assert railroad.moving() is True

    # The move is still outstanding: the far sensor ends it later.
    railroad.read("b.B")
    assert settled == [("b.B", "occupied")]
    assert len(railroad.completed) == 1
    assert railroad.moving() is False
    assert speeds(railroad.written)[-2:] == [("3", GRANTED), ("3", 0.0)]


def test_a_train_standing_from_the_start_stands_through_a_take_and_a_release() -> None:
    """The far sensor's `occupied` count runs as the move is acted on, so the
    train is given no speed. Released by a throttle, it is this app's again
    and still stands."""
    railroad = Railroad()
    reads(railroad.bus, "b.B", "occupied")
    railroad.requests("b.A")
    assert speeds(railroad.written) == []

    takes(railroad.bus, TRAIN)
    gives(railroad.bus, TRAIN)
    assert speeds(railroad.written) == []

    reads(railroad.bus, "b.B", "clear")
    railroad.settle()
    assert speeds(railroad.written) == [("3", FIRST_STEP)]
    steps(railroad, TO_GRANTED_S)
    assert speeds(railroad.written)[-1] == ("3", GRANTED)


def driven_to_50(railroad: Railroad) -> int:
    """The person's lever at 50 km/h, and the train run up to it, the
    throttle saying it is there on the way. How many speeds were written by
    then, the last of them the 50."""
    alive(railroad.bus)
    turns(railroad.bus, TRAIN, 50)
    steps(railroad, 4.0)
    alive(railroad.bus)
    steps(railroad, 1.0)
    alive(railroad.bus)
    assert speeds(railroad.written)[-1] == ("3", 0.2)
    return len(railroad.written)


def test_a_train_a_throttle_holds_is_stopped_on_the_first_report_and_waits_for_0() -> (
    None
):
    """A person drives the train into `b`. The far sensor's first `occupied`
    report stops it, and it stands until the lever is back at `0`. That
    reading does not stand, and nothing is given back: the person drives on.
    The next one stands, and the move ends at the confirm time."""
    railroad = Railroad()
    railroad.requests("b.A")
    takes(railroad.bus, TRAIN)
    ran = driven_to_50(railroad)
    railroad.read("b.A")
    railroad.read("a.B", "clear")
    assert len(railroad.written) == ran

    reads(railroad.bus, "b.B", "occupied")
    turns(railroad.bus, TRAIN, 50)
    assert speeds(railroad.written)[ran:] == [("3", 0.0), ("3", 0.0)]

    passes(railroad, 0.2)
    reads(railroad.bus, "b.B", "clear")
    passes(railroad, 1.0)
    assert railroad.stops() == 2
    assert railroad.completed == []
    assert railroad.moving() is True

    # The `0` finds the train standing and writes nothing.
    turns(railroad.bus, TRAIN, 0.0)
    assert len(railroad.written) == ran + 2
    ran = driven_to_50(railroad)
    reads(railroad.bus, "b.B", "occupied")
    assert speeds(railroad.written)[ran:] == [("3", 0.0)]

    passes(railroad, 0.3)
    assert len(railroad.completed) == 1
    assert railroad.moving() is False
    assert railroad.stops() == 3


def test_a_held_train_the_person_drove_on_is_stopped_once_at_its_far_sensor() -> None:
    """The person returns the lever to `0` and drives on inside the confirm
    time. A repeat `occupied` report in the same count stops nothing, and
    neither does the arrival: the one stop was on the first report, and the
    train waits for no further `0`."""
    railroad = Railroad()
    railroad.requests("b.A")
    takes(railroad.bus, TRAIN)
    ran = driven_to_50(railroad)
    railroad.read("b.A")
    railroad.read("a.B", "clear")

    # The stop, a `0` that finds the train standing and writes nothing, and
    # the first step of the speed the person drives on at.
    reads(railroad.bus, "b.B", "occupied")
    turns(railroad.bus, TRAIN, 0.0)
    turns(railroad.bus, TRAIN, 50)
    assert speeds(railroad.written)[ran:] == [("3", 0.0), ("3", FIRST_STEP)]

    passes(railroad, 0.1)
    reads(railroad.bus, "b.B", "occupied")
    turns(railroad.bus, TRAIN, 62.5)
    assert railroad.stops() == 1

    passes(railroad, 0.2)
    assert len(railroad.completed) == 1
    assert railroad.moving() is False
    alive(railroad.bus)
    steps(railroad, 4.0)
    alive(railroad.bus)
    steps(railroad, 2.5)
    assert speeds(railroad.written)[-1] == ("3", 0.25)
    turns(railroad.bus, TRAIN, 50)
    steps(railroad, 1.0)
    assert speeds(railroad.written)[-1] == ("3", 0.2)
    assert railroad.stops() == 1


def test_a_move_back_out_granted_while_the_train_stands_is_acted_on_at_once() -> None:
    railroad = running_into_b()
    railroad.read("b.A", "clear")
    assert len(railroad.completed) == 1
    reads(railroad.bus, "b.B", "occupied")
    assert speeds(railroad.written) == [("3", GRANTED), ("3", 0.0)]

    railroad.bus.publish("tc49/schedule/reversal_wanted", {"train": TRAIN})
    railroad.bus.drain()
    railroad.requests("a.B")

    # The scheduler turned its facing and its leading end, so the way back is
    # nose-first led by the rear: the reverse speed (#1515).
    assert railroad.app.position[TRAIN] == "a"
    assert speeds(railroad.written) == [("3", GRANTED), ("3", 0.0), ("3", -FIRST_STEP)]
    # The far sensor it stood for stops nothing more.
    passes(railroad, 0.3)
    steps(railroad, TO_GRANTED_S)
    assert speeds(railroad.written)[-1] == ("3", -GRANTED)
    assert railroad.stops() == 1


def test_a_released_train_sent_on_towards_a_far_sensor_already_reporting_stops() -> (
    None
):
    """A person drove the train into `b` and let it go running, so it keeps
    their speed. Its next move is acted on while `c.B`, the far sensor of that
    move, has an `occupied` count running: it is stopped at once and stands."""
    railroad = Railroad()
    railroad.requests("c.A")
    takes(railroad.bus, TRAIN)
    turns(railroad.bus, TRAIN, 50)
    gives(railroad.bus, TRAIN)
    steps(railroad, 5.0)
    assert speeds(railroad.written)[-1] == ("3", 0.2)
    ran = len(railroad.written)

    # Its head in `b` is what grants the move into `c`.
    reads(railroad.bus, "b.A", "occupied")
    passes(railroad, 0.2)
    reads(railroad.bus, "c.B", "occupied")
    assert [payload["into"] for _topic, payload in railroad.granted] == ["b"]
    passes(railroad, 0.1)
    assert [payload["into"] for _topic, payload in railroad.granted] == ["b", "c"]
    assert speeds(railroad.written)[ran:] == [("3", 0.0)]

    reads(railroad.bus, "c.B", "clear")
    railroad.settle()
    assert speeds(railroad.written)[ran + 1 :] == [("3", FIRST_STEP)]
    steps(railroad, TO_GRANTED_S)
    assert speeds(railroad.written)[-1] == ("3", GRANTED)


def test_a_move_back_out_held_before_the_train_stood_waits_for_the_arrival() -> None:
    """It was received while the train ran, so it is held for the arrival. The
    far sensor's `occupied` does not stand, the train is given its speed back
    and runs on, and the held move goes at the arrival."""
    railroad = running_into_b()
    railroad.read("b.A", "clear")
    railroad.bus.publish("tc49/schedule/reversal_wanted", {"train": TRAIN})
    railroad.bus.drain()
    railroad.requests("a.B")
    assert railroad.app.position[TRAIN] == "b"

    reads(railroad.bus, "b.B", "occupied")
    passes(railroad, 0.2)
    reads(railroad.bus, "b.B", "clear")
    railroad.settle()
    assert railroad.app.position[TRAIN] == "b"
    assert speeds(railroad.written) == [("3", GRANTED), ("3", 0.0), ("3", FIRST_STEP)]
    steps(railroad, TO_GRANTED_S)
    assert speeds(railroad.written)[-1] == ("3", GRANTED)
    ran = len(railroad.written)

    # The way back is led by the rear: the reverse speed (#1515).
    railroad.read("b.B")
    assert railroad.app.position[TRAIN] == "a"
    assert speeds(railroad.written)[ran:] == [("3", 0.0), ("3", -FIRST_STEP)]
    steps(railroad, TO_GRANTED_S)
    assert speeds(railroad.written)[-1] == ("3", -GRANTED)


# -- the braking over the far end's stopping distance (rails49/.github#90) -----

B_100 = {"b": {"B": 100}}
"""`b.B`, the end a train entering `b` from `a` leaves by, gives 100 mm."""
BRAKING_STEP = 0.003125
"""What each braking step takes off the speed written, from 30 km/h in N over
100 mm: the train runs at 52.08 mm/s, so the braking lasts 2 × 100 ÷ 52.08 =
3.84 s, at 7.81 km/h per second, 0.78 km/h a step, over the 250 km/h assumed
at full."""
BRAKING_STEPS = 38
"""How many steps follow the first, a tenth of a second apart: the last, at
3.8 s, writes `0.0`."""
ROUNDED = 2e-6
"""What two speeds written, each rounded to six places, may put a difference
out by."""


def falls(written: list[tuple[str, float]]) -> list[float]:
    """What each speed written took off the one before."""
    return [before - after for (_, before), (_, after) in pairwise(written)]


def test_the_far_sensors_first_occupied_report_starts_a_braking_in_that_turn() -> None:
    railroad = running_into_b(B_100)

    reads(railroad.bus, "b.B", "occupied")

    # Half a step in the turn of the report.
    assert falls(speeds(railroad.written)) == [
        pytest.approx(BRAKING_STEP / 2, abs=ROUNDED)
    ]
    assert railroad.stops() == 0

    steps(railroad, 3.7)
    written = speeds(railroad.written)
    assert railroad.stops() == 0
    assert len(written) == 1 + BRAKING_STEPS
    assert falls(written)[1:] == [pytest.approx(BRAKING_STEP, abs=ROUNDED)] * 37

    # The step at 3.8 s, within one step of 3.84 s, and nothing after it.
    steps(railroad, 0.1)
    assert speeds(railroad.written)[-1] == ("3", 0.0)
    steps(railroad, 1.0)
    assert len(railroad.written) == 2 + BRAKING_STEPS
    assert railroad.stops() == 1


def test_with_no_stopping_distance_the_far_sensor_stops_the_train_in_that_turn() -> (
    None
):
    """`b.A` gives one and `b.B`, the end this train leaves by, gives none."""
    railroad = running_into_b({"b": {"A": 100}})

    reads(railroad.bus, "b.B", "occupied")

    assert speeds(railroad.written) == [("3", GRANTED), ("3", 0.0)]


def test_the_move_ends_at_the_confirm_time_and_the_braking_goes_on() -> None:
    railroad = running_into_b(B_100)
    settled = levels(railroad.bus)
    reads(railroad.bus, "b.B", "occupied")

    passes(railroad, 0.25)
    assert railroad.completed == []
    assert railroad.moving() is True
    assert settled == []

    passes(railroad, 0.05)
    assert settled == [("b.B", "occupied")]
    assert len(railroad.completed) == 1
    assert railroad.moving() is False
    assert railroad.stops() == 0

    # The braking goes on as it was, and its end is the train's one `0.0`.
    steps(railroad, 5.0)
    written = speeds(railroad.written)
    assert len(written) == 2 + BRAKING_STEPS
    assert falls(written)[1:-1] == [pytest.approx(BRAKING_STEP, abs=ROUNDED)] * 37
    assert written[-1] == ("3", 0.0)
    assert railroad.stops() == 1


def test_a_clear_that_stands_during_the_braking_gives_the_speed_back() -> None:
    """From the speed the train has: the step after the clear hold ends goes
    up, at 10 km/h per second, with no `0.0` between."""
    railroad = running_into_b(B_100)
    reads(railroad.bus, "b.B", "occupied")
    steps(railroad, 0.2)
    reads(railroad.bus, "b.B", "clear")
    steps(railroad, 0.9)
    braked = len(railroad.written)
    assert falls(speeds(railroad.written))[1:] == [
        pytest.approx(BRAKING_STEP, abs=ROUNDED)
    ] * (braked - 2)

    steps(railroad, 0.6)
    written = speeds(railroad.written)
    lowest = written.index(min(written))
    # The clear hold is 1 s: the last braking step is the one 1.0 s or 1.1 s
    # after the `clear` report, the train then at about 20 km/h.
    assert lowest in (13, 14)
    assert written[lowest] == ("3", pytest.approx(0.08, abs=0.005))
    assert falls(written)[lowest:] == [pytest.approx(-0.004, abs=ROUNDED)] * (
        len(written) - 1 - lowest
    )

    steps(railroad, 1.0)
    assert speeds(railroad.written)[-1] == ("3", GRANTED)
    assert railroad.stops() == 0
    assert railroad.completed == []


def test_a_further_occupied_report_brakes_again_over_the_full_distance() -> None:
    """After a `clear` that stood, the train is on its way back up to its
    grant's speed when the far sensor reports again. It brakes from the speed
    it has then, over the whole 100 mm: for 2 × 100 mm ÷ that speed in mm/s."""
    railroad = running_into_b(B_100)
    reads(railroad.bus, "b.B", "occupied")
    steps(railroad, 0.2)
    reads(railroad.bus, "b.B", "clear")
    steps(railroad, 1.5)
    ran = len(railroad.written)
    fraction = speeds(railroad.written)[-1][1]
    assert 0.08 < fraction < GRANTED
    mm_per_s = fraction * 250 * 1_000_000 / 3600 / 160

    reads(railroad.bus, "b.B", "occupied")
    steps(railroad, 6.0)

    again = speeds(railroad.written)[ran:]
    assert again[-1] == ("3", 0.0)
    assert railroad.stops() == 1
    assert (len(again) - 1) * 0.1 == pytest.approx(2 * 100 / mm_per_s, abs=0.1)
    assert all(fall > 0.0 for fall in falls(again))
    assert len(railroad.completed) == 1


def held_and_braking() -> tuple[Railroad, int]:
    """A person drives the train into `b` at 30 km/h, and the far sensor's
    first `occupied` report has started its braking over 100 mm. Beside it,
    how many speeds were written by then, the first braking step the last."""
    railroad = Railroad(B_100)
    railroad.requests("b.A")
    takes(railroad.bus, TRAIN)
    turns(railroad.bus, TRAIN, 30)
    steps(railroad, TO_GRANTED_S)
    alive(railroad.bus)
    assert speeds(railroad.written)[-1] == ("3", GRANTED)
    railroad.read("b.A")
    railroad.read("a.B", "clear")
    alive(railroad.bus)
    ran = len(railroad.written)

    reads(railroad.bus, "b.B", "occupied")
    assert falls(speeds(railroad.written)[ran - 1 :]) == [
        pytest.approx(BRAKING_STEP / 2, abs=ROUNDED)
    ]
    return railroad, ran


def test_a_held_train_brakes_and_then_stands_until_its_throttle_sends_0() -> None:
    railroad, ran = held_and_braking()

    # A lever frame during the braking writes nothing, either way.
    turns(railroad.bus, TRAIN, 30)
    turns(railroad.bus, TRAIN, 45)
    turns(railroad.bus, TRAIN, -10)
    assert len(railroad.written) == ran + 1
    steps(railroad, 3.7)
    turns(railroad.bus, TRAIN, 30)
    alive(railroad.bus)
    written = speeds(railroad.written)[ran - 1 :]
    assert len(written) == 2 + 37
    assert falls(written)[1:] == [pytest.approx(BRAKING_STEP, abs=ROUNDED)] * 37
    assert railroad.stops() == 0

    steps(railroad, 0.1)
    assert speeds(railroad.written)[-1] == ("3", 0.0)
    assert railroad.stops() == 1
    assert len(railroad.completed) == 1

    # After it the train stands until the `0`: each nonzero frame writes `0.0`.
    turns(railroad.bus, TRAIN, 30)
    turns(railroad.bus, TRAIN, -10)
    assert speeds(railroad.written)[-2:] == [("3", 0.0), ("3", 0.0)]
    assert railroad.stops() == 3
    turns(railroad.bus, TRAIN, 0.0)
    turns(railroad.bus, TRAIN, 30)
    assert speeds(railroad.written)[-1] == ("3", FIRST_STEP)
    assert railroad.stops() == 3


def test_a_0_sent_during_the_braking_ends_the_wait_and_stops_the_train_sooner() -> None:
    """The braking falls at 7.81 km/h per second. A second into it the lever
    goes to `0`, and from the next step the speed falls at the lever's 15
    km/h per second, 0.006 a step: the `0.0` comes 1.5 s after the frame and
    not 2.8 s after it."""
    railroad, ran = held_and_braking()

    steps(railroad, 1.0)
    turns(railroad.bus, TRAIN, 0.0)
    steps(railroad, 1.4)
    alive(railroad.bus)
    written = speeds(railroad.written)[ran - 1 :]
    assert len(written) == 2 + 10 + 14
    assert falls(written)[1:11] == [pytest.approx(BRAKING_STEP, abs=ROUNDED)] * 10
    assert falls(written)[11:] == [pytest.approx(0.006, abs=ROUNDED)] * 14
    assert railroad.stops() == 0

    steps(railroad, 0.1)
    assert speeds(railroad.written)[-1] == ("3", 0.0)
    assert railroad.stops() == 1
    steps(railroad, 1.0)
    assert railroad.stops() == 1

    # The train waits for no further `0`: the next frame drives it.
    turns(railroad.bus, TRAIN, 30)
    assert speeds(railroad.written)[-1] == ("3", FIRST_STEP)
    assert railroad.stops() == 1


def test_a_held_train_released_as_it_brakes_brakes_on_until_its_move_ends() -> None:
    """Released in `automatic` with its move outstanding, the train is written
    nothing and its braking goes on."""
    railroad, ran = held_and_braking()
    steps(railroad, 0.1)

    gives(railroad.bus, TRAIN)
    assert len(railroad.written) == ran + 2

    steps(railroad, 3.7)
    written = speeds(railroad.written)[ran - 1 :]
    assert falls(written)[1:-1] == [pytest.approx(BRAKING_STEP, abs=ROUNDED)] * 37
    assert written[-1] == ("3", 0.0)
    assert railroad.stops() == 1


def test_a_held_train_released_as_it_brakes_after_its_arrival_stops_at_once() -> None:
    """Its move has ended, so it has none outstanding and a release writes it
    `0.0` (ADR-0081)."""
    railroad, _ran = held_and_braking()
    steps(railroad, 1.0)
    assert len(railroad.completed) == 1
    assert railroad.stops() == 0

    gives(railroad.bus, TRAIN)

    assert speeds(railroad.written)[-1] == ("3", 0.0)
    ran = len(railroad.written)
    steps(railroad, 4.0)
    assert len(railroad.written) == ran


def sent_back(railroad: Railroad) -> None:
    """The train turned and asked back into `a`, out by the end it came in
    at."""
    railroad.bus.publish("tc49/schedule/reversal_wanted", {"train": TRAIN})
    railroad.bus.drain()
    railroad.requests("a.B")


def test_a_move_back_out_granted_as_the_braking_starts_waits_for_its_0() -> None:
    """Granted before the arrival: the arrival puts it back through the rules,
    and it is held again until the step that writes `0.0`."""
    railroad = running_into_b(B_100)
    railroad.read("b.A", "clear")
    assert len(railroad.completed) == 1
    reads(railroad.bus, "b.B", "occupied")

    sent_back(railroad)
    assert [payload["into"] for _topic, payload in railroad.granted] == ["b", "a"]
    steps(railroad, 3.7)
    assert railroad.app.position[TRAIN] == "b"
    assert railroad.stops() == 0
    assert len(railroad.written) == 2 + 37

    # The `0.0` and, in the same turn, the first step of the way back, which
    # is nose-first led by the rear since the scheduler turned the train's
    # facing and its leading end (#1515).
    steps(railroad, 0.1)
    assert railroad.app.position[TRAIN] == "a"
    assert speeds(railroad.written)[-2:] == [("3", 0.0), ("3", -FIRST_STEP)]
    steps(railroad, TO_GRANTED_S)
    assert speeds(railroad.written)[-1] == ("3", -GRANTED)
    assert railroad.stops() == 1


def test_a_move_back_out_granted_after_the_arrival_waits_for_the_brakings_0() -> None:
    railroad = running_into_b(B_100)
    railroad.read("b.A", "clear")
    reads(railroad.bus, "b.B", "occupied")
    steps(railroad, 1.0)
    assert railroad.moving() is False

    sent_back(railroad)
    assert [payload["into"] for _topic, payload in railroad.granted] == ["b", "a"]
    steps(railroad, 2.7)
    assert railroad.app.position[TRAIN] == "b"
    assert railroad.stops() == 0

    steps(railroad, 0.1)
    assert railroad.app.position[TRAIN] == "a"
    assert speeds(railroad.written)[-2:] == [("3", 0.0), ("3", -FIRST_STEP)]
    assert railroad.stops() == 1


def test_a_move_onward_granted_while_the_train_brakes_is_acted_on_at_once() -> None:
    """Out through the end the train brakes at: its speed goes up from where
    it is, with no `0.0`, and the far sensor it braked for stops nothing
    more."""
    railroad = running_into_b(B_100)
    railroad.read("b.A", "clear")
    reads(railroad.bus, "b.B", "occupied")
    steps(railroad, 1.0)
    braked = len(railroad.written)
    assert falls(speeds(railroad.written))[1:] == [
        pytest.approx(BRAKING_STEP, abs=ROUNDED)
    ] * (braked - 2)

    railroad.requests("c.A")
    assert railroad.app.position[TRAIN] == "c"
    steps(railroad, 0.3)
    assert (
        falls(speeds(railroad.written))[braked - 1 :]
        == [pytest.approx(-0.004, abs=ROUNDED)] * 3
    )

    steps(railroad, 1.0)
    assert speeds(railroad.written)[-1] == ("3", GRANTED)
    assert railroad.stops() == 0


def test_a_train_brakes_over_the_stopping_distance_of_the_end_it_leaves_by() -> None:
    """Each end of a block gives its own. Into `b` by `b.A` the train brakes
    over the 100 mm of `b.B`. Back into `a` by `a.B` it brakes over the 50 mm
    of `a.A`, for 2 × 50 ÷ 52.08 = 1.92 s, and the 200 mm of the end it came
    in by count for nothing."""
    railroad = running_into_b({"a": {"A": 50, "B": 200}, "b": {"A": 200, "B": 100}})
    railroad.read("b.A", "clear")
    reads(railroad.bus, "b.B", "occupied")
    steps(railroad, 3.8)
    assert len(railroad.written) == 2 + BRAKING_STEPS
    assert speeds(railroad.written)[-1] == ("3", 0.0)

    sent_back(railroad)
    assert railroad.app.position[TRAIN] == "a"
    steps(railroad, TO_GRANTED_S)
    assert speeds(railroad.written)[-1] == ("3", -GRANTED)
    ran = len(railroad.written)
    reads(railroad.bus, "a.B", "occupied")
    assert len(railroad.written) == ran

    reads(railroad.bus, "a.A", "occupied")
    steps(railroad, 3.0)

    # The way back is written the reverse speed, so each step rises to 0.
    back = speeds(railroad.written)[ran - 1 :]
    assert falls(back)[:-1] == [
        pytest.approx(-BRAKING_STEP, abs=ROUNDED),
        *[pytest.approx(-2 * BRAKING_STEP, abs=ROUNDED)] * 18,
    ]
    assert back[-1] == ("3", 0.0)
    assert len(back) == 2 + 19
    assert railroad.stops() == 2
