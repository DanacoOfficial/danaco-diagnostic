// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze rozmowy głosowej asystenta: pełny obieg (słuchanie, rozpoznanie, odpowiedź zdanie po zdaniu), wybór głosu, wypełniacz „Odpowiem za moment.”,
// kroki pracy, przerwanie głosem (barge-in), zatrzymanie w każdej fazie, brak zgody na mikrofon i błąd syntezy. Mowa idzie wyłącznie przez usługę (nie przez speechSynthesis).
const p = require("./assistant-helpers.cjs");

const { wynik, licznik, ustaw, pauza, zrzut, otworz, czekajNaFaze, czekajNaKoniecFazy, czekajNaZapytania, zakonczRozmowe, faza, GLOS_PASKA, GLOS_PIGULKI, GLOS_OKNA, STOP_OKNA, KLUCZ_GLOSU } = p;
const WYPELNIACZ = "Odpowiem za moment.";
const tekstStanu = (strona) => strona.locator("#asystent-stan-tekst").innerText();
const mowaPrzegladarki = (strona) => strona.evaluate(() => window.__mowaPrzegladarki.length);
const pytanieGlosowe = async (strona, ms) => { await czekajNaFaze(strona, "slucha"); await strona.evaluate((czas) => window.__mikrofon.mow(czas), ms || 1100); };
// Strona pobiera mowę z wyprzedzeniem dwóch zdań (dwa żądania naraz), więc usługa może je dostać w innej kolejności, niż je wysłano.
// Kolejność czytania wyznacza kolejność wysłania: zdania grają z kolejki w tym samym porządku.
const ZAPIS_WYSLANEJ_MOWY = () => {
  window.__wyslanaMowa = [];
  const zwykly = window.fetch;
  window.fetch = function (zasob, opcje, ...reszta) {
    if (/\/api\/asystent\/mowa$/.test(String(zasob)) && opcje && typeof opcje.body === "string") window.__wyslanaMowa.push(JSON.parse(opcje.body).tekst);
    return zwykly.call(this, zasob, opcje, ...reszta);
  };
};

async function scenariuszGlosuPelnego(przegladarka) {
  await ustaw({ asystent_tekst: "Jak się ma serwer?" });
  const { kontekst, strona, bledy, naruszeniaCsp } = await otworz(przegladarka, { widok: "okno" });
  await strona.evaluate(() => {
    window.__ogloszenia = [];
    const el = document.getElementById("ogloszenie");
    new MutationObserver(() => { if (el.textContent) window.__ogloszenia.push(el.textContent); }).observe(el, { childList: true, characterData: true, subtree: true });
  });
  const przycisk = strona.locator(GLOS_OKNA);
  await przycisk.waitFor({ state: "visible" });
  wynik("głos: przycisk rozmowy ma nazwę i opis dla czytnika ekranu", (await przycisk.getAttribute("aria-label")) === "Rozmowa głosowa" && (await przycisk.getAttribute("data-opis")).length > 30);
  wynik("głos: bez rozmowy stan to „Gotowy”, a „Zatrzymaj” jest wyłączone", /Gotowy/.test(await tekstStanu(strona)) && await strona.locator(STOP_OKNA).isDisabled());
  await przycisk.click();
  await czekajNaFaze(strona, "slucha");
  wynik("głos: stan „Słucham…” jest widoczny, a przycisk wciśnięty", /Słucham/.test(await tekstStanu(strona)) && (await przycisk.getAttribute("aria-pressed")) === "true");
  await zrzut(strona, "asystent-1366-okno-slucham");
  await strona.evaluate(() => window.__mikrofon.mow(1200));
  await czekajNaZapytania(1, 8000);
  await pauza(1500);
  const l = (await licznik()).asystent;
  wynik("głos: nagranie trafia do rozpoznawania w niewielkim rozmiarze", l.rozpoznane.length === 1 && /audio\/(webm|mp4|ogg)/.test(l.rozpoznane[0].typ) && l.rozpoznane[0].rozmiar > 100 && l.rozpoznane[0].rozmiar < 200000, JSON.stringify(l.rozpoznane));
  wynik("głos: rozpoznany tekst idzie jako pytanie głosowe", l.zapytania.length === 1 && l.zapytania[0].pytanie === "Jak się ma serwer?" && l.zapytania[0].glos === true);
  wynik("głos: odpowiedź jest czytana zdanie po zdaniu głosem usługi, bez Markdownu i bloków akcji", l.mowa.length >= 1 && l.mowa.every((t) => !/\*\*|`|<b>|akcja/.test(t)), JSON.stringify(l.mowa));
  const odtwarzanie = await strona.evaluate(() => window.__odtwarzanie.start.length);
  wynik("głos: zdania grają przez jeden element audio, a speechSynthesis przeglądarki nie jest używany", odtwarzanie >= l.mowa.length - 1 && (await mowaPrzegladarki(strona)) === 0, JSON.stringify({ odtwarzanie, mowa: l.mowa.length }));
  const transkrypcja = await strona.locator("#asystent-transkrypcja").innerText();
  wynik("głos: transkrypcja pokazuje rozpoznane pytanie i odpowiedź", /Jak się ma serwer\?/.test(transkrypcja) && /Usługa Caddy działa/.test(transkrypcja), transkrypcja.slice(0, 160));
  await czekajNaFaze(strona, "slucha", 10000);
  wynik("głos: po odpowiedzi rozmowa wraca do słuchania", true);
  await zakonczRozmowe(strona);
  wynik("głos: kliknięcie przycisku kończy rozmowę i zwalnia mikrofon", await strona.evaluate(() => window.__mikrofon.otwarte === 0) && /Gotowy/.test(await tekstStanu(strona)));
  const ogloszenia = await strona.evaluate(() => window.__ogloszenia);
  wynik("głos: stan jest ogłaszany krótko, bez powtórzeń i zalewania", ogloszenia.length >= 3 && ogloszenia.length <= 7 && ogloszenia.every((t, i) => i === 0 || t !== ogloszenia[i - 1]) && ogloszenia.includes("Słucham…") && ogloszenia.filter((t) => t === "Przetwarzam…").length === 1, JSON.stringify(ogloszenia));
  wynik("głos: brak błędów skryptu i naruszeń polityki treści", bledy.length === 0 && naruszeniaCsp.length === 0, JSON.stringify(bledy.concat(naruszeniaCsp)));
  await kontekst.close();
}

async function scenariuszGlosuZPaskaIPigulki(przegladarka) {
  for (const [opis, opcje, przycisk] of [["pasek", {}, GLOS_PASKA], ["pigułka", { zwiniety: true }, GLOS_PIGULKI]]) {
    await ustaw({ asystent_tekst: "Przeczytaj alarmy" });
    const { kontekst, strona } = await otworz(przegladarka, opcje);
    await strona.locator(przycisk).click();
    await czekajNaFaze(strona, "slucha", 8000);
    wynik(`głos z formy (${opis}): przycisk otwiera okno głosowe i od razu słucha`, await strona.locator("#asystent-karta").isVisible() && await strona.locator("#asystent-pasek, #asystent-pasek-zwiniety").evaluateAll((e) => e.every((x) => x.hidden)));
    await strona.evaluate(() => window.__mikrofon.mow(1100));
    await czekajNaZapytania(1, 8000);
    const l = (await licznik()).asystent;
    wynik(`głos z formy (${opis}): rozpoznane pytanie idzie jako głosowe`, l.zapytania[0].pytanie === "Przeczytaj alarmy" && l.zapytania[0].glos === true);
    await zakonczRozmowe(strona);
    await kontekst.close();
  }
}

async function scenariuszWyboruGlosu(przegladarka) {
  await ustaw({ asystent_tekst: "Powiedz coś" });
  let { kontekst, strona } = await otworz(przegladarka, { widok: "okno" });
  const wybor = strona.locator("#asystent-glos-wybor");
  await wybor.waitFor({ state: "visible", timeout: 8000 });
  const opcje = await wybor.locator("option").allInnerTexts();
  wynik("wybór głosu: lista pochodzi z usługi, a pierwszy jest Google kobiecy", opcje.length === 3 && /Achernar/.test(opcje[0]) && /lokalny/.test(opcje[2]) && (await wybor.inputValue()) === "google:pl-PL-Chirp3-HD-Achernar", JSON.stringify(opcje));
  wynik("wybór głosu: pole ma nazwę i opis", (await wybor.getAttribute("aria-label")) === "Głos asystenta" && (await wybor.getAttribute("data-opis")).length > 30);
  await zrzut(strona, "asystent-1366-wybor-glosu");
  await wybor.selectOption("lokalny:pl_PL-gosia-medium");
  wynik("wybór głosu: wybór jest zapamiętany w przeglądarce", await strona.evaluate((k) => localStorage.getItem(k), KLUCZ_GLOSU) === "lokalny:pl_PL-gosia-medium");
  await strona.locator(GLOS_OKNA).click();
  await pytanieGlosowe(strona);
  for (let i = 0; i < 100 && (await licznik()).asystent.mowa.length === 0; i += 1) await pauza(100);
  wynik("wybór głosu: usługa dostaje wybrany głos przy czytaniu odpowiedzi", (await licznik()).asystent.glosMowy === "lokalny:pl_PL-gosia-medium", String((await licznik()).asystent.glosMowy));
  await zakonczRozmowe(strona);
  await strona.reload();
  await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  await strona.locator("#asystent-glos-wybor").waitFor({ state: "visible", timeout: 8000 });
  wynik("wybór głosu: po odświeżeniu strony wybrany głos jest zachowany", (await strona.locator("#asystent-glos-wybor").inputValue()) === "lokalny:pl_PL-gosia-medium");
  await kontekst.close();
  await ustaw({ asystent_glosy: "brak" });
  ({ kontekst, strona } = await otworz(przegladarka, { widok: "okno" }));
  await pauza(800);
  wynik("wybór głosu: bez listy głosów z usługi pole wyboru jest ukryte", await strona.locator("#asystent-glos-wybor-wiersz").isHidden());
  await kontekst.close();
}

async function scenariuszWtraceniaIWypelniacza(przegladarka) {
  // Szybka praca: na głos idą wtrącenia modelu między narzędziami i odpowiedź (kolejno, bez gotowych etykiet kroków i bez wypełniacza), a na ekranie te same wtrącenia są tekstem.
  await ustaw({ asystent_tekst: "Sprawdź Caddy", asystent_odpowiedz: "praca" });
  let { kontekst, strona } = await otworz(przegladarka, { widok: "okno", skrypt: ZAPIS_WYSLANEJ_MOWY });
  await strona.locator(GLOS_OKNA).click();
  await pytanieGlosowe(strona);
  await czekajNaZapytania(1, 8000);
  for (let i = 0; i < 100 && (await licznik()).asystent.mowa.length < 6; i += 1) await pauza(100);
  await pauza(600);
  let l = (await licznik()).asystent;
  const oczekiwane = "Sprawdzam dzienniki usługi Caddy, bo serwer HTTPS zgłasza błąd. Dziennik pokazuje błąd połączenia, sprawdzam stan usługi. Caddy ma tymczasowe błędy połączenia z serwerem aplikacji. Zrestartowałem ją i teraz działa poprawnie.";
  const wyslana = await strona.evaluate(() => window.__wyslanaMowa);
  wynik("wtrącenia: na głos idą kolejno wtrącenia modelu i odpowiedź, każde zdanie raz", wyslana.join(" ") === oczekiwane && JSON.stringify([...l.mowa].sort()) === JSON.stringify([...wyslana].sort()), JSON.stringify({ wyslana, usluga: l.mowa }));
  wynik("wtrącenia: w mowie nie ma gotowych etykiet kroków", l.mowa.every((t) => !/^(Sprawdzam dzienniki|Sprawdzam usługi|Wprowadzam|Czytam)\.?$/.test(t)));
  wynik("wtrącenia: wypełniacz nie pada, gdy zdanie padło przed 4,5 s", !l.mowa.includes(WYPELNIACZ));
  const transkrypcja = await strona.locator("#asystent-transkrypcja").innerText();
  wynik("wtrącenia: te same wtrącenia są na ekranie jako tekst, a etykiety kroków tylko jako wskaźnik", /Sprawdzam dzienniki usługi Caddy, bo serwer HTTPS zgłasza błąd\./.test(transkrypcja) && /Dziennik pokazuje błąd połączenia/.test(transkrypcja) && /Co sprawdziłem \(2\)/.test(transkrypcja), transkrypcja.slice(0, 300));
  await zrzut(strona, "asystent-1366-okno-kroki");
  await zakonczRozmowe(strona);
  await kontekst.close();
  // Cisza: są narzędzia, ale model nic nie napisał; po 4,5 s pada „Odpowiem za moment.” raz na pytanie, potem czytana jest odpowiedź.
  await ustaw({ asystent_tekst: "Opisz dokładnie", asystent_odpowiedz: "wolna" });
  ({ kontekst, strona } = await otworz(przegladarka, { widok: "okno" }));
  await strona.locator(GLOS_OKNA).click();
  await pytanieGlosowe(strona);
  await czekajNaZapytania(1, 8000);
  await pauza(3500);
  l = (await licznik()).asystent;
  wynik("wypełniacz: mimo kroków pracy (bez zdania) asystent przed upływem 4,5 s milczy", l.mowa.length === 0, JSON.stringify(l.mowa));
  for (let i = 0; i < 40 && !(await licznik()).asystent.mowa.includes(WYPELNIACZ); i += 1) await pauza(100);
  l = (await licznik()).asystent;
  wynik("wypełniacz: po 4,5 s ciszy pada „Odpowiem za moment.”", l.mowa[0] === WYPELNIACZ, JSON.stringify(l.mowa));
  for (let i = 0; i < 60 && l.mowa.length < 2; i += 1) { await pauza(100); l = (await licznik()).asystent; }
  await pauza(600);
  l = (await licznik()).asystent;
  wynik("wypełniacz: pada raz na pytanie, a po nim jest czytana właściwa odpowiedź", l.mowa.filter((t) => t === WYPELNIACZ).length === 1 && l.mowa.some((t) => /Odpowiadam po dłuższym namyśle/.test(t)), JSON.stringify(l.mowa));
  await zakonczRozmowe(strona);
  await kontekst.close();
}

async function scenariuszPelnejTresciWMowie(przegladarka) {
  // Mowa to dokładnie to, co jest w panelu: wtrącenia i długa odpowiedź (kilka tysięcy znaków) czytane w całości i po kolei, w żądaniach do limitu długości, bez skracania.
  await ustaw({ asystent_tekst: "Zrób pełną diagnozę", asystent_odpowiedz: "dluga-tresc" });
  const { kontekst, strona } = await otworz(przegladarka, { widok: "okno", skrypt: ZAPIS_WYSLANEJ_MOWY });
  await strona.locator(GLOS_OKNA).click();
  await pytanieGlosowe(strona);
  await czekajNaZapytania(1, 8000);
  await strona.waitForFunction(() => /Wykonałem: sudo systemctl restart/.test(document.querySelector("#asystent-transkrypcja").textContent) && !document.querySelector("#asystent-transkrypcja [data-loading]"), null, { timeout: 15000 });
  let l = (await licznik()).asystent;
  let poprzednio = -1;
  for (let i = 0; i < 400 && l.mowa.length !== poprzednio; i += 1) { poprzednio = l.mowa.length; await pauza(500); l = (await licznik()).asystent; }
  const panel = await strona.evaluate(() => Array.from(document.querySelectorAll("#asystent-transkrypcja [data-wiadomosc-czesc]")).map((e) => e.innerText).join(" "));
  const jednolite = (t) => t.replace(/https?:\/\/\S+/g, "link").replace(/[^\p{L}\p{N}]+/gu, "").toLowerCase();
  const wyslana = await strona.evaluate(() => window.__wyslanaMowa);
  const mowa = wyslana.join(" ");
  wynik("pełna treść: panel ma kilka tysięcy znaków, a mowa idzie w wielu żądaniach", panel.length > 3500 && l.mowa.length >= 10, JSON.stringify({ panel: panel.length, zadan: l.mowa.length }));
  wynik("pełna treść: mowa jest identyczna z panelem (po zamianie zapisu na mówiony: bez znaczników i adresów)", jednolite(mowa) === jednolite(panel) && JSON.stringify([...l.mowa].sort()) === JSON.stringify([...wyslana].sort()), JSON.stringify({ mowa: mowa.length, panel: panel.length, poczatekMowy: mowa.slice(0, 120), poczatekPanelu: panel.slice(0, 120) }));
  wynik("pełna treść: żadne żądanie nie przekracza limitu długości, a nic nie jest ucinane", l.mowa.every((t) => t.length <= 1000) && jednolite(mowa).length === jednolite(panel).length, JSON.stringify({ najdluzsze: Math.max(...l.mowa.map((t) => t.length)) }));
  wynik("pełna treść: kolejność to wtrącenia, potem odpowiedź końcowa", mowa.indexOf("Sprawdzam usługę") < mowa.indexOf("Dziennik pokazuje") && mowa.indexOf("Dziennik pokazuje") < mowa.indexOf("Podsumowanie") && mowa.indexOf("Podsumowanie") < mowa.indexOf("Wykonałem: sudo systemctl restart"));
  wynik("pełna treść: nazwy plików, polecenia i liczby zostają, znaczniki i adresy nie", /danaco_diagnostic\.service/.test(mowa) && /\/etc\/caddy\/Caddyfile/.test(mowa) && /journalctl -u danaco-caddy -n 20 --no-pager/.test(mowa) && /14:05/.test(mowa) && /krok numer 150/.test(mowa) && !/https?:|```|\*\*|akcja|restart-uslugi/.test(mowa) && /link/.test(mowa));
  wynik("pełna treść: kropka w nazwie pliku na granicy kawałków strumienia nie dzieli zdania", l.mowa.every((t) => !/diagnostic\.$/.test(t)) && l.mowa.some((t) => /danaco_diagnostic\.service/.test(t)), JSON.stringify(l.mowa.slice(0, 3)));
  wynik("pełna treść: wypełniacz nie pada, bo zdania padają od razu", !l.mowa.includes(WYPELNIACZ));
  await zakonczRozmowe(strona);
  await kontekst.close();
}

async function scenariuszPrzerwaniaGlosem(przegladarka) {
  // Zdanie trwa 4 s; głośny dźwięk z mikrofonu w trakcie czytania przerywa czytanie, zatrzymuje odpowiedź i zaczyna nagrywać nowe pytanie.
  await ustaw({ asystent_tekst: "Pierwsze pytanie", asystent_dlugosc_mowy_ms: 4000 });
  const { kontekst, strona, bledy } = await otworz(przegladarka, { widok: "okno" });
  await strona.locator(GLOS_OKNA).click();
  await pytanieGlosowe(strona);
  await czekajNaFaze(strona, "mowi", 15000);
  wynik("barge-in: w czasie czytania okno pokazuje „Mówię”, a „Zatrzymaj” jest dostępne", /Mówię/.test(await tekstStanu(strona)) && await strona.locator(STOP_OKNA).isEnabled());
  wynik("barge-in: w czasie czytania przycisk głosu opisuje przerwanie", /Przerwij|Przerywa/.test((await strona.locator(GLOS_OKNA).getAttribute("aria-label")) + (await strona.locator(GLOS_OKNA).getAttribute("data-opis"))));
  await zrzut(strona, "asystent-1366-okno-mowie");
  const przed = await strona.evaluate(() => window.__odtwarzanie.pauzy);
  await strona.evaluate(() => window.__mikrofon.mow(1500));
  await czekajNaFaze(strona, "slyszy", 3000);
  wynik("barge-in: głos użytkownika w czasie czytania przerywa czytanie i od razu go nagrywa", (await strona.evaluate(() => window.__odtwarzanie.pauzy)) > przed && /Słyszę|Słucham/.test(await tekstStanu(strona)));
  await czekajNaZapytania(2, 10000);
  const l = (await licznik()).asystent;
  wynik("barge-in: po przerwaniu nowe pytanie idzie jako głosowe", l.zapytania.length === 2 && l.zapytania[1].pytanie === "Pierwsze pytanie" && l.zapytania[1].glos === true, JSON.stringify({ zatrzymano: l.zatrzymano, zapytania: l.zapytania.map((q) => q.pytanie) }));
  await czekajNaFaze(strona, "slucha", 15000);
  await zakonczRozmowe(strona);
  wynik("barge-in: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

async function scenariuszPrzerwaniaGlosemWTrakcieOdpowiedzi(przegladarka) {
  // Odpowiedź (np. naprawa z sudo) trwa i jest czytana; głos użytkownika wycisza czytanie, ale nie przerywa żądania ani nie zatrzymuje asystenta.
  await ustaw({ asystent_tekst: "Pytanie w trakcie odpowiedzi", asystent_odpowiedz: "dluga", asystent_dlugosc_mowy_ms: 4000 });
  const { kontekst, strona } = await otworz(przegladarka, { widok: "okno" });
  await strona.locator(GLOS_OKNA).click();
  await pytanieGlosowe(strona);
  await czekajNaFaze(strona, "mowi", 15000);
  const odtworzeniaPrzed = await strona.evaluate(() => window.__odtwarzanie.pauzy);
  await strona.evaluate(() => window.__mikrofon.mow(1500));
  await czekajNaFaze(strona, "slyszy", 3000);
  await pauza(500);
  let l = (await licznik()).asystent;
  wynik("barge-in w trakcie odpowiedzi: czytanie jest wyciszone, ale usługa nie dostaje „zatrzymaj”, a strumień nie jest zrywany", (await strona.evaluate(() => window.__odtwarzanie.pauzy)) > odtworzeniaPrzed && l.zatrzymano === 0 && l.przerwano === 0, JSON.stringify({ zatrzymano: l.zatrzymano, przerwano: l.przerwano }));
  const tekstPrzed = await strona.locator("#asystent-transkrypcja").innerText();
  await pauza(800);
  wynik("barge-in w trakcie odpowiedzi: odpowiedź dalej płynie na ekran, a reszta nie jest czytana", (await strona.locator("#asystent-transkrypcja").innerText()).length > tekstPrzed.length && (await licznik()).asystent.mowa.length <= l.mowa.length + 1, JSON.stringify({ przed: l.mowa.length, po: (await licznik()).asystent.mowa.length }));
  await czekajNaFaze(strona, "mysli", 10000);
  wynik("barge-in w trakcie odpowiedzi: nowe pytanie czeka na koniec poprzedniej odpowiedzi i nie idzie do usługi", (await licznik()).asystent.zapytania.length === 1);
  await strona.locator(STOP_OKNA).click();
  l = (await licznik()).asystent;
  for (let i = 0; i < 30 && l.zatrzymano < 1; i += 1) { await pauza(100); l = (await licznik()).asystent; }
  await pauza(400);
  wynik("barge-in w trakcie odpowiedzi: jawne „Zatrzymaj” przerywa odpowiedź i odrzuca oczekujące pytanie", l.zatrzymano === 1 && (await licznik()).asystent.zapytania.length === 1);
  await zakonczRozmowe(strona);
  await kontekst.close();
}

async function scenariuszZatrzymaniaWFazach(przegladarka) {
  await ustaw({ asystent_tekst: "Opisz stan", asystent_odpowiedz: "dluga" });
  let { kontekst, strona } = await otworz(przegladarka, { widok: "okno" });
  await strona.locator(GLOS_OKNA).click();
  await czekajNaFaze(strona, "slucha");
  wynik("zatrzymanie: w czasie słuchania „Zatrzymaj” jest dostępne", await strona.locator(STOP_OKNA).isEnabled());
  await strona.locator(STOP_OKNA).click();
  await pauza(400);
  wynik("zatrzymanie: „Zatrzymaj” w słuchaniu niczego nie wysyła, a mikrofon dalej słucha (rozmowa trwa)", (await licznik()).asystent.rozpoznane.length === 0 && (await faza(strona)) === "slucha");
  await strona.evaluate(() => window.__mikrofon.mow(1100));
  await czekajNaFaze(strona, "mysli", 15000);
  wynik("zatrzymanie: w czasie przetwarzania okno pokazuje „Przetwarzam”, a „Zatrzymaj” jest dostępne", /Przetwarzam/.test(await tekstStanu(strona)) && await strona.locator(STOP_OKNA).isEnabled());
  await strona.locator(STOP_OKNA).click();
  let po = await licznik();
  for (let i = 0; i < 30 && po.asystent.zatrzymano < 1; i += 1) { await pauza(100); po = await licznik(); }
  wynik("zatrzymanie: „Zatrzymaj” przerywa odpowiedź i powiadamia usługę, a rozmowa wraca do słuchania", po.asystent.zatrzymano >= 1);
  await czekajNaFaze(strona, "slucha", 5000);
  await zakonczRozmowe(strona);
  wynik("zatrzymanie: kliknięcie przycisku głosu kończy rozmowę i zwalnia mikrofon", /Gotowy/.test(await tekstStanu(strona)) && await strona.evaluate(() => window.__mikrofon.otwarte === 0));
  await kontekst.close();
  await ustaw({ asystent_tekst: "To pytanie nie powinno pójść", asystent_rozpoznawanie: "wolne" });
  let bledy;
  ({ kontekst, strona, bledy } = await otworz(przegladarka, { widok: "okno" }));
  await strona.locator(GLOS_OKNA).click();
  await pytanieGlosowe(strona);
  await czekajNaFaze(strona, "rozpoznaje", 15000);
  wynik("rozpoznawanie: w fazie „Przetwarzam” okno to pokazuje, a „Zatrzymaj” jest dostępne", /Przetwarzam/.test(await tekstStanu(strona)) && await strona.locator(STOP_OKNA).isEnabled());
  await strona.locator(STOP_OKNA).click();
  await czekajNaFaze(strona, "slucha", 5000);
  await pauza(3600);
  const l = (await licznik()).asystent;
  wynik("rozpoznawanie: po „Zatrzymaj” rozpoznany po czasie tekst nie jest wysyłany jako pytanie, a mikrofon znów słucha", l.zapytania.length === 0 && (await faza(strona)) === "slucha", JSON.stringify({ zapytania: l.zapytania.length }));
  wynik("rozpoznawanie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await zakonczRozmowe(strona);
  await kontekst.close();
}

async function scenariuszBrakuMikrofonuISyntezy(przegladarka) {
  await ustaw({ asystent_mowa: "blad", asystent_tekst: "Zapytanie z błędem syntezy" });
  const { kontekst, strona } = await otworz(przegladarka, { widok: "okno" });
  await strona.evaluate(() => { window.__mikrofon.odmowa = "NotAllowedError"; });
  await strona.locator(GLOS_OKNA).click();
  await strona.waitForFunction(() => /Brak zgody na mikrofon/.test(document.querySelector("#powiadomienia").textContent), null, { timeout: 5000 });
  wynik("brak zgody: komunikat po polsku podpowiada, co zrobić", /Zezwól na mikrofon w ustawieniach przeglądarki/.test(await strona.locator("#powiadomienia").innerText()));
  const nakladanie = await strona.evaluate(() => {
    const k = document.querySelector("#asystent-karta").getBoundingClientRect();
    return Array.from(document.querySelectorAll("#powiadomienia .notification")).map((el) => el.getBoundingClientRect()).filter((r) => Math.min(r.right, k.right) - Math.max(r.left, k.left) > 1 && Math.min(r.bottom, k.bottom) - Math.max(r.top, k.top) > 1).length;
  });
  wynik("brak zgody: powiadomienie nie zasłania okna w prawym dolnym rogu", nakladanie === 0, String(nakladanie));
  wynik("brak zgody: okno wraca do stanu spoczynku", (await faza(strona)) === null && /Gotowy/.test(await tekstStanu(strona)));
  await strona.evaluate(() => { window.__mikrofon.odmowa = null; });
  await strona.locator(GLOS_OKNA).click();
  await pytanieGlosowe(strona, 1000);
  await strona.waitForFunction(() => /Nie udało się odczytać odpowiedzi na głos/.test(document.querySelector("#powiadomienia").textContent), null, { timeout: 15000 });
  wynik("synteza: gdy usługa nie czyta, strona pokazuje komunikat, odpowiedź zostaje w tekście, a głos przeglądarki nie wchodzi w zastępstwo", (await mowaPrzegladarki(strona)) === 0 && /Usługa Caddy działa/.test(await strona.locator("#asystent-transkrypcja").innerText()));
  await zakonczRozmowe(strona);
  await kontekst.close();
}

const sciezkaMikrofonuWlaczona = (strona) => strona.evaluate(() => window.__mikrofon.ton.strumien.getAudioTracks()[0].enabled);
const przyciskiWyciszenia = (strona) => strona.locator("[data-asystent-wycisz]").evaluateAll((e) => e.map((x) => ({ ukryty: x.hidden, wcisniety: x.getAttribute("aria-pressed"), etykieta: x.getAttribute("aria-label"), skrot: x.getAttribute("aria-keyshortcuts") })));
// Ogłoszenie dla czytnika ekranu pojawia się z krótkim opóźnieniem (strona najpierw czyści region, żeby powtórka też była przeczytana).
const ogloszenie = (strona, wzorzec) => strona.waitForFunction((w) => new RegExp(w).test(document.querySelector("#ogloszenie").textContent), wzorzec.source, { timeout: 2000 }).then(() => true, () => false);

async function scenariuszSkrotowIWyciszenia(przegladarka) {
  await ustaw({ asystent_tekst: "Pytanie po wyciszeniu" });
  const { kontekst, strona, bledy } = await otworz(przegladarka, {});
  const pole = strona.locator("#asystent-pole-pasek");
  await pole.click();
  await pole.fill("szkic");
  await strona.keyboard.press("Control+Alt+Space");
  await pauza(200);
  wynik("skróty: Ctrl+Alt+Spacja bez rozmowy nic nie robi i nie wstawia znaku", (await faza(strona)) === null && (await strona.evaluate(() => window.__mikrofon.prosby)) === 0 && (await pole.inputValue()) === "szkic");
  await strona.keyboard.press("Control+Shift+Space");
  await czekajNaFaze(strona, "slucha", 8000);
  wynik("skróty: Ctrl+Shift+Spacja w polu paska otwiera okno głosowe i włącza rozmowę", await strona.locator("#asystent-karta").isVisible() && (await strona.evaluate(() => document.activeElement.id)) === "asystent-glos-okna");
  wynik("skróty: pole paska zostaje bez dopisanej spacji", (await pole.inputValue()) === "szkic");
  let przyciski = await przyciskiWyciszenia(strona);
  wynik("wyciszenie: przyciski w oknie, na pasku i w pigułce mają etykietę, skrót i stan niewciśnięty", przyciski.length === 3 && przyciski.every((x) => x.etykieta === "Wycisz mikrofon" && x.skrot === "Control+Alt+Space" && x.wcisniety === "false") && await strona.locator("#asystent-wycisz-okna").isVisible(), JSON.stringify(przyciski));
  wynik("skróty: przycisk rozmowy podaje skrót w opisie i w aria-keyshortcuts", /Ctrl\+Shift\+Spacja/.test(await strona.locator(GLOS_OKNA).getAttribute("data-opis")) && (await strona.locator(GLOS_OKNA).getAttribute("aria-keyshortcuts")) === "Control+Shift+Space");
  await strona.keyboard.press("Control+Alt+Space");
  await czekajNaFaze(strona, "wyciszony", 3000);
  przyciski = await przyciskiWyciszenia(strona);
  wynik("wyciszenie: Ctrl+Alt+Spacja pokazuje „Wyciszony”, wciska przyciski i ogłasza stan", /Wyciszony/.test(await tekstStanu(strona)) && przyciski.every((x) => x.wcisniety === "true") && await ogloszenie(strona, /Wyciszony/), JSON.stringify(przyciski));
  wynik("wyciszenie: ścieżka mikrofonu nic nie przekazuje, a rozmowa trwa", (await sciezkaMikrofonuWlaczona(strona)) === false && (await strona.evaluate(() => window.__mikrofon.otwarte)) === 1);
  await zrzut(strona, "asystent-1366-okno-wyciszony");
  await strona.evaluate(() => window.__mikrofon.mow(1200));
  await pauza(2000);
  wynik("wyciszenie: mowa nie jest wykrywana ani wysyłana do rozpoznawania", (await licznik()).asystent.rozpoznane.length === 0 && (await faza(strona)) === "wyciszony");
  await strona.locator("#asystent-wycisz-okna").click();
  await czekajNaFaze(strona, "slucha", 3000);
  wynik("wyciszenie: przycisk włącza mikrofon i wraca do „Słucham…”", /Słucham/.test(await tekstStanu(strona)) && (await sciezkaMikrofonuWlaczona(strona)) === true && (await strona.locator("#asystent-wycisz-okna").getAttribute("aria-pressed")) === "false");
  await strona.keyboard.press("Control+Alt+Space");
  await czekajNaFaze(strona, "wyciszony", 3000);
  await strona.keyboard.press("Control+Shift+Space");
  await czekajNaKoniecFazy(strona);
  przyciski = await przyciskiWyciszenia(strona);
  wynik("skróty: Ctrl+Shift+Spacja kończy rozmowę, zwalnia mikrofon i kasuje wyciszenie", /Gotowy/.test(await tekstStanu(strona)) && (await strona.evaluate(() => window.__mikrofon.otwarte)) === 0 && przyciski.every((x) => x.ukryty && x.wcisniety === "false"), JSON.stringify(przyciski));
  await strona.locator(GLOS_OKNA).click();
  await czekajNaFaze(strona, "slucha", 8000);
  wynik("wyciszenie: nowa rozmowa zaczyna z włączonym mikrofonem", (await sciezkaMikrofonuWlaczona(strona)) === true);
  await strona.keyboard.press("Escape");
  await pauza(300);
  wynik("Esc: poza czytaniem dalej zwija okno do paska, a rozmowa trwa", await strona.locator("#asystent-karta").isHidden() && (await faza(strona)) === "slucha" && await strona.locator("#asystent-pasek [data-asystent-wycisz]").isVisible());
  await strona.locator("#asystent-pasek [data-asystent-wycisz]").click();
  await czekajNaFaze(strona, "wyciszony", 3000);
  wynik("wyciszenie: przycisk na pasku wycisza mikrofon", (await strona.locator("#asystent-pasek [data-asystent-wycisz]").getAttribute("aria-pressed")) === "true" && (await sciezkaMikrofonuWlaczona(strona)) === false);
  await strona.keyboard.press("Control+Shift+Space");
  await czekajNaKoniecFazy(strona);
  await strona.evaluate(() => { const el = document.createElement("div"); el.id = "terminal-gospodarz"; el.tabIndex = 0; document.body.append(el); el.focus(); });
  await strona.keyboard.press("Control+Shift+Space");
  await pauza(400);
  wynik("skróty: w terminalu nie działają (trafiają do powłoki)", (await faza(strona)) === null && (await strona.evaluate(() => window.__mikrofon.prosby)) === 2);
  await strona.evaluate(() => document.getElementById("terminal-gospodarz").remove());
  wynik("skróty: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

async function scenariuszWyciszeniaWCzasieCzytania(przegladarka) {
  await ustaw({ asystent_tekst: "Pytanie z wyciszeniem", asystent_dlugosc_mowy_ms: 4000 });
  const { kontekst, strona, bledy } = await otworz(przegladarka, { widok: "okno" });
  await strona.locator(GLOS_OKNA).click();
  await pytanieGlosowe(strona);
  await czekajNaFaze(strona, "mowi", 15000);
  await strona.keyboard.press("Control+Alt+Space");
  await pauza(200);
  wynik("wyciszenie w czasie czytania: czytanie trwa, a stan mówi o wyciszonym mikrofonie", (await faza(strona)) === "mowi" && /Mówię — mikrofon wyciszony/.test(await tekstStanu(strona)) && await ogloszenie(strona, /Mówię — mikrofon wyciszony/));
  const pauzyPrzed = await strona.evaluate(() => window.__odtwarzanie.pauzy);
  await strona.evaluate(() => window.__mikrofon.glosno(true));
  await pauza(800);
  await strona.evaluate(() => window.__mikrofon.glosno(false));
  wynik("wyciszenie w czasie czytania: głos nie przerywa czytania", (await faza(strona)) === "mowi" && (await strona.evaluate(() => window.__odtwarzanie.pauzy)) === pauzyPrzed);
  await strona.keyboard.press("Escape");
  await czekajNaFaze(strona, "wyciszony", 3000);
  wynik("Esc: w czasie czytania przerywa czytanie, okno zostaje, a rozmowa trwa (wyciszona)", (await strona.evaluate(() => window.__odtwarzanie.pauzy)) > pauzyPrzed && await strona.locator("#asystent-karta").isVisible());
  await strona.keyboard.press("Control+Alt+Space");
  await czekajNaFaze(strona, "slucha", 3000);
  wynik("wyciszenie: po czytaniu włączenie mikrofonu wraca do słuchania", /Słucham/.test(await tekstStanu(strona)));
  await zakonczRozmowe(strona);
  wynik("wyciszenie w czasie czytania: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

// Przeglądarka bez gestu użytkownika zostawia AudioContext wstrzymany; mock odtwarza to, dopóki ktoś nie kliknie albo nie naciśnie klawisza.
const SKRYPT_BLOKADY_DZWIEKU = () => {
  let gest = false;
  for (const zdarzenie of ["pointerdown", "keydown"]) window.addEventListener(zdarzenie, () => { gest = true; }, true);
  const opis = Object.getOwnPropertyDescriptor(BaseAudioContext.prototype, "state");
  Object.defineProperty(BaseAudioContext.prototype, "state", { configurable: true, get() { return gest ? opis.get.call(this) : "suspended"; } });
};

async function scenariuszStartuZAdresu(przegladarka) {
  await ustaw({ asystent_tekst: "Pytanie ze skrótu" });
  let { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: "?rozmowa=glosowa#/" });
  await czekajNaFaze(strona, "slucha", 8000);
  wynik("skrót aplikacji: adres ?rozmowa=glosowa otwiera okno głosowe i od razu słucha", await strona.locator("#asystent-karta").isVisible());
  wynik("skrót aplikacji: parametr znika z adresu, więc odświeżenie nie zaczyna rozmowy od nowa", (await strona.evaluate(() => location.search)) === "");
  await strona.evaluate(() => window.__mikrofon.mow(1100));
  await czekajNaZapytania(1, 8000);
  wynik("skrót aplikacji: rozpoznane pytanie idzie jako głosowe", (await licznik()).asystent.zapytania[0].pytanie === "Pytanie ze skrótu");
  await zakonczRozmowe(strona);
  wynik("skrót aplikacji: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
  ({ kontekst, strona, bledy } = await otworz(przegladarka, { trasa: "?rozmowa=glosowa#/", skrypt: SKRYPT_BLOKADY_DZWIEKU }));
  const przycisk = strona.locator("#asystent-zacznij-glos");
  await przycisk.waitFor({ state: "visible", timeout: 8000 });
  wynik("skrót aplikacji bez gestu: okno pokazuje „Zacznij rozmowę głosową” z fokusem, a mikrofon nie jest otwierany", (await przycisk.textContent()).trim() === "Zacznij rozmowę głosową" && (await strona.evaluate(() => document.activeElement.id)) === "asystent-zacznij-glos" && (await faza(strona)) === null && (await strona.evaluate(() => window.__mikrofon.prosby)) === 0,
    JSON.stringify(await strona.evaluate(() => [document.activeElement.id, document.querySelector("#asystent-okno").getAttribute("data-faza"), window.__mikrofon.prosby])));
  await zrzut(strona, "asystent-1366-okno-zacznij-glos");
  await przycisk.click();
  await czekajNaFaze(strona, "slucha", 8000);
  wynik("skrót aplikacji bez gestu: kliknięcie zaczyna rozmowę i chowa przycisk", await przycisk.isHidden() && (await strona.evaluate(() => document.activeElement.id)) === "asystent-glos-okna");
  await zakonczRozmowe(strona);
  wynik("skrót aplikacji bez gestu: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

// Diagnoza głosu z urządzeniem próbnym Chromium (--use-fake-device-for-media-stream): prawdziwy getUserMedia, poziom dźwięku z sygnału testowego,
// kontrole serwera z atrapy usługi (start procesu asystenta kończy się kodem 200 jak na produkcji 14.10) i komunikat strony przy takim błędzie.
async function scenariuszDiagnozyGlosuZUrzadzeniemProbnym() {
  const { chromium } = require("playwright");
  const przegladarkaProbna = await chromium.launch({ args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", "--autoplay-policy=no-user-gesture-required"] });
  try {
    await ustaw({ asystent_diagnoza: "chdir", asystent_odpowiedz: "nie-wystartowal" });
    const { kontekst, strona, bledy } = await otworz(przegladarkaProbna, { przezHttp: true, mikrofonPrzegladarki: true, trasa: "#/serwer/danaco-nexus/uslugi" });
    await kontekst.grantPermissions(["microphone"]);
    await strona.locator("#przycisk-panelu").click();
    await strona.locator("#panel-nawigacji a", { hasText: /^Asystent/ }).click();
    await strona.locator("#ustawienia-asystenta").waitFor({ state: "visible" });
    await strona.locator('#ustawienia-asystenta [role="tab"][data-zakladka="diagnoza"]').click();
    await strona.locator('#ustawienia-asystenta [data-fact="diag-katalog"]').waitFor({ timeout: 8000 });
    const start = strona.locator('#ustawienia-asystenta [data-fact="diag-katalog"]');
    wynik("diagnoza: start procesu asystenta „Nie działa” z kodem 200 i radą, że to nie mikrofon",
      (await start.locator(".badge-krytyczne").count()) === 1 && /kod 200/.test(await start.innerText()) && /nie mikrofonu/.test(await start.innerText()), await start.innerText());
    wynik("diagnoza: przeglądarka — HTTPS (pochodzenie zaufane), dostęp do mikrofonu i zgoda działają",
      (await strona.locator('#ustawienia-asystenta [data-fact="diag-https"]').locator(".badge-ok").count()) === 1
      && (await strona.locator('#ustawienia-asystenta [data-fact="diag-api"]').locator(".badge-ok").count()) === 1
      && (await strona.locator('#ustawienia-asystenta [data-fact="diag-zgoda"]').locator(".badge-ok").count()) === 1);
    await strona.locator('#ustawienia-asystenta [data-akcja="diagnosis-mic"]').click();
    await strona.locator('#ustawienia-asystenta [data-fact="diag-proba"]').waitFor({ timeout: 10000 });
    const proba = strona.locator('#ustawienia-asystenta [data-fact="diag-proba"]');
    wynik("diagnoza: próbne nagranie z urządzenia próbnego Chromium mierzy dźwięk", (await proba.locator(".badge-ok").count()) === 1 && /Mikrofon nagrywa/.test(await proba.innerText()), await proba.innerText());
    await zrzut(strona, "asystent-diagnoza-glosu");
    await strona.keyboard.press("Escape");
    const pole = strona.locator("#asystent-pole-pasek");
    await pole.fill("Jak się ma serwer?");
    await pole.press("Enter");
    await strona.waitForFunction(() => /Asystent nie wystartował na serwerze/.test(document.body.innerText), null, { timeout: 10000 });
    wynik("błąd startu asystenta: strona mówi, co się stało i gdzie jest diagnoza, zamiast „spróbuj jeszcze raz”",
      /Ustawienia asystenta › Diagnoza/.test(await strona.locator("body").innerText()) && !/Spróbuj jeszcze raz za chwilę/.test(await strona.locator("#asystent-panel").innerText()));
    wynik("diagnoza głosu: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
    await kontekst.close();
  } finally {
    await przegladarkaProbna.close();
  }
}

module.exports = {
  scenariusze: { scenariuszGlosuPelnego, scenariuszGlosuZPaskaIPigulki, scenariuszWyboruGlosu, scenariuszWtraceniaIWypelniacza, scenariuszPelnejTresciWMowie, scenariuszPrzerwaniaGlosem, scenariuszPrzerwaniaGlosemWTrakcieOdpowiedzi, scenariuszZatrzymaniaWFazach, scenariuszBrakuMikrofonuISyntezy,
    scenariuszSkrotowIWyciszenia, scenariuszWyciszeniaWCzasieCzytania, scenariuszStartuZAdresu, scenariuszDiagnozyGlosuZUrzadzeniemProbnym },
};
