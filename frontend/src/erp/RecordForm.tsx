import { useEffect, useState } from "react";
import { App, Alert, Button, Checkbox, Drawer, Form, Grid, Radio, Select, Space, type FormInstance } from "antd";
import { DeleteOutlined, PlusOutlined } from "@ant-design/icons";
import { erp, type ErpRow } from "../api/erp";
import { useErp, useSubmit, useWorkspace } from "./context";
import { FieldInput, Fields, FieldScope, LineItems, toBody, useFieldScope } from "./fields";
import { localInput, money, today } from "./format";
import { CUSTOMER_FIELDS, MODULES, type Field, type Module } from "./modules";

const CUSTOMER: Module = { label: "Customers", one: "customer", writers: [], columns: [], fields: CUSTOMER_FIELDS, help: "The main contact is added to the customer's contact list." };
const PPE = [["boots", "Safety boots"], ["garments", "Protective garments or coveralls"], ["helmet", "Safety helmet"], ["gloves", "Protective gloves"]] as const;
const confirmed = [{ validator: (_: unknown, value: unknown) => (value === true ? Promise.resolve() : Promise.reject(new Error("Confirm this before submitting"))) }];

/** Sensible starting values; everything stays editable. */
function defaults(kind: string): Record<string, any> {
  const start = new Date();
  start.setMinutes(0, 0, 0);
  const end = new Date(start.getTime() + 10 * 3_600_000);
  switch (kind) {
    case "permits": return { jra: [{ pre_risk: "Medium", post_risk: "Low" }], valid_from: localInput(start), valid_until: localInput(end) };
    case "quotations": return { lines: [{ type: "item", discount: 0, quantity: 1 }] };
    case "requisitions": return { lines: [{ quantity: 1 }] };
    case "attendance": return { attended_on: today(), status: "Attended" };
    case "receipts": return { received_on: today() };
    case "perdiem-payments": return { paid_on: today() };
    case "site-surveys": return { surveyed_on: today() };
    case "incidents": return { occurred_on: today() };
    case "expenses": return { incurred_on: today() };
    default: return {};
  }
}

function QuotationLines({ form }: { form: FormInstance }) {
  const { picked } = useFieldScope();
  const lines: Array<Record<string, any>> = Form.useWatch("lines", form) || [];
  const worked = lines.map((line, index) => {
    const option = line?.type === "item" ? picked[`${index}.part_id`] : undefined;
    const cost = line?.type === "service" ? Number(line.unit_cost || 0) : option?.unit_cost === undefined || option?.unit_cost === null ? undefined : Number(option.unit_cost);
    const quantity = Number(line?.quantity || 0);
    const net = Number(line?.unit_price || 0) * quantity * (1 - Number(line?.discount || 0) / 100);
    return { net, cost: cost === undefined ? undefined : cost * quantity, unitCost: cost, available: option?.available as number | undefined, quantity };
  });
  const total = worked.reduce((sum, line) => sum + line.net, 0);
  const known = worked.every((line, index) => line.cost !== undefined || !lines[index]?.part_id);
  const cost = worked.reduce((sum, line) => sum + (line.cost || 0), 0);
  const part: Field = { name: "part_id", label: "Inventory item", type: "pick", source: { kind: "parts" } };
  const amounts: Field[] = [{ name: "quantity", label: "Quantity", type: "number", min: 1 }, { name: "unit_price", label: "Selling price (KES)", type: "money", min: 0.01 }, { name: "discount", label: "Discount (%)", type: "money", min: 0, max: 100, optional: true }];
  return <Form.List name="lines" rules={[{ validator: (_, rows) => (rows?.length ? Promise.resolve() : Promise.reject(new Error("Add at least one line"))) }]}>
    {(rows, { add, remove }, { errors }) => <fieldset className="wk-lines"><legend>Quotation lines</legend>
      {rows.map((row, index) => {
        const line = lines[row.name] || {};
        const result = worked[row.name];
        return <div className="wk-line" key={row.key}><div>
          <Form.Item name={[row.name, "type"]} initialValue="item" className="wk-tight"><Radio.Group size="small" optionType="button" options={[{ value: "item", label: "Inventory item" }, { value: "service", label: "Service or labour" }]} /></Form.Item>
          <div className="wk-fields">
            {line.type === "service"
              ? <><div className="is-wide"><FieldInput field={{ name: "description", label: "Description" }} values={{}} name={[row.name, "description"]} /></div><div><FieldInput field={{ name: "unit_cost", label: "Your cost per unit (KES)", type: "money", min: 0 }} values={{}} name={[row.name, "unit_cost"]} /></div></>
              : <div className="is-wide"><FieldInput field={part} values={{}} name={[row.name, "part_id"]} /></div>}
            {amounts.map((field) => <div key={field.name}><FieldInput field={field} values={{}} name={[row.name, field.name]} /></div>)}
          </div>
          {result && <p className="wk-line-sum">Line total <strong>KES {money(result.net)}</strong>{result.unitCost !== undefined && <span>Cost {money(result.unitCost)} each</span>}
            {result.available !== undefined && result.quantity > result.available && <span className="wk-warn">Only {result.available} available. The rest must be procured.</span>}
            {line.part_id && result.unitCost === undefined && <span className="wk-warn">This item has no recorded cost and cannot be quoted yet.</span>}</p>}
        </div><Button type="text" icon={<DeleteOutlined />} aria-label={`Remove line ${index + 1}`} disabled={rows.length === 1} onClick={() => remove(row.name)} /></div>;
      })}
      <Form.ErrorList errors={errors} />
      <div className="wk-line-foot"><Button icon={<PlusOutlined />} onClick={() => add({ type: "item", discount: 0, quantity: 1 })}>Add a line</Button>
        <p>Total before tax <strong>KES {money(total)}</strong>{known && total > 0 && <> · Margin <strong>{(((total - cost) / total) * 100).toFixed(1)}%</strong></>}</p></div>
    </fieldset>}
  </Form.List>;
}

/** A supplier prices exactly what the requisition asks for. */
function OfferLines({ form }: { form: FormInstance }) {
  const requisitionId = Form.useWatch("requisition_id", form);
  const { data } = useErp<ErpRow>(requisitionId ? `record/requisitions/${requisitionId}` : null);
  const prices: Record<string, string> = Form.useWatch("prices", form) || {};
  if (!requisitionId) return <p className="wk-muted">Choose the requisition to see the items to price.</p>;
  if (!data) return null;
  const total = data.lines.reduce((sum: number, line: any) => sum + Number(prices[line.part_id] || 0) * line.quantity, 0);
  return <fieldset className="wk-lines"><legend>Quoted prices</legend>
    {data.lines.map((line: any) => <div className="wk-line wk-line--price" key={line.part_id}><div><strong>{line.part || `Item ${line.part_id}`}</strong><small>{line.quantity} needed</small></div>
      <FieldInput field={{ name: String(line.part_id), label: "Unit price (KES)", type: "money", min: 0 }} values={{}} name={["prices", String(line.part_id)]} /></div>)}
    <div className="wk-line-foot"><span /><p>Offer total <strong>KES {money(total)}</strong></p></div>
  </fieldset>;
}

function GateLoad({ form }: { form: FormInstance }) {
  const permitId = Form.useWatch("permit_id", form);
  const { data } = useErp<{ dispatches: any[]; stock_requests: any[] }>(permitId ? "gate-options" : null, { permit_id: permitId });
  if (!permitId) return <p className="wk-muted">Choose the permit to see the loads it can take out.</p>;
  const groups = [["dispatch", "Regional spares", data?.dispatches], ["request", "Issued project stock", data?.stock_requests]] as const;
  const empty = data && !data.dispatches.length && !data.stock_requests.length;
  return <Form.Item name="load" label="Load" rules={[{ required: true, message: "Choose the load" }]} extra={empty ? "Nothing is cleared to leave under this permit. Stores must issue the project's stock request, or a regional dispatch must be waiting." : undefined}>
    <Select placeholder="Choose the load" disabled={empty} options={groups.filter(([, , rows]) => rows?.length).map(([key, label, rows]) => ({ label, options: rows!.map((row) => ({ value: `${key}:${row.id}`, label: `${row.label} (${row.detail})` })) }))} />
  </Form.Item>;
}

function PpeChecks() {
  return <fieldset className="wk-lines"><legend>Full-attire check</legend><div className="wk-checks">
    {PPE.map(([key, label]) => <Form.Item key={key} name={["ppe", key]} valuePropName="checked" rules={confirmed}><Checkbox>{label}</Checkbox></Form.Item>)}
    <Form.Item name="jra_signed" valuePropName="checked" rules={confirmed}><Checkbox>I have read the job risk analysis with the technician and they accept it</Checkbox></Form.Item>
  </div></fieldset>;
}

async function payload(kind: string, module: Module, values: Record<string, any>) {
  const body = await toBody(module.fields, values);
  delete body.charge;
  switch (kind) {
    case "permits": return { ...body, jra: values.jra, jra_signed: true, ppe: values.ppe };
    case "quotations": return { ...body, lines: values.lines.map((line: any) => ({ ...(line.type === "service" ? { description: line.description, unit_cost: line.unit_cost } : { part_id: line.part_id }), quantity: line.quantity, unit_price: line.unit_price, discount: line.discount ?? 0 })) };
    case "vendor-quotes": return { ...body, lines: Object.entries(values.prices).map(([part, cost]) => ({ part_id: Number(part), unit_cost: cost })) };
    case "requisitions": return { ...body, lines: values.lines };
    case "gate-passes": {
      const [type, id] = values.load.split(":");
      return { ...body, [type === "dispatch" ? "dispatch_id" : "stock_request_id"]: Number(id) };
    }
    case "checklist": return { ...body, titles: values.titles.split("\n").map((title: string) => title.trim()).filter(Boolean) };
    default: return body;
  }
}

export default function RecordForm() {
  const workspace = useWorkspace();
  const { form: request, closeForm, context } = workspace;
  const { modal } = App.useApp();
  const screens = Grid.useBreakpoint();
  const [form] = Form.useForm();
  const { busy, run } = useSubmit();
  const [touched, setTouched] = useState(false);
  const kind = request?.kind;
  const module = kind === "customers" ? CUSTOMER : kind ? MODULES[kind] : undefined;

  useEffect(() => {
    if (!request) return;
    form.resetFields();
    setTouched(false);
    form.setFieldsValue({ region: workspace.region || (context?.regions.length === 1 ? context.regions[0] : undefined), ...defaults(request.kind), ...request.initial });
    // Filled once when the form opens; changing the region filter must not reset typing.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [request]);

  if (!kind || !module) return null;

  function close() {
    if (!touched || busy) { if (!busy) closeForm(); return; }
    modal.confirm({ title: "Leave without saving?", content: "What you entered will be lost.", okText: "Leave", okButtonProps: { danger: true }, cancelText: "Keep editing", onOk: closeForm });
  }

  async function save() {
    const values = await form.validateFields().catch((problem) => {
      const first = problem?.errorFields?.[0]?.name;
      if (first) form.scrollToField(first, { block: "center" });
      return undefined;
    });
    if (!values) return;
    const saved = await run(async () => erp.post(kind === "customers" ? "crm/customers" : kind!, await payload(kind!, module!, values)),
      (result: any) => (Array.isArray(result) ? `${result.length} check${result.length === 1 ? "" : "s"} added` : kind === "customers" ? `${result.name} added` : `${result.document_no} saved`));
    if (!saved) return;
    closeForm();
    if (kind === "customers") workspace.go(`customers/${saved.id}`);
    else if (!Array.isArray(saved) && !request?.initial?.stay) workspace.open(kind!, saved.id);
  }

  return <Drawer open title={`New ${module.one}`} onClose={close} maskClosable={false} width={screens.md === false ? "100%" : module.wide ? 860 : 600} destroyOnHidden
    footer={<Space><Button type="primary" loading={busy} onClick={() => void save()}>Save {module.one}</Button><Button disabled={busy} onClick={close}>Cancel</Button></Space>}>
    <Form form={form} layout="vertical" requiredMark={false} scrollToFirstError onValuesChange={() => setTouched(true)} disabled={busy}>
      <FieldScope>
        {module.help && <Alert type="info" message={module.help} style={{ marginBottom: 18 }} />}
        <Fields form={form} fields={module.fields} />
        {kind === "quotations" && <QuotationLines form={form} />}
        {kind === "vendor-quotes" && <OfferLines form={form} />}
        {kind === "gate-passes" && <GateLoad form={form} />}
        {module.lines && <LineItems {...module.lines} />}
        {kind === "permits" && <PpeChecks />}
      </FieldScope>
    </Form>
  </Drawer>;
}
