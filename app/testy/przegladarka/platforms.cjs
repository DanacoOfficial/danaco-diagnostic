// Scenariusze widoków Platformy i Usługi firmy w prawdziwej przeglądarce na serwerze próbnym API: lista platform z oceną stanu, filtry (stan, serwer, szukanie) i sortowanie
// w adresie, odświeżenie strony z zachowanymi filtrami, składniki bez platformy, widok platformy (karty w adresie: przegląd, dostępność, usługi i kontenery, bazy, wydania, alarmy,
// odnośniki do projektu, przeglądarki i odwiedzin), nieznana platforma, stany błędu i brak połączenia, usługi firmy (filtry, szczegóły adresów), telefon 400 px, axe-core.
// Odpowiedzi API zapisuje test z prawdziwego kodu zaplecza (`testy/platforms_helpers.py`, pliki platforms-*.json obok stanu). Teksty czytane przez textContent, bo style
// zamieniają część nagłówków na wielkie litery.
// Uruchomienie: node platforms.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenariusze.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./kolejka.cjs");
const { pomoce } = require("./pomoce-config.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const KOD_BRAK_PRZEGLADARKI = 3;
const P = pomoce(katalog, port);
const { wynik, ustaw, pauza, otworz, zrzut, dostepnosc, bezNadmiaru } = P;
if (process.env.DANACO_ZRZUTY) fs.mkdirSync(process.env.DANACO_ZRZUTY, { recursive: true });

const hash = (page) => page.evaluate(() => location.hash);
const normalize = (s) => s.replace(/\s+/g, " ").trim();
const tx = (locator) => locator.first().evaluate((e) => e.textContent.replace(/\s+/g, " ").trim());
const texts = (locator) => locator.evaluateAll((els) => els.map((e) => e.textContent.replace(/\s+/g, " ").trim()));
const rows = (page, table) => page.locator(`#${table} tbody tr:not(.tabela-wiersz-pusty)`);
const names = (page, table) => texts(page.locator(`#${table} tbody tr:not(.tabela-wiersz-pusty) td.tabela-komorka-glowna .tabela-nazwa-wiersza`));
const crumbs = (page) => texts(page.locator(".naglowek-strony-okruszki li"));
const choose = async (page, label, value) => { await page.locator(`select[aria-label="${label}"]`).selectOption(value); await pauza(250); };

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
  await waitForView(page, "#platforms-table");
  wynik("lista: tytuł, okruszki i brak błędów ładowania pakietu", (await tx(page.locator("#tytul-widoku"))) === "Platformy" && (await crumbs(page)).join("|") === "Pulpit|Witryny|Platformy" && bledy.length === 0, (await crumbs(page)).join("|") + " " + JSON.stringify(bledy));
  const listed = await names(page, "platforms-table");
  wynik("lista: czternaście platform z realnej listy, najgorsze na początku, potem alfabetycznie", listed.length === 14 && listed.slice(0, 3).join("|") === "Danaco Core|Danaco Lex|Danaco Nexus 1.0" && listed.includes("e-kancelaria.app") && listed.includes("Danaco Nexus 2.0") && listed.includes("Danaco Group www"), listed.join("|"));
  const states = await texts(page.locator('#platforms-table tbody tr td[data-etykieta="Stan"] .plakietka'));
  wynik("lista: stan z reguł — dwie platformy nie działają, jedna wymaga uwagi (certyfikat 9 dni)", states.slice(0, 3).join("|") === "Nie działa|Nie działa|Wymaga uwagi" && states.filter((x) => x === "Działa").length === 11, states.join("|"));
  const stats = await texts(page.locator(".statystyki-statystyka"));
  wynik("lista: liczby platform i stanów w statystykach", /^14\s*Platform/.test(stats[0]) && /^2\s*Nie działa/.test(stats[1]) && /^1\s*Wymaga uwagi/.test(stats[2]) && /^0\s*Brak danych/.test(stats[3]), stats.join(" | "));
  wynik("lista: certyfikat 9 dni jako ostrzeżenie w wierszu Nexusa", /9 dni/.test(await tx(page.locator('#platforms-table tr[data-klucz="platforms-table|nexus-1"]'))));
  const lex = await tx(page.locator('#platforms-table tr[data-klucz="platforms-table|lex"]'));
  wynik("lista: wersja, serwer i rozmiar baz widoczne w wierszu Lexa", /2026-10-14-990814b4/.test(lex) && /danaco-server/.test(lex) && /47,7 GiB/.test(lex), lex);
  const unassigned = await tx(page.locator("section", { hasText: "Bez platformy" }));
  wynik("lista: składniki bez platformy (adres hp.danaco-group.pl i kontener próbny)", /hp\.danaco-group\.pl/.test(unassigned) && /kui-proba-1011/.test(unassigned), unassigned);
  wynik("lista: licznik „Pokazano 14 z 14”", /Pokazano 14 z 14/.test(await tx(page.locator(".platforms-counter"))));
  await zrzut(page, "platforms-list--1366");
  await dostepnosc(page, "lista platform 1366 px");

  await choose(page, "Stan", "critical");
  wynik("filtr stanu: adres z ?stan=critical, dwie platformy, znacznik „Wyczyść”", (await hash(page)) === "#/platformy?stan=critical" && (await rows(page, "platforms-table").count()) === 2 && (await page.locator(".platforms-clear").count()) === 1, await hash(page));
  await choose(page, "Serwer", "danaco-server");
  // Kolejność parametrów w adresie wynika z rejestru parametrów (`trasy.js`), więc test porównuje zbiór parametrów, nie ich kolejność.
  const parametryAdresu = async () => (await hash(page)).split("?").slice(1).join("?").split("&").sort().join("&");
  wynik("filtr serwera łączy się ze stanem w adresie", (await hash(page)).startsWith("#/platformy?") && (await parametryAdresu()) === "serwer=danaco-server&stan=critical" && (await rows(page, "platforms-table").count()) === 2, await hash(page));
  await page.goto(P.plik("zywa.html", "#/platformy?stan=critical&serwer=danaco-server"));
  await waitForView(page, "#platforms-table");
  wynik("odświeżenie strony zachowuje filtry z adresu", (await rows(page, "platforms-table").count()) === 2 && (await page.locator('select[aria-label="Stan"]').inputValue()) === "critical" && (await page.locator('select[aria-label="Serwer"]').inputValue()) === "danaco-server");
  await page.locator(".platforms-clear").click();
  await pauza(250);
  wynik("„Wyczyść” zdejmuje wszystkie filtry z adresu", (await hash(page)) === "#/platformy" && (await rows(page, "platforms-table").count()) === 14 && (await page.locator(".platforms-clear").count()) === 0, await hash(page));
  await choose(page, "Serwer", "danaco-nexus");
  wynik("filtr serwera danaco-nexus: platformy mające składniki na tym serwerze", (await rows(page, "platforms-table").count()) === 3, (await names(page, "platforms-table")).join("|"));
  await choose(page, "Serwer", "wszystkie");
  await page.locator('input[type="search"][aria-label="Szukaj platformy"]').fill("lynx");
  await pauza(300);
  wynik("szukanie: ?q= w adresie i jeden wynik", (await hash(page)) === "#/platformy?q=lynx" && (await names(page, "platforms-table")).join("|") === "Danaco Lynx", await hash(page));
  await page.locator('input[type="search"][aria-label="Szukaj platformy"]').fill("zzz-nie-ma");
  await pauza(300);
  wynik("szukanie bez wyników: komunikat zamiast pustej tabeli", /Żadna platforma nie pasuje do filtrów/.test(await tx(page.locator("#widok"))) && (await page.locator("#platforms-table").count()) === 0);
  await page.locator('input[type="search"][aria-label="Szukaj platformy"]').fill("");
  await pauza(300);
  await choose(page, "Sortuj", "nazwa");
  wynik("sortowanie po nazwie: ?sortuj=nazwa, pierwsza „Danaco AiO”", (await hash(page)) === "#/platformy?sortuj=nazwa" && (await names(page, "platforms-table"))[0] === "Danaco AiO", await hash(page));
  await choose(page, "Sortuj", "certyfikat");
  wynik("sortowanie po certyfikacie: najbliższe wygaśnięcie pierwsze (Nexus, 9 dni)", (await names(page, "platforms-table"))[0] === "Danaco Nexus 1.0", (await names(page, "platforms-table")).slice(0, 3).join("|"));
  await choose(page, "Sortuj", "stan");
  wynik("sortowanie po stanie jest domyślne i znika z adresu", (await hash(page)) === "#/platformy", await hash(page));
  await page.evaluate(() => { location.hash = "#/platformy?stan=zly&serwer=obcy&sortuj=zly"; });
  await pauza(400);
  wynik("niepoprawne parametry adresu wracają do wartości domyślnych", (await rows(page, "platforms-table").count()) === 14 && (await page.locator('select[aria-label="Stan"]').inputValue()) === "wszystkie" && (await page.locator('select[aria-label="Sortuj"]').inputValue()) === "stan");
  await page.evaluate(() => { location.hash = "#/platformy"; });
  await pauza(300);
  await page.locator('#platforms-table tr[data-klucz="platforms-table|lex"] a.tabela-nazwa-wiersza').click();
  await page.waitForFunction(() => location.hash === "#/platformy/lex", null, { timeout: 8000 });
  await waitForView(page, "#blok-platform-rating");
  wynik("odnośnik w wierszu otwiera widok platformy #/platformy/lex", (await hash(page)) === "#/platformy/lex" && (await tx(page.locator("#tytul-widoku"))) === "Danaco Lex");
  await page.locator('a[data-akcja="back"]').click();
  await page.waitForFunction(() => location.hash === "#/platformy", null, { timeout: 8000 });
  wynik("„Wstecz” z widoku platformy wraca na listę", (await hash(page)) === "#/platformy");
  wynik("lista: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  const counter = await P.licznik();
  wynik("lista: kilka pobrań listy na całą sesję, bez pętli żądań", counter.platforms && counter.platforms.list >= 1 && counter.platforms.list <= 4, JSON.stringify(counter.platforms));
  await kontekst.close();
}

/* ---------- Widok platformy ---------- */
async function scenarioPlatform(browser) {
  await ustaw();
  const { kontekst, strona: page, bledy } = await otworz(browser, "#/platformy/lex");
  await waitForView(page, "#blok-platform-rating");
  wynik("platforma: tytuł, plakietka „Nie działa”, okruszki i „Wstecz” do listy", (await tx(page.locator("#tytul-widoku"))) === "Danaco Lex" && /Nie działa/.test(await tx(page.locator(".naglowek-strony-tytul-blok")))
    && (await crumbs(page)).join("|") === "Pulpit|Witryny|Platformy|Danaco Lex" && (await page.locator('a[data-akcja="back"]').count()) === 1, (await crumbs(page)).join("|"));
  const tabs = await texts(page.locator(".page-tabs-tab"));
  wynik("platforma: sześć kart w adresie (przegląd, dostępność, usługi i kontenery, bazy, wydania, alarmy) z licznikami", tabs.length === 6 && /^Dostępność3$/.test(tabs[1]) && /^Usługi i kontenery8$/.test(tabs[2]) && /^Bazy danych2$/.test(tabs[3]) && /^Alarmy1$/.test(tabs[5]), tabs.join("|"));
  const stats = await texts(page.locator(".statystyki-statystyka"));
  wynik("platforma: statystyki — adresy, usługi, kontenery, bazy z rozmiarem, certyfikat, alarmy", stats.length === 6 && /^2 z 2\s*Adresy/.test(stats[0]) && /^5 z 6\s*Usługi/.test(stats[1]) && /^1 z 1\s*Kontenery/.test(stats[2]) && /47,7/.test(stats[3]) && /^60 dni\s*Certyfikat/.test(stats[4]) && /^1\s*Alarmy/.test(stats[5]), stats.join(" | "));
  const summary = await tx(page.locator(".naglowek-strony-skrot"));
  wynik("platforma: w skrócie serwer, wersja produkcji i ostatnie wydanie z rejestru wydań", /danaco-server/.test(summary) && /2026-10-14-990814b4/.test(summary) && /Ostatnie wydanie/.test(summary), summary);
  const messages = await texts(page.locator(".platforms-tab-content .komunikat"));
  wynik("przegląd: powód stanu krytycznego — usługa danaco-lex-query.service nie działa", messages.some((k) => /Nie działa: danaco-lex-query\.service/.test(k)), messages.join(" | "));
  const rating = await texts(page.locator("#platform-rating-table tbody tr"));
  wynik("przegląd: ocena siedmiu składników; usługi i alarmy krytyczne, kontenery i bazy w normie", rating.length === 7 && /Usługi.*Nie działa/.test(rating[2]) && /Kontenery.*Działa/.test(rating[3]) && /Bazy danych.*Działa/.test(rating[4]) && /Alarmy.*Nie działa/.test(rating[5]), rating.join(" || "));
  const links = await page.locator(".platforms-links a").evaluateAll((els) => els.map((e) => [e.textContent.trim(), e.getAttribute("href")]));
  wynik("przegląd: odnośniki do projektu, przeglądarki i odwiedzin platformy", links.some((l) => l[1] === "#/projekty/danaco-lex") && links.some((l) => l[1] === "#/przegladarka?projekt=danaco-lex") && links.some((l) => l[1] === "#/odwiedziny?witryna=danaco-lex.pl")
    && links.some((l) => l[1] === "#/strony") && links.some((l) => l[1] === "#/uslugi-firmy"), JSON.stringify(links));
  wynik("przegląd: akcja główna „Projekt” prowadzi do #/projekty/danaco-lex", (await page.locator('[data-akcja="project"]').getAttribute("href")) === "#/projekty/danaco-lex");
  await page.locator('[data-akcja="more"]').click();
  const more = await page.locator(".action-menu-item").evaluateAll((els) => els.map((e) => [e.textContent.trim(), e.getAttribute("href")]));
  wynik("menu „Więcej”: Przeglądarka, Odwiedziny platformy i Strony i usługi (bez czynności niszczących)", more.length === 3 && more[0][1] === "#/przegladarka?projekt=danaco-lex" && more[1][1] === "#/odwiedziny?witryna=danaco-lex.pl" && more[2][1] === "#/strony", JSON.stringify(more));
  await page.keyboard.press("Escape");
  await zrzut(page, "platform-overview--1366");
  await dostepnosc(page, "platforma lex, przegląd 1366 px");

  await page.locator('.page-tabs-tab[data-karta="dostepnosc"]').click();
  await page.waitForFunction(() => location.hash === "#/platformy/lex?karta=dostepnosc");
  await waitForView(page, "#platform-addresses-table");
  const addresses = await texts(page.locator("#platform-addresses-table tbody tr"));
  wynik("dostępność: adresy platformy ze stanem, odpowiedzią, certyfikatem i dostępnością 24 godz. / 7 / 30 dni; testowy na końcu", addresses.length === 3 && /danaco-lex\.pl/.test(addresses[0]) && /60 dni/.test(addresses[0]) && /100%/.test(addresses[0]) && /99,98%/.test(addresses[0]) && /testowy/.test(addresses[2]), addresses.join(" || "));
  wynik("dostępność: odnośnik adresu prowadzi do szczegółów sprawdzania w module Strony", (await page.locator("#platform-addresses-table a.tabela-nazwa-wiersza").first().getAttribute("href")) === "#/strony/https%3Adanaco-lex.pl");
  wynik("dostępność: tabela certyfikatów TLS z datą ważności", (await page.locator("#platform-certificates-table tbody tr").count()) === 2 && /60 dni/.test(await tx(page.locator("#platform-certificates-table"))));
  await zrzut(page, "platform-availability--1366");
  await dostepnosc(page, "platforma lex, dostępność 1366 px");

  await page.locator('.page-tabs-tab[data-karta="skladniki"]').click();
  await page.waitForFunction(() => location.hash === "#/platformy/lex?karta=skladniki");
  await waitForView(page, "#platform-units-table");
  const units = await texts(page.locator("#platform-units-table tbody tr"));
  wynik("usługi: usługa w awarii na początku z oceną, usługi obu serwerów, zatrzymana celowo na końcu", units.length === 7 && /danaco-lex-query\.service.*Awaria/.test(units[0]) && /danaco-lex-mcp-pp\.service.*Zatrzymana celowo/.test(units[6]), units.slice(0, 2).join(" || ") + " … " + units[6]);
  wynik("usługi: nazwa usługi prowadzi do jej szczegółów na serwerze", (await page.locator("#platform-units-table a.tabela-nazwa-wiersza").first().getAttribute("href")) === "#/serwer/danaco-server/uslugi/danaco-lex-query.service");
  wynik("kontenery: Qdrant z linkiem do szczegółów kontenera", (await page.locator("#platform-containers-table a.tabela-nazwa-wiersza").first().getAttribute("href")) === "#/serwer/danaco-server/kontenery/qdrant");
  await zrzut(page, "platform-components--1366");
  await dostepnosc(page, "platforma lex, usługi i kontenery 1366 px");

  await page.locator('.page-tabs-tab[data-karta="bazy"]').click();
  await page.waitForFunction(() => location.hash === "#/platformy/lex?karta=bazy");
  await waitForView(page, "#platform-databases-table");
  const databases = await texts(page.locator("#platform-databases-table tbody tr"));
  wynik("bazy: PostgreSQL i Qdrant ze stanem, rozmiarem katalogu danych i źródłem", databases.length === 2 && /PostgreSQL.*41,5 GiB/.test(databases[0]) && /Qdrant.*6,2 GiB/.test(databases[1]) && /Usługa/.test(databases[0]) && /Kontener/.test(databases[1]), databases.join(" || "));
  await zrzut(page, "platform-databases--1366");

  await page.locator('.page-tabs-tab[data-karta="wydania"]').click();
  await page.waitForFunction(() => location.hash === "#/platformy/lex?karta=wydania");
  await waitForView(page, "#platform-releases-table");
  const releases = await tx(page.locator("#platform-releases-table"));
  wynik("wydania: wersja produkcji, skrót commita, czas zbudowania i liczba wydań", /danaco-lex/.test(releases) && /2026-10-14-990814b4/.test(releases) && /990814b4/.test(releases) && /Zbudowano/i.test(releases), releases);
  await zrzut(page, "platform-releases--1366");

  await page.locator('.page-tabs-tab[data-karta="alarmy"]').click();
  await page.waitForFunction(() => location.hash === "#/platformy/lex?karta=alarmy");
  await waitForView(page, "#platform-alarms-table");
  wynik("alarmy: alarm usługi z odnośnikiem do szczegółów alarmu na serwerze", /Krytyczny/.test(await tx(page.locator("#platform-alarms-table"))) && (await page.locator("#platform-alarms-table a.tabela-nazwa-wiersza").first().getAttribute("href")) === "#/serwer/danaco-server/alarmy/usluga%3Adanaco-lex-query.service%3Akrytyczny");
  await page.locator('.page-tabs-tab[data-karta="przeglad"]').click();
  await page.waitForFunction(() => location.hash === "#/platformy/lex");
  await waitForView(page, "#blok-platform-rating");
  wynik("karta „Przegląd” jest domyślna i znika z adresu", (await hash(page)) === "#/platformy/lex" && (await page.locator("#blok-platform-rating").count()) === 1);
  await page.goto(P.plik("zywa.html", "#/platformy/lex?karta=bazy"));
  await waitForView(page, "#platform-databases-table");
  wynik("wejście wprost na kartę z adresu (?karta=bazy) i aktywna karta w nagłówku", (await page.locator('.page-tabs-tab[aria-current="page"]').getAttribute("data-karta")) === "bazy");
  await page.evaluate(() => { location.hash = "#/platformy/lex?karta=nie-ma"; });
  await pauza(400);
  wynik("nieznana karta w adresie: widok pokazuje przegląd", (await page.locator("#blok-platform-rating").count()) === 1);
  wynik("platforma: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

async function scenarioOtherPlatforms(browser) {
  await ustaw();
  const { kontekst, strona: page, bledy } = await otworz(browser, "#/platformy/e-kancelaria");
  await waitForView(page, "#blok-platform-rating");
  wynik("e-kancelaria.app: stan „Działa”, dwa programy w rejestrze wydań", /Działa/.test(await tx(page.locator(".naglowek-strony-tytul-blok"))) && /Wydania\s*2/.test(await tx(page.locator('.page-tabs-tab[data-karta="wydania"]'))));
  await page.locator('.page-tabs-tab[data-karta="bazy"]').click();
  await waitForView(page, "#platform-databases-table");
  const databases = await tx(page.locator("#platform-databases-table"));
  wynik("e-kancelaria.app: Cloudflare D1 ze stanem z celu sprawdzania i powodem braku rozmiaru", /Cloudflare D1/.test(databases) && /Baza zewnętrzna: rozmiar nie jest odczytywany/.test(databases) && /Zewnętrzna/.test(databases), databases);
  await goTo(page, "#/platformy/nexus-1?karta=dostepnosc", "#platform-addresses-table");
  wynik("Nexus 1.0: certyfikat 9 dni to ostrzeżenie w tabeli adresów", /9 dni/.test(await tx(page.locator("#platform-addresses-table"))) && /Wymaga uwagi/.test(await tx(page.locator(".naglowek-strony-tytul-blok"))));
  await goTo(page, "#/platformy/core", "#blok-platform-rating");
  wynik("Danaco Core: adres MCP odpowiada 502 zamiast 401 — stan „Nie działa” z powodem", /Nie działa/.test(await tx(page.locator(".naglowek-strony-tytul-blok"))) && /mcp\.danaco-core\.pl/.test(await tx(page.locator(".platforms-tab-content .komunikat"))));
  await goTo(page, "#/platformy/lynx", "#blok-platform-rating");
  wynik("Lynx: platforma bez adresów — składnik „Adresy” nie dotyczy, a odnośnik do odwiedzin nie jest pokazywany", /Nie dotyczy tej platformy/.test(await tx(page.locator("#platform-rating-table"))) && (await page.locator('#widok a[href^="#/odwiedziny"]').count()) === 0);
  await goTo(page, "#/platformy/diagnostic?karta=wydania", "#platform-releases-table");
  wynik("Diagnostic: wersja z pliku wersji (fac5fe72)", /fac5fe72/.test(await tx(page.locator("#platform-releases-table"))) && /z pliku wersji/.test(await tx(page.locator("#platform-releases-table"))));
  await page.evaluate(() => { location.hash = "#/platformy/nie-ma-takiej"; });
  await page.waitForFunction(() => /Nie ma takiej platformy/.test(document.querySelector("#tytul-widoku").textContent), null, { timeout: 10000 });
  wynik("nieznana platforma: komunikat „Nie ma takiej platformy” i odnośnik do listy", (await page.locator('a.link-strzalka[href="#/platformy"]').count()) === 1);
  wynik("platformy: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

/* ---------- Usługi firmy ---------- */
async function scenarioCompanyServices(browser) {
  await ustaw();
  const { kontekst, strona: page, bledy } = await otworz(browser, "#/uslugi-firmy");
  await waitForView(page, "#company-services-table");
  wynik("usługi firmy: tytuł i okruszki", (await tx(page.locator("#tytul-widoku"))) === "Usługi firmy" && (await crumbs(page)).join("|") === "Pulpit|Witryny|Usługi firmy", (await crumbs(page)).join("|"));
  const listed = await names(page, "company-services-table");
  wynik("usługi firmy: MCP, API, poczta i worker Cloudflare w katalogu; najgorsze stany na początku", listed.length === 15 && listed[0] === "MCP LexAI Pro" && listed.includes("Worker Cloudflare e-kancelaria") && listed.includes("Poczta danaco-group.pl") && listed.includes("API Danaco Nexus"), listed.join("|"));
  const mcp = await tx(page.locator("#company-services-table tr", { hasText: "MCP LexAI Pro" }));
  wynik("usługi firmy: MCP — adres, rodzaj, platforma Core i stan „Nie działa” z powodem", /mcp\.danaco-core\.pl/.test(mcp) && /MCP/.test(mcp) && /Danaco Core/.test(mcp) && /Nie działa/.test(mcp) && /502/.test(mcp), mcp);
  const nexus = await tx(page.locator("#company-services-table tr", { hasText: "Aplikacja Danaco Nexus" }));
  wynik("usługi firmy: certyfikat 9 dni jako ostrzeżenie, dostępność 24 godz. / 7 / 30 dni", /9 dni/.test(nexus) && /100%/.test(nexus) && /99,98%/.test(nexus) && /Wymaga uwagi/.test(nexus), nexus);
  const worker = page.locator("#company-services-table tr", { hasText: "Worker Cloudflare e-kancelaria" });
  await worker.locator("summary").click();
  wynik("usługi firmy: rozwinięcie pokazuje adresy usługi z odnośnikiem do modułu Strony", (await worker.locator('.platforms-target-list a[href="#/strony/https%3Aapi.e-kancelaria.app%2Fhealth"]').count()) === 1);
  wynik("usługi firmy: platforma w wierszu prowadzi do jej widoku", (await worker.locator('a.tabela-nazwa-wiersza[href="#/platformy/e-kancelaria"]').count()) === 1);
  await zrzut(page, "company-services--1366");
  await dostepnosc(page, "usługi firmy 1366 px");
  await choose(page, "Rodzaj", "mail");
  wynik("filtr rodzaju: ?rodzaj=mail i trzy usługi poczty", (await hash(page)) === "#/uslugi-firmy?rodzaj=mail" && (await rows(page, "company-services-table").count()) === 3, await hash(page));
  await choose(page, "Stan", "critical");
  wynik("filtr stanu łączy się z rodzajem: brak niedziałającej poczty — komunikat zamiast tabeli", /Żadna usługa nie pasuje do filtrów/.test(await tx(page.locator("#widok"))) && (await hash(page)) === "#/uslugi-firmy?stan=critical&rodzaj=mail", await hash(page));
  await page.locator(".platforms-clear").click();
  await pauza(250);
  wynik("„Wyczyść” przywraca pełną listę usług", (await hash(page)) === "#/uslugi-firmy" && (await rows(page, "company-services-table").count()) === 15);
  await page.locator('input[type="search"][aria-label="Szukaj usługi"]').fill("cloudflare");
  await pauza(300);
  wynik("szukanie usługi: ?q=cloudflare i jedna usługa", (await hash(page)) === "#/uslugi-firmy?q=cloudflare" && (await rows(page, "company-services-table").count()) === 1, await hash(page));
  wynik("usługi firmy: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

/* ---------- Stany: błąd API, brak połączenia, wolna odpowiedź, pusta lista ---------- */
async function scenarioStates(browser) {
  await ustaw({ platforms: "blad" });
  let opened = await otworz(browser, "#/platformy");
  await waitForView(opened.strona, ".komunikat");
  wynik("błąd API: komunikat z usługi i przycisk „Spróbuj ponownie” bez pustej tabeli", /Spróbuj za kilka sekund/.test(await tx(opened.strona.locator(".komunikat"))) && (await opened.strona.locator("#platforms-table").count()) === 0 && (await opened.strona.locator("button", { hasText: "Spróbuj ponownie" }).count()) === 1);
  await ustaw({ platforms: "ok" });
  await opened.strona.locator("button", { hasText: "Spróbuj ponownie" }).click();
  await waitForView(opened.strona, "#platforms-table");
  wynik("po „Spróbuj ponownie” lista się wczytuje", (await rows(opened.strona, "platforms-table").count()) === 14);
  await opened.kontekst.close();

  await ustaw({ platforms: "blad" });
  opened = await otworz(browser, "#/platformy/lex");
  await waitForView(opened.strona, ".komunikat");
  wynik("błąd API w widoku platformy: komunikat i ponowienie, karty nie są pokazane", /Spróbuj za kilka sekund/.test(await tx(opened.strona.locator(".komunikat"))) && (await opened.strona.locator(".page-tabs-tab").count()) === 0);
  await opened.kontekst.close();

  await ustaw({ platforms: "blad" });
  opened = await otworz(browser, "#/uslugi-firmy");
  await waitForView(opened.strona, ".komunikat");
  wynik("błąd API w usługach firmy: komunikat i ponowienie", /Spróbuj za kilka sekund/.test(await tx(opened.strona.locator(".komunikat"))) && (await opened.strona.locator("#company-services-table").count()) === 0);
  await opened.kontekst.close();

  await ustaw({ platforms: "pusta" });
  opened = await otworz(browser, "#/platformy");
  await waitForView(opened.strona, ".komunikat-pusty");
  wynik("pusta lista: komunikat o braku platform i brak bloku „Bez platformy”", /Brak platform w danych serwerów/.test(await tx(opened.strona.locator(".naglowek-strony"))) && (await opened.strona.locator("section", { hasText: "Bez platformy" }).count()) === 0);
  await opened.kontekst.close();

  await ustaw({ platforms: "wolna" });
  opened = await otworz(browser, "#/platformy");
  await opened.strona.waitForSelector(".ladowanie", { timeout: 8000 });
  wynik("wolna odpowiedź: wskaźnik ładowania zamiast pustej strony", /Wczytuję platformy/.test(await tx(opened.strona.locator(".ladowanie"))));
  await waitForView(opened.strona, "#platforms-table");
  wynik("wolna odpowiedź: lista pojawia się po odpowiedzi", (await rows(opened.strona, "platforms-table").count()) === 14);
  await opened.kontekst.close();
  await ustaw();

  // Strona otwarta bez połączenia z usługą: komunikat zamiast danych, ze szkieletem strony.
  const context = await browser.newContext({ viewport: { width: 1366, height: 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: "light", reducedMotion: "reduce" });
  const page = await context.newPage();
  await page.goto(P.plik("offline.html", "#/platformy"));
  await page.waitForFunction(() => !!document.querySelector("#tytul-widoku"), null, { timeout: 10000 });
  await pauza(500);
  wynik("bez połączenia: komunikat „dostępne po połączeniu z usługą” i brak odczytu API", /Dostępne po połączeniu z usługą diagnostyki/.test(await tx(page.locator("#widok"))) && (await page.locator("#platforms-table").count()) === 0, await tx(page.locator("#widok")));
  await context.close();
}

/* ---------- Telefon i dostępność ---------- */
async function scenarioPhone(browser) {
  await ustaw();
  const { kontekst, strona: page, bledy } = await otworz(browser, "#/platformy", { szerokosc: 400, wysokosc: 800 });
  await waitForView(page, "#platforms-table");
  wynik("telefon 400 px: lista platform bez przewijania w poziomie", await bezNadmiaru(page));
  wynik("telefon 400 px: tabela w postaci kart, pola filtrów dość wysokie do dotyku", (await page.locator("#platforms-table").evaluate((t) => t.closest(".tabela-opakowanie").getAttribute("data-dopasowanie"))) === "karty"
    && (await page.locator('select[aria-label="Stan"]').evaluate((s) => s.getBoundingClientRect().height)) >= 36);
  await zrzut(page, "platforms-list--400");
  await dostepnosc(page, "lista platform 400 px");
  for (const [address, selector, name] of [["#/platformy/lex", "#blok-platform-rating", "platform-overview"], ["#/platformy/lex?karta=dostepnosc", "#platform-addresses-table", "platform-availability"],
    ["#/platformy/lex?karta=skladniki", "#platform-units-table", "platform-components"], ["#/platformy/lex?karta=bazy", "#platform-databases-table", "platform-databases"], ["#/uslugi-firmy", "#company-services-table", "company-services"]]) {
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
