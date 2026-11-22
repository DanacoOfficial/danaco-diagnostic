// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { CZAS, STREFA_CZASOWA } from "../../common/stale.js";
import { bajty, ilosc, liczba, ms, tablica } from "../../common/formatting.js";
import { h, ikona } from "../../common/dom-tree.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { createResource, loadResource } from "../../common/resource-model.js";
import { detailPanel } from "../detail-panel/detail-panel.js";
import { resourceView } from "../resource-state/resource-state.js";
import { polaczSciezke, zapytaniePlikow } from "../explorer/explorer.js";
import { etykietaKopii } from "../backup-point-restore/backup-point-restore.js";
import { opisMigawki } from "../permissions/permissions.js";

/* ---------- Właściwości pliku albo katalogu w panelu szczegółów (`detail-panel`, `?panel=<nazwa>`) obok listy eksploratora ----------
   Fakty z listy są od razu; resztę (czasy, właściciel, prawa, typ zawartości) dociąga jeden odczyt w zasobie `Resource`. Rozmiar katalogu, suma SHA-256 i historia ścieżki liczą się na żądanie
   (przyciski w faktach). Czynności panelu (edycja, pobranie, uprawnienia, zmiana nazwy, kopiowanie, przenoszenie, ZIP, kosz) podaje widok eksploratora, każda ma okno potwierdzenia. */
const FILES_PROPS_LIMIT_SIZE_B = 4 * 1024 ** 3;
const FILES_PROPS_TIME_DIRECTORY_MS = 80000;
const FILES_PROPS_TIME_SUM_MS = 320000;
const FILES_PROPS_STOP_REASONS = { "limit-czasu": "limit czasu", "limit-wpisow": "limit liczby wpisów" };
const FILES_PROPS_HISTORY_LABELS = {
  "pliki-zapisz": "Zapis treści", "pliki-nazwa": "Zmiana nazwy", "pliki-usun": "Usunięcie", "pliki-katalog": "Utworzenie katalogu", "pliki-wyslij": "Wysłanie pliku",
  "pliki-uprawnienia-ustaw": "Zmiana uprawnień", "pliki-przenies": "Przeniesienie", "pliki-kopiuj": "Kopiowanie", "pliki-spakuj": "Spakowanie do ZIP",
  "kosz-przywroc": "Przywrócenie z kosza", "kosz-usun": "Usunięcie z kosza", "pliki-punkt-przywroc": "Przywrócenie z kopii",
};
const FILES_PROPS_FULL_DATE = new Intl.DateTimeFormat("pl-PL", { timeZone: STREFA_CZASOWA, dateStyle: "long", timeStyle: "medium" });
const filesPropsStore = new Map();

function filesPropsDate(iso) {
  const t = ms(iso);
  return t === null ? null : FILES_PROPS_FULL_DATE.format(t);
}

function filesPropsKey(serwer, sciezka) {
  return serwer + "|" + sciezka;
}

/* Stan Właściwości jednej ścieżki: zasób z odczytem, liczenia na żądanie i historia. Nowy odczyt listy katalogu (`stamp`) unieważnia stan, bo wpis mógł się zmienić. */
function filesPropsState(serwer, sciezka, stamp) {
  const key = filesPropsKey(serwer, sciezka);
  if (filesPropsStore.has(key) && filesPropsStore.get(key).stamp !== stamp) filesPropsStore.delete(key);
  if (!filesPropsStore.has(key)) {
    const resource = createResource({ source: "manual" });
    const state = { resource, stamp, size: null, sum: null, history: null };
    resource.reload = () => loadResource(resource, async () => {
      const w = await zapytaniePlikow("/api/pliki/wlasciwosci", { serwer, sciezka }, CZAS.limitStan * 5);
      if (!w.ok) throw new Error(w.blad || "Nie udało się odczytać właściwości.");
      return w.dane;
    }, { onChange: () => odswiezWidok(), force: true });
    filesPropsStore.set(key, state);
  }
  return filesPropsStore.get(key);
}

async function filesPropsCount(state, field, route, serwer, sciezka, limit, fallback) {
  if (state[field] && state[field].trwa) return;
  state[field] = { trwa: true, wynik: null, blad: null };
  odswiezWidok();
  const w = await zapytaniePlikow(route, { serwer, sciezka }, limit);
  state[field] = w.ok ? { trwa: false, wynik: w.dane, blad: null } : { trwa: false, wynik: null, blad: w.blad || fallback };
  odswiezWidok();
}

async function filesPropsLoadHistory(state, serwer, sciezka) {
  if (state.history && state.history.trwa) return;
  state.history = { trwa: true, wpisy: null, blad: null };
  odswiezWidok();
  const w = await zapytaniePlikow("/api/pliki/historia", { serwer, sciezka }, CZAS.limitStan * 5);
  state.history = w.ok ? { trwa: false, wpisy: tablica(w.dane.wpisy), blad: null } : { trwa: false, wpisy: null, blad: w.blad || "Nie udało się odczytać historii." };
  odswiezWidok();
}

function filesPropsButton(label, onclick, action) {
  return h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": action, klucz: action, onclick }, label);
}

function filesPropsTypeText(d) {
  if (d.typ === "plik") return "Plik";
  if (d.typ === "katalog") return "Katalog";
  if (d.typ === "dowiazanie") return d.cel_istnieje ? (d.cel_katalog ? "Dowiązanie symboliczne do katalogu" : "Dowiązanie symboliczne do pliku") : "Dowiązanie symboliczne (cel nie istnieje)";
  return d.rodzaj_specjalny ? d.rodzaj_specjalny.charAt(0).toUpperCase() + d.rodzaj_specjalny.slice(1) : "Plik specjalny";
}

function filesPropsOwner(name, number) {
  return name === String(number) ? name : name + " (" + number + ")";
}

/* Wynik liczenia na żądanie: przycisk, trwanie, błąd z ponowieniem albo wynik. */
function filesPropsCounting(state, field, startLabel, runningText, start, show) {
  const value = state[field];
  if (!value) return filesPropsButton(startLabel, start, "files-props-" + field);
  if (value.trwa) return h("span", { klasa: "loading", rola: "status", klucz: "files-props-" + field + "-trwa" }, h("span", { klasa: "loading-kolko" }), runningText);
  if (value.blad) return h("span", { klasa: "properties-kolumna", klucz: "files-props-" + field + "-blad" }, h("span", { klasa: "properties-blad" }, value.blad), filesPropsButton("Spróbuj ponownie", start, "files-props-" + field));
  return show(value.wynik);
}

function filesPropsDirectorySize(state, serwer, sciezka) {
  const start = () => filesPropsCount(state, "size", "/api/pliki/wlasciwosci/rozmiar", serwer, sciezka, FILES_PROPS_TIME_DIRECTORY_MS, "Nie udało się policzyć rozmiaru.");
  return filesPropsCounting(state, "size", "Policz rozmiar", "Liczę rozmiar…", start, (r) => h("span", { klasa: "properties-kolumna" },
    h("span", null, (r.przerwane ? "Co najmniej " : "") + bajty(r.rozmiar_b) + " (" + liczba(r.rozmiar_b, 0) + " B), na dysku " + bajty(r.na_dysku_b)),
    r.przerwane ? h("span", { klasa: "properties-uwaga" }, ikona("uwaga"), "Wynik częściowy: liczenie przerwano po " + liczba(r.czas_s, 1) + " s (" + (FILES_PROPS_STOP_REASONS[r.powod] || "limit") + ").") : null,
    r.pominiete_montowania ? h("span", { klasa: "przyciszone properties-przyciszone" }, "Pominięto " + ilosc(r.pominiete_montowania, "katalog z innego systemu plików", "katalogi z innych systemów plików", "katalogów z innych systemów plików") + ".") : null,
    r.bledy ? h("span", { klasa: "przyciszone properties-przyciszone" }, "Nie udało się odczytać " + ilosc(r.bledy, "wpisu", "wpisów", "wpisów") + ".") : null,
    filesPropsButton("Policz ponownie", start, "files-props-size")));
}

function filesPropsContent(d, state) {
  const z = d.zawartosc;
  const r = state.size && state.size.wynik;
  const rows = [];
  if (z) {
    rows.push((z.obcieto ? "Co najmniej " : "") + ilosc(z.wpisy, "wpis", "wpisy", "wpisów") + " bezpośrednio: " + ilosc(z.pliki, "plik", "pliki", "plików") + ", " + ilosc(z.katalogi, "katalog", "katalogi", "katalogów")
      + (z.inne ? ", " + ilosc(z.inne, "inny wpis", "inne wpisy", "innych wpisów") : ""));
  } else {
    rows.push("Nie udało się odczytać zawartości.");
  }
  if (r) rows.push((r.przerwane ? "W całym drzewie co najmniej: " : "W całym drzewie: ") + ilosc(r.pliki, "plik", "pliki", "plików") + ", " + ilosc(r.katalogi, "katalog", "katalogi", "katalogów") + ", " + ilosc(r.dowiazania, "dowiązanie", "dowiązania", "dowiązań"));
  return h("span", { klasa: "properties-kolumna" }, rows.map((text) => h("span", null, text)));
}

function filesPropsSum(d, state, serwer, sciezka) {
  if (d.typ !== "plik") return null;
  if (d.rozmiar_b > FILES_PROPS_LIMIT_SIZE_B) return { id: "sha", label: "SHA-256", value: "Plik jest za duży (limit " + bajty(FILES_PROPS_LIMIT_SIZE_B) + ")" };
  const start = () => filesPropsCount(state, "sum", "/api/pliki/wlasciwosci/suma", serwer, sciezka, FILES_PROPS_TIME_SUM_MS, "Nie udało się policzyć sumy.");
  const done = state.sum && state.sum.wynik;
  return {
    id: "sha", label: "SHA-256", mono: !!done, copy: done ? done.sha256 : null,
    value: filesPropsCounting(state, "sum", "Policz sumę SHA-256", "Liczę sumę…", start, (s) => h("span", { klasa: "properties-kolumna" },
      h("span", { klasa: "mono window-mono properties-suma", "data-files-props": "sum" }, s.sha256),
      s.zmienil_sie ? h("span", { klasa: "properties-uwaga" }, ikona("uwaga"), "Plik zmieniał się w trakcie liczenia, więc suma może nie odpowiadać jego obecnej treści.") : null)),
  };
}

function filesPropsHistoryDetails(w) {
  const s = w.szczegoly || {};
  const lines = [];
  if (s.z && s.do) lines.push("Z " + s.z + " do " + s.do);
  else if (s.do) lines.push("Do " + s.do);
  if (s.bylo && s.jest) lines.push("Było: " + opisMigawki(s.bylo) + " · jest: " + opisMigawki(s.jest));
  if (s.zmieniono && Number.isFinite(s.zmieniono.pliki)) lines.push("Zmieniono " + ilosc(s.zmieniono.pliki + s.zmieniono.katalogi, "wpis", "wpisy", "wpisów") + (s.bledow ? ", błędów: " + s.bledow : "") + ".");
  if (s.rekurencja) lines.push("Wraz z zawartością.");
  if (w.akcja === "pliki-usun") lines.push(s.trwale === true ? "Usunięto na stałe." : "Do kosza.");
  return lines;
}

function filesPropsHistoryState(w) {
  if (w.zdarzenie === "start") return "W toku lub przerwano";
  if (w.wynik === "ok") return "Wykonano";
  if (w.wynik === "czesciowo") return "Z błędami";
  return "Nie udało się";
}

function filesPropsHistory(state, serwer, sciezka) {
  const start = () => filesPropsLoadHistory(state, serwer, sciezka);
  const hs = state.history;
  if (!hs) return filesPropsButton("Pokaż historię", start, "files-props-history");
  if (hs.trwa) return h("span", { klasa: "loading", rola: "status", klucz: "files-props-history-trwa" }, h("span", { klasa: "loading-kolko" }), "Odczytuję historię…");
  if (hs.blad) return h("span", { klasa: "properties-kolumna" }, h("span", { klasa: "properties-blad" }, hs.blad), filesPropsButton("Spróbuj ponownie", start, "files-props-history"));
  if (!hs.wpisy.length) return h("span", { klasa: "przyciszone properties-przyciszone" }, "Brak zapisanych zmian tej ścieżki.");
  return h("ol", { klasa: "properties-historia", "aria-label": "Zmiany tej ścieżki, od najnowszej", klucz: "files-props-history-lista" }, hs.wpisy.map((w, i) => h("li", { klasa: "properties-wpis-historii", klucz: "files-props-history|" + i },
    h("div", { klasa: "properties-wpis-gora" }, h("strong", null, FILES_PROPS_HISTORY_LABELS[w.akcja] || w.akcja), h("span", { klasa: "properties-stan" }, filesPropsHistoryState(w)),
      h("span", { klasa: "przyciszone properties-przyciszone" }, filesPropsDate(w.czas) || "—")),
    filesPropsHistoryDetails(w).map((line, j) => h("p", { klasa: "przyciszone properties-przyciszone", klucz: "files-props-history|" + i + "|" + j }, line)),
    w.komunikat ? h("p", { klasa: "przyciszone properties-przyciszone" }, w.komunikat) : null)));
}

/* Fakty z samej listy (od razu, przed odczytem właściwości). */
function filesPropsListFacts(wpis, path) {
  const dir = wpis.typ === "katalog" || (wpis.typ === "dowiazanie" && wpis.cel_katalog);
  return [
    { id: "nazwa", label: "Nazwa", value: wpis.nazwa },
    { id: "sciezka", label: "Ścieżka", value: path, mono: true, copy: true },
    { id: "typ", label: "Typ", value: wpis.typ === "dowiazanie" ? "Dowiązanie symboliczne" : (dir ? "Katalog" : (wpis.typ === "plik" ? "Plik" : "Plik specjalny")) },
    wpis.typ === "dowiazanie" && wpis.cel ? { id: "cel", label: "Cel dowiązania", value: wpis.cel, mono: true } : null,
    wpis.typ === "plik" ? { id: "rozmiar", label: "Rozmiar", value: bajty(wpis.rozmiar) } : null,
    { id: "zmieniono", label: "Zmieniono", value: filesPropsDate(wpis.zmieniono) },
    { id: "wlasciciel", label: "Właściciel", value: wpis.wlasciciel + (wpis.grupa ? " · grupa " + wpis.grupa : ""), hint: wpis.prawa ? "Prawa: " + wpis.prawa : null },
  ].filter(Boolean);
}

function filesPropsFullFacts(d, state, serwer, sciezka) {
  const file = d.typ === "plik" || (d.typ === "dowiazanie" && d.cel_istnieje && !d.cel_katalog);
  return [
    d.kosz ? { id: "zrodlo", label: "Źródło", value: "Wpis z kosza, tylko do odczytu", state: { level: "info", text: "Kosz" } } : null,
    d.kopia ? { id: "zrodlo", label: "Źródło", value: "Wpis z kopii z " + etykietaKopii(d.kopia) + ", tylko do odczytu", state: { level: "info", text: "Kopia" } } : null,
    d.krytyczny && !d.kosz && !d.kopia ? { id: "krytyczny", label: "Uwaga", value: "Wpis krytyczny dla serwera: usunięcie, przeniesienie lub zmiana nazwy może uszkodzić system albo zatrzymać usługi.", state: { level: "uwaga", text: "Wpis krytyczny" } } : null,
    { id: "nazwa", label: "Nazwa", value: d.nazwa },
    { id: "sciezka", label: "Ścieżka", value: d.sciezka, mono: true, copy: true },
    { id: "typ", label: "Typ", value: filesPropsTypeText(d) },
    d.typ === "dowiazanie" ? { id: "cel", label: "Cel dowiązania", value: d.cel === null ? "nieczytelny" : d.cel, mono: true, hint: d.cel_istnieje && d.cel_sciezka !== d.cel ? d.cel_sciezka : null } : null,
    d.typ === "katalog" ? { id: "rozmiar", label: "Rozmiar", value: filesPropsDirectorySize(state, serwer, sciezka) } : null,
    d.typ === "katalog" ? { id: "zawartosc", label: "Zawartość", value: filesPropsContent(d, state) } : null,
    d.typ === "plik" ? { id: "rozmiar", label: "Rozmiar", value: bajty(d.rozmiar_b) + " (" + liczba(d.rozmiar_b, 0) + " B)" } : null,
    d.typ === "plik" ? { id: "na-dysku", label: "Zajmuje na dysku", value: bajty(d.na_dysku_b) } : null,
    { id: "zmieniono", label: "Zmieniono", value: filesPropsDate(d.zmieniono) || "—" },
    { id: "dostep", label: "Ostatni dostęp", value: filesPropsDate(d.dostep) || "—" },
    { id: "wezel-zmiana", label: "Zmiana i-węzła", value: filesPropsDate(d.zmieniono_wezel) || "—" },
    { id: "wlasciciel", label: "Właściciel", value: filesPropsOwner(d.wlasciciel, d.uid) },
    { id: "grupa", label: "Grupa", value: filesPropsOwner(d.grupa, d.gid) },
    { id: "prawa", label: "Prawa", value: d.prawa_tekst + " · " + d.prawa_oktalnie, mono: true },
    file && d.mime ? { id: "mime", label: "Typ zawartości", value: d.mime + (d.rozpoznanie ? " · " + d.rozpoznanie : "") + (d.mime_z_nazwy && d.mime_z_nazwy !== d.mime ? " (rozszerzenie sugeruje " + d.mime_z_nazwy + ")" : "") } : null,
    filesPropsSum(d, state, serwer, sciezka),
    d.typ === "plik" && d.dowiazania_twarde > 1 ? { id: "twarde", label: "Twarde dowiązania", value: "Ten plik ma " + ilosc(d.dowiazania_twarde, "nazwę", "nazwy", "nazw") } : null,
    { id: "wezel", label: "I-węzeł", value: String(d.wezel), mono: true },
    d.system_plikow ? { id: "system-plikow", label: "System plików", value: [d.system_plikow.typ, d.system_plikow.zrodlo, "zamontowany w " + d.system_plikow.punkt].join(" · ") } : null,
    !d.kosz ? { id: "historia", label: "Historia", value: filesPropsHistory(state, serwer, sciezka) } : null,
  ].filter(Boolean);
}

/* Panel Właściwości dla elementu z adresu (`?panel=`). Opcje: key, rows (wiersze listy: { id, wpis }), serwer, katalog, stamp (czas odczytu listy), actions (wiersz → [{ id, label, onclick, danger }]). */
export function filesPropertiesPanel(options) {
  return detailPanel({
    key: options.key, items: options.rows, getId: (row) => row.id,
    render: (row) => {
      const path = polaczSciezke(options.katalog, row.wpis.nazwa);
      const state = filesPropsState(options.serwer, path, options.stamp);
      const resource = state.resource;
      if (resource.state === "idle") queueMicrotask(() => resource.reload());
      const ready = resource.data && (resource.state === "ready" || resource.state === "refreshing");
      const facts = ready ? filesPropsFullFacts(resource.data, state, options.serwer, path) : filesPropsListFacts(row.wpis, path);
      if (!ready) facts.push({ id: "szczegoly", label: "Szczegóły", value: resourceView(resource, { key: "wlasciwosci-" + path, what: "właściwości", height: 80, render: () => null }) });
      return {
        title: row.wpis.nazwa, kicker: "Właściwości · " + options.serwer,
        actions: options.actions(row), facts,
        related: [],
      };
    },
  });
}
