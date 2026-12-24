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
