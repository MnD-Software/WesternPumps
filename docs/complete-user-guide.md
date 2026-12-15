# Western Pumps complete user guide

Edition: 15 December 2026

## Start here

Western Pumps brings commercial work, purchasing, stock, field service, people and finance into separate role-based applications. This guide explains the user-facing features and the order in which work moves between teams.

### Choose the right environment

Use the company address issued by your administrator for real work. The local company preview runs at http://localhost:8023 on its host computer. The separate workflow preview at http://localhost:8024 contains fictional transactions for training. A GitHub update publishes code; it does not prove the hosted database or real accounts are available. Do not enter company transactions into the fictional demonstration.

### First login

1. Open the supplied address and enter your assigned email and initial password.
2. Complete the first-login password change when prompted. Keep your new password private; the shared initial password is not printed in this guide.
3. Open Applications and choose a permitted workspace. Your role determines which applications, pages, reports and actions appear.
4. Check the displayed region and your employee profile before submitting work. Ask an administrator to correct missing access rather than using another person's account.

### Find your way around

Use the application switcher to move between permitted departments. The navigation rail groups related modules. Dashboard cards open the underlying records. Search finds permitted documents; Ctrl+K opens search. Use the region selector to focus a view. Phone navigation opens from the menu button. My settings contains your password and preferences. Help / Guide opens these instructions.

### Take an interactive tour

1. Open a workspace and choose Take a tour in the top bar, or Take a guided tour in your account menu. A first-visit welcome prompt also offers Start guided tour.
2. Use Next and Back to follow your permitted screens and read the daily responsibilities. The tour opens list and personal-service pages; you perform the actual work after the tour.
3. Close the tour whenever needed, or select Finish tour on the final step. The welcome preference is stored for your account, role and workspace in this browser. Replay it at any time from the top bar.
4. Finish or close open forms before starting the tour so your unsaved work is protected. On a phone, use the question-mark tour button. If a feature is unavailable to your account, its tour step is omitted.

### What a saved record means

A saved record has an ID and an audit history. Draft or submitted records are not automatically approved, paid, received or completed. Read the status ribbon and next-action guidance. An operation that reports a conflict or permission error has not completed; refresh and resolve the underlying issue before trying again.

## Roles and module access

Accounts receive defined job duties. Application access and permission to perform an action are separate checks.

### Salome: HR and director duties

Salome uses the HR & Director role. She can open HR & Administration, Executive, CRM and ERP, combining the existing HR Officer, HR Manager and Managing Director permissions. She does not become a system administrator. She cannot manage region grants or users through administrator screens. She cannot approve her own requests, approve a payroll she prepared, or sign payroll that includes her own pay.

### Application access

| Application | Who can open it |
| --- | --- |
| Executive | Administrator, Managing Director, Manager, HR & Director |
| CRM | Administrator, Managing Director, Manager, Contracts Officer, Regional Manager, HR & Director |
| ERP | Administrator, Managing Director, Manager, Finance, Store Manager, Procurement, Projects, HSSEQ, Yard, User Support, Audit Reviewer, HR & Director |
| HR & Administration | Administrator, HR Officer, HR Manager, HR & Director |
| Field Operations | Administrator, Manager, Projects, Lead Technician, Technician |

### Important action boundaries

The sales kanban and sales follow-up creation remain sales duties: Administrator, Manager, Contracts Officer and Regional Manager. Director access does not confer every sales editing action. Procurement tracker access includes Administrator, Director, Finance, Store Manager, Procurement and Projects. HR & Director inherits Director access to that tracker. Employee personnel records remain HR-controlled. Payroll is available to HR, Finance and Director roles, with separate preparation, approval and payment permissions.

### Employee services for staff

My HR services is available inside each application. It shows only your own employee services, attendance, employee-visible documents, development records and approved payslips. Your employee profile must be active for submissions and clock-in. Staff without a profile should ask HR to create one linked to their existing account.

### Regional and record restrictions

Technicians retain their source-assigned regions and station records. ERP field documents are restricted to named project attendance assignments, not every project in the region. A menu link or copied URL does not bypass those rules. If you are assigned a station but cannot open a project, ask Projects to add you to its roster.

## Using workspaces and document controls

The original Western Pumps interface is shared by all modules. ERPNext/Odoo-style patterns connect records while the application's own approval and stock rules remain authoritative.

### Lists, filters and saved views

1. Open a module from the rail. Search by a meaningful record name, customer or reference.
2. Use status and region filters to narrow the list. Clear filters if a known record is missing.
3. Save a useful filter combination with the saved-view control. Reapply it later in the same browser and account.
4. Open a row or card to inspect the record. On a phone, rows may display as cards; swipe within a wide board or table when needed.

### Document workflow ribbon

Open an opportunity, quotation, contract, project, requisition or invoice to see its current step, guidance and related-document buttons. A related count opens only permitted linked records. The ribbon explains progress; it does not bypass approvals or create an accounting entry on its own.

### Create, comment, assign and attach

Use New or Quick create, complete the required fields, and save once. Use comments for a record's working discussion. Assign a follow-up to an eligible colleague and set a due date. Attach supporting files to the correct document and check that the upload succeeded. Signed customer evidence belongs on the quotation/contract path, not in an unrelated attachment.

### Notifications and next actions

The dashboard workbench lists department shortcuts and your open follow-ups. Overdue work is marked. Open a task to inspect its record; mark it done only after completing the action. The bell shows permitted alerts and approvals. Completing a sales follow-up advances or clears the linked next-contact date.

### Independent approvals

Submitters cannot approve their own records. Monetary approvals follow the configured chain and thresholds; later steps require different people. Rejection needs a reason. Do not create a second record simply to avoid a pending approval. Check the Approvals page or the record's next action.

## CRM: customers, opportunities and follow-ups

Contracts staff and regional sales users manage the customer relationship before project execution.

### Set up a customer

1. Open CRM > Customers. Search first to avoid duplicates.
2. Use New customer if authorised. Enter the company name, contact details and region.
3. Add named contacts and customer sites under the same customer. Preserve the client identity where station names are shared.
4. Open the customer page to review related quotations, contracts, projects and balances. Finance controls credit-account limits.

### Work an opportunity

1. Open CRM > Opportunities. The default kanban groups Lead, Qualified, Surveyed, Quoted and Lost.
2. Select New opportunity and enter the customer, region, title, estimated value if known, next contact and notes.
3. Use a card's Move menu or drag it to the permitted next stage. The server validates the current stage; refresh if someone else has changed it.
4. Record the site survey and engineering recommendation. Quoted is set by creating the quotation, rather than manually claiming a quotation exists.
5. If the opportunity is lost, supply a reason. Open follow-ups are cancelled and next-contact information is cleared. Quoted opportunities retain their commercial history.

### Schedule a follow-up

1. Open an opportunity and select Schedule follow-up.
2. Choose an active sales colleague with access to the opportunity's region.
3. Enter the due date and a clear next action, for example 'Confirm site-survey appointment'. Save.
4. The responsible user's dashboard shows the task. Open the record, carry out the action and select Mark done. Duplicate open tasks for the same owner/date are refused.

### Site survey

Record the site, survey date, water source, required flow/head, power supply, conditions and recommendation where relevant. Survey values should come from the actual site visit. Use attachments and comments for supporting evidence. A survey does not reserve or issue stock.

## Quotations, contracts and reservations

The commercial chain connects opportunity, quotation, signed contract and project, preserving approval and customer evidence.

### Prepare and approve a quotation

1. Open the opportunity and select Create quotation. Choose actual inventory items, quantities and selling prices.
2. Review costs, margin, discount, validity and taxes. Missing company setup or cost inputs must be resolved before relying on the quotation.
3. Save and submit through the available action. Finance or the next configured approver reviews the supporting record.
4. If the amount reaches the director threshold, obtain the separate director approval. Each approval step requires a different person.
5. Use the quotation PDF/print action for the customer-facing document. Do not represent a draft or rejected quotation as approved.

### Create a signed contract

1. Open an approved quotation and use Create contract / Continue to contract.
2. Upload the signed customer agreement against the source record, enter the site and save.
3. Record the scope, start/end dates and SLA response hours under Contract scope and SLA.
4. Use linked-document buttons to move back to the quotation or forward to the project.

### Amend a contract

Use a contract amendment to propose changed scope, value or end date. Enter the reason and signed amendment evidence, then follow the approval chain. Do not overwrite the original commercial history to hide a change.

### Reserve spares

Create contract stock reservations against specific parts and quantities. A reservation commits availability; it is not a physical receipt or issue. Review reserved and consumed quantities before dispatch. Stock must move through the authorised stock/dispatch workflow.

## Projects and field delivery

Projects coordinates work. Technicians see assigned work, while safety and completion evidence control progress.

### Create and plan a project

1. Open the signed contract and choose Create project / Continue to project.
2. Enter the title, scheduled start and approved per-diem budget.
3. Add the actual technicians to site attendance/roster and record each person's attendance state.
4. Create the required checklist and commissioning measurements. Confirm the scope, materials and permits before work begins.

### Technician's daily routine

1. Sign in with your own technician account. Open Field Operations and review assigned projects and service work.
2. Open a project to read its scope, site, attendance, safety status and required checks.
3. Complete the safety permit steps and wait for HSSEQ approval before starting controlled work.
4. Record checklist outcomes and commissioning measurements with the actual results; explain failures and resolve them.
5. Submit eligible expenses with supporting details. Use My HR services for personal requests, documents and payslips.

### Checklist and commissioning

Lead/Projects users create required checks and measurements. Record measured values, units, acceptance limits and pass/fail outcomes. Failed or unfinished checks remain visible. Project completion depends on the configured safety and operational gates, not simply pressing a Complete button.

### Complete and close

Projects completes operational work after required evidence passes. Finance reconciles invoices, receipts, costs, supplier bills, claims and per diem. HR uses Financial sign-off to review completed projects and sign financial completion with the permitted independent role. Closed project financials reject further incompatible postings.

## HSSEQ, yard and controlled dispatch

Safety approvals, stores picking and gate release are distinct duties.

### Prepare a permit

1. Open the assigned project and create the technician's permit for the actual work window.
2. Upload the required full-attire photograph, record PPE and complete the job-risk assessment with hazards and controls.
3. Submit for HSSEQ review. An expired, rejected or incomplete permit does not authorise work.
4. HSSEQ checks the evidence and records an independent approval or rejection with a reason.

### Dispatch spares

Use approved dispatch requirements and regional spares policies. Stores picks available stock at Kiambu (Juja); serial-tracked items require the correct serial scan. Review the related permit and clearance requirements. The dispatch, pick list and gate pass retain their links.

### Gate release

1. Open the gate pass or scan its reference using the gate screen.
2. Check current permit/clearance, destination, items, quantities and serial picks.
3. Release only when the system's conditions are satisfied. If the pass is cancelled, already released or blocked, resolve the reason rather than reusing it.
4. Record gate exceptions with evidence and a reason through the exception process. Do not use an exception as a routine approval shortcut.

### Incidents

Record actual incidents against the project with the available safety fields and supporting evidence. Authorised HSSEQ and operational roles review the record. An incident report is separate from an HR grievance and should not contain unrelated private employment information.

## Inventory and the store manager

Items and stock screens own the physical inventory ledger. Procurement and material requests create demand; they do not manufacture on-hand quantity.

### Company stock sources

The supplied inventory quantities represent Kiambu (Juja) only. Regional spares are separate locations. Source descriptions and units are retained; generated system SKUs identify rows where source item codes were absent. Blank source balances or minimums remain unconfirmed until reviewed. Item costs and regional balances must be supplied from real company records.

### Store manager's daily routine

1. Open ERP and inspect stock planning, pending requests and incoming receipts.
2. Search Items and stock by description or SKU. Verify the correct unit, tracking method, location, on-hand and reserved quantities.
3. Receive approved purchase-order quantities against the actual delivery. Record serials where required.
4. Approve/process permitted stock requests, pick the actual parts and record issues through the appropriate stock or dispatch action.
5. Review returns, transfers, counts and exceptions. Use the stock transaction history to explain balances instead of directly changing a total.

### Counts, adjustments, transfers and returns

Use the existing Operations screens for a stock count or controlled transfer. Identify source/destination locations and exact quantities. A counted discrepancy needs a reason and the authorised adjustment path. Returned goods should be inspected and recorded under returns/RMA as appropriate before reuse. Do not add the same receipt or return twice.

### Replenishment planning

Open ERP > Replenishment planning. Review physical stock, reservations, dispatch commitments, approved incoming quantities and projected stock. Draft orders do not count as incoming. Suggested quantities use confirmed minimums; unknown balances are flagged for review. Create the appropriate replenishment requirement and follow buying or regional-transfer controls.

### Source data readiness

Company data readiness identifies missing warehouse/key-account setup, unconfirmed quantities/minimums, item costs and provisional logins. Resolve a gap using supporting company evidence. Uploading a workbook is not approval to invent values, deactivate unrelated records or change a different region's balance.

## Procurement: request to supplier invoice

The connected procurement tracker makes each material request's buying, receiving and billing progress visible.

### Buying sequence

1. Create a purchase requisition with the item lines, required quantities, reason and region/project where applicable.
2. Record supplier quotations and compare offers using the comparison screen. Evaluate the actual supplier terms and amounts.
3. Create the linked purchase order and obtain the required approvals. Draft or rejected orders are not authorised incoming stock.
4. Receive actual quantities through Goods receipt. Partial deliveries remain outstanding; the tracker should not show them as fully received.
5. Match the supplier invoice to the ordered and received quantities. Record genuine invoice references and amounts. Finance handles permitted payment/reconciliation actions.

### Use the tracker

Open ERP > Procurement tracker. Each chain shows the request, offer count, linked PO status, receiving references and role-permitted supplier invoice information. Read Next action to identify what is outstanding. Open the relevant stage to act. Users without buying or invoice rights receive limited links and summaries.

### Three-way match

Reconcile the purchase order, receipt and supplier invoice. An invoiced quantity cannot be used as evidence that goods arrived. A receipt cannot be used as evidence that the supplier has been paid. Partial quantities and differences must remain visible until resolved.

### Segregation of duties

A Store Manager, Procurement Officer, Finance colleague and Director may each have different actions. Approval chains and monetary thresholds still apply. Use an independent approver for the records you prepared.

## Finance, billing and reconciliation

Finance records customer and supplier obligations, payments and project costs, with reports showing their combined effect.

### Customer billing

1. Create project milestones and mark the underlying work complete when justified.
2. Raise the invoice from an eligible milestone/project and confirm customer, tax, amount and due date.
3. Use the invoice print/PDF action to prepare the customer document.
4. Record an actual customer receipt with date, reference and amount against the correct invoice. Partial receipts leave a balance.
5. Use a credit note for an authorised reduction, preserving the original invoice. Review the remaining balance and aging.

### Expenses and cost centres

Submit expenses against the correct project or cost centre, with an amount, category, date and reason/evidence. The creator does not approve their own claim. Budget revisions require the authorised role and a recorded reason. Do not put salary payroll into a project expense merely to bypass payroll controls.

### Per diem

HR records the employee's approved travel/per-diem request for a project. Approval respects the project allowance budget. Finance records a genuine disbursement separately. An approved request is not a payment; a payment reference should identify actual evidence.

### Financial completion

Review customer billing and receipts, supplier invoices, approved expenses, per-diem requests/disbursements and project costs before closure. Resolve outstanding balances or explain them using the permitted closure process. HR financial sign-off and executive oversight remain separate from physical project completion.

### Available reports

The report selector offers only your permitted reports. Depending on role these include regional/key-account revenue, client and project profitability, contract utilization, receivables aging, cost-centre budget versus actual, supplier payables and matching, billing ledger, expense register, stock valuation, daily projects, daily HSSEQ, technician utilization, financial completion and approval decisions. Select dates/region, inspect totals and export CSV/PDF where offered. Reports depend on entered data and should be reconciled before external use.

## HR administration: people and personnel files

HR uses actual company accounts and employee records. The company roster contains the 15 supplied technicians, Salome and the director; their private identities and passwords stay outside GitHub.

### Create an employee profile

1. Open HR > Employees, select New employee and link the existing user account. Do not create a second account for a person already in the roster.
2. Enter the person's real name, region, job title and emergency contact. Enter only a confirmed opening leave balance; do not invent entitlements.
3. Save and confirm the profile is active. An account and employee profile are related but separate records.
4. Open People & employment > Personnel file to complete department, employee number, employment type, joining/contract/probation dates and manager.

### Complete private identifiers

Enter the verified national ID/passport, KRA PIN, NSSF and SHA identifiers, bank details, phone/address and next of kin in the personnel file. Payroll submission checks statutory identifiers. Avoid entering test IDs for real employees. Internal HR notes are excluded from the employee's own view.

### Manage personnel documents

1. Open the employee's Personnel file > Documents.
2. Choose a PDF, PNG or JPEG up to 5 MB and enter a useful title, such as 'Signed employment contract'.
3. Choose whether it is visible to the employee. Upload and confirm it appears in the list.
4. Download files only through the permitted document link. Employee-visible files appear in that person's My HR services; another employee cannot fetch them by changing an ID.

### Read the HR overview

People & employment shows active employee count, pending HR services, open lifecycle workflows and contracts ending within 30 days. Each row highlights whether statutory identifiers are complete. Use these gaps as a work queue before payroll or contract renewal.

## Employee self-service: getting HR help

All users with an active employee profile can benefit from HR services without accessing other employees' personnel files.

### Open your personal HR workspace

1. Choose My HR services from your application's navigation.
2. Check your name, job title, department, employee number, region and annual leave balance.
3. Use the tabs for My requests, Annual leave & certificates, Attendance, Payslips, My documents, My development and Policies & notices.
4. If information is wrong, submit a Profile correction service. Employees do not silently replace payroll or statutory identifiers.

### Submit a service request

1. Select Request an HR service.
2. Choose Employment letter, Profile correction, Training request, Medical or benefit request, Salary advance, Grievance, Travel request, Overtime request, Other leave or General enquiry.
3. Give a clear subject and details. Add relevant dates and amount where applicable, then Send to HR.
4. Track Submitted, In Review, Approved/Rejected and Completed in My requests. Read HR's response. Withdraw a Submitted or In Review request if no longer needed.

### What approval means

Service requests coordinate HR work. An approved salary-advance, overtime, benefit or other-leave enquiry does not automatically pay money, change a salary, debit annual leave or submit a government filing. HR completes the appropriate payroll/leave/benefit record and evidence separately. Use the dedicated annual leave form for annual leave balance management.

### Documents, development and policies

Upload your own supporting PDF/image in My documents. Download documents HR has marked employee-visible. My development shows lifecycle records explicitly shared with you. Open Policies & notices, read the full text and select I have read this notice. The acknowledgement records your account and notice; it is not a signature on a different policy version.

## Leave, attendance and the HR service desk

HR reviews employee requests and keeps leave and time records distinct from site safety and project attendance.

### Employee annual leave

1. Open My HR services > Annual leave & certificates and select Request leave.
2. Enter from/to dates, working days and a reason. The form suggests Monday-to-Friday days; HR must confirm public holidays and the applicable work schedule.
3. Send the request and track the approval status. The annual leave balance changes when an eligible independent HR manager approves it.
4. If rejected, read the reason and contact HR or submit a corrected request. Do not assume a pending request authorises absence.

### HR leave administration

Use Leave allocations to enter approved entitlement adjustments with a reason. Review HR requests and decide with an independent HR Manager/HR & Director account. The system checks balance and overlaps on approved annual leave. Other statutory leave categories can be requested through Other leave and documented in the service workflow; their exact policy/eligibility must be confirmed by HR rather than assumed from annual leave.

### Clock in and out

Open My HR services > Attendance. Select Clock in when starting your workday and Clock out when finishing. One record is kept per employee/day. Duplicate clock-ins and closing a nonexistent shift are refused. This attendance log is separate from named site attendance and does not grant a safety permit.

### Correct attendance

HR opens Staff attendance, chooses the month and reviews entries. Select Record / correct attendance, choose the employee/date, enter timezone-aware local check-in/out times, status and a correction reason. Future attendance and check-out before check-in are refused. The correction is audited.

### Respond at the service desk

1. Open HR > HR service desk and Open request.
2. Read employee, category, dates, amount and the full message. Move to In Review when investigation is needed.
3. An HR Manager or HR & Director records Approved or Rejected with a response. The requester cannot decide their own case.
4. After completing the actual action, move an approved request to Completed and explain what was supplied. Upload a letter or other employee-visible evidence where needed.

## HR lifecycle: recruitment to exit

HR lifecycle records track work, ownership, evidence and status. Shared employee records are visible only when HR explicitly enables sharing.

### Create a lifecycle record

1. Open HR > HR lifecycle and choose the category tab.
2. Select New record, enter a clear title, employee where required, due/exit date and category-specific details.
3. Assign an active HR owner. Use a completion checklist where appropriate. Enable Share this record with the employee only when the contents are suitable for that employee.
4. Save, then use Progress to advance through the workflow. Edit details and evidence before closing a record; closed records cannot be rewritten.

### Recruitment

Capture candidate name, contact information, vacancy, interview date and assessment. Progress follows Draft > Open > Shortlisted > Interview > Offered > Hired, with rejection/cancellation paths. Marking Hired records the recruitment outcome; an administrator and HR still create/activate the actual user and employee profile. Do not assign candidate access to a staff account.

### Onboarding

Record induction, required access/equipment, HR owner and checklist. Work moves Draft > Open > In Progress > Completed. Link the actual employee. Confirm safety training/certifications through their separate records rather than treating a checked onboarding box as a valid permit.

### Appraisals and training

An appraisal stores the review period, goals, outcomes, rating and development feedback. Training records capture course, provider, cost and outcome. Share a record with the employee when appropriate. Certificates with expiry dates belong in Certifications so expiry reporting continues to work.

### Benefits and employee assets

Benefits records capture the cover/provider/reference, validity and contribution. Employee assets record the asset code/serial, issue/return condition and return date. These are HR registers; issuing inventory still uses the inventory ledger, and an HR benefit contribution does not automatically become a payroll deduction.

### Disciplinary records

Capture the incident date, issue, employee response, outcome and required checklist. Use HR confidentiality settings carefully. Completion requires a different eligible HR manager and a completed checklist. The workflow records evidence and actions; it does not replace company procedure or an employee's legal rights.

### Offboarding and clearance

Enter the employee, actual exit date, reason, handover/final-pay review and clearance checklist. Progress to In Progress as clearance occurs. On or after the exit date, an independent HR manager completes it only when all checklist tasks are done. Completion deactivates both the employee profile and linked login. An administrator must offboard an administrator. Previously approved payroll and audit history remain preserved.

## Kenyan payroll: company preparation

Payroll calculates monthly employee and employer obligations from confirmed inputs. It does not make bank transfers or submit statutory returns automatically.

### Before the first run

1. Complete each active employee's personnel file, including KRA PIN, NSSF and SHA identifiers.
2. Confirm basic pay, regular allowances, irregular pay, taxable benefit valuations, authorised deductions and any relief eligibility with the company payroll owner.
3. Assign salaries under Kenyan payroll > Assign salary structure. Choose the employee and effective dates. Overlapping assignments are refused.
4. Arrange an independent approver who did not prepare the run and is not included as a paid employee in that run.

### Salary inputs

Basic pay and regular cash allowances form regular earnings. Variable pay records bonuses/irregular cash amounts. Taxable non-cash benefits are entered at their confirmed taxable valuation. Non-taxable reimbursements are separate. Enter additional registered pension deductions, eligible mortgage interest, post-retirement medical deductions and other authorised cash deductions. Eligible insurance premiums provide relief; enter an actual payroll cash deduction separately if the premium is withheld from salary.

### Statutory bases and exceptions

By default NSSF pensionable earnings and SHIF earnings use gross cash pay; housing levy uses basic plus regular cash allowances. Pensionable/SHIF/housing bases can be overridden only with an evidence note. Confirm any special benefit treatment, casual/non-resident arrangement, contracted-out pension or exemption before payroll. Disability exemption requires a certificate reference and expiry date; no exemption is silently assumed.

### Rule coverage

The implemented rule versions cover January 2026 and February-December 2026. A different year is refused until the rules are verified and updated. The rules screen links to official sources. Standard monthly calculations include progressive PAYE, NSSF employee/employer tiers, SHIF, housing levy employee/employer, employer NITA and supported deductions/reliefs. Company-specific benefits, tax adjustments, termination gratuity and annual reconciliation require confirmed inputs and payroll review; the system does not infer them from a generic salary.

## Kenyan payroll: calculate, approve and pay

A payroll run preserves its input and calculation snapshot so later salary changes do not rewrite an approved payslip.

### Calculate a draft

1. Open Kenyan payroll and select Calculate monthly payroll.
2. Choose the payroll month's first day and the employees to include. Each employee must have an active salary structure effective at that month start.
3. Calculate the draft. Open the run and inspect gross earnings, statutory bases, deductions, PAYE, net pay and employer cost.
4. Resolve missing identifiers in Personnel files, then recalculate the draft. Recalculation replaces draft lines; it cannot rewrite submitted or approved payroll.

### Independent approval

1. When the draft is correct, select Submit for approval and add a review note.
2. A permitted independent Finance, HR Manager, Director or Administrator opens the pending run and checks the schedule.
3. Select Approve payroll or Return to draft with a reason. The preparer cannot approve; an employee receiving pay in the run cannot approve it either.
4. Approved payslips become available to the corresponding employee. Approval is not evidence that salary or statutory contributions have been paid.

### Record salary payment

An authorised Finance/Director role pays through the actual banking process outside this application. After payment, choose Record salary payment, enter the real date and bank/payment reference, and confirm. The run changes Approved > Paid. Do not record a planned future payment as completed.

### Statutory schedule and remittances

Download Payroll & statutory schedule for reconciliation and filing preparation. It includes employee identifiers and payroll liabilities, so store it securely. Use the relevant official portals and required templates to file/remit. The CSV is an internal schedule, not a promise of direct acceptance by iTax, NSSF or SHA. Record each actual PAYE, NSSF, SHIF, AHL or NITA remittance with payment date/reference. NSSF and AHL totals include both parties; NITA is employer-only. Duplicate liability records for a run are refused.

### Employee payslips

Employees open My HR services > Payslips and download their approved PDF. A draft/pending run is not published to them. The payslip shows gross cash, taxable benefits, taxable pay, PAYE, employee deductions, reimbursements, net pay and employer contributions. Another employee cannot access it by guessing the document ID.

### Salary changes

In Salary structures, end an assignment using its last effective date, then assign the replacement without an overlapping period. Approved payroll snapshots remain unchanged. A midmonth pay change or one-off adjustment must be reviewed explicitly; monthly runs select the structure effective at the first of the month and do not silently prorate partial employment.

## Payroll rates and a worked example

Amounts below illustrate the verified 2026 calculation engine. They are training examples, not seeded employee salaries.

### 2026 monthly rules

| Item | Calculation / limit |
| --- | --- |
| PAYE | 10% first KES 24,000; 25% next 8,333; 30% next 467,667; 32.5% next 300,000; 35% above 800,000 |
| Personal relief | KES 2,400 monthly for an eligible resident claiming it here |
| NSSF, Jan 2026 | 6% each party; lower earnings 8,000 and upper earnings 72,000 |
| NSSF, Feb-Dec 2026 | 6% each party; lower earnings 9,000 and upper earnings 108,000; maximum KES 6,480 each |
| SHIF | 2.75% of qualifying salary, minimum KES 300; employee contribution |
| Affordable Housing Levy | 1.5% of qualifying earnings each for employee and employer |
| NITA | KES 50 per employee/month, employer only where applicable |
| Registered pension deduction | Actual employee contribution including NSSF, capped at 30% of pensionable income and KES 30,000 monthly |
| Mortgage interest / post-retirement medical | Eligible amounts capped at KES 30,000 / KES 15,000 monthly |
| Insurance relief | 15% of eligible premiums, maximum KES 5,000 monthly for eligible residents |

### KES 30,000 monthly example

For a resident with basic pay KES 30,000, no additional allowances/benefits/deductions and personal relief: employee NSSF is 1,800; SHIF 825; AHL 450; taxable pay 26,925; PAYE 731.25; net pay 26,193.75. The employer additionally bears NSSF 1,800, AHL 450 and applicable NITA 50, giving total employer cost 32,300. This illustrates cent rounding in the application; reconcile the payroll schedule with the accepted statutory filing values before submission.

### Sources and verification

Rules were researched against KRA PAYE guidance and the Income Tax Act, NSSF's Year 4 notice, Social Health Insurance Regulations and NITA levy guidance. The app's rules page links these sources. Rates and special-case rules may change; administrators must update the implemented rule version before using it beyond its verified period. Remittance due-date monitoring and automatic government submission are not supplied by this workflow.

## Installed app, phones and connectivity

Western Pumps is a responsive progressive web application. Installation and business-data access depend on the browser, network and configured company address.

### Install on Android or desktop

Open the company's HTTPS address in a supported browser and sign in. Use the application's Install option or the browser's Install app / Add to home screen command when offered. On Windows, Chrome or Edge may show an installation icon in the address bar. Use the installed shortcut to reopen the same company application.

### Install on iPhone or iPad

Open the company's HTTPS address in Safari, choose Share > Add to Home Screen and confirm. Browser and operating-system capabilities vary. A local localhost address on the office computer is not a public phone-access link; deployment and network configuration are required for access from another device.

### Work on a small screen

Use the menu button for navigation, the application switcher for departments and card actions for records. Scroll inside a kanban board or wide table to reach additional columns. Keep the status and success/error message visible before moving on. File uploads and PDF downloads use the device's browser controls.

### Connectivity and privacy

The installed app needs a working API/database for authenticated business actions. Public application shell assets may be cached; this does not mean all ERP or HR functions work offline. HR responses and downloads use no-store controls. Do not assume a form submitted while disconnected reached the server. Reconnect, check the actual record, and avoid duplicate submissions.

## Administrator setup and support

Administrators configure company access and source data; operational approval remains a separate responsibility.

### Company setup

Choose the Kiambu (Juja) warehouse, set company/quotation details, taxes, margin/discount limits and director thresholds from approved company policy. Use Organization setup for the intended stores and key accounts. Generated setup names do not create real stock, costs, contracts or financial balances.

### User and roster management

Use the existing user account for each supplied person. Set the appropriate role, active state and region. The private approved roster can be loaded when the company preview starts; active passwords are preserved. A zoning reimport matches activated users rather than creating a second provisional account. Do not publish the private roster or initial password to GitHub.

### Approval rules and access

Configure monetary approval chains from permitted roles and increasing thresholds. Review Permission matrix to see role/application/module/report access. Region access grants are administrator-only. A combined HR/director account does not automatically receive user administration, database credentials or every stock action.

### Helpdesk, audit and health

User Support can assist eligible accounts within its support scope. The Audit log records actions; sensitive HR contents and payroll amounts are excluded from shared event details. System health exposes database/attachment/backup readiness to permitted administrators/auditors. A healthy application page is not proof that a backup can be restored; use the approved operations process.

### Common problems

| Problem | What to do |
| --- | --- |
| Incorrect password / inactive user | Use your assigned email. Complete the first-login flow; ask an administrator to verify activation/reset rather than sharing an account. |
| Application or button missing | Check role, current workspace, record status and region. A permission rule may intentionally hide it. |
| Employee profile missing | HR must create/activate a profile linked to your existing account. |
| Cannot approve | Check the required role, creator/beneficiary restrictions, earlier approval steps and thresholds. |
| Payroll cannot submit | Complete actual statutory IDs, effective salaries and supported rule period; recalculate the draft. |
| Stock request or dispatch blocked | Check confirmed stock/location, reservations, serial availability, permit/clearance and approvals. |
| Record changed / conflict | Refresh, read the latest state and submit only the still-required action. |
| Hosted system unavailable | Ask the administrator to restore API/database connectivity. Local preview accounts do not automatically exist online. |

## Role checklists and go-live preparation

Use these routines for training and acceptance. Begin with non-production data before entering real company transactions.

### Salome's daily checklist

1. Open HR to review employee gaps, service requests, leave decisions, certifications and expiring contracts.
2. Respond to staff and complete approved lifecycle tasks, with independent review where required.
3. Open Executive to review revenue, projects and pending director decisions; open ERP/CRM for the permitted supporting documents.
4. Prepare payroll only after salaries and identifiers are confirmed, then send it to an independent eligible approver.
5. Review employee requests and payslip access without exposing one employee's confidential data to another.

### Director's daily checklist

Review Executive dashboard and approval inbox. Inspect the underlying quotation, amendment, requisition or expense before a director decision. Review contracts, operational progress, profitability and outstanding balances. Use permitted ERP payroll oversight and payment records; HR personnel access requires a separately assigned HR duty.

### Technician's daily checklist

Review assigned projects/jobs and stations, record attendance, satisfy safety requirements, complete actual checks/measurements and service records, account for issued stock, submit supported claims and use personal HR services. Escalate missing assignments to Projects and personal employment matters to HR.

### Store and procurement checklist

Reconcile physical stock with location/serial records; inspect replenishment and requests; follow material request > offers > approved PO > actual receipt > matched invoice. Keep dispatch/gate evidence linked. Distinguish reserved, ordered, received, issued and returned quantities.

### Company inputs still required

Supply real salary structures, employment dates, leave balances, statutory/bank identifiers, approved deduction/benefit rules, company holiday/work schedules, actual costs/minimums and remaining staff accounts. Configure hosted database/deployment and verify imports, backups, permissions and native-device installation. No invented salary, certificate, signed contract or paid transaction should fill a missing company input.

### Feature boundaries

The HR release provides a practical management and employee-service foundation with Kenyan monthly payroll calculations. Advanced recruitment automation, biometric attendance/device integration, automated annual tax/P9 filing, government submissions, bank/M-Pesa salary disbursement, automatic leave accrual/public-holiday calendars and special termination-tax scenarios require additional configuration or integration. ERPNext/Odoo patterns are independently implemented in Western Pumps; their upstream runtimes are not installed.

## Jobs, stock requests and deliveries

The original operational screens remain available to their permitted roles alongside the departmental workspaces.

### Create and assign a job

1. Open Jobs and search existing work before creating another record.
2. Enter the customer, site, description, priority and schedule in the job form. Choose an eligible technician when your role permits assignment.
3. The technician opens assigned work, follows the available status actions and records the actual service outcome. Lead-technician assignment rules still apply.
4. Link materials and requests to the actual work. A job record does not bypass project permit, stock or financial controls.

### Request and account for spares

1. Open Stock requests, choose the actual job or permitted request context and add the correct items and quantities.
2. Submit and track the request status. An authorised independent approver reviews it; stores fulfils only the permitted quantities.
3. Where serial scans are required, scan the actual issued unit and check the location. Do not type an unrelated serial to finish a request.
4. Record actual usage and return unused items through the issued-items/return workflow available to your role. Use supporting notes or GPS/scan evidence when requested.

### Deliveries and transport users

Drivers/riders use Deliveries to view assigned delivery work. Open the delivery, confirm the destination and linked request, and use the permitted dispatch/delivery confirmation action with actual evidence. Another technician's material request is not a transport user's approval authority. Contact stores if the quantities or recipient differ from the record. Personal HR services can also be opened at /my-hr.

### Zones, labels and verification

Technicians use My zones for station assignments from the supplied zoning workbook. Client codes distinguish TotalEnergies and Vivo Energy sites where names repeat. Inventory users can print labels or open product/serial verification where offered. Check the identifier against the physical unit; a readable label alone does not prove ownership, available stock or safety clearance.

## Additional tools and feature catalogue

Some specialist pages are retained from the original system. Their presence depends on assigned roles and configured services; use their visible controls and read-only outputs within those limits.

### Installed assets and maintenance

1. After installation, record the actual installed asset, serial, customer project and warranty dates.
2. Create a service plan with the agreed maintenance schedule and response hours. Record each service visit and actual outcome.
3. Create a service ticket for a reported fault, select priority and inspect its SLA due time.
4. Authorised Projects users assign an eligible technician. Resolve the ticket with the work performed and supporting outcome rather than merely changing a label.

### Inventory Science

Permitted users can inspect Pick Waves, Returns (RMA), Cost Layers and Forecasts. Open the relevant tab and Refresh to load current records. These screens expose recorded warehouse grouping, returns/cost history or forecast outputs; they do not guarantee that forecasting is configured or that a displayed plan has changed physical stock. Use approved operational actions for movement.

### Operational and specialist reports

The original Reports, Reports V2, Store Manager Reports, Lead Technician Reports and Technician Reports remain role-gated. Choose their available date/technician/location filters and exports, then reconcile the data source. Operational dashboards show fill rate, stockout rate, estimated inventory turns and replenishment exceptions where supplied. These indicators depend on recorded activity and are not guaranteed predictions.

### Workflow Rules and Platform

Authorised administrators can inspect Workflow Rules, evaluate a proposed entity/event/current-state transition and save approved configuration. This JSON configuration is an administrator tool; ordinary staff should follow the job/request buttons. Platform shows configured integration delivery/outbox and security/compliance status. A configured flag is not proof that an external message was delivered or that a legal compliance review passed.

### Assistant and command console

Where enabled, use Assistant to ask a specific question and inspect the returned sources and suggested actions. Check quantities and decisions against the underlying record before acting. Remote assistant access depends on company configuration; the isolated preview disables remote assistance. Command-console actions remain subject to server permissions. An answer or suggestion is not a stock posting, approval or payment.

### Feature-to-workspace lookup

| Need | Where to go |
| --- | --- |
| Opportunity and quotation follow-up | CRM > Opportunities, surveys, quotations, contacts and sites |
| Signed scope, SLA and stock commitment | CRM > Contracts, contract terms, amendments and stock reservations |
| Execution, safety and service | Field / ERP > Projects, attendance, permits, checks, commissioning, assets and service |
| Buying and inventory | ERP > Procurement tracker, requisitions, offers, purchase orders, inventory and operations |
| Billing and financial oversight | ERP / Executive > Milestones, invoices, receipts, credits, expenses, cost centres and reports |
| People and employee support | HR > People, personnel files, service desk, leave, attendance, lifecycle and notices |
| Salary and statutory calculations | HR / permitted ERP or Executive > Kenyan payroll |
| Personal HR services | My HR services in your workspace, or /my-hr for legacy users |
| Access and operational support | Applications, My settings, Users, Region access, Permission matrix, Helpdesk, Audit and System health where permitted |
