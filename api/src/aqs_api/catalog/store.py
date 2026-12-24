"""Where the API reads the catalog from. For now: a JSON file shaped like catalog.schema.json.

The file is checked against the shared contract when it is loaded; unique app ids are checked
here because a schema cannot express that. Read-only: nothing in the API writes the catalog.
"""

from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from aqs_api.catalog.models import CatalogApp
from aqs_api.contracts import find_contract_schema

SCHEMA_FILENAME = "catalog.schema.json"


class CatalogStoreError(Exception):
    """The catalog source cannot be used. `problems` lists everything found."""

    def __init__(self, problems: list[str], source: object | None = None) -> None:
        self.problems = problems
        head = f"Catalog problem ({source})" if source else "Catalog problem"
        super().__init__("\n".join([head + ":"] + [f"  - {p}" for p in problems]))


class FileCatalogStore:
    def __init__(self, path: str | Path, *, schema_path: str | Path | None = None) -> None:
        self.path = Path(path)
        schema_file = Path(schema_path) if schema_path is not None else find_contract_schema(SCHEMA_FILENAME)
        self._apps = self._load(schema_file)

    def _load(self, schema_file: Path | None) -> dict[str, CatalogApp]:
        if not self.path.is_file():
            raise CatalogStoreError(["file not found"], self.path)
        if schema_file is None or not schema_file.is_file():
            raise CatalogStoreError([f"schema file {SCHEMA_FILENAME} not found (looked for contracts/schemas/)"], self.path)
        try:
            document = json.loads(self.path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as exc:
            raise CatalogStoreError([f"not valid JSON: {exc.msg} (line {exc.lineno}, column {exc.colno})"], self.path) from exc

        validator = Draft202012Validator(json.loads(schema_file.read_text(encoding="utf-8-sig")))
        problems = [
            f"{'.'.join(str(p) for p in error.absolute_path) or '(root)'}: {error.message}"
            for error in sorted(validator.iter_errors(document), key=lambda e: [str(p) for p in e.absolute_path])
        ]
        if problems:
            raise CatalogStoreError(problems, self.path)

        apps: dict[str, CatalogApp] = {}
        for item in document["apps"]:
            if item["appId"] in apps:
                problems.append(f"duplicate appId: {item['appId']}")
            apps[item["appId"]] = CatalogApp.model_validate(item)
        if problems:
            raise CatalogStoreError(problems, self.path)
        return apps

    def list(self, status: str | None = None) -> list[CatalogApp]:
        return [app for app in self._apps.values() if status is None or app.status == status]

    def get(self, app_id: str) -> CatalogApp | None:
        return self._apps.get(app_id)
