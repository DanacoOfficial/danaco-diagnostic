import { h, ikona } from "../../common/dom-tree.js";

export function linkStrzalka(tekst, adres, klucz) {
  return h("a", { klasa: "arrow-link", href: adres, klucz: klucz || null }, tekst, ikona("strzalka"));
}
