// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/*
 * Pomiar czasu na stronie bez ciasteczek i bez zapisu w przeglądarce. Opis i format parametrów: README.md w tym katalogu.
 * Identyfikator odsłony żyje tylko w pamięci strony i nie łączy odsłon ani wizyt.
 */
(function () {
  "use strict";

  var DOZWOLONE_HOSTY = [
    "www.danaco-group.pl",
    "danaco-lex.pl",
    "www.danaco-lex.pl",
    "e-kancelaria.app",
    "www.e-kancelaria.app",
    "danaco-nexus.pl",
    "nexus.danaco-nexus.pl"
  ];
  // Strony logowania, kont i paneli nie są mierzone: odwiedzający jest tam zalogowany albo przechodzi przez odsyłacz z tokenem.
  var STRONY_KONT = /^\/(konto|zaloguj|nowe-haslo|odzyskaj-haslo|potwierdz-adres)(\.html)?(\/|$)/;
  var STRONY_PANELI = /^\/(panel|administracja|zaloguj|potwierdz-email|wypisz)(\/|$)/;
  var STRONY_POMIJANE = {
    "danaco-nexus.pl": STRONY_KONT,
    "e-kancelaria.app": STRONY_PANELI,
    "www.e-kancelaria.app": STRONY_PANELI,
    "danaco-lex.pl": STRONY_PANELI,
    "www.danaco-lex.pl": STRONY_PANELI
  };
  var ADRES_ZBIERANIA = "/_o";
  var WERSJA_FORMATU = "1";
  var MAKS_DLUGOSC_ADRESU = 300;
  var ZNAKI_IDENTYFIKATORA = "abcdefghijklmnopqrstuvwxyz0123456789";
  var DLUGOSC_IDENTYFIKATORA = 10;
  var OPOZNIENIE_PRZEWIJANIA_MS = 250;

  function pomiarWylaczonyPrzezUzytkownika() {
    return navigator.globalPrivacyControl === true ||
      navigator.doNotTrack === "1" || navigator.doNotTrack === "yes" ||
      window.doNotTrack === "1" || navigator.msDoNotTrack === "1";
  }

  if (DOZWOLONE_HOSTY.indexOf(location.hostname) === -1 || pomiarWylaczonyPrzezUzytkownika()) {
    return;
  }

  var odslona = null;
  var wylaczony = false;
  var opoznienieAktualizacji = null;

  // Błąd pomiaru nie może zakłócić strony ani trafić do jej konsoli, więc kończy pomiar na tej stronie.
  function ostroznie(funkcja) {
    return function () {
      try {
        return funkcja.apply(this, arguments);
      } catch (blad) {
        wylaczony = true;
        return undefined;
      }
    };
  }

  function teraz() {
    return window.performance && performance.now ? performance.now() : new Date().getTime();
  }

  function losowyIdentyfikator() {
    var wynik = "";
    var i;
    if (window.crypto && crypto.getRandomValues) {
      var bajty = new Uint8Array(DLUGOSC_IDENTYFIKATORA);
      crypto.getRandomValues(bajty);
      for (i = 0; i < bajty.length; i++) {
        wynik += ZNAKI_IDENTYFIKATORA.charAt(bajty[i] % ZNAKI_IDENTYFIKATORA.length);
      }
      return wynik;
    }
    for (i = 0; i < DLUGOSC_IDENTYFIKATORA; i++) {
      wynik += ZNAKI_IDENTYFIKATORA.charAt(Math.floor(Math.random() * ZNAKI_IDENTYFIKATORA.length));
    }
    return wynik;
  }

  // Segment ścieżki zawierający UUID, ciąg co najmniej 16 znaków szesnastkowych (także po przedrostku) albo długi losowy ciąg
  // base64url bywa kluczem dostępu (np. /wynik/<uuid>), więc do pomiaru trafia jako ":id". Zwykłe słowa połączone myślnikami
  // zostają: o tokenie świadczy mieszanie wielkich i małych liter oraz cyfr, a nie sama długość. Te same reguły stosuje zbieracz.
  var MIN_PRZEJSC_W_TOKENIE = 3;

  function liczbaPrzejsc(ciag) {
    var przejscia = 0;
    for (var i = 1; i < ciag.length; i++) {
      var poprzedni = ciag.charAt(i - 1);
      var znak = ciag.charAt(i);
      if (!/[A-Za-z0-9]/.test(poprzedni) || !/[A-Za-z0-9]/.test(znak)) {
        continue;
      }
      if ((/[a-z]/.test(poprzedni) && /[A-Z0-9]/.test(znak)) || (/[A-Z]/.test(poprzedni) && /[0-9]/.test(znak)) || (/[0-9]/.test(poprzedni) && /[A-Za-z]/.test(znak))) {
        przejscia++;
      }
    }
    return przejscia;
  }

  function ciagWygladaNaToken(ciag) {
    return /[0-9]/.test(ciag) && /[A-Z_]/.test(ciag) && liczbaPrzejsc(ciag) >= MIN_PRZEJSC_W_TOKENIE;
  }

  function ciagMieszanyWygladaNaToken(ciag) {
    return ciag.length >= 12 && /[A-Z]/.test(ciag) && /[a-z]/.test(ciag) && /[0-9]/.test(ciag);
  }

  function wygladaNaIdentyfikator(segment) {
    return /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(segment) ||
      /[0-9a-f]{16,}/i.test(segment) ||
      (/^[A-Za-z0-9_]{16,}$/.test(segment) && /[0-9]/.test(segment) && /[A-Za-z]/.test(segment)) ||
      (segment.match(/[A-Za-z0-9_-]{20,}/g) || []).some(ciagWygladaNaToken) ||
      (segment.match(/[A-Za-z0-9]+/g) || []).some(ciagMieszanyWygladaNaToken);
  }

  // Segment po /s/, /index.php/s/ i /public.php/dav/files/ (udostępnienia Nextcloud) to zawsze klucz dostępu.
  function poPrefiksieTokenu(segmenty, i) {
    if (i >= 1 && segmenty[i - 1] === "s" && (i === 1 || segmenty[i - 2] === "" || segmenty[i - 2] === "index.php")) {
      return true;
    }
    return i >= 4 && segmenty[i - 3] === "public.php" && segmenty[i - 2] === "dav" && segmenty[i - 1] === "files";
  }

  function sciezkaBezIdentyfikatorow(sciezka) {
    var segmenty = sciezka.split("/");
    var wynik = segmenty.slice();
    for (var i = 0; i < segmenty.length; i++) {
      if (segmenty[i] && (wygladaNaIdentyfikator(segmenty[i]) || poPrefiksieTokenu(segmenty, i))) {
        wynik[i] = ":id";
      }
    }
    return wynik.join("/");
  }

  function stronaPomijana() {
    var wzor = STRONY_POMIJANE[location.hostname];
    return wzor ? wzor.test(location.pathname) : false;
  }

  // Wartości parametrów zapytania mogą zawierać dane osobowe i tokeny, więc zostają tylko wartości utm_*.
  function sciezkaBezWartosciParametrow() {
    var wynik = sciezkaBezIdentyfikatorow(location.pathname);
    var zapytanie = location.search.replace(/^\?/, "");
    if (!zapytanie) {
      return wynik;
    }
    var czesci = zapytanie.split("&");
    var zachowane = [];
    for (var i = 0; i < czesci.length; i++) {
      if (!czesci[i]) {
        continue;
      }
      var rownosc = czesci[i].indexOf("=");
      var nazwa = rownosc === -1 ? czesci[i] : czesci[i].slice(0, rownosc);
      zachowane.push(/^utm_/i.test(nazwa) ? czesci[i] : nazwa + "=");
    }
    return zachowane.length ? wynik + "?" + zachowane.join("&") : wynik;
  }

  // Poprzednik bez zapytania i fragmentu, bo mogą zawierać dane osobowe.
  function hostISciezka(adres) {
    if (!adres) {
      return "";
    }
    var element = document.createElement("a");
    element.href = adres;
    var sciezka = element.pathname.charAt(0) === "/" ? element.pathname : "/" + element.pathname;
    return element.host + sciezkaBezIdentyfikatorow(sciezka);
  }

  function procentPrzewiniecia() {
    var korzen = document.documentElement;
    var cialo = document.body;
    var wysokosc = Math.max(korzen.scrollHeight, cialo ? cialo.scrollHeight : 0);
    if (wysokosc <= 0) {
      return 0;
    }
    var okno = window.innerHeight || korzen.clientHeight;
    var gora = window.pageYOffset || korzen.scrollTop || 0;
    return Math.min(100, Math.round(((gora + okno) / wysokosc) * 100));
  }

  function zapiszPrzewiniecie() {
    if (odslona) {
      odslona.przewiniecie = Math.max(odslona.przewiniecie, procentPrzewiniecia());
    }
  }

  function wyslij(rodzaj) {
    if (wylaczony || !odslona || odslona.pominieta) {
      return;
    }
    var parametry = [
      ["v", WERSJA_FORMATU],
      ["e", rodzaj],
      ["i", odslona.id],
      ["s", odslona.sciezka.slice(0, MAKS_DLUGOSC_ADRESU)],
      ["r", odslona.poprzednik.slice(0, MAKS_DLUGOSC_ADRESU)],
      ["c", String(odslona.czas)],
      ["p", String(odslona.przewiniecie)],
      ["w", String(window.innerWidth || 0)],
      ["h", String(window.innerHeight || 0)]
    ];
    var kawalki = [];
    for (var i = 0; i < parametry.length; i++) {
      kawalki.push(parametry[i][0] + "=" + encodeURIComponent(parametry[i][1]));
    }
    var adres = ADRES_ZBIERANIA + "?" + kawalki.join("&");
    if (navigator.sendBeacon && navigator.sendBeacon(adres)) {
      return;
    }
    if (!window.fetch) {
      wylaczony = true;
      return;
    }
    // Brak odpowiedzi zbierania nie może wywołać błędu w konsoli strony ani ponawiania, więc pomiar na tej stronie się kończy.
    fetch(adres, { method: "POST", keepalive: true, credentials: "omit", cache: "no-store" }).catch(function () {
      wylaczony = true;
    });
  }

  function dolaczCzasWidocznosci() {
    if (odslona && odslona.widocznaOd !== null) {
      var kroki = teraz();
      odslona.czas += Math.round(kroki - odslona.widocznaOd);
      odslona.widocznaOd = kroki;
    }
  }

  function rozpocznijOdslone(poprzednik) {
    odslona = {
      id: losowyIdentyfikator(),
      sciezka: sciezkaBezWartosciParametrow(),
      poprzednik: poprzednik,
      czas: 0,
      przewiniecie: 0,
      widocznaOd: document.visibilityState === "hidden" ? null : teraz(),
      koniecWyslany: false,
      pominieta: stronaPomijana()
    };
    zapiszPrzewiniecie();
    wyslij("w");
  }

  function zakonczOdslone() {
    if (!odslona || odslona.koniecWyslany) {
      return;
    }
    dolaczCzasWidocznosci();
    zapiszPrzewiniecie();
    odslona.widocznaOd = null;
    odslona.koniecWyslany = true;
    wyslij("k");
  }

  function wznowOdslone() {
    if (odslona && odslona.widocznaOd === null) {
      odslona.widocznaOd = teraz();
      odslona.koniecWyslany = false;
    }
  }

  function zmianaTrasy() {
    var nowaSciezka = sciezkaBezWartosciParametrow();
    if (!odslona || nowaSciezka === odslona.sciezka) {
      return;
    }
    var poprzednik = location.host + odslona.sciezka.split("?")[0];
    zakonczOdslone();
    rozpocznijOdslone(poprzednik);
  }

  function odczytajPoZmianieWidocznosci() {
    if (document.visibilityState === "hidden") {
      zakonczOdslone();
    } else {
      wznowOdslone();
    }
  }

  function planujAktualizacjePrzewiniecia() {
    if (opoznienieAktualizacji !== null) {
      return;
    }
    opoznienieAktualizacji = window.setTimeout(ostroznie(function () {
      opoznienieAktualizacji = null;
      zapiszPrzewiniecie();
    }), OPOZNIENIE_PRZEWIJANIA_MS);
  }

  function podlaczNawigacjeSpa() {
    var pierwotne = history.pushState;
    if (typeof pierwotne !== "function") {
      return;
    }
    var przedZmiana = ostroznie(zapiszPrzewiniecie);
    var poZmianie = ostroznie(zmianaTrasy);
    history.pushState = function () {
      // Przewinięcie opuszczanej strony trzeba zapisać przed zmianą adresu, bo router często od razu przewija do góry.
      przedZmiana();
      var wynik = pierwotne.apply(this, arguments);
      poZmianie();
      return wynik;
    };
    window.addEventListener("popstate", poZmianie);
  }

  function uruchom() {
    rozpocznijOdslone(hostISciezka(document.referrer));
    document.addEventListener("visibilitychange", ostroznie(odczytajPoZmianieWidocznosci));
    window.addEventListener("pagehide", ostroznie(zakonczOdslone));
    window.addEventListener("pageshow", ostroznie(function (zdarzenie) {
      // Powrót z pamięci podręcznej historii przeglądarki to nowa odsłona, bo poprzednia została zakończona przy wyjściu.
      if (zdarzenie.persisted) {
        rozpocznijOdslone("");
      }
    }));
    window.addEventListener("scroll", ostroznie(planujAktualizacjePrzewiniecia), { passive: true });
    podlaczNawigacjeSpa();
  }

  // Strona wczytana w tle (prerendering) nie jest jeszcze odsłoną widzianą przez użytkownika.
  if (document.prerendering) {
    document.addEventListener("prerenderingchange", ostroznie(uruchom), { once: true });
  } else {
    ostroznie(uruchom)();
  }
}());
