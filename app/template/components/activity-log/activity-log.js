// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { h } from "../../common/dom-tree.js";
import { dataGodzina, fCzasSek, fDzien, ilosc, ms, tablica, tekstLub } from "../../common/formatting.js";
import { OPISY } from "../../common/descriptions.js";
import { zadanieJson } from "../../common/communication.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { zapamietajAdresStrony, zapiszTraseWStosie } from "../../common/browser-history.js";
import { adresDanacoConfig, adresKonfiguracji, adresKontenera, adresObszaru, adresPlikow, adresSerwera, adresUslugi, adresWydan, printerAddress } from "../../common/routes.js";
import { kolejnoscSerwerow } from "../../common/servers.js";
import { serviceConnected } from "../../common/service-connection.js";
import { poleWyboru } from "../../common/management.js";
import { rodzicSciezki } from "../explorer/explorer.js";
import { moznaZmieniacSerwery } from "../server-addition/server-addition.js";
import { dataTable } from "../data-table/data-table.js";
import { section } from "../section/section.js";
import { detailLayout, detailPanel, openDetailPanel } from "../detail-panel/detail-panel.js";
import { entryView, safeEntryId } from "../alerts/area-entry.js";
import { komunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { zapiszPlikCsv } from "../visits/visits-addresses.js";
import { powiadom } from "../notification/notification.js";
import { NAZWY_AKCJI } from "../repair-history/repair-history.js";
import { topicLabelOfRoute } from "../../common/route-registry.js";
import {
  CZYNNOSCI_NA_STRONIE, CZYNNOSCI_RODZAJE, CZYNNOSCI_WYNIKI, czynnosciCzasLokalny, czynnosciEtykietaAkcji, czynnosciEtykietaOsoby, czynnosciEtykietaRodzaju, czynnosciEtykietaWyniku,
  czynnosciFiltrAktywny, czynnosciFiltrZAdresu, czynnosciNazwaPlikuCsv, czynnosciOdnosnikCofniecia, czynnosciPodsumowanie, czynnosciPrzejscia, czynnosciWierszeCsv,
  czynnosciZapytanieAdresu, czynnosciZapytanieApi,
} from "./activity-log-model.js";

/* ---------- Historia czynności (#/historia-czynnosci): jeden dziennik czynności obu serwerów ----------
   Dane składa usługa (`GET /api/activity-log`: dziennik akcji, drukarka, historia zmian Danaco Config; drugi serwer przez SSH); strona tylko filtruje,
   sortuje, stronicuje i rozwija wiersz ze szczegółami. Filtry i strona są w adresie po „?”, więc widok da się zakładkować i odesłać. Cofnięcie to odnośnik do
   istniejącego mechanizmu (kosz, historia zmian, wydania, drukarka…), a nie osobna akcja tej strony. Przedrostek klas „activity-log-”. */
const CZYNNOSCI_ODSWIEZANIE_MS = 30000;
const CZYNNOSCI_LIMIT_ODCZYTU_MS = 60000;
const CZYNNOSCI_STAN = { filtr: null, adresZapytania: null, klucz: null, dane: null, blad: null, kodBledu: null, trwa: false, pobrano: 0, numer: 0, eksport: false };

Object.assign(OPISY, {
  historiaCzynnosci: {
    serwer: "Pokazuje tylko czynności dotyczące wybranego serwera. Wpis usługi bez serwera (np. poczta) należy do serwera, na którym go zapisano.",
    rodzaj: "Pokazuje tylko jeden rodzaj czynności: naprawy, pliki, kosz, Danaco Config, drukarkę, wydania, polecenia między serwerami albo logowania. W nawiasie liczba wpisów.",
    wynik: "Pokazuje tylko czynności wykonane, wykonane częściowo, zakończone błędem albo odrzucone (odmowa).",
    osoba: "Pokazuje tylko czynności jednej osoby albo programu: właściciela, asystenta AI, agenta lokalnego, drugiego serwera albo kogoś nieuwierzytelnionego.",
    kolejnosc: "Kolejność wpisów: według czasu, wyniku, rodzaju albo osoby. Usługa porządkuje całą historię, a nie tylko pokazaną stronę.",
    od: "Najstarszy dzień historii (włącznie, czas polski).",
    do: "Najnowszy dzień historii (włącznie, czas polski).",
    q: "Szuka w nazwie czynności, celu, serwerze, osobie, komunikacie i adresie źródła.",
    csv: "Zapisuje w pliku CSV wszystkie czynności pasujące do filtrów (najwyżej 5000 najnowszych), z czytelnymi nazwami.",
    wyczysc: "Usuwa wszystkie filtry; sortowanie zostaje.",
    ponow: "Pobiera historię czynności jeszcze raz.",
    szczegoly: "Pokazuje pełny czas, cel, komunikat, adres źródła i dane z pozostałych dzienników.",
    poprzednia: "Pokazuje starsze czynności.",
    nastepna: "Pokazuje nowsze czynności.",
    naStronie: "Ile czynności pokazać na jednej stronie.",
  },
});

/* Adresy cofnięcia i przejść: budowniczowie tras programu. Przejścia do plików wymagają możliwości zmian na serwerach (jak w historii napraw). */
function czynnosciAdresy() {
  return {
    obszar: adresObszaru, konfiguracja: (n) => adresKonfiguracji(n), danacoConfig: adresDanacoConfig, wydania: adresWydan, drukarka: printerAddress,
    usluga: adresUslugi, kontener: adresKontenera,
    katalog: moznaZmieniacSerwery() ? (n, sciezka) => adresPlikow(n, rodzicSciezki(sciezka)) : null,
  };
}

/* ---------- Filtr w adresie ---------- */
function czynnosciSynchronizujAdres() {
  const zapytanie = location.hash.split("?")[1] || "";
  if (CZYNNOSCI_STAN.filtr === null || zapytanie !== CZYNNOSCI_STAN.adresZapytania) {
    CZYNNOSCI_STAN.filtr = czynnosciFiltrZAdresu(zapytanie);
    CZYNNOSCI_STAN.adresZapytania = zapytanie;
  }
  return CZYNNOSCI_STAN.filtr;
}

function czynnosciZapiszAdres() {
  const zapytanie = czynnosciZapytanieAdresu(CZYNNOSCI_STAN.filtr);
  const baza = location.hash.split("?")[0];
  history.replaceState(history.state, "", baza + (zapytanie ? "?" + zapytanie : ""));
  CZYNNOSCI_STAN.adresZapytania = zapytanie;
  zapamietajAdresStrony();
  zapiszTraseWStosie();
}

/* Zmiana filtra albo sortowania wraca na pierwszą stronę i zamyka rozwinięty wiersz; zmiana samej strony zostawia filtry. */
function czynnosciZmien(zmiana) {
  const reset = "strona" in zmiana || "panel" in zmiana ? {} : { strona: "1", panel: "" };
  Object.assign(CZYNNOSCI_STAN.filtr, reset, zmiana);
  czynnosciZapiszAdres();
  // Otwarcie wiersza zmienia tylko adres; nowe dane trzeba pobrać wtedy, gdy zmieniło się zapytanie do usługi.
  if (czynnosciZapytanieApi(CZYNNOSCI_STAN.filtr, NAZWY_AKCJI, false) !== CZYNNOSCI_STAN.klucz) czynnosciPobierz(false);
  odswiezWidok();
}

function czynnosciWyczysc() {
  czynnosciZmien({ serwer: "", rodzaj: "", wynik: "", osoba: "", od: "", do: "", q: "" });
}

/* ---------- Pobranie danych ---------- */
function czynnosciPobierz(wymus) {
  if (!serviceConnected() || CZYNNOSCI_STAN.filtr === null) return;
  const stan = CZYNNOSCI_STAN;
  const zapytanie = czynnosciZapytanieApi(stan.filtr, NAZWY_AKCJI, false);
  const swieze = stan.klucz === zapytanie && stan.pobrano && Date.now() - stan.pobrano < CZYNNOSCI_ODSWIEZANIE_MS;
  if (!wymus && (swieze || (stan.trwa && stan.klucz === zapytanie))) return;
  stan.klucz = zapytanie;
  stan.trwa = true;
  const numer = stan.numer + 1;
  stan.numer = numer;
  zadanieJson(app.adres, "/api/activity-log" + zapytanie, { limit: CZYNNOSCI_LIMIT_ODCZYTU_MS }).then((r) => {
    if (numer !== stan.numer) return;
    stan.trwa = false;
    stan.pobrano = Date.now();
    if (r.status === 200 && r.dane && r.dane.ok === true && Array.isArray(r.dane.wpisy)) {
      Object.assign(stan, { dane: r.dane, blad: null, kodBledu: null });
    } else {
      const kod = r.dane && typeof r.dane.kod === "string" ? r.dane.kod : null;
      Object.assign(stan, {
        kodBledu: kod,
        blad: kod === "sesja-wygasla" ? "Sesja wygasła. Zaloguj się ponownie."
          : (r.status === 400 && r.dane && r.dane.komunikat ? r.dane.komunikat : "Nie udało się pobrać historii czynności z usługi diagnostyki."),
      });
    }
    odswiezWidok();
  });
}

/* Wszystkie czynności pasujące do filtrów (najwyżej 5000 najnowszych) do pliku CSV z czytelnymi nazwami. */
async function czynnosciEksportuj() {
  const stan = CZYNNOSCI_STAN;
  if (stan.eksport || !serviceConnected()) return;
  stan.eksport = true;
  odswiezWidok();
  const r = await zadanieJson(app.adres, "/api/activity-log" + czynnosciZapytanieApi(stan.filtr, NAZWY_AKCJI, true), { limit: CZYNNOSCI_LIMIT_ODCZYTU_MS });
  stan.eksport = false;
  if (r.status === 200 && r.dane && r.dane.ok === true && Array.isArray(r.dane.wpisy)) {
    const dzien = fDzien.format(Date.now());
    zapiszPlikCsv(czynnosciNazwaPlikuCsv(stan.filtr, dzien), czynnosciWierszeCsv(r.dane.wpisy, NAZWY_AKCJI, czynnosciAdresy()));
    const razem = Number.isFinite(r.dane.razem) ? r.dane.razem : r.dane.wpisy.length;
    powiadom("Zapisano " + ilosc(r.dane.wpisy.length, "czynność", "czynności", "czynności") + (razem > r.dane.wpisy.length ? " z " + razem + " (najnowsze)" : "") + ".", "ok");
  } else {
    powiadom("Nie udało się pobrać historii do pliku CSV.", "blad");
  }
  odswiezWidok();
}

/* ---------- Filtry ---------- */
function czynnosciListaSerwerow(liczniki, wybrany) {
  const lista = [...kolejnoscSerwerow(), ...Object.keys(liczniki)];
  if (wybrany) lista.push(wybrany);
  return [...new Set(lista)];
}

function czynnosciPoleDaty(klucz, etykieta, wartosc, opis, pole) {
  const idPola = "activity-log-" + klucz;
  return h("div", { klasa: "field", klucz: "czynnosci|pole|" + klucz },
    h("label", { for: idPola }, etykieta),
    h("input", { id: idPola, type: "date", klucz: "czynnosci|wejscie|" + klucz, wartosc, opis, onchange: (e) => czynnosciZmien({ [pole]: e.target.value }) }));
}

function czynnosciFiltry(d) {
  const f = CZYNNOSCI_STAN.filtr;
  const liczniki = d ? d.liczniki : { server: {}, source: {}, result: {}, actor: {} };
  const opcjeSerwerow = [["", "Wszystkie serwery"]].concat(czynnosciListaSerwerow(liczniki.server || {}, f.serwer).map((n) => [n, n + (Number.isFinite(liczniki.server[n]) ? " (" + liczniki.server[n] + ")" : "")]));
  const opcjeRodzajow = [["", "Wszystkie rodzaje"]].concat(CZYNNOSCI_RODZAJE.map(([id, tekst]) => [id, tekst + (Number.isFinite(liczniki.source[id]) ? " (" + liczniki.source[id] + ")" : "")]));
  const opcjeWynikow = [["", "Wszystkie wyniki"]].concat(CZYNNOSCI_WYNIKI.map(([id, tekst]) => [id, tekst + (Number.isFinite(liczniki.result[id]) ? " (" + liczniki.result[id] + ")" : "")]));
  const osoby = [...new Set([...Object.keys(liczniki.actor || {}), ...(f.osoba ? [f.osoba] : [])])].sort();
  const opcjeOsob = [["", "Wszystkie osoby"]].concat(osoby.map((o) => [o, czynnosciEtykietaOsoby(o) + (Number.isFinite(liczniki.actor[o]) ? " (" + liczniki.actor[o] + ")" : "")]));
  return h("form", {
    klasa: "activity-log-filtry", klucz: "czynnosci|filtry", rola: "search", "aria-label": "Filtry historii czynności", novalidate: true,
    onsubmit: (e) => { e.preventDefault(); const pole = e.currentTarget.querySelector("input[type=search]"); if (pole) czynnosciZmien({ q: pole.value.trim() }); },
  },
  poleWyboru({ klucz: "czynnosci-serwer", etykieta: "Serwer", wartosc: f.serwer, opis: OPISY.historiaCzynnosci.serwer, opcje: opcjeSerwerow, zmiana: (v) => czynnosciZmien({ serwer: v }) }),
  poleWyboru({ klucz: "czynnosci-rodzaj", etykieta: "Rodzaj", wartosc: f.rodzaj, opis: OPISY.historiaCzynnosci.rodzaj, opcje: opcjeRodzajow, zmiana: (v) => czynnosciZmien({ rodzaj: v }) }),
  poleWyboru({ klucz: "czynnosci-wynik", etykieta: "Wynik", wartosc: f.wynik, opis: OPISY.historiaCzynnosci.wynik, opcje: opcjeWynikow, zmiana: (v) => czynnosciZmien({ wynik: v }) }),
  poleWyboru({ klucz: "czynnosci-osoba", etykieta: "Osoba", wartosc: f.osoba, opis: OPISY.historiaCzynnosci.osoba, opcje: opcjeOsob, zmiana: (v) => czynnosciZmien({ osoba: v }) }),
  poleWyboru({ klucz: "czynnosci-kolejnosc", etykieta: "Kolejność", wartosc: f.sortuj + ":" + f.kierunek, opis: OPISY.historiaCzynnosci.kolejnosc, opcje: CZYNNOSCI_KOLEJNOSCI,
    zmiana: (v) => { const [sortuj, kierunek] = v.split(":"); czynnosciZmien({ sortuj, kierunek }); } }),
  czynnosciPoleDaty("od", "Od dnia", f.od, OPISY.historiaCzynnosci.od, "od"),
  czynnosciPoleDaty("do", "Do dnia", f.do, OPISY.historiaCzynnosci.do, "do"),
  h("div", { klasa: "field activity-log-szukaj", klucz: "czynnosci|pole|q" },
    h("label", { for: "activity-log-q" }, "Szukaj"),
    h("input", {
      id: "activity-log-q", type: "search", klucz: "czynnosci|wejscie|q|" + f.q, wartosc: f.q, maxlength: "100", autocomplete: "off", opis: OPISY.historiaCzynnosci.q,
      onchange: (e) => czynnosciZmien({ q: e.target.value.trim() }),
    })),
  h("div", { klasa: "activity-log-przyciski", klucz: "czynnosci|przyciski" },
    h("button", { type: "submit", klasa: "button button-obrys button-maly", klucz: "czynnosci|zastosuj", opis: "Szuka wpisanego tekstu w historii." }, "Zastosuj"),
    czynnosciFiltrAktywny(f) ? h("button", { type: "button", klasa: "arrow-link", klucz: "czynnosci|wyczysc", opis: OPISY.historiaCzynnosci.wyczysc, onclick: czynnosciWyczysc }, "Wyczyść filtry") : null));
}

/* ---------- Wiersze ---------- */
function czynnosciCzasPelny(iso) {
  const t = ms(iso);
  return t === null ? null : fDzien.format(t) + " " + fCzasSek.format(t);
}

/* Panel wpisu (`?panel=`): fakty z dziennika, odnośnik cofnięcia i przejścia do elementu. */
function czynnosciPanel(wiersz) {
  const w = wiersz.w;
  const sz = w.details && typeof w.details === "object" ? w.details : {};
  const wydruk = sz.wydruk && typeof sz.wydruk === "object" ? sz.wydruk : null;
  const zatwierdzenie = sz.zatwierdzenie && typeof sz.zatwierdzenie === "object" ? sz.zatwierdzenie : null;
  const cel = sz.cel && typeof sz.cel === "object" ? JSON.stringify(sz.cel) : null;
  const wynik = czynnosciEtykietaWyniku(w);
  const addresses = czynnosciAdresy();
  const cofniecie = czynnosciOdnosnikCofniecia(w.undo_ref, addresses);
  return {
    title: czynnosciEtykietaAkcji(w, NAZWY_AKCJI), kicker: czynnosciEtykietaRodzaju(w.source),
    facts: [
      { id: "czas", label: "Czas", value: czynnosciCzasPelny(w.time) },
      { id: "serwer", label: "Serwer", value: w.server || null },
      { id: "osoba", label: "Osoba", value: czynnosciEtykietaOsoby(w.actor) },
      { id: "wynik", label: "Wynik", value: sz.komunikat || null, state: { level: wynik.poziom, text: wynik.tekst } },
      { id: "cel", label: "Cel", value: w.target || null, mono: true },
      { id: "adres", label: "Adres źródła", value: sz.adres || null, mono: true },
      { id: "kolejka", label: "Pozycja kolejki", value: sz.kolejka || null, mono: true },
      { id: "zlecenie", label: "Zlecenie od serwera", value: typeof sz.zlecenie === "string" ? sz.zlecenie.replace(/^zlecenie:/, "") : null },
      { id: "odczytano", label: "Odczytano z serwera", value: sz.odczytano_z || null },
      { id: "strona-drukarki", label: "Strona drukarki", value: sz.strona_drukarki || null, mono: true },
      { id: "wydruk", label: "Wydruk", value: wydruk ? [wydruk.file_name, wydruk.preset, wydruk.copies ? wydruk.copies + " kop." : null, wydruk.job_id ? "zlecenie " + wydruk.job_id : null, wydruk.state].filter(Boolean).join(", ") : null },
      { id: "zatwierdzenie", label: "Zatwierdzenie", value: zatwierdzenie ? String(zatwierdzenie.commit).slice(0, 7) + (zatwierdzenie.mozna_cofnac ? " (można cofnąć)" : "") : null, mono: true },
      { id: "dane-celu", label: "Dane celu", value: cel, mono: true },
    ].filter((fakt) => fakt.value !== null || fakt.state),
    related: czynnosciPrzejscia(w, addresses).concat(cofniecie ? [cofniecie] : []).map((p) => ({ label: p.tekst, href: p.adres })),
  };
}

function czynnosciLinki(lista, klucz) {
  const wazne = lista.filter(Boolean);
  if (!wazne.length) return null;
  return h("span", { klasa: "activity-log-linki", klucz }, wazne.map((p) => h("a", { klasa: "activity-log-link", href: p.adres, klucz: klucz + "|" + p.tekst, "data-akcja": "activity-link", opis: p.opis || null }, p.tekst)));
}

function czynnosciWiersze(wpisy) {
  const uzyte = new Set();
  return wpisy.map((w) => ({ id: safeEntryId(w.id, uzyte), w }));
}

/* Czynność: nazwa i cel, pod spodem przejścia do elementu (usługa, kontener, katalog). */
function czynnosciCzynnosc(w) {
  const przejscia = czynnosciPrzejscia(w, czynnosciAdresy());
  return [h("span", { klasa: "activity-log-nazwa", klucz: "nazwa" }, czynnosciEtykietaAkcji(w, NAZWY_AKCJI)),
    w.target ? h("span", { klasa: "activity-log-cel mono", klucz: "cel" }, w.target) : null,
    czynnosciLinki(przejscia, "przejscia|" + w.id)];
}

function czynnosciCofniecie(w) {
  const odnosnik = czynnosciOdnosnikCofniecia(w.undo_ref, czynnosciAdresy());
  return odnosnik ? czynnosciLinki([odnosnik], "cofniecie|" + w.id) : "";
}

function czynnosciWynik(w) {
  const e = czynnosciEtykietaWyniku(w);
  return plakietka(e.poziom, e.tekst, e.opis);
}

/* Kolejność ustala usługa (sortowanie liczy się przed stronicowaniem), więc to lista wyboru w filtrach, a nie nagłówki kolumn tabeli. */
const CZYNNOSCI_KOLEJNOSCI = [["time:desc", "Czas: od najnowszej"], ["time:asc", "Czas: od najstarszej"], ["result:asc", "Wynik"], ["source:asc", "Rodzaj"], ["actor:asc", "Osoba"]];

function czynnosciTabela(wiersze) {
  return dataTable({
    key: "activity-log", label: "Historia czynności", rows: wiersze, emptyText: "W historii nie ma jeszcze żadnych czynności.",
    rowLabel: (x) => czynnosciEtykietaAkcji(x.w, NAZWY_AKCJI) + " z " + (dataGodzina(x.w.time) || "nieznanego czasu"),
    columns: [
      { id: "czas", label: "Czas", priority: 1, main: true, render: (x) => [h("span", { klucz: "czas" }, dataGodzina(x.w.time) || "—"),
        kolejnoscSerwerow().includes(x.w.server) ? h("a", { klasa: "activity-log-serwer", klucz: "serwer", href: adresSerwera(x.w.server), opis: "Strona serwera " + x.w.server }, x.w.server) : (x.w.server ? h("span", { klasa: "activity-log-serwer", klucz: "serwer" }, x.w.server) : null)] },
      { id: "akcja", label: "Czynność", priority: 1, render: (x) => czynnosciCzynnosc(x.w) },
      { id: "wynik", label: "Wynik", priority: 1, render: (x) => czynnosciWynik(x.w) },
      { id: "rodzaj", label: "Rodzaj", priority: 3, render: (x) => czynnosciEtykietaRodzaju(x.w.source) },
      { id: "osoba", label: "Osoba", priority: 2, render: (x) => czynnosciEtykietaOsoby(x.w.actor) },
      { id: "cofniecie", label: "Cofnięcie", priority: 4, render: (x) => czynnosciCofniecie(x.w) },
    ],
    actions: (x) => ({ main: { label: "Szczegóły", rowClick: true, icon: "szewron", attrs: { "data-panel-opener": x.id, opis: OPISY.historiaCzynnosci.szczegoly }, onclick: () => openDetailPanel(x.id) } }),
  });
}

function czynnosciStrony(d) {
  const f = CZYNNOSCI_STAN.filtr;
  const strona = d.strona;
  return h("nav", { klasa: "activity-log-strony", klucz: "czynnosci|strony", "aria-label": "Strony historii czynności" },
    h("button", {
      type: "button", klasa: "button button-obrys button-maly", klucz: "strony|poprzednia", disabled: strona <= 1 ? true : null, opis: OPISY.historiaCzynnosci.nastepna,
      onclick: () => czynnosciZmien({ strona: String(strona - 1), panel: "" }),
    }, "Nowsze"),
    h("span", { klasa: "activity-log-numer", klucz: "czynnosci|numer", "aria-live": "polite" }, "Strona " + strona + " z " + d.stron + " · " + ilosc(d.razem, "czynność", "czynności", "czynności")),
    h("button", {
      type: "button", klasa: "button button-obrys button-maly", klucz: "strony|nastepna", disabled: strona >= d.stron ? true : null, opis: OPISY.historiaCzynnosci.poprzednia,
      onclick: () => czynnosciZmien({ strona: String(strona + 1), panel: "" }),
    }, "Starsze"),
    poleWyboru({ klucz: "czynnosci-na-stronie", etykieta: "Na stronie", wartosc: f.na_stronie, opis: OPISY.historiaCzynnosci.naStronie, opcje: CZYNNOSCI_NA_STRONIE.map((n) => [n, n]), zmiana: (v) => czynnosciZmien({ na_stronie: v }) }));
}

function czynnosciUwagi(d) {
  return [
    ...tablica(d.serwery_bez_danych).map((s) => komunikat("uwaga", "Brak danych z serwera " + s.serwer + ": " + s.powod + " Pokazuję czynności pozostałych serwerów.", null)),
    d.niepelny ? komunikat("info", "Odczyt objął tylko najnowszą część dziennika (100 000 wierszy na serwer). Starsze czynności zobaczysz po zawężeniu zakresu dat.", null) : null,
  ];
}

function czynnosciTresc() {
  const stan = CZYNNOSCI_STAN;
  const d = stan.dane;
  const wiersze = czynnosciWiersze(d ? tablica(d.wpisy).filter((w) => w && typeof w === "object") : []);
  const panel = detailPanel({ key: "activity-log", items: wiersze, getId: (x) => x.id, render: czynnosciPanel });
  const lista = entryView("activity-log", { dane: d, blad: stan.blad, trwa: stan.trwa, pobrano: stan.pobrano }, {
    what: "historię czynności", emptyWhat: "czynności", height: 320, reload: () => czynnosciPobierz(true), isEmpty: (x) => !tablica(x.wpisy).length,
    nextStep: czynnosciFiltrAktywny(stan.filtr) ? { label: "Wyczyść filtry", onclick: czynnosciWyczysc } : null,
    render: (dane) => [czynnosciTabela(wiersze), czynnosciStrony(dane)],
  });
  return [
    czynnosciFiltry(d),
    ...(d ? czynnosciUwagi(d) : []),
    section({ key: "activity-log", title: "Czynności", subtitle: "Naprawy, pliki z edytora, kosz, Danaco Config, drukarka, polecenia podpisane między serwerami, logowania i wydania — od najnowszej." }, detailLayout(lista, panel)),
  ];
}

/* ---------- Widok ---------- */
export function widokHistoriiCzynnosci(t) {
  const stan = CZYNNOSCI_STAN;
  const naglowek = {
    tytul: "Historia czynności", kicker: topicLabelOfRoute("activity-log"), h1: "Historia czynności",
    lead: "Co zrobiono na obu serwerach i przez kogo: naprawy, pliki, kosz, Danaco Config, drukarka, polecenia między serwerami, logowania i wydania.",
    refresh: () => czynnosciPobierz(true), freshness: { at: stan.pobrano || null, source: "auto", connected: serviceConnected() },
  };
  if (!serviceConnected()) return Object.assign(naglowek, { tresc: [komunikat("info", "Historia czynności jest dostępna, gdy strona ma połączenie z usługą diagnostyki.")] });
  czynnosciSynchronizujAdres();
  czynnosciPobierz(false);
  const podsumowanie = czynnosciPodsumowanie(stan.dane);
  const aktywny = czynnosciFiltrAktywny(stan.filtr);
  return Object.assign(naglowek, {
    actions: { main: { id: "csv", label: stan.eksport ? "Przygotowuję plik…" : "Pobierz CSV", opis: OPISY.historiaCzynnosci.csv, disabled: stan.eksport || !stan.dane || !podsumowanie.razem, onclick: czynnosciEksportuj } },
    statystyki: stan.dane ? [
      { etykieta: "Czynności", wartosc: String(podsumowanie.razem), kontekst: aktywny ? "pasujących do filtrów" : "w dzienniku obu serwerów" },
      { etykieta: "Błędy i odmowy", wartosc: String(podsumowanie.problemy), kontekst: "w tym zakresie" },
      { etykieta: "Ostatnia czynność", wartosc: podsumowanie.ostatnia ? tekstLub(dataGodzina(podsumowanie.ostatnia), "—") : "—", slowna: true, kontekst: podsumowanie.ostatnia ? czynnosciCzasLokalny(podsumowanie.ostatnia) : null },
    ] : null,
    tresc: [h("div", { klasa: "activity-log-tresc", klucz: "activity-log|tresc" }, czynnosciTresc())],
  });
}
