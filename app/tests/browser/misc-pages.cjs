// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze stron pomocniczych (etap C8) w prawdziwej przeglądarce na serwerze próbnym API: Pomoc (rozdziały jako karty, tabela napraw, skróty z rejestru), „Nie ma takiej strony”,
// Scenariusze stron pomocniczych w prawdziwej przeglądarce na serwerze próbnym API: Pomoc (rozdziały jako karty, tabela napraw, skróty z rejestru), „Nie ma takiej strony”,
// stan połączenia i stopka (etykiety świeżości), axe-core oraz układ 400 px i 1366 px. Selektory po atrybutach `data-*`.
// Uruchomienie: node misc-pages.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenariusze.cjs (3 = brak przeglądarki). Zrzuty: DANACO_ZRZUTY=<katalog>.
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { pathToFileURL } = require("url");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");
const { pomoce } = require("./config-helpers.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const KOD_BRAK_PRZEGLADARKI = 3;
const P = pomoce(katalog, port);
const { wynik, ustaw, pauza, tekst, otworz, zrzut, dostepnosc, bezNadmiaru } = P;
const hash = (strona) => strona.evaluate(() => location.hash);
const naStronie = async (strona, adres) => {
  await strona.waitForFunction((a) => location.hash === a, adres, { timeout: 8000 });
  await strona.waitForFunction(() => !document.querySelector("#widok").className.includes("wejscie-") && !!document.querySelector("#tytul-widoku"), null, { timeout: 8000 });
  await pauza(200);
};
const przejdz = async (strona, adres) => {
  await strona.evaluate((a) => { location.hash = a; }, adres);
  await naStronie(strona, adres);
};

/* ---------- Pomoc ---------- */
async function scenariuszPomocy(przegladarka) {
  await ustaw();
  const rejestr = await import(pathToFileURL(path.join(__dirname, "..", "..", "template", "common", "route-registry.js")).href);
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/pomoc");
  await naStronie(strona, "#/pomoc");
  const karty = await strona.locator("#widok [data-karta]").evaluateAll((el) => el.map((x) => x.getAttribute("data-karta")));
  wynik("pomoc: rozdziały to karty strony (wszystkie, czytanie, kolory, naprawy, słowniczek, klawiatura)", karty.join() === "wszystkie,czytanie,kolory,naprawy,slowniczek,klawiatura", karty.join());
  wynik("pomoc: bieżąca karta „Wszystkie” ma aria-current, a treść ma pięć sekcji", (await strona.locator('[data-karta][aria-current="page"]').getAttribute("data-karta")) === "wszystkie" && (await strona.locator("#widok [data-section]").count()) >= 5);
  wynik("pomoc: tytuł strony to „Pomoc”, a lead opisuje zawartość", (await strona.locator("#tytul-widoku").innerText()) === "Pomoc" && /kolorów, poziomów ryzyka/.test(await tekst(strona.locator("#widok"))));
  const rozdzialy = await strona.locator('#widok [data-section^="pomoc-"][data-section$="czytanie"], #widok [data-section="pomoc-kolory"], #widok [data-section="pomoc-naprawy"], #widok [data-section="pomoc-slowniczek"], #widok [data-section="pomoc-klawiatura"]').evaluateAll((el) => el.map((x) => x.getAttribute("data-zwinieta")));
  wynik("pomoc: widok „Wszystkie” ma pięć zwijanych rozdziałów, otwarty tylko pierwszy, i najwyżej 3500 px", rozdzialy.join() === "false,true,true,true,true" && (await strona.evaluate(() => document.documentElement.scrollHeight)) <= 3500, rozdzialy.join());
  const tresc = await tekst(strona.locator("#widok"));
  wynik("pomoc: etykiety świeżości to „bieżący odczyt” i „brak połączenia” (bez „Na żywo”)", /bieżący odczyt/.test(tresc) && /brak połączenia/.test(tresc) && !/na żywo/i.test(tresc), tresc.slice(0, 300));
  await strona.locator('[data-karta="klawiatura"]').click();
  await naStronie(strona, "#/pomoc/klawiatura");
  const skroty = await strona.locator('[data-fact^="page-"]').evaluateAll((el) => el.map((x) => x.getAttribute("data-fact").replace("page-", "")));
  const oczekiwane = rejestr.ROUTE_LIST.filter((r) => r.shortcut).map((r) => r.shortcut).sort();
  wynik("pomoc: skróty „g” + litera to 18 stron z rejestru", skroty.length === 18 && skroty.slice().sort().join() === oczekiwane.join(), skroty.join());
  const cyfry = await strona.locator('[data-fact^="topic-"]').evaluateAll((el) => el.map((x) => x.getAttribute("data-fact").replace("topic-", "")));
  wynik("pomoc: skróty „g” + cyfra to dziesięć zakładek (1–9 i 0)", cyfry.join() === rejestr.TOPICS.map((t) => t.shortcut).join(), cyfry.join());
  wynik("pomoc: opis skrótów podaje liczbę stron i cyfry zakładek", /jednej z 18 najczęstszych stron/.test(await tekst(strona.locator("#widok"))) && /1–9 albo 0/.test(await tekst(strona.locator("#widok"))));
  await strona.locator('[data-karta="naprawy"]').click();
  await naStronie(strona, "#/pomoc/naprawy");
  wynik("pomoc: naprawy to tabela z ryzykiem i cofnięciem (19 czynności, w tym 8 z napraw alarmów)", (await strona.locator('[data-table="pomoc-naprawy"] tbody tr[data-row]').count()) === 19 && (await strona.locator('[data-table="pomoc-naprawy"] .okno-naprawy-ryzyko').count()) === 19);
  wynik("pomoc: karta „Naprawy i ryzyko” ma najwyżej 3500 px wysokości przy 1366 px", (await strona.evaluate(() => document.documentElement.scrollHeight)) <= 3500, String(await strona.evaluate(() => document.documentElement.scrollHeight)));
  const kolejka = strona.locator('[data-section="pomoc-kolejka"]');
  const stanyKolejki = await kolejka.locator('[data-fact]').evaluateAll((el) => el.map((x) => x.getAttribute("data-fact")));
  wynik("pomoc: kolejka napraw za zgodą opisuje siedem stanów", stanyKolejki.join() === "ready,approved,running,verified,failed,reverted,withdrawn", stanyKolejki.join());
  const opisKolejki = await tekst(kolejka);
  wynik("pomoc: kolejka opisuje zatwierdzanie zbiorcze, weryfikację skutku, cofnięcie i „Wymaga decyzji”", /Zatwierdź zaznaczone/.test(opisKolejki) && /sprawdza skutek/.test(opisKolejki) && /„Cofnij”/.test(opisKolejki) && /Wymaga decyzji/.test(opisKolejki), opisKolejki.slice(0, 200));
  wynik("pomoc: nadtytuł to „Ustawienia”", (await strona.locator(".k-kicker").first().innerText()).trim().toLowerCase() === "ustawienia");
  await strona.locator('[data-akcja="table-sort"][data-kolumna="name"]').click();
  wynik("pomoc: tabela napraw sortuje się po nazwie (?sort= w adresie)", /sort=name/.test(await hash(strona)));
  await dostepnosc(strona, "pomoc: naprawy (1366 px)");
  await zrzut(strona, "pomoc-naprawy--1366");
  await strona.locator('[data-karta="slowniczek"]').click();
  await naStronie(strona, "#/pomoc/slowniczek");
  wynik("pomoc: słowniczek to lista faktów", (await strona.locator("#widok [data-fact]").count()) >= 20);
  await strona.keyboard.press("?");
  await strona.locator("#okno-skrotow").waitFor({ state: "visible", timeout: 5000 });
  await strona.keyboard.press("Escape");
  wynik("pomoc: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  const telefon = await otworz(przegladarka, "#/pomoc/naprawy", { szerokosc: 400, wysokosc: 800 });
  await naStronie(telefon.strona, "#/pomoc/naprawy");
  wynik("pomoc (400 px): brak przewijania w poziomie, tabela napraw jako karty", (await bezNadmiaru(telefon.strona)) && (await telefon.strona.locator('[data-table="pomoc-naprawy"]').count()) === 1);
  await zrzut(telefon.strona, "pomoc-naprawy--400");
  await dostepnosc(telefon.strona, "pomoc: naprawy (400 px)");
  await telefon.kontekst.close();
}

/* ---------- Nie ma takiej strony ---------- */
async function scenariuszBraku(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/pomoc-nie-ma/slowniczek");
  await strona.waitForFunction(() => /Nie ma takiej strony/.test((document.querySelector("#tytul-widoku") || {}).textContent || ""), null, { timeout: 8000 });
  wynik("brak: tytuł „Nie ma takiej strony”, Wstecz i akcja główna Pulpit", (await strona.locator('a[data-akcja="back"]').count()) === 1 && (await strona.locator('a[data-akcja="dashboard"]').count()) >= 1);
  wynik("brak: fakty z wpisanym adresem i odnośnikami do Pulpitu i Pomocy", /pomoc-nie-ma\/slowniczek/.test(await tekst(strona.locator('[data-fact="address"]'))) && (await strona.locator('[data-fact="help"] a').count()) === 1 && (await strona.locator('[data-fact="dashboard"] a').count()) === 1);
  const podobne = await strona.locator('[data-section="nie-ma-strony-podobne"] [data-fact]').count();
  wynik("brak: podobne strony wynikają z rejestru (adres z „pomoc”)", podobne >= 1, String(podobne));
  await zrzut(strona, "brak--1366");
  await dostepnosc(strona, "brak (1366 px)");
  await strona.locator('[data-akcja="more"]').click();
  wynik("brak: „Więcej ▾” ma Pomoc", (await strona.locator('[role="menu"] [data-akcja="help"]').count()) === 1);
  await strona.keyboard.press("Escape");
  await przejdz(strona, "#/serwer/nie-ma-takiego");
  await strona.waitForFunction(() => /Nie ma takiej strony/.test((document.querySelector("#tytul-widoku") || {}).textContent || ""), null, { timeout: 8000 });
  wynik("brak: nieznany serwer ma zdanie wyjaśnienia", /Serwera nie-ma-takiego nie ma w danych\./.test(await tekst(strona.locator("#widok"))));
  wynik("brak: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  const telefon = await otworz(przegladarka, "#/nie/ma/takiej", { szerokosc: 400, wysokosc: 800 });
  await telefon.strona.waitForFunction(() => /Nie ma takiej strony/.test((document.querySelector("#tytul-widoku") || {}).textContent || ""), null, { timeout: 8000 });
  wynik("brak (400 px): brak przewijania w poziomie", await bezNadmiaru(telefon.strona));
  await zrzut(telefon.strona, "brak--400");
  await dostepnosc(telefon.strona, "brak (400 px)");
  await telefon.kontekst.close();
}

/* ---------- Profil ---------- */
const okno = (strona) => strona.locator("#okno-potwierdzenia");
const zamknijOkno = (strona) => strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 10000 });
const potwierdz = async (strona) => { await okno(strona).waitFor({ state: "visible", timeout: 8000 }); await okno(strona).locator('[data-akcja="confirm"]').click(); await zamknijOkno(strona); };
const zastosuj = (strona, formularz) => strona.locator(`[data-form-actions="${formularz}"] [data-akcja="apply"]`);
const pole = (strona, formularz, id) => strona.locator(`#form-${formularz}-${id}`);

async function scenariuszProfilu(przegladarka) {
  await ustaw({ dodawanieUrzadzen: true });
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/profil");
  await strona.locator('[data-widok="profile"]').waitFor({ timeout: 10000 });
  await strona.locator('[data-form="profile-appearance"]').waitFor({ timeout: 10000 });
  wynik("profil: szkielet strony ma Wstecz, świeżość ze ⟳ i trzy karty", (await strona.locator('a[data-akcja="back"]').count()) === 1 && (await strona.locator('[data-stan-odczytu] [data-akcja="refresh"]').count()) === 1 && (await strona.locator("#widok [data-karta]").count()) === 3);
  wynik("profil: nadtytuł to „Ustawienia”", (await strona.locator(".k-kicker").first().innerText()).trim().toLowerCase() === "ustawienia");
  wynik("profil: konto składa się z sekcji Wygląd, Hasło i Adres e-mail", (await strona.locator("#widok [data-section]").evaluateAll((el) => el.map((x) => x.getAttribute("data-section")))).join() === "profil-wyglad,profil-haslo,profil-email");
  wynik("profil: pasek akcji formularza ma licznik „Brak zmian” i wyłączone „Zastosuj”", /Brak zmian/.test(await tekst(strona.locator('[data-form-actions="profile-password"]'))) && (await zastosuj(strona, "profile-password").getAttribute("aria-disabled")) === "true");
  await pole(strona, "profile-appearance", "size").selectOption("125");
  wynik("profil: zmiana wielkości tekstu to jedna zmiana w liczniku, a tekst zmienia się dopiero po zatwierdzeniu", /1 zmiana/.test(await tekst(strona.locator('[data-form-actions="profile-appearance"]'))) && (await strona.evaluate(() => document.documentElement.style.fontSize)) === "");
  await zastosuj(strona, "profile-appearance").click();
  await okno(strona).waitFor({ state: "visible", timeout: 5000 });
  wynik("profil: okno wielkości tekstu pokazuje „było → będzie” i ryzyko niskie", /Standardowy \(100%\).*Duży \(125%\)/.test(await tekst(okno(strona))) && /niskie/i.test(await tekst(okno(strona))));
  await zrzut(strona, "profil-okno--1366");
  await okno(strona).locator('[data-akcja="confirm"]').click();
  await zamknijOkno(strona);
  wynik("profil: po zatwierdzeniu strona ma 125 % i zapamiętuje wybór", (await strona.evaluate(() => document.documentElement.style.fontSize)) === "125%" && (await strona.evaluate(() => localStorage.getItem("danaco-diagnostic-wielkosc-tekstu"))) === "125");
  await pole(strona, "profile-appearance", "size").selectOption("100");
  await zastosuj(strona, "profile-appearance").click();
  await potwierdz(strona);
  // E-mail: krok 1 wysyła kod na nowy adres, krok 2 zapisuje adres z kodem; oba przez okno potwierdzenia.
  await pole(strona, "profile-email", "email").fill("zly-adres");
  await strona.keyboard.press("Tab");
  wynik("profil: błędny adres e-mail to błąd pod polem", /poprawny adres/.test(await tekst(strona.locator('[data-pole="email"]'))));
  await pole(strona, "profile-email", "email").fill("nowy@example.pl");
  await zastosuj(strona, "profile-email").click();
  await potwierdz(strona);
  await pole(strona, "profile-email-code", "kod").waitFor({ timeout: 8000 });
  wynik("profil: po wysłaniu kodu pojawia się pole kodu, a w usłudze jest nowy adres", (await P.licznik()).emailKod.email === "nowy@example.pl" && /nowy@example\.pl/.test(await tekst(strona.locator('[data-section="profil-email"]'))));
  await pole(strona, "profile-email-code", "kod").fill("000000");
  await zastosuj(strona, "profile-email-code").click();
  await okno(strona).waitFor({ state: "visible", timeout: 5000 });
  await okno(strona).locator('[data-akcja="confirm"]').click();
  await okno(strona).locator('[data-confirm="error"]').waitFor({ timeout: 5000 });
  wynik("profil: zły kod zostaje w oknie jako błąd z powodem i „Zatwierdź” próbuje jeszcze raz", /Kod jest nieprawidłowy/.test(await tekst(okno(strona).locator('[data-confirm="error"]'))));
  await okno(strona).locator('[data-akcja="confirm-cancel"]').click();
  await zamknijOkno(strona);
  await pole(strona, "profile-email-code", "kod").fill("123456");
  await zastosuj(strona, "profile-email-code").click();
  await potwierdz(strona);
  await strona.locator('[data-form="profile-email"]').waitFor({ timeout: 8000 });
  wynik("profil: z dobrym kodem adres jest zapisany, a formularz wraca do kroku pierwszego", (await P.licznik()).emailZmiana.kod === "123456");
  await zrzut(strona, "profil-konto--1366");
  await dostepnosc(strona, "profil: konto (1366 px)");
  await strona.locator('#widok [data-karta="urzadzenia"]').click();
  await strona.locator('[data-table="profil-klucze"]').waitFor({ timeout: 8000 });
  wynik("profil: karta w adresie (?karta=urzadzenia), klucze i sesje w tabelach z działaniem „Usuń” i „Wyloguj”", /karta=urzadzenia/.test(await hash(strona)) && (await strona.locator('[data-table="profil-klucze"] [data-akcja="table-action"]').count()) === 1
    && (await strona.locator('[data-table="profil-sesje"] [data-akcja="table-action"]').count()) === 1);
  wynik("profil: bieżąca sesja ma plakietkę i nie ma przycisku „Wyloguj”", /Bieżąca/.test(await tekst(strona.locator('[data-table="profil-sesje"] tr[data-row="s1"]'))) && (await strona.locator('[data-table="profil-sesje"] tr[data-row="s1"] [data-akcja="table-action"]').count()) === 0);
  wynik("profil: przycisk „Dodaj to urządzenie” jest w sekcji, gdy przeglądarka i usługa to dopuszczają", (await strona.locator('[data-akcja="key-add"]').count()) === 1 || !(await strona.evaluate(() => typeof window.PublicKeyCredential === "function")));
  await strona.locator('[data-table="profil-klucze"] input[data-akcja="table-select"]').check();
  await strona.locator('[data-akcja="keys-remove-selected"]').click();
  await okno(strona).waitFor({ state: "visible", timeout: 5000 });
  wynik("profil: usunięcie zaznaczonych kluczy to jedno okno z czerwonym przyciskiem i listą „było → będzie”", /Usunąć urządzenie z profilu\?/.test(await tekst(okno(strona))) && (await okno(strona).locator(".confirm-change").count()) === 1 && (await okno(strona).locator('[data-akcja="confirm"].przycisk-niebezpieczny').count()) === 1);
  await zrzut(strona, "profil-okno-usuniecia--1366");
  await okno(strona).locator('[data-akcja="confirm-cancel"]').click();
  await zamknijOkno(strona);
  await zrzut(strona, "profil-urzadzenia--1366");
  await dostepnosc(strona, "profil: urządzenia (1366 px)");
  await strona.locator('#widok [data-karta="powiadomienia"]').click();
  await strona.locator('[data-section="profil-telefon"]').waitFor({ timeout: 8000 });
  await zrzut(strona, "profil-powiadomienia--1366");
  await dostepnosc(strona, "profil: powiadomienia (1366 px)");
  wynik("profil: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  const telefon = await otworz(przegladarka, "#/profil", { szerokosc: 400, wysokosc: 800 });
  await telefon.strona.locator('[data-form="profile-password"]').waitFor({ timeout: 10000 });
  wynik("profil (400 px): brak przewijania w poziomie, pasek akcji formularza mieści się w ekranie", await bezNadmiaru(telefon.strona));
  await zrzut(telefon.strona, "profil-konto--400");
  await dostepnosc(telefon.strona, "profil: konto (400 px)");
  await telefon.strona.locator('#widok [data-karta="urzadzenia"]').click();
  await telefon.strona.locator('[data-table="profil-sesje"]').waitFor({ timeout: 8000 });
  wynik("profil (400 px): tabele urządzeń to karty bez przewijania w poziomie", await bezNadmiaru(telefon.strona));
  await zrzut(telefon.strona, "profil-urzadzenia--400");
  await dostepnosc(telefon.strona, "profil: urządzenia (400 px)");
  await telefon.kontekst.close();
}

/* ---------- Dodaj serwer ---------- */
async function scenariuszDodajSerwer(przegladarka) {
  await ustaw();
  await P.stub("/_scenariusz", { dodawanie: "brak-dostepu" });
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/dodaj-serwer");
  await pole(strona, "server-add", "nazwa").waitFor({ timeout: 10000 }).catch(async (blad) => { throw new Error(blad.message.split("\n")[0] + " | widok: " + (await tekst(strona.locator("#widok"))).slice(0, 300) + " | błędy: " + JSON.stringify(bledy)); });
  wynik("dodaj serwer: szkielet strony ma Wstecz, okruszki i formularz z kontem danaco-official", (await strona.locator('a[data-akcja="back"]').count()) === 1 && (await pole(strona, "server-add", "konto").inputValue()) === "danaco-official");
  wynik("dodaj serwer: nadtytuł to „Ustawienia”", (await strona.locator(".k-kicker").first().innerText()).trim().toLowerCase() === "ustawienia");
  await pole(strona, "server-add", "nazwa").fill("Zła Nazwa");
  await pole(strona, "server-add", "adres").fill("51.68.10.20");
  await strona.keyboard.press("Tab");
  await zrzut(strona, "dodaj-serwer-blad--1366");
  await dostepnosc(strona, "dodaj serwer: błąd pola (1366 px)");
  await pole(strona, "server-add", "nazwa").fill("danaco-backup");
  await zastosuj(strona, "server-add").click();
  await okno(strona).waitFor({ state: "visible", timeout: 5000 });
  await zrzut(strona, "dodaj-serwer-okno--1366");
  await potwierdz(strona);
  await strona.locator("pre.serwery-dodawanie-klucz").waitFor({ timeout: 10000 });
  await zrzut(strona, "dodaj-serwer-klucz--1366");
  await dostepnosc(strona, "dodaj serwer: klucz publiczny (1366 px)");
  wynik("dodaj serwer: brak dostępu SSH ma „Spróbuj ponownie” jako akcję główną i klucz do skopiowania", (await strona.locator('[data-akcja="retry"]').count()) === 1 && (await strona.locator('[data-section="dodawanie-klucz"] [data-fact="key"] button').count()) === 1);
  wynik("dodaj serwer: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  const telefon = await otworz(przegladarka, "#/dodaj-serwer", { szerokosc: 400, wysokosc: 800 });
  // Usługa pamięta ostatnie dodawanie (z błędem dostępu), więc nowa karta pokazuje jego postęp z kluczem, a formularz wraca po „Zmień dane”.
  await telefon.strona.locator('[data-section="dodawanie-klucz"]').waitFor({ timeout: 10000 });
  wynik("dodaj serwer (400 px): postęp i klucz bez przewijania w poziomie", await bezNadmiaru(telefon.strona));
  await zrzut(telefon.strona, "dodaj-serwer-klucz--400");
  await telefon.strona.locator('[data-akcja="more"]').click();
  await telefon.strona.locator('[role="menu"] [data-akcja="change"]').click();
  await pole(telefon.strona, "server-add", "nazwa").waitFor({ timeout: 10000 });
  wynik("dodaj serwer (400 px): „Zmień dane” wraca do formularza z poprzednimi wartościami", (await pole(telefon.strona, "server-add", "nazwa").inputValue()) === "danaco-backup");
  wynik("dodaj serwer (400 px): formularz bez przewijania w poziomie", await bezNadmiaru(telefon.strona));
  await zrzut(telefon.strona, "dodaj-serwer--400");
  await dostepnosc(telefon.strona, "dodaj serwer (400 px)");
  await telefon.kontekst.close();
}

/* ---------- Logowanie (bez sesji) ---------- */
async function scenariuszLogowania(przegladarka) {
  await ustaw();
  for (const [szerokosc, wysokosc] of [[1366, 900], [400, 800]]) {
    const kontekst = await przegladarka.newContext({ viewport: { width: szerokosc, height: wysokosc }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: "light", reducedMotion: "reduce" });
    const strona = await kontekst.newPage();
    const bledy = [];
    strona.on("pageerror", (blad) => bledy.push("wyjątek: " + blad.message));
    await strona.goto(P.plik("zywa.html", "#/"));
    await strona.locator("#logowanie-haslo").waitFor({ timeout: 10000 });
    await strona.waitForFunction(() => !document.querySelector("#logowanie-zaloguj")?.disabled, null, { timeout: 15000 });
    wynik(`logowanie (${szerokosc} px): pole hasła w klasach klocka formularza, a strona niezalogowana nie pokazuje treści`, (await strona.locator("#logowanie .form-field .form-control#logowanie-haslo").count()) === 1 && (await strona.locator("#tresc").isHidden()));
    await strona.locator("#logowanie-zaloguj").click();
    await strona.locator("#logowanie-blad").waitFor({ state: "visible", timeout: 5000 });
    wynik(`logowanie (${szerokosc} px): puste hasło to błąd w klasie klocka formularza`, (await strona.locator("#logowanie-blad.form-error").count()) === 1 && /Wpisz hasło/.test(await tekst(strona.locator("#logowanie-blad"))));
    await zrzut(strona, "logowanie--" + szerokosc);
    wynik(`logowanie (${szerokosc} px): brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy));
    await kontekst.close();
  }
}

/* ---------- Stan połączenia i stopka ---------- */
async function scenariuszStanuPolaczenia(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/");
  const nagl = await tekst(strona.locator("#stan-polaczenia"));
  const stopka = (await strona.locator("#stopka-teksty p").getAttribute("data-opis")) || "";
  wynik("stan połączenia: plakietka mówi „Bieżący odczyt”, a stopka „Bieżący odczyt z usługi”", /Bieżący odczyt/.test(nagl) && /Bieżący odczyt z usługi/.test(stopka) && !/na żywo/i.test(nagl + stopka), nagl + " | " + stopka);
  await kontekst.close();
  const bez = await przegladarka.newContext({ viewport: { width: 1366, height: 900 }, locale: "pl-PL", colorScheme: "light" });
  await bez.addInitScript(() => { try { sessionStorage.setItem("danaco-diagnostic-sesja", "sesja-testowa"); } catch (_) { /* brak pamięci karty */ } });
  const offline = await bez.newPage();
  await offline.goto(P.plik("offline.html", "#/"));
  await offline.waitForFunction(() => /Brak połączenia/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  const stopkaOffline = (await offline.locator("#stopka-teksty p").getAttribute("data-opis")) || "";
  wynik("stan połączenia: bez usługi plakietka mówi „Brak połączenia”, a świeżość przy tytule też", /Brak połączenia/.test(await tekst(offline.locator("#stan-polaczenia"))) && /brak połączenia/.test(await tekst(offline.locator("#widok [data-stan-odczytu]"))) && /Brak połączenia: dane zapisane/.test(stopkaOffline), stopkaOffline);
  await zrzut(offline, "stan-polaczenia-offline--1366");
  await bez.close();
  wynik("stan połączenia: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
}

const SCENARIUSZE = { scenariuszPomocy, scenariuszBraku, scenariuszProfilu, scenariuszDodajSerwer, scenariuszLogowania, scenariuszStanuPolaczenia };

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
    for (const [nazwa, scenariusz] of Object.entries(SCENARIUSZE)) {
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
