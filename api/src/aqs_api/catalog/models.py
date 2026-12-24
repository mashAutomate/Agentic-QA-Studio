"""The catalog entry as the API returns it. Same six fields as contracts/schemas/catalog.schema.json."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class CatalogApp(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, frozen=True, extra="forbid")

    app_id: str
    name: str
    base_url: str
    owner: str
    status: Literal["draft", "active", "retired"]
    manifest_version: str
