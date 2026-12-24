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
