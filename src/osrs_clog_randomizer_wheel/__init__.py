"""Pick your next Old School RuneScape goal at random."""


def main() -> None:
    """Start the app in the browser. Extra arguments go to `streamlit run`."""
    import sys
    from pathlib import Path

    from streamlit.web import cli

    app = Path(__file__).with_name("app.py")
    options = [
        # Only this computer can open it. This also avoids a firewall prompt.
        "--server.address=localhost",
        # Otherwise Streamlit asks first-time users for an email in the terminal.
        "--server.showEmailPrompt=false",
        "--browser.gatherUsageStats=false",
    ]
    sys.argv = ["streamlit", "run", str(app), *options, *sys.argv[1:]]
    sys.exit(cli.main())
