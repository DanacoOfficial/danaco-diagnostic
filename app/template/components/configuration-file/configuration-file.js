// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { bajty, liczba, tablica } from "../../common/formatting.js";
import { adresKonfiguracji } from "../../common/routes.js";
import { nazwaPliku, opisRyzyka } from "../../common/configuration-model.js";
import { odczytKonfiguracji, ponowOdczyt } from "../../common/configuration-data.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { section } from "../section/section.js";
import { factList } from "../fact-list/fact-list.js";
import { widokRoznic } from "../differences/differences.js";
import { CONFIG_REPO_LABELS, entryResource } from "../configuration-repository/config-repo-resource.js";
import { historiaPliku } from "../configuration-history/configuration-history.js";
import { edytorPliku, usunPlikAkcja } from "../configuration-editing/configuration-editing.js";
import { widokWdrozen } from "../configuration-deployment/configuration-deployment.js";
import { deployCatalogs } from "../configuration-deployment/config-deploy-model.js";

/* ---------- Plik repozytorium konfiguracji: pięć kart w adresie (`?karta=`) ----------
   Treść (bieżąca albo z wybranej rewizji `?rewizja=`), Różnice, Historia, Wdrożenie i Edycja. Karty rysuje szkielet strony (`page-tabs`: `fileTabs`), a ta strona daje treść jednej karty,
   w sekcjach ze stanami `Resource` (ładowanie, odświeżanie, błąd z „Spróbuj ponownie”, brak danych). Zapis jest w przyklejonym pasku `form-actions` karty Edycja. */
export const FILE_CARDS = ["tresc", "roznice", "historia", "wdrozenie", "edycja"];

const FILE_CARD_LABELS = { tresc: "Treść", roznice: "Różnice", historia: "Historia", wdrozenie: "Wdrożenie", edycja: "Edycja" };

const FILE_CARD_HINTS = {
  tresc: "Cały plik w wybranej wersji.", roznice: "Dodane wiersze na zielono, usunięte na czerwono.", historia: "Kto, kiedy i dlaczego zmieniał ten plik.",
  wdrozenie: "Plan, testy i wdrożenie katalogu tego pliku.", edycja: "Zmiana pliku z zatwierdzeniem w historii.",
};

const FILE_DIFF_CONTEXT = 3;

const fileSettings = { fullDiff: false };

/* Odpowiedzi usługi, które nie są awarią, tylko opisem pliku, którego strona nie pokazuje. */
const FILE_NOTES = {
  "sciezka-chroniona": "Tego pliku nie pokazuję: sekrety, katalog .git i pliki ignorowane przez git są poza zakresem tej strony.",
  "plik-binarny": "To plik binarny, więc nie ma widoku tekstowego.", "za-duzy": "Plik jest za duży, żeby pokazać go na stronie.",
  dowiazanie: "To dowiązanie symboliczne. Strona nie odczytuje ani nie zmienia dowiązań.", "nie-ma": "Takiego pliku nie ma w tej wersji repozytorium.",
};

export function fileCard(t) {
  const card = (t.parametry || {}).karta;
  return FILE_CARDS.includes(card) ? card : "tresc";
}

function fileRevision(t) {
  return (t.parametry || {}).rewizja || null;
}

function fileEntry(server, path, revision) {
  return odczytKonfiguracji(server, "plik", Object.assign({ sciezka: path }, revision ? { rewizja: revision } : {}), { maxWiekMs: 30000 });
}

function filesEntry(server) {
  return odczytKonfiguracji(server, "pliki", { rewizja: "robocza" }, { maxWiekMs: 60000 });
}

/* Ścieżka, której nie ma na liście plików repozytorium, otwarta w karcie Edycja, to nowy plik; lista obcięta nie rozstrzyga. */
export function isNewFile(t) {
  if (fileCard(t) !== "edycja" || fileRevision(t)) return false;
  const list = filesEntry(t.serwer);
  return !!list.dane && !list.dane.obcieto && !tablica(list.dane.pliki).includes(t.sciezka);
}

/* Karty pliku dla szkieletu strony (`w.tabs`); nowy plik nie ma kart, bo ma tylko edycję. */
export function fileTabs(t) {
  if (isNewFile(t)) return null;
  const revision = fileRevision(t);
  const items = FILE_CARDS.filter((card) => !(card === "edycja" && revision)).map((card) => ({
    id: card, label: FILE_CARD_LABELS[card], opis: FILE_CARD_HINTS[card],
    address: adresKonfiguracji(t.serwer, t.sciezka, { karta: card === "tresc" ? null : card, rewizja: card === "tresc" || card === "roznice" ? revision : null }),
  }));
  return { label: "Karty pliku", active: fileCard(t), items };
}

/* Akcje pliku w szkielecie: „Edytuj” (poza edycją i starszą wersją) i w „Więcej” usunięcie pliku. */
export function fileActions(t) {
  const revision = fileRevision(t);
  const card = fileCard(t);
  const more = [];
  const main = card === "edycja" || revision ? null : { id: "edit-file", label: CONFIG_REPO_LABELS.edit, href: adresKonfiguracji(t.serwer, t.sciezka, { karta: "edycja" }) };
  if (!isNewFile(t) && !revision) more.push(usunPlikAkcja(t.serwer, t.sciezka, fileEntry(t.serwer, t.sciezka, null).dane));
  return { main, more };
}

function noteFor(entry) {
  return entry.kod && FILE_NOTES[entry.kod] && !entry.dane ? FILE_NOTES[entry.kod] : null;
}

function noteSection(key, title, note) {
  return section({ key, title, level: "h3" }, komunikat("info", note, null));
}

function contentCard(server, path, revision) {
  const entry = fileEntry(server, path, revision);
  const note = noteFor(entry);
  if (note) return noteSection("config-repo-file-content", CONFIG_REPO_LABELS.showContent, note);
  const resource = entryResource(entry, () => ponowOdczyt(server, "plik", Object.assign({ sciezka: path }, revision ? { rewizja: revision } : {})));
  return section({
    key: "config-repo-file-content", title: CONFIG_REPO_LABELS.showContent, level: "h3", resource, resourceOptions: { what: "plik", height: 320 },
    render: (p) => {
      const risks = tablica(p.ryzyka);
      const places = tablica(p.miejsca);
      return [
        revision ? komunikat("info", "Widzisz plik w rewizji " + revision.slice(0, 7) + ", nie jego bieżący stan.", h("a", { href: adresKonfiguracji(server, path) }, CONFIG_REPO_LABELS.currentVersion)) : null,
        p.niezatwierdzony ? komunikat("uwaga", "Plik ma niezatwierdzone zmiany w katalogu roboczym.", h("a", { href: adresKonfiguracji(server, path, { karta: "roznice" }) }, "Zobacz różnice")) : null,
        factList({ key: "plik-fakty", label: "Fakty o pliku", items: [
          { id: "size", label: "Rozmiar", value: bajty(p.rozmiar) }, { id: "lines", label: "Wiersze", value: p.tresc === "" ? "0" : liczba(p.tresc.split("\n").length, 0) },
          { id: "catalog", label: "Katalog z narzędziami", value: p.katalog || null, mono: true }, { id: "check", label: "Kontrola składni", value: p.rodzaj_kontroli || null },
          { id: "places", label: "Na serwerze", value: places.length ? places.map((m) => m.plik_na_serwerze + " (" + (m.tryb === "dowiazanie" ? "dowiązanie: zmiana działa od razu" : "kopia przy wdrożeniu") + ")").join("; ") : null, mono: true },
        ] }),
        risks.length ? h("ul", { klasa: "configuration-file-ryzyka", "data-config-file": "risks", klucz: "plik|ryzyka" }, risks.map((r, i) => h("li", { klucz: "plik|ryzyko|" + i }, plakietka(opisRyzyka(r.rodzaj).poziom, opisRyzyka(r.rodzaj).tekst, null), " ", r.opis || ""))) : null,
        p.tresc === "" ? pustyKomunikat("Plik jest pusty.", "info") : h("pre", { klasa: "configuration-file-tresc", "data-config-file": "content", tabindex: "0", "aria-label": "Treść pliku " + nazwaPliku(path), klucz: "plik|tresc|" + (revision || "robocza") }, p.tresc),
      ];
    },
  });
}

function diffCard(server, path, revision) {
  const key = "config-repo-file-diff";
  let body = { sciezka: path, od: "HEAD", do: "robocza" };
  let description = "Niezatwierdzone zmiany pliku względem ostatniego zatwierdzenia.";
  if (revision) {
    const change = odczytKonfiguracji(server, "zmiana", { rewizja: revision }, { maxWiekMs: 300000 });
    if (!change.dane) return section({ key, title: CONFIG_REPO_LABELS.showDiff, level: "h3", resource: entryResource(change, () => ponowOdczyt(server, "zmiana", { rewizja: revision })), resourceOptions: { what: "zatwierdzenie", height: 160 } });
    const parent = tablica(change.dane.rodzice)[0];
    if (!parent) return noteSection(key, CONFIG_REPO_LABELS.showDiff, "To pierwsze zatwierdzenie w repozytorium, więc nie ma poprzedniej wersji do porównania.");
    const entry = tablica(change.dane.pliki).find((x) => x.sciezka === path);
    body = { sciezka: path, od: parent, do: revision };
    if (entry && entry.poprzednia_sciezka) body.od_sciezka = entry.poprzednia_sciezka;
    description = "Zmiana wprowadzona zatwierdzeniem " + revision.slice(0, 7) + (change.dane.temat ? ": " + change.dane.temat : "") + ".";
  }
  if (!fileSettings.fullDiff) body.kontekst = FILE_DIFF_CONTEXT;
  const entry = odczytKonfiguracji(server, "roznica", body, { maxWiekMs: 30000 });
  const note = noteFor(entry);
  if (note) return noteSection(key, CONFIG_REPO_LABELS.showDiff, note);
  const toggle = h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "diff-full", "aria-pressed": fileSettings.fullDiff ? "true" : "false", opis: "Przełącza między samymi zmianami z kontekstem a całym plikiem.",
    onclick: () => { fileSettings.fullDiff = !fileSettings.fullDiff; odswiezWidok(); } }, fileSettings.fullDiff ? CONFIG_REPO_LABELS.changesOnly : CONFIG_REPO_LABELS.fullFile);
  return section({
    key, title: CONFIG_REPO_LABELS.showDiff, level: "h3", subtitle: description, actions: entry.dane && entry.dane.rodzaj !== "bez-zmian" && entry.dane.rodzaj !== "binarny" ? toggle : null,
    resource: entryResource(entry, () => ponowOdczyt(server, "roznica", body)), resourceOptions: { what: "różnice", height: 240 },
    render: (r) => {
      if (r.rodzaj === "binarny") return komunikat("info", "To plik binarny, więc nie ma różnic tekstowych.", null);
      if (r.rodzaj === "bez-zmian") return pustyKomunikat(revision ? "To zatwierdzenie nie zmieniło tego pliku." : "Plik nie ma niezatwierdzonych zmian.", "ok");
      return [
        r.rodzaj === "dodany" ? komunikat("info", "Plik został dodany tą zmianą.", null) : null, r.rodzaj === "usuniety" ? komunikat("uwaga", "Plik został usunięty tą zmianą.", null) : null,
        widokRoznic({ klucz: "konfiguracja-roznice-" + path + "-" + (revision || "robocza"), etykieta: "Różnice w pliku " + nazwaPliku(path), wiersze: tablica(r.wiersze) }),
      ];
    },
  });
}

function deployCard(server, path, stanEntry) {
  const key = "config-repo-file-deploy";
  const entry = fileEntry(server, path, null);
  const note = noteFor(entry);
  if (note) return noteSection(key, "Wdrożenie", note);
  if (!entry.dane || !stanEntry.dane) {
    const waiting = !entry.dane ? entry : stanEntry;
    return section({ key, title: "Wdrożenie", level: "h3", resource: entryResource(waiting, () => ponowOdczyt(server, waiting === entry ? "plik" : "stan", waiting === entry ? { sciezka: path } : {})), resourceOptions: { what: "dane wdrożenia", height: 160 } });
  }
  const catalog = entry.dane.katalog;
  if (!catalog || !deployCatalogs(stanEntry.dane, catalog).length) return noteSection(key, "Wdrożenie", "Ten plik nie należy do katalogu z narzędziem wdrożenia ani testami.");
  return widokWdrozen(server, stanEntry.dane, { catalog, file: entry.dane });
}

function editCard(server, path) {
  const key = "config-repo-file-edit";
  const list = filesEntry(server);
  const isNew = !!list.dane && !list.dane.obcieto && !tablica(list.dane.pliki).includes(path);
  if (isNew) {
    return section({ key, title: "Nowy plik", level: "h3" },
      edytorPliku(server, path, { tresc: "", zmieniono_ns: null, nowy: true, ryzyka: [], testy: [], wdrozenie: false, katalog: null, niezatwierdzony: false }));
  }
  const entry = fileEntry(server, path, null);
  const note = noteFor(entry);
  if (note) return noteSection(key, CONFIG_REPO_LABELS.edit, note);
  return section({
    key, title: CONFIG_REPO_LABELS.edit, level: "h3", resource: entryResource(entry, () => ponowOdczyt(server, "plik", { sciezka: path })), resourceOptions: { what: "plik do edycji", height: 320 },
    render: (p) => (p.zmieniono_ns === undefined ? komunikat("uwaga", "Usługa nie podała znacznika wersji pliku, więc edycja jest zablokowana.", null) : edytorPliku(server, path, p)),
  });
}

/* Treść strony pliku: nagłówek ze ścieżką i karta wskazana w adresie. `ctx.stan` to wpis stanu repozytorium (wdrożenie). */
export function panelPliku(t, ctx) {
  const server = t.serwer;
  const path = t.sciezka;
  const revision = fileRevision(t);
  const card = fileCard(t);
  let body;
  if (card === "roznice") body = diffCard(server, path, revision);
  else if (card === "historia") body = historiaPliku(server, path);
  else if (card === "wdrozenie") body = deployCard(server, path, ctx.stan);
  else if (card === "edycja") body = revision ? komunikat("info", "Edytować można tylko bieżącą wersję pliku.", h("a", { href: adresKonfiguracji(server, path, { karta: "edycja" }) }, "Przejdź do edycji")) : editCard(server, path);
  else body = contentCard(server, path, revision);
  return h("div", { klasa: "configuration-file", klucz: "plik|" + card, "data-karta-pliku": card },
    h("div", { klasa: "configuration-file-naglowek", klucz: "plik|naglowek" }, h("p", { klasa: "k-kicker" }, isNewFile(t) ? "Nowy plik repozytorium" : "Plik repozytorium"), h("h2", { klasa: "configuration-file-sciezka" }, path)),
    body);
}
