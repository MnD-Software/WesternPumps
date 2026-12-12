"""Paged tables, record workspaces, field checks, the gate, approval rules and oversight."""
from datetime import timedelta
from decimal import Decimal
import json
import os
from pathlib import Path

from fastapi import APIRouter, Depends, Query
from sqlalchemy import String, Text, func, inspect, or_, select, text
from sqlalchemy.orm import Session

from app import erp_advanced_models as a, erp_alerts, erp_approvals, erp_documents, erp_models as m, erp_operations_models as o, erp_reports as r, erp_schemas as s, erp_storage
from app.audit import log_audit
from app.db import get_db
from app.deps import get_current_user
from app.erp_labels import BY_PREFIX, SOURCES, document_no, foreign_keys, labels_for
from app.erp_schema import audit_trail_protected
from app.models import Customer, GoodsReceipt, GoodsReceiptLine, ItemInstance, Location, Part, PurchaseOrder, PurchaseOrderLine, ReservationStatus, StockRequest, StockRequestStatus, StockReservation, Supplier, User
from app.routers import erp as e
from app.routers.erp_advanced import OPERATIONS, audit_events

router = APIRouter(prefix="/api/erp", tags=["ERP operations"])
YARD = {"admin", "store_manager", "yard", "hsseq"}
BUYING = {"admin", "finance", "procurement", "store_manager", "manager", "managing_director"}
CUSTOMER_READERS = e.SALES | e.FINANCE | {"managing_director"}
e.READERS.update({
    "site-surveys": (o.SiteSurvey, e.SALES | {"projects"}),
    "checklist": (o.ChecklistItem, OPERATIONS | {"hsseq"}),
    "gate-exceptions": (o.GateException, YARD),
})
# The Managing Director reads every operational record the dashboard counts.
for _kind in ("dispatches", "spares-policies", "incidents"):
    e.READERS[_kind] = (e.READERS[_kind][0], e.READERS[_kind][1] | {"managing_director"})


# Tables and pickers ---------------------------------------------------------

def status_filters(kind):
    """Status choices for a module. Some are worked out from dates or linked records."""
    today, moment = e.business_day(), e.now()
    if kind == "invoices":
        paid = select(func.coalesce(func.sum(m.Receipt.amount), 0)).where(m.Receipt.invoice_id == m.Invoice.id).scalar_subquery()
        credited = select(func.coalesce(func.sum(m.CreditNote.amount), 0)).where(m.CreditNote.invoice_id == m.Invoice.id).scalar_subquery()
        # Half a cent absorbs SQLite's floating-point sums.
        owing = m.Invoice.total - paid - credited > Decimal("0.005")
        return {"Overdue": owing & (m.Invoice.due_on < today), "Unpaid": owing, "Paid": ~owing}
    if kind == "milestones":
        billed = m.Milestone.id.in_(select(m.Invoice.milestone_id))
        return {"Planned": m.Milestone.completed.is_(False), "Ready to invoice": m.Milestone.completed.is_(True) & ~billed, "Invoiced": billed}
    if kind == "certifications":
        soon = today + timedelta(days=30)
        return {"Expired": m.Certification.expires_on < today, "Expiring": m.Certification.expires_on.between(today, soon), "Valid": m.Certification.expires_on > soon}
    if kind == "employees":
        return {"Active": m.Employee.active.is_(True), "Inactive": m.Employee.active.is_(False)}
    if kind == "gate-passes":
        return {"Awaiting release": m.GatePass.released_at.is_(None) & m.GatePass.canceled_at.is_(None), "Released": m.GatePass.released_at.is_not(None), "Canceled": m.GatePass.canceled_at.is_not(None)}
    if kind == "assets":
        return {"Under warranty": m.InstalledAsset.warranty_until >= today, "Warranty expired": m.InstalledAsset.warranty_until < today}
    if kind == "permits":
        expired = (m.Permit.status == "Approved") & (m.Permit.valid_until < moment)
        return {"Pending Approval": m.Permit.status == "Pending Approval", "Approved": (m.Permit.status == "Approved") & (m.Permit.valid_until >= moment), "Expired": expired, "Rejected": m.Permit.status == "Rejected"}
    if kind == "service-plans":
        return {"Active": a.ServicePlan.active.is_(True), "Ended": a.ServicePlan.active.is_(False)}
    return None


def status_column(model):
    return next((getattr(model, name) for name in ("status", "stage", "result") if hasattr(model, name)), None)


def text_match(db, user, model, words):
    """Match a record by its own text or by the name of a record it points at."""
    like = f"%{words}%"
    tid = e.tenant(db, user)
    matches = [getattr(model, x.key).ilike(like) for x in inspect(model).column_attrs
               if isinstance(x.columns[0].type, (String, Text)) and x.key not in {"storage_key", "sha256", "mime_type"}]
    named = {"customers": (Customer, [Customer.name]), "parts": (Part, [Part.sku, Part.name]), "suppliers": (Supplier, [Supplier.name]),
             "users": (User, [User.full_name]), "erp_projects": (m.Project, [m.Project.title]), "erp_contracts": (m.Contract, [m.Contract.title]),
             "erp_employees": (m.Employee, [m.Employee.name]), "erp_installed_assets": (m.InstalledAsset, [m.InstalledAsset.serial_number]), "erp_leads": (m.Lead, [m.Lead.title])}
    for field, table in foreign_keys(model).items():
        if table in named and field not in {"created_by", "approved_by"}:
            target, columns = named[table]
            matches.append(getattr(model, field).in_(select(target.id).where(target.tenant_id == tid, or_(*(x.ilike(like) for x in columns)))))
    if hasattr(model, "contract_id"):
        matches.append(model.contract_id.in_(select(m.Contract.id).join(Customer, Customer.id == m.Contract.customer_id).where(m.Contract.tenant_id == tid, Customer.name.ilike(like))))
    if hasattr(model, "project_id"):
        matches.append(model.project_id.in_(select(m.Project.id).join(m.Contract, m.Contract.id == m.Project.contract_id).join(Customer, Customer.id == m.Contract.customer_id)
                                            .where(m.Project.tenant_id == tid, Customer.name.ilike(like))))
    parts = words.upper().replace(" ", "-").split("-")
    if parts[-1].isdigit():
        prefix = next((x for x in parts if x in BY_PREFIX), None)
        if prefix is None and len(parts) == 1 or prefix and BY_PREFIX[prefix] == model.__tablename__:
            matches.append(model.id == int(parts[-1]))
    return or_(*matches)


def scoped(db, user, kind, region=None):
    if kind not in e.READERS:
        e.fail("Unknown module", 404)
    model, roles = e.READERS[kind]
    e.permit_role(user, roles)
    stmt = e.query(db, user, model)
    if region:
        e.region_check(user, region, db)
        stmt = stmt.where(model.region == region)
    return model, stmt


@router.get("/table/{kind}")
def table(kind: str, region: str | None = None, q: str = Query("", max_length=100), status: str = Query("", max_length=60), page: int = Query(1, ge=1),
          page_size: int = Query(25, ge=1, le=100), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    model, stmt = scoped(db, user, kind, region)
    computed, column = status_filters(kind), status_column(model)
    if computed:
        statuses = list(computed)
    elif column is not None:
        statuses = sorted(x for x in db.scalars(stmt.with_only_columns(column).distinct()) if x)
    else:
        statuses = []
    if status:
        if computed and status in computed:
            stmt = stmt.where(computed[status])
        elif column is not None and not computed:
            stmt = stmt.where(column == status)
        else:
            e.fail("Unknown status filter")
    if q.strip():
        stmt = stmt.where(text_match(db, user, model, q.strip()))
    total = db.scalar(select(func.count()).select_from(stmt.with_only_columns(model.id).subquery()))
    rows = list(db.scalars(stmt.order_by(model.id.desc()).offset((page - 1) * page_size).limit(page_size)))
    return {"total": total, "page": page, "page_size": page_size, "statuses": statuses, "rows": e.present(db, user, model, rows)}


@router.get("/record/{kind}/{record_id}")
def record(kind: str, record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    model, stmt = scoped(db, user, kind)
    row = db.scalar(stmt.where(model.id == record_id))
    if row is None:
        e.fail("Record not found or outside your scope", 404)
    pending = kind in {*erp_approvals.MONETARY, *erp_approvals.SINGLE} and row.status in erp_approvals.PENDING
    return {**e.present(db, user, model, [row])[0], "can_decide": pending and erp_approvals.can_decide(db, user, kind, row),
            "waiting_for": erp_approvals.required_role(db, kind, row) if pending else None, "can_attach": user.role in e.attachment_roles(kind)}


PICKERS = {
    "customers": (Customer, [Customer.name], e.SALES | e.FINANCE),
    "parts": (Part, [Part.sku, Part.name], e.SALES | OPERATIONS | e.FINANCE | {"store_manager", "procurement"}),
    "suppliers": (Supplier, [Supplier.name], {"admin", "procurement", "finance", "store_manager"}),
    "users": (User, [User.full_name, User.email], e.HR | OPERATIONS | e.SALES | e.FINANCE | {"hsseq", "store_manager", "procurement", "yard"}),
}


@router.get("/options/{kind}")
def options(kind: str, q: str = Query("", max_length=100), region: str | None = None, role: str | None = None, status: str | None = None, project_id: int | None = None,
            contract_id: int | None = None, customer_id: int | None = None, requisition_id: int | None = None, scope: str | None = None, selected: int | None = None,
            db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Choices for a form field, so nobody has to know or type a record number."""
    words = q.strip()
    if kind == "locations":
        e.permit_role(user, {"admin", "store_manager"})
        rows = db.scalars(select(Location).where(Location.is_active.is_(True), Location.name.ilike(f"%{words}%")).order_by(Location.name).limit(100))
        return [{"id": x.id, "label": x.name} for x in rows]
    if kind in PICKERS:
        model, columns, roles = PICKERS[kind]
        e.permit_role(user, roles)
        stmt = select(model).where(model.tenant_id == e.tenant(db, user))
        if hasattr(model, "is_active"):
            stmt = stmt.where(model.is_active.is_(True))
        if words:
            stmt = stmt.where(or_(*(x.ilike(f"%{words}%") for x in columns)))
        if kind == "users":
            if role == "technician":
                stmt = stmt.where(User.role.in_(["technician", "lead_technician", "staff"]))
            if user.role in {"technician", "lead_technician"}:
                stmt = stmt.where(User.id == user.id)
            elif user.role not in e.CENTRAL or region:
                areas = [region] if region else e.regions_for(db, user)
                granted = select(a.UserRegionAccess.user_id).where(a.UserRegionAccess.tenant_id == e.tenant(db, user), a.UserRegionAccess.region.in_(areas))
                stmt = stmt.where(or_(User.region.in_(areas), User.id.in_(granted), User.role.in_(e.CENTRAL if role != "technician" else [])))
        rows = list(db.scalars(stmt.order_by(columns[0]).limit(50)))
        if selected and all(x.id != selected for x in rows):
            rows += [x for x in [db.scalar(select(model).where(model.id == selected, model.tenant_id == e.tenant(db, user)))] if x]
        names = SOURCES[kind][1](db, rows)
        result = [{"id": x.id, "label": names[x.id]} for x in rows]
        if kind == "parts":
            for item, x in zip(result, rows):
                available = int(x.quantity_on_hand or 0) - int(x.allocated_quantity or 0)
                item.update(available=available, detail=f"{available} available")
                if user.role not in {"technician", "lead_technician"}:
                    item["unit_cost"] = x.unit_price
        if kind == "users":
            for item, x in zip(result, rows):
                item["detail"] = " · ".join(v for v in [x.role.replace("_", " "), x.region] if v)
        return result
    if kind == "hr-requests" and scope == "unpaid-perdiem" and user.role in e.FINANCE:
        # Finance pays approved per diem without seeing anyone's leave or other HR requests.
        model, stmt = m.HrRequest, e.query(db, user, m.HrRequest).where(m.HrRequest.status == "Approved")
        if region:
            stmt = stmt.where(m.HrRequest.region == region)
    else:
        model, stmt = scoped(db, user, kind, region)
    for field, value in (("project_id", project_id), ("contract_id", contract_id), ("customer_id", customer_id), ("requisition_id", requisition_id)):
        if value is not None and hasattr(model, field):
            stmt = stmt.where(getattr(model, field) == value)
    if kind == "cost-centres" and scope == "department":
        stmt = stmt.where(m.CostCentre.project_id.is_(None))
    if kind == "hr-requests" and scope == "unpaid-perdiem":
        stmt = stmt.where(m.HrRequest.kind == "Per Diem", m.HrRequest.id.not_in(select(a.PerDiemDisbursement.hr_request_id)))
    if status:
        computed, column = status_filters(kind), status_column(model)
        wanted = [x.strip() for x in status.split(",")]
        stmt = stmt.where(or_(*(computed[x] for x in wanted if x in computed)) if computed else column.in_(wanted))
    if words:
        stmt = stmt.where(text_match(db, user, model, words))
    rows = list(db.scalars(stmt.order_by(model.id.desc()).limit(50)))
    if selected and all(x.id != selected for x in rows):
        rows += [x for x in [db.scalar(e.query(db, user, model).where(model.id == selected))] if x]
    result = []
    for data in e.present(db, user, model, rows):
        title = data.get("title") or data.get("name") or data.get("reference") or data.get("serial_number") or data.get("filename")
        about = [data["labels"].get(x) for x in ("customer_id", "project_id", "policy_id", "employee_id", "technician_id", "part_id", "invoice_id")]
        label = " · ".join(str(x) for x in [title, *about] if x) or data["document_no"]
        result.append({"id": data["id"], "label": label, "detail": f"{data['document_no']} · {data['region']}", "region": data["region"],
                       **{k: data[k] for k in ("customer_id", "contract_id", "project_id", "part_id", "outstanding", "amount", "status") if k in data}})
    return result


# Notifications --------------------------------------------------------------

@router.get("/notifications")
def notifications(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    alerts = erp_alerts.with_read_state(db, user, erp_alerts.collect(db, user))
    return {"items": alerts[:100], "unread": sum(not x["read"] for x in alerts), "total": len(alerts)}


@router.post("/notifications/read")
def read_notifications(payload: s.ReadInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if any(len(x) > 120 for x in payload.keys):
        e.fail("Unknown notification")
    erp_alerts.mark_read(db, user, e.tenant(db, user), payload.keys)
    return {"read": len(payload.keys)}


@router.get("/my/tasks")
def my_tasks(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from app.erp_workspaces import workspace_of
    rows = list(db.scalars(select(a.RecordAssignment).where(a.RecordAssignment.tenant_id == e.tenant(db, user), a.RecordAssignment.assigned_to == user.id)
                           .order_by(a.RecordAssignment.status.desc(), a.RecordAssignment.due_on).limit(100)))
    return [{**x, "workspace": workspace_of(user, x["entity_type"])} for x in e.present(db, user, a.RecordAssignment, rows)]


# Self service ---------------------------------------------------------------

def own_profile(db, user):
    return db.scalar(select(m.Employee).where(m.Employee.tenant_id == e.tenant(db, user), m.Employee.user_id == user.id))


@router.get("/my/hr")
def my_hr(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """The signed-in person's own HR record, and nobody else's."""
    employee = own_profile(db, user)
    if employee is None:
        return {"profile": None, "requests": [], "certifications": []}
    requests = db.scalars(select(m.HrRequest).where(m.HrRequest.employee_id == employee.id).order_by(m.HrRequest.id.desc()).limit(50))
    certificates = db.scalars(select(m.Certification).where(m.Certification.employee_id == employee.id).order_by(m.Certification.expires_on))
    return {"profile": {"name": employee.name, "job_title": employee.job_title, "region": employee.region, "leave_balance": employee.leave_balance, "active": employee.active},
            "requests": e.present(db, user, m.HrRequest, list(requests)), "certifications": e.present(db, user, m.Certification, list(certificates))}


@router.post("/my/leave-requests", status_code=201)
def my_leave(payload: s.LeaveRequestInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    employee = own_profile(db, user)
    if employee is None or not employee.active:
        e.fail("HR has not set up your employee profile yet", 409)
    return e.save(db, user, m.HrRequest(tenant_id=employee.tenant_id, region=employee.region, created_by=user.id, employee_id=employee.id, kind="Leave",
                                        amount=payload.days, starts_on=payload.starts_on, ends_on=payload.ends_on, reason=payload.reason))


# CRM ------------------------------------------------------------------------

@router.post("/site-surveys", status_code=201)
def site_survey(payload: s.SurveyInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, e.SALES | {"projects"})
    lead = e.reference(db, user, m.Lead, payload.lead_id)
    if payload.surveyed_on > e.business_day():
        e.fail("The survey date cannot be in the future")
    if payload.site_id and e.reference(db, user, a.CustomerSite, payload.site_id).customer_id != lead.customer_id:
        e.fail("The surveyed site must belong to the opportunity's customer")
    if lead.stage in {"Lead", "Qualified"}:
        lead.stage = "Surveyed"
    return e.save(db, user, o.SiteSurvey(**e.scope(db, user, lead.region), **payload.model_dump()))


@router.post("/contracts/{record_id}/reserve-bom")
def reserve_contract_bom(record_id: int, payload: s.BomShortage, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Reserve everything the signed quotation lists, and raise a requisition for the shortfall."""
    e.permit_role(user, e.SALES | {"store_manager", "projects"})
    contract = e.get(db, user, m.Contract, record_id, True)
    if contract.status != "Active":
        e.fail("Only active contracts can reserve stock", 409)
    quote = e.reference(db, user, m.Quotation, contract.quotation_id)
    wanted = {}
    for line in quote.lines:
        if line.get("part_id"):
            wanted[line["part_id"]] = wanted.get(line["part_id"], 0) + line["quantity"]
    for row in db.scalars(select(a.ContractBom).where(a.ContractBom.contract_id == contract.id, a.ContractBom.status != "Released")):
        kept = row.consumed_quantity if row.status == "Part issued" else row.quantity
        wanted[row.part_id] = wanted.get(row.part_id, 0) - kept
    wanted = {key: quantity for key, quantity in wanted.items() if quantity > 0}
    if not wanted:
        e.fail("Every quoted item is already reserved", 409)
    reserved, short = [], []
    for part_id in sorted(wanted):
        part = db.scalar(select(Part).where(Part.id == part_id, Part.tenant_id == e.tenant(db, user)).with_for_update())
        available = max(0, part.quantity_on_hand - part.allocated_quantity) if part.is_active else 0
        take = min(wanted[part_id], available)
        if take:
            reservation = StockReservation(tenant_id=part.tenant_id, part_id=part.id, quantity=take, status=ReservationStatus.ACTIVE, notes=f"ERP contract #{contract.id}")
            db.add(reservation)
            db.flush()
            part.allocated_quantity += take
            db.add(a.ContractBom(**e.scope(db, user, contract.region), contract_id=contract.id, part_id=part.id, quantity=take, reservation_id=reservation.id))
            reserved.append({"part_id": part.id, "quantity": take})
        if take < wanted[part_id]:
            short.append({"part_id": part.id, "quantity": wanted[part_id] - take})
    requisition = None
    open_request = db.scalar(select(m.Requisition.id).where(m.Requisition.tenant_id == contract.tenant_id, m.Requisition.title == f"Shortfall for contract {document_no(contract)}",
                                                            m.Requisition.status.in_(["RFQ", *erp_approvals.PENDING])))
    if short and not open_request:
        requisition = m.Requisition(**e.scope(db, user, contract.region), title=f"Shortfall for contract {document_no(contract)}", lines=short)
        db.add(requisition)
        db.flush()
        log_audit(db, user, "create", "erp_requisitions", requisition.id, {"contract_id": contract.id, "lines": short})
    log_audit(db, user, "reserve_bom", "erp_contracts", contract.id, {"reserved": reserved, "short": short})
    db.commit()
    names = labels_for(db, {"parts": {x["part_id"] for x in reserved + short}})["parts"]
    return {"reserved": [{**x, "part": names.get(x["part_id"])} for x in reserved], "short": [{**x, "part": names.get(x["part_id"])} for x in short],
            "requisition_id": requisition.id if requisition else open_request}


# Record workspaces ----------------------------------------------------------

def sections(db, user, wanted, region=None):
    """Related records this user may read, keyed by module."""
    result = {}
    for kind, where in wanted.items():
        model, roles = e.READERS[kind]
        if user.role in roles:
            stmt = e.query(db, user, model).where(where(model))
            if region:
                stmt = stmt.where(model.region == region)
            result[kind] = e.present(db, user, model, list(db.scalars(stmt.order_by(model.id.desc()).limit(200))))
    return result


@router.get("/customers/{record_id}/workspace")
def customer_workspace(record_id: int, region: str | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Everything held about one customer, within the reader's role and regions."""
    e.permit_role(user, CUSTOMER_READERS)
    customer = e.reference(db, user, Customer, record_id)
    if region:
        e.region_check(user, region, db)
    contracts = select(m.Contract.id).where(m.Contract.customer_id == customer.id)
    projects = select(m.Project.id).where(m.Project.contract_id.in_(contracts))
    assets = select(m.InstalledAsset.id).where(m.InstalledAsset.project_id.in_(projects))
    related = sections(db, user, {**dict.fromkeys(["accounts", "contacts", "customer-sites", "leads", "quotations", "contracts", "invoices"], lambda model: model.customer_id == customer.id),
                                  "projects": lambda model: model.contract_id.in_(contracts),
                                  **dict.fromkeys(["assets", "permits", "incidents"], lambda model: model.project_id.in_(projects)),
                                  "service-tickets": lambda model: model.asset_id.in_(assets)}, region)
    if user.role not in e.CENTRAL and not any(related.values()):
        e.fail("No customer records in your assigned regions", 404)
    account = db.scalar(select(o.KeyAccount).where(o.KeyAccount.tenant_id == e.tenant(db, user), o.KeyAccount.customer_id == customer.id))
    events = audit_events(db, user, {"customers": [customer.id], "customer": [customer.id], **{e.READERS[kind][0].__tablename__: [x["id"] for x in rows] for kind, rows in related.items()}})
    return {"customer": {"id": customer.id, **{x: getattr(customer, x) for x in ("name", "contact_name", "phone", "email", "address")},
                         "key_account_id": account.id if account else None}, "records": related, "events": events}


@router.get("/projects/{record_id}/workspace")
def project_workspace(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, e.READERS["projects"][1])
    project = e.get(db, user, m.Project, record_id)
    by_project = lambda model: model.project_id == project.id
    assets = select(m.InstalledAsset.id).where(m.InstalledAsset.project_id == project.id)
    related = sections(db, user, {**dict.fromkeys(["attendance", "permits", "checklist", "commissioning", "milestones", "invoices", "expenses", "requisitions",
                                                   "incidents", "assets", "perdiem-payments", "closures", "cost-centres"], by_project),
                                  "contract-bom": lambda model: model.contract_id == project.contract_id,
                                  "service-tickets": lambda model: model.asset_id.in_(assets)})
    contract = e.reference(db, user, m.Contract, project.contract_id)
    names = labels_for(db, {"customers": {contract.customer_id}})["customers"]
    closed = db.scalar(select(m.FinancialClosure.id).where(m.FinancialClosure.project_id == project.id))
    financial = user.role in r.CATALOGUE["project-profitability"][1]
    stock = []
    if user.role not in {"technician", "lead_technician"}:
        issued = {}
        for x in db.scalars(select(m.ProjectStockCost).where(m.ProjectStockCost.project_id == project.id)):
            from app.models import StockTransaction
            part_id = db.scalar(select(StockTransaction.part_id).where(StockTransaction.id == x.transaction_id))
            issued[part_id] = issued.get(part_id, 0) + x.quantity
        parts = labels_for(db, {"parts": set(issued)})["parts"]
        stock = [{"part_id": key, "part": parts.get(key), "quantity": quantity} for key, quantity in issued.items() if quantity]
    today = [x for x in related.get("attendance", []) if x["attended_on"] == e.business_day() and x["status"] == "Attended"]
    cleared = {x["technician_id"] for x in related.get("permits", []) if x["status"] == "Approved"}
    gates = [
        {"label": "Technicians attending today", "done": bool(today) or project.status != "Not Attended"},
        {"label": "Approved permit for each technician", "done": project.status != "Not Attended" or bool(today) and all(x["technician_id"] in cleared for x in today)},
        {"label": "Field checklist passed", "done": all(x["status"] in {"Passed", "Not Applicable"} for x in related.get("checklist", []))},
        {"label": "Commissioning tests passed", "done": all(x["result"] == "Passed" for x in related.get("commissioning", []))},
        {"label": "Customer sign-off", "done": bool(project.client_signoff)},
        {"label": "Milestones invoiced", "done": all(x["status"] == "Invoiced" for x in related["milestones"]) if "milestones" in related else None},
        {"label": "HR financial sign-off", "done": bool(closed)}]
    return {"project": {**e.present(db, user, m.Project, [project])[0], "customer": names.get(contract.customer_id), "customer_id": contract.customer_id, "site": contract.site},
            "gates": [x for x in gates if x["done"] is not None], "records": related, "stock": stock, "closed": bool(closed),
            "financials": e.project_financials(db, user, project) if financial else None}


@router.get("/contracts/{record_id}/workspace")
def contract_workspace(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, e.READERS["contracts"][1])
    contract = e.get(db, user, m.Contract, record_id)
    projects = select(m.Project.id).where(m.Project.contract_id == contract.id)
    by_contract, by_project = (lambda model: model.contract_id == contract.id), (lambda model: model.project_id.in_(projects))
    related = sections(db, user, {**dict.fromkeys(["contract-terms", "amendments", "contract-bom", "projects"], by_contract),
                                  **dict.fromkeys(["milestones", "invoices", "permits", "assets", "incidents"], by_project),
                                  "quotations": lambda model: model.id == contract.quotation_id,
                                  "customer-sites": lambda model: model.customer_id == contract.customer_id})
    utilization = None
    if user.role in r.CATALOGUE["contract-utilization"][1]:
        utilization = next((x for x in r.build(db, user, "contract-utilization", contract.region) if x["contract"] == document_no(contract)), None)
    return {"contract": e.present(db, user, m.Contract, [contract])[0], "records": related, "utilization": utilization}


# Field checklist ------------------------------------------------------------

@router.post("/checklist", status_code=201)
def checklist(payload: s.ChecklistInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, {"admin", "manager", "projects"})
    project = e.get(db, user, m.Project, payload.project_id, True)
    if project.status == "Completed":
        e.fail("Completed project checks are locked", 409)
    unique = {}
    for title in payload.titles:
        if title.strip():
            unique.setdefault(title.strip().lower(), title.strip())
    titles = list(unique.values())
    if not titles or any(len(x) > 255 for x in titles):
        e.fail("Each check needs a title of up to 255 characters")
    existing = {x.lower() for x in db.scalars(select(o.ChecklistItem.title).where(o.ChecklistItem.project_id == project.id))}
    rows = [o.ChecklistItem(**e.scope(db, user, project.region), project_id=project.id, title=x) for x in titles if x.lower() not in existing]
    if not rows:
        e.fail("These checks are already on the project", 409)
    db.add_all(rows)
    db.flush()
    log_audit(db, user, "checklist", "erp_projects", project.id, {"added": [x.title for x in rows]})
    db.commit()
    return e.present(db, user, o.ChecklistItem, rows)


@router.post("/checklist/{record_id}/result")
def checklist_result(record_id: int, payload: s.ChecklistResult, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, OPERATIONS)
    row = e.get(db, user, o.ChecklistItem, record_id, True)
    project = e.get(db, user, m.Project, row.project_id, True)
    if project.status != "In Progress":
        e.fail("Checks are recorded while the project is in progress", 409)
    old = row.status
    row.status, row.notes, row.checked_by, row.checked_at = payload.status, payload.notes, user.id, e.now()
    return e.save(db, user, row, "check", {"old": old, "new": row.status, "notes": payload.notes})


# Gate -----------------------------------------------------------------------

@router.get("/gate-options")
def gate_options(permit_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Loads that this permit may take out of Juja."""
    e.permit_role(user, {"admin", "yard", "store_manager"})
    permit = e.get(db, user, m.Permit, permit_id)
    project = e.get(db, user, m.Project, permit.project_id)
    taken = select(m.GatePass.dispatch_id).where(m.GatePass.dispatch_id.is_not(None))
    waiting = list(db.scalars(e.query(db, user, m.SparesDispatch).where(m.SparesDispatch.region == permit.region, m.SparesDispatch.status == "Pending Clearance", ~m.SparesDispatch.id.in_(taken))))
    used = select(m.GatePass.stock_request_id).where(m.GatePass.stock_request_id.is_not(None))
    issued = list(db.scalars(select(StockRequest).where(StockRequest.job_id == project.job_id, StockRequest.status == StockRequestStatus.ISSUED, ~StockRequest.id.in_(used))))
    return {"dispatches": [{"id": x["id"], "label": f"{x['quantity']} × {x['labels'].get('policy_id', 'regional spares')}", "detail": x["document_no"]} for x in e.present(db, user, m.SparesDispatch, waiting)],
            "stock_requests": [{"id": x.id, "label": f"Stock request #{x.id}", "detail": f"{sum(line.quantity for line in x.lines)} items issued"} for x in issued]}


@router.post("/gate-passes/{record_id}/scan", status_code=201)
def gate_scan(record_id: int, payload: s.ScanInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, {"admin", "yard"})
    row = e.get(db, user, m.GatePass, record_id, True)
    if row.released_at or row.canceled_at:
        e.fail("Gate pass already released or canceled", 409)
    expected = {x["id"] for x in e.gate_load(db, user, row)["serials"]}
    instance = db.scalar(select(ItemInstance).where(ItemInstance.tenant_id == e.tenant(db, user), or_(ItemInstance.serial_number == payload.scan_value, ItemInstance.barcode_value == payload.scan_value)))
    if instance is None or instance.id not in expected:
        e.fail("This serial is not on the load. Keep it at the gate and record an exception.", 409)
    if db.scalar(select(o.GateScan.id).where(o.GateScan.gate_pass_id == row.id, o.GateScan.instance_id == instance.id)):
        e.fail("This serial is already checked", 409)
    return e.save(db, user, o.GateScan(**e.scope(db, user, row.region), gate_pass_id=row.id, instance_id=instance.id, scan_value=payload.scan_value), "gate_scan")


@router.post("/gate-passes/{record_id}/exceptions", status_code=201)
def gate_exception(record_id: int, payload: s.GateExceptionInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, YARD)
    row = e.get(db, user, m.GatePass, record_id, True)
    if row.released_at or row.canceled_at:
        e.fail("Gate pass already released or canceled", 409)
    return e.save(db, user, o.GateException(**e.scope(db, user, row.region), gate_pass_id=row.id, **payload.model_dump()))


@router.post("/gate-exceptions/{record_id}/resolve")
def resolve_exception(record_id: int, payload: s.ReasonInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, {"admin", "hsseq", "store_manager"})
    row = e.get(db, user, o.GateException, record_id, True)
    if row.status != "Open":
        e.fail("Exception is already resolved", 409)
    if row.created_by == user.id and user.role != "admin":
        e.fail("Someone other than the person who raised the exception must resolve it", 403)
    row.status, row.resolution, row.resolved_by = "Resolved", payload.reason, user.id
    return e.save(db, user, row, "resolve", {"old": "Open", "new": "Resolved", "resolution": payload.reason})


# Procurement ----------------------------------------------------------------

@router.get("/requisitions/{record_id}/comparison")
def vendor_comparison(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, e.READERS["vendor-quotes"][1])
    requisition = e.get(db, user, m.Requisition, record_id)
    quotes = e.present(db, user, m.VendorQuote, list(db.scalars(e.query(db, user, m.VendorQuote).where(m.VendorQuote.requisition_id == requisition.id).order_by(m.VendorQuote.total))))
    names = labels_for(db, {"parts": {x["part_id"] for x in requisition.lines}})["parts"]
    lines = []
    for line in requisition.lines:
        prices = {x["id"]: Decimal(str(next(y["unit_cost"] for y in x["lines"] if y["part_id"] == line["part_id"]))) for x in quotes}
        best = min(prices.values()) if prices else None
        lines.append({"part_id": line["part_id"], "part": names.get(line["part_id"]), "quantity": line["quantity"],
                      "prices": {key: {"unit_cost": str(value), "line_total": str(e.money(value * line["quantity"])), "lowest": value == best} for key, value in prices.items()}})
    cheapest, fastest = min((x["total"] for x in quotes), default=None), min((x["delivery_days"] for x in quotes), default=None)
    return {"requisition": e.present(db, user, m.Requisition, [requisition])[0], "lines": lines, "quotes": [
        {"id": x["id"], "supplier": x["labels"].get("supplier_id"), "total": x["total"], "delivery_days": x["delivery_days"], "notes": x["notes"],
         "lowest": x["total"] == cheapest, "fastest": x["delivery_days"] == fastest} for x in quotes]}


def order_lines(db, orders):
    """Ordered, accepted and billed quantities for each purchase order line."""
    ids = [x.id for x in orders]
    lines = list(db.scalars(select(PurchaseOrderLine).where(PurchaseOrderLine.purchase_order_id.in_(ids)).order_by(PurchaseOrderLine.id))) if ids else []
    accepted = r.sums(db, GoodsReceiptLine.purchase_order_line_id, GoodsReceiptLine.accepted_quantity, ids=[x.id for x in lines])
    billed = {}
    for bill in db.scalars(select(m.SupplierBill).where(m.SupplierBill.purchase_order_id.in_(ids))) if ids else []:
        for line in bill.lines:
            billed[line["purchase_order_line_id"]] = billed.get(line["purchase_order_line_id"], 0) + line["quantity"]
    names = labels_for(db, {"parts": {x.part_id for x in lines}})["parts"]
    grouped = {x: [] for x in ids}
    for x in lines:
        got = int(accepted.get(x.id, 0))
        grouped[x.purchase_order_id].append({"id": x.id, "part_id": x.part_id, "part": names.get(x.part_id), "ordered": x.ordered_quantity, "accepted": got,
            "billed": billed.get(x.id, 0), "to_receive": max(0, x.ordered_quantity - x.received_quantity), "to_bill": max(0, min(got, x.ordered_quantity) - billed.get(x.id, 0)), "unit_cost": x.unit_cost})
    return grouped


@router.get("/purchase-orders")
def purchase_orders(q: str = Query("", max_length=100), status: str = "", page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
                    db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, BUYING)
    stmt = select(PurchaseOrder).where(PurchaseOrder.tenant_id == e.tenant(db, user))
    if status:
        if status not in {x.value for x in e.PurchaseOrderStatus}:
            e.fail("Unknown status filter")
        stmt = stmt.where(PurchaseOrder.status == e.PurchaseOrderStatus(status))
    if q.strip():
        digits = "".join(x for x in q if x.isdigit())
        stmt = stmt.where(or_(PurchaseOrder.supplier_id.in_(select(Supplier.id).where(Supplier.name.ilike(f"%{q.strip()}%"))), PurchaseOrder.id == int(digits) if digits and len(digits) < 10 else False))
    total = db.scalar(select(func.count()).select_from(stmt.with_only_columns(PurchaseOrder.id).subquery()))
    orders = list(db.scalars(stmt.order_by(PurchaseOrder.id.desc()).offset((page - 1) * page_size).limit(page_size)))
    lines = order_lines(db, orders)
    names = labels_for(db, {"suppliers": {x.supplier_id for x in orders}, "users": {x.approved_by_user_id for x in orders}})
    requests = {x.purchase_order_id: x for x in db.scalars(select(m.Requisition).where(m.Requisition.purchase_order_id.in_([x.id for x in orders])))} if orders else {}
    receipts = {}
    for x in db.scalars(select(GoodsReceipt).where(GoodsReceipt.purchase_order_id.in_([x.id for x in orders])).order_by(GoodsReceipt.id)) if orders else []:
        receipts.setdefault(x.purchase_order_id, []).append({"id": x.id, "grn_number": x.grn_number, "received_at": x.received_at, "notes": x.notes})
    return {"total": total, "page": page, "page_size": page_size, "statuses": [x.value for x in e.PurchaseOrderStatus], "rows": [
        {"id": x.id, "document_no": f"PO-{x.id:06d}", "supplier": names["suppliers"].get(x.supplier_id), "status": x.status.value, "order_date": x.order_date,
         "expected_date": x.expected_date, "approved_by": names["users"].get(x.approved_by_user_id), "approved_at": x.approved_at, "notes": x.notes,
         "requisition_id": requests[x.id].id if x.id in requests else None, "region": requests[x.id].region if x.id in requests else None,
         "requisition_status": requests[x.id].status if x.id in requests else None, "lines": lines[x.id], "receipts": receipts.get(x.id, []),
         "total": str(e.money(sum((Decimal(y["unit_cost"] or 0) * y["ordered"] for y in lines[x.id]), Decimal(0))))} for x in orders]}


@router.get("/purchase-orders/{record_id}/print")
def print_purchase_order(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, BUYING)
    po = e.reference(db, user, PurchaseOrder, record_id)
    if po.status.value in {"DRAFT", "CANCELED"}:
        e.fail("Only an approved purchase order can be printed", 409)
    config = e.company(db, user)
    names = labels_for(db, {"suppliers": {po.supplier_id}, "users": {po.approved_by_user_id}, "locations": {config.warehouse_id} if config else set()})
    number = f"PO-{po.id:06d}"
    lines = [{"part": x["part"], "quantity": x["ordered"], "unit_cost": x["unit_cost"]} for x in order_lines(db, [po])[po.id]]
    content = erp_documents.purchase_order(config, po, number, names["suppliers"].get(po.supplier_id), lines, names["users"].get(po.approved_by_user_id),
                                           names["locations"].get(config.warehouse_id) if config else "Kiambu (Juja) warehouse")
    log_audit(db, user, "print", "purchase_order", po.id)
    db.commit()
    return e.pdf_response(content, number, inline=True)


# Governance -----------------------------------------------------------------

@router.get("/approval-rules")
def approval_rules(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, {"admin", "managing_director", "finance", "audit_reviewer"})
    tid = e.tenant(db, user)
    return [{"kind": kind, "label": label, "custom": bool(erp_approvals.saved_rules(db, tid, kind)), "roles": erp_approvals.APPROVER_ROLES[kind],
             "steps": [{"step": x.step, "role": x.role, "minimum_amount": str(x.minimum)} for x in erp_approvals.chain(db, tid, kind)]} for kind, label in erp_approvals.LABELS.items()]


@router.put("/approval-rules/{kind}")
def save_approval_rules(kind: str, payload: s.ApprovalChainInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, {"admin"})
    if kind not in erp_approvals.MONETARY:
        e.fail("This module does not use an approval chain", 404)
    roles, minimums = [x.role for x in payload.steps], [x.minimum_amount for x in payload.steps]
    if any(x not in erp_approvals.APPROVER_ROLES[kind] for x in roles) or len(set(roles)) != len(roles):
        e.fail("Choose a different permitted role for each step")
    if minimums and minimums[0] != 0:
        e.fail("The first step must apply to every amount")
    if minimums != sorted(minimums):
        e.fail("Each step's minimum must be at least the one before it")
    tid = e.tenant(db, user)
    old = [{"role": x.role, "minimum_amount": str(x.minimum)} for x in erp_approvals.chain(db, tid, kind)]
    for row in db.scalars(select(o.ApprovalRule).where(o.ApprovalRule.tenant_id == tid, o.ApprovalRule.kind == kind)):
        db.delete(row)
    db.flush()
    for number, step in enumerate(payload.steps, 1):
        db.add(o.ApprovalRule(tenant_id=tid, kind=kind, step=number, role=step.role, minimum_amount=step.minimum_amount, updated_by=user.id))
    db.flush()
    log_audit(db, user, "approval_rules", "erp_approval_rules", detail={"kind": kind, "old": old, "new": [x.model_dump(mode="json") for x in payload.steps] or "default"})
    db.commit()
    return next(x for x in approval_rules(db, user) if x["kind"] == kind)


@router.get("/permission-matrix")
def permission_matrix(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """What each role can open, read from the same tables that enforce it."""
    from app.erp_workspaces import WORKSPACES
    e.permit_role(user, {"admin", "audit_reviewer", "managing_director"})
    roles = sorted(set().union(*(x[1] for x in e.READERS.values()), *(x["roles"] for x in WORKSPACES.values())))
    return {"roles": [{"role": role, "regions": "All regions" if role in e.CENTRAL else "Assigned regions"} for role in roles],
            "applications": [{"name": x["title"], "roles": sorted(x["roles"])} for x in WORKSPACES.values()],
            "modules": [{"name": key, "roles": sorted(x[1])} for key, x in sorted(e.READERS.items())],
            "reports": [{"name": title, "roles": sorted(allowed)} for title, allowed, _ in r.CATALOGUE.values()]}


def backup_status():
    """The latest manifest written by scripts/backup_db.py, if this host can see it."""
    folder = Path(os.environ.get("BACKUP_DIR") or Path(__file__).resolve().parents[3] / "backups")
    manifests = sorted(folder.glob("*.manifest.json"), key=lambda x: x.stat().st_mtime) if folder.is_dir() else []
    if not manifests:
        return {"configured": False, "message": "No backup has been recorded on this server"}
    try:
        data = json.loads(manifests[-1].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"configured": True, "healthy": False, "message": "The latest backup manifest cannot be read"}
    finished = data.get("finished_at")
    age = None
    if finished:
        from datetime import datetime, timezone
        age = round((datetime.now(timezone.utc) - datetime.fromisoformat(finished)).total_seconds() / 3600, 1)
    return {"configured": True, "healthy": data.get("status") == "ok" and age is not None and age <= 26, "finished_at": finished, "age_hours": age,
            "database": data.get("database"), "attachments": data.get("attachments"), "verified": data.get("verified", False)}


@router.get("/system-health")
def system_health(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, {"admin", "audit_reviewer"})
    connection = db.connection()
    db.execute(text("SELECT 1"))
    tid = e.tenant(db, user)
    documents = db.execute(select(func.count(m.Document.id), func.coalesce(func.sum(m.Document.size), 0)).where(m.Document.tenant_id == tid)).one()
    recent = list(db.scalars(select(m.Document).where(m.Document.tenant_id == tid).order_by(m.Document.id.desc()).limit(50)))
    missing = [x.id for x in recent if not erp_storage.available(db, x.storage_key)]
    warnings = []
    if erp_storage.storage_mode() == "local" and os.environ.get("RENDER"):
        warnings.append("Attachments are saved to this server's disk. Set ERP_DOCUMENT_DIR to a persistent disk, or ERP_DOCUMENT_STORAGE=database.")
    if not audit_trail_protected(connection):
        warnings.append("The database does not block changes to the audit trail. Grant the trigger privilege and restart the API.")
    if missing:
        warnings.append(f"{len(missing)} of the last {len(recent)} attachments cannot be found")
    return {"database": connection.dialect.name, "audit_protected": audit_trail_protected(connection), "attachment_storage": erp_storage.storage_mode(),
            "attachments": {"count": documents[0], "bytes": int(documents[1]), "missing": missing}, "backup": backup_status(), "warnings": warnings}


from app.company_profile import KEY_ACCOUNTS


@router.get("/organization")
def organization(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, {"admin", "managing_director", "manager", "finance", "contracts", "regional_manager", "store_manager", "procurement", "audit_reviewer"})
    tid = e.tenant(db, user)
    accounts = list(db.scalars(select(o.KeyAccount).where(o.KeyAccount.tenant_id == tid).order_by(o.KeyAccount.display_name)))
    customers = labels_for(db, {"customers": {x.customer_id for x in accounts}})["customers"]
    existing = set(db.scalars(select(Location.name)))
    present_names = [x.display_name.lower() for x in accounts]
    return {"key_accounts": [{"id": x.id, "customer_id": x.customer_id, "display_name": x.display_name, "customer": customers.get(x.customer_id)} for x in accounts],
            "stores": [{"region": region, "name": f"{region} Regional Spares", "exists": f"{region} Regional Spares" in existing} for region in s.REGIONS],
            "missing_key_accounts": [x for x in KEY_ACCOUNTS if x.lower() not in present_names]}


@router.post("/organization/setup")
def organization_setup(payload: s.OrganizationSetup, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Create the warehouse, regional stores and contracted key accounts named in the
    requirements. It adds names only: no contracts, balances or stock."""
    e.permit_role(user, {"admin"})
    tid, created = e.tenant(db, user), []
    if payload.stores:
        for name, description in [("Kiambu (Juja)", "Major warehouse"), *((f"{region} Regional Spares", f"Regional spares store, {region}") for region in s.REGIONS)]:
            if name == "Kiambu (Juja)" and db.scalar(select(Location.id).where(Location.name.ilike("%juja%"))):
                continue
            if not db.scalar(select(Location.id).where(func.lower(Location.name) == name.lower())):
                db.add(Location(name=name, description=description))
                created.append(name)
    if payload.key_accounts:
        for name in KEY_ACCOUNTS:
            if db.scalar(select(o.KeyAccount.id).where(o.KeyAccount.tenant_id == tid, func.lower(o.KeyAccount.display_name) == name.lower())):
                continue
            # Reuse the customer if it is already in the directory under a longer name.
            customer = db.scalar(select(Customer).where(Customer.tenant_id == tid, Customer.name.ilike(f"%{name.split()[0]}%")).order_by(Customer.id))
            if customer is None:
                customer = Customer(tenant_id=tid, name=name)
                db.add(customer)
                db.flush()
                created.append(name)
            if not db.scalar(select(o.KeyAccount.id).where(o.KeyAccount.tenant_id == tid, o.KeyAccount.customer_id == customer.id)):
                db.add(o.KeyAccount(tenant_id=tid, region=s.REGIONS[0], created_by=user.id, customer_id=customer.id, display_name=name))
    log_audit(db, user, "organization_setup", "erp_settings", detail={"created": created})
    db.commit()
    return {"created": created, **organization(db, user)}


@router.post("/key-accounts", status_code=201)
def add_key_account(payload: s.KeyAccountInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, {"admin", "manager", "contracts"})
    e.reference(db, user, Customer, payload.customer_id)
    if db.scalar(select(o.KeyAccount.id).where(o.KeyAccount.tenant_id == e.tenant(db, user), o.KeyAccount.customer_id == payload.customer_id)):
        e.fail("This customer is already a key account", 409)
    return e.save(db, user, o.KeyAccount(tenant_id=e.tenant(db, user), region=(e.regions_for(db, user) or s.REGIONS)[0], created_by=user.id, **payload.model_dump()))


@router.delete("/key-accounts/{record_id}")
def remove_key_account(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, {"admin"})
    row = e.reference(db, user, o.KeyAccount, record_id)
    log_audit(db, user, "remove", "erp_key_accounts", row.id, {"customer_id": row.customer_id, "display_name": row.display_name})
    db.delete(row)
    db.commit()
    return {"removed": True}


@router.get("/customers")
def customer_directory(q: str = Query("", max_length=100), region: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
                       db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Customers with their open position, key accounts first."""
    e.permit_role(user, CUSTOMER_READERS)
    tid = e.tenant(db, user)
    if region:
        e.region_check(user, region, db)
    key = select(o.KeyAccount.customer_id).where(o.KeyAccount.tenant_id == tid)
    stmt = select(Customer).where(Customer.tenant_id == tid)
    if q.strip():
        stmt = stmt.where(or_(Customer.name.ilike(f"%{q.strip()}%"), Customer.contact_name.ilike(f"%{q.strip()}%")))
    total = db.scalar(select(func.count()).select_from(stmt.with_only_columns(Customer.id).subquery()))
    rows = list(db.scalars(stmt.order_by(Customer.id.in_(key).desc(), Customer.name).offset((page - 1) * page_size).limit(page_size)))
    ids = [x.id for x in rows]

    def mine(model, *where):
        found = e.query(db, user, model).where(model.customer_id.in_(ids), *where)
        return list(db.scalars(found.where(model.region == region) if region else found))

    contracts, leads, invoices = mine(m.Contract, m.Contract.status == "Active"), mine(m.Lead, m.Lead.stage.in_(["Lead", "Qualified", "Surveyed"])) if user.role in e.SALES else [], mine(m.Invoice)
    positions, marked = r.invoice_positions(db, invoices), set(db.scalars(key))
    return {"total": total, "page": page, "page_size": page_size, "rows": [
        {"id": x.id, "name": x.name, "contact_name": x.contact_name, "phone": x.phone, "email": x.email, "key_account": x.id in marked,
         "active_contracts": sum(y.customer_id == x.id for y in contracts), "contract_value": str(e.money(sum((y.value for y in contracts if y.customer_id == x.id), Decimal(0)))),
         "open_opportunities": sum(y.customer_id == x.id for y in leads),
         "outstanding": str(e.money(sum((positions[y.id][3] for y in invoices if y.customer_id == x.id), Decimal(0))))} for x in rows]}


@router.get("/data-profile")
def data_profile(user: User = Depends(get_current_user)):
    from app.config import settings
    from app.company_profile import COMPANY_NAME
    return {"preview": settings.preview_mode, "profile": getattr(settings, "preview_profile", "workflow"), "company": COMPANY_NAME}


@router.get("/stock-planning")
def stock_planning(region: str | None = None, q: str = Query("", max_length=100), shortages: bool = False,
                   page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100),
                   db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from app.erp_planning import stock_plan
    return stock_plan(db, user, region, q, shortages, page, page_size)


@router.get("/company-readiness")
def company_readiness(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from app.erp_planning import PLANNERS
    e.permit_role(user, PLANNERS)
    tid = e.tenant(db, user)
    count = lambda *conditions: db.scalar(select(func.count()).select_from(Part).where(Part.tenant_id == tid, *conditions)) or 0
    return {"items": count(), "unconfirmed_balances":count(Part.stock_balance_confirmed == False),
            "unconfirmed_minimums":count(Part.reorder_level_confirmed == False), "missing_costs":count(Part.unit_price.is_(None)),
            "inactive_items":count(Part.is_active == False),
            "provisional_logins": db.scalar(select(func.count()).select_from(User).where(User.tenant_id == tid, User.email.like("%@pending.example.com"))) or 0,
            "configured": db.get(m.ErpSettings, tid) is not None,
            "organization": organization(db, user)}
