"""Run a verified manifest step by step in a visible browser.

Rules (from the project instructions):
  - Only data-driven steps from the manifest run. Nothing generated is ever executed.
  - Selectors: try the primary, then each fallback. If none work, narrate the step's fallback
    message, log the failure and CONTINUE with the next step. A tour never crashes on a step.
  - Highlighting is an injected overlay (see overlay.py), never an edit of the app's elements.
  - Secrets come from the secrets provider; they are typed into the page but never printed or logged.
  - Every event carries the correlation ID (see events.py).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as expected
from selenium.webdriver.support.ui import Select, WebDriverWait

from aqs_runner.core import overlay
from aqs_runner.core.actions import ActionError, navigate
from aqs_runner.core.events import EventLog
from aqs_runner.core.manifest import Manifest, Step, Target
from aqs_runner.core.ports import NarrationProvider, SecretError, SecretsProvider

DEFAULT_TIMEOUT = 10  # seconds to wait for the primary selector
FALLBACK_WAIT = 3     # seconds to wait for each fallback selector

COMPLETED = "completed"
COMPLETED_WITH_FALLBACK = "completed_with_fallback"
FAILED = "failed"

_BY = {
    "css": By.CSS_SELECTOR,
    "xpath": By.XPATH,
    "id": By.ID,
    "name": By.NAME,
    "link_text": By.LINK_TEXT,
}


@dataclass(frozen=True)
class StepResult:
    step_id: str
    action: str
    status: str
    detail: str = ""
    selector_used: str = ""


def _locate(driver, target: Target, timeout: int):
    """Return (element, 'primary' | 'fallback[n]'), or (None, '') if nothing is found."""
    attempts = [("primary", target.primary)] + [
        (f"fallback[{index}]", selector) for index, selector in enumerate(target.fallback)
    ]
    for label, selector in attempts:
        wait = timeout if label == "primary" else min(timeout, FALLBACK_WAIT)
        try:
            element = WebDriverWait(driver, wait).until(
                expected.visibility_of_element_located((_BY[selector.by], selector.value)))
            return element, label
        except TimeoutException:
            continue
    return None, ""


def run_tour(
    manifest: Manifest,
    driver,
    *,
    base_url: str,
    secrets: SecretsProvider,
    narration: NarrationProvider,
    events: EventLog,
    pause: float = 0.0,
    say: Callable[[str], None] = print,
    browser: str | None = None,
) -> list[StepResult]:
    """Run every step of `manifest`. Returns one StepResult per step, in order."""
    events.emit("tour.started", appId=manifest.app_id, manifestVersion=manifest.manifest_version,
                stepCount=len(manifest.steps), browser=browser)
    results: list[StepResult] = []
    for step in manifest.steps:
        result = _run_step(manifest, step, driver, base_url, secrets, narration, events, pause, say)
        results.append(result)
        say(f"  {step.id} {step.action}: {result.status}" + (f" ({result.detail})" if result.detail else ""))

    overlay_cleanup(driver)
    events.emit(
        "tour.completed", appId=manifest.app_id, manifestVersion=manifest.manifest_version,
        completed=sum(r.status == COMPLETED for r in results),
        completedWithFallback=sum(r.status == COMPLETED_WITH_FALLBACK for r in results),
        failed=sum(r.status == FAILED for r in results))
    return results


def overlay_cleanup(driver) -> None:
    try:
        overlay.clear_highlight(driver)
    except WebDriverException:
        pass


def _run_step(manifest, step: Step, driver, base_url, secrets, narration, events, pause, say) -> StepResult:
    common = {"appId": manifest.app_id, "stepId": step.id, "action": step.action}
    text = narration.get(manifest.app_id, step.id)

    def fail(reason: str) -> StepResult:
        events.emit("step.failed", **common, reason=reason)
        return StepResult(step.id, step.action, FAILED, reason)

    try:
        if step.action == "navigate":
            assert step.path is not None  # guaranteed by the schema
            navigate(driver, base_url, step.path)
            _show(driver, text, say, step.id)
            events.emit("step.completed", **common, selectorUsed="")
            return StepResult(step.id, step.action, COMPLETED)

        assert step.target is not None  # guaranteed by the schema for every other action
        timeout = step.timeout_seconds or DEFAULT_TIMEOUT
        element, used = _locate(driver, step.target, timeout)
        if element is None:
            _show(driver, step.fallback_message, say, step.id)
            return fail("target not found with the primary or any fallback selector")

        _show(driver, text, say, step.id)
        overlay.highlight(driver, element)
        if pause > 0:
            time.sleep(pause)

        if step.action == "type":
            assert step.input is not None
            value = step.input.text if step.input.text is not None else secrets.get(step.input.secret_ref or "")
            element.clear()
            element.send_keys(value)
        elif step.action == "click":
            element.click()
        elif step.action == "select":
            Select(element).select_by_visible_text(step.option or "")
        # wait_for, assert_visible and highlight need nothing more: the element is visible.

        if used != "primary":
            events.emit("step.selector_fallback", **common, selectorUsed=used)
        events.emit("step.completed", **common, selectorUsed=used)
        return StepResult(step.id, step.action, COMPLETED if used == "primary" else COMPLETED_WITH_FALLBACK,
                          selector_used=used)

    except SecretError as exc:
        _show(driver, step.fallback_message, say, step.id)
        return fail(f"secret '{exc.ref}' is not available")
    except (ActionError, WebDriverException) as exc:
        _show(driver, step.fallback_message, say, step.id)
        return fail(type(exc).__name__)


def _show(driver, text: str | None, say: Callable[[str], None], step_id: str) -> None:
    """Print the text and show it in the on-page banner. A page that cannot show it is not an error."""
    if text:
        say(f"[{step_id}] {text}")
    try:
        overlay.show_narration(driver, text)
    except WebDriverException:
        pass
