// Telefon/Telegram orqali kirganda tizim yaratgan ichki manzillar foydalanuvchiga ko'rsatilmaydi.
const INTERNAL = /@(phone|telegram)\.local$/i;

export const realEmail = (u) => (u?.email && !INTERNAL.test(u.email) ? u.email : "");

/** Ko'rsatiladigan nom: ism → telefon → haqiqiy email → "VIDA". */
export const displayName = (u) => u?.first_name || u?.phone || realEmail(u) || "VIDA";
