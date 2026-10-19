// Scenariusze ekranu Danaco Config w prawdziwej przeglądarce na serwerze próbnym API: uruchomienia (wychwytywanie, filtry, grupy spoza rejestru), alarmy i kod,
// raport miejsc, wersje Code CLI (powrót do poprzedniej w oknie z przyciskiem, przypięcie), strona miejsca ze zgodnością, historia zmian z cofnięciem,
// zmiana konfiguracji (formularz, kontrola pól, podgląd, zapis z potwierdzeniem i wdrożenie na drugim serwerze), stany błędu i pusty, telefon i axe-core,
// a także blokady przeładowania: formularz z niezapisanymi zmianami wstrzymuje samoczynne przeładowanie po nowej wersji programu (A09-02, D-44).
// Odpowiedzi API pochodzą z pliku danaco-config.json zapisanego z prawdziwego kodu zaplecza (testy/pomoce/dane_config.py).
// Uruchomienie: node danaco-config.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenariusze.cjs (3 = brak przeglądarki).
const { execFileSync, spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./kolejka.cjs");
const { pomoce } = require("./pomoce-config.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const KOD_BRAK_PRZEGLADARKI = 3;
const DANE = JSON.parse(fs.readFileSync(path.join(katalog, "danaco-config.json"), "utf8"));
const P = pomoce(katalog, port);
const { wynik, licznik, ustaw, pauza, tekst, otworz, bezNadmiaru, zrzut, dostepnosc } = P;
const ID = DANE.stale.identyfikator;
const KANCELARIA = DANE.stale.kancelaria;
const adresMiejsca = (id, edycja) => "#/danaco-config/miejsce/" + encodeURIComponent(id) + (edycja ? "/edycja" : "");
const wiersze = (strona, tabela) => strona.locator("#" + tabela + " tbody tr");
const { opcjaFiltra } = require("./pomoce-filtrow.cjs");
const filtr = (strona, grupa, wzorzec) => opcjaFiltra(strona, wzorzec, grupa);
const okno = (strona) => strona.locator("#okno-akcji");
const blokK = (strona, klucz) => strona.locator(`section[data-klucz="blok|${klucz}"]`);
// Słowo zakazane nr 1 (P1 §2.1) składamy z części, żeby kontrola słów zakazanych (P1 §6.2 pkt 4) nie trafiała w sam test, który go szuka.
const SLOWO_ZAKAZANE_NR_1 = new RegExp(["s", "ilnik"].join(""), "i");

async function otworzOknoAkcji(strona, przycisk) {
  await przycisk.click();
  await strona.locator("#okno-akcji[open] #okno-wykonaj").waitFor({ timeout: 10000 });
}

async function wykonajWOknie(strona) {
  await strona.locator("#okno-wykonaj").click();
  await strona.locator("#okno-zamknij-koncowe").waitFor({ timeout: 15000 });
}

/* ---------- Uruchomienia ---------- */

async function scenariuszUruchomien(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/danaco-config");
  await strona.locator("#tabela-config-uruchomienia").waitFor({ timeout: 15000 });
  const widok = await tekst(strona.locator("#widok"));
  wynik("uruchomienia: tytuł strony i nagłówek", (await strona.title()).includes("Danaco Config") && (await strona.locator("h1").innerText()) === "Danaco Config");
  const karty = await strona.locator(".zakladka-config-karta").allInnerTexts();
  const { KARTY_CONFIG } = await import("file://" + path.join(__dirname, "..", "..", "szablon", "wspolne", "config-model.js"));
  wynik("uruchomienia: tyle zakładek, ile kart w modelu, bieżąca to Uruchomienia", karty.length === KARTY_CONFIG.length && /^Uruchomienia/.test(karty[0]) && (await strona.locator('.zakladka-config-karta[aria-current="page"]').innerText()) === "Uruchomienia", JSON.stringify(karty));
  wynik("uruchomienia: licznik alarmów na zakładce", (await tekst(strona.locator(".zakladka-config-karta", { hasText: "Alarmy" }))).includes(String(DANE.raport.naruszenia.length)));
  const p = DANE.raport.podsumowanie;
  const statystyki = await tekst(strona.locator(".statystyki"));
  wynik("uruchomienia: liczby w skrócie", statystyki.includes(p.miejsc + " Miejsca") || (statystyki.includes(String(p.miejsc)) && /Miejsca/i.test(statystyki) && /Działa inaczej/i.test(statystyki)), statystyki);
  const przechwytywanie = await tekst(strona.locator("#tabela-config-przechwytywanie"));
  wynik("przechwytywanie: oba serwery z trybem i licznikami", /danaco-nexus/.test(przechwytywanie) && /Zdarzenia jądra i przegląd co 5 s/.test(przechwytywanie) && /danaco-server/.test(przechwytywanie) && /Tylko przegląd co 5 s/.test(przechwytywanie), przechwytywanie);
  wynik("przechwytywanie: ostrzeżenie o ograniczonym trybie drugiego serwera", /ograniczonym trybie na: danaco-server/.test(widok), widok.slice(0, 400));
  const wszystkie = await wiersze(strona, "tabela-config-uruchomienia").allInnerTexts();
  wynik("lista: sześć grup uruchomień, niezgodne na początku", wszystkie.length === p.miejsc && /Działa inaczej/.test(wszystkie[0]) && /Asystent klienta e-kancelarii/.test(wszystkie[0]), wszystkie[0]);
  wynik("lista: miejsce z rejestru prowadzi do swojej strony", (await strona.locator(`#tabela-config-uruchomienia a[href="${adresMiejsca(KANCELARIA)}"]`).count()) === 1);
  wynik("lista: binarka i wersja z rejestru, nie „null”", !/null/.test(wszystkie.join(" ")) && /Code CLI/.test(wszystkie.join(" ")), wszystkie.join(" | ").slice(0, 300));
  await filtr(strona, "Zgodność uruchomień", /^Działa inaczej/).click();
  wynik("filtr: Działa inaczej", (await wiersze(strona, "tabela-config-uruchomienia").count()) === 1);
  await filtr(strona, "Zgodność uruchomień", /^Poza rejestrem/).click();
  wynik("filtr: Poza rejestrem", (await wiersze(strona, "tabela-config-uruchomienia").count()) === 2);
  await filtr(strona, "Zgodność uruchomień", /^Wszystkie/).click();
  await filtr(strona, "Serwer", /^danaco-server/).click();
  const naDrugim = await wiersze(strona, "tabela-config-uruchomienia").allInnerTexts();
  wynik("filtr: serwer danaco-server", naDrugim.length === 3 && naDrugim.every((w) => /danaco-server/.test(w)), naDrugim.join(" | ").slice(0, 200));
  await filtr(strona, "Serwer", /^(Oba|Wszystkie) serwery/).click(); // etykieta zmienia się na „Wszystkie serwery” razem z tekstami uruchomień (W08)
  await strona.locator(".pole-szukaj").fill("opus");
  wynik("szukanie po modelu", (await wiersze(strona, "tabela-config-uruchomienia").count()) === 3);
  await strona.locator(".pole-szukaj").fill("takiego-nie-ma");
  wynik("szukanie bez wyników: komunikat i czyszczenie filtra", /Żadna pozycja nie pasuje do filtra/.test(await tekst(strona.locator("#tabela-config-uruchomienia"))));
  await strona.locator("#tabela-config-uruchomienia button", { hasText: "Wyczyść filtr" }).click();
  wynik("czyszczenie filtra przywraca listę", (await wiersze(strona, "tabela-config-uruchomienia").count()) === p.miejsc);
  wynik("poza rejestrem: dwie rozwijane pozycje", (await strona.locator("details.rozwijany-blok", { hasText: "Poza rejestrem" }).count()) === 2);
  await strona.locator("details.rozwijany-blok > summary", { hasText: "danaco-diagnostic-agent · danaco-nexus" }).click();
  const szczegoly = await tekst(strona.locator("details.rozwijany-blok[open]").first());
  wynik("poza rejestrem: szczegóły ostatniego uruchomienia z poleceniem i powodami", /Polecenie/.test(szczegoly) && /Numer procesu/.test(szczegoly) && /Aplikacja lub usługa/.test(szczegoly), szczegoly.slice(0, 300));
  await pauza(6500);
  wynik("poza rejestrem: rozwinięcie przetrwało odświeżenie widoku", (await strona.locator("details.rozwijany-blok[open]").count()) >= 1);
  await dostepnosc(strona, "uruchomienia 1366 px");
  await zrzut(strona, "danaco-config-uruchomienia");
  wynik("uruchomienia: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Alarmy, raport ---------- */

async function scenariuszAlarmowIRaportu(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/danaco-config/alarmy");
  await strona.locator(".config-alarmy-lista").waitFor({ timeout: 15000 });
  const alarmy = await strona.locator(".config-alarmy-lista > li").allInnerTexts();
  wynik("alarmy: tyle kart, ile naruszeń w raporcie", alarmy.length === DANE.raport.naruszenia.length, alarmy.length + " z " + DANE.raport.naruszenia.length);
  wynik("alarmy: nazwa obszaru Danaco Config zamiast surowego „config”", (await tekst(strona.locator(".config-alarmy-lista"))).includes("Danaco Config") && !/Dotyczy: config/.test(await tekst(strona.locator(".config-alarmy-lista"))));
  wynik("alarmy: karta wskazuje serwer i prowadzi do szczegółów", (await strona.locator(".config-alarmy-lista a.plakietka-rola", { hasText: "danaco-server" }).count()) >= 1 && (await strona.locator('.config-alarmy-lista a[href*="/alarmy/config"]').count()) === alarmy.length);
  wynik("alarmy: rada nie odsyła do nieistniejących zakładek", !/Danaco Config › (Zgodność|Kod)\b/.test(await tekst(strona.locator(".config-alarmy-lista"))));
  const kod = await tekst(strona.locator("#tabela-config-kod-tresc-danaco-nexus"));
  wynik("kod: treść zapisana w kodzie z przykładami", /e-kancelaria/.test(kod) && /SYSTEM_PROMPT/.test(kod), kod);
  const wywolania = await tekst(strona.locator("#tabela-config-kod-wywolania-danaco-nexus"));
  wynik("kod: wywołania z oznaczeniem, czy projekt jest w rejestrze", /raporty/.test(wywolania) && /Nie/.test(wywolania) && /Tak/.test(wywolania), wywolania);
  wynik("wyjątki: pusty stan z objaśnieniem", /Brak zatwierdzonych wyjątków/.test(await tekst(strona.locator("#tabela-config-wyjatki"))));
  await dostepnosc(strona, "alarmy 1366 px");
  await zrzut(strona, "danaco-config-alarmy");
  await strona.locator(".zakladka-config-karta", { hasText: "Raport" }).click();
  await strona.locator("#tabela-config-raport").waitFor({ timeout: 10000 });
  wynik("raport: wszystkie miejsca obu serwerów", (await wiersze(strona, "tabela-config-raport").count()) === DANE.raport.podsumowanie.miejsc);
  const raport = await tekst(strona.locator("#tabela-config-raport"));
  wynik("raport: model, konta Claude i zgodność w wierszu", /claude-opus-5-5/.test(raport) && /konto-1 › konto-2/.test(raport) && /Działa inaczej/.test(raport), raport.slice(0, 300));
  wynik("raport: binarka z wersją, bez „null”", !/null/.test(raport) && /2\.1\.296/.test(raport));
  const konta = await tekst(strona.locator("#tabela-config-konta"));
  wynik("raport: konta Claude w rotacji z limitem", /konto-1/.test(konta) && /konto-2/.test(konta) && /limit 5 godzin/.test(konta), konta);
  const wersje = await tekst(strona.locator("#tabela-config-raport-wersje"));
  wynik("raport: wersje Code CLI na serwerach", /2\.1\.299/.test(wersje) && /brak nowszej wersji/.test(wersje), wersje);
  await filtr(strona, "Zgodność miejsc", /^Działa inaczej/).click();
  wynik("raport: filtr zgodności", (await wiersze(strona, "tabela-config-raport").count()) === 1);
  await dostepnosc(strona, "raport 1366 px");
  await zrzut(strona, "danaco-config-raport");
  wynik("alarmy i raport: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Wersje Code CLI ---------- */

async function scenariuszWersji(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/danaco-config/wersje");
  const nexus = strona.locator('section[data-klucz="blok|config-wersje-danaco-nexus"]');
  const server = strona.locator('section[data-klucz="blok|config-wersje-danaco-server"]');
  await nexus.waitFor({ timeout: 15000 });
  const tekstNexusa = await tekst(nexus);
  wynik("wersje: produkcja, staging i ocena aktualizacji", /Produkcja 2\.1\.296/.test(tekstNexusa) && /Staging 2\.1\.299/.test(tekstNexusa) && /Przetestowana, można wdrożyć/.test(tekstNexusa), tekstNexusa.slice(0, 300));
  wynik("wersje: wynik testu staging z pozycją do uwagi", /Zaliczony z uwagami/.test(tekstNexusa) && /claude-haiku-5-5/.test(tekstNexusa));
  wynik("wersje: przypięcie dostępne tylko tam, gdzie jest przetestowana wersja", (await nexus.locator("button", { hasText: "Przypnij 2.1.299" }).count()) === 1 && (await server.locator("button", { hasText: "Przypnij" }).count()) === 0);
  wynik("wersje: bez przycisku „Zainstaluj”, z wyjaśnieniem", (await strona.locator("button", { hasText: "Zainstaluj" }).count()) === 0 && /nie ma wersji do ręcznego przypięcia/i.test(await tekst(server)));
  wynik("wersje: powrót do poprzedniej z numerem wersji", (await server.locator("button", { hasText: "Wróć do 2.1.289" }).count()) === 1);
  await dostepnosc(strona, "wersje 1366 px");
  await zrzut(strona, "danaco-config-wersje");
  await otworzOknoAkcji(strona, server.locator("button", { hasText: "Wróć do 2.1.289" }));
  const opis = await tekst(okno(strona));
  wynik("okno cofnięcia: opis i ryzyko, bez pola do wpisywania", /Wrócić na serwerze danaco-server/.test(opis) && /Ryzyko/.test(opis) && (await strona.locator("#okno-potwierdzenie").count()) === 0, opis.slice(0, 300));
  await wykonajWOknie(strona);
  wynik("okno cofnięcia: wynik z komunikatem usługi", /Produkcja wróciła do wersji Code CLI 2\.1\.289/.test(await tekst(okno(strona))), await tekst(okno(strona)));
  await strona.locator("#okno-zamknij-koncowe").click();
  await otworzOknoAkcji(strona, nexus.locator("button", { hasText: "Przypnij 2.1.299" }));
  wynik("okno przypięcia: bez słowa potwierdzającego, ryzyko niskie", (await strona.locator("#okno-potwierdzenie").count()) === 0 && /niskie/i.test(await tekst(okno(strona))));
  await wykonajWOknie(strona);
  wynik("okno przypięcia: wynik", /2\.1\.299 jest na produkcji/.test(await tekst(okno(strona))), await tekst(okno(strona)));
  await strona.locator("#okno-zamknij-koncowe").click();
  const l = await licznik();
  const wykonania = l.config.wykonania.map((w) => w.akcja + ":" + w.serwer + ":");
  wynik("wersje: do usługi poszły obie akcje z właściwymi serwerami", wykonania.includes("wroc-wersje-code-cli:danaco-server:") && wykonania.some((w) => w.startsWith("przypnij-wersje-code-cli:danaco-nexus")), JSON.stringify(wykonania));
  wynik("wersje: przygotowanie przypięcia niesie numer wersji", l.config.przygotowania.some((x) => x.akcja === "przypnij-wersje-code-cli" && x.cel.wersja === "2.1.299"));
  wynik("wersje: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Zmiana konfiguracji ---------- */

async function scenariuszKonfiguracji(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/danaco-config/konfiguracja");
  await strona.locator("#tabela-config-konfiguracja").waitFor({ timeout: 15000 });
  const lista = await wiersze(strona, "tabela-config-konfiguracja").allInnerTexts();
  wynik("konfiguracja: lista miejsc z rejestru bez powtórzeń", lista.length === 3 && /diagnostic\/asystent/.test(lista.join(" ")) && /danaco-nexus, danaco-server/.test(lista.join(" ")), lista.join(" | ").slice(0, 300));
  await strona.locator(`#tabela-config-konfiguracja a[href="${adresMiejsca(ID, true)}"]`).click();
  await strona.locator("#config-edycja-model").waitFor({ timeout: 15000 });
  wynik("formularz: pola z wartościami z miejsca", (await strona.locator("#config-edycja-model").inputValue()) === "claude-opus-5-5" && (await strona.locator("#config-edycja-limity-kroki").inputValue()) === "40");
  wynik("formularz: lista modeli z katalogu opcji", (await strona.locator("#config-edycja-model option").allInnerTexts()).join(",") === "claude-opus-5-5,claude-sonnet-5-5,claude-haiku-5-5");
  // Pole tekstowe wolne tylko jedno (nazwa miejsca); pozostałe pola tekstowe to „dodaj wpis” list (część zmienna, klasa config-edycja-nowy-wpis), więc liczymy wyłącznie pola spoza tej klasy.
  wynik("formularz: pola techniczne bez swobodnego tekstu (tylko nazwa i część zmienna)", (await strona.locator("input[type=text]:not(.config-edycja-nowy-wpis)").count()) === 1 && (await strona.locator("textarea").count()) >= 5);
  wynik("formularz: pola tylko do odczytu opisane z powodem", /12 pól|pól/.test(await tekst(blokK(strona, "config-edycja-tylko-odczyt"))));
  wynik("formularz: przycisk podglądu wyłączony bez zmian", (await strona.locator('button[data-klucz="edycja|podglad"]').isDisabled()) && /Nic nie zmieniono/.test(await tekst(strona.locator(".config-edycja-licznik"))));
  await strona.locator("#config-edycja-limity-czas-s").fill("5");
  wynik("formularz: pole liczbowe poza zakresem pokazuje błąd i blokuje podgląd", /od 10 do 86400/.test(await tekst(strona.locator("#config-edycja-limity-czas-s-blad"))) && (await strona.locator('button[data-klucz="edycja|podglad"]').isDisabled()) && (await strona.locator("#config-edycja-limity-czas-s").getAttribute("aria-invalid")) === "true");
  await strona.locator("#config-edycja-limity-czas-s").fill("900");
  await strona.locator("#config-edycja-model").selectOption("claude-sonnet-5-5");
  wynik("formularz: wysiłek ograniczony do dostępnych dla modelu", (await strona.locator("#config-edycja-wysilek option").allInnerTexts()).includes("high"));
  await strona.locator("#config-edycja-uprawnienia-tryb").selectOption("plan");
  await strona.locator("summary", { hasText: "Styl" }).click();
  await strona.locator("#config-edycja-tresc-styl").fill("Krótko i rzeczowo.");
  wynik("formularz: licznik zmian i znaków sekcji", /Zmiany do sprawdzenia: 3/.test(await tekst(strona.locator(".config-edycja-licznik"))) && /18 z 40000 znaków/.test(await tekst(strona.locator("summary", { hasText: "Styl" }))));
  await strona.locator('button[data-klucz="edycja|podglad"]').click();
  await blokK(strona, "config-edycja-podglad").waitFor({ timeout: 15000 });
  const podglad = await tekst(strona.locator("#tabela-config-podglad-pola"));
  wynik("podgląd: zmiany pól z wartością przed i po", /Model/.test(podglad) && /claude-opus-5-5/.test(podglad) && /claude-sonnet-5-5/.test(podglad) && /bypassPermissions/.test(podglad) && /plan/.test(podglad), podglad);
  const blokPodgladu = await tekst(blokK(strona, "config-edycja-podglad"));
  wynik("podgląd: ryzyko średnie z powodem i różnice złożonych plików", /Ryzyko: średnie/.test(blokPodgladu) && /ustawienia\.json/.test(blokPodgladu) && /Treść: Styl/.test(blokPodgladu), blokPodgladu.slice(0, 400));
  wynik("podgląd: różnice w złożonych plikach na zielono i czerwono", (await strona.locator(".roznice-wiersz-dodany").count()) >= 1 && (await strona.locator(".roznice-wiersz-usuniety").count()) >= 1);
  const l1 = await licznik();
  const poslany = l1.config.podglady[l1.config.podglady.length - 1];
  wynik("podgląd: do usługi poszły tylko zmienione pola, treść, autor i znacznik wersji", poslany.miejsce === ID && Object.keys(poslany.pola).sort().join() === "model,uprawnienia.tryb" && poslany.tresc.styl === "Krótko i rzeczowo." && poslany.autor === "wlasciciel" && /^[0-9a-f]{40}$/.test(poslany.baza), JSON.stringify(poslany));
  await zrzut(strona, "danaco-config-edycja-podglad");
  await strona.locator('[data-klucz="edycja|zapisz|przycisk"]').click();
  await strona.locator("#okno-akcji[open] #okno-wykonaj").waitFor({ timeout: 10000 });
  const oknoZapisu = await tekst(okno(strona));
  wynik("okno zapisu: miejsce, autor i zmiany z wartościami", /diagnostic\/asystent/.test(oknoZapisu) && /Autor zmiany/.test(oknoZapisu) && /claude-opus-5-5 → claude-sonnet-5-5/.test(oknoZapisu) && /Treść: Styl/.test(oknoZapisu), oknoZapisu.slice(0, 400));
  await wykonajWOknie(strona);
  const sukces = await tekst(okno(strona));
  // Etykieta „Wysłano do repozytorium” należy do okna potwierdzenia (pakiet W04); do jego scalenia obowiązuje jeszcze dawna „Wypchnięto do repozytorium”.
  wynik("okno zapisu: wynik z zatwierdzeniem, złożeniem i wysłaniem", /Zapisano zmianę konfiguracji miejsca diagnostic\/asystent/.test(sukces) && /Zatwierdzenie/.test(sukces) && /(Wysłano|Wypchnięto) do repozytorium\s+tak/.test(sukces), sukces.slice(0, 500));
  wynik("okno zapisu: następny krok to wdrożenie na drugim serwerze", (await okno(strona).locator(".okno-naprawy-nastepne button", { hasText: "Wdróż na danaco-server" }).count()) === 1);
  await okno(strona).locator(".okno-naprawy-nastepne button", { hasText: "Wdróż na danaco-server" }).click();
  await strona.locator("#okno-akcji[open] #okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("okno wdrożenia: drugi serwer i miejsce", /danaco-server/.test(await tekst(okno(strona))) && /Pobrać konfigurację/.test(await tekst(okno(strona))));
  await wykonajWOknie(strona);
  wynik("okno wdrożenia: wynik", /Pobrano konfigurację i złożono miejsce/.test(await tekst(okno(strona))));
  await strona.locator("#okno-zamknij-koncowe").click();
  const l2 = await licznik();
  wynik("zapis i wdrożenie: dwie akcje z właściwymi celami", JSON.stringify(l2.config.wykonania.map((w) => w.akcja + "@" + w.serwer)) === JSON.stringify(["zapisz-konfiguracje-miejsca@danaco-nexus", "wdroz-konfiguracje-miejsca@danaco-server"]), JSON.stringify(l2.config.wykonania));
  wynik("po zapisie formularz jest odświeżony (bez wpisanych zmian)", /Nic nie zmieniono/.test(await tekst(strona.locator(".config-edycja-licznik"))) && (await strona.locator("#config-edycja-model").inputValue()) === "claude-opus-5-5");
  await strona.locator('input[name="config-edycja-autor"][value="agent"]').check();
  await strona.locator("#config-edycja-pamiec-dni").fill("31");
  await strona.locator('button[data-klucz="edycja|podglad"]').click();
  await blokK(strona, "config-edycja-podglad").waitFor({ timeout: 15000 });
  const l3 = await licznik();
  wynik("autor „agent” trafia do podglądu", l3.config.podglady[l3.config.podglady.length - 1].autor === "agent");
  wynik("zmiana formularza po podglądzie unieważnia podgląd", (await (async () => { await strona.locator("#config-edycja-pamiec-dni").fill("32"); return blokK(strona, "config-edycja-podglad").count(); })()) === 0);
  await dostepnosc(strona, "formularz konfiguracji 1366 px");
  await zrzut(strona, "danaco-config-edycja");
  wynik("konfiguracja: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszKonfliktuPodgladu(przegladarka) {
  await ustaw({ config_podglad: "blad" });
  const { kontekst, strona } = await otworz(przegladarka, adresMiejsca(ID, true));
  await strona.locator("#config-edycja-pamiec-dni").waitFor({ timeout: 15000 });
  await strona.locator("#config-edycja-pamiec-dni").fill("31");
  await strona.locator('button[data-klucz="edycja|podglad"]').click();
  await strona.locator("button", { hasText: "Wczytaj miejsce od nowa" }).waitFor({ timeout: 10000 });
  wynik("konflikt wersji: komunikat usługi i przycisk wczytania miejsca od nowa", /zmieniła się od chwili odczytu/.test(await tekst(strona.locator("#widok"))));
  await strona.locator("button", { hasText: "Wczytaj miejsce od nowa" }).click();
  await strona.waitForFunction(() => /Nic nie zmieniono/.test(document.querySelector(".config-edycja-licznik").textContent), null, { timeout: 10000 });
  wynik("konflikt wersji: formularz wraca do odczytu", (await strona.locator("#config-edycja-pamiec-dni").inputValue()) === "30");
  await kontekst.close();
  await ustaw({ config_wykonaj: "blad" });
  const drugi = await otworz(przegladarka, adresMiejsca(ID, true));
  await drugi.strona.locator("#config-edycja-pamiec-dni").waitFor({ timeout: 15000 });
  await drugi.strona.locator("#config-edycja-pamiec-dni").fill("31");
  await drugi.strona.locator('button[data-klucz="edycja|podglad"]').click();
  await blokK(drugi.strona, "config-edycja-podglad").waitFor({ timeout: 15000 });
  await drugi.strona.locator('[data-klucz="edycja|zapisz|przycisk"]').click();
  await drugi.strona.locator("#okno-akcji[open] #okno-wykonaj").waitFor({ timeout: 10000 });
  await drugi.strona.locator("#okno-wykonaj").click();
  await drugi.strona.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("zapis nieudany: okno pokazuje powód z usługi i nie obiecuje wdrożenia", /nie przeszła próby Code CLI/.test(await tekst(okno(drugi.strona))) && (await okno(drugi.strona).locator(".okno-naprawy-nastepne").count()) === 0, await tekst(okno(drugi.strona)));
  await drugi.kontekst.close();
}

/* ---------- Strona miejsca i historia zmian ---------- */

async function scenariuszMiejscaIHistorii(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, adresMiejsca(KANCELARIA));
  await strona.locator("#tabela-config-zgodnosc-danaco-server").waitFor({ timeout: 15000 });
  const elementy = (await wiersze(strona, "tabela-config-zgodnosc-danaco-server").allInnerTexts()).map((e) => e.trim());
  wynik("miejsce: piętnaście elementów profilu z wynikiem i powodem", elementy.length === 15 && elementy.some((e) => /Niezgodny/.test(e)) && elementy.some((e) => /Zgodny/.test(e)), "elementów: " + elementy.length);
  const powodModelu = elementy.find((e) => /^Model/.test(e)) || "";
  wynik("miejsce: powód niezgodności modelu", /claude-sonnet-5-5/.test(powodModelu) && /claude-haiku-5-5/.test(powodModelu), powodModelu);
  wynik("miejsce: nagłówek z nazwą, okruszki i przycisk zmiany", (await strona.locator("h1").innerText()) === "Asystent klienta e-kancelarii" && (await strona.locator(`a[href="${adresMiejsca(KANCELARIA, true)}"]`).count()) >= 1);
  const pola = await tekst(blokK(strona, "config-miejsce-pola"));
  wynik("miejsce: pola z etykietami z katalogu opcji", /Model\s+claude-haiku-5-5/.test(pola) && /Konto systemowe\s+danaco-agent/.test(pola), pola.slice(0, 200));
  wynik("miejsce: sekcje treści z liczbą znaków", /Instrukcja.*Wypełniona, 39 znaków/.test(await tekst(blokK(strona, "config-miejsce-tresc"))));
  await dostepnosc(strona, "miejsce 1366 px");
  await zrzut(strona, "danaco-config-miejsce");
  await kontekst.close();

  const druga = await otworz(przegladarka, adresMiejsca(DANE.stale.obsluga));
  const s = druga.strona;
  await s.locator(".config-zmiany-pozycja").first().waitFor({ timeout: 15000 });
  wynik("historia miejsca: wpis właściciela z autorem i liczbą plików", /Właściciel/.test(await tekst(s.locator(".config-zmiany-pozycja").first())) && /1 plik/.test(await tekst(s.locator(".config-zmiany-pozycja").first())));
  await s.locator(".config-zmiany-pozycja").first().locator("button", { hasText: "Pokaż różnice" }).click();
  await s.locator(".roznice-wiersz-dodany").first().waitFor({ timeout: 10000 });
  wynik("historia miejsca: różnice zatwierdzenia na zielono i czerwono ze znakami", (await s.locator(".roznice-wiersz-usuniety .roznice-znak").first().innerText()) === "−" && (await s.locator(".roznice-wiersz-dodany .roznice-znak").first().innerText()) === "+" && (await s.locator(".roznice-wiersz-dodany .tylko-czytnik").first().innerText()).includes("dodany wiersz"));
  await s.locator(".config-zmiany-pozycja").first().locator("button", { hasText: "Cofnij" }).click();
  await s.locator("#okno-akcji[open] #okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("okno cofnięcia zmiany: miejsce i temat zmiany", /nexus\/obsluga-zapytan/.test(await tekst(okno(s))) && /Cofana zmiana/.test(await tekst(okno(s))));
  await wykonajWOknie(s);
  wynik("okno cofnięcia zmiany: wynik z komunikatem usługi", /Cofnięto zmianę/.test(await tekst(okno(s))), await tekst(okno(s)));
  await s.locator("#okno-zamknij-koncowe").click();
  await druga.kontekst.close();

  const trzecia = await otworz(przegladarka, "#/danaco-config/historia");
  const h = trzecia.strona;
  await h.locator(".config-zmiany-lista").waitFor({ timeout: 15000 });
  const wpisy = await h.locator(".config-zmiany-pozycja").allInnerTexts();
  wynik("historia: wszystkie zmiany z autorem (agent, właściciel, poza panelem)", wpisy.length === DANE.historia.zmiany.length && /Agent/.test(wpisy[0]) && /Właściciel/.test(wpisy[1]) && /Poza panelem/.test(wpisy[2]), wpisy.map((w) => w.slice(0, 60)).join(" | "));
  wynik("historia: zatwierdzenie spoza panelu bez cofania", await h.locator(".config-zmiany-pozycja").nth(2).locator("button", { hasText: "Cofnij" }).evaluate((b) => b.getAttribute("aria-disabled") === "true"));
  await h.locator(".config-zmiany-pozycja").nth(2).locator("button", { hasText: "Cofnij" }).click({ force: true });
  wynik("historia: powód blokady cofnięcia pokazany użytkownikowi", /więcej niż jednego miejsca/.test(await tekst(h.locator("#powiadomienia"))), await tekst(h.locator("#powiadomienia")));
  await h.locator("button", { hasText: "Wyślij zmiany do GitHuba" }).click();
  await h.locator("#okno-akcji[open] #okno-wykonaj").waitFor({ timeout: 10000 });
  await wykonajWOknie(h);
  wynik("historia: wysłanie zaległych zatwierdzeń do GitHuba przez okno potwierdzenia", /Wysłano konfigurację do GitHuba/.test(await tekst(okno(h))));
  await h.locator("#okno-zamknij-koncowe").click();
  await dostepnosc(h, "historia zmian 1366 px");
  await zrzut(h, "danaco-config-historia");
  const l = await licznik();
  wynik("historia: poszły odczyty miejsca i historii oraz dwie akcje", l.config.odczyty.some((o) => o.nazwa === "historia") && l.config.wykonania.map((w) => w.akcja).join() === "cofnij-zmiane-konfiguracji,opublikuj-konfiguracje", JSON.stringify(l.config.wykonania.map((w) => w.akcja)));
  wynik("miejsce i historia: brak błędów skryptu", trzecia.bledy.length === 0 && druga.bledy.length === 0 && bledy.length === 0, JSON.stringify([bledy, druga.bledy, trzecia.bledy]));
  await trzecia.kontekst.close();
}

/* ---------- Stany i telefon ---------- */

async function scenariuszStanow(przegladarka) {
  await ustaw({ config_raport: "blad" });
  const { kontekst, strona } = await otworz(przegladarka, "#/danaco-config");
  await strona.locator("button", { hasText: "Spróbuj ponownie" }).waitFor({ timeout: 15000 });
  wynik("raport niedostępny: komunikat usługi i ponowienie", /nie odpowiedział na czas/.test(await tekst(strona.locator("#widok"))));
  await ustaw();
  await strona.locator("button", { hasText: "Spróbuj ponownie" }).click();
  await strona.locator("#tabela-config-uruchomienia").waitFor({ timeout: 15000 });
  wynik("raport niedostępny: ponowienie przywraca widok", true);
  await kontekst.close();
  await ustaw({ config_raport: "pusty" });
  const pusty = await otworz(przegladarka, "#/danaco-config/raport");
  await pusty.strona.locator("#tabela-config-raport").waitFor({ timeout: 15000 });
  wynik("raport pusty: komunikat zamiast tabeli", /Rejestr miejsc jest pusty/.test(await tekst(pusty.strona.locator("#tabela-config-raport"))));
  await pusty.kontekst.close();
  await ustaw();
  const brakMiejsca = await otworz(przegladarka, "#/danaco-config/miejsce/nie-ma%2Ftakiego");
  await brakMiejsca.strona.locator("button", { hasText: "Spróbuj ponownie" }).waitFor({ timeout: 15000 });
  wynik("nieznane miejsce: komunikat usługi i ponowienie", /nie istnieje w rejestrze/.test(await tekst(brakMiejsca.strona.locator("#widok"))));
  await brakMiejsca.kontekst.close();
  await ustaw({ config_katalog: "blad" });
  const odczytyKatalogu = async () => ((await licznik()).config || { odczyty: [] }).odczyty.filter((o) => o.nazwa === "katalog").length;
  const przedKatalogiem = await odczytyKatalogu();
  const bezKatalogu = await otworz(przegladarka, adresMiejsca(ID));
  await bezKatalogu.strona.locator("button", { hasText: "Spróbuj ponownie" }).waitFor({ timeout: 15000 });
  await pauza(2500);
  wynik("katalog opcji niedostępny: strona miejsca pokazuje błąd z ponowieniem i pyta o katalog jeden raz", /chwilowo niedostępny/.test(await tekst(bezKatalogu.strona.locator("#widok"))) && (await odczytyKatalogu()) === przedKatalogiem + 1, String((await odczytyKatalogu()) - przedKatalogiem));
  await bezKatalogu.strona.locator("a", { hasText: "Zmień konfigurację" }).first().click();
  await bezKatalogu.strona.locator("button", { hasText: "Spróbuj ponownie" }).waitFor({ timeout: 15000 });
  await pauza(2500);
  wynik("katalog opcji niedostępny: formularz zmiany pokazuje błąd i nie ponawia odczytu sam", /chwilowo niedostępny/.test(await tekst(bezKatalogu.strona.locator("#widok"))) && (await odczytyKatalogu()) === przedKatalogiem + 1);
  await ustaw();
  const poUstawieniu = await odczytyKatalogu();
  await bezKatalogu.strona.locator("button", { hasText: "Spróbuj ponownie" }).click();
  await bezKatalogu.strona.locator("#config-edycja-model").waitFor({ timeout: 15000 });
  wynik("katalog opcji niedostępny: ponowienie przyciskiem przywraca formularz jednym odczytem katalogu", (await odczytyKatalogu()) === poUstawieniu + 1);
  await bezKatalogu.kontekst.close();
  await ustaw({ config_poza_lista: true });
  const pozaListy = await otworz(przegladarka, adresMiejsca(ID, true));
  const zestawMcp = pozaListy.strona.locator("fieldset", { has: pozaListy.strona.locator("legend", { hasText: /^Narzędzia$/ }) });
  const staryMcp = zestawMcp.locator("label", { hasText: "stare-narzedzie (spoza listy opcji)" }).locator("input");
  await staryMcp.waitFor({ timeout: 15000 });
  const licznikZmian = () => tekst(pozaListy.strona.locator(".config-edycja-licznik"));
  wynik("pole wyboru: zapisana wartość spoza listy opcji jest widoczna i zaznaczona, bez zmian w formularzu", (await staryMcp.isChecked()) && /Nic nie zmieniono/.test(await licznikZmian()));
  if ((await zestawMcp.locator("input[type=checkbox]").count()) > 1) {
    const pierwsza = zestawMcp.locator("input[type=checkbox]").first();
    await pierwsza.click();
    await pierwsza.click();
    wynik("pole wyboru: przełączenie innej pozycji nie gubi wartości spoza listy", (await staryMcp.isChecked()) && /Nic nie zmieniono/.test(await licznikZmian()), await licznikZmian());
  }
  await staryMcp.click();
  wynik("pole wyboru: odznaczenie wartości spoza listy jest zmianą i da się ją cofnąć", /Zmiany do sprawdzenia: 1/.test(await licznikZmian()) && !(await staryMcp.isChecked()));
  await staryMcp.click();
  wynik("pole wyboru: ponowne zaznaczenie przywraca stan z odczytu", /Nic nie zmieniono/.test(await licznikZmian()));
  await pozaListy.kontekst.close();
  await ustaw();
  const zlyAdres = await otworz(przegladarka, "#/danaco-config/nie-ma");
  wynik("zły adres zakładki: strona „Nie ma takiej strony”", /Nie ma takiej strony/.test(await tekst(zlyAdres.strona.locator("#widok"))));
  await zlyAdres.kontekst.close();
}

// Karta Hooki: zainstalowane hooki polityki i miejsca, wywołania z 24 h, pusty stan własnych reguł i szablon w trybie „Tylko dziennik”.
const ZDARZENIA_HOOKOW = { PreToolUse: "Przed narzędziem", SessionStart: "Start sesji", CwdChanged: "Zmiana katalogu" };
function hookProbny(zdarzenie, matcher, polecenie, limit, zrodlo, opis, pominiety) {
  return { zdarzenie, zdarzenie_opis: ZDARZENIA_HOOKOW[zdarzenie], matcher, polecenie, program: polecenie.split(" ")[0].split("/").pop(), limit_s: limit, zrodlo, opis, pominiety: pominiety || null };
}
const POLITYKA_PROBNA = [
  hookProbny("PreToolUse", "*", "/usr/local/sbin/danaco-guard-hook narzedzie", 15, "polityka", "Straż serwera: odrzuca polecenia niezgodne z zasadami."),
  hookProbny("SessionStart", "", "/usr/local/sbin/danaco-language-hook", 10, "polityka", "Język: przypomina o pracy po polsku."),
];
const HOOKI_ZAINSTALOWANE = {
  ok: true, serwer: "danaco-server", zdarzenia: ZDARZENIA_HOOKOW,
  serwery: {
    "danaco-server": { polityka: POLITYKA_PROBNA, blad_polityki: null, miejsca: [{ id: "danaco-official/admin-terminal", z_polityki: true, pomijane: ["danaco-language-hook"], hooki: [
      { ...POLITYKA_PROBNA[0] }, { ...POLITYKA_PROBNA[1], pominiety: "pelny" },
      hookProbny("CwdChanged", "", "/usr/local/sbin/danaco-directory-hook", 5, "miejsce", "Katalog roboczy: pilnuje zmiany katalogu sesji.")] }] },
    "danaco-nexus": { polityka: [POLITYKA_PROBNA[0]], blad_polityki: null, miejsca: [] },
  },
  statystyki: {
    "danaco-server": { serwer: "danaco-server", pliki: 12, czesciowe: false, grupy: [
      { program: "danaco-guard-hook", zdarzenie: "PreToolUse", wywolania: 40, ok: 37, blokady: 3, bledy: 0, czas_ms_sredni: 18, czas_ms_maks: 70 },
      { program: "danaco-language-hook", zdarzenie: "SessionStart", wywolania: 9, ok: 8, blokady: 0, bledy: 1, czas_ms_sredni: 12, czas_ms_maks: 30 }] },
    "danaco-nexus": { blad: "Serwer nie odpowiada." },
  },
};
const HOOKI_REGULY = {
  ok: true, sciezka: "danaco-server-config/hooks/work-mode/hook-rules.json", baza: "b1", dokument: { format: 1, rules: [] }, schemat: {}, stan: {},
  zdarzenia: [{ nazwa: "PreToolUse", blokuje: true, zarejestrowane: true, limit_s: 15, akcje: ["block", "allow", "ask", "add_context", "run", "notify", "log"] },
    { nazwa: "SessionStart", blokuje: false, zarejestrowane: true, limit_s: 10, akcje: ["add_context", "run", "notify", "log"] }],
  akcje: [["block", "Zablokuj"], ["allow", "Zezwól"], ["ask", "Zapytaj"], ["add_context", "Dodaj kontekst"], ["run", "Uruchom"], ["notify", "Powiadom"], ["log", "Zapisz w dzienniku"]].map(([id, etykieta]) => ({ id, etykieta })),
  stale: [{ id: "kosz", nazwa: "Kasowanie tylko przez kosz" }], nieblokowalne: [], zmienne: ["tool", "command"], engine: { dostepny: true, powod: null }, serwer: "danaco-server", ryzyko: {}, potrzeby: null,
};
async function trasyHookow(kontekst) {
  await kontekst.route(/\/api\/danaco-config\/hooki\/zainstalowane(\?|$)/, (t) => t.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(HOOKI_ZAINSTALOWANE) }));
  await kontekst.route(/\/api\/danaco-config\/hooki\/scope(\?|$)/, (t) => t.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ok: true, miejsca: [], serwery: { "danaco-server": 39, "danaco-nexus": 30 } }) }));
  await kontekst.route(/\/api\/danaco-config\/hooki\/journal(\?|$)/, (t) => t.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ok: true, wpisy: [] }) }));
  await kontekst.route(/\/api\/danaco-config\/hooki(\?|$)/, (t) => t.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(HOOKI_REGULY) }));
}

async function scenariuszHookow(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/danaco-config/hooki", { przedWejsciem: trasyHookow });
  await strona.getByText("Zainstalowane hooki").first().waitFor({ timeout: 20000 });
  await strona.getByText("Nie ma jeszcze własnych reguł").waitFor({ timeout: 20000 });
  const widok = await tekst(strona.locator("#widok"));
  wynik("hooki: teksty widoku bez słowa zakazanego nr 1 (nazwy własne Code CLI są poza widokiem)", !SLOWO_ZAKAZANE_NR_1.test(widok), (widok.match(new RegExp(".{0,40}" + SLOWO_ZAKAZANE_NR_1.source + ".{0,40}", "i")) || [""])[0]);
  wynik("hooki: polityka serwera z poleceniem, limitem i opisem po polsku",
    /danaco-guard-hook narzedzie/.test(widok) && /15 s/.test(widok) && /Straż serwera/.test(widok) && /Przed narzędziem/.test(widok), widok.slice(0, 400));
  wynik("hooki: wywołania z 24 h z blokadami i błędami", /Wywołania w 24 h/.test(widok) && /40/.test(widok) && /18 ms/.test(widok));
  await strona.locator("select").filter({ hasText: "danaco-official/admin-terminal" }).selectOption("danaco-official/admin-terminal");
  await pauza(300);
  const miejsce = await tekst(strona.locator("#widok"));
  wynik("hooki: miejsce pokazuje hook pominięty i hook dodatkowy miejsca", /Pominięty/i.test(miejsce) && /danaco-directory-hook/.test(miejsce) && /Zmień w edytorze miejsca/i.test(miejsce), miejsce.slice(0, 1500));
  await strona.getByRole("button", { name: "danaco-nexus", exact: true }).click();
  await pauza(300);
  wynik("hooki: drugi serwer z komunikatem o niedostępnych wywołaniach", /Serwer nie odpowiada/.test(await tekst(strona.locator("#widok"))));
  wynik("hooki: stan pusty własnych reguł z „Dodaj regułę” i szablonami", await strona.getByRole("button", { name: "Dodaj regułę" }).count() === 1 && await strona.locator(".hooki-szablon-przycisk").count() >= 5);
  await zrzut(strona, "hooki-zainstalowane");
  await strona.locator(".hooki-szablon-przycisk", { hasText: /Wymuszon(y push|e wysłanie zmian) w git/ }).click(); // druga nazwa po scaleniu tekstów hooków (W08)
  await pauza(400);
  const formularz = await tekst(strona.locator("#widok"));
  wynik("hooki: szablon wypełnia formularz w trybie „Tylko dziennik” z niezapisanymi zmianami",
    /Tylko dziennik/.test(formularz) && await strona.locator("#hooki-niezapisane").isVisible() && /git push --force/.test(formularz), formularz.slice(-600));
  await dostepnosc(strona, "karta hooki");
  // Historia reguł: przejście do karty „Instrukcje i polityka” › Historia z filtrem „Reguły hooków”, różnice zapisu i cofnięcie przez okno.
  await kontekst.route(/\/api\/danaco-config\/historia-zasobow(\?|$)/, (t) => t.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ok: true, zmiany: [
    { commit: "a1b2c3d", pelny: "a1b2c3d".padEnd(40, "0"), temat: "Panel: reguły hooków — git-push-force", czas: "2026-10-14T18:00:00Z", autor: "wlasciciel", zakres: "hook-rules/hooki", pliki: ["danaco-server-config/hooks/work-mode/hook-rules.json"], mozna_cofnac: true },
    { commit: "b2c3d4e", pelny: "b2c3d4e".padEnd(40, "0"), temat: "Panel: narzędzia MCP — danaco-lex/agent", czas: "2026-10-14T17:00:00Z", autor: "wlasciciel", zakres: "mcp/danaco-lex/agent", pliki: ["danaco-mcp-config/serwery.tsv"], mozna_cofnac: true },
  ] }) }));
  await kontekst.route(/\/api\/danaco-config\/zmiana-zasobu(\?|$)/, (t) => t.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ok: true, roznice: "diff --git a/hook-rules.json b/hook-rules.json\n--- a/hook-rules.json\n+++ b/hook-rules.json\n@@ -1,2 +1,3 @@\n {\n+  \"id\": \"git-push-force\",\n   \"reguly\": []\n", przyciete: true }) }));
  await strona.getByRole("button", { name: "Historia i cofanie" }).click();
  await strona.getByText("Panel: reguły hooków — git-push-force").waitFor({ timeout: 15000 });
  const historia = await tekst(strona.locator("#widok"));
  wynik("hooki: „Historia i cofanie” otwiera historię z filtrem „Reguły hooków”", (await strona.getByRole("button", { name: /^Reguły hooków \(1\)/ }).getAttribute("aria-pressed")) === "true"
    && !/narzędzia MCP — danaco-lex/.test(historia), historia.slice(0, 400));
  await strona.getByRole("button", { name: "Pokaż różnice" }).first().click();
  await strona.locator(".config-historia-zasobow-roznice").waitFor({ timeout: 8000 });
  wynik("hooki: historia pokazuje różnice zapisu w widoku różnic i przycisk cofnięcia", /git-push-force/.test(await tekst(strona.locator(".config-historia-zasobow-roznice"))) && (await strona.locator(".config-historia-zasobow-roznice table").count()) >= 1
    && (await strona.getByRole("button", { name: "Cofnij…" }).count()) === 1);
  wynik("hooki: różnice przycięte do 64 KB mają jedną uwagę", (await strona.getByText("Różnice przycięto do 64 KB.").count()) === 1);
  await strona.getByRole("button", { name: /^Wszystkie \(2\)/ }).click();
  wynik("historia: filtr „Wszystkie” pokazuje zmiany wszystkich rodzajów", /narzędzia MCP — danaco-lex/.test(await tekst(strona.locator("#widok"))));
  await dostepnosc(strona, "historia zmian z filtrem");
  wynik("hooki: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Blokady przeładowania po nowej wersji programu (A09-02, D-44) ---------- */

// Strony w dwóch wersjach programu powstają z tego samego szablonu co zywa.html: „stub” to wersja, którą podaje serwer próbny (usługa i pakiety widoków),
// „wydanie-b” to nowe wydanie, które pojawia się w trakcie edycji.
function przygotujStronyWersji() {
  const aplikacja = path.join(__dirname, "..", "..");
  const kod = [
    "import json, sys",
    "from pathlib import Path",
    "from danaco_diagnostic.strona import wygeneruj",
    "katalog, szablon = Path(sys.argv[1]), Path(sys.argv[2])",
    "stan = json.loads((katalog / 'stan.json').read_text(encoding='utf-8'))",
    "for plik, wersja in (('zywa-a.html', 'stub'), ('zywa-b.html', 'wydanie-b')):",
    "    (katalog / plik).write_text(wygeneruj(stan, szablon, wersja), encoding='utf-8')",
  ].join("\n");
  execFileSync("python3", ["-B", "-c", kod, katalog, path.join(aplikacja, "szablon", "index.html")], { cwd: aplikacja, env: { ...process.env, PYTHONPATH: aplikacja } });
}

const IGNOROWANE_BLEDY_WERSJI = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED|ERR_EMPTY|ERR_INCOMPLETE|ERR_NETWORK/;
// Licznik odpowiedzi na pytanie o wersję programu: nowa wersja zgłoszona przed pierwszym sprawdzeniem przeładowałaby stronę bez sygnału scenariusza.
const LICZNIK_ZDROWIA = () => {
  const zwykly = window.fetch;
  const licznikZdrowia = { rozpoczete: 0, w_toku: 0 };
  Object.defineProperty(window, "__zdrowie", { value: licznikZdrowia });
  window.fetch = function (zasob, ...reszta) {
    if (!/\/api\/zdrowie$/.test(String((zasob && zasob.url) || zasob))) return zwykly.call(this, zasob, ...reszta);
    licznikZdrowia.rozpoczete += 1;
    licznikZdrowia.w_toku += 1;
    return zwykly.call(this, zasob, ...reszta).finally(() => { licznikZdrowia.w_toku -= 1; });
  };
};
const pobraniaStrony = async () => ((await licznik()).pobrania || {})["/"] || 0;
const wydajNowaWersje = () => P.stub("/_ustaw", { wersja: "wydanie-b", plik_strony: "zywa-b.html" });

async function otworzZWersja(przegladarka, trasa) {
  const kontekst = await przegladarka.newContext({ viewport: { width: 1366, height: 1400 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: "light", reducedMotion: "reduce" });
  await kontekst.addInitScript(() => { try { sessionStorage.setItem("danaco-diagnostic-sesja", "sesja-testowa"); } catch (_) { /* brak pamięci karty */ } });
  await kontekst.addInitScript(LICZNIK_ZDROWIA);
  const strona = await kontekst.newPage();
  const bledy = [];
  strona.on("console", (m) => { if (["error", "warning"].includes(m.type()) && !IGNOROWANE_BLEDY_WERSJI.test(m.text())) bledy.push(m.text()); });
  strona.on("pageerror", (blad) => bledy.push("wyjątek: " + blad.message));
  await strona.goto(P.STUB + "/" + trasa);
  await strona.waitForFunction(() => /Na żywo|Dane nieaktualne/.test((document.querySelector("#stan-polaczenia") || {}).textContent || ""), null, { timeout: 15000 });
  await strona.waitForFunction(() => window.__zdrowie.rozpoczete >= 2 && window.__zdrowie.w_toku === 0, null, { timeout: 15000 });
  return { kontekst, strona, bledy };
}

// Zdarzenie powrotu na pierwszy plan ma własny odstęp 2 s od poprzedniego sprawdzenia wersji; idzie w osobnym zadaniu strony, bo wywołane wprost w `evaluate`
// mogłoby przeładować stronę, zanim wynik `evaluate` wróci.
async function sygnalPowrotu(strona) {
  await pauza(2300);
  await strona.evaluate(() => { setTimeout(() => window.dispatchEvent(new Event("focus")), 0); }).catch((blad) => {
    if (!/Execution context was destroyed/.test(blad.message)) throw blad;
  });
}

async function czekajNa(warunek, limit) {
  for (const koniec = Date.now() + limit; Date.now() < koniec;) {
    if (await warunek()) return true;
    await pauza(100);
  }
  return false;
}

// Pole traci fokus, żeby ogólna blokada „aktywne pole z wartością” nie zasłaniała rejestracji komponentu, którą sprawdza przypadek.
const rozmyj = (strona) => strona.evaluate(() => { if (document.activeElement && document.activeElement !== document.body) document.activeElement.blur(); });
const karta = (strona, nazwa) => strona.locator("#widok").getByText(nazwa, { exact: true }).first().click();
const przycisk = (strona, nazwa) => strona.getByRole("button", { name: nazwa, exact: true }).click();

const PRZYPADKI_BLOKAD = [
  ["blokada edycji miejsca", adresMiejsca(ID, true), { zmien: (s) => s.getByLabel("Nazwa", { exact: true }).fill("Nowa nazwa miejsca"), odrzuc: (s) => przycisk(s, "Odrzuć zmiany") }],
  ["blokada polityki serwera", "#/danaco-config/zasoby", {
    otworz: (s) => karta(s, "Polityka serwera"), zmien: (s) => s.getByLabel("Język odpowiedzi modelu").fill("pl-PL"), odrzuc: (s) => przycisk(s, "Odrzuć zmiany"),
  }],
  ["blokada podagentów w tle", "#/danaco-config/zasoby", {
    otworz: (s) => karta(s, "Podagenci w tle"), zmien: (s) => s.getByLabel("Najwięcej podagentów pracujących naraz w jednej sesji.").fill("9"), odrzuc: (s) => przycisk(s, "Odrzuć zmiany"),
  }],
  ["blokada zmiennych Danaco", "#/danaco-config/zasoby", {
    otworz: (s) => karta(s, "Zmienne Danaco"), zmien: (s) => s.getByLabel("Wartość DANACO_CODE_CLI_STAGING_GRACE_MINUTES").fill("45"), odrzuc: (s) => przycisk(s, "Odrzuć zmiany"),
  }],
  ["blokada nowego miejsca", "#/danaco-config/zasoby", {
    otworz: (s) => karta(s, "Nowe miejsce"), zmien: (s) => s.getByLabel("Projekt", { exact: true }).fill("projekt-probny"), odrzuc: (s) => przycisk(s, "Wyczyść formularz"),
  }],
  ["blokada reguły hooka", "#/danaco-config/hooki", {
    zmien: async (s) => { await przycisk(s, "Dodaj regułę"); await s.getByLabel("Nazwa", { exact: true }).fill("Reguła próbna"); },
  }],
];

// Nowe wydanie pojawia się w trakcie edycji formularza: strona się nie przeładowuje i pokazuje komunikat z przyciskiem; po odrzuceniu zmian przeładowuje się sama.
async function przypadekBlokady(przegladarka, nazwa, trasa, kroki) {
  await ustaw({ wersja: "stub", plik_strony: "zywa-a.html" });
  const { kontekst, strona, bledy } = await otworzZWersja(przegladarka, trasa);
  try {
    if (kroki.otworz) await kroki.otworz(strona);
    await pauza(500);
    await kroki.zmien(strona);
    await rozmyj(strona);
    await strona.evaluate(() => { window.__stara = true; });
    const przed = await pobraniaStrony();
    await wydajNowaWersje();
    await sygnalPowrotu(strona);
    const komunikat = await strona.locator("#nowa-wersja:not([hidden])").waitFor({ timeout: 8000 }).then(() => true, () => false);
    const bezPrzeladowania = komunikat && (await strona.evaluate(() => window.__stara === true)) && (await pobraniaStrony()) === przed;
    wynik(nazwa + ": niezapisana zmiana wstrzymuje przeładowanie i pokazuje komunikat o nowej wersji", bezPrzeladowania, "pobrania strony " + (await pobraniaStrony()) + " zamiast " + przed);
    if (kroki.odrzuc && bezPrzeladowania) {
      await kroki.odrzuc(strona);
      await sygnalPowrotu(strona);
      wynik(nazwa + ": po odrzuceniu zmian strona przeładowuje się na nową wersję", await czekajNa(async () => (await pobraniaStrony()) > przed, 10000));
    }
    wynik(nazwa + ": brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  } catch (blad) {
    wynik(nazwa + ": przypadek przerwany wyjątkiem", false, String(blad.message).split("\n")[0]);
  } finally {
    await kontekst.close();
  }
}

async function scenariuszBlokadPrzeladowania(przegladarka) {
  przygotujStronyWersji();
  for (const [nazwa, trasa, kroki] of PRZYPADKI_BLOKAD) await przypadekBlokady(przegladarka, nazwa, trasa, kroki);
  // Sterowanie: ten sam widok bez zmian przeładowuje się na nową wersję, więc żadna rejestracja nie zostaje prawdziwa na stałe.
  await ustaw({ wersja: "stub", plik_strony: "zywa-a.html" });
  const { kontekst, strona, bledy } = await otworzZWersja(przegladarka, "#/danaco-config/hooki");
  await pauza(500);
  const przed = await pobraniaStrony();
  await wydajNowaWersje();
  await sygnalPowrotu(strona);
  wynik("blokady: karta Hooki bez zmian przeładowuje się na nową wersję", await czekajNa(async () => (await pobraniaStrony()) > przed, 10000));
  wynik("blokady: (bez zmian) brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszTelefonu(przegladarka) {
  await ustaw();
  for (const trasa of ["#/danaco-config","#/danaco-config/alarmy", "#/danaco-config/raport", "#/danaco-config/wersje", "#/danaco-config/konfiguracja", "#/danaco-config/historia", adresMiejsca(KANCELARIA), adresMiejsca(ID, true)]) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, trasa, { szerokosc: 400, wysokosc: 800 });
    await strona.locator("h1").waitFor({ timeout: 15000 });
    await strona.waitForFunction(() => !document.querySelector("#widok .ladowanie"), null, { timeout: 15000 });
    await pauza(300);
    wynik("telefon 400 px " + trasa + ": bez poziomego przewijania", await bezNadmiaru(strona));
    wynik("telefon 400 px " + trasa + ": brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
    if (trasa === "#/danaco-config") {
      await dostepnosc(strona, "uruchomienia 400 px");
      await zrzut(strona, "danaco-config-telefon");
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
    const wszystkie = { scenariuszUruchomien, scenariuszAlarmowIRaportu, scenariuszWersji, scenariuszKonfiguracji, scenariuszKonfliktuPodgladu, scenariuszMiejscaIHistorii, scenariuszStanow, scenariuszHookow, scenariuszBlokadPrzeladowania, scenariuszTelefonu };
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
