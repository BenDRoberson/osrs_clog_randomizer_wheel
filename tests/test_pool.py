import random
from collections import Counter

import pytest

from osrs_clog_randomizer_wheel import pool
from osrs_clog_randomizer_wheel.runeprofile import Item

ALL = ["Bosses", "Clues", "Other"]


def names(options):
    return [o.name for o in options]


def missing(option):
    return [(player, names(items)) for player, items in option.missing]


def test_sections_keep_log_order(log):
    assert pool.sections([log()]) == ALL
    assert pool.sections([]) == []


def test_pages_skip_finished_and_switched_off_sections(log):
    assert names(pool.page_options([log()], ALL)) == ["Zulrah", "Barrows", "Easy Clues", "All Pets"]
    assert names(pool.page_options([log()], ["Bosses"])) == ["Zulrah", "Barrows"]
    assert pool.page_options([log()], []) == []


def test_page_lists_what_is_missing(log):
    [zulrah, _] = pool.page_options([log(owned=(1,))], ["Bosses"])
    assert missing(zulrah) == [("Main Guy", ["Pet"])]
    assert (zulrah.total, zulrah.icon_id) == (2, 1)


def test_items_on_two_pages_appear_once(log):
    options = pool.item_options([log()], ["Bosses", "Other"])
    assert Counter(names(options)) == Counter(["Fang", "Pet", "Helm", "Plate", "Beaver"])
    pet = next(o for o in options if o.name == "Pet")
    assert pet.detail == "Zulrah, All Pets"


def test_items_name_sources_in_switched_off_sections(log):
    pet = next(o for o in pool.item_options([log()], ["Other"]) if o.name == "Pet")
    assert pet.detail == "Zulrah, All Pets"


def test_balanced_weights_match_picking_a_page_then_an_item(log):
    weights = {o.name: o.weight for o in pool.item_options([log()], ALL)}
    assert weights["Fang"] == pytest.approx(1 / 2)
    assert weights["Pet"] == pytest.approx(1 / 2 + 1 / 2)  # Zulrah, or All Pets
    assert weights["Clue 100"] == pytest.approx(1 / 40)
    assert sum(weights.values()) == pytest.approx(4)  # one per open page


def test_group_pages_need_something_for_everyone(log):
    a, b = log("A", owned=(1, 2)), log("B", owned=(3,))
    options = pool.page_options([a, b], ["Bosses"])
    assert names(options) == ["Barrows"]
    assert missing(options[0]) == [("A", ["Helm", "Plate"]), ("B", ["Plate"])]


def test_group_items_are_missing_for_everyone(log):
    a, b = log("A", owned=(1,)), log("B", owned=(3,))
    assert set(names(pool.item_options([a, b], ["Bosses"]))) == {"Pet", "Plate"}


def test_removed_options_are_left_out(log):
    assert names(pool.page_options([log()], ["Bosses"], {"page:Bosses/Zulrah"})) == ["Barrows"]
    left = pool.item_options([log()], ["Bosses"], {"item:1"})
    assert set(names(left)) == {"Pet", "Helm", "Plate"}
    # Zulrah has one item left, so that item now gets the whole page's share.
    assert next(o for o in left if o.name == "Pet").weight == pytest.approx(1)


@pytest.mark.parametrize("balanced", [True, False])
def test_draws_follow_the_odds(log, balanced):
    options = pool.item_options([log()], ALL, balanced=balanced)
    rng = random.Random(7)
    draws = 40_000
    clues = sum(options[pool.draw(options, rng)].name.startswith("Clue") for _ in range(draws))
    expected = 1 / 4 if balanced else 40 / 45
    assert clues / draws == pytest.approx(expected, abs=0.01)


def test_own_options_ignore_blanks_and_keep_repeats():
    options = pool.own_options("Barrows\n\n  Farm   run \nBarrows\n")
    assert names(options) == ["Barrows", "Farm run", "Barrows"]
    assert len({o.key for o in options}) == 3
    assert pool.own_options(" \n") == []


def test_remove_line_drops_only_one_match():
    assert pool.remove_line("A\nB\nA", "A") == "B\nA"
    assert pool.remove_line("Farm   run\nB", "Farm run") == "B"
    assert pool.remove_line("A", "missing") == "A"


def test_summarize_collapses_repeats():
    items = [Item(n, name, False) for n, name in enumerate(["Page", "Ring", "Page"])]
    assert pool.summarize(items) == [(0, "Page ×2"), (1, "Ring")]
