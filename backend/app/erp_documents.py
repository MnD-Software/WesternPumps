"""Printable documents: customer paperwork, yard and safety records, reports."""
import io
from decimal import Decimal
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from reportlab.platypus import Image, KeepTogether, LongTable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.erp_reports import columns, local_day, local_time, totals

NAVY = colors.HexColor("#12304f")
PALE = colors.HexColor("#eef2f7")
RULE = colors.HexColor("#cfd8e3")
MUTED = colors.HexColor("#5b6b7d")
BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=9, leading=12)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8, leading=10.5, textColor=MUTED)
RIGHT = ParagraphStyle("right", parent=BODY, alignment=TA_RIGHT)
HEAD = ParagraphStyle("head", parent=BODY, fontName="Helvetica-Bold", fontSize=15, leading=19, textColor=NAVY)
KIND = ParagraphStyle("kind", parent=HEAD, fontSize=17, leading=21, alignment=TA_RIGHT)
SECTION = ParagraphStyle("section", parent=BODY, fontName="Helvetica-Bold", fontSize=10, leading=13, textColor=NAVY, spaceBefore=6, spaceAfter=4)
DEFAULT_COMPANY = "Western Pumps Service Limited"


def text(value, style=BODY):
    return Paragraph(escape(str(value if value not in (None, "") else "-")).replace("\n", "<br/>"), style)


def amount(value):
    return f"{Decimal(str(value)):,.2f}"


class NumberedCanvas(canvas.Canvas):
    """Adds 'Page x of y', which needs the final page count."""

    def __init__(self, *args, footer="", **kwargs):
        super().__init__(*args, **kwargs)
        self._footer, self._pages = footer, []

    def showPage(self):
        self._pages.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        for number, state in enumerate(self._pages, 1):
            self.__dict__.update(state)
            self.setFont("Helvetica", 7.5)
            self.setFillColor(MUTED)
            self.drawString(36, 22, self._footer)
            self.drawRightString(self._pagesize[0] - 36, 22, f"Page {number} of {len(self._pages)}")
            super().showPage()
        super().save()


def _build(content, title, footer, pagesize=A4):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=pagesize, leftMargin=36, rightMargin=36, topMargin=34, bottomMargin=42, title=title, author=DEFAULT_COMPANY)
    doc.build(content, canvasmaker=lambda *args, **kwargs: NumberedCanvas(*args, footer=footer, **kwargs))
    return buffer.getvalue()


def company_name(config):
    return (config.company_name if config else None) or DEFAULT_COMPANY


def letterhead(config, kind, width):
    contact = [getattr(config, key, None) for key in ("company_address", "company_phone", "company_email")] if config else []
    lines = [x for x in contact if x]
    if config and config.tax_pin:
        lines.append(f"PIN {config.tax_pin}")
    left = [Paragraph(escape(company_name(config)), HEAD)] + [text(x, SMALL) for x in lines]
    table = Table([[left, Paragraph(escape(kind), KIND)]], colWidths=[width * .6, width * .4])
    table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                               ("LINEBELOW", (0, 0), (-1, -1), 1.2, NAVY), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    return [table, Spacer(1, 10)]


def fact_table(facts, width):
    """Label and value pairs, two pairs to a row."""
    cells = [(text(label, SMALL), text(value)) for label, value in facts]
    if len(cells) % 2:
        cells.append(("", ""))
    rows = [[*cells[i], *cells[i + 1]] for i in range(0, len(cells), 2)]
    table = Table(rows, colWidths=[width * .16, width * .34, width * .16, width * .34])
    table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 3), ("TOPPADDING", (0, 0), (-1, -1), 2)]))
    return [table, Spacer(1, 10)]


def grid(header, rows, widths, right=()):
    body = [[Paragraph(f"<font color='white'><b>{escape(str(x))}</b></font>", RIGHT if i in right else BODY) for i, x in enumerate(header)]]
    body += [[text(x, RIGHT if i in right else BODY) for i, x in enumerate(row)] for row in rows]
    table = LongTable(body, colWidths=widths, repeatRows=1)
    table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), NAVY), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]), ("LINEBELOW", (0, 0), (-1, -1), .4, RULE),
                               ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    return table


def total_box(rows, width):
    table = Table([[text(label, RIGHT), Paragraph(f"<b>{escape(value)}</b>", RIGHT)] for label, value in rows], colWidths=[width * .24, width * .2], hAlign="RIGHT")
    table.setStyle(TableStyle([("LINEABOVE", (0, -1), (-1, -1), 1, NAVY), ("BACKGROUND", (0, -1), (-1, -1), PALE)]))
    return [Spacer(1, 6), table, Spacer(1, 12)]


def notes(title, body):
    return KeepTogether([Paragraph(escape(title), SECTION), text(body), Spacer(1, 8)]) if body else Spacer(1, 0)


def signatures(labels, width):
    table = Table([[""] * len(labels), [text(x, SMALL) for x in labels]], colWidths=[width / len(labels)] * len(labels), rowHeights=[38, None])
    table.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, 0), .7, MUTED), ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 14)]))
    return KeepTogether([Spacer(1, 10), table])


PORTRAIT = A4[0] - 72


def document(config, kind, number, facts, content, width=PORTRAIT):
    return _build([*letterhead(config, kind, width), *fact_table(facts, width), *content], f"{kind} {number}", f"{company_name(config)} | {kind} {number}")


def quotation(config, row, number, customer, prepared_by):
    width = PORTRAIT
    lines = [[i, x.get("description") or x.get("sku"), x["quantity"], amount(x["unit_price"]), f"{Decimal(str(x.get('discount') or 0)):g}%", amount(x["line_total"])]
             for i, x in enumerate(row.lines, 1)]
    facts = [("Quotation", number), ("Date", local_day(row.created_at)), ("Customer", customer), ("Valid until", row.valid_until),
             ("Subject", row.title), ("Prepared by", prepared_by), ("Region", row.region), ("Status", row.status)]
    content = [grid(["#", "Description", "Qty", "Unit price", "Disc.", "Amount (KES)"], lines, [width * x for x in (.06, .42, .09, .16, .09, .18)], {2, 3, 4, 5})]
    figures = [("Subtotal", f"KES {amount(row.total)}")]
    if config and config.default_tax_rate:
        tax = (Decimal(row.total) * config.default_tax_rate / 100).quantize(Decimal("0.01"))
        figures += [(f"VAT {config.default_tax_rate:g}%", f"KES {amount(tax)}"), ("Total", f"KES {amount(Decimal(row.total) + tax)}")]
    content += total_box(figures, width)
    content.append(notes("Terms", (config.quote_terms if config else None) or ("Prices exclude VAT." if len(figures) == 1 else "")))
    content.append(signatures(["For " + company_name(config), "Accepted by customer (name, signature, date)"], width))
    if row.status not in {"Approved", "Converted"}:
        content.insert(0, text("DRAFT: this quotation has not been approved and must not be issued to the customer.", SECTION))
    return document(config, "Quotation", number, facts, content)


def invoice(config, row, number, customer, project, milestone, collected, credited, balance):
    width = PORTRAIT
    rate = (row.tax / row.subtotal * 100).quantize(Decimal("0.01")) if row.subtotal else Decimal(0)
    facts = [("Invoice", number), ("Invoice date", local_day(row.created_at)), ("Bill to", customer), ("Due date", row.due_on),
             ("Project", project), ("Region", row.region)]
    content = [grid(["Milestone", "Amount (KES)"], [[milestone, amount(row.subtotal)]], [width * .72, width * .28], {1})]
    content += total_box([("Subtotal", f"KES {amount(row.subtotal)}"), (f"VAT {rate:g}%", f"KES {amount(row.tax)}"), ("Invoice total", f"KES {amount(row.total)}"),
                          ("Received", f"KES {amount(collected)}"), ("Credited", f"KES {amount(credited)}"), ("Balance due", f"KES {amount(balance)}")], width)
    content.append(notes("Payment", config.payment_instructions if config else None))
    return document(config, "Invoice", number, facts, content)


def receipt(config, row, number, customer, invoice_number, balance):
    facts = [("Receipt", number), ("Received on", row.received_on), ("Received from", customer), ("Payment reference", row.reference),
             ("Against invoice", invoice_number), ("Region", row.region)]
    return document(config, "Payment receipt", number, facts, [
        *total_box([("Amount received", f"KES {amount(row.amount)}"), ("Invoice balance", f"KES {amount(balance)}")], PORTRAIT),
        signatures(["Received by (Finance)"], PORTRAIT)])


def credit_note(config, row, number, customer, invoice_number):
    facts = [("Credit note", number), ("Date", local_day(row.created_at)), ("Customer", customer), ("Against invoice", invoice_number)]
    return document(config, "Credit note", number, facts, [
        *total_box([("Excluding VAT", f"KES {amount(row.subtotal)}"), ("VAT", f"KES {amount(row.tax)}"), ("Total credited", f"KES {amount(row.amount)}")], PORTRAIT),
        notes("Reason", row.reason)])


def purchase_order(config, po, number, supplier, lines, approved_by, deliver_to):
    width = PORTRAIT
    total = sum((Decimal(x["unit_cost"] or 0) * x["quantity"] for x in lines), Decimal(0))
    facts = [("Purchase order", number), ("Order date", po.order_date), ("Supplier", supplier), ("Status", str(getattr(po.status, "value", po.status)).title()),
             ("Deliver to", deliver_to), ("Approved by", approved_by)]
    rows = [[i, x["part"], x["quantity"], amount(x["unit_cost"] or 0), amount(Decimal(x["unit_cost"] or 0) * x["quantity"])] for i, x in enumerate(lines, 1)]
    return document(config, "Purchase order", number, facts, [
        grid(["#", "Item", "Qty", "Unit cost", "Amount (KES)"], rows, [width * x for x in (.06, .48, .1, .17, .19)], {2, 3, 4}),
        *total_box([("Order total", f"KES {amount(total)}")], width), signatures(["Authorised by", "Accepted by supplier"], width)])


def gate_pass(config, row, number, permit, project, technician, load, scans, exceptions, created_by):
    width = PORTRAIT
    facts = [("Gate pass", number), ("Released", local_time(row.released_at) or "NOT RELEASED"), ("Vehicle", row.vehicle), ("Driver ID", row.driver_id),
             ("Permit to work", permit), ("Technician", technician), ("Project", project), ("Issued by", created_by)]
    content = [Paragraph("Load", SECTION), grid(["Item", "Quantity"], load, [width * .78, width * .22], {1}) if load else text(row.load_reference), Spacer(1, 8),
               notes("Load reference", row.load_reference)]
    if scans:
        content += [Paragraph("Serial numbers checked at the gate", SECTION), text(", ".join(scans)), Spacer(1, 8)]
    if exceptions:
        content += [Paragraph("Dispatch exceptions", SECTION), grid(["Category", "Detail", "Status"], exceptions, [width * .2, width * .6, width * .2]), Spacer(1, 8)]
    content.append(signatures(["Yard officer", "Driver", "Security"], width))
    return document(config, "Gate pass", number, facts, content)


def permit_to_work(config, row, number, project, contract, site, technician, approver, photo):
    width = PORTRAIT
    facts = [("Permit number", number), ("Status", row.status), ("Contract", contract), ("Work order", project), ("Site", site), ("Region", row.region),
             ("Valid from", local_time(row.valid_from)), ("Valid until", local_time(row.valid_until)), ("Technician", technician), ("Authorised by", approver)]
    hazards = [[x["task"], x["hazard"], x["pre_risk"], x["controls"], x["post_risk"]] for x in row.jra]
    ppe = ", ".join(label for key, label in (("boots", "Safety boots"), ("garments", "Protective garments"), ("helmet", "Safety helmet"), ("gloves", "Protective gloves")) if row.ppe.get(key))
    content = [Paragraph("Job risk analysis", SECTION),
               grid(["Task", "Hazard", "Risk before", "Controls", "Risk after"], hazards, [width * x for x in (.2, .22, .12, .34, .12)]), Spacer(1, 8),
               notes("PPE confirmed", ppe), notes("JRA sign-off", "Signed by technician" if row.jra_signed else "Not signed")]
    if photo:
        try:
            reader = ImageReader(io.BytesIO(photo))
            scale = min(230 / reader.getSize()[0], 230 / reader.getSize()[1])
            content.append(KeepTogether([Paragraph("Full-attire photograph", SECTION), Image(io.BytesIO(photo), reader.getSize()[0] * scale, reader.getSize()[1] * scale, hAlign="LEFT")]))
        except Exception:
            content.append(notes("Full-attire photograph", "Stored in the system; this image format cannot be printed."))
    content.append(signatures(["Technician", "HSSEQ officer"], width))
    return document(config, "Permit to work", number, facts, content)


def completion_report(config, row, number, signed_by):
    data = row.snapshot
    money_line = lambda key: f"KES {amount(data[key])}" if data.get(key) is not None else "Not available"
    facts = [("Report", number), ("Signed off", local_time(row.created_at)), ("Project", data.get("project")), ("Customer", data.get("customer")),
             ("Region", row.region), ("Signed by", signed_by), ("Technicians on site", data.get("technicians")), ("Project status", data.get("status"))]
    rows = [[label, money_line(key)] for label, key in [
        ("Allowance budget", "allowance_budget"), ("Approved per diem", "approved_per_diem"), ("Allowance variance", "allowance_variance"),
        ("Site expenses", "site_expenses"), ("Contract milestones", "milestone_value"), ("Billed, excluding tax", "billed_excluding_tax"),
        ("Credit notes, excluding tax", "credit_notes_excluding_tax"), ("Outstanding from customer", "outstanding"), ("Inventory cost", "stock_cost"),
        ("Gross profit", "gross_profit")]]
    if data.get("gross_margin_percent"):
        rows.append(["Gross margin", f"{data['gross_margin_percent']}%"])
    return document(config, "Project financial completion report", number, facts, [
        grid(["Measure", "Amount"], rows, [PORTRAIT * .62, PORTRAIT * .38], {1}), signatures(["HR / Admin Manager", "Finance"], PORTRAIT)])


def _cell(value, kind):
    if value is None or value == "":
        return ""
    if kind == "money":
        return amount(value)
    if kind == "percent":
        return f"{Decimal(str(value)):.1f}%"
    if kind == "flag":
        return "Yes" if value else "No"
    return str(value)


def report(config, title, rows, filters, generated):
    """One table for the whole report; columns that are empty throughout are dropped."""
    page = landscape(A4)
    width = page[0] - 72
    content = letterhead(config, title, width)
    content.append(text(" | ".join([*filters, f"Generated {generated}", "Amounts in KES", f"{len(rows)} rows"]), SMALL))
    content.append(Spacer(1, 8))
    shown = [c for c in columns(rows) if any(row.get(c["key"]) not in (None, "") for row in rows)]
    if not rows:
        content.append(text("No records match the selected filters."))
        return _build(content, title, f"{company_name(config)} | {title}", page)
    size = 8 if len(shown) <= 10 else 7 if len(shown) <= 13 else 6
    cell = ParagraphStyle("cell", parent=BODY, fontSize=size, leading=size + 2.5)
    cell_right = ParagraphStyle("cell_right", parent=cell, alignment=TA_RIGHT)
    numeric = {i for i, c in enumerate(shown) if c["kind"] in {"money", "percent", "number"}}
    sample = rows[:400]
    weights = []
    for c in shown:
        longest = max([len(_cell(row.get(c["key"]), c["kind"])) for row in sample] + [max(len(w) for w in c["label"].split())])
        weights.append(min(max(longest, 5), 34))
    widths = [width * w / sum(weights) for w in weights]
    limits = [int(w / (size * .56)) for w in widths]

    def render(value, column, index):
        value = _cell(value, column["kind"])
        # Plain strings are far quicker than paragraphs, so wrap only what needs it.
        if len(value) <= limits[index]:
            return value
        return Paragraph(escape(value), cell_right if index in numeric else cell)

    body = [[Paragraph(f"<font color='white'><b>{escape(c['label'])}</b></font>", cell_right if i in numeric else cell) for i, c in enumerate(shown)]]
    body += [[render(row.get(c["key"]), c, i) for i, c in enumerate(shown)] for row in rows]
    summed = totals(rows)
    if summed:
        body.append([("Total" if i == 0 and c["key"] not in summed else render(summed.get(c["key"]), c, i)) for i, c in enumerate(shown)])
    table = LongTable(body, colWidths=widths, repeatRows=1)
    style = [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("FONTSIZE", (0, 0), (-1, -1), size), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("LEADING", (0, 0), (-1, -1), size + 2.5), ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
             ("LINEBELOW", (0, 0), (-1, -1), .3, RULE), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE])]
    style += [("ALIGN", (i, 0), (i, -1), "RIGHT") for i in numeric]
    if summed:
        style += [("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"), ("LINEABOVE", (0, -1), (-1, -1), 1, NAVY)]
    table.setStyle(TableStyle(style))
    content.append(table)
    return _build(content, title, f"{company_name(config)} | {title}", page)
