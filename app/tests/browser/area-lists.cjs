// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze list obszarów serwera na wspólnych klockach widoków (etap C3a) w prawdziwej przeglądarce na serwerze próbnym API: Usługi, Kontenery, Procesy, Zadania,
// Scenariusze list obszarów serwera na wspólnych klockach widoków w prawdziwej przeglądarce na serwerze próbnym API: Usługi, Kontenery, Procesy, Zadania,
// Maszyny, Aktualizacje, Dyski, Pamięć, Procesor, Sieć, Sesje, Połączenia, Danaco Too, Automatyzacje, Agenci. Każdy obszar: podsumowanie w nagłówku, lista z filtrami
// (szukaj, chipy stanu, „N z M”, stan w adresie), tabela (problemy najpierw, sortowanie, zaznaczanie, wiersz rozwijany `?row=`), działania zbiorcze jednym oknem potwierdzenia,
// axe-core, 400 i 1366 px. Selektory po atrybutach `data-*` (`data-table`, `data-row`, `data-filter-list`, `data-filter`, `data-akcja`, `data-section`).
// Uruchomienie: node area-lists.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenariusze.cjs (3 = brak przeglądarki). Zrzuty: DANACO_ZRZUTY=<katalog>.
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");
const { dtKlikAkcje } = require("./data-table-helpers.cjs");
const { pomoce } = require("./config-helpers.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const KOD_BRAK_PRZEGLADARKI = 3;
const P = pomoce(katalog, port);
const { wynik, ustaw, pauza, tekst, otworz, zrzut, dostepnosc, bezNadmiaru, licznik, stub } = P;
const SERWER = "danaco-nexus";
const adres = (obszar, serwer) => "#/serwer/" + (serwer || SERWER) + "/" + obszar + "";

/* ---------- Pomoce wspólne ---------- */
const tabela = (strona, klucz) => strona.locator(`[data-table="${klucz}"]`);
const wiersze = (strona, klucz) => tabela(strona, klucz).locator("tbody tr[data-row]");
const idWierszy = (strona, klucz) => wiersze(strona, klucz).evaluateAll((el) => el.map((x) => x.getAttribute("data-row")));
const wiersz = (strona, klucz, id) => tabela(strona, klucz).locator(`tbody tr[data-row="${id}"]`);
const licznikListy = (strona, klucz) => strona.locator(`[data-filter-list="${klucz}"] [data-licznik]`).getAttribute("data-licznik");
const chip = (strona, klucz, wartosc) => strona.locator(`[data-filter-list="${klucz}"] [data-filter="${wartosc}"]`);
const hash = (strona) => strona.evaluate(() => location.hash);
const okno = (strona) => strona.locator("#okno-potwierdzenia");
const oknoNaprawy = (strona) => strona.locator("#okno-akcji");
const zrzutOkna = async (strona, nazwa) => {
  if (!process.env.DANACO_ZRZUTY) return;
  await strona.mouse.move(1, 1);
  await pauza(300);
  await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, nazwa + ".png"), fullPage: true });
};
const czekajNaWidok = (strona) => strona.waitForFunction(() => document.querySelector("#tytul-widoku") && !/wejscie-/.test(document.querySelector("#widok").className), null, { timeout: 10000 });
async function otworzObszar(przegladarka, obszar, opcje) {
  const o = await otworz(przegladarka, adres(obszar, opcje && opcje.serwer), opcje);
  await o.strona.locator("[data-table]").first().waitFor({ timeout: 20000 });
  await czekajNaWidok(o.strona);
  await pauza(200);
  return o;
}
async function przejdz(strona, trasa) {
  await strona.evaluate((t) => { location.hash = t; }, trasa);
  await czekajNaWidok(strona);
}
const sekcja = (strona, klucz) => strona.locator(`[data-section="${klucz}"]`);
const fakty = (strona, klucz) => sekcja(strona, klucz).locator("[data-fact]").evaluateAll((el) => el.map((x) => x.getAttribute("data-fact")));
const naglowkiKolumn = (strona, klucz) => tabela(strona, klucz).locator("thead th").allInnerTexts().then((l) => l.map((t) => t.trim()).filter(Boolean));
const przyciskiZbiorcze = (strona, klucz) => tabela(strona, klucz).locator('[data-zaznaczone] button[data-akcja^="bulk-"]').allInnerTexts().then((l) => l.map((t) => t.trim()));

/* ---------- Usługi ---------- */
const USLUGI = "uslugi-danaco-nexus";

async function scenariuszUslug(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworzObszar(przegladarka, "uslugi");
  const ids = await idWierszy(strona, USLUGI);
  wynik("usługi: lista na tabeli z filtrem i licznikiem „N z M”", ids.length > 0 && /^\d+\/\d+$/.test(await licznikListy(strona, USLUGI)), await licznikListy(strona, USLUGI));
  wynik("usługi: podsumowanie w nagłówku jako lista faktów (bez kafelków liczb)", (await fakty(strona, "uslugi-podsumowanie")).includes("blad") && (await strona.locator("#widok .statistics").count()) === 0);
  wynik("usługi: podsumowanie jest zwinięte, a podtytuł daje liczby", (await sekcja(strona, "uslugi-podsumowanie").getAttribute("data-zwinieta")) === "true" && /z błędem/.test(await sekcja(strona, "uslugi-podsumowanie").locator(".section-subtitle").innerText()));
  wynik("usługi: usługa z błędem jest pierwsza (domyślne sortowanie po stanie)", ids[0] === "danaco-zapis-kontrola.service", ids.slice(0, 4).join(", "));
  wynik("usługi: kolumny z priorytetem (Usługa, Stan, Ważność…) i kolumna Działania", (await naglowkiKolumn(strona, USLUGI)).slice(0, 2).join().toLowerCase() === "usługa,stan" && (await naglowkiKolumn(strona, USLUGI)).join().toLowerCase().includes("działania"), (await naglowkiKolumn(strona, USLUGI)).join("|"));
  await zrzutOkna(strona, "uslugi-1366");

  await chip(strona, USLUGI, "stan.Blad").click();
  await pauza(200);
  wynik("usługi: chip „Błąd” zawęża listę i zapisuje stan w adresie", (await idWierszy(strona, USLUGI)).join() === "danaco-zapis-kontrola.service" && /f=stan\.Blad/.test(await hash(strona)) && /^1\/\d+$/.test(await licznikListy(strona, USLUGI)), await hash(strona));
  await strona.locator(`[data-filter-list="${USLUGI}"] [data-akcja="list-clear"]`).first().click();
  await pauza(200);
  wynik("usługi: „Wyczyść” zdejmuje filtry i adres", !/f=/.test(await hash(strona)) && /^(\d+)\/\1$/.test(await licznikListy(strona, USLUGI)));
  await strona.locator(`[data-filter-list="${USLUGI}"] [data-akcja="list-search"]`).fill("kosz");
  await pauza(300);
  wynik("usługi: szukanie po nazwie i opisie, tekst w adresie", (await idWierszy(strona, USLUGI)).join() === "danaco-kosz-czysc.service" && /q=kosz/.test(await hash(strona)), await hash(strona));
  await strona.locator(`[data-filter-list="${USLUGI}"] [data-akcja="list-clear"]`).first().click();
  await pauza(200);

  await wiersz(strona, USLUGI, "danaco-zapis-kontrola.service").locator('[data-akcja="table-toggle"]').click();
  await strona.locator(`[data-table="${USLUGI}"] [data-detail="danaco-zapis-kontrola.service"] [data-fact]`).first().waitFor({ timeout: 5000 });
  wynik("usługi: wiersz rozwija się w miejscu (?row=) ze szczegółami i odnośnikiem do strony usługi", /row=danaco-zapis-kontrola\.service/.test(await hash(strona))
    && (await strona.locator(`[data-detail] [data-fact="plik"]`).count()) === 1 && (await strona.locator(`[data-detail] a[href*="/services/danaco-zapis-kontrola.service"]`).count()) >= 1);
  await zrzutOkna(strona, "uslugi-rozwiniety-1366");
  await wiersz(strona, USLUGI, "danaco-zapis-kontrola.service").locator('[data-akcja="table-toggle"]').click();
  await pauza(200);

  // Grupa jednostek o tym samym wzorcu nazwy: jeden wiersz „danaco-praca-*”, najgorszy stan instancji, rozwijany do tabeli instancji, czynności na grupie jednym oknem potwierdzenia.
  await strona.locator(`[data-filter-list="${USLUGI}"] [data-akcja="list-search"]`).fill("danaco-praca");
  await pauza(300);
  const praca = await idWierszy(strona, USLUGI);
  const GRUPA = "grupa-danaco-praca-_";
  wynik("usługi: dwadzieścia jednostek danaco-praca-N to jeden wiersz grupy z liczbą usług i działających", praca.join() === GRUPA && /danaco-praca-\*/.test(await tekst(wiersz(strona, USLUGI, GRUPA))) && /20 usług · 20 działa/.test(await tekst(wiersz(strona, USLUGI, GRUPA))), praca.join() + " " + await tekst(wiersz(strona, USLUGI, GRUPA)));
  await zrzutOkna(strona, "uslugi-grupa-1366");
  await wiersz(strona, USLUGI, GRUPA).locator('[data-akcja="table-toggle"]').click();
  await strona.locator(`[data-table="${USLUGI}"] [data-detail] [data-table^="uslugi-grupa"] tbody tr[data-row]`).first().waitFor({ timeout: 5000 });
  wynik("usługi: wiersz grupy rozwija się do tabeli instancji (20) z czynnościami przy każdej", (await strona.locator(`[data-table="${USLUGI}"] [data-detail] [data-table^="uslugi-grupa"] tbody tr[data-row]`).count()) === 20
    && (await strona.locator(`[data-table="${USLUGI}"] [data-detail] [data-table^="uslugi-grupa"] [data-akcja="table-action"]`).count()) === 20);
  await zrzutOkna(strona, "uslugi-grupa-rozwinieta-1366");
  await wiersz(strona, USLUGI, GRUPA).locator('[data-akcja="table-toggle"]').click();
  await pauza(200);
  await wiersz(strona, USLUGI, GRUPA).locator('[data-akcja="table-select"]').check();
  const zbiorcze = await przyciskiZbiorcze(strona, USLUGI);
  wynik("usługi: zaznaczenie grupy pokazuje pasek działań zbiorczych z istniejącymi czynnościami", /Zaznaczone: 1/.test(await tekst(tabela(strona, USLUGI).locator("[data-zaznaczone]"))) && zbiorcze.some((t) => /^Uruchom ponownie/i.test(t)) && zbiorcze.some((t) => /^Zatrzymaj/i.test(t)), zbiorcze.join("|"));
  await zrzutOkna(strona, "uslugi-zaznaczone-1366");
  const przed = await licznik();
  await tabela(strona, USLUGI).locator('button[data-akcja="bulk-restart-uslugi"]').click();
  await okno(strona).waitFor({ state: "visible", timeout: 5000 });
  const trescOkna = await tekst(okno(strona));
  wynik("usługi: działanie na grupie pyta jednym oknem z listą wszystkich 20 instancji, ryzykiem i cofnięciem", /Uruchom ponownie: 20 usług/i.test(trescOkna) && trescOkna.includes("danaco-praca-0.service") && /Ryzyko/i.test(trescOkna) && /Czy da się cofnąć/i.test(trescOkna), trescOkna.slice(0, 200));
  await zrzutOkna(strona, "uslugi-potwierdzenie-1366");
  await okno(strona).locator('[data-akcja="confirm-cancel"]').click();
  wynik("usługi: „Anuluj” niczego nie wykonuje", (await licznik()).przygotuj === przed.przygotuj);
  await tabela(strona, USLUGI).locator('button[data-akcja="bulk-restart-uslugi"]').click();
  await okno(strona).waitFor({ state: "visible", timeout: 5000 });
  await okno(strona).locator('[data-akcja="confirm"]').click();
  await okno(strona).waitFor({ state: "hidden", timeout: 20000 });
  const po = await licznik();
  wynik("usługi: potwierdzenie wykonuje czynność dla każdej instancji grupy (przygotuj → wykonaj)", po.przygotuj - przed.przygotuj === 20 && po.wykonaj - przed.wykonaj === 20, JSON.stringify([po.przygotuj - przed.przygotuj, po.wykonaj - przed.wykonaj]));
  await strona.locator(`[data-filter-list="${USLUGI}"] [data-akcja="list-clear"]`).first().click();
  await pauza(200);
  await strona.locator(`[data-filter-list="${USLUGI}"] [data-akcja="list-search"]`).fill("danaco-praca");
  await pauza(300);
  const przed2 = await licznik();
  await dtKlikAkcje(wiersz(strona, USLUGI, GRUPA).locator('[data-akcja="table-action"]'));
  await okno(strona).waitFor({ state: "visible", timeout: 5000 });
  wynik("usługi: przycisk „Restart” przy wierszu grupy otwiera to samo jedno okno potwierdzenia z 20 instancjami", /Uruchom ponownie: 20 usług/i.test(await tekst(okno(strona))) && (await licznik()).przygotuj === przed2.przygotuj);
  await okno(strona).locator('[data-akcja="confirm-cancel"]').click();
  const pozycjeMenuGrupy = (await wiersz(strona, USLUGI, GRUPA).locator('[role="menuitem"]').allTextContents()).map((t) => t.trim());
  // Dane próbne: 20 instancji działa, żadna nie jest krytyczna, więc „Zatrzymaj — wszystkie” obejmuje wszystkie 20.
  wynik("usługi: menu „⋯” grupy ma nazwane pozycje dla wszystkich instancji", pozycjeMenuGrupy.some((t) => /Zatrzymaj — wszystkie \(20\)/.test(t)), JSON.stringify(pozycjeMenuGrupy));
  // Reguła interfejsu: usługa krytyczna jest pomijana w działaniu na grupie (tylko pojedynczo). Jedna instancja dostaje `krytyczna: true` w stanie próbnym testu (nie w kodzie produktu).
  const stanBazowyUslug = JSON.parse(fs.readFileSync(path.join(katalog, "stan.json"), "utf8"));
  const stanZKrytyczna = JSON.parse(JSON.stringify(stanBazowyUslug));
  stanZKrytyczna.serwery[SERWER].uslugi.find((u) => u.jednostka === "danaco-praca-3.service").krytyczna = true;
  const menuGrupy = () => wiersz(strona, USLUGI, GRUPA).locator('[role="menuitem"]').allTextContents().then((t) => t.map((x) => x.trim()));
  const poczekajNaMenu = async (wzor) => { for (let i = 0; i < 30; i += 1) { if ((await menuGrupy()).some((t) => wzor.test(t))) return true; await pauza(300); } return false; };
  await stub("/_stan", stanZKrytyczna);
  await strona.locator("#przycisk-odswiez").click();
  wynik("usługi: grupa z jedną usługą krytyczną — „Zatrzymaj — wszystkie” obejmuje 19 z 20", await poczekajNaMenu(/Zatrzymaj — wszystkie \(19\)/), JSON.stringify(await menuGrupy()));
  await dtKlikAkcje(wiersz(strona, USLUGI, GRUPA).locator('[data-akcja="svc-grp-zatrzymaj-usluge"]'));
  await okno(strona).waitFor({ state: "visible", timeout: 5000 });
  const oknoGrupy = await tekst(okno(strona));
  wynik("usługi: okno zatrzymania grupy pomija usługę krytyczną z powodem „tylko pojedynczo”", /Pominie \(1\)/.test(oknoGrupy) && /danaco-praca-3\.service/.test(oknoGrupy) && /tylko pojedynczo/.test(oknoGrupy) && /19/.test(oknoGrupy), oknoGrupy.slice(0, 400));
  await okno(strona).locator('[data-akcja="confirm-cancel"]').click();
  await stub("/_stan", stanBazowyUslug);
  await strona.locator("#przycisk-odswiez").click();
  await poczekajNaMenu(/Zatrzymaj — wszystkie \(20\)/);
  await strona.locator(`[data-filter-list="${USLUGI}"] [data-akcja="list-clear"]`).first().click();
  await pauza(200);

  await dtKlikAkcje(wiersz(strona, USLUGI, "danaco-nexus-api.service").locator('[data-akcja="table-action"]'));
  await oknoNaprawy(strona).locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("usługi: czynność z wiersza otwiera okno naprawy z nazwą usługi", !!przygotowanie && przygotowanie.akcja === "restart-uslugi" && przygotowanie.cel.jednostka === "danaco-nexus-api.service", JSON.stringify(przygotowanie));
  await strona.keyboard.press("Escape");
  await pauza(200);
  wynik("usługi: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await dostepnosc(strona, "usługi (1366 px)");
  await kontekst.close();
  const telefon = await otworzObszar(przegladarka, "uslugi", { szerokosc: 400, wysokosc: 800 });
  wynik("usługi (400 px): brak przewijania w poziomie", await bezNadmiaru(telefon.strona));
  wynik("usługi (400 px): wiersz jest kartą z etykietami kolumn", (await telefon.strona.locator(`[data-table="${USLUGI}"] tbody tr[data-row] td[data-etykieta]`).first().getAttribute("data-etykieta")) !== null);
  await zrzutOkna(telefon.strona, "uslugi-400");
  await dostepnosc(telefon.strona, "usługi (400 px)");
  await telefon.kontekst.close();
}

/* ---------- Wspólny przebieg dla obszaru z listą: otwarcie, podsumowanie, kolejność, filtry, szukanie, wiersz rozwijany, działania zbiorcze, axe, 400 px ----------
   o: { nazwa, obszar, klucz, serwer?, pierwszy (id wiersza na wierzchu), podsumowanie (klucz sekcji), chip?: [wartość, id[]], szukaj?: [tekst, id[]], rozwin?: [id, selektor faktu],
        zbiorcze?: { ids, przycisk, przygotuj, wykonaj, okno? }, akcjaWiersza?: [id, akcja], dodatkowe?: async (strona) => void } */
async function przebiegObszaru(przegladarka, o) {
  await ustaw();
  const serwer = o.serwer || SERWER;
  const klucz = o.klucz + "-" + serwer;
  const { kontekst, strona, bledy } = await otworzObszar(przegladarka, o.obszar, { serwer });
  const ids = await idWierszy(strona, klucz);
  const n = o.nazwa;
  wynik(n + ": lista na tabeli z filtrem i licznikiem „N z M”", ids.length > 0 && /^\d+\/\d+$/.test(await licznikListy(strona, klucz)), await licznikListy(strona, klucz));
  if (o.podsumowanie) wynik(n + ": podsumowanie w nagłówku jako lista faktów, zwinięta, z liczbami w podtytule", (await fakty(strona, o.podsumowanie)).length > 0 && (await sekcja(strona, o.podsumowanie).getAttribute("data-zwinieta")) === "true" && (await strona.locator("#widok .statistics").count()) === 0);
  if (o.pierwszy) wynik(n + ": problemy na wierzchu (domyślne sortowanie po stanie)", ids[0] === o.pierwszy, ids.slice(0, 4).join(", "));
  await zrzutOkna(strona, o.plik + "-1366");
  if (o.chip) {
    await chip(strona, klucz, o.chip[0]).click();
    await pauza(250);
    wynik(n + ": chip stanu zawęża listę i zapisuje stan w adresie", (await idWierszy(strona, klucz)).join() === o.chip[1].join() && /f=/.test(await hash(strona)), (await idWierszy(strona, klucz)).join() + " " + await hash(strona));
    await strona.locator(`[data-filter-list="${klucz}"] [data-akcja="list-clear"]`).first().click();
    await pauza(250);
    wynik(n + ": „Wyczyść” zdejmuje filtry z adresu", !/f=/.test(await hash(strona)));
  }
  if (o.szukaj) {
    await strona.locator(`[data-filter-list="${klucz}"] [data-akcja="list-search"]`).fill(o.szukaj[0]);
    await pauza(300);
    wynik(n + ": szukanie zawęża listę i zapisuje tekst w adresie", (await idWierszy(strona, klucz)).join() === o.szukaj[1].join() && /q=/.test(await hash(strona)), (await idWierszy(strona, klucz)).join());
    await strona.locator(`[data-filter-list="${klucz}"] [data-akcja="list-clear"]`).first().click();
    await pauza(250);
  }
  if (o.rozwin) {
    await wiersz(strona, klucz, o.rozwin[0]).locator('[data-akcja="table-toggle"]').click();
    await strona.locator(`[data-table="${klucz}"] [data-detail] ${o.rozwin[1]}`).first().waitFor({ timeout: 6000 });
    wynik(n + ": wiersz rozwija się w miejscu (?row=) ze szczegółami", /row=/.test(await hash(strona)) && (await strona.locator(`[data-table="${klucz}"] [data-detail] [data-fact]`).count()) > 0, await hash(strona));
    await zrzutOkna(strona, o.plik + "-rozwiniety-1366");
    await wiersz(strona, klucz, o.rozwin[0]).locator('[data-akcja="table-toggle"]').click();
    await pauza(200);
    wynik(n + ": zwinięcie wiersza zdejmuje ?row= z adresu", !/row=/.test(await hash(strona)));
  }
  if (o.zbiorcze) {
    const z = o.zbiorcze;
    for (const id of z.ids) await wiersz(strona, klucz, id).locator('[data-akcja="table-select"]').check();
    const przyciski = await przyciskiZbiorcze(strona, klucz);
    wynik(n + ": zaznaczenie pokazuje pasek działań zbiorczych (tylko istniejące czynności)", przyciski.length > 0 && new RegExp("Zaznaczone: " + z.ids.length).test(await tekst(tabela(strona, klucz).locator("[data-zaznaczone]"))), przyciski.join("|"));
    await zrzutOkna(strona, o.plik + "-zaznaczone-1366");
    const przed = await licznik();
    await tabela(strona, klucz).locator(`button[data-akcja="${z.button}"]`).click();
    await okno(strona).waitFor({ state: "visible", timeout: 5000 });
    const trescOkna = await tekst(okno(strona));
    wynik(n + ": działanie zbiorcze pyta jednym oknem z listą objętych pozycji, ryzykiem i cofnięciem", (z.nazwy || z.ids).every((n) => trescOkna.includes(n)) && /Ryzyko/i.test(trescOkna) && /Czy da się cofnąć/i.test(trescOkna), trescOkna.slice(0, 160));
    await zrzutOkna(strona, o.plik + "-potwierdzenie-1366");
    await okno(strona).locator('[data-akcja="confirm-cancel"]').click();
    wynik(n + ": „Anuluj” niczego nie wykonuje", (await licznik()).przygotuj === przed.przygotuj);
    await tabela(strona, klucz).locator(`button[data-akcja="${z.button}"]`).click();
    await okno(strona).waitFor({ state: "visible", timeout: 5000 });
    await okno(strona).locator('[data-akcja="confirm"]').click();
    await okno(strona).waitFor({ state: "hidden", timeout: 15000 });
    const po = await licznik();
    wynik(n + ": potwierdzenie wykonuje czynność dla każdej zaznaczonej pozycji (przygotuj → wykonaj)", po.przygotuj - przed.przygotuj === z.ids.length && po.wykonaj - przed.wykonaj === z.ids.length, JSON.stringify([po.przygotuj - przed.przygotuj, po.wykonaj - przed.wykonaj]));
    const ostatnia = po.ostatniePrzygotowanie || {};
    if (z.akcja) wynik(n + ": wykonana akcja to " + z.akcja, ostatnia.akcja === z.akcja, JSON.stringify(ostatnia));
  }
  if (o.akcjaWiersza) {
    await dtKlikAkcje(wiersz(strona, klucz, o.akcjaWiersza[0]).locator('[data-akcja="table-action"]'));
    await oknoNaprawy(strona).locator("#okno-wykonaj").waitFor({ timeout: 10000 });
    const p = (await licznik()).ostatniePrzygotowanie;
    wynik(n + ": czynność z wiersza otwiera okno naprawy z nazwą pozycji", !!p && p.akcja === o.akcjaWiersza[1], JSON.stringify(p));
    await strona.keyboard.press("Escape");
    await pauza(200);
  }
  if (o.dodatkowe) await o.dodatkowe(strona, kontekst);
  wynik(n + ": brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await dostepnosc(strona, n + " (1366 px)");
  await kontekst.close();
  const telefon = await otworzObszar(przegladarka, o.obszar, { serwer, szerokosc: 400, wysokosc: 800 });
  wynik(n + " (400 px): brak przewijania w poziomie", await bezNadmiaru(telefon.strona));
  await zrzutOkna(telefon.strona, o.plik + "-400");
  await dostepnosc(telefon.strona, n + " (400 px)");
  await telefon.kontekst.close();
}

/* ---------- Kontenery ---------- */
const scenariuszKontenerow = (przegladarka) => przebiegObszaru(przegladarka, {
  nazwa: "kontenery", obszar: "kontenery", klucz: "kontenery", plik: "kontenery", pierwszy: "nexus-minio-1", podsumowanie: "kontenery-podsumowanie",
  chip: ["stan.Dziala", ["nexus-minio-1", "nexus-api-1"]], szukaj: ["minio", ["nexus-minio-1"]], rozwin: ["nexus-minio-1", '[data-fact="obraz"]'],
  zbiorcze: { ids: ["nexus-migracja-1", "nexus-test-1"], przycisk: "bulk-uruchom-kontener", akcja: "uruchom-kontener" },
  akcjaWiersza: ["nexus-api-1", "restartuj-kontener"],
});

/* ---------- Procesy: karty „Do przejrzenia”, „Grupy i sesje”, „Wyszukiwanie” ---------- */
const menuWiersza = async (strona, klucz, id, akcja) => {
  await wiersz(strona, klucz, id).locator('[data-akcja="more"]').click();
  await wiersz(strona, klucz, id).locator(`[data-akcja="${akcja}"]`).click();
};
const scenariuszProcesow = (przegladarka) => przebiegObszaru(przegladarka, {
  nazwa: "procesy", obszar: "procesy", klucz: "procesy", plik: "procesy", pierwszy: "sieroty:7001:8001", podsumowanie: "procesy-podsumowanie",
  chip: ["rodzaj.wiszace", ["wiszace:7003:8003"]], szukaj: ["vim", ["zatrzymane:7004:8004"]], rozwin: ["zatrzymane:7004:8004", '[data-fact="pid"]'],
  zbiorcze: { ids: ["sieroty:7001:8001", "wiszace:7003:8003"], nazwy: ["node", "tar"], przycisk: "bulk-zakoncz", akcja: "zakoncz-proces" },
  dodatkowe: async (strona) => {
    await menuWiersza(strona, "procesy-" + SERWER, "zatrzymane:7004:8004", "prc-end");
    await oknoNaprawy(strona).locator("#okno-wykonaj").waitFor({ timeout: 10000 });
    const p = (await licznik()).ostatniePrzygotowanie;
    wynik("procesy: „Zakończ” z menu „⋯” otwiera okno naprawy z PID procesu", !!p && p.akcja === "zakoncz-proces" && p.cel.pid === 7004, JSON.stringify(p));
    await strona.keyboard.press("Escape");
    await pauza(200);
    wynik("procesy: karty w adresie (?karta=) z liczbą do przejrzenia", (await strona.locator('.page-tabs-tab[data-karta="przeglad"] .page-tabs-count').innerText()) === "5" && (await strona.locator('.page-tabs-tab[data-karta="grupy"]').getAttribute("href")).includes("karta=grupy"));
  },
});

const scenariuszGrupProcesow = (przegladarka) => przebiegObszaru(przegladarka, {
  nazwa: "procesy (grupy)", obszar: "procesy?karta=grupy", klucz: "procesy-grupy", plik: "procesy-grupy", pierwszy: "sieroty:9999",
  chip: ["typ.pozostalosci", ["sieroty:9999", "przegladarka:4100:1", "przegladarka:4200:1"]], szukaj: ["minio", ["kontener:nexus-minio-1"]], rozwin: ["usluga:danaco-nexus-api.service", '[data-fact="stan"]'],
  zbiorcze: { ids: ["przegladarka:4100:1", "przegladarka:4200:1"], nazwy: ["Przeglądarka zakończonej sesji Claude"], przycisk: "bulk-zakoncz-pozostalosci", akcja: "zakoncz-pozostalosci" },
  dodatkowe: async (strona) => {
    wynik("procesy (grupy): przycisk „Zakończ wszystkie pozostałości” jest w nagłówku sekcji", /\(2\)/.test(await strona.locator('[data-akcja="end-all-remnants"]').innerText()));
    await strona.locator('[data-akcja="end-all-remnants"]').click();
    await oknoNaprawy(strona).locator("#okno-wykonaj").waitFor({ timeout: 10000 });
    const p = (await licznik()).ostatniePrzygotowanie;
    wynik("procesy (grupy): „Zakończ wszystkie pozostałości” otwiera okno naprawy", !!p && p.akcja === "zakoncz-pozostalosci" && p.cel.wszystkie === true, JSON.stringify(p));
    await strona.keyboard.press("Escape");
    await pauza(200);
  },
});

async function scenariuszWyszukiwaniaProcesow(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, adres("procesy?karta=szukaj"), {});
  await czekajNaWidok(strona);
  wynik("procesy (wyszukiwanie): bez kliknięcia nie ma odczytu ani tabeli", (await strona.locator("[data-table]").count()) === 0 && /Lista nie jest jeszcze pobrana/.test(await tekst(strona.locator("#widok"))));
  await strona.locator("#zarz-procesy-lista-szukaj").fill("node");
  await strona.locator('[data-klucz="procesy-lista|szukaj"], form[data-klucz="procesy-lista|formularz"] button').first().click();
  await strona.locator('[data-table^="procesy-lista"]').waitFor({ timeout: 15000 });
  const klucz = await strona.locator('[data-table^="procesy-lista"]').getAttribute("data-table");
  const ids = await idWierszy(strona, klucz);
  wynik("procesy (wyszukiwanie): wynik w tabeli z zaznaczaniem i wierszem rozwijanym", ids.length > 0 && (await tabela(strona, klucz).locator('[data-akcja="table-select"]').count()) === ids.length, ids.join(", "));
  await zrzutOkna(strona, "procesy-szukaj-1366");
  await wiersz(strona, klucz, ids[0]).locator('[data-akcja="table-toggle"]').click();
  await strona.locator(`[data-table="${klucz}"] [data-detail] [data-fact="pid"]`).waitFor({ timeout: 6000 });
  wynik("procesy (wyszukiwanie): wiersz rozwija się w miejscu (?row=)", /row=/.test(await hash(strona)));
  await dostepnosc(strona, "procesy wyszukiwanie (1366 px)");
  wynik("procesy (wyszukiwanie): brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

const scenariuszProcesora = (przegladarka) => przebiegObszaru(przegladarka, {
  nazwa: "procesor", obszar: "procesor", klucz: "procesor", plik: "procesor", podsumowanie: "procesor-podsumowanie", rozwin: ["8001:9001", '[data-fact="pid"]'],
  szukaj: ["node", ["8002:9002"]],
});

const scenariuszPamieci = (przegladarka) => przebiegObszaru(przegladarka, {
  nazwa: "pamięć (grupy)", obszar: "pamiec", klucz: "pamiec-grupy", plik: "pamiec-grupy", podsumowanie: "pamiec-podsumowanie",
  chip: ["ocena.Do_przejrzenia", ["sesja-session-12_scope__admin_", "kontener-kontener_nexus-minio-1"]], szukaj: ["jądro", ["jadro-Jadro_systemu"]], rozwin: ["usluga-danaco-nexus-api_service", '[data-fact="pamiec"]'],
});

const scenariuszNajwiekszychProcesow = (przegladarka) => przebiegObszaru(przegladarka, {
  nazwa: "pamięć (procesy)", obszar: "memory/processes", klucz: "pamiec-najwieksze", plik: "pamiec-procesy", pierwszy: "7100:8100", rozwin: ["7100:8100", '[data-fact="pid"]'],
  zbiorcze: { ids: ["9000:10000", "9001:10001"], nazwy: ["PID 9000", "PID 9001"], przycisk: "bulk-zakoncz", akcja: "zakoncz-proces" },
});

const scenariuszSwapu = (przegladarka) => przebiegObszaru(przegladarka, { nazwa: "pamięć (swap)", obszar: "memory/swap", klucz: "pamiec-swap", plik: "pamiec-swap", rozwin: ["5260:6260", '[data-fact="pid"]'] });

/* ---------- Zadania, Maszyny, Automatyzacje ---------- */
const scenariuszZadan = (przegladarka) => przebiegObszaru(przegladarka, {
  nazwa: "zadania", obszar: "zadania", klucz: "zadania", plik: "zadania", pierwszy: "danaco-aio-kopia.timer", podsumowanie: "zadania-podsumowanie",
  chip: ["stan.Blad", ["danaco-aio-kopia.timer", "e2scrub_all.timer"]], szukaj: ["kosz", ["danaco-kosz-czysc.timer"]], rozwin: ["danaco-aio-kopia.timer", '[data-fact="timer"]'],
  zbiorcze: { ids: ["danaco-haslo-wyslij.timer", "danaco-kosz-czysc.timer"], nazwy: ["danaco-haslo-wyslij", "danaco-kosz-czysc"], przycisk: "bulk-uruchom-zadanie-teraz", akcja: "uruchom-zadanie-teraz" },
  akcjaWiersza: ["danaco-aio-kopia.timer", "uruchom-zadanie-teraz"],
});

const scenariuszMaszyn = (przegladarka) => przebiegObszaru(przegladarka, {
  nazwa: "maszyny", obszar: "maszyny", klucz: "maszyny", plik: "maszyny", pierwszy: "linux:1", podsumowanie: "maszyny-podsumowanie",
  chip: ["stan.Nie_odpowiada", ["linux:1"]], szukaj: ["agent-cli", ["linux:1"]], rozwin: ["linux:1", '[data-fact="stan"]'],
  zbiorcze: { ids: ["windows:1", "linux:1"], nazwy: ["windows · gniazdo 1", "linux · gniazdo 1"], przycisk: "bulk-zatrzymaj-maszyne", akcja: "zatrzymaj-maszyne" },
  dodatkowe: async (strona) => {
    await strona.locator('[data-akcja="vms-start"][data-strefa="windows"]').click();
    await oknoNaprawy(strona).locator("#okno-wykonaj").waitFor({ timeout: 10000 });
    const p = (await licznik()).ostatniePrzygotowanie;
    wynik("maszyny: „Uruchom maszynę” w strefie otwiera okno naprawy z nazwą strefy", !!p && p.akcja === "uruchom-maszyne" && p.cel.strefa === "windows", JSON.stringify(p));
    await strona.keyboard.press("Escape");
    await pauza(200);
    await menuWiersza(strona, "maszyny-" + SERWER, "windows:1", "vms-stop");
    await oknoNaprawy(strona).locator("#okno-wykonaj").waitFor({ timeout: 10000 });
    const s = (await licznik()).ostatniePrzygotowanie;
    wynik("maszyny: „Zatrzymaj maszynę” z menu „⋯” otwiera okno naprawy", !!s && s.akcja === "zatrzymaj-maszyne" && s.cel.gniazdo === 1, JSON.stringify(s));
    await strona.keyboard.press("Escape");
    await pauza(200);
  },
});

const scenariuszAutomatyzacji = (przegladarka) => przebiegObszaru(przegladarka, {
  nazwa: "automatyzacje", obszar: "automatyzacje", klucz: "automatyzacje", plik: "automatyzacje", pierwszy: "danaco-aio-kopia.timer", podsumowanie: "automatyzacje-podsumowanie",
  chip: ["rodzaj.kopia", ["danaco-aio-kopia.timer"]], szukaj: ["synchronizacja", ["danaco-wtyczki-synchronizacja.timer"]], rozwin: ["danaco-aio-kopia.timer", '[data-fact="timer"]'],
  zbiorcze: { ids: ["danaco-nexus-raport-marzy.timer", "danaco-kosz-czysc.timer"], nazwy: ["danaco-nexus-raport-marzy", "danaco-kosz-czysc"], przycisk: "bulk-uruchom-zadanie-teraz", akcja: "uruchom-zadanie-teraz" },
  dodatkowe: async (strona) => {
    const sync = await idWierszy(strona, "automatyzacje-synchronizacja-" + SERWER);
    wynik("automatyzacje: synchronizacja konfiguracji w tabeli (po wierszu na serwer) z przyciskiem „Sprawdź GitHub”", sync.length === 2 && (await strona.locator('[data-akcja="sync-check"]').count()) === 1, sync.join(", "));
  },
});

/* ---------- Aktualizacje, Dyski, Sieć, Połączenia ---------- */
const scenariuszAktualizacji = (przegladarka) => przebiegObszaru(przegladarka, {
  nazwa: "aktualizacje", obszar: "aktualizacje", klucz: "aktualizacje", plik: "aktualizacje", pierwszy: "librsvg2-2", podsumowanie: "aktualizacje-podsumowanie",
  chip: ["rodzaj.Bezpieczenstwo", ["librsvg2-2", "libsoup-3.0-0", "linux-image-7.0.0-38-generic"]], szukaj: ["alsa", ["alsa-ucm-conf"]], rozwin: ["libsoup-3.0-0", '[data-fact="nowa"]'],
  zbiorcze: { ids: ["alsa-ucm-conf", "python3-distupgrade"], przycisk: "bulk-wstrzymaj-pakiet", akcja: "wstrzymaj-pakiet" },
  dodatkowe: async (strona) => {
    await strona.locator('[data-klucz="aktualizacje|aktualizuj-bezpieczenstwa"]').click();
    await oknoNaprawy(strona).locator("#okno-wykonaj").waitFor({ timeout: 10000 });
    const p = (await licznik()).ostatniePrzygotowanie;
    wynik("aktualizacje: „Zainstaluj poprawki bezpieczeństwa” idzie przez okno naprawy", !!p && p.akcja === "aktualizuj-bezpieczenstwa", JSON.stringify(p));
    await strona.keyboard.press("Escape");
    await pauza(200);
  },
});

const scenariuszDyskow = (przegladarka) => przebiegObszaru(przegladarka, {
  nazwa: "dyski", obszar: "dyski", klucz: "dyski", plik: "dyski", pierwszy: "_boot_efi", podsumowanie: "dyski-podsumowanie", szukaj: ["boot", ["_boot_efi"]], rozwin: ["_boot_efi", '[data-fact="urzadzenie"]'],
  dodatkowe: async (strona) => {
    const raid = await idWierszy(strona, "dyski-macierze-" + SERWER);
    const fiz = await idWierszy(strona, "dyski-fizyczne-" + SERWER);
    wynik("dyski: macierze RAID i zdrowie dysków w tabelach (problemy najpierw)", raid.length === 4 && fiz.length === 2, raid.join(", ") + " / " + fiz.join(", "));
    await strona.locator("#zarz-sciezka-pomiaru").fill("/");
    await strona.locator('[data-klucz="dyski|zmierz"]').click();
    await strona.locator('[data-table^="dyski-pomiar"]').waitFor({ timeout: 20000 });
    const klucz = await strona.locator('[data-table^="dyski-pomiar"]').getAttribute("data-table");
    const wiersze2 = await idWierszy(strona, klucz);
    wynik("dyski: pomiar największych katalogów w tabeli z zaznaczaniem i „Zmierz głębiej”", wiersze2.length > 0 && (await tabela(strona, klucz).locator('[data-akcja="table-action"]').count()) === wiersze2.length, wiersze2.join(", "));
    await wiersze(strona, klucz).first().locator('[data-akcja="table-select"]').check();
    wynik("dyski: pomiar ma działanie zbiorcze „Usuń do kosza” jednym oknem", (await przyciskiZbiorcze(strona, klucz)).length === 1);
  },
});

const scenariuszSieci = (przegladarka) => przebiegObszaru(przegladarka, {
  nazwa: "sieć", obszar: "siec", klucz: "siec", plik: "siec", pierwszy: "enp6s0", podsumowanie: "siec-podsumowanie", chip: ["rola.vrack", ["enp7s0"]], szukaj: ["docker", ["docker0"]], rozwin: ["enp6s0", '[data-fact="adresy"]'],
  dodatkowe: async (strona) => {
    wynik("sieć: drugi serwer i urządzenia tunelu w tabelach", (await idWierszy(strona, "siec-sasiedzi-" + SERWER)).length === 1 && (await idWierszy(strona, "siec-tunel-" + SERWER)).length === 2);
    await strona.locator('[data-klucz="siec|tunel|restart"]').click();
    await oknoNaprawy(strona).locator("#okno-wykonaj").waitFor({ timeout: 10000 });
    // Akcje tunelu obsługuje serwer próbny łączności (osobny licznik przygotowań).
    const p = ((await licznik()).connectivity || { przygotowania: [] }).przygotowania.slice(-1)[0];
    wynik("sieć: „Uruchom tunel ponownie” idzie przez okno naprawy", !!p && p.akcja === "uruchom-ponownie-tunel", JSON.stringify(p));
    await strona.keyboard.press("Escape");
    await pauza(200);
  },
});

const scenariuszPolaczen = (przegladarka) => przebiegObszaru(przegladarka, {
  nazwa: "połączenia", obszar: "polaczenia", klucz: "polaczenia", plik: "polaczenia", podsumowanie: "polaczenia-podsumowanie", szukaj: ["caddy", ["caddy"]], rozwin: ["github", '[data-fact="cel"]'],
  dodatkowe: async (strona) => {
    wynik("połączenia: przyciski „Testuj ponownie” i „Napraw wszystkie” są w nagłówku sekcji", (await strona.locator('[data-section="polaczenia"] [data-klucz="polaczenia|testuj"]').count()) === 1 && (await strona.locator('[data-section="polaczenia"] [data-klucz="polaczenia|napraw-wszystkie"]').count()) === 1);
  },
});

/* ---------- Sesje, Agenci, Danaco Too ---------- */
const scenariuszSesji = (przegladarka) => przebiegObszaru(przegladarka, {
  nazwa: "sesje", obszar: "sesje", klucz: "sesje", plik: "sesje", podsumowanie: "sesje-podsumowanie", rozwin: ["danaco-nexus_p:7100:8100", '[data-fact="stan"]'],
  dodatkowe: async (strona) => {
    wynik("sesje: link „Sesje obu serwerów” prowadzi do #/sesje", (await strona.locator('[data-section="sesje"] a[href="#/sesje"]').count()) === 1);
  },
});

const scenariuszAgentow = (przegladarka) => przebiegObszaru(przegladarka, {
  nazwa: "agenci", obszar: "agenci", klucz: "agenci", plik: "agenci", pierwszy: "6d66cf5f-fcac-4c65-9af2-1215149d8b26-2", podsumowanie: "agenci-podsumowanie",
  chip: ["stan.Bez_procesu", ["6d66cf5f-fcac-4c65-9af2-1215149d8b26-2"]], szukaj: ["dokumentacji", ["aaaaaaaa-1111-4222-8333-444444444444-1"]], rozwin: ["6d66cf5f-fcac-4c65-9af2-1215149d8b26-2", '[data-fact="sesja"]'],
  dodatkowe: async (strona) => {
    wynik("agenci: widok tylko do odczytu — bez zaznaczania i pasków zbiorczych", (await strona.locator('[data-table="agenci-' + SERWER + '"] [data-akcja="table-select"]').count()) === 0);
  },
});

const scenariuszDanacoToo = (przegladarka) => przebiegObszaru(przegladarka, {
  nazwa: "danaco too", obszar: "danaco-too", klucz: "danaco-too-jednostki", serwer: "danaco-server", plik: "danaco-too", pierwszy: "danaco-too-worker_service", podsumowanie: "danaco-too-podsumowanie",
  chip: ["stan.Blad", ["danaco-too-worker_service"]], szukaj: ["proxy", ["danaco-too-proxy_service"]], rozwin: ["danaco-too-worker_service", '[data-fact="restarty"]'],
  zbiorcze: { ids: ["danaco-too-proxy_service", "danaco-too-worker_service"], nazwy: ["danaco-too-proxy.service", "danaco-too-worker.service"], przycisk: "bulk-restart-uslugi", akcja: "restart-uslugi" },
  akcjaWiersza: ["danaco-too-proxy_service", "restart-uslugi"],
});

/* ---------- Pomocnicze rozpoznanie (DANACO_SCENARIUSZE=scenariuszRozpoznania): identyfikatory wierszy i zrzuty widoków ---------- */
async function scenariuszRozpoznania(przegladarka) {
  await ustaw();
  const trasy = (process.env.DANACO_TRASY || "zadania,maszyny,automatyzacje,aktualizacje,dyski,siec,polaczenia,sesje,agenci,danaco-server/danaco-too").split(",");
  const { kontekst, strona } = await otworz(przegladarka, "#/", {});
  for (const t of trasy) {
    await przejdz(strona, t.startsWith("danaco-server/") ? adres(t.split("/")[1], "danaco-server") : adres(t));
    await pauza(1200);
    const tabele = await strona.locator("[data-table]").evaluateAll((el) => el.map((x) => x.getAttribute("data-table") + ": " + [...x.querySelectorAll("tbody tr[data-row]")].map((r) => r.getAttribute("data-row")).join(" | ")));
    console.log("TRASA " + t + " -> " + tabele.join(" ;; "));
    await zrzutOkna(strona, "rozpoznanie-" + t.replace(/[^a-z]/g, "-"));
  }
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
    const wszystkie = { scenariuszUslug, scenariuszKontenerow, scenariuszProcesow, scenariuszGrupProcesow, scenariuszWyszukiwaniaProcesow, scenariuszProcesora, scenariuszPamieci, scenariuszNajwiekszychProcesow, scenariuszSwapu, scenariuszZadan, scenariuszMaszyn, scenariuszAutomatyzacji, scenariuszAktualizacji, scenariuszDyskow, scenariuszSieci, scenariuszPolaczen, scenariuszSesji, scenariuszAgentow, scenariuszDanacoToo, scenariuszRozpoznania };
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
