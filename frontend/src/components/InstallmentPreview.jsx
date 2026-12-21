import { useState } from "react";

const providers = {
  uzum: { name: "Uzum Nasiya", months: [3, 6, 12] },
  anor: { name: "Anorbank", months: [6, 12, 24] },
};

const format = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 2 });
const money = (tiyin) => format.format(tiyin / 100) + " so‘m";
const buttonStyle = (active) => active ? "btn btn-brand" : "btn btn-ghost";

export default function InstallmentPreview({ total, children }) {
  const [installment, setInstallment] = useState(false);
  const [provider, setProvider] = useState("uzum");
  const [months, setMonths] = useState(3);
  if (!(total > 0)) return children;

  const uzumTariffPending = provider === "uzum" && months > 3;
  const tiyin = Math.round(total * 100);
  const base = Math.floor(tiyin / months);
  const extra = tiyin % months;

  return (
    <section aria-label="To‘lov turi" className="grid gap-4 rounded-xl border p-4" style={{ borderColor: "var(--border)" }}>
      <div className="grid grid-cols-2 gap-2">
        <button type="button" aria-pressed={!installment} className={buttonStyle(!installment)} onClick={() => setInstallment(false)}>Naqd to‘lov</button>
        <button type="button" aria-pressed={installment} className={buttonStyle(installment)} onClick={() => setInstallment(true)}>Bo‘lib to‘lash</button>
      </div>
      {!installment ? children : (
        <>
          <fieldset>
            <legend className="label">Nasiya xizmati</legend>
            <div className="grid grid-cols-2 gap-2">
              {Object.entries(providers).map(([key, plan]) => (
                <button key={key} type="button" aria-pressed={key === provider}
                  className="flex h-12 items-center justify-center rounded-lg border bg-white px-3"
                  style={{ borderColor: key === provider ? "var(--accent)" : "var(--border)", borderWidth: key === provider ? 2 : 1 }}
                  onClick={() => { setProvider(key); setMonths(plan.months[0]); }}>
                  <img src={`/providers/${key}.svg`} alt={plan.name} className="h-7 w-24 object-contain" />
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
            <span className="text-sm">{uzumTariffPending ? "Oyiga asosiy summa (ustamasiz)" : "Taxminiy oylik to‘lov"}</span>
            <strong className="text-2xl">{money(base + Number(extra > 0))}</strong>
            {extra > 0 && <span className="text-sm">{extra} oy × {money(base + 1)}, {months - extra} oy × {money(base)}</span>}
            <span className="mt-2 text-sm">{uzumTariffPending ? "Mahsulot narxi" : "Jami"} · {money(tiyin)}</span>
          </div>
          <p className="text-xs" style={{ color: "var(--muted)" }}>{uzumTariffPending
            ? "Uzum ustamasi hali hisoblanmagan. Yakuniy oylik to‘lov va jami summa hamkor tarifiga bog‘liq."
            : "Komissiyasiz taxminiy hisob. Yakuniy jadval bank tarifiga bog‘liq."}</p>
        </>
      )}
    </section>
  );
}
