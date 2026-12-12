export type SavedView = { name: string; q: string; status: string; region?: string };
export const viewStorageKey = (user: number, workspace: string, kind: string) => `wp_views:${user}:${workspace}:${kind}`;
export function readViews(raw: string | null): SavedView[] {
  try {
    const data: unknown = JSON.parse(raw || "[]");
    if (!Array.isArray(data)) return [];
    return data.filter((x): x is SavedView => x && typeof x.name === "string" && x.name.length > 0 && x.name.length <= 40 && typeof x.q === "string" && x.q.length <= 100 && typeof x.status === "string" && x.status.length <= 60 && (x.region === undefined || typeof x.region === "string")).slice(0, 10);
  } catch { return []; }
}
export function listPage(value: string | null): number {
  const page = Number(value);
  return Number.isSafeInteger(page) && page > 0 ? page : 1;
}
