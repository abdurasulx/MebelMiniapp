import { useEffect, useState } from "react";
import { Receipt } from "lucide-react";
import { api } from "../../api";

const som = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });
const fmt = (n) => `${som.format(n || 0)} so‘m`;
const MONTHS = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"];
const monthName = (iso) => {
  const d = new Date(iso);
  return `${d.getFullYear()}-yil ${MONTHS[d.getMonth()]}`;
};
const STATUS_NOTE = {
  trial: "Bepul sinov davri: savdo hisobotda ko‘rinadi, lekin to‘lanmaydi.",
  zero: "Bu oy e’lon ham, savdo ham bo‘lmagan: to‘lov 0 so‘m.",
  needs_tariff: "Aylanma 1 mlrd so‘mdan yuqori: tarif alohida kelishiladi. Do‘kon bloklanmaydi.",
};

function Row({ label, value, strong }) {
  return (
    <div className="flex items-center justify-between gap-4 py-2 text-sm" style={{ borderBottom: "1px solid var(--border)" }}>
      <span style={{ color: "var(--muted)" }}>{label}</span>
      <span className={strong ? "text-base font-bold" : "font-semibold"}>{value}</span>
    </div>
  );
}

/// Firma kabineti: Market → Tarif va to‘lovlar. Hamma summa serverda hisoblanadi.
export default function FirmaBilling() {
  const [cur, setCur] = useState(null);
  const [invoices, setInvoices] = useState([]);
  const [open, setOpen] = useState(null);
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([api("/market/billing/current/"), api("/market/billing/invoices/")])
      .then(([c, i]) => {
        setCur(c);
        setInvoices(i);
      })
      .catch((e) => setError(e.message));
  }, []);

  const [payBusy, setPayBusy] = useState("");
  const pay = async (id) => {
    setPayBusy(id);
    setError("");
    try {
      const r = await api(`/market/billing/invoices/${id}/payments/`, { method: "POST", body: {} });
      window.open(r.payment_url, "_blank", "noopener");
    } catch (e) {
      setError(e.message);
    } finally {
      setPayBusy("");
    }
  };

  const showDetail = async (id) => {
    if (open === id) return setOpen(null);
    setOpen(id);
    setDetail(null);
    try {
      setDetail(await api(`/market/billing/invoices/${id}/`));
    } catch (e) {
      setError(e.message);
    }
  };

  if (error && !cur) return <div className="error">{error}</div>;
  if (!cur) return <p style={{ color: "var(--muted)" }}>Yuklanmoqda…</p>;

  return (
    <div className="mx-auto flex w-full max-w-2xl flex-col gap-4">
      <div className="card flex flex-col gap-1 p-6">
        <h2 className="inline-flex items-center gap-2 text-base font-semibold">
          <Receipt size={17} /> Market tarifi · {monthName(cur.period)}
        </h2>
        <p className="mb-2 text-sm" style={{ color: "var(--muted)" }}>
          Vida Marketda joylashtirganingiz uchun oylik to‘lov shu oy yakunlangan sof sotuvga qarab pog‘onadan aniqlanadi (kamida 50 000 so‘m). ERP obunasi (xodimlar va 3D mahsulotlar) alohida, Sozlamalarda. Hisob
          hozircha sinov rejimida: pul yechilmaydi va e’lonlar yashirilmaydi.
        </p>
        {STATUS_NOTE[cur.status] && <p className="mb-2 rounded-xl p-3 text-sm" style={{ background: "#F4F5F2" }}>{STATUS_NOTE[cur.status]}</p>}
        <Row label="Shu oydagi sof sotuv" value={fmt(cur.turnover)} />
        <Row label="Oy hozir tugasa jami to‘lov" value={fmt(cur.total)} strong />
        <Row label="Shundan minimal to‘lov" value={fmt(cur.min_part)} />
        {cur.next && (
          <>
            <Row label="Keyingi chegaragacha" value={fmt(cur.next.until)} />
            <Row label={`${som.format(cur.next.over_limit)} so‘mdan oshganda`} value={fmt(cur.next.total_if_over)} />
            <Row label="To‘lovdagi farq" value={`+${fmt(cur.next.difference)}`} />
          </>
        )}
        {cur.balance > 0 && <Row label="Balansingizda (qaytarishlardan)" value={fmt(cur.balance)} />}
      </div>

      <div className="card flex flex-col gap-2 p-6">
        <h3 className="text-base font-semibold">Oylik hisoblar</h3>
        {error && <p className="text-sm text-red-600">{error}</p>}
        {invoices.length === 0 && <p className="text-sm" style={{ color: "var(--muted)" }}>Hali yopilgan oy yo‘q.</p>}
        {invoices.map((inv) => (
          <div key={inv.id}>
            <button type="button" className="flex w-full items-center justify-between gap-3 py-2 text-left text-sm" onClick={() => showDetail(inv.id)}>
              <span>
                <b>{monthName(inv.period)}</b> · {inv.status_display}
              </span>
              <b>{fmt(inv.total)}</b>
            </button>
            {inv.status === "due" && (
              <div className="mb-1 flex items-center justify-between gap-3 text-sm">
                {inv.due_amount > 0 ? (
                  <>
                    <span style={{ color: "var(--muted)" }}>
                      To‘lanadigan qoldiq: <b>{fmt(inv.due_amount)}</b>{inv.due_date ? ` · muddat ${inv.due_date}` : ""}
                    </span>
                    <button type="button" className="btn btn-brand" disabled={payBusy === inv.id} onClick={() => pay(inv.id)}>
                      {payBusy === inv.id ? "Ochilmoqda…" : "Click orqali to‘lash"}
                    </button>
                  </>
                ) : (
                  <span style={{ color: "#2f855a" }}>To‘langan{inv.paid_at ? ` · ${new Date(inv.paid_at).toLocaleDateString("uz-UZ")}` : ""}</span>
                )}
              </div>
            )}
            {open === inv.id && (
              <div className="mb-2 rounded-xl p-3 text-sm" style={{ background: "#F4F5F2" }}>
                {!detail ? (
                  "Yuklanmoqda…"
                ) : (
                  <>
                    <p>Sof sotuv: {fmt(detail.turnover)} · minimal: {fmt(detail.min_part)} · qo‘shimcha: {fmt(detail.extra_part)}</p>
                    {detail.is_partial && <p>Qisman oy: {detail.active_days} / {detail.days_in_month} faol kun.</p>}
                    {detail.due_date && <p>To‘lov muddati: {detail.due_date}</p>}
                    {detail.lines?.length > 0 && (
                      <ul className="mt-2 flex flex-col gap-1">
                        {detail.lines.map((l) => (
                          <li key={l.order} className="flex justify-between gap-3">
                            <span>{l.date} · #{l.order.slice(0, 8)}{l.sale_type === "vida_resale" ? " · nasiya" : ""}</span>
                            <span>{fmt(l.amount)}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                    {detail.credits?.map((c, i) => (
                      <p key={i} className="mt-1">Qaytarish tuzatishi: −{fmt(c.amount)} ({c.reason})</p>
                    ))}
                  </>
                )}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
