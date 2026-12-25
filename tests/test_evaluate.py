from quote_checker.check import CheckResult
from quote_checker.evaluate import compare
from quote_checker.models import Deviation, DeviationType


def reported(kind: DeviationType, line_id: str | None, position: int | None) -> Deviation:
    return Deviation(type=kind, line_id=line_id, position=position, expected=None, found=None, message="")


def test_a_hit_needs_type_and_place() -> None:
    truth = [
        {"type": "PRICE_HIGHER", "line_id": "L1", "position": None},
        {"type": "DELIVERY_LATE", "line_id": "L2", "position": None},
        {"type": "UNREQUESTED_ITEM", "line_id": None, "position": 3},
    ]
    result = CheckResult(warnings=[], deviations=[
        reported(DeviationType.PRICE_HIGHER, "L1", 5),  # hit
        reported(DeviationType.DELIVERY_LATE, "L3", 6),  # right type, wrong line
        reported(DeviationType.UNREQUESTED_ITEM, None, 3),  # hit
    ])
    score = compare("q", truth, result)
    assert score.found == [("PRICE_HIGHER", "L1"), ("UNREQUESTED_ITEM", "pos 3")]
    assert score.missed == [("DELIVERY_LATE", "L2")]
    assert score.false_alarms == [("DELIVERY_LATE", "L3")]


def test_clean_quote_without_reports() -> None:
    score = compare("q", [], CheckResult(deviations=[], warnings=[]))
    assert (score.found, score.missed, score.false_alarms) == ([], [], [])
