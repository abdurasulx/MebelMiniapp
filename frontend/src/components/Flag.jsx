// Windows'da bayroq emoji'lari ko'rinmaydi (harflar chiqadi) — shuning uchun SVG rasm (flag-icons, MIT).
const COUNTRY = { uz: "uz", en: "gb", ru: "ru", tg: "tj", tr: "tr", ky: "kg", kk: "kz", de: "de", az: "az" };

export default function Flag({ code, size = 18 }) {
  const c = COUNTRY[code];
  if (!c) return null;
  return (
    <img
      src={`/flags/${c}.svg`}
      alt=""
      aria-hidden="true"
      width={size}
      height={Math.round((size * 3) / 4)}
      className="inline-block shrink-0 rounded-[3px] object-cover"
      style={{ boxShadow: "0 0 0 1px rgba(0,0,0,.12)" }}
      loading="lazy"
    />
  );
}
