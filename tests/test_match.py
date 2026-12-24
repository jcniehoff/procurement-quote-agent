"""These tests never call the API: the answer of the LLM is replaced by a fixed one."""

from datetime import date
from decimal import Decimal

from quote_checker.match import Choice, MatchResult, match_quote
from quote_checker.models import PurchaseRequest, Quote, QuoteLine, RequestLine


def make_request(*article_nos: str) -> PurchaseRequest:
    lines = [
        RequestLine(line_id=f"L{i}", article_no=no, description=no, quantity=Decimal(1),
                    unit="Stück", expected_unit_price=Decimal(1), needed_by=date(2027, 2, 1))
        for i, no in enumerate(article_nos, start=1)
    ]
    return PurchaseRequest(request_id="PR-1", currency="EUR", lines=lines)


def make_quote(*article_nos: str | None) -> Quote:
    lines = [
        QuoteLine(position=i, article_no=no, description="item", quantity=Decimal(1),
                  unit="Stück", unit_price=Decimal(1), price_per=1, delivery_date=None)
        for i, no in enumerate(article_nos, start=1)
    ]
    return Quote(supplier=None, quote_no=None, currency="EUR", lines=lines,
                 extra_costs=[], stated_total=None)


def run(request: PurchaseRequest, quote: Quote, *answers: tuple[int, str, str | None]) -> MatchResult:
    choices = [Choice(item=i, reason="test", status=status, line_id=line_id)
               for i, status, line_id in answers]
    return match_quote(request, quote, ask=lambda items, lines: choices)


def pairs(result: MatchResult) -> set[tuple[int, str]]:
    return {(match.item, match.line_id) for match in result.matches}


def fail_if_asked(items: object, lines: object) -> list[Choice]:
    raise AssertionError("The LLM must not be asked")


def test_article_numbers_need_no_llm() -> None:
    result = match_quote(make_request("A", "B"), make_quote("b ", "A"), ask=fail_if_asked)
    assert pairs(result) == {(0, "L2"), (1, "L1")}


def test_missing_and_unrequested_without_llm() -> None:
    missing = match_quote(make_request("A", "B"), make_quote("A"), ask=fail_if_asked)
    assert missing.missing_line_ids == ["L2"]
    extra = match_quote(make_request("A"), make_quote("A", "X"), ask=fail_if_asked)
    assert extra.unrequested_items == [1]


def test_llm_is_asked_only_about_the_rest() -> None:
    def ask(items: dict[int, QuoteLine], lines: list[RequestLine]) -> list[Choice]:
        assert list(items) == [1]
        assert [line.line_id for line in lines] == ["L2"]
        return [Choice(item=1, reason="same", status="match", line_id="L2")]

    result = match_quote(make_request("A", "B"), make_quote("A", None), ask=ask)
    assert pairs(result) == {(0, "L1"), (1, "L2")}


def test_no_match_gives_missing_and_unrequested() -> None:
    result = run(make_request("A"), make_quote(None), (0, "no_match", None))
    assert result.unrequested_items == [0]
    assert result.missing_line_ids == ["L1"]


def test_invented_line_id_is_uncertain() -> None:
    result = run(make_request("A"), make_quote(None), (0, "match", "L99"))
    assert result.matches == []
    assert [entry.item for entry in result.uncertain] == [0]


def test_line_id_used_twice_is_uncertain() -> None:
    result = run(make_request("A", "B"), make_quote(None, None),
                 (0, "match", "L1"), (1, "match", "L1"))
    assert result.matches == []
    assert [entry.item for entry in result.uncertain] == [0, 1]
    assert result.missing_line_ids == ["L2"]


def test_forgotten_item_is_uncertain() -> None:
    result = run(make_request("A"), make_quote(None))
    assert [entry.item for entry in result.uncertain] == [0]


def test_uncertain_is_neither_missing_nor_unrequested() -> None:
    result = run(make_request("A"), make_quote(None), (0, "uncertain", "L1"))
    assert result.unrequested_items == []
    assert result.missing_line_ids == []
    assert result.unclear_line_ids == ["L1"]
    assert len(result.uncertain) == 1


def test_uncertain_without_guess_makes_all_open_lines_unclear() -> None:
    result = run(make_request("A", "B"), make_quote(None), (0, "uncertain", None))
    assert result.missing_line_ids == []
    assert result.unclear_line_ids == ["L1", "L2"]
