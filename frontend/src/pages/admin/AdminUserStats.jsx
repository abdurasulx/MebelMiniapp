import { useCallback, useEffect, useState } from "react";
import { api } from "../../api";
import TimeChart from "../../components/TimeChart";

const MONTHS = ["yan", "fev", "mar", "apr", "may", "iyn", "iyl", "avg", "sen", "okt", "noy", "dek"];
const GRAINS = [["day", "Kunlik"], ["month", "Oylik"], ["year", "Yillik"]];
const DEFAULT_SPAN = { day: 30, month: 12, year: 10 };
const MIN_SPAN = 3;

const num = (v) => Number(v).toLocaleString("uz-UZ");

function periodLabel(period, full) {
  const [year, month, day] = period.split("-");
  if (!month) return year;
  if (!day) return `${MONTHS[month - 1]} ${full ? year : year.slice(2)}`;
  return `${Number(day)}-${MONTHS[month - 1]}${full ? ` ${year}` : ""}`;
}

const TOTAL = { key: "total", name: "Jami foydalanuvchilar", color: "var(--s-total)" };
const BUYERS_TOTAL = { key: "buyers_total", name: "Xarid qilganlar", color: "var(--s-buyer)" };
const PER_PERIOD = [
  { key: "new", name: "Yangi ro‘yxatdan o‘tgan", color: "var(--s-total)" },
  { key: "active", name: "Faol bo‘lgan", color: "var(--s-active)" },
  { key: "buyers_new", name: "Birinchi marta xarid qilgan", color: "var(--s-buyer)" },
];

function Legend({ series }) {
  return (
    <div className="flex flex-wrap gap-4 text-xs">
      {series.map((s) => (
        <span key={s.key} className="inline-flex items-center gap-1.5">
          <span style={{ width: 10, height: 10, borderRadius: 3, background: s.color }} />
          {s.name}
        </span>
      ))}
    </div>
  );
}

function Tile({ title, value, hint, color }) {
  return (
    <div className="card p-4" style={{ borderTop: `4px solid ${color}` }}>
      <div className="flex items-center gap-2 text-xs" style={{ color: "var(--muted)" }}>
        <span style={{ width: 9, height: 9, borderRadius: "50%", background: color }} />
        {title}
      </div>
      <div className="mt-1 text-3xl font-bold">{num(value)}</div>
      <div className="text-xs" style={{ color: "var(--muted)" }}>{hint}</div>
    </div>
  );
}

function Facts({ title, rows }) {
  return (
    <div className="card p-4">
      <h3 className="mb-2 text-sm font-semibold">{title}</h3>
      {rows.map(([name, value]) => (
        <div key={name} className="flex justify-between gap-3 border-t py-1.5 text-sm" style={{ borderColor: "var(--border)" }}>
          <span style={{ color: "var(--muted)" }}>{name}</span>
          <b>{value}</b>
        </div>
      ))}
    </div>
  );
}

export default function AdminUserStats() {
  const [grain, setGrain] = useState("day");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  // ko'rinayotgan oyna: nechta davr va oxiridan qancha orqaga surilgan
  const [view, setView] = useState({ span: DEFAULT_SPAN.day, back: 0 });

  const load = useCallback(
    () => api(`/admin/user-stats/?granularity=${grain}`).then((d) => { setData(d); setError(""); }).catch((e) => setError(e.message)),
    [grain],
  );
  useEffect(() => {
    load();
    const timer = setInterval(load, 30000); // onlaynlar soni yangilanib turadi
    return () => clearInterval(timer);
  }, [load]);

  if (!data) return error ? <div className="error">{error}</div> : <p style={{ color: "var(--muted)" }}>Yuklanmoqda…</p>;

  const series = data.series;
  const span = Math.min(Math.max(view.span, MIN_SPAN), Math.max(series.length, MIN_SPAN));
  const back = Math.min(view.back, Math.max(0, series.length - span));
  const visible = series.slice(Math.max(0, series.length - back - span), series.length - back);
  const zoom = (direction) =>
    setView((v) => {
      const step = Math.max(1, Math.round(span * 0.25));
      return { ...v, span: Math.min(Math.max(span + direction * step, MIN_SPAN), Math.max(series.length, MIN_SPAN)) };
    });
  const pan = (steps) => setView((v) => ({ ...v, back: Math.min(Math.max(back - steps, 0), Math.max(0, series.length - span)) }));
  const t = data.totals;
  const chart = { data: visible, label: periodLabel, onZoom: zoom, onPan: pan };

  return (
    <div className="ustats flex flex-col gap-4">
      <style>{`
        .ustats { --s-total:#2a78d6; --s-buyer:#eb6834; --s-active:#4a3aa7; --s-online:#008300; }
        [data-theme="dark"] .ustats { --s-total:#3987e5; --s-buyer:#d95926; --s-active:#9085e9; --s-online:#35a853; }
      `}</style>
      {error && <div className="error">{error}</div>}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Tile color="var(--s-total)" title="Jami foydalanuvchilar" value={t.total} hint={`bugun +${num(t.new_today)}, 30 kunda +${num(t.new_month)}`} />
        <Tile color="var(--s-online)" title="Hozir onlayn" value={t.online} hint="oxirgi 5 daqiqada" />
        <Tile color="var(--s-buyer)" title="Xaridi borlar" value={t.buyers} hint={`jamidan ${t.total ? Math.round((t.buyers / t.total) * 100) : 0}%`} />
        <Tile color="var(--s-active)" title="Bugun faol" value={t.active_today} hint={`30 kunda ${num(t.active_month)}`} />
      </div>

      <div className="card flex flex-wrap items-center gap-2 p-3">
        {GRAINS.map(([value, title]) => (
          <button
            key={value} type="button" className={grain === value ? "btn btn-brand !px-3 !py-1.5 text-xs" : "btn-ghost !px-3 !py-1.5 text-xs"}
            onClick={() => { setGrain(value); setView({ span: DEFAULT_SPAN[value], back: 0 }); }}
          >
            {title}
          </button>
        ))}
        <span className="mx-1" />
        <button type="button" className="btn-ghost !px-3 !py-1.5 text-xs" onClick={() => zoom(-1)} aria-label="Kattalashtirish">＋ Kattalashtirish</button>
        <button type="button" className="btn-ghost !px-3 !py-1.5 text-xs" onClick={() => zoom(1)} aria-label="Kichraytirish">－ Kichraytirish</button>
        <button type="button" className="btn-ghost !px-3 !py-1.5 text-xs" onClick={() => pan(-Math.ceil(span / 2))} aria-label="Oldingi davr">←</button>
        <button type="button" className="btn-ghost !px-3 !py-1.5 text-xs" onClick={() => pan(Math.ceil(span / 2))} aria-label="Keyingi davr">→</button>
        <button type="button" className="btn-ghost !px-3 !py-1.5 text-xs" onClick={() => setView({ span: series.length, back: 0 })}>Hammasi</button>
        <span className="ml-auto text-xs" style={{ color: "var(--muted)" }}>
          {visible.length > 0 && `${periodLabel(visible[0].period, true)} — ${periodLabel(visible.at(-1).period, true)}`}
        </span>
      </div>

      <div className="card flex flex-col gap-3 p-4">
        <h2 className="text-base font-semibold">O‘sish (jami)</h2>
        <Legend series={[TOTAL, BUYERS_TOTAL]} />
        <TimeChart {...chart} type="line" series={[TOTAL, BUYERS_TOTAL]} />
      </div>
      <div className="card flex flex-col gap-3 p-4">
        <h2 className="text-base font-semibold">Har bir davrda</h2>
        <Legend series={PER_PERIOD} />
        <TimeChart {...chart} type="bar" series={PER_PERIOD} />
        <p className="text-xs" style={{ color: "var(--muted)" }}>
          Sichqoncha g‘ildiragi bilan kattalashtirasiz, sudrab surasiz.
          {data.activity_since
            ? ` Faollik ${periodLabel(data.activity_since, true)} dan boshlab yig‘ilgan.`
            : " Faollik endi yig‘ila boshlaydi."}
        </p>
      </div>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4">
        <Facts title="Yangi foydalanuvchilar" rows={[["Bugun", num(t.new_today)], ["7 kunda", num(t.new_week)], ["30 kunda", num(t.new_month)], ["365 kunda", num(t.new_year)]]} />
        <Facts title="Faollik" rows={[["Hozir onlayn", num(t.online)], ["Bugun", num(t.active_today)], ["7 kunda", num(t.active_week)], ["30 kunda", num(t.active_month)]]} />
        <Facts title="Xaridlar" rows={[["Xaridi borlar", num(t.buyers)], ["Qayta xarid qilgan", num(t.repeat_buyers)], ["Xaridi yo‘qlar", num(t.without_purchase)], ["Buyurtmalar", num(t.orders)], ["Yakunlangan", num(t.completed_orders)], ["Summa (so‘m)", num(t.revenue)]]} />
        <Facts title="Hisoblar" rows={[...data.roles.map((r) => [r.label, num(r.count)]), ["Telefoni tasdiqlangan", num(t.phone_verified)], ["Ro‘yxat tugallanmagan", num(t.registration_incomplete)], ["Bloklangan", num(t.blocked)]]} />
      </div>

      <div className="card p-4">
        <h2 className="mb-2 text-base font-semibold">Onlayn foydalanuvchilar ({num(t.online)})</h2>
        {data.online.length === 0 && <p className="text-sm" style={{ color: "var(--muted)" }}>Hozir hech kim yo‘q.</p>}
        {data.online.map((u) => (
          <div key={u.id} className="flex items-center justify-between border-t py-1.5 text-sm" style={{ borderColor: "var(--border)" }}>
            <span className="inline-flex items-center gap-2">
              <span style={{ width: 8, height: 8, borderRadius: "50%", background: "var(--s-online)" }} />
              {u.name}
            </span>
            <span style={{ color: "var(--muted)" }}>{u.role} · {new Date(u.last_seen).toLocaleTimeString("uz-UZ", { hour: "2-digit", minute: "2-digit" })}</span>
          </div>
        ))}
      </div>

      <div className="card overflow-x-auto p-4">
        <h2 className="mb-2 text-base font-semibold">Jadval (tanlangan oraliq)</h2>
        <table className="w-full text-sm">
          <thead>
            <tr style={{ color: "var(--muted)" }}>
              {["Davr", "Yangi", "Jami", "Faol", "Yangi xaridor", "Xaridorlar", "Buyurtma", "Summa (so‘m)"].map((h, i) => (
                <th key={h} className={`py-1.5 font-medium ${i ? "text-right" : "text-left"}`}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {[...visible].reverse().map((p) => (
              <tr key={p.period} className="border-t" style={{ borderColor: "var(--border)", fontVariantNumeric: "tabular-nums" }}>
                <td className="py-1.5">{periodLabel(p.period, true)}</td>
                {[p.new, p.total, p.active, p.buyers_new, p.buyers_total, p.orders, p.revenue].map((v, i) => (
                  <td key={i} className="py-1.5 text-right">{num(v)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
