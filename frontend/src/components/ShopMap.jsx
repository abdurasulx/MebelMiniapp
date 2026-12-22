import { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { ExternalLink } from "lucide-react";

// zoom 16 ≈ 1,8 m/px (Andijon kengligida): 250 px balandlik ≈ 450 m. minZoom = ZOOM, ya'ni uzoqlashtirib
// 500 m dan ortiq ko'rsatib bo'lmaydi; kenglik ekranga qarab moslashadi.
const ZOOM = 16;
const HEIGHT = 250;

const PIN = L.divIcon({
  className: "",
  iconSize: [30, 40],
  iconAnchor: [15, 40],
  html:
    '<svg width="30" height="40" viewBox="0 0 30 40" xmlns="http://www.w3.org/2000/svg">' +
    '<path d="M15 0C6.7 0 0 6.7 0 15c0 11 15 25 15 25s15-14 15-25C30 6.7 23.3 0 15 0z" fill="#0D4B33"/>' +
    '<circle cx="15" cy="15" r="6" fill="#D4F06B"/></svg>',
});

/// Do'kon joylashuvi: kenglik 100% (telefon/kompyuterga moslashadi), balandlik ≤ 500 m (250 px, zoom 16).
/// Koordinata serverda ~110 m ga yaxlitlangan; firma ruxsat bergandagina keladi.
export default function ShopMap({ lat, lng, label }) {
  const el = useRef(null);
  useEffect(() => {
    const m = L.map(el.current, { scrollWheelZoom: false, attributionControl: true }).setView([lat, lng], ZOOM);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 18, minZoom: ZOOM, attribution: "&copy; OpenStreetMap" }).addTo(m);
    L.marker([lat, lng], { icon: PIN, keyboard: false }).addTo(m);
    const t = setTimeout(() => m.invalidateSize(), 150);
    // Oyna/qurilma o'lchami o'zgarganda xarita qayta o'lchanadi (responsiv).
    const ro = new ResizeObserver(() => m.invalidateSize());
    ro.observe(el.current);
    return () => {
      ro.disconnect();
      clearTimeout(t);
      m.remove();
    };
  }, [lat, lng]);
  return (
    <div className="mt-2">
      <div ref={el} role="img" aria-label={label || "Do‘kon joylashuvi xaritada"} className="w-full overflow-hidden rounded-2xl" style={{ height: HEIGHT, border: "1px solid var(--border)" }} />
      <a
        href={`https://www.google.com/maps?q=${lat},${lng}`}
        target="_blank"
        rel="noopener noreferrer"
        className="mt-1 inline-flex items-center gap-1 text-xs underline"
        style={{ color: "#506359" }}
      >
        Xaritada ochish <ExternalLink size={12} />
      </a>
    </div>
  );
}
