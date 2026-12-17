"""The recorded speed profiles: `profiles()` against
`benchmarks/expected/speed-profiles.json`, and what each scenario there shows.
"""

import json
from itertools import pairwise
from typing import Any

import pytest

from tc49.bench.speed_profiles import profiles, recorded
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


def test_a_changed_creep_speed_moves_the_rows_of_scenario_2(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("tc49.layout.momentum.CREEP_SPEED_KMH", 5.0)
    now = json.loads(recorded(profiles()))["scenarios"][1]
    assert now["rows"] != committed()["scenarios"][1]["rows"]


# --- what each committed scenario shows ---------------------------------------
#
# A row of scenarios 1 to 8 is [seconds, front, speed, limit, aspect], and of
# 9 and 10 [seconds, speed, lever].


def rows(scenario: int) -> list[list[Any]]:
    return committed()["scenarios"][scenario - 1]["rows"]


def sensors(block: str) -> tuple[int, int]:
    """Where the entry sensor and the far sensor of `block` are, in mm along
    a line of blocks `a`, `b` and so on, each of the parameters' length, with
    a transit of the parameters' length between two."""
    given = committed()["parameters"]
    entry = "abcdef".index(block) * (given["block_mm"] + given["transit_mm"])
    return entry, entry + given["block_mm"]


def speeds_in(scenario: int, block: str) -> list[float]:
    """The speeds while the front is between `block`'s two sensors."""
    entry, far = sensors(block)
    return [speed for _, front, speed, _, _ in rows(scenario) if entry <= front <= far]


def test_1_runs_at_maximum_speed_and_makes_a_far_stop_in_f() -> None:
    (c, _), (f, far) = sensors("c"), sensors("f")
    assert {speed for _, front, speed, _, _ in rows(1) if c <= front <= f} == {80.0}
    _, front, speed, _, _ = rows(1)[-1]
    assert speed == 0.0
    assert far <= front <= far + 20


def test_2_only_slows_from_the_entry_sensor_of_b_to_creep_speed() -> None:
    slowing = speeds_in(2, "b")
    assert all(later <= earlier for earlier, later in pairwise(slowing))
    assert slowing[0] > 10.0
    assert slowing[-1] == 10.0


def test_3_is_held_to_the_stopping_speed_in_b() -> None:
    assert max(speeds_in(3, "b")) <= 30.0


def test_4_slows_for_the_stop_signal_of_c_and_speeds_up_once_it_leaves_stop() -> None:
    entry, far = sensors("c")
    in_c = [row for row in rows(4) if entry <= row[1] <= far]
    slowing = [speed for *_, speed, _, aspect in in_c if aspect == "stop"]
    after = [speed for *_, speed, _, aspect in in_c if aspect != "stop"]
    assert in_c[0][4] == "stop" and in_c[-1][4] != "stop"
    assert len(slowing) > 1
    assert all(later < earlier for earlier, later in pairwise(slowing))
    assert after[0] > slowing[-1]
    assert all(later >= earlier for earlier, later in pairwise(after))


def before(scenario: int, block: str) -> list[list[Any]]:
    """The rows while the front is in the transit into `block`."""
    entry, _ = sensors(block)
    transit = committed()["parameters"]["transit_mm"]
    return [row for row in rows(scenario) if entry - transit < row[1] < entry]


def test_6_slows_to_the_passing_speed_of_c_in_the_transit_before_it() -> None:
    in_transit = before(6, "c")
    assert {(limit, aspect) for *_, limit, aspect in in_transit} == {(20.0, "caution")}
    slowing = [speed for _, _, speed, _, _ in in_transit]
    assert slowing[0] > 20.0 and slowing[-1] == 20.0
    assert all(later <= earlier for earlier, later in pairwise(slowing))
    assert set(speeds_in(6, "c")) == {20.0}


def test_6_goes_back_to_its_maximum_speed_from_the_far_sensor_of_c() -> None:
    in_transit = before(6, "d")
    assert {(limit, aspect) for *_, limit, aspect in in_transit} == {(80.0, "stop")}
    assert in_transit[-1][2] == 80.0


def test_7_runs_the_transit_into_c_at_its_maximum_speed_and_stops_in_c() -> None:
    """`c` gives the passing speed of scenario 6, and its far signal shows
    `stop`."""
    in_transit = before(7, "c")
    assert {tuple(row[2:]) for row in in_transit} == {(80.0, 80.0, "stop")}
    slowing = speeds_in(7, "c")
    assert slowing[0] > 70.0
    assert all(later <= earlier for earlier, later in pairwise(slowing))
    _, far = sensors("c")
    _, front, speed, _, _ = rows(7)[-1]
    assert speed == 0.0
    assert far <= front <= far + 20


def test_8_stands_with_its_middle_at_the_middle_of_c() -> None:
    entry, far = sensors("c")
    front_at = (entry + far + committed()["parameters"]["train_mm"]) / 2
    _, front, speed, _, _ = rows(8)[-1]
    assert speed == 0.0
    assert front_at - 20 <= front <= front_at + 20


def test_9_coasts_at_5_km_h_per_second_once_the_lever_is_lowered() -> None:
    coasting = [(at, speed) for at, speed, lever in rows(9) if speed > lever == 40.0]
    (began, fastest), (ended, slowest) = coasting[0], coasting[-1]
    assert fastest > 75.0 and slowest < 45.0
    rate = (fastest - slowest) / (ended - began)
    assert rate == pytest.approx(5.0, abs=0.05)


def test_10_never_passes_30_while_shunting() -> None:
    shunting_until = 10.0
    assert max(speed for at, speed, _ in rows(10) if at < shunting_until) == 30.0
