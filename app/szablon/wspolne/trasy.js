import { app } from "./stale.js";
import { zapamietajAdresStrony } from "./historia-przegladarki.js";
import { rozbierzTraseConfig } from "./config-model.js";
import { KARTY_PLIKU, rozbierzTraseKonfiguracji } from "./konfiguracja-model.js";

/* ---------- Trasy: adresy w części # ---------- */
/* Rozbiory tras komponentów (pierwszy segment adresu → funkcja `(czesci, zapytanie, brak) → trasa`) rejestruje `uruchomienie.js`:
   moduł wspólny nie importuje komponentów (reguła modułów wspólnych D.2). */
const ROZBIORY = new Map();

export function zarejestrujRozbior(segmentAdresu, rozbior) {
  ROZBIORY.set(segmentAdresu, rozbior);
}

const ID_OBSZAROW = ["alarmy", "procesor", "pamiec", "dyski", "uslugi", "zadania", "automatyzacje", "kontenery", "procesy", "maszyny", "siec", "polaczenia", "sesje", "kosz", "kopie", "aktualizacje", "dostep", "uwierzytelnienia", "konta", "zapora", "dzienniki", "witryny", "danaco-too", "trend", "centrum-napraw", "naprawy"];

export const PODWIDOKI_PAMIECI = ["grupy", "procesy", "swap"];

export const ROZDZIALY_POMOCY = [
  { id: "czytanie", tytul: "Jak czytać tę stronę" },
  { id: "kolory", tytul: "Kolory i znaczki" },
  { id: "naprawy", tytul: "Naprawy i ryzyko" },
  { id: "slowniczek", tytul: "Słowniczek" },
  { id: "klawiatura", tytul: "Klawiatura" },
];

const SZCZEGOLY_OBSZARU = { procesy: "proces", uslugi: "usluga", zadania: "zadanie", kontenery: "kontener", maszyny: "maszyna", sesje: "sesja", alarmy: "alarm" };

export const KARTY_KOSZTOW = ["konta", "zuzycie", "limity"];

const GLEBOKOSC = { pulpit: 0, wydania: 1, koszty: 1, "konta-modelu": 2, dostepy: 1, zlecenia: 1, serwer: 1, strony: 1, pomoc: 1, profil: 1, "dodaj-serwer": 1, odwiedziny: 1, poczta: 1, "danaco-config": 1, brak: 1, obszar: 2, "cel-strony": 2, pliki: 2, konfiguracja: 2, "danaco-config-miejsce": 2, "danaco-config-edycja": 3, "odwiedziny-wizyta": 2, terminal: 2, "poczta-konto": 2, "poczta-domena": 2, "poczta-skrzynka": 2, edycja: 3 };

export function segment(t) {
  return encodeURIComponent(String(t));
}

export function adresPulpitu() { return "#/"; }

export function adresSerwera(n) { return "#/serwer/" + segment(n); }

export function adresObszaru(n, o, pod) { return adresSerwera(n) + "/" + o + (pod ? "/" + pod : ""); }

export function adresProcesu(n, p) { return adresObszaru(n, "procesy") + "/" + segment(p.pid + "-" + p.start); }

export function adresUslugi(n, j) { return adresObszaru(n, "uslugi") + "/" + segment(j); }

export function adresKontenera(n, k) { return adresObszaru(n, "kontenery") + "/" + segment(k); }

export function adresMaszyny(n, strefa, gniazdo) { return adresObszaru(n, "maszyny") + "/" + segment(strefa + "-" + gniazdo); }

export function adresSesji(n, x) { return adresObszaru(n, "sesje") + "/" + segment(x.pid + "-" + x.start); }

export function adresAlarmu(n, a) { return adresObszaru(n, "alarmy") + "/" + segment(idAlarmu(a)); }

export function adresGrupy(n, g) { return adresObszaru(n, "pamiec", "grupy") + "/" + segment(g.rodzaj + ":" + g.nazwa); }

export function adresDanacoConfig(karta) { return "#/danaco-config" + (karta && karta !== "uruchomienia" ? "/" + karta : ""); }

export function adresWydan() { return "#/wydania"; }

export function adresZlecen() { return "#/zlecenia"; }

export function adresKosztow(karta) { return "#/koszty" + (karta && karta !== "konta" ? "/" + karta : ""); }

export function adresKontModelu() { return "#/konta-modelu"; }
export function adresDostepow() { return "#/dostepy"; }

export function adresMiejscaConfig(identyfikator, edycja) { return "#/danaco-config/miejsce/" + segment(identyfikator) + (edycja ? "/edycja" : ""); }

export function adresKonfiguracji(n, sciezka, parametry) { return zParametrami(adresSerwera(n) + "/konfiguracja" + (sciezka ? "/" + segment(sciezka) : ""), parametry); }

export function adresPomocy(r) { return "#/pomoc" + (r ? "/" + r : ""); }

export function adresProfilu() { return "#/profil"; }

export function adresStron() { return "#/strony"; }

export function adresCelu(idCelu) { return adresStron() + "/" + segment(idCelu); }

export function adresDodawaniaSerwera() { return "#/dodaj-serwer"; }

export function adresPlikow(n, sciezka, parametry) { return zParametrami(adresSerwera(n) + "/pliki" + (sciezka && sciezka !== "/" ? "/" + segment(sciezka) : ""), parametry); }

export function adresEdycji(n, sciezka) { return adresSerwera(n) + "/edycja/" + segment(sciezka); }

export function idAlarmu(a) {
  return typeof a.id === "string" && a.id ? a.id : [a.obszar, a.cel === null || a.cel === undefined ? "" : (typeof a.cel === "object" ? JSON.stringify(a.cel) : a.cel), a.poziom].join(":");
}

/* Parametry adresu widoku (część po „?”): tylko znane nazwy i tylko poprawne wartości. Inne widoki i paczki linkują przez nie do
   konkretnego elementu (np. ?plik= w eksploratorze, ?katalog= w terminalu); widok czyta je z `t.parametry`. */
const PARAMETRY_ADRESU = { katalog: "sciezka", plik: "nazwa", jednostka: "jednostka", karta: "karta", rewizja: "rewizja", wstaw: "polecenie-sesji", konsola: "konsola" };

/* ?wstaw= w terminalu: wyłącznie polecenie przejęcia sesji z identyfikatorem albo stałe polecenie odnowienia logowania gh (bez innych znaków
   powłoki). Terminal wstawia je do wiersza poleceń bez Enter, więc odnośnik nie może sam niczego uruchomić. */
const WZOR_POLECENIA_SESJI = /^(?:danaco-session-takeover [A-Za-z0-9._-]{1,100}(?: --uruchom)?|gh auth (?:status|refresh -h github\.com))$/;

export const MAKS_DLUGOSC_SCIEZKI = 4096;

export const MAKS_DLUGOSC_NAZWY_PLIKU = 255;

const ZNAKI_STERUJACE = /[\u0000-\u001f\u007f]/;

export function sciezkaPoprawna(s) {
  return typeof s === "string" && s.startsWith("/") && s.length <= MAKS_DLUGOSC_SCIEZKI && !ZNAKI_STERUJACE.test(s);
}

export function parametrPoprawny(rodzaj, w) {
  if (typeof w !== "string" || w === "" || ZNAKI_STERUJACE.test(w)) return false;
  if (rodzaj === "sciezka") return sciezkaPoprawna(w);
  if (rodzaj === "nazwa") return w.length <= MAKS_DLUGOSC_NAZWY_PLIKU && !w.includes("/") && w !== "." && w !== "..";
  if (rodzaj === "jednostka") return /^[A-Za-z0-9:_.@\\-]{1,256}$/.test(w);
  if (rodzaj === "karta") return KARTY_PLIKU.includes(w);
  if (rodzaj === "rewizja") return /^[0-9a-f]{7,40}$/.test(w);
  if (rodzaj === "polecenie-sesji") return WZOR_POLECENIA_SESJI.test(w);
  // Konsola terminala: identyfikator z modelu dostępów (bash, pwsh, node…); usługa sprawdza, czy jest włączona.
  if (rodzaj === "konsola") return /^[a-z0-9][a-z0-9-]{0,62}$/.test(w);
  return false;
}

function parametryAdresu(zapytanie) {
  const wynik = {};
  const p = new URLSearchParams(zapytanie || "");
  for (const [nazwa, rodzaj] of Object.entries(PARAMETRY_ADRESU)) {
    const w = p.get(nazwa);
    if (parametrPoprawny(rodzaj, w)) wynik[nazwa] = w;
  }
  return wynik;
}

export function zParametrami(adres, parametry) {
  const p = new URLSearchParams();
  for (const [nazwa, rodzaj] of Object.entries(PARAMETRY_ADRESU)) {
    const w = parametry ? parametry[nazwa] : null;
    if (parametrPoprawny(rodzaj, w)) p.set(nazwa, w);
  }
  const zapytanie = p.toString();
  return zapytanie ? adres + "?" + zapytanie : adres;
}

/* Zmiana parametrów bieżącego widoku bez nowego wpisu historii (np. „zostań w obecnym terminalu” usuwa ?katalog=). */
export function zmienParametryAdresu(zmiana) {
  const t = app.trasa;
  if (!t) return;
  const baza = location.hash.split("?")[0];
  history.replaceState(history.state, "", zParametrami(baza, Object.assign({}, t.parametry, zmiana)));
  zapamietajAdresStrony();
  t.parametry = parametryAdresu(location.hash.split("?")[1]);
}

export function rozbierzAdres(hash) {
  const trasa = rozbierzTrase(hash);
  trasa.parametry = parametryAdresu(String(hash || "").split("?")[1]);
  return trasa;
}

function rozbierzTrase(hash) {
  const [surowy, zapytanieAdresu] = String(hash || "").replace(/^#/, "").split("?", 2);
  if (surowy === "" || surowy === "/") return { widok: "pulpit", klucz: "pulpit" };
  let czesci;
  try {
    czesci = surowy.replace(/^\//, "").split("/").map((x) => decodeURIComponent(x));
  } catch (_) {
    return { widok: "brak", klucz: "brak|" + surowy };
  }
  while (czesci.length && czesci[czesci.length - 1] === "") czesci.pop();
  const brak = { widok: "brak", klucz: "brak|" + surowy };
  if (!surowy.startsWith("/")) return brak;
  const rozbior = ROZBIORY.get(czesci[0]);
  if (rozbior) return rozbior(czesci, zapytanieAdresu, brak);
  if (czesci[0] === "wydania" && czesci.length === 1) return { widok: "wydania", klucz: "wydania" };
  if (czesci[0] === "zlecenia" && czesci.length === 1) return { widok: "zlecenia", klucz: "zlecenia" };
  if (czesci[0] === "konta-modelu" && czesci.length === 1) return { widok: "konta-modelu", klucz: "konta-modelu" };
  if (czesci[0] === "dostepy" && czesci.length === 1) return { widok: "dostepy", klucz: "dostepy" };
  if (czesci[0] === "koszty" && czesci.length <= 2) {
    const karta = czesci[1] || "konta";
    return KARTY_KOSZTOW.includes(karta) ? { widok: "koszty", karta, klucz: "koszty|" + karta } : brak;
  }
  if (czesci[0] === "profil" && czesci.length === 1) return { widok: "profil", klucz: "profil" };
  if (czesci[0] === "strony" && czesci.length === 1) return { widok: "strony", klucz: "strony" };
  if (czesci[0] === "strony" && czesci.length === 2) return { widok: "cel-strony", id: czesci[1], klucz: "cel-strony|" + czesci[1] };
  if (czesci[0] === "dodaj-serwer" && czesci.length === 1) return { widok: "dodaj-serwer", klucz: "dodaj-serwer" };
  if (czesci[0] === "poczta") {
    if (czesci.length === 1) return { widok: "poczta", klucz: "poczta" };
    if (czesci[1] === "konto" && czesci.length === 3) return { widok: "poczta-konto", id: czesci[2], klucz: "poczta-konto|" + czesci[2] };
    if (czesci[1] === "domena" && czesci.length === 3) return { widok: "poczta-domena", id: czesci[2], klucz: "poczta-domena|" + czesci[2] };
    if (czesci[1] === "skrzynka" && czesci.length >= 3 && czesci.length <= 5) return { widok: "poczta-skrzynka", konto: czesci[2], folder: czesci[3] || null, wiadomosc: czesci[4] || null, klucz: "poczta-skrzynka|" + czesci.slice(2).join("|") };
    return brak;
  }
  if (czesci[0] === "danaco-config") return rozbierzTraseConfig(czesci, brak);
  if (czesci[0] === "pomoc" && czesci.length <= 2) {
    const rozdzial = czesci[1] && ROZDZIALY_POMOCY.some((r) => r.id === czesci[1]) ? czesci[1] : null;
    if (czesci[1] && !rozdzial) return brak;
    return { widok: "pomoc", rozdzial, klucz: "pomoc" };
  }
  if (czesci[0] !== "serwer" || !czesci[1]) return brak;
  const serwer = czesci[1];
  if (czesci.length === 2) return { widok: "serwer", serwer, klucz: "serwer|" + serwer };
  if (czesci[2] === "pliki" && czesci.length <= 4) {
    const sciezka = czesci.length === 4 ? czesci[3] : "/";
    if (!sciezka.startsWith("/")) return Object.assign(brak, { serwer });
    return { widok: "pliki", serwer, sciezka, klucz: "pliki|" + serwer };
  }
  if (czesci[2] === "edycja" && czesci.length === 4 && czesci[3].startsWith("/")) return { widok: "edycja", serwer, sciezka: czesci[3], klucz: "edycja|" + serwer + "|" + czesci[3] };
  if (czesci[2] === "konfiguracja") return rozbierzTraseKonfiguracji(czesci, serwer, brak);
  if (czesci[2] === "terminal" && czesci.length === 3) return { widok: "terminal", serwer, klucz: "terminal|" + serwer };
  const obszar = czesci[2];
  if (!ID_OBSZAROW.includes(obszar)) return Object.assign(brak, { serwer });
  if (czesci.length === 3) return { widok: "obszar", serwer, obszar, podwidok: obszar === "pamiec" ? "grupy" : null, klucz: "obszar|" + serwer + "|" + obszar + (obszar === "pamiec" ? "|grupy" : "") };
  if (obszar === "pamiec") {
    if (!PODWIDOKI_PAMIECI.includes(czesci[3])) return Object.assign(brak, { serwer });
    if (czesci.length === 4) return { widok: "obszar", serwer, obszar, podwidok: czesci[3], klucz: "obszar|" + serwer + "|pamiec|" + czesci[3] };
    if (czesci[3] === "grupy" && czesci.length === 5) return { widok: "grupa", serwer, obszar, id: czesci[4], klucz: "grupa|" + serwer + "|" + czesci[4] };
    return Object.assign(brak, { serwer });
  }
  if (czesci.length === 4 && SZCZEGOLY_OBSZARU[obszar]) {
    return { widok: SZCZEGOLY_OBSZARU[obszar], serwer, obszar, id: czesci[3], klucz: SZCZEGOLY_OBSZARU[obszar] + "|" + serwer + "|" + czesci[3] };
  }
  return Object.assign(brak, { serwer });
}

export function glebokosc(t) {
  return t ? (GLEBOKOSC[t.widok] === undefined ? 3 : GLEBOKOSC[t.widok]) : 0;
}
