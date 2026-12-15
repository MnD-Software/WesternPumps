"""Verify a source-backed local review. No personal records are printed."""
from pathlib import Path
import json
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend/devdata/browser-tools"))
from playwright.sync_api import sync_playwright, expect
BASE = "http://localhost:8023"
OUT = ROOT / "backend/devdata/company-review-validation"
OUT.mkdir(parents=True, exist_ok=True)
results={"errors":[],"checks":[]}
with sync_playwright() as p:
    browser=p.chromium.launch(channel="msedge",headless=True)
    context=browser.new_context(viewport={"width":1440,"height":1000})
    context.route("https://*.onrender.com/**",lambda route: route.abort())
    auth=context.request.post(BASE+"/auth/login",form={"username":"admin@demo.example.com","password":"Preview-2026"})
    assert auth.ok,auth.text()
    token=auth.json()["access_token"]
    context.add_init_script("localStorage.setItem('access_token',"+json.dumps(token)+");")
    page=context.new_page()
    page.on("pageerror",lambda error:results["errors"].append(str(error)))
    page.goto(BASE+"/erp/company-readiness")
    expect(page.get_by_role("heading",name="Company data readiness",exact=True)).to_be_visible(timeout=60000)
    expect(page.get_by_text("Catalogue items",exact=True)).to_be_visible(timeout=30000)
    for account in ["TotalEnergies", "Galana Energies", "Vivo Energy"]:
        expect(page.get_by_text(account,exact=False).first).to_be_visible(timeout=30000)
    page.screenshot(path=str(OUT/"readiness-desktop.png"),full_page=True,animations="disabled")
    headers={"Authorization":"Bearer "+token}
    readiness=context.request.get(BASE+"/api/erp/company-readiness",headers=headers).json()
    assert readiness["items"]==195
    assert readiness["provisional_logins"]==15
    assert readiness["unconfirmed_balances"]>0 and readiness["missing_costs"]==195
    plan=context.request.get(BASE+"/api/erp/stock-planning?page_size=100",headers=headers)
    assert plan.ok,plan.text()
    assert plan.json()["total"]==195
    assert all(r["location"]=="Kiambu (Juja)" for r in plan.json()["rows"])
    for kind in ["contracts","invoices","receipts","certifications"]:
        response=context.request.get(BASE+"/api/erp/table/"+kind,headers=headers)
        assert response.ok and response.json()["total"]==0,kind
    results["checks"].append("195 source items, 15 inactive technician identifiers, source clients and no invented trading postings")
    page.goto(BASE+"/erp/stock-planning")
    expect(page.get_by_role("heading",name="Replenishment planning")).to_be_visible(timeout=30000)
    expect(page.get_by_role("checkbox",name="Needs attention")).to_be_visible()
    page.get_by_role("checkbox",name="Needs attention").click()
    expect(page).to_have_url(BASE+"/erp/stock-planning?attention=1")
    expect(page.locator(".wk-table")).to_be_visible(timeout=30000)
    page.screenshot(path=str(OUT/"planning-desktop.png"),full_page=True,animations="disabled")
    page.goto(BASE+"/crm/leads?view=list&q=review")
    expect(page.get_by_role("button",name="Save view",exact=True)).to_be_visible(timeout=30000)
    page.get_by_role("button",name="Save view",exact=True).click()
    page.get_by_role("textbox",name="View name").fill("Review search")
    page.get_by_role("dialog").get_by_role("button",name="Save view",exact=True).click()
    expect(page.get_by_role("button",name="Remove view")).to_be_visible()
    page.reload()
    expect(page.get_by_role("button",name="Save view",exact=True)).to_be_visible()
    page.get_by_role("combobox",name="Saved list views").click()
    page.locator(".ant-select-item-option-content").filter(has_text="Review search").click()
    expect(page).to_have_url(BASE+"/crm/leads?view=list&q=review")
    page.get_by_role("button",name="Remove view").click()
    results["checks"].append("Saved view persists across reload, reapplies filters and can be removed")
    page.set_viewport_size({"width":390,"height":844})
    page.goto(BASE+"/erp/stock-planning")
    expect(page.get_by_role("heading",name="Replenishment planning")).to_be_visible()
    expect(page.locator(".wk-cards")).to_be_visible(timeout=30000)
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.screenshot(path=str(OUT/"planning-phone.png"),full_page=True,animations="disabled")
    results["checks"].append("Planning phone cards fit without horizontal page overflow")
    browser.close()
(OUT/"results.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
print(json.dumps(results,indent=2))
assert not results["errors"]
