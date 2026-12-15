/** The frame around every application: navigation rail, search, region, quick create and alerts. */
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { AutoComplete, Badge, Button, ConfigProvider, Drawer, Dropdown, Grid, Input, Menu, Modal, Popover, Select, type MenuProps } from "antd";
import {
  AppstoreOutlined, AuditOutlined, BankOutlined, BellOutlined, CalendarOutlined, CarryOutOutlined, DatabaseOutlined, DashboardOutlined, DownOutlined, EnvironmentOutlined, FileDoneOutlined,
  FundOutlined, InboxOutlined, LineChartOutlined, MenuFoldOutlined, MenuOutlined, MenuUnfoldOutlined, PlusOutlined, SafetyCertificateOutlined, SearchOutlined, SettingOutlined,
  ShoppingCartOutlined, SolutionOutlined, TeamOutlined, ToolOutlined, UserOutlined, WalletOutlined, QuestionCircleOutlined,
} from "@ant-design/icons";
import { useQueryClient } from "@tanstack/react-query";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { erp, type AlertItem, type ErpRow } from "../api/erp";
import { getBrandingSettings } from "../api/settings";
import { getApiErrorMessage } from "../api/error";
import logoMark from "../assets/image.png";
import { AppNotices, useInstall } from "../components/InstallApp";
import { useAuth } from "../state/AuthContext";
import { useThemeMode } from "../state/ThemeContext";
import { canAccessPage, type AppPageKey } from "../utils/access";
import { applications, type WorkspaceKey } from "../utils/workspaces";
import { ActionModal } from "./actions";
import { useErp, useWorkspace, WorkspaceProvider } from "./context";
import { AlertList } from "./Dashboard";
import { useDebounced } from "./fields";
import { roleName } from "./format";
import { canCreate, MODULES, ROLES } from "./modules";
import GuidedTour from "./GuidedTour";
import RecordForm from "./RecordForm";
import RecordPanel from "./RecordPanel";
import { Empty, Status } from "./ui";
import "./erp.css";

const NAVY = "transparent";
const RAIL_THEME = { components: { Menu: { darkItemBg: NAVY, darkSubMenuItemBg: NAVY, darkPopupBg: "var(--bg-1)", darkItemColor: "var(--text-2)", darkGroupTitleColor: "var(--text-3)", darkItemHoverBg: "var(--table-row-hover-bg)", darkItemSelectedBg: "var(--pill-sky-bg)", darkItemSelectedColor: "var(--accent)", itemHeight: 36, itemMarginInline: 8, itemBorderRadius: 7, fontSize: 13.5, collapsedIconSize: 17, iconSize: 16 } } };

const HUB_ICONS: Record<string, ReactNode> = {
  Commercial: <FileDoneOutlined />, Finance: <BankOutlined />, Operations: <ToolOutlined />, Sales: <FundOutlined />, Customers: <TeamOutlined />, Contracts: <AuditOutlined />, "Regional operations": <EnvironmentOutlined />,
  Procurement: <ShoppingCartOutlined />, "Warehouse & spares": <InboxOutlined />, "Safety & yard": <SafetyCertificateOutlined />, "Projects & service": <ToolOutlined />, People: <TeamOutlined />, "Leave & travel": <CalendarOutlined />,
  "Project completion": <CarryOutOutlined />, "My work": <SolutionOutlined />, Safety: <SafetyCertificateOutlined />, "On site": <EnvironmentOutlined />, Claims: <WalletOutlined />, "Juja inventory": <DatabaseOutlined />, System: <SettingOutlined />,
};
/** Pages that sit beside modules of the same kind. */
const VIEW_HUBS: Record<string, { hub: string; label: string }> = {
  people: { hub: "People", label: "People & employment" }, "hr-services": { hub: "People", label: "HR service desk" }, "hr-work": { hub: "People", label: "HR lifecycle" }, "hr-attendance": { hub: "People", label: "Staff attendance" }, "hr-notices": { hub: "People", label: "Policies & notices" }, payroll: { hub: "Finance", label: "Kenyan payroll" },
  "procurement-tracker": { hub: "Procurement", label: "Procurement tracker" },
  "stock-planning": { hub: "Warehouse & spares", label: "Replenishment planning" }, "company-readiness": { hub: "System", label: "Company data readiness" },
  "purchase-orders": { hub: "Procurement", label: "Purchase orders" }, "financial-sign-off": { hub: "Project completion", label: "Financial sign-off" },
  setup: { hub: "System", label: "Company setup" }, "approval-rules": { hub: "System", label: "Approval rules" }, "region-access": { hub: "System", label: "Regional access" },
  support: { hub: "System", label: "Account helpdesk" }, "permission-matrix": { hub: "System", label: "Permission matrix" }, "system-health": { hub: "System", label: "System health" },
};
/** The established inventory screens, which stay the source of stock movements. */
const INVENTORY: Array<[AppPageKey, string, string]> = [
  ["inventory", "/inventory", "Items and stock"], ["requests", "/requests", "Stock requests"], ["deliveries", "/deliveries", "Deliveries"], ["operations", "/operations", "Counts, transfers and returns"],
  ["suppliers", "/suppliers", "Suppliers"], ["locations", "/locations", "Locations"], ["categories", "/categories", "Categories"],
];

type Hub = { title: string; items: Array<{ path: string; label: string }> };

function useHubs(): Hub[] {
  const { key, context, role } = useWorkspace();
  return useMemo(() => {
    if (!context) return [];
    const hubs = new Map<string, Hub["items"]>(context.navigation.map((group) => [group.title, group.modules.map((kind) => ({ path: `/${key}/${kind}`, label: MODULES[kind].label }))]));
    const add = (hub: string, item: Hub["items"][number]) => hubs.set(hub, [...(hubs.get(hub) || []), item]);
    if (key === "erp") INVENTORY.filter(([page]) => canAccessPage(role, page)).forEach(([, path, label]) => add("Juja inventory", { path, label }));
    add(key === "field" ? "My work" : "Employee services", { path: `/${key}/my-hr`, label: "My HR services" });
    if (key === "field") add("My work", { path: `/${key}/my-tasks`, label: "My follow-ups" });
    context.views.filter((view) => VIEW_HUBS[view]).forEach((view) => add(VIEW_HUBS[view].hub, { path: `/${key}/${view}`, label: VIEW_HUBS[view].label }));
    if (key === "erp" || key === "executive") {
      if (role === "admin" && key === "erp") add("System", { path: "/users", label: "Users" });
      if (canAccessPage(role, "audit")) add("System", { path: "/audit", label: "Audit log" });
    }
    return [...hubs].map(([title, items]) => ({ title, items }));
  }, [context, key, role]);
}

function Rail({ collapsed, onNavigate }: { collapsed?: boolean; onNavigate?: () => void }) {
  const { key, context, region } = useWorkspace();
  const { pathname } = useLocation();
  const hubs = useHubs();
  const decides = Boolean(context?.views.includes("approvals"));
  const waiting = useErp<ErpRow[]>(decides ? "approvals" : null, { workspace: key, region });
  const [application, view] = pathname.split("/").slice(1);
  const here = application === key ? `/${key}${view ? `/${view}` : ""}` : pathname;
  const current = hubs.find((hub) => hub.items.some((item) => item.path === here))?.title;
  const all = hubs.reduce((sum, hub) => sum + hub.items.length, 0) <= 13;
  const [opened, setOpened] = useState<string[]>();
  useEffect(() => { if (current) setOpened((now) => (now && !now.includes(current) ? [...now, current] : now)); }, [current]);
  const link = (path: string, label: ReactNode) => <Link to={path} onClick={onNavigate}>{label}</Link>;
  const count = waiting.data?.length || 0;
  const items: MenuProps["items"] = [
    { key: `/${key}`, icon: <DashboardOutlined />, label: link(`/${key}`, "Dashboard") },
    ...(decides ? [{ key: `/${key}/approvals`, icon: <Badge dot={collapsed && count > 0} color="#f47230"><CarryOutOutlined /></Badge>, label: link(`/${key}/approvals`, <span className="wk-rail-count">Approvals{count > 0 && <b>{count}</b>}</span>) }] : []),
    ...(context?.views.includes("customers") ? [{ key: `/${key}/customers`, icon: <TeamOutlined />, label: link(`/${key}/customers`, "Customers") }] : []),
    ...(context?.reports.length ? [{ key: `/${key}/reports`, icon: <LineChartOutlined />, label: link(`/${key}/reports`, "Reports") }] : []),
    { type: "divider" as const },
    ...hubs.map((hub) => ({ key: hub.title, icon: HUB_ICONS[hub.title] || <AppstoreOutlined />, label: hub.title, children: hub.items.map((item) => ({ key: item.path, label: link(item.path, item.label) })) })),
  ];
  const openKeys = opened ?? (all ? hubs.map((hub) => hub.title) : [current ?? hubs[0]?.title].filter(Boolean) as string[]);
  return <ConfigProvider theme={RAIL_THEME}><Menu theme="dark" mode="inline" inlineCollapsed={collapsed} inlineIndent={14} selectedKeys={[here]} items={items} {...(collapsed ? {} : { openKeys, onOpenChange: setOpened })} /></ConfigProvider>;
}

function Brand({ collapsed }: { collapsed?: boolean }) {
  const { key, context } = useWorkspace();
  const navigate = useNavigate();
  const [logo, setLogo] = useState(logoMark);
  useEffect(() => { getBrandingSettings().then((saved) => saved.branding_logo_url && setLogo(saved.branding_logo_url)).catch(() => undefined); }, []);
  const others = useApplications().filter((item) => item.key !== key);
  const name = applications[key].title;
  return <div className="wk-brand" data-tour="brand">
    <Link to={`/${key}`} className="wk-logo" aria-label={`Western Pumps ${name}, dashboard`}><img src={logo} alt="" onError={() => setLogo(logoMark)} /></Link>
    {!collapsed && (context && others.length ? <Dropdown trigger={["click"]} menu={{ items: others.map((item) => ({ key: item.path, label: item.title })), onClick: (item) => navigate(item.key) }}><button type="button" className="wk-switch"><span><small>Application</small>{name}</span><DownOutlined aria-hidden /></button></Dropdown> : <div className="wk-switch"><span><small>Application</small>{name}</span></div>)}
  </div>;
}

/** The applications this person can move to, with the older screens where they still belong. */
function useApplications() {
  const { context, role } = useWorkspace();
  return useMemo(() => [
    ...(context?.applications || []).map((item) => ({ key: item.key, title: item.title, path: `/${item.key}` })),
    ...(["technician", "lead_technician"].includes(role) ? [{ key: "jobs", title: "My jobs and stock requests", path: "/dashboard" }] : []),
    ...(role === "admin" ? [{ key: "admin", title: "System administration", path: "/dashboard" }] : []),
  ], [context, role]);
}

type Hit = { kind: string; id: number; document_no: string; region: string; workspace: string | null; title: string; customer?: string; status?: string };

function GlobalSearch({ autoFocus, onOpen }: { autoFocus?: boolean; onOpen?: () => void }) {
  const { open } = useWorkspace();
  const [words, setWords] = useState("");
  const q = useDebounced(words.trim());
  const ready = q.length >= 2;
  const { data = [], isFetching, error } = useErp<Hit[]>(ready ? "search" : null, { q });
  const field = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (autoFocus) return undefined;
    const focus = (event: KeyboardEvent) => { if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") { event.preventDefault(); field.current?.querySelector("input")?.focus(); } };
    window.addEventListener("keydown", focus);
    return () => window.removeEventListener("keydown", focus);
  }, [autoFocus]);
  return <div ref={field} className="wk-search"><AutoComplete value={words} onChange={setWords} autoFocus={autoFocus} popupMatchSelectWidth={autoFocus ? true : 460} listHeight={420} defaultActiveFirstOption
    options={ready ? data.map((hit) => ({ value: `${hit.kind}:${hit.id}`, hit })) : []}
    optionRender={(option) => { const hit = (option.data as { hit: Hit }).hit; return <div className="wk-hit"><span><strong>{hit.title}</strong><small>{[MODULES[hit.kind]?.label, hit.document_no, hit.customer, hit.region].filter(Boolean).join(" · ")}</small></span><Status value={hit.status} /></div>; }}
    notFoundContent={!ready ? null : error ? getApiErrorMessage(error, "Search is not available") : isFetching ? "Searching…" : `Nothing matches “${q}”`}
    onSelect={(_, option) => { const { hit } = option as unknown as { hit: Hit }; setWords(""); onOpen?.(); open(hit.kind, hit.id, hit.workspace); }}>
    <Input prefix={<SearchOutlined />} allowClear aria-label="Search all records" placeholder="Customer, invoice, contract, quote, serial or project" />
  </AutoComplete></div>;
}

function RegionSwitch() {
  const { context, region, setRegion } = useWorkspace();
  if (!context?.regions.length) return null;
  if (context.regions.length === 1) return <span className="wk-region"><EnvironmentOutlined aria-hidden /> {context.regions[0]}</span>;
  return <Select className="wk-region-select" aria-label="Region" suffixIcon={<EnvironmentOutlined />} value={region || ""} onChange={(value) => setRegion(value || undefined)} popupMatchSelectWidth={210} options={[{ value: "", label: "All regions" }, ...context.regions.map((value) => ({ value, label: value }))]} />;
}

function QuickCreate({ compact }: { compact?: boolean }) {
  const { key, context, role, create } = useWorkspace();
  const groups = (context?.navigation || []).map((group) => ({ type: "group" as const, key: group.title, label: group.title, children: group.modules.filter((kind) => canCreate(role, kind)).map((kind) => ({ key: kind, label: capital(MODULES[kind].one) })) })).filter((group) => group.children.length);
  if (key === "crm" && ROLES.SALES.includes(role)) groups.unshift({ type: "group", key: "customer", label: "Customer", children: [{ key: "customers", label: "Customer" }] });
  if (!groups.length) return null;
  // A module can appear in two groups; offer it once.
  const seen = new Set<string>();
  const items = groups.map((group) => ({ ...group, children: group.children.filter((item) => !seen.has(item.key) && seen.add(item.key)) })).filter((group) => group.children.length);
  return <Dropdown trigger={["click"]} placement="bottomRight" overlayClassName="wk-create-menu" menu={{ items, onClick: (item) => create(item.key) }}><Button type="primary" icon={<PlusOutlined />} aria-label="Quick create">{compact ? null : "Quick create"}</Button></Dropdown>;
}
const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/** Refreshes every minute, so a new approval or overdue invoice appears without a reload. */
function Bell() {
  const { open } = useWorkspace();
  const client = useQueryClient();
  const query = useErp<{ items: AlertItem[]; unread: number; total: number }>("notifications", undefined, 60_000);
  const [shown, setShown] = useState(false);
  const unread = query.data?.items.filter((item) => !item.read).map((item) => item.key) || [];
  const mark = (keys: string[]) => { if (keys.length) void erp.post("notifications/read", { keys }).then(() => client.invalidateQueries({ queryKey: ["erp", "notifications"] })).catch(() => undefined); };
  const body = <div className="wk-bell"><header><strong>Notifications</strong>{unread.length > 0 && <button type="button" className="wk-link" onClick={() => mark(unread)}>Mark all as read</button>}</header>
    {query.data?.items.length ? <AlertList items={query.data.items} onOpen={(item) => { setShown(false); if (!item.read) mark([item.key]); open(item.module, item.record_id, item.workspace); }} /> : <Empty>Nothing needs your attention</Empty>}
    {query.data && query.data.total > query.data.items.length && <p className="wk-list-note">Showing {query.data.items.length} of {query.data.total}</p>}</div>;
  return <Popover open={shown} onOpenChange={setShown} trigger="click" placement="bottomRight" arrow={false} overlayClassName="wk-bell-popover" content={body}>
    <Button type="text" className="wk-tool" data-tour="notifications" aria-label={`Notifications, ${query.data?.unread || 0} unread`} icon={<Badge count={query.data?.unread || 0} size="small" overflowCount={99}><BellOutlined /></Badge>} />
  </Popover>;
}

function AccountMenu({ name, role, workspace, onTour, tourBlocked }: { name: string; role: string; workspace?: WorkspaceKey; onTour?: () => void; tourBlocked?: boolean }) {
  const { logout } = useAuth();
  const { isDarkMode, toggleTheme } = useThemeMode();
  const { installed, install, dialog } = useInstall();
  const navigate = useNavigate();
  const items: MenuProps["items"] = [
    { key: "who", disabled: true, className: "wk-who", label: <><strong>{name}</strong><small>{roleName(role)}</small></> },
    { type: "divider" },
    ...(workspace ? [{ key: `/${workspace}/my-tasks`, label: "My follow-ups" }, { key: `/${workspace}/my-hr`, label: "My HR" }] : [{ key: "/apps", label: "Applications" }]),
    { key: "/my-settings", label: "Profile and password" },
    ...(onTour ? [{ key: "tour", label: "Take a guided tour", disabled: tourBlocked }] : []),
    { key: "/workspace-guide", label: "User guide" },
    { key: "theme", label: isDarkMode ? "Light theme" : "Dark theme" },
    ...(installed ? [] : [{ key: "install", label: "Install app" }]),
    { type: "divider" },
    { key: "logout", label: "Sign out" },
  ];
  return <><Dropdown trigger={["click"]} placement="bottomRight" menu={{ items, onClick: ({ key }) => {
    if (key === "tour") onTour?.();
    else if (key === "theme") toggleTheme();
    else if (key === "install") void install();
    else if (key === "logout") { logout(); navigate("/login"); }
    else navigate(key);
  } }}><Button type="text" className="wk-tool" aria-label={`Account: ${name}`} icon={<UserOutlined />} /></Dropdown>{dialog}</>;
}

function Frame({ children }: { children: ReactNode }) {
  const { context, key, role, form, action } = useWorkspace();
  const [tourRequested, setTourRequested] = useState(0);
  const screens = Grid.useBreakpoint();
  const { pathname } = useLocation();
  const narrow = screens.lg === false;
  const phone = screens.md === false;
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem("wp_rail") === "collapsed");
  const [drawer, setDrawer] = useState(false);
  const [searching, setSearching] = useState(false);
  const toggle = () => { const next = !collapsed; setCollapsed(next); localStorage.setItem("wp_rail", next ? "collapsed" : "open"); };
  useEffect(() => { setDrawer(false); window.scrollTo(0, 0); }, [pathname]);
  return <div className={`wk-shell${collapsed ? " is-collapsed" : ""}`}>
    <a className="wk-skip" href="#wk-main">Skip to content</a>
    {!narrow && <aside className="wk-rail"><Brand collapsed={collapsed} /><nav data-tour="navigation" aria-label={`${applications[key].title} menu`}><Rail collapsed={collapsed} /></nav>
      <button type="button" className="wk-collapse" onClick={toggle} aria-label={collapsed ? "Expand menu" : "Collapse menu"}>{collapsed ? <MenuUnfoldOutlined /> : <><MenuFoldOutlined /> Collapse menu</>}</button></aside>}
    {narrow && <Drawer open={drawer} onClose={() => setDrawer(false)} placement="left" width={286} closable={false} className="wk-rail-drawer" rootClassName="wk-nav-drawer"><Brand /><nav data-tour="navigation" aria-label={`${applications[key].title} menu`}><Rail onNavigate={() => setDrawer(false)} /></nav></Drawer>}
    <div className="wk-body">
      <header className="wk-top">
        {narrow && <Button type="text" className="wk-tool" aria-label="Open menu" icon={<MenuOutlined />} onClick={() => setDrawer(true)} />}
        {phone ? <strong className="wk-top-name">{applications[key].title}</strong> : <GlobalSearch />}
        <div className="wk-top-tools">
          {phone && <Button type="text" className="wk-tool" aria-label="Search all records" icon={<SearchOutlined />} onClick={() => setSearching(true)} />}
          {!phone && <RegionSwitch />}<QuickCreate compact={narrow} /><Bell />
          <Button data-tour="help" className="wk-tour-start" aria-label="Take a guided tour" title="Take a tour" icon={<QuestionCircleOutlined />} disabled={!context || Boolean(form || action)} onClick={() => setTourRequested((value) => value + 1)}>{phone ? null : "Take a tour"}</Button>
          <AccountMenu name={context?.user.name || ""} role={role} workspace={key} onTour={() => setTourRequested((value) => value + 1)} tourBlocked={Boolean(form || action)} />
        </div>
      </header>
      {phone && <div className="wk-phone-region"><RegionSwitch /></div>}
      <AppNotices />
      <GuidedTour requested={tourRequested} />
      <main id="wk-main" className="wk-main">{children}</main>
    </div>
    <Modal open={searching} onCancel={() => setSearching(false)} footer={null} title="Search all records" destroyOnHidden style={{ top: 16 }}><GlobalSearch autoFocus onOpen={() => setSearching(false)} /></Modal>
    <RecordPanel />
    <RecordForm />
    <ActionModal />
  </div>;
}

export default function WorkspaceShell({ workspace, children }: { workspace: WorkspaceKey; children: ReactNode }) {
  return <WorkspaceProvider key={workspace} workspace={workspace}><Frame>{children}</Frame></WorkspaceProvider>;
}

/** For pages outside an application: the launcher, the profile and the guide. */
export function SimpleShell({ children }: { children: ReactNode }) {
  const { user, isAdmin } = useAuth();
  return <div className="wk-simple"><header className="wk-top"><Link to="/apps" className="wk-logo wk-logo--plain" aria-label="Western Pumps applications"><img src={logoMark} alt="" /></Link>
    <div className="wk-top-tools"><AccountMenu name={user?.full_name || user?.email || "Preview administrator"} role={user?.role || (isAdmin ? "admin" : "")} /></div></header><AppNotices /><main className="wk-simple-main">{children}</main></div>;
}
