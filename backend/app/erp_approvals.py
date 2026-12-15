"""One approval engine for every monetary decision.

A chain is an ordered list of steps. A step applies when the amount reaches its
minimum. With no rules saved for a module the default chain is Finance, then the
Managing Director at or above the configured threshold."""
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import select

from app import erp_advanced_models as a, erp_models as m
from app.erp_operations_models import ApprovalDecision, ApprovalRule
from app.access_roles import role_matches, expand_roles
from app.models import PurchaseOrderLine

PENDING = {"Pending Approval", "Pending Director"}
MONETARY = {"quotations": m.Quotation, "requisitions": m.Requisition, "amendments": a.ContractAmendment, "expenses": m.Expense}
LABELS = {"quotations": "Quotations", "requisitions": "Purchase requisitions", "amendments": "Contract amendments", "expenses": "Expense claims"}
# Roles that can read the record, so an approver can always see what they approve.
APPROVER_ROLES = {
    "quotations": ["finance", "manager", "regional_manager", "managing_director"],
    "requisitions": ["finance", "managing_director"],
    "amendments": ["finance", "manager", "regional_manager", "managing_director"],
    "expenses": ["projects", "manager", "finance", "managing_director"],
}
# HR and safety decisions have one step but belong in the same ledger.
SINGLE = {"hr-requests": "hr_manager", "permits": "hsseq"}
OVERSPEND_STEP = 99


@dataclass(frozen=True)
class Step:
    step: int
    role: str
    minimum: Decimal


def saved_rules(db, tenant_id, kind):
    return [Step(x.step, x.role, Decimal(x.minimum_amount)) for x in db.scalars(select(ApprovalRule).where(
        ApprovalRule.tenant_id == tenant_id, ApprovalRule.kind == kind).order_by(ApprovalRule.step))]


def chain(db, tenant_id, kind):
    rules = saved_rules(db, tenant_id, kind)
    if rules:
        return rules
    config = db.get(m.ErpSettings, tenant_id)
    steps = [Step(1, "finance", Decimal(0))]
    if config:
        steps.append(Step(2, "managing_director", Decimal(config.director_threshold)))
    return steps


def amounts(db, kind, rows):
    """The value each record asks approval for, or None where money is not the question."""
    if kind in SINGLE:
        return {x.id: None for x in rows}
    if kind != "requisitions":
        field = {"quotations": "total", "amendments": "revised_value", "expenses": "amount"}[kind]
        return {x.id: Decimal(getattr(x, field)) for x in rows}
    orders = {x.purchase_order_id: Decimal(0) for x in rows if x.purchase_order_id}
    for line in db.scalars(select(PurchaseOrderLine).where(PurchaseOrderLine.purchase_order_id.in_(orders))) if orders else []:
        orders[line.purchase_order_id] += Decimal(line.unit_cost or 0) * line.ordered_quantity
    return {x.id: orders.get(x.purchase_order_id, Decimal(0)) for x in rows}


def amount_of(db, kind, row):
    return amounts(db, kind, [row])[row.id]


def decisions(db, kind, row):
    return list(db.scalars(select(ApprovalDecision).where(ApprovalDecision.tenant_id == row.tenant_id,
        ApprovalDecision.entity_type == kind, ApprovalDecision.entity_id == row.id).order_by(ApprovalDecision.step)))


@dataclass(frozen=True)
class Waiting:
    """The step a pending record is on, and who has already signed or is its subject."""
    step: Step
    amount: Decimal | None
    signed: frozenset
    subject: int | None


def subjects(db, kind, rows):
    """The person a record is about, who cannot approve it."""
    if kind == "permits":
        return {x.id: x.technician_id for x in rows}
    if kind == "hr-requests":
        people = dict(db.execute(select(m.Employee.id, m.Employee.user_id).where(m.Employee.id.in_({x.employee_id for x in rows}))).all())
        return {x.id: people.get(x.employee_id) for x in rows}
    return {}


def waiting(db, kind, rows):
    """What each pending record is waiting for. One query per table, whatever the number of rows."""
    rows = [x for x in rows if x.status in PENDING]
    if not rows:
        return {}
    tenant_id = rows[0].tenant_id
    steps = [Step(1, SINGLE[kind], Decimal(0))] if kind in SINGLE else chain(db, tenant_id, kind)
    values, about, made = amounts(db, kind, rows), subjects(db, kind, rows), defaultdict(list)
    for x in db.scalars(select(ApprovalDecision).where(ApprovalDecision.tenant_id == tenant_id, ApprovalDecision.entity_type == kind,
                                                       ApprovalDecision.entity_id.in_([x.id for x in rows]))):
        made[x.entity_id].append(x)
    result = {}
    for row in rows:
        done, value = {x.step for x in made[row.id]}, values[row.id]
        # Every configured step has signed, but an overspend still needs the Director.
        step = next((x for x in steps if x.step not in done and (value is None or value >= x.minimum)), Step(OVERSPEND_STEP, "managing_director", Decimal(0)))
        result[row.id] = Waiting(step, value, frozenset(x.created_by for x in made[row.id]), about.get(row.id))
    return result


def authorize(db, user, kind, row):
    """Return the step this user may decide now, or refuse."""
    if row.status not in PENDING:
        raise HTTPException(409, "This record is not awaiting approval")
    wait = waiting(db, kind, [row])[row.id]
    if not role_matches(user.role, {wait.step.role, "admin"}):
        raise HTTPException(403, f"This step needs {wait.step.role.replace('_', ' ')} approval")
    if row.created_by == user.id:
        raise HTTPException(403, "Approval requires someone other than the person who created the record")
    if user.id in wait.signed:
        raise HTTPException(403, "Each approval step requires a different person")
    return wait.step


def record(db, user, kind, row, step, payload, amount=None, force_director=False):
    """Store the decision and move the record to its next status."""
    amount = amount_of(db, kind, row) if amount is None and kind in MONETARY else amount
    db.add(ApprovalDecision(tenant_id=row.tenant_id, region=row.region, created_by=user.id, entity_type=kind,
        entity_id=row.id, step=step.step, role=step.role, approved=payload.approve, amount=amount, reason=payload.reason))
    row.approved_by = user.id
    if not payload.approve:
        row.status = "Rejected"
        return row.status
    if kind in MONETARY:
        done = {x.step for x in decisions(db, kind, row)} | {step.step}
        steps = chain(db, row.tenant_id, kind)
        pending = [x for x in steps if x.step not in done and amount >= x.minimum]
        director_signed = any(x.role == "managing_director" and x.step in done for x in steps) or step.step == OVERSPEND_STEP
        if not pending and force_director and not director_signed:
            pending = [Step(OVERSPEND_STEP, "managing_director", Decimal(0))]
        if pending:
            row.status = "Pending Director" if pending[0].role == "managing_director" else "Pending Approval"
            return row.status
    row.status = "Approved"
    return row.status


def approvers(kind):
    """Roles that can hold a step for this module."""
    return expand_roles({"admin", SINGLE[kind]} if kind in SINGLE else {"admin", *APPROVER_ROLES[kind]})


def record_single(db, user, kind, row, payload, amount=None):
    return record(db, user, kind, row, Step(1, SINGLE[kind], Decimal(0)), payload, amount)


def required_role(db, kind, row):
    wait = waiting(db, kind, [row]).get(row.id)
    return wait.step.role if wait else None


def decidable(db, user, kind, rows):
    """The records this user may decide now, each with what it is waiting for."""
    found = waiting(db, kind, rows)
    return [(row, found[row.id]) for row in rows if row.id in found and role_matches(user.role, {found[row.id].step.role, "admin"})
            and user.id not in {row.created_by, found[row.id].subject, *found[row.id].signed}]


def can_decide(db, user, kind, row):
    return bool(decidable(db, user, kind, [row]))
