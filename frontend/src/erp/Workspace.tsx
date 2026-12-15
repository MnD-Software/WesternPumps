import { EmployeeServicesPage, PeoplePage, HRServicesPage, HRWorkPage, HRAttendancePage, HRNoticesPage, PayrollPage } from "./HR";
/** Turns an address such as /erp/projects/12 into a page. */
import { Component, useEffect, type ComponentType, type ReactNode } from "react";
import { Button, Skeleton } from "antd";
import { useLocation } from "react-router-dom";
import { getApiErrorMessage } from "../api/error";
import { applications, canOpenWorkspaceView, type WorkspaceKey } from "../utils/workspaces";
import { ApprovalRulesPage, NotFoundPage, PermissionMatrixPage, RegionAccessPage, SetupPage, SupportPage, SystemHealthPage } from "./Admin";
import { useWorkspace } from "./context";
import Dashboard from "./Dashboard";
import ProcurementTracker from "./ProcurementTracker";
import { StockPlanningPage, CompanyReadinessPage } from "./Planning";
import ModulePage from "./ModulePage";
import { MODULES } from "./modules";
import { ApprovalsPage, ClosureQueuePage, ComparisonPage, MyHrPage, MyTasksPage, PurchaseOrdersPage, ReportsPage } from "./Office";
import { ContractPage, CustomerPage, CustomersPage, GatePage, ProjectPage } from "./Records";
import WorkspaceShell from "./Shell";

const PAGES: Record<string, { title: string; page: ComponentType }> = {
  people: { title: "People & employment", page: PeoplePage }, "hr-services": { title: "HR service desk", page: HRServicesPage }, "hr-work": { title: "HR lifecycle", page: HRWorkPage }, "hr-attendance": { title: "Staff attendance", page: HRAttendancePage }, "hr-notices": { title: "Policies & notices", page: HRNoticesPage }, payroll: { title: "Kenyan payroll", page: PayrollPage },
  "procurement-tracker": { title: "Procurement tracker", page: ProcurementTracker },
  "stock-planning": { title: "Replenishment planning", page: StockPlanningPage }, "company-readiness": { title: "Company data readiness", page: CompanyReadinessPage },
  "": { title: "Dashboard", page: Dashboard }, approvals: { title: "Approvals", page: ApprovalsPage }, reports: { title: "Reports", page: ReportsPage }, customers: { title: "Customers", page: CustomersPage },
  "purchase-orders": { title: "Purchase orders", page: PurchaseOrdersPage }, "financial-sign-off": { title: "Financial sign-off", page: ClosureQueuePage }, "my-hr": { title: "My HR services", page: EmployeeServicesPage }, "my-tasks": { title: "My follow-ups", page: MyTasksPage },
  setup: { title: "Company setup", page: SetupPage }, "approval-rules": { title: "Approval rules", page: ApprovalRulesPage }, "region-access": { title: "Regional access", page: RegionAccessPage }, support: { title: "Account helpdesk", page: SupportPage },
  "permission-matrix": { title: "Permission matrix", page: PermissionMatrixPage }, "system-health": { title: "System health", page: SystemHealthPage },
};
const RECORDS: Record<string, ComponentType<{ id: number }>> = { projects: ProjectPage, contracts: ContractPage, customers: CustomerPage, "gate-passes": GatePage, requisitions: ComparisonPage };

/** Keeps one broken page from blanking the whole application. */
class Boundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    if (!this.state.failed) return this.props.children;
    return <div className="wk-problem" role="alert"><strong>This page stopped working</strong><p>Your saved records are not affected. Reload to continue; if it happens again, tell your administrator which page you were on.</p><Button onClick={() => window.location.reload()}>Reload</Button></div>;
  }
}

function View() {
  const { context, error } = useWorkspace();
  const [view = "", id] = useLocation().pathname.split("/").slice(2).filter(Boolean);
  if (context) {
    if (!canOpenWorkspaceView(context, view)) return <NotFoundPage />;
    const number = Number(id);
    if (id) {
      const Record = RECORDS[view];
      return Record && Number.isInteger(number) && number > 0 ? <Record id={number} /> : <NotFoundPage />;
    }
    const Listed = PAGES[view]?.page;
    return Listed ? <Listed /> : MODULES[view] ? <ModulePage kind={view} /> : <NotFoundPage />;
  }
  if (error) return <div className="wk-problem" role="alert"><strong>This application could not be opened</strong><p>{getApiErrorMessage(error, "Check your connection and reload the page.")}</p><Button onClick={() => window.location.reload()}>Reload</Button></div>;
  return <Skeleton active paragraph={{ rows: 8 }} />;
}

export default function Workspace({ workspace }: { workspace: WorkspaceKey }) {
  const { pathname } = useLocation();
  const view = pathname.split("/")[2] || "";
  useEffect(() => { document.title = `${PAGES[view]?.title || MODULES[view]?.label || "Page"} · ${applications[workspace].title} · Western Pumps`; }, [view, workspace]);
  return <WorkspaceShell workspace={workspace}><Boundary key={pathname}><View /></Boundary></WorkspaceShell>;
}
