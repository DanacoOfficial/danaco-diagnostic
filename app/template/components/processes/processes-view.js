// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { bajty, dataGodzina, ilosc, liczba, liczbaLub, procent, tablica, tekstLub, wiek, wiekOd } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresObszaru, adresSesji, adresUslugi } from "../../common/routes.js";
import { KATEGORIE_PROCESOW, notatkaNapraw } from "../../common/for-areas.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { formularzListyProcesow, pobierzListeProcesow, podsumowaniePorzadku, procesyDoPrzejrzenia, STANY_GRUP, odswiezListeProcesowPoNaprawie, wpisListyProcesow, wyczyscListeProcesow } from "./processes.js";
import { STANY_SESJI_CLAUDE, komorkaProjektu, nazwaProjektu, plakietkaWaznosci } from "../services/services.js";
import { poleTekstowe, poleWyboru } from "../../common/management.js";
import { przyciskAkcji } from "../button/button.js";
import { otworzOknoAkcji } from "../repair-window/repair-window.js";
import { wykonajNaprawe } from "../bulk-selection/bulk-selection.js";
import { queryTabs } from "../page-tabs/page-tabs.js";
import { dataTable } from "../data-table/data-table.js";
import { section } from "../section/section.js";
import { factList } from "../fact-list/fact-list.js";
import { plakietka } from "../badge/badge.js";
import { areaBulkButton, areaListEntryResource, areaExpand, areaKey, areaList, areaOptions, areaRank, areaResource, areaSection, areaStateOptions, areaSummary, areaToken, areaUnavailable } from "../services/area-list.js";
import { prcActions, prcBulk, prcColumn, prcDetails, prcMemory, prcRow } from "./process-rows.js";

/* ---------- Obszar „Procesy”: trzy karty w adresie (`?karta=`): „Do przejrzenia” (procesy wymagające uwagi), „Grupy i sesje” (porządek procesów) i „Wyszukiwanie” ----------
   Każda karta ma jedną listę z `data-table` (sortowanie, zaznaczanie, wiersz rozwijany `?row=`, „Działania”); karty z `filter-list` (szukaj, chipy, „N z M”) to pierwsza i druga,
   a wyszukiwanie procesów robi usługa na żądanie (formularz, wynik w tabeli). Zakończenie procesu to czynność niszcząca: w wierszu w menu „⋯”, zbiorczo — jedno okno potwierdzenia. */
const PRV_TABS = [{ id: "przeglad", label: "Do przejrzenia" }, { id: "grupy", label: "Grupy i sesje" }, { id: "szukaj", label: "Wyszukiwanie" }];
const PRV_GROUP_TYPES = { pozostalosci: "Pozostałości", bezczynne: "Bezczynne", przegladarki: "Przeglądarki", sesje: "Sesje i ich procesy", uslugi: "Usługi i kontenery", inne: "Pozostałe" };

function prvSubject(row) {
  return row.zombie ? row.parent : row.p;
}

function prvAttentionRow(item) {
  const { kategoria, p } = item;
  const level = kategoria.poziom;
  if (kategoria.id === "zombie") {
    const parent = p.rodzic && typeof p.rodzic === "object" ? p.rodzic : null;
    return { id: "zombie:" + p.pid, name: tekstLub(p.nazwa, "proces"), p: { nazwa: p.nazwa, pid: p.pid, od: p.od, stan: "Z" }, target: parent, parent, zombie: true, kategoria, level, rank: areaRank(level) };
  }
  return prcRow(p, { id: kategoria.id + ":" + p.pid + ":" + p.start, kategoria, level, rank: areaRank(level) });
}

function prvAttentionDetails(ctx, row) {
  if (!row.zombie) return prcDetails(ctx, row);
  const parent = row.parent;
  return [factList({
    key: "zombie-" + row.id, label: "Szczegóły zakończonego procesu " + row.name,
    items: [
      { id: "pid", label: "PID", value: row.p.pid },
      { id: "od", label: "Czeka na odebranie od", value: row.p.od ? dataGodzina(row.p.od) + " (" + (wiekOd(row.p.od) || "krótko") + ")" : null, hint: OPISY.stany.proces.Z },
      { id: "nadrzedny", label: "Program nadrzędny", value: parent ? tekstLub(parent.nazwa, "proces") + " (PID " + parent.pid + ")" : "nieznany", hint: OPISY.procesy.nadrzedny },
      { id: "pamiec", label: "Pamięć programu nadrzędnego", value: parent && parent.pamiec_b !== undefined ? bajty(parent.pamiec_b) : null },
      { id: "uzytkownik", label: "Użytkownik programu nadrzędnego", value: parent ? parent.uzytkownik : null },
    ],
  })];
}

function prvAttentionTab(ctx, st) {
  const key = areaKey(ctx, "procesy");
  const problem = areaUnavailable(st.procesy);
  const items = problem ? [] : procesyDoPrzejrzenia(st);
  const rows = items.map(prvAttentionRow);
  const resource = areaResource(ctx, rows, problem ? "Nie udało się odczytać procesów: " + problem : null);
  const columns = [
    prcColumn(ctx, "proces", 1),
    { id: "rodzaj", label: "Rodzaj", priority: 1, sortable: true, value: (r) => r.rank, render: (r) => plakietka(r.kategoria.poziom, r.kategoria.pojedyncza, OPISY.procesy[r.kategoria.id]) },
    prcColumn(ctx, "pamiec", 2, { value: (r) => (prvSubject(r) || {}).pamiec_b, render: (r) => (prvSubject(r) ? prcMemory(prvSubject(r), true) : "—") }),
    prcColumn(ctx, "grupa", 3, { value: (r) => (prvSubject(r) || {}).grupa || "", render: (r) => ((prvSubject(r) || {}).grupa ? prvGroupName(prvSubject(r)) : "—") }),
    prcColumn(ctx, "od", 4),
    prcColumn(ctx, "uzytkownik", 4, { value: (r) => (prvSubject(r) || {}).uzytkownik || "", render: (r) => (prvSubject(r) || {}).uzytkownik || "—" }),
  ];
  const dimensions = [{ id: "rodzaj", label: "Rodzaj", value: (r) => r.kategoria.id, options: KATEGORIE_PROCESOW.filter((k) => rows.some((r) => r.kategoria.id === k.id)).map((k) => ({ value: k.id, label: k.mnoga })) }];
  const list = () => areaList({
    key, ctx, items: rows, label: "Procesy wymagające uwagi na serwerze " + ctx.nazwa, defaultSort: "rodzaj", columns, dimensions,
    emptyText: "Wszystkie procesy działają, jak powinny (" + ilosc(liczbaLub((st.procesy || {}).liczba, 0), "proces", "procesy", "procesów") + " na serwerze).", step: 20,
    text: (r) => r.name + " " + (r.p.polecenie || "") + " " + ((prvSubject(r) || {}).grupa || "") + " " + r.kategoria.mnoga, rowLabel: (r) => r.name, select: true,
    bulk: (chosen) => prcBulk(ctx, key, chosen), actions: prcActions(ctx), expand: areaExpand("szczegóły procesu", (r) => prvAttentionDetails(ctx, r), 240),
  });
  return areaSection({ key: "procesy", title: "Procesy wymagające uwagi", subtitle: "Zakończone, pozostawione po sesjach, czekające na dysk, bezczynne i wstrzymane. Zakończenie procesu jest w menu „⋯” przy wierszu albo zbiorczo po zaznaczeniu." },
    resource, { what: "listę procesów", emptyWhat: "procesów do przejrzenia", height: 240 }, list);
}

function prvGroupName(p) {
  return h("span", { opis: "Pełna nazwa grupy: " + p.grupa }, (p.grupa.endsWith(".service") ? "Usługa " + p.grupa.replace(/\.service$/, "") : p.grupa));
}

/* ---------- Grupy i sesje ---------- */
function prvGroupType(g) {
  if (g.pozostalosc === true) return "pozostalosci";
  if (g.stan === "bezczynna") return "bezczynne";
  if (g.rodzaj === "przegladarka") return "przegladarki";
  if (g.rodzaj === "sesja" || g.rodzaj === "procesy-sesji") return "sesje";
  if (g.rodzaj === "usluga" || g.rodzaj === "kontener") return "uslugi";
  return "inne";
}

function prvGroupState(g) {
  const known = STANY_GRUP[g.stan] || ["neutralna", String(g.stan)];
  let text = known[1];
  if (g.stan === "bezczynna" && Number.isFinite(g.bezczynna_od_s)) text += " od " + (g.bezczynna_co_najmniej ? "co najmniej " : "") + wiek(g.bezczynna_od_s);
  return { level: known[0], text, label: known[1] };
}

function prvGroupRow(g) {
  const state = prvGroupState(g);
  return { id: g.id, name: tekstLub(g.nazwa, "grupa"), g, type: prvGroupType(g), state, level: state.level, rank: areaRank(state.level) };
}

function prvSessionLine(g) {
  const session = g.sesja;
  const state = g.stan_sesji;
  if (!state) return { tekst: tekstLub(g.opis, null), opis: tekstLub(g.opis, null) };
  const withoutSession = {
    ssh: g.serwer_sesji ? "Sesja z serwera " + g.serwer_sesji + " (połączenie SSH)" : "Sesja z innego serwera lub komputera (połączenie SSH)", reczna: "Uruchomiona ręcznie", nieznana: "Sesja nieznana",
  }[state];
  let text = withoutSession;
  if (!text) {
    const last = session && session.ostatnia_aktywnosc ? wiekOd(session.ostatnia_aktywnosc) : null;
    const stateText = state === "bezczynna" && Number.isFinite(session && session.bezczynna_od_s) ? "bezczynna od " + wiek(session.bezczynna_od_s)
      : (state === "zakonczona" ? "zakończona" + (last ? " " + last + " temu" : "") : (STANY_SESJI_CLAUDE[state] || [null, ""])[1].toLowerCase());
    text = "Sesja " + stateText + (session && session.nazwa ? " · „" + session.nazwa + "”" : "");
  }
  const full = [tekstLub(g.opis, null), OPISY.stanySesjiClaude[state] || null, session && session.cel ? "Cel sesji: " + session.cel : null].filter(Boolean).join(" ");
  return { tekst: text, opis: full };
}

function prvGroupLink(ctx, g) {
  if (g.rodzaj === "usluga") return h("a", { klasa: "table-nazwa-wiersza", href: adresUslugi(ctx.nazwa, g.nazwa) }, g.nazwa);
  if (g.rodzaj === "sesja" && g.sesja && Number.isFinite(g.sesja.pid) && g.sesja.start !== undefined && g.sesja.start !== null) return h("a", { klasa: "table-nazwa-wiersza", href: adresSesji(ctx.nazwa, { pid: g.sesja.pid, start: g.sesja.start }) }, g.nazwa);
  return h("span", { klasa: "table-nazwa-wiersza" }, tekstLub(g.nazwa, "Grupa"));
}

function prvGroupNameCell(ctx, row) {
  const g = row.g;
  const line = prvSessionLine(g);
  return [prvGroupLink(ctx, g), line.tekst ? h("span", { klasa: "table-druga-linia", opis: line.opis }, line.tekst) : null];
}

function prvEndRemnantContext(group, server) {
  const all = !group;
  return {
    serwer: server, akcja: "zakoncz-pozostalosci", cel: all ? { wszystkie: true } : { grupa: group.id },
    tytul: all ? "Zakończyć wszystkie pozostałości?" : "Zakończyć pozostałość?", przycisk: "Zakończ pozostałości",
    fakty: [["Serwer", server], ["Co", all ? "wszystkie pozostałości po sesjach" : group.nazwa], ["Procesów", group ? String(group.procesy) : null], ["Pamięć", group ? bajty(group.pamiec_b) : null]],
    coSieStanie: ["Każdy proces pozostałości dostanie prośbę o zakończenie, a po 10 sekundach — jeśli nadal działa — zostanie zakończony siłą.", "Strona jeszcze raz sprawdzi, że to te same procesy i że nadal są pozostałością. Procesów żywej sesji nie ruszy."],
    ryzyko: { poziom: "niskie", powod: "To procesy po zakończonej sesji i nikt na nie nie czeka." }, cofniecie: "Nie. Zakończonych procesów nie da się przywrócić.", ostrzezenia: [],
  };
}

function prvGroupActions(ctx) {
  return (row) => {
    const g = row.g;
    const items = [];
    if (g.pozostalosc) {
      items.push({
        id: "prv-end-remnant", label: "Zakończ pozostałość", danger: true, disabled: !g.mozna_zakonczyc || !!ctx.blokada,
        reason: ctx.blokada || tekstLub(g.powod_pominiecia, "Zbiorczo nie ma tu czego kończyć. Poszczególne procesy grupy kończysz osobno, przyciskiem przy procesie."),
        opis: "Pokaże, co dokładnie zostanie zakończone, a potem poprosi o potwierdzenie w oknie.", onclick: () => otworzOknoAkcji(prvEndRemnantContext(g, ctx.nazwa)),
      });
    }
    return { main: null, more: items };
  };
}

function prvGroupBulk(ctx, key, chosen) {
  return [areaBulkButton({
    id: "zakoncz-pozostalosci", label: "Zakończ pozostałości", verb: "Zakończ pozostałości", what: "grup", ctx, tableKey: key, danger: true, parallel: 2,
    title: (n) => "Zakończyć pozostałości: " + ilosc(n, "grupa", "grupy", "grup") + "?", name: (row) => row.name, risk: { level: "niskie", reason: "To procesy po zakończonych sesjach i nikt na nie nie czeka." },
    effects: ["Dla każdej grupy usługa jeszcze raz sprawdzi, że to nadal pozostałość, i zakończy jej procesy (SIGTERM, po 10 s SIGKILL).", "Procesów żywej sesji nie ruszy."],
    reversible: { value: "no", note: "Zakończonych procesów nie da się przywrócić." },
    eligible: (row) => (row.g.pozostalosc && row.g.mozna_zakonczyc ? true : (row.g.pozostalosc ? tekstLub(row.g.powod_pominiecia, "Tę grupę kończy się pojedynczo, przy procesach.") : "To nie jest pozostałość po sesji — jej procesy kończy się na karcie „Do przejrzenia”.")),
    run: (row) => wykonajNaprawe(ctx.nazwa, "zakoncz-pozostalosci", { grupa: row.g.id }), doneText: (n) => "Zakończono pozostałości: " + ilosc(n, "grupa", "grupy", "grup"),
  }, chosen)];
}

function prvGroupDetails(ctx, row) {
  const g = row.g;
  const line = prvSessionLine(g);
  return [factList({
    key: "grupa-" + row.id, label: "Szczegóły grupy " + row.name,
    items: [
      { id: "stan", label: "Stan", value: row.state.text, state: { level: row.state.level, text: row.state.label }, hint: g.powod || OPISY.stanyGrup[g.stan] || null },
      { id: "sesja", label: "Sesja", value: line.tekst, hint: line.opis },
      { id: "procesy", label: "Procesy", value: liczbaLub(g.procesy, 0) },
      { id: "pamiec", label: "Pamięć", value: bajty(g.pamiec_b) },
      { id: "projekt", label: "Projekt", value: nazwaProjektu(g.projekt) },
      { id: "cpu", label: "CPU od uruchomienia", value: Number.isFinite(g.cpu_od_startu_proc) ? procent(g.cpu_od_startu_proc, 2) : null },
    ],
  })];
}

function prvGroupsTab(ctx) {
  const po = app.porzadek;
  const data = po.klucz === ctx.nazwa ? po.dane : null;
  const groups = data ? tablica(data.grupy).filter((g) => g && typeof g === "object" && typeof g.id === "string") : null;
  const resource = areaListEntryResource({ dane: groups, blad: po.klucz === ctx.nazwa ? po.blad : null, trwa: po.klucz !== ctx.nazwa || po.trwa, pobrano: po.pobrano }, () => { po.pobrano = 0; odswiezWidok(); }, (list) => list.length === 0);
  const key = areaKey(ctx, "procesy-grupy");
  const rowsOf = (list) => list.map(prvGroupRow);
  const render = (list) => {
    const rows = rowsOf(list);
    const columns = [
      { id: "grupa", label: "Grupa i sesja", priority: 1, sortable: true, main: true, value: (r) => r.name, render: (r) => prvGroupNameCell(ctx, r) },
      { id: "stan", label: "Stan", priority: 1, sortable: true, value: (r) => r.rank, render: (r) => plakietka(r.state.level, r.state.text, OPISY.stanyGrup[r.g.stan] || null) },
      { id: "pamiec", label: "Pamięć", priority: 2, sortable: true, numeric: true, value: (r) => r.g.pamiec_b, render: (r) => [bajty(r.g.pamiec_b) || "—", h("span", { klasa: "table-pod-wartoscia" }, ilosc(liczbaLub(r.g.procesy, 0), "proces", "procesy", "procesów"))] },
      { id: "waznosc", label: "Ważność", priority: 3, sortable: true, value: (r) => r.g.waznosc || "", render: (r) => plakietkaWaznosci(r.g.waznosc) },
      { id: "projekt", label: "Projekt", priority: 4, sortable: true, value: (r) => nazwaProjektu(r.g.projekt) || "", render: (r) => komorkaProjektu(r.g.projekt) },
    ];
    const dimensions = [
      { id: "typ", label: "Rodzaj", value: (r) => r.type, options: Object.keys(PRV_GROUP_TYPES).filter((id) => rows.some((r) => r.type === id)).map((id) => ({ value: id, label: PRV_GROUP_TYPES[id] })) },
      { id: "stan", label: "Stan", value: (r) => areaToken(r.state.label), options: areaStateOptions(rows, (r) => r.level, (r) => r.state.label) },
      { id: "projekt", label: "Projekt", value: (r) => areaToken(r.g.projekt || "brak"), options: areaOptions(rows, (r) => r.g.projekt || "brak", (v) => (v === "brak" ? "Bez projektu" : nazwaProjektu(v))) },
    ];
    return areaList({
      key, ctx, items: rows, label: "Grupy procesów serwera " + ctx.nazwa, defaultSort: "stan", columns, dimensions, emptyText: "Brak grup procesów.", step: 20,
      text: (r) => [r.name, r.g.opis, nazwaProjektu(r.g.projekt), r.g.sesja && r.g.sesja.nazwa, r.g.sesja && r.g.sesja.cel].filter(Boolean).join(" "), rowLabel: (r) => r.name, select: true,
      bulk: (chosen) => prvGroupBulk(ctx, key, chosen), actions: prvGroupActions(ctx), expand: areaExpand("szczegóły grupy", (r) => prvGroupDetails(ctx, r), 200),
    });
  };
  const remnants = groups ? groups.filter((g) => g.pozostalosc === true) : [];
  const endable = remnants.filter((g) => g.mozna_zakonczyc);
  const procs = remnants.reduce((a, g) => a + liczbaLub(g.procesy, 0), 0);
  const memory = remnants.reduce((a, g) => a + liczbaLub(g.pamiec_b, 0), 0);
  const actions = endable.length ? h("button", {
    type: "button", klasa: "button button-obrys button-maly button-niebezpieczny", "data-akcja": "end-all-remnants", klucz: "prv|zakoncz-wszystkie",
    "aria-disabled": ctx.blokada ? "true" : null, opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : "Pokaże listę wszystkich procesów pozostałości, a potem poprosi o potwierdzenie w oknie.",
    onclick: () => otworzOknoAkcji(prvEndRemnantContext(null, ctx.nazwa)),
  }, "Zakończ wszystkie pozostałości (" + endable.length + ")") : null;
  return [
    section({ key: "procesy-grupy-info", title: "Pozostałości po sesjach", subtitle: remnants.length
      ? ilosc(remnants.length, "grupa", "grupy", "grup") + ", " + ilosc(procs, "proces", "procesy", "procesów") + ", " + (bajty(memory) || "—") + " pamięci." : (groups ? "Żaden proces nie został po zakończonej sesji." : "Sprawdzam, co zostało po sesjach."), actions }),
    areaSection({ key: "procesy-grupy", title: "Porządek procesów i sesji", subtitle: "Procesy pogrupowane tak, żeby było widać, do której sesji należą, czy pracują, czy są bezczynne i które zostały po zakończonej sesji." },
      resource, { what: "grupy procesów", emptyWhat: "grup procesów", height: 240 }, render),
  ];
}

/* ---------- Wyszukiwanie procesów (odczyt na żądanie) ---------- */
function prvSearchTable(ctx, d) {
  const key = areaKey(ctx, "procesy-lista");
  const valid = tablica(d.procesy).filter((p) => p && typeof p === "object" && Number.isFinite(p.pid) && p.start !== undefined && p.start !== null);
  const rows = valid.slice(0, 200).map((p) => prcRow(p));
  const columns = [prcColumn(ctx, "proces", 1), prcColumn(ctx, "pamiec", 1), prcColumn(ctx, "uzytkownik", 2), prcColumn(ctx, "grupa", 3), prcColumn(ctx, "od", 3)];
  const empty = d.razem
    ? ["Żaden proces nie pasuje do wyszukiwania. ", h("button", { type: "button", klasa: "link-strzalka", opis: OPISY.zarzadzanie.przyciski.wyczyscListeProcesow, onclick: () => wyczyscListeProcesow(ctx.nazwa) }, "Wyczyść wyszukiwanie")]
    : "Nie znaleziono żadnych procesów.";
  return [
    dataTable({
      key, label: "Procesy serwera " + ctx.nazwa + (tekstLub(d.szukaj, "") ? " pasujące do „" + d.szukaj + "”" : ""), rows, columns, defaultSort: "pamiec", select: true, rowLabel: (r) => r.name,
      bulk: (chosen) => prcBulk(ctx, key, chosen), actions: prcActions(ctx), expand: areaExpand("szczegóły procesu", (r) => prcDetails(ctx, r), 240), emptyText: empty,
    }),
    d.ucieto === true ? h("p", { klasa: "przyciszone", klucz: "prv|ucieta" }, "Lista jest ucięta do " + liczbaLub(d.pokazano, rows.length) + " procesów zajmujących najwięcej pamięci. Zawęż wyszukiwanie, żeby zobaczyć pozostałe.") : null,
    valid.length > rows.length ? h("p", { klasa: "przyciszone", klucz: "prv|ucieto" }, "Pokazano " + rows.length + " z " + valid.length + " procesów. Zawęż wyszukiwanie, żeby zobaczyć pozostałe.") : null,
  ];
}

function prvSearchTab(ctx) {
  const server = ctx.nazwa;
  const entry = wpisListyProcesow(server);
  const form = formularzListyProcesow(server);
  odswiezListeProcesowPoNaprawie(server, entry);
  let reason = null;
  if (app.tryb !== "na-zywo") reason = "Lista procesów jest dostępna, gdy strona ma połączenie z usługą diagnostyki.";
  else if (entry.trwa) reason = "Lista jest właśnie pobierana.";
  const resource = areaListEntryResource(entry, () => pobierzListeProcesow(server), (d) => tablica(d.procesy).length === 0 && !d.razem);
  if (!entry.dane && !entry.trwa && !entry.blad) Object.assign(resource, { state: "idle" });
  const summary = (d) => "Pokazano " + d.pokazano + " z " + ilosc(d.pasuje, "pasującego procesu", "pasujących procesów", "pasujących procesów") + " (na serwerze jest ich " + d.razem + "). Pobrano " + (dataGodzina(d.pobrano) || "przed chwilą") + ".";
  return [
    section({ key: "procesy-szukaj", title: "Wyszukiwanie procesów", subtitle: "Pełna lista procesów serwera pobierana na żądanie, z możliwością zakończenia wybranego procesu." },
      h("form", {
        klasa: "management-form", novalidate: true, autocomplete: "off", rola: "search", etykieta: "Wyszukiwanie procesów serwera " + server, klucz: "procesy-lista|formularz",
        onsubmit: (e) => { e.preventDefault(); if (!reason) pobierzListeProcesow(server); },
      },
      poleTekstowe({ klucz: "procesy-lista-szukaj", etykieta: "Szukaj procesu", wartosc: form.szukaj, maks: 100, opis: OPISY.zarzadzanie.pola.szukajProcesow, podpowiedz: "Nazwa, konto, polecenie albo PID", zmiana: (v) => { form.szukaj = v; } }),
      poleWyboru({ klucz: "procesy-lista-rodzaj", etykieta: "Pokaż", wartosc: form.jadro, opcje: [["nie", "Programy"], ["tak", "Programy i wątki jądra"]], opis: OPISY.zarzadzanie.pola.rodzajProcesow, zmiana: (v) => { form.jadro = v; } }),
      przyciskAkcji({
        klucz: "procesy-lista|szukaj", tekst: entry.trwa ? "Pobieram…" : (entry.dane ? "Szukaj" : "Pokaż procesy"), maly: false, wariant: "przycisk-obrys", dostepna: !reason, powodBlokady: reason,
        etykietaDostepna: "Pobierz listę procesów serwera " + server, opis: reason ? "Niedostępne: " + reason : OPISY.zarzadzanie.przyciski.szukajProcesow, dziala: () => pobierzListeProcesow(server),
      }))),
    entry.dane || entry.trwa || entry.blad
      ? areaSection({ key: "procesy-wynik", title: "Wynik wyszukiwania", subtitle: entry.dane ? summary(entry.dane) : null }, resource, { what: "listę procesów", emptyWhat: "pasujących procesów", height: 160 }, (d) => prvSearchTable(ctx, d))
      : h("p", { klasa: "przyciszone", klucz: "procesy-lista|wstep" }, "Lista nie jest jeszcze pobrana. Wpisz, czego szukasz, albo od razu kliknij „Pokaż procesy”."),
    h("p", { klasa: "przyciszone", klucz: "procesy-lista|maska" }, "Hasła, tokeny i klucze w poleceniach są zasłonięte znakami •••."),
  ];
}

function prvSummary(ctx, st) {
  const p = st.procesy;
  const items = procesyDoPrzejrzenia(st);
  const counts = Object.fromEntries(KATEGORIE_PROCESOW.map((k) => [k.id, items.filter((x) => x.kategoria.id === k.id).length]));
  const order = podsumowaniePorzadku(st);
  return [
    { id: "procesow", label: "Procesów", value: liczba(p.liczba, 0) },
    { id: "watkow", label: "Wątków", value: liczba(p.watki, 0), hint: OPISY.zasoby.watkiProcesow },
    ...(order ? [{ id: "pozostalosci", label: "Pozostałości po sesjach", value: order.grupy ? ilosc(order.grupy, "grupa", "grupy", "grup") + ", " + ilosc(order.procesy, "proces", "procesy", "procesów") + ", " + (bajty(order.pamiec_b) || "—") : "nic nie zostało", state: order.grupy ? { level: "uwaga", text: "Do zakończenia" } : null }] : []),
    ...KATEGORIE_PROCESOW.map((k) => ({ id: "kat-" + k.id, label: k.mnoga, value: counts[k.id], hint: OPISY.procesy[k.id], state: counts[k.id] ? { level: k.poziom, text: "Do przejrzenia" } : null })),
  ];
}

export function trescProcesyWidok(ctx) {
  const st = ctx.st;
  const p = st.procesy;
  const problem = areaUnavailable(p) || (!p || typeof p !== "object" ? "brak danych o procesach" : null);
  const tabs = queryTabs({ base: adresObszaru(ctx.nazwa, "procesy"), tabs: PRV_TABS.map((tab) => (tab.id === "przeglad" && !problem ? Object.assign({ count: procesyDoPrzejrzenia(st).length }, tab) : tab)), defaultId: "przeglad", params: app.trasa ? app.trasa.parametry : {}, label: "Karty obszaru Procesy", key: "karty-procesy" });
  const items = problem ? [] : procesyDoPrzejrzenia(st);
  const headline = problem ? null : [ilosc(liczbaLub(p.liczba, 0), "proces", "procesy", "procesów"), items.length ? items.length + " do przejrzenia" : "wszystko w normie"].join(" · ");
  const body = tabs.active === "grupy" ? prvGroupsTab(ctx) : (tabs.active === "szukaj" ? prvSearchTab(ctx) : [prvAttentionTab(ctx, st)]);
  return {
    statystyki: [],
    tresc: [notatkaNapraw(ctx), problem ? null : areaSummary("procesy", prvSummary(ctx, st), "Stan procesów", headline), tabs.node].concat(body),
  };
}
