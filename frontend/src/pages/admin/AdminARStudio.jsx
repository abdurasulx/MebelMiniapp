import { useEffect, useState } from "react";
import { api } from "../../api";

const som = (n) => Math.round(Number(n) || 0).toLocaleString("uz-UZ");
const fmt = (iso) => (iso ? new Date(iso).toLocaleString("uz-UZ", { dateStyle: "short", timeStyle: "short" }) : "—");
const FEATURES = [
  ["tile", "Plitka"],
  ["wallpaper", "Oboy"],
  ["grout", "Chok sozlamalari"],
  ["pattern", "Qator / naqsh"],
  ["projects", "Loyiha saqlash"],
  ["calculator", "Material kalkulyatori"],
  ["estimate", "Smeta"],
];
const STATUS = { active: "Faol", canceled: "Bekor (muddatgacha)", revoked: "Bekor qilingan", expired: "Muddati tugagan" };

/** Superadmin: VIDA AR Studio PRO — tariflar (narx, davr, chegirma, funksiyalar) va obunalar
 *  (qo'lda bepul PRO berish / bekor qilish). VIDA ERP tarifidan MUSTAQIL. */
export default function AdminARStudio() {
  const [tab, setTab] = useState("plans");
  return (
    <div className="flex flex-col gap-4">
      <div className="flex gap-2">
        <button className={tab === "plans" ? "btn" : "btn-ghost"} onClick={() => setTab("plans")}>Tariflar</button>
        <button className={tab === "subs" ? "btn" : "btn-ghost"} onClick={() => setTab("subs")}>Obunalar</button>
        <button className={tab === "mats" ? "btn" : "btn-ghost"} onClick={() => setTab("mats")}>Materiallar</button>
      </div>
      {tab === "plans" ? <Plans /> : tab === "mats" ? <Materials /> : <Subscriptions />}
    </div>
  );
}

function Plans() {
  const [plans, setPlans] = useState([]);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(null);

  const load = () =>
    api("/admin/ar/plans/")
      .then((d) => setPlans(Array.isArray(d) ? d : d.results || []))
      .catch((e) => setError(e.message));
  useEffect(() => {
    load();
  }, []);

  const save = async (plan, patch) => {
    setError("");
    try {
      if (plan.id) await api(`/admin/ar/plans/${plan.id}/`, { method: "PATCH", body: patch });
      else await api("/admin/ar/plans/", { method: "POST", body: patch });
      setEditing(null);
      await load();
    } catch (e) {
      setError(e.message);
    }
  };

  return (
    <div className="flex flex-col gap-3">
      {error && <div className="error">{error}</div>}
      <div className="flex items-center justify-between">
        <p className="text-sm" style={{ color: "var(--muted)" }}>
          Narx, davr va chegirma shu yerda boshqariladi. Yangi tarif nofaol yaratiladi — narx qo'yib faollashtiring.
        </p>
        <button className="btn" onClick={() => setEditing({ billing_period: "month", price: 0, discount_percent: 0, features: FEATURES.map((f) => f[0]), limits: {}, is_active: false, code: "", name: "" })}>
          + Yangi tarif
        </button>
      </div>
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr><th>Nomi</th><th>Davr</th><th>Narx</th><th>Chegirma</th><th>Hozirgi narx</th><th>Obunachi</th><th>Holat</th><th /></tr>
          </thead>
          <tbody>
            {plans.map((p) => (
              <tr key={p.id}>
                <td className="font-medium">{p.name}<div className="text-xs" style={{ color: "var(--muted)" }}>{p.code}</div></td>
                <td>{p.billing_period === "year" ? "Yillik" : "Oylik"}</td>
                <td>{som(p.price)} {p.currency}</td>
                <td>{p.discount_percent ? `${p.discount_percent}%${p.discount_ends_at ? ` (${fmt(p.discount_ends_at)} gacha)` : ""}` : "—"}</td>
                <td><b>{som(p.effective_price)}</b></td>
                <td>{p.subscribers}</td>
                <td><span className={p.is_active ? "badge" : "badge badge-off"}>{p.is_active ? "Faol" : "Nofaol"}</span></td>
                <td className="text-right"><button className="btn-ghost !px-3 !py-1 text-xs" onClick={() => setEditing(p)}>Tahrirlash</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {editing && <PlanForm plan={editing} onClose={() => setEditing(null)} onSave={save} />}
    </div>
  );
}

function PlanForm({ plan, onClose, onSave }) {
  const [f, setF] = useState({ ...plan, limits_text: JSON.stringify(plan.limits || {}) });
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  const toggleFeature = (k) =>
    setF({ ...f, features: f.features.includes(k) ? f.features.filter((x) => x !== k) : [...f.features, k] });
  const [err, setErr] = useState("");

  const submit = (e) => {
    e.preventDefault();
    let limits;
    try {
      limits = JSON.parse(f.limits_text || "{}");
    } catch {
      setErr("Limitlar JSON bo'lishi kerak, masalan {\"projects\": 50}");
      return;
    }
    onSave(plan, {
      ...(plan.id ? {} : { code: f.code }),
      name: f.name,
      description: f.description || "",
      billing_period: f.billing_period,
      price: Number(String(f.price).replace(/\D/g, "")) || 0,
      discount_percent: Number(f.discount_percent) || 0,
      discount_ends_at: f.discount_ends_at ? new Date(f.discount_ends_at).toISOString() : null,
      features: f.features,
      limits,
      apple_product_id: f.apple_product_id || "",
      google_product_id: f.google_product_id || "",
      is_active: !!f.is_active,
      sort_order: Number(f.sort_order) || 0,
    });
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={onClose}>
      <form className="card flex max-h-[92vh] w-full max-w-lg flex-col gap-3 overflow-y-auto p-6" onClick={(e) => e.stopPropagation()} onSubmit={submit}>
        <h3 className="font-semibold">{plan.id ? "Tarifni tahrirlash" : "Yangi tarif"}</h3>
        {!plan.id && (
          <label className="flex flex-col gap-1 text-xs">Kod (lotin, masalan pro-month)
            <input className="input" value={f.code} onChange={set("code")} required pattern="[-a-zA-Z0-9_]+" />
          </label>
        )}
        <label className="flex flex-col gap-1 text-xs">Nomi<input className="input" value={f.name} onChange={set("name")} required /></label>
        <label className="flex flex-col gap-1 text-xs">Tavsif<textarea className="input" rows={2} value={f.description || ""} onChange={set("description")} /></label>
        <div className="grid grid-cols-2 gap-3">
          <label className="flex flex-col gap-1 text-xs">Davr
            <select className="input" value={f.billing_period} onChange={set("billing_period")}>
              <option value="month">Oylik (30 kun)</option>
              <option value="year">Yillik (365 kun)</option>
            </select>
          </label>
          <label className="flex flex-col gap-1 text-xs">Narx (so'm)<input className="input" inputMode="numeric" value={f.price} onChange={set("price")} /></label>
          <label className="flex flex-col gap-1 text-xs">Chegirma (%, 0–90)<input className="input" type="number" min="0" max="90" value={f.discount_percent} onChange={set("discount_percent")} /></label>
          <label className="flex flex-col gap-1 text-xs">Chegirma tugashi
            <input className="input" type="datetime-local" value={f.discount_ends_at ? String(f.discount_ends_at).slice(0, 16) : ""} onChange={set("discount_ends_at")} />
          </label>
        </div>
        <div className="text-xs">Funksiyalar</div>
        <div className="flex flex-wrap gap-2">
          {FEATURES.map(([k, label]) => (
            <label key={k} className="flex items-center gap-1 text-sm"><input type="checkbox" checked={f.features.includes(k)} onChange={() => toggleFeature(k)} /> {label}</label>
          ))}
        </div>
        <label className="flex flex-col gap-1 text-xs">Limitlar (JSON)<input className="input" value={f.limits_text} onChange={set("limits_text")} /></label>
        <div className="grid grid-cols-2 gap-3">
          <label className="flex flex-col gap-1 text-xs">Apple product ID<input className="input" value={f.apple_product_id || ""} onChange={set("apple_product_id")} /></label>
          <label className="flex flex-col gap-1 text-xs">Google product ID<input className="input" value={f.google_product_id || ""} onChange={set("google_product_id")} /></label>
        </div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!f.is_active} onChange={set("is_active")} /> Faol (foydalanuvchilarga ko'rinadi)</label>
        {err && <div className="error">{err}</div>}
        <div className="flex justify-end gap-2">
          <button type="button" className="btn-ghost" onClick={onClose}>Bekor qilish</button>
          <button className="btn">Saqlash</button>
        </div>
      </form>
    </div>
  );
}

function Subscriptions() {
  const [rows, setRows] = useState([]);
  const [stats, setStats] = useState(null);
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("current");
  const [error, setError] = useState("");
  const [grant, setGrant] = useState(false);

  const load = () => {
    const params = new URLSearchParams({ status });
    if (q.trim()) params.set("q", q.trim());
    api(`/admin/ar/subscriptions/?${params}`).then((d) => setRows(d.results || d)).catch((e) => setError(e.message));
    api("/admin/ar/subscriptions/stats/").then(setStats).catch(() => {});
  };
  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [status]);

  const cancel = async (s, immediately) => {
    if (!confirm(immediately ? "PRO huquqi darhol bekor qilinsinmi?" : "Avto-yangilanish to'xtatilsinmi (muddat oxirigacha ishlaydi)?")) return;
    try {
      await api(`/admin/ar/subscriptions/${s.id}/cancel/`, { method: "POST", body: { immediately } });
      load();
    } catch (e) {
      setError(e.message);
    }
  };

  return (
    <div className="flex flex-col gap-3">
      {error && <div className="error">{error}</div>}
      {stats && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {[["Faol PRO", stats.active], ["Bepul", stats.free], ["Pullik", stats.paid], ["7 kunda tugaydi", stats.expiring_7d], ["Loyihalar", stats.projects], ["Sessiya (24 soat)", stats.sessions_24h], ["AI GPU (daq, 24 soat)", Math.round((stats.ai_gpu_ms_24h || 0) / 60000)]].map(([a, b]) => (
            <div key={a} className="card p-4"><div className="text-xs" style={{ color: "var(--muted)" }}>{a}</div><div className="text-2xl font-bold">{b}</div></div>
          ))}
        </div>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); load(); }}>
          <input className="input" placeholder="Email / telefon / ism" value={q} onChange={(e) => setQ(e.target.value)} />
          <button className="btn-ghost">Qidirish</button>
        </form>
        <select className="input !w-auto" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="current">Hozir faol</option>
          <option value="">Hammasi</option>
          <option value="expired">Muddati tugagan</option>
          <option value="revoked">Bekor qilingan</option>
        </select>
        <button className="btn ml-auto" onClick={() => setGrant(true)}>+ PRO berish</button>
      </div>
      <div className="table-wrap">
        <table className="table">
          <thead><tr><th>Foydalanuvchi</th><th>Tarif</th><th>Manba</th><th>Holat</th><th>Boshlanish</th><th>Tugash</th><th /></tr></thead>
          <tbody>
            {rows.map((s) => (
              <tr key={s.id}>
                <td className="font-medium">{s.user_name || s.user_email}<div className="text-xs" style={{ color: "var(--muted)" }}>{s.user_email} {s.user_phone}</div></td>
                <td>{s.plan_name || (s.is_free ? "Bepul davr" : "—")}</td>
                <td>{s.is_free ? "Bepul" : s.provider}{s.note && <div className="text-xs" style={{ color: "var(--muted)" }}>{s.note}</div>}</td>
                <td><span className={s.is_current ? "badge" : "badge badge-off"}>{STATUS[s.status] || s.status}</span></td>
                <td>{fmt(s.starts_at)}</td>
                <td>{fmt(s.expires_at)}</td>
                <td className="text-right whitespace-nowrap">
                  {s.is_current && (
                    <>
                      {s.status === "active" && <button className="btn-ghost !px-3 !py-1 text-xs" onClick={() => cancel(s, false)}>Muddatgacha</button>}{" "}
                      <button className="btn-ghost !px-3 !py-1 text-xs" style={{ color: "#c0392b" }} onClick={() => cancel(s, true)}>Bekor qilish</button>
                    </>
                  )}
                </td>
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan={7} className="text-center" style={{ color: "var(--muted)" }}>Obuna topilmadi</td></tr>}
          </tbody>
        </table>
      </div>
      {grant && <GrantModal onClose={() => setGrant(false)} onDone={() => { setGrant(false); load(); }} />}
    </div>
  );
}

function GrantModal({ onClose, onDone }) {
  const [plans, setPlans] = useState([]);
  const [user, setUser] = useState("");
  const [mode, setMode] = useState("days");
  const [days, setDays] = useState(30);
  const [plan, setPlan] = useState("");
  const [note, setNote] = useState("");
  const [free, setFree] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api("/admin/ar/plans/").then((d) => setPlans(Array.isArray(d) ? d : d.results || []));
  }, []);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api("/admin/ar/subscriptions/grant/", {
        method: "POST",
        body: { user: user.trim(), free, note, ...(mode === "days" ? { days: Number(days) } : { plan }) },
      });
      onDone();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={onClose}>
      <form className="card flex w-full max-w-md flex-col gap-3 p-6" onClick={(e) => e.stopPropagation()} onSubmit={submit}>
        <h3 className="font-semibold">PRO obuna berish</h3>
        <label className="flex flex-col gap-1 text-xs">Foydalanuvchi (email, telefon yoki ID)
          <input className="input" value={user} onChange={(e) => setUser(e.target.value)} required />
        </label>
        <div className="flex gap-2">
          <button type="button" className={mode === "days" ? "btn flex-1" : "btn-ghost flex-1"} onClick={() => setMode("days")}>Kunlar soni</button>
          <button type="button" className={mode === "plan" ? "btn flex-1" : "btn-ghost flex-1"} onClick={() => setMode("plan")}>Tarif davri</button>
        </div>
        {mode === "days" ? (
          <label className="flex flex-col gap-1 text-xs">Necha kun (1–3650)
            <input className="input" type="number" min="1" max="3650" value={days} onChange={(e) => setDays(e.target.value)} />
          </label>
        ) : (
          <label className="flex flex-col gap-1 text-xs">Tarif
            <select className="input" value={plan} onChange={(e) => setPlan(e.target.value)} required>
              <option value="">— tanlang —</option>
              {plans.map((p) => <option key={p.id} value={p.code}>{p.name}</option>)}
            </select>
          </label>
        )}
        <label className="flex flex-col gap-1 text-xs">Izoh<input className="input" value={note} onChange={(e) => setNote(e.target.value)} placeholder="masalan: sinov uchun" /></label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={free} onChange={(e) => setFree(e.target.checked)} /> Bepul (vaqtincha)</label>
        <p className="text-xs" style={{ color: "var(--muted)" }}>Foydalanuvchida faol obuna bo'lsa, yangi muddat uning ustiga qo'shiladi.</p>
        {error && <div className="error">{error}</div>}
        <div className="flex justify-end gap-2">
          <button type="button" className="btn-ghost" onClick={onClose}>Bekor qilish</button>
          <button className="btn" disabled={busy || !user.trim()}>{busy ? "…" : "Berish"}</button>
        </div>
      </form>
    </div>
  );
}


/** Material katalogi (plitka/oboy). `source=test` — sinov; VIDA Market mahsulotiga bog'lash: `product` maydoniga mahsulot ID'si. */
function Materials() {
  const [rows, setRows] = useState([]);
  const [kind, setKind] = useState("");
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(null);

  const load = () =>
    api(`/admin/ar/materials/${kind ? `?kind=${kind}` : ""}`).then((d) => setRows(d.results || d)).catch((e) => setError(e.message));
  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kind]);

  const save = async (m) => {
    setError("");
    const body = {
      kind: m.kind, name: m.name, brand: m.brand || "", source: m.source || "catalog",
      width_mm: Number(m.width_mm) || 0, height_mm: Number(m.height_mm) || 0,
      roll_length_mm: Number(m.roll_length_mm) || 0, pattern_repeat_mm: Number(m.pattern_repeat_mm) || 0,
      match_type: m.match_type || "", grout_default_mm: Number(m.grout_default_mm) || 2,
      pack_qty: Number(m.pack_qty) || 1, price_unit: Number(m.price_unit) || 0,
      finish: m.finish || "", is_active: m.is_active !== false, product: m.product || null,
    };
    try {
      if (m.id) await api(`/admin/ar/materials/${m.id}/`, { method: "PATCH", body });
      else await api("/admin/ar/materials/", { method: "POST", body });
      setEditing(null);
      load();
    } catch (e) {
      setError(e.message);
    }
  };
  const remove = async (m) => {
    if (!confirm(`"${m.name}" o'chirilsinmi?`)) return;
    await api(`/admin/ar/materials/${m.id}/`, { method: "DELETE" }).catch((e) => setError(e.message));
    load();
  };
  const F = (label, key, type = "text") => (
    <label className="flex flex-col gap-1 text-sm">
      {label}
      <input className="input" type={type} value={editing[key] ?? ""} onChange={(e) => setEditing({ ...editing, [key]: e.target.value })} />
    </label>
  );

  return (
    <div className="flex flex-col gap-3">
      {error && <div className="error">{error}</div>}
      <div className="flex items-center gap-2">
        <select className="input !w-auto" value={kind} onChange={(e) => setKind(e.target.value)}>
          <option value="">Hammasi</option>
          <option value="tile">Plitka</option>
          <option value="wallpaper">Oboy</option>
        </select>
        <button className="btn ml-auto" onClick={() => setEditing({ kind: "tile", source: "market", is_active: true })}>+ Material</button>
      </div>
      <div className="table-wrap">
        <table className="table">
          <thead><tr><th>Nom</th><th>Tur</th><th>Manba</th><th>O'lcham (mm)</th><th>Narx (so'm)</th><th>Mahsulot</th><th></th></tr></thead>
          <tbody>
            {rows.map((m) => (
              <tr key={m.id}>
                <td>{m.name}</td>
                <td>{m.kind === "tile" ? "Plitka" : "Oboy"}</td>
                <td>{m.source}</td>
                <td>{m.kind === "tile" ? `${m.width_mm}×${m.height_mm}` : `${m.width_mm}×${m.roll_length_mm}`}</td>
                <td>{som(m.price_unit)}</td>
                <td>{m.product ? String(m.product).slice(0, 8) : "—"}</td>
                <td className="flex gap-1">
                  <button className="btn-ghost" onClick={() => setEditing(m)}>Tahrirlash</button>
                  <button className="btn-ghost" onClick={() => remove(m)}>O'chirish</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {editing && (
        <div className="modal-backdrop" onClick={() => setEditing(null)}>
          <div className="card flex w-full max-w-lg flex-col gap-3 p-5" onClick={(e) => e.stopPropagation()}>
            <h3 className="font-semibold">{editing.id ? "Materialni tahrirlash" : "Yangi material"}</h3>
            <label className="flex flex-col gap-1 text-sm">Tur
              <select className="input" value={editing.kind} onChange={(e) => setEditing({ ...editing, kind: e.target.value })}>
                <option value="tile">Plitka</option><option value="wallpaper">Oboy</option>
              </select>
            </label>
            {F("Nomi", "name")}
            {F("Brend", "brand")}
            <div className="grid grid-cols-2 gap-3">
              {F(editing.kind === "tile" ? "Eni (mm)" : "Rulon eni (mm)", "width_mm", "number")}
              {editing.kind === "tile" ? F("Bo'yi (mm)", "height_mm", "number") : F("Rulon uzunligi (mm)", "roll_length_mm", "number")}
              {editing.kind === "tile" ? F("Chok (mm)", "grout_default_mm", "number") : F("Naqsh qadami (mm)", "pattern_repeat_mm", "number")}
              {F(editing.kind === "tile" ? "Qadoqda (dona)" : "Rulon (dona)", "pack_qty", "number")}
              {F(editing.kind === "tile" ? "Narx (1 dona, so'm)" : "Narx (1 rulon, so'm)", "price_unit", "number")}
            </div>
            {F("VIDA Market mahsulot ID (savatga qo'shish uchun)", "product")}
            <div className="flex justify-end gap-2">
              <button className="btn-ghost" onClick={() => setEditing(null)}>Bekor</button>
              <button className="btn" onClick={() => save(editing)}>Saqlash</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
