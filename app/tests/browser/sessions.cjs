// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze strony „Sesje” w prawdziwej przeglądarce na serwerze próbnym API: pakiet na żądanie, temat w nawigacji, drzewo sesja → podagenci, karty, filtry i szukanie w adresie,
// sortowanie, zaznaczanie grupowe z jednym oknem potwierdzenia (usunięcie sesji do kosza, zakończenie sesji, zatrzymanie podagentów), szczegóły sesji i podagenta (metadane, ostatnie kroki
// bez treści, linki), brak treści rozmów i sekretów w treści strony, odnośnik z obszaru „Sesje Claude”, błędy odczytów (starsza wersja programu, brak kosztów), 400 px i axe-core.
// Odpowiedzi listy sesji (`stub-sessions.cjs`) i dodatków (`sessions_mock.cjs`) wylicza prawdziwy kod usługi (`../sessions_browser_data.py`).
// Uruchomienie: node sessions.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");
const { pomoce } = require("./config-helpers.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const KOD_BRAK_PRZEGLADARKI = 3;
const P = pomoce(katalog, port);
const { wynik, licznik, ustaw, pauza, tekst, otworz, bezNadmiaru, zrzut, dostepnosc } = P;
const DANE = JSON.parse(fs.readFileSync(path.join(katalog, "sessions-api.json"), "utf8"));
const W_UZYCIU = "6d66cf5f-fcac-4c65-9af2-1215149d8b26";
const DLUGA = "77777777-1111-4222-8333-777777777777";
const NEXUS = "88888888-1111-4222-8333-888888888888";
const AGENT = "99999999-1111-4222-8333-999999999999";
const LIMIT = "aaaaaaaa-1111-4222-8333-aaaaaaaaaaaa";
const SEKRETY = ["ghp_" + "B".repeat(36), "ghp_" + "Z".repeat(36)];
const TRESCI_PRYWATNE = ["Pytanie numer", "Przegląd katalogu", "Treść prywatna agenta", "Pełne zadanie z", "Pytanie klienta Nexusa", "Porządek w katalogach agenta", "Praca przerwana na limicie", "/tajny/", "Czytam:"];
const widok = (strona) => strona.locator("#widok");
const TABELA = '[data-table="sessions-tabela"]';
const wiersze = (strona) => strona.locator(TABELA + " tbody tr.data-table-row");
const wiersz = (strona, wzorzec) => strona.locator(TABELA + " tbody tr.data-table-row", { hasText: wzorzec });
const adres = (strona) => decodeURIComponent(strona.url().split("#")[1] || "");
const klucz = (serwer, id) => TABELA + ' tr.data-table-row[data-row="' + serwer + ":" + id + '"]';
const potwierdzenie = (strona) => strona.locator("#okno-potwierdzenia[open]");
const filtr = (strona, wartosc) => strona.locator('[data-filter-list="sessions-lista"] [data-filter="' + wartosc + '"]');
const AGENT_NEXUS = `danaco-official:${W_UZYCIU}:1`;

async function otworzListe(przegladarka, trasa, opcje) {
  const o = await otworz(przegladarka, trasa || "#/sesje", opcje);
  await o.strona.locator(TABELA).waitFor({ timeout: 15000 });
  await o.strona.waitForFunction(() => document.querySelectorAll('[data-table="sessions-tabela"] tbody tr.data-table-row').length > 1, null, { timeout: 15000 });
  return o;
}

async function otworzSzczegoly(przegladarka, trasa, opcje) {
  const o = await otworz(przegladarka, trasa, opcje);
  await o.strona.locator('[data-section="sessions-metadane"], .komunikat').first().waitFor({ timeout: 15000 });
  await o.strona.waitForFunction(() => !document.querySelector('#widok [data-stan-zasobu="loading"]'), null, { timeout: 15000 });
  return o;
}

async function bezTresciPrywatnych(strona, nazwa) {
  const t = await strona.evaluate(() => document.documentElement.innerText + " " + document.documentElement.innerHTML);
  const znalezione = SEKRETY.concat(TRESCI_PRYWATNE).filter((x) => t.includes(x));
  wynik(nazwa + ": w treści strony nie ma rozmów, zadań agentów ani sekretów", znalezione.length === 0, znalezione.join(" | "));
}

/* ---------- Lista: drzewo, kolumny, liczby, treści prywatne ---------- */
async function scenariuszListy(przegladarka) {
  await ustaw({ sesje: "ok" });
  const { kontekst, strona, bledy } = await otworzListe(przegladarka);
  wynik("lista: tytuł strony i nagłówek", (await strona.locator("h1").textContent()).trim() === "Sesje" && (await strona.title()).includes("Sesje"), await strona.title());
  wynik("lista: nadtytuł to nazwa zakładki „Agenci”", (await strona.locator(".k-kicker").first().textContent()).trim().toLowerCase() === "agenci");
  await strona.locator("#przycisk-panelu").click();
  const pozycja = strona.locator('#panel-nawigacji a[href="#/sesje"]').first();
  await pozycja.waitFor({ timeout: 5000 });
  wynik("nawigacja: „Sesje” w temacie Agenci panelu, oznaczona jako bieżąca", (await pozycja.getAttribute("aria-current")) === "page" && (await strona.locator('.navigation-panel-temat[data-temat="agents"] a[href="#/sesje"]').count()) === 1);
  await strona.locator("#przycisk-panelu").click();
  await strona.locator("#panel-nawigacji").waitFor({ state: "hidden", timeout: 5000 });
  wynik("lista: sesje i podagenci obu serwerów w jednej tabeli (6 sesji i 5 podagentów)", (await wiersze(strona).count()) === 11, String(await wiersze(strona).count()));
  wynik("lista: filter-list z licznikiem „11 z 11”", (await strona.locator('[data-filter-list="sessions-lista"] [data-licznik]').getAttribute("data-licznik")) === "11/11");
  const l = await licznik();
  wynik("lista: odczyty list sesji i dodatków z obu serwerów", ["danaco-nexus", "danaco-server"].every((s) => l.sesjeClaude.odczyty.some((o) => o.odczyt === "sesje-claude" && o.serwer === s) && l.sesje.odczyty.some((o) => o.odczyt === "sesje-dodatki" && o.serwer === s)), JSON.stringify(l.sesje.odczyty));
  const wUzyciu = await tekst(strona.locator(klucz("danaco-nexus", W_UZYCIU)));
  wynik("lista: sesja w użyciu — tytuł, stan, projekt, model, koszt, czas, pamięć i procesy (przy 1366 px widoczne w wierszu)", /Rozbudowa asystenta/.test(wUzyciu) && /Aktywna/.test(wUzyciu) && /nexus-ai/.test(wUzyciu) && /opus-5-5/.test(wUzyciu) && /\$12,35/.test(wUzyciu)
    && /trwa \d+ d/.test(wUzyciu) /* czas trwania liczony od stałej daty startu w danych próbnych, więc rośnie z dniem */ && /350\s*MiB/.test(wUzyciu) && /6 procesów/.test(wUzyciu) && /admin/.test(wUzyciu), wUzyciu);
  const menuWUzyciu = klucz("danaco-nexus", W_UZYCIU) + ' [data-akcja="more"]';
  await strona.locator(menuWUzyciu).click();
  const pozycje = await tekst(strona.locator(klucz("danaco-nexus", W_UZYCIU) + " .action-menu-list"));
  wynik("lista: sesja w użyciu ma w menu „Zakończ sesję”, a nie „Usuń do kosza”", /Zakończ sesję/.test(pozycje) && !/Usuń do kosza/.test(pozycje), pozycje);
  await strona.keyboard.press("Escape");
  const zagniezdzone = strona.locator(TABELA + ' [data-poziom="1"]');
  wynik("drzewo: podagenci stoją pod swoją sesją (cztery wiersze zagnieżdżone), sierota osobno", (await zagniezdzone.count()) === 4, String(await zagniezdzone.count()));
  const kolejnosc = await wiersze(strona).evaluateAll((tr) => tr.map((x) => (x.querySelector('[data-poziom="1"]') ? "  " : "") + x.innerText.replace(/\s+/g, " ").slice(0, 40)));
  const indeks = kolejnosc.findIndex((x) => /Rozbudowa asystenta/.test(x));
  wynik("drzewo: dwa podagenci bezpośrednio pod sesją w użyciu", /^ {2}.*Przegląd modułów/.test(kolejnosc[indeks + 1] || "") && /^ {2}.*Testy modelu/.test(kolejnosc[indeks + 2] || ""), kolejnosc.join(" / "));
  const pracujacy = await tekst(strona.locator(klucz("danaco-nexus", AGENT_NEXUS)));
  wynik("podagent: numer, opis, stan, model i koszt z danych zleceń", /Podagent #1/.test(pracujacy) && /Przegląd modułów listy sesji/.test(pracujacy) && /Aktywna/.test(pracujacy) && /sonnet-5-5/.test(pracujacy) && /\$2,50/.test(pracujacy), pracujacy);
  const limit = await tekst(strona.locator(klucz("danaco-server", LIMIT)));
  wynik("lista: sesja przerwana limitem — stan z istniejącej oceny, projekt i koszt", /Przerwana limitem/.test(limit) && /mapa/.test(limit) && /haiku/.test(limit) && /\$3,21/.test(limit), limit);
  wynik("lista: „Przejmij” jako działanie główne sesji przerwanej limitem", (await strona.locator(klucz("danaco-server", LIMIT) + ' a[data-przejmij]').count()) === 1);
  const bezKosztu = await tekst(strona.locator(klucz("danaco-nexus", NEXUS)));
  wynik("lista: sesja bez danych kosztów ma pusty koszt i model, nie zmyślone", /Zakończona/.test(bezKosztu) && !/\$/.test(bezKosztu), bezKosztu);
  wynik("lista: procesu podagenta bez własnego zapisu nie ma jako sesji, jest uwaga o pominięciu", /Pominięto 1 proces podagenta/.test(await tekst(widok(strona))));
  wynik("lista: sesja z procesu bez zapisu jest bezczynna i ma nazwę procesu w tytule", /Bezczynna/.test(await tekst(wiersz(strona, "ccd-cli/2.1.284"))) && /120\s*MiB/.test(await tekst(wiersz(strona, "ccd-cli/2.1.284"))), await tekst(wiersz(strona, "ccd-cli/2.1.284")));
  const liczby = await tekst(strona.locator(".statistics"));
  wynik("lista: liczby (sesje, aktywne, uwaga, podagenci, koszt, pamięć)", /6\s*Sesje/i.test(liczby) && /1\s*Aktywne/i.test(liczby) && /2\s*Wymaga uwagi/i.test(liczby) && /2\s*Podagenci pracują/i.test(liczby) && /\$16,06/.test(liczby) && /470\s*MiB/.test(liczby), liczby);
  const naglowki = (await strona.locator(TABELA + " thead th").allInnerTexts()).filter(Boolean);
  wynik("lista: nagłówki kolumn po polsku do trzech słów", naglowki.every((n) => n.split(/\s+/).length <= 3) && ["nazwa", "stan", "projekt", "koszt i model", "zasoby"].every((n) => naglowki.map((x) => x.toLowerCase()).includes(n)), naglowki.join("|"));
  const karty = (await strona.locator(".page-tabs-tab").allInnerTexts()).map((t) => t.replace(/\s+/g, " ")).join("|");
  wynik("lista: karty Drzewo, Sesje i Podagenci z licznikami", karty === "Drzewo 11|Sesje 6|Podagenci 5", karty);
  wynik("lista: bez poziomego przewijania przy 1366 px", await bezNadmiaru(strona));
  await bezTresciPrywatnych(strona, "lista");
  await dostepnosc(strona, "sesje lista 1366 px");
  await zrzut(strona, "sesje-lista");
  wynik("lista: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Karty, filtry, szukanie i sortowanie w adresie ---------- */
async function scenariuszFiltrow(przegladarka) {
  await ustaw({ sesje: "ok" });
  const { kontekst, strona, bledy } = await otworzListe(przegladarka);
  const liczbaWierszy = (n) => strona.waitForFunction((oczekiwana) => document.querySelectorAll('[data-table="sessions-tabela"] tbody tr.data-table-row').length === oczekiwana, n, { timeout: 5000 });
  await strona.locator('.page-tabs-tab[data-karta="sesje"]').click();
  await liczbaWierszy(6);
  wynik("karta Sesje: tylko sesje, karta w adresie", /karta=sesje/.test(adres(strona)) && (await strona.locator(TABELA + ' [data-poziom="1"]').count()) === 0, adres(strona));
  await strona.locator('.page-tabs-tab[data-karta="podagenci"]').click();
  await liczbaWierszy(5);
  const pod = await tekst(strona.locator(TABELA));
  wynik("karta Podagenci: pięciu podagentów z sesją nadrzędną, bez zagnieżdżenia", /Sesja/.test(pod) && /Rozbudowa asystenta/.test(pod) && (await strona.locator(TABELA + ' [data-poziom="1"]').count()) === 0, pod.slice(0, 300));
  await strona.locator('.page-tabs-tab[data-karta="drzewo"]').click();
  await liczbaWierszy(11);
  const szukaj = strona.locator('[data-akcja="list-search"]');
  await szukaj.fill("nexus-ai");
  await liczbaWierszy(3);
  wynik("szukanie: po projekcie zostaje sesja i jej dwaj podagenci, tekst w adresie (?q=)", /[?&]q=nexus-ai/.test(adres(strona)) && /Rozbudowa asystenta/.test(await tekst(wiersze(strona).first())), adres(strona));
  const wyczysc = strona.locator('[data-filter-list="sessions-lista"] [data-akcja="list-clear"]').first();
  wynik("szukanie: „Wyczyść” widoczne przy aktywnym szukaniu", (await wyczysc.count()) === 1);
  await wyczysc.click();
  await liczbaWierszy(11);
  wynik("szukanie: „Wyczyść” przywraca listę i usuwa parametr z adresu", !/q=/.test(adres(strona)) && !/f=/.test(adres(strona)), adres(strona));
  await filtr(strona, "stan.active").click();
  await liczbaWierszy(3);
  wynik("filtr stanu „Aktywna”: sesja w użyciu i dwaj aktywni podagenci, stan w adresie", /[?&]f=stan\.active/.test(adres(strona)), adres(strona));
  await filtr(strona, "stan.active").click();
  await filtr(strona, "uwaga.tak").click();
  await liczbaWierszy(2);
  const uwaga = await wiersze(strona).allInnerTexts();
  wynik("filtr „Wymaga uwagi”: sesja przerwana limitem i podagent z błędem", uwaga.length === 2 && uwaga.some((w) => /Przerwana limitem/.test(w)) && uwaga.some((w) => /Błąd/.test(w)), uwaga.join(" | ").slice(0, 300));
  await filtr(strona, "uwaga.tak").click();
  await filtr(strona, "serwer.danaco-nexus").click();
  await liczbaWierszy(7);
  wynik("filtr serwera danaco-nexus: cztery sesje i trzej podagenci", /f=serwer\.danaco-nexus/.test(adres(strona)), adres(strona));
  await filtr(strona, "model.opus-5-5").click();
  await liczbaWierszy(1);
  wynik("dwa filtry naraz (serwer i model): w adresie oba, jedna sesja", /serwer\.danaco-nexus/.test(adres(strona)) && /model\.opus-5-5/.test(adres(strona)) && /Rozbudowa asystenta/.test(await tekst(wiersze(strona).first())), adres(strona));
  await strona.locator('[data-filter-list="sessions-lista"] [data-akcja="list-clear"]').first().click();
  await filtr(strona, "projekt.mapa").click();
  await liczbaWierszy(4);
  wynik("filtr projektu „mapa”: dwie sesje drugiego serwera i ich podagenci", /f=projekt\.mapa/.test(adres(strona)), adres(strona));
  await strona.locator('[data-filter-list="sessions-lista"] [data-akcja="list-clear"]').first().click();
  const chipyKont = await strona.locator('[data-filter-list="sessions-lista"] [data-wymiar="konto"] [data-filter]').allInnerTexts();
  await filtr(strona, "konto.danaco-nexus-agent").click();
  await liczbaWierszy(3);
  wynik("filtr konta danaco-nexus-agent: podagenci tego konta (chipy kont mają liczniki)", /f=konto\.danaco-nexus-agent/.test(adres(strona)) && chipyKont.length > 0 && chipyKont.every((k) => /\(\d+\)$/.test(k)), adres(strona) + " " + chipyKont.join(","));
  await strona.locator('[data-filter-list="sessions-lista"] [data-akcja="list-clear"]').first().click();
  await strona.locator('.page-tabs-tab[data-karta="sesje"]').click();
  await liczbaWierszy(6);
  const nazwy = async () => wiersze(strona).evaluateAll((tr) => tr.map((x) => x.querySelector('[data-akcja="session-open"]').textContent.trim()));
  await strona.locator(TABELA + ' [data-akcja="table-sort"][data-kolumna="koszt"]').click();
  await strona.locator(TABELA + ' [data-akcja="table-sort"][data-kolumna="koszt"]').click();
  await strona.waitForFunction(() => /sort=-koszt/.test(decodeURIComponent(location.hash)), null, { timeout: 5000 });
  wynik("sortowanie „Koszt” malejąco: najdroższa sesja pierwsza, stan w adresie", /Rozbudowa asystenta/.test((await nazwy())[0]), (await nazwy()).join(" | "));
  await strona.locator(TABELA + ' [data-akcja="table-sort"][data-kolumna="nazwa"]').click();
  await strona.waitForFunction(() => /sort=nazwa/.test(decodeURIComponent(location.hash)), null, { timeout: 5000 });
  const alfabet = await nazwy();
  wynik("sortowanie „Nazwa”: kolejność alfabetyczna po polsku", alfabet.length === 6 && alfabet.join("|") === alfabet.slice().sort((a, b) => a.localeCompare(b, "pl", { numeric: true, sensitivity: "base" })).join("|"), alfabet.join(" | "));
  const zapytania = (await licznik()).sesje.odczyty.filter((o) => o.odczyt === "sesje-dodatki");
  wynik("karty, filtry, szukanie i sortowanie nie pobierają dodatków od nowa (po jednym odczycie na serwer)", zapytania.length === 2, JSON.stringify(zapytania));
  await strona.goto(P.plik("zywa.html", "#/sesje?karta=sesje&q=mapa&f=stan.ended,serwer.danaco-server&sort=projekt"));
  await strona.reload();
  await strona.locator(TABELA).waitFor({ timeout: 15000 });
  await liczbaWierszy(2);
  wynik("adres: stan filtrów, szukania, karty i sortowania odtwarza się po wejściu z adresu", (await szukaj.inputValue()) === "mapa" && (await filtr(strona, "stan.ended").getAttribute("aria-pressed")) === "true"
    && (await filtr(strona, "serwer.danaco-server").getAttribute("aria-pressed")) === "true" && (await strona.locator(TABELA).getAttribute("data-sortowanie")) === "projekt");
  await strona.goto(P.plik("zywa.html", "#/sesje?karta=obca&q=x&f=stan.zly&sort=zly"));
  await strona.reload();
  await strona.locator('[data-filter-list="sessions-lista"]').waitFor({ timeout: 15000 });
  wynik("adres: nieznana karta daje drzewo, nieznane wartości filtra i kolumny nie psują strony", /Drzewo/.test(await strona.locator('.page-tabs-tab[aria-current="page"]').innerText()) && (await strona.locator("h1").textContent()).trim() === "Sesje");
  await szukaj.fill("nie-ma-takiej-sesji");
  wynik("szukanie bez wyników: komunikat z czyszczeniem filtra", /Nic nie pasuje do filtrów/.test(await tekst(strona.locator('[data-filter-list="sessions-lista"]'))) && (await strona.locator('[data-filter-list="sessions-lista"] [data-akcja="list-clear"]').count()) >= 1);
  wynik("filtry: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Zaznaczanie grupowe: jedno okno `confirm`, istniejące czynności ---------- */
async function zaznacz(strona, wzorce) {
  for (const wzorzec of wzorce) await wiersz(strona, wzorzec).locator('[data-akcja="table-select"]').check();
}

async function scenariuszZbiorczych(przegladarka) {
  await ustaw({ sesje: "ok" });
  const { kontekst, strona, bledy } = await otworzListe(przegladarka);
  const pasek = strona.locator(TABELA + " .data-table-bulk");
  wynik("zaznaczanie: bez zaznaczenia nie ma paska działań zbiorczych", (await pasek.count()) === 0);
  await zaznacz(strona, ["Sesja 77777777", "Sesja 99999999"]);
  wynik("zaznaczanie: dwie zapisane sesje (dwa serwery) w jednym zaznaczeniu", (await pasek.getAttribute("data-zaznaczone")) === "2", await tekst(pasek));
  const przyciski = await pasek.locator("button").allInnerTexts();
  wynik("zaznaczanie: tylko istniejące czynności (Usuń do kosza, Zakończ, Zatrzymaj podagentów) i „Odznacz”", ["usuń do kosza", "zakończ", "zatrzymaj podagentów", "odznacz"].every((p) => przyciski.some((x) => x.toLowerCase().includes(p))), przyciski.join(" | "));
  await pasek.locator('[data-akcja="bulk-delete"]').click();
  await potwierdzenie(strona).waitFor({ timeout: 5000 });
  const tresc = await tekst(potwierdzenie(strona));
  wynik("usunięcie zbiorcze: jedno okno z pytaniem, ryzykiem, skutkami, cofnięciem i listą „Obejmie” obu sesji", /Usunąć do kosza 2 sesje\?/.test(tresc) && /niskie/i.test(tresc) && /do kosza/.test(tresc) && /Czy da się cofnąć/i.test(tresc) && /Obejmie \(2\)/.test(tresc) && /Sesja 77777777/.test(tresc) && /Sesja 99999999/.test(tresc), tresc.slice(0, 600));
  let l = await licznik();
  wynik("usunięcie zbiorcze: samo otwarcie okna nic nie wysyła", l.sesjeClaude.wykonania.length === 0);
  await potwierdzenie(strona).locator('[data-akcja="confirm"]').click();
  await strona.locator("#okno-potwierdzenia[open]").waitFor({ state: "detached", timeout: 15000 }).catch(() => null);
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 15000 });
  l = await licznik();
  wynik("usunięcie zbiorcze: akcja usun-sesje-claude dla każdej sesji z jej kluczem", l.sesjeClaude.wykonania.length === 2 && l.sesjeClaude.wykonania.every((w) => w.akcja === "usun-sesje-claude") && [DLUGA, AGENT].every((id) => l.sesjeClaude.wykonania.some((w) => w.cel.sesja === id)), JSON.stringify(l.sesjeClaude.wykonania));
  wynik("usunięcie zbiorcze: powiadomienie z liczbą usuniętych", /Usunięto do kosza: 2 sesje/.test(await tekst(strona.locator("#powiadomienia"))), await tekst(strona.locator("#powiadomienia")));
  await strona.waitForFunction(() => !/Sesja 77777777/.test(document.querySelector('[data-table="sessions-tabela"]').textContent), null, { timeout: 20000 });
  wynik("usunięcie zbiorcze: sesje znikają z listy po odświeżeniu odczytów, zaznaczenie zostaje wyczyszczone", (await wiersz(strona, "Sesja 77777777").count()) === 0 && (await wiersz(strona, "Sesja 99999999").count()) === 0 && (await pasek.count()) === 0);
  await zaznacz(strona, ["Rozbudowa asystenta", "Przegląd modułów", "ccd-cli/2.1.284"]);
  await pasek.locator('[data-akcja="bulk-end"]').click();
  await potwierdzenie(strona).waitFor({ timeout: 5000 });
  const mieszane = await tekst(potwierdzenie(strona));
  wynik("zakończenie zbiorcze: bezczynna sesja w „Obejmie”, sesja w użyciu i podagent w „Pominie” z powodem", /Zakończyć 1 sesję\?/.test(mieszane) && /Pominie \(2\)/i.test(mieszane) && /Sesja w użyciu/.test(mieszane) && /To jest podagent/.test(mieszane)
    && /ccd-cli\/2\.1\.284/.test(mieszane.split(/Pominie/i)[0]), mieszane.slice(0, 700));
  await potwierdzenie(strona).locator('[data-akcja="confirm-cancel"]').click();
  l = await licznik();
  wynik("zakończenie zbiorcze: anulowanie nic nie wysyła", l.sesjeClaude.wykonania.length === 2);
  await pasek.locator('[data-akcja="table-clear-selection"]').click();
  await zaznacz(strona, ["Naprawa po limicie"]);
  wynik("zatrzymanie podagentów: podagent serwera bez programu zarządzającego agentami ma zablokowany przycisk", (await pasek.locator('[data-akcja="bulk-stop-agents"]').getAttribute("aria-disabled")) === "true");
  await pasek.locator('[data-akcja="table-clear-selection"]').click();
  await zaznacz(strona, ["Przegląd modułów"]);
  await pasek.locator('[data-akcja="bulk-stop-agents"]').click();
  await potwierdzenie(strona).waitFor({ timeout: 5000 });
  const agenci = await tekst(potwierdzenie(strona));
  wynik("zatrzymanie podagentów: jedno okno z pracującym podagentem (program zarządzający jest), ryzykiem i cofnięciem", /Zatrzymać 1 podagenta\?/.test(agenci) && /Przegląd modułów/.test(agenci) && /średnie/i.test(agenci) && /Czy da się cofnąć/i.test(agenci), agenci.slice(0, 600));
  await potwierdzenie(strona).locator('[data-akcja="confirm"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 15000 });
  l = await licznik();
  wynik("zatrzymanie podagentów: akcja stop-order z identyfikatorem agenta, jeden raz", l.sesje.zatrzymania.length === 1 && l.sesje.zatrzymania[0].agent === AGENT_NEXUS && l.sesje.zatrzymania[0].serwer === "danaco-nexus", JSON.stringify(l.sesje.zatrzymania));
  await strona.waitForFunction((k) => /Zatrzymany|Zakończona/.test(document.querySelector('[data-table="sessions-tabela"] tr.data-table-row[data-row="' + k + '"]').textContent), "danaco-nexus:" + AGENT_NEXUS, { timeout: 20000 });
  wynik("zatrzymanie podagentów: podagent po odświeżeniu ma stan Zakończona", /Zakończona/.test(await tekst(strona.locator(klucz("danaco-nexus", AGENT_NEXUS)))));
  wynik("zbiorcze: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await zrzut(strona, "sesje-zbiorcze");
  await kontekst.close();
}

/* ---------- Szczegóły sesji i podagenta ---------- */
const MENU_WIECEJ = 'button[aria-controls="action-menu-wiecej"]';

async function scenariuszSzczegolowSesji(przegladarka) {
  await ustaw({ sesje: "ok" });
  const { kontekst, strona, bledy } = await otworzSzczegoly(przegladarka, `#/sesje/${W_UZYCIU}?serwer=danaco-nexus`);
  await strona.locator('[data-table="sessions-kroki"]').waitFor({ timeout: 15000 });
  wynik("szczegóły sesji: tytuł, okruszki i adres", (await strona.locator("h1").textContent()).trim() === "Rozbudowa asystenta" && (await strona.title()).includes("Rozbudowa asystenta"), await strona.title());
  wynik("szczegóły sesji: nadtytuł to nazwa zakładki „Agenci”", (await strona.locator(".k-kicker").first().textContent()).trim().toLowerCase() === "agenci");
  const okruszki = await tekst(strona.locator(".header-strony-okruszki"));
  wynik("szczegóły sesji: okruszki Pulpit / Agenci / Sesje / sesja", /Pulpit/i.test(okruszki) && /Agenci/i.test(okruszki) && /Sesje/i.test(okruszki) && /Rozbudowa asystenta/i.test(okruszki), okruszki);
  const fakty = await tekst(strona.locator('[data-section="sessions-metadane"]'));
  wynik("szczegóły sesji: metadane (serwer, projekt, model, koszt z podagentami, proces, identyfikator, katalog)", /danaco-nexus/.test(fakty) && /nexus-ai/.test(fakty) && /opus-5-5/.test(fakty) && /\$12,35 \(w tym podagenci \$3,50\)/.test(fakty) && /PID 7100/.test(fakty) && /350\s*MiB/.test(fakty) && fakty.includes(W_UZYCIU) && /Katalog roboczy/.test(fakty), fakty);
  const podagenci = await tekst(strona.locator('[data-table="sessions-podagenci"]'));
  wynik("szczegóły sesji: podagenci tej sesji z danych zleceń", /Przegląd modułów listy sesji/.test(podagenci) && /Testy modelu widoku/.test(podagenci) && !/Zadanie bez sesji/.test(podagenci), podagenci);
  const kroki = await tekst(strona.locator('[data-table="sessions-kroki"]'));
  wynik("ostatnie kroki: rodzaj kroku i czas, bez treści", /Polecenie użytkownika/.test(kroki) && !/Pytanie|Rozbudowuję|asystent/i.test(kroki), kroki);
  wynik("ostatnie kroki: jedno żądanie odczytu kroków z kluczem sesji", (await licznik()).sesje.odczyty.filter((o) => o.odczyt === "sesje-kroki" && o.parametry.session === W_UZYCIU).length === 1);
  const linki = await strona.locator('[data-section="sessions-linki"] a[data-link]').evaluateAll((a) => a.map((x) => [x.textContent.trim(), decodeURIComponent(x.getAttribute("href"))]));
  const link = (nazwa) => (linki.find((x) => x[0] === nazwa) || [])[1] || "";
  wynik("linki: terminal w katalogu projektu, katalog projektu, katalog sesji, koszty, zlecenia, proces i obszar serwera", /^#\/serwer\/danaco-nexus\/terminal\?katalog=\/danaco-nexus\/danaco-projects\/nexus-ai$/.test(link("Terminal")) && /^#\/serwer\/danaco-nexus\/pliki\//.test(link("Katalog projektu"))
    && /^#\/serwer\/danaco-nexus\/pliki\//.test(link("Katalog sesji")) && link("Koszty") === "#/koszty/zuzycie" && link("Centrum zleceń") === "#/zlecenia?karta=agenci" && /^#\/serwer\/danaco-nexus\/sesje\/7100-/.test(link("Proces sesji")) && link("Obszar serwera") === "#/serwer/danaco-nexus/sesje", JSON.stringify(linki));
  // Strony Projekty i Git są w programie, więc sesja z projektem i katalogiem roboczym ma odnośniki do projektu i do Gita klonu (adresy z rejestru tras).
  wynik("linki: Projekt i Git klonu prowadzą do stron Projekty i Git", link("Projekt") === "#/projekty/nexus-ai?serwer=danaco-nexus" && link("Git klonu") === "#/git/nexus-ai?katalog=/danaco-nexus/danaco-projects/nexus-ai", JSON.stringify(linki));
  const glowna = strona.locator('[data-akcja="terminal"]');
  wynik("szczegóły sesji: akcja główna „Terminal” prowadzi do terminala w katalogu sesji", (await glowna.count()) === 1 && /terminal\?katalog=/.test(decodeURIComponent(await glowna.getAttribute("href"))));
  await strona.locator(MENU_WIECEJ).click();
  const menu = await tekst(strona.locator("#action-menu-wiecej"));
  wynik("szczegóły sesji: w menu „Więcej” tylko „Zakończ sesję” (sesja działa), czerwone", /Zakończ sesję/.test(menu) && !/Usuń do kosza/.test(menu) && (await strona.locator("#action-menu-wiecej .action-menu-item-danger").count()) === 1, menu);
  await strona.locator('#action-menu-wiecej [data-akcja="end-session"]').click();
  await potwierdzenie(strona).waitFor({ timeout: 10000 });
  const okno = await tekst(potwierdzenie(strona));
  wynik("szczegóły sesji: zakończenie przez okno z wysokim ryzykiem, nic nie wysłane przed potwierdzeniem", /w użyciu/.test(okno) && /wysokie/i.test(okno) && (await licznik()).sesjeClaude.wykonania.length === 0, okno.slice(0, 400));
  await potwierdzenie(strona).locator('[data-akcja="confirm-cancel"]').click();
  await bezTresciPrywatnych(strona, "szczegóły sesji");
  await dostepnosc(strona, "sesje szczegóły sesji 1366 px");
  await zrzut(strona, "sesja-szczegoly");
  wynik("szczegóły sesji: bez poziomego przewijania przy 1366 px", await bezNadmiaru(strona));
  wynik("szczegóły sesji: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszSzczegolowPodagenta(przegladarka) {
  await ustaw({ sesje: "ok" });
  const { kontekst, strona, bledy } = await otworzSzczegoly(przegladarka, `#/sesje/${encodeURIComponent(AGENT_NEXUS)}?serwer=danaco-nexus`);
  await strona.locator('[data-table="sessions-kroki"]').waitFor({ timeout: 15000 });
  wynik("szczegóły podagenta: tytuł z opisu zlecenia", (await strona.locator("h1").textContent()).trim() === "Przegląd modułów listy sesji");
  const fakty = await tekst(strona.locator('[data-section="sessions-metadane"]'));
  wynik("szczegóły podagenta: sesja nadrzędna jako link, numer, model, tury, koszt z budżetem", /Rozbudowa asystenta/.test(fakty) && /#1/.test(fakty) && /sonnet-5-5/.test(fakty) && /Tury 4/.test(fakty) && /\$2,50/.test(fakty), fakty);
  wynik("szczegóły podagenta: link do sesji nadrzędnej z serwerem w adresie", (await strona.locator(`[data-section="sessions-metadane"] a[href*="${W_UZYCIU}"][href*="serwer=danaco-nexus"]`).count()) === 1);
  const kroki = await tekst(strona.locator('[data-table="sessions-kroki"]'));
  wynik("kroki podagenta: odpowiedzi modelu i nazwy narzędzi (Read, Edit), bez ścieżek i treści", /Odpowiedź modelu/.test(kroki) && /Narzędzie: Read/.test(kroki) && /Narzędzie: Edit/.test(kroki) && !/tajny/.test(kroki), kroki);
  await strona.locator(MENU_WIECEJ).click();
  await strona.locator('#action-menu-wiecej [data-akcja="stop-agent"]').click();
  await potwierdzenie(strona).waitFor({ timeout: 10000 });
  const tresc = await tekst(potwierdzenie(strona));
  wynik("zatrzymanie podagenta: okno z opisem z usługi (agent, koszt, czas zatrzymania)", /Zatrzymać pracę/.test(tresc) || /Zatrzymać podagenta/.test(tresc), tresc.slice(0, 300));
  await potwierdzenie(strona).locator('[data-akcja="confirm"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 15000 });
  const l = await licznik();
  wynik("zatrzymanie podagenta: akcja stop-order z identyfikatorem agenta", l.sesje.zatrzymania.length === 1 && l.sesje.zatrzymania[0].agent === AGENT_NEXUS, JSON.stringify(l.sesje.zatrzymania));
  await bezTresciPrywatnych(strona, "szczegóły podagenta");
  await dostepnosc(strona, "sesje szczegóły podagenta 1366 px");
  await zrzut(strona, "podagent-szczegoly");
  wynik("szczegóły podagenta: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  const nieznany = await otworz(przegladarka, `#/sesje/${LIMIT}?serwer=danaco-nexus`);
  await nieznany.strona.waitForFunction(() => /Nie ma takiej sesji ani podagenta/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
  wynik("szczegóły: sesja z innego serwera pod złym ?serwer= daje komunikat, nie pustą stronę", /na serwerze danaco-nexus/.test(await tekst(widok(nieznany.strona))));
  await nieznany.kontekst.close();
  const zly = await otworz(przegladarka, "#/sesje/../etc");
  await zly.strona.waitForFunction(() => document.querySelector("#widok").textContent.length > 20, null, { timeout: 15000 });
  wynik("szczegóły: niepoprawny identyfikator nie wywołuje odczytów kroków", (await licznik()).sesje.odczyty.filter((o) => o.odczyt === "sesje-kroki" && /etc/.test(JSON.stringify(o.parametry))).length === 0);
  await zly.kontekst.close();
}

/* ---------- Błędy odczytów i dane niepełne ---------- */
async function scenariuszBledow(przegladarka) {
  await ustaw({ sesje: "dodatki-server" });
  let o = await otworzListe(przegladarka);
  const uwaga = await tekst(widok(o.strona));
  wynik("starsza wersja programu na drugim serwerze: komunikat z nazwą serwera, sesje obu serwerów zostają", /Serwer danaco-server: brak podagentów i kosztów/.test(uwaga) && /Nieznany odczyt/.test(uwaga) && (await wiersze(o.strona).count()) >= 8, uwaga.slice(0, 300));
  wynik("starsza wersja programu: podagenci pierwszego serwera nadal widoczni, drugiego nie", /Podagent #1/.test(await tekst(widok(o.strona))) && (await wiersz(o.strona, "Naprawa po limicie").count()) === 0);
  await zrzut(o.strona, "sesje-blad-dodatkow");
  await o.kontekst.close();
  await ustaw({ sesje: "dodatki-wszystkie" });
  o = await otworzListe(przegladarka);
  wynik("błąd dodatków na obu serwerach: sesje z list zostają bez podagentów i kosztów", /danaco-nexus: brak podagentów/.test(await tekst(widok(o.strona))) || /Serwer danaco-nexus: brak podagentów/.test(await tekst(widok(o.strona))));
  wynik("błąd dodatków: brak błędów skryptu", o.bledy.length === 0, JSON.stringify(o.bledy));
  await o.kontekst.close();
  await ustaw({ sesje: "koszty-brak" });
  o = await otworzListe(przegladarka);
  wynik("brak agregacji kosztów: komunikat, koszt sesji pusty zamiast zmyślonego", /Serwer danaco-nexus: brak danych kosztów/.test(await tekst(widok(o.strona))) && !/\$12,35/.test(await tekst(widok(o.strona))));
  await o.kontekst.close();
  await ustaw({ sesje: "koszty-stare" });
  o = await otworzListe(przegladarka);
  wynik("nieaktualne koszty: komunikat z czasem ostatniej agregacji, koszty nadal pokazane", /dane kosztów są nieaktualne/.test(await tekst(widok(o.strona))) && /\$12,35/.test(await tekst(widok(o.strona))));
  await o.kontekst.close();
  await ustaw({ sesje: "pusto" });
  o = await otworzListe(przegladarka);
  wynik("brak podagentów: lista tylko z sesjami, licznik podagentów 0", (await wiersze(o.strona).count()) === 6 && /0\s*Podagenci pracują/i.test(await tekst(o.strona.locator(".statistics"))));
  await o.kontekst.close();
  await ustaw({ sesje: "kroki-blad" });
  o = await otworzSzczegoly(przegladarka, `#/sesje/${W_UZYCIU}?serwer=danaco-nexus`);
  await o.strona.waitForFunction(() => /Ta sesja nie ma zapisanego przebiegu/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
  wynik("błąd odczytu kroków: komunikat w sekcji z przyciskiem ponowienia, reszta szczegółów działa", /Metadane/.test(await tekst(widok(o.strona))) && (await o.strona.locator('[data-section="sessions-kroki"] [data-akcja="retry"]').count()) === 1);
  await o.kontekst.close();
  await ustaw({ sesje: "ok", sesje_claude_blad: "danaco-server" });
  o = await otworzListe(przegladarka);
  const blad = await tekst(widok(o.strona));
  wynik("błąd listy sesji jednego serwera: komunikat z nazwą serwera, sesje drugiego zostają", /Serwer danaco-server: nie udało się pobrać listy sesji/.test(blad) && (await wiersz(o.strona, "Rozbudowa asystenta").count()) === 1, blad.slice(0, 300));
  await o.kontekst.close();
  await ustaw({ sesje: "ok", sesje_claude_blad: null });
}

/* ---------- Odnośnik z obszaru „Sesje Claude” ---------- */
async function scenariuszOdnosnika(przegladarka) {
  await ustaw({ sesje: "ok" });
  const o = await otworz(przegladarka, "#/serwer/danaco-nexus/sesje");
  // Obszar na klockach: odnośnik w nagłówku sekcji „Sesje Claude” nazywa się „Sesje obu serwerów”.
  const link = o.strona.locator('[data-section="sesje"] a[href="#/sesje"]', { hasText: "Sesje obu serwerów" });
  await link.waitFor({ timeout: 15000 });
  wynik("obszar Sesje Claude: odnośnik „Sesje obu serwerów” do nowej strony", (await link.count()) === 1);
  await link.click();
  await o.strona.locator(TABELA).waitFor({ timeout: 15000 });
  wynik("odnośnik prowadzi do strony Sesje, adres obszaru zostaje", adres(o.strona) === "/sesje" && (await o.strona.locator("h1").textContent()).trim() === "Sesje");
  await o.strona.goto(P.plik("zywa.html", "#/serwer/danaco-nexus/sesje"));
  await o.strona.reload();
  wynik("obszar Sesje Claude działa pod swoim adresem", (await o.strona.locator("h1").count()) >= 1);
  await o.kontekst.close();
}

/* ---------- Telefon ---------- */
async function scenariuszTelefonu(przegladarka) {
  await ustaw({ sesje: "ok" });
  for (const [trasa, nazwa, lista] of [["#/sesje", "sesje-lista", true], [`#/sesje/${W_UZYCIU}?serwer=danaco-nexus`, "sesja-szczegoly", false], [`#/sesje/${encodeURIComponent(AGENT_NEXUS)}?serwer=danaco-nexus`, "podagent-szczegoly", false]]) {
    const { kontekst, strona, bledy } = lista ? await otworzListe(przegladarka, trasa, { szerokosc: 400, wysokosc: 800 }) : await otworzSzczegoly(przegladarka, trasa, { szerokosc: 400, wysokosc: 800 });
    wynik("telefon 400 px " + trasa.split("?")[0].slice(0, 20) + ": bez poziomego przewijania", await bezNadmiaru(strona));
    const male = await strona.evaluate(() => Array.from(document.querySelectorAll("#widok a[href], #widok button, #widok select, #widok input")).filter((e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && (r.height < 24 || r.width < 24) && !e.closest(".tylko-czytnik, .header-strony-okruszki"); })
      .map((e) => e.tagName.toLowerCase() + "." + (e.getAttribute("class") || "") + " " + Math.round(e.getBoundingClientRect().width) + "x" + Math.round(e.getBoundingClientRect().height) + " " + (e.textContent || "").trim().slice(0, 20)));
    wynik("telefon 400 px " + nazwa + ": cele dotykowe co najmniej 24 px", male.length === 0, male.slice(0, 5).join(" | "));
    wynik("telefon 400 px " + nazwa + ": brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
    await dostepnosc(strona, "sesje " + nazwa + " 400 px");
    await zrzut(strona, nazwa + "-telefon");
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
    const wszystkie = { scenariuszListy, scenariuszFiltrow, scenariuszZbiorczych, scenariuszSzczegolowSesji, scenariuszSzczegolowPodagenta, scenariuszBledow, scenariuszOdnosnika, scenariuszTelefonu };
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
