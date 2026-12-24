# Task (3 of 6): Runner entry point, providers and demo data - Agentic-QA-Studio repository

## Instructions for you (GitHub Copilot)
- Create each file below in the `Agentic-QA-Studio` folder (repo root), at exactly the path shown. Create missing folders.
- If a file already exists, replace its whole content with the block shown.
- Copy contents EXACTLY, character for character. Do not reformat, rename, improve, add or remove anything.
- A block shown empty means: create an empty file.
- Do NOT run any commands, install anything, create a virtual environment, or commit. I will do that myself.
- When done, list every file you created or replaced and anything you could not do.

## Part 1: create or replace these 18 files

#### FILE: `runner/src/aqs_runner/__main__.py`
````python
"""Runner entry point: `python -m aqs_runner` (with `runner/src` on PYTHONPATH).

    python -m aqs_runner                       preflight only
    python -m aqs_runner validate <manifest>   check a manifest file (no browser needed)
    python -m aqs_runner open --demo           open a visible browser on a built-in demo page
    python -m aqs_runner run <manifest> --demo run a verified tour in a visible browser
    python -m aqs_runner run <manifest> --catalog <file>   ...using the app's URL from a catalog file
    python -m aqs_runner run <manifest> --catalog-url http://127.0.0.1:8000   ...or from the AQS API
    python -m aqs_runner demo-site             serve the built-in demo site (default port 8765)

`run` only accepts verified manifests (no override). `validate` offers --allow-unverified for
authoring. Both `open` and `run` ask "Edge or Chrome?" only when both are installed, nothing is
configured and a person is at the terminal (see core/browser.py). --headless exists for
automated tests only.

Exit codes: 0 ok, 1 preflight/validation/browser problem or a failed tour step, 2 bad command line.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

from aqs_runner.core.preflight import PreflightError, ensure_ready


def _preflight(*, need_browser: bool) -> int:
    try:
        if need_browser:
            ensure_ready()
        else:
            ensure_ready(browser_finder=lambda: "not needed for validation")
    except PreflightError as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


def _validate(path: str, allow_unverified: bool) -> int:
    if _preflight(need_browser=False) != 0:
        return 1
    from aqs_runner.core.manifest import ManifestError, load_manifest

    try:
        manifest = load_manifest(path, require_verified=not allow_unverified)
    except ManifestError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"Manifest OK: {manifest.app_id} v{manifest.manifest_version}, {len(manifest.steps)} step(s).")
    return 0


def _hold_window(args: argparse.Namespace) -> None:
    """Keep the browser open at the end so the person can look, unless told otherwise."""
    if sys.stdin.isatty() and not args.headless and args.seconds is None:
        input("Press Enter to close the browser... ")
    else:
        time.sleep(args.seconds if args.seconds is not None else 3)


def _open(args: argparse.Namespace) -> int:
    if _preflight(need_browser=True) != 0:
        return 1
    from aqs_runner.core.actions import ActionError, build_url, navigate
    from aqs_runner.core.browser import BrowserError, choose_browser, create_driver
    from aqs_runner.core.demo_site import start_demo_site

    stop_site = None
    driver = None
    try:
        base_url = args.base_url
        if args.demo:
            base_url, stop_site = start_demo_site()
        build_url(base_url, args.path)  # refuse a bad address or path BEFORE any browser starts
        name = choose_browser(args.browser)
        driver = create_driver(name, headless=args.headless)
        url = navigate(driver, base_url, args.path)
        print(f"Opened {url} in {name}. Page title: {driver.title}")
        _hold_window(args)
    except (BrowserError, ActionError) as exc:
        print(f"Cannot open the page: {exc}", file=sys.stderr)
        return 1
    finally:
        if driver is not None:
            driver.quit()
        if stop_site is not None:
            stop_site()
    return 0


def _run(args: argparse.Namespace) -> int:
    if _preflight(need_browser=True) != 0:
        return 1
    from aqs_runner.core.actions import ActionError, build_url
    from aqs_runner.core.browser import BrowserError, choose_browser, create_driver
    from aqs_runner.core.catalog import CatalogError, check_runnable
    from aqs_runner.core.demo_site import start_demo_site
    from aqs_runner.core.events import EventLog
    from aqs_runner.core.manifest import ManifestError, load_manifest
    from aqs_runner.core.ports import SecretError
    from aqs_runner.core.tour import FAILED, run_tour
    from aqs_runner.providers.catalog.file import FileCatalogProvider
    from aqs_runner.providers.catalog.http import HttpCatalogProvider
    from aqs_runner.providers.narration.file import FileNarrationProvider
    from aqs_runner.providers.secrets.env import EnvSecretsProvider

    stop_site = None
    driver = None
    try:
        manifest_path = Path(args.manifest)
        manifest = load_manifest(manifest_path)  # verified content only, no override
        narration_dir = Path(args.narration_dir) if args.narration_dir else manifest_path.resolve().parent.parent / "narration"

        events = EventLog(args.correlation_id, args.events_file)  # created first: the catalog API gets the same ID

        catalog_app_url = None
        source = _catalog_source(args)
        if source is not None:
            kind, where = source
            if kind == "file":
                provider = FileCatalogProvider(where)
            else:
                try:
                    api_key = EnvSecretsProvider().get("catalog-api-key")  # from the secrets provider, like any credential
                except SecretError:
                    api_key = None  # fine for an API with authentication switched off; otherwise it answers 401
                provider = HttpCatalogProvider(where, correlation_id=events.correlation_id, api_key=api_key)
            entry = provider.get(manifest.app_id)
            check_runnable(entry, manifest)  # active app, and the manifest version the catalog expects
            catalog_app_url = entry.base_url
            print(f"Catalog ({kind}): {entry.name} (owner: {entry.owner}, status: {entry.status}, "
                  f"manifest {entry.manifest_version})")

        base_url = args.base_url or catalog_app_url
        if args.demo:
            base_url, stop_site = start_demo_site()
            if catalog_app_url:
                print("Note: --demo replaces the catalog's base URL.")
        elif args.base_url and catalog_app_url:
            print("Note: --base-url replaces the catalog's base URL.")
        build_url(base_url, "/")  # refuse a bad address BEFORE any browser starts

        name = choose_browser(args.browser)
        print(f"Tour: {manifest.title} ({manifest.app_id} v{manifest.manifest_version}) in {name}")
        print(f"Correlation ID: {events.correlation_id}")
        driver = create_driver(name, headless=args.headless)
        results = run_tour(
            manifest, driver, base_url=base_url, secrets=EnvSecretsProvider(),
            narration=FileNarrationProvider(narration_dir), events=events, pause=args.pace, browser=name)
        failed = [r for r in results if r.status == FAILED]
        print(f"Tour finished: {len(results) - len(failed)} of {len(results)} step(s) completed, {len(failed)} failed.")
        _hold_window(args)
        return 1 if failed else 0
    except (ManifestError, CatalogError, BrowserError, ActionError) as exc:
        print(exc if isinstance(exc, ManifestError | CatalogError) else f"Cannot run the tour: {exc}", file=sys.stderr)
        return 1
    finally:
        if driver is not None:
            driver.quit()
        if stop_site is not None:
            stop_site()


def _catalog_source(args: argparse.Namespace) -> tuple[str, str] | None:
    """Return ('file' | 'api', location) for the configured catalog, or None. Raises ValueError if ambiguous."""
    file_path = args.catalog or os.environ.get("AQS_CATALOG_FILE")
    api_url = args.catalog_url or os.environ.get("AQS_CATALOG_API_URL")
    if args.catalog and args.catalog_url:
        raise ValueError("give either --catalog or --catalog-url, not both")
    if args.catalog:
        return ("file", args.catalog)
    if args.catalog_url:
        return ("api", args.catalog_url)
    if file_path and api_url:
        raise ValueError("both AQS_CATALOG_FILE and AQS_CATALOG_API_URL are set; set only one")
    if file_path:
        return ("file", file_path)
    if api_url:
        return ("api", api_url)
    return None


def _demo_site(port: int) -> int:
    from aqs_runner.core.demo_site import start_demo_site

    try:
        url, stop = start_demo_site(port)
    except OSError as exc:
        print(f"Cannot start the demo site on port {port}: {exc}", file=sys.stderr)
        return 1
    print(f"Demo site running at {url}  (pages: /login, /dashboard). Press Ctrl+C to stop.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        stop()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aqs_runner")
    sub = parser.add_subparsers(dest="command")

    validate = sub.add_parser("validate", help="validate a kt-manifest file")
    validate.add_argument("manifest")
    validate.add_argument("--allow-unverified", action="store_true",
                          help="skip the verified/ folder rule (authoring only)")

    def add_browser_options(command: argparse.ArgumentParser) -> None:
        command.add_argument("--base-url", help="app address, e.g. http://127.0.0.1:8000")
        command.add_argument("--demo", action="store_true", help="use the built-in demo site instead of --base-url")
        command.add_argument("--browser", choices=["auto", "edge", "chrome"],
                             help="skip the question: edge, chrome or auto")
        command.add_argument("--seconds", type=float,
                             help="keep the window open this long at the end instead of waiting for Enter")
        command.add_argument("--headless", action="store_true", help="no window (automated tests only)")

    open_cmd = sub.add_parser("open", help="open a visible browser on a page (smoke test)")
    add_browser_options(open_cmd)
    open_cmd.add_argument("--path", default="/", help="path to open (default /)")

    run_cmd = sub.add_parser("run", help="run a verified tour in a visible browser")
    run_cmd.add_argument("manifest", help="path to a kt-manifest.<appId>.json under a verified/ folder")
    add_browser_options(run_cmd)
    run_cmd.add_argument("--pace", type=float, default=2.0,
                         help="seconds to pause on each highlighted element (default 2)")
    run_cmd.add_argument("--narration-dir", help="narration folder (default: ../narration next to the manifests folder)")
    run_cmd.add_argument("--events-file", help="append events to this file, one JSON object per line")
    run_cmd.add_argument("--correlation-id", help="use this correlation ID instead of generating one")
    run_cmd.add_argument("--catalog", help="catalog JSON file (or set AQS_CATALOG_FILE): gives the app's URL and "
                                           "checks the app is active and the manifest version matches")
    run_cmd.add_argument("--catalog-url", help="the AQS API address, e.g. http://127.0.0.1:8000 (or set "
                                               "AQS_CATALOG_API_URL): same job as --catalog, read from the API")

    demo_cmd = sub.add_parser("demo-site", help="serve the built-in demo site until Ctrl+C")
    demo_cmd.add_argument("--port", type=int, default=8765, help="port to listen on (default 8765)")

    args = parser.parse_args(argv)

    if args.command == "validate":
        return _validate(args.manifest, args.allow_unverified)
    if args.command == "demo-site":
        return _demo_site(args.port)
    if args.command == "open":
        if not args.demo and not args.base_url:
            parser.error("open needs --demo or --base-url")
        return _open(args)
    if args.command == "run":
        try:
            has_catalog = _catalog_source(args) is not None
        except ValueError as exc:
            parser.error(str(exc))
        if not (args.demo or args.base_url or has_catalog):
            parser.error("run needs --demo, --base-url or a catalog (--catalog, --catalog-url, "
                         "AQS_CATALOG_FILE or AQS_CATALOG_API_URL)")
        return _run(args)

    if _preflight(need_browser=True) != 0:
        return 1
    print("Preflight OK. (Run a tour with: python -m aqs_runner run <manifest> --demo)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
````

#### FILE: `runner/src/aqs_runner/providers/__init__.py`
````python
````

#### FILE: `runner/src/aqs_runner/providers/catalog/__init__.py`
````python
````

#### FILE: `runner/src/aqs_runner/providers/catalog/file.py`
````python
"""Catalog from a JSON file shaped like contracts/schemas/catalog.schema.json.

For local use, tests and Plan B-style setups. The file is checked against the schema when it is
loaded; unique app ids are checked here because a schema cannot express that.
"""

from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from aqs_runner.core.catalog import CATALOG_SCHEMA_FILENAME, CatalogEntry, CatalogError
from aqs_runner.core.contracts import find_contract_schema


class FileCatalogProvider:
    def __init__(self, path: str | Path, *, schema_path: str | Path | None = None) -> None:
        self.path = Path(path)
        self._entries = self._load(Path(schema_path) if schema_path is not None else find_contract_schema(CATALOG_SCHEMA_FILENAME))

    def _load(self, schema_file: Path | None) -> dict[str, CatalogEntry]:
        if not self.path.is_file():
            raise CatalogError(["file not found"], self.path)
        if schema_file is None or not schema_file.is_file():
            raise CatalogError([f"schema file {CATALOG_SCHEMA_FILENAME} not found (looked for contracts/schemas/)"], self.path)
        try:
            document = json.loads(self.path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as exc:
            raise CatalogError([f"not valid JSON: {exc.msg} (line {exc.lineno}, column {exc.colno})"], self.path) from exc

        validator = Draft202012Validator(json.loads(schema_file.read_text(encoding="utf-8-sig")))
        problems = [
            f"{'.'.join(str(p) for p in error.absolute_path) or '(root)'}: {error.message}"
            for error in sorted(validator.iter_errors(document), key=lambda e: [str(p) for p in e.absolute_path])
        ]
        if problems:
            raise CatalogError(problems, self.path)

        entries: dict[str, CatalogEntry] = {}
        for app in document["apps"]:
            if app["appId"] in entries:
                problems.append(f"duplicate appId: {app['appId']}")
            entries[app["appId"]] = CatalogEntry.model_validate(app)
        if problems:
            raise CatalogError(problems, self.path)
        return entries

    def get(self, app_id: str) -> CatalogEntry:
        try:
            return self._entries[app_id]
        except KeyError:
            raise CatalogError([f"app '{app_id}' is not in the catalog"], self.path) from None
````

#### FILE: `runner/src/aqs_runner/providers/catalog/http.py`
````python
"""Catalog from the AQS API: GET <api>/catalog/apps/<appId>.

Standard library only, so a runner-only machine needs no extra package. Safety rules:
  - the API address must be plain http(s)://host[:port] (no file:, no path, no credentials)
  - redirects are refused, the wait is limited, and the answer size is capped
  - every answer is checked against the shared contract (contracts/schemas/catalog.schema.json)
    and must be for the app that was asked about
  - the tour's correlation ID is sent as X-Correlation-ID so both sides can be traced together
  - if an API key is given it is sent as X-API-Key, but never over plain http to a non-local host,
    and never echoed in an error
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from jsonschema import Draft202012Validator

from aqs_runner.core.catalog import CATALOG_SCHEMA_FILENAME, CatalogEntry, CatalogError
from aqs_runner.core.contracts import find_contract_schema

_API_URL = re.compile(r"^https?://[^\s/?#@]+$")
_APP_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")
MAX_BYTES = 1_000_000
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
KEY_ENV_VARIABLE = "AQS_SECRET_CATALOG_API_KEY"  # where the runner's key comes from (see providers/secrets/env.py)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class HttpCatalogProvider:
    def __init__(
        self,
        api_url: str,
        *,
        timeout: float = 5.0,
        correlation_id: str | None = None,
        api_key: str | None = None,
        schema_path: str | Path | None = None,
    ) -> None:
        base = api_url.strip().rstrip("/")
        if not _API_URL.match(base):
            raise CatalogError(["the catalog API address must look like http(s)://host[:port] with no path"], api_url)
        if api_key and base.startswith("http://") and urllib.parse.urlsplit(base).hostname not in _LOCAL_HOSTS:
            raise CatalogError(["refusing to send the API key over unencrypted http to a non-local host; use https"], base)
        self.base = base
        self._api_key = api_key or None
        self.timeout = timeout
        self.correlation_id = correlation_id

        schema_file = Path(schema_path) if schema_path is not None else find_contract_schema(CATALOG_SCHEMA_FILENAME)
        if schema_file is None or not schema_file.is_file():
            raise CatalogError([f"schema file {CATALOG_SCHEMA_FILENAME} not found (looked for contracts/schemas/)"], base)
        schema = json.loads(schema_file.read_text(encoding="utf-8-sig"))
        self._validator = Draft202012Validator(
            {"$schema": schema["$schema"], "$defs": schema["$defs"], "$ref": "#/$defs/app"})
        self._opener = urllib.request.build_opener(_NoRedirect)

    def get(self, app_id: str) -> CatalogEntry:
        if not _APP_ID.match(app_id):
            raise CatalogError([f"'{app_id[:40]}' is not a valid app id"], self.base)
        request = urllib.request.Request(f"{self.base}/catalog/apps/{app_id}", headers={"Accept": "application/json"})
        if self.correlation_id:
            request.add_header("X-Correlation-ID", self.correlation_id)
        if self._api_key:
            request.add_header("X-API-Key", self._api_key)

        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                raw = response.read(MAX_BYTES + 1)
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                hint = "check" if self._api_key else "set"
                message = f"the catalog API refused the request (HTTP {exc.code}): it needs a valid API key; {hint} {KEY_ENV_VARIABLE}"
                raise CatalogError([message], self.base) from None
            if exc.code == 404:
                raise CatalogError([f"app '{app_id}' is not in the catalog"], self.base) from None
            raise CatalogError([f"the catalog API answered HTTP {exc.code}"], self.base) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            raise CatalogError([f"cannot reach the catalog API: {reason}"], self.base) from None

        if len(raw) > MAX_BYTES:
            raise CatalogError(["the catalog API answer is too large"], self.base)
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            raise CatalogError(["the catalog API did not return valid JSON"], self.base) from None

        problems = [f"{'.'.join(str(p) for p in e.absolute_path) or '(root)'}: {e.message}"
                    for e in self._validator.iter_errors(data)]
        if problems:
            raise CatalogError(["the catalog API answer does not match the contract:", *problems], self.base)
        if data["appId"] != app_id:
            raise CatalogError([f"asked for '{app_id}' but the API answered for '{data['appId']}'"], self.base)
        return CatalogEntry.model_validate(data)
````

#### FILE: `runner/src/aqs_runner/providers/narration/__init__.py`
````python
````

#### FILE: `runner/src/aqs_runner/providers/narration/file.py`
````python
"""Narration from files: <root>/<appId>/<stepId>.md (for example narration/myapp/step-01.md)."""

from __future__ import annotations

import re
from pathlib import Path

_APP_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_STEP_ID = re.compile(r"^step-[0-9]{2}$")


class FileNarrationProvider:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    def get(self, app_id: str, step_id: str) -> str | None:
        # Both ids are checked so a value can never point outside the narration folder.
        if not (_APP_ID.match(app_id) and _STEP_ID.match(step_id)):
            return None
        path = self.root / app_id / f"{step_id}.md"
        if not path.is_file():
            return None
        text = path.read_text(encoding="utf-8-sig").strip()
        return text or None
````

#### FILE: `runner/src/aqs_runner/providers/secrets/__init__.py`
````python
````

#### FILE: `runner/src/aqs_runner/providers/secrets/env.py`
````python
"""Secrets from environment variables. For local use and tests; Key Vault comes later.

A reference such as 'training-password' is read from the variable AQS_SECRET_TRAINING_PASSWORD
(upper-cased, '-' becomes '_'). Values are never printed or logged; errors name only the variable.
"""

from __future__ import annotations

import os
import re

from aqs_runner.core.ports import SecretError

_REF = re.compile(r"^[A-Za-z0-9_-]{1,100}$")
PREFIX = "AQS_SECRET_"


def variable_name(ref: str) -> str:
    return PREFIX + ref.upper().replace("-", "_")


class EnvSecretsProvider:
    def get(self, ref: str) -> str:
        if not _REF.match(ref):
            raise SecretError("(invalid)", "the reference may only contain letters, digits, '-' and '_'")
        name = variable_name(ref)
        value = os.environ.get(name)
        if not value:
            raise SecretError(ref, f"set the environment variable {name}")
        return value
````

#### FILE: `runner/demo/catalog.demo.json`
````json
{
  "schemaVersion": "1.0",
  "apps": [
    {
      "appId": "demoapp",
      "name": "Demo app",
      "baseUrl": "http://127.0.0.1:8765",
      "owner": "Demo team",
      "status": "active",
      "manifestVersion": "0.1.0"
    }
  ]
}
````

#### FILE: `runner/demo/README.md`
````markdown
# Demo fixtures

A tiny tour for the built-in demo site (`python -m aqs_runner run ... --demo`).

- It sits in a folder named `verified/` only so the runner's verified-content rule accepts it.
- It is a test fixture, not real reviewed content. Real tours live under `products/pathfinder/`.
- Layout mirrors real content: `verified/manifests/` and `verified/narration/<appId>/step-NN.md`.
````

#### FILE: `runner/demo/verified/manifests/kt-manifest.demoapp.json`
````json
{
  "schemaVersion": "1.0",
  "appId": "demoapp",
  "manifestVersion": "0.1.0",
  "title": "Demo app: sign in and open the dashboard",
  "description": "Demo fixture for the runner's built-in demo site. Not real content. Step 03 deliberately uses a wrong primary selector so you can watch the fallback selector take over.",
  "steps": [
    {
      "id": "step-01",
      "action": "navigate",
      "path": "/login"
    },
    {
      "id": "step-02",
      "action": "highlight",
      "target": {
        "primary": { "by": "id", "value": "username" },
        "fallback": [{ "by": "name", "value": "username" }]
      },
      "fallbackMessage": "The username box is the first field on the sign-in page."
    },
    {
      "id": "step-03",
      "action": "type",
      "target": {
        "primary": { "by": "id", "value": "user-name" },
        "fallback": [{ "by": "name", "value": "username" }]
      },
      "input": { "text": "demo-user" },
      "fallbackMessage": "Type your username in the first field.",
      "timeoutSeconds": 2
    },
    {
      "id": "step-04",
      "action": "type",
      "target": {
        "primary": { "by": "id", "value": "password" },
        "fallback": [{ "by": "css", "value": "input[type='password']" }]
      },
      "input": { "secretRef": "training-password" },
      "fallbackMessage": "Type your password in the second field."
    },
    {
      "id": "step-05",
      "action": "click",
      "target": {
        "primary": { "by": "css", "value": "button[type='submit']" },
        "fallback": [{ "by": "link_text", "value": "Sign in" }]
      },
      "fallbackMessage": "Select the Sign in button.",
      "timeoutSeconds": 5
    },
    {
      "id": "step-06",
      "action": "assert_visible",
      "target": {
        "primary": { "by": "css", "value": "h1.dashboard-title" },
        "fallback": [{ "by": "xpath", "value": "//h1[contains(., 'Dashboard')]" }]
      },
      "fallbackMessage": "After signing in you should see the Dashboard heading.",
      "timeoutSeconds": 5
    }
  ]
}
````

#### FILE: `runner/demo/verified/narration/demoapp/step-01.md`
````markdown
Welcome! First we open the sign-in page of the demo app.
````

#### FILE: `runner/demo/verified/narration/demoapp/step-02.md`
````markdown
This is the username box. We will fill it in a moment.
````

#### FILE: `runner/demo/verified/narration/demoapp/step-03.md`
````markdown
We type the username here. Notice the guide found this box even though the first way of finding it did not work.
````

#### FILE: `runner/demo/verified/narration/demoapp/step-04.md`
````markdown
Now the password. It is read from a protected setting, so it is never shown here.
````

#### FILE: `runner/demo/verified/narration/demoapp/step-05.md`
````markdown
We select Sign in to continue.
````

#### FILE: `runner/demo/verified/narration/demoapp/step-06.md`
````markdown
You are in. The Dashboard heading confirms the sign-in worked. That is the end of the tour.
````
