// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* Edytor plików: logika bez DOM (karty otwartych plików, podsumowanie podglądu zapisu, tryb tylko do odczytu, komunikaty); testy w node. */
export const MAKS_KART = 12;
export const PREFIKS_KART = "danaco-edytor-karty|";
const SEPARATORY_PLIKU = ["\r\n", "\r"];

export function nazwaPlikuEdytora(sciezka) {
  const s = String(sciezka || "");
  return s.slice(s.lastIndexOf("/") + 1) || s;
}

export function katalogPlikuEdytora(sciezka) {
  const s = String(sciezka || "");
  const i = s.lastIndexOf("/");
  return i <= 0 ? "/" : s.slice(0, i);
}

/* Identyfikator karty w adresie (`?karta=`): nazwa pliku małymi literami i skrót ścieżki, tylko [a-z0-9-], najwyżej 40 znaków. */
export function idKarty(sciezka) {
  const s = String(sciezka || "");
  let skrot = 5381;
  for (let i = 0; i < s.length; i += 1) skrot = ((skrot * 33) ^ s.charCodeAt(i)) >>> 0;
  const koncowka = skrot.toString(36);
  const nazwa = nazwaPlikuEdytora(s).toLowerCase().normalize("NFD").replace(/[^\x00-\x7f]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
  const baza = (nazwa || "plik").slice(0, 40 - koncowka.length - 1).replace(/-+$/, "");
  return (baza || "plik") + "-" + koncowka;
}

export function dodajKarte(karty, sciezka, aktywna) {
  const lista = Array.isArray(karty) ? karty.filter((k) => k && typeof k.sciezka === "string") : [];
  if (lista.some((k) => k.sciezka === sciezka)) return lista;
  lista.push({ sciezka });
  while (lista.length > MAKS_KART) {
    const i = lista.findIndex((k) => k.sciezka !== (aktywna || sciezka));
    lista.splice(i < 0 ? 0 : i, 1);
  }
  return lista;
}

export function usunKarte(karty, sciezka) {
  return (Array.isArray(karty) ? karty : []).filter((k) => k.sciezka !== sciezka);
}

/* Karta, na którą przechodzi się po zamknięciu aktywnej: następna, a bez niej poprzednia; null, gdy to była ostatnia. */
export function kartaPoZamknieciu(karty, zamykana) {
  const lista = Array.isArray(karty) ? karty : [];
  const i = lista.findIndex((k) => k.sciezka === zamykana);
  if (i < 0) return null;
  const sasiad = lista[i + 1] || lista[i - 1];
  return sasiad ? sasiad.sciezka : null;
}

export function wczytajKarty(magazyn, serwer) {
  try {
    const lista = JSON.parse(magazyn.getItem(PREFIKS_KART + serwer) || "[]");
    return Array.isArray(lista) ? lista.filter((k) => k && typeof k.sciezka === "string" && k.sciezka.startsWith("/")).slice(0, MAKS_KART) : [];
  } catch (_) {
    return [];
  }
}

export function zapiszKarty(magazyn, serwer, karty) {
  try {
    magazyn.setItem(PREFIKS_KART + serwer, JSON.stringify(karty.map((k) => ({ sciezka: k.sciezka }))));
  } catch (_) { /* pamięć karty jest tylko wygodą */ }
}

/* Zakończenia wierszy pliku (`\r\n`, `\r`) wracają do tekstu, który edytor kodu trzyma z samymi `\n`. */
export function naSeparatorPliku(tresc, separator) {
  return SEPARATORY_PLIKU.includes(separator) ? String(tresc).replace(/\r\n?|\n/g, separator) : String(tresc);
}

export function skrotSumy(suma) {
  return typeof suma === "string" && /^[0-9a-f]{64}$/.test(suma) ? suma.slice(0, 12) : null;
}

/* Rodzaj formatowania, jaki zna usługa (po rozszerzeniu pliku): json albo yaml. */
export function rodzajFormatowania(sciezka) {
  const m = /\.([A-Za-z0-9]+)$/.exec(nazwaPlikuEdytora(sciezka));
  const rozszerzenie = m ? m[1].toLowerCase() : "";
  if (rozszerzenie === "json") return "json";
  return rozszerzenie === "yml" || rozszerzenie === "yaml" ? "yaml" : null;
}

/* Tryb tylko do odczytu: kosz i kopia (jak dotąd) albo odmowa zapisu zgłoszona przez serwer z powodem. */
export function trybOdczytu(dane, stanPliku) {
  if (dane && dane.kosz) return { tylko: true, powod: "kosz", opis: "To kosz, tylko do odczytu. Żeby zmienić plik, najpierw przywróć go." };
  if (dane && dane.kopia) return { tylko: true, powod: "kopia", opis: null };
  if (stanPliku && stanPliku.zapis && stanPliku.zapis.mozliwy === false) {
    return { tylko: true, powod: stanPliku.zapis.powod || "brak-prawa", opis: stanPliku.zapis.opis || "Tego pliku nie można zapisać." };
  }
  return { tylko: false, powod: null, opis: null };
}

/* Liczby z podglądu zapisu do jednego zdania nad różnicami. */
export function podsumowaniePodgladu(p) {
  const r = (p && p.roznice) || {};
  const dodane = r.dodane || 0;
  const usuniete = r.usuniete || 0;
  const rozmiary = p && p.rozmiar_przed !== null && p.rozmiar_przed !== undefined ? p.rozmiar_przed + " → " + p.rozmiar_po + " B" : (p && p.rozmiar_po !== undefined ? p.rozmiar_po + " B" : "");
  return { dodane, usuniete, rozmiary, bezZmian: !!r.bez_zmian, nowy: !!p && p.istnieje === false };
}

/* Czy zapis wymaga osobnej zgody na brak kopii poprzedniej wersji (serwer bez kosza dla tego pliku). */
export function wymagaZgodyBezKopii(p) {
  return !!p && p.istnieje === true && p.kopia_mozliwa === false;
}

export function wymagaHasla(p) {
  return !!p && p.wymaga_hasla === true;
}

export function ryzykoPodgladu(p) {
  return p && p.ryzyko === "wysokie" ? "wysokie" : "niskie";
}

const KOMUNIKATY_ZAPISU = {
  "plik-zmieniony": "Plik zmienił się na serwerze po otwarciu, więc zapis wstrzymano. Twoje zmiany są nadal w edytorze.",
  "za-duzy": "Tekst przekracza limit edycji na stronie (2 MiB). Zapisz kopię na komputerze albo skróć treść.",
  "token-niewazny": "Podgląd zapisu wygasł albo treść się zmieniła. Sprawdź zmiany jeszcze raz.",
  "bez-kosza": "Poprzedniej wersji nie da się odłożyć do kosza na tym serwerze, więc zapis wstrzymano.",
  "kosz-tylko-odczyt": "Kosz jest tylko do odczytu. Przywróć wpis, żeby go zmienić.",
};

export function komunikatZapisu(kod, domyslny) {
  return KOMUNIKATY_ZAPISU[kod] || domyslny || "Nie udało się zapisać pliku.";
}

/* Kody, po których okno zapisu zostaje otwarte i prosi o poprawkę (hasło), zamiast kończyć się błędem. */
export function bladHasla(kod) {
  return kod === "zle-haslo" || kod === "haslo-wymagane" || kod === "haslo-zablokowane" || kod === "haslo-nieustawione";
}

export function opisFormatowania(wynik) {
  if (!wynik) return null;
  if (wynik.blad) {
    const miejsce = wynik.blad.wiersz ? " (wiersz " + wynik.blad.wiersz + (wynik.blad.kolumna ? ", kolumna " + wynik.blad.kolumna : "") + ")" : "";
    return { ok: false, tekst: "Nie można sformatować: " + (wynik.blad.komunikat || "błąd składni") + miejsce + ".", wiersz: wynik.blad.wiersz || null };
  }
  if (!wynik.rodzaj) return { ok: false, tekst: "Formatowanie działa dla plików JSON i YAML.", wiersz: null };
  if (!wynik.zmieniono) return { ok: true, tekst: "Plik jest już sformatowany, składnia jest poprawna.", wiersz: null };
  return { ok: true, tekst: "Sformatowano (" + String(wynik.rodzaj).toUpperCase() + "). Zmianę można cofnąć (Ctrl+Z); zapis pokaże różnice.", wiersz: null };
}

/* Dane okna konfliktu: plik zmienił się na dysku w trakcie edycji. */
export function opisZmianyNaDysku(stan, maZmianyLokalne) {
  if (!stan) return null;
  if (stan.istnieje === false) return { rodzaj: "usuniety", tekst: "Plik został usunięty z serwera podczas edycji. Zapis utworzy go od nowa." };
  return {
    rodzaj: "zmieniony",
    tekst: maZmianyLokalne ? "Plik zmienił się na serwerze podczas edycji, a Ty masz niezapisane zmiany. Zapis pokaże różnice względem wersji z serwera."
      : "Plik zmienił się na serwerze podczas edycji. Możesz wczytać nową wersję.",
  };
}
