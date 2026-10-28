import { app } from "../../common/stale.js";
import { h, ikona } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresObszaru, adresSerwera } from "../../common/routes.js";
import { OBSZARY } from "../../common/areas-registry.js";
import { kolejnoscSerwerow } from "../../common/servers.js";
import { rysujWidok } from "../../common/view-rendering.js";

/* ---------- Panel obszarów serwera ---------- */
export function panelObszarow(nazwa, aktywny, oceny) {
  const serwery = kolejnoscSerwerow();
  return h("nav", { klasa: ["areas", app.ui.obszaryRozwiniete && "areas-rozwiniete"], "aria-label": "Obszary serwera " + nazwa, klucz: "obszary" },
    serwery.length > 1 ? h("div", { klasa: "areas-przelacznik-serwera", klucz: "obszary|serwery" }, serwery.map((n) => h("a", {
      klasa: "areas-pigulka", href: aktywny ? adresObszaru(n, aktywny) : adresSerwera(n), "aria-current": n === nazwa ? "page" : null, klucz: "obszary|serwer|" + n,
    }, ikona("serwer"), n))) : null,
    h("button", {
      type: "button", klasa: "button button-obrys areas-rozwin", "aria-expanded": app.ui.obszaryRozwiniete ? "true" : "false", "aria-controls": "lista-obszarow",
      klucz: "obszary|rozwin", opis: OPISY.przyciski.obszary,
      onclick: () => { app.ui.obszaryRozwiniete = !app.ui.obszaryRozwiniete; rysujWidok({ nowaStrona: false }); },
    }, "Obszary serwera (" + OBSZARY.length + ")", ikona("szewron")),
    h("ul", { klasa: "areas-lista", id: "lista-obszarow", klucz: "obszary|lista" }, OBSZARY.map((o) => {
      const z = oceny && oceny[o.id] ? oceny[o.id].znacznik : null;
      return h("li", { klucz: "obszary|" + o.id }, h("a", {
        klasa: "areas-link", href: adresObszaru(nazwa, o.id), "aria-current": aktywny === o.id ? "page" : null,
      }, o.tytul, z ? h("span", { klasa: ["header-znacznik-liczby", z.poziom && "header-znacznik-liczby-" + z.poziom], etykieta: z.etykieta || null }, z.tekst) : null));
    })));
}
