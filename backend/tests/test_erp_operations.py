"""Operational workflows added on top of the CRM/ERP core."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.exc import DatabaseError
from sqlalchemy.orm import Session

from app import erp_advanced_models as a, erp_models as m, erp_operations_models as o
from app.db import Base
from app.models import (AuditLog, Customer, ItemInstance, ItemStatus, Location, LoginFailure, Part, PartLocationStock, PurchaseOrder,
                        PurchaseOrderLine, PurchaseOrderStatus, StockRequest, StockRequestLine, StockRequestStatus, Supplier, User)
from test_erp_workflows import approved_permit, configure, env, project, quote  # noqa: F401

TODAY = date.today().isoformat()
PDF = {"file": ("agreement.pdf", b"%PDF-1.4\nSigned", "application/pdf")}


def get(env, path, who=1, expected=200):
    client, actor, _, _ = env
    actor["id"] = who
    response = client.get("/api/erp/" + path)
    assert response.status_code == expected, response.text
    return response.json() if "json" in response.headers.get("content-type", "") else response


def put(env, path, body, who=1, expected=200):
    client, actor, _, _ = env
    actor["id"] = who
    response = client.put("/api/erp/" + path, json=body)
    assert response.status_code == expected, response.text
    return response.json()


def add_user(engine, user_id, role, region="Mombasa"):
    with Session(engine) as db:
        db.add(User(id=user_id, tenant_id=1, email=f"u{user_id}@example.com", full_name=f"Staff {user_id}", role=role, region=region, password_hash="unused", is_active=True))
        db.commit()


# Schema and audit ------------------------------------------------------------

def test_schema_upgrade_keeps_data_adds_columns_and_repeats_safely():
    from app.erp_schema import audit_trail_protected, protect_audit_trail, upgrade_erp_schema
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE erp_site_surveys"))
        conn.execute(text("DROP TABLE erp_expenses"))
        conn.execute(text("CREATE TABLE erp_expenses (id INTEGER PRIMARY KEY, tenant_id INTEGER NOT NULL, region VARCHAR(100) NOT NULL, created_by INTEGER NOT NULL, "
                          "project_id INTEGER NOT NULL, category VARCHAR(50) NOT NULL, amount NUMERIC(14,2) NOT NULL, description TEXT NOT NULL, status VARCHAR(30) NOT NULL, "
                          "approved_by INTEGER, created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL)"))
        conn.execute(text("INSERT INTO erp_expenses (id, tenant_id, region, created_by, project_id, category, amount, description, status) VALUES (1, 1, 'Western', 1, 7, 'Fuel', 10.5, 'Kept', 'Approved')"))
        assert "erp_expenses.incurred_on" in upgrade_erp_schema(conn)
        assert upgrade_erp_schema(conn) == []
        assert conn.execute(text("SELECT description, project_id FROM erp_expenses")).one() == ("Kept", 7)
        columns = {x["name"]: x for x in inspect(conn).get_columns("erp_expenses")}
        assert columns["project_id"]["nullable"] and "cost_centre_id" in columns
        assert inspect(conn).has_table("erp_site_surveys")
        assert not audit_trail_protected(conn)
        assert protect_audit_trail(conn) and protect_audit_trail(conn)
        assert audit_trail_protected(conn)
        conn.execute(text("INSERT INTO audit_logs (id, tenant_id, action, entity_type) VALUES (1, 1, 'create', 'job')"))
    for statement in ["UPDATE audit_logs SET action = 'x'", "DELETE FROM audit_logs"]:
        with pytest.raises(DatabaseError):
            with engine.begin() as conn:
                conn.execute(text(statement))


def test_new_columns_compile_for_every_supported_database():
    from sqlalchemy.dialects import mysql, postgresql
    from sqlalchemy.schema import CreateColumn, CreateTable
    for table in [x.__table__ for x in o.OPERATIONS_MODELS]:
        for dialect in (mysql.dialect(), postgresql.dialect()):
            assert "CREATE TABLE" in str(CreateTable(table).compile(dialect=dialect))
    assert "MEDIUMBLOB" in str(CreateColumn(o.DocumentBlob.__table__.c.content).compile(dialect=mysql.dialect())).upper() or "BLOB(" in str(CreateColumn(o.DocumentBlob.__table__.c.content).compile(dialect=mysql.dialect())).upper()


def test_posted_records_are_append_only_and_audit_entries_chain(env):
    from fastapi import HTTPException
    from app.audit import log_audit
    client, actor, engine, post = env
    with Session(engine, autoflush=False) as db:
        user = db.get(User, 1)
        for action in ["first", "second", "third"]:
            log_audit(db, user, action, "test")
        db.commit()
        rows = db.scalars(select(AuditLog).order_by(AuditLog.id)).all()
        assert rows[0].prev_hash is None and [x.prev_hash for x in rows[1:]] == [x.entry_hash for x in rows[:-1]]
        rows[0].action = "changed"
        with pytest.raises(HTTPException):
            db.commit()
        db.rollback()
        db.delete(db.get(AuditLog, rows[0].id))
        with pytest.raises(HTTPException):
            db.commit()
    actor["id"] = 1
    assert client.get("/api/audit/verify-hash").json()["is_valid"]
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM audit_logs WHERE action = 'second'"))
    assert not client.get("/api/audit/verify-hash").json()["is_valid"]


def test_customer_with_erp_records_cannot_be_deleted(env):
    client, actor, engine, post = env
    post("leads", {"region": "Mombasa", "customer_id": 1, "title": "Keep me"}, 2)
    actor["id"] = 1
    response = client.delete("/customers/1")
    assert response.status_code == 409 and "CRM/ERP" in response.json()["detail"]


# Approvals -------------------------------------------------------------------

def test_configurable_approval_chain_records_every_step(env):
    client, actor, engine, post = env
    add_user(engine, 13, "manager")
    q = quote(env)
    put(env, "approval-rules/quotations", {"steps": [{"role": "manager", "minimum_amount": "10"}]}, expected=422)
    put(env, "approval-rules/quotations", {"steps": [{"role": "technician", "minimum_amount": "0"}]}, expected=422)
    put(env, "approval-rules/quotations", {"steps": []}, who=3, expected=403)
    saved = put(env, "approval-rules/quotations", {"steps": [{"role": "manager", "minimum_amount": "0"}, {"role": "finance", "minimum_amount": "0"}, {"role": "managing_director", "minimum_amount": "150"}]})
    assert saved["custom"] and [x["role"] for x in saved["steps"]] == ["manager", "finance", "managing_director"]
    post(f"quotations/{q['id']}/decision", {"approve": True, "reason": "Too early"}, 3, 403)
    assert post(f"quotations/{q['id']}/decision", {"approve": True, "reason": "Scope agreed"}, 13, 200)["status"] == "Pending Approval"
    assert get(env, f"record/quotations/{q['id']}", 3)["waiting_for"] == "finance"
    assert post(f"quotations/{q['id']}/decision", {"approve": True, "reason": "Margin agreed"}, 3, 200)["status"] == "Pending Director"
    # An administrator may act for a role, but never for two steps of one record.
    post(f"quotations/{q['id']}/decision", {"approve": True, "reason": "Second signature"}, 3, 403)
    assert post(f"quotations/{q['id']}/decision", {"approve": True, "reason": "Final"}, 11, 200)["status"] == "Approved"
    history = get(env, f"timeline/quotations/{q['id']}", 2)["approvals"]
    assert [(x["role"], x["reason"]) for x in history] == [("manager", "Scope agreed"), ("finance", "Margin agreed"), ("managing_director", "Final")]
    assert not put(env, "approval-rules/quotations", {"steps": []})["custom"]
    rows = get(env, "reports/approval-decisions", 3)["rows"]
    assert len(rows) == 3 and rows[0]["record"] == q["document_no"] and rows[0]["decided_by"] == "Staff 11"


def test_department_budget_sends_overspend_to_the_director(env):
    client, actor, engine, post = env
    configure(env)
    post("cost-centres", {"name": "Vehicles", "budget": "100.00"}, 3, 422)
    centre = post("cost-centres", {"name": "Vehicles", "budget": "100.00", "department": "Transport", "region": "Mombasa", "fiscal_year": 2026}, 3)
    post("cost-centres", {"name": "Again", "budget": "1.00", "department": "transport", "region": "Mombasa", "fiscal_year": 2026}, 3, 409)
    claim = {"cost_centre_id": centre["id"], "category": "Fuel", "amount": "80.00", "description": "Service run", "incurred_on": TODAY}
    first = post("expenses", claim, 12)
    assert post(f"expenses/{first['id']}/decision", {"approve": True, "reason": "Within budget"}, 3, 200)["status"] == "Approved"
    second = post("expenses", claim, 12)
    assert post(f"expenses/{second['id']}/decision", {"approve": True, "reason": "Over budget"}, 3, 200)["status"] == "Pending Director"
    post(f"expenses/{second['id']}/decision", {"approve": True, "reason": "Same person"}, 3, 403)
    assert post(f"expenses/{second['id']}/decision", {"approve": True, "reason": "Accepted"}, 11, 200)["status"] == "Approved"
    row = get(env, "reports/budget-actual", 3)["rows"][0]
    assert (row["actual"], row["variance"], row["department"]) == ("160.00", "-60.00", "Transport")
    put(env, f"cost-centres/{centre['id']}/budget", {"budget": "200.00", "reason": "Reforecast"}, 3)
    assert get(env, "reports/budget-actual", 3)["rows"][0]["variance"] == "40.00"
    post("expenses", {**claim, "project_id": 1}, 12, 422)


# Quote to contract to stock --------------------------------------------------

def test_quote_accepts_services_and_flags_stock_to_buy(env):
    client, actor, engine, post = env
    configure(env)
    lead = post("leads", {"region": "Mombasa", "customer_id": 1, "title": "Borehole", "estimated_value": "5000", "follow_up_on": TODAY}, 2)
    labour = {"description": "Installation labour", "unit_cost": "50.00", "quantity": 1, "unit_price": "120.00"}
    q = post("quotations", {"lead_id": lead["id"], "lines": [{"part_id": 1, "quantity": 30, "unit_price": "100.00"}, labour]}, 2)
    assert q["total"] == 3120.0 and q["cost_total"] == 800.0
    assert "Stock must be procured: P-1" in q["approval_reason"]
    assert q["valid_until"] == (date.fromisoformat(TODAY) + timedelta(days=30)).isoformat()
    post("quotations", {"lead_id": lead["id"], "lines": [{"description": "No cost given", "quantity": 1, "unit_price": "10"}]}, 2, 422)
    post("quotations", {"lead_id": lead["id"], "lines": [{"part_id": 1, "unit_cost": "1", "quantity": 1, "unit_price": "10"}]}, 2, 422)
    pdf = get(env, f"print/quotations/{q['id']}", 2)
    assert pdf.content.startswith(b"%PDF-") and "inline" in pdf.headers["content-disposition"]


def big_contract(env, quantity):
    client, actor, engine, post = env
    configure(env)
    lead = post("leads", {"region": "Mombasa", "customer_id": 1, "title": "Depot pumps"}, 2)
    q = post("quotations", {"lead_id": lead["id"], "lines": [{"part_id": 1, "quantity": quantity, "unit_price": "100.00"}]}, 2)
    post(f"quotations/{q['id']}/decision", {"approve": True, "reason": "Agreed"}, 3, 200)
    actor["id"] = 2
    doc = client.post(f"/api/erp/documents/quotations/{q['id']}", files=PDF).json()
    return post("contracts", {"quotation_id": q["id"], "site": "Depot", "signed_document_id": doc["id"]}, 2)


def test_contract_bom_reserves_buys_the_shortfall_and_is_used_on_issue(env):
    from app.services.request_service import RequestService
    from app.repositories import InventoryRepository
    client, actor, engine, post = env
    contract = big_contract(env, 25)
    result = post(f"contracts/{contract['id']}/reserve-bom", {}, 2, 200)
    assert [x["quantity"] for x in result["reserved"]] == [22] and [x["quantity"] for x in result["short"]] == [3]
    requisition = get(env, f"record/requisitions/{result['requisition_id']}", 3)
    assert requisition["lines"] == [{"part_id": 1, "quantity": 3, "part": "P-1 · Test spare"}]
    again = post(f"contracts/{contract['id']}/reserve-bom", {}, 2, 200)
    assert again["requisition_id"] == result["requisition_id"] and not again["reserved"]
    work = post("projects", {"contract_id": contract["id"], "title": "Install", "scheduled_start": datetime.now(timezone.utc).isoformat(), "allowance_budget": "10"}, 12)
    with Session(engine, autoflush=False) as db:
        db.info["tenant_id"] = 1
        request = StockRequest(tenant_id=1, requested_by_user_id=5, job_id=work["job_id"], status=StockRequestStatus.APPROVED)
        db.add(request)
        db.flush()
        line = StockRequestLine(tenant_id=1, request_id=request.id, part_id=1, quantity=5)
        db.add(line)
        db.commit()
        RequestService(InventoryRepository(db)).issue_request(request_id=request.id, current_user=db.get(User, 1), lines=[{"line_id": line.id, "quantity": 5}])
    with Session(engine) as db:
        part, bom = db.get(Part, 1), db.scalar(select(a.ContractBom))
        assert (part.quantity_on_hand, part.allocated_quantity) == (17, 17)
        assert (bom.consumed_quantity, bom.status) == (5, "Reserved")
        assert db.scalar(select(PartLocationStock.quantity_on_hand).where(PartLocationStock.location_id == 1)) == 15
        assert db.scalar(select(m.ProjectStockCost.quantity)) == 5
    released = post(f"contract-bom/{1}/release", who=1, expected=200)
    assert released["status"] == "Part issued"
    with Session(engine) as db:
        assert db.get(Part, 1).allocated_quantity == 0


def test_contract_closes_only_after_projects_and_hr_signoff(env):
    client, actor, engine, post = env
    p = project(env)
    post(f"contracts/{p['contract_id']}/close", {"reason": "Finished"}, 2, 409)
    with Session(engine) as db:
        db.get(m.Project, p["id"]).status = "Completed"
        db.commit()
    post(f"contracts/{p['contract_id']}/close", {"reason": "Finished"}, 2, 409)
    post(f"projects/{p['id']}/close-financials", who=7)
    assert post(f"contracts/{p['contract_id']}/close", {"reason": "Finished"}, 2, 200)["status"] == "Closed"
    post("projects", {"contract_id": p["contract_id"], "title": "Too late", "scheduled_start": datetime.now(timezone.utc).isoformat(), "allowance_budget": "1"}, 12, 409)


# Field work and the gate -----------------------------------------------------

def test_checklist_and_client_signoff_gate_completion(env):
    client, actor, engine, post = env
    p = project(env)
    approved_permit(env, p)
    post(f"projects/{p['id']}/start", who=12, expected=200)
    checks = post("checklist", {"project_id": p["id"], "titles": ["Area cleared", "Guards fitted", "area cleared "]}, 12)
    assert [x["title"] for x in checks] == ["Area cleared", "Guards fitted"]
    done = {"checklist_passed": True, "commissioning_passed": True, "stock_reconciled": True, "client_signoff": "Client engineer"}
    post(f"projects/{p['id']}/complete", done, 12, 409)
    post(f"checklist/{checks[0]['id']}/result", {"status": "Failed"}, 5, 422)
    for item in checks:
        post(f"checklist/{item['id']}/result", {"status": "Passed"}, 5, 200)
    actor["id"] = 2
    wrong = client.post(f"/api/erp/documents/contracts/{p['contract_id']}", files=PDF).json()
    post(f"projects/{p['id']}/complete", {**done, "signoff_document_id": wrong["id"]}, 12, 422)
    actor["id"] = 12
    signed = client.post(f"/api/erp/documents/projects/{p['id']}", files=PDF).json()
    finished = post(f"projects/{p['id']}/complete", {**done, "signoff_document_id": signed["id"]}, 12, 200)
    assert finished["signoff_document_id"] == signed["id"]
    board = get(env, f"projects/{p['id']}/workspace", 12)
    assert all(x["done"] for x in board["gates"] if x["label"] in {"Field checklist passed", "Customer sign-off"})


def serial_dispatch(env):
    client, actor, engine, post = env
    p = project(env)
    permit = approved_permit(env, p)
    with Session(engine) as db:
        db.get(Part, 1).tracking_type = "INDIVIDUAL"
        db.add_all([ItemInstance(tenant_id=1, part_id=1, serial_number=f"SN-{n}", barcode_value=f"BC-{n}", location_id=1, status=ItemStatus.AVAILABLE) for n in [1, 2, 3]])
        db.commit()
    post("spares-policies", {"region": "Mombasa", "part_id": 1, "location_id": 2, "threshold": 2, "target": 4})
    dispatch = get(env, "records/dispatches")[0]
    for n in [1, 2]:
        post(f"dispatches/{dispatch['id']}/pick", {"scan_value": f"BC-{n}"})
    return permit, dispatch


def test_gate_checks_serials_exceptions_and_reissue(env):
    client, actor, engine, post = env
    permit, dispatch = serial_dispatch(env)
    load = {"permit_id": permit["id"], "dispatch_id": dispatch["id"], "vehicle": "KDA 001A", "driver_id": "ID-1", "load_reference": "Pumps"}
    assert get(env, f"gate-options?permit_id={permit['id']}", 8)["dispatches"][0]["id"] == dispatch["id"]
    gate = post("gate-passes", load, 8)
    assert get(env, f"gate-options?permit_id={permit['id']}", 8)["dispatches"] == []
    post(f"gate-passes/{gate['id']}/release", who=8, expected=409)
    post(f"gate-passes/{gate['id']}/scan", {"scan_value": "SN-3"}, 8, 409)
    post(f"gate-passes/{gate['id']}/scan", {"scan_value": "SN-1"}, 8)
    post(f"gate-passes/{gate['id']}/scan", {"scan_value": "BC-1"}, 8, 409)
    problem = post(f"gate-passes/{gate['id']}/exceptions", {"category": "Extra item", "description": "Unlisted pump on the truck"}, 8)
    post(f"gate-passes/{gate['id']}/scan", {"scan_value": "SN-2"}, 8)
    view = get(env, f"gate-passes/{gate['id']}/clearance", 8)
    assert not view["ready"] and [x["label"] for x in view["checks"] if not x["passed"]] == ["No open dispatch exception"]
    post(f"gate-exceptions/{problem['id']}/resolve", {"reason": "Removed"}, 8, 403)
    post(f"gate-exceptions/{problem['id']}/resolve", {"reason": "Unlisted pump removed"}, 4, 200)
    post(f"gate-passes/{gate['id']}/cancel", {"reason": "Wrong vehicle"}, 8, 200)
    post(f"gate-passes/{gate['id']}/release", who=8, expected=409)
    second = post("gate-passes", {**load, "vehicle": "KDB 002B"}, 8)
    for n in [1, 2]:
        post(f"gate-passes/{second['id']}/scan", {"scan_value": f"SN-{n}"}, 8)
    assert get(env, f"gate-passes/{second['id']}/clearance", 8)["ready"]
    assert post(f"gate-passes/{second['id']}/release", who=8, expected=200)["released_by"] == 8
    assert get(env, f"print/gate-passes/{second['id']}", 8).content.startswith(b"%PDF-")


def test_dispatch_works_for_imported_stock_without_location_rows(env):
    client, actor, engine, post = env
    p = project(env)
    permit = approved_permit(env, p)
    with Session(engine) as db:
        db.execute(text("DELETE FROM part_location_stocks"))
        db.commit()
    post("spares-policies", {"region": "Mombasa", "part_id": 1, "location_id": 2, "threshold": 2, "target": 10})
    dispatch = get(env, "records/dispatches")[0]
    assert dispatch["quantity"] == 10 and dispatch["labels"]["policy_id"] == "P-1 · Test spare at Mombasa spares"
    gate = post("gate-passes", {"permit_id": permit["id"], "dispatch_id": dispatch["id"], "vehicle": "KDA", "driver_id": "1", "load_reference": "Spares"}, 8)
    post(f"gate-passes/{gate['id']}/release", who=8, expected=200)
    rows = {x["location"]: x for x in get(env, "reports/stock-valuation", 3)["rows"]}
    assert rows["Mombasa spares"]["on_hand"] == 10 and rows["Kiambu (Juja)"]["on_hand"] == 12
    assert rows["Kiambu (Juja)"]["value"] == "300.00"


def test_technician_region_grant_allows_cross_region_work(env):
    client, actor, engine, post = env
    p = project(env)
    add_user(engine, 13, "technician", "Western")
    body = {"project_id": p["id"], "technician_id": 13, "attended_on": TODAY, "status": "Attended"}
    post("attendance", body, 12, 422)
    put(env, "region-access", {"user_id": 13, "regions": ["Mombasa"]})
    post("attendance", body, 12)
    grants = {x["id"]: x for x in get(env, "region-access")}
    assert (grants[13]["region"], grants[13]["regions"]) == ("Western", ["Mombasa"])
    # Finance already works in every region, so it has nothing to grant.
    assert 3 not in grants
    get(env, "region-access", 3, 403)


def test_technicians_do_not_see_prices_or_other_peoples_claims(env):
    client, actor, engine, post = env
    p = project(env)
    approved_permit(env, p)
    milestone = post("milestones", {"project_id": p["id"], "title": "Handover", "amount": "150", "due_on": TODAY}, 3)
    other = post("expenses", {"project_id": p["id"], "category": "Fuel", "amount": "10", "description": "Office claim"}, 12)
    mine = post("expenses", {"project_id": p["id"], "category": "Meals", "amount": "5", "description": "Site lunch"}, 5)
    assert "amount" not in get(env, "records/milestones", 5)[0] and get(env, "records/milestones", 5)[0]["id"] == milestone["id"]
    assert "value" not in get(env, "records/contracts", 5)[0] and "allowance_budget" not in get(env, "records/projects", 5)[0]
    assert [x["id"] for x in get(env, "table/expenses", 5)["rows"]] == [mine["id"]]
    get(env, f"record/expenses/{other['id']}", 5, 404)
    board = get(env, f"projects/{p['id']}/workspace", 5)
    assert board["financials"] is None and board["stock"] == [] and "invoices" not in board["records"]


# Finance and procurement -----------------------------------------------------

def test_supplier_invoice_is_authorized_then_settled(env):
    from app.models import GoodsReceipt, GoodsReceiptLine
    client, actor, engine, post = env
    with Session(engine) as db:
        db.add(Supplier(id=1, tenant_id=1, name="Pump Supplies Ltd"))
        db.add(PurchaseOrder(id=1, tenant_id=1, supplier_id=1, status=PurchaseOrderStatus.APPROVED))
        db.add(PurchaseOrderLine(id=1, tenant_id=1, purchase_order_id=1, part_id=1, ordered_quantity=4, received_quantity=4, unit_cost=Decimal("10.00")))
        db.add(GoodsReceipt(id=1, tenant_id=1, purchase_order_id=1, grn_number="GRN-1", notes="In"))
        db.add(GoodsReceiptLine(tenant_id=1, goods_receipt_id=1, purchase_order_line_id=1, part_id=1, received_quantity=4, accepted_quantity=4, rejected_quantity=0))
        db.commit()
    line = get(env, "purchase-orders?q=pump", 3)["rows"][0]["lines"][0]
    assert (line["accepted"], line["to_bill"], line["part"]) == (4, 4, "P-1 · Test spare")
    bill = post("supplier-bills", {"region": "Mombasa", "purchase_order_id": 1, "reference": "INV-9", "lines": [{"purchase_order_line_id": line["id"], "quantity": 4, "unit_cost": "10.00"}]}, 3)
    assert get(env, "purchase-orders", 3)["rows"][0]["lines"][0]["to_bill"] == 0
    assert get(env, f"record/supplier-bills/{bill['id']}", 3)["lines"][0]["part"] == "P-1 · Test spare"
    settle = {"payment_reference": "EFT-1", "paid_on": TODAY}
    post(f"supplier-bills/{bill['id']}/settle", settle, 10, 409)
    post(f"supplier-bills/{bill['id']}/pay", who=10, expected=200)
    assert post(f"supplier-bills/{bill['id']}/settle", settle, 3, 200)["status"] == "Paid"
    row = get(env, "reports/supplier-payables", 3)["rows"][0]
    assert (row["supplier"], row["accepted_quantity"], row["billed_quantity"], row["payment_reference"]) == ("Pump Supplies Ltd", 4, 4, "EFT-1")
    assert get(env, "purchase-orders/1/print", 3).content.startswith(b"%PDF-")


def test_vendor_comparison_marks_lowest_and_stores_cannot_approve_orders(env):
    client, actor, engine, post = env
    configure(env)
    add_user(engine, 13, "procurement")
    add_user(engine, 14, "store_manager")
    with Session(engine) as db:
        db.add_all([Supplier(id=1, tenant_id=1, name="Alpha"), Supplier(id=2, tenant_id=1, name="Beta")])
        db.add(PurchaseOrder(id=9, tenant_id=1, supplier_id=1, status=PurchaseOrderStatus.DRAFT))
        db.commit()
    req = post("requisitions", {"region": "Mombasa", "title": "Restock", "lines": [{"part_id": 1, "quantity": 5}]}, 13)
    for supplier, cost, days in [(1, "12.00", 2), (2, "11.00", 9)]:
        post("vendor-quotes", {"requisition_id": req["id"], "supplier_id": supplier, "delivery_days": days, "lines": [{"part_id": 1, "unit_cost": cost}]}, 13)
    view = get(env, f"requisitions/{req['id']}/comparison", 13)
    assert [(x["supplier"], x["lowest"], x["fastest"]) for x in view["quotes"]] == [("Beta", True, False), ("Alpha", False, True)]
    assert sorted(x["line_total"] for x in view["lines"][0]["prices"].values()) == ["55.00", "60.00"]
    actor["id"] = 14
    assert client.post("/api/operations/purchase-orders/9/status", json={"status": "APPROVED"}).status_code == 403
    get(env, "purchase-orders/9/print", 3, 409)


def test_report_totals_names_and_formats(env):
    client, actor, engine, post = env
    p = project(env)
    with Session(engine) as db:
        db.get(m.Project, p["id"]).status = "In Progress"
        db.commit()
    milestone = post("milestones", {"project_id": p["id"], "title": "Supply", "amount": "100"}, 3)
    post(f"milestones/{milestone['id']}/complete", who=12, expected=200)
    invoice = post("invoices", {"milestone_id": milestone["id"], "due_on": (date.today() - timedelta(days=45)).isoformat(), "tax_rate": "16"}, 3)
    post("receipts", {"invoice_id": invoice["id"], "amount": "16", "reference": "R-1", "received_on": TODAY}, 3)
    aging = get(env, "reports/ar-aging", 3)
    assert aging["rows"][0]["customer"] == "Enterprise test client" and aging["rows"][0]["bucket"] == "31-60" and aging["totals"]["outstanding"] == "100.00"
    use = get(env, "reports/contract-utilization", 2)["rows"][0]
    assert (use["contract_value"], use["billed"], use["utilization_percent"], use["collected"]) == ("200.00", "100.00", "50.00", "16.00")
    client_row = get(env, "reports/client-profitability", 3)["rows"][0]
    assert client_row["gross_profit"] == "100.00" and client_row["gross_margin_percent"] == "100.00"
    future = (date.today() + timedelta(days=1)).isoformat()
    assert get(env, f"reports/billing-ledger?date_from={future}", 3)["rows"] == []
    get(env, f"reports/billing-ledger?date_from={future}&date_to={TODAY}", 3, 422)
    from app.erp_reports import CATALOGUE
    for name in CATALOGUE:
        data = get(env, f"reports/{name}")
        assert data["dates"] in {"none", "day", "range"}
        assert get(env, f"reports/{name}?format=pdf").content.startswith(b"%PDF-")
        assert get(env, f"reports/{name}?format=csv").status_code == 200
    get(env, "reports/client-profitability", 5, 403)


def test_spreadsheet_formulas_are_neutralised_but_negative_amounts_are_not():
    from app.routers.erp import safe_cell
    assert safe_cell("=SUM(A1)") == "'=SUM(A1)" and safe_cell("@x") == "'@x" and safe_cell("-cmd") == "'-cmd"
    assert safe_cell("-60.00") == "-60.00" and safe_cell(5) == 5


# Lists, alerts and oversight -------------------------------------------------

def test_every_module_lists_filters_and_searches(env):
    from app.routers.erp import READERS
    client, actor, engine, post = env
    p = project(env)
    approved_permit(env, p)
    for kind in READERS:
        data = get(env, f"table/{kind}?q=test")
        assert {"total", "rows", "statuses"} <= set(data)
        for status in get(env, f"table/{kind}")["statuses"]:
            assert get(env, f"table/{kind}", 1)["total"] >= get(env, f"table/{kind}?status={status}")["total"]
        get(env, f"options/{kind}?q=test")
    assert get(env, f"table/projects?q={p['document_no']}")["total"] == 1
    assert get(env, "table/projects?q=Enterprise")["rows"][0]["labels"]["contract_id"] == "Pump service"
    get(env, "table/permits?status=Nonsense", expected=422)
    assert get(env, "table/employees", 2, 403)["detail"] == "Access denied"


def test_paging_counts_every_match(env):
    client, actor, engine, post = env
    with Session(engine) as db:
        db.add_all([m.Lead(tenant_id=1, region="Mombasa", created_by=2, customer_id=1, title=f"Lead {n}", survey_notes="") for n in range(30)])
        db.commit()
    first, second = get(env, "table/leads", 2), get(env, "table/leads?page=2", 2)
    assert first["total"] == 30 and len(first["rows"]) == 25 and len(second["rows"]) == 5
    assert not {x["id"] for x in first["rows"]} & {x["id"] for x in second["rows"]}
    assert get(env, "table/leads", 9)["total"] == 0


def test_search_finds_document_numbers_customers_and_plain_codes(env):
    q = quote(env)
    for text_ in [q["document_no"], f"QUO-{q['id']}", "enterprise"]:
        found = get(env, f"search?q={text_}", 2)
        assert any(x["kind"] == "quotations" and x["id"] == q["id"] and x["customer"] == "Enterprise test client" for x in found), text_
    assert get(env, f"search?q={q['document_no']}", 9) == []


def test_notifications_follow_the_work_and_remember_what_was_read(env):
    client, actor, engine, post = env
    q = quote(env)
    inbox = get(env, "notifications", 3)
    alert = next(x for x in inbox["items"] if x["module"] == "quotations")
    assert alert["record_id"] == q["id"] and alert["workspace"] == "erp" and not alert["read"]
    assert not any(x["module"] == "quotations" and x["record_id"] == q["id"] for x in get(env, "notifications", 2)["items"])
    post("notifications/read", {"keys": [alert["key"]]}, 3, 200)
    post("notifications/read", {"keys": [alert["key"]]}, 3, 200)
    assert get(env, "notifications", 3)["unread"] == inbox["unread"] - 1
    post(f"quotations/{q['id']}/decision", {"approve": True, "reason": "Agreed"}, 3, 200)
    assert all(x["key"] != alert["key"] for x in get(env, "notifications", 3)["items"])
    assert any(x["title"].endswith("is approved") for x in get(env, "notifications", 2)["items"])
    assert get(env, "notifications", 5)["items"] == []


def test_dashboards_open_for_every_role_that_has_them(env):
    from app.erp_workspaces import WORKSPACES
    client, actor, engine, post = env
    project(env)
    roles = {1: "admin", 2: "contracts", 3: "finance", 4: "hsseq", 5: "technician", 6: "hr_officer", 8: "yard", 11: "managing_director", 12: "projects"}
    for key, config in WORKSPACES.items():
        for user_id, role in roles.items():
            data = get(env, f"dashboard?workspace={key}", user_id, 200 if role in config["roles"] else 403)
            if role in config["roles"]:
                assert get(env, f"context?workspace={key}", user_id)["navigation"], (key, role)
    board = get(env, "dashboard?workspace=executive", 11)
    values = {x["label"]: x["value"] for x in board["cards"]}
    assert values["Active contracts"] == 1 and values["Juja stock value (KES)"] == "550.00"
    assert {x["key"] for x in board["charts"]} == {"regional-revenue", "monthly", "projects", "aging"}
    get(env, "dashboard?workspace=executive", 3, 403)


def test_key_account_setup_adds_names_once_and_no_figures(env):
    client, actor, engine, post = env
    post("organization/setup", {}, 3, 403)
    with Session(engine) as db:
        db.add(Customer(id=50, tenant_id=1, name="Vivo Energy Kenya Ltd"))
        db.commit()
    first = post("organization/setup", {}, 1, 200)
    assert "TotalEnergies" in first["created"] and "Vivo Energy" not in first["created"]
    assert all(x["exists"] for x in first["stores"]) and first["missing_key_accounts"] == []
    assert post("organization/setup", {}, 1, 200)["created"] == []
    with Session(engine) as db:
        assert db.scalar(select(m.Contract.id)) is None and db.scalar(select(Location.id).where(Location.name == "Western Regional Spares"))
        assert db.scalar(select(o.KeyAccount.customer_id).where(o.KeyAccount.display_name == "Vivo Energy")) == 50
    directory = get(env, "customers", 2)
    assert directory["rows"][0]["key_account"] and directory["total"] == 4


def test_staff_see_only_their_own_hr_record(env):
    client, actor, engine, post = env
    assert get(env, "my/hr", 5)["profile"] is None
    post("my/leave-requests", {"starts_on": TODAY, "ends_on": TODAY, "days": "1", "reason": "Family"}, 5, 409)
    post("employees", {"region": "Mombasa", "user_id": 5, "name": "Field tech", "emergency_contact": "Private number", "leave_balance": "10", "job_title": "Technician"}, 6)
    request = post("my/leave-requests", {"starts_on": TODAY, "ends_on": TODAY, "days": "1", "reason": "Family"}, 5)
    mine = get(env, "my/hr", 5)
    assert mine["profile"]["leave_balance"] in {"10.00", 10.0} and len(mine["requests"]) == 1 and "Private number" not in str(mine)
    post(f"hr-requests/{request['id']}/decision", {"approve": True, "reason": "Enjoy"}, 7, 200)
    repeat = post("my/leave-requests", {"starts_on": TODAY, "ends_on": TODAY, "days": "1", "reason": "Again"}, 5)
    post(f"hr-requests/{repeat['id']}/decision", {"approve": True, "reason": "Duplicate"}, 7, 409)
    assert all(x["type"] != "hr requests" for x in get(env, "reports/approval-decisions", 3)["rows"])


def test_employee_update_keeps_private_values_out_of_the_audit_trail(env):
    client, actor, engine, post = env
    row = post("employees", {"region": "Mombasa", "user_id": 5, "name": "Field tech", "emergency_contact": "Old number", "leave_balance": "10"}, 6)
    put(env, f"employees/{row['id']}", {"name": "Field tech", "emergency_contact": "New number", "region": "Mombasa", "active": True, "reason": "Moved house"}, 6)
    with Session(engine) as db:
        entries = " ".join(x.detail or "" for x in db.scalars(select(AuditLog)))
        assert "emergency_contact" in entries and "New number" not in entries
        assert db.get(m.Employee, row["id"]).emergency_contact == "New number"


def test_incident_closure_ticket_assignment_and_service_level(env):
    client, actor, engine, post = env
    p = project(env)
    incident = post("incidents", {"project_id": p["id"], "severity": "High", "occurred_on": TODAY, "description": "Slip", "corrective_action": "Matting"}, 12)
    post(f"incidents/{incident['id']}/close", {"reason": "Matting fitted"}, 12, 403)
    assert post(f"incidents/{incident['id']}/close", {"reason": "Matting fitted"}, 4, 200)["status"] == "Closed"
    asset = post("assets", {"project_id": p["id"], "part_id": 1, "serial_number": "A-1", "warranty_until": TODAY, "amc_until": None, "next_service_on": TODAY}, 12)
    ticket = post("service-tickets", {"asset_id": asset["id"], "priority": "Urgent", "description": "No flow"}, 2)
    due = datetime.fromisoformat(ticket["due_at"])
    assert timedelta(hours=3, minutes=55) < due - datetime.now(timezone.utc).replace(tzinfo=None) < timedelta(hours=4, minutes=5)
    post(f"service-tickets/{ticket['id']}/assign", {"assigned_to": 3}, 12, 422)
    assert post(f"service-tickets/{ticket['id']}/assign", {"assigned_to": 5}, 12, 200)["assigned_to"] == 5
    with Session(engine) as db:
        db.get(m.ServiceTicket, ticket["id"]).due_at = datetime(2026, 1, 1)
        db.commit()
    assert any(x["key"].startswith("sla:") for x in get(env, "notifications", 12)["items"])


def test_site_survey_moves_the_opportunity_on(env):
    client, actor, engine, post = env
    lead = post("leads", {"region": "Mombasa", "customer_id": 1, "title": "Irrigation"}, 2)
    body = {"lead_id": lead["id"], "surveyed_on": TODAY, "water_source": "Borehole", "flow_m3h": "12.5", "head_m": "60", "conditions": "Rocky access", "recommendations": "Submersible"}
    post("site-surveys", body, 2)
    assert get(env, "table/leads?status=Surveyed", 2)["total"] == 1
    post("site-surveys", body, 9, 403)


def test_support_can_unlock_but_not_outside_its_region(env):
    client, actor, engine, post = env
    add_user(engine, 13, "user_support")
    with Session(engine) as db:
        db.add(LoginFailure(email="u5@example.com", failures=5, locked_until=datetime.now(timezone.utc) + timedelta(hours=1)))
        db.commit()
    assert next(x for x in get(env, "support/users", 13) if x["id"] == 5)["locked"]
    post("support/users/9/unlock", who=13, expected=403)
    post("support/users/5/unlock", who=13, expected=200)
    assert not next(x for x in get(env, "support/users", 13) if x["id"] == 5)["locked"]


def test_attachments_can_live_in_the_database(env, monkeypatch, tmp_path):
    client, actor, engine, post = env
    q = quote(env)
    monkeypatch.setenv("ERP_DOCUMENT_STORAGE", "database")
    actor["id"] = 2
    stored = client.post(f"/api/erp/documents/quotations/{q['id']}", files=PDF).json()
    with Session(engine) as db:
        assert db.scalar(select(o.DocumentBlob.content)).startswith(b"%PDF-")
    monkeypatch.setenv("ERP_DOCUMENT_STORAGE", "local")
    assert get(env, f"document/{stored['id']}/download", 2).content.startswith(b"%PDF-")
    health = get(env, "system-health")
    assert health["attachments"] == {"count": 1, "bytes": len(PDF["file"][1]), "missing": []}
    get(env, "system-health", 3, 403)


def test_render_defaults_to_database_attachments(monkeypatch):
    from app.erp_storage import storage_mode
    monkeypatch.delenv("ERP_DOCUMENT_DIR", raising=False)
    monkeypatch.delenv("ERP_DOCUMENT_STORAGE", raising=False)
    assert storage_mode() == "local"
    monkeypatch.setenv("RENDER", "true")
    assert storage_mode() == "database"
    monkeypatch.setenv("ERP_DOCUMENT_DIR", "/data/erp")
    assert storage_mode() == "local"


def test_every_printable_record_renders(env):
    client, actor, engine, post = env
    p = project(env)
    permit = approved_permit(env, p)
    post(f"projects/{p['id']}/start", who=12, expected=200)
    milestone = post("milestones", {"project_id": p["id"], "title": "All <work> & testing", "amount": "200"}, 3)
    post(f"milestones/{milestone['id']}/complete", who=12, expected=200)
    put(env, "settings", {"warehouse_id": 1, "minimum_margin": "20", "maximum_discount": "10", "director_threshold": "100000", "company_name": "Western Pumps", "company_address": "Juja", "default_tax_rate": "16", "payment_instructions": "Pay by EFT", "quote_terms": "30 days"})
    invoice = post("invoices", {"milestone_id": milestone["id"], "due_on": TODAY}, 3)
    assert invoice["tax"] == 32.0
    receipt = post("receipts", {"invoice_id": invoice["id"], "amount": "100", "reference": "P-1", "received_on": TODAY}, 3)
    credit = post("credit-notes", {"invoice_id": invoice["id"], "amount": "10", "reason": "Goodwill"}, 3)
    post(f"projects/{p['id']}/complete", {"checklist_passed": True, "commissioning_passed": True, "stock_reconciled": True, "client_signoff": "Client"}, 12, 200)
    closure = post(f"projects/{p['id']}/close-financials", who=7)
    for path in [f"permits/{permit['id']}", f"invoices/{invoice['id']}", f"receipts/{receipt['id']}", f"credit-notes/{credit['id']}", f"closures/{closure['id']}", "quotations/1"]:
        assert get(env, f"print/{path}").content.startswith(b"%PDF-"), path
    get(env, f"print/employees/{p['id']}", expected=404)


def test_governance_views_match_enforced_roles(env):
    matrix = get(env, "permission-matrix")
    assert "hr_officer" in next(x for x in matrix["modules"] if x["name"] == "employees")["roles"]
    get(env, "permission-matrix", 5, 403)
    board = get(env, "contracts/1/workspace", 2, 404)
    p = project(env)
    board = get(env, f"contracts/{p['contract_id']}/workspace", 2)
    assert board["utilization"]["utilization_percent"] == "0.00" and len(board["records"]["projects"]) == 1


def test_attachment_rights_follow_the_module_and_include_the_administrator(env):
    client, actor, _, post = env
    q = quote(env)
    actor["id"] = 1
    assert client.post(f"/api/erp/documents/quotations/{q['id']}", files=PDF).status_code == 201
    assert get(env, f"record/quotations/{q['id']}")["can_attach"] is True
    p = project(env)
    # HR reads projects for its closure report but does not add evidence to them.
    assert get(env, f"record/projects/{p['id']}", who=7)["can_attach"] is False
    assert client.post(f"/api/erp/documents/projects/{p['id']}", files=PDF).status_code == 403


def test_contract_terms_name_their_sites(env):
    _, _, _, post = env
    p = project(env)
    site = post("customer-sites", {"region": "Mombasa", "customer_id": 1, "name": "Changamwe depot", "address": "Refinery Road"}, 2)
    terms = post("contract-terms", {"contract_id": p["contract_id"], "scope_text": "Pump service", "starts_on": TODAY,
                                    "ends_on": (date.today() + timedelta(days=365)).isoformat(), "response_hours": 8, "site_ids": [site["id"]]}, 2)
    assert get(env, f"record/contract-terms/{terms['id']}")["labels"]["site_ids"] == "Changamwe depot"


def test_pickers_offer_only_usable_records(env):
    _, _, _, post = env
    p = project(env)
    post("cost-centres", {"project_id": p["id"], "name": "Project budget", "budget": "5000"}, 3)
    office = post("cost-centres", {"department": "Stores", "region": "Mombasa", "fiscal_year": date.today().year, "name": "Stores budget", "budget": "5000"}, 3)
    assert [x["id"] for x in get(env, "options/cost-centres?scope=department", who=3)] == [office["id"]]
    worker = post("employees", {"region": "Mombasa", "user_id": 5, "name": "Field technician", "emergency_contact": "Next of kin", "leave_balance": "10"}, 6)
    leave = post("hr-requests", {"employee_id": worker["id"], "kind": "Leave", "amount": "1", "starts_on": TODAY, "ends_on": TODAY, "reason": "Rest"}, 6)
    travel = post("hr-requests", {"employee_id": worker["id"], "project_id": p["id"], "kind": "Per Diem", "amount": "10", "starts_on": TODAY, "ends_on": TODAY, "reason": "Site"}, 6)
    for row in (leave, travel):
        post(f"hr-requests/{row['id']}/decision", {"approve": True, "reason": "Agreed"}, 7, 200)
    choices = "options/hr-requests?status=Approved&scope=unpaid-perdiem"
    assert [x["id"] for x in get(env, choices, who=3)] == [travel["id"]]
    post("perdiem-payments", {"hr_request_id": travel["id"], "reference": "MP-1", "paid_on": TODAY}, 3)
    assert get(env, choices, who=3) == []


def test_approval_inbox_names_the_module_even_for_hr_requests(env):
    _, _, _, post = env
    worker = post("employees", {"region": "Mombasa", "user_id": 5, "name": "Field technician", "emergency_contact": "Next of kin", "leave_balance": "10"}, 6)
    leave = post("hr-requests", {"employee_id": worker["id"], "kind": "Leave", "amount": "1", "starts_on": TODAY, "ends_on": TODAY, "reason": "Rest"}, 6)
    row = get(env, "approvals?workspace=hr", 7)[0]
    assert (row["module"], row["kind"], row["id"]) == ("hr-requests", "Leave", leave["id"])
    assert get(env, "approvals?workspace=hr", 6) == []


def test_every_page_offered_to_a_role_opens_for_it(env):
    from app.erp_workspaces import VIEWS, WORKSPACES
    _, _, engine, _ = env
    reads = {"approvals": "approvals?workspace={}", "financial-sign-off": "hr/project-closures", "setup": "organization", "support": "support/users",
             "people": "people/overview", "hr-services": "people/services", "hr-work": "people/work", "hr-attendance": "people/attendance", "hr-notices": "people/notices", "payroll": "people/payroll"}
    roles = sorted(set().union(*(x["roles"] for x in WORKSPACES.values())))
    for number, role in enumerate(roles, 50):
        add_user(engine, number, role)
    seen = set()
    for number, role in enumerate(roles, 50):
        for key, config in WORKSPACES.items():
            if role in config["roles"]:
                context = get(env, f"context?workspace={key}", number)
                for view in context["views"]:
                    get(env, reads.get(view, view).format(key), number)
                    seen.add(view)
                for report in context["reports"]:
                    get(env, f"reports/{report['value']}", number)
    assert seen == {"approvals", *VIEWS}
