"""Operational records the SRS requires beyond the Phase 2 core: surveys, field
checklists, gate verification, the approval ledger, notification state and the
database-backed attachment store."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, LargeBinary, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.erp_models import Scope
from app.models import TimestampMixin


class SiteSurvey(Base, Scope, TimestampMixin):
    __tablename__ = "erp_site_surveys"
    lead_id: Mapped[int] = mapped_column(ForeignKey("erp_leads.id"))
    site_id: Mapped[int | None] = mapped_column(ForeignKey("erp_customer_sites.id"))
    surveyed_on: Mapped[date] = mapped_column(Date)
    water_source: Mapped[str] = mapped_column(String(120), default="")
    flow_m3h: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    head_m: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    power_supply: Mapped[str] = mapped_column(String(120), default="")
    conditions: Mapped[str] = mapped_column(Text)
    recommendations: Mapped[str] = mapped_column(Text)


class ChecklistItem(Base, Scope, TimestampMixin):
    __tablename__ = "erp_checklist_items"
    project_id: Mapped[int] = mapped_column(ForeignKey("erp_projects.id"))
    title: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(30), default="Pending")
    notes: Mapped[str] = mapped_column(Text, default="")
    checked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    checked_at: Mapped[datetime | None] = mapped_column(DateTime)


class GateScan(Base, Scope, TimestampMixin):
    """Serials read at the gate, checked against what stores released."""
    __tablename__ = "erp_gate_scans"
    __table_args__ = (UniqueConstraint("gate_pass_id", "instance_id"),)
    gate_pass_id: Mapped[int] = mapped_column(ForeignKey("erp_gate_passes.id"))
    instance_id: Mapped[int] = mapped_column(ForeignKey("item_instances.id"))
    scan_value: Mapped[str] = mapped_column(String(255))


class GateException(Base, Scope, TimestampMixin):
    __tablename__ = "erp_gate_exceptions"
    gate_pass_id: Mapped[int] = mapped_column(ForeignKey("erp_gate_passes.id"))
    category: Mapped[str] = mapped_column(String(60))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="Open")
    resolution: Mapped[str] = mapped_column(Text, default="")
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class KeyAccount(Base, Scope, TimestampMixin):
    """Marks an existing customer as a contracted enterprise account."""
    __tablename__ = "erp_key_accounts"
    __table_args__ = (UniqueConstraint("tenant_id", "customer_id"),)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    display_name: Mapped[str] = mapped_column(String(120))


class ApprovalRule(Base, TimestampMixin):
    """One step of an approval chain. Steps apply when the amount reaches their minimum."""
    __tablename__ = "erp_approval_rules"
    __table_args__ = (UniqueConstraint("tenant_id", "kind", "step"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    step: Mapped[int] = mapped_column(Integer)
    role: Mapped[str] = mapped_column(String(50))
    minimum_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    updated_by: Mapped[int] = mapped_column(ForeignKey("users.id"))


class ApprovalDecision(Base, Scope, TimestampMixin):
    """Append-only: who decided which step, when, and why."""
    __tablename__ = "erp_approval_decisions"
    __table_args__ = (UniqueConstraint("entity_type", "entity_id", "step"),)
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[int] = mapped_column(Integer)
    step: Mapped[int] = mapped_column(Integer)
    role: Mapped[str] = mapped_column(String(50))
    approved: Mapped[bool] = mapped_column(Boolean)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    reason: Mapped[str] = mapped_column(Text)


class NotificationRead(Base, TimestampMixin):
    __tablename__ = "erp_notification_reads"
    __table_args__ = (UniqueConstraint("user_id", "alert_key"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    alert_key: Mapped[str] = mapped_column(String(120))


class DocumentBlob(Base, TimestampMixin):
    """Attachment bytes, for hosts whose disk does not survive a restart."""
    __tablename__ = "erp_document_blobs"
    storage_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    content: Mapped[bytes] = mapped_column(LargeBinary(length=2**24 - 1))


OPERATIONS_MODELS = [SiteSurvey, ChecklistItem, GateScan, GateException, KeyAccount,
                     ApprovalRule, ApprovalDecision, NotificationRead, DocumentBlob]
