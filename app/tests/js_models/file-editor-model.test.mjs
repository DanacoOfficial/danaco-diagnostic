// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Edytor plików: logika kart, trybu tylko do odczytu, podsumowania podglądu zapisu i komunikatów (bez DOM).
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../template/components/file-editor/file-editor-model.js";

class Magazyn {
  constructor() { this.dane = new Map(); }
  getItem(k) { return this.dane.has(k) ? this.dane.get(k) : null; }
  setItem(k, v) { this.dane.set(k, v); }
}

test("identyfikator karty jest poprawnym parametrem adresu i nie myli plików o tej samej nazwie", () => {
  const a = m.idKarty("/etc/caddy/Caddyfile");
  const b = m.idKarty("/srv/Caddyfile");
  assert.match(a, /^[a-z0-9-]{1,40}$/);
  assert.match(b, /^[a-z0-9-]{1,40}$/);
  assert.notEqual(a, b);
  assert.equal(m.idKarty("/etc/caddy/Caddyfile"), a);
  assert.match(m.idKarty("/srv/zażółć gęślą jaźń.txt"), /^[a-z0-9-]{1,40}$/);
  assert.match(m.idKarty("/srv/" + "x".repeat(300) + ".conf"), /^[a-z0-9-]{1,40}$/);
  assert.match(m.idKarty("/srv/.."), /^[a-z0-9-]{1,40}$/);
  assert.match(m.idKarty("/"), /^[a-z0-9-]{1,40}$/);
});

test("nazwa i katalog pliku", () => {
  assert.equal(m.nazwaPlikuEdytora("/etc/hosts"), "hosts");
  assert.equal(m.katalogPlikuEdytora("/etc/hosts"), "/etc");
  assert.equal(m.katalogPlikuEdytora("/hosts"), "/");
});

test("karty: dodawanie bez powtórzeń, limit z zachowaniem aktywnej, zamykanie i sąsiad", () => {
  let karty = [];
  karty = m.dodajKarte(karty, "/a", "/a");
  karty = m.dodajKarte(karty, "/b", "/b");
  karty = m.dodajKarte(karty, "/a", "/a");
  assert.deepEqual(karty.map((k) => k.sciezka), ["/a", "/b"]);
  for (let i = 0; i < 20; i += 1) karty = m.dodajKarte(karty, "/x" + i, "/x" + i);
  assert.equal(karty.length, m.MAKS_KART);
  assert.ok(karty.some((k) => k.sciezka === "/x19"));
  const trzy = [{ sciezka: "/a" }, { sciezka: "/b" }, { sciezka: "/c" }];
  assert.equal(m.kartaPoZamknieciu(trzy, "/b"), "/c");
  assert.equal(m.kartaPoZamknieciu(trzy, "/c"), "/b");
  assert.equal(m.kartaPoZamknieciu([{ sciezka: "/a" }], "/a"), null);
  assert.equal(m.kartaPoZamknieciu(trzy, "/nie-ma"), null);
  assert.deepEqual(m.usunKarte(trzy, "/b").map((k) => k.sciezka), ["/a", "/c"]);
});

test("karty są pamiętane w sesji osobno dla serwera i odporne na uszkodzone dane", () => {
  const magazyn = new Magazyn();
  m.zapiszKarty(magazyn, "danaco-nexus", [{ sciezka: "/a", tajne: "x" }, { sciezka: "/b" }]);
  assert.deepEqual(m.wczytajKarty(magazyn, "danaco-nexus"), [{ sciezka: "/a" }, { sciezka: "/b" }]);
  assert.deepEqual(m.wczytajKarty(magazyn, "danaco-server"), []);
  magazyn.setItem(m.PREFIKS_KART + "danaco-server", "{nie json");
  assert.deepEqual(m.wczytajKarty(magazyn, "danaco-server"), []);
  magazyn.setItem(m.PREFIKS_KART + "danaco-server", JSON.stringify([{ sciezka: "bez-ukosnika" }, 5, null, { sciezka: "/ok" }]));
  assert.deepEqual(m.wczytajKarty(magazyn, "danaco-server"), [{ sciezka: "/ok" }]);
});

test("zakończenia wierszy pliku wracają po formatowaniu", () => {
  assert.equal(m.naSeparatorPliku("a\nb\n", "\r\n"), "a\r\nb\r\n");
  assert.equal(m.naSeparatorPliku("a\r\nb\n", "\r"), "a\rb\r");
  assert.equal(m.naSeparatorPliku("a\nb\n", "\n"), "a\nb\n");
  assert.equal(m.naSeparatorPliku("a\nb\n", "mieszane"), "a\nb\n");
});

test("skrót sumy i rodzaj formatowania", () => {
  assert.equal(m.skrotSumy("a".repeat(64)), "a".repeat(12));
  assert.equal(m.skrotSumy("zła"), null);
  assert.equal(m.skrotSumy(null), null);
  assert.equal(m.rodzajFormatowania("/srv/a.JSON"), "json");
  assert.equal(m.rodzajFormatowania("/srv/a.yml"), "yaml");
  assert.equal(m.rodzajFormatowania("/srv/a.yaml"), "yaml");
  assert.equal(m.rodzajFormatowania("/srv/a.toml"), null);
  assert.equal(m.rodzajFormatowania("/srv/json"), null);
});

test("tryb tylko do odczytu: kosz, kopia i odmowa zapisu z powodem", () => {
  assert.deepEqual(m.trybOdczytu({}, null), { tylko: false, powod: null, opis: null });
  assert.equal(m.trybOdczytu({ kosz: true }, null).powod, "kosz");
  assert.equal(m.trybOdczytu({ kopia: {} }, null).powod, "kopia");
  const prawa = m.trybOdczytu({}, { zapis: { mozliwy: false, powod: "prawa", opis: "Plik ma prawa tylko do odczytu." } });
  assert.deepEqual(prawa, { tylko: true, powod: "prawa", opis: "Plik ma prawa tylko do odczytu." });
  assert.equal(m.trybOdczytu({}, { zapis: { mozliwy: true } }).tylko, false);
  assert.equal(m.trybOdczytu({}, { zapis: { mozliwy: false } }).opis, "Tego pliku nie można zapisać.");
});

test("podsumowanie podglądu: liczby, rozmiary, nowy plik, zgoda na brak kopii, hasło, ryzyko", () => {
  const p = { istnieje: true, rozmiar_przed: 10, rozmiar_po: 12, roznice: { dodane: 2, usuniete: 1, bez_zmian: false }, kopia_mozliwa: true, wymaga_hasla: false, ryzyko: "niskie" };
  assert.deepEqual(m.podsumowaniePodgladu(p), { dodane: 2, usuniete: 1, rozmiary: "10 → 12 B", bezZmian: false, nowy: false });
  assert.equal(m.podsumowaniePodgladu({ istnieje: false, rozmiar_przed: null, rozmiar_po: 5, roznice: { dodane: 1 } }).nowy, true);
  assert.equal(m.podsumowaniePodgladu({ istnieje: false, rozmiar_przed: null, rozmiar_po: 5, roznice: { dodane: 1 } }).rozmiary, "5 B");
  assert.equal(m.wymagaZgodyBezKopii(p), false);
  assert.equal(m.wymagaZgodyBezKopii({ ...p, kopia_mozliwa: false }), true);
  assert.equal(m.wymagaZgodyBezKopii({ istnieje: false, kopia_mozliwa: false }), false);
  assert.equal(m.wymagaHasla({ wymaga_hasla: true }), true);
  assert.equal(m.wymagaHasla({}), false);
  assert.equal(m.ryzykoPodgladu({ ryzyko: "wysokie" }), "wysokie");
  assert.equal(m.ryzykoPodgladu({}), "niskie");
});

test("komunikaty zapisu i błędy hasła", () => {
  assert.match(m.komunikatZapisu("plik-zmieniony"), /zmienił się na serwerze/);
  assert.equal(m.komunikatZapisu("inny", "Treść błędu."), "Treść błędu.");
  assert.equal(m.komunikatZapisu("inny"), "Nie udało się zapisać pliku.");
  for (const kod of ["zle-haslo", "haslo-wymagane", "haslo-zablokowane", "haslo-nieustawione"]) assert.equal(m.bladHasla(kod), true);
  assert.equal(m.bladHasla("plik-zmieniony"), false);
});

test("opis formatowania: błąd z miejscem, już sformatowany, sformatowano, brak obsługi", () => {
  assert.deepEqual(m.opisFormatowania({ rodzaj: "json", blad: { komunikat: "Expecting value", wiersz: 3, kolumna: 5 } }),
    { ok: false, tekst: "Nie można sformatować: Expecting value (wiersz 3, kolumna 5).", wiersz: 3 });
  assert.equal(m.opisFormatowania({ rodzaj: "json", zmieniono: false, blad: null }).ok, true);
  assert.match(m.opisFormatowania({ rodzaj: "yaml", zmieniono: true, blad: null }).tekst, /Sformatowano \(YAML\)/);
  assert.equal(m.opisFormatowania({ rodzaj: null, blad: null }).ok, false);
  assert.equal(m.opisFormatowania(null), null);
});

test("zmiana pliku na dysku: usunięty, zmieniony z i bez zmian lokalnych", () => {
  assert.equal(m.opisZmianyNaDysku({ istnieje: false }, false).rodzaj, "usuniety");
  assert.match(m.opisZmianyNaDysku({ istnieje: true }, true).tekst, /niezapisane zmiany/);
  assert.match(m.opisZmianyNaDysku({ istnieje: true }, false).tekst, /wczytać nową wersję/);
  assert.equal(m.opisZmianyNaDysku(null, false), null);
});
