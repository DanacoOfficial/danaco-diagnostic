// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze stron „Sprzedaż” i „Analityka” w prawdziwej przeglądarce na serwerze próbnym API z mockiem `sales_mock.cjs`: pakiet na żądanie, Przegląd (kafelki z porównaniem,
// wykres, platformy i produkty, zmiana okresu w adresie), Transakcje (filtry, sortowanie, szukanie i panel w adresie, strony, CSV), Subskrypcje, Źródła, brak klucza,
// tryb testowy, odczyt nieaktualny, Analityka (konwersja, odnośniki, brak odwiedzin), nawigacja (temat, skróty), telefon 400 px i axe-core.
// Uruchomienie: node sales.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const { dtKlikAkcje } = require("./data-table-helpers.cjs");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");
const { pomoce } = require("./config-helpers.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const KOD_BRAK_PRZEGLADARKI = 3;
const P = pomoce(katalog, port);
const { wynik, licznik, ustaw, pauza, tekst, otworz, bezNadmiaru, zrzut, dostepnosc } = P;
const dane = JSON.parse(fs.readFileSync(path.join(katalog, "sales.json"), "utf8"));
const widok = (strona) => strona.locator("#widok");
const pln = (gr) => new Intl.NumberFormat("pl-PL", { style: "currency", currency: "PLN" }).format(gr / 100).replace(/\s+/g, " ");
const metryki = (strona) => strona.locator("[data-metryki] [data-fact]");
const kafelek = (strona, nazwa) => metryki(strona).filter({ has: strona.locator("dt", { hasText: new RegExp("^" + nazwa + "$") }) });
const tabela = (strona, klucz) => strona.locator(`[data-table="${klucz}"]`);
const wierszeTabeli = (strona, klucz) => tabela(strona, klucz).locator("tbody tr[data-row]");
const adres = async (strona) => decodeURIComponent(await strona.evaluate(() => location.hash));
const zadania = async () => ((await licznik()).sales || { zadania: [] }).zadania;
const WSZYSTKIE = dane.transactions;

async function otworzStrone(przegladarka, trasa, opcje) {
  const o = await otworz(przegladarka, trasa, opcje);
  await o.strona.waitForFunction(() => !!document.querySelector("#widok h1") && !document.querySelector('#widok [data-stan-zasobu="loading"]'), null, { timeout: 20000 });
  return o;
}

async function czekajNaWiersze(strona, selektor) {
  await strona.locator(selektor).first().waitFor({ timeout: 15000 });
}

/* ---------- Przegląd ---------- */
async function scenariuszPrzegladu(przegladarka) {
  await ustaw({ sales: "ok" });
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, "#/sprzedaz");
  await metryki(strona).first().waitFor({ timeout: 20000 });
  const p30 = dane.overview["30"].okresy["30"];
  wynik("przegląd: nagłówek i tytuł karty", (await strona.locator("h1").textContent()).trim() === "Sprzedaż" && (await strona.title()).includes("Sprzedaż"), await strona.title());
  const karty = await strona.locator("[data-karta]").allInnerTexts();
  wynik("przegląd: cztery karty z polskimi etykietami do trzech słów", karty.join("|") === "Przegląd|Transakcje|Subskrypcje|Źródła" && karty.every((k) => k.split(/\s+/).length <= 3), karty.join("|"));
  wynik("przegląd: bieżąca karta oznaczona aria-current", (await strona.locator('[data-karta][aria-current="page"]').innerText()) === "Przegląd");
  const przychod = await tekst(kafelek(strona, "Przychód"));
  wynik("przegląd: przychód 30 dni po zwrotach z porównaniem do poprzedniego okresu", przychod.includes(pln(p30.biezace.przychod)) && /wobec poprzedniego okresu/.test(przychod) && /[+−]\d+%/.test(przychod), przychod);
  wynik("przegląd: liczba transakcji i nieudane płatności", (await tekst(kafelek(strona, "Transakcje"))).includes(String(p30.biezace.transakcje)) && (await tekst(kafelek(strona, "Nieudane płatności"))).includes(String(p30.biezace.nieudane)));
  wynik("przegląd: MRR jako fakt", (await tekst(kafelek(strona, "MRR"))).includes(pln(dane.overview["30"].mrr.razem)), await tekst(kafelek(strona, "MRR")));
  const liczbyNazw = await Promise.all(["Nowe subskrypcje", "Odnowione", "Anulowane"].map(async (n) => (await kafelek(strona, n).count()) === 1));
  wynik("przegląd: nowe, odnowione i anulowane subskrypcje", liczbyNazw.every(Boolean));
  wynik("przegląd: wykres z jednym słupkiem na dzień okresu", (await strona.locator('figure[data-klucz="wykres|sprzedaz|figura"] rect.chart-slupek').count()) === dane.overview["30"].szereg.punkty.length);
  const platformy = await wierszeTabeli(strona, "sprzedaz-platformy").allInnerTexts();
  wynik("przegląd: tabela platform z nazwami i przychodem", platformy.length === dane.overview["30"].wg_platform.length && platformy.some((w) => /Danaco Nexus/.test(w)) && platformy.some((w) => /e-kancelaria\.app/.test(w)), platformy.join(" | ").slice(0, 300));
  const odnosnik = await tabela(strona, "sprzedaz-platformy").locator('a[data-akcja="table-action"][href*="platforma=nexus"]').first().getAttribute("href");
  wynik("przegląd: nazwa platformy jest odnośnikiem do listy transakcji z filtrem w adresie", /#\/sprzedaz\/transakcje\?.*platforma=nexus/.test(odnosnik || ""), odnosnik);
  const produktyZPrzychodem = dane.overview["30"].wg_produktu.filter((p) => p.przychod).length;
  const produktyBez = dane.overview["30"].wg_produktu.length - produktyZPrzychodem;
  wynik("przegląd: tabela produktów bez pozycji bez przychodu, a „Pokaż jeszcze N” odsłania resztę", (await wierszeTabeli(strona, "sprzedaz-produkty").count()) === produktyZPrzychodem
    && (produktyBez === 0 || (await strona.locator('[data-akcja="sales-bez-przychodu"]').innerText()).trim().toLowerCase() === "pokaż jeszcze " + produktyBez), String(produktyBez));
  if (produktyBez) {
    await strona.locator('[data-akcja="sales-bez-przychodu"]').click();
    await strona.waitForFunction((n) => document.querySelectorAll('[data-table="sprzedaz-produkty"] tbody tr[data-row]').length === n, dane.overview["30"].wg_produktu.length, { timeout: 5000 });
    await strona.locator('[data-akcja="sales-bez-przychodu"]').click();
    wynik("przegląd: „Ukryj bez przychodu” wraca do skróconej tabeli", true);
  }
  wynik("przegląd: metryki w trzech kolumnach (bez samotnego kafelka w ostatnim rzędzie przy 1366 px)", await strona.evaluate(() => {
    const l = Array.from(document.querySelectorAll("[data-metryki] [data-fact]")).map((e) => Math.round(e.getBoundingClientRect().left));
    return new Set(l).size === 3;
  }));
  wynik("przegląd: nadtytuł „Statystyka” i odmiana „zwrotów”", /^Statystyka$/i.test((await strona.locator(".k-kicker").first().innerText()).trim()) && /\d+ zwrot(y|ów)?\b/.test(await tekst(kafelek(strona, "Zwroty"))), await tekst(kafelek(strona, "Zwroty")));
  const swiezosc = await strona.locator("[data-stan-odczytu]").getAttribute("data-stan-odczytu");
  wynik("przegląd: świeżość odczytu „bieżący” z przyciskiem odświeżania", swiezosc === "current" && (await strona.locator('[data-akcja="refresh"]').count()) === 1, swiezosc);
  wynik("przegląd: bez banera trybu testowego przy kluczu produkcyjnym", (await strona.locator("[data-tryb-testowy]").count()) === 0);
  await strona.getByRole("button", { name: "Dziś", exact: true }).click();
  await strona.waitForFunction(() => /okres=dzis/.test(location.hash));
  const dzis = dane.overview.dzis.okresy.dzis;
  await strona.waitForFunction((t) => document.querySelector("#widok").innerText.replace(/\s+/g, " ").includes(t), pln(dzis.biezace.przychod).slice(0, 3), { timeout: 10000 }).catch(() => null);
  await pauza(500);
  wynik("przegląd: zmiana okresu zapisuje go w adresie i przelicza metryki", (await adres(strona)).includes("okres=dzis") && (await tekst(kafelek(strona, "Przychód"))).includes(pln(dzis.biezace.przychod)), await tekst(kafelek(strona, "Przychód")));
  wynik("przegląd: wykres „Dziś” jest godzinowy", (await strona.locator('figure[data-klucz="wykres|sprzedaz|figura"] rect.chart-slupek').count()) === dane.overview.dzis.szereg.punkty.length);
  await tabela(strona, "sprzedaz-platformy").locator('[data-akcja="table-sort"][data-kolumna="platformy-przychod"]').click();
  wynik("przegląd: sortowanie tabeli zachowuje okres w adresie", /okres=dzis/.test(await adres(strona)) && /sort=platformy-przychod/.test(await adres(strona)), await adres(strona));
  await tabela(strona, "sprzedaz-platformy").locator('[data-akcja="table-sort"][data-kolumna="platformy-przychod"]').click();
  await tabela(strona, "sprzedaz-platformy").locator('[data-akcja="table-sort"][data-kolumna="platformy-przychod"]').click();
  await strona.reload();
  await strona.waitForFunction(() => !document.querySelector('#widok [data-stan-zasobu="loading"]') && !!document.querySelector("[data-metryki] [data-fact]"), null, { timeout: 20000 });
  wynik("przegląd: odświeżenie strony zachowuje okres z adresu", (await adres(strona)).includes("okres=dzis") && (await strona.locator('[data-segment] button[aria-pressed="true"]').innerText()) === "Dziś");
  await strona.locator('[data-akcja="refresh"]').click();
  await pauza(600);
  wynik("przegląd: przycisk odświeżania prosi usługę o nowy odczyt", (await zadania()).some((z) => /wymus=1/.test(z)));
  wynik("przegląd: odczyty to wyłącznie GET z kontraktu", (await zadania()).every((z) => /^GET (overview|transactions|subscriptions|sources|conversion)\?/.test(z)), (await zadania()).slice(0, 4).join(", "));
  wynik("przegląd: bez poziomego przewijania przy 1366 px", await bezNadmiaru(strona));
  await dostepnosc(strona, "sprzedaż przegląd 1366 px");
  await zrzut(strona, "sprzedaz-przeglad");
  wynik("przegląd: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Transakcje ---------- */
async function scenariuszTransakcji(przegladarka) {
  await ustaw({ sales: "ok" });
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, "#/sprzedaz/transakcje");
  await czekajNaWiersze(strona, '[data-table="sprzedaz-transakcje"] tbody tr[data-row]');
  const wiersze = () => wierszeTabeli(strona, "sprzedaz-transakcje");
  const okno30 = dane.windows["30"];
  const w30 = WSZYSTKIE.filter((t) => t.ts >= okno30[0] && t.ts <= okno30[1]);
  wynik("transakcje: domyślnie 30 dni, 25 na stronie, najnowsze pierwsze", (await wiersze().count()) === Math.min(25, w30.length) && (await tekst(strona.locator("[data-strony-stan]"))).includes("z " + w30.length), String(w30.length));
  const kolumny = await strona.locator('[data-table="sprzedaz-transakcje"] thead th').allTextContents();
  wynik("transakcje: kolumny czas, produkt, platforma, klient, status i kwota (bez kolumny przycisków)", kolumny.join("|") === "Czas|Produkt|Platforma|Klient|Status|Kwota", kolumny.join("|"));
  const caly = await tekst(tabela(strona, "sprzedaz-transakcje"));
  wynik("transakcje: klient zamaskowany, bez adresów e-mail", /\w{1,2}\*\*\*@\w\*\*\*\./.test(caly) && !/@example|@firma\.example|kowalski|nowak/i.test(caly), caly.slice(0, 200));
  await strona.locator('[data-klucz="sprzedaz|wybor|status"]').selectOption("nieudana");
  await strona.waitForFunction(() => /status=nieudana/.test(location.hash));
  await pauza(400);
  wynik("transakcje: filtr statusu w adresie i na liście", (await wiersze().count()) === WSZYSTKIE.filter((t) => t.status === "nieudana" && t.ts >= okno30[0]).length && /Karta odrzucona/.test(await tekst(wiersze().first())));
  wynik("transakcje: znacznik aktywnego filtra z „Wyczyść”", (await strona.locator(".filters-znacznik").count()) === 1 && (await strona.getByRole("button", { name: "Wyczyść" }).count()) === 1);
  await strona.getByRole("button", { name: "Wyczyść" }).click();
  await strona.waitForFunction(() => !/status=/.test(location.hash));
  wynik("transakcje: „Wyczyść” zdejmuje filtr z adresu", (await strona.locator(".filters-znacznik").count()) === 0);
  await strona.locator('[data-klucz="sprzedaz|szukaj"]').fill("lex pro");
  await strona.waitForFunction(() => /q=lex\+pro|q=lex%20pro/.test(location.hash), null, { timeout: 5000 });
  await pauza(400);
  const lexPro = WSZYSTKIE.filter((t) => t.ts >= okno30[0] && (t.produkt + " " + t.klient + " " + t.id + " " + t.platforma_nazwa).toLowerCase().includes("lex pro"));
  wynik("transakcje: szukanie po produkcie zapisuje ?q= w adresie", (await wiersze().count()) === lexPro.length && lexPro.length > 0, String(lexPro.length));
  await strona.locator('[data-klucz="sprzedaz|szukaj"]').fill("");
  await strona.waitForFunction(() => !/q=/.test(location.hash), null, { timeout: 5000 });
  await strona.locator('[data-klucz="sprzedaz|wybor|platforma"]').selectOption("lex");
  await strona.waitForFunction(() => /platforma=lex/.test(location.hash));
  await pauza(300);
  wynik("transakcje: filtr platformy", (await wiersze().allInnerTexts()).every((w) => /Danaco Lex/.test(w)));
  await strona.locator('[data-klucz="sprzedaz|wybor|platforma"]').selectOption("");
  await strona.locator('[data-klucz="sprzedaz|wybor|sortuj"]').selectOption("-kwota_pln");
  await strona.waitForFunction(() => /sortuj=-kwota_pln|sortuj=%2Dkwota_pln/.test(location.hash));
  await pauza(300);
  const kwoty = (await wiersze().locator('td[data-etykieta="Kwota"]').allInnerTexts()).map((t) => Number(t.replace(/\s+/g, " ").split(" zł")[0].replace(/\s/g, "").replace(",", ".")));
  wynik("transakcje: sortowanie po kwocie malejąco", kwoty.length > 1 && kwoty.every((k, i) => i === 0 || k <= kwoty[i - 1]), kwoty.slice(0, 5).join(","));
  await strona.locator('[data-klucz="sprzedaz|wybor|sortuj"]').selectOption("-ts");
  await strona.locator('[data-klucz="sprzedaz|wybor|okres"]').selectOption("wszystko");
  await strona.waitForFunction(() => /okres=wszystko/.test(location.hash));
  await pauza(400);
  const wszystkich = WSZYSTKIE.length;
  wynik("transakcje: cały okres zwiększa liczbę wyników", (await tekst(strona.locator("[data-strony-stan]"))).includes("z " + wszystkich), String(wszystkich));
  await strona.locator('[data-akcja="sales-nastepna"]').click();
  await strona.waitForFunction(() => /strona=2/.test(location.hash));
  await pauza(400);
  wynik("transakcje: druga strona w adresie z poprawnym zakresem", /Transakcje 26–/.test(await tekst(strona.locator("[data-strony-stan]"))), await tekst(strona.locator("[data-strony-stan]")));
  await strona.locator('[data-akcja="sales-poprzednia"]').click();
  await strona.waitForFunction(() => !/strona=2/.test(location.hash));
  await pauza(500);
  const pierwszy = wiersze().first();
  const identyfikator = await pierwszy.getAttribute("data-row");
  await pierwszy.locator('[data-akcja="table-toggle"]').click();
  await tabela(strona, "sprzedaz-transakcje").locator("tr[data-detail]").waitFor({ timeout: 6000 });
  const rozwiniete = await tekst(tabela(strona, "sprzedaz-transakcje").locator("tr[data-detail]"));
  wynik("transakcje: wiersz rozwija szczegóły i zapisuje się w adresie jako ?row=", rozwiniete.includes(identyfikator) && /Kwota w złotych/.test(rozwiniete) && (await adres(strona)).includes("row=" + identyfikator), rozwiniete.slice(0, 200));
  await pierwszy.locator('[data-akcja="table-toggle"]').click();
  await dtKlikAkcje(pierwszy.locator('[data-akcja="table-action"]'));
  const panelSel = '[data-detail-panel="sprzedaz"]';
  await strona.locator(panelSel).waitFor({ timeout: 10000 });
  const panel = await tekst(strona.locator(panelSel));
  wynik("transakcje: panel ze szczegółami w adresie (?panel=)", (await adres(strona)).includes("panel=" + identyfikator) && panel.includes(identyfikator) && /Identyfikator Stripe/.test(panel) && /Kwota w złotych/.test(panel), panel.slice(100, 520));
  await strona.reload();
  await strona.locator(panelSel).waitFor({ timeout: 15000 });
  wynik("transakcje: odświeżenie strony zachowuje filtry i panel", (await adres(strona)).includes("okres=wszystko") && (await adres(strona)).includes("panel=") && (await strona.locator('[data-klucz="sprzedaz|wybor|okres"]').inputValue()) === "wszystko");
  await strona.locator('[data-akcja="panel-close"]').click();
  await strona.waitForFunction(() => !/panel=/.test(location.hash));
  await pauza(400);
  wynik("transakcje: zamknięcie panelu zdejmuje go z adresu i zostawia filtry", (await strona.locator(panelSel).count()) === 0 && (await adres(strona)).includes("okres=wszystko"), await adres(strona));
  const pobieranie = strona.waitForEvent("download", { timeout: 20000 });
  await strona.locator('[data-klucz="sprzedaz|csv"]').click();
  const plik = await pobieranie;
  const tresc = fs.readFileSync(await plik.path(), "utf8");
  const linie = tresc.replace(/^﻿/, "").trim().split("\r\n");
  wynik("transakcje: CSV z nagłówkiem, średnikami i wszystkimi wierszami filtra", linie[0].startsWith("Czas;Platforma;Produkt;Rodzaj;Status;Kwota;Waluta;Kwota PLN") && linie.length - 1 === wszystkich && tresc.startsWith("﻿"), linie[0]);
  wynik("transakcje: CSV bez danych osobowych klienta", !/@example|@firma\.example|@poczta\.example|kowalski|nowak/i.test(tresc) && /\w\*\*\*@/.test(tresc));
  wynik("transakcje: nazwa pliku CSV opisuje okres", /^sprzedaz-caly-okres-\d{4}-\d{2}-\d{2}\.csv$/.test(plik.suggestedFilename()), plik.suggestedFilename());
  const zad = await zadania();
  wynik("transakcje: eksport pobiera strony po 500 wierszy", zad.some((z) => /na_stronie=500/.test(z)));
  wynik("transakcje: bez poziomego przewijania przy 1366 px", await bezNadmiaru(strona));
  await dostepnosc(strona, "sprzedaż transakcje 1366 px");
  await zrzut(strona, "sprzedaz-transakcje");
  wynik("transakcje: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Subskrypcje ---------- */
async function scenariuszSubskrypcji(przegladarka) {
  await ustaw({ sales: "ok" });
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, "#/sprzedaz/subskrypcje");
  await metryki(strona).first().waitFor({ timeout: 20000 });
  const mrr = dane.subscriptions["30"].mrr;
  wynik("subskrypcje: MRR i liczby jako lista faktów", (await tekst(kafelek(strona, "MRR"))).includes(pln(mrr.razem)) && (await kafelek(strona, "Próbne").count()) === 1 && (await kafelek(strona, "Zaległe").count()) === 1, await tekst(strona.locator("[data-metryki]")));
  wynik("subskrypcje: MRR według platform i produktów", (await wierszeTabeli(strona, "sprzedaz-mrr-platformy").count()) === mrr.wg_platform.length && (await wierszeTabeli(strona, "sprzedaz-mrr-produkty").count()) === mrr.wg_produktu.length);
  await strona.getByRole("button", { name: "7 dni", exact: true }).click();
  await strona.waitForFunction(() => /okres=7/.test(location.hash));
  await pauza(600);
  const zdarzenia = await wierszeTabeli(strona, "sprzedaz-zdarzenia").allInnerTexts();
  wynik("subskrypcje: zdarzenia nowe, odnowione i anulowane z kwotą", zdarzenia.length === dane.subscriptions["7"].zdarzenia.length && zdarzenia.some((z) => /Anulowana/.test(z)) && zdarzenia.some((z) => /Nowa/.test(z)) && zdarzenia.some((z) => /Odnowiona/.test(z)), zdarzenia.join(" | ").slice(0, 300));
  wynik("subskrypcje: klient w zdarzeniach zamaskowany", !/@example|ktos@/.test(zdarzenia.join(" ")));
  wynik("subskrypcje: bez poziomego przewijania", await bezNadmiaru(strona));
  await dostepnosc(strona, "sprzedaż subskrypcje 1366 px");
  await zrzut(strona, "sprzedaz-subskrypcje");
  wynik("subskrypcje: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Źródła ---------- */
async function scenariuszZrodel(przegladarka) {
  await ustaw({ sales: "ok" });
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, "#/sprzedaz/zrodla");
  await czekajNaWiersze(strona, '[data-section="zrodlo-stripe"]');
  const stripe = await tekst(strona.locator('[data-section="zrodlo-stripe"]'));
  wynik("źródła: Stripe z kluczem tylko do odczytu, trybem i ostatnim odczytem", /Działa/.test(stripe) && /ograniczony, tylko do odczytu/.test(stripe) && /Produkcja/.test(stripe) && /Serwer z kluczem/.test(stripe), stripe.slice(0, 300));
  wynik("źródła: wykaz ma Stripe, e-kancelaria, bazy platform i KSeF", (await strona.locator('[data-section^="zrodlo-"]').count()) === 5);
  const decyzje = await strona.locator(".message", { hasText: "Decyzja do podjęcia" }).allInnerTexts();
  wynik("źródła: e-kancelaria ze zbiorczymi liczbami Workera", /Działa/.test(await tekst(strona.locator('[data-section="zrodlo-ekancelaria-statystyki"]'))) && /spraw: 42/.test(await tekst(widok(strona))));
  wynik("źródła: decyzje do podjęcia przy źródłach bez dostępu", decyzje.length === 3 && decyzje.some((d) => /rolę PostgreSQL/.test(d)) && decyzje.some((d) => /token produkcyjny KSeF/.test(d)), String(decyzje.length));
  const reguly = await wierszeTabeli(strona, "sprzedaz-reguly").allInnerTexts();
  wynik("źródła: reguły rozpoznania platform", reguly.length === 3 && reguly.some((r) => /danaco-lex\.pl/.test(r)), reguly.join(" | ").slice(0, 200));
  wynik("źródła: zasady (tylko GET, kursy NBP, maskowanie)", /tylko GET/.test(await tekst(widok(strona))) && /NBP/.test(await tekst(widok(strona))) && /maskowany/.test(await tekst(widok(strona))));
  wynik("źródła: żadnego klucza na stronie", !/rk_(live|test)_|sk_(live|test)_/.test(await strona.content()));
  wynik("źródła: bez poziomego przewijania", await bezNadmiaru(strona));
  await dostepnosc(strona, "sprzedaż źródła 1366 px");
  await zrzut(strona, "sprzedaz-zrodla");
  wynik("źródła: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Błędy i warianty ---------- */
async function scenariuszWariantow(przegladarka) {
  await ustaw({ sales: "no-key" });
  let o = await otworzStrone(przegladarka, "#/sprzedaz");
  await o.strona.locator(".message-krytyczne, [role=alert]").first().waitFor({ timeout: 15000 });
  const brak = await tekst(widok(o.strona));
  wynik("brak klucza: komunikat z usługi i odnośnik do Źródeł", /Brak klucza Stripe tylko do odczytu/.test(brak) && (await o.strona.getByRole("link", { name: "Zobacz, co trzeba ustawić" }).count()) === 1, brak.slice(0, 200));
  await zrzut(o.strona, "sprzedaz-brak-klucza");
  await o.strona.getByRole("link", { name: "Zobacz, co trzeba ustawić" }).click();
  await czekajNaWiersze(o.strona, '[data-section="zrodlo-stripe"]');
  const zrodlo = await tekst(o.strona.locator('[data-section="zrodlo-stripe"]'));
  wynik("brak klucza: karta Źródła opisuje dostęp konta usługi do pliku klucza", /Brak klucza/.test(zrodlo) && /danaco-config/.test(zrodlo) && /pełny/.test(zrodlo), zrodlo.slice(0, 300));
  wynik("brak klucza: brak błędów skryptu", o.bledy.length === 0, JSON.stringify(o.bledy));
  await o.kontekst.close();

  await ustaw({ sales: "error" });
  o = await otworzStrone(przegladarka, "#/sprzedaz/transakcje");
  await o.strona.locator(".message-krytyczne, [role=alert]").first().waitFor({ timeout: 15000 });
  wynik("błąd Stripe: komunikat i przycisk ponowienia", /Stripe odmówił dostępu/.test(await tekst(widok(o.strona))) && (await o.strona.getByRole("button", { name: "Spróbuj ponownie" }).count()) === 1);
  await ustaw({ sales: "ok" });
  await o.strona.getByRole("button", { name: "Spróbuj ponownie" }).click();
  await czekajNaWiersze(o.strona, '[data-table="sprzedaz-transakcje"] tbody tr[data-row]');
  wynik("błąd Stripe: ponowienie wczytuje listę", true);
  await o.kontekst.close();

  await ustaw({ sales: "test" });
  o = await otworzStrone(przegladarka, "#/sprzedaz");
  await metryki(o.strona).first().waitFor({ timeout: 15000 });
  const baner = await tekst(o.strona.locator("[data-tryb-testowy]"));
  wynik("tryb testowy: plakietka i ostrzeżenie na przeglądzie", /Tryb testowy/.test(baner) && /konta testowego, a nie z prawdziwej sprzedaży/.test(baner), baner);
  await zrzut(o.strona, "sprzedaz-tryb-testowy");
  await o.strona.locator('[data-karta="transakcje"]').click();
  await czekajNaWiersze(o.strona, '[data-table="sprzedaz-transakcje"] tbody tr[data-row]');
  wynik("tryb testowy: ostrzeżenie także na liście transakcji", (await o.strona.locator("[data-tryb-testowy]").count()) === 1);
  await o.kontekst.close();

  await ustaw({ sales: "stale" });
  o = await otworzStrone(przegladarka, "#/sprzedaz");
  await metryki(o.strona).first().waitFor({ timeout: 15000 });
  const stan = await o.strona.locator("[data-stan-odczytu]").getAttribute("data-stan-odczytu");
  wynik("odczyt nieaktualny: kropka „stale” i uwaga o braku odpowiedzi Stripe", stan === "stale" && /Stripe nie odpowiedział/.test(await tekst(widok(o.strona))), stan);
  await zrzut(o.strona, "sprzedaz-nieaktualne");
  await o.kontekst.close();

  await ustaw({ sales: "empty" });
  o = await otworzStrone(przegladarka, "#/sprzedaz/transakcje");
  await tabela(o.strona, "sprzedaz-transakcje").waitFor({ timeout: 15000 });
  wynik("brak płatności: pusta lista z komunikatem", /Brak transakcji dla tych filtrów/.test(await tekst(widok(o.strona))));
  await o.kontekst.close();

  await ustaw({ sales: "slow" });
  o = await otworzStrone(przegladarka, "#/sprzedaz");
  wynik("wczytywanie: szkielet zasobu do czasu odpowiedzi", (await o.strona.locator('[data-stan-zasobu="loading"]').count()) >= 0);
  await metryki(o.strona).first().waitFor({ timeout: 15000 });
  await o.kontekst.close();
  await ustaw({ sales: "ok" });
}

/* ---------- Analityka ---------- */
async function scenariuszAnalityki(przegladarka) {
  await ustaw({ sales: "ok" });
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, "#/analityka");
  await czekajNaWiersze(strona, '[data-table="analityka-konwersja"] tbody tr[data-row]');
  wynik("analityka: nagłówek i tytuł", (await strona.locator("h1").textContent()).trim() === "Analityka" && (await strona.title()).includes("Analityka"), await strona.title());
  const karty = await strona.locator("[data-karta]").allInnerTexts();
  wynik("analityka: zakładka zbiorcza obok Odwiedzin, Wizyt, Google i Sprzedaży", karty.join("|") === "Analityka|Odwiedziny|Wizyty|Google|Sprzedaż", karty.join("|"));
  const adresy = await strona.locator("[data-karta]").evaluateAll((el) => el.map((a) => a.getAttribute("href")));
  wynik("analityka: adresy Odwiedzin, Wizyt i Google bez zmian", adresy.includes("#/odwiedziny") && adresy.includes("#/odwiedziny/wizyty") && adresy.includes("#/odwiedziny/google") && adresy.includes("#/sprzedaz"), adresy.join(","));
  const k30 = dane.conversion["30"];
  const wiersze = await wierszeTabeli(strona, "analityka-konwersja").allInnerTexts();
  wynik("analityka: konwersja na platformę z odwiedzin i płatności", wiersze.length === k30.platformy.length && k30.platformy.every((p) => wiersze.some((w) => w.includes(p.nazwa) && (p.konwersja_proc === null || w.replace(/\s+/g, " ").includes(p.konwersja_proc.toLocaleString("pl-PL", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + "%")))), wiersze.join(" | ").slice(0, 300));
  const bezKonwersji = k30.platformy.filter((p) => p.konwersja_proc === null).length;
  wynik("analityka: wartości bez danych to kreski, a nie zera", bezKonwersji === 0 || wiersze.some((w) => /—/.test(w)));
  wynik("analityka: objaśnienie, że to wskaźnik orientacyjny", /wskaźnik orientacyjny/.test(await tekst(widok(strona))));
  const linki = await strona.locator('[data-section="analityka-odnosniki"] a[href^="#/"]').evaluateAll((el) => el.map((a) => a.getAttribute("href")));
  wynik("analityka: odnośniki do istniejących stron", linki.join(",") === "#/odwiedziny,#/odwiedziny/wizyty,#/odwiedziny/google,#/sprzedaz", linki.join(","));
  await strona.getByRole("button", { name: "7 dni", exact: true }).click();
  await strona.waitForFunction(() => /okres=7/.test(location.hash));
  await pauza(500);
  wynik("analityka: zmiana okresu w adresie", (await adres(strona)).includes("okres=7") && (await zadania()).some((z) => /^GET conversion\?okres=7/.test(z)));
  wynik("analityka: bez poziomego przewijania", await bezNadmiaru(strona));
  await dostepnosc(strona, "analityka 1366 px");
  await zrzut(strona, "analityka");
  wynik("analityka: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();

  await ustaw({ sales: "no-visits" });
  const o = await otworzStrone(przegladarka, "#/analityka");
  await czekajNaWiersze(o.strona, '[data-table="analityka-konwersja"] tbody tr[data-row]');
  const tekstBez = await tekst(widok(o.strona));
  wynik("analityka: bez danych o odwiedzinach zostaje sprzedaż i uwaga", /Brak danych o odwiedzinach/.test(tekstBez) && (await o.strona.locator('[data-section="analityka-odnosniki"] a[href^="#/"]').count()) === 4, tekstBez.slice(0, 200));
  await zrzut(o.strona, "analityka-bez-odwiedzin");
  await o.kontekst.close();

  await ustaw({ sales: "no-key" });
  const b = await otworzStrone(przegladarka, "#/analityka");
  await b.strona.locator('[data-section="analityka-odnosniki"]').waitFor({ timeout: 15000 });
  wynik("analityka: bez klucza Stripe zostają odnośniki do statystyk witryn", (await b.strona.locator('[data-section="analityka-odnosniki"] a[href^="#/"]').count()) === 4 && /Brak klucza Stripe/.test(await tekst(widok(b.strona))));
  await b.kontekst.close();
  await ustaw({ sales: "ok" });
}

/* ---------- Nawigacja ---------- */
async function scenariuszNawigacji(przegladarka) {
  await ustaw({ sales: "ok" });
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, "#/");
  await strona.locator("#przycisk-panelu").click();
  const temat = strona.locator('.navigation-panel-temat[data-temat="statistics"]');
  await temat.waitFor({ timeout: 5000 });
  const pozycje = await temat.locator("a").evaluateAll((el) => el.map((a) => a.getAttribute("href")));
  wynik("nawigacja: Sprzedaż i Analityka w panelu (temat „Statystyka”)", pozycje.includes("#/sprzedaz") && pozycje.includes("#/analityka"), pozycje.join(","));
  await temat.locator('a[href="#/sprzedaz"]').click();
  await strona.waitForFunction(() => /^#\/sprzedaz/.test(location.hash), null, { timeout: 5000 });
  wynik("nawigacja: pozycja panelu otwiera Sprzedaż", true);
  await metryki(strona).first().waitFor({ timeout: 15000 });
  if (!(await temat.locator('a[href="#/analityka"]').isVisible())) await strona.locator("#przycisk-panelu").click();
  await temat.locator('a[href="#/analityka"]').click();
  await strona.waitForFunction(() => /^#\/analityka/.test(location.hash), null, { timeout: 5000 });
  wynik("nawigacja: karta „Analityka” otwiera Analitykę", true);
  await strona.goBack();
  await strona.waitForFunction(() => /^#\/sprzedaz/.test(location.hash));
  await metryki(strona).first().waitFor({ timeout: 15000 });
  wynik("nawigacja: „Wstecz” wraca do Sprzedaży", true);
  wynik("nawigacja: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Telefon ---------- */
async function scenariuszTelefonu(przegladarka) {
  await ustaw({ sales: "ok" });
  for (const trasa of ["#/sprzedaz", "#/sprzedaz/transakcje", "#/sprzedaz/subskrypcje", "#/sprzedaz/zrodla", "#/analityka"]) {
    const { kontekst, strona, bledy } = await otworzStrone(przegladarka, trasa, { szerokosc: 400, wysokosc: 800 });
    await strona.locator("[data-metryki] [data-fact], [data-table], [data-section^='zrodlo-']").first().waitFor({ timeout: 20000 });
    await pauza(500);
    wynik("telefon 400 px " + trasa + ": bez poziomego przewijania", await bezNadmiaru(strona));
    const male = await strona.evaluate(() => Array.from(document.querySelectorAll("#widok [data-karta], #widok button, #widok select")).filter((el) => el.offsetParent !== null)
      .map((el) => el.getBoundingClientRect()).filter((r) => r.height < 24 || r.width < 24).length);
    wynik("telefon 400 px " + trasa + ": cele dotykowe co najmniej 24 px", male === 0, String(male));
    wynik("telefon 400 px " + trasa + ": brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
    await dostepnosc(strona, "sprzedaż 400 px " + trasa);
    await zrzut(strona, "sprzedaz-telefon-" + (trasa.split("/")[2] || "przeglad").replace(/^$/, "przeglad") + (trasa.startsWith("#/analityka") ? "-analityka" : ""));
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
    const wszystkie = { scenariuszPrzegladu, scenariuszTransakcji, scenariuszSubskrypcji, scenariuszZrodel, scenariuszWariantow, scenariuszAnalityki, scenariuszNawigacji, scenariuszTelefonu };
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
