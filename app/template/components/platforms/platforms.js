// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { bajty, dataGodzina, liczba, mnoga, procent, tablica, tekstLub } from "../../common/formatting.js";
import { czasZWiekiem } from "../../common/elements-config.js";
import { STATE_LABELS } from "../../common/labels.js";
import { resourceFreshness } from "../../common/resource-model.js";
import { topicLabelOfRoute } from "../../common/route-registry.js";
import { section } from "../section/section.js";
import { resourceView } from "../resource-state/resource-state.js";
import { factList } from "../fact-list/fact-list.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { detailLayout, detailPanel } from "../detail-panel/detail-panel.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { h } from "../../common/dom-tree.js";
import { metricsFacts } from "../visits/visits-resources.js";
import {
  listAddress, platformAddress, companyServicesAddress, platformLinks, stateCounts, countsSummary, SERVICE_KINDS, sortPlatforms, sortServices, platformSearchText, serviceSearchText,
  ratingComponents, PLATFORM_STATES, COMPONENT_BADGE_LEVELS, platformState, releaseShort,
} from "./platforms-model.js";
import { platformResource, platformsListPath, companyServicesPath } from "./platforms-data.js";
import { certificateBadge, certificateText, platformsPanelOpener, RATING_LABELS } from "./platforms-elements.js";
import { platformDetailsView } from "./platforms-details.js";

/* ---------- Platformy (#/platformy) i Usługi firmy (#/uslugi-firmy): widoki w pakiecie na żądanie „platforms” ----------
   Metryki u góry to `fact-list`, lista to `filter-list` (szukanie, stan i serwer w adresie: `?q=`, `?f=`) z `data-table` (wiersz rozwijany `?row=`, sortowanie `?sort=`),
   a szczegóły platformy otwierają się w `detail-panel` (`?panel=`) albo na stronie platformy. Odczyty to `Resource` z odświeżaniem (`platforms-data.js`). */
const SERVICE_KIND_LABELS = Object.fromEntries(SERVICE_KINDS.map((r) => [r.id, r.etykieta]));

const LIST_STEP = 20;

function alarmCountsText(a) {
  const czesci = [];
  if (a.krytyczny) czesci.push(a.krytyczny + " " + mnoga(a.krytyczny, "krytyczny", "krytyczne", "krytycznych"));
  if (a.ostrzezenie) czesci.push(a.ostrzezenie + " " + mnoga(a.ostrzezenie, "ostrzeżenie", "ostrzeżenia", "ostrzeżeń"));
  return czesci.length ? czesci.join(", ") : null;
}

function dash(x) {
  return x === null || x === undefined || x === "" ? "—" : x;
}

function ratioValue(counts, ok, total) {
  return counts && counts[total] ? counts[ok] / counts[total] : null;
}

/* ---------- Lista platform ---------- */
function platformRow(p) {
  const state = platformState(p.stan);
  return { id: p.id, p, name: p.nazwa, state, counts: countsSummary(p), servers: tablica(p.serwery).join(", "), certificateDays: p.certyfikat && Number.isFinite(p.certyfikat.min_dni) ? p.certyfikat.min_dni : null, alarmWeight: p.alarmy ? p.alarmy.krytyczny * 1000 + p.alarmy.ostrzezenie : 0 };
}

function platformColumns() {
  return [
    { id: "name", label: "Platforma", priority: 1, main: true, sortable: true, value: (r) => r.name,
      render: (r) => h("span", { klasa: "platforms-name-main", "data-nazwa-glowna": "" }, platformsPanelOpener(r.id, r.name)) },
    { id: "state", label: "Stan", priority: 1, sortable: true, value: (r) => r.state.waga,
      render: (r) => h("span", { klasa: "platforms-state" }, plakietka(r.state.poziom, r.state.tekst, r.state.opis), tablica(r.p.powody)[0] ? h("span", { klasa: "platforms-sub" }, r.p.powody[0].tekst) : null) },
    { id: "pages", label: "Adresy", priority: 3, numeric: true, sortable: true, value: (r) => ratioValue(r.p.strony, "ok", "razem"), render: (r) => dash(r.counts.strony) },
    { id: "units", label: "Usługi", priority: 2, numeric: true, sortable: true, value: (r) => ratioValue(r.p.uslugi, "dziala", "razem"), render: (r) => dash(r.counts.uslugi) },
    { id: "alarms", label: "Alarmy", priority: 3, numeric: true, sortable: true, value: (r) => r.alarmWeight, render: (r) => alarmBadges(r.p.alarmy || {}) },
    { id: "version", label: "Wersja", priority: 4, technical: true, sortable: true, value: (r) => (r.p.wersja ? r.p.wersja.wydanie : null),
      render: (r) => (r.p.wersja && r.p.wersja.wydanie
        ? h("span", { klasa: "platforms-name platforms-nowrap" }, h("span", { klasa: "mono", title: r.p.wersja.wydanie }, releaseShort(r.p.wersja.wydanie)), r.p.wersja.zbudowano ? h("span", { klasa: "platforms-sub" }, dataGodzina(r.p.wersja.zbudowano)) : null)
        : "—") },
  ];
}

/* Kolumny ukryte w tabeli (zostają w wierszu rozwijanym i w panelu): serwery, kontenery, bazy, certyfikat, pełna wersja. */
function platformExtraItems(r) {
  const p = r.p;
  return [
    { id: "servers", label: "Serwery", value: r.servers || null },
    { id: "pages", label: "Adresy", value: r.counts.strony }, { id: "units", label: "Usługi", value: r.counts.uslugi },
    { id: "alarms", label: "Alarmy", value: alarmCountsText(p.alarmy || {}) || "brak" },
    { id: "containers", label: "Kontenery", value: r.counts.kontenery },
    { id: "databases", label: "Bazy", value: r.counts.bazy, hint: p.bazy.razem && p.bazy.rozmiar_b !== null ? bajty(p.bazy.rozmiar_b) + (p.bazy.rozmiar_niepelny ? "+" : "") : null },
    { id: "certificate", label: "Certyfikat", value: p.certyfikat ? certificateText(p.certyfikat.min_dni) : null, hint: p.certyfikat ? p.certyfikat.host : null },
    { id: "release", label: "Wersja produkcji", value: p.wersja ? p.wersja.wydanie : null, mono: true },
  ];
}

/* Alarmy platformy jako plakietki z liczbą (krytyczne, ostrzeżenia); pełny opis w podpowiedzi i dla czytnika. */
function alarmBadges(a) {
  const text = alarmCountsText(a);
  if (!text) return "—";
  return h("span", { klasa: "platforms-alarms platforms-nowrap", title: text },
    a.krytyczny ? plakietka("krytyczne", String(a.krytyczny)) : null, a.ostrzezenie ? plakietka("uwaga", String(a.ostrzezenie)) : null, h("span", { klasa: "tylko-czytnik" }, text));
}

function ratingItems(p) {
  return ratingComponents(p).map((s) => ({ id: s.id, label: s.etykieta, value: s.tekst || RATING_LABELS[s.poziom] || RATING_LABELS.unknown, tooltip: s.opis, state: { level: COMPONENT_BADGE_LEVELS[s.poziom] || "neutralna", text: RATING_LABELS[s.poziom] || RATING_LABELS.unknown } }));
}

function platformActions(row) {
  const links = platformLinks(row.p);
  return {
    more: [{ id: "open-page", label: "Otwórz jako stronę", href: platformAddress(row.id) }, links.project ? { id: "project", label: "Projekt", href: links.project } : null,
      links.browser ? { id: "browser", label: "Przeglądarka", href: links.browser } : null, links.visits ? { id: "visits", label: "Odwiedziny platformy", href: links.visits } : null].filter(Boolean),
  };
}

function platformPanelFacts(p) {
  const state = platformState(p.stan);
  const counts = countsSummary(p);
  return [
    { id: "state", label: "Stan", value: tablica(p.powody)[0] ? p.powody[0].tekst : state.opis, state: { level: state.poziom, text: state.tekst } },
    { id: "description", label: "Opis", value: p.opis },
    { id: "servers", label: "Serwery", value: tablica(p.serwery).join(", ") || null },
    { id: "version", label: "Wersja produkcji", value: p.wersja ? p.wersja.wydanie : null, hint: p.wersja && p.wersja.zbudowano ? "Zbudowano " + czasZWiekiem(p.wersja.zbudowano) : null },
    { id: "pages", label: "Adresy", value: counts.strony }, { id: "units", label: "Usługi", value: counts.uslugi }, { id: "containers", label: "Kontenery", value: counts.kontenery },
    { id: "databases", label: "Bazy", value: counts.bazy, hint: p.bazy.razem && p.bazy.rozmiar_b !== null ? bajty(p.bazy.rozmiar_b) + (p.bazy.rozmiar_niepelny ? "+" : "") : null },
    { id: "certificate", label: "Certyfikat", value: p.certyfikat ? certificateText(p.certyfikat.min_dni) : null, hint: p.certyfikat ? p.certyfikat.host : null },
    { id: "alarms", label: "Alarmy", value: alarmCountsText(p.alarmy || {}) || "brak" },
  ];
}

function platformPanel(rows) {
  return detailPanel({
    key: "platformy", items: rows, getId: (r) => r.id,
    render: (r) => {
      const links = platformLinks(r.p);
      return {
        title: r.name, kicker: "Platforma", pageHref: platformAddress(r.id), facts: platformPanelFacts(r.p),
        related: [links.project ? { label: "Projekt", href: links.project } : null, links.browser ? { label: "Przeglądarka", href: links.browser } : null, links.visits ? { label: "Odwiedziny platformy", href: links.visits } : null].filter(Boolean),
      };
    },
  });
}

function unassignedSection(nieprzypisane) {
  const hosty = tablica(nieprzypisane.hosty);
  const uslugi = tablica(nieprzypisane.uslugi);
  const kontenery = tablica(nieprzypisane.kontenery);
  if (!hosty.length && !uslugi.length && !kontenery.length) return null;
  const items = [].concat(hosty.map((x) => ({ id: "adres-" + x.host, label: "Adres", value: x.host + " (" + tekstLub(x.serwer, "—") + ")", mono: true })),
    uslugi.map((x) => ({ id: "usluga-" + x.serwer + "-" + x.jednostka, label: "Usługa", value: x.jednostka + " (" + x.serwer + ")", mono: true })),
    kontenery.map((x) => ({ id: "kontener-" + x.serwer + "-" + x.nazwa, label: "Kontener", value: x.nazwa + " (" + x.serwer + ")", mono: true })));
  return section({ key: "platformy-bez", title: "Bez platformy", subtitle: "Składniki, których wykrycie nie przypisało do żadnej platformy. Przypisanie dopisuje się w ustawieniach (platforms.assignments w settings.json).", collapsible: true, collapsed: true },
    factList({ key: "platformy-bez", label: "Składniki bez platformy", items }));
}

function platformsLead(wszystkie) {
  const l = stateCounts(wszystkie);
  if (!wszystkie.length) return "Brak platform w danych serwerów.";
  if (l.critical) return "Nie działa: " + wszystkie.filter((p) => p.stan === "critical").map((p) => p.nazwa).join(", ") + ".";
  if (l.warning) return "Wymaga uwagi: " + wszystkie.filter((p) => p.stan === "warning").map((p) => p.nazwa).join(", ") + ".";
  if (l.unknown) return "Brakuje danych o platformach: " + wszystkie.filter((p) => p.stan === "unknown").map((p) => p.nazwa).join(", ") + ".";
  return "Wszystkie platformy firmy działają bez zastrzeżeń.";
}

function stateMetric(label, count, level, opis) {
  return { etykieta: label, wartosc: String(count), opis, stan: count ? { level, text: STATE_LABELS[level] } : null };
}

function platformsContent(d) {
  const wszystkie = tablica(d.platformy);
  const liczby = stateCounts(wszystkie);
  const rows = sortPlatforms(wszystkie, "stan").map(platformRow);
  const nieosiagalne = tablica(d.serwery).filter((s) => !s.osiagalny && !s.wylaczony);
  const stany = Object.entries(PLATFORM_STATES).filter(([id]) => liczby[id] > 0).map(([id, s]) => ({ value: id, label: s.tekst }));
  const list = rows.length
    ? filterList({
      key: "platformy", items: rows, step: LIST_STEP, label: "Filtry platform", text: (r) => platformSearchText(r.p), emptyText: "Żadna platforma nie pasuje do filtrów.",
      dimensions: [{ id: "stan", label: "Stan", value: (r) => r.p.stan, options: stany }],
      render: (visible) => dataTable({ key: "platformy", label: "Platformy firmy", rows: visible, columns: platformColumns(), rowLabel: (r) => r.name, actions: platformActions, emptyText: "Żadna platforma nie pasuje do filtrów.",
        expand: { what: "oceny składników", height: 160, load: (r) => Promise.resolve(r), render: (r) => factList({ key: "platforma-ocena-" + r.id, label: "Ocena składników: " + r.name, items: [{ id: "description", label: "Opis", value: r.p.opis }].concat(platformExtraItems(r), ratingItems(r.p)) }) } }),
    })
    : pustyKomunikat("Brak platform w danych serwerów.", "info");
  return [
    nieosiagalne.length ? komunikat("info", "Serwer " + nieosiagalne.map((s) => s.serwer).join(", ") + " nie odpowiada, więc dane jego platform są niepełne.") : null,
    ...tablica(d.ostrzezenia).map((o) => komunikat("uwaga", o)),
    metricsFacts("platformy", "Platformy w skrócie", [
      { etykieta: "Platform", wartosc: String(liczby.wszystkie) }, stateMetric("Nie działa", liczby.critical, "krytyczne", PLATFORM_STATES.critical.opis),
      stateMetric("Wymaga uwagi", liczby.warning, "uwaga", PLATFORM_STATES.warning.opis), { etykieta: "Brak danych", wartosc: String(liczby.unknown), opis: PLATFORM_STATES.unknown.opis },
      d.wygenerowano ? { etykieta: "Odczyt", wartosc: czasZWiekiem(d.wygenerowano) } : null,
    ], "platforms-metrics"),
    section({ key: "platformy-lista", title: "Platformy firmy", subtitle: "Najgorszy stan na początku. Nazwa platformy otwiera panel obok listy, strzałka rozwija ocenę składników." }, detailLayout(list, rows.length ? platformPanel(rows) : null)),
    unassignedSection(d.nieprzypisane || {}),
  ];
}

export function platformsView() {
  const resource = platformResource("lista", platformsListPath());
  const wszystkie = resource.data ? tablica(resource.data.platformy) : [];
  return {
    tytul: "Platformy", kicker: topicLabelOfRoute("platforms"), h1: "Platformy", lead: resource.data ? platformsLead(wszystkie) : "Platformy firmy jako całość: dostępność z zewnątrz, usługi, kontenery, bazy, certyfikaty, wersje i alarmy.",
    refresh: () => resource.reload(), freshness: resourceFreshness(resource),
    actions: { more: [{ id: "company-services", label: "Usługi firmy", href: companyServicesAddress() }, { id: "sites", label: "Strony i usługi", href: "#/strony" }] },
    tresc: [resourceView(resource, { key: "platformy", what: "platform", emptyWhat: "platform", height: 240, render: platformsContent })],
  };
}

/* ---------- Usługi firmy ---------- */
function serviceAvailabilityText(x) {
  return Number.isFinite(x) ? procent(x, x === 100 ? 0 : 2) : null;
}

function targetStateText(c) {
  const poziom = c.ocena === "critical" ? "nie odpowiada" : (c.ocena === "warning" ? "wymaga uwagi" : (c.ocena === "unknown" ? "brak wyniku" : "odpowiada"));
  return poziom + (Number.isFinite(c.kod) ? ", kod " + c.kod : "") + (Number.isFinite(c.czas_ms) ? ", " + liczba(c.czas_ms, 0) + " ms" : "");
}

function serviceRow(u) {
  const dostepnosc = u.dostepnosc || {};
  return { id: u.id, u, name: u.nazwa, state: platformState(u.stan), kind: SERVICE_KIND_LABELS[u.rodzaj] || u.rodzaj, h24: dostepnosc.h24, d7: dostepnosc.d7, d30: dostepnosc.d30,
    certificateDays: u.certyfikat && Number.isFinite(u.certyfikat.min_dni) ? u.certyfikat.min_dni : null, checkers: tablica(u.cele).map((c) => c.sprawdzajacy).filter((x, i, a) => x && a.indexOf(x) === i).join(", ") };
}

function serviceColumns() {
  return [
    { id: "name", label: "Usługa", priority: 1, main: true, sortable: true, value: (r) => r.name,
      render: (r) => h("span", { klasa: "platforms-name" }, h("span", { klasa: "platforms-name-main", "data-nazwa-glowna": "" }, r.name), h("span", { klasa: "platforms-sub mono" }, r.u.adres + " · " + r.u.protokol)) },
    { id: "kind", label: "Rodzaj", priority: 3, sortable: true, value: (r) => r.kind, render: (r) => h("span", { klasa: "platforms-nowrap" }, r.kind) },
    { id: "platform", label: "Platforma", priority: 3, sortable: true, value: (r) => r.u.platforma_nazwa, render: (r) => (r.u.platforma_nazwa ? h("span", { klasa: "platforms-nowrap" }, r.u.platforma_nazwa) : "—") },
    { id: "state", label: "Stan", priority: 1, sortable: true, value: (r) => r.state.waga,
      render: (r) => h("span", { klasa: "platforms-state" }, plakietka(r.state.poziom, r.state.tekst, r.state.opis), tablica(r.u.powody)[0] ? h("span", { klasa: "platforms-sub" }, r.u.powody[0].tekst) : null) },
    { id: "h24", label: "24 godz.", priority: 3, numeric: true, sortable: true, value: (r) => r.h24, render: (r) => dash(serviceAvailabilityText(r.h24)) },
    { id: "certificate", label: "Certyfikat", priority: 2, numeric: true, sortable: true, value: (r) => r.certificateDays, render: (r) => dash(r.u.certyfikat ? certificateBadge(r.u.certyfikat) : null) },
    { id: "response", label: "Odpowiedź", priority: 4, numeric: true, sortable: true, value: (r) => (Number.isFinite(r.u.odpowiedz_ms) ? r.u.odpowiedz_ms : null), render: (r) => dash(Number.isFinite(r.u.odpowiedz_ms) ? liczba(r.u.odpowiedz_ms, 0) + " ms" : null) },
  ];
}

function serviceDetailItems(r) {
  const u = r.u;
  return [
    { id: "kind", label: "Rodzaj", value: r.kind },
    { id: "d7", label: "Dostępność, 7 dni", value: serviceAvailabilityText(r.d7) }, { id: "d30", label: "Dostępność, 30 dni", value: serviceAvailabilityText(r.d30) },
    { id: "checkers", label: "Sprawdza", value: r.checkers || null },
    ...tablica(u.cele).map((c) => ({ id: "cel-" + c.id, label: "Adres " + c.nazwa, value: targetStateText(c), href: "#/strony/" + encodeURIComponent(c.id), linkLabel: "Monitoring" })),
    ...tablica(u.uslugi).map((x) => ({ id: "jednostka-" + x.serwer + "-" + x.jednostka, label: "Usługa serwera", value: x.jednostka + " (" + x.serwer + ") — " + (x.stan === "dziala" ? "działa" : tekstLub(x.stan, "brak danych")), mono: true })),
    u.platforma ? { id: "platforma", label: "Platforma", value: u.platforma_nazwa, href: platformAddress(u.platforma), linkLabel: "Platforma" } : null,
    u.opis ? { id: "opis", label: "Opis", value: u.opis } : null,
  ].filter(Boolean);
}

function servicesContent(d) {
  const wszystkie = tablica(d.uslugi);
  const liczby = stateCounts(wszystkie);
  const rows = sortServices(wszystkie).map(serviceRow);
  const rodzaje = SERVICE_KINDS.filter((r) => wszystkie.some((u) => u.rodzaj === r.id));
  const stany = Object.entries(PLATFORM_STATES).filter(([id]) => liczby[id] > 0).map(([id, s]) => ({ value: id, label: s.tekst }));
  const list = rows.length
    ? filterList({
      key: "uslugi-firmy", items: rows, step: LIST_STEP, label: "Filtry usług firmy", text: (r) => serviceSearchText(r.u), emptyText: "Żadna usługa nie pasuje do filtrów.",
      dimensions: [{ id: "rodzaj", label: "Rodzaj", value: (r) => r.u.rodzaj, options: rodzaje.map((r) => ({ value: r.id, label: r.etykieta })) }, { id: "stan", label: "Stan", value: (r) => r.u.stan, options: stany }],
      render: (visible) => dataTable({ key: "uslugi-firmy", label: "Usługi firmy", rows: visible, columns: serviceColumns(), rowLabel: (r) => r.name, emptyText: "Żadna usługa nie pasuje do filtrów.",
        expand: { what: "adresów usługi", height: 120, load: (r) => Promise.resolve(r), render: (r) => factList({ key: "usluga-" + r.id, label: "Szczegóły: " + r.name, items: serviceDetailItems(r) }) } }),
    })
    : pustyKomunikat("Brak usług publicznych w katalogu.", "info");
  return [
    metricsFacts("uslugi-firmy", "Usługi firmy w skrócie", [
      { etykieta: "Usług", wartosc: String(liczby.wszystkie) }, stateMetric("Nie działa", liczby.critical, "krytyczne"), stateMetric("Wymaga uwagi", liczby.warning, "uwaga"),
      { etykieta: "Brak danych", wartosc: String(liczby.unknown) }, d.wygenerowano ? { etykieta: "Odczyt", wartosc: czasZWiekiem(d.wygenerowano) } : null,
    ], "platforms-metrics"),
    section({ key: "uslugi-firmy-lista", title: "Usługi publiczne", subtitle: "Najgorszy stan na początku; strzałka rozwija adresy usługi i usługi serwera." }, list),
  ];
}

export function companyServicesView() {
  const resource = platformResource("uslugi", companyServicesPath());
  const wszystkie = resource.data ? tablica(resource.data.uslugi) : [];
  const liczby = stateCounts(wszystkie);
  let lead = "Usługi publiczne firmy (MCP, API, poczta, worker Cloudflare) z dostępnością i certyfikatem.";
  if (resource.data) {
    if (!wszystkie.length) lead = "Brak usług publicznych w katalogu.";
    else if (liczby.critical) lead = "Nie działa: " + wszystkie.filter((u) => u.stan === "critical").map((u) => u.nazwa).join(", ") + ".";
    else lead = liczby.warning ? "Wymaga uwagi: " + wszystkie.filter((u) => u.stan === "warning").map((u) => u.nazwa).join(", ") + "." : "Wszystkie usługi firmy działają bez zastrzeżeń.";
  }
  return {
    tytul: "Usługi firmy", kicker: topicLabelOfRoute("company-services"), h1: "Usługi firmy", lead, refresh: () => resource.reload(), freshness: resourceFreshness(resource),
    actions: { more: [{ id: "platforms", label: "Platformy", href: listAddress() }, { id: "sites", label: "Strony i usługi", href: "#/strony" }] },
    tresc: [resourceView(resource, { key: "uslugi-firmy", what: "usług firmy", emptyWhat: "usług", height: 240, render: servicesContent })],
  };
}

/* Szczegóły jednej platformy (#/platformy/:id) są w osobnym pliku; ta funkcja jest wejściem dla rejestru tras. */
export function platformView(t) {
  return platformDetailsView(t);
}
