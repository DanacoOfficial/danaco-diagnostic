import { CZAS, app } from "../../wspolne/stale.js";
import { dataGodzina, liczbaLub, tablica } from "../../wspolne/formatowanie.js";
import { h, id } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import { nawiguj } from "../../wspolne/historia-przegladarki.js";
import { blok } from "../blok/blok.js";
import { komunikat } from "../komunikat/komunikat.js";
import { dzialanieProfilu, komunikatProfilu, przyciskProfilu } from "../profil/profil.js";
import { AKTUALIZACJA, sprawdzWersjeProgramu } from "../nowa-wersja/nowa-wersja.js";
import { ustawOdrzuceniePropozycji } from "../propozycja-powiadomien/propozycja-powiadomien.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { bladZOdpowiedzi } from "../okno-naprawy/okno-naprawy.js";
import { b64DoBufora, buforDoB64, nazwaUrzadzenia } from "../logowanie/logowanie.js";
import { zadanieJson } from "../../wspolne/komunikacja.js";

/* ---------- Telefon i powiadomienia ---------- */
const APLIKACJA = { zdarzenieInstalacji: null };
// To urządzenie miało włączone powiadomienia: strona odnawia je sama, gdy przeglądarka zmieni albo zgubi subskrypcję
// (Edge na Windows i Chrome robią to bez zdarzenia pushsubscriptionchange, a stary adres usługa push odrzuca kodem 410).
const KLUCZ_URZADZENIA_Z_POWIADOMIENIAMI = "danaco-diagnostic-powiadomienia-na-urzadzeniu";
const ODSTEP_ODNOWIENIA_MS = 10 * 60 * 1000;
const ODNOWIENIE = { ostatnio: 0, trwa: false };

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

function jestIos() {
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

export async function pobierzTelefon(sila) {
  const t = app.telefon;
  if (!app.sesja || !app.adres || t.trwa || (!sila && t.dane && Date.now() - t.pobrano < 30000)) return;
  t.trwa = true;
  const r = await zadanieJson(app.adres, "/api/profil/powiadomienia", { limit: CZAS.limitStan });
  if (r.siec && r.dane && r.dane.ok === true) {
    const subskrypcja = await subskrypcjaTegoUrzadzenia();
    t.biezacy = subskrypcja ? await identyfikatorSubskrypcji(subskrypcja.endpoint) : null;
    t.dane = r.dane;
    if (tablica(r.dane.urzadzenia).some((u) => u.id === t.biezacy)) id("propozycja-powiadomien").hidden = true;
    t.blad = null;
    t.pobrano = Date.now();
  } else {
    t.blad = bladZOdpowiedzi(r).komunikat;
  }
  t.trwa = false;
  if (app.trasa && app.trasa.widok === "profil") odswiezWidok();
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

export async function wlaczPowiadomienia() {
  const t = app.telefon;
  const pr = app.profil;
  if (t.zajete || pr.zajete) return;
  pr.komunikaty.powiadomienia = null;
  if (!powiadomieniaWPrzegladarce()) {
    pr.komunikaty.powiadomienia = { ok: false, tekst: "Ta przeglądarka nie obsługuje powiadomień." };
    odswiezWidok();
    return;
  }
  t.zajete = "wlacz-powiadomienia";
  odswiezWidok();
  let subskrypcja = null;
  let blad = null;
  const zgoda = await Notification.requestPermission();
  if (zgoda !== "granted") {
    blad = zgoda === "denied" ? "Powiadomienia są zablokowane. Zezwól na nie dla tej strony w ustawieniach przeglądarki." : "Nie zezwolono na powiadomienia.";
  } else if (!t.dane || !t.dane.klucz_publiczny) {
    blad = "Powiadomienia nie są jeszcze gotowe na serwerze. Spróbuj za chwilę.";
  } else {
    try {
      subskrypcja = await utworzSubskrypcje(t.dane.klucz_publiczny);
    } catch (wyjatek) {
      console.warn("subskrypcja push", wyjatek);
      blad = "Nie udało się włączyć powiadomień na tym urządzeniu. Spróbuj jeszcze raz.";
    }
  }
  t.zajete = null;
  if (!subskrypcja) {
    pr.komunikaty.powiadomienia = { ok: false, tekst: blad };
    odswiezWidok();
    return;
  }
  await dzialanieProfilu("powiadomienia", "/api/profil/powiadomienia/subskrypcja", { subskrypcja: subskrypcja.toJSON(), nazwa: nazwaUrzadzenia() }, () => {
    zapamietajUrzadzenie(true);
    pobierzTelefon(true);
    return "Powiadomienia włączone na tym urządzeniu.";
  });
}

async function wylaczPowiadomieniaTegoUrzadzenia() {
  const subskrypcja = await subskrypcjaTegoUrzadzenia();
  if (subskrypcja) await subskrypcja.unsubscribe();
  zapamietajUrzadzenie(false);
  app.telefon.biezacy = null;
  odswiezWidok();
}

async function usunPowiadomienia(u) {
  const wynik = await dzialanieProfilu("powiadomienia", "/api/profil/powiadomienia/usun", { id: u.id }, () => {
    pobierzTelefon(true);
    return "Powiadomienia wyłączone na urządzeniu „" + u.nazwa + "”.";
  });
  if (wynik && u.id === app.telefon.biezacy) await wylaczPowiadomieniaTegoUrzadzenia();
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

function wyslijProbnePowiadomienie() {
  dzialanieProfilu("powiadomienia", "/api/profil/powiadomienia/proba", {}, (w) => {
    pobierzTelefon(true);
    return opisProby(w);
  });
}

async function zainstalujAplikacje() {
  const zdarzenie = APLIKACJA.zdarzenieInstalacji;
  if (!zdarzenie) return;
  APLIKACJA.zdarzenieInstalacji = null;
  zdarzenie.prompt();
  const wybor = await zdarzenie.userChoice;
  if (wybor.outcome === "accepted") app.profil.komunikaty.aplikacja = { ok: true, tekst: "Aplikacja zainstalowana." };
  odswiezWidok();
}

function instrukcjaDlaIos() {
  return h("div", { klasa: "profil-formularz-profilu", klucz: "telefon|ios" },
    h("p", { klucz: "telefon|ios-tytul" }, h("strong", null, "Na iPhonie dodaj stronę do ekranu początkowego:")),
    h("ol", { klasa: "telefon-kroki", klucz: "telefon|ios-kroki" },
      h("li", null, "W Safari dotknij „Udostępnij”."),
      h("li", null, "Wybierz „Dodaj do ekranu początkowego”."),
      h("li", null, "Otwórz „Diagnostyka” z ekranu i włącz powiadomienia tutaj.")));
}

export function blokTelefon() {
  const t = app.telefon;
  const d = t.dane;
  const urzadzenia = tablica(d && d.urzadzenia);
  const wTymUrzadzeniu = urzadzenia.some((u) => u.id === t.biezacy);
  const naIosWPrzegladarce = jestIos() && !uruchomionoJakoAplikacje();
  const moznaWlaczyc = powiadomieniaWPrzegladarce() && !wTymUrzadzeniu && !naIosWPrzegladarce;
  let tresc;
  if (t.blad && !d) {
    tresc = [komunikat("krytyczne", t.blad)];
  } else if (!d) {
    tresc = [h("p", { klasa: "ladowanie", rola: "status", klucz: "telefon|ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Wczytuję powiadomienia…")];
  } else if (!d.dostepne) {
    tresc = [komunikat("uwaga", "Powiadomienia nie są jeszcze gotowe na serwerze.")];
  } else {
    tresc = [
      urzadzenia.length
        ? h("ul", { klasa: "profil-lista-profilu", klucz: "telefon|urzadzenia" }, urzadzenia.map((u) => h("li", { klucz: "telefon|urzadzenie|" + u.id },
          h("div", null, h("strong", null, u.nazwa), u.id === t.biezacy ? h("span", { klasa: "przyciszone" }, " · to urządzenie") : null,
            h("span", { klasa: "przyciszone" }, " · włączone " + (dataGodzina(u.dodano) || "—") + (u.ostatnio ? " · ostatnie powiadomienie " + dataGodzina(u.ostatnio) : ""))),
          przyciskProfilu("push-" + u.id, "Usuń", () => usunPowiadomienia(u), { obrys: true, maly: true, opis: OPISY.przyciski.usunPowiadomienia }))))
        : h("p", { klucz: "telefon|bez-urzadzen" }, "Powiadomienia nie są włączone na żadnym urządzeniu."),
      tablica(d.wygasle).length
        ? komunikat("uwaga", "Wygasły powiadomienia na: " + tablica(d.wygasle).map((w) => "„" + w.nazwa + "” (" + (dataGodzina(w.kiedy) || "—") + ", kod " + w.status + ")").join(", ")
          + ". Usługa przeglądarki odrzuciła subskrypcję. Otwórz tę stronę na tym urządzeniu: odnowi je sama, a jeśli nie, kliknij „Włącz powiadomienia na tym urządzeniu”.")
        : null,
      !naIosWPrzegladarce && !powiadomieniaWPrzegladarce()
        ? h("p", { klucz: "telefon|brak-obslugi" }, "Tej przeglądarki nie da się użyć do powiadomień. Otwórz stronę pod adresem https w Chrome, Edge, Firefox albo Safari.")
        : null,
      komunikatProfilu("powiadomienia"),
      moznaWlaczyc || urzadzenia.length
        ? h("div", { klasa: "przycisk-rzad", klucz: "telefon|przyciski" },
          moznaWlaczyc ? przyciskProfilu("wlacz-powiadomienia", "Włącz powiadomienia na tym urządzeniu", () => wlaczPowiadomienia(), { opis: OPISY.przyciski.wlaczPowiadomienia }) : null,
          urzadzenia.length ? przyciskProfilu("proba-powiadomienia", "Wyślij próbne powiadomienie", () => wyslijProbnePowiadomienie(), { obrys: true, opis: OPISY.przyciski.probnePowiadomienie }) : null)
        : null,
    ];
  }
  const instalacja = APLIKACJA.zdarzenieInstalacji && !uruchomionoJakoAplikacje()
    ? h("p", { klucz: "telefon|instalacja" }, przyciskProfilu("zainstaluj-aplikacje", "Zainstaluj aplikację", () => zainstalujAplikacje(), { obrys: true, opis: OPISY.przyciski.zainstalujAplikacje }))
    : null;
  return blok({ klucz: "profil-telefon", tytul: "Telefon i powiadomienia" }, naIosWPrzegladarce ? instrukcjaDlaIos() : null, tresc, komunikatProfilu("aplikacja"), instalacja);
}
