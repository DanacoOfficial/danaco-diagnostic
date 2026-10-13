import { h } from "../../wspolne/drzewo-dom.js";
import { dataGodzina, ilosc, liczba, tekstLub, wiekOd } from "../../wspolne/formatowanie.js";
import { adresMiejscaConfig } from "../../wspolne/trasy.js";
import {
  ETYKIETY_KATEGORII, STATUSY_ZGODNOSCI, binarkaWiersza, filtrujMiejsca, kluczWiersza, liczbyStatusow, opisBinarki, opisPrzechwytywania, serweryRaportu, sortujMiejsca,
} from "../../wspolne/config-model.js";
import { czasZWiekiem, plakietkaStatusu } from "../../wspolne/elementy-config.js";
import { blok } from "../blok/blok.js";
import { filtry, filtrListy, pustyPoFiltrze } from "../filtry/filtry.js";
import { komunikat } from "../komunikat/komunikat.js";
import { plakietka } from "../plakietka/plakietka.js";
import { rozwijanyBlok } from "../rozwijany-blok/rozwijany-blok.js";
import { tabelaStopniowa } from "../lista-stopniowa/lista-stopniowa.js";
import { drugaLinia, linkWiersza, tabela } from "../tabela/tabela.js";
import { faktySzczegolow } from "../szczegoly/szczegoly.js";

const KLUCZ_FILTRU_URUCHOMIEN = "config-uruchomienia";

const ID_TABELI_URUCHOMIEN = "tabela-config-uruchomienia";

function wierszPrzechwytywania(raport, serwer) {
  const wpis = raport.serwery[serwer];
  const p = raport.przechwytywanie[serwer];
  if (!wpis) {
    return { klucz: serwer, komorki: { serwer: { tresc: h("span", { klasa: "tabela-nazwa-wiersza" }, serwer) }, tryb: { tresc: plakietka("neutralna", "Brak raportu", (raport.niedostepne || {})[serwer] || "Serwer nie przekazał raportu.") } } };
  }
  const tryb = opisPrzechwytywania(p);
  const u = wpis.uruchomienia || {};
  return {
    klucz: serwer,
    komorki: {
      serwer: { tresc: h("span", { klasa: "tabela-nazwa-wiersza" }, serwer) },
      tryb: { tresc: plakietka(tryb.poziom, tryb.tekst, tryb.opis) },
      razem: { tresc: [liczba(u.razem, 0), drugaLinia(u.ograniczone ? "najnowsze, dziennik obcięty" : "z " + (u.okno_dni || 30) + " dni", false),
        p && p.odrzucone_przez_limit > 0 ? drugaLinia("nie zapisano: " + liczba(p.odrzucone_przez_limit, 0), false, "Uruchomienia odrzucone, bo plik doby dziennika osiągnął limit rozmiaru (liczone od startu usługi).") : null] },
      doba: liczba(u.doba, 0),
      trwajace: liczba(u.trwajace, 0),
      nieodczytane: { tresc: liczba(p && p.nieodczytane_zdarzenia, 0), opis: "Zdarzenia startu procesu, których proces zniknął przed odczytem. Rosną przy bardzo krótkich procesach i dużym obciążeniu." },
      zebrano: { tresc: wiekOd(wpis.zebrano) ? wiekOd(wpis.zebrano) + " temu" : null, opis: wpis.zebrano ? "Raport zebrany " + dataGodzina(wpis.zebrano) + "." : null },
    },
  };
}

function blokPrzechwytywania(raport) {
  const serwery = serweryRaportu(raport);
  const ograniczone = serwery.filter((s) => raport.serwery[s] && !["zdarzenia+skan"].includes((raport.przechwytywanie[s] || {}).tryb));
  return blok({ klucz: "config-przechwytywanie", tytul: "Wychwytywanie uruchomień", klasaTytulu: "k-tytul-karty", podtytul: "Każde uruchomienie Claude na serwerze trafia do dziennika niezależnie od rejestru miejsc, także sesje właściciela i procesy trwające kilka sekund." },
    ograniczone.length ? komunikat("uwaga", "Wychwytywanie działa w ograniczonym trybie na: " + ograniczone.join(", ") + ". Krótkie uruchomienia mogą nie trafić do dziennika.", null) : null,
    tabela({
      id: "tabela-config-przechwytywanie", rejestr: "configPrzechwytywanie", etykieta: "Wychwytywanie uruchomień na serwerach",
      kolumny: [
        { id: "serwer", naglowek: "Serwer", glowna: true }, { id: "tryb", naglowek: "Tryb" }, { id: "razem", naglowek: "W oknie", liczba: true }, { id: "doba", naglowek: "Doba", liczba: true },
        { id: "trwajace", naglowek: "Trwają", liczba: true }, { id: "nieodczytane", naglowek: "Nieodczytane", liczba: true, priorytet: 2 }, { id: "zebrano", naglowek: "Zebrano", priorytet: 3 },
      ],
      wiersze: serwery.map((s) => wierszPrzechwytywania(raport, s)),
      pusty: "Raport nie zawiera żadnego serwera.",
    }));
}

function komorkaMiejsca(m) {
  const nazwa = m.id ? linkWiersza(m.funkcja, adresMiejscaConfig(m.id)) : h("span", { klasa: "tabela-nazwa-wiersza" }, m.funkcja);
  return [nazwa, drugaLinia(m.id || ETYKIETY_KATEGORII[m.rodzaj] || m.rodzaj, !!m.id)];
}

function wierszMiejsca(m) {
  const bin = binarkaWiersza(m);
  const status = (m.zgodnosc || {}).status;
  return {
    klucz: kluczWiersza(m),
    komorki: {
      miejsce: { tresc: komorkaMiejsca(m) },
      serwer: { tresc: [m.serwer, drugaLinia(m.konto, true)] },
      binarka: bin.rodzaj ? { tresc: [bin.rodzaj, drugaLinia(bin.wersja, true)], opis: bin.etap ? "Etap wersji miejsca: " + bin.etap + "." : null } : null,
      model: m.model ? { tresc: [m.model, drugaLinia(m.wysilek ? "wysiłek: " + m.wysilek : null, false)] } : null,
      ostatnie: { tresc: m.ostatnie_uzycie ? wiekOd(m.ostatnie_uzycie) + " temu" : null, opis: m.ostatnie_uzycie ? "Ostatnie użycie: " + dataGodzina(m.ostatnie_uzycie) + "." : null },
      uruchomienia: { tresc: [liczba(m.uruchomienia.razem, 0), drugaLinia(m.uruchomienia.doba + " w dobie" + (m.uruchomienia.trwajace ? ", " + m.uruchomienia.trwajace + " trwa" : ""), false)] },
      status: { tresc: plakietkaStatusu(status), opis: ((m.zgodnosc || {}).powody || []).slice(0, 3).join("; ") || null },
    },
  };
}

function kolumnyUruchomien() {
  return [
    { id: "miejsce", naglowek: "Miejsce", glowna: true }, { id: "serwer", naglowek: "Serwer i konto", priorytet: 2 }, { id: "binarka", naglowek: "Binarka", priorytet: 3 }, { id: "model", naglowek: "Model", priorytet: 3 },
    { id: "ostatnie", naglowek: "Ostatnie użycie", priorytet: 2 }, { id: "uruchomienia", naglowek: "Uruchomienia", liczba: true }, { id: "status", naglowek: "Zgodność" },
  ];
}

function blokListy(raport) {
  const f = filtrListy(KLUCZ_FILTRU_URUCHOMIEN);
  const wszystkie = raport.miejsca || [];
  const liczby = liczbyStatusow(wszystkie);
  const grupy = [{ wartosc: "wszystkie", tekst: "Wszystkie", liczba: liczby.wszystkie }].concat(Object.keys(STATUSY_ZGODNOSCI).filter((s) => liczby[s]).map((s) => ({ wartosc: s, tekst: STATUSY_ZGODNOSCI[s].tekst, liczba: liczby[s], opis: STATUSY_ZGODNOSCI[s].opis })));
  const serwery = serweryRaportu(raport);
  const wiersze = sortujMiejsca(filtrujMiejsca(wszystkie, { grupa: f.grupa, serwer: f.serwer, konto: f.konto, tekst: f.tekst })).map(wierszMiejsca);
  // Wymiar „Konto”: miejsca każdego konta systemowego osobno (każde miejsce ma pełny katalog pozycji Code CLI).
  const konta = [...new Set(wszystkie.map((m) => m.konto).filter(Boolean))].sort((a, b) => String(a).localeCompare(String(b), "pl"));
  const wymiarKont = konta.length > 1
    ? [{ pole: "konto", etykieta: "Konto", opcje: [{ wartosc: "wszystkie", tekst: "Wszystkie konta" }].concat(konta.map((k) => ({ wartosc: k, tekst: k + " (" + wszystkie.filter((m) => m.konto === k).length + ")" }))) }]
    : [];
  return blok({ klucz: "config-uruchomienia", tytul: "Uruchomienia według miejsc", klasaTytulu: "k-tytul-karty", podtytul: "Uruchomienia z ostatnich " + (((raport.serwery[serwery[0]] || {}).uruchomienia || {}).okno_dni || 30) + " dni, zebrane w grupy: miejsce z rejestru albo ten sam proces, konto i jednostka." },
    filtry({
      klucz: KLUCZ_FILTRU_URUCHOMIEN, etykieta: "Zgodność uruchomień", grupy, listy: [ID_TABELI_URUCHOMIEN], szukaj: "Szukaj miejsca, konta albo modelu",
      wymiary: (serwery.length > 1 ? [{ pole: "serwer", etykieta: "Serwer", opcje: [{ wartosc: "wszystkie", tekst: "Oba serwery" }].concat(serwery.map((s) => ({ wartosc: s, tekst: s }))) }] : []).concat(wymiarKont),
    }),
    tabelaStopniowa({
      id: ID_TABELI_URUCHOMIEN, rejestr: "configUruchomienia", etykieta: "Uruchomienia według miejsc", kolumny: kolumnyUruchomien(), wiersze, start: 15, krok: 15,
      pusty: wszystkie.length ? pustyPoFiltrze(KLUCZ_FILTRU_URUCHOMIEN, [ID_TABELI_URUCHOMIEN], "Żadna pozycja nie pasuje do filtra.") : "W okresie przechwytywania nie było żadnego uruchomienia Claude.",
    }));
}

function szczegolyUruchomienia(m) {
  const z = m.zgodnosc || {};
  const u = z.ocenione_uruchomienie;
  const klucz = "config-pozarejestrem|" + kluczWiersza(m);
  const podsumowanie = [h("span", null, m.funkcja), h("span", { klasa: "przyciszone" }, m.konto + " · " + m.serwer), plakietkaStatusu(z.status)];
  if (!u) return rozwijanyBlok(klucz, podsumowanie, h("p", null, "Brak szczegółów uruchomienia."), false);
  const bin = opisBinarki(u.binarka);
  const fakty = faktySzczegolow([
    ["Początek", czasZWiekiem(u.start)], ["Koniec", u.koniec ? czasZWiekiem(u.koniec) : "trwa"], ["Numer procesu", u.pid === undefined ? null : String(u.pid)], ["Kategoria", ETYKIETY_KATEGORII[u.kategoria] || u.kategoria],
    ["Tryb", u.tryb], ["Model", u.model], ["Wysiłek", u.wysilek], ["Binarka", bin ? bin.rodzaj + (bin.wersja ? " " + bin.wersja : "") + " (" + tekstLub(u.binarka.sciezka, "—") + ")" : null],
    ["Projekt", u.projekt], ["Jednostka", u.jednostka], ["Katalog roboczy", u.katalog_roboczy, null, "mono"], ["Polecenie", u.polecenie, null, "mono"],
    ["Liczba uruchomień", ilosc(m.uruchomienia.razem, "uruchomienie", "uruchomienia", "uruchomień")],
  ]);
  const powody = (z.powody || []).length ? h("ul", { klasa: "config-uruchomienia-powody" }, z.powody.map((p, i) => h("li", { klucz: klucz + "|p|" + i }, p))) : null;
  return rozwijanyBlok(klucz, podsumowanie, [powody, fakty], false);
}

function blokPozaRejestrem(raport) {
  const poza = sortujMiejsca((raport.miejsca || []).filter((m) => !m.id));
  if (!poza.length) return null;
  return blok({ klucz: "config-poza-rejestrem", tytul: "Uruchomienia poza rejestrem", klasaTytulu: "k-tytul-karty", podtytul: "Claude uruchomiony bez miejsca w rejestrze: sesje właściciela, aplikacje i usługi. Rozwiń pozycję, żeby zobaczyć ostatnie uruchomienie." },
    h("div", { klasa: "config-uruchomienia-lista" }, poza.map(szczegolyUruchomienia)));
}

export function trescUruchomien(raport) {
  return [blokPrzechwytywania(raport), blokListy(raport), blokPozaRejestrem(raport)];
}
