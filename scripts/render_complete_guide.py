"""Print the standalone HTML guide in local Edge and verify the resulting PDF."""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend/devdata/browser-tools"))
from playwright.sync_api import sync_playwright

OUT = ROOT / "backend/devdata/hr-release-validation"
OUT.mkdir(parents=True, exist_ok=True)
TARGET = ROOT / "docs/Western_Pumps_Workspace_User_Guide.pdf"
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 1300, "height": 950})
    page.goto((ROOT / "frontend/public/user-guide.html").as_uri())
    assert page.locator("section.chapter").count() == 22
    page.screenshot(path=str(OUT / "guide-desktop.png"), full_page=False)
    page.pdf(path=str(TARGET), format="A4", print_background=True, display_header_footer=True,
             header_template='<span></span>', footer_template='<div style="font-size:8px;width:100%;text-align:center;color:#667788">Western Pumps | User guide | <span class="pageNumber"></span> / <span class="totalPages"></span></div>',
             prefer_css_page_size=True)
    page.set_viewport_size({"width": 390, "height": 844})
    page.screenshot(path=str(OUT / "guide-phone.png"))
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    page.get_by_role("textbox", name="Find a guide chapter").fill("salary")
    assert page.locator("section.chapter:not(.hidden)").count() > 0
    browser.close()
try:
    import fitz
    doc = fitz.open(TARGET)
    lengths = []
    for i, page in enumerate(doc):
        text = page.get_text()
        assert len(text.strip()) > 60, f"Unexpected almost-empty PDF page {i + 1}"
        lengths.append(len(text))
        page.get_pixmap(matrix=fitz.Matrix(0.85, 0.85)).save(OUT / f"guide-page-{i+1:02}.png")
    all_text = "\n".join(page.get_text() for page in doc)
    for phrase in ["Kenyan payroll", "Salome", "26,193.75", "Role checklists"]:
        assert phrase in all_text, phrase
    print(json.dumps({"pdf": str(TARGET), "pages": len(doc), "page_text_lengths": lengths, "chapters": 22, "guide_search": "passed", "phone_overflow": "none"}))
except ImportError:
    raise SystemExit("PDF rendered; PyMuPDF is required for page QA")
