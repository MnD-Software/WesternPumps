import type { CSSProperties, ReactNode } from "react";
import { ArrowRightOutlined, BankOutlined, FundOutlined, SettingOutlined, SolutionOutlined, TeamOutlined, ToolOutlined } from "@ant-design/icons";
import { Link } from "react-router-dom";
import { useAuth } from "../state/AuthContext";
import { applications, workspacesFor } from "../utils/workspaces";

const ICONS: Record<string, ReactNode> = { "/executive": <FundOutlined />, "/crm": <TeamOutlined />, "/erp": <BankOutlined />, "/hr": <SolutionOutlined />, "/field": <ToolOutlined /> };
const FIELD_STAFF = ["technician", "lead_technician", "staff", "rider", "driver"];

/** Where administrators and managers choose an application. Frame: SimpleShell. */
export default function ApplicationsPage() {
  const { user, isAdmin } = useAuth();
  const role = user?.role || (isAdmin ? "admin" : "");
  const cards = [
    ...workspacesFor(role).map((key) => ({ path: `/${key}`, ...applications[key] })),
    ...(role === "admin" ? [{ path: "/dashboard", title: "System administration", subtitle: "Users, inventory settings, audit and system controls", color: "#45546b" }] : []),
    ...(role === "manager" ? [{ path: "/dashboard", title: "Inventory and jobs", subtitle: "Stock, requests, jobs, deliveries and inventory reports", color: "#45546b" }] : []),
    ...(FIELD_STAFF.includes(role) ? [{ path: "/dashboard", title: "My jobs", subtitle: "Jobs, stock requests, issued equipment, returns and deliveries", color: "#45546b" }] : []),
  ];
  return <section className="wk-launcher"><h1>Choose an application</h1>
    <ul>{cards.map((card) => <li key={card.path}><Link to={card.path} style={{ "--app": card.color } as CSSProperties}><i aria-hidden>{ICONS[card.path] || <SettingOutlined />}</i><strong>{card.title}</strong><span>{card.subtitle}</span><em>Open <ArrowRightOutlined aria-hidden /></em></Link></li>)}</ul>
  </section>;
}
