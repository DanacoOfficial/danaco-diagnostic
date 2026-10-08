// Scenariusze asystenta AI w prawdziwej przeglądarce na serwerze próbnym API (panel, znaczek, strumień odpowiedzi, mowa, dostępność).
// Uruchomienie: node asystent.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenariusze.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED/;
const KOD_BRAK_PRZEGLADARKI = 3;
const KLUCZ_USTAWIEN = "danaco-diagnostic-asystent";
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

function zrodloAxe() {
  const kandydaci = [process.env.AXE_CORE, path.join(process.env.NODE_PATH || "", "axe-core", "axe.min.js"),
    path.join(process.env.NODE_PATH || "", "@axe-core", "cli", "node_modules", "axe-core", "axe.min.js")];
  for (const sciezka of kandydaci) if (sciezka && fs.existsSync(sciezka)) return fs.readFileSync(sciezka, "utf8");
  return null;
}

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
    if (!mikrofon.ton) {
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
    }
    return mikrofon.ton.strumien;
  };
  mikrofon.mow = (ms) => { mikrofon.ton.wzmocnienie.gain.value = 0.6; setTimeout(() => { mikrofon.ton.wzmocnienie.gain.value = 0; }, ms); };
  mikrofon.glosno = (tak) => { if (mikrofon.ton) mikrofon.ton.wzmocnienie.gain.value = tak ? 0.6 : 0; };
};

async function otworz(przegladarka, opcje = {}) {
  const kontekst = await przegladarka.newContext({
    viewport: { width: opcje.szerokosc || 1366, height: opcje.wysokosc || 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: "light", reducedMotion: opcje.ruch || "no-preference",
  });
  if (!opcje.bezSesji) await kontekst.addInitScript(SKRYPT_URZADZEN);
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
const faza = (strona) => strona.evaluate(() => document.querySelector("#asystent-znaczek").getAttribute("data-faza"));
const czekajNaFaze = (strona, f, limit) => strona.waitForFunction((x) => document.querySelector("#asystent-znaczek").getAttribute("data-faza") === x, f, { timeout: limit || 10000 });

async function srodekZnaczka(strona) {
  const ramka = await strona.locator("#asystent-przycisk-znaczka").boundingBox();
  return { x: ramka.x + ramka.width / 2, y: ramka.y + ramka.height / 2 };
}

/* ---------- Znaczek: małe pole pytania, odpowiedź z Markdownem, kontekst ekranu, przycisk naprawy ---------- */

async function scenariuszZnaczka(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy, naruszeniaCsp } = await otworz(przegladarka, { trasa: "#/serwer/danaco-nexus/uslugi" });
  await strona.locator("#asystent-znaczek").waitFor({ timeout: 8000 });
  wynik("znaczek: widoczny po zalogowaniu, bez tła i paska", await strona.evaluate(() => {
    const przycisk = document.querySelector("#asystent-przycisk-znaczka");
    const styl = getComputedStyle(przycisk);
    return styl.backgroundColor === "rgba(0, 0, 0, 0)" && styl.borderTopWidth === "0px" && przycisk.getBoundingClientRect().width === 56;
  }));
  wynik("znaczek: przycisk w nagłówku jest widoczny i ma opis", await strona.locator("#przycisk-asystent").isVisible() && (await strona.locator("#przycisk-asystent").getAttribute("data-opis")).length > 20);
  await strona.locator("#asystent-przycisk-znaczka").click();
  await strona.locator("#asystent-mini").waitFor({ state: "visible" });
  wynik("znaczek: kliknięcie otwiera małe pole wpisywania z fokusem", await strona.evaluate(() => document.activeElement && document.activeElement.id === "asystent-mini-pole"));
  await strona.evaluate(() => {
    const el = document.createElement("p");
    el.id = "sekret-probny";
    el.textContent = "Bearer abcdefghijklmnop123456 oraz password=tajnehaslo123";
    document.body.appendChild(el);
    const zakres = document.createRange();
    zakres.selectNodeContents(el);
    getSelection().removeAllRanges();
    getSelection().addRange(zakres);
  });
  await strona.locator("#asystent-mini-pole").fill("Dlaczego Caddy się restartuje?");
  await strona.keyboard.press("Enter");
  await czekajNaOdpowiedz(strona, "#asystent-mini-odpowiedz");
  const l = (await licznik()).asystent;
  const z = l.zapytania[0] || {};
  wynik("znaczek: pytanie trafia do usługi z kontekstem ekranu", z.pytanie === "Dlaczego Caddy się restartuje?" && z.ekran && z.ekran.trasa === "#/serwer/danaco-nexus/uslugi" && /Usługi/.test(z.ekran.tytul) && z.ekran.tekst.length > 200, JSON.stringify({ trasa: z.ekran && z.ekran.trasa, tytul: z.ekran && z.ekran.tytul }));
  wynik("znaczek: pytanie niesie sesję zalogowanego", z.autoryzacja === "Bearer sesja-testowa");
  wynik("znaczek: zaznaczony tekst jest w kontekście, a hasła i tokeny zasłonięte", !!z.ekran.zaznaczenie && !/tajnehaslo123|abcdefghijklmnop123456/.test(z.ekran.zaznaczenie) && /•••/.test(z.ekran.zaznaczenie), z.ekran.zaznaczenie);
  const odpowiedz = strona.locator("#asystent-mini-odpowiedz");
  wynik("znaczek: Markdown z modelu jest bezpiecznie wyrenderowany (pogrubienie, kod, lista)", (await odpowiedz.locator("strong").innerText()) === "Caddy" && (await odpowiedz.locator("code").first().innerText()) === "4" && (await odpowiedz.locator(".asystent-tresc li").count()) === 2);
  wynik("znaczek: znaczniki HTML z modelu pozostają tekstem", (await odpowiedz.locator("b").count()) === 0 && /<b>to nie jest znacznik<\/b>/.test(await odpowiedz.innerText()));
  wynik("znaczek: częściowy blok akcji nie miga w trakcie strumienia", !/```|akcja/.test(await odpowiedz.innerText()));
  wynik("znaczek: kroki asystenta są dostępne po odpowiedzi", /Co sprawdziłem \(1\)/.test(await odpowiedz.innerText()));
  const przycisk = odpowiedz.locator("button", { hasText: "Uruchom ponownie usługę — danaco-nexus" });
  wynik("znaczek: propozycja naprawy jest przyciskiem z powodem", (await przycisk.count()) === 1 && /kilka niedawnych/.test(await odpowiedz.innerText()));
  await przycisk.click();
  await strona.locator("#okno-akcji[open]").waitFor({ timeout: 8000 });
  await strona.locator("#okno-wykonaj").waitFor({ timeout: 8000 });
  const okno = (await strona.locator("#okno-akcji").innerText()).replace(/\s+/g, " ");
  const po = await licznik();
  wynik("znaczek: przycisk otwiera zwykłe okno potwierdzenia naprawy", /Propozycja asystenta · danaco-nexus/i.test(okno) && /danaco-caddy/.test(okno) && po.przygotuj === 1 && po.wykonaj === 0, JSON.stringify({ przygotuj: po.przygotuj, wykonaj: po.wykonaj, caddy: /danaco-caddy/.test(okno) }));
  wynik("znaczek: okno pokazuje powód podany przez asystenta", /Powód podany przez asystenta/.test(okno));
  await strona.keyboard.press("Escape");
  wynik("znaczek: bez potwierdzenia nic nie zostaje wykonane", (await licznik()).wykonaj === 0);
  wynik("znaczek: brak błędów skryptu i naruszeń polityki treści", bledy.length === 0 && naruszeniaCsp.length === 0, JSON.stringify(bledy.concat(naruszeniaCsp)));
  await kontekst.close();
}

/* ---------- Znaczek: przeciąganie i zapamiętanie miejsca ---------- */

async function scenariuszPrzeciagania(przegladarka) {
  await ustaw();
  const { kontekst, strona } = await otworz(przegladarka);
  await strona.locator("#asystent-znaczek").waitFor({ timeout: 8000 });
  const przed = await srodekZnaczka(strona);
  await strona.mouse.move(przed.x, przed.y);
  await strona.mouse.down();
  await strona.mouse.move(przed.x - 200, przed.y - 150, { steps: 8 });
  await strona.mouse.up();
  const po = await srodekZnaczka(strona);
  wynik("przeciąganie: znaczek przesuwa się za myszą", Math.abs(po.x - (przed.x - 200)) < 3 && Math.abs(po.y - (przed.y - 150)) < 3, JSON.stringify({ przed, po }));
  wynik("przeciąganie: po przeciągnięciu nie otwiera się pole wpisywania", await strona.locator("#asystent-mini").isHidden());
  const zapisane = await strona.evaluate((k) => JSON.parse(localStorage.getItem(k)), KLUCZ_USTAWIEN);
  wynik("przeciąganie: miejsce jest zapisane w pamięci przeglądarki", zapisane && Math.abs(zapisane.x - (po.x - 28)) < 2, JSON.stringify(zapisane));
  await strona.reload();
  await strona.mouse.move(4, 300);
  await strona.waitForFunction(() => /Na żywo|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  await strona.locator("#asystent-znaczek").waitFor({ timeout: 8000 });
  const poOdswiezeniu = await srodekZnaczka(strona);
  wynik("przeciąganie: po odświeżeniu znaczek jest w zapamiętanym miejscu", Math.abs(poOdswiezeniu.x - po.x) < 3 && Math.abs(poOdswiezeniu.y - po.y) < 3);
  await strona.locator("#asystent-przycisk-znaczka").focus();
  await strona.keyboard.press("Shift+ArrowLeft");
  const klawiatura = await srodekZnaczka(strona);
  wynik("przeciąganie: znaczek przesuwa się też klawiaturą (Shift i strzałki)", Math.abs(klawiatura.x - (po.x - 12)) < 2);
  await strona.setViewportSize({ width: 500, height: 600 });
  await pauza(200);
  const ramka = await strona.locator("#asystent-przycisk-znaczka").boundingBox();
  wynik("przeciąganie: po zmniejszeniu okna znaczek zostaje na ekranie", ramka.x >= 0 && ramka.x + ramka.width <= 500 && ramka.y + ramka.height <= 600, JSON.stringify(ramka));
  await kontekst.close();
}

/* ---------- Panel: otwieranie, strumień, zatrzymanie, nowa rozmowa, szerokość, 400 px ---------- */

async function scenariuszPanelu(przegladarka) {
  await ustaw({ asystent_odpowiedz: "dluga" });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.locator("#przycisk-asystent").click();
  await strona.locator("#asystent-panel").waitFor({ state: "visible" });
  wynik("panel: przycisk w nagłówku otwiera panel i chowa znaczek", await strona.locator("#asystent-znaczek").isHidden() && await strona.evaluate(() => document.body.classList.contains("asystent-panel-otwarty") && document.querySelector("#przycisk-asystent").getAttribute("aria-pressed") === "true"));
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
  wynik("panel: Escape zwija panel do znaczka i oddaje mu fokus", await strona.locator("#asystent-znaczek").isVisible() && await strona.evaluate(() => document.activeElement && document.activeElement.id === "asystent-przycisk-znaczka"));
  wynik("panel: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

async function scenariuszPaneluWTelefonie(przegladarka) {
  await ustaw();
  await stub("/_scenariusz", {});
  const { kontekst, strona, bledy } = await otworz(przegladarka, { szerokosc: 400, wysokosc: 800 });
  await strona.locator("#przycisk-asystent").click();
  await strona.locator("#asystent-panel").waitFor({ state: "visible" });
  const miary = await strona.evaluate(() => {
    const p = document.querySelector("#asystent-panel").getBoundingClientRect();
    return { szer: Math.round(p.width), wys: Math.round(p.height), lewo: Math.round(p.left), przewiniecie: document.documentElement.scrollWidth - window.innerWidth };
  });
  wynik("panel 400 px: zajmuje cały ekran", miary.szer === 400 && miary.wys === 800 && miary.lewo === 0, JSON.stringify(miary));
  wynik("panel 400 px: strona nie przewija się w poziomie", miary.przewiniecie <= 0, JSON.stringify(miary));
  await strona.locator("#asystent-pole").fill("Pytanie z telefonu");
  await strona.keyboard.press("Enter");
  await czekajNaOdpowiedz(strona, "#asystent-rozmowa");
  const przyciski = await strona.evaluate(() => Array.from(document.querySelectorAll("#asystent-panel button, #asystent-panel textarea")).filter((e) => e.offsetParent !== null).map((e) => { const r = e.getBoundingClientRect(); return { szer: r.width, wys: r.height, prawo: r.right }; }));
  wynik("panel 400 px: elementy mieszczą się w ekranie i mają rozmiar do dotknięcia", przyciski.every((p) => p.prawo <= 400 && p.wys >= 36), JSON.stringify(przyciski.filter((p) => p.prawo > 400 || p.wys < 36)));
  wynik("panel 400 px: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  const axe = zrodloAxe();
  if (axe !== null) {
    await strona.evaluate(axe);
    const naruszenia = await strona.evaluate(async () => (await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } })).violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")));
    wynik("panel 400 px: dostępność (axe-core)", naruszenia.length === 0, naruszenia.join("; "));
  } else {
    console.log("POMIN  dostępność panelu: brak biblioteki axe-core (ustaw AXE_CORE na ścieżkę axe.min.js)");
  }
  await kontekst.close();
}

/* ---------- Rozmowa głosowa: mikrofon, rozpoznawanie, odpowiedź czytana, przerwanie ---------- */

async function scenariuszGlosu(przegladarka) {
  await ustaw({ asystent_tekst: "Jak się ma serwer?" });
  const { kontekst, strona, bledy, naruszeniaCsp } = await otworz(przegladarka);
  await strona.locator("#asystent-przycisk-znaczka").click();
  const mikrofon = strona.locator("#asystent-mini [data-asystent-mikrofon]");
  await mikrofon.waitFor({ state: "visible" });
  wynik("głos: przycisk mikrofonu ma opis i nazwę dla czytnika ekranu", (await mikrofon.getAttribute("aria-label")) === "Powiedz pytanie przez mikrofon" && (await mikrofon.getAttribute("data-opis")).length > 30);
  await mikrofon.click();
  await czekajNaFaze(strona, "slucha");
  wynik("głos: stan „Słucham…” jest widoczny i ogłaszany", /Słucham/.test(await strona.locator("#asystent-faza").innerText()) && (await mikrofon.getAttribute("aria-pressed")) === "true");
  await strona.evaluate(() => window.__mikrofon.mow(1200));
  // Atrapa rozpoznaje od razu, więc faza „rozpoznaje” trwa milisekundy; pewniejszym znakiem jest nagranie odebrane przez atrapę.
  for (let i = 0; i < 80 && (await licznik()).asystent.rozpoznane.length === 0; i += 1) await pauza(100);
  await pauza(1500);
  const l = (await licznik()).asystent;
  wynik("głos: nagranie trafia do rozpoznawania w niewielkim rozmiarze", l.rozpoznane.length === 1 && /audio\/(webm|mp4|ogg)/.test(l.rozpoznane[0].typ) && l.rozpoznane[0].rozmiar > 100 && l.rozpoznane[0].rozmiar < 200000, JSON.stringify(l.rozpoznane));
  wynik("głos: rozpoznany tekst idzie jako pytanie głosowe", l.zapytania.length === 1 && l.zapytania[0].pytanie === "Jak się ma serwer?" && l.zapytania[0].glos === true);
  wynik("głos: odpowiedź jest czytana zdanie po zdaniu głosem usługi", l.mowa.length >= 1 && l.mowa.every((t) => !/\*\*|`|<b>|akcja/.test(t)), JSON.stringify(l.mowa));
  await czekajNaFaze(strona, "slucha", 10000);
  wynik("głos: po odpowiedzi rozmowa wraca do słuchania", true);
  await strona.locator("#asystent-przycisk-znaczka").click();
  await strona.waitForFunction(() => !document.querySelector("#asystent-znaczek").getAttribute("data-faza"), null, { timeout: 5000 });
  wynik("głos: kliknięcie znaczka kończy rozmowę i zwalnia mikrofon", await strona.evaluate(() => !document.body.classList.contains("asystent-slucha")));
  wynik("głos: brak błędów skryptu i naruszeń polityki treści", bledy.length === 0 && naruszeniaCsp.length === 0, JSON.stringify(bledy.concat(naruszeniaCsp)));
  await kontekst.close();
}

async function scenariuszPrzytrzymania(przegladarka) {
  await ustaw({ asystent_tekst: "Przeczytaj alarmy" });
  const { kontekst, strona } = await otworz(przegladarka);
  const s = await srodekZnaczka(strona);
  await strona.mouse.move(s.x, s.y);
  await strona.mouse.down();
  await czekajNaFaze(strona, "slucha", 4000);
  wynik("przytrzymanie: przytrzymany znaczek włącza nagrywanie", true);
  await strona.evaluate(() => window.__mikrofon.glosno(true));
  await pauza(900);
  await strona.mouse.up();
  await strona.evaluate(() => window.__mikrofon.glosno(false));
  await strona.waitForFunction(() => !document.querySelector("#asystent-znaczek").getAttribute("data-faza"), null, { timeout: 12000 });
  const l = (await licznik()).asystent;
  wynik("przytrzymanie: puszczenie wysyła nagranie, a pytanie dostaje odpowiedź głosem", l.rozpoznane.length === 1 && l.zapytania.length === 1 && l.zapytania[0].glos === true && l.mowa.length >= 1, JSON.stringify({ rozpoznane: l.rozpoznane.length, zapytania: l.zapytania.length, mowa: l.mowa.length }));
  wynik("przytrzymanie: pojedyncza rozmowa nie włącza słuchania w pętli", (await faza(strona)) === null);
  await kontekst.close();
}

async function scenariuszPrzerwaniaMowy(przegladarka) {
  await ustaw({ asystent_tekst: "Powiedz coś" });
  const { kontekst, strona } = await otworz(przegladarka);
  await strona.evaluate(() => {
    const oryginal = HTMLAudioElement.prototype.play;
    HTMLAudioElement.prototype.play = function () { window.__odtwarzanie = (window.__odtwarzanie || 0) + 1; return new Promise(() => undefined).then(() => oryginal.call(this)); };
  });
  await strona.locator("#asystent-przycisk-znaczka").click();
  await strona.locator("#asystent-mini [data-asystent-mikrofon]").click();
  await czekajNaFaze(strona, "slucha");
  await strona.evaluate(() => window.__mikrofon.mow(1100));
  await czekajNaFaze(strona, "mowi", 15000);
  wynik("przerwanie: w czasie czytania znaczek pokazuje stan „Mówię”", /Mówię/.test(await strona.locator("#asystent-faza").innerText()));
  await strona.locator("#asystent-przycisk-znaczka").click();
  await strona.waitForFunction(() => !document.querySelector("#asystent-znaczek").getAttribute("data-faza"), null, { timeout: 5000 });
  wynik("przerwanie: kliknięcie w czasie czytania przerywa mowę i kończy rozmowę", true);
  await kontekst.close();
}

async function scenariuszBrakuMikrofonuISyntezy(przegladarka) {
  await ustaw({ asystent_mowa: "blad", asystent_tekst: "Zapytanie z błędem syntezy" });
  const { kontekst, strona } = await otworz(przegladarka);
  await strona.evaluate(() => { window.__mikrofon.odmowa = "NotAllowedError"; });
  await strona.locator("#asystent-przycisk-znaczka").click();
  await strona.locator("#asystent-mini [data-asystent-mikrofon]").click();
  await strona.waitForFunction(() => /Brak zgody na mikrofon/.test(document.querySelector("#powiadomienia").textContent), null, { timeout: 5000 });
  wynik("brak zgody: komunikat po polsku podpowiada, co zrobić", /Zezwól na mikrofon w ustawieniach przeglądarki/.test(await strona.locator("#powiadomienia").innerText()));
  wynik("brak zgody: znaczek wraca do stanu spoczynku", (await faza(strona)) === null);
  await strona.evaluate(() => { window.__mikrofon.odmowa = null; });
  await strona.locator("#asystent-mini [data-asystent-mikrofon]").click();
  await czekajNaFaze(strona, "slucha");
  await strona.evaluate(() => window.__mikrofon.mow(1000));
  await strona.waitForFunction(() => (window.__mowaPrzegladarki || []).length > 0, null, { timeout: 15000 });
  const wypowiedzi = await strona.evaluate(() => window.__mowaPrzegladarki);
  wynik("synteza: gdy usługa nie czyta, odpowiedź czyta przeglądarka po polsku", wypowiedzi.length >= 1 && !/\*\*|akcja/.test(wypowiedzi.join(" ")), JSON.stringify(wypowiedzi));
  await strona.locator("#asystent-przycisk-znaczka").click();
  await kontekst.close();
}

async function scenariuszBezMowyINiedostepnego(przegladarka) {
  await ustaw({ asystent: "bez-mowy" });
  let { kontekst, strona } = await otworz(przegladarka);
  await strona.locator("#asystent-przycisk-znaczka").click();
  await strona.locator("#asystent-mini").waitFor({ state: "visible" });
  wynik("bez mowy: przycisk mikrofonu jest ukryty, tekst działa", await strona.locator("[data-asystent-mikrofon]:visible").count() === 0 && await strona.locator("#asystent-mini-pole").isVisible());
  await kontekst.close();
  await ustaw({ asystent: "niedostepny" });
  ({ kontekst, strona } = await otworz(przegladarka));
  await pauza(600);
  wynik("niedostępny: znaczek, panel i przycisk w nagłówku są ukryte", await strona.locator("#asystent-znaczek").isHidden() && await strona.locator("#asystent-panel").isHidden() && await strona.locator("#przycisk-asystent").isHidden());
  await kontekst.close();
  await ustaw();
  ({ kontekst, strona } = await otworz(przegladarka, { bezSesji: true }));
  await pauza(400);
  wynik("bez logowania: asystenta nie widać na ekranie logowania", await strona.locator("#asystent-znaczek").isHidden() && await strona.locator("#asystent-panel").isHidden());
  await kontekst.close();
}

async function scenariuszSesji(przegladarka) {
  await ustaw();
  let { kontekst, strona } = await otworz(przegladarka);
  await strona.locator("#przycisk-asystent").click();
  await strona.locator("#asystent-pole").fill("Pytanie przed wylogowaniem");
  await strona.keyboard.press("Enter");
  await czekajNaOdpowiedz(strona, "#asystent-rozmowa");
  await strona.locator("#przycisk-wyloguj").click();
  await strona.locator("#logowanie").waitFor({ state: "visible" });
  wynik("wylogowanie: panel znika, a rozmowa nie zostaje w pamięci strony", await strona.locator("#asystent-panel").isHidden() && await strona.evaluate(() => document.querySelector("#asystent-rozmowa").textContent.indexOf("Pytanie przed wylogowaniem") === -1));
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

async function scenariuszDostepnosci(przegladarka) {
  await ustaw();
  const axe = zrodloAxe();
  if (axe === null) {
    console.log("POMIN  dostępność asystenta: brak biblioteki axe-core (ustaw AXE_CORE na ścieżkę axe.min.js)");
    return;
  }
  const { kontekst, strona } = await otworz(przegladarka);
  await strona.locator("#asystent-znaczek").waitFor({ timeout: 8000 });
  const sprawdz = async (opis) => {
    await strona.evaluate(axe);
    const naruszenia = await strona.evaluate(async () => (await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } })).violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")));
    wynik(opis + ": dostępność (axe-core)", naruszenia.length === 0, naruszenia.join("; "));
  };
  await sprawdz("asystent: sam znaczek");
  await strona.locator("#asystent-przycisk-znaczka").click();
  await strona.locator("#asystent-mini-pole").fill("Pytanie");
  await strona.keyboard.press("Enter");
  await czekajNaOdpowiedz(strona, "#asystent-mini-odpowiedz");
  await sprawdz("asystent: małe pole z odpowiedzią i propozycją");
  await strona.locator("#asystent-mini button", { hasText: /Otwórz panel/ }).click().catch(() => strona.locator("#asystent-mini [aria-label='Otwórz panel']").click());
  await strona.locator("#asystent-panel").waitFor({ state: "visible" });
  await strona.locator("#asystent-pole").fill("Drugie pytanie");
  await strona.keyboard.press("Enter");
  await czekajNaOdpowiedz(strona, "#asystent-rozmowa");
  await sprawdz("asystent: panel z rozmową");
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
    const wszystkie = { scenariuszZnaczka, scenariuszPrzeciagania, scenariuszPanelu, scenariuszPaneluWTelefonie, scenariuszGlosu, scenariuszPrzytrzymania, scenariuszPrzerwaniaMowy, scenariuszBrakuMikrofonuISyntezy, scenariuszBezMowyINiedostepnego, scenariuszSesji, scenariuszDostepnosci };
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
