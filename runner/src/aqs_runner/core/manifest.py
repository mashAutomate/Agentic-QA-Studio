"""Load and validate a kt-manifest.

The runner only consumes VERIFIED content. By default a manifest is refused unless it sits under a
`verified/` folder (and never under `ai-generated/`). Loading is pure data handling: nothing in a
manifest is ever executed.

Checks, in order: path rule, file readable, valid JSON, matches the JSON Schema in contracts/,
file name matches appId, step ids unique. All schema problems are reported together.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from jsonschema import Draft202012Validator
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from aqs_runner.core.contracts import find_contract_schema

SCHEMA_FILENAME = "kt-manifest.schema.json"


class ManifestError(Exception):
    """The manifest cannot be used. `problems` lists everything found."""

    def __init__(self, problems: list[str], path: Path | None = None) -> None:
        self.problems = problems
        self.path = path
        head = f"Cannot load manifest {path}" if path else "Cannot load manifest"
        super().__init__("\n".join([head + ":"] + [f"  - {p}" for p in problems]))


class _Model(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, frozen=True, extra="forbid")


class Selector(_Model):
    by: Literal["css", "xpath", "id", "name", "link_text"]
    value: str


class Target(_Model):
    primary: Selector
    fallback: tuple[Selector, ...]


class StepInput(_Model):
    text: str | None = None
    secret_ref: str | None = None


class Step(_Model):
    id: str
    action: Literal["navigate", "click", "type", "select", "wait_for", "assert_visible", "highlight"]
    path: str | None = None
    target: Target | None = None
    input: StepInput | None = None
    option: str | None = None
    fallback_message: str | None = None
    timeout_seconds: int | None = None


class Manifest(_Model):
    schema_version: str
    app_id: str
    manifest_version: str
    title: str
    description: str = ""
    steps: tuple[Step, ...]


def find_schema() -> Path | None:
    """Find contracts/schemas/kt-manifest.schema.json by walking up from this file."""
    return find_contract_schema(SCHEMA_FILENAME)


def _check_verified_location(path: Path) -> None:
    parts = {part.lower() for part in path.resolve().parts}
    if "ai-generated" in parts:
        raise ManifestError(["refused: manifest is under ai-generated/. The runner uses verified content only."], path)
    if "verified" not in parts:
        raise ManifestError(["refused: manifest is not under a verified/ folder. The runner uses verified content only."], path)


def _format_schema_errors(validator: Draft202012Validator, document: object) -> list[str]:
    problems = []
    for error in sorted(validator.iter_errors(document), key=lambda e: [str(p) for p in e.absolute_path]):
        where = ".".join(str(p) for p in error.absolute_path) or "(root)"
        problems.append(f"{where}: {error.message}")
    return problems


def load_manifest(
    path: str | Path,
    *,
    schema_path: str | Path | None = None,
    require_verified: bool = True,
) -> Manifest:
    """Load, validate and return a Manifest. Raises ManifestError listing every problem."""
    path = Path(path)

    if require_verified:
        _check_verified_location(path)

    if not path.is_file():
        raise ManifestError(["file not found"], path)

    schema_file = Path(schema_path) if schema_path is not None else find_schema()
    if schema_file is None or not schema_file.is_file():
        raise ManifestError([f"schema file {SCHEMA_FILENAME} not found (looked for contracts/schemas/)"], path)

    try:
        document = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise ManifestError([f"not valid JSON: {exc.msg} (line {exc.lineno}, column {exc.colno})"], path) from exc

    schema = json.loads(schema_file.read_text(encoding="utf-8-sig"))
    problems = _format_schema_errors(Draft202012Validator(schema), document)
    if problems:
        raise ManifestError(problems, path)

    problems = []
    expected_name = f"kt-manifest.{document['appId']}.json"
    if path.name != expected_name:
        problems.append(f"file name must be {expected_name} to match appId, found {path.name}")
    seen: set[str] = set()
    for step in document["steps"]:
        if step["id"] in seen:
            problems.append(f"duplicate step id: {step['id']}")
        seen.add(step["id"])
    if problems:
        raise ManifestError(problems, path)

    return Manifest.model_validate(document)
