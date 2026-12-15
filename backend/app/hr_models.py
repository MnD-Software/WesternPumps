"""Personnel, employee services and payroll; all rows remain tenant scoped."""
from datetime import date, datetime
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, JSON, LargeBinary, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.db import Base
from app.models import TimestampMixin
from app.erp_models import Scope


class Personnel(Base, Scope, TimestampMixin):
    __tablename__ = "erp_hr_personnel"
    __table_args__ = (UniqueConstraint("employee_id"),)
    employee_id: Mapped[int] = mapped_column(ForeignKey("erp_employees.id"))
    details: Mapped[dict] = mapped_column(JSON, default=dict)


class StaffService(Base, Scope, TimestampMixin):
    __tablename__ = "erp_hr_services"
    employee_id: Mapped[int] = mapped_column(ForeignKey("erp_employees.id"), index=True)
    category: Mapped[str] = mapped_column(String(60))
    subject: Mapped[str] = mapped_column(String(180))
    message: Mapped[str] = mapped_column(Text)
    starts_on: Mapped[date | None] = mapped_column(Date)
    ends_on: Mapped[date | None] = mapped_column(Date)
    amount: Mapped[float | None] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(String(30), default="Submitted")
    response: Mapped[str] = mapped_column(Text, default="")
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class HRWorkItem(Base, Scope, TimestampMixin):
    __tablename__ = "erp_hr_work_items"
    kind: Mapped[str] = mapped_column(String(40), index=True)
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("erp_employees.id"), index=True)
    title: Mapped[str] = mapped_column(String(180))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    due_on: Mapped[date | None] = mapped_column(Date)
    assigned_to: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(30), default="Draft")
    employee_visible: Mapped[bool] = mapped_column(Boolean, default=False)


class StaffAttendance(Base, Scope, TimestampMixin):
    __tablename__ = "erp_hr_time_entries"
    __table_args__ = (UniqueConstraint("employee_id", "work_date"),)
    employee_id: Mapped[int] = mapped_column(ForeignKey("erp_employees.id"), index=True)
    work_date: Mapped[date] = mapped_column(Date, index=True)
    check_in: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    check_out: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(30), default="Present")
    note: Mapped[str] = mapped_column(Text, default="")


class StaffNotice(Base, Scope, TimestampMixin):
    __tablename__ = "erp_hr_notices"
    title: Mapped[str] = mapped_column(String(180))
    body: Mapped[str] = mapped_column(Text)
    published: Mapped[bool] = mapped_column(Boolean, default=False)
    expires_on: Mapped[date | None] = mapped_column(Date)


class NoticeAcknowledgement(Base, TimestampMixin):
    __tablename__ = "erp_hr_notice_acknowledgements"
    __table_args__ = (UniqueConstraint("notice_id", "user_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    notice_id: Mapped[int] = mapped_column(ForeignKey("erp_hr_notices.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))


class StaffDocument(Base, Scope, TimestampMixin):
    __tablename__ = "erp_hr_documents"
    employee_id: Mapped[int] = mapped_column(ForeignKey("erp_employees.id"), index=True)
    title: Mapped[str] = mapped_column(String(180))
    filename: Mapped[str] = mapped_column(String(180))
    content_type: Mapped[str] = mapped_column(String(100))
    data: Mapped[bytes] = mapped_column(LargeBinary(length=5 * 1024 * 1024))
    employee_visible: Mapped[bool] = mapped_column(Boolean, default=True)


class SalaryStructure(Base, Scope, TimestampMixin):
    __tablename__ = "erp_hr_salary_structures"
    __table_args__ = (UniqueConstraint("employee_id", "effective_from"),)
    employee_id: Mapped[int] = mapped_column(ForeignKey("erp_employees.id"), index=True)
    effective_from: Mapped[date] = mapped_column(Date)
    effective_until: Mapped[date | None] = mapped_column(Date)
    values: Mapped[dict] = mapped_column(JSON)


class PayrollRun(Base, Scope, TimestampMixin):
    __tablename__ = "erp_hr_payroll_runs"
    __table_args__ = (UniqueConstraint("tenant_id", "period"),)
    period: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(30), default="Draft")
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    approval_note: Mapped[str] = mapped_column(Text, default="")
    paid_on: Mapped[date | None] = mapped_column(Date)
    payment_reference: Mapped[str] = mapped_column(String(180), default="")


class PayrollLine(Base, TimestampMixin):
    __tablename__ = "erp_hr_payroll_lines"
    __table_args__ = (UniqueConstraint("run_id", "employee_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("erp_hr_payroll_runs.id"), index=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("erp_employees.id"), index=True)
    salary_structure_id: Mapped[int] = mapped_column(ForeignKey("erp_hr_salary_structures.id"))
    snapshot: Mapped[dict] = mapped_column(JSON)


class PayrollRemittance(Base, Scope, TimestampMixin):
    __tablename__ = "erp_hr_payroll_remittances"
    __table_args__ = (UniqueConstraint("run_id", "kind"),)
    run_id: Mapped[int] = mapped_column(ForeignKey("erp_hr_payroll_runs.id"))
    kind: Mapped[str] = mapped_column(String(30))
    amount: Mapped[float] = mapped_column(Numeric(14, 2))
    paid_on: Mapped[date] = mapped_column(Date)
    reference: Mapped[str] = mapped_column(String(180))
