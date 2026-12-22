import { useState } from "react";
import { Check, Sparkles } from "lucide-react";
import InfoDialog from "./InfoDialog";

const STYLE = {
  pro: { bg: "#DFF1E4", fg: "#206743", Icon: Check, label: "PRO", title: "O‘lchamlarni sotuvchi tasdiqlagan" },
  ai_generated: { bg: "#EDE7FC", fg: "#644098", Icon: Sparkles, label: "AI Generated", title: "Taxminiy o‘lchamlar" },
};

/** Server hisoblagan belgi matnlari (barcha platformalarda bir xil). Foizni klient o'zi qo'shmaydi. */
export function badgeText(badge, { accuracy, modelIsAi } = {}) {
  if (badge === "pro") {
    return (
      <>
        <p>Sotuvchi mahsulotning ko‘rsatilgan o‘lchamlarini tekshirgan va ularning to‘g‘riligi uchun javobgar.</p>
        {modelIsAi && <p className="mt-2">Model AI yordamida yaratilgan.</p>}
        <p className="mt-2" style={{ color: "#53655C" }}>
          AR rejimida kamera yoki sirtni aniqlash tufayli tasvirda farq bo‘lishi mumkin. PRO tasdig‘i mahsulot kartasidagi raqamlarga tegishli.
        </p>
      </>
    );
  }
  if (badge === "ai_generated") {
    return accuracy ? (
      <p>
        3D modelni sun’iy intellekt yaratgan. O‘lchamlar taxminan {accuracy}% aniqlikda hisoblangan. Haqiqiy o‘lchamlar
        taxminan {100 - accuracy}% ga farq qilishi mumkin. Joy tor bo‘lsa, buyurtmadan oldin o‘lchamlarni sotuvchidan aniqlashtiring.
      </p>
    ) : (
      <p>3D modelni sun’iy intellekt yaratgan. O‘lchamlar taxminiy. Buyurtmadan oldin ularni sotuvchidan aniqlashtiring.</p>
    );
  }
  return <p>O‘lchamlar tasdiqlanmagan.</p>;
}

/** Katalog/mahsulot kartasidagi belgi. Bosish mahsulotni ochmaydi, izoh oynasini ochadi. */
export default function DimensionBadge({ badge, accuracy = null, modelIsAi = false, compact = false }) {
  const [open, setOpen] = useState(false);
  const st = STYLE[badge];
  if (!st) return null;
  const { Icon } = st;
  return (
    <>
      <button
        type="button"
        aria-label={st.title}
        onClick={(e) => {
          e.preventDefault();
          e.stopPropagation();
          setOpen(true);
        }}
        className="inline-flex items-center gap-1 rounded-full text-xs font-bold"
        style={{ background: st.bg, color: st.fg, padding: compact ? "3px 8px" : "6px 10px", minHeight: compact ? undefined : 32 }}
      >
        <Icon size={12} /> {st.label}
      </button>
      {open && (
        <InfoDialog title={st.title} onClose={() => setOpen(false)}>
          {badgeText(badge, { accuracy, modelIsAi })}
        </InfoDialog>
      )}
    </>
  );
}
