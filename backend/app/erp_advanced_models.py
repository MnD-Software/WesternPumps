"""Additive enterprise records; inventory and posted financial documents stay authoritative."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.erp_models import Scope
from app.models import TimestampMixin


class UserRegionAccess(Base, Scope, TimestampMixin):
    __tablename__ = "erp_user_region_access"
    __table_args__ = (UniqueConstraint("tenant_id", "user_id", "region"),)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))


class CustomerContact(Base, Scope, TimestampMixin):
    __tablename__ = "erp_customer_contacts"
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    name: Mapped[str] = mapped_column(String(255))
    position: Mapped[str] = mapped_column(String(255), default="")
    email: Mapped[str] = mapped_column(String(255), default="")
    phone: Mapped[str] = mapped_column(String(60), default="")


class CustomerSite(Base, Scope, TimestampMixin):
    __tablename__ = "erp_customer_sites"
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    name: Mapped[str] = mapped_column(String(255))
    address: Mapped[str] = mapped_column(Text)
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("erp_customer_contacts.id"))


class ContractTerms(Base, Scope, TimestampMixin):
    __tablename__ = "erp_contract_terms"
    contract_id: Mapped[int] = mapped_column(ForeignKey("erp_contracts.id"), unique=True)
    scope_text: Mapped[str] = mapped_column(Text)
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)
    response_hours: Mapped[int] = mapped_column(Integer)
    site_ids: Mapped[list] = mapped_column(JSON)


class ContractAmendment(Base, Scope, TimestampMixin):
    __tablename__ = "erp_contract_amendments"
    contract_id: Mapped[int] = mapped_column(ForeignKey("erp_contracts.id"))
    revised_value: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    scope_text: Mapped[str] = mapped_column(Text)
    ends_on: Mapped[date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(Text)
    signed_document_id: Mapped[int] = mapped_column(ForeignKey("erp_documents.id"))
    status: Mapped[str] = mapped_column(String(30), default="Pending Approval")
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class ContractBom(Base, Scope, TimestampMixin):
    __tablename__ = "erp_contract_bom"
    contract_id: Mapped[int] = mapped_column(ForeignKey("erp_contracts.id"))
    part_id: Mapped[int] = mapped_column(ForeignKey("parts.id"))
    quantity: Mapped[int] = mapped_column(Integer)
    consumed_quantity: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    reservation_id: Mapped[int] = mapped_column(ForeignKey("stock_reservations.id"), unique=True)
    status: Mapped[str] = mapped_column(String(30), default="Reserved")


class CommissioningTest(Base, Scope, TimestampMixin):
    __tablename__ = "erp_commissioning_tests"
    project_id: Mapped[int] = mapped_column(ForeignKey("erp_projects.id"))
    name: Mapped[str] = mapped_column(String(255))
    unit: Mapped[str] = mapped_column(String(60))
    minimum: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    maximum: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    measured: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    result: Mapped[str] = mapped_column(String(30), default="Pending")
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class ServicePlan(Base, Scope, TimestampMixin):
    __tablename__ = "erp_service_plans"
    asset_id: Mapped[int] = mapped_column(ForeignKey("erp_installed_assets.id"), unique=True)
    interval_days: Mapped[int] = mapped_column(Integer)
    response_hours: Mapped[int] = mapped_column(Integer)
    next_due: Mapped[date] = mapped_column(Date)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class ServiceVisit(Base, Scope, TimestampMixin):
    __tablename__ = "erp_service_visits"
    __table_args__ = (UniqueConstraint("plan_id", "due_on"),)
    plan_id: Mapped[int] = mapped_column(ForeignKey("erp_service_plans.id"))
    asset_id: Mapped[int] = mapped_column(ForeignKey("erp_installed_assets.id"))
    due_on: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(30), default="Scheduled")
    completed_on: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str] = mapped_column(Text, default="")


class LeaveAllocation(Base, Scope, TimestampMixin):
    __tablename__ = "erp_leave_allocations"
    __table_args__ = (UniqueConstraint("employee_id", "year"),)
    employee_id: Mapped[int] = mapped_column(ForeignKey("erp_employees.id"))
    year: Mapped[int] = mapped_column(Integer)
    days: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    reason: Mapped[str] = mapped_column(Text)


class PerDiemDisbursement(Base, Scope, TimestampMixin):
    __tablename__ = "erp_perdiem_disbursements"
    __table_args__ = (UniqueConstraint("tenant_id", "reference"),)
    hr_request_id: Mapped[int] = mapped_column(ForeignKey("erp_hr_requests.id"), unique=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("erp_projects.id"))
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    reference: Mapped[str] = mapped_column(String(100))
    paid_on: Mapped[date] = mapped_column(Date)


class DocumentVersion(Base, Scope, TimestampMixin):
    __tablename__ = "erp_document_versions"
    document_id: Mapped[int] = mapped_column(ForeignKey("erp_documents.id"), unique=True)
    previous_document_id: Mapped[int] = mapped_column(ForeignKey("erp_documents.id"))
    reason: Mapped[str] = mapped_column(Text)


class RecordComment(Base, Scope, TimestampMixin):
    __tablename__ = "erp_record_comments"
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[int] = mapped_column(Integer)
    body: Mapped[str] = mapped_column(Text)


class RecordAssignment(Base, Scope, TimestampMixin):
    __tablename__ = "erp_record_assignments"
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[int] = mapped_column(Integer)
    assigned_to: Mapped[int] = mapped_column(ForeignKey("users.id"))
    due_on: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(30), default="Open")
    note: Mapped[str] = mapped_column(Text)


class DispatchPick(Base, Scope, TimestampMixin):
    __tablename__ = "erp_dispatch_picks"
    __table_args__ = (UniqueConstraint("dispatch_id", "instance_id"),)
    dispatch_id: Mapped[int] = mapped_column(ForeignKey("erp_spares_dispatches.id"))
    instance_id: Mapped[int] = mapped_column(ForeignKey("item_instances.id"))
    scan_value: Mapped[str] = mapped_column(String(255))


class SessionRevocation(Base, TimestampMixin):
    __tablename__ = "erp_session_revocations"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"))
    invalid_before: Mapped[datetime] = mapped_column(DateTime)


ADVANCED_MODELS = [UserRegionAccess, CustomerContact, CustomerSite, ContractTerms, ContractAmendment,
    ContractBom, CommissioningTest, ServicePlan, ServiceVisit, LeaveAllocation, PerDiemDisbursement,
    DocumentVersion, RecordComment, RecordAssignment, DispatchPick]
