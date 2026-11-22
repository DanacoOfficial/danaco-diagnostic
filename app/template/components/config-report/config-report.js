// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { dataGodzina, ilosc, liczba, ms, odniesienie, tablica, wiekOd } from "../../common/formatting.js";
import { adresDanacoConfig, adresMiejscaConfig } from "../../common/routes.js";
import { ETYKIETY_KATEGORII, STATUSY_ZGODNOSCI, binarkaWiersza, kluczWiersza, liczbyStatusow, serweryRaportu, sortujMiejsca } from "../../common/config-model.js";
import { czasZWiekiem, plakietkaStatusu } from "../../common/elements-config.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { plakietka } from "../badge/badge.js";
import { section } from "../section/section.js";

/* ---------- Karta „Raport”: miejsca i ich zgodność (filter-list + data-table), konta Claude i wersje Code CLI (data-table) ---------- */
function drugaLiniaRap(tekst) {
  return tekst ? h("span", { klasa: "przyciszone k-maly" }, tekst) : null;
}

function sekcjeMiejsca(m) {
  const sekcje = Object.entries(m.sekcje || {});
  if (!sekcje.length) return null;
  return sekcje.filter(([, s]) => s.wypelniona).length + " z " + sekcje.length;
}

function binarkaRaportu(m) {
  const bin = binarkaWiersza(m);
  if (!bin.rodzaj) return null;
  const b = m.binarka || {};
  const druga = m.zrodlo === "rejestr" && b.wersja_przypieta && b.wersja_zlozona && b.wersja_przypieta !== b.wersja_zlozona ? "przypięta " + b.wersja_przypieta + ", złożona z " + b.wersja_zlozona : bin.wersja;
  return [bin.rodzaj, h("br", null), drugaLiniaRap(druga)];
}

function sekcjaMiejsc(raport) {
  const wszystkie = sortujMiejsca(raport.miejsca || []).map((m) => Object.assign({}, m, { miejsce: m.id, id: kluczWiersza(m).replace(/[^A-Za-z0-9_.:@/+-]/g, "_"), status: (m.zgodnosc || {}).status || "nieoceniane" }));
  const liczby = liczbyStatusow(raport.miejsca || []);
  const serwery = serweryRaportu(raport);
  const wymiary = [{ id: "zgodnosc", label: "Zgodność miejsc", value: (m) => m.status, options: Object.keys(STATUSY_ZGODNOSCI).filter((s) => liczby[s]).map((value) => ({ value, label: STATUSY_ZGODNOSCI[value].tekst })) }];
  if (serwery.length > 1) wymiary.push({ id: "serwer", label: "Serwer", value: (m) => m.serwer, options: serwery.map((value) => ({ value, label: value })) });
  return section({ key: "config-raport-miejsca", title: "Miejsca i ich zgodność", subtitle: "Nazwa miejsca prowadzi do porównania piętnastu elementów profilu z faktycznym uruchomieniem, z powodem przy każdym." },
    filterList({
      key: "config-raport", items: wszystkie, label: "Filtry miejsc", step: 10, text: (m) => [m.funkcja, m.miejsce, m.konto, m.serwer, m.model].join(" "), dimensions: wymiary,
      emptyText: wszystkie.length ? "Żadna pozycja nie pasuje do filtra." : "Rejestr miejsc jest pusty.",
      render: (widoczne) => dataTable({
        key: "config-raport-tabela", label: "Raport miejsc Code CLI", rows: widoczne, rowLabel: (m) => m.funkcja + " na " + m.serwer, emptyText: "Rejestr miejsc jest pusty.",
        columns: [
          { id: "miejsce", label: "Miejsce", priority: 1, main: true, sortable: true, value: (m) => m.funkcja,
            render: (m) => [m.miejsce ? h("a", { href: adresMiejscaConfig(m.miejsce) }, m.funkcja) : h("span", null, m.funkcja), h("br", null), drugaLiniaRap(m.miejsce || ETYKIETY_KATEGORII[m.rodzaj] || m.rodzaj)] },
          { id: "serwer", label: "Serwer i konto", priority: 2, sortable: true, value: (m) => m.serwer, render: (m) => [m.serwer, h("br", null), drugaLiniaRap(m.konto)] },
          { id: "binarka", label: "Binarka", priority: 3, value: (m) => binarkaWiersza(m).rodzaj || "", render: binarkaRaportu },
          { id: "model", label: "Model", priority: 2, sortable: true, value: (m) => m.model || "", render: (m) => (m.model ? [m.model, h("br", null), drugaLiniaRap(m.wysilek ? "wysiłek: " + m.wysilek : null)] : null) },
          { id: "konta", label: "Konta Claude", priority: 3, value: (m) => tablica(m.konta_claude).join(" › "), render: (m) => (tablica(m.konta_claude).length ? tablica(m.konta_claude).join(" › ") : null) },
          { id: "tresc", label: "Treść", priority: 4, value: (m) => sekcjeMiejsca(m) || "", render: sekcjeMiejsca },
          { id: "ostatnie", label: "Ostatnie użycie", priority: 3, sortable: true, value: (m) => m.ostatnie_uzycie || "", render: (m) => (m.ostatnie_uzycie ? wiekOd(m.ostatnie_uzycie) + " temu" : null) },
          { id: "uruchomienia", label: "Uruchomienia", priority: 2, sortable: true, numeric: true, value: (m) => m.uruchomienia.razem, render: (m) => [liczba(m.uruchomienia.razem, 0), h("br", null), drugaLiniaRap(m.uruchomienia.doba + " w dobie")] },
          { id: "status", label: "Zgodność", priority: 1, sortable: true, value: (m) => m.status, render: (m) => plakietkaStatusu((m.zgodnosc || {}).status) },
        ],
      }),
    }));
}

function opisOdpoczynku(konto) {
  const doKiedy = ms(konto.odpoczywa_do);
  if (doKiedy !== null && doKiedy > odniesienie()) return plakietka("uwaga", "Odpoczywa do " + dataGodzina(konto.odpoczywa_do), "Konto osiągnęło limit i nie jest używane, dopóki nie minie ten czas.");
  return plakietka("ok", "Dostępne", "Konto nie ma aktywnego limitu.");
}

const RODZAJE_LIMITU = { five_hour: "okno 5 godzin", seven_day: "okno tygodniowe" };

/* Limit konta z asystenta to obiekt (rodzaj okna, status, zużycie w procentach), a nie tekst: wypisany wprost dałby „[object Object]”. */
function opisLimitu(limit) {
  if (!limit || typeof limit !== "object") return limit ? String(limit) : null;
  const okno = RODZAJE_LIMITU[limit.rodzaj] || (limit.rodzaj ? String(limit.rodzaj) : "limit");
  const zuzycie = Number.isFinite(limit.uzycie_proc) ? limit.uzycie_proc + "% zużycia" : (limit.status ? String(limit.status) : null);
  return zuzycie ? okno + ": " + zuzycie : okno;
}

function sekcjaKont(raport) {
  const konta = tablica(raport.konta_claude).map((k) => Object.assign({ id: k.nazwa }, k));
  return section({ key: "config-konta-claude", title: "Konta Claude właściciela", collapsible: true, collapsed: true, subtitle: "Rotacja konta płatnika: uruchomienie przechodzi na następne konto, gdy poprzednie osiągnie limit." },
    dataTable({
      key: "config-konta", label: "Konta Claude w rotacji", rows: konta, rowLabel: (k) => "Konto " + k.nazwa, emptyText: "Strona nie zna żadnego konta Claude w rotacji.",
      columns: [{ id: "konto", label: "Konto", priority: 1, main: true, value: (k) => k.nazwa }, { id: "stan", label: "Stan", priority: 1, value: (k) => k.odpoczywa_do || "", render: opisOdpoczynku }, { id: "limit", label: "Limit", priority: 2, value: (k) => opisLimitu(k.limit) || "", render: (k) => opisLimitu(k.limit) }],
    }));
}

function sekcjaWersji(raport) {
  const serwery = serweryRaportu(raport).map((s) => Object.assign({ id: s, serwer: s, w: (raport.wersje || {})[s] || {} }));
  return section({ key: "config-raport-wersje", title: "Wersje Code CLI na serwerach", subtitle: null, actions: h("a", { klasa: "arrow-link", href: adresDanacoConfig("wersje") }, "Wersje Code CLI") },
    dataTable({
      key: "config-raport-wersje", label: "Wersje Code CLI na serwerach", rows: serwery, rowLabel: (s) => "Serwer " + s.serwer, emptyText: "Raport nie zawiera wersji Code CLI.",
      columns: [
        { id: "serwer", label: "Serwer", priority: 1, main: true, value: (s) => s.serwer },
        { id: "produkcja", label: "Produkcja", priority: 1, value: (s) => (s.w.dostepne ? (s.w.produkcja || {}).wersja || "" : ""), render: (s) => (s.w.dostepne ? (s.w.produkcja || {}).wersja || null : null) },
        { id: "staging", label: "Staging", priority: 2, value: (s) => (s.w.dostepne ? (s.w.staging || {}).wersja || "" : ""), render: (s) => (s.w.dostepne ? (s.w.staging || {}).wersja || null : null) },
        { id: "stan", label: "Aktualizacja", priority: 1, value: (s) => (s.w.aktualizacja || {}).tekst || "",
          render: (s) => [s.w.dostepne === false ? plakietka("neutralna", "Brak danych", s.w.powod || "Automat wersji nie zapisał stanu.") : (s.w.aktualizacja || {}).tekst || null, s.w.zapisano ? drugaLiniaRap("Stan automatu z " + czasZWiekiem(s.w.zapisano) + ".") : null] },
      ],
    }));
}

export function trescRaportu(raport) {
  return [sekcjaMiejsc(raport), sekcjaKont(raport), sekcjaWersji(raport), h("p", { klasa: "k-maly", klucz: "config-raport-liczba" }, "Razem " + ilosc((raport.miejsca || []).length, "pozycja", "pozycje", "pozycji") + " z obu serwerów.")];
}
