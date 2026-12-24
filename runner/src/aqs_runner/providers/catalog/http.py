"""Catalog from the AQS API: GET <api>/catalog/apps/<appId>.

Standard library only, so a runner-only machine needs no extra package. Safety rules:
  - the API address must be plain http(s)://host[:port] (no file:, no path, no credentials)
  - redirects are refused, the wait is limited, and the answer size is capped
  - every answer is checked against the shared contract (contracts/schemas/catalog.schema.json)
    and must be for the app that was asked about
  - the tour's correlation ID is sent as X-Correlation-ID so both sides can be traced together
  - if an API key is given it is sent as X-API-Key, but never over plain http to a non-local host,
    and never echoed in an error
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from jsonschema import Draft202012Validator

from aqs_runner.core.catalog import CATALOG_SCHEMA_FILENAME, CatalogEntry, CatalogError
from aqs_runner.core.contracts import find_contract_schema

_API_URL = re.compile(r"^https?://[^\s/?#@]+$")
_APP_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")
MAX_BYTES = 1_000_000
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
KEY_ENV_VARIABLE = "AQS_SECRET_CATALOG_API_KEY"  # where the runner's key comes from (see providers/secrets/env.py)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class HttpCatalogProvider:
    def __init__(
        self,
        api_url: str,
        *,
        timeout: float = 5.0,
        correlation_id: str | None = None,
        api_key: str | None = None,
        schema_path: str | Path | None = None,
    ) -> None:
        base = api_url.strip().rstrip("/")
        if not _API_URL.match(base):
            raise CatalogError(["the catalog API address must look like http(s)://host[:port] with no path"], api_url)
        if api_key and base.startswith("http://") and urllib.parse.urlsplit(base).hostname not in _LOCAL_HOSTS:
            raise CatalogError(["refusing to send the API key over unencrypted http to a non-local host; use https"], base)
        self.base = base
        self._api_key = api_key or None
        self.timeout = timeout
        self.correlation_id = correlation_id

        schema_file = Path(schema_path) if schema_path is not None else find_contract_schema(CATALOG_SCHEMA_FILENAME)
        if schema_file is None or not schema_file.is_file():
            raise CatalogError([f"schema file {CATALOG_SCHEMA_FILENAME} not found (looked for contracts/schemas/)"], base)
        schema = json.loads(schema_file.read_text(encoding="utf-8-sig"))
        self._validator = Draft202012Validator(
            {"$schema": schema["$schema"], "$defs": schema["$defs"], "$ref": "#/$defs/app"})
        self._opener = urllib.request.build_opener(_NoRedirect)

    def get(self, app_id: str) -> CatalogEntry:
        if not _APP_ID.match(app_id):
            raise CatalogError([f"'{app_id[:40]}' is not a valid app id"], self.base)
        request = urllib.request.Request(f"{self.base}/catalog/apps/{app_id}", headers={"Accept": "application/json"})
        if self.correlation_id:
            request.add_header("X-Correlation-ID", self.correlation_id)
        if self._api_key:
            request.add_header("X-API-Key", self._api_key)

        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                raw = response.read(MAX_BYTES + 1)
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                hint = "check" if self._api_key else "set"
                message = f"the catalog API refused the request (HTTP {exc.code}): it needs a valid API key; {hint} {KEY_ENV_VARIABLE}"
                raise CatalogError([message], self.base) from None
            if exc.code == 404:
                raise CatalogError([f"app '{app_id}' is not in the catalog"], self.base) from None
            raise CatalogError([f"the catalog API answered HTTP {exc.code}"], self.base) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            raise CatalogError([f"cannot reach the catalog API: {reason}"], self.base) from None

        if len(raw) > MAX_BYTES:
            raise CatalogError(["the catalog API answer is too large"], self.base)
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            raise CatalogError(["the catalog API did not return valid JSON"], self.base) from None

        problems = [f"{'.'.join(str(p) for p in e.absolute_path) or '(root)'}: {e.message}"
                    for e in self._validator.iter_errors(data)]
        if problems:
            raise CatalogError(["the catalog API answer does not match the contract:", *problems], self.base)
        if data["appId"] != app_id:
            raise CatalogError([f"asked for '{app_id}' but the API answered for '{data['appId']}'"], self.base)
        return CatalogEntry.model_validate(data)
