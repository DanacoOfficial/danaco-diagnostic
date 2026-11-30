// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { CZAS, STREFA_CZASOWA, app } from "../../common/stale.js";
import { bajty, dataGodzina, fDzien, ilosc, ms, tablica, tekstLub, wiekOd } from "../../common/formatting.js";
import { h, ikona } from "../../common/dom-tree.js";
import { routeAddress } from "../../common/route-registry.js";
import { zParametrami, zmienParametryAdresu } from "../../common/routes.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { serviceConnected } from "../../common/service-connection.js";
import { kolejnoscSerwerow, kontekstSerwera } from "../../common/servers.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { section } from "../section/section.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { listaStopniowa } from "../stepped-list/stepped-list.js";
import { powiadom } from "../notification/notification.js";
import { alarmyPosortowane, kartaAlarmu } from "../alarm/alarm.js";
import { entryView, safeEntryId } from "../alerts/area-entry.js";
import { zapytaniePlikow } from "../explorer/explorer.js";
import { otworzOknoAkcji } from "../repair-window/repair-window.js";
import { kontekstUruchomZadanie, nazwaZadania, zadaniaZStanu } from "../tasks/tasks.js";
import { topicLabelOfRoute } from "../../common/route-registry.js";
import {
  BR_MATRIX_DAYS, BR_MODES, BR_PERIODS, BR_TAB_LABELS, BR_TABS, brBackupTasks, brCanBrowse, brCrumbs, brFilterPoints, brHistoryRow,
  brJoinTasks, brLatestBySource, brMatrix, brNeedsOpening, brParentPath, brPeriod, brPointLabel, brRestorePaths, brRestoreTarget, brResultLabel, brSearchGroups, brSearchValid,
  brSelectionLabel, brSourceName, brTab, brTotalBytes, brTypeLabel, brValidPath, brVeeamId,
} from "./backup-restore-model.js";

/* ---------- Przywracanie: strona `#/przywracanie` i bloki obszaru „Kopie zapasowe” ----------
   Pakiet na żądanie „backup-restore” (nazwy najwyższego poziomu mają przedrostek „br”). Dane: API `/api/backup-restore/*` (źródła, punkty, drzewo, podgląd, różnica, szukanie,
   historia), otwieranie punktów obrazu maszyny istniejącymi trasami `/api/kopie/punkt/*`, a przywracanie i uruchomienie kopii — akcjami z oknem potwierdzenia
   (`przywroc-z-kopii`, `uruchom-zadanie-teraz`). Tabele to `data-table` (zaznaczanie wpisów kopii i działania zbiorcze w pasku tabeli), lista wpisów katalogu ma `filter-list`,
   stany wczytywania i błędu to `Resource`. Stan widoku (serwer, karta, filtry, kopia, katalog) jest w adresie po „?”. */
const BR_TTL_MS = 60000;
const BR_HISTORY_TTL_MS = 30000;
const BR_MOUNT_LIMIT_MS = 400000;
const BR_SHORT_DAY = new Intl.DateTimeFormat("pl-PL", { timeZone: STREFA_CZASOWA, day: "numeric", month: "numeric" });
const BR_PREVIEW_LINES = 400;
const BR_TASK_RESULTS = { sukces: ["ok", "Udany"], blad: ["krytyczne", "Błąd"], trwa: ["info", "Trwa teraz"], brak: ["neutralna", "Brak danych"] };
const BR_MODE_HELP = {
  obok: "Wersja z kopii trafia obok dawnego miejsca (albo do katalogu przywracania) pod nazwą z dopiskiem „.przywrocone-<data>”. Nic nie jest nadpisywane.",
  "na-miejsce": "Obecny wpis trafia do kosza serwera, a na jego miejsce wraca wersja z kopii. Wymaga znanego miejsca na serwerze.",
};

const brResources = new Map();
/* `epoch` zmienia klucze tabel z zaznaczeniem: po przywróceniu zaznaczenie znika (nowy klucz = puste zaznaczenie). */
const brState = { epoch: 0, mode: "obok", directory: "", target: "", preview: null, notice: null, mounting: null, compareTarget: "" };

function brResource(key) {
  let resource = brResources.get(key);
  if (!resource) {
    resource = { data: null, error: null, loading: false, at: 0 };
    brResources.set(key, resource);
  }
  return resource;
}

function brOnRelevantPage() {
  const t = app.trasa;
  return !!t && (t.widok === "przywracanie" || (t.widok === "obszar" && t.obszar === "kopie"));
}

async function brLoad(key, path, body, options) {
  const o = options || {};
  const resource = brResource(key);
  if (resource.loading || !serviceConnected()) return resource;
  if (!o.force && resource.at && Date.now() - resource.at < (o.ttl || BR_TTL_MS)) return resource;
  resource.loading = true;
  const answer = await zapytaniePlikow(path, body, o.limit || CZAS.limitStan * 5);
  resource.loading = false;
  resource.at = Date.now();
  if (answer.ok) Object.assign(resource, { data: answer.dane, error: null });
  else Object.assign(resource, { error: { text: answer.blad || "Nie udało się pobrać danych z serwera.", code: answer.kod || null }, data: o.keepData ? resource.data : null });
  if (brOnRelevantPage()) odswiezWidok();
  return resource;
}

function brInvalidate(server) {
  for (const key of [...brResources.keys()]) if (key.split("|")[1] === server) brResources.delete(key);
}

function brServer(t) {
  const names = kolejnoscSerwerow();
  const wanted = t && t.parametry ? t.parametry.serwer : null;
  return names.includes(wanted) ? wanted : names[0] || null;
}

function brAddress(change) {
  const c = change || {};
  const params = { serwer: c.serwer || null, karta: c.karta && c.karta !== "kopie" ? c.karta : null, panel: c.panel || null, katalog: c.katalog && c.katalog !== "/" ? c.katalog : null, q: c.q || null, zrodlo: c.zrodlo && c.zrodlo !== "wszystkie" ? c.zrodlo : null, okres: c.okres && c.okres !== "wszystkie" ? c.okres : null, stan: c.stan || null };
  return zParametrami(routeAddress("backup-restore"), params);
}

function brDayOf(iso) {
  const t = ms(iso);
  return t === null ? "" : fDzien.format(t);
}

function brSizeText(point) {
  if (Number.isFinite(point.size_bytes) && Number.isFinite(point.processed_bytes)) return "przesłano " + bajty(point.size_bytes) + " z " + bajty(point.processed_bytes);
  return Number.isFinite(point.size_bytes) ? bajty(point.size_bytes) : "—";
}

/* Zasób z wpisu odczytu strony: wczytywanie, błąd z „Spróbuj ponownie”, odświeżanie. */
function brView(key, resource, retry, options) {
  return entryView(key, { dane: resource.data, blad: resource.error ? resource.error.text : null, trwa: resource.loading, pobrano: resource.at }, Object.assign({ reload: retry }, options));
}

function brSources(server) {
  const sources = brResource("sources|" + server);
  return { resource: sources, list: sources.data ? tablica(sources.data.sources) : [] };
}

function brPoints(server) {
  const points = brResource("points|" + server);
  return { resource: points, list: points.data ? tablica(points.data.points) : [], errors: points.data ? tablica(points.data.errors) : [] };
}

function brNotice() {
  const n = brState.notice;
  if (!n) return null;
  if (n.loading) return h("div", { klucz: "br|komunikat", rola: "status" }, komunikat("info", n.text));
  return h("div", { klucz: "br|komunikat|" + n.text }, komunikat(n.tone === "blad" ? "krytyczne" : "info", n.text,
    h("button", { type: "button", klasa: "button button-obrys button-maly", klucz: "br|komunikat-zamknij", onclick: () => { brState.notice = null; odswiezWidok(); } }, "Ukryj")));
}

function brHint(text) {
  return text ? h("span", { klasa: "backup-restore-druga", klucz: "druga|" + text }, text) : null;
}

/* ---------- Wybór serwera i karty ---------- */
function brServerPicker(server, tab, extra) {
  const names = kolejnoscSerwerow();
  if (names.length < 2) return null;
  return h("nav", { klasa: "backup-restore-serwery", "aria-label": "Serwer, którego kopie pokazuje strona", klucz: "br|serwery" },
    names.map((n) => h("a", { klasa: ["button button-maly", n === server ? null : "button-obrys"], href: brAddress({ karta: tab, serwer: n, ...(extra || {}) }), "aria-current": n === server ? "page" : null, klucz: "br|serwer|" + n }, n)));
}

function brTabs(tab, server, panel) {
  return {
    label: "Karty strony Przywracanie", active: tab,
    items: BR_TABS.map((id) => ({ id, label: BR_TAB_LABELS[id], address: brAddress({ karta: id, serwer: server, panel: id === "przegladanie" ? panel : null }) })),
  };
}

/* ---------- Zadania kopii (timery systemd) z „Uruchom kopię teraz” ---------- */
function brTaskResult(z) {
  const m = BR_TASK_RESULTS[z.wynik] || ["neutralna", String(z.wynik)];
  return [plakietka(m[0], m[1], z.wynik === "blad" ? tekstLub(z.komunikat, "Zadanie zakończyło się błędem.") : null), z.zalegle ? plakietka("uwaga", "Spóźnione") : null];
}

/* Powód, dla którego kopii nie da się uruchomić z tej strony (albo null). */
function brRunBlock(z, ctx) {
  return ctx.blokada || (z.uruchom_mozliwe ? null : "To zadanie nie ma usługi, którą można uruchomić z tej strony.");
}

function brRunItem(z, ctx) {
  return { id: "br-uruchom", label: "Uruchom kopię teraz", onclick: () => otworzOknoAkcji(Object.assign(kontekstUruchomZadanie(z, ctx.nazwa), { kicker: "Kopie zapasowe", poSukcesie: () => brInvalidate(ctx.nazwa) })) };
}

function brTasksSection(ctx) {
  const tasks = brBackupTasks(zadaniaZStanu(ctx.st));
  const head = { key: "br-zadania", title: "Zadania kopii", subtitle: "Zadania systemu o nazwie „kopia” albo „backup”: harmonogram, ostatni przebieg i uruchomienie od razu. Obraz maszyny Veeam prowadzi portal kopii, więc go tu nie uruchomisz." };
  if (!tasks.length) return section({ key: "br-zadania", title: "Zadania kopii" }, pustyKomunikat("Na tym serwerze nie ma zadań kopii w harmonogramie systemu.", "info"));
  const rows = tasks.map((z) => ({ id: safeEntryId(z.zadanie), z }));
  return section(head, dataTable({
    key: "br-zadania", label: "Zadania kopii", rows, rowLabel: (x) => nazwaZadania(x.z), emptyText: "Brak zadań kopii.",
    columns: [
      { id: "zadanie", label: "Zadanie", priority: 1, main: true, render: (x) => [h("strong", { klucz: "nazwa" }, nazwaZadania(x.z)), brHint(x.z.opis), brHint(brRunBlock(x.z, ctx) && !x.z.dziala_teraz ? "Niedostępne: " + brRunBlock(x.z, ctx) : null)] },
      { id: "harmonogram", label: "Harmonogram", priority: 2, render: (x) => tekstLub(x.z.harmonogram, "—") },
      { id: "przebieg", label: "Ostatni przebieg", priority: 1, render: (x) => [brTaskResult(x.z), brHint(x.z.ostatnie ? dataGodzina(x.z.ostatnie) : null), x.z.wynik === "blad" ? brHint(x.z.komunikat) : null] },
      { id: "nastepny", label: "Następny", priority: 3, render: (x) => (x.z.nastepne ? dataGodzina(x.z.nastepne) : "—") },
    ],
    actions: (x) => {
      if (x.z.dziala_teraz) return {};
      if (brRunBlock(x.z, ctx)) return {};
      const item = brRunItem(x.z, ctx);
      return { main: { label: item.label, icon: "start", attrs: { "data-akcja": item.id, "data-zadanie": x.z.zadanie, opis: "Uruchamia zadanie kopii od razu, poza harmonogramem; przechodzi przez okno potwierdzenia." }, onclick: item.onclick } };
    },
  }));
}

/* ---------- Źródła kopii ---------- */
function brSourcesSection(ctx, server) {
  const { resource, list } = brSources(server);
  const points = brPoints(server);
  brLoad("sources|" + server, "/api/backup-restore/zrodla", { serwer: server });
  brLoad("points|" + server, "/api/backup-restore/punkty", { serwer: server });
  const head = { key: "br-zrodla", title: "Gdzie leżą kopie", subtitle: "Obraz maszyny z chmury OVHcloud i kopie plikowe zadań systemu (zrzuty baz, config.php). Format, retencja i ostatnia kopia każdego źródła." };
  return section(head, brView("br-zrodla", resource, () => { brInvalidate(server); odswiezWidok(); }, {
    what: "źródeł kopii", emptyWhat: "źródeł kopii", height: 160,
    render: () => {
      const latest = brLatestBySource(points.list);
      const rows = brJoinTasks(list, zadaniaZStanu(ctx.st)).map((s) => ({ id: safeEntryId(s.id), s, last: latest[s.id] || null }));
      return dataTable({
        key: "br-zrodla", label: "Źródła kopii", rows, rowLabel: (x) => x.s.name, emptyText: "Brak źródeł kopii.",
        columns: [
          { id: "zrodlo", label: "Źródło", priority: 1, main: true, render: (x) => [h("strong", { klucz: "nazwa" }, x.s.name), " ",
            x.s.error ? plakietka("krytyczne", "Błąd odczytu", x.s.error) : (x.s.points ? plakietka("ok", ilosc(x.s.points, "kopia", "kopie", "kopii")) : plakietka("uwaga", "Brak kopii")),
            brHint(x.s.description), x.s.task || x.s.id !== "veeam" ? null : brHint("Zadaniem zarządza portal kopii (tylko odczyt).")] },
          { id: "ostatnia", label: "Ostatnia kopia", priority: 1, render: (x) => (x.s.latest ? [dataGodzina(x.s.latest), brHint((wiekOd(x.s.latest) || "chwili") + " temu")] : "—") },
          { id: "format", label: "Format", priority: 2, render: (x) => tekstLub(x.s.format, "—") },
          { id: "retencja", label: "Retencja", priority: 3, render: (x) => tekstLub(x.s.retention, "—") },
          { id: "zajete", label: "Zajęte", priority: 2, numeric: true, render: (x) => bajty(x.s.size_bytes || 0) },
          { id: "harmonogram", label: "Harmonogram", priority: 3, render: (x) => (x.s.task ? [tekstLub(x.s.task.harmonogram, "—"), brTaskResult(x.s.task)] : "—") },
        ],
        actions: (x) => {
          const timeline = { id: "br-os", label: "Pokaż na osi czasu", href: brAddress({ karta: "kopie", serwer: server, zrodlo: x.s.id }) };
          const run = x.s.task && !x.s.task.dziala_teraz && !brRunBlock(x.s.task, ctx) ? brRunItem(x.s.task, ctx) : null;
          if (x.last) {
            return { main: { label: "Przeglądaj ostatnią", rowClick: true, icon: "szewron", href: brAddress({ karta: "przegladanie", serwer: server, panel: x.last.id }), attrs: { "data-akcja": "br-przegladaj-ostatnia" } },
              more: [timeline].concat(run ? [run] : []) };
          }
          return { main: { label: timeline.label, icon: "szewron", href: timeline.href, attrs: { "data-akcja": "br-os" } }, more: run ? [run] : [] };
        },
      });
    },
  }));
}

/* ---------- Oś czasu: macierz dni i lista punktów z filtrami ---------- */
function brMatrixTable(points, sources) {
  const matrix = brMatrix(points, sources, Date.now(), brDayOf, BR_MATRIX_DAYS);
  return h("div", { klasa: "backup-restore-ramka", tabindex: "0", rola: "group", "aria-label": "Kopie z ostatnich " + BR_MATRIX_DAYS + " dni według źródła", klucz: "br|macierz" },
    h("table", { klasa: "backup-restore-macierz" },
      h("thead", null, h("tr", null, h("th", { scope: "col" }, "Źródło"), matrix.days.map((d) => h("th", { scope: "col", klucz: "br|m|" + d, title: d }, BR_SHORT_DAY.format(Date.parse(d + "T12:00:00Z")))))),
      h("tbody", null, matrix.rows.map((row) => h("tr", { klucz: "br|m|" + row.id },
        h("th", { scope: "row" }, row.name),
        row.cells.map((c) => h("td", { klucz: "br|m|" + row.id + "|" + c.day, klasa: c.count ? "backup-restore-jest" : "backup-restore-brak", "data-kopia": c.count ? "tak" : "nie", "aria-label": row.name + ", " + c.day + ": " + (c.count ? ilosc(c.count, "kopia", "kopie", "kopii") : "brak kopii") }, c.count ? "●" : "–")))))));
}

function brFilterBar(params, server, sources) {
  const f = { source: params.zrodlo || "wszystkie", period: params.okres || "wszystkie", text: params.q || "", corrupt: params.stan === "uszkodzone" };
  const change = (patch) => { zmienParametryAdresu(patch); odswiezWidok(); };
  return h("div", { klasa: "backup-restore-filtry", rola: "search", "aria-label": "Filtry kopii", klucz: "br|filtry" },
    h("label", { klasa: "backup-restore-pole" }, h("span", null, "Szukaj w kopiach"), h("input", { type: "search", klucz: "br|filtr|q", wartosc: f.text, placeholder: "Nazwa pliku, źródło, data", autocomplete: "off", oninput: (e) => change({ q: e.target.value || null }) })),
    h("label", { klasa: "backup-restore-pole" }, h("span", null, "Źródło"), h("select", { klucz: "br|filtr|zrodlo", onchange: (e) => change({ zrodlo: e.target.value === "wszystkie" ? null : e.target.value }) },
      [{ id: "wszystkie", name: "Wszystkie źródła" }, ...sources].map((s) => h("option", { value: s.id, selected: s.id === f.source ? true : null }, s.name)))),
    h("label", { klasa: "backup-restore-pole" }, h("span", null, "Okres"), h("select", { klucz: "br|filtr|okres", onchange: (e) => change({ okres: e.target.value === "wszystkie" ? null : e.target.value }) },
      BR_PERIODS.map((p) => h("option", { value: p.id, selected: p.id === brPeriod(f.period).id ? true : null }, p.label)))),
    h("label", { klasa: "backup-restore-pole backup-restore-pole-wybor" }, h("input", { type: "checkbox", klucz: "br|filtr|uszkodzone", checked: f.corrupt ? true : null, onchange: (e) => change({ stan: e.target.checked ? "uszkodzone" : null }) }), h("span", null, "Tylko uszkodzone")),
    f.text || f.corrupt || f.source !== "wszystkie" || f.period !== "wszystkie" ? h("a", { klasa: "arrow-link", href: brAddress({ karta: "kopie", serwer: server }), klucz: "br|filtr|wyczysc" }, "Wyczyść filtry") : null);
}

function brPointsTable(visible, server, sources, emptyText) {
  const used = new Set();
  const all = [...visible].sort((a, b) => String(b.created).localeCompare(String(a.created))).map((p) => ({ id: safeEntryId(p.id, used), p }));
  // Pierwsze 10 punktów (od najnowszego), reszta przez wspólne „Pokaż kolejne” (strona Kopie nie przekracza 3500 px); filtry nad tabelą działają na wszystkich punktach.
  return listaStopniowa({ klucz: "br-punkty-" + server, elements: all, start: 10, krok: 15, buduj: (rows) => brPointsTableRows(rows, server, sources, emptyText) });
}

function brPointsTableRows(rows, server, sources, emptyText) {
  return dataTable({
    key: "br-punkty", label: "Punkty kopii", rows, emptyText, rowLabel: (x) => brPointLabel(x.p, sources) + " z " + (dataGodzina(x.p.created) || "nieznanej daty"),
    columns: [
      { id: "kiedy", label: "Kiedy", priority: 1, main: true, render: (x) => dataGodzina(x.p.created) || "—" },
      { id: "kopia", label: "Kopia", priority: 1, render: (x) => [h("strong", { klucz: "nazwa" }, brPointLabel(x.p, sources)), " ", plakietka("neutralna", brTypeLabel(x.p)), x.p.corrupt ? plakietka("krytyczne", "Uszkodzony") : null,
        x.p.mounted ? plakietka("info", "Otwarty") : null, brCanBrowse(x.p) ? null : brHint("Nie do przeglądania")] },
      { id: "zawartosc", label: "Zawartość", priority: 2, render: (x) => tekstLub(x.p.content, "—") },
      { id: "rozmiar", label: "Rozmiar", priority: 3, numeric: true, render: (x) => brSizeText(x.p) },
    ],
    actions: (x) => {
      if (!brCanBrowse(x.p)) return {};
      if (brNeedsOpening(x.p)) {
        return { main: { label: brState.mounting === x.p.id ? "Otwieram…" : "Otwórz", icon: "szewron", onclick: () => brMount(server, x.p),
          attrs: { "data-akcja": "br-otworz", disabled: brState.mounting ? true : null, opis: "Otwiera obraz maszyny tylko do odczytu; łączenie z chmurą trwa kilka minut." } } };
      }
      return { main: { label: "Przeglądaj", rowClick: true, icon: "szewron", href: brAddress({ karta: "przegladanie", serwer: server, panel: x.p.id }), attrs: { "data-akcja": "br-przegladaj" } } };
    },
  });
}

function brTimelineSection(server, params) {
  const sourcesState = brSources(server);
  const pointsState = brPoints(server);
  const head = { key: "br-os-czasu", title: "Oś czasu kopii", subtitle: "Wszystkie punkty kopii od najnowszego, z filtrami; macierz pokazuje dni, w których kopii zabrakło." };
  return section(head, brView("br-os", pointsState.resource, () => { brInvalidate(server); odswiezWidok(); }, {
    what: "punktów kopii", emptyWhat: "kopii", height: 240,
    render: () => {
      const sources = sourcesState.list;
      const f = { source: params.zrodlo || "wszystkie", period: params.okres || "wszystkie", text: params.q || "", corrupt: params.stan === "uszkodzone" };
      const visible = brFilterPoints(pointsState.list, f, sources, Date.now());
      return [
        pointsState.errors.length ? komunikat("uwaga", pointsState.errors.map((e) => brSourceName(sources, e.source) + ": " + e.message).join(" ")) : null,
        brMatrixTable(pointsState.list, sources), brFilterBar(params, server, sources),
        visible.length ? h("p", { klasa: "k-maly", klucz: "br|os|licznik", rola: "status" }, "Pokazano " + visible.length + " z " + ilosc(pointsState.list.length, "kopii", "kopii", "kopii") + ".") : null,
        brPointsTable(visible, server, sources, pointsState.list.length ? "Żadna kopia nie pasuje do filtrów." : "Na tym serwerze nie ma jeszcze żadnej kopii."),
      ];
    },
  }));
}

function brAlarmsBlock(ctx) {
  const alarms = alarmyPosortowane(ctx.st).filter((a) => a.obszar === "kopie" || (a.obszar === "zadanie" && /kopia zapasowa/i.test(String(a.tekst || ""))));
  if (!alarms.length) return null;
  return h("ul", { klasa: "alerts", klucz: "br|alarmy" }, alarms.map((a, i) => kartaAlarmu(a, ctx.nazwa, ctx.st, { pozycja: i })));
}

function brStats(server, ctx) {
  const points = brPoints(server);
  const sources = brSources(server);
  const latest = points.list.length ? points.list.reduce((a, b) => (a.created > b.created ? a : b)) : null;
  const tasks = brBackupTasks(zadaniaZStanu(ctx.st));
  const failing = tasks.filter((z) => z.wynik === "blad" && z.wlaczone).length;
  return [
    { etykieta: "Punkty kopii", wartosc: points.resource.data ? points.list.length : "…", kontekst: sources.resource.data ? ilosc(sources.list.length, "źródło", "źródła", "źródeł") : null },
    { etykieta: "Ostatnia kopia", wartosc: latest ? (wiekOd(latest.created) || "chwili") + " temu" : "Brak", slowna: true, kontekst: latest ? dataGodzina(latest.created) : null },
    { etykieta: "Zajęte miejsce", wartosc: points.resource.data ? bajty(brTotalBytes(points.list)) : "…", slowna: true },
    { etykieta: "Zadania z błędem", wartosc: failing, kontekst: failing ? "kopii nie wykonano" : "wszystkie zadania w porządku" },
  ];
}

/* Bloki dla obszaru „Kopie zapasowe” (`#/serwer/<serwer>/kopie`): zadania z uruchomieniem, źródła, oś czasu i wejście na stronę Przywracanie. */
export function blokiKopii(ctx) {
  const server = ctx.nazwa;
  const params = (app.trasa && app.trasa.parametry) || {};
  return [
    brTasksSection(ctx),
    brSourcesSection(ctx, server),
    brTimelineSection(server, params),
    section({ key: "br-wejscie", title: "Przywracanie plików", subtitle: "Przeglądaj kopie, porównaj plik z obecnym, wyszukaj go we wszystkich kopiach i przywróć kilka plików jednym oknem." },
      h("a", { klasa: "button", href: brAddress({ karta: "kopie", serwer: server }), klucz: "br|wejscie|link" }, "Otwórz Przywracanie")),
  ];
}

/* ---------- Otwieranie punktu obrazu maszyny (istniejące trasy montowania) ---------- */
async function brMount(server, point) {
  if (brState.mounting) return;
  const id = brVeeamId(point.id);
  if (!id) return;
  brState.mounting = point.id;
  brState.notice = { tone: "info", loading: true, text: "Otwieram kopię z " + dataGodzina(point.created) + " tylko do odczytu. Łączenie z repozytorium w chmurze może potrwać kilka minut." };
  odswiezWidok();
  const answer = await zapytaniePlikow("/api/kopie/punkt/montuj", { serwer: server, id }, BR_MOUNT_LIMIT_MS);
  brState.mounting = null;
  brInvalidate(server);
  if (!answer.ok) {
    brState.notice = { tone: "blad", text: answer.blad || "Nie udało się otworzyć kopii." };
    odswiezWidok();
    return;
  }
  brState.notice = { tone: "ok", text: "Kopia z " + dataGodzina(point.created) + " jest otwarta tylko do odczytu. Odmontuje się sama po 15 minutach bez czynności." };
  brState.epoch += 1;
  location.hash = brAddress({ karta: "przegladanie", serwer: server, panel: point.id });
  odswiezWidok();
}

async function brUnmount(server) {
  if (brState.mounting) return;
  brState.mounting = "odmontuj";
  odswiezWidok();
  const answer = await zapytaniePlikow("/api/kopie/punkt/odmontuj", { serwer: server }, CZAS.limitAkcja);
  brState.mounting = null;
  brInvalidate(server);
  brState.epoch += 1;
  brState.preview = null;
  brState.notice = answer.ok ? { tone: "ok", text: "Kopia została odmontowana." } : { tone: "blad", text: answer.blad || "Nie udało się odmontować kopii." };
  odswiezWidok();
}

/* ---------- Przeglądanie kopii ---------- */
function brEntryIcon(entry) {
  return ikona(entry.type === "directory" ? "katalog" : "plik");
}

function brOpenPreview(kind, server, pointId, path, target) {
  const key = [kind, server, pointId, path, target || ""].join("|");
  brState.preview = { key, kind, server, point: pointId, path, loading: true, error: null, data: null };
  odswiezWidok();
  const body = { serwer: server, point: pointId, path };
  if (kind === "porownanie" && target) body.target = target;
  zapytaniePlikow(kind === "podglad" ? "/api/backup-restore/podglad" : "/api/backup-restore/porownaj", body, CZAS.limitStan * 5).then((answer) => {
    if (!brState.preview || brState.preview.key !== key) return;
    brState.preview.loading = false;
    if (answer.ok) brState.preview.data = answer.dane;
    else brState.preview.error = { text: answer.blad || "Nie udało się odczytać pliku z kopii.", code: answer.kod || null };
    odswiezWidok();
  });
}

function brDiffLines(text) {
  return String(text || "").split("\n").slice(0, BR_PREVIEW_LINES * 4).map((line, i) => {
    const kind = line.startsWith("+++") || line.startsWith("---") ? "naglowek" : line.startsWith("@@") ? "blok" : line.startsWith("+") ? "dodano" : line.startsWith("-") ? "usunieto" : null;
    return h("div", { klasa: ["backup-restore-roznica-wiersz", kind ? "backup-restore-roznica-" + kind : null], klucz: "br|diff|" + i }, line || " ");
  });
}

/* Podgląd pliku albo różnica z obecnym plikiem: sekcja pod listą wpisów (stany wczytywania i błędu jak w `Resource`). */
function brPreviewSection() {
  const p = brState.preview;
  if (!p) return null;
  const head = { key: "br-podglad", title: (p.kind === "podglad" ? "Podgląd: " : "Porównanie: ") + p.path,
    actions: h("button", { type: "button", klasa: "button button-maly button-obrys", klucz: "br|podglad|zamknij", "data-akcja": "br-podglad-zamknij", onclick: () => { brState.preview = null; odswiezWidok(); } }, "Zamknij") };
  if (p.loading) return section(head, h("div", { klucz: "br|podglad|ladowanie", rola: "status", "aria-busy": "true" }, komunikat("info", p.kind === "podglad" ? "Wczytuję plik z kopii…" : "Porównuję z obecnym plikiem…")));
  if (p.error) {
    const needsTarget = p.kind === "porownanie" && p.error.code === "brak-celu";
    return section(head, komunikat("uwaga", p.error.text), needsTarget ? h("form", { klasa: "backup-restore-formularz", klucz: "br|podglad|cel", onsubmit: (e) => { e.preventDefault(); const v = brState.compareTarget.trim(); if (brValidPath(v)) brOpenPreview("porownanie", p.server, p.point, p.path, v); } },
      h("label", { klasa: "backup-restore-pole" }, h("span", null, "Porównaj z plikiem na serwerze"), h("input", { type: "text", klucz: "br|podglad|cel-pole", wartosc: brState.compareTarget, placeholder: "/ścieżka/do/pliku", autocomplete: "off", oninput: (e) => { brState.compareTarget = e.target.value; } })),
      h("button", { type: "submit", klasa: "button button-maly" }, "Porównaj")) : null);
  }
  const d = p.data;
  if (p.kind === "podglad") {
    return section(head,
      h("dl", { klasa: "backup-restore-fakty", klucz: "br|podglad|fakty" },
        h("div", null, h("dt", null, "Rozmiar"), h("dd", null, bajty(d.size_bytes))), h("div", null, h("dt", null, "Zmieniono"), h("dd", null, dataGodzina(d.modified))),
        d.format ? h("div", null, h("dt", null, "Rodzaj"), h("dd", null, d.format)) : null,
        d.sha256 ? h("div", null, h("dt", null, "SHA-256"), h("dd", { klasa: "mono" }, d.sha256)) : null),
      d.binary ? komunikat("info", "To nie jest plik tekstowy, więc nie pokazuję jego treści. Możesz go przywrócić albo sprawdzić sumę kontrolną.")
        : [d.masked ? komunikat("info", ilosc(d.masked, "wartość", "wartości", "wartości") + " wyglądających na hasła albo sekrety jest ukryte w podglądzie; przywrócenie kopiuje plik w całości.") : null,
          h("pre", { klasa: "backup-restore-podglad mono", tabindex: "0", "aria-label": "Treść pliku z kopii", klucz: "br|podglad|tresc" }, String(d.content || "").split("\n").slice(0, BR_PREVIEW_LINES).join("\n")),
          d.truncated || String(d.content || "").split("\n").length > BR_PREVIEW_LINES ? h("p", { klasa: "k-maly" }, "Pokazano początek pliku.") : null]);
  }
  if (!d.target_exists) return section(head, komunikat("info", "Obecnie nie ma pliku " + d.target + ". Przywrócenie utworzy go z wersji z kopii."));
  if (d.binary) return section(head, komunikat("info", d.differs ? "Pliki różnią się (porównano sumy kontrolne SHA-256; to nie jest plik tekstowy)." : "Pliki są identyczne (suma kontrolna SHA-256)."));
  if (!d.differs) return section(head, komunikat("info", "Obecny plik " + d.target + " jest taki sam jak w kopii."));
  return section(head,
    h("p", { klucz: "br|roznica|opis" }, "Obecny plik " + d.target + " różni się od kopii: " + ilosc(d.removed, "wiersz", "wiersze", "wierszy") + " z kopii, których nie ma teraz (−), i " + ilosc(d.added, "wiersz", "wiersze", "wierszy") + " dopisanych od tamtej pory (+). Przywrócenie cofnie te zmiany."),
    d.masked ? komunikat("info", "Wartości haseł i sekretów są ukryte także w różnicy.") : null,
    h("pre", { klasa: "backup-restore-roznica", tabindex: "0", "aria-label": "Różnica między kopią a obecnym plikiem", klucz: "br|roznica" }, brDiffLines(d.diff)),
    d.truncated ? h("p", { klasa: "k-maly" }, "Pokazano początek różnicy.") : null);
}

/* Pasek działań na zaznaczonych wpisach (w pasku zbiorczym tabeli): sposób przywrócenia, miejsce i „Przywróć zaznaczone…”. */
function brRestoreControls(server, point, paths) {
  const single = paths.length === 1;
  const needsTarget = brState.mode === "na-miejsce" && point.kind !== "image";
  return [h("div", { klasa: "backup-restore-wybor", klucz: "br|wybor-pasek" },
    h("fieldset", { klasa: "backup-restore-tryb" }, h("legend", { klasa: "tylko-czytnik" }, "Sposób przywrócenia"),
      BR_MODES.map((m) => h("label", { klasa: "backup-restore-opcja", klucz: "br|tryb|" + m.id }, h("input", { type: "radio", name: "br-tryb", value: m.id, checked: brState.mode === m.id ? true : null, onchange: () => { brState.mode = m.id; odswiezWidok(); } }), h("span", null, h("strong", null, m.label), h("span", { klasa: "k-maly" }, BR_MODE_HELP[m.id]))))),
    brState.mode === "obok" ? h("label", { klasa: "backup-restore-pole" }, h("span", null, "Miejsce przywrócenia"), h("input", { type: "text", klucz: "br|katalog-docelowy", wartosc: brState.directory, placeholder: "/ścieżka/do/katalogu", autocomplete: "off", "aria-describedby": "br-katalog-podpowiedz", oninput: (e) => { brState.directory = e.target.value; } }),
      h("span", { id: "br-katalog-podpowiedz", klasa: "k-maly backup-restore-podpowiedz" }, "Opcjonalnie. Domyślnie obok dawnego miejsca albo w katalogu przywracania.")) : null,
    needsTarget && single ? h("label", { klasa: "backup-restore-pole" }, h("span", null, "Miejsce na serwerze, które ma zastąpić kopia"), h("input", { type: "text", klucz: "br|miejsce-docelowe", wartosc: brState.target, placeholder: "/ścieżka/do/pliku", autocomplete: "off", oninput: (e) => { brState.target = e.target.value; } })) : null,
    needsTarget && !single ? komunikat("info", "Przywracanie na miejsce kilku plików z kopii plikowej wymaga znanego odpowiednika każdego z nich; wybierz tryb „Obok” albo zaznacz jeden plik.") : null),
  h("button", { type: "button", klasa: "button button-maly", klucz: "br|przywroc-zaznaczone", "data-akcja": "br-przywroc-zaznaczone", onclick: () => brOpenRestore(server, point, paths) }, "Przywróć zaznaczone…")];
}

function brOpenRestore(server, point, paths) {
  const live = {};
  const chosen = paths;
  if (brState.mode === "na-miejsce" && chosen.length === 1 && brValidPath(brState.target.trim())) live[chosen[0]] = brState.target.trim();
  const target = brRestoreTarget({ point: point.id, paths: chosen }, brState.mode, brState.directory, live);
  if (!target) { powiadom("Zaznacz plik albo katalog w kopii.", "info"); return; }
  const onSpot = target.mode === "na-miejsce";
  otworzOknoAkcji({
    serwer: server, akcja: "przywroc-z-kopii", cel: target, kicker: "Przywracanie z kopii", tytul: "Przywrócić z kopii?", przycisk: "Przywróć",
    fakty: [["Serwer", server], ["Kopia z", dataGodzina(point.created)], ["Wpisy", brSelectionLabel(target.paths.length)], ["Tryb", onSpot ? "na miejsce, obecna wersja do kosza" : "obok, bez nadpisywania"]],
    coSieStanie: [onSpot ? "Obecne wersje trafią do kosza serwera, a na ich miejsce wróci wersja z kopii." : "Wersja z kopii trafi obok dawnego miejsca pod nazwą z dopiskiem „.przywrocone-<data>”.", "Po skopiowaniu liczona jest suma kontrolna SHA-256 źródła i kopii."],
    ryzyko: { poziom: onSpot ? "srednie" : "niskie", powod: onSpot ? "Obecne wersje zostaną zastąpione wersjami z kopii." : "Nic nie jest nadpisywane." },
    cofniecie: onSpot ? "Poprzednia wersja jest w koszu serwera." : "Przywróconą kopię można usunąć w eksploratorze plików.", ostrzezenia: [],
    poSukcesie: () => { brState.epoch += 1; brInvalidate(server); },
  });
}

function brEntriesTable(entries, server, point, directory) {
  const used = new Set();
  const rows = entries.map((e) => ({ id: safeEntryId(e.path, used), e }));
  return dataTable({
    key: "br-wpisy|" + point.id + "|" + brState.epoch, label: "Zawartość kopii: " + directory, rows, select: true, emptyText: "Ten katalog jest pusty.", rowLabel: (x) => x.e.name,
    columns: [
      { id: "nazwa", label: "Nazwa", priority: 1, main: true, render: (x) => [x.e.type === "directory"
        ? h("a", { klasa: "backup-restore-nazwa", klucz: "nazwa", href: brAddress({ karta: "przegladanie", serwer: server, panel: point.id, katalog: x.e.path }) }, brEntryIcon(x.e), h("span", null, x.e.name))
        : h("span", { klasa: "backup-restore-nazwa", klucz: "nazwa" }, brEntryIcon(x.e), h("span", null, x.e.name)), x.e.target ? brHint("→ " + x.e.target) : null] },
      { id: "rozmiar", label: "Rozmiar", priority: 2, numeric: true, render: (x) => (Number.isFinite(x.e.size_bytes) ? bajty(x.e.size_bytes) : "—") },
      { id: "zmieniono", label: "Zmieniono", priority: 3, render: (x) => (x.e.modified ? dataGodzina(x.e.modified) : "—") },
    ],
    actions: (x) => {
      if (x.e.type === "other") return {};
      const more = x.e.type === "file" ? [
        { id: "br-podglad", label: "Podgląd", onclick: () => brOpenPreview("podglad", server, point.id, x.e.path) },
        { id: "br-porownaj", label: "Porównaj z obecnym", onclick: () => brOpenPreview("porownanie", server, point.id, x.e.path, "") },
      ] : [];
      return { main: { label: "Przywróć", icon: "szewron", attrs: { "data-akcja": "br-przywroc" }, onclick: () => brOpenRestore(server, point, [x.e.path]) }, more };
    },
    bulk: (wybrane) => brRestoreControls(server, point, brRestorePaths(wybrane.map((x) => x.e))),
  });
}

function brBrowseView(server, params, ctx) {
  const pointId = params.panel || null;
  const pointsState = brPoints(server);
  brLoad("points|" + server, "/api/backup-restore/punkty", { serwer: server });
  brLoad("sources|" + server, "/api/backup-restore/zrodla", { serwer: server });
  const retryPoints = () => { brInvalidate(server); odswiezWidok(); };
  if (!pointId) {
    const recent = pointsState.list.filter((p) => brCanBrowse(p)).slice(0, 8);
    return [brServerPicker(server, "przegladanie"), section({ key: "br-wybierz", title: "Wybierz kopię do przeglądania", subtitle: "Kopie są na karcie Kopie; tu najnowsze z każdego źródła." },
      brView("br-ostatnie", pointsState.resource, retryPoints, {
        what: "punktów kopii", emptyWhat: "kopii", height: 160,
        render: () => (recent.length ? brPointsTable(recent, server, brSources(server).list, "Brak kopii do przeglądania.") : pustyKomunikat("Brak kopii do przeglądania.", "info")),
      }))];
  }
  if (!pointsState.resource.data) return [brServerPicker(server, "przegladanie"), brView("br-przegladanie", pointsState.resource, retryPoints, { what: "punktów kopii", emptyWhat: "kopii", height: 160 })];
  const point = pointsState.list.find((p) => p.id === pointId);
  if (!point) return [brServerPicker(server, "przegladanie"), komunikat("uwaga", "Tej kopii nie ma już na liście (pliki mogły zostać nadpisane przez kolejny przebieg). Wybierz inną na karcie Kopie.")];
  const sources = brSources(server).list;
  const head = section({ key: "br-punkt", title: brPointLabel(point, sources) + " · " + dataGodzina(point.created), subtitle: point.content + " · " + brSizeText(point) },
    h("p", { klucz: "br|punkt|plakietki" }, plakietka("neutralna", brTypeLabel(point)), point.corrupt ? plakietka("krytyczne", "Uszkodzony") : null, point.mounted ? plakietka("info", "Otwarty tylko do odczytu") : null),
    point.mounted ? h("p", { klucz: "br|punkt|odmontuj" }, h("button", { type: "button", klasa: "button button-maly button-obrys", disabled: brState.mounting ? true : null, klucz: "br|odmontuj", "data-akcja": "br-odmontuj", onclick: () => brUnmount(server) }, brState.mounting === "odmontuj" ? "Odmontowuję…" : "Odmontuj kopię")) : null);
  if (!brCanBrowse(point)) return [brServerPicker(server, "przegladanie", { panel: pointId }), brNotice(), head, komunikat("krytyczne", "Ta kopia jest oznaczona jako uszkodzona, więc nie można jej przeglądać ani z niej przywracać.")];
  if (brNeedsOpening(point)) {
    return [brServerPicker(server, "przegladanie", { panel: pointId }), brNotice(), head, komunikat("info", "To obraz całej maszyny. Żeby przeglądać pliki, trzeba go otworzyć tylko do odczytu; łączenie z repozytorium w chmurze trwa kilka minut, a otwarty może być jeden punkt naraz.",
      h("button", { type: "button", klasa: "button", disabled: brState.mounting ? true : null, klucz: "br|otworz-punkt", "data-akcja": "br-otworz-punkt", onclick: () => brMount(server, point) }, brState.mounting === point.id ? "Otwieram…" : "Otwórz kopię"))];
  }
  const directory = params.katalog && brValidPath(params.katalog) ? params.katalog : "/";
  const treeKey = ["tree", server, point.id, directory].join("|");
  const tree = brResource(treeKey);
  brLoad(treeKey, "/api/backup-restore/drzewo", { serwer: server, point: point.id, path: directory }, { ttl: BR_TTL_MS });
  const crumbs = h("nav", { klasa: "backup-restore-okruszki", "aria-label": "Ścieżka w kopii", klucz: "br|okruszki" }, h("ol", null, brCrumbs(directory).map((c, i, all) => h("li", { klucz: "br|okruszek|" + c.path },
    i === all.length - 1 ? h("span", { "aria-current": "page" }, c.name) : h("a", { href: brAddress({ karta: "przegladanie", serwer: server, panel: point.id, katalog: c.path }) }, c.name)))));
  const contents = brView("br-drzewo", tree, () => { brResources.delete(treeKey); odswiezWidok(); }, {
    what: "zawartości kopii", emptyWhat: "wpisów", height: 240,
    render: (data) => [
      directory !== "/" ? h("p", { klucz: "br|w-gore" }, h("a", { klasa: "button button-maly button-obrys", href: brAddress({ karta: "przegladanie", serwer: server, panel: point.id, katalog: brParentPath(directory) }), "data-akcja": "br-w-gore" }, "W górę")) : null,
      filterList({
        key: "br-wpisy", label: "Filtr nazw w tym katalogu", items: tablica(data.entries), step: 200, text: (e) => e.name, dimensions: [], emptyText: "Ten katalog jest pusty.",
        render: (widoczne) => brEntriesTable(widoczne, server, point, directory),
      }),
      data.truncated ? komunikat("info", "Pokazano pierwsze " + tablica(data.entries).length + " z " + data.total + " wpisów. Zawęź listę filtrem nazw.") : null,
    ],
  });
  return [brServerPicker(server, "przegladanie", { panel: pointId }), brNotice(), head,
    section({ key: "br-zawartosc", title: "Zawartość kopii", subtitle: "Kopia jest tylko do odczytu. Zaznacz kilka plików albo katalogów i przywróć je jednym oknem potwierdzenia." }, crumbs, contents),
    brPreviewSection()];
}

/* ---------- Szukanie pliku we wszystkich kopiach ---------- */
function brRunSearch(server, pattern, source) {
  zmienParametryAdresu({ q: pattern, zrodlo: source === "wszystkie" ? null : source });
  brResources.delete(["search", server, pattern, source].join("|"));
  odswiezWidok();
}

function brSearchView(server, params) {
  const sources = brSources(server).list;
  brLoad("sources|" + server, "/api/backup-restore/zrodla", { serwer: server });
  brLoad("points|" + server, "/api/backup-restore/punkty", { serwer: server });
  const pattern = (params.q || "").trim();
  const source = params.zrodlo || "wszystkie";
  const key = ["search", server, pattern, source].join("|");
  const resource = brResource(key);
  if (brSearchValid(pattern) && !resource.at && !resource.loading) brLoad(key, "/api/backup-restore/szukaj", { serwer: server, pattern, ...(source !== "wszystkie" ? { source } : {}) }, { limit: 120000 });
  const form = h("form", { klasa: "backup-restore-formularz backup-restore-szukaj", rola: "search", "aria-label": "Szukanie pliku we wszystkich kopiach", klucz: "br|szukaj-formularz",
    onsubmit: (e) => {
      e.preventDefault();
      const data = new FormData(e.target);
      const value = String(data.get("wzor") || "").trim();
      if (brSearchValid(value)) brRunSearch(server, value, String(data.get("zrodlo") || "wszystkie"));
    } },
  h("label", { klasa: "backup-restore-pole" }, h("span", null, "Nazwa pliku (część nazwy albo wzór z * i ?)"), h("input", { type: "search", name: "wzor", klucz: "br|szukaj-pole", wartosc: params.q || "", placeholder: "np. config albo *.dump", autocomplete: "off" })),
  h("label", { klasa: "backup-restore-pole" }, h("span", null, "Źródło"), h("select", { name: "zrodlo", klucz: "br|szukaj-zrodlo" },
    [{ id: "wszystkie", name: "Wszystkie źródła" }, ...sources].map((s) => h("option", { value: s.id, selected: s.id === source ? true : null }, s.name)))),
  h("button", { type: "submit", klasa: "button", klucz: "br|szukaj-przycisk" }, "Szukaj"));
  const results = !brSearchValid(pattern) ? pustyKomunikat("Wpisz co najmniej dwa znaki nazwy pliku.", "info")
    : brView("br-szukaj", resource, () => { brResources.delete(key); odswiezWidok(); }, { what: "wyników szukania", emptyWhat: "wyników", height: 240, render: (data) => brSearchResults(server, data, sources) });
  return [brServerPicker(server, "szukanie"), brNotice(), section({ key: "br-szukanie", title: "Szukanie pliku", subtitle: "Szukam nazwy we wszystkich kopiach plikowych i w otwartym punkcie obrazu maszyny (otwarty może być jeden naraz)." }, form, results)];
}

function brSearchResults(server, data, sources) {
  const groups = brSearchGroups(tablica(data.results));
  const notes = tablica(data.skipped).map((s, i) => h("div", { klucz: "br|szukaj|uwaga|" + i }, komunikat("info", brSourceName(sources, s.source) + ": " + s.message)));
  const summary = h("p", { klasa: "k-maly", rola: "status", klucz: "br|szukaj|podsumowanie" }, "Przeszukano " + ilosc(data.scanned_points, "kopię", "kopie", "kopii") + ", " + ilosc(data.scanned_entries, "wpis", "wpisy", "wpisów") + "; znaleziono " + ilosc(tablica(data.results).length, "wpis", "wpisy", "wpisów") + (data.truncated ? " (wynik obcięto — zawęź wzór)." : "."));
  if (!groups.length) return [notes, summary, pustyKomunikat("Nie znaleziono pliku o takiej nazwie w żadnej kopii.", "info")];
  return [notes, summary, groups.map((g) => {
    const point = { id: g.point, created: g.created, source: g.source, kind: g.point.startsWith("veeam:") ? "image" : "files" };
    const used = new Set();
    const rows = g.results.map((r) => ({ id: safeEntryId(r.path, used), r }));
    return section({
      key: "br-grupa-" + safeEntryId(g.point), level: "h3", title: brSourceName(sources, g.source) + " · " + dataGodzina(g.created),
      actions: h("a", { klasa: "button button-maly button-obrys", href: brAddress({ karta: "przegladanie", serwer: server, panel: g.point }), klucz: "br|grupa|" + g.point + "|przegladaj" }, "Przeglądaj kopię"),
    }, dataTable({
      key: "br-wyniki|" + g.point + "|" + brState.epoch, label: "Wyniki w kopii z " + dataGodzina(g.created), rows, select: true, rowLabel: (x) => x.r.path, emptyText: "Brak wyników.",
      columns: [
        { id: "sciezka", label: "Ścieżka w kopii", priority: 1, main: true, render: (x) => h("a", { klasa: "backup-restore-nazwa", klucz: "sciezka", href: brAddress({ karta: "przegladanie", serwer: server, panel: g.point, katalog: x.r.type === "directory" ? x.r.path : brParentPath(x.r.path) }) }, ikona(x.r.type === "directory" ? "katalog" : "plik"), h("span", null, x.r.path)) },
        { id: "rozmiar", label: "Rozmiar", priority: 2, numeric: true, render: (x) => (Number.isFinite(x.r.size_bytes) ? bajty(x.r.size_bytes) : "—") },
        { id: "zmieniono", label: "Zmieniono", priority: 3, render: (x) => (x.r.modified ? dataGodzina(x.r.modified) : "—") },
      ],
      bulk: (wybrane) => [h("button", { type: "button", klasa: "button button-maly", klucz: "br|grupa|" + g.point + "|przywroc", "data-akcja": "br-przywroc-zaznaczone", onclick: () => brOpenRestore(server, point, wybrane.map((x) => x.r.path)) }, "Przywróć zaznaczone (" + wybrane.length + ")…")],
    }));
  })];
}

/* ---------- Historia przywracań ---------- */
function brHistoryView(server) {
  const key = "history|" + server;
  brLoad(key, "/api/backup-restore/historia", { serwer: server }, { ttl: BR_HISTORY_TTL_MS });
  const resource = brResource(key);
  const content = brView("br-historia", resource, () => { brResources.delete(key); odswiezWidok(); }, {
    what: "historii przywracania", emptyWhat: "przywróceń", height: 160,
    render: (data) => {
      const rows = tablica(data.wpisy).map(brHistoryRow).map((r, i) => ({ id: "h" + i, r }));
      return dataTable({
        key: "br-historia", label: "Historia przywracania", rows, emptyText: "Nie przywrócono jeszcze niczego ze strony Przywracanie.", rowLabel: (x) => "przywrócenie z " + (dataGodzina(x.r.time) || "nieznanego czasu"),
        columns: [
          { id: "kiedy", label: "Kiedy", priority: 1, main: true, render: (x) => dataGodzina(x.r.time) },
          { id: "wynik", label: "Wynik", priority: 1, render: (x) => plakietka(x.r.ok ? "ok" : "krytyczne", brResultLabel(x.r.result)) },
          { id: "tryb", label: "Tryb", priority: 2, render: (x) => x.r.mode },
          { id: "wpisy", label: "Wpisy", priority: 2, numeric: true, render: (x) => String(x.r.count) },
          { id: "opis", label: "Opis", priority: 1, render: (x) => [x.r.message, x.r.paths.length ? brHint(x.r.paths.slice(0, 5).join(", ") + (x.r.count > 5 ? "…" : "")) : null] },
        ],
      });
    },
  });
  return [brServerPicker(server, "historia"), section({ key: "br-historia", title: "Historia przywracania", subtitle: "Każde przywrócenie to akcja z oknem potwierdzenia i wpisem w dzienniku; tu wykonania i odmowy dla tego serwera." }, content)];
}

/* ---------- Strona ---------- */
function brReload(server, tab) {
  for (const key of [...brResources.keys()]) {
    const parts = key.split("|");
    if (parts[1] === server && (tab !== "historia" || parts[0] === "history")) brResources.delete(key);
  }
  odswiezWidok();
}

export function widokPrzywracania(t) {
  const params = (t && t.parametry) || {};
  const tab = brTab(params.karta);
  const server = brServer(t);
  const base = {
    tytul: "Przywracanie · " + BR_TAB_LABELS[tab] + (server ? " · " + server : ""), kicker: topicLabelOfRoute("backup-restore"), h1: "Przywracanie",
    lead: "Kopie zapasowe obu serwerów: oś czasu, przeglądanie zawartości, porównanie pliku z obecnym, szukanie we wszystkich kopiach i przywrócenie kilku plików jednym oknem.",
    tabs: brTabs(tab, server, params.panel),
  };
  if (!serviceConnected()) return Object.assign(base, { tresc: [komunikat("info", "Przywracanie jest dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  if (!server) return Object.assign(base, { tresc: [komunikat("uwaga", "Strona nie zna żadnego serwera.")] });
  const ctx = kontekstSerwera(server);
  const points = brResource("points|" + server);
  Object.assign(base, { refresh: () => brReload(server, tab), freshness: { at: points.at || null, source: "manual", connected: serviceConnected() } });
  if (tab === "kopie") {
    brLoad("sources|" + server, "/api/backup-restore/zrodla", { serwer: server });
    brLoad("points|" + server, "/api/backup-restore/punkty", { serwer: server });
    return Object.assign(base, { statystyki: brStats(server, ctx), tresc: [brServerPicker(server, "kopie"), brNotice(), brAlarmsBlock(ctx), brTasksSection(ctx), brSourcesSection(ctx, server), brTimelineSection(server, params)] });
  }
  if (tab === "przegladanie") return Object.assign(base, { tresc: brBrowseView(server, params, ctx) });
  if (tab === "szukanie") return Object.assign(base, { tresc: brSearchView(server, params) });
  return Object.assign(base, { tresc: brHistoryView(server) });
}
