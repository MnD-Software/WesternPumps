"""Exercise HR management and employee services in the isolated fictional preview."""
from pathlib import Path
from datetime import date
import json
import sqlite3
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend/devdata/browser-tools"))
from playwright.sync_api import sync_playwright, expect

BASE = "http://localhost:8024"
OUT = ROOT / "backend/devdata/hr-release-validation"
OUT.mkdir(parents=True, exist_ok=True)
with sqlite3.connect(ROOT / "backend/devdata/workspace-preview/preview.db") as db:
    db.execute("UPDATE users SET role='hr_director' WHERE email='hr@demo.example.com'")
    db.commit()

result = {"checks": [], "errors": []}
suffix = uuid.uuid4().hex[:7]
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    context = browser.new_context(viewport={"width": 1536, "height": 1000})
    context.route("https://*.onrender.com/**", lambda route: route.abort())
    def auth(email):
        response = context.request.post(BASE + "/auth/login", form={"username": email, "password": "Preview-2026"})
        assert response.ok, response.status
        return response.json()["access_token"]
    hr_token = auth("hr@demo.example.com")
    employee_token = auth("nairobi@demo.example.com")
    finance_token = auth("finance@demo.example.com")
    def request(method, path, body=None, token=hr_token):
        response = context.request.fetch(BASE + "/api/erp/" + path, method=method, headers={"Authorization": "Bearer " + token}, data=body)
        assert response.ok, (path, response.status, response.text())
        return response.json()
    person = request("GET", "people/me", token=employee_token)["profile"]
    assert person and person["active"]
    overview = request("GET", "people/overview")
    assert len(overview["employees"]) >= 15
    request("PUT", f"people/personnel/{person['id']}", {"employee_number": "DEMO-" + suffix, "department": "Field service", "kra_pin": "A123456789B", "nssf_number": "DEMO-NSSF", "sha_number": "DEMO-SHA"})
    request("POST", "people/notices", {"title": "HR service release " + suffix, "body": "Training notice: use the new employee self-service workspace for requests and documents.", "published": True})
    request("POST", "people/work", {"kind": "Training", "employee_id": person["id"], "title": "Safety refresher " + suffix, "employee_visible": True, "details": {"course": "Safe pump maintenance", "provider": "Fictional training centre"}})
    structures = request("GET", "people/salary-structures")
    if not any(s["employee_id"] == person["id"] for s in structures):
        request("POST", "people/salary-structures", {"employee_id": person["id"], "effective_from": "2026-01-01", "basic_pay": "30000"})
    runs = request("GET", "people/payroll")
    if not runs:
        run = request("POST", "people/payroll", {"period": "2026-12-01", "employee_ids": [person["id"]]})
        request("POST", f"people/payroll/{run['id']}/transition", {"action": "submit", "note": "Training payroll checked"})
        request("POST", f"people/payroll/{run['id']}/transition", {"action": "approve", "note": "Independent training Finance review"}, token=finance_token)
    page = context.new_page()
    page.on("pageerror", lambda error: result["errors"].append(str(error)))
    page.add_init_script("localStorage.setItem('access_token'," + json.dumps(hr_token) + ");")
    for path, heading, screenshot in [("/hr/people", "People & employment", "hr-people-desktop"), ("/hr/hr-services", "HR service desk", "hr-services-desktop"), ("/hr/hr-work", "HR lifecycle", "hr-work-desktop"), ("/hr/payroll", "Kenyan payroll", "hr-payroll-desktop"), ("/executive", "Executive", "hr-director-executive")]:
        page.goto(BASE + path)
        if path == "/executive":
            expect(page.locator(".wk-page")).to_be_visible(timeout=60000)
        else:
            expect(page.get_by_role("heading", name=heading, exact=True)).to_be_visible(timeout=60000)
        page.screenshot(path=str(OUT / (screenshot + ".png")), full_page=False)
        assert page.get_by_text("This application could not be opened", exact=True).count() == 0
    result["checks"].append("Combined HR/director opens HR personnel, services, lifecycle, payroll and Executive")
    employee = browser.new_context(viewport={"width": 1536, "height": 1000})
    employee.route("https://*.onrender.com/**", lambda route: route.abort())
    employee.add_init_script("localStorage.setItem('access_token'," + json.dumps(employee_token) + ");")
    staff = employee.new_page()
    staff.on("pageerror", lambda error: result["errors"].append(str(error)))
    staff.goto(BASE + "/field/my-hr")
    expect(staff.get_by_role("heading", name="My HR services", exact=True)).to_be_visible(timeout=60000)
    staff.get_by_role("button", name="Request an HR service", exact=False).click()
    modal = staff.get_by_role("dialog")
    expect(modal).to_be_visible()
    modal.get_by_label("Service", exact=True).click()
    staff.locator(".ant-select-dropdown:visible").get_by_text("Employment letter", exact=True).and_(staff.locator(":visible")).click()
    modal.get_by_label("Subject", exact=True).fill("Employee browser request " + suffix)
    modal.get_by_label("Details", exact=True).fill("Please prepare an employment confirmation letter for training verification.")
    modal.get_by_role("button", name="Send to HR", exact=True).click()
    expect(modal).not_to_be_visible(timeout=30000)
    expect(staff.get_by_text("Employee browser request " + suffix, exact=True)).to_be_visible(timeout=30000)
    staff.screenshot(path=str(OUT / "employee-services-desktop.png"))
    staff.get_by_role("tab", name="Payslips", exact=True).click()
    expect(staff.get_by_role("button", name="Payslip PDF", exact=False)).to_be_visible()
    with staff.expect_download() as pending:
        staff.get_by_role("button", name="Payslip PDF", exact=False).click()
    pending.value.save_as(str(OUT / "fictional-payslip.pdf"))
    assert (OUT / "fictional-payslip.pdf").read_bytes().startswith(b"%PDF-")
    result["checks"].append("Employee submits HR request and downloads own approved payslip")
    staff.set_viewport_size({"width": 390, "height": 844})
    staff.goto(BASE + "/field/my-hr")
    expect(staff.get_by_role("heading", name="My HR services", exact=True)).to_be_visible(timeout=60000)
    assert staff.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    staff.screenshot(path=str(OUT / "employee-services-phone.png"))
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(BASE + "/hr/people")
    expect(page.get_by_role("heading", name="People & employment", exact=True)).to_be_visible(timeout=60000)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    page.screenshot(path=str(OUT / "hr-people-phone.png"))
    result["checks"].append("Phone personnel and employee-services pages have no page overflow")
    assert not result["errors"], result["errors"]
    browser.close()
(OUT / "browser-results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps(result, indent=2))
