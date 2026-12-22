import { Link } from "react-router-dom";
import { ArrowRight, BadgeCheck, CalendarDays, Factory, MapPin, PackageCheck, Star, Truck } from "lucide-react";
import CompanyBadge from "./CompanyBadge";
import VerifiedCheck from "./VerifiedCheck";

const som = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });

function deliveryText(d) {
  if (!d) return "Yetkazish kelishiladi";
  const days = d.min_days === d.max_days ? `${d.min_days} kun` : `${d.min_days}–${d.max_days} kun`;
  return `${d.free ? "Yetkazish bepul" : `Yetkazish ${som.format(d.price)} so‘m`} · ${days}`;
}

/** Sotuvchi haqida qisqa, ishonch uyg'otuvchi faktlar (hammasi ommaviy API'dan). */
export function SellerFacts({ company, productCount, onDark = false }) {
  if (!company) return null;
  const rating = company.tier?.rating;
  const reviews = company.tier?.review_count || 0;
  const since = company.created_at ? new Date(company.created_at).getFullYear() : null;
  const muted = onDark ? "opacity-80" : "";
  const items = [
    rating !== null && rating !== undefined
      ? { icon: Star, text: `${rating} (${reviews} ta sharh)`, accent: "#f5b301" }
      : { icon: Star, text: "Yangi sotuvchi" },
    productCount > 0 && { icon: PackageCheck, text: `${productCount} ta mahsulot` },
    since && { icon: CalendarDays, text: `VIDA\u2019da ${since}-yildan` },
    { icon: Truck, text: deliveryText(company.delivery) },
    company.viloyat_display && { icon: MapPin, text: company.viloyat_display },
  ].filter(Boolean);
  return (
    <ul className={`flex flex-wrap gap-x-4 gap-y-1.5 text-xs ${muted}`}>
      {company.is_verified && (
        <li
          className="inline-flex items-center gap-1 font-semibold"
          style={{ color: "var(--info, #2563eb)" }}
          title="Vida ushbu sotuvchining ro‘yxatdan o‘tganlik hujjatlarini tekshirgan. Belgi mahsulot sifati yoki nasiya kafolatini anglatmaydi."
        >
          <BadgeCheck size={14} /> Vida tekshirgan sotuvchi
        </li>
      )}
      {items.map(({ icon: Icon, text, accent }) => (
        <li key={text} className="inline-flex items-center gap-1">
          <Icon size={13} style={accent ? { color: accent } : undefined} fill={accent ? "currentColor" : "none"} /> {text}
        </li>
      ))}
    </ul>
  );
}

/** Mahsulot sahifasidagi sotuvchi kartasi. `company` hali yuklanmagan bo'lsa `fallback` ko'rsatiladi. */
export default function SellerCard({ company, fallback }) {
  const name = company?.name || fallback.name;
  const slug = company?.slug || fallback.slug;
  return (
    <Link to={`/shop/${slug}`} className="card mb-6 grid gap-3 !p-4 transition hover:shadow-md">
      <div className="flex items-center gap-3">
        {company?.logo_url ? (
          <img src={company.logo_url} alt={name} className="h-12 w-12 shrink-0 rounded-xl object-cover" />
        ) : (
          <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl" style={{ background: "color-mix(in srgb, var(--primary) 25%, transparent)" }}>
            <Factory size={20} />
          </div>
        )}
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1 text-base font-semibold">
              {name}
              <VerifiedCheck verified={company ? company.is_verified : fallback.verified} />
            </span>
            {company?.tier && <CompanyBadge tier={{ ...company.tier, rating: null }} size="sm" />}
          </div>
          <span className="inline-flex items-center gap-0.5 text-xs" style={{ color: "var(--secondary)" }}>
            Do‘konga o‘tish <ArrowRight size={12} />
          </span>
        </div>
      </div>
      <SellerFacts company={company} />
    </Link>
  );
}
