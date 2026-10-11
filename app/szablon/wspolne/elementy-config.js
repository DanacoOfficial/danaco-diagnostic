import { h } from "./drzewo-dom.js";
import { dataGodzina, wiekOd } from "./formatowanie.js";
import { opisStatusu, WYNIKI_ELEMENTU } from "./config-model.js";
import { komunikat } from "../komponenty/komunikat/komunikat.js";
import { plakietka } from "../komponenty/plakietka/plakietka.js";

/* ---------- Drobne elementy widoków Danaco Config i repozytorium konfiguracji ---------- */
export function ladowanie(tekst, klucz) {
  return h("p", { klasa: "ladowanie", rola: "status", klucz }, h("span", { klasa: "ladowanie-kolko" }), tekst);
}

export function bladPobierania(tekst, ponow, klucz) {
  return h("div", { klucz }, komunikat("krytyczne", tekst, ponow
    ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", opis: "Pobiera dane z serwera jeszcze raz. Niczego nie zmienia na serwerze.", onclick: ponow }, "Spróbuj ponownie") : null));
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
