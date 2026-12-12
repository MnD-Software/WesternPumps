"""Fictional records for the local preview, entered through the real API by role.

Each step is sent as the person who would do it, so building the preview also
exercises the workflows: a rule that refuses a step stops the build and says why.
Every customer, supplier, person, balance and document here is invented.
"""
from datetime import date, datetime, timedelta, timezone
import io

PASSWORD = "Preview-2026"
REGIONS = ["Mombasa", "Northern Kenya", "Nairobi Kiambu", "Thika Rd", "Central South Rift", "Western", "Eastern"]
OTHERS = [x for x in REGIONS if x != "Nairobi Kiambu"]

# key: full name, role, home region, extra regions, job title
PEOPLE = {
    "admin": ("Wanjiru Kimotho", "admin", None, [], "Systems administrator"),
    "director": ("Omondi Were", "managing_director", None, [], "Managing Director"),
    "manager": ("Zawadi Mutiso", "manager", None, [], "General manager"),
    "finance": ("Kevin Barasa", "finance", None, [], "Accountant"),
    "finance2": ("Naliaka Simiyu", "finance", None, [], "Finance officer"),
    "contracts": ("Faith Chebet", "contracts", "Nairobi Kiambu", OTHERS, "Contracts officer"),
    "regional": ("Salim Mwinyi", "regional_manager", "Mombasa", [], "Regional manager, Mombasa"),
    "projects": ("Peter Kiplagat", "projects", "Nairobi Kiambu", OTHERS, "Projects coordinator"),
    "stores": ("Daniel Mumo", "store_manager", None, [], "Stores manager"),
    "procurement": ("Ruth Wangari", "procurement", None, [], "Procurement officer"),
    "hsseq": ("Grace Atieno", "hsseq", None, [], "HSSEQ officer"),
    "yard": ("Joseph Lekishon", "yard", None, [], "Yard supervisor"),
    "hr": ("Mercy Akinyi", "hr_officer", None, [], "HR officer"),
    "hrmanager": ("Stephen Njuguna", "hr_manager", None, [], "HR manager"),
    "support": ("Lilian Moraa", "user_support", "Mombasa", ["Eastern"], "IT helpdesk"),
    "audit": ("Victor Kosgei", "audit_reviewer", None, [], "Internal auditor"),
    "lead": ("Hassan Juma", "lead_technician", "Mombasa", [], "Lead technician"),
    "nairobi": ("Brian Otieno", "technician", "Nairobi Kiambu", [], "Pump technician"),
    "western": ("Samuel Wekesa", "technician", "Western", [], "Pump technician"),
    "thika": ("Paul Kariuki", "technician", "Thika Rd", [], "Electrical technician"),
    "eastern": ("Esther Kilonzo", "technician", "Eastern", [], "Pump technician"),
    "rift": ("Dennis Langat", "technician", "Central South Rift", [], "Borehole technician"),
    "northern": ("Amina Noor", "technician", "Northern Kenya", [], "Borehole technician"),
    "starter": ("Kamau Gitonga", "technician", "Mombasa", [], "Trainee technician"),
}
EMAIL = "{}@demo.example.com"

# sku: name, category, unit cost, quantity at Juja, reorder level, tracked by serial number
PARTS = {
    "SUB-PUMP-75": ("Submersible borehole pump 7.5 kW", "Pumps", 186000, 8, 3, True),
    "SUB-MOTOR-75": ("Submersible motor 7.5 kW", "Motors", 124500, 6, 2, True),
    "STP-FUEL-15": ("Submersible turbine fuel pump 1.5 HP", "Pumps", 158000, 9, 2, True),
    "BOOST-SET-2": ("Twin booster set 2 x 5.5 kW", "Pumps", 342000, 3, 1, True),
    "VFD-75": ("Variable speed drive 7.5 kW", "Controls", 68500, 9, 3, True),
    "NOZZLE-34": ("Automatic dispenser nozzle 3/4 in", "Dispenser parts", 6800, 64, 20, False),
    "HOSE-4M": ("Dispenser hose assembly 4 m", "Dispenser parts", 5400, 58, 20, False),
    "BREAKAWAY-1": ("Breakaway coupling 1 in", "Dispenser parts", 7900, 30, 12, False),
    "FILTER-10M": ("Fuel filter element 10 micron", "Filters", 1850, 140, 60, False),
    "SEAL-KIT-32": ("Mechanical seal kit 32 mm", "Seals", 4200, 75, 25, False),
    "CABLE-3X6": ("Submersible cable 3 x 6 sq mm, per metre", "Cables", 620, 900, 300, False),
    "RISER-2IN": ("Galvanised riser pipe 2 in x 3 m", "Pipework", 4900, 120, 40, False),
    "FLOAT-SW": ("Float switch", "Controls", 2300, 40, 15, False),
    "PRESS-SW": ("Pressure switch 1-10 bar", "Controls", 3100, 26, 10, False),
    "METER-2IN": ("Flow meter 2 in", "Instruments", 23800, 4, 4, False),
}

# region, sku, held there now, dispatch at or below, refill to
REGIONAL_SPARES = [
    ("Mombasa", "NOZZLE-34", 12, 4, 12), ("Mombasa", "FILTER-10M", 20, 8, 24), ("Mombasa", "SEAL-KIT-32", 9, 3, 10),
    ("Western", "FILTER-10M", 3, 6, 30), ("Western", "HOSE-4M", 8, 3, 10),
    ("Nairobi Kiambu", "VFD-75", 0, 0, 1), ("Nairobi Kiambu", "NOZZLE-34", 10, 4, 12),
    ("Central South Rift", "METER-2IN", 0, 1, 6), ("Central South Rift", "FLOAT-SW", 6, 2, 8),
    ("Thika Rd", "PRESS-SW", 5, 2, 6), ("Eastern", "SEAL-KIT-32", 6, 2, 8), ("Northern Kenya", "CABLE-3X6", 150, 60, 200),
]

# key: name, region, contact, position, phone, address, credit limit (None leaves the account unopened)
CUSTOMERS = {
    "tulivu": ("TotalEnergies", "Nairobi Kiambu", "Caroline Muthoni", "Network engineer", "+254 700 000 101", "Ruaka, Kiambu County", 9000000),
    "mwamba": ("Galana Energies", "Western", "Elijah Wafula", "Terminal manager", "+254 700 000 102", "Dunga Road, Kisumu", 6000000),
    "kivuko": ("Vivo Energy", "Mombasa", "Rukia Bakari", "Operations lead", "+254 700 000 103", "Links Road, Nyali, Mombasa", 5000000),
    "kilele": ("Kilele Dairy Cooperative", "Central South Rift", "Nancy Cherono", "Plant manager", "+254 700 000 104", "Kabarak Road, Nakuru", 4000000),
    "upepo": ("Upepo Tea Factory", "Thika Rd", "James Ndungu", "Factory engineer", "+254 700 000 105", "Gatundu Road, Thika", 7000000),
    "nyika": ("Nyika Plains Lodge", "Eastern", "Mutua Nzioka", "Lodge manager", "+254 700 000 106", "Makindu, Makueni County", 2500000),
    "bonde": ("Bonde Water Users Association", "Northern Kenya", "Abdi Guyo", "Chairperson", "+254 700 000 107", "Isiolo town", 3000000),
    "pwani": ("Pwani Ice and Cold Stores", "Mombasa", "Fatma Said", "Facilities manager", "+254 700 000 108", "Shimanzi, Mombasa", None),
}

SUPPLIERS = [("Bahari Pump Supplies", "Yusuf Ali"), ("Savanna Industrial Parts", "Joyce Mbugua"), ("Highland Controls and Cables", "Martin Too")]

SAFETY_CHECKS = ["Isolation and lock-out confirmed", "Lifting gear inspected", "Work area barricaded", "Customer briefed before start-up"]


class Refused(SystemExit):
    """A workflow step the API did not accept."""


class Desk:
    """Sends each request as the person who would make it."""

    def __init__(self, client):
        self.client, self.tokens, self.ids = client, {}, {}

    def sign_in(self, who, password=PASSWORD):
        response = self.client.post("/auth/login", data={"username": EMAIL.format(who), "password": password})
        if response.status_code != 200:
            raise Refused(f"{who} could not sign in: {response.text}")
        self.tokens[who] = response.json()["access_token"]

    def send(self, who, method, path, **kwargs):
        response = self.client.request(method, path, headers={"Authorization": f"Bearer {self.tokens[who]}"}, **kwargs)
        if response.status_code >= 400:
            raise Refused(f"{who} {method} {path} {kwargs.get('json')}: {response.status_code} {response.text}")
        return response.json()

    def get(self, who, path, **params):
        return self.send(who, "GET", f"/api/erp/{path}", params=params)

    def post(self, who, path, **body):
        return self.send(who, "POST", f"/api/erp/{path}", json=body)

    def put(self, who, path, **body):
        return self.send(who, "PUT", f"/api/erp/{path}", json=body)

    def upload(self, who, kind, record_id, filename, content, mime):
        return self.send(who, "POST", f"/api/erp/documents/{kind}/{record_id}", files={"file": (filename, content, mime)})["id"]

    def decide(self, who, kind, record_id, approve=True, reason="Checked against the supporting documents"):
        return self.post(who, f"{kind}/{record_id}/decision", approve=approve, reason=reason)


def letter(title, *lines):
    """A one-page PDF that says what it stands in for."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    buffer = io.BytesIO()
    page = canvas.Canvas(buffer, pagesize=A4)
    page.setTitle(title)
    page.setFont("Helvetica-Bold", 18)
    page.drawString(72, 760, title)
    page.setFont("Helvetica", 11)
    for number, line in enumerate([*lines, "", "Fictional document for the local preview. It has no legal effect."]):
        page.drawString(72, 725 - number * 18, line)
    page.line(72, 560, 260, 560)
    page.drawString(72, 545, "Signed for the customer")
    page.save()
    return buffer.getvalue()


def attire_photo(name):
    """A drawing that stands in for a technician's full-attire photograph."""
    from PIL import Image, ImageDraw
    picture = Image.new("RGB", (480, 640), "#dfe8f2")
    draw = ImageDraw.Draw(picture)
    draw.pieslice((170, 70, 310, 210), 180, 360, fill="#f4c20d")
    draw.ellipse((185, 120, 295, 240), fill="#8a5a3c")
    draw.rounded_rectangle((140, 240, 340, 450), 24, fill="#f47230")
    draw.rectangle((140, 320, 340, 340), fill="#f2f2f2")
    draw.rectangle((160, 450, 230, 570), fill="#23395b")
    draw.rectangle((250, 450, 320, 570), fill="#23395b")
    draw.rectangle((150, 570, 235, 600), fill="#2b2b2b")
    draw.rectangle((245, 570, 330, 600), fill="#2b2b2b")
    draw.text((20, 20), f"{name}: drawing for the preview", fill="#23395b")
    buffer = io.BytesIO()
    picture.save(buffer, "PNG")
    return buffer.getvalue()


def add_people(db, role_labels=False):
    from app.models import Tenant, User
    from app.security import get_password_hash
    if db.get(Tenant, 1) is None:
        db.add(Tenant(id=1, name="Western Pumps preview", code="WP-PREVIEW"))
        db.flush()
    secret = get_password_hash(PASSWORD)
    for key, (name, role, region, _, _) in PEOPLE.items():
        if role_labels: name = f"Review {role.replace('_', ' ')} ({key})"
        db.add(User(tenant_id=1, email=EMAIL.format(key), full_name=name, role=role, region=region, password_hash=secret, is_active=True))
    db.commit()


def add_stock(db):
    """Items, balances and serial numbers. The older inventory screens own these records."""
    from app.models import Category, ItemInstance, Location, Part, PartLocationStock, Supplier
    stores = {x.name: x.id for x in db.query(Location)}
    juja = stores["Kiambu (Juja)"]
    for name, contact in SUPPLIERS:
        db.add(Supplier(tenant_id=1, name=name, contact_name=contact, email=f"sales@{name.split()[0].lower()}.example", phone="+254 700 000 200"))
    categories = {x: Category(name=x) for x in dict.fromkeys(x[1] for x in PARTS.values())}
    db.add_all(categories.values())
    db.flush()
    ids = {}
    for number, (sku, (name, category, cost, held, reorder, serial)) in enumerate(PARTS.items(), 1):
        away = [(region, quantity) for region, item, quantity, _, _ in REGIONAL_SPARES if item == sku]
        part = Part(tenant_id=1, sku=sku, name=name, unit_price=cost, quantity_on_hand=held + sum(x for _, x in away), min_quantity=reorder, reorder_quantity=reorder * 2,
                    tracking_type="INDIVIDUAL" if serial else "BATCH", location_id=juja, category_id=categories[category].id, unit_of_measure="metre" if "metre" in name else "each")
        db.add(part)
        db.flush()
        ids[sku] = part.id
        db.add(PartLocationStock(part_id=part.id, location_id=juja, quantity_on_hand=held))
        for region, quantity in away:
            db.add(PartLocationStock(part_id=part.id, location_id=stores[f"{region} Regional Spares"], quantity_on_hand=quantity))
        if serial:
            db.add_all(ItemInstance(tenant_id=1, part_id=part.id, serial_number=f"WP{number:02d}-26{unit:03d}", location_id=juja) for unit in range(1, held + 1))
    db.commit()
    return ids, stores


class Scenario:
    """The working day the preview opens on."""

    def __init__(self, desk, session):
        from app.routers.erp import business_day
        self.desk, self.session, self.today = desk, session, business_day()
        self.now = datetime.now(timezone.utc)
        self.history = []  # (table, id, column, value) applied once every workflow has run
        self.customers, self.sites, self.staff = {}, {}, {}

    def day(self, offset):
        return (self.today + timedelta(days=offset)).isoformat()

    def month(self, back, day=5):
        year, month = self.today.year, self.today.month - back
        while month < 1:
            year, month = year - 1, month + 12
        return date(year, month, day)

    def date_back(self, table, record_id, column, value):
        moment = value if isinstance(value, datetime) else datetime(value.year, value.month, value.day, 9)
        self.history.append((table, record_id, column, moment.replace(tzinfo=None)))

    # Set-up ---------------------------------------------------------------

    def organisation(self):
        desk = self.desk
        desk.post("admin", "organization/setup", stores=True, key_accounts=False)
        with self.session() as db:
            self.parts, stores = add_stock(db)
            from app.models import Supplier, User
            self.suppliers = [x.id for x in db.query(Supplier).order_by(Supplier.id)]
            self.users = {x.email.split("@")[0]: x.id for x in db.query(User)}
        desk.put("admin", "settings", warehouse_id=stores["Kiambu (Juja)"], minimum_margin="18", maximum_discount="10", director_threshold="2000000",
                 company_name="Western Pumps (preview)", company_address="Fictional data for review\nNot a trading record", company_phone="+254 700 000 000",
                 company_email="preview@demo.example", tax_pin="P000000000X", default_tax_rate="16", quote_validity_days=30,
                 quote_terms="Prices are in Kenya shillings and exclude VAT unless stated.\nDelivery is four weeks from signed acceptance.",
                 payment_instructions="Preview document. Do not pay against it.")
        for key, (_, role, _, extra, _) in PEOPLE.items():
            if extra:
                desk.put("admin", "region-access", user_id=self.users[key], regions=extra)
        for region, sku, _, threshold, target in REGIONAL_SPARES:
            desk.post("stores", "spares-policies", region=region, part_id=self.parts[sku], location_id=stores[f"{region} Regional Spares"], threshold=threshold, target=target)

    def directory(self):
        desk = self.desk
        for key, (name, region, contact, position, phone, address, limit) in CUSTOMERS.items():
            email = f"{contact.split()[0].lower()}@{key}.example"
            customer = desk.post("contracts", "crm/customers", region=region, name=name, contact_name=contact, email=email, phone=phone, address=address)["id"]
            person = desk.post("contracts", "contacts", region=region, customer_id=customer, name=f"{contact.split()[0]} (site office)", position=position, email=email, phone=phone)
            site = desk.post("contracts", "customer-sites", region=region, customer_id=customer, name=address.split(",")[0], address=address, contact_id=person["id"])
            self.customers[key], self.sites[key] = customer, site["id"]
            if limit:
                desk.post("finance", "accounts", region=region, customer_id=customer, credit_limit=str(limit))
        for key in ("tulivu", "mwamba", "kivuko"):
            desk.post("admin", "key-accounts", customer_id=self.customers[key], display_name=CUSTOMERS[key][0])

    def people(self):
        desk = self.desk
        home = {"nairobi": 14, "western": 18, "thika": 9, "eastern": 12, "rift": 15, "northern": 11, "lead": 16, "starter": 4}
        for key, (name, _, region, _, title) in PEOPLE.items():
            person = desk.post("hr", "employees", region=region or "Nairobi Kiambu", user_id=self.users[key], name=name, job_title=title,
                               emergency_contact="Next of kin on file, +254 700 000 300", leave_balance=home.get(key, 10))
            self.staff[key] = person["id"]
        for key in ("nairobi", "western", "lead", "eastern", "contracts", "procurement"):
            desk.post("hrmanager", "leave-allocations", employee_id=self.staff[key], year=self.today.year, days="5", reason="Carried forward from last year")
        for key, title, offset in [("nairobi", "Working at height", 210), ("nairobi", "First aid", 21), ("western", "Electrical licence, class C1", -12), ("western", "Working at height", 64),
                                   ("lead", "Confined space entry", 12), ("lead", "First aid", 300), ("thika", "Electrical licence, class B", 150), ("eastern", "Working at height", 85),
                                   ("rift", "Crane signalling", 45), ("northern", "Defensive driving", -3), ("yard", "Forklift operation", 190), ("hsseq", "NEBOSH general certificate", 400)]:
            desk.post("hr", "certifications", employee_id=self.staff[key], title=title, expires_on=self.day(offset))

    # Reusable steps -------------------------------------------------------

    def quote(self, customer, title, lines, who="contracts", value=None, survey=False, days=30):
        desk, region = self.desk, CUSTOMERS[customer][1]
        lead = desk.post(who, "leads", region=region, customer_id=self.customers[customer], title=title, estimated_value=value)["id"]
        if survey:
            desk.post(who, "site-surveys", lead_id=lead, site_id=self.sites[customer], surveyed_on=self.day(-40), water_source="Borehole", flow_m3h="12.5", head_m="86",
                      power_supply="Three-phase, 415 V", conditions="Existing pump draws high current and delivers under half the rated flow.",
                      recommendations="Replace the pump and motor, renew the riser and fit a variable speed drive.")
        body = [{"part_id": self.parts[x[0]], "quantity": x[1], "unit_price": str(x[2]), "discount": str(x[3] if len(x) > 3 else 0)} if x[0] in self.parts
                else {"description": x[0], "unit_cost": str(x[3]), "quantity": x[1], "unit_price": str(x[2])} for x in lines]
        return desk.post(who, "quotations", lead_id=lead, valid_until=self.day(days), lines=body)

    def approve(self, kind, record_id):
        """Finance signs first; the Director signs when the amount calls for it."""
        row = self.desk.decide("finance", kind, record_id)
        return self.desk.decide("director", kind, record_id, reason="Within the approved plan") if row["status"] == "Pending Director" else row

    def sell(self, customer, title, lines, starts=-60, length=365, scope=None, survey=False, who="contracts"):
        """Take an opportunity through quotation and approval to a signed contract with terms."""
        desk = self.desk
        quote = self.quote(customer, title, lines, who=who, survey=survey)
        self.approve("quotations", quote["id"])
        signed = desk.upload(who, "quotations", quote["id"], "signed-agreement.pdf", letter("Signed agreement", title, f"Customer: {CUSTOMERS[customer][0]}"), "application/pdf")
        contract = desk.post(who, "contracts", quotation_id=quote["id"], site=CUSTOMERS[customer][5].split(",")[0], signed_document_id=signed)
        desk.post(who, "contract-terms", contract_id=contract["id"], scope_text=scope or f"{title}, including supply, installation, testing and commissioning.",
                  starts_on=self.day(starts), ends_on=self.day(starts + length), response_hours=24, site_ids=[self.sites[customer]])
        began = self.now + timedelta(days=starts)
        self.date_back("erp_leads", quote["lead_id"], "created_at", began - timedelta(days=35))
        self.date_back("erp_quotations", quote["id"], "created_at", began - timedelta(days=20))
        self.date_back("erp_contracts", contract["id"], "created_at", began)
        return contract

    def project(self, contract, title, starts, allowance, budget=None):
        project = self.desk.post("projects", "projects", contract_id=contract["id"], title=title, scheduled_start=(self.now + timedelta(days=starts)).isoformat(), allowance_budget=str(allowance))
        if budget:
            self.desk.post("finance", "cost-centres", project_id=project["id"], name=title, budget=str(budget))
        return project

    def permit(self, project, who, decide=True):
        """The technician signs the risk analysis and PPE list; HSSEQ decides."""
        desk = self.desk
        photo = desk.upload(who, "projects", project["id"], "full-attire.png", attire_photo(PEOPLE[who][0]), "image/png")
        permit = desk.post(who, "permits", project_id=project["id"], technician_id=self.users[who], valid_from=(self.now - timedelta(minutes=5)).isoformat(),
                           valid_until=(self.now + timedelta(hours=14)).isoformat(), photo_id=photo, jra_signed=True, ppe=dict.fromkeys(["boots", "garments", "helmet", "gloves"], True),
                           jra=[{"task": "Isolate and drain the line", "hazard": "Fuel vapour and stored pressure", "controls": "Lock out, vent and test for gas before opening", "pre_risk": "High", "post_risk": "Low"},
                                {"task": "Lift the pump into place", "hazard": "Suspended load", "controls": "Certified tackle, banksman and clear drop zone", "pre_risk": "Medium", "post_risk": "Low"}])
        if decide:
            desk.decide("hsseq", "permits", permit["id"], reason="Controls are suitable for the task")
        return permit

    def mobilise(self, project, who, started=None):
        """Roster the technician, clear them to work and start the job."""
        self.desk.post("projects", "attendance", project_id=project["id"], technician_id=self.users[who], attended_on=self.day(0), status="Attended")
        permit = self.permit(project, who)
        self.desk.post("projects", f"projects/{project['id']}/start")
        if started is not None:
            self.date_back("erp_projects", project["id"], "actual_start", self.now + timedelta(days=started))
        return permit

    def bill(self, project, title, amount, issued, due=30, paid=1.0, received=None, invoice=True):
        """Complete a milestone, invoice it and record what the customer has paid."""
        desk = self.desk
        milestone = desk.post("projects", "milestones", project_id=project["id"], title=title, amount=str(amount), due_on=issued.isoformat())["id"]
        desk.post("projects", f"milestones/{milestone}/complete")
        self.date_back("erp_milestones", milestone, "completed_at", issued)
        if not invoice:
            return None
        row = desk.post("finance", "invoices", milestone_id=milestone, due_on=(issued + timedelta(days=due)).isoformat())
        self.date_back("erp_invoices", row["id"], "created_at", issued)
        if paid:
            when = min(received or issued + timedelta(days=26), self.today)
            desk.post("finance2", "receipts", invoice_id=row["id"], amount=f"{float(row['total']) * paid:.2f}", reference=f"BANK-{row['id']:04d}", received_on=when.isoformat())
            receipt = desk.get("finance", "records/receipts", limit=1)[0]
            self.date_back("erp_receipts", receipt["id"], "created_at", when)
        return row

    def finish(self, project, who, customer, completed):
        """Record the checks and measurements, then the customer's sign-off."""
        desk = self.desk
        for row in desk.post("projects", "checklist", project_id=project["id"], titles=SAFETY_CHECKS):
            desk.post(who, f"checklist/{row['id']}/result", status="Passed", notes="")
        for name, unit, low, high, measured in [("Delivery flow", "m3/h", "10", "16", "12.8"), ("Running current", "A", "12", "17", "15.1")]:
            test = desk.post("projects", "commissioning", project_id=project["id"], name=name, unit=unit, minimum=low, maximum=high)
            desk.post(who, f"commissioning/{test['id']}/measure", measured=measured)
        contact = CUSTOMERS[customer][2]
        signed = desk.upload("projects", "projects", project["id"], "customer-sign-off.pdf", letter("Customer sign-off", project["title"], f"Accepted by {contact}"), "application/pdf")
        desk.post("projects", f"projects/{project['id']}/complete", checklist_passed=True, commissioning_passed=True, stock_reconciled=True, client_signoff=contact, signoff_document_id=signed)
        self.date_back("erp_projects", project["id"], "completed_at", self.now + timedelta(days=completed))

    def draw_stock(self, project, customer, who, lines):
        """The technician asks for parts, the administrator approves and stores issue them."""
        desk = self.desk
        request = desk.send(who, "POST", "/api/requests", json={"customer_id": self.customers[customer], "job_id": project["job_id"],
                                                                "lines": [{"part_id": self.parts[sku], "quantity": quantity} for sku, quantity in lines]})
        desk.send("admin", "POST", f"/api/requests/{request['id']}/approve", json={"comment": "Matches the contract items"})
        return desk.send("stores", "POST", f"/api/requests/{request['id']}/issue", json={"lines": [{"line_id": x["id"], "quantity": x["quantity"]} for x in request["lines"]]})

    # Work in each region --------------------------------------------------

    def mombasa(self):
        """A finished and financially closed job, and a quotation over the discount limit."""
        desk = self.desk
        contract = self.sell("kivuko", "Forecourt pump overhaul, Nyali", [("STP-FUEL-15", 2, 236000), ("NOZZLE-34", 8, 10400), ("HOSE-4M", 8, 8600), ("Installation and calibration", 1, 265000, 148000)],
                             starts=-175, length=180, who="regional")
        desk.post("regional", f"contracts/{contract['id']}/reserve-bom")
        project = self.project(contract, "Nyali forecourt overhaul", -160, 90000, budget=720000)
        self.mobilise(project, "lead", started=-158)
        self.draw_stock(project, "kivuko", "lead", [("STP-FUEL-15", 2), ("NOZZLE-34", 8), ("HOSE-4M", 8)])
        claim = desk.post("lead", "expenses", project_id=project["id"], category="Transport", amount="18500", incurred_on=self.day(-150), description="Low-loader hire, Mombasa yard to Nyali")
        desk.decide("finance", "expenses", claim["id"])
        self.finish(project, "lead", "kivuko", completed=-138)
        value = float(contract["value"])
        self.bill(project, "Equipment delivered", round(value * .6), self.month(5, 12), received=self.month(4, 8))
        self.bill(project, "Commissioned and handed over", value - round(value * .6), self.month(4, 20), received=self.month(3, 24))
        pump = desk.post("projects", "assets", project_id=project["id"], part_id=self.parts["STP-FUEL-15"], serial_number="WP03-26001", warranty_until=self.day(22), amc_until=self.day(540), next_service_on=self.day(6))
        desk.post("projects", "service-plans", asset_id=pump["id"], interval_days=90, response_hours=24, next_due=self.day(6))
        desk.post("hrmanager", f"projects/{project['id']}/close-financials")
        desk.post("regional", f"contracts/{contract['id']}/close", reason="All work accepted and paid")
        ticket = desk.post("regional", "service-tickets", asset_id=pump["id"], priority="High", description="Pump 2 trips on overload during the evening peak")
        desk.post("manager", f"service-tickets/{ticket['id']}/assign", assigned_to=self.users["lead"])
        self.date_back("erp_service_tickets", ticket["id"], "due_at", self.now - timedelta(hours=5))
        solved = desk.post("regional", "service-tickets", asset_id=pump["id"], priority="Normal", description="Slight leak at the nozzle swivel")
        desk.post("lead", f"service-tickets/{solved['id']}/resolve", resolution="Swivel seal replaced and pressure tested")
        self.quote("pwani", "Cold store circulation pumps", [("SUB-PUMP-75", 2, 262000, 14), ("VFD-75", 2, 96000, 14), ("Installation", 1, 120000, 70000)], who="regional", value="690000")

    def nairobi(self):
        """Work under way today, with a load waiting at the gate."""
        desk = self.desk
        contract = self.sell("tulivu", "Dispenser and tank pump upgrade, Ruaka", [("STP-FUEL-15", 3, 232000), ("VFD-75", 2, 98500), ("BREAKAWAY-1", 6, 12400), ("FILTER-10M", 24, 2900),
                                                                                   ("Installation, calibration and training", 1, 410000, 236000)], starts=-24, length=200, survey=True)
        desk.post("contracts", f"contracts/{contract['id']}/reserve-bom")
        project = self.project(contract, "Ruaka station upgrade", -9, 85000, budget=1250000)
        permit = self.mobilise(project, "nairobi", started=-8)
        request = self.draw_stock(project, "tulivu", "nairobi", [("VFD-75", 2), ("BREAKAWAY-1", 6)])
        checks = desk.post("projects", "checklist", project_id=project["id"], titles=SAFETY_CHECKS)
        desk.post("nairobi", f"checklist/{checks[0]['id']}/result", status="Passed", notes="")
        desk.post("nairobi", f"checklist/{checks[1]['id']}/result", status="Failed", notes="Chain block is past its inspection date. A replacement is on the way.")
        for name, unit, low, high in [("Delivery flow", "l/min", "38", "45"), ("Line pressure", "bar", "2.2", "2.8"), ("Earth resistance", "ohm", "0", "5")]:
            test = desk.post("projects", "commissioning", project_id=project["id"], name=name, unit=unit, minimum=low, maximum=high)
        desk.post("nairobi", f"commissioning/{test['id']}/measure", measured="3.4")
        value = float(contract["value"])
        self.bill(project, "Mobilisation", round(value * .4), self.today - timedelta(days=7), paid=0)
        desk.post("projects", "milestones", project_id=project["id"], title="Commissioned and handed over", amount=str(value - round(value * .4)), due_on=self.day(30))
        for who, category, amount, about in [("nairobi", "Transport", "6400", "Crew transport to Ruaka, two days"), ("projects", "Equipment hire", "38500", "Mobile crane, half day")]:
            claim = desk.post(who, "expenses", project_id=project["id"], category=category, amount=amount, incurred_on=self.day(-3), description=about)
        desk.decide("finance", "expenses", claim["id"])
        gate = desk.post("stores", "gate-passes", permit_id=permit["id"], stock_request_id=request["id"], vehicle="KDA 000X", driver_id="Driver ID 00000001", load_reference="Drives and couplings for Ruaka")
        load = desk.get("yard", f"gate-passes/{gate['id']}/clearance")
        desk.post("yard", f"gate-passes/{gate['id']}/scan", scan_value=load["serials"][0]["serial_number"])
        desk.post("hsseq", "incidents", project_id=project["id"], severity="Medium", occurred_on=self.day(-2), description="Technician slipped on spilt product near island 2. No injury.",
                  corrective_action="Spill cleaned, drip trays placed and toolbox talk held.")
        desk.post("projects", "requisitions", region="Nairobi Kiambu", project_id=project["id"], title="Extra couplings for Ruaka", lines=[{"part_id": self.parts["BREAKAWAY-1"], "quantity": 4}])
        desk.post("manager", f"comments/projects/{project['id']}", body="Customer asked us to finish island 1 before the weekend.")
        desk.post("projects", f"assignments/projects/{project['id']}", assigned_to=self.users["nairobi"], due_on=self.day(1), note="Replace the chain block and repeat the lifting gear check")
        desk.post("contracts", f"assignments/contracts/{contract['id']}", assigned_to=self.users["finance"], due_on=self.day(-1), note="Confirm the mobilisation payment date with the customer")
        self.quote("tulivu", "Network dispenser replacement, phase 2", [("STP-FUEL-15", 12, 228000), ("NOZZLE-34", 48, 10100), ("HOSE-4M", 48, 8300), ("Installation across six stations", 1, 1650000, 980000)], value="5400000")
        big = desk.get("contracts", "records/quotations", limit=1)[0]
        desk.decide("finance", "quotations", big["id"], reason="Margin is acceptable. Stock must be bought in.")

    def western(self):
        """Monthly maintenance with a year of billing, and an overdue job without a permit."""
        contract = self.sell("mwamba", "Preventive maintenance, six western stations", [("Monthly maintenance visit, six stations", 12, 196000, 118000)], starts=-325, length=365,
                             scope="Monthly preventive maintenance at six stations, with call-out cover.")
        project = self.project(contract, "Western stations maintenance", -322, 160000, budget=1500000)
        self.mobilise(project, "western", started=-320)
        for back in range(10, 0, -1):
            late = back <= 2
            self.bill(project, f"Maintenance, {self.month(back):%B %Y}", 196000, self.month(back), paid=0 if back == 1 else .5 if back == 2 else 1, received=None if late else self.month(back - 1, 3 + back))
        self.bill(project, f"Maintenance, {self.month(0):%B %Y}", 196000, min(self.today, self.month(0)), invoice=False)
        desk = self.desk
        pump = desk.post("projects", "assets", project_id=project["id"], part_id=self.parts["SUB-PUMP-75"], serial_number="MW-KSM-0417", warranty_until=self.day(-40), amc_until=self.day(300), next_service_on=self.day(-4))
        desk.post("projects", "service-plans", asset_id=pump["id"], interval_days=30, response_hours=12, next_due=self.day(-34))
        visit = desk.get("western", "records/service-visits")[0]
        desk.post("western", f"service-visits/{visit['id']}/complete", completed_on=self.day(-33), notes="Bearings greased, current balanced across phases.")
        desk.post("contracts", "service-tickets", asset_id=pump["id"], priority="Urgent", description="Transfer pump at Kisumu will not start")
        transfer = self.sell("mwamba", "Depot transfer pumps, Kisumu", [("SUB-MOTOR-75", 2, 178000), ("SEAL-KIT-32", 6, 6900), ("Installation and alignment", 1, 190000, 112000)], starts=-21, length=120)
        desk.post("contracts", f"contracts/{transfer['id']}/reserve-bom")
        waiting = self.project(transfer, "Kisumu depot transfer pumps", -6, 48000, budget=420000)
        desk.post("projects", "attendance", project_id=waiting["id"], technician_id=self.users["western"], attended_on=self.day(0), status="Attended")
        self.permit(waiting, "western", decide=False)
        return project

    def rift(self):
        """A contract short of stock, with supplier offers and an amendment to decide."""
        desk = self.desk
        contract = self.sell("kilele", "Borehole pump replacement, Nakuru", [("SUB-PUMP-75", 2, 268000), ("SUB-MOTOR-75", 2, 181000), ("METER-2IN", 6, 35500), ("CABLE-3X6", 280, 960),
                                                                             ("RISER-2IN", 40, 7300), ("Drilling rig and installation", 1, 380000, 224000)], starts=-12, length=150, survey=True)
        short = desk.post("contracts", f"contracts/{contract['id']}/reserve-bom")
        for supplier, cost, days, note in [(0, "23950.00", 14, "Price held for 30 days"), (1, "22400.00", 28, "Sea freight, duty included"), (2, "25100.00", 5, "In stock in Nairobi")]:
            desk.post("procurement", "vendor-quotes", requisition_id=short["requisition_id"], supplier_id=self.suppliers[supplier], delivery_days=days, notes=note,
                      lines=[{"part_id": x["part_id"], "unit_cost": cost} for x in short["short"]])
        self.project(contract, "Nakuru borehole replacement", 6, 72000, budget=1350000)
        signed = desk.upload("contracts", "contracts", contract["id"], "variation-request.pdf", letter("Variation request", "Second borehole and extended riser"), "application/pdf")
        desk.post("contracts", "amendments", contract_id=contract["id"], revised_value=f"{float(contract['value']) + 285000:.2f}", scope_text="Adds a second borehole and 60 m of riser pipe.",
                  ends_on=self.day(190), reason="The customer added a second borehole after the site meeting", signed_document_id=signed)

    def thika(self):
        """A large contract the Director approved, part paid and overdue."""
        desk = self.desk
        contract = self.sell("upepo", "Process water booster installation", [("BOOST-SET-2", 2, 498000), ("VFD-75", 2, 99000), ("PRESS-SW", 6, 5200), ("RISER-2IN", 30, 7200), ("Pipework, civil works and commissioning", 1, 860000, 540000)],
                             starts=-110, length=240)
        desk.post("contracts", f"contracts/{contract['id']}/reserve-bom")
        project = self.project(contract, "Upepo booster installation", -100, 120000, budget=1900000)
        self.mobilise(project, "thika", started=-98)
        self.draw_stock(project, "upepo", "thika", [("BOOST-SET-2", 2), ("RISER-2IN", 30)])
        value = float(contract["value"])
        self.bill(project, "Equipment delivered", round(value * .5), self.today - timedelta(days=96), paid=.45, received=self.today - timedelta(days=58))
        self.bill(project, "Pipework complete", round(value * .25), self.today - timedelta(days=48), due=14, paid=0)
        request = desk.post("hr", "hr-requests", employee_id=self.staff["thika"], project_id=project["id"], kind="Per Diem", amount="18000", starts_on=self.day(-20), ends_on=self.day(-15), reason="Six nights on site in Thika")
        desk.decide("hrmanager", "hr-requests", request["id"], reason="Matches the attendance record")
        desk.post("finance", "perdiem-payments", hr_request_id=request["id"], reference="MPESA-PD-0001", paid_on=self.day(-14))
        claim = desk.post("projects", "expenses", project_id=project["id"], category="Subcontract", amount="640000", incurred_on=self.day(-30), description="Civil works for the pump house base and trench")
        self.approve("expenses", claim["id"])
        signed = desk.upload("contracts", "contracts", contract["id"], "variation-one.pdf", letter("Variation 1", "Longer discharge line"), "application/pdf")
        change = desk.post("contracts", "amendments", contract_id=contract["id"], revised_value=f"{value + 140000:.2f}", scope_text="Adds 90 m of discharge line.", ends_on=self.day(160),
                           reason="The tank was moved during the works", signed_document_id=signed)
        self.approve("amendments", change["id"])

    def eastern(self):
        """A finished job waiting for HR's financial sign-off."""
        desk = self.desk
        contract = self.sell("nyika", "Solar pumping system, Makindu", [("SUB-PUMP-75", 1, 265000), ("VFD-75", 1, 97000), ("CABLE-3X6", 140, 940), ("FLOAT-SW", 4, 3900), ("Solar array and installation", 1, 520000, 342000)],
                             starts=-85, length=120, survey=True)
        desk.post("contracts", f"contracts/{contract['id']}/reserve-bom")
        project = self.project(contract, "Makindu solar pumping", -70, 64000, budget=980000)
        self.mobilise(project, "eastern", started=-68)
        self.draw_stock(project, "nyika", "eastern", [("SUB-PUMP-75", 1), ("VFD-75", 1), ("CABLE-3X6", 140), ("FLOAT-SW", 4)])
        self.finish(project, "eastern", "nyika", completed=-41)
        value = float(contract["value"])
        self.bill(project, "Equipment delivered", round(value * .7), self.today - timedelta(days=66), received=self.today - timedelta(days=37))
        last = self.bill(project, "Commissioned and handed over", value - round(value * .7), self.today - timedelta(days=39), paid=0)
        desk.post("finance", "credit-notes", invoice_id=last["id"], amount="15000", reason="Agreed allowance for two days of delay")
        pump = desk.post("projects", "assets", project_id=project["id"], part_id=self.parts["SUB-PUMP-75"], serial_number="WP01-26001", warranty_until=self.day(690), amc_until=self.day(325), next_service_on=self.day(52))
        desk.post("projects", "service-plans", asset_id=pump["id"], interval_days=120, response_hours=48, next_due=self.day(52))
        injury = desk.post("hsseq", "incidents", project_id=project["id"], severity="Low", occurred_on=self.day(-55), description="Minor cut while stripping cable", corrective_action="First aid given and cut-resistant gloves issued")
        desk.post("hsseq", f"incidents/{injury['id']}/close", reason="Gloves are now part of the standard kit")

    def northern(self):
        """A signed contract that starts next week, plus the regional pipeline."""
        desk = self.desk
        contract = self.sell("bonde", "Community borehole rehabilitation, Isiolo", [("SUB-PUMP-75", 1, 272000), ("CABLE-3X6", 120, 980), ("RISER-2IN", 24, 7400), ("Rig hire and installation", 1, 295000, 188000)], starts=-5, length=140)
        desk.post("contracts", f"contracts/{contract['id']}/reserve-bom")
        self.project(contract, "Isiolo borehole rehabilitation", 8, 95000, budget=640000)
        ready = self.quote("nyika", "Swimming pool circulation pump", [("SEAL-KIT-32", 4, 6800), ("PRESS-SW", 2, 5200), ("Pump supply and fitting", 1, 148000, 92000)], value="190000")
        desk.decide("finance", "quotations", ready["id"])
        lost = self.quote("kilele", "Standby generator for the dairy", [("Generator supply and wiring", 1, 910000, 870000)], value="900000")
        desk.decide("finance", "quotations", lost["id"], approve=False, reason="Margin is below policy and generators are outside our scope")
        for customer, title, value, stage, follow in [("tulivu", "Underground tank monitoring", "1250000", "Lead", -2), ("upepo", "Effluent transfer pumps", "780000", "Qualified", 3), ("kivuko", "Likoni station pump set", "640000", "Lead", 5),
                                                      ("bonde", "Solar conversion, phase 2", "2100000", "Surveyed", 9), ("mwamba", "Depot fire-water pump", "1850000", "Qualified", 0), ("kilele", "Boiler feed pump", "360000", "Lost", None)]:
            lead = desk.post("contracts", "leads", region=CUSTOMERS[customer][1], customer_id=self.customers[customer], title=title, estimated_value=value, follow_up_on=self.day(follow) if follow is not None else None)
            if stage != "Lead":
                desk.post("contracts", f"leads/{lead['id']}/stage", stage=stage, survey_notes="Duty point confirmed on site" if stage == "Surveyed" else "")

    # Head office ----------------------------------------------------------

    def purchase(self, title, region, lines, offers, stop=None):
        """Requisition, supplier offers, order, approval, delivery, invoice and payment, as far as `stop`."""
        desk = self.desk
        request = desk.post("stores", "requisitions", region=region, title=title, lines=[{"part_id": self.parts[sku], "quantity": quantity} for sku, quantity in lines])
        rows = [desk.post("procurement", "vendor-quotes", requisition_id=request["id"], supplier_id=self.suppliers[supplier], delivery_days=days, notes="",
                          lines=[{"part_id": self.parts[sku], "unit_cost": str(cost)} for (sku, _), cost in zip(lines, costs)]) for supplier, days, costs in offers]
        desk.post("procurement", f"vendor-quotes/{rows[0]['id']}/create-po")
        if stop == "approval":
            return
        self.approve("requisitions", request["id"])
        if stop == "delivery":
            return
        order = next(x for x in desk.get("procurement", "purchase-orders")["rows"] if x["requisition_id"] == request["id"])
        share = 2 if stop == "part" else 1
        desk.send("stores", "POST", f"/api/operations/purchase-orders/{order['id']}/receipts", json={"grn_number": f"GRN-{order['id']:04d}", "notes": "Checked against the delivery note", "lines": [
            {"purchase_order_line_id": x["id"], "received_quantity": x["ordered"] // share, "accepted_quantity": x["ordered"] // share, "rejected_quantity": 0} for x in order["lines"]]})
        bill = desk.post("finance2", "supplier-bills", region=region, purchase_order_id=order["id"], reference=f"SI-{2600 + order['id']}",
                         lines=[{"purchase_order_line_id": x["id"], "quantity": x["ordered"] // share, "unit_cost": f"{float(x['unit_cost']):.2f}"} for x in order["lines"]])
        if stop == "part":
            return
        desk.post("finance", f"supplier-bills/{bill['id']}/pay")
        desk.post("finance", f"supplier-bills/{bill['id']}/settle", payment_reference=f"EFT-{order['id']:05d}", paid_on=self.day(0))

    def head_office(self):
        desk = self.desk
        self.purchase("Filters and hoses for the quarter", "Nairobi Kiambu", [("FILTER-10M", 200), ("HOSE-4M", 40)], [(1, 10, (1795, 5150)), (0, 6, (1860, 5300))])
        self.purchase("Dispenser nozzles", "Mombasa", [("NOZZLE-34", 60)], [(2, 4, (6650,)), (0, 12, (6490,))], stop="part")
        self.purchase("Seal kits and pressure switches", "Western", [("SEAL-KIT-32", 50), ("PRESS-SW", 20)], [(0, 9, (4050, 2980))], stop="delivery")
        self.purchase("Submersible cable, two drums", "Central South Rift", [("CABLE-3X6", 1000)], [(2, 7, (605,)), (1, 21, (588,))], stop="approval")
        for department, budget, claims in [("Fleet", 1800000, [("Fuel", "184000", "Fleet fuel cards, October"), ("Repairs", "96500", "Gearbox repair, KDA 000X")]),
                                           ("Workshop", 950000, [("Tools", "72400", "Torque wrenches and test gauges")]), ("Training", 420000, [("Courses", "128000", "Working at height renewals, eight staff")])]:
            centre = desk.post("finance", "cost-centres", department=department, region="Nairobi Kiambu", fiscal_year=self.today.year, name=f"{department} {self.today.year}", budget=str(budget))
            for category, amount, about in claims:
                claim = desk.post("manager", "expenses", cost_centre_id=centre["id"], category=category, amount=amount, incurred_on=self.day(-25), description=about)
                if category != "Courses":
                    desk.decide("finance", "expenses", claim["id"])

    def leave(self):
        desk = self.desk
        for who, start, days, approve, reason in [("procurement", -2, 5, True, "Family travel"), ("eastern", 12, 4, None, "Home leave"), ("western", 20, 6, None, "Annual leave"), ("support", 3, 2, False, "Personal errand")]:
            row = desk.post(who, "my/leave-requests", starts_on=self.day(start), ends_on=self.day(start + days + 1), days=str(days), reason=reason)
            if approve is not None:
                desk.decide("hrmanager", "hr-requests", row["id"], approve=approve, reason="Cover is arranged" if approve else "The helpdesk has no cover that week")

    def gate(self, stations):
        """Regional spares used in the field, the automatic dispatch, and the yard's checks."""
        desk = self.desk
        policies = {(x["region"], x["labels"]["part_id"].split(" ")[0]): x["id"] for x in desk.get("stores", "records/spares-policies")}
        permit = next(x["id"] for x in desk.get("western", "records/permits") if x["project_id"] == stations["id"])
        desk.post("western", f"spares-policies/{policies['Western', 'HOSE-4M']}/consume", permit_id=permit, quantity=6)
        waiting = {x["policy_id"]: x for x in desk.get("stores", "records/dispatches")}
        drive = waiting[policies["Nairobi Kiambu", "VFD-75"]]
        with self.session() as db:
            from app.models import ItemInstance, ItemStatus
            unit = db.query(ItemInstance).filter(ItemInstance.part_id == self.parts["VFD-75"], ItemInstance.status == ItemStatus.AVAILABLE).order_by(ItemInstance.id).first().serial_number
        desk.post("stores", f"dispatches/{drive['id']}/pick", scan_value=unit)
        nairobi = next(x for x in desk.get("nairobi", "records/permits") if x["status"] == "Approved")
        cleared = desk.post("stores", "gate-passes", permit_id=nairobi["id"], dispatch_id=drive["id"], vehicle="KDB 000Y", driver_id="Driver ID 00000002", load_reference="Drive for the Nairobi store")
        desk.post("yard", f"gate-passes/{cleared['id']}/scan", scan_value=unit)
        desk.post("yard", f"gate-passes/{cleared['id']}/release")
        hoses = waiting[policies["Western", "HOSE-4M"]]
        held = desk.post("stores", "gate-passes", permit_id=permit, dispatch_id=hoses["id"], vehicle="KDC 000Z", driver_id="Driver ID 00000003", load_reference="Hoses for the Western store")
        desk.post("yard", f"gate-passes/{held['id']}/exceptions", category="Damaged item", description="Two hoses have crushed end fittings")

    def accounts(self):
        """One locked account and one first-time sign-in, for the helpdesk screens."""
        for _ in range(5):
            self.desk.client.post("/auth/login", data={"username": EMAIL.format("eastern"), "password": "not-the-password"})

    def build(self):
        steps = [("organisation and stock", self.organisation), ("customers", self.directory), ("employees", self.people)]
        for name, step in steps:
            print(f"  {name}", flush=True)
            step()
        print("  contracts and projects", flush=True)
        self.mombasa(), self.nairobi()
        stations = self.western()
        self.rift(), self.thika(), self.eastern(), self.northern()
        print("  purchasing, leave and gate", flush=True)
        self.head_office(), self.leave(), self.gate(stations), self.accounts()
        self.apply_history()

    def apply_history(self):
        """The API stamps the moment of entry. Give past work its past dates, in this database only."""
        from sqlalchemy import text
        from app.db import engine
        from app.erp_models import ERP_MODELS
        known = {x.__tablename__ for x in ERP_MODELS}
        with engine.begin() as connection:
            for table, record_id, column, value in self.history:
                assert table in known and column.isidentifier()
                connection.execute(text(f"UPDATE {table} SET {column} = :value WHERE id = :id"), {"value": value.isoformat(" "), "id": record_id})
            connection.execute(text("UPDATE login_failures SET locked_until = :until"), {"until": (self.now + timedelta(hours=14)).replace(tzinfo=None).isoformat(" ")})
            connection.execute(text("UPDATE users SET must_change_password = 1 WHERE email = :email"), {"email": EMAIL.format("starter")})


def build(client, session):
    """Fill an empty preview database."""
    with session() as db:
        add_people(db)
    desk = Desk(client)
    for who in PEOPLE:
        desk.sign_in(who)
    Scenario(desk, session).build()
