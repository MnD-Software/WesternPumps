"""Work that needs attention now, worked out from live records.

Nothing is queued: an alert disappears when its cause is resolved. Keys are
stable, so a user's read mark survives until the situation changes."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app import erp_advanced_models as a, erp_models as m, erp_operations_models as o
from app import erp_approvals
from app.erp_labels import document_no, labels_for
from app.erp_reports import invoice_positions, local_day
from app.models import Part

LIMIT = 40  # per kind; the module itself lists everything
CRITICAL, WARNING, INFO = "critical", "warning", "info"
ORDER = {CRITICAL: 0, WARNING: 1, INFO: 2}


def collect(db, user, region=None, modules=None):
    """Alerts this user may see, most urgent first."""
    from app.erp_workspaces import workspace_of
    from app.routers import erp as e

    today, moment, found = e.business_day(), e.now(), []
    if user.role not in e.CENTRAL and not e.regions_for(db, user):
        return []

    def readable(kind):
        return user.role in e.READERS[kind][1] and (modules is None or kind in modules)

    def rows(kind, *where, order=None, limit=LIMIT):
        model = e.READERS[kind][0]
        stmt = e.query(db, user, model).where(*where)
        if region:
            stmt = stmt.where(model.region == region)
        return list(db.scalars(stmt.order_by(order if order is not None else model.id.desc()).limit(limit)))

    def add(kind, row, reason, severity, title, detail=""):
        found.append({"key": f"{reason}:{kind}:{row.id}", "severity": severity, "title": title, "detail": detail, "region": row.region,
                      "module": kind, "record_id": row.id, "workspace": workspace_of(user, kind), "document_no": document_no(row)})

    for kind in (*erp_approvals.MONETARY, *erp_approvals.SINGLE):
        if readable(kind):
            for row, _ in erp_approvals.decidable(db, user, kind, rows(kind, e.READERS[kind][0].status.in_(erp_approvals.PENDING))):
                add(kind, row, f"approve-{row.status.lower().replace(' ', '-')}", WARNING, f"{document_no(row)} needs your decision",
                    getattr(row, "title", None) or getattr(row, "description", None) or getattr(row, "reason", None) or "")

    if readable("invoices") and user.role in e.FINANCE | {"managing_director", "manager"}:
        overdue = rows("invoices", m.Invoice.due_on < today, order=m.Invoice.due_on, limit=500)
        positions = invoice_positions(db, overdue)
        overdue = [x for x in overdue if positions[x.id][3] > 0][:LIMIT]
        customers = labels_for(db, {"customers": {x.customer_id for x in overdue}})["customers"]
        for x in overdue:
            days = (today - x.due_on).days
            add("invoices", x, "overdue", CRITICAL if days > 60 else WARNING, f"{document_no(x)} is {days} days overdue",
                f"{customers.get(x.customer_id, 'Customer')} owes KES {positions[x.id][3]:,.2f}")

    if readable("milestones") and user.role in e.FINANCE:
        for x in rows("milestones", m.Milestone.completed.is_(True), ~m.Milestone.id.in_(select(m.Invoice.milestone_id))):
            add("milestones", x, "unbilled", WARNING, f"{x.title} is complete and not invoiced", f"KES {x.amount:,.2f}")

    if readable("supplier-bills") and user.role in e.FINANCE:
        for x in rows("supplier-bills", m.SupplierBill.status == "Matched", m.SupplierBill.created_by != user.id):
            add("supplier-bills", x, "release", INFO, f"Supplier invoice {x.reference} is matched", f"KES {x.total:,.2f} awaits payment release")

    if readable("dispatches"):
        waiting = rows("dispatches", m.SparesDispatch.status == "Pending Clearance")
        policies = {x.id: x for x in db.scalars(select(m.SparesPolicy).where(m.SparesPolicy.id.in_({x.policy_id for x in waiting})))} if waiting else {}
        names = labels_for(db, {"erp_spares_policies": set(policies)})["erp_spares_policies"]
        from app.erp_stock import warehouse_on_hand
        for x in waiting:
            policy = policies.get(x.policy_id)
            part = db.get(Part, policy.part_id) if policy else None
            short = part is not None and warehouse_on_hand(db, part) < x.quantity
            add("dispatches", x, "short" if short else "depleted", CRITICAL if short else WARNING,
                f"{names.get(x.policy_id, 'Regional spare')} is depleted",
                f"{x.quantity} needed from Juja" + (", but Juja does not hold enough" if short else ""))

    if readable("projects"):
        for x in rows("projects", m.Project.status == "Not Attended", m.Project.scheduled_start < moment, order=m.Project.scheduled_start):
            days = (today - local_day(x.scheduled_start)).days
            add("projects", x, "unattended", CRITICAL if days > 2 else WARNING, f"{x.title} has not been attended",
                f"Scheduled for {local_day(x.scheduled_start):%d %b %Y}")

    if readable("certifications"):
        certificates = rows("certifications", m.Certification.expires_on <= today + timedelta(days=30),
                            m.Certification.employee_id.in_(select(m.Employee.id).where(m.Employee.active.is_(True))), order=m.Certification.expires_on)
        people = labels_for(db, {"erp_employees": {x.employee_id for x in certificates}})["erp_employees"]
        for x in certificates:
            expired = x.expires_on < today
            add("certifications", x, "expired" if expired else "expiring", CRITICAL if expired else WARNING,
                f"{people.get(x.employee_id, 'Employee')}: {x.title}", f"{'Expired' if expired else 'Expires'} {x.expires_on:%d %b %Y}")

    if readable("service-visits"):
        visits = rows("service-visits", a.ServiceVisit.status == "Scheduled", a.ServiceVisit.due_on <= today + timedelta(days=14), order=a.ServiceVisit.due_on)
        assets = labels_for(db, {"erp_installed_assets": {x.asset_id for x in visits}})["erp_installed_assets"]
        for x in visits:
            late = x.due_on < today
            add("service-visits", x, "late" if late else "due", WARNING if late else INFO, f"AMC visit for {assets.get(x.asset_id, 'asset')}",
                f"{'Overdue since' if late else 'Due'} {x.due_on:%d %b %Y}")

    if readable("service-tickets"):
        for x in rows("service-tickets", m.ServiceTicket.status == "Open", m.ServiceTicket.due_at.is_not(None), m.ServiceTicket.due_at < moment, order=m.ServiceTicket.due_at):
            add("service-tickets", x, "sla", CRITICAL, f"{document_no(x)} is past its response time", x.description[:120])

    if readable("assets") and user.role in e.SALES | {"projects"}:
        for x in rows("assets", m.InstalledAsset.warranty_until >= today, m.InstalledAsset.warranty_until <= today + timedelta(days=30), order=m.InstalledAsset.warranty_until):
            add("assets", x, "warranty", INFO, f"Warranty ends soon for {x.serial_number}", f"{x.warranty_until:%d %b %Y}")

    if readable("contract-terms"):
        ending = rows("contract-terms", a.ContractTerms.ends_on <= today + timedelta(days=60),
                      a.ContractTerms.contract_id.in_(select(m.Contract.id).where(m.Contract.status == "Active")), order=a.ContractTerms.ends_on)
        contracts = {x.id: x for x in db.scalars(select(m.Contract).where(m.Contract.id.in_({x.contract_id for x in ending})))} if ending else {}
        for x in ending:
            if x.contract_id in contracts:
                over = x.ends_on < today
                add("contracts", contracts[x.contract_id], "ended" if over else "ending", WARNING, f"{contracts[x.contract_id].title} contract {'has ended' if over else 'is ending'}",
                    f"Term {'ended' if over else 'ends'} {x.ends_on:%d %b %Y}")

    if readable("leads"):
        for x in rows("leads", m.Lead.follow_up_on <= today, m.Lead.stage.in_(["Lead", "Qualified", "Surveyed"]), order=m.Lead.follow_up_on):
            add("leads", x, "follow-up", INFO, f"Follow up {x.title}", f"Planned for {x.follow_up_on:%d %b %Y}")
        for x in rows("quotations", m.Quotation.status == "Approved"):
            add("quotations", x, "convert", INFO, f"{document_no(x)} is approved", "Attach the signed agreement and create the contract")

    if readable("gate-exceptions"):
        for x in rows("gate-exceptions", o.GateException.status == "Open"):
            add("gate-exceptions", x, "open", WARNING, f"Gate exception: {x.category}", x.description[:120])

    if readable("incidents") and user.role in {"admin", "hsseq", "manager"}:
        for x in rows("incidents", m.Incident.status == "Open"):
            add("incidents", x, "open", CRITICAL if x.severity == "High" else WARNING, f"{x.severity} severity incident is open", x.description[:120])

    if user.role in {"technician", "lead_technician"} and readable("permits"):
        recent = moment - timedelta(days=2)
        for x in rows("permits", m.Permit.status.in_(["Approved", "Rejected"]), m.Permit.updated_at >= recent, m.Permit.valid_until >= moment):
            add("permits", x, x.status.lower(), INFO if x.status == "Approved" else WARNING, f"Your permit {document_no(x)} was {x.status.lower()}", "")

    tasks = db.scalars(select(a.RecordAssignment).where(a.RecordAssignment.tenant_id == e.tenant(db, user), a.RecordAssignment.assigned_to == user.id,
                                                         a.RecordAssignment.status == "Open").order_by(a.RecordAssignment.due_on).limit(LIMIT))
    for x in tasks:
        if x.entity_type in e.READERS and (modules is None or x.entity_type in modules) and (not region or x.region == region):
            late = x.due_on < today
            found.append({"key": f"task{'-late' if late else ''}:{x.entity_type}:{x.id}", "severity": WARNING if late else INFO, "title": x.note[:120],
                          "detail": f"Assigned to you, due {x.due_on:%d %b %Y}", "region": x.region, "module": x.entity_type, "record_id": x.entity_id,
                          "workspace": workspace_of(user, x.entity_type), "document_no": None})
    return sorted(found, key=lambda x: ORDER[x["severity"]])


def with_read_state(db, user, alerts):
    read = set(db.scalars(select(o.NotificationRead.alert_key).where(o.NotificationRead.user_id == user.id)))
    return [{**x, "read": x["key"] in read} for x in alerts]


def mark_read(db, user, tenant_id, keys):
    known = set(db.scalars(select(o.NotificationRead.alert_key).where(o.NotificationRead.user_id == user.id)))
    for key in dict.fromkeys(keys):
        if key not in known:
            db.add(o.NotificationRead(tenant_id=tenant_id, user_id=user.id, alert_key=key))
    # Marks for resolved work are not needed for ever.
    cutoff = datetime.now(timezone.utc) - timedelta(days=180)
    for old in db.scalars(select(o.NotificationRead).where(o.NotificationRead.user_id == user.id, o.NotificationRead.created_at < cutoff)):
        db.delete(old)
    db.commit()
