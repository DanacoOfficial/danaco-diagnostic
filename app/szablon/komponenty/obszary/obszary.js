import { app } from "../../wspolne/stale.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresObszaru, adresSerwera } from "../../wspolne/trasy.js";
import { OBSZARY } from "../../wspolne/rejestr-obszarow.js";
import { kolejnoscSerwerow } from "../../wspolne/serwery.js";
import { rysujWidok } from "../../wspolne/rysowanie-widoku.js";

/* ---------- Panel obszarów serwera ---------- */
export function panelObszarow(nazwa, aktywny, oceny) {
  const serwery = kolejnoscSerwerow();
  return h("nav", { klasa: ["obszary", "obszary-przyklejone", app.ui.obszaryRozwiniete && "obszary-rozwiniete"], etykieta: "Obszary serwera " + nazwa, klucz: "obszary" },
    serwery.length > 1 ? h("div", { klasa: "obszary-przelacznik-serwera", klucz: "obszary|serwery" }, serwery.map((n) => h("a", {
      klasa: "obszary-pigulka", href: aktywny ? adresObszaru(n, aktywny) : adresSerwera(n), "aria-current": n === nazwa ? "page" : null, klucz: "obszary|serwer|" + n,
    }, ikona("serwer"), n))) : null,
    h("button", {
      type: "button", klasa: "przycisk przycisk-obrys obszary-rozwin", "aria-expanded": app.ui.obszaryRozwiniete ? "true" : "false", "aria-controls": "lista-obszarow",
      klucz: "obszary|rozwin", opis: OPISY.przyciski.obszary,
      onclick: () => { app.ui.obszaryRozwiniete = !app.ui.obszaryRozwiniete; rysujWidok({ nowaStrona: false }); },
    }, "Obszary serwera (" + OBSZARY.length + ")", ikona("szewron")),
    h("ul", { klasa: "obszary-lista", id: "lista-obszarow", klucz: "obszary|lista" }, OBSZARY.map((o) => {
      const z = oceny && oceny[o.id] ? oceny[o.id].znacznik : null;
      return h("li", { klucz: "obszary|" + o.id }, h("a", {
        klasa: "obszary-link", href: adresObszaru(nazwa, o.id), "aria-current": aktywny === o.id ? "page" : null,
      }, o.tytul, z ? h("span", { klasa: ["naglowek-znacznik-liczby", z.poziom && "naglowek-znacznik-liczby-" + z.poziom], etykieta: z.etykieta || null }, z.tekst) : null));
    })));
}
