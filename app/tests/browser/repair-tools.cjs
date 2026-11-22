// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Narzędzia napraw w prawdziwej przeglądarce na serwerze próbnym API: obszar Połączenia (test na żywo, „Napraw wszystkie” przez okno skutków,
// dziennik kroków i ponowny test), stan błędu testu, telefon i dostępność (axe). Każdy scenariusz otwiera własną kartę, a serwer próbny jest
// zerowany przed każdym. Uruchomienie: node repair-tools.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");
const { dtKlikAkcje } = require("./data-table-helpers.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED|ERR_EMPTY|ERR_INCOMPLETE|ERR_NETWORK/;
const KOD_BRAK_PRZEGLADARKI = 3;
const POLACZENIA = "#/serwer/danaco-nexus/polaczenia";
// Połączenia i Automatyzacje na klockach: tabele `data-table` z kluczem `<obszar>-<serwer>`, wiersze `tr[data-row]`, działania w kolumnie „Działania”.
const TABELA_POLACZEN = '[data-table="polaczenia-danaco-nexus"]';
const TABELA_SYNCHRONIZACJI = '[data-table="automatyzacje-synchronizacja-danaco-nexus"]';
const TABELA_AUTOMATYZACJI = '[data-table="automatyzacje-danaco-nexus"]';
const ZNACZNIKI_AXE = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}
const stub = (sciezka, tresc) => fetch(STUB + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) });
const licznik = () => fetch(STUB + "/_licznik").then((r) => r.json());
const plik = (nazwa, trasa) => "file://" + path.join(katalog, nazwa) + (trasa || "");
const pauza = (ms) => new Promise((r) => setTimeout(r, ms));
async function zrzut(strona, nazwa) {
  if (process.env.DANACO_ZRZUTY) await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, "narzedzia-" + nazwa + ".png"), fullPage: true });
}

function zrodloAxe() {
  const kandydaci = [process.env.AXE_CORE, path.join(process.env.NODE_PATH || "", "axe-core", "axe.min.js"),
    path.join(process.env.NODE_PATH || "", "@axe-core", "cli", "node_modules", "axe-core", "axe.min.js")];
  for (const sciezka of kandydaci) if (sciezka && fs.existsSync(sciezka)) return fs.readFileSync(sciezka, "utf8");
  return null;
}

async function otworz(przegladarka, trasa, opcje = {}) {
  const szerokosc = opcje.szerokosc || 1366;
  const kontekst = await przegladarka.newContext({ viewport: { width: szerokosc, height: szerokosc < 600 ? 800 : 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: opcje.schemat || "light" });
  await kontekst.addInitScript(() => { try { sessionStorage.setItem("danaco-diagnostic-sesja", "sesja-testowa"); } catch (_) { /* brak pamięci karty */ } });
  const strona = await kontekst.newPage();
  const bledy = [];
  strona.on("console", (m) => { if (["error", "warning"].includes(m.type()) && !IGNOROWANE_BLEDY.test(m.text())) bledy.push(m.text()); });
  strona.on("pageerror", (blad) => bledy.push("wyjątek: " + blad.message));
  await strona.goto(plik("zywa.html", trasa || "#/"));
  await strona.mouse.move(4, 300);
  await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  await czekajNaWidok(strona);
  return { kontekst, strona, bledy };
}
const czekajNaWidok = (strona) => strona.waitForFunction(() => document.querySelector("#tytul-widoku") && !/wejscie-/.test(document.querySelector("#widok").className), null, { timeout: 8000 });
const bezNadmiaru = (strona) => strona.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);

async function naruszeniaAxe(strona, axe, zakres) {
  await strona.mouse.move(4, 300);
  await pauza(400);
  await strona.evaluate(axe);
  return strona.evaluate(async ([znaczniki, selektor]) => (await window.axe.run({ include: [selektor] }, { runOnly: { type: "tag", values: znaczniki } }))
    .violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")), [ZNACZNIKI_AXE, zakres]);
}

async function scenariuszPolaczen(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, POLACZENIA);
  const tabela = strona.locator(TABELA_POLACZEN);
  await tabela.waitFor({ timeout: 10000 });
  const wiersze = tabela.locator("tr[data-row]");
  wynik("połączenia: test na żywo przy wejściu, 8 połączeń w tabeli", (await wiersze.count()) === 8 && (await licznik()).narzedzia.testy === 1, String(await wiersze.count()));
  const tunel = wiersze.filter({ hasText: "Tunel danaco-vrack" });
  wynik("połączenia: niedziałający tunel ma stan, wynik i przycisk Napraw", /Nie działa/.test(await tunel.innerText()) && (await tunel.locator('[data-akcja="table-action"][aria-label^="Napraw: Tunel"]').count()) === 1, await tunel.innerText());
  const komputer = wiersze.filter({ hasText: "Komputer właściciela" });
  wynik("połączenia: połączenie bez automatu ma radę zamiast przycisku", /WireGuard/.test(await komputer.innerText()) && (await komputer.locator('[data-akcja="table-action"]').count()) === 0);
  await zrzut(strona, "polaczenia-przed");
  await strona.getByRole("button", { name: "Napraw wszystkie" }).click();
  const okno = strona.locator("#okno-akcji");
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 8000 });
  const tekstOkna = await okno.innerText();
  wynik("napraw wszystkie: okno skutków z ryzykiem, cofnięciem i listą napraw", /Naprawić 2 połączenia/.test(tekstOkna) && /Ryzyko średnie/i.test(tekstOkna) && /Czy można cofnąć/i.test(tekstOkna) && /Tunel danaco-vrack/.test(tekstOkna), tekstOkna.replace(/\s+/g, " ").slice(0, 1500));
  const cele = (await licznik()).narzedzia.przygotowania;
  wynik("napraw wszystkie: przygotowanie bez celu (wszystkie)", cele.length === 1 && JSON.stringify(cele[0]) === "{}", JSON.stringify(cele));
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  const poWykonaniu = await okno.innerText();
  wynik("napraw wszystkie: wynik z dziennikiem kroków test → naprawa → ponowny test", /Naprawiono 2 połączenia/.test(poWykonaniu) && /Test: Tunel/.test(poWykonaniu) && /Naprawa \(/.test(poWykonaniu) && /Ponowny test/.test(poWykonaniu), poWykonaniu.slice(0, 500));
  await zrzut(strona, "polaczenia-wynik");
  await okno.locator("#okno-zamknij-koncowe").click();
  await strona.waitForFunction((s) => !/Nie działa/.test(document.querySelector(s).innerText), TABELA_POLACZEN, { timeout: 8000 }).catch(() => {});
  const tekst = await strona.locator("#widok").innerText();
  wynik("po naprawie: ponowny test strony i blok „Ostatnia naprawa” z dziennikiem", (await licznik()).narzedzia.testy === 2 && /Ostatnia naprawa/.test(tekst) && /Ponowny test: Tunel/.test(tekst) && !/Nie działa/.test(await tabela.innerText()), String((await licznik()).narzedzia.testy));
  wynik("połączenia: brak błędów konsoli", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszBleduTestu(przegladarka) {
  await stub("/_ustaw", { polaczenia: "blad" });
  const { kontekst, strona } = await otworz(przegladarka, POLACZENIA);
  await strona.getByText("Test się nie udał").waitFor({ timeout: 8000 });
  const tekst = await strona.locator("#widok").innerText();
  wynik("błąd testu: komunikat z powodem i radą, przycisk Napraw wszystkie niedostępny", /nie odpowiedział na polecenie/.test(tekst) && (await strona.getByRole("button", { name: "Napraw wszystkie" }).getAttribute("aria-disabled")) === "true", tekst.slice(0, 300));
  await stub("/_ustaw", { polaczenia: "dziala" });
  await strona.getByRole("button", { name: /Testuj ponownie/ }).click();
  await strona.locator(TABELA_POLACZEN).waitFor({ timeout: 8000 });
  wynik("błąd testu: „Testuj ponownie” pobiera wynik od nowa", !/Test się nie udał/.test(await strona.locator("#widok").innerText()));
  await kontekst.close();
}

async function scenariuszUwierzytelnien(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/serwer/danaco-nexus/uwierzytelnienia");
  // Uwierzytelnienia na klockach: karty GitHub i Konta modelu (`?karta=modelu`), tabele `data-table`, szczegóły w panelu `?panel=`.
  const tabela = strona.locator('[data-table="uwierzytelnienia-github"]');
  await tabela.waitFor({ timeout: 10000 });
  wynik("uwierzytelnienia: lista tokenów bez testu („Nie testowano”)", (await tabela.locator("tr[data-row]").count()) === 3 && /Nie testowano/.test(await tabela.innerText()));
  await strona.getByRole("button", { name: /Testuj ważność/ }).click();
  await strona.waitForFunction(() => /Nieważny/.test(document.querySelector('[data-table="uwierzytelnienia-github"]').innerText), null, { timeout: 8000 });
  const t = await tabela.innerText();
  wynik("uwierzytelnienia: test ważności — ważne i nieważne poświadczenia", /Ważny/.test(t) && /danaco-bot/.test(t), t.replace(/\s+/g, " ").slice(0, 400));
  await dtKlikAkcje(tabela.locator("tr[data-row]", { hasText: "Nieważny" }).locator('[data-akcja="table-action"]'));
  const panel = strona.locator('[data-detail-panel="uwierzytelnienia-github"]');
  await panel.waitFor({ timeout: 5000 });
  wynik("uwierzytelnienia: panel nieważnego gh ma odnowienie w terminalu", (await panel.locator('a:has-text("Odnów w terminalu")').count()) === 1, (await panel.innerText()).replace(/\s+/g, " ").slice(0, 300));
  const odnow = decodeURIComponent(await panel.locator('a:has-text("Odnów w terminalu")').getAttribute("href"));
  wynik("uwierzytelnienia: odnowienie gh przez terminal (polecenie bez wykonania)", /terminal\?wstaw=gh[ +]auth[ +]refresh/.test(odnow), odnow);
  wynik("uwierzytelnienia: wartości tokenów nie trafiają na stronę", !/ghp_|gho_|PRIVATE KEY/.test(await strona.locator("#widok").innerText()));
  await strona.evaluate(() => { location.hash = "#/serwer/danaco-nexus/uwierzytelnienia?karta=modelu"; });
  const konta = strona.locator('[data-table="uwierzytelnienia-model"]');
  await konta.waitFor({ timeout: 8000 });
  const tk = await konta.innerText();
  wynik("uwierzytelnienia: konta modelu ze stanem tokenu (dostępne, limit, błąd tokenu)", /Dostępne/.test(tk) && /Limit/.test(tk) && /Błąd tokenu/.test(tk), tk.replace(/\s+/g, " ").slice(0, 300));
  wynik("uwierzytelnienia: przejście do odnowienia i przełączenia kont", (await strona.locator('a[href="#/konta-modelu"]').count()) >= 1);
  await strona.getByRole("button", { name: "Zmierz konta" }).click();
  await strona.locator("#okno-akcji #okno-wykonaj").waitFor({ timeout: 8000 });
  wynik("uwierzytelnienia: pomiar kont przez okno skutków (model-account-check)", (await licznik()).ostatniePrzygotowanie.akcja === "model-account-check");
  await zrzut(strona, "uwierzytelnienia");
  wynik("uwierzytelnienia: brak błędów konsoli", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszDostepow(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/dostepy");
  await strona.getByRole("heading", { name: "Terminal panelu" }).waitFor({ timeout: 10000 });
  const widok = strona.locator("#widok");
  const tekst = await widok.innerText();
  const calosc = await widok.textContent();
  wynik("dostępy: karty terminala, asystenta, komputera i automatów z odczytu", ["Terminal panelu", "Asystent panelu", "Komputer właściciela", "Automaty", "Klucze SSH", "Polecenia kont technicznych"].every((x) => tekst.includes(x)) && calosc.includes("danaco-diagnostic-remote"), tekst.replace(/\s+/g, " ").slice(0, 300));
  wynik("dostępy: model startowy jest zaznaczony jako niezapisany", /nie ma jeszcze modelu dostępów/.test(tekst));
  wynik("dostępy: żadne pole nie podsuwa konta admin", !/\badmin\b/.test(calosc), calosc.replace(/\s+/g, " ").slice(0, 200));
  wynik("dostępy: komputer właściciela — konta, wiersz do dopisania, karta asystenta i doraźnie", /administrators_authorized_keys/.test(tekst) && /danaco-nexus-agent@danaco-official-pc/.test(calosc) && /z karty asystenta/.test(tekst) && /doraźnie/.test(tekst));
  wynik("dostępy: wynik ostatniego zastosowania z etapami i błędem", /Zastosowanie przerwane/.test(tekst) && /Kontrola: 2 różnice/.test(tekst) && /Zapis w danaco-config/.test(tekst), tekst.replace(/\s+/g, " ").slice(0, 400));
  await zrzut(strona, "dostepy-start");
  wynik("dostępy: bez zmian nie ma paska zmian", !(await strona.getByRole("region", { name: "Zmiany dostępów" }).count()));
  await strona.getByRole("checkbox", { name: "Konsola Python włączona" }).check();
  const zastosuj = strona.getByRole("button", { name: "Zastosuj…" });
  await strona.waitForFunction(() => [...document.querySelectorAll("button")].some((b) => b.textContent === "Zastosuj…" && !b.disabled), null, { timeout: 8000 });
  const podglad = (await licznik()).narzedzia.dostepyPodglad;
  wynik("dostępy: podgląd liczy się sam i wysyła tylko zmienione pola", JSON.stringify(podglad.zmiany) === JSON.stringify({ terminal: { konsole: { bash: true, pwsh: true, python: true } } }) && podglad.baza === "baza-dostepow-1" && !("polecenia" in podglad), JSON.stringify(podglad));
  await strona.getByRole("radiogroup", { name: "Dostęp do komputera: danaco-harvey-agent na danaco-nexus" }).getByRole("radio", { name: "stały" }).check();
  await strona.getByText("Polecenia kont technicznych", { exact: true }).click();
  await strona.getByRole("button", { name: "Dodaj polecenie" }).click();
  await strona.getByRole("textbox", { name: "Wzorzec polecenia 2" }).fill("true");
  await strona.getByRole("textbox", { name: "Opis polecenia 2" }).fill("sonda");
  for (let i = 0; i < 40; i++) {
    const p = (await licznik()).narzedzia.dostepyPodglad;
    if (p && (p.polecenia || []).length === 2 && p.polecenia[1].opis === "sonda") break;
    await strona.waitForTimeout(200);
  }
  const zPoleceniami = (await licznik()).narzedzia.dostepyPodglad;
  wynik("dostępy: nowe polecenie konta technicznego trafia do podglądu", JSON.stringify(zPoleceniami.polecenia) === JSON.stringify([
    { serwer: "oba", konto: "danaco-password-remote", wzorzec: "sudo -n /usr/local/sbin/danaco-password receive", opis: "odbiór stanu hasła" },
    { serwer: "oba", konto: "danaco-diagnostic-remote", wzorzec: "true", opis: "sonda" }]), JSON.stringify(zPoleceniami.polecenia));
  wynik("dostępy: przełącznik konta do komputera trafia do podglądu", JSON.stringify(zPoleceniami.konta_komputera) === JSON.stringify({ "danaco-nexus/danaco-harvey-agent": "tak" }), JSON.stringify(zPoleceniami.konta_komputera));
  await zastosuj.waitFor({ timeout: 8000 });
  const pasek = strona.getByRole("region", { name: "Zmiany dostępów" });
  const tekstPaska = (await pasek.innerText()) + (await pasek.textContent());
  wynik("dostępy: pasek zmian pokazuje liczbę zmian, ryzyko i skutki", /3 zmiany/.test(tekstPaska) && /ryzyko wysokie/.test(tekstPaska) && /do wygenerowania na danaco-nexus/.test(tekstPaska), tekstPaska.replace(/\s+/g, " ").slice(0, 300));
  await strona.waitForFunction(() => [...document.querySelectorAll("button")].some((b) => b.textContent === "Zastosuj…" && !b.disabled), null, { timeout: 8000 });
  await zrzut(strona, "dostepy-zmiany");
  await zastosuj.click();
  // Okno zastosowania dostępów to klocek confirm (confirm-adapter): pole hasła i przycisk zatwierdzenia w `#okno-potwierdzenia`.
  await strona.locator("#okno-potwierdzenia[open] [data-akcja=\"confirm\"]").waitFor({ timeout: 8000 });
  const l = await licznik();
  wynik("dostępy: jedno okno z hasłem — akcja zastosuj-dostepy z propozycją", l.ostatniePrzygotowanie.akcja === "zastosuj-dostepy" && l.ostatniePrzygotowanie.cel.propozycja === "a".repeat(32), JSON.stringify(l.ostatniePrzygotowanie));
  await zrzut(strona, "dostepy");
  wynik("dostępy: brak błędów konsoli", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszAutomatyzacji(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/serwer/danaco-nexus/automatyzacje");
  const tabela = strona.locator(TABELA_SYNCHRONIZACJI);
  await tabela.waitFor({ timeout: 10000 });
  await strona.waitForFunction((s) => /Do synchronizacji/.test(document.querySelector(s).innerText), TABELA_SYNCHRONIZACJI, { timeout: 8000 });
  const t = await tabela.innerText();
  wynik("automatyzacje: synchronizacja obu serwerów (+/− GitHub, miejsca do złożenia, stan)", /danaco-nexus/.test(t) && /danaco-server/.test(t) && /\+0 \/ −2/.test(t) && /Zgodny/.test(t), t.replace(/\s+/g, " ").slice(0, 300));
  const harm = strona.locator(TABELA_AUTOMATYZACJI);
  const th = await harm.innerText();
  wynik("automatyzacje: naprawy i synchronizacje z harmonogramem (rodzaj, włącz/wyłącz, uruchom)", /Synchronizacja/.test(th) && /Kopia/.test(th) && /Naprawa/.test(th) && (await harm.locator('tr[data-row] [data-akcja="more"]').count()) >= 1, th.replace(/\s+/g, " ").slice(0, 300));
  await harm.locator('tr[data-row="danaco-kosz-czysc.timer"] [data-akcja="more"]').click();
  await strona.locator('.action-menu-open [role="menuitem"][data-akcja="tsk-wylacz-zadanie"]').click();
  await strona.locator("#okno-akcji #okno-wykonaj").waitFor({ timeout: 8000 });
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("automatyzacje: wyłączenie harmonogramu przez okno skutków (wylacz-zadanie)", przygotowanie.akcja === "wylacz-zadanie" && przygotowanie.cel.jednostka === "danaco-kosz-czysc.timer", JSON.stringify(przygotowanie));
  await strona.locator("#okno-akcji").getByRole("button", { name: "Anuluj" }).click();
  await strona.getByRole("button", { name: "Sprawdź GitHub" }).click();
  await pauza(300);
  wynik("automatyzacje: „Sprawdź GitHub” odświeża stan zdalny na każdym serwerze", (await licznik()).narzedzia.synchronizacje.filter((s) => s.pobierz).length === 2);
  await dtKlikAkcje(tabela.locator("tr[data-row]", { hasText: "danaco-nexus" }).locator('[data-akcja="table-action"]', { hasText: /Synchronizuj/ }));
  const okno = strona.locator("#okno-akcji");
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 8000 });
  wynik("synchronizacja: okno skutków z planem i punktem powrotu", /Pobierz 2 nowych/.test(await okno.innerText()) && /abc1234/.test(await okno.innerText()));
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  const po = await okno.innerText();
  wynik("synchronizacja: dziennik kroków i nowe zatwierdzenie", /Pobrano 2 zatwierdzeń/.test(po) && /Złożono: danaco-lex\/agent/.test(po), po.replace(/\s+/g, " ").slice(0, 300));
  await okno.locator("#okno-zamknij-koncowe").click();
  await strona.waitForFunction((s) => !/Do synchronizacji/.test(document.querySelector(s).innerText), TABELA_SYNCHRONIZACJI, { timeout: 8000 }).catch(() => {});
  wynik("synchronizacja: po wykonaniu serwer jest zgodny", !/Do synchronizacji/.test(await tabela.innerText()));
  await zrzut(strona, "automatyzacje");
  wynik("automatyzacje: brak błędów konsoli", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszPaletyISkrotow(przegladarka) {
  const axe = zrodloAxe();
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/serwer/danaco-nexus");
  await strona.keyboard.press("Control+k");
  const paleta = strona.locator("#okno-szukaj");
  await paleta.waitFor({ state: "visible", timeout: 5000 });
  wynik("paleta: Ctrl+K otwiera „Szukaj i polecenia” z kursorem w polu", /Szukaj i polecenia/.test(await paleta.innerText()) && (await strona.evaluate(() => document.activeElement.id)) === "szukaj-pole");
  await strona.locator("#szukaj-pole").fill("napraw połączenia nexus");
  const pierwszy = paleta.locator(".search-wynik").first();
  wynik("paleta: polecenie naprawy połączeń w wynikach", /Polecenie: napraw połączenia — danaco-nexus/.test(await pierwszy.innerText()), await pierwszy.innerText());
  if (axe) {
    const naruszenia = await naruszeniaAxe(strona, axe, "#okno-szukaj");
    wynik("paleta: axe bez naruszeń", naruszenia.length === 0, naruszenia.join(" | "));
  }
  await zrzut(strona, "paleta");
  await strona.keyboard.press("Enter");
  await strona.locator("#okno-akcji #okno-wykonaj").waitFor({ timeout: 8000 });
  const p0 = (await licznik()).narzedzia.przygotowania;
  wynik("paleta: Enter otwiera okno skutków akcji napraw-polaczenia (bez wykonania)", p0.length === 1 && (await licznik()).narzedzia.wykonania === 0, JSON.stringify(p0));
  await strona.locator("#okno-akcji").getByRole("button", { name: "Anuluj" }).click();
  await strona.locator("body").click({ position: { x: 5, y: 400 } });
  await strona.keyboard.press("Shift+Slash");
  const skroty = strona.locator("#okno-skrotow");
  await skroty.waitFor({ state: "visible", timeout: 5000 });
  const ts = await skroty.innerText();
  wynik("skróty: „?” otwiera okno skrótów z Ctrl+K i „g a”", /Ctrl\+K/.test(ts) && /g a/.test(ts) && /Alarmy/.test(ts), ts.replace(/\s+/g, " ").slice(0, 200));
  wynik("skróty: okno zawiera „g 1” … „g 0” dla dziesięciu zakładek", ["Pulpit", "Serwery", "Utrzymanie", "Pliki", "Witryny", "Statystyka", "Biuro", "Agenci", "Konfiguracja", "Ustawienia"]
    .every((nazwa, i) => new RegExp("g " + ((i + 1) % 10) + "\\s+Przejdź: " + nazwa).test(ts)), ts.replace(/\s+/g, " ").slice(0, 600));
  if (axe) {
    const naruszenia = await naruszeniaAxe(strona, axe, "#okno-skrotow");
    wynik("skróty: axe bez naruszeń", naruszenia.length === 0, naruszenia.join(" | "));
  }
  await zrzut(strona, "skroty");
  await strona.keyboard.press("Escape");
  await strona.keyboard.press("g");
  await strona.keyboard.press("u");
  await strona.waitForFunction(() => /uslugi$/.test(location.hash), null, { timeout: 5000 }).catch(() => {});
  wynik("skróty: „g u” przechodzi do Usług bieżącego serwera", /#\/serwer\/danaco-nexus\/uslugi$/.test(await strona.evaluate(() => location.hash)), await strona.evaluate(() => location.hash));
  await strona.keyboard.press("g");
  await strona.keyboard.press("p");
  await strona.waitForFunction(() => location.hash === "#/" || location.hash === "", null, { timeout: 5000 }).catch(() => {});
  wynik("skróty: „g p” wraca na Pulpit", ["#/", ""].includes(await strona.evaluate(() => location.hash)));
  for (const [klawisz, adres, opis] of [["3", /#\/serwer\/danaco-nexus\/alarmy$/, "Utrzymanie (Alarmy bieżącego serwera)"], ["4", /#\/serwer\/danaco-nexus\/pliki$/, "Pliki (Eksplorator)"], ["6", /#\/odwiedziny$/, "Statystyka (Analityka)"],
    ["7", /#\/poczta$/, "Biuro (Poczta)"], ["8", /#\/zlecenia$/, "Agenci (Zlecenia)"], ["9", /#\/danaco-config$/, "Konfiguracja (Danaco Config)"], ["0", /#\/profil$/, "Ustawienia (Profil)"]]) {
    await strona.keyboard.press("g");
    await strona.keyboard.press(klawisz);
    await strona.waitForFunction((wzor) => new RegExp(wzor).test(location.hash), adres.source, { timeout: 5000 }).catch(() => {});
    wynik(`skróty: „g ${klawisz}” przechodzi do zakładki ${opis}`, adres.test(await strona.evaluate(() => location.hash)), await strona.evaluate(() => location.hash));
  }
  await strona.keyboard.press("Control+k");
  await strona.locator("#szukaj-pole").fill("drukarka");
  wynik("paleta: wpisanie „drukarka” znajduje stronę w zakładce Biuro", /Drukarka/.test(await strona.locator("#szukaj-wyniki").innerText()) && /Biuro/.test(await strona.locator("#szukaj-wyniki").innerText()), (await strona.locator("#szukaj-wyniki").innerText()).slice(0, 200));
  await strona.keyboard.press("Escape");
  wynik("paleta i skróty: brak błędów konsoli", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszKontroliSkladni(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/serwer/danaco-nexus/edycja/" + encodeURIComponent("/etc/hosts"));
  const pole = strona.locator(".cm-content");
  await pole.waitFor({ timeout: 15000 });
  await pole.click();
  await strona.keyboard.press("Control+End");
  await strona.keyboard.type("klucz: {{");
  await strona.keyboard.press("Control+s");
  const okno = strona.locator("#okno-potwierdzenia");
  await okno.locator('[data-akcja="confirm"]').waitFor({ timeout: 8000 });
  const t = await okno.innerText();
  wynik("edytor: błąd składni przed zapisem — podgląd z wierszem i komunikatem, ryzyko wysokie, zapis wstrzymany", /Kontrola składni \(yaml\) zgłosiła błąd w wierszu 2/.test(t) && /niezamknięty nawias/.test(t) && /Ryzyko wysokie/.test(t)
    && !((await licznik()).zapis), t.replace(/\s+/g, " ").slice(0, 300));
  await zrzut(strona, "edytor-skladnia");
  await okno.locator('[data-akcja="confirm-cancel"]').click();
  wynik("edytor: „Anuluj” zostawia zmiany niezapisane", !((await licznik()).zapis) && (await strona.locator(".editor-niezapisane").count()) === 1);
  await strona.keyboard.press("Control+s");
  await okno.locator("[data-confirm=password-input]").fill("haslo-testowe-1234");
  await okno.locator('[data-akcja="confirm"]').click();
  await strona.waitForFunction(() => /Zapisano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("edytor: zapis mimo błędu składni jest świadomy (po podglądzie i potwierdzeniu)", /klucz: \{\{/.test((await licznik()).zapis.tresc));
  wynik("edytor: brak błędów konsoli", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszTelefonuIDostepnosci(przegladarka) {
  const axe = zrodloAxe();
  for (const [szerokosc, schemat, trasa, tabela] of [[1366, "light", POLACZENIA, TABELA_POLACZEN], [390, "light", POLACZENIA, TABELA_POLACZEN], [1366, "dark", POLACZENIA, TABELA_POLACZEN],
    [1366, "light", "#/serwer/danaco-nexus/uwierzytelnienia", '[data-table="uwierzytelnienia-github"]'], [390, "dark", "#/serwer/danaco-nexus/uwierzytelnienia", '[data-table="uwierzytelnienia-github"]'],
    [1366, "light", "#/serwer/danaco-nexus/automatyzacje", TABELA_AUTOMATYZACJI], [390, "light", "#/serwer/danaco-nexus/automatyzacje", TABELA_SYNCHRONIZACJI]]) {
    const { kontekst, strona } = await otworz(przegladarka, trasa, { szerokosc, schemat });
    await strona.locator(tabela).waitFor({ timeout: 10000 });
    wynik(`${trasa} ${szerokosc} px ${schemat}: bez przewijania w poziomie`, await bezNadmiaru(strona));
    if (axe) {
      const naruszenia = await naruszeniaAxe(strona, axe, "#widok");
      wynik(`${trasa} ${szerokosc} px ${schemat}: axe bez naruszeń`, naruszenia.length === 0, naruszenia.join(" | "));
    }
    if (szerokosc === 390) await zrzut(strona, "polaczenia-telefon");
    await kontekst.close();
  }
}

async function czekajNaSerwerProbny() {
  for (let i = 0; i < 100; i += 1) {
    try { await licznik(); return; } catch (_) { await pauza(100); }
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
    const wszystkie = { scenariuszPolaczen, scenariuszBleduTestu, scenariuszUwierzytelnien, scenariuszDostepow, scenariuszAutomatyzacji, scenariuszPaletyISkrotow, scenariuszKontroliSkladni, scenariuszTelefonuIDostepnosci };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
      await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok", polaczenia: null });
      await stub("/_stan", JSON.parse(fs.readFileSync(path.join(katalog, "stan.json"), "utf8")));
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
