import { useEffect, useState } from "react";
import { FlaskConical, RefreshCw, Trash2 } from "lucide-react";
import { api } from "../../api";

const nf = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });
const som = (n) => `${nf.format(n)}\u00A0so‘m`;
const STATUS = { prepared: "Click tayyorladi", paid: "To‘landi", cancelled: "Bekor qilingan" };

/// Superadmin: Click'ni to'liq sinash uchun firma nomiga kichik summali SINOV hisobi. Firma uni
/// "Market tarifi" sahifasida Click orqali to'laydi; bu yerda urinishlar va natija ko'rinadi.
export default function AdminClickTest() {
  const [companies, setCompanies] = useState([]);
  const [company, setCompany] = useState("");
  const [amount, setAmount] = useState("1000");
  const [note, setNote] = useState("");
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = () => api("/admin/market/test-invoices/").then(setData).catch((e) => setError(e.message));

  useEffect(() => {
    (async () => {
      const all = [];
      let path = "/companies/";
      for (let i = 0; path && i < 10; i += 1) {
        const d = await api(path);
        all.push(...(d.results || d));
        path = d.next || null;
      }
      setCompanies(all);
      if (all[0]) setCompany(all[0].slug);
    })().catch((e) => setError(e.message));
    load();
  }, []);

  const create = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api("/admin/market/test-invoices/", { method: "POST", body: { company, amount: Number(amount), note } });
      setNote("");
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };
  const createStand = async () => {
    setBusy(true);
    setError("");
    try {
      for (let k = 0; k < 5; k += 1) {
        await api("/admin/market/test-invoices/", { method: "POST", body: { company, amount: 1000, note: "Click stendi" } });
      }
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };
  const standIds = (data?.items || []).filter((i) => !i.paid_at && i.amount === 1000 && i.payments.length === 0).map((i) => i.id);
  const copyIds = () => navigator.clipboard?.writeText(standIds.join("\n"));
  const remove = async (id) => {
    setError("");
    try {
      await api(`/admin/market/test-invoices/?id=${id}`, { method: "DELETE" });
      await load();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-4">
      <div className="card flex flex-col gap-4 p-6">
        <h2 className="inline-flex items-center gap-2 text-base font-semibold"><FlaskConical size={17} /> Click sinov to‘lovi</h2>
        <p className="text-sm" style={{ color: "var(--muted)" }}>
          Tanlangan firma uchun kichik summali sinov hisobi yaratiladi. Firma egasi uni «Market tarifi» sahifasida
          «Click orqali to‘lash» bilan to‘laydi. Haqiqiy oy hisobi, aylanma va tarifga ta’sir qilmaydi.
        </p>
        {data?.callback_url && (
          <div className="rounded-xl p-3 text-sm" style={{ background: "var(--surface-muted)" }}>
            Click kabinetida «Сервисы» → Prepare va Complete manzili (ikkalasiga bir xil):
            <code className="mt-1 block break-all font-semibold">{data.callback_url}</code>
            <a className="mt-1 inline-block underline" href={data.callback_url} target="_blank" rel="noopener noreferrer">
              Brauzerda ochib tekshirish (ok: true chiqishi kerak)
            </a>
          </div>
        )}
        {data && !data.click_configured && (
          <div className="error">Click kalitlari serverda kiritilmagan: to‘lov havolasi ochilmaydi (503). `.env` da CLICK_* qiymatlarini kiriting.</div>
        )}
        <form className="grid gap-3 sm:grid-cols-[1fr_160px]" onSubmit={create}>
          <label className="flex flex-col gap-1 text-sm">
            Firma
            <select className="input" value={company} onChange={(e) => setCompany(e.target.value)} required>
              {companies.map((c) => (
                <option key={c.slug} value={c.slug}>{c.name}</option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-sm">
            Summa (so‘m)
            <input className="input" type="number" min="1000" max="5000000" step="1" value={amount} onChange={(e) => setAmount(e.target.value)} required />
          </label>
          <label className="flex flex-col gap-1 text-sm sm:col-span-2">
            Izoh (ixtiyoriy)
            <input className="input" value={note} maxLength={200} onChange={(e) => setNote(e.target.value)} placeholder="Click sinov to‘lovi" />
          </label>
          <div className="flex flex-wrap gap-2 sm:col-span-2">
            <button className="btn btn-brand-white" disabled={busy || !company}>{busy ? "Yaratilmoqda…" : "Sinov hisobini yaratish"}</button>
            <button type="button" className="btn-ghost" disabled={busy || !company} onClick={createStand}>
              Click stendi uchun 5 ta (1 000 so‘m)
            </button>
          </div>
        </form>
        {error && <div className="error">{error}</div>}
      </div>

      <div className="card flex flex-col gap-3 p-6">
        <div className="flex items-center justify-between">
          <h3 className="text-base font-semibold">Sinov hisoblari</h3>
          <button type="button" className="btn-ghost inline-flex items-center gap-1 !px-3 !py-1.5 text-sm" onClick={load}>
            <RefreshCw size={14} /> Yangilash
          </button>
        </div>
        {standIds.length > 0 && (
          <button type="button" className="btn-ghost self-start text-sm" onClick={copyIds}>
            To‘lanmagan 1 000 so‘mlik hisoblar ID’sini nusxalash ({standIds.length} ta, har biri yangi qatorda)
          </button>
        )}
        {data?.items?.length === 0 && <p className="text-sm" style={{ color: "var(--muted)" }}>Hali sinov hisobi yo‘q.</p>}
        {data?.items?.map((i) => (
          <div key={i.id} className="rounded-xl border p-4 text-sm" style={{ borderColor: "var(--border)" }}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <b>{i.company}</b>
              <span className="font-bold">{som(i.amount)}</span>
            </div>
            <div className="mt-1 text-xs" style={{ color: "var(--muted)" }}>
              {new Date(i.created_at).toLocaleString("uz-UZ")} · {i.note}
            </div>
            <div className="mt-1 flex flex-wrap items-center gap-2 text-xs">
              <span style={{ color: "var(--muted)" }}>Buyurtma raqami (merchant_trans_id):</span>
              <code className="break-all font-semibold">{i.id}</code>
              <button type="button" className="btn-ghost !px-2 !py-0.5 text-xs" onClick={() => navigator.clipboard?.writeText(i.id)}>
                Nusxalash
              </button>
            </div>
            <div className="mt-2">
              {i.paid_at ? (
                <span className="font-semibold" style={{ color: "#205E13" }}>To‘langan · {new Date(i.paid_at).toLocaleString("uz-UZ")}</span>
              ) : (
                <span className="font-semibold" style={{ color: "#814700" }}>To‘lanmagan · qoldiq {som(i.due_amount)}</span>
              )}
            </div>
            {i.payments.length > 0 && (
              <ul className="mt-2 flex flex-col gap-1 text-xs" style={{ color: "var(--muted)" }}>
                {i.payments.map((p, k) => (
                  <li key={k}>Click #{p.click_trans_id}: {STATUS[p.status] || p.status} · {som(p.amount)}</li>
                ))}
              </ul>
            )}
            {!i.paid_at && i.payments.length === 0 && (
              <button type="button" className="btn-danger mt-2 inline-flex items-center gap-1 !px-3 !py-1.5 text-xs" onClick={() => remove(i.id)}>
                <Trash2 size={13} /> Bekor qilish
              </button>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
