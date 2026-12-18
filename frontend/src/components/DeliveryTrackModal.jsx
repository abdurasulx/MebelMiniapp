import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { X } from "lucide-react";
import { api } from "../api";
import { connectTrackingSocket } from "../ws";

const TRUCK = L.divIcon({
  className: "",
  iconSize: [34, 34],
  iconAnchor: [17, 17],
  html:
    '<div style="width:34px;height:34px;border-radius:50%;background:#16a085;border:3px solid #fff;' +
    'box-shadow:0 1px 6px rgba(0,0,0,.4);display:flex;align-items:center;justify-content:center;font-size:17px">🚚</div>',
});
const PIN = L.divIcon({
  className: "",
  iconSize: [30, 40],
  iconAnchor: [15, 40],
  html:
    '<svg width="30" height="40" viewBox="0 0 30 40" xmlns="http://www.w3.org/2000/svg">' +
    '<path d="M15 0C6.7 0 0 6.7 0 15c0 11 15 25 15 25s15-14 15-25C30 6.7 23.3 0 15 0z" fill="#d94f3d"/>' +
    '<circle cx="15" cy="15" r="6" fill="#fff"/></svg>',
});

/// Yetkazishni jonli kuzatish: haydovchi "yo'lda" bo'lganda uning joriy
/// joylashuvi xaritada yangilanib turadi (WebSocket). Manzil — qizil nuqta.
export default function DeliveryTrackModal({ orderId, title, onClose }) {
  const mapEl = useRef(null);
  const map = useRef(null);
  const truck = useRef(null);
  const dest = useRef(null);
  const fitted = useRef(false);
  const [snap, setSnap] = useState(null);
  const [at, setAt] = useState(null);
  const [error, setError] = useState("");

  const apply = (data) => {
    const m = map.current;
    if (!m) return;
    if (data.type === "snapshot") {
      setSnap(data);
      if (data.destination && !dest.current) {
        dest.current = L.marker([data.destination.lat, data.destination.lng], { icon: PIN }).addTo(m);
      }
      if (!data.location && truck.current) {
        truck.current.remove();
        truck.current = null;
      }
      if (data.location) apply({ type: "location", ...data.location });
      else if (data.destination && !fitted.current) m.setView([data.destination.lat, data.destination.lng], 14);
    } else if (data.type === "location") {
      const pos = [data.lat, data.lng];
      if (truck.current) truck.current.setLatLng(pos);
      else truck.current = L.marker(pos, { icon: TRUCK }).addTo(m);
      setAt(data.at ? new Date(data.at) : new Date());
      if (!fitted.current) {
        const pts = [pos];
        if (dest.current) pts.push(dest.current.getLatLng());
        m.fitBounds(L.latLngBounds(pts), { padding: [50, 50], maxZoom: 16 });
        fitted.current = true;
      }
    }
  };

  useEffect(() => {
    const m = L.map(mapEl.current).setView([41.311081, 69.240562], 11);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: "&copy; OpenStreetMap" }).addTo(m);
    map.current = m;
    const t = setTimeout(() => m.invalidateSize(), 250);
    // WebSocket uzilishi mumkin — dastlabki holatni HTTP bilan ham olamiz.
    api(`/orders/${orderId}/tracking/`).then((d) => apply({ ...d, type: "snapshot" })).catch((e) => setError(e.message));
    const stop = connectTrackingSocket(orderId, (d) => {
      if (d.type === "snapshot" || d.type === "location") apply(d);
    });
    return () => {
      clearTimeout(t);
      stop();
      m.remove();
      map.current = truck.current = dest.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [orderId]);

  const live = snap?.delivery_status === "in_transit";
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={onClose}>
      <div className="card flex w-full max-w-2xl flex-col gap-3 p-4" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between">
          <div>
            <div className="font-semibold">{title || "Yetkazishni kuzatish"}</div>
            <div className="text-xs" style={{ color: "var(--muted)" }}>
              {snap?.delivery_status_display || "…"}
              {live && at && ` · oxirgi yangilanish ${at.toLocaleTimeString("uz-UZ")}`}
            </div>
          </div>
          <button className="btn-ghost !p-1.5" onClick={onClose}><X size={16} /></button>
        </div>
        {error && <div className="error">{error}</div>}
        <div ref={mapEl} style={{ height: 380, borderRadius: 12, overflow: "hidden" }} />
        {snap && !live && (
          <p className="text-xs" style={{ color: "var(--muted)" }}>
            Haydovchi hozir yo'lda emas, shuning uchun mashina joylashuvi ko'rsatilmaydi.
          </p>
        )}
        {snap && !snap.destination && (
          <p className="text-xs" style={{ color: "#e74c3c" }}>Buyurtma manzili nuqtasi yo'q.</p>
        )}
      </div>
    </div>,
    document.body,
  );
}
