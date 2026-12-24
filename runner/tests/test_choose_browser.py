import urllib.request

import pytest

from aqs_runner import __main__ as entry
from aqs_runner.core import preflight
from aqs_runner.core.browser import BrowserError, choose_browser
from aqs_runner.core.demo_site import start_demo_site

BOTH = {"edge": "edge.exe", "chrome": "chrome.exe"}


@pytest.fixture(autouse=True)
def no_browser_setting(monkeypatch):
    monkeypatch.delenv("AQS_BROWSER", raising=False)


class Script:
    """Stands in for the person at the keyboard."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.prompts = []
        self.said = []

    def ask(self, prompt):
        self.prompts.append(prompt)
        if not self.answers:
            raise EOFError
        return self.answers.pop(0)

    def say(self, text):
        self.said.append(text)


def test_asks_when_both_installed_nothing_set_and_a_person_is_there():
    script = Script("2")
    assert choose_browser(found=BOTH, interactive=True, ask=script.ask, say=script.say) == "chrome"
    assert len(script.prompts) == 1
    assert any("Edge" in line for line in script.said) and any("Chrome" in line for line in script.said)


def test_answer_one_is_edge_and_names_work():
    assert choose_browser(found=BOTH, interactive=True, ask=Script("1").ask, say=Script().say) == "edge"
    assert choose_browser(found=BOTH, interactive=True, ask=Script("  Chrome ").ask, say=Script().say) == "chrome"


def test_bad_answers_are_retried_then_accepted():
    script = Script("9", "firefox", "1")
    assert choose_browser(found=BOTH, interactive=True, ask=script.ask, say=script.say) == "edge"
    assert len(script.prompts) == 3


def test_three_bad_answers_give_a_clear_error():
    with pytest.raises(BrowserError, match="AQS_BROWSER"):
        choose_browser(found=BOTH, interactive=True, ask=Script("x", "y", "z").ask, say=Script().say)


def test_no_answer_at_all_gives_a_clear_error():
    with pytest.raises(BrowserError, match="no browser was chosen"):
        choose_browser(found=BOTH, interactive=True, ask=Script().ask, say=Script().say)


def test_never_asks_without_a_person():
    script = Script("2")
    assert choose_browser(found=BOTH, interactive=False, ask=script.ask, say=script.say) == "edge"
    assert script.prompts == []


def test_never_asks_when_only_one_browser_is_installed():
    script = Script("1")
    assert choose_browser(found={"chrome": "c.exe"}, interactive=True, ask=script.ask, say=script.say) == "chrome"
    assert script.prompts == []


def test_explicit_choice_skips_the_question():
    script = Script("1")
    assert choose_browser("chrome", found=BOTH, interactive=True, ask=script.ask, say=script.say) == "chrome"
    assert script.prompts == []


def test_environment_setting_skips_the_question(monkeypatch):
    monkeypatch.setenv("AQS_BROWSER", "chrome")
    script = Script("1")
    assert choose_browser(found=BOTH, interactive=True, ask=script.ask, say=script.say) == "chrome"
    assert script.prompts == []


def test_auto_setting_skips_the_question_and_prefers_edge():
    script = Script("2")
    assert choose_browser("auto", found=BOTH, interactive=True, ask=script.ask, say=script.say) == "edge"
    assert script.prompts == []


def test_nothing_installed_fails_without_asking():
    script = Script("1")
    with pytest.raises(BrowserError, match="no Edge or Chrome"):
        choose_browser(found={}, interactive=True, ask=script.ask, say=script.say)
    assert script.prompts == []


def test_explicit_choice_that_is_not_installed_fails():
    with pytest.raises(BrowserError, match="not installed"):
        choose_browser("edge", found={"chrome": "c.exe"}, interactive=True)


# --- demo page and the open command --------------------------------------------------------------

def test_demo_site_serves_the_page_and_stops():
    base_url, stop = start_demo_site()
    try:
        body = urllib.request.urlopen(base_url + "/anything", timeout=5).read().decode()
        assert "AQS demo page" in body
    finally:
        stop()


def test_open_requires_demo_or_base_url(capsys):
    with pytest.raises(SystemExit) as info:
        entry.main(["open"])
    assert info.value.code == 2


@pytest.mark.parametrize("base_url, path", [
    ("http://127.0.0.1:1", "//evil.example.invalid"),
    ("http://127.0.0.1:1", "https://evil.example.invalid"),
    ("not-a-url", "/ok"),
])
def test_open_refuses_bad_input_before_any_browser_starts(monkeypatch, capsys, base_url, path):
    started = []
    monkeypatch.setattr("aqs_runner.core.browser.create_driver", lambda *a, **k: started.append(1))
    monkeypatch.setattr("aqs_runner.core.browser.choose_browser", lambda *a, **k: started.append(1))
    code = entry.main(["open", "--base-url", base_url, "--path", path, "--headless", "--seconds", "0"])
    assert code == 1
    assert started == []
    assert "Cannot open the page" in capsys.readouterr().err


@pytest.mark.browser
@pytest.mark.parametrize("name", ["edge", "chrome"])
def test_open_command_runs_in_a_real_browser(name, capsys):
    if name not in preflight.find_browsers():
        pytest.skip(f"{name} is not installed on this machine")
    code = entry.main(["open", "--demo", "--browser", name, "--headless", "--seconds", "0"])
    captured = capsys.readouterr()
    out = captured.out
    assert code == 0, captured.err
    assert f"in {name}" in out and "Page title: AQS demo page" in out
