"""The `curves` app on the in-process bus (rails49/control#1478).

A `Curves` is built on a roster, the records read at the build and a store
client the test supplies, which records each measurement it is handed and
answers the record it holds for the address with the measurement added, as
the store does. The test reads the rows it publishes.

The roster is a train `freight` of a locomotive at `"11"`, a locomotive with
no address and a freight car at `"12"`.
"""

from datetime import UTC, datetime

from tc49.curves import Curves
from tc49.curves.fit import fitted
from tc49.lib.bus import InProcessBus, Payload
from tc49.lib.clock import Clock
from tc49.lib.decoders import Decoder, Measurement, appended
from tc49.lib.roster import LOCOMOTIVE, Car, Colour, Coupled, Roster, Train
from tc49.lib.speed_curve import SpeedCurve, assumed, speed_curve

NOW = datetime(2026, 12, 2, 20, 14, 5, tzinfo=UTC)
CURVES = "tc49/curves/state/curve/#"
PASS_TIMED = "tc49/layout/pass_timed"
SETTINGS = "tc49/layout/state/settings"


class Store:
    """The store client a test hands the app: the records it holds, by
    address, and every measurement it was handed. `refusing` is raised in
    place of a write."""

    def __init__(self, *held: Decoder) -> None:
        self.held = {one.addr: one for one in held}
        self.added: list[tuple[str, Measurement]] = []
        self.refusing: Exception | None = None

    def add_measurement(self, addr: str, one: Measurement) -> Decoder:
        if self.refusing is not None:
            raise self.refusing
        self.added.append((addr, one))
        self.held[addr] = appended(self.held.get(addr, Decoder(addr, None, ())), one)
        return self.held[addr]


def roster() -> Roster:
    """`freight`: a locomotive at "11", one with no address and a freight car
    at "12"."""
    cars = {
        "loco": Car("loco", LOCOMOTIVE, 100, addr="11"),
        "dummy": Car("dummy", LOCOMOTIVE, 100),
        "wagon": Car("wagon", "freight", 60, addr="12"),
    }
    train = Train(tuple(Coupled(car) for car in cars.values()), colour=Colour.ORANGE)
    return Roster("yard", {"freight": train}, cars)


class Running:
    """A `Curves` on an in-process bus, and every row it published since it
    was built, in order."""

    def __init__(
        self, store: Store, *read: Decoder, settings: Payload | None = None
    ) -> None:
        """`settings` is the row `tc49/layout/state/settings` the bus holds
        before the app is built, none unless given."""
        self.bus = InProcessBus(Clock())
        self.store = store
        self.said: list[str] = []
        self.heard: list[tuple[str, Payload]] = []
        self.bus.subscribe(CURVES, lambda topic, p: self.heard.append((topic, p)))
        if settings is not None:
            self.bus.publish(SETTINGS, settings)
            self.bus.drain()
        Curves(
            self.bus,
            roster(),
            {one.addr: one for one in read},
            store,
            self.said.append,
            now=lambda: NOW,
        )
        self.bus.drain()

    def say(self, topic: str, payload: Payload) -> None:
        self.bus.publish(topic, payload)
        self.bus.drain()

    def curves(self) -> list[tuple[str, SpeedCurve | None]]:
        return [(topic, speed_curve(payload)) for topic, payload in self.heard]


def test_with_no_records_each_locomotive_has_the_assumed_curve() -> None:
    running = Running(Store())
    assert running.curves() == [("tc49/curves/state/curve/11", assumed("11", "N"))]


def test_a_record_with_no_measurements_gives_its_top_speed() -> None:
    running = Running(Store(), Decoder("11", 120.0, ()))
    assert running.curves() == [
        ("tc49/curves/state/curve/11", assumed("11", "N", 120.0))
    ]


def test_a_record_with_measurements_gives_the_fitted_curve() -> None:
    read = Decoder(
        "11",
        None,
        (
            Measurement("2026-12-01T10:00:00Z", 0.5, "forward", 100.0, "b", 1),
            Measurement("2026-12-01T10:01:00Z", 0.3, "reverse", 50.0, "b", 1),
        ),
    )
    running = Running(Store(), read)
    expected = fitted("11", [(0.5, 100.0)], [(0.3, 50.0)], None, "N")
    assert running.curves() == [("tc49/curves/state/curve/11", expected)]


def timed(addr: str = "11", fraction: float = -0.3, **changed: object) -> Payload:
    """A pass `layout` timed: 1000 mm in 4 s through `b`, a train of 3 cars."""
    return {
        "train": "freight",
        "block": "b",
        "entry": "b.A",
        "seconds": 4.0,
        "length": 1000,
        "cars": 3,
        "addr": addr,
        "fraction": fraction,
        **changed,
    }


def test_a_pass_is_added_in_the_store_and_its_row_published_again() -> None:
    running = Running(Store())
    running.heard.clear()

    running.say(PASS_TIMED, timed())

    assert running.store.added == [
        ("11", Measurement("2026-12-02T20:14:05Z", 0.3, "reverse", 250.0, "b", 3))
    ]
    [(topic, curve)] = running.curves()
    assert topic == "tc49/curves/state/curve/11"
    assert curve is not None
    assert curve.measurements == 1
    assert curve.reverse == ((0.3, 250.0),)


def test_a_pass_for_an_address_with_no_row_publishes_one() -> None:
    running = Running(Store())
    running.heard.clear()

    running.say(PASS_TIMED, timed("7", 0.5))

    [(topic, curve)] = running.curves()
    assert topic == "tc49/curves/state/curve/7"
    assert curve is not None
    assert curve.forward == ((0.5, 250.0),)


def test_the_row_after_a_pass_is_fitted_from_the_stores_answer() -> None:
    """The store holds one measurement the build did not read."""
    earlier = Measurement("2026-12-01T10:00:00Z", 0.5, "forward", 100.0, "b", 1)
    running = Running(Store(Decoder("11", None, (earlier,))))
    running.heard.clear()

    running.say(PASS_TIMED, timed())

    [(_topic, curve)] = running.curves()
    assert curve is not None
    assert curve.measurements == 2


def test_a_write_the_store_refuses_is_said_and_publishes_nothing() -> None:
    running = Running(Store())
    running.heard.clear()
    running.store.refusing = ValueError("no")

    running.say(PASS_TIMED, timed())

    assert running.heard == []
    assert any("no" in line for line in running.said), running.said
    running.store.refusing = None
    running.say(PASS_TIMED, timed())
    assert len(running.heard) == 1, "the next pass was not handled"


def test_a_frame_that_does_not_read_writes_and_publishes_nothing() -> None:
    running = Running(Store())
    running.heard.clear()

    running.say(PASS_TIMED, timed(fraction=0))
    running.say(PASS_TIMED, timed(seconds="4"))

    assert running.store.added == []
    assert running.heard == []


def test_a_pass_under_1_s_writes_and_publishes_nothing() -> None:
    running = Running(Store())
    running.heard.clear()

    running.say(PASS_TIMED, timed(seconds=0.999))

    assert running.store.added == []
    assert running.heard == []


def test_a_pass_of_1_s_is_written_and_published() -> None:
    running = Running(Store())
    running.heard.clear()

    running.say(PASS_TIMED, timed(seconds=1.0))

    assert len(running.store.added) == 1
    assert len(running.heard) == 1


def test_a_new_scale_publishes_the_rows_again_at_it() -> None:
    running = Running(Store())
    running.heard.clear()

    running.say(SETTINGS, {"scale": "H0"})
    assert running.curves() == [("tc49/curves/state/curve/11", assumed("11", "H0"))]

    running.heard.clear()
    running.say(SETTINGS, {"scale": "H0"})
    running.say(SETTINGS, {"scale": 1})
    running.say(SETTINGS, {"speeds": {}})
    assert running.heard == []


def test_the_first_rows_are_at_the_scale_the_settings_row_already_says() -> None:
    running = Running(Store(), settings={"scale": "H0"})
    assert running.curves() == [("tc49/curves/state/curve/11", assumed("11", "H0"))]


def test_a_settings_row_with_no_scale_leaves_the_first_rows_at_n() -> None:
    running = Running(Store(), settings={"speeds": {}})
    assert running.curves() == [("tc49/curves/state/curve/11", assumed("11", "N"))]


def test_each_direction_keeps_its_last_200_passes() -> None:
    running = Running(Store())
    for _ in range(201):
        running.say(PASS_TIMED, timed(fraction=0.3))

    curve = running.curves()[-1][1]
    assert curve is not None
    assert curve.measurements == 200
