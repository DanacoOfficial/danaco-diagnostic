// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { bajty, dataGodzina, ilosc, liczba, liczbaLub, pobierz, tablica, tekstLub, wiekOd } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresObszaru, adresPlikow } from "../../common/routes.js";
import { notatkaNapraw } from "../../common/for-areas.js";
import { podsumowaniePorzadku } from "../processes/processes.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { AKCJA_ZAKONCZ_SESJE, RODZAJE_SESJI_CLAUDE, STANY_DO_ODZYSKANIA, STANY_SESJI_NA_LISCIE, kluczListySesjiClaude, kontekstUsunSesje, kontekstZakonczSesje, listaSesjiZapisanych, plakietkaWierszaSesji, poleceniaPrzejecia, sciezkaRodzica, sesjeClaude, tekstRodzajuSesji, wierszeSesjiClaude } from "./code-cli-sessions.js";
import { adresTerminala } from "../terminal/terminal.js";
import { otworzOknoAkcji } from "../repair-window/repair-window.js";
import { wykonajNaprawe } from "../bulk-selection/bulk-selection.js";
import { komunikat } from "../message/message.js";
import { section } from "../section/section.js";
import { factList } from "../fact-list/fact-list.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { dataTable } from "../data-table/data-table.js";
import { areaBulkButton, areaExpand, areaKey, areaList, areaOptions, areaResource, areaSection, areaSummary, areaToken } from "../services/area-list.js";

/* ---------- Obszar „Sesje Claude”: sesje tego serwera — procesy ze stanu i sesje zapisane na dysku — w jednej liście z filtrami i tabelą (do odzyskania najpierw), wiersz rozwijany,
   „Przejmij” z wierszem, zakończenie i usunięcie do kosza zbiorczo jednym oknem potwierdzenia; link do zbiorczej strony „Sesje” (`#/sesje`) z obu serwerów ---------- */
const SES_ORDER = { osierocona: 0, token: 1, limit: 2, urwana: 3, aktywna: 4, bezczynna: 5, zapisana: 6 };
const SES_LEVEL = { osierocona: "uwaga", token: "krytyczne", limit: "uwaga", urwana: "uwaga", aktywna: "ok", bezczynna: "neutralna", zapisana: "info" };

function sesId(r) {
  return String(r.klucz).replace(/[^A-Za-z0-9_.:@/+-]/g, "_").slice(0, 190);
}

function sesRow(r) {
  const level = SES_LEVEL[r.stan] || "neutralna";
  return { id: sesId(r), name: r.tytul || "Sesja bez tytułu", r, level, stateLabel: STANY_SESJI_NA_LISCIE[r.stan] ? STANY_SESJI_NA_LISCIE[r.stan].tekst : r.stan, rank: (SES_ORDER[r.stan] === undefined ? 9 : SES_ORDER[r.stan]) };
}

function sesName(row) {
  const r = row.r;
  const lines = [];
  if (r.cel && r.cel !== r.tytul) lines.push(h("span", { klasa: "table-druga-linia", opis: r.cel }, r.cel));
  else if (!r.cel) lines.push(h("span", { klasa: "table-druga-linia", opis: "Sesja nie uzupełniła celu w swoim opisie (README.md)." }, "bez opisu"));
  return [h("a", { klasa: "table-nazwa-wiersza", href: r.adres, "data-akcja": "session-open" }, row.name), ...lines];
}

function sesCanEnd(r) {
  return !!(r.proces && tablica(r.proces.akcje).includes(AKCJA_ZAKONCZ_SESJE));
}

function sesTakeover(r) {
  if (!STANY_DO_ODZYSKANIA.includes(r.stan) || !r.zapis) return null;
  const takeover = poleceniaPrzejecia(r.zapis).find((x) => x.klucz === "przejmij");
  return takeover ? { href: adresTerminala(r.serwer, { katalog: takeover.katalog, wstaw: takeover.wstaw }), command: takeover.polecenie } : null;
}

function sesActions(ctx) {
  return (row) => {
    const r = row.r;
    const takeover = sesTakeover(r);
    const items = [];
    if (r.zapis && (r.zapis.katalog_sesji || tablica(r.zapis.transkrypty).length)) {
      const dir = r.zapis.katalog_sesji || sciezkaRodzica(String(r.zapis.transkrypty[0]));
      items.push({ id: "ses-dir", label: "Katalog sesji", href: adresPlikow(r.serwer, dir), opis: OPISY.sesjeClaude.przyciski.katalogSesji });
    }
    if (sesCanEnd(r)) items.push({ id: "ses-end", label: "Zakończ sesję", danger: true, disabled: !!ctx.blokada, reason: ctx.blokada, opis: OPISY.sesjeClaude.przyciski.zakonczSesje, onclick: () => otworzOknoAkcji(kontekstZakonczSesje(r)) });
    else if (!r.proces && r.zapis) items.push({ id: "ses-remove", label: "Usuń do kosza", danger: true, disabled: !!ctx.blokada, reason: ctx.blokada, opis: OPISY.sesjeClaude.przyciski.usunSesje, onclick: () => otworzOknoAkcji(kontekstUsunSesje(r)) });
    if (takeover) items.push({ id: "ses-copy", label: "Kopiuj polecenie przejęcia", opis: "Kopiuje do schowka: " + takeover.command, onclick: () => { if (navigator.clipboard) navigator.clipboard.writeText(takeover.command); } });
    items.push({ id: "ses-page", label: "Strona sesji", href: r.adres });
    return { main: takeover ? { label: "Przejmij", icon: "strzalka", href: takeover.href, opis: "Otwiera terminal serwera " + r.serwer + " i wstawia polecenie przejęcia bez wykonania; uruchamiasz je klawiszem Enter." } : null, more: items };
  };
}

function sesDetails(row) {
  const r = row.r;
  const z = r.zapis;
  return [factList({
    key: "sesja-" + row.id, label: "Szczegóły sesji " + row.name,
    items: [
      { id: "stan", label: "Stan", value: row.stateLabel, state: { level: row.level, text: row.stateLabel }, hint: (STANY_SESJI_NA_LISCIE[r.stan] || {}).opis || OPISY.stanySesjiClaude[r.stan] || null },
      { id: "rodzaj", label: "Rodzaj", value: tekstRodzajuSesji(r), hint: (RODZAJE_SESJI_CLAUDE[r.kategoria] || RODZAJE_SESJI_CLAUDE.inne).opis },
      { id: "cel", label: "Cel", value: r.cel },
      { id: "projekt", label: "Katalog projektu", value: r.katalogProjektu, mono: true, copy: true },
      { id: "konto", label: "Konto", value: r.konto },
      { id: "aktywnosc", label: "Ostatnia aktywność", value: r.ostatnia ? dataGodzina(r.ostatnia) + " (" + (wiekOd(r.ostatnia) || "chwilę") + " temu)" : "brak śladów" },
      { id: "dysk", label: "Na dysku", value: z ? bajty(z.rozmiar_b) : null },
      { id: "proces", label: "Proces", value: r.proces ? "PID " + r.proces.pid : "nie działa", hint: r.proces ? bajty(r.proces.pamiec_b) : null },
    ],
  }), h("p", { klasa: "area-links", klucz: "sesja|linki|" + row.id }, linkStrzalka("Opis, przebieg rozmowy i polecenia przejęcia", r.adres))];
}

function sesBulk(ctx, key, chosen) {
  return [
    areaBulkButton({
      id: "usun", label: "Usuń do kosza", verb: "Usuń do kosza", what: "sesji", ctx, tableKey: key, danger: true, parallel: 3, title: (n) => "Usunąć do kosza " + ilosc(n, "sesję", "sesje", "sesji") + "?", name: (row) => row.name + " · " + row.r.serwer,
      effects: ["Katalog sesji i transkrypt rozmowy każdej sesji trafią do kosza serwera.", "Przed usunięciem usługa sprawdzi, że proces sesji nie działa i że sesja niczego nie zapisuje."],
      risk: { level: "niskie", reason: "Sesje nie działają, a pliki trafiają do kosza, z którego można je przywrócić." }, reversible: { value: "yes", note: "Przed najbliższym czyszczeniem kosza: przywróć wpisy w obszarze Kosz." },
      eligible: (row) => (!row.r.proces && row.r.zapis ? true : "Proces sesji działa — najpierw ją zakończ."),
      run: (row) => wykonajNaprawe(row.r.serwer, "usun-sesje-claude", { sesja: row.r.zapis.klucz }), doneText: (n) => "Usunięto do kosza: " + ilosc(n, "sesja", "sesje", "sesji"),
    }, chosen),
    areaBulkButton({
      id: "zakoncz", label: "Zakończ", verb: "Zakończ sesje", what: "sesji", ctx, tableKey: key, danger: true, parallel: 4, title: (n) => "Zakończyć " + ilosc(n, "sesję", "sesje", "sesji") + "?", name: (row) => row.name + " · " + row.r.serwer,
      effects: ["Proces każdej sesji dostanie prośbę o zakończenie, a po 10 sekundach — jeśli nadal działa — zostanie zakończony siłą.", "Rozmowy zostają zapisane na dysku i można je wznowić."],
      risk: { level: "srednie", reason: "Zakończenie przerwie oczekiwanie sesji; sesje w użyciu są pomijane." }, reversible: { value: "partly", note: "Proces się zakończy, a rozmowę wznawia się z karty sesji (Przejmij sesję)." },
      eligible: (row) => {
        const p = row.r.proces;
        if (!p || !tablica(p.akcje).includes(AKCJA_ZAKONCZ_SESJE)) return "Proces tej sesji nie działa albo nie da się go zakończyć.";
        return p.w_uzyciu === true ? "Sesja w użyciu — zakończ ją pojedynczo, z opisem skutku." : true;
      },
      run: (row) => wykonajNaprawe(row.r.serwer, AKCJA_ZAKONCZ_SESJE, { pid: row.r.proces.pid, start: row.r.proces.start }), doneText: (n) => "Zakończono sesje: " + n,
    }, chosen),
  ];
}

function sesFetchNote(ctx) {
  if (app.tryb !== "na-zywo") return h("p", { klasa: "przyciszone", klucz: "sesje-claude|offline" }, "Sesje zapisane na dysku są widoczne, gdy strona ma połączenie z usługą diagnostyki. Poniżej tylko działające procesy sesji.");
  if (!app.sesja) return h("p", { klasa: "przyciszone", klucz: "sesje-claude|login" }, "Zaloguj się, żeby zobaczyć sesje zapisane na dysku. Poniżej tylko działające procesy sesji.");
  const w = app.zarzadzanie[kluczListySesjiClaude(ctx.nazwa)];
  if (w && w.blad) {
    return komunikat("uwaga", "Nie udało się pobrać sesji zapisanych — " + ctx.nazwa + ": " + w.blad, h("button", {
      type: "button", klasa: "button tabela-przycisk button-obrys button-maly", klucz: "sesje-claude|ponow", opis: OPISY.sesjeClaude.przyciski.ponow, onclick: () => { w.pobrano = 0; odswiezWidok(); },
    }, "Spróbuj ponownie"));
  }
  if (!w || !w.dane) return h("p", { klasa: "loading", rola: "status", klucz: "sesje-claude|ladowanie" }, h("span", { klasa: "loading-kolko" }), "Pobieram sesje zapisane na dysku (" + ctx.nazwa + ")…");
  return null;
}

function sesAccounts(ctx, saved) {
  const key = areaKey(ctx, "sesje-konta");
  if (saved) {
    const processes = sesjeClaude(ctx.st).filter((x) => x.rodzaj !== "podagent");
    const accounts = tablica(pobierz(app.zarzadzanie[kluczListySesjiClaude(ctx.nazwa)], "dane", "konta")).filter((k) => k && typeof k === "object");
    return dataTable({
      key, label: "Zapisane sesje według kont", rows: accounts.map((k) => ({ id: areaToken(k.konto), name: tekstLub(k.konto, "—"), k })), rowLabel: (r) => r.name, emptyText: "Na tym serwerze nie ma zapisanych sesji.",
      columns: [
        { id: "kkonto", label: "Konto", priority: 1, main: true, value: (r) => r.name, render: (r) => h("span", { klasa: "table-nazwa-wiersza" }, r.name) },
        { id: "kdzialajace", label: "Działające", priority: 1, numeric: true, value: (r) => processes.filter((p) => p.konto === r.k.konto).length, render: (r) => liczba(processes.filter((p) => p.konto === r.k.konto).length, 0) },
        { id: "krazem", label: "Zapisane", priority: 1, numeric: true, value: (r) => r.k.sesje, render: (r) => liczba(r.k.sesje, 0) },
        { id: "krozmiar", label: "Na dysku", priority: 2, numeric: true, value: (r) => r.k.rozmiar_b, render: (r) => bajty(r.k.rozmiar_b) || "—" },
        { id: "kostatnia", label: "Ostatnia aktywność", priority: 2, value: (r) => r.k.ostatnia_aktywnosc, render: (r) => (wiekOd(r.k.ostatnia_aktywnosc) ? wiekOd(r.k.ostatnia_aktywnosc) + " temu" : "—") },
      ],
    });
  }
  const dirs = tablica(pobierz(ctx.st, "sesje", "katalogi")).filter((k) => k && typeof k === "object");
  return dirs.length ? dataTable({
    key, label: "Zapisane sesje według kont", rows: dirs.map((k) => ({ id: areaToken(k.konto), name: tekstLub(k.konto, "—"), k })), rowLabel: (r) => r.name, emptyText: "Brak zapisanych sesji.",
    columns: [
      { id: "kkonto", label: "Konto", priority: 1, main: true, value: (r) => r.name, render: (r) => h("span", { klasa: "table-nazwa-wiersza" }, r.name) },
      { id: "kaktywne", label: "Aktywne", priority: 1, numeric: true, value: (r) => r.k.aktywne, render: (r) => liczba(r.k.aktywne, 0) },
      { id: "krazem", label: "Zapisane", priority: 1, numeric: true, value: (r) => r.k.razem, render: (r) => liczba(r.k.razem, 0) },
      { id: "kostatnia", label: "Ostatnia aktywność", priority: 2, value: (r) => r.k.ostatnia_aktywnosc, render: (r) => (wiekOd(r.k.ostatnia_aktywnosc) ? wiekOd(r.k.ostatnia_aktywnosc) + " temu" : "—") },
    ],
  }) : null;
}

export function trescSesjiWidok(ctx) {
  const s0 = pobierz(ctx.st, "sesje");
  if (!s0 || typeof s0 !== "object" || s0.dostepne === false) return { statystyki: [], tresc: [komunikat("uwaga", "Nie udało się odczytać: " + tekstLub(s0 && s0.powod, "brak danych o sesjach").replace(/\.$/, "") + ".")] };
  const processes = sesjeClaude(ctx.st);
  const main = processes.filter((x) => x.rodzaj !== "podagent");
  const total = processes.reduce((a, x) => a + liczbaLub(x.pamiec_b, 0), 0);
  const saved = listaSesjiZapisanych(ctx.nazwa);
  const all = wierszeSesjiClaude();
  const mine = all.filter((r) => r.serwer === ctx.nazwa);
  const rows = mine.map(sesRow);
  const key = areaKey(ctx, "sesje");
  const resource = areaResource(ctx, rows, null);
  const recover = mine.filter((r) => STANY_DO_ODZYSKANIA.includes(r.stan)).length;
  const order = podsumowaniePorzadku(ctx.st);
  const columns = [
    { id: "sesja", label: "Sesja", priority: 1, sortable: true, main: true, value: (r) => r.name, render: sesName },
    { id: "stan", label: "Stan", priority: 1, sortable: true, value: (r) => r.rank, render: (r) => plakietkaWierszaSesji(r.r) },
    { id: "rodzaj", label: "Rodzaj", priority: 2, sortable: true, value: (r) => tekstRodzajuSesji(r.r), render: (r) => h("span", { opis: (RODZAJE_SESJI_CLAUDE[r.r.kategoria] || RODZAJE_SESJI_CLAUDE.inne).opis }, tekstRodzajuSesji(r.r)) },
    { id: "aktywnosc", label: "Ostatnia aktywność", priority: 4, sortable: true, value: (r) => r.r.ostatnia, render: (r) => (r.r.ostatnia ? (wiekOd(r.r.ostatnia) || "chwilę") + " temu" : h("span", { klasa: "brak" }, "brak śladów")) },
    { id: "konto", label: "Konto", priority: 3, sortable: true, value: (r) => r.r.konto || "", render: (r) => r.r.konto || "—" },
    { id: "rozmiar", label: "Na dysku", priority: 4, sortable: true, numeric: true, value: (r) => (r.r.zapis ? r.r.zapis.rozmiar_b : null), render: (r) => (r.r.zapis ? bajty(r.r.zapis.rozmiar_b) || "—" : "—") },
    { id: "pamiec", label: "Pamięć", priority: 4, sortable: true, numeric: true, value: (r) => (r.r.proces ? r.r.proces.pamiec_b : null), render: (r) => (r.r.proces ? bajty(r.r.proces.pamiec_b) || "—" : "—") },
  ];
  const stateOptions = Object.keys(SES_ORDER).filter((s) => rows.some((r) => r.r.stan === s)).map((s) => ({ value: s, label: STANY_SESJI_NA_LISCIE[s] ? STANY_SESJI_NA_LISCIE[s].tekst : s }));
  const dimensions = [
    { id: "stan", label: "Stan", value: (r) => r.r.stan, options: stateOptions },
    { id: "konto", label: "Konto", value: (r) => areaToken(r.r.konto || "brak"), options: areaOptions(rows, (r) => r.r.konto || "brak", (v) => (v === "brak" ? "Konto nieznane" : v)) },
    { id: "rodzaj", label: "Rodzaj", value: (r) => areaToken(r.r.kategoria || "inne"), options: areaOptions(rows, (r) => r.r.kategoria || "inne", (v) => (RODZAJE_SESJI_CLAUDE[v] || RODZAJE_SESJI_CLAUDE.inne).tekst) },
  ];
  const list = () => areaList({
    key, ctx, items: rows, label: "Sesje Claude Code na serwerze " + ctx.nazwa, defaultSort: "stan", columns, dimensions, emptyText: "Na tym serwerze nie ma sesji Claude.", step: 20,
    order: (a, b) => a.rank - b.rank || String(b.r.ostatnia || "").localeCompare(String(a.r.ostatnia || "")),
    text: (r) => [r.name, r.r.cel, r.r.katalogProjektu, r.r.zapis && r.r.zapis.katalog_sesji, r.r.zapis && r.r.zapis.identyfikator, r.r.konto, r.r.miejsce].filter(Boolean).join(" "),
    rowLabel: (r) => r.name, select: true, bulk: (chosen) => sesBulk(ctx, key, chosen), actions: sesActions(ctx), expand: areaExpand("szczegóły sesji", sesDetails, 240),
  });
  const note = sesFetchNote(ctx);
  return {
    statystyki: [],
    tresc: [
      notatkaNapraw(ctx),
      areaSummary("sesje", [
        { id: "dzialajace", label: "Działające sesje", value: main.length, hint: "procesy Claude na tym serwerze" },
        { id: "bezczynne", label: "Bezczynne", value: main.filter((x) => x.stan_sesji === "bezczynna").length, hint: OPISY.stanySesjiClaude.bezczynna },
        { id: "uzycie", label: "W użyciu", value: processes.filter((x) => x.w_uzyciu === true).length, hint: "Sesje, w których niedawno trwała praca. Zakończenie takiej sesji przerwie trwającą w niej pracę, więc okno pokazuje wysokie ryzyko." },
        { id: "odzyskanie", label: "Do odzyskania", value: recover, hint: "urwane, osierocone, limit, token", state: recover ? { level: "uwaga", text: "Do przejęcia" } : null },
        { id: "zapisane", label: "Zapisane na dysku", value: saved ? saved.length : "—", hint: saved ? bajty(saved.reduce((a, s) => a + liczbaLub(s.rozmiar_b, 0), 0)) : null },
        { id: "pamiec", label: "Pamięć razem", value: bajty(total) || "—", hint: OPISY.kolumny.sesje.pamiec },
        ...(order ? [{ id: "pozostalosci", label: "Pozostałości po sesjach", value: order.grupy, hint: "grupy procesów bez sesji", href: adresObszaru(ctx.nazwa, "procesy"), linkLabel: "Procesy", state: order.grupy ? { level: "uwaga", text: "Do zakończenia" } : null }] : []),
        { id: "podagenci", label: "Podagenci", value: processes.filter((x) => x.rodzaj === "podagent").length, hint: OPISY.stany.rodzajSesji.podagent },
      ], "Stan sesji", [ilosc(main.length, "działająca sesja", "działające sesje", "działających sesji"), recover ? recover + " do odzyskania" : null, bajty(total) ? bajty(total) + " pamięci" : null].filter(Boolean).join(" · ")),
      note,
      areaSection({
        key: "sesje", title: "Sesje Claude", actions: linkStrzalka("Sesje obu serwerów", "#/sesje", "sesje|wszystkie"),
        subtitle: "Działające procesy Claude i sesje zapisane na dysku tego serwera. Tytuł sesji prowadzi do jej opisu, przebiegu rozmowy i poleceń przejęcia.",
      }, resource, { what: "listę sesji", emptyWhat: "sesji", height: 240 }, list),
      section({ key: "katalogi-sesji", title: "Zapisane sesje według kont", subtitle: "Sesje zapisane na dysku tego serwera, policzone według kont (katalogi sesji i transkrypty w katalogach konfiguracji Claude).", collapsible: true, collapsed: true }, sesAccounts(ctx, saved)),
    ],
  };
}
