"""Generate invented quotes (PDF), purchase requests and the solution file.

Run with: python -m quote_checker.generate_data
"""

import json
import random
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Spacer, Table

from quote_checker.models import (
    DeviationType,
    ExtraCost,
    PurchaseRequest,
    Quote,
    QuoteLine,
    RequestLine,
)

DATA_DIR = Path("data")
CENT = Decimal("0.01")
FIRST_NEEDED_BY = date(2027, 2, 1)
STYLES = getSampleStyleSheet()


@dataclass(frozen=True)
class Article:
    number: str
    description: str  # wording in our purchase request
    other_german: str  # wording of a supplier who omits article numbers
    english: str
    price: Decimal  # expected price for `price_per` units
    price_per: int
    unit: str


def article(no: str, desc: str, other: str, english: str, price: str,
            per: int = 1, unit: str = "Stück") -> Article:
    return Article(no, desc, other, english, Decimal(price), per, unit)


SMALL_PARTS = [
    article("NT-20110", "Sechskantschraube M8x40 verzinkt", "Schraube mit Sechskantkopf, M8, 40 mm lang, Zn", "Hex head bolt M8 x 40 mm, zinc plated", "14.50", 100),
    article("NT-20115", "Sechskantschraube M8x60 verzinkt", "Schraube mit Sechskantkopf, M8, 60 mm lang, Zn", "Hex head bolt M8 x 60 mm, zinc plated", "18.90", 100),
    article("NT-20230", "Unterlegscheibe M8 Edelstahl", "U-Scheibe rostfrei für M8", "Flat washer M8, stainless steel", "6.20", 100),
    article("NT-20340", "Sicherungsmutter M10", "Selbstsichernde Mutter, Gewinde M10", "Self-locking nut M10", "11.80", 100),
    article("NT-20450", "Kabelbinder 200 mm schwarz", "Schwarze Kabelstrapse, Länge 20 cm", "Cable ties 200 mm, black", "4.50", 100),
]
OTHER_PARTS = [
    article("NT-10204", "Rillenkugellager 6204 2RS", "Kugellager 20x47x14 mm, Typ 6204, beidseitig abgedichtet", "Deep groove ball bearing 6204, sealed both sides", "4.80"),
    article("NT-10205", "Rillenkugellager 6205 2RS", "Kugellager 25x52x15 mm, Typ 6205, beidseitig abgedichtet", "Deep groove ball bearing 6205, sealed both sides", "5.60"),
    article("NT-30120", "Keilriemen SPA 1250", "Schmalkeilriemen Profil SPA, 1250 mm", "Narrow V-belt SPA, length 1250 mm", "12.40"),
    article("NT-30410", "Hydraulikschlauch DN12", "Druckschlauch für Hydraulik, Nennweite 12", "Hydraulic hose DN12", "8.90", unit="Meter"),
    article("NT-40215", "Näherungsschalter induktiv M12", "Induktiver Sensor, Bauform M12", "Inductive proximity sensor M12", "23.50"),
    article("NT-40330", "Pneumatikzylinder 32x100", "Druckluftzylinder, Kolben 32 mm, Hub 100 mm", "Pneumatic cylinder, bore 32 mm, stroke 100 mm", "46.00"),
    article("NT-50110", "Schutzhandschuhe Größe 9", "Arbeitshandschuhe, Gr. 9 (L)", "Protective work gloves, size 9", "3.20", unit="Paar"),
    article("NT-50220", "Mehrzweckfett Kartusche 400 g", "Schmierfett universal, 400-g-Kartusche", "Multi-purpose grease, 400 g cartridge", "7.30"),
]
ARTICLES = {a.number: a for a in SMALL_PARTS + OTHER_PARTS}


# --- number, date and unit formats ---------------------------------------

def german_number(value: Decimal) -> str:
    return f"{value:,.2f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def plain_german_number(value: Decimal) -> str:
    return f"{value:.2f}".replace(".", ",")


def english_number(value: Decimal) -> str:
    return f"{value:,.2f}"


GERMAN_MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli",
                 "August", "September", "Oktober", "November", "Dezember"]
ENGLISH_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul",
                  "Aug", "Sep", "Oct", "Nov", "Dec"]


def long_german_date(day: date) -> str:
    return f"{day.day}. {GERMAN_MONTHS[day.month - 1]} {day.year}"


def english_date(day: date) -> str:
    return f"{day.day} {ENGLISH_MONTHS[day.month - 1]} {day.year}"


SHORT_UNITS = {"Stück": "Stk.", "Meter": "m", "Paar": "Paar"}
ENGLISH_UNITS = {"Stück": "pcs", "Meter": "m", "Paar": "pairs"}


# --- building requests and quotes ----------------------------------------

@dataclass(frozen=True)
class Supplier:
    name: str
    address: str
    language: str
    position_step: int
    extra_costs: tuple[str, ...]


SUPPLIERS = [
    Supplier("Beispiel Industriebedarf GmbH", "Musterweg 12, 12345 Musterstadt", "de", 10,
             ("Fracht und Verpackung", "Mindermengenzuschlag")),
    Supplier("Technikhandel Mustermann e.K.", "Beispielallee 3, 54321 Beispielhausen", "de", 1,
             ("Versandkostenpauschale", "Zuschlag für Kleinmengen")),
    Supplier("Fictional Parts Ltd.", "1 Sample Street, Exampletown", "en", 1,
             ("Freight and packaging", "Small order surcharge")),
]


def build_request(rng: random.Random, request_id: str) -> PurchaseRequest:
    articles = rng.sample(SMALL_PARTS, rng.randint(1, 2))
    articles += rng.sample(OTHER_PARTS, rng.randint(2, 3))
    rng.shuffle(articles)
    lines = [
        RequestLine(
            line_id=f"L{number}",
            article_no=item.number,
            description=item.description,
            quantity=random_quantity(rng, item),
            unit=item.unit,
            expected_unit_price=item.price / item.price_per,
            needed_by=FIRST_NEEDED_BY + timedelta(days=rng.randint(0, 40)),
        )
        for number, item in enumerate(articles, start=1)
    ]
    return PurchaseRequest(request_id=request_id, currency="EUR", lines=lines)


def random_quantity(rng: random.Random, item: Article) -> Decimal:
    # Multiples of 100 for small parts, so line totals are exact cents.
    return Decimal(rng.randint(3, 30) * (100 if item.price_per == 100 else 10))


def offered_price(rng: random.Random, item: Article, low: int, high: int) -> Decimal:
    """Expected price times low..high per mille, rounded to cents."""
    return (item.price * rng.randint(low, high) / 1000).quantize(CENT)


def build_quote_line(rng: random.Random, line: RequestLine, language: str,
                     show_article_no: bool, error: DeviationType | None) -> QuoteLine:
    item = ARTICLES[line.article_no]
    quantity = line.quantity
    price = offered_price(rng, item, 970, 1010)
    delivery: date | None = line.needed_by - timedelta(days=rng.randint(0, 10))
    if error == DeviationType.PRICE_HIGHER:
        price = offered_price(rng, item, 1040, 1150)
    elif error == DeviationType.QUANTITY_DIFFERENT:
        step = 100 if item.price_per == 100 else 10
        quantity += rng.choice([-2, -1, 1, 2]) * step
    elif error == DeviationType.DELIVERY_LATE:
        delivery = line.needed_by + timedelta(days=rng.randint(3, 14))
    elif error == DeviationType.MISSING_INFO:
        delivery = None
    return QuoteLine(
        position=None,
        article_no=item.number if show_article_no else None,
        description=describe(item, language, show_article_no),
        quantity=quantity,
        unit=item.unit,
        unit_price=price,
        price_per=item.price_per,
        delivery_date=delivery,
    )


def describe(item: Article, language: str, show_article_no: bool) -> str:
    if language == "en":
        return item.english
    return item.description if show_article_no else item.other_german


def unrequested_line(rng: random.Random, request: PurchaseRequest, language: str,
                     show_article_no: bool) -> QuoteLine:
    requested = {line.article_no for line in request.lines}
    item = rng.choice([a for a in ARTICLES.values() if a.number not in requested])
    template = RequestLine(
        line_id="none", article_no=item.number, description=item.description,
        quantity=random_quantity(rng, item), unit=item.unit,
        expected_unit_price=item.price / item.price_per,
        needed_by=request.lines[0].needed_by,
    )
    return build_quote_line(rng, template, language, show_article_no, None)


def net_total(lines: list[QuoteLine], extra_costs: list[ExtraCost]) -> Decimal:
    goods = sum((line_total(line) for line in lines), Decimal(0))
    return goods + sum((cost.amount for cost in extra_costs), Decimal(0))


def line_total(line: QuoteLine) -> Decimal:
    return (line.quantity * line.unit_price / line.price_per).quantize(CENT)


def build_quote(rng: random.Random, request: PurchaseRequest, supplier: Supplier,
                quote_no: str, show_article_no: bool,
                errors: list[DeviationType]) -> tuple[Quote, list[dict]]:
    """Build a quote containing the given errors, plus the matching solution."""
    # Every error gets its own request line, so errors never overlap.
    targets = dict(zip((line.line_id for line in rng.sample(request.lines, len(errors))), errors))
    solution: list[dict] = []
    lines: list[QuoteLine] = []
    line_errors = {
        DeviationType.PRICE_HIGHER, DeviationType.QUANTITY_DIFFERENT,
        DeviationType.DELIVERY_LATE, DeviationType.MISSING_INFO, DeviationType.MISSING_ITEM,
    }
    for line in request.lines:
        error = targets.get(line.line_id)
        if error in line_errors:
            solution.append({"type": error, "line_id": line.line_id, "position": None})
        if error != DeviationType.MISSING_ITEM:
            lines.append(build_quote_line(rng, line, supplier.language, show_article_no, error))

    extra_item = None
    if DeviationType.UNREQUESTED_ITEM in errors:
        extra_item = unrequested_line(rng, request, supplier.language, show_article_no)
        lines.append(extra_item)
    rng.shuffle(lines)
    for index, quote_line in enumerate(lines, start=1):
        quote_line.position = index * supplier.position_step
    if extra_item:
        solution.append({"type": DeviationType.UNREQUESTED_ITEM, "line_id": None,
                         "position": extra_item.position})

    extra_costs = []
    if DeviationType.EXTRA_COST in errors:
        amount = Decimal(rng.randint(150, 900)) / 10
        extra_costs.append(ExtraCost(description=rng.choice(supplier.extra_costs), amount=amount))
        solution.append({"type": DeviationType.EXTRA_COST, "line_id": None, "position": None})

    total = net_total(lines, extra_costs)
    if DeviationType.TOTAL_MISMATCH in errors:
        total += rng.choice([-1, 1]) * Decimal(rng.randint(1000, 9000)) / 100
        solution.append({"type": DeviationType.TOTAL_MISMATCH, "line_id": None, "position": None})

    quote = Quote(supplier=supplier.name, quote_no=quote_no, currency="EUR",
                  lines=lines, extra_costs=extra_costs, stated_total=total)
    return quote, solution


def distribute_errors(rng: random.Random, errors: list[DeviationType], quote_count: int,
                      clean_count: int) -> list[list[DeviationType]]:
    """Spread errors over the quotes. Clean quotes get none, no quote gets a type twice."""
    faulty = rng.sample(range(quote_count), quote_count - clean_count)
    while True:
        rng.shuffle(errors)
        result: list[list[DeviationType]] = [[] for _ in range(quote_count)]
        for index, error in enumerate(errors):
            result[faulty[index % len(faulty)]].append(error)
        if all(len(set(found)) == len(found) for found in result):
            return result


# --- PDF layouts ----------------------------------------------------------

def paragraph(text: str, style: str = "Normal") -> Paragraph:
    return Paragraph(text, STYLES[style])


def layout_german_table(quote: Quote, request_id: str) -> list[Flowable]:
    """Classic table. A separate column (PE) says how many units the price covers."""
    has_numbers = any(line.article_no for line in quote.lines)
    header = ["Pos.", "Art.-Nr.", "Bezeichnung", "Menge", "ME", "Preis", "PE", "Liefertermin", "Gesamt EUR"]
    widths = [11, 21, 47, 15, 12, 17, 10, 24, 24]
    rows = [header]
    for line in quote.lines:
        rows.append([
            str(line.position), line.article_no or "", paragraph(line.description),
            f"{line.quantity:,.0f}".replace(",", "."), SHORT_UNITS[line.unit],
            german_number(line.unit_price), str(line.price_per),
            line.delivery_date.strftime("%d.%m.%Y") if line.delivery_date else "auf Anfrage",
            german_number(line_total(line)),
        ])
    if not has_numbers:
        rows = [[row[0], *row[2:]] for row in rows]
        widths = [widths[0], widths[1] + widths[2], *widths[3:]]
    table = Table(rows, colWidths=[w * mm for w in widths], repeatRows=1)
    table.setStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
        ("FONTSIZE", (0, 0), (-1, -1), 8), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (-1, 0), (-1, -1), "RIGHT"),
    ])
    costs = [paragraph(f"{c.description}: {german_number(c.amount)} EUR") for c in quote.extra_costs]
    return [
        paragraph("Angebot", "Title"),
        paragraph(f"Angebotsnummer: {quote.quote_no}"),
        paragraph(f"Ihre Anfrage: {request_id}"), Spacer(1, 6 * mm),
        table, Spacer(1, 5 * mm), *costs,
        paragraph(f"<b>Nettosumme: {german_number(quote.stated_total)} EUR</b>"), Spacer(1, 5 * mm),
        paragraph("PE = Preiseinheit: Der Preis gilt für die angegebene Anzahl. "
                  "Alle Preise netto zuzüglich gesetzlicher Umsatzsteuer."),
    ]


def layout_german_blocks(quote: Quote, request_id: str) -> list[Flowable]:
    """Letter style: one text block per item, no table."""
    story: list[Flowable] = [
        paragraph(f"Unser Angebot Nr. {quote.quote_no}", "Heading1"),
        paragraph(f"zu Ihrer Anfrage {request_id}"), Spacer(1, 4 * mm),
        paragraph("Sehr geehrte Damen und Herren,"),
        paragraph("vielen Dank für Ihre Anfrage. Gerne bieten wir Ihnen an:"),
    ]
    for line in quote.lines:
        per = f"je 100 {line.unit}" if line.price_per == 100 else f"pro {line.unit}"
        story.append(paragraph(f"{line.position}. {line.description}", "Heading4"))
        if line.article_no:
            story.append(paragraph(f"Artikelnummer {line.article_no}"))
        story.append(paragraph(f"Menge: {line.quantity:.0f} {line.unit}, "
                               f"Preis: {plain_german_number(line.unit_price)} € {per}"))
        if line.delivery_date:
            story.append(paragraph(f"Lieferung bis {long_german_date(line.delivery_date)}"))
        story.append(paragraph(f"Positionswert: {plain_german_number(line_total(line))} €"))
    story.append(Spacer(1, 5 * mm))
    for cost in quote.extra_costs:
        story.append(paragraph(f"Zuzüglich {cost.description}: {plain_german_number(cost.amount)} €"))
    story.append(paragraph(f"<b>Gesamtbetrag netto: {plain_german_number(quote.stated_total)} €</b>"))
    story.append(paragraph("Die Umsatzsteuer wird gesondert berechnet."))
    return story


def layout_english_table(quote: Quote, request_id: str) -> list[Flowable]:
    """English table with another column order and number format."""
    rows = [["#", "Qty", "Description", "Delivery", "Unit price", "Amount (EUR)"]]
    for line in quote.lines:
        text = line.description
        if line.article_no:
            text += f"<br/>Your part no.: {line.article_no}"
        price = english_number(line.unit_price)
        if line.price_per == 100:
            price += " per 100"
        rows.append([
            str(line.position), f"{line.quantity:,.0f} {ENGLISH_UNITS[line.unit]}", paragraph(text),
            english_date(line.delivery_date) if line.delivery_date else "tbc",
            price, english_number(line_total(line)),
        ])
    table = Table(rows, colWidths=[w * mm for w in [9, 24, 68, 25, 29, 27]], repeatRows=1)
    table.setStyle([
        ("LINEBELOW", (0, 0), (-1, 0), 1, colors.black),
        ("LINEBELOW", (0, 1), (-1, -1), 0.25, colors.grey),
        ("FONTSIZE", (0, 0), (-1, -1), 9), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ALIGN", (-2, 0), (-1, -1), "RIGHT"),
    ])
    costs = [paragraph(f"{c.description}: EUR {english_number(c.amount)}") for c in quote.extra_costs]
    return [
        paragraph("QUOTATION", "Title"),
        paragraph(f"Quotation no. {quote.quote_no} | Your request: {request_id}"), Spacer(1, 6 * mm),
        table, Spacer(1, 5 * mm), *costs,
        paragraph(f"<b>Total net: EUR {english_number(quote.stated_total)}</b>"), Spacer(1, 5 * mm),
        paragraph("All prices are net and exclude VAT."),
    ]


LAYOUTS: list[Callable[[Quote, str], list[Flowable]]] = [
    layout_german_table, layout_german_blocks, layout_english_table,
]


def write_pdf(path: Path, supplier: Supplier, body: list[Flowable]) -> None:
    letterhead = [paragraph(f"<b>{supplier.name}</b>"), paragraph(supplier.address), Spacer(1, 8 * mm)]
    # invariant=1 leaves out the creation time, so the same data gives the same file.
    document = SimpleDocTemplate(str(path), pagesize=A4, invariant=1, title="Quote",
                                 leftMargin=14 * mm, rightMargin=14 * mm)
    document.build(letterhead + body)


# --- data sets ------------------------------------------------------------

def generate_set(name: str, seed: int, quote_count: int, clean_count: int,
                 errors: list[DeviationType]) -> None:
    rng = random.Random(seed)
    folder = DATA_DIR / name
    (folder / "quotes").mkdir(parents=True, exist_ok=True)
    (folder / "requests").mkdir(parents=True, exist_ok=True)
    truth: dict[str, list[dict]] = {}
    for index, quote_errors in enumerate(distribute_errors(rng, errors, quote_count, clean_count)):
        key = f"{name}-{index + 1:02d}"
        supplier = SUPPLIERS[index % 3]
        request = build_request(rng, f"PR-{key}")
        quote, truth[key] = build_quote(
            rng, request, supplier, quote_no=f"{rng.randint(10000, 99999)}",
            show_article_no=index % 4 != 1, errors=quote_errors,
        )
        write_pdf(folder / "quotes" / f"{key}.pdf", supplier,
                  LAYOUTS[index % 3](quote, request.request_id))
        (folder / "requests" / f"{key}.json").write_text(
            request.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
    (folder / "truth.json").write_text(
        json.dumps(truth, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"{name}: {quote_count} quotes, {len(errors)} errors, {clean_count} without errors")


def main() -> None:
    every_type = list(DeviationType)
    generate_set("dev", seed=1, quote_count=5, clean_count=1, errors=every_type.copy())
    generate_set("test", seed=2, quote_count=10, clean_count=2, errors=every_type + [
        DeviationType.PRICE_HIGHER, DeviationType.QUANTITY_DIFFERENT,
        DeviationType.DELIVERY_LATE, DeviationType.MISSING_ITEM,
    ])


if __name__ == "__main__":
    main()
