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
