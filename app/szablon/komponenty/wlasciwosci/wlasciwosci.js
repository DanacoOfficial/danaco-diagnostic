import { CZAS, STREFA_CZASOWA } from "../../wspolne/stale.js";
import { bajty, ilosc, liczba, ms, tablica } from "../../wspolne/formatowanie.js";
import { h, id, ikona } from "../../wspolne/drzewo-dom.js";
import { adresPlikow } from "../../wspolne/trasy.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { odswiezListe, pobierzPlik, polaczSciezke, zapytaniePlikow } from "../eksplorator/eksplorator.js";
import { etykietaKopii, otworzPrzywracanie } from "../przywracanie-kopii/przywracanie-kopii.js";
import {
  bityWpisu,
  jedenWpisUpr,
  nowyStanUprawnien,
  opisMigawki,
  przyciskUpr,
  pytanieOZamknieciuUpr,
  stopkaUpr,
  upr,
  ustawUprawnienia,
  widokEdycjiUpr,
  widokPodgladuUpr,
  widokWynikuUpr,
} from "../uprawnienia/uprawnienia.js";

/* ---------- Właściwości plików i katalogów ---------- */
const oknoWlasciwosci = id("okno-wlasciwosci");

const ZAKLADKI_WLASCIWOSCI = [["ogolne", "Ogólne"], ["uprawnienia", "Uprawnienia"], ["operacje", "Operacje"], ["historia", "Historia"]];

const LIMIT_SUMY_PLIKU_B = 4 * 1024 ** 3;

const CZAS_ROZMIARU_KATALOGU_MS = 80000;

const CZAS_SUMY_PLIKU_MS = 320000;

export const CZAS_KOPIOWANIA_MS = 1950000;

export const CZAS_PAKOWANIA_MS = 1050000;

const CZAS_KOMUNIKATU_KOPII_MS = 2500;

const ETYKIETY_AKCJI_HISTORII = {
  "pliki-zapisz": "Zapis treści", "pliki-nazwa": "Zmiana nazwy", "pliki-usun": "Usunięcie", "pliki-katalog": "Utworzenie katalogu", "pliki-wyslij": "Wysłanie pliku",
  "pliki-uprawnienia-ustaw": "Zmiana uprawnień", "pliki-przenies": "Przeniesienie", "pliki-kopiuj": "Kopiowanie", "pliki-spakuj": "Spakowanie do ZIP",
  "kosz-przywroc": "Przywrócenie z kosza", "kosz-usun": "Usunięcie z kosza", "pliki-punkt-przywroc": "Przywrócenie z kopii",
};

const POWODY_PRZERWANIA_LICZENIA = { "limit-czasu": "limit czasu", "limit-wpisow": "limit liczby wpisów" };

const fDataPelna = new Intl.DateTimeFormat("pl-PL", { timeZone: STREFA_CZASOWA, dateStyle: "long", timeStyle: "medium" });

export let wl = null;

function dataPelna(iso) {
  const t = ms(iso);
  return t === null ? null : fDataPelna.format(t);
}

export function nowyStanOgolnych() {
  return { laduje: false, blad: null, dane: null, rozmiar: null, suma: null, skopiowano: null, bladKopiowania: null };
}

export function nowyStanHistorii() {
  return { laduje: false, blad: null, wpisy: null };
}

function nowyStanOperacji(katalog, nazwa) {
  return { nowaNazwa: nazwa, katalogCelu: katalog, nazwaCelu: nazwa, katalogZip: katalog, nazwaZip: nazwa + ".zip", komunikat: null, konflikt: null, usuwanie: null };
}

function nowyStanWlasciwosci(serwer, katalog, nazwy, zakladka, tylkoOdczyt) {
  const jeden = nazwy.length === 1;
  const nazwa = jeden ? nazwy[0] : null;
  return {
    serwer, katalog, nazwy, jeden, nazwa, sciezka: jeden ? polaczSciezke(katalog, nazwa) : null, tylkoOdczyt: !!tylkoOdczyt, zakladka: jeden ? zakladka : "uprawnienia",
    ogolne: nowyStanOgolnych(), historia: nowyStanHistorii(), op: jeden ? nowyStanOperacji(katalog, nazwa) : null,
    praca: null, usuniety: null, pytanieOZamkniecie: false, zamykanieMimoPracy: false,
  };
}

function czyTylkoOdczytWl() {
  return wl.tylkoOdczyt || !!(wl.ogolne.dane && (wl.ogolne.dane.kosz || wl.ogolne.dane.kopia));
}

export function otworzWlasciwosci(serwer, katalog, nazwy, zakladka, tylkoOdczyt) {
  wl = nowyStanWlasciwosci(serwer, katalog, nazwy, zakladka || "ogolne", tylkoOdczyt);
  ustawUprawnienia(null);
  wybierzZakladke(wl.zakladka);
  if (!oknoWlasciwosci.open) oknoWlasciwosci.showModal();
}

export function otworzUprawnienia(serwer, katalog, nazwy) {
  otworzWlasciwosci(serwer, katalog, nazwy, "uprawnienia", false);
}

function wybierzZakladke(zakladka) {
  wl.zakladka = zakladka;
  if (zakladka === "ogolne" || zakladka === "operacje") wczytajOgolne(false);
  if (zakladka === "uprawnienia") wczytajUprawnienia();
  if (zakladka === "historia") wczytajHistorie(false);
  rysujWlasciwosci();
}

function trwaPracaWl() {
  return !!((upr && upr.zajete && !upr.zamykanieMimoPracy) || (wl && wl.praca && !wl.zamykanieMimoPracy));
}

export function zamknijWlasciwosci() {
  if (trwaPracaWl()) {
    if (upr && upr.zajete && !upr.zamykanieMimoPracy) upr.pytanieOZamkniecie = true;
    else wl.pytanieOZamkniecie = true;
    rysujWlasciwosci();
    return;
  }
  if (oknoWlasciwosci.open) oknoWlasciwosci.close();
}

oknoWlasciwosci.addEventListener("cancel", (e) => {
  if (trwaPracaWl()) { e.preventDefault(); zamknijWlasciwosci(); }
});

oknoWlasciwosci.addEventListener("close", () => {
  wl = null;
  ustawUprawnienia(null);
  oknoWlasciwosci.replaceChildren();
});

async function wczytajOgolne(wymus) {
  const moje = wl;
  const og = moje.ogolne;
  if (!wymus && (og.dane || og.laduje)) return;
  const sciezka = moje.sciezka;
  og.laduje = true;
  og.blad = null;
  const w = await zapytaniePlikow("/api/pliki/wlasciwosci", { serwer: moje.serwer, sciezka }, CZAS.limitStan * 5);
  if (wl !== moje || moje.ogolne !== og) return;
  og.laduje = false;
  if (w.ok) og.dane = w.dane;
  else og.blad = w.blad || "Nie udało się odczytać właściwości.";
  rysujWlasciwosci();
}

async function wczytajUprawnienia() {
  const moje = wl;
  if (upr) return;
  const sciezki = moje.nazwy.map((n) => polaczSciezke(moje.katalog, n));
  ustawUprawnienia(nowyStanUprawnien(moje.serwer, moje.katalog, sciezki));
  const u = upr;
  const w = await zapytaniePlikow("/api/pliki/uprawnienia/odczyt", { serwer: moje.serwer, sciezki }, CZAS.limitStan * 5);
  if (upr !== u) return;
  u.laduje = false;
  if (!w.ok) u.blad = w.blad || "Nie udało się odczytać uprawnień.";
  else {
    u.konta = tablica(w.dane.konta);
    u.grupy = tablica(w.dane.grupy);
    u.kontaPozostale = tablica(w.dane.konta_pozostale);
    u.grupyPozostale = tablica(w.dane.grupy_pozostale);
    u.wpisy = tablica(w.dane.wpisy).filter((x) => !x.odmowa);
    u.odmowy = tablica(w.dane.wpisy).filter((x) => x.odmowa);
    if (jedenWpisUpr(u)) {
      const wpis = u.wpisy[0];
      Object.assign(u, { wlasciciel: wpis.wlasciciel, grupa: wpis.grupa, prawa: bityWpisu(wpis) });
    }
  }
  rysujWlasciwosci();
}

async function wczytajHistorie(wymus) {
  const moje = wl;
  const hs = moje.historia;
  if (!wymus && (hs.wpisy || hs.laduje)) return;
  hs.laduje = true;
  hs.blad = null;
  const w = await zapytaniePlikow("/api/pliki/historia", { serwer: moje.serwer, sciezka: moje.sciezka }, CZAS.limitStan * 5);
  if (wl !== moje || moje.historia !== hs) return;
  hs.laduje = false;
  if (w.ok) hs.wpisy = tablica(w.dane.wpisy);
  else hs.blad = w.blad || "Nie udało się odczytać historii.";
  rysujWlasciwosci();
}

function odswiezWlasciwosci() {
  wl.ogolne = nowyStanOgolnych();
  wl.historia = nowyStanHistorii();
  wybierzZakladke(wl.zakladka);
}

export function rysujWlasciwosci() {
  if (!wl) { oknoWlasciwosci.replaceChildren(); return; }
  const aktywny = oknoWlasciwosci.querySelector(":focus");
  const klucz = aktywny ? aktywny.getAttribute("data-klucz") : null;
  const przewiniecie = oknoWlasciwosci.querySelector(".okno-tresc");
  const przesuniecie = przewiniecie ? przewiniecie.scrollTop : 0;
  const zajete = !!(wl.praca || wl.ogolne.laduje || (upr && (upr.laduje || upr.zajete)));
  oknoWlasciwosci.setAttribute("aria-busy", zajete ? "true" : "false");
  oknoWlasciwosci.replaceChildren(h("div", { klasa: "okno-wnetrze" },
    naglowekWlasciwosci(),
    wl.jeden ? paskiZakladekWl() : null,
    pytanieOZamknieciuWl(),
    h("div", { klasa: "wlasciwosci-panel", id: "wl-panel", rola: wl.jeden ? "tabpanel" : null, "aria-labelledby": wl.jeden ? "wl-zakladka-" + wl.zakladka : null }, trescZakladkiWl())));
  const nowaTresc = oknoWlasciwosci.querySelector(".okno-tresc");
  if (nowaTresc) nowaTresc.scrollTop = przesuniecie;
  if (klucz) {
    const el = Array.from(oknoWlasciwosci.querySelectorAll("[data-klucz]")).find((x) => x.getAttribute("data-klucz") === klucz);
    if (el) el.focus();
  }
}

function naglowekWlasciwosci() {
  const tytul = wl.jeden ? wl.nazwa : (wl.nazwy.length > 1 ? ilosc(wl.nazwy.length, "wpis", "wpisy", "wpisów") : "Uprawnienia");
  return h("div", { klasa: "okno-naglowek" },
    h("div", null,
      h("p", { klasa: "k-kicker" }, h("span", { klasa: "uprawnienia-bez-lamania" }, (wl.jeden ? "Właściwości" : "Uprawnienia") + " ·"), " ", h("span", { klasa: "uprawnienia-bez-lamania" }, wl.serwer)),
      h("h2", { id: "okno-wlasciwosci-tytul", klasa: "uprawnienia-tytul" }, tytul)),
    h("button", { type: "button", klasa: "przycisk-ikona", "aria-label": "Zamknij okno", klucz: "wl|zamknij", onclick: zamknijWlasciwosci }, ikona("zamknij")));
}

function paskiZakladekWl() {
  const zakladki = ZAKLADKI_WLASCIWOSCI.filter(([k]) => !(k === "uprawnienia" && czyTylkoOdczytWl()));
  const wybierz = (k) => {
    wybierzZakladke(k);
    const el = oknoWlasciwosci.querySelector('[data-klucz="wl|zakladka|' + k + '"]');
    if (el) el.focus();
  };
  return h("div", { klasa: "wlasciwosci-zakladki", rola: "tablist", "aria-label": "Sekcje właściwości" },
    zakladki.map(([k, nazwa], i) => h("button", {
      type: "button", rola: "tab", id: "wl-zakladka-" + k, klasa: "wlasciwosci-zakladka", klucz: "wl|zakladka|" + k, "aria-selected": wl.zakladka === k ? "true" : "false", "aria-controls": "wl-panel",
      tabindex: wl.zakladka === k ? "0" : "-1", onclick: () => wybierz(k),
      onkeydown: (e) => {
        const cel = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: zakladki.length - 1 }[e.key];
        if (cel === undefined) return;
        e.preventDefault();
        wybierz(zakladki[(cel + zakladki.length) % zakladki.length][0]);
      },
    }, nazwa)));
}

function pytanieOZamknieciuWl() {
  if (upr && upr.pytanieOZamkniecie) return pytanieOZamknieciuUpr(upr);
  if (!wl.pytanieOZamkniecie) return null;
  return h("div", { klasa: "uprawnienia-pytanie", rola: "alert" },
    komunikat("uwaga", "Operacja trwa. Zamknięcie okna jej nie przerwie, ale nie zobaczysz wyniku."),
    h("div", { klasa: "przycisk-rzad uprawnienia-rzad-przyciskow" },
      przyciskUpr("Zostań", () => { wl.pytanieOZamkniecie = false; rysujWlasciwosci(); }, { obrys: true }),
      przyciskUpr("Zamknij mimo to", () => { wl.zamykanieMimoPracy = true; zamknijWlasciwosci(); })));
}

function trescZakladkiWl() {
  if (wl.usuniety) {
    return [h("div", { klasa: "okno-tresc", rola: "status" }, h("p", { klasa: "okno-sukces" }, ikona("ok"), h("span", null, wl.usuniety))), stopkaUpr(przyciskUpr("Zamknij", zamknijWlasciwosci))];
  }
  if (!wl.jeden || wl.zakladka === "uprawnienia") return widokUprawnien();
  if (wl.zakladka === "operacje") return widokOperacji();
  if (wl.zakladka === "historia") return widokHistorii();
  return widokOgolne();
}

function widokUprawnien() {
  if (!upr) return h("div", { klasa: "okno-tresc" }, h("p", { klasa: "ladowanie", rola: "status" }, h("span", { klasa: "ladowanie-kolko" }), "Odczytuję uprawnienia…"));
  return upr.krok === "podglad" ? widokPodgladuUpr(upr) : (upr.krok === "wynik" ? widokWynikuUpr(upr) : widokEdycjiUpr(upr));
}

function stopkaWl(bezOdswiezania) {
  return stopkaUpr(bezOdswiezania ? null : przyciskUpr("Odśwież", odswiezWlasciwosci, { obrys: true }), przyciskUpr("Zamknij", zamknijWlasciwosci));
}

function ladowanieWl(tekst) {
  return [h("div", { klasa: "okno-tresc" }, h("p", { klasa: "ladowanie", rola: "status" }, h("span", { klasa: "ladowanie-kolko" }), tekst)), stopkaWl(true)];
}

function bladWl(tekst) {
  return [h("div", { klasa: "okno-tresc" }, komunikat("krytyczne", tekst)), stopkaUpr(przyciskUpr("Spróbuj ponownie", odswiezWlasciwosci, { obrys: true }), przyciskUpr("Zamknij", zamknijWlasciwosci))];
}

/* Ogólne */
function opisTypuWl(d) {
  if (d.typ === "plik") return "Plik";
  if (d.typ === "katalog") return "Katalog";
  if (d.typ === "dowiazanie") return d.cel_istnieje ? (d.cel_katalog ? "Dowiązanie symboliczne do katalogu" : "Dowiązanie symboliczne do pliku") : "Dowiązanie symboliczne (cel nie istnieje)";
  return d.rodzaj_specjalny ? d.rodzaj_specjalny.charAt(0).toUpperCase() + d.rodzaj_specjalny.slice(1) : "Plik specjalny";
}

function nazwaWlasciciela(nazwa, numer) {
  return nazwa === String(numer) ? nazwa : nazwa + " (" + numer + ")";
}

export async function kopiujDoSchowka(tekst) {
  let udane = false;
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(tekst);
      udane = true;
    }
  } catch (_) {
    udane = false;
  }
  if (udane) return true;
  const pole = h("textarea", { klasa: "wlasciwosci-schowek", readonly: true, "aria-hidden": "true", tabindex: "-1" });
  pole.value = tekst;
  // Otwarte okno modalne blokuje resztę strony, więc pole zapasowe musi leżeć w nim; poza oknem (np. element ścieżki) wystarcza strona.
  (oknoWlasciwosci.open ? oknoWlasciwosci : document.body).appendChild(pole);
  const fokus = document.activeElement;
  pole.select();
  try {
    udane = document.execCommand("copy");
  } catch (_) {
    udane = false;
  }
  pole.remove();
  if (fokus && fokus !== document.body && typeof fokus.focus === "function") fokus.focus({ preventScroll: true });
  return udane;
}

async function kopiujWl(klucz, tekst) {
  const moje = wl;
  const og = moje.ogolne;
  const udane = await kopiujDoSchowka(tekst);
  og.skopiowano = udane ? klucz : null;
  og.bladKopiowania = udane ? null : klucz;
  rysujWlasciwosci();
  const przycisk = oknoWlasciwosci.querySelector('[data-klucz="wl|kopiuj|' + klucz + '"]');
  if (przycisk) przycisk.focus();
  setTimeout(() => {
    if (wl !== moje || moje.ogolne !== og) return;
    og.skopiowano = null;
    og.bladKopiowania = null;
    if (moje.zakladka === "ogolne") rysujWlasciwosci();
  }, CZAS_KOMUNIKATU_KOPII_MS);
}

function przyciskKopiowania(klucz, tekst, etykieta) {
  const og = wl.ogolne;
  return h("span", { klasa: "wlasciwosci-kopiowanie" },
    h("button", { type: "button", klasa: "link-akcji", klucz: "wl|kopiuj|" + klucz, "aria-label": etykieta, onclick: () => kopiujWl(klucz, tekst) }, "Kopiuj"),
    h("span", { klasa: "przyciszone wlasciwosci-przyciszone", rola: "status" }, og.skopiowano === klucz ? "Skopiowano" : (og.bladKopiowania === klucz ? "Nie udało się skopiować" : "")));
}

function przyciskMalyWl(tekst, dzialanie, klucz, o) {
  return h("button", { type: "button", klasa: ["przycisk okno-przycisk przycisk-maly", o && o.obrys === false ? null : "przycisk-obrys", o && o.niebezpieczny ? "przycisk-niebezpieczny" : null, o && o.klasa], klucz,
    disabled: (o && o.wylaczony) || wl.praca ? true : null, onclick: dzialanie }, tekst);
}

async function policzRozmiar() {
  const moje = wl;
  const og = moje.ogolne;
  if (og.rozmiar && og.rozmiar.trwa) return;
  og.rozmiar = { trwa: true, wynik: null, blad: null };
  rysujWlasciwosci();
  const w = await zapytaniePlikow("/api/pliki/wlasciwosci/rozmiar", { serwer: moje.serwer, sciezka: moje.sciezka }, CZAS_ROZMIARU_KATALOGU_MS);
  if (wl !== moje || moje.ogolne !== og) return;
  og.rozmiar = w.ok ? { trwa: false, wynik: w.dane, blad: null } : { trwa: false, wynik: null, blad: w.blad || "Nie udało się policzyć rozmiaru." };
  rysujWlasciwosci();
}

async function policzSume() {
  const moje = wl;
  const og = moje.ogolne;
  if (og.suma && og.suma.trwa) return;
  og.suma = { trwa: true, wynik: null, blad: null };
  rysujWlasciwosci();
  const w = await zapytaniePlikow("/api/pliki/wlasciwosci/suma", { serwer: moje.serwer, sciezka: moje.sciezka }, CZAS_SUMY_PLIKU_MS);
  if (wl !== moje || moje.ogolne !== og) return;
  og.suma = w.ok ? { trwa: false, wynik: w.dane, blad: null } : { trwa: false, wynik: null, blad: w.blad || "Nie udało się policzyć sumy." };
  rysujWlasciwosci();
}

function wierszLiczenia(stan, poczatek, ponowienie, opisLiczenia, wynikWidok) {
  if (!stan) return poczatek;
  if (stan.trwa) return h("span", { klasa: "ladowanie", rola: "status" }, h("span", { klasa: "ladowanie-kolko" }), opisLiczenia);
  if (stan.blad) return h("span", { klasa: "wlasciwosci-w-wierszu" }, h("span", { klasa: "wlasciwosci-blad" }, stan.blad), ponowienie);
  return wynikWidok(stan.wynik);
}

function wierszRozmiaruKatalogu(d, og) {
  return wierszLiczenia(og.rozmiar, h("span", { klasa: "wlasciwosci-w-wierszu" }, h("span", { klasa: "przyciszone wlasciwosci-przyciszone" }, "Nie policzono"), przyciskMalyWl("Policz rozmiar", policzRozmiar, "wl|policz-rozmiar")),
    przyciskMalyWl("Spróbuj ponownie", policzRozmiar, "wl|policz-rozmiar"), "Liczę rozmiar…", (r) => {
    const przerwane = r.przerwane ? h("span", { klasa: "wlasciwosci-uwaga" }, ikona("uwaga"),
      "Wynik częściowy: liczenie przerwano po " + liczba(r.czas_s, 1) + " s (" + (POWODY_PRZERWANIA_LICZENIA[r.powod] || "limit") + "). Rozmiar jest co najmniej taki.") : null;
    return h("span", { klasa: "wlasciwosci-kolumna" },
      h("span", null, (r.przerwane ? "Co najmniej " : "") + bajty(r.rozmiar_b) + " (" + liczba(r.rozmiar_b, 0) + " B), na dysku " + bajty(r.na_dysku_b)),
      przerwane,
      r.pominiete_montowania ? h("span", { klasa: "przyciszone wlasciwosci-przyciszone" }, "Pominięto " + ilosc(r.pominiete_montowania, "katalog z innego systemu plików", "katalogi z innych systemów plików", "katalogów z innych systemów plików") + ".") : null,
      r.bledy ? h("span", { klasa: "przyciszone wlasciwosci-przyciszone" }, "Nie udało się odczytać " + ilosc(r.bledy, "wpisu", "wpisów", "wpisów") + "." ) : null,
      h("span", null, przyciskMalyWl("Policz ponownie", policzRozmiar, "wl|policz-rozmiar")));
  });
}

function opisZawartosciKatalogu(d, og) {
  const z = d.zawartosc;
  const r = og.rozmiar && og.rozmiar.wynik;
  const wiersze = [];
  if (z) {
    wiersze.push((z.obcieto ? "Co najmniej " : "") + ilosc(z.wpisy, "wpis", "wpisy", "wpisów") + " bezpośrednio: " + ilosc(z.pliki, "plik", "pliki", "plików") + ", " + ilosc(z.katalogi, "katalog", "katalogi", "katalogów")
      + (z.inne ? ", " + ilosc(z.inne, "inny wpis", "inne wpisy", "innych wpisów") : ""));
  } else {
    wiersze.push("Nie udało się odczytać zawartości.");
  }
  if (r) wiersze.push((r.przerwane ? "W całym drzewie co najmniej: " : "W całym drzewie: ") + ilosc(r.pliki, "plik", "pliki", "plików") + ", " + ilosc(r.katalogi, "katalog", "katalogi", "katalogów") + ", " + ilosc(r.dowiazania, "dowiązanie", "dowiązania", "dowiązań"));
  return h("span", { klasa: "wlasciwosci-kolumna" }, wiersze.map((t) => h("span", null, t)));
}

function wierszSumy(d, og) {
  if (d.typ !== "plik") return null;
  if (d.rozmiar_b > LIMIT_SUMY_PLIKU_B) return ["SHA-256", h("span", { klasa: "przyciszone wlasciwosci-przyciszone" }, "Plik jest za duży (limit " + bajty(LIMIT_SUMY_PLIKU_B) + ")")];
  return ["SHA-256", wierszLiczenia(og.suma, przyciskMalyWl("Policz sumę SHA-256", policzSume, "wl|policz-sume"), przyciskMalyWl("Spróbuj ponownie", policzSume, "wl|policz-sume"), "Liczę sumę…", (s) => h("span", { klasa: "wlasciwosci-kolumna" },
    h("span", { klasa: "wlasciwosci-w-wierszu" }, h("span", { klasa: "mono okno-mono wlasciwosci-suma" }, s.sha256), przyciskKopiowania("sha", s.sha256, "Kopiuj sumę SHA-256")),
    s.zmienil_sie ? h("span", { klasa: "wlasciwosci-uwaga" }, ikona("uwaga"), "Plik zmieniał się w trakcie liczenia, więc suma może nie odpowiadać jego obecnej treści.") : null))];
}

function opisSystemuPlikow(sp) {
  const czesci = [sp.typ, sp.zrodlo, "zamontowany w " + sp.punkt];
  if (Number.isFinite(sp.wolne_b) && Number.isFinite(sp.calkowity_b)) czesci.push("wolne " + bajty(sp.wolne_b) + " z " + bajty(sp.calkowity_b));
  return czesci.join(" · ");
}

export function faktyWl(wiersze) {
  return h("dl", { klasa: "okno-fakty wlasciwosci-fakty" }, wiersze.filter(Boolean).map(([etykieta, tresc, klasa]) => [h("dt", null, etykieta), h("dd", { klasa: klasa || null }, tresc)]));
}

function widokOgolne() {
  const og = wl.ogolne;
  if (og.blad) return bladWl(og.blad);
  if (!og.dane) return ladowanieWl("Odczytuję właściwości…");
  const d = og.dane;
  const plik = d.typ === "plik" || (d.typ === "dowiazanie" && d.cel_istnieje && !d.cel_katalog);
  const wiersze = [
    ["Nazwa", d.nazwa],
    ["Ścieżka", h("span", { klasa: "wlasciwosci-w-wierszu" }, h("span", { klasa: "mono okno-mono" }, d.sciezka), przyciskKopiowania("sciezka", d.sciezka, "Kopiuj ścieżkę"))],
    ["Typ", opisTypuWl(d)],
    d.typ === "dowiazanie" ? ["Cel dowiązania", h("span", { klasa: "wlasciwosci-kolumna" }, h("span", { klasa: "mono okno-mono" }, d.cel === null ? "nieczytelny" : d.cel),
      d.cel_istnieje && d.cel_sciezka !== d.cel ? h("span", { klasa: "przyciszone wlasciwosci-przyciszone mono okno-mono" }, d.cel_sciezka) : null)] : null,
    d.typ === "katalog" ? ["Rozmiar", wierszRozmiaruKatalogu(d, og)] : null,
    d.typ === "katalog" ? ["Zawartość", opisZawartosciKatalogu(d, og)] : null,
    d.typ === "plik" ? ["Rozmiar", bajty(d.rozmiar_b) + " (" + liczba(d.rozmiar_b, 0) + " B)"] : null,
    d.typ === "plik" ? ["Zajmuje na dysku", bajty(d.na_dysku_b)] : null,
    ["Zmieniono", dataPelna(d.zmieniono) || "—"],
    ["Ostatni dostęp", dataPelna(d.dostep) || "—"],
    ["Zmiana metadanych", dataPelna(d.zmieniono_wezel) || "—"],
    ["Właściciel", nazwaWlasciciela(d.wlasciciel, d.uid)],
    ["Grupa", nazwaWlasciciela(d.grupa, d.gid)],
    ["Prawa", h("span", { klasa: "mono okno-mono" }, d.prawa_tekst + " · " + d.prawa_oktalnie)],
    plik && d.mime ? ["Typ zawartości", d.mime + (d.rozpoznanie ? " · " + d.rozpoznanie : "") + (d.mime_z_nazwy && d.mime_z_nazwy !== d.mime ? " (rozszerzenie sugeruje " + d.mime_z_nazwy + ")" : "")] : null,
    wierszSumy(d, og),
    d.typ === "plik" && d.dowiazania_twarde > 1 ? ["Twarde dowiązania", "Ten plik ma " + ilosc(d.dowiazania_twarde, "nazwę", "nazwy", "nazw")] : null,
    ["Numer wpisu w systemie plików", h("span", { klasa: "mono okno-mono" }, String(d.wezel))],
    d.system_plikow ? ["System plików", opisSystemuPlikow(d.system_plikow)] : null,
  ];
  return [h("div", { klasa: "okno-tresc" },
    d.kosz ? komunikat("info", "To wpis z kosza, tylko do odczytu.") : null,
    d.kopia ? komunikat("info", "To wpis z kopii z " + etykietaKopii(d.kopia) + ", tylko do odczytu. Przywrócenie z kopii jest w zakładce Operacje.") : null,
    d.krytyczny && !d.kosz && !d.kopia ? komunikat("uwaga", KOMUNIKAT_WPISU_KRYTYCZNEGO) : null,
    faktyWl(wiersze)), stopkaWl()];
}

/* Operacje */
export function poleWl(klucz, etykieta, wartosc, zmiana, zatwierdz, wylaczone) {
  return h("label", { klasa: "uprawnienia-pole" }, h("span", null, etykieta),
    h("input", { type: "text", klasa: "pole-plikow uprawnienia-pole-plikow", klucz, wartosc, spellcheck: "false", autocapitalize: "off", autocomplete: "off", disabled: wylaczone ? true : null,
      oninput: (e) => zmiana(e.target.value), onkeydown: (e) => { if (e.key === "Enter") { e.preventDefault(); zatwierdz(); } } }));
}

function sekcjaWl(klucz, tytul, ...tresc) {
  return h("fieldset", { klasa: "uprawnienia-sekcja", klucz: "wl|sekcja|" + klucz }, h("legend", null, tytul), tresc);
}

function ustawSciezkeWl(moje, sciezka) {
  const i = sciezka.lastIndexOf("/");
  moje.katalog = i <= 0 ? "/" : sciezka.slice(0, i);
  moje.nazwa = sciezka.slice(i + 1);
  moje.nazwy = [moje.nazwa];
  moje.sciezka = sciezka;
  moje.ogolne = nowyStanOgolnych();
  moje.historia = nowyStanHistorii();
  const op = moje.op;
  Object.assign(op, { nowaNazwa: moje.nazwa, katalogCelu: moje.katalog, nazwaCelu: moje.nazwa, katalogZip: moje.katalog, nazwaZip: moje.nazwa + ".zip", usuwanie: null });
  ustawUprawnienia(null);
}

async function wykonajOperacjeWl(opis, sciezkaApi, cialo, limit) {
  const moje = wl;
  moje.praca = opis;
  moje.op.komunikat = null;
  rysujWlasciwosci();
  const w = await zapytaniePlikow(sciezkaApi, cialo, limit);
  moje.praca = null;
  return w;
}

function zakonczOperacjeWl(moje, w, tekstSukcesu, nowaSciezka, akcje) {
  if (w.ok) odswiezListe();
  if (wl !== moje) return;
  moje.op.konflikt = null;
  if (!w.ok) {
    moje.op.komunikat = { ok: false, tekst: w.blad || "Nie udało się wykonać operacji." };
  } else {
    if (nowaSciezka) ustawSciezkeWl(moje, nowaSciezka);
    moje.historia = nowyStanHistorii();
    moje.op.komunikat = { ok: true, tekst: tekstSukcesu, akcje: akcje || [] };
    if (nowaSciezka || moje.zakladka === "operacje") wczytajOgolne(true);
  }
  rysujWlasciwosci();
}

async function zmienNazweWl() {
  const moje = wl;
  const nowa = moje.op.nowaNazwa.trim();
  if (!nowa || nowa === moje.nazwa) {
    moje.op.komunikat = { ok: false, tekst: nowa ? "To jest obecna nazwa. Wpisz inną." : "Wpisz nową nazwę." };
    rysujWlasciwosci();
    return;
  }
  const w = await wykonajOperacjeWl("nazwa", "/api/pliki/nazwa", { serwer: moje.serwer, sciezka: moje.sciezka, nowa }, CZAS.limitAkcja);
  zakonczOperacjeWl(moje, w, "Zmieniono nazwę na " + nowa + ".", w.ok ? polaczSciezke(moje.katalog, nowa) : null);
}

function akcjaPokazWKatalogu(serwer, katalog) {
  return { tekst: "Pokaż w katalogu", adres: adresPlikow(serwer, katalog) };
}

async function przeniesLubKopiujWl(rodzaj, konflikt) {
  const moje = wl;
  const op = moje.op;
  // Przeniesienie wpisu krytycznego dla serwera wymaga kroku z opisem skutku i przyciskiem (bez blokady).
  if (rodzaj === "przenies" && !konflikt && !op.potwierdzenie && moje.ogolne.dane && moje.ogolne.dane.krytyczny) {
    op.potwierdzenie = true;
    op.komunikat = null;
    rysujWlasciwosci();
    return;
  }
  op.potwierdzenie = false;
  const cialo = { serwer: moje.serwer, sciezka: moje.sciezka, katalog: op.katalogCelu.trim(), nazwa: op.nazwaCelu.trim() || moje.nazwa };
  if (konflikt) cialo.konflikt = konflikt;
  const w = await wykonajOperacjeWl(rodzaj, "/api/pliki/" + rodzaj, cialo, CZAS_KOPIOWANIA_MS);
  if (w.ok && w.dane.status === "konflikt") {
    if (wl === moje) { op.konflikt = { rodzaj, cel: w.dane.cel, proponowana: w.dane.proponowana_nazwa, typ: w.dane.cel_typ }; rysujWlasciwosci(); }
    return;
  }
  if (!w.ok) { zakonczOperacjeWl(moje, w); return; }
  const cel = w.dane.cel;
  const ostrzezenie = w.dane.ostrzezenie ? " " + w.dane.ostrzezenie : "";
  const katalogCelu = cel.slice(0, Math.max(cel.lastIndexOf("/"), 1));
  if (rodzaj === "przenies") zakonczOperacjeWl(moje, w, "Przeniesiono do " + cel + "." + ostrzezenie, cel);
  else zakonczOperacjeWl(moje, w, "Skopiowano do " + cel + "." + ostrzezenie, null, [akcjaPokazWKatalogu(moje.serwer, katalogCelu)]);
}

async function spakujWl(konflikt) {
  const moje = wl;
  const op = moje.op;
  const cialo = { serwer: moje.serwer, sciezka: moje.sciezka, katalog: op.katalogZip.trim(), nazwa: op.nazwaZip.trim() };
  if (konflikt) cialo.konflikt = konflikt;
  const w = await wykonajOperacjeWl("zip", "/api/pliki/spakuj", cialo, CZAS_PAKOWANIA_MS);
  if (w.ok && w.dane.status === "konflikt") {
    if (wl === moje) { op.konflikt = { rodzaj: "spakuj", cel: w.dane.cel, proponowana: w.dane.proponowana_nazwa, typ: w.dane.cel_typ }; rysujWlasciwosci(); }
    return;
  }
  if (!w.ok) { zakonczOperacjeWl(moje, w); return; }
  const cel = w.dane.cel;
  zakonczOperacjeWl(moje, w, "Utworzono " + cel + " (" + bajty(w.dane.rozmiar_b) + ", " + ilosc(w.dane.wpisy, "wpis", "wpisy", "wpisów") + ").", null,
    [{ tekst: "Pobierz archiwum", dzialanie: () => pobierzPlik(moje.serwer, cel) }, akcjaPokazWKatalogu(moje.serwer, cel.slice(0, Math.max(cel.lastIndexOf("/"), 1)))]);
}

function rozwiazKonfliktWl(wariant) {
  const k = wl.op.konflikt;
  if (k.rodzaj === "spakuj") spakujWl(wariant);
  else przeniesLubKopiujWl(k.rodzaj, wariant);
}

async function usunWpisWl(trwale) {
  const moje = wl;
  const w = await wykonajOperacjeWl("usun", "/api/pliki/usun", { serwer: moje.serwer, sciezka: moje.sciezka, trwale: !!trwale }, CZAS.limitAkcja);
  if (w.ok) odswiezListe();
  if (wl !== moje) return;
  if (w.ok) {
    moje.usuniety = (w.dane.kosz === false ? "Usunięto na stałe: " : "Przeniesiono do kosza: ") + moje.nazwa + ".";
  } else if (w.kod === "bez-kosza") {
    moje.op.usuwanie = "trwale";
  } else {
    moje.op.komunikat = { ok: false, tekst: w.blad || "Nie udało się usunąć." };
    moje.op.usuwanie = null;
  }
  rysujWlasciwosci();
}

function sekcjaPrzywracaniaWl(d) {
  if (!d.kopia || (d.typ !== "plik" && d.typ !== "katalog" && d.typ !== "dowiazanie")) return null;
  const przywroc = () => {
    const { serwer, sciezka } = wl;
    oknoWlasciwosci.close();
    otworzPrzywracanie(serwer, sciezka, d.kopia);
  };
  return sekcjaWl("przywroc", "Przywróć z kopii",
    h("p", { klasa: "przyciszone wlasciwosci-przyciszone" }, "Kopiuje ten wpis z kopii z " + etykietaKopii(d.kopia) + " na serwer. Przed zmianą zobaczysz, dokąd trafi i co stanie się z obecną wersją. Obecna wersja nigdy nie jest nadpisywana: trafia do kosza serwera."),
    h("div", { klasa: "przycisk-rzad uprawnienia-rzad-przyciskow" }, przyciskMalyWl("Przywróć…", przywroc, "wl|przywroc", { obrys: false })));
}

function sekcjaNazwyWl(d, op, tylko) {
  if (tylko) return null;
  const zablokowane = !!wl.praca;
  return sekcjaWl("nazwa", "Zmień nazwę",
    poleWl("wl|nowa-nazwa", "Nowa nazwa", op.nowaNazwa, (v) => { op.nowaNazwa = v; }, zmienNazweWl, zablokowane),
    h("div", { klasa: "przycisk-rzad uprawnienia-rzad-przyciskow" }, przyciskMalyWl(wl.praca === "nazwa" ? "Zmieniam nazwę…" : "Zmień nazwę", zmienNazweWl, "wl|zmien-nazwe", { obrys: false })));
}

function sekcjaMiejscaWl(d, op, tylko) {
  if (tylko || (d.typ !== "plik" && d.typ !== "katalog" && d.typ !== "dowiazanie")) return null;
  const zajete = !!wl.praca;
  return sekcjaWl("miejsce", "Przenieś lub kopiuj",
    h("div", { klasa: "uprawnienia-dwa" },
      poleWl("wl|katalog-celu", "Katalog docelowy", op.katalogCelu, (v) => { op.katalogCelu = v; }, () => przeniesLubKopiujWl("kopiuj"), zajete),
      poleWl("wl|nazwa-celu", "Nazwa w katalogu docelowym", op.nazwaCelu, (v) => { op.nazwaCelu = v; }, () => przeniesLubKopiujWl("kopiuj"), zajete)),
    h("div", { klasa: "przycisk-rzad uprawnienia-rzad-przyciskow" },
      przyciskMalyWl(wl.praca === "przenies" ? "Przenoszę…" : "Przenieś", () => przeniesLubKopiujWl("przenies"), "wl|przenies", { obrys: false }),
      przyciskMalyWl(wl.praca === "kopiuj" ? "Kopiuję…" : "Kopiuj", () => przeniesLubKopiujWl("kopiuj"), "wl|kopiuj")),
    op.potwierdzenie ? h("div", { klasa: "wlasciwosci-konflikt", rola: "alert", klucz: "wl|potwierdzenie-przeniesienia" },
      komunikat("krytyczne", KOMUNIKAT_WPISU_KRYTYCZNEGO),
      h("div", { klasa: "przycisk-rzad uprawnienia-rzad-przyciskow" },
        przyciskMalyWl(wl.praca === "przenies" ? "Przenoszę…" : "Przenieś mimo ostrzeżenia", () => przeniesLubKopiujWl("przenies"), "wl|przenies-potwierdz", { obrys: false, niebezpieczny: true }),
        przyciskMalyWl("Anuluj", () => { op.potwierdzenie = false; rysujWlasciwosci(); }, "wl|przenies-anuluj"))) : null);
}

function sekcjaPobraniaWl(d) {
  if (d.typ !== "plik") return null;
  return sekcjaWl("pobierz", "Pobierz", h("div", { klasa: "przycisk-rzad uprawnienia-rzad-przyciskow" }, przyciskMalyWl("Pobierz plik", () => pobierzPlik(wl.serwer, wl.sciezka), "wl|pobierz")));
}

function sekcjaZipWl(d, op, tylko) {
  if (tylko || (d.typ !== "plik" && d.typ !== "katalog")) return null;
  return sekcjaWl("zip", "Spakuj do ZIP",
    h("div", { klasa: "uprawnienia-dwa" },
      poleWl("wl|nazwa-zip", "Nazwa archiwum", op.nazwaZip, (v) => { op.nazwaZip = v; }, () => spakujWl(null), !!wl.praca),
      poleWl("wl|katalog-zip", "Katalog docelowy", op.katalogZip, (v) => { op.katalogZip = v; }, () => spakujWl(null), !!wl.praca)),
    h("div", { klasa: "przycisk-rzad uprawnienia-rzad-przyciskow" }, przyciskMalyWl(wl.praca === "zip" ? "Pakuję…" : "Spakuj", () => spakujWl(null), "wl|spakuj", { obrys: false })));
}

const KOMUNIKAT_WPISU_KRYTYCZNEGO = "Ten wpis jest krytyczny dla serwera (katalog systemowy albo katalog usług Danaco): jego usunięcie, przeniesienie lub zmiana nazwy może uszkodzić system albo zatrzymać usługi, które z niego korzystają.";

function sekcjaUsunieciaWl(d, op, tylko) {
  if (tylko) return null;
  let tresc;
  if (op.usuwanie === "potwierdz" || op.usuwanie === "trwale") {
    const trwale = op.usuwanie === "trwale";
    tresc = [
      d.krytyczny ? komunikat("krytyczne", KOMUNIKAT_WPISU_KRYTYCZNEGO) : null,
      komunikat("uwaga", trwale ? "Ten wpis nie trafi do kosza na tym serwerze: usunięcie jest trwałe i nie da się go cofnąć." : "Wpis „" + wl.nazwa + "” zostanie przeniesiony do kosza."),
      h("div", { klasa: "przycisk-rzad uprawnienia-rzad-przyciskow" },
        przyciskMalyWl(wl.praca === "usun" ? "Usuwam…" : (trwale ? "Usuń trwale" : "Usuń do kosza"), () => usunWpisWl(trwale), "wl|usun-potwierdz", { obrys: false, niebezpieczny: true }),
        przyciskMalyWl("Anuluj", () => { op.usuwanie = null; rysujWlasciwosci(); }, "wl|usun-anuluj"))];
  } else {
    tresc = h("div", { klasa: "przycisk-rzad uprawnienia-rzad-przyciskow" }, przyciskMalyWl("Usuń do kosza", () => { op.usuwanie = "potwierdz"; op.komunikat = null; rysujWlasciwosci(); }, "wl|usun", { niebezpieczny: true }));
  }
  return sekcjaWl("usun", "Usuń", tresc);
}

const SEKCJE_OPERACJI_WL = [sekcjaPrzywracaniaWl, sekcjaNazwyWl, sekcjaMiejscaWl, sekcjaPobraniaWl, sekcjaZipWl, sekcjaUsunieciaWl];

function komunikatOperacjiWl(k) {
  return h("div", { klasa: "wlasciwosci-wynik", klucz: "wl|wynik" },
    h("p", { klasa: k.ok ? "okno-sukces" : "pole-blad", rola: k.ok ? "status" : "alert" }, ikona(k.ok ? "ok" : "krytyczne"), h("span", null, k.tekst)),
    k.ok && k.akcje && k.akcje.length ? h("div", { klasa: "przycisk-rzad uprawnienia-rzad-przyciskow" }, k.akcje.map((a) => a.adres
      ? h("a", { href: a.adres, klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => oknoWlasciwosci.close() }, a.tekst)
      : h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: a.dzialanie }, a.tekst))) : null);
}

function widokKonfliktuWl() {
  const k = wl.op.konflikt;
  const nazwaCelu = k.cel.slice(k.cel.lastIndexOf("/") + 1);
  return h("div", { klasa: "wlasciwosci-konflikt", rola: "alert", klucz: "wl|konflikt" },
    komunikat("uwaga", "W katalogu docelowym jest już " + (k.typ === "katalog" ? "katalog" : "wpis") + " „" + nazwaCelu + "”."),
    h("div", { klasa: "przycisk-rzad uprawnienia-rzad-przyciskow" },
      przyciskMalyWl("Zapisz jako „" + k.proponowana + "”", () => rozwiazKonfliktWl("nowa-nazwa"), "wl|konflikt-nowa", { obrys: false, klasa: "wlasciwosci-przycisk-nazwa" }),
      przyciskMalyWl("Zastąp — obecny trafi do kosza", () => rozwiazKonfliktWl("zamien"), "wl|konflikt-zamien", { niebezpieczny: true }),
      przyciskMalyWl("Anuluj", () => { wl.op.konflikt = null; rysujWlasciwosci(); }, "wl|konflikt-anuluj")));
}

function widokOperacji() {
  const og = wl.ogolne;
  if (og.blad) return bladWl(og.blad);
  if (!og.dane) return ladowanieWl("Odczytuję właściwości…");
  const d = og.dane;
  const op = wl.op;
  const tylko = czyTylkoOdczytWl();
  return [h("div", { klasa: "okno-tresc" },
    d.kosz ? komunikat("info", "To wpis z kosza, tylko do odczytu. Przywróć go, żeby zmieniać.") : null,
    d.kopia ? komunikat("info", "To wpis z kopii z " + etykietaKopii(d.kopia) + ", tylko do odczytu. Można go pobrać albo przywrócić na serwer.") : null,
    d.krytyczny && !d.kosz && !d.kopia ? komunikat("uwaga", KOMUNIKAT_WPISU_KRYTYCZNEGO) : null,
    op.komunikat ? komunikatOperacjiWl(op.komunikat) : null,
    op.konflikt ? widokKonfliktuWl() : null,
    SEKCJE_OPERACJI_WL.map((sekcja) => sekcja(d, op, tylko))), stopkaWl(true)];
}

/* Historia */
function szczegolyHistoriiWl(w) {
  const s = w.szczegoly || {};
  const wiersze = [];
  if (s.z && s.do) wiersze.push(["Z", s.z], ["Do", s.do]);
  else if (s.do) wiersze.push(["Do", s.do]);
  if (s.bylo && s.jest) wiersze.push(["Było", opisMigawki(s.bylo)], ["Jest", opisMigawki(s.jest)]);
  const tekst = [];
  if (s.zmieniono && Number.isFinite(s.zmieniono.pliki)) tekst.push("Zmieniono " + ilosc(s.zmieniono.pliki + s.zmieniono.katalogi, "wpis", "wpisy", "wpisów") + (s.bledow ? ", błędów: " + s.bledow : "") + ".");
  if (s.rekurencja) tekst.push("Wraz z zawartością.");
  if (w.akcja === "pliki-usun") tekst.push(s.trwale === true ? "Usunięto na stałe." : "Do kosza.");
  return [wiersze.length ? h("dl", { klasa: "wlasciwosci-wpis-pola" }, wiersze.map(([e, t]) => [h("dt", null, e), h("dd", { klasa: "mono okno-mono" }, t)])) : null,
    tekst.length ? h("p", { klasa: "przyciszone wlasciwosci-przyciszone" }, tekst.join(" ")) : null];
}

function stanWpisuHistoriiWl(w) {
  if (w.zdarzenie === "start") return { ikona: "uwaga", klasa: "wlasciwosci-stan-uwaga", tekst: "W toku lub przerwano" };
  if (w.wynik === "ok") return { ikona: "ok", klasa: "wlasciwosci-stan-ok", tekst: "Wykonano" };
  if (w.wynik === "czesciowo") return { ikona: "uwaga", klasa: "wlasciwosci-stan-uwaga", tekst: "Z błędami" };
  return { ikona: "krytyczne", klasa: "wlasciwosci-stan-blad", tekst: "Nie udało się" };
}

function widokHistorii() {
  const hs = wl.historia;
  if (hs.blad) return bladWl(hs.blad);
  if (!hs.wpisy) return ladowanieWl("Odczytuję historię…");
  if (!hs.wpisy.length) return [h("div", { klasa: "okno-tresc" }, pustyKomunikat("Brak zapisanych zmian tej ścieżki.", "info")), stopkaWl()];
  return [h("div", { klasa: "okno-tresc" }, h("ol", { klasa: "wlasciwosci-historia", "aria-label": "Zmiany tej ścieżki, od najnowszej" }, hs.wpisy.map((w, i) => {
    const stan = stanWpisuHistoriiWl(w);
    return h("li", { klasa: "wlasciwosci-wpis-historii", klucz: "wl|historia|" + i },
      h("div", { klasa: "wlasciwosci-wpis-gora" },
        h("strong", null, ETYKIETY_AKCJI_HISTORII[w.akcja] || w.akcja),
        h("span", { klasa: ["wlasciwosci-stan", stan.klasa] }, ikona(stan.ikona), stan.tekst),
        h("span", { klasa: "przyciszone wlasciwosci-przyciszone" }, dataPelna(w.czas) || "—")),
      szczegolyHistoriiWl(w),
      w.komunikat ? h("p", { klasa: "przyciszone wlasciwosci-przyciszone" }, w.komunikat) : null);
  }))), stopkaWl()];
}
