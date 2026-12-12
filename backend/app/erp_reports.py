"""Finance, project, safety and service reports.

Every report reads each table once and joins in memory, so the cost grows with
the data and not with the number of queries."""
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from app import erp_advanced_models as a, erp_models as m, erp_operations_models as o
from app.erp_labels import document_no, labels_for
from app.models import GoodsReceiptLine, Part, PartLocationStock, PurchaseOrder, PurchaseOrderLine, PurchaseOrderStatus

ZERO = Decimal(0)
NAIROBI = ZoneInfo("Africa/Nairobi")
FINANCE = {"admin", "finance"}
HR = {"admin", "hr_officer", "hr_manager"}
LEADERS = FINANCE | {"managing_director", "manager"}
# title, roles, date filter: none (as at today), day, or range
CATALOGUE = {
    "project-profitability": ("Project Profitability & Gross Margin", LEADERS | HR, "none"),
    "client-profitability": ("Client Profitability & Gross Margin", LEADERS, "none"),
    "contract-utilization": ("Contract Utilization", LEADERS | {"contracts", "regional_manager"}, "none"),
    "ar-aging": ("Accounts Receivable Aging", LEADERS, "day"),
    "regional-revenue": ("Regional & Key-Account Revenue", LEADERS, "range"),
    "budget-actual": ("Cost-Centre Budget vs Actual", LEADERS | HR, "none"),
    "supplier-payables": ("Supplier Payables & 3-Way Match", LEADERS, "range"),
    "billing-ledger": ("Cash Receipts & Milestone Billing", LEADERS | HR, "range"),
    "expense-register": ("Expense Claims Register", LEADERS | HR, "range"),
    "stock-valuation": ("Inventory & Regional Spares Valuation", LEADERS | {"store_manager"}, "none"),
    "daily-projects": ("Daily Project Attendance & Status", LEADERS | HR | {"projects", "contracts", "regional_manager"}, "day"),
    "daily-hsseq": ("Daily PTW, PPE & Safety", LEADERS | HR | {"hsseq"}, "day"),
    "technician-utilization": ("Technician Project Utilization", HR | {"managing_director", "manager", "projects"}, "range"),
    "financial-completion": ("HR Financial Project Completion", LEADERS | HR, "range"),
    "approval-decisions": ("Approval Decisions", LEADERS | {"audit_reviewer"}, "range"),
}
REPORTS = {key: value[0] for key, value in CATALOGUE.items()}
MONEY_KEYS = {
    "contract_value", "milestone_value", "billed_excluding_tax", "credit_notes_excluding_tax", "net_billed_excluding_tax",
    "stock_cost", "approved_per_diem", "paid_per_diem", "site_expenses", "gross_profit", "allowance_budget",
    "allowance_variance", "outstanding", "total", "billed", "collected", "credited", "budget", "actual", "variance",
    "open_purchase_commitments", "supplier_invoice_accruals", "subtotal", "tax", "amount", "unit_cost", "value", "unbilled",
}
# A missing inventory cost makes these totals wrong, so they are withheld instead.
COST_DEPENDENT = {"stock_cost", "gross_profit", "actual", "variance", "value"}


def money(value):
    return Decimal(str(value or 0)).quantize(Decimal("0.01"))


def percent(part, whole):
    return str(money(part / whole * 100)) if whole else None


def local_day(value):
    """Stored timestamps are UTC; reports are read in Nairobi."""
    if isinstance(value, datetime):
        return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).astimezone(NAIROBI).date()
    return value


def local_time(value):
    if not value:
        return None
    return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).astimezone(NAIROBI).strftime("%Y-%m-%d %H:%M")


def sums(db, key, value, *where, ids=None):
    """{key: summed value}. Short id lists are filtered in SQL."""
    stmt = select(key, func.sum(value)).where(*where).group_by(key)
    if ids is not None:
        ids = list(ids)
        if not ids:
            return {}
        if len(ids) <= 500:
            stmt = stmt.where(key.in_(ids))
    return {row[0]: Decimal(str(row[1] or 0)) for row in db.execute(stmt)}


def invoice_positions(db, invoices):
    """{invoice_id: (collected, credited, credited excluding tax, outstanding)}"""
    ids = [x.id for x in invoices]
    paid = sums(db, m.Receipt.invoice_id, m.Receipt.amount, ids=ids)
    credited = sums(db, m.CreditNote.invoice_id, m.CreditNote.amount, ids=ids)
    subtotal = sums(db, m.CreditNote.invoice_id, m.CreditNote.subtotal, ids=ids)
    return {x.id: (money(paid.get(x.id)), money(credited.get(x.id)), money(subtotal.get(x.id)),
                   money(x.total - paid.get(x.id, ZERO) - credited.get(x.id, ZERO))) for x in invoices}


def financials(db, projects):
    """The financial position of each project, keyed by project id."""
    ids = [x.id for x in projects]
    if not ids:
        return {}

    def related(model):
        stmt = select(model).where(model.tenant_id == projects[0].tenant_id)
        grouped = defaultdict(list)
        for row in db.scalars(stmt.where(model.project_id.in_(ids)) if len(ids) <= 500 else stmt):
            grouped[row.project_id].append(row)
        return grouped

    milestones, invoices, stock = related(m.Milestone), related(m.Invoice), related(m.ProjectStockCost)
    expenses = sums(db, m.Expense.project_id, m.Expense.amount, m.Expense.status == "Approved", ids=ids)
    perdiem = sums(db, m.HrRequest.project_id, m.HrRequest.amount, m.HrRequest.kind == "Per Diem",
                   m.HrRequest.status == "Approved", ids=ids)
    paid_out = sums(db, a.PerDiemDisbursement.project_id, a.PerDiemDisbursement.amount, ids=ids)
    attended = dict(db.execute(select(m.Attendance.project_id, func.count(func.distinct(m.Attendance.technician_id)))
                               .where(m.Attendance.status == "Attended").group_by(m.Attendance.project_id)).all())
    positions = invoice_positions(db, [x for rows in invoices.values() for x in rows])
    contracts = {x.id: x for x in db.scalars(select(m.Contract).where(m.Contract.id.in_({x.contract_id for x in projects})))}
    customers = labels_for(db, {"customers": {x.customer_id for x in contracts.values()}})["customers"]
    result = {}
    for project in projects:
        costs = stock[project.id]
        known = all(x.unit_cost is not None for x in costs)
        cogs = sum((money(x.unit_cost * x.quantity) for x in costs if x.unit_cost is not None), ZERO)
        gross = sum((x.subtotal for x in invoices[project.id]), ZERO)
        credits = sum((positions[x.id][2] for x in invoices[project.id]), ZERO)
        net = gross - credits
        spend, travel = expenses.get(project.id, ZERO), perdiem.get(project.id, ZERO)
        profit = money(net - cogs - spend - travel) if known else None
        contract = contracts.get(project.contract_id)
        result[project.id] = {
            "project_id": project.id, "project": project.title,
            "customer": customers.get(contract.customer_id) if contract else None,
            "region": project.region, "status": project.status, "technicians": attended.get(project.id, 0),
            "milestone_value": str(money(sum((x.amount for x in milestones[project.id]), ZERO))),
            "billed_excluding_tax": str(money(gross)), "credit_notes_excluding_tax": str(money(credits)),
            "net_billed_excluding_tax": str(money(net)),
            "stock_cost": str(money(cogs)) if known else None, "stock_cost_complete": known,
            "approved_per_diem": str(money(travel)), "paid_per_diem": str(money(paid_out.get(project.id))),
            "site_expenses": str(money(spend)),
            "gross_profit": str(profit) if profit is not None else None,
            "gross_margin_percent": percent(profit, net) if profit is not None else None,
            "allowance_budget": str(money(project.allowance_budget)),
            "allowance_variance": str(money(project.allowance_budget - travel)),
            "outstanding": str(money(sum((positions[x.id][3] for x in invoices[project.id]), ZERO)))}
    return result


class Source:
    """Scoped rows and shared lookups for one report run."""

    def __init__(self, db, user, region, day, start, end):
        self.db, self.user, self.region, self.day, self.start, self.end = db, user, region, day, start, end
        from app.routers import erp
        self._erp = erp
        self.tenant_id = erp.tenant(db, user)

    def rows(self, model):
        stmt = self._erp.query(self.db, self.user, model)
        if self.region:
            stmt = stmt.where(model.region == self.region)
        return list(self.db.scalars(stmt.order_by(model.id)))

    def names(self, **wanted):
        return labels_for(self.db, wanted)

    def within(self, value):
        value = local_day(value)
        return value is not None and (self.start is None or value >= self.start) and (self.end is None or value <= self.end)

    def key_accounts(self):
        return {x.customer_id: x.display_name for x in self.db.scalars(select(o.KeyAccount).where(o.KeyAccount.tenant_id == self.tenant_id))}


def project_profitability(s):
    projects = s.rows(m.Project)
    found = financials(s.db, projects)
    return [found[x.id] for x in projects]


def client_profitability(s):
    projects = s.rows(m.Project)
    found = financials(s.db, projects)
    contracts = {x.id: x for x in s.rows(m.Contract)}
    key = s.key_accounts()
    grouped = {}
    for project in projects:
        contract = contracts.get(project.contract_id)
        if contract is None:
            continue
        row = found[project.id]
        item = grouped.setdefault(contract.customer_id, {
            "customer": row["customer"], "key_account": contract.customer_id in key, "projects": 0,
            "net_billed_excluding_tax": ZERO, "stock_cost": ZERO, "approved_per_diem": ZERO, "site_expenses": ZERO,
            "complete": True})
        item["projects"] += 1
        item["complete"] &= row["stock_cost_complete"]
        for field in ("net_billed_excluding_tax", "stock_cost", "approved_per_diem", "site_expenses"):
            item[field] += Decimal(row[field] or 0)
    result = []
    for item in grouped.values():
        net, complete = item["net_billed_excluding_tax"], item["complete"]
        profit = net - item["stock_cost"] - item["approved_per_diem"] - item["site_expenses"]
        result.append({
            "customer": item["customer"], "key_account": item["key_account"], "projects": item["projects"],
            "net_billed_excluding_tax": str(money(net)), "stock_cost": str(money(item["stock_cost"])) if complete else None,
            "approved_per_diem": str(money(item["approved_per_diem"])), "site_expenses": str(money(item["site_expenses"])),
            "gross_profit": str(money(profit)) if complete else None,
            "gross_margin_percent": percent(profit, net) if complete else None, "stock_cost_complete": complete})
    return sorted(result, key=lambda x: (not x["key_account"], -Decimal(x["net_billed_excluding_tax"])))


def contract_utilization(s):
    contracts = s.rows(m.Contract)
    by_contract, invoices = defaultdict(list), defaultdict(list)
    for project in s.rows(m.Project):
        by_contract[project.contract_id].append(project)
    issued = s.rows(m.Invoice)
    for invoice in issued:
        invoices[invoice.project_id].append(invoice)
    positions = invoice_positions(s.db, issued)
    terms = {x.contract_id: x for x in s.rows(a.ContractTerms)}
    customers = s.names(customers={x.customer_id for x in contracts})["customers"]
    key = s.key_accounts()
    result = []
    for contract in contracts:
        projects = by_contract[contract.id]
        owned = [x for project in projects for x in invoices[project.id]]
        net = sum((x.subtotal - positions[x.id][2] for x in owned), ZERO)
        term = terms.get(contract.id)
        result.append({
            "contract": document_no(contract), "title": contract.title, "customer": customers.get(contract.customer_id),
            "key_account": contract.customer_id in key, "region": contract.region, "status": contract.status,
            "contract_value": str(contract.value), "billed": str(money(net)), "utilization_percent": percent(net, contract.value),
            "unbilled": str(money(contract.value - net)),
            "collected": str(money(sum((positions[x.id][0] for x in owned), ZERO))),
            "projects": len(projects), "projects_completed": sum(x.status == "Completed" for x in projects),
            "response_hours": term.response_hours if term else None, "ends_on": term.ends_on.isoformat() if term else None,
            "days_remaining": (term.ends_on - s.day).days if term else None})
    return sorted(result, key=lambda x: (not x["key_account"], x["customer"] or ""))


def aging_bucket(days):
    return "Current" if days <= 0 else "1-30" if days <= 30 else "31-60" if days <= 60 else "61-90" if days <= 90 else "90+"


def ar_aging(s):
    invoices = s.rows(m.Invoice)
    positions = invoice_positions(s.db, invoices)
    customers = s.names(customers={x.customer_id for x in invoices})["customers"]
    result = []
    for invoice in invoices:
        collected, credited, _, balance = positions[invoice.id]
        if balance <= 0:
            continue
        days = (s.day - invoice.due_on).days
        result.append({
            "invoice": document_no(invoice), "customer": customers.get(invoice.customer_id), "region": invoice.region,
            "due_on": invoice.due_on.isoformat(), "days_overdue": max(0, days), "bucket": aging_bucket(days),
            "total": str(invoice.total), "collected": str(collected), "credited": str(credited), "outstanding": str(balance)})
    return sorted(result, key=lambda x: -x["days_overdue"])


def regional_revenue(s):
    invoices = s.rows(m.Invoice)
    by_id = {x.id: x for x in invoices}
    customers = s.names(customers={x.customer_id for x in invoices})["customers"]
    key = s.key_accounts()
    grouped = {}

    def line(invoice):
        return grouped.setdefault((invoice.region, invoice.customer_id), {
            "region": invoice.region, "customer": customers.get(invoice.customer_id),
            "key_account": invoice.customer_id in key, "billed": ZERO, "credited": ZERO, "collected": ZERO})

    for invoice in invoices:
        if s.within(invoice.created_at):
            line(invoice)["billed"] += invoice.total
    for receipt in s.rows(m.Receipt):
        if receipt.invoice_id in by_id and s.within(receipt.received_on):
            line(by_id[receipt.invoice_id])["collected"] += receipt.amount
    for credit in s.rows(m.CreditNote):
        if credit.invoice_id in by_id and s.within(credit.created_at):
            line(by_id[credit.invoice_id])["credited"] += credit.amount
    return [{**{k: str(money(v)) if isinstance(v, Decimal) else v for k, v in x.items()},
             "collection_percent": percent(x["collected"], x["billed"] - x["credited"])}
            for x in sorted(grouped.values(), key=lambda x: (x["region"], -x["billed"]))]


def budget_actual(s):
    centres = s.rows(m.CostCentre)
    projects = {x.id: x for x in s.rows(m.Project)}
    found = financials(s.db, [projects[x.project_id] for x in centres if x.project_id in projects])
    departmental = sums(s.db, m.Expense.cost_centre_id, m.Expense.amount, m.Expense.status == "Approved", m.Expense.project_id.is_(None))
    orders = defaultdict(list)
    for requisition in s.rows(m.Requisition):
        if requisition.project_id and requisition.purchase_order_id and requisition.status == "Approved":
            orders[requisition.project_id].append(requisition.purchase_order_id)
    po_ids = {x for ids in orders.values() for x in ids}
    commitments, accruals = defaultdict(lambda: ZERO), {}
    if po_ids:
        canceled = set(s.db.scalars(select(PurchaseOrder.id).where(
            PurchaseOrder.id.in_(po_ids), PurchaseOrder.status == PurchaseOrderStatus.CANCELED)))
        for line in s.db.scalars(select(PurchaseOrderLine).where(PurchaseOrderLine.purchase_order_id.in_(po_ids))):
            if line.purchase_order_id not in canceled and line.unit_cost is not None:
                commitments[line.purchase_order_id] += money(line.unit_cost * max(0, line.ordered_quantity - line.received_quantity))
        accruals = sums(s.db, m.SupplierBill.purchase_order_id, m.SupplierBill.total, ids=po_ids)
    result = []
    for centre in centres:
        row = found.get(centre.project_id)
        if centre.project_id and row is None:
            continue
        complete = row["stock_cost_complete"] if row else True
        actual = departmental.get(centre.id, ZERO) if row is None else (
            Decimal(row["site_expenses"]) + Decimal(row["approved_per_diem"]) + Decimal(row["stock_cost"] or 0))
        ids = orders[centre.project_id] if centre.project_id else []
        result.append({
            "cost_centre": centre.name, "department": centre.department or "Projects", "project": row["project"] if row else None,
            "fiscal_year": centre.fiscal_year, "region": centre.region, "budget": str(centre.budget),
            "actual": str(money(actual)) if complete else None,
            "variance": str(money(centre.budget - actual)) if complete else None,
            "used_percent": percent(actual, centre.budget) if complete else None,
            "open_purchase_commitments": str(money(sum((commitments[x] for x in ids), ZERO))),
            "supplier_invoice_accruals": str(money(sum((accruals.get(x, ZERO) for x in ids), ZERO))),
            "stock_cost_complete": complete})
    return result


def supplier_payables(s):
    bills = [x for x in s.rows(m.SupplierBill) if s.within(x.created_at)]
    po_ids = {x.purchase_order_id for x in bills}
    lines = list(s.db.scalars(select(PurchaseOrderLine).where(PurchaseOrderLine.purchase_order_id.in_(po_ids)))) if po_ids else []
    accepted = sums(s.db, GoodsReceiptLine.purchase_order_line_id, GoodsReceiptLine.accepted_quantity, ids=[x.id for x in lines])
    names = s.names(suppliers={x.supplier_id for x in bills}, purchase_orders=po_ids)
    result = []
    for bill in bills:
        own = {line["purchase_order_line_id"] for line in bill.lines}
        result.append({
            "supplier_invoice": bill.reference, "supplier": names["suppliers"].get(bill.supplier_id),
            "purchase_order": names["purchase_orders"].get(bill.purchase_order_id), "region": bill.region,
            "ordered_quantity": sum(x.ordered_quantity for x in lines if x.id in own),
            "accepted_quantity": int(sum((accepted.get(x, ZERO) for x in own), ZERO)),
            "billed_quantity": sum(line["quantity"] for line in bill.lines), "total": str(bill.total), "status": bill.status,
            "payment_reference": bill.payment_reference, "paid_on": bill.paid_on.isoformat() if bill.paid_on else None})
    return result


def billing_ledger(s):
    invoices, milestones = s.rows(m.Invoice), {x.id: x for x in s.rows(m.Milestone)}
    positions = invoice_positions(s.db, invoices)
    by_id = {x.id: x for x in invoices}
    projects = {x.id: x for x in s.rows(m.Project)}
    contracts = {x.id: x for x in s.rows(m.Contract)}
    customers = s.names(customers={x.customer_id for x in contracts.values()})["customers"]
    entries = []

    def entry(kind, day, row, project_id, customer_id, milestone, **values):
        if not s.within(day):
            return
        project = projects.get(project_id)
        entries.append({
            "date": local_day(day).isoformat(), "entry": kind, "number": document_no(row), "customer": customers.get(customer_id),
            "project": project.title if project else None, "milestone": milestone.title if milestone else None, "region": row.region,
            "subtotal": None, "tax": None, "billed": None, "collected": None, "credited": None, "outstanding": None,
            "reference": None, **values})

    for invoice in invoices:
        entry("Invoice", invoice.created_at, invoice, invoice.project_id, invoice.customer_id, milestones.get(invoice.milestone_id),
              subtotal=str(invoice.subtotal), tax=str(invoice.tax), billed=str(invoice.total), outstanding=str(positions[invoice.id][3]))
    billed = {x.milestone_id for x in invoices}
    for milestone in milestones.values():
        if milestone.id in billed:
            continue
        project = projects.get(milestone.project_id)
        contract = contracts.get(project.contract_id) if project else None
        # The value is named in the entry, not added to the billed columns.
        entry("Unbilled, work complete" if milestone.completed else "Unbilled milestone", milestone.completed_at or milestone.created_at,
              milestone, milestone.project_id, contract.customer_id if contract else None, milestone, unbilled=str(milestone.amount))
    for receipt in s.rows(m.Receipt):
        invoice = by_id.get(receipt.invoice_id)
        if invoice:
            entry("Receipt", receipt.received_on, receipt, invoice.project_id, invoice.customer_id, milestones.get(invoice.milestone_id),
                  collected=str(receipt.amount), reference=receipt.reference)
    for credit in s.rows(m.CreditNote):
        invoice = by_id.get(credit.invoice_id)
        if invoice:
            entry("Credit note", credit.created_at, credit, invoice.project_id, invoice.customer_id, milestones.get(invoice.milestone_id),
                  credited=str(credit.amount), reference=document_no(invoice))
    return sorted(entries, key=lambda x: (x["date"], x["number"]))


def expense_register(s):
    claims = [x for x in s.rows(m.Expense) if s.within(x.incurred_on or x.created_at)]
    names = s.names(erp_projects={x.project_id for x in claims}, erp_cost_centres={x.cost_centre_id for x in claims},
                    users={x.created_by for x in claims} | {x.approved_by for x in claims})
    return [{"claim": document_no(x), "date": local_day(x.incurred_on or x.created_at).isoformat(), "category": x.category,
             "charged_to": names["erp_projects"].get(x.project_id) or names["erp_cost_centres"].get(x.cost_centre_id),
             "region": x.region, "description": x.description, "claimed_by": names["users"].get(x.created_by),
             "amount": str(x.amount), "status": x.status, "last_decision_by": names["users"].get(x.approved_by)} for x in claims]


def stock_valuation(s):
    config = s.db.get(m.ErpSettings, s.tenant_id)
    stores = {x.location_id: x.region for x in s.rows(m.SparesPolicy)}
    all_stores = set(s.db.scalars(select(m.SparesPolicy.location_id).where(m.SparesPolicy.tenant_id == s.tenant_id)))
    names = s.names(locations=all_stores | ({config.warehouse_id} if config else set()))["locations"]
    parts = {x.id: x for x in s.db.scalars(select(Part).where(Part.tenant_id == s.tenant_id, Part.is_active.is_(True)))}
    held = defaultdict(int)
    result = []

    def entry(part, location, region, quantity, reserved):
        result.append({
            "sku": part.sku, "item": part.name, "location": location, "region": region, "on_hand": quantity if part.stock_balance_confirmed else None, "reserved": reserved,
            "unit_cost": str(money(part.unit_price)) if part.unit_price is not None else None,
            "value": str(money(Decimal(str(part.unit_price)) * quantity)) if part.unit_price is not None and part.stock_balance_confirmed else None})

    for stock in s.db.scalars(select(PartLocationStock).where(PartLocationStock.location_id.in_(all_stores))) if all_stores else []:
        part = parts.get(stock.part_id)
        held[stock.part_id] += stock.quantity_on_hand or 0
        if part and stock.location_id in stores and stock.quantity_on_hand:
            entry(part, names.get(stock.location_id), stores[stock.location_id], stock.quantity_on_hand, 0)
    if not s.region:
        # The ledger total is authoritative; whatever is not in a regional store is at Juja.
        warehouse = names.get(config.warehouse_id) if config else "Kiambu (Juja)"
        for part in parts.values():
            quantity = max(0, int(part.quantity_on_hand or 0) - held[part.id])
            if quantity:
                entry(part, warehouse, "Head Office", quantity, int(part.allocated_quantity or 0))
    return sorted(result, key=lambda x: (x["region"] != "Head Office", x["region"], x["sku"]))


def daily_projects(s):
    projects = s.rows(m.Project)
    attendance = defaultdict(list)
    for row in s.rows(m.Attendance):
        if row.attended_on == s.day:
            attendance[row.project_id].append(row)
    ids = {x.contract_id for x in projects}
    contracts = {x.id: x for x in s.db.scalars(select(m.Contract).where(m.Contract.id.in_(ids)))} if ids else {}
    names = s.names(customers={x.customer_id for x in contracts.values()}, users={x.technician_id for rows in attendance.values() for x in rows})
    result = []
    for project in projects:
        contract = contracts.get(project.contract_id)
        today = [(names["users"].get(x.technician_id, "Technician"), x.status) for x in attendance[project.id]]
        result.append({
            "project": project.title, "number": document_no(project),
            "customer": names["customers"].get(contract.customer_id) if contract else None,
            "region": project.region, "status": project.status, "scheduled_start": local_time(project.scheduled_start),
            "actual_start": local_time(project.actual_start), "completed_at": local_time(project.completed_at),
            "overdue_start": project.status == "Not Attended" and local_day(project.scheduled_start) < s.day,
            "attended": ", ".join(name for name, status in today if status == "Attended"),
            "absent_or_reassigned": ", ".join(f"{name} ({status})" for name, status in today if status != "Attended")})
    return result


def daily_hsseq(s):
    permits = [x for x in s.rows(m.Permit) if local_day(x.valid_from) <= s.day <= local_day(x.valid_until)]
    incidents = [x for x in s.rows(m.Incident) if x.occurred_on == s.day or (x.status == "Open" and x.occurred_on < s.day)]
    names = s.names(erp_projects={x.project_id for x in permits} | {x.project_id for x in incidents},
                    users={x.technician_id for x in permits} | {x.approved_by for x in permits})
    blank = dict.fromkeys(["technician", "valid_from", "valid_until", "jra_signed", "ppe_complete", "photo_attached", "approved_by",
                           "severity", "description", "corrective_action"])
    result = [{"record": "Permit to work", "number": document_no(x), "project": names["erp_projects"].get(x.project_id),
               "region": x.region, "status": x.status, **blank, "technician": names["users"].get(x.technician_id),
               "valid_from": local_time(x.valid_from), "valid_until": local_time(x.valid_until), "jra_signed": x.jra_signed,
               "ppe_complete": all(x.ppe.values()), "photo_attached": bool(x.photo_id),
               "approved_by": names["users"].get(x.approved_by)} for x in permits]
    result += [{"record": "Incident", "number": document_no(x), "project": names["erp_projects"].get(x.project_id),
                "region": x.region, "status": x.status, **blank, "severity": x.severity, "description": x.description,
                "corrective_action": x.corrective_action} for x in incidents]
    return result


def technician_utilization(s):
    attendance = [x for x in s.rows(m.Attendance) if s.within(x.attended_on)]
    travel = [x for x in s.rows(m.HrRequest) if x.kind == "Per Diem" and x.status == "Approved" and s.within(x.starts_on)]
    employees = {x.id: x.user_id for x in s.rows(m.Employee)}
    names = s.names(users={x.technician_id for x in attendance})["users"]
    grouped = {}
    for row in attendance:
        item = grouped.setdefault(row.technician_id, {
            "technician": names.get(row.technician_id), "region": row.region, "days_on_site": set(), "projects": set(),
            "not_attended": 0, "reassigned": 0, "approved_per_diem": ZERO})
        if row.status == "Attended":
            item["days_on_site"].add(row.attended_on)
            item["projects"].add(row.project_id)
        else:
            item["not_attended" if row.status == "Not Attended" else "reassigned"] += 1
    for row in travel:
        if employees.get(row.employee_id) in grouped:
            grouped[employees[row.employee_id]]["approved_per_diem"] += row.amount
    result = [{**x, "days_on_site": len(x["days_on_site"]), "projects": len(x["projects"]),
               "approved_per_diem": str(money(x["approved_per_diem"]))} for x in grouped.values()]
    return sorted(result, key=lambda x: -x["days_on_site"])


def financial_completion(s):
    closures = [x for x in s.rows(m.FinancialClosure) if s.within(x.created_at)]
    names = s.names(users={x.signed_by for x in closures})["users"]
    fields = ["customer", "technicians", "allowance_budget", "approved_per_diem", "allowance_variance", "site_expenses",
              "milestone_value", "net_billed_excluding_tax", "outstanding", "stock_cost", "gross_profit", "gross_margin_percent"]
    return [{"report": document_no(x), "project": x.snapshot.get("project"), "region": x.region,
             **{k: x.snapshot.get(k) for k in fields}, "signed_by": names.get(x.signed_by), "signed_at": local_time(x.created_at)}
            for x in closures]


def approval_decisions(s):
    from app.routers.erp import READERS
    # HR decisions are confidential to HR.
    hidden = set() if s.user.role in HR else {"hr-requests"}
    rows = [x for x in s.rows(o.ApprovalDecision) if x.entity_type not in hidden and s.within(x.created_at)]
    names = s.names(users={x.created_by for x in rows})["users"]
    numbers = {}
    for kind in {x.entity_type for x in rows}:
        model, ids = READERS[kind][0], {x.entity_id for x in rows if x.entity_type == kind}
        numbers.update({(kind, x.id): document_no(x) for x in s.db.scalars(select(model).where(model.id.in_(ids)))})
    return [{"decided_at": local_time(x.created_at), "record": numbers.get((x.entity_type, x.entity_id)),
             "type": x.entity_type.replace("-", " "), "region": x.region, "step": "Overspend" if x.step == 99 else str(x.step),
             "role": x.role.replace("_", " "), "decided_by": names.get(x.created_by),
             "decision": "Approved" if x.approved else "Rejected", "amount": str(x.amount) if x.amount is not None else None,
             "reason": x.reason} for x in reversed(rows)]


BUILDERS = {
    "project-profitability": project_profitability, "client-profitability": client_profitability,
    "contract-utilization": contract_utilization, "ar-aging": ar_aging, "regional-revenue": regional_revenue,
    "budget-actual": budget_actual, "supplier-payables": supplier_payables, "billing-ledger": billing_ledger,
    "expense-register": expense_register, "stock-valuation": stock_valuation, "daily-projects": daily_projects,
    "daily-hsseq": daily_hsseq, "technician-utilization": technician_utilization,
    "financial-completion": financial_completion, "approval-decisions": approval_decisions,
}


def build(db, user, name, region=None, day=None, start=None, end=None):
    today = datetime.now(NAIROBI).date()
    return BUILDERS[name](Source(db, user, region, day or today, start, end))


SPECIAL_LABELS = {"jra_signed": "JRA signed", "ppe_complete": "PPE complete", "sku": "SKU", "photo_attached": "PPE photo",
                  "stock_cost_complete": "Costs complete", "response_hours": "SLA response (h)"}


def columns(rows):
    """Column order, labels and value kinds shared by the screen, CSV and PDF."""
    keys = dict.fromkeys(key for row in rows for key in row if key != "project_id")
    result = []
    for key in keys:
        values = [row[key] for row in rows if row.get(key) is not None]
        if key in MONEY_KEYS:
            kind = "money"
        elif key.endswith("_percent"):
            kind = "percent"
        elif values and all(isinstance(x, bool) for x in values):
            kind = "flag"
        elif values and all(isinstance(x, (int, float)) for x in values):
            kind = "number"
        else:
            kind = "text"
        label = SPECIAL_LABELS.get(key) or key.removesuffix("_percent").replace("_", " ").capitalize() + (" %" if kind == "percent" else "")
        result.append({"key": key, "label": label, "kind": kind})
    return result


def totals(rows):
    """Money totals. A column with any missing cost is left out, not understated."""
    result = {}
    for column in columns(rows):
        key = column["key"]
        if column["kind"] != "money" or key == "unit_cost":
            continue
        values = [row.get(key) for row in rows]
        if key in COST_DEPENDENT and any(x is None for x in values):
            continue
        result[key] = str(money(sum((Decimal(x) for x in values if x is not None), ZERO)))
    return result
