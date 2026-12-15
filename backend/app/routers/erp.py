"""CRM/ERP workflows on the existing Western Pumps inventory and identity system."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import csv
import hashlib
import io
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from sqlalchemy import func, inspect, select
from sqlalchemy.orm import Session

from app.audit import log_audit
from app.db import get_db
from app.deps import get_current_user
from app.models import Customer, GoodsReceiptLine, ItemInstance, ItemStatus, Job, Location, Part, PartLocationStock, PurchaseOrder, PurchaseOrderLine, PurchaseOrderStatus, StockRequest, StockRequestStatus, StockTransaction, StockTransactionType, Supplier, User
from app import erp_models as m
from app import erp_schemas as s
from app import erp_advanced_models as am
from app import erp_approvals, erp_documents, erp_reports, erp_storage
from app.erp_labels import document_no, labels_for, with_labels
from app.erp_operations_models import ChecklistItem, GateException, GateScan
from app.erp_reports import REPORTS, invoice_positions
from app.access_roles import expand_roles
from app.erp_stock import consume_contract_reservation, regional_store_ids, warehouse_on_hand

router = APIRouter(prefix="/api/erp", tags=["CRM & ERP"])
CENTRAL = {"admin", "managing_director", "manager", "finance", "hr_officer", "hr_manager", "hsseq", "store_manager", "procurement", "yard", "audit_reviewer", "user_support"}
CENTRAL = expand_roles(CENTRAL)
SALES = {"admin", "manager", "contracts", "regional_manager"}
FINANCE = {"admin", "finance"}
HR = {"admin", "hr_officer", "hr_manager"}
HR = expand_roles(HR)
PROJECTS = {"admin", "manager", "projects", "lead_technician", "technician"}
READERS = {
    "accounts": (m.CommercialAccount, SALES | FINANCE | {"managing_director"}),
    "leads": (m.Lead, SALES),
    "quotations": (m.Quotation, SALES | FINANCE | {"managing_director"}),
    "contracts": (m.Contract, SALES | FINANCE | PROJECTS | HR | {"managing_director"}),
    "projects": (m.Project, SALES | FINANCE | PROJECTS | HR | {"managing_director", "hsseq"}),
    "employees": (m.Employee, HR),
    "certifications": (m.Certification, HR),
    "hr-requests": (m.HrRequest, HR),
    "attendance": (m.Attendance, PROJECTS | HR),
    "permits": (m.Permit, PROJECTS | HR | {"hsseq", "yard"}),
    "milestones": (m.Milestone, FINANCE | PROJECTS | HR),
    "invoices": (m.Invoice, FINANCE | HR | SALES | {"managing_director"}),
    "receipts": (m.Receipt, FINANCE | HR | {"managing_director"}),
    "credit-notes": (m.CreditNote, FINANCE | {"managing_director"}),
    "expenses": (m.Expense, FINANCE | HR | PROJECTS | {"managing_director"}),
    "closures": (m.FinancialClosure, FINANCE | HR | {"managing_director"}),
    "spares-policies": (m.SparesPolicy, PROJECTS | {"store_manager", "regional_manager", "contracts"}),
    "dispatches": (m.SparesDispatch, {"admin", "manager", "store_manager", "regional_manager", "contracts", "yard"}),
    "gate-passes": (m.GatePass, {"admin", "store_manager", "yard", "hsseq"}),
    "supplier-bills": (m.SupplierBill, FINANCE | {"procurement"}),
    "cost-centres": (m.CostCentre, FINANCE | HR | {"managing_director"}),
    "incidents": (m.Incident, PROJECTS | HR | {"hsseq"}),
    "assets": (m.InstalledAsset, SALES | PROJECTS),
    "service-tickets": (m.ServiceTicket, SALES | PROJECTS),
    "requisitions": (m.Requisition, FINANCE | {"procurement", "store_manager", "projects", "managing_director"}),
    "vendor-quotes": (m.VendorQuote, FINANCE | {"procurement", "store_manager", "managing_director"}),
}


def fail(message, code=422):
    raise HTTPException(code, message)


def permit_role(user, roles):
    if user.role not in expand_roles(roles):
        fail("Access denied", 403)


def tenant(db, user):
    return int(db.info.get("tenant_id", user.tenant_id))


def query(db, user, model):
    stmt = select(model).where(model.tenant_id == tenant(db, user))
    if user.role not in CENTRAL:
        regions = regions_for(db, user)
        if not regions:
            fail("Your account needs an assigned ERP region", 403)
        stmt = stmt.where(model.region.in_(regions))
    # Field technicians see only their own safety/attendance records and projects
    # for which they have been placed on a named site roster.
    if user.role in {"technician", "lead_technician"}:
        if model in {m.Permit, m.Attendance}:
            stmt = stmt.where(model.technician_id == user.id)
        elif model is m.Expense:
            stmt = stmt.where(m.Expense.created_by == user.id)
        elif model is m.Project:
            stmt = stmt.where(m.Project.id.in_(select(m.Attendance.project_id).where(
                m.Attendance.tenant_id == tenant(db, user), m.Attendance.technician_id == user.id)))
        elif hasattr(model, "project_id"):
            stmt = stmt.where(model.project_id.in_(select(m.Attendance.project_id).where(
                m.Attendance.tenant_id == tenant(db, user), m.Attendance.technician_id == user.id)))
        elif hasattr(model, "contract_id") or model is m.Contract:
            assigned_contracts = select(m.Project.contract_id).where(m.Project.id.in_(
                select(m.Attendance.project_id).where(m.Attendance.tenant_id == tenant(db, user), m.Attendance.technician_id == user.id)))
            stmt = stmt.where((model.id if model is m.Contract else model.contract_id).in_(assigned_contracts))
        elif hasattr(model, "asset_id"):
            assigned_projects = select(m.Attendance.project_id).where(m.Attendance.tenant_id == tenant(db, user), m.Attendance.technician_id == user.id)
            stmt = stmt.where(model.asset_id.in_(select(m.InstalledAsset.id).where(m.InstalledAsset.project_id.in_(assigned_projects))))
    return stmt


def get(db, user, model, record_id, lock=False):
    stmt = query(db, user, model).where(model.id == record_id)
    row = db.scalar(stmt.with_for_update() if lock else stmt)
    if row is None:
        fail("Record not found or outside your scope", 404)
    return row


def reference(db, user, model, record_id):
    row = db.scalar(select(model).where(model.id == record_id, model.tenant_id == tenant(db, user)))
    if row is None:
        fail("Referenced record not found", 404)
    return row


def regions_for(db, user):
    if user.role in CENTRAL:
        return s.REGIONS
    granted = list(db.scalars(select(am.UserRegionAccess.region).where(
        am.UserRegionAccess.tenant_id == tenant(db, user), am.UserRegionAccess.user_id == user.id)))
    return sorted(set(granted + ([user.region] if user.region in s.REGIONS else [])))


def region_check(user, region, db=None):
    allowed = regions_for(db, user) if db is not None else [user.region]
    if user.role not in CENTRAL and region not in allowed:
        fail("Cross-region access denied", 403)


def scope(db, user, region):
    region_check(user, region, db)
    return dict(tenant_id=tenant(db, user), region=region, created_by=user.id)


def money(value):
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def business_day():
    return datetime.now(ZoneInfo("Africa/Nairobi")).date()


def utc(value):
    return value.astimezone(timezone.utc).replace(tzinfo=None) if value.tzinfo else value


def serialize(row):
    result = {c.key: getattr(row, c.key) for c in inspect(row).mapper.column_attrs if c.key != "storage_key"}
    if hasattr(row, "id"):
        result["document_no"] = document_no(row)
    return result


# Commercial values stay with the office; technicians need the work, not its price.
FIELD_HIDDEN = {"value", "allowance_budget", "total", "subtotal", "cost_total", "unit_cost"}


def present(db, user, model, rows):
    """Serialized rows with readable names, less what this role should not see."""
    data = with_labels(db, model, [serialize(x) for x in rows])
    if user.role in {"technician", "lead_technician"}:
        hidden = FIELD_HIDDEN | ({"amount"} if model is m.Milestone else set())
        data = [{k: v for k, v in row.items() if k not in hidden} for row in data]
    derive_status(db, model, rows, data)
    if model is m.Invoice:
        positions = invoice_positions(db, rows)
        for row, source in zip(data, rows):
            row["outstanding"] = positions[source.id][3]
            row["status"] = "Paid" if row["outstanding"] <= 0 else "Overdue" if source.due_on < business_day() else "Partly paid" if positions[source.id][0] else "Unpaid"
    if model is m.SparesPolicy and rows:
        held = {(x.part_id, x.location_id): x.quantity_on_hand for x in db.scalars(select(PartLocationStock).where(
            PartLocationStock.location_id.in_({x.location_id for x in rows})))}
        for row in data:
            row["on_hand"] = held.get((row["part_id"], row["location_id"]), 0)
            row["status"] = "Depleted" if row["on_hand"] <= row["threshold"] else "In stock"
    return data


def derive_status(db, model, rows, data):
    """A status for records whose state follows from dates or linked records."""
    today, moment = business_day(), now()
    rules = {
        m.Certification: lambda x: "Expired" if x.expires_on < today else "Expiring" if x.expires_on <= today + timedelta(days=30) else "Valid",
        m.GatePass: lambda x: "Canceled" if x.canceled_at else "Released" if x.released_at else "Awaiting release",
        m.Employee: lambda x: "Active" if x.active else "Inactive",
        m.InstalledAsset: lambda x: "Under warranty" if x.warranty_until >= today else "Warranty expired",
        m.Permit: lambda x: "Expired" if x.status == "Approved" and x.valid_until < moment else x.status,
        m.Lead: lambda x: x.stage,
        am.CommissioningTest: lambda x: x.result,
        am.ServicePlan: lambda x: "Active" if x.active else "Ended",
    }
    if model is m.Milestone and rows:
        invoiced = set(db.scalars(select(m.Invoice.milestone_id).where(m.Invoice.milestone_id.in_([x.id for x in rows]))))
        rules[m.Milestone] = lambda x: "Invoiced" if x.id in invoiced else "Ready to invoice" if x.completed else "Planned"
    if model in rules:
        for row, source in zip(data, rows):
            row["status"] = rules[model](source)


def save(db, user, row, action="create", detail=None):
    db.add(row)
    db.flush()
    log_audit(db, user, action, row.__tablename__, row.id, detail=detail or {"region": row.region})
    db.commit()
    db.refresh(row)
    return serialize(row)


def settings(db, user):
    row = db.get(m.ErpSettings, tenant(db, user))
    if row is None:
        fail("Configure ERP approval limits and the Kiambu (Juja) warehouse first", 409)
    return row


@router.get("/context")
def context(workspace: str | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    allowed = [key for key, (_, roles) in READERS.items() if user.role in roles]
    permit_role(user, set().union(*(roles for _, roles in READERS.values())) | {"user_support", "audit_reviewer", "managing_director"})
    config = db.get(m.ErpSettings, tenant(db, user))
    from app.erp_workspaces import allowed_modules, allowed_reports, navigation, views, workspace_for, WORKSPACES
    if workspace:
        workspace_for(user, workspace)
        allowed = allowed_modules(user, workspace)
    return {"regions": regions_for(db, user),
            "modules": allowed, "role": user.role, "configured": config is not None,
            "workspace": workspace, "navigation": navigation(user, workspace) if workspace else [],
            "views": views(user, workspace) if workspace else [], "reports": allowed_reports(user, workspace) if workspace else [],
            "user": {"id": user.id, "name": user.full_name or user.email},
            "applications": [{"key": key, "title": value["title"], "subtitle": value["subtitle"]} for key, value in WORKSPACES.items() if user.role in value["roles"]],
            "default_tax_rate": config.default_tax_rate if config else None,
            "settings": {c: getattr(config, c) for c in s.SettingsInput.model_fields} if config and user.role == "admin" and workspace in {None, "erp"} else None}


@router.put("/settings")
def configure(payload: s.SettingsInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, {"admin"})
    location = db.get(Location, payload.warehouse_id)
    if not location or not location.is_active:
        fail("Select an active Kiambu (Juja) warehouse location")
    row = db.get(m.ErpSettings, tenant(db, user))
    old = {k: str(getattr(row, k)) for k in s.SettingsInput.model_fields} if row else None
    if row and row.warehouse_id != payload.warehouse_id and db.scalar(select(func.count()).select_from(m.SparesPolicy).where(m.SparesPolicy.tenant_id == tenant(db, user))):
        fail("Warehouse cannot change while spares policies exist", 409)
    if row is None:
        row = m.ErpSettings(tenant_id=tenant(db, user))
    for k, v in payload.model_dump().items():
        setattr(row, k, v)
    db.add(row)
    log_audit(db, user, "configure", "erp_settings", detail={"old": old, "new": payload.model_dump(mode="json")})
    db.commit()
    return {"configured": True}


@router.get("/records/{kind}")
def records(kind: str, region: str | None = None, search: str = "", limit: int = Query(200, ge=1, le=1000), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if kind not in READERS:
        fail("Unknown module", 404)
    model, roles = READERS[kind]
    permit_role(user, roles)
    stmt = query(db, user, model)
    if region:
        region_check(user, region, db)
        stmt = stmt.where(model.region == region)
    rows = present(db, user, model, list(db.scalars(stmt.order_by(model.id.desc()).limit(limit))))
    # Search is bounded and never bypasses authorization or regional filtering.
    return [x for x in rows if not search or search.lower() in str(x).lower()]


@router.post("/accounts", status_code=201)
def account(payload: s.AccountInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, FINANCE)
    reference(db, user, Customer, payload.customer_id)
    if db.scalar(query(db, user, m.CommercialAccount).where(m.CommercialAccount.customer_id == payload.customer_id, m.CommercialAccount.region == payload.region)):
        fail("A credit account already exists for this customer and region", 409)
    data = payload.model_dump(exclude={"region"})
    return save(db, user, m.CommercialAccount(**scope(db, user, payload.region), **data))


@router.put("/accounts/{record_id}/limit")
def credit_limit(record_id: int, payload: s.CreditLimitInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, FINANCE)
    row = get(db, user, m.CommercialAccount, record_id, True)
    old = str(row.credit_limit)
    row.credit_limit = payload.credit_limit
    return save(db, user, row, "credit_limit", {"old": old, "new": str(payload.credit_limit), "reason": payload.reason})


@router.post("/leads", status_code=201)
def lead(payload: s.LeadInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, SALES)
    reference(db, user, Customer, payload.customer_id)
    return save(db, user, m.Lead(**scope(db, user, payload.region), **payload.model_dump(exclude={"region"}), stage="Surveyed" if payload.survey_notes else "Lead"))


def invoice_balance(db, invoice):
    return invoice_positions(db, [invoice])[invoice.id][3]


@router.post("/quotations", status_code=201)
def quotation(payload: s.QuoteInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, SALES)
    config = settings(db, user)
    lead = get(db, user, m.Lead, payload.lead_id)
    if payload.valid_until and payload.valid_until < business_day():
        fail("The quotation's validity date has already passed")
    lines, total, cost, short = [], Decimal(0), Decimal(0), []
    quantities = {}
    for line in payload.lines:
        if line.part_id is not None:
            part = reference(db, user, Part, line.part_id)
            if not part.is_active or part.unit_price is None:
                fail("Every quote item requires an active inventory item with a recorded unit cost")
            quantities[part.id] = quantities.get(part.id, 0) + line.quantity
            if quantities[part.id] > part.quantity_on_hand - part.allocated_quantity and part.sku not in short:
                short.append(part.sku)
            unit_cost, detail = money(part.unit_price), {"sku": part.sku, "description": line.description or f"{part.sku} · {part.name}"}
        else:
            unit_cost, detail = money(line.unit_cost), {"sku": None, "description": line.description}
        net = money(line.unit_price * line.quantity * (1 - line.discount / 100))
        total += net
        cost += money(unit_cost * line.quantity)
        lines.append({**line.model_dump(mode="json"), **detail, "unit_cost": str(unit_cost), "line_total": str(net)})
    if total <= 0:
        fail("Quotation total must be positive")
    margin = (total - cost) / total * 100
    reasons = []
    if margin < config.minimum_margin:
        reasons.append("Below minimum margin")
    if any(x.discount > config.maximum_discount for x in payload.lines):
        reasons.append("Discount exceeds limit")
    # A shortage does not stop a quote; the approver sees that stock must be bought in.
    if short:
        reasons.append("Stock must be procured: " + ", ".join(short))
    account = db.scalar(query(db, user, m.CommercialAccount).where(m.CommercialAccount.customer_id == lead.customer_id, m.CommercialAccount.region == lead.region).with_for_update())
    invoices = list(db.scalars(query(db, user, m.Invoice).where(m.Invoice.customer_id == lead.customer_id)))
    outstanding = sum((x[3] for x in invoice_positions(db, invoices).values()), Decimal(0))
    if account is None or outstanding + total > account.credit_limit:
        reasons.append("Credit limit approval required")
    if any(x.role == "managing_director" and total >= x.minimum for x in erp_approvals.chain(db, tenant(db, user), "quotations")):
        reasons.append("Director approval required")
    lead.stage = "Quoted"
    valid_until = payload.valid_until or business_day() + timedelta(days=config.quote_validity_days or 30)
    # All quotes are independently approved; guardrail exceptions stay explicit.
    return save(db, user, m.Quotation(**scope(db, user, lead.region), lead_id=lead.id, customer_id=lead.customer_id, title=lead.title, lines=lines, total=total, cost_total=cost, valid_until=valid_until, approval_reason="; ".join(reasons)))


@router.post("/quotations/{record_id}/decision")
def quote_decision(record_id: int, payload: s.Decision, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return decide(db, user, "quotations", get(db, user, m.Quotation, record_id, True), payload)


def decide(db, user, kind, row, payload, check=None):
    """Run one approval step. `check` may refuse, or return True to require the Director."""
    step = erp_approvals.authorize(db, user, kind, row)
    old = row.status
    force_director = bool(check(step)) if check and payload.approve else False
    erp_approvals.record(db, user, kind, row, step, payload, force_director=force_director)
    return save(db, user, row, "decision", {"old": old, "new": row.status, "step": step.step, "role": step.role, "reason": payload.reason})


@router.post("/contracts", status_code=201)
def contract(payload: s.ContractInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, SALES)
    quote = get(db, user, m.Quotation, payload.quotation_id, True)
    if quote.status != "Approved":
        fail("Only an approved quotation can become a contract", 409)
    document = get(db, user, m.Document, payload.signed_document_id)
    if document.entity_type != "quotations" or document.entity_id != quote.id:
        fail("Attach the signed agreement to this quotation before conversion")
    if db.scalar(query(db, user, m.Contract).where(m.Contract.quotation_id == quote.id)):
        fail("Quotation already converted", 409)
    quote.status = "Converted"
    return save(db, user, m.Contract(**scope(db, user, quote.region), quotation_id=quote.id, customer_id=quote.customer_id, title=quote.title, site=payload.site, value=quote.total))


@router.post("/contracts/{record_id}/close")
def close_contract(record_id: int, payload: s.ReasonInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, SALES)
    row = get(db, user, m.Contract, record_id, True)
    if row.status != "Active":
        fail("Contract is already closed", 409)
    projects = list(db.scalars(select(m.Project).where(m.Project.contract_id == row.id)))
    if any(x.status != "Completed" for x in projects):
        fail("Complete every project before closing the contract", 409)
    closed = set(db.scalars(select(m.FinancialClosure.project_id).where(m.FinancialClosure.project_id.in_([x.id for x in projects]))))
    if any(x.id not in closed for x in projects):
        fail("HR must sign off every project's financial completion first", 409)
    if db.scalar(select(am.ContractBom.id).where(am.ContractBom.contract_id == row.id, am.ContractBom.status == "Reserved")):
        fail("Release the remaining reserved stock before closing the contract", 409)
    row.status, row.closed_on, row.closure_reason = "Closed", business_day(), payload.reason
    return save(db, user, row, "close", {"old": "Active", "new": "Closed", "reason": payload.reason})


@router.post("/projects", status_code=201)
def project(payload: s.ProjectInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, {"admin", "manager", "projects", "contracts", "regional_manager"})
    contract = get(db, user, m.Contract, payload.contract_id)
    if contract.status != "Active":
        fail("Contract is not active", 409)
    job = Job(tenant_id=tenant(db, user), customer_id=contract.customer_id, title=payload.title,
              description=f"ERP contract #{contract.id}", site_location_label=contract.site,
              created_by_user_id=user.id, status="open")
    db.add(job)
    db.flush()
    return save(db, user, m.Project(**scope(db, user, contract.region), **payload.model_dump(exclude={"scheduled_start"}), job_id=job.id, scheduled_start=utc(payload.scheduled_start)))


@router.post("/employees", status_code=201)
def employee(payload: s.EmployeeInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, HR)
    staff = reference(db, user, User, payload.user_id)
    # Head Office staff work across regions, so their profile may sit in any of them.
    if not staff.is_active or (staff.role not in CENTRAL and payload.region not in regions_for(db, staff)):
        fail("Employee must link to an active user assigned to the same region")
    if db.scalar(query(db, user, m.Employee).where(m.Employee.user_id == staff.id)):
        fail("Employee profile already exists", 409)
    return save(db, user, m.Employee(**scope(db, user, payload.region), **payload.model_dump(exclude={"region"})))


@router.put("/employees/{record_id}")
def update_employee(record_id: int, payload: s.EmployeeUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, HR)
    row = get(db, user, m.Employee, record_id, True)
    fields = payload.model_dump(exclude={"reason"})
    changed = {k for k, v in fields.items() if getattr(row, k) != v}
    for key, value in fields.items():
        setattr(row, key, value)
    # The audit trail is read outside HR, so it names the fields and not their contents.
    return save(db, user, row, "update", {"changed": sorted(changed), "active": row.active, "region": row.region, "reason": payload.reason})


@router.post("/certifications", status_code=201)
def certification(payload: s.CertificationInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, HR)
    employee = get(db, user, m.Employee, payload.employee_id)
    return save(db, user, m.Certification(**scope(db, user, employee.region), **payload.model_dump()))


@router.post("/hr-requests", status_code=201)
def hr_request(payload: s.HrInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, HR)
    employee = get(db, user, m.Employee, payload.employee_id)
    if payload.project_id:
        project = get(db, user, m.Project, payload.project_id)
        if project.region != employee.region:
            fail("Project and employee must belong to the same region")
        if db.scalar(query(db, user, m.FinancialClosure).where(m.FinancialClosure.project_id == project.id)):
            fail("Project financials are closed", 409)
    return save(db, user, m.HrRequest(**scope(db, user, employee.region), **payload.model_dump()))


@router.post("/hr-requests/{record_id}/decision")
def hr_decision(record_id: int, payload: s.Decision, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, {"admin", "hr_manager"})
    row = get(db, user, m.HrRequest, record_id, True)
    if row.status != "Pending Approval":
        fail("Request is not pending", 409)
    employee = get(db, user, m.Employee, row.employee_id, True)
    if row.created_by == user.id or employee.user_id == user.id:
        fail("An independent HR manager must decide this request", 403)
    if payload.approve:
        if row.kind == "Leave":
            if row.amount > employee.leave_balance:
                fail("Insufficient leave balance", 409)
            overlap = db.scalar(select(m.HrRequest.id).where(m.HrRequest.employee_id == employee.id, m.HrRequest.kind == "Leave", m.HrRequest.status == "Approved",
                                                             m.HrRequest.starts_on <= row.ends_on, m.HrRequest.ends_on >= row.starts_on))
            if overlap:
                fail("The employee already has approved leave in this period", 409)
            employee.leave_balance -= row.amount
        else:
            project = get(db, user, m.Project, row.project_id, True)
            ensure_open(db, user, project)
            spent = db.scalar(select(func.coalesce(func.sum(m.HrRequest.amount), 0)).where(m.HrRequest.project_id == project.id, m.HrRequest.kind == "Per Diem", m.HrRequest.status == "Approved"))
            if spent + row.amount > project.allowance_budget:
                fail("Per diem exceeds the project's allowance budget", 409)
    erp_approvals.record_single(db, user, "hr-requests", row, payload, row.amount if row.kind == "Per Diem" else None)
    return save(db, user, row, "decision", {"old": "Pending Approval", "new": row.status, "reason": payload.reason})


def technician(db, user, technician_id, region):
    staff = reference(db, user, User, technician_id)
    if not staff.is_active or staff.role not in {"technician", "lead_technician", "staff"} or region not in regions_for(db, staff):
        fail("Choose an active technician who works in the project region")
    return staff


@router.post("/attendance", status_code=201)
def attendance(payload: s.AttendanceInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, PROJECTS)
    project = get(db, user, m.Project, payload.project_id, True)
    technician(db, user, payload.technician_id, project.region)
    if project.status == "Completed":
        fail("Completed project attendance is locked", 409)
    if user.role in {"technician", "lead_technician"} and payload.technician_id != user.id:
        fail("Technicians can record only their own attendance", 403)
    if payload.attended_on > business_day():
        fail("Attendance cannot be recorded in the future")
    row = db.scalar(query(db, user, m.Attendance).where(m.Attendance.project_id == project.id, m.Attendance.technician_id == payload.technician_id, m.Attendance.attended_on == payload.attended_on))
    if row:
        row.status = payload.status
        return save(db, user, row, "attendance", payload.model_dump(mode="json"))
    return save(db, user, m.Attendance(**scope(db, user, project.region), **payload.model_dump()))


def permit_checks(db, user, row):
    """(label, passed, what to say when it fails) for each clearance condition."""
    photo = db.scalar(query(db, user, m.Document).where(m.Document.id == row.photo_id))
    return [
        ("Permit approved and in date", row.status == "Approved" and row.valid_from <= now() <= row.valid_until, "A currently valid HSSEQ-approved permit is required"),
        ("Job risk analysis signed", bool(row.jra_signed and row.jra), "A signed job risk analysis is required"),
        ("All four PPE items confirmed", all(row.ppe.get(x) is True for x in ("boots", "garments", "helmet", "gloves")), "All four PPE checks are required"),
        ("Full-attire photograph on file", photo is not None and photo.mime_type.startswith("image/") and erp_storage.available(db, photo.storage_key), "The technician's attire photograph is unavailable"),
    ]


def valid_permit(db, user, row):
    for _, passed, reason in permit_checks(db, user, row):
        if not passed:
            fail(reason, 409)


@router.post("/permits", status_code=201)
def permit(payload: s.PermitInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, PROJECTS | {"hsseq"})
    project = get(db, user, m.Project, payload.project_id)
    if project.status == "Completed":
        fail("Cannot issue a permit for a completed project", 409)
    technician(db, user, payload.technician_id, project.region)
    employee = db.scalar(query(db, user, m.Employee).where(m.Employee.user_id == payload.technician_id, m.Employee.active.is_(True)))
    if not employee:
        fail("Technician needs an active HR employee profile")
    if user.role in {"technician", "lead_technician"} and payload.technician_id != user.id:
        fail("Technicians can submit only their own permit", 403)
    start, end = utc(payload.valid_from), utc(payload.valid_until)
    if end <= start or end <= now():
        fail("Permit requires a valid, unexpired time window")
    photo = get(db, user, m.Document, payload.photo_id)
    if photo.entity_type != "projects" or photo.entity_id != project.id or not photo.mime_type.startswith("image/"):
        fail("Upload the attire photograph against this project")
    return save(db, user, m.Permit(**scope(db, user, project.region), **payload.model_dump(exclude={"valid_from", "valid_until"}), valid_from=start, valid_until=end))


@router.post("/permits/{record_id}/decision")
def permit_decision(record_id: int, payload: s.Decision, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, {"admin", "hsseq"})
    row = get(db, user, m.Permit, record_id, True)
    if row.status != "Pending Approval":
        fail("Permit is not pending", 409)
    if row.created_by == user.id or row.technician_id == user.id:
        fail("Permit requires independent HSSEQ approval", 403)
    if payload.approve:
        if row.valid_until <= now():
            fail("Permit has expired", 409)
        photo = get(db, user, m.Document, row.photo_id)
        if not erp_storage.available(db, photo.storage_key):
            fail("Attire photo is unavailable", 409)
    erp_approvals.record_single(db, user, "permits", row, payload)
    return save(db, user, row, "decision", {"old": "Pending Approval", "new": row.status, "reason": payload.reason})


@router.post("/projects/{record_id}/start")
def start_project(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, PROJECTS)
    row = get(db, user, m.Project, record_id, True)
    if row.status != "Not Attended":
        fail("Project has already started or completed", 409)
    roster = list(db.scalars(query(db, user, m.Attendance).where(m.Attendance.project_id == row.id, m.Attendance.status == "Attended", m.Attendance.attended_on == business_day())))
    if not roster:
        fail("Today's named technician site attendance is required", 409)
    for attendee in roster:
        p = db.scalar(query(db, user, m.Permit).where(m.Permit.project_id == row.id, m.Permit.technician_id == attendee.technician_id, m.Permit.status == "Approved", m.Permit.valid_from <= now(), m.Permit.valid_until >= now()).order_by(m.Permit.id.desc()))
        if not p:
            fail("Every attending technician needs a valid approved PTW", 409)
        valid_permit(db, user, p)
    row.status, row.actual_start = "In Progress", now()
    return save(db, user, row, "start", {"old": "Not Attended", "new": row.status})


@router.post("/projects/{record_id}/complete")
def complete_project(record_id: int, payload: s.CompletionInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, PROJECTS)
    row = get(db, user, m.Project, record_id, True)
    if row.status != "In Progress":
        fail("Only an in-progress project can be completed", 409)
    tests = list(db.scalars(query(db, user, am.CommissioningTest).where(am.CommissioningTest.project_id == row.id)))
    if any(test.result != "Passed" for test in tests):
        fail("All configured commissioning measurements must pass before completion", 409)
    checks = list(db.scalars(query(db, user, ChecklistItem).where(ChecklistItem.project_id == row.id)))
    if any(check.status not in {"Passed", "Not Applicable"} for check in checks):
        fail("Every field checklist item must pass before completion", 409)
    if payload.signoff_document_id:
        signature = get(db, user, m.Document, payload.signoff_document_id)
        if signature.entity_type != "projects" or signature.entity_id != row.id:
            fail("Attach the client's sign-off to this project")
    for k, v in payload.model_dump().items():
        setattr(row, k, v)
    row.status, row.completed_at = "Completed", now()
    return save(db, user, row, "complete", {"old": "In Progress", "new": row.status, "signoff": payload.client_signoff})


def ensure_open(db, user, project):
    if db.scalar(query(db, user, m.FinancialClosure).where(m.FinancialClosure.project_id == project.id)):
        fail("Project financials are closed", 409)


@router.post("/milestones", status_code=201)
def milestone(payload: s.MilestoneInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, FINANCE | {"manager", "projects"})
    project = get(db, user, m.Project, payload.project_id, True)
    ensure_open(db, user, project)
    contract = get(db, user, m.Contract, project.contract_id, True)
    project_ids = select(m.Project.id).where(m.Project.contract_id == contract.id)
    allocated = db.scalar(select(func.coalesce(func.sum(m.Milestone.amount), 0)).where(m.Milestone.project_id.in_(project_ids)))
    if allocated + payload.amount > contract.value:
        fail("Milestone allocations exceed the contract value", 409)
    return save(db, user, m.Milestone(**scope(db, user, project.region), **payload.model_dump()))


@router.post("/milestones/{record_id}/complete")
def milestone_complete(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, {"admin", "manager", "projects"})
    row = get(db, user, m.Milestone, record_id, True)
    project = get(db, user, m.Project, row.project_id, True)
    ensure_open(db, user, project)
    if project.status == "Not Attended" or row.completed:
        fail("Milestone cannot be completed in its current state", 409)
    row.completed, row.completed_at = True, now()
    return save(db, user, row, "complete")


@router.post("/invoices", status_code=201)
def invoice(payload: s.InvoiceInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, FINANCE)
    milestone = get(db, user, m.Milestone, payload.milestone_id, True)
    project = get(db, user, m.Project, milestone.project_id, True)
    ensure_open(db, user, project)
    if not milestone.completed:
        fail("Only completed milestones can be invoiced", 409)
    if db.scalar(query(db, user, m.Invoice).where(m.Invoice.milestone_id == milestone.id)):
        fail("Milestone already invoiced", 409)
    contract = get(db, user, m.Contract, project.contract_id)
    rate = payload.tax_rate if payload.tax_rate is not None else settings(db, user).default_tax_rate
    if rate is None:
        fail("Enter the tax rate, or set a default rate in ERP settings")
    tax = money(milestone.amount * rate / 100)
    return save(db, user, m.Invoice(**scope(db, user, project.region), milestone_id=milestone.id, project_id=project.id, customer_id=contract.customer_id, subtotal=milestone.amount, tax=tax, total=milestone.amount + tax, due_on=payload.due_on))


@router.post("/receipts", status_code=201)
def receipt(payload: s.ReceiptInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, FINANCE)
    invoice = get(db, user, m.Invoice, payload.invoice_id, True)
    if payload.amount > invoice_balance(db, invoice):
        fail("Receipt exceeds the invoice's outstanding balance", 409)
    if db.scalar(query(db, user, m.Receipt).where(m.Receipt.reference == payload.reference)):
        fail("Payment reference already recorded", 409)
    return save(db, user, m.Receipt(**scope(db, user, invoice.region), **payload.model_dump()))


@router.post("/credit-notes", status_code=201)
def credit(payload: s.CreditInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, FINANCE)
    invoice = get(db, user, m.Invoice, payload.invoice_id, True)
    project = get(db, user, m.Project, invoice.project_id, True)
    ensure_open(db, user, project)
    if payload.amount > invoice_balance(db, invoice):
        fail("Credit note exceeds the invoice's outstanding balance", 409)
    previous_amount = db.scalar(select(func.coalesce(func.sum(m.CreditNote.amount), 0)).where(m.CreditNote.invoice_id == invoice.id))
    previous_subtotal = db.scalar(select(func.coalesce(func.sum(m.CreditNote.subtotal), 0)).where(m.CreditNote.invoice_id == invoice.id))
    subtotal = money((previous_amount + payload.amount) * invoice.subtotal / invoice.total) - previous_subtotal
    return save(db, user, m.CreditNote(**scope(db, user, invoice.region), **payload.model_dump(), subtotal=subtotal, tax=payload.amount - subtotal))


@router.post("/expenses", status_code=201)
def expense(payload: s.ExpenseInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, PROJECTS | FINANCE | {"hr_officer", "hr_manager"})
    if payload.incurred_on and payload.incurred_on > business_day():
        fail("An expense cannot be claimed before it is incurred")
    if payload.project_id:
        permit_role(user, PROJECTS | FINANCE)
        project = get(db, user, m.Project, payload.project_id, True)
        ensure_open(db, user, project)
        region = project.region
    else:
        permit_role(user, FINANCE | {"manager", "projects", "hr_officer", "hr_manager"})
        centre = reference(db, user, m.CostCentre, payload.cost_centre_id)
        if centre.project_id:
            fail("Charge project spending to its project")
        region = centre.region
    return save(db, user, m.Expense(**scope(db, user, region), **payload.model_dump()))


@router.post("/expenses/{record_id}/decision")
def expense_decision(record_id: int, payload: s.Decision, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = get(db, user, m.Expense, record_id, True)
    project = get(db, user, m.Project, row.project_id, True) if row.project_id else None
    if project:
        ensure_open(db, user, project)

    def overspend(step):
        centre = db.scalar(select(m.CostCentre).where(m.CostCentre.project_id == project.id) if project
                           else select(m.CostCentre).where(m.CostCentre.id == row.cost_centre_id).with_for_update())
        if centre is None:
            fail("Configure the project's cost-centre budget before approving expenses", 409)
        if project is None:
            spent = db.scalar(select(func.coalesce(func.sum(m.Expense.amount), 0)).where(m.Expense.cost_centre_id == centre.id, m.Expense.status == "Approved"))
        else:
            position = project_financials(db, user, project)
            if not position["stock_cost_complete"]:
                fail("Resolve missing inventory costs before approving project spend", 409)
            spent = Decimal(position["site_expenses"]) + Decimal(position["approved_per_diem"]) + Decimal(position["stock_cost"])
        return spent + row.amount > centre.budget

    return decide(db, user, "expenses", row, payload, overspend)


def project_financials(db, user, project):
    return erp_reports.financials(db, [project])[project.id]


@router.post("/projects/{record_id}/close-financials", status_code=201)
def closure(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, {"admin", "hr_manager"})
    project = get(db, user, m.Project, record_id, True)
    ensure_open(db, user, project)
    if project.status != "Completed":
        fail("Project must be completed before HR financial sign-off", 409)
    pending_expenses = db.scalar(select(func.count()).select_from(m.Expense).where(m.Expense.project_id == project.id, m.Expense.status.in_(["Pending Approval", "Pending Director"])))
    pending_hr = db.scalar(select(func.count()).select_from(m.HrRequest).where(m.HrRequest.project_id == project.id, m.HrRequest.status == "Pending Approval"))
    unbilled = db.scalar(select(func.count()).select_from(m.Milestone).where(m.Milestone.project_id == project.id, ~m.Milestone.id.in_(select(m.Invoice.milestone_id))))
    if pending_expenses or pending_hr or unbilled:
        fail("Resolve pending expenses, HR requests and unbilled milestones before financial closure", 409)
    snapshot = project_financials(db, user, project)
    if not snapshot["stock_cost_complete"]:
        fail("Resolve missing inventory costs before financial sign-off", 409)
    return save(db, user, m.FinancialClosure(**scope(db, user, project.region), project_id=project.id, snapshot=snapshot, signed_by=user.id), "financial_signoff", snapshot)


HR_RECORDS = {"employees", "certifications", "hr-requests", "leave-allocations", "perdiem-payments", "closures"}


def attachment_roles(kind):
    """Who may attach, comment on or assign a record. HR reads Finance and HSSEQ records without changing them."""
    roles = READERS[kind][1]
    return roles if kind in HR_RECORDS else roles - {"hr_officer", "hr_manager"}


def document_entity(db, user, kind, record_id, write=False):
    if kind not in READERS:
        fail("Unsupported attachment entity", 404)
    model, roles = READERS[kind]
    permit_role(user, attachment_roles(kind) if write else roles)
    return get(db, user, model, record_id)


@router.post("/documents/{kind}/{record_id}", status_code=201)
def upload_document(kind: str, record_id: int, file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    entity = document_entity(db, user, kind, record_id, True)
    content = file.file.read(10 * 1024 * 1024 + 1)
    if not content or len(content) > 10 * 1024 * 1024:
        fail("Attachment must be between 1 byte and 10 MB")
    mime = None
    if content.startswith(b"%PDF-"):
        mime = "application/pdf"
    elif content.startswith(b"\xff\xd8\xff"):
        mime = "image/jpeg"
    elif content.startswith(b"\x89PNG\r\n\x1a\n"):
        mime = "image/png"
    elif content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        mime = "image/webp"
    if mime is None:
        fail("Only PDF, JPEG, PNG and WebP attachments are supported")
    if mime.startswith("image/"):
        from PIL import Image, UnidentifiedImageError
        try:
            with Image.open(io.BytesIO(content)) as img:
                img.verify()
        except (UnidentifiedImageError, OSError, ValueError):
            fail("Invalid image attachment")
    key = uuid4().hex
    erp_storage.store(db, tenant(db, user), key, content)
    row = m.Document(**scope(db, user, entity.region), entity_type=kind, entity_id=record_id,
                     filename=Path((file.filename or "attachment").replace("\\", "/")).name[:255], mime_type=mime,
                     storage_key=key, sha256=hashlib.sha256(content).hexdigest(), size=len(content))
    try:
        return save(db, user, row, "upload", {"entity": kind, "entity_id": record_id, "sha256": row.sha256})
    except Exception:
        erp_storage.discard(key)
        raise


@router.get("/documents/{kind}/{record_id}")
def documents(kind: str, record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    document_entity(db, user, kind, record_id)
    rows = present(db, user, m.Document, list(db.scalars(query(db, user, m.Document).where(m.Document.entity_type == kind, m.Document.entity_id == record_id).order_by(m.Document.id.desc()))))
    replaced = {x.previous_document_id: x for x in db.scalars(select(am.DocumentVersion).where(am.DocumentVersion.previous_document_id.in_([x["id"] for x in rows])))}
    for row in rows:
        row["replaced_by"] = replaced[row["id"]].document_id if row["id"] in replaced else None
    return rows


@router.get("/document/{record_id}/download")
def download_document(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = get(db, user, m.Document, record_id)
    document_entity(db, user, row.entity_type, row.entity_id)
    content = erp_storage.load(db, row.storage_key)
    if content is None:
        fail("Attachment unavailable", 404)
    log_audit(db, user, "download", "erp_documents", row.id)
    db.commit()
    extension = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}.get(row.mime_type, "bin")
    return Response(content, media_type=row.mime_type, headers={"Content-Disposition": f'attachment; filename="attachment-{row.id}.{extension}"', "X-Content-Type-Options": "nosniff"})


@router.post("/spares-policies", status_code=201)
def spares_policy(payload: s.SparesInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, {"admin", "store_manager"})
    config = settings(db, user)
    reference(db, user, Part, payload.part_id)
    location = db.get(Location, payload.location_id)
    if not location or not location.is_active or payload.location_id == config.warehouse_id or payload.target <= payload.threshold:
        fail("Choose an active regional location and a target greater than the depletion threshold")
    other = db.scalar(query(db, user, m.SparesPolicy).where(m.SparesPolicy.location_id == payload.location_id, m.SparesPolicy.region != payload.region))
    if other:
        fail("This location is already assigned to another region", 409)
    if db.scalar(query(db, user, m.SparesPolicy).where(m.SparesPolicy.part_id == payload.part_id, m.SparesPolicy.location_id == payload.location_id)):
        fail("Policy already exists", 409)
    return save(db, user, m.SparesPolicy(**scope(db, user, payload.region), **payload.model_dump(exclude={"region"}), warehouse_id=config.warehouse_id))


@router.post("/spares-policies/{record_id}/consume")
def consume_spares(record_id: int, payload: s.SparesConsumptionInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, PROJECTS)
    policy = get(db, user, m.SparesPolicy, record_id, True)
    permit = get(db, user, m.Permit, payload.permit_id)
    valid_permit(db, user, permit)
    project = get(db, user, m.Project, permit.project_id, True)
    ensure_open(db, user, project)
    if policy.region != project.region or project.status != "In Progress":
        fail("Regional spares require an in-progress project in the same region", 409)
    part = db.scalar(select(Part).where(Part.id == policy.part_id, Part.tenant_id == tenant(db, user)).with_for_update())
    if part is None or not part.is_active or part.tracking_type != "BATCH":
        fail("Use the existing scan workflow for serialized items", 409)
    stock = db.scalar(select(PartLocationStock).where(PartLocationStock.part_id == policy.part_id, PartLocationStock.location_id == policy.location_id).with_for_update())
    consume_contract_reservation(db, part, project.job_id, payload.quantity)
    if not stock or stock.quantity_on_hand < payload.quantity or part.quantity_on_hand - part.allocated_quantity < payload.quantity:
        fail("Insufficient available regional spares", 409)
    stock.quantity_on_hand -= payload.quantity
    part.quantity_on_hand -= payload.quantity
    db.add(StockTransaction(tenant_id=tenant(db, user), part_id=part.id, job_id=project.job_id,
        created_by_user_id=user.id, technician_id=permit.technician_id, transaction_type=StockTransactionType.OUT,
        quantity_delta=-payload.quantity, movement_type="REGIONAL_USAGE", notes=f"Project#{project.id}; regional location {policy.location_id}; PTW#{permit.id}"))
    log_audit(db, user, "regional_usage", "erp_spares_policies", policy.id,
              {"project_id": project.id, "quantity": payload.quantity, "location_id": policy.location_id})
    db.commit()
    return {"on_hand": stock.quantity_on_hand, "consumed": payload.quantity}


@router.post("/gate-passes", status_code=201)
def gate_pass(payload: s.GateInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, {"admin", "yard", "store_manager"})
    permit = get(db, user, m.Permit, payload.permit_id)
    valid_permit(db, user, permit)
    if bool(payload.dispatch_id) == bool(payload.stock_request_id):
        fail("Link exactly one replenishment dispatch or issued project stock request")
    if payload.dispatch_id:
        dispatch = get(db, user, m.SparesDispatch, payload.dispatch_id, True)
        if dispatch.region != permit.region or dispatch.status != "Pending Clearance":
            fail("Dispatch must be pending clearance in the permit's region", 409)
        if db.scalar(query(db, user, m.GatePass).where(m.GatePass.dispatch_id == dispatch.id)):
            fail("Dispatch already has a gate pass", 409)
    else:
        request = reference(db, user, StockRequest, payload.stock_request_id)
        project = get(db, user, m.Project, permit.project_id)
        if request.job_id != project.job_id or request.status != StockRequestStatus.ISSUED:
            fail("Gate pass requires an issued stock request for the permit's project", 409)
        if db.scalar(query(db, user, m.GatePass).where(m.GatePass.stock_request_id == request.id)):
            fail("Stock request already has a gate pass", 409)
    return save(db, user, m.GatePass(**scope(db, user, permit.region), **payload.model_dump()))


def gate_load(db, user, row):
    """What a gate pass covers: item lines, and every serial that must be on the vehicle."""
    if row.dispatch_id:
        dispatch = get(db, user, m.SparesDispatch, row.dispatch_id)
        policy = get(db, user, m.SparesPolicy, dispatch.policy_id)
        lines = {policy.part_id: dispatch.quantity}
        serials = list(db.scalars(select(am.DispatchPick.instance_id).where(am.DispatchPick.dispatch_id == dispatch.id)))
    elif row.stock_request_id:
        request = reference(db, user, StockRequest, row.stock_request_id)
        lines = {}
        for line in request.lines:
            lines[line.part_id] = lines.get(line.part_id, 0) + line.quantity
        issued = db.scalars(select(StockTransaction).where(StockTransaction.request_id == request.id, StockTransaction.movement_type == "ISSUE",
                                                           StockTransaction.item_instance_id.is_not(None)))
        serials = list(dict.fromkeys(x.item_instance_id for x in issued))
    else:
        return {"items": [], "serials": []}
    names = labels_for(db, {"parts": set(lines)})["parts"]
    scanned = set(db.scalars(select(GateScan.instance_id).where(GateScan.gate_pass_id == row.id)))
    units = {x.id: x for x in db.scalars(select(ItemInstance).where(ItemInstance.id.in_(serials)))} if serials else {}
    return {"items": [{"part_id": key, "part": names.get(key), "quantity": quantity} for key, quantity in lines.items()],
            "serials": [{"id": key, "serial_number": units[key].serial_number, "scanned": key in scanned} for key in serials if key in units]}


def gate_checks(db, user, row):
    """Every flag that must be green before the yard can release the vehicle."""
    load = gate_load(db, user, row)
    checks = permit_checks(db, user, get(db, user, m.Permit, row.permit_id))
    if row.dispatch_id:
        dispatch = get(db, user, m.SparesDispatch, row.dispatch_id)
        part = reference(db, user, Part, load["items"][0]["part_id"])
        checks.append(("Stores have cleared the load", dispatch.status == "Pending Clearance", "The dispatch has already been processed"))
        checks.append(("Juja holds the quantity", warehouse_on_hand(db, part) >= dispatch.quantity, "Insufficient Kiambu (Juja) warehouse stock"))
        if part.tracking_type != "BATCH":
            checks.append(("Every serial picked by stores", len(load["serials"]) == dispatch.quantity, "Scan every serialized item before releasing this replenishment"))
    elif row.stock_request_id:
        request = reference(db, user, StockRequest, row.stock_request_id)
        checks.append(("Stores have issued the load", request.status == StockRequestStatus.ISSUED, "Project stock is no longer cleared for dispatch"))
    if load["serials"]:
        checks.append(("Every serial checked at the gate", all(x["scanned"] for x in load["serials"]), "Scan every serial number on the vehicle before release"))
    open_exceptions = db.scalar(select(func.count()).select_from(GateException).where(GateException.gate_pass_id == row.id, GateException.status == "Open"))
    checks.append(("No open dispatch exception", not open_exceptions, "Resolve the open dispatch exception before release"))
    return load, checks


@router.get("/gate-passes/{record_id}/clearance")
def gate_clearance(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, READERS["gate-passes"][1])
    row = get(db, user, m.GatePass, record_id)
    load, checks = gate_checks(db, user, row)
    exceptions = list(db.scalars(query(db, user, GateException).where(GateException.gate_pass_id == row.id).order_by(GateException.id)))
    settled = bool(row.released_at or row.canceled_at)
    return {**load, "released_at": row.released_at, "canceled_at": row.canceled_at,
            "checks": [] if settled else [{"label": label, "passed": passed, "reason": None if passed else reason} for label, passed, reason in checks],
            "ready": not settled and all(passed for _, passed, _ in checks),
            "exceptions": present(db, user, GateException, exceptions)}


@router.post("/gate-passes/{record_id}/release")
def release(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, {"admin", "yard"})
    row = get(db, user, m.GatePass, record_id, True)
    if row.released_at or row.canceled_at:
        fail("Gate pass already released or canceled", 409)
    load, checks = gate_checks(db, user, row)
    for _, passed, reason in checks:
        if not passed:
            fail(reason, 409)
    if row.dispatch_id:
        dispatch = get(db, user, m.SparesDispatch, row.dispatch_id, True)
        policy = get(db, user, m.SparesPolicy, dispatch.policy_id)
        part = db.scalar(select(Part).where(Part.id == policy.part_id, Part.tenant_id == tenant(db, user)).with_for_update())
        if dispatch.status != "Pending Clearance" or warehouse_on_hand(db, part) < dispatch.quantity:
            fail("Insufficient Kiambu (Juja) warehouse stock", 409)
        stores = regional_store_ids(db, part.tenant_id)
        for unit in load["serials"]:
            instance = db.scalar(select(ItemInstance).where(ItemInstance.id == unit["id"], ItemInstance.tenant_id == tenant(db, user)).with_for_update())
            if not instance or instance.status != ItemStatus.AVAILABLE or instance.location_id in stores:
                fail("A picked serial is no longer available at Juja", 409)
            instance.location_id = policy.location_id
        # Imported items may have no warehouse row; the ledger total is what was checked above.
        source = db.scalar(select(PartLocationStock).where(PartLocationStock.part_id == part.id, PartLocationStock.location_id == policy.warehouse_id).with_for_update())
        destination = db.scalar(select(PartLocationStock).where(PartLocationStock.part_id == part.id, PartLocationStock.location_id == policy.location_id).with_for_update())
        if not destination:
            destination = PartLocationStock(part_id=part.id, location_id=policy.location_id, quantity_on_hand=0)
            db.add(destination)
        if source:
            source.quantity_on_hand = max(0, source.quantity_on_hand - dispatch.quantity)
        destination.quantity_on_hand += dispatch.quantity
        # Transfers conserve total on-hand; record both sides in the existing ledger.
        for delta, movement in [(-dispatch.quantity, "ERP_TRANSFER_OUT"), (dispatch.quantity, "ERP_TRANSFER_IN")]:
            db.add(StockTransaction(tenant_id=tenant(db, user), part_id=part.id, created_by_user_id=user.id,
                transaction_type=StockTransactionType.ADJUST, quantity_delta=delta, movement_type=movement,
                notes=f"GatePass#{row.id}; Juja location {policy.warehouse_id} -> regional location {policy.location_id}"))
        dispatch.status, dispatch.open_key = "Dispatched", None
    row.released_at, row.released_by = now(), user.id
    return save(db, user, row, "gate_release", {"dispatch_id": row.dispatch_id, "permit_id": row.permit_id, "vehicle": row.vehicle})


@router.post("/gate-passes/{record_id}/cancel")
def cancel_gate_pass(record_id: int, payload: s.ReasonInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Withdraw an unreleased pass so the load can be corrected and reissued."""
    permit_role(user, {"admin", "yard", "store_manager"})
    row = get(db, user, m.GatePass, record_id, True)
    if row.released_at or row.canceled_at:
        fail("Gate pass already released or canceled", 409)
    detail = {"dispatch_id": row.dispatch_id, "stock_request_id": row.stock_request_id, "reason": payload.reason}
    row.canceled_at, row.cancel_reason = now(), payload.reason
    row.dispatch_id = row.stock_request_id = None
    return save(db, user, row, "cancel", detail)


@router.post("/supplier-bills", status_code=201)
def supplier_bill(payload: s.BillInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, FINANCE)
    po = reference(db, user, PurchaseOrder, payload.purchase_order_id)
    # Lock the PO to serialize cumulative partial invoices.
    db.scalar(select(PurchaseOrder).where(PurchaseOrder.id == po.id).with_for_update())
    if str(getattr(po.status, "value", po.status)) not in {"APPROVED", "SENT", "RECEIVING", "CLOSED"}:
        fail("Purchase order is not approved", 409)
    if db.scalar(query(db, user, m.SupplierBill).where(m.SupplierBill.supplier_id == po.supplier_id, m.SupplierBill.reference == payload.reference)):
        fail("Supplier invoice reference already recorded", 409)
    previous = list(db.scalars(query(db, user, m.SupplierBill).where(m.SupplierBill.purchase_order_id == po.id)))
    used = {}
    for bill in previous:
        for line in bill.lines:
            key = line["purchase_order_line_id"]
            used[key] = used.get(key, 0) + line["quantity"]
    total, lines = Decimal(0), []
    for line in payload.lines:
        po_line = reference(db, user, PurchaseOrderLine, line.purchase_order_line_id)
        if po_line.purchase_order_id != po.id or po_line.unit_cost is None or money(po_line.unit_cost) != line.unit_cost:
            fail("Supplier invoice price does not match the PO", 409)
        accepted = db.scalar(select(func.coalesce(func.sum(GoodsReceiptLine.accepted_quantity), 0)).where(GoodsReceiptLine.purchase_order_line_id == po_line.id))
        used[po_line.id] = used.get(po_line.id, 0) + line.quantity
        if used[po_line.id] > min(accepted, po_line.ordered_quantity):
            fail("Cumulative supplier billing exceeds accepted GRN or PO quantity", 409)
        total += money(line.unit_cost * line.quantity)
        lines.append({**line.model_dump(mode="json"), "part_id": po_line.part_id})
    return save(db, user, m.SupplierBill(**scope(db, user, payload.region), supplier_id=po.supplier_id, purchase_order_id=po.id, reference=payload.reference, lines=lines, total=total))


@router.post("/supplier-bills/{record_id}/pay")
def pay_supplier(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, FINANCE)
    row = get(db, user, m.SupplierBill, record_id, True)
    if row.status != "Matched":
        fail("Only an unpaid matched supplier invoice can be released", 409)
    if row.created_by == user.id:
        fail("Supplier payment release requires an independent Finance user", 403)
    row.status = "Payment Authorized"
    return save(db, user, row, "payment_authorized", {"total": str(row.total)})


@router.post("/supplier-bills/{record_id}/settle")
def settle_supplier(record_id: int, payload: s.SettlementInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Record a payment made outside this system. No money is moved."""
    permit_role(user, FINANCE)
    row = get(db, user, m.SupplierBill, record_id, True)
    if row.status != "Payment Authorized":
        fail("Only an authorized supplier invoice can be marked paid", 409)
    if payload.paid_on > business_day():
        fail("Payment date cannot be in the future")
    if db.scalar(query(db, user, m.SupplierBill).where(m.SupplierBill.payment_reference == payload.payment_reference, m.SupplierBill.supplier_id != row.supplier_id)):
        fail("This payment reference is already recorded for another supplier", 409)
    row.status, row.payment_reference, row.paid_on = "Paid", payload.payment_reference, payload.paid_on
    return save(db, user, row, "settle", {"old": "Payment Authorized", "new": "Paid", "reference": payload.payment_reference})


@router.post("/cost-centres", status_code=201)
def budget(payload: s.BudgetInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, FINANCE)
    if payload.project_id is None:
        taken = query(db, user, m.CostCentre).where(func.lower(m.CostCentre.department) == payload.department.lower(),
                                                    m.CostCentre.region == payload.region, m.CostCentre.fiscal_year == payload.fiscal_year)
        if db.scalar(taken):
            fail("This department already has a budget for the region and year", 409)
        return save(db, user, m.CostCentre(**scope(db, user, payload.region), **payload.model_dump(exclude={"region"})))
    project = get(db, user, m.Project, payload.project_id, True)
    ensure_open(db, user, project)
    if db.scalar(query(db, user, m.CostCentre).where(m.CostCentre.project_id == project.id)):
        fail("Project cost centre already exists", 409)
    return save(db, user, m.CostCentre(**scope(db, user, project.region), **payload.model_dump(exclude={"region"})))


@router.put("/cost-centres/{record_id}/budget")
def revise_budget(record_id: int, payload: s.BudgetRevision, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, FINANCE)
    row = get(db, user, m.CostCentre, record_id, True)
    if row.project_id:
        ensure_open(db, user, get(db, user, m.Project, row.project_id, True))
    old = str(row.budget)
    row.budget = payload.budget
    return save(db, user, row, "revise_budget", {"old": old, "new": str(payload.budget), "reason": payload.reason})


@router.post("/incidents", status_code=201)
def incident(payload: s.IncidentInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, PROJECTS | {"hsseq"})
    project = get(db, user, m.Project, payload.project_id)
    return save(db, user, m.Incident(**scope(db, user, project.region), **payload.model_dump()))


@router.post("/incidents/{record_id}/close")
def close_incident(record_id: int, payload: s.ReasonInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, {"admin", "hsseq"})
    row = get(db, user, m.Incident, record_id, True)
    if row.status != "Open":
        fail("Incident is already closed", 409)
    row.status, row.closed_by, row.closed_at, row.closure_notes = "Closed", user.id, now(), payload.reason
    return save(db, user, row, "close", {"old": "Open", "new": "Closed", "notes": payload.reason})


@router.post("/assets", status_code=201)
def asset(payload: s.AssetInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, {"admin", "manager", "projects"})
    project = get(db, user, m.Project, payload.project_id)
    reference(db, user, Part, payload.part_id)
    if db.scalar(query(db, user, m.InstalledAsset).where(m.InstalledAsset.serial_number == payload.serial_number)):
        fail("Serial number is already registered", 409)
    return save(db, user, m.InstalledAsset(**scope(db, user, project.region), **payload.model_dump()))


def response_hours(db, asset, priority):
    """The agreed response time: the AMC plan first, then the contract's SLA."""
    plan = db.scalar(select(am.ServicePlan.response_hours).where(am.ServicePlan.asset_id == asset.id, am.ServicePlan.active.is_(True)))
    if plan is None:
        contract_id = select(m.Project.contract_id).where(m.Project.id == asset.project_id).scalar_subquery()
        plan = db.scalar(select(am.ContractTerms.response_hours).where(am.ContractTerms.contract_id == contract_id))
    return plan or {"Urgent": 4, "High": 24, "Normal": 72, "Low": 168}[priority]


@router.post("/service-tickets", status_code=201)
def service_ticket(payload: s.TicketInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, SALES | PROJECTS)
    asset = get(db, user, m.InstalledAsset, payload.asset_id)
    due_at = now() + timedelta(hours=response_hours(db, asset, payload.priority))
    return save(db, user, m.ServiceTicket(**scope(db, user, asset.region), **payload.model_dump(), due_at=due_at))


@router.post("/service-tickets/{record_id}/assign")
def assign_ticket(record_id: int, payload: s.TicketAssignment, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, {"admin", "manager", "projects"})
    row = get(db, user, m.ServiceTicket, record_id, True)
    if row.status != "Open":
        fail("Ticket is already resolved", 409)
    staff = technician(db, user, payload.assigned_to, row.region)
    old = {"assigned_to": row.assigned_to, "priority": row.priority}
    row.assigned_to, row.priority = staff.id, payload.priority or row.priority
    return save(db, user, row, "assign", {"old": old, "new": {"assigned_to": row.assigned_to, "priority": row.priority}})


@router.post("/service-tickets/{record_id}/resolve")
def resolve_ticket(record_id: int, payload: s.ResolutionInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, PROJECTS)
    row = get(db, user, m.ServiceTicket, record_id, True)
    if row.status != "Open":
        fail("Ticket is already resolved", 409)
    row.status, row.resolution, row.resolved_at = "Resolved", payload.resolution, now()
    return save(db, user, row, "resolve", {"resolution": payload.resolution})


@router.post("/requisitions", status_code=201)
def requisition(payload: s.RequisitionInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, {"admin", "procurement", "store_manager", "projects"})
    if payload.project_id:
        project = get(db, user, m.Project, payload.project_id, True)
        ensure_open(db, user, project)
        if project.region != payload.region:
            fail("Project and requisition regions must match")
    ids = [line.part_id for line in payload.lines]
    if len(set(ids)) != len(ids):
        fail("List each requested inventory item once")
    for part_id in ids:
        reference(db, user, Part, part_id)
    return save(db, user, m.Requisition(**scope(db, user, payload.region), **payload.model_dump(mode="json", exclude={"region"})))


@router.post("/vendor-quotes", status_code=201)
def vendor_quote(payload: s.VendorQuoteInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, {"admin", "procurement"})
    req = get(db, user, m.Requisition, payload.requisition_id, True)
    if req.status != "RFQ":
        fail("Requisition is no longer accepting vendor quotes", 409)
    reference(db, user, Supplier, payload.supplier_id)
    if db.scalar(query(db, user, m.VendorQuote).where(m.VendorQuote.requisition_id == req.id, m.VendorQuote.supplier_id == payload.supplier_id)):
        fail("Vendor quote already recorded", 409)
    requested = {x["part_id"]: x["quantity"] for x in req.lines}
    if len(payload.lines) != len(requested) or set(x.part_id for x in payload.lines) != set(requested):
        fail("Vendor must price every requested item exactly once")
    total = sum((money(x.unit_cost * requested[x.part_id]) for x in payload.lines), Decimal(0))
    return save(db, user, m.VendorQuote(**scope(db, user, req.region), **payload.model_dump(mode="json"), total=total))


@router.post("/vendor-quotes/{record_id}/create-po")
def vendor_po(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    permit_role(user, {"admin", "procurement"})
    vendor = get(db, user, m.VendorQuote, record_id)
    req = get(db, user, m.Requisition, vendor.requisition_id, True)
    settings(db, user)
    if req.status != "RFQ" or req.purchase_order_id:
        fail("Requisition already has a purchase order", 409)
    if req.project_id:
        ensure_open(db, user, get(db, user, m.Project, req.project_id, True))
    po = PurchaseOrder(tenant_id=tenant(db, user), supplier_id=vendor.supplier_id, status=PurchaseOrderStatus.DRAFT, notes=f"ERP requisition #{req.id}; selected vendor quote #{vendor.id}")
    db.add(po)
    db.flush()
    quantities = {x["part_id"]: x["quantity"] for x in req.lines}
    for line in vendor.lines:
        db.add(PurchaseOrderLine(tenant_id=tenant(db, user), purchase_order_id=po.id, part_id=line["part_id"], ordered_quantity=quantities[line["part_id"]], unit_cost=Decimal(line["unit_cost"])))
    req.purchase_order_id, req.status = po.id, "Pending Approval"
    return save(db, user, req, "create_po", {"purchase_order_id": po.id, "vendor_quote_id": vendor.id, "total": str(vendor.total)})


@router.post("/requisitions/{record_id}/decision")
def requisition_decision(record_id: int, payload: s.Decision, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    req = get(db, user, m.Requisition, record_id, True)
    if not req.purchase_order_id:
        fail("Requisition is not awaiting PO approval", 409)
    po = reference(db, user, PurchaseOrder, req.purchase_order_id)
    step = erp_approvals.authorize(db, user, "requisitions", req)
    old = req.status
    erp_approvals.record(db, user, "requisitions", req, step, payload)
    if req.status == "Approved":
        po.status, po.approved_by_user_id, po.approved_at = PurchaseOrderStatus.APPROVED, user.id, now()
    elif req.status == "Rejected":
        po.status = PurchaseOrderStatus.CANCELED
    return save(db, user, req, "decision", {"old": old, "new": req.status, "step": step.step, "role": step.role, "reason": payload.reason})


def report_roles(name):
    return erp_reports.CATALOGUE[name][1]


def report_data(db, user, name, region=None, report_date=None, date_from=None, date_to=None):
    if name not in REPORTS:
        fail("Unknown report", 404)
    permit_role(user, report_roles(name))
    if region:
        region_check(user, region, db)
    if date_from and date_to and date_to < date_from:
        fail("The end date must be on or after the start date")
    return erp_reports.build(db, user, name, region, report_date, date_from, date_to)


def company(db, user):
    return db.get(m.ErpSettings, tenant(db, user))


def pdf_response(content, filename, inline=False):
    return Response(content, media_type="application/pdf", headers={"Content-Disposition": f'{"inline" if inline else "attachment"}; filename="{filename}.pdf"'})


@router.get("/reports/{name}")
def report(name: str, region: str | None = None, report_date: date | None = None, date_from: date | None = None, date_to: date | None = None,
           format: str = Query("json", pattern="^(json|csv|pdf)$"), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = report_data(db, user, name, region, report_date, date_from, date_to)
    log_audit(db, user, "report_export" if format != "json" else "report_view", "erp_report", detail={"name": name, "region": region,
        "date": str(report_date or ""), "from": str(date_from or ""), "to": str(date_to or ""), "format": format, "rows": len(rows)})
    db.commit()
    title, _, dates = erp_reports.CATALOGUE[name]
    columns = erp_reports.columns(rows)
    if format == "json":
        return {"title": title, "currency": "KES", "dates": dates, "rows": rows, "columns": columns, "totals": erp_reports.totals(rows)}
    if format == "pdf":
        filters = [f"Region: {region or 'All'}"]
        if dates == "day":
            filters.append(f"As at {report_date or business_day()}")
        if dates == "range" and (date_from or date_to):
            filters.append(f"From {date_from or 'the first record'} to {date_to or business_day()}")
        stamp = datetime.now(ZoneInfo("Africa/Nairobi")).strftime("%d %b %Y %H:%M")
        return pdf_response(erp_documents.report(company(db, user), title, rows, filters, stamp), name)
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=[c["key"] for c in columns], extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: safe_cell(v) for k, v in row.items()})
    return Response("\ufeff" + buffer.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})


def safe_cell(value):
    """Text that a spreadsheet would run as a formula is quoted. Negative amounts are not formulas."""
    if not isinstance(value, str) or not value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return value
    try:
        Decimal(value)
        return value
    except ArithmeticError:
        return "'" + value


PRINTABLE = {"quotations", "invoices", "receipts", "credit-notes", "gate-passes", "permits", "closures"}


@router.get("/print/{kind}/{record_id}")
def print_record(kind: str, record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if kind not in PRINTABLE:
        fail("Unsupported print document", 404)
    model, roles = READERS[kind]
    permit_role(user, roles)
    row = get(db, user, model, record_id)
    config, number = company(db, user), document_no(row)
    def name(table, key):
        return labels_for(db, {table: {key}})[table].get(key) if key else None
    if kind == "quotations":
        content = erp_documents.quotation(config, row, number, name("customers", row.customer_id), name("users", row.created_by))
    elif kind == "invoices":
        collected, credited, _, balance = invoice_positions(db, [row])[row.id]
        content = erp_documents.invoice(config, row, number, name("customers", row.customer_id), name("erp_projects", row.project_id),
                                        name("erp_milestones", row.milestone_id), collected, credited, balance)
    elif kind in {"receipts", "credit-notes"}:
        invoice = reference(db, user, m.Invoice, row.invoice_id)
        customer = name("customers", invoice.customer_id)
        content = erp_documents.receipt(config, row, number, customer, document_no(invoice), invoice_balance(db, invoice)) if kind == "receipts" \
            else erp_documents.credit_note(config, row, number, customer, document_no(invoice))
    elif kind == "gate-passes":
        permit = reference(db, user, m.Permit, row.permit_id)
        load = gate_load(db, user, row)
        exceptions = [[x.category, x.description, x.status] for x in db.scalars(select(GateException).where(GateException.gate_pass_id == row.id))]
        content = erp_documents.gate_pass(config, row, number, document_no(permit), name("erp_projects", permit.project_id), name("users", permit.technician_id),
            [[x["part"], x["quantity"]] for x in load["items"]], [x["serial_number"] for x in load["serials"] if x["scanned"]], exceptions, name("users", row.created_by))
    elif kind == "permits":
        project = reference(db, user, m.Project, row.project_id)
        contract = reference(db, user, m.Contract, project.contract_id)
        photo = reference(db, user, m.Document, row.photo_id)
        content = erp_documents.permit_to_work(config, row, number, project.title, contract.title, contract.site, name("users", row.technician_id),
                                               name("users", row.approved_by), erp_storage.load(db, photo.storage_key))
    else:
        content = erp_documents.completion_report(config, row, number, name("users", row.signed_by))
    log_audit(db, user, "print", row.__tablename__, row.id)
    db.commit()
    return pdf_response(content, number, inline=True)


@router.get("/dashboard")
def dashboard(workspace: str, region: str | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from app.erp_workspaces import department_dashboard
    return department_dashboard(db, user, workspace, region)


SUPPORT_TARGETS = {"technician", "lead_technician", "staff", "rider", "driver", "contracts", "regional_manager", "projects"}


def support_target(db, user, record_id):
    permit_role(user, {"admin", "user_support"})
    target = reference(db, user, User, record_id)
    if target.role not in SUPPORT_TARGETS or target.id == user.id or not target.is_active:
        fail("Helpdesk cannot change this account", 403)
    if user.role != "admin" and target.region not in regions_for_support(db, user):
        fail("Cross-region support action denied", 403)
    return target


def regions_for_support(db, user):
    """Support staff serve their own region plus any they have been granted."""
    granted = db.scalars(select(am.UserRegionAccess.region).where(am.UserRegionAccess.user_id == user.id, am.UserRegionAccess.tenant_id == tenant(db, user)))
    return sorted(set(granted) | ({user.region} if user.region in s.REGIONS else set()))


@router.get("/support/users")
def support_users(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from app.models import LoginFailure
    permit_role(user, {"admin", "user_support"})
    stmt = select(User).where(User.tenant_id == tenant(db, user), User.role.in_(SUPPORT_TARGETS))
    if user.role != "admin":
        regions = regions_for_support(db, user)
        if not regions:
            fail("Support account requires an assigned region", 403)
        stmt = stmt.where(User.region.in_(regions))
    people = list(db.scalars(stmt.order_by(User.full_name)))
    locked = {x.email: x for x in db.scalars(select(LoginFailure).where(LoginFailure.email.in_([x.email for x in people])))}
    def is_locked(person):
        until = locked[person.email].locked_until if person.email in locked else None
        return bool(until and utc(until) > now())
    return [{"id": x.id, "name": x.full_name or x.email, "role": x.role, "region": x.region, "active": x.is_active,
             "locked": is_locked(x), "must_change_password": bool(x.must_change_password)} for x in people]


@router.post("/support/users/{record_id}/unlock")
def support_unlock(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from app.models import LoginFailure
    target = support_target(db, user, record_id)
    failure = db.scalar(select(LoginFailure).where(LoginFailure.email == target.email))
    if failure:
        failure.failures, failure.locked_until = 0, None
    log_audit(db, user, "support_unlock", "user", target.id, {"region": target.region})
    db.commit()
    return {"unlocked": True}


@router.post("/support/users/{record_id}/reset")
def support_reset(record_id: int, payload: s.SupportResetInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from app.models import LoginFailure
    from app.security import get_password_hash
    target = support_target(db, user, record_id)
    try:
        target.password_hash = get_password_hash(payload.new_password)
    except ValueError as exc:
        fail(str(exc))
    target.must_change_password = True
    revocation = db.get(am.SessionRevocation, target.id)
    if revocation is None:
        revocation = am.SessionRevocation(user_id=target.id, tenant_id=tenant(db, user), invalid_before=now())
        db.add(revocation)
    else:
        revocation.invalid_before = now()
    failure = db.scalar(select(LoginFailure).where(LoginFailure.email == target.email))
    if failure:
        failure.failures, failure.locked_until = 0, None
    log_audit(db, user, "support_password_reset", "user", target.id, {"region": target.region, "must_change_password": True})
    db.commit()
    return {"reset": True, "must_change_password": True}
