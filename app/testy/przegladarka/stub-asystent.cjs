// Asystent w serwerze próbnym API: stan, strumień odpowiedzi (text/event-stream), zatrzymanie, rozpoznawanie i synteza mowy.
// Wariant odpowiedzi wybiera scenariusz.asystent_odpowiedz: zwykla, praca (wtrącenia modelu między narzędziami i szybka odpowiedź), dluga-tresc (wtrącenia i odpowiedź na kilka tysięcy znaków z Markdownem, adresami i kodem), wolna (narzędzia bez tekstu, pierwszy tekst po 5,5 s),
// dluga (strumień trwa, dopóki strona go nie przerwie), blad, zajety, wygasla; scenariusz.asystent: ok, niedostepny (domyślnie, żeby pozostałe scenariusze strony
// nie widziały asystenta), bez-mowy; scenariusz.asystent_mowa: blad; scenariusz.asystent_dlugosc_mowy_ms: długość dźwięku jednego zdania (domyślnie 200);
// scenariusz.asystent_rozpoznawanie: wolne (rozpoznawanie odpowiada po 3 s); scenariusz.asystent_plik: za-duzy (odmowa 413); scenariusz.asystent_glosy: brak.
// Historia rozmów jak w usłudze: pytanie i zakończona odpowiedź (`koniec` albo `blad`) trafiają do licznik.asystent.historia, a GET /api/asystent/rozmowa ją oddaje.
// Krótki poprawny plik WAV (mono, 8 kHz, 16 bitów) z ciszą, żeby przeglądarka go odtworzyła i zakończyła zdarzeniem „ended”.
function cisza(ms) {
  const probki = Math.round(8 * ms);
  const naglowek = Buffer.alloc(44);
  naglowek.write("RIFF", 0); naglowek.writeUInt32LE(36 + probki * 2, 4); naglowek.write("WAVEfmt ", 8); naglowek.writeUInt32LE(16, 16);
  naglowek.writeUInt16LE(1, 20); naglowek.writeUInt16LE(1, 22); naglowek.writeUInt32LE(8000, 24); naglowek.writeUInt32LE(16000, 28);
  naglowek.writeUInt16LE(2, 32); naglowek.writeUInt16LE(16, 34); naglowek.write("data", 36); naglowek.writeUInt32LE(probki * 2, 40);
  return Buffer.concat([naglowek, Buffer.alloc(probki * 2)]);
}
const dzwiekZdania = (scenariusz) => cisza(Number(scenariusz.asystent_dlugosc_mowy_ms) || 200);
const GLOSY_PROBNE = [
  { id: "google:pl-PL-Chirp3-HD-Achernar", nazwa: "Achernar (kobieta)" }, { id: "google:pl-PL-Chirp3-HD-Aoede", nazwa: "Aoede (kobieta)" },
  { id: "lokalny:pl_PL-gosia-medium", nazwa: "Gosia (lokalny)" },
];

function nowyLicznik() {
  return { zapytania: [], zatrzymano: 0, przerwano: 0, rozpoznane: [], mowa: [], stan: 0, glosy: 0, pliki: [], historia: {}, odczytyRozmow: [] };
}

function stanAsystenta(scenariusz) {
  const dostepny = scenariusz.asystent === "ok" || scenariusz.asystent === "bez-mowy";
  const mowa = dostepny && scenariusz.asystent !== "bez-mowy";
  return {
    ok: true, dostepny, powod: dostepny ? null : "Asystent nie jest włączony na tym serwerze.", aktywny: false, model: "claude-opus-5-5",
    konta: [{ nazwa: "konto-1", odpoczywa_do: null, limit: { rodzaj: "seven_day", status: "allowed_warning", uzycie_proc: 97, reset: null } }, { nazwa: "konto-2", odpoczywa_do: null, limit: null }],
    ostatnie_konto: "konto-1", mowa: { rozpoznawanie: mowa, synteza: mowa, google: mowa },
    limity: { pytanie: 4000, tekst_ekranu: 14000, nagranie_b: 7000000, tekst_mowy: 1200 },
  };
}

function zdarzenie(wynik, dane) {
  wynik.write("data: " + JSON.stringify(dane) + "\n\n");
  if (wynik.historia && (dane.typ === "koniec" || dane.typ === "blad")) {
    wynik.historia.push({ rola: "asystent", tekst: dane.tekst || "", wtracenia: [], kroki: [], propozycje: dane.propozycje || [], blad: dane.komunikat || null, kod: dane.kod || null });
  }
}

function strumien(zadanie, wynik, naglowki, scenariusz, licznik, cialo) {
  wynik.writeHead(200, Object.assign(naglowki(zadanie), { "Content-Type": "text/event-stream; charset=utf-8", "Cache-Control": "no-store" }));
  const rozmowa = cialo.rozmowa && licznik.historia[cialo.rozmowa] ? cialo.rozmowa : "0123456789abcdef";
  licznik.historia[rozmowa] = licznik.historia[rozmowa] || [];
  licznik.historia[rozmowa].push({ rola: "uzytkownik", tekst: cialo.pytanie || "", zalaczniki: cialo.zalaczniki || [] });
  wynik.historia = licznik.historia[rozmowa];
  let zamkniete = false;
  // Zamknięcie odpowiedzi, a nie żądania: w Node żądanie zgłasza „close“ zaraz po odczytaniu treści, a nie przy zerwaniu połączenia.
  wynik.on("close", () => { if (!zamkniete) { zamkniete = true; licznik.przerwano += 1; } });
  const opoznione = (ms, dzialanie) => setTimeout(() => { if (!zamkniete) dzialanie(); }, ms);
  zdarzenie(wynik, { typ: "start", rozmowa });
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
  if (scenariusz.asystent_odpowiedz === "praca") {
    // Wtrącenia modelu między narzędziami (jak na czacie): zdanie, narzędzie, zdanie, narzędzie, odpowiedź.
    opoznione(100, () => zdarzenie(wynik, { typ: "tekst", t: "Sprawdzam dzienniki usługi Caddy, bo brama zgłasza błąd. " }));
    opoznione(150, () => zdarzenie(wynik, { typ: "narzedzie", opis: "Sprawdzam dzienniki: sudo journalctl -u danaco-caddy -n 100" }));
    opoznione(300, () => zdarzenie(wynik, { typ: "tekst", t: "Dziennik pokazuje błąd połączenia, sprawdzam stan usługi. " }));
    opoznione(350, () => zdarzenie(wynik, { typ: "narzedzie", opis: "Sprawdzam usługi: ssh danaco-server 'systemctl status caddy'" }));
    opoznione(500, () => zdarzenie(wynik, { typ: "tekst", t: "Caddy ma tymczasowe błędy połączenia z serwerem aplikacji. " }));
    opoznione(600, () => zdarzenie(wynik, { typ: "tekst", t: "Zrestartowałem ją i teraz działa poprawnie.\n" }));
    opoznione(700, () => { zdarzenie(wynik, { typ: "koniec", konto: "konto-1", tekst: "Caddy ma tymczasowe błędy połączenia z serwerem aplikacji. Zrestartowałem ją i teraz działa poprawnie.", propozycje: [] }); zamkniete = true; wynik.end(); });
    return;
  }
  if (scenariusz.asystent_odpowiedz === "dluga-tresc") {
    // Wtrącenia i długa odpowiedź z Markdownem, adresami, kodem, nazwami plików i blokiem akcji, strumieniowane małymi kawałkami.
    const wtracenia = ["Sprawdzam usługę **Caddy** w pliku `danaco_diagnostic.service`, bo brama zgłasza błąd. ", "Dziennik pokazuje błąd certyfikatu pod adresem https://diagnostyka.example.pl/stan, więc sprawdzam termin ważności. "];
    const akapit = "Certyfikat wygasł 3 października, a odnowienie przez `certbot_odnow` nie ruszyło, bo plik /etc/caddy/Caddyfile ma błąd w linii 12. ";
    const bezKropek = Array.from({ length: 150 }, (_, n) => "krok numer " + (n + 1)).join(", ");
    const odpowiedz = "## Podsumowanie\n\nZnalazłem trzy problemy:\n\n- Certyfikat wygasł 3 października 2026, godz. 14:05.\n- Plik /etc/caddy/Caddyfile ma błąd w linii 12.\n- Usługa danaco-caddy.service restartowała się 4 razy.\n\n"
      + "1. Najpierw odnowiłem certyfikat:\n\n```bash\nsudo systemctl restart danaco-caddy.service\njournalctl -u danaco-caddy -n 20 --no-pager\n```\n\n"
      + "Potem **dokumentacja** Caddy pod adresem https://caddyserver.com/docs/caddyfile potwierdziła składnię.\n\n" + akapit.repeat(12) + "\n\n" + bezKropek + ".\n\nWykonałem: sudo systemctl restart danaco-caddy.service, usługa działa.";
    const blok = "\n```akcja\n{\"serwer\":\"danaco-nexus\",\"akcja\":\"restart-uslugi\",\"cel\":{\"jednostka\":\"danaco-caddy.service\"},\"powod\":\"Test.\"}\n```";
    const kawalki = (tekst, od) => { for (let i = 0; i * 80 < tekst.length; i += 1) opoznione(od + i * 3, () => zdarzenie(wynik, { typ: "tekst", t: tekst.slice(i * 80, i * 80 + 80) })); return od + Math.ceil(tekst.length / 80) * 3; };
    opoznione(200, () => zdarzenie(wynik, { typ: "narzedzie", opis: "Czytam plik: /etc/caddy/Caddyfile" }));
    // Pierwsze wtrącenie przychodzi w dwóch kawałkach przerwanych po kropce wewnątrz nazwy pliku (nie może to dzielić zdania).
    const rozcieciePoKropce = wtracenia[0].indexOf("diagnostic.") + "diagnostic.".length;
    opoznione(100, () => zdarzenie(wynik, { typ: "tekst", t: wtracenia[0].slice(0, rozcieciePoKropce) }));
    opoznione(110, () => zdarzenie(wynik, { typ: "tekst", t: wtracenia[0].slice(rozcieciePoKropce) }));
    opoznione(260, () => zdarzenie(wynik, { typ: "narzedzie", opis: "Sprawdzam dzienniki: sudo journalctl -u danaco-caddy -n 100" }));
    const po = kawalki(wtracenia[1], 280);
    opoznione(po + 40, () => zdarzenie(wynik, { typ: "narzedzie", opis: "Sprawdzam usługi: systemctl status danaco-caddy" }));
    const koniecKawalkow = kawalki(odpowiedz + blok, po + 80);
    opoznione(koniecKawalkow + 40, () => { zdarzenie(wynik, { typ: "koniec", konto: "konto-1", tekst: odpowiedz + blok, propozycje: [] }); zamkniete = true; wynik.end(); });
    return;
  }
  if (scenariusz.asystent_odpowiedz === "wolna") {
    opoznione(100, () => zdarzenie(wynik, { typ: "narzedzie", opis: "Sprawdzam dzienniki: sudo journalctl -u danaco-caddy -n 100" }));
    opoznione(300, () => zdarzenie(wynik, { typ: "narzedzie", opis: "Sprawdzam usługi: ssh danaco-server 'systemctl status caddy'" }));
    opoznione(5500, () => zdarzenie(wynik, { typ: "tekst", t: "Odpowiadam po dłuższym namyśle, ale z pełnym zdaniem. " }));
    opoznione(5600, () => { zdarzenie(wynik, { typ: "koniec", konto: "konto-1", tekst: "Odpowiadam po dłuższym namyśle, ale z pełnym zdaniem.", propozycje: [] }); zamkniete = true; wynik.end(); });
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
  switch (adres.split("?")[0]) {
    case "/api/asystent/glosy":
      l.glosy += 1;
      odpowiedz(zadanie, wynik, 200, scenariusz.asystent_glosy === "brak" ? { ok: true, dostepna: false, glosy: [], glos_domyslny: "" } : { ok: true, dostepna: true, glosy: GLOSY_PROBNE, glos_domyslny: GLOSY_PROBNE[0].id });
      return true;
    case "/api/asystent/plik": {
      const parametry = new URL(zadanie.url, "http://x").searchParams;
      l.pliki.push({ nazwa: parametry.get("nazwa"), rozmowa: parametry.get("rozmowa"), typ: zadanie.headers["content-type"], rozmiar: tresc.length });
      if (scenariusz.asystent_plik === "za-duzy") {
        odpowiedz(zadanie, wynik, 413, { ok: false, kod: "zalacznik-za-duzy", komunikat: "Plik jest za duży." });
        return true;
      }
      const obraz = /\.(png|jpe?g|gif|webp)$/i.test(parametry.get("nazwa") || "");
      odpowiedz(zadanie, wynik, 200, { ok: true, nazwa: String(l.pliki.length).padStart(2, "0") + "-" + String(parametry.get("nazwa")).replace(/[^\w.-]+/g, "_"), rodzaj: obraz ? "obraz" : "tekst", rozmiar: tresc.length, rozmowa: parametry.get("rozmowa") || "0123456789abcdef" });
      return true;
    }
    case "/api/asystent/rozmowa": {
      const rozmowa = new URL(zadanie.url, "http://x").searchParams.get("id") || "";
      l.odczytyRozmow.push({ rozmowa, autoryzacja: zadanie.headers.authorization || null });
      if (!zadanie.headers.authorization) {
        odpowiedz(zadanie, wynik, 401, { ok: false, kod: "sesja-wygasla", komunikat: "Zaloguj się, żeby zobaczyć stan serwerów." });
        return true;
      }
      const znana = Object.prototype.hasOwnProperty.call(l.historia, rozmowa);
      odpowiedz(zadanie, wynik, 200, { ok: true, rozmowa: znana ? rozmowa : null, wiadomosci: znana ? l.historia[rozmowa] : [] });
      return true;
    }
    case "/api/asystent/stan":
      l.stan += 1;
      odpowiedz(zadanie, wynik, 200, stanAsystenta(scenariusz));
      return true;
    case "/api/asystent/zapytanie":
      l.zapytania.push({ pytanie: cialo && cialo.pytanie, rozmowa: cialo && cialo.rozmowa, glos: cialo && cialo.glos, ekran: cialo && cialo.ekran, zalaczniki: cialo && cialo.zalaczniki, autoryzacja: zadanie.headers.authorization || null });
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
    case "/api/asystent/mowa": {
      l.mowa.push(cialo && cialo.tekst);
      l.glosMowy = cialo && cialo.glos;
      if (scenariusz.asystent_mowa === "blad") {
        odpowiedz(zadanie, wynik, 502, { ok: false, kod: "mowa-blad", komunikat: "Nie udało się przeczytać odpowiedzi na głos." });
        return true;
      }
      const dzwiek = dzwiekZdania(scenariusz);
      wynik.writeHead(200, Object.assign(naglowki(zadanie), { "Content-Type": "audio/wav", "Content-Length": dzwiek.length }));
      wynik.end(dzwiek);
      return true;
    }
    default:
      return false;
  }
}

module.exports = { obsluz, nowyLicznik };
