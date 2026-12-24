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
