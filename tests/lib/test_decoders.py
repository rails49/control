"""Tests of a decoder's document: what one locomotive has measured (#1476,
#1542)."""

import pytest

from tc49.lib.decoders import (
    Decoder,
    Measurement,
    address,
    appended,
    fraction_bin,
    kept_decoder,
    measurement,
)

PASS = {
    "at": "2026-12-02T20:14:05Z",
    "fraction": 0.3,
    "direction": "forward",
    "speed": 707.7,
    "block": "up_w",
    "entry": "up_w.A",
    "seconds": 2.402,
    "length": 1700,
    "cars": 4,
}


def timed(direction: str, second: int, fraction: float = 0.5) -> Measurement:
    return Measurement(
        f"2026-12-02T20:{second // 60:02d}:{second % 60:02d}Z",
        fraction,
        direction,
        100.0,
        "up_w",
        "up_w.B",
        2.0,
        200,
        3,
    )


def test_the_51st_of_a_bin_drops_that_bins_oldest_whatever_its_direction() -> None:
    other = tuple(timed("forward", s, 0.3) for s in range(3))
    directions = ("forward", "reverse")
    full = tuple(timed(directions[s % 2], s, 0.52) for s in range(3, 53))
    decoder = Decoder("11", other + full)

    newest = timed("forward", 3500, 0.54)
    after = appended(decoder, newest)

    assert after.measurements == other + full[1:] + (newest,)


def test_a_record_with_51_in_one_bin_is_refused() -> None:
    doc = Decoder("11", tuple(timed("forward", s) for s in range(51))).document()
    with pytest.raises(ValueError, match="51"):
        kept_decoder(doc, "11")


def test_a_record_with_50_in_each_of_two_bins_reads() -> None:
    measurements = tuple(timed("forward", s, 0.5) for s in range(50)) + tuple(
        timed("reverse", s, 0.9) for s in range(50, 100)
    )
    doc = Decoder("11", measurements).document()
    assert kept_decoder(doc, "11").measurements == measurements


@pytest.mark.parametrize(
    ("fraction", "expected"),
    [(0.01, 0), (0.05, 1), (0.15, 3), (0.35, 7), (0.6, 12), (0.7, 14), (0.95, 19)],
)
def test_a_fraction_falls_in_the_bin_of_its_twentieth(
    fraction: float, expected: int
) -> None:
    assert fraction_bin(fraction) == expected


def test_fraction_1_falls_in_the_last_bin_with_095() -> None:
    assert fraction_bin(1.0) == fraction_bin(0.95) == 19


def test_a_bin_under_50_keeps_every_measurement() -> None:
    decoder = Decoder("11", (timed("forward", 0),))
    after = appended(decoder, timed("reverse", 1))
    assert after == Decoder("11", (timed("forward", 0), timed("reverse", 1)))


@pytest.mark.parametrize(
    "decoder",
    [
        Decoder("11", ()),
        Decoder("3", (timed("forward", 0), timed("reverse", 1))),
    ],
)
def test_a_decoder_reads_back_from_its_document(decoder: Decoder) -> None:
    assert kept_decoder(decoder.document(), decoder.addr) == decoder


def test_a_document_of_addr_and_measurements_reads() -> None:
    doc = {"addr": "11", "measurements": [PASS]}
    assert kept_decoder(doc, "11") == Decoder("11", (measurement(PASS),))


@pytest.mark.parametrize("extra", [{"top_speed": 120}, {"x": 1}])
def test_a_document_with_another_field_is_refused(extra: dict[str, object]) -> None:
    """The refusal names the two fields a document has."""
    with pytest.raises(ValueError, match="'addr' and 'measurements'"):
        kept_decoder({"addr": "11", **extra, "measurements": []}, "11")


def test_a_document_missing_a_field_is_refused() -> None:
    with pytest.raises(ValueError, match="'addr' and 'measurements'"):
        kept_decoder({"addr": "11"}, "11")


def test_the_document_has_its_keys_in_the_contracts_order() -> None:
    doc = Decoder("11", (measurement(PASS),)).document()
    assert list(doc) == ["addr", "measurements"]
    assert doc["measurements"] == [PASS]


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
        ({"entry": "up_e.A"}, "entry"),
        ({"entry": "up_w"}, "entry"),
        ({"entry": "up_w.C"}, "entry"),
        ({"seconds": 0}, "seconds"),
        ({"seconds": -1.0}, "seconds"),
        ({"seconds": float("inf")}, "seconds"),
        ({"seconds": float("nan")}, "seconds"),
        ({"seconds": True}, "seconds"),
        ({"seconds": "2"}, "seconds"),
        ({"length": 0}, "length"),
        ({"length": 1700.0}, "length"),
        ({"length": 1700.5}, "length"),
        ({"length": True}, "length"),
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


def test_a_measurement_reads_back_from_its_document() -> None:
    one = measurement(PASS)
    assert (one.entry, one.seconds, one.length) == ("up_w.A", 2.402, 1700)
    assert one.document() == PASS
    assert list(one.document()) == list(PASS)


@pytest.mark.parametrize("addr", ["", "a/b", ".x"])
def test_an_address_that_cannot_be_a_file_name_is_refused(addr: str) -> None:
    with pytest.raises(ValueError):
        address(addr)


def test_an_address_is_itself() -> None:
    assert address("11") == "11"
