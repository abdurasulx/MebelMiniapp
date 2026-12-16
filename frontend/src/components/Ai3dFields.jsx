import { useEffect, useRef, useState } from "react";
import { Camera, X } from "lucide-react";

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
const ACCEPTED = ["image/jpeg", "image/png", "image/webp"];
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

const GUIDE = [
  ["Yorug‘lik va joy", [
    "Yumshoq kunduzgi yorug‘lik (bulutli kun yoki deraza yoni), deraza orqangizda bo‘lsin.",
    "To‘g‘ri quyosh, chaqmoq (flash), sariq yoki rangli lampa bo‘lmasin: rang o‘zgaradi, oq dog‘ modelda qoladi.",
    "Bir xil rangli, mebeldan ajralib turadigan fon. Kadrda odam va begona buyum bo‘lmasin.",
  ]],
  ["Kamera", [
    "1x yoki 2x linza (0.5x emas), filtr va portret rejimisiz.",
    "Mebel to‘liq sig‘sin, oyoq va g‘ildiraklar kesilmasin.",
    "Old, orqa, chap, o‘ng rasmlarni bir xil balandlik va masofadan oling.",
    "Mebelni burmang, o‘zingiz aylaning. Telegramdagi siqilgan nusxa emas, asl rasmni yuklang.",
  ]],
  ["O‘lchamlar", [
    "Lenta bilan o‘lchang: eni (eng keng joyi), bo‘yi (poldan eng tepagacha), chuqurligi (oldidan orqasigacha).",
  ]],
];

// eng ko'p model buzadigan xatolar: qo'llanma ochilmasa ham ko'rinib turadi
const WARNINGS = [
  "Orqa fon bo‘m-bo‘sh bo‘lsin: kadrda mebeldan boshqa ortiqcha buyum va detal turmasin.",
  "Mebel orqasida boshqa stul, stol oyog‘i yoki kabel ko‘rinmasin — ular modelga “yopishib” qoladi.",
  "Tik turib tepadan olmang: old, orqa, chap, o‘ng rasmlar uchun cho‘kkalab, o‘rindiq balandligidan oling.",
  "Chap va o‘ng rasm aniq yondan bo‘lsin, qiya burchakdan emas.",
  "Oq mebelni oq devor va oq polda olmang — orqasiga va ostiga boshqa rangli mato tuting.",
];

function PhotoWarnings() {
  return (
    <div
      role="note"
      className="rounded-xl border p-3 text-xs"
      style={{ borderColor: "#d99a00", background: "color-mix(in srgb, #f5b301 14%, transparent)" }}
    >
      <div className="text-sm font-semibold">Diqqat! Aks holda model buzilib chiqadi</div>
      <ul className="mt-1 list-disc pl-5">
        {WARNINGS.map((text) => <li key={text}>{text}</li>)}
      </ul>
    </div>
  );
}

function PhotoGuide() {
  return (
    <details className="rounded-xl border p-3 text-xs" style={{ borderColor: "var(--border)" }}>
      <summary className="cursor-pointer text-sm font-semibold">Qanday rasmga olish kerak?</summary>
      <p className="mt-2" style={{ color: "var(--muted)" }}>
        AI rasmlardan shaklni yasaydi, ko‘ringan joylarga sizning suratingiz ko‘chiriladi. Ko‘rinmagan joyni AI taxmin
        qiladi, shuning uchun xaridorga o‘lcham va ko‘rinish taxminiy deb ko‘rsatiladi.
      </p>
      {GUIDE.map(([title, items]) => (
        <div key={title} className="mt-2">
          <div className="font-semibold">{title}</div>
          <ul className="mt-1 list-disc pl-5">
            {items.map((text) => <li key={text}>{text}</li>)}
          </ul>
        </div>
      ))}
    </details>
  );
}

export default function Ai3dFields({ value, onChange }) {
  const [over, setOver] = useState(""); // ustiga rasm sudrab kelingan katak
  const [notice, setNotice] = useState("");
  const gridRef = useRef(null);
  const hovered = useRef("");

  // birinchi rasm tanlangan katakka, qolganlari keyingi bo'sh kataklarga
  const place = (start, files) => {
    const images = [...files].filter((f) => ACCEPTED.includes(f.type));
    setNotice(images.length < files.length ? "Faqat JPG, PNG yoki WEBP rasm qabul qilinadi." : "");
    if (!images.length) return;
    const keys = AI_VIEWS.map((v) => v[0]);
    const from = Math.max(0, keys.indexOf(start));
    const free = [...keys.slice(from + 1), ...keys.slice(0, from)].filter((k) => !value.photos[k]);
    const photos = { ...value.photos };
    [start || keys.find((k) => !value.photos[k]), ...free].slice(0, images.length).forEach((key, i) => {
      if (key) photos[key] = { file: images[i], preview: URL.createObjectURL(images[i]) };
    });
    onChange({ ...value, photos });
  };

  const clear = (key) => {
    URL.revokeObjectURL(value.photos[key]?.preview);
    const photos = { ...value.photos };
    delete photos[key];
    onChange({ ...value, photos });
  };

  // Ctrl+V: sichqoncha turgan katakka, bo'lmasa birinchi bo'sh katakka
  const placeRef = useRef(place);
  useEffect(() => {
    placeRef.current = place;
  });
  useEffect(() => {
    const onPaste = (e) => {
      const files = e.clipboardData?.files;
      if (!files?.length || !gridRef.current?.isConnected) return;
      e.preventDefault();
      placeRef.current(hovered.current, files);
    };
    document.addEventListener("paste", onPaste);
    return () => document.removeEventListener("paste", onPaste);
  }, []);

  // katakdan tashqariga tashlangan rasm sahifani almashtirib yubormasin
  const stop = (e) => e.preventDefault();

  return (
    <div className="flex w-full flex-col gap-3" onDragOver={stop} onDrop={stop}>
      <PhotoWarnings />
      <PhotoGuide />
      <p className="text-xs" style={{ color: "var(--muted)" }}>
        Rasmni katakka sudrab tashlang, Ctrl+V bilan qo‘ying yoki bosib tanlang. Bir nechtasini birga tashlasa
        bo‘ladi — ketma-ket kataklarga tushadi.
      </p>
      {notice && <div className="error">{notice}</div>}
      <div ref={gridRef} className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {AI_VIEWS.map(([key, title, hint]) => (
          <label
            key={key}
            className="relative flex aspect-square cursor-pointer flex-col items-center justify-center overflow-hidden rounded-xl border-2 border-dashed p-2 text-center"
            style={{
              borderColor: over === key || value.photos[key] ? "var(--primary)" : "var(--border)",
              background: over === key ? "color-mix(in srgb, var(--primary) 22%, transparent)" : undefined,
            }}
            onMouseEnter={() => { hovered.current = key; }}
            onMouseLeave={() => { hovered.current = ""; }}
            onDragOver={(e) => {
              e.preventDefault();
              setOver(key);
            }}
            onDragLeave={(e) => {
              if (!e.currentTarget.contains(e.relatedTarget)) setOver("");
            }}
            onDrop={(e) => {
              e.preventDefault();
              e.stopPropagation();
              setOver("");
              place(key, e.dataTransfer.files);
            }}
          >
            {value.photos[key] ? (
              <>
                <img src={value.photos[key].preview} alt={title} className="absolute inset-0 h-full w-full object-contain" />
                <span className="badge absolute left-1.5 top-1.5">{title} ✓</span>
                <button
                  type="button"
                  className="absolute right-1.5 top-1.5 flex h-7 w-7 items-center justify-center rounded-full"
                  style={{ background: "rgba(0,0,0,.6)", color: "#fff" }}
                  aria-label={`${title} rasmini olib tashlash`}
                  title="Olib tashlash"
                  onClick={(e) => {
                    e.preventDefault(); // katak (label) fayl oynasini ochib yubormasin
                    e.stopPropagation();
                    clear(key);
                  }}
                >
                  <X size={15} />
                </button>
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
              accept={ACCEPTED.join(",")}
              className="sr-only"
              aria-label={`${title} rasmi`}
              onChange={(e) => {
                const file = e.target.files[0];
                if (file) place(key, [file]);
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
