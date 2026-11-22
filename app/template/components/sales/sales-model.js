// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Sprzedaż: dane widoków bez DOM (formatowanie kwot, filtry w adresie, kafelki, wykres, CSV, świeżość); testy w tests/js_models/sales-model.test.mjs ----------
   Kwoty z usługi są w groszach (PLN) albo w najmniejszej jednostce waluty transakcji; wszystko, co widać na stronie, przechodzi przez funkcje tego modułu. */
export const SALES_TABS = ["przeglad", "transakcje", "subskrypcje", "zrodla"];
export const SALES_TAB_LABELS = { przeglad: "Przegląd", transakcje: "Transakcje", subskrypcje: "Subskrypcje", zrodla: "Źródła" };
export const SALES_PERIODS = [["dzis", "Dziś"], ["7", "7 dni"], ["30", "30 dni"], ["miesiac", "Miesiąc"]];
export const SALES_LIST_PERIODS = SALES_PERIODS.concat([["wszystko", "Cały okres"]]);
export const SALES_PERIOD_NAMES = { dzis: "dziś", 7: "ostatnie 7 dni", 30: "ostatnie 30 dni", miesiac: "bieżący miesiąc", wszystko: "cały pobrany okres" };
export const SALES_PAGE_SIZES = [10, 25, 50, 100];
export const SALES_SORTS = [["-ts", "Najnowsze"], ["ts", "Najstarsze"], ["-kwota_pln", "Kwota malejąco"], ["kwota_pln", "Kwota rosnąco"], ["produkt", "Produkt A–Z"], ["platforma", "Platforma A–Z"], ["status", "Status A–Z"]];
export const SALES_STATUSES = [["", "Wszystkie"], ["udana", "Udane"], ["oczekuje", "Oczekujące"], ["nieudana", "Nieudane"], ["zwrocona", "Zwrócone"], ["zwrot_czesciowy", "Zwroty częściowe"], ["spor", "Spory"]];
export const SALES_KINDS = [["", "Wszystkie"], ["subskrypcja", "Subskrypcje"], ["jednorazowa", "Jednorazowe"]];
export const SALES_STATUS_LEVELS = { udana: "ok", oczekuje: "info", nieudana: "krytyczne", zwrocona: "uwaga", zwrot_czesciowy: "uwaga", spor: "krytyczne" };
export const SALES_EVENT_LABELS = { nowa: "Nowa", odnowiona: "Odnowiona", anulowana: "Anulowana" };
export const SALES_EVENT_LEVELS = { nowa: "ok", odnowiona: "info", anulowana: "uwaga" };
export const SALES_CSV_LIMIT = 5000;
export const SALES_CSV_PAGE = 500;

export const SALES_DEFAULT_FILTER = { okres: "30", platforma: "", status: "", produkt: "", rodzaj: "", q: "", sortuj: "-ts", strona: "1", na_stronie: "25", panel: "" };
const SALES_FILTER_FIELDS = Object.keys(SALES_DEFAULT_FILTER);
const SALES_OVERVIEW_DEFAULT = "30";

const WARSAW_DATETIME = new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Warsaw", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" });
const WARSAW_SHORT = new Intl.DateTimeFormat("pl-PL", { timeZone: "Europe/Warsaw", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const WARSAW_DAY_SHORT = new Intl.DateTimeFormat("pl-PL", { timeZone: "Europe/Warsaw", day: "numeric", month: "short" });

/* ---------- Kwoty ---------- */
const ZERO_DECIMAL = new Set(["BIF", "CLP", "DJF", "GNF", "JPY", "KMF", "KRW", "MGA", "PYG", "RWF", "UGX", "VND", "VUV", "XAF", "XOF", "XPF"]);
const THREE_DECIMAL = new Set(["BHD", "IQD", "JOD", "KWD", "LYD", "OMR", "TND"]);
const MONEY_FORMATS = new Map();

function salesMoneyFormat(currency) {
  if (!MONEY_FORMATS.has(currency)) {
    let format;
    try { format = new Intl.NumberFormat("pl-PL", { style: "currency", currency }); } catch (_) { format = null; }
    MONEY_FORMATS.set(currency, format);
  }
  return MONEY_FORMATS.get(currency);
}

export function salesCurrencyDivisor(currency) {
  const code = String(currency || "PLN").toUpperCase();
  if (ZERO_DECIMAL.has(code)) return 1;
  return THREE_DECIMAL.has(code) ? 1000 : 100;
}

/* Kwota w najmniejszej jednostce waluty → tekst z symbolem waluty („149,00 zł”, „20,00 USD”); brak wartości to „—”. */
export function salesMoney(minor, currency) {
  if (minor === null || minor === undefined || !Number.isFinite(Number(minor))) return "—";
  const code = String(currency || "PLN").toUpperCase();
  const value = Number(minor) / salesCurrencyDivisor(code);
  const format = salesMoneyFormat(code);
  return format ? format.format(value) : value.toFixed(salesCurrencyDivisor(code) === 1 ? 0 : 2).replace(".", ",") + " " + code;
}

export function salesPln(grosze) {
  return salesMoney(grosze, "PLN");
}

/* Zmiana względem poprzedniego okresu: „+12%”, „−5%”, „bez zmian”; `null` (brak porównania) zostaje `null`. */
export function salesChange(percent) {
  if (percent === null || percent === undefined || !Number.isFinite(Number(percent))) return null;
  const value = Math.round(Number(percent));
  if (value === 0) return "bez zmian";
  return (value > 0 ? "+" : "−") + Math.abs(value).toLocaleString("pl-PL") + "%";
}

export function salesCount(value) {
  return value === null || value === undefined ? "—" : Number(value).toLocaleString("pl-PL");
}

/* ---------- Filtry w adresie ---------- */
export function salesTabFromState(state) {
  return state && SALES_TABS.includes(state.karta) ? state.karta : "przeglad";
}

function salesOneOf(value, options, fallback) {
  return options.some((o) => String(o[0]) === value) ? value : fallback;
}

/* Filtr z części „?…” adresu: nieznane wartości wracają do domyślnych, tekst jest przycinany. */
export function salesFilterFromQuery(search) {
  const query = new URLSearchParams(String(search || "").replace(/^\?/, ""));
  const filter = Object.assign({}, SALES_DEFAULT_FILTER);
  for (const field of SALES_FILTER_FIELDS) {
    const value = (query.get(field) || "").trim().slice(0, 100);
    if (value) filter[field] = value;
  }
  filter.okres = salesOneOf(filter.okres, SALES_LIST_PERIODS, SALES_DEFAULT_FILTER.okres);
  filter.status = salesOneOf(filter.status, SALES_STATUSES, "");
  filter.rodzaj = salesOneOf(filter.rodzaj, SALES_KINDS, "");
  filter.sortuj = salesOneOf(filter.sortuj, SALES_SORTS, SALES_DEFAULT_FILTER.sortuj);
  filter.na_stronie = salesOneOf(filter.na_stronie, SALES_PAGE_SIZES.map((n) => [n]), SALES_DEFAULT_FILTER.na_stronie);
  if (!/^[1-9]\d{0,3}$/.test(filter.strona)) filter.strona = "1";
  if (!/^[A-Za-z0-9_-]{0,80}$/.test(filter.panel)) filter.panel = "";
  if (!/^[a-z0-9-]{0,40}$/.test(filter.platforma)) filter.platforma = "";
  return filter;
}

/* Okres przeglądu i podsumowań: tylko cztery okresy (bez „cały okres”). */
export function salesOverviewPeriod(filter) {
  return SALES_PERIODS.some((p) => p[0] === filter.okres) ? filter.okres : SALES_OVERVIEW_DEFAULT;
}

/* Zapytanie adresu: tylko wartości różne od domyślnych (krótkie adresy, `?q=` i `?panel=` jak w pozostałych listach). */
export function salesQuery(filter, fields) {
  const query = new URLSearchParams();
  for (const field of fields || SALES_FILTER_FIELDS) {
    const value = filter[field];
    if (value && value !== SALES_DEFAULT_FILTER[field]) query.set(field, value);
  }
  const text = query.toString();
  return text ? "?" + text : "";
}

export const SALES_TAB_FIELDS = {
  przeglad: ["okres"], transakcje: ["okres", "platforma", "status", "produkt", "rodzaj", "q", "sortuj", "strona", "na_stronie", "panel"], subskrypcje: ["okres"], zrodla: [],
};

/* Parametry zapytania do usługi z filtra listy (bez stanu panelu). */
export function salesApiParams(filter) {
  const params = {};
  for (const field of ["okres", "platforma", "status", "produkt", "rodzaj", "q", "sortuj", "strona", "na_stronie"]) if (filter[field]) params[field] = filter[field];
  return params;
}

export function salesActiveFilters(filter, platforms) {
  const names = Object.fromEntries((platforms || []).map((p) => [p.id, p.nazwa]));
  const label = (options, value) => (options.find((o) => String(o[0]) === value) || [null, value])[1];
  const active = [];
  if (filter.platforma) active.push({ field: "platforma", text: "Platforma: " + (names[filter.platforma] || filter.platforma) });
  if (filter.status) active.push({ field: "status", text: "Status: " + label(SALES_STATUSES, filter.status) });
  if (filter.rodzaj) active.push({ field: "rodzaj", text: "Rodzaj: " + label(SALES_KINDS, filter.rodzaj) });
  if (filter.produkt) active.push({ field: "produkt", text: "Produkt: " + filter.produkt });
  if (filter.q) active.push({ field: "q", text: "Szukane: „" + filter.q + "”" });
  return active;
}

/* ---------- Czas ---------- */
/* Odmiana: 1 zwrot, 2 zwroty, 5 zwrotów. */
export function salesReturnsWord(n) {
  const k = Math.abs(n), j = k % 10, d = k % 100;
  if (k === 1) return "zwrot";
  return j >= 2 && j <= 4 && (d < 12 || d > 14) ? "zwroty" : "zwrotów";
}

export function salesWhen(ts) {
  return ts === null || ts === undefined ? "—" : WARSAW_SHORT.format(new Date(Number(ts) * 1000));
}

export function salesWhenFull(ts) {
  return ts === null || ts === undefined ? "" : WARSAW_DATETIME.format(new Date(Number(ts) * 1000));
}

export function salesChartLabel(point, step) {
  if (step === "godzina") return point.t.slice(11) + ":00";
  const date = Date.parse(point.t + "T12:00:00Z");
  return Number.isFinite(date) ? WARSAW_DAY_SHORT.format(date) : point.t;
}

/* ---------- Kafelki przeglądu ---------- */
export function salesTiles(period, mrr) {
  if (!period) return [];
  const now = period.biezace;
  const change = period.zmiany || {};
  const withChange = (value) => salesChange(value);
  const tiles = [
    { etykieta: "Przychód", wartosc: salesPln(now.przychod), kontekst: "brutto, po zwrotach", zmiana: withChange(change.przychod), opis: "Suma udanych płatności w złotych (kwoty brutto, z VAT) minus zwroty wykonane w tym okresie." },
    { etykieta: "Transakcje", wartosc: salesCount(now.transakcje), kontekst: "udane płatności", zmiana: withChange(change.transakcje), opis: "Liczba udanych płatności, także późniejszych zwróconych w całości lub części." },
    { etykieta: "Średni koszyk", wartosc: now.sredni_koszyk === null ? null : salesPln(now.sredni_koszyk), kontekst: "przychód brutto ÷ transakcje", opis: "Przychód brutto przed zwrotami podzielony przez liczbę udanych płatności." },
    { etykieta: "Zwroty", wartosc: salesPln(now.zwroty), kontekst: salesCount(now.zwroty_liczba) + " " + salesReturnsWord(now.zwroty_liczba), zmiana: withChange(change.zwroty), opis: "Kwota zwrotów wykonanych w tym okresie (także zwrotów płatności z wcześniejszych dni)." },
    { etykieta: "Nieudane płatności", wartosc: salesCount(now.nieudane), kontekst: now.nieudane ? salesPln(now.nieudane_kwota) + " nieudanych prób" : "brak", zmiana: withChange(change.nieudane), opis: "Płatności odrzucone przez bank lub kartę; nie wchodzą do przychodu." },
    { etykieta: "Nowe subskrypcje", wartosc: salesCount(now.nowe), kontekst: now.mrr_nowe ? "+" + salesPln(now.mrr_nowe) + " MRR" : null, zmiana: withChange(change.nowe), opis: "Subskrypcje założone w tym okresie (także próbne)." },
    { etykieta: "Odnowione", wartosc: salesCount(now.odnowione), kontekst: "kolejne okresy rozliczeniowe", zmiana: withChange(change.odnowione), opis: "Udane płatności kolejnych okresów istniejących subskrypcji." },
    { etykieta: "Anulowane", wartosc: salesCount(now.anulowane), kontekst: now.mrr_utracone ? "−" + salesPln(now.mrr_utracone) + " MRR" : null, zmiana: withChange(change.anulowane), opis: "Subskrypcje, których anulowanie zgłoszono w tym okresie (także na koniec okresu rozliczeniowego)." },
  ];
  if (mrr) tiles.push({ etykieta: "MRR", wartosc: salesPln(mrr.razem), kontekst: salesCount(mrr.subskrypcje_aktywne) + " aktywnych subskrypcji", opis: "Miesięczny przychód cykliczny: aktywne subskrypcje przeliczone na miesiąc (roczne ÷ 12), bez próbnych." });
  return tiles;
}

export function salesMrrTiles(mrr, period) {
  if (!mrr) return [];
  const now = period ? period.biezace : null;
  const change = period ? period.zmiany || {} : {};
  return [
    { etykieta: "MRR", wartosc: salesPln(mrr.razem), kontekst: salesCount(mrr.subskrypcje_aktywne) + " aktywnych", opis: "Miesięczny przychód cykliczny z aktywnych subskrypcji (roczne ÷ 12)." },
    now ? { etykieta: "Nowe", wartosc: salesCount(now.nowe), kontekst: now.mrr_nowe ? "+" + salesPln(now.mrr_nowe) + " MRR" : null, zmiana: salesChange(change.nowe) } : null,
    now ? { etykieta: "Odnowione", wartosc: salesCount(now.odnowione), zmiana: salesChange(change.odnowione) } : null,
    now ? { etykieta: "Anulowane", wartosc: salesCount(now.anulowane), kontekst: now.mrr_utracone ? "−" + salesPln(now.mrr_utracone) + " MRR" : null, zmiana: salesChange(change.anulowane) } : null,
    { etykieta: "Zaległe", wartosc: salesCount(mrr.zalegle), kontekst: "płatność się nie powiodła", opis: "Aktywne subskrypcje ze statusem „zaległa płatność” w Stripe." },
    { etykieta: "Próbne", wartosc: salesCount(mrr.probne), kontekst: "bez MRR", opis: "Subskrypcje w okresie próbnym nie wchodzą do MRR." },
  ].filter(Boolean);
}

/* ---------- Wykres ---------- */
export function salesNiceMax(value) {
  if (!(value > 0)) return 1;
  const exponent = Math.pow(10, Math.floor(Math.log10(value)));
  const fraction = value / exponent;
  const step = fraction <= 1 ? 1 : fraction <= 2 ? 2 : fraction <= 5 ? 5 : 10;
  return step * exponent;
}

/* Słupki przychodu i linia poprzedniego okresu w układzie viewBox `width × height`; wartości ujemne (zwroty ponad przychód dnia) rysują się jako zero, a dymek podaje prawdziwą kwotę. */
export function salesChart(points, width, height) {
  const list = Array.isArray(points) ? points : [];
  const n = list.length;
  const values = list.map((p) => p.przychod);
  const previous = list.map((p) => (p.poprzedni === null || p.poprzedni === undefined ? null : p.poprzedni));
  const max = salesNiceMax(Math.max(0, ...values, ...previous.filter((v) => v !== null)) * 1.1);
  const slot = n > 0 ? width / n : width;
  const y = (v) => height - 2 - Math.min(1, Math.max(0, v / max)) * (height - 8);
  const bars = list.map((p, i) => {
    const top = y(p.przychod);
    return { x: Number((i * slot + slot * 0.15).toFixed(2)), width: Number(Math.max(1, slot * 0.7).toFixed(2)), y: Number(top.toFixed(2)), height: Number((height - 2 - top).toFixed(2)) };
  });
  const prevPoints = previous.map((v, i) => (v === null ? null : ((i + 0.5) * slot).toFixed(1) + "," + y(v).toFixed(1))).filter(Boolean);
  return { n, max, slot, bars, previousLine: prevPoints.length > 1 ? prevPoints.join(" ") : null, grid: [0, 0.5, 1].map((u) => Number((height - 2 - u * (height - 8)).toFixed(1))) };
}

export function salesChartPointText(point, step) {
  const text = salesChartLabel(point, step) + ": " + salesPln(point.przychod) + ", " + salesCount(point.transakcje) + " transakcji";
  return point.poprzedni === null || point.poprzedni === undefined ? text : text + ", poprzednio " + salesPln(point.poprzedni);
}

/* ---------- Eksport CSV ---------- */
export const SALES_CSV_HEADER = ["Czas", "Platforma", "Produkt", "Rodzaj", "Status", "Kwota", "Waluta", "Kwota PLN", "Kurs NBP", "Zwrócono", "Klient (maska)", "Błąd", "Identyfikator Stripe"];

function salesCsvAmount(minor, currency) {
  if (minor === null || minor === undefined) return "";
  const divisor = salesCurrencyDivisor(currency);
  return (Number(minor) / divisor).toFixed(divisor === 1 ? 0 : divisor === 1000 ? 3 : 2).replace(".", ",");
}

export function salesCsvRows(transactions) {
  return [SALES_CSV_HEADER].concat((transactions || []).map((t) => [
    salesWhenFull(t.ts), t.platforma_nazwa || t.platforma, t.produkt, t.rodzaj === "subskrypcja" ? "subskrypcja" : "jednorazowa", t.status_nazwa || t.status,
    salesCsvAmount(t.kwota, t.waluta), t.waluta, salesCsvAmount(t.kwota_pln, "PLN"), t.kurs ? String(t.kurs).replace(".", ",") : "", t.zwrocono ? salesCsvAmount(t.zwrocono, t.waluta) : "", t.klient, t.blad || "", t.id,
  ]));
}

export function salesCsvName(filter, today) {
  const parts = ["sprzedaz", filter.okres === "miesiac" ? "miesiac" : (filter.okres === "wszystko" ? "caly-okres" : filter.okres + (/^\d+$/.test(filter.okres) ? "-dni" : ""))];
  if (filter.platforma) parts.push(filter.platforma);
  if (filter.status) parts.push(filter.status);
  parts.push(today);
  return parts.join("-") + ".csv";
}

/* ---------- Świeżość, źródła, konwersja ---------- */
/* Opis dla wskaźnika świeżości szkieletu strony: `at` w milisekundach z czasu odczytu usługi; dopisek, gdy usługa pokazuje ostatni odczyt po błędzie. */
export function salesFreshness(data, connected) {
  const fresh = data && data.swiezosc ? data.swiezosc : null;
  const note = data && data.blad_odswiezenia ? "Stripe nie odpowiedział: pokazuję ostatni odczyt" : (fresh && fresh.z_pamieci ? "ostatni odczyt serwera" : null);
  return { at: fresh && Number.isFinite(fresh.pobrano) ? Math.round(fresh.pobrano * 1000) : null, source: "auto", connected, note };
}

export const SALES_SOURCE_LEVELS = { ok: "ok", unset: "neutralna", "no-access": "uwaga", error: "krytyczne", "server-unavailable": "krytyczne", "sales-disabled": "neutralna" };
const SOURCE_LABELS = {
  ok: "Działa", unset: "Wyłączone", "no-access": "Brak dostępu", error: "Błąd", "server-unavailable": "Serwer niedostępny", "sales-disabled": "Wyłączone",
  "stripe-no-key": "Brak klucza", "stripe-full-key": "Klucz pełny", "stripe-bad-key": "Zły klucz",
};

export function salesSourceLevel(state) {
  return SALES_SOURCE_LEVELS[state] || "krytyczne";
}

export function salesSourceLabel(state) {
  return SOURCE_LABELS[state] || "Brak odczytu";
}

export function salesModeLabel(mode) {
  if (mode === "test") return "Tryb testowy";
  if (mode === "live") return "Produkcja";
  return mode === "mieszany" ? "Dane mieszane" : "Tryb nieznany";
}

export const SALES_TEST_MODE_TEXT = "Tryb testowy Stripe: kwoty i płatności pochodzą z konta testowego, a nie z prawdziwej sprzedaży firmy.";

export function salesConversionText(row) {
  if (row.konwersja_proc === null || row.konwersja_proc === undefined) return "—";
  return row.konwersja_proc.toLocaleString("pl-PL", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + "%";
}

export function salesShareText(percent) {
  return (Number.isFinite(percent) ? percent : 0) + "%";
}
