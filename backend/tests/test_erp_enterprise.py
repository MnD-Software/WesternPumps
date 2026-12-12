from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import erp_advanced_models as a
from app import erp_models as m
from app.models import Part, User
from test_erp_workflows import env, project, approved_permit


def test_multiregion_grants_and_customer_workspace(env):
    client, actor, engine, post = env
    contact = post("contacts", {"region":"Mombasa","customer_id":1,"name":"Site contact","email":"site@example.com"}, 2)
    post("customer-sites", {"region":"Mombasa","customer_id":1,"name":"Mombasa site","address":"Client site","contact_id":contact["id"]}, 2)
    actor["id"] = 9
    assert client.get("/api/erp/records/contacts").json() == []
    assert client.get("/api/erp/customers/1/workspace").status_code == 404
    actor["id"] = 1
    assert client.put("/api/erp/region-access",json={"user_id":9,"regions":["Mombasa"]}).status_code == 200
    actor["id"] = 9
    assert len(client.get("/api/erp/records/contacts").json()) == 1
    dossier = client.get("/api/erp/customers/1/workspace")
    assert dossier.status_code == 200 and dossier.json()["records"]["customer-sites"][0]["name"] == "Mombasa site"
    assert client.get("/api/erp/records/employees").status_code == 403
    actor["id"] = 1
    assert client.put("/api/erp/region-access",json={"user_id":9,"regions":[]}).status_code == 200
    actor["id"] = 9
    assert client.get("/api/erp/records/contacts").json() == []


def test_bom_reservation_reduces_available_stock_and_is_reversible(env):
    client, actor, engine, post = env
    p = project(env)
    bom = post("contract-bom",{"contract_id":p["contract_id"],"part_id":1,"quantity":20},2)
    with Session(engine) as db:
        assert db.get(Part,1).allocated_quantity == 20
    post("contract-bom",{"contract_id":p["contract_id"],"part_id":1,"quantity":3},2,409)
    post(f"contract-bom/{bom['id']}/release",who=1,expected=200)
    post(f"contract-bom/{bom['id']}/release",who=1,expected=409)
    with Session(engine) as db:
        assert db.get(Part,1).allocated_quantity == 0


def test_commissioning_blocks_completion_until_measurements_pass(env):
    client, actor, engine, post = env
    p = project(env)
    approved_permit(env,p)
    post(f"projects/{p['id']}/start",who=12,expected=200)
    test = post("commissioning",{"project_id":p["id"],"name":"Pressure test","unit":"bar","minimum":"2.0","maximum":"4.0"},12)
    completion={"checklist_passed":True,"commissioning_passed":True,"stock_reconciled":True,"client_signoff":"Client"}
    post(f"projects/{p['id']}/complete",completion,12,409)
    failed=post(f"commissioning/{test['id']}/measure",{"measured":"1.0"},5,200)
    assert failed["result"] == "Failed"
    post(f"projects/{p['id']}/complete",completion,12,409)
    passed=post(f"commissioning/{test['id']}/measure",{"measured":"3.25"},5,200)
    assert passed["result"] == "Passed"
    post(f"projects/{p['id']}/complete",completion,12,200)


def test_amc_visit_generates_next_within_validity_and_closes(env):
    client, actor, engine, post=env
    p=project(env)
    asset=post("assets",{"project_id":p["id"],"part_id":1,"serial_number":"ASSET-1","warranty_until":str(date.today()+timedelta(days=365)),"amc_until":str(date.today()+timedelta(days=45)),"next_service_on":str(date.today())},12)
    plan=post("service-plans",{"asset_id":asset["id"],"interval_days":30,"response_hours":24,"next_due":str(date.today())},12)
    actor["id"]=12
    visit=client.get("/api/erp/records/service-visits").json()[0]
    post(f"service-visits/{visit['id']}/complete",{"completed_on":str(date.today()),"notes":"Preventive service completed"},12,200)
    visits=client.get("/api/erp/records/service-visits").json()
    assert len(visits)==2 and sum(v["status"]=="Scheduled" for v in visits)==1
    post(f"service-visits/{visit['id']}/complete",{"completed_on":str(date.today()),"notes":"Duplicate"},12,409)


def test_leave_allocation_comment_search_and_hr_permissions(env):
    client,actor,engine,post=env
    employee=post("employees",{"region":"Mombasa","user_id":5,"name":"Confidential technician","emergency_contact":"Secret phone","leave_balance":"10"},6)
    post("leave-allocations",{"employee_id":employee["id"],"year":date.today().year,"days":"21","reason":"Annual entitlement"},7)
    post("leave-allocations",{"employee_id":employee["id"],"year":date.today().year,"days":"21","reason":"Duplicate"},7,409)
    with Session(engine) as db:
        assert db.get(m.Employee,employee["id"]).leave_balance==Decimal("31")
    actor["id"]=2
    results=client.get("/api/erp/search?q=Confidential").json()
    assert results==[]
    post(f"comments/employees/{employee['id']}",{"body":"HR restricted note"},2,403)
    post(f"comments/employees/{employee['id']}",{"body":"HR restricted note"},6)
    actor["id"]=6
    timeline=client.get(f"/api/erp/timeline/employees/{employee['id']}")
    assert timeline.status_code==200 and timeline.json()["comments"][0]["body"]=="HR restricted note"


def test_approval_inbox_excludes_self_and_wrong_roles(env):
    from test_erp_workflows import quote
    client,actor,engine,post=env
    q=quote(env)
    actor["id"]=3
    assert any(x["module"]=="quotations" and x["id"]==q["id"] for x in client.get("/api/erp/approvals").json())
    actor["id"]=7
    assert client.get("/api/erp/approvals").json()==[]
    actor["id"]=2
    assert client.get("/api/erp/approvals").json()==[]


def test_document_versions_require_same_record(env):
    from test_erp_workflows import quote
    client,actor,engine,post=env
    q=quote(env)
    actor["id"]=2
    docs=[]
    for n in [1,2]:
        r=client.post(f"/api/erp/documents/quotations/{q['id']}",files={"file":(f"quote-{n}.pdf",b"%PDF-1.4\nTest", "application/pdf")})
        assert r.status_code==201
        docs.append(r.json())
    post("document-versions",{"document_id":docs[1]["id"],"previous_document_id":docs[0]["id"],"reason":"Revised signature"},2)
    post("document-versions",{"document_id":docs[1]["id"],"previous_document_id":docs[0]["id"],"reason":"Duplicate"},2,409)
    preview=client.get(f"/api/erp/document/{docs[1]['id']}/preview")
    assert preview.status_code==200 and preview.headers["cache-control"]=="no-store"


def test_enterprise_migration_preserves_existing_records():
    from importlib.util import spec_from_file_location,module_from_spec
    from pathlib import Path
    from sqlalchemy import create_engine,inspect
    from alembic.operations import Operations
    from alembic.migration import MigrationContext
    from app.db import Base
    engine=create_engine("sqlite:///:memory:")
    advanced={x.__tablename__ for x in a.ADVANCED_MODELS}|{a.SessionRevocation.__tablename__}
    Base.metadata.create_all(engine,tables=[t for t in Base.metadata.sorted_tables if t.name not in advanced])
    path=Path(__file__).resolve().parents[1]/"alembic"/"versions"/"0006_enterprise_workspace.py"
    spec=spec_from_file_location("migration_enterprise",path);mod=module_from_spec(spec);spec.loader.exec_module(mod)
    with engine.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            mod.upgrade();mod.upgrade()
    assert advanced.issubset(set(inspect(engine).get_table_names()))


def test_serialized_replenishment_requires_complete_scan_and_preserves_identity(env):
    from app.models import ItemInstance, ItemStatus
    client,actor,engine,post=env
    p=project(env)
    permit=approved_permit(env,p)
    with Session(engine) as db:
        db.get(Part,1).tracking_type="INDIVIDUAL"
        db.add_all([ItemInstance(tenant_id=1,part_id=1,serial_number=f"SERIAL-{n}",barcode_value=f"SCAN-{n}",location_id=1,status=ItemStatus.AVAILABLE) for n in [1,2]])
        db.commit()
    post("spares-policies",{"region":"Mombasa","part_id":1,"location_id":2,"threshold":2,"target":4})
    actor["id"]=1
    dispatch=client.get("/api/erp/records/dispatches").json()[0]
    gate=post("gate-passes",{"permit_id":permit["id"],"dispatch_id":dispatch["id"],"vehicle":"TEST","driver_id":"Driver","load_reference":"Scanned equipment"},8)
    post(f"gate-passes/{gate['id']}/release",who=8,expected=409)
    post(f"dispatches/{dispatch['id']}/pick",{"scan_value":"SCAN-1"})
    post(f"dispatches/{dispatch['id']}/pick",{"scan_value":"SCAN-1"},expected=409)
    post(f"dispatches/{dispatch['id']}/pick",{"scan_value":"SERIAL-2"})
    post(f"gate-passes/{gate['id']}/release",who=8,expected=409)
    for n in [1,2]:
        post(f"gate-passes/{gate['id']}/scan",{"scan_value":f"SCAN-{n}"},8)
    post(f"gate-passes/{gate['id']}/release",who=8,expected=200)
    with Session(engine) as db:
        serials=db.scalars(select(ItemInstance)).all()
        assert all(x.location_id==2 and x.status==ItemStatus.AVAILABLE for x in serials)
        assert db.get(Part,1).quantity_on_hand==22


def test_support_reset_revokes_existing_jwt(env,monkeypatch):
    from app.deps import get_current_user
    from app.config import settings
    from app.security import create_access_token
    from fastapi import HTTPException
    from starlette.requests import Request
    import pytest
    client,actor,engine,post=env
    token=create_access_token("5")
    with Session(engine) as db:
        db.add(User(id=13,tenant_id=1,email="support@example.com",role="user_support",region="Mombasa",password_hash="unused"));db.commit()
    post("support/users/5/reset",{"new_password":"Temporary#45678"},13,200)
    monkeypatch.setattr(settings,"disable_auth",False)
    request=Request({"type":"http","headers":[]})
    with Session(engine) as db:
        with pytest.raises(HTTPException) as denied:
            get_current_user(request,db,token)
        assert denied.value.status_code==401
        fresh=create_access_token("5")
        assert get_current_user(request,db,fresh).id==5
