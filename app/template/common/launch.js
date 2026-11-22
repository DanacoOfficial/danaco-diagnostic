// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "./stale.js";
import { liczbaLub } from "./formatting.js";
import { id } from "./dom-tree.js";
import { zaplanujDopasowanieTabel } from "../components/table/table.js";
import { rozbierzAdres } from "./routes.js";
import { kopia, poZmianieAdresu, stanHistorii, zapiszMiejsce, zapiszMiejscePozniej, zapiszTraseWStosie } from "./browser-history.js";
import { przygotujSprawdzanieWersji } from "../components/new-version/new-version.js";
import { przygotujPropozycjePowiadomien } from "../components/notifications-proposal/notifications-proposal.js";
import { przygotujInstalacjeAplikacji, zarejestrujSkryptPowiadomien } from "../components/phone/phone.js";
import { edycjaNiezapisana, kartaEdytora, zapytajOWyjscieZEdytora } from "../components/editor/editor.js";
import { rysujWidok, zdejmijAnimacje } from "./view-rendering.js";
import { przygotujPrzyciskiGorne } from "../components/header/header.js";
import {
  pokazLogowanie,
  przygotujPrzyciskWylogowania,
  sprawdzBezczynnosc,
  wczytajSesje,
  zanotujAktywnosc,
} from "../components/login/login.js";
import { cykl, cyklTeraz, wczytajStanPoczatkowy } from "./communication.js";
import { rysujPolaczenie } from "../components/connection-state/connection-state.js";
import { rysujBaner } from "../components/banner/banner.js";
import { ASYST, ASYST_PARAMETR_ROZMOWY, asystUruchom, asystZacznijZAdresuGdyGotowy } from "../components/assistant/assistant.js";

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
  zapiszTraseWStosie();
  rysujWidok({ nowaStrona: true, przewinDo: st && st.odwiedzony ? liczbaLub(st.przewiniecie, 0) : 0 });
  pokazLogowanie();
  window.addEventListener("hashchange", poZmianieAdresu);
  document.addEventListener("click", (e) => {
    const a = e.target.closest ? e.target.closest("a[href]") : null;
    if (a && edycjaNiezapisana() && e.button === 0 && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey) {
      const cel = a.getAttribute("href");
      if (cel.startsWith("#/") && cel !== location.hash && !kartaEdytora(rozbierzAdres(cel))) {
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
  const gora = id("gora");
  let czekaNaKlatke = false;
  window.addEventListener("scroll", () => {
    zapiszMiejscePozniej();
    if (czekaNaKlatke) return;
    czekaNaKlatke = true;
    requestAnimationFrame(() => { czekaNaKlatke = false; gora.classList.toggle("header-przewiniety", window.scrollY > 8); });
  }, { passive: true });
  id("widok").addEventListener("animationend", zdejmijAnimacje);
  window.addEventListener("resize", zaplanujDopasowanieTabel);
  if (document.fonts) document.fonts.addEventListener("loadingdone", zaplanujDopasowanieTabel);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) cyklTeraz(); });
  setInterval(() => { if (app.stan) { rysujPolaczenie(); rysujBaner(); } }, 15000);
  cykl();
}

uruchom();
