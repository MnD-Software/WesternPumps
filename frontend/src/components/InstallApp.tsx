import { useState, useSyncExternalStore } from "react";
import { Alert, Button, Modal } from "antd";
import { useQuery } from "@tanstack/react-query";
import { useAuth } from "../state/AuthContext";
import { erp } from "../api/erp";
import { DownloadOutlined, ReloadOutlined } from "@ant-design/icons";

type InstallEvent = Event & { prompt(): Promise<void>; userChoice: Promise<{ outcome: string }> };
type Signals = { prompt?: InstallEvent; installed: boolean; offline: boolean; update?: ServiceWorker };

// The browser announces these once, often before any page is ready, so they are kept here.
let signals: Signals = { installed: window.matchMedia("(display-mode: standalone)").matches, offline: !navigator.onLine };
const listeners = new Set<() => void>();
const change = (next: Partial<Signals>) => {
  signals = { ...signals, ...next };
  listeners.forEach((listener) => listener());
};
window.addEventListener("beforeinstallprompt", (event) => { event.preventDefault(); change({ prompt: event as InstallEvent }); });
window.addEventListener("appinstalled", () => change({ installed: true, prompt: undefined }));
window.addEventListener("online", () => change({ offline: false }));
window.addEventListener("offline", () => change({ offline: true }));
window.addEventListener("wp-update-ready", (event) => change({ update: (event as CustomEvent<ServiceWorker>).detail }));

const subscribe = (listener: () => void) => { listeners.add(listener); return () => { listeners.delete(listener); }; };
const useSignals = () => useSyncExternalStore(subscribe, () => signals);

/** Connection and update notices, shown above every page. */
export function AppNotices() {
  const { offline, update } = useSignals();
  const { isAuthenticated } = useAuth();
  const { data: profile } = useQuery({ queryKey: ["erp", "data-profile"], queryFn: () => erp.get<{ preview: boolean; profile: string }>("data-profile"), enabled: isAuthenticated, staleTime: 300000 });
  return <>
    {profile?.preview && <Alert banner type="info" message={profile.profile === "company" ? "Company data review: source-backed inventory and zoning. Unconfirmed values are flagged; demonstration logins remain separate from real user accounts." : "Workflow demonstration: people, transactions, balances and supporting documents are examples."} />}
    {offline && <Alert banner type="warning" message="You are offline. Reconnect before you save or approve anything." />}
    {update && <Alert banner type="info" message="An update is ready. Save your work first." action={<Button size="small" icon={<ReloadOutlined />} onClick={() => {
      navigator.serviceWorker.addEventListener("controllerchange", () => window.location.reload(), { once: true });
      update.postMessage({ type: "SKIP_WAITING" });
    }}>Update now</Button>} />}
  </>;
}

/** Installs where the browser allows it, and explains the steps where it does not. */
export function useInstall() {
  const { prompt, installed } = useSignals();
  const [help, setHelp] = useState(false);
  const install = async () => {
    if (!prompt) { setHelp(true); return; }
    await prompt.prompt();
    await prompt.userChoice;
    change({ prompt: undefined });
  };
  const dialog = <Modal title="Install Western Pumps" open={help} onCancel={() => setHelp(false)} footer={<Button type="primary" onClick={() => setHelp(false)}>Done</Button>}>
    <p><strong>Android:</strong> in Chrome, open the menu and choose Install app or Add to Home screen.</p>
    <p><strong>iPhone or iPad:</strong> in Safari, tap Share, then Add to Home Screen.</p>
    <p><strong>Windows or Mac:</strong> in Chrome or Edge, use the install icon in the address bar.</p>
    <p>The site must use HTTPS. You still need a connection to see or save records.</p>
  </Modal>;
  return { installed, install, dialog };
}

export default function InstallApp() {
  const { installed, install, dialog } = useInstall();
  return <>{!installed && <Button icon={<DownloadOutlined />} onClick={() => void install()}>Install app</Button>}{dialog}</>;
}
