// Narzędzia napraw w serwerze próbnym API: test połączeń (POST /api/polaczenia/testuj) i akcja „napraw-polaczenia”
// (przygotuj → token „pol-…” → wykonaj z dziennikiem kroków). Po udanej naprawie kolejny test zwraca wszystkie połączenia działające.
// Warianty: scenariusz.polaczenia = "blad" (test kończy się błędem usługi), "dziala" (od początku wszystko działa).
let naprawione = false;
let numer = 0;
const tokeny = new Set();

function polaczenia(serwer, wszystkieDzialaja) {
  const p = (id, grupa, nazwa, cel, stan, wynik, czas, naprawa, rada) => ({ id, grupa, nazwa, cel, stan, wynik, czas_ms: czas, naprawa, rada: rada || null });
  const tunelOk = wszystkieDzialaja;
  return [
    p("ssh:danaco-server", "Serwery", "SSH do serwera danaco-server", "admin@danaco-server", "ok", "zalogowano kluczem", 136.4, null),
    p("siec:danaco-server", "Serwery", "Sieć prywatna do serwera danaco-server", "10.77.0.1", tunelOk ? "ok" : "blad", tunelOk ? "usługa odpowiada (10.77.0.1, wersja abc1234)" : "10.77.0.1: brak odpowiedzi w wyznaczonym czasie", 5003,
      tunelOk ? null : { id: "tunel-restart", nazwa: "Restart tunelu", opis: "Uruchamia ponownie interfejs tunelu WireGuard na tym serwerze i czeka na uzgodnienie z drugim serwerem.", ryzyko: "srednie" }),
    p("tunel", "Tunele", "Tunel danaco-vrack", "WireGuard", tunelOk ? "ok" : "blad", tunelOk ? "działa" : "brakuje połączenia z danaco-server", 1.1,
      tunelOk ? null : { id: "tunel-restart", nazwa: "Restart tunelu", opis: "Uruchamia ponownie interfejs tunelu WireGuard na tym serwerze i czeka na uzgodnienie z drugim serwerem.", ryzyko: "srednie" }),
    p("komputer", "Tunele", "Komputer właściciela", "SSH w tunelu", "uwaga", "10.77.0.10:22 — brak odpowiedzi w wyznaczonym czasie", 3001, null, "Komputer sam nawiązuje połączenie: sprawdź, czy jest włączony i ma uruchomiony WireGuard."),
    p("sshd", "Usługi sieciowe", "Serwer SSH tego serwera", "port 22", "ok", "port odpowiada", 1.1, null),
    p("dns", "Usługi sieciowe", "Rozwiązywanie nazw", "github.com", "ok", "github.com → 1 adr.", 11.8, null),
    p("github", "Usługi sieciowe", "GitHub (HTTPS)", "api.github.com:443", "ok", "api.github.com: HTTP 200", 43.4, null),
    p("caddy", "Usługi sieciowe", "Brama HTTPS (Caddy)", "danaco-caddy.service, port 443", "ok", "usługa działa, port 443: port odpowiada", 0.2, null),
  ].map((x) => Object.assign(x, { serwer }));
}

function obsluz(zadanie, wynik, adres, cialo, tresc, pomocnicy) {
  const { odpowiedz, licznik, scenariusz } = pomocnicy;
  licznik.narzedzia = licznik.narzedzia || { testy: 0, przygotowania: [], wykonania: 0 };
  const l = licznik.narzedzia;
  if (adres === "/api/polaczenia/testuj") {
    l.testy += 1;
    if (scenariusz.polaczenia === "blad") return odpowiedz(zadanie, wynik, 502, { ok: false, kod: "serwer-niedostepny", komunikat: "Serwer danaco-server nie odpowiedział na polecenie." }) || true;
    const lista = polaczenia(cialo && cialo.serwer, naprawione || scenariusz.polaczenia === "dziala");
    const zle = lista.filter((x) => x.stan !== "ok");
    odpowiedz(zadanie, wynik, 200, { ok: true, serwer: cialo && cialo.serwer, sprawdzono: new Date().toISOString().replace(/\.\d+Z$/, "Z"), polaczenia: lista,
      podsumowanie: { razem: lista.length, dziala: lista.length - zle.length, nie_dziala: zle.length, do_naprawy: zle.filter((x) => x.naprawa).length } });
    return true;
  }
  if (adres === "/api/akcje/przygotuj" && cialo && cialo.akcja === "napraw-polaczenia") {
    l.przygotowania.push(cialo.cel);
    const token = "pol-" + (++numer);
    tokeny.add(token);
    odpowiedz(zadanie, wynik, 200, {
      ok: true, token, opis: "Naprawić 2 połączenia na serwerze " + cialo.serwer + "?", skutek: "",
      ostrzezenia: ["Uruchamia ponownie interfejs tunelu WireGuard na tym serwerze i czeka na uzgodnienie z drugim serwerem.", "Po każdej naprawie połączenie jest sprawdzane ponownie; wynik i dziennik kroków pokażą się po wykonaniu."],
      ryzyko: "srednie", ryzyko_opis: "Średnie ryzyko — restart tunelu albo usługi przerywa na kilka sekund jej połączenia.", odwracalne: "",
      cofniecie: "Restartu nie trzeba cofać; na kilka sekund przerywa ruch w tunelu.", szczegoly: [{ etykieta: "Tunel danaco-vrack", wartosc: "brakuje połączenia z danaco-server → Uruchamia ponownie interfejs tunelu" }],
      wygasa_s: 120,
    });
    return true;
  }
  if (adres === "/api/akcje/wykonaj" && cialo && tokeny.has(cialo.token)) {
    tokeny.delete(cialo.token);
    l.wykonania += 1;
    naprawione = true;
    odpowiedz(zadanie, wynik, 200, { ok: true, komunikat: "Naprawiono 2 połączenia; ponowny test przeszedł.", szczegoly: { naprawione: 2, bez_poprawy: 0 }, wiersze: [
      "Test: Tunel danaco-vrack: nie działa (brakuje połączenia z danaco-server, 1 ms)",
      "Naprawa (restart tunelu): Tunel danaco-vrack uruchomiony ponownie (restart); uzgodnienie z danaco-server (2 s temu).",
      "Ponowny test: Tunel danaco-vrack: działa (działa, 1 ms)",
      "Ponowny test: Sieć prywatna do serwera danaco-server: działa (usługa odpowiada (10.77.0.1, wersja abc1234), 6 ms)",
    ] });
    return true;
  }
  return false;
}

function zeruj() {
  naprawione = false;
  tokeny.clear();
}

module.exports = { obsluz, zeruj };
