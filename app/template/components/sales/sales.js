// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { h, s } from "../../common/dom-tree.js";
import { zadanieJson } from "../../common/communication.js";
import { odswiezWidok, rysujWidok } from "../../common/view-rendering.js";
import { rozbierzAdres } from "../../common/routes.js";
import { zapiszMiejscePozniej } from "../../common/browser-history.js";
import { routeAddress, topicLabelOfRoute } from "../../common/route-registry.js";
import { fDzien } from "../../common/formatting.js";
import { resourceFreshness } from "../../common/resource-model.js";
import { komunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { miernik } from "../gauge/gauge.js";
import { section } from "../section/section.js";
import { resourceView } from "../resource-state/resource-state.js";
import { factList } from "../fact-list/fact-list.js";
import { dataTable } from "../data-table/data-table.js";
import { detailLayout, detailPanel, openDetailPanel } from "../detail-panel/detail-panel.js";
import { dymek, pokazDymek, ukryjDymek } from "../tooltip/tooltip.js";
import { KOMUNIKATY_BLEDOW } from "../repair-window/repair-window.js";
import { wylogujLokalnie } from "../login/login.js";
import { przyciskCsv, zapiszPlikCsv } from "../visits/visits-addresses.js";
import { keyedResource, metricsFacts } from "../visits/visits-resources.js";
import { serviceConnected } from "../../common/service-connection.js";
import { salesApiClient } from "./sales-api.js";
import {
  SALES_CSV_LIMIT, SALES_CSV_PAGE, SALES_EVENT_LABELS, SALES_EVENT_LEVELS, SALES_KINDS, SALES_LIST_PERIODS, SALES_PAGE_SIZES, SALES_PERIODS, SALES_PERIOD_NAMES, SALES_SORTS,
  SALES_STATUSES, SALES_STATUS_LEVELS, SALES_TAB_FIELDS, SALES_TAB_LABELS, SALES_TEST_MODE_TEXT,
  salesChartLabel, salesChartPointText, salesConversionText, salesCount, salesMoney, salesPln, salesWhen, salesWhenFull, salesShareText,
  salesActiveFilters, salesApiParams, salesChart, salesCsvName, salesCsvRows, salesFilterFromQuery, salesFreshness, salesModeLabel, salesMrrTiles, salesOverviewPeriod, salesQuery,
  salesSourceLabel, salesSourceLevel, salesTabFromState, salesTiles,
} from "./sales-model.js";

/* ---------- Sprzedaż: karta „Sprzedaż” (Przegląd, Transakcje, Subskrypcje, Źródła) i strona „Analityka” ----------
   Pakiet na żądanie „sales”: moduły są sklejane w jeden skrypt, więc każda nazwa najwyższego poziomu ma przedrostek „sales”. Dane idą z `/api/sprzedaz/…`
   (odczyt Stripe tylko do odczytu wykonuje usługa na serwerze z kluczem). Metryki u góry to `fact-list`, tabele to `data-table`, szczegóły transakcji to `detail-panel` (`?panel=`),
   a odczyty to `Resource` na zestaw filtrów (stare dane zostają na ekranie do czasu odpowiedzi). Filtry listy transakcji (okres, platforma, status, rodzaj, produkt, szukanie, sortowanie, strona)
   idą do usługi i zostają w adresie jak dotąd. */
const SALES_MAX_AGE_MS = 60000;
const SALES_SEARCH_DELAY_MS = 450;
const SALES_KEY_PROBLEM_CODES = ["stripe-no-key", "stripe-full-key", "stripe-bad-key"];

const salesState = { csv: { running: false, message: "", error: "" }, typed: null };
const salesLast = new Map();
const salesForce = new Set();
let salesSearchTimer = 0;

const salesClient = salesApiClient({
  request: (path, o) => zadanieJson(app.adres, path, { metoda: o.method, limit: o.timeoutMs }).then((r) => ({ network: r.siec, timeout: r.przerwane, status: r.status, data: r.dane })),
});

function salesIsSalesRoute() {
  return !!app.trasa && (app.trasa.widok === "sprzedaz" || app.trasa.widok === "analityka");
}

function salesRedraw() {
  if (salesIsSalesRoute()) odswiezWidok();
}

/* Odczyt jako `Resource`: wynik klienta (`{ ok, data | error }`) zamieniony na dane albo błąd z kodem; ⟳ i „Spróbuj ponownie” pobierają od nowa (`wymus=1`). */
function salesResource(name, key, call) {
  const id = name + "|" + key;
  return keyedResource("sprzedaz|" + id, () => call(salesForce.delete(id)).then((result) => {
    if (result.ok) {
      salesLast.set(name, result.data);
      return result.data;
    }
    if (result.error && result.error.code === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
    const error = new Error(result.error.text);
    error.code = result.error.code;
    throw error;
  }), { maxAgeMs: SALES_MAX_AGE_MS });
}

function salesRefresh(name, key, resource) {
  return () => { salesForce.add(name + "|" + key); resource.reload(); };
}

function salesKeyProblemLink(resource) {
  return resource.error && SALES_KEY_PROBLEM_CODES.includes(resource.error.code)
    ? h("a", { klasa: "arrow-link", href: routeAddress("sales", {}, "zrodla"), opis: "Otwiera kartę Źródła z opisem, jaki klucz trzeba dodać." }, "Zobacz, co trzeba ustawić")
    : null;
}

/* Treść zasobu: dane (także poprzednie, gdy trwa nowe pobranie), błąd z ponowieniem albo szkielet ładowania. */
function salesBody(resource, name, what, build) {
  const last = resource.data || salesLast.get(name) || null;
  const link = salesKeyProblemLink(resource);
  if (resource.data || !last) return h("div", { klucz: "sprzedaz|zasob|" + name }, resourceView(resource, { key: "sprzedaz-" + name, what, emptyWhat: what, height: 240, render: build }), resource.state === "error" ? link : null);
  return h("div", { klucz: "sprzedaz|poprzednie|" + name, "aria-busy": resource.state === "loading" || resource.state === "refreshing" ? "true" : null },
    resource.state === "error" ? [resourceView(resource, { key: "sprzedaz-" + name, what, height: 80, render: () => null }), link] : null, build(last));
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
  return h("div", { klasa: "sales-segment", "data-segment": key, rola: "group", "aria-label": label, klucz: "sprzedaz|segment|" + key },
    options.map(([value, text]) => h("button", {
      type: "button", klucz: "sprzedaz|" + key + "|" + value, "aria-pressed": String(current) === String(value) ? "true" : "false", onclick: () => onChange(String(value)),
    }, text)));
}

function salesSelect(id, label, options, value, onChange) {
  return h("label", { klasa: ["filters-pole", value && "filters-pole-aktywne"], klucz: "sprzedaz|pole|" + id },
    h("span", { klasa: "filters-etykieta" }, label),
    h("select", { klasa: "filters-lista", klucz: "sprzedaz|wybor|" + id, "aria-label": label, onchange: (e) => onChange(e.target.value) },
      options.map(([v, text]) => h("option", { value: String(v), selected: String(v) === String(value) ? true : null, klucz: "sprzedaz|opcja|" + id + "|" + v }, text))));
}

function salesModeBanner(data) {
  if (!data) return null;
  if (data.tryb === "test") return h("div", { klucz: "sprzedaz|tryb-testowy", klasa: "sales-tryb", "data-tryb-testowy": "" }, plakietka("uwaga", "Tryb testowy", "Klucz Stripe jest kluczem trybu testowego."), komunikat("uwaga", SALES_TEST_MODE_TEXT));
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

function salesMetrics(key, label, tiles) {
  return metricsFacts("sprzedaz-" + key, label, tiles.map((tile) => Object.assign({}, tile, { zmiana: tile.zmiana ? tile.zmiana + " wobec poprzedniego okresu" : null })), "sales-metryki");
}

/* ---------- Wykres przychodu ---------- */
function salesChartFigure(series, o) {
  const points = series.punkty || [];
  const geometry = salesChart(points, 600, 150);
  const n = geometry.n;
  const bars = geometry.bars.map((b) => s("rect", { class: "chart-slupek", x: b.x, width: b.width, y: b.y, height: b.height }));
  const previous = geometry.previousLine ? s("polyline", { class: "chart-linia chart-linia-3", points: geometry.previousLine }) : null;
  const marker = s("line", { class: "chart-znacznik", x1: 0, x2: 0, y1: 0, y2: 150, visibility: "hidden" });
  const show = (svg, i, pointerX) => {
    const mark = svg.querySelector("line.chart-znacznik");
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
  }, geometry.grid.map((y) => s("line", { class: "chart-siatka", x1: 0, x2: 600, y1: y, y2: y })), bars, previous, marker);
  svg.daneWykresu = { n, pokaz: show, ukryj: (el) => el.querySelector("line.chart-znacznik").setAttribute("visibility", "hidden") };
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
  const legendPrevious = s("svg", { viewBox: "0 0 22 6", "aria-hidden": "true", focusable: "false" }, s("line", { class: "chart-legenda-l3", x1: 0, x2: 22, y1: 3, y2: 3 }));
  return h("figure", { klasa: "chart chart-szeroki", klucz: o.klucz + "|figura", "data-klucz": o.klucz + "|figura" },
    h("figcaption", { klasa: "chart-tytul" }, h("span", { klasa: "k-etykieta" }, o.title), h("span", { klasa: "chart-teraz", opis: "Przychód brutto po zwrotach w całym okresie." }, salesPln(total))),
    svg,
    h("div", { klasa: "chart-os" }, h("span", null, n ? salesChartLabel(points[0], series.krok) : "—"), h("span", null, n ? salesChartLabel(points[n - 1], series.krok) : "—")),
    h("div", { klasa: "chart-legenda" }, h("span", null, h("i", { klasa: "sales-probka-slupek" }), "Przychód po zwrotach"), geometry.previousLine ? h("span", null, legendPrevious, "Poprzedni okres") : null));
}

/* ---------- Przegląd ---------- */
/* Pozycje bez przychodu w okresie są domyślnie ukryte pod przyciskiem „Pokaż jeszcze N”. */
const salesShowEmpty = {};

function salesBreakdownTable(id, title, rows, nameHeader, periodFilter, linkField) {
  const empty = rows.filter((w) => !w.przychod);
  const shown = salesShowEmpty[id] || !empty.length || empty.length === rows.length ? rows : rows.filter((w) => w.przychod);
  const list = shown.map((w) => ({ id: String(w.id), w }));
  const more = empty.length && empty.length < rows.length
    ? h("button", { type: "button", klasa: "button button-obrys button-maly sales-wiecej", "data-akcja": "sales-bez-przychodu", klucz: "sprzedaz|bez-przychodu|" + id,
      onclick: () => { salesShowEmpty[id] = !salesShowEmpty[id]; odswiezWidok(); } }, salesShowEmpty[id] ? "Ukryj bez przychodu" : "Pokaż jeszcze " + empty.length)
    : null;
  return section({ key: "sprzedaz-" + id, title },
    dataTable({
      key: "sprzedaz-" + id, label: title, rows: list, rowLabel: (r) => r.w.nazwa, emptyText: "Brak sprzedaży w tym okresie.",
      columns: [
        { id: id + "-nazwa", label: nameHeader, priority: 1, main: true, sortable: true, value: (r) => r.w.nazwa,
          render: (r) => (linkField ? h("a", { href: salesAddress(Object.assign({}, periodFilter, { [linkField]: r.w.id }), SALES_TAB_FIELDS.transakcje, "transakcje"), klasa: "sales-open", "data-akcja": "table-action", etykieta: "Transakcje: " + r.w.nazwa }, r.w.nazwa) : r.w.nazwa) },
        { id: id + "-przychod", label: "Przychód", priority: 1, numeric: true, sortable: true, value: (r) => r.w.przychod, render: (r) => salesPln(r.w.przychod) },
        { id: id + "-udzial", label: "Udział", priority: 2, numeric: true, sortable: true, value: (r) => r.w.udzial,
          render: (r) => h("span", { klasa: "sales-udzial" }, salesShareText(r.w.udzial), miernik({ wartosc: r.w.udzial, maks: 100, poziom: "info", etykieta: "Udział " + salesShareText(r.w.udzial) })) },
        { id: id + "-transakcje", label: "Transakcje", priority: 2, numeric: true, sortable: true, value: (r) => r.w.transakcje, render: (r) => salesCount(r.w.transakcje) },
        { id: id + "-nieudane", label: "Nieudane", priority: 3, numeric: true, sortable: true, value: (r) => r.w.nieudane, render: (r) => salesCount(r.w.nieudane) },
      ],
    }), more);
}

function salesOverviewContent(data) {
  // Etykiety dotyczą okresu zestawienia na ekranie; po zmianie okresu do czasu nowej odpowiedzi stoi poprzednie zestawienie.
  const period = data.okres;
  const periodData = data.okresy[period];
  const fresh = Object.assign(salesFilterFromQuery(""), { okres: period });
  return [
    salesModeBanner(data),
    ...salesNotes(data),
    section({ key: "sprzedaz-wykres", title: "Przychód w czasie", subtitle: "Okres: " + SALES_PERIOD_NAMES[period] + ", od " + salesWhenFull(Date.parse(periodData.od) / 1000).slice(0, 10) + ". Kwoty brutto w złotych." },
      salesChartFigure(data.szereg, { klucz: "wykres|sprzedaz", title: "Przychód" + (period === "dzis" ? " (godzinami)" : " (dniami)"), description: "Słupki: przychód brutto po zwrotach. Linia kropkowana: poprzedni okres o tej samej długości." })),
    h("div", { klasa: "dwie-kolumny", klucz: "sprzedaz|kolumny|platformy-produkty" },
      salesBreakdownTable("platformy", "Platformy", data.wg_platform, "Platforma", fresh, "platforma"),
      salesBreakdownTable("produkty", "Produkty", data.wg_produktu, "Produkt", fresh, "produkt")),
    section({ key: "sprzedaz-jak-liczymy", title: "Jak liczymy", level: "h3", collapsible: true, collapsed: true },
      h("ul", { klasa: "sales-lista" },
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
  const resource = salesResource("overview", period, (force) => salesClient.overview(period, force));
  const data = resource.data || salesLast.get("overview") || null;
  return {
    resource, data, reload: salesRefresh("overview", period, resource),
    statystyki: data ? salesMetrics("przeglad", "Sprzedaż w skrócie", salesTiles(data.okresy[data.okres], data.mrr)) : null,
    akcjePasma: [salesOverviewControls(filter)],
    tresc: [salesBody(resource, "overview", "danych sprzedaży", salesOverviewContent)],
  };
}

/* ---------- Transakcje ---------- */
/* Czas transakcji jako przycisk otwierający panel boczny (zamiast osobnego przycisku „Szczegóły” w wierszu). */
function salesPanelOpener(id, text) {
  return h("button", { type: "button", klasa: "sales-open", "data-akcja": "table-action", "data-panel-opener": id, etykieta: "Szczegóły: " + text, onclick: () => openDetailPanel(id) }, text);
}

function salesAmountCell(t) {
  const foreign = t.waluta !== "PLN";
  return h("span", { klasa: "sales-kwota" }, t.kwota_pln === null ? salesMoney(t.kwota, t.waluta) : salesPln(t.kwota_pln),
    foreign ? h("span", { klasa: "sales-sub" }, salesMoney(t.kwota, t.waluta) + (t.kwota_pln === null ? " — brak kursu NBP" : " po " + String(t.kurs).replace(".", ","))) : null,
    t.zwrocono ? h("span", { klasa: "sales-sub" }, "zwrot " + salesMoney(t.zwrocono, t.waluta)) : null);
}

function salesTransactionFacts(found) {
  return [
    { id: "id", label: "Identyfikator Stripe", value: found.id, mono: true, copy: true }, { id: "time", label: "Czas", value: salesWhenFull(found.ts) },
    { id: "status", label: "Status", value: found.status_nazwa + (found.blad ? " — " + found.blad : ""), state: { level: SALES_STATUS_LEVELS[found.status] || "neutralna", text: found.status_nazwa } },
    { id: "product", label: "Produkt", value: found.produkt }, { id: "platform", label: "Platforma", value: found.platforma_nazwa },
    { id: "kind", label: "Rodzaj", value: found.rodzaj === "subskrypcja" ? "subskrypcja" + (found.powod ? " (" + found.powod.replace("subscription_", "") + ")" : "") : "płatność jednorazowa" },
    { id: "amount", label: "Kwota", value: salesMoney(found.kwota, found.waluta) },
    { id: "pln", label: "Kwota w złotych", value: found.kwota_pln === null ? "brak kursu NBP" : salesPln(found.kwota_pln) + (found.kurs ? " (kurs " + String(found.kurs).replace(".", ",") + ")" : "") },
    { id: "refund", label: "Zwrócono", value: found.zwrocono ? salesMoney(found.zwrocono, found.waluta) : "nic" }, { id: "customer", label: "Klient", value: found.klient, mono: true },
    { id: "mode", label: "Tryb", value: found.tryb === "test" ? "testowy" : "produkcyjny" },
  ];
}

function salesTransactionTable(list) {
  const rows = list.transakcje.map((t) => ({ id: t.id, t }));
  const table = dataTable({
    key: "sprzedaz-transakcje", label: "Transakcje", rows, rowLabel: (r) => r.t.produkt + ", " + salesWhen(r.t.ts), emptyText: "Brak transakcji dla tych filtrów.",
    columns: [
      { id: "time", label: "Czas", priority: 1, main: true, value: (r) => r.t.ts, render: (r) => salesPanelOpener(r.id, salesWhen(r.t.ts)) },
      { id: "product", label: "Produkt", priority: 1, value: (r) => r.t.produkt, render: (r) => h("span", { klasa: "sales-kwota sales-lewo" }, r.t.produkt, h("span", { klasa: "sales-sub" }, r.t.rodzaj === "subskrypcja" ? "subskrypcja" : "jednorazowa")) },
      { id: "platform", label: "Platforma", priority: 2, value: (r) => r.t.platforma_nazwa },
      { id: "customer", label: "Klient", priority: 3, technical: true, value: (r) => r.t.klient, render: (r) => h("span", { klasa: "mono" }, r.t.klient) },
      { id: "status", label: "Status", priority: 1, value: (r) => r.t.status_nazwa, render: (r) => h("span", { klasa: "sales-kwota sales-lewo" }, plakietka(SALES_STATUS_LEVELS[r.t.status] || "neutralna", r.t.status_nazwa), r.t.blad ? h("span", { klasa: "sales-sub" }, r.t.blad) : null) },
      { id: "amount", label: "Kwota", priority: 1, numeric: true, value: (r) => r.t.kwota_pln, render: (r) => salesAmountCell(r.t) },
    ],
    expand: { what: "szczegółów transakcji", height: 120, load: (r) => Promise.resolve(r), render: (r) => factList({ key: "sprzedaz-transakcja-" + r.id, label: "Szczegóły transakcji " + r.id, items: salesTransactionFacts(r.t) }) },
  });
  const panel = detailPanel({
    key: "sprzedaz", items: rows, getId: (r) => r.id,
    render: (r) => ({ title: "Transakcja " + r.id, kicker: r.t.platforma_nazwa + " · " + r.t.status_nazwa, facts: salesTransactionFacts(r.t) }),
  });
  return detailLayout(table, panel);
}

function salesFilterBar(filter, list) {
  const platformOptions = [["", "Wszystkie"]].concat((list.platformy || []).map((p) => [p.id, p.nazwa]));
  const productOptions = [["", "Wszystkie"]].concat((list.produkty || []).map((name) => [name, name]));
  const active = salesActiveFilters(filter, list.platformy);
  const typed = salesState.typed !== null ? salesState.typed : filter.q;
  return h("div", { klasa: "filters sales-filtry", klucz: "sprzedaz|filtry", rola: "search", "aria-label": "Filtry transakcji" },
    h("div", { klasa: "filters-pasek", klucz: "sprzedaz|pasek" },
      h("div", { klasa: "field-szukaj-opakowanie filters-szukaj", klucz: "sprzedaz|szukaj-opak" },
        h("input", {
          type: "search", klasa: "field-szukaj", klucz: "sprzedaz|szukaj", placeholder: "Szukaj: produkt, klient, identyfikator", "aria-label": "Szukaj transakcji", wartosc: typed, autocomplete: "off",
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
      active.length ? h("button", { type: "button", klasa: "filters-wyczysc", klucz: "sprzedaz|wyczysc", opis: "Usuwa filtry listy, zostawia okres i sortowanie.", onclick: () => salesSetFilter({ platforma: "", status: "", rodzaj: "", produkt: "", q: "" }) }, "Wyczyść") : null),
    active.length ? h("div", { klasa: "filters-aktywne", klucz: "sprzedaz|aktywne", "aria-label": "Aktywne filtry" }, active.map((a) => h("span", { klasa: "filters-znacznik", klucz: "sprzedaz|z|" + a.field },
      h("span", null, a.text),
      h("button", { type: "button", klasa: "filters-znacznik-usun", "aria-label": "Usuń filtr: " + a.text, opis: "Usuwa ten filtr; pozostałe zostają.", onclick: () => salesSetFilter({ [a.field]: "" }) }, "×")))) : null);
}

async function salesExportCsv(filter) {
  const state = salesState.csv;
  if (state.running || !serviceConnected()) return;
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
  const pageButton = (text, target, key, action) => h("button", {
    type: "button", klasa: "button table-przycisk button-obrys button-maly", klucz: key, "data-akcja": action, disabled: target < 1 || target > pages ? true : null,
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
    section({ key: "sprzedaz-lista", title: "Lista transakcji", actions: exportButton,
      subtitle: list.razem ? "W filtrze: " + salesCount(list.razem) + ", udanych " + salesCount(list.udane) + " na " + salesPln(list.suma_pln) + (list.bez_kursu ? " (bez " + salesCount(list.bez_kursu) + " płatności bez kursu NBP)" : "") + ". Czas transakcji otwiera panel obok listy." : null },
    csv.error ? komunikat("uwaga", csv.error) : null,
    csv.message ? h("p", { klasa: "k-maly", rola: "status", klucz: "sprzedaz|csv|wynik" }, csv.message) : null,
    salesTransactionTable(list),
    list.razem ? h("div", { klasa: "sales-strony", klucz: "sprzedaz|stronicowanie" },
      h("p", { klasa: "sales-strony-stan", "data-strony-stan": "", "aria-live": "polite" }, "Transakcje " + from + "–" + to + " z " + list.razem),
      pageButton("Poprzednia", page - 1, "sprzedaz|poprzednia", "sales-poprzednia"), pageButton("Następna", page + 1, "sprzedaz|nastepna", "sales-nastepna"),
      salesSelect("na_stronie", "Na stronie", SALES_PAGE_SIZES.map((n) => [n, String(n)]), String(list.na_stronie), (v) => salesSetFilter({ na_stronie: v }))) : null),
  ];
}

function salesTransactionsView(filter) {
  const params = salesApiParams(filter);
  const key = JSON.stringify(params);
  const resource = salesResource("list", key, (force) => salesClient.transactions(params, force));
  return {
    resource, data: resource.data, reload: salesRefresh("list", key, resource),
    akcjePasma: [],
    tresc: [salesBody(resource, "list", "transakcji", (d) => salesTransactionsContent(d, filter))],
  };
}

/* ---------- Subskrypcje ---------- */
function salesMrrTable(id, title, rows, nameHeader) {
  const list = rows.map((w) => ({ id: String(w.id), w }));
  return section({ key: "sprzedaz-" + id, title },
    dataTable({
      key: "sprzedaz-" + id, label: title, rows: list, rowLabel: (r) => r.w.nazwa, emptyText: "Brak aktywnych subskrypcji.",
      columns: [
        { id: id + "-nazwa", label: nameHeader, priority: 1, main: true, sortable: true, value: (r) => r.w.nazwa },
        { id: id + "-mrr", label: "MRR", priority: 1, numeric: true, sortable: true, value: (r) => r.w.mrr, render: (r) => salesPln(r.w.mrr) },
        { id: id + "-subskrypcje", label: "Subskrypcje", priority: 2, numeric: true, sortable: true, value: (r) => r.w.subskrypcje, render: (r) => salesCount(r.w.subskrypcje) },
      ],
    }));
}

function salesEventsTable(events) {
  const rows = events.map((e) => ({ id: String(e.id), e }));
  return dataTable({
    key: "sprzedaz-zdarzenia", label: "Zdarzenia subskrypcji", rows, rowLabel: (r) => r.e.produkt, emptyText: "Brak zdarzeń subskrypcji w tym okresie.",
    columns: [
      { id: "event", label: "Zdarzenie", priority: 1, main: true, sortable: true, value: (r) => SALES_EVENT_LABELS[r.e.rodzaj] || r.e.rodzaj, render: (r) => plakietka(SALES_EVENT_LEVELS[r.e.rodzaj] || "neutralna", SALES_EVENT_LABELS[r.e.rodzaj] || r.e.rodzaj) },
      { id: "time", label: "Czas", priority: 1, sortable: true, value: (r) => r.e.ts, render: (r) => salesWhen(r.e.ts) },
      { id: "product", label: "Produkt", priority: 1, sortable: true, value: (r) => r.e.produkt },
      { id: "platform", label: "Platforma", priority: 2, sortable: true, value: (r) => r.e.platforma_nazwa },
      { id: "customer", label: "Klient", priority: 3, technical: true, value: (r) => r.e.klient, render: (r) => h("span", { klasa: "mono" }, r.e.klient) },
      { id: "amount", label: "Kwota", priority: 2, numeric: true, sortable: true, value: (r) => r.e.kwota_pln, render: (r) => (r.e.kwota_pln === null || r.e.kwota_pln === undefined ? "—" : salesPln(r.e.kwota_pln) + (r.e.rodzaj === "odnowiona" ? "" : " / mies.")) },
    ],
  });
}

function salesSubscriptionsContent(subs, filter) {
  const events = subs.zdarzenia || [];
  return [
    salesModeBanner(subs),
    ...salesNotes(subs),
    h("div", { klasa: "dwie-kolumny", klucz: "sprzedaz|kolumny|mrr" },
      salesMrrTable("mrr-platformy", "MRR według platform", subs.mrr.wg_platform, "Platforma"),
      salesMrrTable("mrr-produkty", "MRR według produktów", subs.mrr.wg_produktu, "Produkt")),
    subs.mrr.pominiete ? komunikat("info", salesCount(subs.mrr.pominiete) + " aktywnych subskrypcji ma cenę stopniowaną lub mierzoną, więc nie wchodzi do MRR.") : null,
    section({ key: "sprzedaz-zdarzenia", title: "Zdarzenia subskrypcji", subtitle: "Okres: " + SALES_PERIOD_NAMES[subs.okres || salesOverviewPeriod(filter)] + ". Nowe, odnowione i anulowane, najnowsze pierwsze." }, salesEventsTable(events)),
  ];
}

function salesSubscriptionsView(filter) {
  const period = salesOverviewPeriod(filter);
  const resource = salesResource("subs", period, (force) => salesClient.subscriptions(period, force));
  const overview = salesResource("overview", period, (force) => salesClient.overview(period, force));
  const data = resource.data || salesLast.get("subs") || null;
  const periodData = overview.data && overview.data.okresy ? overview.data.okresy[period] : null;
  return {
    resource, data: resource.data, reload: () => { salesRefresh("overview", period, overview)(); salesRefresh("subs", period, resource)(); },
    statystyki: data ? salesMetrics("subskrypcje", "Subskrypcje w skrócie", salesMrrTiles(data.mrr, periodData)) : null,
    akcjePasma: [salesOverviewControls(filter)],
    tresc: [salesBody(resource, "subs", "subskrypcji", (d) => salesSubscriptionsContent(d, filter))],
  };
}

/* ---------- Źródła ---------- */
function salesSourceFacts(source) {
  const facts = [];
  if (source.id === "stripe") {
    facts.push({ id: "server", label: "Serwer z kluczem", value: source.serwer || "—" }, { id: "file", label: "Plik klucza", value: source.plik_klucza || "—", mono: true });
    facts.push({ id: "key", label: "Klucz", value: source.klucz_ograniczony === true ? "ograniczony, tylko do odczytu" : (source.klucz_ograniczony === false ? "pełny; kod wysyła tylko GET z listy ścieżek" : "brak") });
    facts.push({ id: "mode", label: "Tryb", value: source.tryb ? salesModeLabel(source.tryb) : "—" });
    if (source.swiezosc && source.swiezosc.pobrano) facts.push({ id: "read", label: "Ostatni odczyt", value: salesWhenFull(source.swiezosc.pobrano) });
    if (source.oplat !== undefined && source.oplat !== null) facts.push({ id: "memory", label: "W pamięci", value: salesCount(source.oplat) + " płatności, " + salesCount(source.subskrypcji) + " subskrypcji, " + salesCount(source.okno_dni) + " dni wstecz" });
  }
  if (source.liczby) facts.push({ id: "counts", label: "Liczby (wszystkie okresy)", value: Object.entries(source.liczby).map(([k, v]) => k + ": " + salesCount(v)).join(", ") });
  return facts;
}

function salesSourceSection(source) {
  return section({ key: "zrodlo-" + source.id, title: source.nazwa, subtitle: source.rodzaj, actions: plakietka(salesSourceLevel(source.stan), salesSourceLabel(source.stan)) },
    h("p", { klucz: "zrodlo|opis|" + source.id }, source.opis),
    salesSourceFacts(source).length ? factList({ key: "zrodlo-" + source.id, label: "Źródło " + source.nazwa, items: salesSourceFacts(source) }) : null,
    source.decyzja ? komunikat("info", "Decyzja do podjęcia: " + source.decyzja) : null);
}

function salesPlatformRules(data) {
  const rows = (data.platformy || []).map((p) => ({ id: p.id, p }));
  return section({ key: "sprzedaz-reguly", title: "Rozpoznanie platformy", subtitle: "Płatność trafia do pierwszej platformy, której znacznik pasuje; reszta to „Inne”. Reguły zmienia ustawienie sprzedaz.platformy." },
    dataTable({
      key: "sprzedaz-reguly", label: "Rozpoznanie platformy", rows, rowLabel: (r) => r.p.nazwa, emptyText: "Brak platform.",
      columns: [
        { id: "rule-name", label: "Platforma", priority: 1, main: true, sortable: true, value: (r) => r.p.nazwa },
        { id: "rule-hosts", label: "Witryny", priority: 2, value: (r) => r.p.hosty.join(", "), render: (r) => r.p.hosty.join(", ") || "—" },
        { id: "rule-marks", label: "Metadane Stripe", priority: 3, value: (r) => r.p.znaczniki.length, render: (r) => r.p.znaczniki.map(([k, v]) => k + (v === "*" ? "" : "=" + v)).join(", ") || "—" },
        { id: "rule-words", label: "Słowa w nazwie produktu", priority: 3, value: (r) => r.p.slowa.length, render: (r) => r.p.slowa.join(", ") || "—" },
      ],
    }));
}

function salesSourcesView() {
  const resource = salesResource("sources", "zrodla", () => salesClient.sources());
  return {
    resource, data: resource.data, reload: salesRefresh("sources", "zrodla", resource),
    tresc: [salesBody(resource, "sources", "źródeł", (d) => [
      ...(d.zrodla.find((z) => z.id === "stripe") && d.zrodla.find((z) => z.id === "stripe").tryb === "test" ? [komunikat("uwaga", SALES_TEST_MODE_TEXT)] : []),
      ...d.zrodla.map(salesSourceSection),
      salesPlatformRules(d),
      section({ key: "sprzedaz-zasady", title: "Zasady" }, h("ul", { klasa: "sales-lista" }, (d.zasady || []).map((z) => h("li", null, z)))),
    ])],
  };
}

/* ---------- Widok karty ---------- */
const SALES_TAB_VIEWS = { przeglad: salesOverviewView, transakcje: salesTransactionsView, subskrypcje: salesSubscriptionsView, zrodla: () => salesSourcesView() };

export function salesView(t) {
  const tab = salesTabFromState(t);
  const filter = salesCurrentFilter();
  const base = {
    tytul: "Sprzedaż · " + SALES_TAB_LABELS[tab], kicker: topicLabelOfRoute("sales"), h1: "Sprzedaż",
    lead: "Przychód, transakcje i subskrypcje wszystkich platform firmy ze Stripe: kwoty brutto w złotych, klient zamaskowany.",
  };
  const content = SALES_TAB_VIEWS[tab](filter);
  return Object.assign(base, {
    refresh: content.reload, freshness: content.data && content.data.swiezosc ? salesFreshness(content.data, true) : resourceFreshness(content.resource),
    tresc: [content.statystyki || null, h("div", { klasa: "sales-tresc", klucz: "sprzedaz|tresc|" + tab }, content.tresc)], akcjePasma: content.akcjePasma || [],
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

function salesConversionSection(data) {
  const rows = data.platformy.map((p) => ({ id: p.id, p }));
  return section({ key: "analityka-konwersja", title: "Konwersja: odwiedziny → płatności", subtitle: data.objasnienie },
    dataTable({
      key: "analityka-konwersja", label: "Konwersja na platformach", rows, rowLabel: (r) => r.p.nazwa, emptyText: "Brak platform.",
      columns: [
        { id: "conv-name", label: "Platforma", priority: 1, main: true, sortable: true, value: (r) => r.p.nazwa, render: (r) => h("span", { klasa: "sales-kwota sales-lewo" }, r.p.nazwa, h("span", { klasa: "sales-sub" }, r.p.hosty.join(", "))) },
        { id: "conv-visits", label: "Odwiedziny", priority: 1, numeric: true, sortable: true, value: (r) => r.p.odwiedziny, render: (r) => (r.p.odwiedziny === null ? "—" : salesCount(r.p.odwiedziny)) },
        { id: "conv-new", label: "Nowe płatności", priority: 1, numeric: true, sortable: true, value: (r) => r.p.nowe_zakupy, render: (r) => (r.p.nowe_zakupy === null ? "—" : salesCount(r.p.nowe_zakupy)) },
        { id: "conv-rate", label: "Konwersja", priority: 1, numeric: true, sortable: true, value: (r) => r.p.konwersja_proc,
          render: (r) => (r.p.konwersja_proc === null ? "—" : h("span", { klasa: "sales-kwota sales-lewo" }, salesConversionText(r.p), r.p.malo_odwiedzin ? h("span", { klasa: "sales-sub" }, "mało odwiedzin") : null)) },
        { id: "conv-revenue", label: "Przychód", priority: 2, numeric: true, sortable: true, value: (r) => r.p.przychod, render: (r) => (r.p.przychod === null ? "—" : salesPln(r.p.przychod)) },
        { id: "conv-per-visit", label: "Przychód na odwiedziny", priority: 3, numeric: true, sortable: true, value: (r) => r.p.przychod_na_odwiedziny, render: (r) => (r.p.przychod_na_odwiedziny === null ? "—" : salesPln(r.p.przychod_na_odwiedziny)) },
        { id: "conv-renewals", label: "Odnowienia", priority: 3, numeric: true, sortable: true, value: (r) => r.p.odnowione, render: (r) => (r.p.transakcje === null ? "—" : salesCount(r.p.odnowione)) },
      ],
    }));
}

function salesAnalyticsLinks() {
  return section({ key: "analityka-odnosniki", title: "Statystyki witryn" },
    factList({ key: "analityka-odnosniki", label: "Statystyki witryn", items: SALES_ANALYTICS_LINKS.map((l) => ({ id: l.id, label: l.nazwa, value: l.opis, href: l.adres, linkLabel: "Otwórz" })) }));
}

export function analyticsView() {
  const filter = salesCurrentFilter();
  const period = salesOverviewPeriod(filter);
  const base = {
    tytul: "Analityka", kicker: topicLabelOfRoute("analytics"), h1: "Analityka", lead: "Odwiedziny, wizyty i wyniki w Google razem ze sprzedażą: ile odwiedzin kończy się płatnością na każdej platformie.",
    tabs: salesAnalyticsTabs(),
  };
  const resource = salesResource("conversion", period, (force) => salesClient.conversion(period, force));
  const controls = h("div", { klasa: "sales-sterowanie", klucz: "analityka|sterowanie" }, salesSegment(SALES_PERIODS, period, "Okres", (value) => salesSetFilter({ okres: value }), "analityka-okres"));
  return Object.assign(base, {
    refresh: salesRefresh("conversion", period, resource), freshness: resource.data ? salesFreshness(resource.data, true) : resourceFreshness(resource), akcjePasma: [controls],
    tresc: [h("div", { klasa: "sales-tresc", klucz: "analityka|tresc" },
      salesBody(resource, "conversion", "danych konwersji", (d) => [salesModeBanner(d), ...(d.uwagi || []).map((u) => komunikat("info", u)), salesConversionSection(d)]), salesAnalyticsLinks())],
  });
}
