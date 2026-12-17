"""A train's speed in each situation `layout` drives it through.

`layout`, the scheduler and the dispatcher run on one in-process bus, on a
straight line of blocks. A model of the train stands in for the track: it runs
at the speed last written to its address and makes the sensors read.
`tc49 speed-profiles` records the runs and draws them (`speed_figure.py`).
"""

import dataclasses
import itertools
import json
from collections.abc import Callable
from dataclasses import dataclass, field

from bus.bus import InProcessBus, Payload
from bus.clock import Clock

from tc49.bench.runner import DEFAULT_K
from tc49.dispatcher import Dispatcher, Incremental
from tc49.layout import LayoutInterface, momentum
from tc49.lib.layout import STOPPING_SPEED_KMH, Layout, block_of
from tc49.lib.roster import (
    FULL_POWER_PERCENT,
    LOCOMOTIVE,
    Car,
    Colour,
    Coupled,
    Roster,
    Train,
)
from tc49.lib.settings import mm_per_s
from tc49.lib.speed_curve import ASSUMED_TOP_KMH
from tc49.scheduler import Scheduler

RECORDED_PATH = "benchmarks/expected/speed-profiles.json"
FIGURE_PATH = "docs/layout/speed-profiles.svg"
PDF_PATH = "ui/public/speed-profiles.pdf"
"""Where `tc49 speed-profiles` writes the rows and the figure, inside a
checkout. The UI serves the PDF."""

SCALE = "N"
BLOCK_MM = 1200
TRANSIT_MM = 600
"""The length of a transit: the track between one block's far sensor and the
next block's entry sensor."""
TRAIN_MM = 400
ACCELERATION_KMH_S = 20.0
DECELERATION_KMH_S = 35.0
"""The example train's rates, which no fixed rate of `layout` equals."""
MAX_SPEED_KMH = 80.0

PARAMETERS: dict[str, str | float] = {
    "scale": SCALE,
    "block_mm": BLOCK_MM,
    "transit_mm": TRANSIT_MM,
    "train_mm": TRAIN_MM,
    "acceleration": ACCELERATION_KMH_S,
    "deceleration": DECELERATION_KMH_S,
    "max_speed": MAX_SPEED_KMH,
    "full_power": FULL_POWER_PERCENT,
}
"""What every scenario uses where it says nothing else."""

STEP_S = 0.02
ROW_S = 0.5
"""The time between two recorded rows."""

EXPRESS = "express"
"""The train each scenario is about."""
LOCAL = "local"
NEVER_S = 1e9
THROTTLE = "t-1"


@dataclass
class Sample:
    """`express` after one step of the model."""

    at: float
    front: float
    """mm along the line."""
    speed: float
    """The speed last written to the train, in scale km/h."""
    limit: float | None
    """None where `layout` gives the train no speed limit."""
    aspect: str
    """The aspect of the far signal ahead of the front."""
    lever: float
    braking: bool
    shunting: bool


@dataclass
class Run:
    """What one scenario recorded."""

    title: str
    note: str
    throttle: bool
    """Whether a throttle drives the train, and not `layout`."""
    blocks: dict[str, tuple[float, float]]
    """Block to where its entry sensor and its far sensor are, in mm along the
    line."""
    passing: dict[str, float]
    """Block to the passing speed it gives, a block that gives none left
    out."""
    stopping: dict[str, float]
    """Block to its stopping speed."""
    maximum: float
    acceleration: float
    deceleration: float
    full_power: float
    """The scenario train's maximum speed, in scale km/h, its two rates, in
    scale km/h per second, and its full-power speed, as a percentage of its
    maximum speed."""
    samples: list[Sample] = field(default_factory=list[Sample])
    passed: dict[str, float] = field(default_factory=dict[str, float])
    """Each sensor the front reached, to when."""
    ahead: list[float] = field(default_factory=list[float])
    """The speed of the train ahead at each sample, empty where there is
    none."""
    far_stop: str | None = None
    """The block the train is asked to and makes a far stop in, None where it
    makes none."""


class Line:
    """The apps on a line of blocks, each entered at `.A` and left at `.B`,
    and the model of the trains on it."""

    def __init__(
        self,
        title: str,
        note: str,
        blocks: dict[str, dict[str, float | str]],
        standing: dict[str, str],
        stock: dict[str, dict[str, float]] | None = None,
        driving: str = "automatic",
    ) -> None:
        """`blocks` is each block to what it gives, a length of `BLOCK_MM`
        where it gives none. `standing` is train to the block it stands in,
        its front just past that block's far sensor. `stock` is train to the
        fields of its locomotive that differ from `PARAMETERS`."""
        self._names = list(blocks)
        layout = Layout.from_document(
            {
                "layout": "line",
                "blocks": {
                    name: {"length": BLOCK_MM, **given}
                    for name, given in blocks.items()
                },
                "connections": {
                    f"{here}{there}": {"transits": {"t": [f"{here}.B", f"{there}.A"]}}
                    for here, there in itertools.pairwise(self._names)
                },
            }
        )
        self._sensors: dict[str, float] = {}
        spans: dict[str, tuple[float, float]] = {}
        entry = 0.0
        for name in self._names:
            far = entry + layout.blocks[name]
            self._sensors[f"{name}.A"], self._sensors[f"{name}.B"] = entry, far
            spans[name] = (entry, far)
            entry = far + TRANSIT_MM
        passing = {
            name: float(given["passing_speed"])
            for name, given in blocks.items()
            if "passing_speed" in given
        }
        self._layout = layout

        self._by_addr = {str(3 + nth): train for nth, train in enumerate(standing)}
        cars = {
            train: dataclasses.replace(
                Car(
                    "model",
                    LOCOMOTIVE,
                    TRAIN_MM,
                    addr=addr,
                    acceleration=ACCELERATION_KMH_S,
                    deceleration=DECELERATION_KMH_S,
                    max_speed=MAX_SPEED_KMH,
                ),
                **(stock or {}).get(train, {}),
            )
            for addr, train in self._by_addr.items()
        }
        roster = Roster(
            "line",
            {
                train: Train((Coupled(car),), colour=Colour.ORANGE)
                for train, car in cars.items()
            },
        )
        express = cars[EXPRESS]
        self._run = Run(
            title,
            note,
            driving == "manual",
            spans,
            passing,
            {
                name: layout.stopping_speed.get(name, STOPPING_SPEED_KMH)
                for name in self._names
            },
            express.max_speed,
            express.acceleration,
            express.deceleration,
            express.full_power,
        )
        self._length = express.length
        self._front = {
            train: self._sensors[f"{block}.B"] + 5.0
            for train, block in standing.items()
        }
        self._speed = dict.fromkeys(standing, 0.0)
        self._readings: dict[str, str] = {}
        after = self._names.index(standing[EXPRESS]) + 1
        self._next = self._names[min(after, len(self._names) - 1)]
        """The block whose far signal is the next ahead of `express`'s front."""
        self._lever = 0.0
        self._braking = False
        self._shunting = False
        self._now = 0.0

        self._clock = Clock()
        self._bus = InProcessBus(self._clock)
        self._app = LayoutInterface(
            self._bus,
            layout,
            roster,
            self._clock,
            throttle_silence_s=NEVER_S,
            position=dict(standing),
            sensor_silence_s=NEVER_S,
            arrival_allowance_s=NEVER_S,
            scale=SCALE,
        )
        Scheduler(
            self._bus,
            layout,
            {train: f"{block}.A-to-B" for train, block in standing.items()},
            nonce="speed",
        )
        Dispatcher(
            self._bus, layout, roster, dict(standing), Incremental(layout, DEFAULT_K)
        )
        self._bus.subscribe("tc49/layout/state/wanted/traction/#", self._written)
        self._say("tc49/layout/driving_wanted", {"driving": driving})
        self._say("tc49/layout/power_wanted", {"power": "on"})
        self._say("tc49/layout/state/device/track", {"power": "on"})
        self._sense(first=True)
        self._clock.advance(self._clock.now + 1.0)
        self._act()
        self._start = self._clock.now

    def _say(self, topic: str, payload: Payload) -> None:
        self._bus.publish(topic, payload)
        self._bus.drain()

    def _act(self) -> None:
        self._app.settle()
        self._bus.drain()

    def _written(self, _topic: str, payload: Payload) -> None:
        train = self._by_addr[str(payload["addr"])]
        self._speed[train] = abs(float(payload["speed"])) * ASSUMED_TOP_KMH

    def _sense(self, first: bool = False) -> None:
        """Each sensor says what the trains make it read, where that changed."""
        for end, at in self._sensors.items():
            over = [
                train
                for train, front in self._front.items()
                if front - TRAIN_MM <= at <= front
            ]
            reading = "occupied" if over else "clear"
            if self._readings.get(end) == reading:
                continue
            self._readings[end] = reading
            self._say("tc49/layout/sensor", {"addr": end, "occupancy": reading})
            if first or EXPRESS not in over:
                continue
            self._run.passed[end] = self._now
            after = self._names.index(block_of(end)) + 1
            if end.endswith(".B") and after < len(self._names):
                self._next = self._names[after]

    def _sample(self) -> None:
        speeds = self._bus.last_values.get("tc49/layout/state/speeds", {})
        aspects = self._bus.last_values.get("tc49/dispatch/state/aspects", {})
        self._run.samples.append(
            Sample(
                self._now,
                self._front[EXPRESS],
                self._speed[EXPRESS],
                speeds.get("speeds", {}).get(EXPRESS, {}).get("limit"),
                str(aspects.get("aspects", {}).get(f"{self._next}.B", "stop")),
                self._lever,
                self._braking,
                self._shunting,
            )
        )
        if LOCAL in self._speed:
            self._run.ahead.append(self._speed[LOCAL])

    def requests(self, train: str, dest: str) -> None:
        self._say("tc49/schedule/request_wanted", {"train": train, "dest": [dest]})
        block = block_of(dest)
        centered = self._layout.stops_centered(
            block, self._length, self._layout.blocks[block]
        )
        if train == EXPRESS and not centered:
            self._run.far_stop = block

    def takes(self) -> None:
        """The throttle takes `express`."""
        self._say("tc49/layout/take_wanted", {"train": EXPRESS, "throttle": THROTTLE})

    def lever(
        self, speed: float, *, shunting: bool = False, braking: bool = False
    ) -> None:
        """The throttle's lever goes to `speed`. `more` is `shunting` or
        `braking`."""
        self._say(
            "tc49/layout/throttle_wanted",
            {
                "train": EXPRESS,
                "speed": speed,
                "throttle": THROTTLE,
                "shunting": shunting,
                "braking": braking,
            },
        )
        self._lever = float(speed)
        self._braking = braking
        self._shunting = shunting

    def runs(
        self, seconds: float, events: dict[float, Callable[[], None]] | None = None
    ) -> Run:
        """`seconds` pass: the trains move, the sensors read and `layout`
        acts. `events` is seconds from the start to what happens then."""
        due = {round(after / STEP_S): act for after, act in (events or {}).items()}
        self._sample()
        for step in range(round(seconds / STEP_S)):
            if step in due:
                due[step]()
            self._now = (step + 1) * STEP_S
            self._clock.advance(self._start + self._now)
            for train, speed in self._speed.items():
                self._front[train] += mm_per_s(speed, SCALE) * STEP_S
            self._sense()
            self._act()
            self._sample()
        return self._run


def blocks(
    names: str, **given: dict[str, float | str]
) -> dict[str, dict[str, float | str]]:
    """A block for each letter of `names`, with what `given` says of it."""
    return {name: given.get(name, {}) for name in names}


def clear_road() -> Run:
    line = Line(
        "1. Clear road: two blocks locked ahead all the way",
        "Asked from a to f. Nothing else on the line. The train runs at its"
        " maximum speed and makes a far stop in f.",
        blocks("abcdef"),
        {EXPRESS: "a"},
    )
    line.requests(EXPRESS, "f.A")
    return line.runs(81)


def next_block_only() -> Run:
    line = Line(
        "2. Only the next block: its far signal shows stop",
        "Asked from a to b. The train slows at one rate from b's entry sensor"
        " to creep speed at the creep point, and is stopped at the far sensor.",
        blocks("abc"),
        {EXPRESS: "a"},
    )
    line.requests(EXPRESS, "b.A")
    return line.runs(30)


def comes_in_slowly() -> Run:
    line = Line(
        "3. Only the next block, coming in at or below its stopping speed",
        "As 2, with an acceleration of 1 km/h per second. The train comes"
        " into b below b's stopping speed, 30, so that is its limit: it"
        " speeds up to 30 and slows from there.",
        blocks("abc"),
        {EXPRESS: "a"},
        stock={EXPRESS: {"acceleration": 1.0}},
    )
    line.requests(EXPRESS, "b.A")
    return line.runs(66)


def signal_clears() -> Run:
    line = Line(
        "4. Behind a slower train: the far signal leaves stop while the train"
        " slows for it",
        "Asked from a to d, while a train in d leaves for f at 12 km/h. c's"
        " far signal shows stop until that train is out of d, then the train"
        " goes back to its limit.",
        blocks("abcdef"),
        {EXPRESS: "a", LOCAL: "d"},
        stock={LOCAL: {"max_speed": 12.0}},
    )
    line.requests(LOCAL, "f.A")
    line.requests(EXPRESS, "d.A")
    return line.runs(59)


def short_block() -> Run:
    line = Line(
        "5. A short block",
        "Asked from a to c, 450 mm long, with a deceleration of 10 km/h per"
        " second. The train slows at the rate the distance needs: its own"
        " deceleration does not enter a far stop.",
        blocks("abcd", c={"length": 450}),
        {EXPRESS: "a"},
        stock={EXPRESS: {"deceleration": 10.0}},
    )
    line.requests(EXPRESS, "c.A")
    return line.runs(32)


def passes_block() -> Run:
    line = Line(
        "6. Passing a block that gives a passing speed",
        "Asked from a to d. c gives a passing speed of 20, the limit from b's"
        " far sensor to c's far sensor while c's far signal shows caution."
        " The train slows in the transit before c.",
        blocks("abcde", c={"passing_speed": 20}),
        {EXPRESS: "a"},
    )
    line.requests(EXPRESS, "d.A")
    return line.runs(93)


def stops_in_block() -> Run:
    line = Line(
        "7. Stopping in a block that gives a passing speed",
        "As 6, asked from a to c. c's far signal shows stop, so c's passing"
        " speed of 20 is no limit: the train runs the transit into c at its"
        " maximum speed and makes a far stop in c.",
        blocks("abcde", c={"passing_speed": 20}),
        {EXPRESS: "a"},
    )
    line.requests(EXPRESS, "c.A")
    return line.runs(42)


def centered() -> Run:
    line = Line(
        "8. A centered stop",
        "Asked from a to c, whose stop position is centered. The train runs"
        " at the stopping speed until its tail is in, then brakes for the"
        " middle of the block.",
        blocks("abcd", c={"stop_position": "centered"}),
        {EXPRESS: "a"},
    )
    line.requests(EXPRESS, "c.A")
    return line.runs(37)


def lever() -> Run:
    line = Line(
        "9. A throttle: lever, coasting and brake",
        "Manual driving, no move. Lever to 80, down to 40, brake held and"
        " released, lever to 0.",
        blocks("ab", b={"length": 200000}),
        {EXPRESS: "a"},
        driving="manual",
    )
    line.takes()
    return line.runs(
        40,
        {
            1: lambda: line.lever(80),
            10: lambda: line.lever(40),
            21: lambda: line.lever(40, braking=True),
            24: lambda: line.lever(40),
            29: lambda: line.lever(0),
        },
    )


def shunting() -> Run:
    speed = momentum.SHUNTING_SPEED_KMH
    line = Line(
        "10. A throttle in shunting",
        f"Manual driving. Shunting on: lever to {speed:g} and to 0. Shunting off:"
        f" lever to {speed:g} and to 0.",
        blocks("ab", b={"length": 200000}),
        {EXPRESS: "a"},
        driving="manual",
    )
    line.takes()
    return line.runs(
        24,
        {
            1: lambda: line.lever(speed, shunting=True),
            6: lambda: line.lever(0, shunting=True),
            10: lambda: line.lever(speed),
            15: lambda: line.lever(0),
        },
    )


def profiles() -> list[Run]:
    """The ten scenarios, run, in the figure's order."""
    return [
        clear_road(),
        next_block_only(),
        comes_in_slowly(),
        signal_clears(),
        short_block(),
        passes_block(),
        stops_in_block(),
        centered(),
        lever(),
        shunting(),
    ]


def rows(run: Run) -> list[list[float | str | None]]:
    """One row each `ROW_S`: `[seconds, front, speed, limit, aspect]`, or
    `[seconds, speed, lever]` where a throttle drives the train."""
    kept = run.samples[:: round(ROW_S / STEP_S)]
    if run.throttle:
        return [
            [round(sample.at, 1), round(sample.speed, 1), round(sample.lever, 1)]
            for sample in kept
        ]
    return [
        [
            round(sample.at, 1),
            round(sample.front),
            round(sample.speed, 1),
            None if sample.limit is None else round(sample.limit, 1),
            sample.aspect,
        ]
        for sample in kept
    ]


def recorded(runs: list[Run]) -> str:
    """The text of `speed-profiles.json`: `PARAMETERS` and each run's title,
    note and rows, one row a line."""
    parameters = ",\n".join(
        f"    {json.dumps(name)}: {json.dumps(value)}"
        for name, value in PARAMETERS.items()
    )
    scenarios = ",\n".join(
        "    {\n"
        f'      "title": {json.dumps(run.title)},\n'
        f'      "note": {json.dumps(run.note)},\n'
        '      "rows": [\n'
        + ",\n".join(f"        {json.dumps(row)}" for row in rows(run))
        + "\n      ]\n    }"
        for run in runs
    )
    return (
        f'{{\n  "parameters": {{\n{parameters}\n  }},\n'
        f'  "scenarios": [\n{scenarios}\n  ]\n}}\n'
    )
