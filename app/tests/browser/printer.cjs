// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze karty „Drukarka” w prawdziwej przeglądarce na serwerze próbnym API z mockiem `printer_mock.cjs` (selektory po `data-*`, nie po klasach):
// sześć kart na szkielecie strony (Przegląd, Drukowanie, Skanowanie, Konfiguracja, Kopie, Bezpieczeństwo) w adresie, zasoby `Resource` (ładowanie, błąd, pusto),
// Przegląd (stan, urządzenie, liczniki, alarmy, materiały z prognozą, podajniki, queue, historia doby), Drukowanie (wysłanie pliku, „Sprawdź”, okno potwierdzenia,
// zlecenie w toku, lista zleceń z filtrem, zaznaczaniem i anulowaniem), Skanowanie osadzone z pakietu `scanner`, Konfiguracja (szukanie stron i pól, formularz `form`,
// zapis przez okno z podglądem „było → będzie”, oś czasu z cofaniem, ochrona przed utratą zmian, strona chroniona), Kopie (harmonogram, filtr, zaznaczanie, porównanie
// w panelu, usunięcie zbiorcze jednym oknem), Bezpieczeństwo (hasło, strony chronione, protokoły), błędy kontraktu, telefon 400 px i axe-core.
// Uruchomienie: node printer.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const { dtKlikAkcje } = require("./data-table-helpers.cjs");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");
const { pomoce } = require("./config-helpers.cjs");
const { UPLOAD_DIR } = require("./printer_mock.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const KOD_BRAK_PRZEGLADARKI = 3;
const P = pomoce(katalog, port);
const { wynik, licznik, ustaw, pauza, tekst, otworz, bezNadmiaru, zrzut, dostepnosc } = P;
const widok = (strona) => strona.locator("#widok");
const okno = (strona) => strona.locator("#okno-potwierdzenia");

async function otworzKarte(przegladarka, trasa, opcje) {
  const o = await otworz(przegladarka, trasa, opcje);
  await o.strona.locator(".page-tabs").waitFor({ timeout: 15000 });
  await o.strona.waitForFunction(() => !document.querySelector('#widok [data-stan-zasobu="loading"], #widok .loading'), null, { timeout: 15000 });
  return o;
}

async function otworzOkno(strona, przycisk) {
  await przycisk.click();
  await strona.locator("#okno-potwierdzenia[open] [data-akcja='confirm']").waitFor({ timeout: 10000 });
}

/* Zatwierdza okno potwierdzenia i czeka, aż się zamknie (po udanej czynności). */
async function zatwierdz(strona) {
  await strona.locator("#okno-potwierdzenia[open] [data-akcja='confirm']").click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 15000 });
}

async function anuluj(strona) {
  await strona.keyboard.press("Escape");
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open);
}

const przygotowania = async () => (((await licznik()).printer || {}).prepared || []);
const ostatniePrzygotowanie = async () => { const l = await przygotowania(); return l.length ? l[l.length - 1] : null; };
const wykonania = async () => (((await licznik()).printer || {}).executed || []);
const zapytania = async () => (((await licznik()).printer || {}).requests || []);
const liczba = (strona, selektor) => strona.locator(selektor).count();
const wiersze = (strona, tabela) => strona.locator('[data-table="' + tabela + '"] tbody tr[data-row]');
const fakt = (strona, id) => tekst(strona.locator('[data-fact="' + id + '"]'));

async function wieleWzorcow(strona, lokator, wzorce) {
  const tresc = await tekst(lokator);
  return wzorce.every((w) => w.test(tresc));
}

/* ---------- Przegląd ---------- */
async function scenariuszPrzegladu(przegladarka) {
  await ustaw({ drukarka: "ok" });
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "#/drukarka");
  await strona.locator('[data-fact="stan"]').waitFor({ timeout: 15000 });
  wynik("przegląd: nagłówek i tytuł karty", (await strona.locator("h1").textContent()).trim() === "Drukarka" && (await strona.title()).includes("Drukarka · Przegląd"), await strona.title());
  const karty = await strona.locator("[data-karta]").allInnerTexts();
  wynik("karty: sześć kart w ustalonej kolejności z etykietami do trzech słów", karty.join("|") === "Przegląd|Drukowanie|Skanowanie|Konfiguracja|Kopie|Bezpieczeństwo" && karty.every((k) => k.split(/\s+/).length <= 3), karty.join("|"));
  wynik("karty: identyfikatory kart to segmenty adresów (stan, drukowanie, skanowanie, konfiguracja, kopie, haslo)", (await strona.locator("[data-karta]").evaluateAll((l) => l.map((e) => e.getAttribute("data-karta")).join("|"))) === "stan|drukowanie|skanowanie|konfiguracja|kopie|haslo");
  wynik("karty: bieżąca karta oznaczona aria-current", (await strona.locator('[data-karta][aria-current="page"]').innerText()) === "Przegląd");
  wynik("szkielet: Wstecz, okruszki i świeżość ze ⟳ na karcie", (await strona.locator('[data-akcja="back"]').count()) === 1 && (await strona.locator(".header-strony-okruszki li").count()) >= 3 && (await strona.locator('[data-akcja="refresh"]').count()) === 1);
  await strona.locator("#przycisk-panelu").click();
  const pozycja = strona.locator('#panel-nawigacji a[href="#/drukarka"]').first();
  await pozycja.waitFor({ timeout: 5000 });
  wynik("nawigacja: „Drukarka” w zakładce Biuro panelu, oznaczona jako bieżąca", (await pozycja.getAttribute("aria-current")) === "page"
    && (await strona.locator('.navigation-panel-temat[data-temat="office"] a[href="#/drukarka"]').count()) === 1 && (await strona.locator('.header-nawigacja-link[data-temat="office"]').getAttribute("aria-current")) === "page");
  await strona.locator("#przycisk-panelu").click();
  await strona.locator("#panel-nawigacji").waitFor({ state: "hidden", timeout: 5000 });
  wynik("przegląd: łączność, stan i alarmy", /Online/.test(await fakt(strona, "lacznosc")) && /Drukuje/.test(await fakt(strona, "stan")) && /^Alarmy 2/.test(await fakt(strona, "alarmy")), await fakt(strona, "alarmy"));
  wynik("przegląd: model, oprogramowanie i czas pracy z odczytu IPP", /Color LaserJet Flow E87660/.test(await fakt(strona, "model")) && /2509089_000321/.test(await fakt(strona, "firmware")) && /12 d 4 godz\./.test(await fakt(strona, "czas-pracy")));
  wynik("przegląd: liczniki — strony razem oraz kolorowe, czarno-białe i skany ze Strony wykorzystania", /48\s?213/.test(await fakt(strona, "pages_total")) && /31\s?870/.test(await fakt(strona, "pages_color")) && /16\s?343/.test(await fakt(strona, "pages_mono")) && /5\s?120/.test(await fakt(strona, "scans_total")));
  const alarmy = await tekst(strona.locator('[data-section="przeglad-alarmy"]'));
  wynik("przegląd: alarm usługi i powód stanu drukarki", (await liczba(strona, "li[data-alarm]")) === 2 && /Ostrzeżenie/.test(alarmy) && /Toner cyjan poniżej 15%/.test(alarmy) && /Mało tonera/.test(alarmy) && /toner-low-warning/.test(alarmy), alarmy);
  wynik("przegląd: materiały w grupach (tonery pierwsze jako grupa z problemem), 11 pozycji", (await liczba(strona, "#widok [data-grupa]")) === 5 && (await strona.locator("#widok [data-grupa]").first().getAttribute("data-grupa")) === "toner" && (await liczba(strona, '[data-section="przeglad-materialy"] [data-fact]')) === 12, (await liczba(strona, "#widok [data-grupa]")) + " grup, " + (await liczba(strona, '[data-section="przeglad-materialy"] [data-fact]')) + " wierszy");
  const cyjan = await tekst(strona.locator('[data-grupa="toner"] [data-fact]', { hasText: "Toner cyjan" }));
  wynik("przegląd: niski toner z plakietką i paskiem z progiem", /12%/.test(cyjan) && /Niski/.test(cyjan) && (await strona.locator('[data-grupa="toner"] [data-fact]:has-text("Toner cyjan") [role="img"]').getAttribute("aria-label")) === "Toner cyjan: 12%", cyjan);
  wynik("przegląd: poziom nieznany (IPP -2) bez fałszywej liczby", /Nieznany/.test(await tekst(strona.locator('[data-grupa="rollers"] [data-fact]', { hasText: "Rolki podajnika" }))));
  wynik("przegląd: prognoza materiałów z historii doby", /Toner cyjan \(12%\) skończy się za ok\. \d+ (dni|doba)/.test(await fakt(strona, "prognoza")), await fakt(strona, "prognoza"));
  const podajniki = await wiersze(strona, "podajniki").allInnerTexts();
  wynik("przegląd: pięć podajników z formatem, rodzajem i poziomem", podajniki.length === 5 && /Koperta C5 · 162 × 229 mm/.test(podajniki[0]) && /Koperta/.test(podajniki[0]), podajniki.join(" | ").slice(0, 300));
  wynik("przegląd: mało papieru w podajniku 4", /Mało papieru/.test(podajniki[3]) && /8%/.test(podajniki[3]), podajniki[3]);
  await strona.locator('[data-table="podajniki"] [data-akcja="table-sort"][data-kolumna="poziom"]').click();
  await strona.waitForFunction(() => /[?&]sort=poziom/.test(location.hash));
  wynik("przegląd: sortowanie podajników po poziomie jest w adresie (?sort=), najniższy pierwszy", /Podajnik 4/.test((await wiersze(strona, "podajniki").first().innerText())));
  const queue = wiersze(strona, "queue-przeglad");
  wynik("przegląd: queue zadań — tylko bieżące zlecenia IPP z postępem", (await queue.count()) === 2 && /umowa\.pdf/.test(await queue.first().innerText()) && /3\/8/.test(await queue.first().innerText()), await queue.allInnerTexts().then((l) => l.join(" | ")));
  wynik("przegląd: „Zarządzaj” prowadzi do karty Drukowanie", (await strona.locator('[data-akcja="queue-manage"]').getAttribute("href")) === "#/drukarka/drukowanie");
  wynik("przegląd: wykres doby z brakiem odpowiedzi", (await strona.locator('figure[data-klucz="printer|wykres|figura"]').count()) === 1 && /Brak odpowiedzi w 2 odczytach z 24/.test(await tekst(widok(strona))));
  wynik("przegląd: bez poziomego przewijania przy 1366 px", await bezNadmiaru(strona));
  const odczyty = await zapytania();
  wynik("przegląd: odczyty z kontraktu (stan, historia 24 h, queue)", odczyty.includes("GET /api/printer/status") && odczyty.includes("GET /api/printer/status/history?hours=24") && odczyty.includes("GET /api/printer/queue"), odczyty.join(", "));
  const przed = (await zapytania()).filter((r) => r === "GET /api/printer/status").length;
  await strona.locator('[data-akcja="refresh"]').click();
  await strona.waitForFunction(() => !document.querySelector('#widok [data-stan-zasobu="refreshing"]'), null, { timeout: 10000 }).catch(() => null);
  await pauza(300);
  wynik("szkielet: ⟳ odczytuje stan od nowa", (await zapytania()).filter((r) => r === "GET /api/printer/status").length === przed + 1);
  await dostepnosc(strona, "drukarka przegląd 1366 px");
  await zrzut(strona, "drukarka-przeglad");
  wynik("przegląd: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Drukowanie ---------- */
async function scenariuszDruku(przegladarka) {
  await ustaw({ drukarka: "ok" });
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "#/drukarka/drukowanie");
  await strona.locator("#printer-wariant").waitFor({ timeout: 15000 });
  wynik("druk: warianty w grupach (optgroup)", (await liczba(strona, "#printer-wariant optgroup")) === 6 && (await liczba(strona, "#printer-wariant option")) === 9);
  wynik("druk: akcja główna „Drukuj” w szkielecie strony", (await strona.locator('[data-akcja="print"]').innerText()).trim().toLowerCase() === "drukuj", await strona.locator(".header-strony-akcje").evaluate((e) => e.outerHTML.slice(0, 300)));
  await strona.locator('[data-akcja="print-submit"]').click();
  await strona.locator('#printer-sciezka[aria-invalid="true"]').waitFor({ timeout: 5000 });
  wynik("druk: „Drukuj” bez danych pokazuje błędy pól i nie otwiera okna", !(await okno(strona).evaluate((o) => o.open)) && /Wybierz wariant wydruku/.test(await tekst(widok(strona))));
  wynik("druk: fokus na pierwszym błędnym polu", await strona.evaluate(() => document.activeElement && document.activeElement.id === "printer-sciezka"));
  await strona.setInputFiles("#printer-plik", { name: "umowa.docx", mimeType: "application/octet-stream", buffer: Buffer.from("PK") });
  await strona.getByText("Dozwolone są tylko pliki PDF, JPEG i TIFF.").first().waitFor({ timeout: 5000 });
  wynik("druk: zły typ pliku odrzucony przed wysłaniem", (((await licznik()).printer.uploads) || []).length === 0);
  await strona.setInputFiles("#printer-plik", { name: "list.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4\n%próbny\n") });
  await strona.waitForFunction((cel) => document.querySelector("#printer-sciezka").value === cel, UPLOAD_DIR + "/list.pdf", { timeout: 10000 });
  const wyslane = (await licznik()).printer.uploads;
  wynik("druk: plik wysłany istniejącym mechanizmem na danaco-server, bez nadpisywania", wyslane.length === 1 && wyslane[0].serwer === "danaco-server" && wyslane[0].nadpisz === "0" && wyslane[0].nazwa === "list.pdf", JSON.stringify(wyslane));
  await strona.selectOption("#printer-wariant", "a3");
  await strona.fill("#printer-kopie", "0");
  await strona.locator('[data-akcja="print-validate"]').click();
  await strona.locator('#printer-kopie[aria-invalid="true"]').waitFor({ timeout: 5000 });
  wynik("druk: zła liczba kopii zatrzymuje sprawdzenie", /Liczba kopii to liczba od 1 do 99/.test(await tekst(widok(strona))));
  await strona.fill("#printer-kopie", "2");
  await strona.locator('[data-akcja="print-validate"]').click();
  await strona.getByText("W żadnym podajniku nie ma papieru A3.").waitFor({ timeout: 10000 });
  wynik("druk: „Sprawdź” pokazuje odmowę drukarki", /Drukarka nie przyjmie tego zlecenia/.test(await tekst(widok(strona))));
  await strona.selectOption("#printer-wariant", "a4-staple-corner");
  const opis = await tekst(strona.locator('[data-fact="Strony"]'));
  wynik("druk: opis wariantu z formatem, stronami i wykończeniem", /Dwustronnie, długa krawędź/.test(opis) && /zszywanie/.test(await tekst(strona.locator('[data-fact="Wykończenie"]'))) && /Kolorowy/.test(await tekst(strona.locator('[data-fact="Kolor"]'))));
  await strona.locator('[data-akcja="print-validate"]').click();
  await strona.locator('[data-stan="sprawdzenie-ok"]').waitFor({ timeout: 10000 });
  wynik("druk: „Sprawdź” z uwagą drukarki", /Drukarka przyjmie to zlecenie/.test(await tekst(widok(strona))) && /Zszywanie w rogu nie łączy się z dziurkowaniem/.test(await tekst(widok(strona))));
  await dostepnosc(strona, "drukarka drukowanie 1366 px");
  await otworzOkno(strona, strona.locator('[data-akcja="print-submit"]'));
  const dialog = await tekst(okno(strona));
  wynik("druk: okno potwierdzenia z plikiem, wariantem, kopiami, kolorem, ryzykiem i „Czy da się cofnąć”", /Wydrukować plik\?/.test(dialog) && dialog.includes(UPLOAD_DIR + "/list.pdf") && /Zszywanie w rogu/.test(dialog) && /kolorowy/.test(dialog) && /Ryzyko/i.test(dialog) && /Czy da się cofnąć/i.test(dialog), dialog.slice(0, 400));
  wynik("druk: do zatwierdzenia żadna czynność nie jest przygotowana ani wykonana", (await przygotowania()).length === 0 && (await wykonania()).length === 0);
  await zatwierdz(strona);
  const p = await ostatniePrzygotowanie();
  wynik("druk: akcja printer.print z file_id, preset i copies na danaco-server", p.akcja === "printer.print" && p.serwer === "danaco-server" && p.cel.file_id === UPLOAD_DIR + "/list.pdf" && p.cel.preset === "a4-staple-corner" && p.cel.copies === 2, JSON.stringify(p));
  await strona.locator('[data-section="drukowanie-zlecenie"]').waitFor({ timeout: 10000 });
  wynik("druk: stan zlecenia pod formularzem", /Zlecenie nr 101/.test(await tekst(widok(strona))));
  await strona.waitForFunction(() => /Strony gotowe\s*4/.test((document.querySelector('[data-section="drukowanie-zlecenie"]') || {}).textContent), null, { timeout: 20000 });
  wynik("druk: odpytywanie zlecenia do stanu końcowego", /Wydrukowane/.test(await tekst(strona.locator('[data-section="drukowanie-zlecenie"]'))) && !/Odświeżam/.test(await tekst(strona.locator('[data-section="drukowanie-zlecenie"]'))));
  wynik("druk: nowe zlecenie na liście zleceń po odświeżeniu kolejki", (await wiersze(strona, "zlecenia").filter({ hasText: "list.pdf" }).count()) === 1);
  await zrzut(strona, "drukarka-drukowanie");
  wynik("druk: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Drukowanie: lista zleceń ---------- */
async function scenariuszZlecen(przegladarka) {
  await ustaw({ drukarka: "ok" });
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "#/drukarka/drukowanie");
  await wiersze(strona, "zlecenia").first().waitFor({ timeout: 15000 });
  wynik("zlecenia: cztery zlecenia, domyślnie od najnowszego numeru, z plikiem, stanem i postępem", (await wiersze(strona, "zlecenia").count()) === 4 && /104.*raport\.pdf.*Oczekuje.*0\/12/.test(await tekst(wiersze(strona, "zlecenia").first())), await tekst(wiersze(strona, "zlecenia").first()));
  wynik("zlecenia: chipy grup z liczbami (Bieżące 2, Zakończone 1, Nieudane 1)", /Bieżące \(2\)/.test(await tekst(strona.locator('[data-filter="grupa.active"]'))) && /Zakończone \(1\)/.test(await tekst(strona.locator('[data-filter="grupa.done"]'))) && /Nieudane \(1\)/.test(await tekst(strona.locator('[data-filter="grupa.failed"]'))));
  await strona.locator('[data-filter="grupa.active"]').click();
  await strona.waitForFunction(() => /[?&]f=grupa\.active/.test(location.hash));
  wynik("zlecenia: filtr „Bieżące” w adresie (?f=), licznik „2 z 4”", (await wiersze(strona, "zlecenia").count()) === 2 && /2 z 4/.test(await tekst(strona.locator('[data-filter-list="zlecenia-lista"] [data-licznik]'))));
  await strona.locator('[data-filter-list="zlecenia-lista"] [data-akcja="list-clear"]').first().click();
  await strona.fill('[data-filter-list="zlecenia-lista"] [data-akcja="list-search"]', "faktura");
  await strona.waitForFunction(() => /[?&]q=faktura/.test(location.hash));
  wynik("zlecenia: szukanie po pliku w adresie (?q=)", (await wiersze(strona, "zlecenia").count()) === 1 && /faktura\.pdf/.test(await tekst(wiersze(strona, "zlecenia").first())));
  await strona.locator('[data-filter-list="zlecenia-lista"] [data-akcja="list-clear"]').first().click();
  await wiersze(strona, "zlecenia").nth(3).waitFor();
  await wiersze(strona, "zlecenia").filter({ hasText: "faktura.pdf" }).locator('[data-akcja="table-toggle"]').click();
  await strona.locator('[data-table="zlecenia"] [data-detail] [data-fact="stan"]').waitFor({ timeout: 10000 });
  wynik("zlecenia: wiersz rozwijany pokazuje stan zlecenia z drukarki (?row=)", /Wydrukowane/.test(await tekst(strona.locator('[data-table="zlecenia"] [data-detail]'))) && /[?&]row=102/.test(await strona.evaluate(() => location.hash)));
  await strona.locator('[data-table="zlecenia"] tr[data-row="102"] [data-akcja="table-toggle"]').click();
  wynik("zlecenia: zakończone zlecenie nie ma „Anuluj” w menu wiersza", (await strona.locator('[data-table="zlecenia"] tr[data-row="102"] [data-akcja="more"]').count()) === 0);
  await strona.locator('[data-table="zlecenia"] tr[data-row="103"] [data-akcja="more"]').click();
  await strona.locator('[data-table="zlecenia"] tr[data-row="103"] [data-akcja="cancel-job"]').click();
  await strona.locator("#okno-potwierdzenia[open]").waitFor();
  const dialog = await tekst(okno(strona));
  wynik("zlecenia: anulowanie jednego zlecenia przez okno (średnie ryzyko, „Nie” w cofnięciu)", /Anulować zlecenie\?/.test(dialog) && /#103 umowa\.pdf/.test(dialog) && /średnie/i.test(dialog) && /Nie\./.test(dialog), dialog.slice(0, 300));
  await anuluj(strona);
  wynik("zlecenia: Escape zamyka okno bez wykonania", (await wykonania()).length === 0);
  await strona.locator('[data-table="zlecenia"] tr[data-row="103"] [data-akcja="more"]').click();
  await strona.locator('[data-table="zlecenia"] tr[data-row="103"] [data-akcja="cancel-job"]').click();
  await zatwierdz(strona);
  const p1 = await ostatniePrzygotowanie();
  wynik("zlecenia: printer.job.cancel z job_ids", p1.akcja === "printer.job.cancel" && JSON.stringify(p1.cel) === JSON.stringify({ job_ids: [103] }), JSON.stringify(p1));
  await strona.waitForFunction(() => /Anulowane/.test((document.querySelector('[data-table="zlecenia"] tr[data-row="103"]') || {}).textContent), null, { timeout: 10000 });
  wynik("zlecenia: po anulowaniu queue odczytana od nowa — zlecenie ma stan „Anulowane”", true);
  await strona.locator('[data-table="zlecenia"] tr[data-row="104"] [data-akcja="table-select"]').check();
  await strona.locator('[data-table="zlecenia"] tr[data-row="102"] [data-akcja="table-select"]').check();
  const zbiorcze = strona.locator('[data-akcja="jobs-cancel-selected"]');
  wynik("zlecenia: pasek zbiorczy liczy tylko bieżące spośród zaznaczonych", /Anuluj zaznaczone \(1\)/i.test(await tekst(zbiorcze)));
  await otworzOkno(strona, zbiorcze);
  await zatwierdz(strona);
  const p2 = await ostatniePrzygotowanie();
  wynik("zlecenia: anulowanie zbiorcze jednym oknem i jedną czynnością", p2.akcja === "printer.job.cancel" && JSON.stringify(p2.cel) === JSON.stringify({ job_ids: [104] }) && (await przygotowania()).length === 2, JSON.stringify(p2));
  await zrzut(strona, "drukarka-zlecenia");
  await dostepnosc(strona, "drukarka zlecenia 1366 px");
  wynik("zlecenia: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Skanowanie ---------- */
async function scenariuszSkanowania(przegladarka) {
  await ustaw({ drukarka: "ok", skaner: "ok" });
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "#/drukarka?karta=skanowanie");
  await strona.locator("#skaner-zrodlo").waitFor({ timeout: 20000 });
  wynik("skanowanie: karta w adresie (?karta=skanowanie) jest bieżąca, tytuł „Drukarka · Skanowanie”", (await strona.locator('[data-karta][aria-current="page"]').innerText()) === "Skanowanie" && (await strona.title()).includes("Drukarka · Skanowanie"));
  wynik("skanowanie: formularz i lista skanów z pakietu scanner osadzone w szkielecie Drukarki", (await liczba(strona, '[data-form="skan"]')) === 1 && (await liczba(strona, '[data-table="skany"]')) === 1);
  wynik("skanowanie: akcja główna „Skanuj” w szkielecie", (await strona.locator('[data-akcja="scan"]').innerText()).trim().toLowerCase() === "skanuj", await strona.locator(".header-strony-akcje").evaluate((e) => e.outerHTML.slice(0, 300)));
  await strona.locator(".header-strony-akcje [data-akcja='more']").click();
  wynik("skanowanie: menu „Więcej” prowadzi do samodzielnej strony Skaner", (await strona.locator('[data-akcja="open-scanner"]').getAttribute("href")) === "#/skaner");
  await strona.keyboard.press("Escape");
  await strona.locator('[data-karta="kopie"]').click();
  await strona.waitForFunction(() => location.hash === "#/drukarka/kopie");
  await strona.locator('[data-karta="skanowanie"]').click();
  await strona.waitForFunction(() => /karta=skanowanie/.test(location.hash));
  await strona.locator("#skaner-zrodlo").waitFor({ timeout: 10000 });
  wynik("skanowanie: powrót na kartę rysuje skaner od razu (pakiet załadowany raz)", true);
  await dostepnosc(strona, "drukarka skanowanie 1366 px");
  await zrzut(strona, "drukarka-skanowanie");
  wynik("skanowanie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Konfiguracja ---------- */
async function scenariuszKonfiguracji(przegladarka) {
  await ustaw({ drukarka: "ok" });
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "#/drukarka/konfiguracja");
  await strona.locator("[data-strona]").first().waitFor({ timeout: 15000 });
  wynik("konfiguracja: grupy i strony ustawień, strona chroniona z dopiskiem „tylko odczyt”", (await liczba(strona, ".printer-strony-grupa")) === 4 && /tylko odczyt/.test(await tekst(strona.locator("[data-strona]", { hasText: "TCP/IP" }))));
  wynik("konfiguracja: oś czasu zmian z jednym wpisem", (await wiersze(strona, "historia-zmian").count()) === 1);
  await strona.fill('[data-filter-list="strony-lista"] [data-akcja="list-search"]', "subject");
  await strona.waitForFunction(() => /[?&]q=subject/.test(location.hash));
  wynik("konfiguracja: szukanie po nazwie pola znanego z mapy zawęża listę stron (?q=)", (await liczba(strona, "[data-strona]")) === 1 && /Skanowanie do e-mail/.test(await tekst(strona.locator("[data-strona]"))) && /1 z 5/.test(await tekst(strona.locator('[data-filter-list="strony-lista"] [data-licznik]'))));
  await strona.locator('[data-filter-list="strony-lista"] [data-akcja="list-clear"]').first().click();
  await strona.locator("[data-strona]", { hasText: "Opcje druku" }).click();
  await strona.locator('[data-pole="Copies"] input').waitFor({ timeout: 10000 });
  const adresStrony = await strona.evaluate(() => location.hash);
  wynik("konfiguracja: wybrana strona ustawień jest w adresie (`?strona=`)", /^#\/drukarka\/konfiguracja\?strona=/.test(adresStrony), adresStrony);
  wynik("konfiguracja: pola haseł i ukryte nie są pokazywane", (await liczba(strona, '[data-pole="AdminPassword"], [data-pole="CSRFToken"]')) === 0 && !/\*\*\*\*/.test(await tekst(widok(strona))));
  wynik("konfiguracja: bez zmian przycisk „Zastosuj” jest nieaktywny, licznik „Brak zmian”", (await strona.locator('[data-akcja="apply"]').getAttribute("aria-disabled")) === "true" && /Brak zmian/.test(await tekst(strona.locator("[data-form-actions]"))));
  await strona.fill('[data-pole="Copies"] input', "0");
  await strona.locator('[data-pole="Copies"] input').press("Tab");
  await strona.locator('[data-pole="Copies"] input[aria-invalid="true"]').waitFor({ timeout: 5000 });
  wynik("konfiguracja: walidacja liczby z zakresem przy opuszczeniu pola", /Wartość nie może być mniejsza niż 1/.test(await tekst(strona.locator('[data-pole="Copies"]'))));
  await strona.locator('[data-akcja="apply"]').click();
  wynik("konfiguracja: błędne pole blokuje zapis i dostaje fokus", !(await okno(strona).evaluate((o) => o.open)) && await strona.evaluate(() => document.activeElement && /Copies$/.test(document.activeElement.id)));
  await strona.fill('[data-pole="Copies"] input', "2");
  await strona.locator('[data-pole="Copies"] input').press("Tab");
  await strona.locator('[data-pole="Duplex"] input').uncheck();
  await strona.selectOption('[data-pole="PaperSize"] select', "iso_a3_297x420mm");
  await strona.locator('[data-zmiany="3"]').waitFor({ timeout: 5000 });
  wynik("konfiguracja: licznik „3 zmiany” i aktywne „Zastosuj”", /3 zmiany/.test(await tekst(strona.locator("[data-form-actions]"))) && (await strona.locator('[data-akcja="apply"]').getAttribute("aria-disabled")) === null);
  await otworzOkno(strona, strona.locator('[data-akcja="apply"]'));
  const dialog = await tekst(okno(strona));
  const podglad = await tekst(okno(strona).locator('[data-confirm="preview"]'));
  wynik("konfiguracja: okno pokazuje „było → będzie” każdego zmienionego pola", /Format papieru.*A4.*A3/.test(podglad) && /Druk dwustronny.*włączone.*wyłączone/.test(podglad) && /Liczba kopii.*1.*2/.test(podglad) && /Skanowanie|Opcje druku/.test(dialog), podglad);
  await zatwierdz(strona);
  const p = await ostatniePrzygotowanie();
  wynik("konfiguracja: printer.config.apply ze ścieżką i tylko zmienionymi polami", p.akcja === "printer.config.apply" && p.cel.path === "/hp/device/DefaultPrintOptions/Index" && JSON.stringify(p.cel.changes) === JSON.stringify({ Copies: "2", Duplex: null, PaperSize: "iso_a3_297x420mm" }), JSON.stringify(p));
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="historia-zmian"] tbody tr[data-row]').length === 2, null, { timeout: 10000 });
  await strona.locator('[data-zmiany="0"]').waitFor({ timeout: 10000 });
  wynik("konfiguracja: po zapisie strona odczytana od nowa z nowymi wartościami", (await strona.locator('[data-pole="PaperSize"] select').inputValue()) === "iso_a3_297x420mm" && !(await strona.locator('[data-pole="Duplex"] input').isChecked()));
  const pierwszy = wiersze(strona, "historia-zmian").first();
  await pierwszy.locator('[data-akcja="table-toggle"]').click();
  await strona.locator('[data-table="historia-zmian"] [data-detail] [data-fact]').first().waitFor();
  wynik("konfiguracja: wiersz osi czasu rozwija listę zmienionych pól „było → będzie”", /PaperSize/.test(await tekst(strona.locator('[data-table="historia-zmian"] [data-detail]'))) && /iso_a4_210x297mm → iso_a3_297x420mm/.test(await tekst(strona.locator('[data-table="historia-zmian"] [data-detail]'))));
  await pierwszy.locator('[data-akcja="more"]').click();
  await pierwszy.locator('[data-akcja="revert"]').click();
  await strona.locator("#okno-potwierdzenia[open]").waitFor();
  wynik("konfiguracja: cofnięcie pokazuje wartości do przywrócenia", /PaperSize.*iso_a3_297x420mm.*iso_a4_210x297mm/.test(await tekst(okno(strona).locator('[data-confirm="preview"]'))));
  await zatwierdz(strona);
  const r = await ostatniePrzygotowanie();
  wynik("konfiguracja: printer.config.revert z identyfikatorem wpisu", r.akcja === "printer.config.revert" && r.cel.entry_id === "h-2", JSON.stringify(r));
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="historia-zmian"] tbody tr[data-row]').length === 3, null, { timeout: 10000 });
  wynik("konfiguracja: cofnięta zmiana oznaczona w osi czasu", /Cofnięta/.test(await tekst(strona.locator('[data-table="historia-zmian"]'))));
  await strona.fill('[data-pole="Copies"] input', "5");
  await strona.locator("[data-strona]", { hasText: "Uśpienie" }).click();
  await strona.locator('[data-pole="SleepAfter"] select').waitFor({ timeout: 10000 });
  await strona.locator("[data-strona]", { hasText: "Opcje druku" }).click();
  await strona.locator('[data-pole="Copies"] input').waitFor({ timeout: 10000 });
  wynik("konfiguracja: zmiana strony zachowuje niezapisane wartości formularza strony", (await strona.locator('[data-pole="Copies"] input').inputValue()) === "5" && /1 zmiana/.test(await tekst(strona.locator("[data-form-actions]"))));
  await strona.locator('[data-karta="kopie"]').click();
  await strona.locator("#okno-potwierdzenia[open]").waitFor({ timeout: 5000 });
  wynik("konfiguracja: wyjście z karty przy niezapisanych zmianach pyta o zgodę", /Opuścić stronę bez zapisu\?/.test(await tekst(okno(strona))));
  await anuluj(strona);
  wynik("konfiguracja: po „Anuluj” zostajemy na stronie z wpisaną wartością", (await strona.locator('[data-pole="Copies"] input').inputValue()) === "5" && /konfiguracja/.test(await strona.evaluate(() => location.hash)));
  await strona.getByRole("button", { name: "Przywróć wartości" }).click();
  await dostepnosc(strona, "drukarka konfiguracja 1366 px");
  await zrzut(strona, "drukarka-konfiguracja");
  await strona.locator("[data-strona]", { hasText: "TCP/IP" }).click();
  await strona.locator('[data-pole="IPv4Address"] input').waitFor({ timeout: 10000 });
  wynik("konfiguracja: strona sieci chroniona, pola tylko do odczytu, bez paska zapisu", /Ta strona jest chroniona/.test(await tekst(widok(strona))) && (await strona.locator('[data-pole="IPv4Address"] input').getAttribute("readonly")) !== null && (await liczba(strona, "[data-form-actions]")) === 0);
  wynik("konfiguracja: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* Układ strony „Skanowanie do e-mail” na formularzu `form`: sekcje, przełączniki „edycja przez użytkownika” przy polach, pola techniczne za „Zaawansowane”, pasek akcji. */
async function sprawdzUkladEmail(strona, nazwa, szerokosc) {
  const etykieta = "układ e-mail " + nazwa + " px: ";
  const tytuly = await strona.locator(".form-section-title").allInnerTexts();
  wynik(etykieta + "sekcje Ogólne, Nadawca, Wiadomość, Plik skanu", tytuly.join("|") === "Ogólne|Nadawca|Wiadomość|Plik skanu", tytuly.join("|"));
  const szczegoly = strona.locator("details.form-advanced");
  wynik(etykieta + "pola techniczne w zwiniętym bloku „Zaawansowane (pola techniczne)”", (await szczegoly.count()) === 1 && !(await szczegoly.evaluate((d) => d.open)) && /Zaawansowane \(pola techniczne\)/.test(await szczegoly.locator("summary").innerText()));
  wynik(etykieta + "nazwy techniczne ukryte, dopóki blok jest zwinięty", !(await strona.locator('[data-pole="SmtpServerSelectAll"]').isVisible()));
  wynik(etykieta + "„edycja przez użytkownika” jako przełącznik tuż za polem Temat", (await strona.locator('[data-pole="Subject"] + [data-pole="SubjectEditable"]').count()) === 1 && /Temat: edycja przez użytkownika/.test(await tekst(strona.locator('[data-pole="SubjectEditable"]'))));
  const wymiary = await strona.evaluate(() => {
    const miary = (selektor) => Array.from(document.querySelectorAll(selektor)).filter((el) => el.offsetParent !== null).map((el) => Math.round(el.getBoundingClientRect().height));
    const formularz = document.querySelector(".form");
    return { kontrolki: miary("input.form-control, select.form-control"), szerokosc: formularz ? Math.round(formularz.getBoundingClientRect().width) : 0, przyciski: miary(".form-actions .button") };
  });
  wynik(etykieta + "kontrolki tekstowe i listy mają po 40 px", wymiary.kontrolki.length >= 6 && wymiary.kontrolki.every((w) => w === 40), JSON.stringify(wymiary.kontrolki));
  wynik(etykieta + "przyciski akcji mają co najmniej 36 px", wymiary.przyciski.length === 2 && wymiary.przyciski.every((w) => w >= 36), JSON.stringify(wymiary.przyciski));
  wynik(etykieta + "formularz jednokolumnowy do 720 px", wymiary.szerokosc > 0 && wymiary.szerokosc <= 720, String(wymiary.szerokosc));
  wynik(etykieta + "„Zastosuj” nieaktywny, licznik „Brak zmian”", (await strona.locator('[data-akcja="apply"]').getAttribute("aria-disabled")) === "true" && /Brak zmian/.test(await tekst(strona.locator("[data-form-actions]"))));
  wynik(etykieta + "pasek akcji przyklejony do dołu okna", await strona.locator("[data-form-actions]").evaluate((el) => getComputedStyle(el).position === "sticky"));
  wynik(etykieta + "tytuł strony i pod nim ścieżka jako podtytuł sekcji", (await strona.locator('[data-section="konfiguracja-edytor"] .section-subtitle').innerText()) === "/hp/device/BasicSend/Index" && (await strona.locator('[data-section="konfiguracja-edytor"] .section-title').innerText()) === "Skanowanie do e-mail");
  wynik(etykieta + "lista stron: " + (szerokosc < 900 ? "rozwijana lista" : "lista po lewej z zaznaczeniem"), szerokosc < 900
    ? (await strona.locator("#printer-strony-lista").isVisible()) && !(await strona.locator("[data-printer=pages-nav]").isVisible())
    : (await strona.locator('[data-strona][aria-current="true"]').innerText()).includes("Skanowanie do e-mail") && !(await strona.locator("#printer-strony-lista").isVisible()));
  wynik(etykieta + "wskaźnik świeżości tylko w nagłówku strony, sekcje bez własnego", (await strona.locator('[data-akcja="refresh"]').count()) === 1 && (await strona.locator('[data-akcja="section-refresh"]').count()) === 0);
  wynik(etykieta + "bez poziomego przewijania", await bezNadmiaru(strona));
  await strona.locator('[data-pole="Subject"] input').fill("Nowy temat");
  await strona.locator('[data-pole="SubjectEditable"] input').uncheck();
  await strona.locator('[data-zmiany="2"]').waitFor({ timeout: 5000 });
  wynik(etykieta + "po zmianie licznik „2 zmiany” i aktywne „Zastosuj”", (await strona.locator('[data-akcja="apply"]').getAttribute("aria-disabled")) === null);
  await strona.getByRole("button", { name: "Przywróć wartości" }).click();
  await strona.locator('[data-zmiany="0"]').waitFor({ timeout: 5000 });
  wynik(etykieta + "„Przywróć wartości” cofa zmiany i wyłącza „Zastosuj”", (await strona.locator('[data-pole="Subject"] input').inputValue()) === "Skan z drukarki HP" && (await strona.locator('[data-akcja="apply"]').getAttribute("aria-disabled")) === "true");
  await szczegoly.locator("summary").click();
  wynik(etykieta + "„Zaawansowane” rozwija pola techniczne", await strona.locator('[data-pole="SmtpServerContractId"]').isVisible());
  await dostepnosc(strona, "drukarka konfiguracja e-mail " + nazwa + " px");
  await szczegoly.locator("summary").click();
}

async function scenariuszUkladuEmail(przegladarka) {
  await ustaw({ drukarka: "ok" });
  const prefiks = process.env.DANACO_ZRZUT_PREFIKS || "konfiguracja-email";
  for (const [nazwa, szerokosc, wysokosc] of [["1366", 1366, 900], ["800", 800, 900], ["400", 400, 800]]) {
    const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "#/drukarka/konfiguracja", { szerokosc, wysokosc });
    if (szerokosc < 900) await strona.selectOption("#printer-strony-lista", "/hp/device/BasicSend/Index");
    else await strona.locator("[data-strona]", { hasText: "Skanowanie do e-mail" }).click();
    await strona.locator('[data-pole="FromAddress"] input').waitFor({ timeout: 10000 });
    await pauza(300);
    await sprawdzUkladEmail(strona, nazwa, szerokosc);
    await zrzut(strona, prefiks + "-" + nazwa);
    wynik("układ e-mail " + nazwa + " px: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
    await kontekst.close();
  }
}

/* Szukanie pól na otwartej stronie (?q=) zawęża formularz bez gubienia niezapisanych zmian. */
async function scenariuszSzukaniaPol(przegladarka) {
  await ustaw({ drukarka: "ok" });
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "#/drukarka/konfiguracja?strona=%2Fhp%2Fdevice%2FBasicSend%2FIndex&q=subject");
  await strona.locator('[data-pole="Subject"] input').waitFor({ timeout: 15000 });
  wynik("szukanie pól: przy ?q=subject formularz pokazuje tylko pasujące pole z przełącznikiem", (await liczba(strona, ".form-field")) === 2 && /Pasujące pola: 1 z \d+/.test(await tekst(widok(strona))) && (await liczba(strona, '[data-pole="Subject"]')) === 1 && (await liczba(strona, '[data-pole="SubjectEditable"]')) === 1);
  wynik("szukanie pól: strona i szukanie wróciły z adresu (lista stron zawężona do pasującej)", (await strona.locator('[data-strona][aria-current="true"]').count()) === 1);
  await strona.locator('[data-pole="Subject"] input').fill("Inny temat");
  await strona.fill('[data-filter-list="strony-lista"] [data-akcja="list-search"]', "adres");
  await strona.waitForFunction(() => /[?&]q=adres/.test(location.hash));
  await strona.locator('[data-pole="FromAddress"] input').waitFor({ timeout: 5000 });
  wynik("szukanie pól: zmiana szukania pokazuje inne pole, a licznik zmian zachowuje wpis w ukrytym polu", /1 zmiana/.test(await tekst(strona.locator("[data-form-actions]"))));
  await strona.fill('[data-filter-list="strony-lista"] [data-akcja="list-search"]', "");
  await strona.waitForFunction(() => !/[?&]q=/.test(location.hash));
  wynik("szukanie pól: po wyczyszczeniu pola wracają z wpisaną wartością", (await strona.locator('[data-pole="Subject"] input').inputValue()) === "Inny temat");
  wynik("szukanie pól: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Kopie ---------- */
async function scenariuszKopii(przegladarka) {
  await ustaw({ drukarka: "ok" });
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "#/drukarka/kopie");
  await wiersze(strona, "kopie").first().waitFor({ timeout: 15000 });
  const pierwszy = await tekst(wiersze(strona, "kopie").first());
  wynik("kopie: lista z nazwą, datą, rozmiarem, źródłem i zgodnością z bieżącą konfiguracją", (await wiersze(strona, "kopie").count()) === 2 && /config-backup-20261021\.backup\.zip/.test(pierwszy) && /Ręczna/.test(pierwszy) && /Zgodna/.test(pierwszy), pierwszy);
  await strona.waitForFunction(() => /Włączone/.test((document.querySelector('[data-fact="automatyczne"]') || {}).textContent || ""), null, { timeout: 10000 });
  wynik("kopie: harmonogram — kopie automatyczne, następna i ostatnie kopie", /Włączone/.test(await fakt(strona, "automatyczne")) && /Co tydzień/.test(await fakt(strona, "automatyczne")) && /14 paź/.test(await fakt(strona, "ostatnia-automatyczna")) && /(21 paź|dziś|wczoraj)[ ,].*temu/.test(await fakt(strona, "ostatnia-reczna")), (await fakt(strona, "ostatnia-automatyczna")) + " | " + (await fakt(strona, "ostatnia-reczna")));
  wynik("kopie: chipy źródła z liczbami", /Ręczna \(1\)/.test(await tekst(strona.locator('[data-filter="zrodlo.manual"]'))) && /Automatyczna \(1\)/.test(await tekst(strona.locator('[data-filter="zrodlo.scheduled"]'))));
  await strona.locator('[data-filter="zrodlo.scheduled"]').click();
  wynik("kopie: filtr źródła zawęża listę", (await wiersze(strona, "kopie").count()) === 1 && /20261014/.test(await tekst(wiersze(strona, "kopie").first())));
  await strona.locator('[data-filter-list="kopie-lista"] [data-akcja="list-clear"]').first().click();
  wynik("kopie: akcja główna „Zrób kopię” w szkielecie strony", (await strona.locator('[data-akcja="backup-create"]').innerText()).trim().toLowerCase() === "zrób kopię", await strona.locator(".header-strony-akcje").evaluate((e) => e.outerHTML.slice(0, 300)));
  await otworzOkno(strona, strona.locator('[data-akcja="backup-create"]'));
  wynik("kopie: okno „Zrób kopię” z opisem skutku i ryzykiem niskim", /Zrobić kopię konfiguracji drukarki\?/.test(await tekst(okno(strona))) && /SHA-256/.test(await tekst(okno(strona))) && /niskie/i.test(await tekst(okno(strona))));
  await zatwierdz(strona);
  const p = await ostatniePrzygotowanie();
  wynik("kopie: akcja printer.backup.create bez parametrów na danaco-server", p.akcja === "printer.backup.create" && JSON.stringify(p.cel) === "{}" && p.serwer === "danaco-server", JSON.stringify(p));
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="kopie"] tbody tr[data-row]').length === 3, null, { timeout: 10000 });
  wynik("kopie: nowa kopia na liście po wykonaniu", true);
  await wiersze(strona, "kopie").nth(1).locator('[data-akcja="more"]').click();
  await wiersze(strona, "kopie").nth(1).locator('[data-akcja="restore"]').click();
  await strona.locator("#okno-potwierdzenia[open]").waitFor();
  const przywroc = await tekst(okno(strona));
  wynik("kopie: przywracanie z wysokim ryzykiem, czerwonym przyciskiem i ostrzeżeniem", /Przywrócić konfigurację z kopii\?/.test(przywroc) && /wysokie/i.test(przywroc) && /zastąpione ustawieniami z kopii/.test(przywroc) && (await strona.locator("#okno-potwierdzenia [data-akcja='confirm']").getAttribute("class")).includes("przycisk-niebezpieczny"), przywroc.slice(0, 300));
  wynik("kopie: przy wysokim ryzyku fokus startuje na „Anuluj”", await strona.evaluate(() => document.activeElement && document.activeElement.getAttribute("data-akcja") === "confirm-cancel"));
  await anuluj(strona);
  wynik("kopie: Escape zamyka okno bez wykonania", (await wykonania()).filter((e) => e.akcja === "printer.backup.restore").length === 0);
  await wiersze(strona, "kopie").nth(1).locator('[data-akcja="table-select"]').check();
  await wiersze(strona, "kopie").nth(2).locator('[data-akcja="table-select"]').check();
  wynik("kopie: pasek zbiorczy — „Porównaj” aktywne przy dwóch zaznaczonych", (await strona.locator('[data-akcja="backups-compare"]').getAttribute("aria-disabled")) === null);
  await strona.locator('[data-akcja="backups-compare"]').click();
  await strona.locator('[data-detail-panel="kopie"]').waitFor({ timeout: 10000 });
  await strona.locator('[data-detail-panel="kopie"] [data-fact="zmiana-0"]').waitFor({ timeout: 10000 });
  const panel = await tekst(strona.locator('[data-detail-panel="kopie"]'));
  wynik("kopie: porównanie dwóch kopii w panelu (?panel=) z różnicami „A → B”", /Porównanie kopii/.test(panel) && /SleepAfter/.test(panel) && /A: 15 → B: 1/.test(panel) && /Copies/.test(panel) && /[?&]panel=porownanie/.test(await strona.evaluate(() => location.hash)), panel.slice(0, 300));
  await strona.keyboard.press("Escape");
  await strona.waitForFunction(() => !document.querySelector("[data-detail-panel]"));
  wynik("kopie: Esc zamyka panel i czyści ?panel=", !/panel=/.test(await strona.evaluate(() => location.hash)));
  await dtKlikAkcje(wiersze(strona, "kopie").first().locator('[data-akcja="table-action"]'));
  await strona.locator('[data-detail-panel="kopie"] [data-fact="sha"]').waitFor({ timeout: 5000 });
  wynik("kopie: „Szczegóły” otwiera panel kopii z faktami i działaniami", /SHA-256/.test(await tekst(strona.locator('[data-detail-panel="kopie"]'))) && (await liczba(strona, '[data-detail-panel] [data-akcja="panel-restore"]')) === 1);
  await strona.keyboard.press("Escape");
  await strona.waitForFunction(() => !document.querySelector("[data-detail-panel]"));
  await wiersze(strona, "kopie").nth(0).locator('[data-akcja="table-select"]').check();
  await wiersze(strona, "kopie").nth(1).locator('[data-akcja="table-select"]').check();
  await wiersze(strona, "kopie").nth(2).locator('[data-akcja="table-select"]').check();
  const przedUsunieciem = (await przygotowania()).length;
  await otworzOkno(strona, strona.locator('[data-akcja="backups-delete-selected"]'));
  wynik("kopie: usunięcie trzech kopii to jedno okno z liczbą kopii", /Usunąć kopie konfiguracji \(3\)\?/.test(await tekst(okno(strona))));
  await zatwierdz(strona);
  const usuniecia = (await przygotowania()).slice(przedUsunieciem);
  wynik("kopie: jedno okno wykonało trzy czynności printer.backup.delete", usuniecia.length === 3 && usuniecia.every((u) => u.akcja === "printer.backup.delete"), JSON.stringify(usuniecia.map((u) => u.cel)));
  await strona.locator('[data-section="kopie-lista"] [data-stan-zasobu="empty"]').waitFor({ timeout: 10000 });
  wynik("kopie: pusta lista z podpowiedzią i przyciskiem „Zrób pierwszą kopię”", /Brak kopii konfiguracji/.test(await tekst(strona.locator('[data-section="kopie-lista"]'))) && (await liczba(strona, '[data-akcja="next-step"]')) === 1);
  const kroki = strona.locator("[data-krok]");
  wynik("kopie: lista kontrolna po reinstalacji", (await kroki.count()) === 4 && /Zrobione: 0 z 4/.test(await tekst(widok(strona))));
  await strona.getByLabel("Udziały Skany i HPBackup").check();
  await strona.waitForFunction(() => /Zrobione: 1 z 4/.test(document.querySelector("#widok").textContent));
  wynik("kopie: zaznaczenie kroku liczy postęp, polecenia w bloku do przewinięcia", (await liczba(strona, ".printer-polecenia")) === 1);
  await dostepnosc(strona, "drukarka kopie 1366 px");
  await zrzut(strona, "drukarka-kopie");
  wynik("kopie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Bezpieczeństwo ---------- */
async function scenariuszBezpieczenstwa(przegladarka) {
  await ustaw({ drukarka: "ok" });
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "#/drukarka/haslo");
  await strona.locator('[data-fact="haslo"]').waitFor({ timeout: 15000 });
  const fakty = await tekst(strona.locator('[data-section="bezpieczenstwo-haslo"]'));
  wynik("bezpieczeństwo: stan „Ustawione”, data ostatniej zmiany i ostatnie logowanie usługi", /Ustawione/.test(fakty) && /\d{1,2}:\d{2}/.test(await fakt(strona, "zmiana")) && !/nieznana/.test(fakty) && (await liczba(strona, '[data-fact="logowanie"]')) === 1 && /0/.test(await fakt(strona, "nieudane")), fakty);
  wynik("bezpieczeństwo: tytuł karty i bieżąca karta", (await strona.title()).includes("Drukarka · Bezpieczeństwo") && (await strona.locator('[data-karta][aria-current="page"]').innerText()) === "Bezpieczeństwo");
  wynik("bezpieczeństwo: na stronie nie ma pola hasła", (await liczba(strona, '#widok input[type="password"]')) === 0);
  wynik("bezpieczeństwo: strony chronione z grup (TCP/IP, USB) tylko do odczytu", (await wiersze(strona, "chronione").count()) === 2 && /Tylko odczyt/.test(await tekst(wiersze(strona, "chronione").first())));
  wynik("bezpieczeństwo: lista protokołów (IPP, EWS, eSCL, SFTP) z portami", (await wiersze(strona, "protokoly").count()) === 4 && /631/.test(await tekst(wiersze(strona, "protokoly").first())));
  wynik("bezpieczeństwo: „Zmień hasło” nie jest przyciskiem w treści sekcji, tylko pozycją menu „Więcej”", (await liczba(strona, '[data-section] [data-akcja="change-password"]')) === 0);
  await strona.locator(".header-strony-akcje [data-akcja='more']").click();
  wynik("bezpieczeństwo: pozycja „Zmień hasło” jest czerwona", (await strona.locator('[data-akcja="change-password"]').getAttribute("class")).includes("action-menu-item-danger"));
  await strona.locator('[data-akcja="change-password"]').click();
  await strona.locator("#okno-potwierdzenia[open]").waitFor();
  const dialog = await tekst(okno(strona));
  wynik("bezpieczeństwo: okno z wysokim ryzykiem i informacją, że hasło nie będzie pokazane", /wysokie/i.test(dialog) && /nie pokaże nowego hasła/.test(dialog) && (await liczba(strona, '#okno-potwierdzenia input[type="password"]')) === 0, dialog.slice(0, 400));
  await zatwierdz(strona);
  const p = await ostatniePrzygotowanie();
  wynik("bezpieczeństwo: printer.password.change bez parametru hasła", p.akcja === "printer.password.change" && JSON.stringify(p.cel) === "{}" && JSON.stringify(p.pola) === JSON.stringify(["akcja", "cel", "serwer"]), JSON.stringify(p));
  await strona.waitForFunction(() => /06:15|08:15/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 }).catch(() => null);
  wynik("bezpieczeństwo: stan odświeżony po zmianie", ((await zapytania()).filter((r) => r === "GET /api/printer/password/status")).length >= 2);
  await dostepnosc(strona, "drukarka bezpieczeństwo 1366 px");
  await zrzut(strona, "drukarka-bezpieczenstwo");
  wynik("bezpieczeństwo: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Błędy kontraktu i stany zasobów ---------- */
async function scenariuszBledow(przegladarka) {
  await ustaw({ drukarka: "niedostepna" });
  let o = await otworzKarte(przegladarka, "#/drukarka");
  wynik("błędy: 503 printer_unavailable — komunikat o komputerze lub drukarce z „Spróbuj ponownie”", /Komputer biurowy albo drukarka nie odpowiada/.test(await tekst(widok(o.strona))) && (await liczba(o.strona, '[data-stan-zasobu="error"] [data-akcja="retry"]')) >= 1);
  await P.stub("/_ustaw", { drukarka: "ok" });
  await o.strona.locator('[data-akcja="retry"]').first().click();
  await o.strona.locator('[data-fact="stan"]').waitFor({ timeout: 10000 });
  wynik("błędy: „Spróbuj ponownie” wczytuje stan po powrocie drukarki", true);
  await zrzut(o.strona, "drukarka-niedostepna-po-ponowieniu");
  await o.kontekst.close();
  await ustaw({ drukarka: "logowanie" });
  o = await otworzKarte(przegladarka, "#/drukarka/kopie");
  wynik("błędy: 502 printer_auth — logowanie administratora odrzucone", /odrzuciła logowanie administratora/.test(await tekst(widok(o.strona))));
  await o.kontekst.close();
  await ustaw({ drukarka: "brak" });
  o = await otworzKarte(przegladarka, "#/drukarka/drukowanie");
  wynik("błędy: 501 not_implemented — funkcja jeszcze niedostępna (warianty), lista zleceń jako „jeszcze niedostępna”", /nie jest jeszcze dostępna/.test(await tekst(o.strona.locator('[data-section="drukowanie-nowy"]'))) && /Lista zleceń nie jest jeszcze dostępna/.test(await tekst(widok(o.strona))));
  await o.kontekst.close();
  await ustaw({ drukarka: "offline" });
  o = await otworzKarte(przegladarka, "#/drukarka");
  await o.strona.locator('[data-fact="lacznosc"]').waitFor({ timeout: 10000 });
  wynik("błędy: stan offline — komunikat krytyczny i ostatnie wartości", /z ostatniego udanego odczytu/.test(await tekst(widok(o.strona))) && /Brak/.test(await fakt(o.strona, "lacznosc")));
  wynik("błędy: brak błędów skryptu", o.bledy.length === 0, JSON.stringify(o.bledy));
  await o.kontekst.close();
  await ustaw({ drukarka: "pusto" });
  o = await otworzKarte(przegladarka, "#/drukarka/kopie");
  await o.strona.locator('[data-section="kopie-lista"] [data-stan-zasobu="empty"]').waitFor({ timeout: 10000 });
  wynik("błędy: pusta lista kopii z podpowiedzią i następnym krokiem", /Brak kopii konfiguracji/.test(await tekst(widok(o.strona))) && (await liczba(o.strona, '[data-akcja="next-step"]')) === 1);
  await o.kontekst.close();
  o = await otworzKarte(przegladarka, "#/drukarka");
  await o.strona.locator('[data-fact="stan"]').waitFor({ timeout: 10000 });
  wynik("błędy: pusty przegląd — brak alarmów i zleceń w kolejce", /Brak alarmów i ostrzeżeń drukarki/.test(await tekst(widok(o.strona))) && /Brak zleceń/.test(await tekst(widok(o.strona))), await tekst(o.strona.locator('[data-section="przeglad-queue"]')));
  await o.kontekst.close();
  await ustaw({ drukarka: "bez-nowych" });
  o = await otworzKarte(przegladarka, "#/drukarka");
  await o.strona.locator('[data-fact="stan"]').waitFor({ timeout: 10000 });
  wynik("błędy: usługa bez nowych odczytów — queue „jeszcze niedostępna”, reszta karty działa", /Kolejka zleceń nie jest jeszcze dostępna/.test(await tekst(widok(o.strona))) && (await liczba(o.strona, '#widok [data-grupa]')) === 5);
  await o.kontekst.close();
  o = await otworzKarte(przegladarka, "#/drukarka/kopie");
  await wiersze(o.strona, "kopie").first().waitFor({ timeout: 10000 });
  wynik("błędy: usługa bez harmonogramu — wiersz z informacją, ostatnie kopie z listy", /Usługa nie podaje ustawień harmonogramu/.test(await fakt(o.strona, "automatyczne")) && /Ostatnia automatyczna/.test(await tekst(widok(o.strona))));
  await wiersze(o.strona, "kopie").nth(0).locator('[data-akcja="table-select"]').check();
  await wiersze(o.strona, "kopie").nth(1).locator('[data-akcja="table-select"]').check();
  await o.strona.locator('[data-akcja="backups-compare"]').click();
  await o.strona.waitForFunction(() => /nie jest jeszcze dostępne/.test((document.querySelector('[data-detail-panel="kopie"]') || {}).textContent || ""), null, { timeout: 10000 });
  wynik("błędy: usługa bez porównania kopii — panel mówi, że funkcja jest jeszcze niedostępna", /nie jest jeszcze dostępne/.test(await tekst(o.strona.locator('[data-detail-panel="kopie"]'))));
  await o.kontekst.close();
}

/* ---------- Telefon ---------- */
async function scenariuszTelefonu(przegladarka) {
  await ustaw({ drukarka: "ok", skaner: "ok" });
  for (const trasa of ["#/drukarka", "#/drukarka/drukowanie", "#/drukarka?karta=skanowanie", "#/drukarka/konfiguracja", "#/drukarka/kopie", "#/drukarka/haslo"]) {
    const { kontekst, strona, bledy } = await otworzKarte(przegladarka, trasa, { szerokosc: 400, wysokosc: 800 });
    if (trasa === "#/drukarka/konfiguracja") {
      await strona.selectOption("#printer-strony-lista", "/hp/device/DefaultPrintOptions/Index");
      await strona.locator('[data-pole="Copies"] input').waitFor({ timeout: 10000 });
    }
    if (trasa.includes("skanowanie")) await strona.locator("#skaner-zrodlo").waitFor({ timeout: 20000 });
    await pauza(300);
    wynik("telefon 400 px " + trasa + ": bez poziomego przewijania", await bezNadmiaru(strona));
    const male = await strona.evaluate(() => Array.from(document.querySelectorAll("#widok [data-karta], #widok [data-strona], #widok button")).filter((el) => el.offsetParent !== null)
      .map((el) => el.getBoundingClientRect()).filter((r) => r.height < 24 || r.width < 24).length);
    wynik("telefon 400 px " + trasa + ": cele dotykowe co najmniej 24 px", male === 0, String(male));
    wynik("telefon 400 px " + trasa + ": brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
    const nazwa = trasa.includes("skanowanie") ? "skanowanie" : (trasa.split("/")[2] || "stan");
    await dostepnosc(strona, "drukarka 400 px " + trasa);
    await zrzut(strona, "drukarka-telefon-" + nazwa);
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
    const wszystkie = { scenariuszPrzegladu, scenariuszDruku, scenariuszZlecen, scenariuszSkanowania, scenariuszKonfiguracji, scenariuszUkladuEmail, scenariuszSzukaniaPol, scenariuszKopii, scenariuszBezpieczenstwa, scenariuszBledow, scenariuszTelefonu };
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
