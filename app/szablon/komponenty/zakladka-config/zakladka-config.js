import { app } from "../../wspolne/stale.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { ilosc, liczba } from "../../wspolne/formatowanie.js";
import { adresDanacoConfig, adresPulpitu } from "../../wspolne/trasy.js";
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

export function okruszkiConfig(dalej) {
  const poczatek = [{ tekst: "Pulpit", adres: adresPulpitu() }];
  if (!dalej || !dalej.length) return poczatek.concat({ tekst: "Danaco Config" });
  return poczatek.concat({ tekst: "Danaco Config", adres: adresDanacoConfig() }, dalej);
}

export function naglowekConfig(h1, lead, dalej) {
  return {
    tytul: h1, okruszki: okruszkiConfig(dalej), kicker: "Narzędzia · Code CLI", h1, lead,
    akcjePasma: [h("button", {
      type: "button", klasa: "przycisk-ikona naglowek-przycisk-ikona", klucz: "config|odswiez", etykieta: "Odśwież raport", opis: "Pobiera raport Danaco Config od nowa z obu serwerów. Niczego nie zmienia na serwerach.",
      onclick: () => pobierzRaport(true),
    }, ikona("odswiez"))],
  };
}

function nawigacjaZakladek(biezaca, raport) {
  const alarmy = raport ? liczbyNaruszen(raport.naruszenia) : null;
  const razem = alarmy ? alarmy.krytyczny + alarmy.ostrzezenie + alarmy.informacja : 0;
  return h("nav", { klasa: "zakladka-config-karty", "aria-label": "Zakładki Danaco Config", klucz: "karty" },
    h("ul", null, KARTY_CONFIG.map((k) => h("li", { klucz: "karta|" + k.id },
      h("a", { klasa: "zakladka-config-karta", href: adresDanacoConfig(k.id), "aria-current": k.id === biezaca ? "page" : null, opis: k.opis },
        k.tekst, k.id === "alarmy" && razem ? h("span", { klasa: ["zakladka-config-licznik", alarmy.krytyczny ? "zakladka-config-licznik-krytyczny" : null], etykieta: ilosc(razem, "alarm", "alarmy", "alarmów") }, String(razem)) : null)))));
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

/* Przycisk „Złóż ponownie” dla każdego serwera: akcja synchronizacji (wysłanie zmian, pobranie na drugim serwerze, złożenie miejsc, których
   instrukcje, bloki wspólne, zmienne wspólne albo ustawienia zmieniły się od ostatniego złożenia). Serwer zapisu idzie pierwszy, bo wysyła zmiany. */
function pasekSkladania(raport) {
  const przyciski = przyciskiSkladania(serweryRaportu(raport));
  if (!przyciski.length) return null;
  return h("div", { klasa: "config-code-cli-akcje-grupowe", klucz: "config|skladanie" },
    h("span", null, "Instrukcje i ustawienia zmienione poza zapisem miejsca (bloki wspólne, zmienne wspólne): "), przyciski);
}

/* Przyciski „Złóż ponownie” i „Złóż wszystkie” dla podanych serwerów (serwer zapisu pierwszy); używa ich też strona miejsca i formularz zmiany. */
export function przyciskiSkladania(lista) {
  const akcyjny = app.stan && app.stan.serwer_akcji;
  const serwery = [...new Set(lista || [])].sort((a, b) => (b === akcyjny) - (a === akcyjny) || a.localeCompare(b));
  const kontekst = (serwer, wszystkie) => ({
    serwer, akcja: "synchronizuj-konfiguracje", cel: wszystkie ? { wszystkie: true } : {}, kicker: "Danaco Config",
    tytul: (wszystkie ? "Złożyć wszystkie miejsca" : "Złożyć ponownie zmienione miejsca") + " na serwerze " + serwer + "?", przycisk: wszystkie ? "Złóż wszystkie" : "Złóż ponownie",
    fakty: [["Serwer", serwer]],
    coSieStanie: ["Usługa wyśle zatwierdzone zmiany na GitHuba (serwer zapisu) albo je pobierze (drugi serwer).",
      wszystkie ? "Potem złoży od nowa każde miejsce tego serwera (także bez wykrytej zmiany), z próbą uruchomienia Code CLI; trwa to około sekundy na miejsce."
        : "Potem złoży od nowa każde miejsce, którego instrukcja, bloki wspólne, zmienne wspólne albo ustawienia zmieniły się od ostatniego złożenia, z próbą uruchomienia Code CLI.",
      "Miejsce, którego próba się nie powiedzie, zostaje przy poprzedniej działającej konfiguracji."],
    ryzyko: { poziom: "srednie", powod: "Zmienia konfigurację Code CLI używaną przez nowe sesje (trwające sesje działają dalej po staremu)." },
    cofniecie: "Częściowo: zmiany cofa się w Danaco Config › Historia zmian i składa ponownie.", ostrzezenia: [],
  });
  return serwery.flatMap((s) => [
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "config|skladanie|" + s,
        opis: "Wysyła albo pobiera zmiany i składa ponownie nieaktualne miejsca na serwerze " + s + "; najpierw okno skutków.", onclick: () => otworzOknoAkcji(kontekst(s, false)) }, "Złóż ponownie na " + s),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "config|skladanie-wszystkie|" + s,
        opis: "Składa od nowa wszystkie miejsca serwera " + s + ", także bez wykrytej zmiany; najpierw okno skutków.", onclick: () => otworzOknoAkcji(kontekst(s, true)) }, "Złóż wszystkie na " + s),
  ]);
}

export function widokZakladkiConfig(t) {
  const karta = KARTY_CONFIG.find((k) => k.id === t.karta) || KARTY_CONFIG[0];
  const baza = naglowekConfig("Danaco Config", "Czy Claude na serwerach działa tak, jak mówi jego konfiguracja, i zmiana tej konfiguracji z gotowych list wyboru.");
  if (!polaczonyZUsluga()) return Object.assign(baza, { tresc: [komunikat("info", "Danaco Config jest dostępny, gdy strona ma połączenie z usługą diagnostyki.")] });
  const r = raportConfig();
  const nawigacja = nawigacjaZakladek(karta.id, r.dane);
  if (!r.dane) {
    const zawartosc = r.blad ? bladPobierania(r.blad, () => pobierzRaport(true), "config|blad") : ladowanie("Zbieram raport z obu serwerów. Pierwszy raport może potrwać kilkanaście sekund…", "config|ladowanie");
    return Object.assign(baza, { tresc: [nawigacja, zawartosc] });
  }
  return Object.assign(baza, {
    statystyki: karta.id === "konfiguracja" || karta.id === "zasoby" || karta.id === "historia" || karta.id === "hooki" ? null : statystykiRaportu(r.dane),
    skrot: skrotRaportu(r.dane),
    tresc: [
      nawigacja, pasekSkladania(r.dane), ostrzezeniaSerwerow(r.dane), r.blad ? komunikat("uwaga", r.blad + " Pokazuję dane sprzed chwili.", null) : null,
      h("div", { klasa: "zakladka-config-tresc", klucz: "tresc|" + karta.id, id: "zakladka-config-panel" }, TRESCI_KART[karta.id](r.dane)),
    ],
  });
}
