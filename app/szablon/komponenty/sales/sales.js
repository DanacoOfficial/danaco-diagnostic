import { app } from "../../wspolne/stale.js";
import { h, s } from "../../wspolne/drzewo-dom.js";
import { zadanieJson } from "../../wspolne/komunikacja.js";
import { odswiezWidok, rysujWidok } from "../../wspolne/rysowanie-widoku.js";
import { rozbierzAdres } from "../../wspolne/trasy.js";
import { zapiszMiejscePozniej } from "../../wspolne/historia-przegladarki.js";
import { routeAddress } from "../../wspolne/route-registry.js";
import { bladPobierania, ladowanie } from "../../wspolne/elementy-config.js";
import { fDzien } from "../../wspolne/formatowanie.js";
import { blok } from "../blok/blok.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { plakietka } from "../plakietka/plakietka.js";
import { miernik } from "../miernik/miernik.js";
import { tabela, drugaLinia } from "../tabela/tabela.js";
import { dymek, pokazDymek, ukryjDymek } from "../dymek/dymek.js";
import { KOMUNIKATY_BLEDOW } from "../okno-naprawy/okno-naprawy.js";
import { wylogujLokalnie } from "../logowanie/logowanie.js";
import { przyciskCsv, zapiszPlikCsv } from "../odwiedziny/odwiedziny-adresy.js";
import { salesApiClient } from "./sales-api.js";
import {
  SALES_CSV_LIMIT, SALES_CSV_PAGE, SALES_EVENT_LABELS, SALES_EVENT_LEVELS, SALES_KINDS, SALES_LIST_PERIODS, SALES_PAGE_SIZES, SALES_PERIODS, SALES_PERIOD_NAMES, SALES_SORTS,
  SALES_STATUSES, SALES_STATUS_LEVELS, SALES_TAB_FIELDS, SALES_TAB_LABELS, SALES_TABS, SALES_TEST_MODE_TEXT,
  salesChartLabel, salesChartPointText, salesConversionText, salesChange, salesCount, salesMoney, salesPln, salesWhen, salesWhenFull, salesShareText,
  salesActiveFilters, salesApiParams, salesChart, salesCsvName, salesCsvRows, salesFilterFromQuery, salesFreshness, salesModeLabel, salesMrrTiles, salesOverviewPeriod, salesQuery,
  salesSourceLabel, salesSourceLevel, salesTabFromState, salesTiles,
} from "./sales-model.js";

/* ---------- Sprzedaż: karta „Sprzedaż” (Przegląd, Transakcje, Subskrypcje, Źródła) i strona „Analityka” ----------
   Pakiet na żądanie „sales”: moduły są sklejane w jeden skrypt, więc każda nazwa najwyższego poziomu ma przedrostek „sales”. Dane idą z `/api/sprzedaz/…`
   (odczyt Stripe tylko do odczytu wykonuje usługa na serwerze z kluczem); stan filtrów leży w adresie (`?okres=`, `?status=`, `?q=`, `?panel=`…). */
const SALES_MAX_AGE_MS = 60000;
const SALES_SEARCH_DELAY_MS = 450;

function salesResource() {
  return { key: null, data: null, error: null, loading: false, fetchedAt: 0, seq: 0 };
}

const salesState = {
  overview: salesResource(), list: salesResource(), subs: salesResource(), sources: salesResource(), conversion: salesResource(),
  csv: { running: false, message: "", error: "" }, typed: null,
};
let salesSearchTimer = 0;

function salesConnected() {
  return app.tryb === "na-zywo" && !!app.sesja && !!app.adres;
}

const salesClient = salesApiClient({
  request: (path, o) => zadanieJson(app.adres, path, { metoda: o.method, limit: o.timeoutMs }).then((r) => ({ network: r.siec, timeout: r.przerwane, status: r.status, data: r.dane })),
});

function salesIsSalesRoute() {
  return !!app.trasa && (app.trasa.widok === "sprzedaz" || app.trasa.widok === "analityka");
}

function salesRedraw() {
  if (salesIsSalesRoute()) odswiezWidok();
}

/* Pobranie zasobu: zmiana klucza (inny okres albo filtr) zaczyna nowe pobranie, a stare dane zostają na ekranie do czasu odpowiedzi; spóźniona odpowiedź na starszy klucz jest pomijana. */
async function salesLoad(resource, key, call, force) {
  if (!salesConnected()) return;
  const sameKey = resource.key === key;
  if (!force && sameKey && (resource.loading || (resource.fetchedAt && Date.now() - resource.fetchedAt < SALES_MAX_AGE_MS))) return;
  resource.seq += 1;
  const seq = resource.seq;
  resource.key = key;
  resource.loading = true;
  const result = await call();
  if (seq !== resource.seq) return;
  resource.loading = false;
  resource.fetchedAt = Date.now();
  if (result.ok) {
    resource.data = result.data;
    resource.error = null;
  } else {
    resource.error = result.error;
    if (result.error && result.error.code === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  }
  salesRedraw();
}

function salesCurrentFilter() {
  return salesFilterFromQuery(String(location.hash || "").split("?")[1] || "");
}

/* Zmiana filtra w adresie bez nowego wpisu historii (jak w Odwiedzinach); strona wraca do pierwszej, chyba że zmiana dotyczy samej strony. */
function salesSetFilter(change, keepPage) {
  const t = app.trasa;
  if (!t || !salesIsSalesRoute()) return;
  clearTimeout(salesSearchTimer);
  const filter = Object.assign(salesCurrentFilter(), change);
  if (!keepPage && !("strona" in change)) filter.strona = "1";
  const analytics = t.widok === "analityka";
  const tab = analytics ? null : salesTabFromState(t);
  const base = analytics ? routeAddress("analytics") : routeAddress("sales", {}, tab);
  history.replaceState(history.state, "", base + salesQuery(filter, analytics ? ["okres"] : SALES_TAB_FIELDS[tab]));
  app.trasa = rozbierzAdres(location.hash);
  zapiszMiejscePozniej();
  salesState.typed = null;
  rysujWidok({ nowaStrona: false });
}

function salesAddress(filter, fields, tab) {
  return routeAddress("sales", {}, tab) + salesQuery(filter, fields);
}

/* ---------- Wspólne klocki ---------- */
function salesSegment(options, current, label, onChange, key) {
  return h("div", { klasa: "sales-segment", rola: "group", "aria-label": label, klucz: "sprzedaz|segment|" + key },
    options.map(([value, text]) => h("button", {
      type: "button", klucz: "sprzedaz|" + key + "|" + value, "aria-pressed": String(current) === String(value) ? "true" : "false", onclick: () => onChange(String(value)),
    }, text)));
}

function salesSelect(id, label, options, value, onChange) {
  return h("label", { klasa: ["filtry-pole", value && "filtry-pole-aktywne"], klucz: "sprzedaz|pole|" + id },
    h("span", { klasa: "filtry-etykieta" }, label),
    h("select", { klasa: "filtry-lista", klucz: "sprzedaz|wybor|" + id, "aria-label": label, onchange: (e) => onChange(e.target.value) },
      options.map(([v, text]) => h("option", { value: String(v), selected: String(v) === String(value) ? true : null, klucz: "sprzedaz|opcja|" + id + "|" + v }, text))));
}

function salesModeBanner(data) {
  if (!data) return null;
  if (data.tryb === "test") return h("div", { klucz: "sprzedaz|tryb-testowy", klasa: "sales-tryb" }, plakietka("uwaga", "Tryb testowy", "Klucz Stripe jest kluczem trybu testowego."), komunikat("uwaga", SALES_TEST_MODE_TEXT));
  if (data.tryb === "mieszany") return komunikat("uwaga", "W danych są obiekty trybu testowego i produkcyjnego naraz. Sprawdź klucz Stripe w karcie Źródła.");
  return null;
}

function salesNotes(data) {
  if (!data) return [];
  const notes = [];
  if (data.blad_odswiezenia) notes.push(komunikat("uwaga", "Stripe nie odpowiedział: pokazuję ostatni zapamiętany odczyt. " + data.blad_odswiezenia));
  for (const text of data.ostrzezenia || []) notes.push(komunikat("info", text));
  return notes;
}

function salesKeyProblemLink(error) {
  return error && error.keyProblem
    ? h("a", { klasa: "link-strzalka", href: routeAddress("sales", {}, "zrodla"), opis: "Otwiera kartę Źródła z opisem, jaki klucz trzeba dodać." }, "Zobacz, co trzeba ustawić")
    : null;
}

/* Treść zasobu: dane (także poprzednie, gdy trwa nowe pobranie), błąd z przyciskiem ponowienia albo wskaźnik ładowania. */
function salesBody(resource, retry, build, key) {
  if (!salesConnected()) return [komunikat("info", "Sprzedaż jest dostępna, gdy strona ma połączenie z usługą diagnostyki.")];
  if (resource.data) return build(resource.data);
  if (resource.error) {
    return [h("div", { klucz: key + "|blad" }, komunikat("krytyczne", resource.error.text, h("div", { klasa: "sales-rzad" },
      h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", opis: "Pobiera dane jeszcze raz. Niczego nie zmienia.", onclick: retry }, "Spróbuj ponownie"), salesKeyProblemLink(resource.error))))];
  }
  return [ladowanie("Wczytuję dane sprzedaży…", key + "|ladowanie")];
}

function salesLink(text, address, description) {
  return h("a", { klasa: "tabela-nazwa-wiersza", href: address, tabindex: "-1", opis: description }, text);
}

/* ---------- Wykres przychodu ---------- */
function salesChartFigure(series, o) {
  const points = series.punkty || [];
  const geometry = salesChart(points, 600, 150);
  const n = geometry.n;
  const bars = geometry.bars.map((b) => s("rect", { class: "wykres-slupek", x: b.x, width: b.width, y: b.y, height: b.height }));
  const previous = geometry.previousLine ? s("polyline", { class: "wykres-linia wykres-linia-3", points: geometry.previousLine }) : null;
  const marker = s("line", { class: "wykres-znacznik", x1: 0, x2: 0, y1: 0, y2: 150, visibility: "hidden" });
  const show = (svg, i, pointerX) => {
    const mark = svg.querySelector("line.wykres-znacznik");
    const x = ((i + 0.5) * geometry.slot).toFixed(1);
    mark.setAttribute("x1", x);
    mark.setAttribute("x2", x);
    mark.setAttribute("visibility", "visible");
    pokazDymek(mark, salesChartPointText(points[i], series.krok), pointerX === undefined ? null : pointerX);
  };
  const total = points.reduce((sum, p) => sum + p.przychod, 0);
  const svg = s("svg", {
    viewBox: "0 0 600 150", preserveAspectRatio: "none", rola: "group", tabindex: "0", "data-wykres": "", "data-klucz": o.klucz,
    "aria-label": o.title + ": razem " + salesPln(total) + ". Strzałki przeglądają kolejne punkty.", "data-opis": o.description,
  }, geometry.grid.map((y) => s("line", { class: "wykres-siatka", x1: 0, x2: 600, y1: y, y2: y })), bars, previous, marker);
  svg.daneWykresu = { n, pokaz: show, ukryj: (el) => el.querySelector("line.wykres-znacznik").setAttribute("visibility", "hidden") };
  svg.onpointermove = (e) => {
    if (e.pointerType !== "mouse" || n < 1) return;
    const chart = e.currentTarget;
    const rect = chart.getBoundingClientRect();
    const i = Math.min(n - 1, Math.max(0, Math.floor(((e.clientX - rect.left) / rect.width) * n)));
    dymek.zFokusa = false;
    clearTimeout(dymek.czasUkryj);
    show(chart, i, e.clientX);
    app.ui.wykresy.set(o.klucz, i);
  };
  svg.onpointerleave = (e) => {
    if (e.pointerType !== "mouse") return;
    e.currentTarget.daneWykresu.ukryj(e.currentTarget);
    ukryjDymek();
  };
  svg.onkeydown = (e) => {
    if (n < 1) return;
    const current = app.ui.wykresy.has(o.klucz) ? app.ui.wykresy.get(o.klucz) : n;
    let next;
    if (e.key === "ArrowLeft") next = Math.max(0, Math.min(current, n) - 1);
    else if (e.key === "ArrowRight") next = Math.min(n - 1, current >= n ? n - 1 : current + 1);
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = n - 1;
    else return;
    e.preventDefault();
    app.ui.wykresy.set(o.klucz, next);
    dymek.zFokusa = true;
    show(e.currentTarget, next, null);
  };
  svg.onblur = (e) => {
    app.ui.wykresy.delete(o.klucz);
    e.currentTarget.daneWykresu.ukryj(e.currentTarget);
  };
  const legendPrevious = s("svg", { viewBox: "0 0 22 6", "aria-hidden": "true", focusable: "false" }, s("line", { class: "wykres-legenda-l3", x1: 0, x2: 22, y1: 3, y2: 3 }));
  return h("figure", { klasa: "wykres wykres-szeroki", klucz: o.klucz + "|figura", "data-klucz": o.klucz + "|figura" },
    h("figcaption", { klasa: "wykres-tytul" }, h("span", { klasa: "k-etykieta" }, o.title), h("span", { klasa: "wykres-teraz", opis: "Przychód brutto po zwrotach w całym okresie." }, salesPln(total))),
    svg,
    h("div", { klasa: "wykres-os" }, h("span", null, n ? salesChartLabel(points[0], series.krok) : "—"), h("span", null, n ? salesChartLabel(points[n - 1], series.krok) : "—")),
    h("div", { klasa: "wykres-legenda" }, h("span", null, h("i", { klasa: "sales-probka-slupek" }), "Przychód po zwrotach"), geometry.previousLine ? h("span", null, legendPrevious, "Poprzedni okres") : null));
}

/* ---------- Przegląd ---------- */
function salesBreakdownTable(id, title, rows, nameHeader, periodFilter, linkField) {
  const columns = [
    { id: "nazwa", naglowek: nameHeader, glowna: true, priorytet: 1 },
    { id: "przychod", naglowek: "Przychód", liczba: true, priorytet: 1 },
    { id: "udzial", naglowek: "Udział", liczba: true, priorytet: 2 },
    { id: "transakcje", naglowek: "Transakcje", liczba: true, priorytet: 2 },
    { id: "nieudane", naglowek: "Nieudane", liczba: true, priorytet: 3 },
  ];
  const body = rows.map((w) => ({
    klucz: w.id,
    komorki: {
      nazwa: linkField ? salesLink(w.nazwa, salesAddress(Object.assign({}, periodFilter, { [linkField]: w.id }), SALES_TAB_FIELDS.transakcje, "transakcje"), "Otwiera listę transakcji z tym filtrem.") : w.nazwa,
      przychod: salesPln(w.przychod),
      udzial: h("span", { klasa: "sales-udzial" }, salesShareText(w.udzial), miernik({ wartosc: w.udzial, maks: 100, poziom: "info", etykieta: "Udział " + salesShareText(w.udzial) })),
      transakcje: salesCount(w.transakcje), nieudane: salesCount(w.nieudane),
    },
  }));
  return blok({ klucz: "sprzedaz-" + id, tytul: title, klasaTytulu: "k-tytul-karty" },
    tabela({ id: "tabela-sprzedaz-" + id, rejestr: "sprzedaz", etykieta: title, kolumny: columns, wiersze: body, pusty: "Brak sprzedaży w tym okresie.", zaznaczanie: false }));
}

function salesOverviewContent(data, filter) {
  // Etykiety dotyczą okresu zestawienia na ekranie; po zmianie okresu do czasu nowej odpowiedzi stoi poprzednie zestawienie.
  const period = data.okres;
  const periodData = data.okresy[period];
  const fresh = Object.assign(salesFilterFromQuery(""), { okres: period });
  return [
    salesModeBanner(data),
    ...salesNotes(data),
    blok({ klucz: "sprzedaz-wykres", tytul: "Przychód w czasie", klasaTytulu: "k-tytul-karty", podtytul: "Okres: " + SALES_PERIOD_NAMES[period] + ", od " + salesWhenFull(Date.parse(periodData.od) / 1000).slice(0, 10) + ". Kwoty brutto w złotych." },
      salesChartFigure(data.szereg, { klucz: "wykres|sprzedaz", title: "Przychód" + (period === "dzis" ? " (godzinami)" : " (dniami)"), description: "Słupki: przychód brutto po zwrotach. Linia kropkowana: poprzedni okres o tej samej długości." })),
    h("div", { klasa: "dwie-kolumny", klucz: "sprzedaz|kolumny|platformy-produkty" },
      salesBreakdownTable("platformy", "Platformy", data.wg_platform, "Platforma", fresh, "platforma"),
      salesBreakdownTable("produkty", "Produkty", data.wg_produktu, "Produkt", fresh, "produkt")),
    h("details", { klasa: "sales-jak-liczymy", klucz: "sprzedaz|jak-liczymy" },
      h("summary", { opis: "Opis zasad liczenia przychodu, kursów i porównania okresów." }, "Jak liczymy"),
      h("ul", null,
        h("li", null, "Przychód: udane płatności ze Stripe (konto wspólne dla e-kancelaria.app, Danaco Lex i Danaco Nexus) minus zwroty wykonane w okresie; kwoty brutto, z VAT."),
        h("li", null, "Waluty obce: kurs średni NBP (tabela A) z ostatniego dnia z notowaniem przed datą płatności. Płatność bez kursu jest policzona w transakcjach, ale nie w kwocie."),
        h("li", null, "Porównanie: ten sam odcinek poprzedniego okresu (dziś do tej samej godziny co wczoraj, miesiąc do tego samego dnia poprzedniego miesiąca)."),
        h("li", null, "Platformę rozpoznają metadane płatności i klienta w Stripe oraz nazwa produktu; reguły są w karcie Źródła."))),
  ];
}

function salesOverviewControls(filter) {
  return h("div", { klasa: "sales-sterowanie", klucz: "sprzedaz|sterowanie" },
    salesSegment(SALES_PERIODS, salesOverviewPeriod(filter), "Okres", (value) => salesSetFilter({ okres: value }), "okres"));
}

function salesOverviewView(filter) {
  const period = salesOverviewPeriod(filter);
  const resource = salesState.overview;
  const load = (force) => salesLoad(resource, period, () => salesClient.overview(period, force), force);
  load(false);
  const data = resource.data;
  return {
    reload: () => load(true), data,
    statystyki: data ? salesTiles(data.okresy[data.okres], data.mrr) : [],
    akcjePasma: [salesOverviewControls(filter)],
    tresc: salesBody(resource, () => load(true), (d) => salesOverviewContent(d, filter), "sprzedaz|przeglad"),
  };
}

/* ---------- Transakcje ---------- */
function salesTransactionColumns() {
  return [
    { id: "czas", naglowek: "Czas", glowna: true, priorytet: 1 },
    { id: "produkt", naglowek: "Produkt", priorytet: 1 },
    { id: "platforma", naglowek: "Platforma", priorytet: 2 },
    { id: "klient", naglowek: "Klient", priorytet: 3 },
    { id: "status", naglowek: "Status", priorytet: 1 },
    { id: "kwota", naglowek: "Kwota", liczba: true, priorytet: 1 },
  ];
}

function salesAmountCell(t) {
  const foreign = t.waluta !== "PLN";
  return h("span", { klasa: "sales-kwota" }, t.kwota_pln === null ? salesMoney(t.kwota, t.waluta) : salesPln(t.kwota_pln),
    foreign ? drugaLinia(salesMoney(t.kwota, t.waluta) + (t.kwota_pln === null ? " — brak kursu NBP" : " po " + String(t.kurs).replace(".", ",")), false) : null,
    t.zwrocono ? drugaLinia("zwrot " + salesMoney(t.zwrocono, t.waluta), false) : null);
}

function salesTransactionRows(list, filter) {
  return list.transakcje.map((t) => ({
    klucz: t.id,
    klasa: filter.panel === t.id ? "sales-wiersz-wybrany" : null,
    komorki: {
      czas: salesLink(salesWhen(t.ts), salesAddress(Object.assign({}, filter, { panel: t.id }), SALES_TAB_FIELDS.transakcje, "transakcje"), "Pokazuje szczegóły tej transakcji nad listą."),
      produkt: h("span", null, t.produkt, drugaLinia(t.rodzaj === "subskrypcja" ? "subskrypcja" : "jednorazowa", false)),
      platforma: t.platforma_nazwa,
      klient: h("span", { klasa: "mono tabela-mono" }, t.klient),
      status: h("span", null, plakietka(SALES_STATUS_LEVELS[t.status] || "neutralna", t.status_nazwa), t.blad ? drugaLinia(t.blad, false) : null),
      kwota: salesAmountCell(t),
    },
  }));
}

function salesTransactionPanel(list, filter) {
  if (!filter.panel) return null;
  const found = list.transakcje.find((t) => t.id === filter.panel);
  const closeAddress = salesAddress(Object.assign({}, filter, { panel: "" }), SALES_TAB_FIELDS.transakcje, "transakcje");
  const close = h("a", { klasa: "link-strzalka", href: closeAddress, opis: "Zamyka szczegóły." }, "Zamknij");
  if (!found) return blok({ klucz: "sprzedaz-panel", tytul: "Transakcja", klasaTytulu: "k-tytul-karty", akcja: close }, pustyKomunikat("Tej transakcji nie ma na bieżącej stronie wyników. Zmień filtr albo stronę.", "info"));
  const facts = [
    ["Identyfikator Stripe", found.id], ["Czas", salesWhenFull(found.ts)], ["Status", found.status_nazwa + (found.blad ? " — " + found.blad : "")],
    ["Produkt", found.produkt], ["Platforma", found.platforma_nazwa], ["Rodzaj", found.rodzaj === "subskrypcja" ? "subskrypcja" + (found.powod ? " (" + found.powod.replace("subscription_", "") + ")" : "") : "płatność jednorazowa"],
    ["Kwota", salesMoney(found.kwota, found.waluta)], ["Kwota w złotych", found.kwota_pln === null ? "brak kursu NBP" : salesPln(found.kwota_pln) + (found.kurs ? " (kurs " + String(found.kurs).replace(".", ",") + ")" : "")],
    ["Zwrócono", found.zwrocono ? salesMoney(found.zwrocono, found.waluta) : "nic"], ["Klient", found.klient], ["Tryb", found.tryb === "test" ? "testowy" : "produkcyjny"],
  ];
  return blok({ klucz: "sprzedaz-panel", tytul: "Transakcja " + found.id, klasaTytulu: "k-tytul-karty", akcja: close },
    h("dl", { klasa: "sales-fakty", klucz: "sprzedaz|panel|fakty" }, facts.map(([name, value]) => [h("dt", null, name), h("dd", null, value)])));
}

function salesFilterBar(filter, list) {
  const platformOptions = [["", "Wszystkie"]].concat((list.platformy || []).map((p) => [p.id, p.nazwa]));
  const productOptions = [["", "Wszystkie"]].concat((list.produkty || []).map((name) => [name, name]));
  const active = salesActiveFilters(filter, list.platformy);
  const typed = salesState.typed !== null ? salesState.typed : filter.q;
  return h("div", { klasa: "filtry sales-filtry", klucz: "sprzedaz|filtry", rola: "search", "aria-label": "Filtry transakcji" },
    h("div", { klasa: "filtry-pasek", klucz: "sprzedaz|pasek" },
      h("div", { klasa: "pole-szukaj-opakowanie filtry-szukaj", klucz: "sprzedaz|szukaj-opak" },
        h("input", {
          type: "search", klasa: "pole-szukaj", klucz: "sprzedaz|szukaj", placeholder: "Szukaj: produkt, klient, identyfikator", "aria-label": "Szukaj transakcji", wartosc: typed, autocomplete: "off",
          oninput: (e) => {
            salesState.typed = e.target.value;
            clearTimeout(salesSearchTimer);
            salesSearchTimer = setTimeout(() => salesSetFilter({ q: e.target.value.trim() }), SALES_SEARCH_DELAY_MS);
          },
        })),
      salesSelect("okres", "Okres", SALES_LIST_PERIODS, filter.okres, (v) => salesSetFilter({ okres: v })),
      salesSelect("platforma", "Platforma", platformOptions, filter.platforma, (v) => salesSetFilter({ platforma: v })),
      salesSelect("status", "Status", SALES_STATUSES, filter.status, (v) => salesSetFilter({ status: v })),
      salesSelect("rodzaj", "Rodzaj", SALES_KINDS, filter.rodzaj, (v) => salesSetFilter({ rodzaj: v })),
      salesSelect("produkt", "Produkt", productOptions, filter.produkt, (v) => salesSetFilter({ produkt: v })),
      salesSelect("sortuj", "Sortowanie", SALES_SORTS, filter.sortuj, (v) => salesSetFilter({ sortuj: v })),
      active.length ? h("button", { type: "button", klasa: "filtry-wyczysc", klucz: "sprzedaz|wyczysc", opis: "Usuwa filtry listy, zostawia okres i sortowanie.", onclick: () => salesSetFilter({ platforma: "", status: "", rodzaj: "", produkt: "", q: "" }) }, "Wyczyść") : null),
    active.length ? h("div", { klasa: "filtry-aktywne", klucz: "sprzedaz|aktywne", "aria-label": "Aktywne filtry" }, active.map((a) => h("span", { klasa: "filtry-znacznik", klucz: "sprzedaz|z|" + a.field },
      h("span", null, a.text),
      h("button", { type: "button", klasa: "filtry-znacznik-usun", "aria-label": "Usuń filtr: " + a.text, opis: "Usuwa ten filtr; pozostałe zostają.", onclick: () => salesSetFilter({ [a.field]: "" }) }, "×")))) : null);
}

async function salesExportCsv(filter) {
  const state = salesState.csv;
  if (state.running || !salesConnected()) return;
  Object.assign(state, { running: true, message: "", error: "" });
  salesRedraw();
  const rows = [];
  let total = 0;
  let page = 1;
  while (rows.length < Math.min(total || 1, SALES_CSV_LIMIT)) {
    const result = await salesClient.transactions(Object.assign(salesApiParams(filter), { strona: String(page), na_stronie: String(SALES_CSV_PAGE) }), false);
    if (!result.ok) {
      state.error = "Nie udało się pobrać pełnej listy, więc plik nie powstał. " + result.error.text;
      break;
    }
    total = result.data.razem;
    if (!result.data.transakcje.length) break;
    rows.push(...result.data.transakcje);
    page += 1;
  }
  state.running = false;
  if (!state.error) {
    zapiszPlikCsv(salesCsvName(filter, fDzien.format(Date.now())), salesCsvRows(rows));
    state.message = "Pobrano plik z transakcjami. Wierszy w pliku: " + salesCount(rows.length) + (total > rows.length ? " (z " + salesCount(total) + ", najstarsze pominięto)" : "") + ".";
  }
  salesRedraw();
}

function salesTransactionsContent(list, filter) {
  const page = Number(list.strona) || 1;
  const pages = Math.max(1, Math.ceil(list.razem / list.na_stronie));
  const from = list.razem ? (page - 1) * list.na_stronie + 1 : 0;
  const to = from + list.transakcje.length - 1;
  const pageButton = (text, target, key) => h("button", {
    type: "button", klasa: "przycisk tabela-przycisk przycisk-obrys przycisk-maly", klucz: key, disabled: target < 1 || target > pages ? true : null,
    onclick: () => { salesSetFilter({ strona: String(target) }, true); window.scrollTo(0, 0); },
  }, text);
  const csv = salesState.csv;
  const exportButton = przyciskCsv({
    klucz: "sprzedaz|csv", opis: "Pobiera wszystkie transakcje spełniające filtry (najwyżej " + salesCount(SALES_CSV_LIMIT) + "), kwoty w złotych, bez danych osobowych klienta.",
    wylaczony: csv.running || !list.razem, tekst: csv.running ? "Przygotowuję plik…" : "Pobierz CSV", dziala: () => salesExportCsv(filter),
  });
  return [
    salesModeBanner(list),
    ...salesNotes(list),
    salesFilterBar(filter, list),
    salesTransactionPanel(list, filter),
    blok({ klucz: "sprzedaz-lista", tytul: "Lista transakcji", klasaTytulu: "k-tytul-karty", akcja: exportButton,
      podtytul: list.razem ? "W filtrze: " + salesCount(list.razem) + ", udanych " + salesCount(list.udane) + " na " + salesPln(list.suma_pln) + (list.bez_kursu ? " (bez " + salesCount(list.bez_kursu) + " płatności bez kursu NBP)" : "") + "." : null },
    csv.error ? komunikat("uwaga", csv.error) : null,
    csv.message ? h("p", { klasa: "k-maly", rola: "status", klucz: "sprzedaz|csv|wynik" }, csv.message) : null,
    tabela({ id: "tabela-sprzedaz-transakcje", rejestr: "sprzedaz", etykieta: "Transakcje", kolumny: salesTransactionColumns(), wiersze: salesTransactionRows(list, filter), pusty: "Brak transakcji dla tych filtrów.", zaznaczanie: false }),
    list.razem ? h("div", { klasa: "lista-stopniowa-wiecej", klucz: "sprzedaz|stronicowanie" },
      h("p", { klasa: "lista-stopniowa-stan", "aria-live": "polite" }, "Transakcje " + from + "–" + to + " z " + list.razem),
      pageButton("Poprzednia", page - 1, "sprzedaz|poprzednia"), pageButton("Następna", page + 1, "sprzedaz|nastepna"),
      salesSelect("na_stronie", "Na stronie", SALES_PAGE_SIZES.map((n) => [n, String(n)]), String(list.na_stronie), (v) => salesSetFilter({ na_stronie: v }))) : null),
  ];
}

function salesTransactionsView(filter) {
  const resource = salesState.list;
  const params = salesApiParams(filter);
  const key = JSON.stringify(params);
  const load = (force) => salesLoad(resource, key, () => salesClient.transactions(params, force), force);
  load(false);
  return {
    reload: () => load(true), data: resource.data,
    akcjePasma: [],
    tresc: salesBody(resource, () => load(true), (d) => salesTransactionsContent(d, filter), "sprzedaz|transakcje"),
  };
}

/* ---------- Subskrypcje ---------- */
function salesEventRows(events) {
  return events.map((e) => ({
    klucz: e.id,
    komorki: {
      zdarzenie: plakietka(SALES_EVENT_LEVELS[e.rodzaj] || "neutralna", SALES_EVENT_LABELS[e.rodzaj] || e.rodzaj),
      czas: salesWhen(e.ts), produkt: e.produkt, platforma: e.platforma_nazwa, klient: h("span", { klasa: "mono tabela-mono" }, e.klient),
      kwota: e.kwota_pln === null || e.kwota_pln === undefined ? null : salesPln(e.kwota_pln) + (e.rodzaj === "odnowiona" ? "" : " / mies."),
    },
  }));
}

function salesMrrTable(id, title, rows, nameHeader, namer) {
  const columns = [
    { id: "nazwa", naglowek: nameHeader, glowna: true, priorytet: 1 },
    { id: "mrr", naglowek: "MRR", liczba: true, priorytet: 1 },
    { id: "subskrypcje", naglowek: "Subskrypcje", liczba: true, priorytet: 2 },
  ];
  return blok({ klucz: "sprzedaz-" + id, tytul: title, klasaTytulu: "k-tytul-karty" },
    tabela({
      id: "tabela-sprzedaz-" + id, rejestr: "sprzedaz", etykieta: title, kolumny: columns, zaznaczanie: false, pusty: "Brak aktywnych subskrypcji.",
      wiersze: rows.map((w) => ({ klucz: w.id, komorki: { nazwa: namer(w), mrr: salesPln(w.mrr), subskrypcje: salesCount(w.subskrypcje) } })),
    }));
}

function salesSubscriptionsContent(subs, filter) {
  const events = subs.zdarzenia || [];
  const columns = [
    { id: "zdarzenie", naglowek: "Zdarzenie", glowna: true, priorytet: 1 },
    { id: "czas", naglowek: "Czas", priorytet: 1 },
    { id: "produkt", naglowek: "Produkt", priorytet: 1 },
    { id: "platforma", naglowek: "Platforma", priorytet: 2 },
    { id: "klient", naglowek: "Klient", priorytet: 3 },
    { id: "kwota", naglowek: "Kwota", liczba: true, priorytet: 2 },
  ];
  return [
    salesModeBanner(subs),
    ...salesNotes(subs),
    h("div", { klasa: "dwie-kolumny", klucz: "sprzedaz|kolumny|mrr" },
      salesMrrTable("mrr-platformy", "MRR według platform", subs.mrr.wg_platform, "Platforma", (w) => w.nazwa),
      salesMrrTable("mrr-produkty", "MRR według produktów", subs.mrr.wg_produktu, "Produkt", (w) => w.nazwa)),
    subs.mrr.pominiete ? komunikat("info", salesCount(subs.mrr.pominiete) + " aktywnych subskrypcji ma cenę stopniowaną lub mierzoną, więc nie wchodzi do MRR.") : null,
    blok({ klucz: "sprzedaz-zdarzenia", tytul: "Zdarzenia subskrypcji", klasaTytulu: "k-tytul-karty", podtytul: "Okres: " + SALES_PERIOD_NAMES[subs.okres || salesOverviewPeriod(filter)] + ". Nowe, odnowione i anulowane, najnowsze pierwsze." },
      tabela({ id: "tabela-sprzedaz-zdarzenia", rejestr: "sprzedaz", etykieta: "Zdarzenia subskrypcji", kolumny: columns, wiersze: salesEventRows(events), pusty: "Brak zdarzeń subskrypcji w tym okresie.", zaznaczanie: false })),
  ];
}

function salesSubscriptionsView(filter) {
  const period = salesOverviewPeriod(filter);
  const resource = salesState.subs;
  const overview = salesState.overview;
  const load = (force) => {
    salesLoad(resource, period, () => salesClient.subscriptions(period, force), force);
    salesLoad(overview, period, () => salesClient.overview(period, false), false);
  };
  load(false);
  const data = resource.data;
  return {
    reload: () => load(true), data,
    statystyki: data ? salesMrrTiles(data.mrr, overview.data ? overview.data.okresy[period] : null) : [],
    akcjePasma: [salesOverviewControls(filter)],
    tresc: salesBody(resource, () => load(true), (d) => salesSubscriptionsContent(d, filter), "sprzedaz|subskrypcje"),
  };
}

/* ---------- Źródła ---------- */
function salesSourceCard(source) {
  const facts = [];
  if (source.id === "stripe") {
    facts.push(["Serwer z kluczem", source.serwer || "—"], ["Plik klucza", source.plik_klucza || "—"]);
    facts.push(["Klucz", source.klucz_ograniczony === true ? "ograniczony, tylko do odczytu" : (source.klucz_ograniczony === false ? "pełny; kod wysyła tylko GET z listy ścieżek" : "brak")]);
    facts.push(["Tryb", source.tryb ? salesModeLabel(source.tryb) : "—"]);
    if (source.swiezosc && source.swiezosc.pobrano) facts.push(["Ostatni odczyt", salesWhenFull(source.swiezosc.pobrano)]);
    if (source.oplat !== undefined && source.oplat !== null) facts.push(["W pamięci", salesCount(source.oplat) + " płatności, " + salesCount(source.subskrypcji) + " subskrypcji, " + salesCount(source.okno_dni) + " dni wstecz"]);
  }
  if (source.liczby) facts.push(["Liczby (wszystkie okresy)", Object.entries(source.liczby).map(([k, v]) => k + ": " + salesCount(v)).join(", ")]);
  return blok({ klucz: "zrodlo-" + source.id, tytul: source.nazwa, klasaTytulu: "k-tytul-karty", podtytul: source.rodzaj,
    akcja: plakietka(salesSourceLevel(source.stan), salesSourceLabel(source.stan)) },
  h("p", { klucz: "zrodlo|opis|" + source.id }, source.opis),
  facts.length ? h("dl", { klasa: "sales-fakty", klucz: "zrodlo|fakty|" + source.id }, facts.map(([name, value]) => [h("dt", null, name), h("dd", null, value)])) : null,
  source.decyzja ? komunikat("info", "Decyzja do podjęcia: " + source.decyzja) : null);
}

function salesPlatformRules(data) {
  const columns = [
    { id: "nazwa", naglowek: "Platforma", glowna: true, priorytet: 1 },
    { id: "hosty", naglowek: "Witryny", priorytet: 2 },
    { id: "znaczniki", naglowek: "Metadane Stripe", priorytet: 3 },
    { id: "slowa", naglowek: "Słowa w nazwie produktu", priorytet: 3 },
  ];
  return blok({ klucz: "sprzedaz-reguly", tytul: "Rozpoznanie platformy", klasaTytulu: "k-tytul-karty", podtytul: "Płatność trafia do pierwszej platformy, której znacznik pasuje; reszta to „Inne”. Reguły zmienia ustawienie sprzedaz.platformy." },
    tabela({
      id: "tabela-sprzedaz-reguly", rejestr: "sprzedaz", etykieta: "Rozpoznanie platformy", kolumny: columns, zaznaczanie: false, pusty: "Brak platform.",
      wiersze: (data.platformy || []).map((p) => ({ klucz: p.id, komorki: { nazwa: p.nazwa, hosty: p.hosty.join(", ") || "—", znaczniki: p.znaczniki.map(([k, v]) => k + (v === "*" ? "" : "=" + v)).join(", ") || "—", slowa: p.slowa.join(", ") || "—" } })),
    }));
}

function salesSourcesView() {
  const resource = salesState.sources;
  const load = (force) => salesLoad(resource, "zrodla", () => salesClient.sources(), force);
  load(false);
  return {
    reload: () => load(true), data: resource.data,
    tresc: salesBody(resource, () => load(true), (d) => [
      ...(d.zrodla.find((z) => z.id === "stripe") && d.zrodla.find((z) => z.id === "stripe").tryb === "test" ? [komunikat("uwaga", SALES_TEST_MODE_TEXT)] : []),
      ...d.zrodla.map(salesSourceCard),
      salesPlatformRules(d),
      blok({ klucz: "sprzedaz-zasady", tytul: "Zasady", klasaTytulu: "k-tytul-karty" }, h("ul", { klasa: "sales-lista" }, (d.zasady || []).map((z) => h("li", null, z)))),
    ], "sprzedaz|zrodla"),
  };
}

/* ---------- Widok karty ---------- */
const SALES_TAB_VIEWS = { przeglad: salesOverviewView, transakcje: salesTransactionsView, subskrypcje: salesSubscriptionsView, zrodla: () => salesSourcesView() };

export function salesView(t) {
  const tab = salesTabFromState(t);
  const filter = salesCurrentFilter();
  const base = {
    tytul: "Sprzedaż · " + SALES_TAB_LABELS[tab], kicker: "Statystyki", h1: "Sprzedaż",
    lead: "Przychód, transakcje i subskrypcje wszystkich platform firmy ze Stripe: kwoty brutto w złotych, klient zamaskowany.",
  };
  if (!salesConnected()) return Object.assign(base, { tresc: [komunikat("info", "Sprzedaż jest dostępna, gdy strona ma połączenie z usługą diagnostyki.")] });
  const content = SALES_TAB_VIEWS[tab](filter);
  return Object.assign(base, {
    refresh: content.reload, freshness: salesFreshness(content.data, salesConnected()),
    statystyki: content.statystyki || null, akcjePasma: content.akcjePasma || [],
    tresc: [h("div", { klasa: "sales-tresc", klucz: "sprzedaz|tresc|" + tab }, content.tresc)],
  });
}

/* ---------- Analityka: odwiedziny → płatności ---------- */
const SALES_ANALYTICS_LINKS = [
  { id: "odwiedziny", nazwa: "Odwiedziny", opis: "Ilu gości i skąd przychodzą.", adres: "#/odwiedziny" },
  { id: "wizyty", nazwa: "Wizyty", opis: "Pojedyncze wizyty i eksport.", adres: "#/odwiedziny/wizyty" },
  { id: "google", nazwa: "Google", opis: "Wyniki wyszukiwania Google.", adres: "#/odwiedziny/google" },
  { id: "sprzedaz", nazwa: "Sprzedaż", opis: "Przychód, transakcje, subskrypcje.", adres: "#/sprzedaz" },
];

function salesAnalyticsTabs() {
  return {
    label: "Statystyki witryn i sprzedaży", active: "analityka",
    items: [{ id: "analityka", label: "Analityka", address: routeAddress("analytics") }].concat(SALES_ANALYTICS_LINKS.map((l) => ({ id: l.id, label: l.nazwa, address: l.adres }))),
  };
}

function salesConversionTable(data) {
  const columns = [
    { id: "nazwa", naglowek: "Platforma", glowna: true, priorytet: 1 },
    { id: "odwiedziny", naglowek: "Odwiedziny", liczba: true, priorytet: 1 },
    { id: "nowe", naglowek: "Nowe płatności", liczba: true, priorytet: 1 },
    { id: "konwersja", naglowek: "Konwersja", liczba: true, priorytet: 1 },
    { id: "przychod", naglowek: "Przychód", liczba: true, priorytet: 2 },
    { id: "na_wizyte", naglowek: "Przychód na odwiedziny", liczba: true, priorytet: 3 },
    { id: "odnowienia", naglowek: "Odnowienia", liczba: true, priorytet: 3 },
  ];
  const rows = data.platformy.map((p) => ({
    klucz: p.id,
    komorki: {
      nazwa: h("span", null, p.nazwa, drugaLinia(p.hosty.join(", "), false)),
      odwiedziny: p.odwiedziny === null ? null : salesCount(p.odwiedziny),
      nowe: p.nowe_zakupy === null ? null : salesCount(p.nowe_zakupy),
      konwersja: p.konwersja_proc === null ? null : h("span", null, salesConversionText(p), p.malo_odwiedzin ? drugaLinia("mało odwiedzin", false) : null),
      przychod: p.przychod === null ? null : salesPln(p.przychod),
      na_wizyte: p.przychod_na_odwiedziny === null ? null : salesPln(p.przychod_na_odwiedziny),
      odnowienia: p.transakcje === null ? null : salesCount(p.odnowione),
    },
  }));
  return blok({ klucz: "analityka-konwersja", tytul: "Konwersja: odwiedziny → płatności", klasaTytulu: "k-tytul-karty", podtytul: data.objasnienie },
    tabela({ id: "tabela-analityka-konwersja", rejestr: "analityka", etykieta: "Konwersja na platformach", kolumny: columns, wiersze: rows, pusty: "Brak platform.", zaznaczanie: false }));
}

function salesAnalyticsLinks() {
  return blok({ klucz: "analityka-odnosniki", tytul: "Statystyki witryn", klasaTytulu: "k-tytul-karty" },
    h("ul", { klasa: "sales-karty-linkow", klucz: "analityka|odnosniki" }, SALES_ANALYTICS_LINKS.map((l) => h("li", { klucz: "analityka|link|" + l.id },
      h("a", { klasa: "sales-karta-linku", href: l.adres, opis: l.opis }, h("span", { klasa: "sales-karta-nazwa" }, l.nazwa), h("span", { klasa: "k-maly" }, l.opis))))));
}

export function analyticsView(t) {
  const filter = salesCurrentFilter();
  const period = salesOverviewPeriod(filter);
  const base = {
    tytul: "Analityka", kicker: "Statystyki", h1: "Analityka", lead: "Odwiedziny, wizyty i wyniki w Google razem ze sprzedażą: ile odwiedzin kończy się płatnością na każdej platformie.",
    tabs: salesAnalyticsTabs(),
  };
  if (!salesConnected()) return Object.assign(base, { tresc: [komunikat("info", "Analityka jest dostępna, gdy strona ma połączenie z usługą diagnostyki."), salesAnalyticsLinks()] });
  const resource = salesState.conversion;
  const load = (force) => salesLoad(resource, period, () => salesClient.conversion(period, force), force);
  load(false);
  const data = resource.data;
  const controls = h("div", { klasa: "sales-sterowanie", klucz: "analityka|sterowanie" }, salesSegment(SALES_PERIODS, period, "Okres", (value) => salesSetFilter({ okres: value }), "analityka-okres"));
  const body = data
    ? [salesModeBanner(data), ...(data.uwagi || []).map((u) => komunikat("info", u)), salesConversionTable(data)]
    : (resource.error ? [komunikat("info", resource.error.text, h("div", { klasa: "sales-rzad" }, salesKeyProblemLink(resource.error)))] : [ladowanie("Wczytuję odwiedziny i sprzedaż…", "analityka|ladowanie")]);
  return Object.assign(base, {
    refresh: () => load(true), freshness: salesFreshness(data, salesConnected()), akcjePasma: [controls],
    tresc: [h("div", { klasa: "sales-tresc", klucz: "analityka|tresc" }, body, salesAnalyticsLinks())],
  });
}
