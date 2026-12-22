import { safeLocal } from "./storage";
import { PORTAL } from "./portal";

const BASE = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000/api/v1";

// Ilova versiyasi nazorati (apps/app_versions): faqat mijozlar saytida
// (market) yuboriladi — admin/firma portallari hech qachon bloklanmasin
// (aks holda SuperAdmin xato "Blocked" belgini o'zi qaytara olmay qolardi).
export const APP_VERSION = typeof __APP_VERSION__ !== "undefined" ? __APP_VERSION__ : "0.0.0";
export const sendsVersionHeaders = PORTAL === "market";
function versionHeaders() {
  return sendsVersionHeaders ? { "X-App-Version": APP_VERSION, "X-App-Platform": "web" } : {};
}

/** Versiya siyosatini so'raydi (loginsiz). Xatoda/portal market bo'lmasa null. */
export async function fetchAppPolicy() {
  if (!sendsVersionHeaders) return null;
  try {
    const res = await fetch(`${BASE}/app/version/`, { headers: versionHeaders() });
    if (res.status === 426) return await res.json();
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  }
}

export function getTokens() {
  try {
    return JSON.parse(safeLocal.getItem("tokens")) || null;
  } catch {
    return null;
  }
}

export function setTokens(tokens) {
  if (tokens) safeLocal.setItem("tokens", JSON.stringify(tokens));
  else safeLocal.removeItem("tokens");
}

export async function refreshAccess() {
  const tokens = getTokens();
  if (!tokens?.refresh) return null;
  const res = await fetch(`${BASE}/auth/token/refresh/`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...versionHeaders() },
    body: JSON.stringify({ refresh: tokens.refresh }),
  });
  if (!res.ok) {
    try {
      setTokens(null);
    } catch {
      /* storage yopiq — baribir sessiya tugaganini bildiramiz */
    }
    // Faqat tokenni tozalash yetarli emas — `AuthProvider`dagi `user` holati
    // xotirada eskirgan holda qolib ketardi (masalan sahifa ochilgandan keyin
    // sessiya orada tugab qolsa): UI hamon "kirgan" ko'rsatib turar, lekin
    // har qanday himoyalangan so'rov (like, savat va h.k.) 401 bilan
    // muvaffaqiyatsiz tugab, sababi hech qayerda tushuntirilmasdi ("like
    // ishlamayabdi" kabi noaniq shikoyatlarga sabab bo'lgan). Shu event
    // orqali `AuthProvider` darhol `user`ni `null`ga tushiradi.
    window.dispatchEvent(new Event("auth:session-expired"));
    return null;
  }
  const data = await res.json();
  setTokens(data);
  return data.access;
}

export async function api(path, { method = "GET", body, isForm = false } = {}) {
  // DRF pagination'ning `next`/`previous` maydonlari to'liq absolyut URL
  // qaytaradi (masalan "http://host/api/v1/products/?page=2") — shuni
  // to'g'ridan-to'g'ri shu yerga uzatish mumkin bo'lishi uchun, BASE prefiksi
  // faqat path hali to'liq URL bo'lmagan holatdagina qo'shiladi.
  const url = /^https?:\/\//.test(path) ? path : `${BASE}${path}`;
  const doFetch = async (access) => {
    const headers = { ...versionHeaders() };
    if (access) headers.Authorization = `Bearer ${access}`;
    if (body && !isForm) headers["Content-Type"] = "application/json";
    return fetch(url, {
      method,
      headers,
      body: body ? (isForm ? body : JSON.stringify(body)) : undefined,
    });
  };

  let res = await doFetch(getTokens()?.access);
  if (res.status === 401 && getTokens()?.refresh) {
    const access = await refreshAccess();
    if (access) res = await doFetch(access);
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (res.status === 426 && data?.code === "APP_UPDATE_REQUIRED") {
    window.dispatchEvent(new CustomEvent("app:update-required", { detail: data }));
  }
  if (!res.ok) {
    // DRF qo'lda `ValidationError("xabar")` ko'tarilganda javob tanasi
    // to'g'ridan-to'g'ri `["xabar"]` bo'ladi ("detail" kaliti YO'Q — DRF
    // `exc.detail` ro'yxat bo'lganda uni o'rab qo'ymaydi) — buni hisobga
    // olmasa "0: xabar" kabi tushunarsiz matn ko'rsatilib qolardi.
    const msg =
      (Array.isArray(data) && data.length ? data[0] : null) ||
      data?.detail ||
      (data && typeof data === "object"
        ? Object.entries(data)
            .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : v}`)
            .join("; ")
        : "Xatolik yuz berdi");
    const err = new Error(msg);
    err.body = data;
    err.status = res.status;
    throw err;
  }
  return data;
}


/** Himoyalangan faylni (Authorization bilan) ochish: `path` — API ildizidan ("/verification-documents/<id>/download/"). */
export async function openProtectedFile(path) {
  const get = (access) =>
    fetch(`${BASE}${path}`, { headers: { ...versionHeaders(), ...(access ? { Authorization: `Bearer ${access}` } : {}) } });
  let res = await get(getTokens()?.access);
  if (res.status === 401 && getTokens()?.refresh) {
    const access = await refreshAccess();
    if (access) res = await get(access);
  }
  if (!res.ok) throw new Error("Hujjatni ochib bo'lmadi");
  const url = URL.createObjectURL(await res.blob());
  window.open(url, "_blank", "noopener");
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

/**
 * Fayl yuklash — haqiqiy yuklanish foizi bilan (fetch progress bermaydi, shuning
 * uchun XMLHttpRequest). 401 bo'lsa bir marta token yangilab qayta urinadi.
 * `onProgress(0..100)`.
 */
export function apiUpload(path, formData, { method = "POST", onProgress } = {}) {
  const url = /^https?:\/\//.test(path) ? path : `${BASE}${path}`;
  const send = (access) =>
    new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open(method, url);
      const headers = versionHeaders();
      Object.entries(headers).forEach(([k, v]) => xhr.setRequestHeader(k, v));
      if (access) xhr.setRequestHeader("Authorization", `Bearer ${access}`);
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable && onProgress) onProgress(Math.round((e.loaded / e.total) * 100));
      };
      xhr.onload = () => {
        let data = null;
        try {
          data = xhr.responseText ? JSON.parse(xhr.responseText) : null;
        } catch (_) {
          /* json emas */
        }
        resolve({ status: xhr.status, data });
      };
      xhr.onerror = () => reject(new Error("Tarmoq xatosi. Internetni tekshirib qayta urinib ko'ring."));
      xhr.send(formData);
    });

  return (async () => {
    let res = await send(getTokens()?.access);
    if (res.status === 401 && getTokens()?.refresh) {
      const access = await refreshAccess();
      if (access) res = await send(access);
    }
    if (res.status >= 200 && res.status < 300) {
      if (onProgress) onProgress(100);
      return res.data;
    }
    const data = res.data;
    const msg =
      (Array.isArray(data) && data.length ? data[0] : null) ||
      data?.detail ||
      (data && typeof data === "object"
        ? Object.entries(data)
            .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : v}`)
            .join("; ")
        : "Xatolik yuz berdi");
    const err = new Error(msg);
    err.body = data;
    err.status = res.status;
    throw err;
  })();
}
