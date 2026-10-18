/* ---------- Repozytorium konfiguracji: model widoków (czysta logika bez DOM; testy w node) ---------- */
export const KARTY_PLIKU = ["tresc", "roznice", "historia", "edycja"];

export const OPISY_KART_PLIKU = {
  tresc: { tekst: "Treść", opis: "Cały plik w wybranej wersji." },
  roznice: { tekst: "Różnice", opis: "Dodane wiersze na zielono, usunięte na czerwono." },
  historia: { tekst: "Historia", opis: "Kto, kiedy i dlaczego zmieniał ten plik." },
  edycja: { tekst: "Edycja", opis: "Zmiana pliku z zatwierdzeniem w historii." },
};

const MAKS_DLUGOSC_SCIEZKI_PLIKU = 4096;

/* Ścieżka pliku w repozytorium jest względna, bez „.” i „..”, bez pustych członów i znaków sterujących. */
export function sciezkaWzgledna(s) {
  if (typeof s !== "string" || !s || s.length > MAKS_DLUGOSC_SCIEZKI_PLIKU || s.startsWith("/") || /[\u0000-\u001f\u007f]/.test(s)) return false;
  return s.split("/").every((czlon) => czlon !== "" && czlon !== "." && czlon !== "..");
}

export function rozbierzTraseKonfiguracji(cz, serwer, brak) {
  if (cz.length === 3) return { widok: "konfiguracja", serwer, sciezka: null, klucz: "konfiguracja|" + serwer };
  if (cz.length === 4 && sciezkaWzgledna(cz[3])) return { widok: "konfiguracja", serwer, sciezka: cz[3], klucz: "konfiguracja|" + serwer + "|" + cz[3] };
  return Object.assign(brak, { serwer });
}

export function nazwaPliku(sciezka) {
  const i = sciezka.lastIndexOf("/");
  return i < 0 ? sciezka : sciezka.slice(i + 1);
}

/* Drzewo plików z listy ścieżek; kolejność dzieci (katalogi przed plikami, alfabetycznie po polsku) ustala `dzieciPosortowane`. */
export function budujDrzewo(sciezki) {
  const korzen = { nazwa: "", sciezka: "", katalog: true, dzieci: new Map() };
  for (const s of sciezki) {
    let wezel = korzen;
    const czlony = s.split("/");
    czlony.forEach((czlon, i) => {
      const sciezka = czlony.slice(0, i + 1).join("/");
      const plik = i === czlony.length - 1;
      if (!wezel.dzieci.has(czlon)) wezel.dzieci.set(czlon, { nazwa: czlon, sciezka, katalog: !plik, dzieci: new Map() });
      wezel = wezel.dzieci.get(czlon);
    });
  }
  return korzen;
}

export function dzieciPosortowane(wezel) {
  return [...wezel.dzieci.values()].sort((a, b) => (a.katalog === b.katalog ? a.nazwa.localeCompare(b.nazwa, "pl") : (a.katalog ? -1 : 1)));
}

export function liczbaPlikow(wezel) {
  let n = 0;
  for (const d of wezel.dzieci.values()) n += d.katalog ? liczbaPlikow(d) : 1;
  return n;
}

/* Katalogi nadrzędne pliku: tyle trzeba rozwinąć, żeby wskazany plik był widoczny. */
export function przodkowie(sciezka) {
  const czlony = String(sciezka || "").split("/");
  return czlony.slice(0, -1).map((_, i) => czlony.slice(0, i + 1).join("/"));
}

export const MAKS_WYNIKOW_SZUKANIA = 200;

export function szukajSciezek(sciezki, wzor) {
  const w = String(wzor || "").trim().toLowerCase();
  if (!w) return { wyniki: [], razem: 0 };
  const pasujace = sciezki.filter((s) => s.toLowerCase().includes(w));
  return { wyniki: pasujace.slice(0, MAKS_WYNIKOW_SZUKANIA), razem: pasujace.length };
}

// Słowniki opisów są prywatne: komponenty korzystają z funkcji `opis…` niżej.
const RODZAJE_ZMIAN = {
  zmieniony: { tekst: "Zmieniony", poziom: "info" }, dodany: { tekst: "Dodany", poziom: "ok" }, usuniety: { tekst: "Usunięty", poziom: "krytyczne" },
  nieskladowany: { tekst: "Nowy, nieśledzony", poziom: "uwaga" }, konflikt: { tekst: "Konflikt", poziom: "krytyczne" }, przeniesiony: { tekst: "Przeniesiony", poziom: "info" },
};

export function opisRodzajuZmiany(rodzaj) {
  return RODZAJE_ZMIAN[rodzaj] || { tekst: String(rodzaj || "Zmiana"), poziom: "neutralna" };
}

const RYZYKA_ZAPISU = {
  "na-zywo": { tekst: "Zmienia system od razu", poziom: "krytyczne" }, krytyczny: { tekst: "Plik krytyczny", poziom: "krytyczne" },
  sekret: { tekst: "Wygląda na sekret", poziom: "krytyczne" }, niezatwierdzone: { tekst: "Niezatwierdzone zmiany w pliku", poziom: "uwaga" },
  "kontrola-pominieta": { tekst: "Zapis mimo błędu składni", poziom: "krytyczne" },
};

export function opisRyzyka(rodzaj) {
  return RYZYKA_ZAPISU[rodzaj] || { tekst: String(rodzaj || "Ryzyko"), poziom: "uwaga" };
}

export function wymagaPotwierdzenia(ryzyka) {
  return (Array.isArray(ryzyka) ? ryzyka : []).some((r) => r && r.wymaga_potwierdzenia === true);
}

const ZMIANY_HISTORII = {
  dodany: { tekst: "Dodany", poziom: "ok" }, zmieniony: { tekst: "Zmieniony", poziom: "info" }, usuniety: { tekst: "Usunięty", poziom: "krytyczne" }, przeniesiony: { tekst: "Przeniesiony", poziom: "info" },
};

export function opisZmianyHistorii(zmiana) {
  return ZMIANY_HISTORII[zmiana] || { tekst: String(zmiana || "Zmiana"), poziom: "neutralna" };
}

export function proponowanyKomunikat(sciezka) {
  return "Zmiana pliku " + nazwaPliku(sciezka);
}

/* Podsumowanie stanu repozytorium dla nagłówka: czy można bezpiecznie zapisywać i czy repozytorium jest zgodne z repozytorium na GitHubie (według ostatniego pobrania). */
export function podsumujStan(stan) {
  const uwagi = [];
  if (stan.operacja_w_toku) uwagi.push({ poziom: "krytyczne", tekst: "W repozytorium trwa operacja „" + stan.operacja_w_toku + "”: zapis i cofanie są zablokowane." });
  if (stan.galaz === null || stan.galaz === undefined || stan.galaz === "") uwagi.push({ poziom: "krytyczne", tekst: "Repozytorium nie stoi na żadnej gałęzi: zapis i cofanie są zablokowane." });
  if (!stan.czysto) uwagi.push({ poziom: "uwaga", tekst: "W katalogu roboczym są niezatwierdzone zmiany (" + (stan.liczba_zmian || 0) + (stan.zmiany_obcieto ? "+" : "") + ")." });
  if (stan.przed_origin > 0) uwagi.push({ poziom: "info", tekst: stan.przed_origin + " zatwierdzeń czeka na wysłanie do GitHuba." });
  if (stan.za_origin > 0) uwagi.push({ poziom: "info", tekst: "W repozytorium na GitHubie jest " + stan.za_origin + " zatwierdzeń, których ten serwer jeszcze nie pobrał." });
  return uwagi;
}

export function wynikPolecenia(wynik) {
  if (!wynik) return { poziom: "neutralna", tekst: "Brak wyniku" };
  if (wynik.przekroczono_czas) return { poziom: "krytyczne", tekst: "Przekroczono limit czasu" };
  return wynik.ok ? { poziom: "ok", tekst: "Zakończone powodzeniem" } : { poziom: "krytyczne", tekst: "Zakończone błędem" + (Number.isFinite(wynik.kod) ? " (kod " + wynik.kod + ")" : "") };
}

/* Czy zawartość pliku zmieniła się względem odczytu (bez ukrytych różnic w znakach końca wiersza). */
export function czyZmieniona(poczatkowa, biezaca) {
  return String(poczatkowa || "").replace(/\r\n/g, "\n") !== String(biezaca || "").replace(/\r\n/g, "\n");
}
