"""Step 4: compare the matched quote with the purchase request. No LLM in here."""

from decimal import ROUND_HALF_UP, Decimal

from pydantic import BaseModel

from quote_checker.match import MatchResult
from quote_checker.models import (
    Deviation,
    DeviationType,
    PurchaseRequest,
    Quote,
    QuoteLine,
    RequestLine,
)

PRICE_TOLERANCE = Decimal("0.02")
CENT = Decimal("0.01")
UNIT_NAMES = {
    "stück": "piece", "stk": "piece", "st": "piece", "pcs": "piece", "pc": "piece",
    "piece": "piece", "pieces": "piece",
    "meter": "meter", "m": "meter", "metre": "meter", "metres": "meter", "meters": "meter",
    "paar": "pair", "pair": "pair", "pairs": "pair",
}


class CheckResult(BaseModel):
    deviations: list[Deviation]
    warnings: list[str]  # things a person has to look at, but no proven deviation


def check_quote(request: PurchaseRequest, quote: Quote, matching: MatchResult) -> CheckResult:
    requested = {line.line_id: line for line in request.lines}
    same_currency = quote.currency is None or quote.currency == request.currency
    found: list[Deviation | None] = []
    warnings: list[str] = []
    if not same_currency:
        warnings.append(f"Currency differs: requested {request.currency}, offered {quote.currency}. "
                        "Prices were not compared.")

    for match in matching.matches:
        line, offered = requested[match.line_id], quote.lines[match.item]
        found += [check_missing_info(line, offered), check_delivery_late(line, offered)]
        if offered.unit and not same_unit(line.unit, offered.unit):
            warnings.append(f"{line.line_id}: unit differs, requested {line.unit}, offered "
                            f"{offered.unit}. Quantity and price were not compared.")
            continue
        found.append(check_quantity_different(line, offered))
        if same_currency:
            found.append(check_price_higher(line, offered))

    found += [missing_item(requested[line_id]) for line_id in matching.missing_line_ids]
    found += [unrequested_item(quote.lines[item]) for item in matching.unrequested_items]
    found += check_extra_costs(quote)
    found += [check_missing_quote_info(quote), check_total(quote)]
    if quote.stated_total is not None and calculated_total(quote) is None:
        warnings.append("The total could not be checked, because a price or quantity is missing.")
    warnings += matching_warnings(quote, matching)
    return CheckResult(deviations=[entry for entry in found if entry], warnings=warnings)


# --- rules for one matched line -------------------------------------------

def check_price_higher(line: RequestLine, offered: QuoteLine) -> Deviation | None:
    """Exactly 2 % more is still allowed."""
    if offered.unit_price is None or not offered.price_per:
        return None
    price = offered.unit_price / offered.price_per
    if price <= line.expected_unit_price * (1 + PRICE_TOLERANCE):
        return None
    percent = (price / line.expected_unit_price - 1) * 100
    return Deviation(
        type=DeviationType.PRICE_HIGHER, line_id=line.line_id, position=offered.position,
        expected=str(line.expected_unit_price), found=str(price),
        message=f"{line.description}: price per unit is {percent:.1f} % higher",
    )


def check_quantity_different(line: RequestLine, offered: QuoteLine) -> Deviation | None:
    if offered.quantity is None or offered.quantity == line.quantity:
        return None
    return Deviation(
        type=DeviationType.QUANTITY_DIFFERENT, line_id=line.line_id, position=offered.position,
        expected=str(line.quantity), found=str(offered.quantity),
        message=f"{line.description}: offered quantity differs",
    )


def check_delivery_late(line: RequestLine, offered: QuoteLine) -> Deviation | None:
    """Report a delivery after the needed-by date. The needed-by date itself is fine."""
    if offered.delivery_date is None or offered.delivery_date <= line.needed_by:
        return None
    return Deviation(
        type=DeviationType.DELIVERY_LATE, line_id=line.line_id, position=offered.position, 
        expected=str(line.needed_by), found=str(offered.delivery_date),
        message=f"{line.description}: delivery date is too late",
    )


def check_missing_info(line: RequestLine, offered: QuoteLine) -> Deviation | None:
    values = {
        "quantity": offered.quantity, "unit": offered.unit, "unit price": offered.unit_price,
        "price unit": offered.price_per, "delivery date": offered.delivery_date,
    }
    missing = [name for name, value in values.items() if not value]
    if not missing:
        return None
    return Deviation(
        type=DeviationType.MISSING_INFO, line_id=line.line_id, position=offered.position,
        expected=", ".join(missing), found=None,
        message=f"{line.description}: not stated: {', '.join(missing)}",
    )


# --- rules for the whole quote --------------------------------------------

def missing_item(line: RequestLine) -> Deviation:
    return Deviation(
        type=DeviationType.MISSING_ITEM, line_id=line.line_id, position=None,
        expected=line.description, found=None, message=f"{line.description}: not offered",
    )


def unrequested_item(offered: QuoteLine) -> Deviation:
    return Deviation(
        type=DeviationType.UNREQUESTED_ITEM, line_id=None, position=offered.position,
        expected=None, found=offered.description,
        message=f"{offered.description}: nobody requested this",
    )


def check_extra_costs(quote: Quote) -> list[Deviation]:
    return [
        Deviation(
            type=DeviationType.EXTRA_COST, line_id=None, position=None, expected=None,
            found=f"{cost.amount:.2f}", message=f"Extra cost: {cost.description}",
        )
        for cost in quote.extra_costs if cost.amount > 0
    ]


def check_missing_quote_info(quote: Quote) -> Deviation | None:
    values = {"currency": quote.currency, "net total": quote.stated_total}
    missing = [name for name, value in values.items() if value is None]
    if not missing:
        return None
    return Deviation(
        type=DeviationType.MISSING_INFO, line_id=None, position=None,
        expected=", ".join(missing), found=None, message=f"Quote: not stated: {', '.join(missing)}",
    )


def check_total(quote: Quote) -> Deviation | None:
    total = calculated_total(quote)
    if total is None or quote.stated_total is None or total == quote.stated_total:
        return None
    return Deviation(
        type=DeviationType.TOTAL_MISMATCH, line_id=None, position=None,
        expected=str(total), found=f"{quote.stated_total:.2f}",
        message=f"Stated total is off by {quote.stated_total - total:+.2f}",
    )


# --- helpers --------------------------------------------------------------

def calculated_total(quote: Quote) -> Decimal | None:
    """Sum of all lines and extra costs. None if a needed value is missing."""
    total = sum((cost.amount for cost in quote.extra_costs), Decimal(0))
    for line in quote.lines:
        if line.quantity is None or line.unit_price is None or not line.price_per:
            return None
        amount = line.quantity * line.unit_price / line.price_per
        total += amount.quantize(CENT, rounding=ROUND_HALF_UP)
    return total.quantize(CENT)


def same_unit(first: str, second: str) -> bool:
    return normalize_unit(first) == normalize_unit(second)


def normalize_unit(unit: str) -> str:
    cleaned = unit.strip().rstrip(".").lower()
    return UNIT_NAMES.get(cleaned, cleaned)


def matching_warnings(quote: Quote, matching: MatchResult) -> list[str]:
    warnings = [
        f"Position {quote.lines[entry.item].position}, {quote.lines[entry.item].description}: "
        f"unclear which line it belongs to. {entry.reason}"
        for entry in matching.uncertain
    ]
    return warnings + [f"{line_id}: maybe missing in the quote" for line_id in matching.unclear_line_ids]
