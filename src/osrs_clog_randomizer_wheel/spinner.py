"""The animated wheel and reel, as a Streamlit custom component."""

import random
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import streamlit as st

from osrs_clog_randomizer_wheel.icons import icon
from osrs_clog_randomizer_wheel.pool import Option, draw

# Up to this many options fit on a wheel with readable labels.
WHEEL_MAX = 20

_CARDS_AT_REST = 9  # CARDS_EACH_SIDE * 2 + 1 in spinner.js
_CARDS_BEFORE_WINNER = 45
_CARDS_AFTER_WINNER = 5

_HERE = Path(__file__).parent
_component = st.components.v2.component(
    "osrs_spinner",
    html='<div class="stage" role="img"></div>',
    css=(_HERE / "spinner.css").read_text(encoding="utf-8"),
    js="\n".join(
        (_HERE / name).read_text(encoding="utf-8") for name in ("sound.js", "spinner.js")
    ),
)


@dataclass
class Spin:
    """One roll. The winner is fixed before the animation starts."""

    id: str
    board: str
    winner: Option
    index: int
    offset: float
    strip: list[dict]
    landed: bool = False


def uses_wheel(options: Sequence[Option]) -> bool:
    return len(options) <= WHEEL_MAX


def start_spin(options: Sequence[Option], board: str, rng: random.Random) -> Spin:
    """Draw a winner from all the options and plan the animation that reveals it."""
    index = draw(options, rng)
    winner = options[index]
    strip: list[dict] = []
    if not uses_wheel(options):
        before = _sample(options, _CARDS_BEFORE_WINNER, rng)
        after = _sample(options, _CARDS_AFTER_WINNER, rng)
        strip = [_card(o) for o in (*before, winner, *after)]
        index = _CARDS_BEFORE_WINNER
    return Spin(
        id=uuid.uuid4().hex,
        board=board,
        winner=winner,
        index=index,
        # Where on the slice or card the pointer stops, kept off the edges.
        offset=rng.uniform(0.12, 0.88),
        strip=strip,
    )


def spinner(
    options: Sequence[Option],
    board: str,
    spin: Spin | None,
    *,
    sound: bool,
    key: str,
    on_landed: Callable,
) -> None:
    """Show the wheel (few options) or the reel (many), animating `spin` if it is new.

    With no options, it shows a blank wheel.

    When an animation ends, `on_landed` runs and `st.session_state[key].landed`
    holds the id of the spin that finished.
    """
    if uses_wheel(options):
        kind = "wheel"
        shown = [
            {"name": o.name, "weight": o.weight, "icon": icon(o.icon_id)} for o in options
        ]
    else:
        kind = "reel"
        # Seeded, so the idle cards don't reshuffle on every rerun.
        shown = [_card(o) for o in _sample(options, _CARDS_AT_REST, random.Random(board))]
    _component(
        key=key,
        data={
            "kind": kind,
            "options": shown,
            "sound": sound,
            "label": f"{kind.title()} with {len(options)} options" if options else "Blank wheel",
            "spin": spin
            and {
                "id": spin.id,
                "index": spin.index,
                "offset": spin.offset,
                "strip": spin.strip,
                "landed": spin.landed,
            },
        },
        on_landed_change=on_landed,
    )


def _sample(options: Sequence[Option], count: int, rng: random.Random) -> list[Option]:
    return rng.choices(options, weights=[o.weight for o in options], k=count)


def _card(option: Option) -> dict:
    return {"name": option.name, "detail": option.detail, "icon": icon(option.icon_id)}
