// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { h } from "../../common/dom-tree.js";
import { dataGodzina, procent, tablica, wiekOd } from "../../common/formatting.js";
import { adresKontModelu, adresObszaru } from "../../common/routes.js";
import { pobierzOdczytZarzadzania, wpisZarzadzania } from "../../common/management.js";
import { pobierzZasob, wpisZasobu } from "../../common/config-resources-data.js";
import { notatkaNapraw } from "../../common/for-areas.js";
import { plakietka } from "../badge/badge.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { przyciskAkcji } from "../button/button.js";
import { otworzOknoAkcji } from "../repair-window/repair-window.js";
import { adresTerminala } from "../terminal/terminal.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { detailLayout, detailPanel, openDetailPanel } from "../detail-panel/detail-panel.js";
import { section } from "../section/section.js";
import { queryTabs } from "../page-tabs/page-tabs.js";
import { kluczTokenowGithub } from "./credentials-loading.js";
import { areaEntryView, areaSafeId, areaSlug } from "../alerts/area-kit.js";

/* ---------- Uwierzytelnienia (pakiet „obszary”): tokeny i klucze GitHub serwera z testem ważności (odczyt „tokeny-github”, bez wartości)
   i konta modelu (GET /api/model-accounts: stan, zużycie, pomiar akcją model-account-check; odnowienie tokenu w widoku Konta modelu,
   przez istniejące okno z hasłem). Karty w `?karta=`: GitHub, Konta modelu; tabele z filtrami i panelem szczegółów `?panel=`. Klasy z przedrostkiem „uwierzytelnienia-”. ---------- */
const AUTHN_TOKEN_STATES = { wazny: ["ok", "Ważny"], niewazny: ["krytyczne", "Nieważny"], blad: ["uwaga", "Błąd testu"], nietestowany: ["neutralna", "Nie testowano"] };
const AUTHN_MODEL_STATES = { ok: ["ok", "Dostępne"], limited: ["uwaga", "Limit"], invalid: ["krytyczne", "Błąd tokenu"], disabled: ["neutralna", "Wyłączone"], error: ["uwaga", "Błąd"], brak: ["neutralna", "Brak pomiaru"] };
const AUTHN_MODEL_ACCOUNTS = "/api/model-accounts";
const AUTHN_TABS = [{ id: "github", label: "GitHub" }, { id: "modelu", label: "Konta modelu" }];

function authnTestTokens(serwer) {
  pobierzOdczytZarzadzania(serwer, "tokeny-github", { test: true }, kluczTokenowGithub(serwer, true));
}

function authnTokenState(t) {
  if (!t.test) return "nietestowany";
  return AUTHN_TOKEN_STATES[t.test.stan] ? t.test.stan : "blad";
}

function authnTokenAdvice(serwer, t) {
  if (!t.test || t.test.stan === "wazny") return null;
  if (t.rodzaj === "token OAuth gh") return "Odnów logowanie gh w terminalu serwera (polecenie wstawia się bez Entera).";
  if (t.rodzaj === "klucz SSH") return "Dodaj klucz publiczny ponownie w repozytorium (Deploy keys) albo w koncie GitHub.";
  return "Wygeneruj nowy token w GitHubie i zapisz go w tym samym pliku (konto danaco-official, prawa 0600).";
}

function authnTokenRows(tokeny) {
  const used = new Set();
  return tokeny.map((t) => ({ id: areaSafeId(t.sciezka || t.nazwa, used), t, state: authnTokenState(t), kind: areaSlug(t.rodzaj) }));
}

function authnTokenPanel(ctx, rows) {
  return detailPanel({
    key: "uwierzytelnienia-github", items: rows, getId: (row) => row.id,
    render: (row) => {
      const t = row.t;
      const [level, text] = AUTHN_TOKEN_STATES[row.state];
      const terminal = t.rodzaj === "token OAuth gh" && t.test && t.test.stan !== "wazny"
        ? [{ label: "Odnów w terminalu", href: adresTerminala(ctx.nazwa, { wstaw: "gh auth refresh -h github.com" }) }] : [];
      return {
        title: t.nazwa, kicker: "Poświadczenie GitHub",
        facts: [
          { id: "stan", label: "Stan", value: t.test ? t.test.opis : "Kliknij „Testuj ważność”.", state: { level, text } },
          { id: "sciezka", label: "Plik", value: t.sciezka, mono: true, copy: true },
          { id: "rodzaj", label: "Rodzaj", value: t.rodzaj },
          { id: "konto", label: "Konto", value: t.test && t.test.login ? t.test.login : null },
          { id: "wygasa", label: "Wygasa", value: t.test && t.test.wygasa ? t.test.wygasa : (t.test && t.test.stan === "wazny" ? "bez daty" : null) },
          { id: "zmieniono", label: "Plik zmieniony", value: t.zmieniono ? dataGodzina(t.zmieniono) : null },
          { id: "rada", label: "Co zrobić", value: authnTokenAdvice(ctx.nazwa, t) },
        ],
        related: terminal,
      };
    },
  });
}

function authnTestButton(ctx, test) {
  return przyciskAkcji({
    klucz: "uwierzytelnienia|testuj", tekst: test.trwa ? "Testuję…" : "Testuj ważność", ikona: "odswiez", maly: false, wariant: "button-obrys", dostepna: !test.trwa,
    powodBlokady: "Test właśnie trwa.", opis: "Sprawdza każdy token i klucz w GitHubie (zapytanie /rate_limit albo logowanie SSH). Wartości nie opuszczają serwera i nie trafiają do dziennika.",
    dziala: () => authnTestTokens(ctx.nazwa),
  });
}

function authnGithubSection(ctx) {
  const lista = wpisZarzadzania(kluczTokenowGithub(ctx.nazwa, false));
  const test = wpisZarzadzania(kluczTokenowGithub(ctx.nazwa, true));
  if (!lista.pobrano && !lista.trwa && app.sesja && app.tryb === "na-zywo") pobierzOdczytZarzadzania(ctx.nazwa, "tokeny-github", {}, kluczTokenowGithub(ctx.nazwa, false));
  const entry = { dane: test.dane || lista.dane, blad: test.blad || lista.blad, trwa: lista.trwa || test.trwa, pobrano: Math.max(lista.pobrano || 0, test.pobrano || 0) };
  const render = (data) => {
    const rows = authnTokenRows(tablica(data.tokeny));
    const table = (visible) => dataTable({
      key: "uwierzytelnienia-github", label: "Tokeny i klucze GitHub serwera " + ctx.nazwa, rows: visible, rowLabel: (row) => "poświadczenie " + row.t.nazwa, emptyText: "Na tym serwerze nie ma tokenów ani kluczy GitHub w znanych miejscach.",
      columns: [
        { id: "wpis", label: "Wpis", priority: 1, main: true, sortable: true, value: (row) => row.t.nazwa, render: (row) => [h("span", { klasa: "table-nazwa-wiersza" }, row.t.nazwa), h("code", { klasa: "credentials-sciezka" }, row.t.sciezka)] },
        { id: "rodzaj", label: "Rodzaj", priority: 3, sortable: true, value: (row) => row.t.rodzaj },
        { id: "stan", label: "Stan", priority: 1, sortable: true, value: (row) => row.state, render: (row) => plakietka(AUTHN_TOKEN_STATES[row.state][0], AUTHN_TOKEN_STATES[row.state][1], row.t.test ? row.t.test.opis : "Kliknij „Testuj ważność”.") },
        { id: "konto", label: "Konto", priority: 2, sortable: true, value: (row) => (row.t.test && row.t.test.login ? row.t.test.login : null), render: (row) => (row.t.test && row.t.test.login ? row.t.test.login : "—") },
        { id: "wygasa", label: "Wygasa", priority: 3, value: (row) => (row.t.test && row.t.test.wygasa ? row.t.test.wygasa : null), render: (row) => (row.t.test && row.t.test.wygasa ? row.t.test.wygasa : (row.t.test && row.t.test.stan === "wazny" ? "bez daty" : "—")) },
      ],
      actions: (row) => ({ main: { label: "Szczegóły", rowClick: true, icon: "szewron", attrs: { "data-panel-opener": row.id }, onclick: () => openDetailPanel(row.id) } }),
    });
    const kinds = Array.from(new Map(rows.map((row) => [row.kind, row.t.rodzaj])).entries());
    const list = filterList({
      key: "uwierzytelnienia-github", items: rows, step: 25, label: "Filtry poświadczeń GitHub", text: (row) => row.t.nazwa + " " + row.t.sciezka + " " + row.t.rodzaj, emptyText: "Na tym serwerze nie ma tokenów ani kluczy GitHub w znanych miejscach.",
      dimensions: [
        { id: "stan", label: "Stan", value: (row) => row.state, options: Object.keys(AUTHN_TOKEN_STATES).filter((k) => rows.some((row) => row.state === k)).map((k) => ({ value: k, label: AUTHN_TOKEN_STATES[k][1] })) },
        { id: "rodzaj", label: "Rodzaj", value: (row) => row.kind, options: kinds.map(([value, label]) => ({ value, label })) },
      ],
      render: table,
    });
    return [data.sprawdzono ? h("p", { klasa: "area-kit-note", klucz: "uwierzytelnienia|sprawdzono" }, "Sprawdzono: " + dataGodzina(data.sprawdzono) + ".") : null, detailLayout(list, authnTokenPanel(ctx, rows))];
  };
  return section({
    key: "uwierzytelnienia-github", title: "GitHub", actions: authnTestButton(ctx, test),
    subtitle: "Tokeny i klucze wdrożeniowe z katalogu sekretów serwera oraz logowanie gh konta danaco-official. Strona pokazuje tylko rodzaj i wynik testu, nigdy wartość.",
  }, areaEntryView("uwierzytelnienia-github", entry, { what: "tokeny GitHub", emptyWhat: "tokenów", height: 160, render }));
}

/* ---------- Konta modelu ---------- */
function authnModelRows(konta) {
  const used = new Set();
  return konta.map((k) => ({ id: areaSafeId(k.id, used), k, state: k.wylaczone ? "disabled" : (AUTHN_MODEL_STATES[k.stan] ? k.stan : "brak") }));
}

function authnModelSection(ctx) {
  const w = wpisZasobu(AUTHN_MODEL_ACCOUNTS);
  if (!w.pobrano && !w.trwa && app.tryb === "na-zywo") pobierzZasob(AUTHN_MODEL_ACCOUNTS);
  const reload = () => pobierzZasob(AUTHN_MODEL_ACCOUNTS, true);
  const head = { key: "uwierzytelnienia-model", title: "Konta modelu" };
  const render = (d) => {
    if (d.serwer !== ctx.nazwa) {
      return h("div", { klucz: "uwierzytelnienia|inny-serwer" }, h("p", { klasa: "przyciszone" }, "Konta modelu tego panelu są na serwerze " + d.serwer + ". "), linkStrzalka("Uwierzytelnienia serwera " + d.serwer, adresObszaru(d.serwer, "uwierzytelnienia")));
    }
    const rows = authnModelRows(tablica(d.konta));
    const panel = detailPanel({
      key: "uwierzytelnienia-model", items: rows, getId: (row) => row.id,
      render: (row) => {
        const [level, text] = AUTHN_MODEL_STATES[row.state];
        return {
          title: row.k.id, kicker: "Konto modelu", pageHref: adresKontModelu(),
          facts: [
            { id: "stan", label: "Stan", value: row.k.etykieta || null, state: { level, text } },
            { id: "5h", label: "Zużycie 5 godzin", value: Number.isFinite(row.k.util_5h) ? procent(row.k.util_5h) : null },
            { id: "7d", label: "Zużycie tygodnia", value: Number.isFinite(row.k.util_7d) ? procent(row.k.util_7d) : null },
            { id: "sprawdzono", label: "Sprawdzono", value: row.k.sprawdzono ? dataGodzina(row.k.sprawdzono) : null },
          ],
          related: [{ label: "Odnów token albo przełącz konto", href: adresKontModelu() }],
        };
      },
    });
    const table = (visible) => dataTable({
      key: "uwierzytelnienia-model", label: "Konta modelu", rows: visible, rowLabel: (row) => "konto modelu " + row.k.id, emptyText: "Brak kont modelu.",
      columns: [
        { id: "konto", label: "Konto", priority: 1, main: true, sortable: true, value: (row) => row.k.id, render: (row) => [h("span", { klasa: "table-nazwa-wiersza" }, row.k.id), row.k.etykieta ? h("span", { klasa: "credentials-sciezka" }, row.k.etykieta) : null] },
        { id: "stan", label: "Stan", priority: 1, sortable: true, value: (row) => row.state, render: (row) => plakietka(AUTHN_MODEL_STATES[row.state][0], AUTHN_MODEL_STATES[row.state][1]) },
        { id: "zuzycie", label: "5 h / tydzień", priority: 2, sortable: true, numeric: true, value: (row) => (Number.isFinite(row.k.util_5h) ? row.k.util_5h : null),
          render: (row) => [Number.isFinite(row.k.util_5h) ? procent(row.k.util_5h) : "—", " / ", Number.isFinite(row.k.util_7d) ? procent(row.k.util_7d) : "—"].join("") },
        { id: "sprawdzono", label: "Sprawdzono", priority: 3, sortable: true, value: (row) => (row.k.sprawdzono ? Date.parse(row.k.sprawdzono) : null), render: (row) => (row.k.sprawdzono ? (wiekOd(row.k.sprawdzono) || "chwilę") + " temu" : "—") },
      ],
      actions: (row) => ({ main: { label: "Szczegóły", rowClick: true, icon: "szewron", attrs: { "data-panel-opener": row.id }, onclick: () => openDetailPanel(row.id) } }),
    });
    const list = filterList({
      key: "uwierzytelnienia-model", items: rows, step: 25, label: "Filtry kont modelu", text: (row) => row.k.id + " " + (row.k.etykieta || ""), emptyText: "Brak kont modelu.",
      dimensions: [{ id: "stan", label: "Stan", value: (row) => row.state, options: Object.keys(AUTHN_MODEL_STATES).filter((k) => rows.some((row) => row.state === k)).map((k) => ({ value: k, label: AUTHN_MODEL_STATES[k][1] })) }],
      render: table,
    });
    return [
      d.stare ? h("p", { klasa: "area-kit-note", klucz: "uwierzytelnienia|stare" }, "Stan kont jest nieaktualny — zmierz konta, żeby sprawdzić ważność tokenów.") : null,
      d.zaktualizowano ? h("p", { klasa: "area-kit-note", klucz: "uwierzytelnienia|pomiar" }, "Ostatni pomiar: " + dataGodzina(d.zaktualizowano) + ".") : null,
      detailLayout(list, panel),
      h("p", { klasa: "credentials-dalej", klucz: "uwierzytelnienia|konta-modelu" }, linkStrzalka("Odnów token albo przełącz konto (Konta modelu)", adresKontModelu())),
    ];
  };
  const measure = () => {
    const d = w.dane;
    if (!d) return null;
    return przyciskAkcji({
      klucz: "uwierzytelnienia|pomiar", tekst: "Zmierz konta", maly: false, wariant: "button-obrys", dostepna: !ctx.blokada && d.serwer === ctx.nazwa, powodBlokady: ctx.blokada || "Konta modelu mierzy się na serwerze " + d.serwer + ".",
      opis: "Test ważności tokenów kont modelu: jedno minimalne zapytanie na konto, nowy stan zużycia i odnowień. Najpierw okno skutków.",
      dziala: () => otworzOknoAkcji({
        serwer: d.serwer, akcja: "model-account-check", cel: {}, kicker: "Uwierzytelnienia", tytul: "Zmierzyć konta modelu?", przycisk: "Zmierz",
        fakty: [["Serwer", d.serwer], ["Konta", String(tablica(d.konta).length)]], coSieStanie: ["Po jednym minimalnym zapytaniu na konto; wynik zastępuje stan zużycia."],
        ryzyko: { poziom: "niskie", powod: "Pomiar zużywa ułamek limitu kont." }, cofniecie: "Nie dotyczy: pomiar niczego nie zmienia w ustawieniach.", ostrzezenia: [],
        poSukcesie: () => pobierzZasob(AUTHN_MODEL_ACCOUNTS, true),
      }),
    });
  };
  return section(Object.assign({ actions: measure(), subtitle: "Stan tokenów kont modelu bez wartości. Odnowienie tokenu (logowanie z hasłem Danaco Official) i przełączenie konta (przypięcie, wyłączenie, rezerwa) są w widoku Konta modelu." }, head),
    areaEntryView("uwierzytelnienia-model", w, { what: "konta modelu", emptyWhat: "kont modelu", height: 160, reload, render }));
}

export function trescUwierzytelnienia(ctx) {
  const test = wpisZarzadzania(kluczTokenowGithub(ctx.nazwa, true)).dane;
  const tokeny = tablica(test && test.tokeny);
  const params = app.trasa && app.trasa.parametry ? app.trasa.parametry : {};
  const tabs = queryTabs({ base: adresObszaru(ctx.nazwa, "uwierzytelnienia"), tabs: AUTHN_TABS, defaultId: "github", params: { karta: params.karta }, label: "Karty uwierzytelnień", key: "karty-uwierzytelnien" });
  return {
    statystyki: [
      { etykieta: "Tokeny i klucze GitHub", wartosc: test ? String(tokeny.length) : "—" },
      { etykieta: "Ważne", wartosc: test ? String(tokeny.filter((t) => t.test && t.test.stan === "wazny").length) : "—" },
      { etykieta: "Nieważne", wartosc: test ? String(tokeny.filter((t) => t.test && t.test.stan === "niewazny").length) : "—", opis: "Poświadczenia odrzucone przez GitHub przy ostatnim teście." },
    ],
    tresc: [notatkaNapraw(ctx), tabs.node, tabs.active === "modelu" ? authnModelSection(ctx) : authnGithubSection(ctx)],
  };
}
