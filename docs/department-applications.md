# Separate CRM, ERP and HR applications

The former combined CRM & ERP screen is replaced by independent application workspaces. This follows the modular workspace and application-access patterns described by [ERPNext/Frappe](https://docs.frappe.io/framework/user/en/desk/navigation/workspace) and [Odoo](https://www.odoo.com/documentation/18.0/applications/general/users/access_rights.html). Western Pumps continues to use its own React/FastAPI implementation and shared inventory ledger.

## Applications and default destinations

| Application | Route | Default users | Departmental tools |
|---|---|---|---|
| Applications | `/apps` | Administrator and general manager; available to the Managing Director | Only permitted application tiles; administrator also retains System Administration |
| Executive | `/executive` | Managing Director; administrator and general manager may also open it | Executive revenue, contract and project summaries with permitted final approvals |
| CRM | `/crm` | Contracts / CRM and regional managers | Customer directory and creation, contacts, branch sites, Customer 360, opportunity pipeline, quotations, contracts, SLA terms, amendments, BOM reservations and permitted commercial summaries |
| ERP | `/erp` | Finance, Procurement, Warehouse, Projects, HSSEQ, Yard, Support / Audit | Role-filtered finance, procurement, inventory, business project/service, safety/yard and system tools; Finance retains commercial margin/credit decisions |
| HR & Administration | `/hr` | HR Officer and HR/Admin Manager | Employee master, leave allocations and requests, certifications, per-diem records, HR approval inbox, completed-project financial sign-off and read-only cross-functional reports |
| Field Operations | `/field` | Technicians via their existing workspace; Projects managers may also open it | Assigned project execution, site attendance, PTW/PPE, commissioning, spares and service tasks |
| Existing technician dashboard | `/dashboard` | Technicians / lead technicians / couriers | Existing jobs, equipment requests, issued stock, returns and deliveries |

CRM, ERP and HR each have their own title, subtitle, dashboard, navigation rail/mobile module picker and application header. They do **not** render the legacy technician sidebar or technician mobile bottom bar. Application switching is available only for modules permitted to the account. These are separate functional applications within one integrated system, not separate databases or disconnected copies.

## What each department sees

- **CRM:** opportunity counts and pipeline stages, quotation decisions, active contracts/value and customer sites. Its search is limited to CRM records. Sales cannot view confidential HR records or enter the ERP application. CRM has its own customer creation flow; it does not require the technician or administrator customer page.
- **HR:** active employee count, leave/per-diem awaiting review, certification expiries, annual allocations and completed financial closures. HR does not get generic stock/revenue cards or technician job menus. The HR manager's Project Financial Sign-off screen exposes completed-project financial summaries; it does not expose project execution actions. The required Finance, Projects and HSSEQ reports remain read-only integrations.
- **ERP:** Finance sees invoice/receipt/balance and supplier controls; Procurement sees purchasing; Warehouse sees stock/replenishment and receiving tools; safety/yard users see the appropriate controls. Confidential employee, leave and certification masters are absent. Finance reviews quotation margin/credit approvals through ERP without receiving the CRM sales application.
- **Technicians:** keep their established personal workspace and can open Field Operations for assigned site work. Direct CRM, ERP and HR application requests are rejected by the server. Role/region and assigned-project checks still apply to the underlying records.
- **Administrators:** retain System Administration and can independently open each department application for configuration/review. An administrator selecting HR still gets the HR-specific layout, not an all-modules mixed screen.

## Permission enforcement

`backend/app/erp_workspaces.py` defines application roles, modules, approval types, report lists and dashboard summaries. The application context, dashboard, search and approval-inbox endpoints validate the requested workspace and return 403 for an unauthorized application. They also retain the existing per-record role, tenant, region and assignment controls. Restricting menus is not used as the sole security control.

The frontend has matching route checks and role-based landing destinations. Cross-application access is role checked. A manually entered module address inside an application must also belong to that application; otherwise it shows Page not found. HR and sales accounts are no longer sent to technician dashboards after sign-in. Technician-notification polling is skipped in department applications; departmental accounts do not request the legacy technician jobs/stock notification feeds.

The shared `/api/erp` namespace remains for backward compatibility and domain integration. It is an API namespace, not a requirement that HR or CRM live inside the ERP user interface. An HR user may read specifically authorized project/report information but cannot create project work orders or approve a commercial quotation.

## Preview and guide

With the local preview running:

- Applications: `http://localhost:8021/apps`
- CRM: `http://localhost:8021/crm`
- ERP: `http://localhost:8021/erp`
- HR: `http://localhost:8021/hr`
- User guide: `http://localhost:8021/workspace-guide`

The local preview uses fictional data and requires sign-in. Use admin@demo.example.com to inspect every application, or contracts@demo.example.com, finance@demo.example.com and hr@demo.example.com to review departmental access; the local-only password is Preview-2026. Actual company users must sign in with the appropriate departmental role; the application's role cannot be selected by changing its URL. No production deployment or company-data migration is performed by this interface separation.

## Verification

Backend regression tests include a department access matrix, HR-specific summaries, CRM isolation, Finance commercial approvals, denied direct technician access and CRM customer creation. Frontend tests cover departmental landing pages, permitted applications, unknown roles and technician/departments separation. Browser validation checks each standalone route, its module menu and absence of technician shell/navigation.
