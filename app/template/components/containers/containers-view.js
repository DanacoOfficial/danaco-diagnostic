// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { bajty, dataGodzina, ilosc, liczbaLub, ms, tablica, tekstLub, wiekOd } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresKontenera } from "../../common/routes.js";
import { notatkaNapraw } from "../../common/for-areas.js";
import { kontekstZarzadzania, wpisZarzadzania } from "../../common/management.js";
import { DZIALANIA_KONTENEROW, STANY_KONTENEROW, ZDROWIE_KONTENEROW, dostepneDzialaniaKontenera, kontenery, montowaniaKontenerow, opisMontowania, plakietkaStanuKontenera, plakietkaZdrowia, pobierzMontowania, podlaczonyZasob, problemKontenera, zlyKodKontenera } from "./containers.js";
import { otworzOknoAkcji } from "../repair-window/repair-window.js";
import { wykonajNaprawe } from "../bulk-selection/bulk-selection.js";
import { dataTable } from "../data-table/data-table.js";
import { section } from "../section/section.js";
import { factList } from "../fact-list/fact-list.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { areaBulkButton, areaListEntryResource, areaExpand, areaKey, areaList, areaOptions, areaRank, areaResource, areaSection, areaStateOptions, areaSummary, areaToken, areaUnavailable } from "../services/area-list.js";

/* ---------- Obszar „Kontenery”: podsumowanie, lista z filtrami i tabelą (problemy najpierw), wiersz rozwijany z faktami i podłączonymi zasobami, działania zbiorcze ----------
   Widok jest w pakiecie „obszary”; w programie głównym zostają ocena kafla, konteksty napraw, panel i dziennik kontenera (`containers.js`). Układ „według projektów” zastępuje filtr „Projekt”. */
const CNT_SHORT = { "restartuj-kontener": "Restart", "uruchom-kontener": "Start", "wznow-kontener": "Wznów" };
const CNT_ICONS = { "restartuj-kontener": "odswiez", "uruchom-kontener": "start", "wznow-kontener": "start" };
const CNT_BULK_EFFECTS = {
  "uruchom-kontener": ["Każdy kontener zostanie uruchomiony."], "zatrzymaj-kontener": ["Każdy kontener zostanie zatrzymany; jego usługi przestaną odpowiadać."],
  "restartuj-kontener": ["Każdy kontener zostanie zatrzymany i uruchomiony od nowa; przez chwilę nie odpowiada."], "wstrzymaj-kontener": ["Procesy każdego kontenera zostaną zamrożone (pauza)."],
  "wznow-kontener": ["Zamrożone kontenery wrócą do pracy."], "usun-kontener": ["Każdy kontener zostanie zatrzymany i usunięty; obraz i woluminy nazwane zostają."],
};

function cntRow(container) {
  const bad = container.zdrowie === "chory" || container.stan === "restartuje" || zlyKodKontenera(container);
  const known = STANY_KONTENEROW[container.stan] || ["neutralna", String(container.stan)];
  const level = bad ? "krytyczne" : (problemKontenera(container) ? "uwaga" : known[0]);
  const stateText = zlyKodKontenera(container) ? "Zakończony z błędem" : known[1];
  return { id: container.nazwa, name: container.nazwa, container, level, stateText, rank: areaRank(level) };
}

function cntName(ctx, row) {
  const c = row.container;
  return [h("a", { klasa: "table-nazwa-wiersza", href: adresKontenera(ctx.nazwa, c.nazwa) }, c.nazwa),
    c.projekt ? h("span", { klasa: "table-druga-linia", opis: "Projekt (zestaw kontenerów), do którego należy kontener." }, "projekt " + c.projekt) : null];
}

function cntState(row) {
  const c = row.container;
  return [plakietkaStanuKontenera(c), liczbaLub(c.restarty, 0) > 0 ? h("span", { klasa: "table-pod-wartoscia", opis: "Ile razy Docker sam uruchomił ten kontener ponownie." }, "ponownych startów: " + c.restarty) : null];
}

function cntOpen(ctx, container, action) {
  otworzOknoAkcji(kontekstZarzadzania(action, ctx.nazwa, { kontener: container.nazwa }, "Kontenery", [["Serwer", ctx.nazwa], ["Kontener", container.nazwa], ["Obraz", tekstLub(container.obraz, "—")]]));
}

function cntActions(ctx, row) {
  const c = row.container;
  const allowed = dostepneDzialaniaKontenera(c);
  const primary = ["restartuj-kontener", "uruchom-kontener", "wznow-kontener"].find((action) => allowed.includes(action)) || null;
  const items = allowed.filter((action) => action !== primary).map((action) => ({
    id: "cnt-" + action, label: DZIALANIA_KONTENEROW[action].tekst, danger: action === "usun-kontener", disabled: !!ctx.blokada, reason: ctx.blokada,
    opis: OPISY.zarzadzanie.przyciski[DZIALANIA_KONTENEROW[action].opisRef], onclick: () => cntOpen(ctx, c, action),
  }));
  if (!allowed.length) items.push({ id: "cnt-blocked", label: "Zmiany niedostępne", disabled: true, reason: "Kontener jest w stanie, w którym strona nie oferuje działań." });
  items.push({ id: "cnt-page", label: "Strona kontenera", href: adresKontenera(ctx.nazwa, c.nazwa) });
  return {
    main: primary ? { label: CNT_SHORT[primary], icon: CNT_ICONS[primary], opis: OPISY.zarzadzanie.przyciski[DZIALANIA_KONTENEROW[primary].opisRef], onclick: () => cntOpen(ctx, c, primary), attrs: { "aria-disabled": ctx.blokada ? "true" : null } } : null,
    more: items,
  };
}

function cntMounts(ctx, container) {
  const data = montowaniaKontenerow(ctx.nazwa);
  const entry = data ? data.find((x) => x.nazwa === container.nazwa) : null;
  if (!data) return h("p", { klasa: "przyciszone", klucz: "kontenery|montowania|czeka" }, "Woluminy i katalogi: pobieram…");
  if (!entry || !entry.montowania.length) return h("p", { klasa: "przyciszone", klucz: "kontenery|montowania|brak" }, "Kontener nie ma woluminów ani podłączonych katalogów.");
  return h("ul", { klasa: "containers-montowania", klucz: "kontenery|montowania|" + container.nazwa }, entry.montowania.filter((m) => m && typeof m === "object").map((m, i) => h("li", { klasa: "containers-montowanie", klucz: "m|" + i },
    h("p", { klasa: "containers-montowanie-opis" }, h("strong", null, opisMontowania(m)), " jako ", h("span", { klasa: "mono table-mono" }, m.cel), " · ", m.zapis ? "odczyt i zapis" : "tylko odczyt"),
    podlaczonyZasob(ctx.nazwa, m, container.nazwa).slice(1))));
}

function cntDetails(ctx, row) {
  const c = row.container;
  const health = c.zdrowie ? (ZDROWIE_KONTENEROW[c.zdrowie] || null) : null;
  return [
    factList({
      key: "kontener-" + c.nazwa, label: "Szczegóły kontenera " + c.nazwa,
      items: [
        { id: "stan", label: "Stan", value: row.stateText, state: { level: zlyKodKontenera(c) ? "krytyczne" : (STANY_KONTENEROW[c.stan] || ["neutralna"])[0], text: row.stateText } },
        { id: "zdrowie", label: "Kontrola działania", value: health ? health[1] : "Brak kontroli", state: health ? { level: health[0], text: health[1] } : null },
        { id: "od", label: "Od kiedy", value: c.od ? dataGodzina(c.od) + " (" + (wiekOd(c.od) || "krótko") + ")" : null },
        { id: "pamiec", label: "Pamięć", value: c.pamiec_b === null || c.pamiec_b === undefined ? null : bajty(c.pamiec_b) },
        { id: "restarty", label: "Ponowne starty", value: liczbaLub(c.restarty, 0) },
        { id: "kod", label: "Kod zakończenia", value: Number.isFinite(c.kod_wyjscia) ? c.kod_wyjscia + (c.oom === true ? " (brak pamięci)" : "") : null },
        { id: "obraz", label: "Obraz", value: c.obraz, mono: true, copy: true },
        { id: "projekt", label: "Projekt", value: c.projekt },
      ],
    }),
    cntMounts(ctx, c),
    h("p", { klasa: "area-links", klucz: "kontenery|linki|" + c.nazwa }, linkStrzalka("Strona kontenera i dziennik", adresKontenera(ctx.nazwa, c.nazwa))),
  ];
}

function cntBulk(ctx, key, chosen) {
  return Object.keys(DZIALANIA_KONTENEROW).map((action) => {
    const label = DZIALANIA_KONTENEROW[action].tekst;
    return areaBulkButton({
      id: action, label, verb: label, what: "kontenerów", ctx, tableKey: key, parallel: 3, danger: action === "usun-kontener" || action === "zatrzymaj-kontener",
      title: (n) => label + ": " + ilosc(n, "kontener", "kontenery", "kontenerów") + "?", name: (row) => row.container.nazwa, effects: CNT_BULK_EFFECTS[action],
      risk: { level: action === "usun-kontener" ? "wysokie" : (action === "uruchom-kontener" || action === "wznow-kontener" ? "niskie" : "srednie"), reason: "Dotyczy wszystkich zaznaczonych kontenerów." },
      reversible: action === "usun-kontener" ? { value: "no", note: "Usunięty kontener trzeba utworzyć od nowa (np. docker compose up)." } : { value: "yes", note: "Odwrotnym działaniem z tej samej listy." },
      eligible: (row) => (dostepneDzialaniaKontenera(row.container).includes(action) ? true : "Nie dotyczy kontenera w stanie „" + tekstLub(row.container.stan, "?") + "”."),
      run: (row) => wykonajNaprawe(ctx.nazwa, action, { kontener: row.container.nazwa }), doneText: (n) => label + ": " + ilosc(n, "kontener", "kontenery", "kontenerów"),
    }, chosen);
  });
}

function cntMountRows(data) {
  return tablica(data && data.kontenery).filter((x) => x && typeof x.nazwa === "string" && Array.isArray(x.montowania)).flatMap((x) => x.montowania.map((m, i) => ({ id: x.nazwa + "|" + i, name: x.nazwa, mount: m })));
}

function cntMountsSection(ctx) {
  const key = areaKey(ctx, "kontenery-montowania");
  const entry = wpisZarzadzania(ctx.nazwa + "|kontenery-montowania");
  const resource = areaListEntryResource(entry, () => pobierzMontowania(ctx.nazwa), (data) => cntMountRows(data).length === 0);
  return section({
    key: "kontenery-montowania", title: "Woluminy i katalogi", subtitle: "Co jest podłączone do kontenerów z listy. Ścieżkę woluminu albo katalogu otworzysz w eksploratorze.", collapsible: true, collapsed: true,
    resource, resourceOptions: { what: "woluminy i katalogi kontenerów", emptyWhat: "woluminów ani podłączonych katalogów", height: 160 },
    render: (data) => dataTable({
      key, label: "Woluminy i katalogi kontenerów", rows: cntMountRows(data), emptyText: "Żaden kontener nie ma woluminów ani podłączonych katalogów.",
      columns: [
        { id: "mkontener", label: "Kontener", priority: 1, main: true, value: (r) => r.name, render: (r) => h("a", { klasa: "table-nazwa-wiersza", href: adresKontenera(ctx.nazwa, r.name) }, r.name) },
        { id: "mpodlaczone", label: "Podłączone", priority: 1, value: (r) => r.mount.zrodlo || r.mount.nazwa, render: (r) => podlaczonyZasob(ctx.nazwa, r.mount, r.name) },
        { id: "mmiejsce", label: "W kontenerze", priority: 2, value: (r) => r.mount.cel, render: (r) => h("span", { klasa: "mono table-mono" }, r.mount.cel) },
        { id: "mzapis", label: "Zapis", priority: 3, value: (r) => (r.mount.zapis ? 1 : 0), render: (r) => (r.mount.zapis ? "odczyt i zapis" : "tylko odczyt") },
      ],
    }),
  });
}

function cntSummary(list) {
  const running = list.filter((c) => c.stan === "dziala").length;
  const stopped = list.filter((c) => c.stan === "zatrzymany").length;
  const problems = list.filter(problemKontenera).length;
  return [
    { id: "dziala", label: "Działa", value: running + " z " + list.length },
    { id: "zakonczone", label: "Zakończone", value: stopped },
    { id: "problemy", label: "Wymagają uwagi", value: problems, state: problems ? { level: "krytyczne", text: "Do sprawdzenia" } : { level: "ok", text: "Brak" } },
    { id: "bezkontroli", label: "Bez kontroli działania", value: list.filter((c) => c.stan === "dziala" && !c.zdrowie).length, hint: OPISY.stany.zdrowie.brak },
  ];
}

export function trescKontenerowWidok(ctx) {
  const key = areaKey(ctx, "kontenery");
  const problem = areaUnavailable(ctx.st.kontenery);
  const list = problem ? [] : kontenery(ctx.st);
  const rows = list.map(cntRow);
  const resource = areaResource(ctx, rows, problem ? "Nie udało się odczytać kontenerów: " + problem : null);
  const running = list.filter((c) => c.stan === "dziala").length;
  const problems = list.filter(problemKontenera).length;
  const columns = [
    { id: "kontener", label: "Kontener", priority: 1, sortable: true, main: true, value: (r) => r.name, render: (r) => cntName(ctx, r) },
    { id: "stan", label: "Stan", priority: 1, sortable: true, value: (r) => r.rank, render: cntState },
    { id: "zdrowie", label: "Kontrola działania", priority: 2, sortable: true, value: (r) => r.container.zdrowie || "", render: (r) => plakietkaZdrowia(r.container) },
    { id: "od", label: "Od kiedy", priority: 3, sortable: true, value: (r) => ms(r.container.od), render: (r) => wiekOd(r.container.od) || "—" },
    { id: "pamiec", label: "Pamięć", priority: 4, sortable: true, numeric: true, value: (r) => r.container.pamiec_b, render: (r) => bajty(r.container.pamiec_b) },
    { id: "obraz", label: "Obraz", priority: 4, value: (r) => r.container.obraz || "", render: (r) => h("span", { klasa: "mono table-mono", opis: r.container.obraz ? "Pełna nazwa obrazu: " + r.container.obraz : null }, tekstLub(r.container.obraz, "—")) },
  ];
  const dimensions = [
    { id: "stan", label: "Stan", value: (r) => areaToken(r.stateText), options: areaStateOptions(rows, (r) => r.level, (r) => r.stateText) },
    { id: "projekt", label: "Projekt", value: (r) => areaToken(r.container.projekt || "brak"), options: areaOptions(rows, (r) => r.container.projekt || "brak", (v) => (v === "brak" ? "Bez projektu" : v)) },
    { id: "zdrowie", label: "Kontrola", value: (r) => areaToken(r.container.zdrowie || "brak"), options: areaOptions(rows, (r) => r.container.zdrowie || "brak", (v) => (ZDROWIE_KONTENEROW[v] ? ZDROWIE_KONTENEROW[v][1] : "Brak kontroli")) },
  ];
  const listNode = () => areaList({
    key, ctx, items: rows, label: "Kontenery serwera " + ctx.nazwa, defaultSort: "stan", columns, dimensions, emptyText: "Na tym serwerze nie ma kontenerów.", step: 20,
    text: (r) => r.name + " " + (r.container.obraz || "") + " " + (r.container.projekt || "") + " " + r.stateText, rowLabel: (r) => r.name, select: true,
    bulk: (chosen) => cntBulk(ctx, key, chosen), actions: (r) => cntActions(ctx, r), expand: areaExpand("szczegóły kontenera", (r) => cntDetails(ctx, r), 240),
  });
  return {
    statystyki: [],
    tresc: [
      notatkaNapraw(ctx),
      problem ? null : areaSummary("kontenery", cntSummary(list), "Stan kontenerów", [running + " z " + list.length + " działa", problems ? problems + " wymaga uwagi" : null].filter(Boolean).join(" · ")),
      areaSection({ key: "kontenery", title: "Kontenery Docker", subtitle: "Najpierw kontenery wymagające uwagi; zaznacz kilka, żeby uruchomić je, zatrzymać albo uruchomić ponownie jednym potwierdzeniem." },
        resource, { what: "listę kontenerów", emptyWhat: "kontenerów", height: 240 }, listNode),
      problem ? null : cntMountsSection(ctx),
    ],
  };
}
