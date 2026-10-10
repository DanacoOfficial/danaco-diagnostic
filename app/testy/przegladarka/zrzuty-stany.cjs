// Stany programu poza zwykłymi trasami (okna, panele, stany pusty, ładowania i błędu) dla narzędzia zrzutów ekranu.
// Każdy stan: id (nazwa pliku zrzutu), trasa, plik strony, scenariusz serwera próbnego i przygotuj(strona) doprowadzający stronę do stanu.
const DOMYSLNY_SCENARIUSZ = {
  przygotuj: "ok", wykonaj: "ok", stan: "ok", sesja: "ok", wygasa_s: 120, dostep: "roznice", zarzadzanie: "ok", dziennik: null,
  odwiedziny: null, zadania: null, kosz: null, zapora: null, poczta: null, porzadek: null, asystent: null,
};
const SCENARIUSZ_ASYSTENTA = { asystent: "ok", asystent_odpowiedz: "zwykla", asystent_mowa: null, asystent_tekst: null, asystent_dlugosc_mowy_ms: null, asystent_plik: null, asystent_glosy: null, asystent_rozmowy: null };
const SERWER = "#/serwer/danaco-nexus";

const otworzPanelNawigacji = async (strona) => {
  await strona.locator("#przycisk-panelu").click();
  await strona.locator("#panel-nawigacji").waitFor({ state: "visible", timeout: 5000 });
};
const otworzOknoNaprawy = async (strona) => {
  await strona.locator(".panel-akcji button", { hasText: "Uruchom ponownie" }).first().click();
  await strona.locator("#okno-akcji[open]").waitFor({ timeout: 8000 });
};
const rozwinMenuOpisow = async (strona) => {
  await strona.locator("#widok .przycisk[data-opis]").first().hover();
  await strona.locator("#dymek").waitFor({ state: "visible", timeout: 5000 });
};

// Akcje wskazywane w widoki.json polem `akcja` (wspólne dla widoków wyliczanych ze źródeł).
const AKCJE = { "panel-nawigacji": otworzPanelNawigacji };

const stan = (id, trasa, reszta = {}) => ({ id: "stan-" + id, trasa, ...reszta });
const STANY = [
  stan("logowanie", "#/", { scenariusz: { sesja: "wygasla" }, bezSesji: true, bezCzekaniaNaWidok: true }),
  stan("bez-polaczenia", SERWER + "/uslugi", { plik: "offline.html" }),
  stan("blad-stanu", SERWER + "/procesor", { scenariusz: { stan: "blad" } }),
  stan("okno-naprawy", SERWER + "/uslugi/danaco-nexus-api.service", { przygotuj: otworzOknoNaprawy }),
  stan("dymek-opisu", SERWER + "/uslugi/danaco-nexus-api.service", { przygotuj: rozwinMenuOpisow }),
  stan("pusty-dziennik-napraw", SERWER + "/naprawy", { scenariusz: { dziennik: "pusty" } }),
  stan("blad-dziennika-napraw", SERWER + "/naprawy", { scenariusz: { dziennik: "blad" } }),
  stan("pusty-kosz", SERWER + "/kosz", { scenariusz: { kosz: "pusty" } }),
  stan("brak-kosza", SERWER + "/kosz", { scenariusz: { kosz: "brak-kosza" } }),
  stan("blad-zarzadzania-zapora", SERWER + "/zapora", { scenariusz: { zarzadzanie: "blad" } }),
  stan("zapora-wylaczona", SERWER + "/zapora", { scenariusz: { zapora: "wylaczona" } }),
  stan("pusty-przebieg-zadania", SERWER + "/zadania/danaco-aio-kopia.timer", { scenariusz: { zadania: "pusty" } }),
  stan("blad-zadania", SERWER + "/zadania/danaco-aio-kopia.timer", { scenariusz: { zadania: "blad" } }),
  stan("odwiedziny-wczytywanie", "#/odwiedziny", { scenariusz: { odwiedziny: "wczytywanie" } }),
  stan("odwiedziny-puste", "#/odwiedziny", { scenariusz: { odwiedziny: "pusto" } }),
  stan("odwiedziny-blad", "#/odwiedziny", { scenariusz: { odwiedziny: "blad" } }),
  stan("poczta-blad", "#/poczta", { scenariusz: { poczta: "blad" } }),
  stan("poczta-pusta-skrzynka", "#/poczta/skrzynka/j", { scenariusz: { poczta: "pusta-skrzynka" } }),
  stan("asystent-pasek", SERWER + "/uslugi", { scenariusz: SCENARIUSZ_ASYSTENTA, przygotuj: (strona) => strona.locator("#asystent-pasek").waitFor({ timeout: 8000 }) }),
  stan("asystent-panel", SERWER + "/uslugi", {
    scenariusz: SCENARIUSZ_ASYSTENTA,
    przygotuj: async (strona) => {
      await strona.locator("#przycisk-asystent").click();
      await strona.locator("#asystent-panel").waitFor({ state: "visible", timeout: 8000 });
    },
  }),
];
module.exports = { STANY, AKCJE, DOMYSLNY_SCENARIUSZ };
