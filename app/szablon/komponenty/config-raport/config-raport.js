import { h } from "../../wspolne/drzewo-dom.js";
import { dataGodzina, ilosc, liczba, ms, odniesienie, tablica, wiekOd } from "../../wspolne/formatowanie.js";
import { adresDanacoConfig, adresMiejscaConfig } from "../../wspolne/trasy.js";
import { ETYKIETY_KATEGORII, STATUSY_ZGODNOSCI, binarkaWiersza, filtrujMiejsca, kluczWiersza, liczbyStatusow, serweryRaportu, sortujMiejsca } from "../../wspolne/config-model.js";
import { czasZWiekiem, plakietkaStatusu } from "../../wspolne/elementy-config.js";
import { blok } from "../blok/blok.js";
import { filtry, filtrListy, pustyPoFiltrze } from "../filtry/filtry.js";
import { plakietka } from "../plakietka/plakietka.js";
import { tabelaStopniowa } from "../lista-stopniowa/lista-stopniowa.js";
import { drugaLinia, linkWiersza, tabela } from "../tabela/tabela.js";

const KLUCZ_FILTRU_RAPORTU = "config-raport";

const ID_TABELI_RAPORTU = "tabela-config-raport";

function komorkaSekcji(m) {
  const sekcje = Object.entries(m.sekcje || {});
  if (!sekcje.length) return null;
  const wypelnione = sekcje.filter(([, s]) => s.wypelniona).length;
  return { tresc: wypelnione + " z " + sekcje.length, opis: sekcje.map(([nazwa, s]) => nazwa + ": " + (s.wypelniona ? s.znaki + " znaków" : "pusta")).join("; ") };
}

function komorkaBinarki(m) {
  const bin = binarkaWiersza(m);
  if (!bin.rodzaj) return null;
  const b = m.binarka || {};
  const drugaLiniaTekst = m.zrodlo === "rejestr" && b.wersja_przypieta && b.wersja_zlozona && b.wersja_przypieta !== b.wersja_zlozona
    ? "przypięta " + b.wersja_przypieta + ", złożona z " + b.wersja_zlozona : bin.wersja;
  return { tresc: [bin.rodzaj, drugaLinia(drugaLiniaTekst, true)], opis: bin.etap ? "Etap wersji miejsca: " + bin.etap + "." : null };
}

function wierszRaportu(m) {
  const nazwa = m.id ? linkWiersza(m.funkcja, adresMiejscaConfig(m.id)) : h("span", { klasa: "tabela-nazwa-wiersza" }, m.funkcja);
  return {
    klucz: kluczWiersza(m),
    komorki: {
      miejsce: { tresc: [nazwa, drugaLinia(m.id || ETYKIETY_KATEGORII[m.rodzaj] || m.rodzaj, !!m.id)] },
      serwer: { tresc: [m.serwer, drugaLinia(m.konto, true)] },
      binarka: komorkaBinarki(m),
      model: m.model ? { tresc: [m.model, drugaLinia(m.wysilek ? "wysiłek: " + m.wysilek : null, false)] } : null,
      konta: tablica(m.konta_claude).length ? { tresc: tablica(m.konta_claude).join(" › "), opis: "Konta Claude w kolejności użycia; po limicie uruchomienie przechodzi na następne." } : null,
      tresc: komorkaSekcji(m),
      ostatnie: { tresc: m.ostatnie_uzycie ? wiekOd(m.ostatnie_uzycie) + " temu" : null, opis: m.ostatnie_uzycie ? "Ostatnie użycie: " + dataGodzina(m.ostatnie_uzycie) + "." : null },
      uruchomienia: { tresc: [liczba(m.uruchomienia.razem, 0), drugaLinia(m.uruchomienia.doba + " w dobie", false)] },
      status: { tresc: plakietkaStatusu((m.zgodnosc || {}).status), opis: ((m.zgodnosc || {}).powody || []).slice(0, 3).join("; ") || null },
    },
  };
}

function blokMiejsc(raport) {
  const f = filtrListy(KLUCZ_FILTRU_RAPORTU);
  const wszystkie = raport.miejsca || [];
  const liczby = liczbyStatusow(wszystkie);
  const grupy = [{ wartosc: "wszystkie", tekst: "Wszystkie", liczba: liczby.wszystkie }].concat(Object.keys(STATUSY_ZGODNOSCI).filter((s) => liczby[s]).map((s) => ({ wartosc: s, tekst: STATUSY_ZGODNOSCI[s].tekst, liczba: liczby[s], opis: STATUSY_ZGODNOSCI[s].opis })));
  const serwery = serweryRaportu(raport);
  const wiersze = sortujMiejsca(filtrujMiejsca(wszystkie, { grupa: f.grupa, serwer: f.serwer, tekst: f.tekst })).map(wierszRaportu);
  return blok({ klucz: "config-raport-miejsca", tytul: "Miejsca i ich zgodność", klasaTytulu: "k-tytul-karty", podtytul: "Nazwa miejsca prowadzi do porównania piętnastu elementów profilu z faktycznym uruchomieniem, z powodem przy każdym." },
    filtry({
      klucz: KLUCZ_FILTRU_RAPORTU, etykieta: "Zgodność miejsc", grupy, listy: [ID_TABELI_RAPORTU], szukaj: "Szukaj miejsca, konta albo modelu",
      wymiary: serwery.length > 1 ? [{ pole: "serwer", etykieta: "Serwer", opcje: [{ wartosc: "wszystkie", tekst: "Oba serwery" }].concat(serwery.map((s) => ({ wartosc: s, tekst: s }))) }] : [],
    }),
    tabelaStopniowa({
      id: ID_TABELI_RAPORTU, rejestr: "configRaport", etykieta: "Raport miejsc Code CLI",
      kolumny: [
        { id: "miejsce", naglowek: "Miejsce", glowna: true }, { id: "serwer", naglowek: "Serwer i konto", priorytet: 2 }, { id: "binarka", naglowek: "Binarka", priorytet: 3 }, { id: "model", naglowek: "Model", priorytet: 2, klasa: "tabela-wasko" },
        { id: "konta", naglowek: "Konta Claude", priorytet: 3 }, { id: "tresc", naglowek: "Treść", priorytet: 4 }, { id: "ostatnie", naglowek: "Ostatnie użycie", priorytet: 3 },
        { id: "uruchomienia", naglowek: "Uruchomienia", liczba: true, priorytet: 2 }, { id: "status", naglowek: "Zgodność" },
      ],
      wiersze, start: 15, krok: 15,
      pusty: wszystkie.length ? pustyPoFiltrze(KLUCZ_FILTRU_RAPORTU, [ID_TABELI_RAPORTU], "Żadna pozycja nie pasuje do filtra.") : "Rejestr miejsc jest pusty.",
    }));
}

function opisOdpoczynku(konto) {
  const doKiedy = ms(konto.odpoczywa_do);
  if (doKiedy !== null && doKiedy > odniesienie()) return plakietka("uwaga", "Odpoczywa do " + dataGodzina(konto.odpoczywa_do), "Konto osiągnęło limit i nie jest używane, dopóki nie minie ten czas.");
  return plakietka("ok", "Dostępne", "Konto nie ma aktywnego limitu.");
}

const RODZAJE_LIMITU = { five_hour: "okno 5 godzin", seven_day: "okno tygodniowe" };

/* Limit konta z asystenta to obiekt (rodzaj okna, status, zużycie w procentach), a nie tekst: wypisany wprost dałby „[object Object]”. */
function opisLimitu(limit) {
  if (!limit || typeof limit !== "object") return limit ? String(limit) : null;
  const okno = RODZAJE_LIMITU[limit.rodzaj] || (limit.rodzaj ? String(limit.rodzaj) : "limit");
  const zuzycie = Number.isFinite(limit.uzycie_proc) ? limit.uzycie_proc + "% zużycia" : (limit.status ? String(limit.status) : null);
  return zuzycie ? okno + ": " + zuzycie : okno;
}

function blokKont(raport) {
  const konta = tablica(raport.konta_claude);
  return blok({ klucz: "config-konta-claude", tytul: "Konta Claude właściciela", klasaTytulu: "k-tytul-karty", podtytul: "Rotacja konta płatnika: uruchomienie przechodzi na następne konto, gdy poprzednie osiągnie limit." },
    tabela({
      id: "tabela-config-konta", rejestr: "configKonta", etykieta: "Konta Claude w rotacji",
      kolumny: [{ id: "konto", naglowek: "Konto", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "limit", naglowek: "Limit", priorytet: 2 }],
      wiersze: konta.map((k) => ({ klucz: k.nazwa, komorki: { konto: { tresc: h("span", { klasa: "tabela-nazwa-wiersza" }, k.nazwa) }, stan: { tresc: opisOdpoczynku(k) }, limit: opisLimitu(k.limit) } })),
      pusty: "Strona nie zna żadnego konta Claude w rotacji.",
    }));
}

function blokWersji(raport) {
  const serwery = serweryRaportu(raport);
  return blok({ klucz: "config-raport-wersje", tytul: "Wersje Code CLI na serwerach", klasaTytulu: "k-tytul-karty", link: { tekst: "Wersje Code CLI", adres: adresDanacoConfig("wersje") } },
    tabela({
      id: "tabela-config-raport-wersje", rejestr: "configRaportWersje", etykieta: "Wersje Code CLI na serwerach",
      kolumny: [{ id: "serwer", naglowek: "Serwer", glowna: true }, { id: "produkcja", naglowek: "Produkcja" }, { id: "przedsionek", naglowek: "Przedsionek", priorytet: 2 }, { id: "stan", naglowek: "Aktualizacja" }],
      wiersze: serwery.map((s) => {
        const w = (raport.wersje || {})[s] || {};
        return {
          klucz: s,
          komorki: {
            serwer: { tresc: h("span", { klasa: "tabela-nazwa-wiersza" }, s) },
            produkcja: w.dostepne ? ((w.produkcja || {}).wersja || null) : null,
            przedsionek: w.dostepne ? ((w.przedsionek || {}).wersja || null) : null,
            stan: { tresc: w.dostepne === false ? plakietka("neutralna", "Brak danych", w.powod || "Automat wersji nie zapisał stanu.") : (w.aktualizacja || {}).tekst || null, opis: w.zapisano ? "Stan automatu z " + czasZWiekiem(w.zapisano) + "." : null },
          },
        };
      }),
      pusty: "Raport nie zawiera wersji Code CLI.",
    }));
}

export function trescRaportu(raport) {
  return [blokMiejsc(raport), blokKont(raport), blokWersji(raport), h("p", { klasa: "k-maly", klucz: "config-raport-liczba" }, "Razem " + ilosc((raport.miejsca || []).length, "pozycja", "pozycje", "pozycji") + " z obu serwerów.")];
}
