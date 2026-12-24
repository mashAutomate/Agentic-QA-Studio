import pytest

from aqs_runner.core.events import EventLog
from aqs_runner.core.ports import SecretError
from aqs_runner.providers.narration.file import FileNarrationProvider
from aqs_runner.providers.secrets.env import EnvSecretsProvider, variable_name


def test_secret_reference_maps_to_an_environment_variable_name():
    assert variable_name("training-password") == "AQS_SECRET_TRAINING_PASSWORD"


def test_secret_is_read_from_the_environment(monkeypatch):
    monkeypatch.setenv("AQS_SECRET_TRAINING_PASSWORD", "value-for-test")
    assert EnvSecretsProvider().get("training-password") == "value-for-test"


def test_missing_secret_error_names_the_variable_but_no_value(monkeypatch):
    monkeypatch.delenv("AQS_SECRET_TRAINING_PASSWORD", raising=False)
    with pytest.raises(SecretError) as info:
        EnvSecretsProvider().get("training-password")
    assert "AQS_SECRET_TRAINING_PASSWORD" in str(info.value)
    assert info.value.ref == "training-password"


def test_empty_secret_counts_as_missing(monkeypatch):
    monkeypatch.setenv("AQS_SECRET_X", "")
    with pytest.raises(SecretError):
        EnvSecretsProvider().get("x")


@pytest.mark.parametrize("ref", ["has space", "../x", "a;b", "", "x" * 101])
def test_invalid_secret_references_are_refused(ref):
    with pytest.raises(SecretError):
        EnvSecretsProvider().get(ref)


def test_narration_is_read_from_the_app_folder(tmp_path):
    (tmp_path / "myapp").mkdir()
    (tmp_path / "myapp" / "step-01.md").write_text("  Hello there.\n", encoding="utf-8")
    assert FileNarrationProvider(tmp_path).get("myapp", "step-01") == "Hello there."


def test_missing_or_empty_narration_is_none(tmp_path):
    (tmp_path / "myapp").mkdir()
    (tmp_path / "myapp" / "step-02.md").write_text("\n", encoding="utf-8")
    provider = FileNarrationProvider(tmp_path)
    assert provider.get("myapp", "step-01") is None
    assert provider.get("myapp", "step-02") is None
    assert provider.get("otherapp", "step-01") is None


@pytest.mark.parametrize("app_id, step_id", [("..", "step-01"), ("myapp", "../secret"), ("MyApp", "step-01"),
                                              ("myapp", "step-1"), ("my/app", "step-01")])
def test_narration_ids_cannot_escape_the_folder(tmp_path, app_id, step_id):
    (tmp_path.parent / "secret.md").write_text("do not read", encoding="utf-8")
    assert FileNarrationProvider(tmp_path).get(app_id, step_id) is None


def test_events_carry_correlation_id_and_timestamp(tmp_path):
    log = EventLog("abc-123", tmp_path / "events.jsonl")
    log.emit("tour.started", appId="x")
    log.emit("step.completed", stepId="step-01")
    lines = (tmp_path / "events.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert all('"correlationId": "abc-123"' in line and '"timestamp"' in line for line in lines)
    assert [e["event"] for e in log.events] == ["tour.started", "step.completed"]


def test_events_generate_a_correlation_id_when_none_is_given():
    assert len(EventLog().correlation_id) == 36
