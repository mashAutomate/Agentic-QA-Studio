"""Whole-tour tests. They drive a real headless browser against the built-in demo site."""

import json
from pathlib import Path

import pytest
from selenium.webdriver.support.ui import Select

from aqs_runner import __main__ as entry
from aqs_runner.core import preflight
from aqs_runner.core.browser import create_driver
from aqs_runner.core.demo_site import start_demo_site
from aqs_runner.core.events import EventLog
from aqs_runner.core.manifest import Manifest, load_manifest
from aqs_runner.core.tour import COMPLETED, COMPLETED_WITH_FALLBACK, FAILED, run_tour
from aqs_runner.providers.secrets.env import EnvSecretsProvider

pytestmark = pytest.mark.browser

DEMO = Path(__file__).resolve().parents[1] / "demo" / "verified" / "manifests" / "kt-manifest.demoapp.json"
SECRET_VALUE = "S3cr3t-VALUE-for-test"


class DictNarration:
    def __init__(self, texts=None):
        self.texts = texts or {}

    def get(self, app_id, step_id):
        return self.texts.get(step_id)


@pytest.fixture(scope="module")
def browser_name():
    found = preflight.find_browsers()
    if not found:
        pytest.skip("no browser installed on this machine")
    return "chrome" if "chrome" in found else next(iter(found))


@pytest.fixture(scope="module")
def site():
    base_url, stop = start_demo_site()
    yield base_url
    stop()


@pytest.fixture(scope="module")
def driver(browser_name):
    # One browser for the whole module (faster). Every test starts with a navigate step, so the
    # page state of an earlier test never leaks into the next one.
    d = create_driver(browser_name, headless=True)
    yield d
    d.quit()


@pytest.fixture(autouse=True)
def secret(monkeypatch):
    monkeypatch.setenv("AQS_SECRET_TRAINING_PASSWORD", SECRET_VALUE)


def manifest_of(*steps) -> Manifest:
    return Manifest.model_validate({
        "schemaVersion": "1.0", "appId": "testapp", "manifestVersion": "1.0.0", "title": "t",
        "steps": [{"id": f"step-{i:02d}", **step} for i, step in enumerate(steps, start=1)]})


def target(primary, *fallbacks):
    return {"primary": {"by": primary[0], "value": primary[1]},
            "fallback": [{"by": b, "value": v} for b, v in fallbacks]}


def go(manifest, driver, site, narration=None, events=None, said=None):
    events = events or EventLog()
    results = run_tour(manifest, driver, base_url=site, secrets=EnvSecretsProvider(),
                       narration=narration or DictNarration(), events=events, say=(said.append if said is not None else print))
    return results, events


NAVIGATE = {"action": "navigate", "path": "/login"}


def test_demo_tour_runs_end_to_end_with_one_fallback(driver, site):
    results, events = go(load_manifest(DEMO), driver, site)
    assert [r.status for r in results] == [COMPLETED, COMPLETED, COMPLETED_WITH_FALLBACK,
                                           COMPLETED, COMPLETED, COMPLETED]
    assert driver.title == "AQS demo - dashboard"
    names = [e["event"] for e in events.events]
    assert names[0] == "tour.started" and names[-1] == "tour.completed"
    assert names.count("step.selector_fallback") == 1
    assert events.events[-1]["failed"] == 0 and events.events[-1]["completedWithFallback"] == 1


def test_all_events_share_one_correlation_id(driver, site):
    _, events = go(load_manifest(DEMO), driver, site, events=EventLog("corr-42"))
    assert {e["correlationId"] for e in events.events} == {"corr-42"}


def test_secret_is_typed_but_never_logged_or_printed(driver, site, capsys):
    said: list[str] = []
    manifest = manifest_of(NAVIGATE, {"action": "type", "target": target(("id", "password")),
                                      "input": {"secretRef": "training-password"}, "fallbackMessage": "m"})
    results, events = go(manifest, driver, site, said=said)
    assert results[-1].status == COMPLETED
    assert driver.find_element("id", "password").get_attribute("value") == SECRET_VALUE
    everything = json.dumps(events.events) + "\n".join(said) + capsys.readouterr().out + capsys.readouterr().err
    assert SECRET_VALUE not in everything


def test_missing_secret_fails_that_step_and_the_tour_continues(driver, site, monkeypatch):
    monkeypatch.delenv("AQS_SECRET_TRAINING_PASSWORD")
    manifest = manifest_of(
        NAVIGATE,
        {"action": "type", "target": target(("id", "password")), "input": {"secretRef": "training-password"},
         "fallbackMessage": "Type your password."},
        {"action": "highlight", "target": target(("id", "username")), "fallbackMessage": "m"})
    said: list[str] = []
    results, _ = go(manifest, driver, site, said=said)
    assert [r.status for r in results] == [COMPLETED, FAILED, COMPLETED]
    assert "training-password" in results[1].detail and "AQS_SECRET" not in results[1].detail
    assert "[step-02] Type your password." in said


def test_missing_element_narrates_the_fallback_message_and_the_tour_goes_on(driver, site):
    said: list[str] = []
    manifest = manifest_of(
        NAVIGATE,
        {"action": "click", "target": target(("id", "nope"), ("css", ".also-nope")),
         "fallbackMessage": "Look for the Help link.", "timeoutSeconds": 1},
        {"action": "highlight", "target": target(("id", "username")), "fallbackMessage": "m"})
    results, events = go(manifest, driver, site, said=said)
    assert [r.status for r in results] == [COMPLETED, FAILED, COMPLETED]
    assert "[step-02] Look for the Help link." in said
    failure = next(e for e in events.events if e["event"] == "step.failed")
    assert failure["stepId"] == "step-02" and "not found" in failure["reason"]
    assert events.events[-1]["failed"] == 1


def test_assert_visible_on_a_missing_element_is_a_failed_step_not_a_crash(driver, site):
    manifest = manifest_of(NAVIGATE, {"action": "assert_visible", "target": target(("css", "h1.dashboard-title")),
                                      "fallbackMessage": "Not signed in yet.", "timeoutSeconds": 1})
    results, _ = go(manifest, driver, site)
    assert results[-1].status == FAILED


def test_navigate_to_unsafe_path_is_a_failed_step(driver, site):
    manifest = Manifest.model_construct(  # bypasses the schema on purpose: the tour must still refuse
        schema_version="1.0", app_id="testapp", manifest_version="1.0.0", title="t", description="",
        steps=manifest_of({"action": "navigate", "path": "//evil.example.invalid/x"}).steps)
    results, _ = go(manifest, driver, site)
    assert results[0].status == FAILED


def test_narration_shows_in_the_banner_and_is_printed(driver, site):
    said: list[str] = []
    manifest = manifest_of(NAVIGATE, {"action": "highlight", "target": target(("id", "username")), "fallbackMessage": "m"})
    narration = DictNarration({"step-02": "This is the username box."})
    go(manifest, driver, site, narration=narration, said=said)
    assert driver.find_element("id", "aqs-narration").text == "This is the username box."
    assert "[step-02] This is the username box." in said


def test_highlight_is_an_overlay_and_the_apps_own_element_is_untouched(driver, site):
    manifest = manifest_of(NAVIGATE, {"action": "highlight", "target": target(("id", "username")), "fallbackMessage": "m"})
    go(manifest, driver, site, narration=DictNarration({"step-02": "Look here."}))
    # the tour clears the highlight at the end; run one more highlight without the cleanup to inspect it
    from aqs_runner.core import overlay
    username = driver.find_element("id", "username")
    overlay.highlight(driver, username)
    box = driver.find_element("id", "aqs-highlight")
    assert box.is_displayed()
    assert username.get_attribute("style") in (None, "")  # the app's element was not edited
    assert username.get_attribute("outerHTML") == '<input id="username" name="username" type="text">'


def test_select_chooses_the_option_by_visible_text(driver, site):
    manifest = manifest_of(NAVIGATE, {"action": "select", "target": target(("id", "role")),
                                      "option": "Admin", "fallbackMessage": "m"})
    results, _ = go(manifest, driver, site)
    assert results[-1].status == COMPLETED
    assert Select(driver.find_element("id", "role")).first_selected_option.text == "Admin"


def test_wait_for_and_click_move_the_app_forward(driver, site):
    manifest = manifest_of(NAVIGATE, {"action": "wait_for", "target": target(("css", "button[type='submit']")),
                                      "fallbackMessage": "m"},
                           {"action": "click", "target": target(("css", "button[type='submit']")), "fallbackMessage": "m"},
                           {"action": "assert_visible", "target": target(("css", "h1.dashboard-title")),
                            "fallbackMessage": "m", "timeoutSeconds": 5})
    results, _ = go(manifest, driver, site)
    assert [r.status for r in results] == [COMPLETED] * 4


# --- command line ---------------------------------------------------------------------------------

def test_run_command_end_to_end(browser_name, capsys, tmp_path):
    events_file = tmp_path / "events.jsonl"
    code = entry.main(["run", str(DEMO), "--demo", "--browser", browser_name, "--headless", "--pace", "0",
                       "--seconds", "0", "--events-file", str(events_file), "--correlation-id", "cli-1"])
    out = capsys.readouterr().out
    assert code == 0
    assert "Tour finished: 6 of 6 step(s) completed, 0 failed." in out
    assert "Correlation ID: cli-1" in out
    assert "[step-01] Welcome!" in out  # narration came from the demo narration folder
    assert SECRET_VALUE not in out
    lines = [json.loads(line) for line in events_file.read_text(encoding="utf-8").splitlines()]
    assert {line["correlationId"] for line in lines} == {"cli-1"}


def test_run_command_exits_1_when_a_step_fails(browser_name, capsys, monkeypatch):
    monkeypatch.delenv("AQS_SECRET_TRAINING_PASSWORD")
    code = entry.main(["run", str(DEMO), "--demo", "--browser", browser_name, "--headless", "--pace", "0",
                       "--seconds", "0"])
    out = capsys.readouterr().out
    assert code == 1
    assert "step-04 type: failed" in out and "5 of 6 step(s) completed, 1 failed" in out


def test_run_command_refuses_unverified_manifests(tmp_path, capsys):
    unverified = tmp_path / "kt-manifest.demoapp.json"
    unverified.write_text(DEMO.read_text(encoding="utf-8"), encoding="utf-8")
    code = entry.main(["run", str(unverified), "--demo", "--headless"])
    assert code == 1
    assert "verified/" in capsys.readouterr().err


def test_run_command_has_no_override_for_the_verified_rule(capsys):
    with pytest.raises(SystemExit) as info:
        entry.main(["run", str(DEMO), "--demo", "--allow-unverified"])
    assert info.value.code == 2
