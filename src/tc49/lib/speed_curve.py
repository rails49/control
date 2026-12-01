"""A locomotive's speed curve: the row `tc49/curves/state/curve/<addr>`, one
per decoder address, which `curves` publishes and keeps (GLOSSARY.md,
**Speed curve**; rails49/.github#90).

A row holds the curve each way, `forward` for the way a positive
`wanted/traction` speed runs the decoder and `reverse` for the way a negative
one does. Each is a list of `[fraction, speed]` points, the fraction of the
locomotive's maximum above 0 and at most 1 and the speed in mm/s on the track,
both rising strictly from each point to the next. Beside them, `measurements`
counts what the curve was fitted from, both ways together, and `top` is the
speed at fraction 1, the lower of the two ways.

Reading a curve: fraction 0 is speed 0. Between two points, and between the
origin and the first point, the speed lies on the straight line joining them.
Above the last point it lies on the line from the origin through the last
point.

An address with no row reads as the assumed curve: one point each way, at
fraction 1 and 250 km/h at the installation's scale. Every decoder runs slower
than that at full speed, so a locomotive with no measurements runs slower than
asked, and its first stops fall short of the sensor.
"""

import math
from dataclasses import dataclass
from typing import cast

from tc49.lib.bus import Payload
from tc49.lib.roster import FORWARD
from tc49.lib.settings import mm_per_s

CURVE = "tc49/curves/state/curve"

ASSUMED_TOP_KMH = 250.0
"""The top speed, in scale km/h, an address with no measurements is assumed to
run at fraction 1."""

type Points = tuple[tuple[float, float], ...]
"""`(fraction, mm/s)` pairs, both rising from each to the next."""


def curve_topic(addr: str) -> str:
    """The row of the locomotive at `addr`."""
    return f"{CURVE}/{addr}"


@dataclass(frozen=True)
class SpeedCurve:
    """One row, read."""

    addr: str
    forward: Points
    reverse: Points
    measurements: int
    top: float


def speed_curve(payload: object) -> SpeedCurve | None:
    """The curve a row states, or None where it states none the contract
    allows. `top` is read as stated and not checked against the points."""
    if not isinstance(payload, dict):
        return None
    row = cast(dict[str, object], payload)
    addr = row.get("addr")
    forward = _points(row.get("forward"))
    reverse = _points(row.get("reverse"))
    measurements = row.get("measurements")
    top = _number(row.get("top"))
    if not isinstance(addr, str) or not addr or forward is None or reverse is None:
        return None
    if isinstance(measurements, bool) or not isinstance(measurements, int):
        return None
    if measurements < 0 or top is None or not top > 0:
        return None
    return SpeedCurve(addr, forward, reverse, measurements, top)


def _points(stated: object) -> Points | None:
    if not isinstance(stated, list) or not stated:
        return None
    points: list[tuple[float, float]] = []
    last = (0.0, 0.0)
    for point in cast(list[object], stated):
        if not isinstance(point, list) or len(cast(list[object], point)) != 2:
            return None
        fraction, speed = (_number(value) for value in cast(list[object], point))
        if fraction is None or speed is None:
            return None
        # The origin before the first point makes "above 0" one more rise.
        if not (last[0] < fraction <= 1 and last[1] < speed):
            return None
        last = (fraction, speed)
        points.append(last)
    return tuple(points)


def _number(stated: object) -> float | None:
    """A finite number, a boolean refused: JSON `true` is an `int` here."""
    if isinstance(stated, bool) or not isinstance(stated, (int, float)):
        return None
    if not math.isfinite(stated):
        return None
    return float(stated)


def said_curve(curve: SpeedCurve) -> Payload:
    """The row's payload without `at`, which the binding stamps."""
    return {
        "addr": curve.addr,
        "forward": [list(point) for point in curve.forward],
        "reverse": [list(point) for point in curve.reverse],
        "measurements": curve.measurements,
        "top": curve.top,
    }


def speed_at(points: Points, fraction: float) -> float:
    """mm/s at `fraction`, from 0 to 1."""
    last = (0.0, 0.0)
    for point in points:
        if fraction <= point[0]:
            return _between(last, point, fraction)
        last = point
    return fraction * last[1] / last[0]


def fraction_for(curve: SpeedCurve, speed: float, direction: str) -> float:
    """The fraction from 0 to 1 that gives `speed` mm/s, a magnitude, on the
    points of `direction`: 0 for no speed, 1 for a speed above the curve's at
    fraction 1."""
    if speed <= 0:
        return 0.0
    points = curve.forward if direction == FORWARD else curve.reverse
    last = (0.0, 0.0)
    for point in points:
        if speed <= point[1]:
            # The same line read the other way, speed to fraction.
            return _between((last[1], last[0]), (point[1], point[0]), speed)
        last = point
    return min(1.0, speed * last[0] / last[1])


def _between(start: tuple[float, float], end: tuple[float, float], x: float) -> float:
    """y at `x` on the line from `start` to `end`, each `(x, y)`."""
    return start[1] + (x - start[0]) * (end[1] - start[1]) / (end[0] - start[0])


def top_speed(forward: Points, reverse: Points) -> float:
    """mm/s at fraction 1, the lower of the two ways: a row's `top`."""
    return min(speed_at(forward, 1.0), speed_at(reverse, 1.0))


def assumed(addr: str, scale: str, top_kmh: float = ASSUMED_TOP_KMH) -> SpeedCurve:
    """The curve of an address with no measurements: `top_kmh` at fraction 1
    each way, at `scale`."""
    top = mm_per_s(top_kmh, scale)
    return SpeedCurve(addr, ((1.0, top),), ((1.0, top),), 0, top)
