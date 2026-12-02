"""A locomotive's speed curve fitted to its measurements (GLOSSARY.md, **Speed
curve**; rails49/.github#90).

The curve each way is piecewise linear and rising, and passes through speed 0
at fraction 0. Above its highest point it is the line from the origin through
that point. A direction with no measurements takes the other direction's
curve. With none either way, the curve is the assumed line to `top_kmh`, or to
250 km/h where that is None, at the installation's scale.

One direction is fitted as follows. Each measurement goes to a bin of fraction
`BIN` wide, the last bin taking fraction 1. Each non-empty bin gives one point,
the mean of its fractions and of its speeds, weighted by its count. In order of
fraction, a point whose speed is not above the one before it is pooled with
it, the pool being the weighted mean of their fractions and of their speeds,
until the speeds rise strictly (pool adjacent violators).
"""

import math
from collections.abc import Sequence

from tc49.lib.speed_curve import Points, SpeedCurve, assumed, top_speed

type Point = tuple[float, float]
"""A fraction's magnitude and the speed measured at it, in mm/s."""

_BINS = 20

BIN = 1 / _BINS
"""The width of fraction in which measurements are pooled: 0.05."""


def fitted(
    addr: str,
    forward: Sequence[Point],
    reverse: Sequence[Point],
    top_kmh: float | None,
    scale: str,
) -> SpeedCurve:
    """The curve of the locomotive at `addr` from its measurements each way,
    in any order."""
    forward_points = points(forward)
    reverse_points = points(reverse)
    if not forward_points and not reverse_points:
        return (
            assumed(addr, scale) if top_kmh is None else assumed(addr, scale, top_kmh)
        )
    forward_points = forward_points or reverse_points
    reverse_points = reverse_points or forward_points
    return SpeedCurve(
        addr,
        forward_points,
        reverse_points,
        len(forward) + len(reverse),
        top_speed(forward_points, reverse_points),
    )


def points(measured: Sequence[Point]) -> Points:
    """The fit of one direction: empty where nothing is measured. A
    measurement with a fraction not above 0 or above 1, or a speed not above
    0, is left out."""
    bins: list[list[Point]] = [[] for _ in range(_BINS)]
    for fraction, speed in measured:
        if 0 < fraction <= 1 and speed > 0:
            bins[min(int(fraction / BIN), _BINS - 1)].append((fraction, speed))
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
