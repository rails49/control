"""What one more reading says about a move, given what was read before it
(#1333): every reading at each of the move's sensors and at one it does not
have, from every combination of what was read so far. A reading that comes
out of the order the train reaches the move's sensors gives no fact (#1493)."""

from collections.abc import Callable
from dataclasses import dataclass
from itertools import product

import pytest

from tc49.lib.following import Facts, Seen, follow

EXIT, ENTRY, FAR, OTHER = "x.B", "y.A", "y.B", "z.A"

# (sensor, occupied): the flags the reading sets, and the facts it gives as a
# function of what was read before it, with the reading in order.
ROWS: dict[tuple[str, bool], tuple[set[str], Callable[[Seen], Facts]]] = {
    (EXIT, True): ({"exit_read"}, lambda seen: Facts()),
    (EXIT, False): (set(), lambda seen: Facts(tail_out=seen.exit_read)),
    (ENTRY, True): ({"head_in"}, lambda seen: Facts(head_in=not seen.head_in)),
    (ENTRY, False): (set(), lambda seen: Facts(whole_in=seen.head_in)),
    (FAR, True): (
        {"head_in", "at_far"},
        lambda seen: Facts(head_in=not seen.head_in, at_far=True),
    ),
    (FAR, False): (set(), lambda seen: Facts()),
    (OTHER, True): (set(), lambda seen: Facts()),
    (OTHER, False): (set(), lambda seen: Facts()),
}

SO_FAR = [
    Seen(exit_read=e, head_in=h, at_far=f)
    for e, h, f in product([False, True], repeat=3)
]

# The values both apps pass until they know better (#1497, #1498): every
# reading is then in order.
IN_ORDER = {"short_of_exit": False, "entry_unknown": True}


@pytest.mark.parametrize("sensor, occupied", list(ROWS))
@pytest.mark.parametrize("seen", SO_FAR)
def test_a_reading_sets_its_flags_and_gives_its_facts(
    seen: Seen, sensor: str, occupied: bool
) -> None:
    sets, facts = ROWS[sensor, occupied]

    new, given = follow(
        seen,
        exit=EXIT,
        entry=ENTRY,
        far=FAR,
        sensor=sensor,
        occupied=occupied,
        **IN_ORDER,
    )

    assert new == Seen(
        exit_read=seen.exit_read or "exit_read" in sets,
        head_in=seen.head_in or "head_in" in sets,
        at_far=seen.at_far or "at_far" in sets,
    )
    assert given == facts(seen)


H = Seen(head_in=True)
HF = Seen(head_in=True, at_far=True)

# An occupied reading on the entry or far sensor under the two inputs of the
# order: what was read before, `short_of_exit`, `entry_unknown`, the sensor,
# and what the reading leaves and gives.
ORDER: dict[str, tuple[Seen, bool, bool, str, Seen, Facts]] = {
    "entry while short of the exit": (
        Seen(),
        True,
        False,
        ENTRY,
        Seen(),
        Facts(out_of_order=True),
    ),
    "entry while short of the exit, entry unknown": (
        Seen(),
        True,
        True,
        ENTRY,
        Seen(),
        Facts(out_of_order=True),
    ),
    "entry not short of the exit": (
        Seen(),
        False,
        False,
        ENTRY,
        H,
        Facts(head_in=True),
    ),
    "far before the head is in, entry known": (
        Seen(),
        False,
        False,
        FAR,
        Seen(),
        Facts(out_of_order=True),
    ),
    "far before the head is in, entry known, short of the exit": (
        Seen(),
        True,
        False,
        FAR,
        Seen(),
        Facts(out_of_order=True),
    ),
    "far before the head is in, entry unknown": (
        Seen(),
        False,
        True,
        FAR,
        HF,
        Facts(head_in=True, at_far=True),
    ),
    "far before the head is in, entry unknown, short of the exit": (
        Seen(),
        True,
        True,
        FAR,
        HF,
        Facts(head_in=True, at_far=True),
    ),
    "far after the head is in": (H, False, False, FAR, HF, Facts(at_far=True)),
    "far after the head is in, entry unknown": (
        H,
        False,
        True,
        FAR,
        HF,
        Facts(at_far=True),
    ),
}


@pytest.mark.parametrize(
    "seen, short_of_exit, entry_unknown, sensor, new, facts",
    list(ORDER.values()),
    ids=list(ORDER),
)
def test_a_reading_out_of_order_gives_no_fact(
    seen: Seen,
    short_of_exit: bool,
    entry_unknown: bool,
    sensor: str,
    new: Seen,
    facts: Facts,
) -> None:
    given = follow(
        seen,
        exit=EXIT,
        entry=ENTRY,
        far=FAR,
        sensor=sensor,
        occupied=True,
        short_of_exit=short_of_exit,
        entry_unknown=entry_unknown,
    )

    assert given == (new, facts)


@pytest.mark.parametrize(
    "sensor, occupied", [key for key in ROWS if key not in {(ENTRY, True), (FAR, True)}]
)
@pytest.mark.parametrize(
    "short_of_exit, entry_unknown", list(product([False, True], repeat=2))
)
@pytest.mark.parametrize("seen", SO_FAR)
def test_the_order_changes_no_other_reading(
    seen: Seen, short_of_exit: bool, entry_unknown: bool, sensor: str, occupied: bool
) -> None:
    def read(*, short_of_exit: bool, entry_unknown: bool) -> tuple[Seen, Facts]:
        return follow(
            seen,
            exit=EXIT,
            entry=ENTRY,
            far=FAR,
            sensor=sensor,
            occupied=occupied,
            short_of_exit=short_of_exit,
            entry_unknown=entry_unknown,
        )

    assert read(short_of_exit=short_of_exit, entry_unknown=entry_unknown) == read(
        **IN_ORDER
    )


def test_the_entry_sensor_after_a_reading_out_of_order() -> None:
    """Something on the entry sensor while the head is short of the exit, then
    lifted, then the train's own head there."""
    seen = Seen()
    given: list[Facts] = []
    for occupied, short_of_exit in [(True, True), (False, True), (True, False)]:
        seen, facts = follow(
            seen,
            exit=EXIT,
            entry=ENTRY,
            far=FAR,
            sensor=ENTRY,
            occupied=occupied,
            short_of_exit=short_of_exit,
            entry_unknown=False,
        )
        given.append(facts)

    assert given == [Facts(out_of_order=True), Facts(), Facts(head_in=True)]
    assert seen == H


def test_the_tail_out_after_the_grant_and_the_whole_train_in() -> None:
    """A train granted with its tail over the exit sensor, crossing into the
    entered block and stopping at its far sensor."""
    seen = Seen(exit_read=True)
    given: list[Facts] = []
    for sensor, occupied in [(ENTRY, True), (EXIT, False), (ENTRY, False), (FAR, True)]:
        seen, facts = follow(
            seen,
            exit=EXIT,
            entry=ENTRY,
            far=FAR,
            sensor=sensor,
            occupied=occupied,
            short_of_exit=False,
            entry_unknown=False,
        )
        given.append(facts)

    assert given == [
        Facts(head_in=True),
        Facts(tail_out=True),
        Facts(whole_in=True),
        Facts(at_far=True),
    ]
    assert seen == Seen(exit_read=True, head_in=True, at_far=True)


@pytest.mark.parametrize("sensor, occupied", list(ROWS))
@pytest.mark.parametrize("seen", SO_FAR)
def test_a_move_with_no_exit_sensor_reads_its_exit_as_any_other_sensor(
    seen: Seen, sensor: str, occupied: bool
) -> None:
    """`layout`'s crossing follows only the entered block (#1334)."""
    other = OTHER if sensor == EXIT else sensor
    sets, facts = ROWS[other, occupied]

    new, given = follow(
        seen,
        exit=None,
        entry=ENTRY,
        far=FAR,
        sensor=sensor,
        occupied=occupied,
        **IN_ORDER,
    )

    assert new == Seen(
        exit_read=seen.exit_read or "exit_read" in sets,
        head_in=seen.head_in or "head_in" in sets,
        at_far=seen.at_far or "at_far" in sets,
    )
    assert given == facts(seen)


def test_a_subclass_comes_back_as_itself() -> None:
    """A record that extends `Seen` with fields of its own is returned updated,
    those fields kept."""

    @dataclass(frozen=True)
    class Move(Seen):
        train: str

    new, _ = follow(
        Move("t", exit_read=True),
        exit=EXIT,
        entry=ENTRY,
        far=FAR,
        sensor=ENTRY,
        occupied=True,
        **IN_ORDER,
    )

    assert new == Move("t", exit_read=True, head_in=True)
