from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.deps import get_current_user
from app.main import app
from app.models import Customer, Location, Part, PartLocationStock, Tenant, User
from app import erp_models as m


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("ERP_DOCUMENT_DIR", str(tmp_path / "vault"))
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(Tenant(id=1, name="Test", code="TEST"))
        db.add(Tenant(id=2, name="Other", code="OTHER"))
        for i, (role, region) in enumerate([("admin", "Mombasa"), ("contracts", "Mombasa"), ("finance", "Mombasa"), ("hsseq", "Mombasa"), ("technician", "Mombasa"), ("hr_officer", "Mombasa"), ("hr_manager", "Mombasa"), ("yard", "Mombasa"), ("regional_manager", "Western"), ("finance", "Mombasa"), ("managing_director", "Mombasa"), ("projects", "Mombasa")], 1):
            db.add(User(id=i, tenant_id=1, email=f"u{i}@example.com", full_name=f"Staff {i}", role=role, region=region, password_hash="unused", is_active=True))
        db.add(Customer(id=1, tenant_id=1, name="Enterprise test client"))
        db.add(Customer(id=2, tenant_id=2, name="Other tenant customer"))
        db.add_all([Location(id=1, name="Kiambu (Juja)"), Location(id=2, name="Mombasa spares")])
        db.add(Part(id=1, tenant_id=1, sku="P-1", name="Test spare", quantity_on_hand=22, allocated_quantity=0, unit_price=Decimal("25.00"), tracking_type="BATCH"))
        db.add_all([PartLocationStock(part_id=1, location_id=1, quantity_on_hand=20), PartLocationStock(part_id=1, location_id=2, quantity_on_hand=2)])
        db.commit()
    actor = {"id": 1}
    def database():
        with Session(engine, autoflush=False) as db:
            yield db
    from fastapi import Depends
    def current(db=Depends(get_db)):
        u = db.get(User, actor["id"])
        db.info["tenant_id"] = u.tenant_id
        return u
    app.dependency_overrides[get_db] = database
    app.dependency_overrides[get_current_user] = current
    client = TestClient(app)
    def post(path, body=None, who=1, expected=201):
        actor["id"] = who
        response = client.post("/api/erp/" + path, json=body)
        assert response.status_code == expected, response.text
        return response.json()
    yield client, actor, engine, post
    client.close()
    app.dependency_overrides.clear()
    engine.dispose()


def configure(env):
    client, actor, _, _ = env
    actor["id"] = 1
    r = client.put("/api/erp/settings", json={"warehouse_id": 1, "minimum_margin": "20.00", "maximum_discount": "10.00", "director_threshold": "100000.00"})
    assert r.status_code == 200, r.text


def quote(env):
    _, _, _, post = env
    configure(env)
    lead = post("leads", {"region": "Mombasa", "customer_id": 1, "title": "Pump service", "survey_notes": "Survey complete"}, 2)
    return post("quotations", {"lead_id": lead["id"], "lines": [{"part_id": 1, "quantity": 2, "unit_price": "100.00", "discount": "0"}]}, 2)


def project(env):
    client, actor, _, post = env
    q = quote(env)
    post(f"quotations/{q['id']}/decision", {"approve": True, "reason": "Finance reviewed"}, 3, 200)
    actor["id"] = 2
    doc = client.post(f"/api/erp/documents/quotations/{q['id']}", files={"file": ("agreement.pdf", b"%PDF-1.4\nSigned agreement", "application/pdf")})
    assert doc.status_code == 201, doc.text
    contract = post("contracts", {"quotation_id": q["id"], "site": "Client site", "signed_document_id": doc.json()["id"]}, 2)
    return post("projects", {"contract_id": contract["id"], "title": "Install pump", "scheduled_start": datetime.now(timezone.utc).isoformat(), "allowance_budget": "500.00"}, 12)


def approved_permit(env, p):
    client, actor, _, post = env
    post("employees", {"region": "Mombasa", "user_id": 5, "name": "Field tech", "emergency_contact": "Confidential", "leave_balance": "20"}, 6)
    post("attendance", {"project_id": p["id"], "technician_id": 5, "attended_on": str(date.today()), "status": "Attended"}, 12)
    image = io.BytesIO()
    Image.new("RGB", (8, 8), "blue").save(image, format="PNG")
    actor["id"] = 5
    doc = client.post(f"/api/erp/documents/projects/{p['id']}", files={"file": ("attire.png", image.getvalue(), "image/png")})
    assert doc.status_code == 201, doc.text
    payload = {"project_id": p["id"], "technician_id": 5, "valid_from": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(), "valid_until": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(), "photo_id": doc.json()["id"], "jra_signed": True, "ppe": {"boots": True, "garments": True, "helmet": True, "gloves": True}, "jra": [{"task": "Install", "hazard": "Electrical", "controls": "Isolation", "pre_risk": "High", "post_risk": "Low"}]}
    invalid = {**payload, "ppe": {**payload["ppe"], "gloves": False}}
    post("permits", invalid, 5, 422)
    permit = post("permits", payload, 5)
    post(f"permits/{permit['id']}/decision", {"approve": True, "reason": "Photo, JRA and PPE verified"}, 4, 200)
    return permit


def test_crm_finance_project_hr_end_to_end(env):
    client, actor, engine, post = env
    p = project(env)
    assert p["job_id"] > 0
    post(f"projects/{p['id']}/start", who=12, expected=409)
    permit = approved_permit(env, p)
    post(f"projects/{p['id']}/start", who=12, expected=200)
    milestone = post("milestones", {"project_id": p["id"], "title": "Commissioning", "amount": "200.00"}, 3)
    post("invoices", {"milestone_id": milestone["id"], "due_on": str(date.today()), "tax_rate": "16"}, 3, 409)
    post(f"milestones/{milestone['id']}/complete", who=12, expected=200)
    invoice = post("invoices", {"milestone_id": milestone["id"], "due_on": str(date.today()), "tax_rate": "16"}, 3)
    assert invoice["total"] == 232.0 and invoice["tax"] == 32.0
    post("receipts", {"invoice_id": invoice["id"], "amount": "232.01", "reference": "OVER", "received_on": str(date.today())}, 3, 409)
    post("receipts", {"invoice_id": invoice["id"], "amount": "32.00", "reference": "PAY-1", "received_on": str(date.today())}, 3)
    post("credit-notes", {"invoice_id": invoice["id"], "amount": "20.00", "reason": "Adjustment"}, 3)
    actor["id"] = 6
    employee = client.get("/api/erp/records/employees").json()[0]
    request = post("hr-requests", {"employee_id": employee["id"], "project_id": p["id"], "kind": "Per Diem", "amount": "100.00", "starts_on": str(date.today()), "ends_on": str(date.today()), "reason": "Field travel"}, 6)
    post(f"hr-requests/{request['id']}/decision", {"approve": True, "reason": "Within allowance"}, 6, 403)
    post(f"hr-requests/{request['id']}/decision", {"approve": True, "reason": "Within allowance"}, 7, 200)
    post(f"projects/{p['id']}/complete", {"checklist_passed": True, "commissioning_passed": True, "stock_reconciled": True, "client_signoff": "Client representative"}, 12, 200)
    closure = post(f"projects/{p['id']}/close-financials", who=7)
    assert closure["snapshot"]["approved_per_diem"] == "100.00"
    assert closure["snapshot"]["outstanding"] == "180.00"
    assert closure["snapshot"]["credit_notes_excluding_tax"] == "17.24"
    assert closure["snapshot"]["gross_profit"] == "82.76"
    post("expenses", {"project_id": p["id"], "category": "Fuel", "amount": "1.00", "description": "Late expense"}, 12, 409)
    actor["id"] = 3
    r = client.get("/api/erp/reports/ar-aging")
    assert r.status_code == 200 and r.json()["rows"][0]["outstanding"] == "180.00"
    for report in ["project-profitability", "ar-aging", "regional-revenue", "budget-actual", "supplier-payables", "billing-ledger", "stock-valuation", "daily-projects", "daily-hsseq", "financial-completion"]:
        for fmt in ["json", "csv", "pdf"]:
            r = client.get(f"/api/erp/reports/{report}?format={fmt}")
            assert r.status_code == 200, (report, fmt, r.text)
            if fmt == "pdf":
                assert r.content.startswith(b"%PDF-")
    with Session(engine) as db:
        assert db.scalar(select(m.GatePass)) is None


def test_region_tenant_and_hr_isolation(env):
    client, actor, engine, post = env
    q = quote(env)
    actor["id"] = 9
    assert client.get("/api/erp/records/quotations").json() == []
    post("quotations", {"lead_id": q["lead_id"], "lines": [{"part_id": 1, "quantity": 1, "unit_price": "100"}]}, 9, 404)
    assert client.get("/api/erp/records/employees").status_code == 403
    post("leads", {"region": "Western", "customer_id": 2, "title": "Cross tenant"}, 9, 404)
    post("leads", {"region": "Mombasa", "customer_id": 1, "title": "Cross region"}, 9, 403)
    actor["id"] = 7
    assert client.get("/api/erp/reports/daily-hsseq").status_code == 200
    post(f"quotations/{q['id']}/decision", {"approve": True, "reason": "Not allowed"}, 7, 403)


def test_depletion_dedup_and_gated_transfer(env):
    client, actor, engine, post = env
    p = project(env)
    permit = approved_permit(env, p)
    policy = post("spares-policies", {"region": "Mombasa", "part_id": 1, "location_id": 2, "threshold": 2, "target": 10})
    actor["id"] = 1
    dispatches = client.get("/api/erp/records/dispatches").json()
    assert len(dispatches) == 1 and dispatches[0]["quantity"] == 8
    with Session(engine) as db:
        stock = db.scalar(select(PartLocationStock).where(PartLocationStock.location_id == 2))
        stock.quantity_on_hand = 1
        db.commit()
    dispatches = client.get("/api/erp/records/dispatches").json()
    assert len(dispatches) == 1 and dispatches[0]["quantity"] == 9
    gate = post("gate-passes", {"permit_id": permit["id"], "dispatch_id": dispatches[0]["id"], "vehicle": "TEST", "driver_id": "DRIVER", "load_reference": "Picked spares"}, 8)
    post(f"gate-passes/{gate['id']}/release", who=8, expected=200)
    post(f"gate-passes/{gate['id']}/release", who=8, expected=409)
    with Session(engine) as db:
        assert db.scalar(select(PartLocationStock.quantity_on_hand).where(PartLocationStock.location_id == 1)) == 11
        assert db.scalar(select(PartLocationStock.quantity_on_hand).where(PartLocationStock.location_id == 2)) == 10
        assert db.get(Part, 1).quantity_on_hand == 22  # transfer does not change global stock


def test_quote_guardrails_and_independent_approvals(env):
    client, actor, engine, post = env
    q = quote(env)
    assert "Credit limit" in q["approval_reason"]
    # Finance cannot self-approve even when the creator's role has since changed.
    with Session(engine) as db:
        db.get(m.Quotation, q["id"]).created_by = 3
        db.commit()
    post(f"quotations/{q['id']}/decision", {"approve": True, "reason": "Self"}, 3, 403)
    post("contracts", {"quotation_id": q["id"], "site": "Site", "signed_document_id": 999}, 2, 409)
    # Stock that must be bought in is flagged to the approver instead of blocking the sale.
    short = post("quotations", {"lead_id": q["lead_id"], "lines": [{"part_id": 1, "quantity": 23, "unit_price": "100"}]}, 2)
    assert short["status"] == "Pending Approval" and "Stock must be procured: P-1" in short["approval_reason"]


def test_unassigned_technician_cannot_access_project_or_upload(env):
    client, actor, _, post = env
    p = project(env)
    actor["id"] = 5
    assert client.get("/api/erp/records/projects").json() == []
    post("attendance", {"project_id": p["id"], "technician_id": 5, "attended_on": str(date.today()), "status": "Attended"}, 5, 404)
    r = client.post(f"/api/erp/documents/projects/{p['id']}", files={"file": ("bad.png", b"not an image", "image/png")})
    assert r.status_code == 404


def test_supplier_match_uses_cumulative_accepted_grns(env):
    from app.models import GoodsReceipt, GoodsReceiptLine, PurchaseOrder, PurchaseOrderLine, PurchaseOrderStatus, Supplier
    client, actor, engine, post = env
    with Session(engine) as db:
        db.add(Supplier(id=1, tenant_id=1, name="Supplier"))
        db.add(PurchaseOrder(id=1, tenant_id=1, supplier_id=1, status=PurchaseOrderStatus.APPROVED))
        db.add(PurchaseOrderLine(id=1, tenant_id=1, purchase_order_id=1, part_id=1, ordered_quantity=10, received_quantity=5, unit_cost=Decimal("12.34")))
        db.add(GoodsReceipt(id=1, tenant_id=1, purchase_order_id=1, grn_number="GRN-1", notes="Received"))
        db.add(GoodsReceiptLine(tenant_id=1, goods_receipt_id=1, purchase_order_line_id=1, part_id=1, received_quantity=5, accepted_quantity=4, rejected_quantity=1))
        db.commit()
    payload = {"region": "Mombasa", "purchase_order_id": 1, "reference": "S-1", "lines": [{"purchase_order_line_id": 1, "quantity": 3, "unit_cost": "12.34"}]}
    bill = post("supplier-bills", payload, 3)
    assert bill["total"] == 37.02
    post("supplier-bills", {**payload, "reference": "S-2", "lines": [{"purchase_order_line_id": 1, "quantity": 2, "unit_cost": "12.34"}]}, 3, 409)
    post(f"supplier-bills/{bill['id']}/pay", who=3, expected=403)
    post(f"supplier-bills/{bill['id']}/pay", who=10, expected=200)


def test_regional_consumption_triggers_dispatch_and_snapshots_cost(env):
    client, actor, engine, post = env
    p = project(env)
    permit = approved_permit(env, p)
    post(f"projects/{p['id']}/start", who=12, expected=200)
    policy = post("spares-policies", {"region": "Mombasa", "part_id": 1, "location_id": 2, "threshold": 1, "target": 10})
    assert client.get("/api/erp/records/dispatches").json() == []
    post(f"spares-policies/{policy['id']}/consume", {"permit_id": permit["id"], "quantity": 1}, 5, 200)
    actor["id"] = 1
    dispatches = client.get("/api/erp/records/dispatches").json()
    assert len(dispatches) == 1 and dispatches[0]["quantity"] == 9
    with Session(engine) as db:
        cost = db.scalar(select(m.ProjectStockCost))
        assert cost.quantity == 1 and cost.unit_cost == Decimal("25.00")
        db.get(Part, 1).unit_price = Decimal("40.00")
        db.commit()
    actor["id"] = 3
    report = client.get("/api/erp/reports/project-profitability").json()["rows"][0]
    assert report["stock_cost"] == "25.00"


def test_expired_ptw_and_missing_stock_block_gate_release(env):
    client, actor, engine, post = env
    p = project(env)
    permit = approved_permit(env, p)
    post("gate-passes", {"permit_id": permit["id"], "vehicle": "TEST", "driver_id": "Driver", "load_reference": "Free text"}, 8, 422)
    policy = post("spares-policies", {"region": "Mombasa", "part_id": 1, "location_id": 2, "threshold": 2, "target": 10})
    dispatch = client.get("/api/erp/records/dispatches").json()[0]
    gate = post("gate-passes", {"permit_id": permit["id"], "dispatch_id": dispatch["id"], "vehicle": "TEST", "driver_id": "Driver", "load_reference": "Picked stock"}, 8)
    with Session(engine) as db:
        db.get(m.Permit, permit["id"]).valid_until = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=1)
        db.commit()
    post(f"gate-passes/{gate['id']}/release", who=8, expected=409)


def test_procurement_rfq_to_approved_po_and_juja_receipt(env):
    from app.models import Supplier
    client, actor, engine, post = env
    configure(env)
    with Session(engine) as db:
        db.add(Supplier(id=1, tenant_id=1, name="Preferred supplier"))
        db.add(User(id=13, tenant_id=1, role="procurement", email="procurement@example.com", region="Mombasa", password_hash="unused"))
        db.commit()
    req = post("requisitions", {"region": "Mombasa", "title": "Warehouse replenishment", "lines": [{"part_id": 1, "quantity": 5}]}, 13)
    vendor = post("vendor-quotes", {"requisition_id": req["id"], "supplier_id": 1, "delivery_days": 3, "lines": [{"part_id": 1, "unit_cost": "12.34"}]}, 13)
    req = post(f"vendor-quotes/{vendor['id']}/create-po", who=13, expected=200)
    post(f"requisitions/{req['id']}/decision", {"approve": True, "reason": "Not authorized"}, 13, 403)
    post(f"requisitions/{req['id']}/decision", {"approve": True, "reason": "Prices reviewed"}, 3, 200)
    actor["id"] = 1
    po = client.get("/api/operations/purchase-orders").json()[0]
    assert po["id"] == req["purchase_order_id"] and po["status"] == "APPROVED"
    bypass = client.post(f"/api/operations/purchase-orders/{po['id']}/status", json={"status": "APPROVED"})
    assert bypass.status_code == 409
    line = po["lines"][0]
    receipt = client.post(f"/api/operations/purchase-orders/{po['id']}/receipts", json={"grn_number": "ERP-GRN-1", "notes": "Checked at Juja", "lines": [{"purchase_order_line_id": line["id"], "received_quantity": 5, "accepted_quantity": 5, "rejected_quantity": 0}]})
    assert receipt.status_code == 201, receipt.text
    with Session(engine) as db:
        assert db.scalar(select(PartLocationStock.quantity_on_hand).where(PartLocationStock.location_id == 1)) == 25


def test_director_approval_is_sequential(env):
    client, actor, _, post = env
    q = quote(env)
    actor["id"] = 1
    r = client.put("/api/erp/settings", json={"warehouse_id": 1, "minimum_margin": "20", "maximum_discount": "10", "director_threshold": "100"})
    assert r.status_code == 200
    post(f"quotations/{q['id']}/decision", {"approve": True, "reason": "Director cannot skip Finance"}, 11, 403)
    reviewed = post(f"quotations/{q['id']}/decision", {"approve": True, "reason": "Finance reviewed"}, 3, 200)
    assert reviewed["status"] == "Pending Director"
    post(f"quotations/{q['id']}/decision", {"approve": True, "reason": "Finance cannot grant Director approval"}, 3, 403)
    reviewed = post(f"quotations/{q['id']}/decision", {"approve": True, "reason": "Director reviewed"}, 11, 200)
    assert reviewed["status"] == "Approved"


def test_hr_date_validation_and_support_separation(env):
    from app.models import AuditLog
    client, actor, engine, post = env
    employee = post("employees", {"region": "Mombasa", "user_id": 5, "name": "Technician", "emergency_contact": "Private", "leave_balance": "10"}, 6)
    post("hr-requests", {"employee_id": employee["id"], "kind": "Leave", "amount": "5", "starts_on": str(date.today()), "ends_on": str(date.today()), "reason": "Invalid day count"}, 6, 422)
    with Session(engine) as db:
        db.add(User(id=13, tenant_id=1, email="support@example.com", role="user_support", region="Mombasa", password_hash="unused"))
        db.commit()
    actor["id"] = 13
    users = client.get("/api/erp/support/users")
    assert users.status_code == 200 and all(x["region"] == "Mombasa" for x in users.json())
    assert all(x["role"] not in {"admin", "finance", "hr_manager", "hr_officer"} for x in users.json())
    post("support/users/3/reset", {"new_password": "Temporary#45678"}, 13, 403)
    post("support/users/5/reset", {"new_password": "Temporary#45678"}, 13, 200)
    assert client.get("/api/erp/records/employees").status_code == 403
    assert client.get("/api/audit").status_code == 403
    with Session(engine) as db:
        assert db.get(User, 5).must_change_password
        logs = db.scalars(select(AuditLog).where(AuditLog.action == "support_password_reset")).all()
        assert len(logs) == 1 and "Temporary#45678" not in str(logs[0].detail)


def test_additive_migration_preserves_legacy_data_and_mysql_ddl():
    from importlib.util import module_from_spec, spec_from_file_location
    from pathlib import Path
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import inspect
    from sqlalchemy.dialects import mysql
    from sqlalchemy.schema import CreateTable
    engine = create_engine("sqlite:///:memory:")
    legacy = [t for t in Base.metadata.sorted_tables if not t.name.startswith("erp_")]
    Base.metadata.create_all(engine, tables=legacy)
    with engine.begin() as conn:
        conn.execute(Tenant.__table__.insert().values(id=1, name="Preserve", code="PRESERVE"))
        conn.execute(Customer.__table__.insert().values(id=1, tenant_id=1, name="Existing customer"))
        path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "0005_crm_erp.py"
        spec = spec_from_file_location("erp_migration_test", path)
        migration = module_from_spec(spec)
        spec.loader.exec_module(migration)
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
            migration.upgrade()
        assert conn.scalar(select(Customer.name).where(Customer.id == 1)) == "Existing customer"
    assert "erp_quotations" in inspect(engine).get_table_names()
    for table in Base.metadata.sorted_tables:
        if table.name.startswith("erp_"):
            assert "CREATE TABLE" in str(CreateTable(table).compile(dialect=mysql.dialect()))
    engine.dispose()
