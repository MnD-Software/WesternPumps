import { createContext, useContext, useEffect, useState, type KeyboardEvent, type ReactNode } from "react";
import { App, Button, Drawer, Grid, Modal, Skeleton, Space } from "antd";
import { CheckCircleFilled, DownloadOutlined, ExclamationCircleFilled, ExportOutlined, InboxOutlined, ReloadOutlined } from "@ant-design/icons";
import { erp, type ErpRow, type Params } from "../api/erp";
import { getApiErrorMessage } from "../api/error";
import { day, EMPTY, money, number, statusText, time, toneOf, type Tone } from "./format";
import type { Column } from "./modules";

export function Status({ value, tone }: { value?: string | null; tone?: Tone }) {
  return value ? <span className={`wk-status wk-status--${tone || toneOf(value)}`}>{statusText(value)}</span> : <>{EMPTY}</>;
}

/** One table or detail value, in the form its column asks for. */
export function Value({ column, row }: { column: Column; row: Record<string, any> }) {
  const value = row[column.key];
  switch (column.kind) {
    case "ref": return <>{row.labels?.[column.key] || (value ? `#${value}` : EMPTY)}</>;
    case "money": return <span className="wk-figure">{money(value)}</span>;
    case "number": return <span className="wk-figure">{number(value)}</span>;
    case "percent": return <span className="wk-figure">{value === null || value === undefined ? EMPTY : `${number(value)}%`}</span>;
    case "date": return <>{day(value)}</>;
    case "time": return <>{time(value)}</>;
    case "status": return <Status value={value} />;
    case "flag": return <>{value === null || value === undefined ? EMPTY : value ? "Yes" : "No"}</>;
    default: return <>{value === null || value === undefined || value === "" ? EMPTY : String(value)}</>;
  }
}

/** Figures line up on the right; dates and statuses never break across lines. */
const CELLS: Partial<Record<NonNullable<Column["kind"]>, string>> = { money: "is-number", number: "is-number", percent: "is-number", date: "is-fixed", time: "is-fixed", status: "is-fixed" };
const cellOf = (column: Column) => column.kind && CELLS[column.kind];

type TableProps = {
  columns: Column[];
  rows: Array<Record<string, any>>;
  onOpen?: (row: any) => void;
  actions?: (row: any) => ReactNode;
  empty?: ReactNode;
  totals?: Record<string, string>;
  rowKey?: (row: any, index: number) => string | number;
};

/** A plain table on wide screens and readable cards on a phone. */
export function DataTable({ columns, rows, onOpen, actions, empty, totals, rowKey }: TableProps) {
  const screens = Grid.useBreakpoint();
  const keyOf = rowKey || ((row: any, index: number) => row.id ?? index);
  if (!rows.length) return <Empty>{empty || "Nothing here yet"}</Empty>;
  const [first, ...rest] = columns;
  const opens = (row: any) => (onOpen ? { role: "button", tabIndex: 0, onClick: () => onOpen(row), onKeyDown: (event: KeyboardEvent) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); onOpen(row); } } } : {});
  if (screens.md === false) {
    const statusColumn = columns.find((column) => column.kind === "status" && column !== first);
    return <ul className="wk-cards">{rows.map((row, index) => <li key={keyOf(row, index)}>
      <div className="wk-card-body" {...opens(row)}>
        <header><strong><Value column={first} row={row} /></strong>{statusColumn && <Value column={statusColumn} row={row} />}</header>
        {row.document_no && <p className="wk-muted">{row.document_no}</p>}
        <dl>{rest.filter((column) => column !== statusColumn).map((column) => <div key={column.key}><dt>{column.label}</dt><dd><Value column={column} row={row} /></dd></div>)}</dl>
      </div>
      {actions && <footer>{actions(row)}</footer>}
    </li>)}
      {totals && Object.keys(totals).length > 0 && <li><div className="wk-card-body"><header><strong>Totals</strong></header><dl>{columns.filter((column) => totals[column.key]).map((column) => <div key={column.key}><dt>{column.label}</dt><dd>{money(totals[column.key])}</dd></div>)}</dl></div></li>}
    </ul>;
  }
  return <div className="wk-table-scroll"><table className="wk-table">
    <thead><tr>{columns.map((column) => <th key={column.key} scope="col" className={cellOf(column)}>{column.label}</th>)}{actions && <th scope="col"><span className="wk-sr">Actions</span></th>}</tr></thead>
    <tbody>{rows.map((row, index) => <tr key={keyOf(row, index)} className={onOpen ? "is-link" : undefined} onClick={onOpen ? () => onOpen(row) : undefined}>
      {columns.map((column, position) => <td key={column.key} className={cellOf(column)}>
        {position === 0 && onOpen
          ? <button type="button" className="wk-rowlink" onClick={(event) => { event.stopPropagation(); onOpen(row); }}><Value column={column} row={row} />{row.document_no && <small>{row.document_no}</small>}</button>
          : <Value column={column} row={row} />}
      </td>)}
      {actions && <td className="wk-row-actions" onClick={(event) => event.stopPropagation()}>{actions(row)}</td>}
    </tr>)}</tbody>
    {totals && Object.keys(totals).length > 0 && <tfoot><tr>{columns.map((column, index) => <td key={column.key} className={cellOf(column)}>{totals[column.key] ? money(totals[column.key]) : index === 0 ? "Total" : ""}</td>)}{actions && <td />}</tr></tfoot>}
  </table></div>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="wk-empty"><InboxOutlined aria-hidden /><div>{children}</div></div>;
}

export function Page({ title, note, actions, children }: { title: ReactNode; note?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  return <section className="wk-page"><header className="wk-page-head"><div><h1>{title}</h1>{note && <p>{note}</p>}</div>{actions && <Space wrap className="wk-page-actions">{actions}</Space>}</header>{children}</section>;
}

export function Panel({ title, actions, children, flush }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; flush?: boolean }) {
  return <section className={`wk-panel${flush ? " wk-panel--flush" : ""}`}>{(title || actions) && <header><h2>{title}</h2>{actions && <Space wrap>{actions}</Space>}</header>}<div className="wk-panel-body">{children}</div></section>;
}

export function Facts({ items }: { items: Array<[ReactNode, ReactNode]> }) {
  return <dl className="wk-facts">{items.map(([label, value], index) => <div key={index}><dt>{label}</dt><dd>{value === null || value === undefined || value === "" ? EMPTY : value}</dd></div>)}</dl>;
}

/** A list of conditions, each with a word as well as a colour. */
export function Gates({ items }: { items: Array<{ label: string; done: boolean; note?: string | null }> }) {
  return <ul className="wk-gates">{items.map((item) => <li key={item.label} className={item.done ? "is-done" : "is-open"}>
    {item.done ? <CheckCircleFilled aria-hidden /> : <ExclamationCircleFilled aria-hidden />}
    <div><span>{item.label}</span>{item.note && <small>{item.note}</small>}</div><em>{item.done ? "Done" : "Outstanding"}</em>
  </li>)}</ul>;
}

/** Loading and failure handled once; the page below always has its data. */
export function Loaded<T>({ query, children }: { query: { data?: T; error: unknown; isPlaceholderData?: boolean; refetch: () => unknown }; children: (data: T) => ReactNode }) {
  if (query.data !== undefined) return <div className={query.isPlaceholderData ? "is-stale" : undefined}>{children(query.data)}</div>;
  if (query.error) {
    return <div className="wk-problem" role="alert"><strong>This could not be loaded</strong><p>{getApiErrorMessage(query.error, "Check your connection and try again.")}</p><Button icon={<ReloadOutlined />} onClick={() => void query.refetch()}>Try again</Button></div>;
  }
  return <Skeleton active paragraph={{ rows: 6 }} />;
}

export type PdfSource = { title: string; path: string; params?: Params; filename: string };

/** A printed document beside its own download and full-tab buttons. */
export function PdfFrame({ source }: { source: PdfSource }) {
  const [address, setAddress] = useState<string>();
  const [type, setType] = useState("");
  const [error, setError] = useState("");
  const signature = JSON.stringify([source.path, source.params]);
  useEffect(() => {
    let active = true;
    let made: string | undefined;
    setAddress(undefined);
    setError("");
    erp.blob(source.path, source.params).then((blob) => {
      if (!active) return;
      made = URL.createObjectURL(blob);
      setType(blob.type);
      setAddress(made);
    }).catch((reason) => { if (active) setError(getApiErrorMessage(reason, "The document could not be opened.")); });
    return () => { active = false; if (made) URL.revokeObjectURL(made); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [signature]);
  if (error) return <div className="wk-problem" role="alert"><strong>The document could not be opened</strong><p>{error}</p></div>;
  if (!address) return <Skeleton active paragraph={{ rows: 10 }} />;
  return <div className="wk-document">
    <Space wrap><Button icon={<DownloadOutlined />} href={address} download={source.filename}>Download</Button><Button icon={<ExportOutlined />} href={address} target="_blank" rel="noreferrer">Open in a new tab</Button></Space>
    {type.startsWith("image/") ? <img src={address} alt={source.title} /> : <iframe title={source.title} src={address} />}
  </div>;
}

export const PANEL_WIDTH = 720;
/** Room for a document next to a record, or 0 when the screen is too narrow. */
export function usePreviewWidth() {
  const screens = Grid.useBreakpoint();
  return screens.xl ? Math.min(700, window.innerWidth - PANEL_WIDTH) : 0;
}
/** True inside the record panel, which makes its own room for a preview. */
export const InPanel = createContext(false);

/** The printed document beside its record on a wide screen, or over it on a narrow one. */
export function PdfPreview({ source, onClose }: { source?: PdfSource; onClose: () => void }) {
  const width = usePreviewWidth();
  const inPanel = useContext(InPanel);
  const makeRoom = Boolean(source && width && !inPanel);
  useEffect(() => {
    if (!makeRoom) return undefined;
    document.documentElement.style.setProperty("--wk-beside", `${width}px`);
    return () => { document.documentElement.style.removeProperty("--wk-beside"); };
  }, [makeRoom, width]);
  if (!source) return null;
  return width
    ? <Drawer open title={source.title} width={width} mask={false} onClose={onClose} className="wk-preview"><PdfFrame source={source} /></Drawer>
    : <Modal open title={source.title} onCancel={onClose} footer={null} width={980} centered><PdfFrame source={source} /></Modal>;
}

/** Saves a file and says so if it fails. */
export function useDownload() {
  const { message } = App.useApp();
  const [busy, setBusy] = useState("");
  const download = async (path: string, filename: string, params?: Params) => {
    setBusy(filename);
    try {
      await erp.download(path, filename, params);
    } catch (error) {
      message.error(getApiErrorMessage(error, "The file could not be downloaded."));
    } finally {
      setBusy("");
    }
  };
  return { busy, download };
}

export const nameOf = (row: ErpRow) => row.title || row.name || row.reference || row.serial_number || row.labels?.customer_id || row.labels?.employee_id || row.labels?.part_id || row.document_no || `#${row.id}`;
