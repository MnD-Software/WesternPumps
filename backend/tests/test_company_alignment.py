"""Company-source imports and replenishment decisions, using synthetic fixtures."""
import io
import openpyxl
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import Part, PartLocationStock, PurchaseOrder, PurchaseOrderLine, PurchaseOrderStatus, Supplier, User
from app.routers.imports import _parse_technician_zones, _parse_store_sheet, _import_store_inventory, _import_technician_workbook, canonical_region
from test_erp_workflows import env, configure


def workbook(rows):
    wb = openpyxl.Workbook()
    for row in rows: wb.active.append(row)
    return wb


def test_import_preserves_blanks_and_regional_stock(env):
    client, actor, engine, post = env
    configure(env)
    wb = workbook([["ITEM DESCRIPTION", "UNIT", "ITEMS AT HAND", "MINIMUM STOCK"], ["Test spare", "No.", 7, 5], ["Unknown balance", "No.", None, None], ["Invalid unit", "20", 2, 1]])
    with Session(engine) as db:
        result = _import_store_inventory(wb, db, db.get(User,1), False, source_name="fixture.xlsx")
        existing = db.get(Part,1)
        assert existing.quantity_on_hand == 9  # 7 Juja + 2 regional, not overwritten
        assert db.scalar(select(PartLocationStock.quantity_on_hand).where(PartLocationStock.part_id==1, PartLocationStock.location_id==2)) == 2
        missing = db.scalar(select(Part).where(Part.name=="Unknown balance"))
        assert not missing.stock_balance_confirmed and not missing.reorder_level_confirmed
        assert missing.unit_price is None and missing.min_quantity == 0
        assert not db.scalar(select(Part).where(Part.name=="Invalid unit")).is_active
        assert len(result.warnings) == 3
        again = _import_store_inventory(wb, db, db.get(User,1), False, source_name="fixture.xlsx")
        assert again.created == 0


def test_zones_preserve_side_by_side_regions_and_first_station(env):
    wb=workbook([["MSA MAINTENANCE AREA"], ["ALPHA TECHNICIAN",None,None,"BETA TECHNICIAN"], ["STATION","CLIENT",None,"FIRST STATION","VEK"], ["A","TEMK",None,"B","VEK"],
                 ["EASTERN REGION",None,None,"WESTERN REGION"], ["GAMMA TECHNICIAN",None,None,"DELTA TECHNICIAN"], ["STATION","CLIENT",None,"STATION","CLIENT"], ["C","TEMK",None,"D","VEK"]])
    rows=_parse_technician_zones(wb)
    assert len(rows)==5
    assert rows[0].station_name=="FIRST STATION"
    assert canonical_region(rows[-2].region_label)=="Eastern"
    assert canonical_region(rows[-1].region_label)=="Western"
    _,_,engine,_=env
    with Session(engine) as db:
        summary=_import_technician_workbook(wb,db,db.get(User,1),False)
        assert summary.created_users==4
        users=list(db.scalars(select(User).where(User.email.like("%@pending.example.com"))))
        assert all(not u.is_active and u.must_change_password for u in users)
        assert len({u.password_hash for u in users})==4


def test_stock_plan_accounts_for_reservations_and_approved_incoming(env):
    client,actor,engine,post=env
    configure(env)
    with Session(engine) as db:
        part=db.get(Part,1)
        part.min_quantity=18; part.reorder_quantity=10; part.allocated_quantity=5
        db.add(Supplier(id=1,tenant_id=1,name="Fixture supplier")); db.flush()
        db.add_all([PurchaseOrder(id=1,tenant_id=1,supplier_id=1,status=PurchaseOrderStatus.APPROVED),PurchaseOrder(id=2,tenant_id=1,supplier_id=1,status=PurchaseOrderStatus.DRAFT)])
        db.flush()
        db.add_all([PurchaseOrderLine(tenant_id=1,purchase_order_id=1,part_id=1,ordered_quantity=5,received_quantity=3),PurchaseOrderLine(tenant_id=1,purchase_order_id=2,part_id=1,ordered_quantity=100,received_quantity=0)])
        db.commit()
    result=client.get("/api/erp/stock-planning"); assert result.status_code==200,result.text
    row=result.json()["rows"][0]
    assert row["incoming"]==2 and row["reserved"]==5
    assert row["projected"]==17  # 20 Juja - 5 reserved + 2 approved incoming
    assert row["suggested"]==11 and row["status"]=="Shortage"
    actor["id"]=5
    assert client.get("/api/erp/stock-planning").status_code==403
    actor["id"]=1
    with Session(engine) as db:
        db.get(Part,1).stock_balance_confirmed=False; db.commit()
    row=client.get("/api/erp/stock-planning").json()["rows"][0]
    assert row["status"]=="Needs review" and row["suggested"]==0 and row["on_hand"] is None


def test_inventory_quality_migration_is_additive_and_portable():
    from sqlalchemy import create_engine, inspect, text
    from sqlalchemy.schema import CreateColumn
    from sqlalchemy.dialects import mysql, postgresql, sqlite
    from app.erp_schema import upgrade_inventory_quality
    engine=create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE parts (id INTEGER PRIMARY KEY, name VARCHAR(255), quantity_on_hand INTEGER)"))
        conn.execute(text("INSERT INTO parts VALUES (1, 'Preserved stock', 9)"))
        assert len(upgrade_inventory_quality(conn))==3
        assert upgrade_inventory_quality(conn)==[]
        assert conn.execute(text("SELECT name, quantity_on_hand, stock_balance_confirmed FROM parts")).one()==('Preserved stock',9,1)
    for dialect in [mysql.dialect(),postgresql.dialect(),sqlite.dialect()]:
        for name in ['stock_balance_confirmed','reorder_level_confirmed','inventory_source']:
            definition=str(CreateColumn(Part.__table__.c[name]).compile(dialect=dialect))
            assert name in definition


def test_fractional_opening_quantity_is_refused_without_rounding():
    import pytest
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as error:
        _parse_store_sheet(workbook([["ITEM DESCRIPTION","UNIT","ITEMS AT HAND","MINIMUM STOCK"],["Cable","Mtrs",1.5,2]]))
    assert error.value.status_code==422


def test_unconfirmed_opening_balance_cannot_be_issued(env):
    from app.services.stock_service import StockService
    from app.repositories import InventoryRepository
    from app.services.errors import ServiceError
    import pytest
    _,_,engine,_=env
    with Session(engine) as db:
        part=db.get(Part,1); part.stock_balance_confirmed=False; db.commit()
        with pytest.raises(ServiceError, match="Confirm the opening stock"):
            StockService(InventoryRepository(db)).create_transaction(current_user=db.get(User,1),part_id=1,transaction_type="OUT",quantity_delta=1,
                supplier_id=None,notes=None,request_id=None,technician_id=None,customer_id=None,job_id=None,item_instance_id=None,movement_type=None,grn_number=None)
