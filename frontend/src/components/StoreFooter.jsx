import { Link } from "react-router-dom";
import { useLocale } from "../locale";

const APP_STORE = "https://apps.apple.com/uz/app/vida-market/id6819198868";
const PLAY_STORE = "https://play.google.com/store/apps/details?id=uz.vida.burchaksoft";

const TEXT = {
  uz: ["VIDA Market ilovasini yuklab oling", "Mebelni telefoningizda ko‘ring va buyurtma bering.", "Yuklab olish", "Maxfiylik siyosati", "Yordam"],
  en: ["Get the VIDA Market app", "Browse furniture and order from your phone.", "Download on", "Privacy Policy", "Support"],
  ru: ["Скачайте приложение VIDA Market", "Смотрите мебель и заказывайте с телефона.", "Скачать в", "Конфиденциальность", "Поддержка"],
  tg: ["Барномаи VIDA Market-ро боргирӣ кунед", "Мебелро дар телефон бинед ва фармоиш диҳед.", "Боргирӣ аз", "Сиёсати махфият", "Дастгирӣ"],
  tr: ["VIDA Market uygulamasını indirin", "Mobilyayı telefonunuzdan inceleyip sipariş verin.", "İndirin", "Gizlilik Politikası", "Destek"],
  ky: ["VIDA Market колдонмосун жүктөп алыңыз", "Эмеректи телефонуңуздан көрүп, буйрутма бериңиз.", "Жүктөө", "Купуялык саясаты", "Колдоо"],
  kk: ["VIDA Market қосымшасын жүктеңіз", "Жиһазды телефоннан көріп, тапсырыс беріңіз.", "Жүктеу", "Құпиялылық саясаты", "Қолдау"],
  de: ["VIDA Market App herunterladen", "Möbel auf dem Handy ansehen und bestellen.", "Laden bei", "Datenschutz", "Support"],
  az: ["VIDA Market tətbiqini yükləyin", "Mebeli telefonunuzdan baxın və sifariş verin.", "Yüklə", "Məxfilik siyasəti", "Dəstək"],
};

/** "ios" | "android" | "desktop". iPadOS Safari o‘zini Mac deb tanitadi,
 * shuning uchun sensorli ekran bo‘yicha ajratiladi. */
export function detectDevice(nav = typeof navigator === "undefined" ? null : navigator) {
  const ua = nav?.userAgent || "";
  if (/iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && nav.maxTouchPoints > 1)) return "ios";
  return /Android/i.test(ua) ? "android" : "desktop";
}

const AppleMark = () => (
  <svg viewBox="0 0 24 24" width="24" height="24" fill="currentColor" aria-hidden="true">
    <path d="M16.4 12.7c0-2.3 1.9-3.400 2-3.5-1.100-1.600-2.800-1.800-3.400-1.800-1.400-.15-2.800.85-3.500.85s-1.850-.83-3.050-.8c-1.550.02-3 .9-3.800 2.300-1.650 2.850-.42 7.050 1.150 9.350.8 1.100 1.700 2.350 2.900 2.300 1.170-.05 1.600-.75 3-.75s1.800.75 3.050.73c1.260-.02 2.050-1.100 2.800-2.250.9-1.300 1.250-2.550 1.270-2.600-.03-.01-2.420-.93-2.420-3.680zM14.100 5.900c.63-.78 1.060-1.840.94-2.9-.9.04-2.030.62-2.680 1.380-.58.680-1.100 1.770-.96 2.800 1.020.08 2.050-.5 2.700-1.280z" />
  </svg>
);
const PlayMark = () => (
  <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
    <path fill="#34a853" d="M3.600 20.800 13.700 12l2.900 2.900z" />
    <path fill="#4285f4" d="M3.600 3.200v17.600L13.700 12z" />
    <path fill="#ea4335" d="M3.600 3.200 16.600 9.100 13.700 12z" />
    <path fill="#fbbc04" d="m16.600 9.100 3.700 2.100c.6.350.6 1.250 0 1.600l-3.700 2.100L13.700 12z" />
  </svg>
);

function Badge({ href, mark, small, name }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer"
      className="flex min-h-[52px] min-w-[180px] items-center gap-3 rounded-xl px-4 py-2 transition hover:opacity-90"
      style={{ background: "#111", color: "#fff", border: "1px solid #333" }}
    >
      {mark}
      <span className="leading-tight">
        <span className="block text-[11px] opacity-80">{small}</span>
        <span className="block text-base font-semibold">{name}</span>
      </span>
    </a>
  );
}

export default function StoreFooter() {
  const { code } = useLocale();
  const [title, subtitle, small, privacy, support] = TEXT[code] || TEXT.en;
  const device = detectDevice();
  return (
    <footer className="mt-auto" style={{ background: "var(--brand-surface)", borderTop: "1px solid var(--border)", color: "var(--brand-surface-text)" }}>
      <div className="mx-auto flex max-w-7xl flex-col gap-5 px-4 py-8 md:flex-row md:items-center md:justify-between lg:px-8">
        <div>
          <div className="text-lg font-bold">{title}</div>
          <div className="text-sm" style={{ color: "var(--brand-surface-muted)" }}>{subtitle}</div>
        </div>
        <div className="flex flex-wrap gap-3">
          {device !== "android" && <Badge href={APP_STORE} mark={<AppleMark />} small={small} name="App Store" />}
          {device !== "ios" && <Badge href={PLAY_STORE} mark={<PlayMark />} small={small} name="Google Play" />}
        </div>
      </div>
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 pb-6 text-xs lg:px-8" style={{ color: "var(--brand-surface-muted)" }}>
        <span>© {new Date().getFullYear()} VIDA Market</span>
        <span className="flex gap-4">
          <Link to="/privacy" className="hover:underline">{privacy}</Link>
          <Link to="/support" className="hover:underline">{support}</Link>
        </span>
      </div>
    </footer>
  );
}
