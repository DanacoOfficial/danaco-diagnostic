// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { dataGodzina, tablica, tekstLub } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresUslugi } from "../../common/routes.js";
import { poleTekstowe, poleWyboru } from "../../common/management.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { plakietka } from "../badge/badge.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { powiadom } from "../notification/notification.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { detailLayout, detailPanel, openDetailPanel } from "../detail-panel/detail-panel.js";
import { section } from "../section/section.js";
import { jednostkaDziennikaZAdresu, uslugi, zapamietajJednostkeDziennika, zrodloWpisuDziennika } from "../services/services.js";
import { POZIOMY_DZIENNIKA, daneDziennika, pobierzDziennikSystemowy, powodBledowFormularzaDziennika } from "./logs.js";
import { logsPortionHasMore, logsPortionLoad, logsPortionText } from "./logs-model.js";
import { zapytaniePlikow } from "../explorer/explorer.js";
import { areaEntryView, areaSafeId, areaSlug } from "../alerts/area-kit.js";

/* ---------- Dzienniki systemowe (pakiet „obszary”): zakres dziennika w formularzu, wpisy w `data-table` z filtrami, panelem pełnej treści `?panel=` i stronicowaniem ----------
   Zakres (jednostka, przedział, poziom, szukany tekst) wybiera formularz i dociąga usługa; filtry listy (poziom, źródło, szukanie) zawężają wpisy już pobranej strony. Dziennik tylko pokazuje wpisy. */
const LOGS_RANGES = [["15m", "Ostatnie 15 minut"], ["1h", "Ostatnia godzina"], ["6h", "Ostatnie 6 godzin"], ["24h", "Ostatnia doba"], ["7d", "Ostatnie 7 dni"], ["dowolny", "Dowolny przedział"]];
const LOGS_LEVELS = { blad: ["krytyczne", "Błąd"], uwaga: ["uwaga", "Uwaga"], info: ["neutralna", "Informacja"] };
const LOGS_MAX_SOURCES = 10;

Object.assign(OPISY.zarzadzanie.pola, {
  jednostkaDziennika: "Nazwa jednostki systemd, np. ssh.service. Puste pole pokazuje dziennik całego systemu.",
  przedzialDziennika: "Jak daleko wstecz sięgać. „Dowolny przedział” pozwala podać początek i koniec.",
  odDziennika: "Początek przedziału (czas przeglądarki).",
  doDziennika: "Koniec przedziału (czas przeglądarki). Puste pole oznacza „teraz”.",
  poziomDziennika: "Pokazuje wpisy o wybranej ważności i wszystkie ważniejsze.",
  szukajDziennika: "Szuka tekstu w treści wpisów, bez rozróżniania wielkości liter.",
});

Object.assign(OPISY.zarzadzanie.przyciski, {
  pokazDziennik: "Pobiera wpisy dziennika według wybranych ustawień, zaczynając od najnowszych. Niczego nie zmienia na serwerze.",
  starszeWpisy: "Dokłada z serwera kolejną porcję starszych wpisów z tego samego przedziału. Niczego nie zmienia na serwerze.",
  odswiezDziennik: "Pobiera wpisy jeszcze raz, od najnowszych, z bieżącym czasem.",
});

function logsRangeForm(ctx, f, w) {
  const uslugiSerwera = uslugi(ctx.st).map((u) => u.jednostka).sort();
  return h("form", {
    klasa: "management-form dzienniki-formularz", novalidate: true, autocomplete: "off", klucz: "dziennik|formularz",
    onsubmit: (e) => {
      e.preventDefault();
      const powod = powodBledowFormularzaDziennika(f);
      if (powod) powiadom(powod, "info"); else { zapamietajJednostkeDziennika(ctx.nazwa, f); pobierzDziennikSystemowy(ctx.nazwa); }
    },
  },
  poleTekstowe({ klucz: "jednostka-dziennika", etykieta: "Jednostka (puste: cały system)", wartosc: f.jednostka, lista: "zarz-lista-uslug", maks: 120, opis: OPISY.zarzadzanie.pola.jednostkaDziennika, zmiana: (v) => { f.jednostka = v; } }),
  h("datalist", { id: "zarz-lista-uslug", klucz: "dziennik|lista-uslug" }, uslugiSerwera.map((u) => h("option", { value: u, klucz: "dziennik|usluga|" + u }))),
  poleWyboru({ klucz: "przedzial-dziennika", etykieta: "Przedział czasu", wartosc: f.przedzial, opis: OPISY.zarzadzanie.pola.przedzialDziennika, opcje: LOGS_RANGES, zmiana: (v) => { f.przedzial = v; odswiezWidok(); } }),
  f.przedzial === "dowolny" ? poleTekstowe({ klucz: "od-dziennika", etykieta: "Od", typ: "datetime-local", wartosc: f.od, opis: OPISY.zarzadzanie.pola.odDziennika, zmiana: (v) => { f.od = v; } }) : null,
  f.przedzial === "dowolny" ? poleTekstowe({ klucz: "do-dziennika", etykieta: "Do (puste: teraz)", typ: "datetime-local", wartosc: f.do, opis: OPISY.zarzadzanie.pola.doDziennika, zmiana: (v) => { f.do = v; } }) : null,
  poleWyboru({ klucz: "poziom-dziennika", etykieta: "Poziom", wartosc: f.poziom, opis: OPISY.zarzadzanie.pola.poziomDziennika, opcje: POZIOMY_DZIENNIKA.map(([v, t]) => [String(v), t]), zmiana: (v) => { f.poziom = v; } }),
  poleTekstowe({ klucz: "szukaj-dziennika", etykieta: "Szukany tekst", wartosc: f.szukaj, maks: 100, opis: OPISY.zarzadzanie.pola.szukajDziennika, zmiana: (v) => { f.szukaj = v; } }),
  h("button", { type: "submit", klasa: "button button-obrys", klucz: "dziennik|pokaz", "aria-disabled": w.trwa ? "true" : null, opis: OPISY.zarzadzanie.przyciski.pokazDziennik }, w.trwa ? "Pobieram…" : "Pokaż dziennik"));
}

/* Starsze wpisy doczytuje usługa porcjami (`logsPortionLoad`): ten sam zakres co pierwsza porcja (`w.zapytanie`), `before` z poprzedniej odpowiedzi. */
const logsMore = { busy: false };

async function logsLoadOlder(ctx, w) {
  if (logsMore.busy || w.trwa || !w.dane) return;
  logsMore.busy = true;
  odswiezWidok();
  const result = await logsPortionLoad(zapytaniePlikow, ctx.nazwa, w.zapytanie || {}, w.dane, {});
  logsMore.busy = false;
  if (result.ok) w.dane = result.data; else powiadom(result.error, "blad");
  odswiezWidok();
}

function logsPaging(ctx, d, w) {
  const older = logsPortionHasMore(d);
  return h("div", { klasa: "dzienniki-stronicowanie", klucz: "dziennik|porcje" },
    h("span", { klasa: "lista-stopniowa-stan", klucz: "dziennik|opis-porcji", rola: "status", "aria-live": "polite" }, logsPortionText(d)),
    older ? h("button", { type: "button", klasa: "button button-obrys button-maly", klucz: "dziennik|starsze", "data-akcja": "logs-older", "aria-disabled": logsMore.busy || w.trwa ? "true" : null, opis: OPISY.zarzadzanie.przyciski.starszeWpisy,
      onclick: () => logsLoadOlder(ctx, w) }, logsMore.busy ? "Pobieram…" : "Pokaż starsze z serwera") : null,
    h("button", { type: "button", klasa: "button button-obrys button-maly", klucz: "dziennik|odswiez", "data-akcja": "logs-refresh", "aria-disabled": w.trwa ? "true" : null, opis: OPISY.zarzadzanie.przyciski.odswiezDziennik, onclick: () => { if (!w.trwa) pobierzDziennikSystemowy(ctx.nazwa); } }, "Odśwież"));
}

function logsRows(wpisy) {
  const used = new Set();
  return wpisy.map((x, i) => ({
    id: areaSafeId(String(x.czas) + "_" + i, used), x, level: LOGS_LEVELS[x.poziom] ? x.poziom : "info", source: tekstLub(x.zrodlo, "system"), time: Date.parse(x.czas),
  }));
}

function logsPanel(ctx, rows) {
  return detailPanel({
    key: "dzienniki", items: rows, getId: (row) => row.id,
    render: (row) => {
      const [level, text] = LOGS_LEVELS[row.level];
      const known = uslugi(ctx.st).some((u) => u.jednostka === row.source);
      return {
        title: dataGodzina(row.x.czas) || "Wpis dziennika", kicker: "Wpis dziennika",
        facts: [
          { id: "poziom", label: "Poziom", value: "Priorytet dziennika: " + row.x.priorytet + " (0 awaria, 7 odpluskwianie).", state: { level, text } },
          { id: "zrodlo", label: "Źródło", value: row.source, mono: true, copy: true, href: known ? adresUslugi(ctx.nazwa, row.source) : null, linkLabel: "Zarządzaj usługą" },
          { id: "pid", label: "Numer procesu", value: row.x.pid ? String(row.x.pid) : null },
          { id: "czas", label: "Czas (UTC)", value: row.x.czas ? String(row.x.czas) : null, mono: true },
          { id: "tresc", label: "Treść", value: h("span", { klasa: "dzienniki-tresc" }, tekstLub(row.x.tekst, "—")) },
        ],
      };
    },
  });
}

function logsEntries(ctx, w, d) {
  const rows = logsRows(tablica(d.wpisy));
  const sources = Array.from(rows.reduce((map, row) => map.set(row.source, (map.get(row.source) || 0) + 1), new Map()).entries()).sort((a, b) => b[1] - a[1]).slice(0, LOGS_MAX_SOURCES);
  const table = (visible) => dataTable({
    key: "dzienniki", label: "Wpisy dziennika systemowego serwera " + ctx.nazwa, rows: visible, rowLabel: (row) => "wpis z " + (dataGodzina(row.x.czas) || "nieznanego czasu"), emptyText: "Brak wpisów w tym przedziale dla wybranych filtrów.",
    columns: [
      { id: "czas", label: "Czas", priority: 1, sortable: true, value: (row) => (Number.isFinite(row.time) ? row.time : null), render: (row) => dataGodzina(row.x.czas) || "—" },
      { id: "poziom", label: "Poziom", priority: 1, sortable: true, value: (row) => ({ blad: 0, uwaga: 1, info: 2 }[row.level]), render: (row) => plakietka(LOGS_LEVELS[row.level][0], LOGS_LEVELS[row.level][1], "Priorytet dziennika: " + row.x.priorytet + ".") },
      { id: "zrodlo", label: "Źródło", priority: 3, sortable: true, value: (row) => row.source, render: (row) => zrodloWpisuDziennika(ctx.nazwa, ctx.st, row.x) },
      { id: "tresc", label: "Treść", priority: 1, main: true, value: (row) => tekstLub(row.x.tekst, ""), render: (row) => h("span", { klasa: "dzienniki-tresc" }, tekstLub(row.x.tekst, "—")) },
    ],
    actions: (row) => ({ main: { label: "Szczegóły", rowClick: true, icon: "szewron", attrs: { "data-panel-opener": row.id }, onclick: () => openDetailPanel(row.id) } }),
  });
  const list = filterList({
    key: "dzienniki", items: rows, step: 25, label: "Filtry wpisów dziennika", text: (row) => tekstLub(row.x.tekst, "") + " " + row.source, emptyText: "Brak wpisów w tym przedziale dla wybranych filtrów.",
    dimensions: [
      { id: "poziom", label: "Ważność", value: (row) => row.level, options: ["blad", "uwaga", "info"].filter((k) => rows.some((row) => row.level === k)).map((k) => ({ value: k, label: LOGS_LEVELS[k][1] })) },
      { id: "zrodlo", label: "Źródło", value: (row) => areaSlug(row.source), options: sources.map(([name]) => ({ value: areaSlug(name), label: name })) },
    ],
    render: table,
  });
  return [
    detailLayout(list, logsPanel(ctx, rows)),
    d.przeszukano_do_limitu ? h("p", { klasa: "przyciszone", klucz: "dziennik|limit-szukania" }, "Przeszukano 5000 najnowszych wpisów z tego przedziału. Starsze wpisy mogą też pasować, więc zawęź przedział czasu.") : null,
    logsPaging(ctx, d, w),
  ];
}

export function logsAreaContent(ctx) {
  const { w, d, f } = daneDziennika(ctx);
  jednostkaDziennikaZAdresu(ctx, f);
  const wpisy = d ? tablica(d.wpisy) : [];
  const bledy = wpisy.filter((x) => x.poziom === "blad").length;
  const known = f.jednostka.trim() && uslugi(ctx.st).some((u) => u.jednostka === f.jednostka.trim());
  return {
    statystyki: d ? [
      { etykieta: "Wpisy na stronie", wartosc: String(wpisy.length) },
      { etykieta: "Błędy na stronie", wartosc: String(bledy), plakietka: bledy ? plakietka("krytyczne", "Błędy") : null },
      { etykieta: "Przedział", wartosc: dataGodzina(d.zakres && d.zakres.od) || "—", slowna: true, kontekst: "do " + (dataGodzina(d.zakres && d.zakres.do) || "—") },
    ] : [],
    tresc: [
      section({ key: "dzienniki-zakres", title: "Dziennik systemowy", subtitle: "Wybierz zakres, a usługa pobierze wpisy od najnowszych. Wpisów nie zmieniasz z tej strony, ale ich źródłem tak." },
        logsRangeForm(ctx, f, w),
        h("p", { klasa: "k-maly", klucz: "dziennik|zarzadzanie" }, "Źródło wpisów: ",
          known ? linkStrzalka("zarządzaj usługą " + f.jednostka.trim(), adresUslugi(ctx.nazwa, f.jednostka.trim()), "dziennik|link-usluga") : "kliknij nazwę usługi w kolumnie „Źródło” albo wpisz jej nazwę w polu jednostki.")),
      section({ key: "dzienniki-wpisy", title: "Wpisy" },
        areaEntryView("dzienniki", w, {
          what: "wpisy dziennika", emptyWhat: "wpisów", height: 320, render: (data) => logsEntries(ctx, w, data),
          reload: () => pobierzDziennikSystemowy(ctx.nazwa),
        })),
    ],
  };
}
