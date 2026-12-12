# Enterprise workspace and progressive app release

Updated 11 December 2026. This extends the initial CRM/ERP implementation described in `crm-erp-phase2.md`.

## Delivered changes

- ERPNext/Frappe-inspired business workspace: grouped module navigation, light/dark themes, responsive phone record cards, mobile module selector, global search, list filters, central approval inbox, document references, record activity and comments.
- A small actual Frappe MIT-licensed spacing stylesheet is adapted and used, with the upstream licence retained. ERPNext application code was studied as a workflow reference; the FastAPI/React implementations remain independent. See `THIRD_PARTY_NOTICES.md`.
- Customer contacts, regional branch sites and Customer 360 combine permitted leads, quotations, contracts, projects and invoice balances.
- Opportunity stage changes, contract scope/validity/SLA, multi-site links, signed amendments and sequential Finance/Director amendment approval.
- Contract BOM reservations use the existing `stock_reservations` and `Part.allocated_quantity`. The established stock issue and withdrawal paths now reject quantities reserved for other work. Release the relevant reservation immediately before issuing; automatic reservation consumption against a linked delivery is not implemented.
- Additional regional access grants supplement a user's home region. Business queries enforce tenant and regional boundaries on the server. Technicians remain limited to assigned projects and associated operational records. Central departmental roles retain their cross-region remit.
- Commissioning test definitions, acceptable measurement bounds, recorded readings and completion gates. Every configured test must pass; projects without configured measurement templates continue using the original completion attestations.
- Serialized Juja replenishment scan picks, duplicate-scan rejection, complete-pick requirements and preserved serial identity/location at gate release. Batch replenishment remains supported through the existing location and movement ledger.
- Annual leave allocations with duplicate-year protection; actual per-diem disbursement records separate approval from payment evidence.
- AMC service plans and recurring visits. Completing a visit schedules the next within the AMC validity period. Daily alerts identify overdue scheduled visits; background scheduler delivery or external SMS is not added.
- Document previews, explicit attachment version links, comments, follow-up assignment APIs and task assignment from record activity. Uploaded content remains private and permission checked.
- Support password resets invalidate earlier local JWT sessions. The user must still change the temporary password. External identity-provider token revocation remains the identity provider's responsibility.
- Finance overview includes configured location-stock valuation. Budget reports separately show open PO commitments and supplier invoice accruals alongside consumed-stock/approved-expense actuals, avoiding adding procurement invoices and consumed stock together as if both were separate project costs.
- Installable PWA manifest with 192/512-pixel and maskable icons, installation help, update prompt and a purpose-built offline page. The service worker caches public shell/static resources only. No private API data, credentials, HR records, business reports or mutations are cached or queued.
- In-app user guide at `/workspace-guide`, standalone printable guide at `/user-guide.html` and isolated synthetic review data.

## Installation and preview

Install backend dependencies from `backend/requirements.txt` using a working Python environment. Install frontend dependencies with `npm ci` in `frontend/`.

The production frontend retains normal authentication settings. For an isolated local preview, build separately:

```powershell
cd frontend
$env:VITE_DISABLE_AUTH = 'true'
$env:VITE_API_BASE_URL = '/'
npm run build -- --outDir dist-preview
Remove-Item Env:VITE_DISABLE_AUTH
Remove-Item Env:VITE_API_BASE_URL
cd ..
python scripts/preview_workspace.py --port 8018
```

Open `http://localhost:8018/erp` and `http://localhost:8018/workspace-guide` on the same computer. The preview binds only to localhost, ignores repository `.env` files, disables outbound notification configuration and uses synthetic records in `backend/devdata/workspace-preview/preview.db`. It never connects to the company database. Its bypass mode is for local review only and must not be deployed.

For phone installation, deploy the normally authenticated application on the company's HTTPS staging/production domain. A localhost link cannot be opened on a different phone, and normal HTTP LAN access does not satisfy secure-context installation requirements. Safari, Chrome and Edge expose different installation menus; instructions are built into the guide and Install app button. Real-device installation is a separate acceptance check.

## Migrations and compatibility

Revision `0006_enterprise_workspace` creates additional tables; it does not replace inventory or financial tables. Startup with `AUTO_CREATE_TABLES=true` also creates missing additive tables. Managed deployments should back up, validate staging, then run `alembic upgrade head`. A downgrade is deliberately prevented from silently discarding enterprise records.

Existing `User.region` values remain intact. Additional grants are stored in `erp_user_region_access`. Existing record IDs are preserved; readable document numbers are derived from the table's document prefix, creation year and unchanged numeric ID. This is a stable internal reference, not a claim of statutory invoice-number compliance.

No existing financial rows or dormant legacy invoice/payment records are silently imported. Inventory cost meaning, opening balances and real staff/customer data still require company validation. ERP reports are operational financial reports, not a complete statutory accounting package.

## Operational acceptance still required

This release closes the listed local implementation gaps; it does not establish production readiness by itself. Company administrators must complete live MySQL/concurrency testing, full regional-role UAT, appropriate contract/commissioning templates, real phone and laptop installation, hosted HTTPS configuration, backup and attachment restore drills, opening-balance reconciliation and user training sign-off.

Configurable arbitrary approval chains/delegation, full accounting general ledger, FIFO return valuation, external bank settlement, paid messaging, legally binding e-signatures, native app-store packages and telemetry are outside the implemented additions. The approved Finance -> Director, HR and HSSEQ approval routes are enforced directly. Data retention and audit hash chains remain application controls; database-level immutability is not claimed.

Local browser review covers representative flows and responsive widths. It does not prove all Safari/Firefox or physical device behavior. Existing frontend dependency/bundle warnings must be considered separately from functionality; this work does not claim every package was upgraded to its latest major version.

## User documentation

- In-app guide: `/workspace-guide`
- Standalone printable guide: `/user-guide.html`
- Source: `frontend/src/pages/WorkspaceGuidePage.tsx`
- Upstream references and licence: `THIRD_PARTY_NOTICES.md`
- Initial workflows and original requirement mapping: `docs/crm-erp-phase2.md`

The guide covers setup, installation, CRM-to-contract workflows, site attendance, commissioning, HSSEQ, yard gates, stock/procurement, Finance, HR, recurring service, document handling and troubleshooting.

## Executed validation

- Full backend suite: **42 passed**, 5 warnings, 75.07 seconds, using isolated SQLite. Includes original inventory regressions, enterprise workflows, serialized scan transfers and JWT invalidation after helpdesk reset.
- Final `npx tsc --noEmit`: passed. Normal production build passed; the separate isolated preview build also passed. Existing large-bundle/mixed-import and outdated Browserslist dataset warnings remain.
- Built-app Edge smoke: saved a CRM lead, opened Customer 360, checked installation help, viewed the guide, exercised offline fallback and confirmed that the PWA cache contained no private API responses. No page JavaScript errors were reported.
- Screenshots reviewed at 1440 x 1000, 768 x 1024 and 390 x 844. Phone module selection and populated record cards were exercised; the phone viewport had no horizontal page overflow.
- Edge's normal persistent browser profile returned **no installability errors** through `Page.getInstallabilityErrors`. This checks browser eligibility; a real phone/laptop installation by an end user remains a deployment acceptance check.
- The printable guide was exported to `docs/Western_Pumps_Workspace_User_Guide.pdf` (six pages) and the first page visually reviewed. The app also serves the complete HTML guide.
- Both additive migration paths have idempotent SQLite tests. Running MySQL concurrency, real-device Safari behavior, hosted HTTPS and production restore drills were not executed.

The preview remains local to the review computer at `http://localhost:8018/erp`; no production deployment or company data migration was performed.
