# CRM & ERP expansion

**Enterprise update, 11 December 2026:** The ERPNext/Frappe workspace and PWA additions now extend this baseline. See [enterprise release notes](enterprise-workspace-release.md) and the [user guide](../frontend/public/user-guide.html). The original table below records the initial implementation; the release notes identify the gaps closed in the subsequent update.

Implementation reference: the two MAIN PDFs supplied on 11 December 2026, both dated 2 December 2026. Their business requirements inform this implementation. Commercial fees, signatures, dates, hosting purchases and optional add-ons are not instructions to spend money, contact third parties or deploy.

## Using the addition

Open **CRM & ERP** in navigation, or `/erp`. Existing Inventory, Customers, Jobs, Suppliers and Operations remain available under their existing permissions.

1. In Users, assign departmental roles and the exact ERP region. The seven choices are Mombasa, Northern Kenya, Nairobi Kiambu, Thika Rd, Central South Rift, Western and Eastern. Existing legacy region values are preserved; staff must be explicitly mapped to a supported ERP region before using regional workflows.
2. As an administrator, open **Approval & warehouse settings**. Select the actual existing Kiambu (Juja) location and enter the approved minimum margin, maximum discount and Director approval threshold. These business values are intentionally not guessed.
3. Register actual customers, including TotalEnergies, Galana Energies and Vivo Energy where applicable, in Customers. No fictional active contracts, opening balances or staff profiles are seeded. Finance creates customer credit accounts per region.
4. Create a CRM lead with survey notes, upload survey attachments, and prepare its quotation. The API reads current inventory availability and snapshots the existing `Part.unit_price` as the unit cost. **Finance must confirm that this legacy field contains cost, rather than selling price, before commercial use.** Selling prices are entered separately on quotation lines.
5. A separate Finance user reviews the quotation. High-value quotations then require a separate Managing Director approval. Upload the signed agreement against the approved quotation and use the returned document ID when converting it to a contract.
6. Create a project from the contract. Its linked `job_id` identifies the existing inventory Job for stock requests. A Projects Manager assigns technicians using the site roster; technicians see assigned projects and their own permits/attendance.
7. HR creates the technician's confidential profile and certifications. Upload the attire photo against the project; submit a PTW with that document ID, a signed JRA, all four PPE checks and a validity window. A separate HSSEQ officer approves it. Record today's named attendance before starting the project.
8. Complete field checks, commissioning, stock reconciliation and client sign-off before completing the project. These completion checks are explicit staff attestations; the system does not independently inspect physical equipment or authenticate a client's handwritten signature.
9. Define billing milestones, mark delivered milestones complete, then issue Finance invoices with the applicable tax rate. Record receipts already received and any credit notes. No bank transaction is initiated by these actions.
10. HR/Admin Manager signs a financial completion snapshot after pending costs are decided, all milestones invoiced and inventory costs available. Financial closure blocks subsequent costs and credit notes; payment collection may continue.

## Implemented workflows

| PDF area | Current implementation | Limits / remaining acceptance work |
|---|---|---|
| Executive dashboard | Billed revenue, collections, receivables, active contracts, project states, approval counts and alerts | Full enterprise contract performance charts and stock valuation cards are not on the overview; Finance reports provide the underlying views. |
| CRM & sales | Leads, survey notes/attachments, live cost and availability checks, discounted quote lines and independent approvals | A complete customer 360-degree dossier, contact/site hierarchy and full opportunity stage editing remain outstanding. |
| Contracts | Approved quote conversion, signed agreement attachment, customer/site and value | Contract amendments, SLA terms, multi-site contracts and enforceable BOM reservations are not implemented by this expansion. |
| Regional operations | Server-side tenant and regional query filters; technician assignment filters | One assigned ERP region per regional user; multi-region grants need a separate access table and UI. Legacy inventory endpoints retain their existing access model. |
| Juja & regional spares | Policies against existing location stock, batch consumption, automatic deduplicated replenishment, gated transfers and stock ledger entries | Serialized stock continues through existing barcode workflows; a dedicated scanned serialized replenishment picker is still required. Opening location balances must be reconciled. |
| Procurement | Requisitions, comparable multi-vendor offers, selection into the existing PO engine, sequential approval, Juja receiving and accepted-GRN matching | RFQs are recorded manually; supplier email dispatch remains the existing Operations facility. |
| Finance | Milestone invoices, explicit tax, receipts, tax-apportioned credit notes, expense claims, cost-centre budgets, supplier match/payment authorization and seven reports | Payment authorization records approval, not bank settlement. No statutory general ledger or external accounting synchronization is introduced. |
| HR/Admin | Restricted employee records, opening leave balances, leave decisions, certifications/expiry alerts, budget-limited per diem and financial closure snapshots | No automatic annual leave accrual/calendar policy; approved per diem is an approved allowance, not proof of cash disbursement. No payroll or office clock-in. |
| HSSEQ | Structured JRA, mandatory PPE/photo, independent review, validity checks and incidents | Uploaded images are checked as valid images; identifying the technician and adequacy of attire remain the HSSEQ reviewer's responsibility. Timestamp is server upload time, not verified camera capture time. |
| Projects | Contract-linked work orders, linked inventory Jobs, scheduled/actual/completed times, daily named attendance and three states | Completion uses attestations and a client reference; detailed commissioning measurement templates and cryptographic e-signatures are not included. |
| Yard | Valid PTW/photo checks on creation and release; links to issued project stock or replenishment | Existing delivery scheduling is separate from physical gate release. Legacy non-ERP dispatch paths need site UAT and operating procedures before enforcing company-wide cutover. |
| Service / warranty / AMC | Installed assets, warranty/AMC expiry dates, next-service dates and service ticket resolution | Automatic recurring AMC schedules, SLA escalations and service billing remain outstanding. |
| Approval centre | Finance -> Director quote/PO approval, HR decisions, HSSEQ decisions and Finance expense decisions | Decisions appear in their workspaces; configurable multi-step approval chains and delegation are not implemented. |
| Notifications | In-app overdue starts/invoices, replenishment and certification expiry alerts | Refresh-based ERP alerts; no new paid SMS, WhatsApp or telemetry integration. |
| Documents | Entity-bound PDF/image uploads, image validation, size limits, uploader/time/checksum, retained uploads and authorized downloads | Retained uploads act as version history; no explicit version lineage or malware scanning. Local storage must be backed up. |
| Browser interface | Responsive React workspace, tables, forms, detail drawers, related project records and PDF downloads | Uses the existing application theme and navigation. Full Wingubox visual redesign, embedded document previews and full browser compatibility UAT remain outstanding. |
| BI & exports | Seven Finance reports plus daily Projects, daily HSSEQ and financial completion; JSON/CSV/PDF | Reports cover the new ERP postings and linked project stock movements, not dormant legacy invoice/payment tables or imported opening ledgers. Large-volume export/performance acceptance remains unverified. |
| Administration & audit | New departmental roles, region assignment, settings audit, read-only audit reviewer and restricted regional support resets | Audit is the existing hash chain, not database-enforced immutability. No production backup/restore drill or hosting change was performed. Existing JWT sessions are not revoked by support password resets. |

## Inventory and financial integrity

The addition references existing `parts`, `part_location_stocks`, `stock_transactions`, `customers`, `jobs`, `users`, `purchase_orders` and `goods_receipt_lines`; it does not replace the inventory ledger. ERP tables use the `erp_` prefix. The pre-existing dormant `invoices`/`payments` schema is preserved and not silently imported into ERP financial reports.

Batch regional consumption reduces both existing location and total stock, posts an OUT movement against the linked Job and snapshots unit cost. Juja replenishment conserves total stock and records both transfer sides. One open dispatch per policy is protected by a unique key, with policy-row locks on databases supporting them. Tests use SQLite; concurrent MySQL execution still needs acceptance testing.

Project profitability uses **net billed revenue excluding tax**, less linked stock-cost snapshots, approved site expenses and approved per diem. It does not treat the whole contract value as earned revenue. A missing inventory cost is shown as unavailable and blocks financial closure. Cost snapshots use the current legacy unit cost at movement time, including returns; FIFO layer valuation and historical return-cost reconciliation are not implemented. Existing Job movements without an ERP project are excluded.

The budget report currently compares project budgets with approved expense/per-diem and consumed stock costs. Purchase commitments and supplier-invoice accruals are shown separately in the procurement/payables workspaces; a complete commitment-accounting Budget vs Actual report remains outstanding. Supplier invoice matching checks cumulative accepted GRN quantity and PO unit price, including earlier partial supplier invoices.

Financial amounts are calculated with `Decimal` and two-decimal rounding. Invoice balance is invoice total minus receipts and credit notes. Receipts/credits cannot exceed the outstanding balance, and references/milestone invoices are protected against duplication. Approval and ledger endpoints expose no edit/delete action for posted ERP documents.

## Installation and operations

- New dependencies: Pillow for image validation and tzdata for Nairobi business dates on Windows.
- Install backend requirements using a working Python environment. The existing repository `.venv` was incomplete in this workspace, so validation used the available system Python.
- Existing `AUTO_CREATE_TABLES=true` startup creates the additive tables. With managed migrations, run `alembic upgrade head` from `backend/` after backing up and validating staging. Revision `0005_crm_erp` adds ERP tables without deleting inventory tables; automatic destructive downgrade is deliberately disabled.
- Attachments default to `backend/uploads/erp` or the `ERP_DOCUMENT_DIR` environment path. Keep this private directory persistent and include it in database/attachment backup and restore drills. It is excluded from Git.
- APIs are under `/api/erp`; the existing OpenAPI page documents payloads. UI entry is `/erp`. Audit reviewers use the existing Audit Log page. User Support can reset eligible assigned-region accounts through the ERP User Support tab; HR/Finance/admin accounts require an administrator.
- Production setup, TLS, secret management, live MySQL verification, browser compatibility, representative load tests, nominated-user UAT and backup/restore proof remain release gates. This local implementation does not establish the PDFs' production acceptance or training sign-off.

## Validation

Regression coverage lives in `backend/tests/test_erp_workflows.py`. Run all backend tests with an isolated SQLite database and temporary directory, then run `npx tsc --noEmit` and `npm run build` in `frontend/`. Do not run tests against the company database.

Tests cover approval sequencing, region/tenant/HR isolation, invalid PPE rejection, project execution gates, invoice/receipt/credit reconciliation, financial closure, cumulative supplier matching, PO/GRN integration, replenishment deduplication, batch transfer conservation, cost snapshots and expired-permit gate refusal. See the final task report for actual executed check counts and browser results.

Executed locally on 11 December 2026:

- Full backend suite: **32 passed**, 3 warnings, final run 35.47 seconds. Tests used isolated SQLite and simulated authenticated identities for role checks.
- Additive migration tested twice against an existing SQLite schema; existing customer data preserved. All ERP table definitions compiled for the MySQL dialect. A running MySQL server was not tested.
- `npx tsc --noEmit`: passed. `npm run build`: passed, final build 2 minutes 5 seconds. Existing bundle-size and mixed-import warnings remain.
- Headless Microsoft Edge: opened the ERP workspace, submitted a CRM lead with empty optional survey notes, verified the saved row, and captured/reviewed desktop (1440 x 1000) and tablet (768 x 1024) views. No page JavaScript errors were reported in the successful run.
- Screenshots are local ignored artifacts in `backend/devdata/erp-desktop.png`, `erp-tablet.png`, and `erp-lead-form.png`. Browser checks used a separate preview database and artificial QA records.
- `git diff --check` and Python compilation of the new modules passed. Production deployment and company data were not changed.
