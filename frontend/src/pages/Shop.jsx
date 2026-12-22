import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Factory, Sofa, MapPin, Star, AtSign, Send, Link as LinkIcon, Globe, PackageCheck } from "lucide-react";
import { api } from "../api";
import { coordsParams, requestCoords } from "../location";
import { useAuth } from "../auth";
import { useLocale } from "../locale";
import CompanyBadge from "../components/CompanyBadge";
import VerifiedCheck from "../components/VerifiedCheck";
import { SellerFacts } from "../components/SellerCard";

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
  const [products, setProducts] = useState([]);
  const [reviews, setReviews] = useState([]);
  const [error, setError] = useState("");
  const [rating, setRating] = useState(5);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [reviewMsg, setReviewMsg] = useState("");

  useEffect(() => {
    api(`/companies/${slug}/`)
      .then(setCompany)
      .catch((e) => setError(e.message));
    // Firma xizmat radiusi serverda joylashuv bo'yicha tekshiriladi.
    requestCoords()
      .then((c) => api(`/products/?company=${slug}${coordsParams(c, "&")}`))
      .then((d) => setProducts(d.results || []))
      .catch(() => {});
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
      {/* Do'kon banneri */}
      <div
        className="mb-8 flex flex-col gap-4 rounded-2xl p-8 sm:flex-row sm:items-center"
        style={{
          background: "var(--brand-surface)",
          border: "1px solid var(--border)",
          color: "var(--brand-surface-text)",
        }}
      >
        {company.logo_url ? (
          <img src={company.logo_url} alt={company.name} className="h-20 w-20 rounded-2xl object-cover" />
        ) : (
          <div
            className="flex h-20 w-20 items-center justify-center rounded-2xl"
            style={{ background: "color-mix(in srgb, var(--brand-surface-text) 15%, transparent)" }}
          >
            <Factory size={32} />
          </div>
        )}
        <div>
          <div className="mb-1 flex flex-wrap items-center gap-2">
            <h1 className="inline-flex items-center gap-2 text-2xl font-bold">
              {company.name}
              <VerifiedCheck verified={company.is_verified} size={22} />
            </h1>
            <CompanyBadge tier={company.tier} />
          </div>
          {company.description && <p className="max-w-xl text-sm opacity-80">{company.description}</p>}
          <div className="mt-3">
            <SellerFacts company={company} productCount={products.length} onDark />
          </div>
          {(company.address || (company.latitude && company.longitude)) && (
            <p className="mt-1 flex items-center gap-1 text-xs opacity-70">
              <MapPin size={12} /> {company.address}
              {company.latitude && company.longitude && (
                <a
                  href={`https://www.google.com/maps?q=${company.latitude},${company.longitude}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="ml-1 underline"
                >
                  {t("shop_view_on_map")}
                </a>
              )}
            </p>
          )}
          {SOCIAL_LINKS.some(({ key }) => company[key]) && (
            <div className="mt-2 flex items-center gap-2">
              {SOCIAL_LINKS.filter(({ key }) => company[key]).map(({ key, icon: Icon, label, labelKey }) => (
                <a
                  key={key}
                  href={company[key]}
                  target="_blank"
                  rel="noopener noreferrer"
                  title={label || t(labelKey)}
                  className="flex h-8 w-8 items-center justify-center rounded-full transition hover:opacity-80"
                  style={{ background: "color-mix(in srgb, var(--brand-surface-text) 15%, transparent)" }}
                >
                  <Icon size={15} />
                </a>
              ))}
            </div>
          )}
        </div>
      </div>

      <h2 className="mb-4 text-lg font-semibold">{t("shop_products")}</h2>
      {products.length === 0 ? (
        <p className="mb-8 text-sm" style={{ color: "var(--muted)" }}>{t("shop_no_products")}</p>
      ) : (
        <div className="mb-10 grid grid-cols-1 gap-5 sm:grid-cols-2 md:grid-cols-3 xl:grid-cols-4">
          {products.map((p) => (
            <Link
              to={`/products/${p.id}`}
              key={p.id}
              className="card group overflow-hidden transition hover:-translate-y-1 hover:shadow-lg"
            >
              <div className="relative">
                {(p.image_url || p.images?.[0]?.image_url) ? (
                  <img src={p.image_url || p.images[0].image_url} alt={p.name_uz} className="h-40 w-full object-cover transition group-hover:scale-105" />
                ) : (
                  <div
                    className="flex h-40 w-full items-center justify-center"
                    style={{ background: "color-mix(in srgb, var(--primary) 25%, transparent)" }}
                  >
                    <Sofa size={28} />
                  </div>
                )}
                {Number(p.available_quantity) > 0 && (
                  <span
                    className="absolute bottom-2 left-2 inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-bold text-white shadow"
                    style={{ background: "var(--success)" }}
                  >
                    <PackageCheck size={13} /> {p.available_quantity}{t("product_stock_available_suffix")}
                  </span>
                )}
              </div>
              <div className="p-3">
                <span className="text-sm font-semibold">{p.name_uz}</span>
              </div>
            </Link>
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
