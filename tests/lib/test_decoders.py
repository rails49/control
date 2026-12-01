"""Tests of a decoder's document: what one locomotive has measured, and a
person's assumed top speed (#1476)."""

import pytest

from tc49.lib.decoders import (
    KEPT_PER_DIRECTION,
    Decoder,
    Measurement,
    address,
    appended,
    kept_decoder,
    measurement,
)

PASS = {
    "at": "2026-12-02T20:14:05Z",
    "fraction": 0.3,
    "direction": "forward",
    "speed": 70.8,
    "block": "up_w",
    "cars": 4,
}


def timed(direction: str, second: int) -> Measurement:
    return Measurement(
        f"2026-12-02T20:{second // 60:02d}:{second % 60:02d}Z",
        0.5,
        direction,
        100.0,
        "up_w",
        3,
    )


def test_appended_keeps_200_of_a_direction_and_leaves_the_other_alone() -> None:
    reverse = tuple(timed("reverse", s) for s in range(3))
    forward = tuple(timed("forward", s) for s in range(3, 3 + KEPT_PER_DIRECTION))
    decoder = Decoder("11", None, reverse + forward)

    newest = timed("forward", 3500)
    after = appended(decoder, newest)

    assert KEPT_PER_DIRECTION == 200
    assert after.measurements == reverse + forward[1:] + (newest,)


def test_a_direction_under_200_keeps_every_measurement() -> None:
    decoder = Decoder("11", 120.0, (timed("forward", 0),))
    after = appended(decoder, timed("reverse", 1))
    assert after == Decoder("11", 120.0, (timed("forward", 0), timed("reverse", 1)))


@pytest.mark.parametrize(
    "decoder",
    [
        Decoder("11", None, ()),
        Decoder("11", 120.0, ()),
        Decoder("3", 80.5, (timed("forward", 0), timed("reverse", 1))),
    ],
)
def test_a_decoder_reads_back_from_its_document(decoder: Decoder) -> None:
    assert kept_decoder(decoder.document(), decoder.addr) == decoder


def test_the_document_has_its_keys_in_the_contracts_order() -> None:
    doc = Decoder("11", 120.0, (measurement(PASS),)).document()
    assert list(doc) == ["addr", "top_speed", "measurements"]
    assert doc["measurements"] == [PASS]
    assert list(Decoder("11", None, ()).document()) == ["addr", "measurements"]


def test_a_document_filed_under_another_address_is_refused() -> None:
    with pytest.raises(ValueError, match="'12'"):
        kept_decoder({"addr": "13", "measurements": []}, "12")


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"at": "yesterday"}, "at"),
        ({"fraction": 0}, "fraction"),
        ({"fraction": 1.5}, "fraction"),
        ({"fraction": True}, "fraction"),
        ({"direction": "up"}, "direction"),
        ({"speed": 0}, "speed"),
        ({"speed": float("inf")}, "speed"),
        ({"block": ""}, "block"),
        ({"cars": 0}, "cars"),
        ({"cars": 2.0}, "cars"),
        ({"extra": 1}, "extra"),
    ],
)
def test_a_measurement_the_contract_refuses_names_the_field(
    change: dict[str, object], field: str
) -> None:
    with pytest.raises((ValueError, TypeError), match=field):
        measurement({**PASS, **change})


@pytest.mark.parametrize("missing", sorted(PASS))
def test_a_measurement_missing_a_field_names_it(missing: str) -> None:
    doc = {key: value for key, value in PASS.items() if key != missing}
    with pytest.raises((ValueError, TypeError), match=missing):
        measurement(doc)


@pytest.mark.parametrize("addr", ["", "a/b", ".x"])
def test_an_address_that_cannot_be_a_file_name_is_refused(addr: str) -> None:
    with pytest.raises(ValueError):
        address(addr)


def test_an_address_is_itself() -> None:
    assert address("11") == "11"
