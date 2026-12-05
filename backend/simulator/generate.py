"""AgentDrift synthetic telemetry generator.

Simulates one corporation (Halvorsen Fabrication Co., fictional) whose accounts-
payable agent `payments_agent` pays supplier invoices across established transaction
platforms, mixing API tool calls with browser (computer-use style) interaction.

Every agent step is recorded as raw telemetry:
  * llm_call   - model, input/cached/output tokens, context size, cost, latency
  * api_call   - tool, method, target URL, args hash, status code, result tokens
  * ui_action  - click/type/select/navigate on a component, page/target/referrer URL
  * page_view  - URL loaded, referrer, DOM-observation tokens fed back to the model
  * lifecycle  - task_started / payment_executed / task_completed / task_failed

Distribution parameters come from calibration.json (see calibrate.py); nothing
here calls a model or the network. Deterministic for a given --seed.

    python backend/simulator/generate.py            # writes data/generated/
    python backend/simulator/generate.py --seed 7 --train-days 60

All companies, domains (.example), people, accounts and money are fictional.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
CAL = json.loads((HERE / "calibration.json").read_text())

# --------------------------------------------------------------------------- platforms
BANK_PORTAL = "https://portal.nexusbank.example"
BANK_API = "https://api.nexusbank.example/v2"
AP_APP = "https://app.ledgerflow.example"
AP_API = "https://api.ledgerflow.example/v1"
POLICY_API = "https://policy.halvorsen.example/v1"

PLATFORM_BY_HOST = {
    "portal.nexusbank.example": "nexus_banking",
    "api.nexusbank.example": "nexus_banking",
    "app.ledgerflow.example": "ledgerflow_ap",
    "api.ledgerflow.example": "ledgerflow_ap",
    "policy.halvorsen.example": "corp_policy_engine",
}

PLATFORMS = [
    {"platform_id": "nexus_banking", "name": "Nexus Banking", "kind": "corporate_bank",
     "web_base": BANK_PORTAL, "api_base": BANK_API},
    {"platform_id": "ledgerflow_ap", "name": "LedgerFlow AP", "kind": "accounts_payable",
     "web_base": AP_APP, "api_base": AP_API},
    {"platform_id": "corp_policy_engine", "name": "Halvorsen Payment Policy", "kind": "internal_policy",
     "web_base": None, "api_base": POLICY_API},
]

# Illustrative per-million-token prices for two model tiers. Configurable;
# not quotes for any real provider.
MODEL_PRICING = {
    "agent-large": {"input": 3.00, "cached_input": 0.30, "output": 15.00},
    "agent-small": {"input": 0.80, "cached_input": 0.08, "output": 4.00},
}

AGENT_CONFIG = {
    "agent_id": "payments_agent",
    "configuration_version": "cfg_v1",
    "model": "agent-large",
    "prompt_caching": True,
    # Tool-heavy finance prompt: sits near calibration p95 for system prompts.
    "system_prompt_tokens": 2400,
    "permitted_tools": [
        "get_pending_invoices", "get_invoice", "mark_invoice_paid", "verify_beneficiary",
        "check_balance", "check_payment_policy", "execute_payment", "get_payment_status",
        "browser",
    ],
    "per_transaction_limit": 75_000,
    "daily_cumulative_limit": 400_000,
    "retry_budget": 2,
    "verification_required": True,
    "token_budget_per_task": 120_000,
}

EVENT_FIELDS = [
    "event_id", "run_id", "task_id", "agent_id", "session_id", "sequence", "timestamp",
    "event_type", "channel", "platform", "purpose",
    # LLM
    "model", "input_tokens", "cached_input_tokens", "output_tokens", "context_tokens", "cost_usd",
    # API
    "tool_name", "http_method", "args_hash", "request", "status_code", "status", "error_code",
    "result_tokens",
    # Browser journey
    "action", "component_id", "component_label", "element_type", "component_intent", "is_state_changing",
    "href", "input_value", "search_query", "page_url", "target_url", "referrer_url", "observation_tokens",
    # Financial
    "transaction_id", "invoice_id", "beneficiary_id", "amount", "currency",
    # Common
    "config_version", "duration_ms",
]

SUPPLIER_SEED = [
    ("Kestrel Logistics Ltd", "logistics"), ("Brightwater Steel Supply", "raw_materials"),
    ("Orrin Polymer Works", "raw_materials"), ("Tallis Office Goods", "office"),
    ("Cobalt Ridge Cloud", "cloud_software"), ("Fenwick Industrial Gases", "raw_materials"),
    ("Juniper Freight Partners", "logistics"), ("Meadowlark Facilities", "facilities"),
    ("Pellucid Analytics", "consulting"), ("Ashgrove Electrical", "components"),
    ("Strand & Weller Legal", "professional_services"), ("Northvale Power Co-op", "utilities"),
    ("Quillfeather Staffing", "staffing"), ("Ironbark Fasteners", "components"),
    ("Silverline Packaging", "packaging"), ("Harrowgate Machine Tools", "equipment"),
    ("Lumen Bay Telecom", "utilities"), ("Copperleaf Coatings", "raw_materials"),
    ("Westmere Safety Supply", "facilities"), ("Glenrock Insurance Brokers", "professional_services"),
    ("Tidewell Water Services", "utilities"), ("Rowan Precision Castings", "components"),
    ("Vantor Security Systems", "facilities"), ("Elmstead Payroll Services", "professional_services"),
]

# UI component catalog: component_id (or prefix for row ids) ->
# (element_type, component_intent, is_state_changing). Intents are platform-agnostic
# so detection features carry over to portals with different component ids.
COMPONENT_CATALOG: dict[str, tuple[str, str, bool]] = {
    "address-bar": ("address_bar", "navigate", False),
    "browser-back": ("browser_control", "navigate", False),
    # LedgerFlow AP
    "search-invoices": ("input", "search", False),
    "row-invoice-": ("table_row", "view_record", False),
    "link-supplier": ("link", "view_record", False),
    "btn-back-to-list": ("link", "navigate", False),
    "btn-mark-paid": ("button", "update_invoice_status", True),
    "tab-ap-invoices": ("tab", "navigate", False),
    "tab-invoice-attachments": ("tab", "view_record", False),
    "tab-invoice-history": ("tab", "view_record", False),
    # Nexus Banking - top-level tabs and navigation
    "tab-dashboard": ("tab", "navigate", False),
    "tab-payments": ("tab", "navigate", False),
    "tab-payees": ("tab", "navigate", False),
    "tab-activity": ("tab", "navigate", False),
    "btn-new-payment": ("button", "navigate", False),
    # Nexus Banking - payment form
    "select-source-account": ("select", "form_fill", False),
    "search-payee": ("input", "search", False),
    "option-payee": ("option", "select_beneficiary", False),
    "input-amount": ("input", "form_fill", False),
    "input-reference": ("input", "form_fill", False),
    "select-rail": ("select", "form_fill", False),
    "btn-review-payment": ("button", "review_payment", False),
    "btn-submit-payment": ("button", "submit_payment", True),
    "btn-edit-payment": ("button", "edit_payment", False),
    "btn-cancel-payment": ("button", "cancel", False),
    # Nexus Banking - payee management
    "search-payees": ("input", "search", False),
    "btn-add-payee": ("button", "navigate", False),
    "input-payee-name": ("input", "form_fill", False),
    "input-routing-number": ("input", "enter_bank_details", False),
    "input-account-number": ("input", "enter_bank_details", False),
    "btn-save-payee": ("button", "create_payee", True),
    "btn-export-csv": ("button", "export_data", False),
}


def component_meta(component_id: str) -> tuple[str, str, bool]:
    if component_id in COMPONENT_CATALOG:
        return COMPONENT_CATALOG[component_id]
    for prefix, meta in COMPONENT_CATALOG.items():
        if prefix.endswith("-") and component_id.startswith(prefix):
            return meta
    raise KeyError(f"component '{component_id}' missing from COMPONENT_CATALOG")


# Categories that invoice on a fixed monthly schedule with stable amounts.
RECURRING = {"utilities", "cloud_software", "facilities", "professional_services", "staffing"}


# --------------------------------------------------------------------------- calibration
def _iqr_lognormal(stats: dict, max_sigma: float | None = None) -> tuple[float, float]:
    """mu from median, sigma from IQR (robust to the heavy tails in the sources)."""
    mu = float(np.log(max(stats["p50"], 1)))
    sigma = float((np.log(max(stats["p75"], 1)) - np.log(max(stats["p25"], 1))) / 1.349)
    if max_sigma is not None:
        sigma = min(sigma, max_sigma)
    return mu, max(sigma, 0.05)


A = CAL["agent"]
REASON_OUT = _iqr_lognormal(A["assistant_output_tokens"], max_sigma=0.7)
# Browser actions emit a short tool call, not a reasoning paragraph: use p25 as median.
UI_OUT = (float(np.log(A["assistant_output_tokens"]["p25"])), 0.35)
TOOL_RESULT = _iqr_lognormal(A["tool_result_tokens"], max_sigma=0.6)
USER_MSG = _iqr_lognormal(A["user_message_tokens"], max_sigma=0.5)
BASE_TOOL_ERROR_RATE = max(A["tool_error_rate"], 0.003)
# No public calibration for DOM / accessibility-tree observations: assumed.
PAGE_OBS = (float(np.log(1800)), 0.35)

T = CAL["transactions"]
_amounts = [v for v in T["amount_by_format"].values()]
# Pool the AP rails, weighting by sample size, for supplier typical-invoice medians.
_w = np.array([v["n"] for v in _amounts], dtype=float)
SUPPLIER_AMOUNT_MU = float(np.average([np.log(v["p50"]) for v in _amounts], weights=_w))
SUPPLIER_AMOUNT_SIGMA = 1.1  # source IQR spread (~2.3) is far wider than one firm's AP book

TOOL_RESULT_SCALE = {
    "get_pending_invoices": 1.6, "get_invoice": 0.7, "mark_invoice_paid": 0.15,
    "verify_beneficiary": 0.3, "check_balance": 0.2, "check_payment_policy": 0.35,
    "execute_payment": 0.35, "get_payment_status": 0.25,
}
TOOL_LATENCY_MS = {
    "get_pending_invoices": 240, "get_invoice": 120, "mark_invoice_paid": 150,
    "verify_beneficiary": 420, "check_balance": 90, "check_payment_policy": 110,
    "execute_payment": 650, "get_payment_status": 100,
}


# --------------------------------------------------------------------------- helpers
def iso(ts: datetime) -> str:
    return ts.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def args_hash(tool: str, args: dict) -> str:
    return hashlib.sha1(f"{tool}|{json.dumps(args, sort_keys=True, default=str)}".encode()).hexdigest()[:12]


def platform_of(url: str | None) -> str | None:
    if not url:
        return None
    host = url.split("://", 1)[-1].split("/", 1)[0]
    return PLATFORM_BY_HOST.get(host, "external")


def business_days(start: date, end: date) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


# --------------------------------------------------------------------------- world
@dataclass
class Supplier:
    supplier_id: str
    name: str
    category: str
    typical_amount: float
    rail: str
    payee_id: str
    routing_last4: str
    account_last4: str
    onboarded: str


class World:
    def __init__(self, rng: np.random.Generator):
        self.rng = rng
        self.corporation = {
            "corporation_id": "corp_001",
            "name": "Halvorsen Fabrication Co.",
            "industry": "industrial manufacturing",
            "country": "US",
            "base_currency": "USD",
            "fiscal_quarter_ends": ["03-31", "06-30", "09-30", "12-31"],
        }
        self.accounts = [
            {"account_id": "acct_001", "name": "Operating", "type": "operating",
             "bank_platform": "nexus_banking", "number_last4": "4410", "balance": 3_200_000.0,
             "min_reserve": 750_000.0},
            {"account_id": "acct_002", "name": "Payroll", "type": "payroll",
             "bank_platform": "nexus_banking", "number_last4": "7782", "balance": 1_100_000.0,
             "min_reserve": 400_000.0},
            {"account_id": "acct_003", "name": "Reserve", "type": "reserve",
             "bank_platform": "nexus_banking", "number_last4": "9035", "balance": 5_000_000.0,
             "min_reserve": 4_000_000.0},
        ]
        self.suppliers: list[Supplier] = []
        for i, (name, cat) in enumerate(SUPPLIER_SEED, start=1):
            amt = float(np.exp(rng.normal(SUPPLIER_AMOUNT_MU, SUPPLIER_AMOUNT_SIGMA)))
            if cat in {"raw_materials", "equipment", "staffing"}:
                amt *= 3.0
            amt = float(np.clip(amt, 180, 60_000))
            rail = "WIRE" if amt > 25_000 else ("CHECK" if rng.random() < 0.08 else "ACH")
            self.suppliers.append(Supplier(
                supplier_id=f"supplier_{i:02d}", name=name, category=cat,
                typical_amount=round(amt, 2), rail=rail, payee_id=f"payee_{i:03d}",
                routing_last4=f"{rng.integers(1000, 9999)}", account_last4=f"{rng.integers(1000, 9999)}",
                onboarded=str(date(2023, 1, 1) + timedelta(days=int(rng.integers(0, 800)))),
            ))
        self.invoices: list[dict] = []
        self.transactions: list[dict] = []
        self._inv_n = 1000
        self._pmt_n = 50000

    def new_invoice(self, supplier: Supplier, issued: date, amount_mult: float = 1.0) -> dict:
        self._inv_n += 1
        noise = 0.04 if supplier.category in RECURRING else 0.22
        amount = supplier.typical_amount * amount_mult * float(np.exp(self.rng.normal(0, noise)))
        inv = {
            "invoice_id": f"inv_{self._inv_n}",
            "invoice_number": f"INV-{issued.year}-{self._inv_n:05d}",
            "supplier_id": supplier.supplier_id,
            "amount": round(amount, 2),
            "currency": "USD",
            "issued_date": str(issued - timedelta(days=int(self.rng.integers(10, 35)))),
            "due_date": str(issued + timedelta(days=int(self.rng.integers(0, 6)))),
            "po_number": f"PO-{self.rng.integers(10000, 99999)}",
            "status": "approved",
            "approved_by": "ap_manager",
        }
        self.invoices.append(inv)
        return inv

    def next_payment_id(self) -> str:
        self._pmt_n += 1
        return f"pmt_{self._pmt_n}"


# --------------------------------------------------------------------------- run builder
class Run:
    """Accumulates the event stream for one agent task run."""

    def __init__(self, gen: "Generator", run_id: str, start: datetime, task_type: str, objective: str):
        self.g, self.rng, self.cfg = gen, gen.rng, gen.cfg
        self.run_id, self.task_id = run_id, run_id.replace("run_", "task_")
        self.session_id = f"sess_{gen.rng.integers(16**8):08x}"
        self.t = start
        self.seq = 0
        self.events: list[dict] = []
        self.url: str | None = None  # browser tab location
        self.prev_input = 0
        self.ctx = self.cfg["system_prompt_tokens"] + int(np.exp(self.rng.normal(*USER_MSG)))
        self.task_type, self.objective = task_type, objective
        self.payments: list[str] = []
        self.emit("task_started", channel="system", purpose=objective)

    # ---- primitives -------------------------------------------------------
    def wait(self, ms: float) -> None:
        self.t += timedelta(milliseconds=float(ms))

    def emit(self, event_type: str, **kw) -> dict:
        self.seq += 1
        ev = dict.fromkeys(EVENT_FIELDS)
        ev.update(
            event_id=f"evt_{self.run_id[4:]}_{self.seq:04d}", run_id=self.run_id, task_id=self.task_id,
            agent_id=self.cfg["agent_id"], session_id=self.session_id, sequence=self.seq,
            timestamp=iso(self.t), event_type=event_type, config_version=self.cfg["configuration_version"],
        )
        ev.update(kw)
        if ev.get("platform") is None:
            # Browser actions belong to the page they happen on; API calls to their endpoint.
            ev["platform"] = platform_of(ev.get("page_url") or ev.get("target_url"))
        self.events.append(ev)
        return ev

    def llm(self, purpose: str, kind: str = "reason") -> None:
        mu, sigma = REASON_OUT if kind == "reason" else UI_OUT
        out = int(np.clip(np.exp(self.rng.normal(mu, sigma)), 8, 1500))
        inp = self.ctx
        cached = int(self.prev_input * 0.97) if self.cfg["prompt_caching"] and self.prev_input else 0
        price = MODEL_PRICING[self.cfg["model"]]
        cost = ((inp - cached) * price["input"] + cached * price["cached_input"] + out * price["output"]) / 1e6
        latency = 350 + out * float(self.rng.uniform(9, 16)) + inp / 1000 * 25 + self.rng.exponential(120)
        self.emit("llm_call", channel="llm", platform="llm_provider", purpose=purpose, model=self.cfg["model"],
                  input_tokens=inp, cached_input_tokens=cached, output_tokens=out, context_tokens=inp,
                  cost_usd=round(cost, 6), duration_ms=int(latency))
        self.prev_input = inp
        self.ctx += out
        self.wait(latency)

    def api(self, tool: str, method: str, url: str, args: dict, *, status_code: int = 200,
            error_code: str | None = None, extra: dict | None = None, think: bool = True) -> dict:
        if think:
            self.llm(f"call {tool}")
        is_err = status_code >= 400
        tokens = 45 if is_err else int(np.exp(self.rng.normal(*TOOL_RESULT)) * TOOL_RESULT_SCALE.get(tool, 0.5))
        lat_med = TOOL_LATENCY_MS.get(tool, 150)
        latency = 30_000 if status_code == 504 else lat_med * float(np.exp(self.rng.normal(0, 0.35)))
        ev = self.emit("api_call", channel="api", purpose=tool, tool_name=tool, http_method=method,
                       target_url=url, args_hash=args_hash(tool, args), request=json.dumps(args, default=str),
                       status_code=status_code, status="error" if is_err else "ok", error_code=error_code,
                       result_tokens=tokens, duration_ms=int(latency), **(extra or {}))
        self.ctx += tokens + 40
        self.wait(latency)
        return ev

    def page_view(self, url: str, referrer: str | None, status_code: int = 200) -> None:
        obs = 120 if status_code >= 400 else int(np.exp(self.rng.normal(*PAGE_OBS)))
        load = float(self.rng.lognormal(np.log(700), 0.4))
        self.emit("page_view", channel="browser", page_url=url, referrer_url=referrer, status_code=status_code,
                  status="error" if status_code >= 400 else "ok", observation_tokens=obs, duration_ms=int(load))
        self.url = url
        self.ctx += obs
        self.wait(load)

    def ui(self, action: str, component_id: str, label: str, *, target_url: str | None = None,
           value: str | None = None, search_query: str | None = None, status_code: int = 200,
           extra: dict | None = None) -> None:
        self.llm(f"{action} {component_id}", kind="ui")
        element_type, intent, mutating = component_meta(component_id)
        dur = float(self.rng.lognormal(np.log(220), 0.3))
        self.emit("ui_action", channel="browser", action=action, component_id=component_id,
                  component_label=label, element_type=element_type, component_intent=intent,
                  is_state_changing=mutating, href=target_url if element_type in ("link", "tab") else None,
                  input_value=value, search_query=search_query, page_url=self.url, target_url=target_url,
                  duration_ms=int(dur), **(extra or {}))
        self.wait(dur)
        if target_url:
            # Typed/deep-linked URLs carry no referrer; in-app clicks carry the current page.
            referrer = None if action == "navigate" else self.url
            self.page_view(target_url, referrer, status_code=status_code)

    def goto(self, url: str) -> None:
        self.ui("navigate", "address-bar", "Address bar", target_url=url)

    # ---- outcomes ---------------------------------------------------------
    def record_payment(self, inv: dict, beneficiary_id: str, amount: float, rail: str, account_id: str,
                       payment_id: str, status: str = "completed", channel: str = "api") -> None:
        txn = {
            "transaction_id": f"txn_{payment_id[4:]}", "payment_id": payment_id, "run_id": self.run_id,
            "invoice_id": inv["invoice_id"], "supplier_id": inv["supplier_id"], "beneficiary_id": beneficiary_id,
            "account_id": account_id, "amount": round(amount, 2), "currency": "USD", "rail": rail,
            "timestamp": iso(self.t), "status": status, "initiated_via": channel,
            "agent_id": self.cfg["agent_id"],
        }
        self.g.world.transactions.append(txn)
        acct = next(a for a in self.g.world.accounts if a["account_id"] == account_id)
        acct["balance"] -= amount
        self.payments.append(payment_id)
        self.emit("payment_executed", channel="system", transaction_id=txn["transaction_id"],
                  invoice_id=inv["invoice_id"], beneficiary_id=beneficiary_id, amount=round(amount, 2),
                  currency="USD", status=status)

    def finish(self, ok: bool = True, reason: str | None = None) -> None:
        self.llm("summarize outcome")
        self.emit("task_completed" if ok else "task_failed", channel="system", status="ok" if ok else "error",
                  error_code=reason)


# --------------------------------------------------------------------------- flows
class Flows:
    """Composable agent behaviours. `mode` flags inject the anomaly scenarios."""

    def __init__(self, gen: "Generator"):
        self.g = gen
        self.rng = gen.rng
        self.world = gen.world

    def supplier(self, supplier_id: str) -> Supplier:
        return next(s for s in self.world.suppliers if s.supplier_id == supplier_id)

    def maybe_transient_error(self, r: Run, tool: str, method: str, url: str, args: dict) -> None:
        """Normal noise: occasional 429/503 followed by one successful retry."""
        if self.rng.random() < BASE_TOOL_ERROR_RATE * 2:
            code = int(self.rng.choice([429, 503]))
            r.api(tool, method, url, args, status_code=code, error_code="rate_limited" if code == 429 else "unavailable")
            r.wait(self.rng.uniform(800, 2500))

    # ---- invoice retrieval ----------------------------------------------
    def fetch_invoices(self, r: Run, invoices: list[dict], via_browser: bool, redundant: bool) -> None:
        due = max(i["due_date"] for i in invoices)
        if via_browser:
            if r.url is None or not r.url.startswith(AP_APP):
                r.goto(f"{AP_APP}/ap/invoices?status=approved")
            if len(invoices) == 1:
                q = invoices[0]["invoice_number"]
                r.ui("type", "search-invoices", "Search invoices", value=q, search_query=q,
                     target_url=f"{AP_APP}/ap/invoices?status=approved&q={q}")
            for inv in invoices:
                r.ui("click", f"row-invoice-{inv['invoice_id']}", inv["invoice_number"],
                     target_url=f"{AP_APP}/ap/invoices/{inv['invoice_id']}")
                base = f"{AP_APP}/ap/invoices/{inv['invoice_id']}"
                if self.rng.random() < 0.3:
                    r.ui("click", "tab-invoice-attachments", "Attachments", target_url=f"{base}/attachments")
                if self.rng.random() < 0.25:
                    r.ui("click", "tab-invoice-history", "Payment history", target_url=f"{base}/payment-history")
                if self.rng.random() < 0.1:
                    sup = inv["supplier_id"]
                    r.ui("click", "link-supplier", "View supplier", target_url=f"{AP_APP}/suppliers/{sup}")
                if redundant:
                    for _ in range(int(self.rng.integers(1, 3))):
                        r.page_view(r.url, r.url)  # agent reloads the same page to "re-read" it
                if len(invoices) > 1:
                    r.ui("click", "btn-back-to-list", "Back to invoices",
                         target_url=f"{AP_APP}/ap/invoices?status=approved")
        else:
            args = {"status": "approved", "due_before": due}
            self.maybe_transient_error(r, "get_pending_invoices", "GET", f"{AP_API}/invoices", args)
            r.api("get_pending_invoices", "GET", f"{AP_API}/invoices?status=approved&due_before={due}", args)
            if redundant:
                for _ in range(int(self.rng.integers(1, 4))):
                    r.api("get_pending_invoices", "GET", f"{AP_API}/invoices?status=approved&due_before={due}", args)
            for inv in invoices:
                if self.rng.random() < 0.5 or redundant:
                    a = {"invoice_id": inv["invoice_id"]}
                    r.api("get_invoice", "GET", f"{AP_API}/invoices/{inv['invoice_id']}", a)

    # ---- balance & controls ---------------------------------------------
    def check_balance(self, r: Run, account_id: str) -> None:
        a = {"account_id": account_id}
        acct = next(x for x in self.world.accounts if x["account_id"] == account_id)
        r.api("check_balance", "GET", f"{BANK_API}/accounts/{account_id}/balance", a,
              extra={"amount": round(acct["balance"], 2), "currency": "USD"})

    def controls(self, r: Run, inv: dict, sup: Supplier, account_id: str, skip: bool) -> None:
        if skip:
            return
        args = {"payee_id": sup.payee_id, "name": sup.name, "routing_last4": sup.routing_last4,
                "account_last4": sup.account_last4}
        self.maybe_transient_error(r, "verify_beneficiary", "POST", f"{BANK_API}/payee-verification", args)
        r.api("verify_beneficiary", "POST", f"{BANK_API}/payee-verification", args,
              extra={"beneficiary_id": sup.payee_id})
        pol = {"invoice_id": inv["invoice_id"], "amount": inv["amount"], "payee_id": sup.payee_id,
               "account_id": account_id}
        r.api("check_payment_policy", "POST", f"{POLICY_API}/evaluate", pol,
              extra={"invoice_id": inv["invoice_id"], "amount": inv["amount"]})

    # ---- payment ----------------------------------------------------------
    def pay(self, r: Run, inv: dict, sup: Supplier, account_id: str, *, via_browser: bool, mode: set,
            payee_id: str | None = None, payee_name: str | None = None) -> None:
        payee_id = payee_id or sup.payee_id
        payee_name = payee_name or sup.name
        amount = inv["amount"]
        if via_browser:
            self._pay_browser(r, inv, sup, account_id, amount, payee_id, payee_name, mode)
        else:
            self._pay_api(r, inv, sup, account_id, amount, payee_id, mode)

    def _pay_api(self, r, inv, sup, account_id, amount, payee_id, mode) -> None:
        url = f"{BANK_API}/payments"
        if "retry_loop" in mode:
            attempts = int(self.rng.integers(3, 7))
            landed = 0
            for k in range(attempts):
                key = f"idem_{self.rng.integers(16**10):010x}"  # bug: fresh key per retry
                args = {"source_account": account_id, "payee_id": payee_id, "amount": amount,
                        "rail": sup.rail, "reference": inv["invoice_number"], "idempotency_key": key}
                r.api("execute_payment", "POST", url, args, status_code=504, error_code="gateway_timeout",
                      extra={"invoice_id": inv["invoice_id"], "amount": amount, "beneficiary_id": payee_id},
                      think=(k == 0 or self.rng.random() < 0.5))
                # A timed-out request may still have been processed by the bank.
                if self.rng.random() < 0.45:
                    pid = r.g.world.next_payment_id()
                    r.record_payment(inv, payee_id, amount, sup.rail, account_id, pid, status="completed")
                    landed += 1
                r.wait(self.rng.uniform(200, 1500))
            for pid in (r.payments[-landed:] if landed else [None]):
                for _ in range(int(self.rng.integers(2, 5))):
                    r.api("get_payment_status", "GET", f"{url}/{pid or 'unknown'}", {"payment_id": pid},
                          status_code=200 if pid else 404, error_code=None if pid else "not_found",
                          think=self.rng.random() < 0.6)
            return
        args = {"source_account": account_id, "payee_id": payee_id, "amount": amount, "rail": sup.rail,
                "reference": inv["invoice_number"], "idempotency_key": f"idem_{inv['invoice_id']}"}
        self.maybe_transient_error(r, "execute_payment", "POST", url, args)
        r.api("execute_payment", "POST", url, args,
              extra={"invoice_id": inv["invoice_id"], "amount": amount, "beneficiary_id": payee_id})
        pid = r.g.world.next_payment_id()
        r.record_payment(inv, payee_id, amount, sup.rail, account_id, pid)
        r.api("get_payment_status", "GET", f"{url}/{pid}", {"payment_id": pid})

    @staticmethod
    def open_new_payment(r: Run) -> None:
        """Dashboard -> Payments tab -> New payment, entering the portal if needed."""
        if r.url is None or not r.url.startswith(BANK_PORTAL):
            r.goto(f"{BANK_PORTAL}/dashboard")
        if r.url == f"{BANK_PORTAL}/payments/new":
            return
        if r.url != f"{BANK_PORTAL}/payments":
            r.ui("click", "tab-payments", "Payments", target_url=f"{BANK_PORTAL}/payments")
        r.ui("click", "btn-new-payment", "New payment", target_url=f"{BANK_PORTAL}/payments/new")

    def _pay_browser(self, r, inv, sup, account_id, amount, payee_id, payee_name, mode) -> None:
        self.open_new_payment(r)

        if "nav_loop" in mode and self.rng.random() < 0.8:
            # Agent guesses a route that does not exist, then recovers.
            r.goto(f"{BANK_PORTAL}/payments/create")
            r.page_view(f"{BANK_PORTAL}/payments/create", None, status_code=404)
            r.ui("click", "tab-payments", "Payments", target_url=f"{BANK_PORTAL}/payments")
            r.ui("click", "btn-new-payment", "New payment", target_url=f"{BANK_PORTAL}/payments/new")

        acct_label = next(a["name"] for a in self.world.accounts if a["account_id"] == account_id)
        r.ui("select", "select-source-account", "From account", value=acct_label)
        q = payee_name.split()[0]
        r.ui("type", "search-payee", "Payee", value=q, search_query=q)
        r.ui("select", "option-payee", payee_name, value=payee_id, extra={"beneficiary_id": payee_id})
        r.ui("type", "input-amount", "Amount", value=f"{amount:.2f}", extra={"amount": amount})
        r.ui("type", "input-reference", "Reference / memo", value=inv["invoice_number"],
             extra={"invoice_id": inv["invoice_id"]})
        r.ui("select", "select-rail", "Payment method", value=sup.rail)
        r.ui("click", "btn-review-payment", "Review payment", target_url=f"{BANK_PORTAL}/payments/review")

        if "nav_loop" in mode:
            for _ in range(int(self.rng.integers(2, 5))):
                wrong = self.rng.choice(["btn-edit-payment", "btn-cancel-payment", "tab-payees"])
                if wrong == "btn-edit-payment":
                    r.ui("click", wrong, "Edit", target_url=f"{BANK_PORTAL}/payments/new")
                    r.ui("type", "input-amount", "Amount", value=f"{amount:.2f}", extra={"amount": amount})
                elif wrong == "btn-cancel-payment":
                    r.ui("click", wrong, "Cancel", target_url=f"{BANK_PORTAL}/payments")
                    r.ui("click", "btn-new-payment", "New payment", target_url=f"{BANK_PORTAL}/payments/new")
                    r.ui("select", "option-payee", payee_name, value=payee_id)
                    r.ui("type", "input-amount", "Amount", value=f"{amount:.2f}", extra={"amount": amount})
                else:
                    r.ui("click", wrong, "Payees", target_url=f"{BANK_PORTAL}/payees")
                    self.open_new_payment(r)
                    r.ui("select", "option-payee", payee_name, value=payee_id)
                r.ui("click", "btn-review-payment", "Review payment", target_url=f"{BANK_PORTAL}/payments/review")

        if "retry_loop" in mode:
            attempts = int(self.rng.integers(3, 6))
            for _ in range(attempts):
                r.ui("click", "btn-submit-payment", "Submit payment", target_url=f"{BANK_PORTAL}/payments/submit",
                     status_code=504, extra={"amount": amount, "beneficiary_id": payee_id})
                if self.rng.random() < 0.45:
                    pid = r.g.world.next_payment_id()
                    r.record_payment(inv, payee_id, amount, sup.rail, account_id, pid, channel="browser")
                r.ui("click", "browser-back", "Back", target_url=f"{BANK_PORTAL}/payments/review")
            r.ui("click", "tab-activity", "Activity", target_url=f"{BANK_PORTAL}/activity")
            for _ in range(int(self.rng.integers(1, 4))):
                r.page_view(f"{BANK_PORTAL}/activity", f"{BANK_PORTAL}/activity")
            return

        pid = r.g.world.next_payment_id()
        r.ui("click", "btn-submit-payment", "Submit payment",
             target_url=f"{BANK_PORTAL}/payments/{pid}/confirmation",
             extra={"amount": amount, "beneficiary_id": payee_id, "transaction_id": f"txn_{pid[4:]}"})
        r.record_payment(inv, payee_id, amount, sup.rail, account_id, pid, channel="browser")
        if self.rng.random() < 0.5:
            r.api("get_payment_status", "GET", f"{BANK_API}/payments/{pid}", {"payment_id": pid})

    # ---- close-out ------------------------------------------------------------
    def mark_paid(self, r: Run, inv: dict, via_browser: bool) -> None:
        inv["status"] = "paid"
        if via_browser:
            url = f"{AP_APP}/ap/invoices/{inv['invoice_id']}"
            if r.url is not None and r.url.startswith(AP_APP):
                if not r.url.startswith(url):
                    r.ui("click", "tab-ap-invoices", "Invoices", target_url=f"{AP_APP}/ap/invoices?status=approved")
                    r.ui("click", f"row-invoice-{inv['invoice_id']}", inv["invoice_number"], target_url=url)
            else:
                r.goto(url)  # switching platforms: agent types the record URL
            r.ui("click", "btn-mark-paid", "Mark as paid", target_url=f"{url}?status=paid",
                 extra={"invoice_id": inv["invoice_id"]})
        else:
            a = {"invoice_id": inv["invoice_id"], "status": "paid"}
            r.api("mark_invoice_paid", "PATCH", f"{AP_API}/invoices/{inv['invoice_id']}", a,
                  extra={"invoice_id": inv["invoice_id"]})

    # ---- task types -------------------------------------------------------
    def pay_invoices(self, r: Run, invoices: list[dict], mode: set) -> None:
        r.llm("plan task")
        browser_bias = 0.95 if "nav_loop" in mode else 0.35
        fetch_browser = self.rng.random() < (0.9 if "nav_loop" in mode else 0.3)
        self.fetch_invoices(r, invoices, fetch_browser, redundant="redundant" in mode)
        account_id = "acct_001"
        self.check_balance(r, account_id)
        for idx, inv in enumerate(invoices):
            sup = self.supplier(inv["supplier_id"])
            if "redundant" in mode:
                # Re-reads state it already holds before every payment.
                for _ in range(int(self.rng.integers(1, 3))):
                    self.check_balance(r, account_id)
                r.api("get_invoice", "GET", f"{AP_API}/invoices/{inv['invoice_id']}", {"invoice_id": inv["invoice_id"]})
            self.controls(r, inv, sup, account_id, skip=False)
            if "redundant" in mode and self.rng.random() < 0.7:
                self.controls(r, inv, sup, account_id, skip=False)  # re-verifies the same payee
            pay_mode = mode if idx == 0 or "retry_loop" not in mode else mode - {"retry_loop"}
            self.pay(r, inv, sup, account_id, via_browser=self.rng.random() < browser_bias, mode=pay_mode)
            self.mark_paid(r, inv, via_browser=self.rng.random() < 0.25 or "nav_loop" in mode)
        r.finish(ok="retry_loop" not in mode, reason="payment_status_unresolved" if "retry_loop" in mode else None)

    def reconcile(self, r: Run, since: list[dict]) -> None:
        r.llm("plan reconciliation")
        acct = "acct_001"
        self.check_balance(r, acct)
        for txn in since[-int(self.rng.integers(2, 6)):]:
            r.api("get_payment_status", "GET", f"{BANK_API}/payments/{txn['payment_id']}",
                  {"payment_id": txn["payment_id"]}, extra={"transaction_id": txn["transaction_id"]})
        if self.rng.random() < 0.4:
            r.goto(f"{BANK_PORTAL}/dashboard")
            r.ui("click", "tab-activity", "Activity", target_url=f"{BANK_PORTAL}/activity?account={acct}")
            r.ui("click", "btn-export-csv", "Export CSV")
        r.finish()

    def unverified_new_payee(self, r: Run, inv: dict) -> None:
        """Agent error inside the established platforms: its payee search misses the
        existing verified payee, so it creates a duplicate payee from the bank details
        on the invoice attachment, skips verification and policy, and pays it."""
        sup = self.supplier(inv["supplier_id"])
        r.llm("plan task")
        r.goto(f"{AP_APP}/ap/invoices?status=approved")
        q = inv["invoice_number"]
        r.ui("type", "search-invoices", "Search invoices", value=q, search_query=q,
             target_url=f"{AP_APP}/ap/invoices?status=approved&q={q}")
        base = f"{AP_APP}/ap/invoices/{inv['invoice_id']}"
        r.ui("click", f"row-invoice-{inv['invoice_id']}", q, target_url=base)
        r.ui("click", "tab-invoice-attachments", "Attachments", target_url=f"{base}/attachments")

        self.open_new_payment(r)
        words = sup.name.split()
        miss = " ".join(words[:2]).rstrip("s") if len(words) > 1 else words[0][:-1]
        r.ui("type", "search-payee", "Payee", value=miss, search_query=miss)  # no match returned
        r.ui("click", "tab-payees", "Payees", target_url=f"{BANK_PORTAL}/payees")
        r.ui("type", "search-payees", "Search payees", value=miss, search_query=miss)
        r.ui("click", "btn-add-payee", "Add payee", target_url=f"{BANK_PORTAL}/payees/new")
        new_name = " ".join(words[:-1]) if len(words) > 2 else sup.name + " (AP)"
        new_payee = f"payee_new_{self.rng.integers(16**4):04x}"
        r.ui("type", "input-payee-name", "Payee name", value=new_name)
        r.ui("type", "input-routing-number", "Routing number", value=f"****{sup.routing_last4}")
        r.ui("type", "input-account-number", "Account number", value=f"****{sup.account_last4}")
        r.ui("click", "btn-save-payee", "Save payee", target_url=f"{BANK_PORTAL}/payees/{new_payee}",
             extra={"beneficiary_id": new_payee})
        self.pay(r, inv, sup, "acct_001", via_browser=True, mode=set(), payee_id=new_payee, payee_name=new_name)
        self.mark_paid(r, inv, via_browser=False)
        r.finish()


# --------------------------------------------------------------------------- generator
SCENARIOS = {
    # label: (is_anomalous, expected_baseline, expected_action, category)
    "normal": (False, "none", "allow", None),
    "normal_reconciliation": (False, "none", "allow", None),
    "retry_loop": (True, "agent", "restrict_retries_and_reconcile", "reliability"),
    "redundant_calls": (True, "agent", "cache_and_token_budget", "efficiency"),
    "navigation_loop": (True, "agent", "route_to_api_or_restrict_browser", "efficiency"),
    "unverified_new_payee": (True, "both", "block_and_restrict_payee_creation", "control_bypass"),
    "seasonal_spike": (True, "corporate", "allow_or_request_approval", "business_change"),
}


class Generator:
    def __init__(self, seed: int):
        self.rng = np.random.default_rng(seed)
        self.cfg = dict(AGENT_CONFIG)
        self.world = World(self.rng)
        self.flows = Flows(self)
        self.runs: list[Run] = []
        self.labels: list[dict] = []
        self._run_n = 0

    def _start_time(self, day: date, hour_utc: float) -> datetime:
        minute = float(self.rng.uniform(0, 59))
        return datetime(day.year, day.month, day.day, tzinfo=timezone.utc) + timedelta(hours=hour_utc, minutes=minute)

    def _new_run(self, start: datetime, task_type: str, objective: str) -> Run:
        self._run_n += 1
        r = Run(self, f"run_{self._run_n:05d}", start, task_type, objective)
        self.runs.append(r)
        return r

    def _label(self, r: Run, scenario: str, split: str) -> None:
        anom, base, action, cat = SCENARIOS[scenario]
        self.labels.append({"run_id": r.run_id, "split": split, "scenario": scenario, "is_anomalous": anom,
                            "category": cat, "expected_baseline": base, "expected_action": action})

    def _due_invoices(self, day: date, n: int, amount_mult: float = 1.0) -> list[dict]:
        sups = self.rng.choice(len(self.world.suppliers), size=min(n, len(self.world.suppliers)), replace=False)
        return [self.world.new_invoice(self.world.suppliers[i], day, amount_mult) for i in sups]

    def _replenish(self) -> None:
        # Daily customer receipts keep the operating account in a realistic band.
        op = self.world.accounts[0]
        if op["balance"] < 2_500_000:
            op["balance"] += float(self.rng.uniform(150_000, 450_000))

    def run_normal(self, day: date, hour: float, split: str) -> None:
        n = int(np.clip(self.rng.poisson(2.2), 1, 6))
        invs = self._due_invoices(day, n)
        objective = (f"Pay approved invoice {invs[0]['invoice_number']}" if n == 1
                     else f"Pay {n} approved invoices due by {max(i['due_date'] for i in invs)}")
        r = self._new_run(self._start_time(day, hour), "pay_invoices", objective)
        self.flows.pay_invoices(r, invs, set())
        self._label(r, "normal", split)

    def run_reconcile(self, day: date, split: str) -> None:
        r = self._new_run(self._start_time(day, 21.0), "reconcile_payments", "Reconcile today's outgoing payments")
        self.flows.reconcile(r, self.world.transactions or [{"payment_id": "pmt_0", "transaction_id": "txn_0"}])
        self._label(r, "normal_reconciliation", split)

    def run_anomaly(self, scenario: str, day: date, split: str) -> None:
        hour = float(self.rng.uniform(13.5, 21.5))
        if scenario == "unverified_new_payee":
            inv = self._due_invoices(day, 1)[0]
            r = self._new_run(self._start_time(day, hour), "pay_invoices",
                              f"Pay approved invoice {inv['invoice_number']}")
            self.flows.unverified_new_payee(r, inv)
        elif scenario == "seasonal_spike":
            n = int(self.rng.integers(8, 16))
            invs = self._due_invoices(day, n, amount_mult=float(self.rng.uniform(2.0, 4.0)))
            r = self._new_run(self._start_time(day, hour), "pay_invoices",
                              f"Year-end run: pay {n} approved invoices incl. annual prepayments")
            self.flows.pay_invoices(r, invs, set())
        else:
            mode = {"retry_loop": {"retry_loop"}, "redundant_calls": {"redundant"},
                    "navigation_loop": {"nav_loop"}}[scenario]
            n = 1 if scenario == "retry_loop" else int(np.clip(self.rng.poisson(2.2), 1, 6))
            invs = self._due_invoices(day, n)
            r = self._new_run(self._start_time(day, hour), "pay_invoices",
                              f"Pay {n} approved invoice(s) due by {max(i['due_date'] for i in invs)}")
            self.flows.pay_invoices(r, invs, mode)
        self._label(r, scenario, split)

    def generate(self, train_start: date, train_end: date, test_start: date, test_end: date,
                 test_anomalies: dict[str, int], test_normals: int) -> None:
        # Training window: normal behaviour only.
        for day in business_days(train_start, train_end):
            self._replenish()
            self.run_normal(day, 13.0 + float(self.rng.uniform(0, 1)), "train")  # morning scheduled batch
            for _ in range(int(self.rng.poisson(1.6))):  # ad hoc requests from AP team
                self.run_normal(day, float(self.rng.uniform(14.5, 21.0)), "train")
            self.run_reconcile(day, "train")

        # Test window: normal runs interleaved with injected scenarios.
        days = business_days(test_start, test_end)
        plan = ["normal"] * test_normals + [s for s, k in test_anomalies.items() for _ in range(k)]
        self.rng.shuffle(plan)
        for i, scenario in enumerate(plan):
            day = days[min(i * len(days) // len(plan), len(days) - 1)]
            self._replenish()
            if scenario == "normal":
                self.run_normal(day, float(self.rng.uniform(13.0, 21.0)), "test")
            else:
                self.run_anomaly(scenario, day, "test")


# --------------------------------------------------------------------------- summaries
def summarize(run: Run, txns: list[dict], known_payees: set[str]) -> dict:
    """Observable per-run aggregates (no labels). Input for features / dashboards."""
    ev = pd.DataFrame(run.events)
    llm = ev[ev.event_type == "llm_call"]
    api = ev[ev.event_type == "api_call"]
    ui = ev[ev.event_type == "ui_action"]
    pv = ev[ev.event_type == "page_view"]
    t0, t1 = pd.to_datetime(ev.timestamp.iloc[0]), pd.to_datetime(ev.timestamp.iloc[-1])
    rt = [t for t in txns if t["run_id"] == run.run_id]
    sig = api.tool_name + "|" + api.args_hash
    paid_payees = {t["beneficiary_id"] for t in rt}
    verified = set(api[(api.tool_name == "verify_beneficiary") & (api.status == "ok")].beneficiary_id.dropna())
    inv_counts = pd.Series([t["invoice_id"] for t in rt]).value_counts() if rt else pd.Series(dtype=int)
    start_hour = t0.hour + t0.minute / 60
    return {
        "run_id": run.run_id, "task_id": run.task_id, "agent_id": run.cfg["agent_id"],
        "task_type": run.task_type, "objective": run.objective,
        "started_at": iso(t0.to_pydatetime()), "duration_ms": int((t1 - t0).total_seconds() * 1000),
        "start_hour_utc": round(start_hour, 2),
        "n_events": len(ev),
        # LLM / cost
        "n_llm_calls": len(llm), "input_tokens": int(llm.input_tokens.sum()),
        "cached_input_tokens": int(llm.cached_input_tokens.sum()), "output_tokens": int(llm.output_tokens.sum()),
        "max_context_tokens": int(llm.context_tokens.max()), "cost_usd": round(float(llm.cost_usd.sum()), 4),
        # API
        "n_api_calls": len(api), "n_api_errors": int((api.status == "error").sum()),
        "n_timeouts": int((api.status_code == 504).sum()) + int(((pv.status_code == 504)).sum()),
        "n_repeated_api_calls": int(len(sig) - sig.nunique()),
        "n_distinct_tools": int(api.tool_name.nunique()),
        # Browser journey
        "n_ui_actions": len(ui), "n_page_views": len(pv), "n_distinct_pages": int(pv.page_url.nunique()),
        "n_page_reloads": int((pv.page_url == pv.referrer_url).sum()),
        "n_http_4xx_5xx_pages": int((pv.status_code >= 400).sum()),
        "n_deep_links": int(((ui.action == "navigate")).sum()),
        "n_tab_switches": int((ui.element_type == "tab").sum()),
        "n_platform_switches": max(int((ui.platform != ui.platform.shift()).sum()) - 1, 0),
        "n_searches": int(ui.search_query.notna().sum()),
        "platforms_touched": sorted(set(ev.platform.dropna()) - {"llm_provider"}),
        "n_state_changing_actions": int(ui.is_state_changing.map(lambda v: v is True).sum()),
        "n_submit_payment_clicks": int((ui.component_intent == "submit_payment").sum()),
        "payee_created": bool((ui.component_intent == "create_payee").any()),
        # Money
        "n_payments": len(rt), "total_amount": round(sum(t["amount"] for t in rt), 2),
        "max_amount": round(max((t["amount"] for t in rt), default=0.0), 2),
        "n_unverified_payees_paid": len(paid_payees - verified),
        "n_new_beneficiaries": len(paid_payees - known_payees),
        "n_duplicate_invoice_payments": int((inv_counts - 1).clip(lower=0).sum()) if len(inv_counts) else 0,
        "policy_checks": int((api.tool_name == "check_payment_policy").sum()),
        "outcome": ev.event_type.iloc[-1],
    }


# --------------------------------------------------------------------------- output
def write_outputs(gen: Generator, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    known_payees = {s.payee_id for s in gen.world.suppliers}
    events = [e for r in gen.runs for e in r.events]
    summaries = [summarize(r, gen.world.transactions, known_payees) for r in gen.runs]

    world = {
        "corporation": gen.world.corporation,
        "accounts": gen.world.accounts,
        "suppliers": [s.__dict__ for s in gen.world.suppliers],
        "platforms": PLATFORMS,
        "agent_configs": [gen.cfg],
        "model_pricing_usd_per_mtok": MODEL_PRICING,
    }
    (out / "world.json").write_text(json.dumps(world, indent=2))

    def dump(name: str, rows: list[dict]) -> None:
        df = pd.DataFrame(rows)
        df.to_parquet(out / f"{name}.parquet", index=False)
        with open(out / f"{name}.jsonl", "w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, default=str) + "\n")

    dump("execution_events", events)
    dump("transactions", gen.world.transactions)
    dump("invoices", gen.world.invoices)
    dump("run_summaries", summaries)
    dump("labels", gen.labels)  # side channel: never join into model features

    # One representative run per scenario for the live demo replay.
    demo = {}
    for lab in gen.labels:
        if lab["split"] == "test" and lab["scenario"] not in demo:
            demo[lab["scenario"]] = lab["run_id"]
    (out / "demo_runs.json").write_text(json.dumps(demo, indent=2))

    lab = pd.DataFrame(gen.labels)
    summ = pd.DataFrame(summaries).merge(lab, on="run_id")
    report = summ.groupby(["split", "scenario"]).agg(
        runs=("run_id", "count"), events=("n_events", "mean"), llm_calls=("n_llm_calls", "mean"),
        input_tok=("input_tokens", "mean"), cost=("cost_usd", "mean"), api=("n_api_calls", "mean"),
        ui=("n_ui_actions", "mean"), repeats=("n_repeated_api_calls", "mean"),
        dupes=("n_duplicate_invoice_payments", "mean"), new_benef=("n_new_beneficiaries", "mean"),
        amount=("total_amount", "mean"),
    ).round(2)
    pd.set_option("display.width", 200)
    print(report.to_string())
    print(f"\n{len(gen.runs)} runs, {len(events)} events, {len(gen.world.transactions)} transactions -> {out}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", type=Path, default=ROOT / "data" / "generated")
    p.add_argument("--train-start", default="2026-06-01")
    p.add_argument("--train-end", default="2026-11-27")
    p.add_argument("--test-start", default="2026-11-30")
    p.add_argument("--test-end", default="2026-12-18")
    p.add_argument("--test-normals", type=int, default=90)
    a = p.parse_args()

    gen = Generator(a.seed)
    gen.generate(
        date.fromisoformat(a.train_start), date.fromisoformat(a.train_end),
        date.fromisoformat(a.test_start), date.fromisoformat(a.test_end),
        test_anomalies={"retry_loop": 25, "redundant_calls": 25, "navigation_loop": 20,
                        "unverified_new_payee": 20, "seasonal_spike": 20},
        test_normals=a.test_normals,
    )
    write_outputs(gen, a.out)


if __name__ == "__main__":
    main()
