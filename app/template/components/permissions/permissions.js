// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { ilosc, tablica } from "../../common/formatting.js";
import { h, ikona } from "../../common/dom-tree.js";
import { komunikat } from "../message/message.js";
import { dataTable } from "../data-table/data-table.js";
import { odswiezListe, zapytaniePlikow } from "../explorer/explorer.js";
import { nowyStanHistorii, nowyStanOgolnych, rysujWlasciwosci, wl, zamknijWlasciwosci } from "../properties/properties.js";

/* ---------- Uprawnienia plików i katalogów ---------- */
const CZAS_PODGLADU_UPRAWNIEN_MS = 140000;

const CZAS_ZMIANY_UPRAWNIEN_MS = 1200000;

const KLASY_PRAW = [["w", "Właściciel"], ["g", "Grupa"], ["i", "Pozostali"]];

const BITY_PRAW = [[4, "Odczyt"], [2, "Zapis"], [1, "Wykonanie"]];

const OPCJE_BITU_GRUPY = [["", "Bez zmian"], ["wlacz", "Włącz"], ["wylacz", "Wyłącz"]];

const POKAZANE_NAZWY_UPRAWNIEN = 6;

export let upr = null;

export function ustawUprawnienia(stan) {
  upr = stan;
}

function oktalnie(b) { return "" + b.w + b.g + b.i; }

function zOktalnego(t) { return /^[0-7]{3}$/.test(t) ? { w: +t[0], g: +t[1], i: +t[2] } : null; }

function bityRowne(a, b) { return a.w === b.w && a.g === b.g && a.i === b.i; }

export function bityWpisu(w) { return { w: w.prawa.wlasciciel, g: w.prawa.grupa, i: w.prawa.inni }; }

export function nowyStanUprawnien(serwer, katalog, sciezki) {
  return {
    serwer, katalog, sciezki, krok: "edycja", laduje: true, blad: null, wpisy: [], odmowy: [], konta: [], grupy: [], kontaPozostale: [], grupyPozostale: [],
    wlasciciel: "", grupa: "", zmienPrawa: false, prawa: { w: 6, g: 4, i: 4 }, setgid: "", rekurencja: false,
    zmienPliki: false, prawaPlikow: { w: 6, g: 4, i: 4 }, zmienKatalogi: false, prawaKatalogow: { w: 7, g: 5, i: 5 }, setgidKatalogow: "",
    acl: [], nowyAcl: [{ rodzaj: "konto", nazwa: "", prawa: 4 }, { rodzaj: "konto", nazwa: "", prawa: 4 }],
    podglad: null, wynik: null, zajete: false,
  };
}

export function jedenWpisUpr(u) { return u.wpisy.length === 1; }

function jestKatalog(u) { return u.wpisy.some((w) => w.typ === "katalog"); }

function czyZmianaPrawUpr(u) { return jedenWpisUpr(u) ? !bityRowne(u.prawa, bityWpisu(u.wpisy[0])) : u.zmienPrawa; }

function parametryUprawnien(u, wpis) {
  const jeden = jedenWpisUpr(u);
  const p = { serwer: u.serwer, sciezka: wpis.sciezka };
  if (u.wlasciciel && (!jeden || u.wlasciciel !== wpis.wlasciciel)) p.wlasciciel = u.wlasciciel;
  if (u.grupa && (!jeden || u.grupa !== wpis.grupa)) p.grupa = u.grupa;
  if (czyZmianaPrawUpr(u)) p.prawa = oktalnie(u.prawa);
  const katalog = wpis.typ === "katalog";
  if (katalog && u.setgid) p.setgid = u.setgid === "wlacz";
  if (katalog && u.rekurencja) {
    const zawartosc = {};
    if (u.zmienPliki) zawartosc.prawa_plikow = oktalnie(u.prawaPlikow);
    if (u.zmienKatalogi) zawartosc.prawa_katalogow = oktalnie(u.prawaKatalogow);
    if (u.setgidKatalogow) zawartosc.setgid_katalogow = u.setgidKatalogow === "wlacz";
    p.rekurencja = true;
    if (Object.keys(zawartosc).length) p.zawartosc = zawartosc;
  }
  const operacje = u.acl.filter((o) => katalog || !o.domyslne);
  if (operacje.length) p.acl = operacje;
  return p;
}

function maZmianyUpr(u) {
  return u.wpisy.some((w) => { const p = parametryUprawnien(u, w); return ["wlasciciel", "grupa", "prawa", "setgid", "zawartosc", "acl"].some((k) => k in p); });
}

/* ACL: istniejące wpisy (tylko przy jednym wpisie) nałożone na zmiany oczekujące na zapis */
function istniejaceAcl(u, domyslne) {
  if (!jedenWpisUpr(u)) return [];
  const acl = u.wpisy[0].acl;
  return domyslne ? (acl.domyslne ? acl.domyslne.wpisy : []) : acl.wpisy;
}

function bezOperacjiAcl(u, rodzaj, nazwa, domyslne) {
  u.acl = u.acl.filter((o) => !(o.domyslne === domyslne && o.rodzaj === rodzaj && o.nazwa === nazwa));
}

function wierszeAcl(u, domyslne) {
  const wiersze = new Map();
  for (const e of istniejaceAcl(u, domyslne)) wiersze.set(e.rodzaj + "|" + e.nazwa, { rodzaj: e.rodzaj, nazwa: e.nazwa, prawa: e.prawa, istnieje: true, usuniety: false });
  for (const o of u.acl.filter((x) => x.domyslne === domyslne)) {
    const k = o.rodzaj + "|" + o.nazwa;
    const w = wiersze.get(k) || { rodzaj: o.rodzaj, nazwa: o.nazwa, prawa: 0, istnieje: false, usuniety: false };
    if (o.dzialanie === "usun") w.usuniety = true;
    else { w.prawa = o.prawa; w.usuniety = false; }
    wiersze.set(k, w);
  }
  return Array.from(wiersze.values());
}

function ustawWpisAcl(u, rodzaj, nazwa, prawa, domyslne) {
  bezOperacjiAcl(u, rodzaj, nazwa, domyslne);
  const istnieje = istniejaceAcl(u, domyslne).find((e) => e.rodzaj === rodzaj && e.nazwa === nazwa);
  if (!istnieje || istnieje.prawa !== prawa) u.acl.push({ dzialanie: "ustaw", rodzaj, nazwa, prawa, domyslne });
}

function usunWpisAcl(u, rodzaj, nazwa, domyslne) {
  bezOperacjiAcl(u, rodzaj, nazwa, domyslne);
  const istnieje = istniejaceAcl(u, domyslne).some((e) => e.rodzaj === rodzaj && e.nazwa === nazwa);
  if (istnieje || !jedenWpisUpr(u)) u.acl.push({ dzialanie: "usun", rodzaj, nazwa, domyslne });
}

async function policzUprawnienia() {
  const u = upr;
  u.zajete = true; u.blad = null;
  rysujWlasciwosci();
  const wyniki = [];
  for (const wpis of u.wpisy) {
    const w = await zapytaniePlikow("/api/pliki/uprawnienia/podglad", parametryUprawnien(u, wpis), CZAS_PODGLADU_UPRAWNIEN_MS);
    if (upr !== u) return;
    wyniki.push({ wpis, ok: w.ok, wynik: w.ok ? w.dane : null, token: w.ok ? w.dane.token_podgladu : null, blad: w.ok ? null : (w.blad || "Nie udało się policzyć zmian.") });
  }
  u.zajete = false;
  u.podglad = wyniki;
  u.krok = "podglad";
  rysujWlasciwosci();
}

async function zastosujUprawnienia() {
  const u = upr;
  u.zajete = true; u.blad = null;
  rysujWlasciwosci();
  const wyniki = [];
  for (const podglad of u.podglad) {
    if (!podglad.ok) { wyniki.push({ wpis: podglad.wpis, ok: false, wynik: null, blad: podglad.blad }); continue; }
    const p = { ...parametryUprawnien(u, podglad.wpis), token_podgladu: podglad.token };
    const w = await zapytaniePlikow("/api/pliki/uprawnienia/ustaw", p, CZAS_ZMIANY_UPRAWNIEN_MS);
    if (upr !== u) return;
    wyniki.push({ wpis: podglad.wpis, ok: w.ok, wynik: w.ok ? w.dane : null, blad: w.ok ? null : (w.blad || "Nie udało się zmienić uprawnień.") });
  }
  u.zajete = false;
  u.wynik = wyniki;
  u.krok = "wynik";
  if (wl) { wl.ogolne = nowyStanOgolnych(); wl.historia = nowyStanHistorii(); }
  rysujWlasciwosci();
  odswiezListe();
}

function dalejUprawnienia() {
  policzUprawnienia();
}

export function pytanieOZamknieciuUpr(u) {
  return h("div", { klasa: "permissions-pytanie", rola: "alert" },
    komunikat("uwaga", "Zmiana " + ilosc(u.wpisy.length, "wpisu", "wpisów", "wpisów") + " trwa. Zamknięcie okna jej nie przerwie, ale nie zobaczysz wyniku."),
    h("div", { klasa: "button-rzad permissions-rzad-przyciskow" },
      przyciskUpr("Zostań", () => { u.pytanieOZamkniecie = false; rysujWlasciwosci(); }, { obrys: true }),
      przyciskUpr("Zamknij mimo to", () => { u.zamykanieMimoPracy = true; zamknijWlasciwosci(); })));
}

function odmowyUpr(u) {
  return u.odmowy.map((o) => komunikat("uwaga", (o.sciezka ? o.sciezka + ": " : "") + o.odmowa.komunikat));
}

/* Ostrzeżenia o miejscu zmiany (system, klucze SSH, kosze, katalog usługi): nie blokują, zatwierdza się je dopiero w podglądzie. */
function ostrzezeniaWpisow(u) {
  const teksty = new Set(u.wpisy.flatMap((w) => tablica(w.ostrzezenia)));
  return Array.from(teksty, (t) => komunikat("uwaga", t));
}

export function stopkaUpr(...przyciski) {
  return h("div", { klasa: "window-stopka" }, przyciski);
}

export function przyciskUpr(tekst, dzialanie, o) {
  return h("button", { type: "button", klasa: ["button window-przycisk", o && o.obrys ? "button-obrys" : null, o && o.niebezpieczny ? "button-niebezpieczny" : null],
    klucz: "upr|przycisk|" + tekst, disabled: o && o.wylaczony ? true : null, onclick: dzialanie }, tekst);
}

function wyborUpr(klucz, etykieta, opcje, wartosc, zmiana, wylaczony) {
  return h("label", { klasa: "permissions-pole" }, h("span", null, etykieta),
    h("select", { klasa: "field-plikow trash-pole-plikow permissions-pole-plikow", klucz, disabled: wylaczony ? true : null, onchange: (e) => { zmiana(e.target.value); rysujWlasciwosci(); } },
      opcje.map(([wart, tekst]) => h("option", { value: wart, selected: wart === wartosc ? true : null }, tekst))));
}

/* Zalecane konta i grupy, a po nich pozostałe istniejące (systemowe): przypisanie ich nie jest blokowane, podgląd ostrzega o skutku. */
function opcjeKont(lista, pozostale, obecne, bezZmian) {
  const reszta = pozostale.filter((n) => !lista.includes(n));
  const nazwy = obecne && !lista.includes(obecne) && !reszta.includes(obecne) ? [obecne, ...lista] : lista;
  return [...(bezZmian ? [["", "Bez zmian"]] : []), ...nazwy.map((n) => [n, n === obecne && !lista.includes(n) ? n + " (obecne)" : n]), ...reszta.map((n) => [n, n + " (systemowe)"])];
}

function siatkaPraw(klucz, opis, bity, zmiana, wylaczona) {
  const ustaw = (b) => { zmiana(b); rysujWlasciwosci(); };
  return h("div", { klasa: "permissions-prawa" },
    h("table", { klasa: "permissions-siatka" },
      h("caption", { klasa: "tylko-czytnik" }, opis),
      h("thead", null, h("tr", null, h("th", { scope: "col" }, h("span", { klasa: "tylko-czytnik" }, "Dla")), BITY_PRAW.map(([, nazwa]) => h("th", { scope: "col" }, nazwa)))),
      h("tbody", null, KLASY_PRAW.map(([k, nazwaKlasy]) => h("tr", null, h("th", { scope: "row" }, nazwaKlasy),
        BITY_PRAW.map(([bit, nazwa]) => h("td", null, h("input", { type: "checkbox", klucz: klucz + "|" + k + bit, checked: bity[k] & bit ? true : null, disabled: wylaczona ? true : null,
          "aria-label": nazwaKlasy + ": " + nazwa.toLowerCase(), onchange: (e) => ustaw({ ...bity, [k]: e.target.checked ? bity[k] | bit : bity[k] & ~bit }) }))))))),
    h("label", { klasa: "permissions-pole permissions-oktalnie" }, h("span", null, "Zapis ósemkowy"),
      h("input", { type: "text", klasa: "field-plikow trash-pole-plikow permissions-pole-plikow", klucz: klucz + "|oktalnie", wartosc: oktalnie(bity), maxlength: 3, inputmode: "numeric", autocomplete: "off", spellcheck: "false",
        disabled: wylaczona ? true : null, onchange: (e) => { const b = zOktalnego(e.target.value.trim()); if (b) zmiana(b); rysujWlasciwosci(); } })));
}

function przelacznikUpr(klucz, tekst, wlaczony, zmiana) {
  return h("label", { klasa: "permissions-przelacznik" }, h("input", { type: "checkbox", klucz, checked: wlaczony ? true : null, onchange: (e) => { zmiana(e.target.checked); rysujWlasciwosci(); } }), h("span", null, tekst));
}

function opisObecnych(w) {
  const specjalne = [w.setuid ? "setuid" : null, w.setgid ? "setgid" : null, w.sticky ? "sticky" : null].filter(Boolean);
  return w.wlasciciel + ":" + w.grupa + " · " + w.oktalnie + (specjalne.length ? " · bity: " + specjalne.join(", ") : "") + (w.acl.wpisy.length ? " · ACL" : "");
}

export function opisMigawki(m) {
  return m.wlasciciel + ":" + m.grupa + " · " + m.prawa + (m.acl ? " · ACL: " + m.acl.join(", ") : "") + (m.acl_domyslne ? " · domyślne: " + m.acl_domyslne.join(", ") : "");
}

const OSTRZEZENIA_UPRAWNIEN = {
  "bity-specjalne-zdjete": (n) => "Zdejmę bity setuid i setgid z " + ilosc(n, "pliku", "plików", "plików") + ", bo dostaną zapis dla grupy lub pozostałych.",
  "root-wykonywalny-zapisywalny": (n) => "Właścicielem będzie root, a zapis dostaną inni: " + ilosc(n, "plik wykonywalny", "pliki wykonywalne", "plików wykonywalnych") + ".",
};

function ostrzezeniaUpr(uwagi) {
  return tablica(uwagi).filter((x) => OSTRZEZENIA_UPRAWNIEN[x.kod]).map((x) => komunikat("uwaga", OSTRZEZENIA_UPRAWNIEN[x.kod](x.liczba),
    x.przyklady && x.przyklady.length ? h("p", { klasa: "mono window-mono" }, "Np. " + x.przyklady.join(", ")) : null));
}

/* Wpisy ACL w `data-table` (bez sortowania i zaznaczania: window rysuje się samo przez `rysujWlasciwosci`). Kolumny praw to pola wyboru; działanie wiersza: „Usuń”, a dla wpisu do usunięcia lub nowego „Przywróć” / „Cofnij”. */
function tabelaAcl(u, wiersze, klucz, domyslne) {
  const nazwaWpisu = (w) => (w.rodzaj === "konto" ? "Konto " : "Grupa ") + w.nazwa;
  return h("div", { klasa: "permissions-tabela", klucz: klucz + "|tabela" }, dataTable({
    key: domyslne ? "upr-acl-domyslne" : "upr-acl", label: domyslne ? "Domyślne wpisy ACL" : "Wpisy ACL", rowLabel: (row) => "wpis ACL: " + nazwaWpisu(row.w),
    rows: wiersze.map((w) => ({ id: w.rodzaj + "|" + w.nazwa, w })),
    columns: [{ id: "dla", label: "Dla", priority: 1, main: true, render: (row) => h("span", { klasa: row.w.usuniety ? "permissions-usuniety" : null }, nazwaWpisu(row.w),
      row.w.usuniety ? h("span", { klasa: "przyciszone" }, " — do usunięcia") : (row.w.istnieje ? null : h("span", { klasa: "przyciszone" }, " — nowy"))) }]
      .concat(BITY_PRAW.map(([bit, nazwa]) => ({ id: "bit" + bit, label: nazwa, priority: 1, numeric: true, render: (row) => { const w = row.w; return h("input", {
        type: "checkbox", klucz: klucz + "|" + w.rodzaj + "|" + w.nazwa + "|" + bit, checked: w.prawa & bit ? true : null, disabled: w.usuniety ? true : null, "aria-label": nazwaWpisu(w) + ": " + nazwa.toLowerCase(),
        onchange: (e) => { ustawWpisAcl(u, w.rodzaj, w.nazwa, e.target.checked ? w.prawa | bit : w.prawa & ~bit, domyslne); rysujWlasciwosci(); } }); } }))),
    actions: (row) => {
      const w = row.w;
      return w.usuniety || !w.istnieje
        ? { main: { label: w.usuniety ? "Przywróć" : "Cofnij", attrs: { klucz: klucz + "|cofnij|" + w.rodzaj + "|" + w.nazwa }, onclick: () => { bezOperacjiAcl(u, w.rodzaj, w.nazwa, domyslne); rysujWlasciwosci(); } } }
        : { main: { label: "Usuń", danger: true, attrs: { klucz: klucz + "|usun|" + w.rodzaj + "|" + w.nazwa }, onclick: () => { usunWpisAcl(u, w.rodzaj, w.nazwa, domyslne); rysujWlasciwosci(); } } };
    },
  }));
}

function sekcjaAcl(u, domyslne) {
  const nowy = u.nowyAcl[domyslne ? 1 : 0];
  const wiersze = wierszeAcl(u, domyslne);
  const pozostale = nowy.rodzaj === "konto" ? u.kontaPozostale : u.grupyPozostale;
  const lista = (nowy.rodzaj === "konto" ? u.konta : u.grupy).concat(pozostale);
  if (!lista.includes(nowy.nazwa)) nowy.nazwa = lista[0] || "";
  const klucz = "upr|acl" + (domyslne ? "d" : "");
  const tabela = wiersze.length ? tabelaAcl(u, wiersze, klucz, domyslne) : h("p", { klasa: "przyciszone" }, "Brak wpisów.");
  const dodawanie = h("fieldset", { klasa: "permissions-dodawanie" },
    h("legend", null, domyslne ? "Dodaj wpis domyślny" : "Dodaj wpis"),
    wyborUpr(klucz + "|rodzaj", "Dla", [["konto", "Konta"], ["grupa", "Grupy"]], nowy.rodzaj, (v) => { nowy.rodzaj = v; nowy.nazwa = ""; }),
    wyborUpr(klucz + "|nazwa", nowy.rodzaj === "konto" ? "Konto" : "Grupa", lista.map((n) => [n, pozostale.includes(n) ? n + " (systemowe)" : n]), nowy.nazwa, (v) => { nowy.nazwa = v; }),
    h("div", { klasa: "permissions-bity" }, BITY_PRAW.map(([bit, nazwa]) => przelacznikUpr(klucz + "|nowy|" + bit, nazwa, nowy.prawa & bit, (zaznaczony) => { nowy.prawa = zaznaczony ? nowy.prawa | bit : nowy.prawa & ~bit; }))),
    h("div", { klasa: "button-rzad permissions-rzad-przyciskow" },
      h("button", { type: "button", klasa: "button window-przycisk button-maly", klucz: klucz + "|dodaj", disabled: nowy.nazwa ? null : true, onclick: () => { ustawWpisAcl(u, nowy.rodzaj, nowy.nazwa, nowy.prawa, domyslne); rysujWlasciwosci(); } }, "Dodaj wpis"),
      jedenWpisUpr(u) ? null : h("button", { type: "button", klasa: "button window-przycisk button-obrys button-maly", klucz: klucz + "|usun-wpis", disabled: nowy.nazwa ? null : true, onclick: () => { usunWpisAcl(u, nowy.rodzaj, nowy.nazwa, domyslne); rysujWlasciwosci(); } }, "Usuń wpis tego konta lub grupy")));
  return h("fieldset", { klasa: "permissions-sekcja" }, h("legend", null, domyslne ? "Domyślne prawa nowych wpisów w katalogu (ACL)" : "Dodatkowe prawa dla kont i grup (ACL)"), tabela, dodawanie);
}

function sekcjaZawartosci(u) {
  const bityPlikow = (b) => { u.prawaPlikow = b; };
  const bityKatalogow = (b) => { u.prawaKatalogow = b; };
  return h("div", { klasa: "permissions-zawartosc" },
    przelacznikUpr("upr|zmien-pliki", "Zmień prawa plików", u.zmienPliki, (z) => { u.zmienPliki = z; }),
    u.zmienPliki ? siatkaPraw("upr|pliki", "Prawa plików w zawartości", u.prawaPlikow, bityPlikow, false) : null,
    przelacznikUpr("upr|zmien-katalogi", "Zmień prawa katalogów", u.zmienKatalogi, (z) => { u.zmienKatalogi = z; }),
    u.zmienKatalogi ? siatkaPraw("upr|katalogi", "Prawa katalogów w zawartości", u.prawaKatalogow, bityKatalogow, false) : null,
    h("div", { klasa: "button-rzad permissions-rzad-przyciskow" }, h("button", { type: "button", klasa: "button window-przycisk button-obrys button-maly", klucz: "upr|typowe",
      onclick: () => { u.zmienPliki = true; u.zmienKatalogi = true; u.prawaPlikow = { w: 6, g: 4, i: 4 }; u.prawaKatalogow = { w: 7, g: 5, i: 5 }; rysujWlasciwosci(); } },
    "Pliki 644, katalogi 755 (wykonanie tylko w katalogach)")),
    wyborUpr("upr|setgid-katalogow", "Bit grupy w katalogach zawartości", OPCJE_BITU_GRUPY, u.setgidKatalogow, (v) => { u.setgidKatalogow = v; }));
}

export function widokEdycjiUpr(u) {
  if (u.laduje) return h("div", { klasa: "window-tresc" }, h("p", { klasa: "loading", rola: "status" }, h("span", { klasa: "loading-kolko" }), "Odczytuję uprawnienia…"));
  if (u.blad) return [h("div", { klasa: "window-tresc" }, komunikat("krytyczne", u.blad)), stopkaUpr(przyciskUpr("Zamknij", zamknijWlasciwosci, { obrys: true }))];
  if (!u.wpisy.length) return [h("div", { klasa: "window-tresc" }, odmowyUpr(u)), stopkaUpr(przyciskUpr("Zamknij", zamknijWlasciwosci, { obrys: true }))];
  const jeden = jedenWpisUpr(u);
  const katalogi = jestKatalog(u);
  const nazwy = u.wpisy.slice(0, POKAZANE_NAZWY_UPRAWNIEN).map((w) => w.nazwa).join(", ") + (u.wpisy.length > POKAZANE_NAZWY_UPRAWNIEN ? " i " + (u.wpisy.length - POKAZANE_NAZWY_UPRAWNIEN) + " innych" : "");
  const obsluguje = jeden ? u.wpisy[0].acl.obsluga : true;
  const tresc = h("div", { klasa: "window-tresc" },
    odmowyUpr(u),
    ostrzezeniaWpisow(u),
    jeden
      ? h("dl", { klasa: "window-fakty" }, h("dt", null, "Ścieżka"), h("dd", { klasa: "mono window-mono" }, u.wpisy[0].sciezka), h("dt", null, "Obecnie"), h("dd", null, opisObecnych(u.wpisy[0])))
      : h("p", null, h("strong", null, "Zaznaczone: "), nazwy),
    u.wpisy.some((w) => w.typ === "plik" && (w.setuid || w.setgid))
      ? komunikat("uwaga", "Wpis ma bit setuid lub setgid. Nadanie zapisu grupie lub pozostałym go zdejmie: " + u.wpisy.filter((w) => w.typ === "plik" && (w.setuid || w.setgid)).map((w) => w.nazwa).join(", ") + ".") : null,
    h("fieldset", { klasa: "permissions-sekcja" }, h("legend", null, "Właściciel i grupa"),
      h("div", { klasa: "permissions-dwa" },
        wyborUpr("upr|wlasciciel", "Właściciel", opcjeKont(u.konta, u.kontaPozostale, jeden ? u.wpisy[0].wlasciciel : "", !jeden), u.wlasciciel, (v) => { u.wlasciciel = v; }),
        wyborUpr("upr|grupa", "Grupa", opcjeKont(u.grupy, u.grupyPozostale, jeden ? u.wpisy[0].grupa : "", !jeden), u.grupa, (v) => { u.grupa = v; }))),
    h("fieldset", { klasa: "permissions-sekcja" }, h("legend", null, "Prawa dostępu"),
      jeden ? null : przelacznikUpr("upr|zmien-prawa", "Zmień prawa wybranych wpisów", u.zmienPrawa, (z) => { u.zmienPrawa = z; }),
      jeden || u.zmienPrawa ? siatkaPraw("upr|prawa", "Prawa dostępu", u.prawa, (b) => { u.prawa = b; }, false) : null,
      katalogi ? wyborUpr("upr|setgid", "Bit grupy (setgid) w katalogach", OPCJE_BITU_GRUPY.map(([v, t]) => [v, v === "" && jeden && u.wpisy[0].setgid ? "Bez zmian (włączony)" : t]), u.setgid, (v) => { u.setgid = v; }) : null),
    katalogi ? h("fieldset", { klasa: "permissions-sekcja" }, h("legend", null, "Zawartość katalogu"),
      przelacznikUpr("upr|rekurencja", "Także zawartość katalogu", u.rekurencja, (z) => { u.rekurencja = z; }),
      u.rekurencja ? sekcjaZawartosci(u) : null) : null,
    obsluguje ? [sekcjaAcl(u, false), katalogi ? sekcjaAcl(u, true) : null] : komunikat("info", "System plików tego wpisu nie obsługuje list ACL."));
  return [tresc, stopkaUpr(przyciskUpr("Anuluj", zamknijWlasciwosci, { obrys: true }),
    przyciskUpr(u.zajete ? "Chwileczkę…" : "Pokaż zmiany", dalejUprawnienia, { wylaczony: u.zajete || !maZmianyUpr(u) }))];
}

function sumaPodgladu(u, pole) {
  return u.podglad.reduce((s, x) => s + (x.wynik ? x.wynik[pole].pliki + x.wynik[pole].katalogi : 0), 0);
}

function opisPominietychUpr(p) {
  return [[p.dowiazania, "dowiązanie", "dowiązania", "dowiązań"], [p.twarde_dowiazania, "plik z twardym dowiązaniem", "pliki z twardym dowiązaniem", "plików z twardym dowiązaniem"],
    [p.inne_systemy, "wpis na innym systemie plików lub montowaniu", "wpisy na innym systemie plików lub montowaniu", "wpisów na innym systemie plików lub montowaniu"],
    [p.chronione, "wpis chroniony", "wpisy chronione", "wpisów chronionych"], [p.specjalne, "plik specjalny", "pliki specjalne", "plików specjalnych"],
    [p.zbyt_gleboko, "wpis zbyt głęboko", "wpisy zbyt głęboko", "wpisów zbyt głęboko"]]
    .filter(([n]) => n > 0).map(([n, a, b, c]) => ilosc(n, a, b, c)).join(", ");
}

export function widokPodgladuUpr(u) {
  const doZmiany = sumaPodgladu(u, "do_zmiany");
  const rekurencja = u.podglad.some((x) => x.wynik && x.wynik.rekurencja);
  const niepelny = u.podglad.some((x) => x.wynik && x.wynik.niepelny);
  const sprawne = u.podglad.filter((x) => x.ok).length;
  const ostrzezenia = u.podglad.some((x) => x.wynik && tablica(x.wynik.ostrzezenia).length > 0);
  const pytanie = rekurencja ? (doZmiany ? "Zmienisz " + ilosc(doZmiany, "wpis", "wpisy", "wpisów") + ". Sprawdź i potwierdź." : "Nic nie wymaga zmiany.") : (doZmiany ? (ostrzezenia ? "Sprawdź zmiany i ostrzeżenia przed zapisem." : "Sprawdź zmiany przed zapisem.") : "Nic nie wymaga zmiany.");
  const karta = (x) => h("section", { klasa: "permissions-karta", klucz: "upr|podglad|" + x.wpis.sciezka },
    h("h3", null, x.wpis.nazwa),
    x.ok ? [
      h("dl", { klasa: "window-fakty" },
        h("dt", null, "Było"), h("dd", null, opisMigawki(x.wynik.bylo)), h("dt", null, "Będzie"), h("dd", null, opisMigawki(x.wynik.bedzie)),
        x.wynik.rekurencja ? [h("dt", null, "Zawartość"), h("dd", null, ilosc(x.wynik.wpisy.pliki, "plik", "pliki", "plików") + " i " + ilosc(x.wynik.wpisy.katalogi, "katalog", "katalogi", "katalogów") + ", do zmiany: " + (x.wynik.do_zmiany.pliki + x.wynik.do_zmiany.katalogi)),
          h("dt", null, "Pominięte"), h("dd", null, opisPominietychUpr(x.wynik.pominiete) || "nic")] : null),
      tablica(x.wynik.ostrzezenia).map((t) => komunikat("uwaga", t)),
      ostrzezeniaUpr(x.wynik.uwagi)] : komunikat("krytyczne", x.blad));
  return [h("div", { klasa: "window-tresc" },
    h("p", { klasa: "window-pytanie-w-tresci" }, pytanie),
    u.podglad.map(karta),
    niepelny ? komunikat("uwaga", "Drzewo jest za duże, żeby policzyć je w całości. Zmień mniejszy katalog.") : null,
    u.blad ? komunikat("krytyczne", u.blad) : null),
  stopkaUpr(przyciskUpr("Wróć", () => { u.krok = "edycja"; u.podglad = null; rysujWlasciwosci(); }, { obrys: true }),
    przyciskUpr(u.zajete ? "Zapisuję…" : (rekurencja ? "Zmień " + ilosc(doZmiany, "wpis", "wpisy", "wpisów") : (ostrzezenia ? "Zapisz mimo ostrzeżeń" : "Zapisz zmiany")), zastosujUprawnienia,
      { niebezpieczny: rekurencja || ostrzezenia, wylaczony: u.zajete || !doZmiany || niepelny || !sprawne }))];
}

export function widokWynikuUpr(u) {
  return [h("div", { klasa: "window-tresc", rola: "status" },
    u.wynik.map((x) => {
      if (!x.ok) return komunikat("krytyczne", x.wpis.nazwa + ": " + x.blad);
      const z = x.wynik.zmieniono;
      const razem = z.pliki + z.katalogi;
      const opis = razem ? "zmieniono " + ilosc(razem, "wpis", "wpisy", "wpisów") : "bez zmian";
      return h("div", { klucz: "upr|wynik|" + x.wpis.sciezka, klasa: "permissions-karta" },
        h("p", { klasa: x.wynik.liczba_bledow ? "field-blad" : "window-sukces" }, ikona(x.wynik.liczba_bledow ? "uwaga" : "ok"), h("span", null, x.wpis.nazwa + ": " + opis + (x.wynik.liczba_bledow ? ", z błędami: " + x.wynik.liczba_bledow : "") + ".")),
        ostrzezeniaUpr(x.wynik.uwagi),
        x.wynik.bledy.length ? h("ul", { klasa: "trash-lista-konfliktow" }, x.wynik.bledy.map((b) => h("li", null, h("span", { klasa: "mono window-mono" }, b.sciezka), h("span", { klasa: "przyciszone" }, b.komunikat + (b.kod ? " (" + b.kod + ")" : ""))))) : null,
        x.wynik.dziennik_cofania ? h("p", { klasa: "przyciszone" }, "Stan sprzed zmiany zapisano w pliku ", h("span", { klasa: "mono window-mono" }, x.wynik.dziennik_cofania), ".") : null);
    })),
  stopkaUpr(przyciskUpr("Zamknij", zamknijWlasciwosci))];
}
