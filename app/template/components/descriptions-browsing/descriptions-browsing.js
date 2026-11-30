// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";

/* ---------- Przeglądanie opisów strzałkami (statystyki, legendy) ---------- */
const WYKLUCZENIA_PRZEGLADANIA = "table[data-siatka], button, summary, input, a[href], [data-wstega], [data-wykres]";

function opisowaneWKontenerze(kontener) {
  return Array.from(kontener.querySelectorAll("[data-opis],[data-opis-ref]")).filter((el) => el !== kontener && !el.closest(WYKLUCZENIA_PRZEGLADANIA) && el.closest("[data-przegladanie]") === kontener);
}

export function normalizujPrzegladanie(korzen) {
  for (const kontener of korzen.querySelectorAll("[data-przegladanie]")) {
    const lista = opisowaneWKontenerze(kontener);
    if (!lista.length) continue;
    const zapamietany = app.ui.przegladanie.get(kontener.getAttribute("data-klucz"));
    const aktywny = zapamietany !== undefined && zapamietany < lista.length ? zapamietany : 0;
    lista.forEach((el, i) => el.setAttribute("tabindex", i === aktywny ? "0" : "-1"));
  }
}

document.addEventListener("keydown", (e) => {
  if (!["ArrowDown", "ArrowRight", "ArrowUp", "ArrowLeft", "Home", "End"].includes(e.key)) return;
  const cel = e.target;
  if (!cel || !cel.closest || !(cel.hasAttribute("data-opis") || cel.hasAttribute("data-opis-ref"))) return;
  const kontener = cel.closest("[data-przegladanie]");
  if (!kontener || cel === kontener || cel.closest(WYKLUCZENIA_PRZEGLADANIA)) return;
  const lista = opisowaneWKontenerze(kontener);
  const i = lista.indexOf(cel);
  if (i < 0) return;
  let ni = i;
  if (e.key === "ArrowDown" || e.key === "ArrowRight") ni = Math.min(lista.length - 1, i + 1);
  else if (e.key === "ArrowUp" || e.key === "ArrowLeft") ni = Math.max(0, i - 1);
  else if (e.key === "Home") ni = 0;
  else ni = lista.length - 1;
  e.preventDefault();
  lista[i].setAttribute("tabindex", "-1");
  lista[ni].setAttribute("tabindex", "0");
  app.ui.przegladanie.set(kontener.getAttribute("data-klucz"), ni);
  lista[ni].focus();
});

document.addEventListener("focusin", (e) => {
  const cel = e.target;
  const kontener = cel && cel.closest ? cel.closest("[data-przegladanie]") : null;
  if (!kontener || cel === kontener || !(cel.hasAttribute("data-opis") || cel.hasAttribute("data-opis-ref")) || cel.closest(WYKLUCZENIA_PRZEGLADANIA)) return;
  const lista = opisowaneWKontenerze(kontener);
  const i = lista.indexOf(cel);
  if (i < 0) return;
  lista.forEach((el, j) => el.setAttribute("tabindex", j === i ? "0" : "-1"));
  app.ui.przegladanie.set(kontener.getAttribute("data-klucz"), i);
});
