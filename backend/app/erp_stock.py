"""Bridge between contract reservations, location balances and the stock ledger.

`parts.quantity_on_hand` stays the authoritative total. Location rows describe
where it sits; imported items may have none, so the warehouse balance is derived
as the total less what the regional stores hold."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.erp_advanced_models import ContractBom
from app.erp_models import ErpSettings, Project, SparesPolicy
from app.models import Part, PartLocationStock, ReservationStatus, StockReservation


def regional_store_ids(db: Session, tenant_id: int) -> set[int]:
    return set(db.scalars(select(SparesPolicy.location_id).where(SparesPolicy.tenant_id == tenant_id)))


def regional_on_hand(db: Session, part_id: int, tenant_id: int) -> int:
    stores = select(SparesPolicy.location_id).where(SparesPolicy.tenant_id == tenant_id)
    return int(db.scalar(select(func.coalesce(func.sum(PartLocationStock.quantity_on_hand), 0)).where(
        PartLocationStock.part_id == part_id, PartLocationStock.location_id.in_(stores))) or 0)


def warehouse_on_hand(db: Session, part: Part) -> int:
    return max(0, int(part.quantity_on_hand or 0) - regional_on_hand(db, part.id, part.tenant_id))


def adjust_location_stock(db: Session, part: Part, delta: int, location_id: int | None = None) -> None:
    """Keep an existing location row in step with an issue or a good return."""
    config = db.get(ErpSettings, part.tenant_id)
    if config is None:
        return
    for target in (location_id, config.warehouse_id):
        if target is None:
            continue
        row = db.scalar(select(PartLocationStock).where(
            PartLocationStock.part_id == part.id, PartLocationStock.location_id == target).with_for_update())
        if row is not None:
            row.quantity_on_hand = max(0, int(row.quantity_on_hand or 0) + delta)
            return


def consume_contract_reservation(db: Session, part: Part, job_id: int | None, quantity: int) -> int:
    """Hand reserved stock to the contract it was reserved for, oldest line first."""
    if job_id is None:
        return 0
    project = db.scalar(select(Project).where(Project.job_id == job_id, Project.tenant_id == part.tenant_id))
    if project is None:
        return 0
    used = 0
    lines = db.scalars(select(ContractBom).where(
        ContractBom.tenant_id == part.tenant_id, ContractBom.contract_id == project.contract_id,
        ContractBom.part_id == part.id, ContractBom.status == "Reserved").order_by(ContractBom.id).with_for_update())
    for line in lines:
        reservation = db.get(StockReservation, line.reservation_id)
        if reservation is None or reservation.status != ReservationStatus.ACTIVE or used >= quantity:
            continue
        take = min(quantity - used, int(reservation.quantity))
        used += take
        line.consumed_quantity = int(line.consumed_quantity or 0) + take
        reservation.quantity -= take
        part.allocated_quantity = max(0, int(part.allocated_quantity or 0) - take)
        if reservation.quantity == 0:
            reservation.status = ReservationStatus.FULFILLED
            line.status = "Issued"
    return used
