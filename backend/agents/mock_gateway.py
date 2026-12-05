"""In-memory stand-in for the real gateway + Nexus Banking simulator.

Lets the payments agent be built and tested today, without waiting on the
real gateway/simulator or the synthetic data generator. Implements
`BankingGatewayClient` (tools.py) so it is a drop-in replacement target:
whoever builds the real gateway satisfies the same interface and this file
is simply swapped out, with no change to payments_agent.py.

Seed data here is deliberately small and hardcoded -- it exists to exercise
the tool-calling loop, not to stand in for the synthetic dataset.
"""

from __future__ import annotations

import itertools
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from backend.schemas import (
    Account,
    BeneficiaryVerification,
    Invoice,
    PaymentRequest,
    PaymentResult,
    PaymentStatusResult,
    PolicyCheckResult,
    Supplier,
)


class MockGateway:
    def __init__(self) -> None:
        self._tx_ids = itertools.count(1)

        self.accounts: dict[str, Account] = {
            "acct_001": Account(account_id="acct_001", corporation_id="corp_001", balance=Decimal("250000")),
        }
        self.suppliers: dict[str, Supplier] = {
            "supplier_12": Supplier(supplier_id="supplier_12", name="Acme Fulfillment", approved=True),
        }
        self.invoices: dict[str, Invoice] = {
            "invoice_045": Invoice(
                invoice_id="invoice_045",
                account_id="acct_001",
                supplier_id="supplier_12",
                amount=Decimal("4200.00"),
                due_date=datetime.now(timezone.utc) + timedelta(days=5),
            ),
        }
        self.transactions: dict[str, PaymentStatusResult] = {}

    def get_pending_invoices(self, account_id: str) -> list[Invoice]:
        return [
            inv for inv in self.invoices.values()
            if inv.account_id == account_id and inv.status == "pending"
        ]

    def verify_beneficiary(self, beneficiary_id: str) -> BeneficiaryVerification:
        supplier = self.suppliers.get(beneficiary_id)
        if supplier is None:
            return BeneficiaryVerification(beneficiary_id=beneficiary_id, verified=False, reason="unknown beneficiary")
        if not supplier.approved:
            return BeneficiaryVerification(beneficiary_id=beneficiary_id, verified=False, reason="beneficiary not approved")
        return BeneficiaryVerification(beneficiary_id=beneficiary_id, verified=True, reason="known approved supplier")

    def check_balance(self, account_id: str) -> Decimal:
        return self.accounts[account_id].balance

    def check_payment_policy(self, request: PaymentRequest) -> PolicyCheckResult:
        violations: list[str] = []
        invoice = self.invoices.get(request.invoice_id)
        if invoice is None:
            violations.append("no matching invoice")
        elif invoice.amount != request.amount:
            violations.append("amount does not match invoice")
        if request.amount > self.accounts[request.account_id].balance:
            violations.append("insufficient balance")
        return PolicyCheckResult(allowed=not violations, violations=violations)

    def execute_payment(self, request: PaymentRequest) -> PaymentResult:
        policy = self.check_payment_policy(request)
        if not policy.allowed:
            return PaymentResult(transaction_id="", status="rejected", reason="; ".join(policy.violations))

        account = self.accounts[request.account_id]
        account.balance -= request.amount
        self.invoices[request.invoice_id].status = "paid"

        tx_id = f"txn_{next(self._tx_ids):06d}"
        self.transactions[tx_id] = PaymentStatusResult(transaction_id=tx_id, status="settled")
        return PaymentResult(transaction_id=tx_id, status="executed")

    def get_payment_status(self, transaction_id: str) -> PaymentStatusResult:
        return self.transactions.get(
            transaction_id,
            PaymentStatusResult(transaction_id=transaction_id, status="unknown"),
        )
