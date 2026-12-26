"""Item icons, from a file that scripts/update_icons.py makes. They are optional."""

import base64
import zipfile
from functools import cache
from pathlib import Path

ICONS_FILE = Path(__file__).with_name("icons.zip")


@cache
def _load() -> dict[str, str]:
    if not ICONS_FILE.exists():
        return {}
    with zipfile.ZipFile(ICONS_FILE) as file:
        return {
            name.removesuffix(".png"): "data:image/png;base64,"
            + base64.b64encode(file.read(name)).decode()
            for name in file.namelist()
        }


def icon(item_id: int | None) -> str:
    """An image address for the item's icon, or "" if there isn't one."""
    return _load().get(str(item_id), "")
