import { roleMatches } from "../utils/roles";
/** What each module shows and asks for. The API enforces the same rules; this
 * file decides only which controls are worth offering. */
export type ColumnKind = "text" | "ref" | "money" | "number" | "percent" | "date" | "time" | "status" | "flag";
export type Column = { key: string; label: string; kind?: ColumnKind };
export type Source = {
  kind: string;
  params?: Record<string, string>;
  /** Query parameter -> form field that narrows the choices. "@field.key" reads
   * a detail of the option chosen in another field, such as its region. */
  from?: Record<string, string>;
};
export type Choice = { value: string | number | boolean; label: string };
export type Field = {
  name: string;
  label: string;
  type?: "text" | "number" | "money" | "decimal" | "date" | "datetime" | "area" | "select" | "pick" | "check" | "document" | "signature" | "password" | "region";
  source?: Source;
  options?: Array<string | Choice>;
  multiple?: boolean;
  optional?: boolean;
  min?: number;
  max?: number;
  help?: string;
  placeholder?: string;
  /** For documents: the record the file is stored against. */
  attachTo?: { kind: string; field: string };
  accept?: "image" | "any";
  show?: (values: Record<string, any>) => boolean;
  initial?: unknown;
};
export type Module = {
  label: string;
  one: string;
  columns: Column[];
  fields: Field[];
  writers: string[];
  lines?: { name: string; title: string; fields: Field[]; initial?: Record<string, unknown> };
  help?: string;
  print?: boolean;
  /** Opens a full page instead of the side panel. */
  page?: boolean;
  wide?: boolean;
};

const FINANCE = ["admin", "finance"];
const SALES = ["admin", "manager", "contracts", "regional_manager"];
const HR = ["admin", "hr_officer", "hr_manager"];
const PROJECTS = ["admin", "manager", "projects", "lead_technician", "technician"];
const LEADS = ["admin", "manager", "projects"];
export const ROLES = { FINANCE, SALES, HR, PROJECTS, LEADS, BUYERS: ["admin", "procurement"], STORES: ["admin", "store_manager"], YARD: ["admin", "yard"], SAFETY: ["admin", "hsseq"] };

const region: Column = { key: "region", label: "Region" };
const status: Column = { key: "status", label: "Status", kind: "status" };
const ref = (key: string, label: string): Column => ({ key, label, kind: "ref" });
const kes = (key: string, label: string): Column => ({ key, label, kind: "money" });
const on = (key: string, label: string): Column => ({ key, label, kind: "date" });

const regionField: Field = { name: "region", label: "Region", type: "region" };
const pick = (name: string, label: string, kind: string, source: Partial<Source> = {}, rest: Partial<Field> = {}): Field => ({ name, label, type: "pick", source: { kind, ...source }, ...rest });
const OPEN_PROJECTS = { status: "Not Attended,In Progress" };
const project = pick("project_id", "Project", "projects", { params: OPEN_PROJECTS });
const anyProject = (rest: Partial<Field> = {}) => pick("project_id", "Project", "projects", {}, rest);
const customer = pick("customer_id", "Customer", "customers");
const contract = pick("contract_id", "Contract", "contracts", { params: { status: "Active" } });
const technician = pick("technician_id", "Technician", "users", { params: { role: "technician" }, from: { region: "@project_id.region" } });
const employee = pick("employee_id", "Employee", "employees", { params: { status: "Active" } });
const part = pick("part_id", "Inventory item", "parts");
const amount: Field = { name: "amount", label: "Amount (KES)", type: "money", min: 0.01 };
const title: Field = { name: "title", label: "Title" };
const risk = ["Low", "Medium", "High"];
const year = new Date().getFullYear();

export const MODULES: Record<string, Module> = {
  leads: {
    label: "Opportunities", one: "opportunity", writers: SALES,
    columns: [{ key: "title", label: "Opportunity" }, ref("customer_id", "Customer"), region, kes("estimated_value", "Estimated value"), on("follow_up_on", "Follow up"), status],
    fields: [regionField, customer, { ...title, placeholder: "Station pump replacement, Nyali" }, { name: "estimated_value", label: "Estimated value (KES)", type: "money", min: 0, optional: true },
      { name: "follow_up_on", label: "Next follow-up", type: "date", optional: true }, { name: "survey_notes", label: "Notes", type: "area", optional: true }],
    help: "Every quotation starts from an opportunity.",
  },
  "site-surveys": {
    label: "Site surveys", one: "site survey", writers: [...SALES, "projects"],
    columns: [ref("lead_id", "Opportunity"), ref("site_id", "Site"), region, on("surveyed_on", "Surveyed"), { key: "flow_m3h", label: "Flow (m³/h)", kind: "number" }, { key: "head_m", label: "Head (m)", kind: "number" }],
    fields: [pick("lead_id", "Opportunity", "leads", { params: { status: "Lead,Qualified,Surveyed" } }), pick("site_id", "Customer site", "customer-sites", { from: { customer_id: "@lead_id.customer_id" } }, { optional: true }),
      { name: "surveyed_on", label: "Survey date", type: "date" }, { name: "water_source", label: "Water source", optional: true, placeholder: "Borehole, 120 m" },
      { name: "flow_m3h", label: "Required flow (m³/h)", type: "money", min: 0, optional: true }, { name: "head_m", label: "Total head (m)", type: "money", min: 0, optional: true },
      { name: "power_supply", label: "Power supply", optional: true, placeholder: "Three phase, 415 V" }, { name: "conditions", label: "Site conditions", type: "area" }, { name: "recommendations", label: "Recommendation", type: "area" }],
    help: "Recording a survey moves the opportunity to Surveyed. Add photographs to the saved survey.",
  },
  quotations: {
    label: "Quotations", one: "quotation", writers: SALES, print: true, wide: true,
    columns: [{ key: "title", label: "Quotation" }, ref("customer_id", "Customer"), region, kes("total", "Total"), on("valid_until", "Valid until"), status],
    fields: [pick("lead_id", "Opportunity", "leads", { params: { status: "Lead,Qualified,Surveyed,Quoted" } }), { name: "valid_until", label: "Valid until", type: "date", optional: true, help: "Left empty, the standard validity period applies." }],
    help: "Someone other than the author approves every quotation. Margin, discount, credit and stock exceptions are shown to the approver.",
  },
  contracts: {
    label: "Contracts", one: "contract", writers: SALES, page: true,
    columns: [{ key: "title", label: "Contract" }, ref("customer_id", "Customer"), region, { key: "site", label: "Site" }, kes("value", "Value"), status],
    fields: [pick("quotation_id", "Approved quotation", "quotations", { params: { status: "Approved" } }), { name: "site", label: "Site location" },
      { name: "signed_document_id", label: "Signed agreement", type: "document", attachTo: { kind: "quotations", field: "quotation_id" } }],
  },
  "contract-terms": {
    label: "Contract scope and SLA", one: "contract terms", writers: SALES,
    columns: [ref("contract_id", "Contract"), region, on("starts_on", "Starts"), on("ends_on", "Ends"), { key: "response_hours", label: "Response (hours)", kind: "number" }],
    fields: [contract, { name: "scope_text", label: "Scope of work", type: "area" }, { name: "starts_on", label: "Start date", type: "date" }, { name: "ends_on", label: "End date", type: "date" },
      { name: "response_hours", label: "SLA response (hours)", type: "number", min: 1, max: 8760 },
      pick("site_ids", "Sites covered", "customer-sites", { from: { customer_id: "@contract_id.customer_id" } }, { multiple: true, help: "Add the customer's sites first if the list is empty." })],
  },
  amendments: {
    label: "Contract amendments", one: "amendment", writers: SALES,
    columns: [ref("contract_id", "Contract"), region, kes("revised_value", "Revised value"), on("ends_on", "Revised end"), status],
    fields: [contract, { name: "revised_value", label: "Revised contract value (KES)", type: "money", min: 0.01 }, { name: "scope_text", label: "Revised scope", type: "area" }, { name: "ends_on", label: "Revised end date", type: "date" },
      { name: "reason", label: "Reason", type: "area" }, { name: "signed_document_id", label: "Signed amendment", type: "document", attachTo: { kind: "contracts", field: "contract_id" } }],
    help: "The contract changes only after the amendment is approved.",
  },
  "contract-bom": {
    label: "Contract stock reservations", one: "reservation", writers: [...SALES, "store_manager", "projects"],
    columns: [ref("contract_id", "Contract"), ref("part_id", "Item"), region, { key: "quantity", label: "Reserved", kind: "number" }, { key: "consumed_quantity", label: "Issued", kind: "number" }, status],
    fields: [contract, part, { name: "quantity", label: "Quantity", type: "number", min: 1 }],
    help: "Reserved stock is held for the contract and is used first when its project's stock request is issued.",
  },
  contacts: {
    label: "Customer contacts", one: "contact", writers: SALES,
    columns: [{ key: "name", label: "Name" }, ref("customer_id", "Customer"), region, { key: "position", label: "Position" }, { key: "phone", label: "Phone" }, { key: "email", label: "Email" }],
    fields: [regionField, customer, { name: "name", label: "Name" }, { name: "position", label: "Position", optional: true }, { name: "phone", label: "Phone", optional: true }, { name: "email", label: "Email", optional: true }],
  },
  "customer-sites": {
    label: "Customer sites", one: "site", writers: SALES,
    columns: [{ key: "name", label: "Site" }, ref("customer_id", "Customer"), region, ref("contact_id", "Contact"), { key: "address", label: "Address" }],
    fields: [regionField, customer, { name: "name", label: "Site name" }, { name: "address", label: "Address", type: "area" }, pick("contact_id", "Site contact", "contacts", { from: { customer_id: "customer_id", region: "region" } }, { optional: true })],
  },
  accounts: {
    label: "Customer credit accounts", one: "credit account", writers: FINANCE,
    columns: [ref("customer_id", "Customer"), region, kes("credit_limit", "Credit limit")],
    fields: [regionField, customer, { name: "credit_limit", label: "Credit limit (KES)", type: "money", min: 0 }],
    help: "Credit is controlled separately in each region. Quotations above the limit are flagged to the approver.",
  },
  projects: {
    label: "Projects", one: "project", writers: ["admin", "manager", "projects", "contracts", "regional_manager"], page: true,
    columns: [{ key: "title", label: "Project" }, ref("contract_id", "Contract"), region, on("scheduled_start", "Scheduled start"), on("completed_at", "Completed"), status],
    fields: [contract, title, { name: "scheduled_start", label: "Scheduled start", type: "datetime" }, { name: "allowance_budget", label: "Per diem budget (KES)", type: "money", min: 0 }],
    help: "Each project has a linked job, so stock issued to the job is costed to the project.",
  },
  attendance: {
    label: "Site attendance", one: "attendance entry", writers: PROJECTS,
    columns: [ref("technician_id", "Technician"), ref("project_id", "Project"), region, on("attended_on", "Date"), status],
    fields: [project, technician, { name: "attended_on", label: "Site date", type: "date" }, { name: "status", label: "Attendance", type: "select", options: ["Attended", "Not Attended", "Reassigned"] }],
    help: "Use Not Attended to place a technician on the project before work starts. This is project attendance, not office clock-in.",
  },
  checklist: {
    label: "Field checklist", one: "check", writers: LEADS,
    columns: [{ key: "title", label: "Check" }, ref("project_id", "Project"), region, ref("checked_by", "Checked by"), status],
    fields: [project, { name: "titles", label: "Checks, one per line", type: "area", placeholder: "Pump base level and grouted\nMotor rotation confirmed" }],
    help: "Every check must pass, or be marked not applicable, before the project can be completed.",
  },
  commissioning: {
    label: "Commissioning tests", one: "commissioning test", writers: LEADS,
    columns: [{ key: "name", label: "Test" }, ref("project_id", "Project"), { key: "minimum", label: "Minimum", kind: "number" }, { key: "maximum", label: "Maximum", kind: "number" }, { key: "measured", label: "Measured", kind: "number" }, { key: "unit", label: "Unit" }, status],
    fields: [project, { name: "name", label: "Test", placeholder: "Discharge pressure" }, { name: "unit", label: "Unit", placeholder: "bar" }, { name: "minimum", label: "Lowest acceptable", type: "decimal" }, { name: "maximum", label: "Highest acceptable", type: "decimal" }],
    help: "Every test must pass before the project can be completed.",
  },
  permits: {
    label: "Permits to work", one: "permit to work", writers: [...PROJECTS, "hsseq"], print: true, wide: true,
    columns: [ref("technician_id", "Technician"), ref("project_id", "Project"), region, { key: "valid_from", label: "Valid from", kind: "time" }, { key: "valid_until", label: "Valid until", kind: "time" }, status],
    fields: [project, technician, { name: "valid_from", label: "Valid from", type: "datetime" }, { name: "valid_until", label: "Valid until", type: "datetime" },
      { name: "photo_id", label: "Full-attire photograph", type: "document", accept: "image", attachTo: { kind: "projects", field: "project_id" }, help: "Show the technician wearing boots, protective garments, helmet and gloves." }],
    lines: {
      name: "jra", title: "Job risk analysis", initial: { pre_risk: "Medium", post_risk: "Low" },
      fields: [{ name: "task", label: "Task step" }, { name: "hazard", label: "Hazard" }, { name: "controls", label: "Control measures" }, { name: "pre_risk", label: "Risk before", type: "select", options: risk }, { name: "post_risk", label: "Risk after", type: "select", options: risk }],
    },
    help: "An HSSEQ officer who did not submit the permit reviews it.",
  },
  incidents: {
    label: "Safety incidents", one: "incident", writers: [...PROJECTS, "hsseq"],
    columns: [{ key: "description", label: "Incident" }, ref("project_id", "Project"), region, { key: "severity", label: "Severity" }, on("occurred_on", "Date"), status],
    fields: [anyProject(), { name: "severity", label: "Severity", type: "select", options: risk, initial: "Medium" }, { name: "occurred_on", label: "Date", type: "date" }, { name: "description", label: "What happened", type: "area" }, { name: "corrective_action", label: "Corrective action", type: "area" }],
  },
  "gate-passes": {
    label: "Yard gate passes", one: "gate pass", writers: ["admin", "yard", "store_manager"], print: true, page: true,
    columns: [{ key: "vehicle", label: "Vehicle" }, { key: "driver_id", label: "Driver" }, ref("permit_id", "Permit"), region, { key: "released_at", label: "Released", kind: "time" }, status],
    fields: [pick("permit_id", "Approved permit", "permits", { params: { status: "Approved" } }), { name: "vehicle", label: "Vehicle registration", placeholder: "KDA 123A" }, { name: "driver_id", label: "Driver name and ID number" }, { name: "load_reference", label: "Load description", type: "area" }],
    help: "Loads leave Kiambu (Juja) only on a released gate pass.",
  },
  "gate-exceptions": {
    label: "Dispatch exceptions", one: "dispatch exception", writers: [],
    columns: [{ key: "category", label: "Exception" }, ref("gate_pass_id", "Gate pass"), region, { key: "description", label: "Details" }, status], fields: [],
    help: "Raised on a gate pass. An open exception stops the release.",
  },
  "spares-policies": {
    label: "Regional spares", one: "spares policy", writers: ["admin", "store_manager"],
    columns: [ref("part_id", "Item"), region, ref("location_id", "Store"), { key: "on_hand", label: "On hand", kind: "number" }, { key: "threshold", label: "Reorder at", kind: "number" }, { key: "target", label: "Target", kind: "number" }, status],
    fields: [regionField, part, pick("location_id", "Regional store", "locations"), { name: "threshold", label: "Reorder at or below", type: "number", min: 0 }, { name: "target", label: "Target quantity", type: "number", min: 1 }],
    help: "When stock falls to the reorder level, one Juja dispatch is raised automatically.",
  },
  dispatches: {
    label: "Juja dispatches", one: "dispatch", writers: [],
    columns: [ref("policy_id", "Item and store"), region, { key: "quantity", label: "Quantity", kind: "number" }, { key: "created_at", label: "Raised", kind: "date" }, status], fields: [],
    help: "Raised automatically when regional spares run low. A gate pass releases the load and moves the stock.",
  },
  requisitions: {
    label: "Purchase requisitions", one: "requisition", writers: ["admin", "procurement", "store_manager", "projects"], wide: true,
    columns: [{ key: "title", label: "Requisition" }, ref("project_id", "Project"), region, { key: "created_at", label: "Raised", kind: "date" }, status],
    fields: [regionField, title, pick("project_id", "Project", "projects", { params: OPEN_PROJECTS, from: { region: "region" } }, { optional: true })],
    lines: { name: "lines", title: "Items needed", fields: [part, { name: "quantity", label: "Quantity", type: "number", min: 1 }] },
    help: "Record supplier offers, compare them, then create the purchase order for approval.",
  },
  "vendor-quotes": {
    label: "Supplier offers", one: "supplier offer", writers: ["admin", "procurement"], wide: true,
    columns: [ref("supplier_id", "Supplier"), ref("requisition_id", "Requisition"), region, kes("total", "Total"), { key: "delivery_days", label: "Lead time (days)", kind: "number" }],
    fields: [pick("requisition_id", "Requisition", "requisitions", { params: { status: "RFQ" } }), pick("supplier_id", "Supplier", "suppliers"), { name: "delivery_days", label: "Delivery lead time (days)", type: "number", min: 0 }, { name: "notes", label: "Terms and notes", type: "area", optional: true }],
    help: "A supplier prices every item on the requisition.",
  },
  milestones: {
    label: "Billing milestones", one: "milestone", writers: ["admin", "finance", "manager", "projects"],
    columns: [{ key: "title", label: "Milestone" }, ref("project_id", "Project"), region, kes("amount", "Amount"), on("due_on", "Planned"), status],
    fields: [anyProject(), title, { ...amount, label: "Amount before tax (KES)" }, { name: "due_on", label: "Planned date", type: "date", optional: true }],
  },
  invoices: {
    label: "Customer invoices", one: "invoice", writers: FINANCE, print: true,
    columns: [ref("customer_id", "Customer"), ref("milestone_id", "Milestone"), region, kes("total", "Total"), kes("outstanding", "Outstanding"), on("due_on", "Due"), status],
    fields: [pick("milestone_id", "Completed milestone", "milestones", { params: { status: "Ready to invoice" } }), { name: "due_on", label: "Payment due", type: "date" }, { name: "tax_rate", label: "Tax rate (%)", type: "money", min: 0, max: 100, optional: true, help: "Left empty, the default rate in ERP settings applies." }],
  },
  receipts: {
    label: "Payments received", one: "receipt", writers: FINANCE, print: true,
    columns: [{ key: "reference", label: "Reference" }, ref("invoice_id", "Invoice"), region, kes("amount", "Amount"), on("received_on", "Received")],
    fields: [pick("invoice_id", "Invoice", "invoices", { params: { status: "Unpaid" } }), { ...amount, label: "Amount received (KES)" }, { name: "reference", label: "Payment reference", placeholder: "Bank or M-Pesa reference" }, { name: "received_on", label: "Date received", type: "date" }],
    help: "Records a payment that has already arrived. It does not collect money.",
  },
  "credit-notes": {
    label: "Credit notes", one: "credit note", writers: FINANCE, print: true,
    columns: [ref("invoice_id", "Invoice"), region, kes("amount", "Amount"), { key: "reason", label: "Reason" }, { key: "created_at", label: "Issued", kind: "date" }],
    fields: [pick("invoice_id", "Invoice", "invoices", { params: { status: "Unpaid" } }), { ...amount, label: "Amount including tax (KES)" }, { name: "reason", label: "Reason", type: "area" }],
  },
  expenses: {
    label: "Expense claims", one: "expense claim", writers: [...FINANCE, ...PROJECTS, "hr_officer", "hr_manager"],
    columns: [{ key: "category", label: "Category" }, ref("project_id", "Project"), ref("cost_centre_id", "Cost centre"), region, kes("amount", "Amount"), on("incurred_on", "Spent on"), status],
    fields: [
      { name: "charge", label: "Charge to", type: "select", options: [{ value: "project", label: "A project" }, { value: "department", label: "A department's cost centre" }], initial: "project" },
      anyProject({ show: (v) => v.charge !== "department" }), pick("cost_centre_id", "Cost centre", "cost-centres", { params: { scope: "department" } }, { show: (v) => v.charge === "department" }),
      { name: "category", label: "Category", placeholder: "Fuel, accommodation, tools" }, amount, { name: "incurred_on", label: "Date spent", type: "date", optional: true }, { name: "description", label: "What it was for", type: "area" }],
    help: "Attach the receipt to the saved claim. A claim above the remaining budget goes to the Managing Director.",
  },
  "supplier-bills": {
    label: "Supplier invoices", one: "supplier invoice", writers: FINANCE,
    columns: [{ key: "reference", label: "Reference" }, ref("supplier_id", "Supplier"), ref("purchase_order_id", "Purchase order"), region, kes("total", "Total"), on("paid_on", "Paid"), status],
    fields: [], help: "Enter supplier invoices from Purchase orders, where they are matched to the order and the goods received.",
  },
  "cost-centres": {
    label: "Cost centres and budgets", one: "cost centre", writers: FINANCE,
    columns: [{ key: "name", label: "Cost centre" }, ref("project_id", "Project"), { key: "department", label: "Department" }, region, { key: "fiscal_year", label: "Year" }, kes("budget", "Budget")],
    fields: [
      { name: "charge", label: "Budget for", type: "select", options: [{ value: "project", label: "A project" }, { value: "department", label: "A department" }], initial: "project" },
      anyProject({ show: (v) => v.charge !== "department" }), { name: "department", label: "Department", show: (v) => v.charge === "department" }, { ...regionField, show: (v) => v.charge === "department" },
      { name: "fiscal_year", label: "Year", type: "number", min: 2020, max: 2100, show: (v) => v.charge === "department", initial: year },
      { name: "name", label: "Cost centre name" }, { name: "budget", label: "Budget (KES)", type: "money", min: 0 }],
  },
  employees: {
    label: "Employees", one: "employee", writers: HR,
    columns: [{ key: "name", label: "Name" }, { key: "job_title", label: "Job title" }, region, { key: "leave_balance", label: "Leave balance (days)", kind: "number" }, status],
    fields: [regionField, pick("user_id", "User account", "users", { from: { region: "region" } }), { name: "name", label: "Full name" }, { name: "job_title", label: "Job title", optional: true }, { name: "emergency_contact", label: "Emergency contact", type: "area" }, { name: "leave_balance", label: "Opening leave balance (days)", type: "money", min: 0, max: 365 }],
    help: "No payroll or clock-in data is kept here.",
  },
  certifications: {
    label: "Certifications", one: "certification", writers: HR,
    columns: [{ key: "title", label: "Certificate" }, ref("employee_id", "Employee"), region, on("expires_on", "Expires"), status],
    fields: [employee, { name: "title", label: "Certificate", placeholder: "Working at height" }, { name: "expires_on", label: "Expiry date", type: "date" }],
  },
  "hr-requests": {
    label: "Leave and per diem", one: "request", writers: HR,
    columns: [ref("employee_id", "Employee"), { key: "kind", label: "Type" }, ref("project_id", "Project"), region, { key: "amount", label: "Days or KES", kind: "number" }, on("starts_on", "From"), on("ends_on", "To"), status],
    fields: [employee, { name: "kind", label: "Type", type: "select", options: ["Leave", "Per Diem"], initial: "Leave" },
      anyProject({ show: (v) => v.kind === "Per Diem" }), { name: "starts_on", label: "From", type: "date" }, { name: "ends_on", label: "To", type: "date" }, { name: "amount", label: "Leave days, or per diem in KES", type: "money", min: 0.01 }, { name: "reason", label: "Reason", type: "area" }],
    help: "A different HR manager decides each request. Per diem is limited by the project's allowance budget.",
  },
  "leave-allocations": {
    label: "Leave allocations", one: "leave allocation", writers: ["admin", "hr_manager"],
    columns: [ref("employee_id", "Employee"), region, { key: "year", label: "Year" }, { key: "days", label: "Days", kind: "number" }, { key: "reason", label: "Reason" }],
    fields: [employee, { name: "year", label: "Year", type: "number", min: 2020, max: 2100, initial: year }, { name: "days", label: "Days", type: "money", min: 0.01, max: 365 }, { name: "reason", label: "Reason", type: "area" }],
  },
  "perdiem-payments": {
    label: "Per diem payments", one: "per diem payment", writers: FINANCE,
    columns: [ref("hr_request_id", "Request"), ref("project_id", "Project"), region, kes("amount", "Amount"), { key: "reference", label: "Reference" }, on("paid_on", "Paid")],
    fields: [pick("hr_request_id", "Approved per diem", "hr-requests", { params: { status: "Approved", scope: "unpaid-perdiem" } }), { name: "reference", label: "Payment reference" }, { name: "paid_on", label: "Date paid", type: "date" }],
    help: "Records a payment already made. It does not send money.",
  },
  closures: {
    label: "Financial completion reports", one: "completion report", writers: [], print: true,
    columns: [ref("project_id", "Project"), region, ref("signed_by", "Signed by"), { key: "created_at", label: "Signed", kind: "time" }], fields: [],
    help: "Created when HR signs off a completed project. The figures are permanent.",
  },
  assets: {
    label: "Installed assets", one: "installed asset", writers: LEADS,
    columns: [{ key: "serial_number", label: "Serial number" }, ref("part_id", "Item"), ref("project_id", "Project"), region, on("warranty_until", "Warranty until"), on("amc_until", "AMC until"), status],
    fields: [anyProject(), part, { name: "serial_number", label: "Serial number" }, { name: "warranty_until", label: "Warranty until", type: "date" }, { name: "amc_until", label: "AMC until", type: "date", optional: true }, { name: "next_service_on", label: "Next service", type: "date" }],
  },
  "service-plans": {
    label: "AMC service plans", one: "service plan", writers: LEADS,
    columns: [ref("asset_id", "Asset"), region, { key: "interval_days", label: "Every (days)", kind: "number" }, { key: "response_hours", label: "Response (hours)", kind: "number" }, on("next_due", "Next due"), status],
    fields: [pick("asset_id", "Installed asset", "assets"), { name: "interval_days", label: "Service every (days)", type: "number", min: 1, max: 3650 }, { name: "response_hours", label: "SLA response (hours)", type: "number", min: 1, max: 8760 }, { name: "next_due", label: "First service", type: "date" }],
  },
  "service-visits": {
    label: "Service visits", one: "service visit", writers: [],
    columns: [ref("asset_id", "Asset"), region, on("due_on", "Due"), on("completed_on", "Completed"), status], fields: [],
    help: "Completing a visit schedules the next one while the AMC is valid.",
  },
  "service-tickets": {
    label: "Service tickets", one: "service ticket", writers: [...SALES, ...PROJECTS],
    columns: [{ key: "description", label: "Request" }, ref("asset_id", "Asset"), region, { key: "priority", label: "Priority" }, ref("assigned_to", "Assigned to"), { key: "due_at", label: "Respond by", kind: "time" }, status],
    fields: [pick("asset_id", "Installed asset", "assets"), { name: "priority", label: "Priority", type: "select", options: ["Low", "Normal", "High", "Urgent"], initial: "Normal" }, { name: "description", label: "What is needed", type: "area" }],
  },
};

export const CUSTOMER_FIELDS: Field[] = [regionField, { name: "name", label: "Company name" }, { name: "contact_name", label: "Main contact" }, { name: "phone", label: "Phone", optional: true }, { name: "email", label: "Email", optional: true }, { name: "address", label: "Address", type: "area", optional: true }];

export const canCreate = (role: string, kind: string) => Boolean(roleMatches(role, MODULES[kind]?.writers || []) && MODULES[kind].fields.length);
