import copy
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

SCHEMAS = Path(__file__).resolve().parents[1] / "schemas"
SCHEMA = json.loads((SCHEMAS / "kt-manifest.schema.json").read_text(encoding="utf-8"))
VALID = json.loads((SCHEMAS / "examples" / "kt-manifest.sampleapp.json").read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(SCHEMA)


def errors(doc: dict) -> list[str]:
    return [e.message for e in VALIDATOR.iter_errors(doc)]


def mutated(change) -> dict:
    doc = copy.deepcopy(VALID)
    change(doc)
    return doc


def step(doc: dict, step_id: str) -> dict:
    return next(s for s in doc["steps"] if s["id"] == step_id)


def test_schema_itself_is_valid():
    Draft202012Validator.check_schema(SCHEMA)


def test_example_manifest_is_valid():
    assert errors(VALID) == []


REJECTED = {
    "missing appId": lambda d: d.pop("appId"),
    "appId with uppercase": lambda d: d.update(appId="SampleApp"),
    "appId with space": lambda d: d.update(appId="sample app"),
    "bad manifestVersion": lambda d: d.update(manifestVersion="1.0"),
    "wrong schemaVersion": lambda d: d.update(schemaVersion="2.0"),
    "no steps": lambda d: d.update(steps=[]),
    "unknown top-level field": lambda d: d.update(onLoad="alert(1)"),
    "bad step id": lambda d: step(d, "step-01").update(id="first"),
    "unknown action (exec)": lambda d: step(d, "step-01").update(action="exec"),
    "code field on a step": lambda d: step(d, "step-04").update(script="document.title='x'"),
    "navigate without path": lambda d: step(d, "step-01").pop("path"),
    "navigate to absolute URL": lambda d: step(d, "step-01").update(path="https://example.invalid/login"),
    "navigate to protocol-relative URL": lambda d: step(d, "step-01").update(path="//example.invalid/login"),
    "navigate path not starting with slash": lambda d: step(d, "step-01").update(path="login"),
    "click without target": lambda d: step(d, "step-04").pop("target"),
    "click without fallback selectors": lambda d: step(d, "step-04")["target"].update(fallback=[]),
    "click without fallbackMessage": lambda d: step(d, "step-04").pop("fallbackMessage"),
    "unknown selector type": lambda d: step(d, "step-04")["target"]["primary"].update(by="js"),
    "type without input": lambda d: step(d, "step-03").pop("input"),
    "type with literal password field": lambda d: step(d, "step-03")["input"].update(password="hunter2"),
    "type with both text and secretRef": lambda d: step(d, "step-03")["input"].update(text="abc"),
    "secretRef with spaces": lambda d: step(d, "step-03").update(input={"secretRef": "my secret"}),
    "timeout too large": lambda d: step(d, "step-04").update(timeoutSeconds=500),
    "timeout zero": lambda d: step(d, "step-04").update(timeoutSeconds=0),
}


@pytest.mark.parametrize("name", REJECTED)
def test_invalid_manifest_is_rejected(name):
    assert errors(mutated(REJECTED[name])) != [], f"schema wrongly accepted: {name}"


def test_select_requires_option():
    doc = mutated(lambda d: step(d, "step-04").update(action="select"))
    assert errors(doc) != []
    doc = mutated(lambda d: step(d, "step-04").update(action="select", option="Admin"))
    assert errors(doc) == []


def test_step_with_only_navigate_needs_no_target():
    doc = mutated(lambda d: d.update(steps=[{"id": "step-01", "action": "navigate", "path": "/"}]))
    assert errors(doc) == []
