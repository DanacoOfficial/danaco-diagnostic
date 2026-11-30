// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy modelu strony „Sprzedaż” (bez DOM): kwoty, zmiany procentowe, filtry w adresie, kafelki, geometria wykresu, eksport CSV, świeżość.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../template/components/sales/sales-model.js";

const nbsp = (text) => text.replace(/[\u00a0\u202f]/g, " ");

test("kwoty: złote, waluty obce, bez dziesiętnych i brak wartości", () => {
  assert.equal(nbsp(m.salesPln(14900)), "149,00 zł");
  assert.equal(nbsp(m.salesPln(123456)), "1234,56 zł", "cztery cyfry bez separatora tysięcy (zasada pl-PL)");
  assert.equal(nbsp(m.salesPln(1234567)), "12 345,67 zł");
  assert.equal(nbsp(m.salesPln(-1050)), "-10,50 zł");
  assert.equal(m.salesPln(null), "—");
  assert.equal(m.salesPln(undefined), "—");
  assert.match(nbsp(m.salesMoney(2000, "usd")), /^20,00\s?USD$/);
  assert.match(nbsp(m.salesMoney(1500, "JPY")), /1\s?500/);
  assert.equal(m.salesCurrencyDivisor("jpy"), 1);
  assert.equal(m.salesCurrencyDivisor("KWD"), 1000);
  assert.equal(m.salesCurrencyDivisor("PLN"), 100);
  assert.equal(nbsp(m.salesMoney(1234, "ZZ")), "12,34 ZZ", "niepoprawny kod waluty nie wywraca widoku");
});

test("zmiana względem poprzedniego okresu", () => {
  assert.equal(m.salesChange(12), "+12%");
  assert.equal(m.salesChange(-5), "−5%");
  assert.equal(m.salesChange(0), "bez zmian");
  assert.equal(m.salesChange(231.2), "+231%");
  assert.equal(m.salesChange(null), null);
  assert.equal(m.salesChange(undefined), null);
  assert.equal(nbsp(m.salesChange(12345)), "+12 345%");
});

test("filtr z adresu: wartości domyślne, poprawne i odrzucone", () => {
  assert.deepEqual(m.salesFilterFromQuery(""), m.SALES_DEFAULT_FILTER);
  const f = m.salesFilterFromQuery("?okres=7&platforma=lex&status=nieudana&q=%20abc%20&sortuj=-kwota_pln&strona=3&na_stronie=50&panel=ch_123&rodzaj=subskrypcja&produkt=Nexus%20Pro");
  assert.deepEqual(f, { okres: "7", platforma: "lex", status: "nieudana", produkt: "Nexus Pro", rodzaj: "subskrypcja", q: "abc", sortuj: "-kwota_pln", strona: "3", na_stronie: "50", panel: "ch_123" });
  const zly = m.salesFilterFromQuery("okres=rok&status=x&rodzaj=y&sortuj=haslo&strona=0&na_stronie=7&panel=a%20b&platforma=Zle%20Id");
  assert.deepEqual(zly, m.SALES_DEFAULT_FILTER);
  assert.equal(m.salesFilterFromQuery("q=" + "x".repeat(300)).q.length, 100);
});

test("zapytanie adresu: tylko wartości różne od domyślnych i tylko pola karty", () => {
  const f = m.salesFilterFromQuery("?okres=7&status=nieudana&q=abc&panel=ch_1&strona=2");
  assert.equal(m.salesQuery(f, m.SALES_TAB_FIELDS.transakcje), "?okres=7&status=nieudana&q=abc&strona=2&panel=ch_1");
  assert.equal(m.salesQuery(f, m.SALES_TAB_FIELDS.przeglad), "?okres=7");
  assert.equal(m.salesQuery(m.SALES_DEFAULT_FILTER, m.SALES_TAB_FIELDS.transakcje), "");
  assert.equal(m.salesQuery(f, m.SALES_TAB_FIELDS.zrodla), "");
  assert.deepEqual(m.salesFilterFromQuery(m.salesQuery(f, m.SALES_TAB_FIELDS.transakcje)), f);
});

test("parametry zapytania do usługi nie niosą stanu panelu", () => {
  const f = m.salesFilterFromQuery("?okres=30&platforma=nexus&panel=ch_1&q=a");
  assert.deepEqual(m.salesApiParams(f), { okres: "30", platforma: "nexus", q: "a", sortuj: "-ts", strona: "1", na_stronie: "25" });
});

test("okres przeglądu to jeden z czterech okresów", () => {
  assert.equal(m.salesOverviewPeriod({ okres: "dzis" }), "dzis");
  assert.equal(m.salesOverviewPeriod({ okres: "wszystko" }), "30");
  assert.equal(m.salesTabFromState({ karta: "transakcje" }), "transakcje");
  assert.equal(m.salesTabFromState({ karta: "inna" }), "przeglad");
  assert.equal(m.salesTabFromState(null), "przeglad");
});

test("aktywne filtry listy mają polskie opisy i nazwy platform", () => {
  const f = m.salesFilterFromQuery("?platforma=lex&status=zwrocona&q=abc&produkt=Lex%20Pro");
  const active = m.salesActiveFilters(f, [{ id: "lex", nazwa: "Danaco Lex" }]);
  assert.deepEqual(active.map((a) => a.text), ["Platforma: Danaco Lex", "Status: Zwrócone", "Produkt: Lex Pro", "Szukane: „abc”"]);
  assert.deepEqual(active.map((a) => a.field), ["platforma", "status", "produkt", "q"]);
});

const PERIOD = {
  biezace: { przychod: 54320, transakcje: 7, sredni_koszyk: 9317, zwroty: 10900, zwroty_liczba: 2, nieudane: 1, nieudane_kwota: 4900, nowe: 2, odnowione: 1, anulowane: 1, mrr_nowe: 19900, mrr_utracone: 14900 },
  zmiany: { przychod: 231, transakcje: 250, nowe: null, odnowione: 0, anulowane: -50, zwroty: null, nieudane: null },
};

test("kafelki przeglądu: wartości, kontekst i porównanie", () => {
  const tiles = m.salesTiles(PERIOD, { razem: 34800, subskrypcje_aktywne: 2 });
  const by = Object.fromEntries(tiles.map((t) => [t.etykieta, t]));
  assert.equal(nbsp(by["Przychód"].wartosc), "543,20 zł");
  assert.equal(by["Przychód"].zmiana, "+231%");
  assert.equal(by["Transakcje"].wartosc, "7");
  assert.equal(nbsp(by["Średni koszyk"].wartosc), "93,17 zł");
  assert.equal(by["Zwroty"].kontekst, "2 zwroty");
  assert.equal(by["Nieudane płatności"].wartosc, "1");
  assert.equal(by["Nowe subskrypcje"].zmiana, null);
  assert.equal(by["Odnowione"].zmiana, "bez zmian");
  assert.equal(by["Anulowane"].zmiana, "−50%");
  assert.equal(nbsp(by["MRR"].wartosc), "348,00 zł");
  assert.equal(m.salesTiles(null, null).length, 0);
  assert.equal(by["Średni koszyk"].zmiana, undefined);
  const bez = m.salesTiles({ biezace: Object.assign({}, PERIOD.biezace, { sredni_koszyk: null, transakcje: 0 }), zmiany: {} }, null);
  assert.equal(bez.find((t) => t.etykieta === "Średni koszyk").wartosc, null);
  assert.equal(bez.find((t) => t.etykieta === "MRR"), undefined);
});

test("kafelki subskrypcji", () => {
  const tiles = m.salesMrrTiles({ razem: 34800, subskrypcje_aktywne: 2, zalegle: 0, probne: 1 }, PERIOD);
  assert.deepEqual(tiles.map((t) => t.etykieta), ["MRR", "Nowe", "Odnowione", "Anulowane", "Zaległe", "Próbne"]);
  assert.equal(m.salesMrrTiles(null, PERIOD).length, 0);
  assert.equal(m.salesMrrTiles({ razem: 0, subskrypcje_aktywne: 0, zalegle: 0, probne: 0 }, null).length, 3);
});

test("wykres: słupki, linia poprzedniego okresu i wartości ujemne", () => {
  const points = [{ t: "2026-10-19", przychod: 1000, transakcje: 1, poprzedni: 500 }, { t: "2026-10-20", przychod: -300, transakcje: 0, poprzedni: 2000 }, { t: "2026-10-21", przychod: 2000, transakcje: 2, poprzedni: null }];
  const g = m.salesChart(points, 600, 150);
  assert.equal(g.n, 3);
  assert.equal(g.bars.length, 3);
  assert.ok(g.max >= 2200);
  assert.ok(g.bars[0].height > 0 && g.bars[2].height > g.bars[0].height);
  assert.equal(g.bars[1].height, 0, "ujemny dzień rysuje się jako zero");
  assert.ok(g.bars.every((b) => b.y >= 0 && b.y + b.height <= 148.01));
  assert.equal(g.previousLine.split(" ").length, 2);
  assert.equal(m.salesChart([], 600, 150).n, 0);
  assert.equal(m.salesChart([{ t: "2026-10-19", przychod: 0, transakcje: 0, poprzedni: null }], 600, 150).previousLine, null);
  assert.equal(m.salesNiceMax(0), 1);
  assert.equal(m.salesNiceMax(2200), 5000);
  assert.equal(m.salesNiceMax(950), 1000);
});

test("opisy punktów wykresu", () => {
  const tekst = nbsp(m.salesChartPointText({ t: "2026-10-21 09", przychod: 14900, transakcje: 1, poprzedni: 0 }, "godzina"));
  assert.equal(tekst, "09:00: 149,00 zł, 1 transakcji, poprzednio 0,00 zł");
  assert.match(m.salesChartLabel({ t: "2026-10-21" }, "dzien"), /21/);
});

test("CSV: nagłówek, kwoty z przecinkiem, brak kursu i brak danych osobowych", () => {
  const rows = m.salesCsvRows([
    { id: "ch_1", ts: 1792569600, platforma: "nexus", platforma_nazwa: "Danaco Nexus", produkt: "Nexus Pro", rodzaj: "subskrypcja", status: "udana", status_nazwa: "Udana", kwota: 14900, waluta: "PLN", kwota_pln: 14900, kurs: null, zwrocono: 0, klient: "ja***@e***.com", blad: null },
    { id: "ch_2", ts: 1792400000, platforma: "inne", produkt: "Zakup", rodzaj: "jednorazowa", status: "nieudana", kwota: 2000, waluta: "USD", kwota_pln: null, kurs: null, zwrocono: 500, klient: "gość", blad: "Karta odrzucona" },
    { id: "ch_3", ts: 1792400000, platforma: "inne", produkt: "Zakup", rodzaj: "jednorazowa", status: "udana", kwota: 1500, waluta: "JPY", kwota_pln: 40, kurs: "0.027", zwrocono: 0, klient: "gość", blad: null },
  ]);
  assert.deepEqual(rows[0], m.SALES_CSV_HEADER);
  assert.equal(rows.length, 4);
  assert.deepEqual(rows[1].slice(1, 12), ["Danaco Nexus", "Nexus Pro", "subskrypcja", "Udana", "149,00", "PLN", "149,00", "", "", "ja***@e***.com", ""]);
  assert.deepEqual(rows[2].slice(5, 12), ["20,00", "USD", "", "", "5,00", "gość", "Karta odrzucona"]);
  assert.deepEqual(rows[3].slice(5, 9), ["1500", "JPY", "0,40", "0,027"]);
  assert.match(rows[1][0], /^2026-10-\d\d \d\d:\d\d:\d\d$/);
  assert.equal(rows[1][12], "ch_1");
  assert.ok(!JSON.stringify(rows).includes("@example"));
});

test("nazwa pliku CSV opisuje okres i filtry", () => {
  assert.equal(m.salesCsvName(m.salesFilterFromQuery("?okres=7"), "2026-10-21"), "sprzedaz-7-dni-2026-10-21.csv");
  assert.equal(m.salesCsvName(m.salesFilterFromQuery("?okres=miesiac&platforma=lex&status=nieudana"), "2026-10-21"), "sprzedaz-miesiac-lex-nieudana-2026-10-21.csv");
  assert.equal(m.salesCsvName(m.salesFilterFromQuery("?okres=wszystko"), "2026-10-21"), "sprzedaz-caly-okres-2026-10-21.csv");
});

test("świeżość: czas odczytu usługi w milisekundach i dopiski", () => {
  assert.deepEqual(m.salesFreshness({ swiezosc: { pobrano: 1792569600.5 } }, true), { at: 1792569600500, source: "auto", connected: true, note: null });
  assert.equal(m.salesFreshness({ swiezosc: { pobrano: 10 }, blad_odswiezenia: "x" }, true).note, "Stripe nie odpowiedział: pokazuję ostatni odczyt");
  assert.equal(m.salesFreshness({ swiezosc: { pobrano: 10, z_pamieci: true } }, true).note, "ostatni odczyt serwera");
  assert.deepEqual(m.salesFreshness(null, false), { at: null, source: "auto", connected: false, note: null });
});

test("źródła: poziomy i etykiety stanów, tryb Stripe", () => {
  assert.equal(m.salesSourceLevel("ok"), "ok");
  assert.equal(m.salesSourceLevel("unset"), "neutralna");
  assert.equal(m.salesSourceLevel("stripe-no-key"), "krytyczne");
  assert.equal(m.salesSourceLabel("stripe-no-key"), "Brak klucza");
  assert.equal(m.salesSourceLabel("coś-nowego"), "Brak odczytu");
  assert.equal(m.salesModeLabel("test"), "Tryb testowy");
  assert.equal(m.salesModeLabel("live"), "Produkcja");
  assert.equal(m.salesModeLabel("mieszany"), "Dane mieszane");
});

test("konwersja: pusta wartość to kreska, a nie zero", () => {
  assert.equal(m.salesConversionText({ konwersja_proc: null }), "—");
  assert.equal(nbsp(m.salesConversionText({ konwersja_proc: 7.5 })), "7,50%");
  assert.equal(m.salesShareText(12), "12%");
  assert.equal(m.salesShareText(undefined), "0%");
});

test("odmiana liczby zwrotów: 1 zwrot, 2 zwroty, 5 zwrotów, 12 zwrotów, 22 zwroty", () => {
  assert.deepEqual([0, 1, 2, 4, 5, 11, 12, 14, 21, 22, 25].map(m.salesReturnsWord), ["zwrotów", "zwrot", "zwroty", "zwroty", "zwrotów", "zwrotów", "zwrotów", "zwrotów", "zwrotów", "zwroty", "zwrotów"]);
});
