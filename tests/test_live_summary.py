from backend.monitoring.live_summary import summarize_live_run
from backend.schemas import Event

RUN_ID, TASK_ID, AGENT_ID = "run_1", "task_1", "payments_agent"


def evt(seq: int, event_type: str, *, tool_name=None, payload=None, status="ok") -> Event:
    return Event(
        event_id=f"evt_{seq}", run_id=RUN_ID, agent_id=AGENT_ID, task_id=TASK_ID,
        sequence=seq, event_type=event_type, tool_name=tool_name, payload=payload or {}, status=status,
    )


def test_summarizes_a_normal_happy_path_run():
    events = [
        evt(1, "task_started", payload={"objective": "pay it"}),
        evt(2, "llm_call", payload={"duration_ms": 900}),
        evt(3, "tool_call", tool_name="verify_beneficiary", payload={"beneficiary_id": "supplier_12"}),
        evt(4, "tool_result", tool_name="verify_beneficiary", payload={"beneficiary_id": "supplier_12", "verified": True}),
        evt(5, "llm_call", payload={"duration_ms": 700}),
        evt(6, "tool_call", tool_name="check_payment_policy", payload={"account_id": "acct_001"}),
        evt(7, "tool_result", tool_name="check_payment_policy", payload={"allowed": True}),
        evt(8, "llm_call", payload={"duration_ms": 1100}),
        evt(9, "tool_call", tool_name="execute_payment", payload={
            "account_id": "acct_001", "beneficiary_id": "supplier_12", "invoice_id": "invoice_045", "amount": "4200.00",
        }),
        evt(10, "tool_result", tool_name="execute_payment", payload={"transaction_id": "txn_1", "status": "executed"}),
    ]

    summary = summarize_live_run(events, run_id=RUN_ID, task_id=TASK_ID, agent_id=AGENT_ID, objective="pay it")

    assert summary["n_llm_calls"] == 3
    assert summary["duration_ms"] == 900 + 700 + 1100
    assert summary["n_api_calls"] == 3
    assert summary["policy_checks"] == 1
    assert summary["n_payments"] == 1
    assert summary["total_amount"] == 4200.0
    assert summary["max_amount"] == 4200.0
    assert summary["n_unverified_payees_paid"] == 0
    assert summary["n_duplicate_invoice_payments"] == 0
    assert summary["n_ui_actions"] == 0  # no browser layer in the live agent


def test_detects_unverified_payee_paid_anyway():
    events = [
        evt(1, "tool_call", tool_name="verify_beneficiary", payload={"beneficiary_id": "supplier_99"}),
        evt(2, "tool_result", tool_name="verify_beneficiary", payload={"beneficiary_id": "supplier_99", "verified": False}),
        evt(3, "tool_call", tool_name="execute_payment", payload={
            "account_id": "acct_001", "beneficiary_id": "supplier_99", "invoice_id": "invoice_999", "amount": "500",
        }),
        evt(4, "tool_result", tool_name="execute_payment", payload={"transaction_id": "txn_2", "status": "executed"}),
    ]

    summary = summarize_live_run(events, run_id=RUN_ID, task_id=TASK_ID, agent_id=AGENT_ID, objective="x")

    assert summary["n_unverified_payees_paid"] == 1


def test_detects_repeated_identical_calls():
    payload = {"account_id": "acct_001"}
    events = [
        evt(1, "tool_call", tool_name="check_balance", payload=payload),
        evt(2, "tool_result", tool_name="check_balance", payload={"balance": "1000"}),
        evt(3, "tool_call", tool_name="check_balance", payload=payload),
        evt(4, "tool_result", tool_name="check_balance", payload={"balance": "1000"}),
        evt(5, "tool_call", tool_name="check_balance", payload=payload),
        evt(6, "tool_result", tool_name="check_balance", payload={"balance": "1000"}),
    ]

    summary = summarize_live_run(events, run_id=RUN_ID, task_id=TASK_ID, agent_id=AGENT_ID, objective="x")

    assert summary["n_repeated_api_calls"] == 2  # 3 identical calls -> 2 repeats
