// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { bajty, dataGodzina, ilosc, liczbaLub, ms, tekstLub, wiekOd } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresObszaru, adresUslugi, zParametrami } from "../../common/routes.js";
import { notatkaNapraw } from "../../common/for-areas.js";
import { komorkaProjektu, plakietkaWaznosci, nazwaProjektu, STANY_USLUG, WAZNOSCI, ETYKIETY_PLIKU_USLUGI, DZIALANIA_USLUG, KOLEJNOSC_DZIALAN_USLUG, akcjeUslugi, blokadyUslugi, ryzykoUslugi, uslugi } from "./services.js";
import { kontekstAkcjiUslugi, otworzOknoAkcji } from "../repair-window/repair-window.js";
import { wykonajNaprawe } from "../bulk-selection/bulk-selection.js";
import { factList } from "../fact-list/fact-list.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { dataTable } from "../data-table/data-table.js";
import { areaBadge, areaBulkButton, areaConfirmRows, areaSplit, areaExpand, areaKey, areaList, areaMaxRisk, areaOptions, areaRank, areaResource, areaSection, areaStateOptions, areaSummary, areaToken, areaUnavailable } from "./area-list.js";

/* ---------- Obszar „Usługi”: podsumowanie, lista z filtrami i tabelą (problemy najpierw), wiersz rozwijany, działania zbiorcze jednym oknem ----------
   Widok jest w pakiecie „obszary”; w programie głównym zostają ocena kafla, opisy i konteksty napraw (`services.js`). Usługi niewczytane i dodatkowe są w tej samej liście
   (filtr „Grupa”), po usługach głównych. Pojedyncze czynności otwierają okno naprawy (przygotuj → wykonaj), zbiorcze — jedno okno potwierdzenia. */
const SVC_ACTION_ICONS = { "uruchom-usluge": "start", "restart-uslugi": "odswiez" };
const SVC_ROW_ACTIONS = ["restart-uslugi", "uruchom-usluge", "zatrzymaj-usluge", "wlacz-usluge-przy-starcie", "wylacz-usluge-przy-starcie"];
const SVC_BULK_COPY = {
  "uruchom-usluge": { effects: ["Każda usługa zostanie uruchomiona; przy błędzie startu jej wynik pokaże przyczynę."], reversible: { value: "yes", note: "Usługi można zatrzymać z powrotem." } },
  "restart-uslugi": { effects: ["Każda usługa zostanie zatrzymana i uruchomiona od nowa; przez kilka sekund nie odpowiada, a trwające połączenia zostaną przerwane."], reversible: { value: "no", note: "Restartu nie da się wycofać; usługi wracają do pracy same." } },
  "zatrzymaj-usluge": { effects: ["Każda usługa zostanie zatrzymana do ręcznego uruchomienia; trwające połączenia zostaną przerwane."], reversible: { value: "yes", note: "Przycisk „Uruchom” (także zbiorczo)." } },
  "wlacz-usluge-przy-starcie": { effects: ["Usługi będą uruchamiać się same po każdym uruchomieniu serwera. To, czy działają teraz, się nie zmienia."], reversible: { value: "yes", note: "„Wyłącz przy starcie”." } },
  "wylacz-usluge-przy-starcie": { effects: ["Usługi nie wstaną po uruchomieniu serwera. To, czy działają teraz, się nie zmienia."], reversible: { value: "yes", note: "„Włącz przy starcie”." } },
};
const SVC_SHORT = { "restart-uslugi": "Restart", "uruchom-usluge": "Start" };
const SVC_GROUPS = { glowne: "Główne", dodatkowe: "Dodatkowe", niewczytane: "Niewczytane" };

function svcRow(unit) {
  const loaded = !unit.niewczytana;
  const known = STANY_USLUG[unit.stan] || ["neutralna", String(unit.stan)];
  const frequent = loaded && !unit.dodatkowa && unit.stan === "dziala" && liczbaLub(unit.restarty, 0) >= 3;
  const level = loaded ? (frequent ? "uwaga" : known[0]) : "neutralna";
  const stateText = loaded ? (frequent ? "Częste restarty" : known[1]) : "Niewczytana";
  const group = unit.niewczytana ? "niewczytane" : (unit.dodatkowa ? "dodatkowe" : "glowne");
  const weightRank = WAZNOSCI[unit.waznosc] ? ["system", "projekt", "narzedzie", "pozostalosc"].indexOf(unit.waznosc) : 9;
  return {
    id: unit.jednostka, name: unit.jednostka, unit, level, stateText, group, weightRank,
    rank: (group === "niewczytane" ? 20 : (group === "dodatkowe" ? 10 : 0)) + areaRank(level),
  };
}

/* Jednostki z tym samym wzorcem nazwy (`<prefiks>-<liczba>.service`, `<prefiks>@<instancja>.service`) w tej samej grupie listy (co najmniej SVC_GROUP_MIN) tworzą jeden wiersz grupy:
   najgorszy stan instancji (problemy zostają na wierzchu), sumy pamięci i restartów, rozwijany do tabeli instancji; czynności na grupie idą jednym oknem potwierdzenia. */
const SVC_GROUP_MIN = 3;

function svcPattern(name) {
  const numbered = /^(.+)-\d+\.service$/.exec(name);
  if (numbered) return numbered[1] + "-*";
  const instance = /^(.+@)[^.]+\.service$/.exec(name);
  return instance ? instance[1] + "*" : null;
}

function svcGroupRow(pattern, members) {
  const worst = members.slice().sort((a, b) => a.rank - b.rank || a.name.localeCompare(b.name, "pl", { numeric: true }))[0];
  const running = members.filter((m) => m.unit.stan === "dziala").length;
  return { id: "grupa-" + areaToken(pattern), name: pattern, members, groupRow: true, unit: worst.unit, level: worst.level, stateText: worst.stateText, group: worst.group, rank: worst.rank, weightRank: Math.min(...members.map((m) => m.weightRank)), running };
}

function svcGroupRows(rows) {
  const buckets = new Map();
  for (const row of rows) {
    const pattern = svcPattern(row.name);
    if (!pattern) continue;
    const key = row.group + "|" + pattern;
    if (!buckets.has(key)) buckets.set(key, []);
    buckets.get(key).push(row);
  }
  const grouped = new Set();
  const groups = [];
  for (const [key, members] of buckets) {
    if (members.length < SVC_GROUP_MIN) continue;
    members.forEach((m) => grouped.add(m));
    groups.push(svcGroupRow(key.slice(key.indexOf("|") + 1), members));
  }
  return rows.filter((r) => !grouped.has(r)).concat(groups);
}

const svcMembers = (row) => (row.groupRow ? row.members : [row]);
const svcSum = (row, pick) => svcMembers(row).reduce((a, m) => a + liczbaLub(pick(m.unit), 0), 0);

function svcDescription(unit) {
  return tekstLub(unit.opis_prosty || unit.opis, null);
}

function svcName(ctx, row) {
  if (row.groupRow) {
    return [h("span", { klasa: "table-nazwa-wiersza", opis: "Jednostki z tym samym wzorcem nazwy w jednym wierszu; rozwiń, żeby zobaczyć instancje." }, row.name),
      h("span", { klasa: "table-druga-linia" }, ilosc(row.members.length, "usługa", "usługi", "usług") + " · " + row.running + " działa")];
  }
  const description = svcDescription(row.unit);
  return [h("a", { klasa: "table-nazwa-wiersza", href: adresUslugi(ctx.nazwa, row.unit.jednostka) }, row.unit.jednostka),
    description ? h("span", { klasa: "table-druga-linia", opis: description }, description) : null];
}

function svcState(row) {
  if (row.groupRow) {
    return [areaBadge(row.level, row.stateText, "Najgorszy stan spośród " + ilosc(row.members.length, "instancji", "instancji", "instancji") + " grupy."),
      h("span", { klasa: "table-pod-wartoscia" }, row.running + " z " + row.members.length + " działa")];
  }
  const unit = row.unit;
  const hint = unit.niewczytana ? "System nie trzyma tej usługi w pamięci, bo od uruchomienia serwera nic jej nie uruchomiło." : (OPISY.stany.usluga[unit.stan] || null);
  return [areaBadge(row.level, row.stateText, hint), unit.uwaga ? h("span", { klasa: "tylko-czytnik" }, " " + unit.uwaga) : null];
}

function svcOpen(ctx, unit, action) {
  otworzOknoAkcji(kontekstAkcjiUslugi(action, unit, ctx.nazwa));
}

/* Czynności na wierszu grupy: każda dotyczy wszystkich instancji, przez to samo jedno okno potwierdzenia co działania zbiorcze (instancje, których czynność nie dotyczy, okno pomija z powodem). */
function svcGroupActions(ctx, row) {
  const key = areaKey(ctx, "uslugi");
  const entries = SVC_ROW_ACTIONS.map((action) => {
    const spec = svcSpec(ctx, key, action);
    return { action, spec, count: areaSplit(row.members, spec.eligible).picked.length };
  });
  const primary = entries.find((e) => e.action === "restart-uslugi" && e.count) || entries.find((e) => e.action === "uruchom-usluge" && e.count) || null;
  const items = entries.filter((e) => e !== primary).map((e) => ({
    id: "svc-grp-" + e.action, label: DZIALANIA_USLUG[e.action].tekst + " — wszystkie (" + e.count + ")", danger: e.action === "zatrzymaj-usluge", disabled: !e.count || !!ctx.blokada,
    reason: ctx.blokada || "Ta czynność nie dotyczy żadnej instancji grupy w jej obecnym stanie.", opis: "Dla każdej instancji grupy; jedno okno potwierdzenia z listą objętych usług.", onclick: () => areaConfirmRows(e.spec, row.members),
  }));
  return {
    main: primary ? { label: SVC_SHORT[primary.action], icon: SVC_ACTION_ICONS[primary.action], opis: DZIALANIA_USLUG[primary.action].tekst + " wszystkie instancje grupy (" + primary.count + "). Pyta o potwierdzenie.", onclick: () => areaConfirmRows(primary.spec, row.members), attrs: { "aria-disabled": ctx.blokada ? "true" : null } } : null,
    more: items,
  };
}

function svcGroupDetails(ctx, row) {
  const members = row.members;
  return [
    factList({
      key: "grupa-" + row.id, label: "Szczegóły grupy " + row.name,
      items: [
        { id: "instancje", label: "Instancje", value: members.length },
        { id: "dziala", label: "Działa", value: row.running + " z " + members.length },
        { id: "stan", label: "Najgorszy stan", value: row.stateText, state: { level: row.level, text: row.stateText } },
        { id: "pamiec", label: "Pamięć razem", value: bajty(svcSum(row, (u) => u.pamiec_b)) },
        { id: "restarty", label: "Samoczynne restarty razem", value: svcSum(row, (u) => u.restarty) },
      ],
    }),
    dataTable({
      key: areaKey(ctx, "uslugi-" + row.id), label: "Instancje grupy " + row.name, rows: members, rowLabel: (m) => m.name, defaultSort: "istan", emptyText: "Grupa nie ma instancji.",
      columns: [
        { id: "iusluga", label: "Usługa", priority: 1, main: true, value: (m) => m.name, render: (m) => svcName(ctx, m) },
        { id: "istan", label: "Stan", priority: 1, value: (m) => m.rank, render: svcState },
        { id: "iod", label: "Od kiedy", priority: 3, value: (m) => ms(m.unit.od), render: (m) => wiekOd(m.unit.od) || "—" },
        { id: "ipamiec", label: "Pamięć", priority: 4, numeric: true, value: (m) => m.unit.pamiec_b, render: (m) => bajty(m.unit.pamiec_b) },
      ],
      actions: (m) => svcActions(ctx, m),
    }),
  ];
}

function svcActions(ctx, row) {
  if (row.groupRow) return svcGroupActions(ctx, row);
  const unit = row.unit;
  const allowed = akcjeUslugi(unit);
  const primary = allowed.includes("restart-uslugi") && unit.stan === "dziala" ? "restart-uslugi" : (allowed.includes("uruchom-usluge") ? "uruchom-usluge" : null);
  const blocks = blokadyUslugi(unit);
  const items = SVC_ROW_ACTIONS.filter((action) => action !== primary && allowed.includes(action)).map((action) => ({
    id: "svc-" + action, label: DZIALANIA_USLUG[action].tekst, danger: action === "zatrzymaj-usluge", disabled: !!ctx.blokada, reason: ctx.blokada, opis: DZIALANIA_USLUG[action].opis(unit),
    onclick: () => svcOpen(ctx, unit, action),
  }));
  if (!allowed.length) items.push({ id: "svc-blocked", label: "Zmiany niedostępne", disabled: true, reason: blocks["restart-uslugi"] || blocks["zatrzymaj-usluge"] || "Usługi nie można zmieniać z tej strony." });
  items.push({ id: "svc-journal", label: "Dziennik usługi", href: zParametrami(adresObszaru(ctx.nazwa, "dzienniki"), { jednostka: unit.jednostka }) });
  return {
    main: primary ? { label: SVC_SHORT[primary], icon: SVC_ACTION_ICONS[primary], opis: DZIALANIA_USLUG[primary].opis(unit), onclick: () => svcOpen(ctx, unit, primary), attrs: { "aria-disabled": ctx.blokada ? "true" : null } } : null,
    more: items,
  };
}

function svcDetails(ctx, row) {
  if (row.groupRow) return svcGroupDetails(ctx, row);
  const unit = row.unit;
  const levelOfWeight = WAZNOSCI[unit.waznosc];
  const triggers = Array.isArray(unit.wyzwalacze) ? unit.wyzwalacze.filter((x) => typeof x === "string") : [];
  const startup = unit.plik_jednostki ? (ETYKIETY_PLIKU_USLUGI[unit.plik_jednostki] || unit.plik_jednostki) : null;
  return [
    factList({
      key: "usluga-" + unit.jednostka, label: "Szczegóły usługi " + unit.jednostka,
      items: [
        { id: "opis", label: "Opis", value: svcDescription(unit) },
        { id: "stan", label: "Stan", value: unit.pod_stan ? row.stateText + " (" + unit.pod_stan + ")" : row.stateText, state: { level: row.level, text: row.stateText }, hint: unit.uwaga || null },
        { id: "od", label: "W tym stanie od", value: unit.od ? dataGodzina(unit.od) + " (" + (wiekOd(unit.od) || "krótko") + ")" : null },
        { id: "projekt", label: "Projekt", value: nazwaProjektu(unit.projekt) },
        { id: "waznosc", label: "Ważność", value: levelOfWeight ? levelOfWeight.haslo : null },
        { id: "pamiec", label: "Pamięć", value: unit.pamiec_b === null || unit.pamiec_b === undefined ? null : bajty(unit.pamiec_b) },
        { id: "restarty", label: "Samoczynne restarty", value: liczbaLub(unit.restarty, 0) },
        { id: "start", label: "Uruchamia się przy starcie", value: startup },
        { id: "wyzwalacze", label: "Uruchamiana przez", value: triggers.length ? triggers.join(", ") : "stale albo przy starcie serwera", mono: triggers.length > 0 },
        { id: "plik", label: "Plik jednostki", value: unit.sciezka_jednostki, mono: true, copy: true },
      ],
    }),
    h("p", { klasa: "area-links", klucz: "uslugi|linki|" + unit.jednostka },
      linkStrzalka("Otwórz stronę usługi", adresUslugi(ctx.nazwa, unit.jednostka)), " ", linkStrzalka("Dziennik usługi", zParametrami(adresObszaru(ctx.nazwa, "dzienniki"), { jednostka: unit.jednostka }))),
  ];
}

function svcBulkEligible(row, action) {
  const unit = row.unit;
  if (!akcjeUslugi(unit).includes(action)) return blokadyUslugi(unit)[action] || "Ta czynność nie dotyczy usługi w jej obecnym stanie.";
  const destructive = action === "restart-uslugi" || action === "zatrzymaj-usluge" || action === "wylacz-usluge-przy-starcie";
  if (destructive && unit.jednostka === "danaco-diagnostic.service") return "To usługa tej strony — tylko pojedynczo.";
  if (destructive && unit.krytyczna === true) return "Usługa krytyczna dla serwera — tylko pojedynczo, z pełnym opisem skutku.";
  return true;
}

function svcSpec(ctx, key, action) {
  const copy = SVC_BULK_COPY[action];
  const label = DZIALANIA_USLUG[action].tekst;
  return {
    id: action, label, verb: label, what: "usług", ctx, tableKey: key, danger: action === "zatrzymaj-usluge" || action === "wylacz-usluge-przy-starcie", parallel: 3,
    title: (n) => label + ": " + ilosc(n, "usługa", "usługi", "usług") + "?", name: (row) => row.unit.jednostka, effects: copy.effects, reversible: copy.reversible,
    risk: (picked) => ({ level: areaMaxRisk(picked.map((row) => ryzykoUslugi(row.unit, action).poziom)), reason: "Usługi krytyczne są pomijane przy zatrzymaniu, restarcie i wyłączeniu przy starcie." }),
    eligible: (row) => svcBulkEligible(row, action),
    run: (row) => wykonajNaprawe(ctx.nazwa, action, { jednostka: row.unit.jednostka }),
    doneText: (n) => label + ": " + ilosc(n, "usługa", "usługi", "usług"),
  };
}

function svcBulkButton(ctx, key, action, chosen) {
  return areaBulkButton(svcSpec(ctx, key, action), chosen);
}

function svcBulk(ctx, key, chosen) {
  const flat = chosen.flatMap(svcMembers);
  return KOLEJNOSC_DZIALAN_USLUG.map((action) => svcBulkButton(ctx, key, action, flat));
}

function svcSummary(units) {
  const main = units.filter((u) => !u.dodatkowa && !u.niewczytana);
  const errors = main.filter((u) => u.stan === "awaria").length;
  const running = main.filter((u) => u.stan === "dziala").length;
  const other = main.length - errors - running;
  const frequent = main.filter((u) => liczbaLub(u.restarty, 0) >= 3).length;
  const forClients = units.filter((u) => u.waznosc === "projekt" && u.stan === "dziala").length;
  return [
    { id: "dziala", label: "Działa", value: running + " z " + main.length, hint: "Usługi główne w stanie „Działa”." },
    { id: "blad", label: "Zakończone błędem", value: errors, state: errors ? { level: "krytyczne", text: "Wymaga reakcji" } : { level: "ok", text: "Brak" } },
    { id: "inne", label: "W innym stanie", value: other, state: other ? { level: "uwaga", text: "Do sprawdzenia" } : null },
    { id: "restarty", label: "Częste restarty", value: frequent, hint: "Co najmniej 3 samoczynne restarty.", state: frequent ? { level: "uwaga", text: "Do sprawdzenia" } : null },
    { id: "klienci", label: "Działają dla klientów", value: forClients, hint: WAZNOSCI.projekt.opis },
    { id: "dodatkowe", label: "Dodatkowe i niewczytane", value: units.length - main.length },
  ];
}

function svcHeadline(units) {
  const main = units.filter((u) => !u.dodatkowa && !u.niewczytana);
  const errors = main.filter((u) => u.stan === "awaria").length;
  const running = main.filter((u) => u.stan === "dziala").length;
  const other = main.length - errors - running;
  return [running + " z " + main.length + " działa", errors ? errors + " z błędem" : null, other ? other + " w innym stanie" : null].filter(Boolean).join(" · ");
}

export function trescUslugiWidok(ctx) {
  const key = areaKey(ctx, "uslugi");
  const problem = areaUnavailable(ctx.st.uslugi);
  const units = problem ? [] : uslugi(ctx.st);
  const rows = svcGroupRows(units.map(svcRow));
  const resource = areaResource(ctx, rows, problem ? "Nie udało się odczytać usług: " + problem : null);
  const groupOptions = Object.keys(SVC_GROUPS).filter((id) => rows.some((r) => r.group === id)).map((id) => ({ value: id, label: SVC_GROUPS[id] }));
  const columns = [
    { id: "usluga", label: "Usługa", priority: 1, sortable: true, main: true, value: (r) => r.name, render: (r) => svcName(ctx, r) },
    { id: "stan", label: "Stan", priority: 1, sortable: true, value: (r) => r.rank, render: svcState },
    { id: "waznosc", label: "Ważność", priority: 2, sortable: true, value: (r) => r.weightRank, render: (r) => plakietkaWaznosci(r.unit.waznosc) },
    { id: "od", label: "Od kiedy", priority: 3, sortable: true, value: (r) => (r.groupRow ? 0 : ms(r.unit.od)), render: (r) => (r.groupRow ? "—" : (wiekOd(r.unit.od) || "—")) },
    { id: "projekt", label: "Projekt", priority: 4, sortable: true, value: (r) => nazwaProjektu(r.unit.projekt) || "", render: (r) => komorkaProjektu(r.unit.projekt) },
    { id: "pamiec", label: "Pamięć", priority: 4, sortable: true, numeric: true, value: (r) => (r.groupRow ? svcSum(r, (u) => u.pamiec_b) : r.unit.pamiec_b), render: (r) => bajty(r.groupRow ? svcSum(r, (u) => u.pamiec_b) : r.unit.pamiec_b) },
    { id: "restarty", label: "Restarty", priority: 4, sortable: true, numeric: true, value: (r) => svcSum(r, (u) => u.restarty), render: (r) => (svcSum(r, (u) => u.restarty) > 0 ? h("span", { klasa: "tekst-uwaga" }, String(svcSum(r, (u) => u.restarty))) : "0") },
  ];
  const dimensions = [
    { id: "stan", label: "Stan", value: (r) => areaToken(r.stateText), options: areaStateOptions(rows, (r) => r.level, (r) => r.stateText) },
    { id: "grupa", label: "Grupa", value: (r) => r.group, options: groupOptions },
    { id: "waznosc", label: "Ważność", value: (r) => areaToken(WAZNOSCI[r.unit.waznosc] ? r.unit.waznosc : "brak"), options: areaOptions(rows, (r) => (WAZNOSCI[r.unit.waznosc] ? r.unit.waznosc : "brak"), (v) => (WAZNOSCI[v] ? WAZNOSCI[v].tekst : "Bez oceny")) },
    { id: "projekt", label: "Projekt", value: (r) => areaToken(r.unit.projekt || "brak"), options: areaOptions(rows, (r) => r.unit.projekt || "brak", (v) => (v === "brak" ? "Bez projektu" : nazwaProjektu(v))) },
  ];
  const list = () => areaList({
    key, ctx, items: rows, label: "Usługi serwera " + ctx.nazwa, defaultSort: "stan", columns, dimensions, emptyText: "Brak usług.", step: 20,
    text: (r) => r.name + " " + (r.groupRow ? r.members.map((m) => m.name).join(" ") : "") + " " + (svcDescription(r.unit) || "") + " " + (nazwaProjektu(r.unit.projekt) || "") + " " + r.stateText,
    rowLabel: (r) => r.name, select: true, bulk: (chosen) => svcBulk(ctx, key, chosen), actions: (r) => svcActions(ctx, r),
    expand: areaExpand("szczegóły usługi", (r) => svcDetails(ctx, r), 240),
  });
  return {
    statystyki: [],
    tresc: [
      notatkaNapraw(ctx),
      problem ? null : areaSummary("uslugi", svcSummary(units), "Stan usług", svcHeadline(units)),
      areaSection({ key: "uslugi", title: "Usługi systemowe", subtitle: "Najpierw usługi z błędem, potem pozostałe; zaznacz kilka, żeby uruchomić je, zatrzymać albo uruchomić ponownie jednym potwierdzeniem." },
        resource, { what: "listę usług", emptyWhat: "usług", height: 320, onRetry: resource.reload }, list),
    ],
  };
}
