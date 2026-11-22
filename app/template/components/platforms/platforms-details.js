// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { h } from "../../common/dom-tree.js";
import { bajty, dataGodzina, ilosc, liczba, mnoga, procent, tablica, tekstLub } from "../../common/formatting.js";
import { czasZWiekiem } from "../../common/elements-config.js";
import { resourceFreshness } from "../../common/resource-model.js";
import { topicLabelOfRoute } from "../../common/route-registry.js";
import { section } from "../section/section.js";
import { resourceView } from "../resource-state/resource-state.js";
import { factList } from "../fact-list/fact-list.js";
import { dataTable } from "../data-table/data-table.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { metricsFacts } from "../visits/visits-resources.js";
import {
  serverItemAddress, listAddress, platformAddress, companyServicesAddress, platformLinks, PLATFORM_TABS, DATABASE_KINDS, ratingComponents, shortCommit, platformState,
} from "./platforms-model.js";
import { platformResource, platformDetailPath } from "./platforms-data.js";
import { UNIT_STATE_LABELS, CONTAINER_STATE_LABELS, certificateText, ratingBadge } from "./platforms-elements.js";

/* ---------- Platforma (#/platformy/:id): jeden widok łączący dane Diagnostic o platformie, karty w adresie (?karta=) ----------
   Metryki u góry to `fact-list`, każda karta składa się z sekcji z `data-table` (sortowanie po nagłówku, „Szczegóły” prowadzą do elementu na serwerze); odczyt to `Resource`. */
const MESSAGE_LEVELS = { critical: "krytyczne", warning: "uwaga", unknown: "info" };
const IMPORTANCE_LABELS = { system: "System", projekt: "Projekt", narzedzie: "Narzędzie" };
const DATABASE_SOURCES = { jednostka: "Usługa", kontener: "Kontener", zewnetrzna: "Zewnętrzna" };
const ALARM_LEVELS = { krytyczny: ["krytyczne", "Krytyczny"], ostrzezenie: ["uwaga", "Ostrzeżenie"], informacja: ["info", "Informacja"] };

function availabilityText(x) {
  return Number.isFinite(x) ? procent(x, x === 100 ? 0 : 2) : null;
}

function blank(x) {
  return x === null || x === undefined || x === "" ? "—" : x;
}

function twoLines(main, sub, mono) {
  return h("span", { klasa: "platforms-name" }, h("span", { klasa: "platforms-name-main" }, main), sub ? h("span", { klasa: ["platforms-sub", mono && "mono"] }, sub) : null);
}

function detailsAction(address, label) {
  return { main: { label: label || "Szczegóły", icon: "arrow", href: address, rowClick: true, navigation: true } };
}

/* ---------- Przegląd ---------- */
function ratingSection(p) {
  const rows = ratingComponents(p).map((s) => ({ id: s.id, s }));
  return section({ key: "platforma-ocena", title: "Ocena stanu", subtitle: "Stan platformy to najgorszy stan jej składników." },
    dataTable({
      key: "platforma-ocena", label: "Ocena składników platformy", rows, rowLabel: (r) => r.s.etykieta, emptyText: "Brak składników.",
      columns: [
        { id: "component", label: "Składnik", priority: 1, main: true, value: (r) => r.s.etykieta, render: (r) => twoLines(r.s.etykieta, r.s.opis) },
        { id: "rating", label: "Stan", priority: 1, value: (r) => r.s.poziom, render: (r) => ratingBadge(r.s.poziom) },
        { id: "details", label: "Szczegóły", priority: 2, value: (r) => r.s.tekst },
      ],
    }));
}

function versionSection(d, p) {
  const wydania = tablica(d.wydania);
  const items = p.wersja ? [
    { id: "release", label: "Wersja produkcji", value: p.wersja.wydanie, tooltip: "Wydanie na produkcji według rejestru wydań projektu." }, { id: "commit", label: "Commit", value: shortCommit(p.wersja.commit), mono: true },
    { id: "built", label: "Ostatnie wydanie", value: p.wersja.zbudowano ? czasZWiekiem(p.wersja.zbudowano) : null, tooltip: "Kiedy zbudowano najnowsze z wydań platformy." },
    { id: "programs", label: "Programy wydań", value: p.wersja.liczba_programow > 1 ? String(p.wersja.liczba_programow) : null, tooltip: "Platforma ma kilka programów wydawanych osobno." },
  ] : null;
  return section({ key: "platforma-wersja", title: "Wersja produkcji", subtitle: wydania.length ? ilosc(wydania.length, "wydanie w rejestrze", "wydania w rejestrze", "wydań w rejestrze") : null },
    items ? factList({ key: "platforma-wersja", label: "Wersja produkcji", items }) : pustyKomunikat("Rejestr wydań tej platformy nie jest dostępny: serwer nie podaje wydań (inny układ projektu albo starsza wersja programu).", "info"));
}

function relatedSection(links) {
  const linki = [
    links.project ? ["Projekt", links.project, "project"] : null, links.browser ? ["Przeglądarka", links.browser, "browser"] : null,
    links.visits ? ["Odwiedziny platformy", links.visits, "visits"] : null, ["Strony i usługi", "#/strony", "sites"], ["Usługi firmy", companyServicesAddress(), "company-services"],
  ].filter(Boolean);
  return section({ key: "platforma-powiazane", title: "Powiązane widoki" }, h("ul", { klasa: "platforms-links", "data-powiazane": "", klucz: "platform|linki" }, linki.map((l) => h("li", { klucz: "platform|link|" + l[2] }, linkStrzalka(l[0], l[1])))));
}

function overviewContent(d, p, links) {
  const powody = tablica(p.powody);
  return [
    powody.length ? h("div", { klasa: "komunikaty", klucz: "platform|powody" }, powody.map((r) => komunikat(MESSAGE_LEVELS[r.poziom] || "info", r.tekst))) : pustyKomunikat("Wszystkie składniki platformy działają.", "ok"),
    ratingSection(p), versionSection(d, p), relatedSection(links),
  ];
}

/* ---------- Dostępność i certyfikaty ---------- */
function addressRow(s) {
  const stan = s.ocena === "ok" ? ["ok", "Działa"] : (s.ocena === "warning" ? ["uwaga", "Wymaga uwagi"] : (s.ocena === "critical" ? ["krytyczne", "Nie działa"] : ["neutralna", "Brak wyniku"]));
  const d = s.dostepnosc || {};
  return { id: s.id, s, level: stan[0], text: stan[1], h24: d.h24, d7: d.d7, d30: d.d30 };
}

function availabilityContent(d) {
  const strony = tablica(d.strony).map(addressRow);
  const certyfikaty = tablica(d.certyfikaty).map((c) => ({ id: c.host + "|" + c.do, c }));
  return [
    section({ key: "platforma-adresy", title: "Adresy i dostępność", subtitle: ilosc(strony.length, "adres", "adresy", "adresów") + " sprawdzane z zewnątrz; testowe na końcu listy." },
      strony.length ? dataTable({
        key: "platforma-adresy", label: "Adresy platformy", rows: strony, rowLabel: (r) => r.s.nazwa, emptyText: "Brak adresów.", actions: (r) => detailsAction("#/strony/" + encodeURIComponent(r.id), "Monitoring"),
        columns: [
          { id: "address", label: "Adres", priority: 1, main: true, sortable: true, value: (r) => r.s.nazwa, render: (r) => twoLines(r.s.nazwa, tekstLub(r.s.serwer, "—") + (r.s.testowy ? " · testowy" : "")) },
          { id: "state", label: "Stan", priority: 1, value: (r) => r.level, render: (r) => h("span", { klasa: "platforms-state" }, plakietka(r.level, r.text), r.s.nieaktualny ? h("span", { klasa: "platforms-sub" }, "nieaktualne") : null, tablica(r.s.powody)[0] ? h("span", { klasa: "platforms-sub" }, r.s.powody[0]) : null) },
          { id: "code", label: "Kod", priority: 3, numeric: true, value: (r) => (Number.isFinite(r.s.kod) ? r.s.kod : null), render: (r) => blank(Number.isFinite(r.s.kod) ? String(r.s.kod) : null) },
          { id: "response", label: "Odpowiedź", priority: 2, numeric: true, sortable: true, value: (r) => (Number.isFinite(r.s.czas_ms) ? r.s.czas_ms : null), render: (r) => blank(Number.isFinite(r.s.czas_ms) ? liczba(r.s.czas_ms, 0) + " ms" : null) },
          { id: "certificate", label: "Certyfikat", priority: 2, numeric: true, sortable: true, value: (r) => (Number.isFinite(r.s.certyfikat_dni) ? r.s.certyfikat_dni : null),
            render: (r) => (r.s.certyfikat_dni === null || r.s.certyfikat_dni === undefined ? "—" : (r.s.certyfikat_ocena === "ok" ? certificateText(r.s.certyfikat_dni) : plakietka(r.s.certyfikat_ocena === "critical" ? "krytyczne" : "uwaga", certificateText(r.s.certyfikat_dni), "Certyfikat wygasa wkrótce."))) },
          { id: "dns", label: "DNS", priority: 4, value: (r) => r.s.dns_zgodny, render: (r) => (r.s.dns_zgodny === null || r.s.dns_zgodny === undefined ? "—" : (r.s.dns_zgodny ? "zgodny" : "niezgodny")) },
          { id: "h24", label: "24 godz.", priority: 3, numeric: true, sortable: true, value: (r) => r.h24, render: (r) => blank(availabilityText(r.h24)) },
          { id: "d7", label: "7 dni", priority: 3, numeric: true, sortable: true, value: (r) => r.d7, render: (r) => blank(availabilityText(r.d7)) },
          { id: "d30", label: "30 dni", priority: 4, numeric: true, sortable: true, value: (r) => r.d30, render: (r) => blank(availabilityText(r.d30)) },
          { id: "checks", label: "Sprawdza", priority: 4, value: (r) => r.s.sprawdzajacy, render: (r) => blank(r.s.sprawdzajacy ? r.s.sprawdzajacy + (r.s.droga === "zewnatrz" ? " (z zewnątrz)" : " (lokalnie)") : null) },
        ],
      }) : pustyKomunikat("Ta platforma nie ma adresów sprawdzanych z zewnątrz.", "info")),
    section({ key: "platforma-certyfikaty", title: "Certyfikaty TLS", subtitle: "Najbliższe wygaśnięcia; ostrzeżenie i stan krytyczny według progów w ustawieniach." },
      certyfikaty.length ? dataTable({
        key: "platforma-certyfikaty", label: "Certyfikaty platformy", rows: certyfikaty, rowLabel: (r) => r.c.host, emptyText: "Brak certyfikatów.",
        columns: [
          { id: "cert-host", label: "Nazwa", priority: 1, main: true, technical: true, sortable: true, value: (r) => r.c.host },
          { id: "cert-days", label: "Dni do końca", priority: 1, numeric: true, sortable: true, value: (r) => r.c.dni, render: (r) => blank(certificateText(r.c.dni)) },
          { id: "cert-until", label: "Ważny do", priority: 2, value: (r) => r.c.do, render: (r) => blank(r.c.do ? dataGodzina(r.c.do) : null) },
          { id: "cert-rating", label: "Ocena", priority: 2, value: (r) => r.c.ocena, render: (r) => ratingBadge(r.c.ocena === "ok" ? "ok" : r.c.ocena, r.c.ocena === "ok" ? "W normie" : null) },
        ],
      }) : pustyKomunikat("Brak odczytanych certyfikatów.", "info")),
  ];
}

/* ---------- Usługi i kontenery ---------- */
function componentsContent(d, p) {
  const uslugi = tablica(d.uslugi).map((u) => ({ id: u.serwer + "|" + u.jednostka, u }));
  const kontenery = tablica(d.kontenery).map((k) => ({ id: k.serwer + "|" + k.nazwa, k }));
  return [
    section({ key: "platforma-uslugi", title: "Usługi systemd", subtitle: ilosc(uslugi.length, "usługa", "usługi", "usług") + " na " + ilosc(tablica(p.serwery).length, "serwerze", "serwerach", "serwerach") + "; zatrzymane celowo są obojętne dla oceny." },
      uslugi.length ? dataTable({
        key: "platforma-uslugi", label: "Usługi platformy", rows: uslugi, rowLabel: (r) => r.u.jednostka, emptyText: "Brak usług.", actions: (r) => detailsAction(serverItemAddress(r.u.serwer, "uslugi", r.u.jednostka)),
        columns: [
          { id: "unit", label: "Usługa", priority: 1, main: true, sortable: true, value: (r) => r.u.jednostka, render: (r) => twoLines(r.u.jednostka, r.u.opis) },
          { id: "unit-server", label: "Serwer", priority: 2, sortable: true, value: (r) => r.u.serwer },
          { id: "unit-state", label: "Stan", priority: 1, sortable: true, value: (r) => r.u.ocena,
            render: (r) => h("span", { klasa: "platforms-state" }, ratingBadge(r.u.ocena, r.u.ocena === "neutral" && r.u.stan === "zatrzymana" ? "Zatrzymana celowo" : (UNIT_STATE_LABELS[r.u.stan] || tekstLub(r.u.stan, "Brak danych")),
              r.u.ocena === "neutral" ? "Usługa jest zatrzymana celowo (nie powinna działać), więc nie wpływa na ocenę platformy." : null), r.u.uwaga ? h("span", { klasa: "platforms-sub" }, r.u.uwaga) : null) },
          { id: "unit-since", label: "Od", priority: 3, sortable: true, value: (r) => r.u.od, render: (r) => blank(r.u.od ? dataGodzina(r.u.od) : null) },
          { id: "unit-restarts", label: "Restarty", priority: 4, numeric: true, sortable: true, value: (r) => (Number.isFinite(r.u.restarty) ? r.u.restarty : null), render: (r) => blank(Number.isFinite(r.u.restarty) ? String(r.u.restarty) : null) },
          { id: "unit-memory", label: "Pamięć", priority: 3, numeric: true, sortable: true, value: (r) => (Number.isFinite(r.u.pamiec_b) ? r.u.pamiec_b : null), render: (r) => blank(Number.isFinite(r.u.pamiec_b) ? bajty(r.u.pamiec_b) : null) },
          { id: "unit-importance", label: "Ważność", priority: 4, value: (r) => r.u.waznosc, render: (r) => blank(IMPORTANCE_LABELS[r.u.waznosc]) },
        ],
      }) : pustyKomunikat("Nie wykryto usług systemd tej platformy.", "info")),
    section({ key: "platforma-kontenery", title: "Kontenery", subtitle: ilosc(kontenery.length, "kontener", "kontenery", "kontenerów") },
      kontenery.length ? dataTable({
        key: "platforma-kontenery", label: "Kontenery platformy", rows: kontenery, rowLabel: (r) => r.k.nazwa, emptyText: "Brak kontenerów.", actions: (r) => detailsAction(serverItemAddress(r.k.serwer, "kontenery", r.k.nazwa)),
        columns: [
          { id: "container", label: "Kontener", priority: 1, main: true, sortable: true, value: (r) => r.k.nazwa },
          { id: "container-server", label: "Serwer", priority: 2, sortable: true, value: (r) => r.k.serwer },
          { id: "container-state", label: "Stan", priority: 1, sortable: true, value: (r) => r.k.ocena, render: (r) => ratingBadge(r.k.ocena, (CONTAINER_STATE_LABELS[r.k.stan] || tekstLub(r.k.stan, "Brak danych")) + (r.k.zdrowie === "chory" ? ", chory" : "")) },
          { id: "container-image", label: "Obraz", priority: 3, technical: true, value: (r) => r.k.obraz, render: (r) => (r.k.obraz ? h("span", { klasa: "platforms-sub mono" }, r.k.obraz) : "—") },
          { id: "container-since", label: "Od", priority: 3, sortable: true, value: (r) => r.k.od, render: (r) => blank(r.k.od ? dataGodzina(r.k.od) : null) },
          { id: "container-memory", label: "Pamięć", priority: 3, numeric: true, sortable: true, value: (r) => (Number.isFinite(r.k.pamiec_b) ? r.k.pamiec_b : null), render: (r) => blank(Number.isFinite(r.k.pamiec_b) ? bajty(r.k.pamiec_b) : null) },
        ],
      }) : pustyKomunikat("Ta platforma nie ma kontenerów.", "info")),
  ];
}

/* ---------- Bazy danych ---------- */
function databaseSize(b) {
  if (!Number.isFinite(b.rozmiar_b)) return twoLines("—", tekstLub(b.rozmiar_powod, "Rozmiar nieznany."));
  return b.niepelny ? twoLines(bajty(b.rozmiar_b) + "+", "pomiar niepełny") : bajty(b.rozmiar_b);
}

function databasesContent(d) {
  const bazy = tablica(d.bazy).map((b) => ({ id: b.id + "|" + tekstLub(b.serwer, "-"), b }));
  return [section({ key: "platforma-bazy", title: "Bazy danych", subtitle: "Stan usługi albo kontenera i rozmiar katalogu danych (tylko odczyt metadanych plików; program nie loguje się do baz)." },
    bazy.length ? dataTable({
      key: "platforma-bazy", label: "Bazy danych platformy", rows: bazy, rowLabel: (r) => r.b.nazwa, emptyText: "Brak baz.",
      columns: [
        { id: "db", label: "Baza", priority: 1, main: true, sortable: true, value: (r) => r.b.nazwa, render: (r) => twoLines(r.b.nazwa, r.b.nazwa_zrodla, true) },
        { id: "db-kind", label: "Rodzaj", priority: 2, sortable: true, value: (r) => DATABASE_KINDS[r.b.rodzaj] || DATABASE_KINDS.other, render: (r) => DATABASE_KINDS[r.b.rodzaj] || DATABASE_KINDS.other },
        { id: "db-server", label: "Serwer", priority: 3, sortable: true, value: (r) => r.b.serwer, render: (r) => blank(r.b.serwer) },
        { id: "db-state", label: "Stan", priority: 1, sortable: true, value: (r) => r.b.ocena,
          render: (r) => h("span", { klasa: "platforms-state" }, ratingBadge(r.b.ocena, r.b.stan ? (UNIT_STATE_LABELS[r.b.stan] || CONTAINER_STATE_LABELS[r.b.stan] || r.b.stan) : null), r.b.powod ? h("span", { klasa: "platforms-sub" }, r.b.powod) : null) },
        { id: "db-size", label: "Rozmiar", priority: 2, numeric: true, sortable: true, value: (r) => (Number.isFinite(r.b.rozmiar_b) ? r.b.rozmiar_b : null), render: (r) => databaseSize(r.b) },
        { id: "db-measured", label: "Zmierzono", priority: 4, value: (r) => r.b.zmierzono, render: (r) => blank(r.b.zmierzono ? czasZWiekiem(r.b.zmierzono) : null) },
        { id: "db-source", label: "Źródło", priority: 4, value: (r) => r.b.zrodlo, render: (r) => blank(DATABASE_SOURCES[r.b.zrodlo]) },
      ],
    }) : pustyKomunikat("Nie wykryto baz danych tej platformy.", "info"))];
}

/* ---------- Wydania i alarmy ---------- */
function releasesContent(d) {
  const wydania = tablica(d.wydania).map((w) => ({ id: [w.serwer, w.projekt || w.platforma, w.program].join("|"), w }));
  return [section({ key: "platforma-wydania", title: "Rejestr wydań", subtitle: "Wydanie na produkcji (dowiązanie current) i liczba wydań w katalogu projektu." },
    wydania.length ? dataTable({
      key: "platforma-wydania", label: "Wydania platformy", rows: wydania, rowLabel: (r) => tekstLub(r.w.projekt, "program"), emptyText: "Brak wydań.",
      columns: [
        { id: "release-project", label: "Projekt", priority: 1, main: true, sortable: true, value: (r) => tekstLub(r.w.projekt, "program"), render: (r) => twoLines(tekstLub(r.w.projekt, "program"), r.w.program) },
        { id: "release-server", label: "Serwer", priority: 2, sortable: true, value: (r) => r.w.serwer },
        { id: "release", label: "Wydanie", priority: 1, sortable: true, value: (r) => r.w.wydanie, render: (r) => twoLines(r.w.wydanie, r.w.zrodlo === "plik-wersji" ? "z pliku wersji" : null, true) },
        { id: "release-commit", label: "Commit", priority: 3, technical: true, value: (r) => r.w.commit, render: (r) => blank(shortCommit(r.w.commit)) },
        { id: "release-built", label: "Zbudowano", priority: 2, sortable: true, value: (r) => r.w.zbudowano, render: (r) => blank(r.w.zbudowano ? czasZWiekiem(r.w.zbudowano) : null) },
        { id: "release-count", label: "Wydań", priority: 4, numeric: true, sortable: true, value: (r) => (Number.isFinite(r.w.liczba_wydan) ? r.w.liczba_wydan : null), render: (r) => blank(Number.isFinite(r.w.liczba_wydan) ? String(r.w.liczba_wydan) : null) },
      ],
    }) : pustyKomunikat("Rejestr wydań tej platformy nie jest dostępny: serwer nie podaje wydań (inny układ projektu albo starsza wersja programu).", "info"))];
}

function alarmsContent(d) {
  const alarmy = tablica(d.alarmy).map((a) => ({ id: a.serwer + "|" + a.id, a }));
  return [section({ key: "platforma-alarmy", title: "Alarmy platformy", subtitle: "Alarmy usług, kontenerów, adresów i zadań należących do platformy." },
    alarmy.length ? dataTable({
      key: "platforma-alarmy", label: "Alarmy platformy", rows: alarmy, rowLabel: (r) => r.a.tekst, emptyText: "Brak alarmów.", actions: (r) => detailsAction(serverItemAddress(r.a.serwer, "alarmy", r.a.id)),
      columns: [
        { id: "alarm-level", label: "Poziom", priority: 1, sortable: true, value: (r) => (ALARM_LEVELS[r.a.poziom] || ["neutralna", "Brak"])[1], render: (r) => { const p = ALARM_LEVELS[r.a.poziom] || ["neutralna", "Brak"]; return plakietka(p[0], p[1]); } },
        { id: "alarm", label: "Alarm", priority: 1, main: true, value: (r) => r.a.tekst },
        { id: "alarm-server", label: "Serwer", priority: 2, sortable: true, value: (r) => r.a.serwer },
        { id: "alarm-since", label: "Od", priority: 3, sortable: true, value: (r) => r.a.od, render: (r) => blank(r.a.od ? czasZWiekiem(r.a.od) : null) },
      ],
    }) : pustyKomunikat("Żaden alarm nie dotyczy tej platformy.", "ok"))];
}

function tabsFor(p, d, aktywna) {
  const licznik = { dostepnosc: tablica(d.strony).length, skladniki: tablica(d.uslugi).length + tablica(d.kontenery).length, bazy: tablica(d.bazy).length, wydania: tablica(d.wydania).length, alarmy: tablica(d.alarmy).length };
  return { label: "Karty platformy " + p.nazwa, active: aktywna, items: PLATFORM_TABS.map((k) => ({ id: k.id, label: k.etykieta, address: platformAddress(p.id, k.id), count: licznik[k.id] === undefined ? null : licznik[k.id] })) };
}

function platformStatistics(p) {
  const dwa = (a, b) => (b ? a + " z " + b : "—");
  return [
    { etykieta: "Adresy", wartosc: dwa(p.strony.ok, p.strony.razem), opis: "Adresy platformy odpowiadające z zewnątrz z liczby sprawdzanych (bez testowych)." },
    { etykieta: "Usługi", wartosc: dwa(p.uslugi.dziala, p.uslugi.razem), opis: "Usługi systemd, które działają, z liczby usług, które powinny działać." },
    { etykieta: "Kontenery", wartosc: dwa(p.kontenery.dziala, p.kontenery.razem), opis: "Kontenery, które działają, z liczby kontenerów, które powinny działać." },
    { etykieta: "Bazy", wartosc: dwa(p.bazy.ok, p.bazy.razem), kontekst: p.bazy.rozmiar_b !== null ? bajty(p.bazy.rozmiar_b) + (p.bazy.rozmiar_niepelny ? "+" : "") : null, opis: "Bazy w dobrym stanie z liczby baz i ich łączny rozmiar." },
    { etykieta: "Certyfikat", wartosc: p.certyfikat ? certificateText(p.certyfikat.min_dni) : "—", kontekst: p.certyfikat ? p.certyfikat.host : null, opis: "Najbliższe wygaśnięcie certyfikatu TLS adresów platformy." },
    { etykieta: "Alarmy", wartosc: String(p.alarmy.krytyczny + p.alarmy.ostrzezenie), kontekst: p.alarmy.krytyczny ? p.alarmy.krytyczny + " " + mnoga(p.alarmy.krytyczny, "krytyczny", "krytyczne", "krytycznych") : null,
      opis: "Trwające alarmy krytyczne i ostrzegawcze dotyczące platformy." },
  ];
}

export function platformDetailsView(t) {
  const id = t.id;
  const resource = platformResource("szczegoly|" + id, platformDetailPath(id));
  const naglowek = {
    tytul: id, okruszek: id, kicker: topicLabelOfRoute("platform"), h1: id, lead: "Jeden widok platformy: dostępność, usługi na obu serwerach, kontenery, bazy, certyfikaty, wersja produkcji i alarmy.",
    refresh: () => resource.reload(), freshness: resourceFreshness(resource), tabs: false,
  };
  if (!resource.data) {
    if (resource.state === "error" && resource.error && resource.error.code === "nie-ma") {
      return Object.assign(naglowek, { tytul: "Nie ma takiej platformy", okruszek: "Nie ma takiej platformy", kicker: "Błąd adresu", h1: "Nie ma takiej platformy",
        lead: "Platforma „" + id + "” nie istnieje albo jest ukryta w ustawieniach (platforms.disabled).", actions: { main: { id: "platforms", label: "Platformy", href: listAddress() } }, tresc: [] });
    }
    return Object.assign(naglowek, { actions: { more: [{ id: "platforms", label: "Platformy", href: listAddress() }] }, tresc: [resourceView(resource, { key: "platforma", what: "platformy", emptyWhat: "danych platformy", height: 240, render: () => null })] });
  }
  const d = resource.data;
  const p = d.platforma;
  const stan = platformState(p.stan);
  const links = platformLinks(p);
  const parametry = t.parametry || {};
  const karta = PLATFORM_TABS.some((k) => k.id === parametry.karta) ? parametry.karta : "przeglad";
  const wiecej = [
    links.browser ? { id: "browser", label: "Przeglądarka", href: links.browser, opis: "Otwiera szybki podgląd produkcji projektu platformy w przeglądarce programu." } : null,
    links.visits ? { id: "visits", label: "Odwiedziny platformy", href: links.visits, opis: "Otwiera statystyki odwiedzin witryny platformy." } : null,
    { id: "platforms", label: "Platformy", href: listAddress(), opis: "Wraca do listy platform." },
    { id: "sites", label: "Strony i usługi", href: "#/strony", opis: "Otwiera listę wszystkich stron i usług firmy." },
  ].filter(Boolean);
  const tresc = { przeglad: () => overviewContent(d, p, links), dostepnosc: () => availabilityContent(d), skladniki: () => componentsContent(d, p), bazy: () => databasesContent(d), wydania: () => releasesContent(d), alarmy: () => alarmsContent(d) }[karta]();
  const nieosiagalne = tablica(d.serwery).filter((s) => !s.osiagalny && !s.wylaczony && tablica(p.serwery).includes(s.serwer));
  return Object.assign(naglowek, {
    tytul: p.nazwa, okruszek: p.nazwa, h1: p.nazwa, h1Dlugi: p.nazwa.length > 28, plakietka: plakietka(stan.poziom, stan.tekst, stan.opis), lead: p.opis,
    actions: { main: links.project ? { id: "project", label: "Projekt", href: links.project, opis: "Otwiera widok projektu tej platformy." } : null, more: wiecej },
    tabs: tabsFor(p, d, karta),
    tresc: [
      resource.state === "error" ? resourceView(resource, { key: "platforma", what: "platformy", height: 80, render: () => null }) : null,
      nieosiagalne.length ? komunikat("info", "Serwer " + nieosiagalne.map((s) => s.serwer).join(", ") + " nie odpowiada, więc dane tej platformy są niepełne.") : null,
      metricsFacts("platforma-" + p.id, "Platforma w skrócie", platformStatistics(p).concat([{ etykieta: "Serwery", wartosc: tablica(p.serwery).join(", ") || null }, d.wygenerowano ? { etykieta: "Odczyt", wartosc: czasZWiekiem(d.wygenerowano) } : null]), "platforms-metrics"),
      h("div", { klasa: "platforms-tab-content", "data-karta-tresc": karta, klucz: "platform|karta|" + karta }, tresc),
    ],
  });
}
