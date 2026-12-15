import { useState } from "react";
import { Alert, Button, Form, Input, Modal, Select, Space } from "antd";
import { CalendarOutlined, LinkOutlined } from "@ant-design/icons";
import { erp, type ErpRow } from "../api/erp";
import { useErp, useSubmit, useWorkspace } from "./context";
import { day, today } from "./format";
import { ActionButtons } from "./actions";
import { canCreate } from "./modules";
import { DataTable, Loaded, Panel, Status } from "./ui";

const FLOW: Record<string, { steps: string[]; tip: (row: ErpRow) => string }> = {
  leads: { steps: ["Lead", "Qualified", "Surveyed", "Quoted"], tip: row => row.stage === "Lost" ? "This opportunity is lost. Reopen it with Change stage if the customer returns." : row.stage === "Quoted" ? "Open the linked quotation to continue approvals and contract acceptance." : "Record the site survey, qualify the requirement and create a margin-checked quotation." },
  quotations: { steps: ["Prepared", "Under review", "Approved", "Contracted"], tip: row => row.status === "Approved" ? "Attach the signed acceptance, then create the contract from this quotation." : row.status === "Rejected" ? "Review the rejection reason and prepare a new quotation version." : "An independent reviewer must approve the quotation before a contract is created." },
  contracts: { steps: ["Signed contract", "Active execution", "Closed"], tip: row => row.status === "Active" ? "Set the scope and SLA, reserve the quoted items, then create the project work order." : "This contract is closed. Open its projects and invoices to review the history." },
  projects: { steps: ["Not Attended", "In Progress", "Completed"], tip: row => row.status === "Not Attended" ? "Assign the site roster and clear safety permits before starting." : row.status === "In Progress" ? "Complete field checks, commissioning, stock reconciliation and client sign-off." : "Review milestones, invoice accepted work and complete financial sign-off." },
  requisitions: { steps: ["RFQ", "Pending approval", "Approved"], tip: row => row.status === "RFQ" ? "Collect supplier quotations and select an offer from the comparison." : row.status === "Approved" ? "Open the purchase order, receive the goods and match the supplier invoice." : "The purchase order must pass the independent approval chain before receiving." },
  invoices: { steps: ["Issued", "Partly paid", "Paid"], tip: () => "Record receipts against this invoice. Credits and payments remain linked to the original document." },
  "supplier-bills": { steps: ["Matched", "Payment Authorized", "Paid"], tip: row => row.status === "Paid" ? "Payment is recorded. The source order and goods received remain available for audit." : "Check the three-way match and obtain payment authorization before recording settlement." },
};

export function DocumentFlow({ kind, row }: { kind: string; row: ErpRow }) {
  const spec = FLOW[kind];
  const query = useErp<any>(spec ? `connections/${kind}/${row.id}` : null);
  const { open, go, key, create, role } = useWorkspace();
  const [selected, setSelected] = useState<string>();
  if (!spec) return null;
  const groups = query.data?.connections || [];
  const count = (type: string) => groups.find((group: any) => group.kind === type)?.count || 0;
  let current = kind === "leads" ? spec.steps.indexOf(row.stage) : kind === "quotations" ? count("contracts") ? 3 : row.status === "Approved" ? 2 : 1 : kind === "contracts" ? row.status === "Closed" ? 2 : count("projects") ? 1 : 0 : kind === "projects" ? spec.steps.indexOf(row.status || "") : kind === "requisitions" ? row.status === "RFQ" ? 0 : row.status === "Approved" ? 2 : 1 : kind === "invoices" ? row.status === "Paid" ? 2 : row.status === "Partly paid" ? 1 : 0 : row.status === "Paid" ? 2 : row.status === "Payment Authorized" ? 1 : 0;
  const exception = row.stage === "Lost" || row.status === "Rejected";
  if (exception) current = -1;
  const chosen = groups.find((group: any) => group.kind === selected);
  return <section className="wk-document-flow" aria-label="Document workflow">
    <div className="wk-workflow-top"><strong>Workflow</strong><Status value={row.status || row.stage} /></div>
    <ol className="wk-workflow-steps">{spec.steps.map((step, index) => <li key={step} className={index === current ? "is-current" : current > index ? "is-done" : ""} aria-current={index === current ? "step" : undefined}><span>{index + 1}</span>{step}</li>)}</ol>
    <p>{spec.tip(row)}</p>{exception && row.lost_reason && <Alert type="warning" message={row.lost_reason} showIcon />}
    <div className="wk-connections" aria-label="Related documents">{groups.map((group: any) => <button type="button" key={group.kind} disabled={!group.count} aria-pressed={selected === group.kind} onClick={() => setSelected(selected === group.kind ? undefined : group.kind)}><b>{group.count}</b><span>{group.label}</span><LinkOutlined aria-hidden /></button>)}</div>
    {query.error && <Button size="small" onClick={() => void query.refetch()}>Reload document links</Button>}
    {chosen && <Panel title={chosen.label}><Space wrap>{chosen.records.map((record: any) => <Button key={record.id} onClick={() => chosen.kind === "purchase-orders" ? go(`purchase-orders?q=${record.id}`) : open(chosen.kind, record.id, record.workspace)}>{record.document_no || record.title}{record.status ? ` ? ${record.status}` : ""}</Button>)}</Space>{chosen.count > chosen.records.length && <p className="wk-muted">Showing the latest {chosen.records.length} of {chosen.count} records.</p>}</Panel>}
    {kind === "leads" && row.stage !== "Lost" && canCreate(role, "leads") && <FollowUpScheduler row={row} />}
    {kind === "quotations" && row.status === "Approved" && !count("contracts") && canCreate(role, "contracts") && <Button type="primary" onClick={() => create("contracts", { quotation_id: row.id })}>Continue to signed contract</Button>}
    {kind === "contracts" && row.status === "Active" && canCreate(role, "projects") && <Button type="primary" onClick={() => create("projects", { contract_id: row.id, title: row.title })}>Continue to project work order</Button>}
  </section>;
}

function FollowUpScheduler({ row }: { row: ErpRow }) {
  const [show, setShow] = useState(false);
  const [form] = Form.useForm();
  const { context } = useWorkspace();
  const { busy, run } = useSubmit();
  const people = useErp<Array<{ id: number; name: string }>>(show ? "sales-assignees" : null, { region: row.region });
  return <><Space wrap><Button icon={<CalendarOutlined />} onClick={() => { form.setFieldsValue({ assigned_to: context?.user.id, due_on: row.follow_up_on && row.follow_up_on >= today() ? row.follow_up_on : today(), note: "" }); setShow(true); }}>Schedule follow-up</Button>{row.follow_up_on && <span className="wk-muted">Next contact: {day(row.follow_up_on)}</span>}</Space>
    <Modal title="Schedule opportunity follow-up" open={show} onCancel={() => setShow(false)} confirmLoading={busy} okText="Schedule follow-up" onOk={async () => { const values = await form.validateFields().catch(() => undefined); if (values && await run(() => erp.post(`leads/${row.id}/follow-up`, values), "Follow-up scheduled")) setShow(false); }}>
      <Form form={form} layout="vertical"><Form.Item name="assigned_to" label="Responsible colleague" rules={[{ required: true }]}><Select aria-label="Responsible colleague" loading={people.isFetching} options={people.data?.map(person => ({ value: person.id, label: person.name }))} /></Form.Item>
        <Form.Item name="due_on" label="Next contact date" rules={[{ required: true }]}><Input type="date" min={today()} aria-label="Next contact date" /></Form.Item><Form.Item name="note" label="Next action" rules={[{ required: true, whitespace: true }]}><Input.TextArea aria-label="Next action" maxLength={2000} /></Form.Item></Form>
    </Modal></>;
}
