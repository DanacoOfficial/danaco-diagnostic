import { app } from "../../wspolne/stale.js";
import {
  dataGodzina,
  fCzasSek,
  fDataKrotka,
  fDzien,
  godzina,
  ilosc,
  liczba,
  pierwszaWielka,
  pobierz,
  procent,
  tablica,
  tekstLub,
  wiek,
  zKropka,
  zakres,
} from "../../wspolne/formatowanie.js";
import { h, ikona, s } from "../../wspolne/drzewo-dom.js";
import { dymek, pokazDymek, ukryjDymek } from "../dymek/dymek.js";
import { tabela } from "../tabela/tabela.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresObszaru, adresPulpitu, rozbierzAdres, segment } from "../../wspolne/trasy.js";
import { zapiszMiejscePozniej } from "../../wspolne/historia-przegladarki.js";
import { brakDanych, plakietka } from "../plakietka/plakietka.js";
import { miernik } from "../miernik/miernik.js";
import { tabelaStopniowa } from "../lista-stopniowa/lista-stopniowa.js";
import { blok } from "../blok/blok.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { powodBlokadyNapraw, przyciskAkcji } from "../przycisk/przycisk.js";
import { ladnyMaks } from "../wykres/wykres.js";
import { skroconyTekst } from "../historia-napraw/historia-napraw.js";
import { kontekstZarzadzania } from "../../wspolne/zarzadzanie.js";
import { witrynyLinkiKrokWizyty, witrynyLinkiWizyty } from "../witryny/witryny.js";
import { odswiezWidok, rysujWidok } from "../../wspolne/rysowanie-widoku.js";
import { KOMUNIKATY_BLEDOW, otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { wylogujLokalnie } from "../logowanie/logowanie.js";
import { zadanieJson } from "../../wspolne/komunikacja.js";

/* ---------- Odwiedziny: statystyki witryn i usług firmy oraz wyniki w Google ---------- */
const OKRESY_ODWIEDZIN = [["dzis", "Dziś"], ["wczoraj", "Wczoraj"], ["7", "7 dni"], ["30", "30 dni"], ["90", "90 dni"], ["wlasny", "Własny"]];

const GRUPY_ODWIEDZIN = [["witryny", "Witryny"], ["uslugi", "Usługi"], ["wszystkie", "Witryny i usługi"], ["testowe", "Testowe"], ["techniczne", "Techniczne"], ["zaparkowane", "Zaparkowane"]];

const KTO_ODWIEDZIN = [["ludzie", "Ludzie"], ["niepewni", "Niepewni"], ["uzytkownicy", "Zalogowani"], ["roboty", "Roboty"], ["proby", "Próby"], ["wszyscy", "Wszyscy"]];

const SEKCJE_HOSTOW = [["testowe", "Testowe"], ["techniczne", "Techniczne"], ["zaparkowane", "Zaparkowane"]];

const NAZWY_GRUP_HOSTOW = { witryny: "witryna", aliasy: "alias", uslugi: "usługa", testowe: "testowy", techniczne: "techniczny", zaparkowane: "zaparkowany" };

const PODWIDOKI_ODWIEDZIN = [["przeglad", "Przegląd"], ["wizyty", "Wizyty"], ["google", "Google"]];

const FILTR_PUSTY_ODWIEDZIN = { okres: "7", od: "", do: "", grupa: "witryny", witryna: "", kto: "ludzie", q: "", kraj: "", miasto: "", ip: "", zrodlo: "", sciezka: "", strona: "1", wlasciwosc: "" };

const POLA_FILTRU = {
  przeglad: ["okres", "od", "do", "grupa", "witryna"],
  wizyty: ["okres", "od", "do", "grupa", "witryna", "kto", "q", "kraj", "miasto", "ip", "zrodlo", "sciezka", "strona"],
  google: ["okres", "od", "do", "wlasciwosc"],
};

const WIERSZY_NA_STRONIE_WIZYT = 25;

const ODSWIEZANIE_ODWIEDZIN_MS = 60000;

const LIMIT_ODWIEDZIN_MS = 70000;

const WZOR_DATY = /^\d{4}-\d{2}-\d{2}$/;

let czasFiltruOdwiedzin = 0;

function otwarteOdwiedziny(klucz) {
  return !!(app.ui.odwOtwarte && app.ui.odwOtwarte[klucz]);
}

function ustawOtwarteOdwiedziny(klucz, wartosc) {
  if (!app.ui.odwOtwarte) app.ui.odwOtwarte = {};
  app.ui.odwOtwarte[klucz] = !!wartosc;
}

function filtrZAdresu(zapytanie) {
  const p = new URLSearchParams(zapytanie || "");
  const f = Object.assign({}, FILTR_PUSTY_ODWIEDZIN);
  for (const klucz of Object.keys(FILTR_PUSTY_ODWIEDZIN)) {
    const wartosc = (p.get(klucz) || "").trim().slice(0, 100);
    if (wartosc) f[klucz] = wartosc;
  }
  if (!OKRESY_ODWIEDZIN.some((o) => o[0] === f.okres)) f.okres = FILTR_PUSTY_ODWIEDZIN.okres;
  if (!GRUPY_ODWIEDZIN.some((g) => g[0] === f.grupa)) f.grupa = FILTR_PUSTY_ODWIEDZIN.grupa;
  if (!KTO_ODWIEDZIN.some((k) => k[0] === f.kto)) f.kto = FILTR_PUSTY_ODWIEDZIN.kto;
  if (!WZOR_DATY.test(f.od) || !WZOR_DATY.test(f.do)) { f.od = ""; f.do = ""; }
  if (!/^[1-9]\d{0,3}$/.test(f.strona)) f.strona = "1";
  return f;
}

export function adresOdwiedzin(podwidok, filtr, id) {
  const p = new URLSearchParams();
  for (const klucz of POLA_FILTRU[podwidok] || []) {
    const wartosc = filtr ? String(filtr[klucz] || "") : "";
    if (wartosc && wartosc !== FILTR_PUSTY_ODWIEDZIN[klucz]) p.set(klucz, wartosc);
  }
  if (podwidok !== "przeglad" && podwidok !== "wizyty" && podwidok !== "google") return "#/odwiedziny";
  const sciezka = "#/odwiedziny" + (podwidok === "przeglad" ? "" : "/" + podwidok) + (id ? "/" + segment(id) : "");
  const zapytanie = p.toString();
  return zapytanie ? sciezka + "?" + zapytanie : sciezka;
}

export function rozbierzOdwiedziny(cz, zapytanie, brak) {
  if (cz.length === 1) return { widok: "odwiedziny", podwidok: "przeglad", filtr: filtrZAdresu(zapytanie), klucz: "odwiedziny|przeglad" };
  if (cz.length === 2 && (cz[1] === "wizyty" || cz[1] === "google")) return { widok: "odwiedziny", podwidok: cz[1], filtr: filtrZAdresu(zapytanie), klucz: "odwiedziny|" + cz[1] };
  if (cz.length === 3 && cz[1] === "wizyty" && cz[2]) return { widok: "odwiedziny-wizyta", id: cz[2], filtr: filtrZAdresu(zapytanie), klucz: "odwiedziny-wizyta|" + cz[2] };
  return brak;
}

function zmienFiltrOdwiedzin(zmiana, zachowajStrone) {
  const t = app.trasa;
  if (!t || t.widok !== "odwiedziny") return;
  clearTimeout(czasFiltruOdwiedzin);
  const f = Object.assign({}, t.filtr, zmiana);
  if (!zachowajStrone && !("strona" in zmiana)) f.strona = "1";
  history.replaceState(history.state, "", adresOdwiedzin(t.podwidok, f));
  app.trasa = rozbierzAdres(location.hash);
  zapiszMiejscePozniej();
  rysujWidok({ nowaStrona: false });
}

function zmienFiltrOdwiedzinPozniej(zmiana) {
  const t = app.trasa;
  if (!t || t.widok !== "odwiedziny") return;
  Object.assign(t.filtr, zmiana);
  t.filtr.strona = "1";
  clearTimeout(czasFiltruOdwiedzin);
  czasFiltruOdwiedzin = setTimeout(() => zmienFiltrOdwiedzin({}), 450);
}

/* Pobieranie: zasób to jedno zestawienie dla jednego zestawu filtrów; stare dane zostają na ekranie, dopóki nie przyjdą nowe. */
function zasobOdwiedzin(nazwa, parametry, wymus) {
  const zapytanie = new URLSearchParams(Object.entries(parametry).filter(([, w]) => w !== "" && w !== null && w !== undefined)).toString();
  const klucz = nazwa + "?" + zapytanie;
  const mapa = app.odwiedziny.zasoby;
  let z = mapa.get(klucz);
  if (!z) {
    z = { klucz, nazwa, zapytanie, dane: null, poprzednie: nazwa === "wizyta" ? null : (app.odwiedziny.ostatnie[nazwa] || null), blad: null, kod: null, trwa: false, pobrano: 0 };
    mapa.set(klucz, z);
    if (mapa.size > 24) mapa.delete(mapa.keys().next().value);
  }
  const mozna = app.tryb === "na-zywo" && !!app.adres && !!app.sesja && !z.trwa;
  if (mozna && (wymus || Date.now() - z.pobrano > ODSWIEZANIE_ODWIEDZIN_MS)) pobierzZasobOdwiedzin(z);
  return z;
}

async function pobierzZasobOdwiedzin(z) {
  z.trwa = true;
  const r = await zadanieJson(app.adres, "/api/odwiedziny/" + z.nazwa + (z.zapytanie ? "?" + z.zapytanie : ""), { limit: LIMIT_ODWIEDZIN_MS });
  z.trwa = false;
  z.pobrano = Date.now();
  if (r.siec && r.dane && r.dane.ok === true) {
    z.dane = r.dane;
    app.odwiedziny.ostatnie[z.nazwa] = r.dane;
    z.blad = null;
    z.kod = null;
  } else if (r.siec && r.dane && r.dane.kod === "sesja-wygasla") {
    wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
    return;
  } else if (r.siec && r.dane && typeof r.dane.komunikat === "string") {
    z.blad = r.dane.komunikat;
    z.kod = r.dane.kod || null;
  } else {
    z.blad = r.przerwane ? "Usługa diagnostyki nie odpowiedziała na czas." : "Nie udało się pobrać statystyk odwiedzin.";
    z.kod = null;
  }
  if (app.trasa && String(app.trasa.widok).startsWith("odwiedziny")) odswiezWidok();
}

function odswiezZasob(z) {
  if (!z.trwa) pobierzZasobOdwiedzin(z);
  odswiezWidok();
}

function przyciskPonowieniaOdwiedzin(z) {
  return h("button", { type: "button", klasa: "przycisk tabela-przycisk formularz-zarzadzania-przycisk przycisk-obrys przycisk-maly", klucz: "odw|ponow", opis: OPISY.odwiedziny.ponow, onclick: () => odswiezZasob(z) }, "Spróbuj ponownie");
}

/* Dopóki nowe zestawienie się wczytuje, na ekranie zostaje poprzednie z tego samego widoku (bez migania pustym ekranem). */
function daneZasobu(z) {
  return z.dane || (z.trwa ? z.poprzednie : null);
}

function trescZasobu(z, budujTresc) {
  if (app.tryb !== "na-zywo") return [komunikat("info", "Statystyki odwiedzin są dostępne, gdy strona ma połączenie z usługą diagnostyki.")];
  const dane = daneZasobu(z);
  if (!dane && z.blad) return [komunikat("krytyczne", z.blad, przyciskPonowieniaOdwiedzin(z))];
  if (!dane) return [h("p", { klasa: "ladowanie", rola: "status", klucz: "odw|ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Wczytuję dane…")];
  return budujTresc(dane);
}

function witrynyOdwiedzin() {
  return zasobOdwiedzin("witryny", {});
}

/* Formatowanie */
function czasTrwaniaOdwiedzin(sekundy) {
  if (!Number.isFinite(sekundy)) return null;
  return wiek(Math.round(sekundy));
}

function procentOdwiedzin(czesc, calosc) {
  return calosc > 0 ? liczba((100 * czesc) / calosc, czesc / calosc < 0.1 ? 1 : 0) + "%" : "—";
}

function etykietaPunktu(p, krok) {
  if (krok === "godzina") return p.t.slice(11) + ":00";
  const t = Date.parse(p.t + "T12:00:00Z");
  return Number.isFinite(t) ? fDataKrotka.format(t) : p.t;
}

/* Sterowanie: widoki, okres, grupa, witryna i szukanie */
function pasekPodwidokow(t) {
  return h("nav", { klasa: "obszary-przelacznik-serwera", "aria-label": "Widoki odwiedzin", klucz: "odw|podwidoki" }, PODWIDOKI_ODWIEDZIN.map(([id, tekst]) => h("a", {
    klasa: "obszary-pigulka", href: adresOdwiedzin(id, t.filtr), "aria-current": t.podwidok === id ? "page" : null, klucz: "odw|podwidok|" + id, opis: OPISY.odwiedziny.podwidoki[id],
  }, tekst)));
}

function grupaPrzyciskowOdwiedzin(o) {
  return h("div", { klasa: "filtry-grupa-przyciskow", rola: "group", "aria-label": o.etykieta, klucz: "odw|grupa|" + o.id }, o.opcje.map(([wartosc, tekst]) => h("button", {
    type: "button", klucz: "odw|" + o.id + "|" + wartosc, "aria-pressed": o.biezaca === wartosc ? "true" : "false", opis: o.opisy[wartosc], onclick: () => o.zmien(wartosc),
  }, tekst)));
}

function poleOdwiedzin(o) {
  return h("div", { klasa: "pole odwiedziny-pole", klucz: "odw|pole|" + o.id },
    h("label", { for: "odw-" + o.id }, o.etykieta),
    h("input", {
      id: "odw-" + o.id, type: o.typ || "text", klucz: "odw|wejscie|" + o.id, wartosc: o.wartosc, autocomplete: "off", spellcheck: "false", opis: o.opis,
      oninput: o.typ === "date" ? null : (e) => zmienFiltrOdwiedzinPozniej({ [o.id]: e.target.value.trim() }),
      onchange: o.typ === "date" ? (e) => zmienFiltrOdwiedzin({ [o.id]: e.target.value }) : null,
    }));
}

function listaWyboruWitryny(t) {
  const zasob = witrynyOdwiedzin();
  const f = t.filtr;
  const grupy = { witryny: ["witryny"], uslugi: ["uslugi"], testowe: ["testowe"], techniczne: ["techniczne"], zaparkowane: ["zaparkowane"], wszystkie: ["witryny", "uslugi"] }[f.grupa] || ["witryny"];
  const wpisy = tablica(pobierz(daneZasobu(zasob), "witryny")).filter((w) => w && grupy.includes(w.grupa));
  const hosty = wpisy.map((w) => w.host);
  if (f.witryna && !hosty.includes(f.witryna)) hosty.push(f.witryna);
  const bezDziennika = new Set(wpisy.filter((w) => !w.ma_dane).map((w) => w.host));
  return h("div", { klasa: "pole odwiedziny-pole", klucz: "odw|pole|witryna" },
    h("label", { for: "odw-witryna" }, "Witryna"),
    h("select", {
      id: "odw-witryna", klucz: "odw|wybor|witryna", opis: OPISY.odwiedziny.witryna, onchange: (e) => zmienFiltrOdwiedzin({ witryna: e.target.value }),
    }, h("option", { value: "", selected: f.witryna === "" ? true : null }, "Wszystkie w grupie"),
    hosty.map((host) => h("option", { value: host, selected: f.witryna === host ? true : null }, bezDziennika.has(host) ? host + " — brak dziennika" : host))));
}

function witrynaBezDziennika(t) {
  const host = t.filtr.witryna;
  if (!host) return false;
  const wpis = tablica(pobierz(daneZasobu(witrynyOdwiedzin()), "witryny")).find((w) => w && w.host === host);
  return !!wpis && wpis.ma_dane === false;
}

function listaWyboruWlasciwosci(t) {
  const f = t.filtr;
  const zasob = zasobOdwiedzin("google", parametryFiltru(Object.assign({}, f, { wlasciwosc: "" }), POLA_FILTRU.google));
  const wlasciwosci = tablica(pobierz(daneZasobu(zasob), "wlasciwosci")).filter((w) => w && w.dostep).map((w) => w.wlasciwosc);
  if (f.wlasciwosc && !wlasciwosci.includes(f.wlasciwosc)) wlasciwosci.push(f.wlasciwosc);
  return h("div", { klasa: "pole odwiedziny-pole", klucz: "odw|pole|wlasciwosc" },
    h("label", { for: "odw-wlasciwosc" }, "Właściwość"),
    h("select", {
      id: "odw-wlasciwosc", klucz: "odw|wybor|wlasciwosc", opis: OPISY.odwiedziny.wlasciwosc, onchange: (e) => zmienFiltrOdwiedzin({ wlasciwosc: e.target.value }),
    }, h("option", { value: "", selected: f.wlasciwosc === "" ? true : null }, "Wszystkie"),
    wlasciwosci.map((nazwa) => h("option", { value: nazwa, selected: f.wlasciwosc === nazwa ? true : null }, nazwa))));
}

function sterowanieOdwiedzin(t) {
  const f = t.filtr;
  const okres = grupaPrzyciskowOdwiedzin({
    id: "okres", etykieta: "Okres", opcje: OKRESY_ODWIEDZIN, biezaca: f.okres, opisy: OPISY.odwiedziny.okres, zmien: (w) => zmienFiltrOdwiedzin({ okres: w, ...(w === "wlasny" && !f.od ? { od: fDzien.format(Date.now() - 6 * 86400000), do: fDzien.format(Date.now()) } : {}) }),
  });
  const dzis = fDzien.format(Date.now());
  const daty = f.okres === "wlasny"
    ? h("div", { klasa: "filtry odwiedziny-filtry", klucz: "odw|daty" },
      poleOdwiedzin({ id: "od", etykieta: "Od", typ: "date", wartosc: f.od, opis: OPISY.odwiedziny.od }),
      poleOdwiedzin({ id: "do", etykieta: "Do", typ: "date", wartosc: f.do || dzis, opis: OPISY.odwiedziny.do }))
    : null;
  const grupa = t.podwidok === "google" ? null : grupaPrzyciskowOdwiedzin({
    id: "grupa", etykieta: "Grupa witryn", opcje: GRUPY_ODWIEDZIN, biezaca: f.grupa, opisy: OPISY.odwiedziny.grupa, zmien: (w) => zmienFiltrOdwiedzin({ grupa: w, witryna: "" }),
  });
  const wizyty = t.podwidok === "wizyty";
  const kto = wizyty ? grupaPrzyciskowOdwiedzin({
    id: "kto", etykieta: "Kto", opcje: KTO_ODWIEDZIN, biezaca: f.kto, opisy: OPISY.odwiedziny.kto, zmien: (w) => zmienFiltrOdwiedzin({ kto: w }),
  }) : null;
  const szukaj = wizyty ? h("div", { klasa: "pole-szukaj-opakowanie", klucz: "odw|szukaj-opak" }, ikona("lupa"), h("input", {
    type: "search", klasa: "pole-szukaj", klucz: "odw|szukaj", placeholder: "Szukaj: adres, miasto, kraj, firma, źródło", "aria-label": "Szukaj wizyt", opis: OPISY.odwiedziny.szukaj,
    wartosc: f.q, autocomplete: "off", oninput: (e) => zmienFiltrOdwiedzinPozniej({ q: e.target.value.trim() }),
  })) : null;
  const dodatkowe = wizyty ? h("details", { klasa: "odwiedziny-filtry-dodatkowe", klucz: "odw|dodatkowe", open: f.kraj || f.miasto || f.ip || f.zrodlo || f.sciezka ? true : null },
    h("summary", { opis: OPISY.odwiedziny.wiecejFiltrow }, "Więcej filtrów"),
    h("div", { klasa: "filtry odwiedziny-filtry" },
      poleOdwiedzin({ id: "kraj", etykieta: "Kraj", wartosc: f.kraj, opis: OPISY.odwiedziny.kraj }),
      poleOdwiedzin({ id: "miasto", etykieta: "Miasto", wartosc: f.miasto, opis: OPISY.odwiedziny.miasto }),
      poleOdwiedzin({ id: "ip", etykieta: "Adres IP", wartosc: f.ip, opis: OPISY.odwiedziny.ip }),
      poleOdwiedzin({ id: "zrodlo", etykieta: "Źródło", wartosc: f.zrodlo, opis: OPISY.odwiedziny.zrodlo }),
      poleOdwiedzin({ id: "sciezka", etykieta: "Strona", wartosc: f.sciezka, opis: OPISY.odwiedziny.sciezka }))) : null;
  const reszta = h("div", { klasa: "odwiedziny-sterowanie-reszta", klucz: "odw|reszta" },
    h("div", { klasa: "filtry odwiedziny-filtry", klucz: "odw|filtry" }, okres, grupa, t.podwidok === "google" ? listaWyboruWlasciwosci(t) : listaWyboruWitryny(t), kto),
    daty, szukaj, dodatkowe);
  const waski = window.matchMedia && window.matchMedia("(max-width: 700px)").matches;
  const nazwaOkresu = (OKRESY_ODWIEDZIN.find((o) => o[0] === f.okres) || [null, ""])[1];
  const podsumowanie = [nazwaOkresu, t.podwidok === "google" ? null : (f.witryna || (GRUPY_ODWIEDZIN.find((g) => g[0] === f.grupa) || [null, ""])[1])].filter(Boolean).join(", ");
  return h("div", { klasa: "odwiedziny-sterowanie", klucz: "odw|sterowanie" },
    pasekPodwidokow(t),
    waski
      ? h("details", { klasa: "odwiedziny-filtry-zwijane", klucz: "odw|filtry-zwijane", open: otwarteOdwiedziny("filtry") ? true : null, ontoggle: (e) => ustawOtwarteOdwiedziny("filtry", e.target.open) },
        h("summary", { opis: OPISY.odwiedziny.filtry }, "Filtry" + (podsumowanie ? ": " + podsumowanie : "")), reszta)
      : reszta);
}

/* Eksport do pliku CSV: średniki i UTF-8 z BOM, żeby polski arkusz kalkulacyjny otworzył plik bez importu. */
const LIMIT_WIZYT_W_EKSPORCIE = 5100;

const WIZYT_NA_STRONE_EKSPORTU = 100;

function komorkaCsv(wartosc) {
  if (wartosc === null || wartosc === undefined) return "";
  let tekst = String(wartosc);
  if (typeof wartosc === "string" && /^[=+\-@\t\r]/.test(tekst)) tekst = "'" + tekst;
  return /[";\r\n]/.test(tekst) ? '"' + tekst.replace(/"/g, '""') + '"' : tekst;
}

function tekstCsv(wiersze) {
  return "\ufeff" + wiersze.map((w) => w.map(komorkaCsv).join(";")).join("\r\n") + "\r\n";
}

export function zapiszPlikCsv(nazwa, wiersze) {
  const adres = URL.createObjectURL(new Blob([tekstCsv(wiersze)], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = adres;
  a.download = nazwa;
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(adres), 10000);
}

export function przyciskCsv(o) {
  return h("button", {
    type: "button", klasa: "przycisk tabela-przycisk formularz-zarzadzania-przycisk przycisk-obrys przycisk-maly", klucz: o.klucz, disabled: o.wylaczony ? true : null, opis: o.opis, onclick: o.dziala,
  }, o.tekst || "Pobierz CSV");
}

function czasWizytyCsv(sekundy) {
  const t = sekundy * 1000;
  return fDzien.format(t) + " " + fCzasSek.format(t);
}

const NAGLOWEK_CSV_WIZYT = [
  "Początek", "Witryna", "Adres IP", "Kraj", "Miasto", "Firma", "Skąd", "Odsłony", "Błędy", "Czas trwania (s)", "Czas zmierzony w przeglądarce",
  "Strona wejścia", "Strona wyjścia", "Język", "Urządzenie", "System", "Przeglądarka", "Robot", "Rodzaj robota", "Serwer",
];

function wierszCsvWizyty(w) {
  return [
    czasWizytyCsv(w.poczatek), w.witryna, w.ip, w.kraj_nazwa, w.miasto_nazwa, w.firma, opisZrodlaWizyty(w), w.odslon, w.bledow, w.czas_s,
    w.czas_s === null ? "" : (w.czas_zmierzony ? "tak" : "nie"), w.wejscie, w.wyjscie, w.jezyk_nazwa || w.jezyk, w.urzadzenie, w.system, w.przegladarka,
    w.robot || "", w.rodzaj_robota || "", w.serwer,
  ];
}

async function eksportujWizyty(t) {
  const eksport = app.odwiedziny.eksport;
  if (eksport.trwa || !app.adres) return;
  Object.assign(eksport, { trwa: true, wynik: "", blad: "" });
  odswiezWidok();
  const wiersze = [NAGLOWEK_CSV_WIZYT];
  let razem = 0;
  let strona = 1;
  while (wiersze.length - 1 < Math.min(razem || 1, LIMIT_WIZYT_W_EKSPORCIE)) {
    const parametry = new URLSearchParams(Object.entries({ ...parametryFiltru(t.filtr, POLA_FILTRU.wizyty), strona: String(strona), na_stronie: String(WIZYT_NA_STRONE_EKSPORTU) }));
    const r = await zadanieJson(app.adres, "/api/odwiedziny/wizyty?" + parametry.toString(), { limit: LIMIT_ODWIEDZIN_MS });
    if (!(r.siec && r.dane && r.dane.ok === true)) {
      eksport.blad = "Nie udało się pobrać pełnej listy wizyt, więc plik nie powstał. Spróbuj jeszcze raz.";
      break;
    }
    razem = r.dane.razem;
    const porcja = tablica(r.dane.wizyty);
    if (!porcja.length) break;
    for (const w of porcja) wiersze.push(wierszCsvWizyty(w));
    strona += 1;
  }
  eksport.trwa = false;
  if (!eksport.blad) {
    zapiszPlikCsv("odwiedziny-wizyty-" + fDzien.format(Date.now()) + ".csv", wiersze);
    const pobrano = wiersze.length - 1;
    eksport.wynik = "Pobrano plik z wizytami. Wizyt w pliku: " + liczba(pobrano, 0) + (razem > pobrano ? " (z " + liczba(razem, 0) + ", najstarsze pominięto)" : "") + ".";
  }
  if (app.trasa && app.trasa.widok === "odwiedziny") odswiezWidok();
}

/* Tabele zestawień */
function tabelaZestawienia(o) {
  const lista = tablica(o.lista);
  const razem = lista.reduce((suma, p) => suma + (Number.isFinite(p[o.liczba || "wizyty"]) ? p[o.liczba || "wizyty"] : 0), 0);
  const liczbaPole = o.liczba || "wizyty";
  const kolumny = [
    { id: "nazwa", naglowek: o.naglowek, glowna: true, priorytet: 1, opisRef: "odwiedzinyKolumny." + o.opisNazwy },
    { id: "wartosc", naglowek: o.naglowekLiczby || "Odwiedziny", liczba: true, priorytet: 1, opisRef: "odwiedzinyKolumny." + (o.opisLiczby || "wizyty") },
    o.pokazOdslony === false ? null : { id: "odslony", naglowek: "Odsłony", liczba: true, priorytet: 2, opisRef: "odwiedzinyKolumny.odslony" },
    o.pokazUdzial === false ? null : { id: "udzial", naglowek: "Udział", liczba: true, priorytet: 3, opisRef: "odwiedzinyKolumny.udzial" },
  ].filter(Boolean);
  const wiersze = lista.map((p, i) => ({
    klucz: "w|" + i + "|" + p.klucz,
    komorki: {
      nazwa: o.mono ? h("span", { klasa: "mono tabela-mono odwiedziny-mono", opis: p.klucz }, p.nazwa || p.klucz) : (p.nazwa || p.klucz),
      wartosc: liczba(p[liczbaPole], 0),
      odslony: liczba(p.odslony, 0),
      udzial: h("span", { klasa: "odwiedziny-udzial" }, procentOdwiedzin(p[liczbaPole], razem), miernik({ wartosc: p[liczbaPole], maks: razem, poziom: "info", etykieta: "Udział " + procentOdwiedzin(p[liczbaPole], razem) })),
    },
  }));
  const csv = o.plik ? przyciskCsv({
    klucz: "odw|csv|" + o.id, opis: OPISY.odwiedziny.pobierzZestawienie, wylaczony: !lista.length,
    dziala: () => zapiszPlikCsv(o.plik + ".csv", [
      [o.naglowek, o.naglowekLiczby || "Odwiedziny", ...(o.pokazOdslony === false ? [] : ["Odsłony"])],
      ...lista.map((p) => [p.nazwa || p.klucz, p[liczbaPole], ...(o.pokazOdslony === false ? [] : [p.odslony])]),
    ]),
  }) : null;
  return blok({ klucz: "odw-" + o.id, tytul: o.tytul, klasaTytulu: "k-tytul-karty", opis: o.opisTytulu, akcja: csv },
    tabelaStopniowa({ id: "tabela-odw-" + o.id, rejestr: "odwiedziny", etykieta: o.tytul, kolumny, wiersze, start: 10, krok: 20, pusty: "Brak danych w tym okresie." }));
}

function dwieKolumny(klucz, a, b) {
  return h("div", { klasa: "dwie-kolumny", klucz: "odw|kolumny|" + klucz }, a, b);
}

/* Wykres słupkowy: odwiedziny i odsłony w czasie */
function wykresOdwiedzin(szereg, o) {
  const punkty = tablica(szereg.punkty);
  const n = punkty.length;
  const W = 600;
  const H = 150;
  const wartosci = punkty.map((p) => (o.wartosc ? o.wartosc(p) : 0));
  const dodatkowe = o.dodatkowa ? punkty.map((p) => o.dodatkowa(p)) : [];
  const poprzednie = o.poprzednia ? punkty.map((_, i) => o.poprzednia(i)) : [];
  const maks = ladnyMaks(Math.max(0, ...wartosci, ...dodatkowe, ...poprzednie.filter((v) => v !== null)) * 1.1, 4, 4);
  const szerokoscSlotu = n > 0 ? W / n : W;
  const y = (v) => H - 2 - (zakres(v / maks, 0, 1) * (H - 8));
  const slupki = punkty.map((_, i) => s("rect", {
    class: "wykres-slupek", x: (i * szerokoscSlotu + szerokoscSlotu * 0.15).toFixed(2), width: Math.max(1, szerokoscSlotu * 0.7).toFixed(2), y: y(wartosci[i]).toFixed(2), height: (H - 2 - y(wartosci[i])).toFixed(2),
  }));
  const linia = dodatkowe.length ? s("polyline", { class: "wykres-linia wykres-linia-2", points: dodatkowe.map((v, i) => ((i + 0.5) * szerokoscSlotu).toFixed(1) + "," + y(v).toFixed(1)).join(" ") }) : null;
  const punktyPoprzedniego = poprzednie.map((v, i) => (v === null ? null : ((i + 0.5) * szerokoscSlotu).toFixed(1) + "," + y(v).toFixed(1))).filter(Boolean);
  const liniaPoprzedniego = punktyPoprzedniego.length > 1 ? s("polyline", { class: "wykres-linia wykres-linia-3", points: punktyPoprzedniego.join(" ") }) : null;
  const znacznik = s("line", { class: "wykres-znacznik", x1: 0, x2: 0, y1: 0, y2: H, visibility: "hidden" });
  const opisPunktu = (i) => etykietaPunktu(punkty[i], szereg.krok) + ": " + o.opisPunktu(punkty[i], i);
  const pokaz = (svg, i, xPointer) => {
    const znak = svg.querySelector("line.wykres-znacznik");
    const x = ((i + 0.5) * szerokoscSlotu).toFixed(1);
    znak.setAttribute("x1", x);
    znak.setAttribute("x2", x);
    znak.setAttribute("visibility", "visible");
    pokazDymek(znak, opisPunktu(i), xPointer === undefined ? null : xPointer);
  };
  const suma = wartosci.reduce((a, b) => a + b, 0);
  const svg = s("svg", {
    viewBox: "0 0 " + W + " " + H, preserveAspectRatio: "none", rola: "group", tabindex: "0", "data-wykres": "", "data-klucz": o.klucz,
    "aria-label": o.tytul + ": razem " + suma + ". Strzałki przeglądają kolejne punkty.", "data-opis": o.opis,
  },
    [0, 0.5, 1].map((u) => s("line", { class: "wykres-siatka", x1: 0, x2: W, y1: (H - 2 - u * (H - 8)).toFixed(1), y2: (H - 2 - u * (H - 8)).toFixed(1) })),
    slupki, linia, liniaPoprzedniego, znacznik);
  svg.daneWykresu = { n, pokaz, ukryj: (el) => el.querySelector("line.wykres-znacznik").setAttribute("visibility", "hidden") };
  // Odświeżenie widoku przenosi te funkcje na wykres już obecny w dokumencie, więc działają na wykresie z zdarzenia, a nie z tej budowy.
  svg.onpointermove = (e) => {
    if (e.pointerType !== "mouse" || n < 1) return;
    const wykres = e.currentTarget;
    const r = wykres.getBoundingClientRect();
    const i = Math.min(n - 1, Math.max(0, Math.floor(((e.clientX - r.left) / r.width) * n)));
    dymek.zFokusa = false;
    clearTimeout(dymek.czasUkryj);
    pokaz(wykres, i, e.clientX);
    app.ui.wykresy.set(o.klucz, i);
  };
  svg.onpointerleave = (e) => {
    if (e.pointerType !== "mouse") return;
    e.currentTarget.daneWykresu.ukryj(e.currentTarget);
    ukryjDymek();
  };
  svg.onkeydown = (e) => {
    if (n < 1) return;
    const biezacy = app.ui.wykresy.has(o.klucz) ? app.ui.wykresy.get(o.klucz) : n;
    let nowy;
    if (e.key === "ArrowLeft") nowy = Math.max(0, Math.min(biezacy, n) - 1);
    else if (e.key === "ArrowRight") nowy = Math.min(n - 1, (biezacy >= n ? n - 1 : biezacy + 1));
    else if (e.key === "Home") nowy = 0;
    else if (e.key === "End") nowy = n - 1;
    else return;
    e.preventDefault();
    app.ui.wykresy.set(o.klucz, nowy);
    dymek.zFokusa = true;
    pokaz(e.currentTarget, nowy, null);
  };
  svg.onblur = (e) => {
    app.ui.wykresy.delete(o.klucz);
    e.currentTarget.daneWykresu.ukryj(e.currentTarget);
  };
  const probkaLinii = s("svg", { viewBox: "0 0 22 6", "aria-hidden": "true", focusable: "false" }, s("line", { class: "wykres-legenda-l2", x1: 0, x2: 22, y1: 3, y2: 3 }));
  const probkaPoprzedniego = s("svg", { viewBox: "0 0 22 6", "aria-hidden": "true", focusable: "false" }, s("line", { class: "wykres-legenda-l3", x1: 0, x2: 22, y1: 3, y2: 3 }));
  return h("figure", { klasa: "wykres wykres-szeroki", klucz: o.klucz + "|figura", "data-klucz": o.klucz + "|figura" },
    h("figcaption", { klasa: "wykres-tytul" }, h("span", { klasa: "k-etykieta" }, o.tytul), h("span", { klasa: "wykres-teraz", opis: o.opisSumy }, o.suma)),
    svg,
    h("div", { klasa: "wykres-os" }, h("span", null, n ? etykietaPunktu(punkty[0], szereg.krok) : "—"), h("span", null, n ? etykietaPunktu(punkty[n - 1], szereg.krok) : "—")),
    h("div", { klasa: "wykres-legenda" }, h("span", null, h("i", { klasa: "odwiedziny-probka-slupek" }), o.nazwaSlupkow), o.nazwaLinii ? h("span", null, probkaLinii, o.nazwaLinii) : null,
      liniaPoprzedniego ? h("span", null, probkaPoprzedniego, o.nazwaPoprzedniej || "Poprzedni okres") : null));
}

/* Przegląd */
function komunikatyZasobu(d) {
  const wynik = [];
  for (const b of tablica(d.serwery_bez_danych)) wynik.push(komunikat("uwaga", "Brak danych z serwera " + b.serwer + ": " + zKropka(String(b.powod || "serwer nie odpowiada"))));
  for (const p of tablica(d.powody)) wynik.push(komunikat("info", zKropka(String(p))));
  return wynik;
}

function stopkaGeolokalizacji() {
  return h("p", { klasa: "k-maly formularz-zarzadzania-k-maly odwiedziny-stopka", klucz: "odw|licencja" }, h("a", { href: "https://db-ip.com", target: "_blank", rel: "noopener noreferrer", opis: OPISY.odwiedziny.licencja }, "IP geolocation by DB-IP"));
}

function ostrzezenieHistorii(zasobWitryn) {
  const d = zasobWitryn.dane;
  if (d && d.historia_wczytana === false) return komunikat("info", "Trwa wczytywanie historii z dzienników. Liczby będą rosły, aż skończy.");
  return null;
}

function podzialRuchu(d) {
  const rodzaje = tablica(pobierz(d, "listy_roboty", "rodzaj_robota"));
  const ile = (...klucze) => rodzaje.filter((p) => klucze.includes(p.klucz)).reduce((suma, p) => suma + p.wizyty, 0);
  const grupy = [
    ["Ruch własny (adresy właściciela i serwery Danaco)", ile("ruch wewnętrzny")],
    ["Centra danych", ile("centrum danych")],
    ["Automaty z chmury z przeglądarką", ile("automat z chmury z przeglądarką", "możliwy człowiek przez VPN")],
    ["Prawdopodobne automaty (przeglądarka, która nie pobrała plików strony)", ile("prawdopodobny automat")],
  ];
  grupy.push(["Pozostałe roboty i programy", Math.max(0, d.roboty.wizyty - grupy.reduce((suma, g) => suma + g[1], 0))]);
  return grupy;
}

function opisLudzi(d) {
  const niepewni = d.niepewni ? " Niepewne wizyty (" + liczba(d.niepewni.wizyty, 0) + ") są osobno." : "";
  const zalogowani = d.uzytkownicy ? " Zalogowani w aplikacji (" + liczba(d.uzytkownicy.wizyty, 0) + ") też." : "";
  return OPISY.odwiedziny.statystyki.wizyty + niepewni + zalogowani + " Nie liczymy: " + podzialRuchu(d).map(([nazwa, n]) => nazwa.replace(/ \(.*\)$/, "").toLowerCase() + " " + liczba(n, 0)).join(", ") + ".";
}

function blokCoLiczymy(d) {
  return h("details", { klasa: "odwiedziny-co-liczymy", klucz: "odw|co-liczymy", open: otwarteOdwiedziny("coLiczymy") ? true : null, ontoggle: (e) => ustawOtwarteOdwiedziny("coLiczymy", e.target.open) },
    h("summary", { opis: OPISY.odwiedziny.coLiczymy }, "Co liczymy jako ludzi?"),
    h("p", { klasa: "k-maly formularz-zarzadzania-k-maly" }, "Ludzie: " + ilosc(d.ludzie.wizyty, "odwiedzina", "odwiedziny", "odwiedzin") + (d.niepewni ? ". Niepewne, osobno: " + ilosc(d.niepewni.wizyty, "wizyta", "wizyty", "wizyt") : "") + (d.uzytkownicy ? ". Zalogowani w aplikacji, osobno: " + ilosc(d.uzytkownicy.wizyty, "wizyta", "wizyty", "wizyt") : "") + ". Nie wliczamy:"),
    h("ul", { klasa: "k-maly formularz-zarzadzania-k-maly" }, podzialRuchu(d).map(([nazwa, n]) => h("li", null, nazwa + ": " + ilosc(n, "wizyta", "wizyty", "wizyt")))));
}

function kartaNajwazniejsze(d, t) {
  const lista = (wymiar) => tablica(pobierz(d, "listy", wymiar));
  const wpis = (p, jednostki) => (p ? p.nazwa + " · " + jednostki(p) : "brak danych");
  const odwiedzin = (p) => ilosc(p.wizyty, "odwiedzina", "odwiedziny", "odwiedzin");
  const zrodla = lista("zrodlo");
  const urzadzenia = lista("urzadzenie");
  const sumaUrzadzen = urzadzenia.reduce((suma, p) => suma + p.wizyty, 0);
  const telefony = urzadzenia.find((p) => p.klucz === "telefon");
  let fraza = "Google niedostępne";
  if (pobierz(daneZasobu(witrynyOdwiedzin()), "google", "dostepne") !== false) {
    const zg = zasobOdwiedzin("google", parametryFiltru(t.filtr, POLA_FILTRU.google));
    const dg = daneZasobu(zg);
    fraza = dg ? wpis(tablica(pobierz(dg, "listy", "zapytanie"))[0], (p) => ilosc(p.klikniecia, "kliknięcie", "kliknięcia", "kliknięć")) : (zg.blad ? "brak danych z Google" : "wczytuję…");
  }
  const fakty = [
    ["Najczęstsze źródło", wpis(zrodla[0], odwiedzin)],
    ["Najczęstsza kampania", wpis(lista("kampania")[0] || zrodla.find((p) => String(p.klucz).startsWith("kampania|")), odwiedzin).replace("brak danych", "brak kampanii")],
    ["Najczęstsze miasto", wpis(lista("miasto")[0], odwiedzin)],
    ["Najczęstszy kraj", wpis(lista("kraj")[0], odwiedzin)],
    ["Najczęściej oglądana strona", wpis(lista("strona")[0], (p) => ilosc(p.odslony, "odsłona", "odsłony", "odsłon"))],
    ["Najczęstsza fraza z Google", fraza],
    ["Odsetek telefonów", sumaUrzadzen ? procentOdwiedzin(telefony ? telefony.wizyty : 0, sumaUrzadzen) : "brak danych"],
  ];
  return h("section", { klasa: "odwiedziny-karta-wazne", klucz: "odw|karta", "aria-labelledby": "odw-karta-naglowek" },
    h("h2", { klasa: "k-tytul-karty", id: "odw-karta-naglowek", opis: OPISY.odwiedziny.karta }, "Najważniejsze w tym okresie"),
    h("dl", { klucz: "odw|karta|lista" }, fakty.map(([nazwa, wartosc]) => h("div", { klucz: "odw|karta|" + nazwa }, h("dt", null, nazwa), h("dd", null, wartosc)))),
    blokCoLiczymy(d));
}

function odnosnikHosta(w, t) {
  return h("a", { klasa: "tabela-nazwa-wiersza", href: adresOdwiedzin("przeglad", Object.assign({}, t.filtr, { witryna: w.host })), tabindex: "-1", opis: OPISY.odwiedziny.otworzWitryne }, w.host);
}

function liczbyHosta(w) {
  const wartosc = (x) => (w.ma_dane ? liczba(x, 0) : brakDanych());
  // Wiersz domeny, która ma tylko usługi, jest nagłówkiem: liczby usług są pod nim, a nie w jego własnych komórkach.
  if (w.bezWitryny) return { wizyty: "", goscie: "", odslony: "" };
  return { wizyty: wartosc(w.wizyty), goscie: wartosc(w.goscie), odslony: wartosc(w.odslony) };
}

function uslugiDomeny(klucz, uslugi, t) {
  if (!uslugi.length) return null;
  const pelny = "dom|" + klucz;
  return h("details", { klasa: "odwiedziny-uslugi-domeny", klucz: "odw|" + pelny, open: otwarteOdwiedziny(pelny) ? true : null, ontoggle: (e) => ustawOtwarteOdwiedziny(pelny, e.target.open) },
    h("summary", { opis: OPISY.odwiedziny.uslugiDomeny }, "Usługi: " + liczba(uslugi.length, 0)),
    h("ul", { klasa: "k-maly formularz-zarzadzania-k-maly" }, uslugi.map((u) => h("li", { klucz: "odw|usluga|" + u.host },
      odnosnikHosta(u, t), " · " + ilosc(u.wizyty, "odwiedzina", "odwiedziny", "odwiedzin") + ", goście " + liczba(u.goscie, 0) + ", " + ilosc(u.odslony, "odsłona", "odsłony", "odsłon")))));
}

function kolumnyHostow(nazwa) {
  return [
    { id: "nazwa", naglowek: nazwa, glowna: true, priorytet: 1, opisRef: "odwiedzinyKolumny.witryna" },
    { id: "wizyty", naglowek: "Odwiedziny", liczba: true, priorytet: 1, opisRef: "odwiedzinyKolumny.wizyty" },
    { id: "goscie", naglowek: "Goście", liczba: true, priorytet: 2, opisRef: "odwiedzinyKolumny.goscie" },
    { id: "odslony", naglowek: "Odsłony", liczba: true, priorytet: 2, opisRef: "odwiedzinyKolumny.odslony" },
  ];
}

function tabelaWitrynOdwiedzin(d, t, plik) {
  const hierarchia = tablica(d.hierarchia);
  const witryny = hierarchia.filter((w) => w.grupa === "witryny" && w.ma_dane);
  const uslugi = hierarchia.filter((w) => w.grupa === "uslugi" && w.ma_dane);
  const stronyGlowne = new Set(witryny.map((w) => w.host));
  // Usługi domeny, która nie ma własnej witryny w statystykach (np. danaco-core.pl), stoją pod wierszem samej domeny.
  const domenyUslug = new Map();
  for (const u of uslugi.filter((x) => !stronyGlowne.has(x.nadrzedna))) {
    const klucz = u.nadrzedna || u.host;
    if (!domenyUslug.has(klucz)) domenyUslug.set(klucz, { host: klucz, wizyty: 0, goscie: 0, odslony: 0, ma_dane: true, dolaczone: [], uslugi: [], bezWitryny: true });
    const wiersz = domenyUslug.get(klucz);
    for (const pole of ["wizyty", "goscie", "odslony"]) wiersz[pole] += u[pole];
    wiersz.uslugi.push(u);
  }
  const glowne = witryny.map((w) => ({ ...w, uslugi: uslugi.filter((u) => u.nadrzedna === w.host) })).concat([...domenyUslug.values()]);
  const wiersze = glowne.map((w) => ({
    klucz: w.host,
    komorki: {
      nazwa: h("span", null,
        w.bezWitryny ? h("span", { klasa: "tabela-nazwa-wiersza" }, w.host) : odnosnikHosta(w, t),
        w.bezWitryny ? h("span", { klasa: "tabela-pod-wartoscia", opis: OPISY.odwiedziny.uslugiDomeny }, "domena bez witryny, tylko usługi") : null,
        w.dolaczone.length ? h("span", { klasa: "tabela-pod-wartoscia", opis: OPISY.odwiedziny.witryny }, "razem z: " + w.dolaczone.join(", ")) : null,
        uslugiDomeny(w.host, w.uslugi, t)),
      ...liczbyHosta(w),
    },
  }));
  const bezDziennika = hierarchia.filter((w) => !w.ma_dane);
  const csv = przyciskCsv({
    klucz: "odw|csv|witryny", opis: OPISY.odwiedziny.pobierzZestawienie, wylaczony: !hierarchia.length,
    dziala: () => zapiszPlikCsv(plik + ".csv", [
      ["Host", "Grupa", "Domena nadrzędna", "Odwiedziny", "Goście", "Odsłony", "Niepewni", "Roboty", "Dziennik Caddy"],
      ...hierarchia.map((w) => [w.host, w.grupa, w.nadrzedna || "", w.ma_dane ? w.wizyty : "", w.ma_dane ? w.goscie : "", w.ma_dane ? w.odslony : "", w.ma_dane ? w.niepewni : "", w.ma_dane ? w.roboty : "", w.ma_dane ? "jest" : "brak"]),
    ]),
  });
  const sekcja = ([grupa, nazwa]) => {
    const hosty = hierarchia.filter((w) => w.grupa === grupa && w.ma_dane);
    const razem = hierarchia.filter((w) => w.grupa === grupa).length;
    const pelny = "sekcja|" + grupa;
    return h("details", { klasa: "odwiedziny-sekcja-hostow", klucz: "odw|" + pelny, open: otwarteOdwiedziny(pelny) ? true : null, ontoggle: (e) => ustawOtwarteOdwiedziny(pelny, e.target.open) },
      h("summary", { opis: OPISY.odwiedziny.sekcjaHostow }, nazwa + ": " + liczba(hosty.length, 0) + (razem > hosty.length ? " z dziennikiem, " + liczba(razem, 0) + " razem" : "")),
      tabelaStopniowa({
        id: "tabela-odw-hosty-" + grupa, rejestr: "odwiedziny", etykieta: nazwa, kolumny: kolumnyHostow("Host"), start: 10, krok: 20, pusty: "Żaden host tej grupy nie ma dziennika.",
        wiersze: hosty.map((w) => ({ klucz: w.host, komorki: { nazwa: odnosnikHosta(w, t), ...liczbyHosta(w) } })),
      }));
  };
  const zlozone = bezDziennika.length ? h("details", { klasa: "odwiedziny-sekcja-hostow", klucz: "odw|bez-dziennika", open: otwarteOdwiedziny("bez-dziennika") ? true : null, ontoggle: (e) => ustawOtwarteOdwiedziny("bez-dziennika", e.target.open) },
    h("summary", { opis: OPISY.odwiedziny.bezDziennika }, "Hosty bez dziennika: " + liczba(bezDziennika.length, 0)),
    h("ul", { klasa: "k-maly formularz-zarzadzania-k-maly", klucz: "odw|bez-dziennika|lista" }, bezDziennika.map((w) => h("li", { klucz: "odw|bez|" + w.host }, w.host + " (" + (NAZWY_GRUP_HOSTOW[w.grupa] || w.grupa) + ")")))) : null;
  return [
    blok({ klucz: "odw-witryny", tytul: "Witryny", klasaTytulu: "k-tytul-karty", opis: OPISY.odwiedziny.witryny, akcja: csv },
      tabelaStopniowa({ id: "tabela-odw-witryny", rejestr: "odwiedziny", etykieta: "Witryny", kolumny: kolumnyHostow("Witryna"), wiersze, start: 10, krok: 20, pusty: "Brak witryn z ruchem w tym okresie." })),
    blok({ klucz: "odw-hosty", tytul: "Pozostałe hosty", klasaTytulu: "k-tytul-karty", opis: OPISY.odwiedziny.sekcjaHostow }, SEKCJE_HOSTOW.map(sekcja), zlozone),
  ];
}

function uwagiOZmianieZrodla(d) {
  return tablica(d.zmiany_zrodla).map((z) => h("div", { klasa: "komunikat komunikat-info", klucz: "odw|zmiana-zrodla|" + z.witryna + "|" + z.od, opis: OPISY.odwiedziny.zmianaZrodla },
    ikona("info"), h("div", null, h("p", null, "Uwaga do porównania okresów (" + z.witryna + ", od " + fDataKrotka.format(Date.parse(z.od + "T12:00:00Z")) + "): " + z.opis))));
}

function blokTeraz(t) {
  const z = zasobOdwiedzin("teraz", parametryFiltru(t.filtr, ["grupa", "witryna"]));
  const d = daneZasobu(z);
  let tresc;
  let podtytul = null;
  if (!d) {
    tresc = z.blad ? komunikat("uwaga", zKropka(z.blad)) : h("p", { klasa: "ladowanie", rola: "status", klucz: "odw|teraz|ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Wczytuję dane…");
  } else {
    const wizyty = tablica(d.wizyty);
    podtytul = d.razem
      ? "W ostatnich " + d.okno_min + " minutach: wizyt " + liczba(d.razem, 0) + ", gości " + liczba(d.goscie, 0) + "."
      : "Nikogo na stronach w ostatnich " + d.okno_min + " minutach.";
    const wiersze = wizyty.map((w) => ({
      klucz: w.id,
      komorki: {
        czas: h("a", { klasa: "tabela-nazwa-wiersza", href: "#/odwiedziny/wizyty/" + segment(w.id), tabindex: "-1", opis: OPISY.odwiedziny.otworzWizyte }, godzina(new Date(w.koniec * 1000).toISOString(), true) || "—"),
        witryna: w.witryna,
        kto: komorkaKtoOdwiedzin(w),
        strona: h("span", { klasa: "mono tabela-mono odwiedziny-mono" }, w.wyjscie || "—"),
        urzadzenie: opisUrzadzeniaWizyty(w),
      },
    }));
    const kolumny = [
      { id: "czas", naglowek: "Ostatnio", glowna: true, priorytet: 1, opisRef: "odwiedzinyKolumny.ostatniaAktywnosc" },
      { id: "witryna", naglowek: "Witryna", priorytet: 2, opisRef: "odwiedzinyKolumny.witryna" },
      { id: "kto", naglowek: "Kto", priorytet: 1, opisRef: "odwiedzinyKolumny.kto" },
      { id: "strona", naglowek: "Strona", priorytet: 2, opisRef: "odwiedzinyKolumny.stronaTeraz" },
      { id: "urzadzenie", naglowek: "Urządzenie", priorytet: 3, opisRef: "odwiedzinyKolumny.urzadzenieWizyty" },
    ];
    tresc = wizyty.length ? tabela({ id: "tabela-odw-teraz", rejestr: "odwiedziny", etykieta: "Teraz na stronach", kolumny, wiersze }) : null;
  }
  return blok({ klucz: "odw-teraz", tytul: "Teraz na stronach", klasaTytulu: "k-tytul-karty", opis: OPISY.odwiedziny.teraz, podtytul }, tresc);
}

function trescPrzegladuOdwiedzin(d, t) {
  const l = d.ludzie;
  const r = d.roboty;
  const bez = l.wizyty === 0 && r.wizyty === 0;
  const nazwaOkresu = (OKRESY_ODWIEDZIN.find((o) => o[0] === t.filtr.okres) || [null, ""])[1].toLowerCase();
  const lista = (wymiar) => tablica(pobierz(d, "listy", wymiar));
  const listaRobotow = (wymiar) => tablica(pobierz(d, "listy_roboty", wymiar));
  const listaNiepewnych = (wymiar) => tablica(pobierz(d, "listy_niepewni", wymiar));
  const plik = (nazwa) => "odwiedziny-" + nazwa + "-" + d.od + "_" + d.do;
  const tz = (o) => tabelaZestawienia(Object.assign({}, o, { plik: plik(o.id) }));
  const poprzedni = d.poprzedni && tablica(pobierz(d, "poprzedni", "szereg", "punkty"));
  if (witrynaBezDziennika(t)) {
    return [...komunikatyZasobu(d), komunikat("info", "Brak dziennika dla tej witryny: Caddy nie zapisał dla niej żadnych żądań, więc nie ma z czego liczyć odwiedzin.")];
  }
  return [
    ...komunikatyZasobu(d),
    ...uwagiOZmianieZrodla(d),
    blokTeraz(t),
    bez ? pustyKomunikat("W tym okresie nie ma odwiedzin w wybranych witrynach.", "info") : null,
    blok({ klucz: "odw-wykres", tytul: "Odwiedziny w czasie", klasaTytulu: "k-tytul-karty" },
      wykresOdwiedzin(d.szereg, {
        klucz: "wykres|odwiedziny", tytul: "Odwiedziny" + (nazwaOkresu ? " · " + nazwaOkresu : ""), opis: OPISY.odwiedziny.wykres, wartosc: (p) => p.ludzie.wizyty, dodatkowa: (p) => p.ludzie.odslony,
        poprzednia: poprzedni ? (i) => (poprzedni[i] ? poprzedni[i].ludzie.wizyty : null) : null,
        opisPunktu: (p, i) => ilosc(p.ludzie.wizyty, "odwiedzina", "odwiedziny", "odwiedzin") + ", " + ilosc(p.ludzie.odslony, "odsłona", "odsłony", "odsłon") + (p.roboty.wizyty ? ", roboty: " + p.roboty.wizyty : "")
          + (poprzedni && poprzedni[i] ? ", poprzednio: " + poprzedni[i].ludzie.wizyty : "") + ".",
        suma: liczba(l.wizyty, 0) + " odwiedzin", opisSumy: OPISY.odwiedziny.wykresSuma, nazwaSlupkow: "Odwiedziny", nazwaLinii: "Odsłony", nazwaPoprzedniej: "Poprzedni okres (odwiedziny)",
      })),
    ...tabelaWitrynOdwiedzin(d, t, plik("witryny")),
    dwieKolumny("zrodla-strony",
      tz({ id: "zrodla", tytul: "Skąd przyszli", naglowek: "Źródło", opisNazwy: "zrodlo", lista: lista("zrodlo") }),
      tz({ id: "strony", tytul: "Najczęściej oglądane", naglowek: "Strona", opisNazwy: "strona", lista: lista("strona"), mono: true, liczba: "odslony", naglowekLiczby: "Odsłony", opisLiczby: "odslony", pokazOdslony: false })),
    tz({ id: "kampanie", tytul: "Kampanie", naglowek: "Kampania", opisNazwy: "kampania", lista: lista("kampania") }),
    dwieKolumny("kraje-miasta",
      tz({ id: "kraje", tytul: "Kraje", naglowek: "Kraj", opisNazwy: "kraj", lista: lista("kraj") }),
      tz({ id: "miasta", tytul: "Miasta", naglowek: "Miasto", opisNazwy: "miasto", lista: lista("miasto") })),
    dwieKolumny("firmy-urzadzenia",
      tz({ id: "firmy", tytul: "Firmy i dostawcy internetu", naglowek: "Firma", opisNazwy: "firma", lista: lista("firma") }),
      tz({ id: "urzadzenia", tytul: "Urządzenia", naglowek: "Urządzenie", opisNazwy: "urzadzenie", lista: lista("urzadzenie") })),
    dwieKolumny("systemy-przegladarki",
      tz({ id: "systemy", tytul: "Systemy", naglowek: "System", opisNazwy: "system", lista: lista("system") }),
      tz({ id: "przegladarki", tytul: "Przeglądarki", naglowek: "Przeglądarka", opisNazwy: "przegladarka", lista: lista("przegladarka") })),
    dwieKolumny("wejscia-wyjscia",
      tz({ id: "wejscia", tytul: "Strony wejścia", naglowek: "Strona", opisNazwy: "wejscie", lista: lista("wejscie"), mono: true }),
      tz({ id: "wyjscia", tytul: "Strony wyjścia", naglowek: "Strona", opisNazwy: "wyjscie", lista: lista("wyjscie"), mono: true })),
    dwieKolumny("bledy",
      tz({ id: "bledy", tytul: "Błędy", naglowek: "Kod", opisNazwy: "blad", lista: lista("blad_status"), liczba: "odslony", naglowekLiczby: "Razy", opisLiczby: "razy", pokazOdslony: false }),
      tz({ id: "nie-ma", tytul: "Nieistniejące strony (404)", naglowek: "Adres", opisNazwy: "adres404", lista: lista("blad404"), mono: true, liczba: "odslony", naglowekLiczby: "Razy", opisLiczby: "razy", pokazOdslony: false })),
    dwieKolumny("roboty",
      tz({ id: "roboty", tytul: "Roboty", naglowek: "Robot", opisNazwy: "robot", lista: listaRobotow("robot"), opisTytulu: OPISY.odwiedziny.roboty }),
      tz({ id: "rodzaje-robotow", tytul: "Rodzaje robotów", naglowek: "Rodzaj", opisNazwy: "rodzajRobota", lista: listaRobotow("rodzaj_robota") })),
    dwieKolumny("proby-robotow",
      tz({ id: "proby", tytul: "Próby błędnych adresów", naglowek: "Program", opisNazwy: "probyRobot", lista: listaRobotow("proby_robot"), liczba: "bledy", naglowekLiczby: "Żądania z błędem", opisLiczby: "probyLiczba", pokazOdslony: false, opisTytulu: OPISY.odwiedziny.kto.proby }),
      tz({ id: "bledy-robotow", tytul: "Błędy robotów", naglowek: "Kod", opisNazwy: "blad", lista: listaRobotow("blad_status"), liczba: "odslony", naglowekLiczby: "Razy", opisLiczby: "razy", pokazOdslony: false })),
    dwieKolumny("niepewni",
      tz({ id: "niepewni", tytul: "Wizyty niepewne", naglowek: "Powód", opisNazwy: "powodNiepewnosci", lista: listaNiepewnych("robot"), opisTytulu: OPISY.odwiedziny.niepewni }),
      tz({ id: "niepewni-kraje", tytul: "Kraje wizyt niepewnych", naglowek: "Kraj", opisNazwy: "kraj", lista: listaNiepewnych("kraj") })),
    tz({ id: "podejrzany", tytul: "Ruch do sprawdzenia", naglowek: "Kraj", opisNazwy: "podejrzany", lista: lista("podejrzany"), opisTytulu: OPISY.odwiedzinyKolumny.podejrzany }),
    tz({ id: "jezyki", tytul: "Języki przeglądarek", naglowek: "Język", opisNazwy: "jezyk", lista: lista("jezyk") }),
    stopkaGeolokalizacji(),
  ];
}

function zmianaOkresu(biezaca, poprzednia, punktyProcentowe) {
  if (!Number.isFinite(biezaca) || !Number.isFinite(poprzednia)) return null;
  const znak = (x) => (x > 0 ? "+" : "−");
  if (punktyProcentowe) {
    const roznica = Math.round(biezaca - poprzednia);
    return roznica === 0 ? "bez zmian" : znak(roznica) + Math.abs(roznica) + " p.p.";
  }
  if (poprzednia === 0) return biezaca === 0 ? null : "poprzednio brak odwiedzin";
  const procent = Math.round((100 * (biezaca - poprzednia)) / poprzednia);
  return procent === 0 ? "bez zmian" : znak(procent) + liczba(Math.abs(procent), 0) + "%";
}

function statystykiPrzegladu(d) {
  const l = d.ludzie;
  const sredni = l.czas_n ? l.czas_s / l.czas_n : null;
  const p = d.poprzedni && d.poprzedni.ludzie;
  const rob = d.poprzedni && d.poprzedni.roboty;
  const n = d.niepewni;
  const pn = d.poprzedni && d.poprzedni.niepewni;
  const sredniPoprzedni = p && p.czas_n ? p.czas_s / p.czas_n : null;
  const odrzucenia = (x) => (x && x.wizyty ? (100 * x.odbicia) / x.wizyty : null);
  return [
    { etykieta: "Odwiedziny", wartosc: liczba(l.wizyty, 0), kontekst: "bez robotów", zmiana: p ? zmianaOkresu(l.wizyty, p.wizyty) : null, opis: opisLudzi(d) },
    n ? { etykieta: "Niepewni", wartosc: liczba(n.wizyty, 0), kontekst: "osobno, poza odwiedzinami", zmiana: pn ? zmianaOkresu(n.wizyty, pn.wizyty) : null, opis: OPISY.odwiedziny.statystyki.niepewni } : null,
    { etykieta: "Unikalni goście", wartosc: liczba(l.goscie, 0), zmiana: p ? zmianaOkresu(l.goscie, p.goscie) : null, opis: OPISY.odwiedziny.statystyki.goscie },
    { etykieta: "Odsłony stron", wartosc: liczba(l.odslony, 0), zmiana: p ? zmianaOkresu(l.odslony, p.odslony) : null, opis: OPISY.odwiedziny.statystyki.odslony },
    { etykieta: "Średni czas", wartosc: czasTrwaniaOdwiedzin(sredni), slowna: true, zmiana: p ? zmianaOkresu(sredni, sredniPoprzedni) : null, opis: OPISY.odwiedziny.statystyki.czas },
    { etykieta: "Odsetek odrzuceń", wartosc: l.wizyty ? liczba((100 * l.odbicia) / l.wizyty, 0) : null, jednostka: "%", zmiana: p ? zmianaOkresu(odrzucenia(l), odrzucenia(p), true) : null, opis: OPISY.odwiedziny.statystyki.odrzucenia },
    { etykieta: "Roboty", wartosc: liczba(d.roboty.wizyty, 0), kontekst: "osobno", zmiana: rob ? zmianaOkresu(d.roboty.wizyty, rob.wizyty) : null, opis: OPISY.odwiedziny.statystyki.roboty },
  ].filter(Boolean);
}

/* Lista wizyt */
function komorkaKtoOdwiedzin(w) {
  const miejsce = [w.miasto_nazwa, w.kraj_nazwa].filter(Boolean).join(", ");
  return h("span", null, h("span", { klasa: "tabela-nazwa-wiersza mono tabela-mono odwiedziny-mono" }, w.ip), h("span", { klasa: "tabela-druga-linia" }, [miejsce, w.firma].filter(Boolean).join(" · ") || "Nieznane miejsce"));
}

function opisZrodlaWizyty(w) {
  if (!w.zrodlo_typ || w.zrodlo_typ === "bezpośrednio") return "Wejście bezpośrednie";
  return w.zrodlo ? w.zrodlo : w.zrodlo_typ;
}

function opisUrzadzeniaWizyty(w) {
  return [pierwszaWielka(w.urzadzenie), w.system, w.przegladarka].filter((x) => x && x !== "Inny" && x !== "Inna" && x !== "Robot").join(" · ") || "—";
}

function plakietkaRobotaWizyty(w) {
  if (!w.robot) return null;
  if (w.rodzaj_robota === "niepewny") return plakietka("neutralna", w.robot, OPISY.odwiedziny.niepewni);
  const poziom = w.robot_potwierdzony === false ? "krytyczne" : "neutralna";
  return plakietka(poziom, w.robot + (w.robot_potwierdzony === false ? " (niepotwierdzony)" : ""), w.robot_potwierdzony === false ? OPISY.odwiedziny.robotPodszywka : OPISY.odwiedziny.robot);
}

function trescWizyt(d, t) {
  const f = t.filtr;
  const strona = Number(f.strona) || 1;
  const razem = d.razem;
  const od = razem ? (strona - 1) * WIERSZY_NA_STRONIE_WIZYT + 1 : 0;
  const wiersze = tablica(d.wizyty).map((w) => ({
    klucz: w.id,
    komorki: {
      czas: h("a", { klasa: "tabela-nazwa-wiersza", href: "#/odwiedziny/wizyty/" + segment(w.id), tabindex: "-1", opis: OPISY.odwiedziny.otworzWizyte }, dataGodzina(new Date(w.poczatek * 1000).toISOString()) || "—"),
      witryna: w.witryna,
      kto: komorkaKtoOdwiedzin(w),
      zrodlo: opisZrodlaWizyty(w),
      odslony: h("span", null, liczba(w.odslon, 0), w.bledow ? h("span", { klasa: "tabela-pod-wartoscia" }, ilosc(w.bledow, "błąd", "błędy", "błędów")) : null),
      czas_trwania: w.czas_s === null ? brakDanych() : czasTrwaniaOdwiedzin(w.czas_s),
      urzadzenie: h("span", null, opisUrzadzeniaWizyty(w), plakietkaRobotaWizyty(w)),
    },
  }));
  const kolumny = [
    { id: "czas", naglowek: "Czas", glowna: true, priorytet: 1, opisRef: "odwiedzinyKolumny.czasWizyty" },
    { id: "witryna", naglowek: "Witryna", priorytet: 2, opisRef: "odwiedzinyKolumny.witryna" },
    { id: "kto", naglowek: "Kto", priorytet: 1, opisRef: "odwiedzinyKolumny.kto" },
    { id: "zrodlo", naglowek: "Skąd", priorytet: 3, opisRef: "odwiedzinyKolumny.zrodlo" },
    { id: "odslony", naglowek: "Odsłony", liczba: true, priorytet: 1, opisRef: "odwiedzinyKolumny.odslony" },
    { id: "czas_trwania", naglowek: "Czas trwania", liczba: true, priorytet: 3, opisRef: "odwiedzinyKolumny.czasTrwania" },
    { id: "urzadzenie", naglowek: "Urządzenie", priorytet: 2, opisRef: "odwiedzinyKolumny.urzadzenieWizyty" },
  ];
  const stron = Math.max(1, Math.ceil(razem / WIERSZY_NA_STRONIE_WIZYT));
  const przycisk = (tekst, docelowa, klucz) => h("button", {
    type: "button", klasa: "przycisk tabela-przycisk formularz-zarzadzania-przycisk przycisk-obrys przycisk-maly", klucz, disabled: docelowa < 1 || docelowa > stron ? true : null, opis: OPISY.odwiedziny.strona,
    onclick: () => { zmienFiltrOdwiedzin({ strona: String(docelowa) }, true); window.scrollTo(0, 0); },
  }, tekst);
  const eksport = app.odwiedziny.eksport;
  const przyciskEksportu = przyciskCsv({
    klucz: "odw|csv|wizyty", opis: OPISY.odwiedziny.pobierzWizyty, wylaczony: eksport.trwa || !razem, tekst: eksport.trwa ? "Przygotowuję plik…" : "Pobierz CSV",
    dziala: () => eksportujWizyty(t),
  });
  if (witrynaBezDziennika(t)) {
    return [...komunikatyZasobu(d), komunikat("info", "Brak dziennika dla tej witryny: Caddy nie zapisał dla niej żadnych żądań, więc nie ma wizyt do pokazania.")];
  }
  return [
    ...komunikatyZasobu(d),
    blok({ klucz: "odw-wizyty", tytul: "Lista wizyt", klasaTytulu: "k-tytul-karty", akcja: przyciskEksportu },
      eksport.blad ? komunikat("uwaga", eksport.blad) : null,
      eksport.wynik ? h("p", { klasa: "k-maly formularz-zarzadzania-k-maly", rola: "status", klucz: "odw|csv|wynik" }, eksport.wynik) : null,
      tabela({ id: "tabela-wizyty", rejestr: "odwiedziny", etykieta: "Wizyty", kolumny, wiersze, pusty: "Brak wizyt dla tych filtrów." }),
      razem ? h("div", { klasa: "lista-stopniowa-wiecej", klucz: "odw|stronicowanie" },
        h("p", { klasa: "lista-stopniowa-stan", "aria-live": "polite" }, "Wizyty " + od + "–" + (od + wiersze.length - 1) + " z " + razem),
        przycisk("Poprzednia", strona - 1, "odw|poprzednia"), przycisk("Następna", strona + 1, "odw|nastepna")) : null),
    stopkaGeolokalizacji(),
  ];
}

/* Karta wizyty */
export function widokWizytyOdwiedzin(t) {
  const naglowek = { tytul: "Wizyta", okruszki: [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: "Odwiedziny", adres: adresOdwiedzin("przeglad") }, { tekst: "Wizyty", adres: adresOdwiedzin("wizyty") }, { tekst: "Wizyta" }], kicker: "Odwiedziny", h1: "Wizyta" };
  naglowek.wroc = { adres: adresOdwiedzin("wizyty"), tekst: "Wszystkie wizyty", wstecz: true };
  const z = zasobOdwiedzin("wizyta", { id: t.id });
  if (z.dane && z.dane.wizyta) {
    const w = z.dane.wizyta;
    naglowek.h1 = [w.miasto_nazwa || "Wizyta", w.kraj_nazwa].filter(Boolean).join(", ");
    naglowek.tytul = "Wizyta · " + naglowek.h1;
    naglowek.plakietka = plakietkaRobotaWizyty(w);
  }
  naglowek.tresc = z.dane && z.dane.wizyta ? trescKartyWizyty(z.dane.wizyta) : (z.blad && z.kod === "nie-ma"
    ? [komunikat("info", "Szczegółów tej wizyty nie ma już w bazie: pełne dane wizyt są przechowywane przez 90 dni, potem zostają tylko zestawienia.")]
    : trescZasobu(z, () => []));
  return naglowek;
}

function blokBlokadyZWizyty(w) {
  const serwer = typeof w.serwer === "string" && w.serwer ? w.serwer : null;
  const adres = typeof w.ip === "string" && w.ip ? w.ip : null;
  let powod = null;
  if (!adres) powod = "Ta wizyta nie ma zapisanego adresu.";
  else if (!serwer) powod = "Nie wiadomo, na którym serwerze zapisano tę wizytę.";
  else powod = powodBlokadyNapraw(serwer);
  const komentarz = skroconyTekst(("Wizyta: " + tekstLub(w.witryna, "")).replace(/'/g, ""), 80);
  return blok({ klucz: "odw-blokada", tytul: "Blokada adresu", klasaTytulu: "k-tytul-karty" },
    h("p", { klasa: "k-maly formularz-zarzadzania-k-maly" }, "Zapora serwera " + tekstLub(serwer, "—") + " odrzuci cały ruch przychodzący z tego adresu. Przed blokadą zobaczysz skutki i wpiszesz adres."),
    h("div", { klasa: "formularz-zarzadzania-przyciski", klucz: "odw|blokada|przyciski" },
      przyciskAkcji({
        klucz: "odw|blokada|zablokuj", tekst: "Zablokuj adres", maly: false, wariant: "przycisk-obrys", dostepna: !powod, powodBlokady: powod,
        etykietaDostepna: "Zablokuj adres " + tekstLub(adres, "") + " w zaporze serwera " + tekstLub(serwer, ""), opis: powod ? "Niedostępne: " + powod : OPISY.zarzadzanie.przyciski.zablokujAdres,
        dziala: () => otworzOknoAkcji(kontekstZarzadzania("zablokuj-adres-w-zaporze", serwer, { adres, komentarz }, "Zapora", [["Serwer", serwer], ["Adres", adres]])),
      }),
      serwer ? linkStrzalka("Zapora serwera " + serwer, adresObszaru(serwer, "zapora"), "odw|blokada|zapora") : null));
}

function trescKartyWizyty(w) {
  const fakty = [
    ["Witryna", w.witryna], ["Początek", dataGodzina(new Date(w.poczatek * 1000).toISOString(), undefined)], ["Koniec", dataGodzina(new Date(w.koniec * 1000).toISOString())],
    ["Czas trwania", w.czas_s === null ? "Nieznany (jedna strona)" : czasTrwaniaOdwiedzin(w.czas_s)], ["Odsłony", liczba(w.odslon, 0)], ["Błędy", liczba(w.bledow, 0)],
    ["Adres IP", h("span", { klasa: "mono tabela-mono odwiedziny-mono" }, w.ip)], ["Kraj", w.kraj_nazwa || "Nieznany"], ["Miasto", w.miasto_nazwa || "Nieznane"], ["Firma", w.firma || "Nieznana"],
    ["Skąd", opisZrodlaWizyty(w)], ["Język", w.jezyk_nazwa || w.jezyk || "Nieznany"], ["Urządzenie", opisUrzadzeniaWizyty(w)], ["Serwer", w.serwer],
  ];
  const odslony = tablica(w.odslony);
  return [
    blok({ klucz: "odw-fakty", tytul: "Szczegóły", klasaTytulu: "k-tytul-karty" },
      h("dl", { klasa: "fakty-wiersze", klucz: "odw|fakty" }, fakty.map(([nazwa, wartosc]) => h("div", { klucz: "odw|fakt|" + nazwa }, h("dt", null, nazwa), h("dd", null, wartosc)))),
      witrynyLinkiWizyty(w)),
    blokBlokadyZWizyty(w),
    blok({ klucz: "odw-sciezka", tytul: "Co oglądał", klasaTytulu: "k-tytul-karty" },
      odslony.length ? h("ol", { klasa: "odwiedziny-sciezka-wizyty", klucz: "odw|sciezka" }, odslony.map((o, i) => h("li", { klucz: "odw|krok|" + i, klasa: o.blad ? "odwiedziny-z-bledem" : null },
        h("span", { klasa: "mono tabela-mono odwiedziny-mono odwiedziny-godzina-kroku" }, godzina(new Date(o.t * 1000).toISOString(), true) || "—"),
        witrynyLinkiKrokWizyty(w, o),
        o.blad ? plakietka("krytyczne", String(o.status), OPISY.odwiedziny.blad) : null)))
        : pustyKomunikat("Ta wizyta nie ma zapisanych stron.", "info"),
      w.ucieto ? h("p", { klasa: "k-maly formularz-zarzadzania-k-maly" }, "Pokazano początek wizyty: zapisujemy najwyżej 60 stron i 20 błędów z jednej wizyty.") : null),
    stopkaGeolokalizacji(),
  ];
}

/* Google */
function trescGoogle(d, t) {
  const stany = tablica(d.wlasciwosci).map((w) => h("li", { klucz: "odw|wlasciwosc|" + w.wlasciwosc, klasa: "odwiedziny-wlasciwosc-google" },
    h("span", { klasa: "mono tabela-mono odwiedziny-mono" }, w.wlasciwosc),
    w.dostep && !w.blad ? plakietka("ok", "Dane do " + (w.do ? fDataKrotka.format(Date.parse(w.do + "T12:00:00Z")) : "—"), OPISY.odwiedziny.googleStan)
      : plakietka("uwaga", w.dostep ? "Błąd pobierania" : "Brak dostępu", w.blad || OPISY.odwiedziny.googleBrakDostepu)));
  const razem = d.razem;
  const tabela = (id, tytul, naglowek, opisNazwy, lista, mono) => {
    const wiersze = tablica(lista).map((p, i) => ({
      klucz: "w|" + i + "|" + p.klucz,
      komorki: {
        nazwa: mono ? h("span", { klasa: "mono tabela-mono odwiedziny-mono" }, p.nazwa || p.klucz) : (p.nazwa || p.klucz),
        klikniecia: liczba(p.klikniecia, 0), wyswietlenia: liczba(p.wyswietlenia, 0), ctr: procent(p.ctr * 100, 1), pozycja: p.pozycja === null ? brakDanych() : liczba(p.pozycja, 1),
      },
    }));
    const kolumny = [
      { id: "nazwa", naglowek, glowna: true, priorytet: 1, opisRef: "odwiedzinyKolumny." + opisNazwy },
      { id: "klikniecia", naglowek: "Kliknięcia", liczba: true, priorytet: 1, opisRef: "odwiedzinyKolumny.klikniecia" },
      { id: "wyswietlenia", naglowek: "Wyświetlenia", liczba: true, priorytet: 2, opisRef: "odwiedzinyKolumny.wyswietlenia" },
      { id: "ctr", naglowek: "CTR", liczba: true, priorytet: 3, opisRef: "odwiedzinyKolumny.ctr" },
      { id: "pozycja", naglowek: "Pozycja", liczba: true, priorytet: 2, opisRef: "odwiedzinyKolumny.pozycja" },
    ];
    return blok({ klucz: "odw-" + id, tytul, klasaTytulu: "k-tytul-karty" }, tabelaStopniowa({ id: "tabela-google-" + id, rejestr: "odwiedziny", etykieta: tytul, kolumny, wiersze, start: 10, krok: 20, pusty: "Brak danych w tym okresie." }));
  };
  return [
    ...(d.blad ? [komunikat("uwaga", zKropka(String(d.blad)))] : []),
    razem === null ? komunikat("info", "Nie ma jeszcze danych z Google dla tego okresu. Dane pojawiają się z opóźnieniem 2–3 dni.") : null,
    razem ? blok({ klucz: "odw-google-wykres", tytul: "Kliknięcia w czasie", klasaTytulu: "k-tytul-karty" },
      wykresOdwiedzin({ krok: "dzien", punkty: tablica(d.szereg).map((p) => ({ t: p.dzien, ludzie: { wizyty: p.klikniecia, odslony: p.wyswietlenia }, roboty: { wizyty: 0, odslony: 0 } })) }, {
        klucz: "wykres|google", tytul: "Kliknięcia z Google", opis: OPISY.odwiedziny.googleWykres, wartosc: (p) => p.ludzie.wizyty,
        opisPunktu: (p) => ilosc(p.ludzie.wizyty, "kliknięcie", "kliknięcia", "kliknięć") + ", " + ilosc(p.ludzie.odslony, "wyświetlenie", "wyświetlenia", "wyświetleń") + ".",
        suma: liczba(razem.klikniecia, 0) + " kliknięć", opisSumy: OPISY.odwiedziny.googleWykresSuma, nazwaSlupkow: "Kliknięcia",
      })) : null,
    tabela("zapytania", "Wyszukiwane hasła", "Hasło", "haslo", pobierz(d, "listy", "zapytanie"), false),
    dwieKolumny("google-strony-kraje",
      tabela("strony", "Strony w Google", "Strona", "stronaGoogle", pobierz(d, "listy", "strona"), true),
      tabela("kraje", "Kraje", "Kraj", "kraj", pobierz(d, "listy", "kraj"), false)),
    tabela("urzadzenia", "Urządzenia", "Urządzenie", "urzadzenie", pobierz(d, "listy", "urzadzenie"), false),
    stany.length ? blok({ klucz: "odw-google-stan", tytul: "Właściwości w Search Console", klasaTytulu: "k-tytul-karty" }, h("ul", { klasa: "profil-lista-profilu", klucz: "odw|wlasciwosci" }, stany)) : null,
  ];
}

function statystykiGoogle(d) {
  const r = d.razem;
  if (!r) return [];
  return [
    { etykieta: "Kliknięcia", wartosc: liczba(r.klikniecia, 0), opis: OPISY.odwiedziny.google.klikniecia },
    { etykieta: "Wyświetlenia", wartosc: liczba(r.wyswietlenia, 0), opis: OPISY.odwiedziny.google.wyswietlenia },
    { etykieta: "CTR", wartosc: r.wyswietlenia ? liczba(r.ctr * 100, 1) : null, jednostka: "%", opis: OPISY.odwiedziny.google.ctr },
    { etykieta: "Średnia pozycja", wartosc: r.pozycja === null ? null : liczba(r.pozycja, 1), opis: OPISY.odwiedziny.google.pozycja },
  ];
}

/* Widok */
function parametryFiltru(f, pola) {
  const wynik = {};
  for (const pole of pola) if (f[pole]) wynik[pole] = f[pole];
  return wynik;
}

export function widokOdwiedziny(t) {
  const f = t.filtr;
  const nazwy = { przeglad: "Odwiedziny", wizyty: "Wizyty", google: "Google" };
  const naglowek = {
    tytul: nazwy[t.podwidok], kicker: "Statystyki", h1: nazwy[t.podwidok],
    okruszki: t.podwidok === "przeglad" ? [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: "Odwiedziny" }]
      : [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: "Odwiedziny", adres: adresOdwiedzin("przeglad", f) }, { tekst: nazwy[t.podwidok] }],
    akcjePasma: [sterowanieOdwiedzin(t)],
  };
  if (f.okres === "wlasny" && (!f.od || !f.do)) {
    naglowek.tresc = [pustyKomunikat("Wybierz datę początku i końca okresu.", "info")];
    return naglowek;
  }
  const witryny = witrynyOdwiedzin();
  if (t.podwidok === "przeglad") {
    const z = zasobOdwiedzin("przeglad", parametryFiltru(f, POLA_FILTRU.przeglad));
    naglowek.statystyki = daneZasobu(z) && !witrynaBezDziennika(t) ? statystykiPrzegladu(daneZasobu(z)) : [];
    const karta = daneZasobu(z) && !witrynaBezDziennika(t) && daneZasobu(z).ludzie.wizyty > 0 ? kartaNajwazniejsze(daneZasobu(z), t) : null;
    // Na telefonie liczby mają być na górze, więc karta stoi pod nimi; na szerokim ekranie jest nad liczbami.
    const wTelefonie = window.matchMedia && window.matchMedia("(max-width: 700px)").matches;
    naglowek.przedLiczbami = wTelefonie ? null : karta;
    naglowek.tresc = [ostrzezenieHistorii(witryny), wTelefonie ? karta : null, ...trescZasobu(z, (d) => trescPrzegladuOdwiedzin(d, t))];
  } else if (t.podwidok === "wizyty") {
    const z = zasobOdwiedzin("wizyty", { ...parametryFiltru(f, POLA_FILTRU.wizyty), na_stronie: String(WIERSZY_NA_STRONIE_WIZYT) });
    naglowek.tresc = [ostrzezenieHistorii(witryny), ...trescZasobu(z, (d) => trescWizyt(d, t))];
  } else {
    const z = zasobOdwiedzin("google", parametryFiltru(f, POLA_FILTRU.google));
    naglowek.statystyki = daneZasobu(z) ? statystykiGoogle(daneZasobu(z)) : [];
    const dostepne = pobierz(witryny, "dane", "google", "dostepne");
    naglowek.tresc = dostepne === false
      ? [komunikat("info", "Połączenie z Google Search Console nie jest ustawione na tym serwerze.")]
      : trescZasobu(z, (d) => trescGoogle(d, t));
  }
  return naglowek;
}
