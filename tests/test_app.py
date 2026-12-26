"""Drive the whole page with a fake API. test_browser.py covers the animation."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from osrs_clog_randomizer_wheel import runeprofile, spinner, ui

APP = Path(ui.__file__).with_name("app.py")


@pytest.fixture
def api(log):
    """RuneProfile, but with only these players in it."""
    st.cache_data.clear()
    players = {
        "main guy": log("Main Guy"),
        "friend": log("Friend", owned=(1, 2, 6)),
        "new": log("New", owned=()),
        "maxed": log("Maxed", owned=range(200)),
    }

    def fetch(name):
        if name not in players:
            raise runeprofile.ProfileNotFound("There's no RuneProfile with that name.")
        return players[name]

    with patch.object(runeprofile, "fetch_log", side_effect=fetch) as mock:
        yield mock


@pytest.fixture
def icons(request, monkeypatch):
    """Fake icons. The icon file is optional, so a test can also ask for none."""
    exist = getattr(request, "param", True)

    def icon(item_id):
        return f"data:image/png;base64,{item_id}" if exist and item_id else ""

    monkeypatch.setattr(ui, "icon", icon)
    monkeypatch.setattr(spinner, "icon", icon)
    return exist


@pytest.fixture
def app(api, icons):
    return AppTest.from_file(str(APP), default_timeout=20)


def load(app, rsn="Main Guy", mode=ui.PAGES):
    app.query_params["rsn"] = rsn
    app.query_params["mode"] = mode
    app.run()
    assert not app.exception
    return app


def roll(app, button="roll"):
    """Click a button that rolls, then report that the animation finished."""
    app.button(key=button).click().run()
    assert not app.exception
    spin = app.session_state["spin"]
    assert spin and not spin.landed
    land(app)
    return app.session_state["result"].option


def land(app, spin_id=None):
    # AppTest can't run the component's JavaScript, so call its callback directly.
    state = app.session_state
    fake = SimpleNamespace(
        spin=state["spin"],
        spin_for=state["spin_for"],
        history=state["history"],
        result=state["result"],
    )
    event = SimpleNamespace(landed=spin_id or state["spin"].id)

    class State(dict):
        __getattr__ = dict.__getitem__
        __setattr__ = dict.__setitem__

    session = State(vars(fake) | {ui.SPINNER_KEY: event})
    with patch.object(ui.st, "session_state", session):
        ui._landed()
    state["result"] = session.result
    app.run()
    assert not app.exception


def text(app):
    parts = [*app.markdown, *app.caption, *app.subheader, *app.info, *app.error, *app.warning]
    return "\n".join(p.value for p in parts).replace("\\", "")


def test_starts_by_asking_for_a_name(app):
    app.run()
    assert not app.exception
    assert "Enter your RSN" in app.info[0].value
    assert not app.button


def test_roll_a_log_page(app):
    load(app)
    assert "**Main Guy** · Ironman · 1 / 46 slots" in text(app)
    assert app.pills(key="sections").options == ["Bosses 2", "Clues 1", "Other 1"]
    app.button(key="roll").click().run()
    # Nothing is revealed, and nothing can be clicked twice, until it lands.
    assert app.button(key="roll").disabled
    assert not app.subheader
    winner = app.session_state["spin"].winner
    land(app)
    assert app.subheader[0].value.replace("\\", "") == winner.name
    assert "Missing" in text(app)
    assert app.button(key="roll").label == "Spin again"
    assert "search=" in app.link_button[0].url


@pytest.mark.parametrize("icons", [True, False], ids=["icons", "no-icons"], indirect=True)
def test_result_shows_missing_items_as_slots(app, icons):
    load(app)
    app.pills(key="sections").set_value(["Clues"]).run()
    roll(app)
    assert "Obtained: :yellow[**0/40**]" in text(app)
    assert "Missing 40, including:" in text(app)
    short, full = [h.proto.body for h in app.get("html") if '<ul class="slots">' in h.proto.body]
    assert (short.count("<li>"), full.count("<li>")) == (ui.MISSING_SHOWN, 40)
    assert ("base64,100" in short) == icons


def test_item_names_cannot_add_html():
    with patch.object(ui.st, "html") as html:
        ui._slots([(1, "<b>Bob's</b> & co")])
    assert "<span>&lt;b&gt;Bob&#x27;s&lt;/b&gt; &amp; co</span>" in html.call_args.args[0]


def test_roll_an_item_with_sections_off(app):
    load(app, mode=ui.ITEMS)
    app.pills(key="sections").set_value(["Bosses"]).run()
    assert roll(app).name in {"Fang", "Pet", "Helm", "Plate"}
    assert "Found on" in text(app)
    assert "type=item&id=" in app.link_button[0].url


def test_section_choice_survives_changing_mode_and_counts(app):
    load(app)
    app.pills(key="sections").set_value(["Bosses"]).run()
    app.segmented_control(key="mode").set_value(ui.OWN).run()
    app.segmented_control(key="mode").set_value(ui.ITEMS).run()
    assert not app.exception
    assert app.pills(key="sections").value == ["Bosses"]
    assert app.pills(key="sections").options == ["Bosses 4", "Clues 40", "Other 2"]


def test_equal_odds_changes_the_board(app):
    load(app, mode=ui.ITEMS)
    app.button(key="roll").click().run()
    app.segmented_control(key="odds").set_value(ui.EQUAL).run()
    assert app.session_state["spin"] is None


def test_changing_a_filter_mid_spin_cancels_it(app):
    load(app)
    app.button(key="roll").click().run()
    old = app.session_state["spin"].id
    app.pills(key="sections").set_value(["Bosses"]).run()
    assert app.session_state["spin"] is None
    assert not app.button(key="roll").disabled
    app.button(key="roll").click().run()
    land(app, spin_id=old)  # a late message from the cancelled spin
    assert app.session_state["result"] is None
    assert not app.session_state["history"]


def test_sound_can_be_switched_off_mid_spin(app):
    load(app)
    app.button(key="roll").click().run()
    spin = app.session_state["spin"].id
    app.toggle(key="sound").set_value(False).run()
    assert not app.exception
    assert app.session_state["spin"].id == spin
    app.segmented_control(key="mode").set_value(ui.OWN).run()
    assert app.toggle(key="sound").value is False


def test_remove_and_put_back(app):
    load(app)
    app.pills(key="sections").set_value(["Bosses"]).run()
    first = roll(app)
    second = roll(app, "remove")
    assert {first.name, second.name} == {"Zulrah", "Barrows"}
    app.button(key="remove").click().run()
    assert "You've removed everything" in text(app)
    assert app.button(key="roll").disabled
    app.button(key="put_back").click().run()
    assert not app.button(key="roll").disabled
    assert not app.session_state["removed"]


def test_history_lists_newest_first_and_clears(app):
    load(app)
    rolled = [roll(app).name for _ in range(3)]
    listed = next(m.value for m in app.markdown if m.value.startswith("3\\."))
    assert [line.split("**")[1].replace("\\", "") for line in listed.split("\n")] == rolled[::-1]
    app.button(key="clear").click().run()
    assert not app.session_state["history"]


def test_group_spin(app):
    app.query_params["friends"] = ["friend"]
    load(app)
    assert app.pills(key="sections").options == ["Bosses 1", "Clues 1", "Other 1"]
    app.pills(key="sections").set_value(["Bosses"]).run()
    assert roll(app).name == "Barrows"
    assert "**Main Guy** needs 2" in text(app) and "**Friend** needs 2" in text(app)


def test_a_bad_friend_name_blocks_rolling(app):
    app.query_params["friends"] = ["friend", "ghost"]
    load(app)
    assert app.error[0].proto.title == "Couldn't load ghost"
    assert "setup guide" in app.error[0].value
    assert not app.button


def test_the_same_player_twice_counts_once(app):
    app.query_params["friends"] = ["main_guy"]
    load(app)
    assert roll(app).missing[0][0] == "Main Guy"
    assert len(app.session_state["result"].players) == 1


def test_empty_log_warns_but_still_rolls(app):
    load(app, "New")
    assert "hasn't been synced" in app.warning[0].value
    assert not app.button(key="roll").disabled


def test_nothing_left(app):
    load(app, "Maxed")
    assert "Congratulations" in app.info[0].value
    assert app.button(key="roll").disabled


def test_no_sections(app):
    load(app)
    app.pills(key="sections").set_value([]).run()
    assert "Turn on at least one section" in app.info[0].value


def test_own_list_works_without_runeprofile(app, api):
    load(app, "", ui.OWN)
    assert "Add at least one option" in app.info[0].value
    app.text_area(key="own_text").set_value("Barrows\n\n  *Farm*   run ").run()
    first = roll(app).name
    second = roll(app, "remove").name
    assert {first, second} == {"Barrows", "*Farm* run"}
    assert not app.link_button
    assert app.subheader[0].value.replace("\\", "") == second
    app.button(key="remove").click().run()
    assert not app.text_area(key="own_text").value.strip()
    assert "Add at least one option" in app.info[0].value
    api.assert_not_called()


def test_refresh_fetches_again(app, api):
    load(app)
    app.run()
    assert api.call_count == 1
    app.button(key="refresh").click().run()
    assert api.call_count == 2


def test_names_stay_in_the_address_when_the_boxes_are_hidden(app):
    app.query_params["friends"] = ["friend"]
    load(app, "https://www.runeprofile.com/main%20guy")
    assert app.query_params["rsn"] == "Main Guy"
    app.segmented_control(key="mode").set_value(ui.OWN).run()
    assert app.query_params["rsn"] == "Main Guy"
    assert app.query_params["friends"] == "Friend"
    app.segmented_control(key="mode").set_value(ui.PAGES).run()
    assert "**Friend**" in text(app)
    app.multiselect(key="friends").set_value([]).run()
    assert "friends" not in app.query_params
