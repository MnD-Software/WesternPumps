from __future__ import annotations

import re
import secrets
import json
from collections import defaultdict
from dataclasses import dataclass
from io import BytesIO
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.audit import log_audit
from app.db import get_db
from app.deps import get_current_user, require_roles
from app.models import (
    Category,
    Location,
    Part,
    PartLocationStock,
    StockTransaction,
    StockTransactionType,
    TechnicianZoneAssignment,
    User,
)
from app.security import get_password_hash
from app.sku import generate_system_sku

try:
    import openpyxl
except Exception:  # pragma: no cover
    openpyxl = None


router = APIRouter(prefix="/api/import", tags=["import"])

STORE_A_LOCATION = "Kiambu (Juja)"
TECHNICIAN_ROLE = "technician"


class ImportSummary(BaseModel):
    created: int
    updated: int = 0
    deactivated: int = 0
    skipped: int
    failed: int
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class TechnicianImportSummary(BaseModel):
    created_users: int
    updated_users: int
    created_zones: int
    skipped: int
    failed: int
    errors: list[str] = Field(default_factory=list)


@dataclass
class TechnicianZoneRow:
    technician_name: str
    region_label: str
    station_name: str
    client_code: str | None
    zone_order: int


@dataclass
class InventoryImportRow:
    name: str
    quantity_on_hand: int | None
    min_quantity: int | None
    unit_of_measure: str | None
    category_name: str | None
    apply_quantity: bool
    source_row: int | None = None


def _normalize_text(value: Any) -> str:
    return str(value or "").strip()


def _normalize_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def _coerce_int(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return int(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def _coerce_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return float(int(value))
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _is_region_row(values: list[str]) -> bool:
    if not values:
        return False
    first = values[0].upper()
    return "REGION" in first or "RGN" in first or "MAINTENANCE AREA" in first


def _is_counts_row(values: list[str]) -> bool:
    return bool(values) and all("SITE" in value.upper() for value in values if value)


def _clean_person_name(name: str) -> str:
    cleaned = re.sub(r"\(.*?\)", "", name).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned


def _is_technician_header(value: str) -> bool:
    cleaned = _clean_person_name(value)
    if not cleaned or any(ch.isdigit() for ch in cleaned):
        return False
    upper = cleaned.upper()
    blocked = {"STATION", "CLIENT", "SPAKI", "TEMK", "VEK"}
    if upper in blocked or "REGION" in upper or "AREA" in upper or "SITE" in upper:
        return False
    parts = [piece for piece in cleaned.split(" ") if piece]
    return len(parts) >= 2 and all(re.fullmatch(r"[A-Za-z'-]+", piece) for piece in parts)


def _tech_email(full_name: str) -> str:
    parts = [re.sub(r"[^A-Za-z]", "", piece).lower() for piece in _clean_person_name(full_name).split()]
    parts = [piece for piece in parts if piece]
    if len(parts) < 2:
        raise ValueError(f"Cannot derive email from technician name '{full_name}'")
    return f"{parts[0]}{parts[1]}@pending.example.com"


def _find_technician_user(db: Session, tenant_id: int, name: str) -> User | None:
    email = _tech_email(name)
    provisional = db.scalar(select(User).where(User.email == email))
    normalized = _clean_person_name(name).casefold()
    matches = [u for u in db.scalars(select(User).where(User.tenant_id == tenant_id))
               if _clean_person_name(u.full_name or "").casefold() == normalized]
    if provisional is not None and provisional not in matches:
        matches.append(provisional)
    if len(matches) > 1:
        raise HTTPException(409, "Multiple users match this technician; reconcile their identities before importing")
    user = matches[0] if matches else None
    if user is not None and (user.tenant_id != tenant_id or user.role not in {"technician", "lead_technician"}):
        raise HTTPException(409, "A matching technician identity belongs to another role or tenant")
    return user


def _get_or_create_location(db: Session, name: str) -> Location:
    existing = db.scalar(select(Location).where(Location.name == name).limit(1))
    if existing:
        return existing
    location = Location(name=name)
    db.add(location)
    db.flush()
    return location


def _apply_store_a_quantity(db: Session, part: Part, quantity: int, current_user: User, note: str) -> None:
    from app.erp_models import ErpSettings
    config = db.get(ErpSettings, current_user.tenant_id)
    location = db.get(Location, config.warehouse_id) if config else _get_or_create_location(db, STORE_A_LOCATION)
    stock = db.scalar(
        select(PartLocationStock)
        .where(PartLocationStock.part_id == part.id, PartLocationStock.location_id == location.id)
        .limit(1)
    )
    regional_total = int(db.scalar(select(func.coalesce(func.sum(PartLocationStock.quantity_on_hand), 0)).where(
        PartLocationStock.part_id == part.id, PartLocationStock.location_id != location.id)) or 0)
    previous_quantity = int(part.quantity_on_hand or 0)
    total = quantity + regional_total
    if total < int(part.allocated_quantity or 0):
        raise HTTPException(409, "The imported balance is below reserved stock; reconcile reservations first")
    delta = total - previous_quantity
    part.quantity_on_hand = total
    part.stock_balance_confirmed = True
    part.location_id = location.id

    if stock is None:
        stock = PartLocationStock(part_id=part.id, location_id=location.id, quantity_on_hand=quantity)
        db.add(stock)
    else:
        stock.quantity_on_hand = quantity

    if delta != 0:
        db.add(
            StockTransaction(
                tenant_id=part.tenant_id,
                part_id=part.id,
                created_by_user_id=current_user.id if current_user else None,
                transaction_type=StockTransactionType.ADJUST,
                quantity_delta=delta,
                movement_type="IMPORT_ADJUST",
                notes=note,
            )
        )


def _find_store_header(row: tuple[Any, ...]) -> dict[str, int] | None:
    normalized = [_normalize_key(_normalize_text(value)) for value in row]
    aliases = {
        "name": {"itemdescription", "description", "item", "itemname", "name"},
        "unit": {"unit", "uom", "unitofmeasure"},
        "quantity": {"itemsathand", "actualstocks", "stock", "stocks", "quantity", "qty", "quantityonhand", "total", "totals"},
        "minimum": {"minimumstock", "minimum", "minimumqty", "minimumquantity", "min", "minqty", "minquantity"},
    }
    indexes: dict[str, int] = {}
    for key, names in aliases.items():
        for idx, value in enumerate(normalized):
            if value in names:
                indexes[key] = idx
                break
    if "name" not in indexes:
        return None
    return indexes


def _is_inventory_category_row(name: str, unit: str, quantity: Any, minimum: Any) -> bool:
    if not name:
        return False
    if unit or quantity is not None or minimum is not None:
        return False
    cleaned = name.strip()
    return cleaned.endswith(":") or (cleaned.upper() == cleaned and any(ch.isalpha() for ch in cleaned))


def _parse_store_sheet(workbook) -> list[InventoryImportRow]:
    records: list[InventoryImportRow] = []
    seen: set[tuple[str, str | None]] = set()

    for ws in workbook.worksheets:
        header_row_index = 0
        header_indexes: dict[str, int] | None = None
        for idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
            header_indexes = _find_store_header(row)
            if header_indexes:
                header_row_index = idx
                break
        if not header_indexes:
            continue

        name_idx = header_indexes["name"]
        unit_idx = header_indexes.get("unit")
        qty_idx = header_indexes.get("quantity")
        min_idx = header_indexes.get("minimum")
        current_category: str | None = None

        for source_row, row in enumerate(ws.iter_rows(min_row=header_row_index + 1, values_only=True), header_row_index + 1):
            name = _normalize_text(row[name_idx] if len(row) > name_idx else None)
            if not name:
                continue

            unit = _normalize_text(row[unit_idx] if unit_idx is not None and len(row) > unit_idx else None)
            raw_qty = row[qty_idx] if qty_idx is not None and len(row) > qty_idx else None
            raw_min = row[min_idx] if min_idx is not None and len(row) > min_idx else None

            if _is_inventory_category_row(name, unit, raw_qty, raw_min):
                current_category = name.strip()
                continue

            quantity = _coerce_int(raw_qty)
            min_quantity = _coerce_int(raw_min)
            if raw_qty not in (None, "") and (quantity is None or float(raw_qty) != quantity or quantity < 0):
                raise HTTPException(422, f"Row {source_row}: quantity must be a non-negative whole number; no rounding is performed")
            if raw_min not in (None, "") and (min_quantity is None or float(raw_min) != min_quantity or min_quantity < 0):
                raise HTTPException(422, f"Row {source_row}: minimum must be a non-negative whole number")
            apply_quantity = qty_idx is not None and quantity is not None
            key = (name.casefold(), (current_category or "").casefold())
            if key in seen:
                previous = next(r for r in records if (r.name.casefold(), (r.category_name or "").casefold()) == key)
                if (previous.quantity_on_hand, previous.min_quantity, previous.unit_of_measure) != (quantity, min_quantity, unit or None):
                    raise HTTPException(422, f"Conflicting duplicate inventory row {source_row}; quantities were not combined")
                continue
            seen.add(key)
            records.append(
                InventoryImportRow(
                    name=name,
                    quantity_on_hand=quantity if apply_quantity else None,
                    min_quantity=max(min_quantity, 0) if min_quantity is not None else None,
                    unit_of_measure=unit or None,
                    category_name=current_category,
                    apply_quantity=apply_quantity,
                    source_row=source_row,
                )
            )
    return records


def _get_or_create_category(db: Session, name: str) -> Category:
    existing = db.scalar(select(Category).where(Category.name == name).limit(1))
    if existing:
        return existing
    category = Category(name=name, is_active=True)
    db.add(category)
    db.flush()
    return category


def _looks_like_pricing_sheet(workbook) -> bool:
    ws = workbook.active
    for row in ws.iter_rows(min_row=1, max_row=5, values_only=True):
        cells = [_normalize_text(value).upper() for value in row]
        if "CATEGORY" in cells and "MATERIAL DESCRIPTION" in cells:
            return True
    return False


def _parse_pricing_sheet(workbook) -> list[tuple[str, str, str | None, float | None]]:
    ws = workbook.active
    rows: list[tuple[str, str, str | None, float | None]] = []
    for row in ws.iter_rows(values_only=True):
        category = _normalize_text(row[1] if len(row) > 1 else None)
        material = _normalize_text(row[2] if len(row) > 2 else None)
        unit = _normalize_text(row[3] if len(row) > 3 else None) or None
        rate = _coerce_float(row[4] if len(row) > 4 else None)

        if not material:
            continue
        upper_material = material.upper()
        if upper_material == "MATERIAL DESCRIPTION":
            continue
        if not category or category.upper() == "CATEGORY":
            continue
        rows.append((category, material, unit, rate))
    return rows


def _import_pricing_inventory(workbook, db: Session, dry_run: bool) -> ImportSummary:
    rows = _parse_pricing_sheet(workbook)
    existing_parts = db.scalars(select(Part)).all()
    by_name_category = {
        (_normalize_key(part.name), int(part.category_id) if part.category_id else 0): part
        for part in existing_parts
    }

    created = 0
    updated = 0
    skipped = 0
    errors: list[str] = []

    for category_name, material_name, unit, rate in rows:
        normalized_name = _normalize_key(material_name)
        normalized_category = _normalize_key(category_name)
        if not normalized_name or not normalized_category:
            skipped += 1
            continue

        if dry_run:
            created += 1
            continue

        try:
            category = _get_or_create_category(db, category_name)
            existing = by_name_category.get((normalized_name, int(category.id)))
            if existing is None:
                part = Part(
                    sku=generate_system_sku(db),
                    name=material_name.strip(),
                    category_id=category.id,
                    unit_of_measure=unit,
                    unit_price=rate,
                    quantity_on_hand=0,
                    min_quantity=0,
                    tracking_type="BATCH",
                    is_active=True,
                )
                db.add(part)
                db.flush()
                by_name_category[(normalized_name, int(category.id))] = part
                created += 1
            else:
                existing.name = material_name.strip()
                existing.category_id = category.id
                existing.unit_of_measure = unit
                existing.unit_price = rate
                existing.is_active = True
                updated += 1
        except Exception as exc:  # pragma: no cover
            db.rollback()
            errors.append(f"{material_name}: {exc}")
            continue

    if not dry_run:
        db.commit()
    return ImportSummary(
        created=created,
        updated=updated,
        skipped=skipped,
        failed=len(errors),
        errors=errors[:50],
    )


def _import_store_inventory(workbook, db: Session, current_user: User, dry_run: bool, *, replace_existing: bool = False, source_name: str | None = None) -> ImportSummary:
    rows = _parse_store_sheet(workbook)
    tid = current_user.tenant_id
    existing_parts = list(db.scalars(select(Part).where(Part.tenant_id == tid)))
    # Punctuation distinguishes sizes such as 1/2 and 12. Never merge those names.
    key = lambda value: " ".join(value.strip().casefold().split())
    by_name = {}
    for part in existing_parts:
        name = key(part.name)
        if name in by_name:
            raise HTTPException(409, "Existing inventory has ambiguous duplicate descriptions; resolve them before importing")
        by_name[name] = part
    summary = ImportSummary(created=0, skipped=0, failed=0)
    imported = set()
    for record in rows:
        name = key(record.name)
        if name in imported:
            raise HTTPException(422, f"Duplicate description on row {record.source_row}; no quantities were combined")
        imported.add(name)
        part = by_name.get(name)
        if part is None: summary.created += 1
        else: summary.updated += 1
        invalid_unit = bool(record.unit_of_measure and record.unit_of_measure.replace('.', '').isdigit())
        if record.quantity_on_hand is None:
            summary.warnings.append(f"Row {record.source_row}: balance is blank and remains unconfirmed")
        if record.min_quantity is None:
            summary.warnings.append(f"Row {record.source_row}: minimum is blank; no reorder level was invented")
        if invalid_unit:
            summary.warnings.append(f"Row {record.source_row}: numeric unit requires review; the item is inactive")
        if dry_run: continue
        if part is None:
            part = Part(tenant_id=tid, sku=generate_system_sku(db), name=record.name, quantity_on_hand=0,
                        min_quantity=record.min_quantity or 0, unit_price=None, tracking_type="BATCH",
                        stock_balance_confirmed=False, reorder_level_confirmed=record.min_quantity is not None)
            db.add(part)
            db.flush()
            by_name[name] = part
        part.name = record.name
        if record.unit_of_measure is not None: part.unit_of_measure = record.unit_of_measure
        if record.category_name: part.category_id = _get_or_create_category(db, record.category_name).id
        part.inventory_source = json.dumps({"file": source_name, "row": record.source_row, "quantity": record.quantity_on_hand,
                                            "minimum": record.min_quantity, "unit": record.unit_of_measure})
        if record.apply_quantity and not invalid_unit:
            _apply_store_a_quantity(db, part, record.quantity_on_hand, current_user, f"Opening stock reconciliation: {source_name}, row {record.source_row}")
        if record.min_quantity is not None:
            part.min_quantity = record.min_quantity
            part.reorder_level_confirmed = True
        part.is_active = not invalid_unit
    if replace_existing and imported:
        for part in existing_parts:
            if part.is_active and key(part.name) not in imported:
                summary.deactivated += 1
                if not dry_run:
                    part.is_active = False
                    log_audit(db, current_user, "deactivate", "part", part.id, {"reason": "inventory_replacement_import", "source": source_name})
    if not dry_run: db.commit()
    return summary


def canonical_region(label: str) -> str | None:
    text = label.upper()
    if "MSA" in text or "MOMBASA" in text: return "Mombasa"
    if "WESTERN" in text: return "Western"
    if "EASTERN" in text: return "Eastern"
    if "RIFT" in text: return "Central South Rift"
    if "THIKA" in text or "MT KENYA" in text: return "Thika Rd"
    if "NAIROBI" in text or "KIAMBU" in text: return "Nairobi Kiambu"
    if "NORTHERN" in text: return "Northern Kenya"
    return None


def _parse_technician_zones(workbook) -> list[TechnicianZoneRow]:
    rows, orders = [], defaultdict(int)
    for ws in workbook.worksheets:
        regions, columns, expect_names = {}, {}, False
        for source in ws.iter_rows(values_only=True):
            values = [_normalize_text(value) for value in source]
            markers = [(i, value) for i, value in enumerate(values) if value and _is_region_row([value])]
            if markers:
                for index, (start, label) in enumerate(markers):
                    end = markers[index + 1][0] if index + 1 < len(markers) else len(values)
                    for col in range(start, end): regions[col] = label
                columns, expect_names = {}, True
                continue
            if expect_names:
                names = {i: _clean_person_name(value) for i, value in enumerate(values) if _is_technician_header(value) and (i+1 >= len(values) or not values[i+1])}
                if names: columns, expect_names = names, False
                continue
            for col, name in columns.items():
                station = values[col] if col < len(values) else ""
                client = values[col+1] if col+1 < len(values) else ""
                if not station or station.upper() in {"STATION", "CLIENT"} or re.fullmatch(r"\d+\s*SITES?", station, re.I): continue
                orders[name] += 1
                rows.append(TechnicianZoneRow(name, regions.get(col, "Unassigned Region"), station, client or None, orders[name]))
    return rows


def _import_technician_workbook(workbook, db: Session, current_user: User, dry_run: bool) -> TechnicianImportSummary:
    parsed_rows = _parse_technician_zones(workbook)
    grouped: dict[str, list[TechnicianZoneRow]] = defaultdict(list)
    for row in parsed_rows:
        grouped[row.technician_name].append(row)

    created_users = 0
    updated_users = 0
    created_zones = 0
    skipped = 0
    errors: list[str] = []

    if dry_run:
        for technician_name, zones in grouped.items():
            try:
                existing = _find_technician_user(db, current_user.tenant_id, technician_name)
            except ValueError as exc:
                errors.append(str(exc))
                continue
            if existing is not None:
                updated_users += 1
            else:
                created_users += 1
            created_zones += len(zones)
        return TechnicianImportSummary(
            created_users=created_users,
            updated_users=updated_users,
            created_zones=created_zones,
            skipped=skipped,
            failed=len(errors),
            errors=errors[:50],
        )


    for technician_name, zones in grouped.items():
        try:
            email = _tech_email(technician_name)
        except ValueError as exc:
            errors.append(str(exc))
            continue

        user = _find_technician_user(db, current_user.tenant_id, technician_name)
        if user is None:
            user = User(
                tenant_id=current_user.tenant_id if current_user else 1,
                email=email,
                full_name=technician_name,
                role=TECHNICIAN_ROLE,
                password_hash=get_password_hash("Aa1!" + secrets.token_urlsafe(36)),
                is_active=False,
                must_change_password=True,
            )
            db.add(user)
            db.flush()
            created_users += 1
        else:
            user.full_name = technician_name
            if user.tenant_id != current_user.tenant_id or user.role not in {"technician", "lead_technician"}:
                raise HTTPException(409, "A matching identifier belongs to another role or tenant")
            updated_users += 1

        from app.erp_advanced_models import UserRegionAccess
        canonical = sorted({region for zone in zones if (region := canonical_region(zone.region_label))})
        user.region = canonical[0] if len(canonical) == 1 else None
        for region in canonical:
            if not db.scalar(select(UserRegionAccess.id).where(UserRegionAccess.user_id == user.id, UserRegionAccess.region == region, UserRegionAccess.tenant_id == user.tenant_id)):
                db.add(UserRegionAccess(tenant_id=user.tenant_id, user_id=user.id, region=region, created_by=current_user.id))
        db.query(TechnicianZoneAssignment).filter(TechnicianZoneAssignment.user_id == user.id).delete()
        for zone in zones:
            db.add(
                TechnicianZoneAssignment(
                    tenant_id=user.tenant_id,
                    user_id=user.id,
                    region_label=zone.region_label,
                    station_name=zone.station_name,
                    client_code=zone.client_code,
                    zone_order=zone.zone_order,
                )
            )
            created_zones += 1

    db.commit()
    return TechnicianImportSummary(
        created_users=created_users,
        updated_users=updated_users,
        created_zones=created_zones,
        skipped=skipped,
        failed=len(errors),
        errors=errors[:50],
    )


def _load_workbook_from_upload(file: UploadFile):
    if openpyxl is None:
        raise HTTPException(status_code=500, detail="openpyxl not installed")
    if not (file.filename or "").lower().endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="Only .xlsx files are supported")
    payload = file.file.read()
    if not payload:
        raise HTTPException(status_code=400, detail="Uploaded workbook is empty")
    try:
        return openpyxl.load_workbook(BytesIO(payload), read_only=True, data_only=True)
    except Exception as exc:  # pragma: no cover
        raise HTTPException(status_code=400, detail=f"Failed to read workbook: {exc}") from exc


@router.post(
    "/inventory-xlsx",
    response_model=ImportSummary,
    dependencies=[Depends(require_roles("store_manager", "manager", "admin"))],
)
def import_inventory_xlsx(
    file: UploadFile = File(...),
    dry_run: bool = False,
    replace_existing: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ImportSummary:
    workbook = _load_workbook_from_upload(file)
    if _looks_like_pricing_sheet(workbook):
        summary = _import_pricing_inventory(workbook, db, dry_run)
    else:
        summary = _import_store_inventory(
            workbook,
            db,
            current_user,
            dry_run,
            replace_existing=replace_existing,
            source_name=file.filename,
        )
    log_audit(
        db,
        current_user,
        action="import",
        entity_type="inventory",
        detail={
            "file_name": file.filename,
            "dry_run": dry_run,
            "created": summary.created,
            "updated": summary.updated,
            "deactivated": summary.deactivated,
            "skipped": summary.skipped,
            "failed": summary.failed,
            "replace_existing": replace_existing,
        },
    )
    db.commit()
    return summary


@router.post(
    "/technicians-zones-xlsx",
    response_model=TechnicianImportSummary,
    dependencies=[Depends(require_roles("admin", "manager"))],
)
def import_technicians_zones_xlsx(
    file: UploadFile = File(...),
    dry_run: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TechnicianImportSummary:
    workbook = _load_workbook_from_upload(file)
    summary = _import_technician_workbook(workbook, db, current_user, dry_run)
    log_audit(
        db,
        current_user,
        action="import",
        entity_type="technician_zones",
        detail={
            "file_name": file.filename,
            "dry_run": dry_run,
            "created_users": summary.created_users,
            "updated_users": summary.updated_users,
            "created_zones": summary.created_zones,
            "failed": summary.failed,
        },
    )
    db.commit()
    return summary
