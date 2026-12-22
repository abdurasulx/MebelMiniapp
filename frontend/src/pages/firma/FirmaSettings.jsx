import { useEffect, useState } from "react";
import { Building2, MapPin, AtSign, Send, Link as LinkIcon, Globe } from "lucide-react";
import { api } from "../../api";
import { useAuth } from "../../auth";
import LocationPicker from "../../components/LocationPicker";
import { RegionField, RegionPickerModal } from "../../components/RegionPicker";
import VerificationCard from "../../components/VerificationCard";

export default function FirmaSettings() {
  const { user } = useAuth();
  const [company, setCompany] = useState(null);
  const [loaded, setLoaded] = useState(false);
  const [form, setForm] = useState({
    name: "", phone: "", address: "", description: "", employment_contract_template: "",
    latitude: "", longitude: "", service_radius_km: "", viloyat: "", service_mode: "radius", service_viloyatlar: [],
    instagram_url: "", telegram_url: "", facebook_url: "", website_url: "", map_public: false,
  });
  const [logo, setLogo] = useState(null);
  const [regionModal, setRegionModal] = useState(null); // "home" | "served" | null
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const load = () =>
    api("/users/me/")
      .then((me) =>
        me.company ? api(`/companies/${me.company.slug}/`) : null
      )
      .then((c) => {
        if (c) {
          setCompany(c);
          setForm({
            name: c.name || "",
            phone: c.phone || "",
            address: c.address || "",
            description: c.description || "",
            employment_contract_template: c.employment_contract_template || "",
            latitude: c.latitude ?? "",
            longitude: c.longitude ?? "",
            service_radius_km: c.service_radius_km ?? "",
            viloyat: c.viloyat || "",
            service_mode: c.service_mode || "radius",
            map_public: !!c.map_public,
            service_viloyatlar: c.service_viloyatlar?.length ? c.service_viloyatlar : c.viloyat ? [c.viloyat] : [],
            instagram_url: c.instagram_url || "",
            telegram_url: c.telegram_url || "",
            facebook_url: c.facebook_url || "",
            website_url: c.website_url || "",
          });
        }
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoaded(true));

  useEffect(() => {
    load();
  }, []);

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  const isOwner = user?.role === "company_owner";

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    try {
      const fd = new FormData();
      Object.entries(form).forEach(([k, v]) => {
        // Bo'sh raqamli maydonlarni yubormaymiz — aks holda backend "valid
        // number kerak" deb rad etadi (lat/lng/radius ixtiyoriy).
        if (["latitude", "longitude", "service_radius_km"].includes(k) && v === "") return;
        fd.append(k, k === "service_viloyatlar" ? JSON.stringify(v) : v);
      });
      if (logo) fd.append("logo", logo);
      if (company) {
        await api(`/companies/${company.slug}/`, { method: "PATCH", body: fd, isForm: true });
        setMsg("Saqlandi");
        setLogo(null);
        load();
      } else {
        await api("/companies/", { method: "POST", body: fd, isForm: true });
        setMsg("Kompaniya yaratildi");
        window.location.reload();
      }
      setTimeout(() => setMsg(""), 3000);
    } catch (err) {
      setError(err.message);
    }
  };

  if (!loaded) return <p style={{ color: "var(--muted)" }}>Yuklanmoqda…</p>;

  return (
    <div className="mx-auto flex w-full max-w-xl flex-col gap-4">
      <form className="card flex flex-col gap-4 p-6" onSubmit={submit}>
        <h2 className="inline-flex items-center gap-2 text-base font-semibold">
          <Building2 size={17} /> {company ? "Kompaniya ma'lumotlari" : "Kompaniyangizni yarating"}
        </h2>
        {!isOwner && (
          <div className="error">Faqat kompaniya egasi ma'lumotlarni o'zgartira oladi.</div>
        )}

        <div>
          <label className="label">Logotip</label>
          <div className="flex items-center gap-3">
            {(logo ? URL.createObjectURL(logo) : company?.logo_url) ? (
              <img
                src={logo ? URL.createObjectURL(logo) : company.logo_url}
                alt=""
                className="h-16 w-16 rounded-xl object-cover"
                style={{ border: "1px solid var(--border)" }}
              />
            ) : (
              <div
                className="flex h-16 w-16 items-center justify-center rounded-xl"
                style={{ background: "var(--bg)", border: "1px dashed var(--border)" }}
              >
                <Building2 size={20} style={{ color: "var(--muted)" }} />
              </div>
            )}
            {isOwner && (
              <input
                type="file"
                accept="image/*"
                className="input"
                onChange={(e) => setLogo(e.target.files[0])}
              />
            )}
          </div>
        </div>

        <div>
          <label className="label">Nomi *</label>
          <input className="input" value={form.name} onChange={set("name")} required disabled={!isOwner} />
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label className="label">Telefon</label>
            <input className="input" value={form.phone} onChange={set("phone")} placeholder="+998…" disabled={!isOwner} />
          </div>
        </div>
        <div>
          <label className="label inline-flex items-center gap-1.5">
            <MapPin size={13} /> Manzil va xizmat ko'rsatish hududi
          </label>
          <fieldset disabled={!isOwner} className="m-0 border-0 p-0">
            <LocationPicker
              required={false}
              value={{ address: form.address, latitude: form.latitude, longitude: form.longitude }}
              onChange={(p) => setForm((f) => ({ ...f, ...p }))}
            />
            <div className="mt-3">
              <label className="label">Xizmat rejimi</label>
              <select className="input" value={form.service_mode} onChange={set("service_mode")} disabled={!isOwner}>
                <option value="radius">Radius bo'yicha (nuqtadan N km)</option>
                <option value="viloyat">Viloyat bo'yicha (tanlangan viloyatlar)</option>
              </select>
            </div>
            {form.service_mode === "viloyat" && (
              <div className="mt-3">
                <label className="label">Xizmat ko'rsatadigan viloyatlar</label>
                <RegionField
                  multiple
                  value={form.service_viloyatlar}
                  placeholder="Viloyatni tanlang"
                  onOpen={() => setRegionModal("served")}
                  disabled={!isOwner}
                />
              </div>
            )}
            <RegionPickerModal
              open={regionModal === "served"}
              onClose={() => setRegionModal(null)}
              title="Viloyat"
              multiple
              value={form.service_viloyatlar}
              onChange={(v) => setForm((f) => ({ ...f, service_viloyatlar: v, viloyat: v[0] || "" }))}
            />
            <p className="mb-1.5 mt-3 text-xs" style={{ color: "var(--muted)" }}>
              {form.service_mode === "viloyat"
                ? "Mahsulotlaringiz tanlangan viloyatlardagi hamma foydalanuvchiga ko'rinadi (radius ishlatilmaydi)."
                : "Shu nuqtadan necha km radiusda mijozlarga xizmat qilishingiz — mahsulotlaringiz shu radius ichidagi foydalanuvchilarga ko'rinadi. Bo'sh qoldirilsa, hamma joyda ko'rinadi."}
            </p>
            {form.service_mode !== "viloyat" && (
              <input
                className="input" type="number" min="1" placeholder="Radius (km)"
                value={form.service_radius_km} onChange={set("service_radius_km")}
              />
            )}
          </fieldset>
        </div>

        <label className="flex items-start gap-2 text-sm">
          <input
            type="checkbox" className="mt-1" checked={!!form.map_public} disabled={!isOwner}
            onChange={(e) => setForm({ ...form, map_public: e.target.checked })}
          />
          <span>
            Do'kon joylashuvini sahifamda xaritada ko'rsatish
            <span className="block text-xs" style={{ color: "var(--muted)" }}>
              Yoqilsa xaridorlar do'konning taxminiy joyini (~100 m aniqlikda) ko'radi. Aniq manzil matni alohida ko'rsatiladi.
            </span>
          </span>
        </label>

        <div>
          <label className="label">Tavsif</label>
          <textarea className="input" rows={3} value={form.description} onChange={set("description")} disabled={!isOwner} />
        </div>

        <div>
          <label className="label">Ijtimoiy sahifalar</label>
          <p className="mb-1.5 text-xs" style={{ color: "var(--muted)" }}>
            To'ldirilgan havolalar Do'kon sahifangizda bosiladigan ikonka sifatida ko'rinadi —
            mijozlar mobil ilovadan ham to'g'ridan-to'g'ri o'tib ko'ra oladi.
          </p>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <div className="relative">
              <AtSign size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2" style={{ color: "var(--muted)" }} />
              <input
                className="input !pl-9" type="url" placeholder="https://instagram.com/…"
                value={form.instagram_url} onChange={set("instagram_url")} disabled={!isOwner}
              />
            </div>
            <div className="relative">
              <Send size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2" style={{ color: "var(--muted)" }} />
              <input
                className="input !pl-9" type="url" placeholder="https://t.me/…"
                value={form.telegram_url} onChange={set("telegram_url")} disabled={!isOwner}
              />
            </div>
            <div className="relative">
              <LinkIcon size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2" style={{ color: "var(--muted)" }} />
              <input
                className="input !pl-9" type="url" placeholder="https://facebook.com/…"
                value={form.facebook_url} onChange={set("facebook_url")} disabled={!isOwner}
              />
            </div>
            <div className="relative">
              <Globe size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2" style={{ color: "var(--muted)" }} />
              <input
                className="input !pl-9" type="url" placeholder="https://sizning-sayt.uz"
                value={form.website_url} onChange={set("website_url")} disabled={!isOwner}
              />
            </div>
          </div>
        </div>
        {company && (
          <div>
            <label className="label">Ishga olish shartnomasi matni</label>
            <p className="mb-1.5 text-xs" style={{ color: "var(--muted)" }}>
              Xodimni ishga taklif qilganingizda, u taklifni qabul qilishdan oldin o'z ilovasida
              aynan shu matnni ko'radi.
            </p>
            <textarea
              className="input"
              rows={8}
              value={form.employment_contract_template}
              onChange={set("employment_contract_template")}
              disabled={!isOwner}
              placeholder="Masalan: ish vaqti, maosh to'lash tartibi, sinov muddati va h.k."
            />
          </div>
        )}
        {error && <div className="error">{error}</div>}
        {msg && <span className="badge">{msg}</span>}
        {isOwner && (
          <button className="btn self-start" type="submit">
            {company ? "Saqlash" : "Yaratish"}
          </button>
        )}
      </form>
      {company && isOwner && <VerificationCard company={company} />}
      {company && isOwner && <TariffCard company={company} onChanged={load} />}
    </div>
  );
}

/// Firma egasi platforma tarif rejalaridan birini o'zi tanlaydi — hozircha
/// to'lov shlyuzi ulanmagan, faqat oylik summa hisoblab ko'rsatiladi (faol
/// xodimlar soni x xodim narxi + 3D modeli bor mahsulotlar soni x mahsulot
/// narxi). Qarang backend Company.billing_summary.
function TariffCard({ company, onChanged }) {
  const [plans, setPlans] = useState([]);
  const [error, setError] = useState("");
  const [savingId, setSavingId] = useState(null);

  useEffect(() => {
    api("/tariff-plans/")
      .then((d) => setPlans(d.results || []))
      .catch((e) => setError(e.message));
  }, []);

  const select = async (plan) => {
    setError("");
    setSavingId(plan.id);
    try {
      await api(`/companies/${company.slug}/`, { method: "PATCH", body: { tariff_plan: plan.id } });
      onChanged();
    } catch (err) {
      setError(err.message);
    } finally {
      setSavingId(null);
    }
  };

  const summary = company.billing_summary;

  return (
    <div className="card flex flex-col gap-4 p-6">
      <h2 className="inline-flex items-center gap-2 text-base font-semibold">
        <Building2 size={17} /> ERP obunasi (xodimlar va 3D mahsulotlar)
      </h2>
      <p className="text-sm" style={{ color: "var(--muted)" }}>
        Oylik to'lov ikki qismdan iborat: faol xodimlar soni va 3D modeli bor mahsulotlar soni (variantlar
        hisobga olinmaydi — bitta mahsulotning bir nechta varianti bo'lsa ham bitta narx to'lanadi).
        Hozircha to'lov qo'lda amalga oshiriladi, keyinroq to'lov tizimi ulanadi.
      </p>
      <p className="rounded-xl p-3 text-sm" style={{ background: "#F4F5F2" }}>
        Bu — ERP obunasi. Vida Marketdagi savdoga qarab hisoblanadigan <b>Market tarifi</b> alohida: chap menyuda «Market tarifi» bo'limiga qarang.
      </p>
      {error && <div className="error">{error}</div>}
      {summary && (
        <div className="rounded-xl p-4" style={{ border: "1px solid var(--border)", background: "var(--surface-2, transparent)" }}>
          <div className="text-sm" style={{ color: "var(--muted)" }}>
            Joriy oy: {summary.employee_count} ta xodim, {summary.product_count} ta 3D mahsulot
          </div>
          {summary.plan ? (
            <div className="mt-1 text-lg font-semibold">
              {summary.total} {summary.plan.currency}/oy <span className="text-sm font-normal" style={{ color: "var(--muted)" }}>({summary.plan.name})</span>
            </div>
          ) : (
            <div className="mt-1 text-sm" style={{ color: "var(--muted)" }}>Hali tarif tanlanmagan.</div>
          )}
        </div>
      )}
      <div className="flex flex-col gap-2">
        {plans.length === 0 && (
          <p className="text-sm" style={{ color: "var(--muted)" }}>Hozircha mavjud tarif rejasi yo'q.</p>
        )}
        {plans.map((p) => {
          const active = company.tariff_plan === p.id;
          return (
            <div
              key={p.id}
              className="flex flex-wrap items-center justify-between gap-3 rounded-xl p-4"
              style={{ border: active ? "2px solid var(--brand)" : "1px solid var(--border)" }}
            >
              <div>
                <div className="font-medium">{p.name}</div>
                {p.description && <div className="text-xs" style={{ color: "var(--muted)" }}>{p.description}</div>}
                <div className="text-xs" style={{ color: "var(--muted)" }}>
                  {p.price_per_employee} {p.currency}/xodim · {p.price_per_product} {p.currency}/3D mahsulot
                </div>
              </div>
              {active ? (
                <span className="rounded-full px-3 py-1 text-xs font-medium" style={{ background: "var(--brand)", color: "var(--brand-cta-text, #fff)" }}>
                  Tanlangan
                </span>
              ) : (
                <button className="btn" disabled={savingId === p.id} onClick={() => select(p)}>
                  {savingId === p.id ? "Saqlanmoqda…" : "Tanlash"}
                </button>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
