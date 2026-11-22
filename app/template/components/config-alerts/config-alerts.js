// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { h } from "../../common/dom-tree.js";
import { liczba, tablica } from "../../common/formatting.js";
import { adresDanacoConfig } from "../../common/routes.js";
import { liczbyNaruszen, naruszeniaPosortowane, serweryRaportu } from "../../common/config-model.js";
import { kartaAlarmu } from "../alarm/alarm.js";
import { listaStopniowa } from "../stepped-list/stepped-list.js";
import { dataTable } from "../data-table/data-table.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { section } from "../section/section.js";

/* ---------- Karta „Alarmy”: naruszenia zasady Code CLI, kod w projektach (data-table w sekcjach zwijanych) i wyjątki ---------- */
function alarmZNaruszenia(n) {
  return { id: "config:" + n.klucz + ":" + n.poziom, obszar: "config", cel: n.klucz, poziom: n.poziom, tekst: n.tekst, rada: n.rada, od: n.od };
}

function sekcjaNaruszen(raport) {
  const lista = naruszeniaPosortowane(raport.naruszenia);
  const l = liczbyNaruszen(lista);
  return section({ key: "config-naruszenia", title: "Naruszenia zasady Code CLI", subtitle: "Ten sam zestaw trafia na pulpit jako alarmy obszaru Danaco Config. Poziom zgodności ustawia właściciel w ustawieniach usługi; alarmy wersji są zawsze krytyczne." },
    // Pierwsze 10 naruszeń (najpoważniejsze na górze), reszta przez wspólne „Pokaż kolejne” (strona nie przekracza 3500 px).
    lista.length ? listaStopniowa({ klucz: "config-alarmy-naruszenia", elementy: lista, start: 10, krok: 10,
      buduj: (widoczne) => h("ul", { klasa: "config-alerts-lista", klucz: "config-alarmy-lista", "data-lista": "config-alarmy" }, widoczne.map((n) => kartaAlarmu(alarmZNaruszenia(n), n.serwer, null, { zSerwerem: true, bezDzialan: true }))) })
      : pustyKomunikat("Brak naruszeń: uruchomienia zgadzają się z konfiguracją, a wersje Code CLI są w porządku.", "ok"),
    lista.length ? h("p", { klasa: "k-maly", klucz: "config-alarmy-podsumowanie" }, "Krytyczne: " + l.krytyczny + ", ostrzeżenia: " + l.ostrzezenie + ", informacje: " + l.informacja + ".") : null);
}

function przyklady(lista) {
  const wiersze = tablica(lista);
  if (!wiersze.length) return null;
  return h("ul", { klasa: "config-alerts-przyklady" }, wiersze.map((p, i) => h("li", { klucz: "przyklad|" + i }, h("span", { klasa: "mono" }, p.plik + ":" + p.wiersz), " ", h("span", { klasa: "przyciszone" }, p.tekst))));
}

function tabelaTresci(serwer, kod) {
  return dataTable({
    key: "config-kod-tresc-" + serwer, label: "Treść zapisana w kodzie projektów, serwer " + serwer, rows: kod.tresc.map((p) => Object.assign({ id: p.projekt }, p)), rowLabel: (p) => "Projekt " + p.projekt,
    emptyText: "W kodzie projektów nie znaleziono instrukcji ani modelu zapisanych na stałe.",
    columns: [
      { id: "projekt", label: "Projekt", priority: 1, main: true, sortable: true, value: (p) => p.projekt }, { id: "liczba", label: "Trafienia", priority: 1, sortable: true, numeric: true, value: (p) => p.liczba, render: (p) => liczba(p.liczba, 0) },
      { id: "prompt", label: "Instrukcje", priority: 2, numeric: true, value: (p) => p.prompt, render: (p) => liczba(p.prompt, 0) }, { id: "model", label: "Modele", priority: 2, numeric: true, value: (p) => p.model, render: (p) => liczba(p.model, 0) },
      { id: "przyklady", label: "Przykłady", priority: 3, value: (p) => "", render: (p) => przyklady(p.przyklady) },
    ],
  });
}

function tabelaWywolan(serwer, kod) {
  return dataTable({
    key: "config-kod-wywolania-" + serwer, label: "Wywołania Claude w kodzie projektów, serwer " + serwer, rows: kod.wywolania.map((p) => Object.assign({ id: p.projekt }, p)), rowLabel: (p) => "Projekt " + p.projekt,
    emptyText: "Kod projektów nie wywołuje Claude poza danaco-code-cli.",
    columns: [
      { id: "projekt", label: "Projekt", priority: 1, main: true, sortable: true, value: (p) => p.projekt },
      { id: "rejestr", label: "W rejestrze", priority: 1, value: (p) => (p.w_rejestrze ? "Tak" : "Nie"), render: (p) => (p.w_rejestrze ? plakietka("ok", "Tak", "Projekt ma miejsce w rejestrze, ale jego wywołania nadal obchodzą danaco-code-cli.") : plakietka("uwaga", "Nie", "Projekt nie ma żadnego miejsca w rejestrze Code CLI.")) },
      { id: "cli", label: "Wiersz poleceń", priority: 2, numeric: true, value: (p) => p.cli, render: (p) => liczba(p.cli, 0) }, { id: "sdk", label: "SDK", priority: 2, numeric: true, value: (p) => p.sdk, render: (p) => liczba(p.sdk, 0) },
      { id: "api", label: "API", priority: 2, numeric: true, value: (p) => p.api, render: (p) => liczba(p.api, 0) }, { id: "przyklady", label: "Przykłady", priority: 3, value: (p) => "", render: (p) => przyklady(p.przyklady) },
    ],
  });
}

function sekcjaKodu(raport) {
  const serwery = serweryRaportu(raport).filter((s) => raport.kod && raport.kod[s]);
  const elementy = serwery.map((s) => {
    const kod = raport.kod[s];
    const klucz = "config-kod-" + s;
    if (!kod.dostepne) return section({ key: klucz, title: s, level: "h3", subtitle: "przeszukanie jeszcze nie zakończone", collapsible: true, collapsed: true }, h("p", null, "Wynik przeszukania kodu pojawi się po pierwszym przebiegu (co 6 godzin)."));
    const razem = kod.tresc.length + kod.wywolania.length;
    return section({ key: klucz, title: s, level: "h3", subtitle: razem ? razem + " projektów do przejrzenia" : "bez uwag", collapsible: true, collapsed: true },
      kod.ograniczony ? komunikat("info", "Przeszukanie przerwano po przekroczeniu limitu, więc wynik może być niepełny.", null) : null,
      h("h4", { klasa: "k-etykieta" }, "Instrukcja albo model zapisane w kodzie"), tabelaTresci(s, kod),
      h("h4", { klasa: "k-etykieta" }, "Wywołania Claude poza danaco-code-cli"), tabelaWywolan(s, kod));
  });
  return section({ key: "config-kod", title: "Kod w projektach", subtitle: "Co 6 godzin przeszukanie katalogów projektów szuka wywołań Claude (wiersz poleceń, SDK, API) oraz instrukcji i modeli wpisanych na stałe." },
    elementy.length ? h("div", { klasa: "config-alerts-serwery" }, elementy) : pustyKomunikat("Raport nie zawiera wyniku przeszukania kodu.", "info"));
}

function sekcjaWyjatkow(raport) {
  const lista = tablica(raport.wyjatki).map((w) => Object.assign({ id: w.nazwa }, w));
  return section({ key: "config-wyjatki", title: "Wyjątki zatwierdzone przez właściciela", subtitle: "Uruchomienia i kod objęte wyjątkiem nie dają alarmów. Wyjątki zapisuje się w plikach konfiguracji, nie na tej stronie." },
    dataTable({
      key: "config-wyjatki", label: "Wyjątki od zasady Code CLI", rows: lista, rowLabel: (w) => "Wyjątek " + w.nazwa, emptyText: "Brak zatwierdzonych wyjątków.",
      columns: [
        { id: "nazwa", label: "Wyjątek", priority: 1, main: true, value: (w) => w.nazwa, render: (w) => [w.nazwa, h("br", null), h("span", { klasa: "przyciszone k-maly" }, w.miejsce || tablica(w.sciezki).join(", "))] },
        { id: "rodzaj", label: "Rodzaj", priority: 2, value: (w) => w.rodzaj }, { id: "powod", label: "Powód", priority: 1, value: (w) => w.powod }, { id: "zatwierdzono", label: "Zatwierdzono", priority: 2, value: (w) => w.zatwierdzono },
      ],
    }));
}

export function trescAlarmow(raport) {
  return [sekcjaNaruszen(raport), sekcjaKodu(raport), sekcjaWyjatkow(raport), h("p", { klasa: "k-maly", klucz: "config-alarmy-historia" }, "Szczegóły alarmu i wyciszenie są na jego stronie. ", h("a", { href: adresDanacoConfig("raport") }, "Raport miejsc"), " pokazuje, który element uruchomienia się różni.")];
}
