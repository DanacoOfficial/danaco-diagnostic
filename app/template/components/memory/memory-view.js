// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { ROZMIAR_STRONY_B, app } from "../../common/stale.js";
import { bajty, liczba, liczbaLub, procent, tablica, tekstLub, zakres } from "../../common/formatting.js";
import { h, s } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresGrupy } from "../../common/routes.js";
import { ETYKIETY_RODZAJU_GRUPY, etykietaGrupy, notatkaNapraw } from "../../common/for-areas.js";
import { ZDANIA_PAMIECI, grupyPamieci, ocenaPamieci, zdanieSwapu } from "./memory.js";
import { komunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { areaExpand, areaKey, areaList, areaOptions, areaRank, areaResource, areaSection, areaStateOptions, areaSummary, areaToken, areaUnavailable } from "../services/area-list.js";
import { prcActions, prcBulk, prcColumn, prcDetails, prcRow } from "../processes/process-rows.js";
import { section } from "../section/section.js";
import { factList } from "../fact-list/fact-list.js";

/* ---------- Obszar „Pamięć”: podsumowanie z faktami, pasek podziału pamięci i jedna z trzech list według karty szkieletu (`podwidok`): grupy, największe procesy, swap ---------- */
const MEM_TITLES = { grupy: "Co zajmuje pamięć", procesy: "Największe procesy", swap: "Pamięć zapasowa (swap)" };

function memBar(m) {
  const total = liczbaLub(m.razem_b, 0);
  const share = (v) => (total > 0 && Number.isFinite(v) ? zakres((v / total) * 100, 0, 100) : 0);
  return h("div", { klasa: "memory-bar", klucz: "pasek-pamieci" },
    h("span", { klasa: "pamiec-pasek", rola: "img", etykieta: "Podział pamięci: programy " + (bajty(m.uzyte_b) || "brak danych") + ", podręczna " + (bajty(m.podreczna_b) || "brak danych") + ", wolna " + (bajty(m.wolne_b) || "brak danych") },
      s("svg", { viewBox: "0 0 100 10", preserveAspectRatio: "none", "aria-hidden": "true", focusable: "false" },
        s("rect", { class: "miernik-tor pamiec-tor", x: 0, y: 0, width: 100, height: 10 }),
        s("rect", { class: "pamiec-seg-programy", x: 0, y: 0, width: share(m.uzyte_b).toFixed(2), height: 10 }),
        s("rect", { class: "pamiec-seg-podreczna", x: share(m.uzyte_b).toFixed(2), y: 0, width: share(m.podreczna_b).toFixed(2), height: 10 }))),
    h("div", { klasa: "pamiec-legenda", "data-przegladanie": "", klucz: "legenda-pamieci" },
      h("span", { opis: OPISY.zasoby.ramProgramy, klucz: "l1" }, h("i", { klasa: "pamiec-probka-programy" }), "Programy " + (bajty(m.uzyte_b) || "—")),
      h("span", { opis: OPISY.zasoby.ramPodreczna, klucz: "l2" }, h("i", { klasa: "pamiec-probka-podreczna" }), "Podręczna " + (bajty(m.podreczna_b) || "—")),
      h("span", { opis: OPISY.zasoby.ramWolna, klucz: "l3" }, h("i", { klasa: "pamiec-probka-wolna" }), "Wolna " + (bajty(m.wolne_b) || "—"))),
    h("p", { klasa: "przyciszone" }, ZDANIA_PAMIECI[ocenaPamieci(m) || "ok"] + " " + zdanieSwapu(m)));
}

function memFacts(m) {
  const total = liczbaLub(m.razem_b, 0);
  const swapTotal = liczbaLub(m.swap_razem_b, 0);
  const traffic = liczbaLub(m.wymiana_we_na_s, 0) + liczbaLub(m.wymiana_wy_na_s, 0);
  const level = ocenaPamieci(m) || "ok";
  return [
    { id: "dostepna", label: "Dostępna", value: (bajty(m.dostepne_b) || "—") + " z " + (bajty(total) || "—"), hint: OPISY.zasoby.ramDostepna, state: level === "ok" ? null : { level, text: level === "krytyczne" ? "Wymaga reakcji" : "Wymaga uwagi" } },
    { id: "programy", label: "Zajęta przez programy", value: bajty(m.uzyte_b), hint: OPISY.zasoby.ramProgramy },
    { id: "podreczna", label: "Pamięć podręczna", value: bajty(m.podreczna_b), hint: OPISY.zasoby.ramPodreczna },
    swapTotal > 0 ? { id: "swap", label: "Swap zajęty", value: (bajty(m.swap_uzyte_b) || "—") + " z " + bajty(swapTotal), hint: OPISY.zasoby.swapZajety } : { id: "swap", label: "Swap", value: "Brak", hint: "Ten serwer nie ma pamięci zapasowej na dysku (swap)." },
    { id: "wymiana", label: "Przenoszenie do swapu", value: liczba(traffic, 0) + " stron/s", hint: traffic > 0 ? "ok. " + bajty(traffic * ROZMIAR_STRONY_B) + "/s. " + OPISY.zasoby.wymiana : OPISY.zasoby.wymiana },
    { id: "oom", label: "Programy zamknięte z braku pamięci", value: liczba(m.oom_od_rozruchu, 0), hint: "od uruchomienia serwera. " + OPISY.zasoby.oom },
  ];
}

function memGroupRow(g) {
  const level = g.uwaga ? "uwaga" : "ok";
  return { id: areaToken(g.rodzaj + "-" + g.nazwa), name: tekstLub(g.nazwa, "grupa"), g, level, rank: areaRank(level) };
}

function memGroupsList(ctx, m) {
  const key = areaKey(ctx, "pamiec-grupy");
  const total = liczbaLub(m.razem_b, 0);
  const rows = grupyPamieci(ctx.st).map(memGroupRow);
  const resource = areaResource(ctx, rows, null);
  const columns = [
    { id: "nazwa", label: "Nazwa", priority: 1, sortable: true, main: true, value: (r) => r.name, render: (r) => [h("a", { klasa: "table-nazwa-wiersza", href: adresGrupy(ctx.nazwa, r.g) }, r.name), etykietaGrupy(r.g.nazwa) !== r.g.nazwa ? h("span", { klasa: "table-druga-linia" }, etykietaGrupy(r.g.nazwa)) : null] },
    { id: "pamiec", label: "Pamięć", priority: 1, sortable: true, numeric: true, value: (r) => r.g.pamiec_b, render: (r) => [bajty(r.g.pamiec_b) || "—", total > 0 && Number.isFinite(r.g.pamiec_b) ? h("span", { klasa: "table-pod-wartoscia" }, procent((r.g.pamiec_b / total) * 100) + " pamięci") : null] },
    { id: "ocena", label: "Ocena", priority: 2, sortable: true, value: (r) => r.rank, render: (r) => (r.g.uwaga ? plakietka("uwaga", "Do przejrzenia", r.g.uwaga) : h("span", { klasa: "przyciszone", opis: "Diagnostyka nie widzi nic niepokojącego w tej grupie: jej pamięć wygląda na potrzebną." }, "Nic podejrzanego")) },
    { id: "rodzaj", label: "Rodzaj", priority: 3, sortable: true, value: (r) => ETYKIETY_RODZAJU_GRUPY[r.g.rodzaj] || String(r.g.rodzaj), render: (r) => h("span", { opis: OPISY.stany.rodzajGrupy[r.g.rodzaj] || OPISY.stany.rodzajGrupy.inne }, ETYKIETY_RODZAJU_GRUPY[r.g.rodzaj] || String(r.g.rodzaj)) },
    { id: "swap", label: "Na dysku (swap)", priority: 3, sortable: true, numeric: true, value: (r) => r.g.swap_b, render: (r) => (Number(r.g.swap_b) > 0 ? bajty(r.g.swap_b) : "0") },
    { id: "procesy", label: "Procesy", priority: 4, sortable: true, numeric: true, value: (r) => r.g.procesy, render: (r) => liczba(r.g.procesy, 0) },
  ];
  const dimensions = [
    { id: "ocena", label: "Ocena", value: (r) => areaToken(r.g.uwaga ? "Do przejrzenia" : "W normie"), options: areaStateOptions(rows, (r) => r.level, (r) => (r.g.uwaga ? "Do przejrzenia" : "W normie")) },
    { id: "rodzaj", label: "Rodzaj", value: (r) => areaToken(r.g.rodzaj), options: areaOptions(rows, (r) => r.g.rodzaj, (v) => ETYKIETY_RODZAJU_GRUPY[v] || String(v)) },
  ];
  const details = (r) => [
    factList({
      key: "grupa-pamieci-" + r.id, label: "Szczegóły grupy " + r.name,
      items: [
        { id: "rodzaj", label: "Rodzaj", value: ETYKIETY_RODZAJU_GRUPY[r.g.rodzaj] || String(r.g.rodzaj) },
        { id: "pamiec", label: "Pamięć", value: bajty(r.g.pamiec_b) },
        { id: "swap", label: "Na dysku (swap)", value: Number(r.g.swap_b) > 0 ? bajty(r.g.swap_b) : null },
        { id: "procesy", label: "Procesy", value: liczba(r.g.procesy, 0) },
        { id: "uwaga", label: "Ocena", value: r.g.uwaga || "Nic podejrzanego", state: r.g.uwaga ? { level: "uwaga", text: "Do przejrzenia" } : null },
      ],
    }),
    h("p", { klasa: "area-links", klucz: "grupa|linki|" + r.id }, linkStrzalka("Otwórz stronę grupy z największymi procesami", adresGrupy(ctx.nazwa, r.g))),
  ];
  const list = () => areaList({
    key, ctx, items: rows, label: "Grupy programów zajmujące pamięć", defaultSort: "ocena", columns, dimensions, emptyText: "Brak danych o grupach pamięci.", step: 20,
    order: (a, b) => a.rank - b.rank || liczbaLub(b.g.pamiec_b, 0) - liczbaLub(a.g.pamiec_b, 0), text: (r) => r.name + " " + (etykietaGrupy(r.g.nazwa) || "") + " " + (r.g.uwaga || ""),
    rowLabel: (r) => r.name, select: false, expand: areaExpand("szczegóły grupy", details, 200),
  });
  return areaSection({ key: "pamiec-grupy", title: MEM_TITLES.grupy, subtitle: "Grupy programów: usługi, kontenery, sesje i maszyny. Nazwa prowadzi do szczegółów grupy z jej największymi procesami." }, resource, { what: "grupy pamięci", emptyWhat: "grup pamięci", height: 240 }, list);
}

function memProcessesList(ctx, m, swap) {
  const name = swap ? "pamiec-swap" : "pamiec-najwieksze";
  const key = areaKey(ctx, name);
  const processes = tablica(swap ? m.najwieksze_swap : m.najwieksze).filter((p) => p && typeof p === "object" && p.start !== undefined && p.start !== null);
  const rows = processes.map((p) => prcRow(p));
  const resource = areaResource(ctx, rows, null);
  const columns = swap
    ? [prcColumn(ctx, "proces", 1), prcColumn(ctx, "swap", 1), prcColumn(ctx, "pamiec", 2), prcColumn(ctx, "cpu", 3), prcColumn(ctx, "grupa", 4), prcColumn(ctx, "rola", 4), prcColumn(ctx, "uzytkownik", 4)]
    : [prcColumn(ctx, "proces", 1), prcColumn(ctx, "pamiec", 1), prcColumn(ctx, "uzytkownik", 2), prcColumn(ctx, "cpu", 3), prcColumn(ctx, "grupa", 4), prcColumn(ctx, "rola", 4), prcColumn(ctx, "od", 4)];
  const metric = swap ? "swap_b" : "pamiec_b";
  const dimensions = [{ id: "uzytkownik", label: "Użytkownik", value: (r) => areaToken(r.p.uzytkownik || "brak"), options: areaOptions(rows, (r) => r.p.uzytkownik || "brak", (v) => (v === "brak" ? "Bez konta" : v)) }];
  const list = () => areaList({
    key, ctx, items: rows, label: swap ? "Procesy z największą ilością danych w pamięci zapasowej" : "Największe procesy według pamięci", defaultSort: swap ? "-swap" : "-pamiec", columns, dimensions,
    order: (a, b) => liczbaLub(b.p[metric], 0) - liczbaLub(a.p[metric], 0), emptyText: "Brak danych o procesach.", step: 20, text: (r) => r.name + " " + (r.p.polecenie || "") + " " + (r.p.uzytkownik || "") + " " + (r.p.grupa || ""),
    rowLabel: (r) => r.name, select: true, bulk: (chosen) => prcBulk(ctx, key, chosen), actions: prcActions(ctx), expand: areaExpand("szczegóły procesu", (r) => prcDetails(ctx, r), 240),
  });
  const subtitle = swap ? (Number.isFinite(m.swap_procesow_b) ? "Dane procesów w pamięci zapasowej: razem " + bajty(m.swap_procesow_b) + "." : OPISY.procesy.swap)
    : "Zakończenie procesu jest w menu „⋯” przy wierszu albo zbiorczo po zaznaczeniu. Procesy ważne dla systemu też można zakończyć: okno potwierdzenia opisze skutek.";
  return [notatkaNapraw(ctx), areaSection({ key: name, title: swap ? MEM_TITLES.swap : MEM_TITLES.procesy, subtitle }, resource, { what: "listę procesów", emptyWhat: "procesów", height: 240 }, list)];
}

export function trescPamiecWidok(ctx) {
  const m = ctx.st.pamiec;
  const problem = areaUnavailable(m) || (!m || typeof m !== "object" ? "brak danych o pamięci" : null);
  if (problem) return { statystyki: [], tresc: [komunikat("uwaga", "Nie udało się odczytać pamięci: " + problem + ".")] };
  const view = app.trasa && app.trasa.podwidok;
  const body = view === "procesy" ? memProcessesList(ctx, m, false) : (view === "swap" ? memProcessesList(ctx, m, true) : [memGroupsList(ctx, m)]);
  const headline = (bajty(m.dostepne_b) || "—") + " dostępne z " + (bajty(m.razem_b) || "—") + (liczbaLub(m.swap_razem_b, 0) > 0 ? " · swap " + (bajty(m.swap_uzyte_b) || "—") : "");
  return { statystyki: [], tresc: [areaSummary("pamiec", memFacts(m), "Stan pamięci", headline), section({ key: "pasek-pamieci", title: "Podział pamięci" }, memBar(m))].concat(body) };
}
