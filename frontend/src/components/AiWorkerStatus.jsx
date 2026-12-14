import { useCallback, useEffect, useState } from "react";
import { Power } from "lucide-react";
import { api } from "../api";

const STATES = {
  off: ["O‘chiq", "var(--muted)"],
  searching: ["Videokarta qidirilmoqda…", "#c2412d"],
  starting: ["Yoqilmoqda…", "#b7791f"],
  ready: ["Yoniq, tayyor", "#2f855a"],
  busy: ["Model yasayapti", "#2b6cb0"],
};
const clock = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

/** AI 3D videokartasining holati. `canStart` — super adminda "Yoqish" tugmasi. */
export default function AiWorkerStatus({ canStart = false }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => api("/ai3d/worker/").then(setData).catch(() => {}), []);
  useEffect(() => {
    load();
    const timer = setInterval(load, 10000);
    return () => clearInterval(timer);
  }, [load]);

  const start = async () => {
    setBusy(true);
    setError("");
    try {
      setData(await api("/ai3d/worker/", { method: "POST" }));
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  if (!data) return null;
  const [label, color] = STATES[data.state] || STATES.off;
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-xl border p-3 text-sm" style={{ borderColor: "var(--border)" }}>
      <span aria-hidden className="h-2.5 w-2.5 rounded-full" style={{ background: color }} />
      <span className="font-semibold">AI videokarta: {label}</span>
      <span style={{ color: "var(--muted)" }}>
        {data.state === "ready" && `${clock(data.seconds_left)} dan keyin o‘zi o‘chadi`}
        {data.state === "searching" && "Hozir bo‘sh videokarta yo‘q, topilishi bilan o‘zi boshlanadi"}
        {data.state === "starting" && "Videokarta topildi, odatda 2–6 daqiqada tayyor bo‘ladi"}
        {data.waiting_seconds > 0 && ` · ${Math.floor(data.waiting_seconds / 60)} daqiqadan beri kutilyapti`}
        {data.state === "off" && (canStart ? "Ko‘rsatishdan bir necha daqiqa oldin yoqing" : "So‘rov yuborilganda o‘zi yoqiladi")}
        {data.queue > 0 && ` · navbatda: ${data.queue}`}
      </span>
      {canStart && (
        <button type="button" className="btn ml-auto inline-flex items-center gap-1.5" onClick={start} disabled={busy || data.state !== "off"}>
          <Power size={15} /> Yoqish
        </button>
      )}
      {(error || data.error) && <div className="error w-full">{error || data.error}</div>}
    </div>
  );
}
