// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { h, ikona } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresObszaru, adresSerwera } from "../../common/routes.js";
import { OBSZARY } from "../../common/areas-registry.js";
import { kolejnoscSerwerow, znacznikSerwera } from "../../common/servers.js";
import { rysujWidok } from "../../common/view-rendering.js";
import { wezelZnacznika } from "../header/header.js";
import { grupySpisuObszarow, nazwaObszaruWMenu, obszaryScalone } from "./areas-model.js";

/* ---------- Panel obszarów serwera: wybór serwera i spis obszarów w grupach zgodnych z menu (Sprzęt, System, Łączność, Bezpieczeństwo, Utrzymanie) ----------
   Nazwy pozycji jak w menu (np. „Naprawy”, „Sesje”), strony scalone w menu podświetlają pozycję, do której należą; znaczniki liczby uwag jak w menu i na kafelkach. */
function obszaryZnacznik(oceny, id) {
  const wlasny = oceny && oceny[id] ? oceny[id].znacznik : null;
  if (wlasny) return wlasny;
  for (const scalony of obszaryScalone(id)) if (oceny && oceny[scalony] && oceny[scalony].znacznik) return oceny[scalony].znacznik;
  return null;
}

function obszaryLink(nazwa, aktywny, oceny, o) {
  const biezacy = aktywny === o.id || obszaryScalone(o.id).includes(aktywny);
  return h("li", { klucz: "obszary|" + o.id }, h("a", { klasa: "areas-link", href: adresObszaru(nazwa, o.id), "aria-current": biezacy ? "page" : null, "data-obszar": o.id },
    nazwaObszaruWMenu(o.id, o.tytul), wezelZnacznika(obszaryZnacznik(oceny, o.id))));
}

export function panelObszarow(nazwa, aktywny, oceny) {
  const serwery = kolejnoscSerwerow();
  const grupy = grupySpisuObszarow(OBSZARY.map((o) => o.id));
  const liczba = grupy.reduce((suma, g) => suma + g.obszary.length, 0);
  return h("nav", { klasa: ["areas", app.ui.obszaryRozwiniete && "areas-rozwiniete"], "aria-label": "Obszary serwera " + nazwa, klucz: "obszary" },
    serwery.length > 1 ? h("div", { klasa: "areas-przelacznik-serwera", klucz: "obszary|serwery", rola: "group", "aria-label": "Serwer" }, serwery.map((n) => h("a", {
      klasa: "areas-pigulka", href: aktywny ? adresObszaru(n, aktywny) : adresSerwera(n), "aria-current": n === nazwa ? "page" : null, klucz: "obszary|serwer|" + n,
    }, ikona("serwer"), h("span", { klasa: "areas-pigulka-nazwa" }, n), wezelZnacznika(znacznikSerwera(n))))) : null,
    h("button", {
      type: "button", klasa: "button button-obrys areas-rozwin", "aria-expanded": app.ui.obszaryRozwiniete ? "true" : "false", "aria-controls": "lista-obszarow",
      klucz: "obszary|rozwin", opis: OPISY.przyciski.obszary,
      onclick: () => { app.ui.obszaryRozwiniete = !app.ui.obszaryRozwiniete; rysujWidok({ nowaStrona: false }); },
    }, "Obszary serwera (" + liczba + ")", ikona("szewron")),
    h("div", { klasa: "areas-lista", id: "lista-obszarow", klucz: "obszary|lista" }, grupy.map((g) => h("section", { klasa: "areas-grupa", klucz: "obszary|grupa|" + g.id, "data-grupa": g.id, "aria-label": g.label },
      h("p", { klasa: "areas-grupa-tytul k-etykieta", "aria-hidden": "true" }, g.label),
      h("ul", { klasa: "areas-grupa-lista" }, g.obszary.map((id) => obszaryLink(nazwa, aktywny, oceny, OBSZARY.find((o) => o.id === id))))))));
}
