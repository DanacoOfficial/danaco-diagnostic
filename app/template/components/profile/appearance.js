// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Wielkość tekstu całej strony (etap C8; program główny) ----------
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
/* ---------- Wielkość tekstu całej strony (program główny) ----------
   Ustawienie tej przeglądarki: wszystkie rozmiary w stylach są w rem, więc skalują się razem. Moduł zostaje w programie głównym, bo zapamiętaną wielkość trzeba zastosować przy starcie strony,
   a formularz „Wygląd” (`profile.js`) jest w pakiecie na żądanie „profile”. */
const KLUCZ_WIELKOSCI_TEKSTU = "danaco-diagnostic-wielkosc-tekstu";
export const WIELKOSCI_TEKSTU = [["90", "Mniejszy (90%)"], ["100", "Standardowy (100%)"], ["112.5", "Większy (112,5%)"], ["125", "Duży (125%)"], ["137.5", "Bardzo duży (137,5%)"]];

export function wielkoscTekstu() {
  try { const w = localStorage.getItem(KLUCZ_WIELKOSCI_TEKSTU); if (WIELKOSCI_TEKSTU.some(([v]) => v === w)) return w; } catch (_) { /* bez pamięci przeglądarki */ }
  return "100";
}

export function zastosujWielkoscTekstu(wartosc) {
  const w = wartosc || wielkoscTekstu();
  document.documentElement.style.fontSize = w === "100" ? "" : w + "%";
  if (wartosc) { try { localStorage.setItem(KLUCZ_WIELKOSCI_TEKSTU, wartosc); } catch (_) { /* bez pamięci przeglądarki */ } }
}
zastosujWielkoscTekstu();
