import { api } from "./client";

export type ErpRow = Record<string, any> & { id: number; document_no?: string; region?: string; status?: string; labels?: Record<string, string> };
export type Option = { id: number; label: string; detail?: string; region?: string } & Record<string, any>;
export type ErpContext = {
  regions: string[];
  modules: string[];
  role: string;
  configured: boolean;
  workspace: string;
  /** Pages other than module lists that this role can open here. */
  views: string[];
  reports: Array<{ value: string; label: string; dates: "none" | "day" | "range" }>;
  navigation: Array<{ title: string; modules: string[] }>;
  user: { id: number; name: string };
  applications: Array<{ key: string; title: string; subtitle: string }>;
  default_tax_rate: string | null;
  settings: Record<string, any> | null;
};
export type TablePage = { total: number; page: number; page_size: number; statuses: string[]; rows: ErpRow[] };
export type AlertItem = {
  key: string; severity: "critical" | "warning" | "info"; title: string; detail: string; region: string; module: string;
  record_id: number; workspace: string | null; document_no: string | null; read?: boolean;
};
export type ReportColumn = { key: string; label: string; kind: "money" | "percent" | "flag" | "number" | "text" };
export type ChartData = {
  key: string; title: string; unit: string; form: "bar" | "line" | "stacked"; series: string[]; report: string | null;
  data: Array<{ label: string } & Record<string, number | string>>;
};
export type Dashboard = {
  title: string;
  cards: Array<{ label: string; value: string | number; kind: "money" | "number"; module: string | null; status: string | null; tone: string | null }>;
  alerts: AlertItem[];
  alert_total: number;
  charts: ChartData[];
  tables: Array<{ key: string; title: string; report: string; columns: ReportColumn[]; rows: Array<Record<string, any>> }>;
};
export type Params = Record<string, string | number | boolean | null | undefined>;

const url = (path: string) => `/api/erp/${path}`;
/** Empty filters are left out, so "all regions" sends no region. */
const filled = (params?: Params) => Object.fromEntries(Object.entries(params || {}).filter(([, value]) => value !== undefined && value !== null && value !== ""));

/** A file request that fails still carries its JSON reason; turn the blob back into it. */
async function readable(error: any): Promise<never> {
  const data = error?.response?.data;
  if (data instanceof Blob) {
    try {
      error.response.data = JSON.parse(await data.text());
    } catch {
      error.response.data = undefined;
    }
  }
  throw error;
}

export const erp = {
  get: async <T = any>(path: string, params?: Params) => (await api.get<T>(url(path), { params: filled(params) })).data,
  post: async <T = any>(path: string, body: unknown = {}) => (await api.post<T>(url(path), body)).data,
  put: async <T = any>(path: string, body: unknown) => (await api.put<T>(url(path), body)).data,
  remove: async <T = any>(path: string) => (await api.delete<T>(url(path))).data,
  blob: async (path: string, params?: Params): Promise<Blob> =>
    (await api.get(url(path), { params: filled(params), responseType: "blob" }).catch(readable)).data,
  upload: async (kind: string, id: number, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return (await api.post<ErpRow>(url(`documents/${kind}/${id}`), form)).data;
  },
  download: async (path: string, filename: string, params?: Params) => {
    const link = document.createElement("a");
    const address = URL.createObjectURL(await erp.blob(path, params));
    link.href = address;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(address), 10_000);
  },
  /** Goods receipts belong to the existing inventory ledger. */
  receiveOrder: async (orderId: number, body: unknown) => (await api.post(`/api/operations/purchase-orders/${orderId}/receipts`, body)).data,
};
