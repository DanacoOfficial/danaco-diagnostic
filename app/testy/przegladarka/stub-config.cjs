// Danaco Config i repozytorium konfiguracji w serwerze próbnym API: trasy GET /api/danaco-config/*, POST /api/danaco-config/podglad, POST /api/konfiguracja/*
// oraz akcje zakładki (zapis, cofnięcie, publikacja, wdrożenie, wersje) w /api/akcje/przygotuj i /api/akcje/wykonaj.
// Odpowiedzi pochodzą z plików danaco-config.json i konfiguracja.json obok stanu, zapisanych przez test z prawdziwego kodu zaplecza (testy/dane_config.py);
// bez plików moduł niczego nie obsługuje. Warianty: scenariusz.config_raport = "blad" | "pusty", config_katalog = "blad", config_poza_lista = true, config_podglad = "blad", config_przygotuj = "odmowa",
// config_wykonaj = "blad", konfiguracja = "niedostepna", konfiguracja_testy = "nieudane", konfiguracja_wdroz = "nieudane".
// Edytory zasobów karty „Instrukcje i polityka” (instrukcja, bloki, blok, mcp, programy, polityka-serwera, podagenci, zmienne-danaco, szablony, publikacja, historia-zasobow,
// zmiana-zasobu) oraz reguły hooków (hooki, hooki/zainstalowane) czytają `zasoby` z danaco-config.json (testy/pomoce/dane_config.py, sekcja zasobów), a POST podglad-zasobu odpowiada na zadanie
// zapisane w `zasoby["podglad-zasobu"]`.
const fs = require("fs");
const path = require("path");

let dane = null;
let konfiguracja = null;
let wczytano = false;
const tokeny = new Map();
let numer = 0;

function wczytaj(katalog) {
  if (!wczytano) {
    wczytano = true;
    const plik = (nazwa) => path.join(katalog, nazwa);
    dane = fs.existsSync(plik("danaco-config.json")) ? JSON.parse(fs.readFileSync(plik("danaco-config.json"), "utf8")) : null;
    konfiguracja = fs.existsSync(plik("konfiguracja.json")) ? JSON.parse(fs.readFileSync(plik("konfiguracja.json"), "utf8")) : null;
  }
  return dane || konfiguracja;
}

function nowyLicznik() {
  return { odczyty: [], podglady: [], podgladyZasobow: [], przygotowania: [], wykonania: [], konfiguracja: [] };
}

function parametry(url) {
  return new URLSearchParams(url.includes("?") ? url.split("?")[1] : "");
}

// Odczyty zasobów z parametrem: klucz odpowiedzi w danych to wartość parametru zapytania; reszta zwraca jeden wpis.
const ZASOBY_Z_PARAMETREM = { instrukcja: "id", blok: "nazwa", mcp: "id", "polityka-serwera": "serwer", "zmiana-zasobu": "commit" };

function wynikOdczytu(wartosc) {
  return wartosc && wartosc.blad ? [wartosc.blad.status || 502, { ok: false, kod: wartosc.blad.kod, komunikat: wartosc.blad.komunikat }] : [200, Object.assign({ ok: true }, wartosc)];
}

function odczytZasobu(nazwa, p) {
  const zasoby = dane.zasoby;
  const klucz = nazwa === "hooki/zainstalowane" ? "hooki-zainstalowane" : nazwa;
  if (!zasoby || klucz === "stale" || klucz === "podglad-zasobu" || !(klucz in zasoby)) return null;
  const parametr = ZASOBY_Z_PARAMETREM[klucz];
  if (!parametr) return wynikOdczytu(zasoby[klucz]);
  const wpis = zasoby[klucz][p.get(parametr)];
  return wpis ? wynikOdczytu(wpis) : [409, { ok: false, kod: "cel-zmienil-sie", komunikat: "Nie ma wpisu „" + p.get(parametr) + "”. Odśwież stronę." }];
}

function odczytConfig(nazwa, p, scenariusz, licznik) {
  if (nazwa === "raport") {
    if (scenariusz.config_raport === "blad") return [502, { ok: false, kod: "serwer-niedostepny", komunikat: "Serwer danaco-nexus nie odpowiedział na czas." }];
    if (scenariusz.config_raport === "pusty") return [200, Object.assign({ ok: true }, dane.raport, { miejsca: [], naruszenia: [], wyjatki: [], podsumowanie: { miejsc: 0, zgodnych: 0, niezgodnych: 0, poza_rejestrem: 0, wyjatkow: 0 } })];
    return [200, Object.assign({ ok: true }, dane.raport)];
  }
  if (nazwa === "katalog") {
    if (scenariusz.config_katalog === "blad") return [503, { ok: false, kod: "serwer-niedostepny", komunikat: "Katalog opcji jest chwilowo niedostępny." }];
    return [200, Object.assign({ ok: true }, dane.katalog)];
  }
  if (nazwa === "miejsce") {
    const m = dane.miejsca[p.get("id")];
    if (m && scenariusz.config_poza_lista) return [200, Object.assign({ ok: true }, m, { pola: Object.assign({}, m.pola, { narzedzia: (m.pola.narzedzia || []).concat("stare-narzedzie") }) })];
    return m ? [200, Object.assign({ ok: true }, m)] : [409, { ok: false, kod: "cel-zmienil-sie", komunikat: "Miejsce " + p.get("id") + " nie istnieje w rejestrze. Odśwież stronę." }];
  }
  if (nazwa === "historia") {
    const miejsce = p.get("miejsce");
    const limit = Number(p.get("limit") || 30);
    const po = p.get("po");
    let lista = dane.historia.zmiany.filter((z) => !miejsce || z.miejsca.includes(miejsce));
    if (po) lista = lista.slice(lista.findIndex((z) => z.commit === po) + 1);
    licznik.odczyty.push({ nazwa, miejsce, po, limit });
    return [200, { ok: true, zmiany: lista.slice(0, limit), dalej: lista.length > limit ? lista[limit - 1].commit : null }];
  }
  if (nazwa === "zmiana") {
    const z = dane.zmiany[p.get("commit")];
    return z ? [200, Object.assign({ ok: true }, z)] : [409, { ok: false, kod: "cel-zmienil-sie", komunikat: "To zatwierdzenie nie zmienia plików miejsc albo nie istnieje." }];
  }
  const zasob = odczytZasobu(nazwa, p);
  if (zasob) return zasob;
  return [400, { ok: false, kod: "zle-zadanie", komunikat: "Nieznany odczyt." }];
}

// Kolejność kluczy w zadaniu podglądu nie ma znaczenia: porównanie po posortowanych kluczach.
const uporzadkowane = (w) => (Array.isArray(w) ? w.map(uporzadkowane) : w && typeof w === "object" ? Object.fromEntries(Object.keys(w).sort().map((k) => [k, uporzadkowane(w[k])])) : w);

function podgladZasobu(cialo, scenariusz) {
  if (scenariusz.config_podglad === "blad") return [409, { ok: false, kod: "cel-zmienil-sie", komunikat: "Konfiguracja zmieniła się od chwili odczytu (zmienił ją ktoś inny). Odśwież stronę i powtórz zmianę." }];
  const wpis = ((dane.zasoby || {})["podglad-zasobu"] || []).find((p) => JSON.stringify(uporzadkowane(p.zadanie)) === JSON.stringify(uporzadkowane(cialo)));
  if (!wpis) return [400, { ok: false, kod: "zle-zadanie", komunikat: "Zmiana niczego nie zmienia: wartości są takie same jak obecne." }];
  return [200, Object.assign({ ok: true }, wpis.odpowiedz, { autor: cialo.autor || "wlasciciel" })];
}

const klucz = (zadanie) => JSON.stringify({ miejsce: zadanie.miejsce, pola: zadanie.pola || {}, tresc: zadanie.tresc || {} });

function podglad(cialo, scenariusz) {
  if (scenariusz.config_podglad === "blad") return [409, { ok: false, kod: "cel-zmienil-sie", komunikat: "Konfiguracja miejsca zmieniła się od chwili odczytu (zmienił ją ktoś inny). Odśwież stronę i powtórz zmianę." }];
  const wpis = dane.podglady.find((p) => klucz(p.zadanie) === klucz(cialo));
  if (!wpis) return [400, { ok: false, kod: "zle-zadanie", komunikat: "Zmiana niczego nie zmienia: wartości są takie same jak obecne." }];
  return [200, Object.assign({ ok: true }, wpis.odpowiedz, { autor: cialo.autor || "wlasciciel" })];
}

function przygotowanie(cialo, scenariusz) {
  const opis = dane.przygotowania[cialo.akcja];
  if (scenariusz.config_przygotuj === "odmowa") return [409, { ok: false, kod: "cel-niedozwolony", komunikat: "Konfigurację zmienia się tylko na serwerze danaco-nexus, który prowadzi jej historię." }];
  const token = "config-token-" + (++numer);
  tokeny.set(token, { akcja: cialo.akcja, cel: cialo.cel, serwer: cialo.serwer });
  return [200, Object.assign({ ok: true, token, wygasa_s: scenariusz.wygasa_s || 120 }, opis)];
}

function wykonanie(cialo, l, scenariusz) {
  const wpis = tokeny.get(cialo.token);
  tokeny.delete(cialo.token);
  l.wykonania.push({ akcja: wpis.akcja, cel: wpis.cel, serwer: wpis.serwer });
  if (scenariusz.config_wykonaj === "blad") return [409, { ok: false, kod: "blad-wykonania", komunikat: "Konfiguracja nie przeszła próby Code CLI: model spoza katalogu opcji. Zmiana została cofnięta zatwierdzeniem odwracającym." }];
  return [200, Object.assign({ ok: true }, dane.wyniki[wpis.akcja])];
}

function blad(zapis) {
  return [zapis.blad.status, { ok: false, kod: zapis.blad.kod, komunikat: zapis.blad.komunikat }];
}

function wynikOperacji(zapis) {
  return zapis.blad ? blad(zapis) : [200, Object.assign({ ok: true }, zapis)];
}

function konfiguracjaOdczyt(operacja, cialo, scenariusz) {
  const k = konfiguracja;
  if (scenariusz.konfiguracja === "niedostepna") return [503, { ok: false, kod: "konfiguracja-niedostepna", komunikat: "Serwer " + cialo.serwer + " nie ma repozytorium konfiguracji." }];
  if (operacja === "stan") return [200, Object.assign({ ok: true }, k.stan)];
  if (operacja === "pliki") return [200, Object.assign({ ok: true }, k.pliki)];
  if (operacja === "plik") {
    const wersje = k.pliki_tresc[cialo.sciezka];
    const zapis = wersje && wersje[cialo.rewizja || "robocza"];
    return zapis ? wynikOperacji(zapis) : [404, { ok: false, kod: "nie-ma", komunikat: "Pliku " + cialo.sciezka + " nie ma w tej wersji." }];
  }
  if (operacja === "historia") {
    const h = k.historie[cialo.sciezka || ""];
    if (!h) return [404, { ok: false, kod: "nie-ma", komunikat: "Brak historii dla tej ścieżki." }];
    const pomin = cialo.pomin || 0;
    const limit = cialo.limit || 30;
    return [200, { ok: true, wpisy: h.wpisy.slice(pomin, pomin + limit), wiecej: h.wpisy.length > pomin + limit }];
  }
  if (operacja === "zmiana") {
    const z = k.zmiany[cialo.rewizja];
    return z ? [200, Object.assign({ ok: true }, z)] : [404, { ok: false, kod: "rewizja-nieznana", komunikat: "Nie ma rewizji „" + cialo.rewizja + "”." }];
  }
  if (operacja === "roznica") {
    const zapis = k.roznice[[cialo.sciezka, cialo.od || "HEAD", cialo.do || "robocza", cialo.kontekst === undefined ? "None" : cialo.kontekst].join("|")];
    return zapis ? wynikOperacji(zapis) : [404, { ok: false, kod: "nie-ma", komunikat: "Brak różnic dla tej pary wersji." }];
  }
  return null;
}

function sprawdzenie(cialo) {
  const s = konfiguracja.stale;
  const zapis = konfiguracja.sprawdzenia[cialo.sciezka];
  const pasuje = zapis && (cialo.sciezka === s.json ? cialo.tresc === "{\"a\": " : (cialo.sciezka === s.krytyczny ? cialo.tresc.endsWith("# komentarz\n") : cialo.tresc.endsWith(s.dopisek)));
  if (pasuje) return wynikOperacji(zapis);
  return [200, { ok: true, kontrola: { rodzaj: "tekst", ok: true, komunikat: null, wiersz: null, kolumna: null, pominieta: true }, miejsca: [], ryzyka: [], wymaga_potwierdzenia: false,
    roznica: { rodzaj: "zmieniony", dodane: 1, usuniete: 0, wiersze: [{ t: "+", n: 1, x: String(cialo.tresc).split("\n")[0] }], bloki: [0], od: {}, do: {} }, katalog: null, wdrozenie: false, testy: [] }];
}

function zapis(cialo, scenariusz, licznik) {
  const s = konfiguracja.stale;
  const z = konfiguracja.zapisy;
  licznik.konfiguracja.push({ operacja: "zapisz", sciezka: cialo.sciezka, komunikat: cialo.komunikat, testy: cialo.testy, wdroz: cialo.wdroz, potwierdzam: cialo.potwierdzam || null, zmieniono_ns: cialo.zmieniono_ns || null, pomin_kontrole: cialo.pomin_kontrole || false });
  if (cialo.sciezka === s.json && cialo.tresc === "{\"a\": " && !cialo.pomin_kontrole) return wynikOperacji(z.walidacja_nieudana);
  if (cialo.testy && (scenariusz.konfiguracja_testy === "nieudane" || cialo.sciezka === s.json)) return wynikOperacji(z.testy_nieudane);
  if (cialo.sciezka === s.krytyczny) return wynikOperacji(cialo.potwierdzam === cialo.sciezka ? z.zapisano_po_potwierdzeniu : z.wymaga_potwierdzenia);
  return wynikOperacji(z.zapisano);
}

function operacjaZmieniajaca(operacja, cialo, scenariusz, licznik) {
  const k = konfiguracja;
  if (operacja === "sprawdz") return sprawdzenie(cialo);
  if (operacja === "zapisz") return zapis(cialo, scenariusz, licznik);
  if (operacja === "usun") {
    licznik.konfiguracja.push({ operacja: "usun", sciezka: cialo.sciezka, komunikat: cialo.komunikat || null, potwierdzam: cialo.potwierdzam || null, zmieniono_ns: cialo.zmieniono_ns || null });
    return [200, { ok: true, status: "usunieto", zapisano: true, sciezka: cialo.sciezka, sciezka_bezwzgledna: "/danaco-server/danaco-config/" + cialo.sciezka, rewizja: "9f1e2d3c4b5a69788796a5b4c3d2e1f001122334", galaz: "main", w_koszu: false, ryzyka: [] }];
  }
  if (operacja === "cofnij") {
    licznik.konfiguracja.push({ operacja: "cofnij", rewizja: cialo.rewizja, komunikat: cialo.komunikat || null, testy: cialo.testy, wdroz: cialo.wdroz, potwierdzam: cialo.potwierdzam || null });
    if (scenariusz.konfiguracja_cofnij === "ryzyko" && cialo.potwierdzam !== cialo.rewizja) {
      return [200, { ok: true, status: "wymaga-potwierdzenia", zapisano: false, rewizja: cialo.rewizja, ryzyka: k.zapisy.wymaga_potwierdzenia.ryzyka, komunikat: k.zapisy.wymaga_potwierdzenia.komunikat }];
    }
    return wynikOperacji(k.zapisy.cofnieto);
  }
  if (operacja === "wdroz") {
    licznik.konfiguracja.push({ operacja: "wdroz", katalog: cialo.katalog, tryb: cialo.tryb });
    const w = Object.assign({}, k.wdrozenia[cialo.tryb === "wdroz" ? "wdroz" : "sprawdz"]);
    if (scenariusz.konfiguracja_wdroz === "nieudane" && cialo.tryb === "wdroz") Object.assign(w, { ok: false, kod: 3, wyjscie: "wdroz danaco-server-config\nBłąd: nie można zapisać pliku docelowego" });
    return [200, Object.assign({ ok: true }, w)];
  }
  if (operacja === "testy") {
    licznik.konfiguracja.push({ operacja: "testy", katalog: cialo.katalog, nazwy: cialo.nazwy || null });
    const t = Object.assign({}, k.testy);
    if (scenariusz.konfiguracja_testy === "nieudane") {
      Object.assign(t, { ok: false, uruchomienia: [Object.assign({}, t.uruchomienia[0], { kod: 1, wyjscie: "NIEZALICZONY wykaz" })] });
    }
    return [200, Object.assign({ ok: true }, t)];
  }
  return null;
}

function obsluz(zadanie, wynik, adres, cialo, tresc, pomocnicy) {
  if (!wczytaj(pomocnicy.katalog)) return false;
  const { odpowiedz, licznik, scenariusz } = pomocnicy;
  licznik.config = licznik.config || nowyLicznik();
  const l = licznik.config;
  let odp = null;
  const wygasla = () => scenariusz.sesja === "wygasla";
  const wDanych = adres.startsWith("/api/danaco-config/") || adres.startsWith("/api/konfiguracja/") ||
    (adres === "/api/akcje/przygotuj" && cialo && dane && cialo.akcja in dane.przygotowania) || (adres === "/api/akcje/wykonaj" && cialo && tokeny.has(cialo.token));
  if (!wDanych) return false;
  if (wygasla()) return odpowiedz(zadanie, wynik, 401, { ok: false, kod: "sesja-wygasla", komunikat: "Zaloguj się, żeby zobaczyć stan serwerów." }) || true;
  if (adres.startsWith("/api/danaco-config/") && dane) {
    const nazwa = adres.slice("/api/danaco-config/".length);
    l.odczyty.push({ nazwa, zapytanie: zadanie.url.split("?")[1] || "" });
    if (nazwa === "podglad" && zadanie.method === "POST") {
      l.podglady.push(cialo);
      odp = podglad(cialo, scenariusz);
    } else if (nazwa === "podglad-zasobu" && zadanie.method === "POST") {
      l.podgladyZasobow.push(cialo);
      odp = podgladZasobu(cialo, scenariusz);
    } else if (zadanie.method === "GET") odp = odczytConfig(nazwa, parametry(zadanie.url), scenariusz, l);
  } else if (adres.startsWith("/api/konfiguracja/") && konfiguracja && cialo) {
    const operacja = adres.slice("/api/konfiguracja/".length);
    l.konfiguracja.push({ operacja: "odczyt:" + operacja, sciezka: cialo.sciezka || null, rewizja: cialo.rewizja || null });
    odp = konfiguracjaOdczyt(operacja, cialo, scenariusz) || operacjaZmieniajaca(operacja, cialo, scenariusz, l);
  } else if (adres === "/api/akcje/przygotuj" && cialo) {
    l.przygotowania.push(cialo);
    odp = przygotowanie(cialo, scenariusz);
  } else if (adres === "/api/akcje/wykonaj" && cialo) {
    odp = wykonanie(cialo, l, scenariusz);
  }
  if (!odp) return false;
  odpowiedz(zadanie, wynik, odp[0], odp[1]);
  return true;
}

module.exports = { obsluz };
