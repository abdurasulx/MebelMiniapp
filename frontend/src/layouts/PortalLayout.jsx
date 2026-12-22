import { displayName } from "../userDisplay";
import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { LogOut, Menu, Sofa } from "lucide-react";
import { useAuth } from "../auth";
import { POSITIONS, setActivePosition } from "../positions";
import { useTheme } from "../theme";
import { BRAND_NAME } from "../portal";
import BrandLogo from "../components/BrandLogo";
import ThemeSwitch from "../components/ThemeSwitch";
import NotificationBell from "../components/NotificationBell";

/** Avatar + ism/kompaniya/tema/chiqish — avval hammasi qatorda alohida-alohida
 * ko'rsatilib, tor ekranda (va hatto kengida ham) chalkash/siqilgan ko'rinardi.
 * Endi bitta avatar tugmasi, bosilganda ochiladigan kichik menyu ichida. */
function UserMenu({ user, dark, onToggleTheme, onLogout }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);

  useEffect(() => {
    if (!open) return;
    const onClickOutside = (e) => {
      if (ref.current && !ref.current.contains(e.target)) setOpen(false);
    };
    document.addEventListener("mousedown", onClickOutside);
    return () => document.removeEventListener("mousedown", onClickOutside);
  }, [open]);

  if (!user) return null;

  return (
    <div className="relative" ref={ref}>
      <button
        className="flex h-9 w-9 items-center justify-center rounded-full text-sm font-bold"
        style={{ background: "var(--brand-cta-bg)", color: "var(--brand-cta-text)" }}
        onClick={() => setOpen((v) => !v)}
        aria-label="Foydalanuvchi menyusi"
      >
        {displayName(user).replace("+", "")[0].toUpperCase()}
      </button>
      {open && (
        <div
          className="card absolute right-0 top-full z-30 mt-2 flex w-56 flex-col gap-1 p-2"
          style={{ boxShadow: "0 8px 24px rgba(0,0,0,0.12)" }}
        >
          <div className="px-2 py-1.5">
            <div className="truncate text-sm font-medium">{displayName(user)}</div>
            <div className="truncate text-xs" style={{ color: "var(--muted)" }}>
              {user.company?.name || user.role}
            </div>
          </div>
          <div className="flex items-center justify-between rounded-lg px-2 py-1.5 text-sm" style={{ borderTop: "1px solid var(--border)" }}>
            <span>Qorong'i rejim</span>
            <ThemeSwitch dark={dark} onToggle={onToggleTheme} />
          </div>
          <button
            onClick={onLogout}
            className="btn-ghost inline-flex items-center gap-1.5 !justify-start text-sm"
            style={{ color: "var(--danger)", borderTop: "1px solid var(--border)" }}
          >
            <LogOut size={15} /> Chiqish
          </button>
        </div>
      )}
    </div>
  );
}

/**
 * ERP uslubidagi layout (Dream ERP tuzilishiga mos): chapda brend sidebar
 * (light: cream, dark: jigarrang) guruhlangan menyu bilan, tepada topbar.
 * menu: [{to, icon, label, end, soon, group}] — `group` bo'yicha kichik
 * sarlavhalar ostida bo'linadi (masalan "Asosiy", "Boshqaruv").
 * activePosition: multi-role xodimning hozir tanlagan roli.
 */
export default function PortalLayout({ title, menu, activePosition, onSwitchPosition, showNotifications }) {
  const { user, logout } = useAuth();
  const { dark, toggle } = useTheme();
  const [open, setOpen] = useState(false);
  const location = useLocation();

  const current =
    menu.find((m) =>
      m.end ? location.pathname === m.to : location.pathname.startsWith(m.to)
    )?.label || title;

  const groups = [];
  for (const item of menu) {
    const key = item.group || "";
    let g = groups.find((x) => x.key === key);
    if (!g) {
      g = { key, items: [] };
      groups.push(g);
    }
    g.items.push(item);
  }

  return (
    <div className="flex h-screen overflow-hidden">
      {/* Sidebar — desktopda mustaqil o'z holicha scroll bo'ladi (butun
          sahifa bilan birga emas), shuning uchun uzun ro'yxatli
          sahifalarda ham navigatsiya doim ko'rinib turadi. */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 flex-col overflow-y-auto p-4 transition-transform lg:sticky lg:top-0 lg:flex lg:h-screen lg:translate-x-0 ${
          open ? "flex translate-x-0" : "hidden lg:flex -translate-x-full"
        }`}
        style={{ background: "var(--brand-surface)", borderRight: "1px solid var(--border)" }}
      >
        <div className="mb-8 flex items-center gap-2 px-2 pt-2">
          <img src="/logo-mark.png" alt="" width={30} height={30} className="rounded-md" />
          <div>
            <div className="text-sm" style={{ color: "var(--brand-surface-text)" }}>
              <BrandLogo />
            </div>
            <div className="text-xs" style={{ color: "var(--brand-surface-muted)" }}>
              {title}
            </div>
          </div>
        </div>
        <nav className="flex flex-1 flex-col gap-1 overflow-y-auto">
          {groups.map((g) => (
            <div key={g.key}>
              {g.key && <div className="side-group-label">{g.key}</div>}
              {g.items.map((m) => (
                <NavLink
                  key={m.to}
                  to={m.to}
                  end={m.end}
                  className={({ isActive }) => `side-link ${isActive ? "active" : ""}`}
                  onClick={() => setOpen(false)}
                >
                  <m.icon size={17} />
                  {m.label}
                  {m.soon && (
                    <span
                      className="ml-auto rounded-full px-2 py-0.5 text-[10px]"
                      style={{
                        background: "color-mix(in srgb, var(--brand-surface-text) 12%, transparent)",
                        color: "var(--brand-surface-muted)",
                      }}
                    >
                      tez orada
                    </span>
                  )}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="px-2 pb-2 text-xs" style={{ color: "var(--brand-surface-muted)" }}>
          © {new Date().getFullYear()} {BRAND_NAME}
        </div>
      </aside>

      {/* Overlay (mobil) */}
      {open && (
        <div className="fixed inset-0 z-30 bg-black/40 lg:hidden" onClick={() => setOpen(false)} />
      )}

      {/* Content — o'zining alohida scroll konteksti, sidebar bilan
          sinxronlanmaydi. */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <header
          className={`flex shrink-0 items-center gap-3 px-4 py-3 lg:px-6 ${open ? "z-20 lg:z-[35]" : "z-[35]"}`}
          style={{
            background: "var(--card)",
            borderBottom: "1px solid var(--border)",
          }}
        >
          <button
            className="rounded-lg p-2 text-lg lg:hidden"
            onClick={() => setOpen(true)}
            aria-label="Menyu"
          >
            <Menu size={20} />
          </button>
          <h1 className="text-lg font-semibold">{current}</h1>
          {/* Menyu (drawer) mobilda ochiq bo'lganda bu boshqaruvlar
              (bildirishnoma, tema, chiqish va h.k.) qorong'ilashtirilgan
              fon ustida hamon to'liq yorqin/aniq ko'rinib, chalkash va
              "singan" taassurot qoldirardi — endi shu holatda yashiriladi. */}
          <div className={`ml-auto ${open ? "hidden lg:flex" : "flex"} items-center gap-2`}>
            {activePosition && (
              <select
                className="input !w-auto !py-1.5 text-xs"
                value={activePosition}
                onChange={(e) => {
                  setActivePosition(e.target.value);
                  onSwitchPosition?.(e.target.value);
                }}
                title="Rolni almashtirish"
              >
                {(user?.positions || []).map((p) => (
                  <option key={p} value={p}>
                    {POSITIONS[p]?.label || p}
                  </option>
                ))}
              </select>
            )}
            {showNotifications && <NotificationBell />}
            <UserMenu user={user} dark={dark} onToggleTheme={toggle} onLogout={logout} />
          </div>
        </header>
        <main className="portal-main flex-1 overflow-y-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
