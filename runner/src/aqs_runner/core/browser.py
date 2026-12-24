"""Choose a browser and create a Selenium driver for it.

Which browser (first match wins):
    1. an explicit choice: the `--browser` option or AQS_BROWSER (edge | chrome | auto). Never asks.
       `auto` means: Edge if installed, otherwise Chrome.
    2. only one browser installed: use it. Never asks.
    3. both installed, nothing configured, and a person is at the terminal: ask them.
    4. both installed, nothing configured, no person (scheduled/unattended run): auto.

Other setting:
    AQS_DRIVER_PATH   optional path to an approved, pre-installed driver (msedgedriver / chromedriver).
                      When set, the runner uses it and downloads nothing. Recommended on the AVD.

With no AQS_DRIVER_PATH, Selenium's built-in Selenium Manager finds or downloads the driver
(needs internet). Its usage statistics are switched off by default (SE_AVOID_STATS).

A real tour runs in a visible, maximized window so the user can follow it. `headless` exists only
for automated tests.

selenium is imported only when a driver is created, so the rest of the runner (and preflight)
works even if it is missing.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from pathlib import Path

from aqs_runner.core.preflight import find_browsers

BROWSER_CHOICES = ("auto", "edge", "chrome")
_AUTO_ORDER = ("edge", "chrome")
_LABELS = {"edge": "Edge", "chrome": "Chrome"}


class BrowserError(RuntimeError):
    """The browser or driver cannot be set up. The message says what to change."""


def resolve_browser(choice: str | None = None, *, found: dict[str, str] | None = None) -> str:
    """Return 'edge' or 'chrome' without ever asking. `choice` defaults to AQS_BROWSER, then 'auto'."""
    wanted = (choice or os.environ.get("AQS_BROWSER") or "auto").strip().lower()
    if wanted not in BROWSER_CHOICES:
        raise BrowserError(f"AQS_BROWSER '{wanted}' is not one of: {', '.join(BROWSER_CHOICES)}")
    installed = find_browsers() if found is None else found
    if wanted == "auto":
        for name in _AUTO_ORDER:
            if name in installed:
                return name
        raise BrowserError("no Edge or Chrome found. Install one (needs admin approval).")
    if wanted not in installed:
        raise BrowserError(f"browser '{wanted}' was requested but is not installed")
    return wanted


def _is_interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def _ask_user(installed: dict[str, str], ask: Callable[[str], str], say: Callable[[str], None]) -> str:
    names = [name for name in _AUTO_ORDER if name in installed]
    say("Which browser should the tour use?")
    for number, name in enumerate(names, start=1):
        say(f"  {number}) {_LABELS[name]}")
    for _ in range(3):
        try:
            answer = ask(f"Enter 1-{len(names)} (or a browser name): ").strip().lower()
        except EOFError:
            break
        if answer.isdigit() and 1 <= int(answer) <= len(names):
            return names[int(answer) - 1]
        if answer in names:
            return answer
        say("Please choose one of the options above.")
    raise BrowserError("no browser was chosen. Set AQS_BROWSER=edge or AQS_BROWSER=chrome to skip the question.")


def choose_browser(
    choice: str | None = None,
    *,
    found: dict[str, str] | None = None,
    interactive: bool | None = None,
    ask: Callable[[str], str] = input,
    say: Callable[[str], None] = print,
) -> str:
    """Pick the browser for a tour, asking the user only when it is needed (see module docstring)."""
    setting = (choice or os.environ.get("AQS_BROWSER") or "").strip().lower()
    installed = find_browsers() if found is None else found

    if setting:
        return resolve_browser(setting, found=installed)
    if not installed:
        raise BrowserError("no Edge or Chrome found. Install one (needs admin approval).")
    if len(installed) == 1:
        return next(iter(installed))
    if interactive is None:
        interactive = _is_interactive()
    if not interactive:
        return resolve_browser("auto", found=installed)
    return _ask_user(installed, ask, say)


def create_driver(browser: str | None = None, *, headless: bool = False, driver_path: str | None = None):
    """Create and return a Selenium WebDriver (visible and maximized unless headless).

    `browser` must already be decided (see choose_browser); this function never asks.
    The caller must call driver.quit().
    """
    name = resolve_browser(browser)

    path = (driver_path or os.environ.get("AQS_DRIVER_PATH") or "").strip()
    if path and not Path(path).is_file():
        raise BrowserError(f"AQS_DRIVER_PATH does not point to a file: {path}")

    os.environ.setdefault("SE_AVOID_STATS", "true")  # no usage statistics from Selenium Manager

    from selenium import webdriver

    if name == "edge":
        options = webdriver.EdgeOptions()
        service = webdriver.EdgeService(executable_path=path) if path else webdriver.EdgeService()
    else:
        options = webdriver.ChromeOptions()
        service = webdriver.ChromeService(executable_path=path) if path else webdriver.ChromeService()

    if headless:
        options.add_argument("--headless=new")
        options.add_argument("--window-size=1280,900")
    else:
        options.add_argument("--start-maximized")

    try:
        if name == "edge":
            return webdriver.Edge(service=service, options=options)
        return webdriver.Chrome(service=service, options=options)
    except Exception as exc:  # selenium raises several exception types here
        hint = ("Check AQS_DRIVER_PATH matches the installed browser version."
                if path else
                "Selenium Manager may be unable to download the driver (no internet?). "
                "Set AQS_DRIVER_PATH to an approved driver.")
        first_line = str(exc).splitlines()[0] if str(exc) else repr(exc)
        raise BrowserError(f"could not start {name}: {first_line}. {hint}") from exc
