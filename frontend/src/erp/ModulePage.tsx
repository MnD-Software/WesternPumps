import { useEffect, useState } from "react";
import { Button, Input, Pagination, Space } from "antd";
import { PlusOutlined, ReloadOutlined } from "@ant-design/icons";
import { useSearchParams } from "react-router-dom";
import type { TablePage } from "../api/erp";
import { ActionButtons } from "./actions";
import { useErp, useWorkspace } from "./context";
import { canCreate, MODULES } from "./modules";
import { DataTable, Loaded, Page, Panel } from "./ui";
import { statusText } from "./format";
import SavedViews from "./ListViewPicker";
import OpportunityBoard from "./OpportunityBoard";
import { listPage } from "./savedViews";

const PAGE_SIZE = 25;

/** Filters live in the address, so a filtered list can be bookmarked and the Back button works. */
export function useListFilters() {
  const [search, setSearch] = useSearchParams();
  const q = search.get("q") || "";
  const [words, setWords] = useState(q);
  const set = (changes: Record<string, string | number | undefined>) => setSearch((current) => {
    const next = new URLSearchParams(current);
    for (const [key, value] of Object.entries(changes)) value === undefined || value === "" ? next.delete(key) : next.set(key, String(value));
    return next;
  }, { replace: true });
  useEffect(() => setWords(q), [q]);
  useEffect(() => {
    if (words === q) return;
    const timer = setTimeout(() => set({ q: words.trim(), page: undefined }), 300);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [words]);
  return { q, words, setWords, status: search.get("status") || "", page: listPage(search.get("page")), set, search };
}

export function StatusFilter({ statuses, value, onChange }: { statuses: string[]; value: string; onChange: (value?: string) => void }) {
  if (statuses.length < 2 && !value) return null;
  return <div className="wk-filter" role="group" aria-label="Filter by status">{["", ...statuses].map((status) => <button type="button" key={status} aria-pressed={value === status} onClick={() => onChange(status || undefined)}>{status ? statusText(status) : "All"}</button>)}</div>;
}

export default function ModulePage({ kind }: { kind: string }) {
  const module = MODULES[kind];
  const { role, region, setRegion, create, open, go, key } = useWorkspace();
  const filters = useListFilters();
  const query = useErp<TablePage>(kind === "leads" && filters.search.get("view") !== "list" ? null : `table/${kind}`, { region, q: filters.q, status: filters.status, page: filters.page, page_size: PAGE_SIZE });
  const filtered = Boolean(filters.q || filters.status || region);
  const clearFilters = () => {
    setRegion(undefined);
    filters.setWords("");
    filters.set({ q: undefined, status: undefined, page: undefined });
  };
  if (kind === "leads" && filters.search.get("view") !== "list") return <OpportunityBoard words={filters.words} setWords={filters.setWords} q={filters.q} status={filters.status} onList={() => filters.set({ view: "list", page: undefined })} onClear={() => filters.set({ status: undefined, page: undefined })} />;
  return <Page title={module.label} note={module.help} actions={<>
    {kind === "leads" && <Button onClick={() => filters.set({ view: undefined, page: undefined })}>Kanban view</Button>}
    {kind === "supplier-bills" && key === "erp" && <Button type="primary" onClick={() => go("purchase-orders")}>Open purchase orders</Button>}
    {canCreate(role, kind) && <Button type="primary" icon={<PlusOutlined />} onClick={() => create(kind)}>New {module.one}</Button>}
  </>}>
    <Panel flush>
      <div className="wk-list-tools"><StatusFilter statuses={query.data?.statuses || []} value={filters.status} onChange={(status) => filters.set({ status, page: undefined })} />
        <Input.Search allowClear aria-label={`Search ${module.label.toLowerCase()}`} placeholder="Name, customer or document number" value={filters.words} onChange={(event) => filters.setWords(event.target.value)} /></div>
      <div className="wk-list-summary"><SavedViews kind={kind} q={filters.q} status={filters.status} onApply={view => { setRegion(view.region); filters.setWords(view.q); filters.set({ q: view.q || undefined, status: view.status || undefined, page: undefined }); }} /></div>
      <Loaded query={query}>{(data) => <>
        <div className="wk-list-summary" aria-live="polite">
          <span>{data.rows.length ? `${(data.page - 1) * data.page_size + 1}\u2013${Math.min(data.page * data.page_size, data.total)} of ${data.total}` : `0 of ${data.total} records`}</span>
          {region && <span>Region: {region}</span>}
          {filtered && <button type="button" className="wk-link" onClick={clearFilters}>Clear filters</button>}
          <Button size="small" icon={<ReloadOutlined />} loading={query.isFetching} onClick={() => void query.refetch()}>Refresh</Button>
        </div>
        <DataTable columns={module.columns} rows={data.rows} onOpen={(row) => open(kind, row.id)} actions={(row) => <Space size={6}><ActionButtons kind={kind} row={row} size="small" limit={1} /></Space>}
          empty={filtered ? <>No {module.label.toLowerCase()} match these filters.</> : canCreate(role, kind) ? <>No {module.label.toLowerCase()} yet. <button type="button" className="wk-link" onClick={() => create(kind)}>Add the first one</button></> : `No ${module.label.toLowerCase()} yet`} />
        {data.total > data.page_size && <footer className="wk-pages"><Pagination current={data.page} pageSize={data.page_size} total={data.total} showSizeChanger={false} onChange={(page) => filters.set({ page: page === 1 ? undefined : page })} showTotal={(total, [from, to]) => `${from}–${to} of ${total}`} /></footer>}
      </>}</Loaded>
    </Panel>
  </Page>;
}
