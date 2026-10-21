import { app } from "../../wspolne/stale.js";
import { dataGodzina, ms, tekstLub } from "../../wspolne/formatowanie.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresObszaru, idAlarmu } from "../../wspolne/trasy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { blok } from "../blok/blok.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { komunikat } from "../komunikat/komunikat.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { akcjeUslugi, uslugi, zadanieTimera } from "../uslugi/uslugi.js";
import { kontekstUruchomZadanie, nazwaZadania } from "../zadania/zadania.js";
import { skroconyTekst } from "../historia-napraw/historia-napraw.js";
import { pobierzOdczytZarzadzania, wpisZarzadzania } from "../../wspolne/zarzadzanie.js";
import { kolejnoscSerwerow, kontekstSerwera } from "../../wspolne/serwery.js";
import { sekcjaSzczegolow } from "../szczegoly/szczegoly.js";
import { kontekstAkcjiUslugi, otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { przyciskiNaprawyAlarmu } from "../repair-actions/repair-actions-ladowanie.js";
import { przyciskiNaprawyKolejki } from "../centrum-napraw/centrum-napraw-ladowanie.js";

/* ---------- Alarmy: wyciszanie, szybkie działania i informacje na Pulpicie, przedrostek „alarmy-dzialania-” ----------
   Wyciszenie trzyma serwer alarmu (pole `wyciszony`), historię zapisuje każdy serwer sam; widok historii (data-table z filtrami) jest w pakiecie „obszary” (`alarmy/alarms-view.js`),
   tutaj zostaje jej pobieranie (`pobierzHistorieAlarmowGdyPotrzebna`). */
const ALARMY_DZIALANIA = { otwarte: new Set(), odczyt: "alarmy-historia", odswiezanieMs: 60000, maksInformacjiNaPulpicie: 3 };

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

export function kontekstWyciszeniaAlarmu(a, serwer, czas) {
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

export function kontekstZdjeciaWyciszeniaAlarmu(a, serwer) {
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

/* Historia minionych alarmów: odczyt z każdego dostępnego serwera (widok w pakiecie „obszary”). */
export function alarmyDzialaniaSerweryHistorii() {
  return kolejnoscSerwerow().filter((n) => { const c = kontekstSerwera(n); return !c.wylaczony && !c.niedostepny; });
}

export function alarmyDzialaniaKluczOdczytu(serwer) {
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
