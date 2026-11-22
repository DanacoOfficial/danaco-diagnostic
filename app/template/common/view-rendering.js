// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { TYTUL_APLIKACJI, app } from "./stale.js";
import { h, id } from "./dom-tree.js";
import { uzgodnijZawartosc } from "./negotiation.js";
import { createRedrawGate } from "./redraw-deferral.js";
import { odswiezDymek, ukryjDymek } from "../components/tooltip/tooltip.js";
import { dopasujTabele, normalizujSiatki } from "../components/table/table.js";
import { rozbierzAdres } from "./routes.js";
import { ustawFokusPoLiscie } from "../components/stepped-list/stepped-list.js";
import { naglowekStrony, navigationBar } from "../components/page-header/page-header.js";
import { breadcrumbs, paramsOfState, parentAddress, routeAddress, routeOfState, tabOfState, titleOfState } from "./route-registry.js";
import { sharedStateFreshness } from "../components/freshness/freshness.js";
import { revealActiveTab } from "../components/page-tabs/page-tabs.js";
import { statystyki } from "../components/statistics/statistics.js";
import { oglos } from "../components/notification/notification.js";
import { liczbaAlarmow } from "../components/alarm/alarm.js";
import { stanSerwera } from "./for-areas.js";
import { odswiezZywotnoscProcesow, pobierzPorzadekGdyPotrzebny } from "../components/processes/processes.js";
import { pobierzDziennikiUslugGdyPotrzebne } from "../components/services/services.js";
import { pobierzSesjeClaude } from "../components/code-cli-sessions/code-cli-sessions.js";
import { notFoundView } from "../components/not-found/not-found.js";
import { zbudujWidok } from "./views.js";
import { pobierzDostepGdyPotrzebny } from "../components/access/access.js";
import { pobierzSzczegolyZadania } from "../components/tasks/tasks.js";
import { pobierzHistorieAlarmowGdyPotrzebna } from "../components/alert-actions/alert-actions.js";
import { pobierzDziennikGdyPotrzebny } from "../components/repair-history/repair-history.js";
import { pobierzObszarZarzadzania } from "./management.js";
import { pobierzDaneConfig } from "./config-data.js";
import { pobierzZPakietuNaZadanie } from "./on-demand-package.js";
import { bezpiecznie } from "./areas-registry.js";
import { kolejnoscSerwerow, wylaczony } from "./servers.js";
import { przewinDoWskazanegoPliku } from "../components/explorer/explorer.js";
import { zamontujEdytor } from "../components/editor/editor.js";
import { zamontujTerminal } from "../components/terminal/terminal.js";
import { rysujNawigacje } from "../components/header/header.js";
import { rysujStopke } from "../components/footer/footer.js";
import { normalizujPrzegladanie } from "../components/descriptions-browsing/descriptions-browsing.js";
import { rysujPolaczenie } from "../components/connection-state/connection-state.js";
import { rysujBaner } from "../components/banner/banner.js";

/* ---------- Szkielet strony: adapter z rejestru tras ----------
   Każdy widok dostaje Wstecz (poprzednia trasa ze stosu aplikacji, a bez niej rodzic z rejestru), okruszki i tytuł z rejestru, świeżość z ⟳ oraz karty trasy
   bez przepisywania treści. Widok może to rozszerzyć opisem (`back`, `freshness`, `refresh`, `actions`, `tabs`; `false` wyłącza element). */
function tabsFromRegistry(route, state) {
  if (!route.tabs || !route.shellTabs) return null;
  const params = paramsOfState(route, state);
  const base = routeAddress(route.id, params, null);
  return {
    label: "Karty strony " + route.title, active: tabOfState(route, state) || route.defaultTab,
    items: route.tabs.map((tab) => ({ id: tab.id, label: tab.label, address: route.queryTabs ? base + (tab.id === route.defaultTab ? "" : "?karta=" + tab.id) : routeAddress(route.id, params, tab.id) })),
  };
}

function pageShell(w, state) {
  const route = routeOfState(state);
  return {
    crumbs: breadcrumbs(state, w.okruszek || w.h1 || null, state.serwer),
    back: w.back === false || !route.parent ? false : Object.assign({ address: parentAddress(state) }, w.back || {}),
    freshness: w.freshness === false ? false : Object.assign(sharedStateFreshness(), w.freshness || {}),
    refresh: w.refresh,
    tabs: w.tabs === false ? null : (w.tabs || tabsFromRegistry(route, state)),
  };
}

/* ---------- Rysowanie widoku ---------- */
function zlozWidok(w) {
  const shell = pageShell(w, app.trasa || { widok: "brak" });
  const pasek = navigationBar(shell);
  const pasmo = naglowekStrony(w, shell);
  const stat = statystyki(w.statystyki);
  const tresc = [w.przedLiczbami || null, stat].concat(w.tresc || []);
  let cialo;
  if (w.panel) {
    cialo = h("div", { klasa: ["opakowanie", w.uklad === "help" ? "help-uklad" : "uklad-obszaru", "content-strony"], klucz: "uklad|" + (w.uklad || "obszar") },
      w.panel, h("div", { klucz: "tresc-obszaru", klasa: "content-obszaru" }, tresc));
  } else {
    cialo = h("div", { klasa: "opakowanie content-strony", klucz: "tresc" }, tresc);
  }
  return [pasek, pasmo, cialo].filter(Boolean);
}

function aktualizujTytul(w) {
  let krytyczne = 0;
  if (app.stan) {
    for (const nazwa of kolejnoscSerwerow()) {
      const wpis = app.stan.serwery[nazwa];
      if ((!wpis || wpis.osiagalny === false) && !wylaczony(wpis)) krytyczne += 1;
      krytyczne += liczbaAlarmow(stanSerwera(wpis), "krytyczny");
    }
  }
  // Tytuł dokumentu: tytuł widoku (gdy ma własny, np. nazwa elementu), inaczej tytuł z rejestru tras.
  const tytulStrony = w && w.tytul ? w.tytul : (app.trasa && app.trasa.widok !== "brak" ? titleOfState(app.trasa) : null);
  document.title = (krytyczne ? "(" + krytyczne + ") " : "") + (tytulStrony ? tytulStrony + " · " : "") + TYTUL_APLIKACJI;
}

const RUCH_OGRANICZONY = window.matchMedia("(prefers-reduced-motion: reduce)");

export function zdejmijAnimacje(e) {
  if (e.target === e.currentTarget) e.currentTarget.classList.remove("wejscie-glebiej", "wejscie-wstecz", "wejscie-obok");
}

export function rysujWidok(o) {
  const opcje = o || {};
  rysujPolaczenie();
  rysujBaner();
  rysujStopke();
  rysujNawigacje();
  const t = app.trasa || rozbierzAdres(location.hash);
  app.trasa = t;
  const w = bezpiecznie("widok", () => zbudujWidok(t), Object.assign(notFoundView(t), { h1: "Nie udało się pokazać tej strony", lead: "Odśwież stronę. Jeśli problem wraca, zgłoś go administratorowi." }));
  const kontener = id("widok");
  const klucz = t.klucz + (app.stan ? "" : "|bez-stanu|" + app.tryb);
  const wezly = zlozWidok(w);
  const nowa = opcje.nowaStrona || app.narysowanaTrasa !== klucz;
  if (nowa) {
    ukryjDymek();
    kontener.replaceChildren(...wezly);
    kontener.classList.remove("wejscie-glebiej", "wejscie-wstecz", "wejscie-obok");
    if (opcje.kierunek && app.narysowanaTrasa !== null && !RUCH_OGRANICZONY.matches) {
      void kontener.offsetWidth;
      kontener.classList.add("wejscie-" + opcje.kierunek);
    }
  } else {
    uzgodnijZawartosc(kontener, wezly);
  }
  app.narysowanaTrasa = klucz;
  dopasujTabele(kontener);
  normalizujSiatki(kontener);
  normalizujPrzegladanie(kontener);
  revealActiveTab(kontener);
  aktualizujTytul(w);
  if (nowa && opcje.nowaStrona) {
    window.scrollTo(0, opcje.przewinDo || 0);
    if (opcje.fokus) {
      const tytul = id("tytul-widoku");
      if (tytul) tytul.focus({ preventScroll: true });
      oglos("Otwarto: " + (w.tytul || w.h1));
    }
  }
  odswiezDymek();
  ustawFokusPoLiscie();
  zamontujEdytor(t);
  zamontujTerminal(t);
  przewinDoWskazanegoPliku(t);
  pobierzDziennikGdyPotrzebny(t);
  pobierzDostepGdyPotrzebny(t);
  pobierzSzczegolyZadania(t);
  pobierzObszarZarzadzania(t);
  pobierzHistorieAlarmowGdyPotrzebna(t);
  pobierzDziennikiUslugGdyPotrzebne(t);
  pobierzPorzadekGdyPotrzebny(t);
  odswiezZywotnoscProcesow(t);
  pobierzSesjeClaude(t);
  pobierzDaneConfig(t);
  pobierzZPakietuNaZadanie(t);
}

/* Przerysowanie bez zmiany strony czeka, aż wskaźnik zostanie zwolniony: odświeżenie w połowie kliknięcia (np. po opuszczeniu pola formularza) przesuwało przycisk spod wskaźnika
   i pierwsze kliknięcie ginęło. Kliknięcie robi swoje, a zaległe przerysowanie idzie zaraz po nim (`redraw-deferral.js`). */
const bramkaRysowania = createRedrawGate({ redraw: () => rysujWidok({ nowaStrona: false }) });
document.addEventListener("pointerdown", () => bramkaRysowania.press(), true);
for (const zdarzenie of ["pointerup", "pointercancel"]) document.addEventListener(zdarzenie, () => bramkaRysowania.release(), true);
window.addEventListener("blur", () => bramkaRysowania.release());

export function odswiezWidok() {
  bramkaRysowania.request();
}
