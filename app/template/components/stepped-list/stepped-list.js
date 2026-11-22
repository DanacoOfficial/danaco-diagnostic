// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { ilosc } from "../../common/formatting.js";
import { h, id, ikona } from "../../common/dom-tree.js";
import { tabela } from "../table/table.js";
import { OPISY } from "../../common/descriptions.js";
import { zapiszMiejsce } from "../../common/browser-history.js";
import { rysujWidok } from "../../common/view-rendering.js";

/* ---------- Lista stopniowa: „Pokaż kolejne”, „Pokaż wszystkie”, „Zwiń listę” ---------- */
function liczbaWidocznych(klucz, n, start) {
  const zapis = app.ui.listy[klucz];
  if (zapis === "wszystkie") return n;
  return Math.min(n, Number.isFinite(zapis) ? Math.max(zapis, start) : start);
}

export function ustawListe(klucz, wartosc, fokus) {
  app.ui.listy[klucz] = wartosc;
  app.ui.fokusPo = fokus;
  zapiszMiejsce();
  rysujWidok({ nowaStrona: false });
}

function stanListy(widocznych, n) {
  if (widocznych >= n) return n === 1 ? "Widoczna 1 pozycja" : "Widoczne wszystkie " + ilosc(n, "pozycja", "pozycje", "pozycji");
  return "Widoczne " + widocznych + " z " + ilosc(n, "pozycji", "pozycji", "pozycji");
}

export function listaStopniowa(o) {
  const n = o.elementy.length;
  const widocznych = liczbaWidocznych(o.klucz, n, o.start);
  const poprzednio = app.ui.fokusPo && app.ui.fokusPo.klucz === o.klucz && Number.isFinite(app.ui.fokusPo.indeks) ? app.ui.fokusPo.indeks : null;
  const tresc = o.buduj(o.elementy.slice(0, widocznych), poprzednio);
  if (n <= o.start) return [tresc];
  const pozostalo = n - widocznych;
  const krok = Math.min(o.krok, pozostalo);
  const przyciski = [];
  if (pozostalo > 0) {
    przyciski.push(h("button", {
      type: "button", klasa: "button button-obrys button-maly", klucz: o.klucz + "|wiecej", "data-wiecej": o.klucz, opis: OPISY.przyciski.pokazWiecej,
      onclick: () => ustawListe(o.klucz, widocznych + krok, { klucz: o.klucz, indeks: widocznych }),
    }, "Pokaż kolejne " + krok));
    if (pozostalo > o.krok) {
      przyciski.push(h("button", {
        type: "button", klasa: "arrow-link", klucz: o.klucz + "|wszystkie", opis: OPISY.przyciski.pokazWszystkie,
        onclick: () => ustawListe(o.klucz, "wszystkie", { klucz: o.klucz, indeks: widocznych }),
      }, "Pokaż wszystkie (" + n + ")", ikona("strzalka")));
    }
  } else {
    przyciski.push(h("button", {
      type: "button", klasa: "button button-obrys button-maly", klucz: o.klucz + "|zwin", opis: OPISY.przyciski.zwinListe,
      onclick: () => ustawListe(o.klucz, o.start, { klucz: o.klucz, przycisk: true }),
    }, "Zwiń listę"));
  }
  return [tresc, h("div", { klasa: "stepped-list-wiecej", klucz: o.klucz + "|stopka" },
    h("p", { klasa: "stepped-list-stan", "aria-live": "polite", klucz: o.klucz + "|stan" }, stanListy(widocznych, n)), przyciski)];
}

export function tabelaStopniowa(o) {
  return listaStopniowa({
    klucz: o.id, elementy: o.wiersze, start: o.start, krok: o.krok,
    buduj: (widoczne, poprzednio) => tabela(Object.assign({}, o, {
      wszystkieWiersze: o.wiersze,
      wiersze: widoczne.map((w, i) => (poprzednio !== null && i >= poprzednio ? Object.assign({}, w, { nowy: true }) : w)),
      wszystkich: o.wiersze.length,
    })),
  });
}

export function ustawFokusPoLiscie() {
  const f = app.ui.fokusPo;
  app.ui.fokusPo = null;
  if (!f) return;
  const kontener = id("widok");
  if (f.przycisk) {
    const p = kontener.querySelector('[data-wiecej="' + CSS.escape(f.klucz) + '"]');
    if (p) p.focus();
    return;
  }
  const lista = kontener.querySelector('[data-lista="' + CSS.escape(f.klucz) + '"]') || id(f.klucz);
  const pozycja = lista ? lista.querySelector('[data-pozycja="' + f.indeks + '"]') : null;
  if (!pozycja) return;
  const cel = pozycja.querySelector("a[href], button") || pozycja;
  cel.focus();
}
