import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Alert, App, Button, Tour, type TourProps } from "antd";
import { useLocation, useNavigate } from "react-router-dom";
import { applications } from "../utils/workspaces";
import { useWorkspace } from "./context";
import { buildTour, tourStorageKey } from "./tourSteps";

function saved(key: string) {
  try { return ["complete", "dismissed"].includes(localStorage.getItem(key) || ""); } catch { return false; }
}

function visibleTarget(target: string) {
  const selectors: Record<string, string> = {
    brand: '[data-tour="brand"]',
    navigation: '[data-tour="navigation"], [aria-label="Open menu"]',
    page: "#wk-main .wk-page-head",
    notifications: '[data-tour="notifications"]',
    help: '[data-tour="help"]',
  };
  return Array.from(document.querySelectorAll<HTMLElement>(selectors[target] || "")).find((node) => node.getClientRects().length && getComputedStyle(node).visibility !== "hidden") || null;
}

export default function GuidedTour({ requested }: { requested: number }) {
  const { context, key, role, form, action } = useWorkspace();
  const location = useLocation();
  const navigate = useNavigate();
  const { message } = App.useApp();
  const [open, setOpen] = useState(false);
  const [current, setCurrent] = useState(0);
  const [hidden, setHidden] = useState(false);
  const lastRequest = useRef(0);
  const expectedPath = useRef(location.pathname);
  const identity = context ? tourStorageKey(context.user.id, role, key) : "";
  const steps = useMemo(() => context ? buildTour(context, key, applications[key].title) : [], [context, key]);
  useEffect(() => { setHidden(identity ? saved(identity) : true); setOpen(false); }, [identity]);
  const remember = useCallback((value: string) => {
    try { if (identity) localStorage.setItem(identity, value); } catch { /* Browser privacy mode still allows the tour. */ }
    setHidden(true);
  }, [identity]);
  const start = useCallback(() => {
    if (!context) return;
    const dialog = Array.from(document.querySelectorAll<HTMLElement>('[role="dialog"]')).some((node) => node.getClientRects().length > 0);
    if (form || action || dialog) { message.info("Finish or close the open form or dialog before starting a tour."); return; }
    expectedPath.current = location.pathname;
    setCurrent(0);
    setOpen(true);
  }, [context, form, action, location.pathname, message]);
  useEffect(() => {
    if (requested > lastRequest.current) { lastRequest.current = requested; start(); }
  }, [requested, start]);
  useEffect(() => {
    if (open && location.pathname !== expectedPath.current) setOpen(false);
  }, [location.pathname, open]);
  useEffect(() => {
    if (!open) return;
    const keyboard = (event: KeyboardEvent) => {
      if (event.key === "Escape") { event.preventDefault(); setOpen(false); remember("dismissed"); }
      if (event.key !== "Tab") return;
      const panel = document.querySelector<HTMLElement>(".wk-guided-tour .ant-tour-content");
      const controls = Array.from(panel?.querySelectorAll<HTMLElement>('button:not([disabled]), a[href]') || []).filter((node) => node.getClientRects().length);
      if (!controls.length) return;
      const first = controls[0], last = controls[controls.length - 1];
      if (!panel?.contains(document.activeElement) || !event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
      else if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
    };
    document.addEventListener("keydown", keyboard);
    return () => { document.removeEventListener("keydown", keyboard); document.querySelector<HTMLElement>('[data-tour="help"]')?.focus({ preventScroll: true }); };
  }, [open, remember]);
  const move = (index: number) => {
    const next = steps[index];
    if (!next) return;
    if (next.path) {
      expectedPath.current = next.path;
      navigate(next.path);
    }
    setCurrent(index);
  };
  const tourSteps: TourProps["steps"] = steps.map((step, index) => ({
    title: step.title,
    description: <div className="wk-tour-description"><p>{step.text}</p>{step.id === "finish" && <a href="/user-guide.html" target="_blank" rel="noreferrer">Open the complete user guide</a>}</div>,
    target: () => visibleTarget(step.target) || document.querySelector<HTMLElement>('[data-tour="help"]')!,
    nextButtonProps: { children: index === steps.length - 1 ? "Finish tour" : "Next" },
    prevButtonProps: { children: "Back" },
  }));
  if (!context) return null;
  return <>
    {!hidden && !open && <Alert className="wk-tour-welcome" type="info" showIcon closable onClose={() => remember("dismissed")} message={`New to ${applications[key].title}?`} description="Take a short guided tour of your screens and daily responsibilities." action={<Button onClick={start}>Start guided tour</Button>} />}
    <Tour open={open} current={current} steps={tourSteps} onChange={move} disabledInteraction scrollIntoViewOptions={{ block: "center" }}
      onClose={() => { setOpen(false); remember("dismissed"); }} onFinish={() => { setOpen(false); remember("complete"); }}
      indicatorsRender={(index, total) => <span aria-live="polite">Step {index + 1} of {total}</span>} rootClassName="wk-guided-tour" />
  </>;
}
