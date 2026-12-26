from datetime import UTC, datetime
from unittest.mock import Mock, patch

import pytest
import requests

from osrs_clog_randomizer_wheel import runeprofile
from osrs_clog_randomizer_wheel.runeprofile import (
    InvalidName,
    ProfileNotFound,
    RuneProfileError,
    clean_rsn,
    fetch_log,
)


@pytest.mark.parametrize(
    "typed",
    [
        "Main Guy",
        "  Main   Guy ",
        "Main_Guy",
        "Main\u00a0Guy",
        "https://www.runeprofile.com/Main%20Guy",
        "runeprofile.com/Main%20Guy/",
        "https://runeprofile.com/Main%20Guy?tab=log#top",
    ],
)
def test_clean_rsn_accepts_names_and_links(typed):
    assert clean_rsn(typed) == "Main Guy"


@pytest.mark.parametrize(
    "typed", ["", "   ", "thisnameistoolong", "a/b", "<b>", "https://www.runeprofile.com/"]
)
def test_clean_rsn_rejects_impossible_names(typed):
    with pytest.raises(InvalidName):
        clean_rsn(typed)


def respond(status=200, json=None):
    response = Mock(status_code=status, ok=status < 400)
    response.json = Mock(side_effect=json) if isinstance(json, Exception) else Mock(return_value=json)
    return patch.object(runeprofile.requests, "get", return_value=response)


def test_fetch_log(profile):
    with respond(json=profile(owned=(1, 6))) as get:
        log = fetch_log("Main Guy")
    assert get.call_args.args[0].endswith("/accounts/Main%20Guy/full")
    assert (log.rsn, log.account_type, log.obtained, log.total) == ("Main Guy", "Ironman", 2, 46)
    assert log.synced_at == datetime(2026, 1, 2, 3, 4, 5, 678000, tzinfo=UTC)
    assert [i.obtained for i in log.pages[0].items] == [True, False]


def test_missing_profile():
    with respond(404), pytest.raises(ProfileNotFound):
        fetch_log("Nobody")


@pytest.mark.parametrize(
    ("status", "json", "message"),
    [
        (429, None, "limiting requests"),
        (503, None, "503"),
        (200, {"unexpected": True}, "API may have changed"),
        (200, ValueError("not json"), "API may have changed"),
    ],
)
def test_bad_responses_become_readable_errors(status, json, message):
    with respond(status, json), pytest.raises(RuneProfileError, match=message):
        fetch_log("Main Guy")


def test_connection_failure():
    with (
        patch.object(runeprofile.requests, "get", side_effect=requests.ConnectionError),
        pytest.raises(RuneProfileError, match="Couldn't reach"),
    ):
        fetch_log("Main Guy")
