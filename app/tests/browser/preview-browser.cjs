// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze strony „Przeglądarka” w prawdziwej przeglądarce: lista projektów i kandydatów, podgląd w ramce przez PRAWDZIWE proxy Diagnostic (serwer próbny
// `preview_browser_test_server.py` z lokalnym serwerem stron), nawigacja i historia paska, porównanie z przewijaniem razem, szerokości urządzeń, zrzut z Chrome
// (to samo polecenie zdalne co na produkcji, uruchomione lokalnie na nexusie), basic-auth bez ujawnienia hasła, odmowy (host spoza listy, SSRF, przekierowania),
// ramka zablokowana nagłówkiem dołożonym przed usługą (automatyczny zrzut), parametry adresu, 400 px i axe-core.
// Uruchomienie: node preview-browser.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");
const { pomoce } = require("./config-helpers.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const NO_BROWSER_CODE = 3;
const APP = path.resolve(__dirname, "..", "..");
const P = pomoce(katalog, port);
const { wynik, ustaw, pauza, tekst, otworz, bezNadmiaru, zrzut, dostepnosc } = P;
let harness = null;

const PROD = "danaco-test|production";
const CANDIDATE = "danaco-test|2026-10-05-bbbb2222";
const NO_URL = "danaco-test|2026-10-06-cccc3333";
const FAILED = "danaco-test|2026-09-30-0000aaaa";

async function startHarness() {
  const child = spawn(process.env.PYTHON_PROBNY || "/usr/bin/python3", ["-B", "-m", "tests.browser.preview_browser_test_server"], { cwd: APP, stdio: ["ignore", "pipe", "inherit"], env: Object.assign({}, process.env, { PYTHONDONTWRITEBYTECODE: "1" }) });
  const info = await new Promise((resolve, reject) => {
    let buffer = "";
    child.stdout.on("data", (d) => { buffer += d; const i = buffer.indexOf("\n"); if (i >= 0) { try { resolve(JSON.parse(buffer.slice(0, i))); } catch (e) { reject(e); } } });
    child.on("exit", (code) => reject(new Error("serwer próbny przeglądarki zakończył się kodem " + code)));
    setTimeout(() => reject(new Error("serwer próbny przeglądarki nie wystartował")), 20000);
  });
  return Object.assign(info, { child, address: "http://127.0.0.1:" + info.port,
    setXfo: (on) => fetch("http://127.0.0.1:" + info.port + "/_set?xfo=" + (on ? 1 : 0), { method: "POST" }),
    requests: () => fetch("http://127.0.0.1:" + info.port + "/_requests").then((r) => r.json()).then((d) => d.requests) });
}

const view = (page) => page.locator("#widok");
const LIST = '[data-section="przegladarka-lista"]';
const rowId = (key) => key.replace(/\|/g, ":");
const row = (page, key) => page.locator(`[data-table="przegladarka"] tr[data-row="${rowId(key)}"]`);
const rows = (page) => page.locator('[data-table="przegladarka"] tr[data-row]');
async function przegladarkaRozwinListe(page) {
  const more = page.locator('[data-filter-list="przegladarka"] [data-akcja="list-more"]');
  for (let i = 0; i < 20 && (await more.count()) > 0; i += 1) await more.first().click();
}
const status = (page, id) => page.locator(`p[data-klucz="preview|status|${id}"]`);
const panes = (page) => page.locator("[data-pane-view]");
const addressField = (page) => page.locator("#preview-address");

/* Lista adresów zwija się po wyborze adresu: przed działaniem na wierszu trzeba ją rozwinąć. */
async function openList(page) {
  if ((await page.locator(LIST).getAttribute("data-zwinieta")) === "true") await page.locator(`${LIST} [data-akcja="section-toggle"]`).click();
  await page.locator(`${LIST}[data-zwinieta="false"]`).waitFor({ timeout: 5000 });
}
/* Poniżej 1600 px akcja główna wiersza jest pierwszą pozycją menu „⋯”; szerzej to przycisk. Zwraca element do kliknięcia. */
const rowAction = async (page, key) => {
  await openList(page);
  const action = row(page, key).locator('[data-akcja="table-action"]');
  if (await action.isVisible()) return action;
  await row(page, key).locator('[data-akcja="more"]').click();
  return page.locator('[role="menu"]:not([hidden]) [data-akcja="table-action"]');
};
const compare = async (page, key) => {
  await openList(page);
  await row(page, key).locator('[data-akcja="more"]').click();
  await page.locator('.action-menu-list [data-akcja="compare"]').click();
};

async function frameOf(page, id) {
  const element = await page.locator(`iframe[data-preview-pane="${id}"]`).elementHandle({ timeout: 20000 });
  return element.contentFrame();
}

/* Zrzut robi prawdziwa przeglądarka na nexusie (osobny proces z limitem czasu); pod obciążeniem zdarza się, że nie zapisze pliku i widok pokazuje błąd z „Spróbuj ponownie”.
   Test robi to samo co użytkownik: gdy widać błąd zrzutu, klika „Spróbuj ponownie” (najwyżej 3 razy), a dopiero potem uznaje zrzut za nieudany. */
async function zrzutGotowy(page, predicate, timeout) {
  const limit = Date.now() + (timeout || 90000);
  let proby = 0;
  while (Date.now() < limit) {
    if (await page.evaluate(predicate)) return;
    const blad = page.locator('[data-pane-view] [data-stan-zasobu="error"] [data-akcja="retry"]');
    if (proby < 3 && (await blad.count()) > 0) { proby += 1; await blad.first().click(); }
    await pauza(300);
  }
  throw new Error("zrzut: nie pojawił się w " + (timeout || 90000) + " ms (ponowień: " + proby + ")");
}

/* Oczekiwanie na stan strony z opisem i treścią widoku w komunikacie błędu (diagnoza scenariusza bez zgadywania). */
async function until(page, label, predicate, argument, timeout) {
  try {
    await page.waitForFunction(predicate, argument, { timeout: timeout || 15000 });
  } catch (error) {
    const dump = await page.locator("[data-preview-view]").innerText().catch(() => "?");
    const frames = await page.evaluate(() => Array.from(document.querySelectorAll("iframe")).map((f) => f.dataset.previewPane + ":" + (f.getAttribute("src") || "").slice(0, 90) + ":" + f.style.width)).catch(() => []);
    const messages = await page.evaluate(() => "pole=" + ((document.getElementById("preview-address") || {}).value) + " hash=" + location.hash + " | " + (window.__komunikaty || []).join(" ; ") + " | obrazy: " + Array.from(document.querySelectorAll("img[data-shot]")).map((i) => i.naturalWidth + "x" + i.naturalHeight).join(",")).catch(() => "?");
    throw new Error(label + ": " + String(error.message).split("\n")[0] + " | podgląd: " + dump.replace(/\s+/g, " ").slice(0, 900) + " | ramki: " + frames.join(" ; ") + " | komunikaty: " + messages.slice(0, 600));
  }
}

async function openPage(browser, route, options) {
  const own = Object.assign({}, options);
  const before = own.przedWejsciem;
  // Rejestr komunikatów z ramek (diagnoza scenariuszy): zapisywany w oknie strony przed jej skryptami.
  own.przedWejsciem = async (context) => {
    await context.addInitScript(() => { window.__komunikaty = []; window.addEventListener("message", (e) => { try { window.__komunikaty.push(JSON.stringify(e.data)); } catch (_) { /* nieserializowalny */ } }); });
    if (before) await before(context);
  };
  const opened = await otworz(browser, route || "#/przegladarka", own);
  try {
    await opened.strona.locator(LIST).waitFor({ timeout: 20000 });
  } catch (error) {
    const content = await opened.strona.locator("#widok").innerText().catch(() => "?");
    throw new Error(String(error.message).split("\n")[0] + " | błędy: " + JSON.stringify(opened.bledy) + " | widok: " + content.replace(/\s+/g, " ").slice(0, 400));
  }
  return opened;
}

async function show(page, key, id) {
  await (await rowAction(page, key)).click();
  const frame = await frameOf(page, id || "left");
  await frame.waitForSelector("#heading", { timeout: 20000 });
  return frame;
}

/* ---------- Lista ---------- */
async function scenarioList(browser) {
  await ustaw({ preview_browser: "ok" });
  const { kontekst, strona, bledy } = await openPage(browser);
  wynik("lista: nagłówek i tytuł strony", (await strona.locator("h1").textContent()).trim() === "Przeglądarka" && (await strona.title()).includes("Przeglądarka"), await strona.title());
  wynik("lista: sekcja „Projekty i adresy” z filtrem rodzaju i tabelą", (await strona.locator(`${LIST} [data-filter-list="przegladarka"]`).count()) === 1 && (await strona.locator(`${LIST} [data-table="przegladarka"]`).count()) === 1
    && (await strona.locator(`${LIST} [data-wymiar="rodzaj"] [data-filter]`).count()) === 3);
  // D-7b: tabela pokazuje po 8 wierszy; wspólne „Pokaż kolejne” odsłania resztę próbnej listy.
  await przegladarkaRozwinListe(strona);
  const production = await tekst(row(strona, PROD));
  wynik("lista: produkcja z hostem i plakietką", /Produkcja/.test(production) && /Na produkcji/.test(production) && /prod\.example\.pl/.test(production), production);
  const candidate = await tekst(row(strona, CANDIDATE));
  wynik("lista: kandydat na stagingu z wersją, datą i hostem", /Wydanie bbbb2222/.test(candidate) && /Na stagingu/.test(candidate) && /05\.10\.2026/.test(candidate) && /test\.example\.pl/.test(candidate), candidate);
  wynik("lista: kandydat na stagingu ma „Pokaż” i „Porównaj”", (await row(strona, CANDIDATE).locator('[data-akcja="table-action"]').count()) === 1 && (await row(strona, CANDIDATE).locator('[data-akcja="more"]').count()) === 1);
  const noUrl = await tekst(row(strona, NO_URL));
  wynik("lista: kandydat poza stagingiem bez przycisków i z powodem", /Kandydat/.test(noUrl) && /nie jest teraz na stagingu/.test(noUrl) && (await row(strona, NO_URL).locator('[data-akcja="table-action"]').count()) === 0, noUrl);
  const failed = await tekst(row(strona, FAILED));
  wynik("lista: nieudane wydanie z powodem", /Nieudany/.test(failed) && /nie przeszło testu na stagingu/.test(failed), failed);
  wynik("lista: staging nie dubluje kandydata z tym samym adresem", (await row(strona, "danaco-test|staging").count()) === 0);
  const hp = await tekst(row(strona, "other|hp.example.pl"));
  const redir = await tekst(row(strona, "other|redir.example.pl"));
  wynik("lista: pozostałe witryny z oznaczeniem hasła", /Pozostałe witryny/.test(hp) && /Hasło/.test(hp) && /redir\.example\.pl/.test(redir), hp);
  wynik("lista: dane zatrute pokazane jako tekst, bez wykonania", /<img src=x onerror=window\.__xss=1>/.test(await tekst(row(strona, "danaco-poisoned|x1"))) && (await strona.locator(`${LIST} img`).count()) === 0 && (await strona.evaluate(() => window.__xss)) === undefined);
  wynik("lista: bez uwag do listy, gdy widać wszystkie wydania i adresy", (await strona.locator(`${LIST} [data-preview-notes]`).count()) === 0);
  wynik("lista: pusty podgląd z podpowiedzią", /Wybierz projekt z listy/.test(await tekst(view(strona))));
  const total = await rows(strona).count();
  await strona.locator('[data-akcja="list-search"]').fill("bbbb");
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="przegladarka"] tr[data-row]').length === 1);
  wynik("lista: szukanie po wersji zostawia jeden adres (stan w adresie ?q=)", /danaco-test/.test(await tekst(rows(strona).first())) && /q=bbbb/.test(strona.url()), strona.url());
  await strona.locator('[data-akcja="list-search"]').fill("nic-takiego");
  await strona.waitForFunction(() => /Nic nie pasuje do filtrów/.test(document.querySelector("#widok").textContent));
  wynik("lista: brak wyników z komunikatem", (await rows(strona).count()) === 0);
  await strona.locator('[data-akcja="list-clear"]').first().click();
  await strona.waitForFunction((n) => document.querySelectorAll('[data-table="przegladarka"] tr[data-row]').length === n, total);
  await strona.locator('[data-filter="rodzaj.production"]').click();
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="przegladarka"] tr[data-row]').length > 0 && Array.from(document.querySelectorAll('[data-table="przegladarka"] tr[data-row]')).every((r) => /Produkcja/.test(r.textContent)));
  wynik("lista: filtr rodzaju „Produkcja” zostawia same produkcje", /rodzaj\.production/.test(decodeURIComponent(strona.url())), strona.url());
  await strona.locator('[data-akcja="list-clear"]').first().click();
  await strona.waitForFunction((n) => document.querySelectorAll('[data-table="przegladarka"] tr[data-row]').length === n, total);
  await row(strona, PROD).locator('[data-akcja="table-toggle"]').click();
  await strona.locator(`[data-table="przegladarka"] tr[data-detail="${rowId(PROD)}"]`).waitFor({ timeout: 5000 });
  wynik("lista: wiersz rozwija szczegóły adresu", /https:\/\/prod\.example\.pl/.test(await tekst(strona.locator(`[data-table="przegladarka"] tr[data-detail="${rowId(PROD)}"]`))) && /row=danaco-test%3Aproduction|row=danaco-test:production/.test(strona.url()), strona.url());
  await row(strona, PROD).locator('[data-akcja="table-toggle"]').click();
  wynik("lista: bez poziomego przewijania przy 1366 px", await bezNadmiaru(strona));
  await row(strona, PROD).locator('td[data-etykieta="Stan"]').click();
  await panes(strona).first().waitFor({ timeout: 8000 });
  wynik("lista: kliknięcie wiersza (rowClick, akcja „Pokaż”) otwiera podgląd", (await panes(strona).count()) === 1 && /prod\.example\.pl/.test(await tekst(panes(strona).first())));
  await openList(strona);
  await dostepnosc(strona, "przeglądarka lista 1366 px");
  await zrzut(strona, "preview-browser-list");
  wynik("lista: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Ramka, nawigacja, historia ---------- */
async function scenarioFrame(browser) {
  await ustaw({ preview_browser: "ok" });
  const answers = [];
  const { kontekst, strona, bledy } = await openPage(browser, "#/przegladarka", {
    przedWejsciem: async (context) => { context.on("response", (r) => { if (r.url().includes("/api/preview-browser/frame/")) answers.push({ url: r.url(), headers: r.headers(), status: r.status() }); }); },
  });
  const frame = await show(strona, PROD);
  wynik("ramka: strona produkcji w ramce mimo X-Frame-Options i frame-ancestors serwera docelowego", (await frame.locator("#heading").textContent()) === "Produkcja danaco-test");
  wynik("ramka: skrypt strony działa w sandboxie", (await frame.locator("#heading").getAttribute("data-js")) === "tak");
  wynik("ramka: arkusz i obraz z adresów od korzenia idą przez proxy", (await frame.evaluate(() => getComputedStyle(document.querySelector("h1")).color)) === "rgb(0, 51, 102)"
    && (await frame.evaluate(() => document.getElementById("logo").naturalWidth)) === 1);
  const element = strona.locator('iframe[data-preview-pane="left"]');
  wynik("ramka: iframe z sandbox bez allow-same-origin i bez odsyłacza", (await element.getAttribute("sandbox")) === "allow-scripts allow-forms allow-popups" && (await element.getAttribute("referrerpolicy")) === "no-referrer");
  await strona.waitForFunction(() => { const s = document.querySelector('p[data-klucz="preview|status|left"]'); return s && /HTTP 200/.test(s.textContent) && /Załadowano w/.test(s.textContent); }, null, { timeout: 15000 });
  const line = await tekst(status(strona, "left"));
  wynik("ramka: kod odpowiedzi, czas serwera, rozmiar i czas ładowania", /HTTP 200/.test(line) && /Serwer: \d+ ms/.test(line) && /KB|B/.test(line) && /Załadowano w/.test(line), line);
  wynik("ramka: informacja o zdjętych nagłówkach blokujących ramkę", /Proxy zdjęło: x-frame-options, content-security-policy: frame-ancestors/.test(line), line);
  const main = answers.find((a) => /\/frame\/[^/]+\/$/.test(new URL(a.url).pathname));
  wynik("ramka: odpowiedź proxy bez X-Frame-Options, ciasteczek i frame-ancestors, z sandbox w CSP", !!main && !main.headers["x-frame-options"] && !main.headers["set-cookie"]
    && /sandbox allow-scripts/.test(main.headers["content-security-policy"]) && !/allow-same-origin/.test(main.headers["content-security-policy"]) && !/frame-ancestors/.test(main.headers["content-security-policy"]), JSON.stringify(main && main.headers));
  wynik("ramka: pasek adresu pokazuje adres strony, nie adres proxy", (await addressField(strona).inputValue()) === "https://prod.example.pl/");
  const newTab = strona.locator('a[data-klucz="preview|new-tab|left"]');
  wynik("ramka: link „Otwórz w nowej karcie” z prawdziwym adresem", (await newTab.getAttribute("href")) === "https://prod.example.pl/" && (await newTab.getAttribute("target")) === "_blank");
  wynik("ramka: link do obcej domeny w stronie zostaje bez zmian", (await frame.locator("#foreign").getAttribute("href")) === "https://obcy.example.org/x");
  wynik("ramka: poprzedni wyłączony na początku historii", (await strona.locator('button[data-klucz="preview|prev"]').getAttribute("aria-disabled")) === "true");
  // Kliknięcie przez DOM ramki, nie przez współrzędne: ramka jest skalowana (`transform`) i po sondzie albo pomiarze szerokości widok przelicza jej rozmiar,
  // więc kliknięcie we współrzędnych potrafiło trafić obok linku (wtedy ramka nie przechodziła dalej i nie przychodził komunikat „ready” z nową ścieżką).
  await frame.locator("#next").evaluate((el) => el.click());
  await until(strona, "nawigacja: adres w pasku po kliknięciu w ramce", () => document.getElementById("preview-address").value === "https://prod.example.pl/o-nas");
  wynik("nawigacja: kliknięcie linku w ramce zmienia adres w pasku", (await addressField(strona).inputValue()) === "https://prod.example.pl/o-nas");
  const second = await frameOf(strona, "left");
  wynik("nawigacja: ramka pokazuje stronę docelową", /O nas — prod\.example\.pl/.test(await second.locator("#heading").textContent()));
  wynik("nawigacja: adres w adresie strony (parametr url)", /url=https%3A%2F%2Fprod\.example\.pl%2Fo-nas/.test(strona.url()), strona.url());
  await strona.waitForFunction(() => document.querySelector('button[data-klucz="preview|prev"]').getAttribute("aria-disabled") !== "true");
  await strona.locator('button[data-klucz="preview|prev"]').click();
  await strona.waitForFunction(() => document.getElementById("preview-address").value === "https://prod.example.pl/");
  const third = await frameOf(strona, "left");
  await third.waitForSelector("#heading");
  wynik("historia: poprzedni wraca do pierwszej strony", /Produkcja danaco-test/.test(await third.locator("#heading").textContent()));
  wynik("historia: następny aktywny po cofnięciu", (await strona.locator('button[data-klucz="preview|next"]').getAttribute("aria-disabled")) !== "true");
  const before = (await harness.requests()).length;
  await strona.locator('button[data-klucz="preview|reload"]').click();
  let after = before;
  for (let i = 0; i < 100 && after <= before; i += 1) { await pauza(100); after = (await harness.requests()).length; }
  wynik("przeładowanie: strona pobrana od nowa", after > before, `żądań przed: ${before}, po: ${after}`);
  const requests = await harness.requests();
  wynik("proxy: do serwera docelowego nie idą ciasteczka ani Authorization (poza hostem za hasłem)", requests.every((z) => !z.cookie && !z.auth), JSON.stringify(requests.filter((z) => z.cookie || z.auth)));
  wynik("proxy: do serwera docelowego idzie agent proxy, nie przeglądarki", requests.every((z) => /DanacoDiagnostic-PreviewBrowser/.test(z.agent)), requests[0] && requests[0].agent);
  await zrzut(strona, "preview-browser-frame");
  wynik("ramka: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Porównanie ---------- */
async function scenarioCompare(browser) {
  await ustaw({ preview_browser: "ok" });
  const { kontekst, strona, bledy } = await openPage(browser);
  await compare(strona, CANDIDATE);
  const left = await frameOf(strona, "left");
  const right = await frameOf(strona, "right");
  await left.waitForSelector("#heading", { timeout: 20000 });
  await right.waitForSelector("#heading", { timeout: 20000 });
  wynik("porównanie: produkcja po lewej, kandydat po prawej", (await left.locator("#heading").textContent()) === "Produkcja danaco-test" && (await right.locator("#heading").textContent()) === "Kandydat bbbb2222");
  wynik("porównanie: adres strony niesie projekt i kandydata", /projekt=danaco-test/.test(strona.url()) && /kandydat=2026-10-05-bbbb2222/.test(strona.url()), strona.url());
  wynik("porównanie: dwa panele z własnym kodem odpowiedzi", (await panes(strona).count()) === 2);
  await until(strona, "porównanie: kody odpowiedzi obu paneli", () => { const s = document.querySelectorAll('p[data-klucz^="preview|status|"]'); return s.length === 2 && /HTTP 200/.test(s[0].textContent) && /HTTP 200/.test(s[1].textContent); });
  await until(strona, "porównanie: tytuł strony od skryptu synchronizacji", () => /Tytuł strony/.test(document.querySelectorAll("[data-pane-view]")[1].textContent));
  const fraction = (frame) => frame.evaluate(() => { const max = document.documentElement.scrollHeight - innerHeight; return max > 0 ? window.scrollY / max : -1; });
  // Układ ramek ustala się jeszcze po załadowaniu (skala i wymiary ramki ustawia widok po narysowaniu, obraz dociąga się później), a ułamek przewinięcia zależy od wysokości dokumentu:
  // przed przewinięciem czekamy, aż wymiary obu ramek przestaną się zmieniać, a wynik odczytujemy do skutku (najwyżej 5 s), nie po stałej pauzie.
  const wymiary = (frame) => frame.evaluate(() => [document.documentElement.scrollHeight, innerWidth, innerHeight].join("x"));
  for (const frame of [left, right]) {
    let poprzedni = "";
    let rowne = 0;
    for (let i = 0; i < 60 && rowne < 4; i += 1) { const teraz = await wymiary(frame); rowne = teraz === poprzedni ? rowne + 1 : 0; poprzedni = teraz; await pauza(150); }
  }
  await left.evaluate(() => window.scrollTo(0, Math.round((document.documentElement.scrollHeight - innerHeight) / 2)));
  let synced = await fraction(right);
  for (let i = 0; i < 25 && Math.abs(synced - 0.5) >= 0.06; i += 1) { await pauza(200); synced = await fraction(right); }
  wynik("porównanie: przewijanie razem przenosi położenie na drugą ramkę", Math.abs(synced - 0.5) < 0.06, "ułamek prawej: " + synced);
  await strona.locator("#preview-sync").uncheck();
  await left.evaluate(() => window.scrollTo(0, 0));
  await pauza(600);
  wynik("porównanie: bez przewijania razem druga ramka stoi", Math.abs((await fraction(right)) - 0.5) < 0.06);
  await zrzut(strona, "preview-browser-compare");
  await strona.locator('button[data-klucz="preview|end-compare"]').click();
  await strona.waitForFunction(() => document.querySelectorAll("[data-pane-view]").length === 1);
  wynik("porównanie: powrót do jednego podglądu", (await panes(strona).count()) === 1);
  wynik("porównanie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Szerokości urządzeń ---------- */
async function scenarioDevices(browser) {
  await ustaw({ preview_browser: "ok" });
  const { kontekst, strona, bledy } = await openPage(browser);
  await show(strona, PROD);
  const measure = () => strona.locator('iframe[data-preview-pane="left"]').evaluate((el) => ({ w: parseInt(el.style.width, 10), h: parseInt(el.style.height, 10), box: el.parentElement.getBoundingClientRect().width }));
  for (const [id, w, h] of [["phone", 400, 800], ["tablet", 820, 1000], ["laptop", 1366, 900]]) {
    await strona.locator("#preview-width").selectOption(id);
    await until(strona, `urządzenie ${id}`, (expected) => { const f = document.querySelector('iframe[data-preview-pane="left"]'); return !!f && parseInt(f.style.width, 10) === expected; }, w);
    const size = await measure();
    wynik(`urządzenie ${id}: ramka ${w}×${h} px, pudełko mieści się w widoku`, size.w === w && size.h === h && size.box <= 1366, JSON.stringify(size));
  }
  await strona.locator("#preview-width").selectOption("fit");
  await pauza(300);
  wynik("urządzenie pełna szerokość: ramka nie jest szersza niż panel", (await measure()).w <= 1366);
  const frame = await frameOf(strona, "left");
  wynik("urządzenie: strona w ramce nadal działa po zmianie szerokości", (await frame.locator("#heading").count()) === 1);
  wynik("urządzenie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Zrzut z Chrome ---------- */
async function scenarioShot(browser) {
  await ustaw({ preview_browser: "ok" });
  const { kontekst, strona, bledy } = await openPage(browser);
  await show(strona, PROD);
  await strona.locator('button[data-klucz="preview|mode|shot"]').click();
  const image = strona.locator("img[data-shot]");
  await zrzutGotowy(strona, () => !!document.querySelector("img[data-shot]"), 90000);
  const size = () => image.evaluate((el) => ({ w: el.naturalWidth, h: el.naturalHeight, data: el.src.slice(0, 22) }));
  let measured = await size();
  wynik("zrzut: obraz PNG 1366×900 z przeglądarki bezgłowej (laptop)", measured.w === 1366 && measured.h === 900 && measured.data === "data:image/png;base64,", JSON.stringify(measured));
  const line = await tekst(status(strona, "left"));
  wynik("zrzut: kod odpowiedzi i czas zrzutu", /HTTP 200/.test(line) && /Zrzut: .* · 1366×900 px/.test(line), line);
  wynik("zrzut: tryb Zrzut zaznaczony, Ramka nie", (await strona.locator('button[data-klucz="preview|mode|shot"]').getAttribute("aria-pressed")) === "true" && (await strona.locator('button[data-klucz="preview|mode|frame"]').getAttribute("aria-pressed")) === "false");
  await strona.locator("#preview-width").selectOption("phone");
  await zrzutGotowy(strona, () => { const i = document.querySelector("img[data-shot]"); return !!i && i.naturalWidth === 400; }, 90000);
  measured = await size();
  wynik("zrzut: telefon daje obraz 400×800", measured.w === 400 && measured.h === 800, JSON.stringify(measured));
  await zrzut(strona, "preview-browser-shot");
  await strona.locator('button[data-klucz="preview|mode|frame"]').click();
  const frame = await frameOf(strona, "left");
  await frame.waitForSelector("#heading", { timeout: 20000 });
  wynik("zrzut: powrót do ramki", true);
  wynik("zrzut: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Basic-auth bez ujawnienia ---------- */
async function scenarioPassword(browser) {
  await ustaw({ preview_browser: "ok" });
  const collected = [];
  const { kontekst, strona } = await openPage(browser, "#/przegladarka", {
    przedWejsciem: async (context) => {
      context.on("request", (r) => collected.push(r.url() + " " + JSON.stringify(r.headers())));
      context.on("response", async (r) => { const type = r.headers()["content-type"] || ""; if (/json|html|text/.test(type)) { try { collected.push(await r.text()); } catch (_) { /* odpowiedź przekierowania */ } } });
    },
  });
  const frame = await show(strona, "other|hp.example.pl");
  wynik("hasło: strona za basic-auth otwiera się w ramce bez pytania o hasło", /Drukarka HP za hasłem/.test(await frame.locator("#heading").textContent()));
  await strona.waitForFunction(() => /Hasło dołożył serwer/.test((document.querySelector('p[data-klucz="preview|status|left"]') || {}).textContent || ""), null, { timeout: 15000 });
  wynik("hasło: strona mówi, że hasło dołożył serwer", true);
  const requests = await harness.requests();
  const hp = requests.filter((z) => z.host === "hp.example.pl");
  wynik("hasło: do serwera docelowego poszedł Authorization tylko dla hp.example.pl", hp.length > 0 && hp.every((z) => z.auth) && requests.filter((z) => z.host !== "hp.example.pl").every((z) => !z.auth));
  const everything = collected.join("\n") + (await strona.content()) + (await frame.content()) + strona.url();
  wynik("hasło: wartości hasła nie ma w adresach, nagłówkach, odpowiedziach ani w DOM", !everything.includes(harness.password), "");
  wynik("hasło: w ruchu przeglądarki nie ma nagłówka Basic", !/authorization.*basic/i.test(collected.join("\n")));
  await kontekst.close();
}

/* ---------- Odmowy ---------- */
async function scenarioRefusals(browser) {
  await ustaw({ preview_browser: "ok" });
  const { kontekst, strona, bledy } = await openPage(browser);
  const type = async (address) => { await addressField(strona).fill(address); await addressField(strona).press("Enter"); };
  await type("ftp://x.example.pl/");
  await strona.waitForFunction(() => /tylko adresy https/.test(document.querySelector("#widok").textContent));
  wynik("odmowa: adres spoza https zatrzymany w przeglądarce", true);
  await type("https://127.0.0.1/");
  await strona.waitForFunction(() => /nie adres IP/.test(document.querySelector("#widok").textContent));
  wynik("odmowa: adres IP zatrzymany w przeglądarce", true);
  await type("https://user:pass@prod.example.pl/");
  await strona.waitForFunction(() => /nazwy użytkownika ani hasła/.test(document.querySelector("#widok").textContent));
  wynik("odmowa: dane logowania w adresie zatrzymane", true);
  await type("obcy.example.org");
  await strona.waitForFunction(() => /nie jest na liście adresów Danaco/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
  wynik("odmowa: host spoza listy odrzuca usługa", /nie jest na liście adresów Danaco/.test(await tekst(view(strona))));
  await type("https://redir.example.pl/zewn");
  const frame = await frameOf(strona, "left");
  await frame.waitForSelector("h1", { timeout: 15000 });
  const body = await frame.locator("body").innerText();
  wynik("odmowa: przekierowanie na adres wewnętrzny (metadane chmury) zablokowane w ramce", /Adres niedozwolony/.test(body) && !/169\.254/.test(body), body.slice(0, 200));
  await strona.waitForFunction(() => /Przekierowanie poza listę adresów Danaco zablokowane/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
  wynik("odmowa: sonda zgłasza zablokowane przekierowanie", true);
  await type("https://redir.example.pl/");
  const second = await frameOf(strona, "left");
  // Przy obciążonym serwerze dokument ramki bywa chwilę bez `body` (trwa nawigacja): brak treści to „jeszcze nie”, nie wyjątek.
  await second.waitForFunction(() => /O nas — prod\.example\.pl/.test((document.body && document.body.textContent) || ""), null, { timeout: 15000 });
  wynik("przekierowanie na inny dozwolony host przechodzi przez proxy z jego biletem", true);
  await type("https://prod.example.pl/brak");
  await strona.waitForFunction(() => /HTTP 404/.test((document.querySelector('p[data-klucz="preview|status|left"]') || {}).textContent || ""), null, { timeout: 15000 });
  wynik("kod 404 strony widoczny w stanie", true);
  await zrzut(strona, "preview-browser-refusals");
  wynik("odmowy: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Ramka zablokowana przed usługą ---------- */
async function scenarioBlockedFrame(browser) {
  await ustaw({ preview_browser: "ok" });
  await harness.setXfo(true);
  try {
    const { kontekst, strona, bledy } = await openPage(browser);
    await (await rowAction(strona, PROD)).click();
    await zrzutGotowy(strona, () => !!document.querySelector("img[data-shot]"), 90000);
    const pane = await tekst(panes(strona).first());
    wynik("blokada: nagłówek dołożony przed usługą przełącza na zrzut z wyjaśnieniem", /Pokazuję zrzut zamiast ramki/.test(pane) && /X-Frame-Options/.test(pane), pane.slice(0, 300));
    wynik("blokada: ramki nie ma, jest obraz", (await strona.locator("iframe").count()) === 0);
    await zrzut(strona, "preview-browser-blocked-frame");
    await harness.setXfo(false);
    await strona.locator('button[data-klucz="preview|mode|frame"]').click();
    const frame = await frameOf(strona, "left");
    await frame.waitForSelector("#heading", { timeout: 20000 });
    wynik("blokada: po zdjęciu nagłówka ręczny powrót do ramki działa", true);
    wynik("blokada: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
    await kontekst.close();
  } finally {
    await harness.setXfo(false);
  }
}

/* ---------- Parametry adresu ---------- */
async function scenarioAddress(browser) {
  await ustaw({ preview_browser: "ok" });
  let opened = await openPage(browser, "#/przegladarka?url=" + encodeURIComponent("https://test.example.pl/o-nas"));
  let frame = await frameOf(opened.strona, "left");
  await frame.waitForSelector("#heading", { timeout: 20000 });
  wynik("adres: ?url= otwiera podany adres", /O nas — test\.example\.pl/.test(await frame.locator("#heading").textContent()) && (await addressField(opened.strona).inputValue()) === "https://test.example.pl/o-nas");
  await opened.kontekst.close();
  opened = await openPage(browser, "#/przegladarka?projekt=danaco-test");
  frame = await frameOf(opened.strona, "left");
  await frame.waitForSelector("#heading", { timeout: 20000 });
  wynik("adres: ?projekt= otwiera produkcję projektu", (await frame.locator("#heading").textContent()) === "Produkcja danaco-test" && (await panes(opened.strona).count()) === 1);
  await opened.kontekst.close();
  opened = await openPage(browser, "#/przegladarka?projekt=danaco-test&kandydat=2026-10-05-bbbb2222");
  const right = await frameOf(opened.strona, "right");
  await right.waitForSelector("#heading", { timeout: 20000 });
  wynik("adres: ?projekt=&kandydat= otwiera porównanie", (await right.locator("#heading").textContent()) === "Kandydat bbbb2222" && (await panes(opened.strona).count()) === 2);
  await opened.kontekst.close();
  opened = await openPage(browser, "#/przegladarka?projekt=danaco-test&kandydat=2026-10-06-cccc3333");
  await opened.strona.waitForFunction(() => /nie jest teraz na stagingu/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
  await until(opened.strona, "adres: produkcja obok komunikatu o kandydacie", () => document.querySelectorAll("iframe").length === 1);
  wynik("adres: kandydat bez adresu daje komunikat z powodem, a produkcja zostaje", (await opened.strona.locator("iframe").count()) === 1);
  await opened.kontekst.close();
  opened = await openPage(browser, "#/przegladarka?projekt=nie-ma-takiego");
  await opened.strona.waitForFunction(() => /Nie ma takiego projektu/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
  wynik("adres: nieznany projekt daje komunikat", true);
  await opened.kontekst.close();
  opened = await openPage(browser, "#/przegladarka?url=" + encodeURIComponent("javascript:alert(1)"));
  wynik("adres: niepoprawny ?url= jest pomijany", (await opened.strona.locator("iframe").count()) === 0 && /Wybierz projekt z listy/.test(await tekst(view(opened.strona))));
  await opened.kontekst.close();
}

/* ---------- Błędy usługi ---------- */
async function scenarioErrors(browser) {
  await ustaw({ preview_browser: "unavailable" });
  const context = await browser.newContext({ viewport: { width: 1366, height: 900 } });
  await context.addInitScript(() => { try { sessionStorage.setItem("danaco-diagnostic-sesja", "sesja-testowa"); } catch (_) { /* brak */ } });
  const page = await context.newPage();
  await page.goto(P.plik("zywa.html", "#/przegladarka"));
  await page.waitForFunction(() => /Nie udało się połączyć z serwerem strony/.test(document.querySelector("#widok").textContent), null, { timeout: 20000 });
  wynik("błąd: usługa niedostępna daje komunikat z ponowieniem", (await page.getByRole("button", { name: "Spróbuj ponownie" }).count()) === 1);
  await ustaw({ preview_browser: "ok" });
  await page.getByRole("button", { name: "Spróbuj ponownie" }).click();
  await page.locator(LIST).waitFor({ timeout: 20000 });
  wynik("błąd: ponowienie wczytuje listę", (await rows(page).count()) > 0);
  await context.close();
}

/* ---------- Telefon 400 px ---------- */
async function scenarioPhone(browser) {
  await ustaw({ preview_browser: "ok" });
  const { kontekst, strona, bledy } = await openPage(browser, "#/przegladarka", { szerokosc: 400, wysokosc: 800 });
  wynik("telefon: lista adresów rozwinięta, a przełącznik sekcji ma aria-expanded", (await strona.locator(`${LIST} [data-akcja="section-toggle"]`).getAttribute("aria-expanded")) === "true" && (await rows(strona).first().isVisible()));
  wynik("telefon: bez poziomego przewijania z listą adresów", await bezNadmiaru(strona));
  await zrzut(strona, "preview-browser-phone-list");
  await (await rowAction(strona, PROD)).click();
  await strona.locator(`${LIST}[data-zwinieta="true"]`).waitFor({ timeout: 5000 });
  wynik("telefon: po wyborze adresu lista się zwija", (await strona.locator(`${LIST} [data-akcja="section-toggle"]`).getAttribute("aria-expanded")) === "false");
  const frame = await frameOf(strona, "left");
  await frame.waitForSelector("#heading", { timeout: 20000 });
  await pauza(500);
  wynik("telefon: bez poziomego przewijania", await bezNadmiaru(strona));
  const small = await strona.evaluate(() => Array.from(document.querySelectorAll("#widok button, #widok input, #widok select, #widok a.button")).filter((el) => el.offsetParent !== null)
    .map((el) => el.getBoundingClientRect()).filter((r) => r.height < 24 || r.width < 24).length);
  wynik("telefon: cele dotykowe co najmniej 24 px", small === 0, String(small));
  await strona.locator("#preview-width").selectOption("laptop");
  await pauza(400);
  wynik("telefon: laptop pomniejszony do szerokości panelu", await bezNadmiaru(strona));
  await dostepnosc(strona, "przeglądarka 400 px");
  // Zrzut całej strony nie maluje ramek poza kadrem: przewiń do ramki, wróć na górę i dopiero wtedy zrób zrzut.
  await strona.locator("iframe").scrollIntoViewIfNeeded();
  await pauza(500);
  if (process.env.DANACO_ZRZUTY) await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, "preview-browser-phone-frame.png") });
  await strona.evaluate(() => window.scrollTo(0, 0));
  await pauza(300);
  await zrzut(strona, "preview-browser-phone");
  wynik("telefon: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Dostępność z porównaniem ---------- */
async function scenarioAccessibility(browser) {
  await ustaw({ preview_browser: "ok" });
  const { kontekst, strona, bledy } = await openPage(browser);
  await compare(strona, CANDIDATE);
  const frame = await frameOf(strona, "right");
  await frame.waitForSelector("#heading", { timeout: 20000 });
  await pauza(800);
  await dostepnosc(strona, "przeglądarka porównanie 1366 px");
  wynik("klawiatura: pola paska dostępne", await strona.evaluate(() => ["preview-address", "preview-width", "preview-sync"].every((id) => document.getElementById(id))));
  await zrzut(strona, "preview-browser-compare-accessibility");
  wynik("dostępność: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

(async () => {
  let browser;
  try {
    browser = await chromium.launch();
  } catch (error) {
    console.log("POMIN  brak przeglądarki Chromium dla Playwright: " + String(error.message).split("\n")[0]);
    process.exitCode = NO_BROWSER_CODE;
    return;
  }
  harness = await startHarness();
  const listen = gniazdo === undefined ? port : "fd:3";
  const stdio = gniazdo === undefined ? "inherit" : ["inherit", "inherit", "inherit", Number(gniazdo)];
  const stub = spawn("node", [path.join(__dirname, "stub-api.cjs"), listen, path.join(katalog, "stan.json")], { stdio, env: Object.assign({}, process.env, { DANACO_PREVIEW_HARNESS: "127.0.0.1:" + harness.port }) });
  const selected = process.env.DANACO_SCENARIUSZE ? process.env.DANACO_SCENARIUSZE.split(",") : null;
  try {
    await P.czekajNaSerwerProbny();
    const all = { scenarioList, scenarioFrame, scenarioCompare, scenarioDevices, scenarioShot, scenarioPassword, scenarioRefusals, scenarioBlockedFrame, scenarioAddress, scenarioErrors, scenarioPhone, scenarioAccessibility };
    for (const [name, scenario] of Object.entries(all)) {
      if ((selected && !selected.includes(name)) || !przejmij(name)) continue;
      await P.stub("/_stan", JSON.parse(fs.readFileSync(path.join(katalog, "stan.json"), "utf8")));
      const started = performance.now();
      try {
        await scenario(browser);
      } catch (error) {
        wynik(name + ": scenariusz przerwany wyjątkiem", false, String(error.stack).split("\n").slice(0, 6).join(" / "));
      }
      console.log(`CZAS  ${name} ${((performance.now() - started) / 1000).toFixed(1)} s`);
    }
  } finally {
    stub.kill();
    harness.child.kill();
    await browser.close();
  }
  const failed = P.nieudane();
  console.log(failed === 0 ? "\nWszystkie sprawdzenia przeszły." : `\nNieudane sprawdzenia: ${failed}.`);
  process.exitCode = failed === 0 ? 0 : 1;
})();
