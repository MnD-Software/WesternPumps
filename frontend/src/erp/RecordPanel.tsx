import { useState } from "react";
import { Button, Drawer, Form, Grid, Input, Popconfirm, Space, Tabs, Timeline } from "antd";
import { FilePdfOutlined } from "@ant-design/icons";
import { erp, type ErpRow } from "../api/erp";
import { ActionButtons } from "./actions";
import { DocumentFlow } from "./DocumentFlow";
import { useErp, useSubmit, useWorkspace } from "./context";
import { Fields, FieldScope, UploadButton } from "./fields";
import { day, EMPTY, money, number, pretty, roleName, time } from "./format";
import { MODULES, type Column, type Field } from "./modules";
import { DataTable, Empty, Facts, InPanel, Loaded, nameOf, PANEL_WIDTH, PdfFrame, PdfPreview, Status, usePreviewWidth, Value, type PdfSource } from "./ui";

const HIDDEN = new Set(["id", "tenant_id", "region", "status", "labels", "document_no", "created_by", "created_at", "updated_at", "can_decide", "can_attach", "waiting_for", "stage", "result", "open_key", "warehouse_id",
  "lines", "jra", "ppe", "snapshot", "checklist_passed", "commissioning_passed", "stock_reconciled", "reservation_id", "approval_reason", "active", "contacts", "completed", "kind_label", "closed", "customer"]);
const MONEY = /^(amount|total|subtotal|tax|value|revised_value|cost_total|credit_limit|budget|allowance_budget|estimated_value|outstanding)$/;
const DETAIL_LABELS: Record<string, string> = { photo_id: "Attire photograph", jra_signed: "JRA accepted", signoff_document_id: "Sign-off document", signed_document_id: "Signed document", consumed_quantity: "Quantity issued", driver_id: "Driver", flow_m3h: "Flow (m³/h)", head_m: "Head (m)", scope_text: "Scope", approved_by: "Decided by", job_id: "Linked job" };

/** Chooses a format for fields that have no column of their own. */
function guess(key: string, row: ErpRow): Column {
  const label = DETAIL_LABELS[key] || pretty(key);
  const value = row[key];
  if (row.labels?.[key]) return { key, label, kind: "ref" };
  if (MONEY.test(key)) return { key, label: `${label} (KES)`, kind: "money" };
  if (typeof value === "boolean") return { key, label, kind: "flag" };
  if (/(_on|_until|_due|_from)$/.test(key) && String(value).length === 10) return { key, label, kind: "date" };
  if (/(_at|_start|_from|_until)$/.test(key)) return { key, label, kind: "time" };
  return { key, label };
}

const LINE_COLUMNS: Record<string, Column[]> = {
  quotations: [{ key: "description", label: "Item" }, { key: "quantity", label: "Quantity", kind: "number" }, { key: "unit_cost", label: "Unit cost", kind: "money" }, { key: "unit_price", label: "Price", kind: "money" }, { key: "discount", label: "Discount", kind: "percent" }, { key: "line_total", label: "Total", kind: "money" }],
  requisitions: [{ key: "part", label: "Item" }, { key: "quantity", label: "Quantity", kind: "number" }],
  "vendor-quotes": [{ key: "part", label: "Item" }, { key: "unit_cost", label: "Unit price", kind: "money" }],
  "supplier-bills": [{ key: "part", label: "Item" }, { key: "quantity", label: "Quantity billed", kind: "number" }, { key: "unit_cost", label: "Unit cost", kind: "money" }],
};
const JRA: Column[] = [{ key: "task", label: "Task step" }, { key: "hazard", label: "Hazard" }, { key: "controls", label: "Control measures" }, { key: "pre_risk", label: "Before" }, { key: "post_risk", label: "After" }];

export function RecordDetails({ kind, row }: { kind: string; row: ErpRow }) {
  const module = MODULES[kind];
  const shown = (module?.columns || []).filter((column) => column.key !== "status" && column.key !== "region" && (row[column.key] ?? null) !== null && row[column.key] !== "");
  const seen = new Set(shown.map((column) => column.key));
  const rest = Object.keys(row).filter((key) => !seen.has(key) && !HIDDEN.has(key) && row[key] !== null && row[key] !== "" && !(Array.isArray(row[key]) && !row.labels?.[key])).map((key) => guess(key, row));
  const margin = kind === "quotations" && row.cost_total !== undefined && Number(row.total) > 0 ? ((Number(row.total) - Number(row.cost_total)) / Number(row.total)) * 100 : undefined;
  return <div className="wk-details">
    {row.approval_reason && <div className="wk-note wk-note--warn"><strong>For the approver</strong><p>{row.approval_reason}</p></div>}
    {row.waiting_for && <div className="wk-note"><strong>Waiting for</strong><p>{roleName(row.waiting_for)}</p></div>}
    <Facts items={[...shown, ...rest].map((column) => [column.label, <Value key={column.key} column={column} row={row} />] as [string, JSX.Element]).concat(margin === undefined ? [] : [["Margin", <span key="margin">{margin.toFixed(1)}%</span>]])} />
    {row.lines && LINE_COLUMNS[kind] && <><h3>Lines</h3><DataTable columns={LINE_COLUMNS[kind]} rows={row.lines} rowKey={(_, index) => index} /></>}
    {row.jra && <><h3>Job risk analysis</h3><DataTable columns={JRA} rows={row.jra} rowKey={(_, index) => index} /></>}
    {row.ppe && <><h3>Full attire</h3><p>{Object.entries(row.ppe).filter(([, worn]) => worn).map(([item]) => pretty(item)).join(", ")}</p></>}
    {row.photo_id && <><h3>Attire photograph</h3><PdfFrame source={{ title: "Attire photograph", path: `document/${row.photo_id}/preview`, filename: `attire-${row.id}` }} /></>}
    {row.snapshot && <><h3>Signed figures</h3><Facts items={Object.entries(row.snapshot).filter(([key]) => key !== "project_id").map(([key, value]) => [pretty(key), typeof value === "boolean" ? (value ? "Yes" : "No") : /^-?\d+\.\d\d$/.test(String(value)) ? money(value) : (value as any)])} /></>}
    <p className="wk-muted">Created {time(row.created_at)}</p>
  </div>;
}

export function Attachments({ kind, id, canAttach }: { kind: string; id: number; canAttach: boolean }) {
  const query = useErp<ErpRow[]>(`documents/${kind}/${id}`);
  const { run } = useSubmit();
  const [replacing, setReplacing] = useState<ErpRow>();
  const [preview, setPreview] = useState<PdfSource>();
  return <div>
    {canAttach && <Space wrap style={{ marginBottom: 14 }}>
      <UploadButton target={{ kind, id }} label={replacing ? `Upload the new version of ${replacing.filename}` : undefined} onUploaded={(saved) => {
        if (!replacing) return;
        void run(() => erp.post("document-versions", { document_id: saved.id, previous_document_id: replacing.id, reason: `Replaces ${replacing.filename}` }), "New version linked");
        setReplacing(undefined);
      }} />
      {replacing && <Button onClick={() => setReplacing(undefined)}>Cancel replacement</Button>}
      <span className="wk-muted">PDF, PNG, JPEG or WebP, up to 10 MB</span>
    </Space>}
    <Loaded query={query}>{(rows) => (rows.length ? <ul className="wk-files">{rows.map((file) => <li key={file.id} className={file.replaced_by ? "is-old" : undefined}>
      <div><strong>{file.filename}</strong><small>{file.replaced_by ? "Replaced version · " : ""}{file.labels?.created_by || "System"} · {time(file.created_at)} · {number(Math.max(1, Math.round(file.size / 1024)))} KB</small></div>
      <Space wrap><Button size="small" onClick={() => setPreview({ title: file.filename, path: `document/${file.id}/preview`, filename: file.filename })}>Preview</Button>{canAttach && !file.replaced_by && <Button size="small" onClick={() => setReplacing(file)}>Replace</Button>}</Space>
    </li>)}</ul> : <Empty>No files attached</Empty>)}</Loaded>
    <PdfPreview source={preview} onClose={() => setPreview(undefined)} />
  </div>;
}

const ACTION_WORDS: Record<string, string> = { create: "Created", decision: "Decision recorded", stage: "Stage changed", print: "Printed", upload: "File uploaded", financial_signoff: "Financial completion signed", scan_pick: "Serial picked", gate_scan: "Serial checked at the gate", start: "Started", complete: "Completed", comment: "Comment added" };
const asText = (value: unknown): string => (value === null || value === undefined || value === "" ? EMPTY : Array.isArray(value) ? value.map(asText).join(", ") : typeof value === "object" ? Object.entries(value as object).map(([key, item]) => `${pretty(key)}: ${asText(item)}`).join("; ") : String(value));

export function AuditEvents({ events, named }: { events: any[]; named?: boolean }) {
  if (!events.length) return <p className="wk-muted">No entries</p>;
  return <Timeline items={events.map((event) => ({ key: event.id, children: <div className="wk-event"><strong>{ACTION_WORDS[event.action] || pretty(event.action)}{named && ` · ${pretty(event.entity.replace(/^erp_/, "").replace(/s$/, ""))} #${event.entity_id}`}</strong><small>{event.by} · {time(event.at)}</small>
    {Object.keys(event.detail).length > 0 && <p>{Object.entries(event.detail).filter(([key]) => !["sha256", "entity", "entity_id"].includes(key)).map(([key, value]) => `${pretty(key)}: ${asText(value)}`).join(" · ")}</p>}</div> }))} />;
}

/** Who did what, in words, with the approval trail, comments and follow-ups. */
export function Activity({ kind, id, canAttach }: { kind: string; id: number; canAttach: boolean }) {
  const query = useErp<any>(`timeline/${kind}/${id}`);
  const { context } = useWorkspace();
  const { busy, run } = useSubmit();
  const [comment, setComment] = useState("");
  const [form] = Form.useForm();
  const follow: Field[] = [{ name: "assigned_to", label: "Assign to", type: "pick", source: { kind: "users" } }, { name: "due_on", label: "Due", type: "date" }, { name: "note", label: "What needs doing", type: "area" }];
  return <Loaded query={query}>{(data) => <div className="wk-activity">
    {data.approvals.length > 0 && <section><h3>Approvals</h3><ul className="wk-files">{data.approvals.map((item: any) => <li key={item.step}><div><strong>{item.by || roleName(item.role)}</strong><small>{roleName(item.role)} · {time(item.at)}</small><p>{item.reason}</p></div><Status value={item.approved ? "Approved" : "Rejected"} /></li>)}</ul>
      {data.waiting_for && <p className="wk-muted">Next: {roleName(data.waiting_for)}</p>}</section>}
    <section><h3>Comments</h3>
      {data.comments.map((item: any) => <div className="wk-comment" key={item.id}><strong>{item.labels?.created_by}</strong> <small>{time(item.created_at)}</small><p>{item.body}</p></div>)}
      {canAttach && <div className="wk-comment-form"><Input.TextArea aria-label="Comment" value={comment} onChange={(event) => setComment(event.target.value)} autoSize={{ minRows: 2 }} placeholder="Write a comment" maxLength={4000} />
        <Button loading={busy} disabled={!comment.trim()} onClick={async () => { if (await run(() => erp.post(`comments/${kind}/${id}`, { body: comment }))) setComment(""); }}>Comment</Button></div>}
      {!canAttach && !data.comments.length && <p className="wk-muted">No comments</p>}
    </section>
    {(data.assignments.length > 0 || canAttach) && <section><h3>Follow-ups</h3>
      {data.assignments.map((item: any) => <div className="wk-comment" key={item.id}><strong>{item.note}</strong><p className="wk-muted">{item.labels?.assigned_to} · due {day(item.due_on)} · {item.status}</p>
        {item.status === "Open" && item.assigned_to === context?.user.id && <Popconfirm title="Mark this follow-up done?" onConfirm={() => run(() => erp.post(`assignments/${item.id}/complete`), "Follow-up completed")}><Button size="small">Mark done</Button></Popconfirm>}</div>)}
      {canAttach && <details className="wk-more"><summary>Assign a follow-up</summary><Form form={form} layout="vertical" requiredMark={false} onFinish={async (values) => { if (await run(() => erp.post(`assignments/${kind}/${id}`, values), "Follow-up assigned")) form.resetFields(); }}><FieldScope><Fields form={form} fields={follow} /></FieldScope><Button htmlType="submit" loading={busy}>Assign</Button></Form></details>}
    </section>}
    <section><h3>Audit log</h3><AuditEvents events={data.events} /></section>
  </div>}</Loaded>;
}

export function PrintButton({ kind, row }: { kind: string; row: ErpRow }) {
  const [source, setSource] = useState<PdfSource>();
  if (!MODULES[kind]?.print) return null;
  return <><Button icon={<FilePdfOutlined />} onClick={() => setSource({ title: `${row.document_no}`, path: `print/${kind}/${row.id}`, filename: `${row.document_no}.pdf` })}>Print preview</Button><PdfPreview source={source} onClose={() => setSource(undefined)} /></>;
}

function Picks({ row }: { row: ErpRow }) {
  const query = useErp<ErpRow[]>(`dispatches/${row.id}/picks`);
  return <Loaded query={query}>{(rows) => (rows.length ? <><h3>Picked serials ({rows.length} of {row.quantity})</h3><ul className="wk-files">{rows.map((item) => <li key={item.id}><div><strong>{item.labels?.instance_id || item.scan_value}</strong><small>{time(item.created_at)}</small></div></li>)}</ul></> : <p className="wk-muted">Serial-tracked items are picked one by one. Batch items need no scan.</p>)}</Loaded>;
}

export default function RecordPanel() {
  const { record, closeRecord } = useWorkspace();
  const screens = Grid.useBreakpoint();
  const beside = usePreviewWidth();
  const query = useErp<ErpRow>(record ? `record/${record.kind}/${record.id}` : null);
  if (!record) return null;
  const row = query.data;
  return <Drawer open onClose={closeRecord} width={screens.md === false ? "100%" : PANEL_WIDTH} push={beside ? { distance: beside } : false} destroyOnHidden
    title={<div className="wk-drawer-title"><small>{MODULES[record.kind].label}</small><span>{row ? nameOf(row) : "Loading"}</span></div>}>
    <InPanel.Provider value><Loaded query={query}>{(data) => <>
      <p className="wk-record-line"><span>{data.document_no}</span><span>{data.region}</span>{data.status && <Status value={data.status} />}</p>
      <Space wrap className="wk-record-actions"><ActionButtons kind={record.kind} row={data} /><PrintButton kind={record.kind} row={data} /></Space>
      <DocumentFlow key={`${record.kind}-${record.id}`} kind={record.kind} row={data} />
      <Tabs key={`${record.kind}-${record.id}`} items={[
        { key: "details", label: "Overview", children: <><RecordDetails kind={record.kind} row={data} />{record.kind === "dispatches" && <Picks row={data} />}</> },
        { key: "files", label: "Attachments", children: <Attachments kind={record.kind} id={data.id} canAttach={Boolean(data.can_attach)} /> },
        { key: "activity", label: "Activity", children: <Activity kind={record.kind} id={data.id} canAttach={Boolean(data.can_attach)} /> },
      ]} />
    </>}</Loaded></InPanel.Provider>
  </Drawer>;
}
