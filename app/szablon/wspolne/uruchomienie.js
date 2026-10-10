import { app } from "./stale.js";
import { liczbaLub } from "./formatowanie.js";
import { id } from "./drzewo-dom.js";
import { zaplanujDopasowanieTabel } from "../komponenty/tabela/tabela.js";
import { adresPomocy, rozbierzAdres } from "./trasy.js";
import { kopia, nawiguj, poZmianieAdresu, stanHistorii, zapiszMiejsce, zapiszMiejscePozniej } from "./historia-przegladarki.js";
import { przygotujSprawdzanieWersji } from "../komponenty/nowa-wersja/nowa-wersja.js";
import { przygotujPropozycjePowiadomien } from "../komponenty/propozycja-powiadomien/propozycja-powiadomien.js";
import { przygotujInstalacjeAplikacji, zarejestrujSkryptPowiadomien } from "../komponenty/telefon/telefon.js";
import { edycjaNiezapisana, zapytajOWyjscieZEdytora } from "../komponenty/edytor/edytor.js";
import { rysujWidok, zdejmijAnimacje } from "./rysowanie-widoku.js";
import { przygotujPrzyciskiGorne } from "../komponenty/naglowek/naglowek.js";
import {
  pokazLogowanie,
  przygotujPrzyciskWylogowania,
  sprawdzBezczynnosc,
  wczytajSesje,
  zanotujAktywnosc,
} from "../komponenty/logowanie/logowanie.js";
import { cykl, cyklTeraz, wczytajStanPoczatkowy } from "./komunikacja.js";
import { rysujPolaczenie } from "../komponenty/stan-polaczenia/stan-polaczenia.js";
import { rysujBaner } from "../komponenty/baner/baner.js";
import { ASYST, ASYST_PARAMETR_ROZMOWY, asystUruchom, asystZacznijZAdresuGdyGotowy } from "../komponenty/asystent/asystent.js";

function uruchom() {
  app.sesja = wczytajSesje();
  app.ostatniaAktywnosc = Date.now();
  zarejestrujSkryptPowiadomien();
  przygotujSprawdzanieWersji();
  przygotujInstalacjeAplikacji();
  przygotujPropozycjePowiadomien();
  przygotujPrzyciskiGorne();
  asystUruchom();
  przygotujPrzyciskWylogowania();
  for (const zdarzenie of ["pointerdown", "keydown", "wheel", "touchstart"]) document.addEventListener(zdarzenie, zanotujAktywnosc, { passive: true, capture: true });
  setInterval(sprawdzBezczynnosc, 30 * 1000);
  try { history.scrollRestoration = "manual"; } catch (_) { /* starsze przeglądarki */ }
  app.stanZPliku = wczytajStanPoczatkowy();
  app.stan = app.stanZPliku;
  app.zrodloStanu = "plik";
  const st = stanHistorii();
  if (st && st.odwiedzony) {
    app.nr = liczbaLub(st.nr, 0);
    app.ui.listy = kopia(st.listy);
    app.ui.filtry = kopia(st.filtry);
  } else {
    zapiszMiejsce();
  }
  const parametry = new URLSearchParams(location.search);
  if (parametry.get("reset")) {
    app.biletResetu = parametry.get("reset");
    history.replaceState(history.state, "", location.pathname + location.hash);
  }
  if (parametry.get(ASYST_PARAMETR_ROZMOWY) === "glosowa") {
    ASYST.glos.startZAdresu = true;
    history.replaceState(history.state, "", location.pathname + location.hash);
    asystZacznijZAdresuGdyGotowy();
  }
  app.trasa = rozbierzAdres(location.hash);
  rysujWidok({ nowaStrona: true, przewinDo: st && st.odwiedzony ? liczbaLub(st.przewiniecie, 0) : 0 });
  pokazLogowanie();
  window.addEventListener("hashchange", poZmianieAdresu);
  document.addEventListener("click", (e) => {
    const a = e.target.closest ? e.target.closest("a[href]") : null;
    if (a && edycjaNiezapisana() && e.button === 0 && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey) {
      const cel = a.getAttribute("href");
      if (cel.startsWith("#/") && cel !== location.hash) {
        e.preventDefault();
        e.stopPropagation();
        zapytajOWyjscieZEdytora(cel);
        return;
      }
    }
    if (a && a.getAttribute("href") === "#tresc") {
      e.preventDefault();
      const tytul = id("tytul-widoku") || id("tresc");
      tytul.focus();
      return;
    }
    if (a && a.getAttribute("href").startsWith("#/") && e.button === 0 && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey) zapiszMiejsce();
  }, true);
  document.addEventListener("keydown", (e) => {
    if (e.key !== "?" || e.ctrlKey || e.altKey || e.metaKey) return;
    const t = e.target;
    if (t && t.matches && t.matches("input, textarea, select")) return;
    if (document.querySelector("dialog[open]")) return;
    e.preventDefault();
    nawiguj(adresPomocy());
  });
  const gora = id("gora");
  let czekaNaKlatke = false;
  window.addEventListener("scroll", () => {
    zapiszMiejscePozniej();
    if (czekaNaKlatke) return;
    czekaNaKlatke = true;
    requestAnimationFrame(() => { czekaNaKlatke = false; gora.classList.toggle("naglowek-przewiniety", window.scrollY > 8); });
  }, { passive: true });
  id("widok").addEventListener("animationend", zdejmijAnimacje);
  window.addEventListener("resize", zaplanujDopasowanieTabel);
  if (document.fonts) document.fonts.addEventListener("loadingdone", zaplanujDopasowanieTabel);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) cyklTeraz(); });
  setInterval(() => { if (app.stan) { rysujPolaczenie(); rysujBaner(); } }, 15000);
  cykl();
}

uruchom();
