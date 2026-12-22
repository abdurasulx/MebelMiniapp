import { useState } from "react";
import { Link } from "react-router-dom";
import { ChevronRight, Copy, Sofa, Check } from "lucide-react";
import DimensionBadge from "./DimensionBadge";
import InfoDialog from "./InfoDialog";

export { InfoDialog };

const som = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });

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
        {label && <span className="block text-xs" style={{ color: "#506359" }}>{label}</span>}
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
      <div className="relative">
        {p.dimension_badge && (
          <div className="absolute left-2 top-2 z-10">
            <DimensionBadge badge={p.dimension_badge} accuracy={p.accuracy_percent} compact />
          </div>
        )}
        {img ? (
          <img src={img} alt={p.name_uz} loading="lazy" className="aspect-square w-full rounded-xl object-contain p-2" style={{ background: "#fff" }} />
        ) : (
          <div className="flex aspect-square w-full items-center justify-center rounded-xl" style={{ background: "#EEF3F0", color: "#506359" }}>
            <Sofa size={36} />
          </div>
        )}
      </div>
      <div className="flex flex-1 flex-col gap-1 px-1 pb-1 pt-2">
        <span className="line-clamp-2 text-[15px] font-semibold leading-snug">{p.name_uz}</span>
        {(p.color_tag || dims || multi) && (
          <span className="text-xs" style={{ color: "#506359", overflowWrap: "anywhere" }}>
            {[p.color_tag, dims ? `${dims.join(" × ")} sm` : multi ? "Bir nechta o‘lcham" : null].filter(Boolean).join(" · ")}
          </span>
        )}
        <span className={`mt-auto pt-1 font-bold ${best ? "text-[17px]" : "text-sm"}`} style={{ color: "#0D4B33" }}>
          {best ? `${som.format(best.price)} so‘m${varied ? "dan" : ""}` : "Narx mavjud emas"}
        </span>
      </div>
    </Link>
  );
}


/// Xizmat hududi: bir tekis 3 ustunli katak. 3 tagacha — hammasi; ko'p bo'lsa dastlabki 2 ta + "+N" (bir qatorda 3 katak);
/// "+N" bosilsa hammasi 3 ustunli setkada (masalan 12 ta — 3 × 4) ochiladi.
export function ServiceAreas({ areas }) {
  const [open, setOpen] = useState(false);
  if (!areas?.length) return null;
  const collapsible = areas.length > 3;
  const shown = !collapsible || open ? areas : areas.slice(0, 2);
  const hidden = areas.length - 2;
  return (
    <div className="mt-3">
      <div className="mb-1 text-xs font-medium" style={{ color: "#506359" }}>Xizmat hududi</div>
      <div className="grid grid-cols-3 gap-2" role="list">
        {shown.map((a) => (
          <div key={a} role="listitem" className="flex min-h-[44px] items-center justify-center rounded-2xl px-2 py-2 text-center text-sm font-semibold" style={{ background: "#EEF3F0", color: "#0D4B33", overflowWrap: "anywhere" }}>
            {a}
          </div>
        ))}
        {collapsible && !open && (
          <button
            type="button"
            aria-expanded="false"
            aria-label={`Yana ${hidden} ta hududni ko‘rsatish`}
            onClick={() => setOpen(true)}
            className="flex min-h-[44px] items-center justify-center rounded-2xl px-2 py-2 text-sm font-bold text-white"
            style={{ background: "#0D4B33" }}
          >
            +{hidden}
          </button>
        )}
      </div>
      {collapsible && open && (
        <button type="button" aria-expanded="true" onClick={() => setOpen(false)} className="mt-2 text-xs font-semibold underline" style={{ color: "#506359" }}>
          Yig‘ish
        </button>
      )}
    </div>
  );
}
