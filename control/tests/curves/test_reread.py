"""The `curves` app reads the roster again for an address it has not got
(#2150, as ADR-0092 has the dispatcher and `layout` do).

The app is built on `roster()` of `tests/curves/test_curves.py`, which has a
locomotive at "11" only. The store's roster then gains a car at "3" and a
train of it, as a save in the stock view that does not build the railroad
again leaves it.
"""

from dataclasses import replace

from bus.bus import InProcessBus
from bus.clock import Clock
from bus.inventory import DecoderAction, SetupState
from rails49_testing.ports import free_port

from tc49.curves import Curves
from tc49.lib.decoder_setup import DECODER_WANTED, SetupRow, setup_row
from tc49.lib.decoder_setup import SETUP as SETUP_ROWS
from tc49.lib.documents import Documents
from tc49.lib.roster import LOCOMOTIVE, Car, Colour, Coupled, Roster, Train
from tests.curves.decoder import LENZ, WithDecoder
from tests.curves.test_curves import PASS_TIMED, Running, Store, roster, timed

SETUP = DecoderAction.SETUP
CURVE_3 = "tc49/curves/state/curve/3"


def with_car_3() -> Roster:
    """`roster()` with a locomotive at "3" and a train `local` of it."""
    built = roster()
    car = Car("new", LOCOMOTIVE, 100, addr="3")
    local = Train((Coupled(car),), colour=Colour.ORANGE)
    return replace(
        built,
        trains={**built.trains, "local": local},
        cars={**built.cars, "new": car},
    )


def test_a_setup_for_a_locomotive_added_after_the_build_starts() -> None:
    setting = WithDecoder({**LENZ, 1: 3})
    setting.store.stock = with_car_3()
    setting.running.heard.clear()

    setting.running.say(DECODER_WANTED, {"addr": "3", "action": "setup"})

    assert [topic for topic, _ in setting.running.heard][:1] == [CURVE_3]
    assert setting.rows[0] == SetupRow("3", SETUP, SetupState.RUNNING)
    assert setting.decoder.asked, "the setup asked nothing"


def test_an_address_the_build_has_reads_no_roster() -> None:
    setting = WithDecoder(LENZ)

    setting.wants("setup")

    assert setting.store.reads == 0


def test_an_address_the_read_does_not_find_ends_the_request_failed() -> None:
    setting = WithDecoder(LENZ)

    setting.running.say(DECODER_WANTED, {"addr": "3", "action": "setup"})

    assert setting.rows == [
        SetupRow(
            "3", SETUP, SetupState.FAILED, "no locomotive at address 3 in the roster"
        )
    ]
    assert setting.decoder.asked == []


def test_a_store_that_does_not_answer_ends_the_request_failed_after_one_try() -> None:
    """A real store client at a port nothing listens on: one attempt, no
    retry, so the bus loop goes on."""
    bus = InProcessBus(Clock())
    rows: list[SetupRow | None] = []
    retried: list[str] = []
    said: list[str] = []
    store = Documents(f"http://127.0.0.1:{free_port()}", log=retried.append)
    Curves(bus, roster(), {}, store, said.append)
    bus.subscribe(f"{SETUP_ROWS}/#", lambda _topic, p: rows.append(setup_row(p)))

    bus.publish(DECODER_WANTED, {"addr": "3", "action": "setup"})
    bus.drain()

    [row] = rows
    assert row is not None and row.state == SetupState.FAILED
    assert row.detail is not None and row.detail.startswith("reading the roster: ")
    assert retried == []
    assert any("not read again" in line for line in said), said


def test_a_pass_for_a_locomotive_added_after_the_build_is_kept() -> None:
    running = Running(Store())
    running.store.stock = with_car_3()
    running.heard.clear()

    running.say(PASS_TIMED, timed("3", 0.5))

    assert [addr for addr, _ in running.store.added] == ["3"]
    assert running.heard[-1][0] == CURVE_3
    running.say(DECODER_WANTED, {"addr": "3", "action": "setup"})
    assert running.store.reads == 1, "the setup read the roster again"
