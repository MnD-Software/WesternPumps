import { useState } from "react";
import { App, Button, Dropdown, Input, Modal, Select, Space } from "antd";
import { CalendarOutlined, MoreOutlined, PlusOutlined, ReloadOutlined, UnorderedListOutlined } from "@ant-design/icons";
import { erp, type ErpRow } from "../api/erp";
import { useErp, useSubmit, useWorkspace } from "./context";
import { ActionButtons } from "./actions";
import { day, money, today } from "./format";
import { Loaded, Page, Status } from "./ui";
import { canCreate } from "./modules";

export default function OpportunityBoard({ words, setWords, q, status, onList, onClear }: { words: string; setWords: (text: string) => void; q: string; status: string; onList: () => void; onClear: () => void }) {
  const { region, role, open, create } = useWorkspace();
  const query = useErp<any>("pipeline", { region, q, stage: status || undefined });
  const { busy, run } = useSubmit();
  const { message } = App.useApp();
  const [dragged, setDragged] = useState<ErpRow>();
  const [losing, setLosing] = useState<ErpRow>();
  const [reason, setReason] = useState("");
  const stages = ["Lead", "Qualified", "Surveyed", "Quoted", "Lost"];
  const canMove = canCreate(role, "leads");
  const move = async (row: ErpRow, stage: string, lostReason?: string) => {
    if (busy || row.stage === stage) return;
    if (row.stage === "Quoted" || stage === "Quoted") { message.info("Create a quotation to enter Quoted. Quoted opportunities retain their history."); return; }
    if (stage === "Lost" && !lostReason) { setLosing(row); setReason(""); return; }
    const result = await run(() => erp.post(`leads/${row.id}/stage`, { stage, expected_stage: row.stage, lost_reason: lostReason || "" }), "Opportunity moved");
    if (!result) void query.refetch();
    else setLosing(undefined);
  };
  return <Page title="Sales pipeline" note="Move opportunities through qualification. Quoted is entered by creating a quotation, with the existing margin and approval checks." actions={<>
    <Button icon={<UnorderedListOutlined />} onClick={onList}>List view</Button><Button aria-label="Refresh pipeline" icon={<ReloadOutlined />} loading={query.isFetching} onClick={() => void query.refetch()} />
    {canCreate(role, "leads") && <Button type="primary" icon={<PlusOutlined />} onClick={() => create("leads")}>New opportunity</Button>}
  </>}>
    <div className="wk-list-tools wk-list-tools--bare"><Input.Search allowClear aria-label="Search pipeline" placeholder="Opportunity or customer" value={words} onChange={event => setWords(event.target.value)} />{status && <Button onClick={onClear}>Clear stage filter: {status}</Button>}</div>
    <Loaded query={query}>{data => <div className="wk-kanban" aria-label="Opportunity stage board">{data.columns.map((column: any) => <section className={`wk-kanban-column wk-kanban-${column.stage.toLowerCase()}`} key={column.stage} aria-label={`${column.stage} opportunities`} onDragOver={event => { if (canMove && !busy && column.stage !== "Quoted") event.preventDefault(); }} onDrop={event => { event.preventDefault(); if (dragged) void move(dragged, column.stage); setDragged(undefined); }}>
      <header><h2>{column.stage}<span>{column.count}</span></h2><small>KES {money(column.value)}</small></header>
      <div className="wk-kanban-cards">{column.rows.map((row: ErpRow) => <article key={row.id} draggable={canMove && !busy && row.stage !== "Quoted"} onDragStart={event => { setDragged(row); event.dataTransfer.setData("text/plain", String(row.id)); }} onDragEnd={() => setDragged(undefined)}>
        <div className="wk-kanban-title"><button type="button" className="wk-link" onClick={() => open("leads", row.id)}>{row.title}</button>{canMove && row.stage !== "Quoted" && <Dropdown trigger={["click"]} menu={{ items: stages.filter(stage => stage !== row.stage && stage !== "Quoted").map(stage => ({ key: stage, label: `Move to ${stage}` })), onClick: item => void move(row, item.key) }}><Button size="small" type="text" aria-label={`Move ${row.title}`} icon={<MoreOutlined />} disabled={busy} /></Dropdown>}</div>
        <p>{row.labels?.customer_id}</p><strong className="wk-figure">{row.estimated_value == null ? "Value not set" : `KES ${money(row.estimated_value)}`}</strong><small>{row.document_no} ? {row.region}</small>
        {row.follow_up_on && <div className={row.follow_up_on < today() ? "wk-overdue" : "wk-muted"}><CalendarOutlined /> Follow up {day(row.follow_up_on)}</div>}
        {row.stage === "Lost" && <p className="wk-muted">{row.lost_reason || "Lost before loss reasons were recorded"}</p>}
        <footer><ActionButtons kind="leads" row={row} size="small" limit={1} /><Button size="small" onClick={() => open("leads", row.id)}>Open</Button></footer>
      </article>)}{!column.rows.length && <p className="wk-kanban-empty">No opportunities</p>}{column.count > column.rows.length && <p className="wk-muted">Showing {column.rows.length} of {column.count}. Narrow the search or use List view.</p>}</div>
    </section>)}</div>}</Loaded>
    <Modal title="Mark opportunity lost" open={Boolean(losing)} onCancel={() => setLosing(undefined)} confirmLoading={busy} okText="Mark lost" okButtonProps={{ disabled: !reason.trim() }} onOk={() => losing && void move(losing, "Lost", reason.trim())}><p>Keep the reason in the commercial history. Open follow-ups for this opportunity will be cancelled.</p><Input.TextArea aria-label="Lost reason" value={reason} maxLength={2000} onChange={event => setReason(event.target.value)} /></Modal>
  </Page>;
}
