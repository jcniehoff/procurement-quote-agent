"""Measure how many built-in errors are found. The only code that reads truth.json.

Run with: python -m quote_checker.evaluate test
"""

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from rich.console import Console
from rich.table import Table

from quote_checker.check import CheckResult, check_quote
from quote_checker.extract import ExtractionError, extract_quote
from quote_checker.llm import LLMError
from quote_checker.match import load_request, match_quote

DATA_DIR = Path("data")

# Type and place of an error, for example ("PRICE_HIGHER", "L2") or ("UNREQUESTED_ITEM", "pos 3").
Finding = tuple[str, str]


@dataclass(frozen=True)
class Score:
    quote: str
    found: list[Finding]
    missed: list[Finding]
    false_alarms: list[Finding]
    warnings: list[str]


def finding(entry: dict) -> Finding:
    if entry["line_id"]:
        return entry["type"], entry["line_id"]
    if entry["position"] is not None:
        return entry["type"], f"pos {entry['position']}"
    return entry["type"], "quote"


def compare(quote: str, truth: list[dict], result: CheckResult) -> Score:
    expected = {finding(entry) for entry in truth}
    reported = {finding(entry.model_dump(mode="json")) for entry in result.deviations}
    return Score(
        quote=quote, found=sorted(expected & reported), missed=sorted(expected - reported),
        false_alarms=sorted(reported - expected), warnings=result.warnings,
    )


def run_checker(path: Path) -> CheckResult:
    """A quote that cannot be processed counts as: nothing found."""
    try:
        quote, request = extract_quote(path), load_request(path)
        return check_quote(request, quote, match_quote(request, quote))
    except (ExtractionError, LLMError) as error:
        return CheckResult(deviations=[], warnings=[f"FAILED: {error}"])


def evaluate(name: str) -> list[Score]:
    folder = DATA_DIR / name
    paths = sorted((folder / "quotes").glob("*.pdf"))
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(run_checker, paths))
    truth = json.loads((folder / "truth.json").read_text(encoding="utf-8"))
    return [compare(path.stem, truth[path.stem], result) for path, result in zip(paths, results)]


def show_scores(scores: list[Score]) -> None:
    def text(findings: list[Finding]) -> str:
        return "\n".join(f"{kind} ({place})" for kind, place in findings) or "-"

    table = Table(show_lines=True)
    for column in ["Quote", "Found", "Missed", "False alarms", "Please check"]:
        table.add_column(column)
    for score in scores:
        table.add_row(score.quote, text(score.found), text(score.missed),
                      text(score.false_alarms), "\n".join(score.warnings) or "-")
    found = sum(len(score.found) for score in scores)
    missed = sum(len(score.missed) for score in scores)
    console = Console()
    console.print(table)
    console.print(f"Found errors: {found} of {found + missed}")
    console.print(f"Missed errors: {missed}")
    console.print(f"False alarms: {sum(len(score.false_alarms) for score in scores)}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="evaluate")
    parser.add_argument("dataset", choices=["dev", "test"])
    show_scores(evaluate(parser.parse_args().dataset))


if __name__ == "__main__":
    main()
