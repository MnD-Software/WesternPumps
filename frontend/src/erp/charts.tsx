import { useState } from "react";
import { Segmented } from "antd";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { ChartData } from "../api/erp";
import { compact, money, number } from "./format";
import { Empty } from "./ui";

/** Colour follows the measure, wherever it appears. Validated for colour-blind
 * separation on both themes; the hex values live in workspace.css. */
const SERIES: Record<string, string> = {
  Billed: "var(--wk-series-1)", Collected: "var(--wk-series-2)", Outstanding: "var(--wk-series-1)",
  "Not Attended": "var(--wk-series-2)", "In Progress": "var(--wk-series-1)", Completed: "var(--wk-series-3)",
};
const colour = (name: string) => SERIES[name] || "var(--wk-series-1)";
const tick = { fill: "var(--text-3)", fontSize: 12 };
const inMoney = (chart: ChartData) => chart.unit === "KES";

function Tip({ active, payload, label, chart }: any) {
  if (!active || !payload?.length) return null;
  return <div className="wk-tip"><strong>{label}</strong>{payload.map((item: any) => <div key={item.dataKey}><i style={{ background: colour(item.dataKey) }} /><span>{item.dataKey}</span><b>{inMoney(chart) ? `KES ${money(item.value)}` : number(item.value)}</b></div>)}</div>;
}

const radius = (chart: ChartData, index: number, sideways: boolean): [number, number, number, number] => {
  if (chart.form === "stacked" && index < chart.series.length - 1) return [0, 0, 0, 0];
  return sideways ? [0, 4, 4, 0] : [4, 4, 0, 0];
};

/** Regions read best as horizontal bars; ordered groups such as ages as columns. */
function Plot({ chart }: { chart: ChartData }) {
  const axis = (value: number) => compact(value);
  if (chart.form === "line") {
    return <ResponsiveContainer width="100%" height={250}><LineChart data={chart.data} margin={{ top: 12, right: 16, bottom: 0, left: 0 }}>
      <CartesianGrid stroke="var(--wk-grid)" vertical={false} /><XAxis dataKey="label" tick={tick} tickLine={false} axisLine={{ stroke: "var(--wk-axis)" }} minTickGap={18} /><YAxis tick={tick} tickLine={false} axisLine={false} width={54} tickFormatter={axis} />
      <Tooltip content={<Tip chart={chart} />} cursor={{ stroke: "var(--wk-axis)" }} />
      {chart.series.map((name) => <Line key={name} dataKey={name} type="linear" stroke={colour(name)} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" dot={false} activeDot={{ r: 5, stroke: "var(--bg-1)", strokeWidth: 2 }} isAnimationActive={false} />)}
    </LineChart></ResponsiveContainer>;
  }
  const sideways = chart.form === "stacked" || chart.data.some((item) => item.label.length > 9);
  const rowHeight = chart.form === "stacked" ? 34 : 18 + chart.series.length * 14;
  const height = sideways ? Math.max(120, chart.data.length * rowHeight + 34) : 250;
  return <ResponsiveContainer width="100%" height={height}><BarChart data={chart.data} layout={sideways ? "vertical" : "horizontal"} barGap={2} barCategoryGap={sideways ? 7 : "28%"} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
    <CartesianGrid stroke="var(--wk-grid)" horizontal={!sideways} vertical={sideways} />
    {sideways
      ? <><XAxis type="number" tick={tick} tickLine={false} axisLine={false} tickFormatter={axis} allowDecimals={inMoney(chart)} /><YAxis type="category" dataKey="label" tick={tick} tickLine={false} axisLine={{ stroke: "var(--wk-axis)" }} width={118} interval={0} /></>
      : <><XAxis dataKey="label" tick={tick} tickLine={false} axisLine={{ stroke: "var(--wk-axis)" }} interval={0} /><YAxis tick={tick} tickLine={false} axisLine={false} width={54} tickFormatter={axis} allowDecimals={inMoney(chart)} /></>}
    <Tooltip content={<Tip chart={chart} />} cursor={{ fill: "var(--wk-hover)" }} />
    {chart.series.map((name, index) => <Bar key={name} dataKey={name} stackId={chart.form === "stacked" ? "all" : undefined} fill={colour(name)} maxBarSize={22} radius={radius(chart, index, sideways)} stroke={chart.form === "stacked" ? "var(--bg-1)" : undefined} strokeWidth={chart.form === "stacked" ? 2 : 0} isAnimationActive={false} />)}
  </BarChart></ResponsiveContainer>;
}

export default function ChartCard({ chart, onReport }: { chart: ChartData; onReport?: (report: string) => void }) {
  const [view, setView] = useState<"Chart" | "Table">("Chart");
  const blank = chart.data.every((item) => chart.series.every((name) => !Number(item[name])));
  return <section className="wk-panel wk-chart">
    <header><div><h2>{chart.title}</h2><small>{inMoney(chart) ? "KES" : chart.unit}</small></div>
      <div className="wk-chart-tools">{chart.report && onReport && <button type="button" className="wk-link" onClick={() => onReport(chart.report!)}>Open report</button>}<Segmented size="small" value={view} options={["Chart", "Table"]} onChange={(value) => setView(value as "Chart" | "Table")} /></div></header>
    <div className="wk-panel-body">
      {chart.series.length > 1 && view === "Chart" && !blank && <ul className="wk-legend">{chart.series.map((name) => <li key={name}><i style={{ background: colour(name) }} />{name}</li>)}</ul>}
      {blank ? <Empty>No figures for this view yet</Empty> : view === "Chart" ? <Plot chart={chart} /> : <div className="wk-table-scroll"><table className="wk-table wk-table--small"><thead><tr><th scope="col">{chart.form === "line" ? "Month" : "Group"}</th>{chart.series.map((name) => <th scope="col" key={name} className="is-number">{name}</th>)}</tr></thead>
        <tbody>{chart.data.map((item) => <tr key={item.label}><td>{item.label}</td>{chart.series.map((name) => <td key={name} className="is-number">{inMoney(chart) ? money(item[name]) : number(item[name])}</td>)}</tr>)}</tbody></table></div>}
    </div>
  </section>;
}
