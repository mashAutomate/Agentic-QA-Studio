import pytest

from aqs_runner import __main__ as entry
from aqs_runner.core import preflight
from aqs_runner.core.preflight import PreflightError, ensure_ready, run_preflight


def browser_ok() -> str:
    return "browser.exe"


def test_ready_machine_has_no_problems():
    assert run_preflight(browser_finder=browser_ok) == []


def test_old_python_is_reported():
    problems = run_preflight(python_version=(3, 11), browser_finder=browser_ok)
    assert [p.check for p in problems] == ["Python"]
    assert "3.11" in problems[0].detail and "3.12" in problems[0].detail


def test_newer_python_is_accepted():
    assert run_preflight(python_version=(3, 14), browser_finder=browser_ok) == []


def test_missing_package_is_reported():
    problems = run_preflight(packages=["definitely-not-a-real-package-xyz"], browser_finder=browser_ok)
    assert [p.check for p in problems] == ["Package definitely-not-a-real-package-xyz"]


def test_missing_browser_is_reported():
    problems = run_preflight(browser_finder=lambda: None)
    assert [p.check for p in problems] == ["Browser"]


def test_all_problems_listed_together():
    problems = run_preflight(python_version=(3, 11), packages=["nope-xyz"], browser_finder=lambda: None)
    assert len(problems) == 3


def test_ensure_ready_raises_with_fix_hint():
    with pytest.raises(PreflightError) as info:
        ensure_ready(browser_finder=lambda: None)
    message = str(info.value)
    assert "Nothing was started" in message
    assert preflight.FIX_HINT in message


def test_ensure_ready_passes_quietly():
    ensure_ready(browser_finder=browser_ok)


def test_preflight_never_installs(monkeypatch):
    """The check must not shell out or touch pip."""
    import subprocess

    def boom(*args, **kwargs):
        raise AssertionError("preflight must not run subprocesses")

    monkeypatch.setattr(subprocess, "run", boom)
    monkeypatch.setattr(subprocess, "Popen", boom)
    run_preflight(packages=["nope-xyz"], browser_finder=lambda: None)


def test_main_returns_1_and_prints_to_stderr_when_not_ready(monkeypatch, capsys):
    monkeypatch.setattr(preflight, "find_browser", lambda: None)
    assert entry.main([]) == 1
    captured = capsys.readouterr()
    assert "Runner preflight failed" in captured.err
    assert captured.out == ""


def test_main_returns_0_when_ready(monkeypatch, capsys):
    monkeypatch.setattr(preflight, "find_browser", browser_ok)
    assert entry.main([]) == 0
    assert "Preflight OK" in capsys.readouterr().out
