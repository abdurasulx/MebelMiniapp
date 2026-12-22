// Savat — localStorage'da (market portal, tez/oflayn ishlashi uchun), lekin
// foydalanuvchi tizimga kirgan bo'lsa serverga (`/cart-items/`) ham
// ko'chiriladi — bu qurilmalar orasida emas, balki qidiruv/asosiy sahifa
// reytingiga "savatda turgan aktivligi" signali sifatida ishlatiladi
// (qarang backend apps/products/views.py). Har bir lokal band muvaffaqiyatli
// serverga yozilgach `serverId`ni saqlaydi — keyingi o'zgartirish/o'chirish
// shu ID orqali serverga ham yetkaziladi.
import { safeLocal } from "./storage";
import { api, getTokens } from "./api";

const KEY = "cart";

export function getCart() {
  try {
    return JSON.parse(safeLocal.getItem(KEY)) || [];
  } catch {
    return [];
  }
}

function save(items) {
  safeLocal.setItem(KEY, JSON.stringify(items));
  window.dispatchEvent(new Event("cart-changed"));
}

export function addToCart(item) {
  const items = getCart();
  const same = items.find(
    (i) =>
      i.variantId === item.variantId &&
      i.width === item.width &&
      i.height === item.height &&
      i.depth === item.depth
  );
  if (same) {
    same.qty += item.qty;
    save(items);
    if (same.serverId) {
      api(`/cart-items/${same.serverId}/`, { method: "PATCH", body: { quantity: same.qty } }).catch(() => {});
    } else {
      syncAdd(same, items);
    }
  } else {
    // Yangi mahsulot faqat joriy belgilangan firma bilan bir xil bo'lsa belgilanadi (buyurtma bitta firmadan).
    const locked = lockedCompanyId(items);
    item.selected = locked === null || locked === item.companyId;
    items.push(item);
    save(items);
    syncAdd(item, items);
  }
}

function syncAdd(item, items) {
  if (!getTokens()) return;
  api("/cart-items/", {
    method: "POST",
    body: {
      product: item.productId,
      variant: item.variantId,
      width: item.width,
      height: item.height,
      depth: item.depth,
      quantity: item.qty,
    },
  })
    .then((res) => {
      item.serverId = res.id;
      save(items);
    })
    .catch(() => {});
}

export function removeFromCart(index) {
  const items = getCart();
  const [removed] = items.splice(index, 1);
  save(items);
  if (removed?.serverId) {
    api(`/cart-items/${removed.serverId}/`, { method: "DELETE" }).catch(() => {});
  }
}

export function setQty(index, qty) {
  const items = getCart();
  items[index].qty = Math.max(1, qty);
  save(items);
  const serverId = items[index].serverId;
  if (serverId) {
    api(`/cart-items/${serverId}/`, { method: "PATCH", body: { quantity: items[index].qty } }).catch(() => {});
  }
}

export function clearCart() {
  save([]);
  if (getTokens()) {
    api("/cart-items/clear/", { method: "DELETE" }).catch(() => {});
  }
}

export const itemSubtotal = (i) => Math.round(i.m3Price * i.width * i.height * i.depth * i.qty);
export const cartTotal = (items) => items.reduce((s, i) => s + itemSubtotal(i), 0);
export const cartCount = (items) => items.reduce((s, i) => s + i.qty, 0);

// ---- Belgilash: buyurtma BITTA firmadan, faqat belgilangan mahsulotlar yuboriladi ----
export const isSelected = (i) => i.selected !== false;
export const selectedItems = (items) => items.filter(isSelected);
export const lockedCompanyId = (items) => items.find(isSelected)?.companyId ?? null;
export const canSelect = (items, item) => {
  const locked = lockedCompanyId(items);
  return locked === null || locked === item.companyId;
};

/** Faqat birinchi belgilangan firma belgilangan qoladi (eski saqlangan savat uchun). */
export function normalizeSelection() {
  const items = getCart();
  const locked = lockedCompanyId(items);
  let changed = false;
  items.forEach((i) => {
    if (i.selected === undefined) {
      i.selected = true;
      changed = true;
    }
    if (locked !== null && i.companyId !== locked && i.selected) {
      i.selected = false;
      changed = true;
    }
  });
  if (changed) save(items);
}

export function toggleItem(index) {
  const items = getCart();
  const item = items[index];
  if (!isSelected(item) && !canSelect(items, item)) return;
  item.selected = !isSelected(item);
  save(items);
}

export function setCompanySelected(companyId, value) {
  const items = getCart();
  const group = items.filter((i) => i.companyId === companyId);
  if (value && group.length && !canSelect(items, group[0])) return;
  group.forEach((i) => {
    i.selected = value;
  });
  save(items);
}

/** Buyurtma berilgan mahsulotlarni savatdan olib tashlaydi; navbatdagi firma avtomatik belgilanadi. */
export function removeOrdered(done) {
  const doneKeys = new Set(done.map((i) => `${i.variantId}|${i.width}|${i.height}|${i.depth}`));
  const items = getCart();
  const removed = items.filter((i) => doneKeys.has(`${i.variantId}|${i.width}|${i.height}|${i.depth}`));
  const rest = items.filter((i) => !removed.includes(i));
  if (rest.length && !rest.some(isSelected)) {
    const next = rest[0].companyId;
    rest.forEach((i) => {
      i.selected = i.companyId === next;
    });
  }
  save(rest);
  removed.forEach((r) => {
    if (r.serverId) api(`/cart-items/${r.serverId}/`, { method: "DELETE" }).catch(() => {});
  });
}
