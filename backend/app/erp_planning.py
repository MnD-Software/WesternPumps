"""Read-only min/max planning over the authoritative stock ledger.
Purchase orders count only after approval. Regional replenishment remains a
Juja transfer and still passes the existing HSSEQ and gate controls.
"""
from collections import defaultdict
from sqlalchemy import select, func, or_
from app import erp_models as m
from app.models import Part, PartLocationStock, Location, PurchaseOrder, PurchaseOrderLine, PurchaseOrderStatus

PLANNERS = {"admin", "store_manager", "procurement", "finance", "manager", "managing_director", "audit_reviewer"}


def stock_plan(db, user, region=None, words="", shortages=False, page=1, page_size=50):
    from app.routers import erp as e
    e.permit_role(user, PLANNERS)
    if region and region not in e.s.REGIONS: e.fail("Unknown region", 422)
    tid = e.tenant(db, user)
    config = db.get(m.ErpSettings, tid)
    warehouse = db.get(Location, config.warehouse_id) if config else db.scalar(select(Location).where(Location.name == "Kiambu (Juja)"))
    if not warehouse: e.fail("Choose the Kiambu (Juja) warehouse first", 409)
    stmt = select(Part).where(Part.tenant_id == tid)
    if words.strip(): stmt = stmt.where(or_(Part.name.ilike(f"%{words.strip()}%"), Part.sku.ilike(f"%{words.strip()}%")))
    parts = list(db.scalars(stmt.order_by(Part.sku, Part.id)))
    policies = list(db.scalars(select(m.SparesPolicy).where(m.SparesPolicy.tenant_id == tid)))
    region_stores = {p.location_id for p in policies}
    balances = {(x.part_id, x.location_id): int(x.quantity_on_hand or 0) for x in db.scalars(select(PartLocationStock).join(Part).where(Part.tenant_id == tid))}
    away = defaultdict(int)
    for (part_id, location_id), quantity in balances.items():
        if location_id != warehouse.id: away[part_id] += quantity
    incoming = dict(db.execute(select(PurchaseOrderLine.part_id, func.sum(PurchaseOrderLine.ordered_quantity - PurchaseOrderLine.received_quantity)).join(PurchaseOrder).where(
        PurchaseOrder.tenant_id == tid, PurchaseOrder.status.in_([PurchaseOrderStatus.APPROVED, PurchaseOrderStatus.SENT, PurchaseOrderStatus.RECEIVING]),
        PurchaseOrderLine.ordered_quantity > PurchaseOrderLine.received_quantity).group_by(PurchaseOrderLine.part_id)).all())
    dispatches = list(db.scalars(select(m.SparesDispatch).where(m.SparesDispatch.tenant_id == tid, m.SparesDispatch.status == "Pending Clearance")))
    pending = defaultdict(int)
    dispatch_ids = {}
    outgoing = defaultdict(int)
    policy_map = {p.id:p for p in policies}
    for dispatch in dispatches:
        if dispatch.policy_id not in policy_map: continue
        pending[dispatch.policy_id] += dispatch.quantity
        dispatch_ids.setdefault(dispatch.policy_id, dispatch.id)
        outgoing[policy_map[dispatch.policy_id].part_id] += dispatch.quantity
    names = {x.id:x.name for x in db.scalars(select(Location))}
    rows = []
    def add(part, place, location_id, on_hand, reserved, on_order, committed, minimum, target, confirmed, policy=None):
        projected = on_hand - reserved - committed + on_order
        review = not confirmed or not part.is_active
        suggested = max(0, target - projected) if not review and projected <= minimum else 0
        status = "Needs review" if review else "Shortage" if projected < minimum else "At minimum" if minimum and projected == minimum else "Covered by dispatch" if policy and on_order and on_hand <= minimum else "Sufficient"
        rows.append({"id":f"{location_id}:{part.id}", "part_id":part.id, "sku":part.sku, "item":part.name, "unit":part.unit_of_measure,
                     "region":place, "location":names.get(location_id), "on_hand":on_hand if part.stock_balance_confirmed else None,
                     "reserved":reserved, "committed":committed, "incoming":on_order, "projected":projected if part.stock_balance_confirmed else None,
                     "minimum":minimum if (policy or part.reorder_level_confirmed) else None, "target":target if (policy or part.reorder_level_confirmed) else None, "suggested":suggested,
                     "status":status, "route":"Transfer from Juja" if policy else "Purchase to Juja", "dispatch_id":dispatch_ids.get(policy.id) if policy else None})
    for part in parts:
        if not region:
            minimum = int(part.min_quantity or 0)
            add(part, "Nairobi Kiambu", warehouse.id, max(0, int(part.quantity_on_hand or 0) - away[part.id]), int(part.allocated_quantity or 0),
                int(incoming.get(part.id, 0)), outgoing[part.id], minimum, minimum + int(part.reorder_quantity or 0), part.stock_balance_confirmed and part.reorder_level_confirmed)
        for policy in policies:
            if policy.part_id == part.id and (not region or policy.region == region):
                add(part, policy.region, policy.location_id, balances.get((part.id, policy.location_id), 0), 0, pending[policy.id], 0,
                    policy.threshold, policy.target, part.stock_balance_confirmed, policy)
    totals = {"shortages":sum(r["status"] == "Shortage" for r in rows), "needs_review":sum(r["status"] == "Needs review" for r in rows), "at_minimum":sum(r["status"] == "At minimum" for r in rows)}
    if shortages: rows = [r for r in rows if r["status"] != "Sufficient"]
    return {"rows":rows[(page-1)*page_size:page*page_size], "total":len(rows), "page":page, "page_size":page_size, "summary":totals,
            "warehouse":warehouse.name, "basis":"Physical stock less reservations and pending dispatches, plus approved outstanding purchase orders. Regional incoming stock counts existing pending dispatches only."}
