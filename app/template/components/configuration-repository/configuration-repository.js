// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { topicLabelOfState } from "../../common/route-registry.js";
import { serviceConnected } from "../../common/service-connection.js";
import { ilosc, liczba, tablica } from "../../common/formatting.js";
import { adresKonfiguracji, zParametrami } from "../../common/routes.js";
import { RODZAJE_ZMIAN, opisRodzajuZmiany, podsumujStan, przodkowie, sciezkaWzgledna } from "../../common/configuration-model.js";
import { odczytKonfiguracji, ponowOdczyt, uniewaznijKonfiguracje } from "../../common/configuration-data.js";
import { czasZWiekiem } from "../../common/elements-config.js";
import { dropForm, ensureForm, resetForm, validateForm } from "../../common/form-model.js";
import { unregisterLeaveGuard } from "../../common/leave-guard.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { section } from "../section/section.js";
import { factList } from "../fact-list/fact-list.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { formView, focusFirstInvalid } from "../form/form.js";
import { widokRoznic } from "../differences/differences.js";
import { drzewoPlikow } from "../configuration-tree/configuration-tree.js";
import { fileActions, fileTabs, isNewFile, panelPliku } from "../configuration-file/configuration-file.js";
import { historiaRepozytorium } from "../configuration-history/configuration-history.js";
import { widokWdrozen } from "../configuration-deployment/configuration-deployment.js";
import { CONFIG_REPO_LABELS, configRowId, entryResource, readConfigRepo } from "./config-repo-resource.js";

/* ---------- Repozytorium konfiguracji (`#/serwer/<serwer>/konfiguracja[/<plik>]`) na szkielecie strony ----------
   Szkielet daje Wstecz, okruszki, świeżość z ⟳, akcję główną z „Więcej ▾” i karty (`page-tabs`, `?karta=`). Po lewej tree plików (sekcja), po prawej:
   bez pliku karty Przegląd, Historia i Wdrożenie repozytorium; z plikiem karty Treść, Różnice, Historia, Wdrożenie i Edycja. Listy to `data-table` z `filter-list`, zapis jest w przyklejonym
   pasku `form-actions`, wszystkie czynności idą przez okno potwierdzenia, a stany ładowania i błędu rysuje `Resource`. */
const WIEK_STANU_MS = 30000;

const REPO_CARDS = ["przeglad", "historia", "deployment"];

const REPO_CARD_LABELS = { przeglad: "Przegląd", historia: "Historia", deployment: "Wdrożenie" };

const REPO_CARD_HINTS = { przeglad: "Stan repozytorium i niezatwierdzone zmiany.", historia: "Zatwierdzenia całego repozytorium.", deployment: "Plan, testy i wdrożenie katalogów." };

const NARROW_SCREEN = window.matchMedia("(max-width: 899px)");

const newFile = { open: false };

function repoCard(t) {
  const card = (t.parametry || {}).karta;
  return REPO_CARDS.includes(card) ? card : "przeglad";
}

function repoTabs(t) {
  return {
    label: "Karty repozytorium", active: repoCard(t),
    items: REPO_CARDS.map((card) => ({ id: card, label: REPO_CARD_LABELS[card], opis: REPO_CARD_HINTS[card], address: adresKonfiguracji(t.serwer, null, { karta: card === "przeglad" ? null : card }) })),
  };
}

/* Adres strony Git klonu `danaco-config`: strona Git szuka klonu po ścieżce katalogu repozytorium i zastępuje adres kanonicznym. */
function gitAddress(stan) {
  return zParametrami("#/git/danaco-config", { katalog: stan && stan.korzen ? stan.korzen : null });
}

/* Okruszki i ⟳ daje szkielet strony (⟳ wczytuje od nowa stan repozytorium, listę plików i historię; niczego nie zmienia na serwerze). */
function header(t, entry) {
  return {
    tytul: (t.sciezka ? t.sciezka + " · " : "") + "Repozytorium konfiguracji", kicker: topicLabelOfState(t), h1: "Repozytorium konfiguracji",
    lead: "Pliki konfiguracji i dokumentacji serwera z historią gita. Zmiany widać na czerwono i zielono, a zapis zatwierdza się w historii z opisem.",
    refresh: () => uniewaznijKonfiguracje(t.serwer), freshness: { at: entry && entry.pobrano ? entry.pobrano : null, source: "manual", connected: serviceConnected() },
    back: t.sciezka ? { address: adresKonfiguracji(t.serwer) } : undefined,
  };
}

function statystykiStanu(stan) {
  const glowa = stan.glowa || {};
  return [
    { etykieta: "Gałąź", wartosc: stan.galaz || "odłączona", slowna: true, opis: "Gałąź repozytorium, na której zapisywane są zmiany. Odłączona głowa blokuje zapis." },
    { etykieta: "Niezatwierdzone", wartosc: liczba(stan.liczba_zmian, 0), opis: "Pliki zmienione w katalogu roboczym, które nie trafiły jeszcze do historii." },
    { etykieta: "Do wypchnięcia", wartosc: Number.isFinite(stan.przed_origin) ? liczba(stan.przed_origin, 0) : null, opis: "Zatwierdzenia, których nie ma jeszcze w repozytorium zdalnym (według lokalnego odwołania)." },
    { etykieta: "Do pobrania", wartosc: Number.isFinite(stan.za_origin) ? liczba(stan.za_origin, 0) : null, opis: "Zatwierdzenia z repozytorium zdalnego, których serwer jeszcze nie pobrał (według lokalnego odwołania)." },
    { etykieta: "Ostatnie zatwierdzenie", wartosc: glowa.rewizja ? String(glowa.rewizja).slice(0, 7) : null, slowna: true, kontekst: glowa.temat || null, opis: "Skrót i temat ostatniego zatwierdzenia na gałęzi." },
  ];
}

function uwagiStanu(stan) {
  const uwagi = podsumujStan(stan);
  if (!uwagi.length) return null;
  return h("div", { klasa: "komunikaty", klucz: "konfiguracja|uwagi" }, uwagi.map((u) => komunikat(u.poziom === "krytyczne" ? "krytyczne" : (u.poziom === "info" ? "info" : "uwaga"), u.tekst, null)));
}

function stateSection(stan) {
  const glowa = stan.glowa || {};
  const autor = stan.autor || {};
  return section({ key: "config-repo-state", title: "Stan repozytorium" }, factList({ key: "stan-repozytorium", label: "Stan repozytorium", items: [
    { id: "dir", label: "Katalog", value: stan.korzen, mono: true, copy: true }, { id: "branch", label: "Gałąź", value: stan.galaz || "odłączona" },
    { id: "head", label: "Ostatnie zatwierdzenie", value: glowa.rewizja ? String(glowa.rewizja).slice(0, 7) + ": " + glowa.temat : null },
    { id: "author", label: "Autor ostatniego zatwierdzenia", value: glowa.autor ? glowa.autor + (glowa.email ? " <" + glowa.email + ">" : "") : null }, { id: "time", label: "Czas", value: czasZWiekiem(glowa.czas) },
    { id: "mine", label: "Autor Twoich zapisów", value: autor.nazwa ? autor.nazwa + (autor.email ? " <" + autor.email + ">" : "") : null },
    { id: "git", label: "Strona Git", value: "Klon repozytorium na liście Git", href: gitAddress(stan), linkLabel: CONFIG_REPO_LABELS.gitOpen },
  ] }));
}

async function loadWorkingDiff(server, path) {
  return readConfigRepo(server, "roznica", { sciezka: path, od: "HEAD", do: "robocza", kontekst: 3 });
}

function workingDiffDetail(path, diff) {
  if (diff.rodzaj === "binarny") return komunikat("info", "To plik binarny, więc nie ma różnic tekstowych.", null);
  if (diff.rodzaj === "bez-zmian") return pustyKomunikat("Plik nie ma niezatwierdzonych zmian.", "ok");
  return widokRoznic({ klucz: "konfiguracja-roznice-robocze-" + path, etykieta: "Różnice w pliku " + path, wiersze: tablica(diff.wiersze) });
}

function changedSection(server, stan) {
  const changes = tablica(stan.zmiany);
  if (!changes.length) return section({ key: "config-repo-changes", title: "Niezatwierdzone zmiany" }, komunikat("info", "Katalog roboczy jest czysty: wszystko jest zatwierdzone.", null));
  const items = changes.map((z, i) => ({ id: configRowId(z.sciezka, i), z }));
  const kinds = [...new Set(items.map((item) => item.z.rodzaj))];
  const kindOptions = kinds.map((kind) => ({ value: kind, label: (RODZAJE_ZMIAN[kind] ? RODZAJE_ZMIAN[kind].tekst : kind) }));
  return section({ key: "config-repo-changes", title: "Niezatwierdzone zmiany", subtitle: "Pliki zmienione poza historią gita. Wiersz pokazuje różnice, a plik otwiera się do edycji." },
    filterList({
      key: "config-repo-changes", items, step: 15, label: "Filtry zmian", text: (item) => item.z.sciezka, dimensions: kinds.length > 1 ? [{ id: "rodzaj", label: "Rodzaj", value: (item) => item.z.rodzaj, options: kindOptions }] : [],
      render: (visible) => dataTable({
        key: "config-repo-changes", label: "Niezatwierdzone zmiany", rows: visible, rowLabel: (row) => row.z.sciezka, emptyText: "Brak zmian.",
        columns: [
          { id: "file", label: "Plik", priority: 1, sortable: true, main: true, technical: true, title: (row) => row.z.sciezka, value: (row) => row.z.sciezka, render: (row) => h("span", { klasa: "mono" }, row.z.sciezka) },
          { id: "kind", label: "Rodzaj", priority: 1, sortable: true, value: (row) => opisRodzajuZmiany(row.z.rodzaj).tekst, render: (row) => plakietka(opisRodzajuZmiany(row.z.rodzaj).poziom, opisRodzajuZmiany(row.z.rodzaj).tekst, row.z.w_indeksie ? "Zmiana jest już w indeksie gita." : null) },
          { id: "index", label: "Indeks", priority: 3, value: (row) => (row.z.w_indeksie ? "W indeksie" : "—") },
        ],
        actions: (row) => (row.z.rodzaj === "usuniety" ? {} : { main: { label: CONFIG_REPO_LABELS.showDiff, rowClick: true, icon: "strzalka", href: adresKonfiguracji(server, row.z.sciezka, { karta: "roznice" }), attrs: { "data-akcja": "change-diff" } }, more: [{ id: "change-edit", label: CONFIG_REPO_LABELS.edit, href: adresKonfiguracji(server, row.z.sciezka, { karta: "edycja" }) }] }),
        expand: { what: "różnice pliku", height: 160, load: (row) => loadWorkingDiff(server, row.z.sciezka), render: (row, diff) => workingDiffDetail(row.z.sciezka, diff) },
      }),
    }),
    stan.zmiany_obcieto ? h("p", { klasa: "k-maly", klucz: "konfiguracja|zmiany-obciete" }, "Lista obcięta; pozostałe " + ilosc(stan.liczba_zmian - changes.length, "plik", "pliki", "plików") + " pokaże wyszukiwanie w drzewie.") : null);
}

function newFileError(value, files) {
  const path = String(value).trim();
  if (!sciezkaWzgledna(path)) return "Podaj ścieżkę względną w repozytorium, np. katalog/plik.conf: bez ukośnika na początku i bez „..”.";
  if (files.includes(path)) return "Taki plik już jest w repozytorium.";
  const parent = przodkowie(path).pop();
  if (parent && !files.some((p) => p.startsWith(parent + "/"))) return "Katalog „" + parent + "” nie istnieje w repozytorium. Wybierz istniejący katalog.";
  return null;
}

/* Nowy plik: ścieżka w istniejącym katalogu repozytorium; samo utworzenie to zapis z karty Edycja (zatwierdzenie z opisem), więc tu tylko sprawdzenie ścieżki i przejście. */
function newFileSection(server) {
  const list = odczytKonfiguracji(server, "pliki", { rewizja: "robocza" }, { maxWiekMs: 60000 });
  const files = list.dane ? tablica(list.dane.pliki) : [];
  const form = ensureForm("config-repo-new-file|" + server, [{ id: "path", title: "Ścieżka", fields: [{ id: "path", type: "text", label: "Ścieżka nowego pliku", required: true, mono: true,
    hint: "Względna w repozytorium, w istniejącym katalogu, np. katalog/nazwa-pliku.", validate: (value) => newFileError(value, files) }] }], { path: "" });
  const close = () => { resetForm(form); newFile.open = false; odswiezWidok(); };
  const next = () => {
    if (validateForm(form) !== null) { odswiezWidok(); focusFirstInvalid(form); return; }
    const path = form.values.path.trim();
    resetForm(form);
    unregisterLeaveGuard(form.key);
    dropForm(form.key);
    newFile.open = false;
    location.hash = adresKonfiguracji(server, path, { karta: "edycja" });
  };
  return section({ key: "config-repo-new-file", title: CONFIG_REPO_LABELS.newFile, subtitle: "Plik powstaje dopiero po zapisie z opisem zatwierdzenia." },
    formView(form, { label: CONFIG_REPO_LABELS.newFile, onApply: next }),
    h("div", { klasa: "configuration-repository-przyciski", klucz: "nowy-plik|przyciski" },
      h("button", { type: "button", klasa: "button button-maly", "data-akcja": "new-file-next", onclick: next }, CONFIG_REPO_LABELS.next),
      h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "new-file-cancel", onclick: close }, "Anuluj")));
}

function toggleNewFile() {
  newFile.open = !newFile.open;
  odswiezWidok();
}

function repoActions(t, stan) {
  const git = { id: "git-page", label: CONFIG_REPO_LABELS.gitPage, href: gitAddress(stan) };
  if (t.sciezka) {
    const actions = fileActions(t);
    return { main: actions.main, more: [{ id: "new-file", label: CONFIG_REPO_LABELS.newFile, onclick: toggleNewFile }].concat(actions.more, [git]) };
  }
  return { main: { id: "new-file", label: CONFIG_REPO_LABELS.newFile, onclick: toggleNewFile }, more: [git] };
}

function repoCardContent(t, stan) {
  const card = repoCard(t);
  if (card === "historia") return historiaRepozytorium(t.serwer);
  if (card === "deployment") return widokWdrozen(t.serwer, stan);
  return [stateSection(stan), changedSection(t.serwer, stan)];
}

export function widokKonfiguracji(t) {
  if (!serviceConnected()) return Object.assign(header(t, null), { tresc: [komunikat("info", "Repozytorium konfiguracji jest dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  const entry = odczytKonfiguracji(t.serwer, "stan", {}, { maxWiekMs: WIEK_STANU_MS });
  const base = header(t, entry);
  if (!entry.dane) {
    const resource = entryResource(entry, () => ponowOdczyt(t.serwer, "stan", {}));
    return Object.assign(base, { tresc: [section({ key: "config-repo-state", title: "Stan repozytorium", resource, resourceOptions: { what: "stan repozytorium", height: 320 }, render: () => null })] });
  }
  const stan = entry.dane;
  const actions = repoActions(t, stan);
  const nowy = !!t.sciezka && isNewFile(t);
  return Object.assign(base, {
    statystyki: statystykiStanu(stan), tabs: t.sciezka ? fileTabs(t) : repoTabs(t), actions,
    tresc: [
      uwagiStanu(stan),
      h("div", { klasa: "configuration-repository-uklad", klucz: "konfiguracja|uklad" },
        drzewoPlikow(t.serwer, t.sciezka, stan.zmiany, { collapsed: !!t.sciezka && NARROW_SCREEN.matches && !nowy }),
        h("div", { klasa: "configuration-repository-panel", klucz: "konfiguracja|panel" }, newFile.open ? newFileSection(t.serwer) : null, t.sciezka ? panelPliku(t, { stan: entry }) : repoCardContent(t, stan))),
    ],
  });
}
