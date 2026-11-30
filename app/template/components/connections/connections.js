// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { h } from "../../common/dom-tree.js";
import { dataGodzina, ilosc, liczba, tablica, tekstLub } from "../../common/formatting.js";
import { OPISY } from "../../common/descriptions.js";
import { adresObszaru } from "../../common/routes.js";
import { notatkaNapraw } from "../../common/for-areas.js";
import { komunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { przyciskAkcji } from "../button/button.js";
import { otworzOknoAkcji } from "../repair-window/repair-window.js";
import { wykonajNaprawe } from "../bulk-selection/bulk-selection.js";
import { section } from "../section/section.js";
import { factList } from "../fact-list/fact-list.js";
import { testujPolaczenia, wynikTestuPolaczen } from "./connections-loading.js";
import { areaBulkButton, areaListEntryResource, areaExpand, areaKey, areaList, areaOptions, areaRank, areaSection, areaStateOptions, areaSummary, areaToken } from "../services/area-list.js";

/* ---------- Połączenia (pakiet na żądanie „obszary”): lista połączeń serwera ze stanem z testu na żywo (problemy najpierw), „Napraw wszystkie” i naprawa pojedyncza lub zbiorcza
   jednym oknem potwierdzenia. Naprawa idzie zwykłą drogą akcji „napraw-polaczenia” (przygotuj → okno skutków → wykonaj): usługa sama testuje, naprawia z zamkniętej listy,
   testuje ponownie i oddaje dziennik kroków. Klasy z przedrostkiem „polaczenia-”. ---------- */
const AKCJA_NAPRAWY_POLACZEN = "napraw-polaczenia";
const STANY_POLACZEN = { ok: ["ok", "Działa"], uwaga: ["uwaga", "Nie odpowiada"], blad: ["krytyczne", "Nie działa"] };
const ostatnieNaprawyPolaczen = new Map();

OPISY.kolumny.polaczenia = {
  polaczenie: "Pod nazwą: grupa i cel połączenia (konto i serwer, adres albo usługa i port). Co jest sprawdzane: SSH i sieć prywatna do drugiego serwera, tunel, komputer właściciela, usługi sieciowe tego serwera i Danaco Too.",
  stan: "Wynik ostatniego testu: działa, nie odpowiada (do decyzji, bez automatu) albo nie działa.",
  wynik: "Co zwrócił test: opis odpowiedzi albo błędu (bez haseł i tokenów).",
  czas: "Ile trwał test połączenia.",
  naprawa: "Co zrobi naprawa z zamkniętej listy; połączenia bez automatu mają radę, co sprawdzić.",
  akcja: "Napraw: test → naprawa → ponowny test, zawsze przez okno skutków.",
};

function kontekstNaprawyPolaczen(serwer, p) {
  const jedno = !!p;
  return {
    serwer, akcja: AKCJA_NAPRAWY_POLACZEN, cel: jedno ? { polaczenie: p.id } : {}, kicker: "Połączenia",
    tytul: jedno ? "Naprawić połączenie: " + p.nazwa + "?" : "Naprawić niedziałające połączenia?", przycisk: jedno ? "Napraw" : "Napraw wszystkie",
    fakty: [["Serwer", serwer]].concat(jedno ? [["Połączenie", p.nazwa], ["Wynik testu", p.wynik]] : []),
    coSieStanie: ["Usługa testuje połączenia jeszcze raz, naprawia niedziałające naprawą z zamkniętej listy i testuje je ponownie.", "Dziennik kroków pokaże się po wykonaniu i trafi do dziennika napraw."],
    ryzyko: { poziom: jedno && p.naprawa ? p.naprawa.ryzyko : "srednie", powod: "Restart tunelu albo usługi przerywa na kilka sekund jej połączenia." },
    cofniecie: "Restartów nie trzeba cofać; przywrócone klucze i ustawienia SSH pochodzą ze wzorca dostępu.", ostrzezenia: [],
    tytulSukcesu: "Naprawa połączeń wykonana",
    poSukcesie: (dane) => { ostatnieNaprawyPolaczen.set(serwer, { czas: new Date().toISOString(), komunikat: dane.komunikat, wiersze: tablica(dane.wiersze) }); testujPolaczenia(serwer, true); },
  };
}

function conRow(p) {
  const known = STANY_POLACZEN[p.stan] || STANY_POLACZEN.blad;
  return { id: areaToken(p.id), name: tekstLub(p.nazwa, "połączenie"), p, level: known[0], text: known[1], rank: areaRank(known[0]) };
}

function conName(row) {
  const p = row.p;
  return [h("span", { klasa: "table-nazwa-wiersza" }, row.name), h("span", { klasa: "connections-grupa" }, p.grupa + " · ", h("code", { klasa: "connections-cel" }, p.cel))];
}

function conRepair(row) {
  const p = row.p;
  if (p.stan === "ok") return "—";
  return p.naprawa ? h("span", { opis: p.naprawa.opis }, p.naprawa.nazwa || p.naprawa.opis) : h("span", { klasa: "connections-rada" }, p.rada || "Bez automatycznej naprawy.");
}

function conActions(ctx) {
  return (row) => {
    const p = row.p;
    if (p.stan === "ok" || !p.naprawa) return { main: null, more: [] };
    return { main: { label: "Napraw", icon: "odswiez", opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : "Test → naprawa → ponowny test tego połączenia; najpierw okno skutków.", onclick: () => otworzOknoAkcji(kontekstNaprawyPolaczen(ctx.nazwa, p)) }, more: [] };
  };
}

function conDetails(row) {
  const p = row.p;
  return [factList({
    key: "polaczenie-" + row.id, label: "Szczegóły połączenia " + row.name,
    items: [
      { id: "stan", label: "Stan", value: row.text, state: { level: row.level, text: row.text } },
      { id: "grupa", label: "Grupa", value: p.grupa },
      { id: "cel", label: "Cel", value: p.cel, mono: true, copy: true },
      { id: "wynik", label: "Wynik testu", value: p.wynik },
      { id: "czas", label: "Czas testu", value: Number.isFinite(p.czas_ms) ? liczba(p.czas_ms, p.czas_ms < 10 ? 1 : 0) + " ms" : null },
      { id: "naprawa", label: "Naprawa", value: p.stan === "ok" ? null : (p.naprawa ? p.naprawa.opis : (p.rada || "Bez automatycznej naprawy.")), hint: p.naprawa ? "Ryzyko: " + p.naprawa.ryzyko : null },
    ],
  })];
}

function conLog(serwer) {
  const n = ostatnieNaprawyPolaczen.get(serwer);
  if (!n) return null;
  return section({ key: "polaczenia-dziennik", title: "Ostatnia naprawa", subtitle: dataGodzina(n.czas) + " — " + (n.komunikat || ""), collapsible: true, collapsed: false },
    h("ol", { klasa: "connections-dziennik", klucz: "polaczenia|dziennik" }, n.wiersze.map((w, i) => h("li", { klucz: "pd|" + i }, w))),
    h("p", { klasa: "connections-dalej", klucz: "polaczenia|historia" }, linkStrzalka("Historia wszystkich napraw", adresObszaru(serwer, "naprawy"))));
}

export function trescPolaczenia(ctx) {
  const w = wynikTestuPolaczen(ctx.nazwa);
  if (!w.pobrano && !w.trwa) testujPolaczenia(ctx.nazwa, false);
  const list = tablica(w.dane && w.dane.polaczenia);
  const rows = list.map(conRow);
  const bad = list.filter((p) => p.stan !== "ok");
  const repairable = bad.filter((p) => p.naprawa);
  const key = areaKey(ctx, "polaczenia");
  const resource = areaListEntryResource({ dane: w.dane ? list : null, blad: w.blad, trwa: w.trwa, pobrano: w.pobrano }, () => testujPolaczenia(ctx.nazwa, true), (l) => l.length === 0);
  const columns = [
    { id: "polaczenie", label: "Połączenie", priority: 1, sortable: true, main: true, value: (r) => r.name, render: (r) => conName(r) },
    { id: "stan", label: "Stan", priority: 1, sortable: true, value: (r) => r.rank, render: (r) => plakietka(r.level, r.text, null) },
    { id: "wynik", label: "Wynik", priority: 2, value: (r) => r.p.wynik, render: (r) => r.p.wynik || "—" },
    { id: "naprawa", label: "Naprawa", priority: 3, value: (r) => "", render: conRepair },
    { id: "czas", label: "Czas", priority: 4, numeric: true, sortable: true, value: (r) => r.p.czas_ms, render: (r) => (Number.isFinite(r.p.czas_ms) ? liczba(r.p.czas_ms, r.p.czas_ms < 10 ? 1 : 0) + " ms" : "—") },
  ];
  const dimensions = [
    { id: "stan", label: "Stan", value: (r) => areaToken(r.text), options: areaStateOptions(rows, (r) => r.level, (r) => r.text) },
    { id: "grupa", label: "Grupa", value: (r) => areaToken(r.p.grupa || "brak"), options: areaOptions(rows, (r) => r.p.grupa || "brak", (v) => (v === "brak" ? "Bez grupy" : v)) },
  ];
  const listNode = () => areaList({
    key, ctx, items: rows, label: "Połączenia serwera " + ctx.nazwa, defaultSort: "stan", columns, dimensions, emptyText: "Brak połączeń do sprawdzenia.", step: 20,
    text: (r) => r.name + " " + (r.p.grupa || "") + " " + (r.p.cel || "") + " " + (r.p.wynik || ""), rowLabel: (r) => r.name, select: true, actions: conActions(ctx), expand: areaExpand("szczegóły połączenia", conDetails, 200),
    bulk: (chosen) => [areaBulkButton({
      id: "napraw", label: "Napraw", verb: "Napraw", what: "połączeń", ctx, tableKey: key, parallel: 1, title: (n) => "Naprawić " + ilosc(n, "połączenie", "połączenia", "połączeń") + "?", name: (r) => r.name,
      effects: ["Usługa testuje połączenia jeszcze raz, naprawia niedziałające naprawą z zamkniętej listy i testuje je ponownie.", "Restart tunelu albo usługi przerywa na kilka sekund jej połączenia."],
      risk: { level: "srednie", reason: "Restart tunelu albo usługi przerywa na kilka sekund jej połączenia." }, reversible: { value: "partly", note: "Restartów nie trzeba cofać; przywrócone klucze i ustawienia SSH pochodzą ze wzorca dostępu." },
      eligible: (r) => (r.p.stan !== "ok" && r.p.naprawa ? true : (r.p.stan === "ok" ? "Połączenie działa." : "Bez automatycznej naprawy.")),
      run: (r) => wykonajNaprawe(ctx.nazwa, AKCJA_NAPRAWY_POLACZEN, { polaczenie: r.p.id }), doneText: (n) => "Naprawiono połączenia: " + n,
    }, chosen)],
  });
  const actions = h("div", { klasa: "connections-przyciski", klucz: "polaczenia|przyciski" },
    przyciskAkcji({
      klucz: "polaczenia|testuj", tekst: w.trwa ? "Testuję…" : "Testuj ponownie", ikona: "odswiez", maly: true, wariant: "button-obrys", dostepna: !w.trwa,
      powodBlokady: "Test właśnie trwa.", opis: "Sprawdza wszystkie połączenia tego serwera od nowa. Niczego nie zmienia i nie trafia do dziennika napraw.", dziala: () => testujPolaczenia(ctx.nazwa, true),
    }),
    przyciskAkcji({
      klucz: "polaczenia|napraw-wszystkie", tekst: "Napraw wszystkie", maly: true, wariant: null, dostepna: !ctx.blokada && repairable.length > 0 && !w.trwa,
      powodBlokady: ctx.blokada || (w.trwa ? "Test właśnie trwa." : "Nie ma niedziałających połączeń z automatyczną naprawą."),
      opis: "Jedno kliknięcie: test → naprawa każdego niedziałającego połączenia → ponowny test, z dziennikiem kroków. Najpierw okno skutków.", dziala: () => otworzOknoAkcji(kontekstNaprawyPolaczen(ctx.nazwa, null)),
    }));
  const headline = list.length ? [ilosc(list.length, "połączenie", "połączenia", "połączeń"), bad.length ? bad.length + " nie działa" : "wszystkie działają", repairable.length ? repairable.length + " do naprawy" : null].filter(Boolean).join(" · ") : (w.trwa ? "testuję połączenia…" : "brak wyniku testu");
  return {
    statystyki: [],
    tresc: [
      notatkaNapraw(ctx),
      areaSummary("polaczenia", [
        { id: "polaczenia", label: "Połączenia", value: list.length ? list.length : "—", hint: "Ile połączeń sprawdza test tego serwera." },
        { id: "niedziala", label: "Nie działa", value: list.length ? bad.length : "—", state: bad.length ? { level: "krytyczne", text: "Wymaga reakcji" } : null },
        { id: "donaprawy", label: "Do naprawy", value: list.length ? repairable.length : "—", hint: "Niedziałające połączenia z gotową naprawą z zamkniętej listy." },
      ], "Stan połączeń", headline),
      w.blad ? komunikat("krytyczne", "Test się nie udał: " + w.blad + (ctx.nazwa ? " Gdy serwer " + ctx.nazwa + " nie odpowiada, otwórz panel na drugim serwerze." : "")) : null,
      conNoAutoRepair(bad, repairable) ? komunikat("uwaga", "Niedziałające połączenia nie mają automatycznej naprawy — rada jest w kolumnie Naprawa.") : null,
      areaSection({
        key: "polaczenia", title: "Połączenia", actions,
        subtitle: "Test na żywo: SSH i sieć prywatna do drugiego serwera, tunel, komputer właściciela, serwer SSH, DNS, GitHub, Caddy i Danaco Too (API i WebSocket)." + (w.dane && w.dane.sprawdzono ? " Sprawdzono: " + dataGodzina(w.dane.sprawdzono) + "." : ""),
      }, resource, { what: "wynik testu połączeń", emptyWhat: "połączeń do sprawdzenia", height: 160 }, listNode),
      conLog(ctx.nazwa),
    ],
  };
}

function conNoAutoRepair(bad, repairable) {
  return bad.length > 0 && repairable.length === 0;
}
