"""Download the item icons the page shows. Run this after a game update:

    uv run scripts/update_icons.py

It only fetches icons that aren't in the file yet, a few at a time. Visitors
never load anything from RuneProfile or RuneLite because of icons: the page
sends them its own copy. Without the file, the page works but has no icons.
"""

import zipfile
from concurrent.futures import ThreadPoolExecutor

import requests

from osrs_clog_randomizer_wheel.icons import ICONS_FILE
from osrs_clog_randomizer_wheel.runeprofile import USER_AGENT

# Lists every item in the collection log.
MANIFEST_URL = "https://api.runeprofile.com/manifest"
ICON_URL = "https://static.runelite.net/cache/item/icon/{id}.png"
AT_ONCE = 4


def main() -> None:
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    manifest = session.get(MANIFEST_URL, timeout=15)
    manifest.raise_for_status()

    icons: dict[str, bytes] = {}
    if ICONS_FILE.exists():
        with zipfile.ZipFile(ICONS_FILE) as file:
            icons = {name: file.read(name) for name in file.namelist()}
    new = [i for i in manifest.json()["collectionLogItemIds"] if f"{i}.png" not in icons]

    def download(item_id: int) -> tuple[int, bytes | None]:
        response = session.get(ICON_URL.format(id=item_id), timeout=15)
        if response.status_code == 404:
            return item_id, None
        response.raise_for_status()
        return item_id, response.content

    missing = []
    with ThreadPoolExecutor(AT_ONCE) as workers:
        for item_id, image in workers.map(download, new):
            if image is None:
                missing.append(item_id)
            else:
                icons[f"{item_id}.png"] = image

    # PNGs are already compressed. A fixed date keeps the file the same if nothing changed.
    with zipfile.ZipFile(ICONS_FILE, "w", zipfile.ZIP_STORED) as file:
        for name in sorted(icons, key=lambda n: int(n.removesuffix(".png"))):
            file.writestr(zipfile.ZipInfo(name), icons[name])

    print(f"Added {len(new) - len(missing)} icons. {ICONS_FILE.name} now has {len(icons)}.")
    if missing:
        print(f"No icon available yet for item IDs: {', '.join(map(str, missing))}")


if __name__ == "__main__":
    main()
