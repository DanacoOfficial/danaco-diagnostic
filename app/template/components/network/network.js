// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { trescObszaruZPakietu } from "../../common/on-demand-package.js";
import { liczba, tablica } from "../../common/formatting.js";
import { ETYKIETY_OCENY_OBSZARU } from "../../common/for-areas.js";

/* ---------- Sieć ---------- */
export const ETYKIETY_ROLI = { publiczny: "Internet", vrack: "Sieć vRack OVH", wireguard: "Tunel danaco-vrack", kontenery: "Kontenery", inne: "Inne" };

export const PORZADEK_ROLI = { publiczny: 0, vrack: 1, wireguard: 2, inne: 3, kontenery: 4 };

export const STAN_INTERFEJSU = { dziala: ["ok", "Działa"], wylaczony: ["uwaga", "Wyłączony"], brak: ["krytyczne", "Nie istnieje"] };

export const DROGI = { wireguard: "Tunel danaco-vrack", ssh: "SSH (zapasowa)", brak: "Brak połączenia" };

export function siecSerwera(st) {
  const s0 = st.siec;
  return s0 && typeof s0 === "object" && s0.dostepne !== false ? s0 : null;
}

/* Serwer pokazywany w skrócie: pierwszy, który nie odpowiada, a gdy odpowiadają wszystkie — pierwszy z listy. Nazwa pojawia się przy więcej niż jednym sąsiedzie. */
function sasiadWiodacy(sasiedzi) {
  return sasiedzi.find((n) => !n.osiagalny) || sasiedzi[0];
}

function nazwaSasiada(sasiedzi, n) {
  return sasiedzi.length > 1 && typeof n.serwer === "string" ? "Serwer " + n.serwer : "Drugi serwer";
}

export function ocenaObszaruSiec(ctx) {
  const siec = siecSerwera(ctx.st);
  if (!siec) return { poziom: "uwaga", fakt: "Brak danych o sieci" };
  const sasiedzi = tablica(siec.sasiedzi).filter((n) => n && typeof n === "object");
  const brakuje = sasiedzi.filter((n) => !n.osiagalny).length;
  const wazne = tablica(siec.interfejsy).filter((i) => i && ["publiczny", "vrack", "wireguard"].includes(i.rola) && i.stan !== "dziala").length;
  const n0 = sasiadWiodacy(sasiedzi);
  const poziom = brakuje ? "krytyczne" : (wazne ? "uwaga" : "ok");
  return {
    poziom,
    fakt: n0 ? (n0.osiagalny ? nazwaSasiada(sasiedzi, n0) + " odpowiada " + (n0.droga === "wireguard" ? "przez tunel" : "przez SSH") + (Number.isFinite(n0.opoznienie_ms) ? " (" + liczba(n0.opoznienie_ms, 1) + " ms)" : "") : nazwaSasiada(sasiedzi, n0) + " nie odpowiada") : "Brak danych o drugim serwerze",
    znacznik: poziom === "ok" ? null : { tekst: "!", poziom, etykieta: ETYKIETY_OCENY_OBSZARU[poziom] },
  };
}

/* Treść obszaru jest w pakiecie „obszary” (`network-view.js`); do czasu jego załadowania — komunikat, po błędzie — ponowienie. */
export function trescSiec(ctx) { return trescObszaruZPakietu(ctx, "trescSieciWidok", "Sieć", "siec"); }
