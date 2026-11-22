// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze podglądu i edycji repozytorium konfiguracji w prawdziwej przeglądarce na serwerze próbnym API (etap C7: szkielet strony, karty, data-table, form-actions, confirm):
// Scenariusze podglądu i edycji repozytorium konfiguracji w prawdziwej przeglądarce na serwerze próbnym API (szkielet strony, karty, data-table, form-actions, confirm):
// stan i drzewo plików, niezatwierdzone zmiany, plik z różnicami gita (czerwone i zielone), historia pliku i repozytorium z wierszem rozwijanym, edycja z kontrolą, podglądem różnic
// w oknie potwierdzenia, testami i wdrożeniem, potwierdzenie ryzyka, cofnięcie zmiany, plan i wdrożenie katalogu, stany błędu, telefon i axe-core.
// Odpowiedzi pochodzą z pliku konfiguracja.json z prawdziwego repozytorium git (tests/config_data.py).
// Uruchomienie: node configuration-repository.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");
const { dtKlikAkcje } = require("./data-table-helpers.cjs");
const { pomoce } = require("./config-helpers.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const KOD_BRAK_PRZEGLADARKI = 3;
const DANE = JSON.parse(fs.readFileSync(path.join(katalog, "konfiguracja.json"), "utf8"));
const P = pomoce(katalog, port);
const { wynik, licznik, ustaw, pauza, tekst, otworz, bezNadmiaru, zrzut, dostepnosc } = P;
const S = DANE.stale;
const SERWER = "danaco-nexus";
const BAZA = `#/serwer/${SERWER}/konfiguracja`;
const adres = (sciezka, parametry) => BAZA + (sciezka ? "/" + encodeURIComponent(sciezka) : "") + (parametry ? "?" + parametry : "");
const tabela = (strona, klucz) => strona.locator(`[data-table="${klucz}"]`);
const wiersze = (strona, klucz) => tabela(strona, klucz).locator("tr[data-row]");
const sekcja = (strona, klucz) => strona.locator(`[data-section="${klucz}"]`);
const okno = (strona) => strona.locator("#okno-potwierdzenia[open]");
const karta = (strona, nazwa) => strona.locator("[data-karta]", { hasText: nazwa });
const pasek = (strona) => strona.locator("[data-form-actions]");
const tresc = (strona) => strona.locator("textarea[name=tresc]");

async function otworzPlik(przegladarka, sciezka, parametry, opcje) {
  const o = await otworz(przegladarka, adres(sciezka, parametry), opcje);
  await o.strona.locator("[data-karta-pliku]").waitFor({ timeout: 15000 });
  return o;
}

/* Otwiera menu „⋯” wiersza i wybiera pozycję o danym `data-akcja`. */
async function zMenuWiersza(wiersz, akcja) {
  await wiersz.locator("[data-akcja=more]").click();
  await wiersz.locator(`[data-akcja="${akcja}"]`).click();
}

/* Pozycja z menu „Więcej” szkieletu strony. */
async function zMenuStrony(strona, akcja) {
  await strona.locator(".header-strony-akcje [data-akcja=more]").click();
  await strona.locator(`[data-akcja="${akcja}"]`).click();
}

/* Zatwierdza otwarte okno potwierdzenia i czeka, aż się zamknie. */
async function potwierdz(strona, przycisk) {
  await okno(strona).waitFor({ timeout: 15000 });
  await okno(strona).locator('[data-akcja="confirm"]').click();
  await strona.locator("#okno-potwierdzenia[open]").waitFor({ state: "detached", timeout: 20000 }).catch(() => null);
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia[open]"), null, { timeout: 20000 });
}

/* ---------- Przegląd repozytorium ---------- */

async function scenariuszPrzegladu(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, BAZA);
  await strona.locator("[data-config-tree=list]").waitFor({ timeout: 15000 });
  wynik("repozytorium: tytuł i nagłówek", (await strona.title()).includes("Repozytorium konfiguracji") && /Repozytorium konfiguracji/.test(await strona.locator("h1").innerText()));
  const statystyki = await tekst(strona.locator("[data-przegladanie]"));
  wynik("repozytorium: gałąź, niezatwierdzone zmiany i ostatnie zatwierdzenie", /main/.test(statystyki) && /3\s+Niezatwierdzone/i.test(statystyki) && /Zmiana wartości w danych/.test(statystyki), statystyki);
  wynik("repozytorium: ostrzeżenie o niezatwierdzonych zmianach", /niezatwierdzone zmiany \(3\)/.test(await tekst(strona.locator("#widok"))));
  wynik("repozytorium: pozycja w menu stron", await (async () => {
    await strona.locator("#przycisk-panelu").click();
    await strona.locator("#panel-nawigacji").waitFor({ state: "visible" });
    const ok = (await strona.locator('#panel-nawigacji a[aria-current="page"]', { hasText: "Repozytorium konfiguracji" }).count()) === 1;
    await strona.keyboard.press("Escape");
    return ok;
  })());
  wynik("repozytorium: szkielet strony (Wstecz, okruszki, świeżość, akcja główna) i trzy karty w adresie", (await strona.locator('[data-akcja="back"]').count()) === 1 && (await strona.locator(".header-strony-okruszki li").count()) >= 2
    && (await strona.locator('[data-akcja="refresh"]').count()) === 1 && (await strona.locator('[data-akcja="new-file"]').count()) === 1
    && (await strona.locator("[data-karta]").allInnerTexts()).join() === "Przegląd,Historia,Wdrożenie" && (await strona.locator('[data-karta][aria-current="page"]').innerText()) === "Przegląd");
  wynik("drzewo: katalog z liczbą plików i plik główny z oznaczeniem zmiany", /danaco-server-config\s*12/.test(await tekst(strona.locator("[data-config-tree=tree]"))) && (await strona.locator('[data-config-tree=file][href$="README.md"] [data-config-tree=change]').count()) === 1);
  const katalogu = strona.locator("[data-config-tree=folder]", { hasText: "danaco-server-config" });
  wynik("drzewo: katalog zwinięty z aria-expanded", (await katalogu.getAttribute("aria-expanded")) === "false");
  await katalogu.click();
  wynik("drzewo: rozwinięcie pokazuje podkatalogi", (await katalogu.getAttribute("aria-expanded")) === "true" && (await strona.locator("[data-config-tree=folder]", { hasText: /^\s*rules/ }).count()) === 1);
  await strona.locator("[data-akcja=tree-search]").fill("zywy");
  const wyniki = await strona.locator("[data-config-tree=file]").allInnerTexts();
  wynik("drzewo: wyszukiwanie po ścieżce pokazuje pełne ścieżki", wyniki.length === 1 && /rules\/zywy\.conf/.test(wyniki[0]), JSON.stringify(wyniki));
  await strona.locator("[data-akcja=tree-search]").fill("takiego-nie-ma");
  wynik("drzewo: wyszukiwanie bez wyniku", /Żaden plik nie pasuje/.test(await tekst(strona.locator("[data-config-tree=tree]"))));
  await strona.locator("[data-akcja=tree-search]").fill("");
  await strona.locator('[data-akcja="tree-changed"]').click();
  wynik("drzewo: przełącznik „Tylko zmienione” zostawia trzy pliki ze zmianami", (await strona.locator("[data-config-tree=file]").count()) === 3);
  await strona.locator('[data-akcja="tree-changed"]').click();
  const stan = await tekst(sekcja(strona, "config-repo-state"));
  wynik("stan repozytorium: katalog, gałąź, ostatnie zatwierdzenie i odnośnik do strony Git", /Katalog/.test(stan) && /Gałąź\s+main/.test(stan) && /Zmiana wartości w danych/.test(stan)
    && (await sekcja(strona, "config-repo-state").locator('a[href^="#/git/danaco-config?katalog="]').count()) === 1, stan);
  const zmiany = wiersze(strona, "config-repo-changes");
  await zmiany.first().waitFor({ timeout: 10000 });
  const teksty = await zmiany.allInnerTexts();
  wynik("niezatwierdzone: trzy pliki z rodzajem zmiany w tabeli", teksty.length === 3 && teksty.some((x) => /README\.md[\s\S]*Zmieniony/.test(x)) && teksty.some((x) => /Nowy, nieśledzony/.test(x)), JSON.stringify(teksty));
  wynik("niezatwierdzone: filtr rodzaju z licznikami i licznik „3 z 3”", (await strona.locator('[data-filter-list="config-repo-changes"] [data-filter^="rodzaj."]').count()) >= 2 && (await strona.locator('[data-licznik="3/3"]').count()) === 1);
  await strona.locator('[data-filter-list="config-repo-changes"] [data-filter="rodzaj.zmieniony"]').click();
  wynik("niezatwierdzone: wybór rodzaju zawęża listę i trafia do adresu", (await wiersze(strona, "config-repo-changes").count()) < 3 && /f=rodzaj\.zmieniony/.test(await strona.evaluate(() => location.hash)));
  await strona.locator('[data-akcja="list-clear"]').first().click();
  await wiersze(strona, "config-repo-changes").first().locator("[data-akcja=table-toggle]").click();
  await strona.locator("tr[data-detail] [data-differences]").first().waitFor({ timeout: 10000 });
  wynik("niezatwierdzone: wiersz rozwija różnice pliku i zapisuje się w adresie", /row=/.test(await strona.evaluate(() => location.hash)) && (await strona.locator("tr[data-detail] [data-differences=added]").count()) >= 1);
  await dostepnosc(strona, "repozytorium 1366 px");
  await zrzut(strona, "repozytorium-konfiguracji");
  await karta(strona, "Historia").click();
  await wiersze(strona, "config-repo-history-repo").first().waitFor({ timeout: 15000 });
  const wpisow = DANE.historie[""].wpisy.length;
  const historia = await wiersze(strona, "config-repo-history-repo").count();
  wynik("historia repozytorium: zatwierdzenia z autorem i tematem w tabeli", historia === Math.min(wpisow, 15) && /Zmiana wartości w danych/.test(await tekst(wiersze(strona, "config-repo-history-repo").first())), String(historia));
  wynik("historia repozytorium: karta w adresie", /karta=historia/.test(await strona.evaluate(() => location.hash)));
  await wiersze(strona, "config-repo-history-repo").first().locator("[data-akcja=table-toggle]").click();
  await strona.locator("[data-config-history=files] a").first().waitFor({ timeout: 10000 });
  wynik("historia repozytorium: wiersz rozwija pliki zatwierdzenia z liczbą wierszy i odnośnikiem do różnic", /\+1 −1/.test(await tekst(strona.locator("[data-config-history=files]").first())) && (await strona.locator('[data-config-history=files] a[href*="karta=roznice"]').count()) >= 1);
  await zrzut(strona, "repozytorium-konfiguracji-historia");
  wynik("repozytorium: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Plik: treść, różnice, historia ---------- */

async function scenariuszPliku(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworzPlik(przegladarka, S.dokumentacja);
  await strona.locator("[data-config-file=content]").waitFor({ timeout: 15000 });
  const zawartosc = await tekst(strona.locator("[data-config-file=content]"));
  wynik("plik: treść z roboczej wersji", /Dostęp SSH tylko kluczem/.test(zawartosc) && /Zasady serwera/.test(zawartosc), zawartosc);
  wynik("plik: ostrzeżenie o niezatwierdzonych zmianach z odnośnikiem do różnic", /niezatwierdzone zmiany/.test(await tekst(strona.locator("[data-karta-pliku]"))) && (await strona.locator('[data-karta-pliku] a[href*="karta=roznice"]').count()) === 1);
  wynik("plik: pięć kart w szkielecie, bieżąca to Treść", (await strona.locator("[data-karta]").allInnerTexts()).join() === "Treść,Różnice,Historia,Wdrożenie,Edycja" && (await strona.locator('[data-karta][aria-current="page"]').innerText()) === "Treść");
  wynik("plik: Wstecz prowadzi do repozytorium, a akcja główna to Edytuj", (await strona.locator('[data-akcja="back"]').getAttribute("href")) === BAZA && (await strona.locator('[data-akcja="edit-file"]').count()) === 1);
  wynik("plik: fakty o pliku w liście faktów", /Rozmiar/.test(await tekst(strona.locator('[data-fact="size"]'))) && (await strona.locator('[data-fact="places"]').count()) === 1);
  wynik("plik: drzewo rozwija katalogi wskazanego pliku i zaznacza go", (await strona.locator('[data-config-tree=file][aria-current="page"]').count()) === 1 && (await strona.locator('[data-config-tree=file][aria-current="page"]').innerText()).includes("zasady-serwera.md"));
  await karta(strona, "Różnice").click();
  await strona.locator("[data-differences=added]").first().waitFor({ timeout: 10000 });
  const dodany = await tekst(strona.locator("[data-differences=added]").first());
  wynik("różnice: dodany wiersz na zielono ze znakiem „+” i opisem dla czytnika", /\+/.test(dodany) && /dodany wiersz/.test(dodany) && /Dostęp SSH tylko kluczem/.test(dodany), dodany);
  wynik("różnice: licznik zmian i brak „null” w numerach wierszy", /\+1 −0 w 1 zmianie/.test(await tekst(strona.locator("[data-differences-summary]"))) && !/null/.test(await tekst(strona.locator("[data-differences-table]"))));
  const wierszyPrzed = await strona.locator("[data-differences]").count();
  await strona.locator('[data-akcja="diff-full"]').click();
  await strona.waitForFunction((n) => document.querySelectorAll("[data-differences]").length > n, wierszyPrzed, { timeout: 10000 });
  wynik("różnice: przełącznik pokazuje cały plik", (await strona.locator("[data-differences]").count()) > wierszyPrzed && (await strona.locator('[data-akcja="diff-full"]').getAttribute("aria-pressed")) === "true");
  await karta(strona, "Historia").click();
  await wiersze(strona, "config-repo-history-file").first().waitFor({ timeout: 10000 });
  const wpisy = await wiersze(strona, "config-repo-history-file").allInnerTexts();
  wynik("historia pliku: zatwierdzenia dotyczące tylko tego pliku", wpisy.length === DANE.historie[S.dokumentacja].wpisy.length && wpisy.length === 2 && /Konta administracyjne i sekrety/.test(wpisy[0]) && /Dodanie zasad serwera/.test(wpisy[1]), JSON.stringify(wpisy.map((w) => w.slice(0, 80))));
  await wiersze(strona, "config-repo-history-file").first().locator("[data-akcja=table-toggle]").click();
  await strona.locator("tr[data-detail] [data-differences=removed]").first().waitFor({ timeout: 10000 });
  const rozwiniete = await tekst(strona.locator("tr[data-detail]"));
  wynik("historia pliku: wiersz rozwija różnice zatwierdzenia (opis, usunięte i dodane wiersze)", /Zmiana wprowadzona zatwierdzeniem/.test(rozwiniete) && /dwa konta administracyjne/.test(rozwiniete), rozwiniete.slice(0, 300));
  await dtKlikAkcje(wiersze(strona, "config-repo-history-file").first().locator('a[data-akcja="hist-diff"]'));
  await strona.locator("[data-differences=added]").first().waitFor({ timeout: 10000 });
  const zatwierdzenie = await tekst(strona.locator("[data-karta-pliku]"));
  wynik("różnice zatwierdzenia: opis, dodane i usunięte wiersze", /Zmiana wprowadzona zatwierdzeniem/.test(zatwierdzenie) && (await strona.locator("[data-differences=removed]").count()) >= 1 && /dwa konta administracyjne/.test(zatwierdzenie), zatwierdzenie.slice(0, 300));
  await karta(strona, "Historia").click();
  await wiersze(strona, "config-repo-history-file").nth(1).waitFor({ timeout: 10000 });
  await zMenuWiersza(wiersze(strona, "config-repo-history-file").nth(1), "hist-content");
  await strona.locator("[data-config-file=content]").waitFor({ timeout: 10000 });
  const stara = await tekst(strona.locator("[data-karta-pliku]"));
  wynik("treść w starszej wersji: baner z rewizją i brak późniejszych wierszy", /Widzisz plik w rewizji/.test(stara) && !/Hasła trzymamy/.test(stara) && /jedno konto administracyjne/.test(stara) && (await karta(strona, "Edycja").count()) === 0, stara.slice(0, 300));
  await dostepnosc(strona, "plik 1366 px");
  await zrzut(strona, "repozytorium-konfiguracji-plik");
  await kontekst.close();

  const naZywo = await otworzPlik(przegladarka, S.na_zywo);
  await naZywo.strona.locator("[data-config-file=risks]").waitFor({ timeout: 10000 });
  const zywy = await tekst(naZywo.strona.locator("[data-karta-pliku]"));
  wynik("plik dowiązany do systemu: ryzyko „Zmienia system od razu” i plik na serwerze", /Zmienia system od razu/.test(zywy) && /zywy\.conf \(dowiązanie: zmiana działa od razu\)/.test(zywy), zywy.slice(0, 400));
  await naZywo.kontekst.close();

  const brak = await otworzPlik(przegladarka, "danaco-server-config/nie-ma.md");
  await brak.strona.locator("[data-karta-pliku] .message").waitFor({ timeout: 10000 });
  wynik("brak pliku: komunikat zamiast pustej strony", /Takiego pliku nie ma w tej wersji/.test(await tekst(brak.strona.locator("[data-karta-pliku]"))));
  await brak.kontekst.close();
  wynik("plik: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
}

/* ---------- Edycja z zatwierdzeniem ---------- */

async function scenariuszEdycji(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworzPlik(przegladarka, S.ustawienia, "karta=edycja");
  await tresc(strona).waitFor({ timeout: 15000 });
  const poczatkowa = await tresc(strona).inputValue();
  wynik("edycja: pole treści z zawartością pliku i brak zmian w przyklejonym pasku", /x=1/.test(poczatkowa) && (await pasek(strona).getAttribute("data-form-actions")).includes("config-repo-edit") && /Brak zmian/.test(await tekst(pasek(strona))) && (await pasek(strona).locator('[data-akcja="apply"]').getAttribute("aria-disabled")) === "true");
  wynik("edycja: opis zatwierdzenia z propozycją, opcje testów i wdrożenia jako przełączniki", (await strona.locator("input[name=komunikat]").inputValue()) === "Zmiana pliku zwykly.conf" && (await strona.locator("input[name=testy]").count()) === 1 && (await strona.locator("input[name=wdroz]").count()) === 1);
  wynik("edycja: pasek zapisu przyklejony do dołu strony", (await pasek(strona).evaluate((el) => getComputedStyle(el).position)) === "sticky");
  await tresc(strona).fill(poczatkowa + S.dopisek);
  wynik("edycja: wskaźnik niezapisanych zmian pod polem i licznik w pasku", /\+1 −0 w 1 miejscu/.test(await tekst(strona.locator('[data-pole="tresc"]'))) && /1 zmiana/.test(await tekst(pasek(strona))));
  await strona.locator("input[name=komunikat]").fill("Dopisanie zmiennej w");
  await strona.locator("input[name=testy]").check();
  await strona.locator("input[name=wdroz]").check();
  await pasek(strona).locator('[data-akcja="apply"]').click();
  await okno(strona).waitFor({ timeout: 15000 });
  const podglad = await tekst(okno(strona).locator('[data-confirm="preview"]'));
  wynik("potwierdzenie zapisu: podgląd różnic „było → będzie” z dopisanym wierszem", /w=4/.test(podglad) && /Wiersz/.test(podglad), podglad);
  const potwierdzenie = await tekst(okno(strona));
  wynik("potwierdzenie zapisu: plik, opis, kontrola składni, skutki po zapisie i ryzyko wdrożenia", /zwykly\.conf/.test(potwierdzenie) && /Dopisanie zmiennej w/.test(potwierdzenie) && /nie ma/.test(potwierdzenie) && /testy katalogu, wdrożenie/.test(potwierdzenie) && /Wysokie|wysokie/.test(await tekst(okno(strona).locator('[data-confirm="risk"]'))), potwierdzenie);
  await zrzut(strona, "repozytorium-konfiguracji-zapis-potwierdzenie");
  await okno(strona).locator('[data-akcja="confirm-cancel"]').click();
  wynik("potwierdzenie zapisu: Anuluj niczego nie wysyła do usługi", !(await licznik()).config.konfiguracja.some((x) => x.operacja === "zapisz"));
  await pasek(strona).locator('[data-akcja="apply"]').click();
  await potwierdz(strona);
  await strona.locator('[data-section="config-repo-edit-result"]').waitFor({ timeout: 15000 });
  const zapisano = await tekst(strona.locator('[data-section="config-repo-edit-result"]'));
  wynik("zapis: zatwierdzenie na gałęzi, bez wypchnięcia, z wynikiem testów i wdrożenia", /Zapisano plik i zatwierdzono zmianę/.test(zapisano) && /nic nie wypchnięto/.test(zapisano) && /Testy zaliczone/.test(zapisano) && /Zakończone powodzeniem/.test(zapisano), zapisano.slice(0, 500));
  wynik("zapis: wyjście wdrożenia i testów widoczne", /wdroz /.test(zapisano) || (await strona.locator("[data-config-deploy=output]").count()) >= 1);
  const l = await licznik();
  const zapis = l.config.konfiguracja.find((x) => x.operacja === "zapisz");
  wynik("zapis: do usługi poszedł znacznik wersji, opis, testy i wdrożenie", zapis && zapis.sciezka === S.ustawienia && zapis.komunikat === "Dopisanie zmiennej w" && zapis.testy === true && zapis.wdroz === true && /^1760000000\d{3}-1-1-1$/.test(zapis.zmieniono_ns), JSON.stringify(zapis));
  wynik("zapis: po zatwierdzeniu formularz pokazuje świeży stan", /Brak zmian/.test(await tekst(pasek(strona))) && /Bez zmian względem odczytu/.test(await tekst(strona.locator('[data-pole="tresc"]'))));
  await zrzut(strona, "repozytorium-konfiguracji-edycja");
  await kontekst.close();

  const krytyczny = await otworzPlik(przegladarka, S.krytyczny, "karta=edycja");
  const k = krytyczny.strona;
  await tresc(k).waitFor({ timeout: 15000 });
  await tresc(k).fill((await tresc(k).inputValue()) + "# komentarz\n");
  await k.locator("input[name=komunikat]").fill("Komentarz w sudoers");
  await pasek(k).locator('[data-akcja="apply"]').click();
  await okno(k).waitFor({ timeout: 15000 });
  const ryzyko = await tekst(okno(k));
  wynik("plik krytyczny: okno wymaga potwierdzenia ryzyka z opisem, czerwony przycisk i brak pola do zaznaczenia", /Plik krytyczny/.test(ryzyko) && (await okno(k).locator('[data-akcja="confirm"].przycisk-niebezpieczny').count()) === 1 && (await okno(k).locator("input").count()) === 0, ryzyko);
  await zrzut(k, "repozytorium-konfiguracji-ryzyko-zapisu");
  await potwierdz(k);
  await k.locator('[data-section="config-repo-edit-result"]').waitFor({ timeout: 15000 });
  const l2 = await licznik();
  const poPotwierdzeniu = l2.config.konfiguracja.filter((x) => x.operacja === "zapisz").pop();
  wynik("plik krytyczny: do usługi poszło potwierdzenie ścieżką pliku", poPotwierdzeniu.potwierdzam === S.krytyczny, JSON.stringify(poPotwierdzeniu));
  await krytyczny.kontekst.close();

  const bledny = await otworzPlik(przegladarka, S.json, "karta=edycja");
  const b = bledny.strona;
  await tresc(b).waitFor({ timeout: 15000 });
  await tresc(b).fill('{"a": ');
  await b.locator("input[name=komunikat]").fill("Zła składnia");
  await pasek(b).locator('[data-akcja="apply"]').click();
  await okno(b).waitFor({ timeout: 15000 });
  const skladnia = await tekst(okno(b));
  wynik("składnia: błąd JSON z numerem wiersza w oknie i osobny czasownik „Zapisz mimo błędu”", /Zapisać mimo błędu składni/.test(skladnia) && /Błąd \(json\)|Błąd \(/.test(skladnia) && /^zapisz mimo błędu$/i.test(await okno(b).locator('[data-akcja="confirm"]').innerText()), skladnia.slice(0, 400));
  await okno(b).locator('[data-akcja="confirm-cancel"]').click();
  await tresc(b).fill('{"a": 3}\n');
  await b.locator("input[name=testy]").check();
  await pasek(b).locator('[data-akcja="apply"]').click();
  await okno(b).waitFor({ timeout: 15000 });
  await okno(b).locator('[data-akcja="confirm"]').click();
  await okno(b).locator('[data-confirm="error"]').waitFor({ timeout: 15000 });
  wynik("testy nieudane: błąd w oknie, plik wrócił do poprzedniej treści, bez zatwierdzenia", /Testy katalogu nie przeszły/.test(await tekst(okno(b).locator('[data-confirm="error"]'))));
  await okno(b).locator('[data-akcja="confirm-cancel"]').click();
  await b.locator('[data-section="config-repo-edit-result"]').waitFor({ timeout: 10000 });
  const nieudane = await tekst(b.locator('[data-section="config-repo-edit-result"]'));
  wynik("testy nieudane: wynik z wyjściem niezaliczonego testu pod formularzem", /Testy katalogu nie przeszły/.test(nieudane) && /nie powstało zatwierdzenie/.test(nieudane) && /NIEZALICZONY|Kod 1/.test(nieudane), nieudane.slice(0, 400));
  await dostepnosc(b, "edycja pliku 1366 px");
  wynik("edycja: brak błędów skryptu", bledy.length === 0 && krytyczny.bledy.length === 0 && bledny.bledy.length === 0, JSON.stringify([bledy, krytyczny.bledy, bledny.bledy]));
  await bledny.kontekst.close();

  await ustaw();
  const usuwany = await otworzPlik(przegladarka, S.ustawienia, "karta=edycja");
  const u = usuwany.strona;
  await tresc(u).waitFor({ timeout: 15000 });
  await zMenuStrony(u, "delete-file");
  await okno(u).waitFor({ timeout: 10000 });
  const opisUsuniecia = await tekst(okno(u));
  wynik("usunięcie pliku: okno opisuje skutek i cofnięcie, czerwony przycisk, bez pola do wpisania", /Usunąć plik/.test(opisUsuniecia) && /historii/.test(opisUsuniecia) && (await okno(u).locator("input").count()) === 0 && (await okno(u).locator('[data-akcja="confirm"].przycisk-niebezpieczny').count()) === 1, opisUsuniecia);
  await okno(u).locator('[data-akcja="confirm-cancel"]').click();
  wynik("usunięcie pliku: Anuluj zamyka okno i niczego nie wysyła", !(await licznik()).config.konfiguracja.some((x) => x.operacja === "usun"));
  await zMenuStrony(u, "delete-file");
  await potwierdz(u);
  await u.waitForFunction(() => !document.querySelector("textarea[name=tresc]"), null, { timeout: 10000 });
  const usuniecie = (await licznik()).config.konfiguracja.find((x) => x.operacja === "usun");
  wynik("usunięcie pliku: do usługi poszła ścieżka, znacznik wersji i potwierdzenie", !!usuniecie && usuniecie.sciezka === S.ustawienia && /^1760000000\d{3}-1-1-1$/.test(usuniecie.zmieniono_ns || "") && usuniecie.potwierdzam === S.ustawienia && /Usunięcie pliku/.test(usuniecie.komunikat || ""), JSON.stringify(usuniecie));
  await usuwany.kontekst.close();

  const nowy = await otworz(przegladarka, BAZA);
  await nowy.strona.locator("[data-config-tree=list]").waitFor({ timeout: 15000 });
  await nowy.strona.locator('[data-akcja="new-file"]').click();
  await nowy.strona.locator("input[name=path]").fill("../zle");
  await nowy.strona.locator('[data-akcja="new-file-next"]').click();
  wynik("nowy plik: zła ścieżka daje błąd pod polem i nie zmienia adresu", /Podaj ścieżkę względną/.test(await tekst(nowy.strona.locator('[data-pole="path"]'))) && !/karta=edycja/.test(await nowy.strona.evaluate(() => location.hash)));
  await nowy.strona.locator("input[name=path]").fill(S.katalog + "/nowy-plik.conf");
  await nowy.strona.locator('[data-akcja="new-file-next"]').click();
  await tresc(nowy.strona).waitFor({ timeout: 10000 });
  wynik("nowy plik: dobra ścieżka otwiera pustą edycję z opisem „Nowy plik”", (await tresc(nowy.strona).inputValue()) === "" && (await nowy.strona.locator("input[name=komunikat]").inputValue()) === "Nowy plik " + S.katalog + "/nowy-plik.conf" && (await nowy.strona.locator("[data-karta]").count()) === 0);
  await nowy.kontekst.close();
}

/* ---------- Cofnięcie zmiany ---------- */

async function scenariuszCofniecia(przegladarka) {
  await ustaw();
  const { kontekst, strona } = await otworzPlik(przegladarka, S.dokumentacja, "karta=historia");
  await wiersze(strona, "config-repo-history-file").first().waitFor({ timeout: 15000 });
  await zMenuWiersza(wiersze(strona, "config-repo-history-file").first(), "hist-revert");
  await okno(strona).waitFor({ timeout: 10000 });
  const opis = await tekst(okno(strona));
  wynik("cofnięcie: okno z zatwierdzeniem, zakresem i informacją, że cofnięcie to nowe zatwierdzenie", /Cofnąć zmianę/.test(opis) && /Konta administracyjne i sekrety/.test(opis) && /nowym zatwierdzeniem|nowe zatwierdzenie/.test(opis) && (await okno(strona).locator("input").count()) === 0, opis);
  await potwierdz(strona);
  await strona.locator('[data-section="hist|wynik|' + SERWER + "|" + S.dokumentacja + '"]').waitFor({ timeout: 10000 });
  const l = await licznik();
  const cofniecie = l.config.konfiguracja.find((x) => x.operacja === "cofnij");
  wynik("cofnięcie: do usługi poszła rewizja, w wyniku nowe zatwierdzenie", cofniecie && /^[0-9a-f]{40}$/.test(cofniecie.rewizja) && cofniecie.testy === false && cofniecie.wdroz === false && /nowym zatwierdzeniem/.test(await tekst(strona.locator("[data-karta-pliku]"))), JSON.stringify(cofniecie));
  await kontekst.close();

  await ustaw({ konfiguracja_cofnij: "ryzyko" });
  const ryzyko = await otworzPlik(przegladarka, S.dokumentacja, "karta=historia");
  const r = ryzyko.strona;
  await wiersze(r, "config-repo-history-file").first().waitFor({ timeout: 15000 });
  await zMenuWiersza(wiersze(r, "config-repo-history-file").first(), "hist-revert");
  await okno(r).waitFor({ timeout: 10000 });
  await okno(r).locator('[data-akcja="confirm"]').click();
  await r.waitForFunction(() => /Cofnąć mimo ryzyka/.test((document.querySelector("#okno-potwierdzenia") || {}).textContent || ""), null, { timeout: 10000 });
  const drugie = await tekst(okno(r));
  wynik("cofnięcie z ryzykiem: drugie okno z listą ryzyk, czerwony przycisk i bez pola do zaznaczenia", /Cofnąć mimo ryzyka/.test(drugie) && (await okno(r).locator("input").count()) === 0 && (await okno(r).locator('[data-akcja="confirm"].przycisk-niebezpieczny').count()) === 1, drugie);
  await okno(r).locator('[data-akcja="confirm"]').click();
  await r.waitForFunction(() => !document.querySelector("#okno-potwierdzenia[open]"), null, { timeout: 15000 });
  const l2 = await licznik();
  const ostatnie = l2.config.konfiguracja.filter((x) => x.operacja === "cofnij").pop();
  wynik("cofnięcie z ryzykiem: potwierdzenie pełnym skrótem rewizji", ostatnie.potwierdzam === ostatnie.rewizja && /^[0-9a-f]{40}$/.test(ostatnie.potwierdzam), JSON.stringify(ostatnie));
  await ryzyko.kontekst.close();
}

/* ---------- Plan, wdrożenie i testy ---------- */

async function scenariuszWdrozenia(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, BAZA + "?karta=wdrozenie");
  const wiersz = wiersze(strona, "config-repo-deploy").filter({ hasText: S.katalog });
  await wiersz.waitFor({ timeout: 15000 });
  wynik("wdrożenie: katalog z narzędziem wdrożenia, trzynastoma testami i planem „Nie sprawdzono”", /Nie sprawdzono/.test(await tekst(wiersz)) && /\b13\b/.test(await tekst(wiersz)) && /Jest/.test(await tekst(wiersz)));
  await dtKlikAkcje(wiersz.locator('[data-akcja="deploy-plan"]'));
  await strona.locator("tr[data-detail] [data-config-deploy=result]").waitFor({ timeout: 15000 });
  const plan = await tekst(strona.locator("tr[data-detail]"));
  wynik("plan: wynik z wyjściem narzędzia, wiersz rozwinięty w adresie, plakietka „Zgodne”", /Zakończone powodzeniem/.test(plan) && /Plan wdrożenia/.test(plan) && /row=/.test(await strona.evaluate(() => location.hash)) && /Zgodne/.test(await tekst(wiersz)), plan);
  wynik("plan: do usługi poszedł tryb „sprawdz” bez okna potwierdzenia", (await licznik()).config.konfiguracja.some((x) => x.operacja === "wdroz" && x.tryb === "sprawdz") && (await okno(strona).count()) === 0);
  await zMenuWiersza(wiersz, "deploy-run");
  await okno(strona).waitFor({ timeout: 15000 });
  const potwierdzenie = await tekst(okno(strona));
  wynik("wdrożenie: okno z planem, ostrzeżeniem o zmianie systemu, czerwonym przyciskiem i bez pola do zaznaczenia", /Wdrożyć katalog/.test(potwierdzenie) && /Plan/.test(potwierdzenie) && /zmienia działający system/.test(potwierdzenie) && (await okno(strona).locator('[data-akcja="confirm"].przycisk-niebezpieczny').count()) === 1 && (await okno(strona).locator("input").count()) === 0, potwierdzenie);
  await zrzut(strona, "repozytorium-konfiguracji-wdrozenie-potwierdzenie");
  await potwierdz(strona);
  await strona.locator("tr[data-detail] [data-config-deploy=result]", { hasText: "Wdrożenie" }).waitFor({ timeout: 15000 });
  wynik("wdrożenie: wynik z wyjściem i czasem, plan wraca do „Nie sprawdzono”", (await strona.locator("tr[data-detail] [data-config-deploy=output]").count()) === 1 && /Nie sprawdzono/.test(await tekst(wiersz)));
  await ustaw({ konfiguracja_wdroz: "nieudane" });
  await strona.reload();
  const po = wiersze(strona, "config-repo-deploy").filter({ hasText: S.katalog });
  await po.waitFor({ timeout: 15000 });
  await zMenuWiersza(po, "deploy-run");
  await potwierdz(strona);
  await strona.locator("tr[data-detail] [data-config-deploy=result]", { hasText: "Zakończone błędem" }).waitFor({ timeout: 15000 });
  const blad = await tekst(strona.locator("tr[data-detail]"));
  wynik("wdrożenie nieudane: kod błędu i wyjście narzędzia zamiast ogólnego komunikatu", /Zakończone błędem \(kod 3\)/.test(blad) && /nie można zapisać pliku docelowego/.test(blad), blad);
  await strona.locator("tr[data-detail] details[data-config-deploy=set] summary").click();
  await strona.locator("tr[data-detail] details [data-config-deploy=option]", { hasText: "skladnia" }).locator("input").check();
  await zMenuWiersza(po, "deploy-tests");
  await potwierdz(strona);
  await strona.locator("tr[data-detail] [data-config-deploy=result]", { hasText: "Testy" }).waitFor({ timeout: 15000 });
  wynik("testy: wynik z poleceniem i wyjściem", /Testy zaliczone/.test(await tekst(strona.locator("tr[data-detail]"))));
  const l = await licznik();
  const testy = l.config.konfiguracja.find((x) => x.operacja === "testy");
  wynik("testy: do usługi poszła nazwa wybranego testu", testy && testy.nazwy && testy.nazwy.join() === "skladnia", JSON.stringify(testy));
  await ustaw({ konfiguracja_testy: "nieudane" });
  await strona.reload();
  const trzeci = wiersze(strona, "config-repo-deploy").filter({ hasText: S.katalog });
  await trzeci.waitFor({ timeout: 15000 });
  await zMenuWiersza(trzeci, "deploy-tests");
  await potwierdz(strona);
  await strona.locator("tr[data-detail] [data-config-deploy=result]", { hasText: "Testy nie przeszły" }).waitFor({ timeout: 15000 });
  wynik("testy nieudane: wyjście niezaliczonego testu od razu rozwinięte", /NIEZALICZONY wykaz/.test(await tekst(strona.locator("tr[data-detail]"))));
  await dostepnosc(strona, "wdrożenie i testy 1366 px");
  await zrzut(strona, "repozytorium-konfiguracji-wdrozenie");
  wynik("wdrożenie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();

  const plik = await otworzPlik(przegladarka, S.ustawienia, "karta=wdrozenie");
  await plik.strona.locator("[data-section=\"config-repo-deploy-file\"]").waitFor({ timeout: 15000 });
  const kartaPliku = await tekst(plik.strona.locator("[data-karta-pliku]"));
  wynik("karta Wdrożenie pliku: katalog pliku, miejsce na serwerze i tabela z jednym katalogiem", new RegExp(S.katalog).test(kartaPliku) && (await wiersze(plik.strona, "config-repo-deploy-file").count()) === 1, kartaPliku.slice(0, 300));
  await plik.kontekst.close();
}

/* ---------- Stany i telefon ---------- */

async function scenariuszStanow(przegladarka) {
  await ustaw({ konfiguracja: "niedostepna" });
  const { kontekst, strona } = await otworz(przegladarka, BAZA);
  await strona.locator("button", { hasText: "Spróbuj ponownie" }).first().waitFor({ timeout: 15000 });
  wynik("repozytorium niedostępne: komunikat usługi i ponowienie", /nie ma repozytorium konfiguracji/.test(await tekst(strona.locator("#widok"))));
  await ustaw();
  await strona.locator("button", { hasText: "Spróbuj ponownie" }).first().click();
  await strona.locator("[data-config-tree=list]").waitFor({ timeout: 15000 });
  wynik("repozytorium niedostępne: ponowienie przywraca widok", true);
  await kontekst.close();
  const zly = await otworz(przegladarka, BAZA + "/" + encodeURIComponent("../etc/passwd"));
  wynik("zła ścieżka pliku w adresie: strona „Nie ma takiej strony”", /Nie ma takiej strony/.test(await tekst(zly.strona.locator("#widok"))));
  await zly.kontekst.close();
  const nieznany = await otworz(przegladarka, "#/serwer/nie-ma-takiego/konfiguracja");
  wynik("nieznany serwer: komunikat o braku serwera", /nie ma w danych/.test(await tekst(nieznany.strona.locator("#widok"))));
  await nieznany.kontekst.close();
}

async function scenariuszTelefonu(przegladarka) {
  await ustaw();
  const trasy = [BAZA, BAZA + "?karta=historia", BAZA + "?karta=wdrozenie", adres(S.dokumentacja), adres(S.dokumentacja, "karta=roznice"), adres(S.dokumentacja, "karta=historia"), adres(S.dokumentacja, "karta=wdrozenie"), adres(S.ustawienia, "karta=edycja")];
  for (const trasa of trasy) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, trasa, { szerokosc: 400, wysokosc: 800 });
    await strona.locator("h1").waitFor({ timeout: 15000 });
    await strona.waitForFunction(() => !document.querySelector("#widok .loading") && !document.querySelector("#widok [data-stan-zasobu=loading]"), null, { timeout: 15000 });
    await pauza(300);
    wynik("telefon 400 px " + trasa.replace(BAZA, "…") + ": bez poziomego przewijania", await bezNadmiaru(strona));
    wynik("telefon 400 px " + trasa.replace(BAZA, "…") + ": brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
    if (trasa === BAZA || trasa === adres(S.ustawienia, "karta=edycja") || trasa === adres(S.dokumentacja, "karta=historia")) {
      await dostepnosc(strona, "repozytorium 400 px " + trasa.replace(BAZA, "…"));
      await zrzut(strona, "repozytorium-konfiguracji-telefon-" + (trasa === BAZA ? "przeglad" : (trasa.includes("edycja") ? "edycja" : "historia")));
    }
    await kontekst.close();
  }
}

(async () => {
  let przegladarka;
  try {
    przegladarka = await chromium.launch();
  } catch (blad) {
    console.log("POMIN  brak przeglądarki Chromium dla Playwright: " + String(blad.message).split("\n")[0]);
    process.exitCode = KOD_BRAK_PRZEGLADARKI;
    return;
  }
  const nasluch = gniazdo === undefined ? port : "fd:3";
  const wejscia = gniazdo === undefined ? "inherit" : ["inherit", "inherit", "inherit", Number(gniazdo)];
  const serwerProbny = spawn("node", [path.join(__dirname, "stub-api.cjs"), nasluch, path.join(katalog, "stan.json")], { stdio: wejscia });
  const wybrane = process.env.DANACO_SCENARIUSZE ? process.env.DANACO_SCENARIUSZE.split(",") : null;
  try {
    await P.czekajNaSerwerProbny();
    const wszystkie = { scenariuszPrzegladu, scenariuszPliku, scenariuszEdycji, scenariuszCofniecia, scenariuszWdrozenia, scenariuszStanow, scenariuszTelefonu };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
      await P.stub("/_stan", JSON.parse(fs.readFileSync(path.join(katalog, "stan.json"), "utf8")));
      const poczatek = performance.now();
      try {
        await scenariusz(przegladarka);
      } catch (blad) {
        wynik(nazwa + ": scenariusz przerwany wyjątkiem", false, String(blad.stack).split("\n").slice(0, 6).join(" / "));
      }
      console.log(`CZAS  ${nazwa} ${((performance.now() - poczatek) / 1000).toFixed(1)} s`);
    }
  } finally {
    serwerProbny.kill();
    await przegladarka.close();
  }
  const nieudane = P.nieudane();
  console.log(nieudane === 0 ? "\nWszystkie sprawdzenia przeszły." : `\nNieudane sprawdzenia: ${nieudane}.`);
  process.exitCode = nieudane === 0 ? 0 : 1;
})();
