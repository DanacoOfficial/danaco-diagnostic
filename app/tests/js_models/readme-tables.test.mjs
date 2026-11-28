// README repozytorium ma tabelę adresów i nawigację z dziesięcioma zakładkami zgodne z rejestrem tras (`route-registry.js`).
// Po zmianie rejestru: node app/tests/js_models/readme-tables.mjs --zapisz (z katalogu repozytorium).
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { PLIK_README, ZNACZNIKI, blok, tabelaAdresow, tabelaNawigacji, wytnijBlok } from "./readme-tables.mjs";
import { ROUTE_LIST, TOPICS } from "../../template/common/route-registry.js";

const POLECENIE = "node app/tests/js_models/readme-tables.mjs --zapisz";
// Program zainstalowany (bez README repozytorium w drzewie) nie ma czego sprawdzać.
const opcje = existsSync(PLIK_README) ? {} : { skip: "brak README.md repozytorium obok katalogu app" };

test("tabela adresów w README jest zgodna z rejestrem tras", opcje, () => {
  const readme = readFileSync(PLIK_README, "utf8");
  assert.equal(wytnijBlok(readme, "adresy"), blok("adresy", tabelaAdresow()), "README ma nieaktualną tabelę adresów; odśwież: " + POLECENIE);
});

test("nawigacja w README jest zgodna z rejestrem tras", opcje, () => {
  const readme = readFileSync(PLIK_README, "utf8");
  assert.equal(wytnijBlok(readme, "nawigacja"), blok("nawigacja", tabelaNawigacji()), "README ma nieaktualną nawigację; odśwież: " + POLECENIE);
});

test("tabela adresów ma wiersz dla każdej trasy z adresem i dziesięć zakładek w nawigacji", () => {
  const adresy = tabelaAdresow().split("\n").slice(2);
  assert.equal(adresy.length, ROUTE_LIST.filter((trasa) => trasa.pattern !== null).length);
  const nawigacja = tabelaNawigacji();
  assert.equal(TOPICS.length, 10);
  for (const zakladka of TOPICS) assert.ok(nawigacja.includes("| " + zakladka.label + " (`g " + zakladka.shortcut + "`)"), "brak zakładki " + zakladka.label);
  assert.deepEqual(Object.keys(ZNACZNIKI), ["adresy", "nawigacja"]);
});
