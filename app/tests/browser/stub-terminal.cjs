// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Terminal w serwerze próbnym API: otwarcie, wyjście jako text/event-stream z numerami bajtów, wejście z położeniem, rozmiar i zamknięcie.
// Powłoka próbna rozumie: echo, stty size, kolory, duzo, exit; resztę odrzuca jak bash. Warianty: scenariusz.terminal_otwarcie: limit, wylaczony;
// katalog startowy z żądania (odmowy w KATALOGI_ODMOWY); scenariusz.terminal_wyjscie: zerwij-raz (pierwszy strumień zrywa połączenie po krótkiej chwili); scenariusz.sesja: wygasla.
const rejestry = new WeakMap();
// Katalogi startowe, których usługa nie przyjmuje (kod HTTP, kod odmowy i komunikat jak z operacji eksploratora katalog-terminala).
const KATALOGI_ODMOWY = {
  "/nie-ma": [404, "nie-ma", "Nie ma katalogu /nie-ma."],
  "/danaco-nexus/danaco-trash": [403, "kosz-tylko-odczyt", "Terminala nie otwiera się w koszu, bo kosz jest tylko do odczytu. Przywróć wpis albo otwórz terminal w innym katalogu."],
};
// Dowiązania: usługa odpowiada ścieżką rzeczywistą katalogu, a nie tą z odnośnika.
const KATALOGI_RZECZYWISTE = { "/srv/dowiazanie": "/srv/dane" };

function nowyLicznik() {
  return { otworz: [], wyjscie: [], wejscie: [], rozmiar: [], zamknij: [], zerwania: 0, numer: 0, starty: [] };
}

function zdarzenie(wynik, dane) {
  wynik.write("data: " + JSON.stringify(dane) + "\n\n");
}

function dopisz(t, tekst) {
  const bajty = Buffer.from(tekst, "utf8");
  const zdarzeniaDanych = { typ: "dane", o: t.bufor.length, b: bajty.toString("base64") };
  t.bufor = Buffer.concat([t.bufor, bajty]);
  for (const odbiorca of t.odbiorcy) zdarzenie(odbiorca, zdarzeniaDanych);
}

function zakoncz(t, powod, komunikat) {
  t.zamkniety = true;
  t.koniec = { typ: "koniec", powod, kod: powod === "zakonczony" ? 0 : null, komunikat };
  for (const odbiorca of t.odbiorcy) { zdarzenie(odbiorca, t.koniec); odbiorca.end(); }
  t.odbiorcy.clear();
}

function wykonaj(t, linia) {
  const polecenie = linia.trim();
  if (!polecenie) return "";
  if (polecenie.startsWith("echo ")) return polecenie.slice(5) + "\r\n";
  if (polecenie === "stty size") return t.wiersze + " " + t.kolumny + "\r\n";
  if (polecenie === "zapytanie") return "\x1b[c";
  if (polecenie === "kolory") return "\x1b[31mczerwony\x1b[0m \x1b[38;2;20;60;160mrgb\x1b[0m \x1b[48;5;196mtlo\x1b[0m\r\n";
  if (polecenie === "duzo") return Array.from({ length: 300 }, (_, i) => "wiersz " + (i + 1)).join("\r\n") + "\r\n";
  if (polecenie === "exit") { zakoncz(t, "zakonczony", "Powłoka zakończyła pracę."); return null; }
  return "-bash: " + polecenie.split(" ")[0] + ": polecenie nie istnieje\r\n";
}

function przetworzWejscie(t, tekst) {
  for (const znak of tekst) {
    if (t.zamkniety) return;
    if (znak === "\r") {
      dopisz(t, "\r\n");
      const odpowiedz = wykonaj(t, t.linia);
      t.linia = "";
      if (odpowiedz === null) return;
      dopisz(t, odpowiedz + "$ ");
    } else if (znak === "\x03") {
      t.linia = "";
      dopisz(t, "^C\r\n$ ");
    } else if (znak === "\x7f") {
      if (t.linia.length) { t.linia = t.linia.slice(0, -1); dopisz(t, "\b \b"); }
    } else if (znak >= " ") {
      t.linia += znak;
      dopisz(t, znak);
    }
  }
}

function strumien(zadanie, wynik, naglowki, scenariusz, licznik, t, od) {
  wynik.writeHead(200, Object.assign(naglowki(zadanie), { "Content-Type": "text/event-stream; charset=utf-8", "Cache-Control": "no-store" }));
  for (const stary of t.odbiorcy) { zdarzenie(stary, { typ: "zastapiony" }); stary.end(); }
  t.odbiorcy.clear();
  const poczatek = Math.min(od, t.bufor.length);
  const rozpocznij = () => {
    licznik.numer = (licznik.numer || 0) + 1;
    licznik.starty.push(licznik.numer);
    zdarzenie(wynik, { typ: "start", id: t.id, od: poczatek, luka: false, wejscie: t.przyjete, do: t.bufor.length });
    if (poczatek < t.bufor.length) zdarzenie(wynik, { typ: "dane", o: poczatek, b: t.bufor.subarray(poczatek).toString("base64") });
    if (t.koniec) { zdarzenie(wynik, t.koniec); wynik.end(); return; }
    t.odbiorcy.add(wynik);
    wynik.on("close", () => t.odbiorcy.delete(wynik));
  };
  if (scenariusz.terminal_wyjscie === "opozniony") setTimeout(rozpocznij, 1200); else rozpocznij();
  if (scenariusz.terminal_wyjscie === "zerwij-raz" && !t.zerwano) {
    t.zerwano = true;
    setTimeout(() => { licznik.zerwania += 1; zadanie.socket.destroy(); }, 600);
  }
}

// Zwraca true, gdy żądanie dotyczyło terminala i zostało obsłużone.
function obsluz(zadanie, wynik, adres, cialo, tresc, pomocnicy) {
  const { odpowiedz, naglowki, scenariusz, licznik } = pomocnicy;
  if (!adres.startsWith("/api/terminal/")) return false;
  licznik.terminal = licznik.terminal || nowyLicznik();
  const l = licznik.terminal;
  if (!rejestry.has(l)) rejestry.set(l, new Map());
  const terminale = rejestry.get(l);
  if (scenariusz.sesja === "wygasla") {
    odpowiedz(zadanie, wynik, 401, { ok: false, kod: "sesja-wygasla", komunikat: "Zaloguj się, żeby zobaczyć stan serwerów." });
    return true;
  }
  const c = cialo || {};
  if (adres === "/api/terminal/otworz") {
    l.otworz.push({ serwer: c.serwer, kolumny: c.kolumny, wiersze: c.wiersze, katalog: c.katalog === undefined ? null : c.katalog, autoryzacja: zadanie.headers.authorization || null });
    if (typeof c.katalog === "string" && KATALOGI_ODMOWY[c.katalog]) {
      odpowiedz(zadanie, wynik, KATALOGI_ODMOWY[c.katalog][0], { ok: false, kod: KATALOGI_ODMOWY[c.katalog][1], komunikat: KATALOGI_ODMOWY[c.katalog][2] });
      return true;
    }
    if (scenariusz.terminal_otwarcie === "limit") {
      odpowiedz(zadanie, wynik, 429, { ok: false, kod: "terminal-limit", komunikat: "W tej sesji działają już 3 terminale. Zamknij któryś i spróbuj jeszcze raz." });
      return true;
    }
    if (scenariusz.terminal_otwarcie === "wylaczony") {
      odpowiedz(zadanie, wynik, 409, { ok: false, kod: "serwer-wylaczony", komunikat: "Serwer jest oznaczony jako wyłączony, więc terminal jest niedostępny." });
      return true;
    }
    const identyfikator = String(terminale.size + 1).padStart(32, "0");
    const t = { id: identyfikator, serwer: c.serwer, kolumny: c.kolumny, wiersze: c.wiersze, bufor: Buffer.alloc(0), odbiorcy: new Set(), przyjete: 0, linia: "", zamkniety: false, koniec: null, zerwano: false };
    terminale.set(identyfikator, t);
    const katalogStartowy = typeof c.katalog === "string" ? KATALOGI_RZECZYWISTE[c.katalog] || c.katalog : null;
    dopisz(t, "Powłoka próbna na " + c.serwer + " (Zażółć gęślą jaźń)\x1b[c\r\n" + (katalogStartowy ? "Katalog: " + katalogStartowy + "\r\n" : "") + "$ ");
    odpowiedz(zadanie, wynik, 200, { ok: true, id: identyfikator, serwer: c.serwer, katalog: katalogStartowy, bezczynnosc_s: 3600, ponowne_polaczenie_s: 120, maks_czas_s: 43200 });
    return true;
  }
  const t = terminale.get(c.id);
  if (!t) {
    odpowiedz(zadanie, wynik, 404, { ok: false, kod: "terminal-nieznany", komunikat: "Tego terminala już nie ma. Otwórz nowy." });
    return true;
  }
  switch (adres) {
    case "/api/terminal/wyjscie":
      l.wyjscie.push({ id: c.id, od: c.od });
      strumien(zadanie, wynik, naglowki, scenariusz, l, t, c.od || 0);
      return true;
    case "/api/terminal/wejscie": {
      const surowe = Buffer.from(String(c.d || ""), "base64");
      if (c.o > t.przyjete) {
        odpowiedz(zadanie, wynik, 400, { ok: false, kod: "zle-zadanie", komunikat: "Brakuje wcześniejszych znaków wejścia." });
        return true;
      }
      if (scenariusz.terminal_wejscie === "zapchane" && !surowe.includes(3)) {
        l.odrzucone = (l.odrzucone || 0) + 1;
        odpowiedz(zadanie, wynik, 409, { ok: false, kod: "terminal-zajety", komunikat: "Terminal nie przyjmuje znaków.", przyjete: t.przyjete });
        return true;
      }
      l.numer = (l.numer || 0) + 1;
      l.wejscie.push({ o: c.o, tekst: surowe.toString("utf8"), n: l.numer });
      const nowe = surowe.subarray(t.przyjete - c.o);
      t.przyjete += nowe.length;
      przetworzWejscie(t, nowe.toString("utf8"));
      odpowiedz(zadanie, wynik, 200, { ok: true, przyjete: t.przyjete });
      return true;
    }
    case "/api/terminal/rozmiar":
      l.rozmiar.push({ kolumny: c.kolumny, wiersze: c.wiersze });
      t.kolumny = c.kolumny;
      t.wiersze = c.wiersze;
      odpowiedz(zadanie, wynik, 200, { ok: true });
      return true;
    case "/api/terminal/zamknij":
      l.zamknij.push({ id: c.id });
      zakoncz(t, "uzytkownik", "Terminal został zamknięty.");
      odpowiedz(zadanie, wynik, 200, { ok: true });
      return true;
    default:
      return false;
  }
}

module.exports = { obsluz, nowyLicznik };
