import { useState } from "react";
import { api } from "../api";
import InfoDialog from "./InfoDialog";
import DimensionBadge from "./DimensionBadge";

const STATEMENT =
  "Ushbu variantning o‘lchamlarini tekshirdim. Ularning haqiqiy mahsulotga mosligi uchun javobgarlikni o‘z zimmamga olaman.";

/// Firma kabineti: variant o'lchamlarini tasdiqlash (PRO) yoki tasdiqni qaytarib olish.
/// Belgini server hisoblaydi; o'lcham yoki model o'zgarsa tasdiq o'zi bekor bo'ladi.
export default function DimensionConfirm({ productId, variant, onDone }) {
  const [open, setOpen] = useState(false);
  const [agree, setAgree] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const base = `/products/${productId}/variants/${variant.id}/confirm-dimensions/`;

  const run = async (method, body) => {
    setBusy(true);
    setError("");
    try {
      await api(base, { method, body });
      setOpen(false);
      setAgree(false);
      onDone?.();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const pro = variant.dimension_badge === "pro";
  return (
    <span style={{ display: "inline-flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
      {variant.dimension_badge ? (
        <DimensionBadge badge={variant.dimension_badge} accuracy={variant.accuracy_percent} modelIsAi={variant.model_is_ai} compact />
      ) : (
        <span style={{ fontSize: 12.5, opacity: 0.7 }}>Tasdiqlanmagan</span>
      )}
      {pro ? (
        <button type="button" className="btn" disabled={busy} onClick={() => run("DELETE")}>
          Tasdiqni bekor qilish
        </button>
      ) : (
        <button type="button" className="btn" onClick={() => setOpen(true)}>
          O‘lchamlarni tasdiqlash
        </button>
      )}
      {error && !open && <span style={{ color: "#c53030", fontSize: 12 }}>{error}</span>}
      {open && (
        <InfoDialog title="O‘lchamlarni tasdiqlash" onClose={() => setOpen(false)}>
          <p>
            Eni {variant.width} m, bo‘yi {variant.height} m, chuqurligi {variant.depth} m. 3D model masshtabini tekshiring.
            O‘lcham yoki model o‘zgarsa tasdiq bekor bo‘ladi.
          </p>
          <label className="mt-3 flex items-start gap-2">
            <input type="checkbox" checked={agree} onChange={(e) => setAgree(e.target.checked)} />
            <span>{STATEMENT}</span>
          </label>
          {error && <p className="mt-2 text-red-600">{error}</p>}
          <button
            type="button"
            className="btn btn-brand mt-3"
            disabled={!agree || busy}
            onClick={() => run("POST", { agree: true })}
          >
            {busy ? "Saqlanmoqda…" : "Tasdiqlayman"}
          </button>
        </InfoDialog>
      )}
    </span>
  );
}
