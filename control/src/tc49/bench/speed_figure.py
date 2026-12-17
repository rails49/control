"""The figure of the speed profiles (`speed_profiles.py`): one row a
scenario, speed against where the train's front is and against time. Each
panel names the numbers that act in it, and a key in the header lists them
with where each is set.

It needs matplotlib, which is a development dependency: only
`tc49 speed-profiles` imports this module.
"""

# matplotlib's stubs leave `**kwargs` untyped, so each call is partly unknown.
# pyright: reportUnknownMemberType=false

import itertools
from collections.abc import Callable
from pathlib import Path
from typing import Literal

import matplotlib
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.patheffects import withStroke

from tc49.bench.speed_profiles import (
    ACCELERATION_KMH_S,
    BLOCK_MM,
    DECELERATION_KMH_S,
    MAX_SPEED_KMH,
    SCALE,
    STEP_S,
    TRAIN_MM,
    TRANSIT_MM,
    Run,
    Sample,
)

# Read a number of `momentum` as `momentum.<NAME>` at each draw and never
# import the name: a run is driven with the value held there.
from tc49.layout import momentum
from tc49.lib.layout import FAR, STOPPING_SPEED_KMH
from tc49.lib.roster import FULL_POWER_PERCENT

SURFACE = "#ffffff"
INK = "#191919"
INK_2 = "#666666"
GRID = "#e6e6e6"
BAND = "#f3f3f3"
SPEED = "#257de0"
AHEAD = "#f47230"
ASPECT = {"stop": "#dc3c3d", "caution": "#fbb315", "clear": "#0aac23"}

HEADROOM = 1.65
"""A panel `layout` drives is this many times as high as its highest speed.
The strip, the names of the blocks and a name on the limit stand above it."""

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


def _label(
    axes: Axes,
    name: str,
    at: tuple[float, float],
    offset: tuple[float, float],
    ha: str = "left",
    va: str = "baseline",
    color: str = INK_2,
    covers: bool = False,
) -> None:
    """`name` beside the point `at`, `offset` points from it. With `covers`
    it hides what it stands on."""
    axes.annotate(
        name,
        at,
        textcoords="offset points",
        xytext=offset,
        ha=ha,
        va=va,
        color=color,
        fontsize=8,
        path_effects=[withStroke(linewidth=3, foreground=SURFACE)] if covers else None,
    )


CHARACTER_PT = 5.0
"""The width `_free` takes a character of a label to have, in points."""

Place = tuple[float, float, Literal["left", "right"]]
"""Where a label stands beside its point: the offset of its baseline's near
end, in points, and `left` where it reads away from the point to the right,
`right` where it ends at the point."""


def _free(
    axes: Axes,
    name: str,
    at: tuple[float, float],
    place: Place,
    curve: list[tuple[float, float]],
    after: float | None = None,
) -> bool:
    """Whether `name` at `place` beside `at` covers no point of `curve` and no
    name already in the panel, and stays inside the panel's sides and bottom,
    and right of `after` on the x axis where that is given."""
    per_pixel = 72 / axes.figure.dpi
    taken = [text.get_window_extent() for text in axes.texts]

    def along(x: float) -> float:
        return float(axes.transData.transform((x, 0))[0]) * per_pixel

    left, right = axes.get_xlim()
    across, up, ha = place
    wide = CHARACTER_PT * len(name)
    begins = along(at[0]) + across - (wide if ha == "right" else 0)
    low = float(axes.transData.transform(at)[1]) * per_pixel + up - 3
    return (
        along(left if after is None else after) <= begins
        and begins + wide <= along(right)
        and low >= float(axes.transAxes.transform((0, 0))[1]) * per_pixel
        and not any(
            begins < x * per_pixel < begins + wide and low < y * per_pixel < low + 12
            for x, y in axes.transData.transform(curve).tolist()
        )
        and not any(
            box.x0 * per_pixel < begins + wide
            and begins < box.x1 * per_pixel
            and box.y0 * per_pixel < low + 12
            and low < box.y1 * per_pixel
            for box in taken
        )
    )


def _placed(
    axes: Axes,
    name: str,
    at: tuple[float, float],
    places: list[Place],
    curve: list[tuple[float, float]],
) -> None:
    """`name` beside `at`, at the first of `places` that is free of `curve`
    (`_free`). Where none is, at the first, hiding what it stands on."""
    free = [place for place in places if _free(axes, name, at, place, curve)]
    across, up, ha = (free or places)[0]
    _label(axes, name, at, (across, up), ha=ha, color=INK, covers=not free)


def _given_lines(given: dict[str, float | str]) -> list[str]:
    """What a scenario gives a block, as its band names it, a line each."""
    return [
        words.format(given[field])
        for field, words in (
            ("length", "length {} mm"),
            ("passing_speed", "passing speed {}"),
            ("stopping_speed", "stopping speed {}"),
            ("stop_position", "{}"),
        )
        if field in given
    ]


def _limit_name(limit: float, run: Run) -> str | None:
    """The limit's name and value, None where it equals none or more than one
    of the train's maximum speed, a passing speed and a stopping speed of the
    run's blocks."""
    names = [
        name
        for name, values in (
            ("maximum speed", [run.maximum]),
            (
                "passing speed",
                [given.get("passing_speed") for given in run.given.values()],
            ),
            ("stopping speed", run.stopping.values()),
        )
        if limit in values
    ]
    return f"{names[0]} {limit:g}" if len(names) == 1 else None


def _curve(run: Run, where: Callable[[Sample], float]) -> list[tuple[float, float]]:
    """The train's speed against `where`, a sample's place on the x axis."""
    return [(where(sample), sample.speed) for sample in run.samples]


def _limits(axes: Axes, run: Run, where: Callable[[Sample], float]) -> None:
    """Name each stretch of the limit above its end, or else below it, where
    the name fits in the stretch clear of the train's speed and of the other
    names. `where` is a sample's place on the x axis."""
    curve = _curve(run, where)
    for limit, shown in itertools.groupby(run.samples, lambda sample: sample.limit):
        stretch = list(shown)
        begins, ends = where(stretch[0]), where(stretch[-1])
        name = None if limit is None else _limit_name(limit, run)
        if limit is None or name is None:
            continue
        places: list[Place] = [(-3, 3, "right"), (-3, -11, "right")]
        for place in places:
            if _free(axes, name, (ends, limit), place, curve, after=begins):
                _label(axes, name, (ends, limit), place[:2], ha="right")
                break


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
    its name and what the scenario gives it, and each transit named. A name is
    left out where its stretch is too narrow for it. `where` is a sample's place
    on the x axis, `spans` each block's extent there and `transits` each
    transit's."""
    left, right = axes.get_xlim()
    wide = right - left
    for name, (entry, far) in spans.items():
        entry, far = max(entry, left), min(far, right)
        if far <= entry:
            continue
        axes.axvspan(entry, far, ymax=0.94, color=BAND, linewidth=0)
        if far - entry <= 0.06 * wide:
            continue
        lines = _given_lines(run.given[name]) if far - entry > 0.15 * wide else []
        _named(axes, entry, far, top, "\n".join([f"block {name}", *lines]))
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


def _line(axes: Axes, begins: float, ends: float, value: float) -> None:
    """A thin line at `value` over a stretch of the x axis."""
    axes.plot([begins, ends], [value, value], color=INK_2, linewidth=0.6)


def _full_power(axes: Axes, run: Run, where: Callable[[Sample], float]) -> None:
    """A tick where the train first gains speed through its full-power speed.
    `where` is a sample's place on the x axis."""
    speed = run.full_power / 100 * run.maximum
    for earlier, later in itertools.pairwise(run.samples):
        if earlier.speed < speed <= later.speed:
            at = (where(later), speed)
            axes.plot(*at, marker="+", markersize=7, color=INK)
            _placed(
                axes,
                f"full-power speed {speed:g}",
                at,
                [(6, -3, "left"), (-6, 3, "right")],
                _curve(run, where),
            )
            return


def _extent(run: Run) -> tuple[float, float]:
    """Where a distance panel of `run` alone begins and ends, in mm along the
    line."""
    first, last = run.samples[0].front, run.samples[-1].front
    ends_in = max(far for entry, far in run.blocks.values() if entry <= last)
    return first, max(last, ends_in)


def _against_distance(axes: Axes, run: Run, extent: tuple[float, float]) -> None:
    """`extent` is where the panel begins and ends, in mm along the line,
    without its margins."""
    highest = _highest(run)
    top = highest * HEADROOM
    _styled(axes, top, highest)
    fronts = [sample.front for sample in run.samples]
    axes.set_xlim(extent[0] - 60, extent[1] + 80)
    transits = [
        (far, entry) for (_, far), (entry, _) in itertools.pairwise(run.blocks.values())
    ]
    _headed(axes, run, top, lambda sample: sample.front, run.blocks, transits)
    _dashed(axes, fronts, [_limit(sample) for sample in run.samples])
    if run.far_stop is not None:
        creep = momentum.CREEP_SPEED_KMH
        entry, far = run.blocks[run.far_stop]
        point = entry + momentum.creep_point(far - entry)
        _line(axes, entry, far, creep)
        _label(
            axes, f"creep speed {creep:g}", (entry, creep), (-3, 0), "right", "center"
        )
        axes.plot([point, point], [0, creep], color=INK_2, linewidth=0.6)
        _label(axes, "creep point", (point, creep), (-3, -2), "right", "top")
    axes.plot(
        fronts, [sample.speed for sample in run.samples], color=SPEED, linewidth=2
    )
    _full_power(axes, run, lambda sample: sample.front)
    _limits(axes, run, lambda sample: sample.front)
    axes.set_xlabel("front of the train, mm along the line", color=INK_2, fontsize=8)


def rate_name(rate: float, run: Run) -> str:
    """A steady rate as the figure names it: the number, and the name of the
    one number that gives it. The train's acceleration and deceleration can
    give it, and under a throttle also the coasting rate and shunting's two
    rates. The bare number where none or more than one does."""
    given = [("acceleration", run.acceleration), ("deceleration", -run.deceleration)]
    if run.throttle:
        given += [
            ("coasting", -momentum.COASTING_RATE_KMH_S),
            ("shunting", momentum.SHUNTING_ACCELERATION_KMH_S),
            ("shunting", -momentum.SHUNTING_DECELERATION_KMH_S),
        ]
    names = [name for name, value in given if abs(rate - value) < 0.05]
    number = f"{rate:+.1f}".removesuffix(".0").replace("-", "\u2212")
    return f"{number} {names[0]}" if len(names) == 1 else number


def _rates(axes: Axes, run: Run) -> None:
    """Name the rate of each stretch where the speed changes at one rate by
    `RATE_KMH` or more."""
    curve = _curve(run, lambda sample: sample.at)
    points = run.samples[:: round(0.2 / STEP_S)]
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
            _placed(
                axes,
                rate_name(first, run),
                ((begins.at + ends.at) / 2, (begins.speed + ends.speed) / 2),
                (
                    [(6, 4, "left"), (-6, -11, "right")]
                    if first < 0
                    else [(6, -11, "left"), (-6, 4, "right"), (6, -3, "left")]
                ),
                curve,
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
        shunted = [sample.at for sample in samples if sample.shunting]
        if shunted:
            shunting = momentum.SHUNTING_SPEED_KMH
            _line(axes, shunted[0], shunted[-1], shunting)
            _label(axes, f"shunting speed {shunting:g}", (shunted[0], shunting), (3, 3))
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
        top = highest * HEADROOM
        _styled(axes, top, highest)
        spans = {
            name: (
                run.passed.get(f"{name}.A", 0.0),
                run.passed.get(f"{name}.B", times[-1]),
            )
            for name in run.blocks
            if f"{name}.A" in run.passed or f"{name}.B" in run.passed
        }
        transits = [
            (run.passed.get(f"{here}.B", 0.0), run.passed[f"{there}.A"])
            for here, there in itertools.pairwise(run.blocks)
            if f"{there}.A" in run.passed
        ]
        _headed(axes, run, top, lambda sample: sample.at, spans, transits)
        _dashed(axes, times, [_limit(sample) for sample in samples])
        if run.far_stop is not None:
            creep = momentum.CREEP_SPEED_KMH
            entered, stopped = spans[run.far_stop]
            _line(axes, entered, stopped, creep)
            _label(
                axes,
                f"creep speed {creep:g}",
                (stopped, creep),
                (-3, -2),
                "right",
                "top",
            )
    if any(run.ahead):
        axes.plot(times, run.ahead, color=AHEAD, linewidth=2)
        axes.text(
            times[-1] * 0.25,
            max(run.ahead) + top * 0.02,
            "the train ahead",
            color=INK,
            fontsize=8,
        )
    axes.plot(times, speeds, color=SPEED, linewidth=2)
    _rates(axes, run)
    _full_power(axes, run, lambda sample: sample.at)
    if not run.throttle:
        _limits(axes, run, lambda sample: sample.at)
    axes.set_xlabel("seconds", color=INK_2, fontsize=8)


def _titled(axes: Axes, run: Run) -> None:
    axes.set_title(
        run.title, loc="left", color=INK, fontsize=11, fontweight="bold", pad=24
    )
    axes.text(0, 1.07, run.note, transform=axes.transAxes, color=INK_2, fontsize=9)


def key() -> list[tuple[str, str]]:
    """Each place a number of the figure is set, to the numbers set there
    with their values: speeds in scale km/h, rates in scale km/h per
    second."""
    return [
        (
            "a block's properties",
            (
                f"passing speed none, stopping speed {STOPPING_SPEED_KMH:g}, stop"
                f" position {FAR}, unless the scenario says"
            ),
        ),
        (
            "the Stock view",
            (
                f"acceleration {ACCELERATION_KMH_S:g}, deceleration"
                f" {DECELERATION_KMH_S:g}, maximum speed {MAX_SPEED_KMH:g}, full"
                f" power {FULL_POWER_PERCENT:g} %"
            ),
        ),
        ("settings", f"scale {SCALE}"),
        (
            "fixed",
            (
                f"creep speed {momentum.CREEP_SPEED_KMH:g}, creep point"
                f" {momentum.CREEP_DISTANCE_MM:g} mm and"
                f" {momentum.CREEP_PART * 100:g} % of the block before the far"
                f" sensor, coasting rate {momentum.COASTING_RATE_KMH_S:g},"
                f" shunting speed {momentum.SHUNTING_SPEED_KMH:g}, shunting's"
                f" acceleration {momentum.SHUNTING_ACCELERATION_KMH_S:g} and"
                f" deceleration {momentum.SHUNTING_DECELERATION_KMH_S:g}"
            ),
        ),
        (
            "the example",
            (
                f"blocks {BLOCK_MM} mm and transits {TRANSIT_MM} mm unless the"
                f" scenario says, train {TRAIN_MM} mm"
            ),
        ),
    ]


LINE_IN = 0.1875
"""The height of a line of the header, in inches."""


def _header(figure: Figure, high: float, driven: int) -> None:
    """The title, what the figure's parts mean, and the key. `high` is the
    figure's height in inches and `driven` the number of runs `layout`
    drives."""

    def line(across: float, down: float, words: str, color: str = INK_2) -> None:
        figure.text(across, 1 - down / high, words, color=color, fontsize=9)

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
    legend = [
        (
            "Blue: the speed written to the train.  Dashed grey: its speed limit"
            f" (1 to {driven}) or the lever (the last row).  Thin grey: a number"
            " that acts in the panel, with its name and value."
        ),
        (
            "Left: against where the train's front is.  Right: the same run"
            " against time, with each steady rate named in km/h per second.  A"
            " rate with no name is worked out from the distance to the stop."
        ),
        (
            "Strip at the top: the aspect of the far signal ahead of the front,"
            " red stop, amber caution, green clear."
        ),
        (
            "Grey band: the front is in that block, between its two sensors. "
            " White, named transit: the front is past one block's far sensor and"
            " short of the next block's entry sensor."
        ),
        (
            "In a block the limit is its passing speed under amber or green, and"
            " under red the train's maximum speed, or the block's stopping speed"
            " where that applies."
        ),
        (
            "In a transit it is the higher of the two blocks' passing speeds,"
            " whatever the signal shows. A block that gives none counts as the"
            " train's maximum speed."
        ),
        (
            "Inside a block, its passing speed does not limit a train that stops"
            " in it. Its stopping speed does not limit a train that passes it, or"
            " one that comes in above it for a far stop."
        ),
    ]
    down = 0.87
    for words in legend:
        line(0.065, down, words)
        down += LINE_IN
    down += LINE_IN / 2
    line(0.065, down, "Set in", INK)
    line(0.165, down, "The numbers, speeds in km/h and rates in km/h per second", INK)
    for set_in, numbers in key():
        down += LINE_IN
        line(0.065, down, set_in)
        line(0.165, down, numbers)


HEADER_IN = 4.14
"""The height of the header above the first row of panels, in inches."""


def figure_of(runs: list[Run]) -> Figure:
    """The figure of `runs`: a row of two panels for each run `layout`
    drives, then one panel for each a throttle drives."""
    driven = [run for run in runs if not run.throttle]
    by_throttle = [run for run in runs if run.throttle]
    rows = len(driven) + 1
    high = 3.1 * rows + HEADER_IN - 0.5
    figure = Figure(figsize=(15, high), facecolor=SURFACE)
    grid = figure.add_gridspec(
        rows,
        2,
        hspace=0.72,
        wspace=0.12,
        left=0.065,
        right=0.97,
        top=1 - HEADER_IN / high,
        bottom=0.6 / high,
    )
    _header(figure, high, len(driven))
    along = [
        end
        for run in driven
        if run.shares_axis
        for end in itertools.chain(*run.blocks.values())
    ]
    for row, run in enumerate(driven):
        by_distance = figure.add_subplot(grid[row, 0])
        _against_distance(
            by_distance,
            run,
            (min(along), max(along)) if run.shares_axis else _extent(run),
        )
        _against_time(figure.add_subplot(grid[row, 1]), run)
        _titled(by_distance, run)
    for column, run in enumerate(by_throttle):
        axes = figure.add_subplot(grid[rows - 1, column])
        _against_time(axes, run)
        _titled(axes, run)
    return figure


def draw(runs: list[Run], svg: Path, pdf: Path) -> None:
    """Write the figure of `runs` to `svg` and to `pdf`. The same runs give
    the same bytes of both."""
    figure = figure_of(runs)
    # A date or a random id would change the bytes of an unchanged figure.
    with matplotlib.rc_context({"svg.hashsalt": "speed-profiles"}):
        figure.savefig(svg, metadata={"Date": None})
    figure.savefig(pdf, metadata={"CreationDate": None})
