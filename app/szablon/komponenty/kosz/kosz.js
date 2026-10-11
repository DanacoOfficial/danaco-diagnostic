import { app } from "../../wspolne/stale.js";
import {
  bajty,
  bajtyCzesci,
  dataGodzina,
  fDzien,
  ilosc,
  liczba,
  ms,
  odniesienie,
  tablica,
  wiek,
  wiekOd,
} from "../../wspolne/formatowanie.js";
import { h, id, ikona } from "../../wspolne/drzewo-dom.js";
import { ukryjDymek } from "../dymek/dymek.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresEdycji, adresObszaru, adresPlikow, adresPomocy, adresPulpitu } from "../../wspolne/trasy.js";
import { blok } from "../blok/blok.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { komunikat, niedostepna, pustyKomunikat } from "../komunikat/komunikat.js";
import { widokZadanie } from "../zadania/zadania.js";
import { kolejnoscSerwerow } from "../../wspolne/serwery.js";
import { widokCelStrony, widokStrony } from "../strony/strony.js";
import { widokPulpit } from "../pulpit/pulpit.js";
import { widokZakladkiConfig } from "../zakladka-config/zakladka-config.js";
import { widokMiejscaConfig } from "../config-miejsce/config-miejsce.js";
import { widokEdycjiConfig } from "../config-edycja/config-edycja.js";
import { widokKonfiguracji } from "../repozytorium-konfiguracji/repozytorium-konfiguracji.js";
import { widokSerwer } from "../strona-serwera/strona-serwera.js";
import { widokObszar } from "../strona-obszaru/strona-obszaru.js";
import { widokAlarm, widokGrupa, widokKontener, widokMaszyna, widokProces, widokSesja, widokUsluga } from "../szczegoly/szczegoly.js";
import { widokPomoc } from "../pomoc/pomoc.js";
import { widokProfil } from "../profil/profil.js";
import { moznaZmieniacSerwery, widokDodajSerwer } from "../serwery-dodawanie/serwery-dodawanie.js";
import { widokDomenyPoczty, widokKontaPoczty, widokPoczta, widokSkrzynki } from "../poczta/poczta.js";
import { widokPliki, zapytaniePlikow } from "../eksplorator/eksplorator.js";
import { widokEdycji } from "../edytor/edytor.js";
import { widokTerminal } from "../samouczek/samouczek.js";
import { widokOdwiedziny, widokWizytyOdwiedzin } from "../odwiedziny/odwiedziny.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { cyklTeraz } from "../../wspolne/komunikacja.js";

/* ---------- Kosz ---------- */
export function ocenaObszaruKosz(ctx) {
  const k = ctx.st.kosz;
  if (!k || typeof k !== "object" || k.dostepne === false) return { poziom: "neutralna", fakt: "Brak danych o koszu" };
  const za = ms(k.nastepne_czyszczenie);
  return { poziom: "info", fakt: (bajty(k.rozmiar_b) || "—") + (Number.isFinite(k.wpisy) ? ", " + ilosc(k.wpisy, "pozycja", "pozycje", "pozycji") : "") + (za !== null && za > odniesienie() ? ", czyszczenie za " + wiek((za - odniesienie()) / 1000) : "") };
}

export function trescKosz(ctx) {
  const k = ctx.st.kosz;
  const brak = niedostepna(k);
  if (brak || !k || typeof k !== "object") return { statystyki: [], tresc: [brak || pustyKomunikat("Brak danych o koszu.", "info"), blokPrzegladaniaKosza(ctx.nazwa)] };
  const cz = bajtyCzesci(k.rozmiar_b);
  const za = ms(k.nastepne_czyszczenie);
  return {
    statystyki: [
      { etykieta: "Rozmiar", wartosc: cz && cz.wartosc, jednostka: cz && cz.jednostka, opis: OPISY.kosz.rozmiar },
      { etykieta: "Pozycje", wartosc: liczba(k.wpisy, 0), opis: OPISY.kosz.wpisy },
      { etykieta: "Najstarsza", wartosc: wiekOd(k.najstarszy) ? wiekOd(k.najstarszy) + " temu" : null, slowna: true, kontekst: k.najstarszy ? dataGodzina(k.najstarszy) : null, opis: OPISY.kosz.najstarszy },
      { etykieta: "Następne czyszczenie", wartosc: za === null ? null : (za > odniesienie() ? "za " + wiek((za - odniesienie()) / 1000) : "wkrótce"), slowna: true, kontekst: k.nastepne_czyszczenie ? dataGodzina(k.nastepne_czyszczenie) : null, opis: OPISY.kosz.czyszczenie },
    ],
    tresc: [blokPrzegladaniaKosza(ctx.nazwa), blok({ klucz: "kosz-opis" },
            linkStrzalka("Zajętość dysków", adresObszaru(ctx.nazwa, "dyski")))],
  };
}

/* ---------- Kosz: przeglądanie i przywracanie ---------- */
const oknoKosza = id("okno-kosza");

const KROK_LISTY_KOSZA = 100;

const PACZKA_ROZMIAROW = 40;

const PROG_PILNEGO_S = 3 * 3600;

const LIMIT_KOSZA_MS = 75000;

const LIMIT_PRZYWRACANIA_MS = 3800000;

// Serwer przyjmuje w jednym żądaniu do 100 wpisów i 16 KiB treści, więc większe zaznaczenie idzie paczkami.
const PACZKA_AKCJI_KOSZA = 100;

const PACZKA_AKCJI_KOSZA_B = 12000;

const SORTOWANIE_KOSZA = {
  usunieto: { etykieta: "Usunięto", klucz: (w) => ms(w.usunieto) || 0, kierunek: -1 },
  nazwa: { etykieta: "Nazwa", klucz: (w) => w.nazwa.toLocaleLowerCase("pl"), kierunek: 1 },
  skad: { etykieta: "Skąd", klucz: (w) => w.katalog_zrodlowy.toLocaleLowerCase("pl"), kierunek: 1 },
  rozmiar: { etykieta: "Rozmiar", klucz: (w) => { const r = rozmiarWpisuKosza(w); return Number.isFinite(r) ? r : -1; }, kierunek: -1 },
  wygasa: { etykieta: "Zniknie za", klucz: (w) => ms(w.wygasa) || Infinity, kierunek: 1 },
};

function rozmiarWpisuKosza(w) {
  return Number.isFinite(w.rozmiar) ? w.rozmiar : app.kosz.rozmiary[w.sciezka];
}

function widoczneWpisyKosza() {
  const kz = app.kosz;
  if (!kz.dane || !Array.isArray(kz.dane.wpisy)) return [];
  const wzor = kz.wzor.trim().toLocaleLowerCase("pl");
  const skad = kz.skad.trim().toLocaleLowerCase("pl");
  const wpisy = kz.dane.wpisy.filter((w) => {
    if (wzor && !w.nazwa.toLocaleLowerCase("pl").includes(wzor) && !w.zrodlo.toLocaleLowerCase("pl").includes(wzor)) return false;
    if (skad && !w.katalog_zrodlowy.toLocaleLowerCase("pl").includes(skad)) return false;
    const t = ms(w.usunieto);
    const dzien = t === null ? null : fDzien.format(t);
    if (kz.od && (dzien === null || dzien < kz.od)) return false;
    if (kz.do && (dzien === null || dzien > kz.do)) return false;
    return true;
  });
  const reguly = SORTOWANIE_KOSZA[kz.sortuj];
  const mnoznik = kz.malejaco === null ? reguly.kierunek : (kz.malejaco ? -1 : 1);
  return wpisy.sort((a, b) => {
    const ka = reguly.klucz(a);
    const kb = reguly.klucz(b);
    return ka < kb ? -mnoznik : (ka > kb ? mnoznik : (ms(b.usunieto) || 0) - (ms(a.usunieto) || 0));
  });
}

function zniknieZa(w) {
  const t = ms(w.wygasa);
  if (t === null) return { tekst: "—", pilne: false };
  const s = (t - Date.now()) / 1000;
  return s > 0 ? { tekst: "za " + wiek(s), pilne: s < PROG_PILNEGO_S } : { tekst: "przy najbliższym czyszczeniu", pilne: true };
}

async function pobierzKosz(serwer, zachowajZaznaczenie) {
  const kz = app.kosz;
  // Pierwsze wczytanie kosza trwa kilka sekund (setki tysięcy wpisów): „Szukaj w całym koszu” kliknięte w tym czasie ma uruchomić nowe
  // zapytanie z tekstem, a odpowiedź na poprzednie zostaje odrzucona (porównanie tekstu szukania), zamiast zniknąć bez śladu.
  if (kz.klucz !== serwer && kz.trwa !== serwer) kz.szukajWKoszu = "";
  const szukaj = kz.szukajWKoszu;
  if (kz.trwa === serwer && kz.trwaSzukanie === szukaj) return;
  kz.trwa = serwer;
  kz.trwaSzukanie = szukaj;
  const w = await zapytaniePlikow("/api/kosz/lista", szukaj ? { serwer, szukaj } : { serwer }, LIMIT_KOSZA_MS);
  if (kz.trwa !== serwer || kz.trwaSzukanie !== szukaj) return;
  kz.trwa = false;
  if (kz.klucz !== serwer) Object.assign(kz, { rozmiary: {}, zaznaczone: new Set(), limit: KROK_LISTY_KOSZA, usuwany: null, usuwanieZaznaczonych: false, komunikat: null, oproznianie: null });
  kz.klucz = serwer;
  kz.dane = w.ok ? w.dane : null;
  kz.blad = w.ok ? null : w.blad;
  if (kz.dane) {
    const istnieja = new Set(kz.dane.wpisy.map((x) => x.sciezka));
    kz.zaznaczone = new Set(zachowajZaznaczenie ? Array.from(kz.zaznaczone).filter((x) => istnieja.has(x)) : []);
    for (const klucz of Object.keys(kz.rozmiary)) if (!istnieja.has(klucz)) delete kz.rozmiary[klucz];
  }
  if (app.trasa && app.trasa.widok === "obszar" && app.trasa.obszar === "kosz") odswiezWidok();
}

function zaplanujRozmiaryKosza(serwer, widoczne) {
  const kz = app.kosz;
  if (kz.rozmiaryTrwa) return;
  const brakujace = widoczne.filter((w) => w.typ === "katalog" && kz.rozmiary[w.sciezka] === undefined).slice(0, PACZKA_ROZMIAROW).map((w) => w.sciezka);
  if (!brakujace.length) return;
  kz.rozmiaryTrwa = true;
  zapytaniePlikow("/api/kosz/rozmiar", { serwer, sciezki: brakujace }, 30000).then((w) => {
    kz.rozmiaryTrwa = false;
    if (kz.klucz !== serwer) return;
    for (const s of brakujace) {
      const r = w.ok && w.dane.rozmiary ? w.dane.rozmiary[s] : null;
      kz.rozmiary[s] = Number.isFinite(r) ? r : null;
    }
    if (app.trasa && app.trasa.widok === "obszar" && app.trasa.obszar === "kosz") odswiezWidok();
  });
}

function opisWynikuKosza(wyniki, czynnosc) {
  const nazwa = (x) => "„" + nazwaWpisuKosza(x.wpis) + "”";
  const zniknely = wyniki.filter((x) => x.status === "zniknal");
  const bledy = wyniki.filter((x) => x.status === "blad");
  const czesci = [];
  const udane = wyniki.filter((x) => x.status === "przywrocono" || x.status === "usunieto");
  if (udane.length === 1 && udane[0].status === "przywrocono") czesci.push("Przywrócono " + nazwa(udane[0]) + ": " + udane[0].cel + ".");
  else if (udane.length) czesci.push(czynnosc + ": " + udane.length + ".");
  if (zniknely.length) czesci.push(zniknely.length === 1 ? "Ten wpis już zniknął z kosza (kosz opróżnia się automatycznie)." : "Wpisy, które już zniknęły z kosza: " + zniknely.length + ".");
  for (const b of bledy.slice(0, 3)) czesci.push(b.komunikat || "Nie udało się wykonać operacji.");
  if (bledy.length > 3) czesci.push("Pozostałe błędy: " + (bledy.length - 3) + ".");
  return { ok: !zniknely.length && !bledy.length, tekst: czesci.join(" ") };
}

async function akcjaKoszaPaczkami(sciezkaApi, serwer, sciezki, dodatkowe) {
  const koder = new TextEncoder();
  const wyniki = [];
  let i = 0;
  while (i < sciezki.length) {
    const paczka = [];
    let bajtyPaczki = 0;
    while (i < sciezki.length && paczka.length < PACZKA_AKCJI_KOSZA) {
      const bajty = koder.encode(JSON.stringify(sciezki[i])).length + 1;
      if (paczka.length && bajtyPaczki + bajty > PACZKA_AKCJI_KOSZA_B) break;
      bajtyPaczki += bajty;
      paczka.push(sciezki[i++]);
    }
    const w = await zapytaniePlikow(sciezkaApi, { serwer, wpisy: paczka, ...dodatkowe }, LIMIT_PRZYWRACANIA_MS);
    if (!w.ok) return { ok: false, blad: w.blad, wyniki };
    wyniki.push(...tablica(w.dane.wyniki));
  }
  return { ok: true, wyniki };
}

async function przywrocWpisyKosza(serwer, sciezki, konflikt) {
  const kz = app.kosz;
  if (kz.zajete || !sciezki.length) return;
  kz.zajete = "przywroc";
  kz.komunikat = null;
  odswiezWidok();
  const w = await akcjaKoszaPaczkami("/api/kosz/przywroc", serwer, sciezki, { konflikt });
  kz.zajete = null;
  if (!w.ok && !w.wyniki.length) {
    if (w.blad) kz.komunikat = { ok: false, tekst: w.blad };
    odswiezWidok();
    return;
  }
  const konflikty = w.wyniki.filter((x) => x.status === "konflikt");
  const inne = w.wyniki.filter((x) => x.status !== "konflikt");
  for (const x of inne) if (x.status === "przywrocono") kz.zaznaczone.delete(x.wpis);
  const opis = opisWynikuKosza(inne, "Przywrócono");
  kz.komunikat = w.ok ? (inne.length ? opis : null) : { ok: false, tekst: [opis.tekst, w.blad].filter(Boolean).join(" ") };
  odswiezWidok();
  pobierzKosz(serwer, true);
  cyklTeraz();
  if (w.ok && konflikty.length) otworzOknoKonfliktow(serwer, konflikty);
}

async function usunWpisyKosza(serwer, sciezki) {
  const kz = app.kosz;
  if (kz.zajete || !sciezki.length) return;
  kz.zajete = "usun";
  kz.komunikat = null;
  odswiezWidok();
  const w = await akcjaKoszaPaczkami("/api/kosz/usun", serwer, sciezki, {});
  kz.zajete = null;
  kz.usuwany = null;
  kz.usuwanieZaznaczonych = false;
  if (w.wyniki.length) {
    for (const x of w.wyniki) if (x.status === "usunieto") kz.zaznaczone.delete(x.wpis);
    const opis = opisWynikuKosza(w.wyniki, "Usunięto z kosza na stałe");
    kz.komunikat = w.ok ? opis : { ok: false, tekst: [opis.tekst, w.blad].filter(Boolean).join(" ") };
    pobierzKosz(serwer, true);
    cyklTeraz();
  } else if (w.blad) {
    kz.komunikat = { ok: false, tekst: w.blad };
  }
  odswiezWidok();
}

function nazwaWpisuKosza(wpis) {
  const znaleziony = app.kosz.dane && app.kosz.dane.wpisy.find((x) => x.sciezka === wpis);
  return znaleziony ? znaleziony.nazwa : wpis.split("/").pop().replace(/^[^_]*_/, "");
}

function otworzOknoKonfliktow(serwer, konflikty) {
  app.kosz.konflikt = { serwer, pozycje: konflikty };
  ukryjDymek();
  rysujOknoKosza();
  if (!oknoKosza.open) oknoKosza.showModal();
  const przycisk = id("kosz-nowa-nazwa");
  if (przycisk) przycisk.focus();
}

function rozstrzygnijKonflikty(wybor) {
  const k = app.kosz.konflikt;
  app.kosz.konflikt = null;
  if (oknoKosza.open) oknoKosza.close();
  if (k && wybor) przywrocWpisyKosza(k.serwer, k.pozycje.map((p) => p.wpis), wybor);
}

function rysujOknoKosza() {
  const k = app.kosz.konflikt;
  if (!k) { oknoKosza.replaceChildren(); return; }
  const wiele = k.pozycje.length > 1;
  oknoKosza.replaceChildren(h("div", { klasa: "okno-wnetrze" },
    h("div", { klasa: "okno-naglowek" },
      h("div", null, h("p", { klasa: "k-kicker" }, "Przywracanie z kosza · " + k.serwer), h("h2", { id: "okno-kosza-tytul" }, wiele ? "Na tych miejscach coś już jest" : "Na tym miejscu coś już jest")),
      h("button", { type: "button", klasa: "przycisk-ikona", "aria-label": "Zamknij okno", onclick: () => rozstrzygnijKonflikty(null) }, ikona("zamknij"))),
    h("div", { klasa: "okno-tresc" },
      h("ul", { klasa: "kosz-lista-konfliktow" }, k.pozycje.map((p) => h("li", { klucz: "konflikt|" + p.wpis },
        h("strong", null, nazwaWpisuKosza(p.wpis)), h("span", { klasa: "mono okno-mono" }, p.cel),
        p.proponowana_nazwa ? h("span", { klasa: "przyciszone" }, "Nowa nazwa: " + p.proponowana_nazwa) : null))),
      wiele ? h("p", { klasa: "przyciszone" }, "Wybór dotyczy wszystkich wymienionych plików.") : null),
    h("div", { klasa: "okno-stopka" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", onclick: () => rozstrzygnijKonflikty(null) }, "Anuluj"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-niebezpieczny", onclick: () => rozstrzygnijKonflikty("zamien") }, "Zamień — obecny trafi do kosza"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk", id: "kosz-nowa-nazwa", onclick: () => rozstrzygnijKonflikty("nowa-nazwa") }, "Przywróć pod nową nazwą"))));
}

oknoKosza.addEventListener("close", () => {
  app.kosz.konflikt = null;
  oknoKosza.replaceChildren();
});

function poleFiltraKosza(klucz, pole, etykieta, typ) {
  const kz = app.kosz;
  return h("input", { type: typ || "text", klasa: ["pole-plikow kosz-pole-plikow", typ === "date" ? "kosz-pole-daty" : null], klucz, wartosc: kz[pole], "aria-label": etykieta, placeholder: etykieta, spellcheck: "false", autocomplete: "off",
    oninput: (e) => { kz[pole] = e.target.value; kz.limit = KROK_LISTY_KOSZA; odswiezWidok(); } });
}

function naglowekSortuKosza(kolumna, klasa) {
  const kz = app.kosz;
  const reguly = SORTOWANIE_KOSZA[kolumna];
  const aktywny = kz.sortuj === kolumna;
  const malejaco = aktywny ? (kz.malejaco === null ? reguly.kierunek < 0 : kz.malejaco) : null;
  return h("th", { scope: "col", klasa: klasa, "aria-sort": aktywny ? (malejaco ? "descending" : "ascending") : "none", klucz: "kosz-g|" + kolumna },
    h("button", { type: "button", klasa: "kosz-naglowek-sortu", onclick: () => {
      if (aktywny) kz.malejaco = !malejaco;
      else { kz.sortuj = kolumna; kz.malejaco = null; }
      odswiezWidok();
    } }, reguly.etykieta, aktywny ? h("span", { klasa: "strzalka-sortu", "aria-hidden": "true" }, malejaco ? " ↓" : " ↑") : null));
}

const OPCJE_SORTOWANIA_KOSZA = [
  ["usunieto-m", "Usunięto: najnowsze"], ["usunieto-r", "Usunięto: najstarsze"], ["nazwa-r", "Nazwa: A–Z"], ["nazwa-m", "Nazwa: Z–A"],
  ["rozmiar-m", "Rozmiar: największe"], ["rozmiar-r", "Rozmiar: najmniejsze"], ["wygasa-r", "Zniknie: najwcześniej"], ["wygasa-m", "Zniknie: najpóźniej"],
];

function wyborSortowaniaKosza() {
  const kz = app.kosz;
  const malejaco = kz.malejaco === null ? SORTOWANIE_KOSZA[kz.sortuj].kierunek < 0 : kz.malejaco;
  return h("select", { klasa: "pole-plikow kosz-pole-plikow kosz-wybor-sortowania", klucz: "kosz-sortuj", "aria-label": "Sortuj wpisy", wartosc: kz.sortuj + (malejaco ? "-m" : "-r"),
    onchange: (e) => { const [kolumna, kierunek] = e.target.value.split("-"); kz.sortuj = kolumna; kz.malejaco = kierunek === "m"; odswiezWidok(); } },
  OPCJE_SORTOWANIA_KOSZA.map(([wartosc, etykieta]) => h("option", { value: wartosc, klucz: "kosz-sortuj|" + wartosc, selected: wartosc === kz.sortuj + (malejaco ? "-m" : "-r") ? true : null }, etykieta)));
}

function nazwaWpisuKoszaZLinkiem(serwer, w) {
  const ik = ikona(w.typ === "dowiazanie" ? "dowiazanie" : (w.typ === "katalog" ? "katalog" : "plik"));
  if (w.typ === "katalog") return h("a", { href: adresPlikow(serwer, w.sciezka), klasa: "tabela-plikow-nazwa", klucz: "nazwa", opis: "Zobacz zawartość (tylko do odczytu)" }, ik, h("span", null, w.nazwa));
  if (w.typ === "plik") return h("a", { href: adresEdycji(serwer, w.sciezka), klasa: "tabela-plikow-nazwa", klucz: "nazwa", opis: "Zobacz zawartość (tylko do odczytu)" }, ik, h("span", null, w.nazwa));
  return h("span", { klasa: "tabela-plikow-nazwa", klucz: "nazwa" }, ik, h("span", null, w.nazwa));
}

/* Wpis kosza z bajtami spoza UTF-8 w nazwie: usługa pokazuje je jako „�”, więc nie da się go wskazać w żądaniu; kosz usunie go sam. */
function wierszNieczytelnyKosza(w) {
  return h("tr", { klucz: "kosz-nieczytelny|" + w.sciezka + "|" + w.usunieto },
    h("td", { klasa: "tabela-plikow-kol-wybor kosz-kol-wybor" }),
    h("td", { klasa: "tabela-plikow-kol-nazwa" }, h("span", { klasa: "tabela-plikow-nazwa", klucz: "nazwa" }, ikona(w.typ === "katalog" ? "katalog" : "plik"), h("span", null, w.nazwa)),
      h("span", { klasa: "tabela-plikow-cel-dowiazania kosz-skad-mala" }, "z " + w.katalog_zrodlowy + " · nazwa ma bajty spoza UTF-8, więc nie da się jej przywrócić z tej strony")),
    h("td", { klasa: "kosz-kol-skad" }, h("span", { klasa: "mono okno-mono kosz-skad" }, w.katalog_zrodlowy)),
    h("td", { klasa: "tabela-plikow-kol-data kosz-kol-data", "data-etykieta": "Usunięto" }, dataGodzina(w.usunieto) || "—"),
    h("td", { klasa: "tabela-plikow-kol-liczba kosz-kol-liczba", "data-etykieta": "Rozmiar" }, Number.isFinite(w.rozmiar) ? bajty(w.rozmiar) : "—"),
    h("td", { klasa: ["kosz-kol-zniknie", zniknieZa(w).pilne ? "kosz-pilne" : null], "data-etykieta": "Zniknie z kosza" }, zniknieZa(w).tekst),
    h("td", { klasa: "tabela-plikow-kol-akcje kosz-kol-akcje" }));
}

function wierszKosza(serwer, w) {
  const kz = app.kosz;
  if (w.nieczytelna) return wierszNieczytelnyKosza(w);
  const zaznaczony = kz.zaznaczone.has(w.sciezka);
  const rozmiar = rozmiarWpisuKosza(w);
  const zniknie = zniknieZa(w);
  const trwaAkcja = kz.zajete ? true : null;
  const akcje = kz.usuwany === w.sciezka
    ? h("span", { klasa: "przycisk-rzad", klucz: "akcje-usun" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-niebezpieczny przycisk-maly", disabled: trwaAkcja, onclick: () => usunWpisyKosza(serwer, [w.sciezka]) }, kz.zajete === "usun" ? "Chwileczkę…" : "Usuń na stałe"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => { kz.usuwany = null; odswiezWidok(); } }, "Anuluj"))
    : h("span", { klasa: "tabela-plikow-akcje", klucz: "akcje" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-maly", disabled: trwaAkcja, onclick: () => przywrocWpisyKosza(serwer, [w.sciezka], "zapytaj") }, kz.zajete === "przywroc" ? "Chwileczkę…" : "Przywróć"),
      h("button", { type: "button", klasa: "link-akcji link-akcji-niebezpieczny", disabled: trwaAkcja, onclick: () => { kz.usuwany = w.sciezka; odswiezWidok(); } }, "Usuń z kosza"));
  return h("tr", { klucz: "kosz|" + w.sciezka, klasa: zaznaczony ? "tabela-plikow-zaznaczony" : null },
    h("td", { klasa: "tabela-plikow-kol-wybor kosz-kol-wybor" }, h("input", { type: "checkbox", klucz: "wybor|" + w.sciezka, "aria-label": "Zaznacz " + w.nazwa, checked: zaznaczony ? true : null,
      onchange: (e) => { if (e.target.checked) kz.zaznaczone.add(w.sciezka); else kz.zaznaczone.delete(w.sciezka); odswiezWidok(); } })),
    h("td", { klasa: "tabela-plikow-kol-nazwa" }, nazwaWpisuKoszaZLinkiem(serwer, w), h("span", { klasa: "tabela-plikow-cel-dowiazania kosz-skad-mala", opis: w.zrodlo }, "z " + w.katalog_zrodlowy)),
    h("td", { klasa: "kosz-kol-skad" }, h("a", { href: adresPlikow(serwer, w.katalog_zrodlowy), klasa: "mono okno-mono kosz-skad", opis: "Otwórz katalog źródłowy" }, w.katalog_zrodlowy)),
    h("td", { klasa: "tabela-plikow-kol-data kosz-kol-data", "data-etykieta": "Usunięto" }, dataGodzina(w.usunieto) || "—"),
    h("td", { klasa: "tabela-plikow-kol-liczba kosz-kol-liczba", "data-etykieta": "Rozmiar" }, Number.isFinite(rozmiar) ? bajty(rozmiar) : (w.typ === "katalog" && rozmiar === undefined ? h("span", { klasa: "przyciszone" }, "liczę…") : "—")),
    h("td", { klasa: ["kosz-kol-zniknie", zniknie.pilne ? "kosz-pilne" : null], "data-etykieta": "Zniknie z kosza" }, zniknie.tekst),
    h("td", { klasa: "tabela-plikow-kol-akcje kosz-kol-akcje" }, akcje));
}

function tabelaKosza(serwer, widoczne) {
  const kz = app.kosz;
  const naStronie = widoczne.slice(0, kz.limit);
  zaplanujRozmiaryKosza(serwer, naStronie);
  const wskazywalne = widoczne.filter((w) => !w.nieczytelna);
  const wszystkieZaznaczone = wskazywalne.length > 0 && wskazywalne.every((w) => kz.zaznaczone.has(w.sciezka));
  return h("div", { klasa: "tabela-plikow-ramka", klucz: "ramka-kosza" },
    h("table", { klasa: "tabela-plikow kosz-tabela", "aria-label": "Usunięte wpisy" },
      h("thead", null, h("tr", null,
        h("th", { scope: "col", klasa: "tabela-plikow-kol-wybor kosz-kol-wybor" }, h("input", { type: "checkbox", klucz: "wybor-wszystkie-kosza", "aria-label": "Zaznacz wszystkie pasujące wpisy (" + widoczne.length + ")", checked: wszystkieZaznaczone ? true : null,
          onchange: (e) => { kz.zaznaczone = e.target.checked ? new Set(wskazywalne.map((w) => w.sciezka)) : new Set(); odswiezWidok(); } })),
        naglowekSortuKosza("nazwa", "tabela-plikow-kol-nazwa"), naglowekSortuKosza("skad", "kosz-kol-skad"), naglowekSortuKosza("usunieto", "tabela-plikow-kol-data kosz-kol-data"), naglowekSortuKosza("rozmiar", "tabela-plikow-kol-liczba kosz-kol-liczba"),
        naglowekSortuKosza("wygasa", "kosz-kol-zniknie"), h("th", { scope: "col", klasa: "tabela-plikow-kol-akcje kosz-kol-akcje" }, h("span", { klasa: "tylko-czytnik" }, "Działania")))),
      h("tbody", null, naStronie.map((w) => wierszKosza(serwer, w)))),
    widoczne.length > naStronie.length
      ? h("p", { klasa: "przyciszone przycisk-rzad", klucz: "wiecej-kosza" }, "Pokazano " + naStronie.length + " z " + widoczne.length + " wpisów.",
        h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => { kz.limit += KROK_LISTY_KOSZA; odswiezWidok(); } }, "Pokaż więcej"))
      : null);
}

function pasekZaznaczonychKosza(serwer) {
  const kz = app.kosz;
  const sciezki = Array.from(kz.zaznaczone);
  if (!sciezki.length) return null;
  const trwaAkcja = kz.zajete ? true : null;
  return h("div", { klasa: "przycisk-rzad eksplorator-pasek-zaznaczonych", klucz: "zaznaczone-kosza", rola: "region", "aria-label": "Zaznaczone wpisy kosza" },
    h("strong", null, "Zaznaczono: " + sciezki.length),
    kz.usuwanieZaznaczonych
      ? [h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-niebezpieczny przycisk-maly", disabled: trwaAkcja, onclick: () => usunWpisyKosza(serwer, sciezki) }, kz.zajete === "usun" ? "Usuwam…" : "Usuń na stałe (" + sciezki.length + ")"),
        h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => { kz.usuwanieZaznaczonych = false; odswiezWidok(); } }, "Anuluj")]
      : [h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-maly", disabled: trwaAkcja, onclick: () => przywrocWpisyKosza(serwer, sciezki, "zapytaj") }, kz.zajete === "przywroc" ? "Przywracam…" : "Przywróć zaznaczone (" + sciezki.length + ")"),
        h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", disabled: trwaAkcja, onclick: () => { kz.usuwanieZaznaczonych = true; odswiezWidok(); } }, "Usuń z kosza na stałe"),
        h("button", { type: "button", klasa: "link-akcji", onclick: () => { kz.zaznaczone = new Set(); odswiezWidok(); } }, "Odznacz")]);
}

/* ---------- Kosz: opróżnianie jednym działaniem, przedrostek klas „kosz-oproznij-” ----------
   Jedno działanie na cały kosz po zwykłym potwierdzeniu przyciskiem; na serwerze to jeden wpis w historii napraw (akcja kosz-oproznij). */
async function oproznijKosz(serwer) {
  const kz = app.kosz;
  if (kz.zajete || !kz.oproznianie) return;
  kz.zajete = "oproznij";
  kz.komunikat = null;
  odswiezWidok();
  const w = await zapytaniePlikow("/api/kosz/oproznij", { serwer }, LIMIT_PRZYWRACANIA_MS);
  kz.zajete = null;
  kz.oproznianie = null;
  kz.zaznaczone = new Set();
  if (w.ok) {
    const wyniki = tablica(w.dane.wyniki);
    const opis = opisWynikuKosza(wyniki, "Usunięto z kosza na stałe");
    const reszta = w.dane.obcieto ? " W koszu zostały jeszcze wpisy. Opróżnij kosz jeszcze raz." : "";
    kz.komunikat = wyniki.length ? { ok: opis.ok && !reszta, tekst: opis.tekst + reszta } : { ok: true, tekst: "Kosz był już pusty." };
  } else {
    kz.komunikat = { ok: false, tekst: w.blad || "Nie udało się opróżnić kosza." };
  }
  odswiezWidok();
  pobierzKosz(serwer, false);
  cyklTeraz();
}

function panelOproznianiaKosza(serwer, d) {
  const kz = app.kosz;
  const o = kz.oproznianie;
  const trwa = kz.zajete === "oproznij";
  if (!o) {
    return h("p", { klasa: "przycisk-rzad", klucz: "kosz-oproznij-start" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", disabled: kz.zajete ? true : null,
        opis: "Usuwa na stałe wszystko, co leży w koszu, jednym działaniem. Przed usunięciem pokaże skutki i poprosi o potwierdzenie.",
        onclick: () => { kz.oproznianie = {}; odswiezWidok(); } }, "Opróżnij cały kosz"));
  }
  const liczba = (d.obcieto ? "ponad " : "") + ilosc(d.wpisy.length, "wpis", "wpisy", "wpisów");
  return h("form", { klasa: "kosz-oproznij-panel", klucz: "kosz-oproznij-panel", novalidate: true, autocomplete: "off", "aria-label": "Potwierdzenie opróżnienia kosza",
    onsubmit: (e) => { e.preventDefault(); oproznijKosz(serwer); } },
  h("p", { klasa: "kosz-oproznij-ostrzezenie", rola: "alert" }, "Opróżnisz cały kosz (w koszu: " + liczba + "). Wszystko zostanie usunięte na stałe, także wpisy ukryte przez filtry. Tego nie da się cofnąć."),
  h("div", { klasa: "przycisk-rzad", klucz: "kosz-oproznij-przyciski" },
    h("button", { type: "submit", klasa: "przycisk okno-przycisk przycisk-niebezpieczny przycisk-maly", klucz: "kosz-oproznij-wykonaj", "aria-disabled": trwa ? "true" : null,
      opis: "Usuwa na stałe wszystkie wpisy kosza. Tego nie da się cofnąć." }, trwa ? "Opróżniam…" : "Opróżnij kosz na stałe"),
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", disabled: trwa ? true : null, onclick: () => { kz.oproznianie = null; odswiezWidok(); } }, "Anuluj")));
}

function blokPrzegladaniaKosza(serwer) {
  const kz = app.kosz;
  if (!moznaZmieniacSerwery()) return null;
  if (kz.klucz !== serwer && kz.trwa !== serwer) pobierzKosz(serwer, false);
  const d = kz.klucz === serwer ? kz.dane : null;
  const kom = kz.komunikat ? h("p", { klasa: kz.komunikat.ok ? "okno-sukces" : "pole-blad", rola: kz.komunikat.ok ? "status" : "alert", klucz: "kom-kosza|" + kz.komunikat.tekst }, ikona(kz.komunikat.ok ? "ok" : "krytyczne"), h("span", null, kz.komunikat.tekst)) : null;
  let tresc;
  if (!d) {
    tresc = kz.blad && kz.klucz === serwer
      ? [komunikat("krytyczne", kz.blad), h("p", { klucz: "ponow-kosz" }, h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => pobierzKosz(serwer, true) }, "Spróbuj ponownie"))]
      : [h("p", { klasa: "ladowanie", rola: "status", klucz: "ladowanie-kosza" }, h("span", { klasa: "ladowanie-kolko" }), "Wczytuję wpisy kosza…")];
  } else if (d.dostepny === false) {
    tresc = [pustyKomunikat("Na tym serwerze nie ma kosza: usunięte pliki znikają od razu.", "info")];
  } else if (!d.wpisy.length) {
    tresc = d.szukaj
      ? [pustyKomunikat("W całym koszu nic nie pasuje do „" + d.szukaj + "”.", "info"),
        h("p", { klucz: "najnowsze-w-koszu-puste" }, h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly",
          onclick: () => { kz.szukajWKoszu = ""; pobierzKosz(serwer, false); } }, "Pokaż najnowsze wpisy"))]
      : [pustyKomunikat("Kosz jest pusty.", "info")];
  } else {
    const widoczne = widoczneWpisyKosza();
    const filtry = h("div", { klasa: "przycisk-rzad kosz-filtry", klucz: "filtry-kosza" },
      poleFiltraKosza("kosz-szukaj", "wzor", "Szukaj po nazwie lub ścieżce"),
      poleFiltraKosza("kosz-skad", "skad", "Katalog źródłowy"),
      h("label", { klasa: "kosz-etykieta-daty" }, "Usunięto od", poleFiltraKosza("kosz-od", "od", "Usunięto od", "date")),
      h("label", { klasa: "kosz-etykieta-daty" }, "do", poleFiltraKosza("kosz-do", "do", "Usunięto do", "date")),
      kz.wzor || kz.skad || kz.od || kz.do ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => { Object.assign(kz, { wzor: "", skad: "", od: "", do: "", limit: KROK_LISTY_KOSZA }); odswiezWidok(); } }, "Wyczyść filtry") : null,
      kz.wzor.trim() && kz.wzor.trim() !== kz.szukajWKoszu
        ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "szukaj-w-calym-koszu", opis: "Przeszukuje po nazwie cały kosz na serwerze, nie tylko wpisy z listy.",
          onclick: () => { kz.szukajWKoszu = kz.wzor.trim(); kz.limit = KROK_LISTY_KOSZA; pobierzKosz(serwer, false); } }, "Szukaj w całym koszu")
        : null,
      kz.szukajWKoszu
        ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "najnowsze-w-koszu",
          onclick: () => { kz.szukajWKoszu = ""; kz.limit = KROK_LISTY_KOSZA; pobierzKosz(serwer, false); } }, "Pokaż najnowsze wpisy")
        : null,
      wyborSortowaniaKosza(),
      h("button", { type: "button", klasa: "przycisk-ikona", etykieta: "Odśwież listę kosza", opis: "Odśwież listę kosza", onclick: () => pobierzKosz(serwer, true) }, ikona("odswiez")));
    tresc = [filtry,
      h("p", { klasa: "przyciszone", klucz: "licznik-kosza" }, "Wpisów: " + widoczne.length + (widoczne.length !== d.wpisy.length ? " z " + d.wpisy.length : "") + (d.obcieto ? (d.szukaj ? " (pokazano najnowsze z " + (Number.isFinite(d.pasuje) ? d.pasuje : "wielu") + " pasujących do „" + d.szukaj + "” w całym koszu)" : " (kosz jest większy: pokazano najnowsze z " + (Number.isFinite(d.pasuje) ? d.pasuje : "wielu") + " wpisów; starszych szukaj przyciskiem „Szukaj w całym koszu”)") : (d.szukaj ? " (wyniki szukania „" + d.szukaj + "” w całym koszu)" : ""))),
      pasekZaznaczonychKosza(serwer),
      panelOproznianiaKosza(serwer, d),
      widoczne.length ? tabelaKosza(serwer, widoczne) : pustyKomunikat("Nic nie pasuje do filtrów.", "info")];
  }
  return blok({ klucz: "kosz-wpisy", tytul: "Usunięte wpisy" }, h("div", { klasa: "kosz-pojemnik", klucz: "kosz-pojemnik" }, kom, tresc));
}

export function widokBrak(t, zdanie) {
  return {
    tytul: "Nie ma takiej strony", okruszki: [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: "Nie ma takiej strony" }], kicker: "Błąd adresu", h1: "Nie ma takiej strony",
    lead: zdanie || "Adres nie prowadzi do żadnej strony tego pulpitu. Mógł się zmienić albo zawierać literówkę.",
    akcjePasma: [linkStrzalka("Pulpit", adresPulpitu()), linkStrzalka("Pomoc", adresPomocy())],
    tresc: [],
  };
}

function widokLadowania() {
  const trwa = app.tryb === "ladowanie";
  return {
    tytul: null, kicker: "Danaco Group · Infrastruktura", h1: "Stan serwerów", znakWodny: true,
    lead: trwa ? "Łączę się z usługą diagnostyki…" : "Brak danych do pokazania.",
    tresc: trwa
      ? [h("div", { klasa: "kafelek-lista-serwerow", klucz: "szkielety" }, h("div", { klasa: "kafelek-szkielet" }), h("div", { klasa: "kafelek-szkielet" })),
        h("p", { klasa: "ladowanie", rola: "status", klucz: "status" }, h("span", { klasa: "ladowanie-kolko" }), "Łączę się z usługą diagnostyki…")]
      : [blok({ klucz: "brak-danych", tytul: "Brak danych do pokazania", klasaTytulu: "k-tytul-karty" },
        h("p", null, "Ta strona nie ma zapisanego stanu serwerów i nie może połączyć się z usługą diagnostyki. Sprawdź, czy komputer jest połączony z tunelem danaco-vrack."),
        h("button", { type: "button", klasa: "przycisk okno-przycisk", onclick: () => cyklTeraz(), opis: OPISY.przyciski.ponow }, "Spróbuj ponownie"))],
  };
}

export function zbudujWidok(t) {
  if (!app.stan) return widokLadowania();
  if (t.serwer && t.widok !== "brak" && !kolejnoscSerwerow().includes(t.serwer)) return widokBrak(t, "Serwera " + t.serwer + " nie ma w danych.");
  // Listy starzeją się nawzajem: kosz po zmianach w eksploratorze, a lista katalogu po przywróceniu z kosza. Wejście do drugiego widoku wczytuje ją od nowa.
  if (t.widok === "obszar" && t.obszar === "kosz") app.pliki.klucz = null;
  else Object.assign(app.kosz, { klucz: null, komunikat: null, oproznianie: null });
  switch (t.widok) {
    case "pulpit": return widokPulpit();
    case "serwer": return widokSerwer(t);
    case "obszar": return widokObszar(t);
    case "proces": return widokProces(t);
    case "usluga": return widokUsluga(t);
    case "zadanie": return widokZadanie(t);
    case "kontener": return widokKontener(t);
    case "maszyna": return widokMaszyna(t);
    case "sesja": return widokSesja(t);
    case "alarm": return widokAlarm(t);
    case "grupa": return widokGrupa(t);
    case "danaco-config": return widokZakladkiConfig(t);
    case "danaco-config-miejsce": return widokMiejscaConfig(t);
    case "danaco-config-edycja": return widokEdycjiConfig(t);
    case "pomoc": return widokPomoc(t);
    case "profil": return widokProfil();
    case "strony": return widokStrony();
    case "cel-strony": return widokCelStrony(t);
    case "dodaj-serwer": return widokDodajSerwer();
    case "poczta": return widokPoczta();
    case "poczta-konto": return widokKontaPoczty(t);
    case "poczta-domena": return widokDomenyPoczty(t);
    case "poczta-skrzynka": return widokSkrzynki(t);
    case "odwiedziny": return widokOdwiedziny(t);
    case "odwiedziny-wizyta": return widokWizytyOdwiedzin(t);
    case "pliki": return widokPliki(t);
    case "edycja": return widokEdycji(t);
    case "konfiguracja": return widokKonfiguracji(t);
    case "terminal": return widokTerminal(t);
    default: return widokBrak(t, t.serwer && !kolejnoscSerwerow().includes(t.serwer) ? "Serwera " + t.serwer + " nie ma w danych." : null);
  }
}
