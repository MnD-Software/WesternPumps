# Company data alignment and operational planning

This release keeps the original Western Pumps theme and separate CRM, ERP, HR, Field and Executive applications. Company reference structure comes from the supplied requirements: one Kiambu (Juja) major warehouse, seven regional spares locations, and TotalEnergies, Galana Energies and Vivo Energy key accounts.

## Private source-backed review

The inventory workbook defines item descriptions, units, opening Juja quantities and minimums. The owner confirmed that the quantities represent Juja only. The zoning workbook defines technicians, client codes and station assignments. The owner confirmed TEMK maps to TotalEnergies and VEK to Vivo Energy. Client codes and original region labels remain on the assignments.

No workbook, private database, employee list, real login or exact stock balance is included in this repository. The reusable importer and private-preview launcher read the owner's files locally. Use:

```powershell
python scripts/preview_workspace.py --build --port 8023 --inventory "PATH_TO_INVENTORY.xlsx" --technicians "PATH_TO_ZONING.xlsx"
```

The launcher writes its private source hashes and reconciliation under ignored `backend/devdata/company-review`. A changed source requires a fresh folder so an earlier review is preserved. The company review imports no fictional contracts, prices, signed agreements, invoices, receipts, leave allocations or safety certificates. The separate workflow preview remains available for demonstrating those transactions.

The zoning file's Eastern heading count differs from its listed rows: all rows are preserved. Northern Kenya remains a configured region without invented assignments. Station names shared by different clients stay distinct.

## Opening balances and user access

Blank balances and minimums are flagged as unconfirmed; they are not silently interpreted as actual zero or invented thresholds. Source-row references are retained. Numeric units are quarantined. Fractional quantities are refused rather than rounded because the current stock ledger uses whole-number quantities. Costs remain blank until supplied. Reconciliation preserves regional stock and refuses a total below existing reservations.

Technician names produce provisional identifiers under `pending.example.com`. These accounts are inactive with unique random passwords. An administrator must enter the approved login, set access and issue a reset/temporary password before activation. Existing technician passwords, role and active state are preserved on reimport. The workbook is an assignment source, not an instruction to invent working email addresses or shared passwords.

An owner-approved private login roster can now complete this provisioning during company seeding. See [module access and company-user seeding](module-access.md). The roster supplies display names and roles; it activates imported technician identities without replacing their IDs or station assignments. Existing active passwords survive subsequent runs. The matching HR/director and technician review accounts are disabled when their real company identities are present.

## ERPNext and Odoo patterns

- **Replenishment planning:** physical stock, reservations, pending dispatch commitments and approved outstanding purchase orders appear together. Draft orders do not count as incoming stock. Suggested purchases follow existing requisition approvals. Regional stock remains a Juja transfer with HSSEQ and gate clearance.
- **Saved list views:** users can retain search, status and region combinations for each module. Views are isolated by account, application and module in the current browser; they store filters, not business records or credentials.
- **Company data readiness:** warehouse, key-account, cost, quantity, minimum and login gaps are visible before cutover.
- Existing document references, linked record workspaces, independent approvals, activity/comments, attachments and role-specific dashboards remain in place.

These are independent implementations informed by [ERPNext Material Requests](https://docs.frappe.io/erpnext/material-request) and [Odoo reordering rules](https://www.odoo.com/documentation/18.0/applications/inventory_and_mrp/inventory/product_management/product_replenishment/reordering_rules.html). No ERPNext/Odoo source was copied for these additions.

## Schema and rollout

Alembic revision `0008_inventory_quality` adds source-quality fields to inventory. Startup `ensure_schema` applies the same additive fields for deployments that do not run migrations. Existing balances retain their confirmed state; only newly imported blanks are flagged. Apply on staging and verify the company database backup before cutover.

A GitHub push updates source code; it does not import the private workbooks into the hosted database. Real users and approved company opening records are a separate provisioning/import step. Production platform hooks may build a new app from the pushed branch, using their existing configuration.

## Validation

Backend regression and targeted migration checks, TypeScript, frontend workspace tests, a production-mode preview build and source-backed browser checks are required before the source push. Final evidence:

- Backend: 92 tests passed, including source import, balance preservation, zoning boundaries, inactive provisioning, approved incoming stock, role access, additive migration and blocked unconfirmed stock issue.
- Frontend: TypeScript passed; all 8 workspace/saved-view tests passed.
- Production-mode preview build passed. Existing non-blocking bundle-size and mixed navigation-import warnings remain performance follow-up work.
- Browser: company-readiness and stock planning, saved-view reload/apply/remove, source master counts, no invented commercial postings and 390 px phone cards passed without page errors.
- Private source reconciliation: all inventory rows and zoning assignments imported without failed records. Review notes are retained privately.

The public guide includes the planning, source-data and saved-view instructions. Real deployment database migration, owner-approved account activation and native-device installation remain separate rollout checks. Private reconciliation and screenshots remain in ignored devdata.
