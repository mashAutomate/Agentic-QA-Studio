import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aqs_api.auth import API_KEY_HEADER, ApiKeyAuth
from aqs_api.catalog.store import CatalogStoreError, FileCatalogStore
from aqs_api.main import CORRELATION_HEADER, create_app

EXAMPLE = Path(__file__).resolve().parents[2] / "contracts" / "schemas" / "examples" / "catalog.example.json"

KEY = "test-key-" + "a" * 40  # made up for tests
AUTH = ApiKeyAuth({"tester": KEY})
HEADERS = {API_KEY_HEADER: KEY}


def app_entry(**overrides) -> dict:
    base = {"appId": "demoapp", "name": "Demo app", "baseUrl": "http://127.0.0.1:8765", "owner": "Demo team",
            "status": "active", "manifestVersion": "0.1.0"}
    return {**base, **overrides}


def write_catalog(path: Path, *apps) -> Path:
    path.write_text(json.dumps({"schemaVersion": "1.0", "apps": list(apps)}), encoding="utf-8")
    return path


@pytest.fixture
def client() -> TestClient:
    """A client that already sends a valid key. Authentication itself is tested in test_auth.py."""
    return TestClient(create_app(FileCatalogStore(EXAMPLE), auth=AUTH), headers=HEADERS)


def test_list_returns_every_app_with_camel_case_fields(client):
    response = client.get("/catalog/apps")
    assert response.status_code == 200
    apps = response.json()
    assert [a["appId"] for a in apps] == ["sampleapp", "draftapp"]
    assert set(apps[0]) == {"appId", "name", "baseUrl", "owner", "status", "manifestVersion"}


def test_list_can_be_filtered_by_status(client):
    assert [a["appId"] for a in client.get("/catalog/apps", params={"status": "active"}).json()] == ["sampleapp"]
    assert [a["appId"] for a in client.get("/catalog/apps", params={"status": "draft"}).json()] == ["draftapp"]
    assert client.get("/catalog/apps", params={"status": "retired"}).json() == []


def test_list_rejects_an_unknown_status(client):
    assert client.get("/catalog/apps", params={"status": "maybe"}).status_code == 422


def test_get_one_app(client):
    response = client.get("/catalog/apps/sampleapp")
    assert response.status_code == 200
    assert response.json() == {"appId": "sampleapp", "name": "Sample app", "baseUrl": "http://sampleapp.invalid",
                               "owner": "Sample QA team", "status": "active", "manifestVersion": "0.1.0"}


def test_unknown_app_is_404_with_a_clear_message(client):
    response = client.get("/catalog/apps/nope")
    assert response.status_code == 404
    assert response.json()["detail"] == "app 'nope' is not in the catalog"


@pytest.mark.parametrize("bad_id", ["Bad", "has space", "-lead", "x" * 65])
def test_malformed_app_ids_are_rejected(client, bad_id):
    assert client.get(f"/catalog/apps/{bad_id}").status_code in (404, 422)


def test_catalog_is_read_only(client):
    assert client.post("/catalog/apps", json=app_entry()).status_code == 405
    assert client.put("/catalog/apps/sampleapp", json=app_entry()).status_code == 405
    assert client.delete("/catalog/apps/sampleapp").status_code == 405


def test_without_a_catalog_the_endpoints_say_so_but_health_still_works(monkeypatch):
    monkeypatch.delenv("AQS_CATALOG_FILE", raising=False)
    bare = TestClient(create_app(auth=AUTH), headers=HEADERS)
    assert bare.get("/health").status_code == 200
    response = bare.get("/catalog/apps")
    assert response.status_code == 503 and "AQS_CATALOG_FILE" in response.json()["detail"]


@pytest.mark.parametrize("path", ["/catalog/apps", "/catalog/apps/sampleapp", "/catalog/apps/nope"])
def test_every_catalog_response_carries_a_correlation_id(client, path):
    assert CORRELATION_HEADER in client.get(path).headers
    assert client.get(path, headers={CORRELATION_HEADER: "abc-1"}).headers[CORRELATION_HEADER] == "abc-1"


def test_catalog_is_loaded_at_startup_from_the_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("AQS_API_KEYS", f"tester:{KEY}")
    monkeypatch.setenv("AQS_CATALOG_FILE", str(write_catalog(tmp_path / "c.json", app_entry())))
    with TestClient(create_app(), headers=HEADERS) as started:
        assert [a["appId"] for a in started.get("/catalog/apps").json()] == ["demoapp"]


def test_a_broken_catalog_file_stops_the_server_at_startup(monkeypatch, tmp_path):
    monkeypatch.setenv("AQS_API_KEYS", f"tester:{KEY}")
    monkeypatch.setenv("AQS_CATALOG_FILE", str(write_catalog(tmp_path / "c.json", app_entry(baseUrl="nope"))))
    with pytest.raises(CatalogStoreError), TestClient(create_app()):
        pass


# --- the store itself ---------------------------------------------------------------------------------

def test_store_rejects_missing_file(tmp_path):
    with pytest.raises(CatalogStoreError, match="file not found"):
        FileCatalogStore(tmp_path / "none.json")


def test_store_rejects_bad_json(tmp_path):
    bad = tmp_path / "c.json"
    bad.write_text("{", encoding="utf-8")
    with pytest.raises(CatalogStoreError, match="not valid JSON"):
        FileCatalogStore(bad)


def test_store_lists_all_schema_problems_together(tmp_path):
    path = write_catalog(tmp_path / "c.json", app_entry(baseUrl="http://x.invalid/path"), app_entry(appId="Bad Id", status="maybe"))
    with pytest.raises(CatalogStoreError) as info:
        FileCatalogStore(path)
    problems = info.value.problems
    assert any(p.startswith("apps.0.baseUrl") for p in problems)
    assert any(p.startswith("apps.1.appId") for p in problems) and any(p.startswith("apps.1.status") for p in problems)


def test_store_rejects_duplicate_app_ids(tmp_path):
    with pytest.raises(CatalogStoreError, match="duplicate appId: demoapp"):
        FileCatalogStore(write_catalog(tmp_path / "c.json", app_entry(), app_entry(name="Again")))


def test_the_catalog_file_cannot_smuggle_extra_fields(tmp_path):
    with pytest.raises(CatalogStoreError):
        FileCatalogStore(write_catalog(tmp_path / "c.json", app_entry(password="x")))
