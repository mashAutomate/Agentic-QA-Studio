"""Interfaces the runner's core depends on. Implementations live in aqs_runner/providers/.

Core code only knows these small protocols, so Plan A and Plan B can plug in different providers
(for example Key Vault instead of environment variables) without changing the core.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from aqs_runner.core.catalog import CatalogEntry


class SecretError(Exception):
    """A secret could not be fetched. The message names the reference, never a value."""

    def __init__(self, ref: str, reason: str) -> None:
        self.ref = ref
        super().__init__(f"secret '{ref}' is not available: {reason}")


class SecretsProvider(Protocol):
    def get(self, ref: str) -> str:
        """Return the secret for a reference such as 'training-password'. Raise SecretError if unavailable."""
        ...


class CatalogProvider(Protocol):
    def get(self, app_id: str) -> CatalogEntry:
        """Return the catalog entry for an app. Raise CatalogError if it is not listed."""
        ...


class NarrationProvider(Protocol):
    def get(self, app_id: str, step_id: str) -> str | None:
        """Return the narration text for a step, or None if there is none."""
        ...
