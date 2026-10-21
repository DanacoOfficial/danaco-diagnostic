import { app } from "../../wspolne/stale.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { dataGodzina, fCzasSek, fDzien, ilosc, ms, tablica, tekstLub } from "../../wspolne/formatowanie.js";
import { OPISY } from "../../wspolne/opisy.js";
import { zadanieJson } from "../../wspolne/komunikacja.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { zapamietajAdresStrony, zapiszTraseWStosie } from "../../wspolne/historia-przegladarki.js";
import { adresDanacoConfig, adresKonfiguracji, adresKontenera, adresObszaru, adresPlikow, adresSerwera, adresUslugi, adresWydan, printerAddress } from "../../wspolne/trasy.js";
import { kolejnoscSerwerow } from "../../wspolne/serwery.js";
import { bladPobierania, ladowanie } from "../../wspolne/elementy-config.js";
import { poleWyboru } from "../../wspolne/zarzadzanie.js";
import { rodzicSciezki } from "../eksplorator/eksplorator.js";
import { moznaZmieniacSerwery } from "../serwery-dodawanie/serwery-dodawanie.js";
import { drugaLinia, tabela } from "../tabela/tabela.js";
import { blok } from "../blok/blok.js";
import { komunikat } from "../komunikat/komunikat.js";
import { plakietka } from "../plakietka/plakietka.js";
import { zapiszPlikCsv } from "../odwiedziny/odwiedziny-adresy.js";
import { powiadom } from "../powiadomienie/powiadomienie.js";
import { NAZWY_AKCJI } from "../historia-napraw/historia-napraw.js";
import { nadtytulTrasy } from "../obszary/obszary-model.js";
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

OPISY.kolumny.historiaCzynnosci = {
  czas: "Kiedy czynność zapisano w dzienniku (czas polski). Pod spodem serwer, którego dotyczyła.",
  akcja: "Co zrobiono i czego dotyczyło. Rozwiń wiersz, żeby zobaczyć szczegóły.",
  rodzaj: "Rodzaj czynności: naprawa, plik, kosz, Danaco Config, drukarka, wydanie, polecenie między serwerami albo logowanie.",
  osoba: "Kto wykonał czynność: właściciel, asystent AI, agent lokalny, drugi serwer albo ktoś nieuwierzytelniony.",
  wynik: "Wykonano, wykonano częściowo, błąd albo odmowa (np. złe hasło).",
  cofniecie: "Odnośnik do istniejącego mechanizmu, który cofa tę czynność (np. kosz, historia zmian, wydania).",
};

/* Sortowanie według czasu, wyniku, rodzaju i osoby: usługa porządkuje je jak listy filtrów (nie alfabetem identyfikatorów), więc kolejność zgadza się z nazwami na stronie.
   Nazwy czynności zna tylko strona, dlatego ta kolumna nie ma sortowania. */
const CZYNNOSCI_KOLUMNY_SORTOWANIA = { czas: "time", rodzaj: "source", osoba: "actor", wynik: "result" };

function czynnosciPolaczony() {
  return app.tryb === "na-zywo" && !!app.sesja && !!app.adres;
}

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
  if (!czynnosciPolaczony() || CZYNNOSCI_STAN.filtr === null) return;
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
  if (stan.eksport || !czynnosciPolaczony()) return;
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
  return h("div", { klasa: "pole", klucz: "czynnosci|pole|" + klucz },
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
  czynnosciPoleDaty("od", "Od dnia", f.od, OPISY.historiaCzynnosci.od, "od"),
  czynnosciPoleDaty("do", "Do dnia", f.do, OPISY.historiaCzynnosci.do, "do"),
  h("div", { klasa: "pole activity-log-szukaj", klucz: "czynnosci|pole|q" },
    h("label", { for: "activity-log-q" }, "Szukaj"),
    h("input", {
      id: "activity-log-q", type: "search", klucz: "czynnosci|wejscie|q|" + f.q, wartosc: f.q, maxlength: "100", autocomplete: "off", opis: OPISY.historiaCzynnosci.q,
      onchange: (e) => czynnosciZmien({ q: e.target.value.trim() }),
    })),
  h("div", { klasa: "activity-log-przyciski", klucz: "czynnosci|przyciski" },
    h("button", { type: "submit", klasa: "przycisk przycisk-obrys przycisk-maly", klucz: "czynnosci|zastosuj", opis: "Szuka wpisanego tekstu w historii." }, "Zastosuj"),
    czynnosciFiltrAktywny(f) ? h("button", { type: "button", klasa: "link-strzalka", klucz: "czynnosci|wyczysc", opis: OPISY.historiaCzynnosci.wyczysc, onclick: czynnosciWyczysc }, "Wyczyść filtry") : null));
}

/* ---------- Wiersze ---------- */
function czynnosciPoleSzczegolow(etykieta, wartosc, mono) {
  if (wartosc === null || wartosc === undefined || wartosc === "") return null;
  return h("div", { klucz: "szczegol|" + etykieta }, h("dt", null, etykieta), h("dd", { klasa: mono ? "mono" : null }, wartosc));
}

function czynnosciCzasPelny(iso) {
  const t = ms(iso);
  return t === null ? null : fDzien.format(t) + " " + fCzasSek.format(t);
}

function czynnosciSzczegoly(w) {
  const sz = w.details && typeof w.details === "object" ? w.details : {};
  const wydruk = sz.wydruk && typeof sz.wydruk === "object" ? sz.wydruk : null;
  const zatwierdzenie = sz.zatwierdzenie && typeof sz.zatwierdzenie === "object" ? sz.zatwierdzenie : null;
  const cel = sz.cel && typeof sz.cel === "object" ? JSON.stringify(sz.cel, null, 2) : null;
  const wynik = czynnosciEtykietaWyniku(w);
  return h("div", { klasa: "activity-log-szczegoly", klucz: "szczegoly|" + w.id },
    h("dl", { klasa: "activity-log-fakty" },
      czynnosciPoleSzczegolow("Czas", czynnosciCzasPelny(w.time)),
      czynnosciPoleSzczegolow("Serwer", w.server),
      czynnosciPoleSzczegolow("Osoba", czynnosciEtykietaOsoby(w.actor)),
      czynnosciPoleSzczegolow("Rodzaj", czynnosciEtykietaRodzaju(w.source)),
      czynnosciPoleSzczegolow("Wynik", wynik.tekst),
      czynnosciPoleSzczegolow("Komunikat", sz.komunikat),
      czynnosciPoleSzczegolow("Adres źródła", sz.adres, true),
      czynnosciPoleSzczegolow("Pozycja kolejki", sz.kolejka, true),
      czynnosciPoleSzczegolow("Zlecenie od serwera", typeof sz.zlecenie === "string" ? sz.zlecenie.replace(/^zlecenie:/, "") : null),
      czynnosciPoleSzczegolow("Odczytano z serwera", sz.odczytano_z),
      czynnosciPoleSzczegolow("Strona drukarki", sz.strona_drukarki, true),
      wydruk ? czynnosciPoleSzczegolow("Wydruk", [wydruk.file_name, wydruk.preset, wydruk.copies ? wydruk.copies + " kop." : null, wydruk.job_id ? "zlecenie " + wydruk.job_id : null, wydruk.state].filter(Boolean).join(", ")) : null,
      zatwierdzenie ? czynnosciPoleSzczegolow("Zatwierdzenie", String(zatwierdzenie.commit).slice(0, 7) + (zatwierdzenie.mozna_cofnac ? " (można cofnąć)" : ""), true) : null),
    cel ? h("pre", { klasa: "activity-log-cel-json mono", tabindex: "0", "aria-label": "Cel czynności" }, cel) : null);
}

function czynnosciLinki(lista, klucz) {
  const wazne = lista.filter(Boolean);
  if (!wazne.length) return null;
  return h("span", { klasa: "activity-log-linki", klucz }, wazne.map((p) => h("a", { klasa: "activity-log-link", href: p.adres, klucz: klucz + "|" + p.tekst, opis: p.opis || null }, p.tekst)));
}

function czynnosciCzynnosc(w) {
  const etykieta = czynnosciEtykietaAkcji(w, NAZWY_AKCJI);
  const otwarte = CZYNNOSCI_STAN.filtr.panel === w.id;
  const przejscia = czynnosciPrzejscia(w, czynnosciAdresy());
  return h("div", { klasa: "activity-log-czynnosc", klucz: "czynnosc|" + w.id },
    h("details", {
      klasa: "activity-log-wiersz", open: otwarte ? true : null, klucz: "wiersz|" + w.id,
      // Zdarzenie wywołane przez samo rysowanie (stan zgodny z adresem) niczego nie zmienia; otwarcie wiersza zamyka poprzedni.
      ontoggle: (e) => {
        const otwarty = e.currentTarget.open;
        if (otwarty === (CZYNNOSCI_STAN.filtr.panel === w.id)) return;
        czynnosciZmien({ panel: otwarty ? w.id : "" });
      },
    },
    h("summary", { klasa: "activity-log-przelacznik", opis: OPISY.historiaCzynnosci.szczegoly, "aria-label": "Szczegóły: " + etykieta + (w.target ? ", " + w.target : "") },
      h("span", { klasa: "activity-log-nazwa" }, etykieta),
      w.target ? h("span", { klasa: "activity-log-cel mono tabela-mono" }, w.target) : null,
      ikona("szewron", "activity-log-szewron")),
    otwarte ? czynnosciSzczegoly(w) : null),
    czynnosciLinki(przejscia, "przejscia|" + w.id));
}

function czynnosciCofniecie(w) {
  const odnosnik = czynnosciOdnosnikCofniecia(w.undo_ref, czynnosciAdresy());
  return odnosnik ? czynnosciLinki([odnosnik], "cofniecie|" + w.id) : "";
}

function czynnosciWynik(w) {
  const e = czynnosciEtykietaWyniku(w);
  return plakietka(e.poziom, e.tekst, e.opis);
}

function czynnosciNaglowekSortowania(kolumna, tekst) {
  const pole = CZYNNOSCI_KOLUMNY_SORTOWANIA[kolumna];
  const f = CZYNNOSCI_STAN.filtr;
  const aktywna = f.sortuj === pole;
  const nowy = aktywna ? (f.kierunek === "asc" ? "desc" : "asc") : (pole === "time" ? "desc" : "asc");
  return h("button", {
    type: "button", klasa: "activity-log-sortuj", klucz: "sortuj|" + kolumna,
    "aria-label": "Sortuj według: " + tekst.toLowerCase() + (aktywna ? ", teraz " + (f.kierunek === "asc" ? "rosnąco" : "malejąco") : ""),
    onclick: () => czynnosciZmien({ sortuj: pole, kierunek: nowy }),
  }, tekst, aktywna ? h("span", { klasa: "activity-log-kierunek", "aria-hidden": "true" }, f.kierunek === "asc" ? "↑" : "↓") : null);
}

function czynnosciTabela(wpisy) {
  const wiersze = wpisy.map((w) => ({
    klucz: w.id,
    komorki: {
      czas: { tresc: [h("span", { klasa: "tabela-nazwa-wiersza" }, dataGodzina(w.time) || "—"),
        kolejnoscSerwerow().includes(w.server) ? h("a", { klasa: "tabela-druga-linia", href: adresSerwera(w.server), opis: "Strona serwera " + w.server }, w.server) : drugaLinia(w.server)] },
      akcja: { tresc: czynnosciCzynnosc(w) },
      rodzaj: czynnosciEtykietaRodzaju(w.source),
      osoba: czynnosciEtykietaOsoby(w.actor),
      wynik: { tresc: czynnosciWynik(w) },
      cofniecie: { tresc: czynnosciCofniecie(w) },
    },
  }));
  return tabela({
    id: "tabela-activity-log", rejestr: "historiaCzynnosci", etykieta: "Historia czynności", zaznaczanie: false,
    kolumny: [
      { id: "czas", naglowek: czynnosciNaglowekSortowania("czas", "Czas"), etykieta: "Czas", glowna: true },
      { id: "akcja", naglowek: "Czynność", etykieta: "Czynność", szeroka: true },
      { id: "wynik", naglowek: czynnosciNaglowekSortowania("wynik", "Wynik"), etykieta: "Wynik" },
      { id: "rodzaj", naglowek: czynnosciNaglowekSortowania("rodzaj", "Rodzaj"), etykieta: "Rodzaj", priorytet: 3 },
      { id: "osoba", naglowek: czynnosciNaglowekSortowania("osoba", "Osoba"), etykieta: "Osoba", priorytet: 2 },
      { id: "cofniecie", naglowek: "Cofnięcie", etykieta: "Cofnięcie", priorytet: 4 },
    ],
    wiersze, pusty: "W historii nie ma jeszcze żadnych czynności.",
  });
}

function czynnosciStrony(d) {
  const f = CZYNNOSCI_STAN.filtr;
  const strona = d.strona;
  return h("nav", { klasa: "activity-log-strony", klucz: "czynnosci|strony", "aria-label": "Strony historii czynności" },
    h("button", {
      type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", klucz: "strony|poprzednia", disabled: strona <= 1 ? true : null, opis: OPISY.historiaCzynnosci.nastepna,
      onclick: () => czynnosciZmien({ strona: String(strona - 1), panel: "" }),
    }, "Nowsze"),
    h("span", { klasa: "activity-log-numer", "aria-live": "polite" }, "Strona " + strona + " z " + d.stron + " · " + ilosc(d.razem, "czynność", "czynności", "czynności")),
    h("button", {
      type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", klucz: "strony|nastepna", disabled: strona >= d.stron ? true : null, opis: OPISY.historiaCzynnosci.poprzednia,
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
  const f = stan.filtr;
  const d = stan.dane;
  if (!d) {
    return [czynnosciFiltry(null), stan.blad
      ? bladPobierania(stan.blad, stan.kodBledu === "sesja-wygasla" ? null : () => czynnosciPobierz(true), "czynnosci|blad")
      : ladowanie("Pobieram historię czynności…", "czynnosci|ladowanie")];
  }
  const wpisy = tablica(d.wpisy).filter((w) => w && typeof w === "object");
  return [
    czynnosciFiltry(d),
    ...czynnosciUwagi(d),
    stan.blad ? komunikat("uwaga", stan.blad + " Pokazuję dane sprzed chwili.", null) : null,
    blok({ klucz: "activity-log", kicker: "Dziennik", tytul: "Czynności", podtytul: "Naprawy, pliki z edytora, kosz, Danaco Config, drukarka, polecenia podpisane między serwerami, logowania i wydania — od najnowszej." },
      !wpisy.length && czynnosciFiltrAktywny(f)
        ? h("p", { klasa: "komunikat-pusty", klucz: "czynnosci|pusty" }, ikona("info"), "Brak czynności pasujących do filtrów. ",
          h("button", { type: "button", klasa: "link-strzalka", opis: OPISY.historiaCzynnosci.wyczysc, onclick: czynnosciWyczysc }, "Wyczyść filtry"))
        : czynnosciTabela(wpisy),
      wpisy.length || d.razem > 0 ? czynnosciStrony(d) : null,
      stan.trwa ? h("p", { klasa: "ladowanie", rola: "status", klucz: "czynnosci|odswiezanie" }, h("span", { klasa: "ladowanie-kolko" }), "Odświeżam…") : null),
  ];
}

/* ---------- Widok ---------- */
export function widokHistoriiCzynnosci(t) {
  const stan = CZYNNOSCI_STAN;
  const naglowek = {
    tytul: "Historia czynności", kicker: nadtytulTrasy("activity-log"), h1: "Historia czynności",
    lead: "Co zrobiono na obu serwerach i przez kogo: naprawy, pliki, kosz, Danaco Config, drukarka, polecenia między serwerami, logowania i wydania.",
    refresh: () => czynnosciPobierz(true), freshness: { at: stan.pobrano || null, source: "auto", connected: czynnosciPolaczony() },
  };
  if (!czynnosciPolaczony()) return Object.assign(naglowek, { tresc: [komunikat("info", "Historia czynności jest dostępna, gdy strona ma połączenie z usługą diagnostyki.")] });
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
