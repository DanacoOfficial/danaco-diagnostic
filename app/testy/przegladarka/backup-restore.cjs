// Scenariusze strony Przywracanie (`#/przywracanie`) i bloków obszaru Kopie zapasowe w prawdziwej przeglądarce na serwerze próbnym API z mockiem `stub-backup-restore.cjs`:
// pakiet na żądanie i temat Utrzymanie w nawigacji, karta Kopie (zadania z „Uruchom kopię teraz”, źródła, macierz dni, oś czasu z filtrami w adresie), Przeglądanie
// (katalogi, podgląd z ukrytymi sekretami, porównanie z obecnym plikiem, zaznaczanie wielu wpisów i jedno okno przywracania), obraz maszyny (otwieranie punktu, przywracanie na miejsce),
// Szukanie we wszystkich kopiach, Historia, bloki w obszarze Kopie zapasowe, błąd z ponowieniem, telefon 400 px i axe-core.
// Uruchomienie: node backup-restore.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenariusze.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./kolejka.cjs");
const { pomoce } = require("./pomoce-config.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const KOD_BRAK_PRZEGLADARKI = 3;
const P = pomoce(katalog, port);
const { wynik, licznik, ustaw, pauza, tekst, otworz, bezNadmiaru, zrzut, dostepnosc } = P;
const dane = JSON.parse(fs.readFileSync(path.join(katalog, "backup-restore.json"), "utf8"));
const widok = (strona) => strona.locator("#widok");
const SERWER = "danaco-nexus";
const VEEAM_PUNKT = "veeam:816bb4df-d6d7-478b-b34a-1150ac0e7861";
const punktZrodla = (zrodlo, indeks = 0) => dane.points.points.filter((p) => p.source === zrodlo)[indeks];
const adres = (karta, parametry = {}) => {
  const p = new URLSearchParams({ ...(karta && karta !== "kopie" ? { karta } : {}), ...parametry });
  return "#/przywracanie" + (p.toString() ? "?" + p.toString() : "");
};

async function otworzStrone(przegladarka, trasa, opcje) {
  const o = await otworz(przegladarka, trasa, opcje);
  await o.strona.locator(".page-tabs").waitFor({ timeout: 20000 });
  await o.strona.waitForFunction(() => !document.querySelector("#widok .ladowanie"), null, { timeout: 20000 });
  return o;
}

async function otworzOkno(strona, przycisk) {
  await przycisk.click();
  await strona.locator("#okno-akcji[open] #okno-wykonaj").waitFor({ timeout: 10000 });
}

async function wykonajWOknie(strona) {
  await strona.locator("#okno-wykonaj").click();
  await strona.locator("#okno-zamknij-koncowe").waitFor({ timeout: 15000 });
  const tresc = await tekst(strona.locator("#okno-akcji"));
  await strona.locator("#okno-zamknij-koncowe").click();
  await strona.waitForFunction(() => !document.querySelector("#okno-akcji").open);
  return tresc;
}

const czekajBezLadowania = (strona) => strona.waitForFunction(() => !document.querySelector("#widok .ladowanie"), null, { timeout: 20000 });
const url = (strona) => decodeURIComponent(strona.url().split("#")[1] || "");

/* ---------- Karta Kopie ---------- */
async function scenariuszKopii(przegladarka) {
  await ustaw({ br_montowanie: true });
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, adres("kopie"));
  wynik("kopie: nagłówek i tytuł strony", (await strona.locator("h1").textContent()).trim() === "Przywracanie" && (await strona.title()).includes("Przywracanie · Kopie"), await strona.title());
  const karty = await strona.locator(".page-tabs-tab").allInnerTexts();
  wynik("kopie: cztery karty z etykietami do trzech słów", karty.join("|") === "Kopie|Przeglądanie|Szukanie|Historia" && karty.every((k) => k.split(/\s+/).length <= 3), karty.join("|"));
  wynik("kopie: bieżąca karta oznaczona aria-current", (await strona.locator('.page-tabs-tab[aria-current="page"]').innerText()) === "Kopie");
  await strona.locator("#przycisk-panelu").click();
  const pozycja = strona.locator('#panel-nawigacji a[href="#/przywracanie"]').first();
  await pozycja.waitFor({ timeout: 5000 });
  wynik("nawigacja: „Przywracanie” w temacie Utrzymanie panelu", (await strona.locator('.panel-nawigacji-temat[data-temat="maintenance"] a[href="#/przywracanie"]').count()) === 1);
  await strona.locator("#przycisk-panelu").click();
  await strona.locator("#panel-nawigacji").waitFor({ state: "hidden", timeout: 5000 });
  const liczby = await tekst(strona.locator(".statystyki"));
  wynik("kopie: liczby (punkty, ostatnia kopia, zajęte miejsce, zadania z błędem)", /punkty kopii/i.test(liczby) && /ostatnia kopia/i.test(liczby) && /zajęte miejsce/i.test(liczby) && /1 zadania z błędem/i.test(liczby), liczby);
  const zadania = await tekst(strona.locator('section[data-klucz="blok|br-zadania"]'));
  wynik("zadania kopii: zadanie z błędem pokazuje przyczynę i przycisk uruchomienia", /danaco-aio-kopia/.test(zadania) && /kod wyjścia 3/.test(zadania) && (await strona.locator('button[data-klucz="br|zadanie|danaco-aio-kopia.timer|uruchom"]').count()) === 1, zadania.slice(0, 300));
  wynik("zadania kopii: zadania spoza kopii nie są na liście", !/danaco-kosz-czysc/.test(zadania));
  const zrodla = await tekst(strona.locator('section[data-klucz="blok|br-zrodla"]'));
  wynik("źródła: obraz maszyny i kopie plikowe z formatem i retencją", /Obraz maszyny \(Veeam\)/.test(zrodla) && /Baza Danaco AiO/.test(zrodla) && /Nextcloud danaco-core/.test(zrodla) && /pg_dump -Fc/.test(zrodla) && /retencja/i.test(zrodla), zrodla.slice(0, 300));
  wynik("źródła: obraz maszyny bez uruchamiania (zadaniem zarządza portal)", /portal kopii/.test(await tekst(strona.locator('li[data-klucz="br|zrodlo|veeam"]'))));
  const macierz = strona.locator('table.backup-restore-macierz');
  wynik("oś czasu: macierz 14 dni ze źródłem w każdym wierszu", (await macierz.locator("thead th").count()) === 15 && (await macierz.locator("tbody tr").count()) === 4, String(await macierz.locator("tbody tr").count()));
  wynik("oś czasu: dni w macierzy mają kropkę przy istniejącej kopii i kreskę przy braku", (await macierz.locator("td.backup-restore-jest").count()) >= 10 && (await macierz.locator("td.backup-restore-brak").count()) >= 10);
  const dni = await strona.locator("li.backup-restore-dzien").count();
  wynik("oś czasu: punkty pogrupowane w dni od najnowszego", dni >= 5, String(dni));
  const pierwszyPunkt = await tekst(strona.locator("li.backup-restore-punkt").first());
  wynik("oś czasu: punkt z godziną, typem i rozmiarem", /^\d\d:\d\d\s/.test(pierwszyPunkt) && /\d\s?(B|KiB|MiB|GiB)\b/.test(pierwszyPunkt) && /(Baza|Obraz|Nextcloud|pliki|Kopia)/i.test(pierwszyPunkt), pierwszyPunkt.slice(0, 200)); // najnowszy punkt zależy od pory dnia (punkty obrazu liczone od „teraz”, reszta ze stałych danych), więc nie wskazujemy konkretnego źródła
  wynik("oś czasu: uszkodzony punkt obrazu jest oznaczony i nie ma przeglądania", /Uszkodzony/.test(await tekst(strona.locator('li[data-klucz="br|punkt|veeam:dead0000-9679-4a79-938e-2e8b3bc149fc"]'))) && /Nie do przeglądania/.test(await tekst(strona.locator('li[data-klucz="br|punkt|veeam:dead0000-9679-4a79-938e-2e8b3bc149fc"]'))));
  const wszystkie = await strona.locator("li.backup-restore-punkt").count();
  await strona.locator('select[data-klucz="br|filtr|zrodlo"]').selectOption("aio-baza");
  await czekajBezLadowania(strona);
  const poZrodle = await strona.locator("li.backup-restore-punkt").count();
  wynik("filtr źródła: zostają tylko kopie tego źródła, a wybór jest w adresie", poZrodle === 5 && url(strona).includes("zrodlo=aio-baza") && poZrodle < wszystkie, poZrodle + " / " + wszystkie + " / " + url(strona));
  await strona.locator('select[data-klucz="br|filtr|okres"]').selectOption("7");
  wynik("filtr okresu: 7 dni w adresie", url(strona).includes("okres=7"), url(strona));
  await strona.locator('input[data-klucz="br|filtr|q"]').fill("nie-ma-takiej-kopii");
  await strona.locator("p.komunikat-pusty").waitFor({ timeout: 5000 });
  wynik("filtr tekstu: brak wyników mówi to wprost, tekst w adresie (?q=)", /Żadna kopia nie pasuje do filtrów/.test(await tekst(widok(strona))) && url(strona).includes("q=nie-ma-takiej-kopii"), url(strona));
  await strona.locator('a[data-klucz="br|filtr|wyczysc"]').click();
  await strona.waitForFunction((n) => document.querySelectorAll("li.backup-restore-punkt").length === n, wszystkie, { timeout: 10000 }).catch(() => null);
  wynik("filtry: „Wyczyść filtry” przywraca pełną oś czasu", (await strona.locator("li.backup-restore-punkt").count()) === wszystkie && !url(strona).includes("zrodlo="), url(strona));
  await strona.locator('button[data-klucz="br|zadanie|danaco-aio-kopia.timer|uruchom"]').click();
  await strona.locator("#okno-akcji[open] #okno-wykonaj").waitFor({ timeout: 10000 });
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("uruchom kopię teraz: istniejąca akcja zadania z oknem potwierdzenia", przygotowanie && przygotowanie.akcja === "uruchom-zadanie-teraz" && przygotowanie.cel.jednostka === "danaco-aio-kopia.timer" && /Uruchomić zadanie teraz/.test(await tekst(strona.locator("#okno-akcji"))), JSON.stringify(przygotowanie));
  await strona.locator("#okno-akcji .okno-stopka button", { hasText: "Anuluj" }).click();
  await strona.waitForFunction(() => !document.querySelector("#okno-akcji").open);
  const przyciski = await strona.locator("li.backup-restore-punkt a, li.backup-restore-punkt button").allInnerTexts();
  wynik("oś czasu: przyciski Przeglądaj i Otwórz przy punktach", przyciski.some((x) => /przeglądaj/i.test(x)) && przyciski.some((x) => /otwórz/i.test(x)), przyciski.join("|"));
  wynik("kopie: bez poziomego przewijania przy 1366 px", await bezNadmiaru(strona));
  await dostepnosc(strona, "przywracanie: kopie 1366 px");
  await zrzut(strona, "przywracanie-kopie");
  wynik("kopie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Przeglądanie kopii plikowej, podgląd, porównanie, wiele wpisów, historia ---------- */
async function scenariuszPrzegladania(przegladarka) {
  await ustaw({});
  const archiwum = punktZrodla("archiwum-testowe");
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, adres("przegladanie", { panel: archiwum.id, serwer: SERWER }));
  await strona.locator('tr[data-klucz="br|wpis|/etc"]').waitFor({ timeout: 15000 });
  const naglowek = await tekst(strona.locator('section[data-klucz="blok|br-punkt"]'));
  wynik("przeglądanie: nagłówek kopii z źródłem, datą i rozmiarem", /Archiwum katalogów/.test(naglowek) && /katalog/.test(naglowek), naglowek);
  wynik("przeglądanie: korzeń kopii z katalogami etc i home", (await strona.locator('tr[data-klucz="br|wpis|/home"]').count()) === 1 && (await strona.locator("nav.backup-restore-okruszki li").count()) === 1);
  await strona.locator('tr[data-klucz="br|wpis|/etc"] a').click();
  await strona.locator('tr[data-klucz="br|wpis|/etc/hosts"]').waitFor({ timeout: 15000 });
  wynik("przeglądanie: wejście w katalog zapisuje ścieżkę w adresie (?katalog=) i pokazuje okruszki", url(strona).includes("katalog=/etc") && (await strona.locator("nav.backup-restore-okruszki li").count()) === 2, url(strona));
  await strona.locator('button[data-klucz="br|podglad|/etc/hosts"]').click();
  await strona.locator('pre[data-klucz="br|podglad|tresc"]').waitFor({ timeout: 10000 });
  wynik("podgląd: treść pliku z kopii, rozmiar i suma SHA-256", /10\.77\.0\.1 danaco-server/.test(await tekst(strona.locator('pre[data-klucz="br|podglad|tresc"]'))) && /SHA-256/.test(await tekst(strona.locator('section[data-klucz="blok|br-podglad"]'))));
  await strona.locator('button[data-klucz="br|porownaj|/etc/hosts"]').click();
  await strona.locator('input[data-klucz="br|podglad|cel-pole"]').waitFor({ timeout: 10000 });
  wynik("porównanie: kopia bez odpowiednika prosi o wskazanie pliku", /nie ma odpowiednika/.test(await tekst(strona.locator('section[data-klucz="blok|br-podglad"]'))));
  await strona.locator('input[data-klucz="br|podglad|cel-pole"]').fill(dane.live.hosts);
  await strona.locator('section[data-klucz="blok|br-podglad"] button', { hasText: "Porównaj" }).click();
  await strona.locator('pre[data-klucz="br|roznica"]').waitFor({ timeout: 10000 });
  const roznica = await tekst(strona.locator('pre[data-klucz="br|roznica"]'));
  wynik("porównanie: różnica z obecnym plikiem (usunięte i dopisane wiersze)", /danaco-server/.test(roznica) && /danaco-nowy/.test(roznica) && (await strona.locator(".backup-restore-roznica-dodano").count()) >= 1 && (await strona.locator(".backup-restore-roznica-usunieto").count()) >= 1, roznica);
  await strona.locator('input[data-klucz="br|wybor|/etc/hosts"]').check();
  await strona.locator('input[data-klucz="br|wybor|/etc/hostname"]').check();
  await strona.locator('div[data-klucz="br|wybor-pasek"]').waitFor({ timeout: 5000 });
  wynik("zaznaczanie: pasek z liczbą wpisów, trybami i katalogiem docelowym", /Zaznaczono 2 wpisy/.test(await tekst(strona.locator('div[data-klucz="br|wybor-pasek"]'))) && (await strona.locator('input[name="br-tryb"]').count()) === 2 && (await strona.locator('input[name="br-tryb"]:checked').getAttribute("value")) === "obok");
  await strona.locator('input[data-klucz="br|katalog-docelowy"]').fill("/tmp/odzysk");
  await otworzOkno(strona, strona.locator('button[data-klucz="br|przywroc-zaznaczone"]'));
  const cel = (await licznik()).przygotowaniaPrzywracania.at(-1);
  wynik("przywracanie: jedno okno dla dwóch wpisów, cel z punktem, ścieżkami, trybem i katalogiem", cel.paths.length === 2 && cel.mode === "obok" && cel.directory === "/tmp/odzysk" && cel.point === archiwum.id, JSON.stringify(cel));
  const okno = await tekst(strona.locator("#okno-akcji"));
  wynik("przywracanie: okno opisuje skutek, ryzyko niskie i cofnięcie", /Przywrócić 2 wpisów z kopii/.test(okno) && /Niskie ryzyko|niskie/i.test(okno) && /przywrocone/.test(okno) && /Nic nie jest nadpisywane/.test(okno), okno.slice(0, 400));
  const koniec = await wykonajWOknie(strona);
  wynik("przywracanie: wynik z liczbą wpisów i sumą kontrolną", /Przywrócono 2 wpisów/.test(koniec) && /SHA-256/.test(koniec), koniec.slice(0, 300));
  wynik("przywracanie: po sukcesie zaznaczenie jest czyszczone", (await strona.locator('div[data-klucz="br|wybor-pasek"]').count()) === 0);
  await strona.locator('.page-tabs-tab[data-karta="historia"]').click();
  await strona.locator('section[data-klucz="blok|br-historia"] tbody tr').first().waitFor({ timeout: 10000 });
  await czekajBezLadowania(strona);
  const wiersze = await strona.locator('section[data-klucz="blok|br-historia"] tbody tr').allInnerTexts();
  wynik("historia: nowe przywrócenie i wcześniejsze wpisy z wynikiem, trybem i opisem", wiersze.length === 2 && /Przywrócono/.test(wiersze[0]) && /obok/.test(wiersze[0]) && /2 wpisów/.test(wiersze[0]), wiersze.join(" | ").slice(0, 300));
  await zrzut(strona, "przywracanie-historia");
  wynik("przeglądanie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Sekrety w podglądzie kopii pliku konfiguracji ---------- */
async function scenariuszSekretow(przegladarka) {
  await ustaw({});
  const cloud = punktZrodla("nextcloud-core");
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, adres("przegladanie", { panel: cloud.id, serwer: SERWER }));
  const config = strona.locator('tr[data-klucz^="br|wpis|/config-"]').first();
  await config.waitFor({ timeout: 15000 });
  const sciezka = await config.getAttribute("data-klucz");
  await strona.locator(`button[data-klucz="br|podglad|${sciezka.replace("br|wpis|", "")}"]`).click();
  await strona.locator('pre[data-klucz="br|podglad|tresc"]').waitFor({ timeout: 10000 });
  const tresc = await tekst(strona.locator('section[data-klucz="blok|br-podglad"]'));
  wynik("sekrety: wartość hasła ukryta w podglądzie, reszta pliku widoczna, uwaga o ukryciu", !/tajne-haslo-z-kopii/.test(tresc) && /ukryte/.test(tresc) && /nextcloud/.test(tresc), tresc.slice(0, 300));
  await strona.locator('button[data-klucz^="br|podglad|/nextcloud-"]').first().click();
  await strona.locator('section[data-klucz="blok|br-podglad"] .komunikat').waitFor({ timeout: 10000 });
  const binarny = await tekst(strona.locator('section[data-klucz="blok|br-podglad"]'));
  wynik("podgląd: plik binarny pokazuje rodzaj pg_dump i SHA-256 zamiast treści", /pg_restore/.test(binarny) && /SHA-256/.test(binarny) && /To nie jest plik tekstowy/.test(binarny), binarny.slice(0, 300));
  await strona.locator('button[data-klucz^="br|porownaj|/config-"]').first().click();
  await strona.locator('pre[data-klucz="br|roznica"]').waitFor({ timeout: 10000 });
  const roznica = await tekst(strona.locator('pre[data-klucz="br|roznica"]'));
  wynik("porównanie: odpowiednik config.php z kopii bez wskazywania celu, wartości sekretów ukryte w różnicy", /ukryte/.test(roznica) && !/inne-haslo|tajne-haslo-z-kopii/.test(roznica) && /nowa\.example\.pl/.test(roznica), roznica.slice(0, 400));
  wynik("sekrety: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Obraz maszyny: otwarcie punktu, przywracanie na miejsce ---------- */
async function scenariuszObrazuMaszyny(przegladarka) {
  await ustaw({ br_montowanie: true, opoznienieMontowania: 400 });
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, adres("przegladanie", { panel: VEEAM_PUNKT, serwer: SERWER }));
  await strona.locator('button[data-klucz="br|otworz-punkt"]').waitFor({ timeout: 15000 });
  wynik("obraz maszyny: punkt zamknięty prosi o otwarcie i wyjaśnia czas łączenia", /To obraz całej maszyny/.test(await tekst(widok(strona))) && /kilka minut/.test(await tekst(widok(strona))));
  await strona.locator('button[data-klucz="br|otworz-punkt"]').click();
  await strona.locator("p.ladowanie", { hasText: "Otwieram kopię" }).waitFor({ timeout: 5000 });
  wynik("obraz maszyny: w trakcie otwierania przycisk jest zablokowany", await strona.locator('button[data-klucz="br|otworz-punkt"]').isDisabled());
  await strona.locator('tr[data-klucz="br|wpis|/etc"]').waitFor({ timeout: 15000 });
  const zamontowane = (await licznik()).montowaniaPrzywracania;
  wynik("obraz maszyny: otwarcie istniejącą trasą montowania z identyfikatorem punktu", zamontowane && zamontowane.length === 1 && zamontowane[0].id === "816bb4df-d6d7-478b-b34a-1150ac0e7861" && zamontowane[0].serwer === SERWER, JSON.stringify(zamontowane));
  wynik("obraz maszyny: otwarty punkt ma plakietkę i przycisk odmontowania", /Otwarty tylko do odczytu/.test(await tekst(widok(strona))) && (await strona.locator('button[data-klucz="br|odmontuj"]').count()) === 1);
  await strona.locator('tr[data-klucz="br|wpis|/etc"] a').click();
  await strona.locator('tr[data-klucz="br|wpis|/etc/fstab"]').waitFor({ timeout: 15000 });
  await strona.locator('button[data-klucz="br|porownaj|/etc/fstab"]').click();
  await strona.locator('pre[data-klucz="br|roznica"]').waitFor({ timeout: 10000 });
  wynik("obraz maszyny: porównanie z obecnym plikiem bez wskazywania celu", /zmienione od czasu kopii/.test(await tekst(strona.locator('pre[data-klucz="br|roznica"]'))));
  await strona.locator('input[data-klucz="br|wybor|/etc/fstab"]').check();
  await strona.locator('input[data-klucz="br|wybor|/etc/hosts"]').check();
  await strona.locator('input[name="br-tryb"][value="na-miejsce"]').check();
  wynik("tryb na miejsce: katalog docelowy znika, pojawia się opis kosza", (await strona.locator('input[data-klucz="br|katalog-docelowy"]').count()) === 0 && /trafia do kosza serwera/.test(await tekst(strona.locator('div[data-klucz="br|wybor-pasek"]'))));
  await otworzOkno(strona, strona.locator('button[data-klucz="br|przywroc-zaznaczone"]'));
  const okno = await tekst(strona.locator("#okno-akcji"));
  const cel = (await licznik()).przygotowaniaPrzywracania.at(-1);
  wynik("przywracanie na miejsce: okno z ryzykiem średnim, koszem i sumą kontrolną", cel.mode === "na-miejsce" && cel.paths.length === 2 && /Średnie ryzyko|średnie/i.test(okno) && /trafi do kosza serwera/.test(okno) && /SHA-256/.test(okno), okno.slice(0, 400));
  const koniec = await wykonajWOknie(strona);
  wynik("przywracanie na miejsce: wynik z poprzednimi wersjami w koszu", /Przywrócono 2 wpisów/.test(koniec) && /w koszu/i.test(koniec), koniec.slice(0, 300));
  await strona.locator('button[data-klucz="br|odmontuj"]').click();
  await strona.locator('button[data-klucz="br|otworz-punkt"]').waitFor({ timeout: 15000 });
  wynik("obraz maszyny: po odmontowaniu punkt znów wymaga otwarcia", /Kopia została odmontowana/.test(await tekst(widok(strona))));
  wynik("obraz maszyny: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Szukanie we wszystkich kopiach ---------- */
async function scenariuszSzukania(przegladarka) {
  await ustaw({ br_montowanie: true });
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, adres("szukanie", { serwer: SERWER }));
  wynik("szukanie: bez wzoru jest podpowiedź", /co najmniej dwa znaki/.test(await tekst(widok(strona))));
  await strona.locator('input[data-klucz="br|szukaj-pole"]').fill("a");
  await strona.locator('button[data-klucz="br|szukaj-przycisk"]').click();
  wynik("szukanie: zbyt krótki wzór nie wysyła zapytania", ((await licznik()).odczytyPrzywracania || []).filter((o) => o.operacja === "szukaj").length === 0);
  await strona.locator('input[data-klucz="br|szukaj-pole"]').fill("config");
  await strona.locator('button[data-klucz="br|szukaj-przycisk"]').click();
  await strona.locator("section.backup-restore-grupa").first().waitFor({ timeout: 15000 });
  wynik("szukanie: wynik pogrupowany według kopii, wzór w adresie (?q=)", (await strona.locator("section.backup-restore-grupa").count()) === 5 && url(strona).includes("q=config"), url(strona) + " / " + (await strona.locator("section.backup-restore-grupa").count()));
  wynik("szukanie: podsumowanie liczb i uwaga o nieotwartych punktach obrazu", /Przeszukano/.test(await tekst(widok(strona))) && /Nie przeszukano 3 punktów obrazu maszyny/.test(await tekst(widok(strona))));
  const pierwsza = strona.locator("section.backup-restore-grupa").first();
  await pierwsza.locator('input[type="checkbox"]').first().check();
  await otworzOkno(strona, pierwsza.locator("button", { hasText: "Przywróć zaznaczone" }));
  const cel = (await licznik()).przygotowaniaPrzywracania.at(-1);
  wynik("szukanie: przywrócenie zaznaczonego wyniku jednym oknem z punktem tej kopii", cel.paths.length === 1 && /^\/config-/.test(cel.paths[0]) && cel.point.startsWith("nextcloud-core:"), JSON.stringify(cel));
  await strona.locator("#okno-akcji .okno-stopka button", { hasText: "Anuluj" }).click();
  await strona.locator('input[data-klucz="br|szukaj-pole"]').fill("nic-takiego");
  await strona.locator('button[data-klucz="br|szukaj-przycisk"]').click();
  await strona.locator("p.komunikat-pusty").waitFor({ timeout: 10000 });
  wynik("szukanie: brak wyników mówi to wprost", /Nie znaleziono pliku o takiej nazwie/.test(await tekst(widok(strona))));
  await strona.goto(P.plik("zywa.html", adres("szukanie", { serwer: SERWER, q: "hosts" })));
  await strona.locator("section.backup-restore-grupa").first().waitFor({ timeout: 20000 });
  wynik("szukanie: wzór z adresu uruchamia szukanie po wejściu na stronę", (await strona.locator("section.backup-restore-grupa").count()) === 2 && /\/etc\/hosts/.test(await tekst(widok(strona))));
  wynik("szukanie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Obszar Kopie zapasowe ---------- */
async function scenariuszObszaruKopie(przegladarka) {
  await ustaw({});
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/serwer/" + SERWER + "/kopie");
  await strona.locator('section[data-klucz="blok|br-wejscie"]').waitFor({ timeout: 25000 });
  await czekajBezLadowania(strona).catch(() => null);
  const tresc = await tekst(widok(strona));
  wynik("obszar Kopie: bloki z pakietu (zadania, źródła, oś czasu, wejście do Przywracania)", /Zadania kopii/.test(tresc) && /Gdzie leżą kopie/.test(tresc) && /Oś czasu kopii/.test(tresc) && /Przywracanie plików/.test(tresc));
  wynik("obszar Kopie: dotychczasowe bloki zostają (ostatnie kopie Veeam i restore points)", (await strona.locator('[data-section="sesje-kopii"]').count()) === 1 && (await strona.locator('section[data-klucz="blok|punkty-kopii"]').count()) === 1);
  wynik("obszar Kopie: „Uruchom kopię teraz” przy zadaniu kopii", (await strona.locator('button[data-klucz="br|zadanie|danaco-aio-kopia.timer|uruchom"]').count()) === 1);
  wynik("obszar Kopie: informacja, że obraz maszyny prowadzi harmonogram agenta", /Obraz maszyny uruchamia harmonogram agenta Veeam/.test(tresc));
  await strona.locator('a[data-klucz="br|wejscie|link"]').click();
  await strona.locator(".page-tabs").waitFor({ timeout: 20000 });
  wynik("obszar Kopie: przycisk otwiera stronę Przywracanie dla tego serwera", url(strona).startsWith("/przywracanie") && url(strona).includes("serwer=" + SERWER) && (await strona.locator("h1").textContent()).trim() === "Przywracanie", url(strona));
  wynik("obszar Kopie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Błędy: odczyt nie powiódł się, ponowienie ---------- */
async function scenariuszBledow(przegladarka) {
  await ustaw({ br: "blad" });
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, adres("kopie", { serwer: SERWER }));
  await strona.locator("button", { hasText: "Spróbuj ponownie" }).first().waitFor({ timeout: 15000 });
  wynik("błąd: odczyt kopii kończy się komunikatem z przyczyną i ponowieniem", /Brak połączenia SSH z serwerem/.test(await tekst(widok(strona))));
  await ustaw({ br: null });
  await strona.locator("button", { hasText: "Spróbuj ponownie" }).first().click();
  await strona.locator("li.backup-restore-punkt").first().waitFor({ timeout: 15000 });
  wynik("błąd: po ponowieniu pojawia się oś czasu", (await strona.locator("li.backup-restore-punkt").count()) > 5);
  await ustaw({ br_wykonaj: "blad" });
  await strona.goto(P.plik("zywa.html", adres("przegladanie", { panel: punktZrodla("aio-baza").id, serwer: SERWER })));
  await strona.locator('tr[data-klucz^="br|wpis|/danaco_aio-"]').first().waitFor({ timeout: 20000 });
  await strona.locator('input[data-klucz^="br|wybor|/danaco_aio-"]').first().check();
  await otworzOkno(strona, strona.locator('button[data-klucz="br|przywroc-zaznaczone"]'));
  await strona.locator("#okno-wykonaj").click();
  await strona.locator("#okno-zamknij-koncowe").waitFor({ timeout: 15000 });
  wynik("błąd: nieudane przywrócenie pokazuje, co się nie udało, a okno można zamknąć", /Nie udało się/.test(await tekst(strona.locator("#okno-akcji"))) && /Brak miejsca na dysku/.test(await tekst(strona.locator("#okno-akcji"))));
  await strona.locator("#okno-zamknij-koncowe").click();
  wynik("błąd: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Telefon 400 px ---------- */
async function scenariuszTelefonu(przegladarka) {
  await ustaw({ br_montowanie: true });
  const archiwum = punktZrodla("archiwum-testowe");
  let o = await otworzStrone(przegladarka, adres("kopie", { serwer: SERWER }), { szerokosc: 400, wysokosc: 800 });
  await o.strona.locator("li.backup-restore-punkt").first().waitFor({ timeout: 15000 });
  wynik("telefon: karta Kopie bez przewijania strony w poziomie", await bezNadmiaru(o.strona));
  const przycisk = await o.strona.locator('button[data-klucz$="|uruchom"]').first().boundingBox();
  wynik("telefon: przycisk uruchomienia kopii ma wysokość do dotyku", przycisk && przycisk.height >= 28, JSON.stringify(przycisk));
  await dostepnosc(o.strona, "przywracanie: kopie 400 px");
  await zrzut(o.strona, "przywracanie-kopie-telefon");
  await o.kontekst.close();
  o = await otworzStrone(przegladarka, adres("przegladanie", { panel: archiwum.id, serwer: SERWER, katalog: "/etc" }), { szerokosc: 400, wysokosc: 800 });
  await o.strona.locator('tr[data-klucz="br|wpis|/etc/hosts"]').waitFor({ timeout: 15000 });
  await o.strona.locator('input[data-klucz="br|wybor|/etc/hosts"]').check();
  await o.strona.locator('div[data-klucz="br|wybor-pasek"]').waitFor({ timeout: 5000 });
  wynik("telefon: przeglądanie z paskiem zaznaczenia bez przewijania w poziomie", await bezNadmiaru(o.strona));
  await dostepnosc(o.strona, "przywracanie: przeglądanie 400 px");
  await zrzut(o.strona, "przywracanie-przegladanie-telefon");
  await o.kontekst.close();
  o = await otworzStrone(przegladarka, adres("szukanie", { serwer: SERWER, q: "config" }), { szerokosc: 400, wysokosc: 800 });
  await o.strona.locator("section.backup-restore-grupa").first().waitFor({ timeout: 15000 });
  wynik("telefon: szukanie bez przewijania w poziomie", await bezNadmiaru(o.strona));
  await dostepnosc(o.strona, "przywracanie: szukanie 400 px");
  await o.kontekst.close();
}

/* ---------- Dostępność i zrzuty 1366 px ---------- */
async function scenariuszDostepnosci(przegladarka) {
  await ustaw({ br_montowanie: true });
  const archiwum = punktZrodla("archiwum-testowe");
  for (const [nazwa, trasa] of [["przeglądanie", adres("przegladanie", { panel: archiwum.id, serwer: SERWER, katalog: "/etc" })], ["szukanie", adres("szukanie", { serwer: SERWER, q: "config" })], ["historia", adres("historia", { serwer: SERWER })]]) {
    const o = await otworzStrone(przegladarka, trasa);
    await o.strona.waitForTimeout(600);
    wynik(nazwa + ": bez poziomego przewijania przy 1366 px", await bezNadmiaru(o.strona));
    await dostepnosc(o.strona, "przywracanie: " + nazwa + " 1366 px");
    await zrzut(o.strona, "przywracanie-" + nazwa.replace("ą", "a").replace("ń", "n"));
    wynik(nazwa + ": brak błędów skryptu", o.bledy.length === 0, JSON.stringify(o.bledy));
    await o.kontekst.close();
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
    const wszystkie = { scenariuszKopii, scenariuszPrzegladania, scenariuszSekretow, scenariuszObrazuMaszyny, scenariuszSzukania, scenariuszObszaruKopie, scenariuszBledow, scenariuszTelefonu, scenariuszDostepnosci };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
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
