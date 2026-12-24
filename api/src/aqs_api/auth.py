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
