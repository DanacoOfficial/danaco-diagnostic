// Scenariusze paczki kontenerów i maszyn w prawdziwej przeglądarce na serwerze próbnym API: grupowanie kontenerów według projektu Docker Compose,
// usunięcie zatrzymanego kontenera zwykłym oknem potwierdzenia, woluminy i katalogi kontenerów z otwarciem w eksploratorze, uruchomienie maszyny w strefie
// oraz pobranie wyników maszyny przed jej zatrzymaniem. Każdy scenariusz otwiera własną kartę, a serwer próbny jest zerowany przed każdym.
// Uruchomienie: node container-vms.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const { opcjaFiltra } = require("./filter-helpers.cjs");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED|ERR_EMPTY|ERR_INCOMPLETE|ERR_NETWORK/;
const KOD_BRAK_PRZEGLADARKI = 3;
const KONTENERY = "#/serwer/danaco-nexus/kontenery";
const MASZYNY = "#/serwer/danaco-nexus/maszyny";
const ZNACZNIKI_AXE = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
const ZAKRES_PACZKI = "#widok, #okno-wynikow-maszyny";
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
  if (process.env.DANACO_ZRZUTY) await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, "kontenery-maszyny-" + nazwa + ".png"), fullPage: false });
}

function zrodloAxe() {
  const kandydaci = [process.env.AXE_CORE, path.join(process.env.NODE_PATH || "", "axe-core", "axe.min.js"),
    path.join(process.env.NODE_PATH || "", "@axe-core", "cli", "node_modules", "axe-core", "axe.min.js")];
  for (const sciezka of kandydaci) if (sciezka && fs.existsSync(sciezka)) return fs.readFileSync(sciezka, "utf8");
  return null;
}

async function otworz(przegladarka, trasa, opcje = {}) {
  const szerokosc = opcje.szerokosc || 1366;
  const kontekst = await przegladarka.newContext({ viewport: { width: szerokosc, height: szerokosc < 600 ? 800 : 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: "light", acceptDownloads: true });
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
async function przejdz(strona, trasa) {
  await strona.evaluate((t) => { location.hash = t; }, trasa);
  await czekajNaWidok(strona);
}
const hash = (strona) => strona.evaluate(() => location.hash);
const tekstWidoku = async (strona) => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
const bezNadmiaru = (strona) => strona.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);
const nazwyWTabeli = (strona, idTabeli) => strona.locator(`#${idTabeli} tbody td.table-komorka-glowna a`).allInnerTexts().then((l) => l.map((t) => t.trim()));
const wiersz = (strona, idTabeli, nazwa) => strona.locator(`#${idTabeli} tbody tr`).filter({ has: strona.locator(`a:text-is("${nazwa}")`) });
const przyciski = (lokalizator) => lokalizator.locator("button").allTextContents().then((l) => l.map((t) => t.trim()));
const naglowkiBlokow = (strona) => strona.locator("#widok h2").allInnerTexts().then((l) => l.map((t) => t.trim()));
const widokListy = (strona, tekst) => opcjaFiltra(strona, tekst);
async function naruszeniaAxe(strona, axe) {
  await strona.mouse.move(4, 300);
  await pauza(400);
  await strona.evaluate(axe);
  return strona.evaluate(async ([znaczniki, selektor]) => (await window.axe.run({ include: [selektor.split(", ")] }, { runOnly: { type: "tag", values: znaczniki } }))
    .violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")), [ZNACZNIKI_AXE, ZAKRES_PACZKI]);
}

/* ---------- Kontenery: grupowanie według projektu Docker Compose ---------- */

async function scenariuszGrupowaniaKontenerow(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, KONTENERY);
  await strona.locator("#tabela-kontenery").waitFor({ timeout: 8000 });
  wynik("grupy: domyślnie jedna tabela z listą kontenerów i przełącznikiem układu", (await widokListy(strona, "Lista").getAttribute("aria-pressed")) === "true" && (await widokListy(strona, "Według projektów").count()) === 1);
  await widokListy(strona, "Według projektów").click();
  await strona.locator("#tabela-kontenery-nexus").waitFor({ timeout: 5000 });
  const bloki = await naglowkiBlokow(strona);
  wynik("grupy: osobna karta dla każdego projektu, kontenery bez projektu na końcu",
    JSON.stringify(bloki.filter((t) => /^Projekt |bez projektu/.test(t))) === JSON.stringify(["Projekt nexus", "Projekt nexus-mail-przedsionek", "Kontenery bez projektu"]), bloki.join(" | "));
  const nexus = strona.locator('#widok section[aria-labelledby="blok-kontenery-projekt-nexus"]');
  wynik("grupy: karta projektu podaje liczby kontenerów, działających i zatrzymanych", /6 kontenerów · 2 działają · 3 zatrzymane · 3 wymaga uwagi|\d+ kontenerów · 2 działają · \d+ zatrzymane/.test(await nexus.locator(".block-opis").innerText()), await nexus.locator(".block-opis").innerText());
  wynik("grupy: kontener bez projektu jest w ostatniej karcie", JSON.stringify(await nazwyWTabeli(strona, "tabela-kontenery-bez-projektu")) === JSON.stringify(["nexus-test-1"]));
  wynik("grupy: projekt z jednym kontenerem ma własną tabelę", JSON.stringify(await nazwyWTabeli(strona, "tabela-kontenery-nexus-mail-przedsionek")) === JSON.stringify(["poczta-przedsionek-1"]));
  wynik("grupy: w widoku projektów nie ma ogólnej tabeli", (await strona.locator("#tabela-kontenery").count()) === 0);
  await zrzut(strona, "grupy-1366");

  await opcjaFiltra(strona, "Zakończone").click();
  await pauza(200);
  wynik("grupy: filtr „Zakończone” zostawia tylko karty z zatrzymanymi kontenerami",
    JSON.stringify(await nazwyWTabeli(strona, "tabela-kontenery-nexus-mail-przedsionek")) === JSON.stringify(["poczta-przedsionek-1"]) && (await nazwyWTabeli(strona, "tabela-kontenery-nexus")).every((n) => /migracja|test|db/.test(n)));
  await strona.locator(".field-szukaj").fill("przedsionek");
  await pauza(200);
  wynik("grupy: szukanie po nazwie zawęża karty do projektu", (await naglowkiBlokow(strona)).filter((t) => /^Projekt /.test(t)).length === 1 && (await strona.locator("#tabela-kontenery-nexus").count()) === 0);
  await strona.locator(".field-szukaj").fill("");
  await opcjaFiltra(strona, "Wszystkie").first().click();
  await widokListy(strona, "Lista").click();
  await strona.locator("#tabela-kontenery").waitFor({ timeout: 5000 });
  wynik("grupy: powrót do listy pokazuje jedną tabelę ze wszystkimi kontenerami", (await nazwyWTabeli(strona, "tabela-kontenery")).length === 7 && (await strona.locator("#tabela-kontenery-nexus").count()) === 0, (await nazwyWTabeli(strona, "tabela-kontenery")).join(","));
  await widokListy(strona, "Według projektów").click();
  await strona.locator("#tabela-kontenery-nexus").waitFor({ timeout: 5000 });
  await pauza(500);
  await przejdz(strona, KONTENERY.replace("kontenery", "alarmy"));
  await strona.goBack();
  await czekajNaWidok(strona);
  wynik("grupy: układ według projektów wraca po przejściu „wstecz”", (await strona.locator("#tabela-kontenery-nexus").count()) === 1);
  wynik("grupy: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Kontenery: usunięcie zatrzymanego kontenera ---------- */

async function scenariuszUsuwaniaKontenera(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, KONTENERY);
  await strona.locator("#tabela-kontenery").waitFor({ timeout: 8000 });
  const okno = strona.locator("#okno-akcji");
  const tekstOkna = async () => (await okno.innerText()).replace(/\s+/g, " ");
  wynik("usuwanie: zatrzymany kontener ma „Uruchom” i „Usuń”", JSON.stringify(await przyciski(wiersz(strona, "tabela-kontenery", "nexus-migracja-1"))) === JSON.stringify(["Uruchom", "Usuń"]));
  // „Usuń” przy działającym i ciągle restartowanym kontenerze (a2d9fdc): okno „Zatrzymać i usunąć…”, kontener jest najpierw zatrzymywany (test_containers_actions.py).
  wynik("usuwanie: działający kontener ma „Usuń” obok „Zatrzymaj” i „Wstrzymaj”", JSON.stringify(await przyciski(wiersz(strona, "tabela-kontenery", "nexus-minio-1"))) === JSON.stringify(["Uruchom ponownie", "Wstrzymaj", "Zatrzymaj", "Usuń"]), (await przyciski(wiersz(strona, "tabela-kontenery", "nexus-minio-1"))).join("|"));
  wynik("usuwanie: kontener ciągle się restartujący ma „Zatrzymaj” i „Usuń”", JSON.stringify(await przyciski(wiersz(strona, "tabela-kontenery", "nexus-worker-1"))) === JSON.stringify(["Zatrzymaj", "Usuń"]), (await przyciski(wiersz(strona, "tabela-kontenery", "nexus-worker-1"))).join("|"));
  wynik("usuwanie: zatrzymany kontener krytyczny ma „Uruchom” i „Usuń” jak każdy inny", JSON.stringify(await przyciski(wiersz(strona, "tabela-kontenery", "nexus-db-1"))) === JSON.stringify(["Uruchom", "Usuń"]));

  await wiersz(strona, "tabela-kontenery", "nexus-migracja-1").locator('button:text-is("Usuń"), button[data-tekst="Usuń"]').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("usuwanie: żądanie niesie akcję i nazwę kontenera", przygotowanie.akcja === "usun-kontener" && przygotowanie.cel.kontener === "nexus-migracja-1" && przygotowanie.serwer === "danaco-nexus", JSON.stringify(przygotowanie));
  wynik("usuwanie: okno pyta o usunięcie, opisuje skutki i nie ma pola do wpisywania nazwy", /Usunąć/.test(await okno.locator("h2").innerText()) && (await okno.locator("input, textarea").count()) === 0 && !/wpisz/i.test(await tekstOkna())
    && /Ryzyko/.test(await tekstOkna()), await tekstOkna());
  wynik("usuwanie: samo otwarcie okna nie wykonuje usunięcia", (await licznik()).wykonaj === 0);
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("usuwanie: po zatwierdzeniu przyciskiem akcja jest wykonana i okno pokazuje wynik", (await licznik()).wykonaj === 1 && /Gotowe|wykonana/.test(await tekstOkna()), await tekstOkna());
  await strona.keyboard.press("Escape");

  await przejdz(strona, KONTENERY + "/nexus-migracja-1");
  const panel = strona.locator(".action-panel");
  await panel.waitFor({ timeout: 8000 });
  wynik("usuwanie: szczegóły zatrzymanego kontenera oferują „Uruchom” i „Usuń” z ostrzeżeniem o skutku", JSON.stringify(await przyciski(panel)) === JSON.stringify(["Uruchom", "Usuń"]) && /Usunięcia nie da się cofnąć/.test(await panel.innerText()), await panel.innerText());
  await panel.locator('button:text-is("Usuń"), button[data-tekst="Usuń"]').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("usuwanie: przycisk w szczegółach otwiera to samo okno, bez pola do wpisywania", /Usunąć/.test(await okno.locator("h2").innerText()) && (await okno.locator("input, textarea").count()) === 0 && !/wpisz/i.test(await tekstOkna()), await tekstOkna());
  await okno.getByRole("button", { name: "Anuluj" }).click();
  await przejdz(strona, KONTENERY + "/nexus-db-1");
  wynik("usuwanie: szczegóły kontenera krytycznego oferują „Uruchom” i „Usuń” oraz zapowiadają opis skutku", JSON.stringify(await przyciski(strona.locator(".action-panel"))) === JSON.stringify(["Uruchom", "Usuń"]) && /kontener krytyczny/.test(await strona.locator(".action-panel").innerText()));
  await przejdz(strona, KONTENERY + "/nexus-minio-1");
  wynik("usuwanie: szczegóły działającego kontenera oferują „Usuń” obok „Zatrzymaj” i „Wstrzymaj”", JSON.stringify(await przyciski(strona.locator(".action-panel"))) === JSON.stringify(["Uruchom ponownie", "Wstrzymaj", "Zatrzymaj", "Usuń"]), (await przyciski(strona.locator(".action-panel"))).join("|"));
  await stub("/_scenariusz", { przygotuj: "cel-niedozwolony" });
  await przejdz(strona, KONTENERY + "/nexus-migracja-1");
  await strona.locator('.action-panel button:text-is("Usuń"), .action-panel button[data-tekst="Usuń"]').click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("usuwanie: odmowa usługi jest pokazana w oknie bez wykonania", /Komunikat usługi dla kodu cel-niedozwolony/.test(await tekstOkna()) && (await licznik()).wykonaj === 0, await tekstOkna());
  await strona.keyboard.press("Escape");
  wynik("usuwanie: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Kontenery: woluminy i katalogi z otwarciem w eksploratorze ---------- */

async function scenariuszWoluminow(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, KONTENERY);
  await strona.locator("#tabela-montowania").waitFor({ timeout: 10000 });
  const l1 = (await licznik()).maszyny;
  wynik("woluminy: lista kontenerów pobiera montowania osobnym odczytem", l1 && l1.odczytyMontowan >= 1);
  const kontenery = await nazwyWTabeli(strona, "tabela-montowania");
  wynik("woluminy: tabela pokazuje montowania kontenerów, które je mają", kontenery.includes("nexus-minio-1") && kontenery.includes("nexus-api-1") && !kontenery.includes("nexus-migracja-1"), kontenery.join(","));
  const minio = wiersz(strona, "tabela-montowania", "nexus-minio-1");
  wynik("woluminy: wolumin, katalog serwera i wolumin anonimowy są rozróżnione", (await minio.count()) === 3 && /Wolumin „nexus-minio-dane”/.test(await strona.locator("#tabela-montowania").innerText()) && /Katalog serwera/.test(await strona.locator("#tabela-montowania").innerText()) && /Wolumin anonimowy/.test(await strona.locator("#tabela-montowania").innerText()));
  wynik("woluminy: kolumny podają miejsce w kontenerze i tryb zapisu", /\/export/.test(await minio.nth(1).innerText()) && /tylko odczyt/.test(await minio.nth(1).innerText()) && /odczyt i zapis/.test(await minio.nth(0).innerText()));
  wynik("woluminy: tmpfs nie ma ścieżki do otwarcia", /tylko w pamięci/.test(await wiersz(strona, "tabela-montowania", "nexus-worker-1").innerText()) && (await wiersz(strona, "tabela-montowania", "nexus-worker-1").locator("[data-element-sciezki]").count()) === 0);
  await zrzut(strona, "woluminy-1366");

  const katalogMinio = minio.locator('[data-element-sciezki="/srv/dane/minio"]');
  await katalogMinio.locator("summary").click();
  const otworz1 = katalogMinio.locator('a[data-dzialanie-sciezki="eksplorator"]');
  wynik("woluminy: ścieżka ma działanie „Otwórz w eksploratorze” z adresem katalogu", (await otworz1.count()) === 1 && /#\/serwer\/danaco-nexus\/pliki\/.*srv/.test(await otworz1.getAttribute("href")), await otworz1.getAttribute("href"));
  await otworz1.click();
  await strona.waitForFunction(() => /\/pliki\//.test(location.hash), null, { timeout: 5000 });
  wynik("woluminy: przejście otwiera eksplorator w katalogu woluminu", /^#\/serwer\/danaco-nexus\/pliki\/.*srv/.test(await hash(strona)), await hash(strona));
  await strona.goBack();
  await strona.locator("#tabela-montowania").waitFor({ timeout: 8000 });

  const plikApi = wiersz(strona, "tabela-montowania", "nexus-api-1").locator('[data-element-sciezki="/srv/dane/api/ustawienia.conf"]');
  await plikApi.locator("summary").click();
  wynik("woluminy: podłączony plik ma „Podgląd” i otwarcie katalogu z zaznaczonym plikiem", (await plikApi.locator('a[data-dzialanie-sciezki="podglad"]').count()) === 1
    && /plik=ustawienia\.conf/.test(await plikApi.locator('a[data-dzialanie-sciezki="eksplorator"]').getAttribute("href")) && /Plik serwera/.test(await wiersz(strona, "tabela-montowania", "nexus-api-1").nth(1).innerText()));
  await plikApi.locator("summary").click();
  await strona.locator(".field-szukaj").fill("export");
  await pauza(200);
  wynik("woluminy: szukanie obejmuje ścieżki i miejsca w kontenerze", JSON.stringify(await nazwyWTabeli(strona, "tabela-montowania")) === JSON.stringify(["nexus-minio-1"]));
  await strona.locator(".field-szukaj").fill("");
  await opcjaFiltra(strona, "Zakończone").click();
  await pauza(200);
  wynik("woluminy: filtr listy zawęża też montowania", !(await nazwyWTabeli(strona, "tabela-montowania")).includes("nexus-minio-1"));
  await opcjaFiltra(strona, "Wszystkie").first().click();

  const przed = (await licznik()).maszyny.odczytyMontowan;
  await strona.locator('#widok section[aria-labelledby="blok-kontenery-montowania"] button:text-is("Odśwież"), #widok section[aria-labelledby="blok-kontenery-montowania"] button[data-tekst="Odśwież"]').click();
  await pauza(500);
  wynik("woluminy: „Odśwież” pobiera montowania jeszcze raz", (await licznik()).maszyny.odczytyMontowan === przed + 1);

  await przejdz(strona, KONTENERY + "/nexus-minio-1");
  const sekcja = strona.locator('#widok section[aria-labelledby="blok-montowania-kontenera"]');
  await sekcja.locator(".containers-montowanie").first().waitFor({ timeout: 8000 });
  wynik("woluminy: karta kontenera ma sekcję z trzema montowaniami i ścieżkami do otwarcia", (await sekcja.locator(".containers-montowanie").count()) === 3 && (await sekcja.locator("[data-element-sciezki]").count()) === 3, await sekcja.innerText());
  await przejdz(strona, KONTENERY + "/nexus-migracja-1");
  await strona.locator('#widok section[aria-labelledby="blok-montowania-kontenera"] .przyciszone').waitFor({ timeout: 8000 });
  wynik("woluminy: kontener bez montowań ma komunikat", /nie ma woluminów ani podłączonych katalogów/.test(await strona.locator("#widok").innerText()));

  await stub("/_scenariusz", { montowania: "blad", zarzadzanie: "ok" });
  await przejdz(strona, KONTENERY + "/nexus-api-1");
  await strona.locator('#widok section[aria-labelledby="blok-montowania-kontenera"] button:text-is("Odśwież"), #widok section[aria-labelledby="blok-montowania-kontenera"] button[data-tekst="Odśwież"]').click();
  await strona.waitForFunction(() => /Docker nie odpowiada/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("woluminy: błąd odczytu ma komunikat po polsku i zostawia poprzednie dane", /Docker nie odpowiada albo brak dostępu do jego gniazda/.test(await tekstWidoku(strona)) && (await strona.locator(".containers-montowanie").count()) > 0);
  wynik("woluminy: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Maszyny: uruchomienie w strefie ---------- */

async function scenariuszStartuMaszyny(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, MASZYNY);
  const okno = strona.locator("#okno-akcji");
  const tekstOkna = async () => (await okno.innerText()).replace(/\s+/g, " ");
  const windows = strona.locator('#widok section[aria-labelledby="blok-strefa-windows"]');
  const linux = strona.locator('#widok section[aria-labelledby="blok-strefa-linux"]');
  await windows.waitFor({ timeout: 8000 });
  wynik("start: strefa z wolnym gniazdem ma przycisk „Uruchom maszynę”", JSON.stringify(await przyciski(windows.locator(".block-naglowek"))) === JSON.stringify(["Uruchom maszynę"]));
  wynik("start: strefa bez wolnych gniazd tłumaczy, dlaczego nie można uruchomić", (await przyciski(linux.locator(".block-naglowek"))).length === 0 && /Nie można teraz uruchomić maszyny/.test(await linux.locator(".block-naglowek").innerText()));
  await windows.locator('.block-naglowek button:text-is("Uruchom maszynę"), .block-naglowek button[data-tekst="Uruchom maszynę"]').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("start: żądanie niesie akcję i strefę, bez gniazda", przygotowanie.akcja === "uruchom-maszyne" && JSON.stringify(przygotowanie.cel) === JSON.stringify({ strefa: "windows" }) && przygotowanie.serwer === "danaco-nexus", JSON.stringify(przygotowanie));
  wynik("start: okno pyta o uruchomienie maszyny", /Uruchomić maszynę wirtualną\?/.test(await okno.locator("h2").innerText()), await tekstOkna());
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("start: po potwierdzeniu akcja jest wykonana", (await licznik()).wykonaj === 1 && /Gotowe|wykonana/.test(await tekstOkna()));
  await strona.keyboard.press("Escape");

  await przejdz(strona, MASZYNY + "/windows-2");
  const panel = strona.locator(".action-panel");
  await panel.waitFor({ timeout: 8000 });
  wynik("start: karta zatrzymanej maszyny oferuje uruchomienie nowej w strefie", JSON.stringify(await przyciski(panel)) === JSON.stringify(["Uruchom maszynę"]) && /czystą maszynę/.test(await panel.innerText()), await panel.innerText());
  await panel.locator("button").click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("start: przycisk z karty maszyny otwiera to samo okno", (await licznik()).ostatniePrzygotowanie.akcja === "uruchom-maszyne");
  await okno.getByRole("button", { name: "Anuluj" }).click();
  await przejdz(strona, MASZYNY + "/linux-2");
  wynik("start: maszyna ze strefy bez wolnych gniazd nie ma przycisku uruchomienia", (await przyciski(strona.locator(".action-panel"))).length === 0 || !(await przyciski(strona.locator(".action-panel"))).includes("Uruchom maszynę"));
  wynik("start: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Maszyny: pobranie wyników przed zatrzymaniem ---------- */

async function scenariuszWynikowMaszyny(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, MASZYNY);
  const okno = strona.locator("#okno-akcji");
  const modal = strona.locator("#okno-wynikow-maszyny");
  const tekstModalu = async () => (await modal.innerText()).replace(/\s+/g, " ");
  const wierszLinuxa = strona.locator("#tabela-maszyny-linux tbody tr").filter({ has: strona.locator('a:text-is("Gniazdo 2")') });
  const wierszWindows = strona.locator("#tabela-maszyny-windows tbody tr").filter({ has: strona.locator('a:text-is("Gniazdo 1")') });
  await wierszLinuxa.waitFor({ timeout: 8000 });
  wynik("wyniki: maszyna uruchomiona z tej strony ma „Pobierz wyniki” i „Zatrzymaj maszynę”", JSON.stringify(await przyciski(wierszLinuxa)) === JSON.stringify(["Pobierz wyniki", "Zatrzymaj maszynę"]), (await przyciski(wierszLinuxa)).join("|"));
  wynik("wyniki: maszyna cudzej sesji ma tylko „Zatrzymaj maszynę”", JSON.stringify(await przyciski(wierszWindows)) === JSON.stringify(["Zatrzymaj maszynę"]));

  await wierszLinuxa.locator('button:text-is("Zatrzymaj maszynę"), button[data-tekst="Zatrzymaj maszynę"]').click();
  await modal.locator("#wyniki-maszyny-sciezki").waitFor({ timeout: 5000 });
  wynik("wyniki: zatrzymanie najpierw proponuje pobranie i ostrzega o utracie danych", /Zanim zatrzymasz maszynę/.test(await modal.locator("h2").innerText()) && /Maszyny są jednorazowe/.test(await tekstModalu()) && (await okno.evaluate((e) => e.open)) === false, await tekstModalu());
  wynik("wyniki: przyciski to „Anuluj”, „Pobierz wyniki” i „Zatrzymaj bez pobierania”", JSON.stringify(await przyciski(modal.locator(".window-stopka"))) === JSON.stringify(["Anuluj", "Pobierz wyniki", "Zatrzymaj bez pobierania"]), (await przyciski(modal.locator(".window-stopka"))).join("|"));
  wynik("wyniki: pole ścieżek ma fokus i podpowiedź dla katalogu pracy", (await modal.locator("#wyniki-maszyny-sciezki").evaluate((e) => document.activeElement === e)) && /względem katalogu pracy/.test(await tekstModalu()));
  await zrzut(strona, "wyniki-okno-1366");

  await modal.locator('button:text-is("Pobierz wyniki"), button[data-tekst="Pobierz wyniki"]').click();
  wynik("wyniki: pusta lista ścieżek ma komunikat i nie wysyła żądania", /Wpisz co najmniej jedną ścieżkę/.test(await tekstModalu()) && !(await licznik()).maszyny.wyniki.length);
  await modal.locator('button:text-is("Cały katalog pracy"), button[data-tekst="Cały katalog pracy"]').click();
  wynik("wyniki: „Cały katalog pracy” wpisuje kropkę", (await modal.locator("#wyniki-maszyny-sciezki").inputValue()) === ".");
  await modal.locator("#wyniki-maszyny-sciezki").fill("wyniki\n  raport.txt  \n\n");

  await stub("/_scenariusz", { maszyny_wyniki: "wolne" });
  const pobranie = strona.waitForEvent("download", { timeout: 10000 });
  await modal.locator('button:text-is("Pobierz wyniki"), button[data-tekst="Pobierz wyniki"]').click();
  await modal.locator(".loading").waitFor({ timeout: 3000 });
  wynik("wyniki: w czasie pobierania okno pokazuje postęp i blokuje przyciski", /Zbieram wyniki z maszyny/.test(await tekstModalu()) && (await modal.locator(".window-stopka button:disabled").count()) === 3 && (await modal.getAttribute("aria-busy")) === "true");
  await strona.keyboard.press("Escape");
  wynik("wyniki: Esc nie zamyka okna w trakcie pobierania", await modal.evaluate((e) => e.open));
  const plikPobrany = await pobranie;
  wynik("wyniki: przeglądarka pobiera archiwum z nazwą strefy i gniazda", plikPobrany.suggestedFilename() === "linux-gniazdo-2-wyniki.tar.gz", plikPobrany.suggestedFilename());
  const zadanie = (await licznik()).maszyny;
  wynik("wyniki: żądanie niesie serwer, strefę, gniazdo i przycięte ścieżki", JSON.stringify(zadanie.wyniki[0]) === JSON.stringify({ serwer: "danaco-nexus", strefa: "linux", gniazdo: 2, sciezki: ["wyniki", "raport.txt"] }), JSON.stringify(zadanie.wyniki));
  await modal.locator(".window-sukces").waitFor({ timeout: 5000 });
  wynik("wyniki: po pobraniu okno podaje archiwum i liczbę plików", /Archiwum linux-gniazdo-2-wyniki\.tar\.gz/.test(await tekstModalu()) && /3 pliki/.test(await tekstModalu()), await tekstModalu());
  wynik("wyniki: po pobraniu „Zatrzymaj maszynę” zastępuje „Zatrzymaj bez pobierania”", JSON.stringify(await przyciski(modal.locator(".window-stopka"))) === JSON.stringify(["Anuluj", "Pobierz jeszcze raz", "Zatrzymaj maszynę"]));
  wynik("wyniki: link do pobrania jest jednorazowy", (await licznik()).maszyny.pobrane.length === 1);

  await modal.locator('button:text-is("Zatrzymaj maszynę"), button[data-tekst="Zatrzymaj maszynę"]').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const stop = (await licznik()).ostatniePrzygotowanie;
  wynik("wyniki: „Zatrzymaj maszynę” przechodzi do zwykłego potwierdzenia zatrzymania", stop.akcja === "zatrzymaj-maszyne" && stop.cel.strefa === "linux" && stop.cel.gniazdo === 2 && !(await modal.evaluate((e) => e.open)), JSON.stringify(stop));
  await okno.getByRole("button", { name: "Anuluj" }).click();

  await stub("/_scenariusz", { maszyny_wyniki: "blad" });
  await wierszLinuxa.locator('button:text-is("Pobierz wyniki"), button[data-tekst="Pobierz wyniki"]').click();
  await modal.locator("#wyniki-maszyny-sciezki").fill("brak.txt");
  await modal.locator('button:text-is("Pobierz wyniki"), button[data-tekst="Pobierz wyniki"]').click();
  await modal.locator(".field-blad").waitFor({ timeout: 5000 });
  wynik("wyniki: odmowa brokera jest pokazana w oknie, a okno zostaje otwarte", /nie znaleziono żadnej ze wskazanych ścieżek/.test(await tekstModalu()) && await modal.evaluate((e) => e.open) && !/Zatrzymaj/.test(await tekstModalu()));
  wynik("wyniki: z karty „Pobierz wyniki” okno nie zawiera przycisku zatrzymania", JSON.stringify(await przyciski(modal.locator(".window-stopka"))) === JSON.stringify(["Zamknij", "Pobierz wyniki"]));
  await strona.keyboard.press("Escape");
  await wierszLinuxa.locator('button:text-is("Pobierz wyniki"), button[data-tekst="Pobierz wyniki"]').waitFor({ timeout: 3000 });
  wynik("wyniki: po zamknięciu fokus wraca do przycisku, który otworzył okno", await wierszLinuxa.locator('button:text-is("Pobierz wyniki"), button[data-tekst="Pobierz wyniki"]').evaluate((e) => document.activeElement === e));

  await wierszWindows.locator('button:text-is("Zatrzymaj maszynę"), button[data-tekst="Zatrzymaj maszynę"]').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("wyniki: maszyna cudzej sesji zatrzymuje się od razu przez zwykłe potwierdzenie", (await licznik()).ostatniePrzygotowanie.akcja === "zatrzymaj-maszyne" && !(await modal.evaluate((e) => e.open)));
  await okno.getByRole("button", { name: "Anuluj" }).click();

  await przejdz(strona, MASZYNY + "/linux-2");
  const panel = strona.locator(".action-panel");
  await panel.waitFor({ timeout: 8000 });
  wynik("wyniki: karta maszyny ma „Pobierz wyniki” i „Zatrzymaj maszynę”", JSON.stringify(await przyciski(panel)) === JSON.stringify(["Pobierz wyniki", "Zatrzymaj maszynę"]), (await przyciski(panel)).join("|"));
  const praca = strona.locator('#widok section[aria-labelledby="blok-praca-w-maszynie"]');
  wynik("wyniki: karta maszyny podaje polecenie pracy z identyfikatorem zadania", /sudo danaco-srodowisko --zadanie danaco-diagnostic linux shell/.test(await praca.innerText()), await praca.innerText());
  await przejdz(strona, MASZYNY + "/windows-1");
  wynik("wyniki: karta cudzej maszyny nie ma sekcji pracy ani pobierania", (await strona.locator('#widok section[aria-labelledby="blok-praca-w-maszynie"]').count()) === 0 && !(await przyciski(strona.locator(".action-panel"))).includes("Pobierz wyniki"));
  wynik("wyniki: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Telefon, dostępność i układ ---------- */

async function scenariuszTelefonuIDostepnosci(przegladarka) {
  const axe = zrodloAxe();
  for (const szerokosc of [400, 1366]) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, KONTENERY, { szerokosc });
    await strona.locator("#tabela-montowania").waitFor({ timeout: 10000 });
    wynik(`${szerokosc} px: lista kontenerów z montowaniami nie przewija się w poziomie`, await bezNadmiaru(strona));
    if (axe) {
      const naruszenia = await naruszeniaAxe(strona, axe);
      wynik(`dostępność ${szerokosc} px: lista kontenerów z woluminami`, naruszenia.length === 0, naruszenia.join("; "));
    }
    await widokListy(strona, "Według projektów").click();
    await strona.locator("#tabela-kontenery-nexus").waitFor({ timeout: 5000 });
    wynik(`${szerokosc} px: kontenery według projektów nie przewijają się w poziomie`, await bezNadmiaru(strona));
    if (axe) {
      const naruszenia = await naruszeniaAxe(strona, axe);
      wynik(`dostępność ${szerokosc} px: kontenery według projektów`, naruszenia.length === 0, naruszenia.join("; "));
    }
    await przejdz(strona, KONTENERY + "/nexus-minio-1");
    await strona.locator(".containers-montowanie").first().waitFor({ timeout: 8000 });
    wynik(`${szerokosc} px: karta kontenera z montowaniami nie przewija się w poziomie`, await bezNadmiaru(strona));
    if (axe) {
      const naruszenia = await naruszeniaAxe(strona, axe);
      wynik(`dostępność ${szerokosc} px: karta kontenera`, naruszenia.length === 0, naruszenia.join("; "));
    }
    await przejdz(strona, MASZYNY);
    await strona.locator("#tabela-maszyny-linux").waitFor({ timeout: 8000 });
    wynik(`${szerokosc} px: lista maszyn z przyciskami nie przewija się w poziomie`, await bezNadmiaru(strona));
    if (axe) {
      const naruszenia = await naruszeniaAxe(strona, axe);
      wynik(`dostępność ${szerokosc} px: lista maszyn`, naruszenia.length === 0, naruszenia.join("; "));
    }
    await strona.locator("#tabela-maszyny-linux tbody tr").filter({ has: strona.locator('a:text-is("Gniazdo 2")') }).locator('button:text-is("Zatrzymaj maszynę"), button[data-tekst="Zatrzymaj maszynę"]').evaluate((e) => e.click());
    const modal = strona.locator("#okno-wynikow-maszyny");
    await modal.locator("#wyniki-maszyny-sciezki").waitFor({ timeout: 5000 });
    const rozmiary = await modal.evaluate((e) => { const r = e.getBoundingClientRect(); return { lewa: r.left, prawa: r.right, szerokosc: window.innerWidth, wysokosc: r.height, okno: window.innerHeight }; });
    wynik(`${szerokosc} px: okno wyników mieści się na ekranie`, rozmiary.lewa >= 0 && rozmiary.prawa <= rozmiary.szerokosc && rozmiary.wysokosc <= rozmiary.okno, JSON.stringify(rozmiary));
    wynik(`${szerokosc} px: przyciski okna wyników mają min. 36 px wysokości`, (await modal.locator("button").evaluateAll((l) => l.every((b) => b.getBoundingClientRect().height >= 36))));
    await zrzut(strona, "wyniki-okno-" + szerokosc);
    if (axe) {
      const naruszenia = await naruszeniaAxe(strona, axe);
      wynik(`dostępność ${szerokosc} px: okno wyników`, naruszenia.length === 0, naruszenia.join("; "));
    }
    if (!axe) console.log("POMIN  brak axe-core: dostępność nie sprawdzona");
    wynik(`${szerokosc} px: brak błędów skryptu`, bledy.length === 0, bledy.join(" | "));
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
    const wszystkie = { scenariuszGrupowaniaKontenerow, scenariuszUsuwaniaKontenera, scenariuszWoluminow, scenariuszStartuMaszyny, scenariuszWynikowMaszyny, scenariuszTelefonuIDostepnosci };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
      await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok", montowania: "ok", maszyny_wyniki: "ok" });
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
