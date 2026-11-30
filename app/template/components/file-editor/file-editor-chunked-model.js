// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* Edytor plików w trybie porcjowym (pliki większe niż 2 MiB, do 1 GiB): logika bez DOM — okno fragmentu, łaty, podział nowej treści na porcje, przesunięcia,
   zakończenia wierszy i komunikaty. Przeglądarka trzyma jedno okno (do 1 MiB) i listę łat; całego pliku nigdy nie wczytuje. Testy w node. */
export const PROG_TRYBU_PORCJOWEGO_B = 2 * 1024 * 1024;
export const LIMIT_PLIKU_B = 1024 * 1024 * 1024;
export const OKNO_DOMYSLNE_B = 512 * 1024;
export const OKNO_MAKS_B = 1024 * 1024;
export const OKNO_HEX_B = 16 * 1024;
export const PORCJA_MAKS_B = 8 * 1024 * 1024;
export const LAT_MAKS = 200;
export const PAMIEC_LAT_MAKS_B = 64 * 1024 * 1024;

/* ---------- Bajty i porcje ---------- */
export function bajtyUtf8(tekst) {
  const s = String(tekst);
  let n = 0;
  for (let i = 0; i < s.length; i += 1) {
    const c = s.charCodeAt(i);
    if (c < 0x80) n += 1;
    else if (c < 0x800) n += 2;
    else if (c >= 0xd800 && c <= 0xdbff && i + 1 < s.length && (s.charCodeAt(i + 1) & 0xfc00) === 0xdc00) { n += 4; i += 1; } else n += 3;
  }
  return n;
}

/* Podział tekstu na porcje po najwyżej `maksB` bajtów UTF-8, zawsze na granicy znaku (para zastępcza nie jest rozdzielana). */
export function podzielNaPorcje(tekst, maksB) {
  const s = String(tekst);
  const limit = Math.max(4, maksB | 0);
  const wynik = [];
  let poczatek = 0;
  let bajty = 0;
  for (let i = 0; i < s.length; i += 1) {
    const c = s.charCodeAt(i);
    let dlugosc = 3;
    let kroki = 1;
    if (c < 0x80) dlugosc = 1;
    else if (c < 0x800) dlugosc = 2;
    else if (c >= 0xd800 && c <= 0xdbff && i + 1 < s.length && (s.charCodeAt(i + 1) & 0xfc00) === 0xdc00) { dlugosc = 4; kroki = 2; }
    if (bajty + dlugosc > limit) {
      wynik.push(s.slice(poczatek, i));
      poczatek = i;
      bajty = 0;
    }
    bajty += dlugosc;
    i += kroki - 1;
  }
  if (poczatek < s.length) wynik.push(s.slice(poczatek));
  return wynik;
}

/* Indeks znaku (UTF-16), przed którym leży bajt `bajt` fragmentu (najbliższa granica znaku, nie dalej). */
export function indeksZnakuDlaBajtu(tekst, bajt) {
  const s = String(tekst);
  let n = 0;
  let i = 0;
  while (i < s.length) {
    const c = s.charCodeAt(i);
    let dlugosc = 3;
    let kroki = 1;
    if (c < 0x80) dlugosc = 1;
    else if (c < 0x800) dlugosc = 2;
    else if (c >= 0xd800 && c <= 0xdbff && i + 1 < s.length && (s.charCodeAt(i + 1) & 0xfc00) === 0xdc00) { dlugosc = 4; kroki = 2; }
    if (n + dlugosc > bajt) break;
    n += dlugosc;
    i += kroki;
  }
  return i;
}

/* ---------- Zakończenia wierszy ---------- */
/* Pole tekstowe zwraca wiersze rozdzielone samym `\n`; fragment z CRLF albo CR wraca do swoich zakończeń przy tworzeniu łaty. */
export function naLf(tekst) {
  return String(tekst).replace(/\r\n?/g, "\n");
}

export function rozpoznajSeparator(tekst) {
  const s = String(tekst);
  const crlf = (s.match(/\r\n/g) || []).length;
  const cr = (s.match(/\r(?!\n)/g) || []).length;
  const lf = (s.match(/(?<!\r)\n/g) || []).length;
  if ([crlf, cr, lf].filter((n) => n > 0).length > 1) return "mieszane";
  if (crlf > 0) return "crlf";
  return cr > 0 ? "cr" : "lf";
}

export function zLf(tekst, separator) {
  if (separator === "crlf") return String(tekst).replace(/\n/g, "\r\n");
  if (separator === "cr") return String(tekst).replace(/\n/g, "\r");
  return String(tekst);
}

/* Indeks w tekście bez `\r` (jak w polu tekstowym) odpowiadający indeksowi w tekście z serwera. */
export function indeksWTekscieLf(oryginal, indeks) {
  return naLf(String(oryginal).slice(0, indeks)).length;
}

/* ---------- Liczby i adresy w pliku ---------- */
export function liczbaZOdstepami(n) {
  const s = String(Math.trunc(Number(n) || 0));
  return s.replace(/\B(?=(\d{3})+(?!\d))/g, " ");
}

const MNOZNIKI = { k: 1024, kb: 1024, kib: 1024, m: 1024 ** 2, mb: 1024 ** 2, mib: 1024 ** 2, g: 1024 ** 3, gb: 1024 ** 3, gib: 1024 ** 3 };

/* Przesunięcie w bajtach: liczba dziesiętna (spacje dozwolone), szesnastkowa `0x…` albo liczba z przyrostkiem K/M/G (potęgi 1024). */
export function parsujPrzesuniecie(tekst) {
  const s = String(tekst || "").trim().toLowerCase().replace(/\s+/g, "");
  if (!s) return { ok: false, blad: "Wpisz przesunięcie w bajtach." };
  let wartosc;
  if (/^0x[0-9a-f]+$/.test(s)) wartosc = parseInt(s.slice(2), 16);
  else if (/^\d+$/.test(s)) wartosc = Number(s);
  else {
    const m = /^(\d+(?:[.,]\d+)?)(kib|mib|gib|kb|mb|gb|k|m|g)$/.exec(s);
    if (!m) return { ok: false, blad: "Przesunięcie to liczba bajtów, liczba szesnastkowa (0x1F4) albo liczba z przyrostkiem K, M lub G." };
    wartosc = Math.floor(Number(m[1].replace(",", ".")) * MNOZNIKI[m[2]]);
  }
  if (!Number.isSafeInteger(wartosc) || wartosc < 0) return { ok: false, blad: "Przesunięcie jest poza zakresem." };
  return { ok: true, wartosc };
}

export function parsujNumerWiersza(tekst) {
  const s = String(tekst || "").trim().replace(/\s+/g, "");
  if (!/^\d+$/.test(s) || Number(s) < 1 || !Number.isSafeInteger(Number(s))) return { ok: false, blad: "Numer wiersza to liczba całkowita od 1." };
  return { ok: true, wartosc: Number(s) };
}

export function opisZakresu(okno, rozmiar) {
  if (!okno) return "";
  const koniec = okno.przesuniecie + okno.dlugosc;
  const proc = rozmiar > 0 ? " (" + (Math.round((koniec / rozmiar) * 1000) / 10).toString().replace(".", ",") + "%)" : "";
  return "Bajty " + liczbaZOdstepami(okno.przesuniecie) + " – " + liczbaZOdstepami(koniec) + " z " + liczbaZOdstepami(rozmiar) + proc;
}

/* ---------- Okno fragmentu ---------- */
export function noweOkno(odp) {
  const rodzaj = odp.rodzaj === "text" ? "text" : (odp.rodzaj === "binary" ? "binary" : "not-utf8");
  const oryginal = rodzaj === "text" ? String(odp.tresc || "") : "";
  return {
    przesuniecie: odp.przesuniecie, dlugosc: odp.dlugosc, poczatek: !!odp.poczatek, koniec: !!odp.koniec, rodzaj,
    oryginal, bazowa: naLf(oryginal), startowa: naLf(oryginal), separator: rodzaj === "text" ? rozpoznajSeparator(oryginal) : "lf",
    hex: Array.isArray(odp.hex) ? odp.hex : null, wiersz: odp.wiersz_poczatku || null, wiersze: odp.wiersze_w_oknie || 0, zLaty: false,
  };
}

export function oknoZLaty(lata_i, rozmiar) {
  return {
    przesuniecie: lata_i.przesuniecie, dlugosc: lata_i.dlugosc, poczatek: lata_i.przesuniecie === 0, koniec: lata_i.przesuniecie + lata_i.dlugosc >= rozmiar, rodzaj: "text",
    oryginal: lata_i.oryginal, bazowa: lata_i.bazowa, startowa: naLf(lata_i.nowa), separator: lata_i.separator, hex: null, wiersz: lata_i.wiersz || null,
    wiersze: (lata_i.bazowa.match(/\n/g) || []).length, zLaty: true,
  };
}

/* Numer wiersza początku okna pochodny od sąsiedniego okna, gdy oba przylegają do siebie (bez ponownego liczenia na serwerze). */
export function wyprowadzWiersz(poprzednie, nowe) {
  if (!poprzednie || !nowe || !poprzednie.wiersz) return nowe ? nowe.wiersz : null;
  if (nowe.wiersz) return nowe.wiersz;
  if (nowe.przesuniecie === poprzednie.przesuniecie + poprzednie.dlugosc) return poprzednie.wiersz + poprzednie.wiersze;
  if (nowe.przesuniecie + nowe.dlugosc === poprzednie.przesuniecie) return Math.max(1, poprzednie.wiersz - nowe.wiersze);
  return null;
}

/* ---------- Łaty ---------- */
const koniecLaty = (l) => l.przesuniecie + l.dlugosc;

export function pamiecLat(lata) {
  return lata.reduce((suma, l) => suma + bajtyUtf8(l.nowa) + bajtyUtf8(l.oryginal), 0);
}

/* Zmiany okna po edycji: łata na dokładnie wczytanym przedziale; przywrócenie pierwotnej treści usuwa łatę.
   Wynik `{ lata, blad }`: przy przekroczeniu limitów lista zostaje bez zmian, a `blad` mówi dlaczego. */
export function ustawLate(lata, okno, edytowana) {
  if (!okno || okno.rodzaj !== "text") return { lata, blad: null };
  const bez = lata.filter((l) => !(l.przesuniecie === okno.przesuniecie && l.dlugosc === okno.dlugosc));
  if (String(edytowana) === okno.bazowa) return { lata: bez, blad: null };
  const rekord = {
    przesuniecie: okno.przesuniecie, dlugosc: okno.dlugosc, oryginal: okno.oryginal, bazowa: okno.bazowa, separator: okno.separator,
    nowa: zLf(String(edytowana), okno.separator), wiersz: okno.wiersz || null,
  };
  const wynik = bez.concat([rekord]).sort((a, b) => a.przesuniecie - b.przesuniecie || a.dlugosc - b.dlugosc);
  if (wynik.length > LAT_MAKS) return { lata, blad: "Zmieniono za dużo fragmentów naraz (limit " + LAT_MAKS + "). Zapisz zmiany, zanim zmienisz kolejne." };
  if (pamiecLat(wynik) > PAMIEC_LAT_MAKS_B) return { lata, blad: "Zmiany zajmują za dużo pamięci przeglądarki (limit 64 MiB). Zapisz je, zanim zmienisz kolejne fragmenty." };
  return { lata: wynik, blad: null };
}

export function sumaLat(lata) {
  return { liczba: lata.length, bajtyNowe: lata.reduce((s, l) => s + bajtyUtf8(l.nowa), 0), bajtyStare: lata.reduce((s, l) => s + l.dlugosc, 0) };
}

export function opisLatDlaSerwera(lata) {
  return lata.map((l) => ({ przesuniecie: l.przesuniecie, dlugosc_starego: l.dlugosc, dlugosc_nowego: bajtyUtf8(l.nowa) }));
}

/* Porcje do wysłania w kolejności łat: numer porcji rośnie przez wszystkie łaty, `lata` to indeks łaty. Łata bez nowej treści (usunięcie) nie ma porcji. */
export function porcjeDoWyslania(lata, maksB) {
  const wynik = [];
  lata.forEach((l, indeks) => {
    for (const dane of podzielNaPorcje(l.nowa, maksB || PORCJA_MAKS_B)) wynik.push({ numer: wynik.length, lata: indeks, dane, bajty: bajtyUtf8(dane) });
  });
  return wynik;
}

/* Co pokazać po przejściu do `przesuniecie`: łatę, której przedział obejmuje to miejsce, albo odczyt z serwera z granicami wyznaczonymi przez sąsiednie łaty
   (okno nie może nachodzić na łatę). `kierunek`: "przod" (okno zaczyna się przy przesunięciu) albo "tyl" (okno kończy się na przesunięciu). */
export function planOdczytu(lata, przesuniecie, kierunek) {
  const p = Math.max(0, Math.trunc(przesuniecie));
  if (kierunek === "tyl") {
    const zawiera = lata.find((l) => l.przesuniecie < p && p <= koniecLaty(l));
    if (zawiera) return { zLaty: zawiera };
    const poprzednie = lata.filter((l) => koniecLaty(l) <= p && l.przesuniecie < p).map(koniecLaty);
    return { zLaty: null, odMin: poprzednie.length ? Math.max(...poprzednie) : 0, koniecMaks: null };
  }
  const zawiera = lata.find((l) => (l.przesuniecie <= p && p < koniecLaty(l)) || (l.dlugosc === 0 && l.przesuniecie === p));
  if (zawiera) return { zLaty: zawiera };
  const poprzednie = lata.filter((l) => koniecLaty(l) <= p).map(koniecLaty);
  const nastepne = lata.filter((l) => l.przesuniecie > p).map((l) => l.przesuniecie);
  return { zLaty: null, odMin: poprzednie.length ? Math.max(...poprzednie) : 0, koniecMaks: nastepne.length ? Math.min(...nastepne) : null };
}

export function naklada(lata, okno) {
  const koniec = okno.przesuniecie + okno.dlugosc;
  return lata.some((l) => !(l.przesuniecie === okno.przesuniecie && l.dlugosc === okno.dlugosc)
    && (l.dlugosc === 0 ? l.przesuniecie > okno.przesuniecie && l.przesuniecie < koniec : (okno.przesuniecie < koniecLaty(l) && l.przesuniecie < koniec)));
}

export function zadanieOdczytu(plan, przesuniecie, opcje) {
  const o = opcje || {};
  const cialo = { przesuniecie: Math.trunc(przesuniecie), dlugosc: o.dlugosc || OKNO_DOMYSLNE_B };
  if (o.kierunek === "tyl") cialo.kierunek = "tyl";
  if (plan && plan.odMin) cialo.od_min = plan.odMin;
  if (plan && plan.koniecMaks !== null && plan.koniecMaks !== undefined) cialo.koniec_maks = plan.koniecMaks;
  if (o.wyrownaj) cialo.wyrownaj = o.wyrownaj;
  if (o.liczWiersze) cialo.licz_wiersze = true;
  if (o.wersja) cialo.zmieniono_ns = o.wersja;
  return cialo;
}

/* ---------- Podgląd binarny ---------- */
export function wierszeHex(wiersze) {
  return (Array.isArray(wiersze) ? wiersze : []).map((w) => Number(w.przesuniecie).toString(16).padStart(8, "0") + "  " + String(w.hex).padEnd(47, " ") + "  |" + w.ascii + "|");
}

/* ---------- Tryb edycji i komunikaty ---------- */
export function trybEdycji(info, okno) {
  if (info && info.zapis && info.zapis.mozliwy === false) return { tylko: true, powod: info.zapis.powod || "brak-prawa", opis: info.zapis.opis || "Tego pliku nie można zapisać." };
  if (okno && okno.rodzaj === "binary") return { tylko: true, powod: "binary", opis: "Ten fragment zawiera bajty zerowe, więc nie jest tekstem. Pokazuję go jako zapis szesnastkowy, tylko do odczytu." };
  if (okno && okno.rodzaj === "not-utf8") return { tylko: true, powod: "not-utf8", opis: "Ten fragment nie jest poprawnym tekstem UTF-8. Pokazuję go jako zapis szesnastkowy, tylko do odczytu." };
  if (okno && okno.separator === "mieszane") return { tylko: true, powod: "mixed-endings", opis: "Ten fragment ma mieszane zakończenia wierszy (LF i CRLF albo CR), więc można go tylko czytać; pole tekstowe zmieniłoby te zakończenia." };
  return { tylko: false, powod: null, opis: null };
}

const KOMUNIKATY = {
  "plik-zmieniony": "Plik zmienił się na serwerze po otwarciu, więc zapis wstrzymano. Wczytaj plik ponownie; Twoje zmiany z tej strony nie zostaną zapisane.",
  "za-duzy": "Plik albo zmiany przekraczają limit 1 GiB, który edytor może zapisać.",
  "not-utf8": "Zmieniany fragment nie jest tekstem UTF-8, więc nie można go edytować.",
  "hard-links": "Plik ma kilka twardych dowiązań, więc nie da się go zapisać atomowo.",
  "file-critical": "Plik wpływa na działanie serwera. Plików krytycznych nie edytuje się w trybie dużych plików.",
  "chunk-out-of-order": "Porcje zmian doszły w złej kolejności. Zapisz jeszcze raz.",
  "chunk-too-large": "Porcja zmian przekracza zadeklarowaną długość. Zapisz jeszcze raz.",
  "upload-incomplete": "Nie wszystkie zmiany dotarły na serwer usługi. Zapisz jeszcze raz.",
  "session-limit": "Trwa już kilka zapisów dużych plików. Poczekaj chwilę i spróbuj ponownie.",
  "session-busy": "Zapis tego pliku jest już w toku.",
  "token-niewazny": "Sesja zapisu wygasła albo treść się zmieniła. Zapisz jeszcze raz.",
  "brak-miejsca": "Na serwerze nie ma dość wolnego miejsca na zapis.",
  "limit-czasu": "Operacja trwała zbyt długo. Przejdź do fragmentu przez przesunięcie.",
  "bez-kosza": "Poprzedniej wersji nie da się odłożyć do kosza na tym serwerze, więc zapis wstrzymano.",
  "kosz-tylko-odczyt": "Kosz jest tylko do odczytu. Przywróć wpis, żeby go zmienić.",
};

export function komunikatBledu(kod, domyslny) {
  return KOMUNIKATY[kod] || domyslny || "Operacja na dużym pliku się nie powiodła.";
}

/* Wiersz o numerze 1 jest początkiem pliku; dla większych numerów strona pyta serwer. */
export function czyTrybPorcjowy(kodBledu) {
  return kodBledu === "za-duzy";
}
