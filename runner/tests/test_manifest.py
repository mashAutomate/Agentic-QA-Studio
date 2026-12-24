import json
import shutil
from pathlib import Path

import pytest
from pydantic import ValidationError

from aqs_runner import __main__ as entry
from aqs_runner.core import manifest as manifest_module
from aqs_runner.core.manifest import ManifestError, find_schema, load_manifest

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = REPO_ROOT / "contracts" / "schemas" / "examples" / "kt-manifest.sampleapp.json"


@pytest.fixture
def verified_dir(tmp_path: Path) -> Path:
    d = tmp_path / "products" / "pathfinder" / "02-app-kt" / "verified" / "manifests"
    d.mkdir(parents=True)
    return d


@pytest.fixture
def good(verified_dir: Path) -> Path:
    target = verified_dir / "kt-manifest.sampleapp.json"
    shutil.copy(EXAMPLE, target)
    return target


def edit(path: Path, change) -> None:
    doc = json.loads(path.read_text(encoding="utf-8"))
    change(doc)
    path.write_text(json.dumps(doc), encoding="utf-8")


def problems_of(path: Path, **kwargs) -> list[str]:
    with pytest.raises(ManifestError) as info:
        load_manifest(path, **kwargs)
    return info.value.problems


def test_schema_is_found_automatically():
    assert find_schema() is not None


def test_valid_manifest_loads_into_typed_object(good):
    m = load_manifest(good)
    assert m.app_id == "sampleapp"
    assert m.manifest_version == "0.1.0"
    assert len(m.steps) == 5
    assert m.steps[0].action == "navigate" and m.steps[0].path == "/login"
    typed = m.steps[2]
    assert typed.input is not None and typed.input.secret_ref == "training-user"
    assert typed.target is not None
    assert typed.target.primary.by == "id" and typed.target.fallback[0].by == "name"
    assert m.steps[3].timeout_seconds == 15


def test_loaded_manifest_is_immutable(good):
    m = load_manifest(good)
    with pytest.raises(ValidationError):
        m.title = "changed"  # type: ignore[misc]


def test_missing_file(verified_dir):
    assert problems_of(verified_dir / "kt-manifest.nothing.json") == ["file not found"]


def test_unverified_location_is_refused(tmp_path):
    other = tmp_path / "somewhere"
    other.mkdir()
    target = other / "kt-manifest.sampleapp.json"
    shutil.copy(EXAMPLE, target)
    assert "verified/" in problems_of(target)[0]


def test_ai_generated_location_is_refused(tmp_path):
    d = tmp_path / "02-app-kt" / "ai-generated"
    d.mkdir(parents=True)
    target = d / "kt-manifest.sampleapp.json"
    shutil.copy(EXAMPLE, target)
    assert "ai-generated" in problems_of(target)[0]


def test_ai_generated_inside_verified_path_is_still_refused(tmp_path):
    d = tmp_path / "verified" / "ai-generated"
    d.mkdir(parents=True)
    target = d / "kt-manifest.sampleapp.json"
    shutil.copy(EXAMPLE, target)
    assert "ai-generated" in problems_of(target)[0]


def test_allow_unverified_skips_only_the_location_rule(tmp_path):
    target = tmp_path / "kt-manifest.sampleapp.json"
    shutil.copy(EXAMPLE, target)
    assert load_manifest(target, require_verified=False).app_id == "sampleapp"


def test_invalid_json_reports_line_and_column(verified_dir):
    target = verified_dir / "kt-manifest.sampleapp.json"
    target.write_text('{\n  "appId": \n}', encoding="utf-8")
    message = problems_of(target)[0]
    assert "not valid JSON" in message and "line 3" in message


def test_all_schema_problems_are_reported_together(good):
    def break_two_things(doc):
        doc["appId"] = "Bad App"
        doc["steps"][3].pop("fallbackMessage")

    edit(good, break_two_things)
    problems = problems_of(good)
    assert any(p.startswith("appId:") for p in problems)
    assert any(p.startswith("steps.3:") and "fallbackMessage" in p for p in problems)


def test_code_field_is_rejected(good):
    edit(good, lambda d: d["steps"][3].update(script="alert(1)"))
    assert any("script" in p for p in problems_of(good))


def test_file_name_must_match_app_id(verified_dir):
    target = verified_dir / "kt-manifest.other.json"
    shutil.copy(EXAMPLE, target)
    assert any("kt-manifest.sampleapp.json" in p for p in problems_of(target))


def test_duplicate_step_ids_rejected(good):
    edit(good, lambda d: d["steps"][1].update(id="step-01"))
    assert "duplicate step id: step-01" in problems_of(good)


def test_missing_schema_gives_clear_error(good, tmp_path):
    problems = problems_of(good, schema_path=tmp_path / "nope.json")
    assert "schema file" in problems[0]


def test_bom_encoded_file_is_accepted(verified_dir):
    target = verified_dir / "kt-manifest.sampleapp.json"
    target.write_bytes(b"\xef\xbb\xbf" + EXAMPLE.read_bytes())
    assert load_manifest(target).app_id == "sampleapp"


def test_loader_never_executes_anything(good, monkeypatch):
    import subprocess

    def boom(*args, **kwargs):
        raise AssertionError("loading must not run subprocesses")

    monkeypatch.setattr(subprocess, "run", boom)
    monkeypatch.setattr(subprocess, "Popen", boom)
    load_manifest(good)


# --- command line ---------------------------------------------------------------------------------

def test_cli_validate_ok(good, capsys):
    assert entry.main(["validate", str(good)]) == 0
    assert "Manifest OK: sampleapp v0.1.0, 5 step(s)." in capsys.readouterr().out


def test_cli_validate_fails_with_message(good, capsys):
    edit(good, lambda d: d.update(appId="Bad App"))
    assert entry.main(["validate", str(good)]) == 1
    assert "appId" in capsys.readouterr().err


def test_cli_validate_refuses_unverified_unless_allowed(tmp_path, capsys):
    target = tmp_path / "kt-manifest.sampleapp.json"
    shutil.copy(EXAMPLE, target)
    assert entry.main(["validate", str(target)]) == 1
    assert "verified/" in capsys.readouterr().err
    assert entry.main(["validate", str(target), "--allow-unverified"]) == 0


def test_cli_validate_needs_no_browser(good, monkeypatch, capsys):
    from aqs_runner.core import preflight

    monkeypatch.setattr(preflight, "find_browser", lambda: None)
    assert entry.main(["validate", str(good)]) == 0


def test_module_exposes_models():
    assert manifest_module.Manifest and manifest_module.Step
