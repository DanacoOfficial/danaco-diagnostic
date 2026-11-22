// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { h } from "../../common/dom-tree.js";
import { dataGodzina, pobierz, tablica } from "../../common/formatting.js";
import { OPISY } from "../../common/descriptions.js";
import { pobierzOdczytZarzadzania, wpisZarzadzania } from "../../common/management.js";
import { kolejnoscSerwerow, kontekstSerwera, wylaczony } from "../../common/servers.js";
import { notatkaNapraw } from "../../common/for-areas.js";
import { plakietka } from "../badge/badge.js";
import { komunikat } from "../message/message.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { otworzOknoAkcji } from "../repair-window/repair-window.js";
import { section } from "../section/section.js";
import { dataTable } from "../data-table/data-table.js";
import { nazwaZadania, zadaniaZStanu } from "../tasks/tasks.js";
import { tskActions, tskBulk, tskDetails, tskRow } from "../tasks/tasks-view.js";
import { kluczSynchronizacji } from "./automations-loading.js";
import { areaExpand, areaKey, areaList, areaOptions, areaResource, areaSection, areaStateOptions, areaSummary, areaToken } from "../services/area-list.js";

/* ---------- Automatyzacje i synchronizacje (pakiet na żądanie „obszary”): synchronizacja danaco-config serwer ↔ GitHub ↔ drugi serwer ze złożeniem miejsc Code CLI
   (odczyt „config-synchronizacja”, akcja „synchronizuj-konfiguracje”) oraz automatyczne naprawy i synchronizacje z harmonogramem (timery Danaco ze stanu serwera: włącz, wyłącz,
   uruchom teraz — istniejące akcje zadań; zbiorczo jednym oknem potwierdzenia). Klasy z przedrostkiem „automatyzacje-”. ---------- */
const RODZAJE_AUTOMATYZACJI = [
  ["naprawa", "Naprawa", /orphans|cleanup|czysc|permissions|retention|directory-check|repair|napraw/],
  ["synchronizacja", "Synchronizacja", /sync|synchroniz|auto-update|model-accounts|secrets-index|certs|cron|update|aktualiz/],
  ["kopia", "Kopia", /backup|kopia/],
  ["kontrola", "Kontrola", /monitor|check|kontrol|report|raport|counter/],
];
const ODSWIEZANIE_SYNCHRONIZACJI_MS = 60000;

OPISY.kolumny.synchronizacja = {
  serwer: "Serwer i zatwierdzenie konfiguracji, na którym stoi jego klon danaco-config.",
  github: "Ile zatwierdzeń ten klon ma ponad GitHub (do wysłania) i ile mu brakuje (do pobrania).",
  miejsca: "Miejsca Code CLI, których pliki zmieniły się po ostatnim złożeniu (do złożenia).",
  stan: "Zgodny: nic do zrobienia. Do synchronizacji: plan kroków w oknie skutków. Wymaga decyzji: ręczne zmiany albo rozjechana historia.",
  akcja: "Synchronizuj: wysłanie, pobranie i złożenie miejsc po kolei, z oknem skutków i dziennikiem.",
};

function rodzajAutomatyzacji(z) {
  const nazwa = nazwaZadania(z);
  return RODZAJE_AUTOMATYZACJI.find(([, , wzor]) => wzor.test(nazwa)) || null;
}

function pobierzSynchronizacje(serwer, zZdalnym) {
  pobierzOdczytZarzadzania(serwer, "config-synchronizacja", zZdalnym ? { pobierz: true } : {}, kluczSynchronizacji(serwer));
}

function kontekstSynchronizacji(serwer, d) {
  return {
    serwer, akcja: "synchronizuj-konfiguracje", cel: {}, kicker: "Automatyzacje", tytul: "Zsynchronizować konfigurację na serwerze " + serwer + "?", przycisk: "Synchronizuj",
    fakty: [["Serwer", serwer], ["Zatwierdzenie", d && d.head ? d.head.commit + " " + d.head.temat : null]],
    coSieStanie: tablica(d && d.plan).length ? tablica(d.plan) : ["Usługa pobierze stan GitHuba i wykona tylko potrzebne kroki."],
    ryzyko: { poziom: "srednie", powod: "Zmienia konfigurację Code CLI używaną przez nowe sesje." },
    cofniecie: "Częściowo: zmiany cofa się w Danaco Config › Historia zmian; zatwierdzenie sprzed pobrania jest w wyniku.", ostrzezenia: [],
    poSukcesie: () => pobierzSynchronizacje(serwer, false),
  };
}

/* Wiersz synchronizacji jednego serwera; odczyt idzie przy pierwszym rysowaniu i co minutę. */
function wierszSynchronizacji(serwer) {
  const w = wpisZarzadzania(kluczSynchronizacji(serwer));
  if (!w.pobrano && !w.trwa && app.sesja && app.tryb === "na-zywo") pobierzSynchronizacje(serwer, false);
  else if (w.pobrano && !w.trwa && Date.now() - w.pobrano > ODSWIEZANIE_SYNCHRONIZACJI_MS) pobierzSynchronizacje(serwer, false);
  const d = w.dane;
  const przeszkody = tablica(d && d.przeszkody);
  const doZrobienia = !!d && tablica(d.plan).length > 0;
  const [poziom, tekst] = !d ? ["neutralna", w.blad ? "Błąd odczytu" : "Sprawdzam…"] : (doZrobienia ? ["info", "Do synchronizacji"] : (przeszkody.length ? ["uwaga", "Wymaga decyzji"] : ["ok", "Zgodny"]));
  return { id: serwer, name: serwer, w, d, przeszkody, doZrobienia, poziom, tekst, blokada: kontekstSerwera(serwer).blokada };
}

function tabelaSynchronizacji(ctx) {
  const rows = kolejnoscSerwerow().filter((n) => !wylaczony(pobierz(app.stan, "serwery", n))).map(wierszSynchronizacji);
  const key = areaKey(ctx, "automatyzacje-synchronizacja");
  return dataTable({
    key, label: "Synchronizacja konfiguracji serwerów", rows, rowLabel: (r) => r.name, emptyText: "Brak serwerów do sprawdzenia.",
    columns: [
      { id: "sserwer", label: "Serwer", priority: 1, main: true, value: (r) => r.name, render: (r) => [h("span", { klasa: "table-nazwa-wiersza" }, r.name), r.d && r.d.head ? h("code", { klasa: "automations-commit" }, r.d.head.commit + " · " + r.d.head.temat) : null] },
      { id: "sstan", label: "Stan", priority: 1, value: (r) => r.tekst, render: (r) => [plakietka(r.poziom, r.tekst, r.przeszkody.join(" ") || (r.w.blad || null)), r.przeszkody.map((p, i) => h("span", { klasa: "automations-przeszkoda", klucz: "przeszkoda|" + i }, p))] },
      { id: "sgithub", label: "GitHub +/−", priority: 2, value: (r) => r.name, render: (r) => { const pub = (r.d && r.d.publikacja) || {}; return r.d ? (pub.przed === null || pub.za === null ? "brak porównania" : "+" + pub.przed + " / −" + pub.za) : "—"; } },
      { id: "smiejsca", label: "Do złożenia", priority: 3, value: (r) => r.name, render: (r) => (r.d ? h("span", { opis: tablica(r.d.do_zlozenia).map((m) => m.miejsce + ": " + m.powod).join("; ") || "Wszystkie miejsca złożone z aktualnych plików." }, String(tablica(r.d.do_zlozenia).length) + " z " + r.d.miejsca_zlozone) : "—") },
    ],
    actions: (r) => ({
      main: { label: "Synchronizuj", icon: "odswiez", opis: "Wysłanie, pobranie i złożenie miejsc po kolei; najpierw okno skutków z planem.", attrs: { "aria-disabled": r.doZrobienia && !r.blokada ? null : "true" },
        onclick: () => { if (r.blokada) return; if (!r.doZrobienia) return; otworzOknoAkcji(kontekstSynchronizacji(r.name, r.d)); } },
      more: [],
    }),
  });
}

export function trescAutomatyzacje(ctx) {
  const tasks = zadaniaZStanu(ctx.st).filter((z) => z.grupa === "danaco").map((z) => [z, rodzajAutomatyzacji(z)]).filter(([, r]) => r);
  const rows = tasks.map(([z, kind]) => Object.assign(tskRow(z), { kind: kind[0], kindLabel: kind[1] }));
  const d = wpisZarzadzania(kluczSynchronizacji(ctx.nazwa)).dane;
  const servers = kolejnoscSerwerow().filter((n) => !wylaczony(pobierz(app.stan, "serwery", n)));
  const syncBusy = servers.some((n) => wpisZarzadzania(kluczSynchronizacji(n)).trwa);
  const syncErrors = servers.map((n) => [n, wpisZarzadzania(kluczSynchronizacji(n)).blad]).filter(([, b]) => b);
  const key = areaKey(ctx, "automatyzacje");
  const resource = areaResource(ctx, rows, null);
  const errors = rows.filter((r) => r.task.wynik === "blad").length;
  const columns = [
    { id: "zadanie", label: "Zadanie", priority: 1, sortable: true, main: true, value: (r) => r.name, render: (r) => [h("a", { href: "#/serwer/" + ctx.nazwa + "/tasks/" + encodeURIComponent(r.task.zadanie), klasa: "table-nazwa-wiersza" }, r.name), r.task.opis ? h("span", { klasa: "automations-opis" }, r.task.opis) : null] },
    { id: "stan", label: "Stan", priority: 1, sortable: true, value: (r) => r.rank, render: (r) => [plakietka(r.level, r.text, null), r.task.ostatnie ? h("span", { klasa: "automations-opis" }, "ostatnio " + dataGodzina(r.task.ostatnie)) : null] },
    { id: "rodzaj", label: "Rodzaj", priority: 2, sortable: true, value: (r) => r.kindLabel, render: (r) => r.kindLabel },
    { id: "harmonogram", label: "Harmonogram", priority: 3, sortable: true, value: (r) => r.task.harmonogram || "", render: (r) => r.task.harmonogram || "—" },
  ];
  const dimensions = [
    { id: "rodzaj", label: "Rodzaj", value: (r) => r.kind, options: areaOptions(rows, (r) => r.kind, (v) => (RODZAJE_AUTOMATYZACJI.find((x) => x[0] === v) || [v, v])[1]) },
    { id: "stan", label: "Stan", value: (r) => areaToken(r.text), options: areaStateOptions(rows, (r) => r.level, (r) => r.text) },
  ];
  const list = () => areaList({
    key, ctx, items: rows, label: "Automatyczne naprawy i synchronizacje serwera " + ctx.nazwa, defaultSort: "stan", columns, dimensions, emptyText: "Ten serwer nie przekazał zadań Danaco z harmonogramem.", step: 20,
    text: (r) => r.name + " " + (r.task.opis || "") + " " + r.kindLabel, rowLabel: (r) => r.name, select: true, bulk: (chosen) => tskBulk(ctx, key, chosen), actions: tskActions(ctx),
    expand: areaExpand("szczegóły zadania", (r) => tskDetails(ctx, r), 240),
  });
  const syncState = !d ? "—" : (tablica(d.plan).length ? "do synchronizacji" : (tablica(d.przeszkody).length ? "decyzja" : "zgodna"));
  return {
    statystyki: [],
    tresc: [
      notatkaNapraw(ctx),
      areaSummary("automatyzacje", [
        { id: "razem", label: "Automatyzacje", value: rows.length, hint: "Zadania Danaco z harmonogramem: naprawy, synchronizacje, kopie i kontrole." },
        { id: "wylaczone", label: "Wyłączone", value: rows.filter((r) => !r.task.wlaczone).length },
        { id: "bledy", label: "Z błędem", value: errors, state: errors ? { level: "krytyczne", text: "Wymaga reakcji" } : { level: "ok", text: "Brak" } },
        { id: "konfiguracja", label: "Konfiguracja", value: syncState, state: d && (tablica(d.plan).length || tablica(d.przeszkody).length) ? { level: "uwaga", text: "Do uwagi" } : null },
      ], "Stan automatyzacji", [rows.length + " automatyzacji", errors ? errors + " z błędem" : null, "konfiguracja: " + syncState].filter(Boolean).join(" · ")),
      section({
        key: "automatyzacje-synchronizacja", title: "Synchronizacja konfiguracji (danaco-config)",
        subtitle: "Klon na każdym serwerze względem GitHuba: zatwierdzenia do wysłania (+) i do pobrania (−), miejsca Code CLI do złożenia. „Synchronizuj” robi tylko potrzebne kroki, bez scalania.",
        actions: h("button", {
          type: "button", klasa: "button button-obrys button-maly", "data-akcja": "sync-check", klucz: "automatyzacje|pobierz-zdalny", "aria-disabled": syncBusy ? "true" : null,
          opis: "Odświeża kopię gałęzi z GitHuba na każdym serwerze (git fetch: tylko odnośniki, pliki się nie zmieniają) i liczy różnice od nowa.",
          onclick: () => { if (syncBusy) return; for (const n of servers) pobierzSynchronizacje(n, true); },
        }, syncBusy ? "Sprawdzam…" : "Sprawdź GitHub"),
      }, syncErrors.length ? komunikat("uwaga", "Nie udało się odczytać: " + syncErrors.map(([n, b]) => n + ": " + b).join("; ")) : null, tabelaSynchronizacji(ctx),
      h("p", { klasa: "automations-dalej", klucz: "automatyzacje|historia" }, linkStrzalka("Historia zmian konfiguracji i cofanie", "#/danaco-config/zmiany"))),
      areaSection({ key: "automatyzacje", title: "Automatyczne naprawy i synchronizacje", subtitle: "Zadania Danaco z harmonogramem na serwerze " + ctx.nazwa + ": włączanie i wyłączanie harmonogramu oraz uruchomienie poza kolejką, zawsze przez okno potwierdzenia." },
        resource, { what: "listę automatyzacji", emptyWhat: "automatyzacji", height: 200 }, list),
      !app.sesja ? h("div", { klucz: "automatyzacje|sesja" }, komunikat("info", "Zaloguj się, żeby zobaczyć synchronizację.")) : null,
    ],
  };
}
