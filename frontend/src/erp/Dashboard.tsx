import { lazy, Suspense } from "react";
import { Alert, Button, Skeleton } from "antd";
import { ExclamationCircleFilled, RightOutlined } from "@ant-design/icons";
import { erp, type AlertItem, type Dashboard as DashboardData } from "../api/erp";
import { useErp, useSubmit, useWorkspace } from "./context";
import { compact, money, number } from "./format";
import { DataTable, Empty, Loaded, Page, Panel } from "./ui";

const ChartCard = lazy(() => import("./charts"));
const SEVERITY = { critical: "Urgent", warning: "Attention", info: "For information" } as const;

export function AlertList({ items, onOpen }: { items: AlertItem[]; onOpen: (item: AlertItem) => void }) {
  return <ul className="wk-alerts">{items.map((item) => <li key={item.key} className={item.read ? "is-read" : undefined}><button type="button" onClick={() => onOpen(item)}>
    <em className={`wk-severity wk-severity--${item.severity}`}>{SEVERITY[item.severity]}</em><span><strong>{item.title}</strong><small>{[item.detail, item.region].filter(Boolean).join(" · ")}</small></span><RightOutlined aria-hidden />
  </button></li>)}</ul>;
}

export default function Dashboard() {
  const { key, region, go, open, context } = useWorkspace();
  const work = useErp<any>("workbench", { workspace: key, region });
  const { busy: taskBusy, run: finishTask } = useSubmit();
  const query = useErp<DashboardData>("dashboard", { workspace: key, region });
  const follow = (module: string | null, status?: string | null) => {
    if (!module) return undefined;
    if (module === "approvals") return () => go("approvals");
    if (module.startsWith("report:")) return () => go(`reports?name=${module.slice(7)}`);
    return () => go(`${module}${status ? `?status=${encodeURIComponent(status)}` : ""}`);
  };
  return <Page title="Dashboard" note={region || "All your regions"}>
    {key === "erp" && context && !context.configured && <Alert type="warning" showIcon style={{ marginBottom: 18 }} message="ERP setup is not finished" description="An administrator must choose the Kiambu (Juja) warehouse and set the margin, discount and approval limits before quotations can be prepared." action={context.role === "admin" ? <Button onClick={() => go("setup")}>Finish setup</Button> : undefined} />}
    {work.data && <div className="wk-workbench"><Panel title="Quick access"><div className="wk-shortcuts">{work.data.links.map((link: any) => <Button key={link.path} onClick={() => go(link.path)}>{link.label}</Button>)}</div></Panel><Panel title={`My next actions${work.data.overdue ? ` ? ${work.data.overdue} overdue` : ""}`}><ul className="wk-next-tasks">{work.data.tasks.map((task: any) => <li key={task.id}><button type="button" className="wk-link" onClick={() => open(task.kind,task.record_id,task.workspace)}>{task.note}</button><small className={task.overdue ? "wk-overdue" : "wk-muted"}>{task.overdue ? "Overdue ? " : "Due "}{task.due_on}</small><Button size="small" disabled={taskBusy} onClick={() => void finishTask(() => erp.post(`assignments/${task.id}/complete`), "Follow-up completed")}>Mark done</Button></li>)}</ul>{!work.data.tasks.length && <p className="wk-muted">No open follow-ups assigned to you in this workspace.</p>}</Panel></div>}
    <Loaded query={query}>{(data) => <>
      {data.cards.length > 0 && <ul className="wk-cards-grid">{data.cards.map((card) => {
        const target = follow(card.module, card.status);
        const value = card.kind === "money" ? compact(Number(card.value)) : number(card.value);
        const body = <><span>{card.label}</span><strong title={card.kind === "money" ? money(card.value) : undefined}>{value}{card.tone && <ExclamationCircleFilled aria-label="Needs attention" />}</strong></>;
        return <li key={card.label} className={card.tone ? `is-${card.tone}` : undefined}>{target ? <button type="button" onClick={target}>{body}</button> : <div>{body}</div>}</li>;
      })}</ul>}
      <div className={`wk-dashboard${data.charts.length || data.tables.length ? "" : " is-single"}`}>
        {(data.charts.length > 0 || data.tables.length > 0) && <div className="wk-dashboard-main">
          <Suspense fallback={<Skeleton active />}>{data.charts.length > 0 && <div className="wk-charts">{data.charts.map((chart) => <ChartCard key={chart.key} chart={chart} onReport={(name) => go(`reports?name=${name}`)} />)}</div>}</Suspense>
          {data.tables.map((table) => <Panel key={table.key} title={table.title} flush actions={<button type="button" className="wk-link" onClick={() => go(`reports?name=${table.report}`)}>Open report</button>}><DataTable columns={table.columns.slice(0, 8)} rows={table.rows} rowKey={(_, index) => index} empty="No key account contracts yet. Mark key accounts on a customer's page." /></Panel>)}
        </div>}
        <Panel title="Needs attention" flush actions={data.alert_total > data.alerts.length ? <span className="wk-muted">{data.alerts.length} of {data.alert_total}</span> : undefined}>
          {data.alerts.length ? <AlertList items={data.alerts} onOpen={(item) => open(item.module, item.record_id, item.workspace)} /> : <Empty>Nothing needs attention right now</Empty>}
        </Panel>
      </div>
      {!data.cards.length && !data.alerts.length && context && !context.modules.length && <Alert type="info" message="Your role does not include business records. Use the menu for the tools you can open." />}
    </>}</Loaded>
  </Page>;
}
