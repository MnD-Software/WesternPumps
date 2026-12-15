/** Tour content is derived from the same permitted pages as the workspace menu. */
export type TourContext = { role: string; modules: string[]; views: string[]; reports: unknown[] };
export type GuideStep = { id: string; title: string; text: string; target: string; path?: string };
type Task = [string, string, string];

const tasks: Record<string, Task[]> = {
  hr: [
    ["people", "Start with your people", "Review active employees, expiring contracts and missing statutory identifiers. Open a Personnel file to check employment details. Use confirmed company information for salaries and entitlements."],
    ["hr-services", "Respond to employee requests", "Open each request, read its details and record the appropriate response. A request progresses from Submitted to In Review, then a decision and completion. Another eligible person must decide your own requests."],
    ["hr-requests", "Review leave and travel", "Check dates, annual leave balance, supporting information and the employee concerned before deciding. Approved leave and actual per-diem payment are separate actions."],
    ["hr-work", "Manage the employee lifecycle", "Choose recruitment, onboarding, appraisals, training, benefits, assets or exits. Record evidence and use Progress to advance the workflow. Complete clearance and independent review before an employee exit."],
    ["payroll", "Prepare and review payroll", "Confirm personnel identifiers and effective salary structures before calculating a draft. Inspect the statutory schedule, obtain an independent approval, and record actual payments separately. Staff can download approved payslips."],
  ],
  crm: [
    ["leads", "Work your sales pipeline", "Create an opportunity for the actual customer and region. Use Move or drag cards to update permitted stages. Record site-survey evidence and a reason for a lost opportunity. Schedule the next contact and owner."],
    ["quotations", "Review quotations", "Open a quotation to inspect its lines, margin, validity and approval status. Follow the permitted approval actions; an independent colleague decides a quotation you prepared."],
    ["contracts", "Connect signed work to delivery", "Create a contract from an approved quotation with signed customer evidence. Record the scope and SLA, then follow its connected project and reservations."],
    ["projects", "Follow customer delivery", "Review project status, site and connected documents. Use the related-document buttons to follow progress and resolve missing information with the responsible department."],
  ],
  executive: [
    ["approvals", "Review your pending decisions", "Only decisions assigned to your duties are offered. Open the underlying record, check its evidence and amount, and enter a reason. Each approval step needs an independent person."],
    ["contracts", "Check the commercial position", "Review active contracts, values and agreed work. Open a contract to follow the approved quotation, project, billing and related documents."],
    ["projects", "Review delivery and exceptions", "Review project progress and unresolved operational issues. Ask the responsible team to complete required safety, material or completion evidence."],
    ["invoices", "Review billing and outstanding amounts", "Follow invoices, receipts and approved credits. An approved invoice or payroll is different from an actual payment; use recorded payment evidence when reconciling."],
    ["payroll", "Review approved pay inputs", "Check the payroll schedule and statutory totals before an eligible independent decision. Salary payment and each statutory remittance are recorded using actual dates and references."],
  ],
  field: [
    ["projects", "Start with your assigned work", "Open the project you are assigned to. Read its site, scope, schedule and required checks. If work is missing, ask Projects to confirm your named attendance assignment."],
    ["attendance", "Check your site attendance", "Review the named project attendance record. Your personal workday clock-in is available separately in My HR services."],
    ["permits", "Check safety before starting", "Complete the required permit evidence, PPE and risk assessment. Wait for HSSEQ approval and check the permit's validity window before controlled work."],
    ["checklist", "Record what you actually completed", "Work through required checks and report the actual result. Record commissioning measurements where required. Explain failures and resolve them before project completion."],
    ["expenses", "Account for your claims", "Submit genuine work expenses with the correct project, amount, reason and evidence. Track approval separately from payment."],
  ],
  erp: [
    ["stock-planning", "Review stock and replenishment", "Check physical stock, reservations, pending dispatches and approved incoming quantities. Resolve unconfirmed quantities or minimums using company evidence before acting on suggestions."],
    ["procurement-tracker", "Follow the connected buying cycle", "Trace the material request, supplier offers, approved order, physical receipt and supplier invoice. Read Next action to identify what is still outstanding. A request or order does not add stock."],
    ["invoices", "Check customer billing", "Review invoice dates, taxes and outstanding amounts. Open the record to follow its project, receipts and credit notes before the next permitted action."],
    ["receipts", "Record and reconcile actual receipts", "Use the correct invoice, actual date, reference and amount. A partial receipt leaves an outstanding balance. Record received money once."],
    ["dispatches", "Control physical movement", "Check the destination, quantity, available stock and required serial picks. Follow safety and gate clearance before release; approval is separate from physical delivery."],
    ["permits", "Review safety evidence", "Inspect the technician, work window, photograph, PPE and risk assessment. Record the eligible independent decision with a reason."],
    ["gate-passes", "Check each gate release", "Verify the pass, destination, picks and clearance. Resolve cancelled, expired or incomplete records before release. Record actual exceptions through the permitted process."],
    ["payroll", "Review payroll and payment evidence", "Check calculated deductions and employer contributions. Approval publishes employee payslips; actual salary payments and statutory remittances need their own dates and references."],
  ],
};

export function buildTour(context: TourContext, workspace: string, title: string): GuideStep[] {
  const allowed = new Set([...context.modules, ...context.views]);
  let candidates = tasks[workspace] || [];
  // Put the department's immediate responsibilities first in the shared ERP app.
  if (workspace === "erp") {
    const order: Record<string, string[]> = {
      finance: ["invoices", "receipts", "payroll", "procurement-tracker"],
      hsseq: ["permits", "gate-passes", "dispatches"],
      yard: ["gate-passes", "dispatches"],
      projects: ["procurement-tracker", "permits", "dispatches"],
    };
    const priorities = order[context.role];
    if (priorities) candidates = [...candidates].sort((a, b) => (priorities.indexOf(a[0]) < 0 ? 99 : priorities.indexOf(a[0])) - (priorities.indexOf(b[0]) < 0 ? 99 : priorities.indexOf(b[0])));
  }
  const work = candidates.filter(([view]) => allowed.has(view)).slice(0, 5).map(([view, label, text]) => ({ id: view, title: label, text, target: "page", path: `/${workspace}/${view}` }));
  return [
    { id: "welcome", title: `Welcome to ${title}`, text: "This tour shows where to start and the order of your daily work. It uses the pages allowed for your account. Use Next and Back to move through the screens, or close the tour at any time.", target: "brand" },
    { id: "navigation", title: "Find your work and region", text: "The menu groups your permitted modules. Search finds records within your access, and the region selector focuses the view. Use the application switcher when you need another department. On a phone, open the menu to navigate.", target: "navigation" },
    ...work,
    ...(context.reports.length ? [{ id: "reports", title: "Check the results", text: "Choose an available report, set its date and region filters, then inspect the underlying records and totals. Export only when needed and keep confidential reports with the appropriate team.", target: "page", path: `/${workspace}/reports` }] : []),
    { id: "my-hr", title: "Use your own HR services", text: "Request HR help, track leave, record attendance and read notices. Your personal documents, shared development records and approved payslips are available here. Complete any missing employee profile information with HR.", target: "page", path: `/${workspace}/my-hr` },
    { id: "notifications", title: "Keep up with next actions", text: "Check the bell for alerts and eligible approvals. Use your dashboard for assigned follow-ups. Open the record to understand its status before taking the next action.", target: "notifications" },
    { id: "finish", title: "Your next step", text: "You are ready to begin with your actual work queue. Replay this tour using Take a tour or the account menu. Open User guide for the full instructions, role checklists and feature reference. Tour completion is saved only as a preference in this browser.", target: "help" },
  ];
}

export const tourStorageKey = (userId: number, role: string, workspace: string) => `wp_tour_v1:${userId}:${role}:${workspace}`;
