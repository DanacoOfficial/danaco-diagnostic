// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import {
  dataGodzina,
  fCzasSek,
  fDataKrotka,
  fDzien,
  godzina,
  ilosc,
  liczba,
  pierwszaWielka,
  pobierz,
  procent,
  tablica,
  tekstLub,
  wiek,
  zKropka,
  zakres,
} from "../../common/formatting.js";
import { h, ikona, s } from "../../common/dom-tree.js";
import { topicLabelOfRoute } from "../../common/route-registry.js";
import { dymek, pokazDymek, ukryjDymek } from "../tooltip/tooltip.js";
import { OPISY } from "../../common/descriptions.js";
import { rozbierzAdres, segment } from "../../common/routes.js";
import { zapiszMiejscePozniej } from "../../common/browser-history.js";
import { brakDanych, plakietka } from "../badge/badge.js";
import { miernik } from "../gauge/gauge.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { powodBlokadyNapraw } from "../button/button.js";
import { ladnyMaks } from "../chart/chart.js";
import { skroconyTekst } from "../repair-history/repair-history.js";
import { kontekstZarzadzania } from "../../common/management.js";
import { witrynyLinkiKrokWizyty, witrynyLinkiWizyty } from "../sites/sites.js";
import { odswiezWidok, rysujWidok } from "../../common/view-rendering.js";
import { KOMUNIKATY_BLEDOW, otworzOknoAkcji } from "../repair-window/repair-window.js";
import { wylogujLokalnie } from "../login/login.js";
import { zadanieJson } from "../../common/communication.js";
import { resourceFreshness } from "../../common/resource-model.js";
import { section } from "../section/section.js";
import { resourceView } from "../resource-state/resource-state.js";
import { factList } from "../fact-list/fact-list.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { detailLayout, detailPanel, openDetailPanel } from "../detail-panel/detail-panel.js";
import { adresOdwiedzin, GRUPY_ODWIEDZIN, KTO_ODWIEDZIN, OKRESY_ODWIEDZIN, POLA_FILTRU, przyciskCsv, zapiszPlikCsv } from "./visits-addresses.js";
import { keyedResource, metricsFacts } from "./visits-resources.js";

/* ---------- Odwiedziny (przegląd, wizyty, Google): statystyki witryn i usług firmy; widok w pakiecie na żądanie „narzedzia” ----------
   Karty Przegląd, Wizyty i Google to karty szkieletu strony (`page-tabs`). Metryki u góry to `fact-list`, zestawienia to `data-table` (sortowanie po nagłówku, „Pokaż kolejne”),
   hosty mają filtry (`filter-list`) i wiersz rozwijany, a szczegóły wizyty otwierają się w `detail-panel` (`?panel=`) albo na stronie wizyty. Filtry zakresu (okres, grupa, witryna, kto, szukanie
   wizyt) idą do usługi, więc zostają w adresie jak dotąd i nie są filtrem listy. Odczyty to zasoby z odświeżaniem (`visits-resources.js`); stare dane zostają na ekranie, dopóki nie przyjdą nowe. */
const NAZWY_GRUP_HOSTOW = { witryny: "witryna", aliasy: "alias", uslugi: "usługa", testowe: "testowy", techniczne: "techniczny", zaparkowane: "zaparkowany" };

const KATEGORIE_HOSTOW = [["witryny", "Witryny"], ["testowe", "Testowe"], ["techniczne", "Techniczne"], ["zaparkowane", "Zaparkowane"], ["bez-dziennika", "Bez dziennika"]];

const PODWIDOKI_ODWIEDZIN = [["przeglad", "Przegląd"], ["wizyty", "Wizyty"], ["google", "Google"]];

const WIERSZY_NA_STRONIE_WIZYT = 25;

const ODSWIEZANIE_ODWIEDZIN_MS = 60000;

const LIMIT_ODWIEDZIN_MS = 70000;

const POZYCJI_NA_START = 10;

const POZYCJI_DOKLADANYCH = 20;

/* Zestawienia w grupach przeglądu pokazują na start pięć pozycji. */
const POZYCJI_W_ZESTAWIENIU = 5;

const SEKCJE_PRZEGLADU = ["zrodla", "odwiedzajacy", "bledy", "roboty"];

let czasFiltruOdwiedzin = 0;

function otwarteOdwiedziny(klucz) {
  return !!(app.ui.odwOtwarte && app.ui.odwOtwarte[klucz]);
}

function ustawOtwarteOdwiedziny(klucz, wartosc) {
  if (!app.ui.odwOtwarte) app.ui.odwOtwarte = {};
  app.ui.odwOtwarte[klucz] = !!wartosc;
}

function pokazaneOdwiedziny(id, start) {
  return (app.ui.odwPokazane && app.ui.odwPokazane[id]) || start || POZYCJI_NA_START;
}

function dolozOdwiedziny(id, ile, start) {
  if (!app.ui.odwPokazane) app.ui.odwPokazane = {};
  app.ui.odwPokazane[id] = Math.min(ile, pokazaneOdwiedziny(id, start) + POZYCJI_DOKLADANYCH);
  odswiezWidok();
}

function zmienFiltrOdwiedzin(zmiana, zachowajStrone) {
  const t = app.trasa;
  if (!t || t.widok !== "odwiedziny") return;
  clearTimeout(czasFiltruOdwiedzin);
  const f = Object.assign({}, t.filtr, zmiana);
  if (!zachowajStrone && !("strona" in zmiana)) f.strona = "1";
  history.replaceState(history.state, "", adresOdwiedzin(t.podwidok, f));
  app.trasa = rozbierzAdres(location.hash);
  zapiszMiejscePozniej();
  rysujWidok({ nowaStrona: false });
}

function zmienFiltrOdwiedzinPozniej(zmiana) {
  const t = app.trasa;
  if (!t || t.widok !== "odwiedziny") return;
  Object.assign(t.filtr, zmiana);
  t.filtr.strona = "1";
  clearTimeout(czasFiltruOdwiedzin);
  czasFiltruOdwiedzin = setTimeout(() => zmienFiltrOdwiedzin({}), 450);
}

/* ----- Odczyty: jeden zasób na zestaw filtrów; poprzednie dane tego samego widoku zostają, dopóki nowe się wczytują ----- */
const ostatnieOdwiedziny = new Map();

function bladOdwiedzin(tekst, kod) {
  const blad = new Error(tekst);
  blad.code = kod || null;
  return blad;
}

function pobierzOdwiedziny(nazwa, zapytanie) {
  return zadanieJson(app.adres, "/api/odwiedziny/" + nazwa + (zapytanie ? "?" + zapytanie : ""), { limit: LIMIT_ODWIEDZIN_MS }).then((r) => {
    if (r.siec && r.dane && r.dane.ok === true) {
      ostatnieOdwiedziny.set(nazwa, r.dane);
      return r.dane;
    }
    if (r.siec && r.dane && r.dane.kod === "sesja-wygasla") {
      wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
      throw bladOdwiedzin("sesja wygasła", r.dane.kod);
    }
    if (r.siec && r.dane && typeof r.dane.komunikat === "string") throw bladOdwiedzin(r.dane.komunikat, r.dane.kod);
    throw bladOdwiedzin(r.przerwane ? "Usługa diagnostyki nie odpowiedziała na czas" : "Nie udało się pobrać statystyk odwiedzin", null);
  });
}

function zasobOdwiedzin(nazwa, parametry) {
  const zapytanie = new URLSearchParams(Object.entries(parametry).filter(([, w]) => w !== "" && w !== null && w !== undefined)).toString();
  return keyedResource("odw|" + nazwa + "?" + zapytanie, () => pobierzOdwiedziny(nazwa, zapytanie), { maxAgeMs: ODSWIEZANIE_ODWIEDZIN_MS });
}

function daneZasobu(z, nazwa) {
  return z.data || (nazwa === "wizyta" ? null : ostatnieOdwiedziny.get(nazwa)) || null;
}

/* Treść zasobu: dane (także poprzednie, gdy trwa nowe pobranie) albo stan zasobu (szkielet, błąd z „Spróbuj ponownie”). */
function trescZasobu(z, nazwa, co, budujTresc) {
  const dane = daneZasobu(z, nazwa);
  if (z.data || !dane) return resourceView(z, { key: "odw-" + nazwa, what: co, emptyWhat: co, height: 240, render: budujTresc });
  return h("div", { klucz: "odw|poprzednie|" + nazwa, "aria-busy": z.state === "loading" || z.state === "refreshing" ? "true" : null },
    z.state === "error" ? resourceView(z, { key: "odw-" + nazwa, what: co, height: 80, render: () => null }) : null, budujTresc(dane));
}

function witrynyOdwiedzin() {
  return zasobOdwiedzin("witryny", {});
}

/* Formatowanie */
function czasTrwaniaOdwiedzin(sekundy) {
  if (!Number.isFinite(sekundy)) return null;
  return wiek(Math.round(sekundy));
}

function procentOdwiedzin(czesc, calosc) {
  return calosc > 0 ? liczba((100 * czesc) / calosc, czesc / calosc < 0.1 ? 1 : 0) + "%" : "—";
}

function etykietaPunktu(p, krok) {
  if (krok === "godzina") return p.t.slice(11) + ":00";
  const t = Date.parse(p.t + "T12:00:00Z");
  return Number.isFinite(t) ? fDataKrotka.format(t) : p.t;
}

/* Sterowanie: widoki, okres, grupa, witryna i szukanie */
/* Widoki Przegląd, Wizyty i Google to karty szkieletu strony; adres każdej karty zachowuje bieżące filtry (okres, grupa, witryna); szukanie wizyt (`q`) dotyczy tylko karty Wizyty. */
function kartyOdwiedzin(t) {
  return {
    label: "Widoki odwiedzin", active: t.podwidok,
    items: PODWIDOKI_ODWIEDZIN.map(([id, tekst]) => ({ id, label: tekst, address: adresOdwiedzin(id, id === "wizyty" ? t.filtr : Object.assign({}, t.filtr, { q: "" })), opis: OPISY.odwiedziny.podwidoki[id] })),
  };
}

function grupaPrzyciskowOdwiedzin(o) {
  return h("div", { klasa: "odwiedziny-segment", rola: "group", "aria-label": o.etykieta, klucz: "odw|grupa|" + o.id }, o.opcje.map(([wartosc, tekst]) => h("button", {
    type: "button", klucz: "odw|" + o.id + "|" + wartosc, "aria-pressed": o.biezaca === wartosc ? "true" : "false", opis: o.opisy[wartosc], onclick: () => o.zmien(wartosc),
  }, tekst)));
}

function poleOdwiedzin(o) {
  return h("div", { klasa: "field visits-pole", klucz: "odw|pole|" + o.id },
    h("label", { for: "odw-" + o.id }, o.etykieta),
    h("input", {
      id: "odw-" + o.id, type: o.typ || "text", klucz: "odw|wejscie|" + o.id, wartosc: o.wartosc, autocomplete: "off", spellcheck: "false", opis: o.opis,
      oninput: o.typ === "date" ? null : (e) => zmienFiltrOdwiedzinPozniej({ [o.id]: e.target.value.trim() }),
      onchange: o.typ === "date" ? (e) => zmienFiltrOdwiedzin({ [o.id]: e.target.value }) : null,
    }));
}

function listaWyboruWitryny(t) {
  const zasob = witrynyOdwiedzin();
  const f = t.filtr;
  const grupy = { witryny: ["witryny"], uslugi: ["uslugi"], testowe: ["testowe"], techniczne: ["techniczne"], zaparkowane: ["zaparkowane"], wszystkie: ["witryny", "uslugi"] }[f.grupa] || ["witryny"];
  const wpisy = tablica(pobierz(daneZasobu(zasob, "witryny"), "witryny")).filter((w) => w && grupy.includes(w.grupa));
  const hosty = wpisy.map((w) => w.host);
  if (f.witryna && !hosty.includes(f.witryna)) hosty.push(f.witryna);
  const bezDziennika = new Set(wpisy.filter((w) => !w.ma_dane).map((w) => w.host));
  return h("div", { klasa: "field visits-pole", klucz: "odw|pole|witryna" },
    h("label", { for: "odw-witryna" }, "Witryna"),
    h("select", {
      id: "odw-witryna", klucz: "odw|wybor|witryna", opis: OPISY.odwiedziny.witryna, onchange: (e) => zmienFiltrOdwiedzin({ witryna: e.target.value }),
    }, h("option", { value: "", selected: f.witryna === "" ? true : null }, "Wszystkie w grupie"),
    hosty.map((host) => h("option", { value: host, selected: f.witryna === host ? true : null }, bezDziennika.has(host) ? host + " — brak dziennika" : host))));
}

function witrynaBezDziennika(t) {
  const host = t.filtr.witryna;
  if (!host) return false;
  const wpis = tablica(pobierz(daneZasobu(witrynyOdwiedzin(), "witryny"), "witryny")).find((w) => w && w.host === host);
  return !!wpis && wpis.ma_dane === false;
}

function listaWyboruWlasciwosci(t) {
  const f = t.filtr;
  const zasob = zasobOdwiedzin("google", parametryFiltru(Object.assign({}, f, { wlasciwosc: "" }), POLA_FILTRU.google));
  const wlasciwosci = tablica(pobierz(daneZasobu(zasob, "google"), "wlasciwosci")).filter((w) => w && w.dostep).map((w) => w.wlasciwosc);
  if (f.wlasciwosc && !wlasciwosci.includes(f.wlasciwosc)) wlasciwosci.push(f.wlasciwosc);
  return h("div", { klasa: "field visits-pole", klucz: "odw|pole|wlasciwosc" },
    h("label", { for: "odw-wlasciwosc" }, "Właściwość"),
    h("select", {
      id: "odw-wlasciwosc", klucz: "odw|wybor|wlasciwosc", opis: OPISY.odwiedziny.wlasciwosc, onchange: (e) => zmienFiltrOdwiedzin({ wlasciwosc: e.target.value }),
    }, h("option", { value: "", selected: f.wlasciwosc === "" ? true : null }, "Wszystkie"),
    wlasciwosci.map((nazwa) => h("option", { value: nazwa, selected: f.wlasciwosc === nazwa ? true : null }, nazwa))));
}

function sterowanieOdwiedzin(t) {
  const f = t.filtr;
  const okres = grupaPrzyciskowOdwiedzin({
    id: "okres", etykieta: "Okres", opcje: OKRESY_ODWIEDZIN, biezaca: f.okres, opisy: OPISY.odwiedziny.okres, zmien: (w) => zmienFiltrOdwiedzin({ okres: w, ...(w === "wlasny" && !f.od ? { od: fDzien.format(Date.now() - 6 * 86400000), do: fDzien.format(Date.now()) } : {}) }),
  });
  const dzis = fDzien.format(Date.now());
  const daty = f.okres === "wlasny"
    ? h("div", { klasa: "filters visits-filtry", klucz: "odw|daty" },
      poleOdwiedzin({ id: "od", etykieta: "Od", typ: "date", wartosc: f.od, opis: OPISY.odwiedziny.od }),
      poleOdwiedzin({ id: "do", etykieta: "Do", typ: "date", wartosc: f.do || dzis, opis: OPISY.odwiedziny.do }))
    : null;
  const grupa = t.podwidok === "google" ? null : grupaPrzyciskowOdwiedzin({
    id: "grupa", etykieta: "Grupa witryn", opcje: GRUPY_ODWIEDZIN, biezaca: f.grupa, opisy: OPISY.odwiedziny.grupa, zmien: (w) => zmienFiltrOdwiedzin({ grupa: w, witryna: "" }),
  });
  const wizyty = t.podwidok === "wizyty";
  const kto = wizyty ? grupaPrzyciskowOdwiedzin({
    id: "kto", etykieta: "Kto", opcje: KTO_ODWIEDZIN, biezaca: f.kto, opisy: OPISY.odwiedziny.kto, zmien: (w) => zmienFiltrOdwiedzin({ kto: w }),
  }) : null;
  const szukaj = wizyty ? h("div", { klasa: "field-szukaj-opakowanie", klucz: "odw|szukaj-opak" }, ikona("lupa"), h("input", {
    type: "search", klasa: "field-szukaj", klucz: "odw|szukaj", placeholder: "Szukaj: adres, miasto, kraj, firma, źródło", "aria-label": "Szukaj wizyt", opis: OPISY.odwiedziny.szukaj,
    wartosc: f.q, autocomplete: "off", oninput: (e) => zmienFiltrOdwiedzinPozniej({ q: e.target.value.trim() }),
  })) : null;
  const dodatkowe = wizyty ? h("details", { klasa: "visits-filtry-dodatkowe", klucz: "odw|dodatkowe", open: f.kraj || f.miasto || f.ip || f.zrodlo || f.sciezka ? true : null },
    h("summary", { opis: OPISY.odwiedziny.wiecejFiltrow }, "Więcej filtrów"),
    h("div", { klasa: "filters visits-filtry" },
      poleOdwiedzin({ id: "kraj", etykieta: "Kraj", wartosc: f.kraj, opis: OPISY.odwiedziny.kraj }),
      poleOdwiedzin({ id: "miasto", etykieta: "Miasto", wartosc: f.miasto, opis: OPISY.odwiedziny.miasto }),
      poleOdwiedzin({ id: "ip", etykieta: "Adres IP", wartosc: f.ip, opis: OPISY.odwiedziny.ip }),
      poleOdwiedzin({ id: "zrodlo", etykieta: "Źródło", wartosc: f.zrodlo, opis: OPISY.odwiedziny.zrodlo }),
      poleOdwiedzin({ id: "sciezka", etykieta: "Strona", wartosc: f.sciezka, opis: OPISY.odwiedziny.sciezka }))) : null;
  const reszta = h("div", { klasa: "visits-sterowanie-reszta", klucz: "odw|reszta" },
    h("div", { klasa: "filters visits-filtry", klucz: "odw|filtry" }, okres, grupa, t.podwidok === "google" ? listaWyboruWlasciwosci(t) : listaWyboruWitryny(t), kto),
    daty, szukaj, dodatkowe);
  const waski = window.matchMedia && window.matchMedia("(max-width: 700px)").matches;
  const nazwaOkresu = (OKRESY_ODWIEDZIN.find((o) => o[0] === f.okres) || [null, ""])[1];
  const podsumowanie = [nazwaOkresu, t.podwidok === "google" ? null : (f.witryna || (GRUPY_ODWIEDZIN.find((g) => g[0] === f.grupa) || [null, ""])[1])].filter(Boolean).join(", ");
  return h("div", { klasa: "visits-sterowanie", klucz: "odw|sterowanie" },
    waski
      ? h("details", { klasa: "visits-filtry-zwijane", klucz: "odw|filtry-zwijane", open: otwarteOdwiedziny("filtry") ? true : null, ontoggle: (e) => ustawOtwarteOdwiedziny("filtry", e.target.open) },
        h("summary", { opis: OPISY.odwiedziny.filtry }, "Filtry" + (podsumowanie ? ": " + podsumowanie : "")), reszta)
      : reszta);
}

/* Eksport do pliku CSV: średniki i UTF-8 z BOM, żeby polski arkusz kalkulacyjny otworzył plik bez importu. */
const LIMIT_WIZYT_W_EKSPORCIE = 5100;

const WIZYT_NA_STRONE_EKSPORTU = 100;

function czasWizytyCsv(sekundy) {
  const t = sekundy * 1000;
  return fDzien.format(t) + " " + fCzasSek.format(t);
}

const NAGLOWEK_CSV_WIZYT = [
  "Początek", "Witryna", "Adres IP", "Kraj", "Miasto", "Firma", "Skąd", "Odsłony", "Błędy", "Czas trwania (s)", "Czas zmierzony w przeglądarce",
  "Strona wejścia", "Strona wyjścia", "Język", "Urządzenie", "System", "Przeglądarka", "Robot", "Rodzaj robota", "Serwer",
];

function wierszCsvWizyty(w) {
  return [
    czasWizytyCsv(w.poczatek), w.witryna, w.ip, w.kraj_nazwa, w.miasto_nazwa, w.firma, opisZrodlaWizyty(w), w.odslon, w.bledow, w.czas_s,
    w.czas_s === null ? "" : (w.czas_zmierzony ? "tak" : "nie"), w.wejscie, w.wyjscie, w.jezyk_nazwa || w.jezyk, w.urzadzenie, w.system, w.przegladarka,
    w.robot || "", w.rodzaj_robota || "", w.serwer,
  ];
}

async function eksportujWizyty(t) {
  const eksport = app.odwiedziny.eksport;
  if (eksport.trwa || !app.adres) return;
  Object.assign(eksport, { trwa: true, wynik: "", blad: "" });
  odswiezWidok();
  const wiersze = [NAGLOWEK_CSV_WIZYT];
  let razem = 0;
  let strona = 1;
  while (wiersze.length - 1 < Math.min(razem || 1, LIMIT_WIZYT_W_EKSPORCIE)) {
    const parametry = new URLSearchParams(Object.entries({ ...parametryFiltru(t.filtr, POLA_FILTRU.wizyty), strona: String(strona), na_stronie: String(WIZYT_NA_STRONE_EKSPORTU) }));
    const r = await zadanieJson(app.adres, "/api/odwiedziny/wizyty?" + parametry.toString(), { limit: LIMIT_ODWIEDZIN_MS });
    if (!(r.siec && r.dane && r.dane.ok === true)) {
      eksport.blad = "Nie udało się pobrać pełnej listy wizyt, więc plik nie powstał. Spróbuj jeszcze raz.";
      break;
    }
    razem = r.dane.razem;
    const porcja = tablica(r.dane.wizyty);
    if (!porcja.length) break;
    for (const w of porcja) wiersze.push(wierszCsvWizyty(w));
    strona += 1;
  }
  eksport.trwa = false;
  if (!eksport.blad) {
    zapiszPlikCsv("odwiedziny-wizyty-" + fDzien.format(Date.now()) + ".csv", wiersze);
    const pobrano = wiersze.length - 1;
    eksport.wynik = "Pobrano plik z wizytami. Wizyt w pliku: " + liczba(pobrano, 0) + (razem > pobrano ? " (z " + liczba(razem, 0) + ", najstarsze pominięto)" : "") + ".";
  }
  if (app.trasa && app.trasa.widok === "odwiedziny") odswiezWidok();
}

/* Zestawienia (źródła, strony, kraje…): tabela z sortowaniem po nagłówku i „Pokaż kolejne”; kolumny mają przedrostek zestawienia, bo `?sort=` jest wspólne dla strony */
/* Grupa zestawień przeglądu: zwijana sekcja (domyślnie zwinięta), stan w adresie (?sekcje=zrodla,bledy), jedno zdanie podsumowania w nagłówku. */
function grupaOdwiedzin(t, id, tytul, podsumowanie, ...dzieci) {
  const otwarte = t.filtr.sekcje ? t.filtr.sekcje.split(",").filter((x) => SEKCJE_PRZEGLADU.includes(x)) : [];
  return section({
    key: "odw-grupa-" + id, title: tytul, subtitle: podsumowanie, collapsible: true, open: otwarte.includes(id),
    onToggle: (rozwin) => zmienFiltrOdwiedzin({ sekcje: (rozwin ? otwarte.concat(id) : otwarte.filter((x) => x !== id)).join(",") }, true),
  }, ...dzieci);
}

function sumaOdwiedzin(lista, pole) {
  return tablica(lista).reduce((suma, p) => suma + (p && Number.isFinite(p[pole]) ? p[pole] : 0), 0);
}

function pierwszyOdwiedzin(lista, pole) {
  const p = tablica(lista)[0];
  return p ? (p.nazwa || p.klucz) + " (" + liczba(Number.isFinite(p[pole]) ? p[pole] : 0, 0) + ")" : null;
}

function podsumowanieZrodel(zrodla, kampanie, strony) {
  const najczestsze = pierwszyOdwiedzin(zrodla, "wizyty");
  if (!najczestsze) return "Brak danych w tym okresie.";
  return "Najczęściej: " + najczestsze + " · " + ilosc(tablica(zrodla).length, "źródło", "źródła", "źródeł") + ", " + ilosc(tablica(kampanie).length, "kampania", "kampanie", "kampanii") + ", " + ilosc(tablica(strony).length, "strona", "strony", "stron") + ".";
}

function podsumowanieOdwiedzajacych(kraje, miasta, przegladarki) {
  const najczestszy = pierwszyOdwiedzin(kraje, "wizyty");
  if (!najczestszy) return "Brak danych w tym okresie.";
  return "Najwięcej z: " + najczestszy + " · " + ilosc(tablica(kraje).length, "kraj", "kraje", "krajów") + ", " + ilosc(tablica(miasta).length, "miasto", "miasta", "miast") + ", " + ilosc(tablica(przegladarki).length, "przeglądarka", "przeglądarki", "przeglądarek") + ".";
}

function podsumowanieBledow(bledy, nieistniejace, proby) {
  const czesci = [];
  const nie = sumaOdwiedzin(nieistniejace, "odslony");
  const innych = sumaOdwiedzin(bledy, "odslony") - nie;
  const prob = sumaOdwiedzin(proby, "bledy");
  if (nie) czesci.push(liczba(nie, 0) + " × 404");
  if (innych > 0) czesci.push(ilosc(innych, "inny błąd", "inne błędy", "innych błędów"));
  if (prob) czesci.push(ilosc(prob, "próba błędnego adresu", "próby błędnych adresów", "prób błędnych adresów"));
  return czesci.length ? czesci.join(", ") + "." : "Brak błędów w tym okresie.";
}

function podsumowanieRobotow(wizytRobotow, niepewne, podejrzane) {
  const czesci = [ilosc(wizytRobotow || 0, "wizyta robota", "wizyty robotów", "wizyt robotów")];
  const nie = sumaOdwiedzin(niepewne, "wizyty");
  if (nie) czesci.push(ilosc(nie, "wizyta niepewna", "wizyty niepewne", "wizyt niepewnych"));
  const pod = sumaOdwiedzin(podejrzane, "wizyty");
  if (pod) czesci.push(ilosc(pod, "wizyta do sprawdzenia", "wizyty do sprawdzenia", "wizyt do sprawdzenia"));
  return czesci.join(", ") + ".";
}

function dwieKolumny(klucz, a, b) {
  return h("div", { klasa: "dwie-kolumny", klucz: "odw|kolumny|" + klucz }, a, b);
}

function zestawienie(o) {
  const lista = tablica(o.lista);
  const pole = o.liczba || "wizyty";
  const liczbaPola = (p, klucz) => (Number.isFinite(p[klucz]) ? p[klucz] : 0);
  const razem = lista.reduce((suma, p) => suma + liczbaPola(p, pole), 0);
  const wiersze = lista.map((p, i) => ({ id: i + "|" + p.klucz, p, nazwa: p.nazwa || p.klucz, ile: liczbaPola(p, pole), odslony: liczbaPola(p, "odslony") }));
  const pokazane = Math.min(wiersze.length, pokazaneOdwiedziny(o.id, POZYCJI_W_ZESTAWIENIU));
  const kol = (nazwa) => o.id + "-" + nazwa;
  const tabela = dataTable({
    key: "odw-" + o.id, label: o.tytul, rows: wiersze.slice(0, pokazane), rowLabel: (w) => w.nazwa, emptyText: "Brak danych w tym okresie.",
    columns: [
      { id: kol("nazwa"), label: o.naglowek, priority: 1, main: true, sortable: true, value: (w) => w.nazwa, render: (w) => (o.mono ? h("span", { klasa: "mono visits-mono", opis: w.p.klucz }, w.nazwa) : w.nazwa) },
      { id: kol("ile"), label: o.naglowekLiczby || "Odwiedziny", priority: 1, numeric: true, sortable: true, value: (w) => w.ile, render: (w) => liczba(w.ile, 0) },
      o.pokazOdslony === false ? null : { id: kol("odslony"), label: "Odsłony", priority: 2, numeric: true, sortable: true, value: (w) => w.odslony, render: (w) => liczba(w.odslony, 0) },
      o.pokazUdzial === false ? null : { id: kol("udzial"), label: "Udział", priority: 3, numeric: true, sortable: true, value: (w) => w.ile,
        render: (w) => h("span", { klasa: "visits-udzial" }, procentOdwiedzin(w.ile, razem), miernik({ wartosc: w.ile, maks: razem, poziom: "info", etykieta: "Udział " + procentOdwiedzin(w.ile, razem) })) },
    ].filter(Boolean),
  });
  const wiecej = wiersze.length > pokazane ? h("div", { klasa: "odwiedziny-wiecej", klucz: "odw|wiecej|" + o.id },
    h("p", { klasa: "odwiedziny-wiecej-stan", rola: "status" }, "Widoczne " + pokazane + " z " + wiersze.length),
    h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "odw-wiecej", "data-lista": o.id, onclick: () => dolozOdwiedziny(o.id, wiersze.length, POZYCJI_W_ZESTAWIENIU) }, "Pokaż kolejne " + Math.min(POZYCJI_DOKLADANYCH, wiersze.length - pokazane))) : null;
  const csv = o.plik ? przyciskCsv({
    klucz: "odw|csv|" + o.id, opis: OPISY.odwiedziny.pobierzZestawienie, wylaczony: !lista.length,
    dziala: () => zapiszPlikCsv(o.plik + ".csv", [
      [o.naglowek, o.naglowekLiczby || "Odwiedziny", ...(o.pokazOdslony === false ? [] : ["Odsłony"])],
      ...lista.map((p) => [p.nazwa || p.klucz, p[pole], ...(o.pokazOdslony === false ? [] : [p.odslony])]),
    ]),
  }) : null;
  return section({ key: "odw-" + o.id, title: o.tytul, level: "h3", subtitle: o.opisTytulu || null, actions: csv }, tabela, wiecej);
}

/* Wykres słupkowy: odwiedziny i odsłony w czasie */
function wykresOdwiedzin(szereg, o) {
  const punkty = tablica(szereg.punkty);
  const n = punkty.length;
  const W = 600;
  const H = 150;
  const wartosci = punkty.map((p) => (o.wartosc ? o.wartosc(p) : 0));
  const dodatkowe = o.dodatkowa ? punkty.map((p) => o.dodatkowa(p)) : [];
  const poprzednie = o.poprzednia ? punkty.map((_, i) => o.poprzednia(i)) : [];
  const maks = ladnyMaks(Math.max(0, ...wartosci, ...dodatkowe, ...poprzednie.filter((v) => v !== null)) * 1.1, 4, 4);
  const szerokoscSlotu = n > 0 ? W / n : W;
  const y = (v) => H - 2 - (zakres(v / maks, 0, 1) * (H - 8));
  const slupki = punkty.map((_, i) => s("rect", {
    class: "chart-slupek", x: (i * szerokoscSlotu + szerokoscSlotu * 0.15).toFixed(2), width: Math.max(1, szerokoscSlotu * 0.7).toFixed(2), y: y(wartosci[i]).toFixed(2), height: (H - 2 - y(wartosci[i])).toFixed(2),
  }));
  const linia = dodatkowe.length ? s("polyline", { class: "chart-linia chart-linia-2", points: dodatkowe.map((v, i) => ((i + 0.5) * szerokoscSlotu).toFixed(1) + "," + y(v).toFixed(1)).join(" ") }) : null;
  const punktyPoprzedniego = poprzednie.map((v, i) => (v === null ? null : ((i + 0.5) * szerokoscSlotu).toFixed(1) + "," + y(v).toFixed(1))).filter(Boolean);
  const liniaPoprzedniego = punktyPoprzedniego.length > 1 ? s("polyline", { class: "chart-linia chart-linia-3", points: punktyPoprzedniego.join(" ") }) : null;
  const znacznik = s("line", { class: "chart-znacznik", x1: 0, x2: 0, y1: 0, y2: H, visibility: "hidden" });
  const opisPunktu = (i) => etykietaPunktu(punkty[i], szereg.krok) + ": " + o.opisPunktu(punkty[i], i);
  const pokaz = (svg, i, xPointer) => {
    const znak = svg.querySelector("line.chart-znacznik");
    const x = ((i + 0.5) * szerokoscSlotu).toFixed(1);
    znak.setAttribute("x1", x);
    znak.setAttribute("x2", x);
    znak.setAttribute("visibility", "visible");
    pokazDymek(znak, opisPunktu(i), xPointer === undefined ? null : xPointer);
  };
  const suma = wartosci.reduce((a, b) => a + b, 0);
  const svg = s("svg", {
    viewBox: "0 0 " + W + " " + H, preserveAspectRatio: "none", rola: "group", tabindex: "0", "data-wykres": "", "data-klucz": o.klucz,
    "aria-label": o.tytul + ": razem " + suma + ". Strzałki przeglądają kolejne punkty.", "data-opis": o.opis,
  },
    [0, 0.5, 1].map((u) => s("line", { class: "chart-siatka", x1: 0, x2: W, y1: (H - 2 - u * (H - 8)).toFixed(1), y2: (H - 2 - u * (H - 8)).toFixed(1) })),
    slupki, linia, liniaPoprzedniego, znacznik);
  svg.daneWykresu = { n, pokaz, ukryj: (el) => el.querySelector("line.chart-znacznik").setAttribute("visibility", "hidden") };
  // Odświeżenie widoku przenosi te funkcje na wykres już obecny w dokumencie, więc działają na wykresie z zdarzenia, a nie z tej budowy.
  svg.onpointermove = (e) => {
    if (e.pointerType !== "mouse" || n < 1) return;
    const wykres = e.currentTarget;
    const r = wykres.getBoundingClientRect();
    const i = Math.min(n - 1, Math.max(0, Math.floor(((e.clientX - r.left) / r.width) * n)));
    dymek.zFokusa = false;
    clearTimeout(dymek.czasUkryj);
    pokaz(wykres, i, e.clientX);
    app.ui.wykresy.set(o.klucz, i);
  };
  svg.onpointerleave = (e) => {
    if (e.pointerType !== "mouse") return;
    e.currentTarget.daneWykresu.ukryj(e.currentTarget);
    ukryjDymek();
  };
  svg.onkeydown = (e) => {
    if (n < 1) return;
    const biezacy = app.ui.wykresy.has(o.klucz) ? app.ui.wykresy.get(o.klucz) : n;
    let nowy;
    if (e.key === "ArrowLeft") nowy = Math.max(0, Math.min(biezacy, n) - 1);
    else if (e.key === "ArrowRight") nowy = Math.min(n - 1, (biezacy >= n ? n - 1 : biezacy + 1));
    else if (e.key === "Home") nowy = 0;
    else if (e.key === "End") nowy = n - 1;
    else return;
    e.preventDefault();
    app.ui.wykresy.set(o.klucz, nowy);
    dymek.zFokusa = true;
    pokaz(e.currentTarget, nowy, null);
  };
  svg.onblur = (e) => {
    app.ui.wykresy.delete(o.klucz);
    e.currentTarget.daneWykresu.ukryj(e.currentTarget);
  };
  const probkaLinii = s("svg", { viewBox: "0 0 22 6", "aria-hidden": "true", focusable: "false" }, s("line", { class: "chart-legenda-l2", x1: 0, x2: 22, y1: 3, y2: 3 }));
  const probkaPoprzedniego = s("svg", { viewBox: "0 0 22 6", "aria-hidden": "true", focusable: "false" }, s("line", { class: "chart-legenda-l3", x1: 0, x2: 22, y1: 3, y2: 3 }));
  return h("figure", { klasa: "chart chart-szeroki", klucz: o.klucz + "|figura", "data-klucz": o.klucz + "|figura" },
    h("figcaption", { klasa: "chart-tytul" }, h("span", { klasa: "k-etykieta" }, o.tytul), h("span", { klasa: "chart-teraz", opis: o.opisSumy }, o.suma)),
    svg,
    h("div", { klasa: "chart-os" }, h("span", null, n ? etykietaPunktu(punkty[0], szereg.krok) : "—"), h("span", null, n ? etykietaPunktu(punkty[n - 1], szereg.krok) : "—")),
    h("div", { klasa: "chart-legenda" }, h("span", null, h("i", { klasa: "visits-probka-slupek" }), o.nazwaSlupkow), o.nazwaLinii ? h("span", null, probkaLinii, o.nazwaLinii) : null,
      liniaPoprzedniego ? h("span", null, probkaPoprzedniego, o.nazwaPoprzedniej || "Poprzedni okres") : null));
}

/* Przegląd */
function komunikatyZasobu(d) {
  const wynik = [];
  for (const b of tablica(d.serwery_bez_danych)) wynik.push(komunikat("uwaga", "Brak danych z serwera " + b.serwer + ": " + zKropka(String(b.powod || "serwer nie odpowiada"))));
  for (const p of tablica(d.powody)) wynik.push(komunikat("info", zKropka(String(p))));
  return wynik;
}

function stopkaGeolokalizacji() {
  return h("p", { klasa: "k-maly management-form-k-maly visits-stopka", klucz: "odw|licencja" }, h("a", { href: "https://db-ip.com", target: "_blank", rel: "noopener noreferrer", opis: OPISY.odwiedziny.licencja }, "IP geolocation by DB-IP"));
}

function ostrzezenieHistorii(zasobWitryn) {
  const d = zasobWitryn.data;
  if (d && d.historia_wczytana === false) return komunikat("info", "Trwa wczytywanie historii z dzienników. Liczby będą rosły, aż skończy.");
  return null;
}

function podzialRuchu(d) {
  const rodzaje = tablica(pobierz(d, "listy_roboty", "rodzaj_robota"));
  const ile = (...klucze) => rodzaje.filter((p) => klucze.includes(p.klucz)).reduce((suma, p) => suma + p.wizyty, 0);
  const grupy = [
    ["Ruch własny (adresy właściciela i serwery Danaco)", ile("ruch wewnętrzny")],
    ["Centra danych", ile("centrum danych")],
    ["Automaty z chmury z przeglądarką", ile("automat z chmury z przeglądarką", "możliwy człowiek przez VPN")],
    ["Prawdopodobne automaty (przeglądarka, która nie pobrała plików strony)", ile("prawdopodobny automat")],
  ];
  grupy.push(["Pozostałe roboty i programy", Math.max(0, d.roboty.wizyty - grupy.reduce((suma, g) => suma + g[1], 0))]);
  return grupy;
}

function opisLudzi(d) {
  const niepewni = d.niepewni ? " Niepewne wizyty (" + liczba(d.niepewni.wizyty, 0) + ") są osobno." : "";
  const zalogowani = d.uzytkownicy ? " Zalogowani w aplikacji (" + liczba(d.uzytkownicy.wizyty, 0) + ") też." : "";
  return OPISY.odwiedziny.statystyki.wizyty + niepewni + zalogowani + " Nie liczymy: " + podzialRuchu(d).map(([nazwa, n]) => nazwa.replace(/ \(.*\)$/, "").toLowerCase() + " " + liczba(n, 0)).join(", ") + ".";
}

function blokCoLiczymy(d) {
  const grupy = podzialRuchu(d);
  return section({ key: "odw-co-liczymy", title: "Co liczymy jako ludzi?", level: "h3", collapsible: true, collapsed: true },
    h("p", { klasa: "k-maly management-form-k-maly" }, "Ludzie: " + ilosc(d.ludzie.wizyty, "odwiedzina", "odwiedziny", "odwiedzin") + (d.niepewni ? ". Niepewne, osobno: " + ilosc(d.niepewni.wizyty, "wizyta", "wizyty", "wizyt") : "") + (d.uzytkownicy ? ". Zalogowani w aplikacji, osobno: " + ilosc(d.uzytkownicy.wizyty, "wizyta", "wizyty", "wizyt") : "") + ". Nie wliczamy:"),
    h("ul", { klasa: "k-maly management-form-k-maly visits-co-liczymy" }, grupy.map(([nazwa, n]) => h("li", null, nazwa + ": " + ilosc(n, "wizyta", "wizyty", "wizyt")))));
}

function kartaNajwazniejsze(d, t) {
  const lista = (wymiar) => tablica(pobierz(d, "listy", wymiar));
  const wpis = (p, jednostki) => (p ? p.nazwa + " · " + jednostki(p) : "brak danych");
  const odwiedzin = (p) => ilosc(p.wizyty, "odwiedzina", "odwiedziny", "odwiedzin");
  const zrodla = lista("zrodlo");
  const urzadzenia = lista("urzadzenie");
  const sumaUrzadzen = urzadzenia.reduce((suma, p) => suma + p.wizyty, 0);
  const telefony = urzadzenia.find((p) => p.klucz === "telefon");
  let fraza = "Google niedostępne";
  if (pobierz(daneZasobu(witrynyOdwiedzin(), "witryny"), "google", "dostepne") !== false) {
    const zg = zasobOdwiedzin("google", parametryFiltru(t.filtr, POLA_FILTRU.google));
    const dg = daneZasobu(zg, "google");
    fraza = dg ? wpis(tablica(pobierz(dg, "listy", "zapytanie"))[0], (p) => ilosc(p.klikniecia, "kliknięcie", "kliknięcia", "kliknięć")) : (zg.state === "error" ? "brak danych z Google" : "wczytuję…");
  }
  const fakty = [
    ["Najczęstsze źródło", wpis(zrodla[0], odwiedzin)],
    ["Najczęstsza kampania", wpis(lista("kampania")[0] || zrodla.find((p) => String(p.klucz).startsWith("kampania|")), odwiedzin).replace("brak danych", "brak kampanii")],
    ["Najczęstsze miasto", wpis(lista("miasto")[0], odwiedzin)],
    ["Najczęstszy kraj", wpis(lista("kraj")[0], odwiedzin)],
    ["Najczęściej oglądana strona", wpis(lista("strona")[0], (p) => ilosc(p.odslony, "odsłona", "odsłony", "odsłon"))],
    ["Najczęstsza fraza z Google", fraza],
    ["Odsetek telefonów", sumaUrzadzen ? procentOdwiedzin(telefony ? telefony.wizyty : 0, sumaUrzadzen) : "brak danych"],
  ];
  return section({ key: "odw-najwazniejsze", title: "Najważniejsze w tym okresie" },
    factList({ key: "odw-najwazniejsze", label: "Najważniejsze w tym okresie", items: fakty.map(([nazwa, wartosc]) => ({ id: nazwa, label: nazwa, value: wartosc })) }));
}

/* Hosty: witryny (z usługami domeny), hosty testowe, techniczne i zaparkowane oraz hosty bez dziennika w jednej tabeli z filtrem kategorii i szukaniem */
function idHosta(host) {
  return String(host).replace(/[^A-Za-z0-9_.:@+-]/g, "-").slice(0, 150);
}

function wierszeHostow(d) {
  const hierarchia = tablica(d.hierarchia);
  const witryny = hierarchia.filter((w) => w.grupa === "witryny" && w.ma_dane);
  const uslugi = hierarchia.filter((w) => w.grupa === "uslugi" && w.ma_dane);
  const stronyGlowne = new Set(witryny.map((w) => w.host));
  // Usługi domeny, która nie ma własnej witryny w statystykach (np. danaco-core.pl), stoją pod wierszem samej domeny.
  const domenyUslug = new Map();
  for (const u of uslugi.filter((x) => !stronyGlowne.has(x.nadrzedna))) {
    const klucz = u.nadrzedna || u.host;
    if (!domenyUslug.has(klucz)) domenyUslug.set(klucz, { host: klucz, wizyty: 0, goscie: 0, odslony: 0, niepewni: 0, roboty: 0, ma_dane: true, dolaczone: [], uslugi: [], bezWitryny: true });
    const wiersz = domenyUslug.get(klucz);
    for (const pole of ["wizyty", "goscie", "odslony"]) wiersz[pole] += u[pole];
    wiersz.uslugi.push(u);
  }
  const glowne = witryny.map((w) => ({ ...w, uslugi: uslugi.filter((u) => u.nadrzedna === w.host) })).concat([...domenyUslug.values()]).map((w) => ({ ...w, kategoria: "witryny" }));
  const inne = hierarchia.filter((w) => ["testowe", "techniczne", "zaparkowane"].includes(w.grupa) && w.ma_dane).map((w) => ({ ...w, uslugi: [], dolaczone: tablica(w.dolaczone), kategoria: w.grupa }));
  const bez = hierarchia.filter((w) => !w.ma_dane).map((w) => ({ ...w, uslugi: [], dolaczone: [], kategoria: "bez-dziennika" }));
  const uzyte = new Set();
  return glowne.concat(inne, bez).map((w) => {
    let id = idHosta(w.host);
    for (let i = 2; uzyte.has(id); i += 1) id = idHosta(w.host) + "-" + i;
    uzyte.add(id);
    return { id, w, host: w.host, kategoria: w.kategoria, wizyty: w.ma_dane ? w.wizyty : null, goscie: w.ma_dane ? w.goscie : null, odslony: w.ma_dane ? w.odslony : null };
  }).sort((a, b) => KATEGORIE_HOSTOW.findIndex((k) => k[0] === a.kategoria) - KATEGORIE_HOSTOW.findIndex((k) => k[0] === b.kategoria) || (b.wizyty || 0) - (a.wizyty || 0) || a.host.localeCompare(b.host, "pl"));
}

function opisHosta(wiersz) {
  const w = wiersz.w;
  if (w.bezWitryny) return "domena bez witryny, tylko usługi";
  if (wiersz.kategoria === "bez-dziennika") return "brak dziennika (" + (NAZWY_GRUP_HOSTOW[w.grupa] || w.grupa) + ")";
  return tablica(w.dolaczone).length ? "razem z: " + tablica(w.dolaczone).join(", ") : null;
}

function faktyHosta(wiersz) {
  const w = wiersz.w;
  const liczbaLubBrak = (x) => (w.ma_dane ? liczba(x, 0) : null);
  return [
    { id: "visits", label: "Odwiedziny", value: liczbaLubBrak(w.wizyty) }, { id: "guests", label: "Goście", value: liczbaLubBrak(w.goscie) }, { id: "views", label: "Odsłony", value: liczbaLubBrak(w.odslony) },
    w.ma_dane && !w.bezWitryny ? { id: "uncertain", label: "Niepewni", value: liczba(w.niepewni, 0) } : null, w.ma_dane && !w.bezWitryny ? { id: "robots", label: "Roboty", value: liczba(w.roboty, 0) } : null,
    { id: "log", label: "Dziennik Caddy", value: w.ma_dane ? "jest" : "brak" },
    tablica(w.dolaczone).length ? { id: "joined", label: "Razem z", value: tablica(w.dolaczone).join(", ") } : null,
    ...tablica(w.uslugi).map((u) => ({ id: "service-" + u.host, label: "Usługa " + u.host, value: ilosc(u.wizyty, "odwiedzina", "odwiedziny", "odwiedzin") + ", goście " + liczba(u.goscie, 0) + ", " + ilosc(u.odslony, "odsłona", "odsłony", "odsłon"), href: adresOdwiedzin("przeglad", { witryna: u.host }), linkLabel: "Odwiedziny" })),
  ].filter(Boolean);
}

function tabelaHostow(d, t, wiersze, plik) {
  const csv = przyciskCsv({
    klucz: "odw|csv|witryny", opis: OPISY.odwiedziny.pobierzZestawienie, wylaczony: !tablica(d.hierarchia).length,
    dziala: () => zapiszPlikCsv(plik + ".csv", [
      ["Host", "Grupa", "Domena nadrzędna", "Odwiedziny", "Goście", "Odsłony", "Niepewni", "Roboty", "Dziennik Caddy"],
      ...tablica(d.hierarchia).map((w) => [w.host, w.grupa, w.nadrzedna || "", w.ma_dane ? w.wizyty : "", w.ma_dane ? w.goscie : "", w.ma_dane ? w.odslony : "", w.ma_dane ? w.niepewni : "", w.ma_dane ? w.roboty : "", w.ma_dane ? "jest" : "brak"]),
    ]),
  });
  const obecne = KATEGORIE_HOSTOW.filter(([id]) => wiersze.some((w) => w.kategoria === id));
  const dash = (x) => (x === null ? brakDanych() : liczba(x, 0));
  return section({ key: "odw-hosty", title: "Witryny i hosty", subtitle: "Odwiedziny, goście i odsłony każdej witryny razem z aliasami.", actions: csv },
    filterList({
      key: "odw-hosty", items: wiersze, step: 3, label: "Filtry hostów", text: (w) => w.host, emptyText: "Brak witryn z ruchem w tym okresie.",
      dimensions: [{ id: "kategoria", label: "Rodzaj", value: (w) => w.kategoria, options: obecne.map(([value, label]) => ({ value, label })) }],
      render: (widoczne) => dataTable({
        key: "odw-hosty", label: "Witryny i hosty", rows: widoczne, rowLabel: (w) => w.host, emptyText: "Brak witryn z ruchem w tym okresie.",
        columns: [
          { id: "host", label: "Witryna", priority: 1, main: true, sortable: true, value: (w) => w.host, render: (w) => h("span", { klasa: "odwiedziny-kto" }, h("span", { klasa: "odwiedziny-nazwa" }, w.host), opisHosta(w) ? h("span", { klasa: "odwiedziny-sub" }, opisHosta(w)) : null) },
          { id: "visits", label: "Odwiedziny", priority: 1, numeric: true, sortable: true, value: (w) => w.wizyty, render: (w) => dash(w.wizyty) },
          { id: "guests", label: "Goście", priority: 2, numeric: true, sortable: true, value: (w) => w.goscie, render: (w) => dash(w.goscie) },
          { id: "views", label: "Odsłony", priority: 2, numeric: true, sortable: true, value: (w) => w.odslony, render: (w) => dash(w.odslony) },
        ],
        actions: (w) => ({ main: w.w.ma_dane ? { label: "Odwiedziny", icon: "arrow", rowClick: true, navigation: true, href: adresOdwiedzin("przeglad", Object.assign({}, t.filtr, { witryna: w.host })) } : null }),
        expand: { what: "szczegółów hosta", height: 120, load: (w) => Promise.resolve(w), render: (w) => factList({ key: "odw-host-" + w.id, label: "Szczegóły: " + w.host, items: faktyHosta(w) }) },
      }),
    }));
}

function uwagiOZmianieZrodla(d) {
  return tablica(d.zmiany_zrodla).map((z) => h("div", { klasa: "message message-info", klucz: "odw|zmiana-zrodla|" + z.witryna + "|" + z.od, opis: OPISY.odwiedziny.zmianaZrodla },
    ikona("info"), h("div", null, h("p", null, "Uwaga do porównania okresów (" + z.witryna + ", od " + fDataKrotka.format(Date.parse(z.od + "T12:00:00Z")) + "): " + z.opis))));
}

/* Wizyty: opis, panel szczegółów i kroki wizyty */
function komorkaKtoOdwiedzin(w) {
  const miejsce = [w.miasto_nazwa, w.kraj_nazwa].filter(Boolean).join(", ");
  return h("span", { klasa: "odwiedziny-kto" }, h("span", { klasa: "mono visits-mono odwiedziny-nazwa" }, w.ip), h("span", { klasa: "odwiedziny-sub" }, [miejsce, w.firma].filter(Boolean).join(" · ") || "Nieznane miejsce"));
}

function opisZrodlaWizyty(w) {
  if (!w.zrodlo_typ || w.zrodlo_typ === "bezpośrednio") return "Wejście bezpośrednie";
  return w.zrodlo ? w.zrodlo : w.zrodlo_typ;
}

function opisUrzadzeniaWizyty(w) {
  return [pierwszaWielka(w.urzadzenie), w.system, w.przegladarka].filter((x) => x && x !== "Inny" && x !== "Inna" && x !== "Robot").join(" · ") || "—";
}

function plakietkaRobotaWizyty(w) {
  if (!w.robot) return null;
  if (w.rodzaj_robota === "niepewny") return plakietka("neutralna", w.robot, OPISY.odwiedziny.niepewni);
  const poziom = w.robot_potwierdzony === false ? "krytyczne" : "neutralna";
  return plakietka(poziom, w.robot + (w.robot_potwierdzony === false ? " (niepotwierdzony)" : ""), w.robot_potwierdzony === false ? OPISY.odwiedziny.robotPodszywka : OPISY.odwiedziny.robot);
}

function adresWizyty(id) {
  return "#/odwiedziny/wizyty/" + segment(id);
}

function zasobWizyty(id) {
  return zasobOdwiedzin("wizyta", { id: String(id) });
}

function faktyWizyty(w) {
  return [
    { id: "site", label: "Witryna", value: w.witryna },
    { id: "start", label: "Początek", value: Number.isFinite(w.poczatek) ? dataGodzina(new Date(w.poczatek * 1000).toISOString()) : null },
    { id: "end", label: "Koniec", value: Number.isFinite(w.koniec) ? dataGodzina(new Date(w.koniec * 1000).toISOString()) : null },
    { id: "duration", label: "Czas trwania", value: w.czas_s === null || w.czas_s === undefined ? "Nieznany (jedna strona)" : czasTrwaniaOdwiedzin(w.czas_s) },
    { id: "views", label: "Odsłony", value: liczba(w.odslon, 0) }, { id: "errors", label: "Błędy", value: liczba(w.bledow, 0) },
    { id: "ip", label: "Adres IP", value: w.ip, mono: true, copy: true },
    { id: "country", label: "Kraj", value: w.kraj_nazwa || "Nieznany" }, { id: "city", label: "Miasto", value: w.miasto_nazwa || "Nieznane" }, { id: "company", label: "Firma", value: w.firma || "Nieznana" },
    { id: "source", label: "Skąd", value: opisZrodlaWizyty(w) }, { id: "language", label: "Język", value: w.jezyk_nazwa || w.jezyk || "Nieznany" },
    { id: "device", label: "Urządzenie", value: opisUrzadzeniaWizyty(w) }, { id: "server", label: "Serwer", value: w.serwer },
  ];
}

function odslonyWizyty(w) {
  return tablica(w.odslony).map((o, i) => ({ id: "krok-" + i, o, i, czas: Number.isFinite(o.t) ? godzina(new Date(o.t * 1000).toISOString(), true) : null, sciezka: o.sciezka }));
}

function tabelaKrokow(w, klucz) {
  const kroki = odslonyWizyty(w);
  if (!kroki.length) return pustyKomunikat("Ta wizyta nie ma zapisanych stron.", "info");
  return dataTable({
    key: klucz, label: "Strony odwiedzone w wizycie", rows: kroki, rowLabel: (k) => k.sciezka, emptyText: "Ta wizyta nie ma zapisanych stron.",
    columns: [
      { id: "time", label: "Godzina", priority: 1, value: (k) => k.czas, render: (k) => h("span", { klasa: "mono visits-mono" }, k.czas || "—") },
      { id: "path", label: "Strona", priority: 1, main: true, value: (k) => k.sciezka, render: (k) => {
        const adres = witrynyLinkiKrokWizyty(w, k.sciezka);
        return adres ? h("a", { klasa: "mono visits-mono visits-adres-kroku", "data-adres-kroku": "", href: adres, target: "_blank", rel: "noopener noreferrer", "aria-label": "Otwórz stronę " + w.witryna.toLowerCase() + k.sciezka + " (otwiera się w nowej karcie)" }, k.sciezka)
          : h("span", { klasa: "mono visits-mono visits-adres-kroku", "data-adres-kroku": "" }, k.sciezka);
      } },
      { id: "status", label: "Wynik", priority: 2, value: (k) => (k.o.blad ? k.o.status : null), render: (k) => (k.o.blad ? plakietka("krytyczne", String(k.o.status), OPISY.odwiedziny.blad) : "—") },
    ],
  });
}

function dzialaniaBlokadyWizyty(w) {
  const serwer = typeof w.serwer === "string" && w.serwer ? w.serwer : null;
  const adres = typeof w.ip === "string" && w.ip ? w.ip : null;
  let powod = null;
  if (!adres) powod = "Ta wizyta nie ma zapisanego adresu.";
  else if (!serwer) powod = "Nie wiadomo, na którym serwerze zapisano tę wizytę.";
  else powod = powodBlokadyNapraw(serwer);
  const komentarz = skroconyTekst(("Wizyta: " + tekstLub(w.witryna, "")).replace(/'/g, ""), 80);
  return {
    powod, serwer, adres,
    uruchom: () => otworzOknoAkcji(kontekstZarzadzania("zablokuj-adres-w-zaporze", serwer, { adres, komentarz }, "Zapora", [["Serwer", serwer], ["Adres", adres]])),
    opis: powod ? "Niedostępne: " + powod : OPISY.zarzadzanie.przyciski.zablokujAdres,
  };
}

function odnosnikiWizyty(w) {
  return witrynyLinkiWizyty(w);
}

function panelWizyt(klucz, wizyty) {
  return detailPanel({
    key: klucz, items: wizyty, getId: (w) => String(w.id),
    render: (w) => {
      const zasob = zasobWizyty(w.id);
      const pelna = zasob.data && zasob.data.wizyta ? zasob.data.wizyta : null;
      const blokada = dzialaniaBlokadyWizyty(pelna || w);
      const kroki = pelna ? odslonyWizyty(pelna) : [];
      return {
        title: [w.miasto_nazwa || "Wizyta", w.kraj_nazwa].filter(Boolean).join(", "), kicker: "Wizyta · " + tekstLub(w.witryna, "—"), pageHref: adresWizyty(w.id),
        actions: blokada.powod ? [] : [{ id: "block-address", label: "Zablokuj adres", danger: true, onclick: blokada.uruchom }],
        facts: faktyWizyty(pelna || w).concat(pelna ? [{ id: "pages", label: "Co oglądał", value: kroki.length ? h("ol", { klasa: "odwiedziny-kroki" }, kroki.slice(0, 8).map((k) => h("li", { klucz: "krok|" + k.id }, h("span", { klasa: "mono visits-mono" }, k.czas + " " + k.sciezka)))) : "Brak zapisanych stron", hint: pelna.ucieto ? "Pokazano początek wizyty: zapisujemy najwyżej 60 stron i 20 błędów z jednej wizyty." : null }] : []),
        related: odnosnikiWizyty(w).filter((l) => !l.external).map((l) => ({ label: l.label, href: l.href })),
      };
    },
  });
}

function wierszeWizyt(wizyty) {
  return tablica(wizyty).map((w) => ({ id: String(w.id), w }));
}

/* Czas wizyty jako przycisk otwierający panel boczny (zamiast osobnego przycisku „Szczegóły” w wierszu). */
function odwiedzinyPanelOpener(id, text) {
  return h("button", { type: "button", klasa: "odwiedziny-open", "data-akcja": "table-action", "data-panel-opener": id, etykieta: "Szczegóły: " + text, onclick: () => openDetailPanel(id) }, text);
}

function kolumnyWizyt() {
  return [
    { id: "time", label: "Czas", priority: 1, main: true, sortable: true, value: (r) => r.w.poczatek, render: (r) => h("span", { klasa: "odwiedziny-nowrap" }, odwiedzinyPanelOpener(r.id, Number.isFinite(r.w.poczatek) ? dataGodzina(new Date(r.w.poczatek * 1000).toISOString()) : "—")) },
    { id: "site", label: "Witryna", priority: 3, sortable: true, value: (r) => r.w.witryna, render: (r) => h("span", { klasa: "odwiedziny-nowrap" }, r.w.witryna || "—") },
    { id: "who", label: "Kto", priority: 1, sortable: true, value: (r) => r.w.ip, render: (r) => komorkaKtoOdwiedzin(r.w) },
    { id: "source", label: "Skąd", priority: 4, sortable: true, value: (r) => opisZrodlaWizyty(r.w), render: (r) => h("span", { klasa: "odwiedziny-nowrap" }, opisZrodlaWizyty(r.w) || "—") },
    { id: "views", label: "Odsłony", priority: 1, numeric: true, sortable: true, value: (r) => r.w.odslon,
      render: (r) => h("span", { klasa: "odwiedziny-kto" }, liczba(r.w.odslon, 0), r.w.bledow ? h("span", { klasa: "odwiedziny-sub" }, ilosc(r.w.bledow, "błąd", "błędy", "błędów")) : null) },
    { id: "duration", label: "Czas trwania", priority: 4, numeric: true, sortable: true, value: (r) => r.w.czas_s, render: (r) => (r.w.czas_s === null || r.w.czas_s === undefined ? brakDanych() : czasTrwaniaOdwiedzin(r.w.czas_s)) },
    { id: "device", label: "Urządzenie", priority: 3, sortable: true, value: (r) => opisUrzadzeniaWizyty(r.w), render: (r) => h("span", { klasa: "odwiedziny-kto" }, opisUrzadzeniaWizyty(r.w), plakietkaRobotaWizyty(r.w)) },
  ];
}

function tabelaWizyt(klucz, wiersze, opcje) {
  return dataTable({
    key: klucz, label: opcje.etykieta, rows: wiersze, rowLabel: (r) => "wizyta z " + r.w.ip, emptyText: opcje.pusto || "Brak wizyt dla tych filtrów.", columns: opcje.kolumny || kolumnyWizyt(),
    actions: (r) => ({ more: [{ id: "visit-page", label: "Otwórz jako stronę", href: adresWizyty(r.id) }] }),
    expand: { what: "stron wizyty", height: 120, load: (r) => pobierzOdwiedziny("wizyta", "id=" + encodeURIComponent(r.id)).then((d) => d.wizyta), render: (r, wizyta) => tabelaKrokow(wizyta, "odw-kroki-" + r.id) },
  });
}

function blokTeraz(t) {
  const z = zasobOdwiedzin("teraz", parametryFiltru(t.filtr, ["grupa", "witryna"]));
  const d = daneZasobu(z, "teraz");
  const wizyty = d ? tablica(d.wizyty) : [];
  const podtytul = d ? (d.razem ? "W ostatnich " + d.okno_min + " minutach: wizyt " + liczba(d.razem, 0) + ", gości " + liczba(d.goscie, 0) + "." : "Nikogo na stronach w ostatnich " + d.okno_min + " minutach.") : null;
  const kolumny = [
    { id: "time", label: "Ostatnio", priority: 1, main: true, sortable: true, value: (r) => r.w.koniec, render: (r) => godzina(new Date(r.w.koniec * 1000).toISOString(), true) || "—" },
    { id: "site", label: "Witryna", priority: 2, sortable: true, value: (r) => r.w.witryna },
    { id: "who", label: "Kto", priority: 1, sortable: true, value: (r) => r.w.ip, render: (r) => komorkaKtoOdwiedzin(r.w) },
    { id: "page", label: "Strona", priority: 2, value: (r) => r.w.wyjscie, render: (r) => h("span", { klasa: "mono visits-mono" }, r.w.wyjscie || "—") },
    { id: "device", label: "Urządzenie", priority: 3, value: (r) => opisUrzadzeniaWizyty(r.w) },
  ];
  const tresc = d ? (wizyty.length ? detailLayout(tabelaWizyt("odw-teraz", wierszeWizyt(wizyty), { etykieta: "Teraz na stronach", kolumny }), panelWizyt("odw-teraz", wizyty)) : null)
    : resourceView(z, { key: "odw-teraz", what: "danych", height: 120, render: () => null });
  return section({ key: "odw-teraz", title: "Teraz na stronach", subtitle: podtytul || OPISY.odwiedziny.teraz }, tresc);
}

function trescPrzegladuOdwiedzin(d, t) {
  const l = d.ludzie;
  const r = d.roboty;
  const bez = l.wizyty === 0 && r.wizyty === 0;
  const nazwaOkresu = (OKRESY_ODWIEDZIN.find((o) => o[0] === t.filtr.okres) || [null, ""])[1].toLowerCase();
  const lista = (wymiar) => tablica(pobierz(d, "listy", wymiar));
  const listaRobotow = (wymiar) => tablica(pobierz(d, "listy_roboty", wymiar));
  const listaNiepewnych = (wymiar) => tablica(pobierz(d, "listy_niepewni", wymiar));
  const plik = (nazwa) => "odwiedziny-" + nazwa + "-" + d.od + "_" + d.do;
  const tz = (o) => zestawienie(Object.assign({}, o, { plik: plik(o.id) }));
  const poprzedni = d.poprzedni && tablica(pobierz(d, "poprzedni", "szereg", "punkty"));
  if (witrynaBezDziennika(t)) {
    return [...komunikatyZasobu(d), komunikat("info", "Brak dziennika dla tej witryny: Caddy nie zapisał dla niej żadnych żądań, więc nie ma z czego liczyć odwiedzin.")];
  }
  return [
    ...komunikatyZasobu(d),
    ...uwagiOZmianieZrodla(d),
    blokTeraz(t),
    bez ? pustyKomunikat("W tym okresie nie ma odwiedzin w wybranych witrynach.", "info") : null,
    dwieKolumny("najwazniejsze-wykres",
      l.wizyty > 0 ? kartaNajwazniejsze(d, t) : null,
      h("div", { klasa: "odwiedziny-kolumna", klucz: "odw|kolumna|wykres" }, section({ key: "odw-wykres", title: "Odwiedziny w czasie" },
      wykresOdwiedzin(d.szereg, {
        klucz: "wykres|odwiedziny", tytul: "Odwiedziny" + (nazwaOkresu ? " · " + nazwaOkresu : ""), opis: OPISY.odwiedziny.wykres, wartosc: (p) => p.ludzie.wizyty, dodatkowa: (p) => p.ludzie.odslony,
        poprzednia: poprzedni ? (i) => (poprzedni[i] ? poprzedni[i].ludzie.wizyty : null) : null,
        opisPunktu: (p, i) => ilosc(p.ludzie.wizyty, "odwiedzina", "odwiedziny", "odwiedzin") + ", " + ilosc(p.ludzie.odslony, "odsłona", "odsłony", "odsłon") + (p.roboty.wizyty ? ", roboty: " + p.roboty.wizyty : "")
          + (poprzedni && poprzedni[i] ? ", poprzednio: " + poprzedni[i].ludzie.wizyty : "") + ".",
        suma: liczba(l.wizyty, 0) + " odwiedzin", opisSumy: OPISY.odwiedziny.wykresSuma, nazwaSlupkow: "Odwiedziny", nazwaLinii: "Odsłony", nazwaPoprzedniej: "Poprzedni okres (odwiedziny)",
      })), blokCoLiczymy(d))),
    tabelaHostow(d, t, wierszeHostow(d), plik("witryny")),
    h("div", { klasa: "odwiedziny-grupy", klucz: "odw|grupy" },
    grupaOdwiedzin(t, "zrodla", "Źródła ruchu", podsumowanieZrodel(lista("zrodlo"), lista("kampania"), lista("strona")),
      dwieKolumny("zrodla-kampanie",
        tz({ id: "zrodla", tytul: "Skąd przyszli", naglowek: "Źródło", lista: lista("zrodlo") }),
        tz({ id: "kampanie", tytul: "Kampanie", naglowek: "Kampania", lista: lista("kampania") })),
      dwieKolumny("wejscia-wyjscia",
        tz({ id: "wejscia", tytul: "Strony wejścia", naglowek: "Strona", lista: lista("wejscie"), mono: true }),
        tz({ id: "wyjscia", tytul: "Strony wyjścia", naglowek: "Strona", lista: lista("wyjscie"), mono: true })),
      tz({ id: "strony", tytul: "Najczęściej oglądane", naglowek: "Strona", lista: lista("strona"), mono: true, liczba: "odslony", naglowekLiczby: "Odsłony", pokazOdslony: false })),
    grupaOdwiedzin(t, "odwiedzajacy", "Odwiedzający", podsumowanieOdwiedzajacych(lista("kraj"), lista("miasto"), lista("przegladarka")),
      dwieKolumny("kraje-miasta",
        tz({ id: "kraje", tytul: "Kraje", naglowek: "Kraj", lista: lista("kraj") }),
        tz({ id: "miasta", tytul: "Miasta", naglowek: "Miasto", lista: lista("miasto") })),
      dwieKolumny("firmy-urzadzenia",
        tz({ id: "firmy", tytul: "Firmy i dostawcy internetu", naglowek: "Firma", lista: lista("firma") }),
        tz({ id: "urzadzenia", tytul: "Urządzenia", naglowek: "Urządzenie", lista: lista("urzadzenie") })),
      dwieKolumny("systemy-przegladarki",
        tz({ id: "systemy", tytul: "Systemy", naglowek: "System", lista: lista("system") }),
        tz({ id: "przegladarki", tytul: "Przeglądarki", naglowek: "Przeglądarka", lista: lista("przegladarka") })),
      tz({ id: "jezyki", tytul: "Języki przeglądarek", naglowek: "Język", lista: lista("jezyk") })),
    grupaOdwiedzin(t, "bledy", "Błędy", podsumowanieBledow(lista("blad_status"), lista("blad404"), listaRobotow("proby_robot")),
      dwieKolumny("bledy",
        tz({ id: "bledy", tytul: "Kody błędów", naglowek: "Kod", lista: lista("blad_status"), liczba: "odslony", naglowekLiczby: "Razy", pokazOdslony: false }),
        tz({ id: "nie-ma", tytul: "Nieistniejące strony (404)", naglowek: "Adres", lista: lista("blad404"), mono: true, liczba: "odslony", naglowekLiczby: "Razy", pokazOdslony: false })),
      tz({ id: "proby", tytul: "Próby błędnych adresów", naglowek: "Program", lista: listaRobotow("proby_robot"), liczba: "bledy", naglowekLiczby: "Żądania z błędem", pokazOdslony: false, opisTytulu: OPISY.odwiedziny.kto.proby })),
    grupaOdwiedzin(t, "roboty", "Roboty i ruch niepewny", podsumowanieRobotow(r.wizyty, listaNiepewnych("robot"), lista("podejrzany")),
      dwieKolumny("roboty",
        tz({ id: "roboty", tytul: "Roboty", naglowek: "Robot", lista: listaRobotow("robot"), opisTytulu: OPISY.odwiedziny.roboty }),
        tz({ id: "rodzaje-robotow", tytul: "Rodzaje robotów", naglowek: "Rodzaj", lista: listaRobotow("rodzaj_robota") })),
      tz({ id: "bledy-robotow", tytul: "Błędy robotów", naglowek: "Kod", lista: listaRobotow("blad_status"), liczba: "odslony", naglowekLiczby: "Razy", pokazOdslony: false }),
      dwieKolumny("niepewni",
        tz({ id: "niepewni", tytul: "Wizyty niepewne", naglowek: "Powód", lista: listaNiepewnych("robot"), opisTytulu: OPISY.odwiedziny.niepewni }),
        tz({ id: "niepewni-kraje", tytul: "Kraje wizyt niepewnych", naglowek: "Kraj", lista: listaNiepewnych("kraj") })),
      tz({ id: "podejrzany", tytul: "Ruch do sprawdzenia", naglowek: "Kraj", lista: lista("podejrzany"), opisTytulu: OPISY.odwiedzinyKolumny.podejrzany })),
    ),
    stopkaGeolokalizacji(),
  ];
}

function zmianaOkresu(biezaca, poprzednia, punktyProcentowe) {
  if (!Number.isFinite(biezaca) || !Number.isFinite(poprzednia)) return null;
  const znak = (x) => (x > 0 ? "+" : "−");
  if (punktyProcentowe) {
    const roznica = Math.round(biezaca - poprzednia);
    return roznica === 0 ? "bez zmian" : znak(roznica) + Math.abs(roznica) + " p.p.";
  }
  if (poprzednia === 0) return biezaca === 0 ? null : "poprzednio brak odwiedzin";
  const procent = Math.round((100 * (biezaca - poprzednia)) / poprzednia);
  return procent === 0 ? "bez zmian" : znak(procent) + liczba(Math.abs(procent), 0) + "%";
}

const WOBEC_POPRZEDNIEGO = " wobec poprzedniego okresu";

function statystykiPrzegladu(d) {
  const l = d.ludzie;
  const sredni = l.czas_n ? l.czas_s / l.czas_n : null;
  const p = d.poprzedni && d.poprzedni.ludzie;
  const rob = d.poprzedni && d.poprzedni.roboty;
  const n = d.niepewni;
  const pn = d.poprzedni && d.poprzedni.niepewni;
  const sredniPoprzedni = p && p.czas_n ? p.czas_s / p.czas_n : null;
  const odrzucenia = (x) => (x && x.wizyty ? (100 * x.odbicia) / x.wizyty : null);
  const zm = (x) => (x ? x + WOBEC_POPRZEDNIEGO : null);
  return [
    { etykieta: "Odwiedziny", wartosc: liczba(l.wizyty, 0), kontekst: "bez robotów", zmiana: p ? zm(zmianaOkresu(l.wizyty, p.wizyty)) : null, opis: opisLudzi(d) },
    n ? { etykieta: "Niepewni", wartosc: liczba(n.wizyty, 0), kontekst: "osobno, poza odwiedzinami", zmiana: pn ? zm(zmianaOkresu(n.wizyty, pn.wizyty)) : null, opis: OPISY.odwiedziny.statystyki.niepewni } : null,
    { etykieta: "Unikalni goście", wartosc: liczba(l.goscie, 0), zmiana: p ? zm(zmianaOkresu(l.goscie, p.goscie)) : null, opis: OPISY.odwiedziny.statystyki.goscie },
    { etykieta: "Odsłony stron", wartosc: liczba(l.odslony, 0), zmiana: p ? zm(zmianaOkresu(l.odslony, p.odslony)) : null, opis: OPISY.odwiedziny.statystyki.odslony },
    { etykieta: "Średni czas", wartosc: czasTrwaniaOdwiedzin(sredni), zmiana: p ? zm(zmianaOkresu(sredni, sredniPoprzedni)) : null, opis: OPISY.odwiedziny.statystyki.czas },
    { etykieta: "Odsetek odrzuceń", wartosc: l.wizyty ? liczba((100 * l.odbicia) / l.wizyty, 0) + "%" : null, zmiana: p ? zm(zmianaOkresu(odrzucenia(l), odrzucenia(p), true)) : null, opis: OPISY.odwiedziny.statystyki.odrzucenia },
    { etykieta: "Roboty", wartosc: liczba(d.roboty.wizyty, 0), kontekst: "osobno", zmiana: rob ? zm(zmianaOkresu(d.roboty.wizyty, rob.wizyty)) : null, opis: OPISY.odwiedziny.statystyki.roboty },
  ].filter(Boolean);
}

/* Lista wizyt (karta Wizyty) */
function trescWizyt(d, t) {
  const f = t.filtr;
  const strona = Number(f.strona) || 1;
  const razem = d.razem;
  const od = razem ? (strona - 1) * WIERSZY_NA_STRONIE_WIZYT + 1 : 0;
  const wizyty = tablica(d.wizyty);
  const stron = Math.max(1, Math.ceil(razem / WIERSZY_NA_STRONIE_WIZYT));
  const przycisk = (tekst, docelowa, klucz, akcja) => h("button", {
    type: "button", klasa: "button button-obrys button-maly", klucz, "data-akcja": akcja, disabled: docelowa < 1 || docelowa > stron ? true : null, opis: OPISY.odwiedziny.strona,
    onclick: () => { zmienFiltrOdwiedzin({ strona: String(docelowa) }, true); window.scrollTo(0, 0); },
  }, tekst);
  const eksport = app.odwiedziny.eksport;
  const przyciskEksportu = przyciskCsv({
    klucz: "odw|csv|wizyty", opis: OPISY.odwiedziny.pobierzWizyty, wylaczony: eksport.trwa || !razem, tekst: eksport.trwa ? "Przygotowuję plik…" : "Pobierz CSV",
    dziala: () => eksportujWizyty(t),
  });
  if (witrynaBezDziennika(t)) {
    return [...komunikatyZasobu(d), komunikat("info", "Brak dziennika dla tej witryny: Caddy nie zapisał dla niej żadnych żądań, więc nie ma wizyt do pokazania.")];
  }
  return [
    ...komunikatyZasobu(d),
    section({ key: "odw-wizyty", title: "Lista wizyt", subtitle: razem ? "Wizyt w filtrze: " + liczba(razem, 0) + ". Czas wizyty otwiera panel obok listy, strzałka rozwija strony wizyty." : null, actions: przyciskEksportu },
      eksport.blad ? komunikat("uwaga", eksport.blad) : null,
      eksport.wynik ? h("p", { klasa: "k-maly management-form-k-maly", rola: "status", klucz: "odw|csv|wynik" }, eksport.wynik) : null,
      detailLayout(tabelaWizyt("odw-wizyty", wierszeWizyt(wizyty), { etykieta: "Wizyty" }), wizyty.length ? panelWizyt("odw-wizyty", wizyty) : null),
      razem ? h("div", { klasa: "odwiedziny-strony", klucz: "odw|stronicowanie", "data-stronicowanie": "" },
        h("p", { klasa: "odwiedziny-strony-stan", "aria-live": "polite" }, "Wizyty " + od + "–" + (od + wizyty.length - 1) + " z " + razem),
        przycisk("Poprzednia", strona - 1, "odw|poprzednia", "odw-poprzednia"), przycisk("Następna", strona + 1, "odw|nastepna", "odw-nastepna")) : null),
    stopkaGeolokalizacji(),
  ];
}

/* Karta wizyty (#/odwiedziny/wizyty/<id>) */
export function widokWizytyOdwiedzin(t) {
  const naglowek = { tytul: "Wizyta", kicker: topicLabelOfRoute("visit"), h1: "Wizyta", tabs: false };
  const z = zasobWizyty(t.id);
  naglowek.refresh = () => z.reload();
  naglowek.freshness = resourceFreshness(z);
  const w = z.data && z.data.wizyta ? z.data.wizyta : null;
  if (w) {
    naglowek.h1 = [w.miasto_nazwa || "Wizyta", w.kraj_nazwa].filter(Boolean).join(", ");
    naglowek.tytul = "Wizyta · " + naglowek.h1;
    naglowek.plakietka = plakietkaRobotaWizyty(w);
    const blokada = dzialaniaBlokadyWizyty(w);
    naglowek.actions = { more: [
      ...odnosnikiWizyty(w).map((l) => (l.external ? { id: "visit-" + l.id, label: l.label, onclick: () => window.open(l.href, "_blank", "noopener,noreferrer") } : { id: "visit-" + l.id, label: l.label, href: l.href })),
      { id: "block-address", label: "Zablokuj adres", danger: true, disabled: !!blokada.powod, reason: blokada.powod, opis: blokada.opis, onclick: blokada.uruchom },
    ] };
  }
  naglowek.tresc = w ? [
    section({ key: "odw-fakty", title: "Szczegóły" }, factList({ key: "odw-wizyta-" + t.id, label: "Szczegóły wizyty", items: faktyWizyty(w) })),
    section({ key: "odw-sciezka", title: "Co oglądał" }, tabelaKrokow(w, "odw-sciezka-wizyty"),
      w.ucieto ? h("p", { klasa: "k-maly management-form-k-maly" }, "Pokazano początek wizyty: zapisujemy najwyżej 60 stron i 20 błędów z jednej wizyty.") : null),
    stopkaGeolokalizacji(),
  ] : (z.state === "error" && z.error && z.error.code === "nie-ma"
    ? [komunikat("info", "Szczegółów tej wizyty nie ma już w bazie: pełne dane wizyt są przechowywane przez 90 dni, potem zostają tylko zestawienia.")]
    : [resourceView(z, { key: "odw-wizyta", what: "szczegółów wizyty", height: 240, render: () => null })]);
  return naglowek;
}

/* Google */
function trescGoogle(d, t) {
  const stany = tablica(d.wlasciwosci).map((w) => ({
    id: w.wlasciwosc, label: w.wlasciwosc, mono: true,
    value: w.dostep && !w.blad ? "Dane do " + (w.do ? fDataKrotka.format(Date.parse(w.do + "T12:00:00Z")) : "—") : (w.dostep ? "Błąd pobierania" : "Brak dostępu"),
    state: w.dostep && !w.blad ? { level: "ok", text: "Dostępna" } : { level: "uwaga", text: w.dostep ? "Błąd" : "Brak dostępu" }, hint: w.dostep && !w.blad ? null : (w.blad || OPISY.odwiedziny.googleBrakDostepu),
  }));
  const razem = d.razem;
  const tabela = (id, tytul, naglowek, lista, mono) => {
    const wiersze = tablica(lista).map((p, i) => ({ id: i + "|" + p.klucz, p, nazwa: p.nazwa || p.klucz, klikniecia: p.klikniecia, wyswietlenia: p.wyswietlenia, ctr: p.ctr, pozycja: p.pozycja }));
    const pokazane = Math.min(wiersze.length, pokazaneOdwiedziny("google-" + id));
    const kol = (nazwa) => "google-" + id + "-" + nazwa;
    return section({ key: "odw-google-" + id, title: tytul },
      dataTable({
        key: "odw-google-" + id, label: tytul, rows: wiersze.slice(0, pokazane), rowLabel: (r) => r.nazwa, emptyText: "Brak danych w tym okresie.",
        columns: [
          { id: kol("nazwa"), label: naglowek, priority: 1, main: true, sortable: true, value: (r) => r.nazwa, render: (r) => (mono ? h("span", { klasa: "mono visits-mono" }, r.nazwa) : r.nazwa) },
          { id: kol("klikniecia"), label: "Kliknięcia", priority: 1, numeric: true, sortable: true, value: (r) => r.klikniecia, render: (r) => liczba(r.klikniecia, 0) },
          { id: kol("wyswietlenia"), label: "Wyświetlenia", priority: 2, numeric: true, sortable: true, value: (r) => r.wyswietlenia, render: (r) => liczba(r.wyswietlenia, 0) },
          { id: kol("ctr"), label: "CTR", priority: 3, numeric: true, sortable: true, value: (r) => r.ctr, render: (r) => procent(r.ctr * 100, 1) },
          { id: kol("pozycja"), label: "Pozycja", priority: 2, numeric: true, sortable: true, value: (r) => r.pozycja, render: (r) => (r.pozycja === null ? brakDanych() : liczba(r.pozycja, 1)) },
        ],
      }),
      wiersze.length > pokazane ? h("div", { klasa: "odwiedziny-wiecej", klucz: "odw|wiecej|google-" + id },
        h("p", { klasa: "odwiedziny-wiecej-stan", rola: "status" }, "Widoczne " + pokazane + " z " + wiersze.length),
        h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "odw-wiecej", "data-lista": "google-" + id, onclick: () => dolozOdwiedziny("google-" + id, wiersze.length) }, "Pokaż kolejne " + Math.min(POZYCJI_DOKLADANYCH, wiersze.length - pokazane))) : null);
  };
  return [
    ...(d.blad ? [komunikat("uwaga", zKropka(String(d.blad)))] : []),
    razem === null ? komunikat("info", "Nie ma jeszcze danych z Google dla tego okresu. Dane pojawiają się z opóźnieniem 2–3 dni.") : null,
    razem ? section({ key: "odw-google-wykres", title: "Kliknięcia w czasie" },
      wykresOdwiedzin({ krok: "dzien", punkty: tablica(d.szereg).map((p) => ({ t: p.dzien, ludzie: { wizyty: p.klikniecia, odslony: p.wyswietlenia }, roboty: { wizyty: 0, odslony: 0 } })) }, {
        klucz: "wykres|google", tytul: "Kliknięcia z Google", opis: OPISY.odwiedziny.googleWykres, wartosc: (p) => p.ludzie.wizyty,
        opisPunktu: (p) => ilosc(p.ludzie.wizyty, "kliknięcie", "kliknięcia", "kliknięć") + ", " + ilosc(p.ludzie.odslony, "wyświetlenie", "wyświetlenia", "wyświetleń") + ".",
        suma: liczba(razem.klikniecia, 0) + " kliknięć", opisSumy: OPISY.odwiedziny.googleWykresSuma, nazwaSlupkow: "Kliknięcia",
      })) : null,
    tabela("zapytania", "Wyszukiwane hasła", "Hasło", pobierz(d, "listy", "zapytanie"), false),
    dwieKolumny("google-strony-kraje",
      tabela("strony", "Strony w Google", "Strona", pobierz(d, "listy", "strona"), true),
      tabela("kraje", "Kraje", "Kraj", pobierz(d, "listy", "kraj"), false)),
    tabela("urzadzenia", "Urządzenia", "Urządzenie", pobierz(d, "listy", "urzadzenie"), false),
    stany.length ? section({ key: "odw-google-stan", title: "Właściwości w Search Console" }, factList({ key: "odw-google-wlasciwosci", label: "Właściwości w Search Console", items: stany })) : null,
  ];
}

function statystykiGoogle(d) {
  const r = d.razem;
  if (!r) return [];
  return [
    { etykieta: "Kliknięcia", wartosc: liczba(r.klikniecia, 0), opis: OPISY.odwiedziny.google.klikniecia },
    { etykieta: "Wyświetlenia", wartosc: liczba(r.wyswietlenia, 0), opis: OPISY.odwiedziny.google.wyswietlenia },
    { etykieta: "CTR", wartosc: r.wyswietlenia ? liczba(r.ctr * 100, 1) + "%" : null, opis: OPISY.odwiedziny.google.ctr },
    { etykieta: "Średnia pozycja", wartosc: r.pozycja === null ? null : liczba(r.pozycja, 1), opis: OPISY.odwiedziny.google.pozycja },
  ];
}

/* Widok */
function parametryFiltru(f, pola) {
  const wynik = {};
  for (const pole of pola) if (f[pole]) wynik[pole] = f[pole];
  return wynik;
}

export function widokOdwiedziny(t) {
  const f = t.filtr;
  const nazwy = { przeglad: "Odwiedziny", wizyty: "Wizyty", google: "Google" };
  const naglowek = {
    tytul: nazwy[t.podwidok], kicker: topicLabelOfRoute("visits"), h1: nazwy[t.podwidok], tabs: kartyOdwiedzin(t),
    akcjePasma: [sterowanieOdwiedzin(t)],
  };
  if (f.okres === "wlasny" && (!f.od || !f.do)) {
    naglowek.tresc = [pustyKomunikat("Wybierz datę początku i końca okresu.", "info")];
    return naglowek;
  }
  const witryny = witrynyOdwiedzin();
  let glowny;
  if (t.podwidok === "przeglad") {
    glowny = zasobOdwiedzin("przeglad", parametryFiltru(f, POLA_FILTRU.przeglad.filter((pole) => pole !== "sekcje")));
    const d = daneZasobu(glowny, "przeglad");
    const pokaz = d && !witrynaBezDziennika(t);
    naglowek.tresc = [
      ostrzezenieHistorii(witryny),
      pokaz ? metricsFacts("odwiedziny", "Odwiedziny w skrócie", statystykiPrzegladu(d), "odwiedziny-metryki") : null,
      trescZasobu(glowny, "przeglad", "statystyk", (dane) => trescPrzegladuOdwiedzin(dane, t)),
    ];
  } else if (t.podwidok === "wizyty") {
    glowny = zasobOdwiedzin("wizyty", { ...parametryFiltru(f, POLA_FILTRU.wizyty), na_stronie: String(WIERSZY_NA_STRONIE_WIZYT) });
    naglowek.tresc = [ostrzezenieHistorii(witryny), trescZasobu(glowny, "wizyty", "wizyt", (dane) => trescWizyt(dane, t))];
  } else {
    glowny = zasobOdwiedzin("google", parametryFiltru(f, POLA_FILTRU.google));
    const d = daneZasobu(glowny, "google");
    const dostepne = pobierz(witryny.data, "google", "dostepne");
    naglowek.tresc = dostepne === false
      ? [komunikat("info", "Połączenie z Google Search Console nie jest ustawione na tym serwerze.")]
      : [d ? metricsFacts("google", "Google w skrócie", statystykiGoogle(d), "odwiedziny-metryki") : null, trescZasobu(glowny, "google", "wyników z Google", (dane) => trescGoogle(dane, t))];
  }
  naglowek.refresh = () => glowny.reload();
  naglowek.freshness = resourceFreshness(glowny);
  return naglowek;
}
