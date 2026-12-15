from datetime import date
from decimal import Decimal
from typing import Literal
from pydantic import Field, model_validator
from app.erp_schemas import Input, RegionalInput, Region


class RegionGrant(Input):
    user_id: int
    regions: list[Region] = Field(max_length=7)


class ContactInput(RegionalInput):
    customer_id: int
    name: str = Field(min_length=1, max_length=255)
    position: str = Field(default="", max_length=255)
    email: str = Field(default="", max_length=255)
    phone: str = Field(default="", max_length=60)


class CrmCustomerInput(RegionalInput):
    name: str = Field(min_length=1, max_length=255)
    contact_name: str = Field(min_length=1, max_length=255)
    email: str = Field(default="", max_length=255)
    phone: str = Field(default="", max_length=60)
    address: str = Field(default="", max_length=4000)


class SiteInput(RegionalInput):
    customer_id: int
    name: str = Field(min_length=1, max_length=255)
    address: str = Field(min_length=1, max_length=4000)
    contact_id: int | None = None


class LeadStage(Input):
    expected_stage: str | None = Field(default=None, max_length=30)
    lost_reason: str = Field(default="", max_length=2000)
    stage: Literal["Lead", "Qualified", "Surveyed", "Lost"]
    survey_notes: str = Field(default="", max_length=10000)


class TermsInput(Input):
    contract_id: int
    scope_text: str = Field(min_length=1, max_length=10000)
    starts_on: date
    ends_on: date
    response_hours: int = Field(ge=1, le=8760)
    site_ids: list[int] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def valid_dates(self):
        if self.ends_on < self.starts_on:
            raise ValueError("Contract end must follow its start")
        return self


class AmendmentInput(Input):
    contract_id: int
    revised_value: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    scope_text: str = Field(min_length=1, max_length=10000)
    ends_on: date
    reason: str = Field(min_length=1, max_length=4000)
    signed_document_id: int


class BomInput(Input):
    contract_id: int
    part_id: int
    quantity: int = Field(gt=0, le=1000000)


class TestInput(Input):
    project_id: int
    name: str = Field(min_length=1, max_length=255)
    unit: str = Field(min_length=1, max_length=60)
    minimum: Decimal = Field(max_digits=14, decimal_places=4)
    maximum: Decimal = Field(max_digits=14, decimal_places=4)

    @model_validator(mode="after")
    def bounds(self):
        if self.maximum < self.minimum:
            raise ValueError("Maximum must be at least the minimum")
        return self


class MeasurementInput(Input):
    measured: Decimal = Field(max_digits=14, decimal_places=4)


class PlanInput(Input):
    asset_id: int
    interval_days: int = Field(ge=1, le=3650)
    response_hours: int = Field(ge=1, le=8760)
    next_due: date


class VisitInput(Input):
    completed_on: date
    notes: str = Field(min_length=1, max_length=4000)


class AllocationInput(Input):
    employee_id: int
    year: int = Field(ge=2020, le=2100)
    days: Decimal = Field(gt=0, le=365, decimal_places=2)
    reason: str = Field(min_length=1, max_length=4000)


class DisbursementInput(Input):
    hr_request_id: int
    reference: str = Field(min_length=1, max_length=100)
    paid_on: date


class VersionInput(Input):
    document_id: int
    previous_document_id: int
    reason: str = Field(min_length=1, max_length=4000)


class CommentInput(Input):
    body: str = Field(min_length=1, max_length=4000)


class AssignmentInput(Input):
    assigned_to: int
    due_on: date
    note: str = Field(min_length=1, max_length=2000)


class PickInput(Input):
    scan_value: str = Field(min_length=1, max_length=255)
