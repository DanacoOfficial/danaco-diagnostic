// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "./stale.js";
import { zapamietajAdresStrony, zapiszTraseWStosie } from "./browser-history.js";
import { filtrZAdresu } from "../components/visits/visits-addresses.js";
import { matchSegments, routeAddress, routeOfState, routes, tabIds, routeStateFromMatch } from "./route-registry.js";

/* ---------- Trasy: adresy w części # (tablica tras: common/route-registry.js) ---------- */
export const PODWIDOKI_PAMIECI = tabIds("area:pamiec");

export const ROZDZIALY_POMOCY = routes.help.tabs.map((k) => ({ id: k.id, tytul: k.label }));

export const KARTY_KOSZTOW = tabIds("costs");

export function segment(t) {
  return encodeURIComponent(String(t));
}

export function adresPulpitu() { return "#/"; }

export function adresSerwera(n) { return routeAddress("server", { server: n }); }

export function adresObszaru(n, o, pod) { return (routes["area:" + o] ? routeAddress("area:" + o, { server: n }) : adresSerwera(n) + "/" + o) + (pod ? "/" + pod : ""); }

export function adresProcesu(n, p) { return adresObszaru(n, "procesy") + "/" + segment(p.pid + "-" + p.start); }

export function adresUslugi(n, j) { return adresObszaru(n, "uslugi") + "/" + segment(j); }

export function adresKontenera(n, k) { return adresObszaru(n, "kontenery") + "/" + segment(k); }

export function adresMaszyny(n, strefa, gniazdo) { return adresObszaru(n, "maszyny") + "/" + segment(strefa + "-" + gniazdo); }

export function adresSesji(n, x) { return adresObszaru(n, "sesje") + "/" + segment(x.pid + "-" + x.start); }

export function adresAlarmu(n, a) { return adresObszaru(n, "alarmy") + "/" + segment(idAlarmu(a)); }

export function adresGrupy(n, g) { return adresObszaru(n, "pamiec", "grupy") + "/" + segment(g.rodzaj + ":" + g.nazwa); }

export function adresDanacoConfig(karta) { return routeAddress("config", {}, karta); }

export function adresWydan() { return routeAddress("releases"); }

/* Karta Centrum zleceń jest w adresie po „?”: #/zlecenia?karta=agenci (karta „zlecenia” to adres bez parametru). */
export function adresZlecen(karta) { return zParametrami(routeAddress("orders"), { karta: karta && karta !== "zlecenia" ? karta : null }); }

export function adresKosztow(karta) { return routeAddress("costs", {}, karta); }

export function adresKontModelu() { return routeAddress("model-accounts"); }

export const PRINTER_TABS = tabIds("printer");

export function printerAddress(tab) { return routeAddress("printer", {}, tab); }
export function adresDostepow() { return routeAddress("access"); }

/* Przeglądarka: #/przegladarka?url=… albo ?projekt=…&kandydat=…; parametry puste są pomijane. */
export function adresPrzegladarki(parametry) { return zParametrami(routeAddress("preview-browser"), parametry); }

export function adresMiejscaConfig(identyfikator, edycja) { return routeAddress(edycja ? "config-place-edit" : "config-place", { id: identyfikator }); }

export function adresKonfiguracji(n, sciezka, parametry) { return zParametrami(adresSerwera(n) + "/konfiguracja" + (sciezka ? "/" + segment(sciezka) : ""), parametry); }

export function adresPomocy(r) { return "#/pomoc" + (r ? "/" + r : ""); }

export function adresProfilu() { return "#/profil"; }

export function adresPoczty() { return "#/poczta"; }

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
const PARAMETRY_ADRESU = { katalog: "sciezka", plik: "nazwa", jednostka: "jednostka", karta: "karta", rewizja: "rewizja", wstaw: "polecenie-sesji", konsola: "konsola", q: "tekst", panel: "panel", strona: "strona", serwer: "serwer", filtr: "filtr",
  f: "filtry", sort: "sortowanie", view: "widok-listy", more: "grupy", grp: "grupy-tabeli", row: "wiersz",
  stan: "karta", rodzaj: "karta", sortuj: "karta",
  usluga: "filtr-usluga", wynik: "filtr-wynik", okres: "filtr-okres", konto: "filtr-konto", adres: "filtr-adres", zrodlo: "jednostka",
  url: "adres-podgladu", projekt: "projekt", kandydat: "wydanie" };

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
  // Karta w adresie: identyfikator karty (Zlecenia, repozytorium konfiguracji, podkarty); widok sam sprawdza, czy zna taką kartę.
  if (rodzaj === "karta") return /^[a-z0-9-]{1,40}$/.test(w);
  // Stan widoku po „?”: filtr tekstowy listy, otwarty panel szczegółów i wybrana strona ustawień.
  if (rodzaj === "tekst") return w.length <= 100;
  if (rodzaj === "panel") return w.length <= 256;
  if (rodzaj === "strona") return /^[A-Za-z0-9_.\/-]{1,200}$/.test(w);
  // Projekty, Repozytoria i Sesje: serwer projektu i filtry listy (`stan:z-kandydatem,serwer:danaco-nexus`); sortowanie to wspólne `sort` (rodzaj „sortowanie”).
  if (rodzaj === "serwer") return /^[A-Za-z0-9][A-Za-z0-9._-]{0,62}$/.test(w);
  if (rodzaj === "filtr") return /^[A-Za-z0-9:,._-]{1,120}$/.test(w);
  // Filtry listy Historii logowań (`#/serwer/<serwer>/logowania`): usługa, wynik, okres, konto i adres.
  if (rodzaj === "filtr-usluga") return /^(?:dostep|wszystkie|ssh|diagnostic|konsola|sudo|su)$/.test(w);
  if (rodzaj === "filtr-wynik") return /^(?:ok|failed|info)$/.test(w);
  // `okres`: Historia logowań (1h…30d) i Przywracanie (wszystkie, 7, 14, 30 dni wstecz).
  if (rodzaj === "filtr-okres") return /^(?:1h|6h|24h|7d|30d|wszystkie|7|14|30)$/.test(w);
  if (rodzaj === "filtr-konto") return w.length <= 64;
  if (rodzaj === "filtr-adres") return /^[0-9A-Fa-f:.\[\]/]{1,50}$/.test(w);
  // Stan list (`common/list-state.js`): filtry „wymiar.wartość” po przecinku, kolumna sortowania („-” = malejąco), widok kafelków albo listy, rozwinięte grupy i wiersz.
  if (rodzaj === "filtry") return /^[a-z0-9-]{1,30}\.[A-Za-z0-9_-]{1,40}(?:,[a-z0-9-]{1,30}\.[A-Za-z0-9_-]{1,40}){0,19}$/.test(w);
  // Sortowanie: kolumna z „-” na początku dla malejącego; dopuszcza też myślnik w nazwie (np. Projekty), bo widok sam odrzuca nieznane kolumny.
  if (rodzaj === "sortowanie") return /^-?[a-z0-9_-]{1,40}$/.test(w);
  if (rodzaj === "widok-listy") return w === "tiles" || w === "list";
  if (rodzaj === "grupy") return /^(?:all|[a-z0-9-]{1,40}(?:,[a-z0-9-]{1,40}){0,29})$/.test(w);
  if (rodzaj === "grupy-tabeli") return /^[A-Za-z0-9_.!~*'()%,-]{1,600}$/.test(w);
  if (rodzaj === "wiersz") return /^[A-Za-z0-9_.:@\/+-]{1,200}$/.test(w);
  if (rodzaj === "rewizja") return /^[0-9a-f]{7,40}$/.test(w);
  // Przeglądarka: adres strony do podglądu (host sprawdza usługa), identyfikator projektu i wydania kandydata.
  if (rodzaj === "adres-podgladu") return w.length <= 2048 && /^https:\/\/[^\s]+$/.test(w);
  if (rodzaj === "projekt") return /^[a-z0-9][a-z0-9.-]{0,79}$/.test(w);
  if (rodzaj === "wydanie") return /^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$/.test(w);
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
  const [baza, zapytanie] = location.hash.split("?");
  const adres = zParametrami(baza, Object.assign({}, t.parametry, zmiana));
  // Parametry własne widoku (filtry Odwiedzin i Sprzedaży: okres, grupa, witryna, kto…) nie są na liście znanych i zostają w adresie, gdy lista zmienia swój stan (?q, ?sort, ?row, ?panel).
  const wlasne = new URLSearchParams(Array.from(new URLSearchParams(zapytanie || "")).filter(([nazwa]) => !(nazwa in zmiana) && !(nazwa in t.parametry)));
  history.replaceState(history.state, "", wlasne.size ? adres + (adres.includes("?") ? "&" : "?") + wlasne.toString() : adres);
  zapamietajAdresStrony();
  t.parametry = parametryAdresu(location.hash.split("?")[1]);
  zapiszTraseWStosie();
}

export function rozbierzAdres(hash) {
  const trasa = rozbierzTrase(hash);
  trasa.parametry = parametryAdresu(String(hash || "").split("?")[1]);
  return trasa;
}

function rozbierzTrase(hash) {
  const [surowy, zapytanieAdresu] = String(hash || "").replace(/^#/, "").split("?", 2);
  if (surowy === "" || surowy === "/") return routeStateFromMatch(matchSegments([]));
  let cz;
  try {
    cz = surowy.replace(/^\//, "").split("/").map((x) => decodeURIComponent(x));
  } catch (_) {
    return { widok: "brak", klucz: "brak|" + surowy };
  }
  while (cz.length && cz[cz.length - 1] === "") cz.pop();
  const brak = { widok: "brak", klucz: "brak|" + surowy };
  if (!surowy.startsWith("/")) return brak;
  const match = matchSegments(cz);
  if (!match) return cz[0] === "serwer" && cz[1] ? Object.assign(brak, { serwer: cz[1] }) : brak;
  const t = routeStateFromMatch(match);
  if (t.widok === "odwiedziny" || t.widok === "odwiedziny-wizyta") t.filtr = filtrZAdresu(zapytanieAdresu);
  return t;
}

/* Głębokość strony z rejestru (długość łańcucha rodziców); steruje kierunkiem animacji przejścia. */
export function glebokosc(t) {
  return t ? routeOfState(t).depth : 0;
}
