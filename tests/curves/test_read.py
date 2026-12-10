"""The `curves` app's decoder read on the in-process bus (#1621).

A `WithDecoder` builds the app with a pretend decoder on its bus, as
`tests/curves/test_setup.py` does. A read is `(cv, None)` in `asks()`.
"""

from datetime import timedelta

import pytest

from tc49.lib.decoder_setup import Difference, SetupRow, setup_topic
from tc49.lib.decoders import Decoder, Measurement
from tc49.lib.inventory import PROGRAMMING, DecoderAction, SetupState
from tests.curves.decoder import LENZ, NO_ACK, WithDecoder
from tests.curves.test_curves import NOW

READ = DecoderAction.READ
DONE = SetupState.DONE
FAILED = SetupState.FAILED
RUNNING = SetupRow("11", READ, SetupState.RUNNING)

ONE = Measurement(
    "2026-12-01T10:00:00Z", 0.5, "forward", 100.0, "b", "b.A", 2.0, 200, 1
)
SET = Decoder(
    "11",
    (ONE,),
    "lenz-silver-plus-mini",
    {2: 1, 3: 0, 4: 0, 5: 255, 6: 128, 29: 10, 51: 0},
    "2026-12-01T10:00:30Z",
)
NINE_READS = [(cv, None) for cv in (29, 1, 2, 3, 4, 5, 6, 29, 51)]


def test_a_decoder_as_its_record_says_has_no_difference() -> None:
    setting = WithDecoder({**LENZ, 5: 255, 6: 128}, SET)

    setting.wants("read")

    assert setting.asks() == NINE_READS
    assert setting.rows == [RUNNING, SetupRow("11", READ, DONE, None, ())]
    done = setting.running.bus.last_values[setup_topic("11")]
    assert done["differs"] == []
    assert "detail" not in done


def test_the_cvs_that_differ_are_on_the_done_row_sorted_by_cv() -> None:
    setting = WithDecoder(LENZ, SET)

    setting.wants("read")

    assert setting.asks() == NINE_READS
    assert setting.rows == [
        RUNNING,
        SetupRow(
            "11", READ, DONE, None, (Difference(5, 255, 150), Difference(6, 128, 48))
        ),
    ]


@pytest.mark.parametrize(
    "cvs", [{**LENZ, 5: 255, 6: 128}, LENZ], ids=["the same", "different"]
)
def test_a_read_writes_nothing(cvs: dict[int, int]) -> None:
    setting = WithDecoder(cvs, SET)
    setting.running.heard.clear()

    setting.wants("read")

    assert setting.store.put == []
    assert setting.store.held["11"] == SET
    assert setting.running.heard == []
    assert setting.decoder.cvs == cvs
    for request in setting.decoder.asked:
        assert (request.track, request.addr, request.value) == (
            PROGRAMMING,
            None,
            None,
        )


def test_the_wrong_address_fails_after_two_reads() -> None:
    setting = WithDecoder({**LENZ, 1: 3}, SET)

    setting.wants("read")

    assert setting.rows[-1] == SetupRow(
        "11", READ, FAILED, "the decoder on the programming track has address 3, not 11"
    )
    assert setting.asks() == [(29, None), (1, None)]
    assert "differs" not in setting.running.bus.last_values[setup_topic("11")]


@pytest.mark.parametrize(
    "held", [(), (Decoder("11", (ONE,)),)], ids=["no record", "no cvs"]
)
def test_a_decoder_that_is_not_set_fails_and_nothing_is_asked(
    held: tuple[Decoder, ...],
) -> None:
    setting = WithDecoder(LENZ, *held)

    setting.wants("read")

    assert setting.rows == [
        RUNNING,
        SetupRow("11", READ, FAILED, "the decoder is not set"),
    ]
    assert setting.decoder.asked == []


@pytest.mark.parametrize(
    ("n", "step"), [(0, "reading CV 29"), (4, "reading CV 4")], ids=["29", "4"]
)
def test_a_failed_answer_ends_the_read(n: int, step: str) -> None:
    setting = WithDecoder(LENZ, SET)
    setting.decoder.failing = {n: NO_ACK}

    setting.wants("read")

    assert setting.rows[-1] == SetupRow(
        "11", READ, FAILED, f"{step}: no acknowledgement from the decoder"
    )
    assert len(setting.decoder.asked) == n + 1
    assert "differs" not in setting.running.bus.last_values[setup_topic("11")]


def test_no_answer_within_15_s_ends_the_read() -> None:
    setting = WithDecoder(LENZ, SET)
    setting.decoder.silent = {4}
    running = setting.running
    setting.wants("read")
    assert setting.rows == [RUNNING]

    running.now = NOW + timedelta(seconds=15)
    running.app.tick()
    running.bus.drain()

    assert setting.rows[-1] == SetupRow(
        "11", READ, FAILED, "reading CV 4: no answer within 15 s"
    )


def test_a_request_while_a_read_runs_is_dropped() -> None:
    setting = WithDecoder(LENZ, SET)
    setting.decoder.silent = {0}
    setting.wants("read")

    setting.wants("setup")

    assert setting.rows == [RUNNING]
    assert len(setting.decoder.asked) == 1


def test_the_end_of_a_read_is_said_on_the_log() -> None:
    setting = WithDecoder({**LENZ, 5: 255, 6: 128}, SET)

    setting.wants("read")

    assert "read of '11' done" in setting.running.said
