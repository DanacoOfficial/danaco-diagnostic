// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { topicLabelOfRoute } from "../../common/route-registry.js";
import { h } from "../../common/dom-tree.js";
import { liczba } from "../../common/formatting.js";
import { adresDanacoConfig } from "../../common/routes.js";
import { KARTY_CONFIG, liczbyNaruszen, serweryRaportu } from "../../common/config-model.js";
import { pobierzRaport, raportConfig } from "../../common/config-data.js";
import { czasZWiekiem } from "../../common/elements-config.js";
import { serviceConnected } from "../../common/service-connection.js";
import { kartaSkrotu } from "../page-header/page-header.js";
import { komunikat } from "../message/message.js";
import { potwierdzAkcje, zasobZWpisu } from "../confirm-adapter/confirm-adapter.js";
import { resourceView } from "../resource-state/resource-state.js";
import { trescUruchomien } from "../config-launches/config-launches.js";
import { trescAlarmow } from "../config-alerts/config-alerts.js";
import { trescRaportu } from "../config-report/config-report.js";
import { trescWersji } from "../config-versions/config-versions.js";
import { trescKonfiguracji } from "../config-editing/config-editing.js";
import { trescHistorii } from "../config-changes/config-changes.js";
import { trescZasobow } from "../config-resources/config-resources.js";
import { hooksCardContent } from "../config-hooks/config-hooks-loading.js";

const TRESCI_KART = {
  uruchomienia: trescUruchomien, alarmy: trescAlarmow, raport: trescRaportu, wersje: trescWersji, konfiguracja: trescKonfiguracji, zasoby: trescZasobow, historia: trescHistorii,
  hooki: hooksCardContent,
};

/* Nagłówek widoków Danaco Config: okruszki, ⟳ i świeżość raportu daje szkielet strony (odczyt raportu na żądanie przyciskiem ⟳ z obu serwerów). */
export function naglowekConfig(h1, lead) {
  return {
    tytul: h1, kicker: topicLabelOfRoute("config"), h1, lead,
    refresh: () => pobierzRaport(true), freshness: { at: raportConfig().pobrano || null, source: "manual", connected: serviceConnected() },
  };
}

/* Karty Danaco Config rysuje szkielet strony (karta w adresie); karta „Alarmy” ma licznik naruszeń. */
function configTabs(biezaca, raport) {
  const alarmy = raport ? liczbyNaruszen(raport.naruszenia) : null;
  const razem = alarmy ? alarmy.krytyczny + alarmy.ostrzezenie + alarmy.informacja : 0;
  return {
    label: "Karty Danaco Config", active: biezaca,
    items: KARTY_CONFIG.map((k) => ({ id: k.id, label: k.tekst, address: adresDanacoConfig(k.id), opis: k.opis, count: k.id === "alarmy" && razem ? razem : null })),
  };
}

/* Menu „Więcej ▾” szkieletu: złożenie miejsc na każdym serwerze (zamiast czterech przycisków powtarzanych na każdej karcie); każda pozycja otwiera okno skutków. */
export function composeMenuItems(lista) {
  const akcyjny = app.stan && app.stan.serwer_akcji;
  const serwery = [...new Set(lista || [])].sort((a, b) => (b === akcyjny) - (a === akcyjny) || a.localeCompare(b));
  return serwery.flatMap((s) => [
    { id: "compose-" + s, label: "Złóż ponownie na " + s, hint: "Zmienione miejsca", opis: "Wysyła albo pobiera zmiany i składa ponownie nieaktualne miejsca na serwerze " + s + "; najpierw okno skutków.", onclick: () => potwierdzAkcje(composeContext(s, false)) },
    { id: "compose-all-" + s, label: "Złóż wszystkie na " + s, hint: "Także bez wykrytej zmiany", opis: "Składa od nowa wszystkie miejsca serwera " + s + ", także bez wykrytej zmiany; najpierw okno skutków.", onclick: () => potwierdzAkcje(composeContext(s, true)) },
  ]);
}

export function statystykiRaportu(raport) {
  const p = raport.podsumowanie || {};
  const alarmy = liczbyNaruszen(raport.naruszenia);
  return [
    { etykieta: "Miejsca", wartosc: liczba(p.miejsc, 0), opis: "Miejsca z rejestru i grupy uruchomień spoza rejestru, razem na obu serwerach." },
    { etykieta: "Zgodne", wartosc: liczba(p.zgodnych, 0), opis: "Miejsca, których uruchomienia zgadzają się z konfiguracją, oraz objęte wyjątkiem." },
    { etykieta: "Działa inaczej", wartosc: liczba(p.niezgodnych, 0), opis: "Miejsca, w których co najmniej jeden element uruchomienia różni się od konfiguracji." },
    { etykieta: "Poza rejestrem", wartosc: liczba(p.poza_rejestrem, 0), opis: "Grupy uruchomień Claude bez miejsca w rejestrze." },
    { etykieta: "Alarmy", wartosc: liczba(alarmy.krytyczny + alarmy.ostrzezenie + alarmy.informacja, 0), adres: adresDanacoConfig("alarmy"), opis: "Naruszenia zasady Code CLI i problemy wersji. Przejście do listy alarmów." },
  ];
}

function skrotRaportu(raport) {
  return kartaSkrotu([
    ["Raport z", czasZWiekiem(raport.wygenerowano)],
    ["Serwery", serweryRaportu(raport).join(", ")],
    ["Zapis konfiguracji", raport.serwer_zapisu || null],
  ], "Raport");
}

function ostrzezeniaSerwerow(raport) {
  const niedostepne = Object.entries(raport.niedostepne || {});
  return niedostepne.length ? h("div", { klasa: "komunikaty", klucz: "niedostepne" }, niedostepne.map(([serwer, powod]) => komunikat("uwaga", "Serwer " + serwer + " nie przekazał raportu: " + powod, null))) : null;
}

/* Okno skutków złożenia miejsc: akcja synchronizacji (wysłanie zmian, pobranie na drugim serwerze, złożenie miejsc, których instrukcje, bloki wspólne, zmienne wspólne
   albo ustawienia zmieniły się od ostatniego złożenia; `wszystkie` składa każde miejsce). Serwer zapisu idzie pierwszy, bo wysyła zmiany. */
function composeContext(serwer, wszystkie) {
  return {
    serwer, akcja: "synchronizuj-konfiguracje", cel: wszystkie ? { wszystkie: true } : {}, kicker: "Danaco Config",
    tytul: (wszystkie ? "Złożyć wszystkie miejsca" : "Złożyć ponownie zmienione miejsca") + " na serwerze " + serwer + "?", przycisk: wszystkie ? "Złóż wszystkie" : "Złóż ponownie",
    fakty: [["Serwer", serwer]],
    coSieStanie: ["Usługa wyśle zatwierdzone zmiany na GitHuba (serwer zapisu) albo je pobierze (drugi serwer).",
      wszystkie ? "Potem złoży od nowa każde miejsce tego serwera (także bez wykrytej zmiany), z próbą uruchomienia Code CLI; trwa to około sekundy na miejsce."
        : "Potem złoży od nowa każde miejsce, którego instrukcja, bloki wspólne, zmienne wspólne albo ustawienia zmieniły się od ostatniego złożenia, z próbą uruchomienia Code CLI.",
      "Miejsce, którego próba się nie powiedzie, zostaje przy poprzedniej działającej konfiguracji."],
    ryzyko: { poziom: "srednie", powod: "Zmienia konfigurację Code CLI używaną przez nowe sesje (trwające sesje działają dalej po staremu)." },
    cofniecie: "Częściowo: zmiany cofa się w Danaco Config › Historia zmian i składa ponownie.", ostrzezenia: [],
  };
}

export function widokZakladkiConfig(t) {
  const karta = KARTY_CONFIG.find((k) => k.id === t.karta) || KARTY_CONFIG[0];
  const baza = naglowekConfig("Danaco Config", "Czy Claude na serwerach działa tak, jak mówi jego konfiguracja, i zmiana tej konfiguracji z gotowych list wyboru.");
  if (!serviceConnected()) return Object.assign(baza, { tresc: [komunikat("info", "Danaco Config jest dostępny, gdy strona ma połączenie z usługą diagnostyki.")] });
  const r = raportConfig();
  const tabs = configTabs(karta.id, r.dane);
  if (!r.dane) {
    const zawartosc = resourceView(zasobZWpisu(r, () => pobierzRaport(true)), { key: "config-raport", what: "raport z obu serwerów (pierwszy raport może potrwać kilkanaście sekund)", height: 240 });
    return Object.assign(baza, { tabs, tresc: [zawartosc] });
  }
  return Object.assign(baza, {
    tabs, actions: { more: composeMenuItems(serweryRaportu(r.dane)) },
    statystyki: karta.id === "konfiguracja" || karta.id === "zasoby" || karta.id === "historia" || karta.id === "hooki" ? null : statystykiRaportu(r.dane),
    skrot: skrotRaportu(r.dane),
    tresc: [
      ostrzezeniaSerwerow(r.dane), r.blad ? komunikat("uwaga", r.blad + " Pokazuję dane sprzed chwili.", null) : null,
      h("div", { klasa: "config-tab-tresc", klucz: "tresc|" + karta.id, id: "zakladka-config-panel" }, TRESCI_KART[karta.id](r.dane)),
    ],
  });
}
