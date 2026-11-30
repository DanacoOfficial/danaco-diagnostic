// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Tabele README repozytorium liczone z rejestru tras (`app/template/common/route-registry.js`): tabela adresów i nawigacja A′ (dziesięć zakładek).
// Test `readme-tabele.test.mjs` sprawdza, że README ma te same tabele między znacznikami; po zmianie rejestru tras tabele odświeża:
//   node app/testy/modele_js/readme-tabele.mjs --zapisz        (z katalogu repozytorium)
// Tabele README repozytorium liczone z rejestru tras (`app/template/common/route-registry.js`): tabela adresów i nawigacja z dziesięcioma zakładkami paska.
// Test `readme-tables.test.mjs` sprawdza, że README ma te same tabele między znacznikami; po zmianie rejestru tras tabele odświeża:
//   node app/tests/js_models/readme-tables.mjs --zapisz        (z katalogu repozytorium)
import { readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { MENU_LAYOUT, ROUTE_LIST, SERVER_GROUPS, SERVER_GROUP_COLUMNS, TOPICS, menuRoutes, routes } from "../../template/common/route-registry.js";

export const ZNACZNIKI = {
  adresy: ["<!-- adresy:poczatek -->", "<!-- adresy:koniec -->"],
  nawigacja: ["<!-- nawigacja:poczatek -->", "<!-- nawigacja:koniec -->"],
};
export const PLIK_README = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "..", "README.md");

const NAZWY_PARAMETROW = { server: "serwer", path: "ścieżka", id: "id", account: "konto", folder: "folder", message: "wiadomość", provider: "dostawca", repo: "repo", file: "plik" };
const kod = (tekst) => "`" + tekst + "`";
const komorka = (tekst) => String(tekst).replace(/\|/g, "\\|");

function adresTrasy(trasa) {
  const czesci = trasa.segments.map((s) => (s.lit !== undefined ? s.lit : (s.optional ? "[/<" : "<") + (NAZWY_PARAMETROW[s.param] || s.param) + (s.optional ? ">]" : ">")));
  return "#/" + czesci.join("/").replace(/\/\[\/</g, "[/<");
}

/* Tytuł z funkcji: wartość parametru z adresu (np. nazwa serwera, identyfikator elementu). */
function tytulTrasy(trasa) {
  if (typeof trasa.title === "string") return trasa.title;
  const parametr = String(trasa.title(new Proxy({}, { get: (_, nazwa) => "<" + nazwa + ">" })));
  return parametr.replace(/<(\w+)>/g, (_, nazwa) => "<" + (NAZWY_PARAMETROW[nazwa] || nazwa) + ">");
}

function karty(trasa) {
  if (!trasa.tabs) return "";
  const lista = trasa.tabs.map((k) => k.id + (k.id === trasa.defaultTab ? " (domyślna)" : "")).join(", ");
  if (trasa.queryTabs) return "po `?karta=`: " + lista;
  return "w ścieżce: " + lista;
}

function zakladkaTrasy(trasa) {
  const zakladka = TOPICS.find((t) => t.id === trasa.topic);
  const grupa = SERVER_GROUPS.find((g) => g.id === trasa.group);
  return zakladka ? zakladka.label + (grupa ? " · " + grupa.label : "") : "—";
}

function opisTrasy(trasa) {
  if (trasa.menu && trasa.menu.description) return trasa.menu.description;
  if (trasa.menuInto && routes[trasa.menuInto]) return "w menu scalona z pozycją „" + tytulTrasy(routes[trasa.menuInto]) + "”";
  const wprowadzenie = trasa.intro && trasa.intro.lead;
  return wprowadzenie || "";
}

/* Tabela adresów: wszystkie trasy z rejestru (poza wzorcem „nie ma takiej strony”), w kolejności zakładek, a w zakładce w kolejności rejestru. */
export function tabelaAdresow() {
  const wiersze = ["| Adres | Strona | Zakładka (grupa) | Skrót | Karty | Opis |", "|---|---|---|---|---|---|"];
  const kolejnosc = (trasa) => { const i = TOPICS.findIndex((t) => t.id === trasa.topic); return i < 0 ? 99 : i; };
  const trasy = ROUTE_LIST.filter((t) => t.pattern !== null).map((t, i) => [t, i]).sort((a, b) => kolejnosc(a[0]) - kolejnosc(b[0]) || a[1] - b[1]).map(([t]) => t);
  for (const trasa of trasy) {
    wiersze.push("| " + [kod(adresTrasy(trasa)), tytulTrasy(trasa), zakladkaTrasy(trasa), trasa.shortcut ? kod("g " + trasa.shortcut) : "—", karty(trasa) || "—", opisTrasy(trasa) || "—"].map(komorka).join(" | ") + " |");
  }
  return wiersze.join("\n");
}

function pozycjaMenu(wpis) {
  const trasa = wpis.route;
  const skrot = trasa.shortcut ? " (`g " + trasa.shortcut + "`)" : "";
  const serwerowa = trasa.menu.scope === "server";
  const adres = serwerowa ? adresTrasy(trasa).replace(/^#\/serwer\/<serwer>/, "…") : wpis.address;
  return wpis.label + skrot + " " + kod(adres);
}

/* Nawigacja: dziesięć zakładek paska z pozycjami menu (grupy tylko w Serwerach) i układ kolumn pełnej mapy. */
export function tabelaNawigacji() {
  const wiersze = ["| Zakładka (`g` + cyfra) | Pozycje menu (skrót `g` + litera, adres) |", "|---|---|"];
  for (const zakladka of TOPICS) {
    let pozycje;
    if (zakladka.id === "serwery") {
      pozycje = "wybór serwera (kafelki). " + SERVER_GROUPS.map((g) => "**" + g.label + ":** " + menuRoutes("serwery", g.id).map(pozycjaMenu).join(", ")).join(" · ");
    } else {
      pozycje = menuRoutes(zakladka.id).map(pozycjaMenu).join(", ");
    }
    wiersze.push("| " + komorka(zakladka.label + " (`g " + zakladka.shortcut + "`)") + " | " + komorka(pozycje) + " |");
  }
  const policz = (id) => (id === "serwery" ? SERVER_GROUP_COLUMNS.map((kolumna) => kolumna.reduce((suma, g) => suma + menuRoutes("serwery", g).length, 0)) : [menuRoutes(id).length]);
  const sumy = MENU_LAYOUT.flatMap((uklad) => (uklad.includes("serwery") ? policz("serwery") : [uklad.reduce((suma, id) => suma + policz(id)[0], 0)]));
  const grupy = SERVER_GROUP_COLUMNS.map((kolumna) => kolumna.map((g) => SERVER_GROUPS.find((x) => x.id === g).label).join(" + ")).join(" i ");
  wiersze.push("", "Układ pełnej mapy (`MENU_LAYOUT`): " + sumy.length + " kolumn, Serwery na dwie (grupy " + grupy + "); liczba pozycji w kolumnach: " + sumy.join(", ")
    + "; łącznie " + sumy.reduce((a, b) => a + b, 0) + " pozycji z rejestru (kolumny różnią się najwyżej o 2 pozycje, sprawdza to test rejestru).");
  return wiersze.join("\n");
}

export function blok(nazwa, tresc) {
  const [poczatek, koniec] = ZNACZNIKI[nazwa];
  return poczatek + "\n" + tresc + "\n" + koniec;
}

export function wytnijBlok(readme, nazwa) {
  const [poczatek, koniec] = ZNACZNIKI[nazwa];
  const od = readme.indexOf(poczatek);
  const doo = readme.indexOf(koniec);
  if (od < 0 || doo < od) return null;
  return readme.slice(od, doo + koniec.length);
}

export function odswiezReadme(readme) {
  let wynik = readme;
  for (const [nazwa, tresc] of [["adresy", tabelaAdresow()], ["nawigacja", tabelaNawigacji()]]) {
    const stary = wytnijBlok(wynik, nazwa);
    if (stary === null) throw new Error("README nie ma znaczników " + ZNACZNIKI[nazwa].join(" … "));
    wynik = wynik.replace(stary, () => blok(nazwa, tresc));
  }
  return wynik;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url) && process.argv.includes("--zapisz")) {
  writeFileSync(PLIK_README, odswiezReadme(readFileSync(PLIK_README, "utf8")));
  console.log("README odświeżone z rejestru tras: " + PLIK_README);
}
