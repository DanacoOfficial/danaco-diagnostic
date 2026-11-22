// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { ilosc, liczba, tekstLub, wiekOd } from "../../common/formatting.js";
import { adresMiejscaConfig } from "../../common/routes.js";
import { ETYKIETY_KATEGORII, STATUSY_ZGODNOSCI, binarkaWiersza, kluczWiersza, liczbyStatusow, opisBinarki, opisPrzechwytywania, serweryRaportu, sortujMiejsca } from "../../common/config-model.js";
import { czasZWiekiem, plakietkaStatusu } from "../../common/elements-config.js";
import { dataTable } from "../data-table/data-table.js";
import { factList } from "../fact-list/fact-list.js";
import { filterList } from "../filter-list/filter-list.js";
import { komunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { section } from "../section/section.js";

/* ---------- Karta „Uruchomienia”: wychwytywanie uruchomień (data-table), uruchomienia według miejsc (filter-list + data-table z wierszem rozwijanym ocenionego uruchomienia) ---------- */
function drugaLiniaUrz(tekst) {
  return tekst ? h("span", { klasa: "przyciszone k-maly config-uruchomienia-druga" }, tekst) : null;
}

function wierszeOgraniczone(raport, serwery) {
  return serwery.filter((s) => raport.serwery[s] && !["zdarzenia+skan"].includes((raport.przechwytywanie[s] || {}).tryb));
}

function wierszPrzechwytywania(raport, serwer) {
  const wpis = raport.serwery[serwer];
  return { id: serwer, serwer, wpis, p: raport.przechwytywanie[serwer], tryb: wpis ? opisPrzechwytywania(raport.przechwytywanie[serwer]) : null, powod: (raport.niedostepne || {})[serwer] };
}

function sekcjaPrzechwytywania(raport) {
  const serwery = serweryRaportu(raport);
  const ograniczone = wierszeOgraniczone(raport, serwery);
  return section({ key: "config-przechwytywanie", title: "Wychwytywanie uruchomień", subtitle: "Każde uruchomienie Claude na serwerze trafia do dziennika niezależnie od rejestru miejsc, także sesje właściciela i procesy trwające kilka sekund." },
    ograniczone.length ? komunikat("uwaga", "Wychwytywanie działa w ograniczonym trybie na: " + ograniczone.join(", ") + ". Krótkie uruchomienia mogą nie trafić do dziennika.", null) : null,
    dataTable({
      key: "config-przechwytywanie", label: "Wychwytywanie uruchomień na serwerach", rows: serwery.map((s) => wierszPrzechwytywania(raport, s)), rowLabel: (w) => "Serwer " + w.serwer, emptyText: "Raport nie zawiera żadnego serwera.",
      columns: [
        { id: "serwer", label: "Serwer", priority: 1, main: true, value: (w) => w.serwer },
        { id: "tryb", label: "Tryb", priority: 1, value: (w) => (w.tryb ? w.tryb.tekst : "Brak raportu"), render: (w) => (w.tryb ? plakietka(w.tryb.poziom, w.tryb.tekst, w.tryb.opis) : plakietka("neutralna", "Brak raportu", w.powod || "Serwer nie przekazał raportu.")) },
        { id: "razem", label: "W oknie", priority: 1, numeric: true, value: (w) => (w.wpis ? (w.wpis.uruchomienia || {}).razem : null),
          render: (w) => (w.wpis ? [liczba((w.wpis.uruchomienia || {}).razem, 0), h("br", null), drugaLiniaUrz((w.wpis.uruchomienia || {}).ograniczone ? "najnowsze, dziennik obcięty" : "z " + ((w.wpis.uruchomienia || {}).okno_dni || 30) + " dni"),
            w.p && w.p.odrzucone_przez_limit > 0 ? [h("br", null), drugaLiniaUrz("nie zapisano: " + liczba(w.p.odrzucone_przez_limit, 0))] : null] : null) },
        { id: "doba", label: "Doba", priority: 1, numeric: true, value: (w) => (w.wpis ? (w.wpis.uruchomienia || {}).doba : null), render: (w) => (w.wpis ? liczba((w.wpis.uruchomienia || {}).doba, 0) : null) },
        { id: "trwajace", label: "Trwają", priority: 1, numeric: true, value: (w) => (w.wpis ? (w.wpis.uruchomienia || {}).trwajace : null), render: (w) => (w.wpis ? liczba((w.wpis.uruchomienia || {}).trwajace, 0) : null) },
        { id: "nieodczytane", label: "Nieodczytane", priority: 2, numeric: true, value: (w) => (w.p ? w.p.nieodczytane_zdarzenia : null), render: (w) => (w.p ? liczba(w.p.nieodczytane_zdarzenia, 0) : null) },
        { id: "zebrano", label: "Zebrano", priority: 3, value: (w) => (w.wpis ? w.wpis.zebrano : ""), render: (w) => (w.wpis && wiekOd(w.wpis.zebrano) ? wiekOd(w.wpis.zebrano) + " temu" : null) },
      ],
    }));
}

function komorkaMiejsca(m) {
  const nazwa = m.miejsce ? h("a", { klasa: "config-uruchomienia-link", href: adresMiejscaConfig(m.miejsce) }, m.funkcja) : h("span", null, m.funkcja);
  return [nazwa, h("br", null), drugaLiniaUrz(m.miejsce || ETYKIETY_KATEGORII[m.rodzaj] || m.rodzaj)];
}

function faktyOcenionegoUruchomienia(m) {
  const z = m.zgodnosc || {};
  const u = z.ocenione_uruchomienie;
  if (!u) return h("p", { klasa: "przyciszone" }, "Brak szczegółów uruchomienia.");
  const bin = opisBinarki(u.binarka);
  return [
    (z.powody || []).length ? h("ul", { klasa: "config-launches-powody" }, z.powody.map((p, i) => h("li", { klucz: "powod|" + i }, p))) : null,
    factList({ key: "uruchomienie-" + kluczWiersza(m), label: "Ostatnie ocenione uruchomienie", items: [
      { id: "start", label: "Początek", value: czasZWiekiem(u.start) }, { id: "koniec", label: "Koniec", value: u.koniec ? czasZWiekiem(u.koniec) : "trwa" }, { id: "pid", label: "Numer procesu", value: u.pid === undefined ? null : String(u.pid) },
      { id: "kategoria", label: "Kategoria", value: ETYKIETY_KATEGORII[u.kategoria] || u.kategoria }, { id: "tryb", label: "Tryb", value: u.tryb }, { id: "model", label: "Model", value: u.model }, { id: "wysilek", label: "Wysiłek", value: u.wysilek },
      { id: "binarka", label: "Binarka", value: bin ? bin.rodzaj + (bin.wersja ? " " + bin.wersja : "") + " (" + tekstLub(u.binarka.sciezka, "—") + ")" : null }, { id: "projekt", label: "Projekt", value: u.projekt }, { id: "jednostka", label: "Jednostka", value: u.jednostka },
      { id: "katalog", label: "Katalog roboczy", value: u.katalog_roboczy, mono: true }, { id: "polecenie", label: "Polecenie", value: u.polecenie, mono: true },
      { id: "liczba", label: "Liczba uruchomień", value: ilosc(m.uruchomienia.razem, "uruchomienie", "uruchomienia", "uruchomień") },
    ] }),
  ];
}

function sekcjaListy(raport) {
  const wszystkie = sortujMiejsca(raport.miejsca || []).map((m) => Object.assign({}, m, { miejsce: m.id, id: kluczWiersza(m).replace(/[^A-Za-z0-9_.:@/+-]/g, "_"), status: (m.zgodnosc || {}).status || "nieoceniane", wRejestrze: m.id ? "tak" : "nie" }));
  const liczby = liczbyStatusow(raport.miejsca || []);
  const serwery = serweryRaportu(raport);
  const konta = [...new Set(wszystkie.map((m) => m.konto).filter(Boolean))].sort((a, b) => String(a).localeCompare(String(b), "pl"));
  const wymiary = [{ id: "zgodnosc", label: "Zgodność uruchomień", value: (m) => m.status, options: Object.keys(STATUSY_ZGODNOSCI).filter((s) => liczby[s]).map((value) => ({ value, label: STATUSY_ZGODNOSCI[value].tekst })) }];
  if (serwery.length > 1) wymiary.push({ id: "serwer", label: "Serwer", value: (m) => m.serwer, options: serwery.map((value) => ({ value, label: value })) });
  if (konta.length > 1) wymiary.push({ id: "konto", label: "Konto", value: (m) => m.konto, options: konta.map((value) => ({ value, label: value })) });
  wymiary.push({ id: "rejestr", label: "Rejestr", value: (m) => m.wRejestrze, options: [{ value: "tak", label: "W rejestrze" }, { value: "nie", label: "Poza rejestrem" }] });
  return section({ key: "config-uruchomienia", title: "Uruchomienia według miejsc", subtitle: "Uruchomienia z ostatnich " + (((raport.serwery[serwery[0]] || {}).uruchomienia || {}).okno_dni || 30) + " dni, zebrane w grupy: miejsce z rejestru albo ten sam proces, konto i jednostka." },
    filterList({
      key: "config-uruchomienia", items: wszystkie, label: "Filtry uruchomień", step: 15, text: (m) => [m.funkcja, m.miejsce, m.konto, m.serwer, m.model, m.projekt].join(" "), dimensions: wymiary,
      emptyText: wszystkie.length ? "Żadna pozycja nie pasuje do filtra." : "W okresie przechwytywania nie było żadnego uruchomienia Claude.",
      render: (widoczne) => dataTable({
        key: "config-uruchomienia-tabela", label: "Uruchomienia według miejsc", rows: widoczne, rowLabel: (m) => m.funkcja + " na " + m.serwer, emptyText: "Brak uruchomień.",
        columns: [
          { id: "miejsce", label: "Miejsce", priority: 1, main: true, sortable: true, value: (m) => m.funkcja, render: komorkaMiejsca },
          { id: "serwer", label: "Serwer i konto", priority: 2, sortable: true, value: (m) => m.serwer, render: (m) => [m.serwer, h("br", null), drugaLiniaUrz(m.konto)] },
          { id: "binarka", label: "Binarka", priority: 3, value: (m) => binarkaWiersza(m).rodzaj || "", render: (m) => { const b = binarkaWiersza(m); return b.rodzaj ? [b.rodzaj, h("br", null), drugaLiniaUrz(b.wersja)] : null; } },
          { id: "model", label: "Model", priority: 3, sortable: true, value: (m) => m.model || "", render: (m) => (m.model ? [m.model, h("br", null), drugaLiniaUrz(m.wysilek ? "wysiłek: " + m.wysilek : null)] : null) },
          { id: "ostatnie", label: "Ostatnie użycie", priority: 2, sortable: true, value: (m) => m.ostatnie_uzycie || "", render: (m) => (m.ostatnie_uzycie ? wiekOd(m.ostatnie_uzycie) + " temu" : null) },
          { id: "uruchomienia", label: "Uruchomienia", priority: 1, sortable: true, numeric: true, value: (m) => m.uruchomienia.razem, render: (m) => [liczba(m.uruchomienia.razem, 0), h("br", null), drugaLiniaUrz(m.uruchomienia.doba + " w dobie" + (m.uruchomienia.trwajace ? ", " + m.uruchomienia.trwajace + " trwa" : ""))] },
          { id: "status", label: "Zgodność", priority: 1, sortable: true, value: (m) => m.status, render: (m) => plakietkaStatusu((m.zgodnosc || {}).status) },
        ],
        expand: { what: "szczegóły uruchomienia", height: 120, load: (m) => Promise.resolve(m.id), render: (m) => faktyOcenionegoUruchomienia(m) },
      }),
    }));
}

export function trescUruchomien(raport) {
  return [sekcjaPrzechwytywania(raport), sekcjaListy(raport)];
}
