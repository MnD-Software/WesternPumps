import { createContext, useContext, useEffect, useMemo, useRef, useState, type PointerEvent } from "react";
import { App, Button, Checkbox, Form, Input, InputNumber, Select, Space, Upload, type FormInstance } from "antd";
import { CameraOutlined, DeleteOutlined, PlusOutlined, UploadOutlined } from "@ant-design/icons";
import { useQueryClient } from "@tanstack/react-query";
import { erp, type ErpRow, type Option } from "../api/erp";
import { getApiErrorMessage } from "../api/error";
import { useErp, useWorkspace, type RecordRef } from "./context";
import type { Field, Source } from "./modules";

type Picked = Record<string, Option | undefined>;
type FormScope = { picked: Picked; pick: (name: string, option?: Option) => void; record?: RecordRef };
const FormScopeContext = createContext<FormScope>({ picked: {}, pick: () => undefined });

/** Remembers the details of chosen options, so one field can narrow another. */
export function FieldScope({ record, children }: { record?: RecordRef; children: React.ReactNode }) {
  const [picked, setPicked] = useState<Picked>({});
  const value = useMemo<FormScope>(() => ({
    picked, record,
    pick: (name, option) => setPicked((current) => (current[name]?.id === option?.id ? current : { ...current, [name]: option })),
  }), [picked, record]);
  return <FormScopeContext.Provider value={value}>{children}</FormScopeContext.Provider>;
}
export const useFieldScope = () => useContext(FormScopeContext);

export function useDebounced<T>(value: T, delay = 250) {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay]);
  return settled;
}

type PickerProps = { id?: string; source: Source; name: string; label: string; value?: number | number[]; onChange?: (value?: number | number[]) => void; multiple?: boolean; optional?: boolean; values?: Record<string, any> };

/** Searches the server as you type, so nobody needs to know a record number. */
export function Picker({ id, source, name, label, value, onChange, multiple, optional, values = {} }: PickerProps) {
  const { picked, pick } = useFieldScope();
  const [words, setWords] = useState("");
  const q = useDebounced(words);
  const narrowing = Object.entries(source.from || {}).map(([param, from]) => {
    const [field, detail] = from.replace("@", "").split(".");
    return { param, field, value: from.startsWith("@") ? picked[field]?.[detail] : values[field] };
  });
  const missing = narrowing.find((item) => item.value === undefined || item.value === null || item.value === "");
  const selected = typeof value === "number" ? value : undefined;
  const { data = [], isFetching, error } = useErp<Option[]>(missing ? null : `options/${source.kind}`, { ...source.params, ...Object.fromEntries(narrowing.map((item) => [item.param, item.value])), q, selected });
  const chosen = selected === undefined ? undefined : data.find((option) => option.id === selected);

  useEffect(() => {
    if (chosen) pick(name, chosen);
    else if (value === undefined || value === null) pick(name, undefined);
    // `pick` ignores repeats, so this settles after one pass.
  }, [chosen, name, pick, value]);

  // A choice made under an earlier customer or project no longer applies.
  const narrowedBy = JSON.stringify(narrowing.map((item) => item.value));
  const previous = useRef(narrowedBy);
  useEffect(() => {
    if (previous.current !== narrowedBy && previous.current !== JSON.stringify(narrowing.map(() => undefined)) && value !== undefined) onChange?.(undefined);
    previous.current = narrowedBy;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [narrowedBy]);

  return <Select
    id={id} showSearch filterOption={false} allowClear={optional} mode={multiple ? "multiple" : undefined} disabled={Boolean(missing)} loading={isFetching} value={value as any}
    placeholder={missing ? `Choose the ${missing.field.replace(/_id$/, "").replace(/_/g, " ").replace("lead", "opportunity")} first` : `Search ${label.toLowerCase()}`}
    onSearch={setWords} onChange={(next) => { setWords(""); onChange?.(next ?? undefined); }}
    notFoundContent={error ? getApiErrorMessage(error, "Choices could not be loaded") : isFetching ? "Searching…" : words ? "No match" : "Nothing to choose from yet"}
    options={data.map((option) => ({ value: option.id, label: option.label, detail: option.detail }))}
    optionRender={(option) => <div className="wk-option"><span>{option.label}</span>{option.data.detail && <small>{option.data.detail}</small>}</div>}
  />;
}

const ACCEPT = { image: "image/png,image/jpeg,image/webp", any: ".pdf,.png,.jpg,.jpeg,.webp" };

/** Photographs from a phone are often over the limit; they are scaled before upload. */
export async function readyToUpload(file: File): Promise<File> {
  if (!file.type.startsWith("image/") || file.size < 2_500_000) return file;
  try {
    const image = await createImageBitmap(file);
    const scale = Math.min(1, 2400 / Math.max(image.width, image.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(image.width * scale);
    canvas.height = Math.round(image.height * scale);
    canvas.getContext("2d")!.drawImage(image, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.85));
    return blob && blob.size < file.size ? new File([blob], file.name.replace(/\.\w+$/, ".jpg"), { type: "image/jpeg" }) : file;
  } catch {
    return file;
  }
}

export function UploadButton({ target, accept = "any", label, onUploaded }: { target: RecordRef; accept?: "image" | "any"; label?: string; onUploaded: (document: ErpRow) => void }) {
  const { message } = App.useApp();
  const client = useQueryClient();
  const [busy, setBusy] = useState(false);
  return <Upload accept={ACCEPT[accept]} showUploadList={false} disabled={busy} beforeUpload={(file) => {
    void (async () => {
      setBusy(true);
      try {
        const saved = await erp.upload(target.kind, target.id, await readyToUpload(file));
        await client.invalidateQueries({ queryKey: ["erp", `documents/${target.kind}/${target.id}`] });
        message.success(`${saved.filename} uploaded`);
        onUploaded(saved);
      } catch (error) {
        message.error(getApiErrorMessage(error, "The file was not uploaded. Check your connection and try again."), 6);
      } finally {
        setBusy(false);
      }
    })();
    return false;
  }}><Button loading={busy} icon={accept === "image" ? <CameraOutlined /> : <UploadOutlined />}>{label || (accept === "image" ? "Take or choose a photo" : "Upload a file")}</Button></Upload>;
}

function DocumentInput({ id, field, values, value, onChange }: { id?: string; field: Field; values: Record<string, any>; value?: number; onChange?: (value?: number) => void }) {
  const { record } = useFieldScope();
  const target = field.attachTo && field.attachTo.field !== "@record" ? { kind: field.attachTo.kind, id: Number(values[field.attachTo.field]) } : record;
  const { data = [] } = useErp<ErpRow[]>(target?.id ? `documents/${target.kind}/${target.id}` : null);
  const usable = data.filter((item) => !item.replaced_by && (field.accept !== "image" || String(item.mime_type).startsWith("image/")));
  const [address, setAddress] = useState<string>();
  useEffect(() => {
    if (!value || field.accept !== "image") { setAddress(undefined); return; }
    let made: string | undefined;
    let active = true;
    erp.blob(`document/${value}/preview`).then((blob) => { if (active) { made = URL.createObjectURL(blob); setAddress(made); } }).catch(() => undefined);
    return () => { active = false; if (made) URL.revokeObjectURL(made); };
  }, [value, field.accept]);
  const previous = useRef(target?.id);
  useEffect(() => {
    if (previous.current && previous.current !== target?.id && value) onChange?.(undefined);
    previous.current = target?.id;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [target?.id]);
  if (!target?.id) return <p className="wk-muted" id={id}>Choose the {field.attachTo?.field.replace(/_id$/, "").replace(/_/g, " ")} first.</p>;
  return <div className="wk-document-input">
    <Space wrap>
      <UploadButton target={target} accept={field.accept} onUploaded={(saved) => onChange?.(saved.id)} />
      {usable.length > 0 && <Select id={id} style={{ minWidth: 220 }} allowClear placeholder="or use an attached file" value={value} onChange={(next) => onChange?.(next ?? undefined)} options={usable.map((item) => ({ value: item.id, label: item.filename }))} />}
    </Space>
    {address && <img src={address} alt={field.label} />}
  </div>;
}

/** Draws with a finger, pen or mouse. The value is a PNG, uploaded when the form is saved. */
function SignatureInput({ id, value, onChange }: { id?: string; value?: File; onChange?: (value?: File) => void }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const drawing = useRef(false);
  useEffect(() => {
    const element = canvas.current!;
    const ratio = window.devicePixelRatio || 1;
    element.width = element.clientWidth * ratio;
    element.height = element.clientHeight * ratio;
    clear();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const brush = () => {
    const context = canvas.current!.getContext("2d")!;
    const ratio = window.devicePixelRatio || 1;
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    context.lineWidth = 2.2;
    context.lineCap = "round";
    context.lineJoin = "round";
    context.strokeStyle = "#14202f";
    return context;
  };
  function clear() {
    const context = brush();
    context.fillStyle = "#fff";
    context.fillRect(0, 0, canvas.current!.clientWidth, canvas.current!.clientHeight);
  }
  const at = (event: PointerEvent) => { const box = canvas.current!.getBoundingClientRect(); return [event.clientX - box.left, event.clientY - box.top] as const; };
  return <div className="wk-signature">
    <canvas ref={canvas} id={id} role="img" aria-label={value ? "Signature captured" : "Sign here"}
      onPointerDown={(event) => { canvas.current!.setPointerCapture(event.pointerId); drawing.current = true; const context = brush(); context.beginPath(); context.moveTo(...at(event)); }}
      onPointerMove={(event) => { if (!drawing.current) return; const context = brush(); context.lineTo(...at(event)); context.stroke(); }}
      onPointerUp={() => { if (!drawing.current) return; drawing.current = false; canvas.current!.toBlob((blob) => { if (blob) onChange?.(new File([blob], "customer-signature.png", { type: "image/png" })); }, "image/png"); }} />
    <Button size="small" onClick={() => { clear(); onChange?.(undefined); }}>Clear</Button>
  </div>;
}

const required = (field: Field) => {
  if (field.optional) return [];
  if (field.type === "check") return [{ validator: (_: unknown, value: unknown) => (value === true ? Promise.resolve() : Promise.reject(new Error("Confirm this before continuing"))) }];
  return [{ required: true, whitespace: !field.type || field.type === "text" || field.type === "area", message: `${field.label.replace(/ \(.*\)$/, "")} is needed` }];
};

export function FieldInput({ field, values, name }: { field: Field; values: Record<string, any>; name?: Array<string | number> }) {
  const { context } = useWorkspace();
  let input: React.ReactNode;
  switch (field.type) {
    case "pick": input = <Picker source={field.source!} name={name ? name.join(".") : field.name} label={field.label} multiple={field.multiple} optional={field.optional} values={values} />; break;
    case "region": input = <Select placeholder="Choose a region" options={(context?.regions || []).map((value) => ({ value, label: value }))} showSearch />; break;
    case "select": input = <Select mode={field.multiple ? "multiple" : undefined} allowClear={field.optional} placeholder={field.placeholder || "Choose"} options={(field.options || []).map((option) => (typeof option === "string" ? { value: option, label: option } : (option as any)))} />; break;
    case "check": input = <Checkbox>{field.label}</Checkbox>; break;
    case "number": input = <InputNumber className="wk-wide" min={field.min} max={field.max} precision={0} inputMode="numeric" />; break;
    case "money": input = <InputNumber<string | number> className="wk-wide" min={field.min} max={field.max} precision={2} stringMode inputMode="decimal" formatter={grouped} parser={(value) => (value || "").replace(/,/g, "")} />; break;
    case "decimal": input = <InputNumber className="wk-wide" min={field.min} max={field.max} stringMode inputMode="decimal" />; break;
    case "area": input = <Input.TextArea autoSize={{ minRows: 3, maxRows: 10 }} placeholder={field.placeholder} />; break;
    case "date": input = <Input type="date" />; break;
    case "datetime": input = <Input type="datetime-local" />; break;
    case "password": input = <Input.Password autoComplete="new-password" />; break;
    case "document": input = <DocumentInput field={field} values={values} />; break;
    case "signature": input = <SignatureInput />; break;
    default: input = <Input maxLength={255} placeholder={field.placeholder} />;
  }
  return <Form.Item name={name || field.name} label={field.type === "check" ? undefined : field.label} valuePropName={field.type === "check" ? "checked" : "value"} extra={field.help} rules={required(field)} initialValue={field.initial}>{input}</Form.Item>;
}

/** 1234567.5 -> 1,234,567.5 while typing. */
function grouped(value: unknown) {
  const [whole, ...rest] = String(value ?? "").split(".");
  return [whole.replace(/\B(?=(\d{3})+(?!\d))/g, ","), ...rest].join(".");
}

export const visible = (fields: Field[], values: Record<string, any>) => fields.filter((field) => !field.show || field.show(values));

export function Fields({ form, fields }: { form: FormInstance; fields: Field[] }) {
  const values = Form.useWatch([], form) || {};
  return <div className="wk-fields">{visible(fields, values).map((field) => <div key={field.name} className={["area", "document", "signature", "check"].includes(field.type || "") ? "is-wide" : undefined}><FieldInput field={field} values={values} /></div>)}</div>;
}

export function LineItems({ name, title, fields, initial }: { name: string; title: string; fields: Field[]; initial?: Record<string, unknown> }) {
  return <Form.List name={name} rules={[{ validator: (_, rows) => (rows?.length ? Promise.resolve() : Promise.reject(new Error("Add at least one row"))) }]}>
    {(rows, { add, remove }, { errors }) => <fieldset className="wk-lines"><legend>{title}</legend>
      {rows.map((row, index) => <div className="wk-line" key={row.key}>
        <div className="wk-fields">{fields.map((field) => <div key={field.name}><FieldInput field={field} values={{}} name={[row.name, field.name]} /></div>)}</div>
        <Button type="text" icon={<DeleteOutlined />} aria-label={`Remove row ${index + 1}`} disabled={rows.length === 1} onClick={() => remove(row.name)} />
      </div>)}
      <Form.ErrorList errors={errors} />
      <Button icon={<PlusOutlined />} onClick={() => add({ ...initial })}>Add a row</Button>
    </fieldset>}
  </Form.List>;
}

/** Saving again after an error must not upload the same signature twice. */
const signatures = new WeakMap<File, number>();
async function signatureId(file: File, record: RecordRef) {
  if (!signatures.has(file)) signatures.set(file, (await erp.upload(record.kind, record.id, file)).id);
  return signatures.get(file)!;
}

/** The values the API expects: only fields on screen, no empties, times in UTC. */
export async function toBody(fields: Field[], values: Record<string, any>, record?: RecordRef) {
  const body: Record<string, any> = {};
  for (const field of visible(fields, values)) {
    const value = values[field.name];
    if (value === undefined || value === null || value === "" || (Array.isArray(value) && !value.length)) continue;
    if (field.type === "datetime") body[field.name] = new Date(value).toISOString();
    else if (field.type === "signature" && record) body[field.name] = await signatureId(value as File, record);
    else body[field.name] = typeof value === "string" ? value.trim() : value;
  }
  return body;
}
