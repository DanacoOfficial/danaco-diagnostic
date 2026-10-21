import { app } from "../../wspolne/stale.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresObszaru, adresSerwera } from "../../wspolne/trasy.js";
import { OBSZARY } from "../../wspolne/rejestr-obszarow.js";
import { kolejnoscSerwerow, znacznikSerwera } from "../../wspolne/serwery.js";
import { rysujWidok } from "../../wspolne/rysowanie-widoku.js";
import { wezelZnacznika } from "../naglowek/naglowek.js";
import { grupySpisuObszarow, nazwaObszaruWMenu, obszaryScalone } from "./obszary-model.js";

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
  return h("li", { klucz: "obszary|" + o.id }, h("a", { klasa: "obszary-link", href: adresObszaru(nazwa, o.id), "aria-current": biezacy ? "page" : null, "data-obszar": o.id },
    nazwaObszaruWMenu(o.id, o.tytul), wezelZnacznika(obszaryZnacznik(oceny, o.id))));
}

export function panelObszarow(nazwa, aktywny, oceny) {
  const serwery = kolejnoscSerwerow();
  const grupy = grupySpisuObszarow(OBSZARY.map((o) => o.id));
  const liczba = grupy.reduce((suma, g) => suma + g.obszary.length, 0);
  return h("nav", { klasa: ["obszary", app.ui.obszaryRozwiniete && "obszary-rozwiniete"], "aria-label": "Obszary serwera " + nazwa, klucz: "obszary" },
    serwery.length > 1 ? h("div", { klasa: "obszary-przelacznik-serwera", klucz: "obszary|serwery", rola: "group", "aria-label": "Serwer" }, serwery.map((n) => h("a", {
      klasa: "obszary-pigulka", href: aktywny ? adresObszaru(n, aktywny) : adresSerwera(n), "aria-current": n === nazwa ? "page" : null, klucz: "obszary|serwer|" + n,
    }, ikona("serwer"), h("span", { klasa: "obszary-pigulka-nazwa" }, n), wezelZnacznika(znacznikSerwera(n))))) : null,
    h("button", {
      type: "button", klasa: "przycisk przycisk-obrys obszary-rozwin", "aria-expanded": app.ui.obszaryRozwiniete ? "true" : "false", "aria-controls": "lista-obszarow",
      klucz: "obszary|rozwin", opis: OPISY.przyciski.obszary,
      onclick: () => { app.ui.obszaryRozwiniete = !app.ui.obszaryRozwiniete; rysujWidok({ nowaStrona: false }); },
    }, "Obszary serwera (" + liczba + ")", ikona("szewron")),
    h("div", { klasa: "obszary-lista", id: "lista-obszarow", klucz: "obszary|lista" }, grupy.map((g) => h("section", { klasa: "obszary-grupa", klucz: "obszary|grupa|" + g.id, "data-grupa": g.id, "aria-label": g.label },
      h("p", { klasa: "obszary-grupa-tytul k-etykieta", "aria-hidden": "true" }, g.label),
      h("ul", { klasa: "obszary-grupa-lista" }, g.obszary.map((id) => obszaryLink(nazwa, aktywny, oceny, OBSZARY.find((o) => o.id === id))))))));
}
