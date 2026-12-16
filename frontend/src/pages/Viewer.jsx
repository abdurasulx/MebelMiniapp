import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Lock, Unlock, Link2 } from "lucide-react";
import { api } from "../api";
import ModelSceneViewer from "../components/ModelSceneViewer";

const VISIBILITY_BADGE = {
  public: { label: "Ochiq", icon: Unlock },
  restricted: { label: "Cheklangan", icon: Link2 },
  private: { label: "Yopiq", icon: Lock },
};

/**
 * Mustaqil 3D-viewer sahifasi — bazissoft.ru uslubida ulashiladigan havola.
 * /viewer/:token — login/portal talab qilinmaydi (ko'rinuvchanlikka qarab
 * backend ruxsat/rad javob beradi).
 */
export default function Viewer() {
  const { token } = useParams();
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [needsLogin, setNeedsLogin] = useState(false);
  const [selectedVariantId, setSelectedVariantId] = useState(null);

  useEffect(() => {
    api(`/viewer/${token}/`)
      .then((d) => {
        setData(d);
        setSelectedVariantId((d.variants || []).find((v) => v.is_current)?.id ?? null);
      })
      .catch((e) => {
        setError(e.message);
        setNeedsLogin(!!e.body?.requires_login);
      });
  }, [token]);

  const selectedVariant = (data?.variants || []).find((v) => v.id === selectedVariantId);
  // Variantning o'z faylini yuklamasa (masalan faqat rangi farqli, geometriya
  // bir xil), umumiy mahsulot modeliga tushamiz.
  const activeGlb = (selectedVariant?.has_own_model && selectedVariant.glb_url) || data?.glb_url;
  const aiModel = selectedVariant?.has_own_model ? selectedVariant.is_ai_generated : data?.is_ai_generated;

  if (error) {
    return (
      <div
        className="flex min-h-screen flex-col items-center justify-center gap-3 p-6 text-center"
        style={{ background: "#17110e", color: "var(--text)" }}
      >
        <Lock size={36} style={{ color: "var(--muted)" }} />
        <h1 className="text-lg font-bold">Kirish mumkin emas</h1>
        <p className="max-w-sm text-sm" style={{ color: "var(--muted)" }}>{error}</p>
        {needsLogin && (
          <a href="/login" className="btn btn-brand mt-2">Tizimga kirish</a>
        )}
      </div>
    );
  }

  if (!data) {
    return (
      <div
        className="flex min-h-screen items-center justify-center"
        style={{ background: "#17110e", color: "var(--muted)" }}
      >
        Yuklanmoqda…
      </div>
    );
  }

  return (
    <div className="flex h-screen flex-col" style={{ background: "#17110e" }}>
      <div className="flex shrink-0 items-center justify-between px-5 py-4">
        <div>
          <div className="text-sm font-bold text-white">{data.product_name}</div>
          <div className="text-xs" style={{ color: "#9a9aa5" }}>
            {(selectedVariant?.name || data.variant_name) && `${selectedVariant?.name || data.variant_name} · `}
            {data.company_name}
          </div>
          {aiModel && (
            <div className="mt-1 text-xs" style={{ color: "#d4f06b" }}>
              AI yordamida rasmlardan yaratilgan model — o‘lcham va ko‘rinish taxminiy
            </div>
          )}
        </div>
        {(() => {
          const v = VISIBILITY_BADGE[data.visibility];
          const VIcon = v?.icon;
          return (
            <span
              className="inline-flex items-center gap-1 rounded-full px-3 py-1 text-xs font-bold"
              style={{ background: "var(--primary)", color: "var(--primary-deep)" }}
            >
              {VIcon && <VIcon size={13} />} {v?.label}
            </span>
          );
        })()}
      </div>
      {data.variants?.length > 1 && (
        <div className="flex shrink-0 gap-2 overflow-x-auto px-5 pb-3">
          {data.variants.map((v) => (
            <button
              key={v.id}
              onClick={() => setSelectedVariantId(v.id)}
              className="inline-flex shrink-0 items-center gap-2 rounded-full px-3 py-1.5 text-xs font-semibold transition"
              style={
                v.id === selectedVariantId
                  ? { background: "var(--primary)", color: "var(--primary-deep)" }
                  : { background: "#1c1c28", color: "#c8c8d4", border: "1px solid #2a2a38" }
              }
            >
              {v.color_hex && (
                <span
                  className="h-3 w-3 rounded-full"
                  style={{ background: v.color_hex, border: "1px solid rgba(255,255,255,.35)" }}
                />
              )}
              {v.name}
            </button>
          ))}
        </div>
      )}
      <div className="min-h-0 flex-1 px-4 pb-4">
        <ModelSceneViewer
          key={aiModel ? "ai" : "pro"}
          initialMode={aiModel ? "textured" : "textured_lines"}
          glb={activeGlb}
          alt={data.product_name}
          style={{ height: "100%", width: "100%", background: "#16161f" }}
        />
      </div>
    </div>
  );
}
