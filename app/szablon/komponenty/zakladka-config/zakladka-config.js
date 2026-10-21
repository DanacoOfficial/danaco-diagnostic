import { app } from "../../wspolne/stale.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { liczba } from "../../wspolne/formatowanie.js";
import { adresDanacoConfig } from "../../wspolne/trasy.js";
import { KARTY_CONFIG, liczbyNaruszen, serweryRaportu } from "../../wspolne/config-model.js";
import { pobierzRaport, raportConfig } from "../../wspolne/config-dane.js";
import { bladPobierania, czasZWiekiem, ladowanie } from "../../wspolne/elementy-config.js";
import { kartaSkrotu } from "../naglowek-strony/naglowek-strony.js";
import { komunikat } from "../komunikat/komunikat.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { trescUruchomien } from "../config-uruchomienia/config-uruchomienia.js";
import { trescAlarmow } from "../config-alarmy/config-alarmy.js";
import { trescRaportu } from "../config-raport/config-raport.js";
import { trescWersji } from "../config-wersje/config-wersje.js";
import { trescKonfiguracji } from "../config-edycja/config-edycja.js";
import { trescHistorii } from "../config-zmiany/config-zmiany.js";
import { trescZasobow } from "../config-zasoby/config-zasoby.js";
import { hooksCardContent } from "../config-hooks/config-hooks-ladowanie.js";

const TRESCI_KART = {
  uruchomienia: trescUruchomien, alarmy: trescAlarmow, raport: trescRaportu, wersje: trescWersji, konfiguracja: trescKonfiguracji, zasoby: trescZasobow, historia: trescHistorii,
  hooki: hooksCardContent,
};

export function polaczonyZUsluga() {
  return app.tryb === "na-zywo" && !!app.sesja && !!app.adres;
}

/* Nagłówek widoków Danaco Config: okruszki, ⟳ i świeżość raportu daje szkielet strony (odczyt raportu na żądanie przyciskiem ⟳ z obu serwerów). */
export function naglowekConfig(h1, lead) {
  return {
    tytul: h1, kicker: "Agenci i Config · Code CLI", h1, lead,
    refresh: () => pobierzRaport(true), freshness: { at: raportConfig().pobrano || null, source: "manual", connected: polaczonyZUsluga() },
  };
}

/* Karty Danaco Config rysuje szkielet strony (karta w adresie); karta „Alarmy” ma licznik naruszeń. */
function kartyConfig(biezaca, raport) {
  const alarmy = raport ? liczbyNaruszen(raport.naruszenia) : null;
  const razem = alarmy ? alarmy.krytyczny + alarmy.ostrzezenie + alarmy.informacja : 0;
  return {
    label: "Karty Danaco Config", active: biezaca,
    items: KARTY_CONFIG.map((k) => ({ id: k.id, label: k.tekst, address: adresDanacoConfig(k.id), opis: k.opis, count: k.id === "alarmy" && razem ? razem : null })),
  };
}

/* Menu „Więcej ▾” szkieletu: złożenie miejsc na każdym serwerze (zamiast czterech przycisków powtarzanych na każdej karcie); każda pozycja otwiera okno skutków. */
function pozycjeSkladania(lista) {
  const akcyjny = app.stan && app.stan.serwer_akcji;
  const serwery = [...new Set(lista || [])].sort((a, b) => (b === akcyjny) - (a === akcyjny) || a.localeCompare(b));
  return serwery.flatMap((s) => [
    { id: "compose-" + s, label: "Złóż ponownie na " + s, hint: "Zmienione miejsca", opis: "Wysyła albo pobiera zmiany i składa ponownie nieaktualne miejsca na serwerze " + s + "; najpierw okno skutków.", onclick: () => otworzOknoAkcji(kontekstSkladania(s, false)) },
    { id: "compose-all-" + s, label: "Złóż wszystkie na " + s, hint: "Także bez wykrytej zmiany", opis: "Składa od nowa wszystkie miejsca serwera " + s + ", także bez wykrytej zmiany; najpierw okno skutków.", onclick: () => otworzOknoAkcji(kontekstSkladania(s, true)) },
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
function kontekstSkladania(serwer, wszystkie) {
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

/* Przyciski „Złóż ponownie” i „Złóż wszystkie” dla podanych serwerów (serwer zapisu pierwszy); używają ich strona miejsca i formularz zmiany. */
export function przyciskiSkladania(lista) {
  const akcyjny = app.stan && app.stan.serwer_akcji;
  const serwery = [...new Set(lista || [])].sort((a, b) => (b === akcyjny) - (a === akcyjny) || a.localeCompare(b));
  return serwery.flatMap((s) => [
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "config|skladanie|" + s,
      opis: "Wysyła albo pobiera zmiany i składa ponownie nieaktualne miejsca na serwerze " + s + "; najpierw okno skutków.", onclick: () => otworzOknoAkcji(kontekstSkladania(s, false)) }, "Złóż ponownie na " + s),
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "config|skladanie-wszystkie|" + s,
      opis: "Składa od nowa wszystkie miejsca serwera " + s + ", także bez wykrytej zmiany; najpierw okno skutków.", onclick: () => otworzOknoAkcji(kontekstSkladania(s, true)) }, "Złóż wszystkie na " + s),
  ]);
}

export function widokZakladkiConfig(t) {
  const karta = KARTY_CONFIG.find((k) => k.id === t.karta) || KARTY_CONFIG[0];
  const baza = naglowekConfig("Danaco Config", "Czy Claude na serwerach działa tak, jak mówi jego konfiguracja, i zmiana tej konfiguracji z gotowych list wyboru.");
  if (!polaczonyZUsluga()) return Object.assign(baza, { tresc: [komunikat("info", "Danaco Config jest dostępny, gdy strona ma połączenie z usługą diagnostyki.")] });
  const r = raportConfig();
  const tabs = kartyConfig(karta.id, r.dane);
  if (!r.dane) {
    const zawartosc = r.blad ? bladPobierania(r.blad, () => pobierzRaport(true), "config|blad") : ladowanie("Zbieram raport z obu serwerów. Pierwszy raport może potrwać kilkanaście sekund…", "config|ladowanie");
    return Object.assign(baza, { tabs, tresc: [zawartosc] });
  }
  return Object.assign(baza, {
    tabs, actions: { more: pozycjeSkladania(serweryRaportu(r.dane)) },
    statystyki: karta.id === "konfiguracja" || karta.id === "zasoby" || karta.id === "historia" || karta.id === "hooki" ? null : statystykiRaportu(r.dane),
    skrot: skrotRaportu(r.dane),
    tresc: [
      ostrzezeniaSerwerow(r.dane), r.blad ? komunikat("uwaga", r.blad + " Pokazuję dane sprzed chwili.", null) : null,
      h("div", { klasa: "zakladka-config-tresc", klucz: "tresc|" + karta.id, id: "zakladka-config-panel" }, TRESCI_KART[karta.id](r.dane)),
    ],
  });
}
