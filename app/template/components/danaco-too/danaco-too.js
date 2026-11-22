// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { serviceConnected } from "../../common/service-connection.js";
import { h } from "../../common/dom-tree.js";
import { bajty, dataGodzina, ilosc, tablica } from "../../common/formatting.js";
import { zadanieJson } from "../../common/communication.js";
import { pobierzZasob, wpisZasobu } from "../../common/config-resources-data.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { bladZOdpowiedzi, kontekstAkcjiUslugi, otworzOknoAkcji } from "../repair-window/repair-window.js";
import { wykonajNaprawe } from "../bulk-selection/bulk-selection.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { przyciskAkcji } from "../button/button.js";
import { section } from "../section/section.js";
import { factList } from "../fact-list/fact-list.js";
import { dataTable } from "../data-table/data-table.js";
import { areaBulkButton, areaListEntryResource, areaExpand, areaKey, areaList, areaRank, areaSection, areaStateOptions, areaSummary, areaToken } from "../services/area-list.js";

/* ---------- Danaco Too: obszar serwera danaco-server — rdzeń i usługi (lista z restartem jednym oknem), połączenie panelu, rozmowa z asystentem Too, konta modelu i rotacja,
   wydania aplikacji i dziennik. Dane: GET /api/danaco-too/stan, POST /api/danaco-too/akcja i /api/danaco-too/rozmowa (danaco_diagnostic/danaco_too.py).
   Klasy z przedrostkiem „danaco-too-” należą wyłącznie do tego komponentu. ---------- */
const SERWER_TOO = "danaco-server";
const STAN = "/api/danaco-too/stan";
const ODSWIEZANIE_MS = 30000;
const STANY_JEDNOSTEK = { active: ["ok", "Działa"], activating: ["info", "Uruchamia się"], inactive: ["neutralna", "Zatrzymana"], failed: ["krytyczne", "Błąd"] };
const ETYKIETY_KONT = { ok: "Dostępne", limited: "Limit", invalid: "Błąd tokenu", disabled: "Wyłączone", error: "Błąd", unknown: "Brak pomiaru" };
const formularz = { kod: "", nazwa: "Panel Danaco Diagnostic", pytanie: "", trwa: null, blad: null, info: null };
const rozmowa = { id: null, wpisy: [] };

/** Data z czasu Unix (sekundy) w zapisie panelu. */
function dataZUnixToo(sekundy) {
  return Number.isFinite(sekundy) ? dataGodzina(new Date(sekundy * 1000).toISOString()) : null;
}

/** Pobiera stan przy wejściu na obszar i co 30 s, gdy obszar jest otwarty. */
export function pobierzStanToo(wymus) {
  if (!serviceConnected()) return;
  const wpis = wpisZasobu(STAN);
  pobierzZasob(STAN, wymus || Date.now() - wpis.pobrano > ODSWIEZANIE_MS);
}

async function wyslijToo(sciezka, cialo, rodzaj) {
  formularz.trwa = rodzaj;
  formularz.blad = null;
  formularz.info = null;
  odswiezWidok();
  const r = await zadanieJson(app.adres, sciezka, { metoda: "POST", cialo, limit: rodzaj === "rozmowa" ? 130000 : 30000 });
  formularz.trwa = null;
  if (r.siec && r.dane && r.dane.ok === true) return r.dane;
  const b = bladZOdpowiedzi(r);
  formularz.blad = b.komunikat || "Nie udało się wykonać działania.";
  odswiezWidok();
  return null;
}

async function akcjaToo(nazwa, dodatki) {
  const wynik = await wyslijToo("/api/danaco-too/akcja", { akcja: nazwa, ...(dodatki || {}) }, nazwa);
  if (wynik) {
    formularz.info = { "polacz": "Panel połączony z Danaco Too.", "odlacz": "Panel odłączony; dostęp urządzenia odwołany.",
      "rotacja-klucza": "Klucz połączenia panelu wymieniony.", "pomiar-kont": "Pomiar kont uruchomiony; wynik za około minutę." }[nazwa];
    if (nazwa === "polacz") formularz.kod = "";
    pobierzStanToo(true);
  }
  odswiezWidok();
}

async function zapytajToo() {
  const tekst = formularz.pytanie.trim();
  if (!tekst) { formularz.blad = "Wpisz pytanie do asystenta."; odswiezWidok(); return; }
  rozmowa.wpisy.push({ kto: "ty", tekst });
  formularz.pytanie = "";
  const wynik = await wyslijToo("/api/danaco-too/rozmowa", { tekst, rozmowa: rozmowa.id }, "rozmowa");
  if (wynik) {
    rozmowa.id = wynik.rozmowa;
    rozmowa.wpisy.push({ kto: "too", tekst: wynik.odpowiedz || (wynik.blad ? "" : "(pusta odpowiedź)"), blad: wynik.blad });
  }
  odswiezWidok();
}

/* ---------- Rdzeń i usługi: lista jednostek z restartem ---------- */
function tooUnitRow(j) {
  const known = STANY_JEDNOSTEK[j.stan] || ["neutralna", j.stan];
  return { id: areaToken(j.jednostka), name: j.jednostka, j, level: known[0], text: known[1], rank: areaRank(known[0]) };
}

function tooRestartContext(j) {
  return kontekstAkcjiUslugi("restart-uslugi", { jednostka: j.jednostka, stan: j.stan === "active" ? "dziala" : "zatrzymana", restarty: j.restarty }, SERWER_TOO);
}

function tooUnitsList(d, ctx) {
  const key = areaKey(ctx, "danaco-too-jednostki");
  const rows = tablica(d.jednostki).map(tooUnitRow);
  const restartable = (r) => ctx.nazwa === SERWER_TOO && r.j.jednostka.endsWith(".service");
  const resource = areaListEntryResource(wpisZasobu(STAN), () => pobierzStanToo(true), () => false);
  const columns = [
    { id: "jednostka", label: "Usługa", priority: 1, sortable: true, main: true, value: (r) => r.name, render: (r) => h("span", { klasa: "table-nazwa-wiersza" }, r.name) },
    { id: "stan", label: "Stan", priority: 1, sortable: true, value: (r) => r.rank, render: (r) => plakietka(r.level, r.text) },
    { id: "od", label: "Od kiedy", priority: 2, sortable: true, value: (r) => r.j.od, render: (r) => (r.j.od ? dataZUnixToo(r.j.od) : "—") },
    { id: "pamiec", label: "Pamięć", priority: 3, sortable: true, numeric: true, value: (r) => r.j.pamiec_b, render: (r) => (r.j.pamiec_b ? bajty(r.j.pamiec_b) : "—") },
    { id: "restarty", label: "Restarty", priority: 3, sortable: true, numeric: true, value: (r) => r.j.restarty, render: (r) => String(r.j.restarty || 0) },
  ];
  const dimensions = [{ id: "stan", label: "Stan", value: (r) => areaToken(r.text), options: areaStateOptions(rows, (r) => r.level, (r) => r.text) }];
  const list = () => areaList({
    key, ctx, items: rows, label: "Usługi Danaco Too", defaultSort: "stan", columns, dimensions, emptyText: "Brak usług Danaco Too.", step: 20, text: (r) => r.name + " " + r.text, rowLabel: (r) => r.name, select: true,
    actions: (r) => (restartable(r) ? { main: { label: "Restart", icon: "odswiez", opis: "Otwiera okno potwierdzenia ponownego uruchomienia usługi " + r.name + ".", onclick: () => otworzOknoAkcji(tooRestartContext(r.j)), attrs: { "aria-disabled": ctx.blokada ? "true" : null } }, more: [] } : { main: null, more: [] }),
    bulk: (chosen) => [areaBulkButton({
      id: "restart-uslugi", label: "Uruchom ponownie", verb: "Uruchom ponownie", what: "usług", ctx, tableKey: key, parallel: 1, title: (n) => "Uruchomić ponownie " + ilosc(n, "usługę", "usługi", "usług") + "?", name: (r) => r.name,
      effects: ["Każda usługa zostanie zatrzymana i uruchomiona od nowa; przez kilka sekund nie odpowiada."], risk: { level: "srednie", reason: "Połączenia z usługą zostaną na chwilę przerwane." }, reversible: { value: "no", note: "Restartu nie da się wycofać; usługi wracają do pracy same." },
      eligible: (r) => (restartable(r) ? true : "Tej czynności nie da się wykonać dla tej jednostki."), run: (r) => wykonajNaprawe(SERWER_TOO, "restart-uslugi", { jednostka: r.j.jednostka }), doneText: (n) => "Uruchomiono ponownie: " + ilosc(n, "usługa", "usługi", "usług"),
    }, chosen)],
    expand: areaExpand("szczegóły usługi", (r) => [factList({ key: "too-" + r.id, label: "Szczegóły usługi " + r.name, items: [
      { id: "stan", label: "Stan", value: r.text, state: { level: r.level, text: r.text } }, { id: "od", label: "Od kiedy", value: r.j.od ? dataZUnixToo(r.j.od) : null },
      { id: "pamiec", label: "Pamięć", value: r.j.pamiec_b ? bajty(r.j.pamiec_b) : null }, { id: "restarty", label: "Restarty", value: r.j.restarty || 0 }] })], 160),
  });
  return areaSection({
    key: "danaco-too-rdzen", title: "Rdzeń i usługi",
    subtitle: d.zdrowie && d.zdrowie.ok ? "Rdzeń odpowiada na /api/zdrowie (wersja " + d.zdrowie.version + ")." : "Rdzeń nie odpowiada: " + ((d.zdrowie && d.zdrowie.powod) || "brak odpowiedzi") + ".",
  }, resource, { what: "stan Danaco Too", emptyWhat: "usług", height: 160 }, list);
}

function tooReleases(d) {
  const w = d.wydania || {};
  if (!w.dostepne) return section({ key: "danaco-too-wydania", title: "Wydania aplikacji" }, komunikat("uwaga", w.powod || "Manifest wydań niedostępny."));
  const rows = tablica(w.pliki).map((p) => ({ id: areaToken(p.plik), name: p.nazwa, p }));
  return section({ key: "danaco-too-wydania", title: "Wydania aplikacji", subtitle: "Wersja " + w.wersja + " z " + dataGodzina(w.data) + ". Strona pobierania: " + w.strona, collapsible: true, collapsed: true },
    dataTable({
      key: "danaco-too-pliki", label: "Pliki wydania", rows, rowLabel: (r) => r.name, emptyText: "Brak plików wydania.",
      columns: [
        { id: "wnazwa", label: "Plik", priority: 1, main: true, value: (r) => r.name, render: (r) => h("a", { klasa: "table-nazwa-wiersza", href: r.p.adres, rel: "noopener" }, r.name) },
        { id: "wpodpis", label: "Podpis", priority: 1, value: (r) => (r.p.podpisany ? 1 : 0), render: (r) => plakietka(r.p.podpisany ? "ok" : "neutralna", r.p.podpisany ? "Podpis platformy" : "minisign") },
        { id: "wrozmiar", label: "Rozmiar", priority: 2, numeric: true, value: (r) => r.p.rozmiar, render: (r) => bajty(r.p.rozmiar) || "—" },
        { id: "wsha", label: "SHA-256", priority: 3, value: (r) => r.p.sha256, render: (r) => h("span", { klasa: "danaco-too-meta danaco-too-skrot mono table-mono" }, String(r.p.sha256 || "").slice(0, 16) + "…") },
      ],
    }));
}

function tooProcent(u) {
  return Number.isFinite(u) ? Math.round(u * 100) + " %" : "—";
}

function tooAccounts(d, ctx) {
  const fromCore = d.rdzen && d.rdzen.modelAccounts;
  const source = fromCore || d.konta_pomiar || {};
  const queue = tablica(source.queue).map((k, i) => ({ id: "konto-" + i, name: k.account, k, pos: i + 1 }));
  return section({
    key: "danaco-too-konta", title: "Konta modelu i rotacja", collapsible: true, collapsed: true,
    subtitle: fromCore ? "Tryb: " + (fromCore.mode === "zdegradowany" ? "zdegradowany (brak dostępnego konta)" : "normalny") + " · dostępne " + fromCore.available + " z " + fromCore.total + " · przełączeń w ciągu doby: " + fromCore.switches24h
      : "Kolejka z pomiaru kont (połącz panel z Too, aby zobaczyć przełączenia rdzenia).",
    actions: przyciskAkcji({ klucz: "danaco-too-pomiar", tekst: "Zmierz konta teraz", maly: true, dostepna: ctx.nazwa === SERWER_TOO && !formularz.trwa, powodBlokady: "Trwa inne działanie.",
      opis: "Uruchamia pomiar wykorzystania kont; rotacja w rdzeniu i w proxy kont modelu od razu korzysta ze świeżego stanu.", dziala: () => akcjaToo("pomiar-kont") }),
  },
  queue.length ? dataTable({
    key: "danaco-too-kolejka", label: "Kolejka kont modelu", rows: queue, rowLabel: (r) => r.name, emptyText: "Brak pomiaru kont.",
    columns: [
      { id: "knazwa", label: "Konto", priority: 1, main: true, value: (r) => r.pos, render: (r) => r.pos + ". " + r.name },
      { id: "kstan", label: "Stan", priority: 1, value: (r) => r.k.state, render: (r) => plakietka(r.k.state === "ok" ? "ok" : (r.k.state === "limited" ? "uwaga" : "neutralna"), ETYKIETY_KONT[r.k.state] || r.k.state) },
      { id: "k5h", label: "5 h", priority: 2, numeric: true, value: (r) => r.k.util5h, render: (r) => tooProcent(r.k.util5h) },
      { id: "k7d", label: "7 dni", priority: 2, numeric: true, value: (r) => r.k.util7d, render: (r) => tooProcent(r.k.util7d) },
      { id: "kreset", label: "Odnowienie", priority: 3, value: (r) => r.k.resetAt, render: (r) => (r.k.resetAt ? dataZUnixToo(r.k.resetAt) : "—") },
    ],
  }) : pustyKomunikat("Brak pomiaru kont.", "info"),
  fromCore && tablica(fromCore.recent).length ? h("p", { klasa: "danaco-too-meta", klucz: "danaco-too-ostatnie" }, "Ostatnie zdarzenia rotacji: " + tablica(fromCore.recent).slice(0, 5).map((z) => dataZUnixToo(z.czas) + " " + z.rodzaj + " (" + z.klasa + ")").join(", ")) : null);
}

function tooDevices(d) {
  const list = tablica(d.urzadzenia);
  const r = d.rdzen || {};
  const active = list.filter((u) => !u.revokedAt);
  return [
    h("p", { klasa: "danaco-too-meta", klucz: "danaco-too-urzadzenia-opis" }, "Urządzenia: " + active.length + " aktywne, " + list.filter((u) => u.revokedAt).length + " odwołane · rozmowy: " + (r.conversations ?? "—") + " · decyzje: " + (r.pendingDecisions ?? "—") + " · agenci: " + (r.activeAgents ?? "—")),
    active.length ? dataTable({
      key: "danaco-too-urzadzenia", label: "Urządzenia połączone z Danaco Too", rows: active.map((u) => ({ id: areaToken(u.id), name: u.name || u.id, u })), rowLabel: (r) => r.name, emptyText: "Brak urządzeń.",
      columns: [
        { id: "unazwa", label: "Urządzenie", priority: 1, main: true, value: (r) => r.name, render: (r) => h("span", { klasa: "table-nazwa-wiersza" }, r.name) },
        { id: "urodzaj", label: "Rodzaj", priority: 2, value: (r) => r.u.type, render: (r) => plakietka("neutralna", (r.u.type || "") + " · " + (r.u.level || "")) },
        { id: "uostatnio", label: "Ostatnio", priority: 2, value: (r) => r.u.lastSeenAt, render: (r) => (r.u.lastSeenAt ? dataGodzina(r.u.lastSeenAt) : "—") },
      ],
    }) : null,
  ];
}

function tooConnection(d, ctx) {
  const p = d.polaczenie || {};
  const onServer = ctx.nazwa === SERWER_TOO;
  if (!p.polaczony) {
    return section({ key: "danaco-too-polaczenie", title: "Połączenie panelu z Danaco Too", subtitle: "Panel łączy się z rdzeniem jak urządzenie: kod parowania (10 znaków, ważny 10 minut) wystawia Danaco Official na zaufanym urządzeniu (Ustawienia → Urządzenia → Dodaj urządzenie)." },
      h("form", { klasa: "danaco-too-formularz", klucz: "danaco-too-form-kod", onsubmit: (e) => { e.preventDefault(); akcjaToo("polacz", { kod: formularz.kod, nazwa: formularz.nazwa }); } },
        h("label", { klasa: "danaco-too-pole" }, h("span", null, "Kod parowania"), h("input", { klucz: "danaco-too-kod", wartosc: formularz.kod, autocomplete: "off", spellcheck: "false", maxlength: "14", required: true, oninput: (e) => { formularz.kod = e.target.value.toUpperCase(); } })),
        h("label", { klasa: "danaco-too-pole" }, h("span", null, "Nazwa urządzenia"), h("input", { klucz: "danaco-too-nazwa", wartosc: formularz.nazwa, maxlength: "60", oninput: (e) => { formularz.nazwa = e.target.value; } })),
        h("button", { type: "submit", klasa: ["button", "button-maly"], disabled: !onServer || !!formularz.trwa }, formularz.trwa === "polacz" ? "Łączę…" : "Połącz panel")));
  }
  return section({
    key: "danaco-too-polaczenie", title: "Połączenie panelu z Danaco Too", subtitle: "Panel jest urządzeniem „" + (p.nazwa || "panel") + "” (" + String(p.deviceId || "").slice(0, 8) + ")" + (p.od ? ", od " + dataZUnixToo(p.od) : "") + ".",
    actions: h("div", { klasa: "danaco-too-akcje" },
      przyciskAkcji({ klucz: "danaco-too-rotacja", tekst: "Wymień klucz", maly: true, dostepna: onServer && !formularz.trwa, powodBlokady: "Trwa inne działanie.", opis: "Rotacja klucza połączenia panelu w rdzeniu (nowy klucz Ed25519 z dowodem posiadania).", dziala: () => akcjaToo("rotacja-klucza") }),
      przyciskAkcji({ klucz: "danaco-too-odlacz", tekst: "Odłącz", maly: true, dostepna: onServer && !formularz.trwa, powodBlokady: "Trwa inne działanie.", opis: "Odwołuje dostęp panelu w rdzeniu i usuwa klucz panelu.", dziala: () => akcjaToo("odlacz") })),
  }, p.blad ? komunikat("uwaga", p.blad) : null, tooDevices(d));
}

function tooChat(d, ctx) {
  const p = d.polaczenie || {};
  return section({ key: "danaco-too-rozmowa", title: "Asystent Too w panelu", subtitle: "Rozmowa z asystentem Too przez połączenie panelu. Asystent nie wykonuje poleceń na serwerze — proponuje, a działania uruchamiasz przyciskami panelu.", collapsible: true, collapsed: !rozmowa.wpisy.length },
    rozmowa.wpisy.length ? h("ol", { klasa: "danaco-too-rozmowa", klucz: "danaco-too-wpisy", "aria-live": "polite" }, rozmowa.wpisy.map((w, i) =>
      h("li", { klasa: ["danaco-too-wpis", w.kto === "ty" ? "danaco-too-wpis-ty" : "danaco-too-wpis-too"], klucz: "danaco-too-w|" + i },
        h("span", { klasa: "danaco-too-meta" }, w.kto === "ty" ? "Ty" : "Too"), h("p", null, w.tekst), w.blad ? komunikat("uwaga", w.blad) : null))) : null,
    h("form", { klasa: "danaco-too-formularz", klucz: "danaco-too-form-rozmowa", onsubmit: (e) => { e.preventDefault(); zapytajToo(); } },
      h("label", { klasa: "danaco-too-pole danaco-too-pole-szerokie" }, h("span", null, "Pytanie do asystenta"),
        h("textarea", { klucz: "danaco-too-pytanie", rows: "2", maxlength: "4000", wartosc: formularz.pytanie, disabled: !p.polaczony, oninput: (e) => { formularz.pytanie = e.target.value; } })),
      h("button", { type: "submit", klasa: ["button", "button-maly"], disabled: !p.polaczony || ctx.nazwa !== SERWER_TOO || !!formularz.trwa }, formularz.trwa === "rozmowa" ? "Too odpowiada…" : "Wyślij")),
    p.polaczony ? null : pustyKomunikat("Połącz panel z Danaco Too, aby rozmawiać z asystentem.", "info"));
}

function tooLog(d) {
  const w = tablica(d.dziennik);
  return section({ key: "danaco-too-dziennik", title: "Dziennik rdzenia i workera", subtitle: "Ostatnie " + w.length + " wpisów (bez treści rozmów).", collapsible: true, collapsed: true },
    w.length ? h("pre", { klasa: "danaco-too-dziennik", klucz: "danaco-too-dziennik-tresc", tabindex: "0" }, w.join("\n")) : pustyKomunikat("Brak wpisów dziennika albo brak dostępu do dziennika.", "info"));
}

/* ---------- treść obszaru ---------- */
export function trescDanacoToo(ctx) {
  if (ctx.nazwa !== SERWER_TOO) return { statystyki: [], tresc: [komunikat("info", "Danaco Too działa na serwerze danaco-server — otwórz ten obszar na danaco-server.")] };
  pobierzStanToo(false);
  const wpis = wpisZasobu(STAN);
  const d = wpis.dane;
  if (!d) return { statystyki: [], tresc: [wpis.blad ? komunikat("uwaga", wpis.blad) : pustyKomunikat("Wczytuję stan Danaco Too…", "info")] };
  const main = tablica(d.jednostki).find((j) => j.jednostka === "danaco-too.service") || {};
  const accounts = (d.rdzen && d.rdzen.modelAccounts) || null;
  const core = d.zdrowie && d.zdrowie.ok;
  const headline = ["rdzeń " + (core ? "działa" : "nie odpowiada"), "wydanie " + ((d.wydania && d.wydania.wersja) || "—"), accounts ? "konta " + accounts.available + " z " + accounts.total : null].filter(Boolean).join(" · ");
  return {
    statystyki: [],
    tresc: [
      formularz.blad ? komunikat("uwaga", formularz.blad) : null,
      formularz.info ? komunikat("info", formularz.info) : null,
      areaSummary("danaco-too", [
        { id: "rdzen", label: "Rdzeń", value: core ? "Działa" : "Nie odpowiada", hint: d.zdrowie && d.zdrowie.version ? "wersja " + d.zdrowie.version : null, state: core ? null : { level: "krytyczne", text: "Wymaga reakcji" } },
        { id: "wydanie", label: "Wydanie aplikacji", value: (d.wydania && d.wydania.wersja) || "—", hint: tablica(d.wydania && d.wydania.pliki).length + " plików" },
        { id: "konta", label: "Konta modelu", value: accounts ? accounts.available + " z " + accounts.total : ((d.konta_pomiar && d.konta_pomiar.available) ?? "—") + "", hint: accounts ? (accounts.mode === "zdegradowany" ? "tryb zdegradowany" : "rotacja aktywna") : "pomiar", state: accounts && accounts.mode === "zdegradowany" ? { level: "uwaga", text: "Brak konta" } : null },
        { id: "usluga", label: "Usługa", value: (STANY_JEDNOSTEK[main.stan] || [null, "—"])[1], hint: main.od ? "od " + dataZUnixToo(main.od) : null },
      ], "Stan Danaco Too", headline),
      tooUnitsList(d, ctx), tooConnection(d, ctx), tooChat(d, ctx), tooAccounts(d, ctx), tooReleases(d), tooLog(d),
    ],
  };
}
