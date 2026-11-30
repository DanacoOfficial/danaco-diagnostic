// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze strony „Git” w prawdziwej przeglądarce: lista klonów obu serwerów (filtry, zaznaczanie, pobranie zmian), kolejka „Oczekuje na zatwierdzenie” z podglądem
// zmian, różnice obok siebie i scalone z podświetleniem, commit zaznaczonych plików z wiadomością, scalenie fast-forward i push do main z hasłem, cofnięcie czynności,
// odrzucenie z komentarzem, historia z wykresem gałęzi, gałęzie, porównanie, historia czynności, 400 px i axe-core.
// Odczyty i akcje wykonuje prawdziwy kod usługi na tymczasowych repozytoriach (serwer próbny Pythona, `tests/git_test_server.py`, adres w DANACO_GIT_SERWER).
// Uruchomienie: node git.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { dtKlikAkcje } = require("./data-table-helpers.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const GIT = process.env.DANACO_GIT_SERWER;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED|ERR_EMPTY|ERR_INCOMPLETE|ERR_NETWORK/;
const KOD_BRAK_PRZEGLADARKI = 3;
const HASLO = "probne-haslo-123";
const SERWER = "danaco-server";
const ZRZUTY = process.env.DANACO_ZRZUTY || null;
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}
const stub = (sciezka, tresc) => fetch(STUB + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) });
const gitSerwer = (sciezka, tresc) => fetch(GIT + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) }).then((r) => r.json());
const gitWyjscie = async (serwer, repo, ...args) => (await gitSerwer("/_git", { serwer, repo, args })).wyjscie;
const plik = (nazwa, trasa) => "file://" + path.join(katalog, nazwa) + (trasa || "");
const pauza = (ms) => new Promise((r) => setTimeout(r, ms));
const tekst = async (lokator) => (await lokator.innerText()).replace(/\s+/g, " ");
const bezNadmiaru = (strona) => strona.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);

function zrodloAxe() {
  const kandydaci = [process.env.AXE_CORE, path.join(process.env.NODE_PATH || "", "axe-core", "axe.min.js"),
    path.join(process.env.NODE_PATH || "", "@axe-core", "cli", "node_modules", "axe-core", "axe.min.js")];
  for (const sciezka of kandydaci) if (sciezka && fs.existsSync(sciezka)) return fs.readFileSync(sciezka, "utf8");
  return null;
}
const SKRYPT_SESJI = () => {
  try { sessionStorage.setItem("danaco-diagnostic-sesja", "sesja-testowa"); } catch (_) { /* brak pamięci karty */ }
};

async function otworz(przegladarka, trasa, opcje = {}) {
  const kontekst = await przegladarka.newContext({
    viewport: { width: opcje.szerokosc || 1366, height: opcje.wysokosc || 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: "light",
    permissions: ["clipboard-read", "clipboard-write"],
  });
  await kontekst.addInitScript(SKRYPT_SESJI);
  const strona = await kontekst.newPage();
  const bledy = [];
  strona.on("console", (m) => { if (["error", "warning"].includes(m.type()) && !IGNOROWANE_BLEDY.test(m.text())) bledy.push(m.text()); });
  strona.on("pageerror", (blad) => bledy.push("wyjątek: " + blad.message));
  await strona.goto(plik("zywa.html", trasa));
  await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  return { kontekst, strona, bledy };
}
async function zrzut(strona, nazwa) {
  if (ZRZUTY) await strona.screenshot({ path: path.join(ZRZUTY, "git-" + nazwa + ".png"), fullPage: true });
}
async function dostepnosc(strona, nazwa) {
  const axe = zrodloAxe();
  if (!axe) { console.log("POMIN  " + nazwa + ": brak biblioteki axe-core (ustaw AXE_CORE)"); return; }
  await strona.waitForFunction(() => !/wejscie-/.test(document.querySelector("#widok").className));
  await strona.evaluate(() => window.scrollTo(0, 0));
  await strona.mouse.move(1, 1);
  await strona.keyboard.press("Escape");
  await pauza(400);
  await strona.evaluate(axe);
  const naruszenia = await strona.evaluate(async () => (await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } })).violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")));
  wynik(nazwa + ": dostępność (axe-core)", naruszenia.length === 0, naruszenia.join("; "));
}
const widok = (strona) => strona.locator("#widok");
const potwierdzenie = (strona) => strona.locator("#okno-potwierdzenia[open]");
const tabela = (klucz) => '[data-table="' + klucz + '"]';
const wiersze = (strona, klucz) => strona.locator(tabela(klucz) + " tbody tr.data-table-row");
const sekcja = (strona, wzorzec) => strona.locator('section[data-section^="git-q-"]', { hasText: wzorzec });
const adresRepo = (serwer, id, karta, parametry) => `#/git/${serwer}.${id}` + (karta && karta !== "kolejka" ? `?karta=${karta}` : "") + (parametry || "");
const SEKCJA_ODRZUCENIA = 'section[data-section="git-q-galaz:feature/panel"]';

/* Okno potwierdzenia `confirm` (także z polem hasła): czeka na otwarcie i zwraca jego tekst. */
async function oknoGotowe(strona) {
  await potwierdzenie(strona).locator('[data-akcja="confirm"]').waitFor({ timeout: 15000 });
  return tekst(potwierdzenie(strona));
}

/* Potwierdza czynność: okno zamyka się samo i zostaje powiadomienie; hasło (jeśli podane) trafia do pola hasła okna. */
async function potwierdz(strona, haslo) {
  if (haslo !== undefined) await potwierdzenie(strona).locator('[data-confirm="password-input"]').fill(haslo);
  await potwierdzenie(strona).locator('[data-akcja="confirm"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 20000 });
  return tekst(strona.locator("#powiadomienia"));
}
async function anulujOkno(strona) {
  if (await potwierdzenie(strona).count()) {
    await potwierdzenie(strona).locator('[data-akcja="confirm-cancel"]').click();
    await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open);
  }
}

/* ---------- Lista klonów ---------- */
async function scenariuszListy(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/git");
  await wiersze(strona, "git-klony").first().waitFor({ timeout: 15000 });
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="git-klony"] tbody tr.data-table-row').length >= 4, null, { timeout: 15000 });
  const lista = await wiersze(strona, "git-klony").allInnerTexts();
  wynik("lista: cztery klony z obu serwerów", lista.length === 4, lista.map((w) => w.replace(/\s+/g, " ").slice(0, 60)).join(" | "));
  wynik("lista: nadtytuł to nazwa zakładki „Agenci”", (await strona.locator(".k-kicker").first().textContent()).trim().toLowerCase() === "agenci");
  const nazwy = lista.map((w) => w.replace(/\s+/g, " "));
  wynik("lista: klon ze zmianami pokazuje liczbę zmian i gałąź", nazwy.some((w) => /demo-app/.test(w) && /1 zmieniony, 1 nowy, 1 usunięty/.test(w) && /main/.test(w)), nazwy.join(" | "));
  wynik("lista: klon czysty jest oznaczony „Czysto”", nazwy.some((w) => /czysty/.test(w) && /Czysto/.test(w)));
  const oczekuje = await tekst(strona.locator('[data-section="git-oczekuje"]'));
  wynik("lista: sekcja „Oczekuje na zatwierdzenie” z klonami i liczbą pozycji", /demo-app/.test(oczekuje) && /git/.test(oczekuje) && /pozycj/.test(oczekuje), oczekuje.slice(0, 240));
  wynik("lista: klony posortowane — najpierw z największą liczbą oczekujących, czysty na końcu", /demo-app/.test(nazwy[0]) && /czysty/.test(nazwy[3]), nazwy.map((w) => w.slice(0, 20)).join(" | "));
  wynik("lista: filter-list z licznikiem „4 z 4”", (await strona.locator('[data-filter-list="git-lista"] [data-licznik]').getAttribute("data-licznik")) === "4/4");
  const skrot = await tekst(strona.locator(".header-strony-skrot"));
  wynik("lista: karta „W skrócie” z liczbami", /Klony 4/.test(skrot) && /Ze zmianami 3/.test(skrot), skrot);
  // Szukanie i filtr serwera.
  await strona.locator('[data-akcja="list-search"]').fill("robocze-nexus");
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="git-klony"] tbody tr.data-table-row').length === 1);
  wynik("lista: szukanie zawęża listę do klonu nexus, tekst w adresie", /nexus/.test(await tekst(wiersze(strona, "git-klony").first())) && /q=robocze-nexus/.test(decodeURIComponent(await strona.evaluate(() => location.hash))));
  await strona.locator('[data-filter-list="git-lista"] [data-akcja="list-clear"]').first().click();
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="git-klony"] tbody tr.data-table-row').length === 4);
  await strona.locator('[data-filter-list="git-lista"] [data-filter="serwer.danaco-nexus"]').click();
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="git-klony"] tbody tr.data-table-row').length === 2);
  wynik("lista: filtr serwera pokazuje dwa klony danaco-nexus, stan w adresie", /f=serwer\.danaco-nexus/.test(decodeURIComponent(await strona.evaluate(() => location.hash))));
  await strona.locator('[data-filter-list="git-lista"] [data-filter="serwer.danaco-nexus"]').click();
  await strona.locator('[data-filter-list="git-lista"] [data-filter="zmiany.tak"]').click();
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="git-klony"] tbody tr.data-table-row').length === 3);
  wynik("lista: filtr „Ze zmianami” zostawia trzy klony", true);
  await strona.locator('[data-filter-list="git-lista"] [data-akcja="list-clear"]').first().click();
  // Przejście do klonu z listy.
  await strona.locator(tabela("git-klony") + ' a[data-akcja="clone-open"]', { hasText: "git" }).first().click();
  await strona.waitForFunction(() => /#\/git\/danaco-server\.robocze-git/.test(location.hash));
  wynik("lista: nazwa klonu prowadzi do jego strony", true, await strona.evaluate(() => location.hash));
  wynik("lista: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszPobraniaZmian(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/git");
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="git-klony"] tbody tr.data-table-row').length >= 4, null, { timeout: 15000 });
  await wiersze(strona, "git-klony").nth(0).locator('[data-akcja="table-select"]').check();
  await wiersze(strona, "git-klony").nth(1).locator('[data-akcja="table-select"]').check();
  const pasek = strona.locator(tabela("git-klony") + " .data-table-bulk");
  wynik("lista: zaznaczanie pokazuje licznik i akcję „Pobierz zmiany”", (await pasek.getAttribute("data-zaznaczone")) === "2" && /Pobierz zmiany/i.test(await tekst(pasek)), await tekst(pasek));
  await pasek.locator('[data-akcja="bulk-fetch"]').click();
  await potwierdzenie(strona).locator('[data-akcja="confirm"]').waitFor({ timeout: 10000 });
  wynik("lista: jedno okno potwierdzenia dla zaznaczonych klonów", /\(2\)/.test(await tekst(potwierdzenie(strona))) && /Obejmie \(2\)/.test(await tekst(potwierdzenie(strona))), (await tekst(potwierdzenie(strona))).slice(0, 240));
  await potwierdzenie(strona).locator('[data-akcja="confirm"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 30000 });
  wynik("lista: pobranie zmian wykonane dla obu klonów, powiadomienie z liczbą", /Pobrano zmiany do klonów: 2/.test(await tekst(strona.locator("#powiadomienia"))), await tekst(strona.locator("#powiadomienia")));
  wynik("lista: po pobraniu zaznaczenie jest wyczyszczone", (await pasek.count()) === 0);
  wynik("lista: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Kolejka, podgląd zmian, różnice ---------- */
async function scenariuszKolejki(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, adresRepo(SERWER, "robocze-git", "kolejka"));
  await sekcja(strona, "feature/git").first().waitFor({ timeout: 15000 });
  const glowny = await tekst(widok(strona));
  wynik("kolejka: pozycje „Niezatwierdzone zmiany” i gałąź agenta", /Niezatwierdzone zmiany \(1\)/.test(glowny) && /Gałąź feature\/git/.test(glowny), glowny.slice(0, 300));
  wynik("kolejka: nadtytuł to nazwa zakładki „Agenci”", (await strona.locator(".k-kicker").first().textContent()).trim().toLowerCase() === "agenci");
  wynik("kolejka: gałąź agenta ma 3 commity przed origin/main i przycisk „Scal do main…”", /3 commity przed origin\/main/.test(glowny) && /Scal do main…/i.test(glowny), glowny.slice(0, 500));
  const karty = await strona.locator(".page-tabs-tab").allInnerTexts();
  wynik("kolejka: karty klonu (Do zatwierdzenia, Zmiany, Historia, Gałęzie, Porównanie, Czynności)", karty.length === 6 && /Do zatwierdzenia/.test(karty[0]) && /Czynności/.test(karty[5]), karty.join(" | "));
  await strona.locator('[data-akcja="queue-podglad"]').first().click();
  await strona.locator('[data-git="porownanie"]', { hasText: "Fast-forward" }).waitFor({ timeout: 15000 });
  const porownanie = await tekst(strona.locator('[data-git="porownanie"]'));
  wynik("kolejka: podgląd — commity i pliki gałęzi względem origin/main", /Dodaj odczyty/.test(porownanie) && /app\/reads\.py/.test(porownanie) && /Fast-forward możliwy/.test(porownanie), porownanie.slice(0, 300));
  await strona.locator('[data-akcja="plik-porownania"]', { hasText: "app/reads.py" }).click();
  await strona.locator('[data-git="diff"]').waitFor({ timeout: 15000 });
  const obok = await strona.locator('[data-git="diff"][data-tryb="obok"]').count();
  const dodane = await strona.locator('[data-git="diff"] [data-strona="nowa"]').count();
  wynik("kolejka: różnica nowego pliku obok siebie z dodanymi wierszami", obok === 1 && dodane >= 2, `obok=${obok} dodane=${dodane}`);
  await strona.locator('button[data-akcja="diff-scalony"]').click();
  await strona.locator('[data-git="diff"][data-tryb="scalony"]').first().waitFor({ timeout: 5000 });
  wynik("kolejka: przełącznik „Scalony” pokazuje jeden strumień z znakami +", (await strona.locator('[data-git="diff"] [data-wiersz="dodanie"]').count()) >= 2 && (await strona.locator('[data-git="znak"]', { hasText: "+" }).count()) >= 2);
  await zrzut(strona, "kolejka");
  await dostepnosc(strona, "kolejka");
  wynik("kolejka: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszRoznic(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, adresRepo(SERWER, "projekt-demo-app", "zmiany", "&panel=app/main.py"));
  await strona.locator('[data-git="diff"]').waitFor({ timeout: 15000 });
  const t = (await wiersze(strona, "git-zmiany").allInnerTexts()).map((w) => w.replace(/\s+/g, " "));
  wynik("zmiany: rodzaje (zmieniony, nowy, usunięty) i liczby wierszy", t.some((w) => /app\/main\.py/.test(w) && /Zmieniony/.test(w) && /\+1/.test(w)) && t.some((w) => /app\/nowy\.py/.test(w) && /Nowy/.test(w)) && t.some((w) => /docs\/guide\.md/.test(w) && /Usunięty/.test(w)), t.join(" | "));
  const roznica = await tekst(strona.locator('[data-git="roznica"]'));
  wynik("zmiany: różnica pliku z adresu (?panel=) pokazuje dodany wiersz", /print\('koniec'\)/.test(roznica), roznica.slice(0, 200));
  wynik("zmiany: dodany wiersz ma tło dodania (obok siebie)", (await strona.locator('[data-git="diff"] [data-strona="nowa"]').count()) >= 1);
  await strona.locator('a[data-akcja="plik-roznicy"]', { hasText: "docs/guide.md" }).first().click();
  await strona.waitForFunction(() => /panel=docs/.test(decodeURIComponent(location.hash)));
  await strona.locator('[data-git="diff"] [data-strona="stara"]').first().waitFor({ timeout: 15000 });
  wynik("zmiany: usunięty plik pokazuje usunięte wiersze (czerwone)", (await strona.locator('[data-git="diff"] [data-strona="stara"]').count()) >= 3);
  await strona.locator('a[data-akcja="plik-roznicy"]', { hasText: "app/nowy.py" }).first().click();
  await strona.waitForFunction(() => /panel=app\/nowy/.test(decodeURIComponent(location.hash)));
  await strona.locator('[data-git="diff"] [data-strona="nowa"]').first().waitFor({ timeout: 15000 });
  wynik("zmiany: nowy plik pokazuje same dodane wiersze", (await strona.locator('[data-git="diff"] [data-strona="stara"]').count()) === 0 && (await strona.locator('[data-git="diff"] [data-strona="nowa"]').count()) >= 1);
  await zrzut(strona, "zmiany");
  await dostepnosc(strona, "zmiany");
  wynik("zmiany: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Commit zaznaczonych plików, historia czynności i cofnięcie ---------- */
async function scenariuszCommitu(przegladarka) {
  const przed = await gitWyjscie(SERWER, "projekt-demo-app", "rev-parse", "HEAD");
  const { kontekst, strona, bledy } = await otworz(przegladarka, adresRepo(SERWER, "projekt-demo-app", "zmiany"));
  await strona.locator(tabela("git-zmiany")).waitFor({ timeout: 15000 });
  wynik("commit: bez zaznaczonych plików nie ma formularza, jest podpowiedź", (await strona.locator('[data-akcja="commit"]').count()) === 0 && /Zaznacz pliki/.test(await tekst(widok(strona))));
  await strona.locator(tabela("git-zmiany") + ' tr.data-table-row[data-row="app/main.py"] [data-akcja="table-select"]').check();
  const guzik = strona.locator('[data-akcja="commit"]');
  await guzik.waitFor({ timeout: 5000 });
  wynik("commit: po zaznaczeniu pliku jest formularz, przycisk czeka na wiadomość z podpowiedzi", /Zmień app\/main\.py/.test(await strona.locator("#git-wiadomosc").inputValue()));
  await strona.locator(tabela("git-zmiany") + ' tr.data-table-row[data-row="app/nowy.py"] [data-akcja="table-select"]').check();
  const wiadomosc = strona.locator("#git-wiadomosc");
  wynik("commit: wiadomość podpowiada temat dla dwóch plików", /Zmień 2 pliki/.test(await wiadomosc.inputValue()), await wiadomosc.inputValue());
  await wiadomosc.fill("Dodaj koniec i nowy moduł\n\nDrugi wiersz opisu.");
  wynik("commit: wiadomość zachowuje wpisany tekst po odświeżeniu widoku", (await wiadomosc.inputValue()).includes("Drugi wiersz opisu."));
  await guzik.click();
  const opis = await oknoGotowe(strona);
  wynik("commit: okno pokazuje pliki, gałąź, wiadomość ze stopką i ostrzeżenie o gałęzi chronionej",
    /M app\/main\.py/.test(opis) && /A app\/nowy\.py/.test(opis) && /Gałąź main/.test(opis) && /Co-Authored-By: Danaco Code CLI <support@danaco-group\.pl>/.test(opis) && /chronionej main/.test(opis), opis.slice(0, 600));
  wynik("commit: przygotowanie niczego nie zmienia", (await gitWyjscie(SERWER, "projekt-demo-app", "rev-parse", "HEAD")) === przed);
  await zrzut(strona, "okno-commit");
  const sukces = await potwierdz(strona);
  wynik("commit: wykonanie zwraca skutek zweryfikowany (rev-parse, wiadomość)", /Zatwierdzono 2 plików/.test(sukces) && /rev-parse i treść wiadomości zgodne/.test(sukces), sukces.slice(0, 300));
  const po = await gitWyjscie(SERWER, "projekt-demo-app", "rev-parse", "HEAD");
  const wiadomoscGita = await gitWyjscie(SERWER, "projekt-demo-app", "log", "-1", "--format=%B");
  wynik("commit: powstał jeden nowy commit z wymaganym ostatnim wierszem", po !== przed && wiadomoscGita.trim().split("\n").pop() === "Co-Authored-By: Danaco Code CLI <support@danaco-group.pl>", wiadomoscGita.slice(-120));
  wynik("commit: niezaznaczone zmiany zostały", (await gitWyjscie(SERWER, "projekt-demo-app", "status", "--porcelain")).trim() === "D docs/guide.md", await gitWyjscie(SERWER, "projekt-demo-app", "status", "--porcelain"));
  // Cofnięcie z karty „Czynności”.
  await strona.goto(plik("zywa.html", adresRepo(SERWER, "projekt-demo-app", "czynnosci")));
  await wiersze(strona, "git-czynnosci").first().waitFor({ timeout: 15000 });
  await dtKlikAkcje(strona.locator(tabela("git-czynnosci") + ' [data-akcja="table-action"]').first());
  const opisCofniecia = await oknoGotowe(strona);
  wynik("commit: cofnięcie z karty „Czynności” pokazuje pytanie i commit do odłączenia", /Cofnąć czynność/.test(opisCofniecia) && /Dodaj koniec i nowy moduł/.test(opisCofniecia), opisCofniecia.slice(0, 300));
  const cofnieto = await potwierdz(strona);
  wynik("commit: cofnięcie przywraca gałąź do rewizji sprzed commitu, pliki zostają", /przywrócona do/.test(cofnieto) && (await gitWyjscie(SERWER, "projekt-demo-app", "rev-parse", "HEAD")) === przed, cofnieto.slice(0, 200));
  // Historia czynności: oba wpisy, drugi nie ma już przycisku „Cofnij…”.
  await strona.goto(plik("zywa.html", adresRepo(SERWER, "projekt-demo-app", "czynnosci")));
  await strona.reload();
  await wiersze(strona, "git-czynnosci").first().waitFor({ timeout: 15000 });
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="git-czynnosci"] tbody tr.data-table-row').length >= 2, null, { timeout: 15000 });
  const czynnosci = (await wiersze(strona, "git-czynnosci").allInnerTexts()).map((w) => w.replace(/\s+/g, " "));
  wynik("czynności: historia ma cofnięcie i cofniętą czynność commit", czynnosci.length >= 2 && /Cofnięcie czynności/.test(czynnosci[0]) && /Commit/.test(czynnosci[1]) && /Cofnięta/.test(czynnosci[1]), czynnosci.join(" | "));
  await zrzut(strona, "czynnosci");
  wynik("commit: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Scalenie fast-forward i push do main z hasłem ---------- */
async function scenariuszZatwierdzaniaGalezi(przegladarka) {
  const tip = await gitWyjscie(SERWER, "robocze-git", "rev-parse", "feature/git");
  const { kontekst, strona, bledy } = await otworz(przegladarka, adresRepo(SERWER, "robocze-git", "kolejka"));
  await sekcja(strona, "Gałąź feature/git").waitFor({ timeout: 15000 });
  await sekcja(strona, "Gałąź feature/git").locator('[data-akcja="queue-merge"]').click();
  const opis = await oknoGotowe(strona);
  wynik("scalenie: okno pokazuje cel (main: stary → nowy), commity i fast-forward", new RegExp("main: [0-9a-f]{8} → " + tip.slice(0, 8)).test(opis) && /Dodaj testy/.test(opis) && /fast-forward/.test(opis), opis.slice(0, 500));
  const sukces = await potwierdz(strona);
  wynik("scalenie: main przesunięty do końca gałęzi i zweryfikowany", (await gitWyjscie(SERWER, "robocze-git", "rev-parse", "refs/heads/main")) === tip && /rev-parse refs\/heads\/main/.test(sukces), sukces.slice(0, 240));
  await sekcja(strona, "Gałąź main przed GitHubem").waitFor({ timeout: 15000 });
  const kolejka = await tekst(widok(strona));
  wynik("scalenie: kolejka pokazuje teraz push main (3 commity), gałąź agenta jest pokryta", /Gałąź main przed GitHubem/.test(kolejka) && !/Gałąź feature\/git/.test(kolejka), kolejka.slice(0, 300));
  await sekcja(strona, "Gałąź main przed GitHubem").locator('[data-akcja="queue-push"]').click();
  const push = await oknoGotowe(strona);
  wynik("push main: okno wymaga hasła i ostrzega o gałęzi chronionej", (await strona.locator('#okno-potwierdzenia[open] [data-confirm="password-input"]').count()) === 1 && (await strona.locator("#okno-akcji[open]").count()) === 0 && /gałąź chroniona/i.test(push) && /bez --force/.test(push), push.slice(0, 400));
  await zrzut(strona, "okno-push-main");
  await potwierdzenie(strona).locator('[data-confirm="password-input"]').fill("zle-haslo");
  await potwierdzenie(strona).locator('[data-akcja="confirm"]').click();
  await potwierdzenie(strona).locator('[data-confirm="error"]').waitFor({ timeout: 15000 });
  wynik("push main: złe hasło kończy się odmową w oknie, pole hasła puste, GitHub bez zmian", /nieprawidłowe/i.test(await tekst(potwierdzenie(strona))) && (await potwierdzenie(strona).locator('[data-confirm="password-input"]').inputValue()) === "" && (await gitWyjscie(SERWER, "robocze-git", "ls-remote", "origin", "refs/heads/main")).split("\t")[0] !== tip);
  await anulujOkno(strona);
  await sekcja(strona, "Gałąź main przed GitHubem").locator('[data-akcja="queue-push"]').click();
  await oknoGotowe(strona);
  const wypchniety = await potwierdz(strona, HASLO);
  wynik("push main: z hasłem wypchnięty, ls-remote zgodny z lokalnym main", (await gitWyjscie(SERWER, "robocze-git", "ls-remote", "origin", "refs/heads/main")).split("\t")[0] === tip && /ls-remote origin/.test(wypchniety), wypchniety.slice(0, 240));
  await anulujOkno(strona);
  await sekcja(strona, "Gałąź main przed GitHubem").waitFor({ state: "detached", timeout: 15000 });
  const koniec = await tekst(widok(strona));
  wynik("push main: z kolejki znika pozycja push; zostają tylko niezatwierdzone zmiany", /Niezatwierdzone zmiany \(1\)/.test(koniec) && !/Gałąź main przed GitHubem/.test(koniec), koniec.slice(0, 200));
  wynik("scalenie i push: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszPushaGaleziAgenta(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, adresRepo("danaco-nexus", "robocze-nexus", "kolejka"));
  await sekcja(strona, "Gałąź feature/nexus").waitFor({ timeout: 15000 });
  await sekcja(strona, "Gałąź feature/nexus").locator('[data-akcja="queue-push"]').click();
  const opis = await oknoGotowe(strona);
  wynik("push gałęzi agenta: bez hasła, niskie ryzyko", (await potwierdzenie(strona).locator('[data-confirm="password-input"]').count()) === 0 && /niskie/i.test(opis), opis.slice(0, 300));
  const sukces = await potwierdz(strona);
  const tip = await gitWyjscie("danaco-nexus", "robocze-nexus", "rev-parse", "feature/nexus");
  wynik("push gałęzi agenta: gałąź jest w zdalnym repozytorium", (await gitWyjscie("danaco-nexus", "robocze-nexus", "ls-remote", "origin", "refs/heads/feature/nexus")).split("\t")[0] === tip && /Gałąź feature\/nexus wypchnięta/.test(sukces), sukces.slice(0, 200));
  wynik("push gałęzi agenta: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Odrzucenie z komentarzem ---------- */
async function scenariuszOdrzucenia(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, adresRepo(SERWER, "projekt-demo-app", "kolejka"));
  const pozycja = strona.locator(SEKCJA_ODRZUCENIA);
  await pozycja.waitFor({ timeout: 15000 });
  await pozycja.locator('[data-akcja="queue-reject"]').click();
  await strona.locator("#git-odrzuc-galaz\\:feature\\/panel").fill("Panel nie ma testów — dopisz je.");
  await strona.locator('[data-akcja="reject-next"]').click();
  const opis = await oknoGotowe(strona);
  wynik("odrzucenie: okno pokazuje komentarz dla agenta", /Panel nie ma testów — dopisz je\./.test(opis) && /Odrzucić gałąź feature\/panel/.test(opis), opis.slice(0, 300));
  await potwierdz(strona);
  await strona.locator(SEKCJA_ODRZUCENIA).locator("text=Odrzucona").first().waitFor({ timeout: 15000 });
  const t = await tekst(strona.locator(SEKCJA_ODRZUCENIA));
  wynik("odrzucenie: pozycja ma stan „Odrzucona” i komentarz, bez „Scal do main…”", /Odrzucona/.test(t) && /Komentarz dla agenta: Panel nie ma testów/.test(t) && !/Scal do main…/.test(t), t.slice(0, 300));
  await zrzut(strona, "odrzucenie");
  await strona.locator(SEKCJA_ODRZUCENIA).locator('[data-akcja="queue-unreject"]').click();
  await oknoGotowe(strona);
  await potwierdz(strona);
  await strona.locator(SEKCJA_ODRZUCENIA).locator('[data-akcja="queue-reject"]').waitFor({ timeout: 15000 });
  wynik("odrzucenie: cofnięcie odrzucenia przywraca pozycję", true);
  wynik("odrzucenie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Historia z wykresem, gałęzie, porównanie ---------- */
async function scenariuszHistorii(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, adresRepo(SERWER, "projekt-demo-app", "historia"));
  await strona.locator('[data-git="commit"]').first().waitFor({ timeout: 15000 });
  const liczbaCommitow = await strona.locator('[data-git="commit"]').count();
  wynik("historia: commity wszystkich gałęzi z wykresem SVG", liczbaCommitow >= 6 && (await strona.locator('[data-git="commit"] svg[data-git="wykres"]').count()) === liczbaCommitow, `wierszy ${liczbaCommitow}`);
  const odnosniki = await strona.locator('[data-git="odnosnik"]').allInnerTexts();
  wynik("historia: odnośniki gałęzi i HEAD przy commitach", odnosniki.includes("main") && odnosniki.includes("feature/panel") && odnosniki.includes("origin/main"), odnosniki.join(", "));
  await strona.locator('[data-akcja="commit-open"]', { hasText: "Popraw panel" }).click();
  await strona.locator('[data-git="komunikat"]').waitFor({ timeout: 15000 });
  wynik("historia: szczegóły commitu z plikiem i przyciskiem „Cofnij commit…”", /Popraw panel/.test(await tekst(strona.locator('[data-git="komunikat"]'))) && (await strona.locator('[data-akcja="commit-revert"]').count()) === 1);
  await strona.locator('[data-akcja="commit-plik"]', { hasText: "app/panel.py" }).click();
  await strona.locator('[data-git="diff"]').waitFor({ timeout: 15000 });
  wynik("historia: różnica pliku w commicie (zmieniony wiersz, podświetlenie w wierszu)", (await strona.locator('[data-git="diff"] [data-git="zm"]').count()) >= 1, await tekst(strona.locator('[data-git="diff"]')).then((x) => x.slice(0, 120)));
  await zrzut(strona, "historia");
  await dostepnosc(strona, "historia");
  // Zakres: jedna gałąź.
  await strona.locator('[data-akcja="zakres-historii"]').selectOption("feature/panel");
  await strona.waitForFunction(() => /strona=feature\/panel/.test(decodeURIComponent(location.hash)));
  await strona.locator('[data-git="commit"]').first().waitFor();
  wynik("historia: zakres jednej gałęzi w adresie", (await strona.locator('[data-git="commit"]').count()) >= 3);
  wynik("historia: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszGalezi(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, adresRepo(SERWER, "projekt-demo-app", "galezie"));
  await wiersze(strona, "git-galezie").first().waitFor({ timeout: 15000 });
  const t = (await wiersze(strona, "git-galezie").allInnerTexts()).map((w) => w.replace(/\s+/g, " "));
  wynik("gałęzie: lokalne i zdalne z liczbami względem origin/main", t.some((w) => /feature\/panel/.test(w) && /↑2 ↓0/.test(w)) && t.some((w) => /agent\/porzadki/.test(w)) && t.some((w) => /origin\/main/.test(w) && /Główna/.test(w)), t.join(" | ").slice(0, 400));
  await dtKlikAkcje(strona.locator('a[data-porownaj]').first());
  await strona.locator('[data-git="porownanie"]', { hasText: "Fast-forward" }).waitFor({ timeout: 15000 });
  wynik("porównanie: gałąź agenta względem main z commitami, plikami i fast-forward", /commit(y|ów)? przed/.test(await tekst(strona.locator('[data-git="porownanie"]'))) && /Fast-forward możliwy/.test(await tekst(strona.locator('[data-git="porownanie"]'))), (await tekst(strona.locator('[data-git="porownanie"]'))).slice(0, 300));
  await strona.locator('[data-akcja="wybor-baza"]').selectOption("feature/panel");
  await strona.locator('[data-akcja="wybor-glowa"]').selectOption("agent/porzadki");
  await pauza(600);
  const rozjazd = await tekst(strona.locator('[data-git="porownanie"]'));
  wynik("porównanie: dwie gałęzie agentów rozjechane (bez fast-forward)", /Wymaga aktualizacji gałęzi/.test(rozjazd), rozjazd.slice(0, 300));
  await zrzut(strona, "porownanie");
  wynik("gałęzie i porównanie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Adres z innych stron: #/git/<nazwa>?katalog=<ścieżka klonu> ---------- */
async function scenariuszAdresuZKatalogu(przegladarka) {
  const sciezki = await (await fetch(GIT + "/_sciezki")).json();
  const klon = sciezki[SERWER]["projekt-demo-app"];
  let { kontekst, strona, bledy } = await otworz(przegladarka, "#/git/demo-app?katalog=" + encodeURIComponent(klon));
  await strona.waitForFunction(() => /#\/git\/danaco-server\.projekt-demo-app/.test(location.hash), null, { timeout: 15000 });
  await strona.locator(".page-tabs-tab").first().waitFor({ timeout: 15000 });
  wynik("adres z katalogiem: klon znaleziony po ścieżce i adres zastąpiony kanonicznym", !/katalog=/.test(await strona.evaluate(() => location.hash)), await strona.evaluate(() => location.hash));
  wynik("adres z katalogiem: otwiera się strona właściwego klonu", /demo-app/.test(await tekst(strona.locator("h1"))), await tekst(strona.locator("h1")));
  wynik("adres z katalogiem: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  ({ kontekst, strona, bledy } = await otworz(przegladarka, "#/git/demo-app?katalog=" + encodeURIComponent("/nie/ma/klonu")));
  await strona.locator(".message-krytyczne").waitFor({ timeout: 15000 });
  const t = await tekst(widok(strona));
  wynik("adres z katalogiem: nieznana ścieżka daje komunikat i link do listy", /Nie znaleziono klonu git w katalogu \/nie\/ma\/klonu/.test(t) && (await strona.locator('[data-akcja="lista-klonow"], a', { hasText: "Wróć do listy klonów" }).count()) >= 1, t.slice(0, 200));
  await kontekst.close();
  ({ kontekst, strona, bledy } = await otworz(przegladarka, "#/git/demo-app"));
  await strona.waitForFunction(() => /#\/git\/danaco-server\.projekt-demo-app/.test(location.hash), null, { timeout: 15000 });
  wynik("adres z samą nazwą: jedyny klon o tej nazwie jest znajdowany", true);
  await kontekst.close();
}

/* ---------- Telefon, błędy ---------- */
async function scenariuszTelefonu(przegladarka) {
  for (const [nazwa, trasa, selektor] of [["lista", "#/git", '[data-table="git-klony"] tbody tr.data-table-row'], ["kolejka", adresRepo(SERWER, "projekt-demo-app", "kolejka"), 'section[data-section^="git-q-"]'],
    ["zmiany", adresRepo(SERWER, "projekt-demo-app", "zmiany", "&panel=app/main.py"), '[data-git="diff"]'], ["historia", adresRepo(SERWER, "projekt-demo-app", "historia"), '[data-git="commit"]']]) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, trasa, { szerokosc: 400, wysokosc: 800 });
    await strona.locator(selektor).first().waitFor({ timeout: 15000 });
    await pauza(300);
    wynik(`telefon (${nazwa}): bez przewijania w poziomie`, await bezNadmiaru(strona), await strona.evaluate(() => document.documentElement.scrollWidth + " > " + window.innerWidth));
    await zrzut(strona, "telefon-" + nazwa);
    await dostepnosc(strona, `telefon (${nazwa})`);
    wynik(`telefon (${nazwa}): brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy));
    await kontekst.close();
  }
}

async function scenariuszBledow(przegladarka) {
  let { kontekst, strona, bledy } = await otworz(przegladarka, "#/git/danaco-server.nie-ma-takiego");
  await strona.locator('#widok [data-akcja="retry"]').first().waitFor({ timeout: 15000 });
  const t = await tekst(widok(strona));
  wynik("błąd: nieznany klon daje komunikat po polsku z ponowieniem", /Nie ma na tym serwerze repozytorium nie-ma-takiego/.test(t) && (await strona.locator('#widok [data-akcja="retry"]').count()) >= 1, t.slice(0, 240));
  await kontekst.close();
  ({ kontekst, strona, bledy } = await otworz(przegladarka, "#/git/zly-adres"));
  await strona.locator(".message-krytyczne").waitFor({ timeout: 15000 });
  wynik("błąd: niepoprawny adres klonu daje komunikat „Nie ma takiego klonu”", /Nie ma takiej strony|Nie ma takiego klonu/.test(await tekst(widok(strona))), (await tekst(widok(strona))).slice(0, 120));
  await kontekst.close();
}


async function czekajNaSerwerProbny() {
  for (let i = 0; i < 100; i += 1) {
    try { await fetch(STUB + "/api/zdrowie"); return; } catch (_) { await pauza(100); }
  }
  throw new Error("serwer próbny nie odpowiada");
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
    await czekajNaSerwerProbny();
    // Kolejność ma znaczenie: scenariusze zmieniające klony (commit, scalenie, push) idą po tych, które czytają ich początkowy stan.
    const wszystkie = { scenariuszListy, scenariuszKolejki, scenariuszRoznic, scenariuszHistorii, scenariuszGalezi, scenariuszOdrzucenia, scenariuszBledow, scenariuszAdresuZKatalogu, scenariuszTelefonu,
      scenariuszPobraniaZmian, scenariuszCommitu, scenariuszZatwierdzaniaGalezi, scenariuszPushaGaleziAgenta };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if (wybrane && !wybrane.includes(nazwa)) continue;
      const stanBazowy = JSON.parse(fs.readFileSync(path.join(katalog, "stan.json"), "utf8"));
      await stub("/_stan", stanBazowy);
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
  console.log(nieudane === 0 ? "\nWszystkie sprawdzenia przeszły." : `\nNieudane sprawdzenia: ${nieudane}.`);
  process.exitCode = nieudane === 0 ? 0 : 1;
})();
