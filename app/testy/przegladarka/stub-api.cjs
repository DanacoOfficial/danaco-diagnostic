// Serwer próbny API usługi diagnostyki dla testów strony w przeglądarce: odpowiedzi w formacie kontraktu.
// Scenariusz kolejnych odpowiedzi ustawia test przez POST /_scenariusz, a zwracany stan przez POST /_stan.
// Uruchomienie: node stub-api.cjs <port|fd:N> <plik-stanu.json>; „fd:N” to gniazdo nasłuchujące otwarte już przez test
// (port zajęty od początku do końca testu, więc równoległy przebieg nie może go przejąć).
const http = require("http");
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");

const nasluch = process.argv[2];
let stan = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
let scenariusz = { przygotuj: "ok", wykonaj: "ok", stan: "ok", sesja: "ok", wygasa_s: 120, dostep: "roznice" };
let licznik = { przygotuj: 0, wykonaj: 0, stan: 0, dziennik: 0, zaloguj: 0, wyloguj: 0, aktywnosc: 0, autoryzacja: null, ostatnieWykonanie: null };
let numerTokenu = 0;
// Dostęp: gotowe odpowiedzi „sprawdź dostęp” (wariant wybiera scenariusz.dostep), zapisane z prawdziwego kodu i pilnowane przez test Pythona.
const DOSTEP_PROBNY = JSON.parse(fs.readFileSync(path.join(__dirname, "dostep-probny.json"), "utf8"));
const AKCJE_DOSTEPU = ["zapamietaj-wzorzec-dostepu", "przywroc-dostep", "przywroc-klucze-ssh", "uruchom-ponownie-tunel", "usun-obcy-klucz"];
const AKCJE_Z_KLUCZAMI = ["zapamietaj-wzorzec-dostepu", "przywroc-dostep", "przywroc-klucze-ssh", "usun-obcy-klucz"];
const akcjeTokenow = {};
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
// Kosz: kilka wpisów różnego rodzaju (plik, katalog, wpis o terminie tuż-tuż, wpis kolidujący z istniejącym plikiem).
function noweWpisyKosza() {
  const iso = (godziny) => new Date(Date.now() + godziny * 3600000).toISOString().replace(/\.\d+Z$/, "Z");
  const wpis = (znacznik, katalog, nazwa, typ, rozmiar, usunieto, wygasa) => ({
    sciezka: `/danaco/kosz${katalog}/${znacznik}_${nazwa}`, nazwa, katalog_zrodlowy: katalog, zrodlo: `${katalog}/${nazwa}`, typ, rozmiar, usunieto: iso(usunieto), wygasa: iso(wygasa),
  });
  return [
    wpis("2026-10-07T10-00-00-11-22", "/etc/caddy", "Caddyfile", "plik", 4096, -3, 9),
    wpis("2026-10-07T07-30-00-12-23", "/danaco/projekty/x", "stary-projekt", "katalog", null, -5, 7),
    wpis("2026-10-06T21-00-00-13-24", "/danaco/projekty/x", "raport.txt", "plik", 8192, -22, 2),
    wpis("2026-10-06T09-00-00-14-25", "/srv/dane", "dziennik-tygodnia.log", "plik", 120000, -34, 11),
  ];
}
let wpisyKosza = noweWpisyKosza();
const rozmiaryKatalogowKosza = { "/danaco/kosz/danaco/projekty/x/2026-10-07T07-30-00-12-23_stary-projekt": 1048576 };
pliki["/danaco/kosz/danaco/projekty/x/2026-10-07T07-30-00-12-23_stary-projekt"] = ["a.txt"];
pliki.pliki["/danaco/kosz/danaco/projekty/x/2026-10-07T07-30-00-12-23_stary-projekt/a.txt"] = "z kosza\n";
function noweStareKatalogi() {
  pliki["/danaco/projekty"] = ["x"];
  pliki["/danaco/projekty/x"] = ["raport.txt"];
  pliki.pliki["/danaco/projekty/x/raport.txt"] = "obecny\n";
  pliki["/danaco"] = ["projekty"];
}
noweStareKatalogi();
// Powiadomienia push: lista urządzeń w pamięci (identyfikator liczy się jak w usłudze: początek skrótu SHA-256 adresu subskrypcji).
const KLUCZ_PUBLICZNY_PROBNY = "BP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A8";
let urzadzeniaPush = [];
let kluczeUrzadzen = [];
// Pliki aplikacji instalowanej i strona z tego samego adresu, bo service worker działa tylko pod http(s), nie z dysku.
const KATALOG_APLIKACJI = path.join(__dirname, "..", "..", "szablon", "aplikacja");
const PLIKI_APLIKACJI = {
  "/manifest.webmanifest": ["manifest.webmanifest", "application/manifest+json; charset=utf-8"],
  "/service-worker.js": ["service-worker.js", "text/javascript; charset=utf-8"],
  "/ikony/ikona-192.png": ["ikony/ikona-192.png", "image/png"],
  "/ikony/ikona-512.png": ["ikony/ikona-512.png", "image/png"],
  "/ikony/ikona-maskowalna-512.png": ["ikony/ikona-maskowalna-512.png", "image/png"],
  "/ikony/apple-touch-ikona.png": ["ikony/apple-touch-ikona.png", "image/png"],
  "/ikony/znaczek-96.png": ["ikony/znaczek-96.png", "image/png"],
};
const czasPliku = {};
function wpisPliku(katalog, nazwa) {
  const s = (katalog === "/" ? "" : katalog) + "/" + nazwa;
  const katalogowy = Array.isArray(pliki[s]);
  return { nazwa, typ: katalogowy ? "katalog" : "plik", rozmiar: katalogowy ? null : (pliki.pliki[s] || "").length, zmieniono: "2026-10-06T20:00:00Z", prawa: katalogowy ? "drwxr-xr-x" : "-rw-r--r--", wlasciciel: "root", grupa: "root" };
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
  const zKluczami = cialo && AKCJE_Z_KLUCZAMI.includes(cialo.akcja);
  const token = "token-" + (++numerTokenu);
  akcjeTokenow[token] = cialo && cialo.akcja;
  const zatrzymanie = cialo && cialo.akcja === "zatrzymaj-usluge";
  return {
    ok: true,
    token,
    opis: `Wykonać akcję ${cialo && cialo.akcja} na serwerze ${cialo && cialo.serwer}?`,
    skutek: "Skutek próbny.",
    ostrzezenia: zatrzymanie
      ? ["Usługa zostanie zatrzymana.", "Razem z nią zostaną zatrzymane usługi, które jej wymagają: danaco-worker-probny.service."]
      : ["Czynność zostanie wykonana na serwerze próbnym."],
    ryzyko: restartSerwera ? "wysokie" : "srednie",
    ryzyko_opis: restartSerwera ? "Wysokie ryzyko — przerywa pracę całego serwera." : "Średnie ryzyko — usługa na chwilę przestanie odpowiadać.",
    odwracalne: restartSerwera ? "nie" : "czesciowo",
    cofniecie: "Opis możliwości cofnięcia z serwera próbnego.",
    szczegoly: zatrzymanie
      ? [{ etykieta: "Stan", wartosc: "działa" }, { etykieta: "Zatrzymają się razem z nią", wartosc: "danaco-worker-probny.service" }, { etykieta: "Witryny kierujące do niej ruch", wartosc: "panel.example.pl" }]
      : [{ etykieta: "Stan", wartosc: "dziala" }],
    potwierdzenie_dodatkowe: cialo && cialo.akcja === "dodaj-regule-zapory" ? { wpisz: String(cialo.cel.port), tekst: "Aby potwierdzić otwarcie portu w zaporze, wpisz numer portu: " + cialo.cel.port }
      : cialo && cialo.akcja === "usun-regule-zapory" ? { wpisz: "usuń regułę", tekst: "Aby potwierdzić usunięcie reguły zapory, wpisz słowa: usuń regułę" }
      : cialo && cialo.akcja === "dodaj-konto-do-grupy" && ["sudo", "docker"].includes(cialo.cel.grupa) ? { wpisz: cialo.cel.konto, tekst: "Aby potwierdzić nadanie uprawnień administracyjnych, wpisz nazwę konta: " + cialo.cel.konto }
      : restartSerwera ? { wpisz: "danaco-nexus", tekst: "Aby potwierdzić restart, wpisz nazwę serwera: danaco-nexus" }
      : (cialo && cialo.akcja === "usun-obcy-klucz" ? { wpisz: "usuń klucz", tekst: "Aby potwierdzić usunięcie klucza, wpisz: usuń klucz" }
        : (zKluczami ? { wpisz: "klucze", tekst: "Aby potwierdzić zmianę dostępu kluczami SSH, wpisz słowo: klucze" } : null)),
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

function szczegolyZadania(cialo) {
  const teraz = Date.now();
  const czas = (min) => new Date(teraz - min * 60000).toISOString().replace(/\.\d+Z$/, "Z");
  const przebiegi = [
    { id: "a".repeat(32), poczatek: czas(120), koniec: czas(119), czas_trwania_s: 8.2, wynik: "blad", opis: "program zadania zakończył pracę z błędem (kod wyjścia 3)" },
    { id: "b".repeat(32), poczatek: czas(1560), koniec: czas(1559), czas_trwania_s: 0.4, wynik: "sukces", opis: null },
    { id: "c".repeat(32), poczatek: czas(2990), koniec: null, czas_trwania_s: null, wynik: "nieznany", opis: null },
  ];
  const dziennik = [
    { czas: czas(120), tekst: "Starting danaco-aio-kopia.service - Danaco: kopia zapasowa AIO...", poziom: "info", zrodlo: "systemd" },
    { czas: czas(119.9), tekst: "pg_dump: error: connection to server failed password=•••", poziom: "blad", zrodlo: "zadanie" },
    { czas: czas(119.5), tekst: "uwaga: zbiór danych niepełny", poziom: "uwaga", zrodlo: "zadanie" },
    { czas: czas(119), tekst: "danaco-aio-kopia.service: Failed with result 'exit-code'.", poziom: "blad", zrodlo: "systemd" },
  ];
  return { ok: true, zadanie: cialo.zadanie, usluga: cialo.zadanie.replace(".timer", ".service"), przebiegi: scenariusz.zadania === "pusty" ? [] : przebiegi, dziennik: scenariusz.zadania === "pusty" ? [] : dziennik,
    dziennik_przebieg: "a".repeat(32), pobrano: czas(0) };
}

// Zarządzanie serwerem: odczyty na żądanie (konta, zapora, dziennik, kontenery, witryny, dyski) w kształcie odpowiedzi usługi.
const iso0 = (minuty) => new Date(Date.now() - minuty * 60000).toISOString().replace(/\.\d+Z$/, "Z");
function kontaProbne() {
  const konto = (nazwa, uid, pola) => Object.assign({
    nazwa, uid, grupa_glowna: nazwa, grupy: [], powloka: "/bin/bash", dom: "/home/" + nazwa, powloka_logowania: true, zablokowane: false, haslo: "ustawione",
    ostatnie_logowanie: null, ostatnie_logowanie_zrodlo: null, klucze: 0, klucze_w_obszarze_dostep: false, powod_ochrony: null,
  }, pola);
  return {
    konta: [
      konto("root", 0, { grupa_glowna: "root", powod_ochrony: "Konto właściciela serwera (root, admin, agent) jest chronione.", klucze: 1, klucze_w_obszarze_dostep: true, haslo: "brak" }),
      konto("admin", 1001, { grupy: ["docker", "sudo", "programy-zapis"], powod_ochrony: "Konto właściciela serwera (root, admin, agent) jest chronione.", klucze: 9, klucze_w_obszarze_dostep: true, ostatnie_logowanie: iso0(30), ostatnie_logowanie_zrodlo: "192.0.2.50" }),
      konto("anna-kowalska", 1005, { grupy: ["docker", "druzyna"], klucze: 2, ostatnie_logowanie: iso0(60 * 30), ostatnie_logowanie_zrodlo: "198.51.100.7" }),
      konto("jan", 1006, { powloka: "/usr/sbin/nologin", powloka_logowania: false, zablokowane: true, haslo: "brak" }),
      konto("danaco-nexus-2-languagetool", 64283, { powloka: "/usr/sbin/nologin", powloka_logowania: false, powod_ochrony: "Konto usługi Danaco jest chronione." }),
    ],
    grupy: [
      { nazwa: "docker", gid: 116, czlonkowie: ["admin", "anna-kowalska"], wrazliwa: true }, { nazwa: "druzyna", gid: 1100, czlonkowie: ["anna-kowalska"], wrazliwa: false },
      { nazwa: "sudo", gid: 27, czlonkowie: ["admin"], wrazliwa: true }, { nazwa: "programy-zapis", gid: 978, czlonkowie: ["admin"], wrazliwa: false },
    ],
    powloki: ["/bin/bash", "/bin/sh", "/usr/sbin/nologin"], pobrano: iso0(0),
  };
}
function zaporaProbna() {
  const regula = (numery, cel, zrodlo, komentarz, pola) => Object.assign({
    id: `${cel} | ALLOW IN | ${zrodlo} | ${komentarz || ""}`, numery, cel, dzialanie: "ALLOW", kierunek: "IN", zrodlo, komentarz: komentarz || null,
    port: (cel.match(/^(\d+)/) || [])[1] || null, protokol: (cel.match(/\/(tcp|udp)/) || [])[1] || null, interfejs: (cel.match(/ on (\S+)/) || [])[1] || null, ipv4: true, ipv6: true, powod_ochrony: null,
  }, pola);
  return {
    aktywna: scenariusz.zapora !== "wylaczona", domyslne: { incoming: "deny", outgoing: "allow", routed: "deny", logowanie: "on (low)" },
    reguly: scenariusz.zapora === "wylaczona" ? [] : [
      regula([1, 8], "22/tcp", "Anywhere", null, { powod_ochrony: "Reguła SSH jest chroniona: bez niej nie dałoby się połączyć z serwerem." }),
      regula([2, 9], "80/tcp", "Anywhere", "Caddy HTTP"), regula([3, 10], "443/tcp", "Anywhere", "Caddy HTTPS"),
      regula([4], "51820/udp", "Anywhere", "WireGuard siec prywatna", { ipv6: false, powod_ochrony: "Reguła WireGuard jest chroniona: bez niej serwery straciłyby sieć prywatną." }),
      regula([5, 11], "9180/tcp on danaco-vrack", "Anywhere", "danaco-diagnostic", { powod_ochrony: "Reguła diagnostyki jest chroniona: bez niej strona nie byłaby dostępna w sieci prywatnej." }),
      regula([6], "25/tcp", "198.51.100.0/24", "poczta z biura", { ipv6: false }),
    ],
    pobrano: iso0(0),
  };
}
function dziennikProbny(p) {
  const wszystkie = [];
  for (let i = 0; i < 230; i += 1) {
    const priorytet = i % 17 === 0 ? 3 : (i % 7 === 0 ? 4 : 6);
    wszystkie.push({
      czas: iso0(i * 0.5), priorytet, poziom: priorytet <= 3 ? "blad" : (priorytet === 4 ? "uwaga" : "info"), zrodlo: i % 3 === 0 ? "ssh.service" : "danaco-diagnostic.service", pid: String(1000 + i),
      tekst: i === 2 ? "<img src=x onerror=window.__xss=1> wpis z kodem HTML" : (i === 4 ? "uwierzytelnienie password=••• zakończone" : `wpis próbny numer ${i}`),
    });
  }
  const strona = Number.isInteger(p.strona) ? p.strona : 1;
  const wybrane = wszystkie.filter((w) => (!p.jednostka || w.zrodlo === p.jednostka) && w.priorytet <= (Number.isInteger(p.poziom) ? p.poziom : 7) && (!p.szukaj || w.tekst.toLowerCase().includes(String(p.szukaj).toLowerCase())));
  const koniec = p.kotwica || iso0(0);
  return { wpisy: wybrane.slice((strona - 1) * 100, strona * 100), strona, jest_wiecej: wybrane.length > strona * 100, kotwica: koniec, zakres: { od: iso0(60), do: koniec }, pobrano: iso0(0) };
}
function dziennikKontenera(p) {
  const wszystkie = [];
  for (let i = 0; i < 300; i += 1) {
    wszystkie.push({ czas: iso0((300 - i) * 0.1), strumien: i % 9 === 0 ? "stderr" : "stdout", tekst: i === 3 ? "połączenie z bazą token=••• odrzucone" : `wiersz kontenera numer ${i}` });
  }
  const pasujace = wszystkie.filter((w) => !p.szukaj || w.tekst.toLowerCase().includes(String(p.szukaj).toLowerCase()));
  return { kontener: p.kontener, wiersze: pasujace.slice(-(Number.isInteger(p.wiersze) ? p.wiersze : 200)), pobrano: iso0(0) };
}
function witrynyProbne() {
  const cert = (host, dni, pola) => Object.assign({ host, stan: dni < 0 ? "krytyczne" : (dni < 14 ? "uwaga" : "ok"), komunikat: null, wazny_do: iso0(-dni * 1440), dni, wystawca: "YE1" }, pola);
  const witryna = (adresy, plik, rodzaj, cel, certyfikaty) => ({ adresy, plik, rodzaj, cel, certyfikaty });
  return {
    witryny: [
      witryna(["http://127.0.0.1:8079"], "Caddyfile", "odpowiedz", null, []),
      witryna(["app.example.pl", "www.example.pl"], "aplikacja.caddy", "proxy", "127.0.0.1:8100", [cert("app.example.pl", 9), cert("www.example.pl", 71)]),
      witryna(["stara.example.pl"], "stara.caddy", "pliki", null, [cert("stara.example.pl", -3)]),
      witryna(["poczta.example.pl"], "poczta.caddy", "przekierowanie", null, [cert("poczta.example.pl", 0, { stan: "blad", dni: null, wazny_do: null, wystawca: null, komunikat: "Brama nie podała certyfikatu (TimeoutError)." })]),
      witryna(["zdrowa.example.pl"], "zdrowa.caddy", "proxy", "unix//run/zdrowa.sock", [cert("zdrowa.example.pl", 81)]),
    ],
    pobrano: iso0(0),
  };
}
let pomiarKatalogu = null;
function montowaniaProbne() {
  const GIB = 1024 ** 3;
  const m = (cel, zrodlo, typ, opcje, rozmiar, uzyte, pola) => Object.assign({
    cel, zrodlo, typ, opcje, tylko_odczyt: opcje.split(",").includes("ro"), wirtualny: false, rozmiar_b: rozmiar, uzyte_b: uzyte, wolne_b: rozmiar === null ? null : rozmiar - uzyte,
    uzycie_proc: rozmiar ? Math.round((uzyte / rozmiar) * 1000) / 10 : null,
  }, pola);
  return {
    montowania: [
      m("/", "/dev/md3", "ext4", "rw,relatime,stripe=256", 29 * GIB, 15 * GIB), m("/boot", "/dev/md2", "ext4", "ro,noexec,relatime", 1 * GIB, 0.5 * GIB),
      m("/danaco", "/dev/md4", "xfs", "rw,relatime,noexec", 3000 * GIB, 900 * GIB), m("/mnt/udzial-komputera-z-bardzo-dluga-nazwa", "//192.0.2.20/dokumenty", "cifs", "rw,relatime,vers=3.1.1", 500 * GIB, 120 * GIB),
      m("/sys", "sysfs", "sysfs", "rw,nosuid,nodev,noexec", 0, 0, { wirtualny: true }), m("/proc", "proc", "proc", "rw,nosuid", 0, 0, { wirtualny: true }),
    ],
    pominiete: 29, pobrano: iso0(0),
  };
}
function pomiarProbny(cialo, rodzaj) {
  const p = cialo.parametry || {};
  if (rodzaj === "start") {
    if (p.sciezka === "/nie-ma") return { ok: false, kod: "nie-katalog", komunikat: "Tej ścieżki nie ma na serwerze albo nie jest katalogiem." };
    pomiarKatalogu = { id: "0123456789ab", sciezka: p.sciezka, wywolania: 0 };
    return { ok: true, id: pomiarKatalogu.id, sciezka: p.sciezka, limit_s: 90 };
  }
  if (!pomiarKatalogu || p.id !== pomiarKatalogu.id) return { ok: false, kod: "nie-ma", komunikat: "Tego pomiaru nie ma już na serwerze. Uruchom go jeszcze raz." };
  pomiarKatalogu.wywolania += 1;
  const trwa = pomiarKatalogu.wywolania < 2;
  const GIB = 1024 ** 3;
  return {
    ok: true, id: pomiarKatalogu.id, sciezka: pomiarKatalogu.sciezka, trwa, przerwany: !trwa && pomiarKatalogu.sciezka === "/dlugi", razem_b: trwa ? null : 10 * GIB, bezposrednio_b: trwa ? null : 1 * GIB,
    wpisy: trwa ? [] : [{ sciezka: pomiarKatalogu.sciezka + "/projekty", rozmiar_b: 6 * GIB }, { sciezka: pomiarKatalogu.sciezka + "/kosz", rozmiar_b: 2.5 * GIB }, { sciezka: pomiarKatalogu.sciezka + "/pamiec-podreczna", rozmiar_b: 0.5 * GIB }], pobrano: iso0(0),
  };
}
function odczytZarzadzania(cialo) {
  switch (cialo && cialo.odczyt) {
    case "konta": return Object.assign({ ok: true }, kontaProbne());
    case "zapora": return Object.assign({ ok: true }, zaporaProbna());
    case "witryny": return Object.assign({ ok: true }, witrynyProbne());
    case "montowania": return Object.assign({ ok: true }, montowaniaProbne());
    case "pomiar-start": return pomiarProbny(cialo, "start");
    case "pomiar-wynik": return pomiarProbny(cialo, "wynik");
    case "kontener-dziennik": return Object.assign({ ok: true }, dziennikKontenera(cialo.parametry || {}));
    case "dziennik": return Object.assign({ ok: true }, dziennikProbny(cialo.parametry || {}));
    default: return { ok: false, kod: "zle-zadanie", komunikat: "Nieznany odczyt." };
  }
}

function wykonanie(zadanie, wynik, cialo) {
  licznik.wykonaj += 1;
  const s = scenariusz.wykonaj;
  const akcja = cialo && akcjeTokenow[cialo.token];
  if (s === "ok" && AKCJE_DOSTEPU.includes(akcja)) {
    licznik.wykonanieDostepu = { akcja, potwierdzenie: cialo.potwierdzenie };
    return odpowiedz(zadanie, wynik, 200, { ok: true, komunikat: "Dostęp przywrócony (2 zmiany).", szczegoly: {}, wiersze: ["Konto admin: dodano klucz danaco-admin@danaco-pc.", "Przywrócono plik ustawień sshd 40-danaco-root-sftp.conf."] });
  }
  if (s === "ok") {
    return odpowiedz(zadanie, wynik, 200, { ok: true, komunikat: "Akcja została wykonana.", szczegoly: { jednostka: "danaco-caddy.service", stan: "active", pod_stan: "running" } });
  }
  if (s === "zerwij") return zadanie.socket.destroy();
  if (s === "blad-z-dziennikiem") {
    return odpowiedz(zadanie, wynik, 409, {
      ok: false, kod: "blad-wykonania", komunikat: "Usługa nie uruchomiła się — start zakończył się błędem. Poniżej ostatnie wpisy jej dziennika.",
      dziennik: ["2026-10-07T10:00:00+0200 host usluga[1]: Błąd: brak pliku ustawień", "2026-10-07T10:00:01+0200 host systemd[1]: usluga.service: Failed with result 'exit-code'."],
    });
  }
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
    if (zadanie.method === "GET" && (zadanie.url === "/" || zadanie.url in PLIKI_APLIKACJI)) {
      const [zrodlo, typ] = zadanie.url === "/" ? [path.join(path.dirname(process.argv[3]), "zywa.html"), "text/html; charset=utf-8"]
        : [path.join(KATALOG_APLIKACJI, PLIKI_APLIKACJI[zadanie.url][0]), PLIKI_APLIKACJI[zadanie.url][1]];
      wynik.writeHead(200, { "Content-Type": typ, "Cache-Control": "no-store" });
      return wynik.end(fs.readFileSync(zrodlo));
    }
    switch (zadanie.url) {
      case "/_scenariusz":
        scenariusz = Object.assign(scenariusz, cialo);
        dodawanie = null;
        pliki = nowePliki();
        wpisyKosza = noweWpisyKosza();
        pliki["/danaco/kosz/danaco/projekty/x/2026-10-07T07-30-00-12-23_stary-projekt"] = ["a.txt"];
        pliki.pliki["/danaco/kosz/danaco/projekty/x/2026-10-07T07-30-00-12-23_stary-projekt/a.txt"] = "z kosza\n";
        noweStareKatalogi();
        urzadzeniaPush = [];
        kluczeUrzadzen = [];
        pomiarKatalogu = null;
        licznik = { przygotuj: 0, wykonaj: 0, stan: 0, dziennik: 0, zaloguj: 0, wyloguj: 0, aktywnosc: 0, autoryzacja: null, ostatnieWykonanie: null };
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
      case "/api/dostep/sprawdz":
        licznik.dostep = (licznik.dostep || 0) + 1;
        if (scenariusz.dostep === "blad") return odpowiedz(zadanie, wynik, 500, { ok: false, kod: "blad-wykonania", komunikat: "Nie udało się sprawdzić dostępu." });
        return odpowiedz(zadanie, wynik, 200, { ok: true, serwer: cialo && cialo.serwer, dostep: Object.assign({}, DOSTEP_PROBNY[scenariusz.dostep] || DOSTEP_PROBNY.roznice, { serwer: cialo && cialo.serwer }) });
      case "/api/zadania/szczegoly":
        licznik.szczegolyZadania = (licznik.szczegolyZadania || 0) + 1;
        licznik.ostatnieSzczegolyZadania = cialo;
        if (scenariusz.zadania === "blad") return odpowiedz(zadanie, wynik, 502, { ok: false, kod: "serwer-niedostepny", komunikat: "Brak połączenia SSH z serwerem danaco-server." });
        if (scenariusz.zadania === "nieznane") return odpowiedz(zadanie, wynik, 404, { ok: false, kod: "zadanie-nieznane", komunikat: "Zadania nie ma na tym serwerze." });
        if (scenariusz.zadania === "zerwij") return zadanie.socket.destroy();
        return odpowiedz(zadanie, wynik, 200, szczegolyZadania(cialo));
      case "/api/zarzadzanie/odczyt": {
        licznik.odczytyZarzadzania = (licznik.odczytyZarzadzania || 0) + 1;
        licznik.ostatniOdczytZarzadzania = cialo;
        if (scenariusz.zarzadzanie === "blad") return odpowiedz(zadanie, wynik, 502, { ok: false, kod: "serwer-niedostepny", komunikat: "Brak połączenia SSH z serwerem danaco-server." });
        if (scenariusz.zarzadzanie === "zerwij") return zadanie.socket.destroy();
        const dane = odczytZarzadzania(cialo);
        return odpowiedz(zadanie, wynik, dane.ok ? 200 : 400, dane);
      }
      case "/api/akcje/dziennik":
        licznik.dziennik += 1;
        if (scenariusz.dziennik === "blad") return odpowiedz(zadanie, wynik, 500, { ok: false, kod: "blad-wykonania", komunikat: "Wewnętrzny błąd." });
        return odpowiedz(zadanie, wynik, 200, { ok: true, wpisy: wpisyDziennika() });
      case "/api/akcje/przygotuj":
        licznik.przygotuj += 1;
        licznik.ostatniePrzygotowanie = cialo;
        if (scenariusz.przygotuj === "ok") return odpowiedz(zadanie, wynik, 200, przygotowanie(cialo));
        if (scenariusz.przygotuj === "smieci") return odpowiedz(zadanie, wynik, 502, "<html>Bad gateway</html>");
        if (scenariusz.przygotuj === "zerwij") return zadanie.socket.destroy();
        return odpowiedz(zadanie, wynik, 409, { ok: false, kod: scenariusz.przygotuj, komunikat: `Komunikat usługi dla kodu ${scenariusz.przygotuj}.` });
      case "/api/akcje/wykonaj":
        licznik.ostatnieWykonanie = { haslo: !!(cialo && cialo.haslo), autoryzacja: zadanie.headers.authorization || null };
        return wykonanie(zadanie, wynik, cialo);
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
        return odpowiedz(zadanie, wynik, 200, { ok: true, email: "wlasciciel@example.pl", urzadzenia: [{ id: "u1", nazwa: "Komputer z Windows", dodano: "2026-10-06T19:00:00Z", ostatnio: null }], sesje: [{ id: "s1", zrodlo: "10.77.0.10", utworzono: "2026-10-06T19:00:00Z", ostatnio: "2026-10-06T19:10:00Z", opis: "", biezaca: true }, { id: "s2", zrodlo: "178.43.193.50", utworzono: "2026-10-06T18:00:00Z", ostatnio: "2026-10-06T18:10:00Z", opis: "", biezaca: false }], dodawanie_urzadzen: scenariusz.dodawanieUrzadzen === true });
      case "/api/profil/urzadzenie/opcje":
        return odpowiedz(zadanie, wynik, 200, { ok: true, opcje: {
          challenge: "AAECAwQFBgcICQoLDA0ODw", rp: { id: "localhost", name: "Stan serwerów Danaco" },
          user: { id: "ZGFuYWNvLXdsYXNjaWNpZWw", name: "wlasciciel@example.pl", displayName: "Właściciel" },
          pubKeyCredParams: [{ type: "public-key", alg: -7 }, { type: "public-key", alg: -257 }],
          authenticatorSelection: { residentKey: "preferred", userVerification: "required" }, attestation: "none",
          excludeCredentials: kluczeUrzadzen.map((id) => ({ type: "public-key", id })), timeout: 60000,
        } });
      case "/api/profil/urzadzenie":
        if (!cialo || !cialo.odpowiedz || typeof cialo.odpowiedz.id !== "string") return odpowiedz(zadanie, wynik, 400, { ok: false, kod: "klucz-niepoprawny", komunikat: "Brak odpowiedzi uwierzytelniacza." });
        licznik.urzadzenia = (licznik.urzadzenia || 0) + 1;
        kluczeUrzadzen.push(cialo.odpowiedz.id);
        return odpowiedz(zadanie, wynik, 200, { ok: true, urzadzenie: { id: cialo.odpowiedz.id, nazwa: cialo.nazwa, dodano: "2026-10-07T10:00:00Z" } });
      case "/api/profil/haslo":
        licznik.zmianaHasla = cialo;
        if (cialo && cialo.obecne === "dobre") return odpowiedz(zadanie, wynik, 200, { ok: true, wylogowane: 1 });
        return odpowiedz(zadanie, wynik, 403, { ok: false, kod: "zle-haslo", komunikat: "Nieprawidłowe hasło." });
      case "/api/profil/sesja/wyloguj":
        licznik.wylogowanaSesja = cialo && cialo.id;
        return odpowiedz(zadanie, wynik, 200, { ok: true });
      case "/api/profil/powiadomienia":
        return odpowiedz(zadanie, wynik, 200, { ok: true, dostepne: true, klucz_publiczny: KLUCZ_PUBLICZNY_PROBNY, urzadzenia: urzadzeniaPush });
      case "/api/profil/powiadomienia/subskrypcja": {
        const adres = cialo && cialo.subskrypcja && cialo.subskrypcja.endpoint;
        if (typeof adres !== "string" || !adres.startsWith("https://")) return odpowiedz(zadanie, wynik, 400, { ok: false, kod: "subskrypcja-niepoprawna", komunikat: "Przeglądarka podała niepoprawne dane powiadomień." });
        licznik.subskrypcja = cialo;
        const idPush = crypto.createHash("sha256").update(adres).digest("hex").slice(0, 24);
        urzadzeniaPush = urzadzeniaPush.filter((u) => u.id !== idPush).concat([{ id: idPush, nazwa: cialo.nazwa, dodano: "2026-10-07T10:00:00Z", ostatnio: null }]);
        return odpowiedz(zadanie, wynik, 200, { ok: true, id: idPush });
      }
      case "/api/profil/powiadomienia/usun":
        licznik.usunietePowiadomienia = cialo && cialo.id;
        urzadzeniaPush = urzadzeniaPush.filter((u) => u.id !== (cialo && cialo.id));
        return odpowiedz(zadanie, wynik, 200, { ok: true });
      case "/api/profil/powiadomienia/proba":
        licznik.proba = (licznik.proba || 0) + 1;
        if (!urzadzeniaPush.length) return odpowiedz(zadanie, wynik, 404, { ok: false, kod: "nie-ma", komunikat: "Powiadomienia nie są włączone na żadnym urządzeniu." });
        return odpowiedz(zadanie, wynik, 200, { ok: true, wyslano: urzadzeniaPush.length, usunieto: 0, bledy: [] });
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
        return odpowiedz(zadanie, wynik, 200, Object.assign({ ok: true, sciezka: s, wpisy, razem: wpisy.length, obcieto: false }, s.startsWith("/danaco/kosz/") ? { kosz: true } : {}));
      }
      case "/api/pliki/tekst": {
        const s = cialo && cialo.sciezka;
        if (pliki.pliki[s] === null) return odpowiedz(zadanie, wynik, 409, { ok: false, kod: "plik-binarny", komunikat: "To nie jest plik tekstowy. Możesz go pobrać." });
        if (typeof pliki.pliki[s] !== "string") return odpowiedz(zadanie, wynik, 404, { ok: false, kod: "nie-ma", komunikat: `Nie ma ${s}.` });
        return odpowiedz(zadanie, wynik, 200, Object.assign({ ok: true, sciezka: s, tresc: pliki.pliki[s], zmieniono_ns: String(czasPliku[s] || 1), rozmiar: pliki.pliki[s].length }, s.startsWith("/danaco/kosz/") ? { kosz: true } : {}));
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
      case "/api/kosz/lista":
        licznik.listaKosza = (licznik.listaKosza || 0) + 1;
        if (scenariusz.kosz === "brak-kosza") return odpowiedz(zadanie, wynik, 200, { ok: true, dostepny: false, wpisy: [], korzenie: [] });
        if (scenariusz.kosz === "pusty") return odpowiedz(zadanie, wynik, 200, { ok: true, dostepny: true, wpisy: [], korzenie: ["/danaco/kosz"], teraz: new Date().toISOString() });
        return odpowiedz(zadanie, wynik, 200, { ok: true, dostepny: true, wpisy: wpisyKosza, obcieto: false, korzenie: ["/danaco/kosz"], teraz: new Date().toISOString(), nastepne_czyszczenie: wpisyKosza[0] ? wpisyKosza[0].wygasa : null });
      case "/api/kosz/rozmiar": {
        licznik.rozmiaryKosza = cialo.sciezki;
        const rozmiary = {};
        for (const s of cialo.sciezki) rozmiary[s] = s in rozmiaryKatalogowKosza ? rozmiaryKatalogowKosza[s] : null;
        return odpowiedz(zadanie, wynik, 200, { ok: true, rozmiary, przerwane: false });
      }
      case "/api/kosz/przywroc": {
        licznik.przywroc = cialo;
        const wyniki = [];
        for (const sciezka of cialo.wpisy) {
          const wpis = wpisyKosza.find((w) => w.sciezka === sciezka);
          if (!wpis || scenariusz.kosz === "zniknal") {
            wpisyKosza = wpisyKosza.filter((w) => w.sciezka !== sciezka);
            wyniki.push({ wpis: sciezka, status: "zniknal", kod: "wpis-zniknal", komunikat: "Ten wpis już zniknął z kosza — kosz opróżnia się automatycznie." });
            continue;
          }
          let cel = wpis.zrodlo;
          const istnieje = (s) => s in pliki.pliki || Array.isArray(pliki[s]);
          if (istnieje(cel)) {
            const proponowana = wpis.nazwa.replace(/(\.[^.]+)?$/, " (przywrócone 2026-10-07 12-30)$1");
            if (cialo.konflikt === "zapytaj") { wyniki.push({ wpis: sciezka, status: "konflikt", cel, proponowana_nazwa: proponowana }); continue; }
            if (cialo.konflikt === "nowa-nazwa") cel = wpis.katalog_zrodlowy + "/" + proponowana;
          }
          if (wpis.typ === "katalog") pliki[cel] = []; else pliki.pliki[cel] = "przywrócone\n";
          const katalog = cel.slice(0, cel.lastIndexOf("/")) || "/";
          if (Array.isArray(pliki[katalog]) && !pliki[katalog].includes(cel.slice(cel.lastIndexOf("/") + 1))) pliki[katalog].push(cel.slice(cel.lastIndexOf("/") + 1));
          wpisyKosza = wpisyKosza.filter((w) => w.sciezka !== sciezka);
          wyniki.push({ wpis: sciezka, status: "przywrocono", cel });
        }
        return odpowiedz(zadanie, wynik, 200, { ok: true, wyniki });
      }
      case "/api/kosz/usun": {
        licznik.usunietoZKosza = cialo.wpisy;
        const wyniki = cialo.wpisy.map((sciezka) => {
          const wpis = wpisyKosza.find((w) => w.sciezka === sciezka);
          if (!wpis) return { wpis: sciezka, status: "zniknal", kod: "wpis-zniknal", komunikat: "Ten wpis już zniknął z kosza — kosz opróżnia się automatycznie." };
          wpisyKosza = wpisyKosza.filter((w) => w.sciezka !== sciezka);
          return { wpis: sciezka, status: "usunieto", zrodlo: wpis.zrodlo };
        });
        return odpowiedz(zadanie, wynik, 200, { ok: true, wyniki });
      }
      case "/api/sesja/aktywnosc":
        licznik.aktywnosc += 1;
        return odpowiedz(zadanie, wynik, 200, { ok: true });
      default:
        return odpowiedz(zadanie, wynik, 404, { ok: false, kod: "nie-ma", komunikat: "Nie ma takiej ścieżki." });
    }
  });
}).listen(nasluch.startsWith("fd:") ? { fd: Number(nasluch.slice(3)) } : { port: Number(nasluch), host: "127.0.0.1" });
