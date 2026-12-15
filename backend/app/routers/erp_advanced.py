"""Enterprise workflows following document, reservation and workspace patterns."""
from datetime import timedelta
import json
import re

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import erp_approvals, erp_models as m, erp_advanced_models as a, erp_advanced_schemas as s, erp_storage
from app.erp_labels import BY_PREFIX, labels_for
from app.erp_stock import regional_store_ids
from app.audit import log_audit
from app.db import get_db
from app.deps import get_current_user
from app.models import AuditLog, Customer, ItemInstance, ItemStatus, Part, ReservationStatus, StockReservation, User
from app.routers import erp as e

router = APIRouter(prefix="/api/erp", tags=["Enterprise workspaces"])
OPERATIONS = {"admin", "manager", "projects", "lead_technician", "technician"}
e.READERS.update({
    "contacts": (a.CustomerContact, e.SALES | e.FINANCE),
    "customer-sites": (a.CustomerSite, e.SALES | OPERATIONS | e.FINANCE),
    "contract-terms": (a.ContractTerms, e.SALES | e.FINANCE | {"managing_director", "projects"}),
    "amendments": (a.ContractAmendment, e.SALES | e.FINANCE | {"managing_director"}),
    "contract-bom": (a.ContractBom, e.SALES | OPERATIONS | {"store_manager"}),
    "commissioning": (a.CommissioningTest, OPERATIONS | e.HR),
    "service-plans": (a.ServicePlan, e.SALES | OPERATIONS),
    "service-visits": (a.ServiceVisit, e.SALES | OPERATIONS),
    "leave-allocations": (a.LeaveAllocation, e.HR),
    "perdiem-payments": (a.PerDiemDisbursement, e.HR | e.FINANCE),
})


@router.get("/hr/project-closures")
def hr_project_closures(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, e.HR)
    projects = db.scalars(e.query(db, user, m.Project).where(m.Project.status == "Completed").order_by(m.Project.id.desc()).limit(200)).all()
    closures = {x.project_id: x for x in db.scalars(e.query(db, user, m.FinancialClosure))}
    return [{"id": project.id, "title": project.title, "region": project.region,
             "completed_at": project.completed_at, "closed": project.id in closures,
             "financials": e.project_financials(db, user, project)} for project in projects]


@router.post("/crm/customers", status_code=201)
def crm_customer(payload: s.CrmCustomerInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, e.SALES)
    e.region_check(user, payload.region, db)
    if db.scalar(select(Customer.id).where(Customer.tenant_id == e.tenant(db, user), func.lower(Customer.name) == payload.name.lower())):
        e.fail("A customer with this name already exists; select it from the directory", 409)
    customer = Customer(tenant_id=e.tenant(db, user), **payload.model_dump(exclude={"region"}))
    db.add(customer)
    db.flush()
    db.add(a.CustomerContact(**e.scope(db, user, payload.region), customer_id=customer.id,
        name=payload.contact_name, email=payload.email, phone=payload.phone))
    return e.save(db, user, customer, detail={"region": payload.region, "name": payload.name})


@router.get("/region-access")
def region_grants(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Staff whose records are limited by region, with the extra regions each has been given."""
    e.permit_role(user, {"admin"})
    tid = e.tenant(db, user)
    limited = {x for _, roles in e.READERS.values() for x in roles} - e.CENTRAL | {"user_support"}
    people = list(db.scalars(select(User).where(User.tenant_id == tid, User.is_active.is_(True), User.role.in_(limited)).order_by(User.full_name, User.email)))
    granted = {}
    for row in db.scalars(select(a.UserRegionAccess).where(a.UserRegionAccess.tenant_id == tid)):
        granted.setdefault(row.user_id, []).append(row.region)
    return [{"id": x.id, "name": x.full_name or x.email, "role": x.role, "region": x.region, "regions": sorted(granted.get(x.id, []))} for x in people]


@router.put("/region-access")
def region_access(payload: s.RegionGrant, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, {"admin"})
    target = e.reference(db, user, User, payload.user_id)
    old = list(db.scalars(select(a.UserRegionAccess).where(a.UserRegionAccess.user_id == target.id, a.UserRegionAccess.tenant_id == e.tenant(db, user))))
    for row in old:
        db.delete(row)
    db.flush()
    for region in sorted(set(payload.regions)):
        db.add(a.UserRegionAccess(**e.scope(db, user, region), user_id=target.id))
    log_audit(db, user, "region_access", "user", target.id, {"old": [x.region for x in old], "new": payload.regions})
    db.commit()
    return {"user_id": target.id, "regions": payload.regions}


@router.post("/contacts", status_code=201)
def contact(payload: s.ContactInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, e.SALES)
    e.reference(db, user, Customer, payload.customer_id)
    return e.save(db, user, a.CustomerContact(**e.scope(db, user, payload.region), **payload.model_dump(exclude={"region"})))


@router.post("/customer-sites", status_code=201)
def customer_site(payload: s.SiteInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, e.SALES)
    e.reference(db, user, Customer, payload.customer_id)
    if payload.contact_id:
        contact = e.get(db, user, a.CustomerContact, payload.contact_id)
        if contact.customer_id != payload.customer_id or contact.region != payload.region:
            e.fail("Site contact must belong to the same customer and region")
    return e.save(db, user, a.CustomerSite(**e.scope(db, user, payload.region), **payload.model_dump(exclude={"region"})))


@router.post("/leads/{record_id}/stage")
def lead_stage(record_id: int, payload: s.LeadStage, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, e.SALES)
    row = e.get(db, user, m.Lead, record_id, True)
    if payload.expected_stage is not None and payload.expected_stage != row.stage:
        e.fail("This opportunity changed since you opened it. Refresh before moving it.", 409)
    if payload.stage == "Lost" and not payload.lost_reason.strip():
        e.fail("Enter a reason for losing this opportunity", 422)
    if row.stage == "Quoted":
        e.fail("A quoted opportunity keeps its commercial history; create a follow-up opportunity", 409)
    old = row.stage
    row.stage = payload.stage
    row.lost_reason = payload.lost_reason.strip() if payload.stage == "Lost" else ""
    if payload.stage == "Lost":
        row.follow_up_on = None
        for task in db.scalars(e.query(db,user,a.RecordAssignment).where(a.RecordAssignment.entity_type=="leads",a.RecordAssignment.entity_id==row.id,a.RecordAssignment.status=="Open")):
            task.status = "Cancelled"
    if payload.survey_notes:
        row.survey_notes = payload.survey_notes
    return e.save(db, user, row, "stage", {"old": old, "new": row.stage, "lost_reason": row.lost_reason})


@router.post("/contract-terms", status_code=201)
def contract_terms(payload: s.TermsInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, e.SALES)
    contract = e.get(db, user, m.Contract, payload.contract_id, True)
    if db.scalar(e.query(db, user, a.ContractTerms).where(a.ContractTerms.contract_id == contract.id)):
        e.fail("Terms already exist; record a signed amendment", 409)
    for site_id in set(payload.site_ids):
        site = e.get(db, user, a.CustomerSite, site_id)
        if site.customer_id != contract.customer_id:
            e.fail("Every contract site must belong to its customer")
    return e.save(db, user, a.ContractTerms(**e.scope(db, user, contract.region), **payload.model_dump()))


@router.post("/amendments", status_code=201)
def amendment(payload: s.AmendmentInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, e.SALES)
    contract = e.get(db, user, m.Contract, payload.contract_id, True)
    terms = db.scalar(e.query(db, user, a.ContractTerms).where(a.ContractTerms.contract_id == contract.id))
    if not terms or payload.ends_on < terms.starts_on:
        e.fail("Create valid contract terms before proposing an amendment")
    doc = e.get(db, user, m.Document, payload.signed_document_id)
    if doc.entity_type != "contracts" or doc.entity_id != contract.id:
        e.fail("Attach the signed amendment against this contract")
    pending = db.scalar(e.query(db, user, a.ContractAmendment).where(a.ContractAmendment.contract_id == contract.id, a.ContractAmendment.status.in_(["Pending Approval", "Pending Director"])))
    if pending:
        e.fail("Decide the existing amendment first", 409)
    return e.save(db, user, a.ContractAmendment(**e.scope(db, user, contract.region), **payload.model_dump()))


@router.post("/amendments/{record_id}/decision")
def amendment_decision(record_id: int, payload: e.s.Decision, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = e.get(db, user, a.ContractAmendment, record_id, True)
    step = erp_approvals.authorize(db, user, "amendments", row)
    contract = e.get(db, user, m.Contract, row.contract_id, True)
    previous = {"value": str(contract.value), "status": row.status}
    erp_approvals.record(db, user, "amendments", row, step, payload)
    if row.status == "Approved":
        allocated = db.scalar(select(func.coalesce(func.sum(m.Milestone.amount), 0)).where(m.Milestone.project_id.in_(select(m.Project.id).where(m.Project.contract_id == contract.id))))
        if row.revised_value < allocated:
            e.fail("Revised value cannot be below allocated contract milestones", 409)
        terms = db.scalar(e.query(db, user, a.ContractTerms).where(a.ContractTerms.contract_id == contract.id))
        contract.value = row.revised_value
        terms.scope_text, terms.ends_on = row.scope_text, row.ends_on
    return e.save(db, user, row, "amendment_decision", {"old": previous, "new": row.status, "step": step.step, "role": step.role, "reason": payload.reason})


@router.post("/contract-bom", status_code=201)
def reserve_bom(payload: s.BomInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, e.SALES | {"store_manager", "projects"})
    contract = e.get(db, user, m.Contract, payload.contract_id, True)
    if contract.status != "Active":
        e.fail("Only active contracts can reserve stock", 409)
    part = db.scalar(select(Part).where(Part.id == payload.part_id, Part.tenant_id == e.tenant(db, user)).with_for_update())
    if part is None or not part.is_active or part.quantity_on_hand - part.allocated_quantity < payload.quantity:
        e.fail("Insufficient available inventory for contract BOM", 409)
    reservation = StockReservation(tenant_id=e.tenant(db, user), part_id=part.id, quantity=payload.quantity,
        status=ReservationStatus.ACTIVE, notes=f"ERP contract #{contract.id}")
    db.add(reservation)
    db.flush()
    part.allocated_quantity += payload.quantity
    return e.save(db, user, a.ContractBom(**e.scope(db, user, contract.region), **payload.model_dump(), reservation_id=reservation.id))


@router.post("/contract-bom/{record_id}/release")
def release_bom(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, {"admin", "store_manager", "manager"})
    row = e.get(db, user, a.ContractBom, record_id, True)
    reservation = db.scalar(select(StockReservation).where(StockReservation.id == row.reservation_id, StockReservation.tenant_id == e.tenant(db, user)).with_for_update())
    if reservation.status != ReservationStatus.ACTIVE:
        e.fail("Reservation is no longer active", 409)
    part = db.scalar(select(Part).where(Part.id == row.part_id, Part.tenant_id == e.tenant(db, user)).with_for_update())
    part.allocated_quantity = max(0, part.allocated_quantity - reservation.quantity)
    reservation.status = ReservationStatus.RELEASED
    row.status = "Part issued" if row.consumed_quantity else "Released"
    return e.save(db, user, row, "release_reservation")


@router.post("/commissioning", status_code=201)
def commissioning(payload: s.TestInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, {"admin", "manager", "projects"})
    project = e.get(db, user, m.Project, payload.project_id, True)
    if project.status == "Completed":
        e.fail("Completed project tests are locked", 409)
    return e.save(db, user, a.CommissioningTest(**e.scope(db, user, project.region), **payload.model_dump()))


@router.post("/commissioning/{record_id}/measure")
def measure(record_id: int, payload: s.MeasurementInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, OPERATIONS)
    row = e.get(db, user, a.CommissioningTest, record_id, True)
    project = e.get(db, user, m.Project, row.project_id, True)
    if project.status != "In Progress":
        e.fail("Measurements require an in-progress project", 409)
    old = str(row.measured)
    row.measured, row.recorded_by = payload.measured, user.id
    row.result = "Passed" if row.minimum <= payload.measured <= row.maximum else "Failed"
    return e.save(db, user, row, "measurement", {"old": old, "new": str(row.measured), "result": row.result})


@router.post("/service-plans", status_code=201)
def service_plan(payload: s.PlanInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, {"admin", "manager", "projects"})
    asset = e.get(db, user, m.InstalledAsset, payload.asset_id)
    if not asset.amc_until or payload.next_due > asset.amc_until:
        e.fail("Service schedule must fall within an active AMC")
    if db.scalar(e.query(db, user, a.ServicePlan).where(a.ServicePlan.asset_id == asset.id)):
        e.fail("Asset already has a service plan", 409)
    row = a.ServicePlan(**e.scope(db, user, asset.region), **payload.model_dump())
    db.add(row)
    db.flush()
    db.add(a.ServiceVisit(**e.scope(db, user, asset.region), plan_id=row.id, asset_id=asset.id, due_on=row.next_due))
    return e.save(db, user, row)


@router.post("/service-visits/{record_id}/complete")
def complete_visit(record_id: int, payload: s.VisitInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, OPERATIONS)
    row = e.get(db, user, a.ServiceVisit, record_id, True)
    if row.status != "Scheduled" or payload.completed_on > e.business_day():
        e.fail("Visit must be scheduled and completion cannot be in the future", 409)
    plan = e.get(db, user, a.ServicePlan, row.plan_id, True)
    asset = e.get(db, user, m.InstalledAsset, row.asset_id)
    row.status, row.completed_on, row.notes = "Completed", payload.completed_on, payload.notes
    next_due = max(row.due_on, payload.completed_on) + timedelta(days=plan.interval_days)
    plan.next_due = next_due
    asset.next_service_on = next_due
    if plan.active and asset.amc_until and next_due <= asset.amc_until:
        db.add(a.ServiceVisit(**e.scope(db, user, row.region), plan_id=plan.id, asset_id=asset.id, due_on=next_due))
    else:
        plan.active = False
    return e.save(db, user, row, "service_complete", {"next_due": str(next_due)})


@router.post("/leave-allocations", status_code=201)
def allocate_leave(payload: s.AllocationInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, {"admin", "hr_manager"})
    employee = e.get(db, user, m.Employee, payload.employee_id, True)
    if db.scalar(e.query(db, user, a.LeaveAllocation).where(a.LeaveAllocation.employee_id == employee.id, a.LeaveAllocation.year == payload.year)):
        e.fail("Annual leave allocation is already posted", 409)
    employee.leave_balance += payload.days
    return e.save(db, user, a.LeaveAllocation(**e.scope(db, user, employee.region), **payload.model_dump()))


@router.post("/perdiem-payments", status_code=201)
def disburse_perdiem(payload: s.DisbursementInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, e.FINANCE)
    request = e.get(db, user, m.HrRequest, payload.hr_request_id, True)
    if request.kind != "Per Diem" or request.status != "Approved":
        e.fail("Only approved per diem can be recorded as disbursed", 409)
    project = e.get(db, user, m.Project, request.project_id, True)
    e.ensure_open(db, user, project)
    if db.scalar(e.query(db, user, a.PerDiemDisbursement).where(or_(a.PerDiemDisbursement.hr_request_id == request.id, a.PerDiemDisbursement.reference == payload.reference))):
        e.fail("Per diem or payment reference already recorded", 409)
    return e.save(db, user, a.PerDiemDisbursement(**e.scope(db, user, request.region), **payload.model_dump(), project_id=project.id, amount=request.amount))


@router.post("/document-versions", status_code=201)
def document_version(payload: s.VersionInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    new = e.get(db, user, m.Document, payload.document_id)
    previous = e.get(db, user, m.Document, payload.previous_document_id)
    e.document_entity(db, user, new.entity_type, new.entity_id, True)
    if new.id <= previous.id or (new.entity_type, new.entity_id) != (previous.entity_type, previous.entity_id):
        e.fail("A version must replace an earlier attachment on the same record")
    if db.scalar(e.query(db, user, a.DocumentVersion).where(or_(a.DocumentVersion.document_id == new.id, a.DocumentVersion.previous_document_id == previous.id))):
        e.fail("Version link already exists", 409)
    return e.save(db, user, a.DocumentVersion(**e.scope(db, user, new.region), **payload.model_dump()))


@router.get("/document/{record_id}/preview")
def preview_document(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    doc = e.get(db, user, m.Document, record_id)
    e.document_entity(db, user, doc.entity_type, doc.entity_id)
    content = erp_storage.load(db, doc.storage_key)
    if content is None:
        e.fail("Attachment unavailable", 404)
    return Response(content, media_type=doc.mime_type, headers={"Content-Disposition": "inline", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


def audit_detail(text):
    """Stored detail is cut at 5,000 characters, so a long entry may not parse."""
    try:
        detail = json.loads(text) if text else {}
    except ValueError:
        return {"detail": text}
    return detail if isinstance(detail, dict) else {"detail": detail}


def audit_events(db, user, records, limit=100):
    """Latest audit entries for a set of records, given as {table: ids}."""
    mine = [(AuditLog.entity_type == table) & AuditLog.entity_id.in_(ids) for table, ids in records.items() if ids]
    if not mine:
        return []
    rows = list(db.scalars(select(AuditLog).where(AuditLog.tenant_id == e.tenant(db, user), or_(*mine)).order_by(AuditLog.id.desc()).limit(limit)))
    people = labels_for(db, {"users": {x.user_id for x in rows}})["users"]
    return [{"id": x.id, "action": x.action, "entity": x.entity_type, "entity_id": x.entity_id, "by": people.get(x.user_id, "System"), "at": x.created_at, "detail": audit_detail(x.detail)} for x in rows]


@router.get("/timeline/{kind}/{record_id}")
def timeline(kind: str, record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    record = e.document_entity(db, user, kind, record_id)
    comments = list(db.scalars(e.query(db, user, a.RecordComment).where(a.RecordComment.entity_type == kind, a.RecordComment.entity_id == record_id).order_by(a.RecordComment.id.desc())))
    assignments = list(db.scalars(e.query(db, user, a.RecordAssignment).where(a.RecordAssignment.entity_type == kind, a.RecordAssignment.entity_id == record_id).order_by(a.RecordAssignment.id.desc())))
    decided = erp_approvals.decisions(db, kind, record) if kind in {*erp_approvals.MONETARY, *erp_approvals.SINGLE} else []
    people = labels_for(db, {"users": {x.created_by for x in decided}})["users"]
    return {"events": audit_events(db, user, {record.__tablename__: [record_id]}),
            "comments": e.present(db, user, a.RecordComment, comments), "assignments": e.present(db, user, a.RecordAssignment, assignments),
            "approvals": [{"step": x.step, "role": x.role, "approved": x.approved, "reason": x.reason, "by": people.get(x.created_by), "at": x.created_at} for x in decided],
            "waiting_for": erp_approvals.required_role(db, kind, record) if kind in {*erp_approvals.MONETARY, *erp_approvals.SINGLE} else None}


@router.post("/comments/{kind}/{record_id}", status_code=201)
def comment(kind: str, record_id: int, payload: s.CommentInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = e.document_entity(db, user, kind, record_id)
    return e.save(db, user, a.RecordComment(**e.scope(db, user, row.region), entity_type=kind, entity_id=record_id, body=payload.body), "comment")


@router.post("/assignments/{kind}/{record_id:int}", status_code=201)
def assign(kind: str, record_id: int, payload: s.AssignmentInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = e.document_entity(db, user, kind, record_id, True)
    target = e.reference(db, user, User, payload.assigned_to)
    if not target.is_active:
        e.fail("Assignee is inactive")
    model, roles = e.READERS[kind]
    if target.role not in roles or row.region not in e.regions_for(db, target):
        e.fail("Assignee must have permission and regional access to this record")
    return e.save(db, user, a.RecordAssignment(**e.scope(db, user, row.region), entity_type=kind, entity_id=record_id, **payload.model_dump()))


@router.post("/assignments/{record_id}/complete")
def finish_assignment(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = e.get(db, user, a.RecordAssignment, record_id, True)
    e.document_entity(db, user, row.entity_type, row.entity_id)
    if row.assigned_to != user.id and user.role != "admin":
        e.fail("Only the assignee can complete this task", 403)
    if row.status != "Open":
        e.fail("Assignment is already completed", 409)
    row.status = "Completed"
    if row.entity_type == "leads":
        lead = e.get(db,user,m.Lead,row.entity_id,True)
        lead.follow_up_on = db.scalar(e.query(db,user,a.RecordAssignment).with_only_columns(func.min(a.RecordAssignment.due_on)).where(a.RecordAssignment.entity_type=="leads",a.RecordAssignment.entity_id==lead.id,a.RecordAssignment.status=="Open",a.RecordAssignment.id!=row.id))
    return e.save(db, user, row, "assignment_complete")


@router.get("/search")
def search(q: str = Query(min_length=2, max_length=100), region: str | None = None, workspace: str | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Find records by name, customer, serial, reference, plain number or document number."""
    from app.erp_workspaces import allowed_modules, workspace_of
    visible = allowed_modules(user, workspace) if workspace else list(e.READERS)
    if region:
        e.region_check(user, region, db)
    text = q.strip()
    # WP-INV-2026-000012, INV-12 and INV 12 all name one record.
    number = re.fullmatch(r"(?:WP[- ]?)?([A-Z]{2,5})[- ]?(?:\d{4}[- ])?0*(\d+)", text.upper())
    table = BY_PREFIX.get(number.group(1)) if number else None
    customers = select(Customer.id).where(Customer.tenant_id == e.tenant(db, user), Customer.name.ilike(f"%{text}%"))
    result = []
    for kind, (model, roles) in e.READERS.items():
        if user.role not in roles or kind not in visible:
            continue
        if table:
            if model.__tablename__ != table:
                continue
            matches = [model.id == int(number.group(2))]
        else:
            fields = [getattr(model, name) for name in ("title", "name", "reference", "serial_number", "description", "site") if hasattr(model, name)]
            matches = [field.ilike(f"%{text}%") for field in fields]
            if hasattr(model, "customer_id"):
                matches.append(model.customer_id.in_(customers))
            if text.isdigit():
                matches.append(model.id == int(text))
        if not matches:
            continue
        stmt = e.query(db, user, model).where(or_(*matches))
        if region:
            stmt = stmt.where(model.region == region)
        rows = list(db.scalars(stmt.order_by(model.id.desc()).limit(5)))
        for record in e.present(db, user, model, rows):
            labels = record["labels"]
            result.append({"kind": kind, "id": record["id"], "document_no": record["document_no"], "region": record["region"], "workspace": workspace_of(user, kind),
                "title": record.get("title") or record.get("name") or record.get("reference") or record.get("serial_number") or labels.get("project_id") or labels.get("customer_id") or kind,
                "customer": labels.get("customer_id"), "status": record.get("status") or record.get("stage")})
    return result[:50]


@router.get("/approvals")
def approvals(workspace: str | None = None, region: str | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from app.erp_workspaces import workspace_for
    kinds = workspace_for(user, workspace)["approvals"] if workspace else [*erp_approvals.MONETARY, *erp_approvals.SINGLE]
    if region:
        e.region_check(user, region, db)
    result = []
    for kind in kinds:
        model, roles = e.READERS[kind]
        if user.role not in roles:
            continue
        stmt = e.query(db, user, model).where(model.status.in_(erp_approvals.PENDING))
        if region:
            stmt = stmt.where(model.region == region)
        found = erp_approvals.decidable(db, user, kind, list(db.scalars(stmt.order_by(model.id))))
        for (_, wait), data in zip(found, e.present(db, user, model, [x for x, _ in found])):
            # "module" names the list; an HR request has its own "kind" (Leave or Per Diem).
            result.append({**data, "module": kind, "required_role": wait.step.role, "approval_amount": wait.amount})
    return result


@router.post("/dispatches/{record_id}/pick", status_code=201)
def scan_pick(record_id: int, payload: s.PickInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, {"admin", "store_manager"})
    dispatch = e.get(db, user, m.SparesDispatch, record_id, True)
    policy = e.get(db, user, m.SparesPolicy, dispatch.policy_id)
    if dispatch.status != "Pending Clearance":
        e.fail("Dispatch is not awaiting picking", 409)
    instance = db.scalar(select(ItemInstance).where(ItemInstance.tenant_id == e.tenant(db, user),
        or_(ItemInstance.serial_number == payload.scan_value, ItemInstance.barcode_value == payload.scan_value)).with_for_update())
    if instance is None or instance.part_id != policy.part_id or instance.location_id in regional_store_ids(db, dispatch.tenant_id) or instance.status != ItemStatus.AVAILABLE:
        e.fail("Scan an available serial for this item at Kiambu (Juja)", 409)
    other = db.scalar(e.query(db, user, a.DispatchPick).join(m.SparesDispatch, m.SparesDispatch.id == a.DispatchPick.dispatch_id).where(a.DispatchPick.instance_id == instance.id, m.SparesDispatch.status == "Pending Clearance"))
    count = db.scalar(select(func.count()).select_from(a.DispatchPick).where(a.DispatchPick.dispatch_id == dispatch.id))
    if other or count >= dispatch.quantity:
        e.fail("Serial is already picked or dispatch quantity is complete", 409)
    return e.save(db, user, a.DispatchPick(**e.scope(db, user, dispatch.region), dispatch_id=dispatch.id, instance_id=instance.id, scan_value=payload.scan_value), "scan_pick")


@router.get("/dispatches/{record_id}/picks")
def dispatch_picks(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, e.READERS["dispatches"][1])
    e.get(db, user, m.SparesDispatch, record_id)
    return e.present(db, user, a.DispatchPick, list(db.scalars(e.query(db, user, a.DispatchPick).where(a.DispatchPick.dispatch_id == record_id))))
