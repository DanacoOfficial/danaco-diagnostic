// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Stany programu poza zwykłymi trasami (okna, panele, stany pusty, ładowania i błędu) dla narzędzia zrzutów ekranu.
// Każdy stan: id (nazwa pliku zrzutu), trasa, plik strony, scenariusz serwera próbnego i przygotuj(strona) doprowadzający stronę do stanu.
// Selektory elementów bez atrybutu data-* (zgłoszone właścicielom komponentów).
const { BEZ_DATA } = require("./selectors-without-data-attributes.cjs");
const DOMYSLNY_SCENARIUSZ = {
  przygotuj: "ok", wykonaj: "ok", stan: "ok", sesja: "ok", wygasa_s: 120, dostep: "roznice", zarzadzanie: "ok", dziennik: null,
  odwiedziny: null, zadania: null, kosz: null, zapora: null, poczta: null, porzadek: null, asystent: null,
  config_raport: null, config_podglad: null, config_przygotuj: null, config_wykonaj: null, konfiguracja: null, konfiguracja_testy: null, konfiguracja_wdroz: null, konfiguracja_cofnij: null,
};
const SCENARIUSZ_ASYSTENTA = { asystent: "ok", asystent_odpowiedz: "zwykla", asystent_mowa: null, asystent_tekst: null, asystent_dlugosc_mowy_ms: null, asystent_plik: null, asystent_glosy: null, asystent_rozmowy: null };
const SERWER = "#/serwer/danaco-nexus";

const otworzPanelNawigacji = async (strona) => {
  await strona.locator("#przycisk-panelu").click();
  await strona.locator("#panel-nawigacji").waitFor({ state: "visible", timeout: 5000 });
};
const otworzOknoNaprawy = async (strona) => {
  await strona.locator(BEZ_DATA.panelAkcji + " button", { hasText: "Uruchom ponownie" }).first().click();
  await strona.locator("#okno-akcji[open]").waitFor({ timeout: 8000 });
};
const otworzSzukanie = async (strona) => {
  await strona.locator("#przycisk-szukaj").click();
  await strona.locator("#szukaj-pole").fill("koszty");
  await strona.locator("#okno-szukaj[open] [role=\"option\"]").first().waitFor({ timeout: 8000 });
};
// „Zaznacz wszystkie” z paska zaznaczania, nie pole w nagłówku tabeli: na telefonie (karty zamiast tabeli) nagłówek jest tylko dla czytników ekranu (przycięty do 1 px),
// więc dotknąć można wyłącznie przycisku paska; ten sam przycisk działa na komputerze.
const otworzOknoZaznaczania = async (strona) => {
  await strona.locator("#widok button" + BEZ_DATA.zaznaczanieLink, { hasText: "Zaznacz wszystkie" }).first().click();
  await strona.locator(BEZ_DATA.zaznaczaniePasekAktywny + " button", { hasText: "Uruchom ponownie" }).first().click();
  await strona.locator("#okno-zaznaczania[open]").waitFor({ timeout: 8000 });
};
// Okno potwierdzenia (klocek confirm) w widoku przykładowym klocków: „Zastosuj zmiany…” z podglądem „było → będzie”.
const otworzOknoPotwierdzenia = async (strona) => {
  await strona.locator('[data-akcja="demo-apply"]').click();
  await strona.locator("#okno-potwierdzenia[open]").waitFor({ timeout: 8000 });
};
const rozwinMenuOpisow = async (strona) => {
  await strona.locator("#widok button[data-opis]").first().hover();
  await strona.locator("#dymek").waitFor({ state: "visible", timeout: 5000 });
};

const otworzWlasciwosci = async (strona) => {
  // Okno „Uprawnienia” (edytor uprawnień) otwiera się z menu wiersza; właściwości pliku to panel szczegółów (?panel=).
  await strona.locator("tr[data-row]").first().locator('[data-akcja="more"]').click();
  await strona.locator('tr[data-row] [role="menuitem"][data-akcja="permissions"]').first().click();
  await strona.locator("#okno-wlasciwosci[open] select").first().waitFor({ timeout: 8000 });
};
const zamknijEdytorZeZmianami = async (strona) => {
  await strona.locator(".cm-content").click();
  await strona.keyboard.press("Control+End");
  await strona.keyboard.type("zmiana");
  await strona.locator(BEZ_DATA.stronaAkcje + ' [data-akcja="more"]').click();
  await strona.locator(BEZ_DATA.stronaAkcje + ' [role="menuitem"][data-akcja="close-tab"]').click();
  await strona.locator("#okno-edytora[open]").waitFor({ timeout: 8000 });
};
// Z menu „+” paska asystenta, a gdy pasek jest schowany — z panelu nawigacji, jak w scenariuszach okna ustawień.
const otworzUstawieniaAsystenta = async (strona) => {
  await strona.locator("#asystent-pasek").waitFor({ timeout: 8000 });
  const plus = strona.locator("#asystent-pasek [data-asystent-plus]");
  if (await plus.isVisible()) {
    await plus.click();
    await strona.locator("#asystent-pasek [data-asystent-menu] button", { hasText: "Ustawienia asystenta" }).click();
  } else {
    await otworzPanelNawigacji(strona);
    await strona.locator("#panel-nawigacji a", { hasText: /^Asystent/ }).click();
  }
  await strona.locator("#ustawienia-asystenta").waitFor({ state: "visible", timeout: 8000 });
  await strona.waitForFunction(() => !document.querySelector("#ustawienia-asystenta [data-stan-zasobu=\"loading\"]"), null, { timeout: 8000 });
};

const MIEJSCE_CONFIG = "#/danaco-config/miejsce/diagnostic%2Fasystent/edycja";
const KONFIGURACJA = SERWER + "/konfiguracja";
const PLIK_KRYTYCZNY = encodeURIComponent("danaco-server-config/accounts/sudoers.d/admin");

const przygotujPodgladConfig = async (strona) => {
  await strona.locator("#form-config-edycja-diagnostic-asystent-model").selectOption("claude-sonnet-5-5");
  await strona.locator("#form-config-edycja-diagnostic-asystent-uprawnienia-tryb").selectOption("plan");
  await strona.locator("summary", { hasText: "Treść sekcji" }).click();
  await strona.locator("#form-config-edycja-diagnostic-asystent-tresc-styl").fill("Krótko i rzeczowo.");
  await strona.locator('[data-section="config-edycja-podglad"] [data-stan-zasobu="ready"]').waitFor({ timeout: 15000 });
};
const otworzOknoZapisuConfig = async (strona) => {
  await przygotujPodgladConfig(strona);
  await strona.locator('[data-form-actions] [data-akcja="apply"]').click();
  await strona.locator('#okno-potwierdzenia[open] [data-akcja="confirm"]').waitFor({ timeout: 10000 });
};
const otworzOknoCofnieciaWersji = async (strona) => {
  await strona.locator('[data-section="config-wersje-danaco-server"] [data-akcja="rollback"]').click();
  await strona.locator('#okno-potwierdzenia[open] [data-akcja="confirm"]').waitFor({ timeout: 10000 });
};
const sprawdzKrytyczny = async (strona) => {
  await strona.locator("textarea[name=tresc]").waitFor({ timeout: 15000 });
  await strona.locator("textarea[name=tresc]").fill((await strona.locator("textarea[name=tresc]").inputValue()) + "# komentarz\n");
  await strona.locator('[data-form-actions] [data-akcja="apply"]').click();
  await strona.locator("#okno-potwierdzenia[open]").waitFor({ timeout: 10000 });
};
const sprawdzWdrozenie = async (strona) => {
  await strona.locator('[data-table="config-repo-deploy"] [data-akcja="deploy-plan"]').first().click();
  await strona.locator("tr[data-detail] " + BEZ_DATA.wdrozenieWynik).waitFor({ timeout: 15000 });
};

// Akcje wskazywane w widoki.json polem `akcja` (wspólne dla widoków wyliczanych ze źródeł).
const AKCJE = { "panel-nawigacji": otworzPanelNawigacji };

const stan = (id, trasa, reszta = {}) => ({ id: "stan-" + id, trasa, ...reszta });
const STANY = [
  stan("logowanie", "#/", { scenariusz: { sesja: "wygasla" }, bezSesji: true, bezCzekaniaNaWidok: true }),
  stan("bez-polaczenia", SERWER + "/uslugi", { plik: "offline.html" }),
  stan("blad-stanu", SERWER + "/procesor", { scenariusz: { stan: "blad" } }),
  stan("okno-naprawy", SERWER + "/uslugi/danaco-nexus-api.service", { przygotuj: otworzOknoNaprawy }),
  stan("okno-wlasciwosci", SERWER + "/pliki/%2Fsrv%2Fdane", { przygotuj: otworzWlasciwosci }),
  stan("okno-szukaj", SERWER + "/uslugi", { przygotuj: otworzSzukanie }),
  stan("okno-skrotow", SERWER + "/uslugi", { przygotuj: async (strona) => { await strona.keyboard.press("Shift+?"); await strona.locator("#okno-skrotow[open]").waitFor({ timeout: 5000 }); } }),
  stan("okno-zaznaczania", SERWER + "/uslugi", { przygotuj: otworzOknoZaznaczania }),
  stan("okno-potwierdzenia", "#/wzorce/potwierdzenie", { przygotuj: otworzOknoPotwierdzenia }),
  stan("okno-edytora-niezapisane", SERWER + "/edycja/%2Fetc%2Fhosts", { przygotuj: zamknijEdytorZeZmianami }),
  stan("okno-ustawien-asystenta", SERWER + "/uslugi", { scenariusz: SCENARIUSZ_ASYSTENTA, przygotuj: otworzUstawieniaAsystenta }),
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
  stan("config-blad-raportu", "#/danaco-config", { scenariusz: { config_raport: "blad" }, przygotuj: (strona) => strona.locator("button", { hasText: "Spróbuj ponownie" }).waitFor({ timeout: 15000 }) }),
  stan("config-pusty-raport", "#/danaco-config/raport", { scenariusz: { config_raport: "pusty" } }),
  stan("config-podglad", MIEJSCE_CONFIG, { przygotuj: przygotujPodgladConfig }),
  stan("config-okno-zapisu", MIEJSCE_CONFIG, { przygotuj: otworzOknoZapisuConfig }),
  stan("config-okno-cofniecia-wersji", "#/danaco-config/wersje", { przygotuj: otworzOknoCofnieciaWersji }),
  stan("konfiguracja-niedostepna", KONFIGURACJA, { scenariusz: { konfiguracja: "niedostepna" } }),
  stan("konfiguracja-ryzyko-zapisu", KONFIGURACJA + "/" + PLIK_KRYTYCZNY + "?karta=edycja", { przygotuj: sprawdzKrytyczny }),
  stan("konfiguracja-wynik-wdrozenia", KONFIGURACJA + "?karta=deployment", { przygotuj: sprawdzWdrozenie }),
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
