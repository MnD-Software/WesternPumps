import { useEffect, useState } from "react";
import { App, Button, Input, Modal, Select, Space } from "antd";
import { useWorkspace } from "./context";
import { readViews, viewStorageKey, type SavedView } from "./savedViews";

export default function SavedViews({ kind, q, status, onApply }: { kind: string; q: string; status: string; onApply: (view: SavedView) => void }) {
  const { context, key, region } = useWorkspace();
  const storage = viewStorageKey(context?.user.id || 0, key, kind);
  const [views, setViews] = useState<SavedView[]>([]);
  const [chosen, setChosen] = useState<string>();
  const [saving, setSaving] = useState(false);
  const [name, setName] = useState("");
  const { message } = App.useApp();
  useEffect(() => { try { setViews(readViews(localStorage.getItem(storage))); } catch { setViews([]); } setChosen(undefined); }, [storage]);
  const persist = (next: SavedView[]) => { try { localStorage.setItem(storage, JSON.stringify(next)); setViews(next); return true; } catch { message.error("Saved views are unavailable in this browser"); return false; } };
  return <Space wrap className="wk-saved-views">
    <Select aria-label="Saved list views" placeholder="Saved views" style={{ minWidth: 150 }} value={chosen} allowClear options={views.map(view => ({ value: view.name, label: view.name }))} onClear={() => setChosen(undefined)} onSelect={value => {
      const view = views.find(x => x.name === value);
      if (!view) return;
      setChosen(value); onApply({ ...view, region: context?.regions.includes(view.region || "") ? view.region : undefined });
    }} />
    <Button size="small" onClick={() => { setName(""); setSaving(true); }}>Save view</Button>
    {chosen && <Button size="small" onClick={() => { if (persist(views.filter(view => view.name !== chosen))) setChosen(undefined); }}>Remove view</Button>}
    <Modal title="Save this list view" open={saving} onCancel={() => setSaving(false)} okText="Save view" okButtonProps={{ disabled: !name.trim() }} onOk={() => {
      const next = [{ name: name.trim(), q, status, region }, ...views.filter(view => view.name !== name.trim())].slice(0, 10);
      if (persist(next)) { setChosen(name.trim()); setSaving(false); }
    }}><p>Keep this search, status and region for this account in this browser.</p><Input aria-label="View name" value={name} maxLength={40} onChange={event => setName(event.target.value)} autoFocus /></Modal>
  </Space>;
}
