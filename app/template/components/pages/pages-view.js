// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { CZAS, app } from "../../common/stale.js";
import { dataGodzina, godzina, ilosc, liczba, liczbaLub, ms, pobierz, procent, tablica, tekstLub, wiek, wiekOd, zKropka } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { adresCelu, adresStron } from "../../common/routes.js";
import { routeAddress, topicLabelOfRoute } from "../../common/route-registry.js";
import { STATE_LABELS } from "../../common/labels.js";
import { zadanieJson } from "../../common/communication.js";
import { wpisZarzadzania } from "../../common/management.js";
import { KOMUNIKATY_BLEDOW } from "../repair-window/repair-window.js";
import { wylogujLokalnie } from "../login/login.js";
import { plakietka } from "../badge/badge.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { section } from "../section/section.js";
import { resourceView } from "../resource-state/resource-state.js";
import { factList } from "../fact-list/fact-list.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { detailLayout, detailPanel } from "../detail-panel/detail-panel.js";
import { ladnyMaks, wykres } from "../chart/chart.js";
import { WAGA_STANU_STRONY, celeStron, certyfikatTekst, czasOdpowiedziTekst, sekcjeStron, stanCeluStrony, werdyktStron } from "./pages.js";
import { witrynyLinkiAkcjaTeraz, witrynyLinkiCelu } from "../sites/sites.js";
import { keyedResource, metricsFacts } from "../visits/visits-resources.js";
import { platformsPanelOpener } from "../platforms/platforms-elements.js";

/* ---------- Strony i usługi firmy (#/strony) i szczegóły pozycji (#/strony/<id>): widoki w pakiecie na żądanie „platforms” ----------
   Lista: metryki jako `fact-list`, filtry (szukanie, stan, grupa, serwer) w adresie, `data-table` z wierszem rozwijanym (`?row=`) i panelem szczegółów (`?panel=`); problemy na początku, pozycje
   testowe na końcu. Szczegóły pozycji (wykres, sprawdzenia, przerwy) pobiera zasób z odświeżaniem; dane z ostatniego sprawdzenia biorą się ze stanu serwerów. */
const SITES_KINDS = { witryna: "Strona", usluga: "Usługa", testowa: "Strona testowa", zaparkowana: "Domena zaparkowana", poczta: "Poczta", domena: "Domena bez witryny" };

const SITES_GROUPS = [["witryny", "Witryny"], ["uslugi", "Usługi dla klientów"], ["poczta", "Poczta"], ["testowe", "Testowe i zaparkowane"]];

const SITES_STATES = [["krytyczne", "Nie działa"], ["uwaga", "Wymaga uwagi"], ["info", "Nie odpowiada"], ["neutralna", "Brak wyniku"], ["ok", "Działa"]];

const SITES_PAGE_STEP = 30;

function sitesKind(cel) {
  return SITES_KINDS[cel.rodzaj] || "Pozycja";
}

function sitesDash(x) {
  return x === null || x === undefined || x === "" ? "—" : x;
}

function sitesPercent(x) {
  return Number.isFinite(x) ? procent(x, x === 100 ? 0 : 2) : null;
}

function sitesRoute(w) {
  return w.droga === "zewnatrz" ? "Z zewnątrz, z serwera " + w.sprawdzajacy : "Własny serwer " + w.sprawdzajacy + " (przez adres publiczny)";
}

function sitesExpectation(c) {
  const kody = tablica(c.kody).join(" albo ");
  if (c.typ === "poczta") return "Port " + c.port + " odpowiada i przedstawia się poprawnie" + (["smtps", "imaps", "pop3s"].includes(c.protokol) || c.protokol === "smtp" ? ", certyfikat ważny" : "");
  if (c.przekierowanie) return "Odpowiedź " + kody + ", przekierowanie na " + c.przekierowanie;
  if (c.kody && c.kody.length === 1 && c.kody[0] === 401) return "Odpowiedź 401: strona jest zamknięta hasłem";
  return "Odpowiedź " + kody;
}

function sitesLead(e) {
  const w = e.glowny;
  let lead;
  if (!w) lead = "Nie ma jeszcze wyniku sprawdzenia.";
  else if (e.stan === "ok") lead = "Działa" + (Number.isFinite(w.czas_ms) ? ": odpowiada w " + liczba(w.czas_ms, 0) + " ms." : ".");
  else if (e.stan === "blad") lead = zKropka("Nie odpowiada od " + (wiekOd(w.od) || "chwili"));
  else if (e.stan === "uwaga") lead = "Działa, ale wymaga uwagi.";
  else lead = "Nie udało się sprawdzić.";
  return e.nieaktualny ? lead + " Wynik jest nieaktualny: serwer, który sprawdza, nie odpowiada." : lead;
}

/* Nazwa celu poczty „host, port 25 (poczta przychodząca)” skrócona do „host · 25 SMTP”; opis portu zostaje w drugiej linii i w panelu. */
const SITES_PORT_PROTOCOLS = { 25: "SMTP", 465: "SMTPS", 587: "SMTP", 993: "IMAPS", 143: "IMAP", 995: "POP3S", 110: "POP3" };

function sitesShortName(name) {
  const m = /^(.+?), port (\d+)(?: \((.+)\))?$/.exec(String(name));
  if (!m) return { name, desc: null };
  const protocol = SITES_PORT_PROTOCOLS[m[2]];
  return { name: m[1] + " · " + m[2] + (protocol ? " " + protocol : ""), desc: m[3] || null };
}

/* Wiersz tabeli: wartości do sortowania i wyświetlania wyliczone raz z celu (id wiersza to id celu). */
function sitesRow(e) {
  const w = e.glowny;
  const [level, text] = stanCeluStrony(e);
  const availability = w && w.dostepnosc && typeof w.dostepnosc === "object" ? w.dostepnosc : {};
  const number = (x) => (Number.isFinite(x) ? x : null);
  const short = sitesShortName(tekstLub(e.cel.nazwa, e.id));
  return {
    id: e.id, e, level, text, name: short.name, desc: short.desc, kind: sitesKind(e.cel), group: e.cel.grupa || "witryny", server: tekstLub(e.cel.serwer, "—"),
    rank: (e.cel.grupa === "testowe" ? 10 : 0) + (e.krytyczny ? 0 : (e.stan === "blad" ? 1 : WAGA_STANU_STRONY[e.stan] + 1)),
    responseMs: w ? number(w.czas_ms) : null, certificateDays: w ? number(w.certyfikat_dni) : null,
    h24: number(availability.h24), d7: number(availability.d7), d30: number(availability.d30),
    source: w ? (w.droga === "zewnatrz" ? "z serwera " + w.sprawdzajacy : "z własnego serwera") : null,
  };
}

function sitesSortedRows() {
  return celeStron().map(sitesRow).sort((a, b) => a.rank - b.rank || String(a.name).localeCompare(String(b.name), "pl"));
}

/* ----- Szczegóły pozycji (zasób z odświeżaniem) ----- */
function sitesFetchDetails(id) {
  return zadanieJson(app.adres, "/api/strony/szczegoly?cel=" + encodeURIComponent(id), { limit: CZAS.limitStan }).then((r) => {
    if (r.siec && r.dane && r.dane.kod === "sesja-wygasla") {
      wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
      throw new Error("sesja wygasła");
    }
    if (r.status === 200 && r.dane && r.dane.ok === true && r.dane.szczegoly && typeof r.dane.szczegoly === "object") return r.dane.szczegoly;
    throw new Error(r.siec ? "usługa diagnostyki nie zwróciła szczegółów" : "brak połączenia z usługą diagnostyki");
  });
}

function sitesDetailsResource(id) {
  return keyedResource("strony-szczegoly|" + id, () => sitesFetchDetails(id), { maxAgeMs: 120000 });
}

function sitesResultDetails(details, w) {
  return details && w ? tablica(details[w.sprawdzajacy]).find((d) => d && d.droga === w.droga) || null : null;
}

function sitesOutages(e, details) {
  return e.wyniki.flatMap((x) => tablica((sitesResultDetails(details, x) || {}).przerwy).map((p) => ({ p, x }))).sort((a, b) => String(b.p.od).localeCompare(String(a.p.od)));
}

function sitesOutageText(outages) {
  if (!outages.length) return "Brak przerw w ostatnich 30 dniach";
  const last = outages[0].p;
  const doMs = ms(last.do);
  return ilosc(outages.length, "przerwa", "przerwy", "przerw") + " w ostatnich 30 dniach; ostatnia od " + dataGodzina(last.od) + (doMs === null ? " (trwa)" : "");
}

/* ----- Fakty pozycji (wiersz rozwijany, panel i strona) ----- */
function sitesCertificateFact(w) {
  if (!w || !Number.isFinite(w.certyfikat_dni)) return { id: "certificate", label: "Certyfikat", value: null };
  const days = w.certyfikat_dni;
  const until = w.certyfikat_do ? " (do " + dataGodzina(w.certyfikat_do).replace(/, \d\d:\d\d$/, "") + ")" : "";
  return { id: "certificate", label: "Certyfikat", value: certyfikatTekst(w) + until, state: days < 14 ? { level: days < 0 ? "krytyczne" : "uwaga", text: days < 0 ? "Wygasł" : "Wygasa wkrótce" } : null };
}

function sitesCheckNowFact(e) {
  const w = wpisZarzadzania("strony|teraz|" + e.id);
  if (!w.trwa && !w.dane && !w.blad) return null;
  const hint = "Wynik nie zmienia historii dostępności ani alarmów.";
  if (w.trwa) return { id: "check-now", label: "Sprawdzenie teraz", value: "Sprawdzam teraz…" };
  if (w.blad && !w.dane) return { id: "check-now", label: "Sprawdzenie teraz", value: "Nie udało się sprawdzić: " + zKropka(w.blad), state: { level: "uwaga", text: "Błąd" } };
  const d = w.dane;
  const wczesniej = w.blad ? "Nie udało się sprawdzić: " + zKropka(w.blad) + " Poprzedni wynik: " : "";
  const stan = WAGA_STANU_STRONY[d.stan] !== undefined ? d.stan : "nieznany";
  const [level, text] = stanCeluStrony({ stan, krytyczny: stan === "blad" && e.cel.poziom_maks !== "informacja" });
  const parts = [Number.isFinite(d.kod) ? "kod " + d.kod : null, czasOdpowiedziTekst(d), certyfikatTekst(d) ? "certyfikat: " + certyfikatTekst(d) : null,
    sitesRoute({ droga: d.droga, sprawdzajacy: d.sprawdzajacy }), "sprawdzono " + tekstLub(dataGodzina(d.sprawdzono), "przed chwilą")].filter(Boolean);
  return { id: "check-now", label: "Sprawdzenie teraz", value: wczesniej + parts.join(" · ") + (tablica(d.powody).length ? ". " + tablica(d.powody).map(zKropka).join(" ") : ""), state: { level, text }, hint };
}

function sitesStateFacts(e, details) {
  const c = e.cel;
  const w = e.glowny;
  const [level, text] = stanCeluStrony(e);
  return [
    { id: "state", label: "Stan", value: sitesLead(e), state: { level, text } },
    e.stan !== "ok" && w && tablica(w.powody).length ? { id: "reasons", label: "Powód", value: tablica(w.powody).map(zKropka).join(" ") } : null,
    { id: "expected", label: "Oczekiwany stan", value: sitesExpectation(c) },
    { id: "address", label: "Adres", value: c.typ === "poczta" ? c.host + ":" + c.port : c.host, mono: true, copy: true },
    { id: "kind", label: "Rodzaj", value: sitesKind(c) },
    { id: "server", label: "Serwer", value: c.serwer },
    sitesCertificateFact(w),
    { id: "response", label: "Odpowiedź", value: czasOdpowiedziTekst(w) },
    { id: "source", label: "Sprawdzane", value: e.wyniki.length ? e.wyniki.map(sitesRoute).join("; ") : null },
    { id: "checked", label: "Sprawdzono", value: w ? dataGodzina(w.sprawdzono) : null },
    details ? { id: "outages", label: "Przerwy", value: sitesOutageText(sitesOutages(e, details)) } : null,
    c.uwaga ? { id: "note", label: "Uwaga", value: c.uwaga } : null,
    sitesCheckNowFact(e),
  ].filter(Boolean);
}

function sitesAvailabilityFacts(e) {
  const w = e.glowny;
  const availability = w && w.dostepnosc && typeof w.dostepnosc === "object" ? w.dostepnosc : {};
  return [
    { id: "h24", label: "Dostępność, 24 godz.", value: sitesPercent(availability.h24) },
    { id: "d7", label: "Dostępność, 7 dni", value: sitesPercent(availability.d7) },
    { id: "d30", label: "Dostępność, 30 dni", value: sitesPercent(availability.d30) },
  ];
}

/* ----- Działania: „Sprawdź teraz” (odczyt, nie zmienia stanu) i otwarcie witryny ----- */
function sitesCheckNowItem(e) {
  const action = witrynyLinkiAkcjaTeraz(e);
  return { id: "check-now", label: action.wpis.trwa ? "Sprawdzam…" : "Sprawdź teraz", disabled: !!action.powod, reason: action.powod, opis: "Sprawdza tę pozycję od razu. Wynik nie zmienia historii dostępności ani alarmów.", onclick: action.uruchom };
}

function sitesOpenItem(e) {
  const c = e.cel;
  if (c.typ !== "https" || c.rodzaj === "domena") return null;
  const adres = "https://" + c.host + (c.sciezka || "/");
  return { id: "open-site", label: "Otwórz stronę", onclick: () => window.open(adres, "_blank", "noopener,noreferrer") };
}

function sitesRelated(e) {
  return witrynyLinkiCelu(e.cel).map((l) => ({ label: l.label, href: l.href }));
}

/* ----- Lista ----- */
function sitesColumns() {
  return [
    { id: "name", label: "Nazwa", priority: 1, sortable: true, main: true, value: (row) => row.name,
      render: (row) => h("span", { klasa: "platforms-name" }, h("span", { klasa: "platforms-name-main" }, platformsPanelOpener(row.id, row.name)), h("span", { klasa: "platforms-sub" }, row.kind + " · " + row.server + (row.desc ? " · " + row.desc : ""))) },
    { id: "state", label: "Stan", priority: 1, sortable: true, value: (row) => row.rank,
      render: (row) => h("span", { klasa: "platforms-state" }, plakietka(row.level, row.text), row.e.nieaktualny ? h("span", { klasa: "platforms-sub", opis: "Wynik pochodzi sprzed kilku minut: serwer, który sprawdza, nie odpowiada." }, "nieaktualne") : null) },
    { id: "response", label: "Odpowiedź", priority: 3, sortable: true, numeric: true, value: (row) => row.responseMs, render: (row) => sitesDash(czasOdpowiedziTekst(row.e.glowny)) },
    { id: "certificate", label: "Certyfikat", priority: 2, sortable: true, numeric: true, value: (row) => row.certificateDays,
      render: (row) => (row.certificateDays !== null && row.certificateDays < 14 ? plakietka(row.certificateDays < 0 ? "krytyczne" : "uwaga", certyfikatTekst(row.e.glowny)) : sitesDash(certyfikatTekst(row.e.glowny))) },
    { id: "h24", label: "24 godz.", priority: 3, sortable: true, numeric: true, value: (row) => row.h24, render: (row) => sitesDash(sitesPercent(row.h24)) },
    { id: "d7", label: "7 dni", priority: 4, sortable: true, numeric: true, value: (row) => row.d7, render: (row) => sitesDash(sitesPercent(row.d7)) },
  ];
}

function sitesActions(row) {
  const open = sitesOpenItem(row.e);
  return {
    more: [{ id: "open-page", label: "Otwórz jako stronę", href: adresCelu(row.id) }, sitesCheckNowItem(row.e), open].filter(Boolean),
  };
}

function sitesExpandBody(row, details) {
  const outages = sitesOutages(row.e, details);
  return factList({ key: "strony-wiersz-" + row.id, label: "Szczegóły: " + row.name, items: sitesStateFacts(row.e, details).concat(outages.length ? [{ id: "outage-list", label: "Ostatnie przerwy", value: outages.slice(0, 3).map(({ p }) => dataGodzina(p.od) + (p.powod ? " — " + p.powod : "")).join("; ") }] : []) });
}

function sitesTable(rows) {
  return dataTable({
    key: "strony", label: "Strony i usługi firmy", rows, columns: sitesColumns(), rowLabel: (row) => row.name, actions: sitesActions, emptyText: "Brak pozycji w tej grupie.",
    expand: { what: "szczegółów sprawdzania", height: 120, load: (row) => sitesFetchDetails(row.id), render: sitesExpandBody },
  });
}

function sitesDimensions(rows) {
  const present = (list, value) => list.filter(([id]) => rows.some((row) => value(row) === id));
  const servers = Array.from(new Set(rows.map((row) => row.server))).sort();
  const groups = SITES_GROUPS.concat(Array.from(new Set(rows.map((row) => row.group))).filter((g) => !SITES_GROUPS.some(([id]) => id === g)).map((g) => [g, g]));
  return [
    { id: "stan", label: "Stan", value: (row) => row.level, options: present(SITES_STATES, (row) => row.level).map(([value, label]) => ({ value, label })) },
    { id: "grupa", label: "Grupa", value: (row) => row.group, options: present(groups, (row) => row.group).map(([value, label]) => ({ value, label })) },
    servers.length > 1 ? { id: "serwer", label: "Serwer", value: (row) => row.server, options: servers.map((value) => ({ value, label: value })) } : null,
  ].filter(Boolean);
}

function sitesPanel(rows) {
  return detailPanel({
    key: "strony", items: rows, getId: (row) => row.id,
    render: (row) => {
      const details = sitesDetailsResource(row.id);
      const check = witrynyLinkiAkcjaTeraz(row.e);
      return {
        title: row.name, kicker: row.kind + " · " + row.server + (row.desc ? " · " + row.desc : ""), pageHref: adresCelu(row.id),
        actions: [check.powod ? null : { id: "check-now", label: check.wpis.trwa ? "Sprawdzam…" : "Sprawdź teraz", onclick: check.uruchom }, sitesOpenItem(row.e) ? { id: "open-site", label: "Otwórz stronę", onclick: sitesOpenItem(row.e).onclick } : null].filter(Boolean),
        facts: sitesStateFacts(row.e, details.data).concat(sitesAvailabilityFacts(row.e)), related: sitesRelated(row.e),
      };
    },
  });
}

function sitesWarnings() {
  return sekcjeStron().flatMap(({ serwer, sekcja }) => tablica(sekcja.ostrzezenia).filter((t) => typeof t === "string").map((t) => ({ serwer, tekst: t })));
}

export function stronyListaView() {
  const entries = celeStron();
  const verdict = werdyktStron(entries);
  const sum = verdict.sum;
  const rows = sitesSortedRows();
  const last = sekcjeStron().map((x) => ms(x.sekcja.zmierzono)).filter((t) => t !== null).sort((a, b) => b - a)[0];
  let lead;
  if (!entries.length) lead = "Brak danych o stronach i usługach. Sprawdzanie jest wyłączone albo pierwsze sprawdzenie jeszcze trwa.";
  else if (verdict.poziom === "ok") lead = "Wszystkie strony i usługi firmy działają bez zastrzeżeń.";
  else if (verdict.poziom === "krytyczne") lead = "Nie działa: " + sum.niedziala.map((e) => e.cel.nazwa).join(", ") + ".";
  else lead = "Działają, ale wymagają uwagi: " + sum.uwaga.map((e) => e.cel.nazwa).join(", ") + ".";
  const metrics = entries.length ? metricsFacts("strony", "Strony i usługi w skrócie", [
    { etykieta: "Sprawdzono", wartosc: last === undefined ? null : godzina(new Date(last).toISOString(), true) },
    { etykieta: "Pozycji", wartosc: String(sum.razem) },
    { etykieta: "Nie działa", wartosc: String(sum.niedziala.length), stan: sum.niedziala.length ? { level: "krytyczne", text: STATE_LABELS.krytyczne } : null },
    { etykieta: "Wymaga uwagi", wartosc: String(sum.uwaga.length), stan: sum.uwaga.length ? { level: "uwaga", text: STATE_LABELS.uwaga } : null },
    sum.brak.length ? { etykieta: "Bez wyniku", wartosc: String(sum.brak.length), kontekst: sum.brak.map((e) => e.cel.nazwa).join(", ") } : null,
  ], "platforms-metrics") : null;
  const warnings = sitesWarnings();
  const list = rows.length
    ? filterList({
      key: "strony", items: rows, step: SITES_PAGE_STEP, label: "Filtry stron i usług", text: (row) => row.name + " " + row.e.cel.host + " " + row.server + " " + row.kind, dimensions: sitesDimensions(rows),
      emptyText: "Brak pozycji.", render: (visible) => sitesTable(visible),
    })
    : pustyKomunikat("Nie ma jeszcze żadnych wyników sprawdzania.", "info");
  return {
    tytul: "Strony i usługi", kicker: topicLabelOfRoute("sites"), h1: "Strony i usługi", lead, znakWodny: true,
    actions: { more: [{ id: "platforms", label: "Platformy", href: routeAddress("platforms") }, { id: "company-services", label: "Usługi firmy", href: routeAddress("company-services") }] },
    tresc: [
      warnings.length ? h("div", { klasa: "komunikaty", klucz: "ostrzezenia-stron" }, warnings.map((o) => komunikat("uwaga", o.serwer + ": " + o.tekst))) : null,
      metrics,
      section({ key: "strony-lista", title: "Wszystkie pozycje", subtitle: "Problemy na początku, pozycje testowe na końcu. Nazwa pozycji otwiera panel obok listy." }, detailLayout(list, rows.length ? sitesPanel(rows) : null)),
    ],
  };
}

/* ----- Strona jednej pozycji ----- */
function sitesChart(e, details) {
  const w = e.glowny;
  const sz = sitesResultDetails(details, w);
  const series = sz ? tablica(sz.szereg) : [];
  const cycle = liczbaLub(pobierz(sekcjeStron().find((x) => x.serwer === (w && w.sprawdzajacy)), "sekcja", "co_ile_s"), 120);
  const end = w ? ms(w.sprawdzono) : null;
  if (!(series.length > 1 && end !== null)) return pustyKomunikat("Za mało sprawdzeń, żeby narysować wykres.", "info");
  const times = series.map((_, i) => new Date(end - (series.length - 1 - i) * cycle * 1000).toISOString());
  const values = series.map((v) => (Number.isFinite(v) ? v : null));
  const finite = values.filter((v) => v !== null);
  return wykres({
    klucz: "strony|" + e.id, tytul: "Czas odpowiedzi", nazwaWartosci: "czas odpowiedzi", czasy: times, serie: [{ nazwa: "Czas odpowiedzi", wartosci: values }],
    maks: ladnyMaks((finite.length ? Math.max(...finite) : 0) * 1.15, 200, 100), format: (v) => (Number.isFinite(v) ? liczba(v, 0) + " ms" : null),
    awarie: values.map((v) => v === null), opisBraku: "brak odpowiedzi", okres: "w ostatnich sprawdzeniach", opis: "Czas odpowiedzi w ostatnich sprawdzeniach. Czerwona kreska to sprawdzenie bez odpowiedzi.",
  });
}

function sitesChecksTable(e) {
  const c = e.cel;
  const rows = e.wyniki.slice().sort((a, b) => (a.droga === b.droga ? 0 : (a.droga === "zewnatrz" ? -1 : 1))).map((x) => {
    const d = x.dostepnosc && typeof x.dostepnosc === "object" ? x.dostepnosc : {};
    const [level, text] = stanCeluStrony({ stan: WAGA_STANU_STRONY[x.stan] !== undefined ? x.stan : "nieznany", krytyczny: x.stan === "blad" && c.poziom_maks !== "informacja" });
    return { id: x.droga + "-" + x.sprawdzajacy, x, level, text, from: sitesRoute(x), d };
  });
  return dataTable({
    key: "strony-sprawdzenia", label: "Sprawdzenia strony", rows, rowLabel: (row) => row.from, emptyText: "Brak wyników sprawdzenia.",
    columns: [
      { id: "from", label: "Skąd", priority: 1, main: true, value: (row) => row.from, render: (row) => h("span", { klasa: "platforms-name" }, row.from, row.x.nieaktualny ? h("span", { klasa: "platforms-sub" }, "nieaktualne") : null) },
      { id: "state", label: "Stan", priority: 1, value: (row) => row.text, render: (row) => plakietka(row.level, row.text) },
      { id: "code", label: "Kod", priority: 2, numeric: true, value: (row) => (Number.isFinite(row.x.kod) ? String(row.x.kod) : null) },
      { id: "response", label: "Odpowiedź", priority: 2, numeric: true, value: (row) => czasOdpowiedziTekst(row.x) },
      { id: "checked", label: "Sprawdzono", priority: 3, value: (row) => dataGodzina(row.x.sprawdzono) },
      { id: "h24", label: "24 godz.", priority: 3, numeric: true, value: (row) => sitesPercent(row.d.h24) },
      { id: "d7", label: "7 dni", priority: 4, numeric: true, value: (row) => sitesPercent(row.d.d7) },
      { id: "d30", label: "30 dni", priority: 4, numeric: true, value: (row) => sitesPercent(row.d.d30) },
    ],
  });
}

function sitesOutagesTable(e, details) {
  const outages = sitesOutages(e, details);
  if (!outages.length) return pustyKomunikat("Nie było żadnej przerwy w ostatnich 30 dniach.");
  const rows = outages.map(({ p, x }, i) => {
    const from = ms(p.od);
    const until = ms(p.do);
    return { id: "przerwa-" + i, from: dataGodzina(p.od), until: until === null ? null : dataGodzina(p.do), ongoing: until === null, duration: from === null ? null : wiek(((until === null ? Date.now() : until) - from) / 1000), reason: p.powod || null, via: x.droga === "zewnatrz" ? "z zewnątrz" : "z własnego serwera" };
  });
  return dataTable({
    key: "strony-przerwy", label: "Przerwy w działaniu", rows, rowLabel: (row) => "Przerwa od " + row.from,
    columns: [
      { id: "from", label: "Początek", priority: 1, main: true, value: (row) => row.from },
      { id: "until", label: "Koniec", priority: 1, value: (row) => row.until, render: (row) => (row.ongoing ? plakietka("krytyczne", "Trwa") : row.until) },
      { id: "duration", label: "Czas trwania", priority: 2, numeric: true, value: (row) => row.duration },
      { id: "reason", label: "Powód", priority: 2, value: (row) => row.reason },
      { id: "via", label: "Sprawdzane", priority: 3, value: (row) => row.via },
    ],
  });
}

function sitesMissing() {
  return {
    tytul: "Nie ma takiej pozycji", okruszek: "Nie ma takiej pozycji", kicker: "Błąd adresu", h1: "Nie ma takiej pozycji", lead: "Ta strona ani usługa nie jest już sprawdzana. Mogła zniknąć z konfiguracji serwera.",
    actions: { main: { id: "sites", label: "Strony i usługi", href: adresStron() } }, tresc: [],
  };
}

export function stronyCelView(t) {
  const e = celeStron().find((x) => x.id === t.id);
  if (!e) return sitesMissing();
  const c = e.cel;
  const [level, text] = stanCeluStrony(e);
  const details = sitesDetailsResource(e.id);
  const check = witrynyLinkiAkcjaTeraz(e);
  const open = sitesOpenItem(e);
  const more = [open, ...witrynyLinkiCelu(c).map((l) => ({ id: l.id, label: l.label, href: l.href }))].filter(Boolean);
  return {
    tytul: c.nazwa, kicker: topicLabelOfRoute("site"), h1: c.nazwa, h1Dlugi: c.nazwa.length > 28, plakietka: plakietka(level, text), lead: sitesLead(e),
    refresh: () => details.reload(),
    actions: { main: { id: "check-now", label: check.wpis.trwa ? "Sprawdzam…" : "Sprawdź teraz", disabled: !!check.powod, opis: check.powod ? "Niedostępne: " + check.powod : "Sprawdza tę pozycję od razu. Wynik nie zmienia historii dostępności ani alarmów.", onclick: check.uruchom }, more },
    tresc: [
      metricsFacts("strona-" + e.id, "Dostępność i odpowiedź", [
        { etykieta: "Dostępność, 24 godz.", wartosc: sitesAvailabilityFacts(e)[0].value }, { etykieta: "Dostępność, 7 dni", wartosc: sitesAvailabilityFacts(e)[1].value },
        { etykieta: "Dostępność, 30 dni", wartosc: sitesAvailabilityFacts(e)[2].value }, { etykieta: "Czas odpowiedzi", wartosc: czasOdpowiedziTekst(e.glowny) },
      ], "platforms-metrics"),
      section({ key: "strona-stan", title: "Stan" }, factList({ key: "strona-" + e.id, label: "Stan pozycji " + c.nazwa, items: sitesStateFacts(e, details.data) })),
      section({ key: "strona-wykres", title: "Czas odpowiedzi" }, resourceView(details, { key: "strona-wykres", what: "wykresu i przerw", emptyWhat: "szczegółów", height: 160, render: (data) => sitesChart(e, data) })),
      section({ key: "strona-sprawdzenia", title: "Sprawdzenia" }, sitesChecksTable(e)),
      section({ key: "strona-przerwy", title: "Przerwy z ostatnich 30 dni" }, resourceView(details, { key: "strona-przerwy", what: "przerw", emptyWhat: "przerw", height: 120, render: (data) => sitesOutagesTable(e, data) })),
    ],
  };
}
