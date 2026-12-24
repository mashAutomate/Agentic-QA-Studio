# Task (4 of 6): Runner tests - Agentic-QA-Studio repository

## Instructions for you (GitHub Copilot)
- Create each file below in the `Agentic-QA-Studio` folder (repo root), at exactly the path shown. Create missing folders.
- If a file already exists, replace its whole content with the block shown.
- Copy contents EXACTLY, character for character. Do not reformat, rename, improve, add or remove anything.
- A block shown empty means: create an empty file.
- Do NOT run any commands, install anything, create a virtual environment, or commit. I will do that myself.
- When done, list every file you created or replaced and anything you could not do.

## Part 1: create or replace these 9 files

#### FILE: `runner/tests/test_actions.py`
````python
import pytest

from aqs_runner.core.actions import ActionError, build_url, navigate


class FakeDriver:
    def __init__(self):
        self.visited = []

    def get(self, url):
        self.visited.append(url)


def test_build_url_joins_base_and_path():
    assert build_url("http://127.0.0.1:8000", "/login") == "http://127.0.0.1:8000/login"


def test_trailing_slash_on_base_is_handled():
    assert build_url("https://app.example.invalid/", "/home") == "https://app.example.invalid/home"


def test_port_and_query_style_paths_are_fine():
    assert build_url("http://localhost:3000", "/a/b?x=1") == "http://localhost:3000/a/b?x=1"


@pytest.mark.parametrize("path", [
    "login",                         # no leading slash
    "//evil.example.invalid/x",      # protocol-relative
    "https://evil.example.invalid",  # absolute URL
    "/ok path",                      # whitespace
    "/a:b",                          # colon
    "",
])
def test_unsafe_paths_are_refused(path):
    with pytest.raises(ActionError):
        build_url("http://127.0.0.1:8000", path)


@pytest.mark.parametrize("base", [
    "127.0.0.1:8000",                 # no scheme
    "ftp://host",                     # wrong scheme
    "http://host/with/path",          # path in base
    "http://host evil",               # whitespace
    "javascript:alert(1)",
    "",
])
def test_bad_base_urls_are_refused(base):
    with pytest.raises(ActionError):
        build_url(base, "/login")


def test_navigate_calls_driver_once_with_the_final_url():
    driver = FakeDriver()
    assert navigate(driver, "http://127.0.0.1:8000", "/login") == "http://127.0.0.1:8000/login"
    assert driver.visited == ["http://127.0.0.1:8000/login"]


def test_navigate_with_unsafe_path_never_touches_the_driver():
    driver = FakeDriver()
    with pytest.raises(ActionError):
        navigate(driver, "http://127.0.0.1:8000", "//evil.example.invalid")
    assert driver.visited == []
````

#### FILE: `runner/tests/test_browser.py`
````python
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
````

#### FILE: `runner/tests/test_catalog.py`
````python
import json
import socket
import urllib.request
from pathlib import Path

import pytest

from aqs_runner import __main__ as entry
from aqs_runner.core import preflight
from aqs_runner.core.catalog import CatalogError, check_runnable
from aqs_runner.core.demo_site import start_demo_site
from aqs_runner.core.manifest import load_manifest
from aqs_runner.providers.catalog.file import FileCatalogProvider

RUNNER = Path(__file__).resolve().parents[1]
DEMO_MANIFEST = RUNNER / "demo" / "verified" / "manifests" / "kt-manifest.demoapp.json"
DEMO_CATALOG = RUNNER / "demo" / "catalog.demo.json"
EXAMPLE_CATALOG = RUNNER.parent / "contracts" / "schemas" / "examples" / "catalog.example.json"
SECRET_VALUE = "S3cr3t-VALUE-for-test"


def write_catalog(path: Path, *apps) -> Path:
    path.write_text(json.dumps({"schemaVersion": "1.0", "apps": list(apps)}), encoding="utf-8")
    return path


def app(**overrides) -> dict:
    base = {"appId": "demoapp", "name": "Demo app", "baseUrl": "http://127.0.0.1:1", "owner": "Demo team",
            "status": "active", "manifestVersion": "0.1.0"}
    return {**base, **overrides}


# --- file provider ---------------------------------------------------------------------------------

def test_example_and_demo_catalogs_load():
    assert FileCatalogProvider(EXAMPLE_CATALOG).get("sampleapp").owner == "Sample QA team"
    demo = FileCatalogProvider(DEMO_CATALOG).get("demoapp")
    assert demo.base_url == "http://127.0.0.1:8765" and demo.status == "active"


def test_unknown_app_is_a_clear_error():
    with pytest.raises(CatalogError, match="'nope' is not in the catalog"):
        FileCatalogProvider(DEMO_CATALOG).get("nope")


def test_missing_file(tmp_path):
    with pytest.raises(CatalogError, match="file not found"):
        FileCatalogProvider(tmp_path / "none.json")


def test_invalid_json_reports_the_position(tmp_path):
    bad = tmp_path / "c.json"
    bad.write_text('{\n "apps": \n}', encoding="utf-8")
    with pytest.raises(CatalogError, match="not valid JSON.*line 3"):
        FileCatalogProvider(bad)


def test_schema_problems_are_listed_together(tmp_path):
    path = write_catalog(tmp_path / "c.json", app(baseUrl="http://x.invalid/with/path"), app(appId="Bad Id", status="maybe"))
    with pytest.raises(CatalogError) as info:
        FileCatalogProvider(path)
    problems = info.value.problems
    assert any(p.startswith("apps.0.baseUrl") for p in problems)
    assert any(p.startswith("apps.1.appId") for p in problems)
    assert any(p.startswith("apps.1.status") for p in problems)


def test_duplicate_app_ids_are_rejected(tmp_path):
    path = write_catalog(tmp_path / "c.json", app(), app(name="Again"))
    with pytest.raises(CatalogError, match="duplicate appId: demoapp"):
        FileCatalogProvider(path)


def test_entry_is_immutable():
    entry_ = FileCatalogProvider(DEMO_CATALOG).get("demoapp")
    with pytest.raises(Exception, match="frozen"):
        entry_.status = "retired"  # type: ignore[misc]


# --- the rules for touring ----------------------------------------------------------------------------

def test_active_app_with_matching_version_is_runnable(tmp_path):
    check_runnable(FileCatalogProvider(DEMO_CATALOG).get("demoapp"), load_manifest(DEMO_MANIFEST))


@pytest.mark.parametrize("status", ["draft", "retired"])
def test_only_active_apps_can_be_toured(tmp_path, status):
    provider = FileCatalogProvider(write_catalog(tmp_path / "c.json", app(status=status)))
    with pytest.raises(CatalogError, match=f"status '{status}'"):
        check_runnable(provider.get("demoapp"), load_manifest(DEMO_MANIFEST))


def test_manifest_version_must_match_the_catalog(tmp_path):
    provider = FileCatalogProvider(write_catalog(tmp_path / "c.json", app(manifestVersion="0.2.0")))
    with pytest.raises(CatalogError, match="0.2.0.*0.1.0"):
        check_runnable(provider.get("demoapp"), load_manifest(DEMO_MANIFEST))


# --- the demo site on a fixed port ---------------------------------------------------------------------

def test_demo_site_can_use_a_chosen_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    base_url, stop = start_demo_site(port)
    try:
        assert base_url == f"http://127.0.0.1:{port}"
        assert "Sign in" in urllib.request.urlopen(base_url + "/login", timeout=5).read().decode()
    finally:
        stop()


# --- the run command and the catalog (no browser is started) -----------------------------------------------

@pytest.fixture
def no_browser(monkeypatch):
    """Preflight passes, and starting a browser is a test failure: these cases must stop before that."""
    monkeypatch.setattr(entry, "_preflight", lambda **kw: 0)

    def boom(*a, **k):
        raise AssertionError("a browser must not start in this case")

    monkeypatch.setattr("aqs_runner.core.browser.create_driver", boom)
    monkeypatch.delenv("AQS_CATALOG_FILE", raising=False)
    monkeypatch.delenv("AQS_BROWSER", raising=False)


def run(*args):
    return entry.main(["run", str(DEMO_MANIFEST), "--headless", "--pace", "0", "--seconds", "0", *args])


def test_run_refuses_a_draft_app(no_browser, tmp_path, capsys):
    path = write_catalog(tmp_path / "c.json", app(status="draft"))
    assert run("--catalog", str(path)) == 1
    assert "status 'draft'" in capsys.readouterr().err


def test_run_refuses_a_version_mismatch(no_browser, tmp_path, capsys):
    path = write_catalog(tmp_path / "c.json", app(manifestVersion="9.9.9"))
    assert run("--catalog", str(path)) == 1
    assert "9.9.9" in capsys.readouterr().err


def test_run_refuses_an_app_missing_from_the_catalog(no_browser, tmp_path, capsys):
    path = write_catalog(tmp_path / "c.json", app(appId="otherapp"))
    assert run("--catalog", str(path)) == 1
    assert "'demoapp' is not in the catalog" in capsys.readouterr().err


def test_run_refuses_a_broken_catalog_file(no_browser, tmp_path, capsys):
    path = write_catalog(tmp_path / "c.json", app(baseUrl="not-a-url"))
    assert run("--catalog", str(path)) == 1
    assert "baseUrl" in capsys.readouterr().err


def test_run_needs_some_source_for_the_app_address(no_browser):
    with pytest.raises(SystemExit) as info:
        run()
    assert info.value.code == 2


def test_catalog_file_can_come_from_the_environment(no_browser, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AQS_CATALOG_FILE", str(write_catalog(tmp_path / "c.json", app(status="retired"))))
    assert run() == 1  # got past the argument check and failed on the catalog's status
    assert "status 'retired'" in capsys.readouterr().err


# --- the run command and the catalog (real browser) ---------------------------------------------------------

browser = pytest.mark.browser


@pytest.fixture
def browser_name():
    found = preflight.find_browsers()
    if not found:
        pytest.skip("no browser installed on this machine")
    return "chrome" if "chrome" in found else next(iter(found))


@pytest.fixture
def site():
    base_url, stop = start_demo_site()
    yield base_url
    stop()


@browser
def test_run_takes_the_address_from_the_catalog(browser_name, site, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AQS_SECRET_TRAINING_PASSWORD", SECRET_VALUE)
    path = write_catalog(tmp_path / "c.json", app(baseUrl=site))
    code = run("--catalog", str(path), "--browser", browser_name)
    out = capsys.readouterr().out
    assert code == 0, out
    assert "Catalog (file): Demo app (owner: Demo team, status: active, manifest 0.1.0)" in out
    assert "Tour finished: 6 of 6 step(s) completed, 0 failed." in out
    assert SECRET_VALUE not in out


@browser
def test_explicit_demo_replaces_the_catalog_address(browser_name, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AQS_SECRET_TRAINING_PASSWORD", SECRET_VALUE)
    path = write_catalog(tmp_path / "c.json", app(baseUrl="http://127.0.0.1:1"))  # nothing listens there
    code = run("--catalog", str(path), "--demo", "--browser", browser_name)
    out = capsys.readouterr().out
    assert code == 0, out
    assert "Note: --demo replaces the catalog's base URL." in out
````

#### FILE: `runner/tests/test_catalog_http.py`
````python
"""The API-backed catalog provider: against tiny stub servers (error cases) and the real AQS API."""

import http.server
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import pytest

from aqs_runner import __main__ as entry
from aqs_runner.core import preflight
from aqs_runner.core.catalog import CatalogError
from aqs_runner.core.demo_site import start_demo_site
from aqs_runner.providers.catalog.http import HttpCatalogProvider

REPO = Path(__file__).resolve().parents[2]
DEMO_MANIFEST = REPO / "runner" / "demo" / "verified" / "manifests" / "kt-manifest.demoapp.json"
SECRET_VALUE = "S3cr3t-VALUE-for-test"

GOOD = {"appId": "demoapp", "name": "Demo app", "baseUrl": "http://127.0.0.1:8765", "owner": "Demo team",
        "status": "active", "manifestVersion": "0.1.0"}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Stub:
    """A one-route web server that answers whatever the test tells it to, and records what it was asked."""

    def __init__(self, status=200, body=None, raw=None, headers=None):
        self.requests: list[dict] = []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                outer.requests.append({"path": self.path, "headers": dict(self.headers)})
                payload = raw if raw is not None else json.dumps(body if body is not None else GOOD).encode()
                self.send_response(status)
                for key, value in (headers or {}).items():
                    self.send_header(key, value)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def stub():
    made = []

    def make(**kwargs):
        s = Stub(**kwargs)
        made.append(s)
        return s

    yield make
    for s in made:
        s.close()


def test_good_answer_becomes_a_catalog_entry(stub):
    s = stub()
    entry_ = HttpCatalogProvider(s.url).get("demoapp")
    assert entry_.app_id == "demoapp" and entry_.status == "active" and entry_.manifest_version == "0.1.0"
    assert s.requests[0]["path"] == "/catalog/apps/demoapp"


def test_correlation_id_is_sent_to_the_api(stub):
    s = stub()
    HttpCatalogProvider(s.url, correlation_id="corr-77").get("demoapp")
    sent = {name.lower(): value for name, value in s.requests[0]["headers"].items()}  # header names are case-insensitive
    assert sent["x-correlation-id"] == "corr-77"


def test_api_key_is_sent_in_the_header(stub):
    s = stub()
    HttpCatalogProvider(s.url, api_key="k" * 40).get("demoapp")
    sent = {name.lower(): value for name, value in s.requests[0]["headers"].items()}
    assert sent["x-api-key"] == "k" * 40


def test_no_key_means_no_key_header(stub):
    s = stub()
    HttpCatalogProvider(s.url).get("demoapp")
    assert "x-api-key" not in {name.lower() for name in s.requests[0]["headers"]}


def test_401_message_is_helpful_and_never_shows_the_key(stub):
    s = stub(status=401, body={"detail": "invalid API key"})
    key = "SECRETKEY" + "z" * 31
    with pytest.raises(CatalogError) as caught:
        HttpCatalogProvider(s.url, api_key=key).get("demoapp")
    assert "AQS_SECRET_CATALOG_API_KEY" in str(caught.value) and key not in str(caught.value)
    assert key not in repr(caught.value.args)


def test_key_over_plain_http_to_a_remote_host_is_refused():
    with pytest.raises(CatalogError, match="use https"):
        HttpCatalogProvider("http://api.example.invalid", api_key="k" * 40)


def test_key_over_https_is_accepted():
    HttpCatalogProvider("https://api.example.invalid", api_key="k" * 40)


def test_404_means_not_in_the_catalog(stub):
    s = stub(status=404, body={"detail": "x"})
    with pytest.raises(CatalogError, match="'demoapp' is not in the catalog"):
        HttpCatalogProvider(s.url).get("demoapp")


def test_other_http_errors_are_reported_with_the_code(stub):
    s = stub(status=503, body={"detail": "not configured"})
    with pytest.raises(CatalogError, match="HTTP 503"):
        HttpCatalogProvider(s.url).get("demoapp")


def test_redirects_are_refused(stub):
    s = stub(status=302, headers={"Location": "http://evil.example.invalid/"})
    with pytest.raises(CatalogError, match="HTTP 302"):
        HttpCatalogProvider(s.url).get("demoapp")


def test_unreachable_api_gives_a_clear_error():
    with pytest.raises(CatalogError, match="cannot reach the catalog API"):
        HttpCatalogProvider(f"http://127.0.0.1:{free_port()}", timeout=1).get("demoapp")


def test_non_json_answer_is_rejected(stub):
    s = stub(raw=b"<html>oops</html>")
    with pytest.raises(CatalogError, match="not return valid JSON"):
        HttpCatalogProvider(s.url).get("demoapp")


def test_answer_that_breaks_the_contract_is_rejected(stub):
    s = stub(body={**GOOD, "baseUrl": "http://x.invalid/with/path", "status": "maybe"})
    with pytest.raises(CatalogError) as info:
        HttpCatalogProvider(s.url).get("demoapp")
    assert "does not match the contract" in info.value.problems[0]
    assert any("baseUrl" in p for p in info.value.problems) and any("status" in p for p in info.value.problems)


def test_extra_fields_in_the_answer_are_rejected(stub):
    s = stub(body={**GOOD, "password": "x"})
    with pytest.raises(CatalogError, match="does not match the contract"):
        HttpCatalogProvider(s.url).get("demoapp")


def test_answer_for_a_different_app_is_rejected(stub):
    s = stub(body={**GOOD, "appId": "otherapp"})
    with pytest.raises(CatalogError, match="asked for 'demoapp' but the API answered for 'otherapp'"):
        HttpCatalogProvider(s.url).get("demoapp")


def test_oversized_answer_is_rejected(stub):
    s = stub(raw=b"x" * 1_100_000)
    with pytest.raises(CatalogError, match="too large"):
        HttpCatalogProvider(s.url).get("demoapp")


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://host", "http://host/with/path", "127.0.0.1:8000",
                                 "http://user:pass@host", "http://host?x=1", ""])
def test_unsafe_api_addresses_are_refused(url):
    with pytest.raises(CatalogError, match="must look like"):
        HttpCatalogProvider(url)


@pytest.mark.parametrize("app_id", ["../etc", "Bad", "has space", "", "a/b"])
def test_invalid_app_ids_never_reach_the_network(stub, app_id):
    s = stub()
    with pytest.raises(CatalogError, match="not a valid app id"):
        HttpCatalogProvider(s.url).get(app_id)
    assert s.requests == []


# --- the real API, started as a separate process -----------------------------------------------------------

API_SRC = REPO / "api" / "src"


def api_available() -> bool:
    try:
        import fastapi  # noqa: F401
        import uvicorn  # noqa: F401
    except ImportError:
        return False
    return API_SRC.is_dir()


@pytest.fixture
def api_key():
    return secrets.token_urlsafe(32)


@pytest.fixture
def real_api(tmp_path, api_key):
    if not api_available():
        pytest.skip("the API packages are not installed on this machine")
    site_url, stop_site = start_demo_site()
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps({"schemaVersion": "1.0", "apps": [
        {**GOOD, "baseUrl": site_url},
        {**GOOD, "appId": "draftapp", "status": "draft"},
    ]}), encoding="utf-8")
    port = free_port()
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "aqs_api.main:app", "--app-dir", str(API_SRC), "--port", str(port),
         "--log-level", "warning"],
        env={**os.environ, "AQS_CATALOG_FILE": str(catalog), "AQS_API_KEYS": f"runner:{api_key}"}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(url + "/health", timeout=1)
                break
            except OSError:
                time.sleep(0.25)
        else:
            pytest.fail("the API did not start")
        yield url
    finally:
        process.terminate()
        process.wait(timeout=10)
        stop_site()


def test_real_api_answers_the_runner(real_api, api_key):
    provider = HttpCatalogProvider(real_api, api_key=api_key)
    assert provider.get("demoapp").status == "active"
    assert provider.get("draftapp").status == "draft"
    with pytest.raises(CatalogError, match="not in the catalog"):
        provider.get("nope")


def test_real_api_without_a_key_gives_a_helpful_message(real_api):
    with pytest.raises(CatalogError, match="needs a valid API key; set AQS_SECRET_CATALOG_API_KEY"):
        HttpCatalogProvider(real_api).get("demoapp")


def test_real_api_with_a_wrong_key_says_check(real_api):
    with pytest.raises(CatalogError, match="check AQS_SECRET_CATALOG_API_KEY"):
        HttpCatalogProvider(real_api, api_key="x" * 40).get("demoapp")


@pytest.fixture
def secret(monkeypatch, api_key):
    monkeypatch.setenv("AQS_SECRET_CATALOG_API_KEY", api_key)
    monkeypatch.setenv("AQS_SECRET_TRAINING_PASSWORD", SECRET_VALUE)
    monkeypatch.delenv("AQS_CATALOG_FILE", raising=False)
    monkeypatch.delenv("AQS_CATALOG_API_URL", raising=False)
    monkeypatch.delenv("AQS_BROWSER", raising=False)


def run_cli(*args):
    return entry.main(["run", str(DEMO_MANIFEST), "--headless", "--pace", "0", "--seconds", "0", *args])


@pytest.mark.browser
def test_tour_runs_with_the_address_from_the_real_api(real_api, secret, capsys):
    found = preflight.find_browsers()
    if not found:
        pytest.skip("no browser installed on this machine")
    browser = "chrome" if "chrome" in found else next(iter(found))
    code = run_cli("--catalog-url", real_api, "--browser", browser, "--correlation-id", "cli-77")
    out = capsys.readouterr().out
    assert code == 0, out
    assert "Catalog (api): Demo app (owner: Demo team, status: active, manifest 0.1.0)" in out
    assert "Tour finished: 6 of 6 step(s) completed, 0 failed." in out
    assert SECRET_VALUE not in out


@pytest.fixture
def no_browser(secret, monkeypatch):
    monkeypatch.setattr(entry, "_preflight", lambda **kw: 0)
    monkeypatch.setattr("aqs_runner.core.browser.create_driver", lambda *a, **k: pytest.fail("no browser expected"))


@pytest.mark.parametrize("answer, expected", [
    ({**GOOD, "status": "draft"}, "status 'draft'"),
    ({**GOOD, "status": "retired"}, "status 'retired'"),
    ({**GOOD, "manifestVersion": "9.9.9"}, "9.9.9"),
])
def test_run_refuses_when_the_api_says_the_app_may_not_be_toured(no_browser, stub, capsys, answer, expected):
    s = stub(body=answer)
    assert run_cli("--catalog-url", s.url) == 1
    assert expected in capsys.readouterr().err


def test_run_refuses_an_app_the_api_does_not_know(no_browser, stub, capsys):
    s = stub(status=404, body={"detail": "x"})
    assert run_cli("--catalog-url", s.url) == 1
    assert "'demoapp' is not in the catalog" in capsys.readouterr().err


def test_unreachable_api_stops_the_run_before_any_browser(no_browser, capsys):
    assert run_cli("--catalog-url", f"http://127.0.0.1:{free_port()}") == 1
    assert "cannot reach the catalog API" in capsys.readouterr().err


def test_file_and_api_options_together_are_a_usage_error(secret):
    with pytest.raises(SystemExit) as info:
        run_cli("--catalog", "a.json", "--catalog-url", "http://127.0.0.1:1")
    assert info.value.code == 2


def test_both_environment_settings_are_ambiguous(secret, monkeypatch):
    monkeypatch.setenv("AQS_CATALOG_FILE", "a.json")
    monkeypatch.setenv("AQS_CATALOG_API_URL", "http://127.0.0.1:1")
    with pytest.raises(SystemExit) as info:
        run_cli()
    assert info.value.code == 2


def test_api_url_can_come_from_the_environment(no_browser, monkeypatch, capsys):
    monkeypatch.setenv("AQS_CATALOG_API_URL", f"http://127.0.0.1:{free_port()}")
    assert run_cli() == 1  # got past the argument check, then could not reach the API
    assert "cannot reach the catalog API" in capsys.readouterr().err
````

#### FILE: `runner/tests/test_choose_browser.py`
````python
import urllib.request

import pytest

from aqs_runner import __main__ as entry
from aqs_runner.core import preflight
from aqs_runner.core.browser import BrowserError, choose_browser
from aqs_runner.core.demo_site import start_demo_site

BOTH = {"edge": "edge.exe", "chrome": "chrome.exe"}


@pytest.fixture(autouse=True)
def no_browser_setting(monkeypatch):
    monkeypatch.delenv("AQS_BROWSER", raising=False)


class Script:
    """Stands in for the person at the keyboard."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.prompts = []
        self.said = []

    def ask(self, prompt):
        self.prompts.append(prompt)
        if not self.answers:
            raise EOFError
        return self.answers.pop(0)

    def say(self, text):
        self.said.append(text)


def test_asks_when_both_installed_nothing_set_and_a_person_is_there():
    script = Script("2")
    assert choose_browser(found=BOTH, interactive=True, ask=script.ask, say=script.say) == "chrome"
    assert len(script.prompts) == 1
    assert any("Edge" in line for line in script.said) and any("Chrome" in line for line in script.said)


def test_answer_one_is_edge_and_names_work():
    assert choose_browser(found=BOTH, interactive=True, ask=Script("1").ask, say=Script().say) == "edge"
    assert choose_browser(found=BOTH, interactive=True, ask=Script("  Chrome ").ask, say=Script().say) == "chrome"


def test_bad_answers_are_retried_then_accepted():
    script = Script("9", "firefox", "1")
    assert choose_browser(found=BOTH, interactive=True, ask=script.ask, say=script.say) == "edge"
    assert len(script.prompts) == 3


def test_three_bad_answers_give_a_clear_error():
    with pytest.raises(BrowserError, match="AQS_BROWSER"):
        choose_browser(found=BOTH, interactive=True, ask=Script("x", "y", "z").ask, say=Script().say)


def test_no_answer_at_all_gives_a_clear_error():
    with pytest.raises(BrowserError, match="no browser was chosen"):
        choose_browser(found=BOTH, interactive=True, ask=Script().ask, say=Script().say)


def test_never_asks_without_a_person():
    script = Script("2")
    assert choose_browser(found=BOTH, interactive=False, ask=script.ask, say=script.say) == "edge"
    assert script.prompts == []


def test_never_asks_when_only_one_browser_is_installed():
    script = Script("1")
    assert choose_browser(found={"chrome": "c.exe"}, interactive=True, ask=script.ask, say=script.say) == "chrome"
    assert script.prompts == []


def test_explicit_choice_skips_the_question():
    script = Script("1")
    assert choose_browser("chrome", found=BOTH, interactive=True, ask=script.ask, say=script.say) == "chrome"
    assert script.prompts == []


def test_environment_setting_skips_the_question(monkeypatch):
    monkeypatch.setenv("AQS_BROWSER", "chrome")
    script = Script("1")
    assert choose_browser(found=BOTH, interactive=True, ask=script.ask, say=script.say) == "chrome"
    assert script.prompts == []


def test_auto_setting_skips_the_question_and_prefers_edge():
    script = Script("2")
    assert choose_browser("auto", found=BOTH, interactive=True, ask=script.ask, say=script.say) == "edge"
    assert script.prompts == []


def test_nothing_installed_fails_without_asking():
    script = Script("1")
    with pytest.raises(BrowserError, match="no Edge or Chrome"):
        choose_browser(found={}, interactive=True, ask=script.ask, say=script.say)
    assert script.prompts == []


def test_explicit_choice_that_is_not_installed_fails():
    with pytest.raises(BrowserError, match="not installed"):
        choose_browser("edge", found={"chrome": "c.exe"}, interactive=True)


# --- demo page and the open command --------------------------------------------------------------

def test_demo_site_serves_the_page_and_stops():
    base_url, stop = start_demo_site()
    try:
        body = urllib.request.urlopen(base_url + "/anything", timeout=5).read().decode()
        assert "AQS demo page" in body
    finally:
        stop()


def test_open_requires_demo_or_base_url(capsys):
    with pytest.raises(SystemExit) as info:
        entry.main(["open"])
    assert info.value.code == 2


@pytest.mark.parametrize("base_url, path", [
    ("http://127.0.0.1:1", "//evil.example.invalid"),
    ("http://127.0.0.1:1", "https://evil.example.invalid"),
    ("not-a-url", "/ok"),
])
def test_open_refuses_bad_input_before_any_browser_starts(monkeypatch, capsys, base_url, path):
    started = []
    monkeypatch.setattr("aqs_runner.core.browser.create_driver", lambda *a, **k: started.append(1))
    monkeypatch.setattr("aqs_runner.core.browser.choose_browser", lambda *a, **k: started.append(1))
    code = entry.main(["open", "--base-url", base_url, "--path", path, "--headless", "--seconds", "0"])
    assert code == 1
    assert started == []
    assert "Cannot open the page" in capsys.readouterr().err


@pytest.mark.browser
@pytest.mark.parametrize("name", ["edge", "chrome"])
def test_open_command_runs_in_a_real_browser(name, capsys):
    if name not in preflight.find_browsers():
        pytest.skip(f"{name} is not installed on this machine")
    code = entry.main(["open", "--demo", "--browser", name, "--headless", "--seconds", "0"])
    captured = capsys.readouterr()
    out = captured.out
    assert code == 0, captured.err
    assert f"in {name}" in out and "Page title: AQS demo page" in out
````

#### FILE: `runner/tests/test_manifest.py`
````python
import json
import shutil
from pathlib import Path

import pytest
from pydantic import ValidationError

from aqs_runner import __main__ as entry
from aqs_runner.core import manifest as manifest_module
from aqs_runner.core.manifest import ManifestError, find_schema, load_manifest

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = REPO_ROOT / "contracts" / "schemas" / "examples" / "kt-manifest.sampleapp.json"


@pytest.fixture
def verified_dir(tmp_path: Path) -> Path:
    d = tmp_path / "products" / "pathfinder" / "02-app-kt" / "verified" / "manifests"
    d.mkdir(parents=True)
    return d


@pytest.fixture
def good(verified_dir: Path) -> Path:
    target = verified_dir / "kt-manifest.sampleapp.json"
    shutil.copy(EXAMPLE, target)
    return target


def edit(path: Path, change) -> None:
    doc = json.loads(path.read_text(encoding="utf-8"))
    change(doc)
    path.write_text(json.dumps(doc), encoding="utf-8")


def problems_of(path: Path, **kwargs) -> list[str]:
    with pytest.raises(ManifestError) as info:
        load_manifest(path, **kwargs)
    return info.value.problems


def test_schema_is_found_automatically():
    assert find_schema() is not None


def test_valid_manifest_loads_into_typed_object(good):
    m = load_manifest(good)
    assert m.app_id == "sampleapp"
    assert m.manifest_version == "0.1.0"
    assert len(m.steps) == 5
    assert m.steps[0].action == "navigate" and m.steps[0].path == "/login"
    typed = m.steps[2]
    assert typed.input is not None and typed.input.secret_ref == "training-user"
    assert typed.target is not None
    assert typed.target.primary.by == "id" and typed.target.fallback[0].by == "name"
    assert m.steps[3].timeout_seconds == 15


def test_loaded_manifest_is_immutable(good):
    m = load_manifest(good)
    with pytest.raises(ValidationError):
        m.title = "changed"  # type: ignore[misc]


def test_missing_file(verified_dir):
    assert problems_of(verified_dir / "kt-manifest.nothing.json") == ["file not found"]


def test_unverified_location_is_refused(tmp_path):
    other = tmp_path / "somewhere"
    other.mkdir()
    target = other / "kt-manifest.sampleapp.json"
    shutil.copy(EXAMPLE, target)
    assert "verified/" in problems_of(target)[0]


def test_ai_generated_location_is_refused(tmp_path):
    d = tmp_path / "02-app-kt" / "ai-generated"
    d.mkdir(parents=True)
    target = d / "kt-manifest.sampleapp.json"
    shutil.copy(EXAMPLE, target)
    assert "ai-generated" in problems_of(target)[0]


def test_ai_generated_inside_verified_path_is_still_refused(tmp_path):
    d = tmp_path / "verified" / "ai-generated"
    d.mkdir(parents=True)
    target = d / "kt-manifest.sampleapp.json"
    shutil.copy(EXAMPLE, target)
    assert "ai-generated" in problems_of(target)[0]


def test_allow_unverified_skips_only_the_location_rule(tmp_path):
    target = tmp_path / "kt-manifest.sampleapp.json"
    shutil.copy(EXAMPLE, target)
    assert load_manifest(target, require_verified=False).app_id == "sampleapp"


def test_invalid_json_reports_line_and_column(verified_dir):
    target = verified_dir / "kt-manifest.sampleapp.json"
    target.write_text('{\n  "appId": \n}', encoding="utf-8")
    message = problems_of(target)[0]
    assert "not valid JSON" in message and "line 3" in message


def test_all_schema_problems_are_reported_together(good):
    def break_two_things(doc):
        doc["appId"] = "Bad App"
        doc["steps"][3].pop("fallbackMessage")

    edit(good, break_two_things)
    problems = problems_of(good)
    assert any(p.startswith("appId:") for p in problems)
    assert any(p.startswith("steps.3:") and "fallbackMessage" in p for p in problems)


def test_code_field_is_rejected(good):
    edit(good, lambda d: d["steps"][3].update(script="alert(1)"))
    assert any("script" in p for p in problems_of(good))


def test_file_name_must_match_app_id(verified_dir):
    target = verified_dir / "kt-manifest.other.json"
    shutil.copy(EXAMPLE, target)
    assert any("kt-manifest.sampleapp.json" in p for p in problems_of(target))


def test_duplicate_step_ids_rejected(good):
    edit(good, lambda d: d["steps"][1].update(id="step-01"))
    assert "duplicate step id: step-01" in problems_of(good)


def test_missing_schema_gives_clear_error(good, tmp_path):
    problems = problems_of(good, schema_path=tmp_path / "nope.json")
    assert "schema file" in problems[0]


def test_bom_encoded_file_is_accepted(verified_dir):
    target = verified_dir / "kt-manifest.sampleapp.json"
    target.write_bytes(b"\xef\xbb\xbf" + EXAMPLE.read_bytes())
    assert load_manifest(target).app_id == "sampleapp"


def test_loader_never_executes_anything(good, monkeypatch):
    import subprocess

    def boom(*args, **kwargs):
        raise AssertionError("loading must not run subprocesses")

    monkeypatch.setattr(subprocess, "run", boom)
    monkeypatch.setattr(subprocess, "Popen", boom)
    load_manifest(good)


# --- command line ---------------------------------------------------------------------------------

def test_cli_validate_ok(good, capsys):
    assert entry.main(["validate", str(good)]) == 0
    assert "Manifest OK: sampleapp v0.1.0, 5 step(s)." in capsys.readouterr().out


def test_cli_validate_fails_with_message(good, capsys):
    edit(good, lambda d: d.update(appId="Bad App"))
    assert entry.main(["validate", str(good)]) == 1
    assert "appId" in capsys.readouterr().err


def test_cli_validate_refuses_unverified_unless_allowed(tmp_path, capsys):
    target = tmp_path / "kt-manifest.sampleapp.json"
    shutil.copy(EXAMPLE, target)
    assert entry.main(["validate", str(target)]) == 1
    assert "verified/" in capsys.readouterr().err
    assert entry.main(["validate", str(target), "--allow-unverified"]) == 0


def test_cli_validate_needs_no_browser(good, monkeypatch, capsys):
    from aqs_runner.core import preflight

    monkeypatch.setattr(preflight, "find_browser", lambda: None)
    assert entry.main(["validate", str(good)]) == 0


def test_module_exposes_models():
    assert manifest_module.Manifest and manifest_module.Step
````

#### FILE: `runner/tests/test_preflight.py`
````python
import pytest

from aqs_runner import __main__ as entry
from aqs_runner.core import preflight
from aqs_runner.core.preflight import PreflightError, ensure_ready, run_preflight


def browser_ok() -> str:
    return "browser.exe"


def test_ready_machine_has_no_problems():
    assert run_preflight(browser_finder=browser_ok) == []


def test_old_python_is_reported():
    problems = run_preflight(python_version=(3, 11), browser_finder=browser_ok)
    assert [p.check for p in problems] == ["Python"]
    assert "3.11" in problems[0].detail and "3.12" in problems[0].detail


def test_newer_python_is_accepted():
    assert run_preflight(python_version=(3, 14), browser_finder=browser_ok) == []


def test_missing_package_is_reported():
    problems = run_preflight(packages=["definitely-not-a-real-package-xyz"], browser_finder=browser_ok)
    assert [p.check for p in problems] == ["Package definitely-not-a-real-package-xyz"]


def test_missing_browser_is_reported():
    problems = run_preflight(browser_finder=lambda: None)
    assert [p.check for p in problems] == ["Browser"]


def test_all_problems_listed_together():
    problems = run_preflight(python_version=(3, 11), packages=["nope-xyz"], browser_finder=lambda: None)
    assert len(problems) == 3


def test_ensure_ready_raises_with_fix_hint():
    with pytest.raises(PreflightError) as info:
        ensure_ready(browser_finder=lambda: None)
    message = str(info.value)
    assert "Nothing was started" in message
    assert preflight.FIX_HINT in message


def test_ensure_ready_passes_quietly():
    ensure_ready(browser_finder=browser_ok)


def test_preflight_never_installs(monkeypatch):
    """The check must not shell out or touch pip."""
    import subprocess

    def boom(*args, **kwargs):
        raise AssertionError("preflight must not run subprocesses")

    monkeypatch.setattr(subprocess, "run", boom)
    monkeypatch.setattr(subprocess, "Popen", boom)
    run_preflight(packages=["nope-xyz"], browser_finder=lambda: None)


def test_main_returns_1_and_prints_to_stderr_when_not_ready(monkeypatch, capsys):
    monkeypatch.setattr(preflight, "find_browser", lambda: None)
    assert entry.main([]) == 1
    captured = capsys.readouterr()
    assert "Runner preflight failed" in captured.err
    assert captured.out == ""


def test_main_returns_0_when_ready(monkeypatch, capsys):
    monkeypatch.setattr(preflight, "find_browser", browser_ok)
    assert entry.main([]) == 0
    assert "Preflight OK" in capsys.readouterr().out
````

#### FILE: `runner/tests/test_providers.py`
````python
import pytest

from aqs_runner.core.events import EventLog
from aqs_runner.core.ports import SecretError
from aqs_runner.providers.narration.file import FileNarrationProvider
from aqs_runner.providers.secrets.env import EnvSecretsProvider, variable_name


def test_secret_reference_maps_to_an_environment_variable_name():
    assert variable_name("training-password") == "AQS_SECRET_TRAINING_PASSWORD"


def test_secret_is_read_from_the_environment(monkeypatch):
    monkeypatch.setenv("AQS_SECRET_TRAINING_PASSWORD", "value-for-test")
    assert EnvSecretsProvider().get("training-password") == "value-for-test"


def test_missing_secret_error_names_the_variable_but_no_value(monkeypatch):
    monkeypatch.delenv("AQS_SECRET_TRAINING_PASSWORD", raising=False)
    with pytest.raises(SecretError) as info:
        EnvSecretsProvider().get("training-password")
    assert "AQS_SECRET_TRAINING_PASSWORD" in str(info.value)
    assert info.value.ref == "training-password"


def test_empty_secret_counts_as_missing(monkeypatch):
    monkeypatch.setenv("AQS_SECRET_X", "")
    with pytest.raises(SecretError):
        EnvSecretsProvider().get("x")


@pytest.mark.parametrize("ref", ["has space", "../x", "a;b", "", "x" * 101])
def test_invalid_secret_references_are_refused(ref):
    with pytest.raises(SecretError):
        EnvSecretsProvider().get(ref)


def test_narration_is_read_from_the_app_folder(tmp_path):
    (tmp_path / "myapp").mkdir()
    (tmp_path / "myapp" / "step-01.md").write_text("  Hello there.\n", encoding="utf-8")
    assert FileNarrationProvider(tmp_path).get("myapp", "step-01") == "Hello there."


def test_missing_or_empty_narration_is_none(tmp_path):
    (tmp_path / "myapp").mkdir()
    (tmp_path / "myapp" / "step-02.md").write_text("\n", encoding="utf-8")
    provider = FileNarrationProvider(tmp_path)
    assert provider.get("myapp", "step-01") is None
    assert provider.get("myapp", "step-02") is None
    assert provider.get("otherapp", "step-01") is None


@pytest.mark.parametrize("app_id, step_id", [("..", "step-01"), ("myapp", "../secret"), ("MyApp", "step-01"),
                                              ("myapp", "step-1"), ("my/app", "step-01")])
def test_narration_ids_cannot_escape_the_folder(tmp_path, app_id, step_id):
    (tmp_path.parent / "secret.md").write_text("do not read", encoding="utf-8")
    assert FileNarrationProvider(tmp_path).get(app_id, step_id) is None


def test_events_carry_correlation_id_and_timestamp(tmp_path):
    log = EventLog("abc-123", tmp_path / "events.jsonl")
    log.emit("tour.started", appId="x")
    log.emit("step.completed", stepId="step-01")
    lines = (tmp_path / "events.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert all('"correlationId": "abc-123"' in line and '"timestamp"' in line for line in lines)
    assert [e["event"] for e in log.events] == ["tour.started", "step.completed"]


def test_events_generate_a_correlation_id_when_none_is_given():
    assert len(EventLog().correlation_id) == 36
````

#### FILE: `runner/tests/test_tour.py`
````python
"""Whole-tour tests. They drive a real headless browser against the built-in demo site."""

import json
from pathlib import Path

import pytest
from selenium.webdriver.support.ui import Select

from aqs_runner import __main__ as entry
from aqs_runner.core import preflight
from aqs_runner.core.browser import create_driver
from aqs_runner.core.demo_site import start_demo_site
from aqs_runner.core.events import EventLog
from aqs_runner.core.manifest import Manifest, load_manifest
from aqs_runner.core.tour import COMPLETED, COMPLETED_WITH_FALLBACK, FAILED, run_tour
from aqs_runner.providers.secrets.env import EnvSecretsProvider

pytestmark = pytest.mark.browser

DEMO = Path(__file__).resolve().parents[1] / "demo" / "verified" / "manifests" / "kt-manifest.demoapp.json"
SECRET_VALUE = "S3cr3t-VALUE-for-test"


class DictNarration:
    def __init__(self, texts=None):
        self.texts = texts or {}

    def get(self, app_id, step_id):
        return self.texts.get(step_id)


@pytest.fixture(scope="module")
def browser_name():
    found = preflight.find_browsers()
    if not found:
        pytest.skip("no browser installed on this machine")
    return "chrome" if "chrome" in found else next(iter(found))


@pytest.fixture(scope="module")
def site():
    base_url, stop = start_demo_site()
    yield base_url
    stop()


@pytest.fixture(scope="module")
def driver(browser_name):
    # One browser for the whole module (faster). Every test starts with a navigate step, so the
    # page state of an earlier test never leaks into the next one.
    d = create_driver(browser_name, headless=True)
    yield d
    d.quit()


@pytest.fixture(autouse=True)
def secret(monkeypatch):
    monkeypatch.setenv("AQS_SECRET_TRAINING_PASSWORD", SECRET_VALUE)


def manifest_of(*steps) -> Manifest:
    return Manifest.model_validate({
        "schemaVersion": "1.0", "appId": "testapp", "manifestVersion": "1.0.0", "title": "t",
        "steps": [{"id": f"step-{i:02d}", **step} for i, step in enumerate(steps, start=1)]})


def target(primary, *fallbacks):
    return {"primary": {"by": primary[0], "value": primary[1]},
            "fallback": [{"by": b, "value": v} for b, v in fallbacks]}


def go(manifest, driver, site, narration=None, events=None, said=None):
    events = events or EventLog()
    results = run_tour(manifest, driver, base_url=site, secrets=EnvSecretsProvider(),
                       narration=narration or DictNarration(), events=events, say=(said.append if said is not None else print))
    return results, events


NAVIGATE = {"action": "navigate", "path": "/login"}


def test_demo_tour_runs_end_to_end_with_one_fallback(driver, site):
    results, events = go(load_manifest(DEMO), driver, site)
    assert [r.status for r in results] == [COMPLETED, COMPLETED, COMPLETED_WITH_FALLBACK,
                                           COMPLETED, COMPLETED, COMPLETED]
    assert driver.title == "AQS demo - dashboard"
    names = [e["event"] for e in events.events]
    assert names[0] == "tour.started" and names[-1] == "tour.completed"
    assert names.count("step.selector_fallback") == 1
    assert events.events[-1]["failed"] == 0 and events.events[-1]["completedWithFallback"] == 1


def test_all_events_share_one_correlation_id(driver, site):
    _, events = go(load_manifest(DEMO), driver, site, events=EventLog("corr-42"))
    assert {e["correlationId"] for e in events.events} == {"corr-42"}


def test_secret_is_typed_but_never_logged_or_printed(driver, site, capsys):
    said: list[str] = []
    manifest = manifest_of(NAVIGATE, {"action": "type", "target": target(("id", "password")),
                                      "input": {"secretRef": "training-password"}, "fallbackMessage": "m"})
    results, events = go(manifest, driver, site, said=said)
    assert results[-1].status == COMPLETED
    assert driver.find_element("id", "password").get_attribute("value") == SECRET_VALUE
    everything = json.dumps(events.events) + "\n".join(said) + capsys.readouterr().out + capsys.readouterr().err
    assert SECRET_VALUE not in everything


def test_missing_secret_fails_that_step_and_the_tour_continues(driver, site, monkeypatch):
    monkeypatch.delenv("AQS_SECRET_TRAINING_PASSWORD")
    manifest = manifest_of(
        NAVIGATE,
        {"action": "type", "target": target(("id", "password")), "input": {"secretRef": "training-password"},
         "fallbackMessage": "Type your password."},
        {"action": "highlight", "target": target(("id", "username")), "fallbackMessage": "m"})
    said: list[str] = []
    results, _ = go(manifest, driver, site, said=said)
    assert [r.status for r in results] == [COMPLETED, FAILED, COMPLETED]
    assert "training-password" in results[1].detail and "AQS_SECRET" not in results[1].detail
    assert "[step-02] Type your password." in said


def test_missing_element_narrates_the_fallback_message_and_the_tour_goes_on(driver, site):
    said: list[str] = []
    manifest = manifest_of(
        NAVIGATE,
        {"action": "click", "target": target(("id", "nope"), ("css", ".also-nope")),
         "fallbackMessage": "Look for the Help link.", "timeoutSeconds": 1},
        {"action": "highlight", "target": target(("id", "username")), "fallbackMessage": "m"})
    results, events = go(manifest, driver, site, said=said)
    assert [r.status for r in results] == [COMPLETED, FAILED, COMPLETED]
    assert "[step-02] Look for the Help link." in said
    failure = next(e for e in events.events if e["event"] == "step.failed")
    assert failure["stepId"] == "step-02" and "not found" in failure["reason"]
    assert events.events[-1]["failed"] == 1


def test_assert_visible_on_a_missing_element_is_a_failed_step_not_a_crash(driver, site):
    manifest = manifest_of(NAVIGATE, {"action": "assert_visible", "target": target(("css", "h1.dashboard-title")),
                                      "fallbackMessage": "Not signed in yet.", "timeoutSeconds": 1})
    results, _ = go(manifest, driver, site)
    assert results[-1].status == FAILED


def test_navigate_to_unsafe_path_is_a_failed_step(driver, site):
    manifest = Manifest.model_construct(  # bypasses the schema on purpose: the tour must still refuse
        schema_version="1.0", app_id="testapp", manifest_version="1.0.0", title="t", description="",
        steps=manifest_of({"action": "navigate", "path": "//evil.example.invalid/x"}).steps)
    results, _ = go(manifest, driver, site)
    assert results[0].status == FAILED


def test_narration_shows_in_the_banner_and_is_printed(driver, site):
    said: list[str] = []
    manifest = manifest_of(NAVIGATE, {"action": "highlight", "target": target(("id", "username")), "fallbackMessage": "m"})
    narration = DictNarration({"step-02": "This is the username box."})
    go(manifest, driver, site, narration=narration, said=said)
    assert driver.find_element("id", "aqs-narration").text == "This is the username box."
    assert "[step-02] This is the username box." in said


def test_highlight_is_an_overlay_and_the_apps_own_element_is_untouched(driver, site):
    manifest = manifest_of(NAVIGATE, {"action": "highlight", "target": target(("id", "username")), "fallbackMessage": "m"})
    go(manifest, driver, site, narration=DictNarration({"step-02": "Look here."}))
    # the tour clears the highlight at the end; run one more highlight without the cleanup to inspect it
    from aqs_runner.core import overlay
    username = driver.find_element("id", "username")
    overlay.highlight(driver, username)
    box = driver.find_element("id", "aqs-highlight")
    assert box.is_displayed()
    assert username.get_attribute("style") in (None, "")  # the app's element was not edited
    assert username.get_attribute("outerHTML") == '<input id="username" name="username" type="text">'


def test_select_chooses_the_option_by_visible_text(driver, site):
    manifest = manifest_of(NAVIGATE, {"action": "select", "target": target(("id", "role")),
                                      "option": "Admin", "fallbackMessage": "m"})
    results, _ = go(manifest, driver, site)
    assert results[-1].status == COMPLETED
    assert Select(driver.find_element("id", "role")).first_selected_option.text == "Admin"


def test_wait_for_and_click_move_the_app_forward(driver, site):
    manifest = manifest_of(NAVIGATE, {"action": "wait_for", "target": target(("css", "button[type='submit']")),
                                      "fallbackMessage": "m"},
                           {"action": "click", "target": target(("css", "button[type='submit']")), "fallbackMessage": "m"},
                           {"action": "assert_visible", "target": target(("css", "h1.dashboard-title")),
                            "fallbackMessage": "m", "timeoutSeconds": 5})
    results, _ = go(manifest, driver, site)
    assert [r.status for r in results] == [COMPLETED] * 4


# --- command line ---------------------------------------------------------------------------------

def test_run_command_end_to_end(browser_name, capsys, tmp_path):
    events_file = tmp_path / "events.jsonl"
    code = entry.main(["run", str(DEMO), "--demo", "--browser", browser_name, "--headless", "--pace", "0",
                       "--seconds", "0", "--events-file", str(events_file), "--correlation-id", "cli-1"])
    out = capsys.readouterr().out
    assert code == 0
    assert "Tour finished: 6 of 6 step(s) completed, 0 failed." in out
    assert "Correlation ID: cli-1" in out
    assert "[step-01] Welcome!" in out  # narration came from the demo narration folder
    assert SECRET_VALUE not in out
    lines = [json.loads(line) for line in events_file.read_text(encoding="utf-8").splitlines()]
    assert {line["correlationId"] for line in lines} == {"cli-1"}


def test_run_command_exits_1_when_a_step_fails(browser_name, capsys, monkeypatch):
    monkeypatch.delenv("AQS_SECRET_TRAINING_PASSWORD")
    code = entry.main(["run", str(DEMO), "--demo", "--browser", browser_name, "--headless", "--pace", "0",
                       "--seconds", "0"])
    out = capsys.readouterr().out
    assert code == 1
    assert "step-04 type: failed" in out and "5 of 6 step(s) completed, 1 failed" in out


def test_run_command_refuses_unverified_manifests(tmp_path, capsys):
    unverified = tmp_path / "kt-manifest.demoapp.json"
    unverified.write_text(DEMO.read_text(encoding="utf-8"), encoding="utf-8")
    code = entry.main(["run", str(unverified), "--demo", "--headless"])
    assert code == 1
    assert "verified/" in capsys.readouterr().err


def test_run_command_has_no_override_for_the_verified_rule(capsys):
    with pytest.raises(SystemExit) as info:
        entry.main(["run", str(DEMO), "--demo", "--allow-unverified"])
    assert info.value.code == 2
````
