import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import { App } from "antd";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocation, useNavigate } from "react-router-dom";
import { erp, type ErpContext, type ErpRow, type Params } from "../api/erp";
import { getApiErrorMessage } from "../api/error";
import type { WorkspaceKey } from "../utils/workspaces";
import type { Action } from "./actions";
import { MODULES } from "./modules";

/** Cached read. Earlier rows stay on screen while the same list is refiltered. */
export function useErp<T = any>(path: string | null, params?: Params, refetchInterval?: number) {
  return useQuery<T>({
    refetchInterval,
    queryKey: ["erp", path, params],
    queryFn: () => erp.get<T>(path!, params),
    enabled: path !== null,
    placeholderData: (previous: T | undefined, query: any) => (query?.queryKey[1] === path ? previous : undefined) as any,
  });
}

/** Runs a change once, reports the result and refreshes everything on screen. */
export function useSubmit() {
  const { message } = App.useApp();
  const client = useQueryClient();
  const [busy, setBusy] = useState(false);
  const run = useCallback(async <T,>(work: () => Promise<T>, done?: string | ((result: T) => string)): Promise<T | undefined> => {
    setBusy(true);
    try {
      const result = await work();
      if (done) message.success(typeof done === "function" ? done(result) : done);
      await client.invalidateQueries({ queryKey: ["erp"] });
      return result;
    } catch (error) {
      message.error(getApiErrorMessage(error, "That did not work. Check your connection and try again."), 6);
      return undefined;
    } finally {
      setBusy(false);
    }
  }, [client, message]);
  return { busy, run };
}

export type RecordRef = { kind: string; id: number };
type Workspace = {
  key: WorkspaceKey;
  context?: ErpContext;
  error: unknown;
  role: string;
  region?: string;
  setRegion: (region?: string) => void;
  /** Opens a record: a full page for projects, contracts and gate passes, a side panel for the rest. */
  open: (kind: string, id: number, workspace?: string | null) => void;
  record?: RecordRef;
  closeRecord: () => void;
  form?: { kind: string; initial?: Record<string, any> };
  create: (kind: string, initial?: Record<string, any>) => void;
  closeForm: () => void;
  action?: { action: Action; row: ErpRow; kind: string };
  act: (action: Action, row: ErpRow, kind: string) => void;
  closeAction: () => void;
  go: (path: string) => void;
};

const WorkspaceContext = createContext<Workspace | undefined>(undefined);

export function WorkspaceProvider({ workspace, children }: { workspace: WorkspaceKey; children: ReactNode }) {
  const navigate = useNavigate();
  const location = useLocation();
  const storageKey = `wp_region_${workspace}`;
  const [region, setRegionState] = useState<string | undefined>(() => sessionStorage.getItem(storageKey) || undefined);
  const [form, setForm] = useState<Workspace["form"]>();
  const [action, setAction] = useState<Workspace["action"]>();
  const { data: context, error } = useErp<ErpContext>("context", { workspace });

  const setRegion = useCallback((value?: string) => {
    setRegionState(value);
    if (value) sessionStorage.setItem(storageKey, value);
    else sessionStorage.removeItem(storageKey);
    const search = new URLSearchParams(location.search);
    if (search.has("page")) {
      search.delete("page");
      navigate({ pathname: location.pathname, search: search.toString() }, { replace: true });
    }
  }, [storageKey, location, navigate]);

  const record = useMemo(() => {
    const [kind, id] = (new URLSearchParams(location.search).get("record") || "").split(":");
    return kind && MODULES[kind] && Number(id) > 0 ? { kind, id: Number(id) } : undefined;
  }, [location.search]);

  const open = useCallback((kind: string, id: number, target?: string | null) => {
    const home = !context || context.modules.includes(kind) || !target ? workspace : target;
    if (MODULES[kind]?.page) {
      navigate(`/${home}/${kind}/${id}`);
      return;
    }
    const here = location.pathname.split("/")[1] === home ? location : { pathname: `/${home}/${kind}`, search: "" };
    const search = new URLSearchParams(here.search);
    search.set("record", `${kind}:${id}`);
    navigate(`${here.pathname}?${search}`);
  }, [context, location, navigate, workspace]);

  const closeRecord = useCallback(() => {
    const search = new URLSearchParams(location.search);
    search.delete("record");
    navigate({ pathname: location.pathname, search: search.toString() }, { replace: true });
  }, [location, navigate]);

  // A region that the account can no longer use must not keep filtering its lists.
  const activeRegion = region && context && !context.regions.includes(region) ? undefined : region;
  const value = useMemo<Workspace>(() => ({
    key: workspace, context, error, role: context?.role || "", region: activeRegion, setRegion, open, record, closeRecord,
    form, create: (kind, initial) => setForm({ kind, initial }), closeForm: () => setForm(undefined),
    action, act: (next, row, kind) => setAction({ action: next, row, kind }), closeAction: () => setAction(undefined),
    go: (path) => navigate(`/${workspace}${path ? `/${path}` : ""}`),
  }), [workspace, context, error, activeRegion, setRegion, open, record, closeRecord, form, action, navigate]);

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}

export function useWorkspace() {
  const value = useContext(WorkspaceContext);
  if (!value) throw new Error("useWorkspace must be used inside WorkspaceProvider");
  return value;
}
