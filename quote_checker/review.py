"""Step 5: a person decides, and the decision is written to a log."""

from datetime import datetime
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel

from quote_checker.check import CheckResult
from quote_checker.models import Deviation, PurchaseRequest, Quote

DECISIONS_FILE = Path("out/decisions.jsonl")


class Verdict(StrEnum):
    APPROVED = "approved"
    REJECTED = "rejected"
    QUESTION = "question_to_supplier"


ANSWERS = {"a": Verdict.APPROVED, "r": Verdict.REJECTED, "q": Verdict.QUESTION}


class Decision(BaseModel):
    time: datetime
    request_id: str
    supplier: str | None
    quote_no: str | None
    verdict: Verdict
    reason: str
    deviations: list[Deviation]  # what the person saw when deciding
    warnings: list[str]


def review(request: PurchaseRequest, quote: Quote, result: CheckResult) -> Decision:
    """Ask for a decision and log it. Nothing is ever approved without an answer."""
    verdict = ask_verdict()
    decision = Decision(
        time=datetime.now().astimezone(),
        request_id=request.request_id, supplier=quote.supplier, quote_no=quote.quote_no,
        verdict=verdict, reason=ask_reason(),
        deviations=result.deviations, warnings=result.warnings,
    )
    save_decision(decision)
    return decision


def ask_verdict() -> Verdict:
    while True:
        answer = input("\nDecision: [a]pprove, [r]eject, [q]uestion to supplier: ").strip().lower()
        if answer in ANSWERS:
            return ANSWERS[answer]
        print("Please type a, r or q.")


def ask_reason() -> str:
    while True:
        reason = input("Reason: ").strip()
        if reason:
            return reason
        print("Please give a reason.")


def save_decision(decision: Decision) -> None:
    """Append one line. Earlier decisions are never changed."""
    DECISIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with DECISIONS_FILE.open("a", encoding="utf-8", newline="\n") as file:
        file.write(decision.model_dump_json() + "\n")
