"""The stop test's bus side: what it reads, what it publishes and when.

`StopTest` is built the way an app is: handed a `Bus` and a `Clock`, it acts
on the clock in `settle()` and says in `due()` when it next has something to
do, and whoever owns the loop calls the one and waits on the other.

It takes the train on a throttle of its own and drives it with the lever, the
railroad in `manual`, so a release, a Ctrl-C and a silent throttle each stop
the train at once (BUS.md, `take_wanted`). It follows `state/driving` and
`state/power`, and ends the test when the one leaves `manual` or the other
leaves `on`. Each run asks the scheduler for the
other block, as the panel does, turns the lever once the dispatcher grants
the move, and lets `layout` stop the train at the far sensor. Two seconds
after the train stands it puts the lever back to `0` and asks
occupancy-service for the row past that sensor. The run is kept once the
train stands in the block it ran into.
"""

from dataclasses import dataclass

from tc49.lib.bus import Bus, Payload
from tc49.lib.clock import Clock
from tc49.lib.inventory import MANUAL, ON
from tc49.lib.layout import (
    Layout,
    block_of,
    departure_end,
    facing_ends,
    opposite_end,
    transit_ends,
)
from tc49.lib.payload import (
    desired_speed,
    driving,
    grant,
    kept_allocation,
    kept_facing,
    power,
    taken,
    timed_pass,
)
from tc49.lib.roster import LOCOMOTIVE, Roster
from tc49.lib.settings import kmh
from tc49.stop_test.occupancy import RowFailed, Rows
from tc49.stop_test.report import Run


@dataclass(frozen=True)
class Plan:
    """What one stop test does: drive `train` of `railroad` between the two
    `blocks` at `speed_kmh`, for `runs` runs. `sensors` maps each end of the
    two blocks to the name its sensor goes by, the id occupancy-service knows
    it by, and `scale` is the one `tc49/layout/state/settings` says."""

    railroad: str
    train: str
    roster: Roster
    blocks: tuple[str, str]
    speed_kmh: float
    runs: int
    layout: Layout
    sensors: dict[str, str]
    scale: str

    @property
    def addr(self) -> str | None:
        """The address of the train's one locomotive with an address, the
        train `layout` times a pass for: None where the roster has no such
        train, or the train has no such car or more than one."""
        addresses = _locomotives(self.roster, self.train)
        return addresses[0] if addresses is not None and len(addresses) == 1 else None


def _locomotives(roster: Roster, train: str) -> list[str] | None:
    """The address of each car of `train` of kind `locomotive` that has one,
    or None where the roster has no such train."""
    made_up = roster.trains.get(train)
    if made_up is None:
        return None
    return [
        coupled.car.addr
        for coupled in made_up.cars
        if coupled.car.kind == LOCOMOTIVE and coupled.car.addr
    ]


ALIVE_S = 1.0
"""How often the program says its throttle is there, as a throttle page does
(THROTTLE.md)."""
STAND_S = 2.0
"""How long after the train stands the lever goes back to `0`."""
RUN_LIMIT_S = 120.0
"""How long a run has, from its start, to arrive."""

DRIVING = "tc49/layout/state/driving"
POWER = "tc49/layout/state/power"
SETTINGS = "tc49/layout/state/settings"
TAKEN = "tc49/layout/state/taken"
ALLOCATION = "tc49/dispatch/state/allocation"
FACING = "tc49/schedule/state/facing"
MOVE_GRANTED = "tc49/dispatch/move_granted"
PASS_TIMED = "tc49/layout/pass_timed"
TRACTION = "tc49/layout/state/wanted/traction"
TAKE_WANTED = "tc49/layout/take_wanted"
THROTTLE_ALIVE = "tc49/layout/throttle_alive"
THROTTLE_WANTED = "tc49/layout/throttle_wanted"
REQUEST_WANTED = "tc49/schedule/request_wanted"
REVERSAL_WANTED = "tc49/schedule/reversal_wanted"

READ_AT_START = (DRIVING, POWER, SETTINGS, TAKEN, ALLOCATION, FACING)
"""The rows `refusal` reads, waited for before it is asked."""


def refusal(bus: Bus, plan: Plan) -> str | None:
    """Why the stop test cannot start, read off `bus.last_values`, or None
    where it can: the first of the railroad not in `manual`, the power not
    on, a train without exactly one locomotive with an address, two blocks
    that are not two joined blocks of the layout, the train standing in
    neither, and a throttle holding the train."""
    values = bus.last_values
    if DRIVING not in values or driving(values[DRIVING]) != MANUAL:
        return "the railroad is not in manual: switch it to manual"
    if power(values.get(POWER)) != ON:
        return f"the power is {power(values.get(POWER))}: switch it on"
    addresses = _locomotives(plan.roster, plan.train)
    if addresses is None:
        return f"railroad '{plan.railroad}' has no train '{plan.train}'"
    if len(addresses) != 1:
        return (
            f"train '{plan.train}' has {len(addresses)} locomotives with an"
            " address: the stop test drives a train with one"
        )
    one, other = plan.blocks
    for block in plan.blocks:
        if block not in plan.layout.blocks:
            return f"railroad '{plan.railroad}' has no block '{block}'"
    if one == other:
        return f"the two blocks are both '{one}'"
    if not _joined(plan.layout, one, other):
        return f"no transit joins '{one}' and '{other}'"
    allocation = kept_allocation(values.get(ALLOCATION))
    stands = allocation.trains.get(plan.train) if allocation is not None else None
    if stands not in plan.blocks:
        return (
            f"train '{plan.train}' does not stand in '{one}' or '{other}':"
            f" it stands in {f"'{stands}'" if stands else "no block"}"
        )
    holder = taken(values.get(TAKEN)).get(plan.train)
    if holder is not None:
        return f"throttle '{holder}' holds train '{plan.train}': release it"
    return None


def _joined(layout: Layout, block: str, other: str) -> bool:
    """Whether a transit joins an end of `block` to an end of `other`."""
    return any(_leads(layout, f"{block}.{end}", other) for end in "AB")


def _leads(layout: Layout, end: str, block: str) -> bool:
    """Whether a transit at `end` leads into `block`."""
    return any(block_of(across) == block for _t, across in layout.transits_at(end))


@dataclass
class _Under:
    """The run under way: from `origin` to `target`, started at `started` on
    the clock, and how far it has got (`phase`).

    `turning` waits for the facing to change from `facing`; `asked` waits for
    the grant, with `facing` the train's as it was asked; `driven` waits for
    the train to stand; `standing` waits `STAND_S` from `stood`; `arriving`
    waits for the train to stand in `target` facing in it, with `run` the
    run measured, kept once it does."""

    number: int
    origin: str
    target: str
    started: float
    phase: str = "asked"
    facing: str | None = None
    entry: str = ""
    lever: float = 0.0
    moved: bool = False
    stood: float = 0.0
    measured_kmh: float | None = None
    run: Run | None = None


class StopTest:
    """The program's bus side: `plan`'s runs, driven on a throttle with id
    `throttle`, each stop's row asked of `rows`.

    `runs` holds the runs made, each kept once its train stood in the block
    it ran into, `done` says the train is released, and `failed` why the
    test ended before its last run, None where it did not.
    """

    def __init__(
        self, bus: Bus, clock: Clock, plan: Plan, rows: Rows, throttle: str
    ) -> None:
        self._bus = bus
        self._clock = clock
        self._plan = plan
        self._rows = rows
        self._throttle = throttle
        self._addr = plan.addr
        self.runs: list[Run] = []
        self.failed: str | None = None
        self.done = False
        self._alive_at: float | None = None
        self._under: _Under | None = None
        for topic in (TAKEN, ALLOCATION, FACING):
            bus.subscribe(topic, _nothing)
        bus.subscribe(DRIVING, self._on_driving)
        bus.subscribe(POWER, self._on_power)
        bus.subscribe(MOVE_GRANTED, self._on_granted)
        bus.subscribe(PASS_TIMED, self._on_pass)
        bus.subscribe(f"{TRACTION}/{self._addr}", self._on_traction)
        bus.publish(TAKE_WANTED, {"train": plan.train, "throttle": throttle})

    def settle(self) -> None:
        """Act on the clock: say the throttle is there once a second, start
        the next run once the train is taken and has arrived, and put the
        lever back and ask for the row `STAND_S` after the train stands. A
        run that has not arrived `RUN_LIMIT_S` after it started ends the
        test."""
        if self.done:
            return
        now = self._clock.now
        if self._alive_at is None or now >= self._alive_at:
            self._bus.publish(THROTTLE_ALIVE, {"throttle": self._throttle})
            self._alive_at = now + ALIVE_S
        under = self._under
        if under is None:
            if taken(self._bus.last_values.get(TAKEN)).get(self._plan.train) == (
                self._throttle
            ):
                self._start()
            return
        if now - under.started > RUN_LIMIT_S:
            self._fail(
                f"run {under.number}: the train did not arrive in"
                f" '{under.target}' within {RUN_LIMIT_S:g} s"
            )
        elif under.phase == "turning" and self._facing() != under.facing:
            self._ask(under)
        elif under.phase == "standing" and now >= under.stood + STAND_S:
            self._measure(under)
        elif under.phase == "arriving" and self._arrived(under.target):
            if under.run is not None:
                self.runs.append(under.run)
            self._under = None
            if len(self.runs) >= self._plan.runs:
                self._release()
            else:
                self._start()

    def due(self) -> float | None:
        """The reading of the clock at which `settle` next has something to
        do by the clock, or None once the train is released."""
        if self.done:
            return None
        times = [0.0 if self._alive_at is None else self._alive_at]
        if self._under is not None:
            times.append(self._under.started + RUN_LIMIT_S)
            if self._under.phase == "standing":
                times.append(self._under.stood + STAND_S)
        return min(times)

    def stop(self) -> None:
        """End the test now, releasing the train: a person's Ctrl-C. The runs
        made so far are kept."""
        if not self.done:
            self._fail(f"stopped after {len(self.runs)} of {self._plan.runs} runs")

    # -- a run ----------------------------------------------------------------

    def _start(self) -> None:
        """The next run, from the block the train stands in to the other.
        Where the train faces away from the other block, it is turned first,
        as the run view's Turn around turns it: on a terminal block it faces
        its one connected end already, and nothing is sent."""
        allocation = kept_allocation(self._bus.last_values.get(ALLOCATION))
        origin = allocation.trains.get(self._plan.train) if allocation else None
        if origin not in self._plan.blocks:
            return
        one, other = self._plan.blocks
        under = _Under(
            len(self.runs) + 1,
            origin,
            other if origin == one else one,
            self._clock.now,
        )
        self._under = under
        facing = self._facing()
        if (
            facing is not None
            and block_of(facing) == origin
            and not _leads(
                self._plan.layout,
                departure_end(self._plan.layout, facing),
                under.target,
            )
        ):
            under.phase, under.facing = "turning", facing
            self._bus.publish(REVERSAL_WANTED, {"train": self._plan.train})
        else:
            self._ask(under)

    def _ask(self, under: _Under) -> None:
        under.phase, under.facing = "asked", self._facing()
        self._bus.publish(
            REQUEST_WANTED, {"train": self._plan.train, "dest": [under.target]}
        )

    def _on_granted(self, topic: str, payload: Payload) -> None:
        """The move into the target granted: the lever turned, once, signed
        as `layout` composes it — positive where the move leaves by the end
        the train's nose is at."""
        under = self._under
        granted = grant(payload)
        if (
            under is None
            or under.phase != "asked"
            or granted is None
            or granted.train != self._plan.train
            or granted.into != under.target
        ):
            return
        ends = transit_ends(self._plan.layout, under.target, granted.transit)
        if ends is None:
            return
        under.entry, leaves = ends
        nose_first = under.facing is not None and facing_ends(under.facing)[1] == leaves
        under.lever = self._plan.speed_kmh if nose_first else -self._plan.speed_kmh
        under.phase = "driven"
        self._lever(under.lever)

    def _on_driving(self, topic: str, payload: Payload) -> None:
        """The railroad out of `manual` ends the test: there a release no
        longer stops the train."""
        if not self.done and driving(payload) != MANUAL:
            self._fail("the railroad left manual")

    def _on_power(self, topic: str, payload: Payload) -> None:
        """The power other than `on` ends the test: a `0.0` it writes is no
        stop at a far sensor."""
        if not self.done and power(payload) != ON:
            self._fail(f"the power went {power(payload)}")

    def _on_traction(self, topic: str, payload: Payload) -> None:
        """After a speed, the first `0.0` is taken as the train standing at
        the far sensor: at once, or at the end of its braking."""
        under = self._under
        speed = desired_speed(payload)
        if under is None or under.phase != "driven" or speed is None:
            return
        if speed != 0.0:
            under.moved = True
        elif under.moved:
            under.phase, under.stood = "standing", self._clock.now

    def _on_pass(self, topic: str, payload: Payload) -> None:
        """A pass timed into the target: the run's measured speed."""
        under = self._under
        timed = timed_pass(payload)
        if (
            under is None
            or under.phase not in ("driven", "standing")
            or timed is None
            or timed.train != self._plan.train
            or timed.block != under.target
        ):
            return
        under.measured_kmh = kmh(timed.length / timed.seconds, self._plan.scale)

    def _measure(self, under: _Under) -> None:
        """The lever back to `0`, which ends the wait a train stopped at its
        far sensor is put in, and the row past the far sensor asked for. The
        run is held until the train stands in the target (`settle`): a test
        that ends before that keeps none for this stop."""
        self._lever(0)
        far = opposite_end(under.entry)
        sensors = self._plan.sensors
        try:
            row = self._rows.row(sensors[far], sensors[under.entry])
        except RowFailed as failed:
            self._fail(f"run {under.number}: no row past {far}: {failed}")
            return
        occupied = [point.mm for point in row.points if point.occupied]
        under.run = Run(
            run=under.number,
            block=under.target,
            end=far,
            direction="forward" if under.lever > 0 else "reverse",
            speed_kmh=self._plan.speed_kmh,
            stop_mm=max(occupied) if occupied else None,
            measured_kmh=under.measured_kmh,
            stopping_mm=self._plan.layout.stopping_at.get(far, 0),
            frame=row.frame,
        )
        under.phase = "arriving"

    def _arrived(self, target: str) -> bool:
        """Whether the train stands in `target`, facing in it."""
        allocation = kept_allocation(self._bus.last_values.get(ALLOCATION))
        facing = self._facing()
        return (
            allocation is not None
            and allocation.trains.get(self._plan.train) == target
            and facing is not None
            and block_of(facing) == target
        )

    # -- the throttle ---------------------------------------------------------

    def _facing(self) -> str | None:
        facing = kept_facing(self._bus.last_values.get(FACING))
        return facing.get(self._plan.train) if facing is not None else None

    def _lever(self, speed: float) -> None:
        self._bus.publish(
            THROTTLE_WANTED,
            {"train": self._plan.train, "speed": speed, "throttle": self._throttle},
        )

    def _fail(self, reason: str) -> None:
        """The test ended before its last run: the lever to `0`, then the
        release. In `automatic` the release stops no train, so the lever's
        `0` is what slows it, and `layout` then drives it as it does any
        train released there."""
        self.failed = reason
        self._lever(0)
        self._release()

    def _release(self) -> None:
        """The train let go of: in `manual` it is written `0.0` at once."""
        self._bus.publish(TAKE_WANTED, {"train": self._plan.train, "throttle": None})
        self.done = True


def _nothing(topic: str, payload: Payload) -> None:
    """What a row read out of `last_values` is subscribed with."""
