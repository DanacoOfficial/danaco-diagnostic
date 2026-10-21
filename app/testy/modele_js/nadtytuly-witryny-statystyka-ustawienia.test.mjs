// Nadtytuł (kicker) stron zakładek Witryny, Statystyka i Ustawienia = nazwa zakładki z rejestru tras (TOPICS).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { TOPICS } from "../../szablon/wspolne/route-registry.js";

const KOMPONENTY = new URL("../../szablon/komponenty/", import.meta.url);
const NAZWY = TOPICS.map((t) => t.label);

// plik → liczba nadtytułów strony (bez ekranów „Błąd adresu”, paneli bocznych i okien) i oczekiwana zakładka
const STRONY = [
  ["strony/strony-view.js", "Witryny", ['kicker: "Witryny", h1: "Strony i usługi"', 'kicker: "Witryny", h1: c.nazwa']],
  ["platforms/platforms.js", "Witryny", ['tytul: "Platformy", kicker: "Witryny"', 'tytul: "Usługi firmy", kicker: "Witryny"']],
  ["platforms/platforms-details.js", "Witryny", ['kicker: "Witryny", h1: id']],
  ["odwiedziny/odwiedziny.js", "Statystyka", ['kicker: "Statystyka", h1: "Wizyta"', 'kicker: "Statystyka", h1: nazwy[t.podwidok]']],
  ["sales/sales.js", "Statystyka", ['kicker: "Statystyka", h1: "Sprzedaż"', 'kicker: "Statystyka", h1: "Analityka"']],
  ["pomoc/pomoc.js", "Ustawienia", ['kicker: "Ustawienia"']],
  ["profil/profil.js", "Ustawienia", ['kicker: "Ustawienia"']],
  ["serwery-dodawanie/server-add.js", "Ustawienia", ['kicker: "Ustawienia"']],
];

test("nadtytuły stron: nazwa zakładki istnieje w rejestrze", () => {
  for (const [, zakladka] of STRONY) assert.ok(NAZWY.includes(zakladka), zakladka);
});

for (const [plik, zakladka, fragmenty] of STRONY) {
  test("nadtytuł strony w " + plik + " to „" + zakladka + "”", () => {
    const kod = readFileSync(new URL(plik, KOMPONENTY), "utf8");
    for (const fragment of fragmenty) assert.ok(kod.includes(fragment), plik + ": brak " + fragment);
  });
}
