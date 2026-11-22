// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "./stale.js";
import { serviceConnected } from "./service-connection.js";
import { zadanieJson } from "./communication.js";
import { ladowanie } from "./elements-config.js";
import { odswiezWidok } from "./view-rendering.js";
import { komunikat } from "../components/message/message.js";
import { bladPobierania } from "./elements-config.js";
import { h } from "./dom-tree.js";
import { areaOfflineText, packageStatus, viewOfflineText } from "./package-model.js";

/* ---------- Pakiety na żądanie: widoki spoza strony głównej (budżet bajtów strony) ----------
   Strona jest jednym plikiem, a jej moduły dzielą jeden zakres, więc pakiet nie może być osobnym programem: usługa (`GET /api/pakiet`) składa z modułów widoku funkcję
   `S => ({ widoki… })`, a strona uruchamia ją jako skrypt z adresu blob: (dopuszczony w polityce treści) i podaje jej z programu głównego tylko nazwy, których pakiet
   potrzebuje (`SYMBOLE_PAKIETOW`, wypełniany przy składaniu strony). Pakiet ładuje się raz na sesję strony, po wejściu na jego trasę. */
export const SYMBOLE_PAKIETOW = {};
const pakietyNaZadanie = new Map();
const FUNKCJE_POBIERANIA = { wydania: "pobierzWydania", koszty: "pobierzKoszty", zlecenia: "pobierzZlecenia", "konta-modelu": "pobierzKontaModelu", dostepy: "pobierzDostepy" };
const PAKIET_NARZEDZI = "narzedzia";

export function pakietNaZadanieGotowy(nazwa) {
  const wpis = pakietyNaZadanie.get(nazwa);
  return wpis && wpis.api ? wpis.api : null;
}

export function pakietNaZadanieBlad(nazwa) {
  const wpis = pakietyNaZadanie.get(nazwa);
  return wpis && wpis.blad ? wpis.blad : null;
}

/* Ponowna próba po błędzie (przycisk w widoku): zapomina wpis pakietu i rysuje widok od nowa. */
export function ponowPakietNaZadanie(nazwa) {
  pakietyNaZadanie.delete(nazwa);
  odswiezWidok();
}

function uruchomSkrypt(adres, nazwa) {
  return new Promise((rozwiaz, odrzuc) => {
    const skrypt = document.createElement("script");
    // Identyfikator odróżnia chwilowy skrypt pakietu od obcych wstawek (test danych zatrutych szuka skryptów bez identyfikatora).
    skrypt.id = "pakiet-na-zadanie-" + nazwa;
    skrypt.src = adres;
    skrypt.onload = () => { skrypt.remove(); rozwiaz(); };
    skrypt.onerror = () => { skrypt.remove(); odrzuc(new Error("Przeglądarka odrzuciła pakiet widoku.")); };
    document.head.appendChild(skrypt);
  });
}

/* Arkusz stylów pakietu (style komponentów spoza strony głównej): jeden element `<style>` na pakiet, wstawiany przed uruchomieniem jego kodu;
   polityka treści strony ma skrót arkusza, więc przeglądarka przyjmuje dokładnie tę treść, jaką złożyła usługa. */
function wstawArkuszPakietu(nazwa, arkusz) {
  if (typeof arkusz !== "string" || !arkusz || document.getElementById("arkusz-pakietu-" + nazwa)) return;
  const styl = document.createElement("style");
  styl.id = "arkusz-pakietu-" + nazwa;
  styl.textContent = arkusz;
  document.head.appendChild(styl);
}

export async function zaladujPakietNaZadanie(nazwa) {
  const wpis = pakietyNaZadanie.get(nazwa);
  // Po błędzie kolejna próba dopiero po 15 s, żeby ponowne rysowanie widoku nie powtarzało pobierania w pętli.
  if ((wpis && (wpis.trwa || wpis.api || (wpis.blad && Date.now() - wpis.czas < 15000))) || !serviceConnected()) return;
  const nowy = { trwa: true, api: null, blad: null, czas: Date.now() };
  pakietyNaZadanie.set(nazwa, nowy);
  const odp = await zadanieJson(app.adres, "/api/pakiet?nazwa=" + encodeURIComponent(nazwa), { limit: 60000 });
  if (odp.siec && odp.dane && odp.dane.ok === true && typeof odp.dane.kod === "string") {
    const adres = URL.createObjectURL(new Blob([odp.dane.kod], { type: "text/javascript" }));
    try {
      wstawArkuszPakietu(nazwa, odp.dane.arkusz);
      await uruchomSkrypt(adres, nazwa);
      nowy.api = globalThis.DanacoPakiety[nazwa](SYMBOLE_PAKIETOW);
    } catch (blad) {
      nowy.blad = "Nie udało się uruchomić widoku: " + blad.message;
    } finally {
      URL.revokeObjectURL(adres);
    }
  } else {
    nowy.blad = "Nie udało się pobrać widoku z usługi diagnostyki.";
  }
  nowy.trwa = false;
  nowy.czas = Date.now();
  odswiezWidok();
}

/* Widok z pakietu albo, do czasu jego załadowania, szkielet strony z komunikatem. */
export function widokZPakietuNaZadanie(t, funkcja, opis, pakiet = PAKIET_NARZEDZI) {
  const api = pakietNaZadanieGotowy(pakiet);
  if (api) return api[funkcja](t);
  if (serviceConnected()) zaladujPakietNaZadanie(pakiet);
  const wpis = pakietyNaZadanie.get(pakiet);
  return {
    tytul: opis.h1, h1: opis.h1, lead: opis.lead,
    tresc: [packageStatus({ connected: serviceConnected(), ready: false, error: wpis && wpis.blad }) === "offline" ? komunikat("info", viewOfflineText(opis.h1, opis.noConnection), null)
      : (wpis && wpis.blad ? komunikat("krytyczne", wpis.blad, null) : ladowanie("Wczytuję widok…", "pakiet|ladowanie|" + funkcja))],
  };
}

/* Pobranie danych widoku po wejściu na jego trasę (wołane przy każdym rysowaniu); bez załadowanego pakietu nic nie robi. */
export function pobierzZPakietuNaZadanie(t) {
  const funkcja = t && FUNKCJE_POBIERANIA[t.widok];
  const api = funkcja ? pakietNaZadanieGotowy(PAKIET_NARZEDZI) : null;
  if (api) api[funkcja](t);
}

/* Obszar serwera z pakietu „obszary” (Danaco Too, Centrum napraw, Połączenia, Uwierzytelnienia, Automatyzacje); do załadowania — komunikat, po błędzie — ponowienie. */
export function trescObszaruZPakietu(ctx, funkcja, nazwa, klucz) {
  const api = pakietNaZadanieGotowy("obszary");
  if (api) return api[funkcja](ctx);
  zaladujPakietNaZadanie("obszary");
  const blad = pakietNaZadanieBlad("obszary");
  const stan = packageStatus({ connected: serviceConnected(), ready: false, error: blad });
  // Bez połączenia z usługą pakiet nie zacznie się ładować, więc zamiast wiecznego „Wczytuję obszar…” jest stan „brak połączenia z usługą”.
  if (stan === "offline") return { tresc: [h("div", { klucz: klucz + "|pakiet-offline", "data-stan-obszaru": "offline" }, komunikat("info", areaOfflineText(nazwa), null))] };
  return { tresc: [stan === "error" ? bladPobierania("Nie udało się wczytać obszaru " + nazwa + ": " + blad, () => ponowPakietNaZadanie("obszary"), klucz + "|pakiet-blad")
    : h("div", { klucz: klucz + "|pakiet", "data-stan-obszaru": "loading" }, ladowanie("Wczytuję obszar " + nazwa + "…", klucz + "|pakiet-ladowanie"))] };
}
