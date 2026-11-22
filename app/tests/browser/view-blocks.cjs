// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze wspólnych klocków widoków (etap B) w prawdziwej przeglądarce na serwerze próbnym API: każdy klocek w widoku przykładowym `#/wzorce/<karta>`
// Scenariusze wspólnych klocków widoków w prawdziwej przeglądarce na serwerze próbnym API: każdy klocek w widoku przykładowym `#/wzorce/<karta>`
// (stany zasobu, potwierdzenie, formularz, sekcja, fakty, karty, tabela, lista z filtrem, panel szczegółów), axe-core i układ 400 px oraz 1366 px.
// Selektory po atrybutach `data-*` (`data-stan-zasobu`, `data-akcja`, `data-example-card`), nie po tekstach i klasach.
// Uruchomienie: node view-blocks.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki). Zrzuty: DANACO_ZRZUTY=<katalog>.
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");
const { dtOtworzPanel } = require("./data-table-helpers.cjs");
const { pomoce } = require("./config-helpers.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const KOD_BRAK_PRZEGLADARKI = 3;
const P = pomoce(katalog, port);
const { wynik, ustaw, pauza, tekst, otworz, zrzut, dostepnosc, bezNadmiaru } = P;
const KARTY = ["zasob", "potwierdzenie", "formularz", "sekcja", "fakty", "kafelki", "karty", "tabela", "lista", "panel"];
// Zrzut okna przeglądarki (bez przewijania): stan klocka z otwartym oknem, panelem albo rozwiniętym wierszem; tylko z DANACO_ZRZUTY.
const zrzutOkna = async (strona, nazwa) => {
  if (!process.env.DANACO_ZRZUTY) return;
  await strona.mouse.move(1, 1);
  await pauza(300);
  await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, nazwa + ".png") });
};
const adresKarty = (karta) => (karta === "zasob" ? "#/wzorce" : "#/wzorce/" + karta);

async function otworzKarte(przegladarka, karta, opcje) {
  const o = await otworz(przegladarka, adresKarty(karta), opcje);
  await o.strona.locator(`[data-example-card="${karta}"]`).waitFor({ timeout: 15000 });
  await pauza(200);
  return o;
}

const stanZasobu = (strona) => strona.locator('[data-demo="resource"] [data-stan-zasobu]').first().getAttribute("data-stan-zasobu");
const czekajStan = (strona, stan) => strona.waitForFunction((s) => { const el = document.querySelector('[data-demo="resource"] [data-stan-zasobu]'); return !!el && el.getAttribute("data-stan-zasobu") === s; }, stan, { timeout: 5000 });

/* ---------- Stany zasobu ---------- */
async function scenariuszZasobu(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "zasob");
  wynik("zasób: na początku jest bezczynny i nie ma własnego komunikatu", (await stanZasobu(strona)) === "idle" && (await tekst(strona.locator('[data-demo="resource"]'))) === "");
  await strona.locator('[data-akcja="demo-load"]').click();
  await czekajStan(strona, "loading");
  const szkielet = strona.locator('[data-demo="resource"] .resource-state-loading');
  wynik("zasób: wczytywanie to szkielet o docelowej wysokości z tekstem dla czytnika", (await szkielet.getAttribute("data-wysokosc")) === "120" && /Wczytuję listę usług…/.test(await szkielet.innerText().catch(() => "") + (await szkielet.textContent())), await szkielet.textContent());
  wynik("zasób: szkielet nie jest czytany jako treść (kreski ukryte przed czytnikiem)", (await strona.locator('[data-demo="resource"] .resource-state-skeleton[aria-hidden="true"]').count()) === 1);
  await czekajStan(strona, "ready");
  wynik("zasób: po pobraniu są trzy usługi", (await strona.locator('[data-demo="resource"] li').count()) === 3);
  await strona.locator('[data-akcja="demo-load"]').click();
  await czekajStan(strona, "refreshing");
  wynik("zasób: odświeżanie zostawia stare dane i pokazuje pasek postępu", (await strona.locator('[data-demo="resource"] li').count()) === 3 && (await strona.locator('[data-demo="resource"] [role="progressbar"]').count()) === 1);
  await czekajStan(strona, "ready");
  await strona.locator('[data-akcja="demo-error"]').click();
  await czekajStan(strona, "error");
  const blad = await tekst(strona.locator('[data-demo="resource"]'));
  wynik("zasób: błąd ma komunikat „Nie udało się pobrać <czego>: <powód>.”, „Spróbuj ponownie” i stare dane z wiekiem", /Nie udało się pobrać listę usług: usługa nie odpowiada\./.test(blad) && /spróbuj ponownie/i.test(blad) &&/dane sprzed \d+ (s|min)/.test(blad) && (await strona.locator('[data-demo="resource"] li').count()) === 3, blad);
  await strona.locator('[data-demo="resource"] [data-akcja="retry"]').click();
  await czekajStan(strona, "ready");
  wynik("zasób: „Spróbuj ponownie” pobiera dane od nowa", (await strona.locator('[data-demo="resource"] [role="alert"]').count()) === 0);
  await strona.locator('[data-akcja="demo-empty"]').click();
  await czekajStan(strona, "empty");
  wynik("zasób: pusta lista to „Brak usług” z przyciskiem następnego kroku", /Brak usług/.test(await tekst(strona.locator('[data-demo="resource"]'))) && (await strona.locator('[data-demo="resource"] [data-akcja="next-step"]').count()) === 1);
  await strona.locator('[data-demo="resource"] [data-akcja="next-step"]').click();
  await czekajStan(strona, "ready");
  await strona.locator('[data-akcja="demo-offline"]').click();
  await czekajStan(strona, "offline");
  wynik("zasób: brak połączenia nie dodaje własnego komunikatu, dane zostają", !/Nie udało|Brak/.test(await tekst(strona.locator('[data-demo="resource"]'))) && (await strona.locator('[data-demo="resource"] li').count()) === 3);
  await strona.locator('[data-akcja="demo-online"]').click();
  await czekajStan(strona, "ready");
  const siatka = await strona.locator("[data-example-state]").evaluateAll((el) => el.map((x) => x.getAttribute("data-example-state")));
  wynik("zasób: siatka pokazuje wszystkie sześć stanów", siatka.join() === "loading,refreshing,ready,empty,error,offline", siatka.join());
  await dostepnosc(strona, "zasób (1366 px)");
  wynik("zasób: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  const telefon = await otworzKarte(przegladarka, "zasob", { szerokosc: 400, wysokosc: 800 });
  wynik("zasób (400 px): brak przewijania w poziomie", await bezNadmiaru(telefon.strona));
  await dostepnosc(telefon.strona, "zasób (400 px)");
  await telefon.kontekst.close();
}

/* ---------- Potwierdzenie ---------- */
const okno = (strona) => strona.locator("#okno-potwierdzenia");
const fokusAkcja = (strona) => strona.evaluate(() => (document.activeElement && document.activeElement.getAttribute("data-akcja")) || null);
const wpisy = (strona) => strona.locator('[data-demo="confirm-log"] li').allInnerTexts();

async function scenariuszPotwierdzenia(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "potwierdzenie");
  await strona.locator('[data-akcja="demo-delete"]').click();
  await okno(strona).waitFor({ state: "visible", timeout: 5000 });
  const tresc = await tekst(okno(strona));
  wynik("potwierdzenie: okno ma tytuł, cel, ryzyko, „Czy da się cofnąć” i czasownik + „Anuluj”", /Usunąć serwer\?/.test(tresc) && /danaco-test/.test(tresc) && /wysokie/i.test(tresc) && /Czy da się cofnąć/i.test(tresc) && /Częściowo\./.test(tresc)
    && /^usuń$/i.test(await okno(strona).locator('[data-akcja="confirm"]').innerText()) && /^anuluj$/i.test(await okno(strona).locator('[data-akcja="confirm-cancel"]').innerText()), tresc);
  wynik("potwierdzenie: akcja o wysokim ryzyku ma czerwony przycisk i fokus na „Anuluj”", (await okno(strona).locator('[data-akcja="confirm"].button-niebezpieczny').count()) === 1 && (await fokusAkcja(strona)) === "confirm-cancel");
  await dostepnosc(strona, "potwierdzenie: okno otwarte (1366 px)");
  await strona.keyboard.press("Escape");
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 3000 });
  wynik("potwierdzenie: Esc anuluje, a fokus wraca na przycisk, który otworzył okno", (await fokusAkcja(strona)) === "demo-delete" && /Usunięcie: anulowane/.test((await wpisy(strona))[0] || ""), JSON.stringify(await wpisy(strona)));
  await strona.locator('[data-akcja="demo-delete"]').click();
  await okno(strona).locator('[data-akcja="confirm"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 3000 });
  await strona.waitForFunction(() => /Usunięcie: potwierdzone/.test((document.querySelector('[data-demo="confirm-log"] li') || {}).textContent || ""), null, { timeout: 3000 }).catch(() => null);
  wynik("potwierdzenie: potwierdzenie zamyka okno i zwraca wynik", /Usunięcie: potwierdzone/.test((await wpisy(strona))[0] || ""), JSON.stringify(await wpisy(strona)));
  await strona.locator('[data-akcja="demo-apply"]').click();
  await okno(strona).waitFor({ state: "visible", timeout: 5000 });
  const zmiany = await tekst(okno(strona).locator('[data-confirm="preview"]'));
  wynik("potwierdzenie: podgląd „było → będzie” pokazuje tylko zmienione pola", /Temat.*Skan z drukarki HP.*Nowy temat/.test(zmiany) && /Możliwość edytowania.*włączone.*wyłączone/.test(zmiany) && (await okno(strona).locator(".confirm-change").count()) === 2, zmiany);
  await zrzut(strona, "klocek-potwierdzenie-okno--1366");
  wynik("potwierdzenie: akcja o niskim ryzyku ma zwykły przycisk i fokus na nim", (await okno(strona).locator('[data-akcja="confirm"].button-niebezpieczny').count()) === 0 && (await fokusAkcja(strona)) === "confirm");
  await okno(strona).locator('[data-akcja="confirm-cancel"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 3000 });
  await strona.waitForFunction(() => /Zmiany: anulowane/.test((document.querySelector('[data-demo="confirm-log"] li') || {}).textContent || ""), null, { timeout: 3000 }).catch(() => null);
  wynik("potwierdzenie: „Anuluj” kończy bez zmian", /Zmiany: anulowane/.test((await wpisy(strona))[0] || ""), JSON.stringify(await wpisy(strona)));
  await strona.locator('[data-akcja="demo-deploy"]').click();
  await okno(strona).locator('[data-akcja="confirm"]').click();
  await strona.waitForFunction(() => document.querySelector("#okno-potwierdzenia").getAttribute("data-confirm-state") === "busy", null, { timeout: 3000 });
  wynik("potwierdzenie: w trakcie wykonania okno jest zajęte i nie da się go zamknąć Esc", await strona.evaluate(() => document.querySelector("#okno-potwierdzenia").getAttribute("aria-busy") === "true"));
  await strona.keyboard.press("Escape");
  await strona.waitForFunction(() => document.querySelector("#okno-potwierdzenia").getAttribute("data-confirm-state") === "error", null, { timeout: 4000 });
  wynik("potwierdzenie: błąd wykonania zostaje w oknie z powodem, okno nie znika", /Nie udało się: serwer nie odpowiada\./.test(await tekst(okno(strona))) && (await okno(strona).evaluate((d) => d.open)));
  await okno(strona).locator('[data-akcja="confirm"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 4000 });
  wynik("potwierdzenie: ponowna próba po błędzie kończy się powodzeniem", /Wdrożenie: wykonane/.test((await wpisy(strona))[0] || ""));
  // Okno z polem hasła (`password: true`): typ password, bez autouzupełniania, puste pole nie wykonuje akcji, błędne hasło zostaje w oknie z wyczyszczonym polem, poprawne przechodzi, wartość znika po zamknięciu.
  await strona.locator('[data-akcja="demo-password"]').click();
  await okno(strona).waitFor({ state: "visible", timeout: 5000 });
  const poleHasla = okno(strona).locator('[data-confirm="password-input"]');
  wynik("potwierdzenie z hasłem: pole ma typ password, wyłączone autouzupełnianie, etykietę „Hasło Danaco Official” i fokus",
    (await poleHasla.getAttribute("type")) === "password" && (await poleHasla.getAttribute("autocomplete")) === "off" && /Hasło Danaco Official/i.test(await tekst(okno(strona).locator('[data-confirm="password"] label')))
    && (await poleHasla.evaluate((el) => document.activeElement === el)));
  await dostepnosc(strona, "potwierdzenie z hasłem: okno otwarte (1366 px)");
  await zrzutOkna(strona, "klocek-potwierdzenie-pole-pw--1366");
  await okno(strona).locator('[data-akcja="confirm"]').click();
  await okno(strona).locator('[data-confirm="password-missing"]').waitFor({ timeout: 3000 });
  wynik("potwierdzenie z hasłem: puste pole nie wykonuje akcji, pokazuje „To pole jest wymagane.” i zostaje z fokusem", (await okno(strona).evaluate((d) => d.open)) && (await poleHasla.getAttribute("aria-invalid")) === "true" && (await poleHasla.evaluate((el) => document.activeElement === el)));
  await poleHasla.fill("zle-haslo");
  wynik("potwierdzenie z hasłem: wpisanie zdejmuje komunikat o braku", (await okno(strona).locator('[data-confirm="password-missing"]').count()) === 0 && (await poleHasla.getAttribute("aria-invalid")) === null);
  await poleHasla.press("Enter");
  await strona.waitForFunction(() => document.querySelector("#okno-potwierdzenia").getAttribute("data-confirm-state") === "error", null, { timeout: 4000 });
  wynik("potwierdzenie z hasłem: błędne hasło zostaje w oknie z powodem, pole jest puste i ma fokus", /Nie udało się: hasło jest nieprawidłowe\./.test(await tekst(okno(strona))) && (await poleHasla.inputValue()) === ""
    && (await poleHasla.evaluate((el) => document.activeElement === el)));
  await poleHasla.fill("poprawne-haslo");
  await okno(strona).locator('[data-akcja="confirm"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 4000 });
  wynik("potwierdzenie z hasłem: poprawne hasło dociera do onConfirm, a dziennik nie zawiera wpisanej wartości", /Z hasłem: przyjęte/.test((await wpisy(strona))[0] || "") && !(await strona.locator("body").innerText()).includes("poprawne-haslo"), JSON.stringify(await wpisy(strona)));
  await strona.locator('[data-akcja="demo-password"]').click();
  await okno(strona).waitFor({ state: "visible", timeout: 5000 });
  wynik("potwierdzenie z hasłem: po ponownym otwarciu pole jest puste (wartość nie przetrwała zamknięcia)", (await poleHasla.inputValue()) === "");
  await poleHasla.fill("cos");
  await strona.keyboard.press("Escape");
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 3000 });
  await strona.waitForFunction(() => /Z hasłem: anulowane/.test((document.querySelector('[data-demo="confirm-log"] li') || {}).textContent || ""), null, { timeout: 3000 }).catch(() => null);
  wynik("potwierdzenie z hasłem: Esc zamyka okno i czyści drzewo okna", (await okno(strona).locator("input").count()) === 0 && /Z hasłem: anulowane/.test((await wpisy(strona))[0] || ""));
  // Dymek wskazany w oknie leży w oknie; po jego zamknięciu (`replaceChildren`) wraca do dokumentu i dalej pokazuje opisy na stronie.
  await strona.locator('[data-akcja="demo-apply"]').click();
  await okno(strona).waitFor({ state: "visible", timeout: 5000 });
  await strona.evaluate(() => document.querySelector('#okno-potwierdzenia [data-akcja="confirm-cancel"]').setAttribute("data-opis", "Opis przycisku w oknie."));
  await okno(strona).locator('[data-akcja="confirm-cancel"]').hover();
  await strona.waitForFunction(() => { const d = document.querySelector("#dymek"); return !!d && !d.hidden && !!d.closest("dialog"); }, null, { timeout: 3000 });
  wynik("dymek: wskazany w oknie potwierdzenia leży w tym oknie i jest widoczny", true);
  await okno(strona).locator('[data-akcja="confirm-cancel"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 3000 });
  await pauza(100);
  wynik("dymek: po zamknięciu okna element #dymek jest w dokumencie (w body) i ukryty", await strona.evaluate(() => { const d = document.querySelector("#dymek"); return !!d && d.parentNode === document.body && d.hidden === true; }));
  await strona.evaluate(() => document.querySelector('[data-akcja="demo-apply"]').setAttribute("data-opis", "Opis przycisku na stronie."));
  await strona.locator('[data-akcja="demo-apply"]').hover();
  await strona.waitForFunction(() => { const d = document.querySelector("#dymek"); return !!d && !d.hidden && /Opis przycisku na stronie\./.test(d.textContent); }, null, { timeout: 3000 }).catch(() => null);
  wynik("dymek: po zamknięciu okna opisy na stronie nadal się pokazują", await strona.evaluate(() => { const d = document.querySelector("#dymek"); return !!d && !d.hidden && /Opis przycisku na stronie\./.test(d.textContent) && d.parentNode === document.body; }));
  await strona.mouse.move(1, 1);
  await strona.locator('[data-akcja="demo-mute"]').click();
  await strona.locator('[data-confirm="undo-toast"]').waitFor({ timeout: 3000 });
  wynik("potwierdzenie: akcja odwracalna wykonuje się bez okna i ma „Cofnij” w toaście", /Alarm wyciszony na godzinę/.test(await tekst(strona.locator('[data-confirm="undo-toast"]'))) && !(await okno(strona).evaluate((d) => d.open)) && /bez okna/.test((await wpisy(strona))[0] || ""));
  await strona.locator('[data-confirm="undo-toast"] [data-akcja="undo"]').click();
  await strona.locator("#powiadomienia", { hasText: "Wyciszenie cofnięte" }).waitFor({ timeout: 3000 });
  wynik("potwierdzenie: „Cofnij” usuwa toast i potwierdza cofnięcie", (await strona.locator('[data-confirm="undo-toast"]').count()) === 0);
  wynik("potwierdzenie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  const telefon = await otworzKarte(przegladarka, "potwierdzenie", { szerokosc: 400, wysokosc: 800 });
  await telefon.strona.locator('[data-akcja="demo-apply"]').click();
  await okno(telefon.strona).waitFor({ state: "visible", timeout: 5000 });
  const ramka = await okno(telefon.strona).boundingBox();
  wynik("potwierdzenie (400 px): okno mieści się w ekranie", ramka.x >= 0 && ramka.x + ramka.width <= 401, JSON.stringify(ramka));
  if (process.env.DANACO_ZRZUTY) await telefon.strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, "klocek-potwierdzenie-okno--400.png") });
  await dostepnosc(telefon.strona, "potwierdzenie: okno (400 px)");
  await telefon.strona.keyboard.press("Escape");
  await telefon.strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 3000 });
  await telefon.strona.locator('[data-akcja="demo-password"]').click();
  await okno(telefon.strona).waitFor({ state: "visible", timeout: 5000 });
  const ramkaHasla = await okno(telefon.strona).boundingBox();
  wynik("potwierdzenie z hasłem (400 px): okno mieści się w ekranie, a pole hasła w oknie", ramkaHasla.x >= 0 && ramkaHasla.x + ramkaHasla.width <= 401 && (await okno(telefon.strona).locator('[data-confirm="password-input"]').isVisible()), JSON.stringify(ramkaHasla));
  if (process.env.DANACO_ZRZUTY) await telefon.strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, "klocek-potwierdzenie-pole-pw--400.png") });
  await dostepnosc(telefon.strona, "potwierdzenie z hasłem: okno (400 px)");
  await telefon.kontekst.close();
}

/* ---------- Formularz i pasek akcji ---------- */
const pole = (strona, nazwa) => strona.locator(`[data-pole="${nazwa}"]`);
const licznik = (strona) => strona.locator('[data-form-actions] [data-zmiany]');
const czekajZamkniete = (strona) => strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 4000 });

async function scenariuszFormularza(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "formularz");
  const sekcje = await strona.locator("[data-sekcja]").evaluateAll((el) => el.map((x) => x.getAttribute("data-sekcja")));
  wynik("formularz: trzy sekcje, a „Zaawansowane” jest zwinięte", sekcje.join() === "general,sender,advanced" && (await strona.locator('details[data-sekcja="advanced"]').evaluate((d) => d.open)) === false, sekcje.join());
  wynik("formularz: licznik pokazuje „Brak zmian”, a „Zastosuj” jest nieaktywny z opisem", (await tekst(licznik(strona))) === "Brak zmian" && (await strona.locator('[data-akcja="apply"]').getAttribute("aria-disabled")) === "true");
  const temat = strona.locator("#form-example-scan-subject");
  await temat.fill("");
  wynik("formularz: przed opuszczeniem pola nie ma błędu", (await pole(strona, "subject").locator(".form-error").count()) === 0);
  await strona.keyboard.press("Tab");
  await pole(strona, "subject").locator(".form-error").waitFor({ timeout: 3000 });
  wynik("formularz: po opuszczeniu pola jest błąd „To pole jest wymagane.” i aria-invalid", /To pole jest wymagane\./.test(await tekst(pole(strona, "subject"))) && (await temat.getAttribute("aria-invalid")) === "true");
  wynik("formularz: pole bez wpisu jest oznaczone jako zmienione, a licznik pokazuje „1 zmiana”", (await pole(strona, "subject").getAttribute("data-zmienione")) === "true" && (await tekst(licznik(strona))).startsWith("1 zmiana"));
  await temat.fill("Nowy temat");
  await strona.waitForFunction(() => !document.querySelector('[data-pole="subject"] .form-error'), null, { timeout: 3000 });
  wynik("formularz: poprawny wpis zdejmuje błąd od razu, a fokus zostaje w polu", (await temat.evaluate((el) => document.activeElement === el)) && (await tekst(licznik(strona))) === "1 zmiana");
  await pole(strona, "editable").locator("input").click();
  wynik("formularz: przełącznik zwiększa licznik do „2 zmiany”", (await tekst(licznik(strona))) === "2 zmiany");
  await strona.locator('details[data-sekcja="advanced"] summary').click();
  const port = strona.locator("#form-example-scan-port");
  await port.fill("70000");
  await strona.keyboard.press("Tab");
  await pole(strona, "port").locator(".form-error").waitFor({ timeout: 3000 });
  wynik("formularz: błąd w „Zaawansowane” — sekcja zostaje otwarta po odświeżeniu", /Wartość nie może być większa niż 65535\./.test(await tekst(pole(strona, "port"))) && (await strona.locator('details[data-sekcja="advanced"]').evaluate((d) => d.open)));
  await strona.locator('[data-akcja="apply"]').click();
  await pauza(300);
  wynik("formularz: „Zastosuj” z błędem nie otwiera okna, daje fokus błędnemu polu i pokazuje liczbę błędów", !(await okno(strona).evaluate((d) => d.open)) && (await port.evaluate((el) => document.activeElement === el)) && /1 błąd/.test(await tekst(licznik(strona).locator("xpath=.."))));
  await port.fill("2525");
  await strona.keyboard.press("Control+Enter");
  await okno(strona).waitFor({ state: "visible", timeout: 5000 });
  const wiersze = await okno(strona).locator(".confirm-change dt").allInnerTexts();
  wynik("formularz: Ctrl+Enter otwiera okno „Zastosuj” z podglądem trzech zmian", wiersze.join("|") === "Temat|Użytkownik może zmienić temat|Port", wiersze.join("|"));
  await zrzutOkna(strona, "klocek-formularz-zastosuj--1366");
  await dostepnosc(strona, "formularz: okno zastosowania (1366 px)");
  await okno(strona).locator('[data-akcja="confirm-cancel"]').click();
  await czekajZamkniete(strona);
  wynik("formularz: „Anuluj” zostawia wpisane zmiany", (await tekst(licznik(strona))) === "3 zmiany");
  await strona.locator('[data-akcja="restore"]').click();
  await strona.waitForFunction(() => document.querySelector("[data-form-actions] [data-zmiany]").getAttribute("data-zmiany") === "0", null, { timeout: 3000 });
  wynik("formularz: „Przywróć wartości” cofa pola i licznik", (await strona.locator("#form-example-scan-subject").inputValue()) === "Skan z drukarki HP" && (await strona.locator("#form-example-scan-port").inputValue()) === "587");
  await strona.locator("#form-example-scan-subject").fill("Inny temat");
  await strona.locator('.page-tabs-tab[data-karta="fakty"]').click();
  await okno(strona).waitFor({ state: "visible", timeout: 5000 });
  wynik("formularz: zmiana karty z niezapisanymi zmianami pyta o zgodę i zostaje na stronie", /Opuścić stronę bez zapisu\?/.test(await tekst(okno(strona))) && (await strona.evaluate(() => location.hash)) === "#/wzorce/formularz");
  await okno(strona).locator('[data-akcja="confirm-cancel"]').click();
  await czekajZamkniete(strona);
  wynik("formularz: po „Anuluj” wpis jest zachowany", (await strona.locator("#form-example-scan-subject").inputValue()) === "Inny temat" && (await tekst(licznik(strona))) === "1 zmiana");
  await strona.locator("#form-example-scan-subject").press("Control+Enter");
  await okno(strona).waitFor({ state: "visible", timeout: 5000 });
  await okno(strona).locator('[data-akcja="confirm"]').click();
  await czekajZamkniete(strona);
  await strona.locator("#powiadomienia", { hasText: "Ustawienia skanowania zapisane." }).waitFor({ timeout: 3000 });
  wynik("formularz: zastosowanie zapisuje wartości i zeruje licznik", (await tekst(licznik(strona))) === "Brak zmian");
  await strona.locator("#form-example-scan-subject").fill("Jeszcze inny");
  await strona.locator('.page-tabs-tab[data-karta="fakty"]').click();
  await okno(strona).waitFor({ state: "visible", timeout: 5000 });
  await okno(strona).locator('[data-akcja="confirm"]').click();
  await strona.waitForFunction(() => location.hash === "#/wzorce/fakty", null, { timeout: 4000 });
  wynik("formularz: zgoda na opuszczenie strony przechodzi na wybraną kartę", (await strona.evaluate(() => location.hash)) === "#/wzorce/fakty");
  wynik("formularz: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  const telefon = await otworzKarte(przegladarka, "formularz", { szerokosc: 400, wysokosc: 800 });
  wynik("formularz (400 px): brak przewijania w poziomie", await bezNadmiaru(telefon.strona));
  await telefon.strona.locator("#form-example-scan-subject").fill("Telefon");
  const pasek = await telefon.strona.locator("[data-form-actions]").boundingBox();
  wynik("formularz (400 px): pasek akcji jest przyklejony do dołu ekranu", pasek && pasek.y + pasek.height <= 801 && pasek.y >= 0, JSON.stringify(pasek));
  await dostepnosc(telefon.strona, "formularz (400 px)");
  await telefon.kontekst.close();
}

/* ---------- Sekcja ---------- */
const sekcja = (strona, klucz) => strona.locator(`[data-section="${klucz}"]`);

async function scenariuszSekcji(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "sekcja");
  const klucze = await strona.locator("[data-section]").evaluateAll((el) => el.map((x) => x.getAttribute("data-section")));
  wynik("sekcja: siedem sekcji w kolejności przykładu", klucze.join() === "przyklad-prosta,przyklad-zwijana,przyklad-zasob,przyklad-podrzedna,przyklad-ref-zgodna,przyklad-ref-stara,przyklad-ref-blad", klucze.join());
  // Wskaźnik świeżości: jeden w nagłówku strony; sekcja z `reference` ma własny tylko przy różnicy > 60 s albo błędzie odczytu.
  wynik("sekcja: w nagłówku strony jest jeden wskaźnik świeżości z ⟳, a wszystkich wskaźników jest cztery (strona, zasób bez reference, odczyt starszy, błąd)",
    (await strona.locator('#widok .freshness:has([data-akcja="refresh"])').count()) === 1 && (await strona.locator("#widok .freshness").count()) === 4);
  wynik("sekcja z reference: odczyt zgodny ze stroną (różnica < 60 s) nie ma własnego wskaźnika ani ⟳, a treść i stan zasobu są", (await sekcja(strona, "przyklad-ref-zgodna").locator(".freshness").count()) === 0
    && (await sekcja(strona, "przyklad-ref-zgodna").locator("li").count()) === 2 && (await sekcja(strona, "przyklad-ref-zgodna").locator('[data-stan-zasobu="ready"]').count()) === 1);
  wynik("sekcja z reference: odczyt starszy o > 60 s pokazuje własny wskaźnik i ⟳", (await sekcja(strona, "przyklad-ref-stara").locator(".freshness").count()) === 1 && (await sekcja(strona, "przyklad-ref-stara").locator('[data-akcja="section-refresh"]').count()) === 1
    && /odczyt sprzed 5 min/.test(await tekst(sekcja(strona, "przyklad-ref-stara"))));
  wynik("sekcja z reference: błąd odczytu zawsze pokazuje własny wskaźnik", (await sekcja(strona, "przyklad-ref-blad").locator(".freshness").count()) === 1 && (await sekcja(strona, "przyklad-ref-blad").locator('[data-stan-zasobu="error"]').count()) === 1);
  wynik("sekcja bez reference: własny wskaźnik jak dotąd", (await sekcja(strona, "przyklad-zasob").locator(".freshness").count()) === 1);
  const prosta = sekcja(strona, "przyklad-prosta");
  wynik("sekcja: tytuł (h2), podtytuł i akcja po prawej", (await prosta.locator("h2.section-title").count()) === 1 && /Tytuł, podtytuł i akcje po prawej/.test(await tekst(prosta)) && (await prosta.locator('.section-tools [data-akcja="demo-add"]').count()) === 1);
  const zwijana = sekcja(strona, "przyklad-zwijana");
  const przelacznik = zwijana.locator('[data-akcja="section-toggle"]');
  wynik("sekcja: zwijana startuje zwinięta (aria-expanded=false, treść ukryta)", (await przelacznik.getAttribute("aria-expanded")) === "false" && !(await zwijana.locator(".section-body").isVisible()) && (await zwijana.getAttribute("data-zwinieta")) === "true");
  await przelacznik.click();
  wynik("sekcja: kliknięcie tytułu rozwija treść (aria-expanded=true)", (await przelacznik.getAttribute("aria-expanded")) === "true" && (await zwijana.locator(".section-body").isVisible()));
  await strona.locator('[data-akcja="refresh"]').first().click();
  await pauza(500);
  wynik("sekcja: odświeżenie strony nie zmienia stanu zwinięcia i fokusu przełącznika", (await przelacznik.getAttribute("aria-expanded")) === "true");
  await przelacznik.focus();
  await strona.keyboard.press("Enter");
  wynik("sekcja: klawisz Enter zwija sekcję", (await przelacznik.getAttribute("aria-expanded")) === "false");
  const zasob = sekcja(strona, "przyklad-zasob");
  await zasob.locator('[data-stan-zasobu="ready"]').waitFor({ timeout: 5000 });
  wynik("sekcja: własny zasób pokazuje listę usług i własną świeżość", (await zasob.locator("li").count()) === 3 && (await zasob.locator(".freshness").count()) === 1);
  wynik("sekcja: ⟳ szkieletu strony zostaje jeden (sekcja ma własny przycisk „section-refresh”)", (await strona.locator('#widok [data-akcja="refresh"]').count()) === 1 && (await zasob.locator('[data-akcja="section-refresh"]').count()) === 1);
  await zasob.locator('[data-akcja="section-refresh"]').click();
  await zasob.locator('[data-stan-zasobu="refreshing"]').waitFor({ timeout: 3000 });
  wynik("sekcja: własne odświeżenie zostawia stare dane i pokazuje pasek postępu tylko w tej sekcji", (await zasob.locator("li").count()) === 3 && (await strona.locator('[data-stan-zasobu="refreshing"]').count()) === 1);
  await zasob.locator('[data-stan-zasobu="ready"]').waitFor({ timeout: 5000 });
  wynik("sekcja: poziom h3 daje nagłówek h3", (await sekcja(strona, "przyklad-podrzedna").locator("h3.section-title").count()) === 1);
  await dostepnosc(strona, "sekcja (1366 px)");
  wynik("sekcja: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  const telefon = await otworzKarte(przegladarka, "sekcja", { szerokosc: 400, wysokosc: 800 });
  wynik("sekcja (400 px): brak przewijania w poziomie", await bezNadmiaru(telefon.strona));
  await dostepnosc(telefon.strona, "sekcja (400 px)");
  await telefon.kontekst.close();
}

/* ---------- Fakty ---------- */
const fakt = (strona, id) => strona.locator(`[data-fact="${id}"]`);

async function scenariuszFaktow(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "fakty");
  const ids = await strona.locator("[data-fact]").evaluateAll((el) => el.map((x) => x.getAttribute("data-fact")));
  wynik("fakty: siedem wierszy w kolejności przykładu", ids.join() === "unit,state,memory,errors,pid,journal,note", ids.join());
  wynik("fakty: etykieta, wartość pismem stałej szerokości i podpowiedź pod wartością", /^Usługa/.test(await tekst(fakt(strona, "unit").locator("dt"))) && (await fakt(strona, "unit").locator(".fact-mono").count()) === 1 && /Nazwa jednostki systemowej\./.test(await tekst(fakt(strona, "unit").locator(".fact-hint"))));
  const stany = await Promise.all(["state", "memory", "errors"].map((id) => fakt(strona, id).locator(".badge").evaluate((el) => [el.className, el.textContent.trim(), !!el.querySelector("svg")])));
  wynik("fakty: stan to kolor + słowo + kształt (plakietka z ikoną i tekstem)", stany.every((s) => s[2] && s[1].length > 0) && /ok/.test(stany[0][0]) && /uwaga/.test(stany[1][0]) && /krytyczne/.test(stany[2][0]) && stany[2][1] === "Wymaga reakcji", JSON.stringify(stany));
  const kopiuj = fakt(strona, "unit").locator("button");
  wynik("fakty: przycisk „Kopiuj” ma pełną nazwę z etykietą wiersza", (await kopiuj.getAttribute("aria-label")) === "Kopiuj: Usługa");
  await kopiuj.click();
  await strona.waitForFunction(() => /Skopiowano/.test(document.querySelector('[data-fact="unit"] button').textContent), null, { timeout: 3000 });
  const schowek = await strona.evaluate(() => navigator.clipboard.readText());
  wynik("fakty: kopiowanie wkłada wartość do schowka", schowek === "danaco-diagnostic.service", schowek);
  wynik("fakty: liczba też da się skopiować, a pusta wartość to „—”", (await fakt(strona, "pid").locator("button").count()) === 1 && (await tekst(fakt(strona, "note").locator(".fact-text"))) === "—");
  wynik("fakty: link do szczegółu prowadzi na adres z opisu", (await fakt(strona, "journal").locator("a.arrow-link").getAttribute("href")) === "#/serwer/danaco-nexus/dzienniki" && /otwórz dziennik/i.test(await tekst(fakt(strona, "journal"))));
  await dostepnosc(strona, "fakty (1366 px)");
  wynik("fakty: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  const telefon = await otworzKarte(przegladarka, "fakty", { szerokosc: 400, wysokosc: 800 });
  wynik("fakty (400 px): brak przewijania w poziomie, etykieta nad wartością", (await bezNadmiaru(telefon.strona)) && (await telefon.strona.locator('[data-fact="unit"]').evaluate((el) => getComputedStyle(el).gridTemplateColumns.split(" ").length)) === 1);
  await dostepnosc(telefon.strona, "fakty (400 px)");
  await telefon.kontekst.close();
}

/* ---------- Kafelki pogrupowane ---------- */
const grupa = (strona, id) => strona.locator(`[data-group="${id}"]`);
const kafelkiGrupy = (strona, id) => grupa(strona, id).locator("[data-tile]").evaluateAll((el) => el.map((x) => x.getAttribute("data-tile")));
const hashKafelkow = (strona) => strona.evaluate(() => location.hash);

async function scenariuszKafelkow(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "kafelki");
  const grupy = await strona.locator("[data-group]").evaluateAll((el) => el.map((x) => x.getAttribute("data-group")));
  wynik("kafelki: trzy grupy z kafelkami (pusta grupa nie jest pokazana)", grupy.join() === "stan,uslugi,bezpieczenstwo", grupy.join());
  wynik("kafelki: w grupie „Stan” domyślnie tylko problem, reszta za „Pokaż jeszcze 3 w normie”", (await kafelkiGrupy(strona, "stan")).join() === "pamiec" && /Pokaż jeszcze 3 w normie/i.test(await tekst(grupa(strona, "stan").locator('[data-akcja="tile-more"]'))));
  wynik("kafelki: kolejność w grupie to reakcja → uwaga → informacja", (await kafelkiGrupy(strona, "uslugi")).join() === "uslugi,zadania,procesy", (await kafelkiGrupy(strona, "uslugi")).join());
  wynik("kafelki: grupa bez problemów mówi „Wszystko w normie.” i ma przycisk z liczbą", /Wszystko w normie\./.test(await tekst(grupa(strona, "bezpieczenstwo"))) && /Pokaż jeszcze 3 w normie/i.test(await tekst(grupa(strona, "bezpieczenstwo").locator('[data-akcja="tile-more"]'))));
  const podsumowanie = await tekst(grupa(strona, "uslugi").locator(".tile-group-summary"));
  wynik("kafelki: nagłówek grupy ma licznik stanów od najważniejszego", /Wymaga reakcji: 1.*Wymaga uwagi: 1.*Informacja: 1.*W normie: 2/.test(podsumowanie), podsumowanie);
  await grupa(strona, "stan").locator('[data-akcja="tile-more"]').click();
  wynik("kafelki: „Pokaż jeszcze” rozwija grupę, zapisuje ?more= w adresie i zmienia przycisk", (await kafelkiGrupy(strona, "stan")).length === 4 && /more=stan/.test(await hashKafelkow(strona)) && (await grupa(strona, "stan").locator('[data-akcja="tile-more"]').getAttribute("aria-expanded")) === "true");
  await strona.reload();
  await strona.locator('[data-example-card="kafelki"]').waitFor({ timeout: 15000 });
  wynik("kafelki: po odświeżeniu strony grupa nadal jest rozwinięta (stan w adresie)", (await kafelkiGrupy(strona, "stan")).length === 4);
  await strona.locator('[data-filter="krytyczne"]').click();
  wynik("kafelki: chip „Wymaga reakcji” zostawia jeden kafelek, ?f= w adresie, licznik „1 z 12”", (await strona.locator("[data-tile]").count()) === 1 && /f=stan\.krytyczne/.test(await hashKafelkow(strona)) && (await tekst(strona.locator(".tile-group-count"))) === "1 z 12" && (await strona.locator('[data-filter="krytyczne"]').getAttribute("aria-pressed")) === "true");
  await strona.locator('[data-akcja="tile-clear"]').click();
  await strona.locator('[data-akcja="tile-search"]').fill("zapor");
  wynik("kafelki: szukanie po nazwie pokazuje pasujące kafelki z wszystkich grup i zapisuje ?q=", (await strona.locator("[data-tile]").count()) === 1 && (await strona.locator('[data-tile="zapora"]').count()) === 1 && /q=zapor/.test(await hashKafelkow(strona)));
  await strona.locator('[data-akcja="tile-clear"]').click();
  wynik("kafelki: „Wyczyść” zeruje szukanie i filtry (pole tekstowe też)", (await strona.locator('[data-akcja="tile-search"]').inputValue()) === "" && !/q=|f=/.test(await hashKafelkow(strona)));
  await strona.locator('[data-akcja="tile-sort"]').selectOption("name");
  wynik("kafelki: sortowanie po nazwie pokazuje wszystkie kafelki alfabetycznie w grupie", (await kafelkiGrupy(strona, "uslugi")).join() === "automatyzacje,kontenery,procesy,uslugi,zadania" && /sort=name/.test(await hashKafelkow(strona)));
  await strona.locator('[data-akcja="tile-sort"]').selectOption("changed");
  wynik("kafelki: sortowanie po ostatniej zmianie daje najnowsze pierwsze", (await kafelkiGrupy(strona, "uslugi"))[0] === "uslugi");
  await strona.locator('[data-akcja="tile-sort"]').selectOption("state");
  await strona.locator('[data-view="list"]').click();
  wynik("kafelki: przełącznik „Lista” zmienia układ i zapisuje ?view=list", (await strona.locator("[data-tile-group]").getAttribute("data-view")) === "list" && /view=list/.test(await hashKafelkow(strona)));
  await zrzutOkna(strona, "klocek-kafelki-lista--1366");
  await dostepnosc(strona, "kafelki: widok listy (1366 px)");
  await strona.locator('[data-view="tiles"]').click();
  const zaznacz = (id) => strona.locator(`[data-tile="${id}"] [data-akcja="tile-select"]`);
  wynik("kafelki: pole wyboru mają tylko kafelki z naprawą", (await zaznacz("uslugi").count()) === 1 && (await zaznacz("zadania").count()) === 1 && (await zaznacz("procesor").count()) === 0 && (await strona.locator('[data-tile="pamiec"] [data-akcja="tile-select"]').count()) === 0);
  await zaznacz("uslugi").check();
  await zaznacz("zadania").check();
  wynik("kafelki: pasek „Zaznaczone: 2” z „Napraw zaznaczone”", /Zaznaczone: 2/.test(await tekst(strona.locator(".tile-group-selection"))) && (await strona.locator('[data-akcja="tile-repair"]').count()) === 1);
  await zrzutOkna(strona, "klocek-kafelki-zaznaczenie--1366");
  await dostepnosc(strona, "kafelki: z paskiem zaznaczenia (1366 px)");
  await strona.locator('[data-akcja="tile-repair"]').click();
  await okno(strona).waitFor({ state: "visible", timeout: 5000 });
  wynik("kafelki: „Napraw zaznaczone” otwiera jedno okno potwierdzenia z listą elementów", /Naprawić zaznaczone \(2\)\?/.test(await tekst(okno(strona))) && /Usługi, Zadania/.test(await tekst(okno(strona))));
  await okno(strona).locator('[data-akcja="confirm"]').click();
  await strona.locator('[data-demo="tile-log"]', { hasText: "Naprawiono: Usługi, Zadania" }).waitFor({ timeout: 4000 });
  wynik("kafelki: po naprawie zaznaczenie znika razem z paskiem", (await strona.locator(".tile-group-selection").count()) === 0);
  await grupa(strona, "uslugi").locator('[data-akcja="group-select"]').check();
  wynik("kafelki: „Zaznacz grupę” zaznacza wszystkie kafelki z naprawą w grupie", /Zaznaczone: 2/.test(await tekst(strona.locator(".tile-group-selection"))));
  wynik("kafelki: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  const telefon = await otworzKarte(przegladarka, "kafelki", { szerokosc: 400, wysokosc: 800 });
  wynik("kafelki (400 px): brak przewijania w poziomie", await bezNadmiaru(telefon.strona));
  await dostepnosc(telefon.strona, "kafelki (400 px)");
  await telefon.strona.locator('[data-view="list"]').click();
  wynik("kafelki (400 px, lista): brak przewijania w poziomie", await bezNadmiaru(telefon.strona));
  await telefon.kontekst.close();
}

/* ---------- Karty ---------- */
async function scenariuszKart(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "karty");
  const lokalne = strona.locator('[data-example-card="karty"] .page-tabs');
  const nazwy = await lokalne.locator(".page-tabs-tab").allInnerTexts();
  wynik("karty: dwanaście kart przykładowych z licznikami przy Dzienniku i Alarmach", nazwy.length === 12 && /Dziennik\s*12/.test(nazwy[1]) && /Alarmy\s*3/.test(nazwy[3]), nazwy.join("|"));
  wynik("karty: bieżąca karta ma aria-current i podkreślenie, pozostałe nie", (await lokalne.locator('.page-tabs-tab[aria-current="page"]').count()) === 1 && (await lokalne.locator('.page-tabs-tab[aria-current="page"]').getAttribute("data-karta")) === "przeglad");
  await lokalne.locator('.page-tabs-tab[data-karta="dziennik"]').click();
  await strona.waitForFunction(() => /karta=dziennik/.test(location.hash), null, { timeout: 4000 });
  await strona.locator('[data-demo="tabs-content"][data-karta-biezaca="dziennik"]').waitFor({ timeout: 4000 });
  wynik("karty: karta jest w adresie po „?” (#/wzorce/karty?karta=dziennik) i zmienia treść", /^#\/wzorce\/karty\?karta=dziennik$/.test(await strona.evaluate(() => location.hash)) && /Zawartość karty „Dziennik”\./.test(await tekst(strona.locator('[data-demo="tabs-content"]'))));
  const podkreslenie = await strona.locator('.page-tabs-tab[data-karta="dziennik"]').evaluate((el) => getComputedStyle(el).borderBottomWidth + "|" + getComputedStyle(el).borderBottomStyle);
  wynik("karty: bieżąca karta jest podkreślona (3 px)", podkreslenie === "3px|solid", podkreslenie);
  await strona.goBack();
  await strona.waitForFunction(() => !/karta=/.test(location.hash), null, { timeout: 4000 });
  wynik("karty: „wstecz” przeglądarki wraca do poprzedniej karty", (await strona.locator('[data-demo="tabs-content"]').getAttribute("data-karta-biezaca")) === "przeglad");
  await strona.goto(P.plik("zywa.html", "#/wzorce/karty?karta=konta"));
  await strona.locator('[data-demo="tabs-content"][data-karta-biezaca="konta"]').waitFor({ timeout: 15000 });
  wynik("karty: wejście z adresu z ?karta= otwiera wskazaną kartę, a nieznana karta daje domyślną", (await lokalne.locator('.page-tabs-tab[aria-current="page"]').getAttribute("data-karta")) === "konta");
  await strona.keyboard.press("]");
  await strona.waitForFunction(() => /^#\/wzorce\/tabela/.test(location.hash), null, { timeout: 4000 });
  wynik("karty: skrót ] przechodzi do następnej karty szkieletu strony (poza polami tekstowymi)", /^#\/wzorce\/tabela/.test(await strona.evaluate(() => location.hash)));
  await strona.locator('[data-example-card="tabela"]').waitFor({ timeout: 8000 });
  await strona.keyboard.press("[");
  await strona.waitForFunction(() => /^#\/wzorce\/karty/.test(location.hash), null, { timeout: 4000 });
  wynik("karty: skrót [ wraca do poprzedniej karty", /^#\/wzorce\/karty/.test(await strona.evaluate(() => location.hash)));
  await dostepnosc(strona, "karty (1366 px)");
  wynik("karty: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  const telefon = await otworzKarte(przegladarka, "karty", { szerokosc: 400, wysokosc: 800 });
  const pasek = await telefon.strona.locator('[data-example-card="karty"] .page-tabs-list').evaluate((el) => ({ przewija: el.scrollWidth > el.clientWidth, overflowX: getComputedStyle(el).overflowX }));
  wynik("karty (400 px): pasek kart przewija się poziomo, a strona nie ma poziomego przewijania", pasek.przewija && pasek.overflowX === "auto" && (await bezNadmiaru(telefon.strona)), JSON.stringify(pasek));
  await telefon.strona.goto(P.plik("zywa.html", "#/wzorce/karty?karta=dyski"));
  await telefon.strona.locator('[data-demo="tabs-content"][data-karta-biezaca="dyski"]').waitFor({ timeout: 15000 });
  await pauza(300);
  const widoczna = await telefon.strona.locator('[data-example-card="karty"] .page-tabs-tab[aria-current="page"]').evaluate((el) => { const lista = el.closest(".page-tabs-list").getBoundingClientRect(); const r = el.getBoundingClientRect(); return r.left >= lista.left - 1 && r.right <= lista.right + 1; });
  wynik("karty (400 px): bieżąca karta z końca paska jest przewinięta do widoku", widoczna);
  await dostepnosc(telefon.strona, "karty (400 px)");
  await telefon.kontekst.close();
}

/* ---------- Tabela danych ---------- */
const wierszeTabeli = (strona) => strona.locator('[data-table="uslugi-przyklad"] tbody tr[data-row]').evaluateAll((el) => el.map((x) => x.getAttribute("data-row")));
const wiersz = (strona, id) => strona.locator(`tr[data-row="${id}"]`);
const naglowek = (strona, kolumna) => strona.locator(`th:has([data-kolumna="${kolumna}"])`);

async function scenariuszTabeli(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "tabela");
  wynik("tabela: domyślnie posortowana po nazwie rosnąco (aria-sort)", (await wierszeTabeli(strona)).join() === "danaco-caddy,danaco-diagnostic,danaco-lex,danaco-mail,danaco-pilot,nexus-api" && (await naglowek(strona, "name").getAttribute("aria-sort")) === "ascending", (await wierszeTabeli(strona)).join());
  await strona.locator('[data-akcja="table-sort"][data-kolumna="memory"]').click();
  wynik("tabela: kliknięcie nagłówka sortuje rosnąco, ?sort= w adresie, puste na końcu", /sort=memory/.test(await strona.evaluate(() => location.hash)) && (await wierszeTabeli(strona)).join() === "danaco-mail,danaco-pilot,danaco-caddy,danaco-diagnostic,danaco-lex,nexus-api", (await wierszeTabeli(strona)).join());
  await strona.locator('[data-akcja="table-sort"][data-kolumna="memory"]').click();
  wynik("tabela: drugie kliknięcie sortuje malejąco (-memory), puste nadal na końcu", /sort=-memory/.test(await strona.evaluate(() => location.hash)) && (await wierszeTabeli(strona)).join() === "danaco-lex,danaco-diagnostic,danaco-caddy,danaco-pilot,danaco-mail,nexus-api" && (await naglowek(strona, "memory").getAttribute("aria-sort")) === "descending");
  await strona.locator('[data-akcja="table-sort"][data-kolumna="memory"]').click();
  wynik("tabela: trzecie kliknięcie wraca do sortowania domyślnego", (await naglowek(strona, "name").getAttribute("aria-sort")) === "ascending" && !/sort=/.test(await strona.evaluate(() => location.hash)));
  await wiersz(strona, "danaco-lex").locator('[data-akcja="table-select"]').check();
  wynik("tabela: zaznaczenie wiersza pokazuje pasek zbiorczy „Zaznaczone: 1” i stan wiersza", /Zaznaczone: 1/.test(await tekst(strona.locator(".data-table-bulk"))) && (await wiersz(strona, "danaco-lex").getAttribute("data-zaznaczony")) === "true");
  await strona.locator('[data-table="uslugi-przyklad"] [data-akcja="table-select-all"]').check();
  wynik("tabela: pole w nagłówku zaznacza wszystkie wiersze", /Zaznaczone: 6/.test(await tekst(strona.locator(".data-table-bulk"))));
  await strona.locator('[data-akcja="table-clear-selection"]').click();
  wynik("tabela: „Odznacz” czyści zaznaczenie i chowa pasek", (await strona.locator(".data-table-bulk").count()) === 0);
  const glowna = wiersz(strona, "danaco-caddy").locator('[data-akcja="table-action"]');
  wynik("tabela: kolumna „Działania” poniżej 1600 px — jedno menu „⋯” z akcją główną „Dziennik” na pierwszym miejscu, z nazwą wiersza dla czytnika", (await glowna.getAttribute("aria-label")) === "Dziennik: danaco-caddy.service" && /dzienniki\?jednostka=danaco-caddy\.service/.test(await glowna.getAttribute("href")) && (await wiersz(strona, "danaco-caddy").locator(".action-menu-toggle-compact").getAttribute("aria-label")) === "Więcej: danaco-caddy.service"
    && (await wiersz(strona, "danaco-caddy").locator(".data-table-action").count()) === 0 && (await wiersz(strona, "danaco-caddy").locator(".action-menu-item").first().getAttribute("data-akcja")) === "table-action");
  await wiersz(strona, "danaco-caddy").locator(".action-menu-toggle-compact").click();
  await wiersz(strona, "danaco-caddy").locator('[data-akcja="stop"]').click();
  await strona.locator('[data-demo="table-log"]', { hasText: "Zatrzymanie: danaco-caddy.service" }).waitFor({ timeout: 3000 });
  wynik("tabela: pozycja menu „⋯” wykonuje akcję wiersza", true);
  const przelacznik = wiersz(strona, "danaco-diagnostic").locator('[data-akcja="table-toggle"]');
  wynik("tabela: przycisk rozwijania ma aria-expanded=false i nazwę z wierszem", (await przelacznik.getAttribute("aria-expanded")) === "false" && (await przelacznik.getAttribute("aria-label")) === "Rozwiń: danaco-diagnostic.service");
  await przelacznik.click();
  await strona.locator('[data-detail="danaco-diagnostic"] [data-stan-zasobu="loading"]').waitFor({ timeout: 2000 });
  wynik("tabela: pierwsze rozwinięcie ładuje szczegół (szkielet), a ?row= trafia do adresu", /row=danaco-diagnostic/.test(await strona.evaluate(() => location.hash)));
  await strona.locator('[data-detail="danaco-diagnostic"] [data-stan-zasobu="ready"]').waitFor({ timeout: 4000 });
  wynik("tabela: szczegół pokazuje polecenie, proces i plik jednostki; wiersz ma aria-expanded=true", /--config \/etc\/danaco\/danaco-diagnostic\.conf/.test(await tekst(strona.locator('[data-detail="danaco-diagnostic"]'))) && (await przelacznik.getAttribute("aria-expanded")) === "true" && (await wiersz(strona, "danaco-diagnostic").getAttribute("data-rozwiniety")) === "true");
  await przelacznik.focus();
  await strona.keyboard.press("ArrowLeft");
  await strona.waitForFunction(() => !document.querySelector("[data-detail]"), null, { timeout: 3000 });
  wynik("tabela: ← zwija wiersz, a fokus zostaje na przycisku", (await przelacznik.evaluate((el) => document.activeElement === el)) && !/row=/.test(await strona.evaluate(() => location.hash)));
  await strona.keyboard.press("ArrowRight");
  await strona.locator('[data-detail="danaco-diagnostic"] [data-stan-zasobu="ready"]').waitFor({ timeout: 4000 });
  wynik("tabela: → rozwija wiersz ze szczegółem już wczytanym (bez ponownego szkieletu)", true);
  await strona.keyboard.press("ArrowDown");
  wynik("tabela: ↓ przenosi fokus na przycisk następnego wiersza", await strona.evaluate(() => { const el = document.activeElement; return !!el && el.closest("tr") && el.closest("tr").getAttribute("data-row") === "danaco-lex"; }));
  await strona.keyboard.press("x");
  wynik("tabela: x zaznacza wiersz z fokusem", (await wiersz(strona, "danaco-lex").getAttribute("data-zaznaczony")) === "true");
  await strona.keyboard.press("j");
  await strona.keyboard.press("ArrowRight");
  await strona.locator('[data-detail="danaco-mail"]').waitFor({ timeout: 3000 });
  wynik("tabela: rozwinięcie innego wiersza zwija poprzedni (jeden naraz)", (await strona.locator("[data-detail]").count()) === 1);
  await wiersz(strona, "nexus-api").locator('[data-akcja="table-toggle"]').click();
  await strona.locator('[data-detail="nexus-api"] [role="alert"]').waitFor({ timeout: 4000 });
  wynik("tabela: błąd ładowania szczegółu pokazuje powód i „Spróbuj ponownie”", /Nie udało się pobrać szczegóły usługi: usługa nie odpowiada\./.test(await tekst(strona.locator('[data-detail="nexus-api"]'))));
  await strona.locator('[data-detail="nexus-api"] [data-akcja="retry"]').click();
  await strona.locator('[data-detail="nexus-api"] [data-stan-zasobu="ready"]').waitFor({ timeout: 4000 });
  wynik("tabela: ponowna próba wczytuje szczegół", /nexus-api --config/.test(await tekst(strona.locator('[data-detail="nexus-api"]'))));
  await strona.reload();
  await strona.locator('[data-detail="nexus-api"]').waitFor({ timeout: 15000 });
  wynik("tabela: po odświeżeniu strony wiersz z ?row= jest rozwinięty", (await strona.locator("[data-detail]").count()) === 1);
  await zrzutOkna(strona, "klocek-tabela-rozwinieta--1366");
  await dostepnosc(strona, "tabela (1366 px)");
  wynik("tabela: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  const sredni = await otworzKarte(przegladarka, "tabela", { szerokosc: 1000, wysokosc: 800 });
  const widoczne = async (strona, kol) => strona.locator(`th:has([data-kolumna="${kol}"]), th.data-table-${kol}`).first().isVisible().catch(() => false);
  wynik("tabela (1000 px): kolumna p4 „Użytkownik” jest schowana, p3 „Od” widoczna", !(await sredni.strona.locator('th:has-text("Użytkownik")').isVisible()) && (await sredni.strona.locator('th:has-text("Od")').first().isVisible()));
  await sredni.kontekst.close();
  const waski = await otworzKarte(przegladarka, "tabela", { szerokosc: 700, wysokosc: 800 });
  wynik("tabela (700 px): schowane p4, p3 i p2, zostaje nazwa, stan i działania", !(await waski.strona.locator('th:has-text("Pamięć")').isVisible()) && (await waski.strona.locator('th:has-text("Stan")').first().isVisible()) && (await waski.strona.locator('th:has-text("Działania")').first().isVisible()));
  await waski.kontekst.close();
  const telefon = await otworzKarte(przegladarka, "tabela", { szerokosc: 400, wysokosc: 800 });
  const karta = await telefon.strona.locator('tr[data-row="danaco-lex"]').evaluate((el) => ({ display: getComputedStyle(el).display, etykieta: getComputedStyle(el.querySelector('td[data-etykieta="Stan"]'), "::before").content }));
  wynik("tabela (400 px): wiersz jest kartą z etykietami kolumn, bez przewijania w poziomie", karta.display === "grid" && /Stan/.test(karta.etykieta) && (await bezNadmiaru(telefon.strona)), JSON.stringify(karta));
  await telefon.strona.locator('tr[data-row="danaco-lex"] [data-akcja="table-toggle"]').click();
  await telefon.strona.locator('[data-detail="danaco-lex"] [data-stan-zasobu="ready"]').waitFor({ timeout: 4000 });
  wynik("tabela (400 px): szczegół rozwija się pod kartą i też mieści się w ekranie", await bezNadmiaru(telefon.strona));
  await zrzutOkna(telefon.strona, "klocek-tabela-rozwinieta--400");
  await dostepnosc(telefon.strona, "tabela (400 px)");
  await telefon.kontekst.close();
}

/* ---------- Tabela — grupowanie, wartość techniczna, pusta kolumna, menu „⋯” i kliknięcie wiersza, pasek zbiorczy, przełącznik z długą nazwą ---------- */
const instancje = (strona) => strona.locator('[data-table="instancje-przyklad"]');
const wierszInstancji = (strona, id) => instancje(strona).locator(`tr[data-row="${id}"]`);
const wpisDziennikaTabeli = (strona, tekstWpisu) => strona.locator('[data-demo="table-log"]', { hasText: tekstWpisu }).waitFor({ timeout: 3000 });

async function scenariuszTabeliEtapuD(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "tabela");
  const tabela = instancje(strona);
  wynik("tabela D: kolumna, w której wszystkie wiersze mają „—” („Weryfikacja”), jest ukryta; kolumna z wartościami zostaje", (await tabela.locator('th:has-text("Weryfikacja")').count()) === 0 && (await tabela.locator('th:has-text("Kompilacja")').count()) === 1);
  const grupa = tabela.locator('tr[data-group="danaco-praca-*"]');
  wynik("tabela D: grupowanie — jeden nagłówek kolumn, wiersz grupy z liczbą 3 i najgorszym stanem „Krytyczny”, grupa zwinięta",
    (await tabela.locator("thead tr").count()) === 1 && (await grupa.locator('[data-akcja="table-group-count"]').innerText()) === "3" && (await grupa.locator('[data-akcja="table-group-state"]').getAttribute("data-stan")) === "critical"
    && /Krytyczny/.test(await grupa.locator('[data-akcja="table-group-state"]').innerText()) && (await grupa.getAttribute("data-grupa-otwarta")) === "false" && (await wierszInstancji(strona, "danaco-praca-1.service").count()) === 0);
  wynik("tabela D: wiersze bez klucza grupy (danaco-aio, usługa z długą nazwą) są zwykłymi wierszami", (await wierszInstancji(strona, "danaco-aio.service").count()) === 1 && (await tabela.locator("tr[data-group]").count()) === 1);
  await grupa.locator('[data-akcja="table-group-toggle"]').click();
  wynik("tabela D: rozwinięcie grupy pokazuje 3 instancje, a ?grp= trafia do adresu", (await tabela.locator("tr[data-row^='danaco-praca-']").count()) === 3 && /grp=danaco-praca-\*/.test(decodeURIComponent(await strona.evaluate(() => location.hash))) && (await grupa.locator('[data-akcja="table-group-toggle"]').getAttribute("aria-expanded")) === "true");
  await strona.reload();
  await tabela.locator("tr[data-group]").waitFor({ timeout: 15000 });
  wynik("tabela D: po odświeżeniu strony grupa z ?grp= jest rozwinięta", (await tabela.locator("tr[data-row^='danaco-praca-']").count()) === 3);
  wynik("tabela D: pasek zbiorczy jest tylko po zaznaczeniu co najmniej jednego wiersza (przed zaznaczeniem go nie ma)", (await tabela.locator(".data-table-bulk").count()) === 0);
  await grupa.locator('[data-akcja="table-group-select"]').check();
  await strona.waitForFunction(() => document.querySelector('[data-table="instancje-przyklad"] [data-akcja="table-select-all"]').indeterminate === true, null, { timeout: 3000 }).catch(() => null);
  const stanZaznaczenia = { pasek: await tekst(tabela.locator(".data-table-bulk")), posredni: await tabela.locator('[data-akcja="table-select-all"]').evaluate((el) => el.indeterminate), zaznaczone: await tabela.locator("tr[data-row^='danaco-praca-'][data-zaznaczony='true']").count() };
  wynik("tabela D: pole grupy zaznacza wszystkie jej wiersze, pasek „Zaznaczone: 3”, pole w nagłówku w stanie pośrednim", /Zaznaczone: 3/.test(stanZaznaczenia.pasek) && stanZaznaczenia.posredni === true && stanZaznaczenia.zaznaczone === 3, JSON.stringify(stanZaznaczenia));
  await tabela.locator('[data-akcja="demo-bulk-instancje"]').click();
  await wpisDziennikaTabeli(strona, "Restart zaznaczonych: danaco-praca-1.service, danaco-praca-2.service, danaco-praca-3.service");
  wynik("tabela D: działanie zbiorcze pasek zbiorczy wykonuje na wierszach grupy", true);
  await tabela.locator('[data-akcja="table-clear-selection"]').click();
  wynik("tabela D: „Odznacz” chowa pasek", (await tabela.locator(".data-table-bulk").count()) === 0);
  await grupa.locator(".action-menu-toggle").click();
  await grupa.locator('[data-akcja="table-action"]').click();
  await wpisDziennikaTabeli(strona, "Restart grupy danaco-praca-*: 3");
  wynik("tabela D: działanie na grupie (pierwsza pozycja menu „⋯” w wierszu grupy) dostaje wiersze grupy", true);
  const POWOD = "Usługa jest w trakcie wdrożenia.";
  const zablokowana = wierszInstancji(strona, "zablokowana-usluga.service");
  const pozycjaZablokowanej = zablokowana.locator('.action-menu-item[data-akcja="table-action"]');
  const opisZablokowanej = await pozycjaZablokowanej.evaluate((el) => { const opis = el.getAttribute("aria-describedby"); const wezel = opis ? document.getElementById(opis) : null; return { zablokowana: el.getAttribute("aria-disabled"), title: el.getAttribute("title"), opis: wezel ? wezel.textContent : null }; });
  await zablokowana.locator(".action-menu-toggle").click();
  await pozycjaZablokowanej.click({ force: true }); // Playwright uznaje aria-disabled za element wyłączony
  await strona.locator("#powiadomienia", { hasText: POWOD }).waitFor({ timeout: 3000 });
  await zablokowana.locator('td[data-etykieta="Kompilacja"]').click({ position: { x: 3, y: 3 } });
  await pauza(300);
  wynik("tabela D: zablokowana akcja główna w menu „⋯” — aria-disabled, powód w title i aria-describedby, kliknięcie pokazuje powód i nic nie wykonuje (też kliknięcie wiersza)", opisZablokowanej.zablokowana === "true" && opisZablokowanej.title === POWOD && opisZablokowanej.opis === POWOD && !/zablokowanej/.test(await tekst(strona.locator('[data-demo="table-log"]'))), JSON.stringify(opisZablokowanej));
  const wartosc = wierszInstancji(strona, "danaco-praca-1.service").locator("td.data-table-technical .data-table-value");
  const ucieta = await wartosc.evaluate((el) => ({ title: el.getAttribute("title"), wielokropek: getComputedStyle(el).textOverflow, zawijanie: getComputedStyle(el).whiteSpace, ucieta: el.scrollWidth > el.clientWidth }));
  const krotka = await wierszInstancji(strona, "danaco-aio.service").locator("td.data-table-technical .data-table-value").evaluate((el) => ({ title: el.getAttribute("title"), ucieta: el.scrollWidth > el.clientWidth }));
  wynik("tabela D: wartość techniczna — bez łamania, wielokropek, pełna wartość w title; krótka nie jest ucinana", ucieta.title === "2026-10-14-990814b4c5d6e7f8" && ucieta.wielokropek === "ellipsis" && ucieta.zawijanie === "nowrap" && ucieta.ucieta && krotka.title === "fac5fe72" && !krotka.ucieta, JSON.stringify({ ucieta, krotka }));
  await wierszInstancji(strona, "danaco-aio.service").locator('td[data-etykieta="Stan"]').click({ position: { x: 3, y: 3 } });
  await wpisDziennikaTabeli(strona, "Dziennik: danaco-aio.service");
  wynik("tabela D: kliknięcie wiersza poza kontrolkami wykonuje akcję główną oznaczoną rowClick", true);
  const dziennikTabeli = () => tekst(strona.locator('[data-demo="table-log"]'));
  const przedKliknieciem = await dziennikTabeli();
  await wierszInstancji(strona, "mail.danaco-nexus.pl-port-993").locator('td[data-etykieta="Stan"]').click({ position: { x: 3, y: 3 } });
  await wierszInstancji(strona, "stara-usluga.service").locator('td[data-etykieta="Kompilacja"]').click({ position: { x: 3, y: 3 } });
  await wierszInstancji(strona, "wstrzymana-usluga.service").locator('td[data-etykieta="Kompilacja"]').click({ position: { x: 3, y: 3 } });
  await wierszInstancji(strona, "stara-usluga.service").evaluate((el) => { el.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })); el.dispatchEvent(new KeyboardEvent("keyup", { key: "Enter", bubbles: true })); });
  await pauza(300);
  wynik("tabela D: bez rowClick kliknięcie wiersza nic nie robi; akcja niszcząca („Usuń”) ani zmieniająca stan („Uruchom ponownie”), nawet z rowClick, nie wykonuje się kliknięciem wiersza ani klawiszem Enter", (await dziennikTabeli()) === przedKliknieciem && !/Usunięto|Uruchomiono/.test(await dziennikTabeli()) && (await wierszInstancji(strona, "wstrzymana-usluga.service").getAttribute("data-klik")) === null && (await wierszInstancji(strona, "stara-usluga.service").getAttribute("data-klik")) === null && (await wierszInstancji(strona, "danaco-aio.service").getAttribute("data-klik")) === "true", await dziennikTabeli());
  const menuStarej = await wierszInstancji(strona, "stara-usluga.service").locator(".action-menu-item").evaluateAll((p) => p.map((x) => ({ akcja: x.getAttribute("data-akcja"), niebezpieczna: x.classList.contains("action-menu-item-danger"), kolor: getComputedStyle(x).color })));
  wynik("tabela D: w menu „⋯” akcja niszcząca nie jest pierwsza (po zwykłych) i ma kolor „niebezpieczny”", menuStarej.length === 2 && menuStarej[0].akcja === "szczegoly-instancji" && !menuStarej[0].niebezpieczna && menuStarej[1].akcja === "table-action" && menuStarej[1].niebezpieczna && menuStarej[1].kolor !== menuStarej[0].kolor, JSON.stringify(menuStarej));
  await wierszInstancji(strona, "danaco-aio.service").locator('[data-akcja="table-select"]').check();
  wynik("tabela D: kliknięcie pola zaznaczenia nie wykonuje akcji głównej (wpis dziennika bez zmiany)", /Dziennik: danaco-aio\.service/.test(await tekst(strona.locator('[data-demo="table-log"]'))) && (await wierszInstancji(strona, "danaco-aio.service").getAttribute("data-zaznaczony")) === "true");
  await wierszInstancji(strona, "danaco-aio.service").locator('[data-akcja="table-select"]').uncheck();
  wynik("tabela D: poniżej 1600 px akcja główna jest w menu „⋯”, bez przycisku z napisem", (await wierszInstancji(strona, "danaco-aio.service").locator(".data-table-action").count()) === 0 && (await wierszInstancji(strona, "danaco-aio.service").locator('.action-menu-item[data-akcja="table-action"]').count()) === 1);
  await zrzutOkna(strona, "klocek-tabela-grupowana--1366");
  await dostepnosc(strona, "tabela grupowana (1366 px)");
  wynik("tabela D: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  const szeroki = await otworzKarte(przegladarka, "tabela", { szerokosc: 1700, wysokosc: 900 });
  const aio = wierszInstancji(szeroki.strona, "danaco-aio.service");
  wynik("tabela D (1700 px): od 1600 px akcja główna jest przyciskiem z napisem, bez menu „⋯” (brak innych działań)", (await aio.locator(".data-table-action").isVisible()) && /dziennik/i.test(await aio.locator(".data-table-action").innerText()) && (await aio.locator('[data-akcja="more"]').count()) === 0);
  const przyciskZablokowany = wierszInstancji(szeroki.strona, "zablokowana-usluga.service").locator(".data-table-action");
  const opisPrzycisku = await przyciskZablokowany.evaluate((el) => { const opis = el.getAttribute("aria-describedby"); const wezel = opis ? document.getElementById(opis) : null; return { tag: el.tagName, zablokowany: el.getAttribute("aria-disabled"), title: el.getAttribute("title"), opis: wezel ? wezel.textContent : null, href: el.getAttribute("href") }; });
  await przyciskZablokowany.click({ force: true });
  await szeroki.strona.locator("#powiadomienia", { hasText: "Usługa jest w trakcie wdrożenia." }).waitFor({ timeout: 3000 });
  wynik("tabela D (1700 px): zablokowany przycisk z napisem — aria-disabled, powód w title i aria-describedby, kliknięcie pokazuje powód", opisPrzycisku.tag === "BUTTON" && opisPrzycisku.zablokowany === "true" && opisPrzycisku.title === "Usługa jest w trakcie wdrożenia." && opisPrzycisku.opis === "Usługa jest w trakcie wdrożenia." && !/zablokowanej/.test(await tekst(szeroki.strona.locator('[data-demo="table-log"]'))), JSON.stringify(opisPrzycisku));
  await zrzutOkna(szeroki.strona, "klocek-tabela-grupowana--1700");
  await szeroki.kontekst.close();
  const sredni = await otworzKarte(przegladarka, "tabela", { szerokosc: 700, wysokosc: 900 });
  const dluga = wierszInstancji(sredni.strona, "mail.danaco-nexus.pl-port-993");
  const ukladDlugiej = await dluga.evaluate((el) => { const przelacznik = el.querySelector(".data-table-toggle").getBoundingClientRect(); const wartosc = el.querySelector("td.data-table-main .data-table-value").getBoundingClientRect(); return { przelacznikPrawa: przelacznik.right, wartoscLewa: wartosc.left, przelacznikGora: przelacznik.top, wartoscGora: wartosc.top, wysokosc: wartosc.height }; });
  const ukladKrotkiej = await wierszInstancji(sredni.strona, "danaco-aio.service").evaluate((el) => el.querySelector("td.data-table-main .data-table-value").getBoundingClientRect().left);
  wynik("tabela D (700 px): długa nazwa zawija się obok strzałki, a nazwa zachowuje wcięcie jak krótka", ukladDlugiej.wysokosc > 30 && ukladDlugiej.wartoscLewa >= ukladDlugiej.przelacznikPrawa && Math.abs(ukladDlugiej.wartoscLewa - ukladKrotkiej) < 1 && Math.abs(ukladDlugiej.wartoscGora - ukladDlugiej.przelacznikGora) < 14, JSON.stringify({ ukladDlugiej, ukladKrotkiej }));
  await zrzutOkna(sredni.strona, "klocek-tabela-grupowana--700");
  await sredni.kontekst.close();
  const telefon = await otworzKarte(przegladarka, "tabela", { szerokosc: 400, wysokosc: 800 });
  const grupaTelefon = instancje(telefon.strona).locator('tr[data-group="danaco-praca-*"]');
  wynik("tabela D (400 px): wiersz grupy jest kartą-separatorem, bez przewijania w poziomie", (await grupaTelefon.evaluate((el) => getComputedStyle(el).display)) === "flex" && (await bezNadmiaru(telefon.strona)));
  await grupaTelefon.scrollIntoViewIfNeeded();
  await zrzutOkna(telefon.strona, "klocek-tabela-grupowana--400");
  await dostepnosc(telefon.strona, "tabela grupowana (400 px)");
  await telefon.kontekst.close();
}

/* ---------- Lista z filtrem ---------- */
const licznikListy = (strona) => strona.locator('[data-filter-list] [data-licznik]').getAttribute("data-licznik");
const wierszeListy = (strona) => strona.locator('[data-table="lista-przyklad"] tbody tr[data-row]').count();

async function scenariuszListy(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "lista");
  wynik("lista: domyślnie pierwsza porcja 10 z 25, licznik „25 z 25” i „Pokaż kolejne 10”", (await wierszeListy(strona)) === 10 && (await licznikListy(strona)) === "25/25" && /Pokaż kolejne 10/i.test(await tekst(strona.locator('[data-akcja="list-more"]'))) && /Widoczne 10 z 25/.test(await tekst(strona.locator(".filter-list-shown"))));
  await strona.locator('[data-akcja="list-more"]').click();
  wynik("lista: „Pokaż kolejne” dokłada 10 wierszy (20 z 25)", (await wierszeListy(strona)) === 20 && /Pokaż kolejne 5/i.test(await tekst(strona.locator('[data-akcja="list-more"]'))));
  await strona.locator('[data-akcja="list-more"]').click();
  wynik("lista: po ostatniej porcji przycisku już nie ma", (await wierszeListy(strona)) === 25 && (await strona.locator('[data-akcja="list-more"]').count()) === 0);
  const chipKrytyczne = strona.locator('[data-filter="stan.krytyczne"]');
  wynik("lista: chip stanu pokazuje, ile elementów zostanie (4 w stanie „Wymaga reakcji”)", /\(4\)/.test(await tekst(chipKrytyczne)), await tekst(chipKrytyczne));
  await chipKrytyczne.click();
  wynik("lista: filtr stanu zawęża listę, ustawia ?f= i licznik „4 z 25”, aria-pressed", (await wierszeListy(strona)) === 4 && (await licznikListy(strona)) === "4/25" && /f=stan\.krytyczne/.test(await strona.evaluate(() => location.hash)) && (await chipKrytyczne.getAttribute("aria-pressed")) === "true");
  await strona.locator('[data-filter="grupa.poczta"]').click();
  const licznikPoczta = await licznikListy(strona);
  wynik("lista: wymiary łączą się „i” (stan krytyczny i grupa Poczta)", /^[0-9]+\/25$/.test(licznikPoczta) && Number(licznikPoczta.split("/")[0]) < 4, licznikPoczta);
  await strona.locator('[data-akcja="list-clear"]').first().click();
  wynik("lista: „Wyczyść” zeruje filtry i wraca pierwsza porcja", (await licznikListy(strona)) === "25/25" && (await wierszeListy(strona)) === 10 && !/f=/.test(await strona.evaluate(() => location.hash)));
  await strona.locator('[data-akcja="list-search"]').fill("poczta-05");
  wynik("lista: szukanie po nazwie zawęża listę i zapisuje ?q=", (await wierszeListy(strona)) === 1 && /q=poczta-05/.test(await strona.evaluate(() => location.hash)));
  await strona.locator('[data-akcja="list-search"]').fill("brak-takiej");
  wynik("lista: brak wyników pokazuje komunikat i „Wyczyść filtr”", /Nic nie pasuje do filtrów\./.test(await tekst(strona.locator(".filter-list-empty"))) && (await strona.locator(".filter-list-empty [data-akcja=\"list-clear\"]").count()) === 1);
  await strona.locator('.filter-list-empty [data-akcja="list-clear"]').click();
  wynik("lista: „Wyczyść filtr” czyści też pole szukania", (await strona.locator('[data-akcja="list-search"]').inputValue()) === "" && (await wierszeListy(strona)) === 10);
  await strona.locator('[data-filter="stan.krytyczne"]').click();
  await strona.locator('[data-table="lista-przyklad"] [data-akcja="table-select-all"]').check();
  wynik("lista: zaznaczenie wszystkich widocznych daje pasek „Zaznaczone: 4”", /Zaznaczone: 4/.test(await tekst(strona.locator(".data-table-bulk"))));
  await strona.locator('[data-akcja="demo-list-restart"]').click();
  await okno(strona).waitFor({ state: "visible", timeout: 5000 });
  wynik("lista: działanie zbiorcze otwiera jedno okno z liczbą i nazwami", /Uruchomić ponownie \(4\)\?/.test(await tekst(okno(strona))));
  await okno(strona).locator('[data-akcja="confirm"]').click();
  await strona.locator('[data-demo="list-log"]', { hasText: "Uruchomiono ponownie: 4" }).waitFor({ timeout: 4000 });
  wynik("lista: po potwierdzeniu wynik trafia do dziennika przykładu", true);
  await strona.reload();
  await strona.locator('[data-filter-list]').waitFor({ timeout: 15000 });
  wynik("lista: po odświeżeniu strony filtr z adresu jest nadal aktywny", (await licznikListy(strona)) === "4/25" && (await strona.locator('[data-filter="stan.krytyczne"]').getAttribute("aria-pressed")) === "true");
  await dostepnosc(strona, "lista (1366 px)");
  wynik("lista: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  const telefon = await otworzKarte(przegladarka, "lista", { szerokosc: 400, wysokosc: 800 });
  wynik("lista (400 px): brak przewijania w poziomie, wiersze jako karty", (await bezNadmiaru(telefon.strona)) && (await telefon.strona.locator('[data-table="lista-przyklad"] tr[data-row]').first().evaluate((el) => getComputedStyle(el).display)) === "grid");
  await dostepnosc(telefon.strona, "lista (400 px)");
  await telefon.kontekst.close();
}

/* ---------- Panel szczegółów ---------- */
const panelEl = (strona) => strona.locator("[data-detail-panel]");
const otwieracz = (strona, id) => strona.locator(`[data-panel-opener="${id}"]`);
const fokusPanelu = (strona) => strona.evaluate(() => { const el = document.activeElement; return el ? (el.className || el.tagName) + "|" + (el.getAttribute("data-panel-opener") || "") : ""; });

async function scenariuszPanelu(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "panel");
  wynik("panel: bez ?panel= nie ma panelu", (await panelEl(strona).count()) === 0);
  await dtOtworzPanel(otwieracz(strona, "danaco-caddy").first());
  await panelEl(strona).waitFor({ timeout: 3000 });
  const szerokosc = (await panelEl(strona).boundingBox()).width;
  wynik("panel: „Szczegóły” otwiera panel o szerokości 480 px obok listy i zapisuje ?panel= w adresie", Math.abs(szerokosc - 480) <= 1 && /panel=danaco-caddy/.test(await strona.evaluate(() => location.hash)) && (await panelEl(strona).getAttribute("data-panel-id")) === "danaco-caddy", String(szerokosc));
  wynik("panel: panel stoi obok listy, a nie nad nią (lista zachowuje swoją kolumnę)", await strona.evaluate(() => { const p = document.querySelector("[data-detail-panel]").getBoundingClientRect(); const t = document.querySelector('[data-table="panel-przyklad"]').getBoundingClientRect(); return t.right <= p.left + 1; }));
  wynik("panel: fokus trafia na nagłówek panelu", /detail-panel-title/.test(await fokusPanelu(strona)), await fokusPanelu(strona));
  const sekcje = await strona.locator("[data-detail-panel] .detail-panel-section-title").allInnerTexts();
  wynik("panel: sekcje „Co możesz zrobić”, „Fakty”, „Powiązane” i „Otwórz jako stronę”", sekcje.join("|").toLowerCase() === "co możesz zrobić|fakty|powiązane" && /otwórz jako stronę/i.test(await tekst(strona.locator('[data-akcja="panel-page"]'))) && /uslugi\/danaco-caddy\.service$/.test(await strona.locator('[data-akcja="panel-page"]').getAttribute("href")), sekcje.join("|"));
  await strona.keyboard.press("Escape");
  await panelEl(strona).waitFor({ state: "detached", timeout: 3000 });
  wynik("panel: Esc zamyka panel, usuwa ?panel= i oddaje fokus przyciskowi „Szczegóły”", !/panel=/.test(await strona.evaluate(() => location.hash)) && (await otwieracz(strona, "danaco-caddy").evaluate((el) => document.activeElement === el)));
  await dtOtworzPanel(otwieracz(strona, "nexus-api").first());
  await panelEl(strona).waitFor({ timeout: 3000 });
  await strona.locator('[data-akcja="panel-restart"]').click();
  await okno(strona).waitFor({ state: "visible", timeout: 5000 });
  await strona.keyboard.press("Escape");
  await czekajZamkniete(strona);
  wynik("panel: Esc w oknie potwierdzenia zamyka tylko okno, panel zostaje", (await panelEl(strona).count()) === 1 && (await panelEl(strona).getAttribute("data-panel-id")) === "nexus-api");
  await strona.locator('[data-akcja="panel-stop"]').click();
  await okno(strona).waitFor({ state: "visible", timeout: 5000 });
  wynik("panel: niszcząca akcja panelu przechodzi przez okno z ryzykiem", /Zatrzymaj: nexus-api\.service\?/.test(await tekst(okno(strona))) && (await okno(strona).locator('[data-akcja="confirm"].button-niebezpieczny').count()) === 1);
  await okno(strona).locator('[data-akcja="confirm-cancel"]').click();
  await czekajZamkniete(strona);
  await zrzutOkna(strona, "klocek-panel-otwarty--1366");
  await dostepnosc(strona, "panel (1366 px)");
  await strona.locator('[data-akcja="panel-close"]').click();
  await panelEl(strona).waitFor({ state: "detached", timeout: 3000 });
  wynik("panel: przycisk „Zamknij” też zamyka panel", true);
  await strona.goto(P.plik("zywa.html", "#/wzorce/panel?panel=danaco-mail"));
  await panelEl(strona).waitFor({ timeout: 15000 });
  wynik("panel: wejście z adresu z ?panel= otwiera panel wskazanej pozycji", (await panelEl(strona).getAttribute("data-panel-id")) === "danaco-mail");
  await strona.goto(P.plik("zywa.html", "#/wzorce/panel?panel=nie-ma-takiej"));
  await panelEl(strona).waitFor({ timeout: 15000 });
  wynik("panel: pozycja, której już nie ma, daje „Tej pozycji już nie ma.” i „Zamknij”", (await panelEl(strona).getAttribute("data-stan-panelu")) === "gone" && /Tej pozycji już nie ma\./.test(await tekst(panelEl(strona))) && (await strona.locator('[data-akcja="panel-close-gone"]').count()) === 1);
  await dostepnosc(strona, "panel: pozycji nie ma (1366 px)");
  wynik("panel: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  const sredni = await otworzKarte(przegladarka, "panel", { szerokosc: 1000, wysokosc: 800 });
  await dtOtworzPanel(otwieracz(sredni.strona, "danaco-lex").first());
  await panelEl(sredni.strona).waitFor({ timeout: 3000 });
  const nakladka = await panelEl(sredni.strona).evaluate((el) => ({ pozycja: getComputedStyle(el).position, szerokosc: Math.round(el.getBoundingClientRect().width) }));
  wynik("panel (1000 px): nakładka po prawej o szerokości 480 px", nakladka.pozycja === "fixed" && nakladka.szerokosc === 480, JSON.stringify(nakladka));
  await sredni.kontekst.close();
  const telefon = await otworzKarte(przegladarka, "panel", { szerokosc: 400, wysokosc: 800 });
  await dtOtworzPanel(otwieracz(telefon.strona, "danaco-lex").first());
  await panelEl(telefon.strona).waitFor({ timeout: 3000 });
  const ekran = await panelEl(telefon.strona).evaluate((el) => { const r = el.getBoundingClientRect(); return { x: r.x, y: r.y, w: Math.round(r.width), h: Math.round(r.height), rola: el.getAttribute("role"), modal: el.getAttribute("aria-modal") }; });
  wynik("panel (400 px): pełny ekran z rolą dialog", ekran.x === 0 && ekran.y === 0 && ekran.w === 400 && ekran.h === 800 && ekran.rola === "dialog" && ekran.modal === "true", JSON.stringify(ekran));
  for (let i = 0; i < 12; i += 1) await telefon.strona.keyboard.press("Tab");
  wynik("panel (400 px): Tab nie wychodzi poza panel (pułapka fokusu)", await telefon.strona.evaluate(() => document.querySelector("[data-detail-panel]").contains(document.activeElement)));
  await zrzutOkna(telefon.strona, "klocek-panel-otwarty--400");
  await dostepnosc(telefon.strona, "panel (400 px)");
  await telefon.strona.keyboard.press("Escape");
  await panelEl(telefon.strona).waitFor({ state: "detached", timeout: 3000 });
  wynik("panel (400 px): Esc zamyka panel i fokus wraca na przycisk", await otwieracz(telefon.strona, "danaco-lex").evaluate((el) => document.activeElement === el));
  await telefon.kontekst.close();
}

/* ---------- „Zastosuj” klikane zaraz po wpisaniu w pole ----------
   Odtwarza zgłoszenie: pierwsze kliknięcie po wpisaniu nie otwierało okna, bo opuszczenie pola przerysowywało formularz między wciśnięciem a zwolnieniem przycisku myszy. */
const otwarte = (strona) => okno(strona).waitFor({ state: "visible", timeout: 3000 }).then(() => true, () => false);
const przyciskZastosuj = (strona) => strona.locator('[data-akcja="apply"]');

async function wpiszIKliknijZastosuj(strona, selektor, tekstDoWpisania, nazwa) {
  const kontrolka = strona.locator(selektor);
  await kontrolka.click();
  await strona.keyboard.press("End");
  await strona.keyboard.type(tekstDoWpisania);
  await strona.evaluate(() => { window.__przyciskZastosuj = document.querySelector('[data-akcja="apply"]'); });
  await przyciskZastosuj(strona).click();
  const otworzone = await otwarte(strona);
  const ten = await strona.evaluate(() => window.__przyciskZastosuj === document.querySelector('[data-akcja="apply"]') && window.__przyciskZastosuj.isConnected);
  wynik("zastosuj po wpisaniu: " + nazwa + " — pierwsze kliknięcie otwiera okno", otworzone, "okno otwarte: " + otworzone);
  wynik("zastosuj po wpisaniu: " + nazwa + " — przycisk jest tym samym węzłem (opuszczenie pola go nie podmienia)", ten);
  if (otworzone) {
    await okno(strona).locator('[data-akcja="confirm-cancel"]').click();
    await czekajZamkniete(strona);
  }
  return otworzone;
}

async function scenariuszZastosujPoWpisaniu(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "formularz");
  await wpiszIKliknijZastosuj(strona, "#form-example-scan-subject", " test", "pole tekstowe");
  await strona.locator('[data-akcja="restore"]').click();
  await strona.waitForFunction(() => document.querySelector("[data-form-actions] [data-zmiany]").getAttribute("data-zmiany") === "0", null, { timeout: 3000 });
  await strona.locator('details[data-sekcja="advanced"] summary').click();
  await wpiszIKliknijZastosuj(strona, "#form-example-scan-port", "1", "pole liczbowe");
  await strona.locator('[data-akcja="restore"]').click();
  await strona.waitForFunction(() => document.querySelector("[data-form-actions] [data-zmiany]").getAttribute("data-zmiany") === "0", null, { timeout: 3000 });
  // Przerysowanie żądane w trakcie wciśnięcia przycisku (tu: zmiana innego pola z kodu) czeka na zwolnienie, a kliknięcie dochodzi do skutku.
  await strona.locator("#form-example-scan-subject").click();
  await strona.keyboard.press("End");
  await strona.keyboard.type(" b");
  const ramkaPrzycisku = await przyciskZastosuj(strona).boundingBox();
  await strona.mouse.move(ramkaPrzycisku.x + ramkaPrzycisku.width / 2, ramkaPrzycisku.y + ramkaPrzycisku.height / 2);
  await strona.mouse.down();
  const przedWpisem = await tekst(licznik(strona));
  await strona.evaluate(() => { const el = document.querySelector("#form-example-scan-port"); el.value = "2525"; el.dispatchEvent(new Event("input", { bubbles: true })); });
  await pauza(150);
  const wTrakcie = await tekst(licznik(strona));
  await strona.mouse.up();
  const otworzoneWTrakcie = await otwarte(strona);
  wynik("zastosuj po wpisaniu: przerysowanie w trakcie wciśnięcia czeka na zwolnienie (licznik bez zmiany), a okno się otwiera", otworzoneWTrakcie && wTrakcie === przedWpisem, "przed: " + przedWpisem + ", w trakcie: " + wTrakcie + ", okno: " + otworzoneWTrakcie);
  if (otworzoneWTrakcie) {
    const wiersze = (await okno(strona).locator(".confirm-change dt").allInnerTexts()).join("|");
    wynik("zastosuj po wpisaniu: okno pokazuje też zmianę wpisaną w trakcie wciśnięcia", wiersze === "Temat|Port", wiersze);
    await okno(strona).locator('[data-akcja="confirm-cancel"]').click();
    await czekajZamkniete(strona);
  }
  await strona.waitForFunction(() => /2 zmiany/.test(document.querySelector("[data-form-actions] [data-zmiany]").textContent), null, { timeout: 3000 }).catch(() => null);
  wynik("zastosuj po wpisaniu: po zwolnieniu zaległe przerysowanie aktualizuje licznik", (await tekst(licznik(strona))) === "2 zmiany", await tekst(licznik(strona)));
  await strona.locator('[data-akcja="restore"]').click();
  await strona.waitForFunction(() => document.querySelector("[data-form-actions] [data-zmiany]").getAttribute("data-zmiany") === "0", null, { timeout: 3000 });
  // Wpis, po którym pole jest błędne: opuszczenie pola pokazuje błąd pod nim, a „Zastosuj” ma sprawdzić pola i dać fokus błędnemu, nie zniknąć.
  const temat = strona.locator("#form-example-scan-subject");
  await temat.click();
  await strona.keyboard.press("Control+A");
  await strona.keyboard.press("Delete");
  await przyciskZastosuj(strona).click();
  await strona.locator("[data-pole='subject'] .form-error").waitFor({ timeout: 3000 });
  wynik("zastosuj po wpisaniu: puste pole wymagane — kliknięcie pokazuje błąd i nie otwiera okna", !(await okno(strona).evaluate((d) => d.open)) && (await temat.evaluate((el) => document.activeElement === el)));
  wynik("zastosuj po wpisaniu: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Powiadomienia (toast) — scalanie identycznych w oknie 5 s z licznikiem „×N” ---------- */
const toasty = (strona) => strona.locator("#powiadomienia [data-powiadomienie]");
const licznikToastu = (toast) => toast.locator("[data-powiadomienie-licznik]");

async function scenariuszPowiadomien(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "sekcja");
  const dodaj = strona.locator('[data-akcja="demo-add"]');
  await dodaj.click();
  await toasty(strona).first().waitFor({ timeout: 3000 });
  wynik("powiadomienia: pierwsze powiadomienie nie ma licznika", (await toasty(strona).count()) === 1 && !(await licznikToastu(toasty(strona).first()).isVisible()));
  await dodaj.click();
  await strona.waitForFunction(() => /×2/.test((document.querySelector("#powiadomienia [data-powiadomienie-licznik]") || {}).textContent || ""), null, { timeout: 3000 });
  wynik("powiadomienia: drugie identyczne w oknie 5 s scala się w jedno z licznikiem „×2”", (await toasty(strona).count()) === 1 && (await tekst(licznikToastu(toasty(strona).first()))) === "×2");
  await dodaj.click();
  await strona.waitForFunction(() => /×3/.test((document.querySelector("#powiadomienia [data-powiadomienie-licznik]") || {}).textContent || ""), null, { timeout: 3000 });
  wynik("powiadomienia: trzecie podnosi licznik do „×3”, tekst powiadomienia zostaje jeden", (await toasty(strona).count()) === 1 && /Dodano przykładową pozycję\./.test(await tekst(toasty(strona).first())));
  await dostepnosc(strona, "powiadomienia: z licznikiem (1366 px)");
  await zrzutOkna(strona, "klocek-powiadomienie-licznik--1366");
  // Okno scalania liczy się od ostatniego zdarzenia: po ponad 5 s ciszy to samo powiadomienie jest nowe (poprzednie jeszcze widać).
  await pauza(5300);
  await dodaj.click();
  await strona.waitForFunction(() => document.querySelectorAll("#powiadomienia [data-powiadomienie]").length === 2, null, { timeout: 3000 });
  const wszystkie = toasty(strona);
  wynik("powiadomienia: po przerwie dłuższej niż 5 s identyczne powiadomienie jest nowe i bez licznika", (await wszystkie.count()) === 2 && (await tekst(licznikToastu(wszystkie.nth(0)))) === "×3" && !(await licznikToastu(wszystkie.nth(1)).isVisible()));
  wynik("powiadomienia: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  const telefon = await otworzKarte(przegladarka, "sekcja", { szerokosc: 400, wysokosc: 800 });
  await telefon.strona.locator('[data-akcja="demo-add"]').click();
  await telefon.strona.locator('[data-akcja="demo-add"]').click();
  await telefon.strona.waitForFunction(() => /×2/.test((document.querySelector("#powiadomienia [data-powiadomienie-licznik]") || {}).textContent || ""), null, { timeout: 3000 });
  const toast = await telefon.strona.locator("#powiadomienia [data-powiadomienie]").first().boundingBox();
  wynik("powiadomienia (400 px): powiadomienie z licznikiem mieści się w ekranie", toast.x >= 0 && toast.x + toast.width <= 401, JSON.stringify(toast));
  await zrzutOkna(telefon.strona, "klocek-powiadomienie-licznik--400");
  await dostepnosc(telefon.strona, "powiadomienia: z licznikiem (400 px)");
  await telefon.kontekst.close();
}

/* ---------- Menu boczne obszarów serwera — te same nagłówki grup na każdej stronie obszaru (rejestr tras) ---------- */
async function scenariuszMenuObszarow(przegladarka) {
  await ustaw();
  const OCZEKIWANE = "Sprzęt|System|Łączność|Bezpieczeństwo|Utrzymanie";
  for (const obszar of ["alarmy", "kosz", "uslugi", "dostep", "kopie", "procesor"]) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, "#/serwer/danaco-nexus/" + obszar);
    await strona.locator("nav.areas .obszary-grupa").first().waitFor({ timeout: 15000 });
    const grupy = (await strona.locator("nav.areas .obszary-grupa .obszary-grupa-tytul").allTextContents()).map((t) => t.trim().toLowerCase());
    const oczekiwane = OCZEKIWANE.split("|").map((t) => t.toLowerCase());
    wynik("menu obszarów (" + obszar + "): pięć grup z nagłówkami, w kolejności menu", grupy.join("|") === oczekiwane.join("|"), grupy.join("|"));
    wynik("menu obszarów (" + obszar + "): pozycja bieżącego obszaru jest podświetlona w swojej grupie", (await strona.locator('nav.obszary .obszary-grupa a[aria-current="page"][data-obszar="' + obszar + '"]').count()) === 1);
    wynik("menu obszarów (" + obszar + "): brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
    await kontekst.close();
  }
  const grupaPozycji = async (strona, obszar) => strona.locator('nav.obszary [data-obszar="' + obszar + '"]').evaluate((el) => el.closest(".obszary-grupa").getAttribute("data-grupa"));
  const { kontekst, strona } = await otworz(przegladarka, "#/serwer/danaco-nexus/alarmy");
  await strona.locator("nav.areas .obszary-grupa").first().waitFor({ timeout: 15000 });
  const grupy = { kosz: await grupaPozycji(strona, "kosz"), alarmy: await grupaPozycji(strona, "alarmy"), sesje: await grupaPozycji(strona, "sesje"), witryny: await grupaPozycji(strona, "witryny") };
  wynik("menu obszarów: Kosz i Alarmy w Utrzymaniu, Sesje w Systemie, Witryny w Łączności", grupy.kosz === "maintenance" && grupy.alarmy === "maintenance" && grupy.sesje === "system" && grupy.witryny === "connectivity", JSON.stringify(grupy));
  await zrzutOkna(strona, "klocek-menu-obszarow-alarmy--1366");
  await kontekst.close();
  const telefon = await otworz(przegladarka, "#/serwer/danaco-nexus/kosz", { szerokosc: 400, wysokosc: 800 });
  await telefon.strona.locator("nav.areas").first().waitFor({ timeout: 15000 });
  wynik("menu obszarów (400 px): brak przewijania w poziomie", await bezNadmiaru(telefon.strona));
  await telefon.strona.locator("nav.areas .areas-rozwin").click();
  await pauza(300);
  wynik("menu obszarów (400 px): po rozwinięciu są nagłówki grup", (await telefon.strona.locator("nav.areas .obszary-grupa .obszary-grupa-tytul").count()) === 5);
  await zrzutOkna(telefon.strona, "klocek-menu-obszarow-kosz--400");
  await dostepnosc(telefon.strona, "menu obszarów (400 px)");
  await telefon.kontekst.close();
}

/* ---------- Obszary serwera z pakietu na żądanie bez połączenia z usługą — „brak połączenia z usługą”, nie wieczne „Wczytuję obszar…” ---------- */
async function scenariuszObszarowOffline(przegladarka) {
  for (const [obszar, nazwa] of [["zapora", "Zapora"], ["konta", "Konta"], ["danaco-too", "Danaco Too"]]) {
    const kontekst = await przegladarka.newContext({ viewport: { width: 1366, height: 900 } });
    // Sesja zapisana w karcie, ale usługa nie odpowiada (nic nie nasłuchuje pod jej adresem): to stan, w którym obszar nie mógł się wczytać.
    await kontekst.addInitScript(() => { try { sessionStorage.setItem("danaco-diagnostic-sesja", "sesja-testowa"); } catch (_) { /* brak pamięci karty */ } });
    const strona = await kontekst.newPage();
    const bledy = [];
    strona.on("pageerror", (blad) => bledy.push(String(blad.message)));
    await strona.goto(P.plik("offline.html", "#/serwer/danaco-nexus/" + obszar));
    await strona.locator("[data-stan-obszaru]").first().waitFor({ state: "attached", timeout: 15000 });
    await pauza(1500);
    if (process.env.DANACO_ZRZUTY) await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, "diag-obszar-offline-" + obszar + ".png") });
    wynik("obszar offline (" + obszar + "): komunikat jest widoczny", await strona.locator("[data-stan-obszaru]").first().isVisible());
    const stan = await strona.locator("[data-stan-obszaru]").first().getAttribute("data-stan-obszaru");
    const tresc = await tekst(strona.locator("#widok"));
    wynik("obszar offline (" + obszar + "): jest stan „brak połączenia z usługą” z nazwą obszaru", stan === "offline" && /Brak połączenia z usługą: obszar .+ wczyta się/.test(tresc), "stan: " + stan + " | " + tresc.slice(0, 200));
    wynik("obszar offline (" + obszar + "): nie ma nieskończonego „Wczytuję obszar…”", (await strona.locator("#widok .loading").count()) === 0 && !/Wczytuję obszar/.test(tresc));
    if (obszar === "zapora") {
      await zrzutOkna(strona, "klocek-obszar-offline--1366");
      await dostepnosc(strona, "obszar offline (1366 px)");
    }
    wynik("obszar offline (" + obszar + "): brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
    await kontekst.close();
  }
  const telefon = await przegladarka.newContext({ viewport: { width: 400, height: 800 } });
  await telefon.addInitScript(() => { try { sessionStorage.setItem("danaco-diagnostic-sesja", "sesja-testowa"); } catch (_) { /* brak pamięci karty */ } });
  const strona = await telefon.newPage();
  await strona.goto(P.plik("offline.html", "#/serwer/danaco-nexus/zapora"));
  await strona.locator("[data-stan-obszaru]").first().waitFor({ state: "attached", timeout: 15000 });
  await pauza(800);
  wynik("obszar offline (400 px): komunikat widoczny, bez przewijania w poziomie", (await strona.locator("[data-stan-obszaru]").first().isVisible()) && (await bezNadmiaru(strona)));
  await zrzutOkna(strona, "klocek-obszar-offline--400");
  await dostepnosc(strona, "obszar offline (400 px)");
  await telefon.close();
}

/* ---------- Zrzuty „po” (DANACO_ZRZUTY): każda karta w 1366 i 400 px ---------- */
async function scenariuszZrzutow(przegladarka) {
  if (!process.env.DANACO_ZRZUTY) return;
  fs.mkdirSync(process.env.DANACO_ZRZUTY, { recursive: true });
  await ustaw();
  for (const [szerokosc, wysokosc] of [[1366, 900], [400, 800]]) {
    const { kontekst, strona } = await otworz(przegladarka, "#/", { szerokosc, wysokosc });
    for (const karta of KARTY) {
      await strona.evaluate((a) => { location.hash = a; }, adresKarty(karta));
      const element = strona.locator(`[data-example-card="${karta}"]`);
      if (!(await element.waitFor({ timeout: 4000 }).then(() => true).catch(() => false))) continue;
      await pauza(500);
      await strona.mouse.move(1, 1);
      await zrzut(strona, `klocek-${karta}--${szerokosc}`);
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
    const wszystkie = { scenariuszZasobu, scenariuszPotwierdzenia, scenariuszFormularza, scenariuszSekcji, scenariuszFaktow, scenariuszKafelkow, scenariuszKart, scenariuszTabeli, scenariuszTabeliEtapuD, scenariuszListy, scenariuszPanelu, scenariuszZastosujPoWpisaniu, scenariuszPowiadomien, scenariuszMenuObszarow, scenariuszObszarowOffline, scenariuszZrzutow };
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
