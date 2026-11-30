// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { CZAS } from "../../common/stale.js";
import { ilosc, tablica } from "../../common/formatting.js";
import { h, id, ikona } from "../../common/dom-tree.js";
import { komunikat } from "../message/message.js";
import { polaczSciezke, zapytaniePlikow } from "../explorer/explorer.js";
import {
  bityWpisu,
  jedenWpisUpr,
  nowyStanUprawnien,
  przyciskUpr,
  pytanieOZamknieciuUpr,
  upr,
  ustawUprawnienia,
  widokEdycjiUpr,
  widokPodgladuUpr,
  widokWynikuUpr,
} from "../permissions/permissions.js";

/* ---------- Okno uprawnień plików i katalogów ----------
   Właściwości pliku (fakty, rozmiar, suma SHA-256, historia) pokazuje panel szczegółów eksploratora (`properties-panel.js`, pakiet „files”); tu zostaje okno,
   w którym działa edytor uprawnień (`permissions.js`), schowek i pomocnicze elementy okien plików. */
const oknoWlasciwosci = id("okno-wlasciwosci");

export let wl = null;

export function nowyStanOgolnych() {
  return { laduje: false, blad: null, dane: null, rozmiar: null, suma: null, skopiowano: null, bladKopiowania: null };
}

export function nowyStanHistorii() {
  return { laduje: false, blad: null, wpisy: null };
}

function nowyStanWlasciwosci(serwer, katalog, nazwy, tylkoOdczyt) {
  const jeden = nazwy.length === 1;
  const nazwa = jeden ? nazwy[0] : null;
  return {
    serwer, katalog, nazwy, jeden, nazwa, sciezka: jeden ? polaczSciezke(katalog, nazwa) : null, tylkoOdczyt: !!tylkoOdczyt, zakladka: "uprawnienia",
    ogolne: nowyStanOgolnych(), historia: nowyStanHistorii(), op: null, praca: null, usuniety: null, pytanieOZamkniecie: false, zamykanieMimoPracy: false,
  };
}

export function otworzUprawnienia(serwer, katalog, nazwy) {
  wl = nowyStanWlasciwosci(serwer, katalog, nazwy, false);
  ustawUprawnienia(null);
  wczytajUprawnienia();
  rysujWlasciwosci();
  if (!oknoWlasciwosci.open) oknoWlasciwosci.showModal();
}

function trwaPracaWl() {
  return !!((upr && upr.zajete && !upr.zamykanieMimoPracy) || (wl && wl.praca && !wl.zamykanieMimoPracy));
}

export function zamknijWlasciwosci() {
  if (trwaPracaWl()) {
    if (upr && upr.zajete && !upr.zamykanieMimoPracy) upr.pytanieOZamkniecie = true;
    else wl.pytanieOZamkniecie = true;
    rysujWlasciwosci();
    return;
  }
  if (oknoWlasciwosci.open) oknoWlasciwosci.close();
}

oknoWlasciwosci.addEventListener("cancel", (e) => {
  if (trwaPracaWl()) { e.preventDefault(); zamknijWlasciwosci(); }
});

oknoWlasciwosci.addEventListener("close", () => {
  wl = null;
  ustawUprawnienia(null);
  oknoWlasciwosci.replaceChildren();
});

async function wczytajUprawnienia() {
  const moje = wl;
  if (upr) return;
  const sciezki = moje.nazwy.map((n) => polaczSciezke(moje.katalog, n));
  ustawUprawnienia(nowyStanUprawnien(moje.serwer, moje.katalog, sciezki));
  const u = upr;
  const w = await zapytaniePlikow("/api/pliki/uprawnienia/odczyt", { serwer: moje.serwer, sciezki }, CZAS.limitStan * 5);
  if (upr !== u) return;
  u.laduje = false;
  if (!w.ok) u.blad = w.blad || "Nie udało się odczytać uprawnień.";
  else {
    u.konta = tablica(w.dane.konta);
    u.grupy = tablica(w.dane.grupy);
    u.kontaPozostale = tablica(w.dane.konta_pozostale);
    u.grupyPozostale = tablica(w.dane.grupy_pozostale);
    u.wpisy = tablica(w.dane.wpisy).filter((x) => !x.odmowa);
    u.odmowy = tablica(w.dane.wpisy).filter((x) => x.odmowa);
    if (jedenWpisUpr(u)) {
      const wpis = u.wpisy[0];
      Object.assign(u, { wlasciciel: wpis.wlasciciel, grupa: wpis.grupa, prawa: bityWpisu(wpis) });
    }
  }
  rysujWlasciwosci();
}

export function rysujWlasciwosci() {
  if (!wl) { oknoWlasciwosci.replaceChildren(); return; }
  const aktywny = oknoWlasciwosci.querySelector(":focus");
  const klucz = aktywny ? aktywny.getAttribute("data-klucz") : null;
  const przewiniecie = oknoWlasciwosci.querySelector(".window-tresc");
  const przesuniecie = przewiniecie ? przewiniecie.scrollTop : 0;
  const zajete = !!(wl.praca || (upr && (upr.laduje || upr.zajete)));
  oknoWlasciwosci.setAttribute("aria-busy", zajete ? "true" : "false");
  oknoWlasciwosci.replaceChildren(h("div", { klasa: "window-wnetrze" },
    naglowekWlasciwosci(),
    pytanieOZamknieciuWl(),
    h("div", { klasa: "properties-panel", id: "wl-panel" }, widokUprawnien())));
  const nowaTresc = oknoWlasciwosci.querySelector(".window-tresc");
  if (nowaTresc) nowaTresc.scrollTop = przesuniecie;
  if (klucz) {
    const el = Array.from(oknoWlasciwosci.querySelectorAll("[data-klucz]")).find((x) => x.getAttribute("data-klucz") === klucz);
    if (el) el.focus();
  }
}

function naglowekWlasciwosci() {
  const tytul = wl.jeden ? wl.nazwa : (wl.nazwy.length > 1 ? ilosc(wl.nazwy.length, "wpis", "wpisy", "wpisów") : "Uprawnienia");
  return h("div", { klasa: "window-naglowek" },
    h("div", null,
      h("p", { klasa: "k-kicker" }, h("span", { klasa: "permissions-bez-lamania" }, "Uprawnienia ·"), " ", h("span", { klasa: "permissions-bez-lamania" }, wl.serwer)),
      h("h2", { id: "okno-wlasciwosci-tytul", klasa: "permissions-tytul" }, tytul)),
    h("button", { type: "button", klasa: "button-ikona", "aria-label": "Zamknij okno", klucz: "wl|zamknij", onclick: zamknijWlasciwosci }, ikona("zamknij")));
}

function pytanieOZamknieciuWl() {
  if (upr && upr.pytanieOZamkniecie) return pytanieOZamknieciuUpr(upr);
  if (!wl.pytanieOZamkniecie) return null;
  return h("div", { klasa: "permissions-pytanie", rola: "alert" },
    komunikat("uwaga", "Operacja trwa. Zamknięcie okna jej nie przerwie, ale nie zobaczysz wyniku."),
    h("div", { klasa: "button-rzad permissions-rzad-przyciskow" },
      przyciskUpr("Zostań", () => { wl.pytanieOZamkniecie = false; rysujWlasciwosci(); }, { obrys: true }),
      przyciskUpr("Zamknij mimo to", () => { wl.zamykanieMimoPracy = true; zamknijWlasciwosci(); })));
}

function widokUprawnien() {
  if (!upr) return h("div", { klasa: "window-tresc" }, h("p", { klasa: "loading", rola: "status" }, h("span", { klasa: "loading-kolko" }), "Odczytuję uprawnienia…"));
  return upr.krok === "podglad" ? widokPodgladuUpr(upr) : (upr.krok === "wynik" ? widokWynikuUpr(upr) : widokEdycjiUpr(upr));
}

export async function kopiujDoSchowka(tekst) {
  let udane = false;
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(tekst);
      udane = true;
    }
  } catch (_) {
    udane = false;
  }
  if (udane) return true;
  const pole = h("textarea", { klasa: "properties-schowek", readonly: true, "aria-hidden": "true", tabindex: "-1" });
  pole.value = tekst;
  // Otwarte okno modalne blokuje resztę strony, więc pole zapasowe musi leżeć w nim; poza oknem (np. element ścieżki) wystarcza strona.
  (oknoWlasciwosci.open ? oknoWlasciwosci : document.body).appendChild(pole);
  const fokus = document.activeElement;
  pole.select();
  try {
    udane = document.execCommand("copy");
  } catch (_) {
    udane = false;
  }
  pole.remove();
  if (fokus && fokus !== document.body && typeof fokus.focus === "function") fokus.focus({ preventScroll: true });
  return udane;
}

export function faktyWl(wiersze) {
  return h("dl", { klasa: "window-fakty properties-fakty" }, wiersze.filter(Boolean).map(([etykieta, tresc, klasa]) => [h("dt", null, etykieta), h("dd", { klasa: klasa || null }, tresc)]));
}

export function poleWl(klucz, etykieta, wartosc, zmiana, zatwierdz, wylaczone) {
  return h("label", { klasa: "permissions-pole" }, h("span", null, etykieta),
    h("input", { type: "text", klasa: "field-plikow permissions-pole-plikow", klucz, wartosc, spellcheck: "false", autocapitalize: "off", autocomplete: "off", disabled: wylaczone ? true : null,
      oninput: (e) => zmiana(e.target.value), onkeydown: (e) => { if (e.key === "Enter") { e.preventDefault(); zatwierdz(); } } }));
}
