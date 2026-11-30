// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy logiki widoków Danaco Config bez DOM: adresy, zgodność, przechwytywanie, formularz konfiguracji, grupowanie pól.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../template/common/config-model.js";
import { matchSegments, routeStateFromMatch } from "../../template/common/route-registry.js";

const BRAK = { widok: "brak" };

/* Adres po „danaco-config” rozbiera rejestr tras (dawna funkcja modelu była jego cienkim opakowaniem). */
function rozbierzTraseConfig(cz, brak) {
  const match = matchSegments(cz);
  return match && match.route.view.startsWith("danaco-config") ? routeStateFromMatch(match) : brak;
}

test("adres zakładki i miejsca: domyślna zakładka, zakładki z listy, miejsce i jego edycja", () => {
  assert.deepEqual(rozbierzTraseConfig(["danaco-config"], BRAK), { widok: "danaco-config", karta: "uruchomienia", klucz: "danaco-config|uruchomienia" });
  assert.equal(rozbierzTraseConfig(["danaco-config", "wersje"], BRAK).karta, "wersje");
  assert.equal(rozbierzTraseConfig(["danaco-config", "nie-ma"], BRAK), BRAK);
  assert.deepEqual(rozbierzTraseConfig(["danaco-config", "miejsce", "diagnostic/asystent"], BRAK), { widok: "danaco-config-miejsce", id: "diagnostic/asystent", klucz: "danaco-config-miejsce|diagnostic/asystent" });
  assert.equal(rozbierzTraseConfig(["danaco-config", "miejsce", "diagnostic/asystent", "edycja"], BRAK).widok, "danaco-config-edycja");
});

test("adres miejsca odrzuca złe identyfikatory i nadmiarowe człony", () => {
  for (const cz of [["danaco-config", "miejsce", "Duże/Litery"], ["danaco-config", "miejsce", "bez-ukosnika"], ["danaco-config", "miejsce", "a/b", "usun"], ["danaco-config", "miejsce", "a/b", "edycja", "x"], ["danaco-config", "miejsce"]]) {
    assert.equal(rozbierzTraseConfig(cz, BRAK), BRAK, JSON.stringify(cz));
  }
});

test("status zgodności: znane statusy mają poziom, nieznany spada do „nie oceniane”", () => {
  assert.equal(m.opisStatusu("niezgodne").poziom, "krytyczne");
  assert.equal(m.opisStatusu("poza-rejestrem").tekst, "Poza rejestrem");
  assert.equal(m.opisStatusu("nieznany").tekst, "Nie oceniane");
});

const MIEJSCA = [
  { id: "a/b", projekt: "a", funkcja: "Beta", serwer: "danaco-nexus", konto: "admin", model: "claude-opus-5-5", zgodnosc: { status: "zgodne" }, binarka: {} },
  { id: null, projekt: "inny", funkcja: "Obce", serwer: "danaco-server", konto: "agent", zgodnosc: { status: "poza-rejestrem" }, binarka: { rodzaj: "inna" } },
  { id: "c/d", projekt: "c", funkcja: "Alfa", serwer: "danaco-server", konto: "agent", model: "claude-haiku-5-5", zgodnosc: { status: "niezgodne" }, binarka: {} },
  { id: "e/f", projekt: "e", funkcja: "Zero", serwer: "danaco-nexus", zgodnosc: { status: "bez-uruchomien" }, binarka: {} },
];

test("liczby statusów i filtrowanie miejsc po statusie, serwerze i tekście", () => {
  assert.deepEqual(m.liczbyStatusow(MIEJSCA), { wszystkie: 4, zgodne: 1, "poza-rejestrem": 1, niezgodne: 1, "bez-uruchomien": 1 });
  assert.equal(m.filtrujMiejsca(MIEJSCA, { grupa: "niezgodne" }).length, 1);
  assert.equal(m.filtrujMiejsca(MIEJSCA, { serwer: "danaco-server" }).length, 2);
  assert.equal(m.filtrujMiejsca(MIEJSCA, { konto: "agent" }).length, 2, "filtr konta");
  assert.equal(m.filtrujMiejsca(MIEJSCA, { konto: "admin" })[0].id, "a/b");
  assert.equal(m.filtrujMiejsca(MIEJSCA, { konto: "wszystkie" }).length, 4);
  assert.equal(m.filtrujMiejsca(MIEJSCA, { tekst: "  HAIKU " })[0].id, "c/d");
  assert.equal(m.filtrujMiejsca(MIEJSCA, { grupa: "wszystkie", serwer: "wszystkie", tekst: "" }).length, 4);
  assert.equal(m.filtrujMiejsca(MIEJSCA, { tekst: "inna" })[0].funkcja, "Obce", "szukanie obejmuje rodzaj binarki");
});

test("sortowanie: niezgodne, poza rejestrem, zgodne, bez uruchomień; potem projekt i funkcja", () => {
  assert.deepEqual(m.sortujMiejsca(MIEJSCA).map((x) => x.funkcja), ["Alfa", "Obce", "Beta", "Zero"]);
  assert.equal(MIEJSCA[0].funkcja, "Beta", "oryginalna lista bez zmian");
});

test("przechwytywanie: tryby z poziomem i opisem, nieodczytane zdarzenia w opisie", () => {
  assert.equal(m.opisPrzechwytywania({ tryb: "zdarzenia+skan", nieodczytane_zdarzenia: 3 }).poziom, "ok");
  assert.match(m.opisPrzechwytywania({ tryb: "zdarzenia+skan", nieodczytane_zdarzenia: 3 }).opis, /Nieodczytane do tej pory: 3/);
  assert.equal(m.opisPrzechwytywania({ tryb: "skan", powod: "brak uprawnień" }).poziom, "uwaga");
  assert.match(m.opisPrzechwytywania({ tryb: "skan", powod: "brak uprawnień" }).opis, /brak uprawnień/);
  assert.equal(m.opisPrzechwytywania({ tryb: "przerwane" }).poziom, "krytyczne");
  assert.equal(m.opisPrzechwytywania({ tryb: "wylaczone" }).tekst, "Wyłączone");
  assert.equal(m.opisPrzechwytywania(undefined).tekst, "Brak danych");
});

test("naruszenia: sortowanie według wagi i serwera oraz liczniki, śmieci pomijane", () => {
  const lista = [{ poziom: "informacja", serwer: "b", klucz: "x" }, null, { poziom: "krytyczny", serwer: "b", klucz: "y" }, { poziom: "ostrzezenie", serwer: "a", klucz: "z" }, { poziom: "krytyczny", serwer: "a", klucz: "w" }];
  assert.deepEqual(m.naruszeniaPosortowane(lista).map((n) => n.klucz), ["w", "y", "z", "x"]);
  assert.deepEqual(m.liczbyNaruszen(lista), { krytyczny: 2, ostrzezenie: 1, informacja: 1 });
  assert.deepEqual(m.naruszeniaPosortowane(undefined), []);
});

test("wersje: poziom oceny i wynik testu staging", () => {
  assert.equal(m.poziomOcenyWersji({ kod: "brak-aktualizacji" }), "ok");
  assert.equal(m.poziomOcenyWersji({ kod: "przetestowana-mozna-wdrozyc" }), "info");
  assert.equal(m.poziomOcenyWersji({ kod: "inny", alarm: true }), "krytyczne");
  assert.equal(m.poziomOcenyWersji(null), "neutralna");
  assert.equal(m.wynikTestuStaging({ wynik: "zaliczony", pozycje_do_uwagi: [] }).tekst, "Zaliczony");
  assert.equal(m.wynikTestuStaging({ wynik: "zaliczony", pozycje_do_uwagi: [{}] }).tekst, "Zaliczony z uwagami");
  assert.equal(m.wynikTestuStaging({ wynik: "niezaliczony" }).poziom, "krytyczne");
  assert.equal(m.wynikTestuStaging(null).tekst, "Brak testu");
});

test("binarka wiersza: faktyczna z oceny, złożona z rejestru, przechwycona", () => {
  assert.deepEqual(m.binarkaWiersza({ zgodnosc: { binarka: { rodzaj: "code-cli", wersja: "2.1.296" } }, binarka: { etap: "produkcja" } }), { rodzaj: "Code CLI", wersja: "2.1.296", etap: "produkcja" });
  assert.deepEqual(m.binarkaWiersza({ zrodlo: "rejestr", zgodnosc: {}, binarka: { wersja_przypieta: "2.1.296", wersja_zlozona: "2.1.289", etap: "staging" } }), { rodzaj: "Code CLI", wersja: "2.1.289", etap: "staging" });
  assert.deepEqual(m.binarkaWiersza({ zgodnosc: {}, binarka: { rodzaj: "inna", wersja: "1.0.0" } }), { rodzaj: "Inna binarka", wersja: "1.0.0", etap: null });
});

const KATALOG = {
  opcje: { modele: [{ wartosc: "claude-opus-5-5", wysilki: ["low", "high"] }, { wartosc: "claude-haiku-5-5", wysilki: ["low"] }] },
  pola: [
    { pole: "nazwa", etykieta: "Nazwa", typ: "tekst", maks: 10, edytowalne: true },
    { pole: "model", etykieta: "Model", typ: "wybor", edytowalne: true },
    { pole: "wysilek", etykieta: "Wysiłek", typ: "wybor", pusty_dozwolony: true, edytowalne: true },
    { pole: "limity.czas_s", etykieta: "Limit czasu", typ: "liczba", min: 10, max: 86400, edytowalne: true },
    { pole: "narzedzia", etykieta: "Narzędzia", typ: "wielokrotny", wymagane: true, edytowalne: true },
    { pole: "konta", etykieta: "Konta", typ: "wielokrotny", kolejnosc: true, edytowalne: true },
    { pole: "agenci.wbudowani", etykieta: "Wbudowani", typ: "logiczny", edytowalne: true },
    { pole: "tresc.dynamiczne", etykieta: "Część zmienna", typ: "tekst", wielowierszowy: true, edytowalne: true },
    { pole: "zmienne", etykieta: "Zmienne", typ: "tekst", edytowalne: false, powod: "Wynika z profilu." },
  ],
};
const MIEJSCE = {
  id: "a/b", pola: { nazwa: "Asystent", model: "claude-opus-5-5", limity: { czas_s: 900 }, narzedzia: ["Read", "Bash"], konta: ["k1", "k2"], agenci: { wbudowani: false } },
  sekcje: [{ sekcja: "instrukcja", tresc: "Pracuj." }, { sekcja: "styl", tresc: "" }],
};

test("wartości początkowe formularza: tylko pola edytowalne, brak wartości to null, treść sekcji", () => {
  const p = m.poczatkoweWartosci(MIEJSCE, KATALOG);
  assert.equal(p.pola["limity.czas_s"], 900);
  assert.equal(p.pola.wysilek, null);
  assert.equal(p.pola["agenci.wbudowani"], false);
  assert.equal("zmienne" in p.pola, false);
  assert.deepEqual(p.tresc, { instrukcja: "Pracuj.", styl: "" });
});

test("zmiany formularza: bez zmian pusty wynik, zmienione pola i treść, normalizacja tekstu i liczby", () => {
  const p = m.poczatkoweWartosci(MIEJSCE, KATALOG);
  const kopia = () => JSON.parse(JSON.stringify(p));
  assert.equal(m.liczbaZmian(m.zmianyFormularza(p, kopia(), KATALOG)), 0);
  const b = kopia();
  b.pola.nazwa = "  Asystent   2  ";
  b.pola["limity.czas_s"] = "1200";
  b.pola.wysilek = "high";
  b.pola["agenci.wbudowani"] = true;
  b.tresc.styl = "\r\nKrótko.\r\n";
  b.tresc.instrukcja = "Pracuj.\n";
  assert.deepEqual(m.zmianyFormularza(p, b, KATALOG), { pola: { nazwa: "Asystent 2", "limity.czas_s": 1200, wysilek: "high", "agenci.wbudowani": true }, tresc: { styl: "Krótko." } });
});

test("zmiany formularza: kolejność liczy się tylko tam, gdzie pole jest uporządkowane", () => {
  const p = m.poczatkoweWartosci(MIEJSCE, KATALOG);
  const b = JSON.parse(JSON.stringify(p));
  b.pola.narzedzia = ["Bash", "Read"];
  b.pola.konta = ["k2", "k1"];
  assert.deepEqual(Object.keys(m.zmianyFormularza(p, b, KATALOG).pola), ["konta"]);
  assert.equal(m.rownaWartosc(["a", "b"], ["b", "a"], false), true);
  assert.equal(m.rownaWartosc(["a", "b"], ["b", "a"], true), false);
  assert.equal(m.rownaWartosc(null, [], false), false);
});

test("zmiany formularza: wyczyszczenie pola tekstowego i liczbowego daje null", () => {
  const p = m.poczatkoweWartosci(MIEJSCE, KATALOG);
  const b = JSON.parse(JSON.stringify(p));
  b.pola["limity.czas_s"] = "";
  b.pola.nazwa = "   ";
  assert.deepEqual(m.zmianyFormularza(p, b, KATALOG).pola, { "limity.czas_s": null, nazwa: null });
});

test("kontrola pól przed wysłaniem: zakres liczby, długość tekstu, nazwa, lista wymagana, wysiłek modelu", () => {
  const p = m.poczatkoweWartosci(MIEJSCE, KATALOG);
  const b = JSON.parse(JSON.stringify(p));
  assert.deepEqual(m.bledyFormularza(b, KATALOG), {});
  b.pola["limity.czas_s"] = "5";
  b.pola.nazwa = "x".repeat(11);
  b.pola.narzedzia = [];
  b.pola.model = "claude-haiku-5-5";
  b.pola.wysilek = "high";
  const bledy = m.bledyFormularza(b, KATALOG);
  assert.match(bledy["limity.czas_s"], /od 10 do 86400/);
  assert.match(bledy.nazwa, /Najwyżej 10 znaków/);
  assert.match(bledy.narzedzia, /co najmniej jedną/);
  assert.match(bledy.wysilek, /nie jest dostępny/);
  b.pola["limity.czas_s"] = "10.5";
  assert.match(m.bledyFormularza(b, KATALOG)["limity.czas_s"], /całkowitą/);
  b.pola.nazwa = " ";
  assert.match(m.bledyFormularza(b, KATALOG).nazwa, /nie może być pusta/);
});

test("wysiłki modelu: lista z katalogu albo null dla nieznanego modelu", () => {
  assert.deepEqual(m.wysilkiModelu(KATALOG, "claude-haiku-5-5"), ["low"]);
  assert.equal(m.wysilkiModelu(KATALOG, "inny"), null);
});

test("pola miejsca: spłaszczenie do ścieżek z kropką i etykiety z katalogu", () => {
  assert.deepEqual(m.splaszczPola({ a: 1, b: { c: [1, 2], d: { e: "x" } }, f: null }), [["a", 1], ["b.c", [1, 2]], ["b.d.e", "x"], ["f", null]]);
  assert.equal(m.etykietyPol(KATALOG)["limity.czas_s"], "Limit czasu");
  assert.deepEqual(m.etykietyPol(null), {});
});

test("wyświetlanie wartości: logiczne, listy, puste", () => {
  assert.equal(m.pokazWartosc(true), "tak");
  assert.equal(m.pokazWartosc(["a", "b"]), "a, b");
  assert.equal(m.pokazWartosc([]), "(pusto)");
  assert.equal(m.pokazWartosc(null), "(brak)");
  assert.equal(m.pokazWartosc(""), "(pusto)");
  assert.equal(m.pokazWartosc(30), "30");
});

test("grupy pól formularza: znane grupy w stałej kolejności, nowe pola w „Pozostałych”, nieedytowalne osobno", () => {
  const katalog = { pola: [...KATALOG.pola, { pole: "nowe.field", etykieta: "Nowe", typ: "tekst", edytowalne: true }] };
  const { grupy, tylkoDoOdczytu } = m.grupujPola(katalog);
  assert.deepEqual(grupy.map((g) => g.id), ["podstawowe", "model", "uprawnienia", "konta", "pozostale"]);
  assert.deepEqual(grupy[0].pola.map((p) => p.pole), ["nazwa"]);
  assert.deepEqual(tylkoDoOdczytu.map((p) => p.pole), ["zmienne"]);
});

test("miejsca rejestru: powtórzenia z dwóch serwerów to jedna pozycja z najgorszą zgodnością", () => {
  const wynik = m.miejscaRejestru([
    { id: "a/b", projekt: "a", funkcja: "Beta", serwer: "danaco-nexus", zgodnosc: { status: "zgodne" } },
    { id: null, projekt: "x", funkcja: "Obce", serwer: "danaco-nexus", zgodnosc: { status: "poza-rejestrem" } },
    { id: "a/b", projekt: "a", funkcja: "Beta", serwer: "danaco-server", zgodnosc: { status: "niezgodne" } },
    { id: "a/a", projekt: "a", funkcja: "Alfa", serwer: "danaco-nexus", zgodnosc: { status: "bez-uruchomien" } },
  ]);
  assert.deepEqual(wynik.map((x) => x.id), ["a/a", "a/b"]);
  assert.deepEqual(wynik[1].serwery, ["danaco-nexus", "danaco-server"]);
  assert.equal(wynik[1].status, "niezgodne");
});

test("autor zmiany: znani autorzy i nieznany jako „poza panelem”", () => {
  assert.equal(m.opisAutora("agent").tekst, "Agent");
  assert.equal(m.opisAutora("danaco_official").poziom, "info");
  assert.equal(m.opisAutora("ktoś").tekst, "Poza panelem");
});

test("nazwa elementu profilu: znana z listy, nieznana z wielką literą", () => {
  assert.equal(m.etykietaElementu("tryb uprawnień"), "Tryb uprawnień");
  assert.equal(m.etykietaElementu("nowy element"), "Nowy element");
});

test("porównanie tablic bez kolejności liczy powtórzenia: [a,a,b] i [a,b,b] różnią się", () => {
  assert.equal(m.rownaWartosc(["a", "a", "b"], ["a", "b", "b"], false), false);
  assert.equal(m.rownaWartosc(["a", "b", "b"], ["b", "a", "b"], false), true);
  assert.equal(m.rownaWartosc(["a", "a"], ["a"], false), false);
  assert.equal(m.rownaWartosc([], [], false), true);
});

test("zmiana pola wielokrotnego z powtórzeniami jest wykrywana", () => {
  const katalog = { pola: [{ pole: "konta", typ: "wielokrotny", edytowalne: true }] };
  const poczatek = { pola: { konta: ["a", "a", "b"] }, tresc: {} };
  const zmiana = m.zmianyFormularza(poczatek, { pola: { konta: ["a", "b", "b"] }, tresc: {} }, katalog);
  assert.deepEqual(zmiana.pola, { konta: ["a", "b", "b"] });
});

const OPCJE = [{ wartosc: "a" }, { wartosc: "b" }, { wartosc: "c" }];

test("przełączanie pozycji bez kolejności zachowuje wartości spoza katalogu opcji", () => {
  assert.deepEqual(m.przelaczWartosc(["a", "stara"], OPCJE, "c", true, false), ["a", "c", "stara"]);
  assert.deepEqual(m.przelaczWartosc(["stara", "a", "c"], OPCJE, "a", false, false), ["c", "stara"]);
  assert.deepEqual(m.przelaczWartosc(["c", "a"], OPCJE, "b", true, false), ["a", "b", "c"]);
  assert.deepEqual(m.przelaczWartosc(["stara"], OPCJE, "stara", false, false), []);
});

test("przełączanie pozycji z kolejnością dopisuje na końcu i nie przestawia reszty", () => {
  assert.deepEqual(m.przelaczWartosc(["c", "stara", "a"], OPCJE, "b", true, true), ["c", "stara", "a", "b"]);
  assert.deepEqual(m.przelaczWartosc(["c", "a"], OPCJE, "a", true, true), ["c", "a"]);
  assert.deepEqual(m.przelaczWartosc(["c", "stara", "a"], OPCJE, "a", false, true), ["c", "stara"]);
});

test("przełączenie pozycji nie zmienia zapisanej wartości spoza listy w podglądzie zmian", () => {
  const katalog = { pola: [{ pole: "konta", typ: "wielokrotny", edytowalne: true, opcje: OPCJE }] };
  const poczatek = { pola: { konta: ["a", "stara"] }, tresc: {} };
  const wlaczone = m.przelaczWartosc(poczatek.pola.konta, OPCJE, "b", true, false);
  const wylaczone = m.przelaczWartosc(wlaczone, OPCJE, "b", false, false);
  assert.deepEqual(m.zmianyFormularza(poczatek, { pola: { konta: wylaczone }, tresc: {} }, katalog).pola, {});
  assert.deepEqual(m.zmianyFormularza(poczatek, { pola: { konta: wlaczone }, tresc: {} }, katalog).pola, { konta: ["a", "b", "stara"] });
});

test("wartości spoza listy opcji: tylko zapisane i nieznane w katalogu", () => {
  assert.deepEqual(m.wartosciSpozaListy(OPCJE, ["a", "x", "y"]), ["x", "y"]);
  assert.deepEqual(m.wartosciSpozaListy(undefined, ["x"]), ["x"]);
  assert.deepEqual(m.wartosciSpozaListy(OPCJE, null), []);
});

test("wpisy terytorium: ścieżka musi być pełna, prosta, bez „..” i bez powtórzeń", () => {
  assert.equal(m.bladWpisu("sciezki", "/danaco-server/danaco-projects/x", []), null);
  assert.equal(m.bladWpisu("sciezki", "  /tmp/a  ", ["/tmp/b"]), null);
  for (const zle of ["", "  ", "wzgledna/a", "/a/../b", "/a//b", "/a/b/", "/a/./b", "/a/.", "/", "/z spacja", "/" + "x".repeat(5000)]) {
    assert.notEqual(m.bladWpisu("sciezki", zle, []), null, JSON.stringify(zle.slice(0, 20)));
  }
  assert.match(m.bladWpisu("sciezki", "/a/../b", []), /\.\./);
  assert.match(m.bladWpisu("sciezki", "/tmp/a", ["/tmp/a"]), /już na liście/);
});

test("wpisy terytorium: adres sieciowy to IP, sieć CIDR albo nazwa symboliczna", () => {
  for (const dobry of ["10.0.0.0/8", "127.0.0.1", "192.168.1.10/24", "::1", "fe80::/10", "2001:db8::1/64", "localhost", "link-local", "multicast"]) {
    assert.equal(m.bladWpisu("adresy", dobry, []), null, dobry);
  }
  for (const zly of ["nie-adres", "10.0.0.256", "10.0.0.0/33", "http://x", "1:2", "2001:db8::/129"]) {
    assert.notEqual(m.bladWpisu("adresy", zly, []), null, zly);
  }
  assert.match(m.bladWpisu("adresy", "10.0.0.1", ["10.0.0.1"]), /już na liście/);
});

test("lista wpisów: brak pola w pliku i pusta lista to ta sama wartość, dodanie i usunięcie są zmianą", () => {
  const katalog = { pola: [{ pole: "terytorium.zapis", typ: "sciezki", edytowalne: true, pusty_dozwolony: true }] };
  const brak = { pola: { "terytorium.zapis": null }, tresc: {} };
  assert.deepEqual(m.zmianyFormularza(brak, { pola: { "terytorium.zapis": [] }, tresc: {} }, katalog).pola, {});
  assert.deepEqual(m.zmianyFormularza(brak, { pola: { "terytorium.zapis": ["/tmp/a"] }, tresc: {} }, katalog).pola, { "terytorium.zapis": ["/tmp/a"] });
  const jest = { pola: { "terytorium.zapis": ["/tmp/a"] }, tresc: {} };
  assert.deepEqual(m.zmianyFormularza(jest, { pola: { "terytorium.zapis": [] }, tresc: {} }, katalog).pola, { "terytorium.zapis": [] });
});

test("niedodany wpis blokuje podgląd z powodem, a poprawny dodany wpis nie jest błędem", () => {
  const opis = { pole: "terytorium.zapis", typ: "sciezki", edytowalne: true, pusty_dozwolony: true };
  assert.equal(m.bladPola(opis, ["/tmp/a"], { pola: {}, wpisy: {} }, {}), null);
  assert.match(m.bladPola(opis, [], { pola: {}, wpisy: { "terytorium.zapis": "/tmp/b" } }, {}), /nie został dodany/);
  assert.match(m.bladPola(opis, [], { pola: {}, wpisy: { "terytorium.zapis": "b" } }, {}), /pełna/);
  assert.match(m.bladPola(opis, ["/tmp/b"], { pola: {}, wpisy: { "terytorium.zapis": "/tmp/b" } }, {}), /już na liście/);
  assert.equal(m.bladPola(opis, [], { pola: {}, wpisy: { "terytorium.zapis": "  " } }, {}), null);
  assert.match(m.bladPola(opis, ["/tmp/a"], { pola: { "terytorium.zakres": "serwer" }, wpisy: {} }, {}), /Zakres „serwer” nie ma własnych wpisów/);
  assert.equal(m.bladPola(opis, ["/tmp/a"], { pola: { "terytorium.zakres": "projekt" }, wpisy: {} }, {}), null);
  const wysilek = { pole: "wysilek", typ: "wybor" };
  assert.match(m.bladPola(wysilek, "high", { pola: {}, wpisy: {} }, {}), /Wysiłek wymaga wybranego modelu/);
  assert.equal(m.bladPola(wysilek, "high", { pola: { rodzaj: "agent" }, wpisy: {} }, {}), null);
});
