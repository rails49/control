"""A train's speed changes under momentum: the cases the system tests are too
coarse for (`tests/system/test_momentum.py`, rails49/.github#90).

Run on the line of `test_arrival.py`, a train standing in `w` with its nose to
`w.B` and every far end showing `clear`, so a move at 60 km/h runs at 60. No
curve row is published unless a test says so, so each row is the km/h over
the 250 km/h assumed at full. The tests of a start from standstill publish
rows, and read each write back off the row's points.
"""

from tc49.lib.bus import InProcessBus
from tc49.lib.inventory import AUTOMATIC, MANUAL
from tc49.lib.roster import (
    ACCELERATION_KMH_S,
    DECELERATION_KMH_S,
    LOCOMOTIVE,
    MAX_SPEED_KMH,
    Car,
    Colour,
    Coupled,
    Roster,
    Train,
)
from tc49.lib.settings import kmh as to_kmh
from tc49.lib.settings import mm_per_s
from tc49.lib.speed_curve import Points, SpeedCurve, curve_topic, said_curve, speed_at
from tests.layout.railroad import (
    SETTINGS_WANTED,
    SPEEDS,
    THROTTLE,
    gives,
    reads,
    removed,
    runs,
    settle,
    stand,
    takes,
    tunes,
    turns,
)
from tests.layout.test_arrival import ENTRY, FAR, Rig


def kmh(rig: Rig) -> list[float]:
    """Every speed written since the rig was built or last cleared, in scale
    km/h."""
    return [round(speed * 250, 6) for _addr, speed in rig.wrote()]


def passes(rig: Rig, seconds: float) -> None:
    runs(rig.bus, rig.app, rig.clock, seconds)


def starting(driving: str = AUTOMATIC) -> Rig:
    """The train a second into its start towards 60 km/h, at 10.5 km/h, what
    was written so far taken out. In `manual` a throttle holds it, and the
    lever asks the 60."""
    rig = Rig(driving)
    if driving == MANUAL:
        takes(rig.bus, rig.train)
        turns(rig.bus, rig.train, 60)
    else:
        rig.crosses()
    passes(rig, 1.0)
    assert kmh(rig)[-1] == 10.5
    rig.takes_out()
    return rig


# -- a stop made at once ends a change of speed --------------------------------


def test_both_sensors_going_unknown_stops_a_train_at_once_as_its_speed_changes() -> (
    None
):
    rig = starting()

    reads(rig.bus, ENTRY, "unknown", "a test")
    reads(rig.bus, FAR, "unknown", "a test")
    settle(rig.bus, rig.app, rig.clock, after=0.3)

    assert kmh(rig)[-1] == 0.0
    rig.takes_out()
    passes(rig, 1.0)
    assert kmh(rig) == []


def test_the_overdue_stop_is_at_once_as_the_speed_changes() -> None:
    rig = Rig()
    rig.bus.publish(SETTINGS_WANTED, {"arrival_allowance": 5})
    rig.bus.drain()
    rig.crosses()
    passes(rig, 4.9)
    assert kmh(rig)[-1] == 49.5

    settle(rig.bus, rig.app, rig.clock, after=0.2)

    assert kmh(rig)[-1] == 0.0
    rig.takes_out()
    passes(rig, 1.0)
    assert kmh(rig) == []


def test_a_release_in_manual_stops_a_train_at_once_as_its_speed_changes() -> None:
    rig = starting(MANUAL)

    gives(rig.bus, rig.train)

    assert kmh(rig) == [0.0]
    passes(rig, 1.0)
    assert kmh(rig) == [0.0]


def test_a_removal_stops_a_train_at_once_as_its_speed_changes() -> None:
    rig = starting()

    removed(rig.bus, rig.train)

    assert kmh(rig) == [0.0]
    passes(rig, 1.0)
    assert kmh(rig) == [0.0]


# -- what is asked, and when the next step comes -------------------------------


def test_a_further_move_at_the_speed_the_train_runs_at_writes_nothing() -> None:
    rig = Rig()
    rig.crosses("x", 20)
    passes(rig, 2.0)
    assert kmh(rig)[-1] == 20.0
    rig.takes_out()

    rig.crosses("y", 20)
    passes(rig, 1.0)

    assert kmh(rig) == []


def test_a_train_released_while_slowing_the_other_way_goes_through_0() -> None:
    """A person backs the train at 30 km/h inside its move into `x`, returns
    the lever to `0` and lets go half a second later, the train still slowing.
    It is taken up as a standing train is: given its grant's 60 km/h from the
    speed it has, down to `0.0` and then up the grant's way."""
    rig = Rig()
    takes(rig.bus, rig.train)
    rig.crosses()
    turns(rig.bus, rig.train, -30)
    passes(rig, 3.0)
    assert kmh(rig)[-1] == -30.0
    turns(rig.bus, rig.train, 0)
    passes(rig, 0.5)
    assert kmh(rig)[-6:] == [-29.25, -27.75, -26.25, -24.75, -23.25, -21.75]
    rig.takes_out()

    gives(rig.bus, rig.train)
    assert kmh(rig) == []

    passes(rig, 1.5)
    slowing = [-(20.25 - 1.5 * step) for step in range(14)]
    assert kmh(rig) == [*slowing, 0.0]
    passes(rig, 6.0)
    assert kmh(rig) == [*slowing, 0.0, *(float(step) for step in range(1, 61))]
    passes(rig, 1.0)
    assert len(kmh(rig)) == 75


def test_a_placement_in_the_turn_a_trains_speed_passes_0_stops_it() -> None:
    """A person backs the train at 3 km/h inside its move into `x`, returns
    the lever to `0` and lets go. The train is taken up towards its grant's
    30 km/h the other way, through `0.0`. A hand puts it down in `w` in the
    turn of that `0.0`: its move is forgotten, and it is given no speed."""
    rig = Rig()
    takes(rig.bus, rig.train)
    rig.crosses("x", 30)
    turns(rig.bus, rig.train, -3)
    passes(rig, 1.0)
    turns(rig.bus, rig.train, 0)
    gives(rig.bus, rig.train)
    passes(rig, 0.2)
    assert kmh(rig)[-3:] == [-2.25, -0.75, 0.0]
    rig.takes_out()

    stand(rig.bus, rig.train, "w")

    assert kmh(rig) == [0.0]
    passes(rig, 2.0)
    assert kmh(rig) == [0.0]


def test_a_lower_speed_asked_on_the_way_up_is_stepped_to_when_the_step_was_due() -> (
    None
):
    """Going up to 30 km/h, the train is at 5.5 when the lever asks 2: nothing
    is written in that turn, and the next step, a tenth of a second after the
    last, goes down at 15 km/h per second."""
    rig = Rig(MANUAL)
    takes(rig.bus, rig.train)
    turns(rig.bus, rig.train, 30)
    passes(rig, 0.5)
    assert kmh(rig)[-1] == 5.5
    rig.takes_out()

    settle(rig.bus, rig.app, rig.clock, after=0.05)
    turns(rig.bus, rig.train, 2)
    assert kmh(rig) == []
    settle(rig.bus, rig.app, rig.clock, after=0.04)
    assert kmh(rig) == []

    settle(rig.bus, rig.app, rig.clock, after=0.02)
    assert kmh(rig) == [4.0]
    passes(rig, 1.0)
    assert kmh(rig) == [4.0, 2.5, 2.0]


def test_a_higher_speed_asked_on_the_way_down_is_stepped_to_at_the_rate_up() -> None:
    rig = Rig(MANUAL)
    takes(rig.bus, rig.train)
    turns(rig.bus, rig.train, 20)
    passes(rig, 2.0)
    turns(rig.bus, rig.train, 0)
    passes(rig, 0.2)
    assert kmh(rig)[-3:] == [19.25, 17.75, 16.25]
    rig.takes_out()

    turns(rig.bus, rig.train, 18.5)
    assert kmh(rig) == []

    passes(rig, 1.0)
    assert kmh(rig) == [17.25, 18.25, 18.5]


def test_a_held_train_slowing_to_its_levers_0_at_its_far_sensor_waits_for_no_0() -> (
    None
):
    """The far sensor stops it at once. Its lever is at `0` already, so the
    next frame drives it (#1421)."""
    rig = Rig(MANUAL)
    takes(rig.bus, rig.train)
    rig.crosses()
    turns(rig.bus, rig.train, 20)
    passes(rig, 2.0)
    turns(rig.bus, rig.train, 0)
    passes(rig, 0.2)
    assert kmh(rig)[-1] == 16.25
    rig.takes_out()

    reads(rig.bus, ENTRY, "occupied")
    reads(rig.bus, FAR, "occupied")
    assert kmh(rig) == [0.0]

    turns(rig.bus, rig.train, 10)
    assert kmh(rig) == [0.0, 0.5]


# -- a start from standstill goes to the lowest speed measured -----------------


def starts_at(first_kmh: float) -> Points:
    """A curve whose first point is at fraction 0.1 and `first_kmh`, rising
    to 250 km/h at full, in N."""
    return ((0.1, mm_per_s(first_kmh, "N")), (1.0, mm_per_s(250, "N")))


def has_curve(
    bus: InProcessBus, addr: str, points: Points, measured: bool = True
) -> None:
    """`curves` saying the row of the locomotive at `addr`, with `measured`
    at its top or without it."""
    top = points[-1][1]
    row = SpeedCurve(addr, points, top if measured else None, 1, top)
    bus.publish(curve_topic(addr), said_curve(row))
    bus.drain()


def on_curve(rig: Rig, points: Points) -> list[float]:
    """Every speed written since last cleared, read back off `points` as
    scale km/h, to three places."""
    return [
        round(to_kmh(speed_at(points, abs(fraction)), "N"), 3)
        * (1 if fraction >= 0 else -1)
        for _addr, fraction in rig.wrote()
    ]


def test_a_start_from_standstill_goes_first_to_the_lowest_speed_measured() -> None:
    rig = Rig()
    has_curve(rig.bus, "3", starts_at(20))

    rig.crosses("x", 60)
    passes(rig, 1.0)

    assert on_curve(rig, starts_at(20))[:4] == [20.0, 21.0, 22.0, 23.0]


def test_a_start_asked_below_the_lowest_speed_measured_goes_to_the_speed_asked() -> (
    None
):
    rig = Rig()
    has_curve(rig.bus, "3", starts_at(20))

    rig.crosses("x", 10)
    passes(rig, 1.0)

    assert on_curve(rig, starts_at(20)) == [10.0]


def test_a_train_of_two_locomotives_starts_at_the_higher_lowest_speed() -> None:
    """Car 4 is coupled `reverse`, so it is written the other sign."""
    rig = Rig(train="topped")
    has_curve(rig.bus, "8", starts_at(15))
    has_curve(rig.bus, "4", starts_at(20))

    rig.crosses("x", 60)

    assert rig.wrote() == [
        ("8", round(0.1 + 0.9 * 5 / 235, 6)),
        ("4", -0.1),
    ]


def test_a_train_with_no_curve_row_starts_with_a_half_step() -> None:
    rig = Rig()

    rig.crosses("x", 60)

    assert kmh(rig) == [0.5]


def test_a_train_whose_row_has_no_measured_starts_with_a_half_step() -> None:
    rig = Rig()
    has_curve(rig.bus, "3", starts_at(20), measured=False)

    rig.crosses("x", 60)

    assert on_curve(rig, starts_at(20)) == [0.5]


def test_a_measured_curve_on_a_car_that_is_no_locomotive_does_not_raise_the_start() -> (
    None
):
    """Car 4 is an addressed passenger car. Its curve's 20 km/h counts for
    nothing, and locomotive 3 starts with a half step of the default 30 km/h
    per second."""
    rig = rated(car("3"), car("4", "passenger"))
    has_curve(rig.bus, "4", starts_at(20))

    turns(rig.bus, rig.train, 60)

    assert [round(speed * 250, 6) for addr, speed in rig.wrote() if addr == "3"] == [
        1.5
    ]


def test_a_lever_from_0_goes_first_to_the_lowest_speed_measured() -> None:
    rig = Rig(MANUAL)
    has_curve(rig.bus, "3", starts_at(20))
    takes(rig.bus, rig.train)

    turns(rig.bus, rig.train, 60)
    passes(rig, 0.3)

    assert on_curve(rig, starts_at(20)) == [20.0, 21.0, 22.0, 23.0]


def test_a_start_after_a_change_of_direction_through_0_goes_to_the_lowest_speed() -> (
    None
):
    """A person backs the train at 30 km/h inside its move into `x`, returns
    the lever to `0` and lets go while it still slows. It is taken up towards
    its grant's 60 km/h the other way: down to `0.0`, then the lowest speed
    measured."""
    rig = Rig()
    has_curve(rig.bus, "3", starts_at(20))
    takes(rig.bus, rig.train)
    rig.crosses()
    turns(rig.bus, rig.train, -30)
    passes(rig, 2.0)
    assert on_curve(rig, starts_at(20))[:2] == [-20.0, -21.0]
    assert on_curve(rig, starts_at(20))[-1] == -30.0
    turns(rig.bus, rig.train, 0)
    passes(rig, 0.5)
    rig.takes_out()

    gives(rig.bus, rig.train)
    passes(rig, 2.0)

    written = on_curve(rig, starts_at(20))
    assert written[written.index(0.0) + 1 :][:3] == [20.0, 21.0, 22.0]


# -- a train's rates are its locomotives' --------------------------------------


def car(
    addr: str,
    kind: str = LOCOMOTIVE,
    up: float = ACCELERATION_KMH_S,
    down: float = DECELERATION_KMH_S,
    maximum: float = MAX_SPEED_KMH,
) -> Car:
    """A car at `addr` with `up` and `down`, in km/h per second, and its
    `maximum` speed, in km/h: the roster's defaults where not given, as for a
    car whose model states none."""
    return Car(
        "rated",
        kind,
        600,
        addr=addr,
        acceleration=up,
        deceleration=down,
        max_speed=maximum,
    )


def rated_roster(*cars: Car) -> Roster:
    """A roster of one train, `rated`, made up of `cars`, each coupled
    forward."""
    train = Train(tuple(Coupled(each) for each in cars), colour=Colour.ORANGE)
    return Roster("rated", {"rated": train})


def rated(*cars: Car) -> Rig:
    """A throttle holding the train `rated_roster` makes up of `cars`."""
    rig = Rig(MANUAL, train="rated", roster=rated_roster(*cars))
    takes(rig.bus, rig.train)
    return rig


def ramps(rig: Rig) -> tuple[list[float], list[float]]:
    """The first three speeds written to car 3 as the lever takes the train
    from standstill to 60 km/h, and the first three as it brings it back to
    0."""

    def written() -> list[float]:
        return [round(speed * 250, 6) for addr, speed in rig.takes_out() if addr == "3"]

    turns(rig.bus, rig.train, 60)
    passes(rig, 0.2)
    up = written()
    passes(rig, 4.0)
    assert written()[-1] == 60.0
    turns(rig.bus, rig.train, 0)
    passes(rig, 0.2)
    return up, written()


def test_a_train_speeds_up_and_slows_down_at_its_locomotives_rates() -> None:
    assert ramps(rated(car("3", up=20, down=40))) == (
        [1.0, 3.0, 5.0],
        [58.0, 54.0, 50.0],
    )


def test_a_train_of_two_locomotives_takes_the_lower_of_each_rate() -> None:
    rig = rated(car("3", up=30, down=40), car("4", up=20, down=60))

    assert ramps(rig) == ([1.0, 3.0, 5.0], [58.0, 54.0, 50.0])


def test_a_train_whose_locomotives_state_no_rates_runs_at_the_defaults() -> None:
    assert ramps(rated(car("3"), car("4"))) == (
        [1.5, 4.5, 7.5],
        [57.75, 53.25, 48.75],
    )


def test_a_train_with_no_locomotive_runs_at_the_defaults() -> None:
    """Its cars' stated rates are not a locomotive's, and count for
    nothing."""
    rig = rated(car("3", "passenger", up=20, down=40))

    assert ramps(rig) == ([1.5, 4.5, 7.5], [57.75, 53.25, 48.75])


# -- under a grant a train runs no faster than its maximum speed ----------------


TOP_40: Points = ((0.1, mm_per_s(4, "N")), (1.0, mm_per_s(40, "N")))
"""A curve whose top speed is 40 km/h, in N."""


def granted(maximum: float, far_clear: bool = True) -> Rig:
    """`layout` driving a train whose locomotive's maximum speed is
    `maximum`, standing in `w`, with `caution` at 40 km/h."""
    rig = Rig(
        train="rated",
        far_clear=far_clear,
        roster=rated_roster(car("3", maximum=maximum)),
    )
    rig.bus.publish(SETTINGS_WANTED, {"speeds": {"caution": 40}})
    rig.bus.drain()
    return rig


def test_a_grant_at_clear_runs_a_train_at_its_maximum_speed_where_lower() -> None:
    rig = granted(50)

    rig.crosses("x", 80)
    passes(rig, 5.0)

    assert kmh(rig)[-1] == 50.0


def test_a_grant_at_clear_runs_a_train_at_clear_below_its_maximum_speed() -> None:
    rig = granted(120)

    rig.crosses("x", 80)
    passes(rig, 5.0)

    assert kmh(rig)[-1] == 80.0


def test_a_grant_at_clear_runs_a_train_at_its_top_speed_below_both() -> None:
    for maximum in (50, 120):
        rig = granted(maximum)
        has_curve(rig.bus, "3", TOP_40, measured=False)

        rig.crosses("x", 80)
        passes(rig, 5.0)

        assert on_curve(rig, TOP_40)[-1] == 40.0


def test_a_grant_at_caution_runs_a_train_at_its_maximum_speed_where_lower() -> None:
    rig = granted(30)

    rig.crosses("x", 40)
    passes(rig, 5.0)

    assert kmh(rig)[-1] == 30.0


def test_the_caution_drop_goes_to_the_maximum_speed_where_lower() -> None:
    """A person drives the train at 80 km/h inside its move at `clear` and
    lets go, so it keeps the 80, its far end at `stop`. Its head entering
    `x` drops it to 30, not to `caution`'s 40."""
    rig = granted(30, far_clear=False)
    takes(rig.bus, rig.train)
    rig.crosses("x", 80)
    turns(rig.bus, rig.train, 80)
    rig.runs(5.0)
    gives(rig.bus, rig.train)
    assert kmh(rig)[-1] == 80.0
    rig.takes_out()

    reads(rig.bus, ENTRY, "occupied")
    rig.runs(5.0)

    assert kmh(rig)[-1] == 30.0


# -- a throttle tunes its train's rates -----------------------------------------


def said_rates(rig: Rig) -> tuple[float, float]:
    """The acceleration and deceleration `state/speeds` says for `rated`."""
    row = rig.bus.last_values[SPEEDS]["speeds"]["rated"]  # type: ignore[index]
    return row["acceleration"], row["deceleration"]  # type: ignore[index]


def on_the_way_up() -> Rig:
    """A throttle holding `rated`, at 20 km/h per second up and 40 down,
    three steps into a start towards 60 km/h, what was written taken out."""
    rig = rated(car("3", up=20, down=40))
    turns(rig.bus, rig.train, 60)
    passes(rig, 0.2)
    assert [round(speed * 250, 6) for _addr, speed in rig.takes_out()] == [
        1.0,
        3.0,
        5.0,
    ]
    return rig


def test_a_tuned_rate_applies_from_the_next_step_of_a_change_under_way() -> None:
    rig = on_the_way_up()

    tunes(rig.bus, rig.train, 10, 30)
    passes(rig, 0.2)

    assert kmh(rig) == [6.0, 7.0]
    assert said_rates(rig) == (10, 30)


def test_a_tuned_deceleration_applies_to_a_slowing_under_way() -> None:
    rig = rated(car("3", up=20, down=40))
    turns(rig.bus, rig.train, 60)
    passes(rig, 4.0)
    turns(rig.bus, rig.train, 0)
    rig.takes_out()

    tunes(rig.bus, rig.train, 20, 10)
    passes(rig, 0.2)

    assert kmh(rig) == [57.0, 56.0]


def test_a_tuning_from_another_throttle_or_out_of_range_changes_nothing() -> None:
    """A rate of 0 or over 500 km/h per second is out of range."""
    dropped: list[tuple[float, float, str]] = [
        (10, 30, "t-2"),
        (0, 30, THROTTLE),
        (10, 0, THROTTLE),
        (501, 30, THROTTLE),
        (10, 501, THROTTLE),
    ]
    for up, down, throttle in dropped:
        rig = on_the_way_up()

        tunes(rig.bus, rig.train, up, down, throttle)
        passes(rig, 0.2)

        assert kmh(rig) == [7.0, 9.0], (up, down, throttle)
        assert said_rates(rig) == (20, 40)


def test_a_tuning_of_a_train_no_throttle_holds_changes_nothing() -> None:
    rig = rated(car("3", up=20, down=40))
    gives(rig.bus, rig.train)

    tunes(rig.bus, rig.train, 10, 30)
    takes(rig.bus, rig.train)
    rig.takes_out()

    assert ramps(rig) == ([1.0, 3.0, 5.0], [58.0, 54.0, 50.0])
    assert said_rates(rig) == (20, 40)


def test_a_release_brings_the_train_back_to_its_locomotives_rates() -> None:
    """Released by its throttle or by a panel, which send the same `null`, or
    by its throttle taking another train."""
    for release in ("gives", "takes another"):
        rig = rated(car("3", up=20, down=40))
        tunes(rig.bus, rig.train, 10, 30)
        assert said_rates(rig) == (10, 30)

        if release == "gives":
            gives(rig.bus, rig.train)
        else:
            takes(rig.bus, "other")

        assert said_rates(rig) == (20, 40), release
        takes(rig.bus, rig.train)
        rig.takes_out()
        assert ramps(rig) == ([1.0, 3.0, 5.0], [58.0, 54.0, 50.0]), release
