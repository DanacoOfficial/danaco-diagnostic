// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { pobierz } from "../../common/formatting.js";
import { h, id, ikona } from "../../common/dom-tree.js";
import { uzgodnijZawartosc } from "../../common/negotiation.js";
import { OPISY } from "../../common/descriptions.js";
import { MENU_LAYOUT, SERVER_GROUP_COLUMNS } from "../../common/route-registry.js";
import { kolejnoscSerwerow, wylaczony } from "../../common/servers.js";
import { adresTerminala, terminalDostepny } from "../terminal/terminal.js";
import { modelNawigacji, rysujNawigacje, wezelZnacznika } from "../header/header.js";

const PANEL_TELEFON = window.matchMedia("(max-width: 767px)");

const BRAK_NAJECHANIA = window.matchMedia("(hover: none)");

const OPOZNIENIE_OTWARCIA_PANELU_MS = 150;

const OPOZNIENIE_ZAMKNIECIA_PANELU_MS = 250;

const stanPanelu = { zegar: null, przypiety: false, zrodlo: null };

/* Serwer, którego obszary pokazuje panel: wybrany w panelu, inaczej z bieżącej trasy, inaczej pierwszy. */
export function serwerPanelu() {
  const lista = kolejnoscSerwerow();
  const wybrany = app.ui.panelSerwer;
  if (wybrany && lista.includes(wybrany)) return wybrany;
  const t = app.trasa || {};
  return t.serwer && lista.includes(t.serwer) ? t.serwer : (lista[0] || null);
}

/* Terminal działa na wybranym w panelu serwerze (grupa Łączność); nie ma go przy serwerach wyłączonych. */
export function terminalDlaPanelu(serwer, poz, biezacy) {
  const wpis = pobierz(app.stan, "serwery", serwer);
  if (!terminalDostepny() || (serwer !== app.stan.serwer_akcji && wylaczony(wpis))) return null;
  return poz("Terminal", "Powłoka konta właściciela z samouczkiem poleceń.", adresTerminala(serwer), biezacy);
}

let licznikOpisowPanelu = 0;

function idPanelu(klucz) {
  return "panel-" + klucz.toLowerCase().replace(/[^a-z0-9]+/g, "-");
}

/* Opis leży poza nazwą linku: czytnik odczytuje go jako opis, a nie jako część nazwy. */
function linkPanelu(p) {
  licznikOpisowPanelu += 1;
  const idOpisu = "panel-opis-" + licznikOpisowPanelu;
  const akcja = p.akcja && ((e) => {
    if (e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    // Bez przejścia do adresu edytor plików nie pyta o niezapisane zmiany (pyta przy zmianie strony).
    e.preventDefault();
    e.stopPropagation();
    zamknijPanel(false);
    p.akcja();
  });
  return h("a", { klasa: "navigation-panel-link", href: p.adres, "aria-current": p.biezaca ? "page" : null, "aria-describedby": idOpisu, "aria-haspopup": p.akcja ? "dialog" : null, onclick: akcja || null, opis: p.opis || null },
    h("span", { klasa: "navigation-panel-link-gora" }, p.tekst, wezelZnacznika(p.znacznik)),
    h("span", { klasa: "navigation-panel-link-opis", id: idOpisu, "aria-hidden": "true" }, p.opis));
}

function grupaPanelu(g, klucz) {
  const idg = idPanelu(klucz);
  return h("div", { klasa: "navigation-panel-grupa", klucz, "data-grupa": g.id || null, role: g.tytul ? "group" : null, "aria-labelledby": g.tytul ? idg : null },
    g.tytul ? h("h3", { klasa: "k-etykieta", id: idg }, g.tytul) : null,
    h("ul", { klasa: "navigation-panel-lista" }, g.pozycje.map((p) => h("li", { klucz: klucz + "|" + p.adres }, linkPanelu(p)))));
}

/* Wybór serwera dla pozycji serwera w całym menu: kafelki z nazwą w jednym wierszu i plakietką alarmów. */
function wyborSerwera(tm) {
  return h("div", { klasa: "navigation-panel-wybor", klucz: "serwery|wybor", role: "group", "aria-labelledby": "panel-serwer-etykieta" },
    h("h3", { klasa: "k-etykieta", id: "panel-serwer-etykieta" }, "Serwer"),
    h("div", { klasa: "navigation-panel-wybor-kafelki", klucz: "serwery|kafelki" }, tm.wybor.length ? tm.wybor.map((s0) => h("button", {
      type: "button", klasa: "navigation-panel-serwer", klucz: "serwery|s|" + s0.nazwa, "aria-pressed": s0.wybrany ? "true" : "false",
      onclick: () => { app.ui.panelSerwer = s0.nazwa; rysujNawigacje(); },
    }, h("span", { klasa: "navigation-panel-serwer-nazwa" }, ikona("serwer"), s0.nazwa), wezelZnacznika(s0.znacznik)))
      : h("p", { klasa: "navigation-panel-podpis", klucz: "serwery|brak" }, "Lista serwerów jeszcze się nie wczytała.")));
}

/* Grupy Serwerów w dwóch podkolumnach według `MENU_LAYOUT`. */
function trescSerwerowPanelu(tm) {
  return [wyborSerwera(tm), h("div", { klasa: "navigation-panel-serwery", klucz: "serwery|siatka" }, SERVER_GROUP_COLUMNS.map((ids, i) => h("div", { klasa: "navigation-panel-podkolumna", klucz: "serwery|k|" + i },
    tm.grupy.filter((g) => ids.includes(g.id)).map((g) => grupaPanelu(g, "serwery|g|" + g.id)))))];
}

/* Zakładka z jedną pozycją (Pulpit): sam opis pod nagłówkiem-odnośnikiem. */
function trescTematuPanelu(tm) {
  if (tm.id === "serwery") return trescSerwerowPanelu(tm);
  if (tm.opis) return h("p", { klasa: "navigation-panel-podpis", klucz: tm.id + "|opis" }, tm.opis);
  return tm.grupy.map((g) => grupaPanelu(g, tm.id + "|g"));
}

function rozwinieteTematyPanelu(model) {
  if (!app.ui.panelRozwiniete) app.ui.panelRozwiniete = new Set([(model.find((tm) => tm.biezaca && !tm.opis) || model[1]).id]);
  return app.ui.panelRozwiniete;
}

function przelaczTematPanelu(idTematu) {
  const rozwiniete = rozwinieteTematyPanelu(modelNawigacji());
  if (rozwiniete.has(idTematu)) rozwiniete.delete(idTematu); else rozwiniete.add(idTematu);
  rysujNawigacje();
}

/* Nagłówek zakładki: odnośnik, plakietka i (zakładki z pozycjami serwera) nazwa serwera. */
function naglowekTematu(tm, telefon, otwarty) {
  const idNaglowka = "panel-temat-" + tm.id;
  const zawartosc = telefon
    ? h("button", { type: "button", klasa: "navigation-panel-temat-przycisk", "aria-expanded": otwarty ? "true" : "false", "aria-controls": "panel-tresc-" + tm.id, onclick: () => przelaczTematPanelu(tm.id) },
      h("span", { klasa: "navigation-panel-link-gora" }, tm.tekst, wezelZnacznika(tm.znacznik)), ikona("szewron"))
    : h("a", { klasa: "navigation-panel-temat-link", href: tm.adres, "aria-current": tm.biezaca ? "page" : null }, tm.tekst, wezelZnacznika(tm.znacznik));
  return h("h2", { klasa: "navigation-panel-temat-gora", id: idNaglowka }, zawartosc,
    tm.serwerPodpis && !telefon ? h("span", { klasa: "navigation-panel-temat-serwer", title: "Pozycje tej zakładki dotyczą serwera wybranego w zakładce Serwery" }, tm.serwerPodpis) : null);
}

function temat(tm, telefon, rozwiniete) {
  const otwarty = rozwiniete.has(tm.id);
  return h("div", { klasa: ["navigation-panel-temat", tm.id === "serwery" && "navigation-panel-temat-serwery"], klucz: "temat|" + tm.id, "data-temat": tm.id },
    naglowekTematu(tm, telefon, otwarty),
    h("div", { klasa: "navigation-panel-temat-tresc", id: "panel-tresc-" + tm.id, klucz: "tresc|" + tm.id, hidden: telefon && !otwarty ? true : null }, trescTematuPanelu(tm)));
}

/* Telefon: zakładki jak w pasku, rozwijane (akordeon). Komputer: kolumny według `MENU_LAYOUT`. */
export function rysujPanel(model) {
  const telefon = PANEL_TELEFON.matches;
  const rozwiniete = rozwinieteTematyPanelu(model);
  licznikOpisowPanelu = 0;
  const zakladki = telefon
    ? model.map((tm) => (tm.opis
      ? h("div", { klasa: "navigation-panel-temat", klucz: "temat|" + tm.id, "data-temat": tm.id }, linkPanelu({ tekst: tm.tekst, opis: tm.opis, adres: tm.adres, biezaca: tm.biezaca }))
      : temat(tm, true, rozwiniete)))
    : MENU_LAYOUT.map((kolumna) => h("div", { klasa: ["navigation-panel-kolumna", kolumna[0] === "serwery" && "navigation-panel-kolumna-szeroka"], klucz: "kolumna|" + kolumna[0] },
      kolumna.map((idTematu) => temat(model.find((tm) => tm.id === idTematu), false, rozwiniete))));
  uzgodnijZawartosc(id("panel-nawigacji"), [h("nav", { klasa: "opakowanie navigation-panel-wnetrze", "aria-label": "Wszystkie strony", klucz: "panel" }, zakladki)]);
}

export function panelOtwarty() {
  return !id("panel-nawigacji").hidden;
}

function ustawPrzyciskPanelu() {
  const przycisk = id("przycisk-panelu");
  const otwarty = panelOtwarty();
  przycisk.setAttribute("aria-expanded", otwarty ? "true" : "false");
  przycisk.replaceChildren(ikona(otwarty ? "zamknij" : "menu"));
}

/* opcje: przypiety (nie zamyka się po zjechaniu kursorem), fokus (przenosi fokus do panelu), temat (kolumna, do której trafia fokus), zrodlo (element, do którego wraca fokus po Esc). */
function otworzPanel(opcje) {
  const o = opcje || {};
  clearTimeout(stanPanelu.zegar);
  if (document.body.classList.contains("login-niezalogowany")) return;
  const kontener = id("panel-nawigacji");
  if (kontener.hidden) {
    app.ui.panelRozwiniete = null;
    kontener.hidden = false;
    rysujNawigacje();
    ustawPrzyciskPanelu();
  }
  if (o.przypiety) stanPanelu.przypiety = true;
  if (o.zrodlo) stanPanelu.zrodlo = o.zrodlo;
  if (!o.fokus) return;
  const kolumna = o.temat ? kontener.querySelector('[data-temat="' + o.temat + '"]') : null;
  const cel = (kolumna && kolumna.querySelector("a[href], button")) || kontener.querySelector("a[href], button");
  if (cel) cel.focus();
}

export function zamknijPanel(zFokusem) {
  clearTimeout(stanPanelu.zegar);
  const kontener = id("panel-nawigacji");
  if (kontener.hidden) return;
  kontener.hidden = true;
  stanPanelu.przypiety = false;
  ustawPrzyciskPanelu();
  if (app.ui.panelSerwer) {
    app.ui.panelSerwer = null;
    rysujNawigacje();
  }
  if (zFokusem) {
    const cel = stanPanelu.zrodlo && stanPanelu.zrodlo.isConnected && stanPanelu.zrodlo.getClientRects().length ? stanPanelu.zrodlo : id("przycisk-panelu");
    cel.focus();
  }
  stanPanelu.zrodlo = null;
}

function zaplanujPanel(otworz) {
  clearTimeout(stanPanelu.zegar);
  stanPanelu.zegar = setTimeout(() => {
    if (otworz) otworzPanel({});
    else if (!id("panel-nawigacji").contains(document.activeElement)) zamknijPanel(false);
  }, otworz ? OPOZNIENIE_OTWARCIA_PANELU_MS : OPOZNIENIE_ZAMKNIECIA_PANELU_MS);
}

export function przygotujPanelNawigacji() {
  const gora = id("gora");
  const przycisk = id("przycisk-panelu");
  przycisk.replaceChildren(ikona("menu"));
  przycisk.setAttribute("aria-label", "Wszystkie strony");
  przycisk.setAttribute("data-opis", OPISY.przyciski.panel);
  przycisk.onclick = () => { if (panelOtwarty()) zamknijPanel(true); else otworzPanel({ przypiety: true, fokus: true, zrodlo: przycisk }); };
  // Panel otwiera dopiero ruch kursora nad logo albo paskiem zakładek (przeglądarka zgłasza wejście także bez ruchu).
  let czekaNaRuch = false;
  gora.addEventListener("pointerenter", (e) => {
    if (e.pointerType !== "mouse") return;
    czekaNaRuch = true;
    if (panelOtwarty()) clearTimeout(stanPanelu.zegar);
  });
  gora.addEventListener("pointermove", (e) => {
    if (e.pointerType !== "mouse" || panelOtwarty()) return;
    if (!e.target.closest || !e.target.closest(".header-logo, #nawigacja-glowna")) {
      clearTimeout(stanPanelu.zegar);
      return;
    }
    if (!czekaNaRuch) return;
    czekaNaRuch = false;
    zaplanujPanel(true);
  });
  gora.addEventListener("pointerleave", (e) => {
    if (e.pointerType !== "mouse") return;
    czekaNaRuch = false;
    if (!panelOtwarty()) clearTimeout(stanPanelu.zegar);
    else if (!stanPanelu.przypiety) zaplanujPanel(false);
  });
  gora.addEventListener("focusout", (e) => {
    if (panelOtwarty() && e.relatedTarget && !gora.contains(e.relatedTarget)) zamknijPanel(false);
  });
  id("nawigacja-glowna").addEventListener("keydown", (e) => {
    const a = e.target.closest ? e.target.closest("a.header-nawigacja-link") : null;
    if (!a || e.key !== "ArrowDown" || e.altKey || e.ctrlKey || e.metaKey) return;
    e.preventDefault();
    otworzPanel({ przypiety: true, fokus: true, temat: a.getAttribute("data-temat"), zrodlo: a });
  });
  // Pierwsze w kolejności: dotknięcie zakładki na ekranie bez najeżdżania tylko otwiera panel.
  document.addEventListener("click", (e) => {
    const cel = e.target;
    const temat = cel.closest ? cel.closest("#nawigacja-glowna a.header-nawigacja-link") : null;
    if (temat && BRAK_NAJECHANIA.matches && e.button === 0 && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey) {
      e.preventDefault();
      e.stopImmediatePropagation();
      if (panelOtwarty()) zamknijPanel(false); else otworzPanel({ przypiety: true, zrodlo: temat });
      return;
    }
    if (!panelOtwarty() || !cel.closest || przycisk.contains(cel)) return;
    if (id("panel-nawigacji").contains(cel)) {
      if (cel.closest("a[href]") && e.button === 0 && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey) zamknijPanel(false);
    } else {
      zamknijPanel(false);
    }
  }, true);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && panelOtwarty()) zamknijPanel(gora.contains(document.activeElement));
  });
  PANEL_TELEFON.addEventListener("change", () => { if (panelOtwarty()) rysujNawigacje(); });
}
