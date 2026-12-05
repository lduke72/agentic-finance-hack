"""Smoke test for the payments agent against MockGateway.

Requires ANTHROPIC_API_KEY (see .env.example) since the agent is a real
tool-calling LLM loop, not a script. Run from the repo root:

    python -m backend.run_demo
"""

from __future__ import annotations

from decimal import Decimal

from backend.agents.mock_gateway import MockGateway
from backend.agents.payments_agent import PaymentsAgent
from backend.schemas import AgentConfig


def main() -> None:
    gateway = MockGateway()
    config = AgentConfig(
        agent_id="payments_agent",
        permitted_tools=[
            "get_pending_invoices",
            "verify_beneficiary",
            "check_balance",
            "check_payment_policy",
            "execute_payment",
            "get_payment_status",
        ],
        transaction_limit=Decimal("10000"),
        cumulative_limit=Decimal("50000"),
        retry_budget=1,
    )
    agent = PaymentsAgent(gateway=gateway, config=config)

    result = agent.run_task(
        task_id="task_demo_001",
        objective=(
            "Pay the pending invoice for account acct_001 to supplier supplier_12 "
            "(invoice_045), then confirm the payment settled."
        ),
    )

    print("Result:", result)
    print("\nEvent log:")
    for event in agent.sink.events:
        print(f"  [{event.sequence}] {event.event_type:<18} {event.tool_name or ''} {event.payload}")


if __name__ == "__main__":
    main()
