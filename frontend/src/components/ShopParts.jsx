import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronRight, Copy, Sofa, X, Check } from "lucide-react";

const som = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });

/** Pastdan (mobil) / markazda (keng ekran) ochiladigan oyna. Escape yopadi, fokus qaytariladi. */
export function InfoDialog({ title, onClose, children, actions }) {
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
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 sm:items-center sm:p-4" onClick={onClose}>
      <div
        ref={ref}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="flex max-h-[85vh] w-full max-w-md flex-col gap-3 overflow-auto rounded-t-3xl bg-white p-5 outline-none sm:rounded-3xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-lg font-bold">{title}</h3>
          <button type="button" aria-label="Yopish" onClick={onClose} className="p-2">
            <X size={18} />
          </button>
        </div>
        <div className="text-sm" style={{ overflowWrap: "anywhere" }}>{children}</div>
        <div className="flex flex-wrap gap-2">
          {actions}
          <button type="button" className="btn btn-brand" onClick={onClose}>
            Tushunarli
          </button>
        </div>
      </div>
    </div>
  );
}

export function CopyButton({ text }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      className="btn inline-flex items-center gap-1"
      onClick={() => navigator.clipboard?.writeText(text).then(() => setDone(true))}
    >
      {done ? <Check size={14} /> : <Copy size={14} />} {done ? "Manzil nusxalandi" : "Nusxalash"}
    </button>
  );
}

/** Butun qator bosiladi; uzun matn mavjud kenglikka moslashadi (ikki qator, overflow yo'q). */
export function InfoRow({ icon: Icon, label, children, onClick }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="grid w-full items-center gap-2 text-left"
      style={{ gridTemplateColumns: "auto minmax(0,1fr) auto", minHeight: 48 }}
    >
      <Icon size={20} />
      <span className="min-w-0">
        {label && <span className="block text-xs" style={{ color: "#53655C" }}>{label}</span>}
        <span
          className="block text-sm"
          style={{
            overflowWrap: "anywhere",
            display: "-webkit-box",
            WebkitBoxOrient: "vertical",
            WebkitLineClamp: 2,
            overflow: "hidden",
          }}
        >
          {children}
        </span>
      </span>
      <ChevronRight size={18} />
    </button>
  );
}

export function deliveryInfo(d) {
  if (!d) return { text: "Yetkazib berish kelishuv asosida", detail: false };
  const days = d.min_days === d.max_days ? `${d.min_days} kun` : `${d.min_days}–${d.max_days} kun`;
  const hasDays = d.min_days != null && d.max_days != null;
  if (d.free) return { text: hasDays ? `Bepul yetkazib berish · ${days}` : "Bepul yetkazib berish", detail: true };
  const price = Number(d.price);
  if (!price) return { text: "Yetkazib berish kelishuv asosida", detail: false };
  return { text: `${som.format(price)} so‘m${hasDays ? ` · ${days}` : ""}`, detail: true };
}

function dimsOf(v) {
  const dims = [v?.width, v?.height, v?.depth].map((x) => Math.round(Number(x) * 100));
  return dims.every((n) => n > 1) ? dims : null;
}

/** Mahsulot kartasi: narx va o'lcham BIR XIL (eng arzon) variantdan; variantlar o'lchami farq qilsa "Bir nechta o'lcham". */
export function ShopProductCard({ p }) {
  const vs = (p.variants || []).filter((v) => !v.is_deleted);
  const priced = vs.map((v) => ({ v, price: Number(v.pricing?.final_price) })).filter((x) => x.price > 0);
  priced.sort((a, b) => a.price - b.price);
  const best = priced[0];
  const varied = priced.length > 1 && priced.some((x) => x.price !== best.price);
  const dimKeys = new Set(vs.map((v) => (dimsOf(v) || []).join("x")));
  const dims = best && dimKeys.size === 1 ? dimsOf(best.v) : null;
  const multi = dimKeys.size > 1;
  const img = p.image_url || p.images?.[0]?.image_url;
  return (
    <Link
      to={`/products/${p.id}`}
      className="card group flex min-w-0 flex-col overflow-hidden p-2 transition hover:-translate-y-0.5 hover:shadow-lg"
      style={{ borderRadius: 18 }}
    >
      {img ? (
        <img src={img} alt={p.name_uz} loading="lazy" className="aspect-square w-full rounded-xl object-contain p-2" style={{ background: "#fff" }} />
      ) : (
        <div className="flex aspect-square w-full items-center justify-center rounded-xl" style={{ background: "#F4F5F2", color: "#53655C" }}>
          <Sofa size={36} />
        </div>
      )}
      <div className="flex flex-1 flex-col gap-1 px-1 pb-1 pt-2">
        <span className="line-clamp-2 text-[15px] font-semibold leading-snug">{p.name_uz}</span>
        {(p.color_tag || dims || multi) && (
          <span className="text-xs" style={{ color: "#53655C", overflowWrap: "anywhere" }}>
            {[p.color_tag, dims ? `${dims.join(" × ")} sm` : multi ? "Bir nechta o‘lcham" : null].filter(Boolean).join(" · ")}
          </span>
        )}
        <span className={`mt-auto pt-1 font-bold ${best ? "text-[17px]" : "text-sm"}`} style={{ color: "#174B38" }}>
          {best ? `${som.format(best.price)} so‘m${varied ? "dan" : ""}` : "Narx mavjud emas"}
        </span>
      </div>
    </Link>
  );
}

