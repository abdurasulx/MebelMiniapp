import { useCallback, useEffect, useState } from "react";
import { api } from "../../api";

const EMPTY = { endpoint: "", bucket: "", access_key: "", secret_key: "", public_url: "" };
const FIELDS = [
  ["endpoint", "Manzil (endpoint yoki R2 account ID)", "https://<account_id>.r2.cloudflarestorage.com", "text"],
  ["bucket", "Bucket nomi", "vida-media", "text"],
  ["access_key", "Access Key ID", "", "text"],
  ["secret_key", "Secret Access Key", "", "password"],
  ["public_url", "Ochiq manzil (ixtiyoriy)", "https://cdn.vidamarket.uz", "text"],
];
const RUNNING = ["pending", "running"];

const size = (bytes) =>
  bytes > 1e9 ? `${(bytes / 1e9).toFixed(1)} GB` : `${Math.max(0, bytes / 1e6).toFixed(1)} MB`;

export default function AdminStorage() {
  const [state, setState] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState("");
  const [warnings, setWarnings] = useState([]);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => api("/admin/storage/").then(setState).catch((e) => setError(e.message)), []);
  useEffect(() => {
    load();
  }, [load]);

  const job = state?.migration;
  const running = RUNNING.includes(job?.status);
  useEffect(() => {
    if (!running) return undefined;
    const timer = setInterval(load, 3000);
    return () => clearInterval(timer);
  }, [running, load]);

  const submit = async (e) => {
    e.preventDefault();
    if (!confirm(`Barcha rasm va 3D fayllar "${form.bucket}" bucket'iga ko‘chirilsinmi?`)) return;
    setError("");
    setWarnings([]);
    setBusy(true);
    try {
      const result = await api("/admin/storage/", { method: "POST", body: form });
      setState(result);
      setWarnings(result.warnings || []);
      setForm(EMPTY);
    } catch (err) {
      const body = err.body;
      setError(
        body && !body.detail && typeof body === "object"
          ? Object.values(body).flat().join(" ")
          : err.message,
      );
    } finally {
      setBusy(false);
    }
  };

  const percent = job?.total ? Math.round((job.done / job.total) * 100) : 0;

  return (
    <div className="flex max-w-2xl flex-col gap-4">
      <div className="card p-5">
        <h2 className="text-base font-semibold">Fayllar hozir qayerda</h2>
        <p className="mt-1 text-sm">
          {!state ? "…" : state.active
            ? `Bulutda: ${state.active.bucket} — ${state.active.endpoint} (kalit ${state.active.access_key})`
            : "Server diskida"}
        </p>
      </div>

      {job && (
        <div className="card flex flex-col gap-2 p-5 text-sm">
          <div className="font-semibold">
            Oxirgi ko‘chirish → {job.bucket}: {job.status_display}
          </div>
          <div style={{ height: 8, borderRadius: 999, background: "var(--border)" }}>
            <div style={{ height: 8, borderRadius: 999, width: `${job.status === "done" ? 100 : percent}%`, background: "var(--primary)" }} />
          </div>
          <div style={{ color: "var(--muted)" }}>
            {job.done} / {job.total} ta fayl · {size(job.bytes)} nusxalandi
            {job.failed > 0 && ` · ${job.failed} ta xato`}
          </div>
          {job.error && <pre className="error whitespace-pre-wrap text-xs">{job.error}</pre>}
          {job.status === "failed" && (
            <p style={{ color: "var(--muted)" }}>
              Sayt eski joyda qoldi. Shu ma’lumotlarni qayta kiritsangiz, ko‘chgan fayllar o‘tkazib yuboriladi.
            </p>
          )}
        </div>
      )}

      <form onSubmit={submit} className="card flex flex-col gap-3 p-5">
        <h2 className="text-base font-semibold">Yangi omborga ko‘chirish (Cloudflare R2)</h2>
        <p className="text-sm" style={{ color: "var(--muted)" }}>
          Hamma fayl nusxalanadi, faqat shundan keyin sayt yangi joyga o‘tadi. Eski joydagi fayllar o‘chirilmaydi.
        </p>
        {FIELDS.map(([key, title, placeholder, type]) => (
          <label key={key} className="label">
            {title}
            <input
              className="input mt-1"
              type={type}
              autoComplete="off"
              placeholder={placeholder}
              required={key !== "public_url"}
              value={form[key]}
              onChange={(e) => setForm({ ...form, [key]: e.target.value })}
            />
          </label>
        ))}
        {error && <div className="error">{error}</div>}
        {warnings.map((w) => <div key={w} className="error">{w}</div>)}
        <button className="btn btn-brand self-start" disabled={busy || running}>
          {busy ? "Tekshirilmoqda…" : running ? "Ko‘chirilmoqda…" : "Tekshirib, ko‘chirish"}
        </button>
      </form>
    </div>
  );
}
