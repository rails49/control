"""The stop test's command line: `uv run stop-test …` (rails49/.github#90)."""

from typing import Any, cast


def sensor_name(drawing: dict[str, Any], end: str) -> str:
    """The name the sensor at `end`, `<block>.<A|B>`, goes by: the block
    symbol's `sensors` value for that end letter, or `end` itself where the
    drawing gives none (DRAWING.md). The id occupancy-service's archive
    knows the sensor by."""
    block, _, letter = end.partition(".")
    symbols = cast(dict[str, Any], drawing.get("symbols") or {})
    symbol = cast(dict[str, Any], symbols.get(block) or {})
    sensors = cast(dict[str, Any], symbol.get("sensors") or {})
    named = sensors.get(letter)
    return named if isinstance(named, str) and named else end
