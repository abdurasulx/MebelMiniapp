import { useEffect, useState } from "react";
import { BadgeCheck, FileText, ShieldAlert } from "lucide-react";
import { api, openProtectedFile } from "../api";

const STATUS_COLOR = {
  submitted: "#b7791f",
  approved: "#2f855a",
  rejected: "#c53030",
  revoked: "#c53030",
};

export function StatusPill({ status, label }) {
  return (
    <span
      className="rounded-full px-2.5 py-0.5 text-xs font-semibold"
      style={{ background: `${STATUS_COLOR[status] || "#718096"}22`, color: STATUS_COLOR[status] || "#718096" }}
    >
      {label}
    </span>
  );
}

export function DocLinks({ docs }) {
  const [err, setErr] = useState("");
  return (
    <div className="flex flex-col gap-1">
      {docs?.map((d) => (
        <button
          key={d.id}
          type="button"
          className="inline-flex items-center gap-2 text-left text-sm underline"
          onClick={() => openProtectedFile(d.download_url.replace("/api/v1", "")).catch((e) => setErr(e.message))}
        >
          <FileText size={14} /> {d.original_name}
        </button>
      ))}
      {err && <p className="text-xs text-red-600">{err}</p>}
    </div>
  );
}

/// Firma egasi: "Vida Verified" arizasi. Ariza superadminga ketadi; belgi faqat
/// u qabul qilgandan keyin chiqadi.
export default function VerificationCard({ company }) {
  const [info, setInfo] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({ kind: "ytt", legal_name: "", identifier: "", representative_name: "", consent: false });
  const [files, setFiles] = useState([]);

  const load = () =>
    api(`/companies/${company.slug}/verification/`).then(setInfo).catch((e) => setError(e.message));
  useEffect(() => {
    load();
  }, [company.slug]);

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const fd = new FormData();
      Object.entries(form).forEach(([k, v]) => fd.append(k, v));
      files.forEach((f) => fd.append("files", f));
      await api(`/companies/${company.slug}/verification/applications/`, { method: "POST", body: fd, isForm: true });
      setFiles([]);
      await load();
    } catch (e2) {
      setError(e2.message);
    } finally {
      setBusy(false);
    }
  };

  if (!info) return error ? <p className="text-sm text-red-600">{error}</p> : null;
  const latest = info.latest;

  return (
    <div className="card flex flex-col gap-4 p-6">
      <h2 className="inline-flex items-center gap-2 text-base font-semibold">
        <BadgeCheck size={17} /> Tasdiqlash (Verified)
      </h2>

      {info.is_verified ? (
        <p className="text-sm">
          <StatusPill status="approved" label="Tasdiqlangan" />{" "}
          {info.verified_at && new Date(info.verified_at).toLocaleDateString("uz-UZ")}
          {info.legacy && (
            <span className="mt-2 block" style={{ color: "var(--muted)" }}>
              Bu belgi hujjatsiz, qo&#x2019;lda berilgan. Hujjat bilan tasdiqlash uchun administrator bilan bog&#x2019;laning.
            </span>
          )}
        </p>
      ) : (
        <p className="text-sm" style={{ color: "var(--muted)" }}>
          Hujjatlaringiz tekshirilgach do&#x2019;koningiz yonida ko&#x2019;k belgi chiqadi. Belgi mahsulot sifati yoki nasiya
          kafolatini anglatmaydi, faqat Vida ro&#x2019;yxatdan o&#x2019;tganlik hujjatlarini tekshirganini bildiradi.
        </p>
      )}

      {latest && !info.is_verified && (
        <div className="rounded-xl p-4 text-sm" style={{ background: "var(--surface-2, #f6f5f1)" }}>
          <div className="flex items-center justify-between gap-2">
            <b>Ariza #{latest.version}</b>
            <StatusPill status={latest.status} label={latest.status_display} />
          </div>
          {latest.reason && (
            <p className="mt-2 inline-flex items-start gap-2">
              <ShieldAlert size={14} className="mt-0.5 shrink-0" /> Sabab: {latest.reason}
            </p>
          )}
          <div className="mt-2">
            <DocLinks docs={latest.documents} />
          </div>
        </div>
      )}

      {info.can_apply && (
        <form className="flex flex-col gap-3" onSubmit={submit}>
          <div className="flex gap-2">
            {[["ytt", "YaTT"], ["mchj", "MChJ"]].map(([v, l]) => (
              <button
                key={v}
                type="button"
                className={form.kind === v ? "btn-primary" : "btn-ghost"}
                onClick={() => setForm({ ...form, kind: v })}
              >
                {l}
              </button>
            ))}
          </div>
          <label className="flex flex-col gap-1 text-sm">
            {form.kind === "ytt" ? "Tadbirkorning F.I.Sh." : "To\u2018liq yuridik nom"}
            <input className="input" value={form.legal_name} onChange={set("legal_name")} required />
          </label>
          <label className="flex flex-col gap-1 text-sm">
            {form.kind === "ytt" ? "STIR yoki JSHSHIR" : "STIR"}
            <input className="input" value={form.identifier} onChange={set("identifier")} inputMode="numeric" required />
          </label>
          {form.kind === "mchj" && (
            <label className="flex flex-col gap-1 text-sm">
              Vakilning F.I.Sh.
              <input className="input" value={form.representative_name} onChange={set("representative_name")} required />
            </label>
          )}
          <label className="flex flex-col gap-1 text-sm">
            Guvohnoma (va kerak bo&#x2019;lsa vakolat hujjati) — PDF, JPG yoki PNG, har biri 10 MB gacha
            <input
              type="file"
              accept=".pdf,.jpg,.jpeg,.png"
              multiple
              onChange={(e) => setFiles(Array.from(e.target.files || []).slice(0, 5))}
              required
            />
          </label>
          <label className="flex items-start gap-2 text-sm">
            <input
              type="checkbox"
              checked={form.consent}
              onChange={(e) => setForm({ ...form, consent: e.target.checked })}
              required
            />
            <span>
              Ma&#x2019;lumotlarim to&#x2019;g&#x2019;ri ekanini va firma nomidan ariza berishga vakolatim borligini tasdiqlayman.
              Hujjatlarim faqat tekshiruv uchun ishlatilishiga roziman.
            </span>
          </label>
          {error && <p className="text-sm text-red-600">{error}</p>}
          <button className="btn-primary" disabled={busy}>
            {busy ? "Yuborilmoqda\u2026" : "Ariza yuborish"}
          </button>
        </form>
      )}
      {!info.can_apply && error && <p className="text-sm text-red-600">{error}</p>}

      {info.history?.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer">Oldingi arizalar ({info.history.length})</summary>
          <ul className="mt-2 flex flex-col gap-1">
            {info.history.map((h) => (
              <li key={h.id}>
                #{h.version} · {h.status_display}
                {h.reason ? ` · ${h.reason}` : ""}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
