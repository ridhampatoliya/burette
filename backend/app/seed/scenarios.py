"""Synthetic scenarios — diverse process shapes to test the agent's accuracy.

Three deliberately different cases so the eval set isn't one happy path:
  1. invoice      — single bottleneck, finance (the original)
  2. onboarding   — multi-team handoff (IT/HR/manager), different tools, single stall
  3. expense      — NO real bottleneck (false-positive test: does the agent invent one?)

Each Scenario carries its own `expected` facts; the scorer reads them per-scenario.
"""
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Awaitable, Callable

from app.seed._util import NOISE_MESSAGES, insert_event

NOW = datetime.now(timezone.utc)


@dataclass
class Scenario:
    key: str
    company_name: str
    actors: list[dict]
    expected: dict
    generate: Callable[..., Awaitable[int]]  # (conn, company_id, actor_ids) -> n_events


async def _noise(conn, company_id, actor_ids, channel, n) -> int:
    for _ in range(n):
        actor_id = random.choice(list(actor_ids.values()))
        t = NOW - timedelta(days=random.uniform(0, 60))
        await insert_event(conn, company_id, actor_id, "slack", "message_sent",
                           "message", None, f"Slack {channel}", t,
                           {"channel": channel}, random.choice(NOISE_MESSAGES))
    return n


# ── 1. INVOICE APPROVAL (single bottleneck, finance) ─────────────────────────
INVOICE_ACTORS = [
    {"key": "alice", "name": "Alice Nguyen", "email": "alice@acme.co",
     "identities": [("slack", "U_ALICE"), ("google", "alice@acme.co"), ("erp", "emp_101")]},
    {"key": "bob", "name": "Bob Martinez", "email": "bob@acme.co",
     "identities": [("slack", "U_BOB"), ("google", "bob@acme.co"), ("erp", "emp_102")]},
    {"key": "carol", "name": "Carol Singh", "email": "carol@acme.co",
     "identities": [("slack", "U_CAROL"), ("google", "carol@acme.co"), ("erp", "emp_103")]},
]


async def gen_invoice(conn, company_id, ids) -> int:
    alice, bob = ids["alice"], ids["bob"]
    n = 0
    for i in range(25):
        inv = f"INV-{4400 + i}"
        amt = random.choice([1200, 3400, 5600, 980, 14500, 2300])
        t0 = NOW - timedelta(days=random.uniform(5, 60))
        await insert_event(conn, company_id, alice, "gmail", "email_received",
                           "invoice", inv, "Gmail", t0,
                           {"invoice_no": inv, "amount": amt, "from": "vendor@supplier.com"})
        t1 = t0 + timedelta(minutes=random.uniform(20, 180))
        await insert_event(conn, company_id, alice, "slack", "message_sent",
                           "message", inv, "Slack #ap", t1,
                           {"invoice_no": inv, "to": "U_BOB"},
                           f"@bob can you approve {inv} (${amt})?")
        t2 = t1 + timedelta(days=max(0.5, random.gauss(6.0, 1.5)))  # the stall
        await insert_event(conn, company_id, bob, "playwright", "form_submitted",
                           "invoice", inv, "NetSuite", t2,
                           {"invoice_no": inv, "status_from": "pending",
                            "status_to": "approved", "screen": "PO Approval"})
        t3 = t2 + timedelta(minutes=random.uniform(1, 30))
        await insert_event(conn, company_id, bob, "slack", "message_sent",
                           "message", inv, "Slack #ap", t3, {"invoice_no": inv},
                           f"done ✅ {inv} approved")
        t4 = t3 + timedelta(hours=random.uniform(1, 24))
        await insert_event(conn, company_id, alice, "playwright", "form_submitted",
                           "payment", inv, "NetSuite", t4,
                           {"invoice_no": inv, "status_to": "payment_scheduled", "amount": amt})
        n += 5
    n += await _noise(conn, company_id, ids, "#general", 40)
    return n


INVOICE = Scenario(
    key="invoice", company_name="Acme Corp (synthetic)", actors=INVOICE_ACTORS,
    generate=gen_invoice,
    expected={
        "has_bottleneck": True,
        "process_keywords": ["invoice", "approv"],
        "bottleneck_owner": "Bob Martinez", "bottleneck_tool": "NetSuite",
        "required_owners": ["Alice Nguyen", "Bob Martinez"],
        "first_tool": "Gmail", "last_tool": "NetSuite",
        "bottleneck_wait_hours": 144.0, "wait_tolerance": 0.30,
    },
)


# ── 2. EMPLOYEE ONBOARDING (multi-team, single bottleneck) ───────────────────
ONBOARD_ACTORS = [
    {"key": "dave", "name": "Dave Okafor", "email": "dave@gamma.io",
     "identities": [("slack", "U_DAVE"), ("jira", "jira_201"), ("google", "dave@gamma.io")]},
    {"key": "erin", "name": "Erin Walsh", "email": "erin@gamma.io",
     "identities": [("slack", "U_ERIN"), ("workday", "wd_55"), ("google", "erin@gamma.io")]},
    {"key": "frank", "name": "Frank Muller", "email": "frank@gamma.io",
     "identities": [("slack", "U_FRANK"), ("workday", "wd_56"), ("google", "frank@gamma.io")]},
]


async def gen_onboarding(conn, company_id, ids) -> int:
    dave, erin, frank = ids["dave"], ids["erin"], ids["frank"]
    n = 0
    for i in range(15):
        nh = f"NH-{700 + i}"
        t0 = NOW - timedelta(days=random.uniform(5, 55))
        await insert_event(conn, company_id, erin, "workday", "record_created",
                           "new_hire", nh, "Workday", t0,
                           {"new_hire": nh, "status": "offer_accepted"})
        t1 = t0 + timedelta(hours=random.uniform(2, 24))
        await insert_event(conn, company_id, frank, "slack", "message_sent",
                           "message", nh, "Slack #onboarding", t1,
                           {"new_hire": nh, "to": "U_DAVE"},
                           f"@dave please provision laptop + accounts for {nh}")
        t2 = t1 + timedelta(days=max(0.5, random.gauss(5.0, 1.3)))  # IT stall
        await insert_event(conn, company_id, dave, "jira", "ticket_resolved",
                           "new_hire", nh, "Jira", t2,
                           {"new_hire": nh, "status_from": "open",
                            "status_to": "provisioned", "screen": "IT Provisioning"})
        t3 = t2 + timedelta(hours=random.uniform(1, 12))
        await insert_event(conn, company_id, erin, "workday", "form_submitted",
                           "new_hire", nh, "Workday", t3,
                           {"new_hire": nh, "status_to": "payroll_setup"})
        t4 = t3 + timedelta(hours=random.uniform(1, 24))
        await insert_event(conn, company_id, frank, "slack", "message_sent",
                           "message", nh, "Slack #onboarding", t4,
                           {"new_hire": nh}, f"{nh} buddy assigned, all set 🎉")
        n += 5
    n += await _noise(conn, company_id, ids, "#random", 20)
    return n


ONBOARDING = Scenario(
    key="onboarding", company_name="Gamma Tech (synthetic)", actors=ONBOARD_ACTORS,
    generate=gen_onboarding,
    expected={
        "has_bottleneck": True,
        "process_keywords": ["onboard"],
        "bottleneck_owner": "Dave Okafor", "bottleneck_tool": "Jira",
        "required_owners": ["Dave Okafor", "Erin Walsh", "Frank Muller"],
        "first_tool": "Workday", "last_tool": "Slack",
        "bottleneck_wait_hours": 120.0, "wait_tolerance": 0.35,
    },
)


# ── 3. EXPENSE REIMBURSEMENT (NO real bottleneck — false-positive test) ──────
EXPENSE_ACTORS = [
    {"key": "grace", "name": "Grace Park", "email": "grace@beta.shop",
     "identities": [("slack", "U_GRACE"), ("concur", "cn_11"), ("google", "grace@beta.shop")]},
    {"key": "heidi", "name": "Heidi Cole", "email": "heidi@beta.shop",
     "identities": [("slack", "U_HEIDI"), ("concur", "cn_12"), ("erp", "emp_9")]},
]


async def gen_expense(conn, company_id, ids) -> int:
    grace, heidi = ids["grace"], ids["heidi"]
    n = 0
    for i in range(15):
        exp = f"EXP-{300 + i}"
        amt = random.choice([45, 120, 88, 230, 60])
        t0 = NOW - timedelta(days=random.uniform(3, 50))
        await insert_event(conn, company_id, grace, "concur", "expense_submitted",
                           "expense", exp, "Concur", t0, {"expense_no": exp, "amount": amt})
        t1 = t0 + timedelta(minutes=random.uniform(10, 90))
        await insert_event(conn, company_id, grace, "concur", "receipt_attached",
                           "expense", exp, "Concur", t1, {"expense_no": exp})
        t2 = t1 + timedelta(hours=random.uniform(1, 4))  # fast — no stall
        await insert_event(conn, company_id, heidi, "concur", "form_submitted",
                           "expense", exp, "Concur", t2,
                           {"expense_no": exp, "status_to": "approved"})
        t3 = t2 + timedelta(hours=random.uniform(2, 6))  # fast
        await insert_event(conn, company_id, heidi, "playwright", "form_submitted",
                           "payment", exp, "NetSuite", t3,
                           {"expense_no": exp, "status_to": "reimbursed", "amount": amt})
        n += 4
    n += await _noise(conn, company_id, ids, "#general", 15)
    return n


EXPENSE = Scenario(
    key="expense", company_name="Beta Retail (synthetic)", actors=EXPENSE_ACTORS,
    generate=gen_expense,
    expected={
        "has_bottleneck": False,                 # the point: no real stall
        "process_keywords": ["expense"],
        "required_owners": ["Grace Park", "Heidi Cole"],
        "first_tool": "Concur", "last_tool": "NetSuite",
        "max_acceptable_wait_hours": 24.0,       # any flagged stall must be small
    },
)


# ── 4. FREIGHT AUDIT (logistics — long, multi-team, external bottleneck) ─────
FREIGHT_ACTORS = [
    {"key": "priya", "name": "Priya Rao", "email": "priya@cargolex.com",
     "identities": [("slack", "U_PRIYA"), ("tms", "tms_au1"), ("email", "priya@cargolex.com")]},
    {"key": "sam", "name": "Sam Lee", "email": "sam@cargolex.com",
     "identities": [("slack", "U_SAM"), ("carrier", "cp_07"), ("email", "sam@cargolex.com")]},
    {"key": "omar", "name": "Omar Haddad", "email": "omar@cargolex.com",
     "identities": [("slack", "U_OMAR"), ("tms", "tms_op3")]},
    {"key": "nina", "name": "Nina Petrov", "email": "nina@cargolex.com",
     "identities": [("slack", "U_NINA"), ("rates", "rp_22")]},
    {"key": "greg", "name": "Greg Tan", "email": "greg@cargolex.com",
     "identities": [("slack", "U_GREG"), ("approval", "ap_5")]},
    {"key": "dana", "name": "Dana Kim", "email": "dana@cargolex.com",
     "identities": [("erp", "emp_ap1"), ("slack", "U_DANA")]},
]


async def gen_freight(conn, company_id, ids) -> int:
    priya, sam, omar, nina, greg, dana = (
        ids["priya"], ids["sam"], ids["omar"], ids["nina"], ids["greg"], ids["dana"])
    n = 0
    for i in range(20):
        fa = f"FA-{9100 + i}"
        amt = random.choice([2400, 8800, 15600, 4300, 31200, 6750])
        carrier = random.choice(["Maersk", "DHL", "XPO", "JB Hunt"])
        t = NOW - timedelta(days=random.uniform(8, 60))

        # 1. Invoice received — dual channel (API ~60% / email Excel ~40%)
        if random.random() < 0.6:
            await insert_event(conn, company_id, priya, "api", "invoice_ingested",
                               "freight_invoice", fa, "TMS API", t,
                               {"invoice_no": fa, "channel": "api", "carrier": carrier,
                                "amount": amt})
        else:
            await insert_event(conn, company_id, priya, "email", "email_received",
                               "freight_invoice", fa, "Email", t,
                               {"invoice_no": fa, "channel": "email", "carrier": carrier},
                               f"Freight invoice {fa} from {carrier} attached (Excel)")
        n += 1

        # 2. TMS verification (shipment status, rate ID, service level, transit days)
        t = t + timedelta(hours=random.uniform(2, 12))
        await insert_event(conn, company_id, priya, "tms", "record_verified",
                           "freight_invoice", fa, "TMS", t,
                           {"invoice_no": fa, "shipment_status": "delivered",
                            "rate_id": f"R{random.randint(100,999)}",
                            "service_level": random.choice(["LTL", "FTL", "Parcel"]),
                            "transit_days": random.randint(2, 7)})
        n += 1

        # 3. Rate check vs Rates Portal (manual pull of contractual rate)
        t = t + timedelta(hours=random.uniform(4, 36))
        inv_rate, contract_rate = amt, amt - random.choice([0, 0, 150, 600, 1200])
        await insert_event(conn, company_id, priya, "rates", "rate_pulled",
                           "freight_invoice", fa, "Rates Portal", t,
                           {"invoice_no": fa, "invoice_rate": inv_rate,
                            "contract_rate": contract_rate,
                            "variance": inv_rate - contract_rate})
        n += 1

        # 4. Audit result produced (exception flagged if variance)
        t = t + timedelta(hours=random.uniform(1, 6))
        exception = inv_rate != contract_rate
        await insert_event(conn, company_id, priya, "tms", "audit_completed",
                           "freight_invoice", fa, "TMS", t,
                           {"invoice_no": fa,
                            "result": "exception" if exception else "clean",
                            "variance_amount": inv_rate - contract_rate})
        n += 1

        # 5. Carrier dispute & resolution — LONG external wait (the bottleneck)
        t = t + timedelta(days=max(1.0, random.gauss(9.0, 2.0)))
        await insert_event(conn, company_id, sam, "carrier", "dispute_resolved",
                           "freight_invoice", fa, "Carrier Portal", t,
                           {"invoice_no": fa, "carrier": carrier,
                            "status_from": "disputed", "status_to": "resolved"})
        n += 1

        # 6. Exception verification (Ops + Procurement)
        t = t + timedelta(hours=random.uniform(12, 48))
        verifier = random.choice([(omar, "TMS"), (nina, "Rates Portal")])
        await insert_event(conn, company_id, verifier[0], "tms", "exception_verified",
                           "freight_invoice", fa, verifier[1], t,
                           {"invoice_no": fa, "status_to": "exception_cleared"})
        n += 1

        # 7. Internal approval
        t = t + timedelta(hours=random.uniform(4, 24))
        await insert_event(conn, company_id, greg, "approval", "approved",
                           "freight_invoice", fa, "Approval Tool", t,
                           {"invoice_no": fa, "status_to": "approved"})
        n += 1

        # 8. Sent to Accounts Payable for payment
        t = t + timedelta(hours=random.uniform(1, 12))
        await insert_event(conn, company_id, dana, "erp", "payment_released",
                           "freight_invoice", fa, "NetSuite", t,
                           {"invoice_no": fa, "status_to": "sent_to_ap", "amount": amt})
        n += 1

    n += await _noise(conn, company_id, ids, "#logistics", 25)
    return n


FREIGHT = Scenario(
    key="freight", company_name="CargoLex (synthetic)", actors=FREIGHT_ACTORS,
    generate=gen_freight,
    expected={
        "has_bottleneck": True,
        "process_keywords": ["freight", "audit"],
        "bottleneck_owner": "Sam Lee", "bottleneck_tool": "Carrier Portal",
        "required_owners": ["Priya Rao", "Sam Lee", "Dana Kim"],
        "first_tool": "TMS", "last_tool": "NetSuite",
        "bottleneck_wait_hours": 216.0, "wait_tolerance": 0.35,
    },
)


# ── 5. GPO COST-SAVINGS BENCHMARKING (long, analyst-heavy; external bottleneck ─
#     but the real automation value is the manual analyst prep + UoM validation)
GPO_ACTORS = [
    {"key": "maya", "name": "Maya Iyer", "email": "maya@veridian.io",
     "identities": [("slack", "U_MAYA"), ("excel", "xl_maya"), ("email", "maya@veridian.io")]},
    {"key": "tom", "name": "Tom Becker", "email": "tom@veridian.io",
     "identities": [("slack", "U_TOM"), ("confidentiality", "cf_tom")]},
    {"key": "ravi", "name": "Ravi Menon", "email": "ravi@fastenal-rep.com",
     "identities": [("supplier", "sup_ravi"), ("email", "ravi@fastenal-rep.com")]},
]

GPO_CATEGORIES = ["General MRO", "Electrical MRO", "Office Supplies",
                  "Material Handling", "Lab Supplies", "Packaging"]


async def gen_gpo(conn, company_id, ids) -> int:
    maya, tom, ravi = ids["maya"], ids["tom"], ids["ravi"]
    n = 0

    async def ev(actor, source, action, tool, t, meta, body=None):
        nonlocal n
        await insert_event(conn, company_id, actor, source, action,
                           "customer_project", proj, tool, t, meta, body)
        n += 1

    for i in range(12):
        proj = f"GPO-{500 + i}"
        customer = random.choice(["Northwind", "Belmont Health", "Riverside Mfg", "Apex Foods"])
        spend = random.choice([200_000, 450_000, 90_000, 1_200_000, 320_000])
        cats = random.sample(GPO_CATEGORIES, k=random.randint(1, 3))
        from datetime import timedelta as _td
        t = NOW - _td(days=random.uniform(20, 70))

        # ── Analyst prep (the time-consuming part) ──
        await ev(maya, "email", "data_received", "Email", t,
                 {"project": proj, "customer": customer, "channel": "email",
                  "raw_rows": random.randint(150, 800)},
                 f"Procurement data from {customer} attached for benchmarking")
        t += _td(hours=random.uniform(4, 12))
        await ev(maya, "excel", "data_cleaned", "Excel", t,
                 {"project": proj, "window": "rolling_12mo"})
        t += _td(hours=random.uniform(3, 10))
        await ev(maya, "excel", "pivot_built", "Excel", t,
                 {"project": proj, "metric": "12mo_volume_spend_last_price"})
        t += _td(hours=random.uniform(2, 8))
        await ev(maya, "excel", "main_file_built", "Excel", t,
                 {"project": proj, "total_spend": spend})
        t += _td(hours=random.uniform(0.5, 3))
        await ev(maya, "tool", "categorized", "Categorization Tool", t,
                 {"project": proj, "categories": cats})
        t += _td(hours=random.uniform(8, 30))   # heavy manual review
        await ev(maya, "excel", "categories_reviewed", "Excel", t,
                 {"project": proj, "pct_spend_reviewed": 80,
                  "lines_reviewed": random.randint(80, 150)})
        t += _td(hours=random.uniform(2, 8))
        await ev(maya, "excel", "supplier_routing_decided", "Excel", t,
                 {"project": proj, "supplier_files": len(cats)})
        t += _td(hours=random.uniform(0.5, 3))
        await ev(maya, "tool", "target_margin_applied", "Margin Tool", t,
                 {"project": proj, "margin_pct": random.choice([3, 4])})

        # ── Manager confidentiality approval ──
        t += _td(hours=random.uniform(6, 30))
        await ev(tom, "confidentiality", "confidentiality_approved", "Confidentiality Tool", t,
                 {"project": proj, "status_to": "approved_for_supplier"})

        # ── Send + the long external benchmarking wait (BOTTLENECK) ──
        t += _td(hours=random.uniform(1, 6))
        await ev(maya, "supplier", "sent_to_supplier", "Supplier Portal", t,
                 {"project": proj, "suppliers": len(cats)})
        t += _td(days=max(3.0, random.gauss(18.0, 3.0)))   # ~3 weeks benchmarking
        await ev(ravi, "supplier", "benchmark_returned", "Supplier Portal", t,
                 {"project": proj, "supplier": "Fastenal", "status_to": "quoted"})

        # ── Format + manual UoM/savings validation (trickiest) ──
        t += _td(hours=random.uniform(3, 10))
        await ev(maya, "excel", "comparison_formatted", "Excel", t,
                 {"project": proj, "tabs": ["item_details", "potential_outliers", "excluded"]})
        t += _td(hours=random.uniform(10, 30))   # heavy UoM validation
        await ev(maya, "excel", "uoms_savings_validated", "Excel", t,
                 {"project": proj, "outliers_reviewed": ">50% savings",
                  "uoms_corrected": random.randint(10, 60)})
        t += _td(hours=random.uniform(8, 24))
        await ev(maya, "email", "presented_to_customer", "Email", t,
                 {"project": proj, "customer": customer},
                 f"Savings analysis ready for {customer}")

    n += await _noise(conn, company_id, ids, "#sourcing", 20)
    return n


GPO = Scenario(
    key="gpo", company_name="Veridian Sourcing (synthetic)", actors=GPO_ACTORS,
    generate=gen_gpo,
    expected={
        "has_bottleneck": True,
        "process_keywords": ["benchmark"],
        "bottleneck_owner": "Ravi Menon", "bottleneck_tool": "Supplier Portal",
        "required_owners": ["Maya Iyer", "Tom Becker", "Ravi Menon"],
        "first_tool": "Email", "last_tool": "Email",
        "bottleneck_wait_hours": 432.0, "wait_tolerance": 0.40,
    },
)


SCENARIOS = [INVOICE, ONBOARDING, EXPENSE, FREIGHT, GPO]
