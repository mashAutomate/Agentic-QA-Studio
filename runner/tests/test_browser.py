import functools
import http.server
import os
import threading
from pathlib import Path

import pytest

from aqs_runner.core import preflight
from aqs_runner.core.actions import navigate
from aqs_runner.core.browser import BrowserError, create_driver, resolve_browser

BOTH = {"edge": "edge.exe", "chrome": "chrome.exe"}


def test_auto_prefers_edge(monkeypatch):
    monkeypatch.delenv("AQS_BROWSER", raising=False)
    assert resolve_browser(found=BOTH) == "edge"


def test_auto_falls_back_to_chrome(monkeypatch):
    monkeypatch.delenv("AQS_BROWSER", raising=False)
    assert resolve_browser(found={"chrome": "chrome.exe"}) == "chrome"


def test_auto_with_nothing_installed_fails(monkeypatch):
    monkeypatch.delenv("AQS_BROWSER", raising=False)
    with pytest.raises(BrowserError, match="no Edge or Chrome"):
        resolve_browser(found={})


def test_explicit_choice_is_honoured():
    assert resolve_browser("chrome", found=BOTH) == "chrome"
    assert resolve_browser("EDGE", found=BOTH) == "edge"


def test_explicit_choice_not_installed_fails():
    with pytest.raises(BrowserError, match="not installed"):
        resolve_browser("edge", found={"chrome": "chrome.exe"})


def test_invalid_choice_fails():
    with pytest.raises(BrowserError, match="not one of"):
        resolve_browser("firefox", found=BOTH)


def test_environment_setting_is_used(monkeypatch):
    monkeypatch.setenv("AQS_BROWSER", "chrome")
    assert resolve_browser(found=BOTH) == "chrome"


def test_missing_driver_path_fails_before_launching(tmp_path):
    with pytest.raises(BrowserError, match="AQS_DRIVER_PATH"):
        create_driver("chrome", driver_path=str(tmp_path / "no-such-driver.exe"))


# --- preflight validation of the two settings -------------------------------------------------------

def ready(**kw):
    return preflight.run_preflight(browser_finder=lambda: "browser.exe", **kw)


def test_preflight_rejects_unknown_aqs_browser(monkeypatch):
    monkeypatch.setenv("AQS_BROWSER", "firefox")
    assert [p.check for p in ready()] == ["AQS_BROWSER"]


def test_preflight_rejects_browser_that_is_not_installed(monkeypatch):
    monkeypatch.setenv("AQS_BROWSER", "edge")
    monkeypatch.setattr(preflight, "find_browsers", lambda: {"chrome": "chrome.exe"})
    problems = ready()
    assert [p.check for p in problems] == ["AQS_BROWSER"] and "not installed" in problems[0].detail


def test_preflight_rejects_missing_driver_file(monkeypatch, tmp_path):
    monkeypatch.setenv("AQS_DRIVER_PATH", str(tmp_path / "nope.exe"))
    assert [p.check for p in ready()] == ["AQS_DRIVER_PATH"]


def test_preflight_accepts_valid_settings(monkeypatch, tmp_path):
    driver = tmp_path / "driver.exe"
    driver.write_text("x")
    monkeypatch.setenv("AQS_DRIVER_PATH", str(driver))
    monkeypatch.setenv("AQS_BROWSER", "auto")
    assert ready() == []


# --- real browsers against a local page --------------------------------------------------------------

@pytest.fixture(scope="module")
def local_site(tmp_path_factory):
    root: Path = tmp_path_factory.mktemp("site")
    (root / "login.html").write_text(
        "<!doctype html><html><head><title>Login page</title></head>"
        "<body><h1 id='heading'>Sign in</h1></body></html>", encoding="utf-8")
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root))
    handler.log_message = lambda *a, **k: None  # type: ignore[attr-defined]
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


@pytest.mark.browser
@pytest.mark.parametrize("name", ["edge", "chrome"])
def test_real_browser_opens_local_page(name, local_site, monkeypatch):
    if name not in preflight.find_browsers():
        pytest.skip(f"{name} is not installed on this machine")
    monkeypatch.delenv("SE_AVOID_STATS", raising=False)
    driver = create_driver(name, headless=True)
    try:
        assert os.environ["SE_AVOID_STATS"] == "true"  # Selenium Manager usage statistics are off
        url = navigate(driver, local_site, "/login.html")
        assert url == f"{local_site}/login.html"
        assert driver.title == "Login page"
        assert driver.find_element("id", "heading").text == "Sign in"
    finally:
        driver.quit()
