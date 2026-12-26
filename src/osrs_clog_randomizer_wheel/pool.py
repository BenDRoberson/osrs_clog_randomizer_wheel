"""What can be rolled, and how likely each option is. No Streamlit in here."""

import random
from collections import Counter
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass

from osrs_clog_randomizer_wheel.runeprofile import Item, Log, Page


@dataclass(frozen=True)
class Option:
    """One thing the wheel or reel can land on."""

    key: str
    name: str
    detail: str = ""
    weight: float = 1.0
    item_id: int | None = None
    # The item whose picture stands for this option.
    icon_id: int | None = None
    # For log pages: how many items are on the page, and (player, items they still need).
    total: int = 0
    missing: tuple[tuple[str, tuple[Item, ...]], ...] = ()


def sections(logs: Sequence[Log]) -> list[str]:
    """Section names (Bosses, Raids, ...) in the order the log shows them."""
    return list(dict.fromkeys(page.section for page in logs[0].pages)) if logs else []


def page_options(
    logs: Sequence[Log], enabled: Collection[str], removed: Collection[str] = ()
) -> list[Option]:
    """Log pages where every player still needs at least one item."""
    if not logs:
        return []
    by_player = [{(p.section, p.name): p for p in log.pages} for log in logs]
    options = []
    for place in by_player[0]:
        section, name = place
        key = f"page:{section}/{name}"
        if section not in enabled or key in removed:
            continue
        missing = tuple(
            (log.rsn, tuple(i for i in pages[place].items if not i.obtained))
            for log, pages in zip(logs, by_player, strict=True)
            if place in pages
        )
        if len(missing) == len(logs) and all(items for _, items in missing):
            items = by_player[0][place].items
            options.append(
                Option(
                    key,
                    name,
                    detail=section,
                    icon_id=items[0].id,  # Often the boss's pet.
                    total=len(items),
                    missing=missing,
                )
            )
    return options


def item_options(
    logs: Sequence[Log],
    enabled: Collection[str],
    removed: Collection[str] = (),
    *,
    balanced: bool = True,
) -> list[Option]:
    """Items every player is missing. Each item appears once.

    balanced=True gives the odds of picking a random page and then a random
    missing item on it. balanced=False gives every item the same chance.
    """
    if not logs:
        return []
    owned = {i.id for log in logs for p in log.pages for i in p.items if i.obtained}

    def still_needed(page: Page) -> dict[int, str]:
        return {
            i.id: i.name
            for i in page.items
            if i.id not in owned and f"item:{i.id}" not in removed
        }

    names: dict[int, str] = {}
    weights: Counter[int] = Counter()
    found_on: dict[int, list[str]] = {}
    for page in logs[0].pages:
        needed = still_needed(page)
        # Every page is listed as a source, even from a switched-off section:
        # it is useful to know the All Pets item comes from Zulrah.
        for item_id in needed:
            found_on.setdefault(item_id, []).append(page.name)
        if page.section in enabled:
            names |= needed
            for item_id in needed:
                weights[item_id] += 1 / len(needed)

    return [
        Option(
            key=f"item:{item_id}",
            name=name,
            detail=", ".join(found_on[item_id]),
            weight=weights[item_id] if balanced else 1.0,
            item_id=item_id,
            icon_id=item_id,
        )
        for item_id, name in names.items()
    ]


def own_options(text: str) -> list[Option]:
    """One option per non-empty line. A repeated line gets a slice per repeat."""
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return [Option(f"own:{n}", line) for n, line in enumerate(filter(None, lines))]


def remove_line(text: str, name: str) -> str:
    """Drop the first line that matches an option's name."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if " ".join(line.split()) == name:
            del lines[index]
            break
    return "\n".join(lines)


def draw(options: Sequence[Option], rng: random.Random) -> int:
    """Pick the index of the winning option, respecting the weights."""
    return rng.choices(range(len(options)), weights=[o.weight for o in options])[0]


def summarize(items: Iterable[Item]) -> list[tuple[int, str]]:
    """Collapse repeats, so 26 different 'Ancient page' items read as one entry.

    Returns the id of the first item with each name, and the text to show.
    """
    items = list(items)
    first = {item.name: item.id for item in reversed(items)}
    counts = Counter(item.name for item in items)
    return [(first[n], f"{n} ×{c}" if c > 1 else n) for n, c in counts.items()]
