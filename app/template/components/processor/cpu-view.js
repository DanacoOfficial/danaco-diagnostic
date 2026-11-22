// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { ilosc, liczba, liczbaLub, pobierz, procent, tablica } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresObszaru } from "../../common/routes.js";
import { progi, stopien } from "../../common/ratings.js";
import { notatkaNapraw } from "../../common/for-areas.js";
import { ZDANIA_PROCESORA, oczekiwanie, ocenaProcesora } from "./processor.js";
import { wykresyGodziny } from "../chart/chart.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { section } from "../section/section.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { areaExpand, areaKey, areaList, areaOptions, areaResource, areaSection, areaSummary, areaToken, areaUnavailable } from "../services/area-list.js";
import { prcActions, prcBulk, prcColumn, prcDetails, prcRow } from "../processes/process-rows.js";

/* ---------- Obszar „Procesor”: podsumowanie z faktami, wykresy ostatniej godziny i lista najbardziej zajętych procesów (domyślnie według CPU) ---------- */
function cpuLevelWord(level) {
  return { ok: "W normie", uwaga: "Wymaga uwagi", krytyczne: "Wymaga reakcji" }[level] || null;
}

function cpuFacts(st, cpu, level) {
  const waiting = oczekiwanie(st);
  return [
    { id: "zajetosc", label: "Zajętość", value: Number.isFinite(cpu.uzycie_proc) ? liczba(cpu.uzycie_proc, 0) + "%" : null, hint: OPISY.zasoby.procesorWartosc, state: level === "ok" ? null : { level, text: cpuLevelWord(level) } },
    {
      id: "obciazenie", label: "Obciążenie 1 min", value: liczba(pobierz(cpu, "obciazenie", 0), 2),
      hint: "na " + ilosc(liczbaLub(cpu.watki, 0), "wątek", "wątki", "wątków") + "; 5 i 15 min: " + tablica(cpu.obciazenie).slice(1).map((x) => liczba(x, 2) || "—").join(" i "),
    },
    ...waiting.map((c) => ({
      id: "oczekiwanie-" + c.id, label: "Oczekiwanie: " + c.nazwa, value: Number.isFinite(c.wartosc) ? liczba(c.wartosc, 1) + "%" : null, hint: c.opis,
      state: c.poziom && c.poziom !== "ok" ? { level: c.poziom, text: cpuLevelWord(c.poziom) } : null,
    })),
    { id: "watki", label: "Wątki procesów", value: liczba(pobierz(st, "procesy", "watki"), 0), hint: OPISY.zasoby.watkiProcesow },
  ];
}

export function trescProcesorWidok(ctx) {
  const st = ctx.st;
  const cpu = st.procesor;
  const problem = areaUnavailable(cpu) || (!cpu || typeof cpu !== "object" ? "brak danych o procesorze" : null);
  if (problem) return { statystyki: [], tresc: [komunikat("uwaga", "Nie udało się odczytać procesora: " + problem + ".")] };
  const pr = progi();
  const psi = cpu.psi || {};
  const level = ocenaProcesora(st) || "ok";
  const trend = tablica(pobierz(st, "trend", "punkty")).filter((p) => p && typeof p === "object");
  const charts = trend.length >= 2
    ? h("div", { klasa: "chart-lista", klucz: "wykresy-procesora" }, wykresyGodziny(ctx, trend).filter((w) => ["wykres|cpu", "wykres|psi"].includes(w.getAttribute("data-klucz").replace(/\|figura$/, ""))))
    : pustyKomunikat("Usługa zbiera dane do wykresów. Pierwsze wykresy pojawią się po kilku minutach pracy.", "info");
  const key = areaKey(ctx, "procesor");
  const processes = tablica(cpu.najwiecej).filter((p) => p && typeof p === "object" && p.start !== undefined && p.start !== null);
  const rows = processes.map((p) => prcRow(p));
  const resource = areaResource(ctx, rows, null);
  const columns = [prcColumn(ctx, "proces", 1), prcColumn(ctx, "cpu", 1), prcColumn(ctx, "pamiec", 2), prcColumn(ctx, "grupa", 3), prcColumn(ctx, "od", 4), prcColumn(ctx, "uzytkownik", 4)];
  const dimensions = [{ id: "uzytkownik", label: "Użytkownik", value: (r) => areaToken(r.p.uzytkownik || "brak"), options: areaOptions(rows, (r) => r.p.uzytkownik || "brak", (v) => (v === "brak" ? "Bez konta" : v)) }];
  const list = () => areaList({
    key, ctx, items: rows, label: "Procesy najbardziej obciążające procesor", defaultSort: "-cpu", columns, dimensions, emptyText: "Brak danych o procesach.", step: 20,
    order: (a, b) => liczbaLub(b.p.cpu_proc, 0) - liczbaLub(a.p.cpu_proc, 0), text: (r) => r.name + " " + (r.p.polecenie || "") + " " + (r.p.uzytkownik || "") + " " + (r.p.grupa || ""),
    rowLabel: (r) => r.name, select: true, bulk: (chosen) => prcBulk(ctx, key, chosen), actions: prcActions(ctx), expand: areaExpand("szczegóły procesu", (r) => prcDetails(ctx, r), 240),
  });
  const headline = (procent(cpu.uzycie_proc, 0) || "—") + " zajęte · obciążenie " + (liczba(pobierz(cpu, "obciazenie", 0), 1) || "—") + " na " + ilosc(liczbaLub(cpu.watki, 0), "wątek", "wątki", "wątków");
  const waitNote = stopien(psi.cpu_some10, pr.psi_cpu_some10) === "ok" || !Number.isFinite(psi.cpu_some10) ? "" : " Programy czekają na wolny procesor przez " + procent(psi.cpu_some10) + " czasu.";
  return {
    statystyki: [],
    tresc: [
      areaSummary("procesor", cpuFacts(st, cpu, level), "Stan procesora", headline),
      h("p", { klasa: "k-lead", klucz: "ocena-procesora" }, ZDANIA_PROCESORA[level] + waitNote),
      section({ key: "godzina-procesora", title: "Zajętość i oczekiwanie", subtitle: "Ostatnia godzina, jeden słupek na minutę.", actions: linkStrzalka("Wszystkie wykresy", adresObszaru(ctx.nazwa, "trend")) }, charts),
      notatkaNapraw(ctx),
      areaSection({ key: "najwiecej-cpu", title: "Najbardziej zajęte procesy", subtitle: OPISY.procesy.cpu }, resource, { what: "listę procesów", emptyWhat: "procesów", height: 240 }, list),
    ],
  };
}
