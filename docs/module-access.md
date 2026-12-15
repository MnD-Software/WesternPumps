# Module access and company users

Access comes from the account role and source-backed region/assignment scope. Having an application in the launcher does not grant every action inside it.

| Application | Roles that can open it |
|---|---|
| Executive | Administrator, Managing Director, Manager, HR & Director |
| CRM | Administrator, Managing Director, Manager, Contracts Officer, Regional Manager, HR & Director |
| ERP | Administrator, Managing Director, Manager, Finance, Store Manager, Procurement, Projects, HSSEQ, Yard, User Support, Audit Reviewer, HR & Director |
| HR & Administration | Administrator, HR Officer, HR Manager, HR & Director |
| Field Operations | Administrator, Manager, Projects, Lead Technician, Technician |

Each application then filters modules, reports and actions by role. Regional and assigned-record restrictions continue to apply. The director does not receive HR access merely by having executive access. The explicitly assigned HR & Director role combines HR Officer, HR Manager and Managing Director duties without system administration privileges.

## New workspace features

| Feature | Access |
|---|---|
| CRM opportunity kanban and scheduled sales follow-ups | Administrator, Manager, Contracts Officer, Regional Manager, HR & Director |
| Connected procurement tracker | Administrator, Managing Director, Finance, Store Manager, Procurement, Projects |
| Stock planning | Administrator, Managing Director, Manager, Finance, Store Manager, Procurement, Audit Reviewer |
| Document status ribbons and linked-document counters | Users already permitted to open the relevant document and destination module |
| Department workbench and assigned tasks | Users permitted to open that department; task links retain record-level checks |

An HR account operates the people, certification, leave/travel and project-closure workspace. Technician accounts use Field Operations with their assigned work and regions. Sales users are separate accounts; technician or HR access does not grant sales-pipeline access.

## Private company seed roster

The source-backed company launcher reads an approved private CSV through `--users`, or automatically from `backend/devdata/company-accounts/Western_Pumps_User_Logins.csv` when present. Required columns are `name`, `login`, and `role`; optional `regions` and `stations` validate imported technician assignments. Real names and logins stay outside Git.

The roster is applied to fresh company seeds and existing company previews on startup. It updates account and employee display names, reuses source technician IDs, preserves station assignments and disables corresponding fictional review accounts. Other departmental review accounts retain explicit Review labels until their real staff are supplied. The separate fictional transaction demonstration remains a demonstration, rather than company trading history.

New/inactive accounts require `COMPANY_USER_INITIAL_PASSWORD` in the process environment. Existing active users keep their current passwords and first-login state on restart. No company password is stored in code or CSV. A zoning reimport recognizes an activated technician by name in the same tenant, so changing from a provisional login does not create a second account.

Only the local company preview is provisioned by this launcher. Hosted account creation still requires an available hosted database.

Validation on 15 December 2026: 25 targeted account/import/workspace regression tests passed. Restarting the source-backed preview reapplied all 17 private roster entries without changing existing passwords. All 234 assignment rows and IDs remained intact.

## HR and employee services

Salome uses the combined HR & Director role in the private roster. Employees can open My HR services for their own requests, leave, attendance, documents, notices and approved payslips. HR personnel records remain private to HR. Payroll reading is allowed to HR, Finance and Director duties; preparation requires HR Manager duties and approval requires a different permitted person who is not a beneficiary of the run.
