import { Camera } from "lucide-react";

// AI rejimida variantning 3D modeli uchun 7 rakurs + haqiqiy o'lcham (sm).
export const AI_VIEWS = [
  ["front", "Old", "Mebelga ro‘para turing"],
  ["back", "Orqa", "Orqasidan to‘g‘ri"],
  ["left", "Chap", "Old tomoni rasmning CHAP chetida ko‘rinsin"],
  ["right", "O‘ng", "Old tomoni rasmning O‘NG chetida ko‘rinsin"],
  ["top", "Tepa", "Tepadan"],
  ["front_left_45", "Chap 45°", "Chap-old burchakdan, biroz tepadan"],
  ["front_right_45", "O‘ng 45°", "O‘ng-old burchakdan, biroz tepadan"],
];
const DIMS = [["width_cm", "Eni, sm"], ["height_cm", "Bo‘yi, sm"], ["depth_cm", "Chuqurligi, sm"]];

export const emptyAi3d = () => ({ photos: {}, dims: { width_cm: "", height_cm: "", depth_cm: "" } });

export const ai3dReady = (value) =>
  AI_VIEWS.every(([k]) => value.photos[k]) && DIMS.every(([k]) => Number(value.dims[k]) > 0);

/** `/ai3d/` uchun multipart tana. */
export function ai3dForm(value, { product, variant }) {
  const body = new FormData();
  body.append("product", product);
  body.append("variant", variant);
  Object.entries(value.dims).forEach(([k, v]) => body.append(k, v));
  AI_VIEWS.forEach(([k]) => body.append(k, value.photos[k].file));
  body.append("client_request_id", globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}`);
  return body;
}

export function ai3dError(e) {
  const body = e.body;
  if (body && !body.detail && typeof body === "object") {
    const names = Object.fromEntries([...AI_VIEWS.map((v) => [v[0], v[1]]), ...DIMS]);
    return Object.entries(body).map(([k, v]) => `${names[k] || k}: ${[].concat(v).join(" ")}`).join("; ");
  }
  return e.message;
}

export default function Ai3dFields({ value, onChange }) {
  const setPhoto = (key, file) =>
    onChange({ ...value, photos: { ...value.photos, [key]: { file, preview: URL.createObjectURL(file) } } });

  return (
    <div className="flex w-full flex-col gap-3">
      <p className="text-xs" style={{ color: "var(--muted)" }}>
        7 ta rasm: yumshoq kunduzgi yorug‘lik, bir xil fon, filtrsiz. Model AI yordamida yaratiladi — xaridorga
        o‘lcham va ko‘rinish taxminiy deb ko‘rsatiladi.
      </p>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {AI_VIEWS.map(([key, title, hint]) => (
          <label
            key={key}
            className="relative flex aspect-square cursor-pointer flex-col items-center justify-center overflow-hidden rounded-xl border-2 border-dashed p-2 text-center"
            style={{ borderColor: value.photos[key] ? "var(--primary)" : "var(--border)" }}
          >
            {value.photos[key] ? (
              <>
                <img src={value.photos[key].preview} alt={title} className="absolute inset-0 h-full w-full object-contain" />
                <span className="badge absolute left-1.5 top-1.5">{title} ✓</span>
              </>
            ) : (
              <>
                <Camera size={18} />
                <span className="mt-1 text-xs font-semibold">{title}</span>
                <span className="mt-0.5 text-[11px]" style={{ color: "var(--muted)" }}>{hint}</span>
              </>
            )}
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp"
              className="sr-only"
              aria-label={`${title} rasmi`}
              onChange={(e) => {
                const file = e.target.files[0];
                if (file) setPhoto(key, file);
                e.target.value = "";
              }}
            />
          </label>
        ))}
      </div>
      <div className="grid grid-cols-3 gap-2">
        {DIMS.map(([key, title]) => (
          <label key={key} className="label">
            {title}
            <input
              className="input mt-1"
              type="number"
              min="1"
              max="1000"
              step="0.1"
              value={value.dims[key]}
              onChange={(e) => onChange({ ...value, dims: { ...value.dims, [key]: e.target.value } })}
            />
          </label>
        ))}
      </div>
    </div>
  );
}
