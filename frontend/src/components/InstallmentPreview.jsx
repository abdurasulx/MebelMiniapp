import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { requestCoords } from "../location";
import { PROVIDERS, quote, useInstallmentRates } from "../installments";

// Nasiya hisobi: sotuvchi narxi -> komissiya qoplanadi -> VIDA ustamasi -> mijoz ustamasi
// (qarang installments.js). Bu taxminiy ko'rsatma: aniq oylik to'lov shartnoma hisobida
// (Uzum/Anor) aniqlanadi.
//
// "Naqd to'lov": `children` (narx bloki va "Savatga qo'shish").
// "Bo'lib to'lash": alohida "Buyurtma berish" tugmasi — buyurtma darhol sotuvchiga yuboriladi
// (savat yo'q). Server nasiyani yoqmaguncha tugma o'chiq turadi: aks holda so'rov
// oddiy (naqd) buyurtma bo'lib ketishi mumkin edi.

const fmt = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });
const money = (n) => fmt.format(n) + " so‘m";
const chip = (active) => (active ? "btn btn-brand-white" : "btn btn-ghost");

export default function InstallmentPreview({ total, orderItem, children }) {
  const rates = useInstallmentRates();
  const { user } = useAuth();
  const nav = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [installment, setInstallment] = useState(false);
  const [provider, setProvider] = useState("uzum");
  const [months, setMonths] = useState(3);
  if (!(total > 0)) return children;

  const placeOrder = async () => {
    if (!user) {
      nav("/login");
      return;
    }
    setError("");
    setBusy(true);
    try {
      const c = await requestCoords();
      await api("/orders/", {
        method: "POST",
        body: {
          latitude: c?.status === "granted" ? c.lat : null,
          longitude: c?.status === "granted" ? c.lng : null,
          items: [orderItem],
          payment_method: "installment",
          installment_provider: provider,
          installment_months: months,
        },
      });
      nav("/orders");
    } catch (err) {
      setError(
        err.status === 403 && err.body?.detail?.includes?.("tasdiqlang")
          ? "Buyurtma berish uchun avval profilda telefon raqamingizni SMS-kod bilan tasdiqlang"
          : err.message,
      );
    } finally {
      setBusy(false);
    }
  };

  const ready = !!(rates.providers[provider]?.available && rates.providers[provider]?.terms?.[months] && orderItem);

  const allMonths = [...new Set(Object.values(rates.providers).flatMap((p) => Object.keys(p.terms).map(Number)))].sort((a, b) => a - b);

  return (
    <section aria-label="To‘lov turi" className="grid gap-4">
      <div className="grid gap-4 rounded-xl border p-4" style={{ borderColor: "var(--border)" }}>
        <div className="grid grid-cols-2 gap-2">
          <button type="button" aria-pressed={!installment} className={chip(!installment)} onClick={() => setInstallment(false)}>Naqd to‘lov</button>
          <button type="button" aria-pressed={installment} className={chip(installment)} onClick={() => setInstallment(true)}>Bo‘lib to‘lash</button>
        </div>

        {installment && (
          <>
            <fieldset>
              <legend className="label">Muddat</legend>
              <div className="flex flex-wrap gap-2">
                {allMonths.map((m) => (
                  <button key={m} type="button" aria-pressed={months === m} className={chip(months === m)} onClick={() => setMonths(m)}>{m} oy</button>
                ))}
              </div>
            </fieldset>

            <div className="grid gap-3">
              {Object.entries(PROVIDERS).map(([key, meta]) => {
                const p = rates.providers[key];
                const term = p?.terms?.[months];
                const usable = p?.available && term;
                const q = term ? quote(total, term, months) : null;
                const selected = provider === key && usable;
                return (
                  <button
                    key={key}
                    type="button"
                    disabled={!usable}
                    aria-pressed={selected}
                    onClick={() => setProvider(key)}
                    className="grid gap-3 rounded-2xl border bg-white p-4 text-left transition disabled:cursor-not-allowed"
                    style={{
                      borderColor: selected ? "#1a73e8" : "var(--border)",
                      borderWidth: selected ? 2 : 1,
                      opacity: usable ? 1 : 0.6,
                    }}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <img src={meta.logo} alt={meta.name} className="h-9 w-auto max-w-[150px] object-contain object-left" />
                      {!p?.available && (
                        <span className="rounded-full px-2.5 py-0.5 text-[11px] font-medium" style={{ background: "var(--border)", color: "var(--muted)" }}>
                          Tez orada
                        </span>
                      )}
                    </div>
                    {q ? (
                      <div className="flex items-end justify-between gap-3">
                        <div>
                          <div className="text-xs" style={{ color: "var(--muted)" }}>Umumiy qiymat</div>
                          <div className="text-base font-bold">{money(q.total)}</div>
                        </div>
                        <div className="text-right">
                          <div className="text-xs" style={{ color: "var(--muted)" }}>Oylik to‘lov</div>
                          <div className="text-base font-bold">{money(q.monthly)} × {months} oy</div>
                        </div>
                      </div>
                    ) : (
                      <div className="text-sm" style={{ color: "var(--muted)" }}>Bu muddat mavjud emas</div>
                    )}
                    {p?.estimated && q && !p.available && (
                      <div className="text-[11px]" style={{ color: "var(--muted)" }}>Taxminiy hisob, hali tasdiqlanmagan</div>
                    )}
                  </button>
                );
              })}
            </div>

            <p className="text-xs" style={{ color: "var(--muted)" }}>
              Narxga nasiya xizmati ustamasi kiritilgan. Aniq summa shartnoma tuzilganda ko‘rsatiladi.
              {months === 3 && " Uzum 3 oylik muddatda ustama yo‘q, lekin limit bilan cheklangan."}
            </p>
          </>
        )}
      </div>

      {!installment && children}

      {installment && (
        <div className="grid gap-2">
          {error && (
            <div className="error">
              {error}
              {error.includes("telefon") && <> <Link to="/profile" className="underline">Profilga o‘tish</Link></>}
            </div>
          )}
          <button type="button" className="btn btn-brand-white inline-flex items-center justify-center gap-1.5" disabled={!ready || busy} onClick={placeOrder}>
            {busy ? "Yuborilmoqda…" : ready ? "Buyurtma berish" : "Nasiya tez orada ishga tushadi"}
          </button>
          {ready && (
            <p className="text-xs" style={{ color: "var(--muted)" }}>
              Buyurtma sotuvchiga yuboriladi. Sotuvchi tasdiqlagach shartnomani imzolaysiz va savdo boshlanadi.
            </p>
          )}
        </div>
      )}
    </section>
  );
}
