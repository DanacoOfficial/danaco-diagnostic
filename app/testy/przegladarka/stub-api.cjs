// Serwer próbny API usługi diagnostyki dla testów strony w przeglądarce: odpowiedzi w formacie kontraktu.
// Scenariusz kolejnych odpowiedzi ustawia test przez POST /_scenariusz, a zwracany stan przez POST /_stan.
// Uruchomienie: node stub-api.cjs <port> <plik-stanu.json>
const http = require("http");
const fs = require("fs");

const port = Number(process.argv[2]);
let stan = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
let scenariusz = { przygotuj: "ok", wykonaj: "ok", stan: "ok", sesja: "ok", wygasa_s: 120 };
let licznik = { przygotuj: 0, wykonaj: 0, stan: 0, dziennik: 0, zaloguj: 0, wyloguj: 0, aktywnosc: 0, autoryzacja: null, ostatnieWykonanie: null, odwiedziny: [] };
let numerTokenu = 0;
// Dodawanie serwera: każde odpytanie przesuwa etap; scenariusz.dodawanie "ok" kończy sukcesem, "brak-dostepu" błędem SSH.
let dodawanie = null;
const ETAPY_DODAWANIA = ["dostep", "instalacja", "polaczenie"];
// Eksplorator plików: mały system plików w pamięci (katalog → wpisy, plik → treść).
function nowePliki() {
  return {
    "/": ["etc", "danaco"], "/etc": ["caddy", "hosts", "obraz.bin", "logo.png"], "/etc/caddy": ["Caddyfile"], "/danaco": [],
    pliki: { "/etc/hosts": "127.0.0.1 localhost\n", "/etc/caddy/Caddyfile": "import witryny/*\n", "/etc/obraz.bin": null, "/etc/logo.png": null },
  };
}
let pliki = nowePliki();
const czasPliku = {};
function wpisPliku(katalog, nazwa) {
  const s = (katalog === "/" ? "" : katalog) + "/" + nazwa;
  const katalogowy = Array.isArray(pliki[s]);
  return { nazwa, typ: katalogowy ? "katalog" : "plik", rozmiar: katalogowy ? null : (pliki.pliki[s] || "").length, zmieniono: "2026-10-06T20:00:00Z", prawa: katalogowy ? "drwxr-xr-x" : "-rw-r--r--", wlasciciel: "root", grupa: "root" };
}

// Odwiedziny: zestawienia w kształcie odpowiedzi usługi. scenariusz.odwiedziny: "ok" | "blad" | "pusto" | "wczytywanie" | "brak-serwera"; scenariusz.odwiedzinyOpoznienie_ms.
function punktyOdwiedzin(godzinowo) {
  const dzis = new Date();
  const wynik = [];
  const liczba = godzinowo ? 24 : 7;
  for (let i = 0; i < liczba; i += 1) {
    let t;
    if (godzinowo) t = dzis.toISOString().slice(0, 10) + " " + String(i).padStart(2, "0");
    else t = new Date(dzis.getTime() - (liczba - 1 - i) * 86400000).toISOString().slice(0, 10);
    wynik.push({ t, ludzie: { wizyty: (i * 7) % 11 + 1, odslony: (i * 13) % 17 + 2 }, roboty: { wizyty: i % 5, odslony: i % 5 * 3 } });
  }
  return wynik;
}
const poz = (klucz, nazwa, wizyty, odslony) => ({ klucz, nazwa, wizyty, odslony });
function przegladOdwiedzin(p) {
  const pusto = scenariusz.odwiedziny === "pusto";
  const lista = (...pozycje) => (pusto ? [] : pozycje);
  const dluga = Array.from({ length: 14 }, (_, i) => poz("/instytucje/jednostka/" + (1000 + i), "/instytucje/jednostka/" + (1000 + i), 30 - i, 40 - i));
  const godzinowo = p.get("okres") === "dzis" || p.get("okres") === "wczoraj";
  const zero = { wizyty: 0, odslony: 0, goscie: 0, odbicia: 0, czas_s: 0, czas_n: 0, bledy: 0 };
  return {
    ok: true, od: "2026-10-01", do: "2026-10-07", witryny: pusto ? [] : ["danaco-nexus.pl", "e-kancelaria.app"],
    ludzie: pusto ? zero : { wizyty: 1234, odslony: 3456, goscie: 987, odbicia: 456, czas_s: 31200, czas_n: 200, bledy: 12 },
    roboty: pusto ? zero : { wizyty: 9876, odslony: 20000, goscie: 3000, odbicia: 100, czas_s: 1, czas_n: 1, bledy: 700 },
    szereg: { krok: godzinowo ? "godzina" : "dzien", punkty: pusto ? [] : punktyOdwiedzin(godzinowo) },
    listy: {
      zrodlo: lista(poz("bezpośrednio|", "Wejście bezpośrednie", 600, 900), poz("wyszukiwarka|Google", "Google (wyszukiwarka)", 400, 1200), poz("serwis społecznościowy|Facebook", "Facebook (serwis społecznościowy)", 50, 70)),
      strona: pusto ? [] : dluga, kraj: lista(poz("PL", "Polska", 900, 2500), poz("US", "Stany Zjednoczone", 100, 150)), miasto: lista(poz("PL|Warsaw", "Warszawa, Polska", 300, 800)),
      firma: lista(poz("5617|Orange Polska", "Orange Polska (AS5617)", 400, 900)), zrodlo_typ: lista(poz("bezpośrednio", "Wejście bezpośrednie", 600, 900)),
      urzadzenie: lista(poz("komputer", "Komputer", 700, 2000), poz("telefon", "Telefon", 500, 1400)), system: lista(poz("Windows", "Windows", 600, 1500)),
      przegladarka: lista(poz("Chrome", "Chrome", 900, 2400)), jezyk: lista(poz("pl", "polski", 1000, 3000)), wejscie: lista(poz("/", "/", 800, 800)), wyjscie: lista(poz("/cennik", "/cennik", 300, 300)),
      blad404: lista(poz("/nie-ma", "/nie-ma", 12, 12)), blad_status: lista(poz("404", "404 — nie znaleziono", 12, 12)),
    },
    listy_roboty: { robot: lista(poz("Googlebot", "Googlebot", 300, 900), poz("Meta (AI)", "Meta (AI)", 900, 2700)), rodzaj_robota: lista(poz("wyszukiwarka", "wyszukiwarka", 300, 900)), kraj: [] },
    serwery_bez_danych: scenariusz.odwiedziny === "brak-serwera" ? [{ serwer: "danaco-server", powod: "Serwer danaco-server nie odpowiedział na czas." }] : [], powody: [],
    licencja_geolokalizacji: "IP geolocation by DB-IP",
  };
}
function wizytaOdwiedzin(numer, robot) {
  return {
    id: "danaco-nexus:" + numer, serwer: "danaco-nexus", poczatek: Math.floor(Date.now() / 1000) - 3600 - numer * 60, koniec: Math.floor(Date.now() / 1000) - 3000, witryna: "danaco-nexus.pl", ip: "91.201.1." + numer,
    kraj: "PL", kraj_nazwa: "Polska", miasto: "Warsaw", miasto_nazwa: "Warszawa", firma: "Orange Polska", zrodlo_typ: "wyszukiwarka", zrodlo: "Google", odslon: 3, bledow: 1, czas_s: 120, wejscie: "/", wyjscie: "/cennik",
    jezyk: "pl", urzadzenie: robot ? "inne" : "komputer", system: robot ? "Inny" : "Windows", przegladarka: robot ? "Robot" : "Chrome", robot: robot ? "Googlebot" : null, rodzaj_robota: robot ? "wyszukiwarka" : null,
    robot_potwierdzony: robot ? false : null,
  };
}
function odwiedzinyStub(zadanie, wynik, nazwa, p) {
  licznik.odwiedziny.push(nazwa + "?" + p.toString());
  const odpowiedzDolaczona = () => {
    if (scenariusz.odwiedziny === "blad") return odpowiedz(zadanie, wynik, 502, { ok: false, kod: "serwer-niedostepny", komunikat: "Serwer danaco-server nie odpowiedział na czas." });
    if (nazwa === "witryny") {
      return odpowiedz(zadanie, wynik, 200, {
        ok: true, historia_wczytana: scenariusz.odwiedziny !== "wczytywanie", google: { dostepne: scenariusz.google !== "brak" }, geolokalizacja: { dostepna: true, miesiac: "2026-10" },
        witryny: [
          { host: "danaco-nexus.pl", grupa: "witryny", serwer: "danaco-nexus", ma_dane: true }, { host: "e-kancelaria.app", grupa: "witryny", serwer: "danaco-server", ma_dane: true },
          { host: "panel.example.pl", grupa: "uslugi", serwer: "danaco-nexus", ma_dane: true }, { host: "test.example.pl", grupa: "testowe", serwer: "danaco-nexus", ma_dane: true },
          { host: "bez-ruchu.example.pl", grupa: "witryny", serwer: "danaco-nexus", ma_dane: false },
        ],
        serwery: [], serwery_bez_danych: [],
      });
    }
    if (nazwa === "przeglad") return odpowiedz(zadanie, wynik, 200, przegladOdwiedzin(p));
    if (nazwa === "wizyty") {
      const wiele = scenariusz.odwiedziny === "wiele";
      const strona = Number(p.get("strona") || 1);
      const q = (p.get("q") || "").toLowerCase();
      const wszystkie = scenariusz.odwiedziny === "pusto" ? [] : Array.from({ length: wiele ? 60 : 3 }, (_, i) => wizytaOdwiedzin(i + 1, i === 2 || p.get("kto") === "roboty"));
      const wybrane = q ? wszystkie.filter((w) => JSON.stringify(w).toLowerCase().includes(q)) : wszystkie;
      return odpowiedz(zadanie, wynik, 200, { ok: true, razem: wybrane.length, wizyty: wybrane.slice((strona - 1) * 25, strona * 25), strona, na_stronie: 25, serwery_bez_danych: [], powody: [] });
    }
    if (nazwa === "wizyta") {
      const numer = Number((p.get("id") || "").split(":")[1]);
      if (!numer || numer > 100) return odpowiedz(zadanie, wynik, 404, { ok: false, kod: "nie-ma", komunikat: "Tej wizyty nie ma już w bazie." });
      const t = Math.floor(Date.now() / 1000) - 3600;
      return odpowiedz(zadanie, wynik, 200, { ok: true, serwer: "danaco-nexus", wizyta: { ...wizytaOdwiedzin(numer, false), asn: 5617, agent: "Mozilla/5.0 Chrome/124", ucieto: false, odslony: [
        { t, sciezka: "/", status: 200, blad: false }, { t: t + 30, sciezka: "/nie-ma", status: 404, blad: true }, { t: t + 120, sciezka: "/cennik", status: 200, blad: false },
      ] } });
    }
    if (nazwa === "google") {
      const pusto = scenariusz.odwiedziny === "pusto";
      const dni = Array.from({ length: 7 }, (_, i) => ({ dzien: new Date(Date.now() - (6 - i) * 86400000).toISOString().slice(0, 10), klikniecia: i + 1, wyswietlenia: 20 + i * 3, ctr: 0.05, pozycja: 6.2 }));
      const poz2 = (klucz, nazwa2, k, w) => ({ klucz, nazwa: nazwa2, klikniecia: k, wyswietlenia: w, ctr: k / w, pozycja: 4.5 });
      return odpowiedz(zadanie, wynik, 200, {
        ok: true, wlasciwosci: [{ wlasciwosc: "sc-domain:danaco-nexus.pl", dostep: true, od: "2025-06-01", do: "2026-10-04", blad: null }, { wlasciwosc: "sc-domain:danaco-lex.pl", dostep: false, od: null, do: null, blad: "Konto usługi nie ma dostępu do tej właściwości (kod 403)." }],
        blad: null, od: p.get("od") || "2026-10-01", do: p.get("do") || "2026-10-07", razem: pusto ? null : { klikniecia: 28, wyswietlenia: 400, ctr: 0.07, pozycja: 6.2 }, szereg: pusto ? [] : dni,
        listy: pusto ? {} : {
          zapytanie: [poz2("kancelaria online", "kancelaria online", 10, 100), poz2("e-kancelaria", "e-kancelaria", 8, 90)], strona: [poz2("https://danaco-nexus.pl/", "danaco-nexus.pl/", 20, 200)],
          kraj: [poz2("pol", "Polska", 25, 350)], urzadzenie: [poz2("MOBILE", "Telefon", 15, 200), poz2("DESKTOP", "Komputer", 13, 200)],
        },
      });
    }
    return odpowiedz(zadanie, wynik, 404, { ok: false, kod: "nie-ma", komunikat: "Nie ma takiego zestawienia." });
  };
  const opoznienie = scenariusz.odwiedzinyOpoznienie_ms || 0;
  if (opoznienie) setTimeout(odpowiedzDolaczona, opoznienie); else odpowiedzDolaczona();
}

function postepDodawania() {
  if (!dodawanie || dodawanie.wynik !== "trwa") return dodawanie;
  if (scenariusz.dodawanie === "brak-dostepu") {
    return Object.assign(dodawanie, { wynik: "blad", kod: "ssh-brak-dostepu", komunikat: "Nie można zalogować się przez SSH. Dopisz klucz poniżej na nowym serwerze i spróbuj ponownie.", klucz_publiczny: "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAprobny admin@danaco-nexus" });
  }
  const i = ETAPY_DODAWANIA.indexOf(dodawanie.etap);
  if (i < ETAPY_DODAWANIA.length - 1) dodawanie.etap = ETAPY_DODAWANIA[i + 1];
  else Object.assign(dodawanie, { etap: "gotowe", wynik: "ok", komunikat: `Serwer ${dodawanie.nazwa} dodany.` });
  return dodawanie;
}

const naglowki = (zadanie) => ({
  "Content-Type": "application/json; charset=utf-8",
  "Cache-Control": "no-store",
  "Access-Control-Allow-Origin": zadanie.headers.origin || "*",
  Vary: "Origin",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type, Authorization",
  "Access-Control-Allow-Private-Network": "true",
});

function odpowiedz(zadanie, wynik, kod, tresc) {
  wynik.writeHead(kod, naglowki(zadanie));
  wynik.end(typeof tresc === "string" ? tresc : JSON.stringify(tresc));
}

function przygotowanie(cialo) {
  const restartSerwera = cialo && cialo.akcja === "restart-serwera";
  return {
    ok: true,
    token: "token-" + (++numerTokenu),
    opis: `Wykonać akcję ${cialo && cialo.akcja} na serwerze ${cialo && cialo.serwer}?`,
    skutek: "Skutek próbny.",
    ostrzezenia: ["Czynność zostanie wykonana na serwerze próbnym."],
    ryzyko: restartSerwera ? "wysokie" : "srednie",
    ryzyko_opis: restartSerwera ? "Wysokie ryzyko — przerywa pracę całego serwera." : "Średnie ryzyko — usługa na chwilę przestanie odpowiadać.",
    odwracalne: restartSerwera ? "nie" : "czesciowo",
    cofniecie: "Opis możliwości cofnięcia z serwera próbnego.",
    szczegoly: [{ etykieta: "Stan", wartosc: "dziala" }],
    potwierdzenie_dodatkowe: restartSerwera ? { wpisz: "danaco-nexus", tekst: "Aby potwierdzić restart, wpisz nazwę serwera: danaco-nexus" } : null,
    wygasa_s: scenariusz.wygasa_s,
  };
}

function wpisyDziennika() {
  const teraz = Date.now();
  const czas = (min) => new Date(teraz - min * 60000).toISOString().replace(/\.\d+Z$/, "Z");
  return [
    { czas: czas(5), akcja: "restart-uslugi", serwer: "danaco-nexus", cel: { jednostka: "danaco-poczta.service" }, zrodlo: "10.77.0.10", wynik: "ok", zdarzenie: "wykonanie", komunikat: "Usługa działa ponownie." },
    { czas: czas(6), akcja: "restart-uslugi", serwer: "danaco-nexus", cel: { jednostka: "danaco-poczta.service" }, zrodlo: "10.77.0.10", wynik: "odmowa:zle-haslo", zdarzenie: "haslo", komunikat: "Nieprawidłowe hasło." },
    { czas: czas(7), akcja: "restart-uslugi", serwer: "danaco-nexus", cel: { jednostka: "danaco-poczta.service" }, zrodlo: "10.77.0.10", wynik: "ok", zdarzenie: "przygotuj" },
    { czas: czas(90), akcja: "zakoncz-proces", serwer: "danaco-server", cel: { pid: 4242, start: "77" }, zrodlo: "10.77.0.10", wynik: "ok", zdarzenie: "wykonanie", komunikat: "Proces zakończony." },
    { czas: czas(600), akcja: "zwolnij-pamiec-podreczna", serwer: "danaco-nexus", cel: {}, zrodlo: "10.77.0.10", wynik: "ok", zdarzenie: "wykonanie", komunikat: "Pamięć podręczna zwolniona." },
  ];
}

function wykonanie(zadanie, wynik) {
  licznik.wykonaj += 1;
  const s = scenariusz.wykonaj;
  if (s === "ok") {
    return odpowiedz(zadanie, wynik, 200, { ok: true, komunikat: "Akcja została wykonana.", szczegoly: { jednostka: "danaco-caddy.service", stan: "active", pod_stan: "running" } });
  }
  if (s === "zerwij") return zadanie.socket.destroy();
  return odpowiedz(zadanie, wynik, 409, { ok: false, kod: s, komunikat: `Komunikat usługi dla kodu ${s}.` });
}

http.createServer((zadanie, wynik) => {
  if (zadanie.method === "OPTIONS") return odpowiedz(zadanie, wynik, 204, "");
  let tresc = "";
  zadanie.on("data", (kawalek) => { tresc += kawalek; });
  zadanie.on("end", () => {
    let cialo = null;
    try { cialo = tresc ? JSON.parse(tresc) : null; } catch (blad) { cialo = null; }
    const [adresBezZapytania, zapytanie] = zadanie.url.split("?");
    if (adresBezZapytania.startsWith("/api/odwiedziny/")) return odwiedzinyStub(zadanie, wynik, adresBezZapytania.slice("/api/odwiedziny/".length), new URLSearchParams(zapytanie || ""));
    if (adresBezZapytania === "/api/pliki/wyslij") {
      const p2 = new URLSearchParams(zapytanie);
      const katalog = p2.get("katalog");
      const s = (katalog === "/" ? "" : katalog) + "/" + p2.get("nazwa");
      if (s in pliki.pliki && p2.get("nadpisz") !== "1") return odpowiedz(zadanie, wynik, 409, { ok: false, kod: "istnieje", komunikat: `${s} już istnieje.` });
      if (!(s in pliki.pliki)) pliki[katalog].push(p2.get("nazwa"));
      pliki.pliki[s] = tresc;
      licznik.wyslany = { sciezka: s, rozmiar: tresc.length, nadpisz: p2.get("nadpisz") };
      return odpowiedz(zadanie, wynik, 200, { ok: true, sciezka: s, rozmiar: tresc.length });
    }
    if (adresBezZapytania === "/api/pliki/plik") {
      if (/token-podgladu/.test(zapytanie || "")) {
        const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+M8AAAMBAQDJ/pLvAAAAAElFTkSuQmCC", "base64");
        wynik.writeHead(200, { "Content-Type": "image/png", "Content-Disposition": 'inline; filename="logo.png"', "Access-Control-Allow-Origin": zadanie.headers.origin || "*" });
        return wynik.end(png);
      }
      wynik.writeHead(200, { "Content-Type": "application/octet-stream", "Content-Disposition": 'attachment; filename="plik.txt"' });
      return wynik.end("zawartosc");
    }
    switch (zadanie.url) {
      case "/_scenariusz":
        scenariusz = Object.assign(scenariusz, cialo);
        dodawanie = null;
        pliki = nowePliki();
        licznik = { przygotuj: 0, wykonaj: 0, stan: 0, dziennik: 0, zaloguj: 0, wyloguj: 0, aktywnosc: 0, autoryzacja: null, ostatnieWykonanie: null, odwiedziny: [] };
        return odpowiedz(zadanie, wynik, 200, { ok: true });
      case "/_stan":
        stan = cialo;
        return odpowiedz(zadanie, wynik, 200, { ok: true });
      case "/_licznik":
        return odpowiedz(zadanie, wynik, 200, licznik);
      case "/api/zdrowie":
        return odpowiedz(zadanie, wynik, 200, { ok: true, serwer: "danaco-nexus", wersja_programu: "stub", wersja_kontraktu: 1, akcje_mozliwe: true, akcje_powod: null });
      case "/api/stan":
        licznik.stan += 1;
        licznik.autoryzacja = zadanie.headers.authorization || null;
        if (scenariusz.sesja === "wygasla") return odpowiedz(zadanie, wynik, 401, { ok: false, kod: "sesja-wygasla", komunikat: "Zaloguj się, żeby zobaczyć stan serwerów." });
        if (scenariusz.stan === "blad") return odpowiedz(zadanie, wynik, 500, { ok: false, kod: "blad-wykonania", komunikat: "Wewnętrzny błąd." });
        if (scenariusz.stan === "smieci") return odpowiedz(zadanie, wynik, 200, "<html>to nie jest JSON</html>");
        if (scenariusz.stan === "zerwij") return zadanie.socket.destroy();
        return odpowiedz(zadanie, wynik, 200, stan);
      case "/api/akcje/dziennik":
        licznik.dziennik += 1;
        if (scenariusz.dziennik === "blad") return odpowiedz(zadanie, wynik, 500, { ok: false, kod: "blad-wykonania", komunikat: "Wewnętrzny błąd." });
        return odpowiedz(zadanie, wynik, 200, { ok: true, wpisy: wpisyDziennika() });
      case "/api/akcje/przygotuj":
        licznik.przygotuj += 1;
        if (scenariusz.przygotuj === "ok") return odpowiedz(zadanie, wynik, 200, przygotowanie(cialo));
        if (scenariusz.przygotuj === "smieci") return odpowiedz(zadanie, wynik, 502, "<html>Bad gateway</html>");
        if (scenariusz.przygotuj === "zerwij") return zadanie.socket.destroy();
        return odpowiedz(zadanie, wynik, 409, { ok: false, kod: scenariusz.przygotuj, komunikat: `Komunikat usługi dla kodu ${scenariusz.przygotuj}.` });
      case "/api/akcje/wykonaj":
        licznik.ostatnieWykonanie = { haslo: !!(cialo && cialo.haslo), autoryzacja: zadanie.headers.authorization || null };
        return wykonanie(zadanie, wynik);
      case "/api/sesja/zaloguj":
        licznik.zaloguj += 1;
        if (cialo && cialo.haslo === "zablokowane") return odpowiedz(zadanie, wynik, 423, { ok: false, kod: "haslo-zablokowane", komunikat: "Logowanie jest zablokowane po 5 błędnych hasłach. Ustaw nowe hasło linkiem z e-maila albo przez „Nie pamiętam hasła”." });
        if (cialo && cialo.haslo === "dobre") return odpowiedz(zadanie, wynik, 200, { ok: true, krok: "drugi", logowanie: "wstepne-" + licznik.zaloguj, klucz_dostepu: null, kod_email: true, email: "w***l@example.pl" });
        return odpowiedz(zadanie, wynik, 403, { ok: false, kod: "zle-haslo", komunikat: "Nieprawidłowe hasło." });
      case "/api/sesja/kod/wyslij":
        licznik.kodWyslany = (licznik.kodWyslany || 0) + 1;
        return odpowiedz(zadanie, wynik, 200, { ok: true, email: "w***l@example.pl" });
      case "/api/sesja/kod":
        if (cialo && cialo.kod === "123456") return odpowiedz(zadanie, wynik, 200, { ok: true, sesja: "sesja-" + licznik.zaloguj, bezczynnosc_s: 3600 });
        return odpowiedz(zadanie, wynik, 403, { ok: false, kod: "kod-zly", komunikat: "Kod jest nieprawidłowy." });
      case "/api/sesja/reset/kod":
        licznik.reset = (licznik.reset || 0) + 1;
        return odpowiedz(zadanie, wynik, 200, { ok: true, logowanie: "reset-1", klucz_dostepu: null, email: "w***l@example.pl" });
      case "/api/sesja/reset/bilet":
        licznik.bilet = (licznik.bilet || 0) + 1;
        if (cialo && cialo.bilet === "bilet-1") return odpowiedz(zadanie, wynik, 200, { ok: true, logowanie: "reset-bilet", klucz_dostepu: null, bez_kodu: true });
        return odpowiedz(zadanie, wynik, 410, { ok: false, kod: "bilet-niewazny", komunikat: "Link do zmiany hasła wygasł albo został już użyty. Wybierz „Nie pamiętam hasła”." });
      case "/api/sesja/reset":
        if (cialo && cialo.logowanie === "reset-bilet" && cialo.kod === null && typeof cialo.nowe === "string" && cialo.nowe.length >= 8) return odpowiedz(zadanie, wynik, 200, { ok: true, sesja: "sesja-reset", bezczynnosc_s: 3600 });
        if (cialo && cialo.kod === "123456" && typeof cialo.nowe === "string" && cialo.nowe.length >= 8) return odpowiedz(zadanie, wynik, 200, { ok: true, sesja: "sesja-reset", bezczynnosc_s: 3600 });
        return odpowiedz(zadanie, wynik, 403, { ok: false, kod: "kod-zly", komunikat: "Kod jest nieprawidłowy." });
      case "/api/profil":
        return odpowiedz(zadanie, wynik, 200, { ok: true, email: "wlasciciel@example.pl", urzadzenia: [{ id: "u1", nazwa: "Komputer z Windows", dodano: "2026-10-06T19:00:00Z", ostatnio: null }], sesje: [{ id: "s1", zrodlo: "10.77.0.10", utworzono: "2026-10-06T19:00:00Z", ostatnio: "2026-10-06T19:10:00Z", opis: "", biezaca: true }, { id: "s2", zrodlo: "178.43.193.50", utworzono: "2026-10-06T18:00:00Z", ostatnio: "2026-10-06T18:10:00Z", opis: "", biezaca: false }], dodawanie_urzadzen: false });
      case "/api/profil/haslo":
        licznik.zmianaHasla = cialo;
        if (cialo && cialo.obecne === "dobre") return odpowiedz(zadanie, wynik, 200, { ok: true, wylogowane: 1 });
        return odpowiedz(zadanie, wynik, 403, { ok: false, kod: "zle-haslo", komunikat: "Nieprawidłowe hasło." });
      case "/api/profil/sesja/wyloguj":
        licznik.wylogowanaSesja = cialo && cialo.id;
        return odpowiedz(zadanie, wynik, 200, { ok: true });
      case "/api/sesja/wyloguj":
        licznik.wyloguj += 1;
        return odpowiedz(zadanie, wynik, 200, { ok: true });
      case "/api/serwery/dodawanie":
        return odpowiedz(zadanie, wynik, 200, { ok: true, dodawanie: postepDodawania() });
      case "/api/serwery/dodaj":
        licznik.dodanie = cialo;
        if (!cialo || !/^[a-z][a-z0-9-]{1,40}$/.test(cialo.nazwa || "")) return odpowiedz(zadanie, wynik, 400, { ok: false, kod: "nazwa-niepoprawna", komunikat: "Nazwa może zawierać tylko małe litery, cyfry i myślniki (np. danaco-backup)." });
        dodawanie = { nazwa: cialo.nazwa, adres: cialo.adres, konto: cialo.konto, etap: "dostep", wynik: "trwa", kod: null, komunikat: null, klucz_publiczny: null };
        return odpowiedz(zadanie, wynik, 200, { ok: true, dodawanie });
      case "/api/serwery/usun":
        licznik.usuniety = cialo && cialo.nazwa;
        return odpowiedz(zadanie, wynik, 200, { ok: true });
      case "/api/pliki/lista": {
        const s = cialo && cialo.sciezka;
        if (!Array.isArray(pliki[s])) return odpowiedz(zadanie, wynik, 404, { ok: false, kod: "nie-ma", komunikat: `Nie ma ${s}.` });
        const wpisy = pliki[s].map((n) => wpisPliku(s, n)).sort((a, b) => (a.typ === "katalog" ? 0 : 1) - (b.typ === "katalog" ? 0 : 1) || a.nazwa.localeCompare(b.nazwa));
        return odpowiedz(zadanie, wynik, 200, { ok: true, sciezka: s, wpisy, razem: wpisy.length, obcieto: false });
      }
      case "/api/pliki/tekst": {
        const s = cialo && cialo.sciezka;
        if (pliki.pliki[s] === null) return odpowiedz(zadanie, wynik, 409, { ok: false, kod: "plik-binarny", komunikat: "To nie jest plik tekstowy. Możesz go pobrać." });
        if (typeof pliki.pliki[s] !== "string") return odpowiedz(zadanie, wynik, 404, { ok: false, kod: "nie-ma", komunikat: `Nie ma ${s}.` });
        return odpowiedz(zadanie, wynik, 200, { ok: true, sciezka: s, tresc: pliki.pliki[s], zmieniono_ns: String(czasPliku[s] || 1), rozmiar: pliki.pliki[s].length });
      }
      case "/api/pliki/zapisz": {
        const s = cialo.sciezka;
        if (cialo.zmieniono_ns !== null && cialo.zmieniono_ns !== String(czasPliku[s] || 1)) return odpowiedz(zadanie, wynik, 409, { ok: false, kod: "plik-zmieniony", komunikat: "Plik zmienił się po otwarciu. Otwórz go ponownie, żeby nie nadpisać zmian." });
        const nowy = !(s in pliki.pliki);
        pliki.pliki[s] = cialo.tresc;
        czasPliku[s] = (czasPliku[s] || 1) + 1;
        const katalog = s.slice(0, s.lastIndexOf("/")) || "/";
        if (nowy) pliki[katalog].push(s.slice(s.lastIndexOf("/") + 1));
        licznik.zapis = cialo;
        return odpowiedz(zadanie, wynik, 200, { ok: true, sciezka: s, zmieniono_ns: String(czasPliku[s]), rozmiar: cialo.tresc.length });
      }
      case "/api/pliki/katalog": {
        const s = cialo.sciezka;
        const katalog = s.slice(0, s.lastIndexOf("/")) || "/";
        pliki[s] = [];
        pliki[katalog].push(s.slice(s.lastIndexOf("/") + 1));
        return odpowiedz(zadanie, wynik, 200, { ok: true, sciezka: s });
      }
      case "/api/pliki/nazwa": {
        const s = cialo.sciezka;
        const katalog = s.slice(0, s.lastIndexOf("/")) || "/";
        const stara = s.slice(s.lastIndexOf("/") + 1);
        pliki[katalog] = pliki[katalog].map((n) => (n === stara ? cialo.nowa : n));
        const nowa = (katalog === "/" ? "" : katalog) + "/" + cialo.nowa;
        if (s in pliki.pliki) { pliki.pliki[nowa] = pliki.pliki[s]; delete pliki.pliki[s]; }
        if (Array.isArray(pliki[s])) { pliki[nowa] = pliki[s]; delete pliki[s]; }
        return odpowiedz(zadanie, wynik, 200, { ok: true, sciezka: nowa });
      }
      case "/api/pliki/usun": {
        const s = cialo.sciezka;
        if (s.startsWith("/etc/caddy/") && !cialo.trwale) return odpowiedz(zadanie, wynik, 409, { ok: false, kod: "bez-kosza", komunikat: `${s} nie trafi do kosza na tym serwerze — usunięcie byłoby trwałe.` });
        const katalog = s.slice(0, s.lastIndexOf("/")) || "/";
        pliki[katalog] = pliki[katalog].filter((n) => n !== s.slice(s.lastIndexOf("/") + 1));
        licznik.usunietyPlik = s;
        return odpowiedz(zadanie, wynik, 200, { ok: true, sciezka: s });
      }
      case "/api/pliki/pobierz":
        if (cialo.podglad) { licznik.podglad = cialo.sciezka; return odpowiedz(zadanie, wynik, 200, { ok: true, token: "token-podgladu" }); }
        licznik.pobierany = cialo.sciezka;
        return odpowiedz(zadanie, wynik, 200, { ok: true, token: "token-pobrania" });
      case "/api/pliki/szukaj": {
        licznik.szukanie = cialo;
        const wyniki = Object.keys(pliki.pliki).filter((s) => s.startsWith(cialo.sciezka === "/" ? "/" : cialo.sciezka + "/") && s.slice(s.lastIndexOf("/") + 1).toLowerCase().includes(cialo.wzor.toLowerCase()))
          .map((s) => Object.assign(wpisPliku(s.slice(0, s.lastIndexOf("/")) || "/", s.slice(s.lastIndexOf("/") + 1)), { sciezka: s }));
        return odpowiedz(zadanie, wynik, 200, { ok: true, sciezka: cialo.sciezka, wzor: cialo.wzor, wyniki, przerwane: false });
      }
      case "/api/sesja/aktywnosc":
        licznik.aktywnosc += 1;
        return odpowiedz(zadanie, wynik, 200, { ok: true });
      default:
        return odpowiedz(zadanie, wynik, 404, { ok: false, kod: "nie-ma", komunikat: "Nie ma takiej ścieżki." });
    }
  });
}).listen(port, "127.0.0.1");
