// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { dataGodzina, ilosc, tablica, wiekOd } from "../../common/formatting.js";
import { adresKonfiguracji } from "../../common/routes.js";
import { opisRyzyka, opisZmianyHistorii } from "../../common/configuration-model.js";
import { odczytKonfiguracji, ponowOdczyt, zmienKonfiguracje } from "../../common/configuration-data.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { powiadom } from "../notification/notification.js";
import { section } from "../section/section.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { confirmAction } from "../confirm/confirm.js";
import { widokRoznic } from "../differences/differences.js";
import { CONFIG_REPO_LABELS, entryResource, readConfigRepo } from "../configuration-repository/config-repo-resource.js";
import { wynikTestow, wynikWdrozenia } from "../configuration-deployment/configuration-deployment.js";

/* ---------- Historia zmian repozytorium konfiguracji: tabela zatwierdzeń z wierszem rozwijanym ----------
   Dla jednego pliku (ze śledzeniem zmiany nazwy) albo dla całego repozytorium. Wiersz rozwija się w adresie (`?row=`) i pokazuje różnice zatwierdzenia (plik) albo jego pliki (repozytorium);
   szukanie i filtr rodzaju zmiany są w adresie (`?q=`, `?f=`). Cofnięcie zmiany to nowe zatwierdzenie za zgodą w oknie potwierdzenia (ryzyka z usługi dostają drugie okno). */
const HISTORY_STEP = 30;
const historyLimits = new Map();
const revertResults = new Map();

function historyLimit(key) {
  return historyLimits.get(key) || HISTORY_STEP;
}

function revertFacts(server, entry, scopePath, withDeploy) {
  return [["Zatwierdzenie", entry.rewizja.slice(0, 7) + " — " + entry.temat, "mono"], ["Autor", entry.autor], ["Czas", dataGodzina(entry.czas)], ["Zakres", scopePath || "całe repozytorium"],
    ["Po cofnięciu", withDeploy ? "Testy katalogu, potem wdrożenie" : "Tylko nowe zatwierdzenie, bez wdrożenia"], ["Serwer", server]];
}

async function revertChange(server, entry, scopePath, withDeploy, resultKey) {
  const short = entry.rewizja.slice(0, 7);
  let outcome = null;
  const call = async (extra) => {
    const r = await zmienKonfiguracje(server, "cofnij", Object.assign({ rewizja: entry.rewizja, testy: withDeploy, wdroz: withDeploy }, extra), withDeploy);
    if (!r.ok) throw new Error(r.blad);
    if (r.dane.status === "testy-nieudane") {
      revertResults.set(resultKey, { rewizja: entry.rewizja, dane: r.dane });
      throw new Error("Testy katalogu nie przeszły, więc nic nie zostało zmienione.");
    }
    outcome = r.dane;
  };
  let confirmed = await confirmAction({
    verb: withDeploy ? CONFIG_REPO_LABELS.revertAndDeploy : CONFIG_REPO_LABELS.revert, title: "Cofnąć zmianę " + short + "?", target: entry.temat, danger: withDeploy, facts: revertFacts(server, entry, scopePath, withDeploy),
    risk: withDeploy ? { level: "wysokie", reason: "Po cofnięciu narzędzie wdrożenia zmieni działający system na serwerze " + server + "." } : { level: "srednie", reason: "Plik wróci do treści sprzed tej zmiany." },
    reversible: { value: "yes", note: "Cofnięcie jest nowym zatwierdzeniem, które odwraca skutki tej zmiany. Historia zostaje, więc cofniesz je tak samo." },
    onConfirm: () => call({}),
  });
  if (confirmed && outcome && outcome.status === "wymaga-potwierdzenia") {
    const risks = tablica(outcome.ryzyka);
    outcome = null;
    confirmed = await confirmAction({
      verb: "Cofnij mimo ryzyka", title: "Cofnąć mimo ryzyka?", target: entry.temat, danger: true,
      facts: risks.map((r) => [opisRyzyka(r.rodzaj).tekst, r.opis || "Usługa wymaga potwierdzenia tego ryzyka."]),
      risk: { level: "wysokie", reason: "Usługa zgłosiła ryzyko tego cofnięcia i prosi o potwierdzenie." },
      reversible: { value: "yes", note: "Cofnięcie jest nowym zatwierdzeniem; historia zostaje." },
      onConfirm: () => call({ potwierdzam: entry.rewizja }),
    });
  }
  if (!confirmed || !outcome) return false;
  revertResults.set(resultKey, { rewizja: entry.rewizja, dane: outcome });
  powiadom("Cofnięto zmianę " + short + " (nowe zatwierdzenie " + String(outcome.rewizja).slice(0, 7) + ").", "ok");
  odswiezWidok();
  return true;
}

function revertResultView(resultKey) {
  const stored = revertResults.get(resultKey);
  if (!stored) return null;
  const d = stored.dane;
  const key = "hist|wynik|" + resultKey;
  if (d.status === "testy-nieudane") {
    return section({ key, title: "Wynik cofnięcia", level: "h3" }, komunikat("krytyczne", "Testy katalogu nie przeszły, więc zmiana " + stored.rewizja.slice(0, 7) + " nie została cofnięta.", null), wynikTestow(d.testy, key + "|testy"));
  }
  return section({ key, title: "Wynik cofnięcia", level: "h3" },
    komunikat("info", "Zmiana " + stored.rewizja.slice(0, 7) + " została cofnięta nowym zatwierdzeniem " + String(d.rewizja).slice(0, 7) + ".", null),
    d.testy ? wynikTestow(d.testy, key + "|testy") : null,
    tablica(d.deployment).map((w, i) => wynikWdrozenia(Object.assign({ tryb: w.tryb || "wdroz" }, w), key + "|deployment|" + i)));
}

/* Wiersz rozwijany historii pliku: różnice tego zatwierdzenia w pliku (zatwierdzenie → rodzic). */
async function loadFileCommit(server, path, rev) {
  const change = await readConfigRepo(server, "zmiana", { rewizja: rev });
  const parent = tablica(change.rodzice)[0];
  if (!parent) return { change, diff: null };
  const entry = tablica(change.pliki).find((x) => x.sciezka === path);
  const body = { sciezka: path, od: parent, do: rev, kontekst: 3 };
  if (entry && entry.poprzednia_sciezka) body.od_sciezka = entry.poprzednia_sciezka;
  return { change, diff: await readConfigRepo(server, "roznica", body) };
}

function fileCommitDetail(path, rev, data) {
  const intro = h("p", { klasa: "k-maly", klucz: "hist|opis|" + rev }, "Zmiana wprowadzona zatwierdzeniem " + rev.slice(0, 7) + (data.change.temat ? ": " + data.change.temat : "") + ".");
  if (!data.diff) return [intro, komunikat("info", "To pierwsze zatwierdzenie w repozytorium, więc nie ma poprzedniej wersji do porównania.", null)];
  if (data.diff.rodzaj === "binarny") return [intro, komunikat("info", "To plik binarny, więc nie ma różnic tekstowych.", null)];
  if (data.diff.rodzaj === "bez-zmian") return [intro, pustyKomunikat("To zatwierdzenie nie zmieniło tego pliku.", "ok")];
  return [intro, widokRoznic({ klucz: "konfiguracja-roznice-hist-" + rev, etykieta: "Różnice w pliku " + path, wiersze: tablica(data.diff.wiersze) })];
}

function repoCommitDetail(server, rev, change) {
  const files = tablica(change.pliki);
  if (!files.length) return pustyKomunikat("To zatwierdzenie nie zmieniło żadnego pliku.", "info");
  return h("ul", { klasa: "configuration-history-pliki", "data-config-history": "files", klucz: "hist|lista-plikow|" + rev, "aria-label": "Pliki zatwierdzenia " + rev.slice(0, 7) },
    files.map((p) => h("li", { klucz: "hist|plik|" + rev + "|" + p.sciezka }, h("a", { href: adresKonfiguracji(server, p.sciezka, { karta: "roznice", rewizja: rev }) }, p.sciezka), h("span", { klasa: "k-maly" }, " +" + (p.dodane ?? 0) + " −" + (p.usuniete ?? 0)))));
}

function historyColumns(isFile) {
  const columns = [
    { id: "rev", label: "Zatwierdzenie", priority: 1, main: true, value: (row) => row.wpis.rewizja.slice(0, 7), render: (row) => h("span", { klasa: "mono configuration-history-skrot" }, row.wpis.rewizja.slice(0, 7)) },
    { id: "subject", label: "Opis", priority: 1, value: (row) => row.wpis.temat,
      render: (row) => h("span", { klasa: "configuration-history-temat" }, row.wpis.temat, row.wpis.przed_polaczeniem ? plakietka("neutralna", "Sprzed połączenia", "Wpis ze starszej historii katalogu, który dołączono do repozytorium scaleniem.") : null,
        isFile && row.wpis.poprzednia_sciezka && row.wpis.poprzednia_sciezka !== row.wpis.sciezka ? h("span", { klasa: "configuration-history-druga" }, "Wcześniej: " + row.wpis.poprzednia_sciezka) : null) },
  ];
  if (isFile) columns.push({ id: "change", label: "Zmiana", priority: 2, value: (row) => (row.wpis.zmiana ? opisZmianyHistorii(row.wpis.zmiana).tekst : ""), render: (row) => (row.wpis.zmiana ? plakietka(opisZmianyHistorii(row.wpis.zmiana).poziom, opisZmianyHistorii(row.wpis.zmiana).tekst, null) : "—") });
  columns.push({ id: "author", label: "Autor", priority: 3, sortable: true, value: (row) => row.wpis.autor || "" });
  columns.push({ id: "when", label: "Kiedy", priority: 2, sortable: true, value: (row) => row.wpis.czas || "", render: (row) => h("span", { opis: dataGodzina(row.wpis.czas) }, (wiekOd(row.wpis.czas) || "chwilę") + " temu") });
  return columns;
}

function historyView(server, path, scope) {
  const isFile = !!path;
  const limit = historyLimit(scope);
  const body = Object.assign({ limit, pomin: 0 }, path ? { sciezka: path } : {});
  const entry = odczytKonfiguracji(server, "historia", body, { maxWiekMs: 60000 });
  const resource = entryResource(entry, () => ponowOdczyt(server, "historia", body), (data) => !tablica(data.wpisy).length);
  const resultKey = server + "|" + (path || "repozytorium");
  return section({
    key: "config-repo-history-" + (isFile ? "file" : "repo"), title: isFile ? "Historia pliku" : "Ostatnie zatwierdzenia", subtitle: isFile ? "Kto, kiedy i dlaczego zmieniał ten plik." : "Zatwierdzenia całego repozytorium; wiersz pokazuje pliki zmiany.",
    resource, resourceOptions: { what: "historię zmian", emptyWhat: isFile ? "historii tego pliku" : "zatwierdzeń", height: 240 },
    render: (data) => {
      const items = tablica(data.wpisy).map((wpis) => ({ id: wpis.rewizja, wpis }));
      const kinds = isFile ? [...new Set(items.map((item) => item.wpis.zmiana).filter(Boolean))] : [];
      const table = (visible) => dataTable({
        key: "config-repo-history-" + (isFile ? "file" : "repo"), label: isFile ? "Historia pliku " + path : "Historia repozytorium", rows: visible, defaultSort: null, rowLabel: (row) => row.wpis.rewizja.slice(0, 7) + " " + row.wpis.temat,
        emptyText: "Brak zatwierdzeń.", columns: historyColumns(isFile),
        actions: (row) => {
          const wpis = row.wpis;
          const scopePath = isFile ? (wpis.sciezka || path) : null;
          const more = [];
          if (isFile) more.push({ id: "hist-content", label: CONFIG_REPO_LABELS.fileVersion, href: adresKonfiguracji(server, scopePath, { karta: "tresc", rewizja: wpis.rewizja }) });
          more.push({ id: "hist-revert", label: CONFIG_REPO_LABELS.revert + "…", onclick: () => revertChange(server, wpis, scopePath, false, resultKey) });
          more.push({ id: "hist-revert-deploy", label: CONFIG_REPO_LABELS.revertAndDeploy + "…", danger: true, onclick: () => revertChange(server, wpis, scopePath, true, resultKey) });
          return isFile ? { main: { label: CONFIG_REPO_LABELS.showDiff, rowClick: true, icon: "strzalka", href: adresKonfiguracji(server, scopePath, { karta: "roznice", rewizja: wpis.rewizja }), attrs: { "data-akcja": "hist-diff" } }, more } : { more };
        },
        expand: {
          what: isFile ? "różnice zatwierdzenia" : "pliki zatwierdzenia", height: 160,
          load: (row) => (isFile ? loadFileCommit(server, path, row.id) : readConfigRepo(server, "zmiana", { rewizja: row.id })),
          render: (row, data) => (isFile ? fileCommitDetail(path, row.id, data) : repoCommitDetail(server, row.id, data)),
        },
      });
      return [
        filterList({
          key: "config-repo-history-" + (isFile ? "file" : "repo"), items, step: 15, label: "Filtry historii", text: (item) => item.wpis.rewizja.slice(0, 7) + " " + item.wpis.temat + " " + (item.wpis.autor || ""),
          dimensions: kinds.length > 1 ? [{ id: "zmiana", label: "Zmiana", value: (item) => item.wpis.zmiana || "", options: kinds.map((kind) => ({ value: kind, label: opisZmianyHistorii(kind).tekst })) }] : [],
          render: table, emptyText: "Brak zatwierdzeń.",
        }),
        data.wiecej ? h("div", { klasa: "configuration-history-wiecej", klucz: "hist|wiecej|" + scope },
          h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "hist-older", opis: "Wczytuje starsze zatwierdzenia.", onclick: () => { historyLimits.set(scope, limit + HISTORY_STEP); odswiezWidok(); } },
            CONFIG_REPO_LABELS.olderEntries + " (" + ilosc(items.length, "pokazane", "pokazane", "pokazanych") + ")")) : null,
        revertResultView(resultKey),
      ];
    },
  });
}

export function historiaPliku(serwer, sciezka) {
  return historyView(serwer, sciezka, serwer + "|" + sciezka);
}

export function historiaRepozytorium(serwer) {
  return historyView(serwer, null, serwer + "|repozytorium");
}
