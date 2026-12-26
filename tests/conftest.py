import pytest

from osrs_clog_randomizer_wheel.runeprofile import parse_log

# (id, name) of every item on each made-up page. "Pet" sits on two pages.
PAGES = {
    "Bosses": {"Zulrah": [(1, "Fang"), (2, "Pet")], "Barrows": [(3, "Helm"), (4, "Plate")]},
    "Clues": {"Easy Clues": [(n, f"Clue {n}") for n in range(100, 140)]},
    "Other": {"All Pets": [(2, "Pet"), (5, "Beaver")], "Done": [(6, "Finished")]},
}


@pytest.fixture(scope="session")
def profile():
    """Build a RuneProfile API response for a player who owns the given items."""

    def build(name="Main Guy", owned=(6,)):
        return {
            "username": name,
            "accountType": {"id": 1, "key": "ironman", "name": "Ironman"},
            "updatedAt": "2026-01-02 03:04:05.678",
            "collectionLog": {
                "obtained": len(owned),
                "total": 46,
                "tabs": [
                    {
                        "name": section,
                        "pages": [
                            {
                                "name": page,
                                "items": [
                                    {"id": i, "name": n, "quantity": int(i in owned)}
                                    for i, n in items
                                ],
                            }
                            for page, items in pages.items()
                        ],
                    }
                    for section, pages in PAGES.items()
                ],
            },
        }

    return build


@pytest.fixture(scope="session")
def log(profile):
    return lambda *args, **kwargs: parse_log(profile(*args, **kwargs))
