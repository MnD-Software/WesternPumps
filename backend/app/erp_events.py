"""Session hooks: raise replenishment when regional stock depletes, snapshot
project stock cost, and keep posted records and linked master data intact."""
from fastapi import HTTPException
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.audit import log_audit
from app.db import Base
from app.erp_models import CreditNote, FinancialClosure, GatePass, Project, ProjectStockCost, Receipt, SparesDispatch, SparesPolicy
from app.erp_operations_models import ApprovalDecision
from app.models import AuditLog, Customer, Job, Location, Part, PartLocationStock, StockTransaction, StockTransactionType, Supplier, User

APPEND_ONLY = (AuditLog, Receipt, CreditNote, FinancialClosure, ApprovalDecision)
LINKED_MASTERS = (Customer, Job, Location, Part, Supplier, User)


def erp_reference(session, table_name, record_id):
    """Name of the first ERP table still pointing at this record, if any."""
    for table in Base.metadata.sorted_tables:
        if not table.name.startswith("erp_"):
            continue
        for column in table.columns:
            if any(key.column.table.name == table_name for key in column.foreign_keys):
                # Core select: the check must see every tenant's rows.
                if session.connection().execute(select(column).where(column == record_id).limit(1)).first():
                    return table.name.removeprefix("erp_").replace("_", " ")
    return None


@event.listens_for(Session, "before_flush")
def protect_posted_records(session, flush_context, instances):
    for obj in session.deleted:
        if isinstance(obj, APPEND_ONLY):
            raise HTTPException(409, "Posted records cannot be deleted")
        if isinstance(obj, LINKED_MASTERS):
            used_by = erp_reference(session, obj.__tablename__, obj.id)
            if used_by:
                raise HTTPException(409, f"This record is used by CRM/ERP {used_by}. Deactivate it instead of deleting it.")
    for obj in session.dirty:
        if isinstance(obj, APPEND_ONLY) and session.is_modified(obj, include_collections=False):
            raise HTTPException(409, "Posted records cannot be changed; record a correcting entry instead")


@event.listens_for(Session, "before_flush")
def remember_stock_changes(session, flush_context, instances):
    parts = session.info.setdefault("erp_stock_parts", set())
    for obj in session.new | session.dirty:
        if isinstance(obj, (PartLocationStock, SparesPolicy)) and obj.part_id:
            parts.add(obj.part_id)
    movements = session.info.setdefault("erp_cost_movements", [])
    for obj in session.new:
        if isinstance(obj, StockTransaction) and obj.job_id and obj not in movements:
            movements.append(obj)


@event.listens_for(Session, "after_rollback")
@event.listens_for(Session, "after_commit")
def forget_stock_changes(session):
    for key in ("erp_stock_parts", "erp_cost_movements", "erp_labels"):
        session.info.pop(key, None)


@event.listens_for(Session, "before_commit")
def replenish_on_stock_change(session):
    session.flush()
    parts = session.info.pop("erp_stock_parts", set())
    for txn in session.info.pop("erp_cost_movements", []):
        project = session.scalar(select(Project).where(Project.job_id == txn.job_id, Project.tenant_id == txn.tenant_id))
        if project and txn.quantity_delta and txn.transaction_type in {StockTransactionType.OUT, StockTransactionType.IN}:
            if session.scalar(select(FinancialClosure.id).where(FinancialClosure.project_id == project.id)):
                raise HTTPException(409, "Project financials are closed; inventory costs cannot be changed")
            part = session.get(Part, txn.part_id)
            session.add(ProjectStockCost(tenant_id=txn.tenant_id, region=project.region,
                created_by=txn.created_by_user_id or project.created_by, transaction_id=txn.id,
                project_id=project.id, quantity=-txn.quantity_delta, unit_cost=part.unit_price if part else None))
    if not parts:
        return
    session.flush()
    # Only the policies for parts that moved are locked, in a fixed order.
    policies = session.scalars(select(SparesPolicy).where(SparesPolicy.part_id.in_(parts))
                               .order_by(SparesPolicy.id).with_for_update()).all()
    for policy in policies:
        stock = session.scalar(select(PartLocationStock).where(
            PartLocationStock.part_id == policy.part_id,
            PartLocationStock.location_id == policy.location_id))
        on_hand = stock.quantity_on_hand if stock else 0
        key = f"{policy.tenant_id}:{policy.id}"
        existing = session.scalar(select(SparesDispatch).where(SparesDispatch.open_key == key))
        if on_hand <= policy.threshold and existing is None:
            row = SparesDispatch(tenant_id=policy.tenant_id, region=policy.region, created_by=policy.created_by,
                policy_id=policy.id, open_key=key, quantity=policy.target - on_hand)
            session.add(row)
            session.flush()
            log_audit(session, None, "auto_replenishment", "erp_spares_dispatches", row.id,
                      {"policy_id": policy.id, "region": policy.region, "on_hand": on_hand, "quantity": row.quantity})
        elif existing and on_hand > policy.threshold:
            existing.status, existing.open_key = "Canceled", None
        elif existing and not session.scalar(select(GatePass.id).where(GatePass.dispatch_id == existing.id)):
            # A load that already has a gate pass keeps the quantity the yard is checking.
            existing.quantity = policy.target - on_hand
