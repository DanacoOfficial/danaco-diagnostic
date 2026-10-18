import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";

function statystyka(x) {
  const wartosc = x.wartosc === null || x.wartosc === undefined || x.wartosc === "" ? "—" : x.wartosc;
  const zawartosc = [
    h("span", { klasa: ["k-liczba statystyki-k-liczba", x.slowna && "statystyki-slowna"] }, wartosc, x.jednostka ? h("small", null, " " + x.jednostka) : null),
    h("span", { klasa: "k-etykieta statystyki-k-etykieta" }, x.etykieta),
    x.plakietka || null,
    x.kontekst ? h("span", { klasa: "k-maly" }, x.kontekst) : null,
    // Klasa `zmiana-okresu` nie ma reguły CSS (wygląd daje `k-maly`): to uchwyt scenariusza przeglądarkowego odwiedzin, do zmiany razem z nim.
    x.zmiana ? h("span", { klasa: "k-maly zmiana-okresu", opis: OPISY.odwiedziny.zmiana }, x.zmiana + " wobec poprzedniego okresu") : null,
  ];
  if (x.adres) {
    return h("a", {
      klasa: "statystyki-statystyka statystyki-statystyka-link", href: x.adres, klucz: "stat|" + x.etykieta, opis: x.opis || null,
      onclick: x.dziala ? (e) => { e.preventDefault(); x.dziala(); } : null,
    }, zawartosc, ikona("szewron-podwojny", "szewron statystyki-szewron"));
  }
  return h("div", { klasa: "statystyki-statystyka", klucz: "stat|" + x.etykieta, opis: x.opis || null, tabindex: x.opis ? "-1" : null }, zawartosc);
}

export function statystyki(lista, etykieta) {
  if (!lista || !lista.length) return null;
  return h("section", { klasa: "statystyki", etykieta: etykieta || "Najważniejsze liczby", klucz: "statystyki", "data-przegladanie": "" }, lista.filter(Boolean).map(statystyka));
}
