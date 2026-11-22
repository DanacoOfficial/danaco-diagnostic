// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { dataGodzina, ms, tablica, tekstLub, wiek, wiekOd } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresAlarmu, adresObszaru, idAlarmu } from "../../common/routes.js";
import { OBSZARY_ALARMOW, POZIOM_PLAKIETKI } from "../../common/for-areas.js";
import { kolejnoscSerwerow, kontekstSerwera } from "../../common/servers.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { wpisZarzadzania } from "../../common/management.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { section } from "../section/section.js";
import { queryTabs } from "../page-tabs/page-tabs.js";
import { factList } from "../fact-list/fact-list.js";
import { actionMenu } from "../action-menu/action-menu.js";
import { plakietka } from "../badge/badge.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { otworzOknoAkcji } from "../repair-window/repair-window.js";
import { ETYKIETY_ALARMOW, KOLEJNOSC_ALARMOW, adresElementuAlarmu, alarmyPosortowane } from "../alarm/alarm.js";
import {
  CZASY_WYCISZENIA_ALARMU, alarmyDzialaniaKarty, alarmyDzialaniaKluczOdczytu, alarmyDzialaniaSerweryHistorii, koniecWyciszeniaTekst,
  kontekstWyciszeniaAlarmu, kontekstZdjeciaWyciszeniaAlarmu, plakietkaWyciszenia, wyciszenieAlarmu,
} from "../alert-actions/alert-actions.js";
import { kontekstPozycjiKolejki, sekcjaKolejki } from "../repair-center/repair-center-loading.js";
import { najwyzszeRyzyko, opisCofniecia, powodBlokadyZatwierdzeniaZbiorczego } from "../repair-queue/repair-queue-model.js";
import { areaApproveQueueItem, areaBulkConfirm, areaChoice, areaEntryView, areaGuard, areaParam, areaRunAction, areaSafeId } from "./area-kit.js";

/* ---------- Alarmy (pakiet „obszary”): tabela z grupowaniem po obszarze albo serwerze, filtry, zaznaczanie i działania zbiorcze w jednym oknie, historia ----------
   Dane trwających alarmów pochodzą ze stanu serwera (bez osobnego pobierania), historia z odczytu „alarmy-historia” (Resource). Zakres: bieżący serwer albo wszystkie (`?serwer=wszystkie`),
   grupowanie w `?rodzaj=` (obszar, serwer, brak), filtry w `?f=`, karta w `?karta=` (trwające, historia). Wyciszenie i naprawy z kolejki idą istniejącymi akcjami usługi. */
const ALARMS_TABS = [{ id: "trwajace", label: "Trwające" }, { id: "historia", label: "Historia" }];
const ALARMS_LEVELS = [["krytyczny", "Krytyczne"], ["ostrzezenie", "Ostrzeżenia"], ["informacja", "Informacje"]];
const ALARMS_GROUPS = [["obszar", "Obszar"], ["serwer", "Serwer"], ["brak", "Bez grup"]];
const ALARMS_SCOPE = [["biezacy", "Ten serwer"], ["wszystkie", "Wszystkie"]];
const ALARMS_TEXT_MAX = 90;

function alarmsAllScope() {
  return areaParam("serwer") === "wszystkie";
}

function alarmsServers(ctx) {
  if (!alarmsAllScope()) return [ctx.nazwa];
  const names = kolejnoscSerwerow().filter((n) => { const c = kontekstSerwera(n); return !c.wylaczony && !!c.st; });
  return names.length ? names : [ctx.nazwa];
}

/* Naprawa z kolejki przypisana do alarmu: gotowa do zatwierdzenia albo już w toku. */
function alarmsRepairOf(a, server, st) {
  const link = a.naprawa;
  const queue = sekcjaKolejki(st);
  if (!link || !queue) return { item: null, busy: false };
  if (link.state !== "ready") return { item: null, busy: true };
  const found = queue.ready.find((x) => x.id === link.id);
  return { item: found ? Object.assign({}, found, { server: found.server || server }) : null, busy: false };
}

function alarmsRows(servers) {
  const used = new Set();
  const rows = [];
  for (const server of servers) {
    const ctx = kontekstSerwera(server);
    if (!ctx.st) continue;
    for (const a of alarmyPosortowane(ctx.st)) {
      const repair = alarmsRepairOf(a, server, ctx.st);
      rows.push({
        id: areaSafeId(server + ":" + idAlarmu(a), used), server, ctx, a, level: a.poziom, rank: KOLEJNOSC_ALARMOW[a.poziom] === undefined ? 9 : KOLEJNOSC_ALARMOW[a.poziom],
        area: typeof a.obszar === "string" && a.obszar ? a.obszar : "inne", areaLabel: OBSZARY_ALARMOW[a.obszar] || tekstLub(a.obszar, "Inne"),
        text: tekstLub(a.tekst, "Alarm bez opisu."), since: ms(a.od), muted: wyciszenieAlarmu(a), element: adresElementuAlarmu(server, a, ctx.st), repair: repair.item, repairBusy: repair.busy,
      });
    }
  }
  return rows;
}

function alarmsShort(text) {
  return text.length > ALARMS_TEXT_MAX ? text.slice(0, ALARMS_TEXT_MAX - 1) + "…" : text;
}

function alarmsRowName(row, withServer) {
  return alarmsShort(row.text) + (withServer ? " · " + row.server : "");
}

/* ---------- Działania na jednym alarmie ---------- */
function alarmsMuteItems(row) {
  if (typeof row.a.id !== "string" || !row.a.id) return [];
  if (row.muted) return [{ id: "unmute", label: "Zdejmij wyciszenie", onclick: areaGuard(row.ctx, () => otworzOknoAkcji(kontekstZdjeciaWyciszeniaAlarmu(row.a, row.server))) }];
  return CZASY_WYCISZENIA_ALARMU.map((c) => ({ id: "mute-" + c.na, label: "Wycisz: " + c.tekst, onclick: areaGuard(row.ctx, () => otworzOknoAkcji(kontekstWyciszeniaAlarmu(row.a, row.server, c))) }));
}

function alarmsRowActions(row) {
  const details = { label: "Szczegóły", icon: "strzalka", href: adresAlarmu(row.server, row.a) };
  if (row.repair) {
    return {
      main: { label: "Zatwierdź naprawę", icon: "ok", attrs: { "data-naprawa": row.repair.id }, onclick: areaGuard(row.ctx, () => otworzOknoAkcji(kontekstPozycjiKolejki(row.repair))) },
      more: [{ id: "details", label: details.label, href: details.href }].concat(alarmsMuteItems(row)),
    };
  }
  return { main: details, more: alarmsMuteItems(row) };
}

/* ---------- Działania zbiorcze: wyciszenie na czas, zdjęcie wyciszenia, zatwierdzenie napraw z kolejki ---------- */
function alarmsBulkMute(chosen, time, withServer) {
  return areaBulkConfirm({
    verb: "Wycisz", title: "Wyciszyć zaznaczone alarmy?", noun: "alarmów", concurrency: 4,
    items: chosen.map((row) => ({
      id: row.id, label: alarmsRowName(row, withServer),
      skip: row.ctx.blokada || (typeof row.a.id !== "string" || !row.a.id ? "brak stałego identyfikatora" : null),
      change: { before: row.muted ? "wyciszony do " + koniecWyciszeniaTekst(row.muted) : "aktywny", after: "wyciszony na " + time.opis },
      run: () => areaRunAction(row.server, "wycisz-alarm", { alarm: row.a.id, na: time.na }),
    })),
    effects: ["Alarmy zostaną na liście z dopiskiem „wyciszony”.", "Do końca wyciszenia (" + time.opis + ") diagnostyka nie wyśle o nich e-maila ani powiadomienia na telefon."],
    risk: { level: "srednie", reason: "O krytycznym problemie nie dostaniesz wiadomości, dopóki wyciszenie trwa." },
    reversible: { value: "yes", note: "Wyciszenie można zdjąć w każdej chwili, a samo wygasa o podanej godzinie." },
  });
}

function alarmsBulkUnmute(chosen, withServer) {
  return areaBulkConfirm({
    verb: "Zdejmij", title: "Zdjąć wyciszenie zaznaczonych alarmów?", noun: "alarmów", concurrency: 4,
    items: chosen.map((row) => ({
      id: row.id, label: alarmsRowName(row, withServer), skip: row.ctx.blokada || (row.muted ? null : "alarm nie jest wyciszony"),
      change: { before: "wyciszony", after: "aktywny" }, run: () => areaRunAction(row.server, "zdejmij-wyciszenie-alarmu", { alarm: row.a.id }),
    })),
    effects: ["Jeśli problem trwa, diagnostyka znów wyśle o nim e-mail i powiadomienie na telefon."],
    risk: { level: "niskie", reason: "Zdjęcie wyciszenia niczego nie zmienia w samym problemie." },
    reversible: { value: "yes", note: "Alarmy można wyciszyć jeszcze raz." },
  });
}

function alarmsBulkRepairs(chosen, withServer) {
  const ready = chosen.filter((row) => row.repair).map((row) => row.repair);
  return areaBulkConfirm({
    verb: "Zatwierdź", title: "Zatwierdzić przygotowane naprawy?", noun: "napraw", danger: false,
    items: chosen.map((row) => {
      const p = row.repair;
      const blocked = p ? powodBlokadyZatwierdzeniaZbiorczego(p) : "brak przygotowanej naprawy";
      return {
        id: row.id, label: p ? p.name + " — " + (p.plan && p.plan.command ? alarmsShort(String(p.plan.command)) : alarmsRowName(row, withServer)) : alarmsRowName(row, withServer),
        skip: row.ctx.blokada || (blocked === true ? null : blocked), change: p ? { before: "gotowa", after: "zatwierdzona" } : null, run: () => areaApproveQueueItem(p),
      };
    }),
    effects: ["Naprawy wykonują się po kolei; każda przechodzi tę samą ponowną kontrolę celu co zatwierdzenie pojedyncze.", "Po wykonaniu usługa sprawdza skutek każdej naprawy i zapisuje wynik w historii napraw.",
      "Cofnięcie: " + (ready.length ? ready.map(opisCofniecia).filter((v, i, all) => all.indexOf(v) === i).slice(0, 2).join(" ") : "zależnie od naprawy")],
    risk: { level: ready.length ? najwyzszeRyzyko(ready) : "niskie", reason: "Naprawy zmieniają usługi, zadania albo kontenery; wysokie ryzyko zatwierdza się tylko osobno." },
    reversible: { value: "partly", note: "Zależnie od naprawy: „Cofnij” jest przy naprawie w Centrum napraw, w sekcji „W toku i ostatnie”." },
  });
}

function alarmsBulkBar(chosen, key, withServer) {
  const withMuted = chosen.some((row) => row.muted);
  const withRepair = chosen.some((row) => row.repair);
  return [
    actionMenu({
      label: "Wycisz zaznaczone", key: "alarmy-wycisz-" + key,
      items: CZASY_WYCISZENIA_ALARMU.map((c) => ({ id: "bulk-mute-" + c.na, label: c.tekst, hint: c.opis, onclick: () => alarmsBulkMute(chosen, c, withServer) })),
    }),
    withMuted ? h("button", { type: "button", klasa: "button button-obrys button-maly", klucz: "bulk|zdejmij|" + key, "data-akcja": "alarm-bulk-unmute", onclick: () => alarmsBulkUnmute(chosen, withServer) }, "Zdejmij wyciszenie") : null,
    h("button", {
      type: "button", klasa: "button button-obrys button-maly", klucz: "bulk|naprawy|" + key, "data-akcja": "alarm-bulk-repairs", "aria-disabled": withRepair ? null : "true",
      opis: withRepair ? "Otwiera jedno okno ze wszystkimi przygotowanymi naprawami zaznaczonych alarmów." : "Żaden z zaznaczonych alarmów nie ma przygotowanej naprawy.",
      onclick: () => alarmsBulkRepairs(chosen, withServer),
    }, "Przygotuj naprawy"),
  ];
}

/* ---------- Tabela ---------- */
function alarmsExpandedBody(row) {
  const a = row.a;
  const items = [
    { id: "rada", label: "Co zrobić", value: typeof a.rada === "string" && a.rada ? a.rada : null },
    { id: "dotyczy", label: "Dotyczy", value: row.element ? row.element.tekst : "Obszar: " + row.areaLabel, href: row.element ? row.element.adres : null, linkLabel: "Otwórz" },
    { id: "od", label: "Początek", value: a.od ? dataGodzina(a.od) : null },
    { id: "wyciszenie", label: "Wyciszenie", value: row.muted ? "do " + koniecWyciszeniaTekst(row.muted) : null },
    { id: "naprawa", label: "Naprawa", value: row.repair ? row.repair.name : (row.repairBusy ? "w toku" : null), hint: row.repair ? opisCofniecia(row.repair) : null },
  ].filter((item) => item.value !== null && item.value !== undefined);
  return [factList({ key: "alarm-" + row.id, label: "Szczegóły alarmu", items }), alarmyDzialaniaKarty(a, row.server, row.ctx.st)];
}

function alarmsTable(key, rows, withServer, label, groupBy) {
  return dataTable({
    key, label, rows, groupBy, select: true, rowLabel: (row) => "alarm " + alarmsRowName(row, withServer), emptyText: "Brak alarmów.",
    columns: [
      { id: "poziom", label: "Poziom", priority: 1, sortable: true, value: (row) => row.rank, render: (row) => plakietka(POZIOM_PLAKIETKI[row.level] || "neutralna", ETYKIETY_ALARMOW[row.level] || "Alarm", OPISY.stany.alarm[row.level] || null) },
      { id: "alarm", label: "Alarm", priority: 1, main: true, sortable: true, value: (row) => row.text,
        render: (row) => [h("span", { klasa: "alarms-text" }, row.text), row.muted ? plakietkaWyciszenia(row.muted, "wyciszenie") : null, row.repairBusy ? plakietka("uwaga", "Naprawa w toku", null, "naprawa") : null] },
      ...(withServer ? [{ id: "serwer", label: "Serwer", priority: 2, sortable: true, value: (row) => row.server }] : []),
      { id: "obszar", label: "Obszar", priority: 3, sortable: true, value: (row) => row.areaLabel },
      { id: "od", label: "Trwa", priority: 3, sortable: true, numeric: true, value: (row) => (row.since === null ? null : -row.since), render: (row) => (row.a.od ? (wiekOd(row.a.od) || "chwilę") : "—") },
    ],
    rowState: (row) => (row.repairBusy ? "busy" : null), actions: alarmsRowActions,
    bulk: (chosen) => alarmsBulkBar(chosen, key, withServer),
    expand: { what: "szczegóły alarmu", height: 120, load: (row) => Promise.resolve(row), render: (row) => alarmsExpandedBody(row) },
  });
}

function alarmsGrouped(visible, group, withServer) {
  if (group === "brak") return alarmsTable("alarmy", visible, withServer, "Alarmy");
  const byServer = group === "serwer";
  /* Jedna tabela z jednym nagłówkiem kolumn; grupy to wiersze-separatory (najgorszy stan, licznik), rozwinięte domyślnie, także te z jednym alarmem. */
  return alarmsTable("alarmy", visible, withServer, "Alarmy", {
    key: (row) => (byServer ? row.server : row.area), label: (key, rows) => (byServer ? key : rows[0].areaLabel), state: (row) => ["critical", "warning", "info"][row.rank] || "unknown",
    minSize: 1, column: byServer ? "serwer" : "obszar", defaultOpen: true,
  });
}

function alarmsOptions(rows, valueOf, labelOf, order) {
  const labels = new Map();
  for (const row of rows) labels.set(String(valueOf(row)), labelOf(row));
  const list = Array.from(labels.entries()).map(([value, label]) => ({ value, label }));
  return order ? list.sort(order) : list.sort((x, y) => x.label.localeCompare(y.label, "pl"));
}

function alarmsCurrentList(servers, rows) {
  const withServer = servers.length > 1;
  const requested = areaParam("rodzaj");
  const group = ["serwer", "obszar", "brak"].includes(requested) ? requested : (withServer ? "serwer" : "obszar");
  const dimensions = [
    { id: "poziom", label: "Poziom", value: (row) => row.level, options: ALARMS_LEVELS.map(([value, label]) => ({ value, label })).filter((o) => rows.some((r) => r.level === o.value)) },
    withServer ? { id: "serwer", label: "Serwer", value: (row) => row.server, options: servers.map((n) => ({ value: n, label: n })) } : null,
    { id: "obszar", label: "Obszar", value: (row) => row.area, options: alarmsOptions(rows, (r) => r.area, (r) => r.areaLabel) },
    { id: "wyciszone", label: "Wyciszone", value: (row) => (row.muted ? "tak" : "nie"), options: [{ value: "tak", label: "Wyciszone" }, { value: "nie", label: "Aktywne" }] },
  ].filter(Boolean);
  return [
    h("div", { klasa: "alarms-controls", klucz: "alarmy|sterowanie" },
      areaChoice({ param: "serwer", label: "Zakres", defaultValue: "biezacy", options: ALARMS_SCOPE }),
      areaChoice({ param: "rodzaj", label: "Grupuj", defaultValue: withServer ? "serwer" : "obszar", options: ALARMS_GROUPS })),
    filterList({
      key: "alarmy", items: rows, step: 25, label: "Filtry alarmów", dimensions, text: (row) => row.text + " " + row.areaLabel + " " + row.server,
      render: (visible) => alarmsGrouped(visible, group, withServer), emptyText: "Brak alarmów.",
    }),
  ];
}

function alarmsCurrentSection(ctx) {
  const servers = alarmsServers(ctx);
  const rows = alarmsRows(servers);
  return section({
    key: "alarmy-trwajace", title: "Trwające alarmy", subtitle: "Zaznacz alarmy, żeby wyciszyć je na czas albo zatwierdzić przygotowane naprawy jednym oknem. Naprawy żadna nie rusza sama.",
    actions: linkStrzalka("Centrum napraw", adresObszaru(ctx.nazwa, "centrum-napraw"), "alarmy|centrum"),
  }, rows.length ? alarmsCurrentList(servers, rows)
    : [h("div", { klasa: "alarms-controls", klucz: "alarmy|sterowanie" }, areaChoice({ param: "serwer", label: "Zakres", defaultValue: "biezacy", options: ALARMS_SCOPE })),
      pustyKomunikat("Brak alarmów. Diagnostyka nie widzi żadnego problemu " + (servers.length > 1 ? "na żadnym serwerze." : "na tym serwerze."), "ok")]);
}

/* ---------- Historia minionych alarmów (odczyt „alarmy-historia” z każdego serwera) ---------- */
function alarmsHistoryEntry(servers) {
  const entries = servers.map((n) => [n, wpisZarzadzania(alarmyDzialaniaKluczOdczytu(n))]);
  const withData = entries.filter(([, w]) => w.dane);
  const failed = entries.filter(([, w]) => w.blad);
  const rows = [];
  const used = new Set();
  for (const [server, w] of withData) {
    for (const x of tablica(w.dane.wpisy)) {
      if (!x || typeof x !== "object" || ms(x.od) === null || ms(x.do) === null) continue;
      rows.push({
        id: areaSafeId(server + ":" + x.id + ":" + x.od, used), server, from: ms(x.od), to: ms(x.do), level: x.poziom, area: typeof x.obszar === "string" && x.obszar ? x.obszar : "inne",
        areaLabel: OBSZARY_ALARMOW[x.obszar] || tekstLub(x.obszar, "Inne"), text: tekstLub(x.tekst, "Alarm bez opisu."), raw: x,
      });
    }
  }
  return {
    entry: { dane: withData.length ? { rows, failed: failed.map(([n]) => n) } : null, blad: !withData.length && failed.length ? failed[0][1].blad : null, trwa: entries.some(([, w]) => w.trwa), pobrano: Math.max(0, ...entries.map(([, w]) => w.pobrano || 0)) },
    reload: () => { for (const [, w] of entries) { w.pobrano = 0; w.blad = null; } odswiezWidok(); },
  };
}

function alarmsDuration(row) {
  const seconds = (row.to - row.from) / 1000;
  return seconds < 60 ? "poniżej minuty" : wiek(seconds);
}

function alarmsHistoryBody(data, withServer) {
  const dimensions = [
    withServer ? { id: "serwer", label: "Serwer", value: (row) => row.server, options: alarmsOptions(data.rows, (r) => r.server, (r) => r.server) } : null,
    { id: "obszar", label: "Rodzaj", value: (row) => row.area, options: alarmsOptions(data.rows, (r) => r.area, (r) => r.areaLabel) },
    { id: "poziom", label: "Poziom", value: (row) => row.level, options: ALARMS_LEVELS.map(([value, label]) => ({ value, label })).filter((o) => data.rows.some((r) => r.level === o.value)) },
  ].filter(Boolean);
  return [
    data.failed.length ? komunikat("uwaga", "Nie udało się odświeżyć historii z serwera " + data.failed.join(", ") + ". Pokazuję dane sprzed chwili albo bez tego serwera.") : null,
    filterList({
      key: "alarmy-historia", items: data.rows, step: 20, label: "Filtry historii alarmów", dimensions, text: (row) => row.text + " " + row.areaLabel + " " + row.server, emptyText: "Brak minionych alarmów.",
      render: (visible) => dataTable({
        key: "alarmy-historia", label: "Historia alarmów", rows: visible, defaultSort: "-do", rowLabel: (row) => "alarm z " + (dataGodzina(row.raw.od) || "nieznanej daty"), emptyText: "Brak minionych alarmów.",
        columns: [
          { id: "od", label: "Początek", priority: 1, sortable: true, main: true, value: (row) => row.from, render: (row) => dataGodzina(row.raw.od) || "—" },
          { id: "do", label: "Koniec", priority: 2, sortable: true, value: (row) => row.to, render: (row) => dataGodzina(row.raw.do) || "—" },
          { id: "czas", label: "Czas", priority: 3, sortable: true, numeric: true, value: (row) => row.to - row.from, render: alarmsDuration },
          { id: "opis", label: "Opis", priority: 1, value: (row) => row.text, render: (row) => h("span", { klasa: "alarms-text" }, row.text) },
          ...(withServer ? [{ id: "serwer", label: "Serwer", priority: 2, sortable: true, value: (row) => row.server }] : []),
          { id: "poziom", label: "Poziom", priority: 3, sortable: true, value: (row) => (KOLEJNOSC_ALARMOW[row.level] === undefined ? 9 : KOLEJNOSC_ALARMOW[row.level]), render: (row) => plakietka(POZIOM_PLAKIETKI[row.level] || "neutralna", ETYKIETY_ALARMOW[row.level] || "Alarm") },
          { id: "rodzaj", label: "Rodzaj", priority: 4, sortable: true, value: (row) => row.areaLabel },
        ],
      }),
    }),
    h("p", { klasa: "przyciszone", klucz: "alarmy|nota-historii" }, "Alarmy, które trwają teraz, są w karcie „Trwające”. Historia obejmuje ostatnie 30 dni i najwyżej 500 alarmów z każdego serwera."),
  ];
}

function alarmsHistorySection(ctx) {
  const servers = alarmsAllScope() ? alarmyDzialaniaSerweryHistorii() : [ctx.nazwa];
  const withServer = servers.length > 1;
  const { entry, reload } = alarmsHistoryEntry(servers);
  return section({ key: "alarmy-historia", title: "Historia alarmów", subtitle: "Alarmy, które już minęły: od kiedy do kiedy trwały." },
    h("div", { klasa: "alarms-controls", klucz: "alarmy|sterowanie-historii" }, areaChoice({ param: "serwer", label: "Zakres", defaultValue: "biezacy", options: ALARMS_SCOPE })),
    areaEntryView("alarmy-historia", entry, {
      what: "historię alarmów", emptyWhat: "minionych alarmów", height: 240, reload,
      isEmpty: (d) => !d.rows.length, render: (d) => alarmsHistoryBody(d, withServer),
    }));
}

/* ---------- Strona obszaru ---------- */
function alarmsStatistics(ctx) {
  const list = alarmyPosortowane(ctx.st);
  const count = (level) => list.filter((a) => a.poziom === level).length;
  const muted = list.filter((a) => wyciszenieAlarmu(a));
  const longest = list.reduce((best, x) => (ms(x.od) !== null && (best === null || ms(x.od) < ms(best.od)) ? x : best), null);
  return [
    { etykieta: "Krytyczne", wartosc: String(count("krytyczny")), opis: OPISY.stany.alarm.krytyczny },
    { etykieta: "Ostrzeżenia", wartosc: String(count("ostrzezenie")), opis: OPISY.stany.alarm.ostrzezenie },
    { etykieta: "Informacje", wartosc: String(count("informacja")), opis: OPISY.stany.alarm.informacja },
    { etykieta: "Najdłużej trwający", wartosc: longest ? "od " + (wiekOd(longest.od) || "chwili") : "—", slowna: true, kontekst: longest ? tekstLub(OBSZARY_ALARMOW[longest.obszar], "") : null },
    { etykieta: "Wyciszone", wartosc: String(muted.length), opis: OPISY.alarmyDzialania.wyciszony },
  ];
}

export function alarmsAreaContent(ctx) {
  const params = app.trasa && app.trasa.parametry ? app.trasa.parametry : {};
  const tabs = queryTabs({
    base: adresObszaru(ctx.nazwa, "alarmy"), tabs: ALARMS_TABS.map((tab) => (tab.id === "trwajace" ? Object.assign({ count: alarmyPosortowane(ctx.st).length }, tab) : tab)), defaultId: "trwajace",
    params: { karta: params.karta, serwer: params.serwer }, label: "Karty alarmów", key: "karty-alarmow",
  });
  return {
    statystyki: alarmsStatistics(ctx),
    tresc: [tabs.node, tabs.active === "historia" ? alarmsHistorySection(ctx) : alarmsCurrentSection(ctx)],
  };
}
