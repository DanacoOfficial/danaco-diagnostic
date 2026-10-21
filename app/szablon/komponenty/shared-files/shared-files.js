import { CZAS, app } from "../../wspolne/stale.js";
import { bajty, dataGodzina } from "../../wspolne/formatowanie.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { adresEdycji, adresPlikow, zmienParametryAdresu } from "../../wspolne/trasy.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { blok } from "../blok/blok.js";
import { komunikat } from "../komunikat/komunikat.js";
import { moznaZmieniacSerwery } from "../serwery-dodawanie/serwery-dodawanie.js";
import { pobierzPlik, zapytaniePlikow } from "../eksplorator/eksplorator.js";
import {
  TRYBY_SZUKANIA, czyUlubiony, katalogPlikuWspolnego, komunikatWynikow, nazwaPlikuWspolnego, opisZawartosci, sprawdzPlikDoWyslania, stanKataloguWspolnego, stanZAdresu, trybPoprawny, zbiorUlubionych,
} from "./shared-files-model.js";

/* ---------- Repozytorium plików: wspólny magazyn plików Danaco (katalogi z ustawień usługi) ----------
   Przeglądanie robi eksplorator plików (linki), a ta strona dokłada stan katalogów, szukanie po nazwie i treści, ulubione i wysyłanie z limitem. */
const PW = {
  przeglad: null, trwa: false, blad: null, pobrano: false, komunikat: null, wysylanie: null, ulubione: null,
  szukaj: { tekst: "", tryb: "oba", katalog: "", wykonane: null, trwa: false, wynik: null, blad: null },
};

const INTRO = { h1: "Repozytorium plików", lead: "Wspólny magazyn plików Danaco: katalogi z ustawień, szukanie po nazwie i treści, wysyłanie, pobieranie i ulubione." };

function trasaTrwa() {
  return !!(app.trasa && app.trasa.widok === "shared-files");
}

async function pobierzPrzeglad() {
  if (PW.trwa) return;
  PW.trwa = true;
  const odp = await zapytaniePlikow("/api/shared-files/overview", {}, CZAS.limitStan * 8);
  PW.trwa = false;
  PW.pobrano = true;
  PW.przeglad = odp.ok ? odp.dane : PW.przeglad;
  PW.blad = odp.ok ? null : odp.blad || "Nie udało się odczytać repozytorium plików.";
  if (trasaTrwa()) odswiezWidok();
}

function odswiezPrzeglad() {
  PW.pobrano = false;
  PW.przeglad = null;
  pobierzPrzeglad();
  odswiezWidok();
}

async function wykonajSzukanie(tekst, katalog, tryb) {
  const s = PW.szukaj;
  s.trwa = true;
  s.blad = null;
  s.wykonane = tekst + "|" + katalog + "|" + tryb;
  odswiezWidok();
  const odp = await zapytaniePlikow("/api/shared-files/search", { zapytanie: tekst, katalog: katalog || null, tryb }, CZAS.limitStan * 12);
  s.trwa = false;
  s.wynik = odp.ok ? odp.dane : null;
  s.blad = odp.ok ? null : odp.blad || "Nie udało się przeszukać repozytorium.";
  if (trasaTrwa()) odswiezWidok();
}

function szukajWMagazynie() {
  const s = PW.szukaj;
  const tekst = (s.tekst || "").trim();
  if (!tekst) { s.blad = "Wpisz, czego szukać."; s.wynik = null; odswiezWidok(); return; }
  zmienParametryAdresu({ q: tekst.slice(0, 100), panel: s.katalog || null });
  wykonajSzukanie(tekst.slice(0, 100), s.katalog, trybPoprawny(s.tryb));
}

function wyczyscSzukanie() {
  Object.assign(PW.szukaj, { tekst: "", katalog: "", wykonane: null, wynik: null, blad: null });
  zmienParametryAdresu({ q: null, panel: null });
  odswiezWidok();
}

async function przelaczUlubiony(serwer, sciezka, ulubiony) {
  PW.ulubione = serwer + "|" + sciezka;
  odswiezWidok();
  const odp = await zapytaniePlikow("/api/shared-files/favorite", { serwer, sciezka, ulubiony });
  PW.ulubione = null;
  if (!odp.ok) PW.komunikat = { ok: false, tekst: odp.blad || "Nie udało się zmienić ulubionych." };
  else {
    const przeglad = await zapytaniePlikow("/api/shared-files/overview", {}, CZAS.limitStan * 8);
    if (przeglad.ok) PW.przeglad = przeglad.dane;
    PW.komunikat = { ok: true, tekst: ulubiony ? "Dodano do ulubionych: " + nazwaPlikuWspolnego(sciezka) + "." : "Usunięto z ulubionych: " + nazwaPlikuWspolnego(sciezka) + "." };
  }
  if (trasaTrwa()) odswiezWidok();
}

function wyslijDoMagazynu(serwer, katalog, idKatalogu, plik) {
  return new Promise((gotowe) => {
    const x = new XMLHttpRequest();
    const parametry = new URLSearchParams({ serwer, katalog, nazwa: plik.name, nadpisz: "0", wspolne: idKatalogu });
    x.open("POST", app.adres + "/api/pliki/wyslij?" + parametry.toString());
    if (app.sesja) x.setRequestHeader("Authorization", "Bearer " + app.sesja);
    x.setRequestHeader("Content-Type", "application/octet-stream");
    x.upload.onprogress = (e) => {
      if (!e.lengthComputable || !PW.wysylanie) return;
      PW.wysylanie.procent = Math.round((e.loaded / e.total) * 100);
      odswiezWidok();
    };
    x.onload = () => {
      let dane = null;
      try { dane = JSON.parse(x.responseText); } catch (_) { dane = null; }
      gotowe({ siec: true, status: x.status, dane });
    };
    x.onerror = () => gotowe({ siec: false, dane: null });
    x.send(plik);
  });
}

async function wyslijPlik(k, plik) {
  if (PW.wysylanie) return;
  const limit = PW.przeglad ? PW.przeglad.limit_wysylania_b : null;
  const sprawdzenie = sprawdzPlikDoWyslania(plik, limit);
  if (!sprawdzenie.ok) {
    PW.komunikat = { ok: false, tekst: sprawdzenie.tekst + (limit ? " Limit: " + bajty(limit) + "." : "") };
    odswiezWidok();
    return;
  }
  PW.komunikat = null;
  PW.wysylanie = { katalog: k.id, nazwa: plik.name, procent: 0 };
  odswiezWidok();
  const odp = await wyslijDoMagazynu(k.serwer, k.sciezka, k.id, plik);
  PW.wysylanie = null;
  if (odp.siec && odp.dane && odp.dane.ok === true) {
    PW.komunikat = { ok: true, tekst: "Wysłano plik " + plik.name + " do katalogu " + k.nazwa + "." };
    odswiezPrzeglad();
    return;
  }
  const kod = odp.dane && odp.dane.kod;
  PW.komunikat = {
    ok: false,
    tekst: kod === "istnieje" ? "W katalogu " + k.nazwa + " jest już plik o nazwie " + plik.name + ". Zmień nazwę pliku albo usuń istniejący w eksploratorze (nadpisywanie jest tu wyłączone)."
      : (odp.dane && odp.dane.komunikat) || "Nie udało się wysłać pliku.",
  };
  odswiezWidok();
}

/* ---------- Widok ---------- */
function plakietkaStanu(stan) {
  return h("span", { klasa: ["shared-files-stan", "shared-files-stan-" + stan.rodzaj] }, ikona(stan.rodzaj === "ok" ? "ok" : "uwaga"), stan.rodzaj === "ok" ? "Dostępny" : (stan.rodzaj === "brak" ? "Brak katalogu" : "Błąd odczytu"));
}

function kartaKatalogu(k) {
  const stan = stanKataloguWspolnego(k);
  const zawartosc = opisZawartosci(k);
  const wysyla = PW.wysylanie && PW.wysylanie.katalog === k.id;
  return h("li", { klasa: "shared-files-katalog", klucz: "katalog|" + k.id },
    h("div", { klasa: "shared-files-katalog-naglowek" }, h("h3", { klasa: "k-h3" }, k.nazwa), plakietkaStanu(stan)),
    h("p", { klasa: "shared-files-sciezka" }, k.serwer + " · ", h("code", null, k.sciezka)),
    stan.rodzaj !== "ok" ? h("p", { klasa: "przyciszone" }, stan.tekst) : null,
    zawartosc ? h("dl", { klasa: "shared-files-fakty" },
      h("div", null, h("dt", null, "Pliki"), h("dd", null, String(zawartosc.pliki))),
      h("div", null, h("dt", null, "Katalogi"), h("dd", null, String(zawartosc.katalogi))),
      h("div", null, h("dt", null, "Rozmiar plików"), h("dd", null, bajty(k.rozmiar))),
      k.zmieniono ? h("div", null, h("dt", null, "Ostatnia zmiana"), h("dd", null, dataGodzina(k.zmieniono))) : null) : null,
    h("p", { klasa: "przycisk-rzad" },
      stan.rodzaj === "ok" ? h("a", { klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", href: adresPlikow(k.serwer, k.sciezka) }, "Przeglądaj") : null,
      stan.rodzaj === "ok" ? h("label", { klasa: ["przycisk okno-przycisk przycisk-maly", wysyla ? "shared-files-nieaktywny" : null], tabindex: "0", onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.currentTarget.querySelector("input").click(); } } },
        wysyla ? "Wysyłam " + PW.wysylanie.procent + " %…" : "Wyślij plik",
        h("input", { type: "file", hidden: true, disabled: PW.wysylanie ? true : null, "aria-label": "Wybierz plik do wysłania do katalogu " + k.nazwa,
          onchange: (e) => { const plik = (e.target.files || [])[0]; e.target.value = ""; if (plik) wyslijPlik(k, plik); } })) : null),
    wysyla ? h("progress", { max: "100", value: String(PW.wysylanie.procent), "aria-label": "Postęp wysyłania pliku " + PW.wysylanie.nazwa }) : null);
}

function przyciskUlubionego(serwer, sciezka, ulubiony, nazwa) {
  const trwa = PW.ulubione === serwer + "|" + sciezka;
  return h("button", {
    type: "button", klasa: ["przycisk okno-przycisk przycisk-obrys przycisk-maly", ulubiony ? "shared-files-ulubiony" : null], "aria-pressed": ulubiony ? "true" : "false", disabled: trwa ? true : null,
    opis: ulubiony ? "Usuwa " + nazwa + " z ulubionych." : "Dodaje " + nazwa + " do ulubionych.", onclick: () => przelaczUlubiony(serwer, sciezka, !ulubiony),
  }, ulubiony ? "★ Ulubiony" : "☆ Do ulubionych");
}

function wynikSzukania(w, ulubione) {
  const katalog = w.typ === "katalog" ? w.sciezka : katalogPlikuWspolnego(w.sciezka);
  const otworz = w.typ === "katalog" ? adresPlikow(w.serwer, w.sciezka) : adresPlikow(w.serwer, katalog, { plik: w.nazwa });
  return h("li", { klasa: "shared-files-wynik", klucz: "wynik|" + w.serwer + "|" + w.sciezka },
    h("div", { klasa: "shared-files-wynik-glowa" },
      h("a", { href: otworz, klasa: "shared-files-wynik-nazwa" }, w.typ === "katalog" ? w.nazwa + "/" : w.nazwa),
      h("span", { klasa: "przyciszone" }, w.typ === "katalog" ? "katalog" : bajty(w.rozmiar), " · ", dataGodzina(w.zmieniono) || "", " · dopasowanie: ", w.dopasowanie.map((d) => (d === "nazwa" ? "nazwa" : "treść")).join(" i "))),
    h("p", { klasa: "shared-files-sciezka" }, w.serwer + " · ", h("code", null, w.sciezka)),
    Array.isArray(w.fragmenty) && w.fragmenty.length ? h("ul", { klasa: "shared-files-fragmenty", "aria-label": "Fragmenty pasujące do zapytania" },
      w.fragmenty.map((f, i) => h("li", { klucz: "fragment|" + w.sciezka + "|" + i }, h("span", { klasa: "shared-files-wiersz" }, "wiersz " + f.wiersz), " ", h("code", null, f.tekst)))) : null,
    h("p", { klasa: "przycisk-rzad" },
      w.typ === "plik" ? h("a", { klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", href: adresEdycji(w.serwer, w.sciezka) }, "Otwórz w edytorze") : null,
      w.typ === "plik" ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => pobierzPlik(w.serwer, w.sciezka) }, "Pobierz") : null,
      przyciskUlubionego(w.serwer, w.sciezka, czyUlubiony(ulubione, w.serwer, w.sciezka), w.nazwa)));
}

function blokSzukania(przeglad) {
  const s = PW.szukaj;
  const katalogi = przeglad.katalogi;
  const ulubione = zbiorUlubionych(przeglad.ulubione);
  const opis = komunikatWynikow(s.wynik);
  return blok({ klucz: "shared-files-szukaj", tytul: "Szukaj w repozytorium", podtytul: "Po nazwie pliku i po treści plików tekstowych (do 1 MiB każdy)." },
    h("form", { klasa: "shared-files-formularz", novalidate: true, onsubmit: (e) => { e.preventDefault(); szukajWMagazynie(); } },
      h("div", { klasa: "pole" }, h("label", { for: "shared-files-search-tekst" }, "Szukany tekst"),
        h("input", { type: "search", id: "shared-files-search-tekst", name: "q", maxlength: "100", autocomplete: "off", wartosc: s.tekst, oninput: (e) => { s.tekst = e.target.value; } })),
      h("div", { klasa: "pole" }, h("label", { for: "shared-files-search-tryb" }, "Gdzie szukać"),
        h("select", { id: "shared-files-search-tryb", name: "tryb", onchange: (e) => { s.tryb = e.target.value; } },
          TRYBY_SZUKANIA.map(([wartosc, etykieta]) => h("option", { value: wartosc, selected: s.tryb === wartosc ? true : null }, etykieta)))),
      katalogi.length > 1 ? h("div", { klasa: "pole" }, h("label", { for: "shared-files-search-katalog" }, "Katalog"),
        h("select", { id: "shared-files-search-katalog", name: "panel", onchange: (e) => { s.katalog = e.target.value; } },
          h("option", { value: "", selected: s.katalog === "" ? true : null }, "Wszystkie katalogi"),
          katalogi.map((k) => h("option", { value: k.id, selected: s.katalog === k.id ? true : null }, k.nazwa)))) : null,
      h("p", { klasa: "przycisk-rzad shared-files-formularz-akcje" },
        h("button", { type: "submit", klasa: "przycisk okno-przycisk", id: "shared-files-search-przycisk", disabled: s.trwa ? true : null }, ikona("lupa"), s.trwa ? "Szukam…" : "Szukaj"),
        s.wynik || s.blad || s.wykonane ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", onclick: wyczyscSzukanie }, "Wyczyść wyniki") : null)),
    s.blad ? h("p", { klasa: "pole-blad", rola: "alert", klucz: "shared-files-search-blad" }, ikona("krytyczne"), h("span", null, s.blad)) : null,
    s.trwa ? h("p", { klasa: "ladowanie", rola: "status", klucz: "shared-files-search-trwa" }, h("span", { klasa: "ladowanie-kolko" }), "Przeszukuję katalogi…") : null,
    opis ? h("p", { klasa: "shared-files-opis-wynikow", rola: "status", klucz: "shared-files-search-opis" }, opis) : null,
    s.wynik && s.wynik.wyniki.length ? h("ul", { klasa: "shared-files-wyniki", "aria-label": "Wyniki szukania" }, s.wynik.wyniki.map((w) => wynikSzukania(w, ulubione))) : null);
}

function blokUlubionych(przeglad) {
  const lista = przeglad.ulubione || [];
  return blok({ klucz: "shared-files-ulubione", tytul: "Ulubione", podtytul: "Pliki i katalogi oznaczone gwiazdką; lista jest wspólna dla wszystkich urządzeń." },
    lista.length === 0 ? h("p", { klasa: "przyciszone", klucz: "shared-files-ulubione-pusto" }, "Nie masz jeszcze ulubionych. Znajdź plik wyszukiwarką i dodaj go do ulubionych.")
      : h("ul", { klasa: "shared-files-wyniki", "aria-label": "Ulubione pliki" }, lista.map((u) => h("li", { klasa: "shared-files-wynik", klucz: "ulubiony|" + u.serwer + "|" + u.sciezka },
        h("div", { klasa: "shared-files-wynik-glowa" },
          u.istnieje === false ? h("span", { klasa: "shared-files-wynik-nazwa shared-files-brak" }, u.nazwa) : h("a", { klasa: "shared-files-wynik-nazwa", href: u.typ === "katalog" ? adresPlikow(u.serwer, u.sciezka) : adresPlikow(u.serwer, katalogPlikuWspolnego(u.sciezka), { plik: u.nazwa }) }, u.typ === "katalog" ? u.nazwa + "/" : u.nazwa),
          h("span", { klasa: "przyciszone" }, u.istnieje === false ? "nie ma już na serwerze" : (u.istnieje === null ? "stan nieznany (serwer nie odpowiada)" : [u.typ === "katalog" ? "katalog" : bajty(u.rozmiar), " · ", dataGodzina(u.zmieniono) || ""]))),
        h("p", { klasa: "shared-files-sciezka" }, u.serwer + " · ", h("code", null, u.sciezka)),
        h("p", { klasa: "przycisk-rzad" },
          u.istnieje !== false && u.typ === "plik" ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => pobierzPlik(u.serwer, u.sciezka) }, "Pobierz") : null,
          przyciskUlubionego(u.serwer, u.sciezka, true, u.nazwa))))));
}

export function sharedFilesView(t) {
  const baza = Object.assign({ tytul: INTRO.h1, kicker: "Pliki" }, INTRO, { refresh: () => odswiezPrzeglad() });
  if (!moznaZmieniacSerwery()) return Object.assign(baza, { tresc: [komunikat("info", "Repozytorium plików jest dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  if (!PW.pobrano && !PW.trwa) pobierzPrzeglad();
  if (!PW.przeglad) {
    return Object.assign(baza, { tresc: [PW.blad
      ? h("div", { klucz: "shared-files-blad" }, komunikat("krytyczne", PW.blad, h("p", { klasa: "przycisk-rzad" }, h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-maly", onclick: () => odswiezPrzeglad() }, "Spróbuj ponownie"))))
      : h("p", { klasa: "ladowanie", rola: "status", klucz: "shared-files-ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Wczytuję repozytorium plików…")] });
  }
  const przeglad = PW.przeglad;
  // Zapytanie z adresu (`?q=` i `?panel=`) jest wykonywane raz po wejściu na stronę albo po zmianie adresu.
  const zAdresu = stanZAdresu(t.parametry, przeglad.katalogi);
  if (zAdresu.tekst && !PW.szukaj.trwa && PW.szukaj.wykonane !== zAdresu.tekst + "|" + zAdresu.katalog + "|" + trybPoprawny(PW.szukaj.tryb)) {
    Object.assign(PW.szukaj, { tekst: zAdresu.tekst, katalog: zAdresu.katalog });
    queueMicrotask(() => wykonajSzukanie(zAdresu.tekst, zAdresu.katalog, trybPoprawny(PW.szukaj.tryb)));
    PW.szukaj.wykonane = zAdresu.tekst + "|" + zAdresu.katalog + "|" + trybPoprawny(PW.szukaj.tryb);
  }
  const komunikatStrony = PW.komunikat ? h("p", { klasa: PW.komunikat.ok ? "okno-sukces" : "pole-blad", rola: PW.komunikat.ok ? "status" : "alert", klucz: "shared-files-komunikat" },
    ikona(PW.komunikat.ok ? "ok" : "krytyczne"), h("span", null, PW.komunikat.tekst)) : null;
  return Object.assign(baza, {
    tresc: [
      komunikatStrony,
      blok({ klucz: "shared-files-katalogi", tytul: "Katalogi", podtytul: "Limit wysyłanego pliku: " + bajty(przeglad.limit_wysylania_b) + ". Wysyłanie nie nadpisuje istniejących plików." },
        przeglad.katalogi.length ? h("ul", { klasa: "shared-files-katalogi", "aria-label": "Katalogi repozytorium plików" }, przeglad.katalogi.map(kartaKatalogu))
          : h("p", { klasa: "przyciszone" }, "W ustawieniach nie ma żadnego katalogu repozytorium plików (pole pliki_wspolne.katalogi).")),
      przeglad.katalogi.length ? blokSzukania(przeglad) : null,
      blokUlubionych(przeglad),
    ],
  });
}
