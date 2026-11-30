// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Edytor plików i repozytorium plików w serwerze próbnym API: trasy /api/file-editor/* (stan, podgląd zapisu z tokenem, zapis z potwierdzeniem, formatowanie)
// i /api/shared-files/* (przegląd katalogów, szukanie, ulubione) na małym systemie plików w pamięci z stub-api.cjs.
// Warianty (POST /_ustaw): scenariusz.edytor_suma = "niezgodna" (suma po zapisie różni się), scenariusz.edytor_stan = "blad" (odczyt stanu kończy się błędem),
// scenariusz.edytor_sprawdzanie_s (odstęp sprawdzania zmiany pliku), scenariusz.wspolne = "blad" (przegląd kończy się błędem) albo "pusty" (bez katalogów).
const crypto = require("crypto");
const duzyStub = require("./stub-file-editor-chunked.cjs");

const HASLO = "haslo-testowe-1234";
const tokeny = new Map();
let numer = 0;
let ulubione = [];
let wyslane = [];

const sha = (tekst) => crypto.createHash("sha256").update(tekst, "utf8").digest("hex");
const ochrona = (s) => (s.startsWith("/etc/") ? "etc" : (s.endsWith("/settings.json") ? "ustawienia" : null));
const nazwa = (s) => s.slice(s.lastIndexOf("/") + 1);

function zeruj() {
  duzyStub.zeruj();
  tokeny.clear();
  ulubione = [];
  wyslane = [];
}

function zapisMozliwy(s, scenariusz) {
  if (s === "/etc/tylko-odczyt.conf") return { mozliwy: false, powod: "prawa", opis: "Plik ma prawa tylko do odczytu (nikt nie ma prawa zapisu). Zmień prawa we Właściwościach, żeby go edytować." };
  if (s.startsWith("/srv/ro/")) return { mozliwy: false, powod: "system-plikow", opis: "System plików z tym plikiem jest zamontowany tylko do odczytu." };
  return { mozliwy: true, powod: null, opis: null };
}

function roznice(przed, po) {
  const a = przed.split("\n");
  const b = po.split("\n");
  if (a[a.length - 1] === "") a.pop();
  if (b[b.length - 1] === "") b.pop();
  let p = 0;
  while (p < Math.min(a.length, b.length) && a[p] === b[p]) p += 1;
  let k = 0;
  while (k < Math.min(a.length, b.length) - p && a[a.length - 1 - k] === b[b.length - 1 - k]) k += 1;
  const sa = a.slice(p, a.length - k);
  const sb = b.slice(p, b.length - k);
  if (!sa.length && !sb.length) return { tekst: "", dodane: 0, usuniete: 0, przyciete: false, separator_przed: "lf", separator_po: "lf", koniec_wiersza_przed: true, koniec_wiersza_po: true, bez_zmian: przed === po };
  const pierwszy = Math.max(0, p - 3);
  const przedKontekst = a.slice(pierwszy, p);
  const poKontekst = a.slice(a.length - k, a.length - k + 3);
  const wiersze = [`@@ -${pierwszy + 1},${przedKontekst.length + sa.length + poKontekst.length} +${pierwszy + 1},${przedKontekst.length + sb.length + poKontekst.length} @@`]
    .concat(przedKontekst.map((x) => " " + x), sa.map((x) => "-" + x), sb.map((x) => "+" + x), poKontekst.map((x) => " " + x));
  return { tekst: wiersze.join("\n"), dodane: sb.length, usuniete: sa.length, przyciete: false, separator_przed: przed.includes("\r\n") ? "crlf" : "lf", separator_po: po.includes("\r\n") ? "crlf" : "lf",
    koniec_wiersza_przed: przed.endsWith("\n") || !przed, koniec_wiersza_po: po.endsWith("\n") || !po, bez_zmian: false };
}

function kontrola(s, tresc) {
  // Jak w stub-tools.cjs: podwójny nawias klamrowy to błąd składni (plik YAML) w wierszu, w którym stoi.
  if (tresc.includes("{{")) return { rodzaj: "yaml", ok: false, komunikat: "niezamknięty nawias klamrowy", wiersz: tresc.split("\n").findIndex((w) => w.includes("{{")) + 1 };
  if (/\.json$/.test(s)) {
    try { JSON.parse(tresc); return { rodzaj: "json", ok: true }; } catch (blad) {
      const m = /position (\d+)/.exec(blad.message);
      const wiersz = m ? tresc.slice(0, Number(m[1])).split("\n").length : 1;
      return { rodzaj: "json", ok: false, komunikat: blad.message.slice(0, 120), wiersz, kolumna: 1 };
    }
  }
  return { rodzaj: null, ok: true };
}

function formatuj(s, tresc) {
  if (/\.json$/.test(s)) {
    try {
      const nowa = JSON.stringify(JSON.parse(tresc), null, 2) + "\n";
      return { rodzaj: "json", tresc: nowa, zmieniono: nowa !== tresc, blad: null, pominieta: null };
    } catch (blad) {
      const m = /position (\d+)/.exec(blad.message);
      return { rodzaj: "json", tresc, zmieniono: false, blad: { komunikat: blad.message.slice(0, 120), wiersz: m ? tresc.slice(0, Number(m[1])).split("\n").length : 1, kolumna: 1 }, pominieta: null };
    }
  }
  if (/\.ya?ml$/.test(s)) {
    const nowa = tresc.split("\n").map((w) => w.replace(/[ \t]+$/, "")).join("\n").replace(/\n+$/, "\n");
    return { rodzaj: "yaml", tresc: nowa, zmieniono: nowa !== tresc, blad: null, pominieta: null };
  }
  return { rodzaj: null, tresc, zmieniono: false, blad: null, pominieta: null };
}

function obsluzEdytor(zadanie, wynik, adres, cialo, pomocnicy) {
  const { odpowiedz, licznik, scenariusz } = pomocnicy;
  const pliki = pomocnicy.pliki();
  const czasPliku = pomocnicy.czasPliku;
  licznik.edytor = licznik.edytor || { stan: 0, przygotuj: 0, zapisz: 0, formatuj: 0, zapisy: [] };
  const l = licznik.edytor;
  const s = cialo && cialo.sciezka;
  const wersja = (sciezka) => (typeof pliki.pliki[sciezka] === "string" ? String(czasPliku[sciezka] || 1) : null);
  if (adres === "/api/file-editor/state") {
    l.stan += 1;
    if (duzyStub.ma(s)) {
      const duzy = duzyStub.plik(s);
      const odp = { ok: true, sciezka: s, istnieje: true, zmieniono_ns: String(duzy.wersja), rozmiar: duzy.buf.length, suma: null, zapis: { mozliwy: true, powod: null, opis: null }, ochrona: ochrona(s),
        wymaga_hasla: ochrona(s) !== null, sprawdzanie_s: scenariusz.edytor_sprawdzanie_s || 15 };
      odp.zmienione = "zmieniono_ns" in cialo ? cialo.zmieniono_ns !== odp.zmieniono_ns : null;
      return odpowiedz(zadanie, wynik, 200, odp) || true;
    }
    if (scenariusz.edytor_stan === "blad") return odpowiedz(zadanie, wynik, 502, { ok: false, kod: "program-przestarzaly", komunikat: "Na serwerze danaco-nexus jest starsza wersja programu, która nie zna tej operacji." }) || true;
    const istnieje = typeof pliki.pliki[s] === "string";
    const odp = { ok: true, sciezka: s, istnieje, zmieniono_ns: wersja(s), rozmiar: istnieje ? pliki.pliki[s].length : null, suma: istnieje ? sha(pliki.pliki[s]) : null, zapis: zapisMozliwy(s, scenariusz),
      ochrona: ochrona(s), wymaga_hasla: ochrona(s) !== null, sprawdzanie_s: scenariusz.edytor_sprawdzanie_s || 15 };
    odp.zmienione = "zmieniono_ns" in cialo ? cialo.zmieniono_ns !== odp.zmieniono_ns : null;
    return odpowiedz(zadanie, wynik, 200, odp) || true;
  }
  if (adres === "/api/file-editor/prepare") {
    l.przygotuj += 1;
    const istnieje = typeof pliki.pliki[s] === "string";
    const przed = istnieje ? pliki.pliki[s] : "";
    const konflikt = cialo.zmieniono_ns !== wersja(s);
    const r = roznice(przed, cialo.tresc);
    const k = kontrola(s, cialo.tresc);
    const chroniony = ochrona(s) !== null;
    const odp = { ok: true, sciezka: s, istnieje, zmieniono_ns: wersja(s), konflikt, suma_przed: istnieje ? sha(przed) : null, suma_po: sha(cialo.tresc), rozmiar_przed: istnieje ? przed.length : null,
      rozmiar_po: cialo.tresc.length, roznice: r, zapis: zapisMozliwy(s, scenariusz), ochrona: ochrona(s), kopia_mozliwa: !s.startsWith("/srv/bezkosza/"), krytyczny: s.startsWith("/etc/sudoers") ? "sudoers" : null,
      kontrola: k, wymaga_hasla: chroniony, ostrzezenia: [], ryzyko: chroniony || k.ok === false ? "wysokie" : "niskie", token: null, wygasa_s: 0 };
    if (odp.krytyczny) odp.ostrzezenia.push("Plik wpływa na działanie serwera: przed podmianą zmiana zostanie sprawdzona programem narzędziowym, a błędna będzie odrzucona.");
    if (chroniony) odp.ostrzezenia.push("Plik jest chroniony: zapis wymaga ponownego podania hasła.");
    if (!odp.kopia_mozliwa && istnieje) odp.ostrzezenia.push("Poprzedniej wersji nie da się odłożyć do kosza na tym serwerze, więc zapis bez wyraźnej zgody zostanie wstrzymany.");
    if (k.ok === false) odp.ostrzezenia.push("Kontrola składni zgłosiła błąd: program, który czyta ten plik, może go nie wczytać.");
    if (!konflikt && odp.zapis.mozliwy && !r.bez_zmian) {
      const token = "token-zapisu-" + (++numer);
      tokeny.set(token, { sciezka: s, wersja: cialo.zmieniono_ns, suma: odp.suma_po, chroniony });
      odp.token = token;
      odp.wygasa_s = 600;
    }
    return odpowiedz(zadanie, wynik, 200, odp) || true;
  }
  if (adres === "/api/file-editor/save") {
    l.zapisz += 1;
    const podglad = tokeny.get(cialo.token);
    if (!podglad || podglad.sciezka !== s || podglad.suma !== sha(cialo.tresc)) {
      return odpowiedz(zadanie, wynik, 403, { ok: false, kod: "token-niewazny", komunikat: "Podgląd zapisu wygasł albo dotyczy innego pliku. Sprawdź zmiany jeszcze raz." }) || true;
    }
    if (podglad.chroniony) {
      if (typeof cialo.haslo !== "string") return odpowiedz(zadanie, wynik, 403, { ok: false, kod: "haslo-wymagane", komunikat: "Ten plik jest chroniony, więc zapis wymaga ponownego podania hasła Danaco Official." }) || true;
      if (cialo.haslo !== HASLO) return odpowiedz(zadanie, wynik, 403, { ok: false, kod: "zle-haslo", komunikat: "Nieprawidłowe hasło." }) || true;
    }
    tokeny.delete(cialo.token);
    licznik.proby = (licznik.proby || 0) + 1;
    if (s.startsWith("/etc/sudoers") && /BŁĄD/.test(cialo.tresc)) {
      return odpowiedz(zadanie, wynik, 422, { ok: false, kod: "walidacja-nieudana", komunikat: "Program visudo odrzucił zmianę (kod 1); plik nie został zapisany.\n/tmp/sudoers: błąd składni w wierszu 1" }) || true;
    }
    if (podglad.wersja !== wersja(s)) return odpowiedz(zadanie, wynik, 409, { ok: false, kod: "plik-zmieniony", komunikat: "Plik zmienił się po otwarciu. Otwórz go ponownie, żeby nie nadpisać zmian." }) || true;
    const nowy = typeof pliki.pliki[s] !== "string";
    const sumaPrzed = nowy ? null : sha(pliki.pliki[s]);
    pliki.pliki[s] = cialo.tresc;
    czasPliku[s] = (czasPliku[s] || 1) + 1;
    const katalog = s.slice(0, s.lastIndexOf("/")) || "/";
    if (nowy && Array.isArray(pliki[katalog]) && !pliki[katalog].includes(nazwa(s))) pliki[katalog].push(nazwa(s));
    licznik.zapis = { serwer: cialo.serwer, sciezka: s, tresc: cialo.tresc, zmieniono_ns: podglad.wersja, haslo_podane: typeof cialo.haslo === "string", bez_kopii: cialo.bez_kopii === true };
    l.zapisy.push(licznik.zapis);
    const niezgodna = scenariusz.edytor_suma === "niezgodna";
    return odpowiedz(zadanie, wynik, 200, { ok: true, sciezka: s, zmieniono_ns: String(czasPliku[s]), rozmiar: cialo.tresc.length, suma: niezgodna ? sha(cialo.tresc + "x") : sha(cialo.tresc), suma_oczekiwana: sha(cialo.tresc),
      suma_zgodna: !niezgodna, suma_przed: sumaPrzed, kopia: nowy || cialo.bez_kopii ? null : { w_koszu: true, nazwa: nazwa(s) + ".poprzednia-20261021-123045", suma: sumaPrzed },
      kopia_pominieta: !nowy && cialo.bez_kopii === true, nowy }) || true;
  }
  if (adres === "/api/file-editor/format") {
    l.formatuj += 1;
    return odpowiedz(zadanie, wynik, 200, Object.assign({ ok: true }, formatuj(s, cialo.tresc))) || true;
  }
  return false;
}

const KATALOGI = [
  { id: "skrzynka", nazwa: "Skrzynka plików", serwer: "danaco-server", sciezka: "/srv/wspolne" },
  { id: "nexus", nazwa: "Materiały nexusa", serwer: "danaco-nexus", sciezka: "/srv/materialy" },
];

function zawartoscWspolna(pliki) {
  const wynik = {};
  for (const [s, tresc] of Object.entries(pliki.pliki)) {
    for (const k of KATALOGI) if (typeof tresc === "string" && (s === k.sciezka || s.startsWith(k.sciezka + "/"))) wynik[s] = { katalog: k, tresc };
  }
  return wynik;
}

function obsluzWspolne(zadanie, wynik, adres, cialo, pomocnicy) {
  const { odpowiedz, scenariusz } = pomocnicy;
  const pliki = pomocnicy.pliki();
  const wspolne = zawartoscWspolna(pliki);
  if (adres === "/api/shared-files/overview") {
    if (scenariusz.wspolne === "blad") return odpowiedz(zadanie, wynik, 502, { ok: false, kod: "blad-wykonania", komunikat: "Nie udało się odczytać repozytorium plików." }) || true;
    const katalogi = scenariusz.wspolne === "pusty" ? [] : KATALOGI.map((k) => {
      const wpisy = Object.entries(wspolne).filter(([, w]) => w.katalog.id === k.id);
      if (k.id === "nexus" && scenariusz.wspolne_nexus === "niedostepny") {
        return Object.assign({ istnieje: false, plikow: null, katalogow: null, rozmiar: null, zmieniono: null, blad: { kod: "serwer-niedostepny", komunikat: "Brak połączenia SSH z serwerem danaco-nexus." } }, k);
      }
      return Object.assign({ istnieje: true, plikow: wpisy.length, katalogow: 1, rozmiar: wpisy.reduce((suma, [, w]) => suma + w.tresc.length, 0), zmieniono: "2026-10-20T10:00:00Z", blad: null }, k);
    });
    const ul = ulubione.map((u) => {
      const istnieje = typeof pliki.pliki[u.sciezka] === "string";
      return Object.assign({ nazwa: nazwa(u.sciezka), katalog: (KATALOGI.find((k) => k.serwer === u.serwer && u.sciezka.startsWith(k.sciezka + "/")) || {}).id || null, istnieje,
        rozmiar: istnieje ? pliki.pliki[u.sciezka].length : null, zmieniono: istnieje ? "2026-10-20T10:00:00Z" : null, typ: istnieje ? "plik" : null }, u);
    });
    return odpowiedz(zadanie, wynik, 200, { ok: true, katalogi, limit_wysylania_b: 5 * 1024 * 1024, ulubione: ul }) || true;
  }
  if (adres === "/api/shared-files/search") {
    const q = (cialo.zapytanie || "").trim().toLowerCase();
    if (!q) return odpowiedz(zadanie, wynik, 400, { ok: false, kod: "dane-niepoprawne", komunikat: "Wpisz, czego szukać (do 200 znaków)." }) || true;
    const tryb = cialo.tryb || "oba";
    const wyniki = [];
    for (const [s, w] of Object.entries(wspolne)) {
      if (cialo.katalog && w.katalog.id !== cialo.katalog) continue;
      const dopasowanie = [];
      const fragmenty = [];
      if (tryb !== "tresc" && nazwa(s).toLowerCase().includes(q)) dopasowanie.push("nazwa");
      if (tryb !== "nazwa") w.tresc.split("\n").forEach((wiersz, i) => { if (wiersz.toLowerCase().includes(q) && fragmenty.length < 3) fragmenty.push({ wiersz: i + 1, tekst: wiersz.trim() }); });
      if (fragmenty.length) dopasowanie.push("tresc");
      if (dopasowanie.length) wyniki.push({ sciezka: s, nazwa: nazwa(s), typ: "plik", rozmiar: w.tresc.length, zmieniono: "2026-10-20T10:00:00Z", dopasowanie, fragmenty, katalog: w.katalog.id, serwer: w.katalog.serwer });
    }
    return odpowiedz(zadanie, wynik, 200, { ok: true, zapytanie: cialo.zapytanie.trim(), tryb, wyniki, przerwane: false, bledy: [] }) || true;
  }
  if (adres === "/api/shared-files/favorite") {
    const k = KATALOGI.find((x) => x.serwer === cialo.serwer && typeof cialo.sciezka === "string" && cialo.sciezka.startsWith(x.sciezka + "/"));
    if (!k) return odpowiedz(zadanie, wynik, 403, { ok: false, kod: "sciezka-chroniona", komunikat: "Do ulubionych można dodać tylko plik albo katalog wewnątrz katalogu repozytorium plików." }) || true;
    ulubione = ulubione.filter((u) => !(u.serwer === cialo.serwer && u.sciezka === cialo.sciezka));
    if (cialo.ulubiony) ulubione.push({ serwer: cialo.serwer, sciezka: cialo.sciezka, dodano: "2026-10-21T10:00:00Z" });
    return odpowiedz(zadanie, wynik, 200, { ok: true, serwer: cialo.serwer, sciezka: cialo.sciezka, ulubiony: cialo.ulubiony, liczba: ulubione.length }) || true;
  }
  return false;
}

// Wysyłanie do magazynu: POST /api/pliki/wyslij?...&wspolne=<id> (treść surowa); stub zapisuje plik w pamięci i zwraca odmowy jak usługa.
function obsluzWyslanie(zadanie, wynik, adres, cialo, tresc, pomocnicy) {
  const { odpowiedz, licznik } = pomocnicy;
  if (adres !== "/api/pliki/wyslij" || zadanie.method !== "POST") return false;
  const q = new URLSearchParams(zadanie.url.split("?")[1] || "");
  const id = q.get("wspolne");
  if (!id) return false;
  const pliki = pomocnicy.pliki();
  const k = KATALOGI.find((x) => x.id === id);
  const katalog = q.get("katalog") || "";
  const dlugosc = Number(zadanie.headers["content-length"] || 0);
  licznik.wyslaneWspolne = (licznik.wyslaneWspolne || []).concat([{ id, katalog, nazwa: q.get("nazwa"), nadpisz: q.get("nadpisz"), dlugosc }]);
  if (!k || q.get("serwer") !== k.serwer || !(katalog === k.sciezka || katalog.startsWith(k.sciezka + "/"))) return odpowiedz(zadanie, wynik, 403, { ok: false, kod: "sciezka-chroniona", komunikat: "Pliki do repozytorium plików można wysyłać tylko do jego katalogów." }) || true;
  if (dlugosc > 5 * 1024 * 1024) return odpowiedz(zadanie, wynik, 413, { ok: false, kod: "za-duzy", komunikat: "Plik jest za duży do repozytorium plików (limit 5 MiB)." }) || true;
  const s = katalog + "/" + q.get("nazwa");
  if (typeof pliki.pliki[s] === "string") return odpowiedz(zadanie, wynik, 409, { ok: false, kod: "istnieje", komunikat: s + " już istnieje." }) || true;
  pliki.pliki[s] = tresc ? tresc.toString("utf8") : "";
  wyslane.push(s);
  return odpowiedz(zadanie, wynik, 200, { ok: true, sciezka: s, rozmiar: dlugosc }) || true;
}

function obsluz(zadanie, wynik, adres, cialo, tresc, pomocnicy) {
  if (adres.startsWith("/api/file-editor/chunked/")) return duzyStub.obsluz(zadanie, wynik, adres, cialo, tresc, pomocnicy);
  if (adres.startsWith("/api/file-editor/")) return obsluzEdytor(zadanie, wynik, adres, cialo, pomocnicy);
  if (adres.startsWith("/api/shared-files/")) return obsluzWspolne(zadanie, wynik, adres, cialo, pomocnicy);
  return obsluzWyslanie(zadanie, wynik, adres, cialo, tresc, pomocnicy);
}

module.exports = { obsluz, zeruj, HASLO, KATALOGI, roznice, duzy: duzyStub };
