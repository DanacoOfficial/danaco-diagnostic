import { app } from "./stale.js";
import { liczbaLub } from "./formatowanie.js";
import { adresObszaru, adresPulpitu, adresSerwera, adresStron, glebokosc, rozbierzAdres } from "./trasy.js";
import { rysujWidok } from "./rysowanie-widoku.js";

/* ---------- Historia przeglądarki: przewinięcie, listy i filtry każdego wpisu (działa także z file://) ---------- */
let ostatniAdresStrony = location.hash;

/* Wywołania zwrotne komponentów rejestruje `uruchomienie.js` (moduł wspólny nie importuje komponentów, D.2):
   `wstrzymanieZmianyAdresu(poprzednia, nowa)` zwraca funkcję `(cel) => …`, gdy zmiany adresu nie wolno dokończyć (np. niezapisany plik w edytorze),
   a `przedNowymWidokiem()` zamyka to, co nie należy do nowego widoku (panel nawigacji, dymek). */
const WYWOLANIA = { wstrzymanieZmianyAdresu: null, przedNowymWidokiem: null };

export function ustawWywolaniaHistorii(wywolania) {
  Object.assign(WYWOLANIA, wywolania);
}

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
  const wstrzymanie = WYWOLANIA.wstrzymanieZmianyAdresu ? WYWOLANIA.wstrzymanieZmianyAdresu(poprzednia, nowa) : null;
  if (wstrzymanie) {
    // Przycisk „Wstecz”, panel stron albo zmiana adresu: adres wraca do poprzedniego widoku, a decyzję podejmuje właściciel (np. w oknie edytora).
    const cel = location.hash;
    history.replaceState(history.state, "", ostatniAdresStrony || "#");
    wstrzymanie(cel);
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
  if (WYWOLANIA.przedNowymWidokiem) WYWOLANIA.przedNowymWidokiem();
  app.ui.panelSerwer = null;
  app.ui.obszaryRozwiniete = false;
  // Listy starzeją się nawzajem: kosz po zmianach w eksploratorze, a lista katalogu po przywróceniu z kosza. Wejście do drugiego widoku wczytuje
  // ją od nowa — raz, przy zmianie adresu (dawniej robił to router przy każdym rysowaniu, także co 5 s przy otwartym oknie kosza).
  if (nowa.widok === "obszar" && nowa.obszar === "kosz") app.pliki.klucz = null;
  else Object.assign(app.kosz, { klucz: null, komunikat: null, oproznianie: null });
  app.trasa = nowa;
  rysujWidok({ nowaStrona: true, kierunek, przewinDo, fokus: true });
}

export function adresRodzica(t) {
  if (t && t.widok === "cel-strony") return adresStron();
  if (!t || !t.serwer) return adresPulpitu();
  if (t.widok === "obszar") return adresSerwera(t.serwer);
  if (t.widok === "grupa") return adresObszaru(t.serwer, "pamiec", "grupy");
  if (t.widok === "terminal") return adresSerwera(t.serwer);
  if (t.obszar) return adresObszaru(t.serwer, t.obszar);
  return adresPulpitu();
}
