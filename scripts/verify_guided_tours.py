"""Check tours without posting business records or using company credentials."""
from pathlib import Path
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend/devdata/browser-tools"))
from playwright.sync_api import sync_playwright, expect

BASE = "http://localhost:8024"
OUT = ROOT / "backend/devdata/guided-tour-validation"
OUT.mkdir(parents=True, exist_ok=True)
result = {"checks": [], "errors": [], "business_mutations": []}

with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    def signed_in(email, phone=False):
        context = browser.new_context(viewport={"width": 390, "height": 844} if phone else {"width": 1536, "height": 1000})
        context.route("https://*.onrender.com/**", lambda route: route.abort())
        response = context.request.post(BASE + "/auth/login", form={"username": email, "password": "Preview-2026"})
        assert response.ok
        token = response.json()["access_token"]
        context.add_init_script("localStorage.setItem('access_token'," + json.dumps(token) + ");")
        page = context.new_page()
        page.on("pageerror", lambda error: result["errors"].append(str(error)))
        page.on("request", lambda request: result["business_mutations"].append({"method": request.method, "path": request.url.split("8024")[-1]}) if request.method not in {"GET", "HEAD", "OPTIONS"} else None)
        return context, page

    hr, page = signed_in("hr@demo.example.com")
    page.goto(BASE + "/hr")
    expect(page.get_by_role("button", name="Start guided tour", exact=True)).to_be_visible(timeout=60000)
    page.get_by_role("button", name="Take a guided tour", exact=True).click()
    tour = page.locator(".ant-tour:visible")
    expect(tour).to_be_visible()
    expect(tour.get_by_text("Welcome to HR & Administration", exact=True)).to_be_visible()
    page.screenshot(path=str(OUT / "hr-tour-desktop.png"))
    tour.get_by_role("button", name="Next", exact=True).click()
    expect(tour.get_by_text("Find your work and region", exact=True)).to_be_visible()
    tour.get_by_role("button", name="Back", exact=True).click()
    expect(tour.get_by_text("Welcome to HR & Administration", exact=True)).to_be_visible()
    visited = []
    for _ in range(20):
        expect(tour).to_be_visible()
        visited.append(page.url.split("8024")[-1])
        if tour.get_by_role("button", name="Finish tour", exact=True).count():
            tour.get_by_role("button", name="Finish tour", exact=True).click()
            break
        tour.get_by_role("button", name="Next", exact=True).click()
    else:
        raise AssertionError("Tour did not finish within 20 steps")
    expect(tour).not_to_be_visible()
    assert "/hr/people" in visited and "/hr/hr-services" in visited and "/hr/payroll" in visited and "/hr/my-hr" in visited
    assert all(path.startswith("/hr") for path in visited)
    page.reload()
    expect(page.get_by_role("heading", name="My HR services", exact=True)).to_be_visible(timeout=60000)
    expect(page.get_by_role("button", name="Start guided tour", exact=True)).not_to_be_visible()
    page.get_by_role("button", name="Take a guided tour", exact=True).click()
    expect(tour).to_be_visible()
    page.keyboard.press("Escape")
    expect(tour).not_to_be_visible()
    result["checks"].append("HR tour has permitted routes, Next/Back, completion, replay and Escape")

    # A visible personnel form must remain intact when a tour is requested.
    page.goto(BASE + "/hr/people")
    expect(page.get_by_role("heading", name="People & employment", exact=True)).to_be_visible(timeout=60000)
    buttons = page.get_by_role("button", name="Personnel file", exact=True)
    expect(buttons).not_to_have_count(0, timeout=30000)
    assert buttons.count() > 0
    buttons.nth(0).click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible()
    dialog.get_by_label("Department", exact=True).fill("Unsubmitted tour check")
    page.get_by_role("button", name="Take a guided tour", exact=True).dispatch_event("click")
    expect(page.get_by_text("Finish or close the open form or dialog before starting a tour.", exact=True)).to_be_visible()
    expect(dialog.get_by_label("Department", exact=True)).to_have_value("Unsubmitted tour check")
    expect(tour).not_to_be_visible()
    dialog.get_by_role("button", name="Close", exact=True).click()
    result["checks"].append("Open personnel form blocks tour start and preserves unsaved input")

    technician, staff = signed_in("nairobi@demo.example.com", phone=True)
    staff.goto(BASE + "/field")
    expect(staff.get_by_role("button", name="Take a guided tour", exact=True)).to_be_visible(timeout=60000)
    staff.get_by_role("button", name="Take a guided tour", exact=True).click()
    phone_tour = staff.locator(".ant-tour:visible")
    expect(phone_tour).to_be_visible()
    staff.screenshot(path=str(OUT / "technician-tour-phone.png"))
    box = phone_tour.bounding_box()
    assert box and box["x"] >= 0 and box["x"] + box["width"] <= 391
    assert staff.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    phone_paths = []
    for _ in range(20):
        phone_paths.append(staff.url.split("8024")[-1])
        if phone_tour.get_by_role("button", name="Finish tour", exact=True).count():
            phone_tour.get_by_role("button", name="Finish tour", exact=True).click()
            break
        phone_tour.get_by_role("button", name="Next", exact=True).click()
    else:
        raise AssertionError("Phone tour did not finish")
    assert all(path.startswith("/field") for path in phone_paths)
    assert all(not re.search("people|payroll|hr-services|hr-work", path) for path in phone_paths)
    result["checks"].append("Phone technician tour fits the screen and omits private management pages")
    assert not result["errors"], result["errors"]
    assert not result["business_mutations"], result["business_mutations"]
    browser.close()
(OUT / "results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps(result, indent=2))
