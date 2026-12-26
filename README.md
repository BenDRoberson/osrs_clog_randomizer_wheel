# What should I do next?

Can't decide what to do in Old School RuneScape? This picks for you, from the open slots in your collection log or from your own list.

- **Random log page:** something like *Guardians of the Rift* or *Commander Zilyana*, along with what you're still missing there.
- **Random item:** one specific item you don't have yet.
- **My own list:** type anything you like and spin the wheel. No account needed.

You can turn off whole sections (Bosses, Raids, Clues, Minigames, Other), and add friends to only roll things that everyone still needs.

## Before you start

The first two modes read your collection log from [RuneProfile](https://www.runeprofile.com). If you don't have a profile yet, follow their [setup guide](https://runeprofile.com/info/guide): it uses a RuneLite plugin.

Then enter your RSN. Your name is saved in the page address, so bookmark the page to skip that step next time.

## Run it on your own computer

1. Install uv by following the [official instructions](https://docs.astral.sh/uv/getting-started/installation/). It takes care of Python for you.

2. Open a new terminal and run:

   ```
   uvx --refresh --from https://github.com/BenDRoberson/osrs_clog_randomizer_wheel/archive/refs/heads/main.zip osrs-clog-randomizer-wheel
   ```

It opens in your browser. The first run takes longer while it downloads what it needs. Press Ctrl+C in the terminal to stop it, and run the same command again any time to get the latest version.

## Questions

**It says an item is missing, but I have it.** The app only knows what RuneProfile knows. Check the "synced" time under your name, update your profile from the game, then press Refresh.

**What do the odds options mean?** *Balanced by page* picks a log page first, then a missing item from it, so big pages like Easy Treasure Trails don't take over. *Equal per item* gives every missing item the same chance.

**Why is it sometimes a wheel and sometimes a scrolling strip?** Up to 20 options fit on a readable wheel. Anything longer uses the strip, and every option can still win.

## Host it

[Streamlit Community Cloud](https://share.streamlit.io) runs it for free from a GitHub repo. Sign in with GitHub, create an app from this repo, and set the main file path to:

```
src/osrs_clog_randomizer_wheel/app.py
```

Unused apps go to sleep and take a moment to wake up.

## Work on the code

```
uv run osrs-clog-randomizer-wheel
uv run pytest
```

| File | What it does |
|---|---|
| `runeprofile.py` | Loads a player's log from the RuneProfile API |
| `pool.py` | Decides what can be rolled, and the odds |
| `spinner.py`, `spinner.js`, `spinner.css` | The animated wheel and strip |
| `ui.py` | The page itself |

This is a fan project. It isn't affiliated with Jagex or RuneProfile.

Heavily done by [Claude](https://claude.com/claude-code).
