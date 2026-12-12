import { useCallback, useEffect, useRef, useState } from "react";
import { Camera, RotateCcw } from "lucide-react";
import { api } from "../../api";
import ModelSceneViewer from "../../components/ModelSceneViewer";

const VIEWS = [
  ["front", "Old", "Mebelga ro‘para turing"],
  ["back", "Orqa", "Orqasidan to‘g‘ri"],
  ["left", "Chap", "Old tomoni rasmning CHAP chetida ko‘rinsin"],
  ["right", "O‘ng", "Old tomoni rasmning O‘NG chetida ko‘rinsin"],
  ["top", "Tepa", "Tepadan"],
  ["front_left_45", "Chap 45°", "Chap-old burchakdan, biroz tepadan"],
  ["front_right_45", "O‘ng 45°", "O‘ng-old burchakdan, biroz tepadan"],
];
const DIMS = [["width_cm", "Eni, sm"], ["height_cm", "Bo‘yi, sm"], ["depth_cm", "Chuqurligi, sm"]];
const STAGES = { analyze: "rasmlar tahlili", shape: "shakl", texture: "tekstura", bake: "pishirish", pbr: "materiallar", export: "eksport" };
const ACTIVE = ["queued", "in_progress"];
const newRequestId = () => globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}`;

function errorText(e) {
  const body = e.body;
  if (body && !body.detail && typeof body === "object") {
    const names = Object.fromEntries([...VIEWS.map((v) => [v[0], v[1]]), ...DIMS, ["name", "Nomi"]]);
    return Object.entries(body).map(([k, v]) => `${names[k] || k}: ${[].concat(v).join(" ")}`).join("; ");
  }
  return e.message;
}

export default function FirmaAi3d() {
  const [photos, setPhotos] = useState({});
  const [form, setForm] = useState({ name: "", width_cm: "", height_cm: "", depth_cm: "", quality: "standard", product: "" });
  const [products, setProducts] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [opened, setOpened] = useState(null); // { name, url }
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const requestId = useRef(newRequestId());

  const load = useCallback(() => api("/ai3d/").then((d) => setJobs(d.results || [])).catch((e) => setError(e.message)), []);
  useEffect(() => {
    load();
    Promise.all([api("/users/me/"), api("/products/")])
      .then(([me, list]) => setProducts((list.results || []).filter((p) => me.company && p.company === me.company.id && !p.model3d)))
      .catch(() => {});
  }, [load]);

  // tugamagan topshiriqlar: har 5 soniyada bittalab holat so'raladi
  const activeIds = jobs.filter((j) => ACTIVE.includes(j.status)).map((j) => j.id).join(",");
  useEffect(() => {
    if (!activeIds) return undefined;
    const timer = setInterval(async () => {
      const fresh = await Promise.all(activeIds.split(",").map((id) => api(`/ai3d/${id}/`).catch(() => null)));
      setJobs((list) => list.map((j) => fresh.find((f) => f?.id === j.id) || j));
    }, 5000);
    return () => clearInterval(timer);
  }, [activeIds]);

  const ready = form.name.trim() && DIMS.every(([k]) => Number(form[k]) > 0) && VIEWS.every(([k]) => photos[k]);
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    const body = new FormData();
    Object.entries(form).forEach(([k, v]) => v && body.append(k, v));
    VIEWS.forEach(([k]) => body.append(k, photos[k].file));
    body.append("client_request_id", requestId.current);
    try {
      await api("/ai3d/", { method: "POST", body, isForm: true });
      requestId.current = newRequestId();
      setPhotos({});
      setForm((f) => ({ ...f, name: "", product: "" }));
      await load();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  const retry = async (id) => {
    setError("");
    try {
      await api(`/ai3d/${id}/retry/`, { method: "POST" });
      await load();
    } catch (err) {
      setError(errorText(err));
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <form onSubmit={submit} className="card flex flex-col gap-4 p-5">
        <div>
          <h2 className="text-base font-semibold">Rasmlardan 3D model</h2>
          <p className="mt-1 text-sm" style={{ color: "var(--muted)" }}>
            7 ta rakurs va haqiqiy o‘lchamlarni kiriting. Yumshoq kunduzgi yorug‘lik, bir xil fon, filtrsiz. Model AI
            yordamida yaratiladi: o‘lcham va ko‘rinish taxminiy, xaridorga shunday deb ko‘rsatiladi.
          </p>
        </div>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {VIEWS.map(([key, title, hint]) => (
            <label
              key={key}
              className="relative flex aspect-square cursor-pointer flex-col items-center justify-center overflow-hidden rounded-xl border-2 border-dashed p-2 text-center"
              style={{ borderColor: photos[key] ? "var(--primary)" : "var(--border)" }}
            >
              {photos[key] ? (
                <img src={photos[key].preview} alt={title} className="absolute inset-0 h-full w-full object-contain" />
              ) : (
                <>
                  <Camera size={20} />
                  <span className="mt-1 text-sm font-semibold">{title}</span>
                  <span className="mt-0.5 text-xs" style={{ color: "var(--muted)" }}>{hint}</span>
                </>
              )}
              {photos[key] && <span className="badge absolute left-2 top-2">{title} ✓</span>}
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                className="sr-only"
                aria-label={`${title} rasmi`}
                onChange={(e) => {
                  const file = e.target.files[0];
                  if (file) setPhotos((p) => ({ ...p, [key]: { file, preview: URL.createObjectURL(file) } }));
                  e.target.value = "";
                }}
              />
            </label>
          ))}
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <label className="label">
            Nomi
            <input className="input mt-1" value={form.name} onChange={set("name")} maxLength={200} />
          </label>
          <label className="label">
            Mahsulot (ixtiyoriy)
            <select className="input mt-1" value={form.product} onChange={set("product")}>
              <option value="">Biriktirilmasin</option>
              {products.map((p) => <option key={p.id} value={p.id}>{p.name_uz}</option>)}
            </select>
          </label>
          <label className="label">
            Sifat
            <select className="input mt-1" value={form.quality} onChange={set("quality")}>
              <option value="draft">Tez qoralama</option>
              <option value="standard">Standart</option>
              <option value="high">Yuqori</option>
            </select>
          </label>
          {DIMS.map(([key, title]) => (
            <label key={key} className="label">
              {title}
              <input className="input mt-1" type="number" min="1" max="1000" step="0.1" value={form[key]} onChange={set(key)} />
            </label>
          ))}
        </div>

        {error && <div className="error">{error}</div>}
        <button className="btn btn-brand self-start" disabled={!ready || busy}>
          {busy ? "Yuklanmoqda…" : "3D model yasash"}
        </button>
      </form>

      {opened && (
        <div className="card p-3">
          <div className="mb-2 flex items-center justify-between text-sm font-semibold">
            {opened.name}
            <button className="btn-ghost !px-3 !py-1 text-xs" onClick={() => setOpened(null)}>Yopish</button>
          </div>
          <ModelSceneViewer glb={opened.url} alt={opened.name} style={{ height: 420, width: "100%" }} />
        </div>
      )}

      <div className="card flex flex-col gap-3 p-5">
        <h2 className="text-base font-semibold">Topshiriqlar</h2>
        {jobs.length === 0 && <p className="text-sm" style={{ color: "var(--muted)" }}>Hali topshiriq yo‘q.</p>}
        {jobs.map((job) => (
          <div key={job.id} className="flex items-center gap-3 rounded-lg border p-3 text-sm" style={{ borderColor: "var(--border)" }}>
            {job.thumbnail_url && <img src={job.thumbnail_url} alt="" className="h-16 w-16 rounded-lg object-contain" />}
            <div className="min-w-0 flex-1">
              <div className="font-semibold">{job.name}</div>
              <div className="text-xs" style={{ color: "var(--muted)" }}>
                {Number(job.width_cm)} × {Number(job.height_cm)} × {Number(job.depth_cm)} sm · {job.status_display}
                {job.status === "in_progress" && ` · ${STAGES[job.stage] || job.stage} ${job.progress}%`}
              </div>
              {job.status === "failed" && <div className="mt-1 text-xs" style={{ color: "var(--danger, #c0392b)" }}>{job.error}</div>}
            </div>
            {job.status === "completed" && (
              <button className="btn btn-brand !px-3 !py-1.5 text-xs" onClick={() => setOpened({ name: job.name, url: job.glb_url })}>
                3D ko‘rish
              </button>
            )}
            {job.status === "failed" && (
              <button className="btn-ghost inline-flex items-center gap-1 !px-3 !py-1.5 text-xs" onClick={() => retry(job.id)}>
                <RotateCcw size={13} /> Qayta urinish
              </button>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
