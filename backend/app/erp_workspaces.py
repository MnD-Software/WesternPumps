"""Department applications: module visibility plus existing role/record permissions."""
from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import select

from app.access_roles import expand_roles
from app import erp_advanced_models as a, erp_models as m

# Each application lists its modules in the groups shown in the navigation rail.
WORKSPACES = {
    "executive": {
        "title": "Executive", "subtitle": "Revenue, contracts, projects and final approvals",
        "roles": {"admin", "managing_director", "manager"},
        "groups": [("Commercial", ["quotations", "contracts", "amendments"]),
                   ("Finance", ["invoices", "receipts", "expenses", "requisitions", "closures"]),
                   ("Operations", ["projects", "dispatches", "spares-policies", "incidents"])],
        "reports": ["regional-revenue", "client-profitability", "contract-utilization", "project-profitability", "ar-aging", "budget-actual",
                    "supplier-payables", "billing-ledger", "expense-register", "stock-valuation", "daily-projects", "daily-hsseq",
                    "technician-utilization", "financial-completion", "approval-decisions"],
        "approvals": ["quotations", "amendments", "requisitions", "expenses"]},
    "crm": {
        "title": "CRM", "subtitle": "Customers, opportunities, quotations and contracts",
        "roles": {"admin", "manager", "managing_director", "contracts", "regional_manager"},
        "groups": [("Sales", ["leads", "site-surveys", "quotations"]),
                   ("Customers", ["contacts", "customer-sites", "accounts", "invoices"]),
                   ("Contracts", ["contracts", "contract-terms", "amendments", "contract-bom"]),
                   ("Regional operations", ["projects", "spares-policies", "assets", "service-tickets"])],
        "reports": ["regional-revenue", "ar-aging", "contract-utilization", "daily-projects"], "approvals": ["quotations", "amendments"]},
    "erp": {
        "title": "ERP", "subtitle": "Finance, procurement, inventory and business operations",
        "roles": {"admin", "manager", "managing_director", "finance", "store_manager", "procurement", "projects", "hsseq", "yard", "user_support", "audit_reviewer"},
        "groups": [("Finance", ["milestones", "invoices", "receipts", "credit-notes", "expenses", "perdiem-payments", "cost-centres", "supplier-bills", "accounts"]),
                   ("Commercial", ["quotations", "amendments"]),
                   ("Procurement", ["requisitions", "vendor-quotes"]),
                   ("Warehouse & spares", ["spares-policies", "dispatches", "contract-bom"]),
                   ("Safety & yard", ["permits", "incidents", "gate-passes", "gate-exceptions"]),
                   ("Projects & service", ["projects", "checklist", "commissioning", "assets", "service-plans", "service-visits", "service-tickets"])],
        "reports": ["project-profitability", "client-profitability", "contract-utilization", "ar-aging", "regional-revenue", "budget-actual",
                    "supplier-payables", "billing-ledger", "expense-register", "stock-valuation", "daily-projects", "daily-hsseq",
                    "technician-utilization", "approval-decisions"],
        "approvals": ["quotations", "amendments", "requisitions", "expenses", "permits"]},
    "hr": {
        "title": "HR & Administration", "subtitle": "Employees, leave, certifications, allowances and project closure",
        "roles": {"admin", "hr_officer", "hr_manager"},
        "groups": [("People", ["employees", "certifications"]), ("Leave & travel", ["hr-requests", "leave-allocations", "perdiem-payments"]),
                   ("Project completion", ["closures"])],
        "reports": ["project-profitability", "budget-actual", "billing-ledger", "expense-register", "daily-projects", "daily-hsseq",
                    "technician-utilization", "financial-completion"],
        "approvals": ["hr-requests"]},
    "field": {
        "title": "Field Operations", "subtitle": "Assigned work, site attendance, safety permits and commissioning",
        "roles": {"admin", "manager", "projects", "lead_technician", "technician"},
        "groups": [("My work", ["projects", "attendance", "service-visits", "service-tickets"]),
                   ("Safety", ["permits", "incidents"]),
                   ("On site", ["checklist", "commissioning", "spares-policies", "assets", "service-plans"]),
                   ("Claims", ["expenses"])],
        "reports": ["daily-projects", "technician-utilization"], "approvals": []},
}
for _config in WORKSPACES.values():
    _config["roles"] = expand_roles(_config["roles"])
    _config["modules"] = [name for _, names in _config["groups"] for name in names]

# Pages other than module lists: the applications that show them and the roles their data is for.
VIEWS = {
    "people": ({"hr"}, {"admin", "hr_officer", "hr_manager"}),
    "hr-services": ({"hr"}, {"admin", "hr_officer", "hr_manager"}),
    "hr-work": ({"hr"}, {"admin", "hr_officer", "hr_manager"}),
    "hr-attendance": ({"hr"}, {"admin", "hr_officer", "hr_manager"}),
    "hr-notices": ({"hr"}, {"admin", "hr_officer", "hr_manager"}),
    "payroll": ({"hr", "erp", "executive"}, {"admin", "hr_officer", "hr_manager", "finance", "managing_director"}),
    "procurement-tracker": ({"erp"}, {"admin", "finance", "procurement", "store_manager", "projects", "managing_director"}),
    "stock-planning": ({"erp"}, {"admin", "store_manager", "procurement", "finance", "manager", "managing_director", "audit_reviewer"}),
    "company-readiness": ({"erp"}, {"admin", "store_manager", "procurement", "finance", "manager", "managing_director", "audit_reviewer"}),
    "customers": ({"executive", "crm", "erp"}, {"admin", "manager", "contracts", "regional_manager", "finance", "managing_director"}),
    "purchase-orders": ({"erp"}, {"admin", "finance", "procurement", "store_manager", "manager", "managing_director"}),
    "financial-sign-off": ({"hr"}, {"admin", "hr_officer", "hr_manager"}),
    "setup": ({"erp"}, {"admin"}),
    "approval-rules": ({"executive", "erp"}, {"admin", "managing_director", "finance", "audit_reviewer"}),
    "region-access": ({"erp"}, {"admin"}),
    "support": ({"erp"}, {"admin", "user_support"}),
    "permission-matrix": ({"executive", "erp"}, {"admin", "managing_director", "audit_reviewer"}),
    "system-health": ({"erp"}, {"admin", "audit_reviewer"}),
}

VIEWS = {name: (apps, expand_roles(roles)) for name, (apps, roles) in VIEWS.items()}

def workspace_for(user, key):
    from app.routers.erp import fail
    if key not in WORKSPACES:
        fail("Unknown application", 404)
    config = WORKSPACES[key]
    if user.role not in config["roles"]:
        fail("Your role does not have access to this application", 403)
    return config


def allowed_modules(user, key):
    from app.routers.erp import READERS
    return [name for name in workspace_for(user, key)["modules"] if user.role in READERS[name][1]]


def navigation(user, key):
    allowed = set(allowed_modules(user, key))
    groups = [{"title": title, "modules": [x for x in names if x in allowed]} for title, names in WORKSPACES[key]["groups"]]
    return [x for x in groups if x["modules"]]


def views(user, key):
    """Pages beyond the module lists that this role can open in this application."""
    from app.erp_approvals import approvers
    found = ["approvals"] if any(user.role in approvers(x) for x in WORKSPACES[key]["approvals"]) else []
    return found + [name for name, (applications, roles) in VIEWS.items() if key in applications and user.role in roles]


def workspace_of(user, module):
    """The application where this user opens a module, for links from alerts and search."""
    order = ["field", "hr", "erp", "crm", "executive"] if user.role in {"technician", "lead_technician"} else ["erp", "crm", "hr", "field", "executive"]
    if user.role in {"contracts", "regional_manager"}:
        order = ["crm"]
    elif user.role == "managing_director":
        order = ["executive", "erp", "crm"]
    return next((key for key in order if user.role in WORKSPACES[key]["roles"] and module in WORKSPACES[key]["modules"]), None)


def allowed_reports(user, key):
    from app.erp_reports import CATALOGUE
    return [{"value": name, "label": CATALOGUE[name][0], "dates": CATALOGUE[name][2]} for name in WORKSPACES[key]["reports"] if user.role in CATALOGUE[name][1]]


def month_starts(today, count=12):
    year, month, result = today.year, today.month, []
    for _ in range(count):
        result.append(date(year, month, 1))
        year, month = (year - 1, 12) if month == 1 else (year, month - 1)
    return result[::-1]


def department_dashboard(db, user, key, region=None):
    from app import erp_alerts, erp_reports as r
    from app.routers import erp as e

    config = workspace_for(user, key)
    if region:
        e.region_check(user, region, db)
    permitted = allowed_modules(user, key)
    today = e.business_day()
    cache = {}

    def rows(name):
        if name not in permitted:
            return []
        if name not in cache:
            model = e.READERS[name][0]
            stmt = e.query(db, user, model)
            cache[name] = list(db.scalars(stmt.where(model.region == region) if region else stmt))
        return cache[name]

    cards, charts, tables = [], [], []

    def metric(label, value, module, kind="number", status=None, tone=None):
        if module in {None, "approvals"} or module in permitted or module.startswith("report:"):
            cards.append({"label": label, "value": str(r.money(value)) if kind == "money" else value, "kind": kind, "module": module, "status": status, "tone": tone})

    def pending(name):
        return sum(x.status in {"Pending Approval", "Pending Director"} for x in rows(name))

    def project_status_by_region():
        counts = defaultdict(lambda: {"Not Attended": 0, "In Progress": 0, "Completed": 0})
        for x in rows("projects"):
            counts[x.region][x.status] += 1
        return [{"label": name, **values} for name, values in sorted(counts.items())]

    def receivables():
        invoices = rows("invoices")
        return invoices, r.invoice_positions(db, invoices)

    def aging(invoices, positions):
        buckets = dict.fromkeys(["Current", "1-30", "31-60", "61-90", "90+"], Decimal(0))
        for x in invoices:
            if positions[x.id][3] > 0:
                buckets[r.aging_bucket((today - x.due_on).days)] += positions[x.id][3]
        return [{"label": label, "Outstanding": float(value)} for label, value in buckets.items()]

    def monthly(invoices):
        starts = month_starts(today)
        totals = {start: {"Billed": Decimal(0), "Collected": Decimal(0)} for start in starts}
        for x in invoices:
            start = r.local_day(x.created_at).replace(day=1)
            if start in totals:
                totals[start]["Billed"] += x.total
        for x in rows("receipts"):
            start = x.received_on.replace(day=1)
            if start in totals:
                totals[start]["Collected"] += x.amount
        return [{"label": f"{start:%b %y}", **{k: float(v) for k, v in values.items()}} for start, values in totals.items()]

    def stock_cards():
        if user.role not in r.CATALOGUE["stock-valuation"][1]:
            return
        valuation = r.build(db, user, "stock-valuation", region)
        missing = sum(x["value"] is None for x in valuation)
        juja = [x for x in valuation if x["region"] == "Head Office"]
        metric("Juja stock value (KES)" if not region else "Regional spares value (KES)",
               sum((Decimal(x["value"]) for x in (juja if not region else valuation) if x["value"] is not None), Decimal(0)), "report:stock-valuation", "money")
        if missing:
            metric("Stock lines without a cost", missing, "report:stock-valuation", tone="warning")

    if key == "executive":
        invoices, positions = receivables()
        year = [x for x in invoices if r.local_day(x.created_at).year == today.year]
        metric("Billed this year (KES)", sum((x.total for x in year), Decimal(0)), "invoices", "money")
        metric("Collected this year (KES)", sum((x.amount for x in rows("receipts") if x.received_on.year == today.year), Decimal(0)), "receipts", "money")
        metric("Outstanding receivables (KES)", sum((x[3] for x in positions.values()), Decimal(0)), "invoices", "money")
        metric("Active contracts", sum(x.status == "Active" for x in rows("contracts")), "contracts", status="Active")
        for status in ["In Progress", "Not Attended", "Completed"]:
            metric(f"Projects {status.lower()}", sum(x.status == status for x in rows("projects")), "projects", status=status)
        stock_cards()
        depleted = sum(x.status == "Pending Clearance" for x in rows("dispatches"))
        metric("Depleted spares awaiting Juja", depleted, "dispatches", status="Pending Clearance", tone="warning" if depleted else None)
        metric("Approvals in progress", sum(pending(x) for x in config["approvals"]), "approvals")
        revenue = defaultdict(lambda: {"Billed": Decimal(0), "Collected": Decimal(0)})
        for x in r.build(db, user, "regional-revenue", region, start=date(today.year, 1, 1), end=today):
            revenue[x["region"]]["Billed"] += Decimal(x["billed"])
            revenue[x["region"]]["Collected"] += Decimal(x["collected"])
        charts = [
            {"key": "regional-revenue", "title": f"Revenue by region, {today.year}", "unit": "KES", "form": "bar", "series": ["Billed", "Collected"],
             "report": "regional-revenue", "data": [{"label": name, **{k: float(v) for k, v in revenue[name].items()}} for name in ([region] if region else e.regions_for(db, user))]},
            {"key": "monthly", "title": "Billed and collected, last 12 months", "unit": "KES", "form": "line", "series": ["Billed", "Collected"], "report": "billing-ledger", "data": monthly(invoices)},
            {"key": "projects", "title": "Projects by region", "unit": "projects", "form": "stacked", "series": ["Not Attended", "In Progress", "Completed"], "report": "daily-projects", "data": project_status_by_region()},
            {"key": "aging", "title": "Receivables by age", "unit": "KES", "form": "bar", "series": ["Outstanding"], "report": "ar-aging", "data": aging(invoices, positions)}]
        accounts = [x for x in r.build(db, user, "contract-utilization", region) if x["key_account"]]
        tables = [{"key": "key-accounts", "title": "Key account contracts", "report": "contract-utilization", "columns": r.columns(accounts), "rows": accounts}]
    elif key == "hr":
        requests = rows("hr-requests")
        active = {x.id for x in rows("employees") if x.active}
        certs = [x for x in rows("certifications") if x.employee_id in active]
        metric("Active employees", sum(x.active for x in rows("employees")), "employees")
        metric("Leave awaiting review", sum(x.kind == "Leave" and x.status == "Pending Approval" for x in requests), "hr-requests", status="Pending Approval")
        metric("Per diem awaiting review", sum(x.kind == "Per Diem" and x.status == "Pending Approval" for x in requests), "hr-requests", status="Pending Approval")
        metric("Certifications due / expired", sum((x.expires_on - today).days <= 30 for x in certs), "certifications")
        metric("Financial closures", len(rows("closures")), "closures")
        metric("Leave allocated this year", str(e.money(sum((x.days for x in rows("leave-allocations") if x.year == today.year), Decimal(0)))), "leave-allocations")
        on_leave = {x.employee_id for x in requests if x.kind == "Leave" and x.status == "Approved" and x.starts_on <= today <= x.ends_on}
        metric("On leave today", len(on_leave), "hr-requests")
        buckets = [("Expired", -10**6, -1), ("0-30 days", 0, 30), ("31-60 days", 31, 60), ("61-90 days", 61, 90)]
        charts = [{"key": "certifications", "title": "Certificates by expiry", "unit": "certificates", "form": "bar", "series": ["Certificates"], "report": None,
                   "data": [{"label": label, "Certificates": sum(low <= (x.expires_on - today).days <= high for x in certs)} for label, low, high in buckets]}] if "certifications" in permitted else []
    elif key == "crm":
        leads, quotes, contracts = rows("leads"), rows("quotations"), rows("contracts")
        open_leads = [x for x in leads if x.stage not in {"Lost", "Quoted"}]
        metric("Opportunities not yet quoted", len(open_leads), "leads")
        metric("Estimated pipeline (KES)", sum((x.estimated_value or Decimal(0) for x in open_leads), Decimal(0)), "leads", "money")
        metric("Quotes awaiting approval", pending("quotations"), "quotations", status="Pending Approval")
        metric("Approved quotations", sum(x.status == "Approved" for x in quotes), "quotations", status="Approved")
        metric("Active contracts", sum(x.status == "Active" for x in contracts), "contracts", status="Active")
        metric("Contract value (KES)", sum((x.value for x in contracts if x.status == "Active"), Decimal(0)), "contracts", "money", status="Active")
        metric("Customer sites", len(rows("customer-sites")), "customer-sites")
        metric("Projects in progress", sum(x.status == "In Progress" for x in rows("projects")), "projects", status="In Progress")
        charts = [{"key": "pipeline", "title": "Opportunities by stage", "unit": "opportunities", "form": "bar", "series": ["Opportunities"], "report": None,
                   "data": [{"label": stage, "Opportunities": sum(x.stage == stage for x in leads)} for stage in ["Lead", "Qualified", "Surveyed", "Quoted", "Lost"]]}] if "leads" in permitted else []
    elif key == "field":
        for status in ["Not Attended", "In Progress", "Completed"]:
            metric(status, sum(x.status == status for x in rows("projects")), "projects", status=status)
        metric("Permits pending review", sum(x.status == "Pending Approval" for x in rows("permits")), "permits", status="Pending Approval")
        metric("Outstanding checks", sum(x.status in {"Pending", "Failed"} for x in rows("checklist")), "checklist")
        metric("Outstanding measurements", sum(x.result != "Passed" for x in rows("commissioning")), "commissioning")
        metric("Open service tickets", sum(x.status == "Open" for x in rows("service-tickets")), "service-tickets", status="Open")
    else:
        if "receipts" in permitted:
            invoices, positions = receivables()
            metric("Billed (KES)", sum((x.total for x in invoices), Decimal(0)), "invoices", "money")
            metric("Receivables (KES)", sum((x[3] for x in positions.values()), Decimal(0)), "invoices", "money")
            metric("Collections (KES)", sum((x.amount for x in rows("receipts")), Decimal(0)), "receipts", "money")
            charts = [{"key": "monthly", "title": "Billed and collected, last 12 months", "unit": "KES", "form": "line", "series": ["Billed", "Collected"], "report": "billing-ledger", "data": monthly(invoices)},
                      {"key": "aging", "title": "Receivables by age", "unit": "KES", "form": "bar", "series": ["Outstanding"], "report": "ar-aging", "data": aging(invoices, positions)}]
        if user.role in e.READERS["contracts"][1]:
            stmt = e.query(db, user, m.Contract).where(m.Contract.status == "Active")
            active = list(db.scalars(stmt.where(m.Contract.region == region) if region else stmt))
            metric("Active contracts", len(active), "report:contract-utilization" if user.role in r.CATALOGUE["contract-utilization"][1] else None)
        stock_cards()
        metric("Requisitions awaiting approval", pending("requisitions"), "requisitions", status="Pending Approval")
        metric("Expenses awaiting approval", pending("expenses"), "expenses", status="Pending Approval")
        if user.role in e.FINANCE:
            stmt = e.query(db, user, m.HrRequest).where(m.HrRequest.kind == "Per Diem", m.HrRequest.status == "Approved",
                                                        m.HrRequest.id.not_in(select(a.PerDiemDisbursement.hr_request_id)))
            metric("Approved per diem to pay", len(list(db.scalars(stmt.where(m.HrRequest.region == region) if region else stmt))), "perdiem-payments")
        depleted = sum(x.status == "Pending Clearance" for x in rows("dispatches"))
        metric("Depleted spares awaiting Juja", depleted, "dispatches", status="Pending Clearance", tone="warning" if depleted else None)
        metric("Projects in progress", sum(x.status == "In Progress" for x in rows("projects")), "projects", status="In Progress")
        metric("Projects not attended", sum(x.status == "Not Attended" for x in rows("projects")), "projects", status="Not Attended")
        metric("Supplier invoices to release", sum(x.status == "Matched" for x in rows("supplier-bills")), "supplier-bills", status="Matched")
        metric("PTWs awaiting review", pending("permits"), "permits", status="Pending Approval")
        metric("Open incidents", sum(x.status == "Open" for x in rows("incidents")), "incidents", status="Open")
        if "projects" in permitted and not charts:
            charts = [{"key": "projects", "title": "Projects by region", "unit": "projects", "form": "stacked", "series": ["Not Attended", "In Progress", "Completed"], "report": "daily-projects", "data": project_status_by_region()}]
    alerts = erp_alerts.collect(db, user, region, set(permitted))
    return {"workspace": key, "title": config["title"], "cards": cards, "alerts": alerts[:12], "alert_total": len(alerts), "charts": charts, "tables": tables}
