import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import { ETYKIETY_STOPNI, IKONY_POZIOMU } from "../../wspolne/oceny.js";

export function plakietka(poziom, tekst, opis, klucz, wariant) {
  const p = IKONY_POZIOMU[poziom] ? poziom : "neutralna";
  return h("span", { klasa: ["plakietka", "plakietka-" + p, wariant && "plakietka-" + wariant], opis, klucz }, ikona(IKONY_POZIOMU[p]), tekst);
}

export function plakietkaOceny(poziom, klucz) {
  return plakietka(poziom, ETYKIETY_STOPNI[poziom] || "W normie", OPISY.stany.ocena[poziom] || OPISY.stany.ocena.ok, klucz);
}

export function brakDanych() {
  return h("span", { klasa: "brak", etykieta: "brak danych", opis: "Brak danych: usługa nie zdołała tego odczytać albo wartość nie dotyczy tej pozycji." }, "—");
}
