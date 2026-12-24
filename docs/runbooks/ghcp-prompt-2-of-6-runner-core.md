# Task (2 of 6): Runner core code - Agentic-QA-Studio repository

## Instructions for you (GitHub Copilot)
- Create each file below in the `Agentic-QA-Studio` folder (repo root), at exactly the path shown. Create missing folders.
- If a file already exists, replace its whole content with the block shown.
- Copy contents EXACTLY, character for character. Do not reformat, rename, improve, add or remove anything.
- A block shown empty means: create an empty file.
- Do NOT run any commands, install anything, create a virtual environment, or commit. I will do that myself.
- When done, list every file you created or replaced and anything you could not do.

## Part 1: create or replace these 15 files

#### FILE: `runner/pytest.ini`
````ini
[pytest]
pythonpath = src
testpaths = tests
markers =
    browser: launches a real headless browser (skipped when that browser is not installed)
````

#### FILE: `runner/requirements.txt`
````text
selenium==4.55.0
pydantic==2.14.4
jsonschema==4.26.0
````

#### FILE: `runner/src/aqs_runner/__init__.py`
````python
````

#### FILE: `runner/src/aqs_runner/core/__init__.py`
````python
````

#### FILE: `runner/src/aqs_runner/core/actions.py`
````python
"""Tour step actions. So far: navigate.

Actions take a plain driver object and plain values. Nothing here runs code from a manifest.
"""

from __future__ import annotations

import re

# Same rule as the manifest schema: one leading slash, no scheme, no host, no whitespace.
_SAFE_PATH = re.compile(r"^/(?!/)[^\s:]*$")
_BASE_URL = re.compile(r"^https?://[^\s/?#]+(:[0-9]+)?$")


class ActionError(ValueError):
    """An action was given input it refuses to use."""


def build_url(base_url: str, path: str) -> str:
    """Join the catalog's base URL and a manifest path. The result can never leave the base host."""
    base = base_url.rstrip("/")
    if not _BASE_URL.match(base):
        raise ActionError("base URL must look like http(s)://host[:port] with no path")
    if not _SAFE_PATH.match(path):
        raise ActionError(f"unsafe navigate path: {path!r} (must start with a single '/', no scheme or host)")
    return base + path


def navigate(driver, base_url: str, path: str) -> str:
    """Open `path` on the app at `base_url`. Returns the URL that was requested."""
    url = build_url(base_url, path)
    driver.get(url)
    return url
````

#### FILE: `runner/src/aqs_runner/core/browser.py`
````python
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
````

#### FILE: `runner/src/aqs_runner/core/catalog.py`
````python
"""What the runner knows about an app from the catalog, and the rules for touring it.

The catalog holds only: app id, name, base URL, owner, status and the current manifest version.
Manifests and narration come from Git. A tour is allowed only if the app is 'active' and the
manifest being run is the version the catalog names.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from aqs_runner.core.manifest import Manifest

CATALOG_SCHEMA_FILENAME = "catalog.schema.json"


class CatalogError(Exception):
    """The catalog cannot be used for this tour. `problems` lists everything found."""

    def __init__(self, problems: list[str], source: object | None = None) -> None:
        self.problems = problems
        head = f"Catalog problem ({source})" if source else "Catalog problem"
        super().__init__("\n".join([head + ":"] + [f"  - {p}" for p in problems]))


class CatalogEntry(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, frozen=True, extra="forbid")

    app_id: str
    name: str
    base_url: str
    owner: str
    status: Literal["draft", "active", "retired"]
    manifest_version: str


def check_runnable(entry: CatalogEntry, manifest: Manifest) -> None:
    """Raise CatalogError unless this manifest may be toured against this catalog entry."""
    problems = []
    if entry.status != "active":
        problems.append(f"app '{entry.app_id}' has status '{entry.status}'; only 'active' apps can be toured")
    if entry.manifest_version != manifest.manifest_version:
        problems.append(
            f"the catalog lists manifest version {entry.manifest_version} for '{entry.app_id}', "
            f"but this manifest is version {manifest.manifest_version}")
    if problems:
        raise CatalogError(problems)
````

#### FILE: `runner/src/aqs_runner/core/contracts.py`
````python
"""Find the JSON Schemas in contracts/schemas/ (the agreed shapes shared with the API and the flows)."""

from __future__ import annotations

from pathlib import Path


def find_contract_schema(filename: str) -> Path | None:
    """Find contracts/schemas/<filename> by walking up from this file. None if not found."""
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "contracts" / "schemas" / filename
        if candidate.is_file():
            return candidate
    return None
````

#### FILE: `runner/src/aqs_runner/core/demo_site.py`
````python
"""A tiny built-in web app on localhost, for trying the runner without any real app.

Pages: /login (username, password, role, Sign in), /dashboard, and a plain page for anything else.
"""

from __future__ import annotations

import sys
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

_STYLE = b'<body style="font-family:sans-serif;margin:3rem">'

PAGE = (
    b'<!doctype html><html><head><meta charset="utf-8"><title>AQS demo page</title></head>'
    + _STYLE
    + b'<h1 id="heading">Agentic QA Studio - demo page</h1>'
    b"<p>If you can see this, the runner opened a browser and navigated here.</p>"
    b"</body></html>"
)

LOGIN_PAGE = (
    b'<!doctype html><html><head><meta charset="utf-8"><title>AQS demo - sign in</title></head>'
    + _STYLE
    + b"<h1>Sign in</h1>"
    b"<form onsubmit=\"location.href='/dashboard'; return false;\">"
    b'<p><label>Username <input id="username" name="username" type="text"></label></p>'
    b'<p><label>Password <input id="password" name="password" type="password"></label></p>'
    b'<p><label>Role <select id="role" name="role">'
    b"<option>QA Engineer</option><option>Admin</option></select></label></p>"
    b'<button type="submit">Sign in</button></form></body></html>'
)

DASHBOARD_PAGE = (
    b'<!doctype html><html><head><meta charset="utf-8"><title>AQS demo - dashboard</title></head>'
    + _STYLE
    + b'<h1 class="dashboard-title">Dashboard</h1><p>Welcome to the demo app.</p></body></html>'
)

_ROUTES = {"/login": LOGIN_PAGE, "/dashboard": DASHBOARD_PAGE}


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = _ROUTES.get(self.path.split("?", 1)[0], PAGE)
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:
        pass


class _QuietServer(ThreadingHTTPServer):
    def handle_error(self, request, client_address) -> None:
        # A browser closing a connection mid-request is normal; do not print a traceback for it.
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)


def start_demo_site(port: int = 0) -> tuple[str, Callable[[], None]]:
    """Start the app on 127.0.0.1 (a random free port unless `port` is given). Returns (base_url, stop_function)."""
    server = _QuietServer(("127.0.0.1", port), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def stop() -> None:
        server.shutdown()
        server.server_close()

    return f"http://127.0.0.1:{server.server_address[1]}", stop
````

#### FILE: `runner/src/aqs_runner/core/events.py`
````python
"""Structured events (names from observability/event-catalog.md), one JSON object per event.

Every event carries a timestamp and the tour's correlation ID. Callers pass only non-sensitive
fields: never secret values, passwords or typed text.
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path


class EventLog:
    def __init__(self, correlation_id: str | None = None, file: str | Path | None = None) -> None:
        self.correlation_id = correlation_id or str(uuid.uuid4())
        self.file = Path(file) if file else None
        self.events: list[dict] = []

    def emit(self, event: str, **fields) -> dict:
        record = {
            "event": event,
            "timestamp": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "correlationId": self.correlation_id,
            **fields,
        }
        self.events.append(record)
        if self.file is not None:
            with self.file.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record) + "\n")
        return record
````

#### FILE: `runner/src/aqs_runner/core/manifest.py`
````python
"""Load and validate a kt-manifest.

The runner only consumes VERIFIED content. By default a manifest is refused unless it sits under a
`verified/` folder (and never under `ai-generated/`). Loading is pure data handling: nothing in a
manifest is ever executed.

Checks, in order: path rule, file readable, valid JSON, matches the JSON Schema in contracts/,
file name matches appId, step ids unique. All schema problems are reported together.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from jsonschema import Draft202012Validator
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from aqs_runner.core.contracts import find_contract_schema

SCHEMA_FILENAME = "kt-manifest.schema.json"


class ManifestError(Exception):
    """The manifest cannot be used. `problems` lists everything found."""

    def __init__(self, problems: list[str], path: Path | None = None) -> None:
        self.problems = problems
        self.path = path
        head = f"Cannot load manifest {path}" if path else "Cannot load manifest"
        super().__init__("\n".join([head + ":"] + [f"  - {p}" for p in problems]))


class _Model(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, frozen=True, extra="forbid")


class Selector(_Model):
    by: Literal["css", "xpath", "id", "name", "link_text"]
    value: str


class Target(_Model):
    primary: Selector
    fallback: tuple[Selector, ...]


class StepInput(_Model):
    text: str | None = None
    secret_ref: str | None = None


class Step(_Model):
    id: str
    action: Literal["navigate", "click", "type", "select", "wait_for", "assert_visible", "highlight"]
    path: str | None = None
    target: Target | None = None
    input: StepInput | None = None
    option: str | None = None
    fallback_message: str | None = None
    timeout_seconds: int | None = None


class Manifest(_Model):
    schema_version: str
    app_id: str
    manifest_version: str
    title: str
    description: str = ""
    steps: tuple[Step, ...]


def find_schema() -> Path | None:
    """Find contracts/schemas/kt-manifest.schema.json by walking up from this file."""
    return find_contract_schema(SCHEMA_FILENAME)


def _check_verified_location(path: Path) -> None:
    parts = {part.lower() for part in path.resolve().parts}
    if "ai-generated" in parts:
        raise ManifestError(["refused: manifest is under ai-generated/. The runner uses verified content only."], path)
    if "verified" not in parts:
        raise ManifestError(["refused: manifest is not under a verified/ folder. The runner uses verified content only."], path)


def _format_schema_errors(validator: Draft202012Validator, document: object) -> list[str]:
    problems = []
    for error in sorted(validator.iter_errors(document), key=lambda e: [str(p) for p in e.absolute_path]):
        where = ".".join(str(p) for p in error.absolute_path) or "(root)"
        problems.append(f"{where}: {error.message}")
    return problems


def load_manifest(
    path: str | Path,
    *,
    schema_path: str | Path | None = None,
    require_verified: bool = True,
) -> Manifest:
    """Load, validate and return a Manifest. Raises ManifestError listing every problem."""
    path = Path(path)

    if require_verified:
        _check_verified_location(path)

    if not path.is_file():
        raise ManifestError(["file not found"], path)

    schema_file = Path(schema_path) if schema_path is not None else find_schema()
    if schema_file is None or not schema_file.is_file():
        raise ManifestError([f"schema file {SCHEMA_FILENAME} not found (looked for contracts/schemas/)"], path)

    try:
        document = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise ManifestError([f"not valid JSON: {exc.msg} (line {exc.lineno}, column {exc.colno})"], path) from exc

    schema = json.loads(schema_file.read_text(encoding="utf-8-sig"))
    problems = _format_schema_errors(Draft202012Validator(schema), document)
    if problems:
        raise ManifestError(problems, path)

    problems = []
    expected_name = f"kt-manifest.{document['appId']}.json"
    if path.name != expected_name:
        problems.append(f"file name must be {expected_name} to match appId, found {path.name}")
    seen: set[str] = set()
    for step in document["steps"]:
        if step["id"] in seen:
            problems.append(f"duplicate step id: {step['id']}")
        seen.add(step["id"])
    if problems:
        raise ManifestError(problems, path)

    return Manifest.model_validate(document)
````

#### FILE: `runner/src/aqs_runner/core/overlay.py`
````python
"""On-screen guidance drawn OVER the app: a narration banner and a highlight box.

Both are new elements added to the page. The app's own elements are never edited (no style or
attribute changes on them); the only side effect on the app is scrolling the target into view.

The JavaScript below is fixed text owned by this module. Values (narration text, the element)
are passed as arguments, never glued into the script, and nothing from a manifest is executed.
"""

from __future__ import annotations

_NARRATION_JS = """
let box = document.getElementById('aqs-narration');
const text = arguments[0];
if (!text) { if (box) { box.remove(); } return; }
if (!box) {
  box = document.createElement('div');
  box.id = 'aqs-narration';
  box.style.cssText = 'position:fixed;left:0;right:0;bottom:0;z-index:2147483647;padding:14px 24px;' +
    'background:rgba(20,20,60,0.92);color:#fff;font:18px/1.4 sans-serif;pointer-events:none;';
  document.documentElement.appendChild(box);
}
box.textContent = text;
"""

_HIGHLIGHT_JS = """
const el = arguments[0];
el.scrollIntoView({block: 'center', inline: 'center'});
let h = document.getElementById('aqs-highlight');
if (!h) {
  h = document.createElement('div');
  h.id = 'aqs-highlight';
  h.style.cssText = 'position:absolute;z-index:2147483646;pointer-events:none;box-sizing:border-box;' +
    'border:3px solid #ff9800;border-radius:6px;box-shadow:0 0 0 4px rgba(255,152,0,0.35);';
  document.documentElement.appendChild(h);
}
const r = el.getBoundingClientRect();
h.style.left = (r.left + window.pageXOffset - 4) + 'px';
h.style.top = (r.top + window.pageYOffset - 4) + 'px';
h.style.width = (r.width + 8) + 'px';
h.style.height = (r.height + 8) + 'px';
"""

_CLEAR_HIGHLIGHT_JS = """
const h = document.getElementById('aqs-highlight');
if (h) { h.remove(); }
"""


def show_narration(driver, text: str | None) -> None:
    """Show `text` in the banner at the bottom of the page. None or empty removes the banner."""
    driver.execute_script(_NARRATION_JS, text or "")


def highlight(driver, element) -> None:
    """Draw the highlight box around `element` (an overlay; the element itself is untouched)."""
    driver.execute_script(_HIGHLIGHT_JS, element)


def clear_highlight(driver) -> None:
    driver.execute_script(_CLEAR_HIGHLIGHT_JS)
````

#### FILE: `runner/src/aqs_runner/core/ports.py`
````python
"""Interfaces the runner's core depends on. Implementations live in aqs_runner/providers/.

Core code only knows these small protocols, so Plan A and Plan B can plug in different providers
(for example Key Vault instead of environment variables) without changing the core.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from aqs_runner.core.catalog import CatalogEntry


class SecretError(Exception):
    """A secret could not be fetched. The message names the reference, never a value."""

    def __init__(self, ref: str, reason: str) -> None:
        self.ref = ref
        super().__init__(f"secret '{ref}' is not available: {reason}")


class SecretsProvider(Protocol):
    def get(self, ref: str) -> str:
        """Return the secret for a reference such as 'training-password'. Raise SecretError if unavailable."""
        ...


class CatalogProvider(Protocol):
    def get(self, app_id: str) -> CatalogEntry:
        """Return the catalog entry for an app. Raise CatalogError if it is not listed."""
        ...


class NarrationProvider(Protocol):
    def get(self, app_id: str, step_id: str) -> str | None:
        """Return the narration text for a step, or None if there is none."""
        ...
````

#### FILE: `runner/src/aqs_runner/core/preflight.py`
````python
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
````

#### FILE: `runner/src/aqs_runner/core/tour.py`
````python
"""Run a verified manifest step by step in a visible browser.

Rules (from the project instructions):
  - Only data-driven steps from the manifest run. Nothing generated is ever executed.
  - Selectors: try the primary, then each fallback. If none work, narrate the step's fallback
    message, log the failure and CONTINUE with the next step. A tour never crashes on a step.
  - Highlighting is an injected overlay (see overlay.py), never an edit of the app's elements.
  - Secrets come from the secrets provider; they are typed into the page but never printed or logged.
  - Every event carries the correlation ID (see events.py).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as expected
from selenium.webdriver.support.ui import Select, WebDriverWait

from aqs_runner.core import overlay
from aqs_runner.core.actions import ActionError, navigate
from aqs_runner.core.events import EventLog
from aqs_runner.core.manifest import Manifest, Step, Target
from aqs_runner.core.ports import NarrationProvider, SecretError, SecretsProvider

DEFAULT_TIMEOUT = 10  # seconds to wait for the primary selector
FALLBACK_WAIT = 3     # seconds to wait for each fallback selector

COMPLETED = "completed"
COMPLETED_WITH_FALLBACK = "completed_with_fallback"
FAILED = "failed"

_BY = {
    "css": By.CSS_SELECTOR,
    "xpath": By.XPATH,
    "id": By.ID,
    "name": By.NAME,
    "link_text": By.LINK_TEXT,
}


@dataclass(frozen=True)
class StepResult:
    step_id: str
    action: str
    status: str
    detail: str = ""
    selector_used: str = ""


def _locate(driver, target: Target, timeout: int):
    """Return (element, 'primary' | 'fallback[n]'), or (None, '') if nothing is found."""
    attempts = [("primary", target.primary)] + [
        (f"fallback[{index}]", selector) for index, selector in enumerate(target.fallback)
    ]
    for label, selector in attempts:
        wait = timeout if label == "primary" else min(timeout, FALLBACK_WAIT)
        try:
            element = WebDriverWait(driver, wait).until(
                expected.visibility_of_element_located((_BY[selector.by], selector.value)))
            return element, label
        except TimeoutException:
            continue
    return None, ""


def run_tour(
    manifest: Manifest,
    driver,
    *,
    base_url: str,
    secrets: SecretsProvider,
    narration: NarrationProvider,
    events: EventLog,
    pause: float = 0.0,
    say: Callable[[str], None] = print,
    browser: str | None = None,
) -> list[StepResult]:
    """Run every step of `manifest`. Returns one StepResult per step, in order."""
    events.emit("tour.started", appId=manifest.app_id, manifestVersion=manifest.manifest_version,
                stepCount=len(manifest.steps), browser=browser)
    results: list[StepResult] = []
    for step in manifest.steps:
        result = _run_step(manifest, step, driver, base_url, secrets, narration, events, pause, say)
        results.append(result)
        say(f"  {step.id} {step.action}: {result.status}" + (f" ({result.detail})" if result.detail else ""))

    overlay_cleanup(driver)
    events.emit(
        "tour.completed", appId=manifest.app_id, manifestVersion=manifest.manifest_version,
        completed=sum(r.status == COMPLETED for r in results),
        completedWithFallback=sum(r.status == COMPLETED_WITH_FALLBACK for r in results),
        failed=sum(r.status == FAILED for r in results))
    return results


def overlay_cleanup(driver) -> None:
    try:
        overlay.clear_highlight(driver)
    except WebDriverException:
        pass


def _run_step(manifest, step: Step, driver, base_url, secrets, narration, events, pause, say) -> StepResult:
    common = {"appId": manifest.app_id, "stepId": step.id, "action": step.action}
    text = narration.get(manifest.app_id, step.id)

    def fail(reason: str) -> StepResult:
        events.emit("step.failed", **common, reason=reason)
        return StepResult(step.id, step.action, FAILED, reason)

    try:
        if step.action == "navigate":
            assert step.path is not None  # guaranteed by the schema
            navigate(driver, base_url, step.path)
            _show(driver, text, say, step.id)
            events.emit("step.completed", **common, selectorUsed="")
            return StepResult(step.id, step.action, COMPLETED)

        assert step.target is not None  # guaranteed by the schema for every other action
        timeout = step.timeout_seconds or DEFAULT_TIMEOUT
        element, used = _locate(driver, step.target, timeout)
        if element is None:
            _show(driver, step.fallback_message, say, step.id)
            return fail("target not found with the primary or any fallback selector")

        _show(driver, text, say, step.id)
        overlay.highlight(driver, element)
        if pause > 0:
            time.sleep(pause)

        if step.action == "type":
            assert step.input is not None
            value = step.input.text if step.input.text is not None else secrets.get(step.input.secret_ref or "")
            element.clear()
            element.send_keys(value)
        elif step.action == "click":
            element.click()
        elif step.action == "select":
            Select(element).select_by_visible_text(step.option or "")
        # wait_for, assert_visible and highlight need nothing more: the element is visible.

        if used != "primary":
            events.emit("step.selector_fallback", **common, selectorUsed=used)
        events.emit("step.completed", **common, selectorUsed=used)
        return StepResult(step.id, step.action, COMPLETED if used == "primary" else COMPLETED_WITH_FALLBACK,
                          selector_used=used)

    except SecretError as exc:
        _show(driver, step.fallback_message, say, step.id)
        return fail(f"secret '{exc.ref}' is not available")
    except (ActionError, WebDriverException) as exc:
        _show(driver, step.fallback_message, say, step.id)
        return fail(type(exc).__name__)


def _show(driver, text: str | None, say: Callable[[str], None], step_id: str) -> None:
    """Print the text and show it in the on-page banner. A page that cannot show it is not an error."""
    if text:
        say(f"[{step_id}] {text}")
    try:
        overlay.show_narration(driver, text)
    except WebDriverException:
        pass
````
