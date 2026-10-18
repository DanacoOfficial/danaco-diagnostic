import { h } from "./drzewo-dom.js";
import { ETYKIETY_RYZYKA } from "./dla-obszarow.js";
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

/* Uwaga pod różnicami zatwierdzenia, któremu usługa odcięła końcówkę (limit odpowiedzi 64 KB): jeden tekst dla historii miejsc i historii zasobów. */
export function uwagaOPrzycieciu(przyciete, klucz) {
  return przyciete ? h("p", { klasa: "k-maly", klucz }, "Różnice przycięto do 64 KB.") : null;
}

const OCENY_RYZYKA = { niskie: "ok", srednie: "uwaga", wysokie: "krytyczne" };

/* Plakietka poziomu ryzyka zmiany z odpowiedzi usługi (`{poziom, powod}`): „Ryzyko: średnie” z polskimi znakami, a poziom spoza listy to ostrzeżenie „Ryzyko: nieznane”. */
export function plakietkaRyzyka(ryzyko, klucz) {
  const poziom = ryzyko && ryzyko.poziom;
  return plakietka(OCENY_RYZYKA[poziom] || "uwaga", "Ryzyko: " + (ETYKIETY_RYZYKA[poziom] || "nieznane"), (ryzyko && ryzyko.powod) || null, klucz);
}

const OPCJE_AUTORA = [["wlasciciel", "Przygotowałem tę zmianę sam"], ["agent", "Zmianę przygotował agent, ja ją zatwierdzam"]];

/* Wybór autora zmiany (właściciel albo agent) jako grupa przełączników radiowych. `przedrostek` to przedrostek klas komponentu (`<przedrostek>-zestaw`, `<przedrostek>-opcja`
   mają style w jego arkuszu), `nazwaPola` — atrybut `name` przełączników, `wartosc` — wybrana opcja, `przyWyborze(wartosc)` — wywołanie po zmianie wyboru,
   `podpowiedz` — opcjonalne objaśnienie pod przełącznikami. */
export function wyborAutora(przedrostek, nazwaPola, wartosc, przyWyborze, podpowiedz) {
  return h("fieldset", { klasa: przedrostek + "-zestaw", klucz: nazwaPola }, h("legend", null, "Kto przygotował zmianę"),
    OPCJE_AUTORA.map(([opcja, tekst]) => h("label", { klasa: przedrostek + "-opcja", klucz: nazwaPola + "|" + opcja },
      h("input", { type: "radio", name: nazwaPola, value: opcja, checked: wartosc === opcja ? true : null, onchange: () => przyWyborze(opcja) }), h("span", null, tekst))),
    podpowiedz ? h("p", { klasa: "pole-podpowiedz" }, podpowiedz) : null);
}
