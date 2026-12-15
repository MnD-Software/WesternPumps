# ERPNext-style operational workspaces

Updated 14 December 2026. These features are independent implementations in the Western Pumps React/FastAPI application. The existing inventory ledger, approval rules and departmental access remain authoritative.

## Visible features

| Feature | Where to open it | Behaviour |
|---|---|---|
| Opportunity kanban | CRM > Opportunities | Default stage board with full counts/value totals and a bounded set of cards per stage. Drag a card or use its Move menu. List view retains search, status filters and saved views. |
| Commercial history | Opportunity > Change stage | A lost reason is required. A stale stage update returns a conflict. Quoted is set by quotation creation; dragging cannot manufacture an approved commercial document. |
| Scheduled next contact | Open an opportunity > Schedule follow-up | Choose an active sales colleague with regional access, a due date and a next action. The task appears on that colleague's workspace dashboard. Completion advances or clears the next-contact date; marking an opportunity lost cancels open follow-ups. |
| Document workflow ribbon | Open an opportunity, quotation, contract, project, requisition or invoice | Shows the present workflow stage and the next operational step. Existing role-gated actions and API workflow rules still perform the transition. |
| Related-document buttons | Open a document or customer | Shows linked record counts and opens the permitted source/downstream documents. Counts and links respect tenant, role, region and technician assignment restrictions. |
| Guided sales continuation | Approved quotation / active contract | Continue to a signed contract with the source quotation already selected, then to a project with the contract already selected. Signed evidence, independent approval and project safety gates remain required. |
| Connected buying cycle | ERP > Procurement > Procurement tracker | Shows each material request, supplier offers, linked PO, physical receiving references and permitted supplier invoices. Next actions account for approval and outstanding receipt/billing quantities. |
| Role workbench | Each application dashboard | Department-specific shortcuts and the signed-in user's open next actions. Overdue work is marked; users can open a record or complete their own follow-up. |

The company-source review intentionally contains no invented contracts or financial postings. Use the separate fictional workflow preview to exercise populated commercial and procurement scenarios.

## ERPNext references

- [Project views and Kanban](https://docs.frappe.io/erpnext/project-views): status columns and card-based progression.
- [Opportunity](https://docs.frappe.io/erpnext/opportunity): next-contact date and responsible follow-up owner.
- [CRM](https://docs.frappe.io/erpnext/CRM): connected prospect/opportunity and downstream selling records.
- [Material Request](https://docs.frappe.io/erpnext/material-request): a traceable requirement before purchasing or stock movement.
- [Procurement cycle](https://docs.frappe.io/erpnext/procurement-cycle-overview): request, supplier offer, order, receipt, invoice and payment.

Western Pumps uses its own contract-linked project flow rather than labelling a service contract as an ERPNext Sales Order. No ERPNext application source or runtime is installed for these features.

## Verification and rollout

Alembic revision `0009_crm_pipeline` adds the lost-reason field. Startup schema upgrades apply the same additive change. Existing opportunities remain intact.

`python scripts/verify_erp_experience.py` checks the populated fictional preview on port 8024. It creates a synthetic test opportunity only in that isolated local database. Source workbooks, private staff records, screenshots and review databases stay outside Git.

Validation on 15 December 2026: 98 backend regression tests passed; TypeScript and the production-mode build passed; all 8 frontend workspace tests passed. The seven-page printable guide was refreshed. Desktop and phone browser evidence is retained privately under backend/devdata/erp-experience-validation. A GitHub push is source publication; production migration, private company-data import and real account activation remain separate rollout steps.
