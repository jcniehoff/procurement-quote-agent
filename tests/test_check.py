from datetime import date
from decimal import Decimal

import pytest

from quote_checker import check
from quote_checker.match import Match, MatchResult, Uncertain
from quote_checker.models import (
    Deviation,
    DeviationType,
    ExtraCost,
    PurchaseRequest,
    Quote,
    QuoteLine,
    RequestLine,
)

LINE = RequestLine(line_id="L1", article_no="A", description="Bolt", quantity=Decimal(200),
                   unit="Stück", expected_unit_price=Decimal("0.50"), needed_by=date(2027, 2, 1))


def offer(**changes: object) -> QuoteLine:
    """A quote line that fits LINE, except for the given changes."""
    values: dict[str, object] = {
        "position": 1, "article_no": "A", "description": "Bolt", "quantity": Decimal(200),
        "unit": "Stk.", "unit_price": Decimal("0.50"), "price_per": 1,
        "delivery_date": date(2027, 2, 1),
    }
    return QuoteLine(**(values | changes))


def make_quote(*lines: QuoteLine, total: str | None = "100.00", currency: str | None = "EUR",
               costs: tuple[str, ...] = ()) -> Quote:
    return Quote(supplier="S", quote_no="1", currency=currency, lines=list(lines),
                 extra_costs=[ExtraCost(description="Freight", amount=Decimal(c)) for c in costs],
                 stated_total=None if total is None else Decimal(total))


# --- PRICE_HIGHER ---

@pytest.mark.parametrize(("price", "per", "is_deviation"), [
    ("0.50", 1, False),
    ("0.51", 1, False),  # exactly 2 % more is allowed
    ("0.5101", 1, True),
    ("0.40", 1, False),  # cheaper is fine
    ("51.00", 100, False),  # price per 100: exactly 2 % more
    ("51.01", 100, True),
])
def test_price_higher(price: str, per: int, is_deviation: bool) -> None:
    result = check.check_price_higher(LINE, offer(unit_price=Decimal(price), price_per=per))
    assert (result is not None) == is_deviation


@pytest.mark.parametrize("changes", [{"unit_price": None}, {"price_per": None}, {"price_per": 0}])
def test_price_without_needed_values(changes: dict[str, object]) -> None:
    assert check.check_price_higher(LINE, offer(**changes)) is None


# --- QUANTITY_DIFFERENT ---

@pytest.mark.parametrize(("quantity", "is_deviation"), [("200", False), ("199", True), ("201", True)])
def test_quantity(quantity: str, is_deviation: bool) -> None:
    result = check.check_quantity_different(LINE, offer(quantity=Decimal(quantity)))
    assert (result is not None) == is_deviation


# --- DELIVERY_LATE, written by Jan ---

def test_delivery_late_one_day() -> None:
    result = check.check_delivery_late(LINE, offer(delivery_date=date(2027, 2, 2)))
    assert result is not None
    assert result.type == DeviationType.DELIVERY_LATE
    assert result.line_id == "L1"
    assert result.position == 1
    assert result.expected == "2027-02-01"
    assert result.found == "2027-02-02"


def test_delivery_late_not_on_needed_by_date() -> None:
    assert check.check_delivery_late(LINE, offer(delivery_date=date(2027, 2, 1))) is None


def test_delivery_late_not_when_early() -> None:
    assert check.check_delivery_late(LINE, offer(delivery_date=date(2027, 1, 15))) is None


def test_delivery_late_not_without_date() -> None:
    assert check.check_delivery_late(LINE, offer(delivery_date=None)) is None


# --- MISSING_INFO ---

@pytest.mark.parametrize("field", ["quantity", "unit", "unit_price", "price_per", "delivery_date"])
def test_missing_info(field: str) -> None:
    result = check.check_missing_info(LINE, offer(**{field: None}))
    assert result is not None and result.type == DeviationType.MISSING_INFO


def test_no_missing_info() -> None:
    assert check.check_missing_info(LINE, offer()) is None
    assert check.check_missing_quote_info(make_quote(offer())) is None


def test_missing_quote_info() -> None:
    assert check.check_missing_quote_info(make_quote(offer(), total=None)) is not None
    assert check.check_missing_quote_info(make_quote(offer(), currency=None)) is not None


# --- EXTRA_COST and TOTAL_MISMATCH ---

def test_extra_cost() -> None:
    assert check.check_extra_costs(make_quote(offer())) == []
    assert check.check_extra_costs(make_quote(offer(), costs=("0.00",))) == []
    assert len(check.check_extra_costs(make_quote(offer(), costs=("15.00", "9.90")))) == 2


@pytest.mark.parametrize(("total", "is_deviation"), [("115.00", False), ("115.01", True), ("100.00", True)])
def test_total_includes_extra_costs(total: str, is_deviation: bool) -> None:
    result = check.check_total(make_quote(offer(), total=total, costs=("15.00",)))
    assert (result is not None) == is_deviation


def test_total_uses_price_per_100() -> None:
    line = offer(unit_price=Decimal("50.00"), price_per=100)
    assert check.check_total(make_quote(line)) is None


# --- the whole quote ---

@pytest.fixture
def no_delivery_check(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep these tests independent of the delivery rule, which has its own tests."""
    monkeypatch.setattr(check, "check_delivery_late", lambda line, offered: None)


def run(quote: Quote, **matching: list) -> check.CheckResult:
    values: dict[str, list] = {
        "matches": [Match(item=0, line_id="L1", method="article_no")], "uncertain": [],
        "unrequested_items": [], "missing_line_ids": [], "unclear_line_ids": [],
    }
    request = PurchaseRequest(request_id="PR-1", currency="EUR", lines=[LINE])
    return check.check_quote(request, quote, MatchResult(**(values | matching)))


def types(deviations: list[Deviation]) -> list[str]:
    return [entry.type.value for entry in deviations]


@pytest.mark.usefixtures("no_delivery_check")
def test_clean_quote() -> None:
    result = run(make_quote(offer()))
    assert result.deviations == [] and result.warnings == []


@pytest.mark.usefixtures("no_delivery_check")
def test_missing_and_unrequested_item() -> None:
    result = run(make_quote(offer()), matches=[], unrequested_items=[0], missing_line_ids=["L1"])
    assert types(result.deviations) == ["MISSING_ITEM", "UNREQUESTED_ITEM"]


@pytest.mark.usefixtures("no_delivery_check")
def test_uncertain_match_is_only_a_warning() -> None:
    uncertain = [Uncertain(item=0, line_id="L1", reason="size missing")]
    result = run(make_quote(offer()), matches=[], uncertain=uncertain, unclear_line_ids=["L1"])
    assert result.deviations == [] and len(result.warnings) == 2


@pytest.mark.usefixtures("no_delivery_check")
def test_other_currency_warns_and_skips_the_price() -> None:
    line = offer(unit_price=Decimal("5.00"))
    result = run(make_quote(line, total="1000.00", currency="USD"))
    assert result.deviations == [] and len(result.warnings) == 1


@pytest.mark.usefixtures("no_delivery_check")
def test_other_unit_warns_and_skips_quantity_and_price() -> None:
    line = offer(unit="Karton", quantity=Decimal(2), unit_price=Decimal("50.00"))
    result = run(make_quote(line))
    assert result.deviations == [] and len(result.warnings) == 1
