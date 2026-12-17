"""A request's vias as a payload, a scenario or a timetable entry writes them."""

from typing import cast


def read_vias(said: object, *, bare: bool = True) -> tuple[tuple[str, ...], ...]:
    """`said` as vias in route order, each the ends it names. An item is a
    non-empty list of ends or, where `bare`, one end; an end is text. A
    `TypeError` where `said` is not a list, and a `ValueError` naming the
    first item that is not a via."""
    if not isinstance(said, list):
        raise TypeError(f"'via' is {said!r}, not a list of vias")
    vias: list[tuple[str, ...]] = []
    for item in cast(list[object], said):
        if isinstance(item, list):
            ends = cast(list[object], item)
        else:
            ends = [item] if bare else []
        if not ends or not all(isinstance(end, str) for end in ends):
            one = "one end or " if bare else ""
            raise ValueError(
                f"a via in 'via' is {item!r}, not {one}a non-empty list of ends"
            )
        vias.append(tuple(cast(list[str], ends)))
    return tuple(vias)
