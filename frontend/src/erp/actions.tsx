import { roleMatches } from "../utils/roles";
import { useEffect } from "react";
import { Alert, Button, Form, Modal } from "antd";
import { erp, type ErpRow } from "../api/erp";
import { useSubmit, useWorkspace } from "./context";
import { Fields, FieldScope, toBody } from "./fields";
import { money, roleName } from "./format";
import { ROLES, type Field } from "./modules";

export type Action = {
  key: string;
  label: string;
  /** Who can do it and when. */
  roles: string[];
  when?: (row: ErpRow) => boolean;
  primary?: boolean;
  danger?: boolean;
  /** Starts another form with these values filled in. */
  create?: { kind: string; initial: (row: ErpRow) => Record<string, any> };
  /** Opens a page in this workspace. */
  go?: (row: ErpRow) => string;
  title?: string;
  note?: (row: ErpRow) => string;
  fields?: Field[];
  initial?: (row: ErpRow) => Record<string, any>;
  submit?: string;
  method?: "post" | "put";
  path?: (row: ErpRow) => string;
  body?: (values: Record<string, any>, row: ErpRow) => Record<string, any>;
  done?: string;
  /** Approve or reject with a reason. */
  decision?: boolean;
};

const reason = (label = "Reason"): Field => ({ name: "reason", label, type: "area" });
const is = (...statuses: string[]) => (row: ErpRow) => statuses.includes(String(row.status));
const { FINANCE, SALES, HR, PROJECTS, LEADS, BUYERS, STORES, SAFETY } = ROLES;

export const ACTIONS: Record<string, Action[]> = {
  leads: [
    { key: "quote", label: "Create quotation", roles: SALES, when: (row) => row.status !== "Lost", primary: true, create: { kind: "quotations", initial: (row) => ({ lead_id: row.id }) } },
    { key: "survey", label: "Record site survey", roles: [...SALES, "projects"], when: is("Lead", "Qualified", "Surveyed"), create: { kind: "site-surveys", initial: (row) => ({ lead_id: row.id }) } },
    { key: "stage", label: "Change stage", roles: SALES, when: (row) => row.status !== "Quoted", title: "Change opportunity stage", submit: "Save stage", path: (row) => `leads/${row.id}/stage`, done: "Stage updated",
      fields: [{ name: "stage", label: "Stage", type: "select", options: ["Lead", "Qualified", "Surveyed", "Lost"] }, { name: "survey_notes", label: "Notes", type: "area", optional: true }, { name: "lost_reason", label: "Lost reason", type: "area", show: (values) => values.stage === "Lost" }], initial: (row) => ({ stage: row.stage, survey_notes: row.survey_notes, lost_reason: row.lost_reason, expected_stage: row.stage }), body: (values,row) => ({ ...values, expected_stage: row.stage }) },
  ],
  quotations: [
    { key: "contract", label: "Create contract", roles: SALES, when: is("Approved"), primary: true, create: { kind: "contracts", initial: (row) => ({ quotation_id: row.id }) } },
    { key: "revise", label: "New version", roles: SALES, when: is("Rejected", "Approved"), create: { kind: "quotations", initial: (row) => ({ lead_id: row.lead_id, lines: row.lines?.map(quoteLine) }) } },
  ],
  contracts: [
    { key: "project", label: "Create project", roles: ["admin", "manager", "projects", "contracts", "regional_manager"], when: is("Active"), primary: true, create: { kind: "projects", initial: (row) => ({ contract_id: row.id, title: row.title }) } },
    { key: "reserve", label: "Reserve quoted stock", roles: [...SALES, "store_manager", "projects"], when: is("Active"), title: "Reserve the quoted items", submit: "Reserve stock", path: (row) => `contracts/${row.id}/reserve-bom`,
      note: () => "Reserves every inventory item on the signed quotation. If Juja does not hold enough, a purchase requisition is raised for the shortfall." },
    { key: "terms", label: "Add scope and SLA", roles: SALES, when: is("Active"), create: { kind: "contract-terms", initial: (row) => ({ contract_id: row.id }) } },
    { key: "amend", label: "Amend contract", roles: SALES, when: is("Active"), create: { kind: "amendments", initial: (row) => ({ contract_id: row.id, revised_value: row.value }) } },
    { key: "close", label: "Close contract", roles: SALES, when: is("Active"), danger: true, title: "Close this contract", submit: "Close contract", path: (row) => `contracts/${row.id}/close`, fields: [reason("Closing notes")], done: "Contract closed",
      note: () => "Every project must be completed and signed off by HR, and reserved stock released, before a contract can close." },
  ],
  accounts: [{ key: "limit", label: "Change credit limit", roles: FINANCE, primary: true, title: "Change credit limit", submit: "Save limit", method: "put", path: (row) => `accounts/${row.id}/limit`, done: "Credit limit changed",
    fields: [{ name: "credit_limit", label: "Credit limit (KES)", type: "money", min: 0 }, reason()], initial: (row) => ({ credit_limit: row.credit_limit }) }],
  "contract-bom": [{ key: "release", label: "Release reservation", roles: ["admin", "store_manager", "manager"], when: is("Reserved"), danger: true, title: "Release this reservation", submit: "Release stock", path: (row) => `contract-bom/${row.id}/release`, done: "Reservation released",
    note: () => "The stock becomes available to other contracts. Issuing the project's stock request uses the reservation automatically, so release it only when the contract no longer needs the items." }],
  projects: [
    { key: "start", label: "Start project", roles: PROJECTS, when: is("Not Attended"), primary: true, title: "Start this project", submit: "Start project", path: (row) => `projects/${row.id}/start`, done: "Project started",
      note: () => "Technicians must be recorded as attending today, and each needs an approved, current permit to work." },
    { key: "complete", label: "Complete project", roles: PROJECTS, when: is("In Progress"), primary: true, title: "Complete this project", submit: "Complete project", path: (row) => `projects/${row.id}/complete`, done: "Project completed",
      fields: [{ name: "checklist_passed", label: "The field checklist has passed", type: "check" }, { name: "commissioning_passed", label: "Commissioning measurements have passed", type: "check" }, { name: "stock_reconciled", label: "Unused stock has been returned and reconciled", type: "check" },
        { name: "client_signoff", label: "Signed off by (name and position)" }, { name: "evidence", label: "Customer's signature", type: "select", options: ["Sign on this screen", "Attach a signed document"], initial: "Sign on this screen" },
        { name: "signature", label: "Signature", type: "signature", show: (values) => values.evidence !== "Attach a signed document" },
        { name: "signoff_document_id", label: "Signed document", type: "document", attachTo: { kind: "projects", field: "@record" }, show: (values) => values.evidence === "Attach a signed document" }],
      body: ({ evidence, signature, ...values }) => ({ ...values, signoff_document_id: values.signoff_document_id ?? signature }) },
    { key: "attendance", label: "Record attendance", roles: PROJECTS, when: is("Not Attended", "In Progress"), create: { kind: "attendance", initial: (row) => ({ project_id: row.id }) } },
    { key: "permit", label: "Request permit", roles: [...PROJECTS, "hsseq"], when: is("Not Attended", "In Progress"), create: { kind: "permits", initial: (row) => ({ project_id: row.id }) } },
    { key: "checks", label: "Add checklist", roles: LEADS, when: is("Not Attended", "In Progress"), create: { kind: "checklist", initial: (row) => ({ project_id: row.id }) } },
    { key: "test", label: "Add commissioning test", roles: LEADS, when: is("Not Attended", "In Progress"), create: { kind: "commissioning", initial: (row) => ({ project_id: row.id }) } },
    { key: "milestone", label: "Add milestone", roles: ["admin", "finance", "manager", "projects"], create: { kind: "milestones", initial: (row) => ({ project_id: row.id }) } },
    { key: "expense", label: "Claim expense", roles: [...FINANCE, ...PROJECTS], create: { kind: "expenses", initial: (row) => ({ charge: "project", project_id: row.id }) } },
    { key: "incident", label: "Report incident", roles: [...PROJECTS, "hsseq"], create: { kind: "incidents", initial: (row) => ({ project_id: row.id }) } },
    { key: "asset", label: "Register installed asset", roles: LEADS, when: is("In Progress", "Completed"), create: { kind: "assets", initial: (row) => ({ project_id: row.id }) } },
    { key: "close-financials", label: "Sign financial completion", roles: ["admin", "hr_manager"], when: (row) => row.status === "Completed" && !row.closed, title: "Sign the financial completion report", submit: "Sign report", path: (row) => `projects/${row.id}/close-financials`, done: "Financial completion signed",
      note: () => "This fixes the project's figures permanently and stops further costs. Pending expenses, per diem and uninvoiced milestones must be settled first." },
  ],
  employees: [
    { key: "edit", label: "Edit profile", roles: HR, primary: true, title: "Edit employee profile", submit: "Save profile", method: "put", path: (row) => `employees/${row.id}`, done: "Profile saved",
      fields: [{ name: "name", label: "Full name" }, { name: "job_title", label: "Job title", optional: true }, { name: "region", label: "Region", type: "region" }, { name: "active", label: "Employment", type: "select", options: [{ value: true, label: "Active" }, { value: false, label: "Inactive" }] }, { name: "emergency_contact", label: "Emergency contact", type: "area" }, reason("Reason for the change")],
      initial: (row) => ({ name: row.name, job_title: row.job_title, region: row.region, active: row.active, emergency_contact: row.emergency_contact }) },
    { key: "cert", label: "Add certification", roles: HR, when: is("Active"), create: { kind: "certifications", initial: (row) => ({ employee_id: row.id }) } },
    { key: "leave", label: "Request leave or per diem", roles: HR, when: is("Active"), create: { kind: "hr-requests", initial: (row) => ({ employee_id: row.id }) } },
  ],
  milestones: [
    { key: "complete", label: "Mark complete", roles: ["admin", "manager", "projects"], when: is("Planned"), primary: true, title: "Mark this milestone complete", submit: "Mark complete", path: (row) => `milestones/${row.id}/complete`, done: "Milestone completed", note: () => "Finance can then invoice it." },
    { key: "invoice", label: "Create invoice", roles: FINANCE, when: is("Ready to invoice"), primary: true, create: { kind: "invoices", initial: (row) => ({ milestone_id: row.id }) } },
  ],
  invoices: [
    { key: "receipt", label: "Record payment", roles: FINANCE, when: is("Unpaid", "Partly paid", "Overdue"), primary: true, create: { kind: "receipts", initial: (row) => ({ invoice_id: row.id, amount: row.outstanding }) } },
    { key: "credit", label: "Issue credit note", roles: FINANCE, when: is("Unpaid", "Partly paid", "Overdue"), create: { kind: "credit-notes", initial: (row) => ({ invoice_id: row.id }) } },
  ],
  "spares-policies": [{ key: "consume", label: "Use spares", roles: PROJECTS, when: (row) => row.on_hand > 0, primary: true, title: "Use regional spares on a project", submit: "Record use", path: (row) => `spares-policies/${row.id}/consume`, done: "Spares recorded against the project",
    fields: [{ name: "permit_id", label: "Approved permit", type: "pick", source: { kind: "permits", params: { status: "Approved" } } }, { name: "quantity", label: "Quantity used", type: "number", min: 1 }], note: (row) => `${row.on_hand} on hand. The permit decides which project is charged.` }],
  dispatches: [{ key: "pick", label: "Pick a serial", roles: STORES, when: is("Pending Clearance"), title: "Scan a serial for this dispatch", submit: "Add serial", path: (row) => `dispatches/${row.id}/pick`, done: "Serial picked",
    fields: [{ name: "scan_value", label: "Serial number or barcode" }], note: (row) => `Only serial-tracked items are picked one by one. This dispatch needs ${row.quantity}.` }],
  "gate-exceptions": [{ key: "resolve", label: "Resolve", roles: ["admin", "hsseq", "store_manager"], when: is("Open"), primary: true, title: "Resolve this exception", submit: "Resolve", path: (row) => `gate-exceptions/${row.id}/resolve`, fields: [reason("What was done")], done: "Exception resolved" }],
  "supplier-bills": [
    { key: "pay", label: "Authorize payment", roles: FINANCE, when: is("Matched"), primary: true, title: "Authorize this payment", submit: "Authorize", path: (row) => `supplier-bills/${row.id}/pay`, done: "Payment authorized", note: (row) => `Authorizes KES ${money(row.total)} to ${row.labels?.supplier_id}. A different Finance officer from the one who entered the invoice must do this. No money is sent.` },
    { key: "settle", label: "Record payment made", roles: FINANCE, when: is("Payment Authorized"), primary: true, title: "Record the payment", submit: "Save payment", path: (row) => `supplier-bills/${row.id}/settle`, done: "Supplier invoice marked paid", fields: [{ name: "payment_reference", label: "Payment reference" }, { name: "paid_on", label: "Date paid", type: "date" }] },
  ],
  "cost-centres": [{ key: "budget", label: "Revise budget", roles: FINANCE, primary: true, title: "Revise this budget", submit: "Save budget", method: "put", path: (row) => `cost-centres/${row.id}/budget`, fields: [{ name: "budget", label: "Budget (KES)", type: "money", min: 0 }, reason()], initial: (row) => ({ budget: row.budget }), done: "Budget revised" }],
  incidents: [{ key: "close", label: "Close incident", roles: SAFETY, when: is("Open"), primary: true, title: "Close this incident", submit: "Close incident", path: (row) => `incidents/${row.id}/close`, fields: [reason("How it was resolved")], done: "Incident closed" }],
  assets: [
    { key: "ticket", label: "Log service request", roles: [...SALES, ...PROJECTS], primary: true, create: { kind: "service-tickets", initial: (row) => ({ asset_id: row.id }) } },
    { key: "plan", label: "Set up AMC plan", roles: LEADS, when: (row) => Boolean(row.amc_until), create: { kind: "service-plans", initial: (row) => ({ asset_id: row.id, next_due: row.next_service_on }) } },
  ],
  "service-tickets": [
    { key: "assign", label: "Assign", roles: LEADS, when: is("Open"), title: "Assign this ticket", submit: "Assign", path: (row) => `service-tickets/${row.id}/assign`, done: "Ticket assigned",
      fields: [{ name: "assigned_to", label: "Technician", type: "pick", source: { kind: "users", params: { role: "technician" } } }, { name: "priority", label: "Priority", type: "select", options: ["Low", "Normal", "High", "Urgent"] }], initial: (row) => ({ assigned_to: row.assigned_to ?? undefined, priority: row.priority }) },
    { key: "resolve", label: "Resolve", roles: PROJECTS, when: is("Open"), primary: true, title: "Resolve this ticket", submit: "Resolve", path: (row) => `service-tickets/${row.id}/resolve`, fields: [{ name: "resolution", label: "Work done", type: "area" }], done: "Ticket resolved" },
  ],
  requisitions: [
    { key: "offer", label: "Add supplier offer", roles: BUYERS, when: is("RFQ"), primary: true, create: { kind: "vendor-quotes", initial: (row) => ({ requisition_id: row.id }) } },
    { key: "compare", label: "Compare offers", roles: ["admin", "finance", "procurement", "store_manager", "managing_director"], go: (row) => `requisitions/${row.id}` },
  ],
  "vendor-quotes": [{ key: "order", label: "Create purchase order", roles: BUYERS, title: "Buy from this supplier", submit: "Create purchase order", path: (row) => `vendor-quotes/${row.id}/create-po`, done: "Purchase order created and sent for approval", note: (row) => `Creates a purchase order for KES ${money(row.total)} from ${row.labels?.supplier_id}. Finance approves it before the order can be received.` }],
  checklist: [{ key: "result", label: "Record result", roles: PROJECTS, primary: true, title: "Record the check", submit: "Save result", path: (row) => `checklist/${row.id}/result`, done: "Check recorded",
    fields: [{ name: "status", label: "Result", type: "select", options: ["Passed", "Failed", "Not Applicable"], initial: "Passed" }, { name: "notes", label: "Why it failed or does not apply", type: "area", show: (values) => values.status !== "Passed" }] }],
  commissioning: [{ key: "measure", label: "Record measurement", roles: PROJECTS, primary: true, title: "Record the measurement", submit: "Save measurement", path: (row) => `commissioning/${row.id}/measure`, done: "Measurement recorded",
    note: (row) => `Accepts ${Number(row.minimum)} to ${Number(row.maximum)} ${row.unit}.`, fields: [{ name: "measured", label: "Measured value", type: "decimal" }] }],
  "service-visits": [{ key: "complete", label: "Complete visit", roles: PROJECTS, when: is("Scheduled"), primary: true, title: "Complete this visit", submit: "Complete visit", path: (row) => `service-visits/${row.id}/complete`, done: "Visit completed", fields: [{ name: "completed_on", label: "Date completed", type: "date" }, { name: "notes", label: "Findings and work done", type: "area" }] }],
};

const quoteLine = (line: Record<string, any>) => ({ type: line.part_id ? "item" : "service", part_id: line.part_id ?? undefined, description: line.part_id ? undefined : line.description, unit_cost: line.part_id ? undefined : line.unit_cost, quantity: line.quantity, unit_price: line.unit_price, discount: line.discount });

export const DECISION: Action = { key: "decision", label: "Review", roles: [], decision: true, primary: true, title: "Review and decide" };

export const actionsFor = (kind: string, row: ErpRow, role: string) => (ACTIONS[kind] || []).filter((action) => roleMatches(role, action.roles) && (!action.when || action.when(row)));

export function useRunAction() {
  const workspace = useWorkspace();
  return (action: Action, row: ErpRow, kind: string) => {
    if (action.create) workspace.create(action.create.kind, action.create.initial(row));
    else if (action.go) workspace.go(action.go(row));
    else workspace.act(action, row, kind);
  };
}

/** The buttons for one record. */
export function ActionButtons({ kind, row, size, limit }: { kind: string; row: ErpRow; size?: "small"; limit?: number }) {
  const { role } = useWorkspace();
  const run = useRunAction();
  const actions = actionsFor(kind, row, role).slice(0, limit);
  return <>
    {row.can_decide && <Button type="primary" size={size} onClick={() => run(DECISION, row, kind)}>Review</Button>}
    {actions.map((action) => <Button key={action.key} size={size} type={action.primary && !row.can_decide ? "primary" : "default"} danger={action.danger} onClick={() => run(action, row, kind)}>{action.label}</Button>)}
  </>;
}

export function ActionModal() {
  const { action: request, closeAction, open } = useWorkspace();
  const [form] = Form.useForm();
  const { busy, run } = useSubmit();
  const action = request?.action;
  const row = request?.row;

  useEffect(() => {
    if (!request) return;
    form.resetFields();
    if (action?.initial) form.setFieldsValue(action.initial(row!));
    // Opening an action fills the form once; later refreshes must not wipe typing.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [request]);

  if (!request || !action || !row) return null;
  const record = { kind: request.kind, id: row.id };

  async function submit(approve?: boolean) {
    const values = await form.validateFields().catch(() => undefined);
    if (!values) return;
    const result = await run(async () => {
      if (action!.decision) return erp.post(`${request!.kind}/${row!.id}/decision`, { approve, reason: values.reason });
      const body = await toBody(action!.fields || [], values, record);
      return erp[action!.method || "post"](action!.path!(row!), action!.body ? action!.body(body, row!) : body);
    }, action!.decision ? (approve ? "Approved" : "Rejected") : action!.key === "reserve" ? (saved: any) => reserved(saved) : action!.done || "Saved");
    if (!result) return;
    closeAction();
    if (action!.key === "order" && result.id) open("requisitions", row!.requisition_id);
  }

  return <Modal title={action.title} open onCancel={closeAction} destroyOnHidden maskClosable={false} footer={action.decision
    ? [<Button key="back" onClick={closeAction}>Cancel</Button>, <Button key="no" danger loading={busy} onClick={() => void submit(false)}>Reject</Button>, <Button key="yes" type="primary" loading={busy} onClick={() => void submit(true)}>Approve</Button>]
    : [<Button key="back" onClick={closeAction}>Cancel</Button>, <Button key="go" type="primary" danger={action.danger} loading={busy} onClick={() => void submit()}>{action.submit || "Save"}</Button>]}>
    <Form form={form} layout="vertical" preserve={false} requiredMark={false}>
      <FieldScope record={record}>
        {action.decision && <>
          <p><strong>{row.title || row.description || row.reason || row.labels?.project_id || row.document_no}</strong><br /><span className="wk-muted">{[row.document_no, row.labels?.customer_id || row.labels?.employee_id || row.labels?.technician_id, row.region].filter(Boolean).join(" · ")}</span></p>
          {row.approval_reason && <Alert type="warning" showIcon message="Needs your attention" description={row.approval_reason} style={{ marginBottom: 16 }} />}
          {row.waiting_for && <p className="wk-muted">This step belongs to the {roleName(row.waiting_for)}.</p>}
        </>}
        {action.note && <p>{action.note(row)}</p>}
        <Fields form={form} fields={action.decision ? [reason("Comments")] : action.fields || []} />
      </FieldScope>
    </Form>
  </Modal>;
}

function reserved(result: { reserved: unknown[]; short: Array<{ part: string; quantity: number }>; requisition_id: number | null }) {
  const held = `${result.reserved.length} item${result.reserved.length === 1 ? "" : "s"} reserved`;
  return result.short.length ? `${held}. A requisition was raised for ${result.short.map((item) => `${item.quantity} × ${item.part}`).join(", ")}` : held;
}
