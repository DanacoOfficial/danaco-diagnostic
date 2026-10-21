import { app } from "../../wspolne/stale.js";
import { pobierz } from "../../wspolne/formatowanie.js";
import { h, id, ikona } from "../../wspolne/drzewo-dom.js";
import { uzgodnijZawartosc } from "../../wspolne/uzgadnianie.js";
import { OPISY } from "../../wspolne/opisy.js";
import { kolejnoscSerwerow, wylaczony } from "../../wspolne/serwery.js";
import { adresTerminala, terminalDostepny } from "../terminal/terminal.js";
import { modelNawigacji, rysujNawigacje, wezelZnacznika } from "../naglowek/naglowek.js";

export const OPISY_OBSZAROW_PANELU = {
  procesor: "Obciążenie i najcięższe procesy.",
  pamiec: "Pamięć, swap i grupy procesów.",
  dyski: "Miejsce, montowania i stan dysków.",
  siec: "Interfejsy i ruch sieciowy.",
  trend: "Procesor i pamięć co minutę.",
  uslugi: "Stan, start i restart usług.",
  zadania: "Harmonogram i historia zadań.",
  kontenery: "Stan i kontrola kontenerów.",
  maszyny: "Działające maszyny wirtualne.",
  procesy: "Procesy, procesor i pamięć.",
  sesje: "Sesje Claude na serwerze.",
  agenci: "Podagenci, konta modelu i sesje miejsc.",
  aktualizacje: "Poprawki systemu i instalacja.",
  kopie: "Ostatnie przebiegi i zadania kopii.",
  naprawy: "Bezpieczne naprawy i ich historia.",
  alarmy: "Co na serwerze wymaga uwagi.",
  kosz: "Usunięte pliki i ich przywracanie.",
  dostep: "Prawa dostępu i wzorzec do przywrócenia.",
  konta: "Konta systemowe i grupy.",
  zapora: "Stan zapory i jej reguły.",
  dzienniki: "Dziennik systemowy z filtrami.",
  witryny: "Caddy i witryny serwera.",
};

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

/* Terminal działa na wybranym w panelu serwerze, więc stoi w temacie „Serwery” w kolumnie wyboru serwera (pod przeglądem, nie wydłuża najwyższej kolumny); nie ma go przy serwerach wyłączonych. */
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
    // Bez przejścia do adresu nie ma czego pilnować w edytorze plików (obsługa kliknięć w dokumencie pyta o niezapisane zmiany przy zmianie strony).
    e.preventDefault();
    e.stopPropagation();
    zamknijPanel(false);
    p.akcja();
  });
  return h("a", { klasa: "panel-nawigacji-link", href: p.adres, "aria-current": p.biezaca ? "page" : null, "aria-describedby": idOpisu, "aria-haspopup": p.akcja ? "dialog" : null, onclick: akcja || null },
    h("span", { klasa: "panel-nawigacji-link-gora" }, p.tekst, wezelZnacznika(p.znacznik)),
    h("span", { klasa: "panel-nawigacji-link-opis", id: idOpisu, "aria-hidden": "true" }, p.opis));
}

function grupaPanelu(g, klucz) {
  const idg = idPanelu(klucz);
  return h("div", { klasa: "panel-nawigacji-grupa", klucz, role: g.tytul ? "group" : null, "aria-labelledby": g.tytul ? idg : null },
    g.tytul ? h("h3", { klasa: "k-etykieta", id: idg }, g.tytul) : null,
    h("ul", { klasa: "panel-nawigacji-lista" }, g.pozycje.map((p) => h("li", { klucz: klucz + "|" + p.adres }, linkPanelu(p)))));
}

function trescSerwerowPanelu(tm) {
  const wybor = h("div", { klasa: "panel-nawigacji-wybor", klucz: "serwery|wybor", role: "group", "aria-labelledby": "panel-serwer-etykieta" },
    h("h3", { klasa: "k-etykieta", id: "panel-serwer-etykieta" }, "Serwer"),
    tm.wybor.length ? tm.wybor.map((s0) => h("button", {
      type: "button", klasa: "panel-nawigacji-serwer", klucz: "serwery|s|" + s0.nazwa, "aria-pressed": s0.wybrany ? "true" : "false",
      onclick: () => { app.ui.panelSerwer = s0.nazwa; rysujNawigacje(); },
    }, h("span", { klasa: "panel-nawigacji-serwer-nazwa" }, ikona("serwer"), s0.nazwa), wezelZnacznika(s0.znacznik)))
      : h("p", { klasa: "panel-nawigacji-podpis", klucz: "serwery|brak" }, "Lista serwerów jeszcze się nie wczytała."),
    tm.przeglad ? h("ul", { klasa: "panel-nawigacji-lista", klucz: "serwery|przeglad" }, h("li", null, linkPanelu(tm.przeglad))) : null,
    tm.terminal ? h("ul", { klasa: "panel-nawigacji-lista", klucz: "serwery|terminal" }, h("li", null, linkPanelu(tm.terminal))) : null,
    tm.dodaj ? h("ul", { klasa: "panel-nawigacji-lista", klucz: "serwery|dodaj" }, h("li", null, linkPanelu(tm.dodaj))) : null);
  return h("div", { klasa: "panel-nawigacji-serwery", klucz: "serwery|siatka" }, wybor, tm.grupy.map((g) => grupaPanelu(g, "serwery|g|" + g.tytul)));
}

/* Temat z samym opisem może mieć dodatkowe pozycje (`pozycje`): lista linków pod opisem. */
function listaPozycjiTematu(tm) {
  return tm.pozycje && tm.pozycje.length ? h("ul", { klasa: "panel-nawigacji-lista", klucz: tm.id + "|pozycje" }, tm.pozycje.map((p) => h("li", { klucz: tm.id + "|p|" + p.adres }, linkPanelu(p)))) : null;
}

function trescTematuPanelu(tm) {
  if (tm.id === "serwery") return trescSerwerowPanelu(tm);
  if (tm.opis) return [h("p", { klasa: "panel-nawigacji-podpis", klucz: tm.id + "|opis" }, tm.opis), listaPozycjiTematu(tm)];
  if (!tm.grupy.length) return h("p", { klasa: "panel-nawigacji-podpis", klucz: tm.id + "|brak" }, "Lista serwerów jeszcze się nie wczytała.");
  return h("div", { klasa: "panel-temat-grupy", klucz: tm.id + "|grupy" },
    tm.podpis ? h("p", { klasa: "panel-nawigacji-podpis" }, tm.podpis) : null,
    tm.grupy.map((g) => grupaPanelu(g, tm.id + "|g|" + (g.tytul || ""))));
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

export function rysujPanel(model) {
  const telefon = PANEL_TELEFON.matches;
  const rozwiniete = rozwinieteTematyPanelu(model);
  licznikOpisowPanelu = 0;
  uzgodnijZawartosc(id("panel-nawigacji"), [h("nav", { klasa: "opakowanie panel-nawigacji-wnetrze", "aria-label": "Wszystkie strony", klucz: "panel" }, model.map((tm) => {
    if (telefon && tm.opis) {
      return h("div", { klasa: "panel-nawigacji-temat", klucz: "temat|" + tm.id, "data-temat": tm.id }, linkPanelu({ tekst: tm.tekst, opis: tm.opis, adres: tm.adres, biezaca: tm.biezaca }), listaPozycjiTematu(tm));
    }
    const otwarty = rozwiniete.has(tm.id);
    const idNaglowka = "panel-temat-" + tm.id;
    const zawartosc = telefon
      ? h("button", { type: "button", klasa: "panel-nawigacji-temat-przycisk", "aria-expanded": otwarty ? "true" : "false", "aria-controls": "panel-tresc-" + tm.id, onclick: () => przelaczTematPanelu(tm.id) },
        h("span", { klasa: "panel-nawigacji-link-gora" }, tm.tekst, wezelZnacznika(tm.znacznik)), ikona("szewron"))
      : h("a", { klasa: "panel-nawigacji-temat-link", href: tm.adres, "aria-current": tm.biezaca ? "page" : null }, tm.tekst, wezelZnacznika(tm.znacznik));
    return h("div", { klasa: ["panel-nawigacji-temat", tm.id === "serwery" && "panel-nawigacji-temat-serwery"], klucz: "temat|" + tm.id, "data-temat": tm.id },
      h("h2", { klasa: "panel-nawigacji-temat-gora", id: idNaglowka }, zawartosc),
      h("div", { klasa: "panel-nawigacji-temat-tresc", id: "panel-tresc-" + tm.id, klucz: "tresc|" + tm.id, hidden: telefon && !otwarty ? true : null }, trescTematuPanelu(tm)));
  }))]);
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
  if (document.body.classList.contains("logowanie-niezalogowany")) return;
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
  // Panel otwiera dopiero ruch kursora nad logo albo paskiem tematów (nie nad przyciskami po prawej): przeglądarka zgłasza wejście także bez ruchu,
  // np. po wczytaniu strony pod spoczywającym kursorem.
  let czekaNaRuch = false;
  gora.addEventListener("pointerenter", (e) => {
    if (e.pointerType !== "mouse") return;
    czekaNaRuch = true;
    if (panelOtwarty()) clearTimeout(stanPanelu.zegar);
  });
  gora.addEventListener("pointermove", (e) => {
    if (e.pointerType !== "mouse" || panelOtwarty()) return;
    if (!e.target.closest || !e.target.closest(".naglowek-logo, #nawigacja-glowna")) {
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
    const a = e.target.closest ? e.target.closest("a.naglowek-nawigacja-link") : null;
    if (!a || e.key !== "ArrowDown" || e.altKey || e.ctrlKey || e.metaKey) return;
    e.preventDefault();
    otworzPanel({ przypiety: true, fokus: true, temat: a.getAttribute("data-temat"), zrodlo: a });
  });
  // Pierwsze w kolejności (przed obsługą odejścia od edytora), żeby dotknięcie tematu na ekranie bez najeżdżania tylko otwierało panel.
  document.addEventListener("click", (e) => {
    const cel = e.target;
    const temat = cel.closest ? cel.closest("#nawigacja-glowna a.naglowek-nawigacja-link") : null;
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
