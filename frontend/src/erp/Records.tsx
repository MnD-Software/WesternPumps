/** Full-page workspaces for one project, contract, customer or gate pass. */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Alert, App, Button, Form, Input, Modal, Pagination, Popconfirm, Progress, Select, Space, Tabs } from "antd";
import { ArrowLeftOutlined, BarcodeOutlined, PlusOutlined, StarFilled } from "@ant-design/icons";
import type { InputRef } from "antd";
import { erp, type ErpRow } from "../api/erp";
import { ActionButtons } from "./actions";
import { DocumentFlow } from "./DocumentFlow";
import { useErp, useSubmit, useWorkspace } from "./context";
import { day, money, number, time } from "./format";
import { useListFilters } from "./ModulePage";
import { canCreate, MODULES } from "./modules";
import { Activity, Attachments, AuditEvents, PrintButton, RecordDetails } from "./RecordPanel";
import { DataTable, Empty, Facts, Gates, Loaded, Page, Panel, Status } from "./ui";

function Back({ to, label }: { to: string; label: string }) {
  const { go } = useWorkspace();
  return <button type="button" className="wk-back" onClick={() => go(to)}><ArrowLeftOutlined aria-hidden /> {label}</button>;
}

/** Related records grouped by module, each with its own "new" button. */
function Related({ records, kinds, initial, hide = ["contract_id", "region"] }: { records: Record<string, ErpRow[]>; kinds: string[]; initial?: Record<string, any>; hide?: string[] }) {
  const { open, create, role } = useWorkspace();
  const shown = kinds.filter((kind) => records[kind]);
  if (!shown.length) return <Panel><Empty>Your role does not include these records</Empty></Panel>;
  return <>{shown.map((kind) => <Panel key={kind} flush title={`${MODULES[kind].label}${records[kind].length ? ` (${records[kind].length})` : ""}`}
    actions={initial && canCreate(role, kind) ? <Button size="small" icon={<PlusOutlined />} onClick={() => create(kind, initial)}>Add</Button> : undefined}>
    <DataTable columns={MODULES[kind].columns.filter((column) => !hide.includes(column.key))} rows={records[kind]} onOpen={(row) => open(kind, row.id)} actions={(row) => <ActionButtons kind={kind} row={row} size="small" limit={1} />} empty={`No ${MODULES[kind].label.toLowerCase()}`} />
  </Panel>)}</>;
}

function Heading({ row, note }: { row: ErpRow; note?: ReactNode }) {
  return <span className="wk-record-line"><span>{row.document_no}</span><span>{row.region}</span>{note}<Status value={row.status} /></span>;
}

const FINANCIALS: Array<[string, string]> = [["milestone_value", "Planned milestones"], ["net_billed_excluding_tax", "Billed, less credits"], ["outstanding", "Outstanding"], ["stock_cost", "Stock used"], ["site_expenses", "Site expenses"], ["approved_per_diem", "Per diem approved"], ["allowance_budget", "Per diem budget"], ["gross_profit", "Gross profit"], ["gross_margin_percent", "Gross margin"]];

export function Financials({ figures }: { figures: Record<string, any> }) {
  return <>{figures.stock_cost_complete === false && <Alert type="warning" showIcon message="Some issued items have no recorded cost, so profit is not shown" style={{ marginBottom: 14 }} />}
    <Facts items={FINANCIALS.filter(([key]) => key in figures).map(([key, label]) => [label, figures[key] === null ? "Not known" : key.endsWith("percent") ? `${number(figures[key])}%` : `KES ${money(figures[key])}`])} /></>;
}

const PROJECT_HIDES = ["project_id", "contract_id", "region"];

export function ProjectPage({ id }: { id: number }) {
  const query = useErp<any>(`projects/${id}/workspace`);
  const record = useErp<ErpRow>(`record/projects/${id}`);
  const { open, context } = useWorkspace();
  return <Loaded query={query}>{(data) => {
    const project = { ...data.project, closed: data.closed };
    const initial = { project_id: id, charge: "project", stay: true };
    const locked = project.status === "Completed";
    const canAttach = Boolean(record.data?.can_attach);
    const canOpenContract = context?.role !== "hsseq";
    return <Page title={project.title} note={<Heading row={project} />} actions={<ActionButtons kind="projects" row={project} limit={4} />}>
      <Back to="projects" label="All projects" />
      <DocumentFlow kind="projects" row={project} />
      <Tabs destroyOnHidden items={[
        { key: "overview", label: "Overview", children: <div className="wk-split"><div>
          <Panel title="Project"><Facts items={[["Customer", data.project.customer], ["Site", data.project.site], ["Contract", canOpenContract ? <button type="button" className="wk-link" onClick={() => open("contracts", project.contract_id)}>{project.labels?.contract_id || "Open contract"}</button> : project.labels?.contract_id], ["Linked job", project.labels?.job_id || `Job #${project.job_id}`],
            ["Scheduled start", time(project.scheduled_start)], ["Started", time(project.actual_start)], ["Completed", time(project.completed_at)], ["Signed off by", project.client_signoff]]} /></Panel>
          {data.financials && <Panel title="Financial position (KES)"><Financials figures={data.financials} /></Panel>}</div>
          <Panel title="Progress to completion" flush><Gates items={data.gates} /></Panel></div> },
        { key: "attendance", label: "Timeline and attendance", children: <><Panel title="Timeline"><Progression project={project} closed={data.records.closures?.[0]} /></Panel><Related records={data.records} hide={PROJECT_HIDES} kinds={["attendance", "checklist", "commissioning"]} initial={locked ? undefined : initial} /></> },
        { key: "stock", label: "Equipment and spares", children: <><Panel title="Stock used on this project" flush><DataTable rowKey={(row) => row.part_id} columns={[{ key: "part", label: "Item" }, { key: "quantity", label: "Quantity", kind: "number" }]} rows={data.stock} empty="No stock has been issued to this project's job" /></Panel><Related records={data.records} hide={PROJECT_HIDES} kinds={["assets", "requisitions", "contract-bom"]} initial={{ ...initial, region: project.region, contract_id: project.contract_id }} /></> },
        { key: "safety", label: "PTW and safety", children: <Related hide={PROJECT_HIDES} records={data.records} kinds={["permits", "incidents"]} initial={locked ? undefined : initial} /> },
        ...(["milestones", "invoices", "expenses", "perdiem-payments"].some((kind) => data.records[kind]) ? [{ key: "finance", label: "Finance and invoicing", children: <Related records={data.records} hide={PROJECT_HIDES} kinds={["milestones", "invoices", "expenses", "perdiem-payments", "cost-centres", "closures"]} initial={data.closed ? undefined : initial} /> }] : []),
        { key: "service", label: "Service", children: <Related hide={PROJECT_HIDES} records={data.records} kinds={["service-tickets"]} /> },
        { key: "files", label: "Attachments", children: <Panel><Attachments kind="projects" id={id} canAttach={canAttach} /></Panel> },
        { key: "audit", label: "Audit log", children: <Panel><Activity kind="projects" id={id} canAttach={canAttach} /></Panel> },
      ]} />
    </Page>;
  }}</Loaded>;
}

function Progression({ project, closed }: { project: ErpRow; closed?: ErpRow }) {
  const steps = [["Scheduled", project.scheduled_start], ["Attended and started", project.actual_start], ["Completed", project.completed_at], ["Financially closed", closed?.created_at]] as const;
  return <ol className="wk-steps">{steps.map(([label, at]) => <li key={label} className={at ? "is-done" : undefined}><strong>{label}</strong><small>{at ? time(at) : "Not yet"}</small></li>)}</ol>;
}

export function ContractPage({ id }: { id: number }) {
  const query = useErp<any>(`contracts/${id}/workspace`);
  const record = useErp<ErpRow>(`record/contracts/${id}`);
  return <Loaded query={query}>{(data) => {
    const contract = data.contract;
    const use = data.utilization;
    const initial = contract.status === "Active" ? { contract_id: id, stay: true } : undefined;
    const share = Number(use?.utilization_percent ?? 0);
    const canAttach = Boolean(record.data?.can_attach);
    return <Page title={contract.title} note={<Heading row={contract} />} actions={<ActionButtons kind="contracts" row={contract} />}>
      <Back to="contracts" label="All contracts" />
      <DocumentFlow kind="contracts" row={contract} />
      <Tabs destroyOnHidden items={[
        { key: "overview", label: "Overview", children: <div className="wk-split"><div><Panel title="Contract"><Facts items={[["Customer", contract.labels?.customer_id], ["Site", contract.site], ...(contract.value !== undefined ? [["Value", `KES ${money(contract.value)}`] as [string, string]] : []), ["Signed up", day(contract.created_at)], ...(contract.closed_on ? [["Closed", day(contract.closed_on)], ["Closing notes", contract.closure_reason]] as Array<[string, string]> : [])]} /></Panel>
          <Related records={data.records} kinds={["contract-terms", "amendments", "quotations"]} initial={initial} /></div>
          {use && <Panel title="Use of contract value"><Progress percent={Math.min(100, share)} status="normal" format={() => `${share}%`} /><Facts items={[["Contract value", `KES ${money(use.contract_value)}`], ["Billed, less credits", `KES ${money(use.billed)}`], ["Not yet billed", `KES ${money(use.unbilled)}`], ["Collected", `KES ${money(use.collected)}`], ["Projects completed", `${use.projects_completed} of ${use.projects}`], ["SLA response", use.response_hours && `${use.response_hours} hours`], ["Term ends", use.ends_on && `${day(use.ends_on)} (${use.days_remaining < 0 ? "ended" : `${use.days_remaining} days left`})`]]} /></Panel>}</div> },
        { key: "projects", label: "Projects", children: <Related records={data.records} kinds={["projects"]} initial={initial} /> },
        { key: "stock", label: "Equipment and spares", children: <Related records={data.records} kinds={["contract-bom", "assets"]} initial={initial} /> },
        { key: "safety", label: "PTW and safety", children: <Related records={data.records} kinds={["permits", "incidents"]} /> },
        { key: "finance", label: "Finance and invoicing", children: <Related records={data.records} kinds={["milestones", "invoices"]} /> },
        { key: "sites", label: "Sites", children: <Related records={data.records} kinds={["customer-sites"]} /> },
        { key: "files", label: "Attachments", children: <Panel><Attachments kind="contracts" id={id} canAttach={canAttach} /></Panel> },
        { key: "audit", label: "Audit log", children: <Panel><Activity kind="contracts" id={id} canAttach={canAttach} /></Panel> },
      ]} />
    </Page>;
  }}</Loaded>;
}

export function CustomersPage() {
  const { region, role, go, create } = useWorkspace();
  const filters = useListFilters();
  const query = useErp<any>("customers", { region, q: filters.q, page: filters.page });
  return <Page title="Customers" note="Key accounts are listed first." actions={["admin", "manager", "contracts", "regional_manager"].includes(role) ? <Button type="primary" icon={<PlusOutlined />} onClick={() => create("customers")}>New customer</Button> : undefined}>
    <Panel flush><div className="wk-list-tools"><span /><Input.Search allowClear aria-label="Search customers" placeholder="Company or contact" value={filters.words} onChange={(event) => filters.setWords(event.target.value)} /></div>
      <Loaded query={query}>{(data) => <><DataTable rows={data.rows.map((row: any) => ({ ...row, key: row.key_account ? "Key account" : null }))} onOpen={(row) => go(`customers/${row.id}`)} empty="No customers match"
        columns={[{ key: "name", label: "Customer" }, { key: "key", label: "" }, { key: "contact_name", label: "Contact" }, { key: "active_contracts", label: "Active contracts", kind: "number" }, { key: "contract_value", label: "Contract value", kind: "money" }, { key: "open_opportunities", label: "Open opportunities", kind: "number" }, { key: "outstanding", label: "Outstanding", kind: "money" }]} />
        {data.total > data.page_size && <footer className="wk-pages"><Pagination current={data.page} pageSize={data.page_size} total={data.total} showSizeChanger={false} onChange={(page) => filters.set({ page })} /></footer>}</>}</Loaded></Panel>
  </Page>;
}

export function CustomerPage({ id }: { id: number }) {
  const { region, role, open } = useWorkspace();
  const [activeTab, setActiveTab] = useState("overview");
  const query = useErp<any>(`customers/${id}/workspace`, { region });
  const { busy, run } = useSubmit();
  const { modal } = App.useApp();
  return <Loaded query={query}>{({ customer, records, events }) => {
    const rows = (kind: string): ErpRow[] => records[kind] || [];
    const total = (kind: string, field: string) => `KES ${money(rows(kind).reduce((sum, row) => sum + Number(row[field] || 0), 0))}`;
    const initial = { customer_id: id, region, stay: true };
    const cards = [["Active contracts", records.contracts && rows("contracts").filter((row) => row.status === "Active").length], ["Open opportunities", records.leads && rows("leads").filter((row) => ["Lead", "Qualified", "Surveyed"].includes(String(row.status))).length], ["Outstanding", records.invoices && total("invoices", "outstanding")], ["Credit limit", records.accounts && total("accounts", "credit_limit")]].filter(([, value]) => value !== undefined);
    const tab = (key: string, label: string, kinds: string[], start?: Record<string, any>) => ({ key, label, children: <Related records={records} kinds={kinds} initial={start} hide={["customer_id"]} /> });
    return <Page title={<>{customer.name}{customer.key_account_id && <span className="wk-key"><StarFilled aria-hidden /> Key account</span>}</>} note={region || "All your regions"}
      actions={<>{!customer.key_account_id && ["admin", "manager", "contracts"].includes(role) && <Button loading={busy} onClick={() => run(() => erp.post("key-accounts", { customer_id: id, display_name: customer.name.slice(0, 120) }), "Marked as a key account")}>Mark as key account</Button>}
        {customer.key_account_id && role === "admin" && <Button danger loading={busy} onClick={() => modal.confirm({ title: "Remove key account status?", content: "The customer and its records are not affected.", okText: "Remove", onOk: () => run(() => erp.remove(`key-accounts/${customer.key_account_id}`), "Key account status removed") })}>Remove key account</Button>}</>}>
      <Back to="customers" label="All customers" />
      <div className="wk-connections" aria-label="Customer related documents">{[["leads", "Opportunities", "sales"], ["quotations", "Quotations", "sales"], ["contracts", "Contracts", "contracts"], ["projects", "Projects", "contracts"], ["assets", "Assets", "equipment"], ["invoices", "Invoices", "finance"]].filter(([kind]) => records[kind]).map(([kind,label,tab]) => <button type="button" key={kind} onClick={() => setActiveTab(tab)}><b>{rows(kind).length}</b><span>{label}</span></button>)}</div>
      <Tabs activeKey={activeTab} onChange={setActiveTab} destroyOnHidden items={[
        { key: "overview", label: "Overview", children: <><ul className="wk-cards-grid">{cards.map(([label, value]) => <li key={label}><div><span>{label}</span><strong>{value}</strong></div></li>)}</ul>
          <Panel title="Company"><Facts items={[["Main contact", customer.contact_name], ["Phone", customer.phone], ["Email", customer.email], ["Address", customer.address]]} /></Panel>
          <Related records={records} kinds={["contacts", "customer-sites"]} initial={initial} hide={["customer_id"]} /></> },
        tab("sales", "Opportunities and quotations", ["leads", "quotations"], initial),
        tab("contracts", "Contracts and projects", ["contracts", "projects"]),
        tab("equipment", "Equipment and service", ["assets", "service-tickets"]),
        tab("safety", "PTW and safety", ["permits", "incidents"]),
        tab("finance", "Finance and invoicing", ["accounts", "invoices"], initial),
        { key: "audit", label: "Audit log", children: <Panel><AuditEvents events={events} named /></Panel> },
      ]} />
    </Page>;
  }}</Loaded>;
}

/** The yard officer's screen: every condition, each serial, then one release button. */
export function GatePage({ id }: { id: number }) {
  const clearance = useErp<any>(`gate-passes/${id}/clearance`);
  const record = useErp<ErpRow>(`record/gate-passes/${id}`);
  const { role, open } = useWorkspace();
  const { busy, run } = useSubmit();
  const [scan, setScan] = useState("");
  const [reporting, setReporting] = useState(false);
  const [canceling, setCanceling] = useState(false);
  const [form] = Form.useForm();
  const [cancelForm] = Form.useForm();
  const input = useRef<InputRef>(null);
  const yard = ["admin", "yard"].includes(role);
  useEffect(() => { if (clearance.data?.serials.some((item: any) => !item.scanned)) input.current?.focus(); }, [clearance.data]);
  const check = async () => {
    const value = scan.trim();
    if (!value) return;
    setScan("");
    await run(() => erp.post(`gate-passes/${id}/scan`, { scan_value: value }), `${value} checked`);
    input.current?.focus();
  };
  return <Loaded query={record}>{(row) => <Page title={`Gate pass for ${row.vehicle}`} note={<Heading row={row} />} actions={<PrintButton kind="gate-passes" row={row} />}>
    <Back to="gate-passes" label="All gate passes" />
    <Loaded query={clearance}>{(data) => {
      const settled = Boolean(data.released_at || data.canceled_at);
      const left = data.serials.filter((item: any) => !item.scanned).length;
      return <div className="wk-split"><div>
        <div className={`wk-clearance ${data.released_at ? "is-go" : data.canceled_at ? "is-off" : data.ready ? "is-go" : "is-stop"}`} role="status"><strong>{data.released_at ? "Released" : data.canceled_at ? "Canceled" : data.ready ? "Cleared to leave" : "Do not release"}</strong><span>{data.released_at ? time(data.released_at) : data.canceled_at ? row.cancel_reason : data.ready ? "Every check has passed." : `${data.checks.filter((item: any) => !item.passed).length} checks are outstanding.`}</span></div>
        {!settled && <Space wrap className="wk-gate-actions">{yard && <Popconfirm title="Release this vehicle?" description="Stock for a regional dispatch moves now." okText="Release" onConfirm={() => run(() => erp.post(`gate-passes/${id}/release`), "Vehicle released")} disabled={!data.ready}><Button type="primary" size="large" disabled={!data.ready} loading={busy}>Release vehicle</Button></Popconfirm>}
          <Button size="large" onClick={() => setReporting(true)}>Report an exception</Button>{["admin", "yard", "store_manager"].includes(role) && <Button size="large" danger onClick={() => setCanceling(true)}>Cancel pass</Button>}</Space>}
        <Panel title="Load" flush><DataTable rowKey={(item) => item.part_id} columns={[{ key: "part", label: "Item" }, { key: "quantity", label: "Quantity", kind: "number" }]} rows={data.items} /></Panel>
        {data.serials.length > 0 && <Panel title={`Serials (${data.serials.length - left} of ${data.serials.length} checked)`}>
          {!settled && yard && left > 0 && <Space.Compact className="wk-scan"><Input ref={input} size="large" prefix={<BarcodeOutlined />} aria-label="Scan or type a serial number" placeholder="Scan or type a serial number" value={scan} onChange={(event) => setScan(event.target.value)} onPressEnter={() => void check()} /><Button size="large" type="primary" loading={busy} onClick={() => void check()}>Check</Button></Space.Compact>}
          <Gates items={data.serials.map((item: any) => ({ label: item.serial_number, done: item.scanned }))} /></Panel>}
        {data.exceptions.length > 0 && <Panel title="Exceptions" flush><DataTable columns={MODULES["gate-exceptions"].columns.filter((column) => !["gate_pass_id", "region"].includes(column.key))} rows={data.exceptions} onOpen={(item) => open("gate-exceptions", item.id)} actions={(item) => <ActionButtons kind="gate-exceptions" row={item} size="small" />} /></Panel>}
      </div><div>{!settled && <Panel title="Clearance checks" flush><Gates items={data.checks.map((item: any) => ({ label: item.label, done: item.passed, note: item.reason }))} /></Panel>}
        <Panel title="Vehicle and permit"><RecordDetails kind="gate-passes" row={row} /></Panel><Panel title="Attachments"><Attachments kind="gate-passes" id={id} canAttach={Boolean(row.can_attach) && !settled} /></Panel></div></div>;
    }}</Loaded>
    <Modal title="Report an exception" open={reporting} onCancel={() => setReporting(false)} okText="Report exception" confirmLoading={busy} destroyOnHidden onOk={async () => {
      const values = await form.validateFields().catch(() => undefined);
      if (values && await run(() => erp.post(`gate-passes/${id}/exceptions`, values), "Exception reported. The vehicle is held.")) setReporting(false);
    }}><Form form={form} layout="vertical" preserve={false} requiredMark={false}><Form.Item name="category" label="What is wrong" rules={[{ required: true, message: "Choose what is wrong" }]}><Select options={["Missing item", "Extra item", "Damaged item", "Wrong serial", "Vehicle or driver", "Other"].map((value) => ({ value, label: value }))} /></Form.Item><Form.Item name="description" label="Details" rules={[{ required: true, whitespace: true, message: "Describe what you found" }]}><Input.TextArea autoSize={{ minRows: 3 }} /></Form.Item><p className="wk-muted">The vehicle cannot leave until someone else resolves the exception.</p></Form></Modal>
    <Modal title="Cancel this gate pass" open={canceling} onCancel={() => setCanceling(false)} okText="Cancel gate pass" cancelText="Keep it" okButtonProps={{ danger: true }} confirmLoading={busy} destroyOnHidden onOk={async () => {
      const values = await cancelForm.validateFields().catch(() => undefined);
      if (values && await run(() => erp.post(`gate-passes/${id}/cancel`, values), "Gate pass canceled. The load can go on a new pass.")) setCanceling(false);
    }}><Form form={cancelForm} layout="vertical" preserve={false} requiredMark={false}><Form.Item name="reason" label="Reason" rules={[{ required: true, whitespace: true, message: "Give a reason" }]}><Input.TextArea autoSize={{ minRows: 3 }} /></Form.Item></Form></Modal>
  </Page>}</Loaded>;
}
