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
speed reached. A stop is written at once.
"""

from tc49.bench.runner import DEFAULT_K, NONCE
from tc49.dispatcher import Dispatcher, Incremental
from tc49.driver import Driver
from tc49.layout import LayoutInterface
from tc49.lib.bus import InProcessBus, Payload
from tc49.lib.clock import Clock
from tc49.lib.inventory import AUTOMATIC
from tc49.lib.layout import Layout
from tc49.lib.roster import Colour, Coupled, Roster, Train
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


def line() -> Layout:
    return Layout.from_document(
        {
            "layout": "line",
            "blocks": {block: {"length": 1000} for block in BLOCKS},
            "connections": {
                "ab": {"transits": {"t": ["a.B", "b.A"]}},
                "bc": {"transits": {"t": ["b.B", "c.A"]}},
                "cd": {"transits": {"t": ["c.B", "d.A"]}},
            },
        }
    )


class Railroad:
    """Every app on one bus, `freight` standing in `a` nose to `a.B`, with its
    whole length at that end and the railroad live and in `automatic`."""

    def __init__(self) -> None:
        layout = line()
        roster = Roster(
            "line", {TRAIN: Train((Coupled(loco("3")),), colour=Colour.ORANGE)}
        )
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


def running_into_b() -> Railroad:
    """The train granted into `b` and running at its grant's speed, its head
    in the block and its tail still on the entry sensor, so only the far
    sensor ends its move. The steps up to that speed are taken out of
    `written`, which reads the speed reached and what follows."""
    railroad = Railroad()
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
    """No report from the entry sensor, so the head does not count as in."""
    railroad = Railroad()
    railroad.requests("b.A")
    steps(railroad, TO_GRANTED_S)
    assert speeds(railroad.written)[-1] == ("3", GRANTED)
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

    # The scheduler turned its facing, so the way back is nose-first.
    assert railroad.app.position[TRAIN] == "a"
    assert speeds(railroad.written) == [("3", GRANTED), ("3", 0.0), ("3", FIRST_STEP)]
    # The far sensor it stood for stops nothing more.
    passes(railroad, 0.3)
    steps(railroad, TO_GRANTED_S)
    assert speeds(railroad.written)[-1] == ("3", GRANTED)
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

    railroad.read("b.B")
    assert railroad.app.position[TRAIN] == "a"
    assert speeds(railroad.written)[ran:] == [("3", 0.0), ("3", FIRST_STEP)]
    steps(railroad, TO_GRANTED_S)
    assert speeds(railroad.written)[-1] == ("3", GRANTED)
