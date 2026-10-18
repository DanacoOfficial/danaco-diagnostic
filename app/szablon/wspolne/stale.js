/* ---------- Stałe ---------- */
export const WERSJA_KONTRAKTU = 1;

export const STREFA_CZASOWA = "Europe/Warsaw";

export const CZAS = {
  odswiezanie: 5000,
  ponowienie: 30000,
  ukryta: 30000,
  limitZdrowie: 3000,
  limitStan: 6000,
  limitAkcja: 170000,
  nieudaneDoUtraty: 2,
  staroscStanuS: 180,
  dziennikMs: 60000,
};

export const PROGI_DOMYSLNE = {
  dysk_proc: [85, 95], inody_proc: [85, 95], pamiec_dostepna_proc: [10, 5], swap_proc: [60, 85],
  psi_cpu_some10: [25, 50], psi_pamiec_full10: [1, 10], psi_io_full10: [5, 20],
  obciazenie_na_watek: [1.0, 2.0], wymiana_strony_na_s: [500, 5000], sasiad_brak_s: [60, 300], wg_uzgodnienie_s: [180, 600],
};

export const ROZMIAR_STRONY_B = 4096;

export const TYTUL_APLIKACJI = "Stan serwerów Danaco";

export const app = {
  stan: null,
  stanZPliku: null,
  tryb: "ladowanie",
  adres: null,
  adresySprawdzone: [],
  bladPolaczenia: null,
  nieudane: 0,
  ui: {
    filtry: {}, listy: {}, siatki: new Map(), wstega: new Map(), wykresy: new Map(), przegladanie: new Map(),
    ostatnioWidziane: new Map(), obszaryRozwiniete: false, panelSerwer: null, panelRozwiniete: null, fokusPo: null,
  },
  trasa: null,
  narysowanaTrasa: null,
  nr: 0,
  dziennik: { wpisy: null, pobrano: 0, blad: null, trwa: false },
  stronySzczegoly: { id: null, dane: null, pobrano: 0, blad: null, trwa: false },
  dostep: {},
  zarzadzanie: {},
  formularze: {},
  zadania: { klucz: null, dane: null, blad: null, trwa: false, pobrano: 0 },
  porzadek: { klucz: null, dane: null, blad: null, trwa: false, pobrano: 0 },
  hasloZablokowane: false,
  biletResetu: null,
  sesja: null,
  ostatniaAktywnosc: 0,
  ostatniSygnalAktywnosci: 0,
  bladLogowania: null,
  logowanieTrwa: false,
  logowanie: { krok: "haslo" },
  profil: { dane: null, trwa: false, blad: null, pobrano: 0, formularz: {}, komunikaty: {}, zajete: null },
  telefon: { dane: null, trwa: false, blad: null, pobrano: 0, biezacy: null, zajete: null },
  pliki: { klucz: null, dane: null, blad: null, trwa: false, zajete: null, komunikat: null, zmianaNazwy: null, usuwany: null, nowy: null, wysylanie: null, zastap: null, przejdz: null,
    zaznaczone: new Set(), usuwanieZaznaczonych: false, bezKosza: null, szukanie: { wzor: "", trwa: false, wynik: null, blad: null }, zbiorcza: null, wskazany: null, przewinDo: null },
  kosz: { klucz: null, dane: null, blad: null, trwa: false, zajete: null, komunikat: null, wzor: "", skad: "", od: "", do: "", sortuj: "usunieto", malejaco: null, limit: 100,
    zaznaczone: new Set(), usuwany: null, usuwanieZaznaczonych: false, rozmiary: {}, rozmiaryTrwa: false, konflikt: null, oproznianie: null },
  kopie: { serwer: null, stan: null, blad: null, trwa: false, pobrano: 0, zajete: null, komunikat: null },
  poczta: nowaPoczta(),
  edycja: { klucz: null, dane: null, blad: null, trwa: false, tresc: "", zapisywanie: false, komunikat: null, podglad: null, pakiet: null, instancja: null, zmienione: false, konflikt: false, wyjscie: null, pytanieZapisu: null, separator: "\n", zgodaSeparator: false, szkic: null },
  serwery: { formularz: { konto: "danaco-official" }, dodawanie: null, blad: null, zajete: false, pobrano: false, czasomierz: null, usuwany: null, bladUsuwania: null },
  odwiedziny: { zasoby: new Map(), ostatnie: {}, eksport: { trwa: false, wynik: "", blad: "" } },
  petla: null,
  // Skąd pochodzi `stan` („plik” osadzony w stronie albo „usluga”), który serwer odpowiada na `adres`, czy trwa obieg odświeżania (`komunikacja.js`).
  zrodloStanu: "plik",
  serwerUslugi: null,
  cyklTrwa: false,
};

/* Strona połączona z usługą (sesja, tryb na żywo, znany adres): jeden predykat zamiast kopii w komponentach (komponenty przełączają się w fali 3).
   Stała strzałkowa, nie `function`: komponent `zakladka-config` ma do fali 3 własną funkcję o tej nazwie, a składanie strony pilnuje jednej kopii każdej funkcji. */
export const polaczonyZUsluga = () => app.tryb === "na-zywo" && !!app.sesja && !!app.adres;

export function nowaPoczta() {
  const cloudflare = { dane: null, blad: null, trwa: false, pobrano: false, formularz: null, zajete: null, komunikat: null, usuwanie: null };
  return {
    dane: null, blad: null, trwa: false, pobrano: false, szukaj: "", formularz: null, numerFormularza: 0, zajete: null, komunikat: null, haslo: null, usuwanie: null,
    dns: {},
    cloudflare,
    // Dawna nazwa klucza `cf` (ten sam obiekt) zostaje do fali 3, bo czyta ją `komponenty/poczta/poczta.js`.
    cf: cloudflare,
    skrzynka: { konto: null, foldery: null, bladFolderow: null, trwaFolderow: false, kluczListy: null, lista: null, bladListy: null, trwaListy: false, kluczWiadomosci: null, wiadomosc: null,
      bladWiadomosci: null, trwaWiadomosci: false, szukaj: "", jakoTekst: false },
  };
}
