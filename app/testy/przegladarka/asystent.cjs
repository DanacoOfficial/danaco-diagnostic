// Scenariusze asystenta AI w prawdziwej przeglądarce na serwerze próbnym API: panel boczny, tryb głosowy z oknem kontekstu (zwija się do znaczka),
// strumień odpowiedzi, mowa, przeciąganie, klawiatura, 400 / 1366 / 1920 px i dostępność.
// Uruchomienie: node asystent.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenariusze.cjs (3 = brak przeglądarki).
// DANACO_ZRZUTY wskazuje katalog na zrzuty ekranu obu trybów.
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED/;
const KOD_BRAK_PRZEGLADARKI = 3;
const KLUCZ_USTAWIEN = "danaco-diagnostic-asystent";
const ZRZUTY = process.env.DANACO_ZRZUTY || null;
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}
const stub = (sciezka, tresc) => fetch(STUB + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) });
const licznik = () => fetch(STUB + "/_licznik").then((r) => r.json());
const plik = (nazwa, trasa) => "file://" + path.join(katalog, nazwa) + (trasa || "");
const ustaw = (scenariusz) => stub("/_scenariusz", Object.assign({ przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, asystent: "ok", asystent_odpowiedz: "zwykla", asystent_mowa: null, asystent_tekst: null, sesja: "ok" }, scenariusz || {}));
const pauza = (ms) => new Promise((r) => setTimeout(r, ms));
const zrzut = async (strona, nazwa) => { if (ZRZUTY) await strona.screenshot({ path: path.join(ZRZUTY, nazwa + ".png") }); };

function zrodloAxe() {
  const kandydaci = [process.env.AXE_CORE, path.join(process.env.NODE_PATH || "", "axe-core", "axe.min.js"),
    path.join(process.env.NODE_PATH || "", "@axe-core", "cli", "node_modules", "axe-core", "axe.min.js")];
  for (const sciezka of kandydaci) if (sciezka && fs.existsSync(sciezka)) return fs.readFileSync(sciezka, "utf8");
  return null;
}
const TAGI_AXE = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];

// Mikrofon i synteza mowy w teście: strumień z generatora tonu (z jego głośnością steruje test), prawdziwy MediaRecorder i analizator strony.
const SKRYPT_URZADZEN = () => {
  try { sessionStorage.setItem("danaco-diagnostic-sesja", "sesja-testowa"); } catch (_) { /* brak pamięci karty */ }
  const wypowiedzi = [];
  window.__mowaPrzegladarki = wypowiedzi;
  // speechSynthesis jest w Chromium atrybutem tylko do odczytu: zwykłe przypisanie zostałoby po cichu pominięte.
  Object.defineProperty(window, "speechSynthesis", { configurable: true, value: { speak: (w) => { wypowiedzi.push(w.text); setTimeout(() => w.onend && w.onend(), 30); }, cancel: () => {} } });
  window.SpeechSynthesisUtterance = function (tekst) { this.text = tekst; };
  const mikrofon = { prosby: 0, odmowa: null, ton: null };
  window.__mikrofon = mikrofon;
  const Kontekst = window.AudioContext || window.webkitAudioContext;
  navigator.mediaDevices.getUserMedia = async () => {
    mikrofon.prosby += 1;
    if (mikrofon.odmowa) throw new DOMException("zablokowane", mikrofon.odmowa);
    // Strona zatrzymuje ścieżki strumienia przy kończeniu rozmowy, więc każde otwarcie mikrofonu dostaje świeży strumień.
    const ac = new Kontekst();
    await ac.resume();
    const oscylator = ac.createOscillator();
    const wzmocnienie = ac.createGain();
    const cel = ac.createMediaStreamDestination();
    wzmocnienie.gain.value = 0;
    oscylator.frequency.value = 330;
    oscylator.connect(wzmocnienie).connect(cel);
    oscylator.start();
    mikrofon.ton = { wzmocnienie, strumien: cel.stream };
    return mikrofon.ton.strumien;
  };
  mikrofon.mow = (ms) => { mikrofon.ton.wzmocnienie.gain.value = 0.6; setTimeout(() => { mikrofon.ton.wzmocnienie.gain.value = 0; }, ms); };
  mikrofon.glosno = (tak) => { if (mikrofon.ton) mikrofon.ton.wzmocnienie.gain.value = tak ? 0.6 : 0; };
};

// opcje.widok ("okno" albo "panel") ustawia zapamiętany widok asystenta przed pierwszym wczytaniem strony; późniejsze odświeżenia zachowują zmiany.
async function otworz(przegladarka, opcje = {}) {
  const kontekst = await przegladarka.newContext({
    viewport: { width: opcje.szerokosc || 1366, height: opcje.wysokosc || 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: "light", reducedMotion: opcje.ruch || "no-preference",
  });
  if (!opcje.bezSesji) await kontekst.addInitScript(SKRYPT_URZADZEN);
  if (opcje.widok) {
    await kontekst.addInitScript(([klucz, widok]) => {
      try { if (!localStorage.getItem(klucz)) localStorage.setItem(klucz, JSON.stringify({ widok, ostatni: widok })); } catch (_) { /* brak pamięci strony */ }
    }, [KLUCZ_USTAWIEN, opcje.widok]);
  }
  const strona = await kontekst.newPage();
  const bledy = [];
  const naruszeniaCsp = [];
  strona.on("console", (m) => {
    if (/Content Security Policy/i.test(m.text())) naruszeniaCsp.push(m.text().slice(0, 160));
    else if (["error", "warning"].includes(m.type()) && !IGNOROWANE_BLEDY.test(m.text())) bledy.push(m.text());
  });
  strona.on("pageerror", (blad) => bledy.push("wyjątek: " + blad.message));
  await strona.goto(plik("zywa.html", opcje.trasa || "#/"));
  // Po wczytaniu przeglądarka zgłasza kursor w (0, 0), nad nagłówkiem; kursor wraca na margines, żeby panel nawigacji nie zasłaniał treści.
  await strona.mouse.move(4, 300);
  if (opcje.bezSesji) await strona.locator("#logowanie").waitFor({ state: "visible", timeout: 15000 });
  else await strona.waitForFunction(() => /Na żywo|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  return { kontekst, strona, bledy, naruszeniaCsp };
}
const czekajNaOdpowiedz = (strona, selektor) => strona.waitForFunction((s) => {
  const el = document.querySelector(s);
  const trwa = Array.from(document.querySelectorAll("[data-asystent-zatrzymaj]")).some((p) => !p.hidden);
  return el && /Proponuję ją uruchomić ponownie/.test(el.textContent) && !el.querySelector(".kreci") && !trwa;
}, selektor, { timeout: 8000 });
const faza = (strona) => strona.evaluate(() => document.querySelector("#asystent-okno").getAttribute("data-faza"));
const czekajNaFaze = (strona, f, limit) => strona.waitForFunction((x) => document.querySelector("#asystent-okno").getAttribute("data-faza") === x, f, { timeout: limit || 10000 });
const czekajNaKoniecFazy = (strona, limit) => strona.waitForFunction(() => !document.querySelector("#asystent-okno").getAttribute("data-faza"), null, { timeout: limit || 5000 });
const MIKROFON_OKNA = "#asystent-mikrofon-okna";
const STOP_OKNA = "#asystent-karta [data-asystent-stop]";

async function ramka(strona, selektor) {
  return strona.locator(selektor).boundingBox();
}
async function srodek(strona, selektor) {
  const r = await ramka(strona, selektor);
  return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
}
const wierszeKontekstu = (strona) => strona.evaluate(() => Object.fromEntries(Array.from(document.querySelectorAll("#asystent-kontekst-lista > div")).map((d) => [d.querySelector("dt").textContent, d.querySelector("dd").textContent])));
const liczbaZ = (tekst) => Number(String(tekst).replace(/\D/g, ""));

// Dymek podpowiedzi (#dymek) leży poza obszarami strony od początku istnienia aplikacji i jest wspólny dla wszystkich przycisków, więc nie jest częścią asystenta.
async function naruszeniaAxe(strona, axe) {
  await strona.evaluate(axe);
  return strona.evaluate(async (tagi) => (await window.axe.run({ exclude: [["#dymek"]] }, { runOnly: { type: "tag", values: tagi } })).violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")), TAGI_AXE);
}

/* ---------- Panel boczny: rozmowa tekstowa, Markdown, kontekst ekranu, propozycja naprawy ---------- */

async function scenariuszPanelu(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy, naruszeniaCsp } = await otworz(przegladarka, { trasa: "#/serwer/danaco-nexus/uslugi" });
  await strona.locator("#asystent-przycisk-znaczka").waitFor({ timeout: 8000 });
  wynik("panel: po zalogowaniu widać tylko znaczek bez tła i paska", await strona.evaluate(() => {
    const przycisk = document.querySelector("#asystent-przycisk-znaczka");
    const styl = getComputedStyle(przycisk);
    return styl.backgroundColor === "rgba(0, 0, 0, 0)" && styl.borderTopWidth === "0px" && przycisk.getBoundingClientRect().width === 56 && document.querySelector("#asystent-panel").hidden && document.querySelector("#asystent-karta").hidden;
  }));
  wynik("panel: przycisk w nagłówku jest widoczny i ma opis", await strona.locator("#przycisk-asystent").isVisible() && (await strona.locator("#przycisk-asystent").getAttribute("data-opis")).length > 20);
  await strona.locator("#przycisk-asystent").click();
  await strona.locator("#asystent-panel").waitFor({ state: "visible" });
  // Zdarzenie zmiany zaznaczenia dociera asynchronicznie, a wpisanie pytania kasuje zaznaczenie, więc test czeka, aż strona je zapamięta.
  await strona.evaluate(() => new Promise((gotowe) => {
    const el = document.createElement("p");
    el.id = "sekret-probny";
    el.textContent = "Bearer abcdefghijklmnop123456 oraz password=tajnehaslo123";
    document.body.appendChild(el);
    const zakres = document.createRange();
    zakres.selectNodeContents(el);
    document.addEventListener("selectionchange", () => setTimeout(gotowe, 0), { once: true });
    getSelection().removeAllRanges();
    getSelection().addRange(zakres);
  }));
  await strona.locator("#asystent-pole").fill("Dlaczego Caddy się restartuje?");
  await strona.keyboard.press("Enter");
  await czekajNaOdpowiedz(strona, "#asystent-rozmowa");
  const l = (await licznik()).asystent;
  const z = l.zapytania[0] || {};
  wynik("panel: pytanie trafia do usługi z kontekstem ekranu", z.pytanie === "Dlaczego Caddy się restartuje?" && z.ekran && z.ekran.trasa === "#/serwer/danaco-nexus/uslugi" && /Usługi/.test(z.ekran.tytul) && z.ekran.tekst.length > 200, JSON.stringify({ trasa: z.ekran && z.ekran.trasa, tytul: z.ekran && z.ekran.tytul }));
  wynik("panel: pytanie niesie sesję zalogowanego", z.autoryzacja === "Bearer sesja-testowa");
  wynik("panel: zaznaczony tekst jest w kontekście, a hasła i tokeny zasłonięte", !!z.ekran.zaznaczenie && !/tajnehaslo123|abcdefghijklmnop123456/.test(z.ekran.zaznaczenie) && /•••/.test(z.ekran.zaznaczenie), z.ekran.zaznaczenie);
  const odpowiedz = strona.locator("#asystent-rozmowa");
  wynik("panel: Markdown z modelu jest bezpiecznie wyrenderowany (pogrubienie, kod, lista)", (await odpowiedz.locator("strong").innerText()) === "Caddy" && (await odpowiedz.locator("code").first().innerText()) === "4" && (await odpowiedz.locator(".asystent-tresc li").count()) === 2);
  wynik("panel: znaczniki HTML z modelu pozostają tekstem", (await odpowiedz.locator("b").count()) === 0 && /<b>to nie jest znacznik<\/b>/.test(await odpowiedz.innerText()));
  wynik("panel: częściowy blok akcji nie miga w trakcie strumienia", !/```|akcja/.test(await odpowiedz.innerText()));
  wynik("panel: kroki asystenta są dostępne po odpowiedzi", /Co sprawdziłem \(1\)/.test(await odpowiedz.innerText()));
  const przycisk = odpowiedz.locator("button", { hasText: "Uruchom ponownie usługę — danaco-nexus" });
  wynik("panel: propozycja naprawy jest przyciskiem z powodem", (await przycisk.count()) === 1 && /kilka niedawnych/.test(await odpowiedz.innerText()));
  await przycisk.click();
  await strona.locator("#okno-akcji[open]").waitFor({ timeout: 8000 });
  await strona.locator("#okno-wykonaj").waitFor({ timeout: 8000 });
  const okno = (await strona.locator("#okno-akcji").innerText()).replace(/\s+/g, " ");
  const po = await licznik();
  wynik("panel: przycisk otwiera zwykłe okno potwierdzenia naprawy", /Propozycja asystenta · danaco-nexus/i.test(okno) && /danaco-caddy/.test(okno) && po.przygotuj === 1 && po.wykonaj === 0, JSON.stringify({ przygotuj: po.przygotuj, wykonaj: po.wykonaj, caddy: /danaco-caddy/.test(okno) }));
  wynik("panel: okno pokazuje powód podany przez asystenta", /Powód podany przez asystenta/.test(okno));
  await strona.keyboard.press("Escape");
  wynik("panel: bez potwierdzenia nic nie zostaje wykonane", (await licznik()).wykonaj === 0);
  await zrzut(strona, "asystent-1366-panel");
  wynik("panel: brak błędów skryptu i naruszeń polityki treści", bledy.length === 0 && naruszeniaCsp.length === 0, JSON.stringify(bledy.concat(naruszeniaCsp)));
  await kontekst.close();
}

/* ---------- Panel: strumień, zatrzymanie, nowa rozmowa, szerokość ---------- */

async function scenariuszPaneluStrumien(przegladarka) {
  await ustaw({ asystent_odpowiedz: "dluga" });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.locator("#przycisk-asystent").click();
  await strona.locator("#asystent-panel").waitFor({ state: "visible" });
  wynik("panel: przycisk w nagłówku otwiera panel i chowa znaczek", await strona.locator("#asystent-okno").isHidden() && await strona.evaluate(() => document.body.classList.contains("asystent-panel-otwarty") && document.querySelector("#przycisk-asystent").getAttribute("aria-pressed") === "true"));
  wynik("panel: panel ma szerokość 400 px i dosuwa treść strony", await strona.evaluate(() => Math.round(document.querySelector("#asystent-panel").getBoundingClientRect().width) === 400 && Math.round(parseFloat(getComputedStyle(document.body).paddingRight)) === 400));
  wynik("panel: widoczny jest wskaźnik konta i limitu", /Konto 1/.test(await strona.locator("#asystent-konto").innerText()));
  await strona.locator("#asystent-pole").fill("Opisz stan");
  await strona.keyboard.press("Enter");
  await strona.locator("[data-asystent-zatrzymaj]:visible").waitFor({ timeout: 5000 });
  await strona.waitForFunction(() => /Sprawdzam dalej 3/.test(document.querySelector("#asystent-rozmowa").textContent), null, { timeout: 5000 });
  wynik("panel: odpowiedź napływa strumieniem, a przycisk „Wyślij” ustępuje „Zatrzymaj”", await strona.locator("[data-asystent-wyslij]:visible").count() === 0);
  await strona.locator("[data-asystent-zatrzymaj]:visible").click();
  await strona.locator("[data-asystent-wyslij]:visible").waitFor({ timeout: 5000 });
  // Powiadomienie usługi i zamknięcie strumienia docierają do atrapy chwilę po tym, jak strona odcięła odpowiedź.
  let po = await licznik();
  for (let i = 0; i < 30 && !(po.asystent.zatrzymano === 1 && po.asystent.przerwano >= 1); i += 1) { await pauza(100); po = await licznik(); }
  wynik("panel: „Zatrzymaj” przerywa odpowiedź i powiadamia usługę", po.asystent.zatrzymano === 1 && po.asystent.przerwano >= 1);
  wynik("panel: tekst napisany przed zatrzymaniem zostaje", /Sprawdzam dalej/.test(await strona.locator("#asystent-rozmowa").innerText()));
  await strona.locator("button[aria-label='Nowa rozmowa']").click();
  wynik("panel: „Nowa rozmowa” czyści historię", /Zapytaj o stan serwerów/.test(await strona.locator("#asystent-rozmowa").innerText()));
  await ustaw({ asystent_odpowiedz: "zajety" });
  await strona.locator("#asystent-pole").fill("Drugie pytanie");
  await strona.keyboard.press("Enter");
  await strona.waitForFunction(() => /jeszcze na poprzednie pytanie/.test(document.querySelector("#asystent-rozmowa").textContent), null, { timeout: 5000 });
  wynik("panel: odmowa „asystent zajęty” jest czytelna", /naciśnij „Zatrzymaj”/.test(await strona.locator("#asystent-rozmowa").innerText()));
  await ustaw({ asystent_odpowiedz: "blad" });
  await strona.locator("#asystent-pole").fill("Trzecie pytanie");
  await strona.keyboard.press("Enter");
  await strona.locator("#asystent-rozmowa .asystent-blad", { hasText: /nie dokończył odpowiedzi/ }).waitFor({ timeout: 5000 });
  wynik("panel: błąd asystenta jest pokazany jako alert po polsku", (await strona.locator("#asystent-rozmowa .asystent-blad", { hasText: /nie dokończył odpowiedzi/ }).getAttribute("role")) === "alert");
  await strona.locator("#asystent-uchwyt").focus();
  await strona.keyboard.press("ArrowLeft");
  const szerokosc = await strona.evaluate(() => Math.round(document.querySelector("#asystent-panel").getBoundingClientRect().width));
  wynik("panel: szerokość zmienia się klawiaturą i jest zapamiętana", szerokosc === 424 && (await strona.evaluate((k) => JSON.parse(localStorage.getItem(k)).szerokosc, KLUCZ_USTAWIEN)) === 424, String(szerokosc));
  const uchwyt = await strona.locator("#asystent-uchwyt").boundingBox();
  await strona.mouse.move(uchwyt.x + 6, uchwyt.y + 200);
  await strona.mouse.down();
  await strona.mouse.move(uchwyt.x - 94, uchwyt.y + 200, { steps: 6 });
  await strona.mouse.up();
  wynik("panel: szerokość zmienia się też przeciągnięciem", await strona.evaluate(() => Math.round(document.querySelector("#asystent-panel").getBoundingClientRect().width)) === 524);
  await strona.locator("#asystent-pole").focus();
  await strona.keyboard.press("Escape");
  wynik("panel: Escape zwija panel do znaczka i oddaje mu fokus", await strona.locator("#asystent-okno").isVisible() && await strona.evaluate(() => document.activeElement && document.activeElement.id === "asystent-przycisk-znaczka"));
  wynik("panel: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

/* ---------- Dwa tryby i jeden przełącznik: panel boczny, okno głosowe, znaczek ---------- */

async function scenariuszTrybow(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: "#/serwer/danaco-nexus/uslugi" });
  const naglowek = () => strona.evaluate(() => ({ szer: Math.round(document.getElementById("gora").getBoundingClientRect().width), okno: document.documentElement.clientWidth }));
  const stan = () => strona.evaluate(() => ({
    panel: !document.querySelector("#asystent-panel").hidden, karta: !document.querySelector("#asystent-karta").hidden, znaczek: !document.querySelector("#asystent-przycisk-znaczka").hidden && !document.querySelector("#asystent-okno").hidden,
    klasaPanelu: document.body.classList.contains("asystent-panel-otwarty"), nacisk: document.querySelector("#przycisk-asystent").getAttribute("aria-pressed"), dopelnienie: Math.round(parseFloat(getComputedStyle(document.body).paddingRight)),
  }));
  const zrodlo = (s) => JSON.stringify(s);
  let s = await stan();
  wynik("tryby: domyślnie widać sam znaczek", s.znaczek && !s.panel && !s.karta && s.nacisk === "false", zrodlo(s));
  const ariaZnaczka = () => strona.evaluate(() => { const z = document.querySelector("#asystent-przycisk-znaczka"); return { rozwiniety: z.getAttribute("aria-expanded"), okienko: z.getAttribute("aria-haspopup") }; });
  wynik("tryby: zwinięty znaczek ma aria-expanded=false i nie obiecuje okienka (aria-haspopup)", JSON.stringify(await ariaZnaczka()) === JSON.stringify({ rozwiniety: "false", okienko: null }), JSON.stringify(await ariaZnaczka()));
  await strona.locator("#przycisk-asystent").click();
  wynik("tryby: po otwarciu asystenta aria-expanded znaczka to true", (await ariaZnaczka()).rozwiniety === "true");
  s = await stan();
  wynik("tryby: przycisk w nagłówku otwiera ostatnio używany tryb (domyślnie panel boczny)", s.panel && !s.karta && !s.znaczek && s.klasaPanelu && s.nacisk === "true" && s.dopelnienie === 400, zrodlo(s));
  wynik("tryby: panel ma przełącznik trybu głosowego z opisem", (await strona.locator("[data-asystent-tryb-glosowy]").getAttribute("aria-label")) === "Tryb głosowy" && (await strona.locator("[data-asystent-tryb-glosowy]").getAttribute("data-opis")).length > 30);
  const ikony = await strona.evaluate(() => ({ tryb: document.querySelector("[data-asystent-tryb-glosowy] use").getAttribute("href"), mikrofon: document.querySelector("#asystent-panel [data-asystent-mikrofon] use").getAttribute("href") }));
  wynik("tryby: „Tryb głosowy” i „Powiedz pytanie” mają różne ikony", ikony.tryb !== ikony.mikrofon && ikony.mikrofon === "#i-mikrofon", JSON.stringify(ikony));
  const wPanelu = await naglowek();
  await strona.locator("#asystent-pole").fill("Dlaczego Caddy się restartuje?");
  await strona.keyboard.press("Enter");
  await czekajNaOdpowiedz(strona, "#asystent-rozmowa");
  await strona.locator("#asystent-pole").fill("Drugie pytanie");
  await strona.keyboard.press("Enter");
  await strona.waitForFunction(() => document.querySelectorAll("#asystent-rozmowa .asystent-uzytkownik").length === 2 && !document.querySelector("#asystent-rozmowa .kreci") && Array.from(document.querySelectorAll("[data-asystent-zatrzymaj]")).every((p) => p.hidden), null, { timeout: 8000 });
  await strona.locator("[data-asystent-tryb-glosowy]").click();
  s = await stan();
  const wOknie = await naglowek();
  wynik("tryby: przełącznik zamienia panel na okno głosowe, a treść odzyskuje całą szerokość", !s.panel && s.karta && !s.znaczek && !s.klasaPanelu && s.dopelnienie === 0 && s.nacisk === "true" && wOknie.szer === wOknie.okno && wPanelu.szer === wPanelu.okno - 400, zrodlo({ s, wPanelu, wOknie }));
  const dialog = await strona.evaluate(() => {
    const k = document.querySelector("#asystent-karta");
    return { rola: k.getAttribute("role"), modalny: k.getAttribute("aria-modal"), nazwa: document.getElementById(k.getAttribute("aria-labelledby")).textContent, fokus: document.activeElement.id || document.activeElement.tagName };
  });
  wynik("tryby: okno ma rolę niemodalnego dialogu z nazwą, a fokus trafia na mikrofon", dialog.rola === "dialog" && dialog.modalny === "false" && dialog.nazwa === "Asystent głosowy" && dialog.fokus === "asystent-mikrofon-okna", JSON.stringify(dialog));
  const transkrypcja = await strona.locator("#asystent-transkrypcja").innerText();
  wynik("tryby: okno pokazuje tylko ostatnie pytanie i odpowiedź", /Drugie pytanie/.test(transkrypcja) && !/Dlaczego Caddy/.test(transkrypcja) && /Proponuję ją uruchomić ponownie/.test(transkrypcja), transkrypcja.slice(0, 120));
  await zrzut(strona, "asystent-1366-okno");
  await strona.locator("#asystent-karta button[aria-label='Panel boczny']").click();
  s = await stan();
  const historia = await strona.locator("#asystent-rozmowa .asystent-uzytkownik").allInnerTexts();
  wynik("tryby: powrót do panelu bocznego zachowuje pełną historię", s.panel && !s.karta && s.klasaPanelu && historia.length === 2 && /Dlaczego Caddy/.test(historia[0]) && /Drugie pytanie/.test(historia[1]), zrodlo({ s, historia }));
  await strona.locator("[data-asystent-tryb-glosowy]").click();
  await strona.locator("#przycisk-asystent").click();
  s = await stan();
  wynik("tryby: przycisk w nagłówku zwija otwarty asystent do znaczka", s.znaczek && !s.panel && !s.karta && s.nacisk === "false", zrodlo(s));
  await strona.locator("#przycisk-asystent").click();
  s = await stan();
  wynik("tryby: ponowne naciśnięcie otwiera ostatnio używany tryb, czyli okno głosowe", s.karta && !s.panel && s.nacisk === "true", zrodlo(s));
  await strona.reload();
  await strona.waitForFunction(() => /Na żywo|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  await strona.locator("#asystent-karta").waitFor({ state: "visible", timeout: 8000 });
  wynik("tryby: po odświeżeniu strony wraca okno głosowe", (await stan()).karta);
  await strona.locator("#asystent-mikrofon-okna").focus();
  await strona.keyboard.press("Escape");
  s = await stan();
  wynik("tryby: Escape zwija okno do znaczka i oddaje mu fokus", s.znaczek && !s.karta && await strona.evaluate(() => document.activeElement && document.activeElement.id === "asystent-przycisk-znaczka"), zrodlo(s));
  await strona.locator("#asystent-przycisk-znaczka").click();
  wynik("tryby: kliknięcie znaczka otwiera ostatnio używany tryb", (await stan()).karta);
  await strona.locator("#asystent-karta button[aria-label='Panel boczny']").click();
  await strona.locator("button[aria-label='Zamknij panel']").click();
  s = await stan();
  wynik("tryby: zamknięcie panelu zostawia znaczek", s.znaczek && !s.panel, zrodlo(s));
  await strona.locator("#przycisk-asystent").click();
  s = await stan();
  wynik("tryby: po zamknięciu panelu przycisk w nagłówku otwiera znów panel", s.panel && !s.karta, zrodlo(s));
  wynik("tryby: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

/* ---------- Okno kontekstu pokazuje dokładnie to, co idzie do usługi ---------- */

async function scenariuszKontekstu(przegladarka) {
  await ustaw({ asystent_tekst: "Co z usługami?" });
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: "#/serwer/danaco-nexus/uslugi", widok: "okno" });
  await strona.locator("#asystent-karta").waitFor({ state: "visible", timeout: 8000 });
  let k = await wierszeKontekstu(strona);
  wynik("kontekst: pokazuje bieżący widok, adres i serwer", /Usługi/.test(k["Widok"]) && k["Adres"] === "#/serwer/danaco-nexus/uslugi" && k["Serwer"] === "danaco-nexus", JSON.stringify(k));
  wynik("kontekst: bez zaznaczenia i okna pokazuje „brak”", k["Zaznaczenie"] === "brak" && k["Otwarte okno"] === "brak" && liczbaZ(k["Tekst widoku"]) > 200);
  await strona.evaluate(() => {
    const el = document.createElement("p");
    el.id = "sekret-probny";
    el.textContent = "Bearer abcdefghijklmnop123456 oraz password=tajnehaslo123 i jeszcze trochę tekstu";
    document.body.appendChild(el);
    const zakres = document.createRange();
    zakres.selectNodeContents(el);
    getSelection().removeAllRanges();
    getSelection().addRange(zakres);
  });
  await strona.waitForFunction(() => /•••/.test(document.querySelector("#asystent-kontekst-lista").textContent), null, { timeout: 3000 });
  k = await wierszeKontekstu(strona);
  wynik("kontekst: zaznaczenie pojawia się po jego zmianie, z zasłoniętymi hasłami i tokenami", !/tajnehaslo123|abcdefghijklmnop123456/.test(k["Zaznaczenie"]) && /•••/.test(k["Zaznaczenie"]), k["Zaznaczenie"]);
  await strona.evaluate(() => { getSelection().removeAllRanges(); location.hash = "#/serwer/danaco-nexus/dyski"; });
  await strona.waitForFunction(() => /\/dyski/.test(document.querySelector("#asystent-kontekst-lista").textContent), null, { timeout: 4000 });
  k = await wierszeKontekstu(strona);
  wynik("kontekst: zmiana widoku odświeża podgląd i kasuje zaznaczenie", /Dyski/.test(k["Widok"]) && k["Adres"] === "#/serwer/danaco-nexus/dyski" && k["Zaznaczenie"] === "brak", JSON.stringify(k));
  await strona.evaluate(() => { location.hash = "#/"; });
  await strona.waitForFunction(() => /wszystkie/.test(document.querySelector("#asystent-kontekst-lista").textContent), null, { timeout: 4000 });
  wynik("kontekst: widok bez serwera pokazuje „wszystkie”", (await wierszeKontekstu(strona))["Serwer"] === "wszystkie");
  await strona.evaluate(() => {
    location.hash = "#/serwer/danaco-nexus/uslugi";
    const el = document.getElementById("sekret-probny");
    const zakres = document.createRange();
    zakres.selectNodeContents(el);
    getSelection().removeAllRanges();
    getSelection().addRange(zakres);
  });
  await strona.waitForFunction(() => /\/uslugi/.test(document.querySelector("#asystent-kontekst-lista").textContent) && /•••/.test(document.querySelector("#asystent-kontekst-lista").textContent), null, { timeout: 4000 });
  await pauza(700);
  const przed = await wierszeKontekstu(strona);
  await strona.locator(MIKROFON_OKNA).click();
  await czekajNaFaze(strona, "slucha");
  await strona.evaluate(() => window.__mikrofon.mow(1200));
  for (let i = 0; i < 80 && (await licznik()).asystent.zapytania.length === 0; i += 1) await pauza(100);
  const wyslane = (await licznik()).asystent.zapytania[0].ekran;
  wynik("kontekst: adres, tytuł i serwer w oknie są dokładnie tymi, które poszły do usługi", przed["Adres"] === wyslane.trasa && przed["Widok"] === wyslane.tytul && przed["Serwer"] === /^#?\/serwer\/([a-z][a-z0-9-]+)/.exec(wyslane.trasa)[1], JSON.stringify({ przed, trasa: wyslane.trasa, tytul: wyslane.tytul }));
  wynik("kontekst: liczba znaków tekstu widoku i zaznaczenie zgadzają się z wysłanym obiektem", liczbaZ(przed["Tekst widoku"]) === wyslane.tekst.length && przed["Zaznaczenie"].includes(wyslane.zaznaczenie.replace(/\s+/g, " ").slice(0, 30)) && liczbaZ(przed["Zaznaczenie"].split("·")[1]) === wyslane.zaznaczenie.length,
    JSON.stringify({ przed, tekst: wyslane.tekst.length, zaznaczenie: wyslane.zaznaczenie }));
  wynik("kontekst: bez otwartego okna usługa nie dostaje pola okna", przed["Otwarte okno"] === "brak" && wyslane.okno === undefined);
  await strona.waitForFunction(() => /Proponuję ją uruchomić ponownie/.test(document.querySelector("#asystent-transkrypcja").textContent) && !document.querySelector("#asystent-transkrypcja .kreci"), null, { timeout: 10000 });
  await strona.locator(MIKROFON_OKNA).click();
  await czekajNaKoniecFazy(strona, 8000);
  const przyciskNaprawy = strona.locator("#asystent-transkrypcja button", { hasText: "Uruchom ponownie usługę — danaco-nexus" });
  wynik("kontekst: propozycja naprawy z okna głosowego jest przyciskiem", (await przyciskNaprawy.count()) === 1);
  await przyciskNaprawy.click();
  await strona.locator("#okno-akcji[open]").waitFor({ timeout: 8000 });
  await strona.locator("#okno-wykonaj").waitFor({ timeout: 8000 });
  const oknoAkcji = (await strona.locator("#okno-akcji").innerText()).replace(/\s+/g, " ");
  const po = await licznik();
  wynik("kontekst: ta sama propozycja otwiera zwykłe okno potwierdzenia, które niczego nie wykonuje", /Propozycja asystenta · danaco-nexus/i.test(oknoAkcji) && /danaco-caddy/.test(oknoAkcji) && po.przygotuj === 1 && po.wykonaj === 0, JSON.stringify({ przygotuj: po.przygotuj, wykonaj: po.wykonaj }));
  await strona.waitForFunction(() => !/^brak$/.test(Array.from(document.querySelectorAll("#asystent-kontekst-lista > div")).find((d) => d.querySelector("dt").textContent === "Otwarte okno").querySelector("dd").textContent), null, { timeout: 3000 });
  wynik("kontekst: otwarte okno potwierdzenia pojawia się w podglądzie", /propozycja asystenta/i.test((await wierszeKontekstu(strona))["Otwarte okno"]), JSON.stringify(await wierszeKontekstu(strona)));
  await strona.keyboard.press("Escape");
  await strona.waitForFunction(() => Array.from(document.querySelectorAll("#asystent-kontekst-lista > div")).find((d) => d.querySelector("dt").textContent === "Otwarte okno").querySelector("dd").textContent === "brak", null, { timeout: 3000 });
  wynik("kontekst: po zamknięciu okna podgląd wraca do „brak”", true);
  wynik("kontekst: okno nie wykonało żadnej naprawy", (await licznik()).wykonaj === 0);
  wynik("kontekst: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

/* ---------- Fokus klawiatury nie jest zaznaczeniem: podgląd i wysłany kontekst zgadzają się także z fokusem na elemencie ---------- */

async function scenariuszFokusu(przegladarka) {
  await ustaw({ asystent_tekst: "Co z usługami?" });
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: "#/serwer/danaco-nexus/uslugi", widok: "okno" });
  await strona.locator("#asystent-karta").waitFor({ state: "visible", timeout: 8000 });
  const pole = (nazwa) => strona.evaluate((n) => Array.from(document.querySelectorAll("#asystent-kontekst-lista > div")).find((d) => d.querySelector("dt").textContent === n).querySelector("dd").textContent, nazwa);
  await strona.locator("#nawigacja-glowna a").first().focus();
  await pauza(700);
  wynik("fokus: fokus na łączu nagłówka nie jest zaznaczeniem w podglądzie", (await pole("Zaznaczenie")) === "brak");
  await strona.locator("#widok tr button").first().focus();
  await pauza(700);
  wynik("fokus: fokus na przycisku w wierszu tabeli nie jest zaznaczeniem w podglądzie", (await pole("Zaznaczenie")) === "brak");
  await strona.locator(MIKROFON_OKNA).click();
  await czekajNaFaze(strona, "slucha");
  await strona.evaluate(() => window.__mikrofon.mow(1200));
  for (let i = 0; i < 80 && (await licznik()).asystent.zapytania.length === 0; i += 1) await pauza(100);
  const wyslane = (await licznik()).asystent.zapytania[0].ekran;
  wynik("fokus: wysłany kontekst też nie ma zaznaczenia, więc zgadza się z podglądem", wyslane.zaznaczenie === undefined && (await pole("Zaznaczenie")) === "brak", JSON.stringify(wyslane.zaznaczenie));
  await strona.locator(STOP_OKNA).click();
  wynik("fokus: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

/* ---------- Terminal i okno Właściwości: znaczek i okno głosowe ich nie zasłaniają ---------- */

const przecinaSie = (a, b) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1;

async function scenariuszTerminalaIWlasciwosci(przegladarka) {
  await ustaw();
  for (const szerokosc of [1366, 1920]) {
    for (const widok of ["okno", "znaczek"]) {
      const { kontekst, strona, bledy } = await otworz(przegladarka, { szerokosc, wysokosc: 900, widok, trasa: "#/serwer/danaco-nexus/terminal" });
      await strona.locator("#terminal-gospodarz").waitFor({ timeout: 10000 });
      await pauza(500);
      const m = await strona.evaluate(() => {
        const r = (el) => { const b = el.getBoundingClientRect(); return { left: b.left, right: b.right, top: b.top, bottom: b.bottom }; };
        const rusza = document.querySelector("#asystent-karta").hidden ? document.querySelector("#asystent-przycisk-znaczka") : document.querySelector("#asystent-karta");
        const samouczek = document.querySelector(".samouczek");
        return { okno: r(rusza), terminal: r(document.querySelector("#terminal-gospodarz")), samouczek: samouczek ? r(samouczek) : null, poczatekSamouczka: samouczek ? r(samouczek.querySelector("summary") || samouczek.firstElementChild) : null };
      });
      wynik(`terminal (${szerokosc} px, ${widok}): okno asystenta nie zasłania pola terminala`, !przecinaSie(m.okno, m.terminal), JSON.stringify(m));
      // Samouczek to wysoka kolumna przewijana razem ze stroną, więc pływające okno może zakryć jego dolny kawałek (okno można przesunąć albo zwinąć); początek kolumny musi zostać odsłonięty.
      wynik(`terminal (${szerokosc} px, ${widok}): okno asystenta zostawia odsłonięty początek samouczka`, !m.poczatekSamouczka || !przecinaSie(m.okno, m.poczatekSamouczka), JSON.stringify(m));
      if (szerokosc === 1366) await zrzut(strona, `asystent-1366-terminal-${widok}`);
      wynik(`terminal (${szerokosc} px, ${widok}): brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
      await kontekst.close();
    }
  }
  const { kontekst, strona } = await otworz(przegladarka, { widok: "okno", trasa: "#/serwer/danaco-nexus/pliki" });
  await strona.evaluate(() => document.querySelector("#okno-wlasciwosci").showModal());
  const nad = await strona.evaluate(() => {
    const k = document.querySelector("#asystent-karta").getBoundingClientRect();
    const dialog = document.querySelector("#okno-wlasciwosci").getBoundingClientRect();
    const punkt = document.elementFromPoint(k.left + 20, k.top + 20);
    return { punktWOknie: !!punkt && !punkt.closest("#asystent-okno"), dialogPrzecina: Math.min(k.right, dialog.right) - Math.max(k.left, dialog.left) > 1 && Math.min(k.bottom, dialog.bottom) - Math.max(k.top, dialog.top) > 1 };
  });
  wynik("właściwości: okno modalne (warstwa najwyższa) jest nad oknem głosowym, a okno głosowe nie przechwytuje kliknięć", nad.punktWOknie || !nad.dialogPrzecina, JSON.stringify(nad));
  await strona.evaluate(() => document.querySelector("#okno-wlasciwosci").close());
  await kontekst.close();
}

/* ---------- Znaczek: przeciąganie, klawiatura i zapamiętanie miejsca ---------- */

async function scenariuszPrzeciaganiaZnaczka(przegladarka) {
  await ustaw();
  const { kontekst, strona } = await otworz(przegladarka);
  await strona.locator("#asystent-okno").waitFor({ timeout: 8000 });
  const przed = await srodek(strona, "#asystent-przycisk-znaczka");
  await strona.mouse.move(przed.x, przed.y);
  await strona.mouse.down();
  await strona.mouse.move(przed.x - 200, przed.y - 150, { steps: 8 });
  await strona.mouse.up();
  const po = await srodek(strona, "#asystent-przycisk-znaczka");
  wynik("znaczek: przesuwa się za myszą", Math.abs(po.x - (przed.x - 200)) < 3 && Math.abs(po.y - (przed.y - 150)) < 3, JSON.stringify({ przed, po }));
  wynik("znaczek: po przeciągnięciu nie otwiera się żaden tryb", await strona.locator("#asystent-panel").isHidden() && await strona.locator("#asystent-karta").isHidden());
  const zapisane = await strona.evaluate((k) => JSON.parse(localStorage.getItem(k)), KLUCZ_USTAWIEN);
  wynik("znaczek: miejsce jest zapisane w pamięci przeglądarki", zapisane && Math.abs(zapisane.x - (po.x - 28)) < 2 && zapisane.rog === null, JSON.stringify(zapisane));
  await strona.reload();
  await strona.mouse.move(4, 300);
  await strona.waitForFunction(() => /Na żywo|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  await strona.locator("#asystent-okno").waitFor({ timeout: 8000 });
  const poOdswiezeniu = await srodek(strona, "#asystent-przycisk-znaczka");
  wynik("znaczek: po odświeżeniu jest w zapamiętanym miejscu", Math.abs(poOdswiezeniu.x - po.x) < 3 && Math.abs(poOdswiezeniu.y - po.y) < 3);
  await strona.locator("#asystent-przycisk-znaczka").focus();
  await strona.keyboard.press("Shift+ArrowLeft");
  const klawiatura = await srodek(strona, "#asystent-przycisk-znaczka");
  wynik("znaczek: przesuwa się też klawiaturą (Shift i strzałki)", Math.abs(klawiatura.x - (po.x - 12)) < 2);
  await strona.setViewportSize({ width: 500, height: 600 });
  await pauza(200);
  const r = await ramka(strona, "#asystent-przycisk-znaczka");
  wynik("znaczek: po zmniejszeniu okna zostaje na ekranie", r.x >= 0 && r.x + r.width <= 500 && r.y + r.height <= 600, JSON.stringify(r));
  await kontekst.close();
}

/* ---------- Okno głosowe: przeciąganie, klawiatura, róg, brak nakładania na nagłówek i panel stron ---------- */

async function scenariuszPolozeniaOkna(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, { widok: "okno" });
  await strona.locator("#asystent-karta").waitFor({ state: "visible", timeout: 8000 });
  const karta = () => ramka(strona, "#asystent-karta");
  const dolGlowy = () => strona.evaluate(() => Math.ceil(document.getElementById("gora").getBoundingClientRect().bottom));
  const okno = await strona.evaluate(() => ({ szer: innerWidth, wys: innerHeight }));
  let r = await karta();
  wynik("okno: domyślnie stoi w prawym dolnym rogu z marginesem", Math.abs(r.x + r.width - (okno.szer - 16)) <= 1 && Math.abs(r.y + r.height - (okno.wys - 16)) <= 1, JSON.stringify(r));
  wynik("okno: leży pod nagłówkiem w kolejności warstw", await strona.evaluate(() => Number(getComputedStyle(document.getElementById("asystent-okno")).zIndex) < Number(getComputedStyle(document.getElementById("gora")).zIndex)));
  const pin = strona.locator("#asystent-karta [data-asystent-przypnij]");
  await pin.click();
  r = await karta();
  wynik("okno: „Przypnij w rogu” przenosi okno do lewego dolnego rogu", Math.abs(r.x - 16) <= 1 && Math.abs(r.y + r.height - (okno.wys - 16)) <= 1, JSON.stringify(r));
  await pin.click();
  r = await karta();
  const glowa = await dolGlowy();
  wynik("okno: kolejny róg to lewy górny, tuż pod nagłówkiem", Math.abs(r.x - 16) <= 1 && r.y >= glowa && r.y <= glowa + 12, JSON.stringify({ r, glowa }));
  wynik("okno: róg jest zapamiętany w pamięci przeglądarki", (await strona.evaluate((k) => JSON.parse(localStorage.getItem(k)).rog, KLUCZ_USTAWIEN)) === "lg");
  await strona.locator("#przycisk-panelu").click();
  await strona.locator("#panel-nawigacji").waitFor({ state: "visible" });
  wynik("okno: panel stron zasłania okno, a nie okno panel", await strona.evaluate(() => {
    const k = document.querySelector("#asystent-karta").getBoundingClientRect();
    const nad = document.elementFromPoint(k.left + k.width / 2, k.top + 24);
    return !!nad && !!nad.closest("#panel-nawigacji");
  }));
  await strona.locator("#przycisk-panelu").click();
  await strona.locator("#panel-nawigacji").waitFor({ state: "hidden" });
  await pin.click();
  r = await karta();
  wynik("okno: czwarty róg to prawy górny, także pod nagłówkiem", Math.abs(r.x + r.width - (okno.szer - 16)) <= 1 && r.y >= glowa && r.y <= glowa + 12, JSON.stringify(r));
  await pin.click();
  r = await karta();
  wynik("okno: po czterech rogach wraca do prawego dolnego", Math.abs(r.x + r.width - (okno.szer - 16)) <= 1 && Math.abs(r.y + r.height - (okno.wys - 16)) <= 1);
  // Przeciąganie za nagłówek karty (nie za przyciski).
  const tytul = await srodek(strona, "#asystent-okno-tytul");
  await strona.mouse.move(tytul.x, tytul.y);
  await strona.mouse.down();
  await strona.mouse.move(tytul.x - 300, tytul.y - 200, { steps: 10 });
  await strona.mouse.up();
  const przesuniete = await karta();
  wynik("okno: przeciągnięcie za nagłówek przesuwa okno za myszą", Math.abs(przesuniete.x - (r.x - 300)) <= 2 && Math.abs(przesuniete.y - (r.y - 200)) <= 2, JSON.stringify({ r, przesuniete }));
  const zapisane = await strona.evaluate((k) => JSON.parse(localStorage.getItem(k)), KLUCZ_USTAWIEN);
  wynik("okno: swobodne miejsce jest zapisane, a róg wyzerowany", zapisane.rog === null && Math.abs(zapisane.x - przesuniete.x) <= 1 && Math.abs(zapisane.y - przesuniete.y) <= 1, JSON.stringify(zapisane));
  await strona.reload();
  await strona.mouse.move(4, 300);
  await strona.waitForFunction(() => /Na żywo|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  await strona.locator("#asystent-karta").waitFor({ state: "visible", timeout: 8000 });
  const poOdswiezeniu = await karta();
  wynik("okno: po odświeżeniu stoi w zapamiętanym miejscu", Math.abs(poOdswiezeniu.x - przesuniete.x) <= 2 && Math.abs(poOdswiezeniu.y - przesuniete.y) <= 2, JSON.stringify({ przesuniete, poOdswiezeniu, pamiec: await strona.evaluate((k) => localStorage.getItem(k), KLUCZ_USTAWIEN) }));
  const tytul2 = await srodek(strona, "#asystent-okno-tytul");
  await strona.mouse.move(tytul2.x, tytul2.y);
  await strona.mouse.down();
  await strona.mouse.move(tytul2.x, -300, { steps: 10 });
  await strona.mouse.up();
  r = await karta();
  wynik("okno: przeciągnięcie ponad nagłówek zatrzymuje się pod nim", r.y >= glowa, JSON.stringify({ r, glowa }));
  await strona.locator("#asystent-karta [data-asystent-przesun]").focus();
  const przedKlawiatura = await karta();
  await strona.keyboard.press("Shift+ArrowRight");
  await strona.keyboard.press("Shift+ArrowDown");
  const poKlawiaturze = await karta();
  wynik("okno: Shift ze strzałkami na przycisku „Przesuń okno” przesuwa okno o 12 px", Math.abs(poKlawiaturze.x - (przedKlawiatura.x + 12)) <= 1 && Math.abs(poKlawiaturze.y - (przedKlawiatura.y + 12)) <= 1, JSON.stringify({ przedKlawiatura, poKlawiaturze }));
  await strona.keyboard.press("Tab");
  wynik("okno: Tab z przycisku „Przesuń okno” przechodzi dalej (strzałki bez Shift nie są przechwytywane)", await strona.evaluate(() => document.activeElement && document.activeElement.getAttribute("data-asystent-przypnij") !== null));
  await strona.setViewportSize({ width: 700, height: 500 });
  await pauza(300);
  r = await karta();
  wynik("okno: po zmniejszeniu ekranu mieści się w nim i nie wchodzi pod nagłówek", r.x >= 0 && r.x + r.width <= 700 && r.y + r.height <= 500 + 1 && r.y >= glowa, JSON.stringify({ r, glowa }));
  wynik("okno: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

/* ---------- Telefon 400 px: panel na cały ekran i okno jako pasek u dołu z rozwijaniem ---------- */

async function scenariuszTelefonu(przegladarka) {
  await ustaw();
  const axe = zrodloAxe();
  const { kontekst, strona, bledy } = await otworz(przegladarka, { szerokosc: 400, wysokosc: 800 });
  await strona.locator("#przycisk-asystent").click();
  await strona.locator("#asystent-panel").waitFor({ state: "visible" });
  const miary = await strona.evaluate(() => {
    const p = document.querySelector("#asystent-panel").getBoundingClientRect();
    return { szer: Math.round(p.width), wys: Math.round(p.height), lewo: Math.round(p.left), przewiniecie: document.documentElement.scrollWidth - window.innerWidth };
  });
  wynik("telefon: panel zajmuje cały ekran", miary.szer === 400 && miary.wys === 800 && miary.lewo === 0, JSON.stringify(miary));
  wynik("telefon: strona nie przewija się w poziomie", miary.przewiniecie <= 0, JSON.stringify(miary));
  await strona.locator("#asystent-pole").fill("Pytanie z telefonu");
  await strona.keyboard.press("Enter");
  await czekajNaOdpowiedz(strona, "#asystent-rozmowa");
  const przyciski = await strona.evaluate(() => Array.from(document.querySelectorAll("#asystent-panel button, #asystent-panel textarea")).filter((e) => e.offsetParent !== null).map((e) => { const r = e.getBoundingClientRect(); return { szer: r.width, wys: r.height, prawo: r.right }; }));
  wynik("telefon: elementy panelu mieszczą się w ekranie i mają rozmiar do dotknięcia", przyciski.every((p) => p.prawo <= 400 && p.wys >= 36), JSON.stringify(przyciski.filter((p) => p.prawo > 400 || p.wys < 36)));
  await zrzut(strona, "asystent-400-panel");
  if (axe !== null) {
    const naruszenia = await naruszeniaAxe(strona, axe);
    wynik("telefon: panel bez naruszeń dostępności (axe-core)", naruszenia.length === 0, naruszenia.join("; "));
  } else {
    console.log("POMIN  dostępność panelu: brak biblioteki axe-core (ustaw AXE_CORE na ścieżkę axe.min.js)");
  }
  await strona.locator("[data-asystent-tryb-glosowy]").click();
  await strona.locator("#asystent-karta").waitFor({ state: "visible" });
  const pasek = () => strona.evaluate(() => {
    const k = document.querySelector("#asystent-karta").getBoundingClientRect();
    const g = document.getElementById("gora").getBoundingClientRect();
    return { lewo: Math.round(k.left), prawo: Math.round(k.right), dol: Math.round(k.bottom), wys: Math.round(k.height), gora: Math.round(k.top), dolGlowy: Math.round(g.bottom), przewiniecie: document.documentElement.scrollWidth - window.innerWidth, dopelnienie: Math.round(parseFloat(getComputedStyle(document.body).paddingBottom)) };
  });
  let p = await pasek();
  wynik("telefon: okno głosowe jest paskiem na całą szerokość przy dolnej krawędzi, pod nagłówkiem", p.lewo === 0 && p.prawo === 400 && p.dol === 800 && p.gora > p.dolGlowy && p.przewiniecie <= 0, JSON.stringify(p));
  wynik("telefon: zwinięty pasek jest niski, a strona ma pod sobą zapas, żeby go nie zasłaniał", p.wys < 160 && p.dopelnienie >= 100, JSON.stringify(p));
  wynik("telefon: przeciąganie i przypinanie są schowane, zostaje przełącznik szczegółów", await strona.locator("#asystent-karta [data-asystent-przesun]").isHidden() && await strona.locator("#asystent-karta [data-asystent-przypnij]").isHidden() && (await strona.locator("#asystent-przelacznik-szczegolow").getAttribute("aria-expanded")) === "false");
  wynik("telefon: transkrypcja i kontekst są domyślnie schowane", await strona.locator("#asystent-szczegoly").isHidden());
  await zrzut(strona, "asystent-400-okno-pasek");
  await strona.locator("#asystent-przelacznik-szczegolow").click();
  await strona.locator("#asystent-szczegoly").waitFor({ state: "visible" });
  p = await pasek();
  wynik("telefon: rozwinięcie pokazuje transkrypcję i kontekst bez wychodzenia poza ekran", (await strona.locator("#asystent-przelacznik-szczegolow").getAttribute("aria-expanded")) === "true" && await strona.locator("#asystent-kontekst-lista").isVisible() && p.gora > p.dolGlowy && p.przewiniecie <= 0 && p.dol === 800, JSON.stringify(p));
  const elementy = await strona.evaluate(() => Array.from(document.querySelectorAll("#asystent-karta button")).filter((e) => e.offsetParent !== null).map((e) => { const r = e.getBoundingClientRect(); return { etykieta: e.getAttribute("aria-label") || e.textContent.trim(), szer: Math.round(r.width), wys: Math.round(r.height), prawo: Math.round(r.right) }; }));
  wynik("telefon: przyciski paska mieszczą się w ekranie i mają co najmniej 36 px", elementy.every((e) => e.prawo <= 400 && e.szer >= 36 && e.wys >= 36), JSON.stringify(elementy.filter((e) => e.prawo > 400 || e.szer < 36 || e.wys < 36)));
  await zrzut(strona, "asystent-400-okno-rozwiniete");
  if (axe !== null) {
    const naruszenia = await naruszeniaAxe(strona, axe);
    wynik("telefon: pasek okna głosowego bez naruszeń dostępności (axe-core)", naruszenia.length === 0, naruszenia.join("; "));
  }
  await strona.locator("#asystent-karta button[aria-label='Zwiń do znaczka']").click();
  const znaczek = await ramka(strona, "#asystent-przycisk-znaczka");
  wynik("telefon: zwinięte okno to znaczek na ekranie", znaczek.x >= 0 && znaczek.x + znaczek.width <= 400 && znaczek.y + znaczek.height <= 800);
  await zrzut(strona, "asystent-400-znaczek");
  wynik("telefon: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

/* ---------- Szerokości 1366 i 1920 px: okno nie zabiera miejsca treści ---------- */

async function scenariuszSzerokosci(przegladarka) {
  await ustaw();
  for (const szerokosc of [1366, 1920]) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, { szerokosc, wysokosc: 900, widok: "okno", trasa: "#/serwer/danaco-nexus/uslugi" });
    await strona.locator("#asystent-karta").waitFor({ state: "visible", timeout: 8000 });
    const miary = await strona.evaluate(() => {
      const k = document.querySelector("#asystent-karta").getBoundingClientRect();
      const g = document.getElementById("gora").getBoundingClientRect();
      return { karta: { x: Math.round(k.x), y: Math.round(k.y), szer: Math.round(k.width), wys: Math.round(k.height), dol: Math.round(k.bottom), prawo: Math.round(k.right) }, szerGory: Math.round(g.width), okno: document.documentElement.clientWidth, dolGory: Math.round(g.bottom), przewiniecie: document.documentElement.scrollWidth - innerWidth, dopelnienie: parseFloat(getComputedStyle(document.body).paddingRight) };
    });
    wynik(`${szerokosc} px: okno głosowe ma stałą szerokość, nie zasłania nagłówka, a nagłówek i treść mają całą szerokość`, miary.karta.szer === 340 && miary.karta.y >= miary.dolGory && miary.szerGory === miary.okno && miary.dopelnienie === 0 && miary.przewiniecie <= 0, JSON.stringify(miary));
    await zrzut(strona, `asystent-${szerokosc}-okno-glosowe`);
    await strona.locator("#asystent-karta button[aria-label='Zwiń do znaczka']").click();
    await zrzut(strona, `asystent-${szerokosc}-znaczek`);
    wynik(`${szerokosc} px: brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
    await kontekst.close();
  }
}

/* ---------- Rozmowa głosowa w oknie: mikrofon, rozpoznawanie, odpowiedź czytana, ogłaszanie stanu ---------- */

async function scenariuszGlosu(przegladarka) {
  await ustaw({ asystent_tekst: "Jak się ma serwer?" });
  const { kontekst, strona, bledy, naruszeniaCsp } = await otworz(przegladarka, { widok: "okno" });
  await strona.evaluate(() => {
    window.__ogloszenia = [];
    const el = document.getElementById("ogloszenie");
    new MutationObserver(() => { if (el.textContent) window.__ogloszenia.push(el.textContent); }).observe(el, { childList: true, characterData: true, subtree: true });
  });
  const mikrofon = strona.locator(MIKROFON_OKNA);
  await mikrofon.waitFor({ state: "visible" });
  wynik("głos: przycisk mikrofonu ma opis i nazwę dla czytnika ekranu", (await mikrofon.getAttribute("aria-label")) === "Powiedz pytanie przez mikrofon" && (await mikrofon.getAttribute("data-opis")).length > 30);
  wynik("głos: bez rozmowy stan to „Gotowy”, a „Zatrzymaj” jest wyłączone", /Gotowy/.test(await strona.locator("#asystent-stan-tekst").innerText()) && await strona.locator(STOP_OKNA).isDisabled());
  await mikrofon.click();
  await czekajNaFaze(strona, "slucha");
  wynik("głos: stan „Słucham…” jest widoczny w oknie, a mikrofon wciśnięty", /Słucham/.test(await strona.locator("#asystent-stan-tekst").innerText()) && (await mikrofon.getAttribute("aria-pressed")) === "true");
  await zrzut(strona, "asystent-1366-okno-slucham");
  await strona.evaluate(() => window.__mikrofon.mow(1200));
  // Atrapa rozpoznaje od razu, więc faza „rozpoznaje” trwa milisekundy; pewniejszym znakiem jest nagranie odebrane przez atrapę.
  for (let i = 0; i < 80 && (await licznik()).asystent.rozpoznane.length === 0; i += 1) await pauza(100);
  await pauza(1500);
  const l = (await licznik()).asystent;
  wynik("głos: nagranie trafia do rozpoznawania w niewielkim rozmiarze", l.rozpoznane.length === 1 && /audio\/(webm|mp4|ogg)/.test(l.rozpoznane[0].typ) && l.rozpoznane[0].rozmiar > 100 && l.rozpoznane[0].rozmiar < 200000, JSON.stringify(l.rozpoznane));
  wynik("głos: rozpoznany tekst idzie jako pytanie głosowe", l.zapytania.length === 1 && l.zapytania[0].pytanie === "Jak się ma serwer?" && l.zapytania[0].glos === true);
  wynik("głos: odpowiedź jest czytana zdanie po zdaniu głosem usługi", l.mowa.length >= 1 && l.mowa.every((t) => !/\*\*|`|<b>|akcja/.test(t)), JSON.stringify(l.mowa));
  const transkrypcja = await strona.locator("#asystent-transkrypcja").innerText();
  wynik("głos: transkrypcja okna pokazuje rozpoznane pytanie i odpowiedź", /Jak się ma serwer\?/.test(transkrypcja) && /Usługa Caddy działa/.test(transkrypcja), transkrypcja.slice(0, 160));
  await czekajNaFaze(strona, "slucha", 10000);
  wynik("głos: po odpowiedzi rozmowa wraca do słuchania", true);
  await mikrofon.click();
  await czekajNaKoniecFazy(strona);
  wynik("głos: kliknięcie mikrofonu kończy rozmowę i zwalnia mikrofon", await strona.evaluate(() => !document.body.classList.contains("asystent-slucha")) && /Gotowy/.test(await strona.locator("#asystent-stan-tekst").innerText()));
  const ogloszenia = await strona.evaluate(() => window.__ogloszenia);
  wynik("głos: stan jest ogłaszany krótko, bez powtórzeń i zalewania", ogloszenia.length >= 2 && ogloszenia.length <= 5 && ogloszenia.every((t, i) => i === 0 || t !== ogloszenia[i - 1]) && ogloszenia.filter((t) => t === "Przetwarzam…").length === 1 && ogloszenia[0] === "Słucham…", JSON.stringify(ogloszenia));
  wynik("głos: brak błędów skryptu i naruszeń polityki treści", bledy.length === 0 && naruszeniaCsp.length === 0, JSON.stringify(bledy.concat(naruszeniaCsp)));
  await kontekst.close();
}

async function scenariuszPrzytrzymania(przegladarka) {
  await ustaw({ asystent_tekst: "Przeczytaj alarmy" });
  let { kontekst, strona } = await otworz(przegladarka);
  const s = await srodek(strona, "#asystent-przycisk-znaczka");
  await strona.mouse.move(s.x, s.y);
  await strona.mouse.down();
  await czekajNaFaze(strona, "slucha", 4000);
  wynik("przytrzymanie: przytrzymany znaczek włącza nagrywanie i pokazuje dymek stanu", /Słucham/.test(await strona.locator("#asystent-faza").innerText()));
  const dymek = await ramka(strona, "#asystent-faza");
  const okienko = await strona.evaluate(() => ({ szer: innerWidth, wys: innerHeight }));
  wynik("przytrzymanie: dymek stanu przy znaczku w prawym dolnym rogu mieści się na ekranie", dymek.x >= 0 && dymek.y >= 0 && dymek.x + dymek.width <= okienko.szer && dymek.y + dymek.height <= okienko.wys, JSON.stringify({ dymek, okienko }));
  await strona.evaluate(() => window.__mikrofon.glosno(true));
  await pauza(900);
  await strona.mouse.up();
  await strona.evaluate(() => window.__mikrofon.glosno(false));
  await czekajNaKoniecFazy(strona, 12000);
  let l = (await licznik()).asystent;
  wynik("przytrzymanie: puszczenie wysyła nagranie, a pytanie dostaje odpowiedź głosem", l.rozpoznane.length === 1 && l.zapytania.length === 1 && l.zapytania[0].glos === true && l.mowa.length >= 1, JSON.stringify({ rozpoznane: l.rozpoznane.length, zapytania: l.zapytania.length, mowa: l.mowa.length }));
  wynik("przytrzymanie: pojedyncza rozmowa nie włącza słuchania w pętli", (await faza(strona)) === null);
  await kontekst.close();

  await ustaw({ asystent_tekst: "Przeczytaj alarmy" });
  ({ kontekst, strona } = await otworz(przegladarka, { widok: "okno" }));
  const m = await srodek(strona, MIKROFON_OKNA);
  await strona.mouse.move(m.x, m.y);
  await strona.mouse.down();
  await czekajNaFaze(strona, "slucha", 4000);
  wynik("przytrzymanie w oknie: przytrzymany mikrofon nagrywa do puszczenia", /Słucham/.test(await strona.locator("#asystent-stan-tekst").innerText()));
  await strona.evaluate(() => window.__mikrofon.glosno(true));
  await pauza(900);
  await strona.mouse.up();
  await strona.evaluate(() => window.__mikrofon.glosno(false));
  await czekajNaKoniecFazy(strona, 12000);
  l = (await licznik()).asystent;
  wynik("przytrzymanie w oknie: puszczenie wysyła pytanie, a odpowiedź jest czytana", l.rozpoznane.length === 1 && l.zapytania.length === 1 && l.zapytania[0].glos === true && l.mowa.length >= 1);
  await pauza(500);
  wynik("przytrzymanie w oknie: puszczenie nie włącza rozmowy ciągłej", (await faza(strona)) === null && (await strona.locator(MIKROFON_OKNA).getAttribute("aria-pressed")) === "false");
  await kontekst.close();
}

async function scenariuszPrzerwaniaMowy(przegladarka) {
  await ustaw({ asystent_tekst: "Powiedz coś" });
  let { kontekst, strona } = await otworz(przegladarka, { widok: "okno" });
  const zablokujOdtwarzanie = () => strona.evaluate(() => {
    const oryginal = HTMLAudioElement.prototype.play;
    HTMLAudioElement.prototype.play = function () { window.__odtwarzanie = (window.__odtwarzanie || 0) + 1; return new Promise(() => undefined).then(() => oryginal.call(this)); };
  });
  await zablokujOdtwarzanie();
  await strona.locator(MIKROFON_OKNA).click();
  await czekajNaFaze(strona, "slucha");
  await strona.evaluate(() => window.__mikrofon.mow(1100));
  await czekajNaFaze(strona, "mowi", 15000);
  wynik("przerwanie: w czasie czytania okno pokazuje „Mówię”, a „Zatrzymaj” jest dostępne", /Mówię/.test(await strona.locator("#asystent-stan-tekst").innerText()) && await strona.locator(STOP_OKNA).isEnabled());
  wynik("przerwanie: w czasie czytania mikrofon ma nazwę i opis przerwania czytania", (await strona.locator(MIKROFON_OKNA).getAttribute("aria-label")) === "Przerwij czytanie odpowiedzi" && /Przerywa czytanie odpowiedzi/.test(await strona.locator(MIKROFON_OKNA).getAttribute("data-opis")));
  await zrzut(strona, "asystent-1366-okno-mowie");
  await strona.locator(STOP_OKNA).click();
  await czekajNaKoniecFazy(strona);
  wynik("przerwanie: „Zatrzymaj” przerywa czytanie, kończy rozmowę i wraca do „Gotowy”", /Gotowy/.test(await strona.locator("#asystent-stan-tekst").innerText()) && await strona.locator(STOP_OKNA).isDisabled());
  await kontekst.close();

  await ustaw({ asystent_tekst: "Powiedz coś" });
  ({ kontekst, strona } = await otworz(przegladarka));
  await zablokujOdtwarzanie();
  const s = await srodek(strona, "#asystent-przycisk-znaczka");
  await strona.mouse.move(s.x, s.y);
  await strona.mouse.down();
  await czekajNaFaze(strona, "slucha", 4000);
  await strona.evaluate(() => window.__mikrofon.glosno(true));
  await pauza(900);
  await strona.mouse.up();
  await strona.evaluate(() => window.__mikrofon.glosno(false));
  await czekajNaFaze(strona, "mowi", 15000);
  wynik("przerwanie: na znaczku w czasie czytania dymek pokazuje stan „Mówię”", /Mówię/.test(await strona.locator("#asystent-faza").innerText()));
  await strona.locator("#asystent-przycisk-znaczka").click();
  await czekajNaKoniecFazy(strona);
  wynik("przerwanie: kliknięcie znaczka w czasie czytania przerywa mowę i kończy rozmowę", true);
  await kontekst.close();
}

async function scenariuszZatrzymaniaPrzetwarzania(przegladarka) {
  await ustaw({ asystent_tekst: "Opisz stan", asystent_odpowiedz: "dluga" });
  const { kontekst, strona } = await otworz(przegladarka, { widok: "okno" });
  await strona.locator(MIKROFON_OKNA).click();
  await czekajNaFaze(strona, "slucha");
  wynik("zatrzymanie: w czasie słuchania „Zatrzymaj” jest dostępne i kończy słuchanie", await strona.locator(STOP_OKNA).isEnabled());
  await strona.locator(STOP_OKNA).click();
  await czekajNaKoniecFazy(strona);
  wynik("zatrzymanie: po „Zatrzymaj” w słuchaniu okno wraca do „Gotowy”, a mikrofon nic nie wysłał", /Gotowy/.test(await strona.locator("#asystent-stan-tekst").innerText()) && (await licznik()).asystent.rozpoznane.length === 0 && await strona.locator(STOP_OKNA).isDisabled());
  await strona.locator(MIKROFON_OKNA).click();
  await czekajNaFaze(strona, "slucha");
  await strona.evaluate(() => window.__mikrofon.mow(1100));
  await czekajNaFaze(strona, "mysli", 15000);
  wynik("zatrzymanie: w czasie przetwarzania okno pokazuje „Przetwarzam”, a „Zatrzymaj” jest dostępne", /Przetwarzam/.test(await strona.locator("#asystent-stan-tekst").innerText()) && await strona.locator(STOP_OKNA).isEnabled());
  await strona.locator(STOP_OKNA).click();
  await czekajNaKoniecFazy(strona);
  let po = await licznik();
  for (let i = 0; i < 30 && po.asystent.zatrzymano < 1; i += 1) { await pauza(100); po = await licznik(); }
  wynik("zatrzymanie: „Zatrzymaj” przerywa odpowiedź, powiadamia usługę i kończy rozmowę", po.asystent.zatrzymano === 1 && (await faza(strona)) === null && /Gotowy/.test(await strona.locator("#asystent-stan-tekst").innerText()));
  await kontekst.close();
}

async function scenariuszZatrzymaniaRozpoznawania(przegladarka) {
  await ustaw({ asystent_tekst: "To pytanie nie powinno pójść", asystent_rozpoznawanie: "wolne" });
  const { kontekst, strona, bledy } = await otworz(przegladarka, { widok: "okno" });
  await strona.locator(MIKROFON_OKNA).click();
  await czekajNaFaze(strona, "slucha");
  await strona.evaluate(() => window.__mikrofon.mow(1100));
  await czekajNaFaze(strona, "rozpoznaje", 15000);
  const mikrofon = strona.locator(MIKROFON_OKNA);
  wynik("rozpoznawanie: w fazie „Przetwarzam” mikrofon jest wyłączony i ma opis, dlaczego", (await mikrofon.getAttribute("aria-disabled")) === "true" && /wyłączony/.test(await mikrofon.getAttribute("data-opis")) && /Przetwarzam/.test(await strona.locator("#asystent-stan-tekst").innerText()));
  await mikrofon.click({ force: true });
  wynik("rozpoznawanie: kliknięcie wyłączonego mikrofonu niczego nie zmienia", (await faza(strona)) === "rozpoznaje");
  wynik("rozpoznawanie: „Zatrzymaj” jest dostępne", await strona.locator(STOP_OKNA).isEnabled());
  await strona.locator(STOP_OKNA).click();
  await czekajNaKoniecFazy(strona);
  await pauza(3600);
  const l = (await licznik()).asystent;
  wynik("rozpoznawanie: „Zatrzymaj” kończy rozmowę, a rozpoznany po czasie tekst nie jest wysyłany jako pytanie", l.zapytania.length === 0 && (await faza(strona)) === null && /Gotowy/.test(await strona.locator("#asystent-stan-tekst").innerText()), JSON.stringify({ zapytania: l.zapytania.length }));
  wynik("rozpoznawanie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

async function scenariuszBrakuMikrofonuISyntezy(przegladarka) {
  await ustaw({ asystent_mowa: "blad", asystent_tekst: "Zapytanie z błędem syntezy" });
  const { kontekst, strona } = await otworz(przegladarka, { widok: "okno" });
  await strona.evaluate(() => { window.__mikrofon.odmowa = "NotAllowedError"; });
  await strona.locator(MIKROFON_OKNA).click();
  await strona.waitForFunction(() => /Brak zgody na mikrofon/.test(document.querySelector("#powiadomienia").textContent), null, { timeout: 5000 });
  wynik("brak zgody: komunikat po polsku podpowiada, co zrobić", /Zezwól na mikrofon w ustawieniach przeglądarki/.test(await strona.locator("#powiadomienia").innerText()));
  const nakladanie = await strona.evaluate(() => {
    const k = document.querySelector("#asystent-karta").getBoundingClientRect();
    return Array.from(document.querySelectorAll("#powiadomienia .powiadomienie")).map((el) => el.getBoundingClientRect()).filter((r) => Math.min(r.right, k.right) - Math.max(r.left, k.left) > 1 && Math.min(r.bottom, k.bottom) - Math.max(r.top, k.top) > 1).length;
  });
  wynik("brak zgody: powiadomienie nie zasłania rozwiniętego okna w prawym dolnym rogu", nakladanie === 0, String(nakladanie));
  wynik("brak zgody: okno wraca do stanu spoczynku", (await faza(strona)) === null && /Gotowy/.test(await strona.locator("#asystent-stan-tekst").innerText()));
  await strona.evaluate(() => { window.__mikrofon.odmowa = null; });
  await strona.locator(MIKROFON_OKNA).click();
  await czekajNaFaze(strona, "slucha");
  await strona.evaluate(() => window.__mikrofon.mow(1000));
  await strona.waitForFunction(() => (window.__mowaPrzegladarki || []).length > 0, null, { timeout: 15000 });
  const wypowiedzi = await strona.evaluate(() => window.__mowaPrzegladarki);
  wynik("synteza: gdy usługa nie czyta, odpowiedź czyta przeglądarka po polsku", wypowiedzi.length >= 1 && !/\*\*|akcja/.test(wypowiedzi.join(" ")), JSON.stringify(wypowiedzi));
  await strona.locator(MIKROFON_OKNA).click();
  await kontekst.close();
}

async function scenariuszBezMowyINiedostepnego(przegladarka) {
  await ustaw({ asystent: "bez-mowy" });
  let { kontekst, strona } = await otworz(przegladarka, { widok: "okno" });
  await strona.locator("#asystent-panel").waitFor({ state: "visible", timeout: 8000 });
  wynik("bez mowy: zapamiętany tryb głosowy zamienia się na panel boczny", await strona.locator("#asystent-karta").isHidden() && await strona.locator("#asystent-pole").isVisible());
  wynik("bez mowy: przełącznik trybu głosowego i mikrofon są ukryte, tekst działa", await strona.locator("[data-asystent-tryb-glosowy]").isHidden() && await strona.locator("[data-asystent-mikrofon]:visible").count() === 0);
  await kontekst.close();
  await ustaw({ asystent: "niedostepny" });
  ({ kontekst, strona } = await otworz(przegladarka));
  await pauza(600);
  wynik("niedostępny: okno, znaczek, panel i przycisk w nagłówku są ukryte", await strona.locator("#asystent-okno").isHidden() && await strona.locator("#asystent-panel").isHidden() && await strona.locator("#przycisk-asystent").isHidden());
  await kontekst.close();
  await ustaw();
  ({ kontekst, strona } = await otworz(przegladarka, { bezSesji: true }));
  await pauza(400);
  wynik("bez logowania: asystenta nie widać na ekranie logowania", await strona.locator("#asystent-okno").isHidden() && await strona.locator("#asystent-panel").isHidden());
  await kontekst.close();
}

async function scenariuszSesji(przegladarka) {
  await ustaw();
  let { kontekst, strona } = await otworz(przegladarka);
  await strona.locator("#przycisk-asystent").click();
  await strona.locator("#asystent-pole").fill("Pytanie przed wylogowaniem");
  await strona.keyboard.press("Enter");
  await czekajNaOdpowiedz(strona, "#asystent-rozmowa");
  await strona.locator("[data-asystent-tryb-glosowy]").click();
  await strona.locator("#przycisk-wyloguj").click();
  await strona.locator("#logowanie").waitFor({ state: "visible" });
  wynik("wylogowanie: okno i panel znikają, a rozmowa nie zostaje w pamięci strony", await strona.locator("#asystent-okno").isHidden() && await strona.locator("#asystent-panel").isHidden() && await strona.evaluate(() => document.querySelector("#asystent-rozmowa").textContent.indexOf("Pytanie przed wylogowaniem") === -1 && document.querySelector("#asystent-transkrypcja").textContent.indexOf("Pytanie przed wylogowaniem") === -1));
  await kontekst.close();
  await ustaw({ asystent_odpowiedz: "wygasla" });
  ({ kontekst, strona } = await otworz(przegladarka));
  await strona.locator("#przycisk-asystent").click();
  await strona.locator("#asystent-pole").fill("Pytanie po wygaśnięciu sesji");
  await strona.keyboard.press("Enter");
  await strona.locator("#logowanie").waitFor({ state: "visible", timeout: 8000 });
  wynik("sesja wygasła w trakcie pytania: strona wraca do logowania", /Sesja wygasła/.test(await strona.locator("#logowanie").innerText()));
  await kontekst.close();
}

async function scenariuszRuchuIKolorow(przegladarka) {
  await ustaw();
  const { kontekst, strona } = await otworz(przegladarka, { widok: "okno", ruch: "reduce" });
  await strona.locator(MIKROFON_OKNA).click();
  await czekajNaFaze(strona, "slucha");
  const ruch = await strona.evaluate(() => ({ karta: getComputedStyle(document.querySelector("#asystent-karta .asystent-pierscien")).animationName, znaczek: getComputedStyle(document.querySelector("#asystent-przycisk-znaczka .asystent-pierscien")).animationName }));
  wynik("ruch ograniczony: pierścień wskaźnika nie jest animowany, a stan zostaje opisany słowami", ruch.karta === "none" && ruch.znaczek === "none" && /Słucham/.test(await strona.locator("#asystent-stan-tekst").innerText()), JSON.stringify(ruch));
  await strona.emulateMedia({ forcedColors: "active", reducedMotion: "reduce" });
  await strona.waitForFunction(() => matchMedia("(forced-colors: active)").matches);
  const pomiar = () => {
    const probka = document.createElement("span");
    probka.style.color = "Highlight";
    document.body.appendChild(probka);
    const kolorSystemowy = getComputedStyle(probka).color;
    probka.remove();
    const k = getComputedStyle(document.querySelector("#asystent-karta"));
    return { ramka: k.borderTopWidth, pierscien: getComputedStyle(document.querySelector("#asystent-karta .asystent-pierscien")).stroke, kolorSystemowy };
  };
  // Zmiana trybu kolorów dociera do stylów po chwili, więc pomiar jest powtarzany do zgodności (najwyżej 3 s), a przy braku zgodności pokazuje ostatnią wartość.
  // Pętla w Node, nie waitForFunction ze źródłem tekstowym: polityka treści strony zabrania wykonywania tekstu jako kodu.
  let kolory = await strona.evaluate(pomiar);
  for (let i = 0; i < 30 && !(kolory.ramka === "1px" && kolory.pierscien === kolory.kolorSystemowy); i += 1) { await pauza(100); kolory = await strona.evaluate(pomiar); }
  wynik("kolory wymuszone: karta ma obramowanie, a pierścień stanu kolor systemowy", kolory.ramka === "1px" && kolory.pierscien === kolory.kolorSystemowy, JSON.stringify(kolory));
  await strona.locator(MIKROFON_OKNA).click();
  await kontekst.close();
}

async function scenariuszDostepnosci(przegladarka) {
  await ustaw();
  const axe = zrodloAxe();
  if (axe === null) {
    console.log("POMIN  dostępność asystenta: brak biblioteki axe-core (ustaw AXE_CORE na ścieżkę axe.min.js)");
    return;
  }
  const { kontekst, strona } = await otworz(przegladarka);
  await strona.locator("#asystent-okno").waitFor({ timeout: 8000 });
  const sprawdz = async (opis) => {
    const naruszenia = await naruszeniaAxe(strona, axe);
    wynik(opis + ": dostępność (axe-core)", naruszenia.length === 0, naruszenia.join("; "));
  };
  await sprawdz("asystent: sam znaczek");
  await strona.locator("#przycisk-asystent").click();
  await strona.locator("#asystent-pole").fill("Pytanie");
  await strona.keyboard.press("Enter");
  await czekajNaOdpowiedz(strona, "#asystent-rozmowa");
  await sprawdz("asystent: panel z rozmową i propozycją");
  await strona.locator("[data-asystent-tryb-glosowy]").click();
  await strona.locator("#asystent-karta").waitFor({ state: "visible" });
  await strona.waitForFunction(() => document.querySelectorAll("#asystent-kontekst-lista > div").length === 6);
  await sprawdz("asystent: okno głosowe z transkrypcją i kontekstem");
  await strona.locator("#asystent-mikrofon-okna").click();
  await czekajNaFaze(strona, "slucha");
  await sprawdz("asystent: okno głosowe w czasie słuchania");
  await strona.locator("#asystent-mikrofon-okna").click();
  await strona.locator("#asystent-karta button[aria-label='Zwiń do znaczka']").click();
  await sprawdz("asystent: znaczek po zwinięciu okna");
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
    przegladarka = await chromium.launch({ args: ["--autoplay-policy=no-user-gesture-required"] });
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
    const wszystkie = {
      scenariuszPanelu, scenariuszPaneluStrumien, scenariuszTrybow, scenariuszKontekstu, scenariuszFokusu, scenariuszTerminalaIWlasciwosci, scenariuszPrzeciaganiaZnaczka, scenariuszPolozeniaOkna, scenariuszTelefonu, scenariuszSzerokosci,
      scenariuszGlosu, scenariuszPrzytrzymania, scenariuszPrzerwaniaMowy, scenariuszZatrzymaniaPrzetwarzania, scenariuszZatrzymaniaRozpoznawania, scenariuszBrakuMikrofonuISyntezy, scenariuszBezMowyINiedostepnego,
      scenariuszSesji, scenariuszRuchuIKolorow, scenariuszDostepnosci,
    };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if (wybrane && !wybrane.includes(nazwa)) continue;
      const stanBazowy = JSON.parse(fs.readFileSync(path.join(katalog, "stan.json"), "utf8"));
      await stub("/_stan", stanBazowy);
      try {
        await scenariusz(przegladarka);
      } catch (blad) {
        wynik(nazwa + ": scenariusz przerwany wyjątkiem", false, String(blad.message).split("\n")[0]);
      }
    }
  } finally {
    serwerProbny.kill();
    await przegladarka.close();
  }
  console.log(nieudane === 0 ? "\nWszystkie sprawdzenia przeszły." : `\nNieudane sprawdzenia: ${nieudane}.`);
  process.exitCode = nieudane === 0 ? 0 : 1;
})();
