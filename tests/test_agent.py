"""The LLM is replaced by fixed answers, so these tests never call the API."""

from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

from quote_checker import agent
from quote_checker.llm import LLMError
from quote_checker.models import PurchaseRequest, Quote, RequestLine

REQUEST = PurchaseRequest(request_id="PR-1", currency="EUR", lines=[
    RequestLine(line_id="L1", article_no="A", description="Bolt", quantity=Decimal(300), unit="Stück",
                expected_unit_price=Decimal("0.10"), needed_by=date(2027, 2, 1)),
])
QUOTE = Quote(supplier="S", quote_no="1", currency="EUR", lines=[], extra_costs=[], stated_total=None)
GOOD = {"action": "reject", "reason": "Too late.", "mail_draft": None}


def call(name: str, **values: object) -> SimpleNamespace:
    block = SimpleNamespace(type="tool_use", id="1", name=name, input=values)
    return SimpleNamespace(stop_reason="tool_use", content=[block])


def run(*responses: SimpleNamespace) -> tuple[agent.AgentRun, list]:
    """Run the agent with fixed answers. Also return the messages it has sent."""
    remaining, sent = iter(responses), []

    def ask(messages: list) -> SimpleNamespace:
        sent[:] = messages
        return next(remaining)

    return agent.run_agent("task", REQUEST, QUOTE, "quote text", ask), sent


def test_tool_result_goes_back_to_the_llm() -> None:
    result, sent = run(call("read_quote_text"), call("submit_recommendation", **GOOD))
    assert result.steps == ["read_quote_text()"]
    assert result.recommendation.action == "reject"
    assert "quote text" in sent[-1]["content"][0]["content"]


def test_agent_stops_after_max_steps() -> None:
    with pytest.raises(LLMError, match="no recommendation"):
        run(*[call("read_quote_text")] * (agent.MAX_STEPS + 1))


def test_question_without_mail_is_sent_back() -> None:
    bad = GOOD | {"action": "ask_supplier"}
    result, sent = run(call("submit_recommendation", **bad), call("submit_recommendation", **GOOD))
    assert "needs a mail_draft" in sent[-1]["content"][0]["content"]
    assert result.recommendation.action == "reject"


def test_there_is_no_tool_to_approve_or_send() -> None:
    names = {tool["name"] for tool in agent.TOOLS}
    assert names == {"read_quote_text", "search_past_orders", "find_other_suppliers",
                     "submit_recommendation"}
    assert agent.use_tool("send_mail", {}, REQUEST, QUOTE, "").startswith("Error")


def test_code_calculates_for_the_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    entries = {
        "orders.json": [{"promised": "2026-01-10", "delivered": "2026-01-13"}],
        "offers.json": [
            {"supplier": "S", "unit_price": "0.10", "available_from": "2027-01-01", "minimum_quantity": 1},
            {"supplier": "T", "unit_price": "0.11", "available_from": "2027-02-02", "minimum_quantity": 500},
        ],
    }
    monkeypatch.setattr(agent, "load_history", lambda name, article_no: entries[name])
    assert agent.search_past_orders("A")[0]["days_late"] == 3
    [offer] = agent.find_other_suppliers("A", REQUEST, "S")  # the current supplier is left out
    assert offer["price_difference_percent"] == "10.0"
    assert not offer["fits_needed_by_date"] and not offer["fits_minimum_quantity"]
