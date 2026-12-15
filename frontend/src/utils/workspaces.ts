import { roleMatches } from "./roles";
/** The applications and who opens them. Plain data: tests load this file on its own. */
export type WorkspaceKey = "executive" | "crm" | "erp" | "hr" | "field";

export const applications: Record<WorkspaceKey, { title: string; subtitle: string; color: string; roles: string[] }> = {
  executive: { title: "Executive", subtitle: "Revenue, contracts, projects and final approvals", color: "#0b2242", roles: ["admin", "managing_director", "manager"] },
  crm: { title: "CRM", subtitle: "Customers, opportunities, quotations and contracts", color: "#2463a0", roles: ["admin", "manager", "managing_director", "contracts", "regional_manager"] },
  erp: { title: "ERP", subtitle: "Finance, procurement, inventory and operations", color: "#137c75", roles: ["admin", "manager", "managing_director", "finance", "store_manager", "procurement", "projects", "hsseq", "yard", "user_support", "audit_reviewer"] },
  hr: { title: "HR & Administration", subtitle: "Employees, leave, certifications and project closure", color: "#8753ab", roles: ["admin", "hr_officer", "hr_manager"] },
  field: { title: "Field Operations", subtitle: "Assigned projects, site attendance and safety", color: "#ad6b20", roles: ["admin", "manager", "projects", "lead_technician", "technician"] },
};

export const isWorkspace = (value: string | undefined): value is WorkspaceKey => Boolean(value && Object.prototype.hasOwnProperty.call(applications, value));
export const canOpenWorkspace = (role: string | null | undefined, key: WorkspaceKey) => roleMatches(role, applications[key].roles);
export const workspacesFor = (role: string | null | undefined) => (Object.keys(applications) as WorkspaceKey[]).filter((key) => canOpenWorkspace(role, key));

const HOME: Record<string, string> = {
  hr_director: "/hr", managing_director: "/executive", contracts: "/crm", regional_manager: "/crm", hr_officer: "/hr", hr_manager: "/hr",
  finance: "/erp", store_manager: "/erp", procurement: "/erp", projects: "/erp", hsseq: "/erp", yard: "/erp", user_support: "/erp", audit_reviewer: "/erp",
  admin: "/apps", manager: "/apps",
};
/** Where a role starts. Everyone else keeps the technician and delivery pages. */
export const roleHome = (role: string | null | undefined) => HOME[role || ""] || "/dashboard";
/** The application that frames the older inventory pages for a department role. */
export const homeWorkspace = (role: string | null | undefined) => {
  const key = roleHome(role).slice(1);
  return isWorkspace(key) ? key : undefined;
};
/** A department's own menu also defines which manually entered addresses it opens. */
export function canOpenWorkspaceView(context: { modules: string[]; views: string[]; reports: unknown[] }, view: string): boolean {
  return view === "" || context.modules.includes(view) || context.views.includes(view)
    || (view === "reports" && context.reports.length > 0)
    || view === "my-hr" || view === "my-tasks";
}
