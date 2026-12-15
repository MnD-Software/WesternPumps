import { Button, Input, Pagination, Space } from "antd";
import { ReloadOutlined, RightOutlined } from "@ant-design/icons";
import { useErp, useWorkspace } from "./context";
import { useListFilters } from "./ModulePage";
import { canCreate } from "./modules";
import { DocumentFlow } from "./DocumentFlow";
import { Empty, Loaded, Page, Panel, Status } from "./ui";

export default function ProcurementTracker() {
  const { region, role, go, open, create, context } = useWorkspace();
  const filters = useListFilters();
  const query = useErp<any>("procurement-tracker", { region, q: filters.q, page: filters.page });
  const canOpenOrders = context?.views.includes("purchase-orders");
  return <Page title="Procurement tracker" note="Trace each requirement through supplier offers, purchase approval, physical receiving, invoice matching and settlement." actions={<><Button icon={<ReloadOutlined />} loading={query.isFetching} onClick={() => void query.refetch()}>Refresh</Button>{canCreate(role,"requisitions") && <Button type="primary" onClick={() => create("requisitions")}>New material request</Button>}</>}>
    <div className="wk-list-tools wk-list-tools--bare"><Input.Search allowClear aria-label="Search procurement tracker" placeholder="Material request title" value={filters.words} onChange={event => filters.setWords(event.target.value)} /></div>
    <Loaded query={query}>{data => data.rows.length ? <>{data.rows.map((row: any) => <Panel key={row.id} title={<><button type="button" className="wk-link" onClick={() => open("requisitions",row.id)}>{row.document_no} ? {row.title}</button></>} actions={<Status value={row.status} />}>
      <div className="wk-buying-cycle" aria-label={`Buying cycle ${row.document_no}`}>
        <button type="button" className="is-done" onClick={() => open("requisitions",row.id)}><small>1 ? Requirement</small><strong>Material request</strong><span>{row.region}</span></button>
        <RightOutlined aria-hidden /><button type="button" className={row.offers ? "is-done" : "is-current"} onClick={() => open("requisitions",row.id)}><small>2 ? Supplier sourcing</small><strong>{row.offers} offers</strong><span>Compare and select</span></button>
        <RightOutlined aria-hidden /><button type="button" className={row.status === "Approved" ? "is-done" : row.order_id ? "is-current" : ""} disabled={!row.order_id || !canOpenOrders} onClick={() => go(`purchase-orders?q=${row.order_id}`)}><small>3 ? Purchase order</small><strong>{row.order_id ? `PO-${String(row.order_id).padStart(6,"0")}` : "Not created"}</strong><span>{row.order_status || "Select a supplier offer"}</span></button>
        <RightOutlined aria-hidden /><button type="button" className={row.receipts.length ? "is-done" : row.status === "Approved" ? "is-current" : ""} disabled={!row.order_id || !canOpenOrders} onClick={() => go(`purchase-orders?q=${row.order_id}`)}><small>4 ? Goods received</small><strong>{row.receipts.length} receipts</strong><span>{row.receipts.map((x: any) => x.reference).join(", ") || "Physical receiving pending"}</span></button>
        <RightOutlined aria-hidden /><div className={row.bills?.length ? "is-done" : ""}><small>5 ? Supplier invoice</small><strong>{row.bills === null ? "Finance / Procurement" : `${row.bills.length} invoices`}</strong>{row.bills?.map((bill: any) => <button type="button" className="wk-link" key={bill.id} onClick={() => open("supplier-bills",bill.id)}>{bill.reference} ? {bill.status}</button>)}</div>
      </div><p className="wk-next-action"><strong>Next action:</strong> {row.next_action}</p>
      <Space wrap><Button onClick={() => open("requisitions",row.id)}>Open supplier comparison</Button>{row.order_id && canOpenOrders && <Button type="primary" onClick={() => go(`purchase-orders?q=${row.order_id}`)}>Continue with purchase order</Button>}</Space>
    </Panel>)}{data.total > data.page_size && <Pagination current={data.page} pageSize={data.page_size} total={data.total} showSizeChanger={false} onChange={page => filters.set({page})} />}</> : <Panel><Empty>No material requests yet. Create one here or start from Replenishment planning.</Empty></Panel>}</Loaded>
  </Page>;
}
