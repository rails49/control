"""A train `layout` drives to a stop at a far sensor slows to creep speed a
few centimetres before the sensor, and the sensor's report brakes it from
there (#1662, GLOSSARY.md, **Creep speed**).

Run in N on a line of three blocks, `a`, `b` and `c`, each entered at `.A`
and left at `.B`. `express` is the locomotive of `test_block_speeds.py`:
maximum speed 80 km/h, acceleration 10 and deceleration 15 km/h per second,
on the assumed curve, 250 km/h at full. It runs into `b` at 80, its front
past `a.B`, and `b.B` shows `stop` unless a test says otherwise.

In N 1 km/h is 1.7361 mm/s. Slowing from 30 to 10 km/h at 15 km/h per second
takes (52.083² − 17.361²) ÷ (2 × 26.042) = 46.3 mm, so in a 1000 mm block,
whose creep point is 970 mm past `b.A`, the train starts to slow at about
924 mm. From 80 km/h, 138.889 mm/s, a train needs 364.6 mm to reach 10 at its
deceleration: in a 200 mm block, 170 mm to the creep point, the rate that
just reaches 10 there is 18989.0 ÷ 340 = 55.85 mm/s², 32.2 km/h per second,
and in a 100 mm block it would be 78.1 km/h per second, held to 45.
"""

from itertools import pairwise

import pytest

from tc49.layout import LayoutInterface
from tc49.layout.interface import STEP_S
from tc49.lib.bus import InProcessBus, Payload
from tc49.lib.clock import Clock
from tc49.lib.inventory import AUTOMATIC
from tc49.lib.layout import Layout
from tc49.lib.settings import mm_per_s
from tests.layout.railroad import (
    ASPECTS,
    NEVER_SILENT_S,
    WANTED_TRACTION,
    align,
    covered,
    energised,
    faces,
    move,
    reads,
    runs,
    settle,
    stand,
    switches,
    takes,
    turns,
)
from tests.layout.test_block_speeds import TRAIN, roster

BLOCKS = ("a", "b", "c")


def line(length: int, fields: dict[str, float]) -> Layout:
    """The line, `b` `length` mm long with the block fields `fields`, the
    others 1000 mm."""
    return Layout.from_document(
        {
            "layout": "line",
            "blocks": {
                "a": {"length": 1000},
                "b": {"length": length, **fields},
                "c": {"length": 1000},
            },
            "connections": {
                "ab": {"transits": {"t": ["a.B", "b.A"]}},
                "bc": {"transits": {"t": ["b.B", "c.A"]}},
            },
        }
    )


class Rig:
    """The app on the line in `automatic`, live, every sensor reading
    `clear`, with `express` standing in `a`, its nose to `a.B`.

    `written` is each traction write from the entry report of `b` on, as the
    run-clock reading and the speed in scale km/h, the first being the speed
    the train had at that report (`enters`)."""

    def __init__(self, length: int = 1000, **fields: float) -> None:
        self.clock = Clock()
        self.bus = InProcessBus(self.clock)
        self.app = LayoutInterface(
            self.bus,
            line(length, fields),
            roster(),
            self.clock,
            throttle_silence_s=NEVER_SILENT_S,
            point_gap=0.0,
            sensor_silence_s=NEVER_SILENT_S,
        )
        self.bus.drain()
        for block in BLOCKS:
            reads(self.bus, f"{block}.A", "clear")
            reads(self.bus, f"{block}.B", "clear")
        settle(self.bus, self.app, self.clock)
        self.clock.now = 0.0
        switches(self.bus, AUTOMATIC)
        energised(self.bus)
        stand(self.bus, TRAIN, "a")
        faces(self.bus, **{TRAIN: "a.A-to-B"})
        self.speed = 0.0
        self.written: list[tuple[float, float]] = []
        self.bus.subscribe(WANTED_TRACTION + "/#", self._wrote)
        self.bus.drain()

    def _wrote(self, _topic: str, payload: Payload) -> None:
        self.speed = round(float(payload["speed"]) * 250, 6)
        self.written.append((self.clock.now, self.speed))

    def shows(self, **aspects: str) -> None:
        """The aspect at the `.B` end of each block named, `stop` at every
        end not named."""
        self.bus.publish(
            ASPECTS,
            {"aspects": {f"{block}.B": aspect for block, aspect in aspects.items()}},
        )
        self.bus.drain()

    def moves(self, into: str) -> None:
        origin = BLOCKS[BLOCKS.index(into) - 1]
        faces(self.bus, **{TRAIN: f"{origin}.A-to-B"})
        align(self.bus, f"{origin}{into}", "t")
        move(self.bus, TRAIN, f"{origin}{into}", "t", into, last=True)

    def at_maximum(self) -> None:
        """`express` moved into `b` and running at 80 km/h, its front past
        `a.B`."""
        reads(self.bus, "a.B", "occupied")
        self.moves("b")
        self.runs(12.0)
        assert self.speed == 80.0

    def enters(self) -> None:
        """`b.A`'s first `occupied` report: `written` starts here."""
        self.written = [(self.clock.now, self.speed)]
        reads(self.bus, "b.A", "occupied")

    def runs(self, seconds: float) -> None:
        runs(self.bus, self.app, self.clock, seconds)

    def kmh(self) -> list[float]:
        """The speeds written since `enters`, the one at the report left out."""
        return [speed for _at, speed in self.written[1:]]

    def run_at(self, kmh: float) -> float:
        """How far past `b.A` the train was at the first write of `kmh` since
        `enters`, in mm."""
        at = next(at for at, speed in self.written[1:] if speed == kmh)
        return covered(self.written, at)

    def started_to_creep_at(self, stopping: float) -> float:
        """How far past `b.A` the train was at the first write below
        `stopping` after it reached `stopping`, in mm."""
        steady = self.kmh().index(stopping)
        at = next(at for at, speed in self.written[steady + 2 :] if speed < stopping)
        return covered(self.written, at)


def steps(kmh: list[float]) -> list[float]:
    """How much each write took off the one before, in km/h."""
    return [round(before - after, 6) for before, after in pairwise(kmh)]


def one_step(kmh: float) -> float:
    """How far a train runs in one step at `kmh`, in mm in N."""
    return mm_per_s(kmh, "N") * STEP_S


# -- a 1000 mm block -----------------------------------------------------------


def creeping() -> Rig:
    """`express` in a 1000 mm `b` whose stopping speed is 30, run until it
    creeps."""
    rig = Rig(stopping_speed=30)
    rig.at_maximum()
    rig.enters()
    rig.runs(30.0)
    return rig


def test_it_starts_to_slow_to_creep_speed_at_about_924_mm() -> None:
    """970 − 46.3 = 923.7 mm, looked at once a step: within the 5.2 mm a
    step runs at 30 km/h."""
    rig = creeping()

    assert rig.started_to_creep_at(30.0) == pytest.approx(924.0, abs=one_step(30.0))


def test_it_slows_to_creep_speed_at_its_deceleration() -> None:
    """15 km/h per second: 0.75 km/h in the first step, which is half, then
    1.5 km/h a step, the last taking what is left above 10."""
    rig = creeping()
    kmh = rig.kmh()
    creep = steps(kmh[kmh.index(30.0) :])

    assert creep[0] == 0.75
    assert creep[1:-1] == pytest.approx([1.5] * len(creep[1:-1]))
    assert 0.0 < creep[-1] <= 1.5


def test_it_reaches_creep_speed_within_one_steps_run_of_970_mm() -> None:
    """It starts to slow up to a step's run early, at 30 km/h, and slows at
    15 km/h per second from there."""
    rig = creeping()

    assert rig.run_at(10.0) == pytest.approx(970.0, abs=one_step(30.0))


def test_it_runs_at_creep_speed_until_the_far_sensors_report() -> None:
    rig = creeping()

    assert rig.kmh()[-1] == 10.0
    assert min(rig.kmh()) == 10.0


def test_the_far_sensors_report_brakes_it_from_creep_speed() -> None:
    rig = creeping()
    rig.written.clear()

    reads(rig.bus, "b.B", "occupied")
    rig.runs(0.2)

    now = rig.clock.now
    assert [at for at, _speed in rig.written] == pytest.approx(
        [now - 0.2, now - 0.1, now]
    )
    assert [speed for _at, speed in rig.written] == [7.75, 3.25, 0.0]


def test_a_steady_train_short_of_the_creep_point_is_due_a_check_each_step() -> None:
    rig = Rig(stopping_speed=30)
    rig.at_maximum()
    rig.enters()
    rig.runs(8.0)
    assert rig.speed == 30.0

    due = rig.app.due()

    assert due is not None
    assert due <= rig.clock.now + STEP_S


# -- short blocks --------------------------------------------------------------


def test_in_a_200_mm_block_it_slows_at_the_rate_that_reaches_creep_speed_at_170_mm() -> (
    None
):
    """32.17 km/h per second from the entry report, 3.217 km/h a step after
    the first, which is half."""
    rig = Rig(200)
    rig.at_maximum()
    rig.enters()
    rig.runs(5.0)

    kmh = rig.kmh()
    assert kmh[0] == pytest.approx(80.0 - 1.6085, abs=0.001)
    falling = steps(kmh[: kmh.index(10.0) + 1])[:-1]
    assert falling == pytest.approx([3.217] * len(falling), abs=0.001)
    assert rig.run_at(10.0) == pytest.approx(170.0, abs=one_step(13.217))


def test_in_a_100_mm_block_it_slows_at_the_final_braking_rate_and_the_far_sensor_brakes_it() -> (
    None
):
    """4.5 km/h a step. The far sensor reports at 100 mm with the train above
    creep speed: the braking goes on from the speed it then has, half a step
    in the turn of the report."""
    rig = Rig(100)
    rig.at_maximum()
    rig.enters()
    while covered(rig.written, rig.clock.now + STEP_S) < 100.0:
        rig.runs(STEP_S)
    falling = steps(rig.kmh())[1:]
    assert falling == pytest.approx([4.5] * len(falling))
    before = rig.speed
    assert before > 10.0
    rig.written.clear()

    reads(rig.bus, "b.B", "occupied")
    rig.runs(5.0)

    kmh = [speed for _at, speed in rig.written]
    assert kmh[0] == pytest.approx(before - 2.25)
    assert steps(kmh)[:-1] == pytest.approx([4.5] * (len(kmh) - 2))
    assert kmh[-1] == 0.0


# -- no creep ------------------------------------------------------------------


def test_a_stopping_speed_below_creep_speed_holds_to_the_far_sensor() -> None:
    rig = Rig(stopping_speed=8)
    rig.at_maximum()
    rig.enters()
    rig.runs(30.0)

    kmh = rig.kmh()
    assert kmh[-1] == 8.0
    assert kmh.count(8.0) == 1
    assert min(kmh) == 8.0


def test_the_far_signal_leaving_stop_sends_a_creeping_train_to_the_passing_speed() -> (
    None
):
    """From 10 km/h: 0.5 in the turn of the frame, then 1 km/h a step."""
    rig = Rig(passing_speed=60, stopping_speed=30)
    rig.at_maximum()
    rig.enters()
    rig.runs(30.0)
    assert rig.speed == 10.0
    rig.written.clear()

    rig.shows(b="clear")
    rig.runs(0.2)
    assert [speed for _at, speed in rig.written] == [10.5, 11.5, 12.5]

    rig.runs(8.0)
    assert rig.speed == 60.0


def test_the_far_signal_leaving_stop_sends_a_creeping_train_to_an_equal_passing_speed() -> (
    None
):
    """Passing and stopping speed both 30: the limit is the same under
    `stop` and `clear`, and the train still leaves creep speed for 30."""
    rig = Rig(passing_speed=30, stopping_speed=30)
    rig.at_maximum()
    rig.enters()
    rig.runs(30.0)
    assert rig.speed == 10.0
    rig.written.clear()

    rig.shows(b="clear")
    rig.runs(0.2)
    assert [speed for _at, speed in rig.written] == [10.5, 11.5, 12.5]

    rig.runs(8.0)
    assert rig.speed == 30.0


def test_a_held_train_is_written_nothing_at_the_creep_point() -> None:
    rig = Rig(stopping_speed=30)
    takes(rig.bus, TRAIN)
    reads(rig.bus, "a.B", "occupied")
    rig.moves("b")
    turns(rig.bus, TRAIN, 30)
    rig.runs(5.0)
    assert rig.speed == 30.0

    rig.enters()
    rig.runs(30.0)

    assert rig.kmh() == []


def test_with_the_entry_sensor_unknown_no_speed_changes_before_the_far_sensor() -> None:
    """`b.A` reports `unknown` and it stands: no report of the train's
    front, so no count. It runs on at 80 until `b.B` brakes it."""
    rig = Rig(stopping_speed=30)
    reads(rig.bus, "b.A", "unknown")
    settle(rig.bus, rig.app, rig.clock, after=1.0)
    rig.at_maximum()
    rig.written.clear()

    rig.runs(30.0)
    assert rig.written == []

    reads(rig.bus, "b.B", "occupied")
    assert [speed for _at, speed in rig.written] == [77.75]
