// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "./stale.js";
import { liczbaLub } from "./formatting.js";
import { ukryjDymek } from "../components/tooltip/tooltip.js";
import { glebokosc, rozbierzAdres } from "./routes.js";
import { parentAddress, titleOfState } from "./route-registry.js";
import { backTarget, recordScroll, recordVisit } from "./route-history.js";
import { edycjaNiezapisana, kartaEdytora, zapytajOWyjscieZEdytora } from "../components/editor/editor.js";
import { rysujWidok } from "./view-rendering.js";
import { askToLeave, hasUnsavedChanges } from "./leave-guard.js";
import { zamknijPanel } from "../components/navigation-panel/navigation-panel.js";

/* ---------- Historia przeglądarki: przewinięcie, listy i filtry każdego wpisu (działa także z file://) ---------- */
let ostatniAdresStrony = location.hash;

export function zapamietajAdresStrony() {
  ostatniAdresStrony = location.hash;
}

export function stanHistorii() {
  return history.state && typeof history.state === "object" ? history.state : null;
}

export function kopia(x) {
  return x && typeof x === "object" ? JSON.parse(JSON.stringify(x)) : {};
}

/* Wpis własnego stosu historii tras (20 ostatnich tras: adres, tytuł, przewinięcie) dla bieżącego numeru historii przeglądarki. */
export function zapiszTraseWStosie() {
  if (!app.trasa) return;
  recordVisit(app.historiaTras, { nr: app.nr, address: location.hash || "#/", title: titleOfState(app.trasa) });
}

export function zapiszMiejsce() {
  recordScroll(app.historiaTras, window.scrollY);
  try {
    history.replaceState({ nr: app.nr, odwiedzony: true, przewiniecie: Math.round(window.scrollY), listy: app.ui.listy, filtry: app.ui.filtry }, "");
  } catch (_) { /* przeglądarka może odrzucić zbyt częste zapisy; miejsce zapisze następne przewinięcie */ }
}

let czasZapisuMiejsca = 0;

export function zapiszMiejscePozniej() {
  clearTimeout(czasZapisuMiejsca);
  czasZapisuMiejsca = setTimeout(zapiszMiejsce, 250);
}

export function nawiguj(adres) {
  zapiszMiejsce();
  if (location.hash === adres) { rysujWidok({ nowaStrona: false }); return; }
  location.hash = adres;
}

export function poZmianieAdresu() {
  const st = stanHistorii();
  const poprzednia = app.trasa;
  const nowa = rozbierzAdres(location.hash);
  if (edycjaNiezapisana() && !kartaEdytora(nowa)) {
    // Przycisk „Wstecz”, panel stron albo zmiana adresu: adres wraca do edytora, a decyzję o zmianach podejmuje użytkownik.
    const cel = location.hash;
    history.replaceState(history.state, "", ostatniAdresStrony || "#");
    zapytajOWyjscieZEdytora(cel, true);
    return;
  }
  if (hasUnsavedChanges() && nowa.klucz !== poprzednia.klucz) {
    // Formularz z niezapisanymi zmianami: adres wraca na bieżącą stronę, a decyzję podejmuje użytkownik w oknie potwierdzenia (po zgodzie zmiany przepadają).
    const cel = location.hash;
    history.replaceState(history.state, "", ostatniAdresStrony || "#");
    askToLeave(() => { location.hash = cel; });
    return;
  }
  ostatniAdresStrony = location.hash;
  let przewinDo = 0;
  if (st && st.odwiedzony) {
    app.nr = liczbaLub(st.nr, 0);
    app.ui.listy = kopia(st.listy);
    app.ui.filtry = kopia(st.filtry);
    przewinDo = liczbaLub(st.przewiniecie, 0);
  } else {
    app.nr += 1;
    app.ui.listy = {};
    app.ui.filtry = {};
    zapiszMiejsce();
  }
  const roznica = glebokosc(nowa) - glebokosc(poprzednia);
  const kierunek = roznica > 0 ? "glebiej" : (roznica < 0 ? "wstecz" : "obok");
  zamknijPanel(false);
  app.ui.panelSerwer = null;
  ukryjDymek();
  app.ui.obszaryRozwiniete = false;
  app.trasa = nowa;
  zapiszTraseWStosie();
  rysujWidok({ nowaStrona: true, kierunek, przewinDo, fokus: true });
}

/* „Wstecz” szkieletu strony: poprzednia trasa ze stosu aplikacji (jak „wstecz” przeglądarki, z przewinięciem), a bez niej rodzic z rejestru tras (nie Pulpit). */
export function wstecz() {
  const cel = backTarget(app.historiaTras, adresRodzica(app.trasa));
  if (cel.fromHistory) {
    zapiszMiejsce();
    history.back();
  } else {
    nawiguj(cel.address);
  }
}

/* „W górę” (skrót `u`): rodzic z rejestru tras. */
export function wGore() {
  nawiguj(adresRodzica(app.trasa));
}

/* Rodzic z rejestru tras (nie zawsze Pulpit): dokąd prowadzi „Wstecz” przy wejściu z linku. */
export function adresRodzica(t) {
  return parentAddress(t);
}
