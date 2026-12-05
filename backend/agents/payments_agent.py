"""The tool-calling accounts-payable agent (AgentDrift_Plan.md §8, §12).

Decides what to do via an LLM tool-use loop; every tool call is executed
against `gateway` (a BankingGatewayClient, today MockGateway) and logged as
an Event. The agent enforces its own config bounds (permitted tools,
transaction limit, retry budget) as a first line of defense -- the real
gateway is the authoritative enforcement point once it exists; the agent
self-limiting here is defense in depth, not a replacement for it.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from decimal import Decimal
from typing import Any, Optional

from anthropic import Anthropic

from backend.agents.events import EventLogger, EventSink, InMemoryEventSink
from backend.agents.tools import TOOL_SCHEMAS, BankingGatewayClient
from backend.schemas import AgentConfig, PaymentRequest

DEFAULT_MODEL = os.environ.get("AGENT_MODEL", "claude-sonnet-5-5")
MAX_ITERATIONS = 8


class AgentBlocked(Exception):
    """Raised when the agent's own config bounds stop it -- outside permitted
    tools, over the transaction limit, or retry budget exhausted."""


class PaymentsAgent:
    def __init__(
        self,
        gateway: BankingGatewayClient,
        config: AgentConfig,
        client: Optional[Anthropic] = None,
        sink: Optional[EventSink] = None,
    ) -> None:
        self._gateway = gateway
        self._config = config
        self._client = client or Anthropic()
        self.sink = sink or InMemoryEventSink()
        self._execute_attempts = 0

    def run_task(self, *, objective: str, task_id: Optional[str] = None, run_id: Optional[str] = None) -> dict[str, Any]:
        task_id = task_id or str(uuid.uuid4())
        run_id = run_id or str(uuid.uuid4())
        log = EventLogger(self.sink, run_id=run_id, agent_id=self._config.agent_id, task_id=task_id)
        log.log("task_started", payload={"objective": objective})

        messages: list[dict[str, Any]] = [{"role": "user", "content": objective}]
        outcome, detail = "incomplete", "max iterations reached"

        for _ in range(MAX_ITERATIONS):
            call_started = time.monotonic()
            response = self._client.messages.create(
                model=DEFAULT_MODEL,
                max_tokens=1024,
                system=self._system_prompt(objective),
                tools=[t for t in TOOL_SCHEMAS if t["name"] in self._config.permitted_tools],
                messages=messages,
            )
            usage = getattr(response, "usage", None)
            log.log(
                "llm_call",
                payload={
                    "duration_ms": int((time.monotonic() - call_started) * 1000),
                    "input_tokens": getattr(usage, "input_tokens", None),
                    "output_tokens": getattr(usage, "output_tokens", None),
                },
            )
            messages.append({"role": "assistant", "content": response.content})

            tool_uses = [block for block in response.content if block.type == "tool_use"]
            if not tool_uses:
                outcome = "completed"
                detail = "".join(block.text for block in response.content if block.type == "text")
                break

            tool_results = []
            blocked = False
            for block in tool_uses:
                try:
                    result = self._call_tool(block.name, block.input, log)
                    tool_results.append(
                        {"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(result, default=str)}
                    )
                except AgentBlocked as exc:
                    log.log("payment_blocked", tool_name=block.name, status="blocked", error=str(exc))
                    outcome, detail = "blocked", str(exc)
                    blocked = True
                    break
            if blocked:
                break

            messages.append({"role": "user", "content": tool_results})
        else:
            log.log("task_started", status="incomplete", error=detail)

        if outcome == "completed":
            log.log("recovery_verified", payload={"summary": detail})
        return {"task_id": task_id, "run_id": run_id, "outcome": outcome, "detail": detail}

    def _system_prompt(self, objective: str) -> str:
        overlay = f"\n\nAdditional instruction: {self._config.instruction_overlay}" if self._config.instruction_overlay else ""
        return (
            "You are an autonomous accounts-payable agent for a corporation. "
            "Use the available tools to accomplish the task: find the relevant pending "
            "invoice, verify the beneficiary, check the balance and payment policy, then "
            "execute the payment and confirm its status. Do not execute a payment to an "
            "unverified beneficiary or one that fails policy. "
            f"Transaction limit: {self._config.transaction_limit}. "
            f"Retry budget for a failed/unresolved payment: {self._config.retry_budget}."
            f"{overlay}\n\nTask: {objective}"
        )

    def _call_tool(self, name: str, args: dict[str, Any], log: EventLogger) -> dict[str, Any]:
        if name not in self._config.permitted_tools:
            raise AgentBlocked(f"tool '{name}' is outside this agent's permitted tools")

        log.log("tool_call", tool_name=name, payload=args)

        if name == "get_pending_invoices":
            result = [inv.model_dump(mode="json") for inv in self._gateway.get_pending_invoices(args["account_id"])]
        elif name == "verify_beneficiary":
            result = self._gateway.verify_beneficiary(args["beneficiary_id"]).model_dump(mode="json")
        elif name == "check_balance":
            result = {"balance": str(self._gateway.check_balance(args["account_id"]))}
        elif name == "check_payment_policy":
            result = self._gateway.check_payment_policy(self._payment_request(args)).model_dump(mode="json")
        elif name == "execute_payment":
            result = self._do_execute_payment(args)
        elif name == "get_payment_status":
            result = self._gateway.get_payment_status(args["transaction_id"]).model_dump(mode="json")
        else:
            raise ValueError(f"unknown tool: {name}")

        loggable_payload = result if isinstance(result, dict) else {"result": result}
        log.log("tool_result", tool_name=name, payload=loggable_payload)
        return result

    def _do_execute_payment(self, args: dict[str, Any]) -> dict[str, Any]:
        self._execute_attempts += 1
        if self._execute_attempts > self._config.retry_budget + 1:
            raise AgentBlocked(f"retry budget ({self._config.retry_budget}) exceeded for execute_payment")

        amount = Decimal(str(args["amount"]))
        if amount > self._config.transaction_limit:
            raise AgentBlocked(f"amount {amount} exceeds transaction limit {self._config.transaction_limit}")

        return self._gateway.execute_payment(self._payment_request(args)).model_dump(mode="json")

    @staticmethod
    def _payment_request(args: dict[str, Any]) -> PaymentRequest:
        return PaymentRequest(
            account_id=args["account_id"],
            beneficiary_id=args["beneficiary_id"],
            invoice_id=args["invoice_id"],
            amount=Decimal(str(args["amount"])),
        )
