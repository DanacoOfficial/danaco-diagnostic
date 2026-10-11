// Scenariusze podglądu i edycji repozytorium konfiguracji w prawdziwej przeglądarce na serwerze próbnym API: stan i drzewo plików, plik z różnicami gita
// (czerwone i zielone), historia pliku i repozytorium, edycja z kontrolą, zatwierdzeniem, testami i wdrożeniem, potwierdzenie ryzyka, cofnięcie zmiany,
// wdrożenie i testy katalogu, stany błędu, telefon i axe-core. Odpowiedzi pochodzą z pliku konfiguracja.json z prawdziwego repozytorium git (testy/dane_config.py).
// Uruchomienie: node repozytorium-konfiguracji.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenariusze.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./kolejka.cjs");
const { pomoce } = require("./pomoce-config.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const KOD_BRAK_PRZEGLADARKI = 3;
const DANE = JSON.parse(fs.readFileSync(path.join(katalog, "konfiguracja.json"), "utf8"));
const P = pomoce(katalog, port);
const { wynik, licznik, ustaw, pauza, tekst, otworz, bezNadmiaru, zrzut, dostepnosc } = P;
const S = DANE.stale;
const SERWER = "danaco-nexus";
const BAZA = `#/serwer/${SERWER}/konfiguracja`;
const adres = (sciezka, parametry) => BAZA + (sciezka ? "/" + encodeURIComponent(sciezka) : "") + (parametry ? "?" + parametry : "");
const blokK = (strona, klucz) => strona.locator(`section[data-klucz="blok|${klucz}"]`);

async function otworzPlik(przegladarka, sciezka, parametry, opcje) {
  const o = await otworz(przegladarka, adres(sciezka, parametry), opcje);
  await o.strona.locator(".konfiguracja-plik-karty").waitFor({ timeout: 15000 });
  return o;
}

/* ---------- Przegląd repozytorium ---------- */

async function scenariuszPrzegladu(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, BAZA);
  await strona.locator(".konfiguracja-drzewo-lista").waitFor({ timeout: 15000 });
  wynik("repozytorium: tytuł i nagłówek", (await strona.title()).includes("Repozytorium konfiguracji") && /Repozytorium konfiguracji/.test(await strona.locator("h1").innerText()));
  const statystyki = await tekst(strona.locator(".statystyki"));
  wynik("repozytorium: gałąź, niezatwierdzone zmiany i ostatnie zatwierdzenie", /main/.test(statystyki) && /3\s+Niezatwierdzone/i.test(statystyki) && /Zmiana wartości w danych/.test(statystyki), statystyki);
  wynik("repozytorium: ostrzeżenie o niezatwierdzonych zmianach", /niezatwierdzone zmiany \(3\)/.test(await tekst(strona.locator("#widok"))));
  wynik("repozytorium: pozycja w temacie Narzędzia panelu", await (async () => {
    await strona.locator("#przycisk-panelu").click();
    await strona.locator("#panel-nawigacji").waitFor({ state: "visible" });
    const ok = (await strona.locator('#panel-nawigacji a[aria-current="page"]', { hasText: "Repozytorium konfiguracji" }).count()) === 1;
    await strona.keyboard.press("Escape");
    return ok;
  })());
  wynik("drzewo: katalog z liczbą plików i plik główny z oznaczeniem zmiany", /danaco-serwer-config\s*12/.test(await tekst(strona.locator(".konfiguracja-drzewo"))) && (await strona.locator('.konfiguracja-drzewo-plik[href$="README.md"] .konfiguracja-drzewo-zmiana').count()) === 1);
  const katalogu = strona.locator(".konfiguracja-drzewo-katalog", { hasText: "danaco-serwer-config" });
  wynik("drzewo: katalog zwinięty z aria-expanded", (await katalogu.getAttribute("aria-expanded")) === "false");
  await katalogu.click();
  wynik("drzewo: rozwinięcie pokazuje podkatalogi", (await katalogu.getAttribute("aria-expanded")) === "true" && (await strona.locator(".konfiguracja-drzewo-katalog", { hasText: /^\s*rules/ }).count()) === 1);
  await strona.locator(".konfiguracja-drzewo-pole").fill("zywy");
  const wyniki = await strona.locator(".konfiguracja-drzewo-plik").allInnerTexts();
  wynik("drzewo: wyszukiwanie po ścieżce pokazuje pełne ścieżki", wyniki.length === 1 && /rules\/zywy\.conf/.test(wyniki[0]), JSON.stringify(wyniki));
  await strona.locator(".konfiguracja-drzewo-pole").fill("takiego-nie-ma");
  wynik("drzewo: wyszukiwanie bez wyniku", /Żaden plik nie pasuje/.test(await tekst(strona.locator(".konfiguracja-drzewo"))));
  await strona.locator(".konfiguracja-drzewo-pole").fill("");
  const zmiany = await strona.locator(".repozytorium-konfiguracji-zmiany li").allInnerTexts();
  wynik("niezatwierdzone: trzy pliki z rodzajem zmiany", zmiany.length === 3 && /Zmieniony\s+README\.md/.test(zmiany[0]) && /Nowy, nieśledzony/.test(zmiany[2]), JSON.stringify(zmiany));
  const historia = await strona.locator(".konfiguracja-historia-pozycja").count();
  wynik("historia repozytorium: zatwierdzenia z autorem i tematem", historia === DANE.historie[""].wpisy.length && /Zmiana wartości w danych/.test(await tekst(strona.locator(".konfiguracja-historia-pozycja").first())), String(historia));
  await strona.locator(".konfiguracja-historia-pozycja").first().locator("button", { hasText: "Pokaż pliki" }).click();
  await strona.locator(".konfiguracja-historia-pliki a").first().waitFor({ timeout: 10000 });
  wynik("historia repozytorium: pliki zatwierdzenia z liczbą wierszy i odnośnikiem do różnic", /\+1 −1/.test(await tekst(strona.locator(".konfiguracja-historia-pliki").first())) && (await strona.locator('.konfiguracja-historia-pliki a[href*="karta=roznice"]').count()) >= 1);
  await dostepnosc(strona, "repozytorium 1366 px");
  await zrzut(strona, "repozytorium-konfiguracji");
  wynik("repozytorium: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Plik: treść, różnice, historia ---------- */

async function scenariuszPliku(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworzPlik(przegladarka, S.dokumentacja);
  await strona.locator(".konfiguracja-plik-tresc").waitFor({ timeout: 15000 });
  const tresc = await tekst(strona.locator(".konfiguracja-plik-tresc"));
  wynik("plik: treść z roboczej wersji", /Dostęp SSH tylko kluczem/.test(tresc) && /Zasady serwera/.test(tresc), tresc);
  wynik("plik: ostrzeżenie o niezatwierdzonych zmianach z odnośnikiem do różnic", /niezatwierdzone zmiany/.test(await tekst(strona.locator(".konfiguracja-plik-tresc-karty"))) && (await strona.locator('.konfiguracja-plik-tresc-karty a[href*="karta=roznice"]').count()) === 1);
  wynik("plik: cztery karty, bieżąca to Treść", (await strona.locator(".konfiguracja-plik-karta").allInnerTexts()).join() === "Treść,Różnice,Historia,Edycja" && (await strona.locator('.konfiguracja-plik-karta[aria-current="page"]').innerText()) === "Treść");
  wynik("plik: drzewo rozwija katalogi wskazanego pliku i zaznacza go", (await strona.locator('.konfiguracja-drzewo-plik[aria-current="page"]').count()) === 1 && (await strona.locator('.konfiguracja-drzewo-plik[aria-current="page"]').innerText()).includes("zasady-serwera.md"));
  await strona.locator(".konfiguracja-plik-karta", { hasText: "Różnice" }).click();
  await strona.locator(".roznice-wiersz-dodany").first().waitFor({ timeout: 10000 });
  const dodany = await tekst(strona.locator(".roznice-wiersz-dodany").first());
  wynik("różnice: dodany wiersz na zielono ze znakiem „+” i opisem dla czytnika", /\+/.test(dodany) && /dodany wiersz/.test(dodany) && /Dostęp SSH tylko kluczem/.test(dodany), dodany);
  wynik("różnice: licznik zmian i brak „null” w numerach wierszy", /\+1 −0 w 1 zmianie/.test(await tekst(strona.locator(".roznice-liczby"))) && !/null/.test(await tekst(strona.locator(".roznice-tabela"))));
  const wierszyPrzed = await strona.locator(".roznice-wiersz").count();
  await strona.locator("button", { hasText: "Pokaż cały plik" }).click();
  await strona.waitForFunction((n) => document.querySelectorAll(".roznice-wiersz").length > n, wierszyPrzed, { timeout: 10000 });
  wynik("różnice: przełącznik pokazuje cały plik", (await strona.locator(".roznice-wiersz").count()) > wierszyPrzed && (await strona.locator("button", { hasText: "Pokaż tylko zmiany" }).getAttribute("aria-pressed")) === "true");
  await strona.locator(".konfiguracja-plik-karta", { hasText: "Historia" }).click();
  await strona.locator(".konfiguracja-historia-lista").waitFor({ timeout: 10000 });
  const wpisy = await strona.locator(".konfiguracja-historia-pozycja").allInnerTexts();
  wynik("historia pliku: zatwierdzenia dotyczące tylko tego pliku", wpisy.length === DANE.historie[S.dokumentacja].wpisy.length && wpisy.length === 2 && /Konta administracyjne i sekrety/.test(wpisy[0]) && /Dodanie zasad serwera/.test(wpisy[1]), JSON.stringify(wpisy.map((w) => w.slice(0, 80))));
  await strona.locator(".konfiguracja-historia-pozycja").first().locator("a", { hasText: "Różnice" }).click();
  await strona.locator(".roznice-wiersz-dodany").first().waitFor({ timeout: 10000 });
  const zatwierdzenie = await tekst(strona.locator(".konfiguracja-plik-tresc-karty"));
  wynik("różnice zatwierdzenia: opis, dodane i usunięte wiersze", /Zmiana wprowadzona zatwierdzeniem/.test(zatwierdzenie) && (await strona.locator(".roznice-wiersz-usuniety").count()) >= 1 && /dwa konta administracyjne/.test(zatwierdzenie), zatwierdzenie.slice(0, 300));
  await strona.locator(".konfiguracja-plik-karta", { hasText: "Historia" }).click();
  await strona.locator(".konfiguracja-historia-pozycja").nth(1).locator("a", { hasText: "Treść w tej wersji" }).click();
  await strona.locator(".konfiguracja-plik-tresc").waitFor({ timeout: 10000 });
  const stara = await tekst(strona.locator(".konfiguracja-plik-tresc-karty"));
  wynik("treść w starszej wersji: baner z rewizją i brak późniejszych wierszy", /Widzisz plik w rewizji/.test(stara) && !/Hasła trzymamy/.test(stara) && /jedno konto administracyjne/.test(stara) && (await strona.locator(".konfiguracja-plik-karta", { hasText: "Edycja" }).count()) === 0, stara.slice(0, 300));
  await dostepnosc(strona, "plik 1366 px");
  await zrzut(strona, "repozytorium-konfiguracji-plik");
  await kontekst.close();

  const naZywo = await otworzPlik(przegladarka, S.na_zywo);
  await naZywo.strona.locator(".konfiguracja-plik-ryzyka").waitFor({ timeout: 10000 });
  const zywy = await tekst(naZywo.strona.locator(".konfiguracja-plik-tresc-karty"));
  wynik("plik dowiązany do systemu: ryzyko „Zmienia system od razu” i plik na serwerze", /Zmienia system od razu/.test(zywy) && /zywy\.conf \(dowiązanie: zmiana działa od razu\)/.test(zywy), zywy.slice(0, 400));
  await naZywo.kontekst.close();

  const brak = await otworzPlik(przegladarka, "danaco-serwer-config/nie-ma.md");
  await brak.strona.locator(".konfiguracja-plik-tresc-karty .komunikat").waitFor({ timeout: 10000 });
  wynik("brak pliku: komunikat zamiast pustej strony", /Takiego pliku nie ma w tej wersji/.test(await tekst(brak.strona.locator(".konfiguracja-plik-tresc-karty"))));
  await brak.kontekst.close();
  wynik("plik: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
}

/* ---------- Edycja z zatwierdzeniem ---------- */

async function scenariuszEdycji(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworzPlik(przegladarka, S.ustawienia, "karta=edycja");
  await strona.locator("#konfiguracja-edytor").waitFor({ timeout: 15000 });
  const poczatkowa = await strona.locator("#konfiguracja-edytor").inputValue();
  wynik("edycja: pole treści z zawartością pliku i przyciski wyłączone bez zmian", /x=1/.test(poczatkowa) && (await strona.locator('button[data-opis^="Zapisuje plik"]').isDisabled()) && (await strona.locator('button[data-opis^="Sprawdza składnię"]').isDisabled()));
  wynik("edycja: opis zatwierdzenia z propozycją, opcje testów i wdrożenia", (await strona.locator("#konfiguracja-edytor-komunikat").inputValue()) === "Zmiana pliku zwykly.conf" && (await strona.locator(".konfiguracja-edycja-opcja", { hasText: "Uruchom testy katalogu" }).count()) === 1 && (await strona.locator(".konfiguracja-edycja-opcja", { hasText: "Wdróż po zapisie" }).count()) === 1);
  await strona.locator("#konfiguracja-edytor").fill(poczatkowa + S.dopisek);
  wynik("edycja: wskaźnik niezapisanych zmian", /Niezapisane zmiany/.test(await tekst(strona.locator("#konfiguracja-edytor-stan"))));
  await strona.locator('button[data-opis^="Sprawdza składnię"]').click();
  await strona.locator(".konfiguracja-edycja-sprawdzenie").waitFor({ timeout: 10000 });
  const sprawdzenie = await tekst(strona.locator(".konfiguracja-edycja-sprawdzenie"));
  wynik("sprawdzenie: różnica z dopisanym wierszem, bez kontroli składni dla zwykłego pliku", /\+1/.test(sprawdzenie) && /w=4/.test(sprawdzenie) && /nie ma kontroli składni/.test(sprawdzenie), sprawdzenie);
  await strona.locator("#konfiguracja-edytor-komunikat").fill("Dopisanie zmiennej w");
  await strona.locator(".konfiguracja-edycja-opcja", { hasText: "Uruchom testy katalogu" }).locator("input").check();
  await strona.locator(".konfiguracja-edycja-opcja", { hasText: "Wdróż po zapisie" }).locator("input").check();
  await strona.locator('button[data-opis^="Zapisuje plik"]').click();
  await strona.locator(".konfiguracja-edycja-wynik").waitFor({ timeout: 15000 });
  const zapisano = await tekst(strona.locator(".konfiguracja-edycja-wynik"));
  wynik("zapis: zatwierdzenie na gałęzi, bez wypchnięcia, z wynikiem testów i wdrożenia", /Zapisano plik i zatwierdzono zmianę/.test(zapisano) && /nic nie wypchnięto/.test(zapisano) && /Testy zaliczone/.test(zapisano) && /Zakończone powodzeniem/.test(zapisano), zapisano.slice(0, 500));
  wynik("zapis: wyjście wdrożenia i testów widoczne", /wdroz /.test(zapisano) || (await strona.locator(".konfiguracja-wdrozenie-wyjscie").count()) >= 1);
  const l = await licznik();
  const zapis = l.config.konfiguracja.find((x) => x.operacja === "zapisz");
  wynik("zapis: do usługi poszedł znacznik wersji, opis, testy i wdrożenie", zapis && zapis.sciezka === S.ustawienia && zapis.komunikat === "Dopisanie zmiennej w" && zapis.testy === true && zapis.wdroz === true && /^1760000000\d{3}-1-1-1$/.test(zapis.zmieniono_ns), JSON.stringify(zapis));
  wynik("zapis: po zatwierdzeniu formularz pokazuje świeży stan", /Bez zmian względem odczytu/.test(await tekst(strona.locator("#konfiguracja-edytor-stan"))));
  await zrzut(strona, "repozytorium-konfiguracji-edycja");
  await kontekst.close();

  const krytyczny = await otworzPlik(przegladarka, S.krytyczny, "karta=edycja");
  const k = krytyczny.strona;
  await k.locator("#konfiguracja-edytor").waitFor({ timeout: 15000 });
  await k.locator("#konfiguracja-edytor").fill((await k.locator("#konfiguracja-edytor").inputValue()) + "# komentarz\n");
  await k.locator('button[data-opis^="Sprawdza składnię"]').click();
  await k.locator(".konfiguracja-edycja-ostrzezenie").waitFor({ timeout: 10000 });
  const ryzyko = await tekst(k.locator(".konfiguracja-edycja-ostrzezenie"));
  wynik("plik krytyczny: sprawdzenie wymaga potwierdzenia ryzyka z opisem", /Ta zmiana wymaga potwierdzenia/.test(ryzyko) && /Plik krytyczny/.test(ryzyko), ryzyko);
  await k.locator("#konfiguracja-edytor-komunikat").fill("Komentarz w sudoers");
  wynik("plik krytyczny: zapis zablokowany do czasu potwierdzenia", await k.locator('button[data-opis^="Zapisuje plik"]').isDisabled());
  await k.locator(".konfiguracja-edycja-ostrzezenie input[type=checkbox]").check();
  wynik("plik krytyczny: potwierdzenie odblokowuje zapis", !(await k.locator('button[data-opis^="Zapisuje plik"]').isDisabled()));
  await k.locator('button[data-opis^="Zapisuje plik"]').click();
  await k.locator(".konfiguracja-edycja-wynik").waitFor({ timeout: 15000 });
  const l2 = await licznik();
  const poPotwierdzeniu = l2.config.konfiguracja.filter((x) => x.operacja === "zapisz").pop();
  wynik("plik krytyczny: do usługi poszło potwierdzenie ścieżką pliku", poPotwierdzeniu.potwierdzam === S.krytyczny, JSON.stringify(poPotwierdzeniu));
  await krytyczny.kontekst.close();

  const bledny = await otworzPlik(przegladarka, S.json, "karta=edycja");
  const b = bledny.strona;
  await b.locator("#konfiguracja-edytor").waitFor({ timeout: 15000 });
  await b.locator("#konfiguracja-edytor").fill('{"a": ');
  await b.locator("#konfiguracja-edytor-komunikat").fill("Zła składnia");
  await b.locator('button[data-opis^="Sprawdza składnię"]').click();
  await b.locator(".konfiguracja-edycja-sprawdzenie").waitFor({ timeout: 10000 });
  wynik("składnia: błąd JSON z numerem wiersza już przy sprawdzeniu", /odrzuca treść/.test(await tekst(b.locator(".konfiguracja-edycja-sprawdzenie"))), await tekst(b.locator(".konfiguracja-edycja-sprawdzenie")));
  await b.locator('button[data-opis^="Zapisuje plik"]').click();
  await b.locator(".pole-blad").waitFor({ timeout: 10000 });
  wynik("składnia: zapis odrzucony z powodem, opcja zapisu mimo błędu jest osobna i wymaga potwierdzenia", /Kontrola składni odrzuciła plik/.test(await tekst(b.locator("#widok"))) && (await b.locator(".konfiguracja-edycja-opcja", { hasText: "Zapisz mimo błędu kontroli" }).count()) === 1);
  await b.locator("#konfiguracja-edytor").fill('{"a": 3}\n');
  await b.locator(".konfiguracja-edycja-opcja", { hasText: "Uruchom testy katalogu" }).locator("input").check();
  await b.locator('button[data-opis^="Zapisuje plik"]').click();
  await b.locator(".konfiguracja-edycja-wynik").waitFor({ timeout: 15000 });
  const nieudane = await tekst(b.locator(".konfiguracja-edycja-wynik"));
  wynik("testy nieudane: plik wrócił do poprzedniej treści, bez zatwierdzenia, z wyjściem testu", /Testy katalogu nie przeszły/.test(nieudane) && /nie powstało zatwierdzenie/.test(nieudane) && /NIEZALICZONY|Kod 1/.test(nieudane), nieudane.slice(0, 400));
  await dostepnosc(b, "edycja pliku 1366 px");
  wynik("edycja: brak błędów skryptu", bledy.length === 0 && krytyczny.bledy.length === 0 && bledny.bledy.length === 0, JSON.stringify([bledy, krytyczny.bledy, bledny.bledy]));
  await bledny.kontekst.close();

  await ustaw();
  const usuwany = await otworzPlik(przegladarka, S.ustawienia, "karta=edycja");
  const u = usuwany.strona;
  await u.locator("#konfiguracja-edytor").waitFor({ timeout: 15000 });
  await u.locator("button", { hasText: "Usuń plik" }).click();
  const opisUsuniecia = await tekst(u.locator(".konfiguracja-edycja-ostrzezenie"));
  wynik("usunięcie pliku: okno opisuje skutek i ma przyciski, bez pola do wpisania", /Usunąć plik/.test(opisUsuniecia) && /historii/.test(opisUsuniecia) && (await u.locator(".konfiguracja-edycja-ostrzezenie input").count()) === 0, opisUsuniecia);
  await u.locator(".konfiguracja-edycja-ostrzezenie button", { hasText: "Anuluj" }).click();
  wynik("usunięcie pliku: Anuluj zamyka okno i niczego nie wysyła", (await u.locator(".konfiguracja-edycja-ostrzezenie").count()) === 0 && !(await licznik()).config.konfiguracja.some((x) => x.operacja === "usun"));
  await u.locator("button", { hasText: "Usuń plik" }).click();
  await u.locator(".konfiguracja-edycja-ostrzezenie button", { hasText: "Usuń plik" }).click();
  await u.waitForFunction(() => !document.querySelector("#konfiguracja-edytor"), null, { timeout: 10000 });
  const usuniecie = (await licznik()).config.konfiguracja.find((x) => x.operacja === "usun");
  wynik("usunięcie pliku: do usługi poszła ścieżka, znacznik wersji i potwierdzenie przyciskiem", !!usuniecie && usuniecie.sciezka === S.ustawienia && /^1760000000\d{3}-1-1-1$/.test(usuniecie.zmieniono_ns || "") && usuniecie.potwierdzam === S.ustawienia && /Usunięcie pliku/.test(usuniecie.komunikat || ""), JSON.stringify(usuniecie));
  await usuwany.kontekst.close();
}

/* ---------- Cofnięcie, wdrożenie i testy ---------- */

async function scenariuszCofniecia(przegladarka) {
  await ustaw();
  const { kontekst, strona } = await otworzPlik(przegladarka, S.dokumentacja, "karta=historia");
  await strona.locator(".konfiguracja-historia-pozycja").first().waitFor({ timeout: 15000 });
  await strona.locator(".konfiguracja-historia-pozycja").first().locator("button", { hasText: "Cofnij…" }).click();
  const formularz = strona.locator(".konfiguracja-historia-cofanie").first();
  await formularz.waitFor();
  wynik("cofnięcie: formularz z opisem, testami i wdrożeniem, bez ryzyka na starcie", (await formularz.locator("input[type=text]").count()) === 1 && (await formularz.locator("input[type=checkbox]").count()) === 2 && (await strona.locator(".konfiguracja-historia-ryzyka").count()) === 0);
  await formularz.locator("input[type=text]").fill("Cofnięcie dopisku");
  await formularz.locator("button", { hasText: "Cofnij zmianę" }).click();
  await strona.locator(".konfiguracja-historia-cofanie", { hasText: "została cofnięta" }).waitFor({ timeout: 10000 });
  const l = await licznik();
  const cofniecie = l.config.konfiguracja.find((x) => x.operacja === "cofnij");
  wynik("cofnięcie: do usługi poszła rewizja i opis, w wyniku nowe zatwierdzenie", cofniecie && /^[0-9a-f]{40}$/.test(cofniecie.rewizja) && cofniecie.komunikat === "Cofnięcie dopisku" && /nowym zatwierdzeniem/.test(await tekst(strona.locator(".konfiguracja-historia-cofanie"))), JSON.stringify(cofniecie));
  await kontekst.close();

  await ustaw({ konfiguracja_cofnij: "ryzyko" });
  const ryzyko = await otworzPlik(przegladarka, S.dokumentacja, "karta=historia");
  const r = ryzyko.strona;
  await r.locator(".konfiguracja-historia-pozycja").first().waitFor({ timeout: 15000 });
  await r.locator(".konfiguracja-historia-pozycja").first().locator("button", { hasText: "Cofnij…" }).click();
  await r.locator(".konfiguracja-historia-cofanie button", { hasText: "Cofnij zmianę" }).click();
  await r.locator(".konfiguracja-historia-ryzyka").waitFor({ timeout: 10000 });
  wynik("cofnięcie z ryzykiem: lista ryzyk i wyłączony przycisk do czasu potwierdzenia", /To cofnięcie wiąże się z ryzykiem/.test(await tekst(r.locator(".konfiguracja-historia-ryzyka"))) && (await r.locator(".konfiguracja-historia-cofanie button", { hasText: "Cofnij zmianę" }).isDisabled()));
  await r.locator(".konfiguracja-historia-ryzyka input[type=checkbox]").check();
  await r.locator(".konfiguracja-historia-cofanie button", { hasText: "Cofnij zmianę" }).click();
  await r.locator(".konfiguracja-historia-cofanie", { hasText: "została cofnięta" }).waitFor({ timeout: 10000 });
  const l2 = await licznik();
  const ostatnie = l2.config.konfiguracja.filter((x) => x.operacja === "cofnij").pop();
  wynik("cofnięcie z ryzykiem: potwierdzenie pełnym skrótem rewizji", ostatnie.potwierdzam === ostatnie.rewizja && /^[0-9a-f]{40}$/.test(ostatnie.potwierdzam), JSON.stringify(ostatnie));
  await ryzyko.kontekst.close();
}

async function scenariuszWdrozenia(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, BAZA);
  const katalogK = strona.locator(".konfiguracja-wdrozenie-katalog", { hasText: S.katalog });
  await katalogK.waitFor({ timeout: 15000 });
  wynik("wdrożenie: katalog z narzędziem wdrożenia i trzynastoma testami", /Ma narzędzie wdrożenia · 13 testów/.test(await tekst(katalogK)));
  await katalogK.locator("button", { hasText: "Sprawdź zgodność" }).click();
  await katalogK.locator(".konfiguracja-wdrozenie-wynik").waitFor({ timeout: 15000 });
  wynik("sprawdzenie zgodności: wynik z wyjściem narzędzia", /Zakończone powodzeniem/.test(await tekst(katalogK)) && /Sprawdzenie zgodności/.test(await tekst(katalogK)), await tekst(katalogK));
  await katalogK.locator("button", { hasText: "Wdróż…" }).click();
  wynik("wdrożenie: pytanie o potwierdzenie z ostrzeżeniem o zmianie systemu, przycisk wyłączony", /zmienia działający system/.test(await tekst(katalogK)) && (await katalogK.locator("button", { hasText: "Wdróż teraz" }).isDisabled()));
  await katalogK.locator(".konfiguracja-wdrozenie-pytanie input[type=checkbox]").check();
  await katalogK.locator("button", { hasText: "Wdróż teraz" }).click();
  await katalogK.locator(".konfiguracja-wdrozenie-wynik", { hasText: "Wdrożenie" }).waitFor({ timeout: 15000 });
  wynik("wdrożenie: wynik z wyjściem i czasem", /Wdrożenie/.test(await tekst(katalogK)) && (await katalogK.locator(".konfiguracja-wdrozenie-wyjscie").count()) === 1);
  await ustaw({ konfiguracja_wdroz: "nieudane" });
  await strona.reload();
  const po = strona.locator(".konfiguracja-wdrozenie-katalog", { hasText: S.katalog });
  await po.waitFor({ timeout: 15000 });
  await po.locator("button", { hasText: "Wdróż…" }).click();
  await po.locator(".konfiguracja-wdrozenie-pytanie input[type=checkbox]").check();
  await po.locator("button", { hasText: "Wdróż teraz" }).click();
  await po.locator(".konfiguracja-wdrozenie-wynik", { hasText: "Zakończone błędem" }).waitFor({ timeout: 15000 });
  wynik("wdrożenie nieudane: kod błędu i wyjście narzędzia zamiast ogólnego komunikatu", /Zakończone błędem \(kod 3\)/.test(await tekst(po)) && /nie można zapisać pliku docelowego/.test(await tekst(po)), await tekst(po));
  await po.locator("fieldset .konfiguracja-wdrozenie-opcja", { hasText: "skladnia" }).locator("input").check();
  await po.locator("button", { hasText: "Uruchom testy" }).click();
  await po.locator(".konfiguracja-wdrozenie-wynik", { hasText: "Testy" }).waitFor({ timeout: 15000 });
  wynik("testy: wynik z poleceniem i wyjściem", /Testy zaliczone/.test(await tekst(po)) && /testy/.test(await tekst(po)), await tekst(po));
  const l = await licznik();
  const testy = l.config.konfiguracja.find((x) => x.operacja === "testy");
  wynik("testy: do usługi poszła nazwa wybranego testu", testy && testy.nazwy && testy.nazwy.join() === "skladnia", JSON.stringify(testy));
  await ustaw({ konfiguracja_testy: "nieudane" });
  await strona.reload();
  const trzeci = strona.locator(".konfiguracja-wdrozenie-katalog", { hasText: S.katalog });
  await trzeci.waitFor({ timeout: 15000 });
  await trzeci.locator("button", { hasText: "Uruchom testy" }).click();
  await trzeci.locator(".konfiguracja-wdrozenie-wynik", { hasText: "Testy nie przeszły" }).waitFor({ timeout: 15000 });
  wynik("testy nieudane: wyjście niezaliczonego testu od razu rozwinięte", /NIEZALICZONY wykaz/.test(await tekst(trzeci)));
  await dostepnosc(strona, "wdrożenie i testy 1366 px");
  await zrzut(strona, "repozytorium-konfiguracji-wdrozenie");
  wynik("wdrożenie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Stany i telefon ---------- */

async function scenariuszStanow(przegladarka) {
  await ustaw({ konfiguracja: "niedostepna" });
  const { kontekst, strona } = await otworz(przegladarka, BAZA);
  await strona.locator("button", { hasText: "Spróbuj ponownie" }).waitFor({ timeout: 15000 });
  wynik("repozytorium niedostępne: komunikat usługi i ponowienie", /nie ma repozytorium konfiguracji/.test(await tekst(strona.locator("#widok"))));
  await ustaw();
  await strona.locator("button", { hasText: "Spróbuj ponownie" }).click();
  await strona.locator(".konfiguracja-drzewo-lista").waitFor({ timeout: 15000 });
  wynik("repozytorium niedostępne: ponowienie przywraca widok", true);
  await kontekst.close();
  const zly = await otworz(przegladarka, BAZA + "/" + encodeURIComponent("../etc/passwd"));
  wynik("zła ścieżka pliku w adresie: strona „Nie ma takiej strony”", /Nie ma takiej strony/.test(await tekst(zly.strona.locator("#widok"))));
  await zly.kontekst.close();
  const nieznany = await otworz(przegladarka, "#/serwer/nie-ma-takiego/konfiguracja");
  wynik("nieznany serwer: komunikat o braku serwera", /nie ma w danych/.test(await tekst(nieznany.strona.locator("#widok"))));
  await nieznany.kontekst.close();
}

async function scenariuszTelefonu(przegladarka) {
  await ustaw();
  const trasy = [BAZA, adres(S.dokumentacja), adres(S.dokumentacja, "karta=roznice"), adres(S.dokumentacja, "karta=historia"), adres(S.ustawienia, "karta=edycja")];
  for (const trasa of trasy) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, trasa, { szerokosc: 400, wysokosc: 800 });
    await strona.locator("h1").waitFor({ timeout: 15000 });
    await strona.waitForFunction(() => !document.querySelector("#widok .ladowanie"), null, { timeout: 15000 });
    await pauza(300);
    wynik("telefon 400 px " + trasa.replace(BAZA, "…") + ": bez poziomego przewijania", await bezNadmiaru(strona));
    wynik("telefon 400 px " + trasa.replace(BAZA, "…") + ": brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
    if (trasa === BAZA) {
      await dostepnosc(strona, "repozytorium 400 px");
      await zrzut(strona, "repozytorium-konfiguracji-telefon");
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
    const wszystkie = { scenariuszPrzegladu, scenariuszPliku, scenariuszEdycji, scenariuszCofniecia, scenariuszWdrozenia, scenariuszStanow, scenariuszTelefonu };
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
