"""Runner preflight: confirm the machine is ready BEFORE a tour starts.

Check only. This module never installs anything. If something is missing it raises
PreflightError with a plain message pointing at the setup tool.

It deliberately does not import selenium/pydantic/jsonschema (it only asks whether they are
installed), so it still works, and still explains the problem, when they are missing.
"""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

MIN_PYTHON = (3, 12)
REQUIRED_PACKAGES = ("selenium", "pydantic", "jsonschema")
FIX_HINT = "Run: python tools/aqs_doctor.py --install"


@dataclass(frozen=True)
class Problem:
    check: str
    detail: str


class PreflightError(RuntimeError):
    """Raised when the machine is not ready. The message lists every problem found."""

    def __init__(self, problems: list[Problem]) -> None:
        self.problems = problems
        lines = ["Runner preflight failed. Nothing was started."]
        lines += [f"  - {p.check}: {p.detail}" for p in problems]
        lines.append(FIX_HINT)
        super().__init__("\n".join(lines))


_BROWSERS = {
    "edge": (r"Microsoft\Edge\Application\msedge.exe", ("msedge",)),
    "chrome": (r"Google\Chrome\Application\chrome.exe", ("chrome", "google-chrome", "chromium")),
}


def find_browsers() -> dict[str, str]:
    """Return {name: path} for each installed browser ('edge', 'chrome'). Missing ones are left out."""
    found: dict[str, str] = {}
    for name, (relative_path, executables) in _BROWSERS.items():
        path = next((p for p in (shutil.which(exe) for exe in executables) if p), None)
        if path is None:
            for env_var in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
                base = os.environ.get(env_var)
                if base and (Path(base) / relative_path).exists():
                    path = str(Path(base) / relative_path)
                    break
        if path is not None:
            found[name] = path
    return found


def find_browser() -> str | None:
    """Return the path of an installed Edge or Chrome (Edge first), or None."""
    return next(iter(find_browsers().values()), None)


def _check_browser_settings() -> list[Problem]:
    """Validate AQS_BROWSER and AQS_DRIVER_PATH, but only when they are set."""
    # Imported here, not at the top, to avoid a circular import (browser.py imports this module).
    from aqs_runner.core.browser import BROWSER_CHOICES

    problems: list[Problem] = []
    choice = os.environ.get("AQS_BROWSER", "").strip().lower()
    if choice:
        if choice not in BROWSER_CHOICES:
            problems.append(Problem("AQS_BROWSER", f"'{choice}' is not one of: {', '.join(BROWSER_CHOICES)}"))
        elif choice != "auto" and choice not in find_browsers():
            problems.append(Problem("AQS_BROWSER", f"set to {choice}, but {choice} is not installed"))
    driver = os.environ.get("AQS_DRIVER_PATH", "").strip()
    if driver and not Path(driver).is_file():
        problems.append(Problem("AQS_DRIVER_PATH", "file not found"))
    return problems


def run_preflight(
    *,
    min_python: tuple[int, int] = MIN_PYTHON,
    packages: Iterable[str] = REQUIRED_PACKAGES,
    python_version: tuple[int, int] | None = None,
    browser_finder: Callable[[], str | None] | None = None,
) -> list[Problem]:
    """Return a list of problems (empty means ready). Never raises, never changes anything."""
    problems: list[Problem] = []

    found = python_version if python_version is not None else sys.version_info[:2]
    if found < min_python:
        problems.append(Problem(
            "Python", f"found {found[0]}.{found[1]}, need {min_python[0]}.{min_python[1]} or newer"))

    for name in packages:
        try:
            metadata.version(name)
        except metadata.PackageNotFoundError:
            problems.append(Problem(f"Package {name}", "not installed"))

    finder = browser_finder if browser_finder is not None else find_browser
    if finder() is None:
        problems.append(Problem("Browser", "no Edge or Chrome found"))

    problems += _check_browser_settings()

    return problems


def ensure_ready(**kwargs) -> None:
    """Raise PreflightError if the machine is not ready; otherwise return quietly."""
    problems = run_preflight(**kwargs)
    if problems:
        raise PreflightError(problems)
