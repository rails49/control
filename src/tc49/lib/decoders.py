"""The shape of a decoder's document, `decoders/<addr>.yaml` at the store
root: what the `curves` app has measured of the locomotive at one address,
and a person's assumed top speed (#1476).

The store checks each document with it, and the store's client reads the
store's answers with it, so the shape is here and not in either (ADR-0013).
A measurement is one timed pass: the magnitude of the fraction written, the
direction it was written in, and the speed the train ran at, in mm/s on the
track. The assumed top speed is in scale km/h and is used only while a
decoder has no measurement (GLOSSARY.md, **Speed curve**).
"""

import math
import re
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, cast

from tc49.lib.timetable import segment

TOP_SPEED_MAX_KMH = 500.0
"""The highest assumed top speed a person may set, in scale km/h."""

KEPT_PER_DIRECTION = 200
"""How many measurements a decoder keeps of each direction. A pass beyond it
drops the oldest of its direction."""

DIRECTIONS = ("forward", "reverse")
"""The direction a fraction was written in: `forward` for a positive one,
`reverse` for a negative one."""

_AT = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")

_MEASUREMENT_FIELDS = ("at", "fraction", "direction", "speed", "block", "cars")


@dataclass(frozen=True)
class Measurement:
    """One timed pass: when, the fraction's magnitude and direction, the
    speed in mm/s on the track, the block it was timed in, and the train's
    cars."""

    at: str
    fraction: float
    direction: str
    speed: float
    block: str
    cars: int

    def document(self) -> dict[str, object]:
        """The store's document."""
        return {
            "at": self.at,
            "fraction": self.fraction,
            "direction": self.direction,
            "speed": self.speed,
            "block": self.block,
            "cars": self.cars,
        }


@dataclass(frozen=True)
class Decoder:
    """What the store keeps of one decoder address: the assumed top speed, or
    None, and the measurements, newest last."""

    addr: str
    top_speed: float | None
    measurements: tuple[Measurement, ...]

    def document(self) -> dict[str, object]:
        """The store's document: `top_speed` only where there is one."""
        doc: dict[str, object] = {"addr": self.addr}
        if self.top_speed is not None:
            doc["top_speed"] = self.top_speed
        doc["measurements"] = [one.document() for one in self.measurements]
        return doc


def _number(value: object) -> bool:
    """Whether `value` is a finite number. A bool is not one."""
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(value)
    )


def measurement(doc: object) -> Measurement:
    """The `Measurement` a document says, or `ValueError` or `TypeError`
    naming the field: exactly `at`, `fraction`, `direction`, `speed`,
    `block` and `cars`, each as the contract has it."""
    if not isinstance(doc, dict):
        raise TypeError(
            "a measurement is a document of "
            + ", ".join(map(repr, _MEASUREMENT_FIELDS))
        )
    fields = cast(dict[str, Any], doc)
    if set(fields) != set(_MEASUREMENT_FIELDS):
        missing = sorted(set(_MEASUREMENT_FIELDS) - set(fields))
        extra = sorted(map(str, set(fields) - set(_MEASUREMENT_FIELDS)))
        raise ValueError(
            "a measurement has exactly "
            + ", ".join(map(repr, _MEASUREMENT_FIELDS))
            + f": missing {missing}, extra {extra}"
        )
    at = fields["at"]
    if not isinstance(at, str) or not _AT.fullmatch(at) or not _a_time(at):
        raise ValueError(f"measurement 'at' is {at!r}, not 'YYYY-MM-DDTHH:MM:SSZ'")
    fraction = fields["fraction"]
    if not _number(fraction) or not 0 < fraction <= 1:
        raise ValueError(
            f"measurement 'fraction' is {fraction!r}, not a number above 0"
            " and at most 1"
        )
    direction = fields["direction"]
    if direction not in DIRECTIONS:
        raise ValueError(
            f"measurement 'direction' is {direction!r}, not 'forward' or 'reverse'"
        )
    speed = fields["speed"]
    if not _number(speed) or not speed > 0:
        raise ValueError(
            f"measurement 'speed' is {speed!r}, not a number of mm/s above 0"
        )
    block = fields["block"]
    if not isinstance(block, str) or not block:
        raise ValueError(f"measurement 'block' is {block!r}, not a block's name")
    cars = fields["cars"]
    if isinstance(cars, bool) or not isinstance(cars, int) or cars < 1:
        raise ValueError(f"measurement 'cars' is {cars!r}, not a whole number from 1")
    return Measurement(at, float(fraction), direction, float(speed), block, cars)


def _a_time(at: str) -> bool:
    """Whether `at`, in the shape `_AT` holds, is a time that exists."""
    try:
        datetime.fromisoformat(at)
    except ValueError:
        return False
    return True


def top_speed(value: object) -> float | None:
    """`value` as an assumed top speed: None for None, or a number above 0
    and at most `TOP_SPEED_MAX_KMH`; anything else a `ValueError`."""
    if value is None:
        return None
    if not _number(value) or not 0 < cast(float, value) <= TOP_SPEED_MAX_KMH:
        raise ValueError(
            f"'top_speed' is {value!r}, not a number of km/h above 0 and at"
            f" most {TOP_SPEED_MAX_KMH:g}"
        )
    return float(cast(float, value))


def kept_decoder(doc: object, addr: str) -> Decoder:
    """The `Decoder` a store document filed under `addr` says, or
    `ValueError` or `TypeError` naming what is wrong: `addr` that is `addr`,
    `top_speed` where given, `measurements` each as `measurement` reads it
    and at most `KEPT_PER_DIRECTION` of each direction, and nothing else."""
    if not isinstance(doc, dict):
        raise TypeError(
            f"decoder '{addr}': a document of 'addr', 'top_speed' and 'measurements'"
        )
    fields = cast(dict[str, Any], doc)
    if (
        not {"addr", "measurements"}
        <= set(fields)
        <= {
            "addr",
            "top_speed",
            "measurements",
        }
    ):
        raise ValueError(
            f"decoder '{addr}' has 'addr', 'measurements' and may have"
            f" 'top_speed', not {sorted(map(str, fields))}"
        )
    if fields["addr"] != addr:
        raise ValueError(
            f"decoder '{addr}': 'addr' is {fields['addr']!r}, not its file's name"
        )
    listed = fields["measurements"]
    if not isinstance(listed, list):
        raise TypeError(f"decoder '{addr}': 'measurements' is a list")
    measurements = tuple(measurement(one) for one in cast(list[object], listed))
    for direction in DIRECTIONS:
        count = sum(one.direction == direction for one in measurements)
        if count > KEPT_PER_DIRECTION:
            raise ValueError(
                f"decoder '{addr}': {count} {direction} measurements, more"
                f" than {KEPT_PER_DIRECTION}"
            )
    return Decoder(addr, top_speed(fields.get("top_speed")), measurements)


def appended(decoder: Decoder, one: Measurement) -> Decoder:
    """`decoder` with `one` added last, and the oldest of its direction
    dropped while that direction holds more than `KEPT_PER_DIRECTION`."""
    measurements = [*decoder.measurements, one]
    over = sum(m.direction == one.direction for m in measurements) - KEPT_PER_DIRECTION
    kept: list[Measurement] = []
    for m in measurements:
        if over > 0 and m.direction == one.direction:
            over -= 1
            continue
        kept.append(m)
    return replace(decoder, measurements=tuple(kept))


def address(addr: str) -> str:
    """`addr` where it can be a file's name: not empty, with no `/` and no
    leading `.`. Any other is a `ValueError`."""
    return segment(addr, "the address")
