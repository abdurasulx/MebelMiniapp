import LanguageMenu from "./components/LanguageMenu";
import { useState } from "react";
import { Link, NavLink, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useAuth } from "./auth";
import { useLocale } from "./locale";
import PortalLayout from "./layouts/PortalLayout";
import { BRAND_NAME, PORTAL, portalURLFor } from "./portal";
import BrandLogo from "./components/BrandLogo";
import { getActivePosition, setActivePosition } from "./positions";
import RolePicker from "./pages/firma/RolePicker";
import { useTheme } from "./theme";
import AdminCategories from "./pages/admin/AdminCategories";
import AdminShowcase from "./pages/admin/AdminShowcase";
import AdminCompanies from "./pages/admin/AdminCompanies";
import AdminVerifications from "./pages/admin/AdminVerifications";
import AdminClickTest from "./pages/admin/AdminClickTest";
import AdminDashboard from "./pages/admin/AdminDashboard";
import AdminDeletionRequests from "./pages/admin/AdminDeletionRequests";
import AdminFinance from "./pages/admin/AdminFinance";
import AdminTariffPlans from "./pages/admin/AdminTariffPlans";
import AdminUsers from "./pages/admin/AdminUsers";
import AdminAppVersions from "./pages/admin/AdminAppVersions";
import AdminARStudio from "./pages/admin/AdminARStudio";
import Cart from "./pages/Cart";
import Catalog from "./pages/Catalog";
import CompleteRegistration from "./pages/CompleteRegistration";
import DeleteAccount from "./pages/DeleteAccount";
import Liked from "./pages/Liked";
import PrivacyPolicy from "./pages/PrivacyPolicy";
import Support from "./pages/Support";
import Employees from "./pages/Employees";
import AdminStorage from "./pages/admin/AdminStorage";
import AdminUserStats from "./pages/admin/AdminUserStats";
import FirmaDashboard from "./pages/firma/FirmaDashboard";
import FirmaOrders from "./pages/firma/FirmaOrders";
import FirmaDeliveries from "./pages/firma/FirmaDeliveries";
import { SellerCatalog, SellerOrders } from "./pages/firma/SellerPanel";
import FirmaOrderDetail from "./pages/firma/FirmaOrderDetail";
import FirmaPayroll from "./pages/firma/FirmaPayroll";
import FirmaProduction from "./pages/firma/FirmaProduction";
import FirmaProductDetail from "./pages/firma/FirmaProductDetail";
import FirmaProducts from "./pages/firma/FirmaProducts";
import FirmaSettings from "./pages/firma/FirmaSettings";
import FirmaBilling from "./pages/firma/FirmaBilling";
import FirmaSuppliers from "./pages/firma/FirmaSuppliers";
import FirmaWarehouses from "./pages/firma/FirmaWarehouses";
import FirmaWarehouseDetail from "./pages/firma/FirmaWarehouseDetail";
import Login from "./pages/Login";
import MyOrders from "./pages/MyOrders";
import MyProjects from "./pages/MyProjects";
import ProductDetail from "./pages/ProductDetail";
import Profile from "./pages/Profile";
import ProjectComposer from "./pages/ProjectComposer";
import ProjectViewer from "./pages/ProjectViewer";
import Shop from "./pages/Shop";
import Showcase from "./pages/Showcase";
import Viewer from "./pages/Viewer";
import StoreFooter from "./components/StoreFooter";
import ThemeSwitch from "./components/ThemeSwitch";
import NotificationBell from "./components/NotificationBell";
import { cartCount, getCart } from "./cart";
import { useEffect } from "react";
import {
  LayoutDashboard,
  Factory,
  Users,
  FolderTree,
  Package,
  Wallet,
  Sofa,
  Hammer,
  HardHat,
  Settings,
  Construction,
  ShoppingBag,
  Heart,
  FolderKanban,
  Warehouse,
  TrendingUp,
  Truck,
  UserCircle,
  Banknote,
  Smartphone,
  Sparkles,
  UserX,
  Store,
  BadgeCheck,
  Receipt,
  FlaskConical,
} from "lucide-react";

// Mijoz "Loyihalarim" bo'limi keyinroq yoqiladi: true qilinsa menyu va sahifalar qaytadi.
const SHOW_PROJECTS = false;

const ADMIN_MENU = [
  { to: "/", icon: LayoutDashboard, label: "Dashboard", end: true, group: "Asosiy" },
  { to: "/stats", icon: TrendingUp, label: "Statistika", group: "Asosiy" },
  { to: "/companies", icon: Factory, label: "Kompaniyalar", group: "Boshqaruv" },
  { to: "/verifications", icon: BadgeCheck, label: "Tasdiqlash arizalari", group: "Boshqaruv" },
  { to: "/users", icon: Users, label: "Foydalanuvchilar", group: "Boshqaruv" },
  { to: "/deletion-requests", icon: UserX, label: "Hisob o'chirish so'rovlari", group: "Boshqaruv" },
  { to: "/categories", icon: FolderTree, label: "Kategoriyalar", group: "Boshqaruv" },
  { to: "/showcase", icon: Store, label: "Vitrina (demo)", group: "Boshqaruv" },
  { to: "/tariff-plans", icon: Banknote, label: "Tarif rejalari", group: "Boshqaruv" },
  { to: "/app-versions", icon: Smartphone, label: "Versiya nazorati", group: "Boshqaruv" },
  { to: "/ar-studio", icon: Sparkles, label: "AR Studio PRO", group: "Boshqaruv" },
  { to: "/storage", icon: Warehouse, label: "Fayl saqlash", group: "Boshqaruv" },
  { to: "/click-test", icon: FlaskConical, label: "Click sinovi", group: "Boshqaruv" },
];

const FIRMA_MENU = [
  { to: "/", icon: LayoutDashboard, label: "Dashboard", end: true, group: "Asosiy" },
  { to: "/products", icon: Sofa, label: "Mahsulotlar", group: "Katalog" },
  { to: "/orders", icon: Package, label: "Buyurtmalar", group: "Savdo" },
  { to: "/deliveries", icon: Truck, label: "Yetkazish", group: "Savdo" },
  { to: "/production", icon: Hammer, label: "Ishlab chiqarish", group: "Ishlab chiqarish" },
  { to: "/warehouses", icon: Warehouse, label: "Omborlar", group: "Ishlab chiqarish" },
  { to: "/suppliers", icon: Truck, label: "Ta'minot", group: "Ishlab chiqarish" },
  { to: "/employees", icon: HardHat, label: "Xodimlar", group: "Xodimlar" },
  { to: "/payroll", icon: Wallet, label: "Ish haqi", group: "Xodimlar" },
  { to: "/finance", icon: TrendingUp, label: "Moliya", group: "Savdo" },
  { to: "/billing", icon: Receipt, label: "Market tarifi", group: "Savdo" },
  { to: "/settings", icon: Settings, label: "Sozlamalar", group: "Tizim" },
];

// Xodim (usta) uchun — faqat o'z ishiga tegishli bo'limlar (Dashboard, Buyurtmalar).
// Ishlab chiqarish ham firma egasi/menejer bo'limi: usta o'z topshiriqlari bilan
// mobil ilovada ishlaydi. Xodimlar/Ish
// haqi/Moliya/Sozlamalar/Omborlar/Ta'minot firma egasi darajasidagi
// boshqaruv bo'limlari (maosh, moliya, kompaniya sozlamalari) — xodimga
// ko'rsatilmasligi kerak (backend'da ham shunga mos cheklov qo'yilgan,
// qarang apps/companies/views.py::EmployeeViewSet.get_queryset).
const EMPLOYEE_FIRMA_MENU = FIRMA_MENU.filter((m) =>
  ["/", "/orders"].includes(m.to)
);

// Sotuvchi roli (xodim): bozor katalogi va o'z sotuvlari.
const SELLER_MENU = [
  { to: "/seller", icon: Store, label: "Katalog", end: true, group: "Savdo" },
  { to: "/seller/orders", icon: Package, label: "Sotuvlarim", group: "Savdo" },
];

// Firma egasi darajasidagi bo'limlar (xodimlar/maosh/moliya/sozlamalar/
// omborlar/ta'minot) — menyudan yashirilgan, lekin to'g'ridan-to'g'ri URL
// kiritilsa ham xodim ko'rmasligi kerak (backend baribir bloklaydi, bu esa
// shunchaki chalkash bo'sh/xato sahifa o'rniga toza yo'naltirish beradi).
function OwnerOnly({ children }) {
  const { user } = useAuth();
  if (user?.role === "employee") return <Navigate to="/" replace />;
  return children;
}

// Faqat sotuvchi lavozimidagi xodim (backend ham qayta tekshiradi).
function SellerOnly({ children }) {
  const { user } = useAuth();
  if (user?.role !== "employee" || !(user.positions || []).includes("sotuvchi")) return <Navigate to="/" replace />;
  return children;
}

// Bosh sahifa: sotuvchi rolida — katalogga, qolganlarda — dashboard.
function FirmaHome() {
  const { user } = useAuth();
  if (user?.role === "employee" && getActivePosition() === "sotuvchi") return <Navigate to="/seller" replace />;
  return <FirmaDashboard />;
}

function Protected({ children, roles }) {
  const { user, loading, logout } = useAuth();
  if (loading) return <div className="p-8" style={{ color: "var(--muted)" }}>Yuklanmoqda…</div>;
  if (!user) return <Navigate to="/login" replace />;
  if (roles && !roles.includes(user.role)) {
    const marketURL = portalURLFor("market");
    return (
      <div className="flex min-h-[70vh] items-center justify-center p-4">
        <div className="card flex w-full max-w-sm flex-col items-center gap-3 p-8 text-center">
          <div
            className="flex h-14 w-14 items-center justify-center rounded-full"
            style={{ background: "color-mix(in srgb, var(--primary) 20%, transparent)" }}
          >
            <HardHat size={26} style={{ color: "var(--secondary)" }} />
          </div>
          <h1 className="text-lg font-bold">Kirish faqat xodimlarga</h1>
          <p className="text-sm" style={{ color: "var(--muted)" }}>
            Bu bo'lim faqat firma egasi va xodimlari uchun. Sizning hisobingiz ({user.email}) mijoz sifatida ro'yxatdan o'tgan.
          </p>
          <div className="flex w-full flex-col gap-2">
            {marketURL && (
              <a className="btn btn-brand w-full" href={marketURL}>
                Asosiy saytga o'tish
              </a>
            )}
            <button className="btn w-full" onClick={logout}>
              Chiqish
            </button>
          </div>
        </div>
      </div>
    );
  }
  return children;
}

/** Firma portali: faqat multi-role xodim rolini tanlaydi — bitta kasbi
 * bo'lsa, RolePicker'ni ko'rsatmasdan to'g'ridan-to'g'ri o'sha rol bilan
 * kiritiladi (tanlov keraksiz, bitta variant bo'lgani uchun). */
function FirmaShell() {
  const { user } = useAuth();
  const [active, setActive] = useState(getActivePosition());

  if (user.role === "employee" && user.positions?.length > 0) {
    if (user.positions.length === 1 && active !== user.positions[0]) {
      setActivePosition(user.positions[0]);
      setActive(user.positions[0]);
    } else {
      const valid = active && user.positions.includes(active);
      if (!valid) return <RolePicker onPicked={setActive} />;
    }
  }
  // Yetkazib beruvchi (haydovchi) faqat mobil ilovada ishlaydi.
  if (user.role === "employee" && active === "haydovchi") {
    return <MobileOnlyNotice onSwitched={setActive} />;
  }
  const employeeMenu = active === "sotuvchi" ? SELLER_MENU : EMPLOYEE_FIRMA_MENU;
  return (
    <PortalLayout
      title="Firma kabineti"
      menu={user.role === "employee" ? employeeMenu : FIRMA_MENU}
      activePosition={user.role === "employee" ? active : null}
      onSwitchPosition={setActive}
      showNotifications
    />
  );
}

function MobileOnlyNotice({ onSwitched }) {
  const { user, logout } = useAuth();
  const others = (user.positions || []).filter((p) => p !== "haydovchi");
  return (
    <div className="flex min-h-[70vh] items-center justify-center p-4">
      <div className="card flex w-full max-w-sm flex-col items-center gap-3 p-8 text-center">
        <Truck size={32} style={{ color: "var(--muted)" }} />
        <h2 className="text-lg font-semibold">Yetkazib beruvchi — mobil ilovada</h2>
        <p className="text-sm" style={{ color: "var(--muted)" }}>
          Yetkazib beruvchi topshiriqlari va xarita faqat Vida Market mobil ilovasida ishlaydi.
        </p>
        {others.length > 0 && (
          <button
            className="btn w-full"
            onClick={() => {
              setActivePosition(others[0]);
              onSwitched(others[0]);
            }}
          >
            Boshqa rolga o'tish
          </button>
        )}
        <button className="btn-ghost w-full" onClick={logout}>Chiqish</button>
      </div>
    </div>
  );
}

function Soon({ label }) {
  return (
    <div className="card mx-auto max-w-md p-8 text-center">
      <Construction className="mx-auto mb-2" size={32} style={{ color: "var(--muted)" }} />
      <h2 className="mb-1 text-lg font-semibold">{label}</h2>
      <p className="text-sm" style={{ color: "var(--muted)" }}>
        Bu modul tez orada qo'shiladi.
      </p>
    </div>
  );
}

/* ===== Market (mijozlar) ===== */
function MarketLayout({ children }) {
  const { user, logout } = useAuth();
  const { dark, toggle } = useTheme();
  const { t } = useLocale();
  const [count, setCount] = useState(cartCount(getCart()));

  useEffect(() => {
    const onChange = () => setCount(cartCount(getCart()));
    window.addEventListener("cart-changed", onChange);
    return () => window.removeEventListener("cart-changed", onChange);
  }, []);

  return (
    <div className="flex min-h-dvh flex-col">
      <header
        className="sticky top-0 z-40 py-3"
        style={{
          background: "var(--brand-surface)",
          color: "var(--brand-surface-text)",
          // iPhone'dagi notch/Dynamic Island zonasini ham shu fon bilan
          // to'ldiradi — aks holda Safari'da tepada bo'sh/oldingi mazmun
          // ko'rinib qoladigan tirqish paydo bo'lardi (viewport-fit=cover
          // bilan birga, qarang index.html).
          paddingTop: "calc(0.75rem + env(safe-area-inset-top))",
          borderBottom: "1px solid var(--border)",
        }}
      >
        <div className="mx-auto flex page-wide items-center justify-between gap-3 px-4 lg:px-8">
        <Link to="/" className="flex shrink-0 items-center gap-2 font-bold">
          <img src="/logo-mark.png" alt="" width={26} height={26} className="rounded-md" /> <BrandLogo />
        </Link>
        <nav className="flex items-center gap-1 text-sm">
          <NavLink to="/" end className={({ isActive }) => `top-link ${isActive ? "active" : ""}`}>
            {t("nav_catalog")}
          </NavLink>
          {user && (
            <>
              <NavLink to="/liked" aria-label={t("nav_likes")} className={({ isActive }) => `top-link flex items-center gap-1.5 ${isActive ? "active" : ""}`}>
                <Heart size={18} /> <span className="hidden lg:inline">{t("nav_likes")}</span>
              </NavLink>
              {SHOW_PROJECTS && (
                <NavLink to="/projects" aria-label={t("nav_projects")} className={({ isActive }) => `top-link flex items-center gap-1.5 ${isActive ? "active" : ""}`}>
                  <FolderKanban size={18} /> <span className="hidden lg:inline">{t("nav_projects")}</span>
                </NavLink>
              )}
              <NavLink to="/orders" className={({ isActive }) => `top-link ${isActive ? "active" : ""}`}>
                {t("nav_orders")}
              </NavLink>
              <NavLink to="/profile" aria-label={t("nav_profile")} className={({ isActive }) => `top-link flex items-center gap-1.5 ${isActive ? "active" : ""}`}>
                <UserCircle size={18} /> <span className="hidden lg:inline">{t("nav_profile")}</span>
              </NavLink>
            </>
          )}
          {/* Savat va xabarnomalar — bir xil uslub (ikonka + qizil son
              belgisi), yonma-yon guruhlangan, matnli menyu havolalaridan
              ajratib turish uchun. */}
          <div className="flex items-center gap-0.5">
            <NavLink
              to="/cart"
              className={({ isActive }) =>
                `relative flex items-center rounded-lg p-2 transition hover:bg-[var(--surface-muted)] ${isActive ? "active" : ""}`
              }
              aria-label="Savat"
            >
              <ShoppingBag size={18} />
              {count > 0 && (
                <span
                  className="absolute right-0 top-0 flex h-4 min-w-4 items-center justify-center rounded-full px-1 text-[10px] font-bold"
                  style={{ background: "var(--accent)", color: "var(--on-accent)" }}
                >
                  {count > 99 ? "99+" : count}
                </span>
              )}
            </NavLink>
            {user && <NotificationBell surface />}
          </div>
          {user ? (
            <button onClick={logout} className="rounded-lg px-3 py-1.5 transition hover:bg-[var(--surface-muted)]">
              {t("common_logout")}
            </button>
          ) : (
            <Link
              to="/login"
              className="ml-1 rounded-lg px-3 py-1.5 font-medium transition"
              style={{ background: "var(--brand-cta-bg)", color: "var(--brand-cta-text)" }}
            >
              {t("common_login")}
            </Link>
          )}
          <LanguageMenu />
          <ThemeSwitch dark={dark} onToggle={toggle} surface />
        </nav>
        </div>
      </header>
      <main className="flex-1">{children}</main>
      <StoreFooter />
    </div>
  );
}

export default function App() {
  const location = useLocation();
  const { user, loading } = useAuth();

  // Mustaqil 3D-viewer havolasi — qaysi subdomen (portal)dan ochilishidan qat'i
  // nazar, portal chrome'siz to'g'ridan-to'g'ri ko'rsatiladi (bazissoft.ru uslubida).
  if (location.pathname.startsWith("/viewer/")) {
    return (
      <Routes>
        <Route path="/viewer/project/:token" element={<ProjectViewer />} />
        <Route path="/viewer/:token" element={<Viewer />} />
      </Routes>
    );
  }

  if (PORTAL === "admin")
    return (
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route
          element={
            <Protected roles={["platform_admin"]}>
              <PortalLayout title="Platforma boshqaruvi" menu={ADMIN_MENU} />
            </Protected>
          }
        >
          <Route path="/" element={<AdminDashboard />} />
          <Route path="/stats" element={<AdminUserStats />} />
          <Route path="/companies" element={<AdminCompanies />} />
          <Route path="/verifications" element={<AdminVerifications />} />
          <Route path="/click-test" element={<AdminClickTest />} />
          <Route path="/users" element={<AdminUsers />} />
          <Route path="/deletion-requests" element={<AdminDeletionRequests />} />
          <Route path="/categories" element={<AdminCategories />} />
          <Route path="/showcase" element={<AdminShowcase />} />
          <Route path="/tariff-plans" element={<AdminTariffPlans />} />
          <Route path="/app-versions" element={<AdminAppVersions />} />
          <Route path="/ar-studio" element={<AdminARStudio />} />
          <Route path="/storage" element={<AdminStorage />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    );

  if (PORTAL === "firma")
    return (
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route
          element={
            <Protected roles={["company_owner", "employee"]}>
              <FirmaShell />
            </Protected>
          }
        >
          <Route path="/" element={<FirmaHome />} />
          <Route path="/seller" element={<SellerOnly><SellerCatalog /></SellerOnly>} />
          <Route path="/seller/orders" element={<SellerOnly><SellerOrders /></SellerOnly>} />
          <Route path="/products" element={<FirmaProducts />} />
          <Route path="/products/:id" element={<FirmaProductDetail />} />
          <Route path="/employees" element={<OwnerOnly><Employees /></OwnerOnly>} />
          <Route path="/orders" element={<FirmaOrders />} />
          <Route path="/orders/:id" element={<FirmaOrderDetail />} />
          <Route path="/deliveries" element={<OwnerOnly><FirmaDeliveries /></OwnerOnly>} />
          <Route path="/production" element={<OwnerOnly><FirmaProduction /></OwnerOnly>} />
          <Route path="/warehouses" element={<OwnerOnly><FirmaWarehouses /></OwnerOnly>} />
          <Route path="/warehouses/:id" element={<OwnerOnly><FirmaWarehouseDetail /></OwnerOnly>} />
          <Route path="/suppliers" element={<OwnerOnly><FirmaSuppliers /></OwnerOnly>} />
          <Route path="/payroll" element={<OwnerOnly><FirmaPayroll /></OwnerOnly>} />
          <Route path="/finance" element={<OwnerOnly><AdminFinance /></OwnerOnly>} />
          <Route path="/billing" element={<OwnerOnly><FirmaBilling /></OwnerOnly>} />
          <Route path="/settings" element={<OwnerOnly><FirmaSettings /></OwnerOnly>} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    );

  // Google/Telegram orqali yangi hisob ochilgan-u, hali rol/profil
  // to'ldirilmagan bo'lsa — qayerga borishga urinmasin, avval shuni
  // yakunlashi kerak (faqat market'da: Google/Telegram tugmalari,
  // demak yangi-hisob holati, faqat shu yerda paydo bo'ladi).
  if (
    !loading &&
    user &&
    !user.registration_completed &&
    location.pathname !== "/complete-registration"
  ) {
    return <Navigate to="/complete-registration" replace />;
  }

  return (
    <MarketLayout>
      <Routes>
        <Route path="/" element={<Catalog />} />
        <Route path="/demo" element={<Showcase />} />
        <Route path="/privacy" element={<PrivacyPolicy />} />
        <Route path="/support" element={<Support />} />
        <Route path="/delete-account" element={<DeleteAccount />} />
        <Route path="/complete-registration" element={<CompleteRegistration />} />
        <Route path="/products/:id" element={<ProductDetail />} />
        <Route path="/shop/:slug" element={<Shop />} />
        <Route path="/cart" element={<Cart />} />
        <Route
          path="/liked"
          element={
            <Protected>
              <Liked />
            </Protected>
          }
        />
        <Route
          path="/orders"
          element={
            <Protected>
              <MyOrders />
            </Protected>
          }
        />
        <Route
          path="/profile"
          element={
            <Protected>
              <Profile />
            </Protected>
          }
        />
        {/* "Loyihalarim" vaqtincha berkitilgan (SHOW_PROJECTS); yo'l ochiq bo'lsa bosh sahifaga qaytariladi */}
        {SHOW_PROJECTS ? (
          <>
            <Route path="/projects" element={<Protected><MyProjects /></Protected>} />
            <Route path="/projects/:id" element={<Protected><ProjectComposer /></Protected>} />
          </>
        ) : (
          <>
            <Route path="/projects" element={<Navigate to="/" replace />} />
            <Route path="/projects/:id" element={<Navigate to="/" replace />} />
          </>
        )}
        <Route path="/login" element={<Login />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </MarketLayout>
  );
}
