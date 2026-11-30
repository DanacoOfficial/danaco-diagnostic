// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h, ikona } from "../../common/dom-tree.js";
import { ilosc } from "../../common/formatting.js";
import { opisWiersza, poczatkiZmian, podsumowanieRoznic } from "../../common/differences-model.js";
import { pustyKomunikat } from "../message/message.js";

/* ---------- Różnice tekstu: dodane wiersze na zielono, usunięte na czerwono, ze znakiem i opisem dla czytnika ---------- */
// Dłuższa różnica nie mieści się sensownie na stronie; reszta jest w pliku, a komunikat mówi, ile pominięto.
const MAKS_WIERSZY = 5000;

const aktualnaZmiana = new Map();

function skocz(klucz, kierunek, poczatki) {
  const kontener = document.getElementById(klucz);
  if (!kontener || !poczatki.length) return;
  const biezaca = aktualnaZmiana.has(klucz) ? aktualnaZmiana.get(klucz) : -1;
  const nastepna = (biezaca + kierunek + poczatki.length) % poczatki.length;
  aktualnaZmiana.set(klucz, nastepna);
  const wiersz = kontener.querySelector('[data-roznice-zmiana="' + poczatki[nastepna] + '"]');
  if (!wiersz) return;
  wiersz.scrollIntoView({ block: "center" });
  wiersz.focus({ preventScroll: true });
  const stan = document.getElementById(klucz + "-polozenie");
  if (stan) stan.textContent = "Zmiana " + (nastepna + 1) + " z " + poczatki.length;
}

function wierszRoznicy(w, i, klucz, poczatki) {
  const znak = { "+": "+", "-": "−", "=": " " }[w.t];
  if (w.t === "@") {
    return h("tr", { klasa: "differences-wiersz differences-wiersz-blok", "data-roznice": "hunk", klucz: klucz + "|w|" + i }, h("td", { colspan: "4" }, w.x));
  }
  if (w.t === "~") {
    const ukryte = Number.isFinite(w.ukryte) ? w.ukryte : 0;
    return h("tr", { klasa: "differences-wiersz differences-wiersz-ukryty", "data-roznice": "skipped", klucz: klucz + "|w|" + i }, h("td", { colspan: "4" }, "… " + ilosc(ukryte, "wiersz bez zmian", "wiersze bez zmian", "wierszy bez zmian") + " …"));
  }
  const zmiana = poczatki.indexOf(i);
  return h("tr", {
    klasa: ["differences-wiersz", w.t === "+" && "differences-wiersz-dodany", w.t === "-" && "differences-wiersz-usuniety"], "data-roznice": w.t === "+" ? "added" : (w.t === "-" ? "removed" : "context"), klucz: klucz + "|w|" + i,
    "data-roznice-zmiana": zmiana >= 0 ? String(i) : null, tabindex: zmiana >= 0 ? "-1" : null,
  },
  h("td", { klasa: "differences-numer", "aria-hidden": "true" }, w.s === undefined || w.s === null ? "" : String(w.s)),
  h("td", { klasa: "differences-numer", "aria-hidden": "true" }, w.n === undefined || w.n === null ? "" : String(w.n)),
  h("td", { klasa: "differences-znak", "aria-hidden": "true" }, znak),
  h("td", { klasa: "differences-tekst" }, opisWiersza(w) ? h("span", { klasa: "tylko-czytnik" }, opisWiersza(w) + ": ") : null, h("code", null, w.x === "" ? " " : w.x),
    w.bez_konca_wiersza ? h("span", { klasa: "differences-uwaga" }, " (brak znaku nowego wiersza na końcu)") : null));
}

/* Opcje: klucz (stały, unikalny na stronie), etykieta (nazwa tabeli dla czytnika), wiersze, pusty (tekst, gdy nic się nie zmieniło). */
export function widokRoznic(o) {
  const wiersze = o.wiersze || [];
  const s = podsumowanieRoznic(wiersze);
  if (!wiersze.length || (!s.dodane && !s.usuniete)) return h("div", { klasa: "differences", klucz: o.klucz + "|pusto" }, pustyKomunikat(o.pusty || "Bez różnic.", "info"));
  const widoczne = wiersze.slice(0, MAKS_WIERSZY);
  const poczatki = poczatkiZmian(widoczne);
  const idTabeli = o.klucz.replace(/[^a-z0-9-]/gi, "-") + "-tabela";
  return h("div", { klasa: "differences", klucz: o.klucz },
    h("div", { klasa: "differences-pasek", klucz: o.klucz + "|pasek" },
      h("p", { klasa: "differences-liczby", "data-roznice-summary": "" },
        h("span", { klasa: "differences-liczba-dodanych" }, "+" + s.dodane), " ", h("span", { klasa: "differences-liczba-usunietych" }, "−" + s.usuniete),
        " w ", ilosc(s.zmian, "zmianie", "zmianach", "zmianach")),
      poczatki.length > 1 ? h("div", { klasa: "differences-nawigacja", rola: "group", "aria-label": "Przejście między zmianami" },
        h("button", { type: "button", klasa: "button button-obrys button-maly", opis: "Przewija do poprzedniej serii zmian w tej różnicy.", onclick: () => skocz(idTabeli, -1, poczatki) }, ikona("strzalka-wstecz"), "Poprzednia zmiana"),
        h("button", { type: "button", klasa: "button button-obrys button-maly", opis: "Przewija do następnej serii zmian w tej różnicy.", onclick: () => skocz(idTabeli, 1, poczatki) }, "Następna zmiana", ikona("strzalka")),
        h("span", { klasa: "differences-polozenie", id: idTabeli + "-polozenie", "aria-live": "polite" })) : null),
    h("div", { klasa: "differences-przewijanie", id: idTabeli, tabindex: "0", rola: "region", "aria-label": o.etykieta || "Różnice w pliku" },
      h("table", { klasa: "differences-tabela", "data-roznice-table": "" }, h("caption", { klasa: "tylko-czytnik" }, o.etykieta || "Różnice w pliku"), h("tbody", null, widoczne.map((w, i) => wierszRoznicy(w, i, o.klucz, poczatki))))),
    wiersze.length > MAKS_WIERSZY ? h("p", { klasa: "differences-uwaga", klucz: o.klucz + "|obciete" }, "Pokazano pierwsze " + MAKS_WIERSZY + " z " + wiersze.length + " wierszy.") : null);
}
