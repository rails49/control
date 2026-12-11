"""The scheduler loads a timetable, sends its trains to their start blocks,
starts it and releases its entries (#1345, #1353).

Built as `tests/scheduler/test_recording.py` is: gestures, clock rows, power
rows and the dispatcher's announcements are published at a `Scheduler` on the
in-process bus, with a store client the test supplies. The test reads
`request_submitted`, `clock_wanted`, the state row and the document the store
holds.

The railroad is crossover-yard, with `freight_1` in `yard_w` facing `A-to-B`
and `express_2` in `up_e` facing `B-to-A`. The timetable `evening` starts at
06:00 with `freight_1` in `yard_w`, `express_2` in `dn_w` facing `A-to-B`
and `local_3`, which is off the layout, in `yard_e`.
"""

import pytest

from tc49.lib.bus import InProcessBus, Payload
from tc49.lib.clock import Clock
from tc49.lib.fast_clock import DAY_S
from tc49.lib.timetable import Entry, Timetable, TrainStart
from tc49.scheduler import Scheduler
from tests.scheduler.test_edits import change
from tests.scheduler.test_recording import (
    ALLOCATION,
    CLOCK,
    POWER,
    RECORD_WANTED,
    STOP_WANTED,
    SUBMITTED,
    TIMETABLE,
    TIMETABLE_WANTED,
    Counting,
    Store,
    Unreadable,
    allocation,
    at,
    clock,
    drag,
    entries,
    power,
    restarted,
    row,
    say,
)
from tests.scheduler.test_scheduler import NONCE, collect, seeded, yard

CLOCK_WANTED = "tc49/layout/clock_wanted"
START_WANTED = "tc49/schedule/timetable_start_wanted"
REJECTED = "tc49/dispatch/request_rejected"
COMPLETED = "tc49/dispatch/request_completed"

TRAINS = {
    "freight_1": TrainStart("yard_w", "A-to-B"),
    "express_2": TrainStart("dn_w", "A-to-B"),
    "local_3": TrainStart("yard_e", "B-to-A"),
}

TO_START = f"express_2-{NONCE}-1"
"""The id of the request that sends `express_2` to its start block."""

AT_START = {"freight_1": "yard_w", "express_2": "dn_w"}
"""Where the trains stand once `express_2` has reached its start block."""


def evening(*entries: Entry, trains: dict[str, TrainStart] | None = None) -> Timetable:
    """The timetable `evening` with those entries."""
    return Timetable(
        "evening",
        "crossover-yard",
        at("06:00"),
        DAY_S,
        TRAINS if trains is None else trains,
        entries,
    )


def standing(store: Store) -> InProcessBus:
    """A scheduler with both trains placed, power off and the clock standing
    at 05:40: nothing is loaded."""
    bus = InProcessBus(Clock())
    Scheduler(bus, yard(), seeded(), nonce=NONCE, store=store)
    allocation(bus)
    clock(bus, "05:40")
    power(bus, "off")
    return bus


def load(bus: InProcessBus, name: str = "evening") -> None:
    """A person's load of the timetable `name`."""
    say(bus, TIMETABLE_WANTED, {"timetable": name})


def payloads(seen: list[tuple[str, Payload]]) -> list[Payload]:
    return [payload for _, payload in seen]


def test_a_load_sends_each_train_standing_elsewhere_to_its_start_block() -> None:
    """One request, for `express_2`, to the one arrival end that leaves it
    facing as recorded: `dn_w.A` for `A-to-B`. `freight_1` is in its start
    block and `local_3` is off the layout."""
    store = Store(evening(Entry(at("06:02"), "freight_1", ("dn_e",))))
    bus = standing(store)
    seen = collect(bus, SUBMITTED)

    load(bus)

    assert payloads(seen) == [
        {
            "id": TO_START,
            "train": "express_2",
            "depart": "up_e.A",
            "dest": ["dn_w.A"],
        }
    ]
    assert row(bus) == {
        "timetable": "evening",
        "phase": "starting",
        "record": False,
        "start": "06:00",
        "repeat": "1d00:00",
        "trains": {
            "freight_1": {"at": "yard_w", "facing": "A-to-B"},
            "express_2": {"at": "dn_w", "facing": "A-to-B"},
            "local_3": {"at": "yard_e", "facing": "B-to-A"},
        },
        "positioning": [TO_START],
        "entries": [
            {
                "at": "06:02",
                "train": "freight_1",
                "to": ["dn_e"],
                "state": "later",
                "round": 0,
            }
        ],
    }


def test_a_train_recorded_facing_b_to_a_is_sent_to_the_b_end() -> None:
    trains = {"express_2": TrainStart("dn_w", "B-to-A")}
    bus = standing(Store(evening(trains=trains)))
    seen = collect(bus, SUBMITTED)

    load(bus)

    assert [payload["dest"] for payload in payloads(seen)] == [["dn_w.B"]]


def test_a_train_in_its_start_block_gets_no_request_whatever_its_facing() -> None:
    """`freight_1` stands in `yard_w` facing `A-to-B`."""
    trains = {"freight_1": TrainStart("yard_w", "B-to-A")}
    bus = standing(Store(evening(trains=trains)))
    seen = collect(bus, SUBMITTED)

    load(bus)

    assert seen == []
    assert (row(bus)["phase"], row(bus)["positioning"]) == ("starting", [])


def test_a_load_with_power_on_is_dropped() -> None:
    """`untitled` was made when power went on, and stays loaded."""
    bus = standing(Store(evening()))
    power(bus, "on")
    seen = collect(bus, SUBMITTED)

    load(bus)

    assert row(bus)["timetable"] == "untitled"
    assert seen == []


def test_a_load_of_a_name_the_store_does_not_have_leaves_what_was_loaded() -> None:
    bus = standing(Store(evening()))
    load(bus)

    load(bus, "morning")

    assert (row(bus)["timetable"], row(bus)["positioning"]) == ("evening", [TO_START])


def test_a_load_of_a_document_that_does_not_read_leaves_what_was_loaded() -> None:
    store = Unreadable(evening())
    bus = standing(store)
    load(bus)

    load(bus, "broken")

    assert row(bus)["timetable"] == "evening"


def test_a_load_does_not_write_the_document_back() -> None:
    store = Counting(evening())
    bus = standing(store)

    load(bus)

    assert row(bus)["timetable"] == "evening"
    assert store.puts == 0


def reject(bus: InProcessBus, request: str, reason: str = "unreachable") -> None:
    """The dispatcher's rejection of the request with that id."""
    say(bus, REJECTED, {"id": request, "reason": reason})


AGAIN = f"express_2-{NONCE}-2"
"""The id of the second request that sends `express_2` to its start block."""


def test_a_request_to_a_start_block_rejected_unreachable_is_asked_either_way() -> None:
    """One more request, to both ends of the block. A second rejection is
    followed by nothing."""
    bus = standing(Store(evening()))
    load(bus)
    seen = collect(bus, SUBMITTED)

    reject(bus, TO_START)

    assert payloads(seen) == [
        {
            "id": AGAIN,
            "train": "express_2",
            "depart": "up_e.A",
            "dest": ["dn_w.A", "dn_w.B"],
        }
    ]
    assert row(bus)["positioning"] == [AGAIN]

    reject(bus, AGAIN)

    assert len(seen) == 1
    assert (row(bus)["phase"], row(bus)["positioning"]) == ("starting", [])


def test_a_request_to_a_start_block_rejected_another_way_is_not_asked_again() -> None:
    bus = standing(Store(evening()))
    load(bus)
    seen = collect(bus, SUBMITTED)

    reject(bus, TO_START, "no_fit")

    assert seen == []
    assert row(bus)["positioning"] == []


def test_the_second_request_is_listed_before_the_first_one_ends() -> None:
    """With power on the timetable would start between the two."""
    bus = standing(Store(evening()))
    load(bus)
    power(bus, "on")
    asked = collect(bus, CLOCK_WANTED)

    reject(bus, TO_START)

    assert asked == []
    assert (row(bus)["phase"], row(bus)["positioning"]) == ("starting", [AGAIN])


def test_a_request_of_the_timetable_loaded_before_is_not_asked_again() -> None:
    morning = Timetable("morning", "crossover-yard", at("09:00"), DAY_S, {}, ())
    bus = standing(Store(evening(), morning))
    load(bus)
    load(bus, "morning")
    seen = collect(bus, SUBMITTED)

    reject(bus, TO_START)

    assert seen == []
    assert row(bus)["positioning"] == []


def test_the_timetable_starts_when_the_last_request_to_a_start_block_ends() -> None:
    """With power on and the train in its start block: `clock_wanted`
    carries the start time and no speed-up, and the row reads `running`."""
    bus = standing(Store(evening()))
    load(bus)
    power(bus, "on")
    asked = collect(bus, CLOCK_WANTED)

    assert asked == []
    assert row(bus)["phase"] == "starting"

    say(bus, COMPLETED, {"id": TO_START})

    assert asked == []

    allocation(bus, AT_START)

    assert payloads(asked) == [{"time": at("06:00")}]
    assert (row(bus)["phase"], row(bus)["positioning"]) == ("running", [])
    assert row(bus)["record"] is False


def test_with_power_off_the_timetable_does_not_start_until_it_reads_on() -> None:
    bus = standing(Store(evening()))
    load(bus)
    asked = collect(bus, CLOCK_WANTED)

    say(bus, COMPLETED, {"id": TO_START})
    allocation(bus, AT_START)

    assert asked == []
    assert row(bus)["phase"] == "starting"

    power(bus, "on")

    assert payloads(asked) == [{"time": at("06:00")}]
    assert row(bus)["phase"] == "running"


def test_a_timetable_with_no_train_to_send_starts_when_power_reads_on() -> None:
    bus = standing(Store(evening(trains={})))
    load(bus)
    asked = collect(bus, CLOCK_WANTED)

    power(bus, "on")

    assert payloads(asked) == [{"time": at("06:00")}]
    assert row(bus)["timetable"] == "evening"
    assert row(bus)["phase"] == "running"


def test_a_person_starts_a_loaded_timetable_with_a_request_still_out() -> None:
    """And a second gesture, in the `running` phase, is dropped."""
    bus = standing(Store(evening()))
    load(bus)
    asked = collect(bus, CLOCK_WANTED)

    say(bus, START_WANTED, {})

    assert payloads(asked) == [{"time": at("06:00")}]
    assert (row(bus)["phase"], row(bus)["positioning"]) == ("running", [TO_START])

    say(bus, START_WANTED, {})

    assert len(asked) == 1

    say(bus, COMPLETED, {"id": TO_START})

    assert len(asked) == 1
    assert (row(bus)["phase"], row(bus)["positioning"]) == ("running", [])


def test_a_start_gesture_with_no_timetable_loaded_is_dropped() -> None:
    bus = standing(Store())
    asked = collect(bus, CLOCK_WANTED)

    say(bus, START_WANTED, {})

    assert asked == []


CANCELLED = "tc49/dispatch/request_cancelled"


def out_of_place(ending: str) -> InProcessBus:
    """A scheduler with `evening` loaded and power on, whose requests that
    send `express_2` to its start block ended as `ending` says: both
    rejected `unreachable`, the first cancelled, or the first rejected
    `no_fit`. `express_2` still stands in `up_e`."""
    bus = standing(Store(evening(Entry(at("06:02"), "freight_1", ("dn_e",)))))
    load(bus)
    power(bus, "on")
    if ending == "unreachable":
        reject(bus, TO_START)
        reject(bus, AGAIN)
    elif ending == "cancelled":
        say(bus, CANCELLED, {"id": TO_START})
    else:
        reject(bus, TO_START, "no_fit")
    clock(bus, "06:30")
    return bus


ENDINGS = ["unreachable", "cancelled", "no_fit"]


@pytest.mark.parametrize("ending", ENDINGS)
def test_a_timetable_waits_for_a_train_its_request_left_out_of_place(
    ending: str,
) -> None:
    """With power on and no request to a start block out, the row stays
    `starting` and no entry is released."""
    bus = out_of_place(ending)
    seen = collect(bus, CLOCK_WANTED) + collect(bus, SUBMITTED)

    clock(bus, "06:31")

    assert (row(bus)["phase"], row(bus)["positioning"]) == ("starting", [])
    assert states(bus) == ["later"]
    assert seen == []


@pytest.mark.parametrize("ending", ENDINGS)
def test_a_train_that_reaches_its_start_block_starts_the_timetable(
    ending: str,
) -> None:
    bus = out_of_place(ending)
    asked = collect(bus, CLOCK_WANTED)

    allocation(bus, AT_START)

    assert payloads(asked) == [{"time": at("06:00")}]
    assert row(bus)["phase"] == "running"


def test_a_train_crossing_out_of_its_start_block_holds_the_start() -> None:
    bus = out_of_place("unreachable")
    asked = collect(bus, CLOCK_WANTED)

    say(
        bus,
        ALLOCATION,
        {
            "trains": AT_START,
            "crossing": {"express_2": "dn_w_to_up_w"},
            "occupied": {},
            "locks": {},
            "requests": [],
        },
    )

    assert asked == []
    assert row(bus)["phase"] == "starting"


def test_a_persons_drag_into_the_start_block_starts_the_timetable() -> None:
    bus = out_of_place("unreachable")
    asked = collect(bus, CLOCK_WANTED)
    sent = collect(bus, SUBMITTED)

    drag(bus, "express_2", "dn_w")

    assert [payload["dest"] for payload in payloads(sent)] == [["dn_w.A", "dn_w.B"]]
    assert asked == []

    allocation(bus, AT_START)

    assert payloads(asked) == [{"time": at("06:00")}]
    assert row(bus)["phase"] == "running"


def test_a_person_starts_a_timetable_with_a_train_out_of_place() -> None:
    bus = out_of_place("unreachable")
    asked = collect(bus, CLOCK_WANTED)

    say(bus, START_WANTED, {})

    assert payloads(asked) == [{"time": at("06:00")}]
    assert row(bus)["phase"] == "running"


def restarted_out_of_place(*left_out: str) -> InProcessBus:
    """A scheduler restarted over the rows `out_of_place` leaves, with power
    on, less the topics `left_out`: the timetable `starting`, no request to
    a start block out, and `express_2` in `up_e`."""
    rows = out_of_place("unreachable").last_values
    store = Store(evening(Entry(at("06:02"), "freight_1", ("dn_e",))))
    return restarted(
        store, {topic: row for topic, row in rows.items() if topic not in left_out}
    )


def test_a_restart_with_power_on_before_the_allocation_waits_for_the_train() -> None:
    bus = restarted_out_of_place(ALLOCATION)
    asked = collect(bus, CLOCK_WANTED)

    assert row(bus)["phase"] == "starting"

    allocation(bus)

    assert asked == []
    assert row(bus)["phase"] == "starting"

    allocation(bus, AT_START)

    assert payloads(asked) == [{"time": at("06:00")}]
    assert row(bus)["phase"] == "running"


def test_a_restart_with_no_facing_row_waits_for_the_train() -> None:
    """Where a train stands is the allocation row's, whatever facing the
    scheduler holds for it."""
    bus = restarted_out_of_place(FACING)
    asked = collect(bus, CLOCK_WANTED)

    assert asked == []
    assert row(bus)["phase"] == "starting"

    allocation(bus, AT_START)

    assert payloads(asked) == [{"time": at("06:00")}]
    assert row(bus)["phase"] == "running"


def test_a_person_starts_a_timetable_after_a_restart_before_the_allocation() -> None:
    bus = restarted_out_of_place(ALLOCATION)
    asked = collect(bus, CLOCK_WANTED)

    say(bus, START_WANTED, {})

    assert payloads(asked) == [{"time": at("06:00")}]
    assert row(bus)["phase"] == "running"


def test_a_load_with_every_train_in_its_start_block_starts_when_power_reads_on() -> (
    None
):
    bus = standing(Store(evening(trains=IN_PLACE)))
    load(bus)
    asked = collect(bus, CLOCK_WANTED)

    assert row(bus)["phase"] == "starting"

    power(bus, "on")

    assert payloads(asked) == [{"time": at("06:00")}]
    assert row(bus)["phase"] == "running"


def test_a_load_replaces_the_loaded_timetable_and_leaves_its_requests_alone() -> None:
    """The request of `evening` to a start block is not cancelled, and is
    not one of `morning`'s."""
    morning = Timetable("morning", "crossover-yard", at("09:00"), DAY_S, {}, ())
    bus = standing(Store(evening(), morning))
    load(bus)
    seen = collect(bus, "tc49/dispatch/#")
    bus.drain()
    seen.clear()  # the allocation row the bus holds

    load(bus, "morning")

    assert seen == []
    assert row(bus) == {
        "timetable": "morning",
        "phase": "starting",
        "record": False,
        "start": "09:00",
        "repeat": "1d00:00",
        "trains": {},
        "positioning": [],
        "entries": [],
    }


IN_PLACE = {
    "freight_1": TrainStart("yard_w", "A-to-B"),
    "express_2": TrainStart("up_e", "B-to-A"),
}
"""Both trains where they stand, so a load sends neither anywhere."""

FACING = "tc49/schedule/state/facing"


def running(store: Store) -> InProcessBus:
    """A scheduler with `evening` loaded and started, and the clock row that
    reads its start time, 06:00, said."""
    bus = standing(store)
    load(bus)
    power(bus, "on")
    clock(bus, "06:00")
    assert row(bus)["phase"] == "running"
    return bus


def states(bus: InProcessBus) -> list[str]:
    """Each entry's state, in order."""
    return [one["state"] for one in entries(bus)]


def test_an_entry_is_released_at_its_time_as_the_drag_a_person_would_make() -> None:
    """The request is the one a drag of that train to those ends gets from a
    scheduler with no timetable: the same id, departure end and `dest`."""
    entry = Entry(at("06:02"), "freight_1", ("dn_e", "up_e.A"))
    bus = running(Store(evening(entry, trains=IN_PLACE)))
    seen = collect(bus, SUBMITTED)

    clock(bus, "06:01", 59)

    assert seen == []
    assert states(bus) == ["later"]

    clock(bus, "06:02")

    plain = InProcessBus(Clock())
    without = collect(plain, SUBMITTED)
    Scheduler(plain, yard(), seeded(), nonce=NONCE)
    drag(plain, "freight_1", "dn_e", "up_e.A")
    assert payloads(seen) == payloads(without)
    assert payloads(seen) == [
        {
            "id": f"freight_1-{NONCE}-1",
            "train": "freight_1",
            "depart": "yard_w.B",
            "dest": ["dn_e.A", "dn_e.B", "up_e.A"],
        }
    ]
    assert entries(bus) == [
        {
            "at": "06:02",
            "train": "freight_1",
            "to": ["dn_e", "up_e.A"],
            "state": "out",
            "round": 0,
            "request": f"freight_1-{NONCE}-1",
        }
    ]

    clock(bus, "06:02", 1)

    assert len(seen) == 1


def test_an_entry_moved_later_before_it_went_out_is_released_at_the_new_time() -> None:
    """And not at the old one (#1354). A person moves the 06:02 entry to
    06:05 while the clock reads 06:01."""
    was = {"at": "06:02", "train": "freight_1", "to": ["dn_e"]}
    entry = Entry(at("06:02"), "freight_1", ("dn_e",))
    store = Store(evening(entry, trains=IN_PLACE))
    bus = running(store)
    seen = collect(bus, SUBMITTED)
    clock(bus, "06:01")

    change(bus, was, was | {"at": "06:05"})
    clock(bus, "06:02")
    clock(bus, "06:04", 59)

    assert seen == []
    assert [(one["at"], one["state"]) for one in entries(bus)] == [("06:05", "later")]

    clock(bus, "06:05")

    assert payloads(seen) == [
        {
            "id": f"freight_1-{NONCE}-1",
            "train": "freight_1",
            "depart": "yard_w.B",
            "dest": ["dn_e.A", "dn_e.B"],
        }
    ]
    assert [(one["at"], one["state"]) for one in entries(bus)] == [("06:05", "out")]
    held = store.document("evening")
    assert held is not None
    assert held["entries"] == [was | {"at": "06:05"}]


def test_an_entry_at_the_start_time_is_released_as_the_timetable_starts() -> None:
    entry = Entry(at("06:00"), "freight_1", ("dn_e",))
    bus = standing(Store(evening(entry, trains=IN_PLACE)))
    load(bus)
    seen = collect(bus, SUBMITTED)

    power(bus, "on")

    assert [payload["train"] for payload in payloads(seen)] == ["freight_1"]
    assert states(bus) == ["out"]


def test_a_released_entry_follows_its_request_to_the_end() -> None:
    first = Entry(at("06:02"), "freight_1", ("dn_e",))
    second = Entry(at("06:02"), "express_2", ("dn_w",))
    bus = running(Store(evening(first, second, trains=IN_PLACE)))
    clock(bus, "06:02")
    freight, express = (one["request"] for one in entries(bus))
    clock(bus, "06:05")

    say(bus, COMPLETED, {"id": freight})
    reject(bus, express)

    assert [(one["state"], one.get("ended")) for one in entries(bus)] == [
        ("ended", at("06:05")),
        ("rejected", None),
    ]


def test_a_turn_round_entry_turns_the_train_and_has_ended() -> None:
    """The turn-round changes the train's facing and its leading end in one
    facing message, as Turn around does (#1515). The train's next entry, due
    in the same minute, goes out at once by the end the turn-round gave it,
    and the row is written once for the two."""
    turn = Entry(at("06:02"), "express_2")
    after = Entry(at("06:02"), "express_2", ("dn_w",))
    store = Store(evening(turn, after, trains=IN_PLACE))
    bus = running(store)
    seen = collect(bus, SUBMITTED)
    rows = collect(bus, TIMETABLE)
    facings = collect(bus, FACING)
    bus.drain()
    rows.clear()  # the row the bus holds
    facings.clear()
    assert bus.last_values[FACING]["facing"]["express_2"] == "up_e.B-to-A"
    assert bus.last_values[FACING]["leading"]["express_2"] == "head"

    clock(bus, "06:02")

    assert len(rows) == 1
    assert len(facings) == 1
    assert facings[0][1]["facing"]["express_2"] == "up_e.A-to-B"
    assert facings[0][1]["leading"]["express_2"] == "rear"
    assert entries(bus) == [
        {
            "at": "06:02",
            "train": "express_2",
            "turn": True,
            "state": "ended",
            "round": 0,
        },
        {
            "at": "06:02",
            "train": "express_2",
            "to": ["dn_w"],
            "state": "out",
            "round": 0,
            "request": f"express_2-{NONCE}-1",
        },
    ]
    assert [payload["depart"] for payload in payloads(seen)] == ["up_e.B"]
    held = store.document("evening")
    assert held is not None
    assert len(held["entries"]) == 2


def test_a_turn_round_entry_waits_while_its_train_has_a_request_in_flight() -> None:
    bus = running(Store(evening(Entry(at("06:02"), "express_2"), trains=IN_PLACE)))
    drag(bus, "express_2", "dn_w")

    clock(bus, "06:02")

    assert states(bus) == ["held"]
    assert bus.last_values[FACING]["facing"]["express_2"] == "up_e.B-to-A"

    say(bus, COMPLETED, {"id": f"express_2-{NONCE}-1"})

    assert states(bus) == ["ended"]
    assert bus.last_values[FACING]["facing"]["express_2"] == "up_e.A-to-B"


def test_an_entry_for_a_train_with_a_persons_request_in_flight_chains_after_it() -> (
    None
):
    entry = Entry(at("06:02"), "freight_1", ("up_e",))
    bus = running(Store(evening(entry, trains=IN_PLACE)))
    drag(bus, "freight_1", "dn_e")
    seen = collect(bus, SUBMITTED)

    clock(bus, "06:02")

    assert payloads(seen) == [
        {
            "id": f"freight_1-{NONCE}-2",
            "train": "freight_1",
            "depart": None,
            "dest": ["up_e.A", "up_e.B"],
            "after": f"freight_1-{NONCE}-1",
        }
    ]
    assert states(bus) == ["out"]


def test_a_dwell_holds_back_the_next_entry_and_not_a_persons_drag() -> None:
    """`freight_1` arrives at 06:04 and stands 5 minutes. A person's drag at
    06:05 is submitted at once. The next entry goes out at 06:09."""
    first = Entry(at("06:02"), "freight_1", ("dn_e",), dwell=5)
    second = Entry(at("06:03"), "freight_1", ("up_e",))
    bus = running(Store(evening(first, second, trains=IN_PLACE)))
    clock(bus, "06:02")
    clock(bus, "06:04")
    say(bus, COMPLETED, {"id": f"freight_1-{NONCE}-1"})
    clock(bus, "06:05")
    seen = collect(bus, SUBMITTED)

    assert states(bus) == ["ended", "held"]

    drag(bus, "freight_1", "yard_e")

    assert [(one["id"], one["dest"]) for one in payloads(seen)] == [
        (f"freight_1-{NONCE}-2", ["yard_e.A", "yard_e.B"])
    ]
    assert states(bus) == ["ended", "held"]

    clock(bus, "06:08", 59)

    assert len(seen) == 1

    clock(bus, "06:09")

    assert [(one["id"], one["dest"]) for one in payloads(seen)][1:] == [
        (f"freight_1-{NONCE}-3", ["up_e.A", "up_e.B"])
    ]
    assert states(bus) == ["ended", "out"]


def test_an_entry_for_a_train_off_the_layout_is_skipped() -> None:
    """`local_3` is in the timetable's `trains` and stands in no block."""
    first = Entry(at("06:02"), "local_3", ("dn_e",))
    second = Entry(at("06:02"), "freight_1", ("dn_e",))
    trains = IN_PLACE | {"local_3": TrainStart("yard_e", "B-to-A")}
    bus = running(Store(evening(first, second, trains=trains)))
    seen = collect(bus, SUBMITTED)

    clock(bus, "06:02")

    assert states(bus) == ["skipped", "out"]
    assert [payload["train"] for payload in payloads(seen)] == ["freight_1"]


def test_with_record_off_a_persons_drag_during_a_run_adds_no_entry() -> None:
    """A load leaves Record off. Switched on, the drag is added and the
    document written."""
    entry = Entry(at("06:02"), "freight_1", ("dn_e",))
    store = Store(evening(entry, trains=IN_PLACE))
    bus = running(store)
    clock(bus, "06:01")

    drag(bus, "express_2", "dn_w")

    assert row(bus)["record"] is False
    assert [one["train"] for one in entries(bus)] == ["freight_1"]

    say(bus, RECORD_WANTED, {"record": True})
    drag(bus, "express_2", "yard_e")

    assert [(one["at"], one["train"], one["state"]) for one in entries(bus)] == [
        ("06:01", "express_2", "out"),
        ("06:02", "freight_1", "later"),
    ]
    held = store.document("evening")
    assert held is not None
    assert held["entries"] == [
        {"at": "06:01", "train": "express_2", "to": ["yard_e"]},
        {"at": "06:02", "train": "freight_1", "to": ["dn_e"]},
    ]


def test_a_released_entry_is_not_recorded_again_with_record_on() -> None:
    entry = Entry(at("06:02"), "freight_1", ("dn_e",))
    turn = Entry(at("06:02"), "express_2")
    store = Store(evening(entry, turn, trains=IN_PLACE))
    bus = running(store)
    say(bus, RECORD_WANTED, {"record": True})

    clock(bus, "06:02")

    assert states(bus) == ["out", "ended"]
    held = store.document("evening")
    assert held is not None
    assert len(held["entries"]) == 2


def test_before_the_start_a_persons_drag_is_a_request_with_no_entry() -> None:
    store = Store(evening(trains=IN_PLACE))
    bus = standing(store)
    load(bus)
    say(bus, RECORD_WANTED, {"record": True})
    seen = collect(bus, SUBMITTED)

    drag(bus, "freight_1", "dn_e")

    assert len(seen) == 1
    assert entries(bus) == []


def test_a_timetable_runs_on_past_midnight_and_again_the_next_day() -> None:
    """An entry at 1d05:59 goes out on day 1, and in round 1 on day 2."""
    entry = Entry(at("05:59") + DAY_S, "freight_1", ("dn_e",))
    bus = running(Store(evening(entry, trains=IN_PLACE)))
    seen = collect(bus, SUBMITTED)
    say(bus, CLOCK, {"time": at("05:59"), "speed_up": 1.0})

    assert seen == []

    say(bus, CLOCK, {"time": DAY_S + at("05:59"), "speed_up": 1.0})

    assert len(seen) == 1
    (request,) = (one["request"] for one in entries(bus))
    say(bus, "tc49/dispatch/request_completed", {"id": request})
    say(bus, CLOCK, {"time": 2 * DAY_S + at("05:58"), "speed_up": 1.0})

    assert row(bus)["phase"] == "running"
    assert [(one["state"], one["round"]) for one in entries(bus)] == [("later", 1)]
    assert len(seen) == 1

    say(bus, CLOCK, {"time": 2 * DAY_S + at("05:59"), "speed_up": 1.0})

    assert len(seen) == 2
    assert [(one["state"], one["round"]) for one in entries(bus)] == [("out", 1)]


def test_a_restart_adopts_a_loaded_timetable_and_its_requests_to_start_blocks() -> None:
    """The first allocation row lists the request, so it has not ended."""
    store = Store(evening())
    rows = standing_loaded(store)
    rows[ALLOCATION] = rows[ALLOCATION] | {
        "requests": [{"id": TO_START, "train": "express_2"}]
    }

    bus = restarted(store, rows)
    asked = collect(bus, CLOCK_WANTED)

    assert (row(bus)["phase"], row(bus)["positioning"]) == ("starting", [TO_START])
    assert row(bus)["record"] is False

    power(bus, "on")

    assert asked == []

    say(bus, COMPLETED, {"id": TO_START})
    allocation(bus, AT_START)

    assert payloads(asked) == [{"time": at("06:00")}]
    assert row(bus)["phase"] == "running"


def test_after_a_restart_a_request_to_a_start_block_not_listed_has_ended() -> None:
    """The train reached its start block while the scheduler was down."""
    store = Store(evening())
    rows = standing_loaded(store)
    rows[ALLOCATION] = rows[ALLOCATION] | {"trains": AT_START}

    bus = restarted(store, rows)
    asked = collect(bus, CLOCK_WANTED)

    assert (row(bus)["phase"], row(bus)["positioning"]) == ("starting", [])

    power(bus, "on")

    assert payloads(asked) == [{"time": at("06:00")}]


def standing_loaded(store: Store) -> dict[str, Payload]:
    """What a broker holds after `evening` was loaded with power off and the
    scheduler gone: its two rows, and the clock, power and allocation rows,
    the last listing no request."""
    bus = standing(store)
    load(bus)
    return bus.last_values


def test_a_restart_goes_on_with_a_running_timetable_from_the_clock() -> None:
    """The entry that went out is not released again, and the next one is
    released at its time."""
    first = Entry(at("06:02"), "freight_1", ("dn_e",))
    second = Entry(at("06:06"), "express_2", ("dn_w",))
    store = Store(evening(first, second, trains=IN_PLACE))
    before = running(store)
    clock(before, "06:02")
    rows = before.last_values
    out = rows["tc49/schedule/state/timetable"]["entries"][0]["request"]
    rows[ALLOCATION] = rows[ALLOCATION] | {
        "requests": [{"id": out, "train": "freight_1"}]
    }

    bus = restarted(store, rows)
    seen = collect(bus, SUBMITTED)
    clock(bus, "06:05")

    assert (row(bus)["phase"], states(bus)) == ("running", ["out", "later"])
    assert seen == []

    clock(bus, "06:06")

    assert [payload["train"] for payload in payloads(seen)] == ["express_2"]
    assert states(bus) == ["out", "out"]


def test_a_scheduler_given_no_store_takes_the_two_gestures_and_does_nothing() -> None:
    bus = InProcessBus(Clock())
    Scheduler(bus, yard(), seeded(), nonce=NONCE)
    seen = collect(bus, "tc49/#")
    bus.drain()
    seen.clear()  # the rows the bus holds

    load(bus)
    say(bus, START_WANTED, {})

    assert [topic for topic, _ in seen] == [TIMETABLE_WANTED, START_WANTED]


# -- a train in its start block facing the other way is turned (#1517) --------

STATE = "tc49/schedule/state/#"
REVERSAL = "tc49/schedule/reversal_wanted"


def heard(bus: InProcessBus, topic_filter: str) -> list[tuple[str, Payload]]:
    """Each frame on the filter from now on, the rows the bus holds left
    out."""
    seen = collect(bus, topic_filter)
    bus.drain()
    seen.clear()
    return seen


def lie(bus: InProcessBus, train: str) -> tuple[str, str]:
    """The train's facing and leading end as the bus holds them."""
    held = bus.last_values[FACING]
    return held["facing"][train], held["leading"][train]


def test_at_a_load_a_train_in_its_start_block_facing_the_other_way_is_turned() -> None:
    """`freight_1` stands in `yard_w` facing `A-to-B` and is recorded
    `B-to-A`. One facing row turns it, as Turn around does, after the row
    that names `evening`."""
    trains = {"freight_1": TrainStart("yard_w", "B-to-A")}
    bus = standing(Store(evening(trains=trains)))
    seen = heard(bus, STATE)

    load(bus)

    assert [topic for topic, _ in seen] == [TIMETABLE, FACING]
    assert seen[0][1]["timetable"] == "evening"
    assert {key: seen[1][1][key] for key in ("facing", "leading")} == {
        "facing": {"express_2": "up_e.B-to-A", "freight_1": "yard_w.B-to-A"},
        "leading": {"express_2": "head", "freight_1": "rear"},
    }


def test_at_a_load_no_other_train_is_turned() -> None:
    """`freight_1` faces as recorded, `express_2` faces the other run than
    recorded and stands in another block than `dn_w`, and `local_3` is off
    the layout. Then `express_2` is left out of the timetable's `trains`."""
    express = {"express_2": TrainStart("dn_w", "A-to-B")}
    for named in ({**TRAINS, **express}, {"freight_1": TRAINS["freight_1"]}):
        bus = standing(Store(evening(trains=named)))
        seen = heard(bus, FACING)

        load(bus)

        assert seen == []


def test_at_a_load_a_train_with_a_request_in_flight_is_not_turned() -> None:
    trains = {"freight_1": TrainStart("yard_w", "B-to-A")}
    bus = standing(Store(evening(trains=trains)))
    drag(bus, "freight_1", "dn_e")
    seen = heard(bus, FACING)

    load(bus)

    assert seen == []


ARRIVED = {"freight_1": "yard_w", "express_2": "up_w"}
"""Where the trains stand once `express_2` has reached `up_w`."""


def arrive(bus: InProcessBus) -> None:
    """`express_2` run nose-first from `up_e` into `up_w`, where it faces
    `B-to-A`: the grant, and the allocation that records it there."""
    say(
        bus,
        "tc49/dispatch/move_granted",
        {
            "id": TO_START,
            "train": "express_2",
            "transit": "crossover.up_straight",
            "into": "up_w",
            "aspect": "clear",
        },
    )
    allocation(bus, ARRIVED)


AT_UP_W = {"express_2": TrainStart("up_w", "A-to-B")}
"""`express_2` recorded in `up_w` facing the other way than it arrives."""


def test_a_train_sent_to_its_start_block_arriving_the_other_way_is_turned() -> None:
    """When the request ends, and not before."""
    bus = standing(Store(evening(trains=AT_UP_W)))
    load(bus)

    arrive(bus)

    assert lie(bus, "express_2") == ("up_w.B-to-A", "head")

    say(bus, COMPLETED, {"id": TO_START})

    assert lie(bus, "express_2") == ("up_w.A-to-B", "rear")


def test_a_train_run_to_its_start_block_without_sensors_is_turned() -> None:
    """On a railroad run without sensors no move is granted, and the
    dispatcher says `request_completed`, then `train_placed`, then the
    allocation that records `express_2` in `up_w`. It is turned at
    `request_completed`, in a row after the one that carries it into `up_w`,
    and its first entry departs by the recorded end, `up_w.B`."""
    entry = Entry(at("06:00"), "express_2", ("up_e",))
    bus = standing(Store(evening(entry, trains=AT_UP_W)))
    load(bus)
    power(bus, "on")
    say(
        bus,
        "tc49/dispatch/route_chosen",
        {
            "id": TO_START,
            "route": ["up_e", "crossover.up_straight", "up_w"],
            "k_tried": 0,
        },
    )
    seen = heard(bus, "tc49/#")

    say(bus, COMPLETED, {"id": TO_START})
    say(bus, "tc49/dispatch/train_placed", {"train": "express_2", "block": "up_w"})
    allocation(bus, ARRIVED)
    clock(bus, "06:00")

    said = [(topic, payload) for topic, payload in seen if topic in (FACING, SUBMITTED)]
    assert [topic for topic, _ in said] == [FACING, FACING, SUBMITTED]
    assert [payload["facing"]["express_2"] for _, payload in said[:2]] == [
        "up_w.B-to-A",
        "up_w.A-to-B",
    ]
    assert lie(bus, "express_2") == ("up_w.A-to-B", "rear")
    assert said[2][1]["depart"] == "up_w.B"


def test_a_train_the_second_request_sends_to_its_start_block_is_turned() -> None:
    bus = standing(Store(evening(trains=AT_UP_W)))
    load(bus)
    reject(bus, TO_START)
    arrive(bus)

    say(bus, COMPLETED, {"id": AGAIN})

    assert lie(bus, "express_2") == ("up_w.A-to-B", "rear")


def test_a_train_whose_request_to_its_start_block_ends_elsewhere_is_not_turned() -> (
    None
):
    """The request is rejected, and `express_2` stays in `up_e`."""
    bus = standing(Store(evening(trains=AT_UP_W)))
    load(bus)
    seen = heard(bus, FACING)

    reject(bus, TO_START, "no_fit")

    assert seen == []


def test_a_train_a_person_turns_after_the_load_is_turned_back_at_the_start() -> None:
    """It keeps the facing the person gave it until the timetable starts,
    and is turned back before its first entry is released, which departs
    by the recorded end, `yard_w.B`."""
    entry = Entry(at("06:00"), "freight_1", ("dn_e",))
    bus = standing(Store(evening(entry, trains=IN_PLACE)))
    load(bus)
    say(bus, REVERSAL, {"train": "freight_1"})
    clock(bus, "05:41")

    assert lie(bus, "freight_1") == ("yard_w.B-to-A", "rear")

    seen = heard(bus, "tc49/#")
    power(bus, "on")

    said = [(topic, payload) for topic, payload in seen if topic in (FACING, SUBMITTED)]
    assert [topic for topic, _ in said] == [FACING, SUBMITTED]
    assert lie(bus, "freight_1") == ("yard_w.A-to-B", "head")
    assert said[1][1]["depart"] == "yard_w.B"


def test_a_train_turned_by_a_person_is_turned_back_at_a_start_asked_for() -> None:
    bus = standing(Store(evening(trains=IN_PLACE)))
    load(bus)
    say(bus, REVERSAL, {"train": "freight_1"})

    say(bus, START_WANTED, {})

    assert row(bus)["phase"] == "running"
    assert lie(bus, "freight_1") == ("yard_w.A-to-B", "head")


def test_with_record_on_the_schedulers_turn_adds_no_entry() -> None:
    """A person starts `evening` with the request that sends `express_2` to
    its start block still out, and switches Record on. That request ends,
    and the train is turned with the timetable `running`."""
    store = Store(evening(trains=AT_UP_W))
    bus = standing(store)
    load(bus)
    say(bus, START_WANTED, {})
    say(bus, RECORD_WANTED, {"record": True})
    assert (row(bus)["phase"], row(bus)["record"]) == ("running", True)
    arrive(bus)

    say(bus, COMPLETED, {"id": TO_START})

    assert lie(bus, "express_2") == ("up_w.A-to-B", "rear")
    assert entries(bus) == []
    held = store.document("evening")
    assert held is not None
    assert held["entries"] == []


# -- a person stops a running timetable (#1673) --------------------------------


def stop(bus: InProcessBus) -> None:
    """A person's stop."""
    say(bus, STOP_WANTED, {})


LATE = Entry(at("06:05"), "freight_1", ("dn_e",))


def test_an_entry_due_after_a_stop_is_not_released_with_power_off_and_on() -> None:
    bus = running(Store(evening(LATE, trains=IN_PLACE)))
    seen = collect(bus, SUBMITTED)
    clock(bus, "06:02", 30)

    stop(bus)

    assert row(bus)["phase"] == "stopped"
    assert row(bus)["stop"]["at"] == "06:02"

    clock(bus, "06:05")
    power(bus, "off")
    clock(bus, "06:06")
    power(bus, "on")
    clock(bus, "06:10")

    assert seen == []
    assert (row(bus)["phase"], states(bus)) == ("stopped", ["later"])


@pytest.mark.parametrize("late", [None, CLOCK, POWER, ALLOCATION])
def test_after_a_restart_a_stopped_timetable_releases_nothing(late: str | None) -> None:
    """The phase and `stop` are the retained row's, whichever of the clock,
    power and allocation rows the restart reads last."""
    store = Store(evening(LATE, trains=IN_PLACE))
    before = running(store)
    clock(before, "06:02")
    stop(before)
    rows = dict(before.last_values)
    said = dict(rows[TIMETABLE])
    del said["at"]

    bus = restarted(store, {topic: one for topic, one in rows.items() if topic != late})
    seen = collect(bus, SUBMITTED)
    if late is not None:
        say(bus, late, rows[late])
    clock(bus, "06:05")
    power(bus, "off")
    power(bus, "on")
    clock(bus, "06:10")

    assert seen == []
    assert row(bus) == said


def test_a_stop_with_a_train_under_way_cancels_nothing_and_notes_where_it_ends() -> (
    None
):
    """`express_2` runs without sensors from `up_e` into `up_w`. At
    `request_completed` the stop notes it in `up_w`, ahead of an allocation
    row, and its entry has ended at the stop."""
    entry = Entry(at("06:02"), "express_2", ("up_w",))
    bus = running(Store(evening(entry, trains=IN_PLACE)))
    clock(bus, "06:02")
    request = entries(bus)[0]["request"]
    say(
        bus,
        "tc49/dispatch/route_chosen",
        {"id": request, "route": ["up_e", "crossover.up_straight", "up_w"]},
    )
    clock(bus, "06:03", 30)
    seen = heard(bus, "tc49/dispatch/#")

    stop(bus)

    assert seen == []
    assert row(bus)["stop"] == {
        "at": "06:03",
        "trains": {"freight_1": {"at": "yard_w", "facing": "A-to-B"}},
    }

    clock(bus, "06:20")
    say(bus, COMPLETED, {"id": request})

    assert row(bus)["stop"]["trains"]["express_2"] == {"at": "up_w", "facing": "B-to-A"}
    assert (entries(bus)[0]["state"], entries(bus)[0]["ended"]) == (
        "ended",
        at("06:03"),
    )


MORNING = Timetable("morning", "crossover-yard", at("09:00"), DAY_S, IN_PLACE, ())


@pytest.mark.parametrize(("new", "phase"), [(False, "starting"), (True, "running")])
def test_a_load_or_a_new_timetable_over_a_stopped_one_has_no_stop(
    new: bool, phase: str
) -> None:
    bus = running(Store(evening(trains=IN_PLACE), MORNING))
    stop(bus)
    power(bus, "off")

    say(
        bus,
        TIMETABLE_WANTED,
        {"timetable": "morning", "new": True} if new else {"timetable": "morning"},
    )

    assert (row(bus)["timetable"], row(bus)["phase"]) == ("morning", phase)
    assert "stop" not in row(bus)


def test_a_stop_is_dropped_unless_a_timetable_is_running() -> None:
    """With none loaded, in `starting`, and in `stopped`, where `stop.at`
    stays the first stop's."""
    bus = standing(Store(evening(trains=IN_PLACE)))
    stop(bus)

    assert row(bus) == {"timetable": None}

    load(bus)
    stop(bus)

    assert row(bus)["phase"] == "starting"
    assert "stop" not in row(bus)

    power(bus, "on")
    clock(bus, "06:00")
    clock(bus, "06:02")
    stop(bus)
    clock(bus, "06:07")
    stop(bus)

    assert (row(bus)["phase"], row(bus)["stop"]["at"]) == ("stopped", "06:02")


def test_after_a_restart_a_stop_is_dropped_until_the_first_clock_row() -> None:
    store = Store(evening(trains=IN_PLACE))
    before = running(store)
    clock(before, "06:02")
    rows = {topic: one for topic, one in before.last_values.items() if topic != CLOCK}
    bus = restarted(store, rows)

    stop(bus)

    assert row(bus)["phase"] == "running"

    clock(bus, "06:03")
    stop(bus)

    assert (row(bus)["phase"], row(bus)["stop"]["at"]) == ("stopped", "06:03")


def test_a_stop_leaves_every_entry_as_it_was() -> None:
    """The 06:05 entry is held on the 06:02 one, which is out (#1673)."""
    first = Entry(at("06:02"), "freight_1", ("dn_e",))
    second = Entry(at("06:05"), "freight_1", ("dn_w",))
    bus = running(Store(evening(first, second, trains=IN_PLACE)))
    clock(bus, "06:02")
    clock(bus, "06:06", 30)
    before = entries(bus)
    assert [one["state"] for one in before] == ["out", "held"]

    stop(bus)
    clock(bus, "06:30")

    assert entries(bus) == before
