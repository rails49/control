"""`tc49/layout/state/speeds`: each train's speed now, its maximum speed,
the rates in force and its full-power speed, one entry for each train
`layout` holds a position for (#1565, #1576).

Run on the line of `test_arrival.py`, a throttle holding the train `rated`
standing in `w` with its nose to `w.B`, its locomotive's rates and maximum
speed as each test gives them (`test_momentum.py`).
"""

from tc49.lib.bus import Payload
from tc49.lib.inventory import MANUAL
from tests.layout.railroad import (
    BENCH_DOWN_KMH_S,
    BENCH_MAX_KMH,
    BENCH_UP_KMH_S,
    NEVER_SILENT_S,
    SPEEDS,
    gives,
    heard,
    leads,
    removed,
    stand,
    turns,
    wired,
)
from tests.layout.test_arrival import Rig
from tests.layout.test_momentum import car, passes, rated, rated_roster


def now(rig: Rig) -> Payload:
    """The row as retained now, its stamp left out."""
    return rig.bus.last_values[SPEEDS]["speeds"]  # type: ignore[return-value]


def test_a_standing_train_has_speed_0_its_maximum_speed_rates_and_full_power() -> None:
    """Its locomotive's full-power speed is 25 % of 80 km/h."""
    rig = rated(car("3", up=20, down=40, maximum=80, full_power=25))

    assert now(rig) == {
        "rated": {
            "speed": 0.0,
            "maximum": 80,
            "acceleration": 20,
            "deceleration": 40,
            "full_power_speed": 20,
        }
    }


def test_each_step_of_a_change_of_speed_is_said_rounded_to_a_tenth() -> None:
    """At 12.3 km/h per second the steps are 0.615, 1.845 and 3.075 km/h."""
    rig = rated(car("3", up=12.3))
    seen = heard(rig.bus, SPEEDS)

    turns(rig.bus, rig.train, 60)
    passes(rig, 0.2)

    assert [row["speeds"]["rated"]["speed"] for _topic, row in seen] == [
        0.0,
        0.6,
        1.8,
        3.1,
    ]


def test_the_speed_is_positive_the_way_the_train_faces_whichever_end_leads() -> None:
    """A lever's speed, signed as the lever signs it: the train leading with
    its rear runs positive with its lever positive, and the other way."""
    for leading in ("head", "rear"):
        for lever in (20, -20):
            rig = rated(car("3"))
            leads(rig.bus, {"rated": "w.A-to-B"}, {"rated": leading})

            turns(rig.bus, rig.train, lever)
            passes(rig, 2.0)

            assert now(rig)["rated"]["speed"] == lever


def test_a_train_of_two_locomotives_has_the_lower_of_each() -> None:
    """Car 3 gains 30 km/h per second up to 20 km/h, 25 % of 80, and car 4
    20 up to 60 km/h, 50 % of 120: the train gains 20 up to 30 km/h."""
    rig = rated(
        car("3", up=30, down=40, maximum=80, full_power=25),
        car("4", up=20, down=60, maximum=120, full_power=50),
    )

    assert now(rig)["rated"] == {
        "speed": 0.0,
        "maximum": 80,
        "acceleration": 20,
        "deceleration": 40,
        "full_power_speed": 30,
    }


def test_a_train_with_no_locomotive_has_the_default_full_power_speed() -> None:
    """33 % of 60 km/h. Its car's stated full-power speed is not a
    locomotive's, and counts for nothing."""
    rig = rated(car("3", "passenger", maximum=80, full_power=25))

    assert now(rig)["rated"]["full_power_speed"] == 19.8


def test_a_roster_read_again_says_the_full_power_speed_it_reads() -> None:
    """The train was made in the stock view after the build, its locomotive
    at 50 % of 80 km/h: its placement says 40, not the 26.4 km/h of the
    default 33 %."""
    bus, _app, _clock = wired(
        driving=MANUAL,
        reread=lambda: rated_roster(car("3", maximum=80, full_power=50)),
        sensor_silence_s=NEVER_SILENT_S,
    )

    stand(bus, "rated", "up_w")

    speeds: Payload = bus.last_values[SPEEDS]["speeds"]  # type: ignore[assignment]
    assert speeds["rated"]["full_power_speed"] == 40


def test_a_stop_at_once_says_0_at_once() -> None:
    rig = rated(car("3", full_power=100))
    turns(rig.bus, rig.train, 60)
    passes(rig, 1.0)
    assert now(rig)["rated"]["speed"] == 31.5

    gives(rig.bus, rig.train)

    assert now(rig)["rated"]["speed"] == 0.0


def test_a_train_placed_has_an_entry_and_a_train_removed_has_none() -> None:
    """The bench's `single` stands in `w`; its `topped` is placed in `y`."""
    rig = Rig(MANUAL)
    bench = {
        "speed": 0.0,
        "maximum": BENCH_MAX_KMH,
        "acceleration": BENCH_UP_KMH_S,
        "deceleration": BENCH_DOWN_KMH_S,
        "full_power_speed": BENCH_MAX_KMH,
    }

    stand(rig.bus, "topped", "y")
    assert now(rig) == {"single": bench, "topped": bench}

    removed(rig.bus, "single")
    assert now(rig) == {"topped": bench}

    removed(rig.bus, "topped")
    assert now(rig) == {}
