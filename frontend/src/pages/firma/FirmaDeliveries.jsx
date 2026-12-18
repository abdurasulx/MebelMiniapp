import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Truck, Phone, MapPin, RotateCcw, History, Map as MapIcon } from "lucide-react";
import { api } from "../../api";
import LoadMoreButton from "../../components/LoadMoreButton";
import DeliveryTrackModal from "../../components/DeliveryTrackModal";

// Backend Delivery.Status bilan bir xil
const STATUS_COLOR = {
  unassigned: "#e67e22",
  assigned: "#3498db",
  accepted: "#2980b9",
  picked_up: "#8e44ad",
  in_transit: "#16a085",
  arrived: "#16a085",
  delivered: "#27ae60",
  failed: "#e74c3c",
  cancelled: "#7f8c8d",
};
const CARGO_TAKEN = ["picked_up", "in_transit", "arrived"];

function DeliveryBadge({ status, label }) {
  const color = STATUS_COLOR[status] || "var(--muted)";
  return (
    <span
      className="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium"
      style={{ background: `color-mix(in srgb, ${color} 14%, transparent)`, color }}
    >
      <Truck size={12} /> {label}
    </span>
  );
}

/// Yetkazish topshiriqlari (firma egasi): haydovchi biriktirish/almashtirish,
/// muvaffaqiyatsiz urinishdan keyin qayta urinish, tarix. Haydovchi amallarini
/// (qabul, yukni oldim, topshirdim...) haydovchining o'zi mobil ilovada bajaradi.
export default function FirmaDeliveries() {
  const [items, setItems] = useState([]);
  const [couriers, setCouriers] = useState([]);
  const [onlyActive, setOnlyActive] = useState(true);
  const [pick, setPick] = useState({}); // delivery.id -> tanlangan haydovchi id
  const [open, setOpen] = useState({}); // delivery.id -> tarix ochiqmi
  const [nextPage, setNextPage] = useState(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [busyId, setBusyId] = useState("");
  const [track, setTrack] = useState(null);
  const [error, setError] = useState("");

  const load = () =>
    Promise.all([
      api(`/deliveries/${onlyActive ? "?status=active" : ""}`),
      api("/employees/?page_size=200"),
    ])
      .then(([d, emp]) => {
        setItems(d.results || []);
        setNextPage(d.next || null);
        setCouriers((emp.results || []).filter((e) => e.is_active !== false && (e.positions || []).includes("haydovchi")));
        setError("");
      })
      .catch((e) => setError(e.message));

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [onlyActive]);

  const loadMore = async () => {
    if (!nextPage) return;
    setLoadingMore(true);
    try {
      const d = await api(nextPage);
      setItems((prev) => [...prev, ...(d.results || [])]);
      setNextPage(d.next || null);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoadingMore(false);
    }
  };

  const assign = async (d) => {
    const courier = pick[d.id] || d.courier;
    if (!courier) return setError("Avval haydovchini tanlang");
    const body = { courier };
    // Yuk olingan bo'lsa, haydovchi almashtirilganda yukni kimga topshirgani majburiy.
    if (CARGO_TAKEN.includes(d.status) && d.courier && d.courier !== courier) {
      const note = prompt("Yuk olingan. Yukni kimga topshirilganini yozing:");
      if (!note || !note.trim()) return;
      body.handover_note = note.trim();
    }
    setBusyId(d.id);
    try {
      await api(`/deliveries/${d.id}/assign/`, { method: "POST", body });
      setPick((p) => ({ ...p, [d.id]: undefined }));
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusyId("");
    }
  };

  const retry = async (d) => {
    if (!confirm("Yangi yetkazish urinishi ochilsinmi?")) return;
    setBusyId(d.id);
    try {
      await api(`/deliveries/${d.id}/retry/`, { method: "POST" });
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusyId("");
    }
  };

  const needCourier = items.filter((d) => d.status === "unassigned").length;

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <button
          className="rounded-full px-3 py-1.5 text-xs font-medium transition"
          style={onlyActive ? { background: "var(--brand-cta-bg)", color: "var(--brand-cta-text)" } : { border: "1px solid var(--border)", color: "var(--muted)" }}
          onClick={() => setOnlyActive(true)}
        >
          Faol
        </button>
        <button
          className="rounded-full px-3 py-1.5 text-xs font-medium transition"
          style={!onlyActive ? { background: "var(--brand-cta-bg)", color: "var(--brand-cta-text)" } : { border: "1px solid var(--border)", color: "var(--muted)" }}
          onClick={() => setOnlyActive(false)}
        >
          Barchasi
        </button>
        {needCourier > 0 && (
          <span className="badge" style={{ color: "#e67e22" }}>Haydovchi kerak: {needCourier}</span>
        )}
      </div>
      {error && <div className="error">{error}</div>}
      {items.length === 0 && !error && (
        <p className="text-sm" style={{ color: "var(--muted)" }}>Yetkazish topshiriqlari yo'q.</p>
      )}
      {couriers.length === 0 && items.length > 0 && (
        <div className="card p-3 text-xs" style={{ color: "var(--muted)" }}>
          Yetkazib beruvchi lavozimidagi xodim yo'q. Xodimlar bo'limida xodimga «Yetkazib beruvchi» lavozimini bering.
        </div>
      )}

      {items.map((d) => {
        const active = !["delivered", "failed", "cancelled"].includes(d.status);
        const selected = pick[d.id] ?? d.courier ?? "";
        return (
          <div key={d.id} className="card flex flex-col gap-3 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <Link to="/orders" className="font-semibold">Buyurtma #{String(d.order_id).slice(0, 8)}</Link>
                {d.attempt_no > 1 && <span className="badge">{d.attempt_no}-urinish</span>}
                <span className="inline-flex flex-wrap items-center gap-1 text-xs" style={{ color: "var(--muted)" }}>
                  <Phone size={12} /> {d.customer_phone || "—"} · <MapPin size={12} /> {d.address || "manzil yo'q"}
                  {!d.latitude && <span style={{ color: "#e74c3c" }}> · koordinata yo'q</span>}
                </span>
              </div>
              <DeliveryBadge status={d.status} label={d.status_display} />
            </div>

            <div className="text-sm">
              {d.items.map((it, i) => (
                <div key={i} className="py-0.5">
                  {it.product_name} {it.variant_name && `(${it.variant_name})`} · {it.width}×{it.height}×{it.depth} m ×{it.quantity}
                </div>
              ))}
            </div>

            {d.failure_reason && (
              <div className="rounded-lg px-3 py-2 text-xs" style={{ background: "color-mix(in srgb, #e74c3c 14%, transparent)" }}>
                Topshirilmadi: {d.failure_reason}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2 border-t pt-3" style={{ borderColor: "var(--border)" }}>
              {active ? (
                <>
                  <span className="text-xs" style={{ color: "var(--muted)" }}>Haydovchi:</span>
                  <select
                    className="input !w-auto !py-1 text-xs"
                    value={selected}
                    onChange={(e) => setPick((p) => ({ ...p, [d.id]: e.target.value }))}
                  >
                    <option value="">— tanlang —</option>
                    {couriers.map((c) => (
                      <option key={c.id} value={c.id}>{c.user_name || c.user_email}</option>
                    ))}
                  </select>
                  <button
                    className="btn !px-3 !py-1.5 text-xs"
                    disabled={busyId === d.id || !selected || selected === d.courier}
                    onClick={() => assign(d)}
                  >
                    {d.courier ? "Almashtirish" : "Biriktirish"}
                  </button>
                </>
              ) : (
                <span className="text-xs" style={{ color: "var(--muted)" }}>Haydovchi: {d.courier_name || "—"}</span>
              )}
              {d.status === "failed" && (
                <button className="btn inline-flex items-center gap-1 !px-3 !py-1.5 text-xs" disabled={busyId === d.id} onClick={() => retry(d)}>
                  <RotateCcw size={13} /> Qayta urinish
                </button>
              )}
              {["picked_up", "in_transit", "arrived"].includes(d.status) && (
                <button
                  className="btn inline-flex items-center gap-1 !px-3 !py-1.5 text-xs"
                  onClick={() => setTrack({ orderId: d.order_id, title: `Buyurtma #${String(d.order_id).slice(0, 8)}` })}
                >
                  <MapIcon size={13} /> Xaritada
                </button>
              )}
              <button
                className="btn-ghost ml-auto inline-flex items-center gap-1 !px-3 !py-1.5 text-xs"
                onClick={() => setOpen((o) => ({ ...o, [d.id]: !o[d.id] }))}
              >
                <History size={13} /> Tarix ({d.events?.length || 0})
              </button>
            </div>

            {open[d.id] && (
              <div className="flex flex-col gap-1 text-xs" style={{ color: "var(--muted)" }}>
                {(d.events || []).map((e) => (
                  <div key={e.id}>
                    {new Date(e.created_at).toLocaleString("uz-UZ")} · <b>{e.status_display}</b>
                    {e.note && ` · ${e.note}`}
                  </div>
                ))}
              </div>
            )}
          </div>
        );
      })}
      {track && <DeliveryTrackModal orderId={track.orderId} title={track.title} onClose={() => setTrack(null)} />}
      <div className="flex justify-center">
        <LoadMoreButton next={nextPage} busy={loadingMore} onClick={loadMore} />
      </div>
    </div>
  );
}
