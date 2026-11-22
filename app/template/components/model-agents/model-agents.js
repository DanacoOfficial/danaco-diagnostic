// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { dataGodzina, ilosc, liczba, procent, tablica, tekstLub, wiek } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { plakietka } from "../badge/badge.js";
import { section } from "../section/section.js";
import { factList } from "../fact-list/fact-list.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { dataTable } from "../data-table/data-table.js";
import { daneAgentow } from "./model-agents-loading.js";
import { areaListEntryResource, areaExpand, areaKey, areaList, areaOptions, areaRank, areaSection, areaStateOptions, areaSummary, areaToken } from "../services/area-list.js";

/* ---------- Agenci i konta modelu (nadzór): podagenci w tle (lista z filtrami, problemy najpierw), konta modelu, sesje miejsc i zakresy systemd, historia uruchomień.
   Widok tylko do odczytu, więc bez zaznaczania i działań. Przedrostek klas „agenci-modelu-”. ---------- */
const MAKS_HISTORII_NA_EKRANIE = 60;

const STANY_AGENTA = {
  pracuje: { poziom: "ok", tekst: "Pracuje", opis: "Proces podagenta działa." },
  "bez-procesu": { poziom: "krytyczne", tekst: "Bez procesu", opis: "Stan mówi „pracuje”, ale procesu o zapisanym PID nie ma: podagent zakończył się bez zapisu stanu." },
  zakonczony: { poziom: "neutralna", tekst: "Zakończony", opis: "Podagent skończył pracę i oddał wynik." },
  zatrzymany: { poziom: "info", tekst: "Zatrzymany", opis: "Podagent został zatrzymany na polecenie." },
  blad: { poziom: "uwaga", tekst: "Błąd", opis: "Podagent zakończył się błędem." },
};

const POZIOMY_KONT = { ok: "ok", limited: "uwaga", replace: "krytyczne", error: "uwaga" };

OPISY.sekcje.agenci = "Podagenci uruchomieni w tle przez sesje Danaco Official, konta modelu, z których korzystają, oraz sesje miejsc Code CLI ze znacznikiem i zakresem systemd. Widok tylko do odczytu; tokenów kont modelu program nie czyta.";

OPISY.kolumny.agenci = {
  agent: "Rodzaj i numer podagenta w sesji zlecającej, a pod nim zlecenie w skrócie i miejsce Code CLI.",
  stan: "Pracuje, zakończony, zatrzymany albo błąd. „Bez procesu”: stan mówi o pracy, a procesu nie ma.",
  konta: "Konto systemowe, na którym działa proces, i konto modelu, z którego idą zapytania.",
  model: "Model podany w uruchomieniu podagenta.",
  czas: "Kiedy podagent wystartował i jak długo pracuje (albo pracował).",
  zuzycie: "Tury i tokeny z przebiegu: wyjście modelu, odczyt i zapis pamięci podręcznej, koszt podany przez Code CLI (suma przebiegów i wznowień).",
};
OPISY.kolumny.kontaModelu = {
  konto: "Nazwa konta modelu z rejestru serwera (tylko nazwa pliku i czas zmiany, bez treści).",
  stan: "Wynik ostatniego pomiaru zapasu: dostępne, na limicie, do wymiany albo błąd pomiaru.",
  okno5h: "Wykorzystanie limitu pięciogodzinnego i czas jego odnowienia.",
  okno7d: "Wykorzystanie limitu tygodniowego i czas jego odnowienia.",
  pracuja: "Ilu podagentów pracuje teraz na tym koncie modelu.",
};
OPISY.kolumny.znacznikiSesji = {
  zakres: "Zakres systemd sesji (danaco-agent-<projekt>-<miejsce>-<id>) i znacznik w /run/danaco-sessions.",
  konto: "Konto systemowe i miejsce Code CLI sesji.",
  pochodzenie: "Kto uruchomił sesję: usługa panelu, root albo inne konto. Miejsca „zawsze odblokowane” uruchamia tylko usługa panelu i root.",
  odblokowanie: "Czy sesja jest zawsze odblokowana, odblokowana hasłem do wskazanego czasu, czy zablokowana.",
  proces: "Czy proces sesji o zapisanym PID działa.",
};
OPISY.kolumny.historiaAgentow = {
  czas: "Kiedy proces podagenta wystartował albo został wznowiony.",
  agent: "Rodzaj i numer podagenta oraz konto systemowe.",
  konto: "Konto modelu przebiegu.",
  wynik: "Kod wyjścia procesu (0 — bez błędu) i czy był to wznowiony przebieg.",
};

function tokeny(n) {
  return Number.isFinite(n) ? (n >= 1e6 ? liczba(n / 1e6, 1) + " mln" : n >= 1e3 ? liczba(n / 1e3, 1) + " tys." : String(n)) : "—";
}

function krotkaSesja(s) {
  return typeof s === "string" ? s.slice(0, 8) : "—";
}

function agtRow(a) {
  const state = STANY_AGENTA[a.stan_widoczny] || { poziom: "neutralna", tekst: tekstLub(a.stan_widoczny, "Nieznany") };
  return { id: areaToken(String(a.sesja) + "-" + String(a.nr)), name: tekstLub(a.typ, "podagent") + " #" + tekstLub(a.nr, "?"), a, state, level: state.poziom, rank: areaRank(state.poziom) };
}

function agtName(row) {
  const a = row.a;
  return [h("span", { klasa: "table-nazwa-wiersza" }, row.name), a.opis ? h("span", { klasa: "table-druga-linia", opis: "Zlecenie podagenta w skrócie." }, a.opis) : null,
    h("span", { klasa: "table-druga-linia mono table-mono", opis: "Sesja zlecająca i miejsce Code CLI." }, "sesja " + krotkaSesja(a.sesja) + " · " + tekstLub(a.miejsce, "bez miejsca"))];
}

function agtDetails(row) {
  const a = row.a;
  const z = a.zuzycie || null;
  return [factList({
    key: "agent-" + row.id, label: "Szczegóły podagenta " + row.name,
    items: [
      { id: "stan", label: "Stan", value: row.state.tekst, state: { level: row.level, text: row.state.tekst }, hint: row.state.opis || null },
      { id: "zlecenie", label: "Zlecenie", value: a.opis },
      { id: "sesja", label: "Sesja zlecająca", value: a.sesja, mono: true, copy: true },
      { id: "miejsce", label: "Miejsce Code CLI", value: a.miejsce },
      { id: "kontosys", label: "Konto systemowe", value: a.konto_systemowe, mono: true },
      { id: "kontomod", label: "Konto modelu", value: a.konto_modelu, mono: true },
      { id: "model", label: "Model", value: a.model },
      { id: "start", label: "Start", value: a.start ? dataGodzina(a.start) : null, hint: a.czas_s !== undefined ? tekstLub(wiek(a.czas_s), "") : null },
      { id: "zuzycie", label: "Zużycie", value: z ? ilosc(z.tury || 0, "tura", "tury", "tur") + " · wyjście " + tokeny(z.wyjscie) + " · cache " + tokeny(z.cache_odczyt) + (z.koszt_usd ? " · $" + liczba(z.koszt_usd, 2) : "") : null, hint: OPISY.kolumny.agenci.zuzycie },
      { id: "blad", label: "Błąd", value: a.blad ? String(a.blad) : null },
    ],
  })];
}

function agtAgents(ctx, agents, resource) {
  const key = areaKey(ctx, "agenci");
  const rows = agents.map(agtRow);
  const columns = [
    { id: "agent", label: "Agent", priority: 1, sortable: true, main: true, value: (r) => r.name, render: agtName },
    { id: "stan", label: "Stan", priority: 1, sortable: true, value: (r) => r.rank, render: (r) => [plakietka(r.state.poziom, r.state.tekst, r.state.opis), r.a.zatrzymanie_zlecone ? h("span", { klasa: "table-druga-linia", opis: "W katalogu podagenta jest znacznik zatrzymania." }, "zatrzymanie zlecone") : null, r.a.blad ? h("span", { klasa: "table-druga-linia", opis: "Błąd zapisany w stanie podagenta." }, String(r.a.blad)) : null] },
    { id: "konta", label: "Konta", priority: 2, sortable: true, value: (r) => r.a.konto_modelu || "", render: (r) => [h("span", { klasa: "mono" }, tekstLub(r.a.konto_systemowe, "—")), h("span", { klasa: "table-druga-linia mono table-mono", opis: "Konto modelu podagenta." }, tekstLub(r.a.konto_modelu, "konto modelu nieznane"))] },
    { id: "czas", label: "Czas", priority: 2, sortable: true, value: (r) => r.a.start, render: (r) => [r.a.start ? dataGodzina(r.a.start) : "—", h("span", { klasa: "table-druga-linia", opis: r.a.koniec ? "Czas pracy do zakończenia." : "Czas od startu." }, tekstLub(wiek(r.a.czas_s), ""))] },
    { id: "model", label: "Model", priority: 3, sortable: true, value: (r) => r.a.model || "", render: (r) => tekstLub(r.a.model, "—") },
  ];
  const dimensions = [
    { id: "stan", label: "Stan", value: (r) => areaToken(r.state.tekst), options: areaStateOptions(rows, (r) => r.level, (r) => r.state.tekst) },
    { id: "model", label: "Model", value: (r) => areaToken(r.a.model || "brak"), options: areaOptions(rows, (r) => r.a.model || "brak", (v) => (v === "brak" ? "Bez modelu" : v)) },
  ];
  const list = () => areaList({
    key, ctx, items: rows, label: "Podagenci w tle", defaultSort: "stan", columns, dimensions, emptyText: "Na tym serwerze nie ma podagentów z ostatnich dni.", step: 20, select: false,
    text: (r) => r.name + " " + (r.a.opis || "") + " " + (r.a.miejsce || "") + " " + (r.a.konto_modelu || "") + " " + (r.a.model || ""), rowLabel: (r) => r.name, expand: areaExpand("szczegóły podagenta", agtDetails, 240),
  });
  return areaSection({ key: "agenci-lista", title: "Agenci w tle", actions: linkStrzalka("Wszystkie sesje", "#/sesje?karta=podagenci", "agenci|sesje"), subtitle: ilosc(agents.length, "podagent", "podagentów", "podagentów") + " z ostatnich 14 dni; najpierw ci bez procesu." }, resource, { what: "listę podagentów", emptyWhat: "podagentów", height: 240 }, list);
}

function agtModelAccounts(ctx, km, working) {
  const rows = tablica(km.konta).map((k) => ({ id: areaToken(k.nazwa), name: k.nazwa, k, level: POZIOMY_KONT[k.state] || "neutralna", rank: areaRank(POZIOMY_KONT[k.state] || "neutralna") }));
  const when = (t) => (Number.isFinite(t) ? "odnowienie " + dataGodzina(new Date(t * 1000).toISOString()) : null);
  return section({ key: "agenci-konta-modelu", title: "Zapas kont modelu", subtitle: km.zmierzono ? "Pomiar " + dataGodzina(new Date(km.zmierzono * 1000).toISOString()) + (km.nieaktualny ? " (nieaktualny)" : "") + "." : "Brak pomiaru zapasu.", collapsible: true, collapsed: rows.length === 0 },
    dataTable({
      key: areaKey(ctx, "agenci-konta"), label: "Konta modelu serwera", rows, rowLabel: (r) => r.name, defaultSort: "kstan", emptyText: km.rejestr_dostepny === false ? "Stan kont modelu z bramy API jest niedostępny dla usługi." : "Brak kont modelu.",
      columns: [
        { id: "kkonto", label: "Konto", priority: 1, main: true, sortable: true, value: (r) => r.name, render: (r) => [h("span", { klasa: "mono table-nazwa-wiersza" }, r.name), h("span", { klasa: "table-druga-linia mono table-mono" }, r.k.zmieniono ? "zmierzono " + dataGodzina(r.k.zmieniono) : "brak pomiaru")] },
        { id: "kstan", label: "Stan", priority: 1, sortable: true, value: (r) => r.rank, render: (r) => plakietka(r.level, tekstLub(r.k.stan_opis, "—")) },
        { id: "k5h", label: "5 godzin", priority: 2, sortable: true, numeric: true, value: (r) => r.k.util_5h, render: (r) => [tekstLub(procent(Number.isFinite(r.k.util_5h) ? r.k.util_5h * 100 : NaN, 0), "—"), when(r.k.reset_5h) ? h("span", { klasa: "table-druga-linia mono table-mono" }, when(r.k.reset_5h)) : null] },
        { id: "k7d", label: "7 dni", priority: 2, sortable: true, numeric: true, value: (r) => r.k.util_7d, render: (r) => [tekstLub(procent(Number.isFinite(r.k.util_7d) ? r.k.util_7d * 100 : NaN, 0), "—"), when(r.k.reset_7d) ? h("span", { klasa: "table-druga-linia mono table-mono" }, when(r.k.reset_7d)) : null] },
        { id: "kpracuja", label: "Pracuje", priority: 1, sortable: true, numeric: true, value: (r) => working[r.k.nazwa] || 0, render: (r) => String(working[r.k.nazwa] || 0) },
      ],
    }));
}

function agtMarkers(ctx, d) {
  const lock = (z) => (z.zawsze_odblokowane ? plakietka("info", "Zawsze odblokowana") : (z.odblokowana_do ? plakietka("ok", "Do " + dataGodzina(typeof z.odblokowana_do === "number" ? new Date(z.odblokowana_do * 1000).toISOString() : z.odblokowana_do)) : plakietka("neutralna", "Zablokowana")));
  const rows = tablica(d.znaczniki).map((z) => ({ id: areaToken(z.zakres), name: tekstLub(z.zakres, "—"), z }));
  return section({ key: "agenci-znaczniki", title: "Znaczniki sesji i zakresy systemd", collapsible: true, collapsed: rows.length === 0 },
    dataTable({
      key: areaKey(ctx, "agenci-znaczniki"), label: "Znaczniki sesji miejsc", rows, rowLabel: (r) => r.name, emptyText: "Brak znaczników sesji w /run/danaco-sessions.",
      columns: [
        { id: "zzakres", label: "Zakres", priority: 1, main: true, sortable: true, value: (r) => r.name, render: (r) => [h("span", { klasa: "mono table-nazwa-wiersza" }, r.name), r.z.czas ? h("span", { klasa: "table-druga-linia mono table-mono" }, "od " + dataGodzina(r.z.czas)) : null] },
        { id: "zkonto", label: "Konto i miejsce", priority: 1, sortable: true, value: (r) => r.z.konto || "", render: (r) => [h("span", { klasa: "mono" }, tekstLub(r.z.konto, "—")), h("span", { klasa: "table-druga-linia mono table-mono" }, tekstLub(r.z.miejsce, ""))] },
        { id: "zpochodzenie", label: "Pochodzenie", priority: 2, sortable: true, value: (r) => r.z.pochodzenie || "", render: (r) => (r.z.pochodzenie === "panel" ? "usługa panelu" : r.z.pochodzenie === "root" ? "root" : "konto sesji") },
        { id: "zodblokowanie", label: "Odblokowanie", priority: 1, value: (r) => (r.z.zawsze_odblokowane ? 2 : (r.z.odblokowana_do ? 1 : 0)), render: (r) => lock(r.z) },
        { id: "zproces", label: "Proces", priority: 2, sortable: true, value: (r) => (r.z.proces_dziala ? 1 : 0), render: (r) => (r.z.proces_dziala ? plakietka("ok", "Działa") : plakietka("neutralna", "Nie działa")) },
      ],
    }),
    (d.systemd || {}).dostepne === false ? h("p", { klasa: "przyciszone", klucz: "agenci|systemd" }, "Zakresy systemd niedostępne: " + tekstLub(d.systemd.powod, "brak odpowiedzi")) : null);
}

function agtHistory(ctx, history) {
  const rows = history.slice(0, MAKS_HISTORII_NA_EKRANIE).map((w, i) => ({ id: "h" + i, name: String(w.czas), w }));
  return section({ key: "agenci-historia", title: "Uruchomienia i wznowienia", subtitle: "Ostatnie " + rows.length + " wpisów dziennika uruchomień.", collapsible: true, collapsed: true },
    dataTable({
      key: areaKey(ctx, "agenci-historia"), label: "Historia uruchomień podagentów", rows, rowLabel: (r) => r.name, emptyText: "Dziennik uruchomień jest pusty.",
      columns: [
        { id: "hczas", label: "Czas", priority: 1, main: true, value: (r) => r.w.czas, render: (r) => (r.w.czas ? dataGodzina(r.w.czas) : "—") },
        { id: "hagent", label: "Agent", priority: 1, value: (r) => r.w.typ, render: (r) => [tekstLub(r.w.typ, "podagent") + " #" + tekstLub(r.w.nr, "?"), h("span", { klasa: "table-druga-linia mono table-mono" }, "sesja " + krotkaSesja(r.w.sesja) + " · " + tekstLub(r.w.konto_systemowe, ""))] },
        { id: "hkonto", label: "Konto modelu", priority: 2, value: (r) => r.w.konto_modelu, render: (r) => tekstLub(r.w.konto_modelu, "—") },
        { id: "hwynik", label: "Wynik", priority: 1, value: (r) => r.w.kod, render: (r) => [r.w.kod === 0 ? plakietka("ok", "Kod 0") : Number.isFinite(r.w.kod) ? plakietka("uwaga", "Kod " + r.w.kod) : plakietka("neutralna", "W toku"), r.w.wznowienie ? h("span", { klasa: "table-druga-linia" }, "wznowienie") : null] },
      ],
    }));
}

export function trescAgenci(ctx) {
  const { w, wstep, d } = daneAgentow(ctx);
  const resource = areaListEntryResource(w, () => { w.pobrano = 0; odswiezWidok(); }, () => false);
  if (!d) return { statystyki: [], tresc: [areaSection({ key: "agenci-lista", title: "Agenci w tle", subtitle: "Podagenci uruchomieni w tle przez sesje Danaco Official." }, resource, { what: "agentów i konta modelu", emptyWhat: "agentów", height: 240 }, () => null), ["offline", "idle"].includes(resource.state) ? wstep : null] };
  const agents = tablica(d.agenci);
  const p = d.podsumowanie || {};
  const km = d.konta_modelu || {};
  const accounts = tablica(km.konta);
  const scopes = tablica((d.systemd || {}).zakresy);
  const available = accounts.filter((k) => k.state === "ok").length;
  return {
    statystyki: [],
    tresc: [
      wstep,
      areaSummary("agenci", [
        { id: "pracuja", label: "Pracują", value: p.pracuje || 0, hint: "podagenci z procesem" },
        { id: "bezprocesu", label: "Bez procesu", value: p.bez_procesu || 0, state: p.bez_procesu ? { level: "krytyczne", text: "Sprawdź" } : { level: "ok", text: "Brak" } },
        { id: "konta", label: "Konta modelu", value: available + " z " + accounts.length, hint: "dostępne" + (km.nastepne ? " · następne " + km.nastepne : "") },
        { id: "zakresy", label: "Zakresy sesji", value: scopes.length, hint: "danaco-agent-*" },
        { id: "koszt", label: "Koszt łącznie", value: "$" + tekstLub(liczba(p.koszt_usd || 0, 2), "0") },
      ], "Stan agentów", [(p.pracuje || 0) + " pracuje", p.bez_procesu ? p.bez_procesu + " bez procesu" : null, "konta " + available + " z " + accounts.length].filter(Boolean).join(" · ")),
      agtAgents(ctx, agents, resource),
      agtModelAccounts(ctx, km, p.pracuja_na_kontach_modelu || {}),
      agtMarkers(ctx, d),
      agtHistory(ctx, tablica(d.historia)),
      w.pobrano ? h("p", { klasa: "przyciszone", klucz: "agenci|pobrano" }, "Pobrano " + dataGodzina(d.pobrano)) : null,
    ],
  };
}
