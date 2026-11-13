import { h } from "./dom-tree.js";
import { dataGodzina, wiekOd } from "./formatting.js";
import { opisStatusu, WYNIKI_ELEMENTU } from "./config-model.js";
import { komunikat } from "../components/message/message.js";
import { plakietka } from "../components/badge/badge.js";

/* ---------- Drobne elementy widoków Danaco Config i repozytorium konfiguracji ---------- */
export function ladowanie(tekst, klucz) {
  return h("p", { klasa: "loading", rola: "status", klucz }, h("span", { klasa: "loading-kolko" }), tekst);
}

export function bladPobierania(tekst, ponow, klucz) {
  return h("div", { klucz }, komunikat("krytyczne", tekst, ponow
    ? h("button", { type: "button", klasa: "button window-przycisk button-obrys button-maly", opis: "Pobiera dane z serwera jeszcze raz. Niczego nie zmienia na serwerze.", onclick: ponow }, "Spróbuj ponownie") : null));
}

export function czasZWiekiem(iso) {
  const kiedy = dataGodzina(iso);
  if (!kiedy) return null;
  const wiek = wiekOd(iso);
  return wiek ? kiedy + " (" + wiek + " temu)" : kiedy;
}

export function plakietkaStatusu(status, klucz) {
  const o = opisStatusu(status);
  return plakietka(o.poziom, o.tekst, o.opis, klucz);
}

export function plakietkaWyniku(wynik, klucz) {
  const o = WYNIKI_ELEMENTU[wynik] || WYNIKI_ELEMENTU.nieweryfikowalny;
  return plakietka(o.poziom, o.tekst, null, klucz);
}
