# HR services, combined director access and Kenyan payroll

The HR & Director role combines the existing HR Officer, HR Manager and Managing Director duties. It opens HR, Executive, CRM and ERP without granting administrator-only user management, region grants or company setup. Existing independent approval checks still apply. The company account's real name, login and password remain in the private roster, outside version control.

## User features

- People and personnel files: employee number, department, employment terms/dates, reporting line, statutory identifiers, next of kin, bank details and confidential notes.
- Employee services: letters, profile corrections, training, benefits, advances, grievances, travel, overtime, other leave and enquiries with withdrawal, HR response and controlled decisions.
- Attendance: employee clock-in/out and audited HR corrections, separate from project rosters.
- Personnel documents: PDF/image uploads stored in the database; HR can restrict employee visibility. Download checks ownership/HR access and records an audit event.
- Notices and policies: publishing, expiry/retirement and employee acknowledgements.
- Lifecycle records: recruitment stages, onboarding, training, appraisals, benefits, assets, disciplinary records and controlled offboarding. Closed disciplinary/exit records require an independent HR manager and a completed clearance checklist. Completed offboarding disables employee and login access.
- Existing annual leave allocations/requests, certifications, per diem and project financial closure remain available.
- Salary structures, statutory calculation, immutable payroll snapshots, independent approval, employee payslips, reconciliation export and evidence of actual salary/statutory payments.

Employee self-service is available at `/<workspace>/my-hr` and `/my-hr` for users of the legacy screens. An active linked employee profile is required for requests/clock-in. Employee queries use ownership and tenant checks. Internal personnel notes, other employees' services and unpublished payslips do not appear. HR responses/downloads use `Cache-Control: no-store`. HR audit events contain field names and status changes, not confidential request/salary contents.

## Kenyan monthly payroll rules

The engine verifies the requested year and supports January and February-December 2026 rule versions. It refuses 2027 rather than carrying forward an unverified NSSF/rate assumption.

- Progressive PAYE bands and eligible monthly personal/insurance relief follow [KRA PAYE guidance](https://www.kra.go.ke/individual/filing-paying/types-of-taxes/paye).
- Pension deduction is capped by actual employee contributions including NSSF, 30% of pensionable earnings and KES 30,000 monthly, per [Income Tax Act section 22A](https://kenyalaw.org/akn/ke/act/1973/16/eng@2026-07-01). Eligible mortgage interest and post-retirement medical deductions have separate limits.
- [NSSF Year 4 notice](https://www.nssf.or.ke/notice-to-employers-year-4-2026-nssf-contribution-rates/notice) sets February 2026 lower/upper pensionable limits of KES 9,000/108,000; employee and employer each contribute 6%, maximum KES 6,480 each. January uses Year 3 limits of 8,000/72,000.
- Salaried SHIF uses 2.75% with a KES 300 minimum under the [Social Health Insurance Regulations](https://kenyalaw.org/akn/ke/act/ln/2024/49).
- Housing levy is calculated separately for each party. The default basis separates regular cash allowances from irregular earnings and non-cash benefits, following [KRA's gross-salary clarification](https://www.kra.go.ke/news-center/public-notices/1979-affordable-housing-levy-ahl). Any basis override requires an evidence note. AHL and SHIF are deductions when computing taxable employment pay under current KRA guidance.
- [NITA](https://www.nita.go.ke/our-services/levy-inspectorate.html) is an employer cost of KES 50 per employee per month where applicable, not an employee deduction.
- A supported disability exemption needs a certificate reference and expiry date; see [KRA's exemption notice](https://www.kra.go.ke/news-center/public-notices/2095-income-tax-exemption-for-persons-with-disability).

Salary values, benefit valuations, relief eligibility, statutory/bank identifiers and opening leave balances are company inputs; none are invented in the source-backed company preview. Monetary calculations use Decimal and cent rounding. Draft payroll can be recalculated; submitted/approved payroll cannot. Salary structures are effective dated and cannot overlap. A monthly run uses the salary effective on the first of the month; partial-month/arrears adjustments need explicit payroll review.

The preparer or a paid employee in a run cannot approve it. Approval publishes employee payslips but does not assert payment. Finance/Director payment records need an actual date/reference. Statutory liability records reconcile PAYE, NSSF, SHIF, AHL and NITA separately; employer NSSF/AHL are included. This release does not initiate a bank transfer, submit a return, promise government-template acceptance, generate an annual P9 return or apply special termination/gratuity tax automatically. Statutory schedule CSVs are reconciliation inputs.

## Setup, migration and guide

`0010_hr_services` creates additive `erp_hr_*` tables through the shared schema upgrader; startup applies the same upgrade. Existing stock and finance tables remain authoritative. Apply to a backed-up database and verify privacy/role checks before cutover. The company preview consumes the approved private roster; role upgrades preserve the account's current password and assignments.

Use the [complete user guide](complete-user-guide.md), [printable PDF](Western_Pumps_Workspace_User_Guide.pdf) or `/user-guide.html` for user steps. Regenerate the HTML/Markdown with `python scripts/build_complete_guide.py` and the PDF with `python scripts/render_complete_guide.py` on the configured local Edge validation environment.

The guide explicitly distinguishes included workflows from future integrations, company policy setup and unverified hosted activation. Ordinary service approvals do not silently change leave balances, post salary advances or pay reimbursements; HR completes the appropriate controlled records separately.

## Release verification

On 15 December 2026, the full backend suite passed 113 tests. Subsequent targeted checks passed the added tenant-isolation case and all six roster tests, including the combined-role upgrade and preservation of passwords. TypeScript, all nine frontend workspace tests and the production-mode build passed. Local Edge browser checks passed HR/Executive navigation, employee request submission, approved payslip download and 390 px layouts without page overflow or JavaScript errors. The complete guide has 22 chapters, 102 sections and a 25-page PDF; all pages were rendered and visually reviewed. These checks prove the local implementation, not hosted database availability, actual salary disbursement, statutory submission or production account provisioning.
