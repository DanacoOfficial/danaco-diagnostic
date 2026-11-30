// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze Pulpitu, strony serwera, spisu obszarów i panelu szczegółów (etap C3c) w prawdziwej przeglądarce na serwerze próbnym API: równe karty serwerów, metryki jako lista faktów, alarmy z rozwijaniem
// Scenariusze Pulpitu, strony serwera, spisu obszarów i panelu szczegółów w prawdziwej przeglądarce na serwerze próbnym API: równe karty serwerów, metryki jako lista faktów, alarmy z rozwijaniem
// i panelem, obszary w pięciu grupach menu, spis obszarów z nazwami z menu, panel procesu na stronie usługi z „Otwórz jako stronę”, 400 px i axe-core. Selektory po atrybutach `data-*`.
// Uruchomienie: node dashboard-server-page.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenariusze.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const { dtKlikAkcje } = require("./data-table-helpers.cjs");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");
const { pomoce } = require("./config-helpers.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const KOD_BRAK_PRZEGLADARKI = 3;
const P = pomoce(katalog, port);
const { wynik, ustaw, pauza, otworz, zrzut, dostepnosc, bezNadmiaru } = P;
const S = "danaco-nexus";
const hash = (strona) => strona.evaluate(() => location.hash);
const przejdz = async (strona, adres) => {
  await strona.evaluate((a) => { location.hash = a; }, adres);
  await strona.waitForFunction((a) => location.hash === a && !document.querySelector("#widok").className.includes("wejscie-"), adres, { timeout: 8000 });
  await pauza(250);
};

/* ---------- Pulpit: równe karty serwerów i stron ---------- */
async function scenariuszKartPulpitu(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/");
  const karty = strona.locator(".tile-lista-serwerow > .tile");
  const wymiary = await karty.evaluateAll((k) => k.map((x) => { const r = x.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; }));
  wynik("pulpit: dwie karty serwerów i kafelek stron w jednej siatce", wymiary.length === 3, JSON.stringify(wymiary));
  wynik("pulpit: karty mają równą szerokość i wysokość", new Set(wymiary.map((w) => w[0])).size === 1 && new Set(wymiary.map((w) => w[1])).size === 1, JSON.stringify(wymiary));
  const naKartach = await strona.locator(".tile-serwera .tile-mierniki").evaluateAll((m) => m.map((x) => x.scrollWidth <= x.clientWidth + 1));
  wynik("pulpit: mierniki na kartach nie nachodzą na siebie", naKartach.length === 2 && naKartach.every(Boolean), JSON.stringify(naKartach));
  const nakladanie = await strona.locator(".tile-serwera .tile-mini-miernik-gora").evaluateAll((g) => g.map((x) => { const a = x.children[0].getBoundingClientRect(); const b = x.children[1].getBoundingClientRect(); return a.right <= b.left + 1; }));
  wynik("pulpit: nazwa miernika i wartość mieszczą się obok siebie", nakladanie.every(Boolean), JSON.stringify(nakladanie));
  await zrzut(strona, "c3c-pulpit-1366");
  wynik("pulpit: nadtytuł to nazwa zakładki „Pulpit”", (await strona.locator('[data-klucz="kicker"]').first().textContent()).trim() === "Pulpit");
  wynik("pulpit: licznik „Do zatwierdzenia” jest odnośnikiem do Centrum napraw albo go nie ma", (await strona.locator('[data-akcja="do-zatwierdzenia"]').count()) <= 1);
  wynik("pulpit: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Strona serwera: metryki, alarmy, obszary w grupach ---------- */
async function scenariuszStronySerwera(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, `#/serwer/${S}?more=all`);
  const metryki = strona.locator('[data-section="metryki-serwera"] [data-fact]');
  wynik("serwer: metryki jako lista faktów (procesor, pamięć, swap, dysk)", (await metryki.count()) === 4 && (await metryki.evaluateAll((m) => m.map((x) => x.getAttribute("data-fact")))).join() === "procesor,pamiec,swap,dysk");
  wynik("serwer: metryka prowadzi do swojego obszaru", (await strona.locator(`[data-section="metryki-serwera"] a[href="#/serwer/${S}/processor"]`).count()) === 1);
  const grupy = await strona.locator("[data-tile-group] [data-group]").evaluateAll((g) => g.map((x) => x.getAttribute("data-group")));
  wynik("serwer: nadtytuł to nazwa zakładki „Serwery”", (await strona.locator('[data-klucz="kicker"]').first().textContent()).trim() === "Serwery");
  wynik("serwer: obszary w pięciu grupach jak w menu (Sprzęt, System, Łączność, Bezpieczeństwo, Utrzymanie)", grupy.join() === "hardware,system,connectivity,security,maintenance", grupy.join());
  const naglowki = (await strona.locator("[data-tile-group] .tile-group-heading").allInnerTexts()).map((t) => t.trim());
  wynik("serwer: nagłówki grup po polsku", naglowki.join("|") === "Sprzęt|System|Łączność|Bezpieczeństwo|Utrzymanie", naglowki.join("|"));
  wynik("serwer: kafelek „Naprawy” (Centrum napraw) w Utrzymaniu, bez osobnego kafelka scalonej strony", (await strona.locator('[data-group="maintenance"] [data-tile="centrum-napraw"]').count()) === 1
    && (await strona.locator('[data-tile="naprawy"]').count()) === 0 && /Naprawy/.test(await strona.locator('[data-tile="centrum-napraw"]').innerText()));
  const wysokosci = await strona.locator('[data-group="system"] [data-tile]').evaluateAll((t) => new Set(t.map((x) => Math.round(x.getBoundingClientRect().height))).size);
  wynik("serwer: kafelki w grupie mają równą wysokość", wysokosci === 1, String(wysokosci));

  const wiersze = strona.locator('[data-table="serwer-alarmy"] tr.data-table-row');
  wynik("serwer: alarmy w tabeli, pięć na pierwszej porcji i „Pokaż kolejne”", (await wiersze.count()) === 5 && (await strona.locator('[data-section="alarmy-serwera"] [data-akcja="list-more"]').count()) === 1);
  await strona.locator('[data-table="serwer-alarmy"] [data-akcja="table-toggle"]').first().click();
  await strona.locator('[data-table="serwer-alarmy"] tr.data-table-detail').waitFor({ timeout: 5000 });
  wynik("serwer: wiersz alarmu rozwija „Co zrobić” w miejscu (stan w adresie ?row=)", /Co zrobić/.test(await strona.locator('[data-table="serwer-alarmy"] tr.data-table-detail').innerText()) && /row=/.test(await hash(strona)));
  await dtKlikAkcje(wiersze.first().locator('[data-akcja="table-action"]'));
  const panel = strona.locator("[data-detail-panel]");
  await panel.waitFor({ timeout: 8000 });
  wynik("serwer: „Szczegóły” otwiera panel alarmu z „Otwórz jako stronę”", /panel=/.test(await hash(strona)) && /#\/serwer\/danaco-nexus\/alarmy\//.test(await panel.locator('[data-akcja="panel-page"]').getAttribute("href")));
  await zrzut(strona, "c3c-serwer-panel-1366");
  await strona.keyboard.press("Escape");
  await panel.waitFor({ state: "detached", timeout: 3000 });
  await zrzut(strona, "c3c-serwer-1366");
  await dostepnosc(strona, "serwer 1366");
  wynik("serwer: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Spis obszarów w grupach menu ---------- */
async function scenariuszSpisuObszarow(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, `#/serwer/${S}/services`);
  const grupy = await strona.locator("#lista-obszarow [data-grupa]").evaluateAll((g) => g.map((x) => x.getAttribute("data-grupa")));
  wynik("spis obszarów: pięć grup jak w menu", grupy.join() === "hardware,system,connectivity,security,maintenance", grupy.join());
  wynik("spis obszarów: pozycja ma nazwę z menu („Naprawy” zamiast „Centrum napraw”), bez osobnej strony scalonej", /^Naprawy/.test((await strona.locator('a.obszary-link[data-obszar="centrum-napraw"]').innerText()).trim()) && (await strona.locator('a.obszary-link[data-obszar="naprawy"]').count()) === 0);
  wynik("spis obszarów: bieżący obszar oznaczony w liście", (await strona.locator('a.obszary-link[aria-current="page"]').evaluateAll((a) => a.map((x) => x.getAttribute("data-obszar")))).join() === "uslugi");
  const pigulki = await strona.locator(".areas-pigulka").evaluateAll((p) => p.map((x) => { const r = x.getBoundingClientRect(); const n = x.querySelector(".obszary-pigulka-nazwa"); return [Math.round(r.height), n.scrollWidth <= n.clientWidth + 1]; }));
  wynik("spis obszarów: wybór serwera — równe kafelki, nazwy w jednym wierszu bez ucinania", pigulki.length === 2 && new Set(pigulki.map((p) => p[0])).size === 1 && pigulki.every((p) => p[1]), JSON.stringify(pigulki));
  await zrzut(strona, "c3c-obszar-uslugi-1366");
  await przejdz(strona, `#/serwer/${S}/naprawy`);
  wynik("spis obszarów: strona scalona (Naprawy) podświetla pozycję Naprawy", (await strona.locator('a.obszary-link[aria-current="page"]').evaluateAll((a) => a.map((x) => x.getAttribute("data-obszar")))).join() === "centrum-napraw");
  await przejdz(strona, `#/serwer/${S}/services`);
  for (const [obszar, nadtytul] of [["uslugi", "Serwery"], ["alarmy", "Utrzymanie"], ["kosz", "Pliki"], ["dzienniki", "Utrzymanie"], ["zapora", "Serwery"], ["naprawy", "Utrzymanie"]]) {
    await przejdz(strona, `#/serwer/${S}/${obszar}`);
    const naglowki = await strona.locator("#lista-obszarow [data-grupa] .obszary-grupa-tytul").evaluateAll((p) => p.map((x) => x.textContent.trim()));
    wynik(`spis obszarów ${obszar}: te same pięć nagłówków grup`, naglowki.join() === "Sprzęt,System,Łączność,Bezpieczeństwo,Utrzymanie", naglowki.join());
    wynik(`spis obszarów ${obszar}: nadtytuł to nazwa zakładki (${nadtytul})`, (await strona.locator('[data-klucz="kicker"]').first().textContent()).trim() === nadtytul);
  }
  await przejdz(strona, `#/serwer/${S}/services`);
  await dostepnosc(strona, "obszar 1366");
  wynik("spis obszarów: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();

  const telefon = await otworz(przegladarka, `#/serwer/${S}/services`, { szerokosc: 400, wysokosc: 800 });
  const lista = telefon.strona.locator("#lista-obszarow");
  const ukryta = await lista.isHidden();
  await telefon.strona.locator(".areas-rozwin").click();
  wynik("spis obszarów 400 px: lista rozwija się przyciskiem, grupy w jednej kolumnie bez przewijania w poziomie", ukryta && (await lista.isVisible()) && (await bezNadmiaru(telefon.strona)));
  await zrzut(telefon.strona, "c3c-obszar-uslugi-400");
  await dostepnosc(telefon.strona, "obszar 400");
  await telefon.kontekst.close();
}

/* ---------- Panel procesu na stronie usługi ---------- */
async function scenariuszPanelu(przegladarka) {
  await ustaw();
  const adres = `#/serwer/${S}/services/danaco-nexus-api.service`;
  const { kontekst, strona, bledy } = await otworz(przegladarka, adres);
  await strona.locator('[data-section="fakty"]').waitFor({ timeout: 15000 });
  wynik("szczegóły usługi: „W skrócie” jako lista faktów", (await strona.locator('[data-section="fakty"] [data-fact]').count()) >= 4);
  const otwieracz = strona.locator("a[data-panel-opener]").first();
  await otwieracz.waitFor({ timeout: 8000 });
  await otwieracz.click();
  const panel = strona.locator("[data-detail-panel]");
  await panel.waitFor({ timeout: 8000 });
  wynik("szczegóły usługi: wiersz procesu otwiera panel (?panel=) obok strony", /panel=100-1100/.test(await hash(strona)) && /nexus-api/.test(await panel.innerText()));
  const stronaProcesu = await panel.locator('[data-akcja="panel-page"]').getAttribute("href");
  wynik("szczegóły usługi: „Otwórz jako stronę” prowadzi na adres szczegółów procesu", stronaProcesu === `#/serwer/${S}/processes/100-1100`, String(stronaProcesu));
  await zrzut(strona, "c3c-usluga-panel-1366");
  await panel.locator('[data-akcja="panel-page"]').click();
  await strona.waitForFunction((a) => location.hash === a, `#/serwer/${S}/processes/100-1100`, { timeout: 8000 });
  await przejdz(strona, `#/serwer/${S}/processes/7002-8002`);
  await strona.locator('[data-section="fakty"] [data-fact="PID"]').waitFor({ timeout: 15000 });
  wynik("szczegóły procesu: strona pod niezmienionym adresem z faktami (proces z listy procesów)", (await strona.locator('[data-section="fakty"] [data-fact="PID"]').count()) === 1);
  wynik("szczegóły: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- 400 px i axe-core: Pulpit, serwer, szczegóły ---------- */
async function scenariuszTelefonu(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/", { szerokosc: 400, wysokosc: 800 });
  for (const [nazwa, adres, czekaj] of [["pulpit", "#/", '[data-section="uwaga-pulpit"]'], ["serwer", `#/serwer/${S}`, '[data-section="obszary-serwera"]'],
    ["usluga", `#/serwer/${S}/services/danaco-nexus-api.service`, '[data-section="fakty"]'], ["alarm", `#/serwer/${S}/alarmy/${encodeURIComponent("usluga:danaco-zapis-kontrola.service:ostrzezenie")}`, '[data-section="fakty"]']]) {
    await przejdz(strona, adres);
    await strona.locator(czekaj).waitFor({ timeout: 15000 });
    wynik(`400 px: ${nazwa} bez przewijania w poziomie`, await bezNadmiaru(strona));
    await zrzut(strona, `c3c-${nazwa}-400`);
    await dostepnosc(strona, `${nazwa} 400 px`);
  }
  wynik("400 px: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszDostepnosciPulpitu(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/");
  await strona.locator('[data-section="uwaga-pulpit"]').waitFor({ timeout: 10000 });
  await dostepnosc(strona, "pulpit 1366");
  await strona.locator('[data-table="uwaga-krytyczne"] [data-akcja="table-select-all"]').check();
  await dostepnosc(strona, "pulpit 1366 z zaznaczeniem");
  await strona.locator('[data-table="uwaga-krytyczne"] [data-akcja="table-clear-selection"]').click();
  await dtKlikAkcje(strona.locator('[data-table="uwaga-krytyczne"] [data-akcja="table-action"]').first());
  await strona.locator("[data-detail-panel]").waitFor({ timeout: 8000 });
  await dostepnosc(strona, "pulpit 1366 z panelem");
  wynik("dostępność Pulpitu: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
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
    const wszystkie = { scenariuszKartPulpitu, scenariuszStronySerwera, scenariuszSpisuObszarow, scenariuszPanelu, scenariuszTelefonu, scenariuszDostepnosciPulpitu };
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
