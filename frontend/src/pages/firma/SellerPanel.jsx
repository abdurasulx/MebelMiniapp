import { useEffect, useState } from "react";
import { ExternalLink, Search, ShoppingCart } from "lucide-react";
import { api } from "../../api";
import { PROVIDERS, quote, useInstallmentRates } from "../../installments";
import { StatusBadge } from "../../orderStatus";
import { portalURLFor } from "../../portal";

const som = (n) => Math.round(Number(n) || 0).toLocaleString("uz-UZ");
/** 1 dona narxi (standart o'lchamda, chegirma bilan) — backend `unit_price`. */
const unitPrice = (v) =>
  v.unit_price != null ? Number(v.unit_price) : Number(v.base_price) * Number(v.width) * Number(v.height) * Number(v.depth);
/** Mijozga ko'rsatish uchun marketplace'dagi to'liq mahsulot sahifasi (yangi oynada). */
const marketUrl = (id) => `${portalURLFor("market") || ""}/products/${id}${portalURLFor("market") ? "" : "?portal=market"}`;

/// Sotuvchi paneli (web): butun bozor katalogi, mijoz nomidan buyurtma kiritish,
/// o'z sotuvlari. Buyurtmani mijoz o'z ilovasida tasdiqlaydi, firma qabul qiladi —
/// sotuvchi ombor chiqimi qila olmaydi (backend ham tekshiradi).

export function SellerCatalog() {
  const [items, setItems] = useState([]);
  const [q, setQ] = useState("");
  const [sale, setSale] = useState(null);
  const [error, setError] = useState("");
  const [done, setDone] = useState("");
  const [inStock, setInStock] = useState(false);

  const load = (search = q, stockOnly = inStock) => {
    const params = [];
    if (search.trim()) params.push(`search=${encodeURIComponent(search.trim())}`);
    if (stockOnly) params.push("in_stock=1");
    return api(`/seller/catalog/${params.length ? `?${params.join("&")}` : ""}`)
      .then((d) => {
        setItems(d);
        setError("");
      })
      .catch((e) => setError(e.message));
  };

  useEffect(() => {
    load("");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const stock = (p) => p.variants.reduce((s, v) => s + (v.in_stock || 0), 0);

  return (
    <div className="flex flex-col gap-4">
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          load();
        }}
      >
        <div className="relative flex-1">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: "var(--muted)" }} />
          <input className="input !pl-9" placeholder="Mahsulot yoki firma" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <button className="btn">Qidirish</button>
      </form>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={inStock}
          onChange={(e) => {
            setInStock(e.target.checked);
            load(q, e.target.checked);
          }}
        />{" "}
        Faqat omborda borlari
      </label>
      {error && <div className="error">{error}</div>}
      {done && <div className="card p-3 text-sm" style={{ color: "#27ae60" }}>{done}</div>}
      {items.length === 0 && !error && <p className="text-sm" style={{ color: "var(--muted)" }}>Mahsulot topilmadi.</p>}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {items.map((p) => (
          <div key={p.id} className="card flex flex-col gap-2 p-4">
            <a className="flex gap-3" href={marketUrl(p.id)} target="_blank" rel="noreferrer">
              {p.image ? (
                <img src={p.image} alt="" className="h-16 w-16 rounded-lg object-cover" />
              ) : (
                <div className="h-16 w-16 rounded-lg" style={{ background: "var(--border)" }} />
              )}
              <div className="min-w-0">
                <div className="truncate font-semibold">{p.name}</div>
                <div className="text-xs" style={{ color: "var(--muted)" }}>{p.company_name}</div>
                <div className="text-xs" style={{ color: stock(p) > 0 ? "#27ae60" : "var(--muted)" }}>
                  {stock(p) > 0 ? `Omborda: ${stock(p)}` : "Buyurtma asosida tayyorlanadi"}
                </div>
              </div>
            </a>
            <div className="flex gap-2">
              <a
                className="btn-ghost inline-flex flex-1 items-center justify-center gap-1 !py-1.5 text-xs"
                href={marketUrl(p.id)}
                target="_blank"
                rel="noreferrer"
                title="Mijozga to'liq sahifani ko'rsatish (3D, galereya, narx, nasiya)"
              >
                <ExternalLink size={13} /> Ko'rsatish
              </a>
              <button
                className="btn inline-flex flex-1 items-center justify-center gap-1 !py-1.5 text-xs"
                disabled={p.variants.length === 0}
                onClick={() => {
                  setDone("");
                  setSale(p);
                }}
              >
                <ShoppingCart size={13} /> Sotish
              </button>
            </div>
          </div>
        ))}
      </div>
      {sale && (
        <SaleModal
          product={sale}
          onClose={() => setSale(null)}
          onDone={() => {
            setSale(null);
            setDone("Buyurtma yuborildi. Mijoz tasdiqlashi kutilmoqda.");
          }}
        />
      )}
    </div>
  );
}

function SaleModal({ product, onClose, onDone }) {
  const [variantId, setVariantId] = useState(product.variants[0]?.id || "");
  const [qty, setQty] = useState(1);
  const [phone, setPhone] = useState("");
  const [pickup, setPickup] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [installment, setInstallment] = useState(false);
  const [provider, setProvider] = useState("uzum");
  const [months, setMonths] = useState(6);
  const [down, setDown] = useState("");
  const rates = useInstallmentRates();
  const variant = product.variants.find((v) => v.id === variantId);
  const count = Math.max(1, Number(qty) || 1);
  const total = variant ? unitPrice(variant) * count : 0;
  const downValue = Math.min(Math.max(Number(String(down).replace(/\D/g, "")) || 0, 0), total);
  const financed = Math.max(total - downValue, 0);
  const prov = rates.providers?.[provider];
  const monthsList = Object.keys(prov?.terms || {}).map(Number).sort((a, b) => a - b);
  const term = prov?.terms?.[months];
  const usable = !!prov?.available && !!term;
  const q = term ? quote(financed, term, months) : null;
  const canSubmit = !busy && !!phone.trim() && (!installment || (usable && financed > 0 && q));

  const pickProvider = (code) => {
    if (!rates.providers?.[code]?.available) return;
    setProvider(code);
    const list = Object.keys(rates.providers[code].terms || {}).map(Number).sort((a, b) => a - b);
    if (!list.includes(months) && list.length) setMonths(list[0]);
  };

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api("/seller/orders/", {
        method: "POST",
        body: {
          customer_phone: phone.trim(),
          pickup,
          payment_method: installment ? "installment" : "cash",
          ...(installment ? { installment_provider: provider, installment_months: months } : {}),
          items: [
            { variant: variantId, width: variant.width, height: variant.height, depth: variant.depth, quantity: count },
          ],
        },
      });
      onDone();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const Row = ({ a, b, big }) => (
    <div className="flex items-baseline justify-between">
      <span style={{ color: "var(--muted)" }}>{a}</span>
      <b className={big ? "text-lg" : ""} style={big ? { color: "var(--primary, #0D4B33)" } : undefined}>{b}</b>
    </div>
  );

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={onClose}>
      <form
        className="card flex max-h-[92vh] w-full max-w-md flex-col gap-3 overflow-y-auto p-6"
        onClick={(e) => e.stopPropagation()}
        onSubmit={submit}
      >
        <div className="flex items-center gap-3">
          {product.image && <img src={product.image} alt="" className="h-14 w-14 rounded-lg object-cover" />}
          <div className="min-w-0">
            <h3 className="truncate font-semibold">{product.name}</h3>
            <div className="text-xs" style={{ color: "var(--muted)" }}>{product.company_name}</div>
          </div>
        </div>
        <label className="flex flex-col gap-1 text-xs">
          Variant
          <select className="input" value={variantId} onChange={(e) => setVariantId(e.target.value)}>
            {product.variants.map((v) => (
              <option key={v.id} value={v.id}>
                {v.name} · {som(unitPrice(v))} so'm · omborda: {v.in_stock || 0}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs">
          Miqdor
          <input className="input" type="number" min="1" value={qty} onChange={(e) => setQty(e.target.value)} />
        </label>
        <label className="flex flex-col gap-1 text-xs">
          Mijoz telefoni
          <input className="input" placeholder="+998 90 123 45 67" value={phone} onChange={(e) => setPhone(e.target.value)} required />
        </label>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={pickup} onChange={(e) => setPickup(e.target.checked)} /> Mijoz o'zi olib ketadi
        </label>

        <div className="flex flex-col gap-2 rounded-xl border p-3 text-sm" style={{ borderColor: "var(--border)" }}>
          <div className="font-semibold">To'lov turi</div>
          <div className="flex gap-2">
            <button type="button" className={installment ? "btn-ghost flex-1" : "btn flex-1"} onClick={() => setInstallment(false)}>Naqd</button>
            <button type="button" className={installment ? "btn flex-1" : "btn-ghost flex-1"} onClick={() => setInstallment(true)}>Nasiya</button>
          </div>
          <Row a="Narx" b={`${som(total)} so'm`} big />
        </div>

        {installment && (
          <>
            <div className="flex flex-col gap-2 rounded-xl border p-3 text-sm" style={{ borderColor: "var(--border)" }}>
              <div className="font-semibold">Nasiya xizmati</div>
              {Object.entries(PROVIDERS).map(([code, info]) => {
                const p = rates.providers?.[code];
                const ok = !!p?.available;
                const pq = p?.terms?.[months] ? quote(financed, p.terms[months], months) : null;
                return (
                  <button
                    key={code}
                    type="button"
                    disabled={!ok}
                    onClick={() => pickProvider(code)}
                    className="flex items-center gap-3 rounded-xl border p-3 text-left"
                    style={{
                      borderColor: ok && provider === code ? "var(--primary, #0D4B33)" : "var(--border)",
                      borderWidth: ok && provider === code ? 2 : 1,
                      opacity: ok ? 1 : 0.6,
                    }}
                  >
                    <img src={info.logo} alt="" className="h-6 w-6 object-contain" onError={(e) => (e.currentTarget.style.display = "none")} />
                    <span className="flex-1 font-bold">{info.name}</span>
                    {!ok ? (
                      <span className="badge">Tez orada</span>
                    ) : (
                      pq && <b>{som(pq.monthly)} × {months}</b>
                    )}
                  </button>
                );
              })}
              <div className="font-semibold">Muddat</div>
              <div className="flex flex-wrap gap-2">
                {monthsList.map((m) => (
                  <button key={m} type="button" className={m === months ? "btn !px-4 !py-1.5" : "btn-ghost !px-4 !py-1.5"} onClick={() => setMonths(m)}>
                    {m} oy
                  </button>
                ))}
              </div>
            </div>

            <div className="flex flex-col gap-2 rounded-xl border p-3 text-sm" style={{ borderColor: "var(--border)" }}>
              <div className="font-semibold">Boshlang'ich to'lov</div>
              <div className="text-xs" style={{ color: "var(--muted)" }}>Mijoz oldindan to'laydi (ixtiyoriy)</div>
              <input
                className="input"
                inputMode="numeric"
                placeholder="0"
                value={down}
                onChange={(e) => {
                  const d = e.target.value.replace(/\D/g, "");
                  setDown(d ? som(d) : "");
                }}
              />
              <div className="flex gap-2">
                {[0, 10, 20, 30, 50].map((pct) => (
                  <button key={pct} type="button" className="btn-ghost flex-1 !px-0 !py-1 text-xs" onClick={() => setDown(pct ? som(total * pct / 100) : "")}>
                    {pct ? `${pct}%` : "0"}
                  </button>
                ))}
              </div>
            </div>

            <div className="flex flex-col gap-1 rounded-xl border p-3 text-sm" style={{ borderColor: "var(--border)" }}>
              <div className="mb-1 font-semibold">Mijoz uchun hisob</div>
              {usable && q ? (
                <>
                  <Row a="Narx" b={`${som(total)} so'm`} />
                  <Row a="Boshlang'ich to'lov" b={`${som(downValue)} so'm`} />
                  <Row a="Nasiyaga olinadigan summa" b={`${som(financed)} so'm`} />
                  <hr style={{ borderColor: "var(--border)" }} />
                  <Row a="Oylik to'lov" b={`${som(q.monthly)} so'm × ${months}`} big />
                  <Row a="Mijoz jami to'laydi" b={`${som(downValue + q.total)} so'm`} />
                  <p className="mt-1 text-xs" style={{ color: "var(--muted)" }}>
                    Taxminiy hisob. Aniq summa va boshlang'ich badal shartnoma tuzilganda xizmat tomonidan belgilanadi.
                  </p>
                </>
              ) : (
                <p style={{ color: "var(--muted)" }}>Nasiya hozircha mavjud emas.</p>
              )}
            </div>
          </>
        )}

        <p className="text-xs" style={{ color: "var(--muted)" }}>
          Buyurtmani mijoz o'z ilovasida tasdiqlaydi (yetkazish manzili ham o'sha paytda olinadi), keyin firma qabul qiladi.
          {installment && " Nasiyada shartnomani ham mijozning o'zi imzolaydi."}
        </p>
        {error && <div className="error">{error}</div>}
        <div className="flex justify-end gap-2">
          <button type="button" className="btn-ghost" onClick={onClose}>Bekor qilish</button>
          <button className="btn" disabled={!canSubmit}>{busy ? "Yuborilmoqda…" : "Buyurtmani yuborish"}</button>
        </div>
      </form>
    </div>
  );
}

export function SellerOrders() {
  const [orders, setOrders] = useState([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api("/seller/orders/")
      .then((d) => setOrders(d))
      .catch((e) => setError(e.message));
  }, []);

  return (
    <div className="flex flex-col gap-3">
      {error && <div className="error">{error}</div>}
      {orders.length === 0 && !error && <p className="text-sm" style={{ color: "var(--muted)" }}>Hali buyurtma kiritmagansiz.</p>}
      {orders.map((o) => (
        <div key={o.id} className="card flex flex-col gap-2 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <span className="font-semibold">#{String(o.id).slice(0, 8)}</span>{" "}
              <span className="text-xs" style={{ color: "var(--muted)" }}>
                {o.company_name} · {new Date(o.created_at).toLocaleString("uz-UZ")}
              </span>
            </div>
            <div className="flex items-center gap-2">
              {o.customer_confirmed === false && o.status === "new" && (
                <span className="badge" style={{ color: "#e67e22" }}>Mijoz tasdig'i kutilmoqda</span>
              )}
              <StatusBadge status={o.status} />
            </div>
          </div>
          <div className="text-sm">
            {o.items.map((it) => (
              <div key={it.id}>
                {it.product_name} {it.variant_name && `(${it.variant_name})`} ×{it.quantity}
              </div>
            ))}
          </div>
          <div className="font-bold">{Number(o.total_price).toLocaleString()} so'm</div>
        </div>
      ))}
    </div>
  );
}
