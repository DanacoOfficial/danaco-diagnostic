import { h } from "../../wspolne/drzewo-dom.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { createResource, bindResource, loadResource, goOffline, goOnline } from "../../wspolne/resource-model.js";
import { changeRows } from "../../wspolne/confirm-model.js";
import { blok } from "../blok/blok.js";
import { resourceView } from "../resource-state/resource-state.js";
import { confirmAction, undoableAction } from "../confirm/confirm.js";
import { section } from "../section/section.js";
import { factList } from "../fact-list/fact-list.js";
import { tileGroup } from "../tile-group/tile-group.js";
import { powiadom } from "../powiadomienie/powiadomienie.js";
import { ensureForm } from "../../wspolne/form-model.js";
import { formView } from "../form/form.js";
import { applyForm, formActions } from "../form-actions/form-actions.js";

/* ---------- Widok przykładowy klocków widoków (etap B): jedna karta na klocek, w pakiecie na żądanie „examples” ----------
   Strona nie jest w menu: otwiera się z adresu #/wzorce (karty #/wzorce/<karta>) i służy do przeglądu klocków oraz do testów przeglądarkowych (selektory po `data-*`).
   Każda karta pokazuje klocek w użyciu, tak jak będą go stosować widoki w etapie C. */

function examplesButton(label, onclick, key, extra) {
  return h("button", Object.assign({ type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", klucz: key, onclick }, extra || {}), label);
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
        examplesButton("Wdróż (z błędem)…", exampleDeploy, "potw|wdroz", { "data-akcja": "demo-deploy" }))),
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
  ];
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

const EXAMPLE_CARDS = { zasob: exampleCardResource, potwierdzenie: exampleCardConfirm, formularz: exampleCardForm, sekcja: exampleCardSection, fakty: exampleCardFacts, kafelki: exampleCardTiles };

export function viewExamplesView(t) {
  const card = t.karta && EXAMPLE_CARDS[t.karta] ? t.karta : "zasob";
  return {
    tytul: "Klocki widoków", kicker: "Wspólne klocki", h1: "Klocki widoków",
    lead: "Przykłady użycia wspólnych klocków widoków: jedna karta na klocek.",
    tresc: [h("div", { klasa: "view-examples", klucz: "wzorce|" + card, "data-example-card": card }, EXAMPLE_CARDS[card]())],
  };
}
