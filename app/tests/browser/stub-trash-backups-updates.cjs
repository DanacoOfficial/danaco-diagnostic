// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Odczyty na żądanie dla serwera próbnego API: starsze sesje kopii, dziennik sesji kopii i historia instalacji apt.
// Odpowiedzi pochodzą z pliku kopie-aktualizacje.json obok stanu, zapisanego przez test z prawdziwego kodu usługi (bez pliku moduł niczego nie obsługuje).
// Warianty: scenariusz.kopie_odczyt i scenariusz.historia_apt = "blad" (błąd serwera) albo "pusta" (historia bez wpisów).
const fs = require("fs");
const path = require("path");

const ODCZYTY = ["kopie-sesje", "kopie-sesja-dziennik", "aktualizacje-historia"];
let dane = null;
let wczytano = false;

function wczytaj(katalog) {
  if (!wczytano) {
    wczytano = true;
    const plik = path.join(katalog, "kopie-aktualizacje.json");
    dane = fs.existsSync(plik) ? JSON.parse(fs.readFileSync(plik, "utf8")) : null;
  }
  return dane;
}

const blad = (cialo) => [502, { ok: false, kod: "serwer-niedostepny", komunikat: "Brak połączenia SSH z serwerem " + cialo.serwer + "." }];

function odczyt(d, cialo, scenariusz) {
  const p = cialo.parametry || {};
  if (cialo.odczyt === "kopie-sesje") {
    if (scenariusz.kopie_odczyt === "blad") return blad(cialo);
    const przesuniecie = p.przesuniecie || 0;
    const ilosc = p.ilosc || 25;
    return [200, { ok: true, sesje: d.sesje.slice(przesuniecie, przesuniecie + ilosc), razem: d.sesje.length, przesuniecie, ilosc, pobrano: new Date().toISOString() }];
  }
  if (cialo.odczyt === "kopie-sesja-dziennik") {
    if (scenariusz.kopie_odczyt === "blad") return blad(cialo);
    const id = String(p.id || "").replace(/[{}]/g, "").toLowerCase();
    const wpis = d.dzienniki[id];
    if (!wpis) return [409, { ok: false, kod: "cel-zmienil-sie", komunikat: "Tej sesji nie ma już na liście agenta kopii. Odśwież stronę." }];
    return [200, Object.assign({ ok: true }, wpis[p.tylko_problemy ? "problemy" : "wszystko"])];
  }
  if (scenariusz.historia_apt === "blad") return blad(cialo);
  const filtr = String(p.pakiet || "").toLowerCase();
  const wpisy = scenariusz.historia_apt === "pusta" ? [] : d.historia.filter((w) => !filtr || w.dzialania.some((x) => x.pakiety.some((k) => k.nazwa.toLowerCase().includes(filtr))));
  const przesuniecie = p.przesuniecie || 0;
  const ilosc = p.ilosc || 25;
  return [200, { ok: true, wpisy: wpisy.slice(przesuniecie, przesuniecie + ilosc), razem: wpisy.length, przesuniecie, ilosc, pobrano: new Date().toISOString() }];
}

/* Kosz porcjami (scenariusz.kosz = "porcje"): 250 wpisów od najnowszych, jak `kosz_wpisy.lista` — `limit`, `offset`, `before` w żądaniu; `total`, `has_more`, `offset`, `limit`, `before` w odpowiedzi. */
const WPISOW_KOSZA_PORCJE = 250;
const CZAS_PORCJI_MS = Date.parse("2026-10-22T10:00:00Z");
function wpisyPorcji() {
  return Array.from({ length: WPISOW_KOSZA_PORCJE }, (_, i) => {
    const czas = new Date(CZAS_PORCJI_MS - (i + 1) * 60000).toISOString().replace(/\.\d+Z$/, "Z");
    const nazwa = "plik-" + String(i + 1).padStart(3, "0") + ".log";
    return { sciezka: "/danaco-nexus/danaco-trash/srv/data/" + czas + "_" + nazwa, nazwa, katalog_zrodlowy: "/srv/data", zrodlo: "/srv/data/" + nazwa, typ: "plik", rozmiar: 1024 + i, usunieto: czas, wygasa: new Date(Date.now() + 86400000).toISOString() };
  });
}
function kosz(cialo, pomocnicy) {
  const { licznik } = pomocnicy;
  (licznik.porcjeKosza = licznik.porcjeKosza || []).push(cialo);
  const wszystkie = wpisyPorcji();
  const before = cialo.before || new Date().toISOString();
  const offset = cialo.offset || 0;
  const limit = cialo.limit || wszystkie.length;
  const wpisy = wszystkie.slice(offset, offset + limit);
  return [200, { ok: true, dostepny: true, wpisy, total: wszystkie.length, has_more: !!cialo.limit && offset + wpisy.length < wszystkie.length, offset, limit: cialo.limit || null, before,
    pasuje: wszystkie.length, obcieto: false, szukaj: cialo.szukaj || null, korzenie: ["/danaco-nexus/danaco-trash"], teraz: new Date().toISOString(), nastepne_czyszczenie: wpisy[0] ? wpisy[0].wygasa : null }];
}

function obsluz(zadanie, wynik, adres, cialo, tresc, pomocnicy) {
  if (adres === "/api/kosz/lista" && pomocnicy.scenariusz.kosz === "porcje") {
    const [status, odp] = kosz(cialo || {}, pomocnicy);
    pomocnicy.odpowiedz(zadanie, wynik, status, odp);
    return true;
  }
  if (adres !== "/api/zarzadzanie/odczyt" || !cialo || !ODCZYTY.includes(cialo.odczyt)) return false;
  const d = wczytaj(pomocnicy.katalog);
  if (!d) return false;
  const { odpowiedz, licznik, scenariusz } = pomocnicy;
  licznik.odczytyUtrzymania = licznik.odczytyUtrzymania || [];
  licznik.odczytyUtrzymania.push(cialo);
  const [status, odp] = odczyt(d, cialo, scenariusz);
  odpowiedz(zadanie, wynik, status, odp);
  return true;
}

module.exports = { obsluz };
