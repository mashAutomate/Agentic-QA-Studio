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
