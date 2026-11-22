// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { bajty, dataGodzina, ilosc, ms, procent, tekstLub, wiekOd } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresProcesu } from "../../common/routes.js";
import { ETYKIETY_RYZYKA, ROLE_PROCESOW, etykietaGrupy } from "../../common/for-areas.js";
import { mozeZakonczyc, ryzykoProcesu } from "./processes.js";
import { kontekstZakonczProces, otworzOknoAkcji } from "../repair-window/repair-window.js";
import { wykonajNaprawe } from "../bulk-selection/bulk-selection.js";
import { plakietka } from "../badge/badge.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { elementSciezki } from "../path-element/path-element.js";
import { factList } from "../fact-list/fact-list.js";
import { areaBulkButton, areaMaxRisk, areaRank } from "../services/area-list.js";

/* ---------- Wspólne składniki list procesów: wiersz, kolumny, szczegóły, działania i zakończenie zbiorcze — dla obszarów Procesy, Procesor i Pamięć ----------
   Wiersz: { id: „pid:start”, name, p (pokazywany proces), target (proces do zakończenia), level, rank }. Zakończenie jest czynnością niszczącą, więc w wierszu stoi w menu „⋯”,
   a zbiorczo — jednym oknem potwierdzenia z ryzykiem i pominięciem procesów krytycznych (te kończy się tylko pojedynczo, z pełnym opisem skutku). */

export function prcRow(p, extra) {
  const level = p.stan === "D" ? "uwaga" : "ok";
  return Object.assign({ id: p.pid + ":" + p.start, name: tekstLub(p.nazwa, "proces"), p, target: p, level, rank: areaRank(level) }, extra || {});
}

function prcMarker(p) {
  const z = p && p.porzadek;
  if (!z || typeof z !== "object") return null;
  const session = z.sesja ? " Sesja: " + z.sesja + "." : "";
  if (z.stan === "pozostalosc") return plakietka("uwaga", "Pozostałość po sesji", OPISY.stanyGrup.pozostalosc + " Grupa: " + tekstLub(z.nazwa, "procesy") + "." + session);
  if (z.stan === "bezczynna") return plakietka("neutralna", "Bezczynny", OPISY.stanyGrup.bezczynna + " Grupa: " + tekstLub(z.nazwa, "procesy") + "." + session);
  return null;
}

export function prcName(ctx, row) {
  const p = row.p;
  const command = typeof p.polecenie === "string" && p.polecenie && p.polecenie !== p.nazwa && p.polecenie !== "[" + p.nazwa + "]" ? p.polecenie : null;
  const state = ["D", "T"].includes(p.stan) ? plakietka(p.stan === "D" ? "uwaga" : "neutralna", p.stan === "D" ? "Czeka na dysk" : "Wstrzymany", OPISY.stany.proces[p.stan]) : null;
  return [
    p.start !== undefined && p.start !== null ? h("a", { klasa: "table-nazwa-wiersza", href: adresProcesu(ctx.nazwa, p) }, tekstLub(p.nazwa, "proces")) : h("span", { klasa: "table-nazwa-wiersza" }, tekstLub(p.nazwa, "proces")),
    state ? " " : null, state, prcMarker(p) ? " " : null, prcMarker(p),
    h("span", { klasa: "table-druga-linia mono table-mono", opis: command ? "Polecenie: " + (p.polecenie_pelne || command) : null }, "PID " + p.pid + (command ? " · " + command : "")),
  ];
}

export function prcMemory(p, withSwap) {
  const ram = bajty(p.pamiec_b) || "—";
  if (!withSwap || !(Number(p.swap_b) > 0)) return ram;
  return [ram, h("span", { klasa: "table-pod-wartoscia", opis: "Tyle danych tego procesu system przeniósł do pamięci zapasowej na dysku (swap)." }, "swap " + bajty(p.swap_b))];
}

/* Kolumny list procesów: id → definicja (priorytet i opcje nadpisuje widok). */
export function prcColumn(ctx, id, priority, extra) {
  const defs = {
    proces: { label: "Proces", sortable: true, main: true, value: (r) => r.name, render: (r) => prcName(ctx, r) },
    cpu: { label: "CPU", sortable: true, numeric: true, value: (r) => r.p.cpu_proc, render: (r) => procent(r.p.cpu_proc) || "—" },
    pamiec: { label: "Pamięć", sortable: true, numeric: true, value: (r) => r.p.pamiec_b, render: (r) => prcMemory(r.p, true) },
    swap: { label: "Na dysku (swap)", sortable: true, numeric: true, value: (r) => r.p.swap_b, render: (r) => (Number(r.p.swap_b) > 0 ? bajty(r.p.swap_b) : "0") },
    grupa: { label: "Należy do", sortable: true, value: (r) => etykietaGrupy(r.p.grupa) || "", render: (r) => (etykietaGrupy(r.p.grupa) ? h("span", { opis: "Pełna nazwa grupy: " + r.p.grupa }, etykietaGrupy(r.p.grupa)) : "—") },
    rola: { label: "Rola", sortable: true, value: (r) => ROLE_PROCESOW[r.p.rola] || "", render: (r) => (ROLE_PROCESOW[r.p.rola] ? h("span", { klasa: "badge-rola tabela-pigulka-roli" }, ROLE_PROCESOW[r.p.rola]) : "—") },
    od: { label: "Od kiedy", sortable: true, value: (r) => ms(r.p.od), render: (r) => wiekOd(r.p.od) || "—" },
    uzytkownik: { label: "Użytkownik", sortable: true, value: (r) => r.p.uzytkownik || "", render: (r) => r.p.uzytkownik || "—" },
  };
  return Object.assign({ id, priority }, defs[id], extra || {});
}

export function prcDetails(ctx, row) {
  const p = row.p;
  const risk = p.akcje ? ryzykoProcesu(row.target) : null;
  return [
    factList({
      key: "proces-" + row.id, label: "Szczegóły procesu " + row.name,
      items: [
        { id: "pid", label: "PID", value: p.pid, copy: true },
        { id: "polecenie", label: "Polecenie", value: p.polecenie_pelne || p.polecenie, mono: true, copy: true },
        { id: "uzytkownik", label: "Użytkownik", value: p.uzytkownik },
        { id: "grupa", label: "Należy do", value: etykietaGrupy(p.grupa), hint: p.grupa && etykietaGrupy(p.grupa) !== p.grupa ? p.grupa : null },
        { id: "rola", label: "Rola", value: ROLE_PROCESOW[p.rola] || null },
        { id: "pamiec", label: "Pamięć", value: p.pamiec_b === null || p.pamiec_b === undefined ? null : bajty(p.pamiec_b) },
        { id: "swap", label: "Na dysku (swap)", value: Number(p.swap_b) > 0 ? bajty(p.swap_b) : null },
        { id: "cpu", label: "CPU", value: procent(p.cpu_proc) || null },
        { id: "od", label: "Działa od", value: p.od ? dataGodzina(p.od) + " (" + (wiekOd(p.od) || "krótko") + ")" : null },
        { id: "katalog", label: "Katalog roboczy", value: p.katalog_roboczy ? elementSciezki(ctx.nazwa, p.katalog_roboczy, { zwarty: true, etykieta: "katalog roboczy procesu " + row.name, klucz: "proces-katalog|" + row.id }) : null },
        { id: "ryzyko", label: "Ryzyko zakończenia", value: risk ? ETYKIETY_RYZYKA[risk.poziom] : null, hint: risk ? risk.powod : null },
      ],
    }),
    p.start !== undefined && p.start !== null ? h("p", { klasa: "area-links", klucz: "proces|linki|" + row.id }, linkStrzalka("Otwórz stronę procesu", adresProcesu(ctx.nazwa, p))) : null,
  ];
}

export function prcCanEnd(row) {
  const t = row.target;
  return !!t && t.start !== undefined && t.start !== null && mozeZakonczyc(t);
}

export function prcActions(ctx) {
  return (row) => {
    const t = row.target;
    const can = prcCanEnd(row);
    const items = [{
      id: "prc-end", label: row.zombie ? "Zakończ nadrzędny" : "Zakończ", danger: true, disabled: !can || !!ctx.blokada,
      reason: ctx.blokada || (t && t.niemozliwe) || "Tego procesu nie da się zakończyć sygnałem.", opis: "Pokazuje, co zostanie zakończone, i prosi o potwierdzenie w oknie.",
      onclick: () => otworzOknoAkcji(kontekstZakonczProces(t, ctx.nazwa, !!row.zombie)),
    }];
    if (row.p.start !== undefined && row.p.start !== null) items.push({ id: "prc-page", label: "Strona procesu", href: adresProcesu(ctx.nazwa, row.p) });
    return { main: null, more: items };
  };
}

function prcBulkEligible(row) {
  const t = row.target;
  if (!prcCanEnd(row)) return (t && t.niemozliwe) || "Tego procesu nie da się zakończyć sygnałem.";
  if (t.krytyczny) return "Proces krytyczny dla serwera — kończy się go tylko pojedynczo, przyciskiem przy procesie, z pełnym opisem skutku.";
  return true;
}

/* Przycisk „Zakończ” działań zbiorczych (jedno okno potwierdzenia). */
export function prcBulk(ctx, key, chosen) {
  return [areaBulkButton({
    id: "zakoncz", label: "Zakończ", verb: "Zakończ", what: "procesów", ctx, tableKey: key, danger: true, parallel: 4,
    title: (n) => "Zakończyć " + ilosc(n, "proces", "procesy", "procesów") + "?", name: (row) => row.name + " (PID " + row.target.pid + ")",
    effects: ["Każdy proces dostanie prośbę o zamknięcie (SIGTERM); jeśli po 10 sekundach nadal działa, zostanie zakończony siłą (SIGKILL).", "Procesy krytyczne dla serwera nie są objęte działaniem zbiorczym."],
    risk: (picked) => ({ level: areaMaxRisk(picked.map((row) => ryzykoProcesu(row.target).poziom)), reason: "Niezapisane dane procesów przepadną." }),
    reversible: { value: "no", note: "Zakończonych procesów nie da się wznowić; usługa albo kontener wstanie sam tylko wtedy, gdy ma to ustawione." },
    eligible: prcBulkEligible, run: (row) => wykonajNaprawe(ctx.nazwa, "zakoncz-proces", { pid: row.target.pid, start: row.target.start }),
    doneText: (n) => "Zakończono " + ilosc(n, "proces", "procesy", "procesów"),
  }, chosen)];
}
