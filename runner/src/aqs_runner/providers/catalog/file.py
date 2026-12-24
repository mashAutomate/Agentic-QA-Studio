"""Catalog from a JSON file shaped like contracts/schemas/catalog.schema.json.

For local use, tests and Plan B-style setups. The file is checked against the schema when it is
loaded; unique app ids are checked here because a schema cannot express that.
"""

from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from aqs_runner.core.catalog import CATALOG_SCHEMA_FILENAME, CatalogEntry, CatalogError
from aqs_runner.core.contracts import find_contract_schema


class FileCatalogProvider:
    def __init__(self, path: str | Path, *, schema_path: str | Path | None = None) -> None:
        self.path = Path(path)
        self._entries = self._load(Path(schema_path) if schema_path is not None else find_contract_schema(CATALOG_SCHEMA_FILENAME))

    def _load(self, schema_file: Path | None) -> dict[str, CatalogEntry]:
        if not self.path.is_file():
            raise CatalogError(["file not found"], self.path)
        if schema_file is None or not schema_file.is_file():
            raise CatalogError([f"schema file {CATALOG_SCHEMA_FILENAME} not found (looked for contracts/schemas/)"], self.path)
        try:
            document = json.loads(self.path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as exc:
            raise CatalogError([f"not valid JSON: {exc.msg} (line {exc.lineno}, column {exc.colno})"], self.path) from exc

        validator = Draft202012Validator(json.loads(schema_file.read_text(encoding="utf-8-sig")))
        problems = [
            f"{'.'.join(str(p) for p in error.absolute_path) or '(root)'}: {error.message}"
            for error in sorted(validator.iter_errors(document), key=lambda e: [str(p) for p in e.absolute_path])
        ]
        if problems:
            raise CatalogError(problems, self.path)

        entries: dict[str, CatalogEntry] = {}
        for app in document["apps"]:
            if app["appId"] in entries:
                problems.append(f"duplicate appId: {app['appId']}")
            entries[app["appId"]] = CatalogEntry.model_validate(app)
        if problems:
            raise CatalogError(problems, self.path)
        return entries

    def get(self, app_id: str) -> CatalogEntry:
        try:
            return self._entries[app_id]
        except KeyError:
            raise CatalogError([f"app '{app_id}' is not in the catalog"], self.path) from None
