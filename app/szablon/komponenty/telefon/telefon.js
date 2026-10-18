import { CZAS, app } from "../../wspolne/stale.js";
import { dataGodzina, ilosc, liczbaLub, tablica } from "../../wspolne/formatowanie.js";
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

async function utworzSubskrypcje(klucz) {
  const rejestracja = await navigator.serviceWorker.ready;
  const istniejaca = await rejestracja.pushManager.getSubscription();
  if (istniejaca) {
    const stary = istniejaca.options && istniejaca.options.applicationServerKey;
    if (stary && buforDoB64(stary) === klucz) return istniejaca;
    await istniejaca.unsubscribe();
  }
  return rejestracja.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: new Uint8Array(b64DoBufora(klucz)) });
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
    pobierzTelefon(true);
    return "Powiadomienia włączone na tym urządzeniu.";
  });
}

async function wylaczPowiadomieniaTegoUrzadzenia() {
  const subskrypcja = await subskrypcjaTegoUrzadzenia();
  if (subskrypcja) await subskrypcja.unsubscribe();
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
  const czesci = ["Wysłano na " + ilosc(dostarczono, "urządzenie", "urządzenia", "urządzeń") + "."];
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
