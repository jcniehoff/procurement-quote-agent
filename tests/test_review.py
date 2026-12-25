import json
from pathlib import Path

import pytest

from quote_checker import review
from quote_checker.check import CheckResult
from quote_checker.models import PurchaseRequest, Quote

REQUEST = PurchaseRequest(request_id="PR-1", currency="EUR", lines=[])
QUOTE = Quote(supplier="S", quote_no="1", currency="EUR", lines=[], extra_costs=[], stated_total=None)
CLEAN = CheckResult(deviations=[], warnings=[])


@pytest.fixture
def log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "decisions.jsonl"
    monkeypatch.setattr(review, "DECISIONS_FILE", path)
    return path


def type_answers(monkeypatch: pytest.MonkeyPatch, *answers: str) -> None:
    """Simulate the keyboard. After the last answer the input ends."""
    remaining = iter(answers)

    def fake_input(prompt: str) -> str:
        try:
            return next(remaining)
        except StopIteration:
            raise EOFError from None

    monkeypatch.setattr("builtins.input", fake_input)


def test_decisions_are_appended(log: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    type_answers(monkeypatch, "r", "zu spät", "A", "ok")
    review.review(REQUEST, QUOTE, CLEAN)
    review.review(REQUEST, QUOTE, CLEAN)
    entries = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert [(e["verdict"], e["reason"]) for e in entries] == [("rejected", "zu spät"), ("approved", "ok")]
    assert entries[0]["time"] and entries[0]["request_id"] == "PR-1"


def test_asks_again_after_invalid_answers(log: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    type_answers(monkeypatch, "", "yes", "q", "  ", "Termin?")
    decision = review.review(REQUEST, QUOTE, CLEAN)
    assert decision.verdict == review.Verdict.QUESTION and decision.reason == "Termin?"


@pytest.mark.parametrize("answers", [[], ["a"]])
def test_no_answer_saves_nothing(log: Path, monkeypatch: pytest.MonkeyPatch, answers: list[str]) -> None:
    type_answers(monkeypatch, *answers)
    with pytest.raises(EOFError):
        review.review(REQUEST, QUOTE, CLEAN)
    assert not log.exists()
