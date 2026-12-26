"""Start file for Streamlit, both hosted and local."""

import sys
from pathlib import Path

# Lets the app run from a plain checkout, without the package being installed.
_SRC = str(Path(__file__).resolve().parents[1])
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from osrs_clog_randomizer_wheel.ui import render  # noqa: E402

render()
