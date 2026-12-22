import { useEffect, useState } from "react";
import { Check, X } from "lucide-react";
import { api } from "../../api";
import { DocLinks, StatusPill } from "../../components/VerificationCard";

const FILTERS = [
  ["submitted", "Tekshirilmoqda"],
  ["approved", "Tasdiqlangan"],
  ["rejected", "Rad etilgan"],
  ["revoked", "Bekor qilingan"],
  ["", "Hammasi"],
];

function Row({ label, value }) {
  return (
    <div className="flex justify-between gap-4 text-sm">
      <span style={{ color: "var(--muted)" }}>{label}</span>
      <b className="text-right">{value || "—"}</b>
    </div>
  );
}

function Card({ app, onChanged }) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [others, setOthers] = useState(null);

  const decide = async (decision) => {
    setBusy(true);
    setError("");
    try {
      await api(`/admin/verifications/${app.id}/decision/`, {
        method: "POST",
        body: { decision, reason, version: app.version },
      });
      onChanged();
    } catch (e) {
      setError(e.message);
      if (e.status === 409) onChanged();
    } finally {
      setBusy(false);
    }
  };
  const revoke = async () => {
    if (!reason.trim()) return setError("Bekor qilish sababini yozing");
    setBusy(true);
    try {
      await api(`/admin/verifications/${app.id}/revoke/`, { method: "POST", body: { reason } });
      onChanged();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };
  const showOthers = () =>
    api(`/admin/verifications/${app.id}/`).then((d) => setOthers(d.previous || []));

  return (
    <div className="card flex flex-col gap-3 p-5">
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-semibold">
          {app.company_name} <span style={{ color: "var(--muted)" }}>· #{app.version}</span>
        </h3>
        <StatusPill status={app.status} label={app.status_display} />
      </div>
      <Row label="Turi" value={app.kind_display} />
      <Row label="Rasmiy nom" value={app.legal_name} />
      <Row label="STIR / JSHSHIR" value={app.identifier} />
      {app.kind === "mchj" && <Row label="Vakil" value={app.representative_name} />}
      <Row label="Yuborilgan" value={new Date(app.submitted_at).toLocaleString("uz-UZ")} />
      <DocLinks docs={app.documents} />
      {app.reason && <p className="text-sm">Sabab: {app.reason}</p>}

      <button type="button" className="text-left text-xs underline" onClick={showOthers}>
        Shu firmaning oldingi arizalari
      </button>
      {others && (
        <ul className="text-xs">
          {others.length === 0 && <li>Yo&#x2019;q</li>}
          {others.map((o) => (
            <li key={o.id}>
              #{o.version} · {o.status_display}
              {o.reason ? ` · ${o.reason}` : ""}
            </li>
          ))}
        </ul>
      )}

      {(app.status === "submitted" || app.status === "approved") && (
        <>
          <input
            className="input"
            placeholder={app.status === "submitted" ? "Sabab (rad etish uchun majburiy)" : "Bekor qilish sababi"}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
          <div className="flex gap-2">
            {app.status === "submitted" ? (
              <>
                <button className="btn-primary inline-flex items-center gap-1" disabled={busy} onClick={() => decide("approve")}>
                  <Check size={15} /> Qabul qilish
                </button>
                <button className="btn-ghost inline-flex items-center gap-1" disabled={busy} onClick={() => decide("reject")}>
                  <X size={15} /> Rad etish
                </button>
              </>
            ) : (
              <button className="btn-ghost" disabled={busy} onClick={revoke}>
                Tasdiqni bekor qilish
              </button>
            )}
          </div>
        </>
      )}
      {error && <p className="text-sm text-red-600">{error}</p>}
    </div>
  );
}

export default function AdminVerifications() {
  const [status, setStatus] = useState("submitted");
  const [items, setItems] = useState(null);
  const [error, setError] = useState("");

  const load = () =>
    api(`/admin/verifications/${status ? `?status=${status}` : ""}`)
      .then(setItems)
      .catch((e) => setError(e.message));
  useEffect(() => {
    setItems(null);
    load();
  }, [status]);

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap gap-2">
        {FILTERS.map(([v, l]) => (
          <button key={v} className={status === v ? "btn-primary" : "btn-ghost"} onClick={() => setStatus(v)}>
            {l}
          </button>
        ))}
      </div>
      {error && <p className="text-sm text-red-600">{error}</p>}
      {items && items.length === 0 && <p className="text-sm">Arizalar yo&#x2019;q.</p>}
      <div className="grid gap-4 md:grid-cols-2">
        {items?.map((a) => (
          <Card key={a.id} app={a} onChanged={load} />
        ))}
      </div>
    </div>
  );
}
