import { useState } from "react";

const plans = {
  uzum: { name: "Uzum Nasiya", months: [3] },
  anor: { name: "Anor Nasiya", months: [3, 6, 12] },
};

const money = (amount) => amount.toLocaleString("uz-UZ") + " so‘m";

export default function InstallmentPreview({ total }) {
  const [provider, setProvider] = useState("uzum");
  const [months, setMonths] = useState(3);
  const monthly = Math.floor(total / months);
  const lastPayment = total - monthly * (months - 1);

  return (
    <details className="rounded-xl border p-4" style={{ borderColor: "var(--border)" }}>
      <summary className="cursor-pointer font-semibold">Bo‘lib to‘lash kalkulyatori</summary>
      <fieldset className="mt-4">
        <legend className="mb-2 text-sm">Nasiya xizmati</legend>
        <div className="grid grid-cols-2 gap-2">
          {Object.entries(plans).map(([key, plan]) => (
            <button
              key={key}
              type="button"
              aria-pressed={provider === key}
              className={provider === key ? "btn btn-brand" : "btn btn-ghost"}
              onClick={() => { setProvider(key); setMonths(plan.months[0]); }}
            >
              {plan.name}
            </button>
          ))}
        </div>
      </fieldset>
      <fieldset className="mt-4">
        <legend className="mb-2 text-sm">Muddat</legend>
        <div className="flex flex-wrap gap-2">
          {plans[provider].months.map((term) => (
            <button
              key={term}
              type="button"
              aria-pressed={months === term}
              className={months === term ? "btn btn-brand" : "btn btn-ghost"}
              onClick={() => setMonths(term)}
            >
              {term} oy
            </button>
          ))}
        </div>
      </fieldset>
      <div aria-live="polite" className="mt-4 grid grid-cols-2 gap-3 border-t pt-3 text-sm" style={{ borderColor: "var(--border)" }}>
        <div>Oylik to‘lov<strong className="block">{money(monthly)}</strong></div>
        <div>Jami<strong className="block">{money(total)}</strong></div>
        {lastPayment !== monthly && <p className="col-span-2">Oxirgi oy {money(lastPayment)}</p>}
      </div>
      <p className="mt-3 text-xs" style={{ color: "var(--muted)" }}>
        {provider === "anor"
          ? "3, 6 va 12 oy — sinov variantlari. Hisobga komissiya kiritilmagan."
          : "3 oylik sinov hisobi. Hisobga komissiya kiritilmagan."}
      </p>
    </details>
  );
}
