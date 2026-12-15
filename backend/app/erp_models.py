"""Additive Phase 2 tables. Existing inventory remains the stock authority."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models import TimestampMixin


class Scope:
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    region: Mapped[str] = mapped_column(String(100), index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))


class CommercialAccount(Base, Scope, TimestampMixin):
    __tablename__ = "erp_accounts"
    __table_args__ = (UniqueConstraint("tenant_id", "region", "customer_id"),)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    credit_limit: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    contacts: Mapped[list] = mapped_column(JSON, default=list)


class Lead(Base, Scope, TimestampMixin):
    __tablename__ = "erp_leads"
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    title: Mapped[str] = mapped_column(String(255))
    stage: Mapped[str] = mapped_column(String(30), default="Lead")
    lost_reason: Mapped[str] = mapped_column(Text, default="", server_default="")
    survey_notes: Mapped[str] = mapped_column(Text, default="")
    estimated_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    follow_up_on: Mapped[date | None] = mapped_column(Date)


class Quotation(Base, Scope, TimestampMixin):
    __tablename__ = "erp_quotations"
    lead_id: Mapped[int] = mapped_column(ForeignKey("erp_leads.id"))
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    title: Mapped[str] = mapped_column(String(255))
    lines: Mapped[list] = mapped_column(JSON)
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    cost_total: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(String(30), default="Pending Approval")
    approval_reason: Mapped[str] = mapped_column(Text, default="")
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    valid_until: Mapped[date | None] = mapped_column(Date)


class Contract(Base, Scope, TimestampMixin):
    __tablename__ = "erp_contracts"
    __table_args__ = (UniqueConstraint("quotation_id"),)
    quotation_id: Mapped[int] = mapped_column(ForeignKey("erp_quotations.id"))
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    title: Mapped[str] = mapped_column(String(255))
    site: Mapped[str] = mapped_column(String(255))
    value: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(String(30), default="Active")
    closed_on: Mapped[date | None] = mapped_column(Date)
    closure_reason: Mapped[str | None] = mapped_column(Text)


class Project(Base, Scope, TimestampMixin):
    __tablename__ = "erp_projects"
    contract_id: Mapped[int] = mapped_column(ForeignKey("erp_contracts.id"))
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), unique=True)
    title: Mapped[str] = mapped_column(String(255))
    scheduled_start: Mapped[datetime] = mapped_column(DateTime)
    actual_start: Mapped[datetime | None] = mapped_column(DateTime)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(30), default="Not Attended")
    allowance_budget: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    checklist_passed: Mapped[bool] = mapped_column(Boolean, default=False)
    commissioning_passed: Mapped[bool] = mapped_column(Boolean, default=False)
    stock_reconciled: Mapped[bool] = mapped_column(Boolean, default=False)
    client_signoff: Mapped[str] = mapped_column(String(255), default="")
    signoff_document_id: Mapped[int | None] = mapped_column(ForeignKey("erp_documents.id"))


class Employee(Base, Scope, TimestampMixin):
    __tablename__ = "erp_employees"
    __table_args__ = (UniqueConstraint("user_id"),)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(255))
    job_title: Mapped[str | None] = mapped_column(String(120))
    emergency_contact: Mapped[str] = mapped_column(Text)
    leave_balance: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Certification(Base, Scope, TimestampMixin):
    __tablename__ = "erp_certifications"
    employee_id: Mapped[int] = mapped_column(ForeignKey("erp_employees.id"))
    title: Mapped[str] = mapped_column(String(255))
    expires_on: Mapped[date] = mapped_column(Date)


class HrRequest(Base, Scope, TimestampMixin):
    __tablename__ = "erp_hr_requests"
    employee_id: Mapped[int] = mapped_column(ForeignKey("erp_employees.id"))
    project_id: Mapped[int | None] = mapped_column(ForeignKey("erp_projects.id"))
    kind: Mapped[str] = mapped_column(String(20))
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="Pending Approval")
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class Attendance(Base, Scope, TimestampMixin):
    __tablename__ = "erp_site_attendance"
    __table_args__ = (UniqueConstraint("project_id", "technician_id", "attended_on"),)
    project_id: Mapped[int] = mapped_column(ForeignKey("erp_projects.id"))
    technician_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    attended_on: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(30))


class Permit(Base, Scope, TimestampMixin):
    __tablename__ = "erp_permits"
    project_id: Mapped[int] = mapped_column(ForeignKey("erp_projects.id"))
    technician_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    valid_from: Mapped[datetime] = mapped_column(DateTime)
    valid_until: Mapped[datetime] = mapped_column(DateTime)
    jra: Mapped[list] = mapped_column(JSON)
    jra_signed: Mapped[bool] = mapped_column(Boolean)
    ppe: Mapped[dict] = mapped_column(JSON)
    photo_id: Mapped[int] = mapped_column(ForeignKey("erp_documents.id"))
    status: Mapped[str] = mapped_column(String(30), default="Pending Approval")
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class Document(Base, Scope, TimestampMixin):
    __tablename__ = "erp_documents"
    entity_type: Mapped[str] = mapped_column(String(30))
    entity_id: Mapped[int] = mapped_column(Integer)
    filename: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(100))
    storage_key: Mapped[str] = mapped_column(String(80), unique=True)
    sha256: Mapped[str] = mapped_column(String(64))
    size: Mapped[int] = mapped_column(Integer)


class Milestone(Base, Scope, TimestampMixin):
    __tablename__ = "erp_milestones"
    project_id: Mapped[int] = mapped_column(ForeignKey("erp_projects.id"))
    title: Mapped[str] = mapped_column(String(255))
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    due_on: Mapped[date | None] = mapped_column(Date)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)


class ErpInvoice(Base, Scope, TimestampMixin):
    __tablename__ = "erp_invoices"
    __table_args__ = (UniqueConstraint("milestone_id"),)
    milestone_id: Mapped[int] = mapped_column(ForeignKey("erp_milestones.id"))
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    project_id: Mapped[int] = mapped_column(ForeignKey("erp_projects.id"))
    subtotal: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    tax: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    due_on: Mapped[date] = mapped_column(Date)


class Receipt(Base, Scope, TimestampMixin):
    __tablename__ = "erp_receipts"
    __table_args__ = (UniqueConstraint("tenant_id", "reference"),)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("erp_invoices.id"))
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    reference: Mapped[str] = mapped_column(String(100))
    received_on: Mapped[date] = mapped_column(Date)


class CreditNote(Base, Scope, TimestampMixin):
    __tablename__ = "erp_credit_notes"
    invoice_id: Mapped[int] = mapped_column(ForeignKey("erp_invoices.id"))
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    subtotal: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    tax: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    reason: Mapped[str] = mapped_column(Text)


class Expense(Base, Scope, TimestampMixin):
    __tablename__ = "erp_expenses"
    # A claim belongs to a project, or to a departmental cost centre.
    project_id: Mapped[int | None] = mapped_column(ForeignKey("erp_projects.id"))
    cost_centre_id: Mapped[int | None] = mapped_column(ForeignKey("erp_cost_centres.id"))
    incurred_on: Mapped[date | None] = mapped_column(Date)
    category: Mapped[str] = mapped_column(String(50))
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="Pending Approval")
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class FinancialClosure(Base, Scope, TimestampMixin):
    __tablename__ = "erp_financial_closures"
    __table_args__ = (UniqueConstraint("project_id"),)
    project_id: Mapped[int] = mapped_column(ForeignKey("erp_projects.id"))
    snapshot: Mapped[dict] = mapped_column(JSON)
    signed_by: Mapped[int] = mapped_column(ForeignKey("users.id"))


class SparesPolicy(Base, Scope, TimestampMixin):
    __tablename__ = "erp_spares_policies"
    __table_args__ = (UniqueConstraint("tenant_id", "part_id", "location_id"),)
    part_id: Mapped[int] = mapped_column(ForeignKey("parts.id"))
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"))
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("locations.id"))
    threshold: Mapped[int] = mapped_column(Integer)
    target: Mapped[int] = mapped_column(Integer)


class SparesDispatch(Base, Scope, TimestampMixin):
    __tablename__ = "erp_spares_dispatches"
    policy_id: Mapped[int] = mapped_column(ForeignKey("erp_spares_policies.id"))
    open_key: Mapped[str | None] = mapped_column(String(80), unique=True)
    quantity: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30), default="Pending Clearance")


class GatePass(Base, Scope, TimestampMixin):
    __tablename__ = "erp_gate_passes"
    permit_id: Mapped[int] = mapped_column(ForeignKey("erp_permits.id"))
    dispatch_id: Mapped[int | None] = mapped_column(ForeignKey("erp_spares_dispatches.id"), unique=True)
    stock_request_id: Mapped[int | None] = mapped_column(ForeignKey("stock_requests.id"), unique=True)
    vehicle: Mapped[str] = mapped_column(String(60))
    driver_id: Mapped[str] = mapped_column(String(100))
    load_reference: Mapped[str] = mapped_column(Text)
    released_at: Mapped[datetime | None] = mapped_column(DateTime)
    released_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime)
    cancel_reason: Mapped[str | None] = mapped_column(Text)


class SupplierBill(Base, Scope, TimestampMixin):
    __tablename__ = "erp_supplier_bills"
    __table_args__ = (UniqueConstraint("tenant_id", "supplier_id", "reference"),)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"))
    purchase_order_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id"))
    reference: Mapped[str] = mapped_column(String(100))
    lines: Mapped[list] = mapped_column(JSON)
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(String(30), default="Matched")
    payment_reference: Mapped[str | None] = mapped_column(String(100))
    paid_on: Mapped[date | None] = mapped_column(Date)


class ErpSettings(Base, TimestampMixin):
    __tablename__ = "erp_settings"
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), primary_key=True)
    minimum_margin: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    maximum_discount: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    director_threshold: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("locations.id"))
    # Printed on customer and supplier documents.
    company_name: Mapped[str | None] = mapped_column(String(255))
    company_address: Mapped[str | None] = mapped_column(Text)
    company_phone: Mapped[str | None] = mapped_column(String(120))
    company_email: Mapped[str | None] = mapped_column(String(255))
    tax_pin: Mapped[str | None] = mapped_column(String(60))
    default_tax_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    quote_validity_days: Mapped[int | None] = mapped_column(Integer)
    quote_terms: Mapped[str | None] = mapped_column(Text)
    payment_instructions: Mapped[str | None] = mapped_column(Text)


class ProjectStockCost(Base, Scope, TimestampMixin):
    __tablename__ = "erp_project_stock_costs"
    transaction_id: Mapped[int] = mapped_column(ForeignKey("stock_transactions.id"), unique=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("erp_projects.id"))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))


class CostCentre(Base, Scope, TimestampMixin):
    __tablename__ = "erp_cost_centres"
    name: Mapped[str] = mapped_column(String(255))
    budget: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    project_id: Mapped[int | None] = mapped_column(ForeignKey("erp_projects.id"), unique=True)
    department: Mapped[str | None] = mapped_column(String(100))
    fiscal_year: Mapped[int | None] = mapped_column(Integer)


class Incident(Base, Scope, TimestampMixin):
    __tablename__ = "erp_incidents"
    project_id: Mapped[int] = mapped_column(ForeignKey("erp_projects.id"))
    occurred_on: Mapped[date] = mapped_column(Date)
    description: Mapped[str] = mapped_column(Text)
    corrective_action: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="Open")
    severity: Mapped[str] = mapped_column(String(20), default="Medium", server_default="Medium")
    closed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime)
    closure_notes: Mapped[str | None] = mapped_column(Text)


class InstalledAsset(Base, Scope, TimestampMixin):
    __tablename__ = "erp_installed_assets"
    project_id: Mapped[int] = mapped_column(ForeignKey("erp_projects.id"))
    part_id: Mapped[int] = mapped_column(ForeignKey("parts.id"))
    serial_number: Mapped[str] = mapped_column(String(120), unique=True)
    warranty_until: Mapped[date] = mapped_column(Date)
    amc_until: Mapped[date | None] = mapped_column(Date)
    next_service_on: Mapped[date] = mapped_column(Date)


class ServiceTicket(Base, Scope, TimestampMixin):
    __tablename__ = "erp_service_tickets"
    asset_id: Mapped[int] = mapped_column(ForeignKey("erp_installed_assets.id"))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="Open")
    resolution: Mapped[str] = mapped_column(Text, default="")
    priority: Mapped[str] = mapped_column(String(20), default="Normal", server_default="Normal")
    assigned_to: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    due_at: Mapped[datetime | None] = mapped_column(DateTime)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime)


class Requisition(Base, Scope, TimestampMixin):
    __tablename__ = "erp_requisitions"
    project_id: Mapped[int | None] = mapped_column(ForeignKey("erp_projects.id"))
    title: Mapped[str] = mapped_column(String(255))
    lines: Mapped[list] = mapped_column(JSON)
    purchase_order_id: Mapped[int | None] = mapped_column(ForeignKey("purchase_orders.id"), unique=True)
    status: Mapped[str] = mapped_column(String(30), default="RFQ")
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class VendorQuote(Base, Scope, TimestampMixin):
    __tablename__ = "erp_vendor_quotes"
    __table_args__ = (UniqueConstraint("requisition_id", "supplier_id"),)
    requisition_id: Mapped[int] = mapped_column(ForeignKey("erp_requisitions.id"))
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"))
    lines: Mapped[list] = mapped_column(JSON)
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    delivery_days: Mapped[int] = mapped_column(Integer)
    notes: Mapped[str] = mapped_column(Text, default="")


Invoice = ErpInvoice

ERP_MODELS = [CommercialAccount, Lead, Quotation, Contract, Project, Employee, Certification,
              HrRequest, Attendance, Permit, Document, Milestone, Invoice, Receipt, CreditNote,
              Expense, FinancialClosure, SparesPolicy, SparesDispatch, GatePass, SupplierBill,
              ProjectStockCost, CostCentre, Incident, InstalledAsset, ServiceTicket, Requisition, VendorQuote]
