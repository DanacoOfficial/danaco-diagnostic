import { tekstLub } from "../../wspolne/formatowanie.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";

export function komunikat(poziom, tekst, dodatki) {
  return h("div", { klasa: ["komunikat", poziom === "uwaga" ? null : poziom && "komunikat-" + poziom], rola: poziom === "krytyczne" ? "alert" : null },
    ikona(poziom === "info" ? "info" : (poziom === "krytyczne" ? "krytyczne" : "uwaga")), h("div", null, h("p", null, tekst), dodatki || null));
}

export function pustyKomunikat(tekst, poziom) {
  return h("p", { klasa: "komunikat-pusty" }, ikona(poziom || "ok"), tekst);
}

export function niedostepna(obiekt) {
  if (obiekt && typeof obiekt === "object" && obiekt.dostepne === false) {
    return komunikat("uwaga", "Nie udało się odczytać: " + tekstLub(obiekt.powod, "źródło danych nie odpowiada").replace(/\.$/, "") + ".");
  }
  return null;
}
