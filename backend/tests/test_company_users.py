"""Private roster seeding and reimport safety, using synthetic identities only."""
import csv
from pathlib import Path
import sys

import openpyxl
import pytest
from sqlalchemy import select, func
from sqlalchemy.orm import Session, sessionmaker
from fastapi import HTTPException

from app.models import User, TechnicianZoneAssignment
from app.routers.imports import _import_technician_workbook
from test_erp_workflows import env

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from company_users import apply_company_users


def zoning():
    book = openpyxl.Workbook()
    for row in [["MSA MAINTENANCE AREA"], ["SOURCE TECHNICIAN"], ["STATION", "CLIENT"], ["Source site", "TEMK"]]:
        book.active.append(row)
    return book


def prepare(env):
    engine = env[2]
    with Session(engine) as db:
        db.get(User, 1).email = "admin@demo.example.com"
        db.get(User, 5).email = "field@demo.example.com"
        db.get(User, 6).email = "hr@demo.example.com"
        db.get(User, 11).email = "director@demo.example.com"
        db.commit()
        _import_technician_workbook(zoning(), db, db.get(User, 1), False)
    return sessionmaker(bind=engine, autoflush=False)


def roster(tmp_path):
    target = tmp_path / "approved.csv"
    with target.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["name", "login", "role", "regions", "stations"])
        writer.writeheader()
        writer.writerows([
            {"name": "SOURCE TECHNICIAN", "login": "source.technician@example.com", "role": "technician", "regions": "Mombasa", "stations": 1},
            {"name": "People Coordinator", "login": "people@example.com", "role": "hr_officer"},
            {"name": "Director", "login": "director@example.com", "role": "managing_director"},
        ])
    return target


def test_roster_activates_source_users_and_disables_corresponding_review_accounts(env, tmp_path):
    session = prepare(env)
    with session() as db:
        tech_id = db.scalar(select(User.id).where(User.full_name == "SOURCE TECHNICIAN"))
        zone_id = db.scalar(select(TechnicianZoneAssignment.id).where(TechnicianZoneAssignment.user_id == tech_id))
    result = apply_company_users(session, roster(tmp_path), "Synthetic-123!")
    assert result == {"accounts": 3, "updated": 3, "review_accounts_disabled": 3}
    with session() as db:
        user = db.get(User, tech_id)
        assert user.email == "source.technician@example.com" and user.is_active and user.must_change_password
        assert db.get(TechnicianZoneAssignment, zone_id).user_id == tech_id
        assert db.get(User, 1).is_active
        assert all(not db.get(User, i).is_active for i in [5, 6, 11])


def test_restart_preserves_changed_passwords_and_updates_the_existing_hr_name(env, tmp_path):
    session = prepare(env)
    path = roster(tmp_path)
    apply_company_users(session, path, "Synthetic-123!")
    with session() as db:
        user = db.scalar(select(User).where(User.email == "source.technician@example.com"))
        user.password_hash = "owner-changed-hash"
        user.must_change_password = False
        hr = db.scalar(select(User).where(User.email == "people@example.com"))
        hr.full_name = "Old HR label"
        hr_id = hr.id
        db.commit()
    assert apply_company_users(session, path)["updated"] == 1
    assert apply_company_users(session, path)["updated"] == 0
    with session() as db:
        user = db.scalar(select(User).where(User.email == "source.technician@example.com"))
        assert user.password_hash == "owner-changed-hash" and not user.must_change_password
        assert db.get(User, hr_id).full_name == "People Coordinator"


def test_zoning_reimport_reuses_an_activated_login_and_dry_run_agrees(env, tmp_path):
    session = prepare(env)
    apply_company_users(session, roster(tmp_path), "Synthetic-123!")
    with session() as db:
        tech = db.scalar(select(User).where(User.email == "source.technician@example.com"))
        original_id, original_hash = tech.id, tech.password_hash
        for dry_run in [True, False]:
            result = _import_technician_workbook(zoning(), db, db.get(User, 1), dry_run)
            assert result.created_users == 0 and result.updated_users == 1
        assert db.scalar(select(func.count()).select_from(User).where(User.full_name == "SOURCE TECHNICIAN")) == 1
        assert db.get(User, original_id).email == "source.technician@example.com"
        assert db.get(User, original_id).password_hash == original_hash
        assert db.get(User, original_id).is_active


def test_duplicate_technician_identity_is_refused_before_assignment_replacement(env):
    session = prepare(env)
    with session() as db:
        db.add(User(tenant_id=1, email="duplicate@example.com", full_name="SOURCE TECHNICIAN", role="technician", password_hash="unused"))
        db.commit()
        count = db.scalar(select(func.count()).select_from(TechnicianZoneAssignment))
        with pytest.raises(HTTPException) as error:
            _import_technician_workbook(zoning(), db, db.get(User, 1), False)
        assert error.value.status_code == 409
        assert db.scalar(select(func.count()).select_from(TechnicianZoneAssignment)) == count


def test_failed_profile_activation_does_not_partially_rename_accounts(env, tmp_path):
    session = prepare(env)
    with pytest.raises(ValueError, match="COMPANY_USER_INITIAL_PASSWORD"):
        apply_company_users(session, roster(tmp_path))
    with session() as db:
        user = db.scalar(select(User).where(User.full_name == "SOURCE TECHNICIAN"))
        assert not user.is_active and user.email.endswith("@pending.example.com")


def test_approved_hr_director_upgrade_preserves_password_and_creates_employee_service_profile(env, tmp_path):
    from app.erp_models import Employee
    session = prepare(env)
    path = roster(tmp_path)
    apply_company_users(session, path, "Synthetic-123!")
    before = path.read_text(encoding="utf-8")
    path.write_text(before.replace("hr_officer", "hr_director"), encoding="utf-8")
    with session() as db:
        user = db.scalar(select(User).where(User.email == "people@example.com"))
        old_hash = user.password_hash
        user_id = user.id
    apply_company_users(session, path)
    with session() as db:
        assert db.get(User, user_id).role == "hr_director"
        assert db.get(User, user_id).password_hash == old_hash
        profile = db.scalar(select(Employee).where(Employee.user_id == user_id))
        assert profile.active and profile.name == "People Coordinator" and profile.leave_balance == 0
