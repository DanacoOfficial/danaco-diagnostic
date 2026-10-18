import { app, polaczonyZUsluga } from "./stale.js";
import { zadanieJson } from "./komunikacja.js";
import { adresPulpitu } from "./trasy.js";
import { bladPobierania, ladowanie } from "./elementy-config.js";
import { odswiezWidok } from "./rysowanie-widoku.js";
import { komunikat } from "../komponenty/komunikat/komunikat.js";
import { wersjaStrony, zglosNowaWersje } from "../komponenty/nowa-wersja/nowa-wersja.js";
import { h } from "./drzewo-dom.js";

/* ---------- Pakiety na żądanie: widoki spoza strony głównej (pakiety trzymają stronę główną poniżej budżetu bajtów) ----------
   Strona jest jednym plikiem, a jej moduły dzielą jeden zakres, więc pakiet nie może być osobnym programem: usługa (`GET /api/pakiet`) składa z modułów widoku funkcję
   `S => ({ widoki… })`, a strona uruchamia ją jako skrypt z adresu blob: (dopuszczony w polityce treści) i podaje jej z programu głównego tylko nazwy, których pakiet
   potrzebuje (`SYMBOLE_PAKIETOW`, wypełniany przy składaniu strony). Pakiet ładuje się raz na sesję strony, po wejściu na jego trasę. */
export const SYMBOLE_PAKIETOW = {};
const pakietyNaZadanie = new Map();
const FUNKCJE_POBIERANIA = { wydania: "pobierzWydania", koszty: "pobierzKoszty", zlecenia: "pobierzZlecenia", "konta-modelu": "pobierzKontaModelu", dostepy: "pobierzDostepy" };
const PAKIET_NARZEDZI = "narzedzia";
// Szczegóły techniczne błędu trafiają do konsoli (`console.error`); właściciel dostaje jedno polskie zdanie (D-39).
const KOMUNIKAT_BLEDU_PAKIETU = "Nie udało się wczytać tej części programu. Odśwież stronę; jeśli problem wraca, sprawdź dziennik usługi.";

/* Wersja pakietu z usługi różna od wersji tej strony: po aktualizacji usługi stara strona dostałaby kod nowej wersji (inny kontrakt funkcji). */
function innaWersjaProgramu(wersjaPakietu) {
  const wlasna = wersjaStrony();
  return !!wlasna && typeof wersjaPakietu === "string" && wersjaPakietu !== "" && wersjaPakietu !== "nieznana" && wersjaPakietu !== wlasna;
}

export function pakietNaZadanieGotowy(nazwa) {
  const wpis = pakietyNaZadanie.get(nazwa);
  return wpis && wpis.interfejs ? wpis.interfejs : null;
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
    skrypt.onerror = () => { skrypt.remove(); odrzuc(new Error("Przeglądarka odrzuciła skrypt pakietu " + nazwa + ".")); };
    document.head.appendChild(skrypt);
  });
}

export async function zaladujPakietNaZadanie(nazwa) {
  const wpis = pakietyNaZadanie.get(nazwa);
  // Po błędzie kolejna próba dopiero po 15 s, żeby ponowne rysowanie widoku nie powtarzało pobierania w pętli.
  if ((wpis && (wpis.trwa || wpis.interfejs || (wpis.blad && Date.now() - wpis.czas < 15000))) || !polaczonyZUsluga()) return;
  const nowy = { trwa: true, interfejs: null, blad: null, czas: Date.now() };
  pakietyNaZadanie.set(nazwa, nowy);
  const odp = await zadanieJson(app.adres, "/api/pakiet?nazwa=" + encodeURIComponent(nazwa), { limit: 60000 });
  if (odp.siec && odp.dane && odp.dane.ok === true && typeof odp.dane.kod === "string" && innaWersjaProgramu(odp.dane.wersja)) {
    nowy.blad = "Usługa ma już nowszą wersję programu niż ta strona. Odśwież stronę.";
    zglosNowaWersje(odp.dane.wersja);
  } else if (odp.siec && odp.dane && odp.dane.ok === true && typeof odp.dane.kod === "string") {
    const adres = URL.createObjectURL(new Blob([odp.dane.kod], { type: "text/javascript" }));
    try {
      await uruchomSkrypt(adres, nazwa);
      nowy.interfejs = globalThis.DanacoPakiety[nazwa](SYMBOLE_PAKIETOW);
    } catch (blad) {
      console.error("Nie udało się uruchomić pakietu " + nazwa, blad);
      nowy.blad = KOMUNIKAT_BLEDU_PAKIETU;
    } finally {
      URL.revokeObjectURL(adres);
    }
  } else {
    console.error("Nie udało się pobrać pakietu " + nazwa + ": odpowiedź " + odp.status + (odp.siec ? "" : " (brak połączenia)"));
    nowy.blad = KOMUNIKAT_BLEDU_PAKIETU;
  }
  nowy.trwa = false;
  nowy.czas = Date.now();
  odswiezWidok();
}

/* Widok z pakietu albo, do czasu jego załadowania, szkielet strony z komunikatem. */
export function widokZPakietuNaZadanie(t, funkcja, opis, pakiet = PAKIET_NARZEDZI) {
  const interfejs = pakietNaZadanieGotowy(pakiet);
  if (interfejs) return interfejs[funkcja](t);
  if (polaczonyZUsluga()) zaladujPakietNaZadanie(pakiet);
  const wpis = pakietyNaZadanie.get(pakiet);
  return {
    tytul: opis.h1, okruszki: [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: opis.h1 }], nadtytul: opis.nadtytul || "Narzędzia · Program", h1: opis.h1, wstep: opis.wstep,
    tresc: [!polaczonyZUsluga() ? komunikat("info", opis.bezPolaczenia || opis.h1 + " jest dostępny, gdy strona ma połączenie z usługą diagnostyki.", null)
      : (wpis && wpis.blad ? komunikat("krytyczne", wpis.blad, null) : ladowanie("Wczytuję…", "pakiet|ladowanie|" + funkcja))],
  };
}

/* Pobranie danych widoku po wejściu na jego trasę (wołane przy każdym rysowaniu); bez załadowanego pakietu nic nie robi. */
export function pobierzZPakietuNaZadanie(t) {
  const funkcja = t && FUNKCJE_POBIERANIA[t.widok];
  const interfejs = funkcja ? pakietNaZadanieGotowy(PAKIET_NARZEDZI) : null;
  if (interfejs) interfejs[funkcja](t);
}

/* Obszar serwera z pakietu „obszary” (Danaco Too, Centrum napraw, Połączenia, Uwierzytelnienia, Automatyzacje); do załadowania — komunikat, po błędzie — ponowienie. */
export function trescObszaruZPakietu(ctx, funkcja, nazwa, klucz) {
  const interfejs = pakietNaZadanieGotowy("obszary");
  if (interfejs) return interfejs[funkcja](ctx);
  zaladujPakietNaZadanie("obszary");
  const blad = pakietNaZadanieBlad("obszary");
  return { tresc: [blad ? bladPobierania(blad, () => ponowPakietNaZadanie("obszary"), klucz + "|pakiet-blad")
    : h("div", { klucz: klucz + "|pakiet" }, ladowanie("Wczytuję obszar " + nazwa + "…", klucz + "|pakiet-ladowanie"))] };
}
