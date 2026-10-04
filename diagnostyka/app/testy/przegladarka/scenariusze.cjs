// Scenariusze strony index.html w prawdziwej przeglądarce (Chromium z Playwright) na serwerze próbnym API.
// Uruchomienie: node scenariusze.cjs <katalog-z-plikami> <port>; katalog zawiera zywa.html, offline.html i stan.json.
// Kod wyjścia: 0 wszystko w porządku, 1 nieudane sprawdzenia, 3 brak przeglądarki (test Pythona jest wtedy pomijany).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const [, , katalog, port] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED/;
const KOD_BRAK_PRZEGLADARKI = 3;
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}
const stub = (sciezka, tresc) => fetch(STUB + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) });
const licznik = () => fetch(STUB + "/_licznik").then((r) => r.json());
const plik = (nazwa) => "file://" + path.join(katalog, nazwa);

async function otworz(przegladarka, opcje = {}) {
  const kontekst = await przegladarka.newContext({ viewport: { width: opcje.szerokosc || 1366, height: opcje.wysokosc || 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: opcje.schemat || "light" });
  const strona = await kontekst.newPage();
  const bledy = [];
  strona.on("console", (m) => { if (["error", "warning"].includes(m.type()) && !IGNOROWANE_BLEDY.test(m.text())) bledy.push(m.text()); });
  strona.on("pageerror", (blad) => bledy.push("wyjątek: " + blad.message));
  return { kontekst, strona, bledy };
}
const naZywo = (strona) => strona.waitForFunction(() => /Na żywo/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });

async function scenariuszOffline(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("offline.html"));
  await strona.waitForFunction(() => /Bez połączenia/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  const baner = (await strona.locator("#baner").innerText()).replace(/\s+/g, " ");
  wynik("offline: baner z godziną stanu i informacją o wyłączonych naprawach", /Brak połączenia z usługą diagnostyki/.test(baner) && /stan zapisany o \d\d:\d\d/.test(baner) && /Naprawy są wyłączone/.test(baner), baner);
  const aktywne = await strona.locator('button.przycisk-maly:not([aria-disabled="true"]):text-matches("Zakończ|Uruchom ponownie|Zatrzymaj")').count();
  wynik("offline: żaden przycisk naprawy nie jest aktywny", aktywne === 0 && (await strona.locator('button[aria-disabled="true"]').count()) > 3, "aktywnych: " + aktywne);
  wynik("offline: powód wyłączenia widoczny w sekcji", /Brak połączenia z usługą diagnostyki/.test(await strona.locator(".uwaga-naprawy").first().innerText()));
  await strona.locator('#s-naprawy button[aria-disabled="true"]').first().click({ force: true });
  wynik("offline: kliknięcie wyłączonego przycisku tłumaczy powód", /Brak połączenia/.test(await strona.locator("#powiadomienia").innerText()));
  wynik("offline: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszNaZywo(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html"));
  await naZywo(strona);
  wynik("na żywo: 13 sekcji i dwa kafelki serwerów", (await strona.locator("details.sekcja").count()) === 13 && (await strona.locator(".karta").count()) === 2);
  await strona.locator("#tabela-uslugi th").first().hover();
  await strona.waitForFunction(() => document.querySelector("#dymek") && !document.querySelector("#dymek").hidden, null, { timeout: 3000 });
  wynik("na żywo: dymek po najechaniu na nagłówek kolumny", /usługi/i.test(await strona.locator("#dymek").innerText()));
  await strona.keyboard.press("Escape");
  wynik("na żywo: Esc chowa dymek", await strona.locator("#dymek").isHidden());
  wynik("na żywo: siatka ma jeden punkt wejścia", (await strona.locator('#tabela-uslugi [tabindex="0"]').count()) === 1);
  await strona.keyboard.press("Shift");
  await strona.locator('#tabela-uslugi [tabindex="0"]').focus();
  await strona.keyboard.press("ArrowDown");
  await strona.keyboard.press("ArrowRight");
  wynik("na żywo: strzałki przesuwają fokus w siatce i pokazują dymek", (await strona.evaluate(() => document.activeElement.closest("td,th").getAttribute("data-klucz"))).endsWith("|stan") && (await strona.locator("#dymek").isVisible()));
  await strona.locator(".karta-przycisk", { hasText: "danaco-server" }).click();
  wynik("na żywo: kliknięcie drugiego kafelka przełącza szczegóły", /Szczegóły serwera danaco-server/.test(await strona.locator("#tytul-panelu").innerText()));
  await strona.locator(".karta-przycisk", { hasText: "danaco-nexus" }).click();
  const bezOpisu = await strona.evaluate(() => [...document.querySelectorAll("#panel button, #gora button")].filter((b) => !b.closest("[data-opis]")).map((b) => b.textContent.trim()));
  wynik("na żywo: każdy przycisk ma opis", bezOpisu.length === 0, bezOpisu.join(" | "));
  wynik("na żywo: każda kolumna ma opis", (await strona.evaluate(() => [...document.querySelectorAll("th")].filter((t) => !t.hasAttribute("data-opis") && !t.hasAttribute("data-opis-ref")).length)) === 0);
  const refy = await strona.evaluate(() => [...new Map([...document.querySelectorAll("#panel [data-opis-ref]")].map((e) => [e.getAttribute("data-opis-ref"), e.getAttribute("data-klucz")])).entries()]);
  const bezDymka = [];
  for (const [ref, klucz] of refy) {
    const el = strona.locator(`[data-klucz="${klucz}"][data-opis-ref="${ref}"]`).first();
    await el.scrollIntoViewIfNeeded();
    await strona.keyboard.press("Shift");
    await el.focus();
    if (!(await strona.locator("#dymek").isVisible()) || !(await strona.locator("#dymek").innerText()).trim()) bezDymka.push(ref);
  }
  wynik("na żywo: wszystkie odwołania do rejestru opisów dają dymek", bezDymka.length === 0, `sprawdzono ${refy.length}; bez dymka: ${bezDymka.join(", ")}`);
  const blokada = strona.locator("#tabela-najwieksze td .blokada").first();
  const komorkaBlokady = blokada.locator("xpath=ancestor::td[1]");
  await komorkaBlokady.scrollIntoViewIfNeeded();
  await strona.keyboard.press("Shift");
  await komorkaBlokady.focus();
  const powodBlokady = (await blokada.getAttribute("data-opis")).replace(/^Niedostępne: /, "");
  wynik("na żywo: powód ochrony procesu krytycznego widoczny w dymku po fokusie z klawiatury", (await strona.locator("#dymek").isVisible()) && (await strona.locator("#dymek").innerText()).includes(powodBlokady), powodBlokady);
  const nieosiagalne = await strona.evaluate(() => [...document.querySelectorAll("#panel table[data-siatka] td [data-opis]")]
    .filter((el) => !el.closest("button, a[href], input") && !(el.closest("td").getAttribute("data-opis") || "").includes(el.getAttribute("data-opis")))
    .map((el) => el.getAttribute("data-opis").slice(0, 60)));
  wynik("na żywo: opisy wskaźników w komórkach tabel są w opisie komórki (dostępne z klawiatury)", nieosiagalne.length === 0, nieosiagalne.slice(0, 3).join(" | "));
  const wiszacy = strona.locator("#tabela-wiszace tbody tr").first();
  wynik("na żywo: proces wiszący ma zamiast przycisku etykietę „Czeka na dysk” z powodem", (await wiszacy.locator("button").count()) === 0 && /Czeka na dysk/.test(await wiszacy.locator(".blokada").innerText()));
  await strona.keyboard.press("Escape");
  wynik("na żywo: serwer bez stref maszyn i bez alarmów ma werdykt „Wszystko w porządku”", /Wszystko w porządku/.test(await strona.locator(".karta").nth(1).innerText()));
  await strona.locator("#przycisk-pomoc").click();
  await strona.locator("#okno-pomocy h2").waitFor({ timeout: 5000 });
  const bezOpisuWPomocy = await strona.evaluate(() => [...document.querySelectorAll("#okno-pomocy button")].filter((b) => !b.closest("[data-opis]")).map((b) => b.textContent.trim() || b.getAttribute("aria-label")));
  wynik("na żywo: każdy przycisk okna pomocy ma opis", bezOpisuWPomocy.length === 0, bezOpisuWPomocy.join(" | "));
  await strona.keyboard.press("Escape");
  wynik("na żywo: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszOkienNaprawy(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html"));
  await naZywo(strona);
  const okno = strona.locator("#okno-akcji");
  const tytul = async () => (await okno.locator("h2").innerText()).trim();
  const tekst = async () => (await okno.innerText()).replace(/\s+/g, " ");
  const otworzOkno = async () => {
    const wiersz = strona.locator("#tabela-uslugi tbody tr", { has: strona.locator("button", { hasText: "Uruchom ponownie" }) }).first();
    await wiersz.scrollIntoViewIfNeeded();
    await wiersz.getByRole("button", { name: /Uruchom ponownie/ }).click();
  };
  const zamknij = async () => { await strona.keyboard.press("Escape"); await okno.evaluate((d) => !d.open); };
  const bezOpisu = [];
  const sprawdzOpisyPrzyciskow = async (faza) => {
    for (const t of await okno.evaluate((d) => [...d.querySelectorAll("button")].filter((b) => !b.closest("[data-opis]")).map((b) => b.textContent.trim() || b.getAttribute("aria-label")))) bezOpisu.push(faza + ": " + t);
  };

  await stub("/_scenariusz", { przygotuj: "cel-zmienil-sie", wykonaj: "ok", wygasa_s: 120 });
  await otworzOkno();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  await sprawdzOpisyPrzyciskow("błąd");
  wynik("okno: odmowa przygotowania pokazuje komunikat usługi", (await tytul()) === "Naprawa się nie udała" && /Komunikat usługi dla kodu cel-zmienil-sie/.test(await tekst()));
  await zamknij();

  await stub("/_scenariusz", { przygotuj: "smieci" });
  await otworzOkno();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("okno: odpowiedź nie-JSON nie pokazuje surowej treści", /nie rozumie/.test(await tekst()) && !/<html>/.test(await tekst()));
  await zamknij();

  await stub("/_scenariusz", { przygotuj: "zerwij" });
  await otworzOkno();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("okno: zerwane połączenie daje komunikat o braku łączności", /Nie udało się połączyć/.test(await tekst()));
  await zamknij();

  await stub("/_scenariusz", { przygotuj: "ok", wygasa_s: 3 });
  await otworzOkno();
  await okno.locator("#okno-haslo").waitFor({ timeout: 10000 });
  await sprawdzOpisyPrzyciskow("potwierdzenie");
  wynik("okno: opis z usługi, ryzyko i możliwość cofnięcia", /Wykonać akcję restart-uslugi/.test(await tekst()) && /Ryzyko średnie/.test(await tekst()) && /Częściowo\./.test(await tekst()));
  await strona.waitForFunction(() => document.querySelector("#okno-akcji h2").textContent === "Czas na potwierdzenie minął", null, { timeout: 8000 });
  await sprawdzOpisyPrzyciskow("wygaśnięcie");
  await stub("/_scenariusz", { wygasa_s: 120 });
  await okno.locator("#okno-ponow").click();
  await okno.locator("#okno-haslo").waitFor({ timeout: 10000 });
  wynik("okno: po wygaśnięciu można przygotować naprawę ponownie", /Potwierdź w ciągu/.test(await tekst()));
  await okno.locator("#okno-wykonaj").click();
  wynik("okno: puste hasło jest odrzucane w oknie", /Wpisz hasło/.test(await okno.locator("#okno-blad-tekst").innerText()));
  await zamknij();

  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "zle-haslo-raz" });
  await otworzOkno();
  await okno.locator("#okno-haslo").fill("x");
  await okno.locator("#okno-wykonaj").click();
  await strona.waitForFunction(() => /Nieprawidłowe/.test(document.querySelector("#okno-blad-tekst")?.textContent || ""), null, { timeout: 10000 });
  wynik("okno: po złym haśle pobrany nowy token", (await licznik()).przygotuj === 2);
  await okno.locator("#okno-haslo").fill("y");
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("okno: druga próba kończy się sukcesem", /Wykonano po ponownej próbie/.test(await tekst()));
  await zamknij();

  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok" });
  await otworzOkno();
  await okno.locator("#okno-haslo").fill("x");
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  await sprawdzOpisyPrzyciskow("sukces");
  wynik("okno: sukces ze szczegółami po polsku", (await tytul()) === "Naprawa wykonana" && /Stan po restarcie działa/.test(await tekst()) && !/\b(active|running)\b/.test(await tekst()), await tekst());
  await zamknij();

  await stub("/_scenariusz", { wykonaj: "zerwij" });
  await otworzOkno();
  await okno.locator("#okno-haslo").fill("x");
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("okno: utrata połączenia w trakcie naprawy daje uczciwy komunikat", /Nie wiadomo, czy naprawa została wykonana/.test(await tekst()));
  await zamknij();

  await stub("/_scenariusz", { wykonaj: "blokada" });
  await otworzOkno();
  await okno.locator("#okno-haslo").fill("x");
  await okno.locator("#okno-wykonaj").click();
  await strona.waitForFunction(() => document.querySelector("#okno-akcji h2").textContent === "Naprawy są zablokowane", null, { timeout: 10000 });
  await sprawdzOpisyPrzyciskow("blokada");
  wynik("okno: blokada pokazuje godzinę odblokowania", /Odblokowanie około \d\d:\d\d/.test(await tekst()));
  await zamknij();
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok" });
  await otworzOkno();
  wynik("okno: blokada jest pamiętana bez nowych żądań", (await tytul()) === "Naprawy są zablokowane" && (await licznik()).przygotuj === 0);
  await zamknij();
  wynik("okno: każdy przycisk okna naprawy ma opis we wszystkich fazach", bezOpisu.length === 0, bezOpisu.join(" | "));
  wynik("okno: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszOkienKazdejNaprawy(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html"));
  await naZywo(strona);
  const okno = strona.locator("#okno-akcji");
  const przyciski = [
    ["zakończ proces", strona.locator("#tabela-sieroty button", { hasText: "Zakończ" }).first()],
    ["zakończ rodzica martwego procesu", strona.locator("#tabela-zombie button", { hasText: "Zakończ rodzica" }).first()],
    ["restart usługi", strona.locator("#tabela-uslugi button", { hasText: "Uruchom ponownie" }).first()],
    ["zwolnienie pamięci", strona.locator("#s-naprawy button", { hasText: "Zwolnij pamięć podręczną" })],
    ["zatrzymanie maszyny", strona.locator("#s-maszyny button", { hasText: "Zatrzymaj maszynę" }).first()],
    ["restart serwera", strona.locator("#s-naprawy button", { hasText: "Uruchom serwer ponownie" })],
  ];
  for (const [nazwa, przycisk] of przyciski) {
    await przycisk.scrollIntoViewIfNeeded();
    await przycisk.click();
    await okno.locator("#okno-haslo").waitFor({ timeout: 10000 });
    const t = (await okno.innerText()).replace(/\s+/g, " ");
    const tlo = await okno.locator(".ocena-akcji .ryzyko").first().evaluate((e) => getComputedStyle(e).backgroundColor);
    wynik(`okno „${nazwa}”: co się stanie, ryzyko w kolorze i czy można cofnąć`, /Co się stanie/.test(t) && /Ryzyko (niskie|średnie|wysokie)/.test(t) && /Czy można cofnąć/.test(t) && tlo !== "rgba(0, 0, 0, 0)", tlo);
    await okno.getByRole("button", { name: "Anuluj" }).click();
  }
  wynik("okna każdej naprawy: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszRestartuSerwera(przegladarka) {
  const stanSerwera = JSON.parse(fs.readFileSync(path.join(katalog, "stan.json"), "utf8"));
  await stub("/_stan", stanSerwera);
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", wygasa_s: 120 });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html"));
  await naZywo(strona);
  const okno = strona.locator("#okno-akcji");
  await strona.locator("#s-naprawy button", { hasText: "Uruchom serwer ponownie" }).click();
  await okno.locator("#okno-haslo").waitFor({ timeout: 10000 });
  wynik("restart serwera: wymagane wpisanie nazwy serwera i ryzyko wysokie", (await okno.locator("#okno-potwierdzenie").count()) === 1 && /Ryzyko wysokie/.test(await okno.innerText()));
  await strona.mouse.move(0, 0);
  const haslaNieWidac = await strona.evaluate(() => {
    const pole = document.querySelector("#okno-haslo");
    pole.scrollIntoView({ block: "center" });
    const r = pole.getBoundingClientRect();
    return document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2) !== pole;
  });
  wynik("restart serwera: pole hasła nie jest zasłonięte dymkiem, gdy fokus jest w polu potwierdzenia", !haslaNieWidac);
  await okno.locator("#okno-haslo").fill("cokolwiek");
  await okno.locator("#okno-potwierdzenie").fill("zla-nazwa");
  await okno.locator("#okno-wykonaj").click();
  wynik("restart serwera: zła nazwa odrzucona w oknie, bez wysłania żądania", /nie zgadza się/.test(await okno.locator("#okno-blad-tekst").innerText()) && (await licznik()).wykonaj === 0);
  await okno.getByRole("button", { name: "Anuluj" }).click();
  wynik("restart serwera: anulowanie zamyka okno i oddaje fokus przyciskowi", !(await okno.evaluate((d) => d.open)) && /Uruchom serwer ponownie/.test(await strona.evaluate(() => document.activeElement.textContent)));
  wynik("restart serwera: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

function zatruj(wartosc, klucz) {
  const strukturalne = new Set(["serwer", "stan", "rodzaj", "poziom", "obszar", "droga", "zdrowie", "akcje", "zrodlo", "kolejnosc", "adresy_strony", "strefa", "pod_stan", "system_plikow", "od", "t", "zebrano", "wygenerowano", "rozruch", "najstarszy", "nastepne_czyszczenie", "zmierzono", "ostatni_kontakt", "ostatnia_aktywnosc", "ostatnie_uzgodnienie", "start", "ryzyko", "wersja", "adres", "punkt", "urzadzenie"]);
  if (typeof wartosc === "string") return strukturalne.has(klucz) ? wartosc : '<img src=x onerror="window.__xss=1"><script>window.__xss=2</script>' + wartosc;
  if (Array.isArray(wartosc)) return wartosc.map((x) => zatruj(x, klucz));
  if (wartosc && typeof wartosc === "object") return Object.fromEntries(Object.entries(wartosc).map(([k, v]) => [k, zatruj(v, k)]));
  return wartosc;
}

async function scenariuszDanychNiepelnychIZatrutych(przegladarka) {
  const bazowy = JSON.parse(fs.readFileSync(path.join(katalog, "stan.json"), "utf8"));
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html"));
  await naZywo(strona);
  await stub("/_stan", zatruj(bazowy, ""));
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => document.body.innerText.includes("<img src=x onerror"), null, { timeout: 5000 });
  const dane = await strona.evaluate(() => ({ xss: window.__xss, obrazy: document.querySelectorAll('img[src="x"]').length, sekcje: document.querySelectorAll("details.sekcja").length }));
  wynik("dane zatrute: tekst wyświetlony dosłownie, bez wykonania kodu", dane.xss === undefined && dane.obrazy === 0 && dane.sekcje === 13, JSON.stringify(dane));

  const bezSekcji = JSON.parse(JSON.stringify(bazowy));
  const nexus = bezSekcji.serwery["danaco-nexus"];
  for (const klucz of ["procesor", "pamiec", "kontenery", "maszyny", "siec", "sesje", "kosz", "procesy"]) nexus[klucz] = { dostepne: false, powod: `Źródło danych (${klucz}) nie odpowiada.` };
  nexus.uslugi = [];
  nexus.dyski = [];
  nexus.alarmy = [];
  nexus.trend = { krok_s: 60, punkty: [] };
  bezSekcji.serwery["danaco-server"] = { serwer: "danaco-server", osiagalny: false, powod: "Brak połączenia z danaco-server.", ostatni_stan: null };
  await stub("/_stan", bezSekcji);
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => document.querySelectorAll(".komunikat-sekcji").length >= 6, null, { timeout: 5000 });
  const tekst = await strona.locator("#panel").innerText();
  wynik("sekcje bez danych: komunikaty po polsku, bez surowych wartości", !/undefined|NaN|\[object|\bnull\b/.test(tekst), (tekst.match(/undefined|NaN|\[object|\bnull\b/g) || []).join(","));
  const kafelek = (await strona.locator(".karta").first().innerText()).replace(/\s+/g, " ");
  wynik("sekcje bez danych: kafelek nie twierdzi, że wszystko jest w porządku", !/Wszystko w porządku/.test(kafelek) && /brak danych/.test(kafelek), kafelek.slice(0, 160));
  wynik("dane niepełne i zatrute: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await stub("/_stan", bazowy);
  await kontekst.close();
}

async function scenariuszUkladu(przegladarka) {
  for (const [nazwa, szerokosc, schemat] of [["telefon, jasny", 400, "light"], ["telefon, ciemny", 400, "dark"], ["tablet", 820, "light"], ["pulpit, ciemny", 1366, "dark"]]) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, { szerokosc, wysokosc: 900, schemat });
    await strona.goto(plik("zywa.html"));
    await naZywo(strona);
    const wymiary = await strona.evaluate(() => ({ okno: document.documentElement.clientWidth, tresc: document.documentElement.scrollWidth }));
    wynik(`układ ${nazwa}: brak poziomego przewijania strony`, wymiary.tresc <= wymiary.okno, JSON.stringify(wymiary));
    wynik(`układ ${nazwa}: brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy));
    await kontekst.close();
  }
}

async function scenariuszOdpornosci(przegladarka) {
  const bazowy = JSON.parse(fs.readFileSync(path.join(katalog, "stan.json"), "utf8"));
  const { kontekst, strona } = await otworz(przegladarka);
  const defekty = [];
  strona.on("console", (m) => { if (m.type() === "error" && /Nie udało się zbudować sekcji/.test(m.text())) defekty.push(m.text().slice(0, 160)); });
  strona.on("pageerror", (blad) => defekty.push("wyjątek: " + blad.message));
  await strona.goto(plik("zywa.html"));
  await naZywo(strona);
  let ziarno = 4242;
  const los = () => { ziarno = (ziarno * 1103515245 + 12345) % 2147483648; return ziarno / 2147483648; };
  const sciezki = [];
  const zbierz = (w, prefiks) => { if (w && typeof w === "object") for (const k of Object.keys(w)) { sciezki.push(prefiks.concat(k)); zbierz(w[k], prefiks.concat(k)); } };
  zbierz(bazowy.serwery, ["serwery"]);
  const kandydaci = sciezki.filter((s) => s.length >= 3);
  const wartosci = [null, "tekst", 0, -5, [], {}, true, 1e99, "2026-13-45T99:99:99Z", [null], [{}], { x: 1 }];
  for (let i = 0; i < 120; i += 1) {
    const kopia = JSON.parse(JSON.stringify(bazowy));
    const sciezka = kandydaci[Math.floor(los() * kandydaci.length)];
    let cel = kopia;
    for (const k of sciezka.slice(0, -1)) cel = cel && cel[k];
    if (!cel || typeof cel !== "object") continue;
    const rodzaj = Math.floor(los() * (wartosci.length + 1));
    if (rodzaj === wartosci.length) delete cel[sciezka[sciezka.length - 1]]; else cel[sciezka[sciezka.length - 1]] = JSON.parse(JSON.stringify(wartosci[rodzaj]));
    await stub("/_stan", kopia);
    await strona.click("#przycisk-odswiez");
    await strona.waitForTimeout(100);
    if (i % 30 === 0) await strona.locator(".karta-przycisk").nth((i / 30) % 2).click();
  }
  wynik("odporność: 120 uszkodzonych stanów nie wywołuje błędów w sekcjach", defekty.length === 0, defekty.slice(0, 3).join(" | "));
  await stub("/_stan", bazowy);
  await kontekst.close();
}

function zrodloAxe() {
  const kandydaci = [process.env.AXE_CORE, path.join(process.env.NODE_PATH || "", "axe-core", "axe.min.js"),
    path.join(process.env.NODE_PATH || "", "@axe-core", "cli", "node_modules", "axe-core", "axe.min.js")];
  for (const sciezka of kandydaci) {
    if (sciezka && fs.existsSync(sciezka)) return fs.readFileSync(sciezka, "utf8");
  }
  return null;
}

async function scenariuszDostepnosc(przegladarka) {
  const axe = zrodloAxe();
  if (axe === null) {
    console.log("POMIN  dostępność: brak biblioteki axe-core (ustaw AXE_CORE na ścieżkę axe.min.js)");
    return;
  }
  const naruszenia = async (strona) => {
    await strona.evaluate(axe);
    return await strona.evaluate(async () => {
      const w = await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } });
      return w.violations.map((v) => `${v.id} (${v.nodes.length})`);
    });
  };
  for (const schemat of ["light", "dark"]) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, { schemat });
    await strona.goto(plik("zywa.html"));
    await naZywo(strona);
    const v1 = await naruszenia(strona);
    wynik(`dostępność: strona w motywie ${schemat === "dark" ? "ciemnym" : "jasnym"} bez naruszeń axe-core`, v1.length === 0, v1.join("; "));
    if (schemat === "light") {
      const wiersz = strona.locator("#tabela-uslugi tbody tr", { has: strona.locator("button", { hasText: "Uruchom ponownie" }) }).first();
      await wiersz.scrollIntoViewIfNeeded();
      await wiersz.getByRole("button", { name: /Uruchom ponownie/ }).click();
      await strona.locator("#okno-akcji #okno-haslo").waitFor({ timeout: 10000 });
      const v2 = await naruszenia(strona);
      wynik("dostępność: okno potwierdzenia naprawy bez naruszeń axe-core", v2.length === 0, v2.join("; "));
      await strona.keyboard.press("Escape");
    }
    wynik(`dostępność: brak błędów skryptu (${schemat})`, bledy.length === 0, JSON.stringify(bledy));
    await kontekst.close();
  }
}

async function czekajNaSerwerProbny() {
  for (let proba = 0; proba < 50; proba += 1) {
    try {
      await licznik();
      return;
    } catch {
      await new Promise((gotowe) => setTimeout(gotowe, 100));
    }
  }
  throw new Error("Serwer próbny API nie odpowiedział w ciągu 5 sekund.");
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
  const serwerProbny = spawn("node", [path.join(__dirname, "stub-api.cjs"), port, path.join(katalog, "stan.json")], { stdio: "inherit" });
  try {
    await czekajNaSerwerProbny();
    for (const scenariusz of [scenariuszOffline, scenariuszNaZywo, scenariuszOkienNaprawy, scenariuszOkienKazdejNaprawy, scenariuszRestartuSerwera, scenariuszDanychNiepelnychIZatrutych, scenariuszUkladu, scenariuszOdpornosci, scenariuszDostepnosc]) {
      await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120 });
      await stub("/_stan", JSON.parse(fs.readFileSync(path.join(katalog, "stan.json"), "utf8")));
      await scenariusz(przegladarka);
    }
  } finally {
    await przegladarka.close();
    serwerProbny.kill();
  }
  process.exitCode = nieudane ? 1 : 0;
})();
