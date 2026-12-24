"""AQS API entry point.

Run locally (from the api/ folder):
    python -m uvicorn aqs_api.main:app --app-dir src --port 8000

Settings (environment variable names only; values never in Git):
    AQS_API_KEYS       name:key pairs, e.g. runner:<key>,flow:<key>. Callers send their key in the X-API-Key header.
                       The server refuses to start without keys (see auth.py), except as below.
    AQS_API_AUTH       'disabled' switches authentication OFF. Local development only.
    AQS_CATALOG_FILE   catalog JSON file served by /catalog/... (checked at startup; a bad file stops the server)

Open without a key: /health, and the documentation pages (/docs, /openapi.json), which show the shape of
the API but no data. Everything else needs a key.

Every response carries an X-Correlation-ID header: the caller's value if one was sent,
otherwise a new one.
Endpoints for assignments, manifests, sessions and approvals are added in later steps.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from aqs_api.auth import ApiKeyAuth
from aqs_api.catalog.router import router as catalog_router
from aqs_api.catalog.store import FileCatalogStore

CORRELATION_HEADER = "X-Correlation-ID"


def create_app(catalog_store: FileCatalogStore | None = None, auth: ApiKeyAuth | None = None) -> FastAPI:
    """Build the app.

    Without `auth`, the keys are read at startup from AQS_API_KEYS (the server will not start without them).
    Without a store, the catalog is loaded at startup from AQS_CATALOG_FILE (if set).
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if app.state.auth is None:
            app.state.auth = ApiKeyAuth.from_environment()  # no keys and not disabled: the server stops here
        if app.state.catalog_store is None:
            path = os.environ.get("AQS_CATALOG_FILE")
            if path:
                app.state.catalog_store = FileCatalogStore(path)  # an invalid file stops the server here
        yield

    app = FastAPI(title="Agentic QA Studio API", version="0.3.0", lifespan=lifespan)
    app.state.catalog_store = catalog_store
    app.state.auth = auth
    app.include_router(catalog_router)

    @app.middleware("http")
    async def correlation_id(request: Request, call_next):
        cid = request.headers.get(CORRELATION_HEADER) or str(uuid.uuid4())
        request.state.correlation_id = cid
        response = await call_next(request)
        response.headers[CORRELATION_HEADER] = cid
        return response

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
