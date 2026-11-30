// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { CZAS, app } from "../../common/stale.js";
import { liczbaLub, tablica } from "../../common/formatting.js";
import { id } from "../../common/dom-tree.js";
import { nawiguj } from "../../common/browser-history.js";
import { AKTUALIZACJA, sprawdzWersjeProgramu } from "../new-version/new-version.js";
import { ustawOdrzuceniePropozycji } from "../notifications-proposal/notifications-proposal.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi } from "../repair-window/repair-window.js";
import { b64DoBufora, buforDoB64, nazwaUrzadzenia, wylogujLokalnie } from "../login/login.js";
import { zadanieJson } from "../../common/communication.js";

/* ---------- Telefon i powiadomienia: część programu głównego ----------
   Tu zostaje to, czego program potrzebuje od uruchomienia: rejestracja skryptu powiadomień, zdarzenia instalacji aplikacji, ciche odnowienie subskrypcji, odczyt urządzeń z powiadomieniami
   i czynności (włączenie, wyłączenie, próba, instalacja) wołane także z propozycji powiadomień. Widok sekcji „Telefon i powiadomienia” (tabela urządzeń, przyciski przez repair potwierdzenia)
   jest w pakiecie na żądanie „profile” (`phone-view.js`). Czynności kończą się powodzeniem z tekstem wyniku albo wyjątkiem z powodem (repair potwierdzenia pokazuje go przy przycisku). */
const APLIKACJA = { zdarzenieInstalacji: null };
// To urządzenie miało włączone powiadomienia: strona odnawia je sama, gdy przeglądarka zmieni albo zgubi subskrypcję
// (Edge na Windows i Chrome robią to bez zdarzenia pushsubscriptionchange, a stary adres usługa push odrzuca kodem 410).
const KLUCZ_URZADZENIA_Z_POWIADOMIENIAMI = "danaco-diagnostic-powiadomienia-na-urzadzeniu";
const ODSTEP_ODNOWIENIA_MS = 10 * 60 * 1000;
const ODNOWIENIE = { ostatnio: 0, trwa: false };
const ODCZYT_TELEFONU = { obietnica: null };

function zapamietajUrzadzenie(wlaczone) {
  try {
    if (wlaczone) localStorage.setItem(KLUCZ_URZADZENIA_Z_POWIADOMIENIAMI, "1"); else localStorage.removeItem(KLUCZ_URZADZENIA_Z_POWIADOMIENIAMI);
  } catch (_) {
    // Bez pamięci przeglądarki odnowienie działa tylko wtedy, gdy przeglądarka nadal ma subskrypcję z kluczem tej usługi.
  }
}

function urzadzenieMialoPowiadomienia() {
  try {
    return localStorage.getItem(KLUCZ_URZADZENIA_Z_POWIADOMIENIAMI) === "1";
  } catch (_) {
    return false;
  }
}

export function skryptPowiadomienPrzegladarki() {
  return window.isSecureContext && "serviceWorker" in navigator && (location.protocol === "https:" || location.protocol === "http:");
}

export function powiadomieniaWPrzegladarce() {
  return skryptPowiadomienPrzegladarki() && "PushManager" in window && "Notification" in window;
}

export function jestIos() {
  return /iPhone|iPad|iPod/.test(navigator.userAgent || "") || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
}

export function uruchomionoJakoAplikacje() {
  return navigator.standalone === true || (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches);
}

export function zarejestrujSkryptPowiadomien() {
  if (!skryptPowiadomienPrzegladarki()) return;
  navigator.serviceWorker.addEventListener("message", (zdarzenie) => {
    const dane = zdarzenie.data;
    if (dane && dane.typ === "otworz-adres" && typeof dane.adres === "string" && dane.adres.startsWith("#/")) nawiguj(dane.adres);
  });
  // Nowy skrypt przejmuje stronę sam (skipWaiting i claim); zmiana kontrolera tylko wywołuje sprawdzenie wersji, nigdy przeładowania.
  navigator.serviceWorker.addEventListener("controllerchange", () => { sprawdzWersjeProgramu(true); });
  navigator.serviceWorker.register("/service-worker.js", { scope: "/", updateViaCache: "none" }).then((rejestracja) => {
    AKTUALIZACJA.rejestracja = rejestracja;
  }).catch((blad) => {
    app.telefon.blad = "Nie udało się przygotować powiadomień w tej przeglądarce.";
    console.warn("service worker", blad);
  });
}

export function przygotujInstalacjeAplikacji() {
  window.addEventListener("beforeinstallprompt", (zdarzenie) => {
    zdarzenie.preventDefault();
    APLIKACJA.zdarzenieInstalacji = zdarzenie;
    if (app.trasa && app.trasa.widok === "profil") odswiezWidok();
  });
  window.addEventListener("appinstalled", () => {
    APLIKACJA.zdarzenieInstalacji = null;
    ustawOdrzuceniePropozycji(false);
    if (app.trasa && app.trasa.widok === "profil") odswiezWidok();
  });
}

/* Czy przeglądarka zgłosiła możliwość instalacji aplikacji (button „Zainstaluj” w sekcji powiadomień). */
export function mozliwaInstalacjaAplikacji() {
  return !!APLIKACJA.zdarzenieInstalacji && !uruchomionoJakoAplikacje();
}

/* Instalacja aplikacji: repair przeglądarki; zwraca true, gdy właściciel się zgodził. */
export async function zainstalujAplikacje() {
  const zdarzenie = APLIKACJA.zdarzenieInstalacji;
  if (!zdarzenie) return false;
  APLIKACJA.zdarzenieInstalacji = null;
  zdarzenie.prompt();
  const wybor = await zdarzenie.userChoice;
  odswiezWidok();
  return wybor.outcome === "accepted";
}

async function identyfikatorSubskrypcji(adres) {
  const skrot = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(adres));
  return Array.from(new Uint8Array(skrot).slice(0, 12), (bajt) => bajt.toString(16).padStart(2, "0")).join("");
}

async function subskrypcjaTegoUrzadzenia() {
  if (!powiadomieniaWPrzegladarce()) return null;
  try {
    const rejestracja = await navigator.serviceWorker.getRegistration("/");
    return rejestracja ? await rejestracja.pushManager.getSubscription() : null;
  } catch (_) {
    // Przeglądarka nie udostępnia subskrypcji (np. tryb prywatny): urządzenie wygląda jak bez powiadomień i można je włączyć od nowa.
    return null;
  }
}

/* Odczyt urządzeń z powiadomieniami; równoległe wywołania dostają ten sam wynik (obietnica), a błąd zostaje w `app.telefon.blad`. */
export function pobierzTelefon(sila) {
  const t = app.telefon;
  if (!app.sesja || !app.adres) return Promise.resolve();
  if (ODCZYT_TELEFONU.obietnica) return ODCZYT_TELEFONU.obietnica;
  if (!sila && t.dane && Date.now() - t.pobrano < 30000) return Promise.resolve();
  t.trwa = true;
  const obietnica = (async () => {
    const r = await zadanieJson(app.adres, "/api/profil/powiadomienia", { limit: CZAS.limitStan });
    const biezacy = app.telefon;
    if (r.siec && r.dane && r.dane.ok === true) {
      const subskrypcja = await subskrypcjaTegoUrzadzenia();
      biezacy.biezacy = subskrypcja ? await identyfikatorSubskrypcji(subskrypcja.endpoint) : null;
      biezacy.dane = r.dane;
      if (tablica(r.dane.urzadzenia).some((u) => u.id === biezacy.biezacy)) id("propozycja-powiadomien").hidden = true;
      biezacy.blad = null;
      biezacy.pobrano = Date.now();
    } else {
      biezacy.blad = bladZOdpowiedzi(r).komunikat;
    }
    biezacy.trwa = false;
    if (app.trasa && app.trasa.widok === "profil") odswiezWidok();
  })().finally(() => { ODCZYT_TELEFONU.obietnica = null; app.telefon.trwa = false; });
  ODCZYT_TELEFONU.obietnica = obietnica;
  return obietnica;
}

async function utworzSubskrypcje(klucz, odrzuconyIdentyfikator) {
  const rejestracja = await navigator.serviceWorker.ready;
  const istniejaca = await rejestracja.pushManager.getSubscription();
  if (istniejaca) {
    const stary = istniejaca.options && istniejaca.options.applicationServerKey;
    // Subskrypcji, którą usługa push już odrzuciła (410), nie wolno wysłać ponownie: przeglądarka musi utworzyć nową.
    const odrzucona = odrzuconyIdentyfikator && await identyfikatorSubskrypcji(istniejaca.endpoint) === odrzuconyIdentyfikator;
    if (stary && buforDoB64(stary) === klucz && !odrzucona) return istniejaca;
    await istniejaca.unsubscribe();
  }
  return rejestracja.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: new Uint8Array(b64DoBufora(klucz)) });
}

/* Ciche odnowienie przy każdym otwarciu strony (najwyżej co 10 minut): gdy to urządzenie miało powiadomienia, przeglądarka nadal
   ma na nie zgodę, a subskrypcji przeglądarki nie ma na liście usługi (zmieniona, zgubiona albo wygasła z kodem 410), strona
   tworzy albo zgłasza ją od nowa — bez klikania. Zgoda „denied” albo brak zgody zostawiają decyzję właścicielowi. */
export async function odnowPowiadomieniaPoCichu() {
  if (ODNOWIENIE.trwa || !app.sesja || !app.adres || Date.now() - ODNOWIENIE.ostatnio < ODSTEP_ODNOWIENIA_MS) return;
  if (!powiadomieniaWPrzegladarce() || Notification.permission !== "granted") return;
  ODNOWIENIE.trwa = true;
  ODNOWIENIE.ostatnio = Date.now();
  try {
    const r = await zadanieJson(app.adres, "/api/profil/powiadomienia", { limit: CZAS.limitStan });
    const d = r.siec && r.dane && r.dane.ok === true ? r.dane : null;
    if (!d || !d.dostepne || !d.klucz_publiczny) return;
    const obecna = await subskrypcjaTegoUrzadzenia();
    const identyfikator = obecna ? await identyfikatorSubskrypcji(obecna.endpoint) : null;
    if (identyfikator && tablica(d.urzadzenia).some((u) => u.id === identyfikator)) { zapamietajUrzadzenie(true); return; }
    const stary = obecna && obecna.options && obecna.options.applicationServerKey;
    const zNaszymKluczem = Boolean(stary) && buforDoB64(stary) === d.klucz_publiczny;
    if (!urzadzenieMialoPowiadomienia() && !zNaszymKluczem) return;
    const odrzucona = identyfikator && tablica(d.wygasle).some((w) => w.id === identyfikator) ? identyfikator : null;
    const subskrypcja = await utworzSubskrypcje(d.klucz_publiczny, odrzucona);
    const zapis = await zadanieJson(app.adres, "/api/profil/powiadomienia/subskrypcja", {
      metoda: "POST", cialo: { subskrypcja: subskrypcja.toJSON(), nazwa: nazwaUrzadzenia(), odnowienie: true }, limit: CZAS.limitAkcja,
    });
    if (zapis.siec && zapis.dane && zapis.dane.ok === true) {
      zapamietajUrzadzenie(true);
      app.telefon.dane = null;
      if (app.trasa && app.trasa.widok === "profil") pobierzTelefon(true);
    }
  } catch (wyjatek) {
    console.warn("odnowienie powiadomień", wyjatek);
  } finally {
    ODNOWIENIE.trwa = false;
  }
}

/* Zapytanie POST o zmianę profilu: dane przy powodzeniu, wyjątek z powodem przy błędzie; wygaśnięcie sesji wylogowuje. */
export async function zmianaProfilu(sciezka, cialo) {
  const r = await zadanieJson(app.adres, sciezka, { metoda: "POST", cialo, limit: CZAS.limitAkcja });
  if (r.siec && r.dane && r.dane.ok === true) return r.dane;
  if (r.siec && r.dane && r.dane.kod === "sesja-wygasla") {
    wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
    throw new Error(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  }
  throw new Error(bladZOdpowiedzi(r).komunikat);
}


/* Włączenie powiadomień na tym urządzeniu: zgoda przeglądarki, subskrypcja i zapis w usłudze; wynik `{ ok, tekst }` (propozycja powiadomień pokazuje go w toaście, sekcja w oknie potwierdzenia). */
export async function wlaczPowiadomienia() {
  const t = app.telefon;
  if (t.zajete) return { ok: false, tekst: "Poprzednia czynność jeszcze trwa." };
  if (!powiadomieniaWPrzegladarce()) return { ok: false, tekst: "Ta przeglądarka nie obsługuje powiadomień." };
  t.zajete = "wlacz-powiadomienia";
  odswiezWidok();
  try {
    const zgoda = await Notification.requestPermission();
    if (zgoda !== "granted") return { ok: false, tekst: zgoda === "denied" ? "Powiadomienia są zablokowane. Zezwól na nie dla tej strony w ustawieniach przeglądarki." : "Nie zezwolono na powiadomienia." };
    if (!t.dane || !t.dane.klucz_publiczny) return { ok: false, tekst: "Powiadomienia nie są jeszcze gotowe na serwerze. Spróbuj za chwilę." };
    let subskrypcja;
    try {
      subskrypcja = await utworzSubskrypcje(t.dane.klucz_publiczny);
    } catch (wyjatek) {
      console.warn("subskrypcja push", wyjatek);
      return { ok: false, tekst: "Nie udało się włączyć powiadomień na tym urządzeniu. Spróbuj jeszcze raz." };
    }
    try {
      await zmianaProfilu("/api/profil/powiadomienia/subskrypcja", { subskrypcja: subskrypcja.toJSON(), nazwa: nazwaUrzadzenia() });
    } catch (blad) {
      return { ok: false, tekst: blad.message };
    }
    zapamietajUrzadzenie(true);
    await pobierzTelefon(true);
    return { ok: true, tekst: "Powiadomienia włączone na tym urządzeniu." };
  } finally {
    app.telefon.zajete = null;
    odswiezWidok();
  }
}

async function wylaczPowiadomieniaTegoUrzadzenia() {
  const subskrypcja = await subskrypcjaTegoUrzadzenia();
  if (subskrypcja) await subskrypcja.unsubscribe();
  zapamietajUrzadzenie(false);
  app.telefon.biezacy = null;
}

/* Wyłączenie powiadomień na urządzeniu z listy; gdy to bieżące urządzenie, wyłącza też subskrypcję w przeglądarce. Zwraca tekst wyniku. */
export async function usunPowiadomieniaUrzadzenia(u) {
  await zmianaProfilu("/api/profil/powiadomienia/usun", { id: u.id });
  if (u.id === app.telefon.biezacy) await wylaczPowiadomieniaTegoUrzadzenia();
  await pobierzTelefon(true);
  return "Powiadomienia wyłączone na urządzeniu „" + u.nazwa + "”.";
}

function opisProby(w) {
  const dostarczono = liczbaLub(w.wyslano, 0);
  const bledy = tablica(w.bledy);
  const wygasle = liczbaLub(w.usunieto, 0);
  const czesci = ["Wysłano na " + dostarczono + (dostarczono === 1 ? " urządzenie." : " urządzeń.")];
  if (bledy.length) czesci.push("Nie udało się: " + bledy.join(", ") + ".");
  if (wygasle) czesci.push("Wygasłe urządzenia usunięto z listy: " + wygasle + ".");
  return czesci.join(" ");
}

/* Próbne powiadomienie na wszystkie urządzenia z włączonymi powiadomieniami; zwraca opis wyniku. */
export async function wyslijProbnePowiadomienie() {
  const wynik = await zmianaProfilu("/api/profil/powiadomienia/proba", {});
  await pobierzTelefon(true);
  return opisProby(wynik);
}
