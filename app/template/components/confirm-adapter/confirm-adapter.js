// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { CZAS, app } from "../../common/stale.js";
import { tablica } from "../../common/formatting.js";
import { cyklTeraz } from "../../common/communication.js";
import { kontekstWdrozenia } from "../../common/config-actions.js";
import { kontekstWdrozeniaPolityki, kontekstZastosowaniaZmiennych } from "../../common/config-resources-actions.js";
import { errorReason } from "../../common/resource-model.js";
import { confirmAction } from "../confirm/confirm.js";
import { wylogujLokalnie } from "../login/login.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi, zadanieUslugi } from "../repair-window/repair-window.js";
import { powiadom } from "../notification/notification.js";
import { powodBlokadyNapraw } from "../button/button.js";
import { resourceView } from "../resource-state/resource-state.js";

/* Adapter potwierdzeń widoków Danaco Config i narzędzi do klocków: `zasobZWpisu`/`stanOdczytu` (wpis pamięci odczytów jako `Resource`), `potwierdzAkcje` (przygotuj → `confirm` → wykonaj;
   czynność z hasłem (odpowiedź `wymaga_hasla`) ma w oknie `confirm` pole hasła: `password: true`), `wykonajCzynnosc` (bez własnego okna, dla `form-actions`); `przygotujCzynnosc` i `wykonajPrzygotowana` składają serię w `config-orders`.
   Podgląd zmiany jest w `config-podglad-zasobu`. */
const ODWRACALNE = { tak: "yes", czesciowo: "partly", nie: "no" };

export function zasobZWpisu(wpis, ponow) {
  const dane = wpis.dane === undefined ? null : wpis.dane;
  const mamy = dane !== null;
  const stan = wpis.trwa ? (mamy ? "refreshing" : "loading") : (wpis.blad ? "error" : (mamy ? "ready" : "loading"));
  return { state: stan, data: dane, error: wpis.blad ? { message: errorReason(wpis.blad), code: wpis.kod || null } : null, fetchedAt: wpis.pobrano || null, source: "manual", reload: ponow || null };
}

/* Stan odczytu bez danych (ładowanie albo błąd z „Spróbuj ponownie”); `co` to rzecz po „pobrać”. */
export function stanOdczytu(wpis, ponow, co, klucz) {
  return resourceView(zasobZWpisu(wpis, ponow), { key: klucz, what: co, height: 160 });
}

function odwracalnosc(odp, k) {
  const tekst = (odp && typeof odp.cofniecie === "string" && odp.cofniecie) || k.cofniecie || "";
  const wartosc = ODWRACALNE[odp && odp.odwracalne] || k.odwracalne || (/^\s*tak\b/i.test(tekst) ? "yes" : (/^\s*nie\b/i.test(tekst) ? "no" : "partly"));
  return { value: wartosc, note: tekst };
}

function ryzykoCzynnosci(odp, k) {
  const poziom = odp && ["niskie", "srednie", "wysokie"].includes(odp.ryzyko) ? odp.ryzyko : k.ryzyko.poziom;
  const opis = odp && typeof odp.ryzyko_opis === "string" && odp.ryzyko_opis.includes("—") ? odp.ryzyko_opis.replace(/^[^—]*—\s*/, "") : null;
  return { level: poziom, reason: opis ? opis.charAt(0).toUpperCase() + opis.slice(1) : (odp && odp.ryzyko === poziom ? "Ocena usługi diagnostyki." : k.ryzyko.powod) };
}

function faktyPotwierdzenia(odp, k) {
  const serwerowe = tablica(odp && odp.szczegoly).filter((x) => x && typeof x.etykieta === "string" && x.etykieta !== "Serwer" && x.wartosc !== null && x.wartosc !== undefined);
  const fakty = serwerowe.length ? [["Serwer", k.serwer]].concat(serwerowe.map((x) => [x.etykieta, String(x.wartosc)])) : tablica(k.fakty).map((f) => [f[0], f[1]]);
  const ostrzezenia = tablica(odp && odp.ostrzezenia).filter((x) => typeof x === "string" && x);
  const coSieStanie = ostrzezenia.length ? ostrzezenia : tablica(k.coSieStanie);
  const krytyczne = (odp && typeof odp.krytyczne === "string" && odp.krytyczne) || (typeof k.krytyczne === "string" && k.krytyczne) || null;
  const uwagi = (ostrzezenia.length ? [] : tablica(k.ostrzezenia)).concat(tablica(k.dodatkowe));
  return fakty.concat(coSieStanie.length ? [["Co się stanie", coSieStanie.join(" ")]] : [], krytyczne ? [["Obiekt krytyczny", krytyczne]] : [], uwagi.length ? [["Uwaga", uwagi.join(" ")]] : []);
}

/* Kroki wskazane przez usługę po zapisie (wdrożenie miejsca, polityki, zmiennych) i własne kroki kontekstu (`dalej(dane)`); każdy przechodzi to samo potwierdzenie. */
function kontekstyDalej(k, dane) {
  const lista = dane && dane.szczegoly && Array.isArray(dane.szczegoly.nastepne) ? dane.szczegoly.nastepne : [];
  const zUslugi = lista.filter((n) => n && typeof n.serwer === "string" && n.cel).map((n) => {
    if (n.akcja === "wdroz-polityke-serwera") return kontekstWdrozeniaPolityki(n.serwer);
    if (n.akcja === "zastosuj-zmienne-danaco") return kontekstZastosowaniaZmiennych(n.serwer, n.przez);
    if (n.akcja === "wdroz-konfiguracje-miejsca" && typeof n.cel.miejsce === "string") return kontekstWdrozenia(n.serwer, n.cel.miejsce);
    return null;
  }).filter(Boolean);
  return (typeof k.dalej === "function" ? tablica(k.dalej(dane)) : []).concat(zUslugi);
}

function opisBleduCzynnosci(odp) {
  const b = bladZOdpowiedzi(odp);
  if (b.kod === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  return { kod: b.kod || null, tekst: b.komunikat + (b.pomoc ? " " + b.pomoc : "") };
}

export async function przygotujCzynnosc(k) {
  const tresc = { serwer: k.serwer, akcja: k.akcja, cel: k.cel };
  if (typeof k.sekret === "string") tresc.sekret = k.sekret;
  if (typeof k.kolejka === "string") tresc.queue_id = k.kolejka;
  const odp = await zadanieUslugi("/api/akcje/przygotuj", tresc);
  if (odp.siec && odp.dane && odp.dane.ok === true && typeof odp.dane.token === "string") return { ok: true, dane: odp.dane, wygasaO: Date.now() + (Number(odp.dane.wygasa_s) || 120) * 1000 };
  return { ok: false, blad: opisBleduCzynnosci(odp) };
}

export async function wykonajPrzygotowana(k, przygotowana, haslo) {
  let biezaca = przygotowana;
  // Przygotowanie ważne tylko chwilę: po dłuższym namyśle usługa dostaje nowe, o tym samym opisie.
  if (Date.now() > biezaca.wygasaO) {
    const nowa = await przygotujCzynnosc(k);
    if (!nowa.ok) throw new Error(nowa.blad.tekst);
    if (nowa.dane.wymaga_hasla === true && !haslo) throw new Error("Ta czynność wymaga hasła. Zamknij okno i otwórz je jeszcze raz.");
    biezaca = nowa;
  }
  const odp = await zadanieUslugi("/api/akcje/wykonaj", haslo ? { token: biezaca.dane.token, haslo } : { token: biezaca.dane.token }, CZAS.limitAkcja);
  if (odp.siec && odp.dane && odp.dane.ok === true) return odp.dane;
  if (!odp.siec) throw new Error((odp.przerwane ? "Usługa diagnostyki nie odpowiedziała na czas." : "Utracono połączenie z usługą diagnostyki w trakcie czynności.") + " Nie wiadomo, czy czynność została wykonana: odśwież stan i sprawdź serwer, zanim spróbujesz jeszcze raz.");
  const b = opisBleduCzynnosci(odp);
  throw new Error(b.kod === "token-niewazny" ? KOMUNIKATY_BLEDOW["token-niewazny"] : b.tekst);
}

function poWykonaniu(k, dane) {
  app.dziennik.pobrano = 0;
  const wiersze = tablica(dane && dane.wiersze).slice(0, 3);
  powiadom(((dane && dane.komunikat) || k.tytulSukcesu || "Czynność wykonana.") + (wiersze.length ? " " + wiersze.join(" ") : ""), "ok");
  if (typeof k.poSukcesie === "function") k.poSukcesie(dane);
  // Usługa zebrała nowy stan przed odpowiedzią; dwa późniejsze odczyty łapią zmiany ustalające się z opóźnieniem.
  cyklTeraz();
  setTimeout(() => cyklTeraz(), 1500);
  setTimeout(() => cyklTeraz(), 6000);
}

/* Zwraca obietnicę: true po wykonaniu, false po anulowaniu, odmowie usługi albo błędzie przygotowania. Kod i token z `sekret` znikają z kontekstu po zamknięciu okna. */
export async function potwierdzAkcje(kontekst) {
  const k = kontekst;
  const blokada = powodBlokadyNapraw(k.serwer);
  if (blokada) { powiadom(blokada, "info"); return false; }
  const przygotowana = await przygotujCzynnosc(k);
  if (!przygotowana.ok) {
    if (przygotowana.blad.kod !== "sesja-wygasla") powiadom((k.tytulBledu || "Nie wykonano czynności") + ": " + przygotowana.blad.tekst, "blad");
    return false;
  }
  const odp = przygotowana.dane;
  const ryzyko = ryzykoCzynnosci(odp, k);
  let wynik = null;
  let potwierdzono = false;
  try {
    potwierdzono = await confirmAction({
      verb: k.przycisk, title: k.tytul, risk: ryzyko, reversible: odwracalnosc(odp, k), facts: faktyPotwierdzenia(odp, k), danger: k.danger === true || ryzyko.level === "wysokie",
      password: odp.wymaga_hasla === true,
      onConfirm: async ({ password }) => { wynik = await wykonajPrzygotowana(k, przygotowana, password); },
    });
  } finally {
    if (typeof k.sekret === "string") k.sekret = null;
  }
  if (!potwierdzono) return false;
  poWykonaniu(k, wynik);
  for (const dalej of kontekstyDalej(k, wynik)) {
    if (!(await potwierdzAkcje(dalej))) break;
  }
  return true;
}

/* Czynność bez własnego okna: potwierdzenie pokazuje `form-actions`; błąd wraca jako wyjątek i zostaje w oknie. Kolejne kroki ruszają po zamknięciu tego okna. */
export async function wykonajCzynnosc(kontekst) {
  const przygotowana = await przygotujCzynnosc(kontekst);
  if (!przygotowana.ok) throw new Error(przygotowana.blad.tekst);
  if (przygotowana.dane.wymaga_hasla === true) throw new Error("Ta czynność wymaga hasła, którego to okno nie zbiera. Użyj przycisku czynności na stronie.");
  const dane = await wykonajPrzygotowana(kontekst, przygotowana);
  poWykonaniu(kontekst, dane);
  setTimeout(async () => { for (const dalej of kontekstyDalej(kontekst, dane)) { if (!(await potwierdzAkcje(dalej))) break; } }, 0);
  return dane;
}
