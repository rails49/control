"""The recorded speed profiles: `profiles()` against
`benchmarks/expected/speed-profiles.json`, and what each scenario there shows.
"""

import json
from itertools import pairwise
from typing import Any

import pytest

from tc49.bench.speed_profiles import clear_road, profiles, recorded
from tests.harness import ROOT

COMMITTED = ROOT / "benchmarks" / "expected" / "speed-profiles.json"


def committed() -> Any:
    return json.loads(COMMITTED.read_text())


def test_the_committed_profiles_are_what_the_apps_do_now() -> None:
    now = json.loads(recorded(profiles()))
    was = committed()
    stale = "run `uv run tc49 speed-profiles` and read the diff"
    assert now["parameters"] == was["parameters"], stale
    assert [each["title"] for each in now["scenarios"]] == [
        each["title"] for each in was["scenarios"]
    ], stale
    for ran, kept in zip(now["scenarios"], was["scenarios"], strict=True):
        assert ran == kept, f"{kept['title']}: {stale}"


def test_the_example_train_accelerates_at_20_and_slows_at_35() -> None:
    given = committed()["parameters"]
    assert (given["acceleration"], given["deceleration"]) == (20.0, 35.0)


def test_the_twelve_scenarios_and_their_order() -> None:
    assert [each["title"] for each in committed()["scenarios"]] == [
        "1. Clear road",
        "2. The first block gives a passing speed",
        "3. The second block gives a passing speed",
        "4. A passing speed, then a lower one",
        "5. A passing speed, then a higher one",
        "6. A centered stop, at the block's stopping speed",
        "7. A far stop, coming in below the block's stopping speed",
        "8. Starting from mid-block, in a block that gives a passing speed",
        "9. Behind a slower train: the far signal leaves stop",
        "10. A short block",
        "11. A throttle: lever, coasting and brake",
        "12. A throttle in shunting",
    ]


def test_a_changed_creep_speed_moves_the_rows_of_a_far_stop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("tc49.layout.momentum.CREEP_SPEED_KMH", 5.0)
    (now,) = json.loads(recorded([clear_road()]))["scenarios"]
    assert now["rows"] != committed()["scenarios"][0]["rows"]


# --- what each committed scenario shows ---------------------------------------
#
# A row of scenarios 1 to 10 is [seconds, front, speed, limit, aspect], and of
# 11 and 12 [seconds, speed, lever].


def rows(scenario: int) -> list[list[Any]]:
    return committed()["scenarios"][scenario - 1]["rows"]


def sensors(block: str, transit: int | None = None) -> tuple[int, int]:
    """Where the entry sensor and the far sensor of `block` are, in mm along
    a line of blocks `a`, `b` and so on, each of the parameters' length, with
    `transit` mm between two, the parameters' where None."""
    given = committed()["parameters"]
    between = given["transit_mm"] if transit is None else transit
    entry = "abcdef".index(block) * (given["block_mm"] + between)
    return entry, entry + given["block_mm"]


def speeds(scenario: int, begins: float, ends: float) -> list[float]:
    """The speeds while the front is from `begins` to `ends`."""
    return [speed for _, front, speed, *_ in rows(scenario) if begins <= front <= ends]


def speeds_in(scenario: int, block: str) -> list[float]:
    """The speeds while the front is between `block`'s two sensors."""
    return speeds(scenario, *sensors(block))


def stands_at(scenario: int, far: int) -> bool:
    """Whether the train ends standing, its front at the sensor at `far`."""
    _, front, speed, *_ = rows(scenario)[-1]
    return speed == 0.0 and far <= front <= far + 20


def test_1_runs_at_its_maximum_speed_and_makes_a_far_stop_in_d() -> None:
    (b, _), (d, far) = sensors("b"), sensors("d")
    assert set(speeds(1, b, d)) == {80.0}
    assert stands_at(1, far)


def in_transit(scenario: int, left: str, entered: str) -> list[float]:
    """The speeds while the front is past `left`'s far sensor and short of
    `entered`'s entry sensor."""
    (_, far), (entry, _) = sensors(left), sensors(entered)
    return speeds(scenario, far, entry)


def slows_to(kmh: float, written: list[float]) -> bool:
    """Whether `written` comes down to `kmh` and stays there."""
    return written[-1] == kmh and written == sorted(written, reverse=True)


def test_2_speeds_up_in_the_transit_to_b_and_slows_to_its_passing_speed_in_it() -> None:
    assert all(
        earlier < later for earlier, later in pairwise(speeds(2, 0, sensors("b")[0]))
    )
    assert slows_to(20.0, speeds_in(2, "b"))
    assert set(speeds_in(2, "c")) == {80.0}


def test_3_is_at_80_up_to_c_and_slows_to_its_passing_speed_in_it() -> None:
    assert set(speeds_in(3, "b")) == {80.0}
    assert set(in_transit(3, "b", "c")) == {80.0}
    assert slows_to(20.0, speeds_in(3, "c"))
    assert in_transit(3, "c", "d")[-1] == 80.0


def test_4_is_at_40_in_the_transit_before_c_and_slows_to_20_in_it() -> None:
    assert slows_to(40.0, speeds_in(4, "b"))
    assert set(in_transit(4, "b", "c")) == {40.0}
    assert slows_to(20.0, speeds_in(4, "c"))


def test_5_speeds_up_from_20_to_40_in_the_transit_before_c() -> None:
    assert slows_to(20.0, speeds_in(5, "b"))
    rising = in_transit(5, "b", "c")
    assert 20.0 < rising[0] < rising[-1] == 40.0
    assert set(speeds_in(5, "c")) == {40.0}


def test_6_holds_the_stopping_speed_in_d_and_stands_at_its_middle() -> None:
    assert speeds_in(6, "d").count(40.0) > 1
    entry, far = sensors("d")
    front_at = (entry + far + committed()["parameters"]["train_mm"]) / 2
    _, front, speed, *_ = rows(6)[-1]
    assert speed == 0.0
    assert front_at - 20 <= front <= front_at + 20


def test_7_comes_into_d_below_its_stopping_speed_and_speeds_up_to_it() -> None:
    entry, far = sensors("d", transit=50)
    in_d = speeds(7, entry, far)
    assert in_d[0] < 40.0
    # It is at 40 for 0.1 s, between two rows.
    assert max(in_d) == pytest.approx(40.0, abs=0.5)
    assert stands_at(7, far)


def test_8_starts_mid_block_and_is_held_to_the_passing_speed_of_a() -> None:
    assert rows(8)[0][1] == 800
    assert max(speeds_in(8, "a")) == 20.0
    assert set(speeds_in(8, "b")) == {80.0}


def test_9_slows_for_the_stop_signal_of_c_then_goes_to_its_passing_speed() -> None:
    entry, far = sensors("c")
    in_c = [row for row in rows(9) if entry <= row[1] <= far]
    slowing = [speed for *_, speed, _, aspect in in_c if aspect == "stop"]
    after = [speed for *_, speed, _, aspect in in_c if aspect != "stop"]
    assert in_c[0][4] == "stop" and in_c[-1][4] != "stop"
    assert len(slowing) > 1
    assert all(later < earlier for earlier, later in pairwise(slowing))
    assert after[0] > 20.0
    assert all(later <= earlier for earlier, later in pairwise(after))
    assert set(after[after.index(20.0) :]) == {20.0}


def test_11_coasts_at_5_km_h_per_second_once_the_lever_is_lowered() -> None:
    coasting = [(at, speed) for at, speed, lever in rows(11) if speed > lever == 40.0]
    (began, fastest), (ended, slowest) = coasting[0], coasting[-1]
    assert fastest > 75.0 and slowest < 45.0
    rate = (fastest - slowest) / (ended - began)
    assert rate == pytest.approx(5.0, abs=0.05)


def test_12_never_passes_30_while_shunting() -> None:
    shunting_until = 10.0
    assert max(speed for at, speed, _ in rows(12) if at < shunting_until) == 30.0
