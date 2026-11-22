// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze widoków Platformy i Usługi firmy w prawdziwej przeglądarce na serwerze próbnym API: lista platform z oceną stanu, filtry (stan, serwer, szukanie) i sortowanie
// w adresie, odświeżenie strony z zachowanymi filtrami, składniki bez platformy, widok platformy (karty w adresie: przegląd, dostępność, usługi i kontenery, bazy, wydania, alarmy,
// odnośniki do projektu, przeglądarki i odwiedzin), nieznana platforma, stany błędu i brak połączenia, usługi firmy (filtry, szczegóły adresów), telefon 400 px, axe-core.
// Odpowiedzi API zapisuje test z prawdziwego kodu zaplecza (`tests/platforms_helpers.py`, pliki platforms-*.json obok stanu). Teksty czytane przez textContent, bo style
// zamieniają część nagłówków na wielkie litery.
// Uruchomienie: node platforms.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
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
const { wynik, ustaw, pauza, otworz, zrzut, dostepnosc, bezNadmiaru } = P;
if (process.env.DANACO_ZRZUTY) fs.mkdirSync(process.env.DANACO_ZRZUTY, { recursive: true });

const hash = async (page) => decodeURIComponent(await page.evaluate(() => location.hash));
const tx = (locator) => locator.first().evaluate((e) => e.textContent.replace(/\s+/g, " ").trim());
const texts = (locator) => locator.evaluateAll((els) => els.map((e) => e.textContent.replace(/\s+/g, " ").trim()));
const table = (page, key) => page.locator(`[data-table="${key}"]`);
const rows = (page, key) => table(page, key).locator("tbody tr[data-row]");
const names = (page, key) => texts(table(page, key).locator("tbody tr[data-row] [data-nazwa-glowna]"));
const crumbs = (page) => texts(page.locator(".header-strony-okruszki li"));
const chip = (page, value) => page.locator(`[data-filter="${value}"]`);
const clearFilters = (page) => page.locator('[data-akcja="list-clear"]').first().click();
const search = (page, text) => page.locator('[data-akcja="list-search"]').fill(text);
const facts = (page) => texts(page.locator("[data-metryki] [data-fact]"));

async function waitForView(page, selector) {
  await page.waitForFunction(() => !document.querySelector("#widok").className.includes("wejscie-"), null, { timeout: 8000 });
  await page.locator(selector).first().waitFor({ state: "visible", timeout: 15000 });
  await pauza(150);
}
const goTo = async (page, address, selector) => {
  await page.evaluate((a) => { location.hash = a; }, address);
  await page.waitForFunction((a) => location.hash === a, address, { timeout: 8000 });
  await waitForView(page, selector);
};

/* ---------- Lista platform ---------- */
async function scenarioList(browser) {
  await ustaw();
  const { kontekst, strona: page, bledy } = await otworz(browser, "#/platformy");
  await waitForView(page, '[data-table="platformy"] tbody tr[data-row]');
  wynik("lista: tytuł, okruszki i brak błędów ładowania pakietu", (await tx(page.locator("#tytul-widoku"))) === "Platformy" && (await crumbs(page)).join("|") === "Pulpit|Witryny|Platformy" && bledy.length === 0, (await crumbs(page)).join("|") + " " + JSON.stringify(bledy));
  const listed = await names(page, "platformy");
  wynik("lista: czternaście platform z realnej listy, najgorsze na początku, potem alfabetycznie", listed.length === 14 && listed.slice(0, 3).join("|") === "Danaco Core|Danaco Lex|Danaco Nexus 1.0" && listed.includes("e-kancelaria.app") && listed.includes("Danaco Nexus 2.0") && listed.includes("Danaco Group www"), listed.join("|"));
  const states = await texts(page.locator('[data-table="platformy"] tbody tr td[data-etykieta="Stan"] .badge'));
  wynik("lista: stan z reguł — dwie platformy nie działają, jedna wymaga uwagi (certyfikat 9 dni)", states.slice(0, 3).join("|") === "Nie działa|Nie działa|Wymaga uwagi" && states.filter((x) => x === "Działa").length === 11, states.join("|"));
  const stats = await facts(page);
  wynik("lista: liczby platform i stanów jako lista faktów", /^Platform14/.test(stats[0]) && /^Nie działa2/.test(stats[1]) && /^Wymaga uwagi1/.test(stats[2]) && /^Brak danych0/.test(stats[3]), stats.join(" | "));
  await table(page, "platformy").locator('tr[data-row="nexus-1"] [data-akcja="table-toggle"]').click();
  await table(page, "platformy").locator('tr[data-detail="nexus-1"]').waitFor({ timeout: 6000 });
  wynik("lista: certyfikat 9 dni jako ostrzeżenie w szczegółach wiersza Nexusa (kolumna ukryta w tabeli)", /Certyfikat9 dni/.test(await tx(table(page, "platformy").locator('tr[data-detail="nexus-1"]'))) && (await table(page, "platformy").locator('thead th', { hasText: "Certyfikat" }).count()) === 0);
  await table(page, "platformy").locator('tr[data-row="nexus-1"] [data-akcja="table-toggle"]').click();
  const lexWiersz = await tx(page.locator('[data-table="platformy"] tr[data-row="lex"]'));
  await table(page, "platformy").locator('tr[data-row="lex"] [data-akcja="table-toggle"]').click();
  await table(page, "platformy").locator('tr[data-detail="lex"]').waitFor({ timeout: 6000 });
  const lex = lexWiersz + " " + (await tx(table(page, "platformy").locator('tr[data-detail="lex"]')));
  const wersjaKomorka = table(page, "platformy").locator('tr[data-row="lex"] td[data-etykieta="Wersja"] .mono');
  wynik("lista: wersja jako skrót (data i 7 znaków skrótu, bez łamania), pełna w podpowiedzi i szczegółach; serwer i rozmiar baz w szczegółach Lexa",
    (await wersjaKomorka.innerText()) === "2026-10-14-990814b" && (await wersjaKomorka.getAttribute("title")) === "2026-10-14-990814b4" && /2026-10-14-990814b4/.test(lex) && /danaco-server/.test(lex) && /47,7 GiB/.test(lex), lex);
  wynik("lista: alarmy jako plakietka z liczbą (Lex: 1 krytyczny)", (await table(page, "platformy").locator('tr[data-row="lex"] td[data-etykieta="Alarmy"] .badge').innerText()).trim() === "1");
  await table(page, "platformy").locator('tr[data-row="lex"] [data-akcja="table-toggle"]').click();
  const unassigned = await tx(page.locator('[data-section="platformy-bez"]'));
  wynik("lista: składniki bez platformy (adres hp.danaco-group.pl i kontener próbny)", /hp\.danaco-group\.pl/.test(unassigned) && /kui-proba-1011/.test(unassigned), unassigned);
  wynik("lista: licznik „14 z 14”", /^14 z 14$/.test(await tx(page.locator("[data-licznik]"))));
  await zrzut(page, "platforms-list--1366");
  await dostepnosc(page, "lista platform 1366 px");

  await chip(page, "stan.critical").click();
  wynik("filtr stanu: adres z ?f=stan.critical, dwie platformy, przycisk „Wyczyść”", (await hash(page)) === "#/platformy?f=stan.critical" && (await rows(page, "platformy").count()) === 2 && (await page.locator('[data-akcja="list-clear"]').count()) >= 1, await hash(page));
  await chip(page, "stan.warning").click();
  wynik("drugi stan to „albo”: trzy platformy", (await rows(page, "platformy").count()) === 3 && /f=stan\.critical,stan\.warning/.test(await hash(page)), await hash(page));
  await page.goto(P.plik("zywa.html", "#/platformy?f=stan.critical"));
  await waitForView(page, '[data-table="platformy"] tbody tr[data-row]');
  wynik("odświeżenie strony zachowuje filtry z adresu", (await rows(page, "platformy").count()) === 2 && (await chip(page, "stan.critical").getAttribute("aria-pressed")) === "true");
  await clearFilters(page);
  await pauza(250);
  wynik("„Wyczyść” zdejmuje wszystkie filtry z adresu", (await hash(page)) === "#/platformy" && (await rows(page, "platformy").count()) === 14, await hash(page));
  await search(page, "danaco-nexus");
  await pauza(300);
  wynik("szukanie po serwerze: platformy mające składniki na danaco-nexus", (await rows(page, "platformy").count()) === 3 && /q=danaco-nexus/.test(await hash(page)), (await names(page, "platformy")).join("|"));
  await search(page, "lynx");
  await pauza(300);
  wynik("szukanie: ?q= w adresie i jeden wynik", (await hash(page)) === "#/platformy?q=lynx" && (await names(page, "platformy")).join("|") === "Danaco Lynx", await hash(page));
  await search(page, "zzz-nie-ma");
  await pauza(300);
  wynik("szukanie bez wyników: komunikat zamiast pustej tabeli", /Nic nie pasuje do filtrów/.test(await tx(page.locator("#widok"))) && (await rows(page, "platformy").count()) === 0);
  await search(page, "");
  await pauza(300);
  await table(page, "platformy").locator('[data-akcja="table-sort"][data-kolumna="name"]').click();
  wynik("sortowanie po nazwie: ?sort=name, pierwsza „Danaco AiO”", (await hash(page)) === "#/platformy?sort=name" && (await names(page, "platformy"))[0] === "Danaco AiO", await hash(page));
  await table(page, "platformy").locator('[data-akcja="table-sort"][data-kolumna="alarms"]').click();
  await table(page, "platformy").locator('[data-akcja="table-sort"][data-kolumna="alarms"]').click();
  wynik("sortowanie po alarmach malejąco: platforma z alarmem krytycznym (Lex) pierwsza", (await names(page, "platformy"))[0] === "Danaco Lex", (await names(page, "platformy")).slice(0, 3).join("|"));
  await table(page, "platformy").locator('[data-akcja="table-sort"][data-kolumna="alarms"]').click();
  wynik("trzecie kliknięcie zdejmuje sortowanie z adresu", (await hash(page)) === "#/platformy", await hash(page));
  await table(page, "platformy").locator('tr[data-row="lex"] [data-akcja="table-toggle"]').click();
  const ocena = await table(page, "platformy").locator("tr[data-detail]").waitFor({ timeout: 6000 }).then(() => tx(table(page, "platformy").locator("tr[data-detail]")));
  wynik("wiersz rozwija ocenę składników platformy i zapisuje się w adresie jako ?row=", /Usługi/.test(ocena) && /Alarmy/.test(ocena) && /row=lex/.test(await hash(page)), ocena);
  await table(page, "platformy").locator('tr[data-row="lex"] [data-akcja="table-toggle"]').click();
  await dtKlikAkcje(table(page, "platformy").locator('tr[data-row="lex"] [data-akcja="table-action"]'));
  const panel = page.locator('[data-detail-panel="platformy"]');
  await panel.waitFor({ timeout: 4000 });
  const panelText = await tx(panel);
  wynik("„Szczegóły” otwiera panel platformy z faktami, powiązaniami i adresem ?panel=", /Danaco Lex/.test(panelText) && /Wersja produkcji/.test(panelText) && /danaco-server/.test(panelText) && /panel=lex/.test(await hash(page)), panelText.slice(0, 300));
  await panel.locator('[data-akcja="panel-page"]').click();
  await page.waitForFunction(() => location.hash === "#/platformy/lex", null, { timeout: 8000 });
  await waitForView(page, '[data-section="platforma-ocena"]');
  wynik("„Otwórz jako stronę” otwiera widok platformy #/platformy/lex", (await hash(page)) === "#/platformy/lex" && (await tx(page.locator("#tytul-widoku"))) === "Danaco Lex");
  await page.locator('a[data-akcja="back"]').click();
  await page.waitForFunction(() => location.hash === "#/platformy" || location.hash.startsWith("#/platformy?"), null, { timeout: 8000 });
  wynik("„Wstecz” z widoku platformy wraca na listę", (await hash(page)).startsWith("#/platformy"));
  wynik("lista: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  const counter = await P.licznik();
  wynik("lista: kilka pobrań listy na całą sesję, bez pętli żądań", counter.platforms && counter.platforms.list >= 1 && counter.platforms.list <= 4, JSON.stringify(counter.platforms));
  await kontekst.close();
}

/* ---------- Widok platformy ---------- */
async function scenarioPlatform(browser) {
  await ustaw();
  const { kontekst, strona: page, bledy } = await otworz(browser, "#/platformy/lex");
  await waitForView(page, '[data-section="platforma-ocena"]');
  wynik("platforma: tytuł, plakietka „Nie działa”, okruszki i „Wstecz” do listy", (await tx(page.locator("#tytul-widoku"))) === "Danaco Lex" && /Nie działa/.test(await tx(page.locator(".header-strony-tytul-blok")))
    && (await crumbs(page)).join("|") === "Pulpit|Witryny|Platformy|Danaco Lex" && (await page.locator('a[data-akcja="back"]').count()) === 1, (await crumbs(page)).join("|"));
  const tabs = await texts(page.locator("[data-karta]"));
  wynik("platforma: sześć kart w adresie (przegląd, dostępność, usługi i kontenery, bazy, wydania, alarmy) z licznikami", tabs.length === 6 && /^Dostępność3$/.test(tabs[1]) && /^Usługi i kontenery8$/.test(tabs[2]) && /^Bazy danych2$/.test(tabs[3]) && /^Alarmy1$/.test(tabs[5]), tabs.join("|"));
  const stats = await facts(page);
  wynik("platforma: metryki — adresy, usługi, kontenery, bazy z rozmiarem, certyfikat, alarmy", stats.length >= 6 && /^Adresy2 z 2/.test(stats[0]) && /^Usługi5 z 6/.test(stats[1]) && /^Kontenery1 z 1/.test(stats[2]) && /47,7/.test(stats[3]) && /^Certyfikat60 dni/.test(stats[4]) && /^Alarmy1/.test(stats[5]), stats.join(" | "));
  const version = await tx(page.locator('[data-section="platforma-wersja"]'));
  wynik("platforma: wersja produkcji i ostatnie wydanie z rejestru wydań", /2026-10-14-990814b4/.test(version) && /Ostatnie wydanie/.test(version) && /danaco-server/.test(stats.join(" ")), version);
  const messages = await texts(page.locator("[data-karta-tresc] .message"));
  wynik("przegląd: powód stanu krytycznego — usługa danaco-lex-query.service nie działa", messages.some((k) => /Nie działa: danaco-lex-query\.service/.test(k)), messages.join(" | "));
  const rating = await texts(table(page, "platforma-ocena").locator("tbody tr[data-row]"));
  wynik("przegląd: ocena siedmiu składników; usługi i alarmy krytyczne, kontenery i bazy w normie", rating.length === 7 && /Usługi.*Nie działa/.test(rating[2]) && /Kontenery.*Działa/.test(rating[3]) && /Bazy danych.*Działa/.test(rating[4]) && /Alarmy.*Nie działa/.test(rating[5]), rating.join(" || "));
  const links = await page.locator("[data-powiazane] a").evaluateAll((els) => els.map((e) => [e.textContent.trim(), e.getAttribute("href")]));
  wynik("przegląd: odnośniki do projektu, przeglądarki i odwiedzin platformy", links.some((l) => l[1] === "#/projekty/danaco-lex") && links.some((l) => l[1] === "#/przegladarka?projekt=danaco-lex") && links.some((l) => l[1] === "#/odwiedziny?witryna=danaco-lex.pl")
    && links.some((l) => l[1] === "#/strony") && links.some((l) => l[1] === "#/uslugi-firmy"), JSON.stringify(links));
  wynik("przegląd: akcja główna „Projekt” prowadzi do #/projekty/danaco-lex", (await page.locator('[data-akcja="project"]').getAttribute("href")) === "#/projekty/danaco-lex");
  await page.locator('[data-akcja="more"]').click();
  const more = await page.locator('#widok [role="menuitem"]').evaluateAll((els) => els.map((e) => [e.textContent.trim(), e.getAttribute("href")]));
  wynik("menu „Więcej”: Przeglądarka, Odwiedziny platformy, Platformy i Strony i usługi (bez czynności niszczących)", more.length === 4 && more[0][1] === "#/przegladarka?projekt=danaco-lex" && more[1][1] === "#/odwiedziny?witryna=danaco-lex.pl" && more[2][1] === "#/platformy" && more[3][1] === "#/strony", JSON.stringify(more));
  await page.keyboard.press("Escape");
  await zrzut(page, "platform-overview--1366");
  await dostepnosc(page, "platforma lex, przegląd 1366 px");

  await page.locator('[data-karta="dostepnosc"]').click();
  await page.waitForFunction(() => location.hash === "#/platformy/lex?karta=dostepnosc");
  await waitForView(page, '[data-table="platforma-adresy"]');
  const addresses = await texts(rows(page, "platforma-adresy"));
  wynik("dostępność: adresy platformy ze stanem, odpowiedzią, certyfikatem i dostępnością 24 godz. / 7 / 30 dni; testowy na końcu", addresses.length === 3 && /danaco-lex\.pl/.test(addresses[0]) && /60 dni/.test(addresses[0]) && /100%/.test(addresses[0]) && /99,98%/.test(addresses[0]) && /testowy/.test(addresses[2]), addresses.join(" || "));
  wynik("dostępność: „Monitoring” w wierszu prowadzi do szczegółów sprawdzania w module Strony", (await rows(page, "platforma-adresy").first().locator('[data-akcja="table-action"]').getAttribute("href")) === "#/strony/https%3Adanaco-lex.pl");
  wynik("dostępność: tabela certyfikatów TLS z datą ważności", (await rows(page, "platforma-certyfikaty").count()) === 2 && /60 dni/.test(await tx(table(page, "platforma-certyfikaty"))));
  await zrzut(page, "platform-availability--1366");
  await dostepnosc(page, "platforma lex, dostępność 1366 px");

  await page.locator('[data-karta="skladniki"]').click();
  await page.waitForFunction(() => location.hash === "#/platformy/lex?karta=skladniki");
  await waitForView(page, '[data-table="platforma-uslugi"]');
  const units = await texts(rows(page, "platforma-uslugi"));
  wynik("usługi: usługa w awarii na początku z oceną, usługi obu serwerów, zatrzymana celowo na końcu", units.length === 7 && /danaco-lex-query\.service.*Awaria/.test(units[0]) && /danaco-lex-mcp-pp\.service.*Zatrzymana celowo/.test(units[6]), units.slice(0, 2).join(" || ") + " … " + units[6]);
  wynik("usługi: „Szczegóły” w wierszu prowadzą do usługi na serwerze", (await rows(page, "platforma-uslugi").first().locator('[data-akcja="table-action"]').getAttribute("href")) === "#/serwer/danaco-server/uslugi/danaco-lex-query.service");
  wynik("kontenery: Qdrant z linkiem do szczegółów kontenera", (await rows(page, "platforma-kontenery").first().locator('[data-akcja="table-action"]').getAttribute("href")) === "#/serwer/danaco-server/kontenery/qdrant");
  await zrzut(page, "platform-components--1366");
  await dostepnosc(page, "platforma lex, usługi i kontenery 1366 px");

  await page.locator('[data-karta="bazy"]').click();
  await page.waitForFunction(() => location.hash === "#/platformy/lex?karta=bazy");
  await waitForView(page, '[data-table="platforma-bazy"]');
  const databases = await texts(rows(page, "platforma-bazy"));
  wynik("bazy: PostgreSQL i Qdrant ze stanem, rozmiarem katalogu danych i źródłem", databases.length === 2 && /PostgreSQL.*41,5 GiB/.test(databases[0]) && /Qdrant.*6,2 GiB/.test(databases[1]) && /Usługa/.test(databases[0]) && /Kontener/.test(databases[1]), databases.join(" || "));
  await zrzut(page, "platform-databases--1366");

  await page.locator('[data-karta="wydania"]').click();
  await page.waitForFunction(() => location.hash === "#/platformy/lex?karta=wydania");
  await waitForView(page, '[data-table="platforma-wydania"]');
  const releases = await tx(table(page, "platforma-wydania"));
  wynik("wydania: wersja produkcji, skrót commita, czas zbudowania i liczba wydań", /danaco-lex/.test(releases) && /2026-10-14-990814b4/.test(releases) && /990814b4/.test(releases) && /Zbudowano/i.test(releases), releases);
  await zrzut(page, "platform-releases--1366");

  await page.locator('[data-karta="alarmy"]').click();
  await page.waitForFunction(() => location.hash === "#/platformy/lex?karta=alarmy");
  await waitForView(page, '[data-table="platforma-alarmy"]');
  wynik("alarmy: alarm usługi z odnośnikiem do szczegółów alarmu na serwerze", /Krytyczny/.test(await tx(table(page, "platforma-alarmy"))) && (await rows(page, "platforma-alarmy").first().locator('[data-akcja="table-action"]').getAttribute("href")) === "#/serwer/danaco-server/alarmy/usluga%3Adanaco-lex-query.service%3Akrytyczny");
  await page.locator('[data-karta="przeglad"]').click();
  await page.waitForFunction(() => location.hash === "#/platformy/lex");
  await waitForView(page, '[data-section="platforma-ocena"]');
  wynik("karta „Przegląd” jest domyślna i znika z adresu", (await hash(page)) === "#/platformy/lex" && (await page.locator('[data-section="platforma-ocena"]').count()) === 1);
  await page.goto(P.plik("zywa.html", "#/platformy/lex?karta=bazy"));
  await waitForView(page, '[data-table="platforma-bazy"]');
  wynik("wejście wprost na kartę z adresu (?karta=bazy) i aktywna karta w nagłówku", (await page.locator('[data-karta][aria-current="page"]').getAttribute("data-karta")) === "bazy");
  await page.evaluate(() => { location.hash = "#/platformy/lex?karta=nie-ma"; });
  await pauza(400);
  wynik("nieznana karta w adresie: widok pokazuje przegląd", (await page.locator('[data-section="platforma-ocena"]').count()) === 1);
  wynik("platforma: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

async function scenarioOtherPlatforms(browser) {
  await ustaw();
  const { kontekst, strona: page, bledy } = await otworz(browser, "#/platformy/e-kancelaria");
  await waitForView(page, '[data-section="platforma-ocena"]');
  wynik("e-kancelaria.app: stan „Działa”, dwa programy w rejestrze wydań", /Działa/.test(await tx(page.locator(".header-strony-tytul-blok"))) && /Wydania\s*2/.test(await tx(page.locator('[data-karta="wydania"]'))));
  await page.locator('[data-karta="bazy"]').click();
  await waitForView(page, '[data-table="platforma-bazy"]');
  const databases = await tx(table(page, "platforma-bazy"));
  wynik("e-kancelaria.app: Cloudflare D1 ze stanem z celu sprawdzania i powodem braku rozmiaru", /Cloudflare D1/.test(databases) && /Baza zewnętrzna: rozmiar nie jest odczytywany/.test(databases) && /Zewnętrzna/.test(databases), databases);
  await goTo(page, "#/platformy/nexus-1?karta=dostepnosc", '[data-table="platforma-adresy"]');
  wynik("Nexus 1.0: certyfikat 9 dni to ostrzeżenie w tabeli adresów", /9 dni/.test(await tx(table(page, "platforma-adresy"))) && /Wymaga uwagi/.test(await tx(page.locator(".header-strony-tytul-blok"))));
  await goTo(page, "#/platformy/core", '[data-section="platforma-ocena"]');
  wynik("Danaco Core: adres MCP odpowiada 502 zamiast 401 — stan „Nie działa” z powodem", /Nie działa/.test(await tx(page.locator(".header-strony-tytul-blok"))) && /mcp\.danaco-core\.pl/.test(await tx(page.locator("[data-karta-tresc] .message"))));
  await goTo(page, "#/platformy/lynx", '[data-section="platforma-ocena"]');
  wynik("Lynx: platforma bez adresów — składnik „Adresy” nie dotyczy, a odnośnik do odwiedzin nie jest pokazywany", /Nie dotyczy tej platformy/.test(await tx(table(page, "platforma-ocena"))) && (await page.locator("#widok").locator(`a[href^="#/odwiedziny"]`).count()) === 0);
  await goTo(page, "#/platformy/diagnostic?karta=wydania", '[data-table="platforma-wydania"]');
  wynik("Diagnostic: wersja z pliku wersji (fac5fe72)", /fac5fe72/.test(await tx(table(page, "platforma-wydania"))) && /z pliku wersji/.test(await tx(table(page, "platforma-wydania"))));
  await page.evaluate(() => { location.hash = "#/platformy/nie-ma-takiej"; });
  await page.waitForFunction(() => /Nie ma takiej platformy/.test(document.querySelector("#tytul-widoku").textContent), null, { timeout: 10000 });
  wynik("nieznana platforma: komunikat „Nie ma takiej platformy” i przejście do listy", (await page.locator('[data-akcja="platforms"][href="#/platformy"]').count()) === 1);
  wynik("platformy: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

/* ---------- Usługi firmy ---------- */
async function scenarioCompanyServices(browser) {
  await ustaw();
  const { kontekst, strona: page, bledy } = await otworz(browser, "#/uslugi-firmy");
  await waitForView(page, '[data-table="uslugi-firmy"] tbody tr[data-row]');
  wynik("usługi firmy: tytuł i okruszki", (await tx(page.locator("#tytul-widoku"))) === "Usługi firmy" && (await crumbs(page)).join("|") === "Pulpit|Witryny|Usługi firmy", (await crumbs(page)).join("|"));
  const listed = await names(page, "uslugi-firmy");
  wynik("usługi firmy: MCP, API, poczta i worker Cloudflare w katalogu; najgorsze stany na początku", listed.length === 15 && listed[0] === "MCP LexAI Pro" && listed.includes("Worker Cloudflare e-kancelaria") && listed.includes("Poczta danaco-group.pl") && listed.includes("API Danaco Nexus"), listed.join("|"));
  const mcp = await tx(page.locator('[data-table="uslugi-firmy"] tr[data-row]', { hasText: "MCP LexAI Pro" }));
  wynik("usługi firmy: MCP — adres, rodzaj, platforma Core i stan „Nie działa” z powodem", /mcp\.danaco-core\.pl/.test(mcp) && /MCP/.test(mcp) && /Danaco Core/.test(mcp) && /Nie działa/.test(mcp) && /502/.test(mcp), mcp);
  const nexus = await tx(page.locator('[data-table="uslugi-firmy"] tr[data-row]', { hasText: "Aplikacja Danaco Nexus" }));
  wynik("usługi firmy: certyfikat 9 dni jako ostrzeżenie, dostępność 24 godz. / 7 / 30 dni", /9 dni/.test(nexus) && /100%/.test(nexus) && /Wymaga uwagi/.test(nexus), nexus);
  const nexusWiersz = page.locator('[data-table="uslugi-firmy"] tr[data-row]', { hasText: "Aplikacja Danaco Nexus" });
  await nexusWiersz.locator('[data-akcja="table-toggle"]').click();
  const nexusSzczegoly = await tx(page.locator('[data-table="uslugi-firmy"] tr[data-detail]').first());
  wynik("usługi firmy: dostępność 7 i 30 dni, rodzaj i sprawdzający w szczegółach wiersza (kolumny ukryte w tabeli)", /99,98%/.test(nexusSzczegoly) && /99,9%/.test(nexusSzczegoly) && /Sprawdza/.test(nexusSzczegoly), nexusSzczegoly);
  await nexusWiersz.locator('[data-akcja="table-toggle"]').click();
  const worker = page.locator('[data-table="uslugi-firmy"] tr[data-row]', { hasText: "Worker Cloudflare e-kancelaria" });
  await worker.locator('[data-akcja="table-toggle"]').click();
  const detail = page.locator('[data-table="uslugi-firmy"] tr[data-detail]');
  await detail.waitFor({ timeout: 6000 });
  wynik("usługi firmy: rozwinięcie pokazuje adresy usługi z odnośnikiem do modułu Strony", (await detail.locator('a[href="#/strony/https%3Aapi.e-kancelaria.app%2Fhealth"]').count()) === 1);
  wynik("usługi firmy: w rozwinięciu platforma prowadzi do jej widoku", (await detail.locator('a[href="#/platformy/e-kancelaria"]').count()) === 1);
  await worker.locator('[data-akcja="table-toggle"]').click();
  await zrzut(page, "company-services--1366");
  await dostepnosc(page, "usługi firmy 1366 px");
  await chip(page, "rodzaj.mail").click();
  wynik("filtr rodzaju: ?f=rodzaj.mail i trzy usługi poczty", (await hash(page)) === "#/uslugi-firmy?f=rodzaj.mail" && (await rows(page, "uslugi-firmy").count()) === 3, await hash(page));
  await chip(page, "stan.critical").click();
  wynik("filtr stanu łączy się z rodzajem: brak niedziałającej poczty — komunikat zamiast tabeli", /Nic nie pasuje do filtrów/.test(await tx(page.locator("#widok"))) && (await hash(page)) === "#/uslugi-firmy?f=rodzaj.mail,stan.critical", await hash(page));
  await clearFilters(page);
  await pauza(250);
  wynik("„Wyczyść” przywraca pełną listę usług", (await hash(page)) === "#/uslugi-firmy" && (await rows(page, "uslugi-firmy").count()) === 15);
  await search(page, "cloudflare");
  await pauza(300);
  wynik("szukanie usługi: ?q=cloudflare i jedna usługa", (await hash(page)) === "#/uslugi-firmy?q=cloudflare" && (await rows(page, "uslugi-firmy").count()) === 1, await hash(page));
  wynik("usługi firmy: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

/* ---------- Stany: błąd API, brak połączenia, wolna odpowiedź, pusta lista ---------- */
async function scenarioStates(browser) {
  await ustaw({ platforms: "blad" });
  let opened = await otworz(browser, "#/platformy");
  await waitForView(opened.strona, ".message");
  wynik("błąd API: komunikat z usługi i przycisk „Spróbuj ponownie” bez pustej tabeli", /Spróbuj za kilka sekund/.test(await tx(opened.strona.locator(".message"))) && (await table(opened.strona, "platformy").count()) === 0 && (await opened.strona.locator('[data-akcja="retry"]').count()) === 1);
  await ustaw({ platforms: "ok" });
  await opened.strona.locator('[data-akcja="retry"]').click();
  await waitForView(opened.strona, '[data-table="platformy"] tbody tr[data-row]');
  wynik("po „Spróbuj ponownie” lista się wczytuje", (await rows(opened.strona, "platformy").count()) === 14);
  await opened.kontekst.close();

  await ustaw({ platforms: "blad" });
  opened = await otworz(browser, "#/platformy/lex");
  await waitForView(opened.strona, ".message");
  wynik("błąd API w widoku platformy: komunikat i ponowienie, karty nie są pokazane", /Spróbuj za kilka sekund/.test(await tx(opened.strona.locator(".message"))) && (await opened.strona.locator("[data-karta]").count()) === 0);
  await opened.kontekst.close();

  await ustaw({ platforms: "blad" });
  opened = await otworz(browser, "#/uslugi-firmy");
  await waitForView(opened.strona, ".message");
  wynik("błąd API w usługach firmy: komunikat i ponowienie", /Spróbuj za kilka sekund/.test(await tx(opened.strona.locator(".message"))) && (await table(opened.strona, "uslugi-firmy").count()) === 0);
  await opened.kontekst.close();

  await ustaw({ platforms: "pusta" });
  opened = await otworz(browser, "#/platformy");
  await waitForView(opened.strona, ".message-pusty");
  wynik("pusta lista: komunikat o braku platform i brak bloku „Bez platformy”", /Brak platform w danych serwerów/.test(await tx(opened.strona.locator(".header-strony"))) && (await opened.strona.locator('[data-section="platformy-bez"]').count()) === 0);
  await opened.kontekst.close();

  await ustaw({ platforms: "wolna" });
  opened = await otworz(browser, "#/platformy");
  await opened.strona.waitForSelector('[data-stan-zasobu="loading"]', { timeout: 8000 });
  wynik("wolna odpowiedź: szkielet zasobu zamiast pustej strony", /Wczytuję platform/.test(await tx(opened.strona.locator('[data-stan-zasobu="loading"]'))));
  await waitForView(opened.strona, '[data-table="platformy"] tbody tr[data-row]');
  wynik("wolna odpowiedź: lista pojawia się po odpowiedzi", (await rows(opened.strona, "platformy").count()) === 14);
  await opened.kontekst.close();
  await ustaw();

  // Strona otwarta bez połączenia z usługą: komunikat zamiast danych, ze szkieletem strony.
  const context = await browser.newContext({ viewport: { width: 1366, height: 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: "light", reducedMotion: "reduce" });
  const page = await context.newPage();
  await page.goto(P.plik("offline.html", "#/platformy"));
  await page.waitForFunction(() => !!document.querySelector("#tytul-widoku"), null, { timeout: 10000 });
  await pauza(500);
  wynik("bez połączenia: komunikat „dostępne po połączeniu z usługą” i brak odczytu API", /Dostępne po połączeniu z usługą diagnostyki/.test(await tx(page.locator("#widok"))) && (await table(page, "platformy").count()) === 0, await tx(page.locator("#widok")));
  await context.close();
}

/* ---------- Telefon i dostępność ---------- */
async function scenarioPhone(browser) {
  await ustaw();
  const { kontekst, strona: page, bledy } = await otworz(browser, "#/platformy", { szerokosc: 400, wysokosc: 800 });
  await waitForView(page, '[data-table="platformy"] tbody tr[data-row]');
  wynik("telefon 400 px: lista platform bez przewijania w poziomie", await bezNadmiaru(page));
  wynik("telefon 400 px: tabela w postaci kart, chipy filtrów dość wysokie do dotyku", (await page.locator('[data-table="platformy"] thead').evaluate((t) => getComputedStyle(t).position)) === "absolute"
    && (await page.locator(".filter-list-chip").first().evaluate((s) => s.getBoundingClientRect().height)) >= 36);
  await zrzut(page, "platforms-list--400");
  await dostepnosc(page, "lista platform 400 px");
  for (const [address, selector, name] of [["#/platformy/lex", '[data-section="platforma-ocena"]', "platform-overview"], ["#/platformy/lex?karta=dostepnosc", '[data-table="platforma-adresy"]', "platform-availability"],
    ["#/platformy/lex?karta=skladniki", '[data-table="platforma-uslugi"]', "platform-components"], ["#/platformy/lex?karta=bazy", '[data-table="platforma-bazy"]', "platform-databases"], ["#/uslugi-firmy", '[data-table="uslugi-firmy"]', "company-services"]]) {
    await goTo(page, address, selector);
    wynik("telefon 400 px: " + address + " bez przewijania w poziomie", await bezNadmiaru(page));
    await zrzut(page, name + "--400");
    await dostepnosc(page, address + " 400 px");
  }
  wynik("telefon: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

(async () => {
  let browser;
  try {
    browser = await chromium.launch();
  } catch (blad) {
    console.log("POMIN  brak przeglądarki Chromium dla Playwright: " + String(blad.message).split("\n")[0]);
    process.exitCode = KOD_BRAK_PRZEGLADARKI;
    return;
  }
  const listen = gniazdo === undefined ? port : "fd:3";
  const stdio = gniazdo === undefined ? "inherit" : ["inherit", "inherit", "inherit", Number(gniazdo)];
  const stubServer = spawn("node", [path.join(__dirname, "stub-api.cjs"), listen, path.join(katalog, "stan.json")], { stdio });
  const selected = process.env.DANACO_SCENARIUSZE ? process.env.DANACO_SCENARIUSZE.split(",") : null;
  try {
    await P.czekajNaSerwerProbny();
    const all = { scenarioList, scenarioPlatform, scenarioOtherPlatforms, scenarioCompanyServices, scenarioStates, scenarioPhone };
    for (const [name, scenario] of Object.entries(all)) {
      if ((selected && !selected.includes(name)) || !przejmij(name)) continue;
      await P.stub("/_stan", JSON.parse(fs.readFileSync(path.join(katalog, "stan.json"), "utf8")));
      const start = performance.now();
      try {
        await scenario(browser);
      } catch (blad) {
        wynik(name + ": scenariusz przerwany wyjątkiem", false, String(blad.stack).split("\n").slice(0, 6).join(" / "));
      }
      console.log(`CZAS  ${name} ${((performance.now() - start) / 1000).toFixed(1)} s`);
    }
  } finally {
    stubServer.kill();
    await browser.close();
  }
  const failed = P.nieudane();
  console.log(failed === 0 ? "\nWszystkie sprawdzenia przeszły." : `\nNieudane sprawdzenia: ${failed}.`);
  process.exitCode = failed === 0 ? 0 : 1;
})();
