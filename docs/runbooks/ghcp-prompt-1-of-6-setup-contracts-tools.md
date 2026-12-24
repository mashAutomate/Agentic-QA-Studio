# Task (1 of 6): Setup, contracts and tools - Agentic-QA-Studio repository

## Instructions for you (GitHub Copilot)
- Create each file below in the `Agentic-QA-Studio` folder (repo root), at exactly the path shown. Create missing folders.
- If a file already exists, replace its whole content with the block shown.
- Copy contents EXACTLY, character for character. Do not reformat, rename, improve, add or remove anything.
- A block shown empty means: create an empty file.
- Do NOT run any commands, install anything, create a virtual environment, or commit. I will do that myself.
- When done, list every file you created or replaced and anything you could not do.

## Part 1: create or replace these 13 files

#### FILE: `requirements-dev.txt`
````text
pytest==9.2.0
ruff==0.17.8
````

#### FILE: `.gitignore`
````text
.env
.env.*
!.env.example
*.pem
*.pfx
*.key
secrets/
out/
dist/
build/
# Source folders that share a name with ignored patterns
!content-pipeline/build/
!runner/src/aqs_runner/providers/secrets/
node_modules/
__pycache__/
*.pyc
.venv/
venv/
.pytest_cache/
.mypy_cache/
.ruff_cache/
.vscode/*
!.vscode/settings.json
!.vscode/extensions.json
*.zip
evidence/
*.log
.DS_Store
Thumbs.db
*.egg-info/
.coverage
htmlcov/
# Run event logs (JSON lines) - may hold run details, keep out of Git
*.jsonl
````

#### FILE: `.env.example`
````text
# Names only - never put real values in Git
AQS_ENVIRONMENT=
AQS_KEYVAULT_URI=
AQS_TRAINING_CRED_REF=
AQS_NARRATION_PROVIDER=
AQS_SECRETS_PROVIDER=
AQS_CATALOG_PROVIDER=
AQS_ADO_ORG=
AQS_ADO_PROJECT=
# Optional: edge | chrome | auto (default auto)
AQS_BROWSER=
# Optional: path to an approved driver (msedgedriver / chromedriver). When set, nothing is downloaded.
AQS_DRIVER_PATH=
# Optional: JSON file listing the apps (see contracts/schemas/catalog.schema.json)
AQS_CATALOG_FILE=
# Optional: the AQS API address for catalog lookups, e.g. http://127.0.0.1:8000 (use this OR AQS_CATALOG_FILE)
AQS_CATALOG_API_URL=
# Optional (API machines): name:key pairs the API accepts, e.g. runner:<key>,flow:<key>. Each key 32+ characters.
# Make one with: python -c "import secrets; print(secrets.token_urlsafe(32))"
AQS_API_KEYS=
# Optional (local development only): 'disabled' switches API authentication off
AQS_API_AUTH=
# Optional (runner machines): the key the runner sends to the API (read through the secrets provider)
AQS_SECRET_CATALOG_API_KEY=
````

#### FILE: `observability/event-catalog.md`
````markdown
# Event Catalog

| Event | Emitted by | Required fields |
|-------|------------|-----------------|
| tour.requested | TBD | TBD |
| tour.started | runner | event, timestamp, correlationId, appId, manifestVersion, stepCount, browser |
| step.completed | runner | event, timestamp, correlationId, appId, stepId, action, selectorUsed (`primary`, `fallback[n]` or empty) |
| step.selector_fallback | runner | event, timestamp, correlationId, appId, stepId, action, selectorUsed |
| step.failed | runner | event, timestamp, correlationId, appId, stepId, action, reason (never a secret or typed text) |
| tour.completed | runner | event, timestamp, correlationId, appId, manifestVersion, completed, completedWithFallback, failed |
| content.published | TBD | TBD |

Events are written one JSON object per line. Every event carries `event`, `timestamp` (UTC) and `correlationId`. Never put secrets, passwords or typed text in any field.
````

#### FILE: `contracts/schemas/catalog.schema.json`
````json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "catalog.schema.json",
  "title": "App catalog",
  "description": "The list of apps the platform can give tours of. The catalog holds ONLY: app id, display name, base URL, owner, status and the current manifest version. Manifests and narration live in Git, not here. Real URLs must not be committed: files in Git use localhost or .invalid addresses. A schema cannot check that appId values are unique; the loaders do.",
  "type": "object",
  "additionalProperties": false,
  "required": ["schemaVersion", "apps"],
  "properties": {
    "schemaVersion": { "const": "1.0" },
    "apps": {
      "type": "array",
      "items": { "$ref": "#/$defs/app" }
    }
  },
  "$defs": {
    "app": {
      "type": "object",
      "additionalProperties": false,
      "required": ["appId", "name", "baseUrl", "owner", "status", "manifestVersion"],
      "properties": {
        "appId": {
          "description": "Same rule as in the kt-manifest: lowercase, no spaces.",
          "type": "string",
          "pattern": "^[a-z0-9][a-z0-9-]*$",
          "maxLength": 64
        },
        "name": { "type": "string", "minLength": 1, "maxLength": 120 },
        "baseUrl": {
          "description": "Scheme, host and optional port only. No path, query or credentials.",
          "type": "string",
          "pattern": "^https?://[^\\s/?#@]+$",
          "maxLength": 200
        },
        "owner": {
          "description": "Team or role that owns the app and its tour. Not a personal email address.",
          "type": "string",
          "minLength": 1,
          "maxLength": 100
        },
        "status": {
          "description": "Only 'active' apps can be toured.",
          "enum": ["draft", "active", "retired"]
        },
        "manifestVersion": {
          "description": "The manifest version that is current. A tour is refused if the manifest on disk differs.",
          "type": "string",
          "pattern": "^[0-9]+\\.[0-9]+\\.[0-9]+$"
        }
      }
    }
  }
}
````

#### FILE: `contracts/schemas/examples/catalog.example.json`
````json
{
  "schemaVersion": "1.0",
  "apps": [
    {
      "appId": "sampleapp",
      "name": "Sample app",
      "baseUrl": "http://sampleapp.invalid",
      "owner": "Sample QA team",
      "status": "active",
      "manifestVersion": "0.1.0"
    },
    {
      "appId": "draftapp",
      "name": "Draft app (not ready)",
      "baseUrl": "https://draftapp.invalid:8443",
      "owner": "Sample QA team",
      "status": "draft",
      "manifestVersion": "0.0.1"
    }
  ]
}
````

#### FILE: `contracts/schemas/examples/kt-manifest.sampleapp.json`
````json
{
  "schemaVersion": "1.0",
  "appId": "sampleapp",
  "manifestVersion": "0.1.0",
  "title": "Sample app: sign in and open the dashboard",
  "description": "Example only. Used to test the schema. Not real, not verified content.",
  "steps": [
    {
      "id": "step-01",
      "action": "navigate",
      "path": "/login"
    },
    {
      "id": "step-02",
      "action": "highlight",
      "target": {
        "primary": { "by": "id", "value": "username" },
        "fallback": [{ "by": "name", "value": "username" }]
      },
      "fallbackMessage": "The username box is on the login page. Look for the first field."
    },
    {
      "id": "step-03",
      "action": "type",
      "target": {
        "primary": { "by": "id", "value": "username" },
        "fallback": [{ "by": "name", "value": "username" }]
      },
      "input": { "secretRef": "training-user" },
      "fallbackMessage": "Enter the training username in the first field."
    },
    {
      "id": "step-04",
      "action": "click",
      "target": {
        "primary": { "by": "css", "value": "button[type='submit']" },
        "fallback": [{ "by": "link_text", "value": "Sign in" }]
      },
      "fallbackMessage": "Select the Sign in button.",
      "timeoutSeconds": 15
    },
    {
      "id": "step-05",
      "action": "assert_visible",
      "target": {
        "primary": { "by": "css", "value": "h1.dashboard-title" },
        "fallback": [{ "by": "xpath", "value": "//h1[contains(., 'Dashboard')]" }]
      },
      "fallbackMessage": "After signing in you should see the Dashboard heading."
    }
  ]
}
````

#### FILE: `contracts/schemas/kt-manifest.schema.json`
````json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "kt-manifest.schema.json",
  "title": "KT manifest",
  "description": "Data-driven description of one narrated app tour (file name: kt-manifest.<appId>.json). The runner executes these steps and nothing else; there is no field for code. Narration text for a step lives in narration/<appId>/<step id>.md (for example narration/myapp/step-01.md). Base URLs live in the catalog, never here. Rules a schema cannot express (unique step ids, matching narration files) are checked by the content pipeline.",
  "type": "object",
  "additionalProperties": false,
  "required": ["schemaVersion", "appId", "manifestVersion", "title", "steps"],
  "properties": {
    "schemaVersion": {
      "description": "Version of this schema the manifest was written for.",
      "const": "1.0"
    },
    "appId": {
      "description": "Lowercase identifier, no spaces. Must match the file name kt-manifest.<appId>.json.",
      "type": "string",
      "pattern": "^[a-z0-9][a-z0-9-]*$",
      "maxLength": 64
    },
    "manifestVersion": {
      "description": "Semantic version of this manifest. The catalog records which version is current.",
      "type": "string",
      "pattern": "^[0-9]+\\.[0-9]+\\.[0-9]+$"
    },
    "title": { "type": "string", "minLength": 1, "maxLength": 120 },
    "description": { "type": "string", "maxLength": 500 },
    "steps": {
      "type": "array",
      "minItems": 1,
      "maxItems": 99,
      "items": { "$ref": "#/$defs/step" }
    }
  },
  "$defs": {
    "selector": {
      "type": "object",
      "additionalProperties": false,
      "required": ["by", "value"],
      "properties": {
        "by": { "enum": ["css", "xpath", "id", "name", "link_text"] },
        "value": { "type": "string", "minLength": 1, "maxLength": 500 }
      }
    },
    "target": {
      "description": "Where to act. The runner tries primary first, then each fallback in order.",
      "type": "object",
      "additionalProperties": false,
      "required": ["primary", "fallback"],
      "properties": {
        "primary": { "$ref": "#/$defs/selector" },
        "fallback": {
          "type": "array",
          "minItems": 1,
          "maxItems": 5,
          "items": { "$ref": "#/$defs/selector" }
        }
      }
    },
    "input": {
      "description": "What to type. Either plain non-sensitive text, or a reference to a secret that the secrets provider resolves. Never a literal credential.",
      "oneOf": [
        {
          "type": "object",
          "additionalProperties": false,
          "required": ["text"],
          "properties": { "text": { "type": "string", "maxLength": 500 } }
        },
        {
          "type": "object",
          "additionalProperties": false,
          "required": ["secretRef"],
          "properties": {
            "secretRef": { "type": "string", "pattern": "^[A-Za-z0-9_-]{1,100}$" }
          }
        }
      ]
    },
    "step": {
      "type": "object",
      "additionalProperties": false,
      "required": ["id", "action"],
      "properties": {
        "id": {
          "description": "step-01, step-02, ... Also names the narration file.",
          "type": "string",
          "pattern": "^step-[0-9]{2}$"
        },
        "action": {
          "description": "Fixed list of safe actions. highlight shows the element with the overlay and narrates, without interacting.",
          "enum": ["navigate", "click", "type", "select", "wait_for", "assert_visible", "highlight"]
        },
        "path": {
          "description": "For navigate: a path on the app, starting with a single slash. Absolute URLs are not allowed.",
          "type": "string",
          "pattern": "^/(?!/)[^\\s:]*$",
          "maxLength": 300
        },
        "target": { "$ref": "#/$defs/target" },
        "input": { "$ref": "#/$defs/input" },
        "option": {
          "description": "For select: the visible text of the option to choose.",
          "type": "string",
          "minLength": 1,
          "maxLength": 200
        },
        "fallbackMessage": {
          "description": "Narrated, and the step is logged, when no selector works. The tour continues.",
          "type": "string",
          "minLength": 1,
          "maxLength": 300
        },
        "timeoutSeconds": { "type": "integer", "minimum": 1, "maximum": 120 }
      },
      "allOf": [
        {
          "if": { "properties": { "action": { "const": "navigate" } }, "required": ["action"] },
          "then": { "required": ["path"] }
        },
        {
          "if": {
            "properties": {
              "action": { "enum": ["click", "type", "select", "wait_for", "assert_visible", "highlight"] }
            },
            "required": ["action"]
          },
          "then": { "required": ["target", "fallbackMessage"] }
        },
        {
          "if": { "properties": { "action": { "const": "type" } }, "required": ["action"] },
          "then": { "required": ["input"] }
        },
        {
          "if": { "properties": { "action": { "const": "select" } }, "required": ["action"] },
          "then": { "required": ["option"] }
        }
      ]
    }
  }
}
````

#### FILE: `contracts/tests/test_catalog_schema.py`
````python
import copy
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

SCHEMAS = Path(__file__).resolve().parents[1] / "schemas"
SCHEMA = json.loads((SCHEMAS / "catalog.schema.json").read_text(encoding="utf-8"))
VALID = json.loads((SCHEMAS / "examples" / "catalog.example.json").read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(SCHEMA)


def errors(doc: dict) -> list[str]:
    return [e.message for e in VALIDATOR.iter_errors(doc)]


def mutated(change) -> dict:
    doc = copy.deepcopy(VALID)
    change(doc)
    return doc


def test_schema_itself_is_valid():
    Draft202012Validator.check_schema(SCHEMA)


def test_example_catalog_is_valid():
    assert errors(VALID) == []


def test_empty_catalog_is_valid():
    assert errors({"schemaVersion": "1.0", "apps": []}) == []


REJECTED = {
    "missing apps": lambda d: d.pop("apps"),
    "wrong schemaVersion": lambda d: d.update(schemaVersion="2.0"),
    "unknown top-level field": lambda d: d.update(extra=1),
    "missing appId": lambda d: d["apps"][0].pop("appId"),
    "appId with uppercase": lambda d: d["apps"][0].update(appId="SampleApp"),
    "appId with space": lambda d: d["apps"][0].update(appId="sample app"),
    "missing owner": lambda d: d["apps"][0].pop("owner"),
    "missing status": lambda d: d["apps"][0].pop("status"),
    "unknown status": lambda d: d["apps"][0].update(status="maybe"),
    "bad manifestVersion": lambda d: d["apps"][0].update(manifestVersion="1.0"),
    "baseUrl without scheme": lambda d: d["apps"][0].update(baseUrl="sampleapp.invalid"),
    "baseUrl with a path": lambda d: d["apps"][0].update(baseUrl="http://sampleapp.invalid/app"),
    "baseUrl with a query": lambda d: d["apps"][0].update(baseUrl="http://sampleapp.invalid?x=1"),
    "baseUrl with credentials": lambda d: d["apps"][0].update(baseUrl="http://user:pass@sampleapp.invalid"),
    "baseUrl with a wrong scheme": lambda d: d["apps"][0].update(baseUrl="ftp://sampleapp.invalid"),
    "unknown field on an app (no secrets here)": lambda d: d["apps"][0].update(password="x"),
}


@pytest.mark.parametrize("name", REJECTED)
def test_invalid_catalog_is_rejected(name):
    assert errors(mutated(REJECTED[name])) != [], f"schema wrongly accepted: {name}"
````

#### FILE: `contracts/tests/test_kt_manifest_schema.py`
````python
import copy
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

SCHEMAS = Path(__file__).resolve().parents[1] / "schemas"
SCHEMA = json.loads((SCHEMAS / "kt-manifest.schema.json").read_text(encoding="utf-8"))
VALID = json.loads((SCHEMAS / "examples" / "kt-manifest.sampleapp.json").read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(SCHEMA)


def errors(doc: dict) -> list[str]:
    return [e.message for e in VALIDATOR.iter_errors(doc)]


def mutated(change) -> dict:
    doc = copy.deepcopy(VALID)
    change(doc)
    return doc


def step(doc: dict, step_id: str) -> dict:
    return next(s for s in doc["steps"] if s["id"] == step_id)


def test_schema_itself_is_valid():
    Draft202012Validator.check_schema(SCHEMA)


def test_example_manifest_is_valid():
    assert errors(VALID) == []


REJECTED = {
    "missing appId": lambda d: d.pop("appId"),
    "appId with uppercase": lambda d: d.update(appId="SampleApp"),
    "appId with space": lambda d: d.update(appId="sample app"),
    "bad manifestVersion": lambda d: d.update(manifestVersion="1.0"),
    "wrong schemaVersion": lambda d: d.update(schemaVersion="2.0"),
    "no steps": lambda d: d.update(steps=[]),
    "unknown top-level field": lambda d: d.update(onLoad="alert(1)"),
    "bad step id": lambda d: step(d, "step-01").update(id="first"),
    "unknown action (exec)": lambda d: step(d, "step-01").update(action="exec"),
    "code field on a step": lambda d: step(d, "step-04").update(script="document.title='x'"),
    "navigate without path": lambda d: step(d, "step-01").pop("path"),
    "navigate to absolute URL": lambda d: step(d, "step-01").update(path="https://example.invalid/login"),
    "navigate to protocol-relative URL": lambda d: step(d, "step-01").update(path="//example.invalid/login"),
    "navigate path not starting with slash": lambda d: step(d, "step-01").update(path="login"),
    "click without target": lambda d: step(d, "step-04").pop("target"),
    "click without fallback selectors": lambda d: step(d, "step-04")["target"].update(fallback=[]),
    "click without fallbackMessage": lambda d: step(d, "step-04").pop("fallbackMessage"),
    "unknown selector type": lambda d: step(d, "step-04")["target"]["primary"].update(by="js"),
    "type without input": lambda d: step(d, "step-03").pop("input"),
    "type with literal password field": lambda d: step(d, "step-03")["input"].update(password="hunter2"),
    "type with both text and secretRef": lambda d: step(d, "step-03")["input"].update(text="abc"),
    "secretRef with spaces": lambda d: step(d, "step-03").update(input={"secretRef": "my secret"}),
    "timeout too large": lambda d: step(d, "step-04").update(timeoutSeconds=500),
    "timeout zero": lambda d: step(d, "step-04").update(timeoutSeconds=0),
}


@pytest.mark.parametrize("name", REJECTED)
def test_invalid_manifest_is_rejected(name):
    assert errors(mutated(REJECTED[name])) != [], f"schema wrongly accepted: {name}"


def test_select_requires_option():
    doc = mutated(lambda d: step(d, "step-04").update(action="select"))
    assert errors(doc) != []
    doc = mutated(lambda d: step(d, "step-04").update(action="select", option="Admin"))
    assert errors(doc) == []


def test_step_with_only_navigate_needs_no_target():
    doc = mutated(lambda d: d.update(steps=[{"id": "step-01", "action": "navigate", "path": "/"}]))
    assert errors(doc) == []
````

#### FILE: `tools/aqs_doctor.py`
````python
"""AQS doctor: check that this machine is ready to run the Agentic QA Studio runner.

Default is check-only and changes nothing. Standard library only, so it runs on a bare machine.

Usage:
    python tools/aqs_doctor.py                       check everything (area: all)
    python tools/aqs_doctor.py --area runner         check only what the runner machine needs
    python tools/aqs_doctor.py --area runner --area api   combine areas
    python tools/aqs_doctor.py --install [--area ...]     create .venv (if needed) and install the
                                                          pinned packages for those areas, then re-check

Areas: runner (tour runner + browser), api (FastAPI service), dev (pytest, ruff), all (default).
Typical: the AVD uses `--area runner`; a developer machine uses the default (all).

--install never touches the global Python and never installs Python or a browser.

Exit codes:
    0  every required check passed (warnings allowed)
    1  at least one required check failed
    2  --install was requested and an install step failed
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import venv
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

MIN_PYTHON = (3, 12)  # minimum supported; newer versions (e.g. 3.14) are accepted
REPO_ROOT = Path(__file__).resolve().parents[1]
AREA_FILES: dict[str, list[Path]] = {
    "runner": [REPO_ROOT / "runner" / "requirements.txt"],
    "api": [REPO_ROOT / "api" / "requirements.txt"],
    "dev": [REPO_ROOT / "requirements-dev.txt"],
}
AREA_CHOICES = [*AREA_FILES, "all"]
ENV_EXAMPLE = REPO_ROOT / ".env.example"

OK, FAIL, WARN = "OK", "FAIL", "WARN"


@dataclass
class Result:
    name: str
    status: str
    detail: str
    fix: str = ""


def check_python() -> Result:
    found = sys.version_info[:2]
    label = f"{found[0]}.{found[1]}.{sys.version_info[2]}"
    need = f"{MIN_PYTHON[0]}.{MIN_PYTHON[1]}"
    if found >= MIN_PYTHON:
        return Result("Python", OK, f"{label} (minimum {need})")
    return Result(
        "Python", FAIL, f"found {label}, need {need} or newer",
        f"Install Python {need} or newer (needs admin/corporate approval), then re-run with it.",
    )


def check_venv() -> Result:
    if sys.prefix != sys.base_prefix:
        return Result("Virtual env", OK, f"active: {sys.prefix}")
    existing = REPO_ROOT / ".venv"
    hint = "Activate it." if existing.exists() else "Create one: python -m venv .venv"
    return Result("Virtual env", FAIL, "not running inside a virtual environment", hint)


def parse_requirements(path: Path) -> list[tuple[str, str]]:
    pins: list[tuple[str, str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        match = re.fullmatch(r"([A-Za-z0-9_.\-]+)==([A-Za-z0-9_.\-+]+)", line)
        if match:
            pins.append((match.group(1), match.group(2)))
    return pins


def expand_areas(areas: list[str] | None) -> list[str]:
    """Turn the --area choices into an ordered list of concrete areas. Default and 'all' mean every area."""
    if not areas or "all" in areas:
        return list(AREA_FILES)
    return [a for a in AREA_FILES if a in areas]


def requirement_files(areas: list[str] | None) -> list[Path]:
    return [f for area in expand_areas(areas) for f in AREA_FILES[area]]


def check_packages(areas: list[str] | None = None) -> list[Result]:
    results: list[Result] = []
    for req_file in requirement_files(areas):
        rel = req_file.relative_to(REPO_ROOT).as_posix()
        if not req_file.exists():
            results.append(Result(f"Requirements file {rel}", FAIL, "file not found"))
            continue
        for name, wanted in parse_requirements(req_file):
            try:
                installed = metadata.version(name)
            except metadata.PackageNotFoundError:
                results.append(Result(
                    f"Package {name}", FAIL, f"not installed (need {wanted})",
                    f"pip install -r {rel}"))
                continue
            if installed == wanted:
                results.append(Result(f"Package {name}", OK, installed))
            else:
                results.append(Result(
                    f"Package {name}", FAIL, f"installed {installed}, need {wanted}",
                    f"pip install -r {rel}"))
    return results


def check_browser() -> Result:
    known = {
        "edge": (r"Microsoft\Edge\Application\msedge.exe", ("msedge",)),
        "chrome": (r"Google\Chrome\Application\chrome.exe", ("chrome", "google-chrome", "chromium")),
    }
    found: dict[str, str] = {}
    for name, (relative_path, executables) in known.items():
        path = next((p for p in (shutil.which(exe) for exe in executables) if p), None)
        if path is None:
            for env_var in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
                base = os.environ.get(env_var)
                if base and (Path(base) / relative_path).exists():
                    path = str(Path(base) / relative_path)
                    break
        if path:
            found[name] = path
    if found:
        return Result("Browser", OK, "; ".join(f"{name}: {path}" for name, path in found.items()))
    return Result("Browser", FAIL, "no Edge or Chrome found",
                  "Install Microsoft Edge or Google Chrome (system software, not installed by this tool).")


def check_env_names() -> list[Result]:
    """Report which variable NAMES from .env.example are set. Values are never read out."""
    if not ENV_EXAMPLE.exists():
        return [Result("Env names", WARN, ".env.example not found")]
    results = []
    optional_next = False
    for line in ENV_EXAMPLE.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            optional_next = stripped.lower().startswith("# optional")
            continue
        match = re.match(r"([A-Z][A-Z0-9_]*)=", stripped)
        if not match:
            continue
        name = match.group(1)
        is_optional, optional_next = optional_next, False
        if os.environ.get(name):
            results.append(Result(f"Env {name}", OK, "set"))
        elif is_optional:
            results.append(Result(f"Env {name}", OK, "not set (optional)"))
        else:
            results.append(Result(f"Env {name}", WARN, "not set",
                                  "Set it in your environment or a local .env (never commit it)."))
    return results


def run_checks(areas: list[str] | None = None) -> list[Result]:
    results = [check_python(), check_venv()]
    results += check_packages(areas)
    if "runner" in expand_areas(areas):
        results.append(check_browser())
    results += check_env_names()
    return results


def venv_python() -> Path:
    scripts = "Scripts" if os.name == "nt" else "bin"
    exe = "python.exe" if os.name == "nt" else "python"
    return REPO_ROOT / ".venv" / scripts / exe


def install(areas: list[str] | None = None) -> int:
    """Create .venv if needed and install pinned packages for the areas into it. Returns 0 or 2."""
    py = check_python()
    if py.status != OK:
        print(f"[FAIL] Cannot install: {py.detail}\n        -> {py.fix}")
        return 2

    in_venv = sys.prefix != sys.base_prefix
    if in_venv:
        target = Path(sys.executable)
        print(f"Using the active virtual environment: {sys.prefix}")
    else:
        target = venv_python()
        if not target.exists():
            if (REPO_ROOT / ".venv").exists():
                print("[FAIL] .venv exists but has no usable Python. Delete or repair it, then re-run.")
                return 2
            print(f"Creating virtual environment: {REPO_ROOT / '.venv'}")
            venv.create(REPO_ROOT / ".venv", with_pip=True)
        else:
            print(f"Using existing virtual environment: {REPO_ROOT / '.venv'}")

    for req_file in requirement_files(areas):
        if not req_file.exists():
            print(f"[FAIL] Requirements file not found: {req_file}")
            return 2
        rel = req_file.relative_to(REPO_ROOT).as_posix()
        print(f"Installing {rel} ...")
        done = subprocess.run([str(target), "-m", "pip", "install", "--disable-pip-version-check",
                               "-r", str(req_file)], check=False)
        if done.returncode != 0:
            print(f"[FAIL] pip install failed for {rel}")
            return 2
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check (and optionally set up) the AQS environment.")
    parser.add_argument("--install", action="store_true",
                        help="create .venv and install pinned packages into it, then re-check")
    parser.add_argument("--area", action="append", choices=AREA_CHOICES, metavar="AREA",
                        help="runner, api, dev or all (default all); may be given more than once")
    args = parser.parse_args(argv)

    if args.install:
        if install(args.area) != 0:
            return 2
        print("\nRe-checking inside the virtual environment ...\n")
        python = Path(sys.executable) if sys.prefix != sys.base_prefix else venv_python()
        recheck_cmd = [str(python), str(Path(__file__).resolve())]
        for area in args.area or []:
            recheck_cmd += ["--area", area]
        return subprocess.run(recheck_cmd, check=False).returncode

    return report(run_checks(args.area))


def report(results: list[Result]) -> int:
    tag = {OK: "[ OK ]", FAIL: "[FAIL]", WARN: "[WARN]"}
    for r in results:
        print(f"{tag[r.status]} {r.name}: {r.detail}")
        if r.fix and r.status != OK:
            print(f"        -> {r.fix}")
    failed = sum(r.status == FAIL for r in results)
    warned = sum(r.status == WARN for r in results)
    print(f"\nSummary: {len(results) - failed - warned} ok, {warned} warning(s), {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
````

#### FILE: `tools/README.md`
````markdown
# Tools

Developer and maintainer helper scripts.

- **Goes here:** Small repo-maintenance utilities, documented.
- **Must not go here:** Runtime application code, secrets.
````

#### FILE: `tools/tests/test_aqs_doctor.py`
````python
import importlib.util
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location("aqs_doctor", Path(__file__).resolve().parents[1] / "aqs_doctor.py")
doctor = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(doctor)


def names(files):
    return [f.relative_to(doctor.REPO_ROOT).as_posix() for f in files]


def test_default_is_all_areas():
    assert doctor.expand_areas(None) == ["runner", "api", "dev"]
    assert doctor.expand_areas([]) == ["runner", "api", "dev"]
    assert doctor.expand_areas(["all"]) == ["runner", "api", "dev"]


def test_runner_area_only_needs_runner_requirements():
    assert names(doctor.requirement_files(["runner"])) == ["runner/requirements.txt"]


def test_areas_can_be_combined_in_stable_order():
    assert names(doctor.requirement_files(["dev", "runner"])) == ["runner/requirements.txt", "requirements-dev.txt"]


def test_runner_area_does_not_check_api_packages():
    checked = {r.name for r in doctor.check_packages(["runner"])}
    assert "Package selenium" in checked
    assert "Package fastapi" not in checked


def test_api_area_does_not_check_runner_packages():
    checked = {r.name for r in doctor.check_packages(["api"])}
    assert "Package fastapi" in checked
    assert "Package selenium" not in checked


def test_browser_checked_only_when_runner_area_included():
    assert any(r.name == "Browser" for r in doctor.run_checks(["runner"]))
    assert any(r.name == "Browser" for r in doctor.run_checks(None))
    assert not any(r.name == "Browser" for r in doctor.run_checks(["api"]))
    assert not any(r.name == "Browser" for r in doctor.run_checks(["dev"]))


def test_unknown_area_is_rejected(capsys):
    with pytest.raises(SystemExit) as info:
        doctor.main(["--area", "nonsense"])
    assert info.value.code == 2


def test_every_area_file_exists():
    for files in doctor.AREA_FILES.values():
        for f in files:
            assert f.exists(), f
````

## Part 2: edit two existing files (skip a file that does not exist, and tell me)

#### EDIT: `.github/copilot-instructions.md`
Replace the whole line that starts with `- Python:` with exactly this line:
````text
- Python: 3.12 minimum (runner host runs 3.14; do not use features newer than 3.12), type hints, ruff, pytest. API: FastAPI + Pydantic v2. Connector specs must stay OpenAPI 2.0 and under 1 MB.
````

#### EDIT: `README.md`
If the file has no `## Abbreviations` heading, append the following to the end (keep a blank line before it). If it already has one, replace that section.
````markdown
## Abbreviations

| Abbreviation | Full form |
|---|---|
| ADO | Azure DevOps |
| ADR | Architecture Decision Record |
| AB# | Azure Boards work item ID (used in branch, commit and PR names) |
| AI | Artificial Intelligence |
| API | Application Programming Interface |
| AQS | Agentic QA Studio (prefix used in code and Power Platform names) |
| AVD | Azure Virtual Desktop |
| CI/CD | Continuous Integration / Continuous Delivery |
| CRED | Credential (as in `AQS_TRAINING_CRED_REF`, a reference, never a real credential) |
| GHCP | GitHub Copilot |
| HITL | Human-in-the-Loop |
| ID | Identifier (e.g. correlation ID) |
| KT | Knowledge Transfer |
| M365 | Microsoft 365 |
| OpenAPI | Open Application Programming Interface specification (formerly Swagger) |
| PR | Pull Request |
| QA | Quality Assurance |
| TBD | To Be Determined |
| URI / URL | Uniform Resource Identifier / Uniform Resource Locator |
| 30/60/90 | The first 30, 60 and 90 days plan for a new joiner |
````
