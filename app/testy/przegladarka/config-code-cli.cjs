// Scenariusz sekcji „Code CLI” na stronie miejsca Danaco Config w prawdziwej przeglądarce: grupy zwijane, wyszukiwarka, filtr, pozycje ukryte, kontrolki według typu,
// blokada z powodem, wartość startowa, kontrola zakresu i zakazanych wartości, podgląd zmian drogą `POST /api/danaco-config/podglad` i zapis przez okno potwierdzenia.
// Odpowiedzi API pochodzą z serwera próbnego (danaco-config.json z testy/dane_config.py); gdy zaplecze nie podaje jeszcze klucza `code_cli` katalogu albo `pliki`
// i `uklad` miejsca, scenariusz dokłada je z pozycji poniżej (wybrane pozycje katalogu `opcje/code-cli.json`). Podgląd zmian Code CLI jest odpowiadany tutaj.
// Uruchomienie: node config-code-cli.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenariusze.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./kolejka.cjs");
const { pomoce } = require("./pomoce-config.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const KOD_BRAK_PRZEGLADARKI = 3;
const DANE = JSON.parse(fs.readFileSync(path.join(katalog, "danaco-config.json"), "utf8"));
const P = pomoce(katalog, port);
const { wynik, licznik, ustaw, tekst, otworz, bezNadmiaru, zrzut, dostepnosc } = P;
const ID = DANE.stale.identyfikator;
const OBSLUGA = DANE.stale.obsluga;
const adresMiejsca = (id) => "#/danaco-config/miejsce/" + encodeURIComponent(id);
const okno = (strona) => strona.locator("#okno-akcji");

const POZYCJE = [
  { id: "ustawienie:autoCompactWindow", rodzaj: "ustawienie", nazwa: "autoCompactWindow", plik: "ustawienia.json", sciezka: "autoCompactWindow", wyliczana: false, zabronione: false, powod: "", zakazane_wartosci: [], edytowalna: true, grupa: "Memory and context", temat: "kontekst", decyzja: "do_decyzji", co_robi: "Ustala, przy jakiej długości rozmowy program zastępuje jej starszą część streszczeniem.", polecam: "Twoja decyzja: w aplikacjach proponuję 400 tysięcy jednostek tekstu; u siebie bez zmiany", dlaczego: "Wcześniejsze skracanie obniża koszt, ale nie mamy pomiarów wpływu na jakość.", typ: "liczba", min: 100000, max: 1000000, start: { wlasciciel: null, aplikacje: "400000" }, dla_nas: "U nas decyduje, kiedy długa rozmowa w aplikacji zostaje streszczona.", skutki: { wiecej: "Streszczenie później: więcej pamięci rozmowy, wyższy koszt.", mniej: "Streszczenie wcześniej: niższy koszt, mniej szczegółów." }, plik_polityki: "polityka.json", sciezka_polityki: "autoCompactWindow" },
  { id: "flaga:--input-format", rodzaj: "flaga", nazwa: "--input-format", plik: "flagi.json", sciezka: "ustaw.--input-format", wyliczana: false, zabronione: false, powod: "", zakazane_wartosci: [], edytowalna: true, grupa: "flagi-cli", decyzja: "domyslna", co_robi: "Wybiera sposób podawania pytań w sesji bez rozmowy: zwykły tekst albo strumień wiadomości.", polecam: "Zostawić jak jest", dlaczego: "Zwykły tekst wystarcza.", typ: "wybor", wartosci: ["text", "stream-json"], start: { wlasciciel: null, aplikacje: null } },
  { id: "zmienna:CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", rodzaj: "zmienna", nazwa: "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", plik: "zmienne.json", sciezka: "ustaw.CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", wyliczana: false, zabronione: false, powod: "", zakazane_wartosci: [], edytowalna: true, grupa: "telemetria-i-prywatnosc", decyzja: "ustawic", co_robi: "Program wysyła do Anthropic dane niezbędne tylko pomocniczo: statystyki, raporty błędów, ankiety.", polecam: "Wyłączyć zbędny ruch do Anthropic", dlaczego: "Prywatność: jednym ustawieniem odcina wszystko poza rozmowami z modelem i logowaniem.", typ: "tekst", start: { wlasciciel: "1", aplikacje: "1" }, plik_polityki: "polityka.json", sciezka_polityki: "env.CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC" },
  { id: "zmienna:CLAUDE_CODE_EXTRA_BODY", rodzaj: "zmienna", nazwa: "CLAUDE_CODE_EXTRA_BODY", plik: "zmienne.json", sciezka: "ustaw.CLAUDE_CODE_EXTRA_BODY", wyliczana: false, zabronione: false, powod: "", zakazane_wartosci: [{ opis: "Pole „system” zastępuje blok tożsamości; API odrzuca wtedy zapytania (429) i sesje nie startują.", wzorzec_json_klucz: "system" }], edytowalna: true, grupa: "model-effort-i-myslenie", temat: "model", decyzja: "domyslna", co_robi: "Dokleja własne dane do każdego zapytania wysyłanego do Anthropic.", polecam: "Zostawić jak jest — nie ustawiać", dlaczego: "Błędne użycie usuwa z zapytania blok tożsamości.", typ: "tekst", start: { wlasciciel: null, aplikacje: null } },
  { id: "flaga:--bare", rodzaj: "flaga", nazwa: "--bare", plik: "flagi.json", sciezka: "ustaw.--bare", wyliczana: false, zabronione: true, powod: "Pomija hooki, skille, MCP, pamięć i CLAUDE.md, więc wyłącza guardy serwera i zasady Danaco.", zakazane_wartosci: [], edytowalna: false, grupa: "flagi-cli", decyzja: "zabronione", co_robi: "Uruchamia program w trybie minimalnym.", polecam: "Nie ustawiać — zakazane", dlaczego: "Wyłączyłoby guardy serwera i zasady Danaco.", typ: "logiczny", start: { wlasciciel: null, aplikacje: null } },
  { id: "flaga:--add-dir", rodzaj: "flaga", nazwa: "--add-dir", plik: "skille.json", sciezka: "polecenia", wyliczana: true, zabronione: false, powod: "", zakazane_wartosci: [], edytowalna: false, grupa: "flagi-cli", decyzja: "ustawic", co_robi: "Daje programowi dostęp do dodatkowego katalogu z plikami.", polecam: "Nie ruszać — program ustawia to sam", dlaczego: "Katalog dodaje się samo.", typ: "tekst", start: { wlasciciel: "<katalog miejsca>/profil", aplikacje: "<katalog miejsca>/profil" } },
  { id: "flaga:--ax-screen-reader", rodzaj: "flaga", nazwa: "--ax-screen-reader", plik: "flagi.json", sciezka: "ustaw.--ax-screen-reader", wyliczana: false, zabronione: false, powod: "", zakazane_wartosci: [], edytowalna: true, grupa: "flagi-cli", decyzja: "nie_dotyczy", co_robi: "Wyświetla odpowiedzi prostym tekstem bez ramek i animacji.", polecam: "Nie dotyczy naszych serwerów", dlaczego: "Serwery nie mają ekranu graficznego.", typ: "logiczny", start: { wlasciciel: null, aplikacje: null } },
  { id: "narzedzie:EndConversation", rodzaj: "narzedzie", nazwa: "EndConversation", plik: "narzedzia.json", sciezka: "wbudowane", wyliczana: false, zabronione: false, powod: "", zakazane_wartosci: [], edytowalna: false, grupa: "narzedzia-wbudowane", decyzja: "ustawia_silnik", co_robi: "Pozwala modelowi zakończyć rozmowę, gdy rozmówca jest uporczywie obraźliwy.", polecam: "Nie ruszać — program ustawia to sam", dlaczego: "Program zostawia je zawsze.", typ: "logiczny", start: { wlasciciel: true, aplikacje: true } },
  { id: "zdarzenie_hooka:PostToolUseFailure", rodzaj: "zdarzenie_hooka", nazwa: "PostToolUseFailure", plik: "hooki.json", sciezka: "dodatkowe.PostToolUseFailure", wyliczana: false, zabronione: false, powod: "", zakazane_wartosci: [], edytowalna: true, grupa: "hooki", decyzja: "do_decyzji", co_robi: "Skrypt uruchamia się po nieudanym użyciu narzędzia.", polecam: "Twoja decyzja", dlaczego: "Brakuje pomiaru.", typ: "json", start: { wlasciciel: null, aplikacje: null } },
  { id: "narzedzie:Agent", rodzaj: "narzedzie", nazwa: "Agent", plik: "narzedzia.json", sciezka: "wbudowane", wyliczana: false, zabronione: false, powod: "", zakazane_wartosci: [], edytowalna: true, grupa: "narzedzia-wbudowane", decyzja: "ustawic", co_robi: "Pozwala modelowi powołać pomocnika (podagenta), który wykona część zadania osobno.", polecam: "Zostawić dostępne; w aplikacjach: wyłączyć", dlaczego: "Aplikacje pracują bez pomocników.", typ: "logiczny", start: { wlasciciel: true, aplikacje: false }, dla_nas: "Pomocnicy modelu w sesjach.", skutki: { true: "Model może powołać pomocnika do części zadania.", false: "Model pracuje sam, bez pomocników." } },
];
// Zmienna ruchu pomocniczego stoi na poziomie polityki (polityka.json), a okno skracania rozmowy w pliku ustawień miejsca.
const PLIKI = {
  "profile.json": {}, "zmienne.json": { ustaw: {} }, "ustawienia.json": { autoCompactWindow: 400000 }, "flagi.json": { ustaw: {} },
  "narzedzia.json": { wbudowane: ["Agent", "Bash"] }, "hooki.json": {}, "skille.json": {}, "instrukcja.json": {}, "polityka.json": { env: { CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC: "1" } },
};
// Drugie miejsce testowe: te same pozycje katalogu, ale zdarzenie hooka ma w pliku listę napisów (pozycja JSON o innym kształcie wartości niż w pierwszym miejscu).
const PLIKI_OBSLUGI = { ...PLIKI, "hooki.json": { dodatkowe: { PostToolUseFailure: ["pierwszy", "drugi"] } } };
// Polskie tytuły grup z pola `grupy` katalogu (zaplecze podaje je jako `tytul` w `code_cli.grupy`); grupa bez tytułu pokazuje się pod swoim identyfikatorem.
const TYTULY_GRUP = { "Memory and context": "Ustawienia: pamięć i kontekst" };
// Tematy katalogu (pole `tematy`): kolejność menu z góry na dół; pozycja z polem `temat` jest w temacie, bez niego — w swojej grupie (za tematami).
const TEMATY = [{ id: "model", tytul: "Model, wysiłek i myślenie" }, { id: "kontekst", tytul: "Kontekst, pamięć i skracanie rozmowy" }];
const WIDOCZNE = POZYCJE.filter((p) => !["nie_dotyczy", "ustawia_silnik"].includes(p.decyzja)).length;

/* Pozycja katalogu w kształcie opisu pola z zaplecza (`config_katalog.opis_pozycji_code_cli`). */
function jakZaplecze(p) {
  const powod = p.zabronione ? p.powod || "Pozycja zabroniona w katalogu Code CLI." : p.wyliczana ? p.powod || "Wartość wylicza składanie." : p.edytowalna ? null : p.powod || "Pozycja oznaczona w katalogu Code CLI jako nieedytowalna.";
  const opis = { pole: "code-cli:" + p.id, id: p.id, rodzaj: p.rodzaj, nazwa: p.nazwa, etykieta: p.nazwa, plik: p.plik, sciezka: p.sciezka, typ: p.typ, edytowalne: powod === null, powod,
    zabronione: p.zabronione, wyliczana: p.wyliczana, zakazane_wartosci: p.zakazane_wartosci, ukryta_domyslnie: ["nie_dotyczy", "ustawia_silnik"].includes(p.decyzja), starty: p.start,
    co_robi: p.co_robi, polecam: p.polecam, dlaczego: p.dlaczego, grupa: p.grupa, decyzja: p.decyzja, ...(p.dla_nas ? { dla_nas: p.dla_nas } : {}), ...(p.skutki ? { skutki: p.skutki } : {}), ...(p.temat ? { temat: p.temat } : {}) };
  if (p.sciezka_polityki) Object.assign(opis, { plik_polityki: p.plik_polityki, sciezka_polityki: p.sciezka_polityki });
  if (p.typ === "wybor") opis.opcje = p.wartosci.map((w) => ({ wartosc: w, etykieta: w }));
  if (p.typ === "liczba") Object.assign(opis, { min: p.min, max: p.max });
  return opis;
}

/* Poziom pozycji w plikach próbnego miejsca: „polityka”, gdy zmienna jest w `env` pliku polityka.json; pozycje bez poziomu polityki nie mają poziomu (null). */
function poziomWPlikach(pole) {
  const p = POZYCJE.find((x) => "code-cli:" + x.id === pole);
  if (!p || !p.sciezka_polityki) return null;
  return p.sciezka_polityki.startsWith("env.") && p.sciezka_polityki.slice(4) in PLIKI["polityka.json"].env ? "polityka" : "miejsce";
}

/* Wartość pozycji w plikach próbnego miejsca (tak jak odczytuje ją zaplecze): narzędzie to obecność nazwy na liście, pozostałe to klucz pliku; brak = null. */
function wartoscWPlikach(pole) {
  const p = POZYCJE.find((x) => "code-cli:" + x.id === pole);
  if (!p) return null;
  if (poziomWPlikach(pole) === "polityka") return PLIKI["polityka.json"].env[p.sciezka_polityki.slice(4)];
  const dane = PLIKI[p.plik] || {};
  if (p.rodzaj === "narzedzie") return Array.isArray(dane[p.sciezka]) ? dane[p.sciezka].includes(p.nazwa) : null;
  const wartosc = p.sciezka.split(".").reduce((biezacy, klucz) => (biezacy && typeof biezacy === "object" && klucz in biezacy ? biezacy[klucz] : null), dane);
  return wartosc === undefined ? null : wartosc;
}

/* Katalog Code CLI, gdy próbne repozytorium go nie ma; miejsce testowe w nowym układzie z plikami; podgląd zmian Code CLI w kształcie odpowiedzi zaplecza. */
async function podlaczDaneCodeCli(kontekst, podglady) {
  await kontekst.route(/\/api\/danaco-config\/(katalog|miejsce)(\?|$)/, async (trasa) => {
    const odp = await trasa.fetch();
    const dane = await odp.json();
    const adres = trasa.request().url();
    if (dane.ok && /katalog/.test(adres) && !(dane.code_cli && dane.code_cli.dostepny)) {
      const grupy = [...new Set(POZYCJE.map((p) => p.grupa))].map((g) => ({ grupa: g, ...(TYTULY_GRUP[g] ? { tytul: TYTULY_GRUP[g] } : {}), liczba: POZYCJE.filter((p) => p.grupa === g).length }));
      dane.code_cli = { dostepny: true, powod: null, grupy, tematy: TEMATY, pola: POZYCJE.map(jakZaplecze), pominiete: 0 };
    }
    if (dane.ok && /miejsce/.test(adres) && dane.id === ID) Object.assign(dane, { pliki: PLIKI, uklad: "nowy" });
    if (dane.ok && /miejsce/.test(adres) && dane.id === OBSLUGA) Object.assign(dane, { pliki: PLIKI_OBSLUGI, uklad: "nowy" });
    await trasa.fulfill({ response: odp, json: dane });
  });
  await kontekst.route(/\/api\/danaco-config\/podglad$/, async (trasa) => {
    const cialo = trasa.request().postDataJSON();
    if (!cialo || !Object.keys(cialo.pola || {}).some((k) => k.startsWith("code-cli:"))) return trasa.continue();
    podglady.push(cialo);
    const odp = await trasa.fetch();
    const roznice = Object.entries(cialo.pola).map(([pole, jest]) => {
      const poziomBylo = poziomWPlikach(pole);
      return Object.assign({ pole, etykieta: pole.replace(/^code-cli:[^:]+:/, ""), bylo: wartoscWPlikach(pole), jest },
        poziomBylo ? { poziom_bylo: poziomBylo, poziom_jest: (cialo.poziomy || {})[pole] || poziomBylo } : {});
    });
    await trasa.fulfill({
      response: odp, status: 200, json: {
        ok: true, miejsce: cialo.miejsce, propozycja: "propozycja-code-cli", autor: cialo.autor, wygasa_s: 1800, ryzyko: { poziom: "srednie", powod: "Zmiana pozycji Code CLI działa od następnego uruchomienia miejsca." },
        roznice_pol: roznice, roznice_tresci: [], do_uzupelnienia: [], elementy: {}, zlozone: {},
        roznice_zlozone: [{ plik: "ustawienia.json", rodzaj: "zmieniony", roznice: "@@ -1,3 +1,3 @@\n {\n-  \"autoCompactWindow\": 400000\n+  \"autoCompactWindow\": 500000\n }" }],
      },
    });
  });
}

async function szukaj(strona, wzorzec) {
  await strona.locator('[data-klucz="config-code-cli|szukaj"]').fill(wzorzec);
}

const pozycja = (strona, id) => strona.locator(`li[data-klucz="code-cli|pozycja|${id}"]`);
const stanZmian = (strona) => tekst(strona.locator(".config-code-cli-stan-zmian"));

async function scenariuszCodeCli(przegladarka) {
  await ustaw();
  const kontekst0 = { podglady: [] };
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/pulpit");
  await podlaczDaneCodeCli(kontekst, kontekst0.podglady);
  await strona.evaluate((a) => { location.hash = a; }, adresMiejsca(ID));
  const sekcja = strona.locator('section[data-klucz="blok|config-code-cli"]');
  await sekcja.waitFor({ timeout: 15000 });
  wynik("code-cli: sekcja na stronie miejsca z tytułem", /Code CLI/.test(await tekst(sekcja.locator("h2, h3").first())));
  const menu = strona.locator('nav[aria-label="Grupy ustawień Code CLI"]');
  wynik("code-cli: podsumowanie podaje liczbę pozycji miejsca", new RegExp("Pozycji Code CLI w tym miejscu: " + POZYCJE.length).test(await tekst(strona.locator(".config-code-cli-podsumowanie"))));
  wynik("code-cli: menu z widokami i tematami po polsku; temat zastępuje grupę źródła", (await menu.locator("button", { hasText: "Wymaga uwagi" }).count()) === 1 && (await menu.locator("button", { hasText: "Kontekst, pamięć i skracanie rozmowy" }).count()) === 1 && (await menu.locator("button", { hasText: "Ustawienia: pamięć i kontekst" }).count()) === 0 && (await menu.locator("button", { hasText: "Memory and context" }).count()) === 0);
  const kolejnoscMenu = (await menu.locator("button.config-code-cli-menu-pozycja > span:first-child").allTextContents()).slice(4);
  wynik("code-cli: tematy w kolejności katalogu (z góry na dół), grupy bez tematu za nimi", kolejnoscMenu[0] === "Model, wysiłek i myślenie" && kolejnoscMenu[1] === "Kontekst, pamięć i skracanie rozmowy" && kolejnoscMenu.indexOf("Flagi cli") > 1, JSON.stringify(kolejnoscMenu));
  wynik("code-cli: domyślnie widok „Wymaga uwagi”: pozycja do decyzji jest, zabroniona nie", /Wymaga uwagi/.test(await tekst(menu.locator('button[aria-current="true"]'))) && (await pozycja(strona, "ustawienie:autoCompactWindow").count()) === 1 && (await pozycja(strona, "flaga:--bare").count()) === 0);
  await menu.locator("button", { hasText: "Flagi cli" }).click();
  await pozycja(strona, "flaga:--bare").waitFor({ timeout: 5000 });
  wynik("code-cli: grupa z menu pokazuje tylko swoje pozycje", (await pozycja(strona, "ustawienie:autoCompactWindow").count()) === 0 && (await pozycja(strona, "flaga:--input-format").count()) === 1);
  wynik("code-cli: pozycje, których u nas się nie ustawia, domyślnie schowane", (await pozycja(strona, "flaga:--ax-screen-reader").count()) === 0);
  const zabroniona = pozycja(strona, "flaga:--bare");
  wynik("code-cli: pozycja zabroniona ma zablokowaną kontrolkę i powód", (await zabroniona.locator('input[type="checkbox"]').isDisabled()) && /wyłącza guardy serwera/.test(await tekst(zabroniona)) && /Zablokowana/.test(await tekst(zabroniona)) && (await zabroniona.locator("button").count()) === 0);
  wynik("code-cli: pozycja wyliczana zablokowana z powodem", (await pozycja(strona, "flaga:--add-dir").locator("input").isDisabled()) && /wylicza składanie/.test(await tekst(pozycja(strona, "flaga:--add-dir"))));
  wynik("code-cli: wybór jako lista z opcjami katalogu", (await pozycja(strona, "flaga:--input-format").locator("select option").allInnerTexts()).join(",") === "(nie ustawiono),text,stream-json");

  await szukaj(strona, "streszczeniem");
  const okno1 = pozycja(strona, "ustawienie:autoCompactWindow");
  await okno1.waitFor({ timeout: 5000 });
  const opis = await tekst(okno1);
  wynik("szukanie po prostym opisie: jedna pozycja", (await strona.locator(".config-code-cli-pozycja").count()) === 1);
  wynik("pozycja: opis po polsku, nazwa techniczna, „u nas”, skutki więcej/mniej, zalecana wartość i zalecenie", /streszczeniem/.test(opis) && /autoCompactWindow/.test(opis) && /U nas: U nas decyduje/.test(opis) && /Więcej: Streszczenie później/.test(opis) && /Mniej: Streszczenie wcześniej/.test(opis) && /Zalecane: 400000/.test(opis) && /Zalecenie: Twoja decyzja/.test(opis), opis.slice(0, 500));
  const pole = okno1.locator('input[type="number"]');
  wynik("liczba: pole liczby z granicami z katalogu", (await pole.getAttribute("min")) === "100000" && (await pole.getAttribute("max")) === "1000000");
  await pole.fill("50");
  wynik("liczba: wartość poza zakresem pokazuje błąd i blokuje podgląd", /Najmniejsza dozwolona wartość to 100000/.test(await tekst(okno1)) && (await strona.locator('[data-klucz="code-cli|podglad-przycisk"]').isDisabled()));
  await pole.fill("500000");
  wynik("liczba: poprawna wartość to jedna zmiana", /Zmiany Code CLI do sprawdzenia: 1\./.test(await stanZmian(strona)) && /Zmieniona/.test(await tekst(okno1)));
  const przelacznikOkna = okno1.locator('[data-klucz="code-cli|poziom|ustawienie:autoCompactWindow"] input');
  wynik("poziom: pozycja z pliku miejsca ma poziom „miejsce” i wyłączony przełącznik polityki", /Gdzie zapisane: ustawienia miejsca/.test(await tekst(okno1)) && !(await przelacznikOkna.isChecked()));
  await przelacznikOkna.check();
  wynik("poziom: włączenie przełącznika pokazuje przeniesienie do polityki, bez nowej zmiany", /Gdzie zapisane: ustawienia miejsca → zasada nadrzędna miejsca/.test(await tekst(okno1)) && /Zmiany Code CLI do sprawdzenia: 1\./.test(await stanZmian(strona)));

  await szukaj(strona, "podagenta");
  const agent = pozycja(strona, "narzedzie:Agent");
  await agent.waitFor({ timeout: 5000 });
  wynik("narzędzie: przełącznik włączony, bo nazwa jest na liście wbudowanych", await agent.locator('input[role="switch"]').isChecked());
  wynik("skutek: przy włączonym przełączniku opis skutku tej wartości", /Przy tej wartości: Model może powołać pomocnika/.test(await tekst(agent)));
  await agent.locator("button", { hasText: "Ustaw zalecaną" }).click();
  wynik("wartość zalecana: dla miejsca aplikacji przełącznik wyłączony, skutek nowej wartości", !(await agent.locator('input[role="switch"]').isChecked()) && /Zmiany Code CLI do sprawdzenia: 2\./.test(await stanZmian(strona)) && /Przy tej wartości: Model pracuje sam/.test(await tekst(agent)));

  await szukaj(strona, "NONESSENTIAL_TRAFFIC");
  const ruch = pozycja(strona, "zmienna:CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC");
  await ruch.waitFor({ timeout: 5000 });
  const przelacznikRuchu = ruch.locator('[data-klucz="code-cli|poziom|zmienna:CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] input');
  wynik("poziom: zmienna z polityki pokazuje poziom „polityka”, wartość z polityki i włączony przełącznik", /Gdzie zapisane: zasada nadrzędna miejsca/.test(await tekst(ruch)) && (await ruch.locator("input.config-code-cli-pole").inputValue()) === "1" && (await przelacznikRuchu.isChecked()));
  await przelacznikRuchu.uncheck();
  wynik("poziom: wyłączenie przełącznika przenosi zmienną do miejsca i liczy się jako zmiana", /Gdzie zapisane: zasada nadrzędna miejsca → ustawienia miejsca/.test(await tekst(ruch)) && /Zmiany Code CLI do sprawdzenia: 3\./.test(await stanZmian(strona)));
  await przelacznikRuchu.check();
  wynik("poziom: powrót do bieżącego poziomu znosi zmianę", !/→/.test(await tekst(ruch.locator(".config-code-cli-poziomy"))) && /Zmiany Code CLI do sprawdzenia: 2\./.test(await stanZmian(strona)));

  await szukaj(strona, "EXTRA_BODY");
  const extra = pozycja(strona, "zmienna:CLAUDE_CODE_EXTRA_BODY");
  await extra.waitFor({ timeout: 5000 });
  await extra.locator("input").fill('{"system": "x"}');
  wynik("zakazana wartość: opis z katalogu i zablokowany podgląd", /blok tożsamości/.test(await tekst(extra.locator(".config-code-cli-blad"))) && (await strona.locator('[data-klucz="code-cli|podglad-przycisk"]').isDisabled()));
  await extra.locator("input").fill("");
  wynik("zakazana wartość: wyczyszczenie pola znosi zmianę", /Zmiany Code CLI do sprawdzenia: 2\./.test(await stanZmian(strona)));

  await szukaj(strona, "");
  await menu.locator("button", { hasText: "Niezapisane zmiany" }).click();
  const zmienione = await strona.locator(".config-code-cli-pozycja").evaluateAll((l) => l.map((e) => e.getAttribute("data-klucz")));
  wynik("widok „Niezapisane zmiany”: obie zmienione pozycje", zmienione.includes("code-cli|pozycja|ustawienie:autoCompactWindow") && zmienione.includes("code-cli|pozycja|narzedzie:Agent") && zmienione.length === 2, JSON.stringify(zmienione));
  await menu.locator("button", { hasText: "Wszystkie pozycje" }).click();
  wynik("widok „Wszystkie pozycje” bez pozycji, których u nas się nie ustawia", new RegExp("Pasujące pozycje: " + WIDOCZNE + "\\.").test(await tekst(strona.locator(".config-code-cli-podsumowanie"))), await tekst(strona.locator(".config-code-cli-podsumowanie")));
  await strona.locator("#config-code-cli-ukryte").check();
  wynik("przełącznik pokazuje także pozycje, których u nas się nie ustawia", new RegExp("Pasujące pozycje: " + POZYCJE.length + "\\.").test(await tekst(strona.locator(".config-code-cli-podsumowanie"))));
  await strona.locator("#config-code-cli-ukryte").uncheck();
  await menu.locator("button", { hasText: "Flagi cli" }).click();
  await pozycja(strona, "flaga:--input-format").waitFor({ timeout: 5000 });
  const przyciskZalecanych = strona.locator('[data-klucz="code-cli|grupowo|zalecane"]');
  wynik("akcje grupowe: przycisk „Ustaw zalecane” z liczbą pozycji", /Ustaw zalecane \(\d+\)/i.test(await tekst(przyciskZalecanych)));
  wynik("code-cli: brak poziomego przewijania", await bezNadmiaru(strona));

  await strona.locator('[data-klucz="code-cli|podglad-przycisk"]').click();
  await strona.locator("#config-code-cli-podglad").waitFor({ timeout: 15000 });
  const poslany = kontekst0.podglady[kontekst0.podglady.length - 1] || {};
  const oczekiwane = { "code-cli:ustawienie:autoCompactWindow": 500000, "code-cli:narzedzie:Agent": false };
  wynik("podgląd: do usługi poszły poziomy tylko pozycji, którym przełącznik zmienił poziom", JSON.stringify(poslany.poziomy) === JSON.stringify({ "code-cli:ustawienie:autoCompactWindow": "polityka" }), JSON.stringify(poslany.poziomy));
  wynik("podgląd: do usługi poszły tylko zmiany Code CLI z adresem code-cli:<id>", poslany.miejsce === ID && JSON.stringify(poslany.pola) === JSON.stringify(oczekiwane) && JSON.stringify(poslany.tresc) === "{}" && poslany.autor === "wlasciciel" && typeof poslany.baza === "string", JSON.stringify(poslany));
  const l1 = await licznik();
  wynik("podgląd: ta sama trasa co formularz zmiany (POST /api/danaco-config/podglad)", l1.config.odczyty.some((o) => o.nazwa === "podglad"), JSON.stringify(l1.config.odczyty.slice(-3)));
  const podglad = await tekst(strona.locator("#config-code-cli-podglad"));
  wynik("podgląd: ryzyko, zmiany pozycji i różnice złożonych plików", /Ryzyko: średnie/.test(podglad) && !/srednie/.test(podglad) && /autoCompactWindow: 400000 \(poziom: ustawienia miejsca\) → 500000 \(poziom: zasada nadrzędna miejsca\)/.test(podglad) && /Agent: tak → nie/.test(podglad) && /ustawienia\.json/.test(podglad), podglad.slice(0, 300));
  await dostepnosc(strona, "sekcja Code CLI 1366 px");
  await zrzut(strona, "danaco-config-code-cli");
  await strona.locator('[data-klucz="code-cli|zapisz"]').click();
  await strona.locator("#okno-akcji[open] #okno-wykonaj").waitFor({ timeout: 10000 });
  const oknoZapisu = await tekst(okno(strona));
  wynik("okno zapisu: potwierdzenie przyciskiem, bez pola do wpisywania", /Zapisać zmianę konfiguracji miejsca/.test(oknoZapisu) && (await okno(strona).locator('input[type="text"], textarea').count()) === 0, oknoZapisu.slice(0, 300));
  await strona.locator("#okno-wykonaj").click();
  await strona.locator("#okno-zamknij-koncowe").waitFor({ timeout: 15000 });
  const l2 = await licznik();
  wynik("zapis: akcja zapisz-konfiguracje-miejsca z propozycją podglądu", l2.config.wykonania.some((w) => w.akcja === "zapisz-konfiguracje-miejsca" && w.cel.propozycja === "propozycja-code-cli"), JSON.stringify(l2.config.wykonania));
  await strona.locator("#okno-zamknij-koncowe").click();
  await strona.locator(".config-code-cli-stan-zmian").waitFor({ timeout: 10000 });
  wynik("po zapisie sekcja bez niezapisanych zmian", /Brak zmian w pozycjach Code CLI/.test(await stanZmian(strona)));
  wynik("code-cli: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* Pamięć rodzajów pozycji JSON (A09-04): rodzaj kontrolki wynika z wartości w pliku danego miejsca. Pierwsze miejsce nie ma wartości pozycji (pole JSON), drugie ma listę napisów
   i musi dostać kontrolkę „Jedna pozycja w wierszu”, a nie rodzaj zapamiętany z pierwszego miejsca. */
async function scenariuszPamieciRodzajow(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/pulpit");
  await podlaczDaneCodeCli(kontekst, []);
  const zdarzenie = "zdarzenie_hooka:PostToolUseFailure";
  await strona.evaluate((a) => { location.hash = a; }, adresMiejsca(ID));
  await pozycja(strona, zdarzenie).waitFor({ timeout: 15000 });
  const pierwsze = await tekst(pozycja(strona, zdarzenie));
  wynik("pamięć rodzajów: miejsce bez wartości pokazuje zwykłe pole JSON", (await pozycja(strona, zdarzenie).locator("textarea").count()) === 1 && !/Jedna pozycja w wierszu/.test(pierwsze), pierwsze.slice(0, 200));
  await strona.evaluate((a) => { location.hash = a; }, adresMiejsca(OBSLUGA));
  await strona.getByText("Jedna pozycja w wierszu.").waitFor({ timeout: 8000 });
  const lista = pozycja(strona, zdarzenie).locator("textarea");
  wynik("pamięć rodzajów: drugie miejsce z listą napisów dostaje kontrolkę listy, a nie kształt z pierwszego miejsca", (await lista.count()) === 1 && (await lista.inputValue()) === "pierwszy\ndrugi", await lista.inputValue());
  wynik("pamięć rodzajów: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* Szkic z poprzedniej wersji miejsca (A09-02): nie wraca do formularza sam i nie ginie po cichu — komunikat z „Pokaż szkic” i „Odrzuć szkic”; pokazanie przenosi tylko zmiany,
   które nadal pasują do miejsca (pozycja istnieje i ma dziś inną wartość). */
async function scenariuszStaregoSzkicu(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/pulpit");
  await podlaczDaneCodeCli(kontekst, []);
  const zapisz = (klucz, wartosc) => strona.evaluate(([k, w]) => localStorage.setItem(k, w), [klucz, JSON.stringify(wartosc)]);
  const odczytaj = (klucz) => strona.evaluate((k) => localStorage.getItem(k), klucz);
  await zapisz("config-szkic|" + ID, { baza: "wersja-sprzed-zmiany", zmiany: [["ustawienie:autoCompactWindow", 300000], ["ustawienie:nie-ma-takiej-pozycji", 1]], poziomy: [] });
  await strona.evaluate((a) => { location.hash = a; }, adresMiejsca(ID));
  const komunikatSzkicu = strona.locator('[data-klucz="code-cli|stary-szkic"]');
  await komunikatSzkicu.waitFor({ timeout: 15000 });
  const opis = await tekst(komunikatSzkicu);
  wynik("stary szkic: komunikat z liczbą zmian i przyciskami „Pokaż szkic” i „Odrzuć szkic”", /Szkic z poprzedniej wersji miejsca \(2 zmiany\)/.test(opis) && /Pokaż szkic/i.test(opis) && /Odrzuć szkic/i.test(opis), opis.slice(0, 300));
  wynik("stary szkic: nie wrócił do formularza sam", /Brak zmian w pozycjach Code CLI/.test(await stanZmian(strona)), await stanZmian(strona));
  wynik("stary szkic: czeka pod kluczem z wersją, a klucz bieżącego szkicu jest pusty", (await odczytaj("config-szkic|" + ID)) === null && (await odczytaj("config-szkic-wersja|" + ID + "|wersja-sprzed-zmiany")) !== null);
  await komunikatSzkicu.getByRole("button", { name: "Pokaż szkic" }).click();
  const informacja = strona.locator('[data-klucz="code-cli|informacja-szkicu"]');
  await informacja.waitFor({ timeout: 5000 });
  wynik("stary szkic: „Pokaż szkic” przenosi tylko zmianę, która pasuje do miejsca", /Zmiany Code CLI do sprawdzenia: 1\./.test(await stanZmian(strona)) && /wróciło 1 z 2 zmian/.test(await tekst(informacja)), await stanZmian(strona) + " | " + await tekst(informacja));
  wynik("stary szkic: po pokazaniu komunikat z przyciskami znika, klucz z wersją jest usunięty", (await komunikatSzkicu.count()) === 0 && (await odczytaj("config-szkic-wersja|" + ID + "|wersja-sprzed-zmiany")) === null);
  // Drugi szkic z poprzedniej wersji: „Odrzuć szkic” usuwa go, a bieżąca zmiana zostaje.
  await zapisz("config-szkic-wersja|" + ID + "|inna-wersja", { baza: "inna-wersja", zapisano: Date.now(), zmiany: [["ustawienie:autoCompactWindow", 123456]], poziomy: [] });
  await strona.evaluate((a) => { location.hash = a; }, adresMiejsca(OBSLUGA));
  await strona.getByText("Jedna pozycja w wierszu.").waitFor({ timeout: 8000 });
  await strona.evaluate((a) => { location.hash = a; }, adresMiejsca(ID));
  await komunikatSzkicu.waitFor({ timeout: 8000 });
  await komunikatSzkicu.getByRole("button", { name: "Odrzuć szkic" }).click();
  await komunikatSzkicu.waitFor({ state: "detached", timeout: 5000 });
  wynik("stary szkic: „Odrzuć szkic” usuwa szkic z poprzedniej wersji, a bieżąca zmiana zostaje", (await odczytaj("config-szkic-wersja|" + ID + "|inna-wersja")) === null && /Zmiany Code CLI do sprawdzenia: 1\./.test(await stanZmian(strona)), await stanZmian(strona));
  wynik("stary szkic: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszDawnegoUkladu(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/pulpit");
  await podlaczDaneCodeCli(kontekst, []);
  await strona.evaluate((a) => { location.hash = a; }, adresMiejsca(DANE.stale.kancelaria));
  const sekcja = strona.locator('section[data-klucz="blok|config-code-cli"]');
  await sekcja.waitFor({ timeout: 15000 });
  wynik("dawny układ: komunikat o przeniesieniu", /czeka na przeniesienie do nowego układu/.test(await tekst(sekcja)));
  await szukaj(strona, "streszczeniem");
  const p = pozycja(strona, "ustawienie:autoCompactWindow");
  await p.waitFor({ timeout: 5000 });
  wynik("dawny układ: kontrolki zablokowane, przycisków zmiany brak", (await p.locator('input[type="number"]').isDisabled()) && (await p.locator('input[role="switch"]').isDisabled()) && (await p.locator("button", { hasText: "Ustaw zalecaną" }).count()) === 0 && (await p.locator("button", { hasText: "Usuń" }).count()) === 0);
  wynik("dawny układ: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszTelefonuCodeCli(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/pulpit", { szerokosc: 400, wysokosc: 860 });
  await podlaczDaneCodeCli(kontekst, []);
  await strona.evaluate((a) => { location.hash = a; }, adresMiejsca(ID));
  await strona.locator('section[data-klucz="blok|config-code-cli"]').waitFor({ timeout: 15000 });
  await szukaj(strona, "streszczeniem");
  await pozycja(strona, "ustawienie:autoCompactWindow").waitFor({ timeout: 5000 });
  wynik("telefon 400 px: sekcja Code CLI bez poziomego przewijania", await bezNadmiaru(strona));
  await zrzut(strona, "danaco-config-code-cli-telefon");
  wynik("telefon: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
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
    const wszystkie = { scenariuszCodeCli, scenariuszPamieciRodzajow, scenariuszStaregoSzkicu, scenariuszDawnegoUkladu, scenariuszTelefonuCodeCli };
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
