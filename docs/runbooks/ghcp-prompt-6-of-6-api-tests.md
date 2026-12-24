# Task (6 of 6): API tests - Agentic-QA-Studio repository

## Instructions for you (GitHub Copilot)
- Create each file below in the `Agentic-QA-Studio` folder (repo root), at exactly the path shown. Create missing folders.
- If a file already exists, replace its whole content with the block shown.
- Copy contents EXACTLY, character for character. Do not reformat, rename, improve, add or remove anything.
- A block shown empty means: create an empty file.
- Do NOT run any commands, install anything, create a virtual environment, or commit. I will do that myself.
- When done, list every file you created or replaced and anything you could not do.

## Part 1: create or replace these 3 files

#### FILE: `api/tests/test_auth.py`
````python
import logging
from pathlib import Path

import pytest
from fastapi import Depends, Request
from fastapi.testclient import TestClient

from aqs_api.auth import API_KEY_HEADER, ApiKeyAuth, AuthConfigError, require_api_key
from aqs_api.catalog.store import FileCatalogStore
from aqs_api.main import CORRELATION_HEADER, create_app

EXAMPLE = Path(__file__).resolve().parents[2] / "contracts" / "schemas" / "examples" / "catalog.example.json"

RUNNER_KEY = "runner-key-" + "r" * 40  # made up for tests
FLOW_KEY = "flow-key-" + "f" * 40


@pytest.fixture
def app():
    return create_app(FileCatalogStore(EXAMPLE), auth=ApiKeyAuth({"runner": RUNNER_KEY, "flow": FLOW_KEY}))


@pytest.fixture
def client(app) -> TestClient:
    return TestClient(app)


PROTECTED = ["/catalog/apps", "/catalog/apps/sampleapp", "/catalog/apps/nope"]


# --- who is let in -----------------------------------------------------------------------------------

@pytest.mark.parametrize("path", PROTECTED)
def test_no_key_is_401(client, path):
    response = client.get(path)
    assert response.status_code == 401
    assert response.json()["detail"] == "missing API key"
    assert response.headers["WWW-Authenticate"] == "ApiKey"


@pytest.mark.parametrize("path", PROTECTED)
def test_wrong_key_is_401(client, path):
    response = client.get(path, headers={API_KEY_HEADER: "x" * 40})
    assert response.status_code == 401
    assert response.json()["detail"] == "invalid API key"


@pytest.mark.parametrize("key", [RUNNER_KEY, FLOW_KEY])
def test_each_client_can_use_its_own_key(client, key):
    assert client.get("/catalog/apps", headers={API_KEY_HEADER: key}).status_code == 200


@pytest.mark.parametrize("variant", [RUNNER_KEY[:-1], RUNNER_KEY + "x", RUNNER_KEY.upper(), " " + RUNNER_KEY, ""])
def test_near_miss_keys_are_rejected(client, variant):
    assert client.get("/catalog/apps", headers={API_KEY_HEADER: variant}).status_code == 401


def test_key_in_the_query_string_does_not_work(client):
    assert client.get("/catalog/apps", params={"api_key": RUNNER_KEY, "key": RUNNER_KEY}).status_code == 401


def test_a_404_for_an_unknown_app_is_only_visible_with_a_valid_key(client):
    assert client.get("/catalog/apps/nope").status_code == 401  # does not reveal what exists
    assert client.get("/catalog/apps/nope", headers={API_KEY_HEADER: RUNNER_KEY}).status_code == 404


def test_health_and_documentation_stay_open(client):
    assert client.get("/health").status_code == 200
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_openapi_declares_the_key_header(client):
    scheme = client.get("/openapi.json").json()["components"]["securitySchemes"]
    assert any(s["type"] == "apiKey" and s["name"] == API_KEY_HEADER and s["in"] == "header" for s in scheme.values())


def test_401_responses_still_carry_a_correlation_id(client):
    response = client.get("/catalog/apps", headers={CORRELATION_HEADER: "trace-9"})
    assert response.status_code == 401 and response.headers[CORRELATION_HEADER] == "trace-9"


def test_client_name_is_recorded_for_the_request(app):
    seen = []

    @app.get("/whoami")
    def whoami(request: Request, client: str = Depends(require_api_key)):
        seen.append((client, request.state.client))
        return {"client": client}

    result = TestClient(app).get("/whoami", headers={API_KEY_HEADER: FLOW_KEY})
    assert result.json() == {"client": "flow"} and seen == [("flow", "flow")]


# --- fail closed -------------------------------------------------------------------------------------

def test_protected_routes_answer_503_when_no_authentication_is_configured():
    bare = TestClient(create_app(FileCatalogStore(EXAMPLE)))  # no auth, and no lifespan run
    assert bare.get("/catalog/apps", headers={API_KEY_HEADER: RUNNER_KEY}).status_code == 503
    assert bare.get("/health").status_code == 200


def test_server_refuses_to_start_without_keys(monkeypatch):
    monkeypatch.delenv("AQS_API_KEYS", raising=False)
    monkeypatch.delenv("AQS_API_AUTH", raising=False)
    with pytest.raises(AuthConfigError, match="no API keys are configured"), TestClient(create_app()):
        pass


def test_server_starts_with_valid_keys_from_the_environment(monkeypatch):
    monkeypatch.setenv("AQS_API_KEYS", f"runner:{RUNNER_KEY}")
    monkeypatch.delenv("AQS_API_AUTH", raising=False)
    monkeypatch.delenv("AQS_CATALOG_FILE", raising=False)
    with TestClient(create_app()) as started:
        assert started.get("/catalog/apps").status_code == 401
        assert started.get("/catalog/apps", headers={API_KEY_HEADER: RUNNER_KEY}).status_code == 503  # no catalog set


# --- the explicit local-development switch -------------------------------------------------------------

def test_authentication_can_be_disabled_explicitly_with_a_loud_warning(monkeypatch, caplog):
    monkeypatch.delenv("AQS_API_KEYS", raising=False)
    monkeypatch.setenv("AQS_API_AUTH", "disabled")
    monkeypatch.delenv("AQS_CATALOG_FILE", raising=False)
    with caplog.at_level(logging.WARNING, logger="aqs_api.auth"), TestClient(create_app()) as started:
        assert started.get("/catalog/apps").status_code == 503  # let through: only the missing catalog stops it
    assert "DISABLED" in caplog.text


def test_disabled_and_keys_together_is_a_conflict(monkeypatch):
    monkeypatch.setenv("AQS_API_AUTH", "disabled")
    monkeypatch.setenv("AQS_API_KEYS", f"runner:{RUNNER_KEY}")
    with pytest.raises(AuthConfigError, match="both set"):
        ApiKeyAuth.from_environment()


def test_unknown_auth_mode_is_rejected():
    with pytest.raises(AuthConfigError, match="'enabled' or 'disabled'"):
        ApiKeyAuth.from_environment({"AQS_API_AUTH": "off"})


# --- reading the key settings -------------------------------------------------------------------------

def test_keys_are_parsed_from_name_key_pairs():
    auth = ApiKeyAuth.from_text(f"runner:{RUNNER_KEY}, flow:{FLOW_KEY}")
    assert auth.client_names == ["runner", "flow"]
    assert auth.authenticate(FLOW_KEY) == "flow" and auth.authenticate(RUNNER_KEY) == "runner"
    assert auth.authenticate("nope") is None and auth.authenticate(None) is None


@pytest.mark.parametrize("raw, fragment", [
    ("runner", "not in name:key form"),
    (f"Runner:{RUNNER_KEY}", "name must be lowercase"),
    (f"run ner:{RUNNER_KEY}", "name must be lowercase"),
    ("runner:short", "key must be 32-200 characters"),
    (f"runner:{'a' * 20} {'b' * 20}", "key must be 32-200 characters"),
    (f"runner:{RUNNER_KEY},runner:{FLOW_KEY}", "used twice"),
    ("", "empty"),
])
def test_bad_key_settings_are_rejected_without_echoing_keys(raw, fragment):
    with pytest.raises(AuthConfigError) as info:
        ApiKeyAuth.from_text(raw)
    assert fragment in str(info.value)
    assert RUNNER_KEY not in str(info.value) and FLOW_KEY not in str(info.value)


def test_all_problems_are_listed_together():
    with pytest.raises(AuthConfigError) as info:
        ApiKeyAuth.from_text(f"BadName:{RUNNER_KEY},flow:short,nocolon")
    assert len(info.value.problems) == 3


# --- keys never leak -----------------------------------------------------------------------------------

def test_keys_never_appear_in_responses_or_logs(client, caplog):
    with caplog.at_level(logging.DEBUG):
        responses = [
            client.get("/catalog/apps", headers={API_KEY_HEADER: "wrong-" + RUNNER_KEY}),
            client.get("/catalog/apps"),
            client.get("/catalog/apps", headers={API_KEY_HEADER: RUNNER_KEY}),
        ]
    everything = caplog.text + "".join(r.text + str(dict(r.headers)) for r in responses)
    assert RUNNER_KEY not in everything and FLOW_KEY not in everything
    assert "rejected request" in caplog.text  # failures are logged, without the key
````

#### FILE: `api/tests/test_catalog_api.py`
````python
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
````

#### FILE: `api/tests/test_health.py`
````python
import uuid

from fastapi.testclient import TestClient

from aqs_api.main import CORRELATION_HEADER, app

client = TestClient(app)


def test_health_is_ok():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_correlation_id_is_generated_when_missing():
    cid = client.get("/health").headers[CORRELATION_HEADER]
    assert str(uuid.UUID(cid)) == cid


def test_correlation_id_is_echoed_when_supplied():
    response = client.get("/health", headers={CORRELATION_HEADER: "abc-123"})
    assert response.headers[CORRELATION_HEADER] == "abc-123"


def test_correlation_id_is_present_on_errors():
    response = client.get("/does-not-exist")
    assert response.status_code == 404
    assert CORRELATION_HEADER in response.headers


def test_each_request_gets_its_own_id():
    first = client.get("/health").headers[CORRELATION_HEADER]
    second = client.get("/health").headers[CORRELATION_HEADER]
    assert first != second
````
