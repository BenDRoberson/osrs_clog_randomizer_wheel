"""Use the real app in a real browser. Only RuneProfile is fake. Needs Chrome or Edge."""

import json
import re
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote
from urllib.request import urlopen

import pytest
from playwright.sync_api import Error, expect, sync_playwright

# Starts the app the way a user would, except for where it gets its profiles.
START_APP = """
import sys
from osrs_clog_randomizer_wheel import main, runeprofile
fake = sys.argv.pop(1)
runeprofile.API_URL = runeprofile.API_URL.replace("https://api.runeprofile.com", fake)
main()
"""

# Whether the winner is what the pointer is really on, not just what is highlighted.
IS_AT_POINTER = """winner => {
  const board = winner.closest(".wheel-frame, .reel").getBoundingClientRect();
  const x = board.left + board.width / 2;
  const y = board.top + board.height * 0.3;
  return winner.contains(winner.getRootNode().elementFromPoint(x, y));
}"""


@pytest.fixture(scope="module")
def runeprofile_url(profile):
    """A RuneProfile server that only knows Main Guy."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            found = unquote(self.path).lower() == "/v1/accounts/main guy/full"
            self.send_response(200 if found else 404)
            self.end_headers()
            self.wfile.write(json.dumps(profile() if found else {}).encode())

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{server.server_port}"
        server.shutdown()


@pytest.fixture(scope="module")
def app_url(runeprofile_url, tmp_path_factory):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    options = [f"--server.port={port}", "--server.address=127.0.0.1", "--server.headless=true"]
    log = tmp_path_factory.mktemp("app") / "log.txt"
    with log.open("w") as output:
        app = subprocess.Popen(
            [sys.executable, "-c", START_APP, runeprofile_url, *options],
            stdout=output,
            stderr=subprocess.STDOUT,
        )
    url = f"http://127.0.0.1:{port}"
    try:
        wait_until_up(f"{url}/_stcore/health", app, log)
        yield url
    finally:
        app.terminate()
        app.wait()


def wait_until_up(url, app, log):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and app.poll() is None:
        try:
            urlopen(url, timeout=1).close()
            return
        except OSError:
            time.sleep(0.1)
    pytest.fail(f"The app didn't start:\n{log.read_text()}")


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        for channel in ("chrome", "msedge"):
            try:
                browser = playwright.chromium.launch(channel=channel)
            except Error:
                continue
            yield browser
            browser.close()
            return
        pytest.fail("These tests need Chrome or Edge to be installed.")


@pytest.fixture
def page(browser, app_url):
    # With reduced motion, a spin takes 0.3 seconds instead of 4.5.
    context = browser.new_context(
        base_url=app_url, reduced_motion="reduce", viewport={"width": 1280, "height": 1000}
    )
    # Stay off the internet: the theme's fonts come from Google.
    context.route(lambda url: not url.startswith(app_url), lambda route: route.abort())
    page = context.new_page()
    page.set_default_timeout(15_000)
    yield page
    context.close()


@pytest.fixture(scope="module", autouse=True)
def patient():
    expect.set_options(timeout=15_000)
    yield
    expect.set_options(timeout=5_000)


def click(page, name):
    page.get_by_role("button", name=name, exact=True).click()


def check_winner(page, label):
    """The pointer, the highlight and the revealed result must all agree."""
    result = page.locator(".st-key-result h3")
    expect(result).to_be_visible()
    winner = page.locator(".won")
    expect(winner).to_have_count(1)
    assert winner.locator(label).text_content() == result.inner_text()
    assert winner.evaluate(IS_AT_POINTER)


def test_type_a_name_and_spin_the_wheel(page):
    page.goto("/")
    name = page.get_by_role("textbox", name="Your RSN")
    name.fill("main guy")
    name.press("Enter")
    click(page, "Spin")
    check_winner(page, "text")
    expect(page.get_by_role("button", name="Spin again")).to_be_enabled()
    expect(page).to_have_url(re.compile(r"rsn=Main(\+|%20)Guy"))


def test_roll_an_item_on_the_reel(page):
    page.goto("/?rsn=Main+Guy&mode=Random+item")
    click(page, "Roll")
    check_winner(page, ".card-name")
    # The next roll starts from the cards already on screen.
    click(page, "Roll again")
    expect(page.get_by_text("History (2)")).to_be_visible()
    check_winner(page, ".card-name")


def test_spin_my_own_list_and_remove_the_winner(page):
    page.goto("/?mode=My+own+list")
    options = page.get_by_role("textbox", name="Your options")
    options.fill("Barrows\nBarrows")
    options.press("Control+Enter")
    expect(page.locator(".slice")).to_have_count(2)
    click(page, "Spin")
    check_winner(page, "text")
    click(page, "Remove and go again")
    expect(page.get_by_text("History (2)")).to_be_visible()
    # Only one of the two went, and the wheel spun again without it.
    expect(options).to_have_value("Barrows")
    expect(page.locator(".slice")).to_have_count(1)
    check_winner(page, "text")


def test_an_unknown_name_explains_what_to_do(page):
    page.goto("/?rsn=Nobody")
    expect(page.get_by_text("Couldn't load Nobody")).to_be_visible()
    expect(page.get_by_text("There's no RuneProfile with that name.")).to_be_visible()
    expect(page.get_by_role("link", name="setup guide")).to_be_visible()
    expect(page.get_by_role("button", name="Spin")).to_have_count(0)
