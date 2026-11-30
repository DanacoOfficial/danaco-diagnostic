// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { CZAS, app } from "../../common/stale.js";
import { ilosc, pierwszaWielka, tablica, tekstLub, zakres } from "../../common/formatting.js";
import { h, id, ikona } from "../../common/dom-tree.js";
import { dymek, ukryjDymek } from "../tooltip/tooltip.js";
import { oglos, powiadom } from "../notification/notification.js";
import { stanSerweraPoNazwie } from "../../common/for-areas.js";
import { znajdzProcesPoPid } from "../processes/processes.js";
import { DZIALANIA_USLUG, uslugi } from "../services/services.js";
import { kontekstAkcjiSerwera, maszynyStrefy, strefy } from "../vms/vms.js";
import { kontekstUruchomZadanie, kontekstZmianyZadania, zadaniaZStanu } from "../tasks/tasks.js";
import { AKCJE_AKTUALIZACJI } from "../updates/updates.js";
import { kontekstZarzadzania } from "../../common/management.js";
import { KONTEKSTY_ZARZADZANIA } from "../../common/management-registries.js";
import {
  KOMUNIKATY_BLEDOW,
  kontekstAkcjiUslugi,
  kontekstZakonczProces,
  kontekstZatrzymajMaszyne,
  otworzOknoAkcji,
} from "../repair-window/repair-window.js";
import { wylogujLokalnie } from "../login/login.js";
import { zadanieJson } from "../../common/communication.js";
import { ASYST_GLOS } from "../../common/assistant-constants.js";
import {
  pasekWierzchDostepny,
  pasekWierzchKomunikat,
  pasekWierzchOdswiez,
  pasekWierzchOtworz,
  pasekWierzchPrzelacz,
  pasekWierzchUruchom,
  pasekWierzchUstawZdanie,
} from "../top-bar/top-bar.js";
import {
  asystAnulujDyktowanie,
  asystBudujOkno,
  asystBudujPanel,
  asystPoZmianieSesji,
  asystRysujZalaczniki,
  asystSledzZmianyKontekstu,
  asystUstawSzerokosc,
  asystZamknijMenu,
  ustawieniaAsystentaAudio,
  ustawieniaAsystentaCzytajTekst,
  ustawieniaAsystentaMikrofon,
  ustawieniaAsystentaUruchom,
  ustawieniaAsystentaWartosc,
} from "../assistant-settings/assistant-settings.js";

/* ---------- Asystent AI: panel boczny, jeden pływający pasek (pole pytania, dyktowanie, rozmowa głosowa) i okno głosowe z kontekstem ---------- */
const KLUCZ_ASYSTENTA = "danaco-diagnostic-asystent";

const KLUCZ_GLOSU = "danaco-diagnostic-asystent-glos";

/* W przeglądarce tylko identyfikator ostatniej rozmowy; treść leży na serwerze i wraca przez API z sesją właściciela. */
const KLUCZ_ROZMOWY_ASYSTENTA = "danaco-diagnostic-asystent-rozmowa";

const ASYST_WZOR_ROZMOWY = /^[0-9a-f]{16}$/;

const ASYST_WIDOKI = ["panel", "okno", "pasek"];

const ASYST_ROGI = ["pd", "ld", "lg", "pg"];

const ASYST_NAZWY_ROGOW = { pd: "prawy dolny róg", ld: "lewy dolny róg", lg: "lewy górny róg", pg: "prawy górny róg" };

const ASYST_MARGINES = 16;

export const ASYST_KROK_PRZESUNIECIA = 12;

const ASYST_WASKI_EKRAN = "(max-width: 640px)";

const ASYST_TRASA_SERWERA = /^#?\/serwer\/([a-z][a-z0-9-]{1,40})(?:\/|$)/;

export const ASYST_LIMITY = { tekstEkranu: 14000, zaznaczenie: 1000, okno: 3000, pytanie: 4000, cialoB: 58000 };

export const ASYST_SZEROKOSC = { min: 320, max: 720, domyslna: 400 };

const ASYST_WYPELNIACZ = "Odpowiem za moment.";

export const ASYST_DYKTOWANIE_MIN_B = 1200;

export const ASYST_ZALACZNIKI = {
  obrazMaksB: 5000000, tekstMaksB: 1000000, maksSztuk: 5,
  obrazy: ["png", "jpg", "jpeg", "gif", "webp"],
  tekst: ["txt", "md", "log", "json", "csv", "tsv", "yaml", "yml", "conf", "cfg", "ini", "xml", "html", "htm", "css", "js", "ts", "py", "sh", "sql", "toml", "service", "timer"],
};

const ASYST_ETYKIETY_STANU = { start: "Przygotowuję mikrofon…", slucha: "Słucham…", slyszy: "Słucham…", wyciszony: "Wyciszony", rozpoznaje: "Przetwarzam…", mysli: "Przetwarzam…", mowi: "Mówię — możesz przerwać" };

/* W terminalu skróty rozmowy nie działają: xterm.js wysyła Ctrl+Shift+Spację, Ctrl+Alt+Spację i Esc do powłoki (NUL, ESC NUL, ESC). W edytorze plików Esc zamyka szukanie i zaznaczenie. */
const ASYST_BEZ_SKROTOW = "#terminal-gospodarz";

const ASYST_BEZ_ESC = "#terminal-gospodarz, #edytor-gospodarz, #edytor-pliku, .cm-editor";

export const ASYST_PARAMETR_ROZMOWY = "rozmowa";

const ASYST_ETYKIETY_NAPRAW = {
  "zakoncz-proces": "Zakończ proces", "restart-uslugi": "Uruchom ponownie usługę", "zatrzymaj-usluge": "Zatrzymaj usługę", "uruchom-usluge": "Uruchom usługę",
  "wlacz-usluge-przy-starcie": "Włącz usługę przy starcie", "wylacz-usluge-przy-starcie": "Wyłącz usługę przy starcie", "zwolnij-pamiec-podreczna": "Zwolnij pamięć podręczną",
  "zatrzymaj-maszyne": "Zatrzymaj maszynę wirtualną", "restart-serwera": "Uruchom serwer ponownie", "uruchom-ponownie-tunel": "Uruchom ponownie tunel",
  "uruchom-zadanie-teraz": "Uruchom zadanie teraz", "wlacz-zadanie": "Włącz zadanie", "wylacz-zadanie": "Wyłącz zadanie",
  "sprawdz-aktualizacje": "Sprawdź aktualizacje", "aktualizuj-bezpieczenstwa": "Zainstaluj poprawki bezpieczeństwa", "aktualizuj-wszystkie": "Zainstaluj wszystkie aktualizacje",
  "uruchom-kontener": "Uruchom kontener", "zatrzymaj-kontener": "Zatrzymaj kontener", "restartuj-kontener": "Uruchom ponownie kontener", "przeladuj-caddy": "Przeładuj Caddy",
};

export const ASYST_BLEDY = {
  "brak-kont": "Wszystkie konta Claude chwilowo odpoczywają po limicie.",
  "limit-czasu": "Odpowiedź trwała zbyt długo, więc ją przerwano. Zadaj pytanie węziej.",
  "blad-asystenta": "Asystent nie dokończył odpowiedzi. Spróbuj jeszcze raz za chwilę.",
  "asystent-niedostepny": "Asystent jest teraz niedostępny.",
  "asystent-zajety": "Asystent odpowiada jeszcze na poprzednie pytanie. Poczekaj albo naciśnij „Zatrzymaj”.",
  "mowa-blad": "Nie udało się rozpoznać albo przeczytać mowy. Spróbuj jeszcze raz albo użyj tekstu.",
  "mowa-zajeta": "Poprzednia wypowiedź jest jeszcze przetwarzana. Poczekaj chwilę.",
  "mowa-wylaczona": "Rozmowa głosowa nie jest włączona na tym serwerze.",
  "zalacznik-niedozwolony": "Dołączyć można obrazy (PNG, JPEG, GIF, WebP) i pliki tekstowe (np. TXT, LOG, JSON, YAML, CSV).",
  "zalacznik-za-duzy": "Plik jest za duży (obraz do 5 MB, plik tekstowy do 1 MB).",
  "zalacznik-limit": "W tej rozmowie jest już najwięcej załączników. Zacznij nową rozmowę.",
};

const ASYST_WZORCE_SEKRETOW = [
  [/-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|$)/g, "•••"],
  [/\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*/g, "•••"],
  [/\bsk-[A-Za-z0-9_-]{16,}/g, "•••"],
  [/\b[Bb]earer\s+[A-Za-z0-9._~+/=-]{8,}/g, "•••"],
  [/\b([A-Za-z0-9_.-]*(?:token|password|passwd|passphrase|secret|apikey|api_key|credential|hasło|haslo)[A-Za-z0-9_.-]*)(\s*[:=]\s*)\S+/gi, "$1$2•••"],
  [/\b[0-9a-fA-F]{33,}\b/g, "•••"],
];

const ASYST_WYKLUCZENIA = "textarea, input, select, script, style, canvas, .cm-editor, [data-bez-asystenta]";

export const ASYST = {
  stan: null,
  widok: "pasek",
  ostatni: "panel",
  zwiniety: false,
  szerokosc: ASYST_SZEROKOSC.domyslna,
  rog: "pd",
  pozycja: null,
  rozmowa: null,
  przywrocona: false,
  wiadomosci: [],
  trwa: false,
  kontroler: null,
  zaznaczenie: "",
  konto: null,
  szczegolyPaska: typeof localStorage !== "undefined" && localStorage.getItem("asystent-szczegoly") !== null ? localStorage.getItem("asystent-szczegoly") === "1" : !(typeof window !== "undefined" && window.matchMedia && window.matchMedia("(max-width: 640px)").matches),
  zapisDuzy: typeof localStorage !== "undefined" && localStorage.getItem("asystent-zapis-duzy") === "1",
  zegarKontekstu: 0,
  ostatnieOgloszenie: "",
  ostatnieDrukowanePytanie: null,
  zalaczniki: [],
  menuPole: null,
  glos: { faza: null, aktywna: false, wyciszony: false, startZAdresu: false, czekaNaGest: false, strumien: null, kontekst: null, analizator: null, pomiar: null, nagrywarka: null, kawalki: [], zegar: 0, prog: 0.01, odTa: 0, ostatniGlos: 0, poczatekMowy: 0, startNagrania: 0, rozpoznawanie: null, ciszaOd: 0 },
  mowca: null,
  dyktowanie: { stan: "bezczynne", strumien: null, nagrywarka: null, kawalki: [], pole: null, kontroler: null },
  audio: null,
  adresAudio: "",
  glosy: null,
  glosyPobieranie: false,
  numerPytania: 0,
  gotowy: false,
  pobieranie: false,
  ostatniaProba: 0,
};

/* --- pamięć ustawień wyglądu (tylko ta przeglądarka) --- */
function asystWczytajUstawienia() {
  try {
    const dane = JSON.parse(window.localStorage.getItem(KLUCZ_ASYSTENTA) || "null");
    if (!dane || typeof dane !== "object") return;
    if (ASYST_WIDOKI.includes(dane.widok)) ASYST.widok = dane.widok;
    if (dane.ostatni === "panel" || dane.ostatni === "okno") ASYST.ostatni = dane.ostatni;
    if (typeof dane.zwiniety === "boolean") ASYST.zwiniety = dane.zwiniety;
    if (Number.isFinite(dane.szerokosc)) ASYST.szerokosc = zakres(Math.round(dane.szerokosc), ASYST_SZEROKOSC.min, ASYST_SZEROKOSC.max);
    if (Number.isFinite(dane.x) && Number.isFinite(dane.y)) { ASYST.pozycja = { x: dane.x, y: dane.y }; ASYST.rog = null; }
    if (ASYST_ROGI.includes(dane.rog)) { ASYST.rog = dane.rog; ASYST.pozycja = null; }
  } catch (_) { /* bez pamięci przeglądarki ustawienia obowiązują do odświeżenia strony */ }
}

export function asystZapiszUstawienia() {
  try {
    window.localStorage.setItem(KLUCZ_ASYSTENTA, JSON.stringify({
      widok: ASYST.widok, ostatni: ASYST.ostatni, zwiniety: ASYST.zwiniety, szerokosc: ASYST.szerokosc, rog: ASYST.rog, x: ASYST.pozycja && ASYST.pozycja.x, y: ASYST.pozycja && ASYST.pozycja.y,
    }));
  } catch (_) { /* zob. wyżej */ }
}

/* --- kontekst ekranu: to, co właściciel widzi, w postaci tekstu --- */
export function zamaskujTekst(tekst) {
  let wynik = String(tekst);
  for (const [wzorzec, zamiennik] of ASYST_WZORCE_SEKRETOW) wynik = wynik.replace(wzorzec, zamiennik);
  return wynik;
}

export function asystSkroc(tekst, maks) {
  return tekst.length <= maks ? tekst : tekst.slice(0, maks - 1) + "…";
}

function asystTekstElementu(el) {
  if (!el) return "";
  const ukryte = Array.from(el.querySelectorAll(ASYST_WYKLUCZENIA)).filter((x) => !x.hidden);
  for (const x of ukryte) x.hidden = true;
  const tekst = el.innerText || "";
  for (const x of ukryte) x.hidden = false;
  return tekst.replace(/\n{3,}/g, "\n\n").trim();
}

function zrzutEkranu() {
  const otwarte = document.querySelector("dialog[open]");
  const zaznaczenie = (window.getSelection ? String(window.getSelection()).trim() : "") || ASYST.zaznaczenie;
  const ekran = {
    trasa: location.hash || "#/",
    tytul: (id("tytul-widoku") && id("tytul-widoku").textContent.trim()) || document.title,
    tekst: asystSkroc(zamaskujTekst(asystTekstElementu(id("widok"))), ASYST_LIMITY.tekstEkranu),
  };
  // Zaznaczeniem jest tylko tekst wybrany przez użytkownika. Fokus klawiatury nie jest wyborem (stoi np. na przycisku nagłówka,
  // a kliknięcie mikrofonu asystenta i tak by go przeniosło), więc nie trafia do kontekstu i podgląd nie musi go śledzić.
  if (zaznaczenie) ekran.zaznaczenie = asystSkroc(zamaskujTekst(zaznaczenie), ASYST_LIMITY.zaznaczenie);
  if (otwarte) ekran.okno = asystSkroc(zamaskujTekst(asystTekstElementu(otwarte)), ASYST_LIMITY.okno);
  return ekran;
}

/* --- podgląd kontekstu w oknie: te same pola, które trafiają do usługi, z tej samej funkcji --- */
function asystLiczbaZnakow(n) {
  return n.toLocaleString("pl-PL") + " " + (n === 1 ? "znak" : (n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14) ? "znaki" : "znaków"));
}

function asystWierszeKontekstu(ekran) {
  const serwer = ASYST_TRASA_SERWERA.exec(ekran.trasa);
  const pierwszyWiersz = (tekst) => asystSkroc(tekst.split("\n")[0].trim(), 80);
  return [
    ["Widok", ekran.tytul],
    ["Adres", h("code", null, ekran.trasa)],
    ["Serwer", serwer ? serwer[1] : "wszystkie", "Skrót stanu tego serwera (albo po wierszu o każdym serwerze) dołącza do pytania usługa diagnostyki; strona nie wysyła go sama."],
    ["Zaznaczenie", ekran.zaznaczenie ? "„" + asystSkroc(ekran.zaznaczenie.replace(/\s+/g, " "), 80) + "” · " + asystLiczbaZnakow(ekran.zaznaczenie.length) : "brak"],
    ["Otwarte okno", ekran.okno ? pierwszyWiersz(ekran.okno) : "brak"],
    ["Tekst widoku", asystLiczbaZnakow(ekran.tekst.length)],
  ];
}

function asystOdswiezKontekst() {
  ASYST.zegarKontekstu = 0;
  const miejsce = id("asystent-kontekst-lista");
  if (!miejsce || id("asystent-karta").hidden) return;
  miejsce.replaceChildren(...asystWierszeKontekstu(zrzutEkranu()).map(([nazwa, wartosc, opis]) => h("div", null, h("dt", null, nazwa), h("dd", { opis }, wartosc))));
}

/* Zmiany widoku, zaznaczenia i okien przychodzą seriami, więc odświeżenie jest odroczone i łączone. */
export function asystPlanujKontekst() {
  if (ASYST.zegarKontekstu || id("asystent-karta").hidden) return;
  ASYST.zegarKontekstu = setTimeout(asystOdswiezKontekst, 300);
}

/* --- Markdown z modelu: wyłącznie węzły tekstowe, bez HTML i bez aktywnych odnośników --- */
function asystWPoziomie(tekst) {
  const wynik = [];
  const wzorzec = /(`[^`\n]+`|\*\*[^*\n]+\*\*|\*[^*\s][^*\n]*\*|\[[^\]\n]+\]\([^)\n]+\))/g;
  let od = 0;
  for (let m = wzorzec.exec(tekst); m; m = wzorzec.exec(tekst)) {
    if (m.index > od) wynik.push(tekst.slice(od, m.index));
    const t = m[0];
    if (t.startsWith("`")) wynik.push(h("code", null, t.slice(1, -1)));
    else if (t.startsWith("**")) wynik.push(h("strong", null, t.slice(2, -2)));
    else if (t.startsWith("[")) wynik.push(t.replace(/^\[([^\]]+)\]\(([^)]+)\)$/, "$1 ($2)"));
    else wynik.push(h("em", null, t.slice(1, -1)));
    od = m.index + t.length;
  }
  if (od < tekst.length) wynik.push(tekst.slice(od));
  return wynik;
}

function asystMarkdown(tekst) {
  const wiersze = tekst.replace(/\r/g, "").split("\n");
  const wezly = [];
  const jestPunkt = (w) => /^\s*([-*+]|\d+[.)])\s+/.test(w);
  let i = 0;
  while (i < wiersze.length) {
    const w = wiersze[i];
    if (/^\s*```/.test(w)) {
      const kod = [];
      i += 1;
      while (i < wiersze.length && !/^\s*```/.test(wiersze[i])) kod.push(wiersze[i++]);
      i += 1;
      wezly.push(h("pre", { klasa: "assistant-kod", "data-kod": "", tabindex: "0", etykieta: "Fragment kodu lub polecenie" }, h("code", null, kod.join("\n"))));
    } else if (jestPunkt(w)) {
      const uporzadkowana = /^\s*\d/.test(w);
      const punkty = [];
      while (i < wiersze.length && jestPunkt(wiersze[i])) punkty.push(h("li", null, asystWPoziomie(wiersze[i++].replace(/^\s*([-*+]|\d+[.)])\s+/, ""))));
      wezly.push(h(uporzadkowana ? "ol" : "ul", { klasa: "assistant-lista" }, punkty));
    } else if (!w.trim()) {
      i += 1;
    } else {
      const akapit = [];
      while (i < wiersze.length && wiersze[i].trim() && !jestPunkt(wiersze[i]) && !/^\s*```/.test(wiersze[i])) akapit.push(wiersze[i++].replace(/^#{1,6}\s+/, ""));
      wezly.push(h("p", null, asystWPoziomie(akapit.join(" "))));
    }
  }
  return wezly;
}

function asystTekstDoPokazania(tekst) {
  return tekst.replace(/```akcja[\s\S]*$/, "").trim();
}

/* --- komunikacja --- */
function asystNaglowki(json) {
  const n = { Authorization: "Bearer " + app.sesja };
  if (json) n["Content-Type"] = "application/json";
  return n;
}

export async function asystZadanie(sciezka, cialo, opcje) {
  const o = opcje || {};
  const odp = await fetch(app.adres + sciezka, {
    method: o.metoda || "POST", headers: Object.assign(asystNaglowki(!o.surowe), o.naglowki || {}), body: o.surowe || (cialo === undefined ? undefined : JSON.stringify(cialo)),
    cache: "no-store", credentials: "omit", referrerPolicy: "no-referrer", signal: o.sygnal,
  });
  if (odp.status === 401) wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  return odp;
}

export async function asystBlad(odp) {
  let dane = null;
  try { dane = await odp.json(); } catch (_) { dane = null; }
  const kod = dane && dane.kod;
  return { kod, komunikat: ASYST_BLEDY[kod] || (dane && dane.komunikat) || KOMUNIKATY_BLEDOW[kod] || "Asystent nie odpowiedział. Spróbuj jeszcze raz." };
}

export async function asystPobierzStan() {
  if (!app.sesja || !app.adres || ASYST.pobieranie) return;
  ASYST.pobieranie = true;
  try {
    const odp = await zadanieJson(app.adres, "/api/asystent/stan", { limit: CZAS.limitStan });
    // Chwilowy brak połączenia nie chowa asystenta ani nie przerywa rozmowy głosowej; chowa go dopiero odpowiedź usługi.
    if (odp.siec) ASYST.stan = odp.status === 200 && odp.dane && odp.dane.ok === true ? odp.dane : null;
  } catch (_) {
    ASYST.stan = null;
  }
  ASYST.pobieranie = false;
  asystUstawWidocznosc();
  if (asystDostepny() && !ASYST.przywrocona) asystPrzywrocRozmowe();
}

/* --- ostatnia rozmowa po przeładowaniu strony --- */
export function asystZapamietajRozmowe(rozmowa) {
  ASYST.rozmowa = rozmowa;
  try {
    if (rozmowa) window.localStorage.setItem(KLUCZ_ROZMOWY_ASYSTENTA, rozmowa); else window.localStorage.removeItem(KLUCZ_ROZMOWY_ASYSTENTA);
  } catch (_) { /* bez pamięci przeglądarki rozmowa trwa do odświeżenia strony */ }
}

function asystZapamietanaRozmowa() {
  try {
    const rozmowa = window.localStorage.getItem(KLUCZ_ROZMOWY_ASYSTENTA) || "";
    return ASYST_WZOR_ROZMOWY.test(rozmowa) ? rozmowa : null;
  } catch (_) { return null; }
}

export function asystWiadomoscZHistorii(d) {
  return {
    rola: d.rola === "uzytkownik" ? "uzytkownik" : "asystent", tekst: tekstLub(d.tekst, ""), trwa: false, kroki: tablica(d.kroki), wtracenia: tablica(d.wtracenia),
    propozycje: tablica(d.propozycje), zalaczniki: tablica(d.zalaczniki), blad: d.blad || d.kod ? ASYST_BLEDY[d.kod] || d.blad || "Asystent nie dokończył odpowiedzi." : null, el: null,
  };
}

/* Identyfikator obowiązuje od razu (pytanie wysłane w trakcie pobierania kontynuuje rozmowę); nieznany albo zapomniany po cichu zaczyna nową. */
async function asystPrzywrocRozmowe() {
  ASYST.przywrocona = true;
  if (!ustawieniaAsystentaWartosc("pamietaj_rozmowy")) return;
  const rozmowa = asystZapamietanaRozmowa();
  if (!rozmowa || ASYST.rozmowa || ASYST.wiadomosci.length) return;
  ASYST.rozmowa = rozmowa;
  let dane = null;
  try {
    const odp = await asystZadanie("/api/asystent/rozmowa?id=" + rozmowa, undefined, { metoda: "GET" });
    if (!odp.ok) return;
    dane = await odp.json();
  } catch (_) {
    if (ASYST.rozmowa === rozmowa && !ASYST.wiadomosci.length) { ASYST.rozmowa = null; ASYST.przywrocona = false; }
    return;
  }
  if (ASYST.rozmowa !== rozmowa) return;
  if (!dane || dane.rozmowa !== rozmowa) { asystZapamietajRozmowe(null); return; }
  ASYST.wiadomosci = tablica(dane.wiadomosci).map(asystWiadomoscZHistorii).concat(ASYST.wiadomosci);
  asystRysujRozmowe();
}

/* Adres usługi jest znany dopiero po pierwszym połączeniu, a odmowa stanu nie ma blokować ponownej próby. */
export function asystPobierzStanGdyPotrzebny() {
  if (!app.sesja || !app.adres || ASYST.stan || ASYST.trwa || Date.now() - ASYST.ostatniaProba < 15000) return;
  ASYST.ostatniaProba = Date.now();
  asystPobierzStan();
}

/* --- widoczność i układ --- */
export function asystDostepny() {
  return !!(app.sesja && ASYST.stan && ASYST.stan.dostepny);
}

/* Okno głosowe bez rozpoznawania mowy nie ma sensu, więc takiemu serwerowi zostaje panel boczny. */
export function asystWidok() {
  return ASYST.widok === "okno" && !asystMikrofonMozliwy() ? "panel" : ASYST.widok;
}

function asystOstatniTryb() {
  return ASYST.ostatni === "okno" && !asystMikrofonMozliwy() ? "panel" : ASYST.ostatni;
}

export function asystUstawWidocznosc() {
  const dostepny = asystDostepny();
  const widok = asystWidok();
  const wPanelu = dostepny && widok === "panel";
  const wOknie = dostepny && widok === "okno";
  const wPasku = dostepny && widok === "pasek";
  const okno = id("asystent-okno");
  const karta = id("asystent-karta");
  const kartaDopieroSiePokazuje = wOknie && karta.hidden;
  id("przycisk-asystent").hidden = !dostepny;
  id("asystent-panel").hidden = !wPanelu;
  okno.hidden = !dostepny || wPanelu;
  karta.hidden = !wOknie;
  id("asystent-pasek").hidden = !(wPasku && !ASYST.zwiniety);
  id("asystent-pasek-zwiniety").hidden = !(wPasku && ASYST.zwiniety);
  if (kartaDopieroSiePokazuje) id("asystent-transkrypcja").scrollTop = id("asystent-transkrypcja").scrollHeight;
  okno.setAttribute("data-stan", wOknie ? "karta" : "pasek");
  okno.toggleAttribute("data-zwiniety", wPasku && ASYST.zwiniety);
  document.body.classList.toggle("assistant-panel-otwarty", wPanelu);
  document.body.classList.toggle("assistant-okno-otwarte", wOknie);
  document.body.classList.toggle("assistant-pasek-dol", wPasku && !ASYST.zwiniety);
  document.body.classList.toggle("assistant-pasek-maly", wPasku && ASYST.zwiniety);
  document.documentElement.style.setProperty("--asystent-szerokosc", ASYST.szerokosc + "px");
  const przycisk = id("przycisk-asystent");
  przycisk.setAttribute("aria-pressed", wPanelu || wOknie || (wPasku && !ASYST.zwiniety) ? "true" : "false");
  if (!dostepny) asystZakonczRozmoweGlosowa();
  if (!wPasku && !wPanelu) asystZamknijMenu();
  if (wOknie) { asystOdswiezKontekst(); asystWczytajGlosy(); }
  asystUmiescOkno();
  // Dymek przycisku, który właśnie zniknął (np. „Tryb głosowy” w panelu), nie może zostać na ekranie.
  if (dymek.cel && dymek.cel.getClientRects().length === 0) ukryjDymek();
  asystRysujNaglowek();
  asystRysujSterowanie();
  asystZacznijZAdresuGdyGotowy();
}

export function asystZmienWidok(widok, fokus) {
  ASYST.widok = widok;
  if (widok !== "pasek") ASYST.ostatni = widok;
  asystZapiszUstawienia();
  asystUstawWidocznosc();
  asystRysujRozmowe();
  if (fokus) {
    const cel = {
      panel: id("asystent-pole"),
      okno: document.querySelector("#asystent-karta [data-asystent-glos]:not([hidden])") || id("asystent-karta"),
      pasek: ASYST.zwiniety ? id("asystent-pasek-rozwin") : id("asystent-pole-pasek"),
    }[asystWidok()];
    if (cel) cel.focus();
  }
}

/* Przycisk w nagłówku: otwarty asystent zwija się do paska, a pasek wraca do ostatnio używanego trybu. */
function asystPrzelaczObecnosc() {
  asystZmienWidok(asystWidok() === "pasek" ? asystOstatniTryb() : "pasek", true);
}

export function asystPrzelaczTryb() {
  asystZmienWidok(asystWidok() === "panel" ? "okno" : "panel", true);
}

export function asystZwinPasek(zwiniety, fokus) {
  ASYST.zwiniety = zwiniety;
  asystZamknijMenu();
  asystZapiszUstawienia();
  asystUstawWidocznosc();
  if (fokus) (zwiniety ? id("asystent-pasek-rozwin") : id("asystent-pole-pasek")).focus();
}

export function asystPrzelaczSzczegolyPaska() {
  ASYST.szczegolyPaska = !ASYST.szczegolyPaska;
  try { localStorage.setItem("asystent-szczegoly", ASYST.szczegolyPaska ? "1" : "0"); } catch (e) { /* bez pamięci przeglądarki */ }
  asystRysujSzczegolyPaska();
}

/* „Powiększ zapis”: okno głosowe szersze, a zapis rozmowy zajmuje większą część ekranu (do czytania odpowiedzi). */
export function asystPrzelaczZapisDuzy() {
  ASYST.zapisDuzy = !ASYST.zapisDuzy;
  if (ASYST.zapisDuzy) ASYST.szczegolyPaska = true;
  try { localStorage.setItem("asystent-zapis-duzy", ASYST.zapisDuzy ? "1" : "0"); localStorage.setItem("asystent-szczegoly", ASYST.szczegolyPaska ? "1" : "0"); } catch (e) { /* bez pamięci przeglądarki */ }
  asystRysujSzczegolyPaska();
}

export function asystRysujSzczegolyPaska() {
  id("asystent-karta").classList.toggle("assistant-ze-szczegolami", ASYST.szczegolyPaska);
  id("asystent-karta").classList.toggle("assistant-zapis-duzy", ASYST.szczegolyPaska && ASYST.zapisDuzy);
  const duzy = id("asystent-przelacznik-zapisu");
  if (duzy) {
    duzy.setAttribute("aria-pressed", ASYST.szczegolyPaska && ASYST.zapisDuzy ? "true" : "false");
    duzy.setAttribute("aria-label", ASYST.zapisDuzy ? "Zmniejsz zapis rozmowy" : "Powiększ zapis rozmowy");
  }
  const przycisk = id("asystent-przelacznik-szczegolow");
  przycisk.setAttribute("aria-expanded", ASYST.szczegolyPaska ? "true" : "false");
  przycisk.setAttribute("aria-label", ASYST.szczegolyPaska ? "Zmniejsz okno (schowaj zapis)" : "Pokaż zapis rozmowy");
  przycisk.setAttribute("data-opis", ASYST.szczegolyPaska ? "Chowa transkrypcję i kontekst, zostawia sam pasek sterowania." : "Pokazuje ostatnie pytanie i odpowiedź oraz to, co asystent widzi na ekranie.");
}

/* --- położenie okna: swobodne, przypięte do rogu i zawsze pod nagłówkiem --- */

/* Na telefonie okno głosowe i rozwinięty pasek stoją u dołu ekranu na całą szerokość i nie dają się przesuwać. */
export function asystPelnaSzerokosc() {
  const okno = id("asystent-okno");
  return window.matchMedia(ASYST_WASKI_EKRAN).matches && (okno.getAttribute("data-stan") === "karta" || (okno.getAttribute("data-stan") === "pasek" && !okno.hasAttribute("data-zwiniety")));
}

function asystGranicaOkna() {
  const naglowek = id("gora");
  return Math.max(ASYST_MARGINES / 2, naglowek ? Math.ceil(naglowek.getBoundingClientRect().bottom) + ASYST_MARGINES / 2 : 0);
}

function asystPolozenieOkna(szer, wys) {
  const gora = asystGranicaOkna();
  const granice = { xMin: 8, xMax: Math.max(8, window.innerWidth - szer - 8), yMin: gora, yMax: Math.max(gora, window.innerHeight - wys - 8) };
  let p = ASYST.pozycja;
  if (ASYST.rog || !p) {
    const rog = ASYST.rog || "pd";
    p = {
      x: rog.startsWith("l") ? ASYST_MARGINES : window.innerWidth - szer - ASYST_MARGINES,
      y: rog.endsWith("g") ? gora : window.innerHeight - wys - ASYST_MARGINES,
    };
  }
  return { x: Math.round(zakres(p.x, granice.xMin, granice.xMax)), y: Math.round(zakres(p.y, granice.yMin, granice.yMax)) };
}

export function asystUmiescOkno() {
  const okno = id("asystent-okno");
  if (okno.hidden || asystPelnaSzerokosc()) document.body.classList.remove("assistant-okno-po-prawej");
  if (okno.hidden) return;
  if (asystPelnaSzerokosc()) {
    okno.style.transform = "";
    okno.removeAttribute("data-x");
    okno.removeAttribute("data-y");
    okno.setAttribute("data-dymek-nad", "");
    okno.removeAttribute("data-dymek-przy-prawej");
    return;
  }
  const ramka = okno.getBoundingClientRect();
  const p = asystPolozenieOkna(ramka.width, ramka.height);
  okno.style.transform = "translate(" + p.x + "px, " + p.y + "px)";
  okno.setAttribute("data-x", String(p.x));
  okno.setAttribute("data-y", String(p.y));
  // Menu pasku otwiera się w stronę, w którą jest miejsce; powiadomienia ustępują rozwiniętemu oknu albo paskowi stojącemu po prawej.
  const poPrawej = p.x + ramka.width / 2 > window.innerWidth / 2;
  okno.toggleAttribute("data-dymek-nad", p.y + ramka.height / 2 > window.innerHeight / 2);
  okno.toggleAttribute("data-dymek-przy-prawej", poPrawej);
  document.body.classList.toggle("assistant-okno-po-prawej", poPrawej && (okno.getAttribute("data-stan") === "karta" || !okno.hasAttribute("data-zwiniety")));
}

export function asystPolozenieBiezace() {
  const okno = id("asystent-okno");
  return { x: Number(okno.getAttribute("data-x")), y: Number(okno.getAttribute("data-y")) };
}

export function asystPrzesunOkno(p, zapisz) {
  ASYST.pozycja = { x: p.x, y: p.y };
  ASYST.rog = null;
  asystUmiescOkno();
  if (zapisz) asystZapiszUstawienia();
}

export function asystPrzypnijWRogu() {
  const nastepny = ASYST_ROGI[(ASYST_ROGI.indexOf(ASYST.rog) + 1) % ASYST_ROGI.length];
  ASYST.rog = nastepny;
  ASYST.pozycja = null;
  asystZapiszUstawienia();
  asystUmiescOkno();
  oglos("Okno w rogu: " + ASYST_NAZWY_ROGOW[nastepny] + ".");
}

/* --- wiadomości --- */
function asystNowaWiadomosc(rola, tekst) {
  const w = { rola, tekst, trwa: false, kroki: [], wtracenia: [], propozycje: [], zalaczniki: [], blad: null, el: null };
  ASYST.wiadomosci.push(w);
  return w;
}

function asystEtykietaNaprawy(p) {
  return (ASYST_ETYKIETY_NAPRAW[p.akcja] || p.akcja) + " — " + p.serwer;
}

function asystZbudujWiadomosc(w) {
  if (w.rola === "uzytkownik") return h("div", { klasa: "assistant-wiadomosc assistant-uzytkownik", "data-wiadomosc": "uzytkownik" }, h("p", null, w.tekst), w.zalaczniki.length ? h("p", { klasa: "assistant-zalaczniki-wiadomosci" }, "Załączniki: " + w.zalaczniki.join(", ")) : null);
  const tresc = asystTekstDoPokazania(w.tekst);
  const dzieci = w.wtracenia.map((t) => h("p", { klasa: "assistant-wtracenie", "data-wiadomosc-czesc": "wtracenie" }, asystTekstDoPokazania(t)));
  if (tresc) dzieci.push(h("div", { klasa: "assistant-tresc", "data-wiadomosc-czesc": "tresc" }, asystMarkdown(tresc)));
  if (w.trwa) {
    const krok = w.kroki.length ? w.kroki[w.kroki.length - 1] : "Myślę…";
    if (!tresc) dzieci.push(h("p", { klasa: "assistant-krok", rola: "status" }, h("span", { klasa: "loading-kolko", "data-loading": "" }), h("span", null, krok)));
  } else if (w.kroki.length) {
    dzieci.push(h("details", { klasa: "assistant-kroki" }, h("summary", null, "Co sprawdziłem (" + w.kroki.length + ")"), h("ul", null, w.kroki.map((k) => h("li", null, k)))));
  }
  if (w.blad) dzieci.push(h("p", { klasa: "assistant-blad", "data-asystent-blad": "", rola: "alert" }, ikona("krytyczne"), h("span", null, w.blad)));
  if (w.propozycje.length) {
    dzieci.push(h("div", { klasa: "assistant-propozycje" }, w.propozycje.map((p) => h("div", { klasa: "assistant-propozycja" },
      p.powod ? h("p", null, p.powod) : null,
      h("button", { type: "button", klasa: "button button-maly button-obrys", onclick: () => asystOtworzNaprawe(p),
        opis: "Otwiera zwykłe okno potwierdzenia tej naprawy z opisem skutków i ryzyka. Niczego nie wykonuje, dopóki sam nie potwierdzisz." }, ASYST_ETYKIETY_NAPRAW[p.akcja] ? asystEtykietaNaprawy(p) : p.akcja)))));
  }
  return h("div", { klasa: "assistant-wiadomosc assistant-asystent" }, dzieci);
}

function asystRysujWiadomosc(w) {
  const nowy = asystZbudujWiadomosc(w);
  if (w.el && w.el.isConnected) w.el.replaceWith(nowy);
  w.el = nowy;
}

function asystPrzewin(listy) {
  for (const lista of listy) {
    const blisko = lista.scrollHeight - lista.scrollTop - lista.clientHeight < 80;
    if (blisko) lista.scrollTop = lista.scrollHeight;
  }
}

export function asystRysujRozmowe() {
  const lista = id("asystent-rozmowa");
  const pusto = ASYST.wiadomosci.length === 0;
  lista.replaceChildren(...(pusto
    ? [h("div", { klasa: "assistant-pusto" }, h("p", null, "Zapytaj o stan serwerów. Widzę to, co masz teraz na ekranie."), h("p", { klasa: "przyciszone assistant-przyciszone" }, "Diagnozuję i naprawiam samodzielnie: sprawdzam dzienniki i usługi na tym serwerze i na pozostałych, a każdą zmianę opisuję w odpowiedzi. Przed operacją nieodwracalną zapytam Cię o zgodę."))]
    : ASYST.wiadomosci.map((w) => { w.el = asystZbudujWiadomosc(w); return w.el; })));
  lista.scrollTop = lista.scrollHeight;
  asystRysujTranskrypcje();
}

/* Okno głosowe pokazuje tę samą rozmowę co panel czatu (ostatnie 40 wiadomości). */
export function asystRysujTranskrypcje() {
  const miejsce = id("asystent-transkrypcja");
  const ostatnia = (rola) => ASYST.wiadomosci.filter((w) => w.rola === rola).slice(-1)[0];
  const pytanie = ostatnia("uzytkownik");
  const odpowiedz = ostatnia("asystent");
  // Nowe pytanie zaczyna od dołu (widać napływającą odpowiedź); w trakcie odpowiedzi widok zostaje tam, gdzie go zostawił czytający.
  const przyDole = ASYST.ostatnieDrukowanePytanie !== pytanie || miejsce.scrollHeight - miejsce.scrollTop - miejsce.clientHeight < 80;
  ASYST.ostatnieDrukowanePytanie = pytanie;
  const przewiniecie = miejsce.scrollTop;
  // Ta sama rozmowa co w oknie czatu: ostatnie wiadomości obu stron (głosowe i pisane), od najstarszej.
  const zapis = ASYST.wiadomosci.slice(-40);
  miejsce.replaceChildren(...(pytanie || odpowiedz
    ? zapis.map((w) => w.rola === "uzytkownik"
      ? h("p", { klasa: "assistant-pytanie" }, h("span", { klasa: "k-etykieta" }, "Ty"), w.tekst)
      : asystZbudujWiadomosc(w))
    : [h("p", { klasa: "assistant-pusto-krotko" }, "Naciśnij mikrofon i zadaj pytanie.")]));
  miejsce.scrollTop = przyDole ? miejsce.scrollHeight : przewiniecie;
}

function asystAktualizujOdpowiedz(w) {
  asystRysujWiadomosc(w);
  asystRysujTranskrypcje();
  asystPrzewin([id("asystent-rozmowa")]);
}

/* --- wysyłanie pytań i strumień odpowiedzi --- */
function asystZdarzeniaZBloku(blok) {
  return blok.split("\n").filter((l) => l.startsWith("data: ")).map((l) => { try { return JSON.parse(l.slice(6)); } catch (_) { return null; } }).filter(Boolean);
}

function asystObsluzZdarzenie(w, z) {
  switch (z.typ) {
    case "start": asystZapamietajRozmowe(z.rozmowa); break;
    case "konto": ASYST.konto = Object.assign({}, ASYST.konto, { nazwa: z.nazwa }); asystRysujNaglowek(); break;
    case "limit": ASYST.konto = Object.assign({}, ASYST.konto, { limit: z }); asystRysujNaglowek(); break;
    case "tekst": w.tekst += z.t; if (ASYST.mowca) asystMowcaTekst(z.t); break;
    case "narzedzie":
      // Zdanie napisane przed wywołaniem narzędzia to wtrącenie: zostaje na ekranie i jest czytane do końca, a etykieta kroku to tylko wskaźnik na ekranie.
      if (w.tekst.trim()) w.wtracenia.push(w.tekst.trim());
      w.tekst = "";
      w.kroki.push(z.opis);
      if (ASYST.mowca) asystMowcaDokoncz();
      break;
    case "nowa-sesja": w.tekst = ""; w.wtracenia = []; if (ASYST.mowca) asystMowcaZeruj(); break;
    case "koniec":
      w.tekst = z.tekst; w.propozycje = tablica(z.propozycje); w.trwa = false;
      if (z.konto) ASYST.konto = Object.assign({}, ASYST.konto, { nazwa: z.konto });
      if (ASYST.mowca) asystMowcaKoniec(z.tekst, false);
      break;
    case "blad":
      w.blad = ASYST_BLEDY[z.kod] || z.komunikat || "Asystent nie dokończył odpowiedzi."; w.trwa = false;
      if (ASYST.mowca) asystMowcaKoniec(w.blad, true);
      break;
    default: break;
  }
}

/* Caddy przed usługą przepuszcza żądania do 64 KB, więc tekst ekranu jest skracany, aż całość się zmieści. */
function asystTrescZapytania(pytanie, glos, zalaczniki) {
  const ekran = zrzutEkranu();
  const zbuduj = () => JSON.stringify({ pytanie, rozmowa: ASYST.rozmowa, glos, ekran, zalaczniki });
  let tresc = zbuduj();
  while (new Blob([tresc]).size > ASYST_LIMITY.cialoB && ekran.tekst.length > 200) {
    ekran.tekst = ekran.tekst.slice(0, Math.floor(ekran.tekst.length * 0.8));
    tresc = zbuduj();
  }
  return tresc;
}

/* Czy pytanie można teraz wysłać; gdy nie, wyjaśnia dlaczego (pole z tekstem zostaje wtedy nietknięte). */
export function asystMoznaWyslac(tresc) {
  if (!tresc || ASYST.trwa) return false;
  if (ASYST.zalaczniki.some((z) => z.stan === "wysyla")) { powiadom("Poczekaj, aż plik zostanie wysłany.", "info"); return false; }
  if (tresc.length > ASYST_LIMITY.pytanie) { powiadom("Pytanie jest za długie (najwyżej " + ASYST_LIMITY.pytanie + " znaków).", "blad"); return false; }
  return true;
}

export async function asystWyslij(pytanie, opcje) {
  const o = opcje || {};
  const tresc = pytanie.trim();
  if (!asystMoznaWyslac(tresc)) return false;
  const zalaczniki = ASYST.zalaczniki.filter((z) => z.stan === "gotowy");
  const pytanieWiadomosc = asystNowaWiadomosc("uzytkownik", tresc);
  pytanieWiadomosc.zalaczniki = zalaczniki.map((z) => z.nazwa);
  const odpowiedz = asystNowaWiadomosc("asystent", "");
  odpowiedz.trwa = true;
  ASYST.zalaczniki = [];
  ASYST.trwa = true;
  ASYST.numerPytania += 1;
  ASYST.kontroler = new AbortController();
  asystRysujZalaczniki();
  asystRysujRozmowe();
  if (o.glos) { asystNowaMowca(); asystUstawFazeGlosu("mysli"); }
  else {
    oglos("Asystent myśli nad odpowiedzią.");
    if (ustawieniaAsystentaCzytajTekst()) asystNowaMowca(true);
  }
  asystRysujSterowanie();
  let zakonczone = false;
  try {
    const odp = await asystZadanie("/api/asystent/zapytanie", undefined, { surowe: asystTrescZapytania(tresc, !!o.glos, zalaczniki.map((z) => z.serwerowa)), naglowki: { "Content-Type": "application/json" }, sygnal: ASYST.kontroler.signal });
    if (!odp.ok) {
      // Odmowa usługi (np. zajęty asystent, wygasła sesja) kończy się tak samo jak odpowiedź z błędem: w rozmowie głosowej mikrofon wraca do słuchania, a nie zostaje w stanie „Przetwarzam…”.
      const b = await asystBlad(odp);
      odpowiedz.blad = b.komunikat;
      odpowiedz.trwa = false;
    } else {
      const czytnik = odp.body.getReader();
      const dekoder = new TextDecoder();
      let bufor = "";
      for (;;) {
        const { done, value } = await czytnik.read();
        if (done) break;
        bufor += dekoder.decode(value, { stream: true });
        const bloki = bufor.split("\n\n");
        bufor = bloki.pop();
        for (const blok of bloki) for (const z of asystZdarzeniaZBloku(blok)) { asystObsluzZdarzenie(odpowiedz, z); if (z.typ === "koniec") zakonczone = true; }
        asystAktualizujOdpowiedz(odpowiedz);
      }
      // Strumień zamknięty bez zdarzenia końca ani błędu (usługa zatrzymana w trakcie odpowiedzi): bez opisu wyglądałoby to na skończoną, urwaną odpowiedź.
      if (!zakonczone && !odpowiedz.blad) odpowiedz.blad = "Odpowiedź urwała się przed końcem. Spróbuj jeszcze raz.";
    }
  } catch (blad) {
    if (!(blad && blad.name === "AbortError")) odpowiedz.blad = "Utracono połączenie z usługą w trakcie odpowiedzi. Spróbuj jeszcze raz.";
    else if (!odpowiedz.tekst) odpowiedz.blad = "Zatrzymano na Twoje polecenie.";
  } finally {
    odpowiedz.trwa = false;
    ASYST.trwa = false;
    ASYST.kontroler = null;
    asystAktualizujOdpowiedz(odpowiedz);
    asystRysujSterowanie();
    if (zakonczone && !o.glos) oglos("Asystent odpowiedział.");
    if (!o.glos) asystKoniecCzytaniaTekstu(zakonczone);
  }
  if (o.glos) await asystKoniecOdpowiedziGlosowej(zakonczone);
  return zakonczone;
}

/* Po odpowiedzi na pytanie pisane czytanie trwa do końca tekstu; przerwana odpowiedź przerywa też czytanie. */
function asystKoniecCzytaniaTekstu(zakonczone) {
  const m = ASYST.mowca;
  if (!m || !m.tekstowa) return;
  if (!zakonczone) { asystPrzerwijMowe(); return; }
  m.gotowa.then(() => { if (ASYST.mowca === m) ASYST.mowca = null; });
}

export async function asystZatrzymajOdpowiedz() {
  if (!ASYST.trwa) return;
  if (ASYST.kontroler) ASYST.kontroler.abort();
  try { await asystZadanie("/api/asystent/zatrzymaj", {}); } catch (_) { /* odpowiedź i tak została odcięta po stronie strony */ }
}

export function asystNowaRozmowa() {
  asystZatrzymajOdpowiedz();
  asystZakonczRozmoweGlosowa();
  asystZapamietajRozmowe(null);
  ASYST.przywrocona = true;
  ASYST.wiadomosci = [];
  ASYST.zalaczniki = [];
  asystRysujZalaczniki();
  asystRysujRozmowe();
  oglos("Nowa rozmowa.");
}

/* --- propozycje napraw: zwykłe okno potwierdzenia --- */
function asystKontekstNaprawy(p) {
  const st = stanSerweraPoNazwie(p.serwer);
  let kontekst = null;
  try {
    if (st && p.cel && typeof p.cel.jednostka === "string" && DZIALANIA_USLUG[p.akcja]) {
      const u = uslugi(st).find((x) => x.jednostka === p.cel.jednostka);
      if (u) kontekst = kontekstAkcjiUslugi(p.akcja, u, p.serwer);
    } else if (st && p.akcja === "zakoncz-proces") {
      const proces = znajdzProcesPoPid(st, p.cel.pid);
      if (proces && String(proces.start) === String(p.cel.start)) kontekst = kontekstZakonczProces(proces, p.serwer, false);
    } else if (st && (p.akcja === "uruchom-zadanie-teraz" || p.akcja === "wlacz-zadanie" || p.akcja === "wylacz-zadanie")) {
      const z = zadaniaZStanu(st).find((x) => x.zadanie === p.cel.jednostka);
      if (z) kontekst = p.akcja === "uruchom-zadanie-teraz" ? kontekstUruchomZadanie(z, p.serwer) : kontekstZmianyZadania(z, p.serwer, p.akcja);
    } else if (st && p.akcja === "zatrzymaj-maszyne") {
      const strefa = strefy(st).find((x) => x.strefa === p.cel.strefa);
      const maszyna = strefa ? maszynyStrefy(strefa).find((x) => x.gniazdo === p.cel.gniazdo) : null;
      if (maszyna) kontekst = kontekstZatrzymajMaszyne(strefa, maszyna, p.serwer);
    } else if (st && (AKCJE_AKTUALIZACJI.includes(p.akcja) || p.akcja === "zwolnij-pamiec-podreczna" || p.akcja === "restart-serwera")) {
      kontekst = kontekstAkcjiSerwera(p.akcja, p.serwer);
    }
  } catch (_) { kontekst = null; }
  const fakty = [["Serwer", p.serwer]].concat(Object.keys(p.cel).map((k) => [k === "jednostka" ? "Nazwa" : pierwszaWielka(k), String(p.cel[k]), "mono"]));
  if (!kontekst && KONTEKSTY_ZARZADZANIA[p.akcja]) kontekst = kontekstZarzadzania(p.akcja, p.serwer, p.cel, "Propozycja asystenta", fakty);
  if (!kontekst) {
    const etykieta = ASYST_ETYKIETY_NAPRAW[p.akcja] || p.akcja;
    kontekst = {
      serwer: p.serwer, akcja: p.akcja, cel: p.cel, tytul: etykieta + "?", przycisk: etykieta,
      fakty,
      coSieStanie: [p.powod || "Naprawa zaproponowana przez asystenta."], ryzyko: { poziom: "srednie", powod: "Ocenę ryzyka poda usługa diagnostyki po otwarciu okna." },
      cofniecie: "Usługa diagnostyki poda to po otwarciu okna.", ostrzezenia: [],
    };
  }
  kontekst.kicker = "Propozycja asystenta";
  if (p.powod) kontekst.dodatkowe = [].concat(kontekst.dodatkowe || [], ["Powód podany przez asystenta: " + p.powod]);
  return kontekst;
}

function asystOtworzNaprawe(p) {
  otworzOknoAkcji(asystKontekstNaprawy(p));
}

/* --- nagłówek panelu: konto i limit --- */
function asystOpisKonta() {
  const stan = ASYST.stan;
  if (!stan) return { tekst: "", opis: "" };
  const konta = tablica(stan.konta);
  const odpoczywa = konta.filter((k) => k.odpoczywa_do).length;
  const nazwa = ASYST.konto && ASYST.konto.nazwa ? ASYST.konto.nazwa : stan.ostatnie_konto;
  const limit = (ASYST.konto && ASYST.konto.limit) || ((konta.find((k) => k.nazwa === nazwa) || {}).limit) || null;
  const czesci = [];
  if (nazwa) czesci.push("Konto " + nazwa.replace(/^konto-/, ""));
  if (limit && Number.isFinite(limit.uzycie_proc)) czesci.push((limit.rodzaj === "five_hour" ? "5 godz. " : (limit.rodzaj === "seven_day" ? "tydzień " : "limit ")) + limit.uzycie_proc + "%");
  if (odpoczywa) czesci.push(odpoczywa + " z " + konta.length + " kont odpoczywa");
  const opis = "Konto Claude, na którym pracuje asystent" + (limit && Number.isFinite(limit.uzycie_proc) ? ", i zużycie jego limitu w bieżącym oknie" : "") + ". Gdy konto wyczerpie limit, asystent przechodzi na kolejne.";
  return { tekst: czesci.join(" · "), opis };
}

function asystRysujNaglowek() {
  const miejsce = id("asystent-konto");
  if (!miejsce) return;
  const { tekst, opis } = asystOpisKonta();
  miejsce.textContent = tekst || "Asystent";
  miejsce.setAttribute("data-opis", opis || "Asystent odpowiada na podstawie stanu serwerów i tego, co jest na ekranie.");
}

/* --- mowa: rozmowa głosowa jak w Nexusie (wykrywanie mowy, przerywanie głosem, czytanie odpowiedzi zdanie po zdaniu) i dyktowanie --- */
export function asystBladMikrofonu(blad) {
  const nazwa = blad && blad.name ? blad.name : "";
  if (nazwa === "NotAllowedError" || nazwa === "SecurityError") return "Brak zgody na mikrofon. Zezwól na mikrofon w ustawieniach przeglądarki. Jeśli zgoda już jest, serwer strony może blokować mikrofon.";
  if (nazwa === "NotFoundError" || nazwa === "OverconstrainedError") return "Nie znaleziono mikrofonu. Podłącz mikrofon albo wybierz urządzenie wejściowe w ustawieniach systemu.";
  if (nazwa === "NotReadableError") return "Mikrofon jest zajęty przez inny program. Zamknij go i spróbuj ponownie.";
  if (!window.isSecureContext || !navigator.mediaDevices) return "Mikrofon działa tylko na stronie otwartej przez HTTPS (adres diagnostyka.danaco-group.pl).";
  return "Nie udało się uruchomić mikrofonu. Sprawdź uprawnienia przeglądarki i urządzenie wejściowe.";
}

/* Dlaczego rozmowa głosowa jest niedostępna (albo null): przycisk zostaje widoczny z tym powodem zamiast znikać bez słowa. */
export function asystPowodBrakuGlosu() {
  if (!ASYST.stan) return null;
  if (!window.isSecureContext || !(navigator.mediaDevices && navigator.mediaDevices.getUserMedia)) return "Mikrofon działa tylko na stronie otwartej przez HTTPS (adres diagnostyka.danaco-group.pl).";
  if (typeof MediaRecorder === "undefined") return "Ta przeglądarka nie umie nagrywać dźwięku. Użyj aktualnej przeglądarki Chrome, Edge albo Safari.";
  if (!(ASYST.stan.mowa && ASYST.stan.mowa.rozpoznawanie)) return "Rozpoznawanie mowy jest niedostępne na serwerze (ani Google, ani model lokalny). Sprawdź Ustawienia asystenta › Diagnoza.";
  return null;
}

export function asystMikrofonMozliwy() {
  return !!(ASYST.stan && ASYST.stan.mowa && ASYST.stan.mowa.rozpoznawanie && typeof MediaRecorder !== "undefined");
}

export function asystTypNagrania() {
  for (const typ of ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"]) if (MediaRecorder.isTypeSupported(typ)) return typ;
  return "";
}

/* Wyciszonemu mikrofonowi nie da się przerwać głosem, więc stan czytania tego nie obiecuje. */
export function asystTekstFazy(faza) {
  return !faza ? "Gotowy" : (faza === "mowi" && ASYST.glos.wyciszony ? "Mówię — mikrofon wyciszony" : ASYST_ETYKIETY_STANU[faza]);
}

function asystUstawFazeGlosu(faza) {
  if (faza !== ASYST.glos.faza) ASYST.glos.odTa = 0;
  ASYST.glos.faza = faza;
  const okno = id("asystent-okno");
  if (faza) okno.setAttribute("data-faza", faza); else okno.removeAttribute("data-faza");
  const tekst = asystTekstFazy(faza);
  id("asystent-stan-tekst").textContent = tekst;
  // „Słucham” (słyszę mowę) i „Przetwarzam” (rozpoznawanie, myślenie) to dla słuchającego po jednym stanie, więc kolejne przejścia nie są ogłaszane po raz drugi.
  const ogloszenie = faza ? tekst : "";
  if (ogloszenie && ogloszenie !== ASYST.ostatnieOgloszenie) oglos(ogloszenie);
  ASYST.ostatnieOgloszenie = ogloszenie;
  asystRysujSterowanie();
}

/* Stan przycisków: rozmowa głosowa (pasek, pigułka, okno), dyktowanie, wysyłanie i zatrzymanie. */
export function asystRysujSterowanie() {
  const moze = asystMikrofonMozliwy();
  const g = ASYST.glos;
  const dyktuje = ASYST.dyktowanie.stan !== "bezczynne";
  let etykieta = "Rozmowa głosowa";
  let opis = "Włącza rozmowę na żywo: mówisz, asystent odpowiada na głos i można mu przerwać. Przeglądarka poprosi o zgodę na mikrofon. Skrót: Ctrl+Shift+Spacja.";
  if (g.aktywna) {
    etykieta = g.faza !== "mowi" ? "Zakończ rozmowę głosową" : (g.wyciszony ? "Przerwij odpowiedź" : "Przerwij odpowiedź i słuchaj");
    opis = g.faza === "mowi" ? "Przerywa czytanie odpowiedzi; rozmowa trwa, a mikrofon " + (g.wyciszony ? "zostaje wyciszony" : "słucha dalej") + ". Esc robi to samo, a Ctrl+Shift+Spacja kończy rozmowę." : "Kończy rozmowę głosową i wyłącza mikrofon. Skrót: Ctrl+Shift+Spacja.";
  } else if (dyktuje) {
    opis = "Niedostępne w trakcie dyktowania. Zakończ dyktowanie, żeby zacząć rozmowę głosową.";
  }
  const powodBraku = moze ? null : asystPowodBrakuGlosu();
  if (powodBraku) opis = "Rozmowa głosowa jest niedostępna: " + powodBraku;
  for (const przycisk of document.querySelectorAll("[data-asystent-glos]")) {
    przycisk.hidden = !moze && !powodBraku;
    przycisk.setAttribute("aria-pressed", g.aktywna ? "true" : "false");
    przycisk.setAttribute("aria-label", etykieta);
    przycisk.setAttribute("data-opis", opis);
    przycisk.setAttribute("aria-disabled", dyktuje || powodBraku ? "true" : "false");
    if (g.faza) przycisk.setAttribute("data-faza", g.faza); else przycisk.removeAttribute("data-faza");
  }
  const wskaznik = id("asystent-wskaznik");
  if (g.faza) wskaznik.setAttribute("data-faza", g.faza); else wskaznik.removeAttribute("data-faza");
  for (const przycisk of document.querySelectorAll("[data-asystent-wycisz]")) {
    przycisk.hidden = !g.aktywna;
    przycisk.setAttribute("aria-pressed", g.wyciszony ? "true" : "false");
    przycisk.setAttribute("data-opis", g.wyciszony ? "Włącza mikrofon z powrotem; asystent znów słucha. Skrót: Ctrl+Alt+Spacja."
      : "Wycisza mikrofon: rozmowa trwa, ale asystent nic nie słyszy i nie da się mu przerwać głosem; odpowiedź jest czytana dalej. Skrót: Ctrl+Alt+Spacja.");
  }
  id("asystent-zacznij-glos-wiersz").hidden = !(g.czekaNaGest && !g.aktywna && moze);
  for (const przycisk of document.querySelectorAll("[data-asystent-tryb-glosowy]")) przycisk.hidden = !moze;
  const dyktowanie = ASYST.dyktowanie.stan;
  for (const przycisk of document.querySelectorAll("[data-asystent-dyktuj]")) {
    przycisk.hidden = !moze;
    przycisk.setAttribute("aria-pressed", dyktowanie === "nagrywanie" ? "true" : "false");
    przycisk.setAttribute("aria-busy", dyktowanie === "rozpoznawanie" ? "true" : "false");
    przycisk.setAttribute("aria-disabled", g.aktywna || dyktowanie === "rozpoznawanie" ? "true" : "false");
    przycisk.setAttribute("aria-label", dyktowanie === "nagrywanie" ? "Zakończ dyktowanie" : "Dyktuj pytanie");
    przycisk.setAttribute("data-opis", dyktowanie === "nagrywanie" ? "Kończy nagrywanie; rozpoznany tekst trafi do pola, gdzie możesz go poprawić przed wysłaniem."
      : (g.aktywna ? "Niedostępne w trakcie rozmowy głosowej." : "Nagrywa wypowiedź i wpisuje rozpoznany tekst do pola; niczego nie wysyła, więc możesz go poprawić. Przeglądarka poprosi o zgodę na mikrofon."));
  }
  for (const przycisk of document.querySelectorAll("[data-asystent-wyslij]")) przycisk.hidden = ASYST.trwa;
  for (const przycisk of document.querySelectorAll("[data-asystent-zatrzymaj]")) {
    przycisk.hidden = !ASYST.trwa;
    przycisk.setAttribute("aria-disabled", ASYST.trwa ? "false" : "true");
  }
  const mozeZatrzymac = ASYST.trwa || g.aktywna;
  for (const przycisk of document.querySelectorAll("[data-asystent-stop]")) przycisk.disabled = !mozeZatrzymac;
  asystOdswiezPrzyciskWyslij();
  asystStanMikrofonuSesji();
  pasekWierzchOdswiez();
}

export function asystOdswiezPrzyciskWyslij() {
  const gotowe = ASYST.zalaczniki.some((z) => z.stan === "gotowy");
  const pole = id("asystent-pole-pasek");
  const przycisk = id("asystent-wyslij-pasek");
  if (pole && przycisk) przycisk.hidden = ASYST.trwa || (!pole.value.trim() && !gotowe);
}

/* --- głosy: lista z usługi (Google Chirp 3 HD i zapasowy lokalny), wybór zapamiętany w tej przeglądarce --- */
export async function asystWczytajGlosy() {
  if (ASYST.glosy || ASYST.glosyPobieranie || !app.sesja || !app.adres) return;
  ASYST.glosyPobieranie = true;
  try {
    const odp = await asystZadanie("/api/asystent/glosy", undefined, { metoda: "GET" });
    if (odp.ok) {
      const dane = await odp.json();
      ASYST.glosy = { lista: tablica(dane.glosy), domyslny: String(dane.glos_domyslny || "") };
    }
  } catch (_) { /* bez listy czytanie użyje głosu domyślnego usługi */ }
  ASYST.glosyPobieranie = false;
  asystRysujWyborGlosu();
}

export function asystWybranyGlos() {
  let zapamietany = "";
  try { zapamietany = window.localStorage.getItem(KLUCZ_GLOSU) || ""; } catch (_) { /* wybór obowiązuje do odświeżenia strony */ }
  const lista = ASYST.glosy ? ASYST.glosy.lista : [];
  if (zapamietany && lista.some((g) => g.id === zapamietany)) return zapamietany;
  return ASYST.glosy ? ASYST.glosy.domyslny : "";
}

export function asystRysujWyborGlosu() {
  const pole = id("asystent-glos-wybor");
  if (!pole) return;
  const lista = ASYST.glosy ? ASYST.glosy.lista : [];
  pole.replaceChildren(...lista.map((g) => h("option", { value: g.id }, g.nazwa)));
  pole.value = asystWybranyGlos();
  id("asystent-glos-wybor-wiersz").hidden = lista.length < 2;
  asystUmiescOkno();
}

export function asystZapamietajGlos(glos) {
  try { window.localStorage.setItem(KLUCZ_GLOSU, glos); } catch (_) { /* wybór obowiązuje do odświeżenia strony */ }
}

/* --- odtwarzanie: jeden element audio (dopasowuje się do zmiany urządzenia wyjściowego, na iOS odblokowany dotknięciem) --- */
function asystGlosAudio() {
  if (!ASYST.audio) {
    ASYST.audio = new Audio();
    ASYST.audio.preload = "auto";
  }
  return ASYST.audio;
}

function asystOdblokujAudio() {
  const cisza = Uint8Array.from(atob("UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YQAAAAA="), (z) => z.charCodeAt(0));
  const adres = URL.createObjectURL(new Blob([cisza], { type: "audio/wav" }));
  const audio = asystGlosAudio();
  audio.src = adres;
  const p = audio.play();
  if (p && p.catch) p.catch(() => undefined);
  setTimeout(() => URL.revokeObjectURL(adres), 2000);
}

async function asystPobierzMowe(tekst, sygnal) {
  const glos = asystWybranyGlos();
  const odp = await asystZadanie("/api/asystent/mowa", Object.assign({ tekst, tempo: ustawieniaAsystentaWartosc("tempo") }, glos ? { glos } : {}), { sygnal });
  if (!odp.ok) throw new Error("synteza");
  return odp.blob();
}

function asystOdtworz(dane, sygnal) {
  const audio = asystGlosAudio();
  if (ASYST.adresAudio) URL.revokeObjectURL(ASYST.adresAudio);
  ASYST.adresAudio = URL.createObjectURL(dane);
  audio.src = ASYST.adresAudio;
  return new Promise((rozwiaz, odrzuc) => {
    const koniec = (blad) => { audio.onended = null; audio.onerror = null; sygnal.removeEventListener("abort", przerwij); if (blad) odrzuc(blad); else rozwiaz(); };
    const przerwij = () => { audio.pause(); koniec(new DOMException("Przerwano", "AbortError")); };
    if (sygnal.aborted) { przerwij(); return; }
    sygnal.addEventListener("abort", przerwij);
    audio.onended = () => koniec();
    audio.onerror = () => koniec(new Error("odtwarzanie"));
    const p = audio.play();
    if (p && p.catch) p.catch((blad) => koniec(blad));
  });
}

/* --- podział odpowiedzi na zdania do czytania (jak sentences.ts w Nexusie): pierwszy kawałek od przecinka po 30 znakach, krótkie zdania łączone --- */

/* Zamiana zapisu na mówiony, jak `spoken_text()` w Nexusie: znaczniki Markdown i adresy znikają (adres to „link”), a cała treść (zdania, nazwy plików, polecenia, liczby) zostaje.
   Blok `akcja` jest pomijany tak samo jak w panelu. */
function asystCzytelny(tekst) {
  return asystTekstDoPokazania(tekst)
    .replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/https?:\/\/\S*[^\s.,;:!?)\]]/g, "link")
    .replace(/```[\w-]*/g, " ")
    .replace(/`/g, "")
    .replace(/\*\*|__/g, "")
    .replace(/^[ \t]*#{1,6}[ \t]*/gm, "")
    .replace(/^[ \t]*>[ \t]?/gm, "")
    .replace(/^[ \t]*([-*+]|\d+[.)])[ \t]+/gm, "")
    .replace(/^[ \t]*\|?[ \t]*:?-{2,}:?[ \t]*(\|[ \t]*:?-{2,}:?[ \t]*)*\|?[ \t]*$/gm, "")
    .replace(/\|/g, " ")
    .replace(/[–—]/g, ", ")
    .replace(/(^|\s)[*_]+(?=\S)/g, "$1")
    .replace(/(\S)[*_]+(?=\s|$|[.,;:!?])/g, "$1");
}

/* Jedno żądanie syntezy ma limit długości (`limity.tekst_mowy` z usługi), więc dłuższy kawałek jest dzielony na części przy spacji, a nie ucinany. */
function asystPodzielDlugie(zdanie) {
  const czesci = [];
  let reszta = zdanie.trim();
  while (reszta.length > ASYST_GLOS.maksZnakowZadania) {
    const okno = reszta.slice(0, ASYST_GLOS.maksZnakowZadania);
    const miejsce = Math.max(okno.lastIndexOf(". "), okno.lastIndexOf("; "), okno.lastIndexOf(", "), okno.lastIndexOf(" "));
    const koniec = miejsce > ASYST_GLOS.maksZnakowZadania / 2 ? miejsce + 1 : ASYST_GLOS.maksZnakowZadania;
    czesci.push(reszta.slice(0, koniec).trim());
    reszta = reszta.slice(koniec).trim();
  }
  if (reszta) czesci.push(reszta);
  return czesci;
}

function asystPierwszyKawalek(tekst) {
  const koniecZdania = /[.!?…](?=["'”)\]]?\s)|\n+/.exec(tekst);
  const przecinek = /[,;:–—](?=\s)/g;
  przecinek.lastIndex = 30;
  const kawalek = przecinek.exec(tekst);
  if (!kawalek || (koniecZdania && koniecZdania.index <= kawalek.index)) return null;
  const dalej = kawalek.index + kawalek[0].length;
  return { kawalek: tekst.slice(0, dalej).trim(), dalej };
}

function asystWezZdania(tekst, od, koniec) {
  if (od === 0 && !koniec) {
    const wczesny = asystPierwszyKawalek(tekst);
    if (wczesny) {
      const reszta = asystWezZdania(tekst, wczesny.dalej, false);
      return { zdania: [wczesny.kawalek, ...reszta.zdania], dalej: reszta.dalej };
    }
  }
  const zdania = [];
  // Kropka na końcu odebranego dotąd tekstu nie kończy zdania (następny kawałek może ją kontynuować, np. „danaco-caddy.service”); ostatnie zdanie czytane jest przy końcu tury.
  const granica = /[.!?…](?=["'”)\]]?\s)|\n+/g;
  granica.lastIndex = od;
  let poczatek = od;
  let oczekujace = "";
  for (let m = granica.exec(tekst); m; m = granica.exec(tekst)) {
    const koniecKawalka = m.index + m[0].length;
    oczekujace += tekst.slice(poczatek, koniecKawalka);
    poczatek = koniecKawalka;
    if (oczekujace.trim().length >= 24) { zdania.push(oczekujace.trim()); oczekujace = ""; }
  }
  if (koniec) {
    oczekujace += tekst.slice(poczatek);
    if (oczekujace.trim()) zdania.push(oczekujace.trim());
    return { zdania, dalej: tekst.length };
  }
  return { zdania, dalej: poczatek - oczekujace.length };
}

/* --- czytanie odpowiedzi na żywo: zdania z kolejki, synteza z wyprzedzeniem dwóch zdań, krok pracy asystenta jako krótki komunikat --- */

/* tekstowa: czytanie odpowiedzi na pytanie pisane (ustawienie właściciela) — bez faz rozmowy głosowej w oknie i na pasku. */
function asystNowaMowca(tekstowa) {
  asystPrzerwijMowe();
  const m = { tekstowa: !!tekstowa, kontroler: new AbortController(), bufor: "", kursor: 0, kolejka: [], wLocie: [], gra: false, koniecTekstu: false, wypowiedziano: false, wypelniacz: false, bladPokazany: false, start: performance.now(), znakiTury: 0 };
  m.gotowa = new Promise((rozwiaz) => { m.zakoncz = rozwiaz; });
  ASYST.mowca = m;
  return m;
}

function asystMowcaDodaj(zdania) {
  const m = ASYST.mowca;
  if (!m || m.kontroler.signal.aborted) return;
  const nowe = zdania.flatMap(asystPodzielDlugie);
  if (!nowe.length) return;
  m.kolejka.push(...nowe);
  m.wypowiedziano = true;
  asystMowcaGraj();
}

function asystMowcaTekst(delta) {
  const m = ASYST.mowca;
  if (!m || m.kontroler.signal.aborted) return;
  m.bufor += delta;
  m.znakiTury += delta.length;
  const wynik = asystWezZdania(asystCzytelny(m.bufor), m.kursor, false);
  m.kursor = wynik.dalej;
  asystMowcaDodaj(wynik.zdania);
}

/* Reszta tekstu bieżącej tury: przed wywołaniem narzędzia albo na końcu odpowiedzi. */
function asystMowcaDokoncz() {
  const m = ASYST.mowca;
  m.znakiTury = 0;
  const wynik = asystWezZdania(asystCzytelny(m.bufor), m.kursor, true);
  m.bufor = "";
  m.kursor = 0;
  asystMowcaDodaj(wynik.zdania);
}

function asystMowcaZeruj() {
  const m = ASYST.mowca;
  if (m) { m.bufor = ""; m.kursor = 0; m.znakiTury = 0; }
}

function asystMowcaKoniec(tekst, zamiast) {
  const m = ASYST.mowca;
  if (!m || m.kontroler.signal.aborted) return;
  if (zamiast || !m.znakiTury) { m.bufor = tekst || ""; m.kursor = 0; }
  asystMowcaDokoncz();
  m.koniecTekstu = true;
  asystMowcaGraj();
}

async function asystMowcaGraj() {
  const m = ASYST.mowca;
  if (!m || m.gra || m.kontroler.signal.aborted) return;
  m.gra = true;
  const sygnal = m.kontroler.signal;
  const napelnij = () => {
    while (m.wLocie.length < ASYST_GLOS.wyprzedzenie && m.kolejka.length) {
      const zdanie = m.kolejka.shift();
      const zadanie = asystPobierzMowe(zdanie, sygnal).then((dane) => ({ dane, zdanie })).catch((blad) => {
        if (blad && blad.name === "AbortError") throw blad;
        if (!m.bladPokazany) { m.bladPokazany = true; powiadom("Nie udało się odczytać odpowiedzi na głos. Jest dostępna w tekście.", "info"); }
        return null;
      });
      zadanie.catch(() => undefined);
      m.wLocie.push(zadanie);
    }
  };
  try {
    for (;;) {
      napelnij();
      if (!m.wLocie.length) break;
      const wpis = await m.wLocie.shift();
      napelnij();
      if (sygnal.aborted) return;
      if (wpis) {
        pasekWierzchUstawZdanie(wpis.zdanie);
        if (!m.tekstowa) asystUstawFazeGlosu("mowi");
        await asystOdtworz(wpis.dane, sygnal);
      }
    }
  } catch (blad) {
    if (!(blad && blad.name === "AbortError")) { powiadom("Nie udało się odczytać odpowiedzi na głos. Jest dostępna w tekście.", "info"); m.zakoncz(); }
    return;
  } finally {
    m.gra = false;
  }
  if (sygnal.aborted) return;
  if (m.koniecTekstu && !m.kolejka.length && !m.wLocie.length) m.zakoncz();
  else if (m.kolejka.length) asystMowcaGraj();
  else if (ASYST.trwa && !m.tekstowa) asystUstawFazeGlosu("mysli");
}

export function asystPrzerwijMowe() {
  const m = ASYST.mowca;
  ASYST.mowca = null;
  if (m) { m.kontroler.abort(); m.zakoncz(); }
  if (ASYST.audio) ASYST.audio.pause();
}

/* Po odpowiedzi głosowej: poczekaj, aż skończy się czytanie, i wróć do słuchania (chyba że użytkownik już zaczął mówić albo zakończył rozmowę). */
async function asystKoniecOdpowiedziGlosowej(zakonczone) {
  const m = ASYST.mowca;
  if (m && zakonczone && !m.kontroler.signal.aborted) await m.gotowa;
  else if (m && !zakonczone) asystPrzerwijMowe();
  if (ASYST.mowca === m) ASYST.mowca = null;
  const g = ASYST.glos;
  if (g.aktywna && ["start", "mysli", "mowi"].includes(g.faza)) asystSluchaj();
  else if (!g.aktywna) asystUstawFazeGlosu(null);
}

/* --- sesja rozmowy głosowej: mikrofon otwarty na czas rozmowy, wykrywanie początku i końca wypowiedzi, przerywanie głosem --- */
async function asystOtworzMikrofon() {
  const g = ASYST.glos;
  if (g.strumien) return true;
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) { powiadom(asystBladMikrofonu(null), "blad"); return false; }
  try {
    g.strumien = await navigator.mediaDevices.getUserMedia({ audio: ustawieniaAsystentaAudio({ echoCancellation: true, noiseSuppression: true, autoGainControl: true }) });
  } catch (blad) {
    powiadom(asystBladMikrofonu(blad), "blad");
    return false;
  }
  const strumien = g.strumien;
  for (const sciezka of strumien.getAudioTracks()) sciezka.addEventListener("ended", () => asystUtrataMikrofonu(strumien));
  const Kontekst = window.AudioContext || window.webkitAudioContext;
  const kontekst = new Kontekst();
  g.kontekst = kontekst;
  await kontekst.resume();
  g.analizator = kontekst.createAnalyser();
  g.analizator.fftSize = 1024;
  const zrodlo = kontekst.createMediaStreamSource(strumien);
  zrodlo.connect(g.analizator);
  const pomiar = await asystPomiarWWatkuDzwieku(kontekst, zrodlo);
  // Rozmowa mogła się skończyć w czasie wczytywania modułu: wtedy kontekst jest już zamknięty, a węzeł zbędny.
  if (pomiar && g.kontekst === kontekst) g.pomiar = pomiar;
  else if (pomiar) pomiar.port.onmessage = null;
  return true;
}

/* Pomiar poziomu mikrofonu w wątku dźwięku (AudioWorklet): w karcie w tle i przy innym oknie na wierzchu przeglądarka dławi zegary strony do jednego wywołania
   na sekundę (po kilku minutach rzadziej), a wątek dźwięku liczy dalej. Moduł powstaje z adresu blob: (w polityce treści „script-src … blob:”), bo osobny plik
   wymagałby dopuszczenia skryptów z adresu strony. Ramka ma długość ASYST_GLOS.klatkaMs, tak jak pętla zegara, która zostaje zapasem. */
const ASYST_MODUL_POMIARU = `registerProcessor("danaco-pomiar-glosu", class extends AudioWorkletProcessor {
  constructor(opcje) { super(); this.probkiRamki = opcje.processorOptions.probkiRamki; this.suma = 0; this.liczba = 0; }
  process(wejscia) {
    const kanal = wejscia[0] && wejscia[0][0];
    if (kanal) for (let i = 0; i < kanal.length; i += 1) this.suma += kanal[i] * kanal[i];
    this.liczba += kanal ? kanal.length : 128;
    if (this.liczba >= this.probkiRamki) { this.port.postMessage(Math.sqrt(this.suma / this.liczba)); this.suma = 0; this.liczba = 0; }
    return true;
  }
});`;

async function asystPomiarWWatkuDzwieku(kontekst, zrodlo) {
  if (!kontekst.audioWorklet || typeof AudioWorkletNode === "undefined") return null;
  const adres = URL.createObjectURL(new Blob([ASYST_MODUL_POMIARU], { type: "text/javascript" }));
  try {
    await kontekst.audioWorklet.addModule(adres);
    const wezel = new AudioWorkletNode(kontekst, "danaco-pomiar-glosu", {
      numberOfInputs: 1, numberOfOutputs: 0, processorOptions: { probkiRamki: Math.round(kontekst.sampleRate * ASYST_GLOS.klatkaMs / 1000) },
    });
    wezel.port.onmessage = (e) => { if (ASYST.glos.pomiar === wezel && typeof e.data === "number") asystKlatkaGlosu(e.data); };
    zrodlo.connect(wezel);
    return wezel;
  } catch (_) {
    // Strona otwarta z dysku (adres blob: bez pochodzenia), polityka treści bez blob: albo przeglądarka bez AudioWorklet: pomiar prowadzi zegar strony.
    return null;
  } finally {
    URL.revokeObjectURL(adres);
  }
}

/* Mikrofon odłączony albo zabrany przez system w trakcie rozmowy: rozmowa kończy się z wyjaśnieniem zamiast słuchać ciszy. */
function asystUtrataMikrofonu(strumien) {
  const g = ASYST.glos;
  if (g.strumien !== strumien || !g.aktywna) return;
  asystZakonczRozmoweGlosowa();
  const tekst = "Mikrofon przestał działać (odłączony albo przejęty przez inny program). Rozmowa głosowa została zakończona.";
  powiadom(tekst, "blad");
  pasekWierzchKomunikat(tekst);
}

function asystPorzucNagranie() {
  const g = ASYST.glos;
  if (g.nagrywarka && g.nagrywarka.state !== "inactive") { g.nagrywarka.ondataavailable = null; g.nagrywarka.onstop = null; try { g.nagrywarka.stop(); } catch (_) { /* już zatrzymana */ } }
  g.nagrywarka = null;
}

function asystZwolnijMikrofon() {
  const g = ASYST.glos;
  if (g.zegar) clearInterval(g.zegar);
  g.zegar = 0;
  if (g.pomiar) { g.pomiar.port.onmessage = null; g.pomiar.disconnect(); }
  g.pomiar = null;
  asystPorzucNagranie();
  if (g.strumien) g.strumien.getTracks().forEach((sciezka) => sciezka.stop());
  g.strumien = null;
  if (g.kontekst) { const k = g.kontekst; g.kontekst = null; k.close().catch(() => undefined); }
  g.analizator = null;
  g.kawalki = [];
}

async function asystZacznijRozmoweGlosowa() {
  const g = ASYST.glos;
  if (g.aktywna || ASYST.dyktowanie.stan !== "bezczynne") return;
  asystOdblokujAudio();
  g.aktywna = true;
  g.wyciszony = false;
  g.czekaNaGest = false;
  // Poziom szumu liczy się od nowa w każdej rozmowie: poziom z poprzedniej (echo odpowiedzi, hałas) podnosił próg tak, że mowa przestawała być słyszana.
  g.prog = ASYST_GLOS.progPoczatkowy;
  asystUstawFazeGlosu("start");
  asystWczytajGlosy();
  if (!(await asystOtworzMikrofon())) { asystZakonczRozmoweGlosowa(); return; }
  if (!g.aktywna) { asystZwolnijMikrofon(); return; }
  asystZastosujWyciszenie();
  if (!g.pomiar) g.zegar = setInterval(() => asystKlatkaGlosu(), ASYST_GLOS.klatkaMs);
  pasekWierzchKomunikat("");
  asystSesjaMediow(true);
  asystSluchaj();
}

export function asystZakonczRozmoweGlosowa() {
  const g = ASYST.glos;
  asystPrzerwijMowe();
  if (g.rozpoznawanie) g.rozpoznawanie.abort();
  asystZwolnijMikrofon();
  const byla = g.aktywna || g.faza !== null;
  g.aktywna = false;
  g.wyciszony = false;
  g.poczatekMowy = 0;
  g.odTa = 0;
  asystSesjaMediow(false);
  if (byla) asystUstawFazeGlosu(null);
}

function asystZacznijNagranie() {
  const g = ASYST.glos;
  g.kawalki = [];
  const typ = asystTypNagrania();
  const nagrywarka = new MediaRecorder(g.strumien, Object.assign({ audioBitsPerSecond: ASYST_GLOS.bitrate }, typ ? { mimeType: typ } : {}));
  nagrywarka.ondataavailable = (e) => { if (e.data && e.data.size) g.kawalki.push(e.data); };
  nagrywarka.start(250);
  g.nagrywarka = nagrywarka;
  g.startNagrania = performance.now();
  g.poczatekMowy = 0;
  g.odTa = 0;
}

function asystRestartNagrania() {
  asystPorzucNagranie();
  asystZacznijNagranie();
}

function asystSluchaj() {
  const g = ASYST.glos;
  if (!g.aktywna || !g.strumien) return;
  if (g.wyciszony) { asystPorzucNagranie(); asystUstawFazeGlosu("wyciszony"); return; }
  asystRestartNagrania();
  asystUstawFazeGlosu("slucha");
}

/* Wyciszenie: rozmowa trwa, ale ścieżki mikrofonu nic nie przekazują, więc nie ma nagrywania, wykrywania mowy ani przerywania głosem; odpowiedź jest czytana dalej. */
function asystZastosujWyciszenie() {
  const g = ASYST.glos;
  if (g.strumien) g.strumien.getAudioTracks().forEach((sciezka) => { sciezka.enabled = !g.wyciszony; });
}

export function asystPrzelaczWyciszenie() {
  const g = ASYST.glos;
  if (!g.aktywna) return;
  g.wyciszony = !g.wyciszony;
  asystZastosujWyciszenie();
  if (g.wyciszony && (g.faza === "slucha" || g.faza === "slyszy")) asystSluchaj();
  else if (!g.wyciszony && g.faza === "wyciszony") asystSluchaj();
  else {
    const ogloszone = ASYST.ostatnieOgloszenie;
    asystUstawFazeGlosu(g.faza);
    if (ASYST.ostatnieOgloszenie === ogloszone) oglos(g.wyciszony ? "Mikrofon wyciszony." : "Mikrofon włączony.");
  }
}

function asystPoziomZAnalizatora() {
  const g = ASYST.glos;
  if (!g.analizator) return null;
  const probki = new Float32Array(g.analizator.fftSize);
  g.analizator.getFloatTimeDomainData(probki);
  let suma = 0;
  for (const v of probki) suma += v * v;
  return Math.sqrt(suma / probki.length);
}

/* Jedna ramka wykrywania mowy; poziom przychodzi z wątku dźwięku (AudioWorklet), a bez niego jest odczytywany z analizatora przez zegar strony. */
function asystKlatkaGlosu(poziom) {
  const g = ASYST.glos;
  const rms = typeof poziom === "number" ? poziom : asystPoziomZAnalizatora();
  if (rms === null || !g.analizator) return;
  const teraz = performance.now();
  const faza = g.faza;
  const mikrofon = ustawieniaAsystentaMikrofon();
  const progStartu = Math.max(mikrofon.prog, g.prog * 3);
  asystPodpowiedzMikrofonu(faza, rms, progStartu, teraz);
  if (asystKoniecPoCiszy(faza, teraz)) return;
  if (faza === "slucha" || faza === "slyszy") {
    if (faza === "slucha" && rms < progStartu) g.prog = Math.min(ASYST_GLOS.maksProg, g.prog * 0.97 + rms * 0.03);
    if (rms > progStartu) {
      if (!g.odTa) g.odTa = teraz;
      g.ostatniGlos = teraz;
      if (faza === "slucha" && teraz - g.odTa > ASYST_GLOS.startMowyMs) { g.poczatekMowy = g.odTa; asystUstawFazeGlosu("slyszy"); }
    } else {
      g.odTa = 0;
    }
    if (faza === "slyszy") {
      const cisza = teraz - g.ostatniGlos;
      const dlugosc = teraz - g.poczatekMowy;
      if ((cisza > mikrofon.ciszaMs && dlugosc > ASYST_GLOS.minMowyMs) || dlugosc > ASYST_GLOS.maksNagraniaMs) asystZakonczNagranie();
    } else if (teraz - g.startNagrania > ASYST_GLOS.restartBezMowyMs) {
      // Rozmowa głosowa trwa, dopóki właściciel jej nie zakończy; cisza tylko odświeża nagranie, żeby nie rosło bez końca.
      asystRestartNagrania();
    }
  } else if (faza === "mowi" && !g.wyciszony) {
    // Przerwanie głosem: wyraźnie głośniej niż echo odtwarzanej odpowiedzi.
    if (rms > Math.max(ASYST_GLOS.minProgPrzerwania, g.prog * 6)) {
      if (!g.odTa) g.odTa = teraz;
      if (teraz - g.odTa > ASYST_GLOS.przerwanieMs) asystPrzerwijPrzezGlos(teraz);
    } else {
      g.odTa = 0;
    }
  } else if (faza === "mysli") {
    const m = ASYST.mowca;
    if (m && !m.wypelniacz && !m.wypowiedziano && teraz - m.start > ASYST_GLOS.wypelniaczPoMs && ustawieniaAsystentaWartosc("wypelniacz")) { m.wypelniacz = true; asystMowcaDodaj([ASYST_WYPELNIACZ]); }
  }
}

/* Rozmowa kończy się sama po N minutach słuchania bez mowy (ustawienie właściciela; 0 = do ręcznego zakończenia). Czas odpowiedzi i czytania się nie liczy. */
function asystKoniecPoCiszy(faza, teraz) {
  const g = ASYST.glos;
  if (faza !== "slucha") { g.ciszaOd = 0; return false; }
  if (!g.ciszaOd) g.ciszaOd = teraz;
  const minuty = ustawieniaAsystentaWartosc("koniec_po_ciszy_min");
  if (!(minuty > 0) || teraz - g.ciszaOd < minuty * 60000) return false;
  asystZakonczRozmoweGlosowa();
  const tekst = "Rozmowa głosowa zakończona po " + ilosc(minuty, "minucie", "minutach", "minutach") + " ciszy.";
  powiadom(tekst, "info");
  oglos(tekst);
  return true;
}

/* Gdy po kilku sekundach słuchania mowa nie przekroczyła progu, stan pokazuje nazwę mikrofonu i najwyższy poziom dźwięku:
   bez tego nie widać, czy przeglądarka wzięła niewłaściwe urządzenie (np. „Miks stereo”), czy mikrofon jest za cichy. */
function asystPodpowiedzMikrofonu(faza, rms, progStartu, teraz) {
  const g = ASYST.glos;
  if (faza !== "slucha") { g.szczytRms = 0; g.odSluchania = 0; return; }
  if (!g.odSluchania) g.odSluchania = teraz;
  g.szczytRms = Math.max(g.szczytRms || 0, rms);
  if (teraz - g.odSluchania < ASYST_GLOS.podpowiedzMikrofonuMs) return;
  const sciezka = g.strumien && g.strumien.getAudioTracks()[0];
  const nazwa = (sciezka && sciezka.label) || "nieznany";
  const poziom = Math.round(Math.min(1, g.szczytRms / progStartu) * 100);
  const tekst = poziom < 5
    ? `Nie słyszę dźwięku z mikrofonu „${nazwa}”. Sprawdź, czy to właściwy mikrofon i czy nie jest wyciszony.`
    : `Słucham… mikrofon „${nazwa}”, najgłośniej ${poziom}% progu mowy.`;
  const pole = id("asystent-stan-tekst");
  if (pole.textContent !== tekst) pole.textContent = tekst;
}

function asystPrzerwijPrzezGlos(teraz) {
  const g = ASYST.glos;
  const poczatek = g.odTa;
  asystPrzerwijMowe();
  asystZacznijNagranie();
  g.poczatekMowy = poczatek;
  g.ostatniGlos = teraz;
  asystUstawFazeGlosu("slyszy");
}

function asystZakonczNagranie() {
  const g = ASYST.glos;
  const nagrywarka = g.nagrywarka;
  if (!nagrywarka) return;
  asystUstawFazeGlosu("rozpoznaje");
  const typ = nagrywarka.mimeType || "audio/webm";
  nagrywarka.onstop = async () => {
    g.nagrywarka = null;
    const nagranie = new Blob(g.kawalki, { type: typ });
    g.kawalki = [];
    await asystRozpoznajIWyslij(nagranie);
  };
  try { nagrywarka.stop(); } catch (_) { nagrywarka.onstop(); }
}

export async function asystRozpoznaj(nagranie, kontroler) {
  const odp = await asystZadanie("/api/asystent/rozpoznaj", undefined, { surowe: nagranie, naglowki: { "Content-Type": nagranie.type || "audio/webm" }, sygnal: kontroler.signal });
  if (!odp.ok) { const b = await asystBlad(odp); const blad = new Error(b.komunikat); blad.komunikatAsystenta = true; throw blad; }
  return String((await odp.json()).tekst || "").trim();
}

async function asystRozpoznajIWyslij(nagranie) {
  const g = ASYST.glos;
  const kontroler = new AbortController();
  g.rozpoznawanie = kontroler;
  let tekst = "";
  try {
    tekst = await asystRozpoznaj(nagranie, kontroler);
    if (!g.aktywna || kontroler.signal.aborted) return;
    if (tekst.length < 2) {
      // Nagranie doszło, ale nie było w nim słów: komunikat zamiast cichego powrotu do słuchania.
      powiadom("Nie rozpoznałem słów w nagraniu. Powiedz jeszcze raz, wyraźnie i bliżej mikrofonu.", "info");
      asystSluchaj();
      return;
    }
    // Przerwanie głosem tylko wycisza czytanie, więc poprzednia odpowiedź (np. naprawa) może jeszcze trwać; „Zatrzymaj” przerywa to oczekiwanie.
    if (ASYST.trwa) { asystUstawFazeGlosu("mysli"); oglos("Czekam, aż asystent skończy poprzednią odpowiedź."); }
    for (let czekano = 0; ASYST.trwa && g.aktywna && !kontroler.signal.aborted && czekano < ASYST_GLOS.maksOczekiwaniaMs; czekano += 50) await new Promise((r) => setTimeout(r, 50));
    if (!g.aktywna || kontroler.signal.aborted) return;
    if (ASYST.trwa) { powiadom("Poprzednia odpowiedź nadal trwa. Naciśnij „Zatrzymaj”, jeśli chcesz ją przerwać.", "info"); asystSluchaj(); return; }
  } catch (blad) {
    // Przerwane przyciskiem „Zatrzymaj” albo zakończeniem rozmowy rozpoznawanie nie wysyła już pytania.
    if (blad && blad.name === "AbortError") return;
    powiadom(blad && blad.komunikatAsystenta ? blad.message : "Nie udało się wysłać nagrania. Sprawdź połączenie i spróbuj jeszcze raz.", "blad");
    asystSluchaj();
    return;
  } finally {
    if (g.rozpoznawanie === kontroler) g.rozpoznawanie = null;
  }
  await asystWyslij(tekst, { glos: true });
}

/* Przycisk rozmowy głosowej: przy czytaniu przerywa je i wraca do słuchania, w trakcie rozmowy ją kończy, poza nią zaczyna (i pokazuje okno głosowe). */
export async function asystPrzelaczRozmoweGlosowa() {
  const g = ASYST.glos;
  const powodBraku = !g.aktywna && !asystMikrofonMozliwy() ? asystPowodBrakuGlosu() : null;
  if (powodBraku) { powiadom(powodBraku, "info"); return; }
  if (g.aktywna && g.faza === "mowi") { asystPrzerwijMowe(); asystSluchaj(); return; }
  g.czekaNaGest = false;
  if (g.aktywna) { asystZakonczRozmoweGlosowa(); return; }
  if (ASYST.dyktowanie.stan !== "bezczynne") return;
  if (asystWidok() !== "okno") asystZmienWidok("okno", false);
  await asystZacznijRozmoweGlosowa();
}

/* Ctrl+Shift+Spacja: zaczyna rozmowę (z każdego widoku, jak przycisk paska) albo ją kończy, także w czasie czytania odpowiedzi. */
function asystSkrotRozmowy() {
  if (!asystDostepny() || !asystMikrofonMozliwy()) return;
  if (ASYST.glos.aktywna) { asystZakonczRozmoweGlosowa(); oglos("Rozmowa głosowa zakończona."); return; }
  asystPrzelaczRozmoweGlosowa();
  // Pole paska, w którym stał kursor, znika razem z paskiem; fokus przechodzi wtedy na przycisk rozmowy w oknie.
  const aktywny = document.activeElement;
  if (!aktywny || aktywny === document.body || !aktywny.getClientRects().length) { const przycisk = id("asystent-glos-okna"); if (!przycisk.hidden) przycisk.focus(); }
}

export function asystSkrotyKlawiatury(e) {
  const cel = e.target instanceof Element ? e.target : document.body;
  if (e.repeat || e.isComposing || e.metaKey || cel.closest(ASYST_BEZ_SKROTOW)) return;
  // AltGr to w Windows Ctrl+Alt, a w polskim układzie AltGr+Spacja nie daje litery; skrót zawsze blokuje wstawienie znaku.
  if (e.code === "Space" && e.ctrlKey && e.shiftKey !== e.altKey) {
    e.preventDefault();
    e.stopPropagation();
    if (e.shiftKey) asystSkrotRozmowy(); else asystPrzelaczWyciszenie();
    return;
  }
  // Ctrl+Shift+P zajmuje Edge (okno InPrivate), a Ctrl+Alt+P jest wolne w Edge, Chrome i Windows i w polskim układzie nie daje znaku.
  if (e.code === "KeyP" && e.ctrlKey && e.altKey && !e.shiftKey) {
    e.preventDefault();
    e.stopPropagation();
    pasekWierzchPrzelacz();
    return;
  }
  const g = ASYST.glos;
  const czytaTekst = !!(ASYST.mowca && ASYST.mowca.tekstowa);
  if (e.key !== "Escape" || e.ctrlKey || e.altKey || e.shiftKey || !((g.aktywna && g.faza === "mowi") || czytaTekst)) return;
  if (ASYST.menuPole || document.querySelector("dialog[open]") || cel.closest(ASYST_BEZ_ESC)) return;
  e.preventDefault();
  e.stopPropagation();
  // Czytanie odpowiedzi na pytanie pisane: Esc przerywa samo czytanie, odpowiedź na ekranie płynie dalej.
  if (czytaTekst) asystPrzerwijMowe(); else asystPrzerwijCzytanie();
}

/* Przerwanie czytania odpowiedzi (Esc, przycisk paska na wierzchu, pauza w systemowych kontrolkach multimediów): rozmowa trwa i mikrofon słucha dalej. */
export function asystPrzerwijCzytanie() {
  const g = ASYST.glos;
  if (!g.aktywna || g.faza !== "mowi") return;
  asystPrzerwijMowe();
  asystSluchaj();
}

/* Skrót aplikacji „Rozmowa głosowa” otwiera stronę z ?rozmowa=glosowa. Mikrofon i dźwięk wymagają gestu, gdy przeglądarka blokuje dźwięk bez kliknięcia:
   wtedy okno pokazuje przycisk „Zacznij rozmowę głosową” zamiast cichego błędu. */
function asystDzwiekZablokowany() {
  const Kontekst = window.AudioContext || window.webkitAudioContext;
  if (!Kontekst) return false;
  const kontekst = new Kontekst();
  const zablokowany = kontekst.state !== "running";
  kontekst.close().catch(() => undefined);
  return zablokowany;
}

export function asystZacznijZAdresuGdyGotowy() {
  const g = ASYST.glos;
  if (!g.startZAdresu || !asystDostepny()) return;
  g.startZAdresu = false;
  if (!asystMikrofonMozliwy()) { powiadom(asystPowodBrakuGlosu() || ASYST_BLEDY["mowa-wylaczona"], "info"); return; }
  if (g.aktywna) return;
  if (!asystDzwiekZablokowany()) { asystPrzelaczRozmoweGlosowa(); return; }
  g.czekaNaGest = true;
  asystZmienWidok("okno", false);
  id("asystent-zacznij-glos").focus();
  oglos("Naciśnij „Zacznij rozmowę głosową”, żeby włączyć mikrofon.");
}

export function asystZacznijPoGescie() {
  asystPrzelaczRozmoweGlosowa();
  id("asystent-glos-okna").focus();
}

/* Przycisk „Zatrzymaj” okna: przerywa odpowiedź i czytanie, rozmowa trwa i mikrofon słucha dalej. */
export async function asystZatrzymajRozmowe() {
  const g = ASYST.glos;
  asystPrzerwijMowe();
  if (g.rozpoznawanie) g.rozpoznawanie.abort();
  if (ASYST.trwa) await asystZatrzymajOdpowiedz();
  if (g.aktywna) asystSluchaj();
}

/* --- systemowe kontrolki multimediów (Media Session) w czasie rozmowy głosowej: mikrofon, rozłączenie, przerwanie czytania i samoczynny pasek na wierzchu --- */
const ASYST_SESJA_MEDIOW = { tytul: "Asystent Danaco — rozmowa głosowa", autor: "Danaco — diagnostyka serwerów", dzialania: ["togglemicrophone", "hangup", "pause", "stop", "enterpictureinpicture"] };

function asystSesjaMediow(aktywna) {
  if (!("mediaSession" in navigator)) return;
  const sesja = navigator.mediaSession;
  const obsluga = !aktywna ? {} : {
    togglemicrophone: () => asystPrzelaczWyciszenie(),
    hangup: () => { asystZakonczRozmoweGlosowa(); oglos("Rozmowa głosowa zakończona."); },
    pause: asystPrzerwijCzytanie,
    stop: asystPrzerwijCzytanie,
    // Chrome i Edge wołają to działanie przy przejściu na inną kartę, gdy strona używa mikrofonu; okno można wtedy otworzyć bez kliknięcia.
    enterpictureinpicture: pasekWierzchDostepny() && ustawieniaAsystentaWartosc("pasek_na_wierzchu_automatycznie") ? () => pasekWierzchOtworz(true) : null,
  };
  for (const dzialanie of ASYST_SESJA_MEDIOW.dzialania) {
    try { sesja.setActionHandler(dzialanie, obsluga[dzialanie] || null); } catch (_) { /* przeglądarka nie zna tego działania */ }
  }
  try {
    sesja.metadata = aktywna && typeof MediaMetadata !== "undefined" ? new MediaMetadata({ title: ASYST_SESJA_MEDIOW.tytul, artist: ASYST_SESJA_MEDIOW.autor }) : null;
  } catch (_) { /* bez metadanych kontrolki pokazują adres strony */ }
}

function asystStanMikrofonuSesji() {
  const g = ASYST.glos;
  if (!g.aktywna || !("mediaSession" in navigator) || typeof navigator.mediaSession.setMicrophoneActive !== "function") return;
  try { navigator.mediaSession.setMicrophoneActive(!g.wyciszony); } catch (_) { /* kontrolki pokażą stan z ostatniej udanej zmiany */ }
}

export function asystUruchom() {
  asystWczytajUstawienia();
  asystBudujPanel();
  asystBudujOkno();
  asystSledzZmianyKontekstu();
  asystUstawSzerokosc(ASYST.szerokosc, false);
  asystRysujRozmowe();
  const przycisk = id("przycisk-asystent");
  przycisk.replaceChildren(ikona("pasek-asystenta"));
  przycisk.setAttribute("aria-label", "Asystent");
  przycisk.setAttribute("data-opis", "Otwiera asystenta AI w ostatnio używanym trybie (panel boczny albo okno głosowe); otwarty asystent zwija się do pływającego paska. Asystent widzi to samo co Ty na ekranie.");
  przycisk.onclick = asystPrzelaczObecnosc;
  window.addEventListener("resize", () => { asystUstawSzerokosc(ASYST.szerokosc, false); asystUmiescOkno(); });
  window.addEventListener("pagehide", () => { asystZwolnijMikrofon(); asystAnulujDyktowanie(); });
  document.addEventListener("keydown", asystSkrotyKlawiatury, true);
  pasekWierzchUruchom();
  ustawieniaAsystentaUruchom();
  setInterval(() => { if (app.sesja && !ASYST.trwa) asystPobierzStan(); }, 60 * 1000);
  ASYST.gotowy = true;
  asystPoZmianieSesji();
}
