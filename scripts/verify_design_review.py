"""Browser regression checks for the original theme and departmental separation.
Run after scripts/preview_workspace.py is listening on port 8021.
"""
from pathlib import Path
import json
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend/devdata/browser-tools"))
from playwright.sync_api import sync_playwright, expect

BASE = "http://localhost:8021"
OUT = ROOT / "backend/devdata/design-review"
OUT.mkdir(parents=True, exist_ok=True)
result = {"errors": [], "screens": [], "checks": []}
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    context = browser.new_context(viewport={"width": 1440, "height": 1000})
    context.route("https://*.onrender.com/**", lambda route: route.abort())
    page = context.new_page()
    page.on("pageerror", lambda error: result["errors"].append(str(error)))
    # Authentication stays enabled: every check uses a real isolated demo account.
    login = context.request.post(BASE + "/auth/login", form={"username": "admin@demo.example.com", "password": "Preview-2026"})
    assert login.ok, login.text()
    token = login.json()["access_token"]
    context.add_init_script("localStorage.setItem('access_token', " + json.dumps(token) + ");")
    for key in ["crm", "erp", "hr", "executive", "field"]:
        print("Checking desktop:", key, flush=True)
        page.goto(BASE + "/" + key)
        expect(page.get_by_role("heading", name="Dashboard", exact=True)).to_be_visible(timeout=60000)
        expect(page.locator(".wk-cards-grid")).to_be_visible(timeout=60000)
        assert page.locator(".app-sider, .mobile-bottom-nav").count() == 0
        theme = page.evaluate("({mode: document.documentElement.dataset.theme, font: getComputedStyle(document.querySelector('h1')).fontFamily, surface: getComputedStyle(document.querySelector('.wk-panel')).backgroundImage})")
        assert theme["mode"] == "dark", theme
        assert "Orbitron" in theme["font"], theme
        assert "gradient" in theme["surface"], theme
        if page.locator(".wk-chart").count():
            page.locator(".recharts-surface").first.wait_for(timeout=30000)
        page.screenshot(path=str(OUT / (key + "-desktop.png")), full_page=True, animations="disabled")
        result["screens"].append({"app": key, **theme})
    page.goto(BASE + "/inventory")
    expect(page.locator(".app-sider")).to_be_visible(timeout=60000)
    expect(page.locator(".ant-card").first).to_be_visible(timeout=60000)
    assert "Space Grotesk" in page.evaluate("getComputedStyle(document.body).fontFamily")
    page.screenshot(path=str(OUT / "inventory-desktop.png"), full_page=True, animations="disabled")
    result["checks"].append("Existing inventory retains the same original theme")
    page.goto(BASE + "/hr/invoices")
    expect(page.get_by_role("heading", name="Page not found")).to_be_visible()
    result["checks"].append("HR rejects a manually typed invoice address")
    page.evaluate("sessionStorage.setItem('wp_region_crm', 'Mombasa')")
    page.goto(BASE + "/crm/leads?view=list&q=never-match-review&page=2")
    expect(page.get_by_role("button", name="Clear filters", exact=True)).to_be_visible(timeout=60000)
    page.get_by_role("button", name="Clear filters", exact=True).click()
    expect(page).to_have_url(BASE + "/crm/leads?view=list")
    assert page.evaluate("sessionStorage.getItem('wp_region_crm')") is None
    expect(page.locator(".wk-list-summary")).to_contain_text("of", timeout=30000)
    page.get_by_role("button", name="Refresh", exact=False).click()
    expect(page.get_by_role("button", name="Refresh", exact=False)).to_be_enabled(timeout=30000)
    result["checks"].append("Clear filters and refresh recover the populated list")
    # Theme switching is exercised through the same account control users see.
    page.get_by_role("button", name="Account:").click()
    page.get_by_text("Light theme", exact=True).click()
    expect(page.locator("html")).to_have_attribute("data-theme", "light")
    page.evaluate("window.scrollTo(0, 0)")
    page.screenshot(path=str(OUT / "crm-light.png"), full_page=True, animations="disabled")
    page.get_by_role("button", name="Account:").click()
    page.get_by_text("Dark theme", exact=True).click()
    for key in ["crm", "erp", "hr"]:
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(BASE + "/" + key)
        expect(page.get_by_role("heading", name="Dashboard", exact=True)).to_be_visible()
        expect(page.locator(".wk-cards-grid")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), key
        page.get_by_role("button", name="Open menu", exact=True).click()
        expect(page.get_by_role("navigation")).to_be_visible()
        assert page.locator(".wk-nav-drawer .ant-drawer-content-wrapper").bounding_box()["width"] <= 354
        page.screenshot(path=str(OUT / (key + "-phone-menu.png")), full_page=False, animations="disabled")
    result["checks"].append("CRM, ERP and HR phone navigation has no horizontal overflow")
    context.close()
    # Role checks use separate browser storage to prevent cached admin data.
    for account, key in [("hr", "hr"), ("contracts", "crm"), ("finance", "erp")]:
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000})
        auth = ctx.request.post(BASE + "/auth/login", form={"username": account + "@demo.example.com", "password": "Preview-2026"})
        assert auth.ok, auth.text()
        ctx.add_init_script("localStorage.setItem('access_token', " + json.dumps(auth.json()["access_token"]) + ");")
        tab = ctx.new_page()
        tab.on("pageerror", lambda error: result["errors"].append(str(error)))
        tab.goto(BASE + "/" + key)
        expect(tab.get_by_role("heading", name="Dashboard", exact=True)).to_be_visible(timeout=60000)
        expect(tab.locator(".wk-cards-grid")).to_be_visible(timeout=60000)
        assert tab.locator(".app-sider, .mobile-bottom-nav").count() == 0
        result["checks"].append(account + " account opens its own standalone application")
        ctx.close()
    browser.close()
(OUT / "results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps(result, indent=2))
assert not result["errors"], result["errors"]
