// Asystent w serwerze próbnym API: stan, strumień odpowiedzi (text/event-stream), zatrzymanie, rozpoznawanie i synteza mowy.
// Wariant odpowiedzi wybiera scenariusz.asystent_odpowiedz: zwykla, dluga (strumień trwa, dopóki strona go nie przerwie), blad,
// zajety, wygasla; scenariusz.asystent: ok, niedostepny (domyślnie, żeby pozostałe scenariusze strony nie widziały asystenta), bez-mowy; scenariusz.asystent_mowa: blad;
// scenariusz.asystent_rozpoznawanie: wolne (rozpoznawanie odpowiada po 3 s).
// Krótki poprawny plik WAV (mono, 8 kHz, 16 bitów) z ciszą, żeby przeglądarka go odtworzyła i zakończyła zdarzeniem „ended”.
function cisza(ms) {
  const probki = Math.round(8 * ms);
  const naglowek = Buffer.alloc(44);
  naglowek.write("RIFF", 0); naglowek.writeUInt32LE(36 + probki * 2, 4); naglowek.write("WAVEfmt ", 8); naglowek.writeUInt32LE(16, 16);
  naglowek.writeUInt16LE(1, 20); naglowek.writeUInt16LE(1, 22); naglowek.writeUInt32LE(8000, 24); naglowek.writeUInt32LE(16000, 28);
  naglowek.writeUInt16LE(2, 32); naglowek.writeUInt16LE(16, 34); naglowek.write("data", 36); naglowek.writeUInt32LE(probki * 2, 40);
  return Buffer.concat([naglowek, Buffer.alloc(probki * 2)]);
}
const CISZA_WAV = cisza(200);

function nowyLicznik() {
  return { zapytania: [], zatrzymano: 0, przerwano: 0, rozpoznane: [], mowa: [], stan: 0 };
}

function stanAsystenta(scenariusz) {
  const dostepny = scenariusz.asystent === "ok" || scenariusz.asystent === "bez-mowy";
  const mowa = dostepny && scenariusz.asystent !== "bez-mowy";
  return {
    ok: true, dostepny, powod: dostepny ? null : "Asystent nie jest włączony na tym serwerze.", aktywny: false, model: "claude-sonnet-5",
    konta: [{ nazwa: "konto-1", odpoczywa_do: null, limit: { rodzaj: "seven_day", status: "allowed_warning", uzycie_proc: 97, reset: null } }, { nazwa: "konto-2", odpoczywa_do: null, limit: null }],
    ostatnie_konto: "konto-1", mowa: { rozpoznawanie: mowa, synteza: mowa },
    limity: { pytanie: 4000, tekst_ekranu: 14000, nagranie_b: 7000000, tekst_mowy: 1200 },
  };
}

function zdarzenie(wynik, dane) {
  wynik.write("data: " + JSON.stringify(dane) + "\n\n");
}

function strumien(zadanie, wynik, naglowki, scenariusz, licznik, cialo) {
  wynik.writeHead(200, Object.assign(naglowki(zadanie), { "Content-Type": "text/event-stream; charset=utf-8", "Cache-Control": "no-store" }));
  let zamkniete = false;
  // Zamknięcie odpowiedzi, a nie żądania: w Node żądanie zgłasza „close“ zaraz po odczytaniu treści, a nie przy zerwaniu połączenia.
  wynik.on("close", () => { if (!zamkniete) { zamkniete = true; licznik.przerwano += 1; } });
  const opoznione = (ms, dzialanie) => setTimeout(() => { if (!zamkniete) dzialanie(); }, ms);
  zdarzenie(wynik, { typ: "start", rozmowa: cialo.rozmowa || "0123456789abcdef" });
  zdarzenie(wynik, { typ: "konto", nazwa: "konto-1" });
  zdarzenie(wynik, { typ: "limit", rodzaj: "seven_day", status: "allowed_warning", uzycie_proc: 97, reset: null });
  if (scenariusz.asystent_odpowiedz === "dluga") {
    let n = 0;
    const zegar = setInterval(() => {
      if (zamkniete) { clearInterval(zegar); return; }
      n += 1;
      zdarzenie(wynik, { typ: "tekst", t: "Sprawdzam dalej " + n + ". " });
    }, 120);
    return;
  }
  opoznione(20, () => zdarzenie(wynik, { typ: "narzedzie", opis: "Sprawdzam w systemie: systemctl status danaco-caddy" }));
  if (scenariusz.asystent_odpowiedz === "blad") {
    opoznione(60, () => { zdarzenie(wynik, { typ: "blad", kod: "blad-asystenta", komunikat: "Asystent nie dokończył odpowiedzi." }); zamkniete = true; wynik.end(); });
    return;
  }
  opoznione(60, () => zdarzenie(wynik, { typ: "tekst", t: "Usługa **Caddy** działa, ale ma `4` ponowne uruchomienia.\n\n- pierwszy punkt\n- drugi punkt\n\n" }));
  opoznione(100, () => zdarzenie(wynik, { typ: "tekst", t: "Proponuję ją uruchomić ponownie.\n```akcja\n{\"serwer\":" }));
  opoznione(140, () => {
    zdarzenie(wynik, {
      typ: "koniec", konto: "konto-1",
      tekst: "Usługa **Caddy** działa, ale ma `4` ponowne uruchomienia.\n\n- pierwszy punkt\n- drugi punkt\n\nProponuję ją uruchomić ponownie. <b>to nie jest znacznik</b>",
      propozycje: [{ serwer: "danaco-nexus", akcja: "restart-uslugi", cel: { jednostka: "danaco-caddy.service" }, powod: "Usługa ma kilka niedawnych ponownych uruchomień." }],
    });
    zamkniete = true;
    wynik.end();
  });
}

// Zwraca true, gdy żądanie dotyczyło asystenta i zostało obsłużone.
function obsluz(zadanie, wynik, adres, cialo, tresc, pomocnicy) {
  const { odpowiedz, naglowki, scenariusz, licznik } = pomocnicy;
  if (!adres.startsWith("/api/asystent/")) return false;
  licznik.asystent = licznik.asystent || nowyLicznik();
  const l = licznik.asystent;
  if (scenariusz.sesja === "wygasla" || scenariusz.asystent_odpowiedz === "wygasla" && adres === "/api/asystent/zapytanie") {
    odpowiedz(zadanie, wynik, 401, { ok: false, kod: "sesja-wygasla", komunikat: "Zaloguj się, żeby zobaczyć stan serwerów." });
    return true;
  }
  switch (adres) {
    case "/api/asystent/stan":
      l.stan += 1;
      odpowiedz(zadanie, wynik, 200, stanAsystenta(scenariusz));
      return true;
    case "/api/asystent/zapytanie":
      l.zapytania.push({ pytanie: cialo && cialo.pytanie, rozmowa: cialo && cialo.rozmowa, glos: cialo && cialo.glos, ekran: cialo && cialo.ekran, autoryzacja: zadanie.headers.authorization || null });
      if (scenariusz.asystent_odpowiedz === "zajety") {
        odpowiedz(zadanie, wynik, 409, { ok: false, kod: "asystent-zajety", komunikat: "Asystent odpowiada jeszcze na poprzednie pytanie." });
        return true;
      }
      strumien(zadanie, wynik, naglowki, scenariusz, l, cialo || {});
      return true;
    case "/api/asystent/zatrzymaj":
      l.zatrzymano += 1;
      odpowiedz(zadanie, wynik, 200, { ok: true, zatrzymano: true });
      return true;
    case "/api/asystent/rozpoznaj":
      l.rozpoznane.push({ typ: zadanie.headers["content-type"], rozmiar: tresc.length });
      // Wariant „wolne” trzyma rozpoznawanie przez 3 s, żeby test zdążył nacisnąć „Zatrzymaj” w fazie „Przetwarzam”.
      setTimeout(() => odpowiedz(zadanie, wynik, 200, { ok: true, tekst: scenariusz.asystent_tekst || "Jak się ma serwer?" }), scenariusz.asystent_rozpoznawanie === "wolne" ? 3000 : 0);
      return true;
    case "/api/asystent/mowa":
      l.mowa.push(cialo && cialo.tekst);
      if (scenariusz.asystent_mowa === "blad") {
        odpowiedz(zadanie, wynik, 502, { ok: false, kod: "mowa-blad", komunikat: "Nie udało się przeczytać odpowiedzi na głos." });
        return true;
      }
      wynik.writeHead(200, Object.assign(naglowki(zadanie), { "Content-Type": "audio/wav", "Content-Length": CISZA_WAV.length }));
      wynik.end(CISZA_WAV);
      return true;
    default:
      return false;
  }
}

module.exports = { obsluz, nowyLicznik };
