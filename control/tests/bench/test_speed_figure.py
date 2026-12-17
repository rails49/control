"""What the figure of the speed profiles names: the numbers that act in each
panel, and the key in its header (`tc49.bench.speed_figure`)."""

import dataclasses

import pytest
from matplotlib.figure import Figure

from tc49.bench.speed_figure import figure_of, key, rate_name
from tc49.bench.speed_profiles import lever, profiles


@pytest.fixture(scope="module")
def drawn() -> Figure:
    return figure_of(profiles())


def names(figure: Figure, scenario: int) -> list[str]:
    """Every text in the panels of `scenario`: two panels each for 1 to 8,
    then one each for 9 and 10."""
    first = 2 * (scenario - 1) if scenario <= 8 else scenario + 7
    panels = figure.axes[first : first + (2 if scenario <= 8 else 1)]
    return [text.get_text() for axes in panels for text in axes.texts]


def test_the_limit_is_named_where_one_number_gives_it(drawn: Figure) -> None:
    assert "maximum speed 80" in names(drawn, 1)
    assert "stopping speed 30" in names(drawn, 3)
    assert "passing speed 20" in names(drawn, 6)
    assert "stopping speed 30" in names(drawn, 8)


def test_a_far_stop_shows_the_creep_speed_and_the_creep_point(drawn: Figure) -> None:
    for scenario in range(1, 8):
        assert "creep speed 10" in names(drawn, scenario), scenario
        assert "creep point" in names(drawn, scenario), scenario
    centered = names(drawn, 8)
    assert "creep speed 10" not in centered and "creep point" not in centered


def test_a_changed_creep_speed_moves_its_mark(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("tc49.layout.momentum.CREEP_SPEED_KMH", 5.0)
    assert "creep speed 5" in names(figure_of(profiles()), 2)
    assert "creep speed 5, " in key()[3][1]


def test_the_full_power_speed_is_marked_where_the_train_gains_speed_through_it(
    drawn: Figure,
) -> None:
    assert names(drawn, 1).count("full-power speed 26.4") == 2
    assert names(drawn, 10).count("full-power speed 26.4") == 1


def test_only_the_shunting_scenario_shows_the_shunting_speed(drawn: Figure) -> None:
    assert "shunting speed 30" in names(drawn, 10)
    for scenario in range(1, 10):
        assert "shunting speed 30" not in names(drawn, scenario), scenario


def test_a_steady_rate_is_named_where_one_number_gives_it(drawn: Figure) -> None:
    assert "+20 acceleration" in names(drawn, 1)
    assert {"\u221235 deceleration", "\u22125 coasting"} <= set(names(drawn, 9))
    assert {"+30 shunting", "\u221245 shunting"} <= set(names(drawn, 10))


def test_the_rate_of_a_far_stop_has_no_name(drawn: Figure) -> None:
    """Scenario 5 slows once, for its far stop."""
    slowing = [name for name in names(drawn, 5) if name.startswith("\u2212")]
    assert len(slowing) == 1
    assert " " not in slowing[0]


def test_a_rate_that_two_numbers_give_has_no_name() -> None:
    """Shunting's deceleration is 45."""
    throttle = dataclasses.replace(lever(), deceleration=45.0)
    assert rate_name(-45.0, throttle) == "\u221245"
    assert rate_name(-45.0, dataclasses.replace(throttle, throttle=False)) == (
        "\u221245 deceleration"
    )


def test_the_key_lists_each_number_under_where_it_is_set() -> None:
    assert key() == [
        (
            "a block's properties",
            (
                "passing speed (none unless the scenario says), stopping speed"
                " 30, stop position far"
            ),
        ),
        (
            "the Stock view",
            "acceleration 20, deceleration 35, maximum speed 80, full power 33 %",
        ),
        ("settings", "scale N"),
        (
            "fixed",
            (
                "creep speed 10, creep point 30 mm and 5 % of the block before"
                " the far sensor, coasting rate 5, shunting speed 30, shunting's"
                " acceleration 30 and deceleration 45"
            ),
        ),
        ("the example", "blocks 1200 mm, transits 600 mm, train 400 mm"),
    ]


def test_the_key_is_in_the_header(drawn: Figure) -> None:
    header = "\n".join(text.get_text() for text in drawn.texts)
    for set_in, numbers in key():
        assert set_in in header and numbers in header
