const nairobi = { timeZone: "Africa/Nairobi" } as const;
const moneyFormat = new Intl.NumberFormat("en-KE", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const wholeFormat = new Intl.NumberFormat("en-KE", { maximumFractionDigits: 2 });
const compactFormat = new Intl.NumberFormat("en", { notation: "compact", maximumSignificantDigits: 3 });
const dayFormat = new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "short", year: "numeric", timeZone: "UTC" });
const timeFormat = new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", hour12: false, ...nairobi });

export const EMPTY = "–";

export const money = (value: unknown) => (value === null || value === undefined || value === "" ? EMPTY : moneyFormat.format(Number(value)));
export const number = (value: unknown) => (value === null || value === undefined || value === "" ? EMPTY : wholeFormat.format(Number(value)));
export const compact = (value: number) => (Math.abs(value) < 10_000 ? wholeFormat.format(value) : compactFormat.format(value));

/** The API stores timestamps in UTC without an offset. */
export const parseTime = (value: string) => new Date(/[zZ]|[+-]\d{2}:?\d{2}$/.test(value) ? value : `${value}Z`);

export function day(value: unknown): string {
  if (!value) return EMPTY;
  const text = String(value);
  return text.length === 10 ? dayFormat.format(new Date(`${text}T00:00:00Z`)) : timeFormat.format(parseTime(text)).split(",")[0];
}
export const time = (value: unknown) => (value ? timeFormat.format(parseTime(String(value))) : EMPTY);
export const today = () => new Intl.DateTimeFormat("en-CA", nairobi).format(new Date());
export const daysFromNow = (days: number) => new Intl.DateTimeFormat("en-CA", nairobi).format(new Date(Date.now() + days * 86_400_000));
/** Value for a datetime-local input, in the browser's own time. */
export const localInput = (date: Date) => new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);

const ACRONYMS: Record<string, string> = { amc: "AMC", grn: "GRN", hr: "HR", id: "ID", jra: "JRA", mime: "MIME", po: "PO", ppe: "PPE", ptw: "PTW", sla: "SLA" };
export const pretty = (name: string) => {
  const words = name.replace(/_id$/, "").split(/[_-]/).map((word) => ACRONYMS[word] || word);
  const text = words.join(" ");
  return text.charAt(0).toUpperCase() + text.slice(1);
};

const ROLE_NAMES: Record<string, string> = {
  hr_director: "HR & Director", admin: "Administrator", managing_director: "Managing Director", hr_officer: "HR officer", hr_manager: "HR manager", hsseq: "HSSEQ officer",
  contracts: "Contracts officer", projects: "Projects officer", yard: "Yard officer", store_manager: "Storekeeper",
};
export const roleName = (role: string | null | undefined) => (role ? ROLE_NAMES[role] || pretty(role) : EMPTY);

export type Tone = "good" | "warn" | "bad" | "info" | "muted";
const TONES: Record<Tone, string[]> = {
  good: ["Approved", "Completed", "Active", "Resolved", "Paid", "Passed", "Released", "Valid", "In stock", "Invoiced", "Attended", "Under warranty", "Closed", "Converted", "Dispatched", "Issued", "APPROVED", "CLOSED"],
  bad: ["Rejected", "Canceled", "Overdue", "Failed", "Expired", "Depleted", "Lost", "CANCELED"],
  warn: ["Pending Approval", "Pending Director", "Pending Clearance", "Not Attended", "Partly paid", "Unpaid", "Expiring", "Awaiting release", "Pending", "Matched", "Ready to invoice", "Part issued", "RECEIVING"],
  info: ["In Progress", "Open", "Lead", "Qualified", "Surveyed", "Quoted", "RFQ", "Scheduled", "Reserved", "Payment Authorized", "SENT"],
  muted: ["Inactive", "Ended", "Planned", "Not Applicable", "Warranty expired", "Reassigned", "Not recorded", "DRAFT"],
};
const TONE_OF = new Map(Object.entries(TONES).flatMap(([tone, names]) => names.map((name) => [name, tone as Tone] as const)));
export const toneOf = (status: string): Tone => TONE_OF.get(status) || "info";
/** Purchase orders use upper-case codes; everything else is already readable. */
export const statusText = (status: string) => (/^[A-Z_]{4,}$/.test(status) ? pretty(status.toLowerCase()) : status);
