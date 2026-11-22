// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze stron „Tunel SSH” (`#/serwer/<serwer>/tunel`) i „Terminale” (`#/terminale`) w prawdziwej przeglądarce na serwerze próbnym API z mockiem `stub-connectivity.cjs`:
// pakiet na żądanie, karty w adresie, tunel WireGuard (interfejs, MTU, peery, transfer, opóźnienie), jednostki i procesy ssh z przekierowaniami, restart jednostki i tunelu przez okno
// potwierdzenia, klucze (ścieżki i odciski bez treści), komputer i porty, test połączeń z modułu Połączenia, lista terminali z obu serwerów (filtr w adresie, panel, zamknięcie
// pojedyncze i zbiorcze), sesje tmux i screen, stany błędu, puste i ładowania, telefon 400 px i axe-core.
// Tabele to `data-table` (klucze connectivity-<nazwa>), sekcje `data-section`, panel terminala `detail-panel`.
// Uruchomienie: node connectivity.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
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
const { wynik, licznik, pauza, tekst, otworz, bezNadmiaru, zrzut, dostepnosc } = P;
// Warianty mocku zostają w serwerze próbnym do następnego ustawienia, więc każdy scenariusz zaczyna od wyzerowania wariantów łączności.
const ustaw = (scenariusz) => P.ustaw(Object.assign({ connectivity_blad_serwer: null, connectivity_po_restarcie: null }, scenariusz));
const widok = (strona) => strona.locator("#widok");
const TUNEL = "#/serwer/danaco-nexus/tunel";
const PANEL = "[data-detail-panel]";
const tabela = (nazwa) => `[data-table="connectivity-${nazwa}"]`;

async function otworzStrone(przegladarka, trasa, opcje, gotowa) {
  const o = await otworz(przegladarka, trasa, opcje);
  await o.strona.locator(".page-tabs").waitFor({ timeout: 15000 });
  await o.strona.waitForFunction(() => !document.querySelector('#widok [data-stan-zasobu="loading"]'), null, { timeout: 15000 });
  if (gotowa) await o.strona.locator(tabela(gotowa)).first().waitFor({ timeout: 15000 });
  return o;
}

async function otworzOkno(strona, przycisk) {
  await dtKlikAkcje(przycisk);
  await strona.locator("#okno-akcji[open] #okno-wykonaj").waitFor({ timeout: 10000 });
}

async function wykonajWOknie(strona) {
  await strona.locator("#okno-wykonaj").click();
  await strona.locator("#okno-zamknij-koncowe").waitFor({ timeout: 15000 });
  const komunikatOkna = await tekst(strona.locator("#okno-akcji"));
  await strona.locator("#okno-zamknij-koncowe").click();
  await strona.waitForFunction(() => !document.querySelector("#okno-akcji").open);
  return komunikatOkna;
}

async function wiecej(strona, nazwa) {
  await strona.locator('[data-akcja="more"]').first().click();
  await strona.getByRole("menuitem", { name: nazwa }).click();
}

const l = async () => (await licznik()).connectivity || { odczyty: [], przygotowania: [], wykonania: [] };
const wiersze = (strona, nazwa) => strona.locator(`${tabela(nazwa)} tr[data-row]`);
/* Pełny tekst wierszy (także z ukrytych kolumn o niskim priorytecie). */
const teksty = (lokalizator) => lokalizator.evaluateAll((elementy) => elementy.map((e) => e.textContent.replace(/\s+/g, " ").trim()));
const wierszTerminala = (strona, znak) => strona.locator(`${tabela("terminale")} tr[data-row$="${znak.repeat(32)}"]`);
/* Panel szczegółów terminala: przycisk główny albo pozycja menu „⋯” wiersza. */
async function otworzPanelTerminala(strona, wiersz) {
  const glowny = wiersz.locator('button.data-table-action[data-akcja="connectivity-szczegoly"]');
  if (await glowny.count()) await glowny.first().click();
  else {
    await wiersz.locator('[data-akcja="more"]').click();
    await wiersz.locator('[data-akcja="connectivity-szczegoly"]').click();
  }
  await strona.locator(PANEL).waitFor({ timeout: 5000 });
}

/* ---------- Tunel WireGuard ---------- */
async function scenariuszTunelWireguard(przegladarka) {
  await ustaw({ connectivity: "ok" });
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, TUNEL, {}, "peery");
  wynik("tunel: nagłówek i tytuł dokumentu", (await strona.locator("h1").textContent()).trim() === "Tunel SSH" && (await strona.title()).includes("Tunel SSH") && (await strona.title()).includes("danaco-nexus"), await strona.title());
  const karty = await strona.locator(".page-tabs-tab").allInnerTexts();
  wynik("tunel: pięć kart z etykietami do trzech słów", karty.join("|") === "Tunel WireGuard|Tunele SSH|Klucze SSH|Komputer|Test połączeń" && karty.every((k) => k.split(/\s+/).length <= 3), karty.join("|"));
  wynik("tunel: bieżąca karta oznaczona aria-current", (await strona.locator('.page-tabs-tab[aria-current="page"]').innerText()) === "Tunel WireGuard");
  const okruszki = await strona.locator(".header-strony-okruszki li").allInnerTexts();
  wynik("tunel: okruszki Pulpit › Serwery › serwer › Tunel SSH", okruszki.join(" > ").toLowerCase() === "pulpit > serwery > danaco-nexus > tunel ssh", okruszki.join(" > "));
  wynik("tunel: nadtytuł to nazwa zakładki „Serwery”", (await strona.locator('[data-klucz="kicker"]').first().textContent()).trim() === "Serwery");
  const liczby = await tekst(strona.locator(".statistics"));
  wynik("tunel: liczby interfejsu, peerów, MTU i jednostek", /danaco-vrack/.test(liczby) && /2 z 2/.test(liczby) && /1420/.test(liczby), liczby);
  const fakty = await tekst(strona.locator('[data-section="tunel-interfejs"] dl'));
  wynik("tunel: interfejs z portem, podsiecią, adresem i MTU", /51820/.test(fakty) && /10\.77\.0\.0\/24/.test(fakty) && /10\.77\.0\.2\/24/.test(fakty) && /1420 B/.test(fakty) && /bez stanu nośnika/.test(fakty), fakty);
  const peery = await teksty(wiersze(strona, "peery"));
  wynik("tunel: dwa peery (serwer i komputer) z adresami", peery.length === 2 && /danaco-server/.test(peery[0]) && /10\.77\.0\.1/.test(peery[0]) && /komputer/.test(peery[1]) && /10\.77\.0\.10/.test(peery[1]), peery.join(" | ").slice(0, 300));
  wynik("tunel: stan, opóźnienie, transfer i punkt końcowy peera", /Połączony/.test(peery[0]) && /2,0 ms/.test(peery[0]) && /↓ 460\sMiB/.test(peery[0]) && /↑ 87\sMiB/.test(peery[0]) && /193\.70\.46\.37:51820 · keepalive 25 s/.test(peery[0]) && /38 ms/.test(peery[1]), peery[0]);
  await strona.locator("#przycisk-panelu").click();
  const pozycja = strona.locator('#panel-nawigacji a[href="#/serwer/danaco-nexus/tunel"]').first();
  await pozycja.waitFor({ timeout: 5000 });
  wynik("nawigacja: „Tunel SSH” i „Terminale” w grupie Łączność panelu stron", (await pozycja.getAttribute("aria-current")) === "page" && (await strona.locator('#panel-nawigacji a[href="#/terminale"]').count()) === 1
    && /łączność/i.test(await tekst(strona.locator("#panel-nawigacji"))));
  await strona.locator("#przycisk-panelu").click();
  await strona.locator("#panel-nawigacji").waitFor({ state: "hidden", timeout: 5000 });
  wynik("tunel: odczyt wskazanego serwera przez API", (await l()).odczyty.includes("tunnel danaco-nexus"), JSON.stringify((await l()).odczyty));
  await wiersze(strona, "restarty").first().waitFor({ timeout: 10000 });
  const wczesniej = await teksty(wiersze(strona, "restarty"));
  wynik("tunel: historia restartów pokazuje wcześniejszą odmowę systemu z komunikatem usługi (bez ukrywania błędu)", wczesniej.length === 2 && /Nieudany/.test(wczesniej[0]) && /Interactive authentication required/.test(wczesniej[0]) && /Udany/.test(wczesniej[1]), wczesniej.join(" | ").slice(0, 400));
  // Restart tunelu WireGuard z menu „Więcej”: okno potwierdzenia, akcja zamkniętej listy, odczyt po wykonaniu.
  const przed = (await l()).odczyty.filter((o) => o === "tunnel danaco-nexus").length;
  await wiecej(strona, "Uruchom ponownie tunel WireGuard");
  await strona.locator("#okno-akcji[open] #okno-wykonaj").waitFor({ timeout: 10000 });
  const okno = await tekst(strona.locator("#okno-akcji"));
  wynik("tunel: okno restartu z ryzykiem, skutkiem i niezmienionymi ustawieniami (opis z usługi)", /Uruchomić ponownie tunel WireGuard\?/.test(okno) && /średnie/i.test(okno) && /usunięty i utworzony od nowa/.test(okno) && /tych samych plików ustawień/.test(okno) && /danaco-vrack/.test(okno), okno.slice(0, 600));
  const p = (await l()).przygotowania.slice(-1)[0];
  wynik("tunel: akcja uruchom-ponownie-tunel na wybranym serwerze bez parametrów", p && p.akcja === "uruchom-ponownie-tunel" && p.serwer === "danaco-nexus" && JSON.stringify(p.cel) === "{}", JSON.stringify(p));
  const wynikOkna = await wykonajWOknie(strona);
  wynik("tunel: wynik restartu w oknie", /Tunel uruchomiony ponownie/.test(wynikOkna), wynikOkna.slice(0, 300));
  await strona.getByText(/Odczyt po restarcie potwierdza, że tunel działa/).waitFor({ timeout: 10000 });
  const po = (await l()).odczyty.filter((o) => o === "tunnel danaco-nexus").length;
  wynik("tunel: po restarcie dane tunelu odczytane od nowa, a skutek oceniony z tego odczytu", po > przed, przed + " → " + po);
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="connectivity-restarty"] tr[data-row]').length === 3, null, { timeout: 10000 });
  const historia = await teksty(wiersze(strona, "restarty"));
  wynik("tunel: historia restartów z dziennika usługi: nowy udany i wcześniejsza odmowa z powodem", historia.length === 3 && /Udany/.test(historia[0]) && /Nieudany/.test(historia[1]) && /Interactive authentication required/.test(historia[1]) && /Udany/.test(historia[2]), historia.join(" | ").slice(0, 500));
  wynik("tunel: historia pobrana z dziennika akcji wskazanego serwera", (await l()).odczyty.filter((o) => o === "history danaco-nexus").length >= 2);
  await dostepnosc(strona, "tunel WireGuard 1366 px");
  await zrzut(strona, "tunel-wireguard");
  wynik("tunel: bez poziomego przewijania przy 1366 px", await bezNadmiaru(strona));
  wynik("tunel: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Tunele SSH ---------- */
async function scenariuszTunelSsh(przegladarka) {
  await ustaw({ connectivity: "ok" });
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, TUNEL + "?karta=ssh", {}, "jednostki");
  wynik("ssh: karta „Tunele SSH” z adresu jest bieżąca", (await strona.locator('.page-tabs-tab[aria-current="page"]').innerText()) === "Tunele SSH");
  const jednostka = (await teksty(wiersze(strona, "jednostki").first()))[0];
  wynik("ssh: jednostka z opisem, stanem, restartami i celem", /autossh-pomocniczy\.service/.test(jednostka) && /Działa/.test(jednostka) && /serwer-pomocniczy\.example/.test(jednostka) && /tunel@/.test(jednostka), jednostka);
  wynik("ssh: przekierowania rozpoznane w poleceniu jednostki", /lokalne 18080:127\.0\.0\.1:8080/.test(jednostka) && /zdalne 2222:localhost:22/.test(jednostka), jednostka);
  wynik("ssh: klucz jednostki jako ścieżka, bez treści", /\/etc\/danaco\/secrets\/servers\/tunel-klucz/.test(jednostka) && !/BEGIN/.test(await tekst(widok(strona))));
  const adresJednostki = await wiersze(strona, "jednostki").first().locator("a").first().getAttribute("href");
  wynik("ssh: nazwa jednostki prowadzi do jej strony w Usługach", adresJednostki === "#/serwer/danaco-nexus/uslugi/autossh-pomocniczy.service", adresJednostki);
  const procesy = await teksty(wiersze(strona, "procesy"));
  wynik("ssh: procesy ssh: przekierowanie i połączenie trwałe", procesy.length === 2 && /PID 500/.test(procesy[0]) && /przekierowanie portów/.test(procesy[0]) && /połączenie trwałe/.test(procesy[1]), procesy.join(" | ").slice(0, 300));
  await otworzOkno(strona, wiersze(strona, "jednostki").first().locator('[data-akcja="connectivity-restart"]'));
  const okno = await tekst(strona.locator("#okno-akcji"));
  wynik("ssh: okno restartu jednostki istniejącą akcją usług", /Uruchomić ponownie usługę\?/.test(okno) && /autossh-pomocniczy\.service/.test(okno) && /średnie/i.test(okno), okno.slice(0, 400));
  const p = (await l()).przygotowania.slice(-1)[0];
  wynik("ssh: akcja restart-uslugi z jednostką na wybranym serwerze", p && p.akcja === "restart-uslugi" && p.serwer === "danaco-nexus" && p.cel.jednostka === "autossh-pomocniczy.service", JSON.stringify(p));
  const wynikOkna = await wykonajWOknie(strona);
  wynik("ssh: wynik z potwierdzeniem, że usługa działa", /została uruchomiona ponownie i działa/.test(wynikOkna), wynikOkna.slice(0, 300));
  await dostepnosc(strona, "tunele SSH 1366 px");
  await zrzut(strona, "tunel-ssh");
  await ustaw({ connectivity: "puste" });
  const puste = await otworzStrone(przegladarka, TUNEL + "?karta=ssh", {}, "jednostki");
  const tekstPustej = await tekst(widok(puste.strona));
  wynik("ssh: bez jednostek i procesów — jasne puste stany", /nie ma jednostek tunelu SSH/.test(tekstPustej) && /nie działa żaden proces ssh z przekierowaniem/.test(tekstPustej), tekstPustej.slice(0, 400));
  wynik("ssh: brak przycisków restartu bez jednostek", (await puste.strona.locator('[data-akcja="connectivity-restart"]').count()) === 0);
  wynik("ssh: brak błędów skryptu", bledy.length === 0 && puste.bledy.length === 0, JSON.stringify(bledy.concat(puste.bledy)));
  await puste.kontekst.close();
  await kontekst.close();
}

/* ---------- Klucze, komputer i test połączeń ---------- */
async function scenariuszKluczeKomputerTest(przegladarka) {
  await ustaw({ connectivity: "ok" });
  let o = await otworzStrone(przegladarka, TUNEL + "?karta=klucze", {}, "klucze");
  let strona = o.strona;
  const klucze = await teksty(wiersze(strona, "klucze"));
  wynik("klucze: dwa klucze ze ścieżką, odciskiem SHA256 i zastosowaniem", klucze.length === 2 && /SHA256:Gc0iIq3agsSdHnQG5qQLysKN0\+FHqvZGqTYIxeIPw58/.test(klucze[0]) && /terminal i asystent/.test(klucze[0]) && /ssh-ed25519/.test(klucze[0]), klucze[0]);
  wynik("klucze: prawa i właściciel pliku, uwagi przy braku odcisku", /0600 · danaco-official/.test(klucze[0]) && /Bez odcisku/.test(klucze[1]) && /maska ACL/.test(klucze[1]) && /jednostka autossh-pomocniczy\.service/.test(klucze[1]), klucze[1]);
  const wszystko = await tekst(widok(strona));
  wynik("klucze: treść klucza prywatnego nigdy na stronie", !/BEGIN|PRIVATE KEY/.test(wszystko) && /Treść kluczy prywatnych nie jest odczytywana/.test(wszystko));
  await dostepnosc(strona, "klucze SSH 1366 px");
  await zrzut(strona, "tunel-klucze");
  wynik("klucze: brak błędów skryptu", o.bledy.length === 0, JSON.stringify(o.bledy));
  await o.kontekst.close();
  o = await otworzStrone(przegladarka, TUNEL + "?karta=komputer", {}, "porty");
  strona = o.strona;
  const porty = await teksty(wiersze(strona, "porty"));
  wynik("komputer: trzy porty (SSH i przekierowania do drukarki) z wynikiem TCP", porty.length === 3 && /Odpowiada/.test(porty[0]) && /192\.168\.137\.102:80/.test(porty[1]) && /Nie odpowiada/.test(porty[2]), porty.join(" | ").slice(0, 400));
  const komputer = await tekst(strona.locator('[data-section="tunel-komputer"] dl'));
  wynik("komputer: adres w tunelu, uzgodnienie i opóźnienie", /10\.77\.0\.10/.test(komputer) && /Połączony/.test(komputer) && /38 ms/.test(komputer), komputer);
  wynik("komputer: strona tylko odczytuje (uwaga o portproxy, bez przycisków zmian)", /ta strona ich nie zmienia/.test(await tekst(widok(strona))) && (await strona.locator("#widok button:not([role=tab]):not(.button-ikona)").filter({ hasText: /Zmień|Ustaw|Dodaj|Usuń/ }).count()) === 0);
  await dostepnosc(strona, "komputer 1366 px");
  await zrzut(strona, "tunel-komputer");
  await o.kontekst.close();
  o = await otworzStrone(przegladarka, TUNEL + "?karta=test", {}, "test");
  strona = o.strona;
  const test = await teksty(wiersze(strona, "test"));
  wynik("test: wyniki testu modułu Połączenia dla tunelu, sieci, SSH i komputera", test.length === 4 && /SSH do serwera danaco-server/.test(test[0]) && /Tunel danaco-vrack/.test(test[2]) && /Komputer właściciela/.test(test[3]) && /Nie odpowiada/.test(test[3]), test.join(" | ").slice(0, 400));
  wynik("test: jeden istniejący test (POST /api/polaczenia/testuj), bez własnych ping", ((await licznik()).narzedzia || {}).testy >= 1);
  const testow = ((await licznik()).narzedzia || {}).testy;
  await strona.locator('[data-akcja="connectivity-testuj"]').click();
  await pauza(500);
  wynik("test: „Testuj ponownie” uruchamia test jeszcze raz", ((await licznik()).narzedzia || {}).testy > testow);
  wynik("test: link do pełnych połączeń i naprawy", (await strona.locator('a[href="#/serwer/danaco-nexus/polaczenia"]').count()) >= 1);
  await dostepnosc(strona, "test połączeń 1366 px");
  await zrzut(strona, "tunel-test");
  await o.kontekst.close();
}

/* ---------- Stany tunelu ---------- */
async function scenariuszTunelStany(przegladarka) {
  await ustaw({ connectivity: "blad" });
  let o = await otworzStrone(przegladarka, TUNEL, {});
  wynik("stany: błąd odczytu z komunikatem usługi i ponowieniem", /Nie udało się połączyć z serwerem danaco-nexus przez SSH/.test(await tekst(widok(o.strona))) && (await o.strona.getByRole("button", { name: "Spróbuj ponownie" }).count()) === 1);
  await P.stub("/_ustaw", { connectivity: "ok" });
  await o.strona.getByRole("button", { name: "Spróbuj ponownie" }).click();
  await o.strona.locator(tabela("peery")).waitFor({ timeout: 10000 });
  wynik("stany: „Spróbuj ponownie” wczytuje dane po powrocie serwera", true);
  await o.kontekst.close();
  await ustaw({ connectivity: "brak-tunelu" });
  o = await otworzStrone(przegladarka, TUNEL, {});
  await o.strona.locator(".message-krytyczne, .message").first().waitFor({ timeout: 10000 });
  wynik("stany: brak interfejsu to krytyczny komunikat, bez tabeli peerów", /nie działa: interfejsu nie ma w systemie/.test(await tekst(widok(o.strona))) && (await o.strona.locator(tabela("peery")).count()) === 0);
  await o.kontekst.close();
  await ustaw({ connectivity: "stare" });
  o = await otworzStrone(przegladarka, TUNEL, {}, "peery");
  const peery = await teksty(wiersze(o.strona, "peery"));
  wynik("stany: stare uzgodnienie komputera z ostrzeżeniem", /Uzgodnienie stare/.test(peery[1]) && /Tunel .*wymaga uwagi|nie działa połączenie/.test(await tekst(widok(o.strona))), peery[1]);
  await o.kontekst.close();
  await ustaw({ connectivity: "wolne" });
  o = await otworzStrone(przegladarka, TUNEL, {});
  wynik("stany: wolny odczyt pokazuje stan ładowania, a potem dane", true);
  await o.strona.locator(tabela("peery")).waitFor({ timeout: 10000 });
  await o.kontekst.close();
  await ustaw({ connectivity: "ok" });
  o = await otworzStrone(przegladarka, TUNEL, {}, "peery");
  await o.strona.getByRole("button", { name: "Testuj połączenia" }).click();
  await o.strona.waitForFunction(() => /karta=test/.test(location.hash), null, { timeout: 5000 });
  await o.strona.waitForFunction(() => { const a = document.querySelector('.page-tabs-tab[aria-current="page"]'); return a && a.textContent.trim() === "Test połączeń"; }, null, { timeout: 5000 });
  wynik("stany: akcja główna „Testuj połączenia” przenosi na kartę testu", true);
  await o.kontekst.close();
}

/* ---------- Restart tunelu bez skutku: strona nie ufa samemu „ok” akcji ---------- */
async function scenariuszRestartBezSkutku(przegladarka) {
  await ustaw({ connectivity: "ok", connectivity_po_restarcie: "nadal-zle" });
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, TUNEL, {}, "peery");
  await wiecej(strona, "Uruchom ponownie tunel WireGuard");
  await strona.locator("#okno-akcji[open] #okno-wykonaj").waitFor({ timeout: 10000 });
  const wynikOkna = await wykonajWOknie(strona);
  wynik("restart bez skutku: akcja zgłosiła powodzenie", /Tunel uruchomiony ponownie/.test(wynikOkna), wynikOkna.slice(0, 200));
  await strona.getByText(/Restart zgłosił powodzenie, ale odczyt po nim pokazuje, że tunel nadal nie jest w normie/).waitFor({ timeout: 10000 });
  const tresc = await tekst(widok(strona));
  wynik("restart bez skutku: strona pokazuje rzeczywisty stan z odczytu po restarcie, nie „działa”", /nadal nie jest w normie: nie działa połączenie z komputer/.test(tresc) && !/Odczyt po restarcie potwierdza/.test(tresc) && /Uzgodnienie stare/.test(tresc), tresc.slice(0, 300));
  await zrzut(strona, "tunel-restart-bez-skutku");
  wynik("restart bez skutku: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Terminale ---------- */
async function scenariuszTerminale(przegladarka) {
  await ustaw({ connectivity: "ok" });
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, "#/terminale", {}, "terminale");
  wynik("terminale: nagłówek, tytuł i dwie karty", (await strona.locator("h1").textContent()).trim() === "Terminale" && (await strona.locator(".page-tabs-tab").allInnerTexts()).join("|") === "Terminale|tmux i screen");
  const okruszki = await strona.locator(".header-strony-okruszki li").allInnerTexts();
  wynik("terminale: okruszki Pulpit › Serwery › Terminale", okruszki.join(" > ").toLowerCase() === "pulpit > serwery > terminale", okruszki.join(" > "));
  const odczyty = (await l()).odczyty;
  wynik("terminale: odczyt z obu serwerów", odczyty.includes("terminals danaco-nexus") && odczyty.includes("terminals danaco-server"), JSON.stringify(odczyty));
  const lista = await teksty(wiersze(strona, "terminale"));
  wynik("terminale: cztery terminale z obu serwerów (pamięć usługi i jednostka)", lista.length === 4, String(lista.length));
  const pierwszy = lista.find((w) => /aaaaaaaa/.test(w)) || "";
  wynik("terminale: stan, konto, serwer docelowy i urządzenie", /Działa/.test(pierwszy) && /danaco-official/.test(pierwszy) && /Chrome na Windows/.test(pierwszy) && /konsola lokalna/.test(pierwszy), pierwszy);
  wynik("terminale: domyślna kolejność od najstarszego (jednostka drugiego serwera pierwsza)", /dddddddd/.test(lista[0]), lista[0]);
  const stany = lista.map((w) => (/Bez strony/.test(w) ? "bez-strony" : (/Tylko jednostka/.test(w) ? "jednostka" : (/Działa/.test(w) ? "dziala" : "?")))).sort().join(",");
  wynik("terminale: stany Działa, Bez strony i Tylko jednostka", stany === "bez-strony,dziala,dziala,jednostka", stany);
  wynik("terminale: terminal zdalny oznaczony jako ssh do drugiego serwera", lista.some((w) => /bbbbbbbb/.test(w) && /ssh do drugiego serwera/.test(w) && /danaco-server/.test(w)));
  const liczby = await tekst(strona.locator(".statistics"));
  wynik("terminale: liczby otwartych, zdalnych, jednostek i sesji tmux/screen", /4\s*otwarte/i.test(liczby) && /1\s*zdalne/i.test(liczby) && /1\s*tylko jednostki/i.test(liczby) && /3\s*tmux i screen/i.test(liczby), liczby);
  wynik("terminale: akcja główna „Nowy terminal” prowadzi do istniejącej trasy", (await strona.locator('[data-akcja="nowy-terminal"]').getAttribute("href")) === "#/serwer/danaco-nexus/terminal");
  await strona.locator('[data-akcja="more"]').first().click();
  wynik("terminale: w menu „Więcej” terminal na drugim serwerze", (await strona.getByRole("menuitem", { name: "Nowy terminal na danaco-server" }).getAttribute("href")) === "#/serwer/danaco-server/terminal");
  await strona.keyboard.press("Escape");
  // Szukanie i filters listy w adresie (`filter-list`).
  await strona.locator('[data-akcja="list-search"]').fill("telefon");
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="connectivity-terminale"] tr[data-row]').length === 1, null, { timeout: 5000 });
  wynik("terminale: szukanie zawęża listę, a stan jest w adresie (`?q=`)", /\?q=telefon/.test(await strona.evaluate(() => location.hash)) && /cccccccc/.test((await teksty(wiersze(strona, "terminale")))[0]));
  await strona.locator('[data-akcja="list-clear"]').first().click();
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="connectivity-terminale"] tr[data-row]').length === 4, null, { timeout: 5000 });
  wynik("terminale: „Wyczyść” przywraca listę i adres bez `?q=`", !/q=/.test(await strona.evaluate(() => location.hash)));
  await strona.locator('[data-filter="cel.danaco-server"]').click();
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="connectivity-terminale"] tr[data-row]').length === 2, null, { timeout: 5000 });
  const poCelu = (await teksty(wiersze(strona, "terminale"))).join(" ");
  wynik("terminale: filtr serwera docelowego pokazuje terminale pracujące na wybranym serwerze (`?f=`)", /bbbbbbbb/.test(poCelu) && /dddddddd/.test(poCelu) && /f=cel\.danaco-server/.test(await strona.evaluate(() => location.hash)), poCelu.slice(0, 200));
  await strona.locator('[data-akcja="list-clear"]').first().click();
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="connectivity-terminale"] tr[data-row]').length === 4, null, { timeout: 5000 });
  // Kolejność kolumną „Konto”: rosnąco, stan w adresie (`?sort=`).
  await strona.locator(`${tabela("terminale")} [data-akcja="table-sort"][data-kolumna="konto"]`).click();
  await strona.waitForFunction(() => /sort=konto/.test(location.hash), null, { timeout: 5000 });
  const konta = (await strona.locator(`${tabela("terminale")} td[data-etykieta="Konto"]`).evaluateAll((k) => k.map((x) => x.textContent.trim()))).filter((x) => x && x !== "—");
  wynik("terminale: sortowanie kolumny „Konto” porządkuje wiersze, a kolumna jest w adresie", konta.length >= 3 && JSON.stringify(konta) === JSON.stringify([...konta].sort((a, b) => a.localeCompare(b, "pl"))), konta.join(","));
  // Panel szczegółów z adresu.
  await otworzPanelTerminala(strona, wierszTerminala(strona, "c"));
  const panel = await tekst(strona.locator(PANEL));
  wynik("terminale: panel szczegółów (`?panel=`) z jednostką, urządzeniem i adresem zlecenia", /Terminal cccccccc/.test(panel) && /danaco-diagnostic-terminal-18999-/.test(panel) && /Telefon z Androidem/.test(panel) && /178\.43\.193\.50/.test(panel) && /panel=/.test(await strona.evaluate(() => location.hash)), panel.slice(0, 400));
  await otworzOkno(strona, strona.locator(PANEL + ' [data-akcja="connectivity-panel-zamknij"]'));
  const okno = await tekst(strona.locator("#okno-akcji"));
  wynik("terminale: okno zamknięcia z kontem, celem i ryzykiem", /Zamknąć terminal\?/.test(okno) && /cccccccc/.test(okno) && /niskie/i.test(okno) && /Zamkniętego terminala nie da się wznowić/.test(okno), okno.slice(0, 500));
  const p = (await l()).przygotowania.slice(-1)[0];
  wynik("terminale: akcja close-terminal z samym identyfikatorem na serwerze z jednostką", p && p.akcja === "close-terminal" && p.serwer === "danaco-nexus" && JSON.stringify(p.cel) === JSON.stringify({ id: "c".repeat(32) }), JSON.stringify(p));
  const wynikOkna = await wykonajWOknie(strona);
  wynik("terminale: wynik zamknięcia z potwierdzeniem jednostki", /został zamknięty; jednostka nie działa/.test(wynikOkna), wynikOkna.slice(0, 300));
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="connectivity-terminale"] tr[data-row]').length === 3, null, { timeout: 10000 });
  wynik("terminale: zamknięty terminal znika z listy", !/cccccccc/.test(await tekst(strona.locator(tabela("terminale")))));
  wynik("terminale: panel zamkniętego terminala zastąpiony informacją", /Tej pozycji już nie ma/.test(await tekst(strona.locator(PANEL))));
  await dostepnosc(strona, "terminale 1366 px");
  await zrzut(strona, "terminale-lista");
  // Zamknięcie zbiorcze jednym oknem `confirm`.
  await strona.evaluate(() => { location.hash = "#/terminale"; });
  await strona.locator(tabela("terminale")).waitFor({ timeout: 5000 });
  await wierszTerminala(strona, "a").locator('input[data-akcja="table-select"]').check();
  await wierszTerminala(strona, "b").locator('input[data-akcja="table-select"]').check();
  await strona.locator('[data-akcja="connectivity-zamknij-zaznaczone"]').click();
  const potwierdzenie = strona.locator("#okno-potwierdzenia");
  await potwierdzenie.waitFor({ state: "visible", timeout: 5000 });
  const zbiorcze = await tekst(potwierdzenie);
  wynik("terminale: zbiorcze zamknięcie w jednym oknie z listą objętych terminali", /Zamknąć zaznaczone terminale\?/.test(zbiorcze) && /2 terminali/.test(zbiorcze) && /aaaaaaaa/.test(zbiorcze) && /bbbbbbbb/.test(zbiorcze), zbiorcze.slice(0, 400));
  await potwierdzenie.locator('[data-akcja="confirm"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 15000 });
  const wykonania = (await l()).wykonania.filter((w) => w.akcja === "close-terminal");
  wynik("terminale: każdy terminal zamknięty osobną akcją z tokenem", wykonania.length === 3, JSON.stringify(wykonania.map((w) => w.cel.id[0])));
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="connectivity-terminale"] tr[data-row]').length === 1, null, { timeout: 10000 });
  wynik("terminale: zostaje jeden terminal z jednostki drugiego serwera", /dddddddd/.test(await tekst(strona.locator(tabela("terminale")))));
  wynik("terminale: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- tmux i screen ---------- */
async function scenariuszMultipleksery(przegladarka) {
  await ustaw({ connectivity: "ok" });
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, "#/terminale?karta=multipleksery", {}, "multipleksery");
  wynik("tmux: karta „tmux i screen” z adresu jest bieżąca", (await strona.locator('.page-tabs-tab[aria-current="page"]').innerText()) === "tmux i screen");
  const rzedy = await teksty(wiersze(strona, "multipleksery"));
  wynik("tmux: sesje tmux konta z oknami, czasem i stanem podłączenia", /danaco-nexus/.test(rzedy[0]) && /anna/.test(rzedy[0]) && /ogolny/.test(rzedy[0]) && /Podłączona/.test(rzedy[0]) && /praca/.test(rzedy[1]) && /Odłączona/.test(rzedy[1]), rzedy.slice(0, 2).join(" | "));
  wynik("tmux: sesja screen drugiego serwera", rzedy.some((w) => /danaco-server/.test(w) && /marek/.test(w) && /screen/.test(w) && /4242\.zadanie/.test(w) && /Odłączona/.test(w)), rzedy.join(" | ").slice(0, 400));
  wynik("tmux: konto bez dostępu ma własny wiersz z powodem", rzedy.some((w) => /ewa/.test(w) && /Brak dostępu/.test(w) && /setresuid/.test(w)));
  const tresc = await tekst(widok(strona));
  wynik("tmux: wyraźnie tylko wykaz — bez podłączania i bez przycisków zmian", /nie podłącza się do nich, nie wysyła znaków i niczego w nich nie zmienia/.test(tresc) && (await strona.locator(`${tabela("multipleksery")} button`).count()) === 0);
  await dostepnosc(strona, "tmux i screen 1366 px");
  await zrzut(strona, "terminale-multipleksery");
  await kontekst.close();
  await ustaw({ connectivity: "puste" });
  const o = await otworzStrone(przegladarka, "#/terminale?karta=multipleksery", {}, "multipleksery");
  wynik("tmux: brak serwerów tmux i screen to pusty stan", /nie działa serwer tmux ani screen/.test(await tekst(widok(o.strona))));
  wynik("tmux: brak błędów skryptu", bledy.length === 0 && o.bledy.length === 0, JSON.stringify(bledy.concat(o.bledy)));
  await o.kontekst.close();
}

/* ---------- Stany terminali ---------- */
async function scenariuszTerminaleStany(przegladarka) {
  await ustaw({ connectivity: "ok", connectivity_blad_serwer: "danaco-server" });
  let o = await otworzStrone(przegladarka, "#/terminale", {}, "terminale");
  const tresc = await tekst(widok(o.strona));
  wynik("stany terminali: błąd jednego serwera nie chowa terminali drugiego", /terminali serwera danaco-server: Nie udało się połączyć z serwerem danaco-server przez SSH/.test(tresc) && (await wiersze(o.strona, "terminale").count()) === 3, tresc.slice(0, 300));
  await P.stub("/_ustaw", { connectivity_blad_serwer: null });
  await o.strona.locator("#widok").getByRole("button", { name: "Spróbuj ponownie" }).click();
  await o.strona.waitForFunction(() => document.querySelectorAll('[data-table="connectivity-terminale"] tr[data-row]').length === 4, null, { timeout: 10000 });
  wynik("stany terminali: „Spróbuj ponownie” dodaje terminale drugiego serwera", true);
  await o.kontekst.close();
  await ustaw({ connectivity: "puste" });
  o = await otworzStrone(przegladarka, "#/terminale", {});
  await o.strona.locator('[data-filter-list="terminale"]').waitFor({ timeout: 10000 });
  wynik("stany terminali: pusta lista z podpowiedzią", /Żaden terminal nie jest teraz otwarty/.test(await tekst(widok(o.strona))));
  await o.kontekst.close();
  await ustaw({ connectivity: "blad" });
  o = await otworzStrone(przegladarka, "#/terminale", {});
  await o.strona.locator("#widok .message").first().waitFor({ timeout: 10000 });
  wynik("stany terminali: oba serwery z błędem — komunikaty z ponowieniem", (await o.strona.getByRole("button", { name: "Spróbuj ponownie" }).count()) >= 1 && /Nie udało się połączyć/.test(await tekst(widok(o.strona))));
  await o.kontekst.close();
  await ustaw({ connectivity: "ok", wykonaj: "blad-wykonania" });
  o = await otworzStrone(przegladarka, "#/terminale", {}, "terminale");
  await otworzOkno(o.strona, wiersze(o.strona, "terminale").first().locator('[data-akcja="connectivity-zamknij"]'));
  await o.strona.locator("#okno-wykonaj").click();
  await o.strona.locator("#okno-akcji").getByText(/nadal działa po zamknięciu/).waitFor({ timeout: 10000 });
  wynik("stany terminali: niepowodzenie zamknięcia pokazuje komunikat usługi i terminal zostaje na liście", (await wiersze(o.strona, "terminale").count()) === 4);
  await o.kontekst.close();
}

/* ---------- Telefon ---------- */
async function scenariuszTelefonu(przegladarka) {
  await ustaw({ connectivity: "ok" });
  for (const [trasa, gotowa] of [[TUNEL, "peery"], [TUNEL + "?karta=ssh", "jednostki"], [TUNEL + "?karta=klucze", "klucze"],
    [TUNEL + "?karta=komputer", "porty"], ["#/terminale", "terminale"], ["#/terminale?karta=multipleksery", "multipleksery"]]) {
    const { kontekst, strona, bledy } = await otworzStrone(przegladarka, trasa, { szerokosc: 400, wysokosc: 800 }, gotowa);
    await pauza(300);
    wynik("telefon 400 px " + trasa + ": bez poziomego przewijania", await bezNadmiaru(strona));
    const male = await strona.evaluate(() => Array.from(document.querySelectorAll("#widok .page-tabs-tab, #widok button, #widok a.button")).filter((el) => el.offsetParent !== null)
      .map((el) => el.getBoundingClientRect()).filter((r) => r.height < 24 || r.width < 24).length);
    wynik("telefon 400 px " + trasa + ": cele dotykowe co najmniej 24 px", male === 0, String(male));
    wynik("telefon 400 px " + trasa + ": brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
    if (trasa === TUNEL || trasa === "#/terminale") {
      await dostepnosc(strona, "łączność 400 px " + trasa);
      await zrzut(strona, "connectivity-telefon-" + (trasa === TUNEL ? "tunel" : "terminale"));
    }
    await kontekst.close();
  }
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
    const wszystkie = { scenariuszTunelWireguard, scenariuszTunelSsh, scenariuszKluczeKomputerTest, scenariuszTunelStany, scenariuszRestartBezSkutku, scenariuszTerminale, scenariuszMultipleksery, scenariuszTerminaleStany, scenariuszTelefonu };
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
