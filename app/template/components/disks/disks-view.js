// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { bajty, dataGodzina, ilosc, liczba, liczbaLub, procent, tablica, tekstLub, wiek } from "../../common/formatting.js";
import { h, id } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresObszaru, adresPlikow } from "../../common/routes.js";
import { gorszy, progi, stopien } from "../../common/ratings.js";
import { ETYKIETY_OCENY_OBSZARU, notatkaNapraw } from "../../common/for-areas.js";
import { LIMIT_ZARZADZANIA_MS, formularzZarzadzania, poleTekstowe, wpisZarzadzania } from "../../common/management.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { dyskiPosortowane, sekcjaZdrowiaDyskow } from "./disks.js";
import { zapytaniePlikow } from "../explorer/explorer.js";
import { sciezkaRodzica } from "../code-cli-sessions/code-cli-sessions.js";
import { otworzOknoAkcji } from "../repair-window/repair-window.js";
import { wykonajNaprawe } from "../bulk-selection/bulk-selection.js";
import { elementSciezki } from "../path-element/path-element.js";
import { plakietka } from "../badge/badge.js";
import { przyciskAkcji } from "../button/button.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { komunikat, niedostepna, pustyKomunikat } from "../message/message.js";
import { section } from "../section/section.js";
import { factList } from "../fact-list/fact-list.js";
import { dataTable } from "../data-table/data-table.js";
import { areaBulkButton, areaListEntryResource, areaExpand, areaKey, areaList, areaOptions, areaRank, areaResource, areaSection, areaStateOptions, areaSummary, areaToken } from "../services/area-list.js";

/* ---------- Obszar „Dyski”: podsumowanie, lista dysków (problemy najpierw), macierze i zdrowie dysków, montowania, pomiar największych katalogów ---------- */
const DSK_POLL_MS = 2500;
const DSK_MAX_POLLS = 60;
const DSK_MEASURE_FORM = { sciezka: "/" };
const DSK_RAID_NAMES = { raid0: "RAID 0", raid1: "RAID 1", raid4: "RAID 4", raid5: "RAID 5", raid6: "RAID 6", raid10: "RAID 10", linear: "macierz liniowa", multipath: "wiele ścieżek", faulty: "macierz testowa" };
const DSK_RAID_OPS = { recovery: "odbudowa", resync: "synchronizacja", reshape: "przebudowa", check: "sprawdzanie", repair: "naprawa" };
const DSK_DISK_RATINGS = {
  krytyczny: { poziom: "krytyczne", tekst: "Krytyczny", opis: "Dysk zgłasza stan krytyczny. Zrób kopię danych i zaplanuj wymianę." },
  uwaga: { poziom: "uwaga", tekst: "Uwaga", opis: "Dysk zgłasza zastrzeżenia, które warto sprawdzić." },
  ok: { poziom: "ok", tekst: "Sprawny", opis: "Dysk nie zgłasza żadnych zastrzeżeń." },
};

function dskRow(ctx, d) {
  const pr = progi();
  const levelUse = stopien(d.uzycie_proc, pr.dysk_proc) || "ok";
  const levelInodes = stopien(d.inody_proc, pr.inody_proc) || "ok";
  const level = gorszy(levelUse, levelInodes) || "ok";
  return { id: areaToken(d.punkt), name: tekstLub(d.punkt, "—"), d, level, levelUse, levelInodes, rank: areaRank(level) };
}

function dskLevelBadge(level) {
  return level === "ok" ? null : plakietka(level, ETYKIETY_OCENY_OBSZARU[level], null);
}

function dskDetails(ctx, row) {
  const d = row.d;
  return [factList({
    key: "dysk-" + row.id, label: "Szczegóły dysku " + row.name,
    items: [
      { id: "zajete", label: "Zajęte", value: procent(d.uzycie_proc) || null, hint: OPISY.kolumny.dyski.zajete, state: row.levelUse === "ok" ? null : { level: row.levelUse, text: ETYKIETY_OCENY_OBSZARU[row.levelUse] } },
      { id: "wolne", label: "Wolne", value: bajty(d.wolne_b) ? bajty(d.wolne_b) + " z " + (bajty(d.razem_b) || "—") : null },
      { id: "pliki", label: "Limit plików (inody)", value: procent(d.inody_proc) || null, hint: OPISY.kolumny.dyski.pliki, state: row.levelInodes === "ok" ? null : { level: row.levelInodes, text: ETYKIETY_OCENY_OBSZARU[row.levelInodes] } },
      { id: "urzadzenie", label: "Urządzenie", value: tekstLub(d.urzadzenie, null), mono: true, copy: true },
      { id: "system", label: "System plików", value: d.system_plikow },
    ],
  }), h("p", { klasa: "area-links", klucz: "dysk|linki|" + row.id }, linkStrzalka("Otwórz w eksploratorze", adresPlikow(ctx.nazwa, d.punkt)))];
}

function dskMountRows(w) {
  return w.dane ? tablica(w.dane.montowania).filter((m) => m && typeof m.cel === "string").map((m) => ({ id: m.cel + "|" + m.zrodlo, name: m.cel, m })) : [];
}

function dskMountBadges(m) {
  const options = String(m.opcje || "").split(",");
  const marks = [];
  if (m.tylko_odczyt) marks.push(plakietka("uwaga", "Tylko odczyt", "System plików jest dołączony tylko do odczytu: nie da się na nim zapisywać plików."));
  if (options.includes("noexec")) marks.push(plakietka("neutralna", "Bez uruchamiania", "Opcja noexec: programy z tego systemu plików nie mogą być uruchamiane."));
  return marks.length ? h("span", { klasa: "button-grupa tabela-grupa-akcji" }, marks.map((z, i) => h("span", { klucz: "montowanie|znacznik|" + i }, z))) : "—";
}

function dskMountTable(ctx, rows, key) {
  return dataTable({
    key, label: "Montowania serwera " + ctx.nazwa, rows, rowLabel: (r) => r.name, emptyText: "Nie udało się znaleźć żadnych montowań.",
    columns: [
      { id: "mpunkt", label: "Punkt montowania", priority: 1, main: true, value: (r) => r.name, render: (r) => (r.m.wirtualny ? h("span", { klasa: "table-nazwa-wiersza mono table-mono" }, r.m.cel) : elementSciezki(ctx.nazwa, r.m.cel, { zwarty: true, etykieta: "punkt montowania", klucz: "montowania" })) },
      { id: "mtyp", label: "System plików", priority: 2, value: (r) => r.m.typ, render: (r) => tekstLub(r.m.typ, "—") },
      { id: "mopcje", label: "Opcje", priority: 1, value: (r) => r.m.opcje, render: (r) => dskMountBadges(r.m) },
      { id: "mmiejsce", label: "Miejsce", priority: 2, numeric: true, value: (r) => r.m.rozmiar_b, render: (r) => (Number.isFinite(r.m.rozmiar_b) && r.m.rozmiar_b > 0 ? [bajty(r.m.uzyte_b) + " z " + bajty(r.m.rozmiar_b), Number.isFinite(r.m.uzycie_proc) ? h("span", { klasa: "table-pod-wartoscia" }, "zajęte w " + procent(r.m.uzycie_proc, 0)) : null] : "—") },
      { id: "mzrodlo", label: "Źródło", priority: 3, value: (r) => r.m.zrodlo, render: (r) => h("span", { klasa: "mono table-mono table-druga-linia", opis: r.m.zrodlo || null }, tekstLub(r.m.zrodlo, "—")) },
    ],
  });
}

function dskMountSections(ctx) {
  const w = wpisZarzadzania(ctx.nazwa + "|montowania");
  const resource = areaListEntryResource(w, () => { w.pobrano = 0; odswiezWidok(); }, (d) => tablica(d.montowania).length === 0);
  const all = dskMountRows(w);
  const real = all.filter((r) => !r.m.wirtualny);
  const virtual = all.filter((r) => r.m.wirtualny);
  return [
    section({
      key: "dyski-montowania", title: "Systemy plików i udziały", subtitle: "Dyski, partycje, udziały i systemy w pamięci.", resource, resourceOptions: { what: "montowania", emptyWhat: "montowań", height: 160 }, collapsible: true, collapsed: true,
      render: () => [dskMountTable(ctx, real, areaKey(ctx, "dyski-montowania")), w.dane && w.dane.pominiete ? h("p", { klasa: "przyciszone", klucz: "montowania|pominiete" }, ilosc(w.dane.pominiete, "montowanie kontenerów i sesji jest pominięte", "montowania kontenerów i sesji są pominięte", "montowań kontenerów i sesji jest pominiętych") + ".") : null],
    }),
    virtual.length ? section({ key: "dyski-montowania-wirtualne", title: "Systemy wirtualne", subtitle: "Systemy jądra (proc, sysfs, cgroup i podobne), które nie zajmują miejsca na dysku.", collapsible: true, collapsed: true }, dskMountTable(ctx, virtual, areaKey(ctx, "dyski-montowania-wirtualne"))) : null,
  ].filter(Boolean);
}

/* ---------- Pomiar największych katalogów (odczyty pomiar-start i pomiar-wynik) ---------- */
function dskMeasureEntry(server) {
  return wpisZarzadzania(server + "|pomiar");
}

async function dskPoll(server, measureId, number) {
  const w = dskMeasureEntry(server);
  if (w.id !== measureId) return;
  const r = await zapytaniePlikow("/api/zarzadzanie/odczyt", { serwer: server, odczyt: "pomiar-wynik", parametry: { id: measureId } }, LIMIT_ZARZADZANIA_MS);
  if (w.id !== measureId) return;
  if (!r.ok) { w.trwa = false; w.blad = r.blad || "Nie udało się odczytać wyniku pomiaru."; odswiezWidok(); return; }
  w.dane = r.dane;
  w.blad = null;
  w.trwa = r.dane.trwa === true;
  if (w.trwa && number < DSK_MAX_POLLS) setTimeout(() => dskPoll(server, measureId, number + 1), DSK_POLL_MS);
  else if (w.trwa) { w.trwa = false; w.blad = "Pomiar trwa dłużej, niż się spodziewano. Spróbuj ponownie."; }
  if (!w.trwa) w.pobrano = Date.now();
  odswiezWidok();
}

async function dskMeasure(server, path) {
  const w = dskMeasureEntry(server);
  if (w.trwa) return;
  Object.assign(w, { trwa: true, blad: null, dane: null, id: null, sciezka: path });
  odswiezWidok();
  const r = await zapytaniePlikow("/api/zarzadzanie/odczyt", { serwer: server, odczyt: "pomiar-start", parametry: { sciezka: path } }, LIMIT_ZARZADZANIA_MS);
  if (!r.ok) { w.trwa = false; w.blad = r.blad || "Nie udało się uruchomić pomiaru."; odswiezWidok(); return; }
  w.id = r.dane.id;
  dskPoll(server, r.dane.id, 0);
}

function dskMeasureBlock(ctx, w) {
  if (ctx.blokada) return ctx.blokada;
  if (app.tryb !== "na-zywo") return "Pomiar jest dostępny, gdy strona ma połączenie z usługą diagnostyki.";
  return w.trwa ? "Pomiar już trwa." : null;
}

function dskMeasurePath(server, path) {
  formularzZarzadzania("pomiar|" + server, DSK_MEASURE_FORM).sciezka = path;
  const field = id("zarz-sciezka-pomiaru");
  if (field) field.value = path;
  dskMeasure(server, path);
}

function dskRemoveContext(server, x) {
  const size = bajty(x.rozmiar_b);
  return {
    serwer: server, akcja: "usun-katalog", cel: { sciezka: x.sciezka }, kicker: "Dyski", tytul: "Przenieść katalog do kosza?", przycisk: "Przenieś do kosza", tytulSukcesu: "Katalog jest w koszu", tytulBledu: "Nie przeniesiono katalogu",
    fakty: [["Serwer", server], ["Katalog", x.sciezka, "mono"], ["Rozmiar", size]],
    coSieStanie: ["Katalog razem z całą zawartością trafi do kosza serwera.", "Miejsce na dysku zwolni się dopiero po opróżnieniu kosza."],
    ryzyko: { poziom: "wysokie", powod: "W katalogu mogą być dane i konfiguracja używane przez działające programy." },
    cofniecie: "Tak, do czasu czyszczenia kosza: przywróć katalog w eksploratorze plików (Kosz).", ostrzezenia: [], dodatkowe: size ? ["Zmierzony rozmiar katalogu: " + size + "."] : [],
  };
}

function dskMeasureTable(ctx, w, d) {
  const total = Number.isFinite(d.razem_b) ? d.razem_b : null;
  const rows = tablica(d.wpisy).filter((x) => x && typeof x.sciezka === "string").map((x) => ({ id: areaToken(x.sciezka) + "-" + x.sciezka.length, name: x.sciezka, x, share: total > 0 ? (x.rozmiar_b / total) * 100 : null }));
  const key = areaKey(ctx, "dyski-pomiar");
  const block = dskMeasureBlock(ctx, w);
  return dataTable({
    key, label: "Największe podkatalogi katalogu " + d.sciezka, rows, rowLabel: (r) => r.name, select: true, emptyText: "W tym katalogu nie ma podkatalogów.", defaultSort: "-prozmiar",
    columns: [
      { id: "pkatalog", label: "Katalog", priority: 1, main: true, sortable: true, value: (r) => r.name, render: (r) => elementSciezki(ctx.nazwa, r.x.sciezka, { zwarty: true, etykieta: "zmierzony katalog", klucz: "pomiar" }) },
      { id: "prozmiar", label: "Rozmiar", priority: 1, sortable: true, numeric: true, value: (r) => r.x.rozmiar_b, render: (r) => bajty(r.x.rozmiar_b) },
      { id: "pudzial", label: "Udział", priority: 2, sortable: true, numeric: true, value: (r) => r.share, render: (r) => (Number.isFinite(r.share) ? procent(r.share, 1) : "—") },
    ],
    actions: (r) => ({
      main: { label: "Zmierz głębiej", icon: "strzalka", opis: OPISY.zarzadzanie.przyciski.zmierzGlebiej, onclick: () => { if (block) return; dskMeasurePath(ctx.nazwa, r.x.sciezka); }, attrs: { "aria-disabled": block ? "true" : null } },
      more: [
        { id: "dsk-open", label: "Otwórz w eksploratorze", href: adresPlikow(ctx.nazwa, r.x.sciezka), opis: OPISY.zarzadzanie.przyciski.otworzZmierzony },
        { id: "dsk-remove", label: "Usuń do kosza", danger: true, disabled: !!ctx.blokada, reason: ctx.blokada, opis: OPISY.zarzadzanie.przyciski.usunZmierzony, onclick: () => otworzOknoAkcji(dskRemoveContext(ctx.nazwa, r.x)) },
      ],
    }),
    bulk: (chosen) => [areaBulkButton({
      id: "usun-katalog", label: "Usuń do kosza", verb: "Przenieś do kosza", what: "katalogów", ctx, tableKey: key, danger: true, parallel: 1, title: (n) => "Przenieść do kosza: " + ilosc(n, "katalog", "katalogi", "katalogów") + "?", name: (r) => r.name,
      effects: ["Każdy katalog razem z zawartością trafi do kosza serwera.", "Miejsce na dysku zwolni się dopiero po opróżnieniu kosza."], risk: { level: "wysokie", reason: "W katalogach mogą być dane i konfiguracja używane przez działające programy." },
      reversible: { value: "partly", note: "Do czasu czyszczenia kosza: przywróć katalogi w eksploratorze plików (Kosz)." }, run: (r) => wykonajNaprawe(ctx.nazwa, "usun-katalog", { sciezka: r.x.sciezka }), doneText: (n) => "Przeniesiono do kosza: " + ilosc(n, "katalog", "katalogi", "katalogów"),
    }, chosen)],
  });
}

function dskMeasureSection(ctx, mounts) {
  const w = dskMeasureEntry(ctx.nazwa);
  const f = formularzZarzadzania("pomiar|" + ctx.nazwa, DSK_MEASURE_FORM);
  const path = f.sciezka.trim();
  let reason = dskMeasureBlock(ctx, w);
  if (!reason && !path.startsWith("/")) reason = "Podaj ścieżkę bezwzględną, np. /var/log.";
  const points = mounts.filter((m) => !m.wirtualny).map((m) => m.cel);
  const d = w.dane;
  if (d && !w.trwa && w.pobrano === 0 && w.sciezka && !dskMeasureBlock(ctx, w)) setTimeout(() => dskMeasure(ctx.nazwa, w.sciezka), 0);
  const up = d && d.sciezka !== "/" ? sciezkaRodzica(d.sciezka) : null;
  return section({ key: "dyski-pomiar", title: "Największe katalogi", subtitle: "Pomiar podkatalogów wskazanego katalogu (du, niski priorytet, do 90 sekund); wynik można otworzyć, zmierzyć głębiej albo przenieść do kosza." },
    h("form", { klasa: "management-form", novalidate: true, autocomplete: "off", klucz: "dyski|formularz-pomiaru", onsubmit: (e) => { e.preventDefault(); } },
      poleTekstowe({ klucz: "sciezka-pomiaru", etykieta: "Katalog", wartosc: f.sciezka, lista: "zarz-lista-punktow", maks: 400, opis: OPISY.zarzadzanie.pola.sciezkaPomiaru, zmiana: (v) => { f.sciezka = v; odswiezWidok(); } }),
      h("datalist", { id: "zarz-lista-punktow", klucz: "dyski|punkty" }, points.map((p) => h("option", { value: p, klucz: "dyski|punkt|" + p }))),
      przyciskAkcji({
        klucz: "dyski|zmierz", tekst: w.trwa ? "Mierzę…" : "Zmierz katalog", maly: false, wariant: "przycisk-obrys", dostepna: !reason, powodBlokady: reason,
        etykietaDostepna: "Zmierz podkatalogi katalogu " + path + " na serwerze " + ctx.nazwa, opis: reason ? "Niedostępne: " + reason : OPISY.zarzadzanie.przyciski.zmierzKatalog, dziala: () => dskMeasure(ctx.nazwa, path),
      })),
    w.blad ? komunikat("uwaga", w.blad) : null,
    w.trwa ? h("p", { klasa: "loading", rola: "status", klucz: "dyski|pomiar|trwa" }, h("span", { klasa: "loading-kolko" }), "Mierzę katalog " + tekstLub(w.sciezka, path) + " (do 90 sekund)…") : null,
    d && !w.trwa ? [
      d.przerwany ? komunikat("uwaga", "Pomiar przerwano po przekroczeniu limitu czasu, więc wynik jest niepełny.") : null,
      h("p", { klasa: "przyciszone", klucz: "dyski|pomiar|razem" }, "Katalog " + d.sciezka + " zajmuje " + (bajty(d.razem_b) || "—") + (Number.isFinite(d.bezposrednio_b) ? ", z czego " + bajty(d.bezposrednio_b) + " to pliki leżące bezpośrednio w nim" : "") + ". Pomiar z " + (dataGodzina(d.pobrano) || "—") + "."),
      h("div", { klasa: "button-grupa tabela-grupa-akcji dyski-pomiar-nawigacja", klucz: "dyski|pomiar|nawigacja" },
        up ? przyciskAkcji({ klucz: "dyski|pomiar|wyzej", tekst: "Wyżej: " + up, maly: true, dostepna: !dskMeasureBlock(ctx, w), powodBlokady: dskMeasureBlock(ctx, w), etykietaDostepna: "Zmierz katalog nadrzędny " + up, opis: OPISY.zarzadzanie.przyciski.zmierzWyzej, dziala: () => dskMeasurePath(ctx.nazwa, up) }) : null,
        h("a", { klasa: "button tabela-przycisk button-obrys button-maly", href: adresPlikow(ctx.nazwa, d.sciezka), klucz: "dyski|pomiar|otworz", opis: OPISY.zarzadzanie.przyciski.otworzZmierzony, "aria-label": "Otwórz katalog " + d.sciezka + " w eksploratorze" }, "Otwórz ten katalog")),
      dskMeasureTable(ctx, w, d),
    ] : null);
}

/* ---------- Macierze RAID i zdrowie dysków (dane ze stanu serwera) ---------- */
function dskRaidState(m) {
  if (m.stan !== "active") return { poziom: "krytyczne", tekst: "Nieaktywna", opis: "Macierz nie jest uruchomiona, więc dane na niej są niedostępne." };
  if (m.zdegradowana) return { poziom: "krytyczne", tekst: "Zdegradowana", opis: "Macierz działa bez jednego z dysków. Uszkodzenie kolejnego dysku może zniszczyć dane." };
  if (m.uszkodzone) return { poziom: "krytyczne", tekst: "Uszkodzony dysk", opis: "System oznaczył dysk macierzy jako uszkodzony." };
  if (m.ocena === "uwaga") return { poziom: "uwaga", tekst: m.operacja === "reshape" ? "Przebudowa" : "Synchronizacja", opis: "Dyski macierzy są właśnie synchronizowane. Macierz działa w tym czasie normalnie." };
  return { poziom: "ok", tekst: "Sprawna", opis: "Wszystkie dyski macierzy działają." };
}

function dskRaidWork(m) {
  const parts = [];
  if (Number.isFinite(m.oczekiwane) && Number.isFinite(m.dzialajace)) parts.push("działa " + m.dzialajace + " z " + ilosc(m.oczekiwane, "dysku", "dysków", "dysków"));
  else parts.push(ilosc(tablica(m.czlonkowie).length, "dysk", "dyski", "dysków"));
  if (m.operacja && Number.isFinite(m.postep_proc)) parts.push(DSK_RAID_OPS[m.operacja] + " " + procent(m.postep_proc, 1) + (Number.isFinite(m.pozostalo_min) ? ", do końca ok. " + wiek(m.pozostalo_min * 60) : ""));
  return parts.join(" · ");
}

function dskRaidTable(ctx, list) {
  const rows = list.filter((m) => m && typeof m.nazwa === "string").map((m) => { const state = dskRaidState(m); return { id: "raid-" + areaToken(m.nazwa), name: m.nazwa, m, state, rank: areaRank(state.poziom) }; });
  return dataTable({
    key: areaKey(ctx, "dyski-macierze"), label: "Macierze RAID serwera " + ctx.nazwa, rows, rowLabel: (r) => r.name, emptyText: "Ten serwer nie ma macierzy RAID.", defaultSort: "rstan",
    columns: [
      { id: "rmacierz", label: "Macierz", priority: 1, main: true, sortable: true, value: (r) => r.name, render: (r) => [h("span", { klasa: "table-nazwa-wiersza mono table-mono" }, r.name), h("span", { klasa: "table-druga-linia" }, (DSK_RAID_NAMES[r.m.poziom] || "bez poziomu") + (r.m.bez_nadmiarowosci ? " · bez nadmiarowości" : ""))] },
      { id: "rstan", label: "Stan", priority: 1, sortable: true, value: (r) => r.rank, render: (r) => [plakietka(r.state.poziom, r.state.tekst, r.state.opis), h("span", { klasa: "table-pod-wartoscia" }, dskRaidWork(r.m))] },
      { id: "rrozmiar", label: "Rozmiar", priority: 2, numeric: true, value: (r) => r.m.rozmiar_b, render: (r) => bajty(r.m.rozmiar_b) || "—" },
      { id: "rdyski", label: "Dyski", priority: 3, value: (r) => "", render: (r) => h("span", { klasa: "dyski-zdrowie-lista" }, tablica(r.m.czlonkowie).map((c) => h("span", { klasa: "mono table-mono", klucz: "macierz|" + r.name + "|" + c.urzadzenie }, c.urzadzenie, c.uszkodzony || c.zapasowy ? [" ", h("span", { klasa: "dyski-zdrowie-znacznik" }, c.uszkodzony ? "(uszkodzony)" : "(zapasowy)")] : null))) },
    ],
  });
}

function dskDiskState(d) {
  if (d.dostepny !== false) return DSK_DISK_RATINGS[d.stan] || DSK_DISK_RATINGS.ok;
  const rating = DSK_DISK_RATINGS[d.stan];
  if (!rating) return { poziom: "neutralna", tekst: "Nie odczytano", opis: tekstLub(d.powod, "Stan tego dysku nie został odczytany.") };
  const when = dataGodzina(d.ocena_z);
  return Object.assign({}, rating, { opis: tekstLub(d.powod, "Dysk nie został odczytany.") + " " + rating.opis, stare: when ? "Ocena z poprzedniego odczytu (" + when + ")" : "Ocena z poprzedniego odczytu" });
}

function dskPhysicalTable(ctx, list) {
  const rows = list.filter((d) => d && typeof d.urzadzenie === "string").map((d) => { const state = dskDiskState(d); return { id: "fiz-" + areaToken(d.urzadzenie), name: d.urzadzenie, d, state, rank: areaRank(state.poziom) }; });
  return dataTable({
    key: areaKey(ctx, "dyski-fizyczne"), label: "Zdrowie dysków serwera " + ctx.nazwa, rows, rowLabel: (r) => r.name, emptyText: "Nie znaleziono dysków do odczytu.", defaultSort: "fstan",
    columns: [
      { id: "fdysk", label: "Dysk", priority: 1, main: true, sortable: true, value: (r) => r.name, render: (r) => [h("span", { klasa: "table-nazwa-wiersza mono table-mono" }, r.name), r.d.model ? h("span", { klasa: "table-druga-linia" }, r.d.model) : null] },
      { id: "fstan", label: "Stan", priority: 1, sortable: true, value: (r) => r.rank, render: (r) => [plakietka(r.state.poziom, r.state.tekst, r.state.opis), r.state.stare ? h("span", { klasa: "table-pod-wartoscia" }, r.state.stare) : null, tablica(r.d.powody).length ? h("ul", { klasa: "dyski-zdrowie-powody" }, r.d.powody.map((p, i) => h("li", { klucz: "powod|" + r.name + "|" + i }, p))) : null] },
      { id: "fzuzycie", label: "Zużycie", priority: 2, sortable: true, numeric: true, value: (r) => r.d.zuzycie_proc, render: (r) => (Number.isFinite(r.d.zuzycie_proc) ? procent(r.d.zuzycie_proc, 0) : "—") },
      { id: "ftemp", label: "Temperatura", priority: 2, sortable: true, numeric: true, value: (r) => r.d.temperatura_c, render: (r) => (Number.isFinite(r.d.temperatura_c) ? r.d.temperatura_c + " °C" : "—") },
      { id: "fbledy", label: "Błędy nośnika", priority: 3, sortable: true, numeric: true, value: (r) => r.d.bledy_nosnika, render: (r) => (Number.isFinite(r.d.bledy_nosnika) ? String(r.d.bledy_nosnika) : "—") },
      { id: "fpraca", label: "Czas pracy", priority: 4, sortable: true, numeric: true, value: (r) => r.d.godziny_pracy, render: (r) => (Number.isFinite(r.d.godziny_pracy) ? wiek(r.d.godziny_pracy * 3600) : "—") },
    ],
  });
}

function dskHealthSection(ctx) {
  const z = sekcjaZdrowiaDyskow(ctx.st);
  const frame = { key: "dyski-zdrowie", title: "Macierze i dyski", subtitle: "Stan macierzy RAID i zdrowie dysków. Tylko odczyt: strona niczego tu nie zmienia.", collapsible: true, collapsed: true };
  if (!z) return section(frame, pustyKomunikat("Ten serwer nie przysłał jeszcze stanu macierzy i dysków.", "info"));
  const raid = z.macierze && typeof z.macierze === "object" ? z.macierze : { dostepne: false, lista: [] };
  const disks = z.dyski && typeof z.dyski === "object" ? z.dyski : { dostepne: false, lista: [] };
  const noRedundancy = tablica(raid.lista).filter((m) => m && m.bez_nadmiarowosci).map((m) => m.nazwa);
  return section(frame,
    noRedundancy.length ? komunikat("info", "Macierze " + noRedundancy.join(", ") + " to RAID 0 bez nadmiarowości: uszkodzenie któregokolwiek dysku niszczy ich dane. Dlatego warto pilnować zdrowia dysków. Kopia zapasowa serwera jest jedynym zabezpieczeniem tych danych.") : null,
    raid.dostepne === false ? niedostepna(raid) : h("div", { klucz: "dyski-zdrowie|macierze" }, dskRaidTable(ctx, tablica(raid.lista))),
    disks.dostepne === false ? niedostepna(disks) : [
      disks.powod ? komunikat("info", disks.powod) : null,
      h("div", { klucz: "dyski-zdrowie|dyski" }, dskPhysicalTable(ctx, tablica(disks.lista))),
      disks.odczytano ? h("p", { klasa: "przyciszone", klucz: "dyski-zdrowie|odczytano" }, "Stan dysków odczytano " + (dataGodzina(disks.odczytano) || "przed chwilą") + " i odświeża się co kilka minut.") : null,
    ]);
}

export function trescDyskowWidok(ctx) {
  const pr = progi();
  const list = dyskiPosortowane(ctx.st);
  const rows = list.map((d) => dskRow(ctx, d));
  const key = areaKey(ctx, "dyski");
  const resource = areaResource(ctx, rows, null);
  const first = list[0];
  const inodes = list.reduce((a, d) => (Number.isFinite(d.inody_proc) && (a === null || d.inody_proc > a.inody_proc) ? d : a), null);
  const raid = (() => {
    const z = sekcjaZdrowiaDyskow(ctx.st);
    const l = z && z.macierze && z.macierze.dostepne !== false ? tablica(z.macierze.lista) : [];
    if (!l.length) return null;
    const bad = l.filter((m) => m.ocena === "krytyczne").length;
    const warn = l.filter((m) => m.ocena === "uwaga").length;
    return { id: "macierze", label: "Macierze RAID", value: l.length, hint: bad ? ilosc(bad, "macierz w złym stanie", "macierze w złym stanie", "macierzy w złym stanie") : (warn ? "trwa synchronizacja" : "wszystkie sprawne"), state: bad ? { level: "krytyczne", text: "Wymaga reakcji" } : (warn ? { level: "uwaga", text: "Synchronizacja" } : null) };
  })();
  const columns = [
    { id: "dysk", label: "Dysk", priority: 1, sortable: true, main: true, value: (r) => r.name, render: (r) => elementSciezki(ctx.nazwa, r.d.punkt, { zwarty: true, etykieta: "punkt montowania", klucz: "dyski" }) },
    { id: "zajete", label: "Zajęte", priority: 1, sortable: true, numeric: true, value: (r) => r.d.uzycie_proc, render: (r) => [h("strong", null, procent(r.d.uzycie_proc) || "—"), r.levelUse === "ok" ? null : [" ", dskLevelBadge(r.levelUse)]] },
    { id: "wolne", label: "Wolne", priority: 2, sortable: true, numeric: true, value: (r) => r.d.wolne_b, render: (r) => [bajty(r.d.wolne_b) || "—", h("span", { klasa: "table-pod-wartoscia" }, "z " + (bajty(r.d.razem_b) || "—"))] },
    { id: "pliki", label: "Limit plików", priority: 2, sortable: true, numeric: true, value: (r) => r.d.inody_proc, render: (r) => [procent(r.d.inody_proc) || "—", r.levelInodes === "ok" ? null : [" ", dskLevelBadge(r.levelInodes)]] },
    { id: "urzadzenie", label: "Urządzenie", priority: 3, sortable: true, value: (r) => r.d.urzadzenie, render: (r) => h("span", { klasa: "mono table-mono" }, tekstLub(r.d.urzadzenie, "—")) },
    { id: "system", label: "System plików", priority: 4, sortable: true, value: (r) => r.d.system_plikow, render: (r) => tekstLub(r.d.system_plikow, "—") },
  ];
  const dimensions = [
    { id: "stan", label: "Stan", value: (r) => areaToken(ETYKIETY_OCENY_OBSZARU[r.level]), options: areaStateOptions(rows, (r) => r.level, (r) => ETYKIETY_OCENY_OBSZARU[r.level]) },
    { id: "system", label: "System plików", value: (r) => areaToken(r.d.system_plikow || "brak"), options: areaOptions(rows, (r) => r.d.system_plikow || "brak", (v) => (v === "brak" ? "Nieznany" : v)) },
  ];
  const listNode = () => areaList({
    key, ctx, items: rows, label: "Dyski serwera " + ctx.nazwa, defaultSort: "zajete", columns, dimensions, emptyText: "Brak danych o dyskach.", step: 20,
    order: (a, b) => a.rank - b.rank || liczbaLub(b.d.uzycie_proc, -1) - liczbaLub(a.d.uzycie_proc, -1), text: (r) => r.name + " " + (r.d.urzadzenie || "") + " " + (r.d.system_plikow || ""), rowLabel: (r) => r.name, select: false,
    expand: areaExpand("szczegóły dysku", (r) => dskDetails(ctx, r), 200),
  });
  const trash = ctx.st.kosz && typeof ctx.st.kosz.dysk === "string" ? list.find((d) => d.punkt === ctx.st.kosz.dysk) : null;
  const trashLink = trash && ctx.st.kosz.dostepne !== false && Number.isFinite(ctx.st.kosz.rozmiar_b)
    ? linkStrzalka(["Kosz zajmuje ", h("span", { klasa: "link-strzalka-bez-wersalikow" }, bajty(ctx.st.kosz.rozmiar_b)), " na dysku ", h("span", { klasa: "link-strzalka-bez-wersalikow" }, trash.punkt)], adresObszaru(ctx.nazwa, "kosz"), "link-kosz") : null;
  const mounts = (() => { const w = wpisZarzadzania(ctx.nazwa + "|montowania"); return w.dane ? tablica(w.dane.montowania).filter((m) => m && typeof m.cel === "string") : []; })();
  const worst = rows.reduce((a, r) => gorszy(a, r.level), null) || "ok";
  return {
    statystyki: [],
    tresc: [
      notatkaNapraw(ctx),
      areaSummary("dyski", [
        { id: "najplniejszy", label: "Najpełniejszy dysk", value: first ? (procent(first.uzycie_proc, 0) || "—") + " " + tekstLub(first.punkt, "") : null, hint: OPISY.kolumny.dyski.zajete, state: first && (stopien(first.uzycie_proc, pr.dysk_proc) || "ok") !== "ok" ? { level: stopien(first.uzycie_proc, pr.dysk_proc), text: ETYKIETY_OCENY_OBSZARU[stopien(first.uzycie_proc, pr.dysk_proc)] } : null },
        { id: "wolne", label: "Wolne na nim", value: first ? (bajty(first.wolne_b) || "—") + " z " + (bajty(first.razem_b) || "—") : null, hint: OPISY.kolumny.dyski.wolne },
        { id: "dyskow", label: "Dysków", value: list.length },
        { id: "inody", label: "Limit plików najwyżej", value: inodes ? liczba(inodes.inody_proc, 0) + "% " + tekstLub(inodes.punkt, "") : null, hint: OPISY.kolumny.dyski.pliki },
        raid,
      ].filter(Boolean), "Stan dysków", first ? "najpełniejszy " + tekstLub(first.punkt, "—") + " " + (procent(first.uzycie_proc, 0) || "—") + " · " + ilosc(list.length, "dysk", "dyski", "dysków") + (worst === "ok" ? "" : " · " + ETYKIETY_OCENY_OBSZARU[worst].toLowerCase()) : "brak danych"),
      areaSection({ key: "dyski", title: "Dyski", subtitle: "Najpierw najpełniejsze dyski. Nazwa prowadzi do eksploratora plików." }, resource, { what: "listę dysków", emptyWhat: "dysków", height: 160 }, listNode),
      trashLink,
      dskHealthSection(ctx),
      ...dskMountSections(ctx),
      dskMeasureSection(ctx, mounts),
    ],
  };
}
