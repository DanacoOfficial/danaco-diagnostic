// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Asystent w serwerze próbnym API: stan, strumień odpowiedzi (text/event-stream), zatrzymanie, rozpoznawanie i synteza mowy.
// Wariant odpowiedzi wybiera scenariusz.asystent_odpowiedz: zwykla, praca (wtrącenia modelu między narzędziami i szybka odpowiedź), dluga-tresc (wtrącenia i odpowiedź na kilka tysięcy znaków z Markdownem, adresami i kodem), wolna (narzędzia bez tekstu, pierwszy tekst po 5,5 s),
// dluga (strumień trwa, dopóki strona go nie przerwie), blad, zajety, wygasla; scenariusz.asystent: ok, niedostepny (domyślnie, żeby pozostałe scenariusze strony
// nie widziały asystenta), bez-mowy; scenariusz.asystent_mowa: blad; scenariusz.asystent_dlugosc_mowy_ms: długość dźwięku jednego zdania (domyślnie 200);
// scenariusz.asystent_rozpoznawanie: wolne (rozpoznawanie odpowiada po 3 s); scenariusz.asystent_plik: za-duzy (odmowa 413); scenariusz.asystent_glosy: brak.
// Historia rozmów jak w usłudze: pytanie i zakończona odpowiedź (`koniec` albo `blad`) trafiają do licznik.asystent.historia, a GET /api/asystent/rozmowa ją oddaje.
// Okno ustawień: GET/POST /api/asystent/ustawienia (zapisy w licznik.asystent.zapisyUstawien), lista i usuwanie rozmów (scenariusz.asystent_rozmowy: kilka — trzy
// zapisane rozmowy, jedna z trwającą odpowiedzią), instrukcja z historią wersji (odmowa 422 bez znacznika, 409 przy starej wersji); tempo żądań mowy w licznik.asystent.tempoMowy.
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

const USTAWIENIA_DOMYSLNE = {
  pamietaj_rozmowy: true, retencja_dni: 30, maks_rozmow: 8, pamiec_modelu_dni: 30, glos: "", tempo: 1, czytaj_odpowiedzi: false, wypelniacz: true, koniec_po_ciszy_min: 0, pasek_na_wierzchu_automatycznie: true,
};
const ZAKRESY = { retencja_dni: [1, 365], maks_rozmow: [1, 50], pamiec_modelu_dni: [1, 365], koniec_po_ciszy_min: [0, 120], tempo: [0.75, 1.5] };
const ZNACZNIK = "__SYSTEM_PROMPT_DYNAMIC_BOUNDARY__";
const POLA = ["{konto}", "{serwery}", "{plik_stanu}", "{lista_napraw}"];
const INSTRUKCJA_DOMYSLNA = "Jesteś asystentem diagnostyki.\n" + ZNACZNIK + "\nKonto {konto}. {serwery}\nStan: {plik_stanu}\n{lista_napraw}\n";

function nowyLicznik() {
  return {
    zapytania: [], zatrzymano: 0, przerwano: 0, rozpoznane: [], mowa: [], tempoMowy: [], stan: 0, glosy: 0, pliki: [], historia: {}, odczytyRozmow: [], zmiany: {},
    ustawienia: Object.assign({}, USTAWIENIA_DOMYSLNE), zapisyUstawien: [], usunieteRozmowy: [], instrukcja: { tekst: INSTRUKCJA_DOMYSLNA, numer: 0, wersje: [] }, zapisyInstrukcji: [],
  };
}
// Trzy zapisane rozmowy (od najstarszej); ostatnia ma trwającą odpowiedź, więc usługa odmawia jej usunięcia.
function wczytajRozmowy(l) {
  const teraz = Date.now() / 1000;
  const rozmowy = [["1111111111111111", "Dlaczego Caddy się restartuje?", 7200], ["2222222222222222", "Ile miejsca zostało na dysku?", 3600], ["3333333333333333", "Sprawdź kopie zapasowe", 60]];
  for (const [id, pytanie, wiek] of rozmowy) {
    l.historia[id] = [{ rola: "uzytkownik", tekst: pytanie, zalaczniki: [] }, { rola: "asystent", tekst: "Odpowiedź na: " + pytanie, wtracenia: [], kroki: [], propozycje: [], blad: null, kod: null }];
    l.zmiany[id] = teraz - wiek;
  }
  l.aktywnaRozmowa = "3333333333333333";
}
function wersjaInstrukcji(l) {
  return "w" + String(l.instrukcja.numer).padStart(15, "0");
}
function odczytInstrukcji(l) {
  return {
    ok: true, tekst: l.instrukcja.tekst, wersja: wersjaInstrukcji(l), domyslna: l.instrukcja.tekst === INSTRUKCJA_DOMYSLNA, zmieniona: l.instrukcja.numer ? "2026-10-10T08:00:00Z" : null,
    wersje: l.instrukcja.wersje.map((w) => ({ id: w.id, zapisana: w.zapisana, znakow: w.tekst.length, domyslna: w.tekst === INSTRUKCJA_DOMYSLNA })), limit_znakow: 24000, znacznik: ZNACZNIK, pola: POLA,
  };
}
// Zapis instrukcji jak w usłudze: zgodność wersji, walidacja znacznika i pól, poprzednia treść na początek historii.
function zapiszInstrukcje(zadanie, wynik, odpowiedz, l, tekst, wersja, rodzaj) {
  l.zapisyInstrukcji.push({ rodzaj, tekst, wersja });
  if (wersja !== wersjaInstrukcji(l)) {
    odpowiedz(zadanie, wynik, 409, { ok: false, kod: "instrukcja-zmieniona", komunikat: "Instrukcję zmieniono w międzyczasie (w innym oknie albo na serwerze). Wczytaj ją ponownie i nanieś zmiany jeszcze raz." });
    return;
  }
  const bledy = [];
  if (typeof tekst !== "string" || !tekst.trim()) bledy.push("nie może być pusta");
  else {
    if (tekst.split(ZNACZNIK).length !== 2) bledy.push("musi mieć dokładnie jeden znacznik " + ZNACZNIK);
    const brak = POLA.filter((x) => !tekst.includes(x));
    if (brak.length) bledy.push("brakuje pól: " + brak.join(", "));
  }
  if (bledy.length) {
    odpowiedz(zadanie, wynik, 422, { ok: false, kod: "instrukcja-niepoprawna", komunikat: "Instrukcja " + bledy.join("; ") + ".", bledy });
    return;
  }
  if (tekst !== l.instrukcja.tekst) {
    l.instrukcja.wersje.unshift({ id: "20261010T0" + String(l.instrukcja.numer).padStart(5, "0") + "000000Z-0123456789ab", zapisana: "2026-10-10T07:0" + (l.instrukcja.numer % 10) + ":00Z", tekst: l.instrukcja.tekst });
    l.instrukcja.tekst = tekst;
    l.instrukcja.numer += 1;
  }
  odpowiedz(zadanie, wynik, 200, odczytInstrukcji(l));
}
function wersjaZHistorii(l, id) {
  return id === "domyslna" ? { tekst: INSTRUKCJA_DOMYSLNA } : l.instrukcja.wersje.find((x) => x.id === id);
}
function bladUstawien(zmiany) {
  return !zmiany || typeof zmiany !== "object" || Object.entries(zmiany).some(([k, v]) => !(k in USTAWIENIA_DOMYSLNE) || typeof v !== typeof USTAWIENIA_DOMYSLNE[k] || (ZAKRESY[k] && (v < ZAKRESY[k][0] || v > ZAKRESY[k][1])));
}
function listaRozmow(l) {
  return Object.keys(l.historia).sort((a, b) => (l.zmiany[b] || 0) - (l.zmiany[a] || 0)).map((id) => {
    const pytanie = l.historia[id].find((x) => x.rola === "uzytkownik");
    return { id, zmieniona: l.zmiany[id] || Date.now() / 1000, pierwsze_pytanie: pytanie ? pytanie.tekst : "", wiadomosci: l.historia[id].length, aktywna: l.aktywnaRozmowa === id };
  });
}
function usunRozmowy(zadanie, wynik, odpowiedz, l, cialo) {
  const id = cialo && cialo.id;
  const wszystkie = !!(cialo && cialo.wszystkie === true);
  l.usunieteRozmowy.push(wszystkie ? "wszystkie" : id);
  if (l.aktywnaRozmowa && (wszystkie || id === l.aktywnaRozmowa)) {
    odpowiedz(zadanie, wynik, 409, { ok: false, kod: "rozmowa-trwa", komunikat: "Asystent odpowiada teraz w tej rozmowie. Zatrzymaj odpowiedź albo poczekaj, aż się skończy, i usuń rozmowę ponownie." });
    return;
  }
  if (wszystkie) {
    const liczba = Object.keys(l.historia).length;
    l.historia = {};
    odpowiedz(zadanie, wynik, 200, { ok: true, usuniete: liczba });
    return;
  }
  if (!Object.prototype.hasOwnProperty.call(l.historia, id)) {
    odpowiedz(zadanie, wynik, 404, { ok: false, kod: "rozmowa-nieznana", komunikat: "Tej rozmowy już nie ma na serwerze. Odśwież listę rozmów." });
    return;
  }
  delete l.historia[id];
  odpowiedz(zadanie, wynik, 200, { ok: true, usuniete: 1 });
}
// Trasy okna ustawień asystenta; zwraca true, gdy żądanie zostało obsłużone.
function obsluzUstawienia(zadanie, wynik, sciezka, cialo, odpowiedz, l) {
  const post = zadanie.method === "POST";
  if (sciezka === "/api/asystent/ustawienia" && post) {
    const zmiany = cialo && cialo.ustawienia;
    l.zapisyUstawien.push(zmiany);
    if (bladUstawien(zmiany)) {
      odpowiedz(zadanie, wynik, 400, { ok: false, kod: "zle-zadanie", komunikat: "Ustawienie ma niepoprawną wartość." });
      return true;
    }
    Object.assign(l.ustawienia, zmiany);
    odpowiedz(zadanie, wynik, 200, { ok: true, ustawienia: l.ustawienia, zmienione: Object.keys(zmiany) });
  } else if (sciezka === "/api/asystent/ustawienia") {
    odpowiedz(zadanie, wynik, 200, {
      ok: true, ustawienia: l.ustawienia, domyslne: USTAWIENIA_DOMYSLNE, zakresy: Object.fromEntries(Object.entries(ZAKRESY).map(([k, [od, doo]]) => [k, { min: od, max: doo }])),
      model: { miejsce: "diagnostic/asystent", model: "claude-opus-5-5", wysilek: "high", limit_czasu_s: 900, maks_krokow: 60, konto: "admin" },
    });
  } else if (sciezka === "/api/asystent/rozmowy") {
    odpowiedz(zadanie, wynik, 200, { ok: true, rozmowy: listaRozmow(l) });
  } else if (sciezka === "/api/asystent/rozmowy/usun") {
    usunRozmowy(zadanie, wynik, odpowiedz, l, cialo);
  } else if (sciezka === "/api/asystent/instrukcja" && post) {
    zapiszInstrukcje(zadanie, wynik, odpowiedz, l, cialo && cialo.tekst, cialo && cialo.wersja, "zapis");
  } else if (sciezka === "/api/asystent/instrukcja") {
    odpowiedz(zadanie, wynik, 200, odczytInstrukcji(l));
  } else if (sciezka === "/api/asystent/instrukcja/wersja" || sciezka === "/api/asystent/instrukcja/przywroc") {
    const id = sciezka.endsWith("wersja") ? new URL(zadanie.url, "http://x").searchParams.get("id") : cialo && cialo.id;
    const w = wersjaZHistorii(l, id);
    if (!w) odpowiedz(zadanie, wynik, 404, { ok: false, kod: "wersja-nieznana", komunikat: "Tej wersji instrukcji już nie ma. Odśwież listę wersji." });
    else if (sciezka.endsWith("wersja")) odpowiedz(zadanie, wynik, 200, { ok: true, id, tekst: w.tekst });
    else zapiszInstrukcje(zadanie, wynik, odpowiedz, l, w.tekst, cialo.wersja, "przywroc:" + id);
  } else {
    return false;
  }
  return true;
}

function stanAsystenta(scenariusz, l) {
  const dostepny = scenariusz.asystent === "ok" || scenariusz.asystent === "bez-mowy";
  const mowa = dostepny && scenariusz.asystent !== "bez-mowy";
  return {
    ok: true, dostepny, powod: dostepny ? null : "Asystent nie jest włączony na tym serwerze.", aktywny: false, model: "claude-opus-5-5",
    konta: [{ nazwa: "konto-1", odpoczywa_do: null, limit: { rodzaj: "seven_day", status: "allowed_warning", uzycie_proc: 97, reset: null } }, { nazwa: "konto-2", odpoczywa_do: null, limit: null }],
    ostatnie_konto: "konto-1", mowa: { rozpoznawanie: mowa, synteza: mowa, google: mowa },
    limity: { pytanie: 4000, tekst_ekranu: 14000, nagranie_b: 7000000, tekst_mowy: 1200 }, ustawienia: l.ustawienia,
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
  licznik.zmiany[rozmowa] = Date.now() / 1000;
  licznik.historia[rozmowa].push({ rola: "uzytkownik", tekst: cialo.pytanie || "", zalaczniki: cialo.zalaczniki || [] });
  wynik.historia = licznik.historia[rozmowa];
  let zamkniete = false;
  // Zamknięcie odpowiedzi, a nie żądania: w Node żądanie zgłasza „close“ zaraz po odczytaniu treści, a nie przy zerwaniu połączenia.
  wynik.on("close", () => { if (!zamkniete) { zamkniete = true; licznik.przerwano += 1; } });
  const opoznione = (ms, dzialanie) => setTimeout(() => { if (!zamkniete) dzialanie(); }, ms);
  zdarzenie(wynik, { typ: "start", rozmowa });
  zdarzenie(wynik, { typ: "konto", nazwa: "konto-1" });
  zdarzenie(wynik, { typ: "limit", rodzaj: "seven_day", status: "allowed_warning", uzycie_proc: 97, reset: null });
  if (scenariusz.asystent_odpowiedz === "nie-wystartowal") {
    // Objaw z produkcji 14.10: proces asystenta kończy się kodem 200 (CHDIR), a usługa podaje konkretny powód zamiast „spróbuj jeszcze raz”.
    zamkniete = true;
    zdarzenie(wynik, { typ: "blad", kod: "asystent-nie-wystartowal", komunikat: "Asystent nie wystartował na serwerze: jednostka nie weszła do katalogu roboczego (WorkingDirectory): konto asystenta nie ma do niego dostępu albo go nie ma (kod 200). Twoje pytanie dotarło i zostało rozpoznane; ponowienie nie pomoże, dopóki administrator tego nie poprawi. Szczegóły: Ustawienia asystenta › Diagnoza." });
    wynik.end();
    return;
  }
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
    opoznione(100, () => zdarzenie(wynik, { typ: "tekst", t: "Sprawdzam dzienniki usługi Caddy, bo serwer HTTPS zgłasza błąd. " }));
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
    const wtracenia = ["Sprawdzam usługę **Caddy** w pliku `danaco_diagnostic.service`, bo serwer HTTPS zgłasza błąd. ", "Dziennik pokazuje błąd certyfikatu pod adresem https://diagnostyka.example.pl/stan, więc sprawdzam termin ważności. "];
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
  if (scenariusz.asystent_rozmowy === "kilka" && !l.wczytaneRozmowy) { l.wczytaneRozmowy = true; wczytajRozmowy(l); }
  if (scenariusz.sesja === "wygasla" || scenariusz.asystent_odpowiedz === "wygasla" && adres === "/api/asystent/zapytanie") {
    odpowiedz(zadanie, wynik, 401, { ok: false, kod: "sesja-wygasla", komunikat: "Zaloguj się, żeby zobaczyć stan serwerów." });
    return true;
  }
  if (obsluzUstawienia(zadanie, wynik, adres.split("?")[0], cialo, odpowiedz, l)) return true;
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
      odpowiedz(zadanie, wynik, 200, stanAsystenta(scenariusz, l));
      return true;
    case "/api/asystent/zapytanie":
      l.zapytania.push({ pytanie: cialo && cialo.pytanie, rozmowa: cialo && cialo.rozmowa, glos: cialo && cialo.glos, ekran: cialo && cialo.ekran, zalaczniki: cialo && cialo.zalaczniki, autoryzacja: zadanie.headers.authorization || null });
      if (scenariusz.asystent_odpowiedz === "zajety") {
        odpowiedz(zadanie, wynik, 409, { ok: false, kod: "asystent-zajety", komunikat: "Asystent odpowiada jeszcze na poprzednie pytanie." });
        return true;
      }
      strumien(zadanie, wynik, naglowki, scenariusz, l, cialo || {});
      return true;
    case "/api/asystent/diagnoza": {
      const chdir = scenariusz.asystent_diagnoza === "chdir";
      odpowiedz(zadanie, wynik, 200, { ok: true, stan: chdir ? "blad" : "ok", sprawdzono: Date.now() / 1000, kontrole: [
        { klucz: "wlaczony", nazwa: "Asystent na tym serwerze", stan: "ok", opis: "Asystent jest włączony i ma konto do pracy.", rada: null },
        { klucz: "miejsce", nazwa: "Konfiguracja Code CLI asystenta", stan: "ok", opis: "Miejsce danaco-official/asystent, konto danaco-nexus-agent.", rada: null },
        chdir ? { klucz: "katalog", nazwa: "Start procesu asystenta", stan: "blad", opis: "Proces asystenta nie wystartuje: jednostka nie weszła do katalogu roboczego (WorkingDirectory) (kod 200).", rada: "To błąd uprawnień na serwerze, nie mikrofonu ani przeglądarki — zgłoś go administratorowi (dziennik usługi danaco-diagnostic)." }
          : { klucz: "katalog", nazwa: "Start procesu asystenta", stan: "ok", opis: "Proces na koncie danaco-nexus-agent wchodzi do katalogu roboczego.", rada: null },
        { klucz: "konta", nazwa: "Konta modelu", stan: "ok", opis: "Wolne konta: 2 z 5.", rada: null },
        { klucz: "rozpoznawanie", nazwa: "Rozpoznawanie mowy (STT)", stan: "ok", opis: "Google", rada: null },
        { klucz: "synteza", nazwa: "Czytanie odpowiedzi (TTS)", stan: "ok", opis: "Google", rada: null },
      ] });
      return true;
    }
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
      l.tempoMowy.push(cialo && cialo.tempo);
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
