import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ShoppingBag, Sofa, X, Package } from "lucide-react";
import { api } from "../api";
import { useAuth } from "../auth";
import { useLocale } from "../locale";
import {
  canSelect, getCart, isSelected, itemSubtotal, normalizeSelection, removeFromCart, removeOrdered,
  selectedItems, setCompanySelected, setQty, toggleItem,
} from "../cart";
import { PROVIDERS, quote, useInstallmentRates } from "../installments";
import PhoneVerifyModal from "../components/PhoneVerifyModal";

const nf = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });
const som = (n) => `${nf.format(n)}\u00A0so‘m`;
const seg = (active) => (active ? "btn btn-brand-white" : "btn btn-ghost");

export default function Cart() {
  const { user } = useAuth();
  const { t } = useLocale();
  const nav = useNavigate();
  const [items, setItems] = useState(() => {
    normalizeSelection();
    return getCart();
  });
  const [error, setError] = useState("");
  // To'lov turi: naqd yoki nasiya (nasiya hisobi mahsulot sahifasidagi kabi, taxminiy).
  const [mode, setMode] = useState("cash");
  const rates = useInstallmentRates();
  const provider = "uzum"; // hozircha faqat Uzum Nasiya
  const [months, setMonths] = useState(3);
  const [busy, setBusy] = useState(false);
  // Google/Telegram orqali kirgan-u hali telefonini tasdiqlamagan
  // foydalanuvchi buyurtma berishga urinsa backend 403 qaytaradi — shu
  // holatda tasdiqlash oynasi ochiladi, tasdiqlangach xuddi shu buyurtma
  // avtomatik qayta yuboriladi.
  const [showPhoneVerify, setShowPhoneVerify] = useState(false);

  useEffect(() => {
    const onChange = () => setItems(getCart());
    window.addEventListener("cart-changed", onChange);
    return () => window.removeEventListener("cart-changed", onChange);
  }, []);

  // Telefon/manzil endi so'ralmaydi — tasdiqlangan profildan
  // (backend `request.user.phone`) va shu yerdagi GPS'dan avtomatik
  // olinadi. Aniqlanmasa ham (ruxsat berilmagan, qo'llab-quvvatlanmaydi)
  // buyurtmani to'xtatmaymiz — koordinatasiz yuboriladi.
  const getLocation = () =>
    new Promise((resolve) => {
      if (!navigator.geolocation) {
        resolve({ latitude: null, longitude: null });
        return;
      }
      navigator.geolocation.getCurrentPosition(
        (pos) => resolve({ latitude: pos.coords.latitude, longitude: pos.coords.longitude }),
        () => resolve({ latitude: null, longitude: null }),
        { timeout: 5000 }
      );
    });

  const placeOrders = async () => {
    const { latitude, longitude } = await getLocation();
    // Buyurtma BITTA firmadan, faqat belgilangan mahsulotlar; qolganlari savatda qoladi.
    const picked = selectedItems(getCart());
    if (!picked.length) throw new Error(t("cart_pick_something"));
    await api("/orders/", {
      method: "POST",
      body: {
        latitude,
        longitude,
        items: picked.map((i) => ({
          variant: i.variantId,
          width: i.width,
          height: i.height,
          depth: i.depth,
          quantity: i.qty,
          is_custom_size: !!i.isCustomSize,
        })),
        ...(mode === "installment"
          ? { payment_method: "installment", installment_provider: provider, installment_months: months }
          : {}),
      },
    });
    removeOrdered(picked);
    nav(getCart().length ? "/cart" : "/orders");
  };

  const checkout = async (e) => {
    e.preventDefault();
    if (!user) {
      nav("/login");
      return;
    }
    setError("");
    setBusy(true);
    try {
      await placeOrders();
    } catch (err) {
      if (err.status === 403 && err.body?.detail?.includes("tasdiqlang")) {
        setShowPhoneVerify(true);
      } else {
        setError(err.message);
      }
    } finally {
      setBusy(false);
    }
  };

  const afterPhoneVerified = async () => {
    setShowPhoneVerify(false);
    setError("");
    setBusy(true);
    try {
      await placeOrders();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  if (items.length === 0)
    return (
      <div className="mx-auto max-w-3xl px-4 py-16 text-center">
        <ShoppingBag className="mx-auto mb-2" size={40} style={{ color: "var(--muted)" }} />
        <h1 className="mb-2 text-xl font-bold">{t("cart_empty_title")}</h1>
        <p className="mb-4 text-sm" style={{ color: "var(--muted)" }}>
          {t("cart_empty_subtitle")}
        </p>
        <Link to="/" className="btn btn-brand">{t("nav_catalog")}</Link>
      </div>
    );

  const picked = selectedItems(items);
  const pickedTotal = picked.reduce((sum, i) => sum + itemSubtotal(i), 0);
  const pickedCount = picked.reduce((sum, i) => sum + i.qty, 0);
  const hasCustom = picked.some((i) => i.isCustomSize);
  const groups = [];
  items.forEach((it, idx) => {
    let g = groups.find((x) => x.companyId === it.companyId);
    if (!g) groups.push((g = { companyId: it.companyId, name: it.companyName, rows: [] }));
    g.rows.push({ it, idx });
  });
  const uzum = rates.providers?.uzum;
  const installmentOn = !!uzum?.available;
  const term = uzum?.terms?.[months] || uzum?.terms?.[Object.keys(uzum?.terms || {})[0]];
  const termMonths = uzum?.terms?.[months] ? months : Number(Object.keys(uzum?.terms || {})[0] || 3);
  const q = term && pickedTotal > 0 ? quote(pickedTotal, term, termMonths) : null;
  const canSubmit = picked.length > 0 && !(mode === "installment" && (!installmentOn || hasCustom));

  return (
    <div className="page-wide mx-auto px-4 py-8">
      <h1 className="mb-2 text-2xl font-bold">{t("cart_title")}</h1>
      {groups.length > 1 && (
        <p className="mb-4 text-sm" style={{ color: "var(--muted)" }}>{t("cart_one_firm_note")}</p>
      )}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="flex flex-col gap-5 lg:col-span-2">
          {groups.map((g) => {
            const first = g.rows[0].it;
            const locked = !canSelect(items, first);
            const sel = g.rows.filter((r) => isSelected(r.it));
            const all = sel.length === g.rows.length;
            const sub = sel.reduce((sum, r) => sum + itemSubtotal(r.it), 0);
            return (
              <section key={g.companyId} aria-label={g.name} style={{ opacity: locked ? 0.5 : 1 }}>
                <div className="mb-2 flex items-center gap-3">
                  <input
                    type="checkbox"
                    className="h-5 w-5 accent-[var(--brand-cta-bg)]"
                    checked={all}
                    ref={(el) => el && (el.indeterminate = sel.length > 0 && !all)}
                    disabled={locked}
                    title={t("cart_select_firm")}
                    aria-label={`${g.name}: ${t("cart_select_firm")}`}
                    onChange={() => setCompanySelected(g.companyId, !all)}
                  />
                  <span className="font-semibold">{g.name}</span>
                  <span className="ml-auto text-sm" style={{ color: "var(--muted)" }}>
                    {locked ? t("cart_other_firm_locked") : som(sub)}
                  </span>
                </div>
                <div className="flex flex-col gap-3">
                  {g.rows.map(({ it: i, idx }) => (
                    <div
                      key={idx}
                      className="card flex flex-wrap items-center gap-4 p-4"
                      style={{ borderColor: isSelected(i) ? "var(--brand-cta-bg)" : undefined, pointerEvents: locked ? "none" : undefined }}
                    >
                      <input
                        type="checkbox"
                        className="h-5 w-5 accent-[var(--brand-cta-bg)]"
                        checked={isSelected(i)}
                        disabled={locked}
                        aria-label={`${i.productName}: buyurtmaga qo‘shish`}
                        onChange={() => toggleItem(idx)}
                      />
                      {i.image ? (
                        <img src={i.image} alt="" className="h-16 w-16 rounded-xl object-cover" />
                      ) : (
                        <div className="flex h-16 w-16 items-center justify-center rounded-xl" style={{ background: "color-mix(in srgb, var(--primary) 25%, transparent)" }}>
                          <Sofa size={22} />
                        </div>
                      )}
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-1.5">
                          <span className="font-semibold">{i.productName}</span>
                          {i.discountPercent > 0 && (
                            <span className="badge" style={{ background: "var(--accent)", color: "var(--on-accent)" }}>-{i.discountPercent}%</span>
                          )}
                          {i.isCustomSize && <span className="badge badge-off">Narx keyinroq</span>}
                        </div>
                        <div className="text-xs" style={{ color: "var(--muted)" }}>
                          {i.variantName}{i.isCustomSize && ` · ${i.width}×${i.height}×${i.depth} m`}
                        </div>
                      </div>
                      <input className="input !w-20" type="number" min="1" value={i.qty} onChange={(e) => setQty(idx, parseInt(e.target.value) || 1)} />
                      <div className="w-32 text-right">
                        {i.m3OriginalPrice > 0 && (
                          <div className="text-xs line-through" style={{ color: "var(--muted)" }}>
                            {Math.round(i.m3OriginalPrice * i.width * i.height * i.depth * i.qty).toLocaleString()} so'm
                          </div>
                        )}
                        <div className="font-bold">{i.isCustomSize ? "—" : `${itemSubtotal(i).toLocaleString()} so'm`}</div>
                      </div>
                      <button className="btn-danger !px-3 !py-1.5 text-xs" onClick={() => removeFromCart(idx)} aria-label="O‘chirish">
                        <X size={14} />
                      </button>
                    </div>
                  ))}
                </div>
              </section>
            );
          })}
        </div>

        <form className="card flex h-fit flex-col gap-4 p-6 lg:sticky lg:top-20" onSubmit={checkout}>
          <div className="grid grid-cols-2 gap-2" role="group" aria-label="To‘lov turi">
            <button type="button" className={seg(mode === "cash")} onClick={() => setMode("cash")}>{t("cart_pay_cash")}</button>
            <button type="button" className={seg(mode === "installment")} disabled={!installmentOn} onClick={() => setMode("installment")}>
              {t("cart_pay_installment")}
              {!installmentOn && <span className="block text-[11px] font-normal opacity-70">{t("cart_installment_soon")}</span>}
            </button>
          </div>

          {mode === "installment" && (
            <div className="flex flex-col gap-3">
              <div className="flex flex-wrap gap-2">
                {Object.keys(uzum?.terms || {}).map((m) => (
                  <button key={m} type="button" className={seg(Number(m) === termMonths)} onClick={() => setMonths(Number(m))}>
                    {m} {t("cart_months")}
                  </button>
                ))}
              </div>
              {q && (
                <div className="rounded-xl p-3 text-sm" style={{ background: "var(--surface-muted)" }}>
                  <div className="flex items-center gap-2 font-semibold">
                    <img src={PROVIDERS.uzum.logo} alt="" className="h-5" /> {PROVIDERS.uzum.name}
                  </div>
                  <div className="mt-1">{som(q.total)} · {som(q.monthly)} × {q.months} {t("cart_months")}</div>
                  <div className="mt-1 text-xs" style={{ color: "var(--muted)" }}>{t("cart_installment_note")}</div>
                </div>
              )}
              {hasCustom && <div className="error">Narxi kelishiladigan mahsulot nasiyaga berilmaydi</div>}
            </div>
          )}

          <div className="flex items-center justify-between border-t pt-3" style={{ borderColor: "var(--border)" }}>
            <span className="text-sm" style={{ color: "var(--muted)" }}>{t("cart_total")} ({pickedCount})</span>
            <span className="text-xl font-bold">{som(pickedTotal)}</span>
          </div>
          {error && <div className="error">{error}</div>}
          <button className="btn btn-brand-white inline-flex items-center justify-center gap-1.5" type="submit" disabled={busy || (user && !canSubmit)}>
            {busy ? t("cart_submitting") : user ? <><Package size={15} /> {t("cart_submit")}</> : t("common_login")}
          </button>
          {user && picked.length === 0 && <p className="text-xs" style={{ color: "var(--muted)" }}>{t("cart_pick_something")}</p>}
        </form>
      </div>
      {showPhoneVerify && (
        <PhoneVerifyModal
          initialPhone={user?.phone || ""}
          onVerified={afterPhoneVerified}
          onClose={() => setShowPhoneVerify(false)}
        />
      )}
    </div>
  );
}
