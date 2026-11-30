// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* Repozytorium plików: logika bez DOM (opis stanu katalogu, komunikaty wyników szukania, sprawdzenie pliku do wysłania); testy w node. */
export const TRYBY_SZUKANIA = [["oba", "Nazwa i treść"], ["nazwa", "Tylko nazwa"], ["tresc", "Tylko treść"]];

export function nazwaPlikuWspolnego(sciezka) {
  const s = String(sciezka || "");
  return s.slice(s.lastIndexOf("/") + 1) || s;
}

export function katalogPlikuWspolnego(sciezka) {
  const s = String(sciezka || "");
  const i = s.lastIndexOf("/");
  return i <= 0 ? "/" : s.slice(0, i);
}

export function trybPoprawny(tryb) {
  return TRYBY_SZUKANIA.some(([id]) => id === tryb) ? tryb : "oba";
}

/* Stan katalogu z przeglądu: dostępny, brak katalogu albo błąd odczytu (z komunikatem usługi). */
export function stanKataloguWspolnego(k) {
  if (!k) return { rodzaj: "brak", tekst: "Brak danych." };
  if (k.istnieje) return { rodzaj: "ok", tekst: "Dostępny" };
  if (k.blad && (k.blad.kod === "nie-ma" || k.blad.kod === "nie-katalog")) return { rodzaj: "brak", tekst: "Katalog nie istnieje na serwerze " + k.serwer + "." };
  return { rodzaj: "blad", tekst: (k.blad && k.blad.komunikat) || "Nie udało się odczytać katalogu." };
}

export function opisZawartosci(k) {
  if (!k || !k.istnieje) return null;
  const pliki = Number.isFinite(k.plikow) ? k.plikow : 0;
  const katalogi = Number.isFinite(k.katalogow) ? k.katalogow : 0;
  return { pliki, katalogi };
}

/* Czy plik może zostać wysłany do magazynu: rozmiar w limicie usługi i nazwa bez ukośnika. */
export function sprawdzPlikDoWyslania(plik, limitB) {
  if (!plik || typeof plik.name !== "string" || !plik.name || plik.name.includes("/") || plik.name === "." || plik.name === "..") return { ok: false, tekst: "Nazwa pliku jest niepoprawna." };
  if (Number.isFinite(limitB) && plik.size > limitB) return { ok: false, tekst: "Plik " + plik.name + " jest za duży do repozytorium plików." };
  return { ok: true, tekst: null };
}

export function komunikatWynikow(wynik) {
  if (!wynik) return null;
  const n = Array.isArray(wynik.wyniki) ? wynik.wyniki.length : 0;
  const czesci = [];
  if (n === 0) czesci.push("Brak wyników dla „" + wynik.zapytanie + "”.");
  else czesci.push("Znaleziono: " + n + (n === 1 ? " wynik" : (n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 10 || n % 100 >= 20) ? " wyniki" : " wyników")) + " dla „" + wynik.zapytanie + "”.");
  if (wynik.przerwane) czesci.push("Wyniki są niepełne (limit wyników albo czasu).");
  if (Array.isArray(wynik.bledy) && wynik.bledy.length) czesci.push("Nie przeszukano katalogów: " + wynik.bledy.map((b) => b.katalog).join(", ") + ".");
  return czesci.join(" ");
}

export function zbiorUlubionych(ulubione) {
  return new Set((Array.isArray(ulubione) ? ulubione : []).map((u) => u.serwer + "|" + u.sciezka));
}

export function czyUlubiony(zbior, serwer, sciezka) {
  return zbior.has(serwer + "|" + sciezka);
}

/* Adres z `?q=` i `?panel=` wraca do formularza: tekst do 100 znaków i identyfikator katalogu z przeglądu (inny jest ignorowany). */
export function stanZAdresu(parametry, katalogi) {
  const p = parametry || {};
  const tekst = typeof p.q === "string" ? p.q.slice(0, 100) : "";
  const znane = new Set((Array.isArray(katalogi) ? katalogi : []).map((k) => k.id));
  return { tekst, katalog: typeof p.panel === "string" && znane.has(p.panel) ? p.panel : "" };
}
