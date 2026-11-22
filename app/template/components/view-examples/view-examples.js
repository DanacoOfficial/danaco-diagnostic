// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { h } from "../../common/dom-tree.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { createResource, bindResource, loadResource, goOffline, goOnline } from "../../common/resource-model.js";
import { changeRows } from "../../common/confirm-model.js";
import { blok } from "../block/block.js";
import { resourceView } from "../resource-state/resource-state.js";
import { confirmAction, undoableAction } from "../confirm/confirm.js";
import { section } from "../section/section.js";
import { queryTabs } from "../page-tabs/page-tabs.js";
import { factList } from "../fact-list/fact-list.js";
import { tileGroup } from "../tile-group/tile-group.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { detailLayout, detailPanel, openDetailPanel } from "../detail-panel/detail-panel.js";
import { plakietka } from "../badge/badge.js";
import { powiadom } from "../notification/notification.js";
import { ensureForm } from "../../common/form-model.js";
import { formView } from "../form/form.js";
import { applyForm, formActions } from "../form-actions/form-actions.js";

/* ---------- Widok przykładowy klocków widoków: jedna karta na klocek, w pakiecie na żądanie „examples” ----------
   Strona nie jest w menu: otwiera się z adresu #/wzorce (karty #/wzorce/<karta>) i służy do przeglądu klocków oraz do testów przeglądarkowych (selektory po `data-*`).
   Każda karta pokazuje klocek w użyciu. */

function examplesButton(label, onclick, key, extra) {
  return h("button", Object.assign({ type: "button", klasa: "button button-obrys button-maly", klucz: key, onclick }, extra || {}), label);
}

function examplesNote(text) {
  return h("p", { klasa: "view-examples-note" }, text);
}

function examplesPause(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/* ----- Karta „Stany zasobu” (resource-state) ----- */
const EXAMPLE_SERVICES = [
  { name: "danaco-diagnostic.service", state: "działa" }, { name: "danaco-caddy.service", state: "działa" }, { name: "nexus-api.service", state: "zatrzymana" },
];
const exampleResource = bindResource(createResource({ source: "manual" }), () => examplesPause(500).then(() => EXAMPLE_SERVICES), { onChange: () => odswiezWidok() });

function exampleLoad(mode) {
  const options = { onChange: () => odswiezWidok(), force: true };
  if (mode === "error") return loadResource(exampleResource, () => examplesPause(400).then(() => { throw new Error("usługa nie odpowiada"); }), options);
  if (mode === "empty") return loadResource(exampleResource, () => examplesPause(400).then(() => []), options);
  return exampleResource.reload();
}

function exampleServiceList(data) {
  return h("ul", { klasa: "view-examples-list", klucz: "zasob|lista" }, data.map((item) => h("li", { klucz: "zasob|" + item.name }, h("strong", null, item.name), " — ", item.state)));
}

function exampleStaticResource(state) {
  const resource = createResource();
  resource.state = state;
  if (state === "refreshing" || state === "ready" || state === "offline") { resource.data = EXAMPLE_SERVICES.slice(0, 2); resource.fetchedAt = Date.now() - 4000; }
  if (state === "empty") resource.data = [];
  if (state === "error") { resource.data = EXAMPLE_SERVICES.slice(0, 2); resource.fetchedAt = Date.now() - 3 * 60 * 1000; resource.error = { message: "usługa nie odpowiada", code: null }; }
  return resource;
}

function exampleCardResource() {
  const options = {
    key: "demo", what: "listę usług", emptyWhat: "usług", height: 120, render: exampleServiceList,
    nextStep: { label: "Dodaj usługę", onclick: () => exampleLoad("ready") },
  };
  const states = [["loading", "Wczytywanie"], ["refreshing", "Odświeżanie"], ["ready", "Dane gotowe"], ["empty", "Brak danych"], ["error", "Błąd pobrania"], ["offline", "Brak połączenia"]];
  return [
    blok({ klucz: "zasob-zywy", tytul: "Zasób w użyciu", klasaTytulu: "k-tytul-karty", podtytul: "Jeden obiekt Resource i jeden render stanów; przyciski zmieniają jego stan tak, jak zrobi to pobranie danych." },
      h("div", { klasa: "view-examples-bar", klucz: "zasob|pasek" },
        examplesButton("Wczytaj", () => exampleLoad("ready"), "zasob|wczytaj", { "data-akcja": "demo-load" }),
        examplesButton("Wczytaj z błędem", () => exampleLoad("error"), "zasob|blad", { "data-akcja": "demo-error" }),
        examplesButton("Wczytaj pustą listę", () => exampleLoad("empty"), "zasob|pusta", { "data-akcja": "demo-empty" }),
        examplesButton("Brak połączenia", () => { goOffline(exampleResource); odswiezWidok(); }, "zasob|offline", { "data-akcja": "demo-offline" }),
        examplesButton("Połączenie wróciło", () => { goOnline(exampleResource); odswiezWidok(); }, "zasob|online", { "data-akcja": "demo-online" })),
      h("div", { klasa: "view-examples-frame", klucz: "zasob|ramka", "data-demo": "resource" }, resourceView(exampleResource, options))),
    blok({ klucz: "zasob-stany", tytul: "Wszystkie stany", klasaTytulu: "k-tytul-karty", podtytul: "Brak połączenia pokazuje tylko baner globalny, a odświeżanie zostawia stare dane na ekranie." },
      h("div", { klasa: "view-examples-grid", klucz: "zasob|siatka" }, states.map(([state, caption]) => h("section", { klasa: "view-examples-card", klucz: "zasob|stan|" + state, "data-example-state": state, "aria-label": caption },
        h("p", { klasa: "k-etykieta" }, caption), resourceView(exampleStaticResource(state), Object.assign({}, options, { key: "stan-" + state, onRetry: () => {} })))))),
  ];
}

/* ----- Karta „Potwierdzenie” (confirm) ----- */
const exampleLog = [];
let exampleDeployFailures = 1;

function exampleLogLine(line) {
  exampleLog.unshift(line);
  exampleLog.length = Math.min(exampleLog.length, 5);
  odswiezWidok();
}

function exampleDelete() {
  confirmAction({
    verb: "Usuń", title: "Usunąć serwer?", target: "danaco-test", danger: true,
    risk: { level: "wysokie", reason: "Serwer przestanie być pokazywany na Pulpicie i w alarmach." },
    reversible: { value: "partly", note: "Wpis można dodać ponownie, ale historia odczytów serwera przepada." },
  }).then((ok) => exampleLogLine("Usunięcie: " + (ok ? "potwierdzone" : "anulowane")));
}

function exampleApply() {
  const fields = [{ id: "subject", label: "Temat" }, { id: "editable", label: "Możliwość edytowania" }];
  confirmAction({
    verb: "Zastosuj", title: "Zastosować zmiany?", target: "Skanowanie do e-mail",
    risk: { level: "niskie", reason: "Zmiana dotyczy tylko ustawień tej strony." }, reversible: { value: "yes", note: "„Przywróć wartości” cofa zmianę." },
    preview: changeRows(fields, { subject: "Skan z drukarki HP", editable: true }, { subject: "Nowy temat", editable: false }),
  }).then((ok) => exampleLogLine("Zmiany: " + (ok ? "zastosowane" : "anulowane")));
}

function exampleDeploy() {
  confirmAction({
    verb: "Wdróż", title: "Wdrożyć konfigurację?", target: "danaco-nexus", risk: { level: "srednie", reason: "Usługi wczytają nowe ustawienia." }, reversible: { value: "yes" },
    onConfirm: () => examplesPause(400).then(() => { if (exampleDeployFailures > 0) { exampleDeployFailures -= 1; throw new Error("serwer nie odpowiada"); } }),
  }).then((ok) => { exampleDeployFailures = 1; exampleLogLine("Wdrożenie: " + (ok ? "wykonane" : "anulowane")); });
}

// Okno z polem hasła Danaco Official: przykładowa usługa przyjmuje tylko hasło „poprawne-haslo”; wynik w dzienniku nie zawiera wpisanej wartości.
function examplePassword() {
  confirmAction({
    verb: "Wykonaj", title: "Zmienić konto modelu?", target: "konto-2", password: true,
    risk: { level: "srednie", reason: "Czynność dotyczy chronionego obszaru serwera." }, reversible: { value: "yes" },
    onConfirm: ({ password }) => examplesPause(300).then(() => { if (password !== "poprawne-haslo") throw new Error("hasło jest nieprawidłowe"); }),
  }).then((ok) => exampleLogLine("Z hasłem: " + (ok ? "przyjęte" : "anulowane")));
}

function exampleMute() {
  undoableAction({ message: "Alarm wyciszony na godzinę", run: () => examplesPause(100).then(() => "alarm-1"), undo: () => examplesPause(100), undoneMessage: "Wyciszenie cofnięte" })
    .then(() => exampleLogLine("Wyciszenie: wykonane bez okna"));
}

function exampleCardConfirm() {
  return [
    blok({ klucz: "potw-uzycie", tytul: "Okno potwierdzenia", klasaTytulu: "k-tytul-karty", podtytul: "Czasownik na przycisku i „Anuluj”, ryzyko, „Czy da się cofnąć” i podgląd „było → będzie”. Akcja z wysokim ryzykiem ma czerwony przycisk i fokus na „Anuluj”." },
      h("div", { klasa: "view-examples-bar", klucz: "potw|pasek" },
        examplesButton("Usuń serwer…", exampleDelete, "potw|usun", { "data-akcja": "demo-delete" }),
        examplesButton("Zastosuj zmiany…", exampleApply, "potw|zastosuj", { "data-akcja": "demo-apply" }),
        examplesButton("Wdróż (z błędem)…", exampleDeploy, "potw|wdroz", { "data-akcja": "demo-deploy" }),
        examplesButton("Z hasłem…", examplePassword, "potw|haslo", { "data-akcja": "demo-password" }))),
    blok({ klucz: "potw-cofnij", tytul: "Akcja odwracalna", klasaTytulu: "k-tytul-karty", podtytul: "Bez okna: akcja wykonuje się od razu, a toast ma „Cofnij”." },
      h("div", { klasa: "view-examples-bar", klucz: "potw|pasek2" }, examplesButton("Wycisz alarm", exampleMute, "potw|wycisz", { "data-akcja": "demo-mute" }))),
    blok({ klucz: "potw-wynik", tytul: "Wyniki", klasaTytulu: "k-tytul-karty" },
      h("ul", { klasa: "view-examples-list", klucz: "potw|log", "data-demo": "confirm-log" }, exampleLog.length ? exampleLog.map((line, i) => h("li", { klucz: "potw|log|" + i }, line)) : h("li", { klucz: "potw|log|pusty" }, "Nic jeszcze nie wykonano."))),
  ];
}

/* ----- Karta „Formularz” (form + form-actions) ----- */
const EXAMPLE_FORM_VALUES = { enabled: true, from: "domyslny", subject: "Skan z drukarki HP", editable: true, host: "smtp.danaco-group.pl", port: 587, reply: "" };
const EXAMPLE_FORM_SECTIONS = [
  { id: "general", title: "Ogólne", fields: [{ id: "enabled", type: "switch", label: "Włącz skanowanie do e-mail" }] },
  { id: "sender", title: "Nadawca", fields: [
    { id: "from", type: "select", label: "Od", options: [{ value: "domyslny", label: "Domyślny adres w polu Od" }, { value: "skaner", label: "skaner@danaco-group.pl" }, { value: "biuro", label: "biuro@danaco-group.pl" }] },
    { id: "subject", type: "text", label: "Temat", required: true, maxLength: 60, hint: "Wiadomość ze skanem dostanie ten temat." },
    { id: "editable", type: "switch", label: "Użytkownik może zmienić temat" },
  ] },
  { id: "advanced", title: "Zaawansowane", advanced: true, fields: [
    { id: "host", type: "text", label: "Serwer poczty", required: true, mono: true },
    { id: "port", type: "number", label: "Port", required: true, min: 1, max: 65535 },
    { id: "reply", type: "email", label: "Adres odpowiedzi", hint: "Zostaw puste, aby odpowiedzi trafiały do nadawcy." },
  ] },
];
const EXAMPLE_FORM_OPTIONS = {
  target: "Skanowanie do e-mail", successMessage: "Ustawienia skanowania zapisane.",
  onApply: (changed) => examplesPause(400).then(() => Object.assign(EXAMPLE_FORM_VALUES, changed)),
};

function exampleCardForm() {
  const form = ensureForm("example-scan", EXAMPLE_FORM_SECTIONS, EXAMPLE_FORM_VALUES);
  return [
    blok({ klucz: "form-uzycie", tytul: "Skanowanie do e-mail", klasaTytulu: "k-tytul-karty", podtytul: "Walidacja przy opuszczeniu pola, licznik zmian, przyklejony pasek akcji, Ctrl+Enter = „Zastosuj” i ochrona przed utratą zmian (przejście do innej karty pyta o zgodę)." },
      formView(form, { label: "Skanowanie do e-mail", onApply: () => applyForm(form, EXAMPLE_FORM_OPTIONS) }),
      formActions(form, EXAMPLE_FORM_OPTIONS)),
  ];
}

/* ----- Karta „Sekcja” (section) ----- */
const exampleSectionResource = bindResource(createResource({ source: "manual" }), () => examplesPause(600).then(() => EXAMPLE_SERVICES), { onChange: () => odswiezWidok() });

function exampleSectionList(data) {
  return h("ul", { klasa: "view-examples-list", klucz: "sekcja|lista" }, data.map((item) => h("li", { klucz: "sekcja|" + item.name }, item.name + " — " + item.state)));
}

/* Zasób o ustalonym czasie odczytu (do przykładów reguły „własny wskaźnik tylko przy różnicy > 60 s albo błędzie”). */
function exampleResourceAt(state, at) {
  const resource = createResource();
  resource.state = state;
  resource.data = EXAMPLE_SERVICES.slice(0, 2);
  resource.fetchedAt = at;
  resource.reload = () => examplesPause(200);
  if (state === "error") resource.error = { message: "usługa nie odpowiada", code: null };
  return resource;
}

function exampleReferenceSections() {
  const now = Date.now();
  const reference = exampleResourceAt("ready", now - 4000);
  const options = { reference, render: exampleSectionList, resourceOptions: { what: "listę usług", emptyWhat: "usług", height: 120 } };
  return [
    section(Object.assign({ key: "przyklad-ref-zgodna", title: "Odczyt zgodny ze stroną", subtitle: "Czas odczytu różni się od czasu strony o mniej niż minutę, więc sekcja nie powtarza wskaźnika z nagłówka.", resource: exampleResourceAt("ready", now - 20000) }, options)),
    section(Object.assign({ key: "przyklad-ref-stara", title: "Odczyt starszy niż strona", subtitle: "Czas odczytu różni się od czasu strony o ponad minutę, więc sekcja pokazuje własny wskaźnik i ⟳.", resource: exampleResourceAt("ready", now - 5 * 60000) }, options)),
    section(Object.assign({ key: "przyklad-ref-blad", title: "Odczyt z błędem", subtitle: "Przy błędzie odczytu sekcja zawsze pokazuje własny wskaźnik.", resource: exampleResourceAt("error", now - 6000) }, options)),
  ];
}

function exampleCardSection() {
  if (exampleSectionResource.state === "idle") exampleSectionResource.reload();
  return [
    section({ key: "przyklad-prosta", title: "Sekcja z akcją", subtitle: "Tytuł, podtytuł i akcje po prawej; zastępuje blok i ręczne nagłówki.",
      actions: examplesButton("Dodaj", () => powiadom("Dodano przykładową pozycję.", "ok"), "sekcja|dodaj", { "data-akcja": "demo-add" }) },
    examplesNote("Treść sekcji to zwykłe węzły: akapity, tabele, fakty.")),
    section({ key: "przyklad-zwijana", title: "Sekcja zwijana", subtitle: "Tytuł jest przyciskiem; stan zwinięcia przetrwa odświeżenie widoku.", collapsible: true, collapsed: true },
    examplesNote("Zawartość widoczna po rozwinięciu.")),
    section({ key: "przyklad-zasob", title: "Sekcja z własnym zasobem", subtitle: "Własny stan, własna świeżość i własne odświeżenie (⟳) bez dotykania reszty strony.",
      resource: exampleSectionResource, render: exampleSectionList, resourceOptions: { what: "listę usług", emptyWhat: "usług", height: 120 } }),
    section({ key: "przyklad-podrzedna", title: "Sekcja podrzędna", level: "h3", subtitle: "Poziom nagłówka h3 dla sekcji zagnieżdżonej." }, examplesNote("Nagłówek h3.")),
  ].concat(exampleReferenceSections());
}

/* ----- Karta „Fakty” (fact-list) ----- */
const EXAMPLE_FACTS = [
  { id: "unit", label: "Usługa", value: "danaco-diagnostic.service", mono: true, copy: true, hint: "Nazwa jednostki systemowej." },
  { id: "state", label: "Stan", value: "Działa od 3 paź, 12:00", state: { level: "ok", text: "Działa" } },
  { id: "memory", label: "Pamięć", value: "812 MiB", hint: "Limit usługi to 1 GiB.", state: { level: "uwaga", text: "Blisko limitu" } },
  { id: "errors", label: "Błędy", value: "3 w ostatniej godzinie", state: { level: "krytyczne", text: "Wymaga reakcji" } },
  { id: "pid", label: "Proces główny", value: 4711, copy: true },
  { id: "journal", label: "Dziennik", value: "Ostatnie 100 wpisów", href: "#/serwer/danaco-nexus/dzienniki", linkLabel: "Otwórz dziennik" },
  { id: "note", label: "Opis", value: null },
];

function exampleCardFacts() {
  return [section({ key: "fakty-uzycie", title: "Lista faktów", subtitle: "Etykieta, wartość, podpowiedź, stan (kolor, słowo i kształt), kopiowanie i link do szczegółu." }, factList({ key: "przyklad", label: "Fakty o usłudze", items: EXAMPLE_FACTS }))];
}

/* ----- Karta „Kafelki grup” (tile-group) ----- */
const EXAMPLE_TILE_GROUPS = [{ id: "stan", label: "Stan" }, { id: "uslugi", label: "Usługi" }, { id: "bezpieczenstwo", label: "Bezpieczeństwo" }];
const EXAMPLE_TILE_REPAIR = { label: "Uruchom ponownie" };
const EXAMPLE_TILES = [
  { id: "procesor", title: "Procesor", state: "ok", fact: "Zajęte 12%", group: "stan" }, { id: "pamiec", title: "Pamięć", state: "uwaga", fact: "Dostępne 8%", group: "stan" },
  { id: "dyski", title: "Dyski", state: "ok", fact: "Najpełniejszy 61%", group: "stan" }, { id: "siec", title: "Sieć", state: "neutralna", fact: "Brak oceny", group: "stan" },
  { id: "uslugi", title: "Usługi", state: "krytyczne", fact: "2 usługi z błędem", group: "uslugi", repair: EXAMPLE_TILE_REPAIR, changedAt: 3000 },
  { id: "zadania", title: "Zadania", state: "uwaga", fact: "1 zadanie spóźnione", group: "uslugi", repair: EXAMPLE_TILE_REPAIR, changedAt: 2000 },
  { id: "kontenery", title: "Kontenery", state: "ok", fact: "Wszystkie działają", group: "uslugi", changedAt: 1000 }, { id: "procesy", title: "Procesy", state: "info", fact: "3 nowe procesy", group: "uslugi" },
  { id: "automatyzacje", title: "Automatyzacje", state: "ok", fact: "Ostatnio dziś 11:57", group: "uslugi" },
  { id: "zapora", title: "Zapora", state: "ok", fact: "Aktywna, 24 reguły", group: "bezpieczenstwo" }, { id: "konta", title: "Konta", state: "ok", fact: "14 kont, 0 bez hasła", group: "bezpieczenstwo" },
  { id: "dostep", title: "Dostęp", state: "ok", fact: "Zgodny ze wzorcem", group: "bezpieczenstwo" },
].map((tile) => Object.assign({ href: "#/wzorce/kafelki" }, tile));
const exampleTileLog = [];

function exampleCardTiles() {
  return [section({ key: "kafelki-uzycie", title: "Co sprawdzić na serwerze", subtitle: "Grupy z licznikiem stanów, problemy na wierzchu, „w normie” za przyciskiem; stan w adresie (?q, ?f, ?sort, ?view, ?more)." },
    tileGroup({
      key: "przyklad", label: "Kafelki przykładowe", groups: EXAMPLE_TILE_GROUPS, tiles: EXAMPLE_TILES,
      repair: { verb: "Napraw", title: (n) => "Naprawić zaznaczone (" + n + ")?", onRepair: (chosen) => examplesPause(300).then(() => { exampleTileLog.unshift("Naprawiono: " + chosen.map((tile) => tile.title).join(", ")); }) },
    }),
    h("p", { klasa: "view-examples-note", klucz: "kafelki|wynik", "data-demo": "tile-log" }, exampleTileLog[0] || "Naprawy nie uruchomiono."))];
}

/* ----- Karta „Karty” (tabs = page-tabs) ----- */
const EXAMPLE_TABS = ["Przegląd", "Dziennik", "Ustawienia", "Alarmy", "Zadania", "Kopie", "Pliki", "Kosz", "Konta", "Zapora", "Sieć", "Dyski"]
  .map((label, i) => ({ id: i === 0 ? "przeglad" : label.toLowerCase().replace(/ń/g, "n").replace(/[^a-z]/g, ""), label, count: label === "Dziennik" ? 12 : (label === "Alarmy" ? 3 : null) }));

function exampleCardTabs(t) {
  const tabs = queryTabs({ base: "#/wzorce/karty", tabs: EXAMPLE_TABS, defaultId: "przeglad", params: t.parametry, label: "Karty przykładowe", key: "karty-przyklad" });
  const current = EXAMPLE_TABS.find((tab) => tab.id === tabs.active);
  return [section({ key: "karty-uzycie", title: "Karty w adresie", subtitle: "Podkreślenie bieżącej karty, karta w adresie po „?” (?karta=), przewijanie poziome na wąskim ekranie; skróty [ i ] działają na kartach szkieletu strony." },
    tabs.node, h("p", { klasa: "view-examples-note", klucz: "karty|tresc", "data-demo": "tabs-content", "data-karta-biezaca": tabs.active }, "Zawartość karty „" + current.label + "”."))];
}

/* ----- Karta „Tabela” (data-table) ----- */
const EXAMPLE_SERVICE_ROWS = [
  { id: "danaco-diagnostic", name: "danaco-diagnostic.service", state: "ok", stateText: "Działa", memory: 812, since: "3 paź, 12:00", user: "danaco-diagnostic" },
  { id: "danaco-caddy", name: "danaco-caddy.service", state: "ok", stateText: "Działa", memory: 148, since: "3 paź, 12:00", user: "caddy" },
  { id: "nexus-api", name: "nexus-api.service", state: "krytyczne", stateText: "Błąd", memory: null, since: "21 paź, 07:59", user: "nexus" },
  { id: "danaco-mail", name: "danaco-mail.service", state: "uwaga", stateText: "Zatrzymana", memory: 0, since: "20 paź, 22:10", user: "mail" },
  { id: "danaco-lex", name: "danaco-lex.service", state: "ok", stateText: "Działa", memory: 2210, since: "1 paź, 09:30", user: "lex" },
  { id: "danaco-pilot", name: "danaco-pilot.service", state: "ok", stateText: "Działa", memory: 96, since: "2 paź, 14:05", user: "pilot" },
];
let exampleDetailFailures = 1;
const exampleTableLog = [];

function exampleDetailLoad(row) {
  return examplesPause(400).then(() => {
    if (row.id === "nexus-api" && exampleDetailFailures > 0) { exampleDetailFailures -= 1; throw new Error("usługa nie odpowiada"); }
    return { command: "/usr/bin/" + row.id.replace("danaco-", "") + " --config /danaco-nexus/danaco-services/danaco-diagnostic/config/" + row.id + ".conf", pid: 4000 + row.name.length, file: "/etc/systemd/system/" + row.name };
  });
}

function exampleCardTable() {
  const table = dataTable({
    key: "uslugi-przyklad", label: "Usługi", defaultSort: "name", rows: EXAMPLE_SERVICE_ROWS, select: true, rowLabel: (row) => row.name, emptyText: "Brak usług.",
    columns: [
      { id: "name", label: "Usługa", priority: 1, sortable: true, main: true, value: (row) => row.name },
      { id: "state", label: "Stan", priority: 1, sortable: true, value: (row) => row.stateText, render: (row) => plakietka(row.state, row.stateText) },
      { id: "memory", label: "Pamięć", priority: 2, sortable: true, numeric: true, value: (row) => row.memory, render: (row) => (row.memory === null ? "—" : row.memory + " MiB") },
      { id: "since", label: "Od", priority: 3, value: (row) => row.since },
      { id: "user", label: "Użytkownik", priority: 4, sortable: true, value: (row) => row.user },
    ],
    actions: (row) => ({ main: { label: "Dziennik", icon: "strzalka", href: "#/serwer/danaco-nexus/dzienniki?jednostka=" + encodeURIComponent(row.name) },
      more: [{ id: "restart", label: "Uruchom ponownie", onclick: () => exampleLogLineTable("Restart: " + row.name) }, { id: "stop", label: "Zatrzymaj", danger: true, onclick: () => exampleLogLineTable("Zatrzymanie: " + row.name) }] }),
    bulk: (chosen) => examplesButton("Uruchom ponownie zaznaczone", () => exampleLogLineTable("Restart zaznaczonych: " + chosen.map((row) => row.name).join(", ")), "tabela|restart-zaznaczonych", { "data-akcja": "demo-bulk" }),
    expand: {
      what: "szczegóły usługi", height: 120, load: exampleDetailLoad,
      render: (row, data) => factList({ key: "szczegoly-" + row.id, label: "Szczegóły " + row.name, items: [{ id: "cmd", label: "Polecenie", value: data.command, mono: true, copy: true }, { id: "pid", label: "Proces główny", value: data.pid }, { id: "file", label: "Plik jednostki", value: data.file, mono: true }] }),
    },
  });
  return [section({ key: "tabela-uzycie", title: "Usługi", subtitle: "Sortowanie po nagłówku (?sort=), zaznaczanie z paskiem zbiorczym, kolumna „Działania” i wiersz rozwijany (?row=; Enter albo →)." }, table,
    h("p", { klasa: "view-examples-note", klucz: "tabela|wynik", "data-demo": "table-log" }, exampleTableLog[0] || "Żadnej akcji nie wykonano.")),
  section({ key: "tabela-instancje", title: "Instancje usług", subtitle: "Grupowanie funkcją klucza (?grp=), wartość techniczna z obcięciem i pełną wartością w podpowiedzi, kolumna z samymi „—” ukryta, długa nazwa przy przełączniku rozwijania." }, exampleInstancesTable())];
}

/* Tabela instancji: groupBy (danaco-praca-N.service → danaco-praca-*), kolumna techniczna, pusta kolumna „Weryfikacja” i długa nazwa w pierwszej kolumnie z przełącznikiem. */
const EXAMPLE_INSTANCE_ROWS = [
  { id: "danaco-praca-1.service", name: "danaco-praca-1.service", state: "ok", stateText: "Działa", build: "2026-10-14-990814b4c5d6e7f8" },
  { id: "danaco-praca-2.service", name: "danaco-praca-2.service", state: "uwaga", stateText: "Zatrzymana", build: "2026-10-14-990814b4c5d6e7f8" },
  { id: "danaco-praca-3.service", name: "danaco-praca-3.service", state: "krytyczne", stateText: "Błąd", build: "2026-10-12-1234abcd0f9e8d7c" },
  { id: "danaco-aio.service", name: "danaco-aio.service", state: "ok", stateText: "Działa", build: "fac5fe72" },
  { id: "wstrzymana-usluga.service", name: "wstrzymana-usluga.service", state: "uwaga", stateText: "Zatrzymana", build: "2026-10-02-5e6f7a8b" },
  { id: "zablokowana-usluga.service", name: "zablokowana-usluga.service", state: "ok", stateText: "Działa", build: "2026-10-20-9c8d7e6f" },
  { id: "stara-usluga.service", name: "stara-usluga.service", state: "neutral", stateText: "Wyłączona", build: "2026-09-01-0a1b2c3d" },
  { id: "mail.danaco-nexus.pl-port-993", name: "mail.danaco-nexus.pl, port 993 (odbieranie IMAP przez TLS, sprawdzane z zewnątrz)", state: "ok", stateText: "Działa", build: "2026-10-14-bc4eaacf" },
];

function exampleInstancesTable() {
  return dataTable({
    key: "instancje-przyklad", label: "Instancje usług", rows: EXAMPLE_INSTANCE_ROWS, select: true, rowLabel: (row) => row.name, emptyText: "Brak instancji.",
    columns: [
      { id: "instance", label: "Usługa", priority: 1, main: true, value: (row) => row.name },
      { id: "state", label: "Stan", priority: 1, value: (row) => row.stateText, render: (row) => plakietka(row.state, row.stateText) },
      { id: "build", label: "Kompilacja", priority: 2, technical: true, value: (row) => row.build },
      { id: "check", label: "Weryfikacja", priority: 3, value: () => "—" },
    ],
    groupBy: { key: (row) => (/^danaco-praca-\d+\.service$/.test(row.id) ? "danaco-praca-*" : null), state: (row) => row.state,
      actions: (key, rows) => ({ main: { label: "Uruchom grupę ponownie", onclick: (chosen) => exampleLogLineTable("Restart grupy " + key + ": " + chosen.length) } }) },
    // Kliknięcie wiersza wykonuje tylko akcję z `rowClick: true`; „Usuń” (niszcząca) nie wykonuje się kliknięciem wiersza nawet z `rowClick`, a w menu jest ostatnia.
    actions: (row) => (row.id === "stara-usluga.service"
      ? { main: { label: "Usuń", icon: "zamknij", danger: true, rowClick: true, onclick: () => exampleLogLineTable("Usunięto: " + row.name) }, more: [{ id: "szczegoly-instancji", label: "Szczegóły", onclick: () => exampleLogLineTable("Szczegóły: " + row.name) }] }
      : row.id === "zablokowana-usluga.service"
        ? { main: { label: "Szczegóły", icon: "szewron", rowClick: true, disabled: true, reason: "Usługa jest w trakcie wdrożenia.", onclick: () => exampleLogLineTable("Szczegóły zablokowanej: " + row.name) } }
      : row.id === "wstrzymana-usluga.service"
        ? { main: { label: "Uruchom ponownie", icon: "odswiez", rowClick: true, navigation: true, onclick: () => exampleLogLineTable("Uruchomiono: " + row.name) } }
        : { main: { label: "Dziennik", icon: "strzalka", rowClick: row.id !== "mail.danaco-nexus.pl-port-993", navigation: true, onclick: () => exampleLogLineTable("Dziennik: " + row.name) } }),
    bulk: (chosen) => examplesButton("Uruchom ponownie zaznaczone", () => exampleLogLineTable("Restart zaznaczonych: " + chosen.map((row) => row.name).join(", ")), "instancje|restart-zaznaczonych", { "data-akcja": "demo-bulk-instancje" }),
    expand: { what: "szczegóły usługi", height: 120, load: exampleDetailLoad, render: (row, data) => factList({ key: "instancja-" + row.id, label: "Szczegóły " + row.name, items: [{ id: "cmd", label: "Polecenie", value: data.command, mono: true }] }) },
  });
}

function exampleLogLineTable(line) {
  exampleTableLog.unshift(line);
  odswiezWidok();
}

/* ----- Karta „Lista z filtrem” (filter-list + data-table + confirm) ----- */
const EXAMPLE_LIST_GROUPS = [["system", "System"], ["poczta", "Poczta"], ["witryny", "Witryny"]];
const EXAMPLE_LIST_ITEMS = Array.from({ length: 25 }, (_, i) => {
  const group = EXAMPLE_LIST_GROUPS[i % 3];
  return { id: "usluga-" + String(i + 1).padStart(2, "0"), name: group[0] + "-" + String(i + 1).padStart(2, "0") + ".service", group: group[0], groupLabel: group[1], state: i % 7 === 0 ? "krytyczne" : (i % 4 === 0 ? "uwaga" : "ok") };
});
const EXAMPLE_LIST_STATES = [["ok", "W normie"], ["uwaga", "Wymaga uwagi"], ["krytyczne", "Wymaga reakcji"]];
const exampleListLog = [];

function exampleCardList() {
  return [section({ key: "lista-uzycie", title: "Usługi", subtitle: "Szukanie, filtry stanu i grupy w adresie (?q, ?f), licznik „N z M”, „Pokaż kolejne” i zaznaczanie zbiorcze z jednym oknem potwierdzenia." },
    filterList({
      key: "usluga-lista", items: EXAMPLE_LIST_ITEMS, step: 10, label: "Filtry usług", text: (item) => item.name + " " + item.groupLabel,
      dimensions: [
        { id: "stan", label: "Stan", value: (item) => item.state, options: EXAMPLE_LIST_STATES.map(([value, label]) => ({ value, label })) },
        { id: "grupa", label: "Grupa", value: (item) => item.group, options: EXAMPLE_LIST_GROUPS.map(([value, label]) => ({ value, label })) },
      ],
      render: (visible) => dataTable({
        key: "lista-przyklad", label: "Usługi", rows: visible, select: true, rowLabel: (row) => row.name,
        columns: [{ id: "name", label: "Usługa", priority: 1, main: true, value: (row) => row.name }, { id: "state", label: "Stan", priority: 1, value: (row) => row.state, render: (row) => plakietka(row.state, EXAMPLE_LIST_STATES.find((s) => s[0] === row.state)[1]) },
          { id: "group", label: "Grupa", priority: 2, value: (row) => row.groupLabel }],
        bulk: (chosen) => examplesButton("Uruchom ponownie…", () => {
          confirmAction({ verb: "Uruchom ponownie", title: "Uruchomić ponownie (" + chosen.length + ")?", target: chosen.map((row) => row.name).join(", "), risk: { level: "srednie", reason: "Usługi będą chwilę niedostępne." }, reversible: { value: "yes" },
            onConfirm: () => examplesPause(300) }).then((ok) => { if (ok) { exampleListLog.unshift("Uruchomiono ponownie: " + chosen.length); odswiezWidok(); } });
        }, "lista|restart", { "data-akcja": "demo-list-restart" }),
      }),
    }),
    h("p", { klasa: "view-examples-note", klucz: "lista|wynik", "data-demo": "list-log" }, exampleListLog[0] || "Żadnej akcji nie wykonano."))];
}

/* ----- Karta „Panel szczegółów” (detail-panel + data-table + confirm) ----- */
function examplePanelAction(verb, row, danger) {
  confirmAction({ verb, title: verb + ": " + row.name + "?", target: row.name, danger, risk: { level: danger ? "wysokie" : "niskie", reason: "Usługa " + row.name + "." }, reversible: { value: danger ? "yes" : "yes" } })
    .then((ok) => { if (ok) powiadom(verb + ": " + row.name, "ok"); });
}

function exampleCardPanel() {
  const main = dataTable({
    key: "panel-przyklad", label: "Usługi", rows: EXAMPLE_SERVICE_ROWS, rowLabel: (row) => row.name,
    columns: [{ id: "name", label: "Usługa", priority: 1, main: true, value: (row) => row.name }, { id: "state", label: "Stan", priority: 1, value: (row) => row.stateText, render: (row) => plakietka(row.state, row.stateText) }],
    actions: (row) => ({ main: { label: "Szczegóły", icon: "szewron", attrs: { "data-panel-opener": row.id }, onclick: () => openDetailPanel(row.id) } }),
  });
  const panel = detailPanel({
    key: "przyklad", items: EXAMPLE_SERVICE_ROWS, getId: (row) => row.id,
    render: (row) => ({
      title: row.name, kicker: "Usługa", pageHref: "#/serwer/danaco-nexus/uslugi/" + encodeURIComponent(row.name),
      actions: [{ id: "panel-restart", label: "Uruchom ponownie…", onclick: () => examplePanelAction("Uruchom ponownie", row, false) }, { id: "panel-stop", label: "Zatrzymaj…", danger: true, onclick: () => examplePanelAction("Zatrzymaj", row, true) }],
      facts: [{ id: "state", label: "Stan", value: row.since, state: { level: row.state, text: row.stateText } }, { id: "memory", label: "Pamięć", value: row.memory === null ? null : row.memory + " MiB" }, { id: "user", label: "Użytkownik", value: row.user, mono: true, copy: true }],
      related: [{ label: "Dziennik usługi", href: "#/serwer/danaco-nexus/dzienniki?jednostka=" + encodeURIComponent(row.name) }, { label: "Procesy usługi", href: "#/serwer/danaco-nexus/procesy" }],
    }),
  });
  return [section({ key: "panel-uzycie", title: "Usługi", subtitle: "„Szczegóły” otwiera panel obok listy (?panel=); Esc zamyka go, a fokus wraca na przycisk. Od 1200 px panel ma 480 px, poniżej 820 px zajmuje cały ekran." }, detailLayout(main, panel))];
}

const EXAMPLE_CARDS = { zasob: exampleCardResource, potwierdzenie: exampleCardConfirm, formularz: exampleCardForm, sekcja: exampleCardSection, fakty: exampleCardFacts, kafelki: exampleCardTiles, karty: exampleCardTabs, tabela: exampleCardTable, lista: exampleCardList, panel: exampleCardPanel };

export function viewExamplesView(t) {
  const card = t.karta && EXAMPLE_CARDS[t.karta] ? t.karta : "zasob";
  return {
    tytul: "Klocki widoków", kicker: "Wspólne klocki", h1: "Klocki widoków",
    lead: "Przykłady użycia wspólnych klocków widoków: jedna karta na klocek.",
    tresc: [h("div", { klasa: "view-examples", klucz: "wzorce|" + card, "data-example-card": card }, EXAMPLE_CARDS[card](t))],
  };
}
