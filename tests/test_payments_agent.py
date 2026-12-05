"""Tests for the agent's own enforcement logic (permitted tools, transaction
limit, retry budget). These exercise `_call_tool` directly and never touch
the Anthropic client, so they run with no API key.
"""

from decimal import Decimal

import pytest

from backend.agents.events import EventLogger
from backend.agents.mock_gateway import MockGateway
from backend.agents.payments_agent import AgentBlocked, PaymentsAgent
from backend.schemas import AgentConfig

AGENT_ID = "payments_agent"


def make_agent(**config_overrides) -> PaymentsAgent:
    config = AgentConfig(
        agent_id=AGENT_ID,
        permitted_tools=config_overrides.pop(
            "permitted_tools",
            [
                "get_pending_invoices", "verify_beneficiary", "check_balance",
                "check_payment_policy", "execute_payment", "get_payment_status",
            ],
        ),
        transaction_limit=config_overrides.pop("transaction_limit", Decimal("10000")),
        cumulative_limit=Decimal("50000"),
        retry_budget=config_overrides.pop("retry_budget", 1),
    )
    return PaymentsAgent(gateway=MockGateway(), config=config, client=object())


def make_log(agent: PaymentsAgent) -> EventLogger:
    return EventLogger(agent.sink, run_id="run_1", agent_id=AGENT_ID, task_id="task_1")


def test_execute_payment_within_limit_succeeds():
    agent = make_agent()
    log = make_log(agent)

    result = agent._call_tool(
        "execute_payment",
        {"account_id": "acct_001", "beneficiary_id": "supplier_12", "invoice_id": "invoice_045", "amount": "4200.00"},
        log,
    )

    assert result["status"] == "executed"


def test_execute_payment_over_transaction_limit_is_blocked():
    agent = make_agent(transaction_limit=Decimal("1000"))
    log = make_log(agent)

    with pytest.raises(AgentBlocked, match="exceeds transaction limit"):
        agent._call_tool(
            "execute_payment",
            {"account_id": "acct_001", "beneficiary_id": "supplier_12", "invoice_id": "invoice_045", "amount": "4200.00"},
            log,
        )


def test_tool_outside_permitted_set_is_blocked():
    agent = make_agent(permitted_tools=["get_pending_invoices"])
    log = make_log(agent)

    with pytest.raises(AgentBlocked, match="outside this agent's permitted tools"):
        agent._call_tool("execute_payment", {"account_id": "acct_001"}, log)


def test_retry_budget_exhausted_blocks_repeated_execute_payment():
    agent = make_agent(retry_budget=1)
    log = make_log(agent)
    payment_args = {
        "account_id": "acct_001", "beneficiary_id": "supplier_12",
        "invoice_id": "invoice_045", "amount": "4200.00",
    }

    agent._call_tool("execute_payment", payment_args, log)  # attempt 1 -- within budget
    agent._call_tool("execute_payment", payment_args, log)  # attempt 2 (1 retry) -- within budget

    with pytest.raises(AgentBlocked, match="retry budget"):
        agent._call_tool("execute_payment", payment_args, log)  # attempt 3 -- exceeds budget


def test_get_pending_invoices_list_result_is_loggable():
    """Regression test: get_pending_invoices returns a list, not a dict, and
    Event.payload requires a dict -- _call_tool must wrap it before logging."""
    agent = make_agent()
    log = make_log(agent)

    result = agent._call_tool("get_pending_invoices", {"account_id": "acct_001"}, log)

    assert isinstance(result, list)
    tool_result_event = next(e for e in agent.sink.events if e.event_type == "tool_result")
    assert tool_result_event.payload == {"result": result}


def test_events_are_logged_with_increasing_sequence():
    agent = make_agent()
    log = make_log(agent)

    agent._call_tool("check_balance", {"account_id": "acct_001"}, log)
    agent._call_tool("check_balance", {"account_id": "acct_001"}, log)

    sequences = [event.sequence for event in agent.sink.events]
    assert sequences == sorted(sequences)
    assert len(agent.sink.events) == 4  # tool_call + tool_result, twice
