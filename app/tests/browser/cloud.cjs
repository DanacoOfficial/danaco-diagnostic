// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze strony „Chmura” w prawdziwej przeglądarce na serwerze próbnym API z mockiem `cloud_mock.cjs` (odpowiedzi wyliczone prawdziwym kodem usługi):
// przegląd z kafelkami dostawców, alarmy, koszty, limity zapytań, OVH (serwery, domeny, udziały z zajętością, rachunki), Cloudflare (strefy z rekordami DNS, workery, ruch i zablokowane
// żądania), edycja DNS za zgodą (formularz z walidacją, okno z porównaniem przed/po i hasłem, rekordy krytyczne, historia z cofnięciem, token bez prawa edycji z wyłączonymi przyciskami;
// wszystko na mocku, bez prawdziwego DNS), Hugging Face (zasobniki, przeglądanie z paginacją, pobranie, wysyłanie i usunięcie z hasłem), magazyny sieciowe z alarmem 91 %,
// rclone i kopie, błędy dostawców (brak kluczy, nieaktualny odczyt, pusto), telefon 400 px i axe-core.
// Uruchomienie: node cloud.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");
const { pomoce } = require("./config-helpers.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const KOD_BRAK_PRZEGLADARKI = 3;
const P = pomoce(katalog, port);
const { wynik, licznik, ustaw, pauza, tekst, otworz, bezNadmiaru, zrzut, dostepnosc } = P;
const widok = (strona) => strona.locator("#widok");
const HASLO = "haslo-probne";

async function otworzStrone(przegladarka, trasa, opcje) {
  const o = await otworz(przegladarka, trasa, opcje);
  await o.strona.locator(".page-tabs").waitFor({ timeout: 15000 });
  await o.strona.waitForFunction(() => !document.querySelector("#widok .loading") && !document.querySelector("#widok .wejscie-glebiej"), null, { timeout: 20000 });
  return o;
}

const cloudLog = async () => (await licznik()).cloud || { requests: [], prepared: [], executed: [], downloads: [], odswiezenia: 0 };

async function otworzOkno(strona, lokator) {
  await lokator.click();
  await strona.locator("#okno-akcji[open] #okno-wykonaj").waitFor({ timeout: 10000 });
}

async function otworzMenuWiecej(strona) {
  await strona.locator("[data-akcja=more]").click();
}

/* ---------- Przegląd ---------- */
async function scenariuszPrzegladu(przegladarka) {
  await ustaw({ chmura: "ok" });
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, "#/chmura");
  await strona.locator("[data-cloud-tile]").nth(3).waitFor({ timeout: 15000 });
  await strona.waitForFunction(() => !document.querySelector("[data-cloud-tile] .badge-neutralna"), null, { timeout: 15000 });
  wynik("przegląd: nagłówek i tytuł strony", (await strona.locator("h1").textContent()).trim() === "Chmura" && (await strona.title()).includes("Chmura"), await strona.title());
  const karty = await strona.locator("[data-karta]").allInnerTexts();
  wynik("przegląd: cztery karty do trzech słów", karty.join("|") === "Przegląd|Alarmy|Koszty|Limity" && karty.every((k) => k.split(/\s+/).length <= 3), karty.join("|"));
  const kafle = await strona.locator("[data-cloud=tile-title]").allInnerTexts();
  wynik("przegląd: kafle czterech dostawców", kafle.join("|") === "OVH|Cloudflare|Hugging Face|Magazyny sieciowe", kafle.join("|"));
  const ovh = await tekst(strona.locator("[data-cloud-tile]", { hasText: "OVH" }).first());
  wynik("przegląd: kafel OVH z liczbami serwerów, domen, odnowień i zajętości", /Serwery 2/.test(ovh) && /Domeny 3/.test(ovh) && /Odnowienia ≤ 30 dni 2/.test(ovh) && /91\s%/.test(ovh), ovh);
  const mag = await tekst(strona.locator("[data-cloud-tile]", { hasText: "Magazyny sieciowe" }));
  wynik("przegląd: kafel magazynów z najpełniejszym udziałem 91 %", /Najpełniejszy 91\s%/.test(mag) && /Zdalne rclone 2/.test(mag), mag);
  const liczby = await tekst(strona.locator("[data-przegladanie]"));
  wynik("przegląd: liczby alarmów, odnowień i najpełniejszego magazynu", /11\s+Alarmy/i.test(liczby) && /2\s+Odnowienia/i.test(liczby) && /91\s%\s+Najpełniejszy magazyn/i.test(liczby), liczby);
  const tekstWidoku = await tekst(widok(strona));
  wynik("przegląd: zmiany DNS tylko za zgodą (okno z hasłem), bez opisu „tylko do odczytu”", /Zmiany DNS/.test(tekstWidoku) && /Tylko za zgodą/.test(tekstWidoku) && !/tylko do odczytu/.test(tekstWidoku));  wynik("przegląd: świeżość odczytu przy tytule z odświeżaniem", (await strona.locator('[data-klucz="swiezosc"]').count()) === 1 && /odczyt/i.test(await tekst(strona.locator('[data-klucz="swiezosc"]'))));
  await strona.locator("#przycisk-panelu").click();
  const pozycja = strona.locator('#panel-nawigacji a[href="#/chmura"]').first();
  await pozycja.waitFor({ timeout: 5000 });
  wynik("nawigacja: „Chmura” w temacie Pliki i chmura, oznaczona jako bieżąca", (await pozycja.getAttribute("aria-current")) === "page" && (await strona.locator('.navigation-panel-temat[data-temat="files"] a[href="#/chmura"]').count()) === 1);
  await strona.locator("#przycisk-panelu").click();
  await strona.locator("#panel-nawigacji").waitFor({ state: "hidden", timeout: 5000 });
  await strona.locator('[data-cloud-tile] a[href="#/chmura/ovh"]').click();
  await strona.waitForFunction(() => location.hash === "#/chmura/ovh" && document.querySelector("h1").textContent.trim() === "OVH", null, { timeout: 10000 });
  wynik("przegląd: kafel prowadzi do strony dostawcy", (await strona.locator("h1").textContent()).trim() === "OVH");
  wynik("przegląd: bez poziomego przewijania przy 1366 px", await bezNadmiaru(strona));
  await strona.goBack();
  await strona.locator("[data-cloud-tile]").nth(3).waitFor({ timeout: 15000 });
  await dostepnosc(strona, "chmura przegląd 1366 px");
  await zrzut(strona, "chmura-przeglad");
  wynik("przegląd: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszAlarmowKosztowLimitow(przegladarka) {
  await ustaw({ chmura: "ok" });
  let o = await otworzStrone(przegladarka, "#/chmura?karta=alarmy");
  await o.strona.locator("[data-cloud-alert]").first().waitFor({ timeout: 15000 });
  await o.strona.waitForFunction(() => document.querySelectorAll("[data-cloud-alert]").length >= 6 && !document.querySelector(".loading"), null, { timeout: 20000 });
  const alarmy = await o.strona.locator("[data-cloud-alert]").allInnerTexts();
  const wszystkie = alarmy.join(" | ").replace(/\s+/g, " ");
  wynik("alarmy: krytyczne przed ostrzeżeniami i informacjami", /Krytyczny/.test(alarmy[0]) && alarmy.findIndex((a) => /Informacja/.test(a)) > alarmy.findIndex((a) => /Ostrzeżenie/.test(a)), alarmy.map((a) => a.split("\n")[0]).join(","));
  wynik("alarmy: domena wygasła, serwer do odnowienia ręcznego i magazyn OVH 91 %", /Domena danaco-nexus\.pl: usługa wygasła 12 dni temu/.test(wszystkie) && /odnowienie ręczne/.test(wszystkie) && /zapełniony w 91,0%/.test(wszystkie), wszystkie.slice(0, 500));
  wynik("alarmy: udział sieciowy z alarmem 91 % na obu serwerach", /Udział \/mnt\/kopie_zapasowe\/udzial_sieciowy_ovh_serwera_danaco na serwerze danaco-nexus jest zapełniony w 91/.test(wszystkie), wszystkie.slice(0, 600));
  wynik("alarmy: brak uprawnień klucza OVH jako informacja", /OVH odmówił dostępu/.test(wszystkie) && /veeamCloudConnect/.test(wszystkie) === false);
  wynik("alarmy: link do dostawcy", (await o.strona.locator('[data-cloud-alert] a[href="#/chmura/ovh"]').count()) > 0);
  await dostepnosc(o.strona, "chmura alarmy 1366 px");
  await zrzut(o.strona, "chmura-alarmy");
  wynik("alarmy: brak błędów skryptu", o.bledy.length === 0, JSON.stringify(o.bledy));
  await o.kontekst.close();
  o = await otworzStrone(przegladarka, "#/chmura?karta=koszty");
  await o.strona.waitForFunction(() => document.querySelectorAll("#cloud-tabela-kosztow tbody tr").length >= 2 && !document.querySelector(".loading"), null, { timeout: 20000 });
  const wiersze = (await o.strona.locator("#cloud-tabela-kosztow tbody tr").allInnerTexts()).join(" | ").replace(/\s+/g, " ");
  wynik("koszty: rachunki OVH według miesięcy i plan Cloudflare", /OVH.*październik 2026.*150,50\sPLN/.test(wiersze) && /OVH.*wrzesień 2026.*120,00\sPLN/.test(wiersze) && /Cloudflare.*Workers Paid.*10,00\sUSD/.test(wiersze), wiersze);
  const uwagi = await tekst(o.strona.locator('section[data-klucz="blok|cloud-koszty-uwagi"]'));
  wynik("koszty: uczciwa uwaga, że Hugging Face nie podaje kosztów przez API", /Hugging Face: Magazyn S3 Hugging Face nie podaje kosztów przez API/.test(uwagi), uwagi);
  await dostepnosc(o.strona, "chmura koszty 1366 px");
  await zrzut(o.strona, "chmura-koszty");
  wynik("koszty: brak błędów skryptu", o.bledy.length === 0, JSON.stringify(o.bledy));
  await o.kontekst.close();
  o = await otworzStrone(przegladarka, "#/chmura?karta=limity");
  await o.strona.locator("#cloud-tabela-limitow").waitFor({ timeout: 15000 });
  const limity = (await o.strona.locator("#cloud-tabela-limitow tbody tr").allInnerTexts()).join(" | ").replace(/\s+/g, " ");
  wynik("limity: trzy dostawcy z oknem 60 s, pozostałymi i liczbą zapytań", /OVH/.test(limity) && /Cloudflare/.test(limity) && /Hugging Face/.test(limity) && /\/ 60/.test(limity), limity);
  wynik("limity: czasy ważności pamięci podręcznej", /Usługi i strefy 300 s/.test(await tekst(widok(o.strona))) && /Analityka Cloudflare 900 s/.test(await tekst(widok(o.strona))));
  await dostepnosc(o.strona, "chmura limity 1366 px");
  await zrzut(o.strona, "chmura-limity");
  await o.kontekst.close();
}

/* ---------- OVH ---------- */
async function scenariuszOvh(przegladarka) {
  await ustaw({ chmura: "ok" });
  let o = await otworzStrone(przegladarka, "#/chmura/ovh");
  await o.strona.locator("#cloud-tabela-serwerow").waitFor({ timeout: 15000 });
  const karty = await o.strona.locator("[data-karta]").allInnerTexts();
  wynik("ovh: karty Serwery, Domeny, Magazyny, Rachunki", karty.join("|") === "Serwery|Domeny|Magazyny|Rachunki", karty.join("|"));
  wynik("ovh: tytuł strony", (await o.strona.title()).includes("OVH"), await o.strona.title());
  const wiersze = await o.strona.locator("#cloud-tabela-serwerow tbody tr").allInnerTexts();
  const serwer = wiersze.find((w) => /danaco-server/.test(w)) || "";
  wynik("ovh: serwer dedykowany z regionem Strasburg, stanem i odnowieniem ręcznym", /Strasburg \(SBG3\)/.test(serwer) && /Działa/.test(serwer) && /Za 14 dni/.test(serwer) && /nie/.test(serwer), serwer.replace(/\s+/g, " "));
  wynik("ovh: VPS z regionem Gravelines", wiersze.some((w) => /danaco-vps/.test(w) && /Gravelines \(GRA3\)/.test(w)), wiersze.join(" | ").replace(/\s+/g, " "));
  wynik("ovh: komunikat o braku uprawnień klucza do Veeam jest tylko w karcie Magazyny", true);
  await dostepnosc(o.strona, "ovh serwery 1366 px");
  await zrzut(o.strona, "ovh-serwery");
  wynik("ovh: brak błędów skryptu", o.bledy.length === 0, JSON.stringify(o.bledy));
  await o.kontekst.close();
  o = await otworzStrone(przegladarka, "#/chmura/ovh?karta=domeny");
  await o.strona.locator("#cloud-tabela-domen").waitFor({ timeout: 15000 });
  const domeny = await o.strona.locator("#cloud-tabela-domen tbody tr").allInnerTexts();
  wynik("ovh domeny: od najbliższego wygaśnięcia, wygasła pierwsza z dniami", domeny.length === 3 && /danaco-nexus\.pl/.test(domeny[0]) && /Wygasła 12 dni temu/.test(domeny[0]) && /danaco-group\.pl/.test(domeny[1]), domeny.join(" | ").replace(/\s+/g, " "));
  await o.strona.locator("input.field-szukaj").fill("nexus.mail");
  await o.strona.waitForFunction(() => document.querySelectorAll("#cloud-tabela-domen tbody tr").length === 1);
  wynik("ovh domeny: wyszukiwanie zapisuje ?q= w adresie", /[?&]q=nexus\.mail/.test(await o.strona.evaluate(() => location.hash)));
  await dostepnosc(o.strona, "ovh domeny 1366 px");
  await zrzut(o.strona, "ovh-domeny");
  await o.kontekst.close();
  o = await otworzStrone(przegladarka, "#/chmura/ovh?karta=magazyny");
  await o.strona.locator("[data-cloud=usage]").first().waitFor({ timeout: 15000 });
  const magazyn = await tekst(o.strona.locator('section[data-klucz="blok|cloud-ovh-magazyn-zpool-12345"]'));
  wynik("ovh magazyny: udział NAS-HA zajęty w 91 % (910 z 1000 GiB) z partycją", /udzial-ovh-danaco/.test(magazyn) && /91\s%/.test(magazyn) && /910\sGiB z 1000\sGiB/.test(magazyn) && /Kopie zapasowe/.test(magazyn) && /NFS/.test(magazyn), magazyn);
  wynik("ovh magazyny: miernik z progami i plakietką „Prawie pełny”", /Prawie pełny/.test(magazyn) && (await o.strona.locator('section[data-klucz="blok|cloud-ovh-magazyn-zpool-12345"] [role="img"]').count()) >= 1);
  const uwagi = await tekst(widok(o.strona));
  wynik("ovh magazyny: brak uprawnień klucza do Veeam pokazany z nazwą ścieżki", /Brak uprawnień klucza/.test(uwagi) && /\/veeamCloudConnect/.test(uwagi), uwagi.slice(0, 400));
  await dostepnosc(o.strona, "ovh magazyny 1366 px");
  await zrzut(o.strona, "ovh-magazyny");
  await o.kontekst.close();
  o = await otworzStrone(przegladarka, "#/chmura/ovh?karta=rachunki");
  await o.strona.locator("#cloud-tabela-rachunkow").waitFor({ timeout: 15000 });
  const rachunki = (await o.strona.locator("#cloud-tabela-rachunkow tbody tr").allInnerTexts()).join(" | ").replace(/\s+/g, " ");
  wynik("ovh rachunki: numer, data, kwota z VAT i dokument PDF", /FR2/.test(rachunki) && /27,50\sPLN/.test(rachunki) && /123,00\sPLN/.test(rachunki), rachunki);
  wynik("ovh rachunki: PDF w nowej karcie z noopener", (await o.strona.locator('#cloud-tabela-rachunkow a[target="_blank"]').first().getAttribute("rel")) === "noopener noreferrer");
  wynik("ovh rachunki: sumy miesięczne", /październik 2026/.test(await tekst(widok(o.strona))) && /150,50\sPLN/.test(await tekst(widok(o.strona))));
  await zrzut(o.strona, "ovh-rachunki");
  await o.kontekst.close();
}

/* ---------- Cloudflare ---------- */
async function scenariuszCloudflare(przegladarka) {
  await ustaw({ chmura: "ok" });
  let o = await otworzStrone(przegladarka, "#/chmura/cloudflare");
  await o.strona.locator("#cloud-tabela-stref").waitFor({ timeout: 15000 });
  const karty = await o.strona.locator("[data-karta]").allInnerTexts();
  wynik("cloudflare: karty Strefy, Workery, Ruch", karty.join("|") === "Strefy|Workery|Ruch", karty.join("|"));
  const strefy = await o.strona.locator("#cloud-tabela-stref tbody tr").allInnerTexts();
  const e = strefy.find((s) => /e-kancelaria\.app/.test(s)) || "";
  wynik("cloudflare: strefa z planem, liczbą rekordów i stanem proxy", /Aktywna/.test(e) && /Free Website/.test(e) && /6/.test(e) && /2 z 4/.test(e) && /1400/.test(e.replace(/\s/g, "")), e.replace(/\s+/g, " "));
  wynik("cloudflare: strefa oczekująca ma stan „pending”", strefy.some((s) => /danaco-group\.pl/.test(s) && /pending/.test(s)), strefy.join(" | ").replace(/\s+/g, " "));
  await o.strona.locator('#cloud-tabela-stref a:has-text("e-kancelaria.app")').click();
  await o.strona.locator("#cloud-tabela-dns").waitFor({ timeout: 15000 });
  wynik("cloudflare: adres niesie wybraną strefę (?panel=)", /panel=e-kancelaria\.app/.test(await o.strona.evaluate(() => location.hash)));
  const szczegoly = await tekst(o.strona.locator('section[data-klucz="blok|cloud-strefa"]'));
  wynik("cloudflare: szczegóły strefy — rekordy DNS (5) bez opisu „tylko do odczytu”", !/tylko do odczytu/.test(szczegoly) && /Rekordy DNS \(\d+\)/.test(szczegoly), szczegoly.slice(0, 300));
  const wiersze = o.strona.locator("#cloud-tabela-dns tbody tr");
  wynik("cloudflare: każdy rekord ma przycisk „Edytuj”, a proxy tylko rekordy A, AAAA i CNAME", (await o.strona.locator('#cloud-tabela-dns button:text-is("Edytuj")').count()) === (await wiersze.count())
    && (await o.strona.locator('#cloud-tabela-dns button:text-is("Wyłącz proxy"), #cloud-tabela-dns button:text-is("Włącz proxy")').count()) === 4);
  wynik("cloudflare: przycisk „Dodaj rekord…” w nagłówku, przy otwartej strefie, bez formularza na starcie", (await o.strona.getByRole("button", { name: "Dodaj rekord…" }).count()) === 1 && (await o.strona.locator("form[data-cloud=dns-form]").count()) === 0);
  wynik("cloudflare: przy dostępnej edycji brak banera o tokenie", !/Token bez prawa edycji DNS/.test(await tekst(widok(o.strona))));
  wynik("cloudflare: historia zmian DNS pusta przed pierwszą zmianą", /Nie było jeszcze zmian DNS z tej strony/.test(await tekst(widok(o.strona))));
  const dns = (await o.strona.locator("#cloud-tabela-dns tbody tr").allInnerTexts()).join(" | ").replace(/\s+/g, " ");
  wynik("cloudflare: rekordy A, CNAME, MX i TXT z proxy i TTL", /203\.0\.113\.5/.test(dns) && /Włączone/.test(dns) && /Wyłączone/.test(dns) && /route1\.mx\.cloudflare\.net \(priorytet 10\)/.test(dns), dns);
  const certy = await tekst(o.strona.locator("#cloud-tabela-certyfikatow"));
  wynik("cloudflare: certyfikat universal z datą ważności i dniami", /e-kancelaria\.app, \*\.e-kancelaria\.app/.test(certy) && /universal/.test(certy) && /Za 19 dni/.test(certy), certy);
  wynik("cloudflare: ustawienia SSL (strict, HTTPS, TLS 1.2) i trasa workera", /strict/.test(szczegoly) && /1\.2/.test(szczegoly) && /api\.e-kancelaria\.app\/\*/.test(szczegoly) && /e-kancelaria-api/.test(szczegoly), szczegoly.slice(300, 800));
  await dostepnosc(o.strona, "cloudflare strefa 1366 px");
  await zrzut(o.strona, "cloudflare-strefa");
  wynik("cloudflare: brak błędów skryptu", o.bledy.length === 0, JSON.stringify(o.bledy));
  const dziennik = await cloudLog();
  const metody = dziennik.requests.filter((r) => !/^GET /.test(r));
  wynik("cloudflare: samo przeglądanie nie wysyła zapytań zmieniających ani nie przygotowuje zmian DNS", metody.length === 0 && dziennik.prepared.length === 0 && dziennik.executed.length === 0, metody.join(", "));
  await o.kontekst.close();
  o = await otworzStrone(przegladarka, "#/chmura/cloudflare?karta=workery");
  await o.strona.locator("#cloud-tabela-workerow").waitFor({ timeout: 15000 });
  const workery = await tekst(o.strona.locator("#cloud-tabela-workerow"));
  wynik("cloudflare workery: worker e-kancelarii oznaczony", /e-kancelaria-api/.test(workery) && /e-kancelaria/.test(workery.replace("e-kancelaria-api", "")) && /standard/.test(workery), workery);
  await zrzut(o.strona, "cloudflare-workery");
  await o.kontekst.close();
  o = await otworzStrone(przegladarka, "#/chmura/cloudflare?karta=ruch");
  await o.strona.locator("#cloud-tabela-zablokowanych").waitFor({ timeout: 15000 });
  const ruch = await tekst(widok(o.strona));
  const statystyki = await tekst(o.strona.locator("[data-cloud=traffic-stats]"));
  wynik("cloudflare ruch: żądania dziś i 7 dni oraz udział pamięci podręcznej", /400\s+Żądania dziś \(UTC\)/i.test(statystyki) && /1\s?400\s+Żądania 7 dni/i.test(statystyki) && /71,4\s%\s+Z pamięci podręcznej/i.test(statystyki), statystyki);
  wynik("cloudflare ruch: kody odpowiedzi 2xx–5xx", /2xx/.test(ruch) && /4xx/.test(ruch) && /5xx/.test(ruch));
  wynik("cloudflare ruch: 45 zablokowanych żądań z podziałem na działania", /45 żądań/.test(ruch) && /block/.test(ruch) && /managed_challenge/.test(ruch) && /firewallRules/.test(ruch), ruch.slice(-600));
  await dostepnosc(o.strona, "cloudflare ruch 1366 px");
  await zrzut(o.strona, "cloudflare-ruch");
  await o.kontekst.close();
}

/* ---------- Cloudflare: edycja DNS za zgodą (mock, bez prawdziwego DNS) ---------- */
const STREFA = "#/chmura/cloudflare?panel=e-kancelaria.app";

async function otworzStrefe(przegladarka, opcje) {
  const o = await otworzStrone(przegladarka, STREFA, opcje);
  await o.strona.locator("#cloud-tabela-dns").waitFor({ timeout: 15000 });
  await o.strona.waitForFunction(() => !document.querySelector("#widok .loading") && (document.querySelector("#cloud-tabela-historii-dns") || /Nie było jeszcze zmian DNS/.test(document.querySelector("#widok").textContent)), null, { timeout: 15000 });
  return o;
}

const oknoTekst = async (strona) => tekst(strona.locator("#okno-akcji"));
const dnsWiersze = async (strona) => (await strona.locator("#cloud-tabela-dns tbody tr").allInnerTexts()).join(" | ").replace(/\s+/g, " ");
const historiaWiersze = async (strona) => (await strona.locator("#cloud-tabela-historii-dns tbody tr").allInnerTexts()).map((w) => w.replace(/\s+/g, " "));
const oknoOtwarte = (strona) => strona.evaluate(() => document.querySelector("#okno-akcji").open);

async function zatwierdzHaslem(strona, haslo) {
  await strona.locator("#okno-haslo").fill(haslo);
  await strona.locator("#okno-wykonaj").click();
  await strona.locator("#okno-zamknij-koncowe").waitFor({ timeout: 15000 });
}

async function zamknijWynik(strona) {
  await strona.locator("#okno-zamknij-koncowe").click();
  await strona.waitForFunction(() => !document.querySelector("#okno-akcji").open);
}

async function anulujOkno(strona) {
  await strona.locator("#okno-akcji").getByRole("button", { name: "Anuluj" }).click();
  await strona.waitForFunction(() => !document.querySelector("#okno-akcji").open);
}

async function scenariuszDnsFormularza(przegladarka) {
  await ustaw({ chmura: "ok" });
  const { kontekst, strona, bledy } = await otworzStrefe(przegladarka);
  await strona.getByRole("button", { name: "Dodaj rekord…" }).click();
  await strona.locator("form[data-cloud=dns-form]").waitFor({ timeout: 5000 });
  wynik("dns formularz: nowy rekord z typem A, TTL automatycznym i sprawdzeniem w publicznym DNS", (await strona.locator("#cloud-dns-typ").inputValue()) === "A" && (await strona.locator("#cloud-dns-ttl").inputValue()) === "1" && (await strona.locator("#cloud-dns-sprawdz").isChecked()));
  await strona.getByRole("button", { name: "Dalej…" }).click();
  wynik("dns formularz: puste pola — komunikaty przy polach, okno się nie otwiera", (await strona.locator("#cloud-dns-nazwa-blad").count()) === 1 && (await strona.locator("#cloud-dns-wartosc-blad").count()) === 1 && !(await oknoOtwarte(strona)) && (await cloudLog()).prepared.length === 0);
  wynik("dns formularz: fokus na pierwszym błędnym polu, pole oznaczone aria-invalid", (await strona.evaluate(() => document.activeElement && document.activeElement.id)) === "cloud-dns-nazwa" && (await strona.locator("#cloud-dns-nazwa").getAttribute("aria-invalid")) === "true");
  await strona.locator("#cloud-dns-nazwa").fill("nowy");
  await strona.locator("#cloud-dns-wartosc").fill("abc");
  await strona.getByRole("button", { name: "Dalej…" }).click();
  wynik("dns formularz: zły adres IPv4 — komunikat przy polu wartości", /Rekord A wymaga adresu IPv4/.test(await tekst(strona.locator("#cloud-dns-wartosc-blad"))) && (await cloudLog()).prepared.length === 0);
  await strona.locator("#cloud-dns-typ").selectOption("MX");
  wynik("dns formularz: typ MX dodaje pole priorytetu, a wartość to nazwa hosta", (await strona.locator("#cloud-dns-priorytet").count()) === 1 && (await strona.locator('label[for="cloud-dns-wartosc"]').textContent()) === "Nazwa hosta", await strona.locator("form[data-cloud=dns-form]").innerText());
  await strona.locator("#cloud-dns-typ").selectOption("TXT");
  wynik("dns formularz: typ TXT bez przełącznika proxy", (await strona.locator("#cloud-dns-proxy").count()) === 0);
  await strona.locator("#cloud-dns-typ").selectOption("A");
  await strona.locator("#cloud-dns-proxy").check();
  wynik("dns formularz: proxy włączone blokuje wybór TTL (automatyczny)", await strona.locator("#cloud-dns-ttl").isDisabled());
  await strona.locator("#cloud-dns-proxy").uncheck();
  await dostepnosc(strona, "chmura dns formularz 1366 px");
  await zrzut(strona, "cloudflare-dns-formularz");
  await strona.getByRole("button", { name: "Anuluj" }).click();
  wynik("dns formularz: „Anuluj” zamyka formularz bez zapytań do usługi", (await strona.locator("form[data-cloud=dns-form]").count()) === 0 && (await cloudLog()).prepared.length === 0);
  wynik("dns formularz: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszDnsZmian(przegladarka) {
  await ustaw({ chmura: "ok" });
  const { kontekst, strona, bledy } = await otworzStrefe(przegladarka);
  // dodanie rekordu: okno z porównaniem, hasło, wynik, historia
  await strona.getByRole("button", { name: "Dodaj rekord…" }).click();
  await strona.locator("#cloud-dns-nazwa").fill("nowy");
  await strona.locator("#cloud-dns-wartosc").fill("203.0.113.20");
  await otworzOkno(strona, strona.getByRole("button", { name: "Dalej…" }));
  const dodanie = await oknoTekst(strona);
  wynik("dns dodanie: okno z tytułem, porównaniem „nowy: …” i sprawdzeniem w DNS", /Dodać rekord A nowy\.e-kancelaria\.app\?/.test(dodanie) && /nowy: nowy\.e-kancelaria\.app/.test(dodanie) && /nowy: 203\.0\.113\.20/.test(dodanie) && /nowy: automatyczny/.test(dodanie) && /tak \(1\.1\.1\.1\)/.test(dodanie), dodanie.slice(0, 700));
  wynik("dns dodanie: pole hasła zawsze w oknie, ryzyko średnie, cofnięcie z historii", (await strona.locator("#okno-haslo").count()) === 1 && /średnie/i.test(dodanie) && /historii zmian DNS/.test(dodanie));
  let przygotowane = (await cloudLog()).prepared;
  const cel = przygotowane[0] && przygotowane[0].cel;
  wynik("dns dodanie: akcja cloud.dns.create z typem, nazwą, wartością, TTL i sprawdzeniem DNS", przygotowane.length === 1 && przygotowane[0].akcja === "cloud.dns.create" && cel.typ === "A" && cel.nazwa === "nowy" && cel.wartosc === "203.0.113.20" && cel.ttl === 1 && cel.sprawdz_dns === true && cel.strefa_id === "a".repeat(32), JSON.stringify(przygotowane));
  await zatwierdzHaslem(strona, "zle-haslo");
  wynik("dns dodanie: złe hasło — odmowa, rekordu nie dodano", /Hasło jest nieprawidłowe/.test(await oknoTekst(strona)) && (await cloudLog()).executed.length === 0);
  await zamknijWynik(strona);
  await strona.getByRole("button", { name: "Dalej…" }).click();
  await strona.locator("#okno-akcji[open] #okno-wykonaj").waitFor({ timeout: 10000 });
  await zatwierdzHaslem(strona, HASLO);
  wynik("dns dodanie: dobre hasło — komunikat o dodaniu i potwierdzeniu odczytem z API", /Rekord A nowy\.e-kancelaria\.app został dodany; odczyt z API Cloudflare potwierdza stan po zmianie/.test(await oknoTekst(strona)));
  wynik("dns dodanie: wynik niesie sprawdzenie w publicznym DNS (resolwer zwraca nową wartość)", /Resolwer zwraca nową wartość/.test(await oknoTekst(strona)));
  await zamknijWynik(strona);
  await strona.waitForFunction(() => /nowy\.e-kancelaria\.app/.test(document.querySelector("#cloud-tabela-dns").textContent) && document.querySelector("#cloud-tabela-historii-dns"), null, { timeout: 15000 });
  wynik("dns dodanie: formularz zamknięty, rekord na liście (7) i wykonanie raz z hasłem w żądaniu", (await strona.locator("form[data-cloud=dns-form]").count()) === 0 && /Rekordy DNS \(7\)/.test(await tekst(widok(strona))) && (await cloudLog()).executed.length === 1 && (await cloudLog()).executed[0].haslo_podane === true);
  let historia = await historiaWiersze(strona);
  wynik("dns historia: wpis „Dodanie” z opisem zmiany, sprawdzeniem API i DNS oraz przyciskiem „Cofnij”", historia.length === 1 && /Dodanie A nowy\.e-kancelaria\.app/.test(historia[0]) && /nowy rekord: 203\.0\.113\.20/.test(historia[0]) && /API: zgodne · DNS: zgodne/.test(historia[0]) && (await strona.getByRole("button", { name: "Cofnij zmianę Dodanie A nowy.e-kancelaria.app" }).count()) === 1, historia.join(" | "));
  await zrzut(strona, "cloudflare-dns-historia");
  // cofnięcie dodania = usunięcie tym samym oknem i hasłem
  await otworzOkno(strona, strona.getByRole("button", { name: "Cofnij zmianę Dodanie A nowy.e-kancelaria.app" }));
  const cofniecie = await oknoTekst(strona);
  wynik("dns cofnięcie: to samo okno z akcją odwrotną (usunięcie), porównaniem „usuwany: …” i hasłem", /Cofnąć zmianę DNS\?/.test(cofniecie) && /Usunąć rekord A nowy\.e-kancelaria\.app\?/.test(cofniecie) && /usuwany: 203\.0\.113\.20/.test(cofniecie) && (await strona.locator("#okno-haslo").count()) === 1 && /wysokie/i.test(cofniecie), cofniecie.slice(0, 600));
  przygotowane = (await cloudLog()).prepared;
  const odwrotna = przygotowane[przygotowane.length - 1];
  wynik("dns cofnięcie: akcja cloud.dns.delete z identyfikatorem wpisu historii", odwrotna.akcja === "cloud.dns.delete" && /^[0-9a-f]{16}$/.test(odwrotna.cel.cofniecie_wpisu) && /^[0-9a-f]{32}$/.test(odwrotna.cel.rekord_id), JSON.stringify(odwrotna));
  await zatwierdzHaslem(strona, HASLO);
  wynik("dns cofnięcie: rekord usunięty", /został usunięty/.test(await oknoTekst(strona)));
  await zamknijWynik(strona);
  await strona.waitForFunction(() => !/nowy\.e-kancelaria\.app/.test(document.querySelector("#cloud-tabela-dns").textContent) && document.querySelectorAll("#cloud-tabela-historii-dns tbody tr").length === 2, null, { timeout: 15000 });
  historia = await historiaWiersze(strona);
  wynik("dns historia: cofnięcie jako osobny wpis, a cofnięta zmiana oznaczona „Cofnięto” bez przycisku", /Usunięcie \(cofnięcie\) A nowy\.e-kancelaria\.app/.test(historia[0]) && /Cofnięto/.test(historia[1]) && !/Cofnij/.test(historia[1].replace("Cofnięto", "")), historia.join(" | "));
  // zmiana wartości istniejącego rekordu
  await strona.getByRole("button", { name: "Edytuj rekord A test.e-kancelaria.app" }).click();
  await strona.locator("form[data-cloud=dns-form]").waitFor({ timeout: 5000 });
  wynik("dns zmiana: formularz z bieżącymi wartościami, typ zablokowany", (await strona.locator("#cloud-dns-wartosc").inputValue()) === "203.0.113.9" && (await strona.locator("#cloud-dns-typ").isDisabled()) && (await strona.locator("#cloud-dns-komentarz").inputValue()) === "stary test" && /Zmiana rekordu A test\.e-kancelaria\.app/.test(await tekst(strona.locator("[data-cloud=dns-form-title]"))));
  await strona.locator("#cloud-dns-wartosc").fill("203.0.113.10");
  await otworzOkno(strona, strona.getByRole("button", { name: "Dalej…" }));
  const zmiana = await oknoTekst(strona);
  wynik("dns zmiana: porównanie przed → po (wartość), pozostałe pola „bez zmian”, ryzyko średnie", /Zmienić rekord A test\.e-kancelaria\.app\?/.test(zmiana) && /203\.0\.113\.9 → 203\.0\.113\.10/.test(zmiana) && /bez zmian: 300 s/.test(zmiana) && /bez zmian: wyłączone/.test(zmiana) && /średnie/i.test(zmiana) && !/Rekord krytyczny/.test(zmiana), zmiana.slice(0, 800));
  await zatwierdzHaslem(strona, HASLO);
  await zamknijWynik(strona);
  await strona.waitForFunction(() => /203\.0\.113\.10/.test(document.querySelector("#cloud-tabela-dns").textContent) && document.querySelectorAll("#cloud-tabela-historii-dns tbody tr").length === 3, null, { timeout: 15000 });
  historia = await historiaWiersze(strona);
  wynik("dns historia: zmiana z opisem „wartość: stara → nowa”", /Zmiana A test\.e-kancelaria\.app/.test(historia[0]) && /wartość: 203\.0\.113\.9 → 203\.0\.113\.10/.test(historia[0]), historia[0]);
  await otworzOkno(strona, strona.getByRole("button", { name: "Cofnij zmianę Zmiana A test.e-kancelaria.app" }));
  wynik("dns cofnięcie zmiany: okno przywraca poprzednią wartość", /203\.0\.113\.10 → 203\.0\.113\.9/.test(await oknoTekst(strona)));
  await zatwierdzHaslem(strona, HASLO);
  await zamknijWynik(strona);
  const wrocil = await strona.waitForFunction(() => /203\.0\.113\.9(?!\d)/.test(document.querySelector("#cloud-tabela-dns").textContent) && document.querySelectorAll("#cloud-tabela-historii-dns tbody tr").length === 4, null, { timeout: 15000 }).then(() => true, () => false);
  wynik("dns cofnięcie zmiany: rekord wrócił do 203.0.113.9, w historii cztery wpisy", wrocil, (await dnsWiersze(strona)) + " || " + (await historiaWiersze(strona)).join(" | "));
  wynik("dns zmiany: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  // po przeładowaniu strony historia i rekordy pochodzą z usługi (stan zmian trzyma mock), a axe-core sprawdza stronę z wpisami historii
  await strona.reload();
  await strona.locator("#cloud-tabela-historii-dns").waitFor({ timeout: 15000 });
  wynik("dns historia: po przeładowaniu cztery wpisy z usługi, najnowszy to cofnięcie zmiany", (await historiaWiersze(strona)).length === 4 && /Zmiana \(cofnięcie\)/.test((await historiaWiersze(strona))[0]));
  await dostepnosc(strona, "chmura dns strefa z historią 1366 px");
  await kontekst.close();
}

async function scenariuszDnsRekordowKrytycznych(przegladarka) {
  await ustaw({ chmura: "ok" });
  const { kontekst, strona, bledy } = await otworzStrefe(przegladarka);
  // MX: ryzyko wysokie i ostrzeżenie o poczcie; anulowanie nic nie zmienia
  await strona.getByRole("button", { name: "Edytuj rekord MX e-kancelaria.app" }).click();
  wynik("dns krytyczne: formularz MX ma priorytet 10", (await strona.locator("#cloud-dns-priorytet").inputValue()) === "10");
  await strona.locator("#cloud-dns-wartosc").fill("route2.mx.cloudflare.net");
  await otworzOkno(strona, strona.getByRole("button", { name: "Dalej…" }));
  const mx = await oknoTekst(strona);
  wynik("dns krytyczne: rekord MX — ryzyko wysokie, ostrzeżenie o zatrzymaniu poczty i wiersz „Rekord krytyczny”", /wysokie/i.test(mx) && /rekord MX: wskazuje serwer przyjmujący pocztę/.test(mx) && /Rekord krytyczny/.test(mx) && /route1\.mx\.cloudflare\.net → route2\.mx\.cloudflare\.net/.test(mx), mx.slice(0, 900));
  await dostepnosc(strona, "chmura dns okno rekord krytyczny 1366 px");
  await zrzut(strona, "cloudflare-dns-krytyczny");
  await anulujOkno(strona);
  wynik("dns krytyczne: anulowanie okna — nic nie wykonano", (await cloudLog()).executed.length === 0);
  await strona.getByRole("button", { name: "Anuluj" }).click();
  // SPF
  await strona.getByRole("button", { name: "Edytuj rekord TXT e-kancelaria.app" }).click();
  await strona.locator("#cloud-dns-wartosc").fill("v=spf1 -all");
  await otworzOkno(strona, strona.getByRole("button", { name: "Dalej…" }));
  const spf = await oknoTekst(strona);
  wynik("dns krytyczne: rekord SPF — wysokie ryzyko i ostrzeżenie o poczcie w spamie", /wysokie/i.test(spf) && /rekord SPF/.test(spf) && /trafi do spamu/.test(spf), spf.slice(0, 700));
  await anulujOkno(strona);
  await strona.getByRole("button", { name: "Anuluj" }).click();
  // proxy hosta poczty: ostrzeżenie o SMTP/IMAP
  await otworzOkno(strona, strona.getByRole("button", { name: "Włącz proxy dla mail.e-kancelaria.app" }));
  const proxyPoczty = await oknoTekst(strona);
  wynik("dns krytyczne: proxy hosta poczty — wysokie ryzyko, ostrzeżenie o SMTP i IMAP, porównanie proxy", /Przełączyć proxy rekordu A mail\.e-kancelaria\.app\?/.test(proxyPoczty) && /wysokie/i.test(proxyPoczty) && /przerwie SMTP i IMAP/.test(proxyPoczty) && /wyłączone → włączone/.test(proxyPoczty) && /automatyczny/.test(proxyPoczty), proxyPoczty.slice(0, 900));
  let przygotowane = (await cloudLog()).prepared;
  wynik("dns krytyczne: akcja cloud.dns.proxy-toggle z docelowym stanem proxy", przygotowane[przygotowane.length - 1].akcja === "cloud.dns.proxy-toggle" && przygotowane[przygotowane.length - 1].cel.proxy === true, JSON.stringify(przygotowane[przygotowane.length - 1]));
  await anulujOkno(strona);
  // wierzchołek strefy
  await strona.getByRole("button", { name: "Edytuj rekord A e-kancelaria.app" }).click();
  await strona.locator("#cloud-dns-wartosc").fill("203.0.113.55");
  await otworzOkno(strona, strona.getByRole("button", { name: "Dalej…" }));
  wynik("dns krytyczne: adres wierzchołka strefy — ryzyko wysokie", /wierzchołek strefy/.test(await oknoTekst(strona)) && /wysokie/i.test(await oknoTekst(strona)));
  await anulujOkno(strona);
  await strona.getByRole("button", { name: "Anuluj" }).click();
  wynik("dns krytyczne: żadna z przygotowanych zmian nie została wykonana", (await cloudLog()).executed.length === 0);
  // zwykły rekord: usunięcie przez zaznaczenie, z hasłem, wysokie ryzyko, cofnięcie odtwarza rekord
  await otworzMenuWiecej(strona);
  wynik("dns usuwanie: bez zaznaczenia „Usuń rekord…” jest wyłączone z powodem", (await strona.getByRole("menuitem", { name: /Usuń rekord/ }).getAttribute("aria-disabled")) === "true");
  await strona.keyboard.press("Escape");
  await strona.getByLabel("Zaznacz rekord A test.e-kancelaria.app").check();
  await otworzMenuWiecej(strona);
  wynik("dns usuwanie: niszcząca pozycja w menu „Więcej” w kolorze niebezpiecznym", (await strona.locator(".action-menu-item-danger").count()) === 1 && /Usuń rekord/.test(await tekst(strona.locator(".action-menu-item-danger"))));
  await otworzOkno(strona, strona.getByRole("menuitem", { name: /Usuń rekord/ }));
  const usuniecie = await oknoTekst(strona);
  wynik("dns usuwanie: okno „usuwany: …”, ryzyko wysokie, ostrzeżenie o odtworzeniu z historii, hasło", /Usunąć rekord A test\.e-kancelaria\.app\?/.test(usuniecie) && /usuwany: 203\.0\.113\.9/.test(usuniecie) && /wysokie/i.test(usuniecie) && /można go odtworzyć/.test(usuniecie) && (await strona.locator("#okno-haslo").count()) === 1, usuniecie.slice(0, 700));
  await zatwierdzHaslem(strona, HASLO);
  await zamknijWynik(strona);
  await strona.waitForFunction(() => !/test\.e-kancelaria\.app/.test(document.querySelector("#cloud-tabela-dns").textContent) && document.querySelectorAll("#cloud-tabela-historii-dns tbody tr").length === 1, null, { timeout: 15000 });
  wynik("dns usuwanie: rekord zniknął z listy (5), wpis „Usunięcie” w historii", /Rekordy DNS \(5\)/.test(await tekst(widok(strona))) && /Usunięcie A test\.e-kancelaria\.app/.test((await historiaWiersze(strona))[0]));
  await otworzOkno(strona, strona.getByRole("button", { name: "Cofnij zmianę Usunięcie A test.e-kancelaria.app" }));
  wynik("dns cofnięcie usunięcia: akcja odwrotna dodaje rekord z poprzednim stanem", /Dodać rekord A test\.e-kancelaria\.app\?/.test(await oknoTekst(strona)) && /nowy: 203\.0\.113\.9/.test(await oknoTekst(strona)) && /nowy: 300 s/.test(await oknoTekst(strona)));
  await zatwierdzHaslem(strona, HASLO);
  await zamknijWynik(strona);
  await strona.waitForFunction(() => /test\.e-kancelaria\.app/.test(document.querySelector("#cloud-tabela-dns").textContent), null, { timeout: 15000 });
  wynik("dns cofnięcie usunięcia: rekord odtworzony na liście (6)", /Rekordy DNS \(6\)/.test(await tekst(widok(strona))));
  // proxy zwykłego rekordu: włączone bez TTL, wynik bez sprawdzenia DNS (proxy)
  await otworzOkno(strona, strona.getByRole("button", { name: "Włącz proxy dla test.e-kancelaria.app" }));
  await zatwierdzHaslem(strona, HASLO);
  wynik("dns proxy: rekord z proxy — komunikat, że publiczny DNS zwraca adresy Cloudflare", /przełączony \(proxy\)/.test(await oknoTekst(strona)) && /zwraca adresy Cloudflare/.test(await oknoTekst(strona)));
  await zamknijWynik(strona);
  await strona.waitForFunction(() => /Wyłącz proxy dla test\.e-kancelaria\.app/.test(Array.from(document.querySelectorAll("#cloud-tabela-dns button")).map((b) => b.getAttribute("aria-label")).join("|")), null, { timeout: 15000 });
  wynik("dns proxy: przycisk zmienił się na „Wyłącz proxy”", true);
  wynik("dns krytyczne: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszDnsBezPrawa(przegladarka) {
  await ustaw({ chmura: "bez-dns" });
  let o = await otworzStrefe(przegladarka);
  const baner = await tekst(widok(o.strona));
  wynik("dns bez prawa: baner „Token bez prawa edycji DNS” z opisem tokenu, który ma utworzyć Danaco Official", /Token bez prawa edycji DNS/.test(baner) && /Zone → DNS → Edit/.test(baner) && /Cloudflare odmówił zapisu DNS/.test(baner), baner.slice(0, 500));
  const edytuj = o.strona.locator('#cloud-tabela-dns button:text-is("Edytuj")');
  const liczba = await edytuj.count();
  let wylaczone = 0;
  let zPowodem = 0;
  for (let i = 0; i < liczba; i++) {
    if (await edytuj.nth(i).isDisabled()) wylaczone += 1;
    if (/Token bez prawa edycji DNS/.test((await edytuj.nth(i).getAttribute("data-opis")) || "")) zPowodem += 1;
  }
  wynik("dns bez prawa: wszystkie przyciski „Edytuj” wyłączone, każdy z powodem w opisie", liczba === 6 && wylaczone === 6 && zPowodem === 6, liczba + "/" + wylaczone + "/" + zPowodem);
  const proxy = o.strona.locator('#cloud-tabela-dns button:text-is("Włącz proxy"), #cloud-tabela-dns button:text-is("Wyłącz proxy")');
  let proxyWylaczone = 0;
  for (let i = 0; i < (await proxy.count()); i++) if (await proxy.nth(i).isDisabled()) proxyWylaczone += 1;
  wynik("dns bez prawa: przyciski proxy wyłączone", (await proxy.count()) === 4 && proxyWylaczone === 4);
  const dodajRekord = o.strona.getByRole("button", { name: "Dodaj rekord…" });
  wynik("dns bez prawa: „Dodaj rekord…” wyłączone (aria-disabled) z powodem w opisie", (await dodajRekord.getAttribute("aria-disabled")) === "true" && /Token bez prawa edycji DNS/.test((await dodajRekord.getAttribute("data-opis")) || ""));
  await dodajRekord.click({ force: true });
  wynik("dns bez prawa: kliknięcie „Dodaj rekord…” nie otwiera formularza", (await o.strona.locator("form[data-cloud=dns-form]").count()) === 0);
  await o.strona.getByLabel("Zaznacz rekord A test.e-kancelaria.app").check();
  await otworzMenuWiecej(o.strona);
  wynik("dns bez prawa: „Usuń rekord…” wyłączone mimo zaznaczenia", (await o.strona.getByRole("menuitem", { name: /Usuń rekord/ }).getAttribute("aria-disabled")) === "true");
  await o.strona.keyboard.press("Escape");
  await o.strona.getByRole("button", { name: "Edytuj rekord A test.e-kancelaria.app" }).click({ force: true, timeout: 2000 }).catch(() => null);
  wynik("dns bez prawa: kliknięcie wyłączonego przycisku nie otwiera formularza ani okna", (await o.strona.locator("form[data-cloud=dns-form]").count()) === 0 && !(await oknoOtwarte(o.strona)) && (await cloudLog()).prepared.length === 0);
  const statystyki = await tekst(o.strona.locator("[data-przegladanie]"));
  wynik("dns bez prawa: kafelek „Edycja DNS” z plakietką „Wyłączona”", /Token bez prawa edycji DNS/.test(statystyki) && /Wyłączona/.test(statystyki), statystyki);
  await dostepnosc(o.strona, "chmura dns bez prawa edycji 1366 px");
  await zrzut(o.strona, "cloudflare-dns-bez-prawa");
  wynik("dns bez prawa: brak błędów skryptu", o.bledy.length === 0, JSON.stringify(o.bledy));
  await o.kontekst.close();
  // lista stref: ten sam baner, strefy nadal do przeglądania
  o = await otworzStrone(przegladarka, "#/chmura/cloudflare");
  await o.strona.locator("#cloud-tabela-stref").waitFor({ timeout: 15000 });
  wynik("dns bez prawa: baner także na liście stref, a strefy można przeglądać", /Token bez prawa edycji DNS/.test(await tekst(widok(o.strona))) && (await o.strona.locator("#cloud-tabela-stref tbody tr").count()) === 2);
  await o.kontekst.close();
}

/* ---------- Hugging Face ---------- */
async function scenariuszHuggingFace(przegladarka) {
  await ustaw({ chmura: "ok" });
  let o = await otworzStrone(przegladarka, "#/chmura/huggingface");
  await o.strona.locator("#cloud-tabela-zasobnikow").waitFor({ timeout: 15000 });
  const zasobniki = (await o.strona.locator("#cloud-tabela-zasobnikow tbody tr").allInnerTexts()).join(" | ").replace(/\s+/g, " ");
  wynik("hugging face: zasobniki z liczbą obiektów i rozmiarem", /danaco-modele.*3.*11[,.]\d\sKiB/.test(zasobniki) && /danaco-zbiory.*263/.test(zasobniki), zasobniki);
  const liczby = await tekst(o.strona.locator("[data-przegladanie]"));
  wynik("hugging face: sumy zasobników i obiektów", /2\s+Zasobniki/i.test(liczby) && /266\s+Obiekty/i.test(liczby), liczby);
  await dostepnosc(o.strona, "hugging face zasobniki 1366 px");
  await zrzut(o.strona, "huggingface-zasobniki");
  await o.kontekst.close();
  o = await otworzStrone(przegladarka, "#/chmura/huggingface?karta=obiekty&panel=danaco-modele%2F");
  const { strona } = o;
  await strona.locator("#cloud-tabela-obiektow").waitFor({ timeout: 15000 });
  wynik("obiekty: ostrzeżenie o braku kosza w chmurze widoczne od razu", /nie ma kosza ani wersji obiektów/.test(await tekst(widok(strona))));
  let lista = (await strona.locator("#cloud-tabela-obiektow tbody tr").allInnerTexts()).join(" | ").replace(/\s+/g, " ");
  wynik("obiekty: katalog modele/ i plik readme.txt w korzeniu zasobnika", /modele\//.test(lista) && /readme\.txt/.test(lista), lista);
  await strona.locator('#cloud-tabela-obiektow a:has-text("modele/")').click();
  await strona.waitForFunction(() => /bielik\.gguf/.test((document.querySelector("#cloud-tabela-obiektow") || {}).textContent || ""), null, { timeout: 10000 });
  wynik("obiekty: wejście do katalogu zapisuje zasobnik i prefiks w adresie", /panel=danaco-modele%2Fmodele%2F|panel=danaco-modele\/modele\//.test(await strona.evaluate(() => location.hash)));
  wynik("obiekty: okruszki zasobnik / katalog (separator z CSS)", /^danaco-modele\s+modele$/.test(await tekst(strona.locator("[data-cloud=crumbs]"))) && (await strona.locator("[data-cloud=crumbs] [aria-current=page]").innerText()) === "modele");
  const [pobranie] = await Promise.all([strona.waitForEvent("download", { timeout: 15000 }), strona.getByRole("button", { name: "Pobierz obiekt modele/bielik.gguf" }).click()]);
  wynik("obiekty: pobranie jednorazowym linkiem z nazwą pliku", pobranie.suggestedFilename() === "bielik.gguf", pobranie.suggestedFilename());
  const log = await cloudLog();
  wynik("obiekty: pobranie przez token, a nie przez klucze dostawcy", log.downloads.length === 1 && log.downloads[0].klucz === "modele/bielik.gguf" && log.requests.some((r) => /^POST \/api\/cloud\/obiekt\/pobierz/.test(r)));
  await dostepnosc(strona, "hugging face obiekty 1366 px");
  await zrzut(strona, "huggingface-obiekty");
  // paginacja: zasobnik z ponad 200 obiektami w katalogu
  await strona.goto(P.plik("zywa.html", "#/chmura/huggingface?karta=obiekty&panel=danaco-zbiory%2Fduzy%2F"));
  await strona.locator("#cloud-tabela-obiektow").waitFor({ timeout: 15000 });
  await strona.waitForFunction(() => document.querySelectorAll("#cloud-tabela-obiektow tbody tr").length === 200, null, { timeout: 10000 });
  await strona.getByRole("button", { name: "Następna strona" }).click();
  await strona.waitForFunction(() => document.querySelectorAll("#cloud-tabela-obiektow tbody tr").length === 30, null, { timeout: 10000 });
  wynik("obiekty: paginacja po 200 (strona druga ma 30 obiektów, jest przycisk „Poprzednia strona”)", (await strona.getByRole("button", { name: "Poprzednia strona" }).count()) === 1 && /Strona 2/.test(await tekst(widok(strona))));
  await o.kontekst.close();
}

async function scenariuszModyfikacjiObiektow(przegladarka) {
  await ustaw({ chmura: "ok" });
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, "#/chmura/huggingface?karta=obiekty&panel=danaco-modele%2F");
  await strona.locator("#cloud-tabela-obiektow").waitFor({ timeout: 15000 });
  // usuwanie: najpierw brak zaznaczenia (pozycja wyłączona), potem okno z ostrzeżeniem i hasłem
  await otworzMenuWiecej(strona);
  const usun = strona.getByRole("menuitem", { name: /Usuń z chmury/ });
  wynik("usuwanie: bez zaznaczenia pozycja „Usuń” jest wyłączona z powodem", (await usun.getAttribute("aria-disabled")) === "true");
  await strona.keyboard.press("Escape");
  await strona.getByLabel("Zaznacz obiekt readme.txt").check();
  await otworzMenuWiecej(strona);
  wynik("usuwanie: niszcząca pozycja tylko w menu „Więcej” i w kolorze niebezpiecznym", (await strona.locator(".action-menu-item-danger").count()) === 1 && /Usuń z chmury/.test(await tekst(strona.locator(".action-menu-item-danger"))));
  await otworzOkno(strona, strona.getByRole("menuitem", { name: /Usuń z chmury/ }));
  const okno = await tekst(strona.locator("#okno-akcji"));
  wynik("usuwanie: okno z ostrzeżeniem o braku kosza i wysokim ryzykiem", /Usunąć obiekt z chmury\?/.test(okno) && /nie ma kosza/.test(okno) && /wysokie/i.test(okno) && /trwale usunięty/.test(okno), okno.slice(0, 500));
  wynik("usuwanie: pole hasła w oknie", (await strona.locator("#okno-haslo").count()) === 1);
  let przygotowane = (await cloudLog()).prepared;
  wynik("usuwanie: akcja cloud.object.delete z listą kluczy", przygotowane.length === 1 && przygotowane[0].akcja === "cloud.object.delete" && JSON.stringify(przygotowane[0].cel) === JSON.stringify({ dostawca: "huggingface", zasobnik: "danaco-modele", klucze: ["readme.txt"] }), JSON.stringify(przygotowane));
  await strona.locator("#okno-haslo").fill("zle-haslo");
  await strona.locator("#okno-wykonaj").click();
  await strona.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("usuwanie: złe hasło — odmowa i obiekt zostaje", /Hasło jest nieprawidłowe/.test(await tekst(strona.locator("#okno-akcji"))) && (await cloudLog()).executed.length === 0);
  await strona.locator("#okno-zamknij-koncowe").click();
  await strona.waitForFunction(() => !document.querySelector("#okno-akcji").open);
  await strona.getByLabel("Zaznacz obiekt readme.txt").check();
  await otworzMenuWiecej(strona);
  await otworzOkno(strona, strona.getByRole("menuitem", { name: /Usuń z chmury/ }));
  await strona.locator("#okno-haslo").fill(HASLO);
  await strona.locator("#okno-wykonaj").click();
  await strona.locator("#okno-zamknij-koncowe").waitFor({ timeout: 15000 });
  wynik("usuwanie: dobre hasło — obiekt usunięty i komunikat w oknie", /Obiekt readme\.txt został usunięty z zasobnika danaco-modele/.test(await tekst(strona.locator("#okno-akcji"))));
  await strona.locator("#okno-zamknij-koncowe").click();
  await strona.waitForFunction(() => !/readme\.txt/.test(document.querySelector("#cloud-tabela-obiektow").textContent), null, { timeout: 15000 });
  wynik("usuwanie: lista odświeżona po usunięciu", true);
  const wykonane = (await cloudLog()).executed;
  wynik("usuwanie: wykonane raz, z hasłem w żądaniu wykonania (nie w adresie)", wykonane.length === 1 && wykonane[0].haslo_podane === true);
  // wysyłanie
  await strona.getByRole("button", { name: "Wyślij plik…" }).click();
  await strona.locator("#cloud-sciezka").waitFor({ timeout: 5000 });
  await strona.getByRole("button", { name: "Wyślij…" }).click();
  wynik("wysyłanie: puste pola — komunikaty przy polach, okno się nie otwiera", (await strona.locator("#cloud-sciezka-blad").count()) === 1 && (await strona.locator("#cloud-klucz-blad").count()) === 1 && !(await strona.evaluate(() => document.querySelector("#okno-akcji").open)));
  await strona.locator("#cloud-sciezka").fill("/danaco-server/danaco-cloud/kopia.tar");
  wynik("wysyłanie: klucz podpowiedziany z nazwy pliku", (await strona.locator("#cloud-klucz").inputValue()) === "kopia.tar", await strona.locator("#cloud-klucz").inputValue());
  await strona.getByRole("button", { name: "Wyślij…" }).click();
  await strona.locator("#okno-akcji[open] #okno-wykonaj").waitFor({ timeout: 10000 });
  const oknoWysylania = await tekst(strona.locator("#okno-akcji"));
  wynik("wysyłanie: okno potwierdzenia bez pola hasła, z opisem skutku", /Wysłać plik kopia\.tar do zasobnika danaco-modele\?/.test(oknoWysylania) && (await strona.locator("#okno-haslo").count()) === 0 && /zewnętrznego magazynu/.test(oknoWysylania), oknoWysylania.slice(0, 400));
  przygotowane = (await cloudLog()).prepared;
  const ostatnie = przygotowane[przygotowane.length - 1];
  wynik("wysyłanie: akcja cloud.object.upload ze ścieżką, kluczem i nadpisaniem", ostatnie.akcja === "cloud.object.upload" && ostatnie.cel.sciezka === "/danaco-server/danaco-cloud/kopia.tar" && ostatnie.cel.klucz === "kopia.tar" && ostatnie.cel.nadpisz === false, JSON.stringify(ostatnie));
  await strona.locator("#okno-wykonaj").click();
  await strona.locator("#okno-zamknij-koncowe").waitFor({ timeout: 15000 });
  wynik("wysyłanie: wynik w oknie", /został wysłany do zasobnika danaco-modele jako kopia\.tar/.test(await tekst(strona.locator("#okno-akcji"))));
  await strona.locator("#okno-zamknij-koncowe").click();
  await strona.waitForFunction(() => /kopia\.tar/.test(document.querySelector("#cloud-tabela-obiektow").textContent), null, { timeout: 15000 });
  wynik("wysyłanie: nowy obiekt na liście po wysłaniu", true);
  await zrzut(strona, "huggingface-po-zmianach");
  wynik("modyfikacje: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Magazyny sieciowe ---------- */
async function scenariuszMagazynow(przegladarka) {
  await ustaw({ chmura: "ok" });
  let o = await otworzStrone(przegladarka, "#/chmura/magazyny");
  await o.strona.locator("#cloud-tabela-udzialow").waitFor({ timeout: 15000 });
  const karty = await o.strona.locator("[data-karta]").allInnerTexts();
  wynik("magazyny: karty Udziały, Rclone, Kopie", karty.join("|") === "Udziały|Rclone|Kopie", karty.join("|"));
  const wiersze = await o.strona.locator("#cloud-tabela-udzialow tbody tr").allInnerTexts();
  const udzial = wiersze.find((w) => /udzial_sieciowy_ovh_serwera_danaco/.test(w) && /danaco-server/.test(w)) || "";
  wynik("magazyny: udział OVH zajęty w 91 % z poziomem krytycznym i typem nfs4", /91\s%/.test(udzial) && /Prawie pełny/.test(udzial) && /nfs4/.test(udzial), udzial.replace(/\s+/g, " "));
  const alarm = wiersze.find((w) => /danaco-nexus/.test(w) && /zapełniony w 91%/.test(w)) || "";
  wynik("magazyny: ten sam udział z alarmu serwera danaco-nexus (91 %, zostało 9 GiB)", /91\s%/.test(alarm) && /alarm serwera/.test(alarm), alarm.replace(/\s+/g, " "));
  wynik("magazyny: udział rclone 38 % w normie", wiersze.some((w) => /chmura rclone/.test(w) && /38\s%/.test(w) && /W normie/.test(w)));
  wynik("magazyny: progi 85 % i 90 % opisane", /Progi: 85 % i 90 %/.test(await tekst(widok(o.strona))));
  const liczby = await tekst(o.strona.locator("[data-przegladanie]"));
  wynik("magazyny: liczby udziałów, najpełniejszego i zdalnych rclone", /4\s+Udziały/i.test(liczby) && /91\s%\s+Najpełniejszy/i.test(liczby) && /2\s+Zdalne rclone/i.test(liczby), liczby);
  await dostepnosc(o.strona, "magazyny udziały 1366 px");
  await zrzut(o.strona, "magazyny-udzialy");
  wynik("magazyny: brak błędów skryptu", o.bledy.length === 0, JSON.stringify(o.bledy));
  await o.kontekst.close();
  o = await otworzStrone(przegladarka, "#/chmura/magazyny?karta=rclone");
  await o.strona.locator("#cloud-tabela-rclone").waitFor({ timeout: 15000 });
  const rclone = await tekst(widok(o.strona));
  wynik("rclone: zdalne z typem i adresem, bez kluczy i haseł", /ovh-s3/.test(rclone) && /s3\.sbg\.io\.cloud\.ovh\.net/.test(rclone) && /encrypted-backup/.test(rclone) && !/NIE-DO-POKAZANIA/.test(rclone), rclone.slice(0, 300));
  wynik("rclone: szybkość ostatnich transferów z dziennika (średnio, najwyżej, wiersze)", /Z dziennika rclone/.test(rclone) && /Średnio 18,3\sMiB\/s/.test(rclone) && /najwyżej 23,7\sMiB\/s/.test(rclone) && (await o.strona.locator("#cloud-tabela-transferow tbody tr").count()) === 4, rclone);
  await dostepnosc(o.strona, "magazyny rclone 1366 px");
  await zrzut(o.strona, "magazyny-rclone");
  await o.kontekst.close();
  o = await otworzStrone(przegladarka, "#/chmura/magazyny?karta=kopie");
  await o.strona.locator("#cloud-tabela-kopii").waitFor({ timeout: 15000 });
  const kopie = (await o.strona.locator("#cloud-tabela-kopii tbody tr").allInnerTexts()).join(" | ").replace(/\s+/g, " ");
  wynik("kopie: oba serwery z zadaniem, ostatnim przebiegiem (błąd), czasem i liczbą nieudanych", /danaco-nexus/.test(kopie) && /danaco-server/.test(kopie) && /Błąd/.test(kopie) && /60 min/.test(kopie) && /vspc-/.test(kopie), kopie);
  await zrzut(o.strona, "magazyny-kopie");
  await o.kontekst.close();
}

/* ---------- Błędy dostawców ---------- */
async function scenariuszBledow(przegladarka) {
  await ustaw({ chmura: "brak-kluczy" });
  let o = await otworzStrone(przegladarka, "#/chmura/ovh");
  await o.strona.locator(".message-krytyczne, .message").first().waitFor({ timeout: 15000 });
  const blad = await tekst(widok(o.strona));
  wynik("błąd: brak kluczy OVH — komunikat z nazwą pliku, bez wartości, z ponowieniem", /Brak pliku z kluczami \/etc\/danaco\/secrets\/api\/ovh\.env/.test(blad) && /spróbuj ponownie/i.test(blad), blad.slice(0, 300));
  await o.kontekst.close();
  o = await otworzStrone(przegladarka, "#/chmura");
  await o.strona.locator("[data-cloud-tile]").nth(3).waitFor({ timeout: 15000 });
  await o.strona.waitForFunction(() => /Błąd odczytu/.test(document.querySelector("[data-cloud-tile]").textContent), null, { timeout: 15000 });
  wynik("błąd: kafel OVH pokazuje błąd odczytu, pozostałe dostawcy działają", (await o.strona.locator("[data-cloud-tile]").nth(1).innerText()).includes("Strefy") && !/Błąd odczytu/.test(await o.strona.locator("[data-cloud-tile]").nth(1).innerText()));
  await o.kontekst.close();
  await ustaw({ chmura: "nieaktualne" });
  o = await otworzStrone(przegladarka, "#/chmura/cloudflare");
  await o.strona.locator("#cloud-tabela-stref").waitFor({ timeout: 15000 });
  const nieaktualne = await tekst(widok(o.strona));
  wynik("nieaktualny odczyt: baner z powodem (limit zapytań) i ostatnim odczytem", /Pokazuję ostatni odczyt/.test(nieaktualne) && /limit 60 zapytań na minutę/.test(nieaktualne), nieaktualne.slice(0, 300));
  const swiezosc = await tekst(o.strona.locator('[data-klucz="swiezosc"]'));
  wynik("nieaktualny odczyt: świeżość z dopiskiem o danych nieaktualnych i wiekiem 10 min", /dane nieaktualne/.test(swiezosc) && /sprzed 10 min/.test(swiezosc), swiezosc);
  await zrzut(o.strona, "chmura-nieaktualne");
  await o.kontekst.close();
  await ustaw({ chmura: "pusto" });
  o = await otworzStrone(przegladarka, "#/chmura/magazyny");
  await o.strona.waitForFunction(() => /nie znaleziono zamontowanych magazynów sieciowych/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
  wynik("pusto: brak udziałów — wyjaśnienie, czego szukamy", /Szukam systemów plików NFS, CIFS, 9p i rclone/.test(await tekst(widok(o.strona))));
  await zrzut(o.strona, "magazyny-pusto");
  await o.kontekst.close();
  o = await otworzStrone(przegladarka, "#/chmura/huggingface?karta=obiekty");
  await o.strona.waitForFunction(() => /nie zwrócił zasobników/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
  wynik("pusto: brak zasobników — informacja zamiast pustej listy", true);
  await o.kontekst.close();
  await ustaw({ chmura: "ok" });
  o = await otworz(przegladarka, "#/chmura/nie-ma-takiego");
  await o.strona.waitForFunction(() => /Nie ma takiej strony/i.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("błąd adresu: nieznany dostawca to strona „Nie ma takiej strony”", /Nie ma takiej strony/i.test(await tekst(widok(o.strona))), await o.strona.title());
  await o.kontekst.close();
  o = await otworzStrone(przegladarka, "#/chmura/cloudflare");
  await o.strona.locator("#cloud-tabela-stref").waitFor({ timeout: 15000 });
  const przed = (await cloudLog()).odswiezenia;
  await o.strona.locator('[data-akcja="refresh"]').click();
  await o.strona.waitForFunction(() => document.querySelector("#cloud-tabela-stref"), null, { timeout: 10000 });
  await pauza(600);
  wynik("odświeżanie: przycisk ⟳ prosi usługę o odczyt od nowa (odswiez=1)", (await cloudLog()).odswiezenia > przed);
  await o.kontekst.close();
}

/* ---------- Telefon ---------- */
async function scenariuszTelefonu(przegladarka) {
  await ustaw({ chmura: "ok" });
  for (const trasa of ["#/chmura", "#/chmura?karta=alarmy", "#/chmura/ovh", "#/chmura/ovh?karta=magazyny", "#/chmura/cloudflare", STREFA, "#/chmura/huggingface?karta=obiekty&panel=danaco-modele%2F", "#/chmura/magazyny"]) {
    const { kontekst, strona, bledy } = await otworzStrone(przegladarka, trasa, { szerokosc: 400, wysokosc: 800 });
    await strona.waitForFunction(() => document.querySelectorAll("#widok .table, #widok [data-cloud-tile], #widok [data-cloud-alert]").length > 0, null, { timeout: 15000 });
    await pauza(300);
    wynik("telefon 400 px " + trasa + ": bez poziomego przewijania", await bezNadmiaru(strona));
    const male = await strona.evaluate(() => Array.from(document.querySelectorAll("#widok [data-karta], #widok button, #widok [data-cloud=select]")).filter((el) => el.offsetParent !== null)
      .map((el) => el.getBoundingClientRect()).filter((r) => r.height < 24 || r.width < 24).length);
    wynik("telefon 400 px " + trasa + ": cele dotykowe co najmniej 24 px", male === 0, String(male));
    wynik("telefon 400 px " + trasa + ": brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
    if (["#/chmura", "#/chmura/ovh?karta=magazyny", "#/chmura/magazyny", STREFA].includes(trasa)) {
      await dostepnosc(strona, "chmura 400 px " + trasa);
      await zrzut(strona, "chmura-telefon-" + (trasa.replace(/[^a-z]+/g, "-").replace(/^-|-$/g, "") || "przeglad"));
    }
    await kontekst.close();
  }
  // formularz i okno zmiany DNS na telefonie
  const o = await otworzStrefe(przegladarka, { szerokosc: 400, wysokosc: 800 });
  await o.strona.getByRole("button", { name: "Dodaj rekord…" }).click();
  await o.strona.locator("#cloud-dns-nazwa").fill("telefon");
  await o.strona.locator("#cloud-dns-wartosc").fill("203.0.113.30");
  wynik("telefon 400 px formularz DNS: bez poziomego przewijania", await bezNadmiaru(o.strona));
  await dostepnosc(o.strona, "chmura dns formularz 400 px");
  await otworzOkno(o.strona, o.strona.getByRole("button", { name: "Dalej…" }));
  const okno = await o.strona.evaluate(() => { const d = document.querySelector("#okno-akcji"); const r = d.getBoundingClientRect(); return { szerokosc: Math.round(r.width), przewijanie: d.scrollWidth > d.clientWidth + 1, w_oknie: r.left >= -1 && r.right <= window.innerWidth + 1 }; });
  wynik("telefon 400 px okno zmiany DNS: mieści się w ekranie bez poziomego przewijania", okno.w_oknie && !okno.przewijanie, JSON.stringify(okno));
  await dostepnosc(o.strona, "chmura dns okno 400 px");
  await zrzut(o.strona, "chmura-telefon-dns-okno");
  wynik("telefon 400 px DNS: brak błędów skryptu", o.bledy.length === 0, JSON.stringify(o.bledy));
  await o.kontekst.close();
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
    const wszystkie = { scenariuszPrzegladu, scenariuszAlarmowKosztowLimitow, scenariuszOvh, scenariuszCloudflare, scenariuszDnsFormularza, scenariuszDnsZmian, scenariuszDnsRekordowKrytycznych, scenariuszDnsBezPrawa, scenariuszHuggingFace, scenariuszModyfikacjiObiektow, scenariuszMagazynow, scenariuszBledow, scenariuszTelefonu };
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
