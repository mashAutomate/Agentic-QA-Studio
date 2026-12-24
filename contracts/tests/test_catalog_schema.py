import copy
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

SCHEMAS = Path(__file__).resolve().parents[1] / "schemas"
SCHEMA = json.loads((SCHEMAS / "catalog.schema.json").read_text(encoding="utf-8"))
VALID = json.loads((SCHEMAS / "examples" / "catalog.example.json").read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(SCHEMA)


def errors(doc: dict) -> list[str]:
    return [e.message for e in VALIDATOR.iter_errors(doc)]


def mutated(change) -> dict:
    doc = copy.deepcopy(VALID)
    change(doc)
    return doc


def test_schema_itself_is_valid():
    Draft202012Validator.check_schema(SCHEMA)


def test_example_catalog_is_valid():
    assert errors(VALID) == []


def test_empty_catalog_is_valid():
    assert errors({"schemaVersion": "1.0", "apps": []}) == []


REJECTED = {
    "missing apps": lambda d: d.pop("apps"),
    "wrong schemaVersion": lambda d: d.update(schemaVersion="2.0"),
    "unknown top-level field": lambda d: d.update(extra=1),
    "missing appId": lambda d: d["apps"][0].pop("appId"),
    "appId with uppercase": lambda d: d["apps"][0].update(appId="SampleApp"),
    "appId with space": lambda d: d["apps"][0].update(appId="sample app"),
    "missing owner": lambda d: d["apps"][0].pop("owner"),
    "missing status": lambda d: d["apps"][0].pop("status"),
    "unknown status": lambda d: d["apps"][0].update(status="maybe"),
    "bad manifestVersion": lambda d: d["apps"][0].update(manifestVersion="1.0"),
    "baseUrl without scheme": lambda d: d["apps"][0].update(baseUrl="sampleapp.invalid"),
    "baseUrl with a path": lambda d: d["apps"][0].update(baseUrl="http://sampleapp.invalid/app"),
    "baseUrl with a query": lambda d: d["apps"][0].update(baseUrl="http://sampleapp.invalid?x=1"),
    "baseUrl with credentials": lambda d: d["apps"][0].update(baseUrl="http://user:pass@sampleapp.invalid"),
    "baseUrl with a wrong scheme": lambda d: d["apps"][0].update(baseUrl="ftp://sampleapp.invalid"),
    "unknown field on an app (no secrets here)": lambda d: d["apps"][0].update(password="x"),
}


@pytest.mark.parametrize("name", REJECTED)
def test_invalid_catalog_is_rejected(name):
    assert errors(mutated(REJECTED[name])) != [], f"schema wrongly accepted: {name}"
