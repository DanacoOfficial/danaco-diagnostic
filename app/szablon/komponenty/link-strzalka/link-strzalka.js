import { h, ikona } from "../../wspolne/drzewo-dom.js";

export function linkStrzalka(tekst, adres, klucz) {
  return h("a", { klasa: "link-strzalka", href: adres, klucz: klucz || null }, tekst, ikona("strzalka"));
}
