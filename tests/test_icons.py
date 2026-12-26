import zipfile

import pytest

from osrs_clog_randomizer_wheel import icons


@pytest.fixture(autouse=True)
def fresh_cache():
    icons._load.cache_clear()
    yield
    icons._load.cache_clear()


def test_reads_icons_from_the_file(tmp_path, monkeypatch):
    path = tmp_path / "icons.zip"
    with zipfile.ZipFile(path, "w") as file:
        file.writestr("4151.png", b"whip")
    monkeypatch.setattr(icons, "ICONS_FILE", path)
    assert icons.icon(4151) == "data:image/png;base64,d2hpcA=="
    assert icons.icon(1) == ""
    assert icons.icon(None) == ""


def test_works_without_the_file(tmp_path, monkeypatch):
    monkeypatch.setattr(icons, "ICONS_FILE", tmp_path / "missing.zip")
    assert icons.icon(4151) == ""
