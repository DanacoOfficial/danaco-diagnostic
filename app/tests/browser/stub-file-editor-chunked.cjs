// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Edytor plików w trybie porcjowym w serwerze próbnym API: trasy /api/file-editor/chunked/* (open, read, search, line, begin, chunk, prepare, save, cancel) na plikach
// trzymanych w pamięci — tekst 50 MB (`/srv/duze/duzy.log`), chroniony hasłem tekst 6 MB (`/etc/duzy-chroniony.log`) i plik binarny 3 MB (`/srv/duze/duzy.bin`).
// Wiersz pliku tekstowego ma stałą budowę (`wiersz 00000001 zażółć gęślą jaźń`), więc test łatwo sprawdza przesunięcia. Zachowanie odpowiada zapleczu: okno wyrównane do
// granic znaków i wierszy, wersja pliku, łaty składane strumieniowo z porcji, sumy SHA-256 przed i po, konflikt wersji (409), hasło dla plików chronionych.
// Warianty (POST /_ustaw): scenariusz.edytor_sprawdzanie_s (odstęp sprawdzania zmiany pliku). Licznik: licznik.edytorDuzy ({ open, read, search, line, begin, chunk,
// prepare, save, cancel, porcje: [rozmiary porcji w bajtach], zapisy: [...] }).
const crypto = require("crypto");

const HASLO = "haslo-testowe-1234";
const SCIEZKA = "/srv/duze/duzy.log";
const SCIEZKA_CHRONIONA = "/etc/duzy-chroniony.log";
const SCIEZKA_BINARNA = "/srv/duze/duzy.bin";
const LIMIT_B = 1024 * 1024 * 1024;
const PORCJA_MAKS_B = 8 * 1024 * 1024;
const sha = (bufor) => crypto.createHash("sha256").update(bufor).digest("hex");

function zbudujTekst(bajtow) {
  const czesci = [];
  let razem = 0;
  for (let i = 1; razem < bajtow; i += 1) {
    const w = Buffer.from("wiersz " + String(i).padStart(8, "0") + " zażółć gęślą jaźń\n", "utf8");
    czesci.push(w);
    razem += w.length;
  }
  return Buffer.concat(czesci);
}

const wzorce = { [SCIEZKA]: () => zbudujTekst(50 * 1024 * 1024), [SCIEZKA_CHRONIONA]: () => zbudujTekst(6 * 1024 * 1024),
  [SCIEZKA_BINARNA]: () => Buffer.from(Array.from({ length: 3 * 1024 * 1024 }, (_, i) => i % 251)) };
const bazowe = new Map();
let pliki = new Map();
let sesje = new Map();
let numerSesji = 0;

function bazowy(s) {
  if (!bazowe.has(s)) bazowe.set(s, wzorce[s]());
  return bazowe.get(s);
}

function plik(s) {
  if (!wzorce[s]) return null;
  if (!pliki.has(s)) pliki.set(s, { buf: bazowy(s), wersja: 1 });
  return pliki.get(s);
}

function zeruj() {
  pliki = new Map();
  sesje = new Map();
}

const ma = (s) => !!wzorce[s];
const ochrona = (s) => (s.startsWith("/etc/") ? "etc" : null);
const nazwa = (s) => s.slice(s.lastIndexOf("/") + 1);
const kont = (b) => (b & 0xc0) === 0x80;

function rodzajPliku(buf) {
  return buf.indexOf(0) >= 0 && buf.indexOf(0) < 65536 ? "binary" : "text";
}

function stanPliku(s, f) {
  return {
    sciezka: s, istnieje: true, zmieniono_ns: String(f.wersja), rozmiar: f.buf.length, rodzaj: rodzajPliku(f.buf), zapis: { mozliwy: true, powod: null, opis: null }, ochrona: ochrona(s),
    kopia_mozliwa: true, krytyczny: null, limit_b: LIMIT_B, okno_domyslne_b: 512 * 1024, okno_maks_b: 1024 * 1024,
  };
}

// Okno jak na zapleczu: początek cofnięty do początku wiersza (albo przesunięty do granicy znaku), koniec do granicy znaku i końca wiersza.
function okno(f, body) {
  const buf = f.buf;
  const rozmiar = buf.length;
  const dlugosc = body.dlugosc || 512 * 1024;
  let p = Math.min(Math.max(0, body.przesuniecie | 0), rozmiar);
  let start;
  let koniec;
  if (body.kierunek === "tyl") {
    koniec = p;
    for (let i = 0; i < 3 && koniec > 0 && koniec < rozmiar && kont(buf[koniec]); i += 1) koniec -= 1;
    const dol = Math.min(body.od_min || 0, koniec);
    start = Math.max(dol, koniec - dlugosc);
    if (start > dol) {
      while (start < rozmiar && kont(buf[start])) start += 1;
      const nl = buf.indexOf(10, start);
      if (nl >= 0 && nl < koniec && koniec - (nl + 1) >= dlugosc / 4) start = nl + 1;
    }
  } else {
    start = p;
    if ((body.wyrownaj || "wiersz") === "wiersz" && p > 0 && p < rozmiar) {
      const poprzedni = buf.lastIndexOf(10, p - 1);
      start = poprzedni >= 0 && p - poprzedni <= 64 * 1024 ? poprzedni + 1 : p;
      if (start === p && buf[p - 1] !== 10) while (start < rozmiar && kont(buf[start])) start += 1;
    } else {
      while (start < rozmiar && kont(buf[start])) start += 1;
    }
    if (body.od_min && start < body.od_min) start = Math.min(body.od_min, rozmiar);
    const twardy = body.koniec_maks === undefined || body.koniec_maks === null ? rozmiar : Math.min(rozmiar, body.koniec_maks);
    koniec = Math.max(start, Math.min(twardy, start + dlugosc));
    for (let i = 0; i < 3 && koniec > start && koniec < buf.length && kont(buf[koniec]); i += 1) koniec -= 1;
    if (koniec < twardy && koniec > start && buf[koniec - 1] !== 10) {
      const nl = buf.lastIndexOf(10, koniec - 1);
      if (nl >= start && nl + 1 - start >= dlugosc / 4) koniec = nl + 1;
    }
  }
  const dane = buf.subarray(start, koniec);
  const binarne = dane.indexOf(0) >= 0;
  const wynik = { ok: true, sciezka: body.sciezka, rozmiar, zmieniono_ns: String(f.wersja), przesuniecie: start, dlugosc: koniec - start, poczatek: start === 0, koniec: koniec >= rozmiar,
    rodzaj: binarne ? "binary" : "text", tresc: null, hex: null, wiersze_w_oknie: 0, wiersz_poczatku: null };
  if (binarne) {
    const pokaz = body.kierunek === "tyl" ? dane.subarray(Math.max(0, dane.length - 16384)) : dane.subarray(0, 16384);
    const od = body.kierunek === "tyl" ? koniec - pokaz.length : start;
    wynik.przesuniecie = od;
    wynik.dlugosc = pokaz.length;
    wynik.hex = [];
    for (let i = 0; i < pokaz.length; i += 16) {
      const c = pokaz.subarray(i, i + 16);
      wynik.hex.push({ przesuniecie: od + i, hex: Array.from(c).map((b) => b.toString(16).padStart(2, "0")).join(" "), ascii: Array.from(c).map((b) => (b >= 32 && b < 127 ? String.fromCharCode(b) : ".")).join("") });
    }
  } else {
    wynik.tresc = dane.toString("utf8");
    wynik.wiersze_w_oknie = (wynik.tresc.match(/\n/g) || []).length;
  }
  if (body.licz_wiersze === true) {
    let n = 0;
    for (let i = buf.indexOf(10); i >= 0 && i < start; i = buf.indexOf(10, i + 1)) n += 1;
    wynik.wiersz_poczatku = n + 1;
  }
  return wynik;
}

function szukaj(f, body) {
  const wzor = String(body.wzor || "");
  const ascii = /^[\x20-\x7e]*$/.test(wzor);
  const bufor = body.wielkosc_liter === true || !ascii ? f.buf : (f.male = f.male && f.maleWersja === f.wersja ? f.male : Buffer.from(f.buf.map((b) => (b >= 65 && b <= 90 ? b + 32 : b))));
  f.maleWersja = f.wersja;
  const igla = Buffer.from(body.wielkosc_liter === true || !ascii ? wzor : wzor.toLowerCase(), "utf8");
  const od = Math.min(Math.max(0, body.od | 0), f.buf.length);
  const i = body.kierunek === "tyl" ? bufor.lastIndexOf(igla, Math.max(0, od - 1)) : bufor.indexOf(igla, od);
  const odpowiedz = { ok: true, sciezka: body.sciezka, rozmiar: f.buf.length, zmieniono_ns: String(f.wersja), znaleziono: i >= 0 && (body.kierunek !== "tyl" || i < od), przesuniecie: null, dlugosc_b: null, przerwane: false, nastepne_od: null };
  if (odpowiedz.znaleziono) Object.assign(odpowiedz, { przesuniecie: i, dlugosc_b: igla.length });
  return odpowiedz;
}

function wiersz(f, body) {
  const numer = body.numer | 0;
  const wynik = { ok: true, sciezka: body.sciezka, rozmiar: f.buf.length, zmieniono_ns: String(f.wersja), numer, znaleziono: false, przesuniecie: null, razem_wierszy: null };
  if (numer === 1) return Object.assign(wynik, { znaleziono: true, przesuniecie: 0 });
  let n = 0;
  let i = -1;
  while (n < numer - 1) {
    i = f.buf.indexOf(10, i + 1);
    if (i < 0) break;
    n += 1;
  }
  if (i >= 0 && i + 1 < f.buf.length) return Object.assign(wynik, { znaleziono: true, przesuniecie: i + 1 });
  let razem = 0;
  for (let j = f.buf.indexOf(10); j >= 0; j = f.buf.indexOf(10, j + 1)) razem += 1;
  return Object.assign(wynik, { razem_wierszy: razem + (f.buf[f.buf.length - 1] === 10 ? 0 : 1) });
}

function zloz(f, lata, dane) {
  const czesci = [];
  const podglady = [];
  let poz = 0;
  let czytane = 0;
  const roznice = require("./stub-file-editor.cjs").roznice;
  lata.forEach((l, indeks) => {
    czesci.push(f.buf.subarray(poz, l.przesuniecie));
    const nowe = dane.subarray(czytane, czytane + l.dlugosc_nowego);
    czytane += l.dlugosc_nowego;
    const stare = f.buf.subarray(l.przesuniecie, l.przesuniecie + l.dlugosc_starego);
    czesci.push(nowe);
    podglady.push({ indeks, przesuniecie: l.przesuniecie, dlugosc_starego: l.dlugosc_starego, dlugosc_nowego: l.dlugosc_nowego, zmieniona: !stare.equals(nowe),
      roznice: stare.length + nowe.length <= 4 * 1024 * 1024 ? roznice(stare.toString("utf8"), nowe.toString("utf8")) : null });
    poz = l.przesuniecie + l.dlugosc_starego;
  });
  czesci.push(f.buf.subarray(poz));
  return { wynik: Buffer.concat(czesci), podglady };
}

function bladSesji(odpowiedz, zadanie, wynik, kod, komunikat, status) {
  return odpowiedz(zadanie, wynik, status || 409, { ok: false, kod, komunikat }) || true;
}

function obsluz(zadanie, wynik, adres, cialo, tresc, pomocnicy) {
  const { odpowiedz, licznik, scenariusz } = pomocnicy;
  licznik.edytorDuzy = licznik.edytorDuzy || { open: 0, read: 0, search: 0, line: 0, begin: 0, chunk: 0, prepare: 0, save: 0, cancel: 0, porcje: [], zapisy: [] };
  const l = licznik.edytorDuzy;
  const trasa = adres.slice("/api/file-editor/chunked/".length);
  const zapytanie = new URLSearchParams((zadanie.url.split("?")[1]) || "");
  if (trasa === "chunk") {
    l.chunk += 1;
    const sesja = sesje.get(zapytanie.get("sesja"));
    if (!sesja) return bladSesji(odpowiedz, zadanie, wynik, "token-niewazny", "Sesja zapisu wygasła albo nie istnieje. Zapisz jeszcze raz.", 403);
    if (!/^application\/octet-stream/.test(zadanie.headers["content-type"] || "")) return bladSesji(odpowiedz, zadanie, wynik, "zle-zadanie", "Porcja musi mieć typ application/octet-stream.", 400);
    const dane = Buffer.from(tresc, "utf8");
    if (dane.length > PORCJA_MAKS_B) return bladSesji(odpowiedz, zadanie, wynik, "za-duzy", "Porcja jest za duża (limit 8 MiB).", 413);
    if (Number(zapytanie.get("numer")) !== sesja.nastepny) return bladSesji(odpowiedz, zadanie, wynik, "chunk-out-of-order", "Oczekiwano innej porcji.");
    sesja.porcje.push(dane);
    sesja.przyjeto += dane.length;
    sesja.nastepny += 1;
    l.porcje.push(dane.length);
    return odpowiedz(zadanie, wynik, 200, { ok: true, numer: sesja.nastepny - 1, przyjeto_b: sesja.przyjeto, pozostalo_b: sesja.razem - sesja.przyjeto, kompletne: sesja.przyjeto === sesja.razem }) || true;
  }
  const s = cialo && cialo.sciezka;
  const f = s ? plik(s) : null;
  if (["open", "read", "search", "line", "begin"].includes(trasa) && !f) return odpowiedz(zadanie, wynik, 404, { ok: false, kod: "nie-ma", komunikat: "Nie ma " + s + "." }) || true;
  if (trasa === "open") {
    l.open += 1;
    return odpowiedz(zadanie, wynik, 200, Object.assign({ ok: true }, stanPliku(s, f), { wymaga_hasla: ochrona(s) !== null, sprawdzanie_s: scenariusz.edytor_sprawdzanie_s || 15, porcja_maks_b: PORCJA_MAKS_B, lat_maks: 200 })) || true;
  }
  if (["read", "search", "line"].includes(trasa) && cialo.zmieniono_ns !== undefined && cialo.zmieniono_ns !== String(f.wersja)) {
    return bladSesji(odpowiedz, zadanie, wynik, "plik-zmieniony", "Plik zmienił się na serwerze po otwarciu. Otwórz go ponownie.");
  }
  if (trasa === "read") { l.read += 1; return odpowiedz(zadanie, wynik, 200, okno(f, cialo)) || true; }
  if (trasa === "search") { l.search += 1; return odpowiedz(zadanie, wynik, 200, szukaj(f, cialo)) || true; }
  if (trasa === "line") { l.line += 1; return odpowiedz(zadanie, wynik, 200, wiersz(f, cialo)) || true; }
  if (trasa === "begin") {
    l.begin += 1;
    if (cialo.zmieniono_ns !== String(f.wersja)) return bladSesji(odpowiedz, zadanie, wynik, "plik-zmieniony", "Plik zmienił się na serwerze po otwarciu. Otwórz go ponownie, żeby nie nadpisać zmian.");
    const razem = (cialo.lata || []).reduce((suma, x) => suma + x.dlugosc_nowego, 0);
    if (razem > LIMIT_B) return bladSesji(odpowiedz, zadanie, wynik, "za-duzy", "Po zapisie plik przekroczyłby 1 GiB, który edytor może zapisać.", 413);
    numerSesji += 1;
    const id = "sesja-duza-" + String(numerSesji).padStart(20, "0");
    sesje.set(id, { id, sciezka: s, wersja: f.wersja, lata: cialo.lata, razem, przyjeto: 0, nastepny: 0, porcje: [], stan: "otwarta", token: null });
    return odpowiedz(zadanie, wynik, 200, { ok: true, sesja: id, porcja_maks_b: PORCJA_MAKS_B, wygasa_s: 600, lat: cialo.lata.length, bajty_nowe: razem, rozmiar_przed: f.buf.length }) || true;
  }
  const sesja = sesje.get(cialo && (cialo.sesja || cialo.token));
  if (trasa === "cancel") {
    l.cancel += 1;
    const byla = !!sesja;
    if (sesja) sesje.delete(sesja.id);
    return odpowiedz(zadanie, wynik, 200, { ok: true, anulowano: byla }) || true;
  }
  if (!sesja) return bladSesji(odpowiedz, zadanie, wynik, "token-niewazny", "Sesja zapisu wygasła albo nie istnieje. Zapisz jeszcze raz.", 403);
  const ff = plik(sesja.sciezka);
  if (trasa === "prepare") {
    l.prepare += 1;
    if (sesja.przyjeto !== sesja.razem) return bladSesji(odpowiedz, zadanie, wynik, "upload-incomplete", "Nie wszystkie zmiany zostały wysłane na serwer usługi. Zapisz jeszcze raz.");
    if (ff.wersja !== sesja.wersja) { sesje.delete(sesja.id); return odpowiedz(zadanie, wynik, 200, Object.assign({ ok: true }, stanPliku(sesja.sciezka, ff), { konflikt: true, token: null, lata: [], ostrzezenia: [], wymaga_hasla: false })) || true; }
    const zlozone = zloz(ff, sesja.lata, Buffer.concat(sesja.porcje));
    const chroniony = ochrona(sesja.sciezka) !== null;
    const bezZmian = zlozone.podglady.every((p) => !p.zmieniona);
    const odp = Object.assign({ ok: true }, stanPliku(sesja.sciezka, ff), { konflikt: false, suma_przed: sha(ff.buf), suma_po: sha(zlozone.wynik), rozmiar_przed: ff.buf.length, rozmiar_po: zlozone.wynik.length, lata: zlozone.podglady,
      bez_zmian: bezZmian, wymaga_hasla: chroniony, ostrzezenia: chroniony ? ["Plik jest chroniony: zapis wymaga ponownego podania hasła."] : [], ryzyko: chroniony ? "wysokie" : "niskie", token: null, wygasa_s: 0, sesja: sesja.id });
    if (bezZmian) { sesje.delete(sesja.id); return odpowiedz(zadanie, wynik, 200, odp) || true; }
    sesja.stan = "przygotowana";
    sesja.zlozone = zlozone.wynik;
    sesja.sumaPrzed = odp.suma_przed;
    sesja.sumaPo = odp.suma_po;
    odp.token = sesja.id;
    odp.wygasa_s = 600;
    return odpowiedz(zadanie, wynik, 200, odp) || true;
  }
  if (trasa === "save") {
    l.save += 1;
    if (sesja.stan !== "przygotowana") return bladSesji(odpowiedz, zadanie, wynik, "session-busy", "Ta sesja zapisu jest już w innym kroku. Zapisz jeszcze raz.");
    if (ochrona(sesja.sciezka) !== null) {
      if (typeof cialo.haslo !== "string") return bladSesji(odpowiedz, zadanie, wynik, "haslo-wymagane", "Ten plik jest chroniony, więc zapis wymaga ponownego podania hasła Danaco Official.", 403);
      if (cialo.haslo !== HASLO) return bladSesji(odpowiedz, zadanie, wynik, "zle-haslo", "Nieprawidłowe hasło.", 403);
    }
    sesje.delete(sesja.id);
    if (ff.wersja !== sesja.wersja) return bladSesji(odpowiedz, zadanie, wynik, "plik-zmieniony", "Plik zmienił się po otwarciu. Otwórz go ponownie, żeby nie nadpisać zmian.");
    ff.buf = sesja.zlozone;
    ff.wersja += 1;
    l.zapisy.push({ sciezka: sesja.sciezka, rozmiar: ff.buf.length, haslo_podane: typeof cialo.haslo === "string", lata: sesja.lata.length });
    licznik.zapis = l.zapisy[l.zapisy.length - 1];
    return odpowiedz(zadanie, wynik, 200, { ok: true, sciezka: sesja.sciezka, zmieniono_ns: String(ff.wersja), rozmiar: ff.buf.length, suma: sesja.sumaPo, suma_oczekiwana: sesja.sumaPo, suma_zgodna: true,
      suma_przed: sesja.sumaPrzed, kopia: { w_koszu: true, nazwa: nazwa(sesja.sciezka) + ".poprzednia-20261022-120000", suma: sesja.sumaPrzed }, kopia_pominieta: false, nowy: false, lata: sesja.lata.length,
      zmieniono_b: sesja.razem }) || true;
  }
  return false;
}

module.exports = { obsluz, zeruj, ma, SCIEZKA, SCIEZKA_CHRONIONA, SCIEZKA_BINARNA, HASLO, plik, okno };
