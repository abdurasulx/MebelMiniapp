import { useEffect, useState } from "react";
import { Search, ShoppingCart } from "lucide-react";
import { api } from "../../api";
import { StatusBadge } from "../../orderStatus";

/// Sotuvchi paneli (web): butun bozor katalogi, mijoz nomidan buyurtma kiritish,
/// o'z sotuvlari. Buyurtmani mijoz o'z ilovasida tasdiqlaydi, firma qabul qiladi —
/// sotuvchi ombor chiqimi qila olmaydi (backend ham tekshiradi).

export function SellerCatalog() {
  const [items, setItems] = useState([]);
  const [q, setQ] = useState("");
  const [sale, setSale] = useState(null);
  const [error, setError] = useState("");
  const [done, setDone] = useState("");

  const load = (search = q) =>
    api(`/seller/catalog/${search.trim() ? `?search=${encodeURIComponent(search.trim())}` : ""}`)
      .then((d) => {
        setItems(d);
        setError("");
      })
      .catch((e) => setError(e.message));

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
      {error && <div className="error">{error}</div>}
      {done && <div className="card p-3 text-sm" style={{ color: "#27ae60" }}>{done}</div>}
      {items.length === 0 && !error && <p className="text-sm" style={{ color: "var(--muted)" }}>Mahsulot topilmadi.</p>}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {items.map((p) => (
          <div key={p.id} className="card flex flex-col gap-2 p-4">
            <div className="flex gap-3">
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
            </div>
            <button
              className="btn inline-flex items-center justify-center gap-1 !py-1.5 text-xs"
              disabled={p.variants.length === 0}
              onClick={() => {
                setDone("");
                setSale(p);
              }}
            >
              <ShoppingCart size={13} /> Sotish
            </button>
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
  const variant = product.variants.find((v) => v.id === variantId);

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
          items: [
            {
              variant: variantId,
              width: variant.width,
              height: variant.height,
              depth: variant.depth,
              quantity: Number(qty) || 1,
            },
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

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={onClose}>
      <form className="card flex w-full max-w-md flex-col gap-3 p-6" onClick={(e) => e.stopPropagation()} onSubmit={submit}>
        <h3 className="font-semibold">{product.name}</h3>
        <div className="text-xs" style={{ color: "var(--muted)" }}>{product.company_name}</div>
        <label className="flex flex-col gap-1 text-xs">
          Variant
          <select className="input" value={variantId} onChange={(e) => setVariantId(e.target.value)}>
            {product.variants.map((v) => (
              <option key={v.id} value={v.id}>
                {v.name} · {v.width}×{v.height}×{v.depth} m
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
        <p className="text-xs" style={{ color: "var(--muted)" }}>
          Buyurtmani mijoz o'z ilovasida tasdiqlaydi (yetkazish manzili ham o'sha paytda olinadi), keyin firma qabul qiladi.
        </p>
        {error && <div className="error">{error}</div>}
        <div className="flex justify-end gap-2">
          <button type="button" className="btn-ghost" onClick={onClose}>Bekor qilish</button>
          <button className="btn" disabled={busy || !phone.trim()}>{busy ? "Yuborilmoqda…" : "Buyurtmani yuborish"}</button>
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
