// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { bajty, dataGodzina, ilosc, tablica } from "../../common/formatting.js";
import { h, ikona } from "../../common/dom-tree.js";
import { topicLabelOfState } from "../../common/route-registry.js";
import { MAKS_DLUGOSC_SCIEZKI, adresEdycji, adresObszaru, adresPlikow } from "../../common/routes.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { LABELS } from "../../common/labels.js";
import { createResource } from "../../common/resource-model.js";
import { sortRows } from "../../common/data-table-model.js";
import { parseListState, parseSort } from "../../common/list-state.js";
import { poleTekstowe, poleWyboru } from "../../common/management.js";
import { komunikat } from "../message/message.js";
import { resourceView } from "../resource-state/resource-state.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { closeDetailPanel, detailLayout, openDetailPanel } from "../detail-panel/detail-panel.js";
import { section } from "../section/section.js";
import { moznaZmieniacSerwery } from "../server-addition/server-addition.js";
import { infoKopia, otworzPrzywracanie } from "../backup-point-restore/backup-point-restore.js";
import { otworzUprawnienia } from "../properties/properties.js";
import { filesPropertiesPanel } from "../properties/properties-panel.js";
import { pobierzListe, polaczSciezke, rodzicSciezki, zapytaniePlikow } from "./explorer.js";
import {
  FILES_CONFLICTS, FILES_OPERATIONS, filesDownload, filesMakeDirectory, filesOperationBlock, filesOperationClose, filesOperationConfirm, filesOperationOpen, filesRename, filesResetSelection, filesTableEpoch,
  filesTrash, filesUpload,
} from "./explorer-operations.js";

/* ---------- Eksplorator plików (pakiet „files”): pasek akcji w szkielecie, lista na `data-table` z filtrami (`filter-list`), Właściwości w `detail-panel`, czynności w oknach `confirm` ----------
   Akcja główna szkieletu to „Wyślij pliki”, reszta (nowy katalog i plik, szukanie w podkatalogach, przejście do ścieżki, kosz) jest w „Więcej ▾”. Wiersz ma „Właściwości” i menu „⋯”
   (edycja, pobranie, uprawnienia, zmiana nazwy, kopiowanie, przenoszenie, ZIP, kosz); zaznaczone wpisy mają działania zbiorcze w jednym oknie potwierdzenia. */
const FILES_STEP = 100;
const FILES_ONE_MB = 1024 * 1024;
const FILES_DAY_MS = 86400000;
const FILES_BINARY = /\.(png|jpe?g|gif|webp|avif|bmp|ico|pdf|zip|gz|tgz|xz|bz2|zst|7z|rar|tar|deb|rpm|iso|img|bin|exe|dll|so|o|a|mp3|mp4|mkv|avi|mov|wav|flac|ogg|woff2?|ttf|otf|sqlite3?|db|class|jar|pyc|wasm)$/i;
const FILES_EDIT_LIMIT_B = 2 * 1024 * 1024;
const FILES_TYPES = [["katalog", "Katalogi"], ["plik", "Pliki"], ["dowiazanie", "Dowiązania"], ["inne", "Inne"]];
const FILES_SIZES = [["maly", "Do 1 MB"], ["sredni", "1–100 MB"], ["duzy", "Ponad 100 MB"]];
const FILES_AGES = [["doba", "Ostatnia doba"], ["7-dni", "7 dni"], ["30-dni", "30 dni"], ["starsze", "Starsze"]];

function filesIsDirectory(w) {
  return w.typ === "katalog" || (w.typ === "dowiazanie" && w.cel_katalog);
}

function filesKind(w) {
  return w.typ === "katalog" ? "katalog" : (w.typ === "plik" ? "plik" : (w.typ === "dowiazanie" ? "dowiazanie" : "inne"));
}

function filesCanEdit(w) {
  if (w.typ !== "plik" && !(w.typ === "dowiazanie" && !w.cel_katalog)) return false;
  if (FILES_BINARY.test(w.nazwa)) return false;
  return w.typ === "dowiazanie" || !Number.isFinite(w.rozmiar) || w.rozmiar <= FILES_EDIT_LIMIT_B;
}

function filesSizeBucket(row) {
  if (row.wpis.typ !== "plik" || !Number.isFinite(row.wpis.rozmiar)) return "brak";
  return row.wpis.rozmiar < FILES_ONE_MB ? "maly" : (row.wpis.rozmiar <= 100 * FILES_ONE_MB ? "sredni" : "duzy");
}

function filesAgeBucket(row) {
  const time = Date.parse(row.wpis.zmieniono);
  if (!Number.isFinite(time)) return "brak";
  const age = Date.now() - time;
  return age < FILES_DAY_MS ? "doba" : (age < 7 * FILES_DAY_MS ? "7-dni" : (age < 30 * FILES_DAY_MS ? "30-dni" : "starsze"));
}

function filesInput(key, value, change, submit, cancel, label) {
  return h("input", {
    type: "text", klasa: "field-plikow", klucz: key, wartosc: value, "aria-label": label, placeholder: label, spellcheck: "false", autocapitalize: "off", autocomplete: "off",
    oninput: (e) => change(e.target.value),
    onkeydown: (e) => { if (e.key === "Enter") { e.preventDefault(); submit(); } else if (e.key === "Escape") { e.preventDefault(); cancel(); } },
  });
}

function filesBreadcrumbs(serwer, sciezka) {
  const parts = sciezka.split("/").filter(Boolean);
  const links = [h("a", { href: adresPlikow(serwer, "/"), klucz: "okr|/" }, "/")];
  let current = "";
  parts.forEach((part, i) => {
    current += "/" + part;
    if (i > 0) links.push(h("span", { klasa: "explorer-sciezka-separator", "aria-hidden": "true", klucz: "okr-sep|" + current }, "/"));
    links.push(i === parts.length - 1 ? h("span", { klucz: "okr|" + current, "aria-current": "page" }, part) : h("a", { href: adresPlikow(serwer, current), klucz: "okr|" + current }, part));
  });
  return h("nav", { klasa: "explorer-sciezka", "aria-label": "Ścieżka katalogu na serwerze", klucz: "sciezka-plikow", "data-files": "path" }, links);
}

/* Lista katalogu jako zasób: ładowanie, odświeżanie ze starą listą, błąd z „Spróbuj ponownie”, pusty katalog. */
function filesResource(pl, key, serwer, sciezka) {
  const resource = createResource({ source: "manual" });
  resource.reload = () => pobierzListe(serwer, sciezka);
  const data = pl.klucz === key ? pl.dane : null;
  if (data) {
    resource.data = data;
    resource.fetchedAt = pl.czas || null;
    resource.state = pl.trwa === key ? "refreshing" : (data.wpisy.length ? "ready" : "empty");
  } else if (pl.blad && pl.klucz === key) {
    resource.state = "error";
    resource.error = { message: pl.blad, code: null };
  } else {
    resource.state = "loading";
  }
  return resource;
}

function filesColumns(t, ro) {
  const pl = app.pliki;
  return [
    {
      id: "nazwa", label: "Nazwa", priority: 1, sortable: true, main: true, value: (row) => (row.dir ? "0" : "1") + row.wpis.nazwa,
      render: (row) => {
        const w = row.wpis;
        const path = polaczSciezke(t.sciezka, w.nazwa);
        if (!ro && pl.zmianaNazwy && pl.zmianaNazwy.nazwa === w.nazwa) {
          const save = () => filesRename(t, w, pl.zmianaNazwy.nowa);
          const cancel = () => { pl.zmianaNazwy = null; odswiezWidok(); };
          return h("span", { klasa: "button-rzad", klucz: "nazwa-edycja" },
            filesInput("nowa-nazwa|" + w.nazwa, pl.zmianaNazwy.nowa, (v) => { pl.zmianaNazwy.nowa = v; }, save, cancel, "Nowa nazwa"),
            h("button", { type: "button", klasa: "button button-maly", "data-akcja": "files-rename-save", onclick: save }, "Zapisz"),
            h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "files-rename-cancel", onclick: cancel }, LABELS.cancel),
            w.krytyczny ? h("span", { klasa: "eksplorator-krytyczny", klucz: "krytyczny-nazwa", rola: "alert" }, ikona("uwaga"), "Wpis krytyczny dla serwera: zmiana nazwy może uszkodzić system albo zatrzymać usługi.") : null);
        }
        const icon = ikona(w.typ === "dowiazanie" ? "dowiazanie" : (row.dir ? "katalog" : "plik"));
        const label = [icon, h("span", null, w.nazwa)];
        let name;
        if (row.dir) name = h("a", { href: adresPlikow(t.serwer, path), klasa: "eksplorator-nazwa", klucz: "nazwa", "data-files": "name" }, label);
        else if (w.typ === "plik" || w.typ === "dowiazanie") name = h("a", { href: adresEdycji(t.serwer, path), klasa: "eksplorator-nazwa", klucz: "nazwa", "data-files": "name" }, label);
        else name = h("span", { klasa: "eksplorator-nazwa", klucz: "nazwa", "data-files": "name" }, label);
        return [name, w.typ === "dowiazanie" && w.cel ? h("span", { klasa: "eksplorator-cel-dowiazania" }, "→ " + w.cel) : null];
      },
    },
    { id: "zmieniono", label: "Zmieniono", priority: 2, sortable: true, value: (row) => row.wpis.zmieniono || null, render: (row) => dataGodzina(row.wpis.zmieniono) || "—" },
    { id: "rozmiar", label: "Rozmiar", priority: 3, sortable: true, numeric: true, value: (row) => (row.wpis.typ === "plik" ? row.wpis.rozmiar : null), render: (row) => (row.wpis.typ === "plik" ? bajty(row.wpis.rozmiar) : "—") },
    {
      id: "wlasciciel", label: "Właściciel", priority: 4, sortable: true, value: (row) => row.wpis.wlasciciel || null,
      render: (row) => h("span", { opis: "Prawa dostępu: " + row.wpis.prawa + ", grupa " + row.wpis.grupa + "." }, row.wpis.wlasciciel),
    },
  ];
}

/* ---------- Działania wiersza i zbiorcze ---------- */
function filesRowMenu(t, row, ro, d) {
  const pl = app.pliki;
  const w = row.wpis;
  const path = polaczSciezke(t.sciezka, w.nazwa);
  const items = [];
  if (filesCanEdit(w)) items.push({ id: "edit", label: ro ? "Podgląd" : "Edytuj", href: adresEdycji(t.serwer, path) });
  if (w.typ === "plik") items.push({ id: "download", label: "Pobierz", onclick: () => filesDownload(t, [w.nazwa]) });
  if (ro) {
    if (d.kopia && t.sciezka !== d.kopia.katalog && ["plik", "katalog", "dowiazanie"].includes(w.typ)) items.push({ id: "restore", label: "Przywróć", onclick: () => otworzPrzywracanie(t.serwer, path, d.kopia) });
    return items;
  }
  if (w.typ === "plik" || w.typ === "katalog") items.push({ id: "permissions", label: "Uprawnienia", onclick: () => otworzUprawnienia(t.serwer, t.sciezka, [w.nazwa]) });
  items.push({ id: "rename", label: "Zmień nazwę", onclick: () => { pl.zmianaNazwy = { nazwa: w.nazwa, nowa: w.nazwa }; odswiezWidok(); } });
  if (["plik", "katalog", "dowiazanie"].includes(w.typ)) {
    items.push({ id: "copy", label: "Kopiuj…", onclick: () => filesOperationOpen(t, "kopiuj", [w.nazwa]) });
    items.push({ id: "move", label: "Przenieś…", onclick: () => filesOperationOpen(t, "przenies", [w.nazwa]) });
  }
  if (w.typ === "plik" || w.typ === "katalog") items.push({ id: "zip", label: "Spakuj do ZIP…", onclick: () => filesOperationOpen(t, "spakuj", [w.nazwa]) });
  items.push({ id: "trash", label: LABELS.delete + "…", danger: true, onclick: () => filesTrash(t, [w]) });
  return items;
}

function filesBulkButtons(t, chosen, ro, d) {
  const entries = chosen.map((row) => row.wpis);
  const names = entries.map((w) => w.nazwa);
  const files = entries.filter((w) => w.typ === "plik");
  const permissible = entries.filter((w) => w.typ === "plik" || w.typ === "katalog");
  const button = (action, label, onclick, extra) => h("button", Object.assign({ type: "button", klasa: "button button-obrys button-maly", "data-akcja": action, klucz: action, onclick }, extra || {}), label);
  const buttons = [];
  if (files.length) buttons.push(button("files-bulk-download", "Pobierz", () => filesDownload(t, files.map((w) => w.nazwa))));
  if (ro) return buttons;
  buttons.push(button("files-bulk-trash", "Do kosza", () => filesTrash(t, entries), { klasa: "button button-niebezpieczny button-maly" }));
  buttons.push(button("files-bulk-copy", "Kopiuj…", () => filesOperationOpen(t, "kopiuj", names)));
  buttons.push(button("files-bulk-move", "Przenieś…", () => filesOperationOpen(t, "przenies", names)));
  buttons.push(button("files-bulk-zip", "Spakuj do ZIP…", () => filesOperationOpen(t, "spakuj", names)));
  if (permissible.length) buttons.push(button("files-bulk-permissions", "Uprawnienia", () => otworzUprawnienia(t.serwer, t.sciezka, permissible.map((w) => w.nazwa))));
  return buttons;
}

function filesPanelActions(t, row, ro, d) {
  const pl = app.pliki;
  const w = row.wpis;
  const path = polaczSciezke(t.sciezka, w.nazwa);
  const actions = [];
  if (row.dir) actions.push({ id: "panel-open", label: "Otwórz", onclick: () => { location.hash = adresPlikow(t.serwer, path); } });
  if (filesCanEdit(w)) actions.push({ id: "panel-edit", label: ro ? "Podgląd" : "Edytuj", onclick: () => { location.hash = adresEdycji(t.serwer, path); } });
  if (w.typ === "plik") actions.push({ id: "panel-download", label: "Pobierz", onclick: () => filesDownload(t, [w.nazwa]) });
  if (ro) {
    if (d.kopia && t.sciezka !== d.kopia.katalog && ["plik", "katalog", "dowiazanie"].includes(w.typ)) actions.push({ id: "panel-restore", label: "Przywróć z kopii", onclick: () => otworzPrzywracanie(t.serwer, path, d.kopia) });
    return actions;
  }
  if (w.typ === "plik" || w.typ === "katalog") actions.push({ id: "panel-permissions", label: "Uprawnienia", onclick: () => otworzUprawnienia(t.serwer, t.sciezka, [w.nazwa]) });
  actions.push({ id: "panel-rename", label: "Zmień nazwę", onclick: () => { pl.zmianaNazwy = { nazwa: w.nazwa, nowa: w.nazwa }; closeDetailPanel(); } });
  if (["plik", "katalog", "dowiazanie"].includes(w.typ)) {
    actions.push({ id: "panel-copy", label: "Kopiuj…", onclick: () => { closeDetailPanel(); filesOperationOpen(t, "kopiuj", [w.nazwa]); } });
    actions.push({ id: "panel-move", label: "Przenieś…", onclick: () => { closeDetailPanel(); filesOperationOpen(t, "przenies", [w.nazwa]); } });
  }
  if (w.typ === "plik" || w.typ === "katalog") actions.push({ id: "panel-zip", label: "Spakuj do ZIP…", onclick: () => { closeDetailPanel(); filesOperationOpen(t, "spakuj", [w.nazwa]); } });
  actions.push({ id: "panel-trash", label: LABELS.delete + "…", danger: true, onclick: () => filesTrash(t, [w]).then((ok) => { if (ok) closeDetailPanel(); }) });
  return actions;
}

/* ---------- Formularz kopiowania, przenoszenia i pakowania (parametry; potwierdzenie to okno `confirm`) ---------- */
function filesOperationForm(t, d) {
  const pl = app.pliki;
  const z = pl.zbiorcza;
  if (!z) return null;
  const op = FILES_OPERATIONS[z.rodzaj];
  const entries = z.nazwy.map((name) => d.wpisy.find((w) => w.nazwa === name)).filter(Boolean);
  if (z.postep) {
    return h("p", { klasa: "loading explorer-pasek-zaznaczonych", rola: "status", klucz: "zbiorcza|postep", "data-files": "operation-progress" }, h("span", { klasa: "loading-kolko" }),
      op.running + (z.postep.razem > 1 ? " " + z.postep.numer + " z " + z.postep.razem : "") + "…");
  }
  if (!entries.length) return null;
  const block = filesOperationBlock(t, z);
  const submit = () => { if (!block) filesOperationConfirm(t, entries); };
  return h("form", {
    klasa: "management-form explorer-pasek-zaznaczonych", klucz: "zbiorcza|" + z.rodzaj, novalidate: true, autocomplete: "off", "aria-label": op.title, "data-files": "operation-form", "data-files-operation": z.rodzaj,
    onsubmit: (e) => { e.preventDefault(); submit(); },
  },
  h("p", { klasa: "k-etykieta", klucz: "zbiorcza|tytul" }, op.title + ": " + ilosc(entries.length, "wpis", "wpisy", "wpisów")),
  poleTekstowe({ klucz: "zbiorcza-katalog", etykieta: z.rodzaj === "spakuj" ? "Katalog archiwum" : "Katalog docelowy", wartosc: z.katalog, maks: MAKS_DLUGOSC_SCIEZKI, zmiana: (v) => { z.katalog = v; odswiezWidok(); } }),
  z.rodzaj === "spakuj" ? poleTekstowe({ klucz: "zbiorcza-nazwa", etykieta: "Nazwa archiwum", wartosc: z.nazwa, maks: 255, zmiana: (v) => { z.nazwa = v; odswiezWidok(); } }) : null,
  poleWyboru({ klucz: "zbiorcza-konflikt", etykieta: "Gdy nazwa jest zajęta", wartosc: z.konflikt, opcje: FILES_CONFLICTS, zmiana: (v) => { z.konflikt = v; odswiezWidok(); } }),
  h("div", { klasa: "button-rzad", klucz: "zbiorcza|przyciski" },
    h("button", { type: "submit", klasa: "button button-maly", klucz: "zbiorcza|dalej", "data-akcja": "files-operation-next", "aria-disabled": block ? "true" : null, opis: block || null }, op.verb + " (" + entries.length + ")…"),
    h("button", { type: "button", klasa: "button button-obrys button-maly", klucz: "zbiorcza|anuluj", "data-akcja": "files-operation-cancel", onclick: filesOperationClose }, LABELS.cancel)),
  block && z.katalog.trim() ? h("p", { klasa: "przyciszone", klucz: "zbiorcza|powod" }, block) : null);
}

/* ---------- Szukanie w podkatalogach (żądanie do usługi) ---------- */
async function filesDeepSearch(serwer, sciezka) {
  const sz = app.pliki.szukanie;
  if (sz.trwa || !sz.wzor.trim()) return;
  sz.trwa = true;
  sz.blad = null;
  odswiezWidok();
  const w = await zapytaniePlikow("/api/pliki/szukaj", { serwer, sciezka, wzor: sz.wzor.trim() }, 90000);
  sz.trwa = false;
  sz.wynik = w.ok ? w.dane : null;
  sz.blad = w.ok ? null : w.blad;
  odswiezWidok();
}

function filesSearchClear() {
  app.pliki.szukanie = { wzor: "", trwa: false, wynik: null, blad: null, otwarte: true };
  odswiezWidok();
}

function filesSearchResults(t, wynik) {
  const rows = tablica(wynik.wyniki).map((w, i) => ({ id: w.nieczytelna ? "nieczytelny|" + i : w.sciezka, wpis: w, dir: w.typ === "katalog" || (w.typ === "dowiazanie" && w.cel_katalog) }));
  return h("div", { klasa: "eksplorator-wyniki", klucz: "wyniki-szukania", "data-files": "search-results" },
    h("p", { klasa: "przyciszone", rola: "status" }, rows.length ? "Znaleziono: " + rows.length + (wynik.przerwane ? " (pokazano pierwsze wyniki; zawęź szukanie)" : "") : "Nic nie znaleziono dla „" + wynik.wzor + "”."),
    rows.length ? dataTable({
      key: "pliki-wyniki|" + t.serwer + "|" + t.sciezka, label: "Wyniki szukania w podkatalogach", rows, rowLabel: (row) => row.wpis.sciezka,
      columns: [
        {
          id: "sciezka", label: "Ścieżka", priority: 1, main: true,
          render: (row) => {
            const w = row.wpis;
            const label = [ikona(row.dir ? "katalog" : "plik"), h("span", null, w.sciezka)];
            return w.nieczytelna ? h("span", { klasa: "eksplorator-nazwa", opis: "Nazwa zawiera bajty spoza UTF-8, więc strona nie może jej otworzyć." }, label)
              : h("a", { href: row.dir ? adresPlikow(t.serwer, w.sciezka) : adresEdycji(t.serwer, w.sciezka), klasa: "eksplorator-nazwa" }, label);
          },
        },
        { id: "rozmiar", label: "Rozmiar", priority: 3, numeric: true, render: (row) => (row.wpis.typ === "plik" ? bajty(row.wpis.rozmiar) : "—") },
        { id: "zmieniono", label: "Zmieniono", priority: 2, render: (row) => dataGodzina(row.wpis.zmieniono) || "—" },
      ],
    }) : null);
}

function filesSearchSection(t) {
  const pl = app.pliki;
  const sz = pl.szukanie;
  if (!sz.otwarte) return null;
  const search = () => filesDeepSearch(t.serwer, t.sciezka);
  return section({
    key: "pliki-szukanie", title: "Szukaj w podkatalogach", subtitle: "Szuka po nazwie w tym katalogu i pod nim; wynik pokazuje pełne ścieżki.",
    actions: h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "files-search-close", klucz: "szukanie-zamknij", onclick: () => { pl.szukanie = { wzor: "", trwa: false, wynik: null, blad: null, otwarte: false }; odswiezWidok(); } }, LABELS.close),
  },
  h("div", { klasa: "button-rzad explorer-idz-do", klucz: "szukanie" },
    filesInput("szukaj-pole|" + t.serwer + "|" + t.sciezka, sz.wzor, (v) => { sz.wzor = v; }, search, filesSearchClear, "Szukaj w tym katalogu"),
    h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "files-search-run", disabled: sz.trwa ? true : null, onclick: search }, ikona("lupa"), sz.trwa ? "Szukam…" : LABELS.search),
    sz.wynik || sz.blad ? h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "files-search-clear", onclick: filesSearchClear }, "Wyczyść wyniki") : null),
  sz.blad ? komunikat("krytyczne", sz.blad) : (sz.wynik ? filesSearchResults(t, sz.wynik) : null));
}

/* Plik wskazany w adresie (?plik=): zaznaczany i przewijany do widoku raz na każde wejście w adres (robi to `przewinDoWskazanegoPliku` w programie głównym). */
function filesPointedFile(t, d, key) {
  const pl = app.pliki;
  const name = t.parametry && t.parametry.plik;
  if (!d || !name) return;
  const mark = key + "|" + name + "|" + app.nr;
  if (pl.wskazany === mark) return;
  pl.wskazany = mark;
  filesResetSelection();
  if (d.wpisy.some((w) => w.nazwa === name)) pl.przewinDo = name;
  else pl.komunikat = { ok: false, tekst: "W tym katalogu nie ma " + name + ". Plik mógł zostać przeniesiony albo usunięty." };
}

/* ---------- Lista: filtry (szukaj, typ, rozmiar, data) i tabela ---------- */
function filesDimension(rows, state, id, label, bucket, options) {
  const chosen = state.filters[id] || [];
  return { id, label, value: bucket, options: options.filter(([value]) => rows.some((row) => bucket(row) === value) || chosen.includes(value)).map(([value, text]) => ({ value, label: text })) };
}

function filesDimensions(rows, state) {
  return [
    filesDimension(rows, state, "typ", "Typ", (row) => row.kind, FILES_TYPES),
    filesDimension(rows, state, "rozmiar", "Rozmiar", filesSizeBucket, FILES_SIZES),
    filesDimension(rows, state, "data", "Zmieniono", filesAgeBucket, FILES_AGES),
  ].filter((dimension) => dimension.options.length);
}

function filesList(t, d, ro, key, rows, listName) {
  const state = parseListState(app.trasa ? app.trasa.parametry : {}, { sort: "nazwa" });
  const columns = filesColumns(t, ro);
  const sort = parseSort(state.sort);
  const sortColumn = columns.find((column) => column.id === sort.key);
  const ordered = sortColumn ? sortRows(rows, sortColumn, sort.descending) : rows;
  const pointed = t.parametry && t.parametry.plik ? ordered.findIndex((row) => row.id === t.parametry.plik) : -1;
  const dimensions = filesDimensions(ordered, state);
  const filtered = filterList({
    key, items: ordered, step: Math.max(FILES_STEP, pointed + 1), label: "Filtry listy plików", text: (row) => row.wpis.nazwa + " " + (row.wpis.cel || "") + " " + (row.wpis.wlasciciel || ""), dimensions, emptyText: "Brak pozycji.",
    render: (visible) => dataTable({
      key, label: listName, defaultSort: "nazwa", rows: visible, select: true, rowLabel: (row) => row.wpis.nazwa, emptyText: "Brak pozycji.", columns,
      actions: (row) => ({
        main: { label: "Właściwości", rowClick: true, icon: "info", attrs: { "data-panel-opener": row.id, "data-files": "properties" }, onclick: () => openDetailPanel(row.id) },
        more: filesRowMenu(t, row, ro, d),
      }),
      bulk: (picked) => filesBulkButtons(t, picked, ro, d),
    }),
  });
  const panel = filesPropertiesPanel({ key: "pliki", rows, serwer: t.serwer, katalog: t.sciezka, stamp: app.pliki.czas || 0, actions: (row) => filesPanelActions(t, row, ro, d) });
  return detailLayout(filtered, panel);
}

function filesRows(d) {
  return d.wpisy.filter((w) => !w.nieczytelna).map((w) => ({ id: w.nazwa, wpis: w, dir: filesIsDirectory(w), kind: filesKind(w) }));
}

function filesUnreadable(d) {
  const bad = d.wpisy.filter((w) => w.nieczytelna);
  if (!bad.length) return null;
  return komunikat("info", "Pominięto " + ilosc(bad.length, "wpis", "wpisy", "wpisów") + " z nazwą spoza UTF-8 (" + bad.slice(0, 3).map((w) => w.nazwa).join(", ") + (bad.length > 3 ? " i inne" : "") + "): strona nie może ich otworzyć ani zmienić. Użyj terminala.");
}

function filesUploadField(t, key) {
  return h("label", {
    klasa: "button", klucz: "akcja-glowna", tabindex: "0", "data-akcja": "files-upload",
    onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.currentTarget.querySelector("input").click(); } },
  }, ikona("wyslij"), "Wyślij pliki",
  h("input", { type: "file", multiple: true, hidden: true, klucz: "wyslij-pole|" + key, "data-files": "upload-input", onchange: (e) => { const picked = Array.from(e.target.files || []); e.target.value = ""; filesUpload(t, picked); } }));
}

function filesShellActions(t, ro, key) {
  const pl = app.pliki;
  const more = [];
  if (!ro) {
    more.push({ id: "new-directory", label: "Nowy katalog", onclick: () => { pl.nowy = { rodzaj: "katalog", nazwa: "" }; odswiezWidok(); } });
    more.push({ id: "new-file", label: "Nowy plik", onclick: () => { pl.nowy = { rodzaj: "plik", nazwa: "" }; odswiezWidok(); } });
  }
  more.push({ id: "search-deep", label: "Szukaj w podkatalogach", onclick: () => { pl.szukanie.otwarte = true; odswiezWidok(); } });
  more.push({ id: "go-to", label: "Przejdź do…", onclick: () => { pl.przejdz = pl.przejdz === null ? t.sciezka : pl.przejdz; odswiezWidok(); } });
  if (t.sciezka !== "/") more.push({ id: "up", label: LABELS.up, href: adresPlikow(t.serwer, rodzicSciezki(t.sciezka)) });
  more.push({ id: "trash-area", label: "Kosz", href: adresObszaru(t.serwer, "kosz") });
  return { main: ro ? null : filesUploadField(t, key), more };
}

function filesAddressRow(t) {
  const pl = app.pliki;
  if (pl.przejdz === null || pl.przejdz === undefined) return null;
  const go = () => {
    const target = (pl.przejdz || "").trim();
    if (target.startsWith("/")) { pl.przejdz = null; pl.komunikat = null; location.hash = adresPlikow(t.serwer, target.replace(/\/+$/, "") || "/"); }
    else { pl.komunikat = { ok: false, tekst: target ? "Podaj ścieżkę bezwzględną, czyli zaczynającą się od ukośnika, np. /var/log." : "Wpisz ścieżkę katalogu, np. /var/log." }; odswiezWidok(); }
  };
  const cancel = () => { pl.przejdz = null; odswiezWidok(); };
  return h("div", { klasa: "button-rzad explorer-idz-do", klucz: "idz-do", "data-files": "go-to" },
    filesInput("idz-do-pole", pl.przejdz, (v) => { pl.przejdz = v; }, go, cancel, "Ścieżka katalogu"),
    h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "files-go", onclick: go }, "Przejdź"),
    h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "files-go-cancel", onclick: cancel }, LABELS.cancel));
}

function filesNewEntryRow(t) {
  const pl = app.pliki;
  if (!pl.nowy) return null;
  const create = () => {
    const name = pl.nowy.nazwa.trim();
    if (!name) return;
    if (pl.nowy.rodzaj === "katalog") filesMakeDirectory(t, name);
    else { app.edycja.nowy = true; pl.nowy = null; location.hash = adresEdycji(t.serwer, polaczSciezke(t.sciezka, name)); }
  };
  const cancel = () => { pl.nowy = null; odswiezWidok(); };
  return h("div", { klasa: "button-rzad explorer-nowy-wpis", klucz: "nowy|" + pl.nowy.rodzaj, "data-files": "new-entry" },
    filesInput("nowy-pole|" + pl.nowy.rodzaj, pl.nowy.nazwa, (v) => { pl.nowy.nazwa = v; }, create, cancel, pl.nowy.rodzaj === "katalog" ? "Nazwa katalogu" : "Nazwa pliku"),
    h("button", { type: "button", klasa: "button button-maly", "data-akcja": "files-new-create", onclick: create }, pl.nowy.rodzaj === "katalog" ? "Utwórz katalog" : "Utwórz i edytuj"),
    h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "files-new-cancel", onclick: cancel }, LABELS.cancel));
}

export function filesView(t) {
  const pl = app.pliki;
  const key = t.serwer + "|" + t.sciezka;
  const base = { tytul: "Pliki · " + t.serwer, kicker: topicLabelOfState(t), h1: "Pliki", lead: null, refresh: () => pobierzListe(t.serwer, t.sciezka) };
  if (!moznaZmieniacSerwery()) return Object.assign(base, { tresc: [komunikat("info", "Pliki są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  if (pl.klucz !== key) {
    if (pl.klucz && pl.klucz.split("|")[0] !== t.serwer) pl.komunikat = null;
    filesResetSelection();
    pl.zmianaNazwy = null; pl.usuwany = null; pl.nowy = null; pl.zastap = null; pl.przejdz = null; pl.zbiorcza = null; pl.szukanie = { wzor: "", trwa: false, wynik: null, blad: null, otwarte: false };
    if (pl.trwa !== key) pobierzListe(t.serwer, t.sciezka);
  }
  const d = pl.klucz === key ? pl.dane : null;
  filesPointedFile(t, d, key);
  const ro = !!(d && (d.kosz || d.kopia));
  const resource = filesResource(pl, key, t.serwer, t.sciezka);
  Object.assign(base, { freshness: { at: pl.czas || null, source: "manual", connected: true }, actions: filesShellActions(t, ro, key) });
  const message = pl.komunikat ? h("p", { klasa: pl.komunikat.ok ? "okno-sukces" : "pole-blad", rola: pl.komunikat.ok ? "status" : "alert", klucz: "kom|" + pl.komunikat.tekst, "data-files": "message" },
    ikona(pl.komunikat.ok ? "ok" : "krytyczne"), h("span", null, pl.komunikat.tekst)) : null;
  const upload = pl.wysylanie ? h("div", { klasa: "explorer-wysylanie", rola: "status", klucz: "wysylanie", "data-files": "upload-progress" },
    h("span", null, "Wysyłanie " + pl.wysylanie.nazwa + (pl.wysylanie.razem > 1 ? " (" + pl.wysylanie.numer + " z " + pl.wysylanie.razem + ")" : "") + " · " + pl.wysylanie.procent + "%"),
    h("progress", { max: "100", value: String(pl.wysylanie.procent) })) : null;
  const info = d && d.kopia ? infoKopia(t.serwer, d.kopia)
    : (ro ? komunikat("info", "To jest kosz, tylko do odczytu. Żeby coś zmienić, najpierw przywróć wpis.", h("p", null, h("a", { href: adresObszaru(t.serwer, "kosz") }, "Wróć do kosza"))) : null);
  const listName = "Zawartość katalogu";
  const body = resourceView(resource, {
    key: "pliki", what: "listę plików", emptyWhat: "plików", height: 240, onRetry: () => pobierzListe(t.serwer, t.sciezka),
    render: (data) => {
      const rows = filesRows(data);
      return [
        filesUnreadable(data),
        rows.length ? filesList(t, data, ro, "pliki|" + key + "|" + filesTableEpoch(), rows, listName) : null,
        data.obcieto ? h("p", { klasa: "przyciszone", klucz: "obcieto" }, "Pokazano " + data.wpisy.length + " z " + data.razem + " wpisów.") : null,
      ];
    },
  });
  const zone = h("div", {
    klasa: ["eksplorator-strefa", pl.przeciaganie ? "eksplorator-strefa-nad" : null], klucz: "strefa|" + key, "data-files": "drop-zone",
    ondragover: (e) => { if (Array.from(e.dataTransfer.types || []).includes("Files")) { e.preventDefault(); if (!pl.przeciaganie) { pl.przeciaganie = true; odswiezWidok(); } } },
    ondragleave: (e) => { if (!e.currentTarget.contains(e.relatedTarget)) { pl.przeciaganie = false; odswiezWidok(); } },
    ondrop: (e) => { e.preventDefault(); pl.przeciaganie = false; if (!ro) filesUpload(t, Array.from(e.dataTransfer.files || [])); },
  }, body);
  const operation = d && pl.zbiorcza && !ro ? filesOperationForm(t, d) : null;
  return Object.assign(base, {
    tresc: [h("div", { klasa: "eksplorator", klucz: "eksplorator", "data-files": "page" },
      h("div", { klasa: "explorer-pasek", klucz: "pasek-plikow|" + key }, filesBreadcrumbs(t.serwer, t.sciezka)),
      info, filesAddressRow(t), filesNewEntryRow(t), message, upload, operation, filesSearchSection(t), zone)],
  });
}
