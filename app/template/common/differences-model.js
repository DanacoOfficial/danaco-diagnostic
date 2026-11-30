// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* Różnice tekstu: logika bez DOM, testy w node. */
const BLOK_ROZNIC = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/;

/* Typ wiersza t: „=” bez zmiany, „+” dodany, „-” usunięty, „~” ukryte wiersze bez zmian, „@” nagłówek bloku. Brak końcowego znaku nowego wiersza: pole bez_konca_wiersza. */
export function wierszeRoznic(linie) {
  const wiersze = [];
  let s = 0;
  let n = 0;
  let wBloku = false;
  for (const w of linie) {
    const blok = BLOK_ROZNIC.exec(w);
    if (blok) {
      s = Number(blok[1]);
      n = Number(blok[2]);
      wBloku = true;
      wiersze.push({ t: "@", x: w });
    } else if (!wBloku) {
      continue;
    } else if (w.startsWith("+")) {
      wiersze.push({ t: "+", n, x: w.slice(1) });
      n += 1;
    } else if (w.startsWith("-")) {
      wiersze.push({ t: "-", s, x: w.slice(1) });
      s += 1;
    } else if (w.startsWith(" ")) {
      wiersze.push({ t: "=", s, n, x: w.slice(1) });
      s += 1;
      n += 1;
    } else if (w.startsWith("\\") && wiersze.length) {
      wiersze[wiersze.length - 1].bez_konca_wiersza = true;
    }
  }
  return wiersze;
}

/* Łatka z kilkoma plikami (`git show`): po jednym wpisie na plik. */
export function rozbierzRozniceZunifikowane(tekst) {
  const pliki = [];
  let biezacy = null;
  for (const w of String(tekst || "").split("\n")) {
    const naglowek = /^diff --git a\/(\S+) b\/\S+/.exec(w);
    if (naglowek) {
      biezacy = { plik: naglowek[1], linie: [] };
      pliki.push(biezacy);
    } else if (biezacy) {
      biezacy.linie.push(w);
    }
  }
  return pliki.map((p) => ({ plik: p.plik, wiersze: wierszeRoznic(p.linie) }));
}

/* `roznice_zlozone`: różnice osobno dla każdego pliku. */
export function plikiRoznicZlozonych(lista) {
  return (Array.isArray(lista) ? lista : []).map((p) => ({
    plik: p.plik, rodzaj: p.rodzaj, przyciete: !!p.przyciete, wiersze: wierszeRoznic(String(p.roznice || "").split("\n")),
  }));
}

/* Indeksy pierwszych wierszy kolejnych serii zmian: cel przycisków „Poprzednia zmiana” i „Następna zmiana”. */
export function poczatkiZmian(wiersze) {
  const wynik = [];
  let wZmianie = false;
  wiersze.forEach((w, i) => {
    const zmiana = w.t === "+" || w.t === "-";
    if (zmiana && !wZmianie) wynik.push(i);
    wZmianie = zmiana;
  });
  return wynik;
}

export function podsumowanieRoznic(wiersze) {
  let dodane = 0;
  let usuniete = 0;
  for (const w of wiersze) {
    if (w.t === "+") dodane += 1;
    else if (w.t === "-") usuniete += 1;
  }
  return { dodane, usuniete, zmian: poczatkiZmian(wiersze).length };
}

export function opisWiersza(w) {
  if (w.t === "+") return "dodany wiersz";
  if (w.t === "-") return "usunięty wiersz";
  return "";
}
