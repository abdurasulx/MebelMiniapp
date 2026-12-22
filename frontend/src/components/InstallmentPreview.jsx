import { useState } from "react";

// Nasiya hisobi — FAQAT taxminiy ko'rsatma. Haqiqiy tarif va oylik to'lov Uzum
// Nasiya tomonidan (calculate) hisoblanadi; provayder ustamasi shunda aniq bo'ladi.
// Buyurtma hozircha naqd to'lov bilan beriladi: nasiya oqimi serverda yoqilmaguncha
// "Savatga qo'shish" tugmasi har ikki rejimda ham qoladi.

// Nasiyaga sotishda VIDA firma narxiga qo'shadigan ustama (backend:
// INSTALLMENT_VIDA_MARKUP_PERCENT). Faqat ko'rsatish uchun.
const VIDA_MARKUP_PERCENT = 4;

const providers = {
  uzum: { name: "Uzum Nasiya", months: [3, 6, 12], available: true },
  anor: { name: "Anorbank", months: [6, 12, 24], available: false },
};

const format = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });
const money = (som) => format.format(som) + " so‘m";
const buttonStyle = (active) => (active ? "btn btn-brand" : "btn btn-ghost");

export default function InstallmentPreview({ total, children }) {
  const [installment, setInstallment] = useState(false);
  const [provider, setProvider] = useState("uzum");
  const [months, setMonths] = useState(3);
  if (!(total > 0)) return children;

  // Nasiya narxi = firma narxi + VIDA ustamasi (provayder ustamasisiz).
  const installmentPrice = Math.round((total * (100 + VIDA_MARKUP_PERCENT)) / 100);
  const base = Math.floor(installmentPrice / months);
  const extra = installmentPrice % months;

  return (
    <section aria-label="To‘lov turi" className="grid gap-4">
      <div className="grid gap-4 rounded-xl border p-4" style={{ borderColor: "var(--border)" }}>
        <div className="grid grid-cols-2 gap-2">
          <button type="button" aria-pressed={!installment} className={buttonStyle(!installment)} onClick={() => setInstallment(false)}>Naqd to‘lov</button>
          <button type="button" aria-pressed={installment} className={buttonStyle(installment)} onClick={() => setInstallment(true)}>Bo‘lib to‘lash</button>
        </div>
        {installment && (
          <>
            <fieldset>
              <legend className="label">Nasiya xizmati</legend>
              <div className="grid grid-cols-2 gap-2">
                {Object.entries(providers).map(([key, plan]) => (
                  <button
                    key={key}
                    type="button"
                    disabled={!plan.available}
                    aria-pressed={key === provider}
                    className="relative flex h-12 items-center justify-center rounded-lg border bg-white px-3 disabled:opacity-50"
                    style={{ borderColor: key === provider ? "var(--accent)" : "var(--border)", borderWidth: key === provider ? 2 : 1 }}
                    onClick={() => { setProvider(key); setMonths(plan.months[0]); }}
                  >
                    <img src={`/providers/${key}.svg`} alt={plan.name} className="h-7 w-24 object-contain" />
                    {!plan.available && (
                      <span className="absolute -top-2 right-1 rounded-full px-2 py-0.5 text-[10px] font-medium" style={{ background: "var(--border)", color: "var(--muted)" }}>
                        Tez orada
                      </span>
                    )}
                  </button>
                ))}
              </div>
            </fieldset>
            <fieldset>
              <legend className="label">Muddat</legend>
              <div className="flex flex-wrap gap-2">
                {providers[provider].months.map((term) => (
                  <button key={term} type="button" aria-pressed={months === term} className={buttonStyle(months === term)} onClick={() => setMonths(term)}>{term} oy</button>
                ))}
              </div>
            </fieldset>
            <div aria-live="polite" className="grid gap-1 border-t pt-3">
              <span className="text-sm">Oyiga asosiy summa (provayder ustamasisiz)</span>
              <strong className="text-2xl">{money(base + Number(extra > 0))}</strong>
              {extra > 0 && <span className="text-sm">{extra} oy × {money(base + 1)}, {months - extra} oy × {money(base)}</span>}
              <span className="mt-2 text-sm">Nasiya narxi · {money(installmentPrice)}</span>
            </div>
            <p className="text-xs" style={{ color: "var(--muted)" }}>
              Bu taxminiy hisob: Uzum Nasiya ustamasi (muddatga qarab) qo‘shiladi, shuning uchun haqiqiy oylik to‘lov
              yuqoridagidan <b>ko‘p</b> bo‘ladi. Aniq summa nasiya ishga tushganda ko‘rsatiladi. Hozircha buyurtma naqd to‘lov bilan beriladi.
            </p>
          </>
        )}
      </div>
      {children}
    </section>
  );
}
