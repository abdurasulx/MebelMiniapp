import { useEffect, useRef } from "react";
import { createPortal } from "react-dom";
import { X } from "lucide-react";

/** Pastdan (mobil) / markazda (keng ekran) ochiladigan oyna. Escape yopadi, fokus qaytariladi. */
export default function InfoDialog({ title, onClose, children, actions }) {
  const ref = useRef(null);
  useEffect(() => {
    const prev = document.activeElement;
    ref.current?.focus();
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      prev?.focus?.();
    };
  }, [onClose]);
  // Portal: kartadagi transform/overflow `fixed` joylashuvni buzmasin; React hodisalari
  // portal orqali ota <Link>ga ham ko'tariladi, shuning uchun bosishlar shu yerda to'xtatiladi.
  return createPortal(
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 sm:items-center sm:p-4"
      onClick={(e) => {
        e.preventDefault();
        e.stopPropagation();
        onClose();
      }}
    >
      <div
        ref={ref}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="flex max-h-[85vh] w-full max-w-md flex-col gap-3 overflow-auto rounded-t-3xl bg-white p-5 outline-none sm:rounded-3xl"
        onClick={(e) => {
          e.preventDefault();
          e.stopPropagation();
        }}
      >
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-lg font-bold">{title}</h3>
          <button type="button" aria-label="Yopish" onClick={onClose} className="p-2">
            <X size={18} />
          </button>
        </div>
        <div className="text-sm" style={{ overflowWrap: "anywhere" }}>{children}</div>
        <div className="flex flex-wrap gap-2">
          {actions}
          <button type="button" className="btn btn-brand" onClick={onClose}>
            Tushunarli
          </button>
        </div>
      </div>
    </div>,
    document.body
  );
}
