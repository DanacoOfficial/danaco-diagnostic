// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { dataGodzina, ilosc, liczba } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { czasZWiekiem } from "../../common/elements-config.js";
import { dataTable } from "../data-table/data-table.js";
import { factList } from "../fact-list/fact-list.js";
import { komunikat } from "../message/message.js";
import { resourceView } from "../resource-state/resource-state.js";
import { section } from "../section/section.js";
import { wykres } from "../chart/chart.js";
import { printerData, printerEnsure, printerFreshness, printerReload } from "./printer-data.js";
import {
  printerAlertRows,
  printerCounterRows,
  printerDeviceInfo,
  printerForecastText,
  printerJobProgress,
  printerList,
  printerMarkerGroupsByUrgency,
  printerMarkerLevel,
  printerMediaLabel,
  printerMediaTypeLabel,
  printerQueueJobs,
  printerStateLabel,
  printerSupplyForecast,
  printerTrayLevel,
  printerHistorySeries,
} from "./printer-model.js";
import { printerBadge, printerCardAddress, printerLevel, printerTone, printerUnavailable } from "./printer-ui.js";

/* ---------- Przegląd (karta „stan”): stan, liczniki, alarmy, materiały z prognozą, podajniki, kolejka zleceń i historia doby ----------
   Jeden zasób stanu (`status`) bramkuje całą kartę (jeden szkielet, jeden błąd z „Spróbuj ponownie”, stare dane przy błędzie); historia doby i kolejka mają własne zasoby w sekcjach. */
function printerStateFacts(status) {
  const state = printerStateLabel(status.state);
  const alarms = printerAlertRows(status);
  const critical = alarms.some((a) => a.tone === "krytyczne");
  return [
    { id: "lacznosc", label: "Łączność", value: status.online === false ? printerBadge("krytyczne", "Brak") : printerBadge("ok", "Online"), tooltip: "Czy usługa diagnostyki dostała odpowiedź drukarki przez komputer biurowy." },
    { id: "stan", label: "Stan", value: printerBadge(state.tone, state.text), tooltip: "Stan drukarki według IPP (printer-state)." },
    { id: "alarmy", label: "Alarmy", value: String(alarms.length), state: alarms.length ? { level: critical ? "krytyczne" : "uwaga", text: critical ? "Wymaga reakcji" : "Wymaga uwagi" } : { level: "ok", text: "Brak" },
      tooltip: "Alarmy usługi i powody stanu zgłoszone przez drukarkę." },
  ];
}

function printerDeviceFacts(status) {
  const device = printerDeviceInfo(status);
  return [
    { id: "model", label: "Model", value: device.model || device.name },
    { id: "firmware", label: "Oprogramowanie", value: device.firmware, mono: true, copy: device.firmware ? true : false, tooltip: "Wersja oprogramowania drukarki (printer-firmware-string-version)." },
    { id: "czas-pracy", label: "Czas pracy", value: device.uptime, tooltip: "Czas od ostatniego uruchomienia drukarki (printer-up-time)." },
  ];
}

function printerCounterFacts(status) {
  return printerCounterRows(status).map((row) => ({ id: row.key, label: row.label, value: row.value === null ? null : liczba(row.value, 0), tooltip: row.hint }));
}

function printerStatusSection(status) {
  return section({ key: "przeglad-stan", title: "Stan drukarki" },
    h("div", { klasa: "printer-kolumny", klucz: "stan|kolumny" },
      factList({ key: "przeglad-stan", label: "Stan drukarki", items: printerStateFacts(status) }),
      factList({ key: "przeglad-urzadzenie", label: "Urządzenie", items: printerDeviceFacts(status) }),
      factList({ key: "przeglad-liczniki", label: "Liczniki", items: printerCounterFacts(status) })));
}

function printerAlertsSection(status) {
  const rows = printerAlertRows(status);
  return section({ key: "przeglad-alarmy", title: "Alarmy" },
    rows.length ? h("ul", { klasa: "printer-lista", klucz: "alarmy|lista" }, rows.map((a) => h("li", { klasa: ["printer-alarm", "printer-alarm-" + (a.tone === "krytyczne" ? "krytyczne" : "uwaga")], klucz: "alarm|" + a.id, "data-alarm": a.id },
      printerBadge(a.tone, a.label, a.raw ? "Powód stanu zgłoszony przez drukarkę: " + a.raw + "." : null),
      h("span", { klasa: ["printer-alarm-tekst", a.raw ? "mono" : null] }, a.text), a.since ? h("span", { klasa: "k-maly printer-alarm-czas" }, "od " + czasZWiekiem(a.since)) : null)))
      : h("p", { klasa: "printer-brak", klucz: "alarmy|brak", "data-stan": "brak" }, "Brak alarmów i ostrzeżeń drukarki."));
}

function printerMarkerFact(marker, index) {
  const level = printerMarkerLevel(marker);
  const name = String(marker.name);
  return {
    id: "material-" + index + "-" + name, label: name, value: printerLevel(level, name, level.threshold),
    state: level.tone === "ok" ? null : { level: printerTone(level.tone), text: level.text, hint: level.tone === "neutralne" ? "Drukarka nie podaje poziomu tego materiału." : "Poziom poniżej progu " + level.threshold + "%." },
  };
}

function printerForecastRow(status) {
  const forecast = printerForecastText(printerSupplyForecast(status.markers, printerData.history.data));
  return factList({ key: "przeglad-prognoza", label: "Prognoza materiałów", items: [{
    id: "prognoza", label: "Prognoza", value: forecast.text, hint: forecast.hint,
    state: forecast.tone === "ok" || forecast.tone === "neutralna" ? null : { level: forecast.tone, text: forecast.tone === "krytyczne" ? "Wkrótce" : "Zbliża się" },
  }] });
}

function printerMaterialsSection(status) {
  const groups = printerMarkerGroupsByUrgency(status.markers);
  return section({ key: "przeglad-materialy", title: "Materiały", subtitle: "Tonery, bębny, pas i utrwalacz według drukarki (IPP); problemy na początku." },
    printerForecastRow(status),
    groups.length ? h("div", { klasa: "printer-siatka", klucz: "materialy|siatka" }, groups.map((g) => h("div", { klasa: "printer-grupa", klucz: "grupa|" + g.kind, "data-grupa": g.kind },
      section({ key: "przeglad-grupa-" + g.kind, level: "h3", title: g.label + " (" + g.markers.length + ")" }, factList({ key: "grupa-" + g.kind, label: g.label, items: g.markers.map(printerMarkerFact) })))))
      : h("p", { klasa: "printer-brak", klucz: "materialy|brak", "data-stan": "brak" }, "Drukarka nie podała poziomów materiałów."));
}

function printerTraysSection(status) {
  const trays = printerList(status.trays, "trays").filter((t) => t && typeof t === "object").map((t, index) => Object.assign({}, t, { rowId: String(t.id || index), level: printerTrayLevel(t), title: String(t.name || t.id || "Podajnik " + (index + 1)) }));
  return section({ key: "przeglad-podajniki", title: "Podajniki" },
    dataTable({
      key: "podajniki", label: "Podajniki papieru", rows: trays.map((t) => Object.assign({ id: t.rowId }, t)), rowLabel: (row) => row.title, emptyText: "Drukarka nie podała stanu podajników.",
      columns: [
        { id: "nazwa", label: "Podajnik", priority: 1, sortable: true, main: true, value: (row) => row.title },
        { id: "format", label: "Format", priority: 1, sortable: true, value: (row) => printerMediaLabel(row.media) },
        { id: "rodzaj", label: "Rodzaj", priority: 2, sortable: true, value: (row) => printerMediaTypeLabel(row.type) },
        { id: "poziom", label: "Poziom", priority: 1, sortable: true, numeric: true, value: (row) => row.level.percent,
          render: (row) => h("span", { klasa: "printer-poziom-komorka", klucz: "poziom|" + row.rowId },
            printerLevel(row.level, "Papier", 10), row.level.tone === "ok" || row.level.tone === "neutralne" ? null : printerBadge(row.level.tone, row.level.text, "Poziom papieru poniżej 10%.")) },
      ],
    }));
}

/* Kolejka zleceń: wspólna dla Przeglądu (tylko bieżące) i Drukowania (wszystkie, z anulowaniem) — tu wersja podglądowa. */
function printerQueueSection() {
  const resource = printerData.queue;
  return section({
    key: "przeglad-kolejka", reference: printerData.status, title: "Kolejka zadań", subtitle: "Zlecenia drukarki według IPP (Get-Jobs).", resource,
    actions: h("a", { klasa: "button button-obrys button-maly", href: printerCardAddress("drukowanie"), "data-akcja": "queue-manage", klucz: "kolejka|zarzadzaj", opis: "Otwiera kartę Drukowanie: historia wydruków i anulowanie zleceń." }, "Zarządzaj"),
    resourceOptions: { what: "kolejkę zleceń", emptyWhat: "zleceń w kolejce", height: 120 },
    render: (data) => {
      const queue = printerQueueJobs(data);
      if (queue.unavailable) return printerUnavailable("Kolejka zleceń nie jest jeszcze dostępna w usłudze diagnostyki.");
      const active = queue.jobs.filter((j) => j.active);
      if (!active.length) return h("p", { klasa: "printer-brak", klucz: "kolejka|brak", "data-stan": "brak" }, "Brak zleceń w kolejce. Drukarka niczego teraz nie drukuje.");
      return dataTable({
        key: "kolejka-przeglad", label: "Bieżące zlecenia drukarki", rows: active.map((j) => Object.assign({ id: j.id }, j)), rowLabel: (row) => "Zlecenie " + row.id + " " + row.name, defaultSort: "nr",
        columns: [
          { id: "nr", label: "Nr", priority: 1, sortable: true, numeric: true, value: (row) => row.number },
          { id: "plik", label: "Plik", priority: 1, main: true, sortable: true, value: (row) => row.name },
          { id: "stan", label: "Stan", priority: 1, sortable: true, value: (row) => row.state.text, render: (row) => printerBadge(row.state.tone, row.state.text) },
          { id: "strony", label: "Strony", priority: 2, numeric: true, value: (row) => printerJobProgress(row), render: (row) => printerJobProgress(row) },
          { id: "uzytkownik", label: "Użytkownik", priority: 3, sortable: true, value: (row) => row.user },
          { id: "utworzono", label: "Utworzono", priority: 3, sortable: true, value: (row) => row.createdAt, render: (row) => (row.createdAt ? dataGodzina(row.createdAt) : null) },
        ],
      });
    },
  });
}

function printerHistorySection() {
  const resource = printerData.history;
  return section({
    key: "przeglad-historia", reference: printerData.status, title: "Historia doby", resource, resourceOptions: { what: "historię stanu", emptyWhat: "odczytów z doby", height: 240 },
    render: (data) => {
      const series = printerHistorySeries(data);
      if (series.times.length < 2) return h("p", { klasa: "printer-brak", klucz: "historia|krotka", "data-stan": "brak" }, "Historia stanu jest jeszcze za krótka, żeby narysować wykres.");
      const offline = series.offline.filter(Boolean).length;
      return [
        wykres({
          klucz: "printer|wykres", tytul: "Najniższy poziom materiałów", opis: "Najniższy poziom spośród tonerów, bębnów i innych materiałów w kolejnych odczytach.",
          czasy: series.times, serie: [{ nazwa: "Poziom", wartosci: series.levels }], maks: 100, awarie: series.offline, prog: 15, nazwaProgu: "próg 15%",
          opisProgu: "Poniżej tego poziomu usługa zgłasza alarm.", format: (v) => (Number.isFinite(v) ? Math.round(v) + "%" : null), nazwaWartosci: "najniższy poziom",
          okres: "w ostatniej dobie", opisBraku: "brak odpowiedzi",
        }),
        h("p", { klasa: "k-maly", klucz: "printer|historia|podsumowanie" }, offline
          ? "Brak odpowiedzi w " + ilosc(offline, "odczycie", "odczytach", "odczytach") + " z " + series.times.length + "."
          : "Drukarka odpowiadała w każdym z " + series.times.length + " odczytów."),
      ];
    },
  });
}

export function printerOverviewReload() {
  printerReload(printerData.status);
  printerReload(printerData.history);
  printerReload(printerData.queue);
}

export function printerOverviewView() {
  printerEnsure(printerData.status);
  printerEnsure(printerData.history);
  printerEnsure(printerData.queue);
  const status = printerData.status;
  return {
    refresh: printerOverviewReload, freshness: printerFreshness(status), actions: { more: [{ id: "open-scanner", label: "Skanowanie", href: printerCardAddress("skanowanie"), opis: "Otwiera kartę Skanowanie." }] },
    tresc: [resourceView(status, {
      key: "przeglad", what: "stan drukarki", emptyWhat: "danych drukarki", height: 240,
      render: (data) => [
        data.online === false ? komunikat("krytyczne", "Komputer biurowy albo drukarka nie odpowiada. Wartości poniżej pochodzą z ostatniego udanego odczytu.") : null,
        printerStatusSection(data), printerAlertsSection(data), printerMaterialsSection(data), printerTraysSection(data), printerQueueSection(), printerHistorySection(),
      ],
    })],
  };
}
