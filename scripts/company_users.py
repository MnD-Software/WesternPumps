"""Apply an owner-supplied private login roster to a company seed.

Roster values and initial passwords are runtime inputs, never bundled seed data.
Existing active users retain their passwords and all document/assignment IDs.
"""
import csv
from pathlib import Path

from sqlalchemy import select


def apply_company_users(session, roster, initial_password=None):
    from app.audit import log_audit
    from app.models import User, TechnicianZoneAssignment
    from app.erp_models import Employee
    from app.routers.imports import _clean_person_name, canonical_region
    from app.security import get_password_hash

    allowed_roles = {"technician", "lead_technician", "hr_officer", "hr_manager", "managing_director", "hr_director"}
    with Path(roster).open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise ValueError("The private user roster is empty")
    emails = set()
    for row in rows:
        row["login"] = row.get("login", "").strip().lower()
        row["name"] = row.get("name", "").strip()
        if not row["name"] or "@" not in row["login"] or row.get("role") not in allowed_roles:
            raise ValueError("A roster row has a missing name/login or unsupported role")
        if row["login"] in emails:
            raise ValueError("The private user roster contains duplicate logins")
        emails.add(row["login"])
    normalize = lambda value: _clean_person_name(value or "").casefold()
    changed, disabled = 0, 0
    with session() as db:
        actor = db.scalar(select(User).where(User.email == "admin@demo.example.com", User.role == "admin", User.is_active.is_(True)))
        if actor is None:
            raise ValueError("An active company-review administrator is required")
        tid = actor.tenant_id
        users = list(db.scalars(select(User).where(User.tenant_id == tid)))
        claimed = set()
        for row in rows:
            role, email, name = row["role"], row["login"], row["name"]
            user = db.scalar(select(User).where(User.email == email))
            if user is None:
                matches = [u for u in users if normalize(u.full_name) == normalize(name)]
                if len(matches) > 1:
                    raise ValueError("The roster name matches multiple existing users")
                user = matches[0] if matches else None
            if user is not None and (user.tenant_id != tid or user.role != role and not (user.role in {"hr_officer", "hr_manager"} and role == "hr_director")):
                raise ValueError("A roster identity conflicts with another tenant or role")
            if user is not None and user.id in claimed:
                raise ValueError("Two roster rows resolve to the same account")
            regions = []
            if role in {"technician", "lead_technician"}:
                if user is None:
                    raise ValueError("Import technician zoning before applying the user roster")
                zones = list(db.scalars(select(TechnicianZoneAssignment).where(TechnicianZoneAssignment.tenant_id == tid, TechnicianZoneAssignment.user_id == user.id)))
                mapped = {canonical_region(z.region_label) for z in zones}
                if not zones or None in mapped:
                    raise ValueError("A roster technician needs valid source-backed assignments")
                regions = sorted(mapped)
                if row.get("stations") and int(row["stations"]) != len(zones):
                    raise ValueError("Roster station count differs from imported assignments")
                if row.get("regions") and set(row["regions"].split("; ")) != set(regions):
                    raise ValueError("Roster regions differ from imported assignments")
            activate = user is None or not user.is_active
            if activate and not initial_password:
                raise ValueError("Set COMPANY_USER_INITIAL_PASSWORD to activate new company accounts")
            before = None if user is None else (user.email, user.full_name, user.is_active, user.region, user.role)
            if user is None:
                user = User(tenant_id=tid, email=email, full_name=name, role=role)
                db.add(user)
            user.email, user.full_name, user.is_active, user.role = email, name, True, role
            if activate:
                user.password_hash = get_password_hash(initial_password)
                user.must_change_password = True
            if regions:
                user.region = regions[0] if len(regions) == 1 else None
            db.flush()
            claimed.add(user.id)
            employee = db.scalar(select(Employee).where(Employee.tenant_id == tid, Employee.user_id == user.id))
            employee_changed = employee is not None and (employee.name != name or not employee.active)
            if employee is None:
                # A linked profile enables employee services. Entitlements and pay
                # still need approved company inputs; zero does not allocate leave.
                employee = Employee(tenant_id=tid, region=user.region or "Nairobi Kiambu", created_by=actor.id,
                                    user_id=user.id, name=name, job_title="Technician" if role in {"technician", "lead_technician"} else "HR & Administration" if role.startswith("hr_") else "Managing Director",
                                    emergency_contact="", leave_balance=0, active=True)
                db.add(employee)
                employee_changed = True
            if employee is not None:
                employee.name, employee.active = name, True
            if before != (user.email, user.full_name, user.is_active, user.region, user.role) or employee_changed:
                changed += 1
                log_audit(db, actor, "company_roster", "user", user.id, {"source": Path(roster).name, "role": role})
        covered = {row["role"] for row in rows}
        if covered & {"technician", "lead_technician"}:
            covered |= {"technician", "lead_technician"}
        if covered & {"hr_officer", "hr_manager", "hr_director"}:
            covered |= {"hr_officer", "hr_manager"}
        for user in users:
            if user.id not in claimed and user.role in covered and user.email.endswith("@demo.example.com") and user.is_active:
                user.is_active = False
                disabled += 1
                log_audit(db, actor, "company_roster_review_disabled", "user", user.id)
        db.commit()
    return {"accounts": len(rows), "updated": changed, "review_accounts_disabled": disabled}
