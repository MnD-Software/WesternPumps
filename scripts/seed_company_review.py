"""Build a private source-backed review, with no invented trading transactions.
The source workbooks and resulting SQLite database stay outside version control.
"""
import hashlib
import json
from pathlib import Path


def fingerprint(inventory, technicians):
    return {"inventory_sha256":hashlib.sha256(Path(inventory).read_bytes()).hexdigest(),
            "technicians_sha256":hashlib.sha256(Path(technicians).read_bytes()).hexdigest()}


def build(client, session, inventory, technicians):
    from sqlalchemy import select
    from app import erp_models as m
    from app.erp_advanced_models import UserRegionAccess, CustomerSite
    from app.models import User, TechnicianZoneAssignment, Customer
    from preview_data import Desk, PEOPLE, EMAIL, add_people
    with session() as db:
        add_people(db, role_labels=True)
    desk = Desk(client)
    desk.sign_in("admin")
    desk.post("admin", "organization/setup", stores=True, key_accounts=True)
    report = {"profile":"company", **fingerprint(inventory, technicians), "transactions":"None invented", "stock_location":"Kiambu (Juja)"}
    for kind, source, endpoint in [("inventory", inventory, "inventory-xlsx"), ("technicians", technicians, "technicians-zones-xlsx")]:
        with open(source, "rb") as handle:
            result = desk.send("admin", "POST", f"/api/import/{endpoint}", files={"file":(Path(source).name, handle.read(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
        if result["failed"]: raise RuntimeError(f"{kind} import needs correction: {result['errors']}")
        report[kind] = result
    with session() as db:
        admin = db.scalar(select(User).where(User.email == EMAIL.format("admin")))
        for key, (_, _, _, extra, _) in PEOPLE.items():
            user = db.scalar(select(User).where(User.email == EMAIL.format(key)))
            for region in extra:
                db.add(UserRegionAccess(tenant_id=1, region=region, user_id=user.id, created_by=admin.id))
        zones = list(db.scalars(select(TechnicianZoneAssignment).order_by(TechnicianZoneAssignment.id)))
        users = {u.id:u for u in db.scalars(select(User).where(User.email.like("%@pending.example.com")))}
        for user in users.values():
            db.add(m.Employee(tenant_id=1, region=user.region or "Nairobi Kiambu", created_by=admin.id, user_id=user.id,
                              name=user.full_name, job_title="Technician", emergency_contact="", leave_balance=0, active=False))
        # Client-code mapping explicitly confirmed by the owner in this session.
        clients = {"TEMK":"TotalEnergies", "VEK":"Vivo Energy"}
        accounts = {c.name:c.id for c in db.scalars(select(Customer).where(Customer.tenant_id == 1))}
        sites, unknown_codes = set(), set()
        from app.routers.imports import canonical_region
        for zone in zones:
            customer = clients.get((zone.client_code or "").strip().upper())
            if not customer:
                unknown_codes.add(zone.client_code)
                continue
            region = canonical_region(zone.region_label)
            if not region: raise RuntimeError("A technician region could not be mapped without guessing")
            key = (accounts[customer], region, zone.station_name.casefold())
            if key not in sites:
                db.add(CustomerSite(tenant_id=1, region=region, created_by=admin.id, customer_id=accounts[customer], name=zone.station_name, address=""))
                sites.add(key)
        db.commit()
        report.update({"technician_people":len(users), "zone_assignments":len(zones), "customer_sites":len(sites),
                       "client_codes_unmapped":sorted(str(x) for x in unknown_codes),
                       "notes":["Eastern heading says 27 sites; all 30 listed assignments are preserved.",
                                "No Northern Kenya assignments occur in the supplied zoning workbook.",
                                "Commercial limits, item costs, opening leave, certifications and financial postings require source confirmation.",
                                "Real technician identifiers are inactive, have unique random passwords and need approved logins."]})
    return report
