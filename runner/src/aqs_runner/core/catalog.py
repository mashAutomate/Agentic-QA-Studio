"""What the runner knows about an app from the catalog, and the rules for touring it.

The catalog holds only: app id, name, base URL, owner, status and the current manifest version.
Manifests and narration come from Git. A tour is allowed only if the app is 'active' and the
manifest being run is the version the catalog names.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from aqs_runner.core.manifest import Manifest

CATALOG_SCHEMA_FILENAME = "catalog.schema.json"


class CatalogError(Exception):
    """The catalog cannot be used for this tour. `problems` lists everything found."""

    def __init__(self, problems: list[str], source: object | None = None) -> None:
        self.problems = problems
        head = f"Catalog problem ({source})" if source else "Catalog problem"
        super().__init__("\n".join([head + ":"] + [f"  - {p}" for p in problems]))


class CatalogEntry(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, frozen=True, extra="forbid")

    app_id: str
    name: str
    base_url: str
    owner: str
    status: Literal["draft", "active", "retired"]
    manifest_version: str


def check_runnable(entry: CatalogEntry, manifest: Manifest) -> None:
    """Raise CatalogError unless this manifest may be toured against this catalog entry."""
    problems = []
    if entry.status != "active":
        problems.append(f"app '{entry.app_id}' has status '{entry.status}'; only 'active' apps can be toured")
    if entry.manifest_version != manifest.manifest_version:
        problems.append(
            f"the catalog lists manifest version {entry.manifest_version} for '{entry.app_id}', "
            f"but this manifest is version {manifest.manifest_version}")
    if problems:
        raise CatalogError(problems)
