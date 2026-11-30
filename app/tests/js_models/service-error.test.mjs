// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy wspólnego opisu błędu odpowiedzi usługi (wspolne/service-error.js). Poza przypadkami własnymi: zgodność z dawnymi kopiami (`printerError`, `scannerError`, `cloudError`,
// `previewError`, `projectsError`, `salesError`) na tej samej macierzy odpowiedzi — właściciele tych komponentów mogą je zastąpić bez zmiany komunikatów.
import { test } from "node:test";
import assert from "node:assert/strict";
import { SERVICE_ERROR_TEXTS, describeServiceError } from "../../template/common/service-error.js";
import { cloudError } from "../../template/components/cloud/cloud-api.js";
import { printerError } from "../../template/components/printer/printer-api.js";
import { previewError } from "../../template/components/preview-browser/preview-browser-api.js";
import { projectsError } from "../../template/components/projects/projects-api.js";
import { salesError } from "../../template/components/sales/sales-api.js";
import { scannerError } from "../../template/components/scanner/scanner-api.js";

const odp = (status, data) => ({ network: true, timeout: false, status, data });

test("brak sieci i limit czasu mają własne teksty i kod „network”", () => {
  assert.deepEqual(describeServiceError(null), { code: "network", text: SERVICE_ERROR_TEXTS.noConnection });
  assert.deepEqual(describeServiceError({ network: false, timeout: false }), { code: "network", text: "Nie udało się połączyć z usługą diagnostyki." });
  assert.deepEqual(describeServiceError({ network: false, timeout: true }), { code: "network", text: "Usługa diagnostyki nie odpowiedziała na czas." });
});

test("starszy kształt odpowiedzi { siec, przerwane, status, dane } jest przyjmowany", () => {
  assert.equal(describeServiceError({ siec: false, przerwane: true }).text, SERVICE_ERROR_TEXTS.noTime);
  assert.equal(describeServiceError({ siec: false, przerwane: false }).text, SERVICE_ERROR_TEXTS.noConnection);
  assert.deepEqual(describeServiceError({ siec: true, status: 400, dane: { kod: "x", komunikat: "Zły adres." } }), { code: "x", text: "Zły adres." });
});

test("komunikat usługi wygrywa z tablicą kodów, chyba że ustawiono tableFirst", () => {
  const opcje = { codes: { zly: "Tekst strony." } };
  assert.deepEqual(describeServiceError(odp(400, { kod: "zly", komunikat: "Tekst usługi." }), opcje), { code: "zly", text: "Tekst usługi." });
  assert.deepEqual(describeServiceError(odp(400, { kod: "zly", komunikat: "Tekst usługi." }), Object.assign({ tableFirst: true }, opcje)), { code: "zly", text: "Tekst strony." });
  assert.deepEqual(describeServiceError(odp(400, { kod: "zly" }), opcje), { code: "zly", text: "Tekst strony." });
  assert.deepEqual(describeServiceError(odp(400, { komunikat: "Tylko tekst." }), opcje), { code: "service", text: "Tylko tekst." });
});

test("kod spoza tablicy i nazwy z prototypu nie dają tekstu z tablicy", () => {
  const opcje = { codes: { zly: "Tekst strony." } };
  assert.deepEqual(describeServiceError(odp(500, { kod: "constructor" }), opcje), { code: "constructor", text: SERVICE_ERROR_TEXTS.unexpected + " (HTTP 500)." });
  assert.deepEqual(describeServiceError(odp(500, { kod: "inny" }), opcje), { code: "inny", text: SERVICE_ERROR_TEXTS.unexpected + " (HTTP 500)." });
  assert.deepEqual(describeServiceError(odp(500, null)), { code: "unexpected", text: SERVICE_ERROR_TEXTS.unexpected + " (HTTP 500)." });
  assert.deepEqual(describeServiceError(odp(502, [1, 2])), { code: "unexpected", text: SERVICE_ERROR_TEXTS.unexpected + " (HTTP 502)." });
});

test("HTTP 404 daje „not_found” z tekstem strony albo domyślnym, a statusCodes biorą tekst z tablicy", () => {
  assert.deepEqual(describeServiceError(odp(404, {}), { notFound: "Brak modułu." }), { code: "not_found", text: "Brak modułu." });
  assert.deepEqual(describeServiceError(odp(404, {})), { code: "not_found", text: SERVICE_ERROR_TEXTS.notFound });
  const opcje = { codes: { niedostepny: "Urządzenie nie odpowiada.", brak: "Funkcji brak." }, statusCodes: { 503: "niedostepny", 501: "brak" } };
  assert.deepEqual(describeServiceError(odp(503, {}), opcje), { code: "niedostepny", text: "Urządzenie nie odpowiada." });
  assert.deepEqual(describeServiceError(odp(501, {}), opcje), { code: "brak", text: "Funkcji brak." });
  assert.equal(describeServiceError(odp(504, {}), opcje).code, "unexpected");
});

test("pola kodu i dodatkowe pola tekstu (codeKeys, extraMessageKeys)", () => {
  const opcje = { codeKeys: ["error", "kod"], extraMessageKeys: ["message"], codes: { a: "Tekst A." } };
  assert.deepEqual(describeServiceError(odp(400, { error: "a" }), opcje), { code: "a", text: "Tekst A." });
  assert.deepEqual(describeServiceError(odp(400, { kod: "a" }), opcje), { code: "a", text: "Tekst A." });
  assert.deepEqual(describeServiceError(odp(400, { error: "b", message: "Angielski tekst." }), opcje), { code: "b", text: "Angielski tekst." });
  assert.deepEqual(describeServiceError(odp(400, { kod: "a" })), { code: "a", text: SERVICE_ERROR_TEXTS.unexpected + " (HTTP 400)." });
});

/* ---- Zgodność z dawnymi kopiami ---- */
const KODY = ["printer_unavailable", "printer_auth", "not_implemented", "printer_scan_busy", "printer_scan_not_found", "chmura-limit", "chmura-brak-danych", "sesja-wygasla", "cel-niedozwolony",
  "bilet-niewazny", "serwer-niedostepny", "nie-ma", "program-przestarzaly", "stripe-no-key", "limit-czasu", "za-duzy", "brak-dostepu", "adres-niepoprawny", "inny-kod"];
const STATUSY = [200, 400, 404, 500, 501, 503];

function macierz() {
  const lista = [null, undefined, { network: false, timeout: false }, { network: false, timeout: true }];
  for (const status of STATUSY) {
    lista.push(odp(status, null), odp(status, {}), odp(status, [1]), odp(status, "tekst"));
    for (const kod of KODY) {
      for (const pole of ["kod", "error"]) {
        lista.push(odp(status, { [pole]: kod }), odp(status, { [pole]: kod, komunikat: "Komunikat usługi." }), odp(status, { [pole]: kod, message: "Message." }));
      }
    }
    lista.push(odp(status, { komunikat: "Sam komunikat." }), odp(status, { message: "Sam message." }), odp(status, { komunikat: "", message: "", kod: "" }));
  }
  return lista;
}

const PRINTER_CODES = {
  printer_unavailable: "Komputer biurowy albo drukarka nie odpowiada. Sprawdź, czy komputer jest włączony i połączony z tunelem.",
  printer_auth: "Drukarka odrzuciła logowanie administratora. Sprawdź hasło administratora w sekretach serwera.",
  not_implemented: "Ta funkcja nie jest jeszcze dostępna w usłudze diagnostyki.",
};
const SCANNER_CODES = {
  printer_unavailable: "Komputer biurowy albo skaner nie odpowiada. Sprawdź, czy komputer jest włączony i połączony z tunelem.",
  not_implemented: "Ta funkcja nie jest jeszcze dostępna w usłudze diagnostyki.",
  printer_scan_busy: "Skaner jest zajęty: trwa inne skanowanie albo ktoś używa panelu drukarki. Spróbuj za chwilę.",
  printer_scan_not_found: "Tego skanu już nie ma na serwerze. Odśwież listę.",
};

test("zgodność: printerError", () => {
  const opcje = { codes: PRINTER_CODES, tableFirst: true, codeKeys: ["error", "kod"], extraMessageKeys: ["message"], statusCodes: { 503: "printer_unavailable", 501: "not_implemented" }, notFound: "Usługa diagnostyki nie ma jeszcze modułu drukarki." };
  for (const r of macierz()) assert.deepEqual(describeServiceError(r, opcje), printerError(r), JSON.stringify(r));
});

test("zgodność: scannerError", () => {
  const opcje = { codes: SCANNER_CODES, codeKeys: ["error", "kod"], extraMessageKeys: ["message"], statusCodes: { 503: "printer_unavailable", 501: "not_implemented" }, notFound: "Usługa diagnostyki nie ma jeszcze modułu skanera." };
  for (const r of macierz()) assert.deepEqual(describeServiceError(r, opcje), scannerError(r), JSON.stringify(r));
});

test("zgodność: cloudError", () => {
  const codes = {
    "chmura-brak-danych": "Usługa diagnostyki nie ma kluczy tego dostawcy albo nie może ich odczytać.",
    "chmura-odmowa": "Dostawca odmówił dostępu: klucz nie ma uprawnień do tego odczytu.",
    "chmura-limit": "Strona wyczerpała limit zapytań do dostawcy. Spróbuj za chwilę.",
    "chmura-niedostepny": "Dostawca chmury nie odpowiada. Spróbuj za chwilę.",
    "chmura-nie-ma": "Dostawca nie ma takiego zasobu.",
    "sesja-wygasla": "Sesja wygasła. Zaloguj się ponownie.",
  };
  const opcje = { codes, notFound: "Usługa diagnostyki nie ma jeszcze strony Chmura." };
  for (const r of macierz()) assert.deepEqual(describeServiceError(r, opcje), cloudError(r), JSON.stringify(r));
});

test("zgodność: previewError", () => {
  const codes = {
    "sesja-wygasla": "Sesja wygasła. Zaloguj się ponownie.",
    "brak-dostepu": "Przeglądarka jest dostępna tylko dla administratora.",
    "cel-niedozwolony": "Ten adres nie jest na liście adresów Danaco (konfiguracja Caddy obu serwerów), więc nie można go otworzyć w podglądzie.",
    "adres-niepoprawny": "Adres jest niepoprawny. Podaj adres strony Danaco zaczynający się od https://.",
    "brak-agenta": "Zrzut wymaga przeglądarki na danaco-nexus, a ten serwer nie ma do niej dostępu.",
    "narzedzie-niedostepne": "Na danaco-nexus brakuje przeglądarki potrzebnej do zrzutu.",
    "serwer-niedostepny": "Nie udało się połączyć z serwerem strony albo z danaco-nexus.",
    "limit-czasu": "Strona nie odpowiedziała na czas.",
    "terminal-limit": "Trwa zbyt wiele podglądów naraz. Spróbuj za chwilę.",
    "za-duzy": "Odpowiedź strony jest za duża na podgląd.",
    "bilet-niewazny": "Bilet podglądu wygasł. Odśwież podgląd.",
  };
  const opcje = { codes, tableFirst: true, notFound: "Usługa diagnostyki nie ma jeszcze modułu Przeglądarka." };
  for (const r of macierz()) assert.deepEqual(describeServiceError(r, opcje), previewError(r), JSON.stringify(r));
});

test("zgodność: projectsError (tablica tylko bez komunikatu usługi)", () => {
  const codes = {
    "sesja-wygasla": "Sesja wygasła. Zaloguj się ponownie.",
    "serwer-niedostepny": "Serwer projektów nie odpowiada (brak połączenia SSH).",
    "nie-ma": "Nie ma takiego projektu albo repozytorium.",
    "program-przestarzaly": "Na drugim serwerze działa starsza wersja programu, która nie zna tego odczytu.",
  };
  const opcje = { codes, notFound: "Usługa diagnostyki nie ma jeszcze tej strony (starsza wersja programu)." };
  for (const r of macierz()) assert.deepEqual(describeServiceError(r, opcje), projectsError(r), JSON.stringify(r));
});

test("zgodność: salesError (poza polem keyProblem, które widok dodaje sam)", () => {
  const opcje = { notFound: "Usługa diagnostyki nie zna jeszcze strony „Sprzedaż”. Potrzebne jest wydanie programu z tą funkcją." };
  for (const r of macierz()) {
    const dawny = salesError(r);
    delete dawny.keyProblem;
    assert.deepEqual(describeServiceError(r, opcje), dawny, JSON.stringify(r));
  }
});
