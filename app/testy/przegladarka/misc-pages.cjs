// Scenariusze stron pomocniczych (etap C8) w prawdziwej przeglądarce na serwerze próbnym API: Pomoc (rozdziały jako karty, tabela napraw, skróty z rejestru), „Nie ma takiej strony”,
// stan połączenia i stopka (etykiety świeżości), axe-core oraz układ 400 px i 1366 px. Selektory po atrybutach `data-*`.
// Uruchomienie: node misc-pages.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenariusze.cjs (3 = brak przeglądarki). Zrzuty: DANACO_ZRZUTY=<katalog>.
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { pathToFileURL } = require("url");
const { chromium } = require("playwright");
const { przejmij } = require("./kolejka.cjs");
const { pomoce } = require("./pomoce-config.cjs");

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
  const rejestr = await import(pathToFileURL(path.join(__dirname, "..", "..", "szablon", "wspolne", "route-registry.js")).href);
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/pomoc");
  await naStronie(strona, "#/pomoc");
  const karty = await strona.locator("#widok .page-tabs-tab").evaluateAll((el) => el.map((x) => x.getAttribute("data-karta")));
  wynik("pomoc: rozdziały to karty strony (wszystkie, czytanie, kolory, naprawy, słowniczek, klawiatura)", karty.join() === "wszystkie,czytanie,kolory,naprawy,slowniczek,klawiatura", karty.join());
  wynik("pomoc: bieżąca karta „Wszystkie” ma aria-current, a treść ma pięć sekcji", (await strona.locator('.page-tabs-tab[aria-current="page"]').getAttribute("data-karta")) === "wszystkie" && (await strona.locator("#widok [data-section]").count()) >= 5);
  wynik("pomoc: tytuł strony to „Pomoc”, a lead opisuje zawartość", (await strona.locator("#tytul-widoku").innerText()) === "Pomoc" && /kolorów, poziomów ryzyka/.test(await tekst(strona.locator("#widok"))));
  const tresc = await tekst(strona.locator("#widok"));
  wynik("pomoc: etykiety świeżości to „bieżący odczyt” i „brak połączenia” (bez „Na żywo”)", /bieżący odczyt/.test(tresc) && /brak połączenia/.test(tresc) && !/na żywo/i.test(tresc), tresc.slice(0, 300));
  await strona.locator('.page-tabs-tab[data-karta="klawiatura"]').click();
  await naStronie(strona, "#/pomoc/klawiatura");
  const skroty = await strona.locator('[data-fact^="page-"]').evaluateAll((el) => el.map((x) => x.getAttribute("data-fact").replace("page-", "")));
  const oczekiwane = rejestr.ROUTE_LIST.filter((r) => r.shortcut).map((r) => r.shortcut).sort();
  wynik("pomoc: skróty „g” + litera to 18 stron z rejestru", skroty.length === 18 && skroty.slice().sort().join() === oczekiwane.join(), skroty.join());
  const cyfry = await strona.locator('[data-fact^="topic-"]').evaluateAll((el) => el.map((x) => x.getAttribute("data-fact").replace("topic-", "")));
  wynik("pomoc: skróty „g” + cyfra to dziesięć zakładek (1–9 i 0)", cyfry.join() === rejestr.TOPICS.map((t) => t.shortcut).join(), cyfry.join());
  wynik("pomoc: opis skrótów podaje liczbę stron i cyfry zakładek", /jednej z 18 najczęstszych stron/.test(await tekst(strona.locator("#widok"))) && /1–9 albo 0/.test(await tekst(strona.locator("#widok"))));
  await strona.locator('.page-tabs-tab[data-karta="naprawy"]').click();
  await naStronie(strona, "#/pomoc/naprawy");
  wynik("pomoc: naprawy to tabela z ryzykiem i cofnięciem", (await strona.locator('[data-table="pomoc-naprawy"] tbody tr[data-row]').count()) === 11 && (await strona.locator('[data-table="pomoc-naprawy"] .okno-naprawy-ryzyko').count()) === 11);
  await strona.locator('[data-akcja="table-sort"][data-kolumna="name"]').click();
  wynik("pomoc: tabela napraw sortuje się po nazwie (?sort= w adresie)", /sort=name/.test(await hash(strona)));
  await dostepnosc(strona, "pomoc: naprawy (1366 px)");
  await zrzut(strona, "pomoc-naprawy--1366");
  await strona.locator('.page-tabs-tab[data-karta="slowniczek"]').click();
  await naStronie(strona, "#/pomoc/slowniczek");
  wynik("pomoc: słowniczek to lista faktów", (await strona.locator("#widok .fact-row").count()) >= 20);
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
  wynik("brak: „Więcej ▾” ma Pomoc", (await strona.locator('.action-menu-list [data-akcja="help"]').count()) === 1);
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

const SCENARIUSZE = { scenariuszPomocy, scenariuszBraku };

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
