"""Data models shared by all steps."""

from datetime import date
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel


class RequestLine(BaseModel):
    line_id: str
    article_no: str
    description: str
    quantity: Decimal
    unit: str
    expected_unit_price: Decimal
    needed_by: date


class PurchaseRequest(BaseModel):
    request_id: str
    currency: str
    lines: list[RequestLine]


class QuoteLine(BaseModel):
    """One offered item. None means: not stated in the document."""

    position: int | None
    article_no: str | None
    description: str
    quantity: Decimal | None
    unit: str | None
    unit_price: Decimal | None
    price_per: int | None  # unit_price applies to this many units, 1 or 100
    delivery_date: date | None


class ExtraCost(BaseModel):
    description: str
    amount: Decimal


class Quote(BaseModel):
    supplier: str | None
    quote_no: str | None
    currency: str | None
    lines: list[QuoteLine]
    extra_costs: list[ExtraCost]
    stated_total: Decimal | None  # net total


class DeviationType(StrEnum):
    PRICE_HIGHER = "PRICE_HIGHER"
    QUANTITY_DIFFERENT = "QUANTITY_DIFFERENT"
    DELIVERY_LATE = "DELIVERY_LATE"
    MISSING_ITEM = "MISSING_ITEM"
    UNREQUESTED_ITEM = "UNREQUESTED_ITEM"
    EXTRA_COST = "EXTRA_COST"
    TOTAL_MISMATCH = "TOTAL_MISMATCH"
    MISSING_INFO = "MISSING_INFO"


class Deviation(BaseModel):
    type: DeviationType
    line_id: str | None  # line of the purchase request
    position: int | None  # quote position, for items nobody requested
    expected: str | None
    found: str | None
    message: str
