"""Read-only catalog endpoints: GET /catalog/apps and GET /catalog/apps/{appId}."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request

from aqs_api.auth import require_api_key
from aqs_api.catalog.models import CatalogApp
from aqs_api.catalog.store import FileCatalogStore

router = APIRouter(prefix="/catalog", tags=["catalog"], dependencies=[Depends(require_api_key)])


def _store(request: Request) -> FileCatalogStore:
    store = getattr(request.app.state, "catalog_store", None)
    if store is None:
        raise HTTPException(status_code=503, detail="the catalog is not configured (set AQS_CATALOG_FILE)")
    return store


@router.get("/apps", response_model=list[CatalogApp], summary="List the apps in the catalog")
def list_apps(
    request: Request,
    status: Annotated[Literal["draft", "active", "retired"] | None, Query(description="only apps with this status")] = None,
) -> list[CatalogApp]:
    return _store(request).list(status)


@router.get("/apps/{app_id}", response_model=CatalogApp, summary="Get one app from the catalog")
def get_app(
    request: Request,
    app_id: Annotated[str, Path(pattern=r"^[a-z0-9][a-z0-9-]*$", max_length=64, description="lowercase app id")],
) -> CatalogApp:
    app = _store(request).get(app_id)
    if app is None:
        raise HTTPException(status_code=404, detail=f"app '{app_id}' is not in the catalog")
    return app
