"""Command line interface.

Run with: python -m quote_checker.cli check <quote.pdf>
"""

import argparse
from pathlib import Path

from rich.console import Console
from rich.markup import escape
from rich.table import Table

from quote_checker.check import CheckResult, check_quote
from quote_checker.extract import ExtractionError, extract_quote
from quote_checker.llm import LLMError
from quote_checker.match import load_request, match_quote

console = Console()


def show_result(result: CheckResult) -> None:
    if result.deviations:
        table = Table(title=f"{len(result.deviations)} deviation(s)")
        for column in ["Type", "Line", "Pos", "Expected", "Found", "Message"]:
            table.add_column(column)
        for entry in result.deviations:
            values = [entry.type.value, entry.line_id, entry.position,
                      entry.expected, entry.found, entry.message]
            table.add_row(*["-" if value is None else escape(str(value)) for value in values])
        console.print(table)
    else:
        console.print("No deviations found.")
    for warning in result.warnings:
        console.print(f"PLEASE CHECK: {escape(warning)}")


def check(path: Path) -> None:
    quote = extract_quote(path)
    request = load_request(path)
    console.print(f"\nQuote {quote.quote_no} from {quote.supplier} for {request.request_id}")
    show_result(check_quote(request, quote, match_quote(request, quote)))


def main() -> None:
    parser = argparse.ArgumentParser(prog="quote_checker")
    commands = parser.add_subparsers(dest="command", required=True)
    check_command = commands.add_parser("check", help="compare a quote with its purchase request")
    check_command.add_argument("quote", type=Path, help="path of the PDF")
    arguments = parser.parse_args()
    try:
        check(arguments.quote)
    except (ExtractionError, LLMError, FileNotFoundError) as error:
        raise SystemExit(f"Error: {error}")


if __name__ == "__main__":
    main()
