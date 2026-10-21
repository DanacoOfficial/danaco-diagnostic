import { app } from "./stale.js";
import { liczbaLub } from "./formatowanie.js";
import { ukryjDymek } from "../komponenty/dymek/dymek.js";
import { glebokosc, rozbierzAdres } from "./trasy.js";
import { parentAddress } from "./route-registry.js";
import { edycjaNiezapisana, zapytajOWyjscieZEdytora } from "../komponenty/edytor/edytor.js";
import { rysujWidok } from "./rysowanie-widoku.js";
import { zamknijPanel } from "../komponenty/panel-nawigacji/panel-nawigacji.js";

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

export function zapiszMiejsce() {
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
  if (edycjaNiezapisana() && !(nowa.widok === "edycja" && nowa.serwer === poprzednia.serwer && nowa.sciezka === poprzednia.sciezka)) {
    // Przycisk „Wstecz”, panel stron albo zmiana adresu: adres wraca do edytora, a decyzję o zmianach podejmuje użytkownik.
    const cel = location.hash;
    history.replaceState(history.state, "", ostatniAdresStrony || "#");
    zapytajOWyjscieZEdytora(cel, true);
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
  rysujWidok({ nowaStrona: true, kierunek, przewinDo, fokus: true });
}

/* Rodzic z rejestru tras (nie zawsze Pulpit): dokąd prowadzi „Wstecz” przy wejściu z linku. */
export function adresRodzica(t) {
  return parentAddress(t);
}
