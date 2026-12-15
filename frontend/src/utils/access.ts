import { roleMatches } from "./roles";
import type { UserRole } from "../api/types";
import { applications, isWorkspace, roleHome } from "./workspaces";

export type AppPageKey =
  | "assistant"
  | "console"
  | "dashboard"
  | "customers"
  | "jobs"
  | "deliveries"
  | "inventory"
  | "operations"
  | "categories"
  | "locations"
  | "suppliers"
  | "requests"
  | "approvals"
  | "reports"
  | "reports_v2"
  | "store_manager_reports"
  | "lead_tech_reports"
  | "technician_reports"
  | "users"
  | "admin_settings"
  | "guide"
  | "inventory_guide"
  | "my_settings"
  | "my_zones"
  | "audit"
  | "inventory_science"
  | "platform"
  | "executive"
  | "erp"
  | "crm"
  | "hr"
  | "field"
  | "workflow";

const ERP_ROLES: UserRole[] = ["admin", "manager", "finance", "store_manager", "technician", "lead_technician", "managing_director", "contracts", "regional_manager", "procurement", "hr_officer", "hr_manager", "hsseq", "projects", "yard", "user_support", "audit_reviewer"];

const ACCESS_RULES: Record<AppPageKey, UserRole[]> = {
  executive: applications.executive.roles as UserRole[],
  erp: applications.erp.roles as UserRole[],
  crm: applications.crm.roles as UserRole[],
  hr: applications.hr.roles as UserRole[],
  field: applications.field.roles as UserRole[],
  assistant: ["admin", "manager", "store_manager", "approver", "lead_technician", "technician", "finance", "staff"],
  console: ["admin", "manager"],
  dashboard: ["admin", "manager", "store_manager", "approver", "lead_technician", "technician", "staff", "rider", "driver"],
  customers: ["admin", "manager", "store_manager", "lead_technician"],
  jobs: ["admin", "manager", "store_manager", "lead_technician", "technician", "staff"],
  deliveries: ["admin", "manager", "store_manager", "lead_technician", "technician", "staff", "rider", "driver"],
  inventory: ["admin", "manager", "store_manager"],
  operations: ["admin", "manager", "store_manager", "finance"],
  categories: ["admin", "manager", "store_manager"],
  locations: ["admin", "manager", "store_manager"],
  suppliers: ["admin", "manager", "store_manager", "procurement"],
  requests: ["admin", "manager", "store_manager", "approver", "lead_technician", "technician", "staff"],
  approvals: ["admin", "manager", "approver"],
  // Admin, Manager, Finance: Full reports (supplier performance, inventory analytics, technician usage)
  reports: ["admin", "manager", "finance"],
  reports_v2: ["admin", "manager", "finance"],
  // Store Manager: Location-specific reports (supplier deliveries, inventory movement, stock consumption)
  store_manager_reports: ["admin", "manager", "store_manager", "finance"],
  // Lead Technician: Job creation + technician activity reports
  lead_tech_reports: ["admin", "manager", "lead_technician"],
  // Technician: Personal performance reports (own items, completed tasks, faulty returns)
  technician_reports: ["admin", "manager", "lead_technician", "technician"],
  users: ["admin"],
  admin_settings: ["admin", "manager", "finance"],
  guide: ["admin", "manager", "store_manager", "approver", "lead_technician", "technician", "finance", "staff", "rider", "driver"],
  inventory_guide: ["admin", "manager", "store_manager"],
  my_settings: ["admin", "manager", "store_manager", "approver", "lead_technician", "technician", "finance", "staff", "rider", "driver"],
  my_zones: ["admin", "manager", "store_manager", "approver", "lead_technician", "technician", "staff"],
  audit: ["admin", "audit_reviewer", "managing_director"],
  inventory_science: ["admin", "manager", "store_manager"],
  platform: ["admin", "manager", "finance"],
  workflow: ["admin", "manager"],
};

export function normalizeRole(role: string | null | undefined): UserRole {
  const raw = (role || "technician").toLowerCase();
  if (ERP_ROLES.includes(raw as UserRole)) return raw as UserRole;
  if (raw === "hr_director") return "hr_director";
  if (raw === "staff") return "staff";
  if (raw === "lead_technician") return "lead_technician";
  if (raw === "store_manager") return "store_manager";
  if (raw === "manager") return "manager";
  if (raw === "approver") return "approver";
  if (raw === "finance") return "finance";
  if (raw === "rider") return "rider";
  if (raw === "driver") return "driver";
  if (raw === "admin") return "admin";
  return "technician";
}

export function canAccessPage(role: string | null | undefined, page: AppPageKey): boolean {
  if (isWorkspace(page)) return roleMatches((role || "").toLowerCase(), applications[page].roles);
  if (page === "my_settings" && roleMatches(normalizeRole(role), ERP_ROLES)) return true;
  return roleMatches(normalizeRole(role), ACCESS_RULES[page] as UserRole[]);
}

export function allowedLandingPages(role: string | null | undefined): string[] {
  const map: Array<{ page: AppPageKey; path: string }> = [
    { page: "executive", path: "/executive" },
    { page: "crm", path: "/crm" },
    { page: "hr", path: "/hr" },
    { page: "field", path: "/field" },
    { page: "erp", path: "/erp" },
    { page: "assistant", path: "/assistant" },
    { page: "console", path: "/console" },
    { page: "dashboard", path: "/dashboard" },
    { page: "jobs", path: "/jobs" },
    { page: "deliveries", path: "/deliveries" },
    { page: "requests", path: "/requests" },
    { page: "approvals", path: "/approvals" },
    { page: "inventory", path: "/inventory" },
    { page: "operations", path: "/operations" },
    { page: "customers", path: "/customers" },
    { page: "guide", path: "/guide" },
    { page: "inventory_guide", path: "/inventory-guide" },
    { page: "reports", path: "/reports" },
    { page: "store_manager_reports", path: "/store-manager-reports" },
    { page: "lead_tech_reports", path: "/lead-tech-reports" },
    { page: "technician_reports", path: "/technician-reports" },
    { page: "my_zones", path: "/my-zones" },
  ];
  return [...new Set([roleHome(role), ...map.filter((entry) => canAccessPage(role, entry.page)).map((entry) => entry.path)])];
}
