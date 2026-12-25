from datetime import date
from decimal import Decimal

import pytest

from quote_checker import cli, mail_check
from quote_checker.check import CheckResult
from quote_checker.llm import LLMError
from quote_checker.mail_check import Review, check_mail, find_unknown_values
from quote_checker.models import PurchaseRequest, Quote, RequestLine

REQUEST = PurchaseRequest(request_id="PR-7", currency="EUR", lines=[
    RequestLine(line_id="L1", article_no="NT-1", description="Schraube M8x40", quantity=Decimal(2000),
                unit="Stück", expected_unit_price=Decimal("0.145"), needed_by=date(2027, 2, 1)),
])
QUOTE = Quote(supplier="S", quote_no="55", currency="EUR", lines=[], extra_costs=[], stated_total=None)
RESULT = CheckResult(deviations=[], warnings=[])
TEXT = "Angebot 55, Preis 16,37 je 100, Summe 1.327,40, Lieferung 13.02.2027"


def find(mail: str) -> list[str]:
    return find_unknown_values(mail, REQUEST, QUOTE, RESULT, TEXT)


@pytest.mark.parametrize("mail", [
    "1. Angebot 55: 16,37 € je 100 Stück, gesamt 1327,40 €.",
    "2.000 Stück NT-1, Schraube M8x40, zu PR-7",
    "Delivery on 13 Feb 2027, 2,000 pcs, EUR 1,327.40",
    "Lieferung am 13. Februar 2027",
])
def test_known_values_are_fine(mail: str) -> None:
    assert find(mail) == []


@pytest.mark.parametrize("mail", [
    "Antwort bis 22.01.2027",  # invented
    "Antwort bis 22. Januar 2027",
    "Wir brauchen es am 01.02.2027",  # internal: needed-by date
    "Wir erwarten 14,50 € je 100 Stück",  # internal: expected price
    "Exempla Antriebstechnik GmbH ist günstiger",  # internal: other supplier
])
def test_invented_and_internal_values_are_found(mail: str) -> None:
    assert len(find(mail)) == 1


def test_corrected_mail_is_checked_again(monkeypatch: pytest.MonkeyPatch) -> None:
    review = Review(problems=["Invented date"], corrected_mail="Antwort bis 23.01.2027")
    monkeypatch.setattr(mail_check, "ask_llm", lambda *args, **kwargs: review)
    checked = check_mail("Antwort bis 22.01.2027", REQUEST, QUOTE, RESULT, TEXT)
    assert checked.corrected == ["Invented date"]
    assert checked.warnings == ["date 2027-01-23 is not in the quote"]


def test_failed_review_keeps_the_draft_and_warns(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: object, **kwargs: object) -> Review:
        raise LLMError("refusal")

    monkeypatch.setattr(mail_check, "ask_llm", fail)
    checked = check_mail("Hallo", REQUEST, QUOTE, RESULT, TEXT)
    assert checked.mail == "Hallo" and checked.warnings == ["Not proofread: refusal"]


def test_person_takes_over_when_the_agent_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: object) -> None:
        raise LLMError("no recommendation within 8 steps")

    monkeypatch.setattr(cli, "clarify", fail)
    cli.use_agent(REQUEST, QUOTE, RESULT, TEXT)  # returns, so the decision is still asked
