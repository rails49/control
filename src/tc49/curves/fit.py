"""A locomotive's speed curve fitted to its measurements (GLOSSARY.md, **Speed
curve**; rails49/.github#90, #1534).

One curve per decoder, fitted over its measurements whatever their direction.
It is piecewise linear and rising, passes through speed 0 at fraction 0, and
ends at fraction 1. With no measurements it is the assumed line to `top_kmh`,
or to 250 km/h where that is None, at the installation's scale.

The measurements are fitted as follows. Each goes to its bin of fraction,
`fraction_bin` of `tc49.lib.decoders`, the bins the store keeps measurements
by: 0.05 wide, the last taking fraction 1. Each non-empty bin gives one
point, the mean of its fractions and of its speeds, weighted by its count. In
order of fraction, a point whose speed is not above the one before it is
pooled with it, the pool being the weighted mean of their fractions and of
their speeds, until the speeds rise strictly (pool adjacent violators).

Above the highest fitted point `(f, s)`, where `f` is under 1, the curve is
assumed fast: one more point at fraction 1, at the higher of the assumed top
speed and `s / f`, the line from the origin through the highest point. So a
locomotive asked for a speed above `s` runs slower than asked, never faster,
and each pass there moves the highest point up.
"""

import math
from collections.abc import Sequence

from tc49.lib.decoders import BINS, fraction_bin
from tc49.lib.settings import mm_per_s
from tc49.lib.speed_curve import ASSUMED_TOP_KMH, Points, SpeedCurve, assumed

type Point = tuple[float, float]
"""A fraction's magnitude and the speed measured at it, in mm/s."""


def fitted(
    addr: str,
    measured: Sequence[Point],
    top_kmh: float | None,
    scale: str,
) -> SpeedCurve:
    """The curve of the locomotive at `addr` from its measurements, in any
    order."""
    top_kmh = ASSUMED_TOP_KMH if top_kmh is None else top_kmh
    fitted_points = points(measured)
    if not fitted_points:
        return assumed(addr, scale, top_kmh)
    fraction, speed = fitted_points[-1]
    if fraction < 1:
        top = max(mm_per_s(top_kmh, scale), speed / fraction)
        fitted_points = (*fitted_points, (1.0, top))
    return SpeedCurve(addr, fitted_points, speed, len(measured), fitted_points[-1][1])


def points(measured: Sequence[Point]) -> Points:
    """The fitted points: empty where nothing is measured. A
    measurement with a fraction not above 0 or above 1, or a speed not above
    0, is left out."""
    bins: list[list[Point]] = [[] for _ in range(BINS)]
    for fraction, speed in measured:
        if 0 < fraction <= 1 and speed > 0:
            bins[fraction_bin(fraction)].append((fraction, speed))
    # Each pool is (weight, fraction, speed).
    pools: list[tuple[int, float, float]] = []
    for pooled in bins:
        if not pooled:
            continue
        pool = (
            len(pooled),
            math.fsum(f for f, _ in pooled) / len(pooled),
            math.fsum(s for _, s in pooled) / len(pooled),
        )
        while pools and pool[2] <= pools[-1][2]:
            pool = _pooled(pools.pop(), pool)
        pools.append(pool)
    return tuple((fraction, speed) for _, fraction, speed in pools)


def _pooled(
    first: tuple[int, float, float], second: tuple[int, float, float]
) -> tuple[int, float, float]:
    """Two pools as one: their weights added, their fractions and speeds
    averaged by weight."""
    weight = first[0] + second[0]
    return (
        weight,
        (first[0] * first[1] + second[0] * second[1]) / weight,
        (first[0] * first[2] + second[0] * second[2]) / weight,
    )
