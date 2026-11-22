// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { CZAS, app } from "../../common/stale.js";
import { bajty, dataGodzina } from "../../common/formatting.js";
import { h, ikona } from "../../common/dom-tree.js";
import { topicLabelOfRoute } from "../../common/route-registry.js";
import { adresEdycji, adresPlikow, zmienParametryAdresu } from "../../common/routes.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { LABELS } from "../../common/labels.js";
import { createResource } from "../../common/resource-model.js";
import { komunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { resourceView } from "../resource-state/resource-state.js";
import { section } from "../section/section.js";
import { dataTable } from "../data-table/data-table.js";
import { factList } from "../fact-list/fact-list.js";
import { confirmAction, undoableAction } from "../confirm/confirm.js";
import { moznaZmieniacSerwery } from "../server-addition/server-addition.js";
import { pobierzPlik, zapytaniePlikow } from "../explorer/explorer.js";
import {
  TRYBY_SZUKANIA, czyUlubiony, katalogPlikuWspolnego, komunikatWynikow, nazwaPlikuWspolnego, opisZawartosci, sprawdzPlikDoWyslania, stanKataloguWspolnego, stanZAdresu, trybPoprawny, zbiorUlubionych,
} from "./shared-files-model.js";

/* ---------- Repozytorium plików: wspólny magazyn plików Danaco (katalogi z ustawień usługi) na wspólnych klockach widoków ----------
   Szkielet strony (akcja główna „Szukaj”, „Więcej ▾” z wysyłaniem do katalogu), katalogi, wyniki szukania i ulubione na `data-table` (wiersz rozwijany pokazuje fragmenty pasujące do zapytania),
   przegląd jako `Resource`, wysyłanie w oknie potwierdzenia, ulubione jednym kliknięciem z „Cofnij”. Przeglądanie robi eksplorator plików (linki). Szukanie: `?q=` (tekst) i `?panel=` (katalog). */
const PW = {
  przeglad: null, trwa: false, blad: null, pobrano: false, czas: null, komunikat: null, wysylanie: null, ulubione: null, cel: null,
  szukaj: { tekst: "", tryb: "oba", katalog: "", wykonane: null, trwa: false, wynik: null, blad: null },
};

const INTRO = { h1: "Repozytorium plików", lead: "Wspólny magazyn plików Danaco: katalogi z ustawień, szukanie po nazwie i treści, wysyłanie, pobieranie i ulubione." };

function trasaTrwa() {
  return !!(app.trasa && app.trasa.widok === "shared-files");
}

async function pobierzPrzeglad() {
  if (PW.trwa) return;
  PW.trwa = true;
  const odp = await zapytaniePlikow("/api/shared-files/overview", {}, CZAS.limitStan * 8);
  PW.trwa = false;
  PW.pobrano = true;
  PW.czas = Date.now();
  PW.przeglad = odp.ok ? odp.dane : PW.przeglad;
  PW.blad = odp.ok ? null : odp.blad || "Nie udało się odczytać repozytorium plików.";
  if (trasaTrwa()) odswiezWidok();
}

function odswiezPrzeglad() {
  PW.pobrano = false;
  PW.przeglad = null;
  pobierzPrzeglad();
  odswiezWidok();
}

async function wykonajSzukanie(tekst, katalog, tryb) {
  const s = PW.szukaj;
  s.trwa = true;
  s.blad = null;
  s.wykonane = tekst + "|" + katalog + "|" + tryb;
  odswiezWidok();
  const odp = await zapytaniePlikow("/api/shared-files/search", { zapytanie: tekst, katalog: katalog || null, tryb }, CZAS.limitStan * 12);
  s.trwa = false;
  s.wynik = odp.ok ? odp.dane : null;
  s.blad = odp.ok ? null : odp.blad || "Nie udało się przeszukać repozytorium.";
  if (trasaTrwa()) odswiezWidok();
}

function szukajWMagazynie() {
  const s = PW.szukaj;
  const tekst = (s.tekst || "").trim();
  if (!tekst) { s.blad = "Wpisz, czego szukać."; s.wynik = null; odswiezWidok(); return; }
  zmienParametryAdresu({ q: tekst.slice(0, 100), panel: s.katalog || null });
  wykonajSzukanie(tekst.slice(0, 100), s.katalog, trybPoprawny(s.tryb));
}

function wyczyscSzukanie() {
  Object.assign(PW.szukaj, { tekst: "", katalog: "", wykonane: null, wynik: null, blad: null });
  zmienParametryAdresu({ q: null, panel: null });
  odswiezWidok();
}

/* Ulubione: wywołanie usługi i odświeżenie przeglądu; błąd rzuca wyjątek (wywołujący pokazuje go na stronie). */
async function zmienUlubiony(serwer, sciezka, ulubiony) {
  PW.ulubione = serwer + "|" + sciezka;
  odswiezWidok();
  const odp = await zapytaniePlikow("/api/shared-files/favorite", { serwer, sciezka, ulubiony });
  PW.ulubione = null;
  if (!odp.ok) { odswiezWidok(); throw new Error(odp.blad || "Nie udało się zmienić ulubionych."); }
  const przeglad = await zapytaniePlikow("/api/shared-files/overview", {}, CZAS.limitStan * 8);
  if (przeglad.ok) { PW.przeglad = przeglad.dane; PW.czas = Date.now(); }
  if (trasaTrwa()) odswiezWidok();
}

async function przelaczUlubiony(serwer, sciezka, ulubiony) {
  const nazwa = nazwaPlikuWspolnego(sciezka);
  try {
    await undoableAction({
      message: (ulubiony ? "Dodano do ulubionych: " : "Usunięto z ulubionych: ") + nazwa, undoneMessage: ulubiony ? "Usunięto z ulubionych: " + nazwa : "Dodano do ulubionych: " + nazwa,
      run: () => zmienUlubiony(serwer, sciezka, ulubiony), undo: () => zmienUlubiony(serwer, sciezka, !ulubiony),
    });
    PW.komunikat = { ok: true, tekst: ulubiony ? "Dodano do ulubionych: " + nazwa + "." : "Usunięto z ulubionych: " + nazwa + "." };
  } catch (blad) {
    PW.komunikat = { ok: false, tekst: blad && blad.message ? blad.message : "Nie udało się zmienić ulubionych." };
  }
  odswiezWidok();
}

function wyslijDoMagazynu(serwer, katalog, idKatalogu, plik) {
  return new Promise((gotowe) => {
    const x = new XMLHttpRequest();
    const parametry = new URLSearchParams({ serwer, katalog, nazwa: plik.name, nadpisz: "0", wspolne: idKatalogu });
    x.open("POST", app.adres + "/api/pliki/wyslij?" + parametry.toString());
    if (app.sesja) x.setRequestHeader("Authorization", "Bearer " + app.sesja);
    x.setRequestHeader("Content-Type", "application/octet-stream");
    x.upload.onprogress = (e) => {
      if (!e.lengthComputable || !PW.wysylanie) return;
      PW.wysylanie.procent = Math.round((e.loaded / e.total) * 100);
      odswiezWidok();
    };
    x.onload = () => {
      let dane = null;
      try { dane = JSON.parse(x.responseText); } catch (_) { dane = null; }
      gotowe({ siec: true, status: x.status, dane });
    };
    x.onerror = () => gotowe({ siec: false, dane: null });
    x.send(plik);
  });
}

/* Wysyłanie: sprawdzenie pliku, window potwierdzenia z katalogiem i rozmiarem, dopiero potem wysłanie z postępem na stronie. */
async function wyslijPlik(k, plik) {
  if (PW.wysylanie) return;
  const limit = PW.przeglad ? PW.przeglad.limit_wysylania_b : null;
  const sprawdzenie = sprawdzPlikDoWyslania(plik, limit);
  if (!sprawdzenie.ok) {
    PW.komunikat = { ok: false, tekst: sprawdzenie.tekst + (limit ? " Limit: " + bajty(limit) + "." : "") };
    odswiezWidok();
    return;
  }
  const ok = await confirmAction({
    verb: "Wyślij", title: "Wysłać plik " + plik.name + "?", target: k.nazwa + " · " + k.serwer,
    facts: [["Serwer", k.serwer], ["Katalog", k.sciezka, "mono"], ["Rozmiar", bajty(plik.size)], ["Limit pliku", limit ? bajty(limit) : null]],
    risk: { level: "niskie", reason: "Plik trafia do katalogu repozytorium; istniejących plików wysyłanie nie nadpisuje." }, reversible: { value: "yes", note: "Wysłany plik usuniesz w eksploratorze (do kosza)." },
  });
  if (!ok) return;
  PW.komunikat = null;
  PW.wysylanie = { katalog: k.id, nazwa: plik.name, procent: 0 };
  odswiezWidok();
  const odp = await wyslijDoMagazynu(k.serwer, k.sciezka, k.id, plik);
  PW.wysylanie = null;
  if (odp.siec && odp.dane && odp.dane.ok === true) {
    PW.komunikat = { ok: true, tekst: "Wysłano plik " + plik.name + " do katalogu " + k.nazwa + "." };
    odswiezPrzeglad();
    return;
  }
  const kod = odp.dane && odp.dane.kod;
  PW.komunikat = {
    ok: false,
    tekst: kod === "istnieje" ? "W katalogu " + k.nazwa + " jest już plik o nazwie " + plik.name + ". Zmień nazwę pliku albo usuń istniejący w eksploratorze (nadpisywanie jest tu wyłączone)."
      : (odp.dane && odp.dane.komunikat) || "Nie udało się wysłać pliku.",
  };
  odswiezWidok();
}

/* ---------- Widok ---------- */
const SHARED_STATE_LABELS = { ok: "Dostępny", brak: "Brak katalogu", blad: "Błąd odczytu" };
const SHARED_STATE_LEVELS = { ok: "ok", brak: "uwaga", blad: "krytyczne" };

function zasobPrzegladu() {
  const resource = createResource({ source: "manual" });
  resource.reload = () => odswiezPrzeglad();
  if (PW.przeglad) { resource.data = PW.przeglad; resource.state = "ready"; resource.fetchedAt = PW.czas; }
  else if (PW.blad) { resource.state = "error"; resource.error = { message: PW.blad, code: null }; }
  else resource.state = "loading";
  return resource;
}

function wejscieWysylania() {
  return h("input", {
    type: "file", hidden: true, klucz: "shared-files-wejscie", "data-shared": "upload-input", "aria-label": "Wybierz plik do wysłania do repozytorium plików",
    onchange: (e) => { const plik = (e.target.files || [])[0]; const cel = PW.cel; e.target.value = ""; PW.cel = null; if (plik && cel) wyslijPlik(cel, plik); },
  });
}

function wybierzPlikDoWyslania(k) {
  PW.cel = k;
  const pole = document.querySelector('[data-shared="upload-input"]');
  if (pole) pole.click();
}

function katalogiTabela(przeglad) {
  const rows = przeglad.katalogi.map((k) => Object.assign({ id: k.id }, k, { stan: stanKataloguWspolnego(k), zawartosc: opisZawartosci(k) }));
  return dataTable({
    key: "shared-katalogi", label: "Katalogi repozytorium plików", rows, defaultSort: "nazwa", rowLabel: (row) => row.nazwa, emptyText: "Brak katalogów.",
    rowState: (row) => (PW.wysylanie && PW.wysylanie.katalog === row.id ? "busy" : null),
    columns: [
      { id: "nazwa", label: "Katalog", priority: 1, sortable: true, main: true, value: (row) => row.nazwa },
      { id: "stan", label: "Stan", priority: 1, sortable: true, value: (row) => row.stan.rodzaj, render: (row) => plakietka(SHARED_STATE_LEVELS[row.stan.rodzaj] || "neutralna", SHARED_STATE_LABELS[row.stan.rodzaj] || "Bez oceny", row.stan.rodzaj === "ok" ? null : row.stan.tekst) },
      { id: "sciezka", label: "Ścieżka", priority: 2, sortable: true, technical: true, title: (row) => row.serwer + " · " + row.sciezka, value: (row) => row.serwer + row.sciezka, render: (row) => h("span", { klasa: "shared-files-sciezka" }, row.serwer + " · ", h("code", null, row.sciezka)) },
      { id: "pliki", label: "Pliki", priority: 3, sortable: true, numeric: true, value: (row) => (row.zawartosc ? row.zawartosc.pliki : null), render: (row) => (row.zawartosc ? String(row.zawartosc.pliki) : "—") },
      { id: "katalogi", label: "Katalogi", priority: 3, numeric: true, value: (row) => (row.zawartosc ? row.zawartosc.katalogi : null), render: (row) => (row.zawartosc ? String(row.zawartosc.katalogi) : "—") },
      { id: "rozmiar", label: "Rozmiar plików", priority: 4, sortable: true, numeric: true, value: (row) => (row.zawartosc ? row.rozmiar : null), render: (row) => (row.zawartosc ? bajty(row.rozmiar) : "—") },
      { id: "zmieniono", label: "Ostatnia zmiana", priority: 4, sortable: true, value: (row) => row.zmieniono || null, render: (row) => (row.zmieniono ? dataGodzina(row.zmieniono) : "—") },
    ],
    actions: (row) => ({
      main: row.stan.rodzaj === "ok" ? { label: "Przeglądaj", icon: "strzalka", href: adresPlikow(row.serwer, row.sciezka), attrs: { "data-shared": "browse" } } : null,
      more: row.stan.rodzaj === "ok" ? [{ id: "upload", label: "Wyślij plik…", onclick: () => wybierzPlikDoWyslania(row) }] : [],
    }),
  });
}

function fragmentyFakty(w) {
  const fragmenty = Array.isArray(w.fragmenty) ? w.fragmenty : [];
  if (!fragmenty.length) return h("p", { klasa: "przyciszone" }, "Dopasowanie po nazwie — bez fragmentów treści.");
  return factList({ key: "fragmenty-" + w.serwer + w.sciezka, label: "Fragmenty pasujące do zapytania", items: fragmenty.map((f, i) => ({ id: "f" + i, label: "wiersz " + f.wiersz, value: f.tekst, mono: true })) });
}

function odnosnikWyniku(w) {
  const katalog = w.typ === "katalog" ? w.sciezka : katalogPlikuWspolnego(w.sciezka);
  return w.typ === "katalog" ? adresPlikow(w.serwer, w.sciezka) : adresPlikow(w.serwer, katalog, { plik: w.nazwa });
}

function pozycjeMenuPliku(w, ulubione, nazwaId) {
  const items = [];
  if (w.typ === "plik") items.push({ id: "download", label: "Pobierz", onclick: () => pobierzPlik(w.serwer, w.sciezka) });
  items.push({ id: nazwaId, label: ulubione ? "Usuń z ulubionych" : "Do ulubionych", onclick: () => przelaczUlubiony(w.serwer, w.sciezka, !ulubione) });
  return items;
}

function wynikiTabela(wynik, ulubione) {
  const rows = wynik.wyniki.map((w) => Object.assign({ id: w.serwer + ":" + w.sciezka }, w));
  return dataTable({
    key: "shared-wyniki", label: "Wyniki szukania", rows, rowLabel: (row) => row.sciezka, emptyText: "Brak wyników.",
    columns: [
      { id: "nazwa", label: "Nazwa", priority: 1, sortable: true, main: true, value: (row) => row.nazwa, render: (row) => h("a", { href: odnosnikWyniku(row), klasa: "shared-files-wynik-nazwa", "data-shared": "result-name" }, row.typ === "katalog" ? row.nazwa + "/" : row.nazwa) },
      { id: "sciezka", label: "Ścieżka", priority: 2, sortable: true, technical: true, title: (row) => row.serwer + " · " + row.sciezka, value: (row) => row.serwer + row.sciezka, render: (row) => h("span", { klasa: "shared-files-sciezka" }, row.serwer + " · ", h("code", null, row.sciezka)) },
      { id: "dopasowanie", label: "Dopasowanie", priority: 2, value: (row) => row.dopasowanie.join(","), render: (row) => row.dopasowanie.map((d) => (d === "nazwa" ? "nazwa" : "treść")).join(" i ") },
      { id: "rozmiar", label: "Rozmiar", priority: 3, sortable: true, numeric: true, value: (row) => (row.typ === "plik" ? row.rozmiar : null), render: (row) => (row.typ === "katalog" ? "katalog" : bajty(row.rozmiar)) },
      { id: "zmieniono", label: "Zmieniono", priority: 4, sortable: true, value: (row) => row.zmieniono || null, render: (row) => dataGodzina(row.zmieniono) || "—" },
    ],
    actions: (row) => ({
      main: row.typ === "plik" ? { label: "Edytuj", icon: "strzalka", href: adresEdycji(row.serwer, row.sciezka) } : { label: "Otwórz", icon: "strzalka", href: adresPlikow(row.serwer, row.sciezka) },
      more: pozycjeMenuPliku(row, czyUlubiony(ulubione, row.serwer, row.sciezka), "favorite"),
    }),
    expand: { what: "fragmenty", height: 80, load: (row) => Promise.resolve(row), render: (row) => fragmentyFakty(row) },
  });
}

function szukanie(przeglad) {
  const s = PW.szukaj;
  const katalogi = przeglad.katalogi;
  const ulubione = zbiorUlubionych(przeglad.ulubione);
  const opis = komunikatWynikow(s.wynik);
  return section({ key: "shared-szukanie", title: "Szukaj w repozytorium", subtitle: "Po nazwie pliku i po treści plików tekstowych (do 1 MiB każdy)." },
    h("form", { klasa: "shared-files-formularz", novalidate: true, "data-shared": "search-form", onsubmit: (e) => { e.preventDefault(); szukajWMagazynie(); } },
      h("div", { klasa: "field" }, h("label", { for: "shared-files-search-tekst" }, "Szukany tekst"),
        h("input", { type: "search", id: "shared-files-search-tekst", name: "q", maxlength: "100", autocomplete: "off", wartosc: s.tekst, oninput: (e) => { s.tekst = e.target.value; } })),
      h("div", { klasa: "field" }, h("label", { for: "shared-files-search-tryb" }, "Gdzie szukać"),
        h("select", { id: "shared-files-search-tryb", name: "tryb", onchange: (e) => { s.tryb = e.target.value; } },
          TRYBY_SZUKANIA.map(([wartosc, etykieta]) => h("option", { value: wartosc, selected: s.tryb === wartosc ? true : null }, etykieta)))),
      katalogi.length > 1 ? h("div", { klasa: "field" }, h("label", { for: "shared-files-search-katalog" }, "Katalog"),
        h("select", { id: "shared-files-search-katalog", name: "panel", onchange: (e) => { s.katalog = e.target.value; } },
          h("option", { value: "", selected: s.katalog === "" ? true : null }, "Wszystkie katalogi"),
          katalogi.map((k) => h("option", { value: k.id, selected: s.katalog === k.id ? true : null }, k.nazwa)))) : null,
      h("p", { klasa: "button-rzad shared-files-formularz-akcje" },
        h("button", { type: "submit", klasa: "button", id: "shared-files-search-przycisk", "data-akcja": "shared-search", disabled: s.trwa ? true : null }, ikona("lupa"), s.trwa ? "Szukam…" : LABELS.search),
        s.wynik || s.blad || s.wykonane ? h("button", { type: "button", klasa: "button button-obrys", "data-akcja": "shared-search-clear", onclick: wyczyscSzukanie }, "Wyczyść wyniki") : null)),
    s.blad ? h("p", { klasa: "field-blad", rola: "alert", klucz: "shared-files-search-blad" }, ikona("krytyczne"), h("span", null, s.blad)) : null,
    s.trwa ? h("p", { klasa: "loading", rola: "status", klucz: "shared-files-search-trwa" }, h("span", { klasa: "loading-kolko" }), "Przeszukuję katalogi…") : null,
    opis ? h("p", { klasa: "shared-files-opis-wynikow", rola: "status", klucz: "shared-files-search-opis" }, opis) : null,
    s.wynik && s.wynik.wyniki.length ? h("div", { klasa: "shared-files-wyniki", klucz: "shared-wyniki", "data-shared": "results" }, wynikiTabela(s.wynik, ulubione)) : null);
}

function ulubioneTabela(przeglad) {
  const lista = przeglad.ulubione || [];
  const rows = lista.map((u) => Object.assign({ id: u.serwer + ":" + u.sciezka }, u));
  return section({ key: "shared-ulubione", title: "Ulubione", subtitle: "Pliki i katalogi oznaczone gwiazdką; lista jest wspólna dla wszystkich urządzeń." },
    lista.length === 0 ? h("p", { klasa: "przyciszone", klucz: "shared-files-ulubione-pusto", "data-shared": "favorites-empty" }, "Nie masz jeszcze ulubionych. Znajdź plik wyszukiwarką i dodaj go do ulubionych.")
      : h("div", { klucz: "shared-ulubione-tabela", "data-shared": "favorites" }, dataTable({
        key: "shared-ulubione", label: "Ulubione pliki", rows, rowLabel: (row) => row.nazwa, emptyText: "Brak ulubionych.",
        rowState: (row) => (PW.ulubione === row.serwer + "|" + row.sciezka ? "busy" : null),
        columns: [
          { id: "nazwa", label: "Nazwa", priority: 1, sortable: true, main: true, value: (row) => row.nazwa, render: (row) => (row.istnieje === false ? h("span", { klasa: "shared-files-wynik-nazwa shared-files-brak" }, row.nazwa)
            : h("a", { klasa: "shared-files-wynik-nazwa", href: row.typ === "katalog" ? adresPlikow(row.serwer, row.sciezka) : adresPlikow(row.serwer, katalogPlikuWspolnego(row.sciezka), { plik: row.nazwa }) }, row.typ === "katalog" ? row.nazwa + "/" : row.nazwa)) },
          { id: "sciezka", label: "Ścieżka", priority: 2, sortable: true, technical: true, title: (row) => row.serwer + " · " + row.sciezka, value: (row) => row.serwer + row.sciezka, render: (row) => h("span", { klasa: "shared-files-sciezka" }, row.serwer + " · ", h("code", null, row.sciezka)) },
          { id: "stan", label: "Stan", priority: 2, render: (row) => (row.istnieje === false ? "nie ma już na serwerze" : (row.istnieje === null ? "stan nieznany (serwer nie odpowiada)" : (row.typ === "katalog" ? "katalog" : bajty(row.rozmiar)))) },
          { id: "zmieniono", label: "Zmieniono", priority: 4, sortable: true, value: (row) => row.zmieniono || null, render: (row) => dataGodzina(row.zmieniono) || "—" },
        ],
        actions: (row) => ({ main: { label: "Usuń z ulubionych", icon: "zamknij", onclick: () => przelaczUlubiony(row.serwer, row.sciezka, false), attrs: { "data-shared": "unfavorite" } },
          more: row.istnieje !== false && row.typ === "plik" ? [{ id: "download", label: "Pobierz", onclick: () => pobierzPlik(row.serwer, row.sciezka) }] : [] }),
      })));
}

function sharedFilesShellActions(przeglad) {
  const wysylanie = przeglad ? przeglad.katalogi.filter((k) => stanKataloguWspolnego(k).rodzaj === "ok").map((k) => ({ id: "upload-" + k.id, label: "Wyślij do: " + k.nazwa, onclick: () => wybierzPlikDoWyslania(k) })) : [];
  return {
    main: przeglad && przeglad.katalogi.length ? { id: "shared-focus-search", label: LABELS.search, ikona: "lupa", onclick: () => { const pole = document.getElementById("shared-files-search-tekst"); if (pole) { pole.scrollIntoView({ block: "center" }); pole.focus(); } } } : null,
    more: wysylanie,
  };
}

export function sharedFilesView(t) {
  const baza = Object.assign({ tytul: INTRO.h1, kicker: topicLabelOfRoute("shared-files") }, INTRO, { refresh: () => odswiezPrzeglad() });
  if (!moznaZmieniacSerwery()) return Object.assign(baza, { tresc: [komunikat("info", "Repozytorium plików jest dostępne, gdy strona ma połączenie z usługą diagnostyki.")], refresh: false, freshness: false });
  if (!PW.pobrano && !PW.trwa) pobierzPrzeglad();
  Object.assign(baza, { freshness: { at: PW.czas, source: "manual", connected: true } });
  const resource = zasobPrzegladu();
  if (resource.state !== "ready") {
    return Object.assign(baza, { tresc: [h("div", { klasa: "shared-files", klucz: "shared-files-stan", "data-shared": "state" }, resourceView(resource, { key: "shared", what: "repozytorium plików", height: 240, onRetry: () => odswiezPrzeglad(), render: () => null }))] });
  }
  const przeglad = PW.przeglad;
  // Zapytanie z adresu (`?q=` i `?panel=`) jest wykonywane raz po wejściu na stronę albo po zmianie adresu.
  const zAdresu = stanZAdresu(t.parametry, przeglad.katalogi);
  if (zAdresu.tekst && !PW.szukaj.trwa && PW.szukaj.wykonane !== zAdresu.tekst + "|" + zAdresu.katalog + "|" + trybPoprawny(PW.szukaj.tryb)) {
    Object.assign(PW.szukaj, { tekst: zAdresu.tekst, katalog: zAdresu.katalog });
    queueMicrotask(() => wykonajSzukanie(zAdresu.tekst, zAdresu.katalog, trybPoprawny(PW.szukaj.tryb)));
    PW.szukaj.wykonane = zAdresu.tekst + "|" + zAdresu.katalog + "|" + trybPoprawny(PW.szukaj.tryb);
  }
  const komunikatStrony = PW.komunikat ? h("p", { klasa: PW.komunikat.ok ? "window-sukces" : "field-blad", rola: PW.komunikat.ok ? "status" : "alert", klucz: "shared-files-komunikat", "data-shared": "message" },
    ikona(PW.komunikat.ok ? "ok" : "krytyczne"), h("span", null, PW.komunikat.tekst)) : null;
  const wysyla = PW.wysylanie ? h("div", { klasa: "explorer-wysylanie", rola: "status", klucz: "shared-wysylanie", "data-shared": "upload-progress" },
    h("span", null, "Wysyłanie " + PW.wysylanie.nazwa + " · " + PW.wysylanie.procent + "%"), h("progress", { max: "100", value: String(PW.wysylanie.procent), "aria-label": "Postęp wysyłania pliku " + PW.wysylanie.nazwa })) : null;
  return Object.assign(baza, {
    actions: sharedFilesShellActions(przeglad),
    tresc: [h("div", { klasa: "shared-files", klucz: "shared-files", "data-shared": "page" },
      komunikatStrony, wysyla, wejscieWysylania(),
      section({ key: "shared-katalogi", title: "Katalogi", subtitle: "Limit wysyłanego pliku: " + bajty(przeglad.limit_wysylania_b) + ". Wysyłanie nie nadpisuje istniejących plików." },
        przeglad.katalogi.length ? katalogiTabela(przeglad) : h("p", { klasa: "przyciszone" }, "W ustawieniach nie ma żadnego katalogu repozytorium plików (pole pliki_wspolne.katalogi).")),
      przeglad.katalogi.length ? szukanie(przeglad) : null,
      ulubioneTabela(przeglad))],
  });
}
