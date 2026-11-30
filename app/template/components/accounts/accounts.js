// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { dataGodzina, tablica, tekstLub } from "../../common/formatting.js";
import { h, id } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresObszaru, sciezkaPoprawna } from "../../common/routes.js";
import { elementSciezki } from "../path-element/path-element.js";
import { plakietka } from "../badge/badge.js";
import { przyciskAkcji } from "../button/button.js";
import { notatkaNapraw } from "../../common/for-areas.js";
import { formularzZarzadzania, kontekstZarzadzania, poleTekstowe, poleWyboru } from "../../common/management.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { detailLayout, detailPanel, openDetailPanel } from "../detail-panel/detail-panel.js";
import { section } from "../section/section.js";
import { queryTabs } from "../page-tabs/page-tabs.js";
import { potwierdzAkcje } from "../confirm-adapter/confirm-adapter.js";
import { daneKont } from "./accounts-loading.js";
import { areaAfterAction, areaBulkConfirm, areaEntryView, areaGuard, areaRunAction, areaSafeId, areaSetParam } from "../alerts/area-kit.js";

/* ---------- Konta użytkowników serwera (widok w pakiecie „obszary”; odczyt i ocena kafla w `accounts-loading.js`) ----------
   Karty w `?karta=`: Konta (tabela z filtrami, zaznaczaniem, panelem szczegółów `?panel=` i działaniami zbiorczymi w jednym oknie), Grupy, Hasło, Nowe konto (formularze jak dotąd). */
const ACCOUNTS_NAME_PATTERN = /^[a-z_][a-z0-9_-]{0,30}$/;
const ACCOUNTS_RESERVED_PREFIXES = ["danaco-", "nexus-"];
const ACCOUNTS_NEW_FORM = { nazwa: "", powloka: "/bin/bash" };
const ACCOUNTS_PASSWORD_FORM = { konto: "", haslo: "", powtorz: "" };
const ACCOUNTS_MIN_PASSWORD = 12;
const ACCOUNTS_TABS = [{ id: "konta", label: "Konta" }, { id: "grupy", label: "Grupy" }, { id: "haslo", label: "Hasło" }, { id: "nowe", label: "Nowe konto" }];

Object.assign(OPISY.zarzadzanie.przyciski, {
  zablokujKonto: "Ustawia kontu datę wygaśnięcia w przeszłości, więc nie zaloguje się hasłem ani kluczem SSH. Trwające sesje nie są kończone. Wymaga potwierdzenia.",
  odblokujKonto: "Zdejmuje blokadę: konto znów loguje się tymi samymi hasłami i kluczami co wcześniej. Wymaga potwierdzenia.",
  zalozKonto: "Zakłada konto z własną grupą i katalogiem domowym, bez hasła i bez kluczy SSH. Wymaga potwierdzenia.",
  dodajDoGrupy: "Dodaje wybrane konto do wybranej grupy. Zalogowane sesje zobaczą nowe uprawnienia po ponownym zalogowaniu. Wymaga potwierdzenia; przy grupach o szerokich uprawnieniach okno ostrzega o wysokim ryzyku.",
  usunZGrupy: "Usuwa wybrane konto z wybranej grupy dodatkowej. Wymaga potwierdzenia.",
  usunKonto: "Usuwa konto z systemu. Katalog domowy trafia do kosza i można go stamtąd przywrócić. Wymaga potwierdzenia w oknie z wysokim ryzykiem.",
  ustawHaslo: "Ustawia wpisane hasło wybranemu kontu. Hasło nie trafia do dziennika ani do adresu strony. Wymaga potwierdzenia w oknie z wysokim ryzykiem.",
  wybierzKontoHasla: "Przenosi to konto do formularza ustawiania hasła.",
});

Object.assign(OPISY.zarzadzanie.pola, {
  kontoHasla: "Konto, któremu ma zostać ustawione hasło. Przy koncie krytycznym (właściciela, usługi, systemowym) okno potwierdzenia opisze skutek.",
  noweHaslo: "Co najmniej 12 znaków, bez nazwy konta. Hasło idzie do usługi jednorazowo, w treści żądania, i nigdzie nie jest zapisywane.",
  powtorzHaslo: "To samo hasło jeszcze raz, żeby wykluczyć literówkę.",
  kontoKlucza: "Konto, do którego pliku authorized_keys zostanie dopisany klucz.",
  kluczPubliczny: "Jeden wiersz klucza publicznego, zwykle z pliku z końcówką .pub, np. ssh-ed25519 AAAA… komentarz. Przed kluczem można dopisać opcje, np. from=\"10.0.0.0/24\".",
  nazwaKonta: "Małe litery, cyfry, myślnik i podkreślenie; do 31 znaków. Nazwy zaczynające się od „danaco-” i „nexus-” są zarezerwowane dla kont usług.",
  powlokaKonta: "Program, który uruchamia się po zalogowaniu. „nologin” tworzy konto bez możliwości logowania.",
  kontoGrupy: "Konto, którego członkostwo w grupie ma się zmienić. Przy koncie krytycznym (właściciela, usługi, systemowym) okno potwierdzenia opisze skutek.",
  grupaKonta: "Grupa, do której konto ma zostać dodane albo z której ma zostać usunięte.",
});

/* ---------- Wiersze ---------- */
function accountsRows(konta, sensitiveGroups) {
  const used = new Set();
  return konta.map((k) => ({
    id: areaSafeId(k.nazwa, used), k, name: k.nazwa, blocked: !!k.zablokowane, critical: !!k.krytyczne, login: !!k.powloka_logowania,
    sensitive: tablica(k.grupy).some((g) => sensitiveGroups.has(g)), lastLogin: Number.isFinite(Date.parse(k.ostatnie_logowanie)) ? Date.parse(k.ostatnie_logowanie) : null,
  }));
}

/* Czynność na koncie przez okno `confirm`; po sukcesie odczyty obszaru są pobierane od razu (jak w dawnym oknie window). */
function accountsConfirm(context) {
  return potwierdzAkcje(Object.assign(context, { poSukcesie: areaAfterAction }));
}

function accountsConfirmContext(ctx, k, action) {
  return kontekstZarzadzania(action, ctx.nazwa, { konto: k.nazwa }, "Konta", [["Serwer", ctx.nazwa], ["Konto", k.nazwa]]);
}

function accountsPickPassword(ctx, k) {
  formularzZarzadzania("haslo-konta|" + ctx.nazwa, ACCOUNTS_PASSWORD_FORM).konto = k.nazwa;
  areaSetParam("karta", "haslo");
  for (const delay of [80, 300, 800]) setTimeout(() => { const field = id("zarz-nowe-haslo"); if (field && document.activeElement !== field) field.focus(); }, delay);
}

function accountsRowActions(ctx, row) {
  const k = row.k;
  return {
    main: { label: "Szczegóły", rowClick: true, icon: "szewron", attrs: { "data-panel-opener": row.id }, onclick: () => openDetailPanel(row.id) },
    more: [
      k.zablokowane ? { id: "unblock", label: "Odblokuj konto", onclick: areaGuard(ctx, () => accountsConfirm(accountsConfirmContext(ctx, k, "odblokuj-konto"))) }
        : { id: "block", label: "Zablokuj konto", onclick: areaGuard(ctx, () => accountsConfirm(accountsConfirmContext(ctx, k, "zablokuj-konto"))) },
      { id: "password", label: "Ustaw hasło", onclick: areaGuard(ctx, () => accountsPickPassword(ctx, k)) },
      { id: "delete", label: "Usuń konto", danger: true, onclick: areaGuard(ctx, () => accountsConfirm(accountsConfirmContext(ctx, k, "usun-konto"))) },
    ],
  };
}

/* ---------- Działania zbiorcze: zablokuj, odblokuj, usuń (konta krytyczne — właściciela, usług i systemowe — tylko pojedynczo) ---------- */
const ACCOUNTS_CRITICAL_REASON = "konto krytyczne (właściciela, usługi albo systemowe) — tylko pojedynczo, z opisem skutku";

function accountsBulk(ctx, chosen) {
  const bulkItem = (row, skip, action, change) => ({ id: row.id, label: row.name, skip: ctx.blokada || skip, change, run: () => areaRunAction(ctx.nazwa, action, { konto: row.name }) });
  const block = () => areaBulkConfirm({
    verb: "Zablokuj", title: "Zablokować zaznaczone konta?", noun: "kont", concurrency: 3,
    items: chosen.map((row) => bulkItem(row, row.blocked ? "konto jest już zablokowane" : (row.critical ? ACCOUNTS_CRITICAL_REASON : null), "zablokuj-konto", { before: "aktywne", after: "zablokowane" })),
    effects: ["Konta nie będą mogły się zalogować.", "Pliki, procesy i klucze kont zostają."], danger: true,
    risk: { level: "srednie", reason: "Zablokowane konto traci dostęp do serwera hasłem i kluczem SSH." }, reversible: { value: "yes", note: "„Odblokuj” przywraca logowanie tymi samymi hasłami i kluczami." },
  });
  const unblock = () => areaBulkConfirm({
    verb: "Odblokuj", title: "Odblokować zaznaczone konta?", noun: "kont", concurrency: 3,
    items: chosen.map((row) => bulkItem(row, row.blocked ? null : "konto nie jest zablokowane", "odblokuj-konto", { before: "zablokowane", after: "aktywne" })),
    effects: ["Konta znów będą mogły się zalogować."], risk: { level: "niskie", reason: "Konta wracają do stanu sprzed blokady." }, reversible: { value: "yes", note: "„Zablokuj” blokuje je z powrotem." },
  });
  const remove = () => areaBulkConfirm({
    verb: "Usuń", title: "Usunąć zaznaczone konta?", noun: "kont", concurrency: 1, danger: true,
    items: chosen.map((row) => bulkItem(row, row.critical ? ACCOUNTS_CRITICAL_REASON : null, "usun-konto", { before: "istnieje", after: "usunięte" })),
    effects: ["Konta zostaną usunięte, a ich katalogi domowe przeniesione do kosza serwera.", "Działające procesy kont zostaną zakończone."],
    risk: { level: "wysokie", reason: "Usunięte konto traci dostęp i procesy." }, reversible: { value: "partly", note: "Katalog domowy da się przywrócić z kosza, konto trzeba utworzyć od nowa." },
  });
  const button = (label, action, onclick, klass) => h("button", { type: "button", klasa: ["button button-maly", klass || "button-obrys"], klucz: "bulk|" + action, "data-akcja": action, onclick }, label);
  return [button("Zablokuj zaznaczone", "accounts-bulk-block", block, "button-niebezpieczny"), button("Odblokuj zaznaczone", "accounts-bulk-unblock", unblock), button("Usuń zaznaczone", "accounts-bulk-delete", remove, "button-niebezpieczny")];
}

/* ---------- Tabela, filtry i panel ---------- */
function accountsGroupsCell(row, sensitiveGroups) {
  const groups = tablica(row.k.grupy);
  if (!groups.length) return "—";
  return h("span", { klasa: "accounts-grupy" }, groups.map((g) => h("span", { klasa: ["accounts-grupa", sensitiveGroups.has(g) && "accounts-grupa-wrazliwa"], klucz: "konta|" + row.id + "|g|" + g, opis: sensitiveGroups.has(g) ? "Grupa o szerokich uprawnieniach." : null }, g)));
}

function accountsPanel(ctx, rows, sensitiveGroups) {
  return detailPanel({
    key: "konta", items: rows, getId: (row) => row.id,
    render: (row) => {
      const k = row.k;
      return {
        title: row.name, kicker: "Konto",
        actions: [
          k.zablokowane ? { id: "panel-unblock", label: "Odblokuj konto", onclick: areaGuard(ctx, () => accountsConfirm(accountsConfirmContext(ctx, k, "odblokuj-konto"))) }
            : { id: "panel-block", label: "Zablokuj konto", onclick: areaGuard(ctx, () => accountsConfirm(accountsConfirmContext(ctx, k, "zablokuj-konto"))) },
          { id: "panel-password", label: "Ustaw hasło", onclick: areaGuard(ctx, () => accountsPickPassword(ctx, k)) },
          { id: "panel-delete", label: "Usuń konto", danger: true, onclick: areaGuard(ctx, () => accountsConfirm(accountsConfirmContext(ctx, k, "usun-konto"))) },
        ],
        facts: [
          { id: "stan", label: "Stan", value: k.zablokowane ? "Konto ma datę wygaśnięcia w przeszłości." : "Konto może się zalogować.", state: k.zablokowane ? { level: "uwaga", text: "Zablokowane" } : { level: "ok", text: "Aktywne" } },
          { id: "uid", label: "Numer konta (UID)", value: k.uid, copy: true },
          { id: "grupa", label: "Grupa główna", value: tekstLub(k.grupa_glowna, null) },
          { id: "grupy", label: "Grupy dodatkowe", value: tablica(k.grupy).length ? accountsGroupsCell(row, sensitiveGroups) : null },
          { id: "powloka", label: "Powłoka", value: k.powloka_logowania ? k.powloka : "Bez logowania", mono: !!k.powloka_logowania },
          { id: "dom", label: "Katalog domowy", value: sciezkaPoprawna(k.dom) ? elementSciezki(ctx.nazwa, k.dom, { zwarty: true, etykieta: "katalog domowy konta " + k.nazwa, klucz: "konta-panel" }) : null },
          { id: "logowanie", label: "Ostatnie logowanie", value: k.ostatnie_logowanie ? dataGodzina(k.ostatnie_logowanie) + (k.ostatnie_logowanie_zrodlo ? " · " + k.ostatnie_logowanie_zrodlo : "") : "Nigdy" },
          { id: "klucze", label: "Klucze SSH", value: Number.isFinite(k.klucze) ? String(k.klucze) : null, href: k.klucze_w_obszarze_dostep ? adresObszaru(ctx.nazwa, "dostep") : null, linkLabel: "Obszar Dostęp" },
          { id: "krytyczne", label: "Rodzaj", value: k.krytyczne ? "Krytyczne (właściciela, usługi albo systemowe)" : "Zwykłe", state: k.krytyczne ? { level: "info", text: "Tylko pojedynczo" } : null },
        ],
        related: [{ label: "Klucze logowania (Dostęp)", href: adresObszaru(ctx.nazwa, "dostep") }],
      };
    },
  });
}

function accountsListSection(ctx, d, konta) {
  const sensitiveGroups = new Set(tablica(d.grupy).filter((g) => g && g.wrazliwa).map((g) => g.nazwa));
  const rows = accountsRows(konta, sensitiveGroups);
  const table = (visible) => dataTable({
    key: "konta", label: "Konta użytkowników serwera " + ctx.nazwa, rows: visible, select: true, rowLabel: (row) => "konto " + row.name, emptyText: "Na tym serwerze nie ma kont użytkowników.",
    defaultSort: null,
    columns: [
      { id: "konto", label: "Konto", priority: 1, main: true, sortable: true, value: (row) => row.name,
        render: (row) => [h("span", { klasa: "mono" }, row.name), h("span", { klasa: "area-kit-note" }, " UID " + row.k.uid + " · grupa główna " + tekstLub(row.k.grupa_glowna, "—"))] },
      { id: "stan", label: "Stan", priority: 1, sortable: true, value: (row) => (row.blocked ? 1 : 0),
        render: (row) => (row.blocked ? plakietka("uwaga", "Zablokowane", "Konto ma datę wygaśnięcia w przeszłości, więc nie może się zalogować.") : plakietka("ok", "Aktywne", "Konto może się zalogować.")) },
      { id: "grupy", label: "Grupy", priority: 3, value: (row) => tablica(row.k.grupy).length, render: (row) => accountsGroupsCell(row, sensitiveGroups) },
      { id: "logowanie", label: "Logowanie", priority: 3, sortable: true, value: (row) => row.lastLogin, render: (row) => (row.k.ostatnie_logowanie ? dataGodzina(row.k.ostatnie_logowanie) : "Nigdy") },
      { id: "klucze", label: "Klucze SSH", priority: 4, sortable: true, numeric: true, value: (row) => (Number.isFinite(row.k.klucze) ? row.k.klucze : null), render: (row) => (Number.isFinite(row.k.klucze) ? String(row.k.klucze) : "—") },
    ],
    actions: (row) => accountsRowActions(ctx, row), bulk: (chosen) => accountsBulk(ctx, chosen),
  });
  const list = filterList({
    key: "konta", items: rows, step: 20, label: "Filtry kont", text: (row) => row.name + " " + tablica(row.k.grupy).join(" ") + " " + tekstLub(row.k.grupa_glowna, ""), emptyText: "Na tym serwerze nie ma kont użytkowników.",
    dimensions: [
      { id: "stan", label: "Stan", value: (row) => (row.blocked ? "zablokowane" : "aktywne"), options: [{ value: "aktywne", label: "Aktywne" }, { value: "zablokowane", label: "Zablokowane" }] },
      { id: "logowanie", label: "Logowanie", value: (row) => (row.login ? "tak" : "nie"), options: [{ value: "tak", label: "Z logowaniem" }, { value: "nie", label: "Bez logowania" }] },
      { id: "rodzaj", label: "Rodzaj", value: (row) => (row.critical ? "krytyczne" : "zwykle"), options: [{ value: "krytyczne", label: "Krytyczne" }, { value: "zwykle", label: "Zwykłe" }] },
      { id: "grupy", label: "Grupy", value: (row) => (row.sensitive ? "szerokie" : "zwykle"), options: [{ value: "szerokie", label: "Szerokie uprawnienia" }, { value: "zwykle", label: "Zwykłe" }] },
    ],
    render: table,
  });
  return section({ key: "konta-lista", title: "Konta serwera", subtitle: "Zaznacz konta, żeby zablokować je, odblokować albo usunąć jednym oknem. Konta krytyczne zmieniasz tylko pojedynczo." },
    detailLayout(list, accountsPanel(ctx, rows, sensitiveGroups)));
}

/* ---------- Formularze (karty Grupy, Hasło, Nowe konto) ---------- */
function accountsNewCard(ctx, d) {
  const f = formularzZarzadzania("nowe-konto|" + ctx.nazwa, ACCOUNTS_NEW_FORM);
  const nazwa = f.nazwa.trim();
  const powloki = tablica(d.powloki);
  let powod = ctx.blokada;
  if (!powod && !nazwa) powod = "Wpisz nazwę konta.";
  if (!powod && !ACCOUNTS_NAME_PATTERN.test(nazwa)) powod = "Nazwa konta jest niepoprawna: małe litery, cyfry, myślnik i podkreślenie, najwyżej 31 znaków.";
  if (!powod && ACCOUNTS_RESERVED_PREFIXES.some((p) => nazwa.startsWith(p))) powod = "Nazwy zaczynające się od „danaco-” i „nexus-” są zarezerwowane dla kont usług.";
  if (!powod && tablica(d.konta).some((k) => k.nazwa === nazwa)) powod = "Konto o tej nazwie już istnieje.";
  if (!powod && !powloki.includes(f.powloka)) powod = "Wybierz powłokę konta.";
  return section({ key: "konta-nowe", title: "Załóż konto", subtitle: "Konto dostaje własną grupę i katalog domowy, bez hasła i bez kluczy SSH." },
    h("form", { klasa: "management-form", novalidate: true, autocomplete: "off", klucz: "konta|formularz-nowe", onsubmit: (e) => { e.preventDefault(); } },
      poleTekstowe({ klucz: "nazwa-konta", etykieta: "Nazwa konta", wartosc: f.nazwa, maks: 31, opis: OPISY.zarzadzanie.pola.nazwaKonta, zmiana: (v) => { f.nazwa = v; odswiezWidok(); } }),
      poleWyboru({
        klucz: "powloka-konta", etykieta: "Powłoka", wartosc: f.powloka, opis: OPISY.zarzadzanie.pola.powlokaKonta,
        opcje: powloki.map((p) => [p, p.endsWith("nologin") ? p + " (bez logowania)" : p]), zmiana: (v) => { f.powloka = v; odswiezWidok(); },
      }),
      przyciskAkcji({
        klucz: "konta|nowe|zaloz", tekst: "Załóż konto", maly: false, wariant: "button-obrys", dostepna: !powod, powodBlokady: powod,
        etykietaDostepna: "Załóż konto na serwerze " + ctx.nazwa, opis: powod ? "Niedostępne: " + powod : OPISY.zarzadzanie.przyciski.zalozKonto,
        dziala: () => accountsConfirm(kontekstZarzadzania("utworz-konto", ctx.nazwa, { konto: nazwa, powloka: f.powloka }, "Konta", [["Serwer", ctx.nazwa], ["Konto", nazwa], ["Powłoka", f.powloka]])),
      })));
}

function accountsGroupsCard(ctx, d, konta) {
  const grupy = tablica(d.grupy).filter((g) => g && typeof g.nazwa === "string").sort((a, b) => a.nazwa.localeCompare(b.nazwa));
  const f = formularzZarzadzania("grupy-konta|" + ctx.nazwa, { konto: "", grupa: "" });
  if (!konta.some((k) => k.nazwa === f.konto)) f.konto = konta.length ? konta[0].nazwa : "";
  if (!grupy.some((g) => g.nazwa === f.grupa)) f.grupa = grupy.length ? grupy[0].nazwa : "";
  const konto = konta.find((k) => k.nazwa === f.konto) || null;
  const grupa = grupy.find((g) => g.nazwa === f.grupa) || null;
  const nalezy = !!(konto && grupa && tablica(konto.grupy).includes(grupa.nazwa));
  const glowna = !!(konto && grupa && konto.grupa_glowna === grupa.nazwa);
  let powodDodania = ctx.blokada;
  if (!powodDodania && !konta.length) powodDodania = "Nie ma kont, których grupy można zmieniać z tej strony.";
  if (!powodDodania && !grupa) powodDodania = "Brak grup do wyboru.";
  if (!powodDodania && nalezy) powodDodania = "Konto już należy do tej grupy.";
  if (!powodDodania && glowna) powodDodania = "To grupa główna konta.";
  const powodUsuniecia = ctx.blokada || (!konta.length ? "Nie ma kont, których grupy można zmieniać z tej strony." : (!nalezy ? "Konto nie należy do tej grupy jako członek dodatkowy." : null));
  const akcja = (nazwaAkcji, tekst, powod, opisRef) => przyciskAkcji({
    klucz: "konta|grupy|" + nazwaAkcji, tekst, maly: false, wariant: "button-obrys", dostepna: !powod, powodBlokady: powod, etykietaDostepna: tekst + ": konto " + f.konto + ", grupa " + f.grupa,
    opis: powod ? "Niedostępne: " + powod : OPISY.zarzadzanie.przyciski[opisRef],
    dziala: () => accountsConfirm(kontekstZarzadzania(nazwaAkcji, ctx.nazwa, { konto: konto.nazwa, grupa: grupa.nazwa }, "Konta", [["Serwer", ctx.nazwa], ["Konto", konto.nazwa], ["Grupa", grupa.nazwa]])),
  });
  return section({ key: "konta-grupy", title: "Członkostwo w grupach", subtitle: "Dodaj konto do grupy albo usuń je z grupy dodatkowej." },
    h("div", { klasa: "management-form", klucz: "konta|formularz-grupy" },
      poleWyboru({ klucz: "konto-grupy", etykieta: "Konto", wartosc: f.konto, opis: OPISY.zarzadzanie.pola.kontoGrupy, opcje: konta.length ? konta.map((k) => [k.nazwa, k.nazwa]) : [["", "brak kont"]], zmiana: (v) => { f.konto = v; odswiezWidok(); } }),
      poleWyboru({
        klucz: "grupa-konta", etykieta: "Grupa", wartosc: f.grupa, opis: OPISY.zarzadzanie.pola.grupaKonta,
        opcje: grupy.length ? grupy.map((g) => [g.nazwa, g.nazwa + (g.wrazliwa ? " (szerokie uprawnienia)" : "")]) : [["", "brak grup"]], zmiana: (v) => { f.grupa = v; odswiezWidok(); },
      }),
      akcja("dodaj-konto-do-grupy", "Dodaj do grupy", powodDodania, "dodajDoGrupy"),
      akcja("usun-konto-z-grupy", "Usuń z grupy", powodUsuniecia, "usunZGrupy")));
}

function accountsPasswordCard(ctx, konta) {
  const f = formularzZarzadzania("haslo-konta|" + ctx.nazwa, ACCOUNTS_PASSWORD_FORM);
  if (!konta.some((k) => k.nazwa === f.konto)) f.konto = konta.length ? konta[0].nazwa : "";
  let powod = ctx.blokada;
  if (!powod && !konta.length) powod = "Nie ma kont, którym można ustawić hasło z tej strony.";
  if (!powod && f.haslo.length < ACCOUNTS_MIN_PASSWORD) powod = "Hasło musi mieć co najmniej " + ACCOUNTS_MIN_PASSWORD + " znaków.";
  if (!powod && f.haslo.length > 128) powod = "Hasło może mieć najwyżej 128 znaków.";
  if (!powod && f.haslo !== f.haslo.trim()) powod = "Hasło nie może zaczynać się ani kończyć spacją.";
  if (!powod && f.haslo.toLowerCase().includes(f.konto.toLowerCase())) powod = "Hasło nie może zawierać nazwy konta.";
  if (!powod && f.haslo !== f.powtorz) powod = "Oba wpisy hasła muszą być takie same.";
  return section({ key: "konta-haslo", title: "Ustaw hasło konta", subtitle: "Hasło trafia do usługi tylko w treści żądania i nie jest zapisywane w dzienniku ani w adresie strony." },
    h("form", { klasa: "management-form", novalidate: true, autocomplete: "off", klucz: "konta|formularz-hasla", onsubmit: (e) => { e.preventDefault(); } },
      poleWyboru({ klucz: "konto-hasla", etykieta: "Konto z nowym hasłem", wartosc: f.konto, opis: OPISY.zarzadzanie.pola.kontoHasla, opcje: konta.length ? konta.map((k) => [k.nazwa, k.nazwa]) : [["", "brak kont"]], zmiana: (v) => { f.konto = v; odswiezWidok(); } }),
      poleTekstowe({ klucz: "nowe-haslo", etykieta: "Nowe hasło", typ: "password", wartosc: f.haslo, maks: 128, opis: OPISY.zarzadzanie.pola.noweHaslo, zmiana: (v) => { f.haslo = v; odswiezWidok(); } }),
      poleTekstowe({ klucz: "powtorz-haslo", etykieta: "Powtórz hasło", typ: "password", wartosc: f.powtorz, maks: 128, opis: OPISY.zarzadzanie.pola.powtorzHaslo, zmiana: (v) => { f.powtorz = v; odswiezWidok(); } }),
      przyciskAkcji({
        klucz: "konta|haslo|ustaw", tekst: "Ustaw hasło", maly: false, wariant: "button-obrys", dostepna: !powod, powodBlokady: powod,
        etykietaDostepna: "Ustaw hasło konta " + f.konto + " na serwerze " + ctx.nazwa, opis: powod ? "Niedostępne: " + powod : OPISY.zarzadzanie.przyciski.ustawHaslo,
        dziala: () => {
          const kontekst = kontekstZarzadzania("ustaw-haslo-konta", ctx.nazwa, { konto: f.konto }, "Konta", [["Serwer", ctx.nazwa], ["Konto", f.konto]]);
          kontekst.sekret = f.haslo;
          f.haslo = "";
          f.powtorz = "";
          for (const idPola of ["zarz-nowe-haslo", "zarz-powtorz-haslo"]) {
            const wejscie = id(idPola);
            if (wejscie) wejscie.value = "";
          }
          odswiezWidok();
          accountsConfirm(kontekst);
        },
      })));
}

/* ---------- Strona obszaru ---------- */
export function trescKonta(ctx) {
  const { w, d, konta } = daneKont(ctx);
  const params = app.trasa && app.trasa.parametry ? app.trasa.parametry : {};
  const zablokowane = konta.filter((k) => k.zablokowane).length;
  const tabs = queryTabs({
    base: adresObszaru(ctx.nazwa, "konta"), tabs: ACCOUNTS_TABS.map((tab) => (tab.id === "konta" ? Object.assign({ count: konta.length }, tab) : tab)), defaultId: "konta",
    params: { karta: params.karta }, label: "Karty kont", key: "karty-kont",
  });
  const card = (data) => {
    if (tabs.active === "grupy") return accountsGroupsCard(ctx, data, konta);
    if (tabs.active === "haslo") return accountsPasswordCard(ctx, konta);
    if (tabs.active === "nowe") return accountsNewCard(ctx, data);
    return accountsListSection(ctx, data, konta);
  };
  return {
    statystyki: d ? [
      { etykieta: "Konta", wartosc: String(konta.length) },
      { etykieta: "Zablokowane", wartosc: String(zablokowane), plakietka: zablokowane ? plakietka("uwaga", "Zablokowane") : null },
      { etykieta: "Z logowaniem", wartosc: String(konta.filter((k) => k.powloka_logowania).length), kontekst: "mają powłokę" },
      { etykieta: "Krytyczne", wartosc: String(konta.filter((k) => k.krytyczne).length), kontekst: "właściciela, usług i systemowe" },
    ] : [],
    tresc: [
      notatkaNapraw(ctx), tabs.node,
      areaEntryView("konta", w, { what: "konta serwera", emptyWhat: "kont", height: 240, render: (data) => [card(data), w.pobrano ? h("p", { klasa: "przyciszone", klucz: "konta|pobrano" }, "Pobrano " + dataGodzina(data.pobrano)) : null] }),
    ],
  };
}
