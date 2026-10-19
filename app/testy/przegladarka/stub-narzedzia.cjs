// Narzędzia napraw w serwerze próbnym API: test połączeń (POST /api/polaczenia/testuj) i akcja „napraw-polaczenia”
// (przygotuj → token „pol-…” → wykonaj z dziennikiem kroków). Po udanej naprawie kolejny test zwraca wszystkie połączenia działające.
// Warianty: scenariusz.polaczenia = "blad" (test kończy się błędem usługi), "dziala" (od początku wszystko działa).
let naprawione = false;
let synchronizowano = false;
let numer = 0;
const tokeny = new Set();

function polaczenia(serwer, wszystkieDzialaja) {
  const p = (id, grupa, nazwa, cel, stan, wynik, czas, naprawa, rada) => ({ id, grupa, nazwa, cel, stan, wynik, czas_ms: czas, naprawa, rada: rada || null });
  const tunelOk = wszystkieDzialaja;
  return [
    p("ssh:danaco-server", "Serwery", "SSH do serwera danaco-server", "danaco-official@danaco-server", "ok", "zalogowano kluczem", 136.4, null),
    p("siec:danaco-server", "Serwery", "Sieć prywatna do serwera danaco-server", "10.77.0.1", tunelOk ? "ok" : "blad", tunelOk ? "usługa odpowiada (10.77.0.1, wersja abc1234)" : "10.77.0.1: brak odpowiedzi w wyznaczonym czasie", 5003,
      tunelOk ? null : { id: "tunel-restart", nazwa: "Restart tunelu", opis: "Uruchamia ponownie interfejs tunelu WireGuard na tym serwerze i czeka na uzgodnienie z pozostałymi serwerami Danaco.", ryzyko: "srednie" }),
    p("tunel", "Tunele", "Tunel danaco-vrack", "WireGuard", tunelOk ? "ok" : "blad", tunelOk ? "działa" : "brakuje połączenia z danaco-server", 1.1,
      tunelOk ? null : { id: "tunel-restart", nazwa: "Restart tunelu", opis: "Uruchamia ponownie interfejs tunelu WireGuard na tym serwerze i czeka na uzgodnienie z pozostałymi serwerami Danaco.", ryzyko: "srednie" }),
    p("komputer", "Tunele", "Komputer właściciela", "SSH w tunelu", "uwaga", "10.77.0.10:22 — brak odpowiedzi w wyznaczonym czasie", 3001, null, "Komputer sam nawiązuje połączenie: sprawdź, czy jest włączony i ma uruchomiony WireGuard."),
    p("sshd", "Usługi sieciowe", "Serwer SSH tego serwera", "port 22", "ok", "port odpowiada", 1.1, null),
    p("dns", "Usługi sieciowe", "Rozwiązywanie nazw", "github.com", "ok", "github.com → 1 adr.", 11.8, null),
    p("github", "Usługi sieciowe", "GitHub (HTTPS)", "api.github.com:443", "ok", "api.github.com: HTTP 200", 43.4, null),
    p("caddy", "Usługi sieciowe", "Serwer HTTPS (Caddy)", "danaco-caddy.service, port 443", "ok", "usługa działa, port 443: port odpowiada", 0.2, null),
  ].map((x) => Object.assign(x, { serwer }));
}

function obsluz(zadanie, wynik, adres, cialo, tresc, pomocnicy) {
  const { odpowiedz, licznik, scenariusz } = pomocnicy;
  licznik.narzedzia = licznik.narzedzia || { testy: 0, przygotowania: [], wykonania: 0 };
  const l = licznik.narzedzia;
  if (adres === "/api/pliki/sprawdz") {
    l.kontrole = (l.kontrole || 0) + 1;
    const tresc = String((cialo && cialo.tresc) || "");
    const blad = tresc.includes("{{");
    odpowiedz(zadanie, wynik, 200, { ok: true, kontrola: blad ? { rodzaj: "yaml", ok: false, komunikat: "niezamknięty nawias klamrowy", wiersz: tresc.split("\n").findIndex((w) => w.includes("{{")) + 1 } : { rodzaj: null, ok: true } });
    return true;
  }
  if (adres === "/api/polaczenia/testuj") {
    l.testy += 1;
    if (scenariusz.polaczenia === "blad") return odpowiedz(zadanie, wynik, 502, { ok: false, kod: "serwer-niedostepny", komunikat: "Serwer danaco-server nie odpowiedział na polecenie." }) || true;
    const lista = polaczenia(cialo && cialo.serwer, naprawione || scenariusz.polaczenia === "dziala");
    const zle = lista.filter((x) => x.stan !== "ok");
    odpowiedz(zadanie, wynik, 200, { ok: true, serwer: cialo && cialo.serwer, sprawdzono: new Date().toISOString().replace(/\.\d+Z$/, "Z"), polaczenia: lista,
      podsumowanie: { razem: lista.length, dziala: lista.length - zle.length, nie_dziala: zle.length, do_naprawy: zle.filter((x) => x.naprawa).length } });
    return true;
  }
  if (adres === "/api/dostepy" && zadanie.method === "GET") {
    const konsola = (id, etykieta, polecenie, wlaczona, dostepna_tutaj) => ({ id, etykieta, polecenie, wlaczona, dostepna_tutaj });
    const automat = (id, etykieta, konto_zrodla, konto) => ({ id, etykieta, opis: "Połączenie automatu " + etykieta + ".", konto_zrodla, konto, kierunki: [["danaco-server", "danaco-nexus"], ["danaco-nexus", "danaco-server"]] });
    odpowiedz(zadanie, wynik, 200, { ok: true, serwer: "danaco-nexus", serwer_zapisu: "danaco-nexus", ten_serwer_zapisuje: true, zrodlo: "wartosci-startowe", plik: "danaco-server-config/diagnostic/dostepy.json",
      baza: "baza-dostepow-1", zapisany: false, wlasciciel: { nazwa: "Danaco Official", konto: "danaco-official" },
      serwery: [{ nazwa: "danaco-server", adres_vrack: "10.10.0.1" }, { nazwa: "danaco-nexus", adres_vrack: "10.10.0.2" }],
      wybory: { terminal: { lokalny: true, zdalny: true, konto: "danaco-official", konsola_domyslna: "bash", konsole: { bash: true, pwsh: true, python: false } },
        asystent: { konto: "danaco-diagnostic-agent", bez_hasla: true, drugi_serwer: true, komputer: true }, automaty: { diagnostic: "danaco-diagnostic-remote", password: "danaco-password-remote" } },
      konsole: [konsola("bash", "bash", ["/bin/bash", "-l"], true, true), konsola("pwsh", "PowerShell", ["/usr/bin/pwsh", "-NoLogo", "-Login"], true, false), konsola("python", "Python", ["/usr/bin/python3"], false, true)],
      konta_techniczne: [{ nazwa: "danaco-diagnostic-remote", uid: 1062, opis: "panel diagnostic", serwery: ["danaco-server", "danaco-nexus"], sudo: ["/usr/local/sbin/danaco-diagnostic pliki *"] },
        { nazwa: "danaco-password-remote", uid: 1063, opis: "danaco-password send", serwery: ["danaco-server", "danaco-nexus"], sudo: [] }],
      automaty: [automat("diagnostic", "Panel danaco-diagnostic", "danaco-diagnostic-service", "danaco-diagnostic-remote"), automat("password", "danaco-password send", "root", "danaco-password-remote")],
      klucze: [{ id: "danaco-official-danaco-nexus-danaco-server", zrodlo: "danaco-nexus", cel: "danaco-server", konto: "root", wlasciciel: "root", opis: "Danaco Official", stan: "do-wygenerowania" },
        { id: "danaco-diagnostic-remote-danaco-nexus-danaco-server", zrodlo: "danaco-nexus", cel: "danaco-server", konto: "danaco-diagnostic-remote", wlasciciel: "danaco-diagnostic-remote", opis: "panel", stan: "jest" }],
      plik_polecen: "danaco-server-config/accounts/remote-commands.tsv",
      polecenia: [{ serwer: "oba", konto: "danaco-password-remote", wzorzec: "sudo -n /usr/local/sbin/danaco-password receive", opis: "odbiór stanu hasła" }],
      dostep_komputera: [{ serwer: "danaco-server", pozycja: "danaco-diagnostic-agent", dostep: "tak" }, { serwer: "danaco-nexus", pozycja: "danaco-diagnostic-agent", dostep: null }],
      konta_komputera: { klucz: "danaco-agent-danaco-official-pc", acl_odczytana: false, konta: [
        { serwer: "danaco-nexus", konto: "danaco-agent", rodzaj: "tozsamosc", dostep: "tak", acl: null }, { serwer: "danaco-nexus", konto: "danaco-harvey-agent", rodzaj: "projekt", dostep: null, acl: null, dorazne: [{ sesja: "s-probna", wygasa: "2026-10-16T18:00:00Z" }] },
        { serwer: "danaco-nexus", konto: "danaco-diagnostic-agent", rodzaj: "asystent", dostep: "tak", acl: null, asystent: true }] },
      komputer_dopisz: ['from="10.77.0.1,10.77.0.2" ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIprobny danaco-agent@danaco-official-pc'],
      zadanie: { id: "z-probne", stan: "blad", od: "2026-10-17T02:00:00Z", do: "2026-10-17T02:01:10Z", zapis: { stan: "ok" }, komunikat: "Zapisano zmianę, ale wdrożenie zatrzymało się na serwerze danaco-server: kontrola kluczy.",
        serwery: [{ serwer: "danaco-nexus", stan: "ok", kroki: [{ opis: "Pobranie konfiguracji", wynik: "ok", czas_s: 1.2 }] },
          { serwer: "danaco-server", stan: "blad", komunikat: "Kontrola: 2 różnice", kroki: [{ opis: "Kontrola kluczy", wynik: "blad", wyjscie: "RÓŻNE /etc/x" }] }] } });
    return true;
  }
  if (adres === "/api/danaco-config/podglad-zasobu" && cialo && cialo.rodzaj === "dostepy") {
    l.dostepyPodglad = cialo;
    odpowiedz(zadanie, wynik, 200, { ok: true, propozycja: "a".repeat(32), rodzaj: "dostepy", zakres: "dostepy", miejsca: [], miejsca_sprawdzone: [], wygasa_s: 1800, autor: "wlasciciel",
      pliki_zmienione: ["danaco-server-config/diagnostic/dostepy.json", "danaco-users-config/ssh/keys.tsv"], baza: "b", serwery: ["danaco-server", "danaco-nexus"],
      roznice: [{ etykieta: "Terminal: konsola python", bylo: false, jest: true }, { etykieta: "Klucz danaco-official-danaco-nexus-danaco-server", bylo: null, jest: "do wygenerowania na danaco-nexus" }],
      ryzyko: { poziom: "wysokie", powod: "dostęp root" }, uwagi: ["Klucz danaco-official-danaco-nexus-danaco-server powstanie przy zapisie na serwerze danaco-nexus."], roznice_zlozone: {} });
    return true;
  }
  if (adres === "/api/model-accounts" && zadanie.method === "GET") {
    // Kształt odpowiedzi jak z `konta_modelu.konta.wczytaj_konta`: konta z metadanymi klucza, alarmy, stan pomocnika i reguły przełączania.
    const sprawdzono = new Date(Date.now() - 600000).toISOString();
    const konto = (id, priorytet, stan, u5, u7) => ({
      id, priorytet, etykieta: "@danaco-group.pl", stan, wolne: stan === "ok", util_5h: u5, util_7d: u7, reset_5h: null, reset_7d: null, sprawdzono,
      token: { exists: true, empty: false, prefix: "sk-ant-oat01-", last4: "abcd", length: 108, sha256_8: "0123abcd", format_ok: true, modified: sprawdzono, mode: "0640" },
      maska: "sk-ant-oat01-…abcd (108 znaków)", organizacja: "org-" + id, grupa_organizacji: null, ta_sama_organizacja: [], agenci: 0, wylaczone: false, rezerwa: false, przypiete_sesje: [],
    });
    const kolejnosc = ["account-1", "account-2", "account-3"];
    odpowiedz(zadanie, wynik, 200, { ok: true, serwer: "danaco-nexus", zaktualizowano: sprawdzono, stare: false, host: "danaco-nexus", alarmy: [], pomocnik: { dostepny: true, powod: null },
      konta: [konto("account-1", 1, "ok", 12, 40), konto("account-2", 2, "limited", 100, 98), konto("account-3", 3, "invalid", null, null)],
      reguly: { baza: "stub-baza", order: kolejnosc, threshold: 0.9, max_state_age_s: 1800, interval_s: 300, disabled: [], reserved: [], pinned: {}, labels: { "account-1": "@danaco-group.pl" },
        pola: [{ pole: "threshold", tytul: "Próg wyłączenia", min: 0.5, max: 1, calkowite: false }, { pole: "max_state_age_s", tytul: "Maks. wiek stanu (s)", min: 60, max: 86400, calkowite: true },
          { pole: "interval_s", tytul: "Interwał pomiaru (s)", min: 60, max: 3600, calkowite: true }] } });
    return true;
  }
  if (adres === "/api/zarzadzanie/odczyt" && cialo && cialo.odczyt === "tokeny-github") {
    l.tokeny = (l.tokeny || 0) + 1;
    const test = !!(cialo.parametry && cialo.parametry.test);
    const t = (nazwa, sciezka, rodzaj, wynikTestu) => ({ nazwa, sciezka, rodzaj, zmieniono: "2026-10-01T10:00:00Z", test: test ? wynikTestu : null });
    const tokeny = [
      t("github.env", "/etc/danaco/secrets/api/github.env", "token klasyczny", { stan: "wazny", opis: "Token ważny.", login: "danaco-bot", zakresy: "repo, workflow", wygasa: null }),
      t("servers/danaco-agent-danaco-lex", "/etc/danaco/secrets/servers/danaco-agent-danaco-lex/id_ed25519", "klucz SSH", { stan: "wazny", opis: "Klucz przyjęty przez GitHub.", login: "DanacoGroup/danaco-lex" }),
      t("hosts.yml", "/danaco-server/danaco-users/danaco-official/.config/gh/hosts.yml", "token OAuth gh", { stan: "niewazny", opis: "GitHub odrzucił token (401): wygasł albo został unieważniony." }),
    ];
    odpowiedz(zadanie, wynik, 200, { ok: true, serwer: cialo.serwer, sprawdzono: test ? new Date().toISOString() : null, tokeny,
      podsumowanie: { razem: 3, wazne: test ? 2 : 0, niewazne: test ? 1 : 0 } });
    return true;
  }
  if (adres === "/api/zarzadzanie/odczyt" && cialo && cialo.odczyt === "config-synchronizacja") {
    l.synchronizacje = (l.synchronizacje || []).concat([{ serwer: cialo.serwer, pobierz: !!(cialo.parametry && cialo.parametry.pobierz) }]);
    const nexus = cialo.serwer === "danaco-nexus";
    const zgodny = !nexus || synchronizowano;
    odpowiedz(zadanie, wynik, 200, { ok: true, serwer: cialo.serwer, head: { commit: zgodny ? "f00d123" : "abc1234", temat: "Panel: zmiana miejsca", czas: "2026-10-14T18:00:00Z" },
      niezatwierdzone: 0, publikacja: { przed: 0, za: zgodny ? 0 : 2, gotowa: true, powody: [] }, pobrano: null, miejsca_zlozone: 12,
      do_zlozenia: zgodny ? [] : [{ miejsce: "danaco-lex/agent", powod: "po złożeniu konfiguracji zmieniono pliki miejsca (2 zatwierdzeń): złóż ją ponownie" }],
      plan: zgodny ? [] : ["Pobierz 2 nowych zatwierdzeń z GitHuba (bez scalania).", "Złóż miejsca Code CLI, których pliki zmieniły się po ostatnim złożeniu (1 teraz)."],
      przeszkody: [], zgodny });
    return true;
  }
  if (adres === "/api/akcje/przygotuj" && cialo && cialo.akcja === "synchronizuj-konfiguracje") {
    const token = "syn-" + (++numer);
    tokeny.add(token);
    odpowiedz(zadanie, wynik, 200, { ok: true, token, opis: "Zsynchronizować konfigurację na serwerze " + cialo.serwer + "?", skutek: "",
      ostrzezenia: ["Pobierz 2 nowych zatwierdzeń z GitHuba (bez scalania).", "Złóż miejsca Code CLI, których pliki zmieniły się po ostatnim złożeniu (1 teraz)."],
      ryzyko: "srednie", ryzyko_opis: "Średnie ryzyko — zmienia konfigurację Code CLI używaną przez nowe sesje tego serwera.", odwracalne: "czesciowo",
      cofniecie: "Pobrane zatwierdzenia i złożenia można cofnąć w Danaco Config › Historia zmian; punkt powrotu repozytorium: abc1234.", szczegoly: [], wygasa_s: 120 });
    return true;
  }
  if (adres === "/api/akcje/wykonaj" && cialo && String(cialo.token).startsWith("syn-") && tokeny.has(cialo.token)) {
    tokeny.delete(cialo.token);
    synchronizowano = true;
    odpowiedz(zadanie, wynik, 200, { ok: true, komunikat: "Konfiguracja na serwerze danaco-nexus zsynchronizowana (zatwierdzenie f00d123).", szczegoly: { commit: "f00d123", poprzednio: "abc1234" },
      wiersze: ["Stan: zatwierdzenie abc1234, przed GitHubem 0, za GitHubem 2.", "Pobrano 2 zatwierdzeń z GitHuba (poprzednio abc1234).", "Złożono: danaco-lex/agent."] });
    return true;
  }
  if (adres === "/api/akcje/przygotuj" && cialo && cialo.akcja === "napraw-polaczenia") {
    l.przygotowania.push(cialo.cel);
    const token = "pol-" + (++numer);
    tokeny.add(token);
    odpowiedz(zadanie, wynik, 200, {
      ok: true, token, opis: "Naprawić 2 połączenia na serwerze " + cialo.serwer + "?", skutek: "",
      ostrzezenia: ["Uruchamia ponownie interfejs tunelu WireGuard na tym serwerze i czeka na uzgodnienie z pozostałymi serwerami Danaco.", "Po każdej naprawie połączenie jest sprawdzane ponownie; wynik i dziennik kroków pokażą się po wykonaniu."],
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
  synchronizowano = false;
  tokeny.clear();
}

module.exports = { obsluz, zeruj };
