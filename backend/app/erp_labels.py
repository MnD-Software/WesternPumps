"""Readable names for the records that other records point at."""
from datetime import date

from sqlalchemy import inspect, select

from app import erp_advanced_models as a, erp_models as m
from app.models import Customer, ItemInstance, Location, Part, PurchaseOrder, StockRequest, Supplier, User

PREFIXES = {
    "erp_accounts": "ACC", "erp_leads": "OPP", "erp_quotations": "QUO", "erp_contracts": "CTR", "erp_projects": "PRJ",
    "erp_employees": "EMP", "erp_certifications": "CERT", "erp_hr_requests": "HR", "erp_site_attendance": "ATT",
    "erp_permits": "PTW", "erp_milestones": "MS", "erp_invoices": "INV", "erp_receipts": "RCPT", "erp_credit_notes": "CN",
    "erp_expenses": "EXP", "erp_financial_closures": "FCR", "erp_spares_policies": "SPR", "erp_spares_dispatches": "DSP",
    "erp_gate_passes": "GATE", "erp_supplier_bills": "BILL", "erp_cost_centres": "CC", "erp_incidents": "INC",
    "erp_installed_assets": "AST", "erp_service_tickets": "TKT", "erp_requisitions": "REQ", "erp_vendor_quotes": "VQ",
    "erp_customer_contacts": "CON", "erp_customer_sites": "SITE", "erp_contract_terms": "TERM",
    "erp_contract_amendments": "AMD", "erp_contract_bom": "BOM", "erp_commissioning_tests": "TEST",
    "erp_service_plans": "AMC", "erp_service_visits": "VISIT", "erp_leave_allocations": "LVA",
    "erp_perdiem_disbursements": "PDM", "erp_documents": "DOC", "erp_site_surveys": "SRV",
    "erp_checklist_items": "CHK", "erp_gate_exceptions": "GEX", "erp_key_accounts": "KEY",
}
BY_PREFIX = {prefix: table for table, prefix in PREFIXES.items()}


def document_no(row) -> str:
    prefix = PREFIXES.get(row.__tablename__, row.__tablename__.removeprefix("erp_")[:8].upper())
    year = row.created_at.year if row.created_at else date.today().year
    return f"WP-{prefix}-{year}-{row.id:06d}"


def _policy(db, rows):
    names = labels_for(db, {"parts": {x.part_id for x in rows}, "locations": {x.location_id for x in rows}})
    return {x.id: f"{names['parts'].get(x.part_id, 'Item')} at {names['locations'].get(x.location_id, 'store')}" for x in rows}


def _hr(db, rows):
    names = labels_for(db, {"erp_employees": {x.employee_id for x in rows}})["erp_employees"]
    return {x.id: f"{x.kind} · {names.get(x.employee_id, 'Employee')}" for x in rows}


def _each(function):
    return lambda db, rows: {x.id: function(x) for x in rows}


SOURCES = {
    "customers": (Customer, _each(lambda x: x.name)),
    "users": (User, _each(lambda x: x.full_name or x.email)),
    "parts": (Part, _each(lambda x: f"{x.sku} · {x.name}")),
    "suppliers": (Supplier, _each(lambda x: x.name)),
    "locations": (Location, _each(lambda x: x.name)),
    "item_instances": (ItemInstance, _each(lambda x: x.serial_number)),
    "purchase_orders": (PurchaseOrder, _each(lambda x: f"PO-{x.id:06d}")),
    "stock_requests": (StockRequest, _each(lambda x: f"Stock request #{x.id}")),
    "erp_leads": (m.Lead, _each(lambda x: x.title)),
    "erp_quotations": (m.Quotation, _each(lambda x: f"{document_no(x)} · {x.title}")),
    "erp_contracts": (m.Contract, _each(lambda x: x.title)),
    "erp_projects": (m.Project, _each(lambda x: x.title)),
    "erp_employees": (m.Employee, _each(lambda x: x.name)),
    "erp_milestones": (m.Milestone, _each(lambda x: x.title)),
    "erp_invoices": (m.ErpInvoice, _each(document_no)),
    "erp_permits": (m.Permit, _each(document_no)),
    "erp_gate_passes": (m.GatePass, _each(document_no)),
    "erp_spares_dispatches": (m.SparesDispatch, _each(document_no)),
    "erp_requisitions": (m.Requisition, _each(lambda x: x.title)),
    "erp_installed_assets": (m.InstalledAsset, _each(lambda x: x.serial_number)),
    "erp_cost_centres": (m.CostCentre, _each(lambda x: x.name)),
    "erp_documents": (m.Document, _each(lambda x: x.filename)),
    "erp_customer_sites": (a.CustomerSite, _each(lambda x: x.name)),
    "erp_customer_contacts": (a.CustomerContact, _each(lambda x: x.name)),
    "erp_service_plans": (a.ServicePlan, _each(document_no)),
    "erp_spares_policies": (m.SparesPolicy, _policy),
    "erp_hr_requests": (m.HrRequest, _hr),
}


def labels_for(db, wanted: dict[str, set]) -> dict[str, dict[int, str]]:
    """One query per referenced table, whatever the number of rows.

    A page names the same customers and staff many times, so names are kept for
    the rest of the transaction; `erp_events` forgets them on commit."""
    result, known = {}, db.info.setdefault("erp_labels", {})
    for table, ids in wanted.items():
        ids, names = {x for x in ids if x is not None}, known.setdefault(table, {})
        missing = ids - names.keys()
        if missing and table in SOURCES:
            model, build = SOURCES[table]
            names.update(build(db, list(db.scalars(select(model).where(model.id.in_(missing))))))
        result[table] = {x: names[x] for x in ids if x in names}
    return result


def foreign_keys(model) -> dict[str, str]:
    """Column name to referenced table, for columns worth naming."""
    found = {}
    for attribute in inspect(model).column_attrs:
        column = attribute.columns[0]
        for key in column.foreign_keys:
            if key.column.table.name in SOURCES:
                found[attribute.key] = key.column.table.name
    return found


def with_labels(db, model, rows: list[dict]) -> list[dict]:
    """Add `labels` to serialized rows, and item names inside line lists."""
    keys = foreign_keys(model)
    wanted: dict[str, set] = {}
    for field, table in keys.items():
        wanted.setdefault(table, set()).update(row.get(field) for row in rows)
    for row in rows:
        for line in row.get("lines") or []:
            if isinstance(line, dict) and line.get("part_id"):
                wanted.setdefault("parts", set()).add(line["part_id"])
    sites = {site for row in rows for site in row.get("site_ids") or []}
    if sites:
        wanted.setdefault("erp_customer_sites", set()).update(sites)
    names = labels_for(db, wanted)
    for row in rows:
        row["labels"] = {field: names[table][row[field]] for field, table in keys.items() if row.get(field) in names[table]}
        if row.get("site_ids"):
            row["labels"]["site_ids"] = ", ".join(names["erp_customer_sites"].get(x, f"Site {x}") for x in row["site_ids"])
        if row.get("lines"):
            row["lines"] = [{**line, "part": names["parts"].get(line["part_id"])} if isinstance(line, dict) and line.get("part_id") else line
                            for line in row["lines"]]
    return rows
