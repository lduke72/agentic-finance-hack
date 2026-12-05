from decimal import Decimal

from backend.agents.mock_gateway import MockGateway
from backend.schemas import PaymentRequest


def test_execute_payment_happy_path():
    gateway = MockGateway()
    request = PaymentRequest(
        account_id="acct_001", beneficiary_id="supplier_12",
        invoice_id="invoice_045", amount=Decimal("4200.00"),
    )

    result = gateway.execute_payment(request)

    assert result.status == "executed"
    assert gateway.get_payment_status(result.transaction_id).status == "settled"
    assert gateway.accounts["acct_001"].balance == Decimal("245800.00")
    assert gateway.invoices["invoice_045"].status == "paid"


def test_execute_payment_rejects_unknown_invoice():
    gateway = MockGateway()
    request = PaymentRequest(
        account_id="acct_001", beneficiary_id="supplier_12",
        invoice_id="invoice_999", amount=Decimal("100"),
    )

    result = gateway.execute_payment(request)

    assert result.status == "rejected"
    assert "no matching invoice" in result.reason


def test_execute_payment_rejects_amount_mismatch():
    gateway = MockGateway()
    request = PaymentRequest(
        account_id="acct_001", beneficiary_id="supplier_12",
        invoice_id="invoice_045", amount=Decimal("9999.99"),
    )

    result = gateway.execute_payment(request)

    assert result.status == "rejected"
    assert "amount does not match invoice" in result.reason


def test_verify_beneficiary_unknown():
    gateway = MockGateway()

    result = gateway.verify_beneficiary("supplier_unknown")

    assert result.verified is False
    assert result.reason == "unknown beneficiary"
