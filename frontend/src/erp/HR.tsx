import "./erp.css";
import { useEffect, useState } from "react";
import { Alert, Button, Checkbox, Form, Input, InputNumber, Modal, Popconfirm, Select, Space, Tabs } from "antd";
import { DownloadOutlined, PlusOutlined } from "@ant-design/icons";
import { erp } from "../api/erp";
import { roleMatches } from "../utils/roles";
import { useErp, useSubmit, useWorkspace } from "./context";
import { day, money, today } from "./format";
import { MyHrPage } from "./Office";
import { DataTable, Empty, Facts, Loaded, Page, Panel, Status, useDownload } from "./ui";

type Row = Record<string, any>;
type HRField = { name: string; label: string; type?: "area" | "date" | "money" | "select" | "check"; options?: string[]; required?: boolean };
const field = (name: string, label: string, type?: HRField["type"], required = false): HRField => ({ name, label, type, required });
const month = () => today().slice(0, 7) + "-01";
const HR_MANAGERS = ["admin", "hr_manager"];

function Fields({ fields, prefix }: { fields: HRField[]; prefix?: string }) {
  return <div className="hr-form-grid">{fields.map((f) => <Form.Item key={f.name} name={prefix ? [prefix, f.name] : f.name} label={f.type === "check" ? undefined : f.label} valuePropName={f.type === "check" ? "checked" : "value"} rules={f.required ? [{ required: true, message: `Enter ${f.label.toLowerCase()}` }] : []} className={f.type === "area" ? "hr-wide" : undefined}>
    {f.type === "check" ? <Checkbox>{f.label}</Checkbox> : f.type === "area" ? <Input.TextArea rows={3} maxLength={8000} /> : f.type === "money" ? <InputNumber stringMode min={0} precision={2} style={{ width: "100%" }} /> : f.type === "select" ? <Select allowClear options={f.options?.map((value) => ({ value, label: value }))} /> : <Input type={f.type === "date" ? "date" : "text"} maxLength={3000} />}
  </Form.Item>)}</div>;
}

function EmployeeSelect({ people, name = "employee_id", multiple = false }: { people: Row[]; name?: string; multiple?: boolean }) {
  return <Form.Item name={name} label={multiple ? "Employees" : "Employee"} rules={[{ required: true, message: "Choose an employee" }]}><Select mode={multiple ? "multiple" : undefined} showSearch optionFilterProp="label" options={people.map((p) => ({ value: p.id, label: `${p.name} · ${p.region}` }))} /></Form.Item>;
}

const clean = (values: Row) => Object.fromEntries(Object.entries(values).filter(([, value]) => value !== "" && value !== undefined && value !== null));

function StaffFiles({ employeeId, items = [], manage = false }: { employeeId: number; items?: Row[]; manage?: boolean }) {
  const query = useErp<Row[]>(manage ? "people/documents" : null, { employee_id: employeeId });
  const [file, setFile] = useState<File>();
  const [title, setTitle] = useState("");
  const [visible, setVisible] = useState(true);
  const { busy, run } = useSubmit();
  const download = useDownload();
  return <Panel title="Employee documents">
    <p>Upload PDF, PNG or JPEG files up to 5 MB. Access is restricted to this employee and HR.</p>
    <Space wrap><Input aria-label="Document title" placeholder="Document title" value={title} maxLength={180} onChange={(e) => setTitle(e.target.value)} /><input aria-label="Choose employee document" type="file" accept=".pdf,.png,.jpg,.jpeg" onChange={(e) => { const chosen = e.target.files?.[0]; setFile(chosen); if (chosen && !title) setTitle(chosen.name); }} />
      {manage && <Checkbox checked={visible} onChange={(e) => setVisible(e.target.checked)}>Visible to employee</Checkbox>}
      <Button loading={busy} disabled={!file || title.trim().length < 3} onClick={async () => { if (!file) return; const body = new FormData(); body.append("file", file); body.append("title", title); body.append("employee_visible", String(visible)); if (await run(() => erp.post(`people/documents/${employeeId}`, body), "Document uploaded")) { setFile(undefined); setTitle(""); } }}>Upload document</Button>
    </Space>
    <DataTable columns={[{ key: "title", label: "Document" }, { key: "filename", label: "File" }, { key: "created_at", label: "Added", kind: "date" }]} rows={manage ? query.data || [] : items} actions={(row) => <Button icon={<DownloadOutlined />} loading={Boolean(download.busy)} onClick={() => download.download(`people/documents/${row.id}/download`, row.filename)}>Download</Button>} empty="No employee documents have been added" />
  </Panel>;
}

const serviceFields = [field("subject", "Subject", undefined, true), field("starts_on", "From", "date"), field("ends_on", "To", "date"), field("amount", "Amount requested (KES)", "money"), field("message", "Details", "area", true)];

export function EmployeeServicesPage() {
  const query = useErp<Row>("people/me");
  const [asking, setAsking] = useState(false);
  const [form] = Form.useForm();
  const { busy, run } = useSubmit();
  const download = useDownload();
  return <Page title="My HR services" note="Your requests, attendance, documents and approved payslips in one private workspace." actions={query.data?.profile?.active && <Button type="primary" icon={<PlusOutlined />} onClick={() => setAsking(true)}>Request an HR service</Button>}>
    <Loaded query={query}>{(data) => <>
      {!data.profile && <Alert type="info" showIcon message="HR needs to create your employee profile before you can submit requests." />}
      {data.profile && <Panel title={data.profile.name}><Facts items={[["Job title", data.profile.job_title], ["Department", data.details?.department], ["Employee number", data.details?.employee_number], ["Region", data.profile.region], ["Annual leave balance", `${data.profile.leave_balance} days`]]} /></Panel>}
      <Tabs items={[
        { key: "requests", label: "My requests", children: <Panel flush><DataTable columns={[{ key: "category", label: "Service" }, { key: "subject", label: "Subject" }, { key: "status", label: "Status", kind: "status" }, { key: "response", label: "HR response" }]} rows={data.services || []} actions={(row) => ["Submitted", "In Review"].includes(row.status) ? <Popconfirm title="Withdraw this request?" onConfirm={() => run(() => erp.post(`people/services/${row.id}/decision`, { status: "Cancelled", response: "Withdrawn by employee" }), "Request withdrawn")}><Button size="small">Withdraw</Button></Popconfirm> : undefined} empty="You have not submitted an HR service request" /></Panel> },
        { key: "leave", label: "Annual leave & certificates", children: <MyHrPage /> },
        { key: "attendance", label: "Attendance", children: <Panel title="My attendance" actions={data.profile?.active && <><Button loading={busy} onClick={() => run(() => erp.post("people/clock/in"), "Clock-in recorded")}>Clock in</Button><Button loading={busy} onClick={() => run(() => erp.post("people/clock/out"), "Clock-out recorded")}>Clock out</Button></>}><DataTable columns={[{ key: "work_date", label: "Date", kind: "date" }, { key: "check_in", label: "Clock in", kind: "time" }, { key: "check_out", label: "Clock out", kind: "time" }, { key: "status", label: "Status", kind: "status" }]} rows={data.attendance || []} empty="No attendance has been recorded" /></Panel> },
        { key: "payslips", label: "Payslips", children: <Panel flush><DataTable columns={[{ key: "period", label: "Month", kind: "date" }, { key: "status", label: "Payroll", kind: "status" }, { key: "net_pay", label: "Net pay (KES)", kind: "money" }]} rows={data.payslips || []} actions={(row) => <Button icon={<DownloadOutlined />} loading={Boolean(download.busy)} onClick={() => download.download(`people/payslips/${row.id}`, `payslip-${row.period}.pdf`)}>Payslip PDF</Button>} empty="Your payslips appear after payroll is approved" /></Panel> },
        { key: "documents", label: "My documents", children: data.profile ? <StaffFiles employeeId={data.profile.id} items={data.documents} /> : null },
        { key: "development", label: "My development", children: <Panel flush><DataTable columns={[{ key: "kind", label: "Record" }, { key: "title", label: "Title" }, { key: "due_on", label: "Due", kind: "date" }, { key: "status", label: "Status", kind: "status" }]} rows={data.work_items || []} empty="HR has not shared any development or employment records with you" /></Panel> },
        { key: "notices", label: "Policies & notices", children: <div className="hr-notices">{data.notices?.length ? data.notices.map((notice: Row) => <Panel key={notice.id} title={notice.title}><p style={{ whiteSpace: "pre-wrap" }}>{notice.body}</p><Button disabled={notice.acknowledged} loading={busy} onClick={() => run(() => erp.post(`people/notices/${notice.id}/acknowledge`), "Acknowledgement recorded")}>{notice.acknowledged ? "Acknowledged" : "I have read this notice"}</Button></Panel>) : <Panel><Empty>No published notices</Empty></Panel>}</div> },
      ]} />
    </>}</Loaded>
    <Modal open={asking} title="Request an HR service" okText="Send to HR" confirmLoading={busy} onCancel={() => setAsking(false)} destroyOnHidden onOk={async () => { const values = await form.validateFields().catch(() => undefined); if (values && await run(() => erp.post("people/services", clean(values)), "Request sent to HR")) { setAsking(false); form.resetFields(); } }}><Form form={form} layout="vertical" preserve={false}><Form.Item name="category" label="Service" rules={[{ required: true }]}><Select options={(query.data?.service_categories || []).map((value: string) => ({ value, label: value }))} /></Form.Item><Fields fields={serviceFields} /></Form></Modal>
  </Page>;
}

const personnelFields: HRField[] = [field("employee_number", "Employee number"), field("department", "Department"), { ...field("employment_type", "Employment type", "select"), options: ["Permanent", "Fixed term", "Probation", "Casual", "Intern", "Consultant"] }, field("joined_on", "Joined on", "date"), field("contract_until", "Contract ends", "date"), field("probation_until", "Probation ends", "date"), field("national_id", "National ID / passport"), field("kra_pin", "KRA PIN"), field("nssf_number", "NSSF number"), field("sha_number", "SHA number"), field("bank_name", "Bank"), field("bank_account", "Bank account"), field("phone", "Phone"), field("address", "Address", "area"), field("next_of_kin", "Next of kin / emergency contact", "area"), field("qualifications", "Qualifications", "area"), field("internal_notes", "Internal HR notes (not shared with employee)", "area")];

function PersonnelEditor({ person, close }: { person: Row; close: () => void }) {
  const query = useErp<Row>(`people/personnel/${person.id}`);
  const colleagues = useErp<Row[]>("people/colleagues");
  const [form] = Form.useForm();
  const { busy, run } = useSubmit();
  useEffect(() => { if (query.data) { form.resetFields(); form.setFieldsValue({ employment_type: "Permanent", ...query.data.details }); } }, [form, query.data]);
  return <Modal open title={`Personnel · ${person.name}`} width={900} onCancel={close} okText="Save personnel record" confirmLoading={busy} onOk={async () => { const values = await form.validateFields().catch(() => undefined); if (values && await run(() => erp.put(`people/personnel/${person.id}`, clean(values)), "Personnel record saved")) close(); }}>
    <Loaded query={query}>{() => <Tabs items={[{ key: "profile", label: "Employment & private details", children: <Form form={form} layout="vertical"><Fields fields={personnelFields} /><Form.Item name="reports_to" label="Reports to"><Select allowClear showSearch optionFilterProp="label" options={(colleagues.data || []).filter((c) => c.id !== person.user_id).map((c) => ({ value: c.id, label: c.name }))} /></Form.Item></Form> }, { key: "files", label: "Documents", children: <StaffFiles employeeId={person.id} manage /> }]} />}</Loaded>
  </Modal>;
}

export function PeoplePage() {
  const query = useErp<Row>("people/overview");
  const [person, setPerson] = useState<Row>();
  const { go } = useWorkspace();
  return <Page title="People & employment" note="Source-backed employees, contracts, personnel files and statutory readiness." actions={<Button onClick={() => go("employees")}>Employee directory & new employee</Button>}>
    <Loaded query={query}>{(data) => <><div className="hr-metrics"><Panel title="Active employees"><strong className="hr-value">{data.active_employees}</strong></Panel><Panel title="Pending HR services"><strong className="hr-value">{data.pending_services}</strong></Panel><Panel title="Open HR workflows"><strong className="hr-value">{data.open_work_items}</strong></Panel><Panel title="Contracts ending within 30 days"><strong className="hr-value">{data.contracts_expiring}</strong></Panel></div>
      <Panel flush><DataTable columns={[{ key: "name", label: "Employee" }, { key: "employee_number", label: "Employee number" }, { key: "department", label: "Department" }, { key: "region", label: "Region" }, { key: "employment_type", label: "Employment" }, { key: "contract_until", label: "Contract ends", kind: "date" }]} rows={data.employees} actions={(row) => <Space wrap><span className={row.payroll_ready ? "hr-ready" : "hr-missing"}>{row.payroll_ready ? "Statutory IDs complete" : "Statutory IDs needed"}</span><Button onClick={() => setPerson(row)}>Personnel file</Button></Space>} empty="Create an employee profile to begin" /></Panel>
    </>}</Loaded>{person && <PersonnelEditor person={person} close={() => setPerson(undefined)} />}
  </Page>;
}

export function HRServicesPage() {
  const query = useErp<Row[]>("people/services");
  const { role } = useWorkspace();
  const [selected, setSelected] = useState<Row>();
  const [form] = Form.useForm();
  const { busy, run } = useSubmit();
  return <Page title="HR service desk" note="Employee enquiries, letters, corrections, benefits, advances and confidential requests.">
    <Loaded query={query}>{(rows) => <Panel flush><DataTable columns={[{ key: "employee_name", label: "Employee" }, { key: "category", label: "Service" }, { key: "subject", label: "Subject" }, { key: "created_at", label: "Submitted", kind: "date" }, { key: "status", label: "Status", kind: "status" }]} rows={rows} actions={(row) => <Button onClick={() => { setSelected(row); form.resetFields(); }}>Open request</Button>} empty="No employee requests are waiting" /></Panel>}</Loaded>
    <Modal open={Boolean(selected)} title={selected?.subject} onCancel={() => setSelected(undefined)} footer={null} destroyOnHidden>
      <Facts items={[["Employee", selected?.employee_name], ["Service", selected?.category], ["Status", selected?.status], ["From", day(selected?.starts_on)], ["To", day(selected?.ends_on)], ["Amount (KES)", selected?.amount ? money(selected.amount) : undefined]]} />
      <p className="hr-message">{selected?.message}</p>{selected?.response && <Alert message="HR response" description={selected.response} />}
      {selected && roleMatches(role, HR_MANAGERS) && ["Submitted", "In Review", "Approved"].includes(selected.status) && <Form form={form} layout="vertical" onFinish={async (values) => { if (await run(() => erp.post(`people/services/${selected.id}/decision`, values), "HR request updated")) setSelected(undefined); }}><Form.Item name="status" label="Decision" rules={[{ required: true }]}><Select options={(selected.status === "Approved" ? ["Completed"] : ["In Review", "Approved", "Rejected"]).filter((x) => x !== selected.status).map((value) => ({ value, label: value }))} /></Form.Item><Form.Item name="response" label="Response to employee" rules={[{ required: true, min: 3 }]}><Input.TextArea rows={4} /></Form.Item><Button type="primary" htmlType="submit" loading={busy}>Save response</Button></Form>}
    </Modal>
  </Page>;
}

const workFields: Record<string, HRField[]> = {
  Recruitment: [field("candidate_name", "Candidate name", undefined, true), field("candidate_email", "Candidate email"), field("candidate_phone", "Candidate phone"), field("vacancy", "Vacancy / job title", undefined, true), field("interview_on", "Interview date", "date"), field("assessment", "Interview assessment", "area")],
  Onboarding: [field("induction", "Induction and orientation", "area"), field("equipment", "Equipment and access", "area")],
  Offboarding: [field("exit_reason", "Exit reason", "area", true), field("handover", "Handover and final pay review", "area")],
  Appraisal: [field("review_period", "Review period", undefined, true), field("goals", "Goals and outcomes", "area", true), field("rating", "Rating (out of 5)", "money"), field("feedback", "Feedback and development plan", "area")],
  Training: [field("provider", "Training provider"), field("course", "Course / skill", undefined, true), field("cost", "Approved cost (KES)", "money"), field("outcome", "Completion outcome", "area")],
  Disciplinary: [field("incident_on", "Incident date", "date"), field("allegation", "Issue under review", "area", true), field("employee_response", "Employee response", "area"), field("outcome", "Finding / action", "area")],
  Benefits: [field("benefit", "Benefit / cover", undefined, true), field("provider", "Provider"), field("reference", "Policy / enrollment reference"), field("valid_until", "Valid until", "date"), field("contribution", "Employee contribution (KES)", "money")],
  "Employee assets": [field("asset_code", "Asset code / serial", undefined, true), field("description", "Asset description", "area"), field("condition", "Issue / return condition"), field("returned_on", "Returned on", "date")],
};

export function HRWorkPage() {
  const [kind, setKind] = useState("Recruitment");
  const query = useErp<Row[]>("people/work", { kind });
  const people = useErp<Row>("people/overview");
  const colleagues = useErp<Row[]>("people/colleagues");
  const [editing, setEditing] = useState<Row>();
  const [transition, setTransition] = useState<Row>();
  const [form] = Form.useForm();
  const [decision] = Form.useForm();
  const { busy, run } = useSubmit();
  const stages = kind === "Recruitment" ? ["Draft", "Open", "Shortlisted", "Interview", "Offered", "Hired"] : ["Draft", "Open", "In Progress", "Completed"];
  const start = (row?: Row) => { const values = row || { kind, employee_visible: false, details: { checklist: [] } }; setEditing(values); form.resetFields(); form.setFieldsValue(values); };
  return <Page title="HR lifecycle" note="Track recruitment, onboarding, performance, training, benefits, assets and controlled employee exits." actions={<Button type="primary" icon={<PlusOutlined />} onClick={() => start()}>New {kind.toLowerCase()} record</Button>}>
    <Tabs activeKey={kind} onChange={setKind} items={Object.keys(workFields).map((key) => ({ key, label: key }))} />
    <Loaded query={query}>{(rows) => <Panel flush><DataTable columns={[{ key: "title", label: "Record" }, { key: "employee_name", label: "Employee" }, { key: "due_on", label: kind === "Offboarding" ? "Exit date" : "Due", kind: "date" }, { key: "status", label: "Status", kind: "status" }]} rows={rows} actions={(row) => <Space wrap><Button onClick={() => start(row)}>View / edit</Button>{!["Completed", "Hired", "Rejected", "Cancelled"].includes(row.status) && <Button onClick={() => { setTransition(row); decision.resetFields(); }}>Progress</Button>}</Space>} empty={`No ${kind.toLowerCase()} records`} /></Panel>}</Loaded>
    <Modal open={Boolean(editing)} title={`${editing?.id ? "Update" : "New"} ${kind.toLowerCase()}`} width={800} onCancel={() => setEditing(undefined)} okText="Save HR record" confirmLoading={busy} destroyOnHidden onOk={async () => { const values = await form.validateFields().catch(() => undefined); if (values && await run(() => editing?.id ? erp.put(`people/work/${editing.id}`, { ...clean(values), kind }) : erp.post("people/work", { ...clean(values), kind }), "HR record saved")) setEditing(undefined); }}>
      <Form form={form} layout="vertical" preserve={false}><Fields fields={[field("title", "Title", undefined, true), field("due_on", kind === "Offboarding" ? "Exit date" : "Due date", "date", kind === "Offboarding")]} />{kind !== "Recruitment" && <EmployeeSelect people={people.data?.employees || []} />}<Fields fields={workFields[kind]} prefix="details" /><Fields fields={[field("notes", "HR notes", "area")]} prefix="details" />
        {["Onboarding", "Offboarding", "Disciplinary"].includes(kind) && <Form.List name={["details", "checklist"]}>{(fields, { add, remove }) => <Panel title="Completion checklist">{fields.map((item) => <Space key={item.key} align="baseline"><Form.Item name={[item.name, "title"]} rules={[{ required: true }]}><Input aria-label="Checklist task" placeholder="Required task" /></Form.Item><Form.Item name={[item.name, "done"]} valuePropName="checked"><Checkbox>Done</Checkbox></Form.Item><Button onClick={() => remove(item.name)}>Remove</Button></Space>)}<Button onClick={() => add({ title: "", done: false })}>Add checklist task</Button></Panel>}</Form.List>}
        <Form.Item name="assigned_to" label="HR owner"><Select allowClear options={(colleagues.data || []).filter((c) => c.hr).map((c) => ({ value: c.id, label: c.name }))} /></Form.Item><Form.Item name="employee_visible" valuePropName="checked"><Checkbox>Share this record with the employee</Checkbox></Form.Item>
      </Form>
    </Modal>
    <Modal open={Boolean(transition)} title="Progress HR workflow" onCancel={() => setTransition(undefined)} confirmLoading={busy} destroyOnHidden onOk={async () => { const values = await decision.validateFields().catch(() => undefined); if (values && await run(() => erp.post(`people/work/${transition?.id}/status`, values), "HR workflow updated")) setTransition(undefined); }}>
      {kind === "Offboarding" && <Alert type="warning" showIcon message="Completing clearance on the exit date disables the employee's account. An independent HR manager must complete the record." />}
      <Form form={decision} layout="vertical" preserve={false}><Form.Item name="status" label="Next stage" rules={[{ required: true }]}><Select options={[stages[stages.indexOf(transition?.status) + 1], "Cancelled", ...(kind === "Recruitment" ? ["Rejected"] : [])].filter(Boolean).map((value) => ({ value, label: value }))} /></Form.Item><Form.Item name="note" label="Progress note" rules={[{ required: true, min: 3 }]}><Input.TextArea rows={3} /></Form.Item></Form>
    </Modal>
  </Page>;
}

export function HRAttendancePage() {
  const [period, setPeriod] = useState(month());
  const query = useErp<Row[]>("people/attendance", { month: period });
  const people = useErp<Row>("people/overview");
  const [editing, setEditing] = useState(false);
  const [form] = Form.useForm();
  const { busy, run } = useSubmit();
  return <Page title="Staff attendance" note="Employee clock-ins and HR corrections are audited separately from project attendance." actions={<Button type="primary" onClick={() => { form.resetFields(); setEditing(true); }}>Record / correct attendance</Button>}>
    <Input type="month" aria-label="Attendance month" value={period.slice(0, 7)} onChange={(e) => e.target.value && setPeriod(e.target.value + "-01")} style={{ maxWidth: 220, marginBottom: 18 }} />
    <Loaded query={query}>{(rows) => <Panel flush><DataTable columns={[{ key: "employee_name", label: "Employee" }, { key: "work_date", label: "Date", kind: "date" }, { key: "check_in", label: "Clock in", kind: "time" }, { key: "check_out", label: "Clock out", kind: "time" }, { key: "status", label: "Status", kind: "status" }, { key: "note", label: "Correction note" }]} rows={rows} empty="No attendance is recorded for this month" /></Panel>}</Loaded>
    <Modal open={editing} title="Record attendance" onCancel={() => setEditing(false)} confirmLoading={busy} destroyOnHidden onOk={async () => { const values = await form.validateFields().catch(() => undefined); if (values && await run(() => erp.put("people/attendance", { ...clean(values), check_in: values.check_in ? new Date(values.check_in).toISOString() : null, check_out: values.check_out ? new Date(values.check_out).toISOString() : null }), "Attendance saved")) setEditing(false); }}><Form form={form} layout="vertical" preserve={false} initialValues={{ work_date: today(), status: "Present" }}><EmployeeSelect people={people.data?.employees || []} /><Fields fields={[field("work_date", "Work date", "date", true), { ...field("status", "Status", "select", true), options: ["Present", "Absent", "Leave", "Holiday", "Remote"] }]} /><Form.Item name="check_in" label="Clock in (local time)"><Input type="datetime-local" /></Form.Item><Form.Item name="check_out" label="Clock out (local time)"><Input type="datetime-local" /></Form.Item><Fields fields={[field("note", "Reason / evidence for correction", "area", true)]} /></Form></Modal>
  </Page>;
}

export function HRNoticesPage() {
  const query = useErp<Row[]>("people/notices");
  const [editing, setEditing] = useState(false);
  const [form] = Form.useForm();
  const { busy, run } = useSubmit();
  return <Page title="Policies & staff notices" note="Published notices reach employee self-service. Acknowledgements remain linked to the original notice." actions={<Button type="primary" onClick={() => { form.resetFields(); setEditing(true); }}>New notice</Button>}>
    <Loaded query={query}>{(rows) => <div className="hr-notices">{rows.length ? rows.map((row) => <Panel key={row.id} title={row.title} actions={<Popconfirm title="Retire this notice?" onConfirm={() => run(() => erp.post(`people/notices/${row.id}/retire`), "Notice retired")}><Button>Retire</Button></Popconfirm>}><p className="hr-message">{row.body}</p><Facts items={[["Published", row.published ? "Yes" : "Draft"], ["Expires", day(row.expires_on)], ["Acknowledgements", row.acknowledged]]} /></Panel>) : <Panel><Empty>No policies or staff notices have been published</Empty></Panel>}</div>}</Loaded>
    <Modal open={editing} title="New staff notice" onCancel={() => setEditing(false)} confirmLoading={busy} destroyOnHidden onOk={async () => { const values = await form.validateFields().catch(() => undefined); if (values && await run(() => erp.post("people/notices", clean(values)), "Staff notice saved")) setEditing(false); }}><Form form={form} layout="vertical" preserve={false} initialValues={{ published: true }}><Fields fields={[field("title", "Title", undefined, true), field("body", "Policy / notice", "area", true), field("expires_on", "Expires on", "date"), field("published", "Publish to employees", "check")]} /></Form></Modal>
  </Page>;
}

export const salaryFields: HRField[] = [field("basic_pay", "Basic pay (KES)", "money", true), field("regular_allowances", "Regular cash allowances", "money"), field("variable_pay", "Bonus / irregular cash pay", "money"), field("taxable_benefits", "Taxable non-cash benefit valuation", "money"), field("reimbursements", "Non-taxable reimbursements", "money"), field("registered_pension", "Additional registered pension deduction", "money"), field("mortgage_interest", "Eligible owner-occupier mortgage interest", "money"), field("post_retirement_medical", "Post-retirement medical deduction", "money"), field("insurance_relief_premium", "Eligible insurance premiums paid (relief only)", "money"), field("other_deductions", "Other authorised cash deductions", "money"), field("pensionable_pay", "Override pensionable earnings", "money"), field("shif_pay", "Override SHIF earnings", "money"), field("housing_levy_pay", "Override housing levy earnings", "money"), field("basis_note", "Evidence / reason for base overrides", "area"), field("tax_resident", "Kenyan tax resident", "check"), field("claim_personal_relief", "Claim monthly personal relief here", "check"), field("nita_applicable", "Employer NITA levy applies", "check"), field("disability_exemption", "Certified disability exemption (monthly)", "money"), field("exemption_reference", "KRA exemption certificate reference"), field("exemption_until", "Exemption certificate expires", "date")];

function SalaryForm({ close }: { close: () => void }) {
  const people = useErp<Row[]>("people/payroll-options");
  const [form] = Form.useForm();
  const { busy, run } = useSubmit();
  return <Modal open title="Assign a salary structure" width={900} onCancel={close} confirmLoading={busy} okText="Save salary structure" onOk={async () => { const values = await form.validateFields().catch(() => undefined); if (values && await run(() => erp.post("people/salary-structures", clean(values)), "Salary structure assigned")) close(); }}><Alert type="info" showIcon message="Enter approved pay and benefit valuations. Statutory deductions are calculated; no salaries or tax identifiers are invented." /><Form form={form} layout="vertical" initialValues={{ effective_from: month(), tax_resident: true, claim_personal_relief: true, nita_applicable: true }}><EmployeeSelect people={people.data || []} /><Fields fields={[field("effective_from", "Effective from", "date", true), field("effective_until", "Effective until", "date"), ...salaryFields]} /></Form></Modal>;
}

function PayrollDetail({ id, close }: { id: number; close: () => void }) {
  const query = useErp<Row>(`people/payroll/${id}`);
  const { role } = useWorkspace();
  const [action, setAction] = useState<string>();
  const [form] = Form.useForm();
  const { busy, run } = useSubmit();
  const download = useDownload();
  return <Modal open title="Payroll run" width={1200} onCancel={close} footer={null}>
    <Loaded query={query}>{(data) => <><div className="wk-workflow-ribbon">{["Draft", "Pending Approval", "Approved", "Paid"].map((stage) => <span key={stage} className={stage === data.status ? "is-current" : ""}>{stage}</span>)}</div><Facts items={[["Payroll month", day(data.period)], ["Status", data.status], ["Employees", data.lines.length], ["Gross pay", `KES ${money(data.totals.gross_cash)}`], ["Net payroll", `KES ${money(data.totals.net_pay)}`], ["Employer cost", `KES ${money(data.totals.employer_cost)}`]]} />
      {data.missing_identifiers.length > 0 && <Alert type="warning" showIcon message={`${data.missing_identifiers.length} employee profiles need statutory identifiers. Complete the personnel files and recalculate this draft before submission.`} />}
      <Space wrap style={{ marginBlock: 16 }}><Button icon={<DownloadOutlined />} loading={Boolean(download.busy)} onClick={() => download.download(`people/payroll/${id}/export`, `payroll-${data.period}.csv`)}>Payroll & statutory schedule</Button>
        {data.status === "Draft" && roleMatches(role, HR_MANAGERS) && <Button type="primary" onClick={() => { form.resetFields(); setAction("submit"); }}>Submit for approval</Button>}
        {data.status === "Pending Approval" && <><Button type="primary" onClick={() => { form.resetFields(); setAction("approve"); }}>Approve payroll</Button><Button onClick={() => { form.resetFields(); setAction("return"); }}>Return to draft</Button></>}
        {data.status === "Approved" && roleMatches(role, ["admin", "finance", "managing_director"]) && <Button type="primary" onClick={() => { form.resetFields(); setAction("paid"); }}>Record salary payment</Button>}
        {["Approved", "Paid"].includes(data.status) && roleMatches(role, ["admin", "finance", "managing_director"]) && <Button onClick={() => { form.resetFields(); setAction("remittance"); }}>Record statutory remittance</Button>}
      </Space>
      <Panel flush><DataTable columns={[{ key: "employee_name", label: "Employee" }, { key: "gross_cash", label: "Gross", kind: "money" }, { key: "paye", label: "PAYE", kind: "money" }, { key: "nssf_employee", label: "NSSF", kind: "money" }, { key: "shif", label: "SHIF", kind: "money" }, { key: "ahl_employee", label: "AHL", kind: "money" }, { key: "net_pay", label: "Net pay", kind: "money" }]} rows={data.lines.map((line: Row) => ({ ...line.snapshot, id: line.id, employee_name: line.snapshot.employee.name }))} actions={(row) => <Button onClick={() => download.download(`people/payslips/${row.id}`, `payslip-${row.id}.pdf`)}>Payslip PDF</Button>} /></Panel>
      <Panel title="Statutory remittance evidence" flush><DataTable columns={[{ key: "kind", label: "Liability" }, { key: "amount", label: "Amount", kind: "money" }, { key: "paid_on", label: "Remitted", kind: "date" }, { key: "reference", label: "Payment reference" }]} rows={data.remittances} empty="No statutory payments have been recorded" /></Panel>
    </>}</Loaded>
    <Modal open={Boolean(action)} title={action === "remittance" ? "Record an actual statutory payment" : "Payroll decision"} onCancel={() => setAction(undefined)} confirmLoading={busy} destroyOnHidden onOk={async () => { const values = await form.validateFields().catch(() => undefined); if (!values) return; const path = action === "remittance" ? `people/payroll/${id}/remittances` : `people/payroll/${id}/transition`; if (await run(() => erp.post(path, action === "remittance" ? values : { ...clean(values), action }), "Payroll updated")) setAction(undefined); }}>
      <p>Approval requires someone who did not prepare this run and is not receiving pay in it. Record payments only after they have actually been made.</p>
      <Form form={form} layout="vertical" preserve={false} initialValues={{ paid_on: today() }}>{action === "remittance" ? <><Form.Item name="kind" label="Liability" rules={[{ required: true }]}><Select options={["PAYE", "NSSF", "SHIF", "AHL", "NITA"].map((value) => ({ value, label: value }))} /></Form.Item><Fields fields={[field("paid_on", "Actual remittance date", "date", true), field("reference", "Payment reference", undefined, true)]} /></> : <><Fields fields={[field("note", "Review note", "area", true)]} />{action === "paid" && <Fields fields={[field("paid_on", "Actual salary payment date", "date", true), field("payment_reference", "Bank / payment reference", undefined, true)]} />}</>}</Form>
    </Modal>
  </Modal>;
}

export function PayrollPage() {
  const runs = useErp<Row[]>("people/payroll");
  const structures = useErp<Row[]>("people/salary-structures");
  const people = useErp<Row[]>("people/payroll-options");
  const rules = useErp<Row>("people/payroll-rules");
  const { role } = useWorkspace();
  const [salary, setSalary] = useState(false);
  const [creating, setCreating] = useState(false);
  const [selected, setSelected] = useState<number>();
  const [ending, setEnding] = useState<Row>();
  const [form] = Form.useForm();
  const [endForm] = Form.useForm();
  const { busy, run } = useSubmit();
  const manage = roleMatches(role, HR_MANAGERS);
  return <Page title="Kenyan payroll" note="Effective salary structures, statutory calculations, independent approval, private payslips and remittance evidence." actions={manage && <><Button onClick={() => setSalary(true)}>Assign salary structure</Button><Button type="primary" onClick={() => { form.resetFields(); setCreating(true); }}>Calculate monthly payroll</Button></>}>
    <Tabs items={[
      { key: "runs", label: "Payroll runs", children: <Loaded query={runs}>{(rows) => <Panel flush><DataTable columns={[{ key: "period", label: "Month", kind: "date" }, { key: "status", label: "Status", kind: "status" }, { key: "employees", label: "Employees", kind: "number" }, { key: "net_pay", label: "Net payroll (KES)", kind: "money" }, { key: "employer_cost", label: "Employer cost (KES)", kind: "money" }]} rows={rows} actions={(row) => <Button onClick={() => setSelected(row.id)}>Open payroll</Button>} empty="Assign confirmed salaries, then calculate the first payroll" /></Panel>}</Loaded> },
      { key: "structures", label: "Salary structures", children: <Loaded query={structures}>{(rows) => <Panel flush><DataTable columns={[{ key: "employee_name", label: "Employee" }, { key: "effective_from", label: "From", kind: "date" }, { key: "effective_until", label: "Until", kind: "date" }, { key: "basic", label: "Basic pay", kind: "money" }, { key: "allowances", label: "Regular allowances", kind: "money" }]} rows={rows.map((r) => ({ ...r, basic: r.values.basic_pay, allowances: r.values.regular_allowances }))} actions={manage ? (row) => <Button onClick={() => { setEnding(row); endForm.resetFields(); }}>End assignment</Button> : undefined} empty="No salaries have been supplied" /></Panel>}</Loaded> },
      { key: "rules", label: "Statutory rules", children: <Loaded query={rules}>{(data) => <Panel title={data.version}><Facts items={[["Verified through", data.valid_until], ["NSSF rate (each party)", "6%"], ["NSSF lower / upper earnings", `${data.nssf_lower} / ${data.nssf_upper}`], ["SHIF", "2.75%, minimum KES 300"], ["Housing levy (each party)", "1.5% of qualifying earnings"], ["Personal relief", "KES 2,400, eligible residents"], ["NITA", "KES 50, employer only"]]} /><p>PAYE uses the progressive 10%, 25%, 30%, 32.5% and 35% bands. Pension, eligible mortgage interest, SHIF, housing levy and post-retirement medical deductions are applied before PAYE; eligible insurance relief is applied after tax.</p><p>Regular cash pay forms the default housing levy base. Bonuses and non-cash benefits are separate. Any base override requires evidence. Benefit valuations and relief eligibility must be confirmed in the salary structure.</p><p>Payroll schedules support reconciliation and filing preparation. Salary transfers and statutory filing are completed through the bank and government portals.</p><Space wrap>{Object.entries(data.sources || {}).map(([name, url]) => <a key={name} href={String(url)} target="_blank" rel="noreferrer">{name.toUpperCase()} source</a>)}</Space></Panel>}</Loaded> },
    ]} />
    {salary && <SalaryForm close={() => setSalary(false)} />}{selected && <PayrollDetail id={selected} close={() => setSelected(undefined)} />}
    <Modal open={creating} title="Calculate monthly payroll" onCancel={() => setCreating(false)} confirmLoading={busy} okText="Calculate draft" destroyOnHidden onOk={async () => { const values = await form.validateFields().catch(() => undefined); if (values) { const result = await run(() => erp.post<Row>("people/payroll", values), "Draft payroll calculated"); if (result) { setCreating(false); setSelected(result.id); } } }}><Form form={form} layout="vertical" preserve={false} initialValues={{ period: month() }}><Fields fields={[field("period", "Payroll month (first day)", "date", true)]} /><EmployeeSelect people={people.data || []} name="employee_ids" multiple /><p>Each selected employee needs an effective salary structure. An independent approver must review this run before employees can download payslips.</p></Form></Modal>
    <Modal open={Boolean(ending)} title="End salary assignment" onCancel={() => setEnding(undefined)} confirmLoading={busy} destroyOnHidden onOk={async () => { const values = await endForm.validateFields().catch(() => undefined); if (values && await run(() => erp.post(`people/salary-structures/${ending?.id}/end?ends_on=${values.ends_on}`), "Salary assignment ended")) setEnding(undefined); }}><Form form={endForm} layout="vertical" preserve={false}><Fields fields={[field("ends_on", "Last effective date", "date", true)]} /></Form></Modal>
  </Page>;
}
