"""The figure of the speed profiles (`speed_profiles.py`): one row a
scenario, speed against where the train's front is and against time.

It needs matplotlib, which is a development dependency: only
`tc49 speed-profiles` imports this module.
"""

# matplotlib's stubs leave `**kwargs` untyped, so each call is partly unknown.
# pyright: reportUnknownMemberType=false

import itertools
from collections.abc import Callable
from pathlib import Path

import matplotlib
from matplotlib.axes import Axes
from matplotlib.figure import Figure

from tc49.bench.speed_profiles import (
    BLOCK_MM,
    GAP_MM,
    MAX_SPEED_KMH,
    SCALE,
    STEP_S,
    TRAIN_MM,
    Run,
    Sample,
)
from tc49.lib.roster import ACCELERATION_KMH_S, DECELERATION_KMH_S, FULL_POWER_PERCENT

SURFACE = "#ffffff"
INK = "#191919"
INK_2 = "#666666"
GRID = "#e6e6e6"
BAND = "#f3f3f3"
SPEED = "#257de0"
AHEAD = "#f47230"
ASPECT = {"stop": "#dc3c3d", "caution": "#fbb315", "clear": "#0aac23"}

RATE_KMH = 12.0
"""A stretch at one rate is named where the speed changes by this or more."""


def _styled(axes: Axes, top: float, ticks_to: float) -> None:
    axes.set_ylim(0, top)
    axes.set_facecolor(SURFACE)
    axes.grid(axis="y", color=GRID, linewidth=0.8)
    axes.set_axisbelow(True)
    for side in ("top", "right", "left"):
        axes.spines[side].set_visible(False)
    axes.spines["bottom"].set_color(INK_2)
    axes.tick_params(colors=INK_2, labelsize=8, length=3)
    axes.set_ylabel("km/h", color=INK_2, fontsize=8)
    axes.set_yticks([tick for tick in range(0, 200, 20) if tick <= ticks_to])


def _highest(run: Run) -> float:
    limits = [sample.limit for sample in run.samples if sample.limit is not None]
    speeds = [sample.speed for sample in run.samples]
    return max([*speeds, *run.ahead, *limits, 30.0])


def _dashed(axes: Axes, along: list[float], values: list[float]) -> None:
    """The speed limit or the lever: a dashed line that steps."""
    axes.step(
        along,
        values,
        where="post",
        color=INK_2,
        linewidth=1.0,
        linestyle=(0, (4, 3)),
    )


def _limit(sample: Sample) -> float:
    return sample.limit if sample.limit is not None else float("nan")


def _named(axes: Axes, begins: float, ends: float, top: float, name: str) -> None:
    """`name` under the aspect strip, in the middle of a stretch of the x
    axis."""
    axes.text(
        (begins + ends) / 2,
        top * 0.86,
        name,
        va="top",
        ha="center",
        color=INK_2,
        fontsize=8,
        linespacing=1.25,
    )


def _headed(
    axes: Axes,
    run: Run,
    top: float,
    where: Callable[[Sample], float],
    spans: dict[str, tuple[float, float]],
    transits: list[tuple[float, float]],
) -> None:
    """The top of a panel: a strip of the aspect of the far signal ahead of
    the front with each aspect named, and under it each block as a band with
    its name and the passing speed it gives, and each transit named. `where`
    is a sample's place on the x axis, `spans` each block's extent there and
    `transits` each transit's."""
    left, right = axes.get_xlim()
    wide = right - left
    for name, (entry, far) in spans.items():
        entry, far = max(entry, left), min(far, right)
        if far <= entry:
            continue
        axes.axvspan(entry, far, ymax=0.94, color=BAND, linewidth=0)
        if far - entry <= 0.06 * wide:
            continue
        label = f"block {name}"
        if name in run.passing and far - entry > 0.19 * wide:
            label += f"\npassing speed {run.passing[name]:g}"
        _named(axes, entry, far, top, label)
    for begins, ends in transits:
        begins, ends = max(begins, left), min(ends, right)
        if ends - begins > 0.05 * wide:
            _named(axes, begins, ends, top, "transit")
    for aspect, shown in itertools.groupby(run.samples, lambda sample: sample.aspect):
        stretch = list(shown)
        begins, ends = where(stretch[0]), where(stretch[-1])
        axes.fill_between(
            [begins, ends], top * 0.955, top, color=ASPECT[aspect], linewidth=0
        )
        if ends - begins > 0.05 * (right - left):
            axes.text(
                (begins + ends) / 2,
                top * 0.94,
                aspect,
                va="top",
                ha="center",
                color=INK,
                fontsize=8,
            )


def _against_distance(axes: Axes, run: Run) -> None:
    highest = _highest(run)
    top = highest * 1.5
    _styled(axes, top, highest)
    fronts = [sample.front for sample in run.samples]
    ends_in = max(far for entry, far in run.blocks.values() if entry <= fronts[-1])
    axes.set_xlim(fronts[0] - 60, max(fronts[-1], ends_in) + 80)
    transits = [
        (far, entry) for (_, far), (entry, _) in itertools.pairwise(run.blocks.values())
    ]
    _headed(axes, run, top, lambda sample: sample.front, run.blocks, transits)
    _dashed(axes, fronts, [_limit(sample) for sample in run.samples])
    axes.plot(
        fronts, [sample.speed for sample in run.samples], color=SPEED, linewidth=2
    )
    axes.set_xlabel("front of the train, mm along the line", color=INK_2, fontsize=8)


def _rates(axes: Axes, samples: list[Sample]) -> None:
    """Name the rate of each stretch where the speed changes at one rate by
    `RATE_KMH` or more."""
    points = samples[:: round(0.2 / STEP_S)]
    slopes = [
        (later.speed - earlier.speed) / (later.at - earlier.at)
        for earlier, later in itertools.pairwise(points)
    ]
    start = 0
    for at in range(1, len(slopes) + 1):
        first = slopes[start]
        if at < len(slopes) and abs(slopes[at] - first) <= max(0.4, 0.06 * abs(first)):
            continue
        begins, ends = points[start], points[at]
        if abs(first) > 0.5 and abs(ends.speed - begins.speed) >= RATE_KMH:
            axes.annotate(
                f"{first:+.1f}".removesuffix(".0").replace("-", "\u2212"),
                ((begins.at + ends.at) / 2, (begins.speed + ends.speed) / 2),
                textcoords="offset points",
                xytext=(6, 4) if first < 0 else (6, -11),
                color=INK,
                fontsize=8,
            )
        start = at


def _against_time(axes: Axes, run: Run) -> None:
    samples = run.samples
    times = [sample.at for sample in samples]
    speeds = [sample.speed for sample in samples]
    axes.set_xlim(0, times[-1])
    if run.throttle:
        top = max(speeds) * 1.35
        _styled(axes, top, top)
        _dashed(axes, times, [sample.lever for sample in samples])
        held = [sample.at for sample in samples if sample.braking]
        if held:
            axes.axvspan(held[0], held[-1], color=BAND, linewidth=0)
            axes.text(
                (held[0] + held[-1]) / 2,
                top * 0.97,
                "brake held",
                va="top",
                ha="center",
                color=INK,
                fontsize=8,
            )
    else:
        highest = _highest(run)
        top = highest * 1.5
        _styled(axes, top, highest)
        spans = {
            name: (run.passed[f"{name}.A"], run.passed.get(f"{name}.B", times[-1]))
            for name in run.blocks
            if f"{name}.A" in run.passed
        }
        transits = [
            (run.passed.get(f"{here}.B", 0.0), run.passed[f"{there}.A"])
            for here, there in itertools.pairwise(run.blocks)
            if f"{there}.A" in run.passed
        ]
        _headed(axes, run, top, lambda sample: sample.at, spans, transits)
        _dashed(axes, times, [_limit(sample) for sample in samples])
    if any(run.ahead):
        axes.plot(times, run.ahead, color=AHEAD, linewidth=2)
        axes.text(
            times[-1] * 0.3,
            max(run.ahead) + top * 0.02,
            "the train ahead",
            color=INK,
            fontsize=8,
        )
    axes.plot(times, speeds, color=SPEED, linewidth=2)
    _rates(axes, samples)
    axes.set_xlabel("seconds", color=INK_2, fontsize=8)


def _titled(axes: Axes, run: Run) -> None:
    axes.set_title(
        run.title, loc="left", color=INK, fontsize=11, fontweight="bold", pad=24
    )
    axes.text(0, 1.07, run.note, transform=axes.transAxes, color=INK_2, fontsize=9)


def draw(runs: list[Run], svg: Path, pdf: Path | None = None) -> None:
    """Write the figure of `runs` to `svg`, and to `pdf` where one is named.
    The same runs give the same bytes of `svg`."""
    driven = [run for run in runs if not run.throttle]
    by_throttle = [run for run in runs if run.throttle]
    rows = len(driven) + 1
    high = 3.1 * rows + 2.4
    figure = Figure(figsize=(15, high), facecolor=SURFACE)
    grid = figure.add_gridspec(
        rows, 2, hspace=0.72, wspace=0.12, top=1 - 2.9 / high, bottom=0.6 / high
    )
    figure.text(
        0.065,
        1 - 0.35 / high,
        "Speed of a train by situation, as layout drives it",
        ha="left",
        va="top",
        color=INK,
        fontsize=15,
        fontweight="bold",
    )
    figure.text(
        0.065,
        1 - 0.75 / high,
        "Blue: the speed written to the train.  Dashed grey: its speed limit"
        f" (1 to {len(driven)}) or the lever (the last row).\n"
        "Left: against where the train's front is.  Right: the same run"
        " against time, with each steady rate named in km/h per second.\n"
        "Strip at the top: the aspect of the far signal ahead of the front,"
        " red stop, amber caution, green clear.\n"
        "Grey band: the front is in that block, between its two sensors. "
        " White, named transit: the front is past one block's far sensor and"
        " short of the next block's entry sensor.\n"
        "Under amber or green the limit is the passing speed of the block"
        " whose far signal that is, in the block and in the transit before"
        " it.\n"
        "Under red it is the train's maximum speed, or the block's stopping"
        f" speed where that applies (3 and {len(driven)}).\n"
        f"Scale {SCALE}. Blocks {BLOCK_MM} mm, transits {GAP_MM} mm. Train"
        f" {TRAIN_MM} mm, maximum speed {MAX_SPEED_KMH:g} km/h, acceleration"
        f" {ACCELERATION_KMH_S:g} and deceleration {DECELERATION_KMH_S:g} km/h"
        f" per second, full power {FULL_POWER_PERCENT:g} %.",
        ha="left",
        va="top",
        color=INK_2,
        fontsize=9,
        linespacing=1.5,
    )
    for row, run in enumerate(driven):
        by_distance = figure.add_subplot(grid[row, 0])
        _against_distance(by_distance, run)
        _against_time(figure.add_subplot(grid[row, 1]), run)
        _titled(by_distance, run)
    for column, run in enumerate(by_throttle):
        axes = figure.add_subplot(grid[rows - 1, column])
        _against_time(axes, run)
        _titled(axes, run)
    # A date or a random id would change the bytes of an unchanged figure.
    with matplotlib.rc_context({"svg.hashsalt": "speed-profiles"}):
        figure.savefig(svg, metadata={"Date": None})
    if pdf is not None:
        figure.savefig(pdf, metadata={"CreationDate": None})
