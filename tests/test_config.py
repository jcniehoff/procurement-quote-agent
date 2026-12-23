import pytest

from quote_checker.config import get_model


def test_default_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("QUOTE_CHECKER_MODEL", raising=False)
    assert get_model() == "claude-haiku-5-5"


def test_allowed_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QUOTE_CHECKER_MODEL", "claude-haiku-5-5")
    assert get_model() == "claude-haiku-5-5"


@pytest.mark.parametrize("name", ["claude-opus-5-6", "claude-haiku-4-5", "claude-haiku-5-5-x", ""])
def test_other_model_stops(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setenv("QUOTE_CHECKER_MODEL", name)
    with pytest.raises(SystemExit, match="only 'claude-haiku-5-5' is allowed"):
        get_model()
