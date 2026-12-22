import { useEffect, useMemo, useRef, useState } from "react";
import { Calculator, CalendarDays, Receipt, X, AlertTriangle, CheckCircle2 } from "lucide-react";
import { api } from "../../api";

const nf = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });
// "so'm" birligi yolg'iz keyingi qatorga tushmasin: oddiy bo'shliq o'rniga NBSP.
const fmt = (n) => (n === null || n === undefined ? "—" : `${nf.format(n)}\u00A0so‘m`);
const MONTHS = ["Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun", "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr"];
const monthLabel = (ym) => {
  const [y, m] = ym.split("-").map(Number);
  return `${MONTHS[m - 1]} ${y}`;
};
const C = { page: "#F5F8F6", ink: "#10291F", muted: "#506359", line: "#DFE7E2", g1: "#073B29", g2: "#0D4B33" };
const num = { fontVariantNumeric: "tabular-nums" };

const STATUS = {
  trial: { text: "Bepul sinov davri", bg: "#FFF0D1", fg: "#814700" },
  zero: { text: "Bu oy Marketda faoliyat bo‘lmagan", bg: "#EEF2EF", fg: C.muted },
  needs_tariff: { text: "Tarifni aniqlash kerak", bg: "#FDECEC", fg: "#9B1C1C" },
  due: { text: "To‘lov kutilmoqda", bg: "#FFF0D1", fg: "#814700" },
};

function Skeleton() {
  return (
    <div className="grid gap-5" style={{ gridTemplateColumns: "repeat(auto-fit,minmax(280px,1fr))" }} aria-busy="true">
      {[0, 1].map((i) => (
        <div key={i} className="h-56 animate-pulse rounded-2xl" style={{ background: "#E5ECE8" }} />
      ))}
    </div>
  );
}

function Drawer({ title, onClose, children }) {
  const ref = useRef(null);
  useEffect(() => {
    const prev = document.activeElement;
    ref.current?.focus();
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      prev?.focus?.();
    };
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/40" onClick={onClose}>
      <aside
        ref={ref}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="h-full w-full overflow-auto bg-white p-6 outline-none sm:max-w-md"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-4 flex items-center justify-between">
          <h3 className="text-xl font-bold" style={{ color: C.ink }}>{title}</h3>
          <button type="button" aria-label="Yopish" onClick={onClose} className="p-2"><X size={20} /></button>
        </div>
        {children}
      </aside>
    </div>
  );
}

function TariffTable({ tiers, minFee, currentMax }) {
  let prev = 0;
  return (
    <table className="w-full text-sm" style={num}>
      <thead>
        <tr style={{ color: C.muted }}>
          <th className="py-2 text-left font-medium">Oylik sof sotuv</th>
          <th className="py-2 text-right font-medium">Jami to‘lov</th>
        </tr>
      </thead>
      <tbody>
        {tiers.map((t) => {
          const from = prev === 0 ? 0 : prev + 1;
          prev = t.upper_limit;
          const current = currentMax === t.upper_limit;
          return (
            <tr key={t.upper_limit} style={{ background: current ? "#EDF8DF" : undefined, borderTop: `1px solid ${C.line}` }}>
              <td className="py-2 pr-2">
                {nf.format(from)} – {nf.format(t.upper_limit)}
                {current && <b className="ml-2 text-xs" style={{ color: "#205E13" }}>Joriy</b>}
              </td>
              <td className="py-2 text-right font-semibold">{fmt(t.total_fee)}</td>
            </tr>
          );
        })}
      </tbody>
      <tfoot>
        <tr><td colSpan={2} className="pt-3 text-xs" style={{ color: C.muted }}>
          {fmt(minFee)} minimal to‘lov jami summaga kiritilgan. 1 mlrd so‘mdan yuqori aylanma uchun tarif alohida aniqlanadi.
        </td></tr>
      </tfoot>
    </table>
  );
}

function FeeCalculator({ tiers, currentNet, note }) {
  const [raw, setRaw] = useState("");
  const digits = raw.replace(/\s/g, "");
  let result = null;
  let err = "";
  if (digits !== "") {
    if (!/^\d+$/.test(digits)) err = "Butun musbat summa yoki 0 kiriting";
    else {
      const v = Number(digits);
      const tier = tiers.find((t) => v <= t.upper_limit);
      result = tier ? { fee: tier.total_fee } : { manual: true };
    }
  }
  const onChange = (e) => {
    const only = e.target.value.replace(/[^\d\s-.,]/g, "");
    const d = only.replace(/\s/g, "");
    setRaw(/^\d+$/.test(d) ? nf.format(Number(d)) : only);
  };
  return (
    <section className="rounded-2xl p-6" style={{ background: "#fff", border: `1px solid ${C.line}` }} aria-labelledby="calc-h">
      <h2 id="calc-h" className="mb-4 inline-flex items-center gap-2 text-lg font-bold" style={{ color: C.ink }}>
        <Calculator size={20} /> Tarif kalkulyatori
      </h2>
      <div className="grid items-end gap-4" style={{ gridTemplateColumns: "repeat(auto-fit,minmax(220px,1fr))" }}>
        <div>
          <label htmlFor="calc-in" className="mb-1 block text-sm font-medium" style={{ color: C.muted }}>Oylik sotuv</label>
          <div className="flex gap-2">
            <input
              id="calc-in"
              inputMode="numeric"
              placeholder="Masalan, 2 000 000"
              value={raw}
              onChange={onChange}
              aria-invalid={!!err}
              className="w-full rounded-xl border px-3 py-3 text-lg"
              style={{ ...num, borderColor: err ? "#9B1C1C" : C.line }}
            />
            <button type="button" className="shrink-0 rounded-xl border px-3 text-sm font-semibold" style={{ borderColor: C.line }} onClick={() => setRaw(nf.format(currentNet || 0))}>
              Joriy sotuvni qo‘yish
            </button>
          </div>
          <p className="mt-1 text-xs" style={{ color: err ? "#9B1C1C" : C.muted }}>{err || "Taxminiy hisob. Joriy hisobingiz o‘zgarmaydi."}</p>
        </div>
        <div className="rounded-xl p-4" style={{ background: result && !result.manual ? "#EDF8DF" : "#F1F4F2" }} aria-live="polite">
          <div className="text-xs" style={{ color: C.muted }}>Oylik to‘lov</div>
          <div className="text-3xl font-bold" style={{ ...num, color: result && !result.manual ? "#205E13" : C.ink }}>
            {result ? (result.manual ? "Tarifni aniqlash kerak" : fmt(result.fee)) : "—"}
          </div>
        </div>
      </div>
      {note && <p className="mt-3 text-xs" style={{ color: C.muted }}>{note}</p>}
    </section>
  );
}

export default function FirmaBilling() {
  const nowYm = useMemo(() => {
    const d = new Date(new Date().toLocaleString("en-US", { timeZone: "Asia/Tashkent" }));
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
  }, []);
  const [period, setPeriod] = useState(nowYm);
  const [sum, setSum] = useState(null);
  const [error, setError] = useState("");
  const [invoices, setInvoices] = useState(null);
  const [drawer, setDrawer] = useState(null); // "tiers" | "help"
  const [open, setOpen] = useState(null);
  const [detail, setDetail] = useState(null);
  const [payBusy, setPayBusy] = useState("");
  const reqId = useRef(0);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const id = ++reqId.current; // tez almashtirilsa eski javob yangisini bosmasin
    setSum(null);
    setError("");
    api(`/market/billing/current/?period=${period}`)
      .then((d) => id === reqId.current && setSum(d))
      .catch((e) => id === reqId.current && setError(e.message));
  }, [period, tick]);

  useEffect(() => {
    api("/market/billing/invoices/").then(setInvoices).catch(() => setInvoices([]));
  }, []);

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
  const pay = async (id) => {
    if (payBusy) return; // takroriy bosish bloklanadi
    setPayBusy(id);
    try {
      const r = await api(`/market/billing/invoices/${id}/payments/`, { method: "POST", body: {} });
      window.open(r.payment_url, "_blank", "noopener");
    } catch (e) {
      setError(e.message);
    } finally {
      setPayBusy("");
    }
  };

  const simulation = sum?.mode === "simulation";
  const closed = sum?.period_status === "closed";
  const st = sum && STATUS[sum.status];
  const progress = sum && sum.current_tier_max_uzs ? Math.min(100, Math.max(0, (sum.net_sales_uzs / sum.current_tier_max_uzs) * 100)) : 0;

  return (
    <div className="mx-auto flex w-full flex-col gap-5" style={{ maxWidth: 1440, background: C.page }}>
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="flex flex-wrap items-center gap-3 text-3xl font-bold" style={{ color: C.ink }}>
            Market tarifi
            {simulation && (
              <span className="inline-flex items-center gap-2 rounded-full px-3 py-1 text-sm font-semibold" style={{ background: "#FFF0D1", color: "#814700" }}>
                <span className="h-2 w-2 rounded-full" style={{ background: "#E0A100" }} /> Sinov rejimi
              </span>
            )}
          </h1>
          {simulation && <p className="mt-1 text-sm" style={{ color: C.muted }}>Sinov rejimida pul yechilmaydi va e’lonlar yashirilmaydi.</p>}
        </div>
        <label className="inline-flex items-center gap-2 rounded-xl border bg-white px-3 py-2 text-sm font-semibold" style={{ borderColor: C.line, color: C.ink }}>
          <CalendarDays size={18} aria-hidden="true" />
          <span className="sr-only">Davr</span>
          <input type="month" value={period} max={nowYm} onChange={(e) => e.target.value && setPeriod(e.target.value)} className="bg-transparent outline-none" aria-label={`Davr: ${monthLabel(period)}`} />
        </label>
      </header>

      {error && !sum && (
        <div className="rounded-2xl bg-white p-6" style={{ border: `1px solid ${C.line}` }}>
          <p className="mb-3 flex items-center gap-2 font-semibold"><AlertTriangle size={18} /> Ma’lumotlarni yuklab bo‘lmadi</p>
          <button type="button" className="btn btn-brand" onClick={() => setTick((t) => t + 1)}>Qayta urinish</button>
          <p className="mt-2 text-xs" style={{ color: C.muted }}>{error}</p>
        </div>
      )}
      {!sum && !error && <Skeleton />}

      {sum && (
        <>
          <div className="grid gap-5" style={{ gridTemplateColumns: "repeat(auto-fit,minmax(min(100%,320px),1fr))" }}>
            <section
              className="relative overflow-hidden rounded-2xl p-7 text-white"
              style={{ background: `linear-gradient(135deg,${C.g1},${C.g2})`, gridColumn: "span 1", minWidth: 0 }}
              aria-labelledby="fee-h"
            >
              <svg aria-hidden="true" className="pointer-events-none absolute right-0 top-0 h-full w-1/2" viewBox="0 0 300 300" fill="none" preserveAspectRatio="xMaxYMid slice">
                {[40, 80, 120, 160, 200].map((r) => (
                  <circle key={r} cx="300" cy="40" r={r} stroke="white" strokeOpacity="0.06" />
                ))}
              </svg>
              <div className="relative">
                <h2 id="fee-h" className="text-base font-semibold opacity-90">
                  {closed ? "Yakuniy oylik to‘lov" : "Taxminiy oylik to‘lov"} · {monthLabel(period)}
                </h2>
                <div className="mt-2 font-bold" style={{ ...num, fontSize: "clamp(32px,5vw,56px)", lineHeight: 1.1 }}>
                  {sum.estimated_fee_uzs !== null ? fmt(sum.estimated_fee_uzs) : st?.text || "—"}
                </div>
                {sum.estimated_fee_uzs !== null && (
                  <p className="mt-1 text-sm opacity-80">
                    {sum.estimated_fee_uzs === sum.min_fee_uzs ? "Minimal tarif" : (
                      <>Shundan minimal qism {fmt(sum.minimum_component_uzs)}, qo‘shimcha {fmt(sum.extra_component_uzs)}</>
                    )}
                    {sum.is_partial && ` · qisman oy: ${sum.active_days}/${sum.days_in_month} faol kun`}
                  </p>
                )}
                {st && sum.status !== "due" && (
                  <p className="mt-3 inline-block rounded-lg px-3 py-1 text-sm font-semibold" style={{ background: st.bg, color: st.fg }}>{st.text}</p>
                )}
                <div className="mt-6">
                  <div className="text-sm opacity-80">Shu oydagi sof sotuv</div>
                  <div className="text-2xl font-bold" style={num}>{fmt(sum.net_sales_uzs)}</div>
                  {sum.current_tier_max_uzs && (
                    <>
                      <div className="mt-3 h-2 overflow-hidden rounded-full" style={{ background: "rgba(255,255,255,.18)" }} role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(progress)} aria-label="Joriy pog‘ona to‘lishi">
                        <div className="h-full rounded-full" style={{ width: `${progress}%`, background: "#C9F27A" }} />
                      </div>
                      <div className="mt-1 flex justify-between text-xs opacity-80" style={num}>
                        <span>{Math.round(progress)}%</span>
                        <span>{nf.format(sum.current_tier_max_uzs)} so‘mgacha</span>
                      </div>
                    </>
                  )}
                </div>
                {sum.balance_uzs > 0 && <p className="mt-3 text-sm opacity-90">Balansingizda (qaytarishlardan): {fmt(sum.balance_uzs)}</p>}
              </div>
            </section>

            <section className="rounded-2xl bg-white p-7" style={{ border: `1px solid ${C.line}`, minWidth: 0 }} aria-labelledby="next-h">
              {closed ? (
                <>
                  <h2 id="next-h" className="text-lg font-bold" style={{ color: C.ink }}>Hisob tafsilotlari</h2>
                  <p className="mt-2 text-sm" style={{ color: C.muted }}>
                    Tarif versiyasi: {sum.tariff_version || "—"}.
                    {sum.amount_due_uzs !== null && <> To‘lanadigan qoldiq: <b>{fmt(sum.amount_due_uzs)}</b>.</>}
                  </p>
                  {sum.can_pay && (
                    <button type="button" className="btn btn-brand mt-4" disabled={!!payBusy} onClick={() => pay(sum.invoice_id)}>
                      {payBusy ? "Ochilmoqda…" : "Hozir to‘lash"}
                    </button>
                  )}
                </>
              ) : sum.max_tier_reached ? (
                <>
                  <h2 id="next-h" className="text-lg font-bold" style={{ color: C.ink }}>Eng yuqori belgilangan tarif</h2>
                  <p className="mt-2 text-sm" style={{ color: C.muted }}>1 mlrd so‘mdan yuqori aylanma uchun tarif alohida aniqlanadi.</p>
                </>
              ) : sum.next_fee_uzs ? (
                <>
                  <h2 id="next-h" className="text-lg font-bold" style={{ color: C.ink }}>
                    {sum.until_next_uzs === 0
                      ? "Keyingi 1 so‘m sotuv bilan tarif o‘zgaradi"
                      : <>Sotuv {nf.format(sum.current_tier_max_uzs)}&nbsp;so‘mdan oshsa</>}
                  </h2>
                  <div className="mt-3 font-bold" style={{ ...num, fontSize: "clamp(28px,4vw,44px)", color: C.ink }}>{fmt(sum.next_fee_uzs)}</div>
                  <p className="mt-1 text-lg font-semibold" style={{ ...num, color: "#814700" }}>+{fmt(sum.next_difference_uzs)}</p>
                  <p className="mt-3 text-sm" style={{ color: C.muted }}>
                    Chegaragacha yana {fmt(sum.until_next_uzs)} qoldi. Keyingi pog‘ona {nf.format(sum.next_tier_start_uzs)} so‘mdan boshlanadi.
                  </p>
                </>
              ) : (
                <>
                  <h2 id="next-h" className="text-lg font-bold" style={{ color: C.ink }}>Keyingi pog‘ona</h2>
                  <p className="mt-2 text-sm" style={{ color: C.muted }}>Bu oy uchun pullik pog‘ona hisoblanmagan.</p>
                </>
              )}
              <div className="mt-5 flex flex-wrap gap-2">
                <button type="button" className="rounded-xl border px-4 py-2 text-sm font-semibold" style={{ borderColor: C.line, color: C.ink }} onClick={() => setDrawer("tiers")}>
                  Barcha tariflar
                </button>
                <button type="button" className="rounded-xl px-2 py-2 text-sm underline" style={{ color: C.muted }} onClick={() => setDrawer("help")}>
                  ERP obunasi haqida
                </button>
              </div>
            </section>
          </div>

          <FeeCalculator
            tiers={sum.tiers}
            currentNet={sum.net_sales_uzs}
            note={sum.is_free_trial || sum.is_partial ? "Kalkulyator to‘liq pullik oy tarifini ko‘rsatadi." : null}
          />
        </>
      )}

      <section className="rounded-2xl bg-white p-6" style={{ border: `1px solid ${C.line}` }} aria-labelledby="hist-h">
        <h2 id="hist-h" className="mb-3 inline-flex items-center gap-2 text-lg font-bold" style={{ color: C.ink }}>
          <Receipt size={20} /> Oylik hisoblar
        </h2>
        {invoices === null && <p className="text-sm" style={{ color: C.muted }}>Yuklanmoqda…</p>}
        {invoices && invoices.length === 0 && (
          <div className="py-8 text-center">
            <Receipt size={32} className="mx-auto mb-2" style={{ color: C.muted }} aria-hidden="true" />
            <p className="font-semibold" style={{ color: C.ink }}>Hali yopilgan oy yo‘q</p>
            <p className="text-sm" style={{ color: C.muted }}>Birinchi hisob oy yakunida ko‘rinadi.</p>
          </div>
        )}
        {invoices?.map((inv) => {
          const ym = inv.period.slice(0, 7);
          const s = STATUS[inv.status];
          const paid = inv.status === "due" && inv.due_amount === 0;
          const overdue = inv.status === "due" && !paid && inv.due_date && new Date(inv.due_date) < new Date();
          return (
            <div key={inv.id} className="py-1" style={{ borderTop: `1px solid ${C.line}`, background: ym === period ? "#F1F7F3" : undefined }}>
              <button type="button" className="grid w-full items-center gap-3 py-3 text-left text-sm" style={{ gridTemplateColumns: "minmax(0,1.2fr) minmax(0,1fr) minmax(0,1fr) auto" }} onClick={() => showDetail(inv.id)}>
                <b style={{ color: C.ink }}>{monthLabel(ym)}</b>
                <span style={num}>Sotuv: {fmt(inv.turnover)}</span>
                <span style={num}>Tarif: <b>{fmt(inv.total)}</b></span>
                <span className="inline-flex items-center gap-1 rounded-full px-2 py-1 text-xs font-semibold" style={{ background: paid ? "#EDF8DF" : overdue ? "#FDECEC" : s?.bg, color: paid ? "#205E13" : overdue ? "#9B1C1C" : s?.fg }}>
                  {paid ? <CheckCircle2 size={13} /> : overdue ? <AlertTriangle size={13} /> : null}
                  {paid ? "To‘langan" : overdue ? "Muddati o‘tgan" : inv.status_display}
                </span>
              </button>
              {inv.status === "due" && !paid && (
                <div className="flex flex-wrap items-center justify-between gap-3 pb-2 text-sm">
                  <span style={{ color: C.muted }}>Qoldiq: <b style={num}>{fmt(inv.due_amount)}</b>{inv.due_date ? ` · oxirgi sana ${inv.due_date}` : ""}</span>
                  {sum?.mode === "live" && (
                    <button type="button" className="btn btn-brand" disabled={!!payBusy} onClick={() => pay(inv.id)}>
                      {payBusy === inv.id ? "Ochilmoqda…" : "Click orqali to‘lash"}
                    </button>
                  )}
                </div>
              )}
              {open === inv.id && (
                <div className="mb-2 rounded-xl p-4 text-sm" style={{ background: "#F1F7F3" }}>
                  {!detail ? "Yuklanmoqda…" : (
                    <>
                      <p style={num}>Sof sotuv: {fmt(detail.turnover)} · minimal: {fmt(detail.min_part)} · qo‘shimcha: {fmt(detail.extra_part)}</p>
                      {detail.is_partial && <p>Qisman oy: {detail.active_days} / {detail.days_in_month} faol kun.</p>}
                      {detail.lines?.length > 0 && (
                        <ul className="mt-2 flex flex-col gap-1">
                          {detail.lines.map((l) => (
                            <li key={l.order} className="flex justify-between gap-3" style={num}>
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
          );
        })}
      </section>

      {drawer === "tiers" && sum && (
        <Drawer title="Barcha tariflar" onClose={() => setDrawer(null)}>
          <TariffTable tiers={sum.tiers} minFee={sum.min_fee_uzs} currentMax={sum.current_tier_max_uzs} />
        </Drawer>
      )}
      {drawer === "help" && (
        <Drawer title="ERP obunasi" onClose={() => setDrawer(null)}>
          <p className="text-sm" style={{ color: C.muted }}>
            Market tarifi faqat Vida Marketdagi sotuvga qarab hisoblanadi. ERP obunasi, xodimlar va 3D xizmatlari alohida hisoblanadi.
          </p>
          <a href="/settings" className="btn btn-brand mt-4 inline-block">ERP obunasi sozlamalari</a>
        </Drawer>
      )}
    </div>
  );
}
