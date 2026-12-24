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
