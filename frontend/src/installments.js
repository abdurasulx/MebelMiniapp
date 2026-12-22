import { useEffect, useState } from "react";
import { api } from "./api";

// Nasiya narxi (docs/NASIYA_UZUM_API.md §12):
//   sotuvchi narxi F  ->  provayder komissiyasi qoplanadi va VIDA ustamasi qo'shiladi:
//   base = F x factor   (factor = (1 + VIDA%) / (1 - komissiya%))
//   mijoz provayderga to'laydi: total = base x (1 + markup%),  oylik = total / oylar.
// Stavkalar serverdan olinadi (/installments/rates/, komissiya ko'rsatilmaydi);
// server hali yangilanmagan bo'lsa quyidagi taxminiy qiymatlar ishlatiladi.
// DIQQAT: faqat Uzum 3 oy (komissiya 10%, ustama 0%) tasdiqlangan, qolgani taxminiy.
const F10 = 1.04 / 0.9;

export const FALLBACK_RATES = {
  vida_markup_percent: 4,
  providers: {
    uzum: {
      // Server nasiyani yoqqandagina (rates endpointi `available: true` qaytarsa) buyurtma berish
      // mumkin. Server yangilanmagan bo'lsa buyurtma tugmasi o'chiq: aks holda so'rov oddiy
      // (naqd) buyurtma bo'lib ketardi.
      available: false,
      estimated: true,
      terms: { 3: { factor: F10, markup: 0 }, 6: { factor: F10, markup: 26 }, 12: { factor: F10, markup: 44 } },
    },
    anor: {
      available: false,
      estimated: true,
      terms: { 3: { factor: 1.04, markup: 12 }, 6: { factor: 1.04, markup: 20 }, 12: { factor: 1.04, markup: 35 }, 24: { factor: 1.04, markup: 60 } },
    },
  },
};

export const PROVIDERS = {
  uzum: { name: "Uzum Nasiya", logo: "/providers/uzum-nasiya.svg" },
  anor: { name: "Anorbank", logo: "/providers/anor.svg" },
};

/** Bitta muddat bo'yicha hisob (butun so'm). */
export function quote(price, term, months) {
  const base = price * term.factor;
  const total = Math.round(base * (1 + term.markup / 100));
  return { total, monthly: Math.round(total / months), months };
}

export function useInstallmentRates() {
  const [rates, setRates] = useState(FALLBACK_RATES);
  useEffect(() => {
    let alive = true;
    api("/installments/rates/")
      .then((d) => alive && d?.providers && setRates(d))
      .catch(() => {}); // server yangilanmagan: taxminiy qiymatlar
    return () => {
      alive = false;
    };
  }, []);
  return rates;
}
