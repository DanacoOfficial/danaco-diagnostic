// Scenariusze widoku Sesje Claude w prawdziwej przeglądarce na serwerze próbnym API: pełna lista (procesy i sesje zapisane obu serwerów),
// brak znaczników szablonu, filtry (stan, serwer, konto, rodzaj, szukanie), katalog w eksploratorze, usunięcie przez kosz z potwierdzeniem,
// zakończenie sesji w użyciu zwykłym oknem potwierdzenia, opis i przebieg rozmowy ze stronami, polecenia przejęcia, błąd pobierania, 400 px i axe-core.
// Uruchomienie: node sesje-claude.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenariusze.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const { opcjaFiltra } = require("./pomoce-filtrow.cjs");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./kolejka.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED|ERR_EMPTY|ERR_INCOMPLETE|ERR_NETWORK/;
const KOD_BRAK_PRZEGLADARKI = 3;
const SERWER = "danaco-nexus";
const OBSZAR = `#/serwer/${SERWER}/sesje`;
const DANE = JSON.parse(fs.readFileSync(path.join(katalog, "sesje-claude.json"), "utf8"));
const W_UZYCIU = "6d66cf5f-fcac-4c65-9af2-1215149d8b26";
const DLUGA = "77777777-1111-4222-8333-777777777777";
const SEKRET = "ghp_" + "B".repeat(36);
const ZRZUTY = process.env.DANACO_ZRZUTY || null;
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}
const stub = (sciezka, tresc) => fetch(STUB + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) });
const licznik = () => fetch(STUB + "/_licznik").then((r) => r.json());
const plik = (nazwa, trasa) => "file://" + path.join(katalog, nazwa) + (trasa || "");
const ustaw = (scenariusz) => stub("/_scenariusz", Object.assign({ przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok", sesje_claude_blad: null }, scenariusz || {}));
const pauza = (ms) => new Promise((r) => setTimeout(r, ms));
const zapisana = (klucz) => DANE.listy[SERWER].sesje.find((s) => s.klucz === klucz);
const tekst = async (lokator) => (await lokator.innerText()).replace(/\s+/g, " ");

function zrodloAxe() {
  const kandydaci = [process.env.AXE_CORE, path.join(process.env.NODE_PATH || "", "axe-core", "axe.min.js"),
    path.join(process.env.NODE_PATH || "", "@axe-core", "cli", "node_modules", "axe-core", "axe.min.js")];
  for (const sciezka of kandydaci) if (sciezka && fs.existsSync(sciezka)) return fs.readFileSync(sciezka, "utf8");
  return null;
}
const SKRYPT_SESJI = () => {
  try { sessionStorage.setItem("danaco-diagnostic-sesja", "sesja-testowa"); } catch (_) { /* brak pamięci karty */ }
};

async function otworz(przegladarka, opcje = {}) {
  const kontekst = await przegladarka.newContext({
    viewport: { width: opcje.szerokosc || 1366, height: opcje.wysokosc || 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: "light",
    permissions: ["clipboard-read", "clipboard-write"],
  });
  await kontekst.addInitScript(SKRYPT_SESJI);
  const strona = await kontekst.newPage();
  const bledy = [];
  strona.on("console", (m) => { if (["error", "warning"].includes(m.type()) && !IGNOROWANE_BLEDY.test(m.text())) bledy.push(m.text()); });
  strona.on("pageerror", (blad) => bledy.push("wyjątek: " + blad.message));
  await strona.goto(plik("zywa.html", opcje.trasa || OBSZAR));
  await strona.waitForFunction(() => /Na żywo|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  return { kontekst, strona, bledy };
}
const wiersze = (strona) => strona.locator("#tabela-sesje tbody tr");
const wiersz = (strona, wzorzec) => strona.locator("#tabela-sesje tbody tr", { hasText: wzorzec });
async function czekajNaListe(strona) {
  await strona.locator("#tabela-sesje tbody tr", { hasText: "Pytanie numer 1 o porządek sesji" }).waitFor({ timeout: 15000 });
}
const filtr = (strona, grupa, wzorzec) => opcjaFiltra(strona, wzorzec, grupa);
const bezNadmiaru = (strona) => strona.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);
async function zrzut(strona, nazwa) {
  if (ZRZUTY) await strona.screenshot({ path: path.join(ZRZUTY, "sesje-claude-" + nazwa + ".png"), fullPage: true });
}
async function dostepnosc(strona, nazwa) {
  const axe = zrodloAxe();
  if (!axe) { console.log("POMIN  " + nazwa + ": brak biblioteki axe-core (ustaw AXE_CORE)"); return; }
  await strona.waitForFunction(() => !/wejscie-/.test(document.querySelector("#widok").className));
  // Przewinięta strona chowa część przycisków pod przyklejonym nagłówkiem, co axe-core liczy jako za mały cel; audyt idzie od góry strony.
  await strona.evaluate(() => window.scrollTo(0, 0));
  await strona.mouse.move(1, 1);
  await strona.keyboard.press("Escape");
  await strona.waitForFunction(() => document.querySelector("#dymek").hidden, null, { timeout: 5000 }).catch(() => null);
  await pauza(400);
  await strona.evaluate(axe);
  const naruszenia = await strona.evaluate(async () => (await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } })).violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")));
  wynik(nazwa + ": dostępność (axe-core)", naruszenia.length === 0, naruszenia.join("; "));
}

/* ---------- Sesje do odzyskania: przerwana limitem konta z „Przejmij” (terminal z poleceniem przejęcia) i „Kopiuj polecenie” ---------- */

async function scenariuszOdzyskania(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await czekajNaListe(strona);
  await filtr(strona, "Filtr według serwera", /^Wszystkie serwery/).click();
  const w = wiersz(strona, "Praca przerwana na limicie konta");
  await w.waitFor({ timeout: 8000 });
  const t = await tekst(w);
  const przejmij = w.locator("a", { hasText: "Przejmij" });
  const adres = (await przejmij.count()) === 1 ? decodeURIComponent(await przejmij.getAttribute("href")) : "";
  wynik("odzyskanie: sesja z błędem limitu ma stan „Przerwana limitem”", /Przerwana limitem/.test(t), t);
  wynik("odzyskanie: „Przejmij” otwiera terminal serwera z poleceniem przejęcia", /#\/serwer\/danaco-server\/terminal/.test(adres) && /danaco-session-takeover[ +]aaaaaaaa[ +]--uruchom/.test(adres), adres);
  wynik("odzyskanie: „Kopiuj” (polecenie przejęcia) przy sesji", (await w.locator("button", { hasText: "Kopiuj" }).count()) === 1);
  const statystyka = await tekst(strona.locator(".statystyki-statystyka", { hasText: "Do odzyskania" }));
  wynik("odzyskanie: statystyka „Do odzyskania”", /\b1\b/.test(statystyka), statystyka);
  await filtr(strona, "Stan sesji", /^Przerwana limitem/).click();
  const tylko = await wiersze(strona).allInnerTexts();
  wynik("odzyskanie: filtr stanu „Przerwana limitem”", tylko.length === 1 && /Praca przerwana/.test(tylko[0]), tylko.join(" | ").slice(0, 300));
  await dostepnosc(strona, "sesje do odzyskania");
  await zrzut(strona, "odzyskanie");
  wynik("odzyskanie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Pełna lista, znaczniki szablonu, filtry ---------- */

async function scenariuszListy(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await czekajNaListe(strona);
  const widok = await tekst(strona.locator("#widok"));
  wynik("lista: bez znaczników i podpowiedzi szablonu README", !/<!--|uzupełnia agent|szablon: uzupełnij/.test(widok), widok.slice(0, 200));
  const liczbaZapisanych = DANE.listy[SERWER].sesje.length;
  const odczytyObuSerwerow = (stan) => ["danaco-nexus", "danaco-server"].every((s) => stan.sesjeClaude.odczyty.some((o) => o.odczyt === "sesje-claude" && o.serwer === s));
  // Lista pokazuje się po odpowiedzi pierwszego serwera, a odczyt drugiego może dotrzeć później (pod obciążeniem po ponad sekundzie): czekamy na oba.
  let l = await licznik();
  for (let proba = 0; proba < 50 && !odczytyObuSerwerow(l); proba += 1) {
    await new Promise((r) => setTimeout(r, 100));
    l = await licznik();
  }
  wynik("lista: sesje zapisane pobrane z obu serwerów", odczytyObuSerwerow(l), JSON.stringify(l.sesjeClaude.odczyty));
  const wUzyciu = wiersz(strona, "Rozbudowa asystenta");
  wynik("lista: sesja zapisana i jej proces to jeden wiersz (aktywna, Zakończ, bez Usuń)", (await wUzyciu.count()) === 1 && /Aktywna/.test(await tekst(wUzyciu)) && (await wUzyciu.locator("button", { hasText: "Zakończ" }).count()) === 1 && (await wUzyciu.locator("button", { hasText: "Usuń" }).count()) === 0, await tekst(wUzyciu));
  const dluga = wiersz(strona, "Pytanie numer 1 o porządek sesji");
  const tekstDlugiej = await tekst(dluga);
  wynik("lista: sesja bez uzupełnionego celu ma „bez opisu”, katalog projektu i stan Zapisana", /bez opisu/.test(tekstDlugiej) && /danaco-diagnostic\/repozytorium/.test(tekstDlugiej) && /Zapisana/.test(tekstDlugiej) && /Aplikacja Claude/.test(tekstDlugiej), tekstDlugiej);
  wynik("lista: zapisana sesja ma Katalog i Usuń", (await dluga.locator("a", { hasText: "Katalog" }).count()) === 1 && (await dluga.locator("button", { hasText: "Usuń" }).count()) === 1);
  wynik("lista: sesja Code CLI aplikacji z miejscem projektu", /Code CLI aplikacji/.test(await tekst(wiersz(strona, "Pytanie klienta Nexusa"))), await tekst(wiersz(strona, "Pytanie klienta Nexusa")));
  wynik("lista: podagent i bezczynna sesja z procesu bez zapisu", (await wiersz(strona, "Podagent").count()) >= 1 && /Bezczynna od 3 godz\./.test(await tekst(strona.locator("#tabela-sesje"))));
  wynik("lista: sesja drugiego serwera ukryta przy filtrze bieżącego serwera", (await wiersz(strona, "Porządek w katalogach agenta").count()) === 0);
  const statystyka = await tekst(strona.locator(".statystyki-statystyka", { hasText: "Zapisane na dysku" }));
  wynik("lista: statystyka sesji zapisanych", statystyka.includes(String(liczbaZapisanych)), statystyka);
  const konta = await tekst(strona.locator("#tabela-katalogi-sesji"));
  wynik("lista: zapisane sesje według kont z odczytu", /danaco-diagnostic-agent/.test(konta) && /działające/i.test(konta), konta);

  await filtr(strona, "Stan sesji", /^Zapisane/).click();
  const stany = await wiersze(strona).allInnerTexts();
  wynik("filtr: stan „Zapisane” zostawia tylko zapisane", stany.length >= 2 && stany.every((w) => /Zapisana/.test(w)), stany.join(" | ").slice(0, 300));
  await filtr(strona, "Stan sesji", /^Wszystkie/).click();
  await filtr(strona, "Filtr według serwera", /^Wszystkie serwery/).click();
  wynik("filtr: wszystkie serwery pokazują sesję danaco-server", (await wiersz(strona, "Porządek w katalogach agenta").count()) === 1);
  await filtr(strona, "Filtr według konta", /^agent/).click();
  const agent = await wiersze(strona).allInnerTexts();
  wynik("filtr: konto agent", agent.length === 1 && /Porządek w katalogach agenta/.test(agent[0]), agent.join(" | "));
  await filtr(strona, "Filtr według konta", /^Wszystkie konta/).click();
  await filtr(strona, "Filtr według rodzaju", /^Asystent|^Code CLI aplikacji/).first().click();
  wynik("filtr: rodzaj Code CLI aplikacji", (await wiersze(strona).allInnerTexts()).every((w) => /Code CLI aplikacji|Asystent/.test(w)));
  await filtr(strona, "Filtr według rodzaju", /^Każdy rodzaj/).click();
  await strona.locator(".pole-szukaj").fill("repozytorium");
  const szukane = await wiersze(strona).allInnerTexts();
  wynik("szukanie po ścieżce projektu", szukane.length === 1 && /Pytanie numer 1/.test(szukane[0]), szukane.join(" | ").slice(0, 300));
  await strona.locator(".pole-szukaj").fill("nie-ma-takiej-sesji");
  wynik("szukanie bez wyników: komunikat z czyszczeniem filtra", /Żadna sesja nie pasuje do filtra/.test(await tekst(strona.locator("#tabela-sesje"))));
  await strona.locator("#tabela-sesje button", { hasText: "Wyczyść filtr" }).click();
  wynik("czyszczenie filtra przywraca listę wszystkich serwerów", (await wiersz(strona, "Porządek w katalogach agenta").count()) === 1);
  await dostepnosc(strona, "lista sesji 1366 px");
  await zrzut(strona, "lista-1366");
  wynik("lista: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszTelefonu(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, { szerokosc: 400, wysokosc: 800 });
  await czekajNaListe(strona);
  wynik("telefon 400 px: lista sesji bez poziomego przewijania", await bezNadmiaru(strona));
  await zrzut(strona, "lista-400");
  await dostepnosc(strona, "lista sesji 400 px");
  await strona.goto(plik("zywa.html", `${OBSZAR}/${DLUGA}`));
  await strona.locator("h1", { hasText: "Pytanie numer 1" }).waitFor({ timeout: 10000 });
  await strona.locator("button", { hasText: "Pokaż najnowsze" }).click();
  await strona.locator(".sesje-claude-przebieg li").first().waitFor({ timeout: 10000 });
  wynik("telefon 400 px: szczegóły z przebiegiem bez poziomego przewijania", await bezNadmiaru(strona));
  await zrzut(strona, "szczegoly-400");
  wynik("telefon: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszBleduPobierania(przegladarka) {
  await ustaw({ sesje_claude_blad: "danaco-server" });
  const { kontekst, strona } = await otworz(przegladarka);
  await czekajNaListe(strona);
  const komunikat = strona.locator(".komunikat", { hasText: "Nie udało się pobrać sesji zapisanych" });
  await komunikat.waitFor({ timeout: 10000 });
  wynik("błąd jednego serwera: komunikat z nazwą serwera i „Spróbuj ponownie”, lista drugiego serwera zostaje", /danaco-server/.test(await komunikat.innerText()) && (await komunikat.locator("button", { hasText: "Spróbuj ponownie" }).count()) === 1);
  await stub("/_ustaw", { sesje_claude_blad: null });
  await komunikat.locator("button", { hasText: "Spróbuj ponownie" }).click();
  await strona.waitForFunction(() => !/Nie udało się pobrać sesji zapisanych/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("błąd: ponowienie pobiera listę", true);
  await kontekst.close();
}

/* ---------- Katalog w eksploratorze, usunięcie przez kosz, zakończenie sesji w użyciu ---------- */

async function scenariuszKatalogu(przegladarka) {
  await ustaw();
  const { kontekst, strona } = await otworz(przegladarka);
  await czekajNaListe(strona);
  const sesja = zapisana(DLUGA);
  await wiersz(strona, "Pytanie numer 1 o porządek sesji").locator("a", { hasText: "Katalog" }).click();
  await strona.waitForFunction((cel) => location.hash === cel, `#/serwer/${SERWER}/pliki/${encodeURIComponent(sesja.katalog_sesji)}`, { timeout: 5000 }).catch(() => null);
  wynik("Katalog otwiera katalog sesji w eksploratorze", await strona.evaluate(() => location.hash) === `#/serwer/${SERWER}/pliki/${encodeURIComponent(sesja.katalog_sesji)}`, await strona.evaluate(() => location.hash));
  await kontekst.close();
}

async function scenariuszUsuniecia(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await czekajNaListe(strona);
  await wiersz(strona, "Pytanie numer 1 o porządek sesji").locator("button", { hasText: "Usuń" }).click();
  const okno = strona.locator("#okno-akcji");
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const tresc = await tekst(okno);
  wynik("usunięcie: okno potwierdzenia z opisem z usługi (kosz, ścieżki)", /Usunąć sesję/.test(tresc) && /do kosza/.test(tresc) && tresc.includes(zapisana(DLUGA).katalog_sesji), tresc.slice(0, 400));
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  const l = await licznik();
  wynik("usunięcie: akcja usun-sesje-claude z kluczem sesji", l.sesjeClaude.wykonania.length === 1 && l.sesjeClaude.wykonania[0].akcja === "usun-sesje-claude" && l.sesjeClaude.wykonania[0].cel.sesja === DLUGA, JSON.stringify(l.sesjeClaude.wykonania));
  wynik("usunięcie: komunikat o koszu", /trafiła do kosza/.test(await tekst(okno)));
  await okno.locator("#okno-zamknij-koncowe").click();
  await strona.waitForFunction(() => !/Pytanie numer 1 o porządek sesji/.test(document.querySelector("#tabela-sesje").textContent), null, { timeout: 15000 }).catch(() => null);
  wynik("usunięcie: sesja znika z listy po odświeżeniu", (await wiersz(strona, "Pytanie numer 1 o porządek sesji").count()) === 0);
  wynik("usunięcie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszZakonczenia(przegladarka) {
  await ustaw();
  const { kontekst, strona } = await otworz(przegladarka);
  await czekajNaListe(strona);
  await wiersz(strona, "Rozbudowa asystenta").locator("button", { hasText: "Zakończ" }).click();
  const okno = strona.locator("#okno-akcji");
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("zakończenie sesji w użyciu: wyraźne ostrzeżenie i wysokie ryzyko, bez pola do wpisywania słowa", /w użyciu/.test(await tekst(okno)) && /Ryzyko wysokie/.test(await tekst(okno)) && (await okno.locator("input, textarea").count()) === 0 && !/wpisz/i.test(await tekst(okno)));
  let l = await licznik();
  wynik("zakończenie: samo otwarcie okna nic nie wysyła", l.sesjeClaude.wykonania.length === 0);
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  l = await licznik();
  wynik("zakończenie: akcja zakoncz-sesje-claude z PID i czasem startu, bez wpisanego słowa", l.sesjeClaude.wykonania.length === 1 && l.sesjeClaude.wykonania[0].akcja === "zakoncz-sesje-claude" && l.sesjeClaude.wykonania[0].cel.pid === 7100 && l.sesjeClaude.wykonania[0].potwierdzenie === null, JSON.stringify(l.sesjeClaude.wykonania));
  await kontekst.close();
}

/* ---------- Szczegóły: opis, przebieg ze stronami, przejęcie ---------- */

async function scenariuszSzczegolow(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await czekajNaListe(strona);
  await wiersz(strona, "Pytanie numer 1 o porządek sesji").locator("a.tabela-nazwa-wiersza").click();
  await strona.locator("h1", { hasText: "Pytanie numer 1" }).waitFor({ timeout: 10000 });
  wynik("szczegóły: adres sesji zapisanej", await strona.evaluate(() => location.hash) === `${OBSZAR}/${DLUGA}`, await strona.evaluate(() => location.hash));
  const glowna = await tekst(strona.locator("#widok"));
  wynik("szczegóły: bez opisu zamiast znaczników szablonu", /Bez opisu/.test(glowna) && !/<!--|uzupełnia agent/.test(glowna));
  const przejecie = await tekst(strona.locator("section", { hasText: "Przejmij sesję" }).last());
  wynik("szczegóły: polecenia przejęcia i wznowienia", przejecie.includes("danaco-session-takeover 77777777 --uruchom") && przejecie.includes("claude --resume " + DLUGA) && przejecie.includes("cd /danaco-nexus/danaco-projects/danaco-diagnostic/repozytorium"), przejecie);
  wynik("szczegóły: linki do katalogu sesji i projektu w eksploratorze", (await strona.locator(`a[href="#/serwer/${SERWER}/pliki/${encodeURIComponent(zapisana(DLUGA).katalog_sesji)}"]`).count()) >= 1
    && (await strona.locator(`a[href="#/serwer/${SERWER}/pliki/${encodeURIComponent("/danaco-nexus/danaco-projects/danaco-diagnostic/repozytorium")}"]`).count()) === 1);

  await strona.locator("button", { hasText: "Pokaż opis" }).click();
  const opis = strona.locator(".sesje-claude-opis");
  await opis.waitFor({ timeout: 10000 });
  const tekstOpisu = await opis.innerText();
  wynik("opis: README bez komentarzy i podpowiedzi szablonu", /## Cel/.test(tekstOpisu) && !/<!--|uzupełnia agent|co zrobione/.test(tekstOpisu), tekstOpisu.slice(0, 200));

  await strona.locator("button", { hasText: "Pokaż najnowsze" }).click();
  const wpisy = strona.locator(".sesje-claude-przebieg li");
  await wpisy.first().waitFor({ timeout: 10000 });
  const najnowsze = await strona.locator(".sesje-claude-przebieg").innerText();
  wynik("przebieg: najnowsze wpisy z rolami i skrótem narzędzia", /Pytanie numer 6/.test(najnowsze) && /Narzędzie: Bash/.test(najnowsze) && /Przegląd katalogu 6/.test(najnowsze), najnowsze.slice(0, 300));
  wynik("przebieg: na końcu rozmowy „Dalsze” jest niedostępne", await strona.locator("button", { hasText: "Dalsze" }).getAttribute("aria-disabled") === "true");
  await strona.locator("button", { hasText: "Wcześniejsze" }).click();
  await strona.waitForFunction(() => !/Pytanie numer 6/.test(document.querySelector(".sesje-claude-przebieg").textContent), null, { timeout: 10000 }).catch(() => null);
  const wczesniejsze = await strona.locator(".sesje-claude-przebieg").innerText();
  wynik("przebieg: „Wcześniejsze” pokazuje starsze wpisy", !/Pytanie numer 6/.test(wczesniejsze) && /numer [45]/.test(wczesniejsze), wczesniejsze.slice(0, 200));
  await strona.locator("button", { hasText: "Od początku" }).click();
  await strona.waitForFunction(() => /Pytanie numer 1 o/.test(document.querySelector(".sesje-claude-przebieg").textContent), null, { timeout: 10000 }).catch(() => null);
  const poczatek = await strona.locator(".sesje-claude-przebieg").innerText();
  wynik("przebieg: „Od początku” zaczyna od pierwszego pytania", /Pytanie numer 1 o/.test(poczatek), poczatek.slice(0, 200));
  wynik("przebieg: hasło w treści zasłonięte", /Pytanie numer 2/.test(poczatek) && poczatek.includes("•••") && !poczatek.includes(SEKRET), poczatek.slice(0, 300));
  wynik("przebieg: na początku rozmowy „Wcześniejsze” jest niedostępne", await strona.locator("button", { hasText: "Wcześniejsze" }).getAttribute("aria-disabled") === "true");
  await strona.locator("button", { hasText: "Dalsze" }).click();
  await strona.waitForFunction(() => !/Pytanie numer 1 o/.test(document.querySelector(".sesje-claude-przebieg").textContent), null, { timeout: 10000 }).catch(() => null);
  const druga = await strona.locator(".sesje-claude-przebieg").innerText();
  wynik("przebieg: „Dalsze” pokazuje kolejne wpisy z oznaczonym błędem narzędzia", /Pytanie numer 3/.test(druga) && (await strona.locator(".sesje-claude-wpis-blad").count()) === 1, druga.slice(0, 200));
  await dostepnosc(strona, "szczegóły sesji 1366 px");
  await zrzut(strona, "szczegoly-1366");
  const l = await licznik();
  wynik("przebieg: zapytania z kierunkiem i pozycją", l.sesjeClaude.odczyty.some((o) => o.odczyt === "sesja-przebieg" && o.parametry.kierunek === "wstecz" && Number.isFinite(o.parametry.od)), JSON.stringify(l.sesjeClaude.odczyty.filter((o) => o.odczyt === "sesja-przebieg").map((o) => o.parametry)));
  wynik("szczegóły: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszProcesuSesji(przegladarka) {
  await ustaw();
  const { kontekst, strona } = await otworz(przegladarka, { trasa: `${OBSZAR}/7100-8100` });
  await strona.locator("h1").waitFor({ timeout: 10000 });
  const glowna = await tekst(strona.locator("#widok"));
  wynik("proces sesji w użyciu: można zakończyć, link do opisu i przebiegu", /zakończ/i.test(glowna) && (await strona.locator("button", { hasText: "Zakończ sesję" }).count()) === 1
    && (await strona.locator(`a[href="${OBSZAR}/${W_UZYCIU}"]`).count()) === 1, glowna.slice(0, 300));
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
    const wszystkie = { scenariuszOdzyskania, scenariuszListy, scenariuszTelefonu, scenariuszBleduPobierania, scenariuszKatalogu, scenariuszUsuniecia, scenariuszZakonczenia, scenariuszSzczegolow, scenariuszProcesuSesji };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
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
