// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Edytor plików w trybie porcjowym: okno fragmentu, łaty, porcje wysyłania, przesunięcia, zakończenia wierszy, komunikaty (bez DOM).
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../template/components/file-editor/file-editor-chunked-model.js";

const kodujUtf8 = (s) => Buffer.from(s, "utf8");

function okno(przesuniecie, tresc, opcje) {
  return m.noweOkno({ przesuniecie, dlugosc: kodujUtf8(tresc).length, poczatek: przesuniecie === 0, koniec: false, rodzaj: "text", tresc, wiersze_w_oknie: (tresc.match(/\n/g) || []).length, ...(opcje || {}) });
}

test("stałe trybu porcjowego zgadzają się z zapleczem", () => {
  assert.equal(m.PROG_TRYBU_PORCJOWEGO_B, 2 * 1024 * 1024);
  assert.equal(m.LIMIT_PLIKU_B, 1073741824);
  assert.equal(m.PORCJA_MAKS_B, 8388608);
  assert.equal(m.OKNO_MAKS_B, 1048576);
  assert.equal(m.LAT_MAKS, 200);
});

test("bajty UTF-8 zgadzają się z kodowaniem dla znaków 1-, 2-, 3- i 4-bajtowych oraz pojedynczej pary zastępczej", () => {
  for (const s of ["", "abc", "zażółć gęślą jaźń", "€ ¥ ₿", "😀 a 😀", "a\u0000b\r\n", "𝄞"]) assert.equal(m.bajtyUtf8(s), kodujUtf8(s).length, s);
  assert.equal(m.bajtyUtf8("\ud800"), 3);
});

test("podział na porcje: każda do limitu bajtów, na granicy znaku, po złożeniu daje ten sam tekst", () => {
  const tekst = "zażółć gęślą 😀 €\n".repeat(500);
  for (const limit of [4, 5, 7, 16, 100, 1000, 100000]) {
    const porcje = m.podzielNaPorcje(tekst, limit);
    assert.equal(porcje.join(""), tekst, "limit " + limit);
    for (const p of porcje) {
      assert.ok(m.bajtyUtf8(p) <= Math.max(4, limit), "porcja " + m.bajtyUtf8(p) + " > " + limit);
      assert.ok(!/[\ud800-\udbff]$/.test(p) && !/^[\udc00-\udfff]/.test(p), "rozdzielona para zastępcza");
      assert.equal(kodujUtf8(p).toString("utf8"), p);
    }
  }
  assert.deepEqual(m.podzielNaPorcje("", 10), []);
  assert.deepEqual(m.podzielNaPorcje("abc", 8 * 1024 * 1024), ["abc"]);
});

test("porcja o rozmiarze 8 MiB mieści się w limicie, a tekst o 1 bajt większy jest dzielony na dwie", () => {
  const dokladnie = "a".repeat(m.PORCJA_MAKS_B);
  assert.equal(m.podzielNaPorcje(dokladnie, m.PORCJA_MAKS_B).length, 1);
  assert.equal(m.podzielNaPorcje(dokladnie + "b", m.PORCJA_MAKS_B).length, 2);
  const emoji = "😀".repeat(m.PORCJA_MAKS_B / 4 + 1);
  const porcje = m.podzielNaPorcje(emoji, m.PORCJA_MAKS_B);
  assert.equal(porcje.length, 2);
  assert.ok(porcje.every((p) => m.bajtyUtf8(p) <= m.PORCJA_MAKS_B));
});

test("indeks znaku dla bajtu: granice znaków i pary zastępcze", () => {
  const t = "aż😀b";
  assert.equal(m.indeksZnakuDlaBajtu(t, 0), 0);
  assert.equal(m.indeksZnakuDlaBajtu(t, 1), 1);
  assert.equal(m.indeksZnakuDlaBajtu(t, 2), 1);
  assert.equal(m.indeksZnakuDlaBajtu(t, 3), 2);
  assert.equal(m.indeksZnakuDlaBajtu(t, 6), 2);
  assert.equal(m.indeksZnakuDlaBajtu(t, 7), 4);
  assert.equal(m.indeksZnakuDlaBajtu(t, 999), 5);
});

test("zakończenia wierszy: rozpoznanie, normalizacja jak w polu tekstowym i powrót do zakończeń pliku", () => {
  assert.equal(m.rozpoznajSeparator("a\nb\n"), "lf");
  assert.equal(m.rozpoznajSeparator("a\r\nb\r\n"), "crlf");
  assert.equal(m.rozpoznajSeparator("a\rb\r"), "cr");
  assert.equal(m.rozpoznajSeparator("a\r\nb\n"), "mieszane");
  assert.equal(m.rozpoznajSeparator("bez wierszy"), "lf");
  assert.equal(m.naLf("a\r\nb\rc\n"), "a\nb\nc\n");
  assert.equal(m.zLf("a\nb\n", "crlf"), "a\r\nb\r\n");
  assert.equal(m.zLf("a\nb\n", "cr"), "a\rb\r");
  assert.equal(m.zLf("a\nb\n", "lf"), "a\nb\n");
  const crlf = "x\r\ny\r\nz";
  assert.equal(m.zLf(m.naLf(crlf), "crlf"), crlf);
  assert.equal(m.indeksWTekscieLf("a\r\nb\r\nc", 6), 4);
});

test("liczby z odstępami i przesunięcia: dziesiętne, szesnastkowe i z przyrostkami", () => {
  assert.equal(m.liczbaZOdstepami(1234567), "1 234 567");
  assert.equal(m.liczbaZOdstepami(12), "12");
  assert.deepEqual(m.parsujPrzesuniecie("1 234"), { ok: true, wartosc: 1234 });
  assert.deepEqual(m.parsujPrzesuniecie("0x1F4"), { ok: true, wartosc: 500 });
  assert.deepEqual(m.parsujPrzesuniecie("512K"), { ok: true, wartosc: 524288 });
  assert.deepEqual(m.parsujPrzesuniecie("1,5 MiB"), { ok: true, wartosc: 1572864 });
  assert.deepEqual(m.parsujPrzesuniecie("2g"), { ok: true, wartosc: 2147483648 });
  for (const zle of ["", "abc", "-5", "1.2.3", "0xZZ", "12 foo", "99999999999999999999"]) assert.equal(m.parsujPrzesuniecie(zle).ok, false, zle);
  assert.deepEqual(m.parsujNumerWiersza(" 42 "), { ok: true, wartosc: 42 });
  for (const zle of ["0", "-1", "1.5", "", "x"]) assert.equal(m.parsujNumerWiersza(zle).ok, false, zle);
});

test("opis zakresu podaje bajty, rozmiar i procent", () => {
  assert.equal(m.opisZakresu({ przesuniecie: 0, dlugosc: 524288 }, 1048576), "Bajty 0 – 524 288 z 1 048 576 (50%)");
  assert.equal(m.opisZakresu({ przesuniecie: 1000, dlugosc: 24 }, 3000), "Bajty 1 000 – 1 024 z 3 000 (34,1%)");
  assert.equal(m.opisZakresu(null, 10), "");
});

test("okno z odpowiedzi serwera: tekst bazowy bez CR, zakończenia pliku, rodzaj i hex", () => {
  const o = okno(100, "a\r\nb\r\n", { wiersz_poczatku: 7 });
  assert.equal(o.bazowa, "a\nb\n");
  assert.equal(o.oryginal, "a\r\nb\r\n");
  assert.equal(o.separator, "crlf");
  assert.equal(o.wiersz, 7);
  assert.equal(o.wiersze, 2);
  const h = m.noweOkno({ przesuniecie: 0, dlugosc: 4, rodzaj: "binary", tresc: null, hex: [{ przesuniecie: 0, hex: "00 01", ascii: ".." }] });
  assert.equal(h.rodzaj, "binary");
  assert.equal(h.bazowa, "");
  assert.equal(h.hex.length, 1);
  assert.equal(m.noweOkno({ przesuniecie: 0, dlugosc: 1, rodzaj: "cokolwiek" }).rodzaj, "not-utf8");
});

test("łata powstaje przy zmianie okna, zastępuje się przy kolejnej zmianie i znika po przywróceniu pierwotnej treści", () => {
  const o = okno(0, "abc\ndef\n");
  let { lata, blad } = m.ustawLate([], o, "abc\nDEF\n");
  assert.equal(blad, null);
  assert.equal(lata.length, 1);
  assert.deepEqual([lata[0].przesuniecie, lata[0].dlugosc, lata[0].nowa, lata[0].oryginal], [0, 8, "abc\nDEF\n", "abc\ndef\n"]);
  ({ lata } = m.ustawLate(lata, o, "abc\nXYZ\n"));
  assert.equal(lata.length, 1);
  assert.equal(lata[0].nowa, "abc\nXYZ\n");
  ({ lata } = m.ustawLate(lata, o, "abc\ndef\n"));
  assert.deepEqual(lata, []);
});

test("łata zachowuje zakończenia wierszy pliku, a okno binarne nie tworzy łat", () => {
  const o = okno(10, "a\r\nb\r\n");
  const { lata } = m.ustawLate([], o, "a\nB\n");
  assert.equal(lata[0].nowa, "a\r\nB\r\n");
  assert.equal(m.opisLatDlaSerwera(lata)[0].dlugosc_nowego, 6);
  const binarne = m.noweOkno({ przesuniecie: 0, dlugosc: 4, rodzaj: "binary", hex: [] });
  assert.deepEqual(m.ustawLate([], binarne, "cokolwiek").lata, []);
});

test("łaty są posortowane po przesunięciu, a opis dla serwera liczy bajty nowej treści", () => {
  let lata = [];
  ({ lata } = m.ustawLate(lata, okno(5000, "zażółć\n"), "zażółć gęślą\n"));
  ({ lata } = m.ustawLate(lata, okno(100, "stare\n"), ""));
  ({ lata } = m.ustawLate(lata, okno(0, "x"), "😀"));
  assert.deepEqual(lata.map((l) => l.przesuniecie), [0, 100, 5000]);
  assert.deepEqual(m.opisLatDlaSerwera(lata), [
    { przesuniecie: 0, dlugosc_starego: 1, dlugosc_nowego: 4 },
    { przesuniecie: 100, dlugosc_starego: 6, dlugosc_nowego: 0 },
    { przesuniecie: 5000, dlugosc_starego: 11, dlugosc_nowego: kodujUtf8("zażółć gęślą\n").length },
  ]);
  const suma = m.sumaLat(lata);
  assert.equal(suma.liczba, 3);
  assert.equal(suma.bajtyStare, 18);
});

test("wstawka na końcu pliku to łata o długości zero", () => {
  const koniec = m.noweOkno({ przesuniecie: 1000, dlugosc: 0, koniec: true, rodzaj: "text", tresc: "" });
  const { lata } = m.ustawLate([], koniec, "dopisek\n");
  assert.deepEqual(m.opisLatDlaSerwera(lata), [{ przesuniecie: 1000, dlugosc_starego: 0, dlugosc_nowego: 8 }]);
});

test("limity łat: liczba i pamięć; lista zostaje bez zmian i jest powód po polsku", () => {
  let lata = [];
  for (let i = 0; i < m.LAT_MAKS; i += 1) ({ lata } = m.ustawLate(lata, okno(i * 10, "abc"), "xyz"));
  assert.equal(lata.length, m.LAT_MAKS);
  const odmowa = m.ustawLate(lata, okno(100000, "abc"), "xyz");
  assert.equal(odmowa.lata, lata);
  assert.match(odmowa.blad, /za dużo fragmentów/);
  const duza = "x".repeat(40 * 1024 * 1024);
  const pierwsza = m.ustawLate([], okno(0, "a"), duza);
  assert.equal(pierwsza.blad, null);
  const druga = m.ustawLate(pierwsza.lata, okno(100, "a"), duza);
  assert.match(druga.blad, /pamięci/);
  assert.equal(druga.lata, pierwsza.lata);
});

test("porcje do wysłania: numeracja ciągła przez łaty, indeks łaty, łata bez treści nie ma porcji", () => {
  const lata = [
    { przesuniecie: 0, dlugosc: 1, nowa: "a".repeat(10), oryginal: "x", bazowa: "x" },
    { przesuniecie: 50, dlugosc: 4, nowa: "", oryginal: "stare", bazowa: "stare" },
    { przesuniecie: 90, dlugosc: 2, nowa: "ąę".repeat(5), oryginal: "yy", bazowa: "yy" },
  ];
  const porcje = m.porcjeDoWyslania(lata, 8);
  assert.deepEqual(porcje.map((p) => p.numer), porcje.map((_, i) => i));
  assert.deepEqual([...new Set(porcje.map((p) => p.lata))], [0, 2]);
  assert.equal(porcje.filter((p) => p.lata === 0).map((p) => p.dane).join(""), "a".repeat(10));
  assert.equal(porcje.filter((p) => p.lata === 2).map((p) => p.dane).join(""), "ąę".repeat(5));
  assert.ok(porcje.every((p) => p.bajty <= 8 && p.bajty === kodujUtf8(p.dane).length));
});

test("plan odczytu: łata obejmująca miejsce jest pokazywana zamiast odczytu, a okno nie nachodzi na sąsiednie łaty", () => {
  const lata = [
    { przesuniecie: 1000, dlugosc: 500, nowa: "n", oryginal: "o", bazowa: "o" },
    { przesuniecie: 5000, dlugosc: 1000, nowa: "n", oryginal: "o", bazowa: "o" },
  ];
  assert.equal(m.planOdczytu(lata, 1200, "przod").zLaty, lata[0]);
  assert.equal(m.planOdczytu(lata, 1000, "przod").zLaty, lata[0]);
  assert.deepEqual(m.planOdczytu(lata, 0, "przod"), { zLaty: null, odMin: 0, koniecMaks: 1000 });
  assert.deepEqual(m.planOdczytu(lata, 1500, "przod"), { zLaty: null, odMin: 1500, koniecMaks: 5000 });
  assert.deepEqual(m.planOdczytu(lata, 6000, "przod"), { zLaty: null, odMin: 6000, koniecMaks: null });
  assert.equal(m.planOdczytu(lata, 1500, "tyl").zLaty, lata[0]);
  assert.equal(m.planOdczytu(lata, 1300, "tyl").zLaty, lata[0]);
  assert.deepEqual(m.planOdczytu(lata, 5000, "tyl"), { zLaty: null, odMin: 1500, koniecMaks: null });
  assert.deepEqual(m.planOdczytu(lata, 900, "tyl"), { zLaty: null, odMin: 0, koniecMaks: null });
  const wstawka = [{ przesuniecie: 300, dlugosc: 0, nowa: "x", oryginal: "", bazowa: "" }];
  assert.equal(m.planOdczytu(wstawka, 300, "przod").zLaty, wstawka[0]);
  assert.equal(m.planOdczytu(wstawka, 100, "przod").koniecMaks, 300);
});

test("żądanie odczytu: tylko potrzebne pola, granice z planu, wyrównanie, wersja", () => {
  assert.deepEqual(m.zadanieOdczytu(null, 0), { przesuniecie: 0, dlugosc: m.OKNO_DOMYSLNE_B });
  const cialo = m.zadanieOdczytu({ odMin: 100, koniecMaks: 900 }, 250.7, { kierunek: "tyl", wyrownaj: "znak", liczWiersze: true, wersja: "1-2-3-4", dlugosc: 4096 });
  assert.deepEqual(cialo, { przesuniecie: 250, dlugosc: 4096, kierunek: "tyl", od_min: 100, koniec_maks: 900, wyrownaj: "znak", licz_wiersze: true, zmieniono_ns: "1-2-3-4" });
});

test("nakładanie okna na łatę: tylko prawdziwe nakładanie przy innym przedziale", () => {
  const lata = [{ przesuniecie: 100, dlugosc: 50, nowa: "x", oryginal: "o", bazowa: "o" }];
  assert.equal(m.naklada(lata, { przesuniecie: 0, dlugosc: 100 }), false);
  assert.equal(m.naklada(lata, { przesuniecie: 150, dlugosc: 10 }), false);
  assert.equal(m.naklada(lata, { przesuniecie: 90, dlugosc: 20 }), true);
  assert.equal(m.naklada(lata, { przesuniecie: 100, dlugosc: 50 }), false);
  assert.equal(m.naklada(lata, { przesuniecie: 120, dlugosc: 10 }), true);
});

test("okno z łaty pokazuje jej nową treść, a pierwotna zostaje bazą do wykrycia przywrócenia", () => {
  const { lata } = m.ustawLate([], okno(40, "a\r\nb\r\n"), "a\nZ\n");
  const o = m.oknoZLaty(lata[0], 10000);
  assert.equal(o.startowa, "a\nZ\n");
  assert.equal(o.bazowa, "a\nb\n");
  assert.equal(o.zLaty, true);
  assert.deepEqual(m.ustawLate(lata, o, "a\nb\n").lata, []);
});

test("numer wiersza początku okna wynika z sąsiedniego okna, gdy przylegają", () => {
  const a = okno(0, "1\n2\n3\n", { wiersz_poczatku: 1 });
  const b = m.noweOkno({ przesuniecie: 6, dlugosc: 4, rodzaj: "text", tresc: "4\n5\n" });
  assert.equal(m.wyprowadzWiersz(a, b), 4);
  const przed = m.noweOkno({ przesuniecie: 0, dlugosc: 6, rodzaj: "text", tresc: "x\ny\n", wiersze_w_oknie: 2 });
  const dalej = okno(6, "4\n5\n", { wiersz_poczatku: 4 });
  assert.equal(m.wyprowadzWiersz(dalej, przed), 2);
  assert.equal(m.wyprowadzWiersz(a, m.noweOkno({ przesuniecie: 999, dlugosc: 1, rodzaj: "text", tresc: "x" })), null);
  assert.equal(m.wyprowadzWiersz(null, b), null);
});

test("podgląd szesnastkowy ma przesunięcie, bajty i znaki", () => {
  assert.deepEqual(m.wierszeHex([{ przesuniecie: 16, hex: "41 42 00", ascii: "AB." }]), ["00000010  41 42 00" + " ".repeat(47 - 8) + "  |AB.|"]);
  assert.deepEqual(m.wierszeHex(null), []);
});

test("tryb edycji: odmowa serwera, fragment binarny, nie-UTF-8 i mieszane zakończenia wierszy są tylko do odczytu z opisem", () => {
  const zapis = { zapis: { mozliwy: true } };
  assert.deepEqual(m.trybEdycji(zapis, okno(0, "a\n")), { tylko: false, powod: null, opis: null });
  const odmowa = m.trybEdycji({ zapis: { mozliwy: false, powod: "too-large", opis: "Plik ma ponad 1 GiB." } }, okno(0, "a"));
  assert.deepEqual([odmowa.tylko, odmowa.powod, odmowa.opis], [true, "too-large", "Plik ma ponad 1 GiB."]);
  assert.equal(m.trybEdycji(zapis, m.noweOkno({ przesuniecie: 0, dlugosc: 1, rodzaj: "binary" })).powod, "binary");
  assert.match(m.trybEdycji(zapis, m.noweOkno({ przesuniecie: 0, dlugosc: 1, rodzaj: "not-utf8" })).opis, /UTF-8/);
  assert.equal(m.trybEdycji(zapis, okno(0, "a\r\nb\n")).powod, "mixed-endings");
});

test("komunikaty błędów po polsku, z domyślnym tekstem dla nieznanych kodów", () => {
  assert.match(m.komunikatBledu("plik-zmieniony"), /zmienił się na serwerze/);
  assert.match(m.komunikatBledu("za-duzy"), /1 GiB/);
  assert.match(m.komunikatBledu("chunk-out-of-order"), /kolejności/);
  assert.equal(m.komunikatBledu("nieznany", "Własny tekst."), "Własny tekst.");
  assert.match(m.komunikatBledu("nieznany"), /dużym pliku/);
  assert.equal(m.czyTrybPorcjowy("za-duzy"), true);
  assert.equal(m.czyTrybPorcjowy("plik-binarny"), false);
});
