from datetime import date, timedelta
from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.orm import Session
import pytest

from app import erp_models as m, hr_models as h
from app.models import User
from app.hr_payroll import PayInput, calculate
from test_erp_workflows import env


def staff(env):
    with Session(env[2]) as db:
        db.get(User, 6).role = "hr_director"
        for uid in [5, 6, 7]:
            db.add(m.Employee(tenant_id=1, region="Mombasa", created_by=1, user_id=uid, name=f"Employee {uid}", emergency_contact="", leave_balance=21, active=True))
        db.add(m.Employee(tenant_id=2, region="Mombasa", created_by=1, user_id=9, name="Other tenant", emergency_contact="", leave_balance=21, active=True))
        db.commit()
        return {x.user_id: x.id for x in db.scalars(select(m.Employee).where(m.Employee.tenant_id == 1))}


def call(env, method, path, body=None, who=6, status=200):
    client, actor, _, _ = env
    actor["id"] = who
    response = client.request(method, "/api/erp/people/" + path, json=body)
    assert response.status_code == status, response.text
    return response


@pytest.mark.parametrize("amount,nssf,shif,ahl,taxable,paye,net", [
    (10000, "600.00", "300.00", "150.00", "8950.00", "0.00", "8950.00"),
    (30000, "1800.00", "825.00", "450.00", "26925.00", "731.25", "26193.75"),
    (100000, "6000.00", "2750.00", "1500.00", "89750.00", "19308.35", "70441.65"),
    (1000000, "6480.00", "27500.00", "15000.00", "951020.00", "292740.35", "658279.65"),
])
def test_kenyan_monthly_payroll_reference_values(amount, nssf, shif, ahl, taxable, paye, net):
    row = calculate(date(2026, 12, 1), PayInput(basic_pay=amount))
    assert [row[k] for k in ["nssf_employee", "shif", "ahl_employee", "taxable_pay", "paye", "net_pay"]] == [nssf, shif, ahl, taxable, paye, net]
    assert row["nssf_employee"] == row["nssf_employer"]
    assert row["ahl_employee"] == row["ahl_employer"]
    assert Decimal(row["employer_cost"]) == amount + Decimal(nssf) + Decimal(ahl) + 50


def test_payroll_rule_dates_tax_bases_reliefs_and_guardrails():
    jan = calculate(date(2026, 1, 1), PayInput(basic_pay=200000))
    feb = calculate(date(2026, 2, 1), PayInput(basic_pay=200000))
    assert jan["nssf_employee"] == "4320.00" and feb["nssf_employee"] == "6480.00"
    row = calculate(date(2026, 12, 1), PayInput(basic_pay=100000, variable_pay=10000, taxable_benefits=5000, registered_pension=50000, mortgage_interest=35000, post_retirement_medical=20000, insurance_relief_premium=40000))
    assert row["ahl_employee"] == "1500.00"  # irregular cash and benefits excluded
    assert row["pension_deductible"] == "30000.00" and row["mortgage_deductible"] == "30000.00" and row["medical_deductible"] == "15000.00"
    assert row["insurance_relief"] == "5000.00"
    nonresident = calculate(date(2026, 12, 1), PayInput(basic_pay=100000, tax_resident=False, insurance_relief_premium=1000))
    assert nonresident["personal_relief"] == "0.00" and nonresident["insurance_relief"] == "0.00"
    with pytest.raises(ValueError, match="verified for 2026"):
        calculate(date(2027, 1, 1), PayInput(basic_pay=100000))
    with pytest.raises(ValueError, match="Deductions exceed"):
        calculate(date(2026, 12, 1), PayInput(basic_pay=10000, other_deductions=10000))
    with pytest.raises(ValueError):
        PayInput(basic_pay=100000, housing_levy_pay=1000)


def test_combined_hr_director_access_is_not_an_administrator(env):
    staff(env)
    client, actor, _, _ = env
    actor["id"] = 6
    for workspace in ["hr", "executive", "crm", "erp"]:
        response = client.get("/api/erp/context", params={"workspace": workspace})
        assert response.status_code == 200, response.text
    assert client.get("/api/erp/context?workspace=field").status_code == 403
    assert client.get("/users").status_code == 403
    assert client.get("/api/erp/region-access").status_code == 403
    assert client.get("/api/erp/permission-matrix").status_code == 200
    assert client.get("/api/erp/reports/regional-revenue").status_code == 200


def test_employee_services_are_private_and_need_independent_decisions(env):
    ids = staff(env)
    row = call(env, "POST", "services", {"category": "Employment letter", "subject": "Request letter", "message": "Please prepare employment confirmation"}, 5, 201).json()
    call(env, "GET", "services", who=5, status=403)
    call(env, "POST", "services", {"employee_id": ids[6], "category": "Employment letter", "subject": "Wrong person", "message": "Must be refused"}, 5, 404)
    call(env, "POST", f"services/{row['id']}/decision", {"status": "Approved", "response": "Checked and approved"}, 6)
    call(env, "POST", f"services/{row['id']}/decision", {"status": "Completed", "response": "Letter prepared and uploaded"}, 6)
    mine = call(env, "GET", "me", who=5).json()
    assert len(mine["services"]) == 1 and mine["services"][0]["status"] == "Completed"
    assert call(env, "GET", "me", who=7).json()["services"] == []
    own = call(env, "POST", "services", {"category": "Salary advance", "subject": "My advance", "message": "Request independent approval", "amount": 1000}, 6, 201).json()
    call(env, "POST", f"services/{own['id']}/decision", {"status": "Approved", "response": "Trying own approval"}, 6, 403)
    assert call(env, "GET", "me", who=5).headers["cache-control"] == "no-store"


def test_personnel_documents_notices_and_attendance_owner_scope(env):
    ids = staff(env)
    call(env, "PUT", f"personnel/{ids[5]}", {"department": "Field", "internal_notes": "Private review", "kra_pin": "A123456789B"})
    assert "internal_notes" not in call(env, "GET", "me", who=5).json()["details"]
    call(env, "GET", f"personnel/{ids[5]}", who=5, status=403)
    notice = call(env, "POST", "notices", {"title": "Safety training", "body": "Attend the scheduled safety induction", "published": True}, status=201).json()
    for _ in range(2):
        call(env, "POST", f"notices/{notice['id']}/acknowledge", who=5)
    call(env, "POST", "clock/in", who=5)
    call(env, "POST", "clock/in", who=5, status=409)
    call(env, "POST", "clock/out", who=5)
    assert len(call(env, "GET", "me", who=5).json()["attendance"]) == 1
    assert call(env, "GET", "me", who=7).json()["attendance"] == []
    client, actor, _, _ = env
    actor["id"] = 6
    uploaded = client.post(f"/api/erp/people/documents/{ids[5]}", data={"title": "Employment contract", "employee_visible": "true"}, files={"file": ("contract.pdf", b"%PDF-1.4\ncontract", "application/pdf")})
    assert uploaded.status_code == 201, uploaded.text
    doc = uploaded.json()["id"]
    actor["id"] = 5
    assert client.get(f"/api/erp/people/documents/{doc}/download").status_code == 200
    actor["id"] = 9
    assert client.get(f"/api/erp/people/documents/{doc}/download").status_code == 404


def test_payroll_snapshot_approval_payslip_export_and_remittance(env):
    ids = staff(env)
    call(env, "PUT", f"personnel/{ids[5]}", {"kra_pin": "A123456789B", "nssf_number": "NSSF-FIXTURE", "sha_number": "SHA-FIXTURE"})
    structure = call(env, "POST", "salary-structures", {"employee_id": ids[5], "effective_from": "2026-01-01", "basic_pay": "30000"}, status=201).json()
    call(env, "POST", "salary-structures", {"employee_id": ids[5], "effective_from": "2026-12-01", "basic_pay": "40000"}, status=409)
    run = call(env, "POST", "payroll", {"period": "2026-12-01", "employee_ids": [ids[5]]}, status=201).json()
    detail = call(env, "GET", f"payroll/{run['id']}").json()
    assert detail["totals"]["net_pay"] == "26193.75"
    line = detail["lines"][0]["id"]
    call(env, "GET", f"payslips/{line}", who=5, status=404)
    call(env, "POST", f"payroll/{run['id']}/transition", {"action": "submit", "note": "Checked the employee inputs"})
    call(env, "POST", f"payroll/{run['id']}/transition", {"action": "approve", "note": "Own approval forbidden"}, status=403)
    call(env, "POST", f"payroll/{run['id']}/transition", {"action": "approve", "note": "Independent finance verification"}, 3)
    pdf = call(env, "GET", f"payslips/{line}", who=5)
    assert pdf.content.startswith(b"%PDF-") and pdf.headers["cache-control"] == "no-store"
    call(env, "GET", f"payslips/{line}", who=9, status=404)
    call(env, "GET", f"payroll/{run['id']}", who=5, status=403)
    exported = call(env, "GET", f"payroll/{run['id']}/export", who=3)
    assert "A123456789B" in exported.text and "26193.75" in exported.text
    remitted = call(env, "POST", f"payroll/{run['id']}/remittances", {"kind": "NSSF", "paid_on": str(date.today()), "reference": "Fixture remittance"}, 3, 201).json()
    assert Decimal(remitted["amount"]) == Decimal(3600)
    call(env, "POST", f"payroll/{run['id']}/remittances", {"kind": "NSSF", "paid_on": str(date.today()), "reference": "Duplicate remittance"}, 3, 409)
    with Session(env[2]) as db:
        db.get(h.SalaryStructure, structure["id"]).values = {"basic_pay": "99999"}
        db.commit()
    assert call(env, "GET", f"payroll/{run['id']}").json()["totals"]["net_pay"] == "26193.75"


def test_hr_lifecycle_requires_clearance_and_independent_offboarding(env):
    ids = staff(env)
    row = call(env, "POST", "work", {"kind": "Offboarding", "employee_id": ids[5], "title": "Clearance", "due_on": str(date.today()), "details": {"checklist": [{"title": "Return tools", "done": True}]}}, status=201).json()
    for stage in ["Open", "In Progress"]:
        call(env, "POST", f"work/{row['id']}/status", {"status": stage, "note": "Clearance step recorded"})
    call(env, "POST", f"work/{row['id']}/status", {"status": "Completed", "note": "Own completion forbidden"}, status=403)
    call(env, "POST", f"work/{row['id']}/status", {"status": "Completed", "note": "Independent clearance verified"}, 7)
    with Session(env[2]) as db:
        assert not db.get(User, 5).is_active and not db.get(m.Employee, ids[5]).active


def test_personnel_and_payroll_do_not_cross_tenants(env):
    staff(env)
    with Session(env[2]) as db:
        foreign = db.scalar(select(m.Employee).where(m.Employee.tenant_id == 2))
        foreign_id = foreign.id
        other = h.PayrollRun(tenant_id=2, region="Mombasa", created_by=9, period=date(2026, 12, 1))
        db.add(other)
        db.commit()
        run_id = other.id
    call(env, "GET", f"personnel/{foreign_id}", status=404)
    call(env, "PUT", f"personnel/{foreign_id}", {"department": "Forbidden"}, status=404)
    call(env, "GET", f"payroll/{run_id}", status=404)
    call(env, "POST", "services", {"employee_id": foreign_id, "category": "General enquiry", "subject": "Forbidden subject", "message": "Another tenant's profile"}, status=404)
