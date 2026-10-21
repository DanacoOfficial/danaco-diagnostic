// Scenariusze karty „Drukarka” w prawdziwej przeglądarce na serwerze próbnym API z mockiem `printer_mock.cjs`: pakiet na żądanie, temat w nagłówku,
// Stan (materiały jako paski, podajniki, alarmy, wykres doby), Kopie konfiguracji (zrób, przywróć, usuń przez okno potwierdzenia, lista kontrolna),
// Drukowanie (wysłanie pliku, walidacja, wariant z grupami, „Sprawdź”, „Drukuj”, stan zlecenia), Konfiguracja (strony, walidacja pól, zapis, historia
// z cofaniem, strona chroniona), Hasło administratora (zmiana bez hasła w żądaniu i na stronie), błędy kontraktu (503, 502, 501), telefon 400 px i axe-core.
// Uruchomienie: node printer.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenariusze.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./kolejka.cjs");
const { pomoce } = require("./pomoce-config.cjs");
const { UPLOAD_DIR } = require("./printer_mock.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const KOD_BRAK_PRZEGLADARKI = 3;
const P = pomoce(katalog, port);
const { wynik, licznik, ustaw, pauza, tekst, otworz, bezNadmiaru, zrzut, dostepnosc } = P;
const widok = (strona) => strona.locator("#widok");

async function otworzKarte(przegladarka, trasa, opcje) {
  const o = await otworz(przegladarka, trasa, opcje);
  await o.strona.locator(".page-tabs").waitFor({ timeout: 15000 });
  await o.strona.waitForFunction(() => !document.querySelector("#widok .ladowanie"), null, { timeout: 15000 });
  return o;
}

async function otworzOkno(strona, przycisk) {
  await przycisk.click();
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

const ostatniePrzygotowanie = async () => { const l = (await licznik()).printer; return l && l.prepared.length ? l.prepared[l.prepared.length - 1] : null; };

/* ---------- Stan ---------- */
async function scenariuszStanu(przegladarka) {
  await ustaw({ drukarka: "ok" });
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "#/drukarka");
  await strona.locator(".printer-material").first().waitFor({ timeout: 15000 });
  wynik("stan: nagłówek i tytuł karty", (await strona.locator("h1").textContent()).trim() === "Drukarka" && (await strona.title()).includes("Drukarka · Stan"), await strona.title());
  const karty = await strona.locator(".page-tabs-tab").allInnerTexts();
  wynik("stan: pięć kart z polskimi etykietami do trzech słów", karty.join("|") === "Stan|Kopie konfiguracji|Drukowanie|Konfiguracja|Hasło administratora" && karty.every((k) => k.split(/\s+/).length <= 3), karty.join("|"));
  wynik("stan: bieżąca karta oznaczona aria-current", (await strona.locator('.page-tabs-tab[aria-current="page"]').innerText()) === "Stan");
  await strona.locator("#przycisk-panelu").click();
  const pozycja = strona.locator('#panel-nawigacji a[href="#/drukarka"]').first();
  await pozycja.waitFor({ timeout: 5000 });
  wynik("nawigacja: „Drukarka” w temacie Urządzenia panelu, oznaczona jako bieżąca", (await pozycja.getAttribute("aria-current")) === "page"
    && (await strona.locator('.panel-nawigacji-temat[data-temat="devices"] a[href="#/drukarka"]').count()) === 1
    && (await strona.locator('.naglowek-nawigacja-link[data-temat="devices"]').getAttribute("aria-current")) === "page");
  await strona.locator("#przycisk-panelu").click();
  await strona.locator("#panel-nawigacji").waitFor({ state: "hidden", timeout: 5000 });
  const liczby = await tekst(strona.locator(".statystyki"));
  wynik("stan: liczby łączności, stanu, alarmów i stron", /Online/.test(liczby) && /Drukuje/.test(liczby) && /2 Alarmy/i.test(liczby) && /48\s?213/.test(liczby), liczby);
  wynik("stan: materiały w grupach (tonery, bębny, pas, utrwalacz, rolki)", (await strona.locator(".printer-grupa").count()) === 5 && (await strona.locator(".printer-material").count()) === 11);
  const cyjan = await tekst(strona.locator(".printer-material", { hasText: "Toner cyjan" }));
  wynik("stan: niski toner z plakietką i paskiem z progiem", /12%/.test(cyjan) && /Niski/.test(cyjan) && (await strona.locator('.printer-material:has-text("Toner cyjan") [role="img"]').getAttribute("aria-label")) === "Toner cyjan: 12%", cyjan);
  wynik("stan: poziom nieznany (IPP -2) bez fałszywej liczby", /Nieznany/.test(await tekst(strona.locator(".printer-material", { hasText: "Rolki podajnika" }))));
  const podajniki = await strona.locator("#printer-tabela-podajnikow tbody tr").allInnerTexts();
  wynik("stan: pięć podajników z formatem, rodzajem i poziomem", podajniki.length === 5 && /Koperta C5 · 162 × 229 mm/.test(podajniki[0]) && /Koperta/.test(podajniki[0]), podajniki.join(" | ").slice(0, 300));
  wynik("stan: mało papieru w podajniku 4", /Mało papieru/.test(podajniki[3]) && /8%/.test(podajniki[3]), podajniki[3]);
  const alarmy = await tekst(strona.locator('section[data-klucz="blok|printer-alarmy"]'));
  wynik("stan: alarm usługi i powód stanu drukarki", /Ostrzeżenie/.test(alarmy) && /Toner cyjan poniżej 15%/.test(alarmy) && /Mało tonera/.test(alarmy) && /toner-low-warning/.test(alarmy), alarmy);
  wynik("stan: wykres doby z brakiem odpowiedzi", (await strona.locator('figure[data-klucz="printer|wykres|figura"]').count()) === 1 && /Brak odpowiedzi w 2 odczytach z 24/.test(await tekst(widok(strona))));
  wynik("stan: bez poziomego przewijania przy 1366 px", await bezNadmiaru(strona));
  const zapytania = (await licznik()).printer.requests;
  wynik("stan: odczyty z kontraktu (status i historia 24 h)", zapytania.includes("GET /api/printer/status") && zapytania.includes("GET /api/printer/status/history?hours=24"), zapytania.join(", "));
  await dostepnosc(strona, "drukarka stan 1366 px");
  await zrzut(strona, "drukarka-stan");
  wynik("stan: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Kopie konfiguracji ---------- */
async function scenariuszKopii(przegladarka) {
  await ustaw({ drukarka: "ok" });
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "#/drukarka/kopie");
  await strona.locator("#printer-tabela-kopii").waitFor({ timeout: 15000 });
  const wiersze = () => strona.locator("#printer-tabela-kopii tbody tr");
  const pierwszy = await tekst(wiersze().first());
  wynik("kopie: lista z nazwą, datą, rozmiarem, skrótem i źródłem", (await wiersze().count()) === 2 && /config-backup-20261021\.backup\.zip/.test(pierwszy) && /9f2c4b7a1d0e/.test(pierwszy) && /Ręczna/.test(pierwszy), pierwszy);
  await otworzOkno(strona, strona.getByRole("button", { name: "Zrób kopię" }));
  wynik("kopie: okno „Zrób kopię” z opisem skutku", /Zrobić kopię konfiguracji drukarki\?/.test(await tekst(strona.locator("#okno-akcji"))) && /SHA-256/.test(await tekst(strona.locator("#okno-akcji"))));
  let p = await ostatniePrzygotowanie();
  wynik("kopie: akcja printer.backup.create bez parametrów na danaco-server", p && p.akcja === "printer.backup.create" && JSON.stringify(p.cel) === "{}" && p.serwer === "danaco-server", JSON.stringify(p));
  wynik("kopie: wynik akcji w oknie", /Kopia konfiguracji zapisana/.test(await wykonajWOknie(strona)));
  await strona.waitForFunction(() => document.querySelectorAll("#printer-tabela-kopii tbody tr").length === 3, null, { timeout: 10000 });
  wynik("kopie: nowa kopia na liście po wykonaniu", true);
  await otworzOkno(strona, wiersze().nth(1).getByRole("button", { name: "Przywróć" }));
  const okno = await tekst(strona.locator("#okno-akcji"));
  wynik("kopie: przywracanie z wysokim ryzykiem i ostrzeżeniem", /Przywrócić konfigurację z kopii\?/.test(okno) && /wysokie/.test(okno) && /zastąpione ustawieniami z kopii/.test(okno), okno.slice(0, 400));
  p = await ostatniePrzygotowanie();
  wynik("kopie: printer.backup.restore z identyfikatorem kopii", p.akcja === "printer.backup.restore" && p.cel.id === "20261021-052544", JSON.stringify(p));
  await strona.keyboard.press("Escape");
  await strona.waitForFunction(() => !document.querySelector("#okno-akcji").open);
  wynik("kopie: Escape zamyka okno bez wykonania", !((await licznik()).printer.executed.some((e) => e.akcja === "printer.backup.restore")));
  await otworzOkno(strona, wiersze().last().getByRole("button", { name: "Usuń" }));
  await wykonajWOknie(strona);
  await strona.waitForFunction(() => document.querySelectorAll("#printer-tabela-kopii tbody tr").length === 2, null, { timeout: 10000 });
  wynik("kopie: usunięcie przez okno potwierdzenia", (await ostatniePrzygotowanie()).akcja === "printer.backup.delete");
  const kroki = strona.locator(".printer-krok");
  wynik("kopie: lista kontrolna po reinstalacji", (await kroki.count()) === 4 && /Zrobione: 0 z 4/.test(await tekst(widok(strona))));
  await strona.getByLabel("Udziały Skany i HPBackup").check();
  await strona.waitForFunction(() => /Zrobione: 1 z 4/.test(document.querySelector("#widok").textContent));
  wynik("kopie: zaznaczenie kroku liczy postęp", true);
  wynik("kopie: polecenia kroku w bloku do przewinięcia", (await strona.locator(".printer-polecenia").count()) === 1);
  await dostepnosc(strona, "drukarka kopie 1366 px");
  await zrzut(strona, "drukarka-kopie");
  wynik("kopie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Drukowanie ---------- */
async function scenariuszDruku(przegladarka) {
  await ustaw({ drukarka: "ok" });
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "#/drukarka/drukowanie");
  await strona.locator("#printer-wariant").waitFor({ timeout: 15000 });
  wynik("druk: warianty w grupach (optgroup)", (await strona.locator("#printer-wariant optgroup").count()) === 6 && (await strona.locator("#printer-wariant option").count()) === 9);
  await strona.getByRole("button", { name: "Drukuj" }).click();
  await strona.locator('#printer-sciezka[aria-invalid="true"]').waitFor({ timeout: 5000 });
  wynik("druk: „Drukuj” bez danych pokazuje błędy pól i nie otwiera okna", !(await strona.locator("#okno-akcji").evaluate((o) => o.open)) && /Wybierz wariant wydruku/.test(await tekst(widok(strona))));
  wynik("druk: fokus na pierwszym błędnym polu", await strona.evaluate(() => document.activeElement && document.activeElement.id === "printer-sciezka"));
  await strona.setInputFiles("#printer-plik", { name: "umowa.docx", mimeType: "application/octet-stream", buffer: Buffer.from("PK") });
  await strona.getByText("Dozwolone są tylko pliki PDF, JPEG i TIFF.").first().waitFor({ timeout: 5000 });
  wynik("druk: zły typ pliku odrzucony przed wysłaniem", ((await licznik()).printer.uploads || []).length === 0);
  await strona.setInputFiles("#printer-plik", { name: "list.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4\n%próbny\n") });
  await strona.waitForFunction((cel) => document.querySelector("#printer-sciezka").value === cel, UPLOAD_DIR + "/list.pdf", { timeout: 10000 });
  const wyslane = (await licznik()).printer.uploads;
  wynik("druk: plik wysłany istniejącym mechanizmem na danaco-server, bez nadpisywania", wyslane.length === 1 && wyslane[0].serwer === "danaco-server" && wyslane[0].nadpisz === "0" && wyslane[0].nazwa === "list.pdf", JSON.stringify(wyslane));
  await strona.selectOption("#printer-wariant", "a3");
  await strona.fill("#printer-kopie", "0");
  await strona.getByRole("button", { name: "Sprawdź" }).click();
  await strona.locator('#printer-kopie[aria-invalid="true"]').waitFor({ timeout: 5000 });
  wynik("druk: zła liczba kopii zatrzymuje sprawdzenie", /Liczba kopii to liczba od 1 do 99/.test(await tekst(widok(strona))));
  await strona.fill("#printer-kopie", "2");
  await strona.getByRole("button", { name: "Sprawdź" }).click();
  await strona.getByText("W żadnym podajniku nie ma papieru A3.").waitFor({ timeout: 10000 });
  wynik("druk: „Sprawdź” pokazuje odmowę drukarki", /Drukarka nie przyjmie tego zlecenia/.test(await tekst(widok(strona))));
  await strona.selectOption("#printer-wariant", "a4-staple-corner");
  wynik("druk: opis wariantu z formatem, stronami i wykończeniem", /Dwustronnie, długa krawędź/.test(await tekst(strona.locator(".printer-fakty"))) && /zszywanie/.test(await tekst(strona.locator(".printer-fakty"))) && /Kolorowy/.test(await tekst(strona.locator(".printer-fakty"))));
  await strona.getByRole("button", { name: "Sprawdź" }).click();
  await strona.getByText("Drukarka przyjmie to zlecenie.").waitFor({ timeout: 10000 });
  wynik("druk: „Sprawdź” z uwagą drukarki", /Zszywanie w rogu nie łączy się z dziurkowaniem/.test(await tekst(widok(strona))));
  await dostepnosc(strona, "drukarka drukowanie 1366 px");
  await otworzOkno(strona, strona.getByRole("button", { name: "Drukuj" }));
  const okno = await tekst(strona.locator("#okno-akcji"));
  wynik("druk: okno potwierdzenia z plikiem, wariantem, kopiami i kolorem", /Wydrukować plik\?/.test(okno) && okno.includes(UPLOAD_DIR + "/list.pdf") && /Zszywanie w rogu/.test(okno) && /kolorowy/.test(okno), okno.slice(0, 400));
  const p = await ostatniePrzygotowanie();
  wynik("druk: akcja printer.print z file_id, preset i copies", p.akcja === "printer.print" && p.cel.file_id === UPLOAD_DIR + "/list.pdf" && p.cel.preset === "a4-staple-corner" && p.cel.copies === 2, JSON.stringify(p));
  await wykonajWOknie(strona);
  await strona.locator('section[data-klucz="blok|printer-zlecenie"]').waitFor({ timeout: 10000 });
  wynik("druk: stan zlecenia pod formularzem", /Zlecenie nr 101/.test(await tekst(widok(strona))));
  await strona.waitForFunction(() => /Strony gotowe: 4/.test(document.querySelector("#widok").textContent), null, { timeout: 20000 });
  wynik("druk: odpytywanie zlecenia do stanu końcowego", /Wydrukowane/.test(await tekst(strona.locator('section[data-klucz="blok|printer-zlecenie"] .plakietka'))) && !/Odświeżam/.test(await tekst(widok(strona))), await tekst(strona.locator('section[data-klucz="blok|printer-zlecenie"]')));
  await zrzut(strona, "drukarka-drukowanie");
  wynik("druk: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Konfiguracja ---------- */
async function scenariuszKonfiguracji(przegladarka) {
  await ustaw({ drukarka: "ok" });
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "#/drukarka/konfiguracja");
  await strona.locator(".printer-strona").first().waitFor({ timeout: 15000 });
  wynik("konfiguracja: grupy i strony ustawień", (await strona.locator(".printer-strony-grupa").count()) === 4 && /tylko odczyt/.test(await tekst(strona.locator(".printer-strona", { hasText: "TCP/IP" }))));
  wynik("konfiguracja: historia zmian z jednym wpisem", (await strona.locator("#printer-tabela-historii tbody tr").count()) === 1);
  await strona.getByRole("button", { name: /Opcje druku/ }).click();
  await strona.locator("#printer-pole-Copies").waitFor({ timeout: 10000 });
  const adresStrony = await strona.evaluate(() => location.hash);
  wynik("konfiguracja: wybrana strona ustawień jest w adresie (`?strona=`)", /^#\/drukarka\/konfiguracja\?strona=/.test(adresStrony), adresStrony);
  wynik("konfiguracja: pola haseł i ukryte nie są pokazywane", (await strona.locator("#printer-pole-AdminPassword, #printer-pole-CSRFToken").count()) === 0 && !/\*\*\*\*/.test(await tekst(widok(strona))));
  wynik("konfiguracja: bez zmian przycisk „Zastosuj” jest wyłączony", await strona.getByRole("button", { name: "Zastosuj" }).isDisabled());
  await strona.fill("#printer-pole-Copies", "0");
  await strona.locator("#printer-pole-Copies").press("Tab");
  await strona.locator('#printer-pole-Copies[aria-invalid="true"]').waitFor({ timeout: 5000 });
  wynik("konfiguracja: walidacja liczby z zakresem i opisem błędu", /Wpisz liczbę od 1 do 9999/.test(await tekst(widok(strona))) && (await strona.locator("#printer-pole-Copies").getAttribute("aria-describedby")) === "printer-pole-Copies-opis printer-pole-Copies-blad");
  await strona.getByRole("button", { name: "Zastosuj" }).click();
  wynik("konfiguracja: błędne pole blokuje zapis", !(await strona.locator("#okno-akcji").evaluate((o) => o.open)) && await strona.evaluate(() => document.activeElement.id === "printer-pole-Copies"));
  await strona.fill("#printer-pole-Copies", "2");
  await strona.locator("#printer-pole-Copies").press("Tab");
  await strona.getByLabel("Druk dwustronny").uncheck();
  await strona.selectOption("#printer-pole-PaperSize", "iso_a3_297x420mm");
  await strona.locator(".printer-licznik", { hasText: /^3 zmiany$/ }).waitFor({ timeout: 5000 });
  await otworzOkno(strona, strona.getByRole("button", { name: "Zastosuj" }));
  const okno = await tekst(strona.locator("#okno-akcji"));
  wynik("konfiguracja: okno pokazuje „było → będzie” każdego pola", /Format papieru: A4 → A3\./.test(okno) && /Druk dwustronny: włączone → wyłączone\./.test(okno) && /Liczba kopii: 1 → 2\./.test(okno), okno.slice(0, 500));
  const p = await ostatniePrzygotowanie();
  wynik("konfiguracja: printer.config.apply ze ścieżką i tylko zmienionymi polami", p.akcja === "printer.config.apply" && p.cel.path === "/hp/device/DefaultPrintOptions/Index" && JSON.stringify(p.cel.changes) === JSON.stringify({ Copies: "2", Duplex: null, PaperSize: "iso_a3_297x420mm" }), JSON.stringify(p));
  await wykonajWOknie(strona);
  await strona.waitForFunction(() => document.querySelectorAll("#printer-tabela-historii tbody tr").length === 2, null, { timeout: 10000 });
  await strona.locator(".printer-licznik", { hasText: /^Brak zmian$/ }).waitFor({ timeout: 10000 });
  wynik("konfiguracja: po zapisie strona odczytana od nowa z nowymi wartościami", (await strona.locator("#printer-pole-PaperSize").inputValue()) === "iso_a3_297x420mm" && !(await strona.getByLabel("Druk dwustronny").isChecked()));
  await otworzOkno(strona, strona.locator("#printer-tabela-historii tbody tr").first().getByRole("button", { name: "Cofnij" }));
  wynik("konfiguracja: cofnięcie pokazuje wartości do przywrócenia", /PaperSize: iso_a3_297x420mm → iso_a4_210x297mm\./.test(await tekst(strona.locator("#okno-akcji"))));
  wynik("konfiguracja: printer.config.revert z identyfikatorem wpisu", (await ostatniePrzygotowanie()).akcja === "printer.config.revert" && (await ostatniePrzygotowanie()).cel.entry_id === "h-2");
  await wykonajWOknie(strona);
  await strona.waitForFunction(() => document.querySelectorAll("#printer-tabela-historii tbody tr").length === 3, null, { timeout: 10000 });
  wynik("konfiguracja: cofnięta zmiana oznaczona w historii", /Cofnięta/.test(await tekst(strona.locator("#printer-tabela-historii"))));
  await dostepnosc(strona, "drukarka konfiguracja 1366 px");
  await zrzut(strona, "drukarka-konfiguracja");
  await strona.getByRole("button", { name: /TCP\/IP/ }).click();
  await strona.locator("#printer-pole-IPv4Address").waitFor({ timeout: 10000 });
  wynik("konfiguracja: strona sieci chroniona, pola tylko do odczytu, bez zapisu", /Ta strona jest chroniona/.test(await tekst(widok(strona))) && await strona.locator("#printer-pole-IPv4Address").isDisabled()
    && (await strona.getByRole("button", { name: "Zastosuj" }).count()) === 0);
  wynik("konfiguracja: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* Układ strony „Skanowanie do e-mail”: sekcje, pola „edytowalne przez użytkownika” w wierszu pola, pola techniczne za „Zaawansowane”, akcje. */
async function sprawdzUkladEmail(strona, nazwa, szerokosc) {
  const etykieta = "układ e-mail " + nazwa + " px: ";
  const tytuly = await strona.locator(".printer-sekcja-tytul").allInnerTexts();
  wynik(etykieta + "sekcje Ogólne, Nadawca, Wiadomość, Plik skanu", tytuly.join("|") === "Ogólne|Nadawca|Wiadomość|Plik skanu", tytuly.join("|"));
  const szczegoly = strona.locator("details.printer-zaawansowane");
  wynik(etykieta + "pola techniczne w zwiniętym bloku „Zaawansowane (pola techniczne)”", (await szczegoly.count()) === 1 && !(await szczegoly.evaluate((d) => d.open))
    && /Zaawansowane \(pola techniczne\)/.test(await szczegoly.locator("summary").innerText()));
  wynik(etykieta + "nazwy techniczne ukryte, dopóki blok jest zwinięty", !(await strona.getByText("SmtpServerSelectAll").isVisible()) && !(await strona.getByText("SmtpServerContractId").isVisible()));
  const wiersz = strona.locator(".printer-wiersz", { has: strona.locator("#printer-pole-Subject") });
  wynik(etykieta + "„Możliwość edytowania przez użytkownika” w wierszu pola Temat, nie jako osobny kafelek",
    (await wiersz.locator(".printer-wiersz-glowa .printer-flaga input#printer-pole-SubjectEditable").count()) === 1);
  wynik(etykieta + "pięć pól edytowalnych połączonych z polami (brak osobnych wierszy)", (await strona.locator(".printer-flaga").count()) === 5 && (await strona.locator(".printer-sekcja > .printer-sekcja-pola > .printer-wiersz-przelacznik").count()) === 1);
  const wymiary = await strona.evaluate(() => {
    const miary = (selektor) => Array.from(document.querySelectorAll(selektor)).filter((el) => el.offsetParent !== null).map((el) => Math.round(el.getBoundingClientRect().height));
    const kolumna = document.querySelector(".printer-ustawienia");
    return { kontrolki: miary("input.printer-kontrolka, select.printer-kontrolka"), szerokosc: kolumna ? Math.round(kolumna.getBoundingClientRect().width) : 0, przyciski: miary(".printer-akcje .przycisk") };
  });
  wynik(etykieta + "kontrolki tekstowe i listy mają po 40 px", wymiary.kontrolki.length >= 8 && wymiary.kontrolki.every((w) => w === 40), JSON.stringify(wymiary.kontrolki));
  wynik(etykieta + "przyciski akcji mają po 40 px", wymiary.przyciski.length === 2 && wymiary.przyciski.every((w) => w === 40), JSON.stringify(wymiary.przyciski));
  wynik(etykieta + "formularz jednokolumnowy do 720 px", wymiary.szerokosc > 0 && wymiary.szerokosc <= 720, String(wymiary.szerokosc));
  const kolumny = await strona.evaluate(() => new Set(Array.from(document.querySelectorAll(".printer-sekcja > .printer-sekcja-pola > .printer-wiersz")).filter((el) => el.offsetParent !== null).map((el) => Math.round(el.getBoundingClientRect().left))).size);
  wynik(etykieta + "wszystkie pola w jednej kolumnie", kolumny === 1, String(kolumny));
  wynik(etykieta + "„Zastosuj” wyłączony, licznik „Brak zmian”", await strona.getByRole("button", { name: "Zastosuj" }).isDisabled() && /^Brak zmian$/.test(await strona.locator(".printer-licznik").innerText()));
  wynik(etykieta + "wiersz akcji przyklejony do dołu okna", await strona.locator(".printer-akcje").evaluate((el) => getComputedStyle(el).position === "sticky" && getComputedStyle(el).bottom === "0px"));
  const sciezka = await strona.locator(".printer-sciezka-techniczna").innerText();
  wynik(etykieta + "tytuł strony i pod nim ścieżka jako mała etykieta techniczna", sciezka === "/hp/device/BasicSend/Index" && (await strona.locator("#printer-edytor-tytul").innerText()) === "Skanowanie do e-mail");
  wynik(etykieta + "lista stron: " + (szerokosc < 900 ? "rozwijana lista" : "lista po lewej z zaznaczeniem"), szerokosc < 900
    ? (await strona.locator("#printer-strony-lista").isVisible()) && !(await strona.locator(".printer-strony").isVisible())
    : (await strona.locator('.printer-strona[aria-current="true"]').innerText()).includes("Skanowanie do e-mail") && !(await strona.locator("#printer-strony-lista").isVisible()));
  wynik(etykieta + "bez poziomego przewijania", await bezNadmiaru(strona));
  await strona.locator("#printer-pole-Subject").fill("Nowy temat");
  await strona.locator("#printer-pole-SubjectEditable").uncheck();
  await strona.locator(".printer-licznik", { hasText: /^2 zmiany$/ }).waitFor({ timeout: 5000 });
  wynik(etykieta + "po zmianie licznik „2 zmiany” i aktywny „Zastosuj”", await strona.getByRole("button", { name: "Zastosuj" }).isEnabled());
  await strona.getByRole("button", { name: "Przywróć wartości" }).click();
  await strona.locator(".printer-licznik", { hasText: /^Brak zmian$/ }).waitFor({ timeout: 5000 });
  wynik(etykieta + "„Przywróć wartości” cofa zmiany i wyłącza „Zastosuj”", (await strona.locator("#printer-pole-Subject").inputValue()) === "Skan z drukarki HP" && await strona.getByRole("button", { name: "Zastosuj" }).isDisabled());
  await szczegoly.locator("summary").click();
  wynik(etykieta + "„Zaawansowane” rozwija pola techniczne", (await strona.locator("#printer-pole-SmtpServerContractId").isVisible()) && (await strona.getByText("SmtpServerSelectAll").isVisible()));
  await dostepnosc(strona, "drukarka konfiguracja e-mail " + nazwa + " px");
  await szczegoly.locator("summary").click();
}

/* ---------- Konfiguracja: zrzuty strony „Skanowanie do e-mail” (porównanie przed/po przebudowie) ---------- */
async function scenariuszZrzutowKonfiguracji(przegladarka) {
  await ustaw({ drukarka: "ok" });
  const prefiks = process.env.DANACO_ZRZUT_PREFIKS || "konfiguracja-email";
  for (const [nazwa, szerokosc, wysokosc] of [["1366", 1366, 900], ["800", 800, 900], ["400", 400, 800]]) {
    const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "#/drukarka/konfiguracja", { szerokosc, wysokosc });
    if (szerokosc < 900) await strona.selectOption("#printer-strony-lista", "/hp/device/BasicSend/Index");
    else await strona.getByRole("button", { name: /Skanowanie do e-mail/ }).click();
    await strona.locator("#printer-pole-FromAddress").waitFor({ timeout: 10000 });
    await pauza(300);
    if (process.env.DANACO_ZRZUT_PREFIKS !== "przed") await sprawdzUkladEmail(strona, nazwa, szerokosc);
    await zrzut(strona, prefiks + "-" + nazwa);
    wynik("zrzuty konfiguracji " + nazwa + " px: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
    await kontekst.close();
  }
}

/* ---------- Hasło administratora ---------- */
async function scenariuszHasla(przegladarka) {
  await ustaw({ drukarka: "ok" });
  const { kontekst, strona, bledy } = await otworzKarte(przegladarka, "#/drukarka/haslo");
  await strona.getByRole("button", { name: "Zmień hasło" }).waitFor({ timeout: 15000 });
  const fakty = await tekst(strona.locator(".printer-fakty"));
  wynik("hasło: stan „Ustawione” i data ostatniej zmiany", /Ustawione/.test(fakty) && /\d{1,2}:\d{2}/.test(fakty) && !/nieznana/.test(fakty), fakty);
  wynik("hasło: na stronie nie ma pola hasła", (await strona.locator('#widok input[type="password"]').count()) === 0);
  await otworzOkno(strona, strona.getByRole("button", { name: "Zmień hasło" }));
  const okno = await tekst(strona.locator("#okno-akcji"));
  wynik("hasło: okno z wysokim ryzykiem i informacją, że hasło nie będzie pokazane", /wysokie/.test(okno) && /nie pokaże nowego hasła/.test(okno) && (await strona.locator('#okno-akcji input[type="password"]').count()) === 0, okno.slice(0, 400));
  const p = await ostatniePrzygotowanie();
  wynik("hasło: printer.password.change bez parametru hasła", p.akcja === "printer.password.change" && JSON.stringify(p.cel) === "{}" && JSON.stringify(p.pola) === JSON.stringify(["akcja", "cel", "serwer"]), JSON.stringify(p));
  const wynikOkna = await wykonajWOknie(strona);
  wynik("hasło: wynik bez hasła", /zmienione i zapisane w sekretach/.test(wynikOkna));
  await strona.waitForFunction(() => /06:15|08:15/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 }).catch(() => null);
  wynik("hasło: stan odświeżony po zmianie", ((await licznik()).printer.requests.filter((r) => r === "GET /api/printer/password/status")).length >= 2);
  await dostepnosc(strona, "drukarka hasło 1366 px");
  await zrzut(strona, "drukarka-haslo");
  wynik("hasło: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Błędy kontraktu ---------- */
async function scenariuszBledow(przegladarka) {
  await ustaw({ drukarka: "niedostepna" });
  let o = await otworzKarte(przegladarka, "#/drukarka");
  wynik("błędy: 503 printer_unavailable — komunikat o komputerze lub drukarce", /Komputer biurowy albo drukarka nie odpowiada/.test(await tekst(widok(o.strona))));
  await P.stub("/_ustaw", { drukarka: "ok" });
  await o.strona.getByRole("button", { name: "Spróbuj ponownie" }).first().click();
  await o.strona.locator(".printer-material").first().waitFor({ timeout: 10000 });
  wynik("błędy: „Spróbuj ponownie” wczytuje stan po powrocie drukarki", true);
  await zrzut(o.strona, "drukarka-niedostepna-po-ponowieniu");
  await o.kontekst.close();
  await ustaw({ drukarka: "logowanie" });
  o = await otworzKarte(przegladarka, "#/drukarka/kopie");
  wynik("błędy: 502 printer_auth — logowanie administratora odrzucone", /odrzuciła logowanie administratora/.test(await tekst(widok(o.strona))));
  await o.kontekst.close();
  await ustaw({ drukarka: "brak" });
  o = await otworzKarte(przegladarka, "#/drukarka/drukowanie");
  wynik("błędy: 501 not_implemented — funkcja jeszcze niedostępna", /nie jest jeszcze dostępna/.test(await tekst(widok(o.strona))));
  await o.kontekst.close();
  await ustaw({ drukarka: "offline" });
  o = await otworzKarte(przegladarka, "#/drukarka");
  await o.strona.locator(".printer-material").first().waitFor({ timeout: 10000 });
  wynik("błędy: stan offline — komunikat krytyczny i ostatnie wartości", /z ostatniego udanego odczytu/.test(await tekst(widok(o.strona))) && /Brak/.test(await tekst(o.strona.locator(".statystyki"))));
  wynik("błędy: brak błędów skryptu", o.bledy.length === 0, JSON.stringify(o.bledy));
  await o.kontekst.close();
  await ustaw({ drukarka: "pusto" });
  o = await otworzKarte(przegladarka, "#/drukarka/kopie");
  wynik("błędy: pusta lista kopii z podpowiedzią", /Nie ma jeszcze żadnej kopii konfiguracji/.test(await tekst(widok(o.strona))));
  await o.kontekst.close();
}

/* ---------- Telefon ---------- */
async function scenariuszTelefonu(przegladarka) {
  await ustaw({ drukarka: "ok" });
  for (const trasa of ["#/drukarka", "#/drukarka/kopie", "#/drukarka/drukowanie", "#/drukarka/konfiguracja", "#/drukarka/haslo"]) {
    const { kontekst, strona, bledy } = await otworzKarte(przegladarka, trasa, { szerokosc: 400, wysokosc: 800 });
    if (trasa === "#/drukarka/konfiguracja") {
      await strona.selectOption("#printer-strony-lista", "/hp/device/DefaultPrintOptions/Index");
      await strona.locator("#printer-pole-Copies").waitFor({ timeout: 10000 });
    }
    await pauza(300);
    wynik("telefon 400 px " + trasa + ": bez poziomego przewijania", await bezNadmiaru(strona));
    const male = await strona.evaluate(() => Array.from(document.querySelectorAll("#widok .page-tabs-tab, #widok .printer-strona, #widok button")).filter((el) => el.offsetParent !== null)
      .map((el) => el.getBoundingClientRect()).filter((r) => r.height < 24 || r.width < 24).length);
    wynik("telefon 400 px " + trasa + ": cele dotykowe co najmniej 24 px", male === 0, String(male));
    wynik("telefon 400 px " + trasa + ": brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
    if (trasa === "#/drukarka" || trasa === "#/drukarka/konfiguracja") {
      await dostepnosc(strona, "drukarka 400 px " + trasa);
      await zrzut(strona, "drukarka-telefon-" + (trasa.split("/")[2] || "stan"));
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
    const wszystkie = { scenariuszStanu, scenariuszKopii, scenariuszDruku, scenariuszKonfiguracji, scenariuszZrzutowKonfiguracji, scenariuszHasla, scenariuszBledow, scenariuszTelefonu };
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
