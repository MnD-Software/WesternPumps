from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


REGIONS = ["Mombasa", "Northern Kenya", "Nairobi Kiambu", "Thika Rd", "Central South Rift", "Western", "Eastern"]
Region = Literal["Mombasa", "Northern Kenya", "Nairobi Kiambu", "Thika Rd", "Central South Rift", "Western", "Eastern"]
Money = Decimal


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class RegionalInput(Input):
    region: Region


class SettingsInput(Input):
    minimum_margin: Decimal = Field(ge=0, le=100, decimal_places=2)
    maximum_discount: Decimal = Field(ge=0, le=100, decimal_places=2)
    director_threshold: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    warehouse_id: int = Field(gt=0)
    company_name: str | None = Field(default=None, max_length=255)
    company_address: str | None = Field(default=None, max_length=2000)
    company_phone: str | None = Field(default=None, max_length=120)
    company_email: str | None = Field(default=None, max_length=255)
    tax_pin: str | None = Field(default=None, max_length=60)
    default_tax_rate: Decimal | None = Field(default=None, ge=0, le=100, decimal_places=2)
    quote_validity_days: int | None = Field(default=None, ge=1, le=365)
    quote_terms: str | None = Field(default=None, max_length=4000)
    payment_instructions: str | None = Field(default=None, max_length=2000)


class AccountInput(RegionalInput):
    customer_id: int
    credit_limit: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    contacts: list[str] = Field(default_factory=list, max_length=50)


class LeadInput(RegionalInput):
    customer_id: int
    title: str = Field(min_length=1, max_length=255)
    survey_notes: str = Field(default="", max_length=10000)
    estimated_value: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    follow_up_on: date | None = None


class QuoteLine(Input):
    """An inventory item, or a described service with its own cost."""
    part_id: int | None = None
    description: str | None = Field(default=None, min_length=1, max_length=255)
    unit_cost: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    quantity: int = Field(gt=0, le=1000000)
    unit_price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    discount: Decimal = Field(default=Decimal(0), ge=0, le=100, decimal_places=2)

    @model_validator(mode="after")
    def item_or_service(self):
        if self.part_id is None and (not self.description or self.unit_cost is None):
            raise ValueError("A service line needs a description and its unit cost")
        if self.part_id is not None and self.unit_cost is not None:
            raise ValueError("The cost of an inventory item comes from its stock record")
        return self


class QuoteInput(Input):
    lead_id: int
    valid_until: date | None = None
    lines: list[QuoteLine] = Field(min_length=1, max_length=100)


class Decision(Input):
    approve: bool
    reason: str = Field(min_length=1, max_length=2000)


class ContractInput(Input):
    quotation_id: int
    site: str = Field(min_length=1, max_length=255)
    signed_document_id: int


class ProjectInput(Input):
    contract_id: int
    title: str = Field(min_length=1, max_length=255)
    scheduled_start: datetime
    allowance_budget: Decimal = Field(ge=0, max_digits=14, decimal_places=2)


class EmployeeInput(RegionalInput):
    user_id: int
    name: str = Field(min_length=1, max_length=255)
    job_title: str | None = Field(default=None, max_length=120)
    emergency_contact: str = Field(min_length=1, max_length=2000)
    leave_balance: Decimal = Field(ge=0, le=365, decimal_places=2)


class EmployeeUpdate(Input):
    name: str = Field(min_length=1, max_length=255)
    job_title: str | None = Field(default=None, max_length=120)
    emergency_contact: str = Field(min_length=1, max_length=2000)
    region: Region
    active: bool
    reason: str = Field(min_length=1, max_length=2000)


class CreditLimitInput(Input):
    credit_limit: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    reason: str = Field(min_length=1, max_length=2000)


class LeaveRequestInput(Input):
    starts_on: date
    ends_on: date
    days: Decimal = Field(gt=0, le=365, decimal_places=2)
    reason: str = Field(min_length=1, max_length=2000)

    @model_validator(mode="after")
    def dates(self):
        if self.ends_on < self.starts_on:
            raise ValueError("End date must be on or after start date")
        if self.days > (self.ends_on - self.starts_on).days + 1:
            raise ValueError("Leave days exceed the requested date range")
        return self


class CertificationInput(Input):
    employee_id: int
    title: str = Field(min_length=1, max_length=255)
    expires_on: date


class HrInput(Input):
    employee_id: int
    project_id: int | None = None
    kind: Literal["Leave", "Per Diem"]
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    starts_on: date
    ends_on: date
    reason: str = Field(min_length=1, max_length=2000)

    @model_validator(mode="after")
    def dates(self):
        if self.ends_on < self.starts_on:
            raise ValueError("End date must be on or after start date")
        if self.kind == "Per Diem" and self.project_id is None:
            raise ValueError("Per diem requires a project")
        if self.kind == "Leave" and self.amount > (self.ends_on - self.starts_on).days + 1:
            raise ValueError("Leave days exceed the requested date range")
        return self


class AttendanceInput(Input):
    project_id: int
    technician_id: int
    attended_on: date
    status: Literal["Attended", "Not Attended", "Reassigned"]


class Hazard(Input):
    task: str = Field(min_length=1, max_length=500)
    hazard: str = Field(min_length=1, max_length=500)
    controls: str = Field(min_length=1, max_length=1000)
    pre_risk: Literal["Low", "Medium", "High"]
    post_risk: Literal["Low", "Medium", "High"]


class Ppe(Input):
    boots: Literal[True]
    garments: Literal[True]
    helmet: Literal[True]
    gloves: Literal[True]


class PermitInput(Input):
    project_id: int
    technician_id: int
    valid_from: datetime
    valid_until: datetime
    jra: list[Hazard] = Field(min_length=1, max_length=50)
    jra_signed: Literal[True]
    ppe: Ppe
    photo_id: int


class CompletionInput(Input):
    checklist_passed: Literal[True]
    commissioning_passed: Literal[True]
    stock_reconciled: Literal[True]
    client_signoff: str = Field(min_length=1, max_length=255)
    signoff_document_id: int | None = None


class MilestoneInput(Input):
    project_id: int
    title: str = Field(min_length=1, max_length=255)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    due_on: date | None = None


class InvoiceInput(Input):
    milestone_id: int
    due_on: date
    tax_rate: Decimal | None = Field(default=None, ge=0, le=100, decimal_places=2)


class ReceiptInput(Input):
    invoice_id: int
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    reference: str = Field(min_length=1, max_length=100)
    received_on: date


class CreditInput(Input):
    invoice_id: int
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    reason: str = Field(min_length=1, max_length=2000)


class ExpenseInput(Input):
    project_id: int | None = None
    cost_centre_id: int | None = None
    category: str = Field(min_length=1, max_length=50)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    incurred_on: date | None = None
    description: str = Field(min_length=1, max_length=4000)

    @model_validator(mode="after")
    def one_charge(self):
        if (self.project_id is None) == (self.cost_centre_id is None):
            raise ValueError("Charge the claim to either a project or a departmental cost centre")
        return self


class SparesInput(RegionalInput):
    part_id: int
    location_id: int
    threshold: int = Field(ge=0)
    target: int = Field(gt=0)


class GateInput(Input):
    permit_id: int
    dispatch_id: int | None = None
    stock_request_id: int | None = None
    vehicle: str = Field(min_length=1, max_length=60)
    driver_id: str = Field(min_length=1, max_length=100)
    load_reference: str = Field(min_length=1, max_length=4000)


class BillLine(Input):
    purchase_order_line_id: int
    quantity: int = Field(gt=0)
    unit_cost: Decimal = Field(ge=0, max_digits=12, decimal_places=2)


class BillInput(RegionalInput):
    purchase_order_id: int
    reference: str = Field(min_length=1, max_length=100)
    lines: list[BillLine] = Field(min_length=1, max_length=100)


class BudgetInput(Input):
    """A project budget, or a departmental one with its region and year."""
    project_id: int | None = None
    name: str = Field(min_length=1, max_length=255)
    budget: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    department: str | None = Field(default=None, min_length=1, max_length=100)
    region: Region | None = None
    fiscal_year: int | None = Field(default=None, ge=2020, le=2100)

    @model_validator(mode="after")
    def complete(self):
        if self.project_id is None and not (self.department and self.region and self.fiscal_year):
            raise ValueError("A departmental budget needs a department, region and year")
        if self.project_id is not None and (self.department or self.region):
            raise ValueError("A project budget takes its region from the project")
        return self


class BudgetRevision(Input):
    budget: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    reason: str = Field(min_length=1, max_length=2000)


class IncidentInput(Input):
    project_id: int
    severity: Literal["Low", "Medium", "High"] = "Medium"
    occurred_on: date
    description: str = Field(min_length=1, max_length=4000)
    corrective_action: str = Field(min_length=1, max_length=4000)


class AssetInput(Input):
    project_id: int
    part_id: int
    serial_number: str = Field(min_length=1, max_length=120)
    warranty_until: date
    amc_until: date | None = None
    next_service_on: date


class TicketInput(Input):
    asset_id: int
    priority: Literal["Low", "Normal", "High", "Urgent"] = "Normal"
    description: str = Field(min_length=1, max_length=4000)


class TicketAssignment(Input):
    assigned_to: int
    priority: Literal["Low", "Normal", "High", "Urgent"] | None = None


class ResolutionInput(Input):
    resolution: str = Field(min_length=1, max_length=4000)


class SparesConsumptionInput(Input):
    permit_id: int
    quantity: int = Field(gt=0)


class RequisitionLine(Input):
    part_id: int
    quantity: int = Field(gt=0, le=1000000)


class RequisitionInput(RegionalInput):
    project_id: int | None = None
    title: str = Field(min_length=1, max_length=255)
    lines: list[RequisitionLine] = Field(min_length=1, max_length=100)


class VendorLine(Input):
    part_id: int
    unit_cost: Decimal = Field(ge=0, max_digits=12, decimal_places=2)


class VendorQuoteInput(Input):
    requisition_id: int
    supplier_id: int
    delivery_days: int = Field(ge=0, le=3650)
    notes: str = Field(default="", max_length=4000)
    lines: list[VendorLine] = Field(min_length=1, max_length=100)


class ReasonInput(Input):
    reason: str = Field(min_length=1, max_length=4000)


class SettlementInput(Input):
    payment_reference: str = Field(min_length=1, max_length=100)
    paid_on: date


class SurveyInput(Input):
    lead_id: int
    site_id: int | None = None
    surveyed_on: date
    water_source: str = Field(default="", max_length=120)
    flow_m3h: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    head_m: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    power_supply: str = Field(default="", max_length=120)
    conditions: str = Field(min_length=1, max_length=10000)
    recommendations: str = Field(min_length=1, max_length=10000)


class ChecklistInput(Input):
    project_id: int
    titles: list[str] = Field(min_length=1, max_length=50)


class ChecklistResult(Input):
    status: Literal["Passed", "Failed", "Not Applicable"]
    notes: str = Field(default="", max_length=4000)

    @model_validator(mode="after")
    def explained(self):
        if self.status != "Passed" and not self.notes:
            raise ValueError("Explain why this check failed or does not apply")
        return self


class ScanInput(Input):
    scan_value: str = Field(min_length=1, max_length=255)


class GateExceptionInput(Input):
    category: Literal["Missing item", "Extra item", "Damaged item", "Wrong serial", "Vehicle or driver", "Other"]
    description: str = Field(min_length=1, max_length=4000)


class ApprovalStepInput(Input):
    role: str = Field(min_length=1, max_length=50)
    minimum_amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)


class ApprovalChainInput(Input):
    """An empty list returns the module to the default chain."""
    steps: list[ApprovalStepInput] = Field(max_length=5)


class KeyAccountInput(Input):
    customer_id: int
    display_name: str = Field(min_length=1, max_length=120)


class OrganizationSetup(Input):
    """Creates missing master records only; existing ones are left as they are."""
    stores: bool = True
    key_accounts: bool = True


class ReadInput(Input):
    keys: list[str] = Field(min_length=1, max_length=500)


class BomShortage(Input):
    title: str | None = Field(default=None, max_length=255)


class SupportResetInput(Input):
    new_password: str = Field(min_length=10, max_length=72)
