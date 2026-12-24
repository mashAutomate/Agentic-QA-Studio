"""Narration from files: <root>/<appId>/<stepId>.md (for example narration/myapp/step-01.md)."""

from __future__ import annotations

import re
from pathlib import Path

_APP_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_STEP_ID = re.compile(r"^step-[0-9]{2}$")


class FileNarrationProvider:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    def get(self, app_id: str, step_id: str) -> str | None:
        # Both ids are checked so a value can never point outside the narration folder.
        if not (_APP_ID.match(app_id) and _STEP_ID.match(step_id)):
            return None
        path = self.root / app_id / f"{step_id}.md"
        if not path.is_file():
            return None
        text = path.read_text(encoding="utf-8-sig").strip()
        return text or None
