import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { MapPin, Star, AtSign, Send, Link as LinkIcon, Globe, Truck } from "lucide-react";
import { api } from "../api";
import { coordsParams, requestCoords } from "../location";
import { useAuth } from "../auth";
import { useLocale } from "../locale";
import CompanyBadge from "../components/CompanyBadge";
import VerifiedCheck from "../components/VerifiedCheck";
import ShopMap from "../components/ShopMap";
import { InfoDialog, CopyButton, InfoRow, deliveryInfo, ShopProductCard, ServiceAreas } from "../components/ShopParts";

const SOCIAL_LINKS = [
  { key: "instagram_url", icon: AtSign, label: "Instagram" },
  { key: "telegram_url", icon: Send, label: "Telegram" },
  { key: "facebook_url", icon: LinkIcon, label: "Facebook" },
  { key: "website_url", icon: Globe, labelKey: "shop_social_website" },
];

function StarRow({ count }) {
  return (
    <span className="inline-flex items-center gap-0.5" style={{ color: "#f5b301" }}>
      {Array.from({ length: count }).map((_, i) => (
        <Star key={i} size={13} fill="currentColor" />
      ))}
    </span>
  );
}

export default function Shop() {
  const { slug } = useParams();
  const { user } = useAuth();
  const { t } = useLocale();
  const [company, setCompany] = useState(null);
  const [products, setProducts] = useState(null);
  const [loadError, setLoadError] = useState(false);
  const [dialog, setDialog] = useState(null);
  const [descOpen, setDescOpen] = useState(false);
  const [sort, setSort] = useState("default");
  const [cat, setCat] = useState("");
  const [reviews, setReviews] = useState([]);
  const [error, setError] = useState("");
  const [rating, setRating] = useState(5);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [reviewMsg, setReviewMsg] = useState("");

  // Firma xizmat radiusi serverda joylashuv bo'yicha tekshiriladi. Saralash butun natijaga
  // qo'llanishi uchun barcha sahifalar yuklanadi (do'konda mahsulotlar soni kichik).
  const loadProducts = () => {
    setLoadError(false);
    return requestCoords()
      .then(async (c) => {
        let url = `/products/?company=${slug}${coordsParams(c, "&")}`;
        const all = [];
        for (let i = 0; url && i < 10; i += 1) {
          const d = await api(url);
          all.push(...(d.results || []));
          url = d.next;
        }
        setProducts(all);
      })
      .catch(() => setLoadError(true));
  };

  useEffect(() => {
    setProducts(null);
    api(`/companies/${slug}/`)
      .then(setCompany)
      .catch((e) => setError(e.message));
    loadProducts();
    api(`/reviews/?company=${slug}`)
      .then((d) => setReviews(d.results || []))
      .catch(() => {});
  }, [slug]);

  const submitReview = async (e) => {
    e.preventDefault();
    setReviewMsg("");
    setBusy(true);
    try {
      await api("/reviews/", { method: "POST", body: { company: company.id, rating, comment } });
      setReviewMsg(t("shop_review_thanks"));
      setComment("");
      const [c, r] = await Promise.all([
        api(`/companies/${slug}/`),
        api(`/reviews/?company=${slug}`),
      ]);
      setCompany(c);
      setReviews(r.results || []);
    } catch (e) {
      setReviewMsg(e.message);
    } finally {
      setBusy(false);
    }
  };

  const categories = Array.from(
    new Map((products || []).filter((p) => p.category_slug).map((p) => [p.category_slug, p.category_name])).entries()
  );
  const minPrice = (p) => {
    const xs = (p.variants || []).map((v) => Number(v.pricing?.final_price)).filter((n) => n > 0);
    return xs.length ? Math.min(...xs) : null;
  };
  let shown = (products || []).filter((p) => !cat || p.category_slug === cat);
  if (sort !== "default") {
    shown = [...shown].sort((a, b) => {
      const x = minPrice(a), y = minPrice(b);
      if (x === null) return 1;
      if (y === null) return -1;
      return sort === "price_asc" ? x - y : y - x;
    });
  }
  const delivery = deliveryInfo(company?.delivery);

  if (error && !company)
    return (
      <div className="mx-auto max-w-7xl px-4 py-6 lg:px-8 lg:py-8">
        <div className="error">{error}</div>
      </div>
    );
  if (!company)
    return (
      <div className="mx-auto max-w-7xl px-4 py-6 lg:px-8 lg:py-8" style={{ color: "var(--muted)" }}>
        {t("product_loading")}
      </div>
    );

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 lg:px-8 lg:py-8">
      {/* Muqova + profil */}
      <div className="mb-6 overflow-hidden rounded-3xl" style={{ background: "#fff", border: "1px solid var(--border)" }}>
        <div
          className="h-24 sm:h-32 lg:h-36"
          style={{
            background:
              "radial-gradient(circle at 20% 120%, rgba(255,255,255,.12) 0 18%, transparent 19%), radial-gradient(circle at 85% -20%, rgba(255,255,255,.10) 0 22%, transparent 23%), linear-gradient(135deg,#0D4B33,#0f3527)",
          }}
        />
        <div className="px-4 pb-5 sm:px-6">
          <div className="-mt-10 flex items-end gap-4 sm:-mt-12">
            {company.logo_url ? (
              <img src={company.logo_url} alt={company.name} className="h-[72px] w-[72px] shrink-0 rounded-2xl object-cover sm:h-24 sm:w-24" style={{ border: "4px solid #fff", background: "#fff" }} />
            ) : (
              <div
                className="flex h-[72px] w-[72px] shrink-0 items-center justify-center rounded-2xl text-2xl font-bold sm:h-24 sm:w-24"
                style={{ border: "4px solid #fff", background: "#DFF1E4", color: "#0D4B33" }}
                aria-hidden="true"
              >
                {(company.name || "?").trim().slice(0, 2).toUpperCase()}
              </div>
            )}
          </div>
          <div className="mt-3 flex min-w-0 flex-wrap items-center gap-2">
            <h1 className="min-w-0 text-[22px] font-bold sm:text-[28px]" style={{ overflowWrap: "anywhere", color: "#10291F" }}>
              {company.name}
            </h1>
            {company.is_verified && (
              <button type="button" aria-label="Tasdiqlangan sotuvchi" onClick={() => setDialog("verified")}>
                <VerifiedCheck verified size={22} />
              </button>
            )}
            {company.tier?.key !== "new" && <CompanyBadge tier={company.tier} />}
          </div>
          <p className="mt-1 text-sm" style={{ color: "#506359" }}>
            {(company.is_new_seller ?? !company.tier?.review_count) ? (
              "Yangi sotuvchi"
            ) : (
              <span className="inline-flex items-center gap-1">
                <Star size={14} fill="#f5b301" color="#f5b301" /> {company.tier?.rating} · {company.tier?.review_count} ta sharh
              </span>
            )}
          </p>
          {company.description && (
            <div className="mt-3 max-w-2xl text-sm" style={{ color: "#10291F" }}>
              <p className={descOpen ? "" : "line-clamp-3 lg:line-clamp-4"} style={{ overflowWrap: "anywhere" }}>{company.description}</p>
              {company.description.length > 140 && (
                <button type="button" className="mt-1 font-semibold underline" onClick={() => setDescOpen(!descOpen)}>
                  {descOpen ? "Yig‘ish" : "Batafsil"}
                </button>
              )}
            </div>
          )}

          <div className="mt-4 grid grid-cols-2 gap-2 text-center">
            {[
              [company.product_count, "Mahsulot"],
              [company.joined_year, "Vida’ga qo‘shilgan yil"],
            ]
              .filter(([v]) => v !== null && v !== undefined && v !== "")
              .map(([v, l]) => (
                <div key={l} className="min-w-0 flex-1 rounded-2xl px-2 py-3" style={{ background: "#EEF3F0" }}>
                  <div className="text-lg font-bold" style={{ color: "#0D4B33", overflowWrap: "anywhere" }}>{v}</div>
                  <div className="text-xs" style={{ color: "#506359" }}>{l}</div>
                </div>
              ))}
          </div>

          <ServiceAreas areas={company.service_areas?.length ? company.service_areas : company.viloyat_display ? [company.viloyat_display] : []} />

          <div className="mt-3 divide-y" style={{ borderColor: "var(--border)" }}>
            {company.public_address && (
              <InfoRow icon={MapPin} label="Do‘kon manzili" onClick={() => setDialog("address")}>
                {company.public_address.short}
              </InfoRow>
            )}
            {company.public_address?.coordinates && (
              <ShopMap lat={company.public_address.coordinates.lat} lng={company.public_address.coordinates.lng} label={`${company.name} joylashuvi`} />
            )}
            {delivery.detail ? (
              <InfoRow icon={Truck} label="Yetkazib berish" onClick={() => setDialog("delivery")}>
                {delivery.text}
              </InfoRow>
            ) : (
              <div className="flex items-center gap-2" style={{ minHeight: 48 }}>
                <Truck size={20} />
                <span>
                  <span className="block text-xs" style={{ color: "#506359" }}>Yetkazib berish</span>
                  <span className="block text-sm">{delivery.text}</span>
                </span>
              </div>
            )}
          </div>

          {SOCIAL_LINKS.some(({ key }) => company[key]) && (
            <div className="mt-2 flex items-center gap-2">
              {SOCIAL_LINKS.filter(({ key }) => company[key]).map(({ key, icon: Icon, label, labelKey }) => (
                <a
                  key={key}
                  href={company[key]}
                  target="_blank"
                  rel="noopener noreferrer"
                  title={label || t(labelKey)}
                  aria-label={label || t(labelKey)}
                  className="flex h-10 w-10 items-center justify-center rounded-full transition hover:opacity-80"
                  style={{ background: "#EEF3F0" }}
                >
                  <Icon size={16} />
                </a>
              ))}
            </div>
          )}
        </div>
      </div>

      {dialog === "verified" && (
        <InfoDialog title="Tasdiqlangan sotuvchi" onClose={() => setDialog(null)}>
          Vida ushbu sotuvchining ro‘yxatdan o‘tganlik hujjatlarini tekshirgan. Belgi mahsulot sifati yoki nasiya kafolatini anglatmaydi.
        </InfoDialog>
      )}
      {dialog === "address" && company.public_address && (
        <InfoDialog title="Do‘kon manzili" onClose={() => setDialog(null)} actions={<CopyButton text={company.public_address.full} />}>
          {company.public_address.full}
        </InfoDialog>
      )}
      {dialog === "delivery" && (
        <InfoDialog title="Yetkazib berish" onClose={() => setDialog(null)}>
          <p>{delivery.text}</p>
          <p className="mt-2" style={{ color: "#506359" }}>Aniq narx va muddat buyurtma vaqtida manzilingizga qarab tasdiqlanadi.</p>
        </InfoDialog>
      )}

      {/* Mahsulotlar */}
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">
          {t("shop_products")} <span style={{ color: "#506359" }}>({shown.length})</span>
        </h2>
        <select
          aria-label="Saralash"
          className="rounded-xl border px-3 py-2 text-sm"
          value={sort}
          onChange={(e) => setSort(e.target.value)}
        >
          <option value="default">Odatiy</option>
          <option value="price_asc">Avval arzonlari</option>
          <option value="price_desc">Avval qimmatlari</option>
        </select>
      </div>
      {categories.length > 1 && (
        <div className="mb-4 flex gap-2 overflow-x-auto pb-1">
          {[["", "Barchasi"], ...categories].map(([slugKey, name]) => (
            <button
              key={slugKey || "all"}
              type="button"
              onClick={() => setCat(slugKey)}
              className="shrink-0 rounded-full px-4 py-2 text-sm font-semibold"
              style={{ minHeight: 44, background: cat === slugKey ? "#0D4B33" : "#fff", color: cat === slugKey ? "#fff" : "#10291F", border: "1px solid var(--border)" }}
            >
              {name}
            </button>
          ))}
        </div>
      )}
      {loadError ? (
        <p className="mb-8 text-sm">
          Mahsulotlarni yuklab bo‘lmadi.{" "}
          <button type="button" className="font-semibold underline" onClick={loadProducts}>Qayta urinish</button>
        </p>
      ) : products === null ? (
        <div className="mb-10 grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5" aria-busy="true">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="aspect-[3/4] animate-pulse rounded-2xl" style={{ background: "#e7e8e3" }} />
          ))}
        </div>
      ) : products.length === 0 ? (
        <p className="mb-8 text-sm" style={{ color: "var(--muted)" }}>Bu do‘konda hozircha mahsulot yo‘q</p>
      ) : shown.length === 0 ? (
        <p className="mb-8 text-sm">
          Mos mahsulot topilmadi.{" "}
          <button type="button" className="font-semibold underline" onClick={() => setCat("")}>Filtrni tozalash</button>
        </p>
      ) : (
        <div className="mb-10 grid grid-cols-2 gap-3 md:grid-cols-3 md:gap-4 lg:grid-cols-4 xl:grid-cols-5">
          {shown.map((p) => (
            <ShopProductCard key={p.id} p={p} />
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-2">
        <div>
          <h2 className="mb-4 text-lg font-semibold">{t("shop_reviews_prefix")}{reviews.length}{t("shop_reviews_suffix")}</h2>
          {reviews.length === 0 ? (
            <p className="text-sm" style={{ color: "var(--muted)" }}>{t("shop_no_reviews")}</p>
          ) : (
            <div className="flex flex-col gap-3">
              {reviews.map((r) => (
                <div key={r.id} className="card p-4">
                  <div className="mb-1 flex items-center justify-between">
                    <span className="text-sm font-medium">{r.customer_name || t("shop_anonymous_customer")}</span>
                    <StarRow count={r.rating} />
                  </div>
                  {r.comment && <p className="text-sm" style={{ color: "var(--muted)" }}>{r.comment}</p>}
                </div>
              ))}
            </div>
          )}
        </div>

        {user && company.can_review && (
          <div className="card h-fit p-6">
            <h2 className="mb-3 text-lg font-semibold">{t("shop_leave_review")}</h2>
            <form onSubmit={submitReview} className="flex flex-col gap-3">
              <div>
                <label className="label">{t("shop_rating_label")}</label>
                <select className="input" value={rating} onChange={(e) => setRating(Number(e.target.value))}>
                  {[5, 4, 3, 2, 1].map((n) => (
                    <option key={n} value={n}>{n}{t("shop_star_suffix")}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="label">{t("shop_comment_label")}</label>
                <textarea className="input" rows={3} value={comment} onChange={(e) => setComment(e.target.value)} />
              </div>
              {reviewMsg && <div className="text-sm" style={{ color: "var(--secondary)" }}>{reviewMsg}</div>}
              <button className="btn btn-brand" disabled={busy} type="submit">
                {busy ? t("shop_review_submitting") : t("shop_leave_review")}
              </button>
            </form>
          </div>
        )}
        {user && !company.can_review && (
          <div className="card h-fit p-6">
            <p className="text-xs" style={{ color: "var(--muted)" }}>
              {t("shop_review_locked")}
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
