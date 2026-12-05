"""Shared Pydantic models for AgentDrift.

These cover the entities and event shape from AgentDrift_Plan.md §5. Scoped
for now to what the payments agent and its tools need; the monitoring and
governance fields (corporate_score, agent_score, evidence, decision, ...)
get added once the behavioral monitor and gateway exist -- they don't have
meaningful values yet and shouldn't be faked here.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Invoice(BaseModel):
    invoice_id: str
    account_id: str
    supplier_id: str
    amount: Decimal
    currency: str = "USD"
    due_date: datetime
    status: Literal["pending", "paid", "void"] = "pending"


class Supplier(BaseModel):
    supplier_id: str
    name: str
    country: str = "US"
    approved: bool = True


class Account(BaseModel):
    account_id: str
    corporation_id: str
    balance: Decimal
    currency: str = "USD"


class BeneficiaryVerification(BaseModel):
    beneficiary_id: str
    verified: bool
    reason: str


class PolicyCheckResult(BaseModel):
    allowed: bool
    violations: list[str] = Field(default_factory=list)


class PaymentRequest(BaseModel):
    account_id: str
    beneficiary_id: str
    invoice_id: str
    amount: Decimal


class PaymentResult(BaseModel):
    transaction_id: str
    status: Literal["executed", "rejected"]
    reason: Optional[str] = None


class PaymentStatusResult(BaseModel):
    transaction_id: str
    status: Literal["pending", "settled", "failed", "unknown"]


class AgentConfig(BaseModel):
    """Authority field group from the plan -- what this agent is allowed to do.

    This is a versioned document in the real system (§5.2's `configurations`
    collection); the governor can only ever request changes within it, and
    only the gateway can apply them. The agent itself enforces it too, as a
    first line of defense, but is never the authority of record.
    """

    agent_id: str
    configuration_version: int = 1
    permitted_tools: list[str]
    transaction_limit: Decimal
    cumulative_limit: Decimal
    retry_budget: int = 1
    verification_requirements: list[str] = Field(default_factory=list)
    instruction_overlay: Optional[str] = None


class Event(BaseModel):
    """One entry in the append-only event stream (§5.1).

    `payload` carries whatever Action/Financial/Context fields are relevant
    to this event_type, matching the example event in the plan -- it is not
    flattened into named columns here because most of those columns (e.g.
    source_account, amount) only apply to some event types.
    """

    event_id: str
    run_id: str
    agent_id: str
    task_id: str
    session_id: Optional[str] = None
    sequence: int
    timestamp: datetime = Field(default_factory=utcnow)
    event_type: str
    tool_name: Optional[str] = None
    payload: dict[str, Any] = Field(default_factory=dict)
    status: str = "ok"
    error: Optional[str] = None
