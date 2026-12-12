import { Alert, Button, Checkbox, Input, Pagination, Space } from "antd";
import { ReloadOutlined } from "@ant-design/icons";
import { useErp, useWorkspace } from "./context";
import { useListFilters } from "./ModulePage";
import { canCreate } from "./modules";
import { DataTable, Facts, Loaded, Page, Panel } from "./ui";
import { number } from "./format";

export function StockPlanningPage() {
  const { region, role, create, open } = useWorkspace();
  const filters = useListFilters();
  const shortages = filters.search.get("attention") === "1";
  const query = useErp<any>("stock-planning", { region, q: filters.q, shortages, page: filters.page });
  return <Page title="Replenishment planning" note="One Juja warehouse, regional spares and existing stock commitments." actions={<Button icon={<ReloadOutlined />} loading={query.isFetching} onClick={() => void query.refetch()}>Refresh</Button>}>
    <Panel><Space wrap><Checkbox checked={shortages} onChange={event => filters.set({ attention: event.target.checked ? "1" : undefined, page: undefined })}>Needs attention</Checkbox><Input.Search allowClear aria-label="Search stock planning" placeholder="Item or code" value={filters.words} onChange={event => filters.setWords(event.target.value)} /></Space></Panel>
    <Loaded query={query}>{data => <><Panel><Facts items={[["Shortages", number(data.summary.shortages)], ["At minimum", number(data.summary.at_minimum)], ["Data needing review", number(data.summary.needs_review)], ["Matching lines", number(data.total)]]} /><p className="wk-muted" style={{ marginTop: 14 }}>{data.basis}</p></Panel>
      <Panel flush><DataTable rows={data.rows} columns={[
        { key: "item", label: "Item" }, { key: "sku", label: "Code" }, { key: "unit", label: "Unit" }, { key: "location", label: "Location" },
        { key: "on_hand", label: "Physical", kind: "number" }, { key: "reserved", label: "Reserved", kind: "number" }, { key: "committed", label: "Dispatch commitments", kind: "number" },
        { key: "incoming", label: "Incoming", kind: "number" }, { key: "projected", label: "Projected", kind: "number" }, { key: "minimum", label: "Minimum", kind: "number" },
        { key: "suggested", label: "Suggested", kind: "number" }, { key: "status", label: "Status", kind: "status" },
      ]} empty="No stock-planning lines match. Regional locations appear after their spares policies are configured." actions={row => row.dispatch_id ? <Button size="small" onClick={() => open("dispatches", row.dispatch_id)}>Open dispatch</Button> : row.suggested > 0 && row.route === "Purchase to Juja" && canCreate(role, "requisitions") ? <Button size="small" onClick={() => create("requisitions", { region: "Nairobi Kiambu", title: `Juja replenishment: ${row.sku}`, lines: [{ part_id: row.part_id, quantity: row.suggested }], stay: true })}>Request purchase</Button> : null} />
      {data.total > data.page_size && <footer className="wk-pages"><Pagination current={data.page} total={data.total} pageSize={data.page_size} showSizeChanger={false} onChange={page => filters.set({ page })} /></footer>}</Panel>
      <Alert type="info" showIcon message="Planning does not move stock or approve purchases. Purchase requests follow the normal approval process; regional dispatches still need HSSEQ and gate clearance." />
    </>}</Loaded>
  </Page>;
}

export function CompanyReadinessPage() {
  const { go, role } = useWorkspace();
  const query = useErp<any>("company-readiness");
  return <Page title="Company data readiness" note="Resolve source gaps before treating the system as an opening-stock or financial baseline.">
    <Loaded query={query}>{data => <>
      <Panel title="Inventory and access"><Facts items={[["Catalogue items", data.items], ["Unconfirmed opening balances", data.unconfirmed_balances], ["Unconfirmed minimums", data.unconfirmed_minimums], ["Missing unit costs", data.missing_costs], ["Inactive / quarantined items", data.inactive_items], ["Staff identifiers awaiting approved logins", data.provisional_logins]]} /></Panel>
      <Panel title="Company structure"><Facts items={[["Major warehouse", "Kiambu (Juja)"], ["Regional spares locations", data.organization.stores.filter((x: any) => x.exists).length], ["Confirmed key accounts", data.organization.key_accounts.map((x: any) => x.display_name).join(", ") || "None configured"]]} /></Panel>
      {!data.configured && <Alert type="warning" showIcon message="Commercial approval limits need company confirmation" description="Configure the real warehouse, tax and monetary limits before preparing commercial documents." action={role === "admin" ? <Button onClick={() => go("setup")}>Company setup</Button> : undefined} />}
      <Panel title="Opening-data checks"><ul><li>Blank workbook quantities remain unconfirmed; zero is used only where the source explicitly contains zero.</li><li>Missing costs prevent reliable valuation and quote-margin checks.</li><li>Numeric or missing units need review before stock is issued.</li><li>Imported technician identifiers are inactive until an administrator supplies confirmed logins and activates access.</li><li>Opening leave balances, certifications, signed agreements, invoices and receipts require their own source records.</li></ul></Panel>
    </>}</Loaded>
  </Page>;
}
