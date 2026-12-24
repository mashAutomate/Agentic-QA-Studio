# Task (5 of 6): The API (FastAPI catalog with API-key auth) - Agentic-QA-Studio repository

## Instructions for you (GitHub Copilot)
- Create each file below in the `Agentic-QA-Studio` folder (repo root), at exactly the path shown. Create missing folders.
- If a file already exists, replace its whole content with the block shown.
- Copy contents EXACTLY, character for character. Do not reformat, rename, improve, add or remove anything.
- A block shown empty means: create an empty file.
- Do NOT run any commands, install anything, create a virtual environment, or commit. I will do that myself.
- When done, list every file you created or replaced and anything you could not do.

## Part 1: create or replace these 10 files

#### FILE: `api/pytest.ini`
````ini
[pytest]
pythonpath = src
testpaths = tests
````

#### FILE: `api/requirements.txt`
````text
fastapi==0.168.4
uvicorn==0.58.0
# httpx is required by FastAPI's TestClient
httpx==0.29.0
# the API validates the catalog file against the shared contract in contracts/schemas/
jsonschema==4.26.0
pydantic==2.14.4
````

#### FILE: `api/src/aqs_api/__init__.py`
````python
````

#### FILE: `api/src/aqs_api/auth.py`
````python
"""API-key authentication.

Each caller (the runner, a Power Automate flow, ...) has its own named key, so one can be
revoked without touching the others. Keys come from the environment, never from Git:

    AQS_API_KEYS=runner:<key>,flow:<key>     name:key pairs (name: lowercase letters, digits, '-')
    AQS_API_AUTH=disabled                    local development only; switches authentication OFF

Make a key with:  python -c "import secrets; print(secrets.token_urlsafe(32))"

Rules: fail closed. With no keys configured (and not explicitly disabled) the server refuses to
start, and a protected route answers 503. Keys must be at least 32 characters. Keys are compared as
SHA-256 digests with a constant-time comparison. A key is never echoed in an error, a response or a log.
This is the simple first layer; Microsoft Entra ID sign-in can replace `require_api_key` later.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import re
from collections.abc import Mapping

from fastapi import HTTPException, Request, Security
from fastapi.security import APIKeyHeader

API_KEY_HEADER = "X-API-Key"
MIN_KEY_LENGTH = 32

_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
_KEY = re.compile(r"^[A-Za-z0-9_\-.~+/=]{32,200}$")

log = logging.getLogger("aqs_api.auth")


class AuthConfigError(Exception):
    """The authentication settings cannot be used. `problems` lists everything found (never a key)."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("\n".join(["Authentication settings problem:"] + [f"  - {p}" for p in problems]))


class ApiKeyAuth:
    def __init__(self, keys: Mapping[str, str] | None = None, *, disabled: bool = False) -> None:
        self.disabled = disabled
        self._clients = [(name, hashlib.sha256(key.encode()).digest()) for name, key in (keys or {}).items()]

    @property
    def client_names(self) -> list[str]:
        return [name for name, _ in self._clients]

    @classmethod
    def from_text(cls, raw: str) -> ApiKeyAuth:
        """Parse 'name:key,name:key'. Errors name the entry, never the key."""
        problems: list[str] = []
        keys: dict[str, str] = {}
        entries = [part.strip() for part in raw.split(",") if part.strip()]
        for number, entry in enumerate(entries, start=1):
            name, separator, key = entry.partition(":")
            if not separator:
                problems.append(f"entry {number} is not in name:key form")
                continue
            if not _NAME.match(name):
                problems.append(f"entry {number}: the name must be lowercase letters, digits or '-' (max 40)")
                continue
            if name in keys:
                problems.append(f"entry {number}: the name '{name}' is used twice")
            if not _KEY.match(key):
                problems.append(f"entry {number} ('{name}'): the key must be {MIN_KEY_LENGTH}-200 characters "
                                "from A-Z a-z 0-9 _ - . ~ + / =")
            keys[name] = key
        if not entries:
            problems.append("AQS_API_KEYS is empty")
        if problems:
            raise AuthConfigError(problems)
        return cls(keys)

    @classmethod
    def from_environment(cls, environ: Mapping[str, str] | None = None) -> ApiKeyAuth:
        env = os.environ if environ is None else environ
        mode = env.get("AQS_API_AUTH", "").strip().lower()
        raw = env.get("AQS_API_KEYS", "").strip()
        if mode not in ("", "enabled", "disabled"):
            raise AuthConfigError(["AQS_API_AUTH must be 'enabled' or 'disabled' (or not set)"])
        if mode == "disabled":
            if raw:
                raise AuthConfigError(["AQS_API_AUTH=disabled and AQS_API_KEYS are both set; choose one"])
            log.warning("API authentication is DISABLED (AQS_API_AUTH=disabled). Use this on localhost only.")
            return cls(disabled=True)
        if not raw:
            message = ("no API keys are configured: set AQS_API_KEYS=name:key[,name:key...] "
                       "(or AQS_API_AUTH=disabled for local development only)")
            raise AuthConfigError([message])
        return cls.from_text(raw)

    def authenticate(self, presented: str | None) -> str | None:
        """Return the client name for a valid key, else None. Every key is checked (no early exit)."""
        if self.disabled:
            return "anonymous"
        if not presented:
            return None
        digest = hashlib.sha256(presented.encode()).digest()
        match = None
        for name, known in self._clients:
            if hmac.compare_digest(known, digest):
                match = name
        return match


_header = APIKeyHeader(name=API_KEY_HEADER, auto_error=False, description="Your API key")


def require_api_key(request: Request, presented: str | None = Security(_header)) -> str:
    """Route dependency: let the request through only with a valid key. Returns the client name."""
    auth: ApiKeyAuth | None = getattr(request.app.state, "auth", None)
    if auth is None:
        raise HTTPException(status_code=503, detail="authentication is not configured")
    client = auth.authenticate(presented)
    if client is None:
        log.warning("rejected request: %s API key (correlation id %s)",
                    "invalid" if presented else "missing", getattr(request.state, "correlation_id", "-"))
        raise HTTPException(status_code=401, detail="invalid API key" if presented else "missing API key",
                            headers={"WWW-Authenticate": "ApiKey"})
    request.state.client = client
    return client
````

#### FILE: `api/src/aqs_api/catalog/__init__.py`
````python
````

#### FILE: `api/src/aqs_api/catalog/models.py`
````python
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
````

#### FILE: `api/src/aqs_api/catalog/router.py`
````python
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
````

#### FILE: `api/src/aqs_api/catalog/store.py`
````python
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
````

#### FILE: `api/src/aqs_api/contracts.py`
````python
"""Find the shared JSON Schemas in contracts/schemas/ (the agreed shapes shared with the runner and flows)."""

from __future__ import annotations

from pathlib import Path


def find_contract_schema(filename: str) -> Path | None:
    """Find contracts/schemas/<filename> by walking up from this file. None if not found."""
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "contracts" / "schemas" / filename
        if candidate.is_file():
            return candidate
    return None
````

#### FILE: `api/src/aqs_api/main.py`
````python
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
````
