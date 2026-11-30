// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { PROGI_DOMYSLNE, app } from "./stale.js";
import { pobierz } from "./formatting.js";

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

/* Dyski zajęte co najmniej tak jak w alarmie: od progu ostrzeżenia `progi.dysk_proc` (ustawienia przez stan), jedno źródło progów dla alarmu i Centrum napraw. */
export function dyskiZajete(st) {
  const prog = progi().dysk_proc;
  return (Array.isArray(st && st.dyski) ? st.dyski : []).filter((d) => d && ["uwaga", "krytyczne"].includes(stopien(Number(d.uzycie_proc), prog)));
}

export function gorszy(a, b) {
  if (a === null || a === undefined) return b === undefined ? null : b;
  if (b === null || b === undefined) return a;
  return (PORZADEK_STOPNI[a] || 0) >= (PORZADEK_STOPNI[b] || 0) ? a : b;
}

export const ETYKIETY_STOPNI = { ok: "W normie", uwaga: "Uwaga", krytyczne: "Krytyczne" };

export const IKONY_POZIOMU = { ok: "ok", uwaga: "uwaga", krytyczne: "krytyczne", info: "info", neutralna: "neutralna" };
