/** Approvals, reports, purchasing and personal pages. */
import { useEffect, useState } from "react";
import { Button, Form, Input, InputNumber, Modal, Pagination, Popconfirm, Select, Space } from "antd";
import { DownloadOutlined, FilePdfOutlined } from "@ant-design/icons";
import { useSearchParams } from "react-router-dom";
import { erp, type ErpRow, type ReportColumn } from "../api/erp";
import { ActionButtons, DECISION, useRunAction } from "./actions";
import { useErp, useSubmit, useWorkspace } from "./context";
import { Fields, FieldScope } from "./fields";
import { daysFromNow, day, money, number, time, today } from "./format";
import { DocumentFlow } from "./DocumentFlow";
import { StatusFilter, useListFilters } from "./ModulePage";
import { MODULES, ROLES, type Field } from "./modules";
import { Financials } from "./Records";
import { DataTable, Empty, Facts, Loaded, Page, Panel, PdfPreview, Status, useDownload, type PdfSource } from "./ui";

export function ApprovalsPage() {
  const { key, region, open } = useWorkspace();
  const query = useErp<ErpRow[]>("approvals", { workspace: key, region });
  const run = useRunAction();
  const what = (row: ErpRow) => row.title || row.description || row.reason || row.labels?.project_id || row.document_no;
  return <Page title="Approvals" note="Only decisions that are yours to make are listed. You never see your own submissions here.">
    <Loaded query={query}>{(rows) => (rows.length ? <ul className="wk-inbox">{rows.map((row) => <li key={`${row.module}-${row.id}`}>
      <button type="button" className="wk-inbox-body" onClick={() => open(row.module, row.id)}><small>{MODULES[row.module].label} · {row.document_no} · {row.region}</small><strong>{what(row)}</strong><span>{[row.labels?.customer_id || row.labels?.employee_id || row.labels?.technician_id, `Submitted ${day(row.created_at)}`].filter(Boolean).join(" · ")}</span>{row.approval_reason && <em>{row.approval_reason}</em>}</button>
      <div className="wk-inbox-side">{row.approval_amount !== null && row.approval_amount !== undefined && <strong className="wk-figure">KES {money(row.approval_amount)}</strong>}<Button type="primary" onClick={() => run(DECISION, row, row.module)}>Review</Button></div>
    </li>)}</ul> : <Panel><Empty>Nothing is waiting for your approval</Empty></Panel>)}</Loaded>
  </Page>;
}

type Report = { title: string; dates: string; rows: Array<Record<string, any>>; columns: ReportColumn[]; totals: Record<string, string> };

export function ReportsPage() {
  const { context, region } = useWorkspace();
  const [search, setSearch] = useSearchParams();
  const { busy, download } = useDownload();
  const [preview, setPreview] = useState<PdfSource>();
  const reports = context?.reports || [];
  const name = search.get("name") || reports[0]?.value;
  const chosen = reports.find((item) => item.value === name);
  const set = (changes: Record<string, string | undefined>) => setSearch((current) => {
    const next = new URLSearchParams(current);
    for (const [field, value] of Object.entries(changes)) value ? next.set(field, value) : next.delete(field);
    return next;
  }, { replace: true });
  const params = { region, report_date: chosen?.dates === "day" ? search.get("date") : undefined, date_from: chosen?.dates === "range" ? search.get("from") : undefined, date_to: chosen?.dates === "range" ? search.get("to") : undefined };
  const query = useErp<Report>(chosen ? `reports/${name}` : null, params);
  const file = `${name}-${today()}`;
  return <Page title="Reports" note="Amounts are in Kenyan shillings. Every view and export is recorded in the audit log.">
    {reports.length ? <Panel flush title={chosen?.label} actions={chosen && <>
      <Button icon={<FilePdfOutlined />} onClick={() => setPreview({ title: chosen.label, path: `reports/${name}`, params: { ...params, format: "pdf" }, filename: `${file}.pdf` })}>PDF preview</Button>
      <Button icon={<DownloadOutlined />} loading={busy === `${file}.csv`} onClick={() => void download(`reports/${name}`, `${file}.csv`, { ...params, format: "csv" })}>CSV</Button></>}>
      <div className="wk-list-tools"><Select aria-label="Report" className="wk-report-select" value={name} options={reports} showSearch optionFilterProp="label" onChange={(value) => set({ name: value })} />
        <Space wrap>{chosen?.dates === "day" && <label>As at <Input type="date" value={search.get("date") || ""} max={today()} onChange={(event) => set({ date: event.target.value })} /></label>}
          {chosen?.dates === "range" && <><label>From <Input type="date" value={search.get("from") || ""} onChange={(event) => set({ from: event.target.value })} /></label><label>To <Input type="date" value={search.get("to") || ""} onChange={(event) => set({ to: event.target.value })} /></label></>}</Space></div>
      {chosen ? <Loaded query={query}>{(data) => <><DataTable columns={data.columns} rows={data.rows} totals={data.totals} rowKey={(_, index) => index} empty="No records match this report's filters" /><p className="wk-list-note">{number(data.rows.length)} rows · {region || "All your regions"}</p></>}</Loaded> : <Empty>Choose a report</Empty>}
    </Panel> : <Panel><Empty>Your role has no reports in this application</Empty></Panel>}
    <PdfPreview source={preview} onClose={() => setPreview(undefined)} />
  </Page>;
}

/** Suppliers side by side: one column each, lowest price marked in words. */
export function ComparisonPage({ id }: { id: number }) {
  const query = useErp<any>(`requisitions/${id}/comparison`);
  const { go, open, create, role } = useWorkspace();
  const { busy, run } = useSubmit();
  const buyer = ROLES.BUYERS.includes(role);
  return <Loaded query={query}>{(data) => {
    const open_ = data.requisition.status === "RFQ";
    return <Page title={data.requisition.title} note={<span className="wk-record-line"><span>{data.requisition.document_no}</span><span>{data.requisition.region}</span><Status value={data.requisition.status} /></span>}
      actions={<><Button onClick={() => open("requisitions", id)}>Requisition details</Button>{buyer && open_ && <Button type="primary" onClick={() => create("vendor-quotes", { requisition_id: id, stay: true })}>Add supplier offer</Button>}{data.requisition.purchase_order_id && <Button type="primary" onClick={() => go(`purchase-orders?q=${data.requisition.purchase_order_id}`)}>Open purchase order</Button>}</>}>
      <DocumentFlow kind="requisitions" row={data.requisition} />
      <Panel title="Supplier comparison" flush>{data.quotes.length === 0 ? <Empty>No offers yet. Record each supplier's offer to compare them.</Empty> : <div className="wk-table-scroll"><table className="wk-table wk-compare">
        <thead><tr><th scope="col">Item</th><th scope="col" className="is-number">Quantity</th>{data.quotes.map((quote: any) => <th scope="col" key={quote.id} className="is-number">{quote.supplier}</th>)}</tr></thead>
        <tbody>{data.lines.map((line: any) => <tr key={line.part_id}><td>{line.part}</td><td className="is-number">{number(line.quantity)}</td>{data.quotes.map((quote: any) => { const price = line.prices[quote.id]; return <td key={quote.id} className={`is-number${price.lowest && data.quotes.length > 1 ? " is-best" : ""}`}>{money(price.unit_cost)}<small>{price.lowest && data.quotes.length > 1 ? "Lowest price" : `${money(price.line_total)} in all`}</small></td>; })}</tr>)}</tbody>
        <tfoot><tr><td>Total (KES)</td><td />{data.quotes.map((quote: any) => <td key={quote.id} className="is-number">{money(quote.total)}<small>{quote.lowest && data.quotes.length > 1 ? "Lowest total" : ""}</small></td>)}</tr>
          <tr><td>Delivery</td><td />{data.quotes.map((quote: any) => <td key={quote.id} className="is-number">{quote.delivery_days} days<small>{quote.fastest && data.quotes.length > 1 ? "Fastest" : ""}</small></td>)}</tr>
          {data.quotes.some((quote: any) => quote.notes) && <tr><td>Terms</td><td />{data.quotes.map((quote: any) => <td key={quote.id}>{quote.notes}</td>)}</tr>}
          {buyer && open_ && <tr><td /><td />{data.quotes.map((quote: any) => <td key={quote.id} className="is-number"><Popconfirm title={`Buy from ${quote.supplier}?`} description={`A purchase order for KES ${money(quote.total)} goes to Finance for approval.`} okText="Create order" onConfirm={() => run(() => erp.post(`vendor-quotes/${quote.id}/create-po`), "Purchase order created and sent for approval")}><Button loading={busy}>Create order</Button></Popconfirm></td>)}</tr>}</tfoot>
      </table></div>}</Panel>
    </Page>;
  }}</Loaded>;
}

type OrderLine = { id: number; part: string; ordered: number; accepted: number; billed: number; to_receive: number; to_bill: number; unit_cost: string | null };

function ReceiveModal({ order, onClose }: { order: any; onClose: () => void }) {
  const [form] = Form.useForm();
  const { busy, run } = useSubmit();
  const lines: OrderLine[] = order.lines.filter((line: OrderLine) => line.to_receive > 0);
  const values: Record<string, any> = Form.useWatch("lines", form) || {};
  return <Modal title={`Receive ${order.document_no}`} open width={760} onCancel={onClose} okText="Save goods received note" confirmLoading={busy} maskClosable={false} destroyOnHidden onOk={async () => {
    const entered = await form.validateFields().catch(() => undefined);
    if (!entered) return;
    const received = lines.map((line) => ({ line, ...entered.lines[line.id] })).filter((item) => item.received > 0);
    if (!received.length) { form.setFields([{ name: "grn_number", errors: ["Enter the quantity received for at least one item"] }]); return; }
    const body = { grn_number: entered.grn_number, notes: entered.notes, lines: received.map(({ line, received: got, accepted, reason }) => ({ purchase_order_line_id: line.id, received_quantity: got, accepted_quantity: accepted ?? got, rejected_quantity: got - (accepted ?? got), variance_reason: reason || null })) };
    if (await run(() => erp.receiveOrder(order.id, body), "Goods received and added to Juja stock")) onClose();
  }}>
    <Form form={form} layout="vertical" requiredMark={false} initialValues={{ lines: Object.fromEntries(lines.map((line) => [line.id, { received: line.to_receive, accepted: line.to_receive }])) }}>
      <div className="wk-fields"><div><Form.Item name="grn_number" label="GRN number" rules={[{ required: true, whitespace: true, message: "Enter the GRN number" }]}><Input /></Form.Item></div><div className="is-wide"><Form.Item name="notes" label="Receiving notes" rules={[{ required: true, whitespace: true, message: "Note the delivery's condition or delivery note number" }]}><Input.TextArea autoSize={{ minRows: 2 }} /></Form.Item></div></div>
      <fieldset className="wk-lines"><legend>Items</legend>{lines.map((line) => { const entry = values[line.id] || {}; const short = entry.received !== undefined && entry.accepted !== undefined && entry.accepted !== entry.received; return <div className="wk-line wk-line--receive" key={line.id}><div><strong>{line.part}</strong><small>{line.to_receive} of {line.ordered} still to come</small></div>
        <Form.Item name={["lines", String(line.id), "received"]} label="Received"><InputNumber min={0} precision={0} /></Form.Item>
        <Form.Item name={["lines", String(line.id), "accepted"]} label="Accepted" rules={[{ validator: (_, value) => (value > (entry.received ?? 0) ? Promise.reject(new Error("More than received")) : value > line.to_receive ? Promise.reject(new Error("More than ordered")) : Promise.resolve()) }]}><InputNumber min={0} precision={0} /></Form.Item>
        {short && <Form.Item className="is-wide" name={["lines", String(line.id), "reason"]} label="Why some were rejected" rules={[{ required: true, whitespace: true, message: "Explain the rejected quantity" }]}><Input /></Form.Item>}</div>; })}</fieldset>
    </Form>
  </Modal>;
}

function BillModal({ order, onClose }: { order: any; onClose: () => void }) {
  const [form] = Form.useForm();
  const { busy, run } = useSubmit();
  const { context, open } = useWorkspace();
  const lines: OrderLine[] = order.lines.filter((line: OrderLine) => line.to_bill > 0);
  const values: Record<string, any> = Form.useWatch("lines", form) || {};
  const total = lines.reduce((sum, line) => sum + Number(values[line.id] || 0) * Number(line.unit_cost || 0), 0);
  return <Modal title={`Supplier invoice for ${order.document_no}`} open width={720} onCancel={onClose} okText="Match and save" confirmLoading={busy} maskClosable={false} destroyOnHidden onOk={async () => {
    const entered = await form.validateFields().catch(() => undefined);
    if (!entered) return;
    const billed = lines.filter((line) => Number(entered.lines[line.id]) > 0).map((line) => ({ purchase_order_line_id: line.id, quantity: entered.lines[line.id], unit_cost: line.unit_cost }));
    if (!billed.length) { form.setFields([{ name: "reference", errors: ["Enter the quantity billed for at least one item"] }]); return; }
    const saved = await run(() => erp.post<ErpRow>("supplier-bills", { region: entered.region, purchase_order_id: order.id, reference: entered.reference, lines: billed }), "Invoice matches the order and the goods received");
    if (saved) { onClose(); open("supplier-bills", saved.id); }
  }}>
    <Form form={form} layout="vertical" requiredMark={false} initialValues={{ region: order.region, lines: Object.fromEntries(lines.map((line) => [line.id, line.to_bill])) }}>
      <p className="wk-muted">Prices come from the order. Quantities cannot exceed the goods accepted and not yet billed.</p>
      <div className="wk-fields"><div><Form.Item name="reference" label="Supplier's invoice number" rules={[{ required: true, whitespace: true, message: "Enter the invoice number" }]}><Input /></Form.Item></div><div><Form.Item name="region" label="Region charged" rules={[{ required: true, message: "Choose a region" }]}><Select disabled={Boolean(order.region)} options={context?.regions.map((value) => ({ value, label: value }))} /></Form.Item></div></div>
      <fieldset className="wk-lines"><legend>Items billed</legend>{lines.map((line) => <div className="wk-line wk-line--price" key={line.id}><div><strong>{line.part}</strong><small>{line.accepted} accepted, {line.billed} already billed, {money(line.unit_cost)} each</small></div><Form.Item name={["lines", String(line.id)]} label="Quantity"><InputNumber min={0} max={line.to_bill} precision={0} /></Form.Item></div>)}</fieldset>
      <p className="wk-line-sum">Invoice total <strong>KES {money(total)}</strong></p>
    </Form>
  </Modal>;
}

export function PurchaseOrdersPage() {
  const { role, open, go } = useWorkspace();
  const filters = useListFilters();
  const query = useErp<any>("purchase-orders", { q: filters.q, status: filters.status, page: filters.page });
  const [receiving, setReceiving] = useState<any>();
  const [billing, setBilling] = useState<any>();
  const [preview, setPreview] = useState<PdfSource>();
  const stores = ["admin", "manager", "store_manager"].includes(role);
  const ready = (order: any) => ["APPROVED", "SENT", "RECEIVING"].includes(order.status) && (!order.requisition_status || order.requisition_status === "Approved");
  return <Page title="Purchase orders" note="Orders come from approved supplier offers. Receive goods here, then match the supplier's invoice." actions={<Button onClick={() => go("procurement-tracker")}>Open procurement tracker</Button>}>
    <div className="wk-list-tools wk-list-tools--bare"><StatusFilter statuses={query.data?.statuses || []} value={filters.status} onChange={(status) => filters.set({ status, page: undefined })} /><Input.Search allowClear aria-label="Search purchase orders" placeholder="Supplier or order number" value={filters.words} onChange={(event) => filters.setWords(event.target.value)} /></div>
    <Loaded query={query}>{(data) => (data.rows.length ? <>{data.rows.map((order: any) => <Panel key={order.id} flush title={<span className="wk-record-line"><span>{order.document_no}</span><strong>{order.supplier}</strong><Status value={order.status} />{order.requisition_status && order.requisition_status !== "Approved" && <Status value={order.requisition_status} />}</span>}
      actions={<>{stores && ready(order) && order.lines.some((line: OrderLine) => line.to_receive > 0) && <Button type="primary" onClick={() => setReceiving(order)}>Receive goods</Button>}
        {ROLES.FINANCE.includes(role) && order.lines.some((line: OrderLine) => line.to_bill > 0) && <Button type="primary" onClick={() => setBilling(order)}>Match supplier invoice</Button>}
        {!["DRAFT", "CANCELED"].includes(order.status) && <Button icon={<FilePdfOutlined />} onClick={() => setPreview({ title: order.document_no, path: `purchase-orders/${order.id}/print`, filename: `${order.document_no}.pdf` })}>Print preview</Button>}
        {order.requisition_id && <Button onClick={() => open("requisitions", order.requisition_id)}>Requisition</Button>}</>}>
      <DataTable columns={[{ key: "part", label: "Item" }, { key: "ordered", label: "Ordered", kind: "number" }, { key: "accepted", label: "Accepted", kind: "number" }, { key: "billed", label: "Billed", kind: "number" }, { key: "to_receive", label: "To receive", kind: "number" }, { key: "to_bill", label: "To bill", kind: "number" }, { key: "unit_cost", label: "Unit cost", kind: "money" }]} rows={order.lines} />
      <p className="wk-list-note">Order total KES {money(order.total)}{order.approved_by ? ` · Approved by ${order.approved_by}, ${day(order.approved_at)}` : ""}{order.receipts.length ? ` · Received on ${order.receipts.map((item: any) => `${item.grn_number} (${day(item.received_at)})`).join(", ")}` : ""}</p>
    </Panel>)}{data.total > data.page_size && <footer className="wk-pages"><Pagination current={data.page} pageSize={data.page_size} total={data.total} showSizeChanger={false} onChange={(page) => filters.set({ page })} /></footer>}</> : <Panel><Empty>No purchase orders match. Create one from a requisition's supplier comparison.</Empty></Panel>)}</Loaded>
    {receiving && <ReceiveModal order={receiving} onClose={() => setReceiving(undefined)} />}
    {billing && <BillModal order={billing} onClose={() => setBilling(undefined)} />}
    <PdfPreview source={preview} onClose={() => setPreview(undefined)} />
  </Page>;
}

/** HR's queue of completed projects, with the figures that will be fixed. */
export function ClosureQueuePage() {
  const query = useErp<any[]>("hr/project-closures");
  const { open } = useWorkspace();
  return <Page title="Financial sign-off" note="Completed projects waiting for HR to fix their final figures.">
    <Loaded query={query}>{(rows) => { const waiting = rows.filter((row) => !row.closed); return waiting.length ? <>{waiting.map((row) => <Panel key={row.id} title={row.title} actions={<><Button onClick={() => open("projects", row.id)}>Open project</Button><ActionButtons kind="projects" row={{ ...row, status: "Completed" }} limit={10} /></>}><p className="wk-muted">{row.region} · completed {time(row.completed_at)}</p><Financials figures={row.financials} /></Panel>)}</> : <Panel><Empty>Every completed project is signed off</Empty></Panel>; }}</Loaded>
  </Page>;
}

export function MyTasksPage() {
  const query = useErp<ErpRow[]>("my/tasks");
  const { open } = useWorkspace();
  const { run } = useSubmit();
  return <Page title="My follow-ups" note="Work colleagues have assigned to you."><Panel flush><Loaded query={query}>{(rows) => <DataTable rows={rows} onOpen={(row) => open(row.entity_type, row.entity_id, row.workspace)} empty="Nothing is assigned to you"
    columns={[{ key: "note", label: "Task" }, { key: "created_by", label: "From", kind: "ref" }, { key: "due_on", label: "Due", kind: "date" }, { key: "region", label: "Region" }, { key: "status", label: "Status", kind: "status" }]}
    actions={(row) => (row.status === "Open" ? <Button size="small" onClick={() => void run(() => erp.post(`assignments/${row.id}/complete`), "Follow-up completed")}>Mark done</Button> : null)} />}</Loaded></Panel></Page>;
}

const LEAVE: Field[] = [{ name: "starts_on", label: "From", type: "date" }, { name: "ends_on", label: "To", type: "date" }, { name: "days", label: "Working days", type: "money", min: 0.01, max: 365 }, { name: "reason", label: "Reason", type: "area" }];

/** Counts Monday to Friday; HR confirms public holidays. */
function workingDays(from: string, to: string) {
  let days = 0;
  for (const date = new Date(`${from}T00:00:00Z`), end = new Date(`${to}T00:00:00Z`); date <= end && days < 366; date.setUTCDate(date.getUTCDate() + 1)) if (![0, 6].includes(date.getUTCDay())) days += 1;
  return days;
}

export function MyHrPage() {
  const query = useErp<any>("my/hr");
  const [asking, setAsking] = useState(false);
  const [form] = Form.useForm();
  const { busy, run } = useSubmit();
  const from = Form.useWatch("starts_on", form);
  const to = Form.useWatch("ends_on", form);
  useEffect(() => { if (from && to && to >= from) form.setFieldValue("days", String(workingDays(from, to))); }, [form, from, to]);
  return <Page title="My HR" note="Only you and HR can see this page." actions={query.data?.profile?.active ? <Button type="primary" onClick={() => setAsking(true)}>Request leave</Button> : undefined}>
    <Loaded query={query}>{(data) => (data.profile ? <>
      <Panel title={data.profile.name}><Facts items={[["Job title", data.profile.job_title], ["Region", data.profile.region], ["Leave balance", `${number(data.profile.leave_balance)} days`]]} /></Panel>
      <Panel title="My requests" flush><DataTable columns={[{ key: "kind", label: "Type" }, { key: "amount", label: "Days or KES", kind: "number" }, { key: "starts_on", label: "From", kind: "date" }, { key: "ends_on", label: "To", kind: "date" }, { key: "status", label: "Status", kind: "status" }]} rows={data.requests} empty="You have not requested leave" /></Panel>
      <Panel title="My certificates" flush><DataTable columns={[{ key: "title", label: "Certificate" }, { key: "expires_on", label: "Expires", kind: "date" }, { key: "status", label: "Status", kind: "status" }]} rows={data.certifications} empty="No certificates are recorded" /></Panel>
    </> : <Panel><Empty>HR has not set up your employee profile yet. Ask HR to add you.</Empty></Panel>)}</Loaded>
    <Modal title="Request leave" open={asking} onCancel={() => setAsking(false)} okText="Send request" confirmLoading={busy} destroyOnHidden onOk={async () => {
      const values = await form.validateFields().catch(() => undefined);
      if (values && await run(() => erp.post("my/leave-requests", values), "Leave request sent to HR")) setAsking(false);
    }}><Form form={form} layout="vertical" preserve={false} requiredMark={false} initialValues={{ starts_on: daysFromNow(7), ends_on: daysFromNow(7) }}><FieldScope><Fields form={form} fields={LEAVE} /></FieldScope></Form></Modal>
  </Page>;
}
