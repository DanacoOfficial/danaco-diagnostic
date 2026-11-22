// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { dataGodzina, ms, tablica, wiekOd } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { serviceConnected } from "../../common/service-connection.js";
import { formularzZarzadzania, pobierzOdczytZarzadzania, wpisZarzadzania } from "../../common/management.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { pakietNaZadanieGotowy, zaladujPakietNaZadanie } from "../../common/on-demand-package.js";
import { plakietka } from "../badge/badge.js";
import { komunikat, niedostepna, pustyKomunikat } from "../message/message.js";
import { alarmyPosortowane, kartaAlarmu } from "../alarm/alarm.js";
import { bladKopii } from "../explorer/explorer.js";
import { blokPunktowKopii } from "../backup-point-restore/backup-point-restore.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { detailLayout, detailPanel, openDetailPanel } from "../detail-panel/detail-panel.js";
import { section } from "../section/section.js";
import { pobierzStroneOdczytu, stronaOdczytu } from "./backups.js";
import { areaEntryView, areaSafeId } from "../alerts/area-kit.js";

/* ---------- Kopie zapasowe (pakiet „obszary”): ostatnie sesje kopii w `data-table` z filtrami wyniku i panelem sesji `?panel=` z dziennikiem (tylko odczyt) ----------
   Program niczego nie uruchamia w agencie Veeam; zadania kopii i przywracanie są w blokach strony Przywracanie. Starsze sesje dociąga przycisk „Pokaż starsze kopie” (kolejne strony odczytu). */
const BACKUPS_STATES = { success: ["ok", "Udana"], warning: ["uwaga", "Udana z ostrzeżeniem"], failed: ["krytyczne", "Nieudana"], running: ["info", "Trwa"] };
const BACKUPS_IN_STATE = 10;
const BACKUPS_OLDER = 25;
const BACKUPS_LOG_LEVELS = { error: "błąd", warning: "ostrzeżenie", info: "informacja" };

function backupsSessions(serwer, sessionsFromState) {
  const older = stronaOdczytu(serwer + "|kopie-sesje");
  const known = new Set(sessionsFromState.map((s) => s.id));
  return { older, sessions: sessionsFromState.concat(older.wpisy.filter((s) => !known.has(s.id))) };
}

function backupsShowOlder(serwer, older, shown) {
  pobierzStroneOdczytu(serwer, "kopie-sesje", older, { przesuniecie: shown, ilosc: BACKUPS_OLDER }, { pole: "sesje", klucz: (x) => x.id });
}

function backupsOlderButton(serwer, fromState, sessions, older) {
  if (!serviceConnected()) return null;
  const all = older.razem !== null && sessions.length >= older.razem;
  const maybeMore = older.razem === null ? fromState.length >= BACKUPS_IN_STATE : !all;
  return h("div", { klasa: "kopie-sesje-wiecej", klucz: "kopie-sesje-wiecej" },
    older.razem !== null ? h("p", { klasa: "przyciszone" }, "Pokazano " + sessions.length + " z " + older.razem + " kopii.") : null,
    older.blad ? komunikat("uwaga", older.blad) : null,
    older.trwa ? h("p", { klasa: "loading", rola: "status" }, h("span", { klasa: "loading-kolko" }), "Wczytuję starsze kopie…") : null,
    maybeMore && !older.trwa
      ? h("button", { type: "button", klasa: "button button-obrys button-maly", klucz: "kopie-sesje-pokaz-starsze", "data-akcja": "backups-older", onclick: () => backupsShowOlder(serwer, older, sessions.length) },
        older.blad ? "Spróbuj ponownie" : "Pokaż starsze kopie")
      : null);
}

/* ---------- Dziennik wybranej sesji (odczyt „kopie-sesja-dziennik”) ---------- */
function backupsLogState(serwer) {
  return formularzZarzadzania("dziennik-kopii|" + serwer, { id: null, tylkoProblemy: true });
}

function backupsLogKey(serwer, f) {
  return serwer + "|kopie-dziennik|" + f.id + "|" + (f.tylkoProblemy ? "problemy" : "wszystko");
}

function backupsFetchLog(serwer, force) {
  const f = backupsLogState(serwer);
  const key = backupsLogKey(serwer, f);
  const w = wpisZarzadzania(key);
  if (w.trwa || ((w.dane || w.blad) && !force)) return;
  pobierzOdczytZarzadzania(serwer, "kopie-sesja-dziennik", { id: f.id, tylko_problemy: f.tylkoProblemy }, key);
}

function backupsLogLine(w) {
  const level = w.poziom ? (BACKUPS_LOG_LEVELS[w.poziom] || w.poziom) : null;
  return [w.czas, level ? "[" + level + "]" : null, w.tekst].filter(Boolean).join(" ");
}

function backupsLogView(serwer, session) {
  const f = backupsLogState(serwer);
  if (f.id !== session.id) {
    f.id = session.id;
    f.tylkoProblemy = session.stan === "failed" || session.stan === "warning";
  }
  backupsFetchLog(serwer, false);
  const w = wpisZarzadzania(backupsLogKey(serwer, f));
  return h("div", { klasa: "backups-log", klucz: "kopie-dziennik|" + session.id },
    h("label", { klasa: "trash-etykieta-daty" }, h("input", { type: "checkbox", klucz: "kopie-dziennik-tylko-problemy", checked: f.tylkoProblemy ? true : null,
      onchange: (e) => { f.tylkoProblemy = e.target.checked; backupsFetchLog(serwer, false); odswiezWidok(); } }), "Tylko błędy i ostrzeżenia"),
    areaEntryView("kopie-dziennik", w, {
      what: "dziennik kopii", emptyWhat: "wierszy dziennika", height: 160, reload: () => backupsFetchLog(serwer, true),
      isEmpty: (d) => !tablica(d.wiersze).length,
      render: (d) => {
        const lines = tablica(d.wiersze).filter((x) => x && typeof x === "object");
        return [
          d.razem > lines.length ? h("p", { klasa: "przyciszone", klucz: "kopie-dziennik-skrot" }, "Pokazano ostatnie " + lines.length + " z " + d.razem + " wierszy.") : null,
          h("pre", { klasa: "task-log mono", klucz: "kopie-dziennik-tresc", tabindex: "0", rola: "log", "aria-label": "Dziennik kopii" }, lines.map(backupsLogLine).join("\n")),
        ];
      },
    }));
}

/* ---------- Tabela sesji ---------- */
function backupsRows(sessions) {
  const used = new Set();
  return sessions.map((s) => ({ id: areaSafeId(s.id || s.rozpoczeto || "sesja", used), s, state: BACKUPS_STATES[s.stan] ? s.stan : "unknown", started: ms(s.rozpoczeto), ended: ms(s.zakonczono) }));
}

function backupsStateBadge(row) {
  const [level, text] = BACKUPS_STATES[row.state] || ["neutralna", row.s.stan || "—"];
  return plakietka(level, text);
}

function backupsPanel(serwer, rows, logAvailable) {
  return detailPanel({
    key: "kopie", items: rows, getId: (row) => row.id,
    render: (row) => {
      const [level, text] = BACKUPS_STATES[row.state] || ["neutralna", row.s.stan || "—"];
      return {
        title: "Kopia z " + (dataGodzina(row.s.rozpoczeto) || "nieznanej daty"), kicker: "Sesja kopii",
        facts: [
          { id: "wynik", label: "Wynik", value: null, state: { level, text } },
          { id: "start", label: "Rozpoczęta", value: dataGodzina(row.s.rozpoczeto) || null },
          { id: "koniec", label: "Zakończona", value: dataGodzina(row.s.zakonczono) || null },
          { id: "blad", label: "Błąd", value: row.s.blad ? bladKopii(row.s.blad) : null },
          { id: "dziennik", label: "Dziennik", value: logAvailable && row.s.id ? backupsLogView(serwer, row.s) : "Dziennik jest dostępny, gdy strona ma połączenie z usługą diagnostyki." },
        ],
      };
    },
  });
}

function backupsSessionsSection(ctx, k) {
  const fromState = tablica(k.sesje);
  const { older, sessions } = backupsSessions(ctx.nazwa, fromState);
  const rows = backupsRows(sessions);
  const logAvailable = serviceConnected();
  const empty = "Nie było jeszcze żadnej kopii.";
  const table = (visible) => dataTable({
    key: "kopie", label: "Ostatnie kopie", rows: visible, defaultSort: "-start", rowLabel: (row) => "kopia z " + (dataGodzina(row.s.rozpoczeto) || "nieznanej daty"), emptyText: empty,
    columns: [
      { id: "start", label: "Rozpoczęta", priority: 1, main: true, sortable: true, numeric: true, value: (row) => row.started, render: (row) => dataGodzina(row.s.rozpoczeto) || "—" },
      { id: "koniec", label: "Zakończona", priority: 2, sortable: true, numeric: true, value: (row) => row.ended, render: (row) => dataGodzina(row.s.zakonczono) || "—" },
      { id: "wynik", label: "Wynik", priority: 1, sortable: true, value: (row) => row.state, render: backupsStateBadge },
      { id: "blad", label: "Błąd", priority: 3, render: (row) => bladKopii(row.s.blad) },
    ],
    actions: (row) => ({ main: { label: "Szczegóły", rowClick: true, icon: "szewron", attrs: { "data-panel-opener": row.id }, onclick: () => openDetailPanel(row.id) } }),
  });
  const list = filterList({
    key: "kopie", items: rows, step: 200, label: "Filtry kopii", text: (row) => (dataGodzina(row.s.rozpoczeto) || "") + " " + (row.s.stan || ""), emptyText: empty,
    dimensions: [{ id: "wynik", label: "Wynik", value: (row) => row.state, options: Object.keys(BACKUPS_STATES).filter((s) => rows.some((row) => row.state === s)).map((s) => ({ value: s, label: BACKUPS_STATES[s][1] })) }],
    render: table,
  });
  return section({ key: "sesje-kopii", title: "Ostatnie kopie", subtitle: "Obraz maszyny uruchamia harmonogram agenta Veeam. Zadania kopii systemu uruchomisz w bloku „Zadania kopii”.",
    actions: k.zmierzono ? h("span", { klasa: "area-kit-note", klucz: "zadanie-kopii" }, "Sprawdzono " + dataGodzina(k.zmierzono)) : null },
  rows.length ? detailLayout(list, backupsPanel(ctx.nazwa, rows, logAvailable)) : pustyKomunikat(empty, "info"),
  backupsOlderButton(ctx.nazwa, fromState, sessions, older));
}

/* Bloki Przywracania z pakietu na żądanie (po połączeniu z usługą). */
function backupsRestoreBlocks(ctx) {
  if (!serviceConnected()) return [];
  const pakiet = pakietNaZadanieGotowy("backup-restore");
  if (!pakiet) zaladujPakietNaZadanie("backup-restore");
  return pakiet ? pakiet.blokiKopii(ctx) : [];
}

export function backupsAreaContent(ctx) {
  const k = ctx.st.kopie;
  if (!k || typeof k !== "object") return { statystyki: [], tresc: [pustyKomunikat("Brak danych o kopiach zapasowych.", "info")] };
  if (k.brak_agenta) return { statystyki: [], tresc: [komunikat("info", "Na tym serwerze nie ma agenta kopii Veeam."), ...backupsRestoreBlocks(ctx)] };
  const brak = niedostepna(k);
  if (brak) return { statystyki: [], tresc: [brak] };
  const { sessions } = backupsSessions(ctx.nazwa, tablica(k.sesje));
  const latest = sessions[0] || null;
  const zadania = tablica(k.zadania);
  const alarmy = alarmyPosortowane(ctx.st).filter((a) => a.obszar === "kopie");
  return {
    statystyki: [
      { etykieta: "Ostatnia udana kopia", wartosc: k.ostatnia_udana ? wiekOd(k.ostatnia_udana) + " temu" : "Brak", slowna: true, kontekst: k.ostatnia_udana ? dataGodzina(k.ostatnia_udana) : null },
      { etykieta: "Ostatnia próba", wartosc: latest ? (BACKUPS_STATES[latest.stan] || [null, latest.stan])[1] : "Brak", slowna: true, kontekst: latest ? dataGodzina(latest.rozpoczeto) : null },
      { etykieta: "Harmonogram", wartosc: zadania.length ? (zadania[0].harmonogram || "—") : "Brak zadania", slowna: true, kontekst: zadania.length && zadania[0].automatycznie === false ? "wyłączony" : null },
    ],
    tresc: [
      alarmy.length ? h("ul", { klasa: "alerts", klucz: "alarmy-kopii" }, alarmy.map((a, i) => kartaAlarmu(a, ctx.nazwa, ctx.st, { pozycja: i }))) : null,
      ...backupsRestoreBlocks(ctx),
      backupsSessionsSection(ctx, k),
      blokPunktowKopii(ctx),
    ],
  };
}
