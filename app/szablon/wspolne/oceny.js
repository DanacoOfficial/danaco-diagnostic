import { PROGI_DOMYSLNE, app } from "./stale.js";
import { pobierz } from "./formatowanie.js";

/* ---------- Oceny, plakietki, mierniki ---------- */
export function progi() {
  const z = pobierz(app.stan, "progi");
  return Object.assign({}, PROGI_DOMYSLNE, z && typeof z === "object" ? z : {});
}

const PORZADEK_STOPNI = { ok: 0, info: 0, uwaga: 1, krytyczne: 2 };

export function stopien(wartosc, para, odwrotnie) {
  if (!Number.isFinite(wartosc) || !Array.isArray(para) || para.length < 2) return null;
  const uwaga = para[0];
  const krytyczne = para[1];
  if (odwrotnie) {
    if (wartosc <= krytyczne) return "krytyczne";
    if (wartosc <= uwaga) return "uwaga";
    return "ok";
  }
  if (wartosc >= krytyczne) return "krytyczne";
  if (wartosc >= uwaga) return "uwaga";
  return "ok";
}

export function gorszy(a, b) {
  if (a === null || a === undefined) return b === undefined ? null : b;
  if (b === null || b === undefined) return a;
  return (PORZADEK_STOPNI[a] || 0) >= (PORZADEK_STOPNI[b] || 0) ? a : b;
}

export const ETYKIETY_STOPNI = { ok: "W normie", uwaga: "Ostrzeżenie", krytyczne: "Krytyczne" };

export const IKONY_POZIOMU = { ok: "ok", uwaga: "uwaga", krytyczne: "krytyczne", info: "info", neutralna: "neutralna" };
