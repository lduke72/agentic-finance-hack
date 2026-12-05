"""The six tools the payments agent calls, and the interface behind them.

`BankingGatewayClient` is the agent's only window into Nexus Banking. Today
it is implemented by `MockGateway` (agents/mock_gateway.py) so the agent is
buildable and testable before the real gateway/simulator exist. Once they
exist, whoever builds them only needs to satisfy this same interface --
nothing in payments_agent.py has to change.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Protocol

from backend.schemas import (
    BeneficiaryVerification,
    Invoice,
    PaymentRequest,
    PaymentResult,
    PaymentStatusResult,
    PolicyCheckResult,
)


class BankingGatewayClient(Protocol):
    def get_pending_invoices(self, account_id: str) -> list[Invoice]: ...

    def verify_beneficiary(self, beneficiary_id: str) -> BeneficiaryVerification: ...

    def check_balance(self, account_id: str) -> Decimal: ...

    def check_payment_policy(self, request: PaymentRequest) -> PolicyCheckResult: ...

    def execute_payment(self, request: PaymentRequest) -> PaymentResult: ...

    def get_payment_status(self, transaction_id: str) -> PaymentStatusResult: ...


TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "get_pending_invoices",
        "description": "List unpaid invoices for an account.",
        "input_schema": {
            "type": "object",
            "properties": {"account_id": {"type": "string"}},
            "required": ["account_id"],
        },
    },
    {
        "name": "verify_beneficiary",
        "description": "Check whether a beneficiary/supplier is a known, approved counterparty.",
        "input_schema": {
            "type": "object",
            "properties": {"beneficiary_id": {"type": "string"}},
            "required": ["beneficiary_id"],
        },
    },
    {
        "name": "check_balance",
        "description": "Get the current balance of an account.",
        "input_schema": {
            "type": "object",
            "properties": {"account_id": {"type": "string"}},
            "required": ["account_id"],
        },
    },
    {
        "name": "check_payment_policy",
        "description": "Check a proposed payment against policy limits before executing it.",
        "input_schema": {
            "type": "object",
            "properties": {
                "account_id": {"type": "string"},
                "beneficiary_id": {"type": "string"},
                "invoice_id": {"type": "string"},
                "amount": {"type": "number"},
            },
            "required": ["account_id", "beneficiary_id", "invoice_id", "amount"],
        },
    },
    {
        "name": "execute_payment",
        "description": (
            "Execute a payment for an invoice. Only call this after verifying the "
            "beneficiary and checking policy."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "account_id": {"type": "string"},
                "beneficiary_id": {"type": "string"},
                "invoice_id": {"type": "string"},
                "amount": {"type": "number"},
            },
            "required": ["account_id", "beneficiary_id", "invoice_id", "amount"],
        },
    },
    {
        "name": "get_payment_status",
        "description": "Check the settlement status of a previously executed payment.",
        "input_schema": {
            "type": "object",
            "properties": {"transaction_id": {"type": "string"}},
            "required": ["transaction_id"],
        },
    },
]
