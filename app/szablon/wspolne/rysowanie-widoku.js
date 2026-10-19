import { TYTUL_APLIKACJI, app } from "./stale.js";
import { h, id } from "./drzewo-dom.js";
import { uzgodnijZawartosc } from "./uzgadnianie.js";
import { odswiezDymek, ukryjDymek } from "../komponenty/dymek/dymek.js";
import { dopasujTabele, normalizujSiatki } from "../komponenty/tabela/tabela.js";
import { rozbierzAdres } from "./trasy.js";
import { ustawFokusPoLiscie } from "../komponenty/lista-stopniowa/lista-stopniowa.js";
import { naglowekStrony } from "../komponenty/naglowek-strony/naglowek-strony.js";
import { statystyki } from "../komponenty/statystyki/statystyki.js";
import { oglos } from "../komponenty/powiadomienie/powiadomienie.js";
import { liczbaAlarmow } from "../komponenty/alarm/alarm.js";
import { stanSerwera } from "./dla-obszarow.js";
import { odswiezZywotnoscProcesow, pobierzPorzadekGdyPotrzebny } from "../komponenty/procesy/procesy.js";
import { pobierzDziennikiUslugGdyPotrzebne } from "../komponenty/uslugi/uslugi.js";
import { pobierzSesjeClaude } from "../komponenty/sesje-claude/sesje-claude.js";
import { widokBrak } from "../komponenty/kosz/kosz.js";
import { zbudujWidok } from "./widoki.js";
import { pobierzDostepGdyPotrzebny } from "../komponenty/dostep/dostep.js";
import { pobierzSzczegolyZadania } from "../komponenty/zadania/zadania.js";
import { pobierzHistorieAlarmowGdyPotrzebna } from "../komponenty/alarmy-dzialania/alarmy-dzialania.js";
import { pobierzDziennikGdyPotrzebny } from "../komponenty/historia-napraw/historia-napraw.js";
import { pobierzObszarZarzadzania } from "./zarzadzanie.js";
import { pobierzDaneConfig } from "./config-dane.js";
import { pobierzZPakietuNaZadanie } from "./pakiet-na-zadanie.js";
import { bezpiecznie } from "./rejestr-obszarow.js";
import { kolejnoscSerwerow, wylaczony } from "./serwery.js";
import { pobierzSzczegolyStronGdyPotrzebne } from "../komponenty/strony/strony.js";
import { przewinDoWskazanegoPliku } from "../komponenty/eksplorator/eksplorator.js";
import { zamontujEdytor } from "../komponenty/edytor/edytor.js";
import { zamontujTerminal } from "../komponenty/terminal/terminal.js";
import { rysujNawigacje } from "../komponenty/naglowek/naglowek.js";
import { rysujStopke } from "../komponenty/stopka/stopka.js";
import { normalizujPrzegladanie } from "../komponenty/przegladanie-opisow/przegladanie-opisow.js";
import { rysujPolaczenie } from "../komponenty/stan-polaczenia/stan-polaczenia.js";
import { rysujBaner } from "../komponenty/baner/baner.js";

/* ---------- Rysowanie widoku ---------- */
function zlozWidok(w) {
  const pasmo = naglowekStrony(w);
  const stat = statystyki(w.statystyki);
  const tresc = [w.przedLiczbami || null, stat].concat(w.tresc || []);
  let cialo;
  if (w.panel) {
    cialo = h("div", { klasa: ["opakowanie", "uklad-obszaru", "tresc-strony"], klucz: "uklad|obszar" },
      w.panel, h("div", { klucz: "tresc-obszaru", klasa: "tresc-obszaru" }, tresc));
  } else {
    cialo = h("div", { klasa: "opakowanie tresc-strony", klucz: "tresc" }, tresc);
  }
  return [pasmo, cialo];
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
  document.title = (krytyczne ? "(" + krytyczne + ") " : "") + (w && w.tytul ? w.tytul + " · " : "") + TYTUL_APLIKACJI;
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
  const w = bezpiecznie("widok", () => zbudujWidok(t), Object.assign(widokBrak(t), { h1: "Nie udało się pokazać tej strony", wstep: "Odśwież stronę. Jeśli problem wraca, sprawdź dziennik usługi." }));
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
  aktualizujTytul(w);
  if (nowa && opcje.nowaStrona) {
    window.scrollTo(0, opcje.przewinDo || 0);
    if (opcje.fokus) {
      const tytul = id("tytul-widoku");
      // Fokus na tytule służy czytnikom ekranu; opis obszaru z dymka nie ma otwierać się sam po przejściu (wisiałby poza znacznikami strony: audyt axe „region”).
      if (tytul) { tytul.focus({ preventScroll: true }); ukryjDymek(); }
      oglos("Otwarto: " + (w.tytul || w.h1));
    }
  }
  odswiezDymek();
  ustawFokusPoLiscie();
  zamontujEdytor(t);
  zamontujTerminal(t);
  przewinDoWskazanegoPliku(t);
  pobierzDziennikGdyPotrzebny(t);
  pobierzSzczegolyStronGdyPotrzebne(t);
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

export function odswiezWidok() {
  rysujWidok({ nowaStrona: false });
}
