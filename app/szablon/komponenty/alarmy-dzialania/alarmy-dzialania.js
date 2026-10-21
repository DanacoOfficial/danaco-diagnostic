import { app } from "../../wspolne/stale.js";
import { dataGodzina, ms, tablica, tekstLub, wiek } from "../../wspolne/formatowanie.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresObszaru, idAlarmu } from "../../wspolne/trasy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { tabelaStopniowa } from "../lista-stopniowa/lista-stopniowa.js";
import { blok } from "../blok/blok.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { ETYKIETY_ALARMOW } from "../alarm/alarm.js";
import { OBSZARY_ALARMOW, POZIOM_PLAKIETKI } from "../../wspolne/dla-obszarow.js";
import { akcjeUslugi, uslugi, zadanieTimera } from "../uslugi/uslugi.js";
import { kontekstUruchomZadanie, nazwaZadania } from "../zadania/zadania.js";
import { skroconyTekst } from "../historia-napraw/historia-napraw.js";
import { formularzZarzadzania, pobierzOdczytZarzadzania, poleWyboru, wpisZarzadzania } from "../../wspolne/zarzadzanie.js";
import { kolejnoscSerwerow, kontekstSerwera } from "../../wspolne/serwery.js";
import { sekcjaSzczegolow } from "../szczegoly/szczegoly.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { kontekstAkcjiUslugi, otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { przyciskiNaprawyAlarmu } from "../repair-actions/repair-actions-ladowanie.js";
import { przyciskiNaprawyKolejki } from "../centrum-napraw/centrum-napraw-ladowanie.js";

/* ---------- Alarmy: wyciszanie, szybkie działania, historia i informacje na Pulpicie, przedrostek „alarmy-dzialania-” ----------
   Wyciszenie trzyma serwer alarmu (pole `wyciszony`), historię zapisuje każdy serwer sam. */
const ALARMY_DZIALANIA = { otwarte: new Set(), odczyt: "alarmy-historia", odswiezanieMs: 60000, maksInformacjiNaPulpicie: 3, idTabeli: "tabela-historia-alarmow" };

export const CZASY_WYCISZENIA_ALARMU = [
  { na: "1h", tekst: "1 godz.", opis: "1 godzinę" },
  { na: "4h", tekst: "4 godz.", opis: "4 godziny" },
  { na: "24h", tekst: "24 godz.", opis: "24 godziny" },
  { na: "rano", tekst: "Do rana", opis: "do najbliższej godziny 8:00 rano" },
];

Object.assign(OPISY, {
  alarmyDzialania: {
    wycisz: "Wyłącza na wybrany czas (najdłużej dobę) e-maile i powiadomienia na telefon o tym alarmie. Alarm zostaje na liście i na pulpicie z dopiskiem „wyciszony”. Wymaga potwierdzenia.",
    czas: (c) => "Wycisza alarm na " + c.opis + ". Wymaga potwierdzenia.",
    zdejmij: "Przywraca powiadomienia o tym alarmie. Wymaga potwierdzenia.",
    wyciszony: "Ten alarm jest wyciszony: nie wysyła e-maila ani powiadomienia na telefon do podanej chwili. Wyciszenie można zdjąć w karcie alarmu.",
    uruchomUsluge: "Uruchamia zatrzymaną usługę, której dotyczy alarm. Wymaga potwierdzenia.",
    filtrSerwer: "Serwer, którego minione alarmy są pokazane.",
    filtrRodzaj: "Pokazuje tylko minione alarmy wybranego rodzaju, np. dysk, usługa albo zadanie.",
    wyczysc: "Przywraca bieżący serwer i wszystkie rodzaje alarmów.",
    ponow: "Pobiera historię alarmów jeszcze raz. Niczego nie zmienia na serwerze.",
  },
});

Object.assign(OPISY.kolumny, {
  alarmyHistoria: {
    od: "Kiedy alarm się pojawił.",
    do: "Kiedy alarm minął, czyli przestał być widoczny na liście alarmów.",
    czas: "Jak długo alarm trwał.",
    serwer: "Serwer, na którym wystąpił alarm.",
    rodzaj: "Czego dotyczył alarm: dysk, usługa, zadanie i tak dalej.",
    poziom: "Waga alarmu w chwili, gdy trwał. Zmiana poziomu kończy jeden alarm i zaczyna drugi.",
    opis: "Co się działo, według ostatniego opisu alarmu.",
  },
});

export function wyciszenieAlarmu(a) {
  const w = a && typeof a === "object" ? a.wyciszony : null;
  const koniec = w && typeof w === "object" ? ms(w.do) : null;
  return koniec !== null && koniec > Date.now() ? { od: w.od, do: w.do } : null;
}

export function koniecWyciszeniaTekst(w) {
  return (dataGodzina(w.do) || "—").replace(/^dziś /, "godz. ").replace(/^jutro /, "jutra ");
}

export function plakietkaWyciszenia(w, klucz) {
  return plakietka("neutralna", "Wyciszony do " + koniecWyciszeniaTekst(w), OPISY.alarmyDzialania.wyciszony, klucz);
}

function kluczAlarmuDzialan(nazwa, a) {
  return "alarmy-dzialania|" + nazwa + "|" + idAlarmu(a);
}

function kontekstWyciszeniaAlarmu(a, serwer, czas) {
  return {
    serwer, akcja: "wycisz-alarm", cel: { alarm: a.id, na: czas.na }, kicker: "Alarm", tytul: "Wyciszyć alarm?", przycisk: "Wycisz alarm",
    tytulSukcesu: "Alarm wyciszony", tytulBledu: "Nie wyciszono alarmu",
    fakty: [["Serwer", serwer], ["Alarm", tekstLub(a.tekst, "Alarm bez opisu.")], ["Na", czas.opis]],
    coSieStanie: ["Alarm zostanie na liście i na pulpicie z dopiskiem „wyciszony” i czasem końca.", "Do końca wyciszenia diagnostyka nie wyśle o nim e-maila ani powiadomienia na telefon."],
    ryzyko: { poziom: "srednie", powod: "O krytycznym problemie nie dostaniesz wiadomości, dopóki wyciszenie trwa." },
    cofniecie: "Tak: wyciszenie można zdjąć w karcie alarmu w każdej chwili, a samo wygasa o podanej godzinie.",
    ostrzezenia: [],
  };
}

function kontekstZdjeciaWyciszeniaAlarmu(a, serwer) {
  const w = wyciszenieAlarmu(a);
  return {
    serwer, akcja: "zdejmij-wyciszenie-alarmu", cel: { alarm: a.id }, kicker: "Alarm", tytul: "Zdjąć wyciszenie alarmu?", przycisk: "Zdejmij wyciszenie",
    tytulSukcesu: "Wyciszenie zdjęte", tytulBledu: "Nie zdjęto wyciszenia",
    fakty: [["Serwer", serwer], ["Alarm", tekstLub(a.tekst, "Alarm bez opisu.")], ["Wyciszony do", w ? koniecWyciszeniaTekst(w) : null]],
    coSieStanie: ["Jeśli problem nadal trwa, diagnostyka znów wyśle o nim e-mail i powiadomienie na telefon."],
    ryzyko: { poziom: "niskie", powod: "Zdjęcie wyciszenia niczego nie zmienia w samym problemie." },
    cofniecie: "Tak: alarm można wyciszyć jeszcze raz.", ostrzezenia: [],
  };
}

function alarmyDzialaniaPrzyciskiCzasow(a, nazwa, ctx) {
  const klucz = kluczAlarmuDzialan(nazwa, a);
  return CZASY_WYCISZENIA_ALARMU.map((c) => przyciskAkcji({
    klucz: klucz + "|wycisz|" + c.na, tekst: c.tekst, maly: true, dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
    etykietaDostepna: "Wycisz alarm na " + c.opis + ": " + skroconyTekst(tekstLub(a.tekst, "alarm"), 80),
    opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : OPISY.alarmyDzialania.czas(c),
    dziala: () => otworzOknoAkcji(kontekstWyciszeniaAlarmu(a, nazwa, c)),
  }));
}

function alarmyDzialaniaPrzyciskZdjecia(a, nazwa, ctx) {
  return przyciskAkcji({
    klucz: kluczAlarmuDzialan(nazwa, a) + "|zdejmij", tekst: "Zdejmij wyciszenie", maly: true, dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
    etykietaDostepna: "Zdejmij wyciszenie alarmu: " + skroconyTekst(tekstLub(a.tekst, "alarm"), 80),
    opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : OPISY.alarmyDzialania.zdejmij,
    dziala: () => otworzOknoAkcji(kontekstZdjeciaWyciszeniaAlarmu(a, nazwa)),
  });
}

function alarmyDzialaniaMenuWyciszenia(a, nazwa, ctx) {
  const klucz = kluczAlarmuDzialan(nazwa, a);
  return h("details", {
    klasa: "alarmy-dzialania-menu", klucz: klucz + "|menu", open: ALARMY_DZIALANIA.otwarte.has(klucz) ? true : null,
    ontoggle: (e) => { if (e.currentTarget.open) ALARMY_DZIALANIA.otwarte.add(klucz); else ALARMY_DZIALANIA.otwarte.delete(klucz); },
  },
  h("summary", { klasa: "alarmy-dzialania-przelacznik", opis: OPISY.alarmyDzialania.wycisz, "aria-label": "Wycisz alarm na czas: " + skroconyTekst(tekstLub(a.tekst, "alarm"), 80) },
    h("span", null, "Wycisz"), ikona("szewron", "alarmy-dzialania-szewron")),
  h("div", { klasa: "alarmy-dzialania-czasy", rola: "group", "aria-label": "Na jak długo wyciszyć", klucz: klucz + "|czasy" }, alarmyDzialaniaPrzyciskiCzasow(a, nazwa, ctx)));
}

function alarmyDzialaniaSzybkie(a, nazwa, st, ctx) {
  const klucz = kluczAlarmuDzialan(nazwa, a);
  // Najpierw naprawa przygotowana w kolejce (zatwierdzenie albo „w toku”), potem przyciski „Przygotuj naprawę” i szybkie działania.
  const zKolejki = przyciskiNaprawyKolejki(a, nazwa, st, ctx, klucz);
  if (zKolejki.length) return zKolejki;
  return [...przyciskiNaprawyAlarmu(a, nazwa, st, ctx), ...alarmyDzialaniaSzybkieUslugiIZadania(a, nazwa, st, ctx, klucz)];
}

/* „Uruchom usługę” przy alarmie usługi, która nie działa, i „Uruchom teraz” przy alarmie zadania; oba otwierają zwykłe okno naprawy. */
function alarmyDzialaniaSzybkieUslugiIZadania(a, nazwa, st, ctx, klucz) {
  const cel = typeof a.cel === "string" ? a.cel : null;
  if (!cel || !st) return [];
  if (a.obszar === "usluga" || a.obszar === "powiadomienie") {
    const u = uslugi(st).find((x) => x.jednostka === cel);
    if (!u || u.stan === "dziala" || !akcjeUslugi(u).includes("uruchom-usluge")) return [];
    return [przyciskAkcji({
      klucz: klucz + "|usluga", tekst: "Uruchom usługę", maly: true, dostepna: !ctx.blokada, powodBlokady: ctx.blokada, etykietaDostepna: "Uruchom usługę " + u.jednostka,
      opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : OPISY.alarmyDzialania.uruchomUsluge, dziala: () => otworzOknoAkcji(kontekstAkcjiUslugi("uruchom-usluge", u, nazwa)),
    })];
  }
  if (a.obszar === "zadanie") {
    const z = zadanieTimera(st, cel);
    if (!z || !z.uruchom_mozliwe || z.dziala_teraz) return [];
    return [przyciskAkcji({
      klucz: klucz + "|zadanie", tekst: "Uruchom teraz", maly: true, dostepna: !ctx.blokada, powodBlokady: ctx.blokada, etykietaDostepna: "Uruchom teraz zadanie " + nazwaZadania(z),
      opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : OPISY.zadania.uruchom, dziala: () => otworzOknoAkcji(kontekstUruchomZadanie(z, nazwa)),
    })];
  }
  return [];
}

export function alarmyDzialaniaKarty(a, nazwa, st) {
  if (typeof a.id !== "string" || !a.id) return null;
  const ctx = kontekstSerwera(nazwa);
  if (ctx.niedostepny) return null;
  const wyciszenie = wyciszenieAlarmu(a);
  const szybkie = alarmyDzialaniaSzybkie(a, nazwa, st, ctx);
  const wyciszanie = wyciszenie ? alarmyDzialaniaPrzyciskZdjecia(a, nazwa, ctx) : (a.poziom === "krytyczny" ? alarmyDzialaniaMenuWyciszenia(a, nazwa, ctx) : null);
  return szybkie.length || wyciszanie ? h("div", { klasa: "alarmy-dzialania-wiersz", klucz: "dzialania" }, szybkie, wyciszanie) : null;
}

export function alarmyDzialaniaSekcja(a, nazwa, st) {
  const ctx = kontekstSerwera(nazwa);
  if (typeof a.id !== "string" || !a.id || ctx.niedostepny) return null;
  const wyciszenie = wyciszenieAlarmu(a);
  const szybkie = alarmyDzialaniaSzybkie(a, nazwa, st, ctx);
  if (a.poziom !== "krytyczny" && !wyciszenie && !szybkie.length) return null;
  return sekcjaSzczegolow("alarm-dzialania", "Co możesz zrobić",
    szybkie.length ? h("div", { klasa: "alarmy-dzialania-wiersz", klucz: "szybkie" }, szybkie) : null,
    wyciszenie
      ? [komunikat("info", "Alarm jest wyciszony do " + koniecWyciszeniaTekst(wyciszenie) + ". Do tego czasu diagnostyka nie wysyła o nim e-maila ani powiadomienia na telefon."),
        h("div", { klasa: "alarmy-dzialania-wiersz", klucz: "zdejmij" }, alarmyDzialaniaPrzyciskZdjecia(a, nazwa, ctx))]
      : (a.poziom === "krytyczny"
        ? [h("p", { klucz: "wycisz-opis" }, "Wycisz alarm, żeby diagnostyka nie wysyłała o nim e-maila ani powiadomienia na telefon przez wybrany czas (najdłużej dobę). Alarm zostanie na liście i na pulpicie z dopiskiem „wyciszony”."),
          h("div", { klasa: "alarmy-dzialania-wiersz", rola: "group", "aria-label": "Na jak długo wyciszyć", klucz: "czasy" }, alarmyDzialaniaPrzyciskiCzasow(a, nazwa, ctx))]
        : null));
}

/* Historia minionych alarmów: odczyt z każdego dostępnego serwera, jedna lista, filtr serwera i rodzaju. */
function alarmyDzialaniaSerweryHistorii() {
  return kolejnoscSerwerow().filter((n) => { const c = kontekstSerwera(n); return !c.wylaczony && !c.niedostepny; });
}

function alarmyDzialaniaKluczOdczytu(serwer) {
  return serwer + "|" + ALARMY_DZIALANIA.odczyt;
}

export function pobierzHistorieAlarmowGdyPotrzebna(t) {
  if (!t || t.widok !== "obszar" || t.obszar !== "alarmy" || !app.sesja || app.tryb !== "na-zywo" || !app.adres) return;
  for (const n of alarmyDzialaniaSerweryHistorii()) {
    const klucz = alarmyDzialaniaKluczOdczytu(n);
    const w = wpisZarzadzania(klucz);
    if (!w.trwa && Date.now() - w.pobrano >= ALARMY_DZIALANIA.odswiezanieMs) pobierzOdczytZarzadzania(n, ALARMY_DZIALANIA.odczyt, {}, klucz);
  }
}

function alarmyDzialaniaFiltr(ctx) {
  return formularzZarzadzania("alarmy-historia|" + ctx.nazwa, { serwer: ctx.nazwa, rodzaj: "wszystkie" });
}

function alarmyDzialaniaZmienFiltr(f, zmiana) {
  Object.assign(f, zmiana);
  delete app.ui.listy[ALARMY_DZIALANIA.idTabeli];
  odswiezWidok();
}

function alarmyDzialaniaWpisyHistorii(serwery) {
  const wpisy = [];
  for (const n of serwery) {
    const dane = wpisZarzadzania(alarmyDzialaniaKluczOdczytu(n)).dane;
    for (const x of tablica(dane && dane.wpisy)) {
      if (x && typeof x === "object" && ms(x.od) !== null && ms(x.do) !== null) wpisy.push(Object.assign({}, x, { serwer: n }));
    }
  }
  return wpisy.sort((x, y) => ms(y.do) - ms(x.do));
}

function alarmyDzialaniaCzasTrwania(w) {
  const sekundy = (ms(w.do) - ms(w.od)) / 1000;
  return sekundy < 60 ? "poniżej minuty" : wiek(sekundy);
}

function alarmyDzialaniaTabela(wpisy, zSerwerem) {
  const kolumny = [
    { id: "od", naglowek: "Początek", glowna: true }, { id: "do", naglowek: "Koniec" }, { id: "czas", naglowek: "Czas trwania", priorytet: 2 },
    { id: "opis", naglowek: "Opis", szeroka: true }, ...(zSerwerem ? [{ id: "serwer", naglowek: "Serwer", priorytet: 2 }] : []),
    { id: "poziom", naglowek: "Poziom", priorytet: 3 }, { id: "rodzaj", naglowek: "Rodzaj", priorytet: 4 },
  ];
  const wiersze = wpisy.map((w, i) => ({
    klucz: w.serwer + "|" + w.id + "|" + w.od + "|" + i,
    komorki: {
      od: dataGodzina(w.od) || "—", do: dataGodzina(w.do) || "—", czas: alarmyDzialaniaCzasTrwania(w),
      serwer: { tresc: h("a", { href: adresObszaru(w.serwer, "alarmy") }, w.serwer) },
      rodzaj: OBSZARY_ALARMOW[w.obszar] || tekstLub(w.obszar, "—"),
      poziom: plakietka(POZIOM_PLAKIETKI[w.poziom] || "neutralna", ETYKIETY_ALARMOW[w.poziom] || "Alarm"),
      opis: { tresc: h("span", { klasa: "alarmy-dzialania-opis" }, tekstLub(w.tekst, "Alarm bez opisu.")) },
    },
  }));
  return h("div", { klucz: "lista|" + ALARMY_DZIALANIA.idTabeli, "data-lista": ALARMY_DZIALANIA.idTabeli }, tabelaStopniowa({
    id: ALARMY_DZIALANIA.idTabeli, rejestr: "alarmyHistoria", etykieta: "Historia alarmów", start: 10, krok: 20, kolumny, wiersze, pusty: "Brak minionych alarmów.",
  }));
}

export function alarmyDzialaniaHistoria(ctx) {
  if (app.tryb !== "na-zywo") return pustyKomunikat("Historia alarmów jest dostępna, gdy strona ma połączenie z usługą diagnostyki.", "info");
  const serwery = alarmyDzialaniaSerweryHistorii();
  const odczyty = serwery.map((n) => [n, wpisZarzadzania(alarmyDzialaniaKluczOdczytu(n))]);
  const ponow = h("button", {
    type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", klucz: "alarmy-dzialania|ponow", opis: OPISY.alarmyDzialania.ponow,
    onclick: () => { for (const [, w] of odczyty) { w.pobrano = 0; w.blad = null; } odswiezWidok(); },
  }, "Spróbuj ponownie");
  if (!odczyty.some(([, w]) => w.dane)) {
    const blad = odczyty.find(([, w]) => w.blad);
    return blad
      ? komunikat("uwaga", "Nie udało się pobrać historii alarmów: " + blad[1].blad, ponow)
      : h("p", { klasa: "ladowanie", rola: "status", klucz: "alarmy-dzialania|ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Pobieram historię alarmów…");
  }
  const f = alarmyDzialaniaFiltr(ctx);
  const wszystkie = alarmyDzialaniaWpisyHistorii(serwery);
  const rodzaje = [...new Set(wszystkie.map((w) => w.obszar).filter((o) => typeof o === "string"))].sort((x, y) => String(OBSZARY_ALARMOW[x] || x).localeCompare(String(OBSZARY_ALARMOW[y] || y), "pl"));
  if (f.rodzaj !== "wszystkie" && !rodzaje.includes(f.rodzaj)) rodzaje.push(f.rodzaj);
  const widoczne = wszystkie.filter((w) => (f.serwer === "wszystkie" || w.serwer === f.serwer) && (f.rodzaj === "wszystkie" || w.obszar === f.rodzaj));
  const aktywny = f.serwer !== ctx.nazwa || f.rodzaj !== "wszystkie";
  const bledne = odczyty.filter(([, w]) => w.blad).map(([n]) => n);
  return [
    bledne.length ? komunikat("uwaga", "Nie udało się odświeżyć historii z serwera " + bledne.join(", ") + ". Pokazuję dane sprzed chwili albo bez tego serwera.", ponow) : null,
    h("div", { klasa: "alarmy-dzialania-filtry", klucz: "alarmy-dzialania|filtry", rola: "group", "aria-label": "Filtry historii alarmów" },
      poleWyboru({
        klucz: "alarmy-historia-serwer", etykieta: "Serwer", wartosc: f.serwer, opis: OPISY.alarmyDzialania.filtrSerwer,
        opcje: serwery.map((n) => [n, n]).concat([["wszystkie", "Wszystkie serwery"]]), zmiana: (v) => alarmyDzialaniaZmienFiltr(f, { serwer: v }),
      }),
      poleWyboru({
        klucz: "alarmy-historia-rodzaj", etykieta: "Rodzaj alarmu", wartosc: f.rodzaj, opis: OPISY.alarmyDzialania.filtrRodzaj,
        opcje: [["wszystkie", "Wszystkie rodzaje"]].concat(rodzaje.map((o) => [o, tekstLub(OBSZARY_ALARMOW[o], o)])), zmiana: (v) => alarmyDzialaniaZmienFiltr(f, { rodzaj: v }),
      }),
      aktywny ? h("div", { klasa: "alarmy-dzialania-przyciski", klucz: "przyciski" }, h("button", {
        type: "button", klasa: "link-strzalka", opis: OPISY.alarmyDzialania.wyczysc, onclick: () => alarmyDzialaniaZmienFiltr(f, { serwer: ctx.nazwa, rodzaj: "wszystkie" }),
      }, "Wyczyść filtry")) : null),
    !widoczne.length && aktywny
      ? h("p", { klasa: "komunikat-pusty", klucz: "alarmy-dzialania|pusty" }, ikona("info"), "Brak minionych alarmów pasujących do filtra. ", h("button", {
        type: "button", klasa: "link-strzalka", opis: OPISY.alarmyDzialania.wyczysc, onclick: () => alarmyDzialaniaZmienFiltr(f, { serwer: ctx.nazwa, rodzaj: "wszystkie" }),
      }, "Wyczyść filtry"))
      : alarmyDzialaniaTabela(widoczne, f.serwer === "wszystkie"),
    h("p", { klasa: "alarmy-dzialania-nota", klucz: "alarmy-dzialania|nota" }, "Alarmy, które trwają teraz, są na liście powyżej. Historia obejmuje ostatnie 30 dni i najwyżej 500 alarmów z każdego serwera."),
  ];
}

/* Pulpit: informacje (alarmy bez pilności) w osobnym bloku, także gdy są poważniejsze problemy. */
export function alarmyDzialaniaInformacje(informacje) {
  if (!informacje.length) return null;
  const pokazane = informacje.slice(0, ALARMY_DZIALANIA.maksInformacjiNaPulpicie);
  const serwery = [...new Set(informacje.map((x) => x.serwer).filter(Boolean))];
  return blok({ klucz: "informacje-pulpit", kicker: "Informacje", tytul: "Do wiadomości", podtytul: "Zdarzenia bez pilności, np. usługa, która przez chwilę nie działała. Nie wymagają reakcji." },
    h("ul", { klasa: "alarmy", klucz: "informacje" }, pokazane.map((x, i) => x.wezel(i))),
    informacje.length > pokazane.length
      ? h("p", { klasa: "alarmy-linki", klucz: "linki-informacji" }, serwery.map((n) => linkStrzalka("Wszystkie alarmy " + n, adresObszaru(n, "alarmy"), "informacje|" + n)))
      : null);
}
