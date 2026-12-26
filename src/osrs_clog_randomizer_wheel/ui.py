"""The page: the wheel or reel, with the inputs, the result and history around it."""

import hashlib
import html
import random
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode

import streamlit as st
from streamlit.delta_generator import DeltaGenerator

from osrs_clog_randomizer_wheel import pool, runeprofile
from osrs_clog_randomizer_wheel.icons import icon
from osrs_clog_randomizer_wheel.pool import Option
from osrs_clog_randomizer_wheel.runeprofile import Item, Log, ProfileNotFound, RuneProfileError
from osrs_clog_randomizer_wheel.spinner import spinner, start_spin, uses_wheel

PAGES, ITEMS, OWN = "Random log page", "Random item", "My own list"
BALANCED, EQUAL = "Balanced by page", "Equal per item"

MAX_FRIENDS = 4
MISSING_SHOWN = 12
SPINNER_KEY = "spinner"

THEME = Path(__file__).with_name("theme.css")
# Jagex asks for this exact wording: https://legal.jagex.com/docs/policies/fan-content-policy
CREDIT = (
    "Created using intellectual property belonging to Jagex Limited under the terms of "
    "Jagex's Fan Content Policy. This content is not endorsed by or affiliated with Jagex."
)

_rng = random.SystemRandom()


@dataclass(frozen=True)
class Result:
    option: Option
    mode: str
    players: tuple[str, ...]


def render() -> None:
    st.set_page_config(page_title="OSRS goal randomizer", page_icon="🎲", layout="wide")
    st.html(THEME)
    state = st.session_state
    state.setdefault("spin", None)  # the Spin on screen, landed or not
    state.setdefault("spin_for", None)  # the Result it will become
    state.setdefault("result", None)
    state.setdefault("history", [])
    state.setdefault("removed", set())
    if "rsn" not in state:
        state.rsn = st.query_params.get("rsn", "")
        state.friends = st.query_params.get_all("friends")[:MAX_FRIENDS]
    roll_requested = state.pop("roll_requested", False)

    # theme.css arranges these: in columns on a computer, in this order on a phone.
    with st.container(key="window"):
        st.title("What should I do next?", anchor=False, text_alignment="center")
        sound = st.toggle(
            "Sound",
            value=True,
            key="sound",
            bind="query-params",
            help="Your choice is saved in the page address.",
        )
        tabs = st.container(key="tabs")
        with st.container(key="board"):
            stage = st.container(key="stage")
            goal = st.container(key="goal")
            setup = st.container(key="setup")
    st.caption(CREDIT, text_alignment="center")

    with setup:
        mode = st.segmented_control(
            "Pick from",
            [PAGES, ITEMS, OWN],
            default=PAGES,
            required=True,
            key="mode",
            bind="query-params",
            label_visibility="collapsed",
            width="stretch",
        )
        loaded: dict[str, Log] = {}
        if mode == OWN:
            options, problem = _own_list()
        else:
            loaded = _players()
    logs = list(loaded.values())
    if mode != OWN:
        if not logs:
            state.spin = None
            with stage:
                spinner([], "", None, sound=sound, key=SPINNER_KEY, on_landed=_landed)
            with setup:
                _history()
            return
        enabled = _sections(mode, logs, tabs)
        with setup:
            balanced = mode == PAGES or _odds()
        options, problem = _log_options(mode, logs, enabled, balanced)
    players = tuple(log.rsn for log in logs)

    # A spin belongs to the exact options it was drawn from. If a filter
    # changes, drop it rather than reveal something no longer on the board.
    board = _fingerprint(mode, options)
    if state.spin and state.spin.board != board:
        state.spin = None
    if roll_requested and options:
        state.spin = start_spin(options, board, _rng)
        state.spin_for = Result(state.spin.winner, mode, players)
    spinning = bool(state.spin and not state.spin.landed)

    with stage, st.container(key="wheel" if uses_wheel(options) else "reel"):
        spinner(
            options, board, state.spin, sound=sound, key=SPINNER_KEY, on_landed=_landed
        )

    result: Result | None = state.result
    if result and (result.mode, result.players) != (mode, players):
        result = None
    verb, busy = ("Spin", "Spinning…") if uses_wheel(options) else ("Roll", "Rolling…")
    with goal:
        if loaded:
            _player_status(loaded)
        if not options:
            st.info(problem)
        st.button(
            busy if spinning else f"{verb} again" if result else verb,
            key="roll",
            type="primary",
            width="stretch",
            disabled=spinning or not options,
            on_click=_request_roll,
        )
        if result and not spinning:
            _result_card(result)
        if mode != OWN:
            _removed_note(mode)
        _history()


# ---- Callbacks ----


def _request_roll() -> None:
    st.session_state.roll_requested = True


def _landed() -> None:
    state = st.session_state
    spin = state.spin
    if spin and not spin.landed and state[SPINNER_KEY].landed == spin.id:
        spin.landed = True
        state.result = state.spin_for
        state.history.append(state.result)


def _remove_and_roll() -> None:
    state = st.session_state
    option = state.result.option
    if state.result.mode == OWN:
        state.own_text = pool.remove_line(state.own_text, option.name)
    else:
        state.removed.add(option.key)
    state.roll_requested = True


def _put_back(keys: set[str]) -> None:
    st.session_state.removed -= keys


def _refresh(names: Sequence[str]) -> None:
    for name in names:
        _load_log.clear(name)


# ---- Inputs ----


def _own_list() -> tuple[list[Option], str]:
    text = st.text_area(
        "Your options",
        key="own_text",
        persist_state="session",
        placeholder="Barrows\nWintertodt\nFarm run",
        help="Repeat a line to give it a bigger share of the wheel.",
        height=160,
        max_chars=5000,
    )
    st.caption("One option per line.")
    return pool.own_options(text), "Add at least one option to spin."


@st.cache_data(ttl=300, show_spinner="Loading collection log…")
def _load_log(name: str) -> Log:
    return runeprofile.fetch_log(name)


def _players() -> dict[str, Log]:
    """Ask for names and load them. Empty if there is nothing safe to roll with."""
    rsn = st.text_input(
        "Your RSN",
        key="rsn",
        persist_state="session",
        placeholder="RuneScape name, or a RuneProfile link",
        max_chars=100,
    )
    friends = st.multiselect(
        "Friends (optional)",
        [],
        key="friends",
        persist_state="session",
        accept_new_options=True,
        max_selections=MAX_FRIENDS,
        placeholder="Type an RSN and press Enter",
        help="Only rolls things that everyone still needs.",
    )
    if not rsn.strip():
        st.info(
            "Enter your RSN to load your collection log. You need a "
            f"[RuneProfile]({runeprofile.SETUP_GUIDE_URL}) for this."
        )
        return {}

    logs: dict[str, Log] = {}
    failed = False
    for typed in [rsn, *friends]:
        try:
            name = runeprofile.clean_rsn(typed).lower()
            if name not in logs:
                logs[name] = _load_log(name)
        except RuneProfileError as error:
            failed = True
            _load_problem(typed, error)
    if failed:
        return {}

    _save_names_to_url([log.rsn for log in logs.values()])
    return logs


def _save_names_to_url(names: list[str]) -> None:
    """Keep the names in the page address, so it can be bookmarked or shared.

    The boxes don't use bind="query-params" because that wipes the names from
    the address whenever the boxes are hidden, as they are for "My own list".
    """
    rsn, *friends = names
    if st.query_params.get("rsn") != rsn:
        st.query_params["rsn"] = rsn
    if st.query_params.get_all("friends") != friends:
        st.query_params["friends"] = friends


def _load_problem(typed: str, error: RuneProfileError) -> None:
    message = str(error)
    if isinstance(error, ProfileNotFound):
        message += (
            " Check the spelling. If it's right, that player needs to set up the "
            f"RuneProfile plugin in RuneLite first: [setup guide]({runeprofile.SETUP_GUIDE_URL})."
        )
    st.error(message, title=f"Couldn't load {_plain(typed.strip())}")


def _player_status(logs: dict[str, Log]) -> None:
    with st.container(horizontal=True, vertical_alignment="center", gap="xxsmall"):
        st.markdown("  \n".join(_status_line(log) for log in logs.values()), width="content")
        st.button(
            "Refresh",
            key="refresh",
            type="tertiary",
            icon=":material/refresh:",
            help="Get the latest from RuneProfile.",
            on_click=_refresh,
            args=(list(logs),),
        )
    for log in logs.values():
        if not log.obtained:
            st.warning(
                f"RuneProfile has no items for {_plain(log.rsn)}, so everything counts as "
                "missing. The collection log probably hasn't been synced from the game "
                f"yet: see the [setup guide]({runeprofile.SETUP_GUIDE_URL})."
            )


def _status_line(log: Log) -> str:
    parts = [f"**{_plain(log.rsn)}**", f"{log.obtained:,} / {log.total:,} slots"]
    if log.account_type:
        parts.insert(1, _plain(log.account_type))
    if log.synced_at:
        parts.append(f"synced {_ago(log.synced_at)}")
    return " · ".join(parts)


def _sections(mode: str, logs: list[Log], place: DeltaGenerator) -> list[str]:
    """The tabs along the top. Returns the sections that are switched on."""
    build = pool.page_options if mode == PAGES else pool.item_options
    all_sections = pool.sections(logs)
    counts = {s: len(build(logs, [s], st.session_state.removed)) for s in all_sections}
    return place.pills(
        "Sections",
        all_sections,
        selection_mode="multi",
        default=all_sections,
        format_func=lambda s: f"{s} {counts.get(s, 0)}",
        key="sections",
        persist_state="session",
        help="Tap to turn a section on or off. The number is how many things are left to roll.",
        width="stretch",
    )


def _odds() -> bool:
    """Whether to balance the odds by page."""
    odds = st.segmented_control(
        "Odds",
        [BALANCED, EQUAL],
        default=BALANCED,
        required=True,
        key="odds",
        persist_state="session",
        help=(
            f"**{BALANCED}:** picks a log page, then an item from it, so big pages "
            f"don't take over.\n\n**{EQUAL}:** every missing item has the same chance."
        ),
        width="stretch",
    )
    return odds == BALANCED


def _log_options(
    mode: str, logs: list[Log], enabled: list[str], balanced: bool
) -> tuple[list[Option], str]:
    """What can be rolled, and what to say if that is nothing."""
    removed = st.session_state.removed
    if mode == PAGES:
        build = pool.page_options
        options = pool.page_options(logs, enabled, removed)
    else:
        build = pool.item_options
        options = pool.item_options(logs, enabled, removed, balanced=balanced)

    if not enabled:
        problem = "Turn on at least one section to roll."
    elif build(logs, enabled):
        problem = "You've removed everything in these sections. Put some back to roll again."
    elif len(logs) > 1:
        problem = "There's nothing in these sections that everyone still needs."
    else:
        problem = "Nothing left to get in these sections. Congratulations!"
    return options, problem


# ---- Output ----


def _result_card(result: Result) -> None:
    option = result.option
    with st.container(key="result"):
        with st.container(key="headline", horizontal=True, vertical_alignment="center"):
            if picture := icon(option.icon_id):
                st.html(f'<img class="goal-icon" src="{picture}" alt="">', width="content")
            with st.container(gap=None, width="content"):
                st.markdown(
                    f"New goal from {_plain(option.detail)}" if result.mode == PAGES else "New goal"
                )
                st.subheader(_plain(option.name), anchor=False)
                if result.mode == ITEMS:
                    st.markdown(f"Found on: {_plain(option.detail)}")
                elif len(option.missing) == 1:
                    obtained = option.total - len(option.missing[0][1])
                    st.markdown(f"Obtained: :yellow[**{obtained}/{option.total}**]")
        for player, items in option.missing:
            _missing(player if len(option.missing) > 1 else None, items)
        with st.container(horizontal=True):
            st.button("Remove and go again", key="remove", on_click=_remove_and_roll)
            if result.mode != OWN:
                st.link_button("Open wiki", _wiki_url(option), type="tertiary")


def _missing(player: str | None, items: tuple[Item, ...]) -> None:
    who = f"**{_plain(player)}** needs" if player else "Missing"
    entries = pool.summarize(items)
    if len(entries) <= MISSING_SHOWN:
        st.markdown(f"{who} {len(items)}:")
        _slots(entries)
        return
    st.markdown(f"{who} {len(items)}, including:")
    _slots(entries[:MISSING_SHOWN])
    with st.expander(f"Show all {len(items)}"):
        _slots(entries)


def _slots(entries: list[tuple[int, str]]) -> None:
    """Items in a grid, like a page of the collection log."""
    slots = []
    for item_id, name in entries:
        picture = icon(item_id)
        image = f'<img src="{picture}" alt="">' if picture else ""
        slots.append(f"<li>{image}<span>{html.escape(name)}</span></li>")
    st.html(f'<ul class="slots">{"".join(slots)}</ul>')


def _removed_note(mode: str) -> None:
    prefix = "page:" if mode == PAGES else "item:"
    keys = {key for key in st.session_state.removed if key.startswith(prefix)}
    if keys:
        with st.container(horizontal=True, vertical_alignment="center"):
            st.caption(f"{len(keys)} removed for this session.", width="content")
            st.button(
                "Put back", key="put_back", type="tertiary", on_click=_put_back, args=(keys,)
            )


def _history() -> None:
    history: list[Result] = st.session_state.history
    if not history:
        return
    with st.expander(f"History ({len(history)})", expanded=True, key="history_panel"):
        lines = []
        for number, result in reversed(list(enumerate(history, start=1))):
            line = f"{number}\\. **{_plain(result.option.name)}**"
            if result.mode == PAGES:
                line += f" · {_plain(result.option.detail)}"
            if len(result.players) > 1:
                line += f" · {_plain(', '.join(result.players))}"
            lines.append(line)
        st.markdown("  \n".join(lines))
        st.button("Clear history", key="clear", type="tertiary", on_click=history.clear)


# ---- Helpers ----


def _fingerprint(mode: str, options: Sequence[Option]) -> str:
    content = repr((mode, [(o.key, o.name, o.weight) for o in options]))
    return hashlib.sha256(content.encode()).hexdigest()


def _wiki_url(option: Option) -> str:
    if option.item_id is not None:
        query = {"type": "item", "id": option.item_id, "name": option.name}
        return f"https://oldschool.runescape.wiki/w/Special:Lookup?{urlencode(query)}"
    # Page names aren't always article titles, so search: an exact match opens directly.
    title = re.sub(r"\s*\(.*\)$", "", option.name)
    return f"https://oldschool.runescape.wiki/?{urlencode({'search': title})}"


def _plain(text: str) -> str:
    """Escape Markdown, so names always show exactly as written."""
    return re.sub(r"([!-/:-@\[-`{-~])", r"\\\1", text)


def _ago(when: datetime) -> str:
    minutes = int((datetime.now(UTC) - when).total_seconds() // 60)
    if minutes < 1:
        return "just now"
    for size, unit in ((60 * 24, "day"), (60, "hour"), (1, "minute")):
        if minutes >= size:
            count = minutes // size
            return f"{count} {unit}{'s' if count > 1 else ''} ago"
    return "just now"
