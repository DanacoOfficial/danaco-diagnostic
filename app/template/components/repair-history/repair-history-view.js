// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { dataGodzina, fCzasSek, fDzien, ilosc, ms, tablica, tekstLub } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresObszaru } from "../../common/routes.js";
import { notatkaNapraw, ryzykoPlakietka } from "../../common/for-areas.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { routeAddress } from "../../common/route-registry.js";
import { plakietka } from "../badge/badge.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { powiadom } from "../notification/notification.js";
import { kontekstAkcjiSerwera } from "../vms/vms.js";
import { otworzOknoAkcji } from "../repair-window/repair-window.js";
import { przyciskCsv, zapiszPlikCsv } from "../visits/visits-addresses.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { detailLayout, detailPanel, openDetailPanel } from "../detail-panel/detail-panel.js";
import { section } from "../section/section.js";
import { celNaprawy, etykietaWynikuNaprawy, kluczWpisuNaprawy, nazwaAkcji, opisCelu, przejsciaNaprawy, serwerHistorii, wpisyHistoriiNapraw, zrodloNaprawy } from "./repair-history.js";
import { areaChoice, areaEntryView, areaGuard, areaParam, areaSafeId, areaSlug } from "../alerts/area-kit.js";

/* ---------- Naprawy serwera i Historia napraw (pakiet „obszary”): `data-table` z filtrami, panelem wpisu `?panel=`, kolumną „Weryfikacja” z kolejki napraw i odnośnikiem do Historii czynności ----------
   Dane: wpisy dziennika akcji usługi (`app.dziennik`, pobierane przez `pobierzDziennikGdyPotrzebny` w programie głównym) dla bieżącego serwera albo wszystkich (`?serwer=wszystkie`);
   rodzaj, wynik i pochodzenie z kolejki zawężają widok po stronie przeglądarki (`?f=`). */
const REPAIR_SERVER_ACTIONS = [
  { akcja: "zwolnij-pamiec-podreczna", tytul: "Zwolnij pamięć podręczną", ryzyko: "niskie", opis: "Opróżnia pamięć podręczną plików. Programy nie są przerywane i nic nie ginie. Zwykle nie jest to potrzebne, bo system oddaje tę pamięć sam. To nie jest naprawa braku pamięci: pamięć dostępna po zwolnieniu nie rośnie.", cofniecie: "Nie ma czego cofać: pamięć podręczna sama odbuduje się podczas pracy." },
  { akcja: "restart-serwera", tytul: "Uruchom serwer ponownie", ryzyko: "wysokie", opis: "Uruchamia cały serwer ponownie po 15 sekundach. Wszystko, co na nim działa, zostanie przerwane na kilka minut.", cofniecie: "Nie da się cofnąć." },
];
const REPAIR_SCOPE = [["biezacy", "Ten serwer"], ["wszystkie", "Wszystkie"]];
const REPAIR_RESULTS = [{ value: "ok", label: "Wykonane" }, { value: "czesciowo", label: "Częściowo" }, { value: "nieudane", label: "Nieudane" }];
const REPAIR_MAX_KINDS = 12;

function repairResultKind(w) {
  if (w.wynik === "ok") return "ok";
  return w.wynik === "czesciowo" ? "czesciowo" : "nieudane";
}

function repairRows(wpisy) {
  const used = new Set();
  return wpisy.filter((w) => w && typeof w === "object").map((w, i) => ({
    id: areaSafeId(kluczWpisuNaprawy(w) + "_" + i, used), w, name: nazwaAkcji(w), kind: areaSlug(w.akcja || "odrzucone"), result: repairResultKind(w), queue: w.kolejka ? "tak" : "nie", time: ms(w.czas),
    summary: w.przebieg && w.przebieg.podsumowanie ? w.przebieg.podsumowanie : null,
  }));
}

function repairCsvTime(iso) {
  const t = ms(iso);
  return t === null ? "" : fDzien.format(t) + " " + fCzasSek.format(t);
}

function repairCsvRows(rows) {
  return [["Czas", "Serwer", "Naprawa", "Cel", "Wynik", "Weryfikacja", "Komunikat", "Źródło", "Elementy"]].concat(rows.map((row) => {
    const w = row.w;
    const cel = w.cel && typeof w.cel === "object" ? w.cel : {};
    const elementy = tablica(cel.elementy).map((e) => (e && typeof e.zrodlo === "string" ? e.zrodlo : "")).filter(Boolean);
    return [repairCsvTime(w.czas), tekstLub(w.serwer, ""), row.name, typeof cel.polecenie === "string" ? cel.polecenie : tekstLub(opisCelu(cel), ""), etykietaWynikuNaprawy(w).tekst,
      row.summary ? row.summary.tekst : "", tekstLub(w.komunikat, ""), zrodloNaprawy(w), elementy.join("; ")];
  }));
}

function repairSaveCsv(rows, scope) {
  zapiszPlikCsv("historia-napraw-" + (scope === "wszystkie" ? "wszystkie-serwery" : scope) + "-" + new Date().toISOString().slice(0, 10) + ".csv", repairCsvRows(rows));
  powiadom("Zapisano " + ilosc(rows.length, "wpis", "wpisy", "wpisów") + " historii napraw.", "ok");
}

/* ---------- Naprawy całego serwera ---------- */
function repairServerSection(ctx) {
  const rows = REPAIR_SERVER_ACTIONS.map((p) => Object.assign({ id: p.akcja }, p));
  return section({ key: "naprawy-serwera", title: "Naprawy serwera", subtitle: "Pojedyncze procesy, usługi i maszyny naprawiasz na ich stronach. Każda naprawa wymaga potwierdzenia, a wynik trafia do dziennika." },
    dataTable({
      key: "naprawy-serwera", label: "Naprawy całego serwera " + ctx.nazwa, rows, rowLabel: (row) => row.tytul + " na serwerze " + ctx.nazwa, emptyText: "Brak napraw.",
      columns: [
        { id: "naprawa", label: "Naprawa", priority: 1, main: true, render: (row) => [h("strong", null, row.tytul), h("span", { klasa: "area-kit-note", klucz: "opis|" + row.id }, " " + row.opis)] },
        { id: "ryzyko", label: "Ryzyko", priority: 2, render: (row) => ryzykoPlakietka(row.ryzyko) },
        { id: "cofniecie", label: "Czy da się cofnąć", priority: 3, render: (row) => row.cofniecie },
      ],
      actions: (row) => ({
        main: { label: row.tytul, icon: "odswiez", attrs: { "data-akcja": "repair-server-" + row.akcja, opis: OPISY.naprawyRodzaje[row.akcja] || null }, onclick: areaGuard(ctx, () => otworzOknoAkcji(kontekstAkcjiSerwera(row.akcja, ctx.nazwa))) },
      }),
    }));
}

/* ---------- Historia napraw ---------- */
function repairHistoryEntry() {
  const d = app.dziennik;
  const wpisy = wpisyHistoriiNapraw();
  const matches = wpisy !== null;
  return {
    entry: { dane: matches ? { wpisy: tablica(wpisy), wiecej: d.wiecej === true, niepelna: d.niepelna === true } : null, blad: matches || !d.blad ? null : d.blad, trwa: !!d.trwa, pobrano: d.pobrano || 0 },
    reload: () => { app.dziennik.pobrano = 0; app.dziennik.blad = null; odswiezWidok(); },
  };
}

function repairPanel(rows) {
  return detailPanel({
    key: "naprawy", items: rows, getId: (row) => row.id,
    render: (row) => {
      const w = row.w;
      const result = etykietaWynikuNaprawy(w);
      const n = serwerHistorii(w.serwer);
      return {
        title: row.name, kicker: "Naprawa" + (w.serwer ? " · " + w.serwer : ""),
        facts: [
          { id: "czas", label: "Czas", value: dataGodzina(w.czas) || null },
          { id: "wynik", label: "Wynik", value: result.opis, state: { level: result.poziom, text: result.tekst } },
          { id: "weryfikacja", label: "Weryfikacja", value: row.summary ? (row.summary.opis || row.summary.tekst) : null, state: row.summary ? { level: row.summary.poziom, text: row.summary.tekst } : null },
          { id: "cel", label: "Cel", value: celNaprawy(w) },
          { id: "zrodlo", label: "Źródło", value: zrodloNaprawy(w), mono: w.zrodlo !== "asystent" },
          { id: "kolejka", label: "Z kolejki napraw", value: w.kolejka ? "Tak" : null },
          { id: "serwer", label: "Serwer", value: n || null, href: n ? adresObszaru(n, "naprawy") : null, linkLabel: "Historia napraw serwera" },
        ],
        related: przejsciaNaprawy(w).map((p) => ({ label: p.tekst, href: p.adres })),
      };
    },
  });
}

function repairHistoryBody(data, ctx, scope) {
  const rows = repairRows(data.wpisy);
  const servers = Array.from(new Set(rows.map((row) => row.w.serwer).filter((n) => typeof n === "string" && n)));
  const kinds = Array.from(rows.reduce((map, row) => map.set(row.kind, { label: row.name, count: (map.get(row.kind) ? map.get(row.kind).count : 0) + 1 }), new Map()).entries()).sort((a, b) => b[1].count - a[1].count).slice(0, REPAIR_MAX_KINDS);
  const empty = "W dzienniku nie ma jeszcze żadnych napraw.";
  const table = (visible) => dataTable({
    key: "naprawy", label: "Historia napraw", rows: visible, rowLabel: (row) => row.name + " z " + (dataGodzina(row.w.czas) || "nieznanego czasu"), emptyText: empty,
    columns: [
      { id: "czas", label: "Czas", priority: 1, main: true, sortable: true, numeric: true, value: (row) => row.time, render: (row) => dataGodzina(row.w.czas) || "—" },
      { id: "akcja", label: "Naprawa", priority: 1, sortable: true, value: (row) => row.name },
      { id: "wynik", label: "Wynik", priority: 1, sortable: true, value: (row) => ({ ok: 0, czesciowo: 1, nieudane: 2 }[row.result]), render: (row) => { const r = etykietaWynikuNaprawy(row.w); return plakietka(r.poziom, r.tekst, r.opis); } },
      { id: "weryfikacja", label: "Weryfikacja", priority: 2, render: (row) => (row.summary ? plakietka(row.summary.poziom, row.summary.tekst, row.summary.opis) : "—") },
      { id: "cel", label: "Cel", priority: 3, render: (row) => celNaprawy(row.w) || "—" },
      { id: "serwer", label: "Serwer", priority: 3, sortable: true, value: (row) => tekstLub(row.w.serwer, ""), render: (row) => tekstLub(row.w.serwer, "—") },
      { id: "zrodlo", label: "Źródło", priority: 4, sortable: true, value: (row) => zrodloNaprawy(row.w), render: (row) => h("span", { klasa: row.w.zrodlo === "asystent" ? null : "mono" }, zrodloNaprawy(row.w)) },
    ],
    actions: (row) => ({ main: { label: "Szczegóły", rowClick: true, icon: "szewron", attrs: { "data-panel-opener": row.id }, onclick: () => openDetailPanel(row.id) } }),
  });
  const list = filterList({
    key: "naprawy", items: rows, step: 20, label: "Filtry historii napraw", text: (row) => row.name + " " + tekstLub(row.w.serwer, "") + " " + tekstLub(opisCelu(row.w.cel), "") + " " + zrodloNaprawy(row.w), emptyText: empty,
    dimensions: [
      { id: "akcja", label: "Rodzaj", value: (row) => row.kind, options: kinds.map(([value, v]) => ({ value, label: v.label })) },
      { id: "wynik", label: "Wynik", value: (row) => row.result, options: REPAIR_RESULTS.filter((o) => rows.some((row) => row.result === o.value)) },
      { id: "kolejka", label: "Z kolejki", value: (row) => row.queue, options: [{ value: "tak", label: "Z kolejki" }, { value: "nie", label: "Pozostałe" }] },
      servers.length > 1 ? { id: "serwer", label: "Serwer", value: (row) => areaSlug(row.w.serwer || "brak"), options: servers.map((n) => ({ value: areaSlug(n), label: n })) } : null,
    ].filter(Boolean),
    render: table,
  });
  return [
    detailLayout(list, repairPanel(rows)),
    data.wiecej ? h("p", { klasa: "area-kit-note", klucz: "historia-napraw|wiecej" }, "Pokazano " + rows.length + " najnowszych wpisów. Starsze zobaczysz w Historii czynności.") : null,
    data.niepelna ? h("p", { klasa: "area-kit-note", klucz: "historia-napraw|niepelna" }, "Historia obejmuje tylko najnowszą część dziennika akcji (50 000 wpisów).") : null,
    h("p", { klasa: "area-kit-note", klucz: "historia-napraw|csv-wiersze", "data-wiersze": String(rows.length) }, ilosc(rows.length, "wpis", "wpisy", "wpisów") + (scope === "wszystkie" ? " ze wszystkich serwerów." : " tego serwera.")),
  ];
}

function repairHistorySection(ctx) {
  const scope = areaParam("serwer") === "wszystkie" ? "wszystkie" : ctx.nazwa;
  const { entry, reload } = repairHistoryEntry();
  const rows = entry.dane ? repairRows(entry.dane.wpisy) : [];
  return section({
    key: "historia-napraw", title: "Historia napraw", subtitle: "Naprawy zapisane w dzienniku usługi diagnostyki, od najnowszej. Seria usunięć albo przywróceń z kosza jest jednym wpisem z listą elementów.",
    actions: h("span", { klasa: "area-kit-actions", klucz: "historia-napraw|akcje" },
      linkStrzalka("Historia czynności", routeAddress("activity-log"), "historia-napraw|czynnosci"),
      przyciskCsv({ klucz: "historia-napraw|csv", wylaczony: !rows.length, opis: OPISY.historiaNapraw.csv, dziala: () => repairSaveCsv(rows, scope) })),
  },
  h("div", { klasa: "alarms-controls", klucz: "historia-napraw|sterowanie" }, areaChoice({ param: "serwer", label: "Zakres", defaultValue: "biezacy", options: REPAIR_SCOPE })),
  areaEntryView("historia-napraw", entry, { what: "historię napraw", emptyWhat: "napraw", height: 240, reload, isEmpty: (d) => !d.wpisy.length, render: (data) => repairHistoryBody(data, ctx, scope) }));
}

export function repairHistoryAreaContent(ctx) {
  const wpisy = tablica(wpisyHistoriiNapraw()).filter((w) => w && typeof w === "object");
  const latest = wpisy[0] || null;
  return {
    statystyki: [
      { etykieta: "Naprawy dostępne", wartosc: ctx.blokada ? "Nie" : "Tak", slowna: true, kontekst: ctx.blokada || null },
      { etykieta: "Ostatnia naprawa", wartosc: latest ? dataGodzina(latest.czas) : "—", slowna: true, kontekst: latest ? nazwaAkcji(latest) : null },
      { etykieta: "Nieudane w pokazanych wpisach", wartosc: String(wpisy.filter((w) => w.wynik !== "ok" && w.wynik !== "czesciowo").length), kontekst: "z " + wpisy.length },
    ],
    tresc: [notatkaNapraw(ctx), repairServerSection(ctx), repairHistorySection(ctx)],
  };
}
