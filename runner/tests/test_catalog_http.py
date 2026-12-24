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
