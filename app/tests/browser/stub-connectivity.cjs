// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Strony „Tunel SSH” i „Terminale” w serwerze próbnym API: odczyty POST /api/connectivity/tunnel i /api/connectivity/terminals dla obu serwerów
// oraz akcje zamkniętej listy używane przez te strony (`close-terminal`, `uruchom-ponownie-tunel` i `restart-uslugi` jednostek `autossh-*`):
// przygotuj → token „lacz-…” → wykonaj (zmienia dane kolejnych odczytów). Pozostałe akcje obsługuje ogólny serwer próbny.
// Warianty: scenariusz.connectivity = "ok" (domyślny), "puste" (bez jednostek, procesów i terminali), "blad" (odczyt kończy się błędem 503),
// "brak-tunelu" (interfejs WireGuard nie istnieje), "stare" (uzgodnienie komputera starsze niż próg), "wolne" (odpowiedź po 600 ms);
// scenariusz.connectivity_blad_serwer = nazwa serwera, którego odczyty kończą się błędem. Wywołania zapisuje licznik.connectivity.
const ISO_START = "2026-10-21T08:00:00Z";
const ID = (znak) => znak.repeat(32);
let stan = null;
let numer = 0;
const tokeny = new Map();

function nowyStan() {
  return {
    restartyTunelu: 0, restartyJednostek: {},
    historiaTunelu: [
      { czas: "2026-10-15T08:10:00Z", akcja: "uruchom-ponownie-tunel", serwer: "danaco-nexus", zrodlo: "10.77.0.10", zdarzenie: "wykonanie", wynik: "odmowa:blad-wykonania",
        komunikat: "Nie udało się przeładować ustawień sieci (networkctl reload: Failed to reload network settings: Interactive authentication required.)." },
      { czas: "2026-10-14T09:00:00Z", akcja: "uruchom-ponownie-tunel", serwer: "danaco-nexus", zrodlo: "10.77.0.10", zdarzenie: "wykonanie", wynik: "ok", komunikat: "Tunel uruchomiony ponownie" },
    ],
    terminale: {
      "danaco-nexus": [
        { id: ID("a"), serwer: "danaco-nexus", cel: "danaco-nexus", typ: "lokalny", konto: "danaco-official", stan: "dziala", pochodzenie: "usluga", czas_s: 4310, bezczynny_s: 12, polaczony: true, urzadzenie: "Chrome na Windows", zrodlo_zlecenia: "10.77.0.10", procesy: 4, powod: null },
        { id: ID("b"), serwer: "danaco-nexus", cel: "danaco-server", typ: "zdalny", konto: "danaco-official", stan: "dziala", pochodzenie: "usluga", czas_s: 920, bezczynny_s: 600, polaczony: true, urzadzenie: "Chrome na Windows", zrodlo_zlecenia: "10.77.0.10", procesy: 2, powod: null },
        { id: ID("c"), serwer: "danaco-nexus", cel: "danaco-nexus", typ: "lokalny", konto: "danaco-official", stan: "dziala", pochodzenie: "usluga", czas_s: 160, bezczynny_s: 150, polaczony: false, urzadzenie: "Telefon z Androidem", zrodlo_zlecenia: "178.43.193.50", procesy: 1, powod: null },
      ],
      "danaco-server": [
        { id: ID("d"), serwer: "danaco-server", cel: "danaco-server", typ: "lokalny", konto: "danaco-official", stan: "dziala", pochodzenie: "jednostka", czas_s: 7800, bezczynny_s: null, polaczony: null, urzadzenie: null, zrodlo_zlecenia: null, procesy: 3, powod: null },
      ],
    },
    jednostki: [{
      jednostka: "autossh-pomocniczy.service", opis: "Tunel SSH do serwera pomocniczego", stan: "dziala", pod_stan: "running", od: "2026-10-20T20:00:00Z", pid: 4321, restarty: 2, restart_dozwolony: true, krytyczna: false, skutki_krytyczne: null,
      autostart: true, uwaga: null, wynik: "success", uzytkownik: "tunel", ssh: { program: "autossh", cel: "serwer-pomocniczy.example", uzytkownik: "tunel", port: null, plik_ustawien: null },
      przekierowania: [{ rodzaj: "L", etykieta: "lokalne (-L)", specyfikacja: "18080:127.0.0.1:8080" }, { rodzaj: "R", etykieta: "zdalne (-R)", specyfikacja: "2222:localhost:22" }], klucze: ["/etc/danaco/secrets/servers/tunel-klucz"],
    }],
  };
}

function peery(serwer, wariant) {
  const inny = serwer === "danaco-nexus" ? ["danaco-server", "10.77.0.1"] : ["danaco-nexus", "10.77.0.2"];
  return [
    { nazwa: inny[0], adres: inny[1], adresy_dozwolone: [inny[1] + "/32"], punkt_koncowy: "193.70.46.37:51820", keepalive_s: 25, uzgodnienie: "2026-10-21T09:59:30Z", wiek_s: 30, stan: "ok", odebrano_b: 482113024, wyslano_b: 91234567,
      opoznienie_ms: 2.03, min_ms: 1.8, maks_ms: 2.5, strata_proc: 0, pakiety: 3 },
    { nazwa: "komputer", adres: "10.77.0.10", adresy_dozwolone: ["10.77.0.10/32"], punkt_koncowy: "5.6.7.8:41000", keepalive_s: null, uzgodnienie: wariant === "stare" ? "2026-10-21T09:50:00Z" : "2026-10-21T09:58:00Z", wiek_s: wariant === "stare" ? 600 : 120,
      stan: wariant === "stare" ? "stare" : "ok", odebrano_b: 3145728, wyslano_b: 524288, opoznienie_ms: 38.4, min_ms: 30.1, maks_ms: 55.0, strata_proc: 0, pakiety: 3 },
  ];
}

function tunel(serwer, wariant) {
  const jednostki = wariant === "puste" ? [] : stan.jednostki;
  const bez = wariant === "brak-tunelu";
  const wg = bez
    ? { skonfigurowany: true, interfejs: "danaco-vrack", dostepny: true, jest: false, peery: [], poziom: "krytyczne", tekst: "Interfejsu danaco-vrack nie ma w systemie.", problemy: ["Tunel danaco-vrack nie działa: interfejsu nie ma w systemie."] }
    : { skonfigurowany: true, dostepny: true, jest: true, interfejs: "danaco-vrack", port: 51820, mtu: 1420, stan_lacza: "UNKNOWN", adresy: [serwer === "danaco-nexus" ? "10.77.0.2/24" : "10.77.0.1/24"], podsiec: "10.77.0.0/24",
      peery: peery(serwer, wariant), poziom: wariant === "stare" ? "uwaga" : "ok", tekst: wariant === "stare" ? "nie działa połączenie z komputer" : "działa", problemy: [], progi_uzgodnienia_s: { ostrzezenie: 180, blad: 600 } };
  return {
    ok: true, serwer, zebrano: ISO_START, wireguard: wg, jednostki, jednostki_blad: null,
    procesy: wariant === "puste" ? [] : [
      { pid: 500, program: "autossh", konto: "tunel", start: "2026-10-20T20:00:00Z", wiek_s: 50000, jednostka: "autossh-pomocniczy.service", cel: "serwer-pomocniczy.example", uzytkownik: "tunel", port: null, rodzaj: "przekierowanie",
        przekierowania: [{ rodzaj: "L", etykieta: "lokalne (-L)", specyfikacja: "18080:127.0.0.1:8080" }], klucze: ["/etc/danaco/secrets/servers/tunel-klucz"] },
      { pid: 502, program: "ssh", konto: "danaco-diagnostic-service", start: "2026-10-21T07:00:00Z", wiek_s: 10000, jednostka: "danaco-diagnostic.service", cel: "danaco-server", uzytkownik: null, port: null, rodzaj: "polaczenie-trwale", przekierowania: [], klucze: [] },
    ],
    procesy_blad: null,
    komputer: { skonfigurowany: true, adres: "10.77.0.10", uzgodnienie: wg.peery && wg.peery[1] ? wg.peery[1].uzgodnienie : null, wiek_s: 120, stan_tunelu: wariant === "stare" ? "stare" : "ok", opoznienie_ms: 38.4,
      porty: [{ port: 22, id: "ssh", opis: "SSH komputera Danaco Official", przekierowanie_na: null, otwarty: true, czas_ms: 36.7, powod: null },
        { port: 8080, id: "drukarka-www", opis: "Strona drukarki (przekierowanie portu 8080 na komputerze)", przekierowanie_na: "192.168.137.102:80", otwarty: true, czas_ms: 41.2, powod: null },
        { port: 631, id: "drukarka-ipp", opis: "Drukowanie IPP (przekierowanie portu 631 na komputerze)", przekierowanie_na: "192.168.137.102:631", otwarty: false, czas_ms: null, powod: "połączenie odrzucone (nic nie słucha na porcie)" }],
      uwaga: "Tylko odczyt: przekierowania portów leżą na komputerze, a ta strona ich nie zmienia." },
    klucze: { klucze: [
      { sciezka: "/etc/danaco/secrets/servers/danaco-official-danaco-server-danaco-nexus", istnieje: true, prawa: "0600", wlasciciel: "danaco-official", typ: "ssh-ed25519", odcisk: "SHA256:Gc0iIq3agsSdHnQG5qQLysKN0+FHqvZGqTYIxeIPw58",
        komentarz: "danaco-official@danaco-server-danaco-nexus", uwagi: [], uzycia: ["terminal i asystent (konto Danaco Official) — Match localuser danaco-official host danaco-nexus"] },
      { sciezka: "/etc/danaco/secrets/servers/tunel-klucz", istnieje: true, prawa: "0640", wlasciciel: "root", typ: null, odcisk: null, komentarz: null,
        uwagi: ["prawa szersze niż 0600 (może to być maska ACL); jeśli ssh odmawia użycia klucza, sprawdź prawa pliku", "brak pliku klucza publicznego (.pub), więc brak odcisku"], uzycia: ["jednostka autossh-pomocniczy.service", "proces ssh 500"] },
    ], problemy: [] },
  };
}

function multipleksery(serwer, wariant) {
  if (wariant === "puste") return { konta: [], uwaga: "Tylko wykaz sesji. Strona nie podłącza się do sesji, nie wysyła do nich znaków i niczego w nich nie zmienia." };
  const konta = serwer === "danaco-nexus"
    ? [{ konto: "anna", serwery: [{ rodzaj: "tmux", dostep: true, powod: null, sesje: [{ nazwa: "ogolny", okna: 3, utworzono: "2026-10-21T04:53:20Z", podlaczona: true, klienci: 1, aktywnosc: "2026-10-21T09:00:00Z" }, { nazwa: "praca", okna: 1, utworzono: "2026-10-21T05:00:00Z", podlaczona: false, klienci: 0, aktywnosc: "2026-10-21T08:00:00Z" }] }] }]
    : [{ konto: "marek", serwery: [{ rodzaj: "screen", dostep: true, powod: null, sesje: [{ nazwa: "4242.zadanie", pid: 4242, utworzono: "2026-10-21 17:50:01", podlaczona: false, stan: "Detached" }] }] },
      { konto: "ewa", serwery: [{ rodzaj: "tmux", dostep: false, powod: "setpriv: setresuid failed: Operation not permitted", sesje: [] }] }];
  return { konta, uwaga: "Tylko wykaz sesji. Strona nie podłącza się do sesji, nie wysyła do nich znaków i niczego w nich nie zmienia." };
}

function terminale(serwer, wariant) {
  return {
    ok: true, serwer, zebrano: ISO_START, limity: { na_sesje: 3, ogolem: 6, bezczynnosc_s: 3600, maks_czas_s: 43200 }, w_pamieci_uslugi: serwer === "danaco-nexus",
    terminale: wariant === "puste" ? [] : stan.terminale[serwer].map((t) => Object.assign({}, t, { id_krotki: t.id.slice(0, 8), jednostka: "danaco-diagnostic-terminal-18999-" + t.id + ".service", od: ISO_START, mozna_zamknac: t.stan === "dziala" })),
    terminale_blad: null, multipleksery: multipleksery(serwer, wariant),
  };
}

function opis(akcja, cel, serwer) {
  if (akcja === "close-terminal") {
    const t = Object.values(stan.terminale).flat().find((x) => x.id === cel.id);
    if (!t) return null;
    const aktywny = t.bezczynny_s !== null && t.bezczynny_s < 60;
    return {
      opis: "Zamknąć terminal " + t.id.slice(0, 8) + " (" + t.cel + ") na serwerze " + serwer + "?", skutek: "Powłoka dostanie sygnał zakończenia.", ostrzezenia: ["Powłoka dostanie sygnał zakończenia, a razem z nią kończą się wszystkie procesy terminala."],
      ryzyko: aktywny ? "srednie" : "niskie", ryzyko_opis: (aktywny ? "Średnie ryzyko" : "Niskie ryzyko") + " — niezapisana praca w terminalu przepadnie.", odwracalne: "nie", cofniecie: "Zamkniętego terminala nie da się wznowić.",
      szczegoly: [{ etykieta: "Terminal", wartosc: t.id.slice(0, 8) }, { etykieta: "Konto", wartosc: t.konto }], krytyczne: null, wymaga_hasla: false,
    };
  }
  if (akcja === "uruchom-ponownie-tunel") {
    // Opis jak z `Akcje._przygotuj_tunel`.
    return { opis: "Uruchomić ponownie tunel prywatny serwera " + serwer + "?", skutek: "Ustawienia sieci zostaną przeładowane.",
      ostrzezenia: ["Ustawienia sieci zostaną przeładowane, a gdy to nie wystarczy, interfejs tunelu zostanie usunięty i utworzony od nowa.", "Na kilka do kilkunastu sekund przerwą się połączenia przez tunel: z drugim serwerem i z komputerem właściciela. Strona i SSH z internetu działają dalej.", "Tunel działa poprawnie, więc ponowne uruchomienie jest zwykle niepotrzebne."],
      ryzyko: "srednie", ryzyko_opis: "Średnie ryzyko — przerywa połączenia przez tunel na chwilę.",
      odwracalne: "tak", cofniecie: "Tunel odtwarza się z tych samych plików ustawień; komputer właściciela łączy się z nim sam po kilkudziesięciu sekundach.", szczegoly: [{ etykieta: "Tunel", wartosc: "działa" }, { etykieta: "Interfejs", wartosc: "danaco-vrack" }], krytyczne: null, wymaga_hasla: false };
  }
  return { opis: "Uruchomić ponownie usługę " + cel.jednostka + " na serwerze " + serwer + "?", skutek: "Usługa na chwilę przestanie odpowiadać.", ostrzezenia: ["Usługa zostanie zatrzymana i uruchomiona od nowa."], ryzyko: "srednie", ryzyko_opis: "Średnie ryzyko — połączenia tunelu na chwilę się zerwą.",
    odwracalne: "czesciowo", cofniecie: "Ponowne uruchomienie nie usuwa danych.", szczegoly: [{ etykieta: "Stan", wartosc: "działa" }], krytyczne: null, wymaga_hasla: false };
}

function wykonaj(wpis) {
  if (wpis.akcja === "close-terminal") {
    for (const lista of Object.values(stan.terminale)) {
      const i = lista.findIndex((x) => x.id === wpis.cel.id);
      if (i >= 0) lista.splice(i, 1);
    }
    return { ok: true, komunikat: "Terminal " + wpis.cel.id.slice(0, 8) + " został zamknięty; jednostka nie działa.", szczegoly: { id: wpis.cel.id } };
  }
  if (wpis.akcja === "uruchom-ponownie-tunel") {
    stan.restartyTunelu += 1;
    stan.historiaTunelu.unshift({ czas: "2026-10-21T10:05:00Z", akcja: wpis.akcja, serwer: wpis.serwer, zrodlo: "10.77.0.10", zdarzenie: "wykonanie", wynik: "ok", komunikat: "Tunel uruchomiony ponownie" });
    return { ok: true, komunikat: "Tunel uruchomiony ponownie", szczegoly: {}, wiersze: ["Przeładowano ustawienia sieci.", "Uzgodnienie z danaco-server: 3 s temu."] };
  }
  stan.restartyJednostek[wpis.cel.jednostka] = (stan.restartyJednostek[wpis.cel.jednostka] || 0) + 1;
  return { ok: true, komunikat: "Usługa " + wpis.cel.jednostka + " została uruchomiona ponownie i działa.", szczegoly: { jednostka: wpis.cel.jednostka, stan: "active" } };
}

function nasza(akcja, cel) {
  return akcja === "close-terminal" || akcja === "uruchom-ponownie-tunel" || (akcja === "restart-uslugi" && cel && typeof cel.jednostka === "string" && cel.jednostka.startsWith("autossh-"));
}

function zeruj() {
  stan = nowyStan();
  tokeny.clear();
}

function obsluz(zadanie, wynik, adres, cialo, tresc, pomocnicy) {
  const { odpowiedz, licznik, scenariusz } = pomocnicy;
  if (!stan) zeruj();
  const l = licznik.connectivity = licznik.connectivity || { odczyty: [], przygotowania: [], wykonania: [] };
  const wariant = scenariusz.connectivity || "ok";
  if (adres === "/api/akcje/przygotuj" && cialo && nasza(cialo.akcja, cialo.cel)) {
    const dane = opis(cialo.akcja, cialo.cel || {}, cialo.serwer);
    if (!dane) return odpowiedz(zadanie, wynik, 409, { ok: false, kod: "cel-zmienil-sie", komunikat: "Tego terminala już nie ma na serwerze " + cialo.serwer + ". Odśwież listę." }) || true;
    l.przygotowania.push({ serwer: cialo.serwer, akcja: cialo.akcja, cel: cialo.cel });
    const token = "lacz-" + (++numer);
    tokeny.set(token, { akcja: cialo.akcja, cel: cialo.cel || {}, serwer: cialo.serwer });
    odpowiedz(zadanie, wynik, 200, Object.assign({ ok: true, token, wygasa_s: 120 }, dane));
    return true;
  }
  if (adres === "/api/akcje/wykonaj" && cialo && typeof cialo.token === "string" && cialo.token.startsWith("lacz-")) {
    const wpis = tokeny.get(cialo.token);
    tokeny.delete(cialo.token);
    if (!wpis) { odpowiedz(zadanie, wynik, 403, { ok: false, kod: "token-niewazny", komunikat: "Czas na potwierdzenie minął." }); return true; }
    l.wykonania.push({ serwer: wpis.serwer, akcja: wpis.akcja, cel: wpis.cel });
    if (scenariusz.wykonaj && scenariusz.wykonaj !== "ok") odpowiedz(zadanie, wynik, 409, { ok: false, kod: "blad-wykonania", komunikat: "Jednostka nadal działa po zamknięciu." });
    else odpowiedz(zadanie, wynik, 200, wykonaj(wpis));
    return true;
  }
  if (adres === "/api/akcje/dziennik" && /akcja=uruchom-ponownie-tunel/.test(zadanie.url)) {
    l.odczyty.push("history " + (new URLSearchParams(zadanie.url.split("?")[1]).get("serwer")));
    if (wariant === "blad") return odpowiedz(zadanie, wynik, 500, { ok: false, kod: "blad-wykonania", komunikat: "Wewnętrzny błąd." }) || true;
    odpowiedz(zadanie, wynik, 200, { ok: true, wpisy: stan.historiaTunelu, wiecej: false, akcje: { "uruchom-ponownie-tunel": stan.historiaTunelu.length }, serwery: ["danaco-nexus"], niepelna: false });
    return true;
  }
  if (adres !== "/api/connectivity/tunnel" && adres !== "/api/connectivity/terminals") return false;
  const serwer = cialo && cialo.serwer;
  l.odczyty.push(adres.split("/").pop() + " " + serwer);
  const odpowiedzDanych = () => {
    if (wariant === "blad" || scenariusz.connectivity_blad_serwer === serwer) return odpowiedz(zadanie, wynik, 503, { ok: false, kod: "serwer-niedostepny", komunikat: "Nie udało się połączyć z serwerem " + serwer + " przez SSH." });
    // Wariant „nadal-zle”: restart zgłasza powodzenie, ale kolejny odczyt tunelu pokazuje stare uzgodnienie (akcja bez skutku).
    const poRestarcie = stan.restartyTunelu > 0 && scenariusz.connectivity_po_restarcie === "nadal-zle" ? "stare" : wariant;
    return odpowiedz(zadanie, wynik, 200, adres.endsWith("/tunnel") ? tunel(serwer, poRestarcie) : terminale(serwer, wariant));
  };
  if (wariant === "wolne") setTimeout(odpowiedzDanych, 600); else odpowiedzDanych();
  return true;
}

module.exports = { obsluz, zeruj };
