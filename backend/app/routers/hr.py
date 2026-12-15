"""HR management and employee-owned services over the same company identities."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO, StringIO
from pathlib import PurePath
import calendar
import csv

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app import hr_models as h, hr_schemas as s, hr_payroll as payroll, erp_models as m
from app.access_roles import role_matches
from app.audit import log_audit
from app.db import get_db
from app.deps import get_current_user
from app.models import User
from app.routers import erp as e


def private(response: Response):
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/api/erp/people", tags=["HR & employee services"], dependencies=[Depends(private)])
HR = {"admin", "hr_officer", "hr_manager"}
HR_MANAGERS = {"admin", "hr_manager"}
PAYROLL = HR | {"finance", "managing_director"}
PAID = {"Approved", "Paid"}


def scoped(db, user, model):
    return select(model).where(model.tenant_id == e.tenant(db, user))


def employee(db, user, employee_id=None, manage=False, lock=False):
    stmt = scoped(db, user, m.Employee)
    if manage:
        e.permit_role(user, HR)
    elif employee_id is not None:
        stmt = stmt.where(m.Employee.user_id == user.id)
    if employee_id is not None:
        stmt = stmt.where(m.Employee.id == employee_id)
    else:
        stmt = stmt.where(m.Employee.user_id == user.id)
    row = db.scalar(stmt.with_for_update() if lock else stmt)
    if row is None:
        e.fail("Employee profile not found or outside your access", 404)
    return row


def row_for(db, user, model, record_id, lock=False):
    stmt = scoped(db, user, model).where(model.id == record_id)
    row = db.scalar(stmt.with_for_update() if lock else stmt)
    if row is None:
        e.fail("Record not found", 404)
    return row


def serialize(row, exclude=()):
    return {c.name: getattr(row, c.name) for c in row.__table__.columns if c.name not in {"data", *exclude}}


def save(db, user, row, action="hr_update", fields=None):
    db.add(row)
    db.flush()
    # Keep personnel details, salary values and grievance contents out of shared audit exports.
    log_audit(db, user, action, row.__tablename__, row.id, {"fields": fields or []})
    db.commit()
    return serialize(row)


def scope(user, person):
    return {"tenant_id": person.tenant_id, "region": person.region, "created_by": user.id}


def own_or_hr(db, user, employee_id):
    return employee(db, user, employee_id, manage=role_matches(user.role, HR))


def personnel_details(db, user, employee_id):
    row = db.scalar(scoped(db, user, h.Personnel).where(h.Personnel.employee_id == employee_id))
    return row.details if row else {}


@router.get("/me")
def my_services(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    person = db.scalar(scoped(db, user, m.Employee).where(m.Employee.user_id == user.id))
    notices = list(db.scalars(scoped(db, user, h.StaffNotice).where(h.StaffNotice.published.is_(True), or_(h.StaffNotice.expires_on.is_(None), h.StaffNotice.expires_on >= e.business_day())).order_by(h.StaffNotice.id.desc()).limit(100)))
    acknowledged = set(db.scalars(select(h.NoticeAcknowledgement.notice_id).where(h.NoticeAcknowledgement.tenant_id == e.tenant(db, user), h.NoticeAcknowledgement.user_id == user.id)))
    result = {"profile": serialize(person) if person else None, "notices": [{**serialize(n), "acknowledged": n.id in acknowledged} for n in notices], "service_categories": s.SERVICE_CATEGORIES}
    if person is None:
        return {**result, "services": [], "documents": [], "payslips": [], "work_items": [], "attendance": [], "details": {}}
    details = {key: value for key, value in personnel_details(db, user, person.id).items() if key != "internal_notes"}
    services = list(db.scalars(scoped(db, user, h.StaffService).where(h.StaffService.employee_id == person.id).order_by(h.StaffService.id.desc()).limit(100)))
    # Explicit columns avoid fetching large/confidential file blobs for a list.
    documents = [dict(row._mapping) for row in db.execute(select(h.StaffDocument.id, h.StaffDocument.title, h.StaffDocument.filename, h.StaffDocument.created_at).where(h.StaffDocument.tenant_id == person.tenant_id, h.StaffDocument.employee_id == person.id, h.StaffDocument.employee_visible.is_(True)))]
    slips = db.execute(select(h.PayrollLine, h.PayrollRun).join(h.PayrollRun, h.PayrollRun.id == h.PayrollLine.run_id).where(h.PayrollLine.tenant_id == person.tenant_id, h.PayrollLine.employee_id == person.id, h.PayrollRun.tenant_id == person.tenant_id, h.PayrollRun.status.in_(PAID)).order_by(h.PayrollRun.period.desc()).limit(36)).all()
    work = list(db.scalars(scoped(db, user, h.HRWorkItem).where(h.HRWorkItem.employee_id == person.id, h.HRWorkItem.employee_visible.is_(True)).order_by(h.HRWorkItem.id.desc()).limit(100)))
    attendance = list(db.scalars(scoped(db, user, h.StaffAttendance).where(h.StaffAttendance.employee_id == person.id).order_by(h.StaffAttendance.work_date.desc()).limit(31)))
    return {**result, "details": details, "services": [serialize(x) for x in services], "documents": documents,
            "payslips": [{"id": line.id, "period": run.period, "status": run.status, "net_pay": line.snapshot["net_pay"]} for line, run in slips],
            "work_items": [serialize(x) for x in work], "attendance": [serialize(x) for x in attendance]}


@router.get("/overview")
def overview(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, HR)
    people = list(db.scalars(scoped(db, user, m.Employee).order_by(m.Employee.name)))
    profiles = {x.employee_id: x.details for x in db.scalars(scoped(db, user, h.Personnel))}
    today = e.business_day()
    return {"employees": [{**serialize(x), "department": profiles.get(x.id, {}).get("department", ""), "employee_number": profiles.get(x.id, {}).get("employee_number", ""), "employment_type": profiles.get(x.id, {}).get("employment_type", ""), "contract_until": profiles.get(x.id, {}).get("contract_until"), "payroll_ready": all(profiles.get(x.id, {}).get(k) for k in ["kra_pin", "nssf_number", "sha_number"])} for x in people],
            "active_employees": sum(x.active for x in people),
            "pending_services": db.scalar(select(func.count()).select_from(scoped(db, user, h.StaffService).where(h.StaffService.status.in_(["Submitted", "In Review"])).subquery())),
            "open_work_items": db.scalar(select(func.count()).select_from(scoped(db, user, h.HRWorkItem).where(h.HRWorkItem.status.not_in(["Completed", "Hired", "Rejected", "Cancelled"])).subquery())),
            "contracts_expiring": sum(bool(d.get("contract_until") and str(today) <= d["contract_until"] <= str(today + timedelta(days=30))) for d in profiles.values()),
            "work_kinds": s.WORK_KINDS, "service_categories": s.SERVICE_CATEGORIES}


@router.get("/colleagues")
def colleagues(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, HR)
    return [{"id": x.id, "name": x.full_name or x.email, "hr": role_matches(x.role, HR)} for x in db.scalars(scoped(db, user, User).where(User.is_active.is_(True)).order_by(User.full_name))]


@router.get("/personnel/{employee_id}")
def personnel(employee_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    person = employee(db, user, employee_id, manage=True)
    return {"employee": serialize(person), "details": personnel_details(db, user, employee_id)}


@router.put("/personnel/{employee_id}")
def update_personnel(employee_id: int, payload: s.PersonnelInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    person = employee(db, user, employee_id, manage=True)
    if payload.reports_to:
        manager = e.reference(db, user, User, payload.reports_to)
        if manager.id == person.user_id or not manager.is_active:
            e.fail("Choose an active manager other than the employee")
    if payload.employee_number:
        if any(x.employee_id != employee_id and x.details.get("employee_number") == payload.employee_number for x in db.scalars(scoped(db, user, h.Personnel))):
            e.fail("Employee number already belongs to another employee", 409)
    row = db.scalar(scoped(db, user, h.Personnel).where(h.Personnel.employee_id == employee_id).with_for_update())
    if row is None:
        row = h.Personnel(**scope(user, person), employee_id=employee_id)
    row.details = payload.model_dump(mode="json")
    return save(db, user, row, fields=list(s.PersonnelInput.model_fields))


@router.get("/services")
def services(status: str | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, HR)
    stmt = scoped(db, user, h.StaffService)
    if status:
        stmt = stmt.where(h.StaffService.status == status)
    people = {x.id: x.name for x in db.scalars(scoped(db, user, m.Employee))}
    return [{**serialize(x), "employee_name": people.get(x.employee_id)} for x in db.scalars(stmt.order_by(h.StaffService.id.desc()).limit(300))]


@router.post("/services", status_code=201)
def request_service(payload: s.ServiceInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    person = employee(db, user, payload.employee_id, manage=bool(payload.employee_id and role_matches(user.role, HR)))
    if not person.active:
        e.fail("Your employee profile is inactive", 409)
    values = payload.model_dump(exclude={"employee_id"})
    return save(db, user, h.StaffService(**scope(user, person), employee_id=person.id, **values), "hr_service_submit")


@router.post("/services/{record_id}/decision")
def service_decision(record_id: int, payload: s.ServiceDecision, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = row_for(db, user, h.StaffService, record_id, True)
    person = e.reference(db, user, m.Employee, row.employee_id)
    if payload.status == "Cancelled" and person.user_id == user.id:
        if row.status not in {"Submitted", "In Review"}:
            e.fail("Only a pending request can be withdrawn", 409)
    else:
        e.permit_role(user, HR_MANAGERS)
        if user.id in {row.created_by, person.user_id}:
            e.fail("Another HR manager must decide your request", 403)
        allowed = {"Submitted": {"In Review", "Approved", "Rejected"}, "In Review": {"Approved", "Rejected"}, "Approved": {"Completed"}}
        if payload.status not in allowed.get(row.status, set()):
            e.fail("This service request cannot make that transition", 409)
    row.status, row.response, row.decided_by = payload.status, payload.response, user.id
    return save(db, user, row, "hr_service_decision", ["status", "response"])


@router.get("/work")
def work_items(kind: str | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, HR)
    stmt = scoped(db, user, h.HRWorkItem)
    if kind:
        stmt = stmt.where(h.HRWorkItem.kind == kind)
    names = {x.id: x.name for x in db.scalars(scoped(db, user, m.Employee))}
    return [{**serialize(x), "employee_name": names.get(x.employee_id)} for x in db.scalars(stmt.order_by(h.HRWorkItem.id.desc()).limit(300))]


@router.post("/work", status_code=201)
def create_work(payload: s.WorkInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, HR)
    region = e.s.REGIONS[0]
    if payload.employee_id:
        person = employee(db, user, payload.employee_id, manage=True)
        region = person.region
    if payload.assigned_to:
        target = e.reference(db, user, User, payload.assigned_to)
        if not target.is_active or not role_matches(target.role, HR):
            e.fail("Assign HR work to an active HR colleague")
    return save(db, user, h.HRWorkItem(tenant_id=e.tenant(db, user), region=region, created_by=user.id, **payload.model_dump()), "hr_work_create")


@router.put("/work/{record_id}")
def edit_work(record_id: int, payload: s.WorkInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, HR)
    row = row_for(db, user, h.HRWorkItem, record_id, True)
    if row.status in {"Completed", "Cancelled", "Hired", "Rejected"} or payload.kind != row.kind or payload.employee_id != row.employee_id:
        e.fail("Closed HR records and their subjects cannot be rewritten", 409)
    if payload.assigned_to:
        target = e.reference(db, user, User, payload.assigned_to)
        if not target.is_active or not role_matches(target.role, HR):
            e.fail("Assign HR work to an active HR colleague")
    for key, value in payload.model_dump().items():
        setattr(row, key, value)
    return save(db, user, row, fields=list(s.WorkInput.model_fields))


@router.post("/work/{record_id}/status")
def work_status(record_id: int, payload: s.WorkTransition, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, HR)
    row = row_for(db, user, h.HRWorkItem, record_id, True)
    stages = ["Draft", "Open", "Shortlisted", "Interview", "Offered", "Hired"] if row.kind == "Recruitment" else ["Draft", "Open", "In Progress", "Completed"]
    if row.status in {"Completed", "Hired", "Rejected", "Cancelled"} or payload.status not in set(stages) | {"Cancelled", "Rejected"}:
        e.fail("Invalid or closed HR workflow transition", 409)
    if payload.status in stages and stages.index(payload.status) != stages.index(row.status) + 1:
        e.fail("Complete the preceding HR workflow step first", 409)
    if row.kind in {"Offboarding", "Disciplinary"} and payload.status == "Completed":
        e.permit_role(user, HR_MANAGERS)
        person = employee(db, user, row.employee_id, manage=True, lock=True)
        if user.id in {row.created_by, person.user_id}:
            e.fail("An independent HR manager must complete this record", 403)
        checklist = row.details.get("checklist", [])
        if not checklist or any(not x.get("done") for x in checklist):
            e.fail("Complete the clearance checklist before closure")
        if row.kind == "Offboarding":
            target = e.reference(db, user, User, person.user_id)
            if target.role == "admin" and user.role != "admin":
                e.fail("An administrator must offboard an administrator", 403)
            if not row.due_on or row.due_on > e.business_day():
                e.fail("Offboarding completes on or after the recorded exit date")
            person.active, target.is_active = False, False
    row.status = payload.status
    row.details = {**row.details, "last_transition_note": payload.note}
    return save(db, user, row, "hr_work_transition", ["status"])


@router.get("/attendance")
def attendance(month: date | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, HR)
    start = (month or e.business_day()).replace(day=1)
    end = start.replace(day=calendar.monthrange(start.year, start.month)[1])
    names = {x.id: x.name for x in db.scalars(scoped(db, user, m.Employee))}
    return [{**serialize(x), "employee_name": names.get(x.employee_id)} for x in db.scalars(scoped(db, user, h.StaffAttendance).where(h.StaffAttendance.work_date.between(start, end)).order_by(h.StaffAttendance.work_date.desc()).limit(5000))]


@router.put("/attendance")
def record_attendance(payload: s.AttendanceInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    person = employee(db, user, payload.employee_id, manage=True)
    if payload.work_date > e.business_day():
        e.fail("Attendance cannot be recorded in the future")
    row = db.scalar(scoped(db, user, h.StaffAttendance).where(h.StaffAttendance.employee_id == person.id, h.StaffAttendance.work_date == payload.work_date).with_for_update())
    if row is None:
        row = h.StaffAttendance(**scope(user, person))
    for key, value in payload.model_dump().items():
        setattr(row, key, value)
    return save(db, user, row, "hr_attendance_correction", ["check_in", "check_out", "status", "note"])


@router.post("/clock/{action}")
def clock(action: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if action not in {"in", "out"}:
        e.fail("Choose clock in or clock out")
    person = employee(db, user, lock=True)
    if not person.active:
        e.fail("Employee profile is inactive", 409)
    today = e.business_day()
    row = db.scalar(scoped(db, user, h.StaffAttendance).where(h.StaffAttendance.employee_id == person.id, h.StaffAttendance.work_date == today).with_for_update())
    if action == "in":
        if row is not None:
            e.fail("Attendance is already recorded for today", 409)
        row = h.StaffAttendance(**scope(user, person), employee_id=person.id, work_date=today, check_in=e.now(), status="Present")
    else:
        if row is None or row.check_in is None or row.check_out is not None:
            e.fail("An open clock-in is required", 409)
        row.check_out = e.now()
    return save(db, user, row, "hr_clock_" + action)


@router.get("/notices")
def notices(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, HR)
    counts = dict(db.execute(select(h.NoticeAcknowledgement.notice_id, func.count()).where(h.NoticeAcknowledgement.tenant_id == e.tenant(db, user)).group_by(h.NoticeAcknowledgement.notice_id)).all())
    return [{**serialize(x), "acknowledged": counts.get(x.id, 0)} for x in db.scalars(scoped(db, user, h.StaffNotice).order_by(h.StaffNotice.id.desc()).limit(100))]


@router.post("/notices", status_code=201)
def publish_notice(payload: s.NoticeInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, HR)
    return save(db, user, h.StaffNotice(tenant_id=e.tenant(db, user), region=e.s.REGIONS[0], created_by=user.id, **payload.model_dump()), "hr_notice_create")


@router.post("/notices/{record_id}/acknowledge")
def acknowledge(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = row_for(db, user, h.StaffNotice, record_id)
    if not row.published or row.expires_on and row.expires_on < e.business_day():
        e.fail("Notice is not available", 404)
    person = db.scalar(scoped(db, user, m.Employee).where(m.Employee.user_id == user.id, m.Employee.active.is_(True)).with_for_update())
    if person is None:
        e.fail("An active employee profile is required", 403)
    old = db.scalar(scoped(db, user, h.NoticeAcknowledgement).where(h.NoticeAcknowledgement.notice_id == record_id, h.NoticeAcknowledgement.user_id == user.id))
    if old is None:
        db.add(h.NoticeAcknowledgement(tenant_id=person.tenant_id, notice_id=row.id, user_id=user.id))
        log_audit(db, user, "hr_notice_acknowledge", "erp_hr_notices", row.id)
        db.commit()
    return {"acknowledged": True}


@router.post("/documents/{employee_id}", status_code=201)
def add_document(employee_id: int, title: str = Form(..., min_length=3, max_length=180), employee_visible: bool = Form(True), file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    person = own_or_hr(db, user, employee_id)
    payload = file.file.read(5 * 1024 * 1024 + 1)
    name = PurePath(file.filename or "document").name.replace("\\", "_").replace('"', "_")[:180]
    if not payload or len(payload) > 5 * 1024 * 1024:
        e.fail("Choose a file up to 5 MB")
    kind = "application/pdf" if payload.startswith(b"%PDF-") else "image/png" if payload.startswith(b"\x89PNG\r\n\x1a\n") else "image/jpeg" if payload.startswith(b"\xff\xd8\xff") else None
    if kind is None:
        e.fail("Choose a PDF, PNG or JPEG document")
    if not role_matches(user.role, HR):
        employee_visible = True
    return save(db, user, h.StaffDocument(**scope(user, person), employee_id=person.id, title=title, filename=name, content_type=kind, data=payload, employee_visible=employee_visible), "hr_document_upload")


@router.get("/documents/{record_id}/download")
def document(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = row_for(db, user, h.StaffDocument, record_id)
    own_or_hr(db, user, row.employee_id)
    if not row.employee_visible and not role_matches(user.role, HR):
        e.fail("Document not available", 404)
    log_audit(db, user, "hr_document_download", row.__tablename__, row.id)
    db.commit()
    return Response(row.data, media_type=row.content_type, headers={"Cache-Control": "no-store", "Content-Disposition": "attachment; filename*=UTF-8''" + __import__('urllib.parse', fromlist=['quote']).quote(row.filename), "X-Content-Type-Options": "nosniff"})


@router.get("/salary-structures")
def salaries(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, PAYROLL)
    names = {x.id: x.name for x in db.scalars(scoped(db, user, m.Employee))}
    return [{**serialize(x), "employee_name": names.get(x.employee_id)} for x in db.scalars(scoped(db, user, h.SalaryStructure).order_by(h.SalaryStructure.effective_from.desc()).limit(1000))]


@router.get("/payroll-options")
def payroll_options(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, PAYROLL)
    return [{"id": x.id, "name": x.name, "region": x.region} for x in db.scalars(scoped(db, user, m.Employee).where(m.Employee.active.is_(True)).order_by(m.Employee.name))]


@router.get("/documents")
def staff_documents(employee_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    person = employee(db, user, employee_id, manage=True)
    return [dict(x._mapping) for x in db.execute(select(h.StaffDocument.id, h.StaffDocument.title, h.StaffDocument.filename, h.StaffDocument.employee_visible, h.StaffDocument.created_at).where(h.StaffDocument.tenant_id == person.tenant_id, h.StaffDocument.employee_id == person.id))]


@router.post("/notices/{record_id}/retire")
def retire_notice(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, HR)
    row = row_for(db, user, h.StaffNotice, record_id, True)
    row.expires_on = e.business_day() - timedelta(days=1)
    return save(db, user, row, "hr_notice_retire", ["expires_on"])


@router.post("/salary-structures", status_code=201)
def salary(payload: s.SalaryInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, HR_MANAGERS)
    person = employee(db, user, payload.employee_id, manage=True, lock=True)
    end = payload.effective_until or date.max
    if db.scalar(scoped(db, user, h.SalaryStructure).where(h.SalaryStructure.employee_id == person.id, h.SalaryStructure.effective_from <= end, or_(h.SalaryStructure.effective_until.is_(None), h.SalaryStructure.effective_until >= payload.effective_from))):
        e.fail("Salary assignment dates overlap. End the previous assignment first.", 409)
    values = payload.model_dump(mode="json", exclude={"employee_id", "effective_from", "effective_until"})
    return save(db, user, h.SalaryStructure(**scope(user, person), employee_id=person.id, effective_from=payload.effective_from, effective_until=payload.effective_until, values=values), "hr_salary_assign")


@router.post("/salary-structures/{record_id}/end")
def end_salary(record_id: int, ends_on: date, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, HR_MANAGERS)
    row = row_for(db, user, h.SalaryStructure, record_id, True)
    if ends_on < row.effective_from:
        e.fail("End date cannot precede start")
    if db.scalar(select(h.PayrollLine.id).join(h.PayrollRun, h.PayrollRun.id == h.PayrollLine.run_id).where(h.PayrollLine.tenant_id == row.tenant_id, h.PayrollLine.salary_structure_id == row.id, h.PayrollRun.period > ends_on, h.PayrollRun.status.in_(PAID))):
        e.fail("Approved payroll already uses this salary beyond the proposed end date", 409)
    row.effective_until = ends_on
    return save(db, user, row, "hr_salary_end", ["effective_until"])


@router.get("/payroll-rules")
def payroll_rules(period: date | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, PAYROLL)
    try:
        return payroll.rules(period or e.business_day())
    except ValueError as error:
        e.fail(str(error))


@router.post("/payroll-preview")
def preview_salary(payload: payroll.PayInput, period: date, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, PAYROLL)
    try:
        return payroll.calculate(period, payload)
    except ValueError as error:
        e.fail(str(error))


@router.get("/payroll")
def payroll_runs(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, PAYROLL)
    runs = list(db.scalars(scoped(db, user, h.PayrollRun).order_by(h.PayrollRun.period.desc()).limit(36)))
    totals = {}
    for line in db.scalars(scoped(db, user, h.PayrollLine).where(h.PayrollLine.run_id.in_([x.id for x in runs]))):
        row = totals.setdefault(line.run_id, {"employees": 0, "net_pay": Decimal(0), "employer_cost": Decimal(0)})
        row["employees"] += 1
        row["net_pay"] += Decimal(line.snapshot["net_pay"])
        row["employer_cost"] += Decimal(line.snapshot["employer_cost"])
    return [{**serialize(x), **totals.get(x.id, {})} for x in runs]


@router.post("/payroll", status_code=201)
def create_payroll(payload: s.PayrollInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, HR_MANAGERS)
    period = payload.period.replace(day=1)
    if payload.period.day != 1 or len(set(payload.employee_ids)) != len(payload.employee_ids):
        e.fail("Choose a month start and distinct employees")
    run = db.scalar(scoped(db, user, h.PayrollRun).where(h.PayrollRun.period == period).with_for_update())
    if run is not None and run.status != "Draft":
        e.fail("Only a draft payroll can be recalculated", 409)
    snapshots = []
    for employee_id in payload.employee_ids:
        person = employee(db, user, employee_id, manage=True)
        if not person.active:
            e.fail("Payroll contains an inactive employee")
        assignment = db.scalar(scoped(db, user, h.SalaryStructure).where(h.SalaryStructure.employee_id == person.id, h.SalaryStructure.effective_from <= period, or_(h.SalaryStructure.effective_until.is_(None), h.SalaryStructure.effective_until >= period)).order_by(h.SalaryStructure.effective_from.desc()))
        if assignment is None:
            e.fail(f"Set an effective salary structure for employee #{person.id}")
        try:
            result = payroll.calculate(period, payroll.PayInput(**assignment.values))
        except ValueError as error:
            e.fail(f"Employee #{person.id}: {error}")
        profile = personnel_details(db, user, person.id)
        result["employee"] = {"id": person.id, "user_id": person.user_id, "name": person.name, "region": person.region, **{key: profile.get(key, "") for key in ["employee_number", "kra_pin", "nssf_number", "sha_number", "bank_name", "bank_account"]}}
        snapshots.append((person.id, assignment.id, result))
    if run is None:
        run = h.PayrollRun(tenant_id=e.tenant(db, user), region=e.s.REGIONS[0], created_by=user.id, period=period)
        db.add(run)
        db.flush()
    else:
        db.execute(delete(h.PayrollLine).where(h.PayrollLine.tenant_id == run.tenant_id, h.PayrollLine.run_id == run.id))
        run.created_by = user.id
    for person_id, structure_id, snapshot in snapshots:
        db.add(h.PayrollLine(tenant_id=run.tenant_id, run_id=run.id, employee_id=person_id, salary_structure_id=structure_id, snapshot=snapshot))
    return save(db, user, run, "hr_payroll_calculate")


def run_detail(db, user, run):
    lines = list(db.scalars(scoped(db, user, h.PayrollLine).where(h.PayrollLine.run_id == run.id)))
    totals = {key: str(payroll.money(sum((Decimal(line.snapshot[key]) for line in lines), Decimal(0)))) for key in ["gross_cash", "paye", "nssf_employee", "nssf_employer", "shif", "ahl_employee", "ahl_employer", "nita_employer", "net_pay", "employer_cost"]}
    missing = [{"employee_id": line.employee_id, "fields": [key for key in ["kra_pin", "nssf_number", "sha_number"] if not line.snapshot["employee"].get(key)]} for line in lines]
    return {**serialize(run), "lines": [serialize(x) for x in lines], "totals": totals, "missing_identifiers": [x for x in missing if x["fields"]], "remittances": [serialize(x) for x in db.scalars(scoped(db, user, h.PayrollRemittance).where(h.PayrollRemittance.run_id == run.id))]}


@router.get("/payroll/{record_id}")
def get_payroll(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, PAYROLL)
    return run_detail(db, user, row_for(db, user, h.PayrollRun, record_id))


@router.post("/payroll/{record_id}/transition")
def transition_payroll(record_id: int, payload: s.PayrollTransition, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, PAYROLL)
    row = row_for(db, user, h.PayrollRun, record_id, True)
    detail = run_detail(db, user, row)
    if payload.action == "submit":
        e.permit_role(user, HR_MANAGERS)
        if row.status != "Draft" or not detail["lines"]:
            e.fail("Only a populated draft payroll can be submitted", 409)
        if detail["missing_identifiers"]:
            e.fail("Complete employee statutory identifiers and recalculate before submitting")
        row.status = "Pending Approval"
    elif payload.action in {"approve", "return"}:
        e.permit_role(user, {"admin", "finance", "hr_manager", "managing_director"})
        if row.status != "Pending Approval":
            e.fail("Payroll is not awaiting approval", 409)
        subjects = {line["snapshot"]["employee"]["user_id"] for line in detail["lines"]}
        if user.id == row.created_by or user.id in subjects:
            e.fail("Payroll needs an approver who neither prepared it nor receives pay in this run", 403)
        row.status = "Approved" if payload.action == "approve" else "Draft"
        row.approved_by = user.id if payload.action == "approve" else None
    else:
        e.permit_role(user, {"admin", "finance", "managing_director"})
        if row.status != "Approved" or not payload.paid_on or payload.paid_on > e.business_day() or not payload.payment_reference.strip():
            e.fail("An approved payroll, actual payment date and payment reference are required", 409)
        row.status, row.paid_on, row.payment_reference = "Paid", payload.paid_on, payload.payment_reference
    row.approval_note = payload.note
    return save(db, user, row, "hr_payroll_" + payload.action, ["status"])


@router.post("/payroll/{record_id}/remittances", status_code=201)
def remittance(record_id: int, payload: s.RemittanceInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, {"admin", "finance", "managing_director"})
    run = row_for(db, user, h.PayrollRun, record_id, True)
    if run.status not in PAID or payload.paid_on > e.business_day():
        e.fail("Only approved payroll can have an actual statutory remittance recorded", 409)
    if db.scalar(scoped(db, user, h.PayrollRemittance).where(h.PayrollRemittance.run_id == run.id, h.PayrollRemittance.kind == payload.kind)):
        e.fail("A remittance is already recorded for this payroll and liability", 409)
    totals = run_detail(db, user, run)["totals"]
    keys = {"PAYE": ["paye"], "NSSF": ["nssf_employee", "nssf_employer"], "SHIF": ["shif"], "AHL": ["ahl_employee", "ahl_employer"], "NITA": ["nita_employer"]}[payload.kind]
    amount = sum((Decimal(totals[key]) for key in keys), Decimal(0))
    return save(db, user, h.PayrollRemittance(tenant_id=run.tenant_id, region=run.region, created_by=user.id, run_id=run.id, amount=amount, **payload.model_dump()), "hr_statutory_remittance")


@router.get("/payroll/{record_id}/export")
def export_payroll(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e.permit_role(user, PAYROLL)
    run = row_for(db, user, h.PayrollRun, record_id)
    output = StringIO()
    columns = ["name", "employee_number", "kra_pin", "nssf_number", "sha_number", "gross_cash", "taxable_pay", "paye", "nssf_tier1", "nssf_tier2", "nssf_employer", "shif", "ahl_employee", "ahl_employer", "nita_employer", "net_pay", "employer_cost"]
    writer = csv.DictWriter(output, fieldnames=columns)
    writer.writeheader()
    for line in db.scalars(scoped(db, user, h.PayrollLine).where(h.PayrollLine.run_id == run.id)):
        values = {**line.snapshot, **line.snapshot["employee"]}
        writer.writerow({key: ("'" + str(values.get(key, "")) if str(values.get(key, "")).startswith(("=", "+", "-", "@")) else values.get(key, "")) for key in columns})
    log_audit(db, user, "hr_payroll_export", run.__tablename__, run.id)
    db.commit()
    return Response("\ufeff" + output.getvalue(), media_type="text/csv", headers={"Cache-Control": "no-store", "Content-Disposition": f'attachment; filename="payroll-{run.period}.csv"'})


@router.get("/payslips/{record_id}")
def payslip(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    line = row_for(db, user, h.PayrollLine, record_id)
    run = row_for(db, user, h.PayrollRun, line.run_id)
    if not role_matches(user.role, PAYROLL):
        employee(db, user, line.employee_id)
        if run.status not in PAID:
            e.fail("Payslip has not been approved", 404)
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen.canvas import Canvas
    output = BytesIO()
    page = Canvas(output, pagesize=A4)
    page.setTitle("Western Pumps payslip")
    page.setFont("Helvetica-Bold", 18)
    page.drawString(48, 790, "Western Pumps | Payslip")
    page.setFont("Helvetica", 11)
    y = 755
    values = line.snapshot
    fields = [("Employee", values["employee"]["name"]), ("Payroll month", str(run.period)[:7]), ("Status", run.status), ("Gross cash earnings", values["gross_cash"]), ("Non-cash taxable benefits", values["taxable_benefits"]), ("Taxable pay", values["taxable_pay"]), ("PAYE", values["paye"]), ("NSSF employee", values["nssf_employee"]), ("SHIF", values["shif"]), ("Affordable housing levy", values["ahl_employee"]), ("Registered pension", values["registered_pension"]), ("Post-retirement medical", values["post_retirement_medical"]), ("Other deductions", values["other_deductions"]), ("Reimbursements", values["reimbursements"]), ("Net pay (KES)", values["net_pay"]), ("Employer NSSF", values["nssf_employer"]), ("Employer housing levy", values["ahl_employer"]), ("Employer NITA", values["nita_employer"])]
    for label, value in fields:
        page.drawString(48, y, label)
        page.drawRightString(545, y, str(value)[:90])
        y -= 25
    page.setFont("Helvetica", 9)
    page.drawString(48, 100, "Calculated with " + values["rules"]["version"] + ". Salary payment and statutory remittances are tracked separately.")
    page.save()
    log_audit(db, user, "hr_payslip_download", line.__tablename__, line.id)
    db.commit()
    return Response(output.getvalue(), media_type="application/pdf", headers={"Cache-Control": "no-store", "Content-Disposition": f'attachment; filename="payslip-{run.period}-{line.employee_id}.pdf"'})
