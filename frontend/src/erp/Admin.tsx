/** Company setup, approval rules, access and system health. */
import { useEffect, useState } from "react";
import { Alert, Button, Form, Input, InputNumber, Modal, Popconfirm, Select, Space } from "antd";
import { DeleteOutlined, PlusOutlined } from "@ant-design/icons";
import { erp } from "../api/erp";
import { useErp, useSubmit, useWorkspace } from "./context";
import { Fields, FieldScope, toBody } from "./fields";
import { money, number, pretty, roleName, time } from "./format";
import { MODULES, type Field } from "./modules";
import { DataTable, Empty, Facts, Gates, Loaded, Page, Panel, Status } from "./ui";

// Setup ----------------------------------------------------------------------

const LIMITS: Field[] = [
  { name: "warehouse_id", label: "Kiambu (Juja) warehouse", type: "pick", source: { kind: "locations" }, help: "Goods are received here and regional spares leave from here." },
  { name: "director_threshold", label: "Managing Director approves from (KES)", type: "money", min: 0.01, help: "Used by every module that has no approval rules of its own." },
  { name: "minimum_margin", label: "Minimum quotation margin (%)", type: "money", min: 0, max: 100, help: "A quotation below this is flagged to the approver." },
  { name: "maximum_discount", label: "Maximum line discount (%)", type: "money", min: 0, max: 100, help: "A larger discount is flagged to the approver." },
];
const COMPANY: Field[] = [
  { name: "company_name", label: "Company name", optional: true }, { name: "tax_pin", label: "KRA PIN", optional: true },
  { name: "company_phone", label: "Phone", optional: true }, { name: "company_email", label: "Email", optional: true }, { name: "company_address", label: "Address", type: "area", optional: true },
];
const DOCUMENTS: Field[] = [
  { name: "default_tax_rate", label: "Default invoice tax rate (%)", type: "money", min: 0, max: 100, optional: true }, { name: "quote_validity_days", label: "Quotations are valid for (days)", type: "number", min: 1, max: 365, optional: true, help: "30 days if left empty." },
  { name: "quote_terms", label: "Quotation terms", type: "area", optional: true }, { name: "payment_instructions", label: "Payment instructions on invoices", type: "area", optional: true },
];
const KEY_ACCOUNT: Field[] = [{ name: "customer_id", label: "Customer", type: "pick", source: { kind: "customers" } }, { name: "display_name", label: "Short name" }];

function SettingsForm() {
  const { context } = useWorkspace();
  const [form] = Form.useForm();
  const { busy, run } = useSubmit();
  useEffect(() => { if (context?.settings) form.setFieldsValue(context.settings); }, [context?.settings, form]);
  return <Form form={form} layout="vertical" requiredMark={false} scrollToFirstError onFinish={(values) => void run(async () => erp.put("settings", await toBody([...LIMITS, ...COMPANY, ...DOCUMENTS], values)), "Settings saved")}>
    <FieldScope>
      <Panel title="Warehouse and approval limits"><Fields form={form} fields={LIMITS} /></Panel>
      <Panel title="Company details on printed documents"><Fields form={form} fields={COMPANY} /></Panel>
      <Panel title="Quotations and invoices"><Fields form={form} fields={DOCUMENTS} /></Panel>
      <Button type="primary" htmlType="submit" size="large" loading={busy}>Save settings</Button>
    </FieldScope>
  </Form>;
}

function Organisation() {
  const query = useErp<any>("organization");
  const [adding, setAdding] = useState(false);
  const [form] = Form.useForm();
  const { busy, run } = useSubmit();
  return <Loaded query={query}>{(data) => {
    const stores = data.stores.filter((item: any) => !item.exists);
    const todo = stores.length + data.missing_key_accounts.length;
    return <>
      <Panel title="Regional stores and key accounts" actions={todo > 0 && <Popconfirm title="Create the missing names?" description="Adds names only. No stock, contracts or balances." okText="Create" onConfirm={() => run(() => erp.post("organization/setup", {}), (saved: any) => (saved.created.length ? `Created ${saved.created.join(", ")}` : "Everything was already in place"))}><Button type="primary" loading={busy}>Create missing names</Button></Popconfirm>}>
        <Gates items={[...data.stores.map((item: any) => ({ label: item.name, done: item.exists })), ...["TotalEnergies", "Galana Energies", "Vivo Energy"].map((name) => ({ label: `${name} key account`, done: !data.missing_key_accounts.includes(name) }))]} />
      </Panel>
      <Panel title="Key accounts" flush actions={<Button icon={<PlusOutlined />} onClick={() => setAdding(true)}>Add key account</Button>}>
        <DataTable columns={[{ key: "display_name", label: "Short name" }, { key: "customer", label: "Customer" }]} rows={data.key_accounts} empty="No key accounts yet"
          actions={(row) => <Popconfirm title={`Remove ${row.display_name}?`} description="The customer and its records stay." okText="Remove" onConfirm={() => run(() => erp.remove(`key-accounts/${row.id}`), "Key account removed")}><Button size="small" danger>Remove</Button></Popconfirm>} />
      </Panel>
      <Modal title="Add a key account" open={adding} onCancel={() => setAdding(false)} okText="Add key account" confirmLoading={busy} destroyOnHidden onOk={async () => {
        const values = await form.validateFields().catch(() => undefined);
        if (values && await run(() => erp.post("key-accounts", values), "Key account added")) setAdding(false);
      }}><Form form={form} layout="vertical" preserve={false} requiredMark={false}><FieldScope><Fields form={form} fields={KEY_ACCOUNT} /></FieldScope></Form></Modal>
    </>;
  }}</Loaded>;
}

export function SetupPage() {
  const { context } = useWorkspace();
  return <Page title="Company setup" note="Changes apply to new records and are written to the audit log.">
    {!context?.configured && <Alert type="warning" showIcon message="Save these settings before anyone prepares a quotation" style={{ marginBottom: 18 }} />}
    <Organisation />
    <SettingsForm />
  </Page>;
}

// Approval rules --------------------------------------------------------------

type Rule = { kind: string; label: string; custom: boolean; roles: string[]; steps: Array<{ step: number; role: string; minimum_amount: string }> };

function RuleModal({ rule, onClose }: { rule: Rule; onClose: () => void }) {
  const [form] = Form.useForm();
  const { busy, run } = useSubmit();
  const save = async (steps: unknown[]) => { if (await run(() => erp.put(`approval-rules/${rule.kind}`, { steps }), "Approval rules saved")) onClose(); };
  return <Modal title={`${rule.label}: who approves`} open width={640} onCancel={onClose} maskClosable={false} footer={[
    rule.custom && <Popconfirm key="reset" title="Return to the standard rules?" onConfirm={() => save([])}><Button loading={busy} style={{ float: "left" }}>Use standard rules</Button></Popconfirm>,
    <Button key="back" onClick={onClose}>Cancel</Button>, <Button key="save" type="primary" loading={busy} onClick={async () => { const values = await form.validateFields().catch(() => undefined); if (values) await save(values.steps); }}>Save rules</Button>]}>
    <Form form={form} layout="vertical" requiredMark={false} initialValues={{ steps: rule.steps.map(({ role, minimum_amount }) => ({ role, minimum_amount })) }}>
      <p className="wk-muted">Steps run in order and each needs a different person. The first step applies to every amount. Records already waiting follow the new rules.</p>
      <Form.List name="steps">{(rows, { add, remove }) => <fieldset className="wk-lines"><legend>Steps</legend>
        {rows.map((row, index) => <div className="wk-line" key={row.key}><div className="wk-fields">
          <div><Form.Item name={[row.name, "role"]} label={`Step ${index + 1}`} rules={[{ required: true, message: "Choose a role" }]}><Select placeholder="Choose a role" options={rule.roles.map((role) => ({ value: role, label: roleName(role) }))} /></Form.Item></div>
          <div><Form.Item name={[row.name, "minimum_amount"]} label="Applies from (KES)" rules={[{ required: true, message: "Enter an amount" }]}><InputNumber className="wk-wide" min={0} precision={2} stringMode disabled={index === 0} /></Form.Item></div>
        </div><Button type="text" icon={<DeleteOutlined />} aria-label={`Remove step ${index + 1}`} disabled={rows.length === 1 || index === 0} onClick={() => remove(row.name)} /></div>)}
        {rows.length < Math.min(5, rule.roles.length) && <Button icon={<PlusOutlined />} onClick={() => add({ minimum_amount: undefined })}>Add a step</Button>}
      </fieldset>}</Form.List>
    </Form>
  </Modal>;
}

export function ApprovalRulesPage() {
  const query = useErp<Rule[]>("approval-rules");
  const { role } = useWorkspace();
  const [editing, setEditing] = useState<Rule>();
  return <Page title="Approval rules" note="Who must approve each kind of record, and from what amount. An author can never approve their own record.">
    <Loaded query={query}>{(rules) => <div className="wk-pair">{rules.map((rule) => <Panel key={rule.kind} flush title={rule.label} actions={<>{rule.custom ? <Status value="Custom rules" tone="info" /> : <Status value="Standard rules" tone="muted" />}{role === "admin" && <Button size="small" onClick={() => setEditing(rule)}>Change</Button>}</>}>
      <ol className="wk-chain">{rule.steps.map((step) => <li key={step.step}><strong>{roleName(step.role)}</strong><span>{Number(step.minimum_amount) ? `From KES ${money(step.minimum_amount)}` : "Every amount"}</span></li>)}</ol>
    </Panel>)}</div>}</Loaded>
    <Panel title="Fixed rules"><p>Permits to work are approved by an HSSEQ officer. Leave and per diem are approved by an HR manager. A claim above the remaining budget also needs the Managing Director.</p></Panel>
    {editing && <RuleModal rule={editing} onClose={() => setEditing(undefined)} />}
  </Page>;
}

// Access ----------------------------------------------------------------------

export function RegionAccessPage() {
  const query = useErp<any[]>("region-access");
  const { context } = useWorkspace();
  const { busy, run } = useSubmit();
  const [editing, setEditing] = useState<any>();
  const [regions, setRegions] = useState<string[]>([]);
  const [words, setWords] = useState("");
  return <Page title="Regional access" note="These roles see only their own region, plus any you add here. Finance, HR, HSSEQ, stores and management already work in every region.">
    <Panel flush><div className="wk-list-tools"><span /><Input.Search allowClear aria-label="Search staff" placeholder="Name, role or region" value={words} onChange={(event) => setWords(event.target.value)} /></div>
      <Loaded query={query}>{(rows) => <DataTable rows={rows.map((row) => ({ ...row, role_name: roleName(row.role), extra: row.regions.filter((item: string) => item !== row.region).join(", ") })).filter((row) => !words || `${row.name} ${row.role_name} ${row.region} ${row.extra}`.toLowerCase().includes(words.toLowerCase()))}
        columns={[{ key: "name", label: "Name" }, { key: "role_name", label: "Role" }, { key: "region", label: "Home region" }, { key: "extra", label: "Extra regions" }]} empty="No staff match"
        actions={(row) => <Button size="small" onClick={() => { setEditing(row); setRegions(row.regions); }}>Change</Button>} />}</Loaded></Panel>
    <Modal title={`Extra regions for ${editing?.name}`} open={Boolean(editing)} onCancel={() => setEditing(undefined)} okText="Save access" confirmLoading={busy} onOk={async () => { if (await run(() => erp.put("region-access", { user_id: editing.id, regions }), "Regional access saved")) setEditing(undefined); }}>
      <p>Home region: <strong>{editing?.region || "not set"}</strong>. Change it in Users.</p>
      <Select mode="multiple" className="wk-wide" aria-label="Extra regions" placeholder="No extra regions" value={regions} onChange={setRegions} options={(context?.regions || []).filter((value) => value !== editing?.region).map((value) => ({ value, label: value }))} />
    </Modal>
  </Page>;
}

export function PermissionMatrixPage() {
  const query = useErp<any>("permission-matrix");
  const [only, setOnly] = useState<string[]>([]);
  return <Page title="Permission matrix" note="Read from the same rules that control access. Being able to open a module does not mean being able to create or approve in it.">
    <Loaded query={query}>{(data) => {
      const roles = data.roles.filter((item: any) => !only.length || only.includes(item.role));
      const groups: Array<[string, Array<{ name: string; roles: string[] }>]> = [["Applications", data.applications], ["Modules", data.modules.map((item: any) => ({ ...item, name: MODULES[item.name]?.label || pretty(item.name) }))], ["Reports", data.reports]];
      return <Panel flush><div className="wk-list-tools"><Select mode="multiple" allowClear className="wk-role-filter" aria-label="Show roles" placeholder="All roles" value={only} onChange={setOnly} options={data.roles.map((item: any) => ({ value: item.role, label: roleName(item.role) }))} /></div>
        <div className="wk-table-scroll"><table className="wk-table wk-matrix"><thead><tr><th scope="col">Access</th>{roles.map((item: any) => <th scope="col" key={item.role}><span>{roleName(item.role)}</span></th>)}</tr></thead>
          <tbody><tr><th scope="row">Regions</th>{roles.map((item: any) => <td key={item.role}><small>{item.regions === "All regions" ? "All" : "Own"}</small></td>)}</tr></tbody>
          {groups.map(([title, rows]) => <tbody key={title}><tr className="wk-matrix-group"><th scope="rowgroup" colSpan={roles.length + 1}>{title}</th></tr>
            {rows.map((row) => <tr key={row.name}><th scope="row">{row.name}</th>{roles.map((item: any) => <td key={item.role}>{row.roles.includes(item.role) ? <i aria-label="Yes" role="img" /> : <span className="wk-sr">No</span>}</td>)}</tr>)}</tbody>)}
        </table></div></Panel>;
    }}</Loaded>
  </Page>;
}

// Helpdesk ---------------------------------------------------------------------

export function SupportPage() {
  const query = useErp<any[]>("support/users");
  const { busy, run } = useSubmit();
  const [target, setTarget] = useState<any>();
  const [form] = Form.useForm();
  const [words, setWords] = useState("");
  const state = (row: any) => (row.locked ? "Locked" : !row.active ? "Inactive" : row.must_change_password ? "Temporary password" : "Active");
  const tone = { Locked: "bad", Inactive: "muted", "Temporary password": "warn", Active: "good" } as const;
  return <Page title="Account helpdesk" note="For regional and field staff. Finance, HR and administrator accounts are changed only by an administrator in Users.">
    <Panel flush><div className="wk-list-tools"><span /><Input.Search allowClear aria-label="Search accounts" placeholder="Name, role or region" value={words} onChange={(event) => setWords(event.target.value)} /></div>
      <Loaded query={query}>{(rows) => <DataTable rows={rows.map((row) => ({ ...row, role_name: roleName(row.role), state: state(row) })).filter((row) => !words || `${row.name} ${row.role_name} ${row.region}`.toLowerCase().includes(words.toLowerCase()))}
        columns={[{ key: "name", label: "Name" }, { key: "role_name", label: "Role" }, { key: "region", label: "Region" }]} empty="No accounts match"
        actions={(row) => <Space size={8}><Status value={row.state} tone={tone[row.state as keyof typeof tone]} />{row.locked && <Button size="small" loading={busy} onClick={() => void run(() => erp.post(`support/users/${row.id}/unlock`), `${row.name} can sign in again`)}>Unlock</Button>}{row.active && <Button size="small" onClick={() => setTarget(row)}>Reset password</Button>}</Space>} />}</Loaded></Panel>
    <Modal title={`Reset the password for ${target?.name}`} open={Boolean(target)} onCancel={() => setTarget(undefined)} okText="Reset password" confirmLoading={busy} destroyOnHidden onOk={async () => {
      const values = await form.validateFields().catch(() => undefined);
      if (values && await run(() => erp.post(`support/users/${target.id}/reset`, values), "Password reset. The person must choose a new one when they sign in.")) setTarget(undefined);
    }}><Form form={form} layout="vertical" preserve={false} requiredMark={false}><Form.Item name="new_password" label="Temporary password" rules={[{ required: true, message: "Enter a temporary password" }, { min: 10, max: 72, message: "Use 10 to 72 characters" }]}><Input.Password autoComplete="new-password" /></Form.Item><p className="wk-muted">This signs the person out everywhere. Confirm who they are before you give them the password.</p></Form></Modal>
  </Page>;
}

// System health -----------------------------------------------------------------

export function SystemHealthPage() {
  const query = useErp<any>("system-health");
  return <Page title="System health" note="Checked now, from the running server." actions={<Button loading={query.isFetching} onClick={() => void query.refetch()}>Check again</Button>}>
    <Loaded query={query}>{(data) => {
      const { backup, attachments } = data;
      return <>{data.warnings.map((text: string) => <Alert key={text} type="warning" showIcon message={text} style={{ marginBottom: 14 }} />)}
        <div className="wk-pair"><Panel title="Checks" flush><Gates items={[
          { label: "Database answers", done: true, note: pretty(data.database) },
          { label: "Audit log cannot be changed", done: data.audit_protected, note: data.audit_protected ? "Blocked inside the database" : "Blocked by the application only" },
          { label: "Recent attachments can be opened", done: attachments.missing.length === 0, note: attachments.missing.length ? `Missing: ${attachments.missing.join(", ")}` : undefined },
          { label: "Backup in the last 26 hours", done: Boolean(backup.healthy), note: backup.message || (backup.finished_at ? `Finished ${time(backup.finished_at)}` : undefined) },
          { label: "Last backup was test-restored", done: Boolean(backup.verified) },
        ]} /></Panel>
          <Panel title="Storage"><Facts items={[["Attachments kept in", data.attachment_storage === "database" ? "The database" : "The server's disk"], ["Files", number(attachments.count)], ["Total size", `${number(Math.round((attachments.bytes / 1_048_576) * 10) / 10)} MB`], ["Last backup", backup.configured ? time(backup.finished_at) : "None recorded"]]} /></Panel></div></>;
    }}</Loaded>
  </Page>;
}

export function NotFoundPage() {
  const { go } = useWorkspace();
  return <Page title="Page not found"><Panel><Empty>This address does not match a page in this application. <button type="button" className="wk-link" onClick={() => go("")}>Go to the dashboard</button></Empty></Panel></Page>;
}
