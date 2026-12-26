"""Load a player's collection log from the public RuneProfile API."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import quote, unquote, urlsplit

import requests

API_URL = "https://api.runeprofile.com/v1/accounts/{name}/full"
SETUP_GUIDE_URL = "https://runeprofile.com/info/guide"
# RuneProfile asks apps to identify themselves. If you want them to be able to
# reach you, add a contact, e.g. "osrs-clog-randomizer-wheel (@yourdiscord)".
USER_AGENT = "osrs-clog-randomizer-wheel"
TIMEOUT_SECONDS = 15

_VALID_RSN = re.compile(r"[A-Za-z0-9][A-Za-z0-9 -]{0,11}")


class RuneProfileError(Exception):
    """A problem the user should see. The message is written for them."""


class InvalidName(RuneProfileError):
    pass


class ProfileNotFound(RuneProfileError):
    pass


@dataclass(frozen=True)
class Item:
    id: int
    name: str
    obtained: bool


@dataclass(frozen=True)
class Page:
    section: str
    name: str
    items: tuple[Item, ...]


@dataclass(frozen=True)
class Log:
    rsn: str
    account_type: str
    obtained: int
    total: int
    synced_at: datetime | None
    pages: tuple[Page, ...]


def clean_rsn(text: str) -> str:
    """Turn what someone typed or pasted (a name or a profile link) into an RSN."""
    text = text.strip()
    if "runeprofile.com/" in text.lower():
        url = text if "://" in text else f"https://{text}"
        text = unquote(urlsplit(url).path.strip("/").split("/")[0])
    name = " ".join(re.sub(r"[_+\s]", " ", text).split())
    if not _VALID_RSN.fullmatch(name):
        raise InvalidName(
            "RSNs are 1 to 12 letters, numbers, spaces or hyphens. "
            "You can also paste a RuneProfile link."
        )
    return name


def fetch_log(rsn: str) -> Log:
    """Download one player's full collection log."""
    try:
        response = requests.get(
            API_URL.format(name=quote(rsn, safe="")),
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT_SECONDS,
        )
    except requests.RequestException as error:
        raise RuneProfileError(
            "Couldn't reach RuneProfile. Check your connection, or try again in a minute."
        ) from error

    if response.status_code == 404:
        raise ProfileNotFound("There's no RuneProfile with that name.")
    if response.status_code == 429:
        raise RuneProfileError(
            "RuneProfile is limiting requests right now. Try again in a minute."
        )
    if not response.ok:
        raise RuneProfileError(
            f"RuneProfile returned an error ({response.status_code}). Try again in a minute."
        )

    try:
        return parse_log(response.json())
    except (ValueError, KeyError, TypeError) as error:
        raise RuneProfileError(
            "RuneProfile sent back something this app doesn't understand. "
            "Their API may have changed."
        ) from error


def parse_log(data: dict) -> Log:
    clog = data["collectionLog"]
    return Log(
        rsn=data["username"],
        account_type=(data.get("accountType") or {}).get("name", ""),
        obtained=clog["obtained"],
        total=clog["total"],
        synced_at=_parse_utc(data.get("updatedAt")),
        pages=tuple(
            Page(
                section=tab["name"],
                name=page["name"],
                items=tuple(
                    Item(item["id"], item["name"], item["quantity"] > 0)
                    for item in page["items"]
                ),
            )
            for tab in clog["tabs"]
            for page in tab["pages"]
        ),
    )


def _parse_utc(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
