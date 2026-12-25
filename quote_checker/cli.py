"""Command line interface.

Run with: python -m quote_checker.cli check <quote.pdf>
"""

import argparse
import sys
from pathlib import Path

from rich.console import Console
from rich.markup import escape
from rich.table import Table

from quote_checker.agent import AgentRun, clarify
from quote_checker.check import CheckResult, check_quote
from quote_checker.extract import ExtractionError, extract_quote, read_pdf_text
from quote_checker.llm import LLMError
from quote_checker.mail_check import CheckedMail, check_mail
from quote_checker.match import load_request, match_quote
from quote_checker.models import PurchaseRequest, Quote
from quote_checker.review import DECISIONS_FILE, review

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


def show_agent_run(run: AgentRun) -> None:
    console.print("\nWhat the agent did:")
    for number, step in enumerate(run.steps, start=1):
        console.print(f"  {number}. {escape(step)}")
    advice = run.recommendation
    console.print(f"\nThe agent recommends: {advice.action}\nReason: {escape(advice.reason)}")


def show_mail(checked: CheckedMail) -> None:
    for problem in checked.corrected:
        console.print(f"Corrected by the reviewer: {escape(problem)}")
    console.print(f"\nMail draft (not sent):\n{escape(checked.mail)}")
    for warning in checked.warnings:
        console.print(f"PLEASE CHECK: {escape(warning)}")


def use_agent(request: PurchaseRequest, quote: Quote, result: CheckResult, quote_text: str) -> None:
    """If the agent fails, the person simply decides without its advice."""
    try:
        run = clarify(request, quote, result, quote_text)
    except LLMError as error:
        console.print(f"\nThe agent could not help, please decide without it. {escape(str(error))}")
        return
    show_agent_run(run)
    if run.recommendation.mail_draft:
        show_mail(check_mail(run.recommendation.mail_draft, request, quote, result, quote_text))


def check(path: Path, with_agent: bool) -> None:
    quote = extract_quote(path)
    request = load_request(path)
    console.print(f"\nQuote {quote.quote_no} from {quote.supplier} for {request.request_id}")
    result = check_quote(request, quote, match_quote(request, quote))
    show_result(result)
    if with_agent and (result.deviations or result.warnings):
        use_agent(request, quote, result, read_pdf_text(path))
    decision = review(request, quote, result)
    console.print(f"Saved to {DECISIONS_FILE.as_posix()}: {decision.verdict.value}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # umlauts, also when the output is redirected
    parser = argparse.ArgumentParser(prog="quote_checker")
    commands = parser.add_subparsers(dest="command", required=True)
    check_command = commands.add_parser("check", help="check a quote and decide about it")
    check_command.add_argument("quote", type=Path, help="path of the PDF")
    check_command.add_argument("--agent", action="store_true",
                               help="let an agent look into the deviations before you decide")
    arguments = parser.parse_args()
    try:
        check(arguments.quote, arguments.agent)
    except (ExtractionError, LLMError, FileNotFoundError) as error:
        raise SystemExit(f"Error: {error}")
    except (EOFError, KeyboardInterrupt):
        raise SystemExit("\nStopped. No decision was saved.")


if __name__ == "__main__":
    main()
