"""Monthly Kenyan employment payroll, with explicit statutory bases and rule dates."""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pydantic import BaseModel, ConfigDict, Field, model_validator

D = Decimal
MONEY = D("0.01")
SOURCES = {
    "paye": "https://www.kra.go.ke/individual/filing-paying/types-of-taxes/paye",
    "pension": "https://kenyalaw.org/akn/ke/act/1973/16/eng@2026-07-01",
    "nssf": "https://www.nssf.or.ke/notice-to-employers-year-4-2026-nssf-contribution-rates/notice",
    "shif": "https://kenyalaw.org/akn/ke/act/ln/2024/49",
    "housing": "https://www.kra.go.ke/news-center/public-notices/1979-affordable-housing-levy-ahl",
    "nita": "https://www.nita.go.ke/our-services/levy-inspectorate.html",
    "disability": "https://www.kra.go.ke/news-center/public-notices/2095-income-tax-exemption-for-persons-with-disability",
}


class PayInput(BaseModel):
    model_config = ConfigDict(validate_default=True, extra="forbid")
    basic_pay: Decimal = Field(gt=0, le=100000000, max_digits=14, decimal_places=2)
    regular_allowances: Decimal = Field(default=0, ge=0, le=100000000, decimal_places=2)
    variable_pay: Decimal = Field(default=0, ge=0, le=100000000, decimal_places=2)
    taxable_benefits: Decimal = Field(default=0, ge=0, le=100000000, decimal_places=2)
    reimbursements: Decimal = Field(default=0, ge=0, le=100000000, decimal_places=2)
    pensionable_pay: Decimal | None = Field(default=None, ge=0, le=100000000, decimal_places=2)
    shif_pay: Decimal | None = Field(default=None, ge=0, le=100000000, decimal_places=2)
    housing_levy_pay: Decimal | None = Field(default=None, ge=0, le=100000000, decimal_places=2)
    registered_pension: Decimal = Field(default=0, ge=0, le=1000000, decimal_places=2)
    mortgage_interest: Decimal = Field(default=0, ge=0, le=1000000, decimal_places=2)
    post_retirement_medical: Decimal = Field(default=0, ge=0, le=1000000, decimal_places=2)
    insurance_relief_premium: Decimal = Field(default=0, ge=0, le=1000000, decimal_places=2)
    other_deductions: Decimal = Field(default=0, ge=0, le=100000000, decimal_places=2)
    tax_resident: bool = True
    claim_personal_relief: bool = True
    disability_exemption: Decimal = Field(default=0, ge=0, le=150000, decimal_places=2)
    exemption_reference: str = Field(default="", max_length=120)
    exemption_until: date | None = None
    nita_applicable: bool = True
    basis_note: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def evidence(self):
        if self.disability_exemption and (not self.exemption_reference.strip() or not self.exemption_until):
            raise ValueError("A disability exemption needs a certificate reference and expiry date")
        if any(x is not None for x in [self.pensionable_pay, self.shif_pay, self.housing_levy_pay]) and not self.basis_note.strip():
            raise ValueError("Explain any statutory-base override")
        return self


def money(value):
    return D(value).quantize(MONEY, rounding=ROUND_HALF_UP)


def rules(period):
    if period.year != 2026:
        raise ValueError("Statutory rules are verified for 2026. Verify and install rules for the requested year before payroll.")
    lower, upper = (D(8000), D(72000)) if period.month == 1 else (D(9000), D(108000))
    return {"version": "KE-2026-01" if period.month == 1 else "KE-2026-02", "valid_until": "2026-12-31",
            "nssf_lower": str(lower), "nssf_upper": str(upper), "nssf_rate": "0.06", "shif_rate": "0.0275",
            "shif_minimum": "300.00", "housing_rate": "0.015", "personal_relief": "2400.00", "nita": "50.00",
            "sources": SOURCES}


def calculate(period: date, payload: PayInput):
    policy = rules(period)
    regular = payload.basic_pay + payload.regular_allowances
    gross = regular + payload.variable_pay
    pensionable = payload.pensionable_pay if payload.pensionable_pay is not None else gross
    shif_base = payload.shif_pay if payload.shif_pay is not None else gross
    housing_base = payload.housing_levy_pay if payload.housing_levy_pay is not None else regular
    lower, upper = D(policy["nssf_lower"]), D(policy["nssf_upper"])
    tier1 = money(min(pensionable, lower) * D("0.06"))
    tier2 = money(max(min(pensionable, upper) - lower, D(0)) * D("0.06"))
    nssf = tier1 + tier2
    shif = money(max(D(300), shif_base * D("0.0275")))
    ahl = money(housing_base * D("0.015"))
    pension = money(min(nssf + payload.registered_pension, pensionable * D("0.30"), D(30000)))
    mortgage = min(payload.mortgage_interest, D(30000))
    medical = min(payload.post_retirement_medical, D(15000))
    exemption = payload.disability_exemption
    if exemption and payload.exemption_until < period:
        raise ValueError("The disability exemption certificate has expired for this payroll period")
    taxable = money(max(D(0), gross + payload.taxable_benefits - pension - shif - ahl - mortgage - medical - exemption))
    remaining, tax = taxable, D(0)
    breakdown = []
    for width, rate in [(D(24000), D("0.10")), (D(8333), D("0.25")), (D(467667), D("0.30")), (D(300000), D("0.325")), (None, D("0.35"))]:
        part = remaining if width is None else min(remaining, width)
        charge = part * rate
        breakdown.append({"taxable": str(money(part)), "rate": str(rate), "tax": str(money(charge))})
        tax += charge
        remaining -= part
    personal = D(2400) if payload.tax_resident and payload.claim_personal_relief else D(0)
    insurance = money(min(D(5000), payload.insurance_relief_premium * D("0.15"))) if payload.tax_resident else D(0)
    paye = money(max(D(0), money(tax) - personal - insurance))
    deductions = money(nssf + shif + ahl + paye + payload.registered_pension + payload.post_retirement_medical + payload.other_deductions)
    net = money(gross + payload.reimbursements - deductions)
    if net < 0:
        raise ValueError("Deductions exceed cash earnings. Resolve the salary structure before payroll.")
    nita = D(50) if payload.nita_applicable else D(0)
    values = {"gross_cash": gross, "taxable_benefits": payload.taxable_benefits, "reimbursements": payload.reimbursements,
              "pensionable_pay": pensionable, "shif_pay": shif_base, "housing_levy_pay": housing_base,
              "nssf_tier1": tier1, "nssf_tier2": tier2, "nssf_employee": nssf, "nssf_employer": nssf,
              "shif": shif, "ahl_employee": ahl, "ahl_employer": ahl, "pension_deductible": pension,
              "mortgage_deductible": mortgage, "medical_deductible": medical, "taxable_pay": taxable, "tax_before_relief": money(tax),
              "personal_relief": personal, "insurance_relief": insurance, "paye": paye,
              "registered_pension": payload.registered_pension, "post_retirement_medical": payload.post_retirement_medical,
              "other_deductions": payload.other_deductions, "total_deductions": deductions, "net_pay": net, "nita_employer": nita,
              "employer_cost": gross + payload.reimbursements + nssf + ahl + nita}
    return {**{key: str(money(value)) for key, value in values.items()}, "bands": breakdown, "rules": policy,
            "inputs": payload.model_dump(mode="json")}
