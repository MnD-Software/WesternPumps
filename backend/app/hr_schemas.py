from datetime import date, datetime
from decimal import Decimal
from typing import Literal
import json
from pydantic import BaseModel, Field, model_validator
from app.hr_payroll import PayInput


class PersonnelInput(BaseModel):
    employee_number: str = Field(default="", max_length=60)
    department: str = Field(default="", max_length=120)
    employment_type: Literal["Permanent", "Fixed term", "Probation", "Casual", "Intern", "Consultant"] = "Permanent"
    joined_on: date | None = None
    contract_until: date | None = None
    probation_until: date | None = None
    reports_to: int | None = None
    national_id: str = Field(default="", max_length=50)
    kra_pin: str = Field(default="", max_length=20, pattern=r"^$|^[A-Za-z][0-9]{9}[A-Za-z]$")
    nssf_number: str = Field(default="", max_length=50)
    sha_number: str = Field(default="", max_length=80)
    bank_name: str = Field(default="", max_length=120)
    bank_account: str = Field(default="", max_length=80)
    phone: str = Field(default="", max_length=50)
    address: str = Field(default="", max_length=1000)
    next_of_kin: str = Field(default="", max_length=1000)
    qualifications: str = Field(default="", max_length=3000)
    internal_notes: str = Field(default="", max_length=4000)

    @model_validator(mode="after")
    def dates(self):
        if self.joined_on and self.contract_until and self.contract_until < self.joined_on:
            raise ValueError("Contract end cannot precede joining")
        return self


SERVICE_CATEGORIES = ["Employment letter", "Profile correction", "Training request", "Medical or benefit request", "Salary advance", "Grievance", "Travel request", "Overtime request", "Other leave", "General enquiry"]


class ServiceInput(BaseModel):
    employee_id: int | None = None
    category: str
    subject: str = Field(min_length=3, max_length=180)
    message: str = Field(min_length=5, max_length=8000)
    starts_on: date | None = None
    ends_on: date | None = None
    amount: Decimal | None = Field(default=None, ge=0, le=10000000, decimal_places=2)

    @model_validator(mode="after")
    def valid(self):
        if self.category not in SERVICE_CATEGORIES:
            raise ValueError("Choose a supported HR service")
        if self.starts_on and self.ends_on and self.ends_on < self.starts_on:
            raise ValueError("End date cannot precede start date")
        return self


class ServiceDecision(BaseModel):
    status: Literal["In Review", "Approved", "Rejected", "Completed", "Cancelled"]
    response: str = Field(min_length=3, max_length=8000)


WORK_KINDS = ["Recruitment", "Onboarding", "Offboarding", "Appraisal", "Training", "Disciplinary", "Benefits", "Employee assets"]


class WorkInput(BaseModel):
    kind: str
    employee_id: int | None = None
    title: str = Field(min_length=3, max_length=180)
    details: dict = Field(default_factory=dict)
    due_on: date | None = None
    assigned_to: int | None = None
    employee_visible: bool = False

    @model_validator(mode="after")
    def valid(self):
        if self.kind not in WORK_KINDS or len(json.dumps(self.details)) > 16000:
            raise ValueError("Invalid HR work category or details too long")
        if self.kind != "Recruitment" and not self.employee_id:
            raise ValueError("Choose the employee this HR record concerns")
        if self.kind == "Recruitment" and not self.details.get("candidate_name"):
            raise ValueError("Enter the candidate name")
        checklist = self.details.get("checklist", [])
        if not isinstance(checklist, list) or len(checklist) > 100 or any(not isinstance(item, dict) or not isinstance(item.get("title"), str) or not item["title"].strip() or not isinstance(item.get("done"), bool) for item in checklist):
            raise ValueError("Checklist tasks need a title and an explicit done checkbox")
        if self.kind == "Appraisal" and self.details.get("rating") not in (None, ""):
            try:
                valid_rating = 0 <= Decimal(str(self.details["rating"])) <= 5
            except Exception:
                valid_rating = False
            if not valid_rating:
                raise ValueError("Appraisal rating must be between zero and five")
        return self


class WorkTransition(BaseModel):
    status: str = Field(max_length=30)
    note: str = Field(min_length=3, max_length=3000)


class AttendanceInput(BaseModel):
    employee_id: int
    work_date: date
    check_in: datetime | None = None
    check_out: datetime | None = None
    status: Literal["Present", "Absent", "Leave", "Holiday", "Remote"] = "Present"
    note: str = Field(min_length=3, max_length=2000)

    @model_validator(mode="after")
    def valid(self):
        if self.check_in and (not self.check_in.tzinfo or self.check_out and not self.check_out.tzinfo):
            raise ValueError("Attendance timestamps must include a timezone")
        if self.check_out and (not self.check_in or self.check_out <= self.check_in):
            raise ValueError("Check-out must follow check-in")
        return self


class NoticeInput(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    body: str = Field(min_length=5, max_length=12000)
    published: bool = False
    expires_on: date | None = None


class SalaryInput(PayInput):
    employee_id: int
    effective_from: date
    effective_until: date | None = None

    @model_validator(mode="after")
    def valid_dates(self):
        if self.effective_until and self.effective_until < self.effective_from:
            raise ValueError("Salary end cannot precede start")
        return self


class PayrollInput(BaseModel):
    period: date
    employee_ids: list[int] = Field(min_length=1, max_length=1000)


class PayrollTransition(BaseModel):
    action: Literal["submit", "approve", "return", "paid"]
    note: str = Field(min_length=3, max_length=3000)
    paid_on: date | None = None
    payment_reference: str = Field(default="", max_length=180)


class RemittanceInput(BaseModel):
    kind: Literal["PAYE", "NSSF", "SHIF", "AHL", "NITA"]
    paid_on: date
    reference: str = Field(min_length=3, max_length=180)
