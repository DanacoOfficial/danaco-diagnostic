import { tablica } from "../../wspolne/formatowanie.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { ryzykoPlakietka } from "../../wspolne/dla-obszarow.js";

function ograniczeniaPanelu(lista) {
  const l = tablica(lista);
  return l.length ? h("ul", { klasa: "panel-akcji-ograniczenia", klucz: "ograniczenia" }, l.map((x) => h("li", { klucz: "ograniczenie|" + x.tekst }, h("strong", null, x.tekst + ": "), x.powod))) : null;
}

export function panelAkcji(o) {
  return h("section", { klasa: "panel-akcji", "aria-labelledby": "co-mozesz-zrobic", klucz: "panel-akcji" },
    h("h2", { klasa: "k-tytul-karty", id: "co-mozesz-zrobic" }, "Co możesz zrobić"),
    o.blokada
      ? h("div", { klasa: "panel-akcji-blokada" }, ikona("blokada"), h("div", null, h("p", null, o.blokada), o.zamiast ? h("p", { klasa: "k-maly" }, o.zamiast) : null, ograniczeniaPanelu(o.ograniczenia)))
      : [
        o.zdanie ? h("p", null, o.zdanie) : null,
        o.ryzyko ? h("p", { klasa: "plakietka-probki" }, ryzykoPlakietka(o.ryzyko.poziom), h("span", { klasa: "k-maly" }, o.ryzyko.powod)) : null,
        o.cofniecie ? h("p", { klasa: "k-maly" }, h("strong", null, "Czy da się cofnąć: "), o.cofniecie) : null,
        o.przycisk || null,
        o.przyciski ? h("div", { klasa: "panel-akcji-przyciski", klucz: "przyciski" }, o.przyciski) : null,
        o.blokadaNapraw ? h("p", { klasa: "komunikat-uwaga-naprawy" }, ikona("blokada"), "Przycisk jest wyłączony: " + o.blokadaNapraw) : null,
        ograniczeniaPanelu(o.ograniczenia),
      ]);
}
