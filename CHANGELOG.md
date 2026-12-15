# Changelog

## Guided workspace tours - 15 December 2026

- Add replayable, role-aware tours from the workspace top bar and account menu.
- Explain the permitted daily workflow for each department and personal HR services for staff.
- Add a dismissible first-visit prompt, account/workspace-specific preferences and keyboard controls.
- Protect open forms and keep tour navigation separate from business submissions; update the complete guide.

## HR services, Kenyan payroll and complete guide - 15 December 2026

- Add a combined HR/director role while preserving independent approvals and administrator-only settings.
- Add personnel files, employee service requests, attendance, private documents, notices and HR lifecycle workflows.
- Add verified 2026 Kenyan monthly statutory payroll, effective salary assignments, independent approvals, private payslips and payment/remittance evidence.
- Link every approved company user to employee services without inventing salaries or leave entitlements.
- Replace the short guide with a complete searchable and printable system guide covering departmental and legacy features.

## Approved company-user seeds - 15 December 2026

- Load an owner-supplied private user roster when creating or reopening the company preview.
- Reuse imported technician IDs and station assignments, preserve active passwords and update account/employee display names.
- Disable corresponding fictional review accounts and document application and feature access by role.
- Recognize activated technician logins during zoning reimports instead of creating duplicate provisional users.

## Connected ERP-style workspaces - 15 December 2026

- Add opportunity kanban with server-enforced stage changes, stale-edit protection and required loss reasons.
- Schedule responsible next-contact tasks and surface them on departmental workbenches.
- Add document workflow ribbons, related-record counters and guided sales continuation.
- Connect material requests, supplier offers, purchase orders, receiving and supplier invoice tracking.
- Preserve existing approvals, regional boundaries, safety gates and stock controls; update the user guide and regression coverage.


## Company-aligned workspaces and planning - 12 December 2026

- Restore the original theme across independent CRM, ERP, HR, Executive and Field applications.
- Add complete commercial, procurement, HR, safety, project and service workflows linked to the existing stock ledger.
- Import company inventory and technician zoning privately with source references, explicit unknown values and confirmed client-code mapping.
- Add replenishment planning, company-data readiness and per-account saved list views.
- Keep imported technician identifiers inactive pending approved logins; remove shared import passwords and default admin creation from the batch importer.
- Add additive inventory-quality migration, responsive PWA shell and an updated user guide.


## 2026-02-18

- Hardened inventory/request controls and closed remaining FR gaps.
- Added governance automation for tracker, performance SLA, backup, security smoke, and audit integrity.
- Added encrypted backup artifacts, restore utility, and audit archival utility.
- Added documentation governance policy and validation evidence artifacts.

## 2026-02-19

- Added state-of-the-art foundations across platform layers:
  - Event-driven domain event stream (`domain_events`) and realtime websocket feed (`/ws/stock`, `/api/events/recent`)
  - Workflow engine starter endpoints (`/api/workflow/rules`, `/api/workflow/evaluate`)
  - Integration platform starter endpoints (`/api/integrations/finance`, `/api/integrations/finance/test`)
  - Forecasting report endpoint (`/api/reports/forecast`)
- Added request/job/stock event emission hooks for continuous automation and live updates.
- Added request correlation IDs and optional strict HTTPS enforcement toggle in backend configuration.
- Added mobile/PWA baseline (`manifest.webmanifest`, `sw.js`, service worker registration).
- Added production/security env keys for request ID and HTTPS enforcement.
- Updated API and roadmap documentation for newly added advanced features.
- Added final infra-layer scaffold:
  - Observability overlay (`docker-compose.observability.yml`) with Prometheus, Grafana, and OTel collector configs.
  - OIDC-ready SSO contract and verification utilities (`/auth/oidc/config`, `/auth/oidc/exchange`, OIDC middleware path).
  - Queue-backed outbox pattern (`outbox_events`, outbox enqueue from domain events, worker scaffold script).
  - Native Prometheus scrape endpoint (`/metrics`).
- Implemented hardening pass for production-readiness gaps:
  - Added Alembic migration lifecycle (`backend/alembic`, `docs/migrations.md`) with baseline + hardening revisions.
  - Added SRE runbook and observability alert rules (`docs/sre-runbook.md`, `deploy/observability/alerts.yml`).
  - Hardened outbox worker with lock tokens, idempotency headers, dead-letter retry endpoint, and platform ops visibility.
  - Added OIDC health endpoint and platform compliance status API.
  - Added tenant isolation primitives (tenant model, tenant-scoped session criteria, `X-Tenant-ID` guardrails).
  - Extended ERP/accounting integration contracts and webhook test routes.
  - Added backend pytest smoke tests and certification automation script.

## 2026-12-12

- Completed and reviewed the CRM / ERP / HR workspaces (uncommitted Codex work):
  - Department applications (`/executive`, `/crm`, `/erp`, `/hr`, `/field`) with role-based home pages, grouped navigation, global search and per-workspace dashboards (cards, charts with a table view, attention markers).
  - ERP records for quotations, amendments, contracts, projects, milestones, invoices, receipts, credit notes, supplier bills, purchasing, spares policies, dispatches, assets and service plans; HR records for employees, leave, certifications and requests.
  - Approval workflow (batched decisions), alert feed (inactive staff excluded from certification alerts), document storage, PDF labels/documents and financial closure.
  - Append-only protection for posted records (audit log, receipts, credit notes, closures, approval decisions).
  - Tenant-criteria caching in `db.py`; schema built by `ensure_schema()` plus Alembic revisions `0005`–`0007`.
- Frontend clean-up: AntD 5.29 `destroyOnHidden` everywhere, compact number formatting, single-column dashboard layout when a workspace has no charts.
- Removed unused `GET /api/erp/lookups` endpoint and `ViewInput` schema.
- Added local preview tooling (`scripts/preview_workspace.py`, `scripts/preview_data.py`) that builds against a throwaway local database and refuses a build pointing at the live API.
- Known gaps: posted or approved records cannot yet be corrected, cancelled or reversed; not yet tested against Postgres or MySQL; user guide and browser verification scripts still describe the previous interface.
