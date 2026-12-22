import { useEffect, useRef, useState } from "react";
import { Check } from "lucide-react";
import { useLocale } from "../locale";
import { SUPPORTED_LOCALES } from "../l10n/strings";
import Flag from "./Flag";

/// Header'dagi til tanlagichi: globus + joriy til kodi; bosilsa ro'yxat ochiladi (Escape/tashqariga bosish yopadi).
export default function LanguageMenu() {
  const { code, setLocale, t } = useLocale();
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return;
    const onDoc = (e) => !ref.current?.contains(e.target) && setOpen(false);
    const onKey = (e) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDoc);
    window.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDoc);
      window.removeEventListener("keydown", onKey);
    };
  }, [open]);
  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={t("profile_language")}
        onClick={() => setOpen(!open)}
        className="flex items-center gap-1 rounded-lg px-2 py-1.5 text-sm font-semibold uppercase transition hover:bg-[var(--surface-muted)]"
      >
        <Flag code={code} size={20} /> {code}
      </button>
      {open && (
        <ul
          role="listbox"
          aria-label={t("profile_language")}
          className="card absolute right-0 top-full z-40 mt-2 flex max-h-[70vh] w-52 flex-col overflow-auto p-1.5"
          style={{ boxShadow: "0 8px 24px rgba(0,0,0,0.12)" }}
        >
          {SUPPORTED_LOCALES.map((l) => (
            <li key={l.code} role="option" aria-selected={code === l.code}>
              <button
                type="button"
                onClick={() => {
                  setLocale(l.code);
                  setOpen(false);
                }}
                className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm transition hover:bg-[var(--surface-muted)]"
                style={code === l.code ? { fontWeight: 700 } : undefined}
              >
                <Flag code={l.code} size={20} />
                <span className="flex-1">{l.nativeName}</span>
                {code === l.code && <Check size={15} aria-hidden="true" />}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
