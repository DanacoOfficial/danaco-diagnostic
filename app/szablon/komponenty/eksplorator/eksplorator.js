import { CZAS, app } from "../../wspolne/stale.js";
import { bajty, dataGodzina, ilosc, tablica } from "../../wspolne/formatowanie.js";
import { h, id, ikona } from "../../wspolne/drzewo-dom.js";
import {
  MAKS_DLUGOSC_NAZWY_PLIKU,
  MAKS_DLUGOSC_SCIEZKI,
  adresEdycji,
  adresObszaru,
  adresPlikow,
  adresPulpitu,
  adresSerwera,
  parametrPoprawny,
  sciezkaPoprawna,
} from "../../wspolne/trasy.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { oglos } from "../powiadomienie/powiadomienie.js";
import { poleTekstowe, poleWyboru } from "../../wspolne/zarzadzanie.js";
import { moznaZmieniacSerwery } from "../serwery-dodawanie/serwery-dodawanie.js";
import { szkicDoPrzywrocenia } from "../edytor/edytor.js";
import { CZAS_KOPIOWANIA_MS, CZAS_PAKOWANIA_MS, otworzUprawnienia, otworzWlasciwosci } from "../wlasciwosci/wlasciwosci.js";
import { infoKopia, otworzPrzywracanie } from "../przywracanie-kopii/przywracanie-kopii.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi } from "../okno-naprawy/okno-naprawy.js";
import { wylogujLokalnie } from "../logowanie/logowanie.js";
import { zadanieJson } from "../../wspolne/komunikacja.js";

/* ---------- Eksplorator plików ---------- */
export function rodzicSciezki(s) {
  const i = s.lastIndexOf("/");
  return i <= 0 ? "/" : s.slice(0, i);
}

export function polaczSciezke(katalog, nazwa) {
  return (katalog === "/" ? "" : katalog) + "/" + nazwa;
}

function bladApi(r) {
  if (r.siec && r.dane && r.dane.kod === "sesja-wygasla") { wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]); return null; }
  return bladZOdpowiedzi(r).komunikat;
}

export async function zapytaniePlikow(sciezkaApi, cialo, limit) {
  const r = await zadanieJson(app.adres, sciezkaApi, { metoda: "POST", cialo, limit: limit || CZAS.limitAkcja });
  return r.siec && r.dane && r.dane.ok === true ? { ok: true, dane: r.dane } : { ok: false, blad: bladApi(r), kod: r.dane && r.dane.kod };
}

async function pobierzListe(serwer, sciezka) {
  const pl = app.pliki;
  const klucz = serwer + "|" + sciezka;
  if (pl.trwa === klucz) return;
  pl.trwa = klucz;
  const w = await zapytaniePlikow("/api/pliki/lista", { serwer, sciezka }, CZAS.limitStan * 5);
  if (pl.trwa !== klucz) return;
  pl.trwa = false;
  pl.klucz = klucz;
  pl.dane = w.ok ? w.dane : null;
  pl.blad = w.ok ? null : w.blad;
  if (app.trasa && app.trasa.widok === "pliki") odswiezWidok();
}

export function odswiezListe() {
  const t = app.trasa;
  if (t && t.widok === "pliki") pobierzListe(t.serwer, t.sciezka);
}

async function dzialaniePliku(klucz, sciezkaApi, cialo, sukces) {
  const pl = app.pliki;
  if (pl.zajete) return;
  pl.zajete = klucz;
  pl.komunikat = null;
  odswiezWidok();
  const w = await zapytaniePlikow(sciezkaApi, cialo);
  pl.zajete = null;
  if (w.ok) {
    pl.zmianaNazwy = null; pl.usuwany = null; pl.nowy = null;
    pl.komunikat = sukces ? { ok: true, tekst: sukces } : null;
    odswiezListe();
  } else if (w.blad) pl.komunikat = { ok: false, tekst: w.blad };
  odswiezWidok();
}

export async function pobierzPlik(serwer, sciezka) {
  const w = await zapytaniePlikow("/api/pliki/pobierz", { serwer, sciezka });
  if (!w.ok) { if (w.blad) { app.pliki.komunikat = { ok: false, tekst: w.blad }; odswiezWidok(); } return; }
  const a = document.createElement("a");
  a.href = app.adres + "/api/pliki/plik?t=" + encodeURIComponent(w.dane.token);
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

function wyslijJeden(serwer, katalog, plik, nadpisz) {
  return new Promise((gotowe) => {
    const x = new XMLHttpRequest();
    const parametry = new URLSearchParams({ serwer, katalog, nazwa: plik.name, nadpisz: nadpisz ? "1" : "0" });
    x.open("POST", app.adres + "/api/pliki/wyslij?" + parametry.toString());
    if (app.sesja) x.setRequestHeader("Authorization", "Bearer " + app.sesja);
    x.setRequestHeader("Content-Type", "application/octet-stream");
    x.upload.onprogress = (e) => {
      if (!e.lengthComputable || !app.pliki.wysylanie) return;
      app.pliki.wysylanie.procent = Math.round((e.loaded / e.total) * 100);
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

async function wyslijPliki(serwer, katalog, pliki, nadpisz) {
  const pl = app.pliki;
  if (pl.wysylanie || !pliki.length) return;
  pl.komunikat = null;
  pl.zastap = null;
  const wyslane = [];
  for (const [i, plik] of pliki.entries()) {
    pl.wysylanie = { nazwa: plik.name, procent: 0, numer: i + 1, razem: pliki.length };
    odswiezWidok();
    const r = await wyslijJeden(serwer, katalog, plik, nadpisz);
    if (r.siec && r.dane && r.dane.ok === true) { wyslane.push(plik.name); continue; }
    pl.wysylanie = null;
    if (r.dane && r.dane.kod === "istnieje") pl.zastap = { serwer, katalog, pliki: pliki.slice(i) };
    const blad = bladApi(r);
    if (blad) pl.komunikat = { ok: false, tekst: blad };
    odswiezListe();
    odswiezWidok();
    return;
  }
  pl.wysylanie = null;
  pl.komunikat = { ok: true, tekst: wyslane.length === 1 ? "Wysłano " + wyslane[0] + "." : "Wysłano pliki: " + wyslane.length + "." };
  odswiezListe();
  odswiezWidok();
}

function okruszkiSciezki(serwer, sciezka) {
  const czesci = sciezka.split("/").filter(Boolean);
  const linki = [h("a", { href: adresPlikow(serwer, "/"), klucz: "okr|/" }, "/")];
  let biezaca = "";
  czesci.forEach((c, i) => {
    biezaca += "/" + c;
    if (i > 0) linki.push(h("span", { klasa: "eksplorator-sciezka-separator", "aria-hidden": "true", klucz: "okr-sep|" + biezaca }, "/"));
    linki.push(i === czesci.length - 1 ? h("span", { klucz: "okr|" + biezaca, "aria-current": "page" }, c) : h("a", { href: adresPlikow(serwer, biezaca), klucz: "okr|" + biezaca }, c));
  });
  return h("nav", { klasa: "eksplorator-sciezka", "aria-label": "Ścieżka katalogu na serwerze", klucz: "sciezka-plikow" }, linki);
}

export function bladKopii(tekst) {
  if (!tekst) return "";
  return /snapshot overflow/i.test(tekst) ? "Zabrakło miejsca na migawkę dysku w trakcie kopiowania." : tekst;
}

function polePlikow(klucz, wartosc, zmiana, zatwierdz, anuluj, etykieta) {
  return h("input", { type: "text", klasa: "pole-plikow", klucz, wartosc, "aria-label": etykieta, placeholder: etykieta, spellcheck: "false", autocapitalize: "off", autocomplete: "off",
    oninput: (e) => zmiana(e.target.value),
    onkeydown: (e) => { if (e.key === "Enter") { e.preventDefault(); zatwierdz(); } else if (e.key === "Escape") { e.preventDefault(); anuluj(); } } });
}

const ROZSZERZENIA_BINARNE = /\.(png|jpe?g|gif|webp|avif|bmp|ico|pdf|zip|gz|tgz|xz|bz2|zst|7z|rar|tar|deb|rpm|iso|img|bin|exe|dll|so|o|a|mp3|mp4|mkv|avi|mov|wav|flac|ogg|woff2?|ttf|otf|sqlite3?|db|class|jar|pyc|wasm)$/i;

export const LIMIT_EDYCJI_B = 2 * 1024 * 1024;

function mozeBycEdytowany(w) {
  if (w.typ !== "plik" && !(w.typ === "dowiazanie" && !w.cel_katalog)) return false;
  if (ROZSZERZENIA_BINARNE.test(w.nazwa)) return false;
  return w.typ === "dowiazanie" || !Number.isFinite(w.rozmiar) || w.rozmiar <= LIMIT_EDYCJI_B;
}

function przyciskWlasciwosciWiersza(t, w, tylkoOdczyt) {
  return h("button", { type: "button", klasa: "link-akcji", klucz: "wlasciwosci", "aria-label": "Właściwości " + w.nazwa, onclick: () => otworzWlasciwosci(t.serwer, t.sciezka, [w.nazwa], "ogolne", tylkoOdczyt) }, "Właściwości");
}

function mozeBycPrzywrocony(t, w) {
  const kopia = app.pliki.dane && app.pliki.dane.kopia;
  return !!kopia && t.sciezka !== kopia.katalog && (w.typ === "plik" || w.typ === "katalog" || w.typ === "dowiazanie");
}

const OSTRZEZENIE_POZA_KOSZEM = "Ten wpis nie trafi do kosza na tym serwerze: usunięcie jest trwałe i nie da się go cofnąć.";
const OSTRZEZENIE_WPISU_KRYTYCZNEGO = "Wpis krytyczny dla serwera (katalog systemowy albo usług Danaco): usunięcie lub zmiana nazwy może uszkodzić system albo zatrzymać usługi.";
const OSTRZEZENIE_ZASTAPIENIA_KRYTYCZNEGO = "Wpis krytyczny dla serwera (katalog systemowy albo usług Danaco): zastąpienie wysłanym plikiem może uszkodzić system albo zatrzymać usługi.";

/* Usuwanie, przenoszenie albo zastępowanie wpisów krytycznych dla serwera: strona pokazuje opis skutku, a właściciel zatwierdza przyciskiem,
   bez dodatkowej blokady (zasada: potwierdzenie bez blokad). */
function ostrzezenieKrytycznych(wpisy) {
  const krytyczne = wpisy.filter((w) => w.krytyczny);
  return krytyczne.length ? h("span", { klasa: "tabela-plikow-krytyczny", klucz: "krytyczne-zaznaczone", rola: "alert" }, ikona("uwaga"),
    krytyczne.length + " z zaznaczonych (" + krytyczne.slice(0, 3).map((w) => w.nazwa).join(", ") + (krytyczne.length > 3 ? " i inne" : "") + "): " + OSTRZEZENIE_WPISU_KRYTYCZNEGO) : null;
}

/* Wpis, którego nazwa ma bajty spoza UTF-8: usługa pokazuje je jako „�”, więc nie da się go wskazać w żądaniu. Wiersz jest tylko informacją. */
function wierszNieczytelny(t, w, numer) {
  const katalogowy = w.typ === "katalog" || (w.typ === "dowiazanie" && w.cel_katalog);
  return h("tr", { klucz: "nieczytelny|" + numer },
    h("td", { klasa: "tabela-plikow-kol-wybor" }),
    h("td", { klasa: "tabela-plikow-kol-nazwa" },
      h("span", { klasa: "tabela-plikow-nazwa", klucz: "nazwa" }, ikona(w.typ === "dowiazanie" ? "dowiazanie" : (katalogowy ? "katalog" : "plik")), h("span", null, w.nazwa)),
      h("span", { klasa: "tabela-plikow-cel-dowiazania" }, "Nazwa zawiera bajty spoza UTF-8, więc strona nie może jej otworzyć ani zmienić. Użyj terminala.")),
    h("td", { klasa: "tabela-plikow-kol-liczba" }, w.typ === "plik" ? bajty(w.rozmiar) : ""),
    h("td", { klasa: "tabela-plikow-kol-data" }, dataGodzina(w.zmieniono) || "—"),
    h("td", { klasa: "tabela-plikow-kol-prawa", opis: "Prawa dostępu: " + w.prawa + ", grupa " + w.grupa + "." }, w.wlasciciel),
    h("td", { klasa: "tabela-plikow-kol-akcje" }));
}

function wierszPliku(t, w, tylkoOdczyt, numer) {
  const pl = app.pliki;
  if (w.nieczytelna) return wierszNieczytelny(t, w, numer);
  const sciezka = polaczSciezke(t.sciezka, w.nazwa);
  const katalogowy = w.typ === "katalog" || (w.typ === "dowiazanie" && w.cel_katalog);
  const ik = w.typ === "dowiazanie" ? "dowiazanie" : (katalogowy ? "katalog" : "plik");
  let nazwa;
  if (!tylkoOdczyt && pl.zmianaNazwy && pl.zmianaNazwy.nazwa === w.nazwa) {
    const zatwierdz = () => dzialaniePliku("nazwa|" + w.nazwa, "/api/pliki/nazwa", { serwer: t.serwer, sciezka, nowa: pl.zmianaNazwy.nowa.trim() }, "Zmieniono nazwę.");
    nazwa = h("span", { klasa: "przycisk-rzad", klucz: "nazwa-edycja" },
      polePlikow("nowa-nazwa|" + w.nazwa, pl.zmianaNazwy.nowa, (v) => { pl.zmianaNazwy.nowa = v; }, zatwierdz, () => { pl.zmianaNazwy = null; odswiezWidok(); }, "Nowa nazwa"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-maly", onclick: zatwierdz }, "Zapisz"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => { pl.zmianaNazwy = null; odswiezWidok(); } }, "Anuluj"),
      w.krytyczny ? h("span", { klasa: "tabela-plikow-krytyczny", klucz: "krytyczny-nazwa", rola: "alert" }, ikona("uwaga"), OSTRZEZENIE_WPISU_KRYTYCZNEGO) : null);
  } else if (katalogowy) {
    nazwa = h("a", { href: adresPlikow(t.serwer, sciezka), klasa: "tabela-plikow-nazwa", klucz: "nazwa" }, ikona(ik), h("span", null, w.nazwa));
  } else if (w.typ === "plik" || w.typ === "dowiazanie") {
    nazwa = h("a", { href: adresEdycji(t.serwer, sciezka), klasa: "tabela-plikow-nazwa", klucz: "nazwa" }, ikona(ik), h("span", null, w.nazwa));
  } else {
    nazwa = h("span", { klasa: "tabela-plikow-nazwa", klucz: "nazwa" }, ikona(ik), h("span", null, w.nazwa));
  }
  let akcje;
  if (tylkoOdczyt) {
    akcje = h("span", { klasa: "tabela-plikow-akcje", klucz: "akcje" },
      mozeBycEdytowany(w) ? h("a", { href: adresEdycji(t.serwer, sciezka), klasa: "link-akcji", "aria-label": "Podgląd " + w.nazwa }, "Podgląd") : null,
      w.typ === "plik" ? h("button", { type: "button", klasa: "link-akcji", onclick: () => pobierzPlik(t.serwer, sciezka) }, "Pobierz") : null,
      przyciskWlasciwosciWiersza(t, w, true),
      mozeBycPrzywrocony(t, w) ? h("button", { type: "button", klasa: "link-akcji", klucz: "przywroc", "aria-label": "Przywróć " + w.nazwa, onclick: () => otworzPrzywracanie(t.serwer, sciezka, pl.dane.kopia) }, "Przywróć") : null);
  } else if (pl.usuwany === w.nazwa) {
    const trwale = pl.bezKosza === w.nazwa || w.poza_koszem === true;
    akcje = h("span", { klasa: "przycisk-rzad", klucz: "akcje-usun" + (trwale ? "-trwale" : "") },
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-niebezpieczny przycisk-maly", disabled: pl.zajete ? true : null,
        onclick: () => usunPlik(t, w.nazwa, trwale) }, pl.zajete ? "Usuwam…" : (trwale ? "Usuń trwale" : "Usuń")),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => { pl.usuwany = null; pl.bezKosza = null; odswiezWidok(); } }, "Anuluj"),
      trwale ? h("span", { klasa: "tabela-plikow-krytyczny", klucz: "poza-koszem-usun", rola: "alert" }, ikona("uwaga"), OSTRZEZENIE_POZA_KOSZEM) : null,
      w.krytyczny ? h("span", { klasa: "tabela-plikow-krytyczny", klucz: "krytyczny-usun", rola: "alert" }, ikona("uwaga"), OSTRZEZENIE_WPISU_KRYTYCZNEGO) : null);
  } else {
    akcje = h("span", { klasa: "tabela-plikow-akcje", klucz: "akcje" },
      mozeBycEdytowany(w) ? h("a", { href: adresEdycji(t.serwer, sciezka), klasa: "link-akcji", "aria-label": "Edytuj " + w.nazwa }, "Edytuj") : null,
      w.typ === "plik" ? h("button", { type: "button", klasa: "link-akcji", onclick: () => pobierzPlik(t.serwer, sciezka) }, "Pobierz") : null,
      przyciskWlasciwosciWiersza(t, w, false),
      w.typ === "plik" || w.typ === "katalog" ? h("button", { type: "button", klasa: "link-akcji", klucz: "uprawnienia", onclick: () => otworzUprawnienia(t.serwer, t.sciezka, [w.nazwa]) }, "Uprawnienia") : null,
      h("button", { type: "button", klasa: "link-akcji", onclick: () => { pl.zmianaNazwy = { nazwa: w.nazwa, nowa: w.nazwa }; pl.usuwany = null; odswiezWidok(); } }, "Zmień nazwę"),
      h("button", { type: "button", klasa: "link-akcji link-akcji-niebezpieczny", onclick: () => { pl.usuwany = w.nazwa; pl.zmianaNazwy = null; odswiezWidok(); } }, "Usuń"));
  }
  return h("tr", { klucz: "plik|" + w.nazwa, klasa: pl.zaznaczone.has(w.nazwa) ? "tabela-plikow-zaznaczony" : null },
    h("td", { klasa: "tabela-plikow-kol-wybor" }, h("input", { type: "checkbox", klucz: "wybor|" + w.nazwa, "aria-label": "Zaznacz " + w.nazwa, checked: pl.zaznaczone.has(w.nazwa) ? true : null,
      onchange: (e) => { if (e.target.checked) pl.zaznaczone.add(w.nazwa); else pl.zaznaczone.delete(w.nazwa); odswiezWidok(); } })),
    h("td", { klasa: "tabela-plikow-kol-nazwa" }, nazwa, w.typ === "dowiazanie" && w.cel ? h("span", { klasa: "tabela-plikow-cel-dowiazania" }, "→ " + w.cel) : null),
    h("td", { klasa: "tabela-plikow-kol-liczba" }, w.typ === "plik" ? bajty(w.rozmiar) : ""),
    h("td", { klasa: "tabela-plikow-kol-data" }, dataGodzina(w.zmieniono) || "—"),
    h("td", { klasa: "tabela-plikow-kol-prawa", opis: "Prawa dostępu: " + w.prawa + ", grupa " + w.grupa + "." }, w.wlasciciel),
    h("td", { klasa: "tabela-plikow-kol-akcje" }, akcje));
}

export function widokPliki(t) {
  const pl = app.pliki;
  const klucz = t.serwer + "|" + t.sciezka;
  const okr = [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: t.serwer, adres: adresSerwera(t.serwer) }, { tekst: "Pliki" }];
  const baza = { tytul: "Pliki · " + t.serwer, okruszki: okr, kicker: t.serwer, h1: "Pliki", lead: null };
  if (!moznaZmieniacSerwery()) return Object.assign(baza, { tresc: [komunikat("info", "Pliki są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  if (pl.klucz !== klucz) {
    if (pl.klucz && pl.klucz.split("|")[0] !== t.serwer) pl.komunikat = null;
    pl.zmianaNazwy = null; pl.usuwany = null; pl.nowy = null; pl.zastap = null; pl.przejdz = null;
    pl.zaznaczone = new Set(); pl.usuwanieZaznaczonych = false; pl.szukanie = { wzor: "", trwa: false, wynik: null, blad: null }; pl.zbiorcza = null;
    if (pl.trwa !== klucz) pobierzListe(t.serwer, t.sciezka);
  }
  const d = pl.klucz === klucz ? pl.dane : null;
  zaznaczPlikZAdresu(t, d, klucz);
  const tylkoOdczyt = !!(d && (d.kosz || d.kopia));
  const przejdz = () => {
    const cel = (pl.przejdz || "").trim();
    if (cel.startsWith("/")) { pl.przejdz = null; pl.komunikat = null; location.hash = adresPlikow(t.serwer, cel.replace(/\/+$/, "") || "/"); }
    else { pl.komunikat = { ok: false, tekst: cel ? "Podaj ścieżkę bezwzględną, czyli zaczynającą się od ukośnika, np. /var/log." : "Wpisz ścieżkę katalogu, np. /var/log." }; odswiezWidok(); }
  };
  const pasek = h("div", { klasa: "eksplorator-pasek", klucz: "pasek-plikow|" + klucz },
    okruszkiSciezki(t.serwer, t.sciezka),
    h("span", { klasa: "przycisk-rzad", klucz: "narzedzia" },
      t.sciezka !== "/" ? h("a", { klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", href: adresPlikow(t.serwer, rodzicSciezki(t.sciezka)), klucz: "wyzej" }, "W górę") : null,
      h("a", { klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", href: adresObszaru(t.serwer, "kosz"), klucz: "kosz" }, "Kosz"),
      tylkoOdczyt ? null : h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "nowy-katalog", onclick: () => { pl.nowy = { rodzaj: "katalog", nazwa: "" }; odswiezWidok(); } }, ikona("plus"), "Nowy katalog"),
      tylkoOdczyt ? null : h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "nowy-plik", onclick: () => { pl.nowy = { rodzaj: "plik", nazwa: "" }; odswiezWidok(); } }, ikona("plus"), "Nowy plik"),
      tylkoOdczyt ? null : h("label", { klasa: "przycisk okno-przycisk przycisk-maly", klucz: "wyslij", tabindex: "0", onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.currentTarget.querySelector("input").click(); } } },
        "Wyślij pliki", h("input", { type: "file", multiple: true, hidden: true, klucz: "wyslij-pole|" + klucz, onchange: (e) => { const f = Array.from(e.target.files || []); e.target.value = ""; wyslijPliki(t.serwer, t.sciezka, f, false); } })),
      h("button", { type: "button", klasa: "przycisk-ikona", klucz: "odswiez", etykieta: "Odśwież", onclick: () => pobierzListe(t.serwer, t.sciezka) }, ikona("odswiez"))));
  const sz = pl.szukanie;
  const szukaj = () => szukajPlikow(t.serwer, t.sciezka);
  const szukanie = h("div", { klasa: "przycisk-rzad eksplorator-idz-do", klucz: "szukanie" },
    polePlikow("szukaj-pole|" + klucz, sz.wzor, (v) => { sz.wzor = v; }, szukaj, () => { pl.szukanie = { wzor: "", trwa: false, wynik: null, blad: null }; odswiezWidok(); }, "Szukaj w tym katalogu"),
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", disabled: sz.trwa ? true : null, onclick: szukaj }, ikona("lupa"), sz.trwa ? "Szukam…" : "Szukaj"),
    sz.wynik || sz.blad ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => { pl.szukanie = { wzor: "", trwa: false, wynik: null, blad: null }; odswiezWidok(); } }, "Wyczyść wyniki") : null);
  const zaznaczone = d ? d.wpisy.filter((w) => pl.zaznaczone.has(w.nazwa)) : [];
  const pasekZaznaczonych = zaznaczone.length ? [h("div", { klasa: "przycisk-rzad eksplorator-pasek-zaznaczonych", klucz: "zaznaczone", rola: "region", "aria-label": "Zaznaczone pliki" },
    h("strong", null, "Zaznaczono: " + zaznaczone.length),
    pl.usuwanieZaznaczonych && !tylkoOdczyt
      ? [h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-niebezpieczny przycisk-maly", disabled: pl.zajete ? true : null, onclick: () => usunZaznaczone(t.serwer, t.sciezka, zaznaczone) }, pl.zajete ? "Usuwam…" : "Usuń zaznaczone (" + zaznaczone.length + ")" + (zaznaczone.some((w) => w.poza_koszem === true) ? " trwale" : "")),
        h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => { pl.usuwanieZaznaczonych = false; odswiezWidok(); } }, "Anuluj"),
        zaznaczone.some((w) => w.poza_koszem === true)
          ? h("span", { klasa: "tabela-plikow-krytyczny", klucz: "poza-koszem-zaznaczone", rola: "alert" }, ikona("uwaga"),
            zaznaczone.filter((w) => w.poza_koszem === true).length + " z zaznaczonych nie trafi do kosza na tym serwerze: zostanie usuniętych trwale, bez możliwości cofnięcia.")
          : null,
        ostrzezenieKrytycznych(zaznaczone)]
      : [zaznaczone.length === 1 && mozeBycEdytowany(zaznaczone[0]) ? h("a", { klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", href: adresEdycji(t.serwer, polaczSciezke(t.sciezka, zaznaczone[0].nazwa)) }, tylkoOdczyt ? "Podgląd" : "Edytuj") : null,
        zaznaczone.length === 1 ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "wlasciwosci-zaznaczonego", onclick: () => otworzWlasciwosci(t.serwer, t.sciezka, [zaznaczone[0].nazwa], "ogolne", tylkoOdczyt) }, "Właściwości") : null,
        zaznaczone.length === 1 && mozeBycPrzywrocony(t, zaznaczone[0]) ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-maly", klucz: "przywroc-zaznaczonego", onclick: () => otworzPrzywracanie(t.serwer, polaczSciezke(t.sciezka, zaznaczone[0].nazwa), d.kopia) }, "Przywróć") : null,
        zaznaczone.some((w) => w.typ === "plik") ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => pobierzZaznaczone(t.serwer, t.sciezka, zaznaczone.filter((w) => w.typ === "plik").map((w) => w.nazwa)) }, "Pobierz zaznaczone") : null,
        tylkoOdczyt || !zaznaczone.some((w) => w.typ === "plik" || w.typ === "katalog") ? null : h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => otworzUprawnienia(t.serwer, t.sciezka, zaznaczone.filter((w) => w.typ === "plik" || w.typ === "katalog").map((w) => w.nazwa)) }, "Uprawnienia zaznaczonych"),
        tylkoOdczyt ? null : przyciskiOperacjiZbiorczych(t),
        tylkoOdczyt ? null : h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => { pl.usuwanieZaznaczonych = true; pl.zbiorcza = null; odswiezWidok(); } }, "Usuń zaznaczone"),
        h("button", { type: "button", klasa: "link-akcji", onclick: () => { pl.zaznaczone = new Set(); pl.zbiorcza = null; odswiezWidok(); } }, "Odznacz")]),
    pl.zbiorcza && !tylkoOdczyt && !pl.usuwanieZaznaczonych ? formularzOperacjiZbiorczej(t, zaznaczone.map((w) => w.nazwa)) : null] : null;
  const idzDo = h("div", { klasa: "przycisk-rzad eksplorator-idz-do", klucz: "idz-do" },
    polePlikow("idz-do-pole", pl.przejdz === null ? t.sciezka : pl.przejdz, (v) => { pl.przejdz = v; }, przejdz, () => { pl.przejdz = null; odswiezWidok(); }, "Ścieżka katalogu"),
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: przejdz }, "Przejdź"));
  let nowy = null;
  if (pl.nowy) {
    const zatwierdz = () => {
      const nazwaNowego = pl.nowy.nazwa.trim();
      if (!nazwaNowego) return;
      const sciezka = polaczSciezke(t.sciezka, nazwaNowego);
      if (pl.nowy.rodzaj === "katalog") dzialaniePliku("nowy", "/api/pliki/katalog", { serwer: t.serwer, sciezka }, "Utworzono katalog " + nazwaNowego + ".");
      else { app.edycja.nowy = true; pl.nowy = null; location.hash = adresEdycji(t.serwer, sciezka); }
    };
    nowy = h("div", { klasa: "przycisk-rzad eksplorator-nowy-wpis", klucz: "nowy|" + pl.nowy.rodzaj },
      polePlikow("nowy-pole|" + pl.nowy.rodzaj, pl.nowy.nazwa, (v) => { pl.nowy.nazwa = v; }, zatwierdz, () => { pl.nowy = null; odswiezWidok(); }, pl.nowy.rodzaj === "katalog" ? "Nazwa katalogu" : "Nazwa pliku"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-maly", onclick: zatwierdz }, pl.nowy.rodzaj === "katalog" ? "Utwórz katalog" : "Utwórz i edytuj"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => { pl.nowy = null; odswiezWidok(); } }, "Anuluj"));
  }
  const kom = pl.komunikat ? h("p", { klasa: pl.komunikat.ok ? "okno-sukces" : "pole-blad", rola: pl.komunikat.ok ? "status" : "alert", klucz: "kom|" + pl.komunikat.tekst }, ikona(pl.komunikat.ok ? "ok" : "krytyczne"), h("span", null, pl.komunikat.tekst)) : null;
  const zastepowany = pl.zastap && d ? d.wpisy.find((w) => w.nazwa === pl.zastap.pliki[0].name) : null;
  const zastap = pl.zastap ? h("p", { klasa: "przycisk-rzad", klucz: "zastap" },
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-niebezpieczny przycisk-maly", onclick: () => { const z = pl.zastap; pl.zastap = null; wyslijPliki(z.serwer, z.katalog, z.pliki.slice(0, 1), true).then(() => { if (z.pliki.length > 1) wyslijPliki(z.serwer, z.katalog, z.pliki.slice(1), false); }); } }, "Zastąp " + pl.zastap.pliki[0].name),
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => { pl.zastap = null; pl.komunikat = null; odswiezWidok(); } }, "Pomiń"),
    zastepowany && zastepowany.krytyczny ? h("span", { klasa: "tabela-plikow-krytyczny", klucz: "krytyczny-zastap", rola: "alert" }, ikona("uwaga"), OSTRZEZENIE_ZASTAPIENIA_KRYTYCZNEGO) : null) : null;
  const wys = pl.wysylanie ? h("div", { klasa: "eksplorator-wysylanie", rola: "status", klucz: "wysylanie" },
    h("span", null, "Wysyłanie " + pl.wysylanie.nazwa + (pl.wysylanie.razem > 1 ? " (" + pl.wysylanie.numer + " z " + pl.wysylanie.razem + ")" : "") + " · " + pl.wysylanie.procent + "%"),
    h("progress", { max: "100", value: String(pl.wysylanie.procent) })) : null;
  let lista;
  if (!d) {
    lista = pl.blad && pl.klucz === klucz ? komunikat("krytyczne", pl.blad) : h("p", { klasa: "ladowanie", rola: "status", klucz: "ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Wczytuję katalog…");
  } else if (!d.wpisy.length) {
    lista = pustyKomunikat("Katalog jest pusty.", "info");
  } else {
    const wskazywalne = d.wpisy.filter((w) => !w.nieczytelna);
    lista = h("div", { klasa: "tabela-plikow-ramka", klucz: "ramka|" + klucz, tabindex: "0", rola: "group", "aria-label": "Zawartość katalogu" },
      h("table", { klasa: "tabela-plikow" },
        h("thead", null, h("tr", null, h("th", { scope: "col", klasa: "tabela-plikow-kol-wybor" }, h("input", { type: "checkbox", klucz: "wybor-wszystkie|" + klucz, "aria-label": "Zaznacz wszystkie",
          checked: wskazywalne.length && pl.zaznaczone.size === wskazywalne.length ? true : null,
          onchange: (e) => { pl.zaznaczone = e.target.checked ? new Set(wskazywalne.map((w) => w.nazwa)) : new Set(); odswiezWidok(); } })), h("th", { scope: "col", klasa: "tabela-plikow-kol-nazwa" }, "Nazwa"), h("th", { scope: "col", klasa: "tabela-plikow-kol-liczba" }, "Rozmiar"), h("th", { scope: "col", klasa: "tabela-plikow-kol-data" }, "Zmieniono"), h("th", { scope: "col", klasa: "tabela-plikow-kol-prawa" }, "Właściciel"), h("th", { scope: "col", klasa: "tabela-plikow-kol-akcje" }, h("span", { klasa: "tylko-czytnik" }, "Działania")))),
        h("tbody", null, d.wpisy.map((w, i) => wierszPliku(t, w, tylkoOdczyt, i)))),
      d.obcieto ? h("p", { klasa: "przyciszone" }, "Pokazano " + d.wpisy.length + " z " + d.razem + " wpisów.") : null);
  }
  const strefa = h("div", {
    klasa: ["eksplorator-strefa", pl.przeciaganie ? "eksplorator-strefa-nad" : null], klucz: "strefa|" + klucz,
    ondragover: (e) => { if (Array.from(e.dataTransfer.types || []).includes("Files")) { e.preventDefault(); if (!pl.przeciaganie) { pl.przeciaganie = true; odswiezWidok(); } } },
    ondragleave: (e) => { if (!e.currentTarget.contains(e.relatedTarget)) { pl.przeciaganie = false; odswiezWidok(); } },
    ondrop: (e) => { e.preventDefault(); pl.przeciaganie = false; if (!tylkoOdczyt) wyslijPliki(t.serwer, t.sciezka, Array.from(e.dataTransfer.files || []), false); },
  }, lista);
  const wynikiSzukania = sz.blad ? komunikat("krytyczne", sz.blad) : sz.wynik ? trescWynikowSzukania(t, sz.wynik) : null;
  const infoKosz = d && d.kopia ? infoKopia(t.serwer, d.kopia) : tylkoOdczyt ? komunikat("info", "To jest kosz, tylko do odczytu. Żeby coś zmienić, najpierw przywróć wpis.", h("p", null, h("a", { href: adresObszaru(t.serwer, "kosz") }, "Wróć do kosza"))) : null;
  return Object.assign(baza, { tresc: [h("div", { klasa: "blok", klucz: "eksplorator" }, pasek, infoKosz, idzDo, szukanie, nowy, kom, zastap, wys, wynikiSzukania || pasekZaznaczonych, wynikiSzukania ? null : strefa)] });
}

/* Plik wskazany w adresie (?plik=, np. z elementu ścieżki): zaznaczony i przewinięty do widoku raz na każde wejście w adres. */
function zaznaczPlikZAdresu(t, d, klucz) {
  const pl = app.pliki;
  const nazwa = t.parametry && t.parametry.plik;
  if (!d || !nazwa) return;
  const znacznik = klucz + "|" + nazwa + "|" + app.nr;
  if (pl.wskazany === znacznik) return;
  pl.wskazany = znacznik;
  if (d.wpisy.some((w) => w.nazwa === nazwa)) {
    pl.zaznaczone = new Set([nazwa]);
    pl.przewinDo = nazwa;
  } else {
    pl.zaznaczone = new Set();
    pl.komunikat = { ok: false, tekst: "W tym katalogu nie ma " + nazwa + ". Plik mógł zostać przeniesiony albo usunięty." };
  }
}

export function przewinDoWskazanegoPliku(t) {
  const pl = app.pliki;
  if (!t || t.widok !== "pliki" || !pl.przewinDo) return;
  const wiersz = Array.from(document.querySelectorAll(".tabela-plikow tr[data-klucz]")).find((w) => w.getAttribute("data-klucz") === "plik|" + pl.przewinDo);
  if (!wiersz) return;
  const nazwa = pl.przewinDo;
  pl.przewinDo = null;
  wiersz.scrollIntoView({ block: "center" });
  const pole = wiersz.querySelector("input[type=checkbox]");
  if (pole) pole.focus({ preventScroll: true });
  oglos("Zaznaczono " + nazwa + ".");
}

/* Operacje na wielu zaznaczonych: kopiowanie i przenoszenie wpis po wpisie przez te same żądania co we Właściwościach (każdy wpis ma swój
   wpis w dzienniku akcji usługi), pakowanie wszystkich do jednego archiwum ZIP. Przeniesienie wymaga drugiego potwierdzenia. */
const OPERACJE_ZBIORCZE = {
  kopiuj: { tytul: "Kopiuj zaznaczone", przycisk: "Kopiuj", trwa: "Kopiuję", zrobione: "Skopiowano" },
  przenies: { tytul: "Przenieś zaznaczone", przycisk: "Przenieś", trwa: "Przenoszę", zrobione: "Przeniesiono" },
  spakuj: { tytul: "Spakuj zaznaczone do ZIP", przycisk: "Spakuj", trwa: "Pakuję", zrobione: "Spakowano" },
};

const NAZWA_ARCHIWUM_KORZENIA = "archiwum";

function przyciskiOperacjiZbiorczych(t) {
  const pl = app.pliki;
  return Object.entries(OPERACJE_ZBIORCZE).map(([rodzaj, op]) => h("button", {
    type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "zbiorcza|" + rodzaj, "aria-expanded": pl.zbiorcza && pl.zbiorcza.rodzaj === rodzaj ? "true" : "false",
    onclick: () => {
      const nazwaKatalogu = t.sciezka === "/" ? NAZWA_ARCHIWUM_KORZENIA : t.sciezka.slice(t.sciezka.lastIndexOf("/") + 1);
      pl.zbiorcza = pl.zbiorcza && pl.zbiorcza.rodzaj === rodzaj ? null : { rodzaj, katalog: t.sciezka, nazwa: nazwaKatalogu + ".zip", konflikt: "pomin", potwierdzenie: false, postep: null, konfliktArchiwum: null };
      pl.usuwanieZaznaczonych = false;
      odswiezWidok();
    },
  }, op.tytul + "…"));
}

function powodBlokadyZbiorczej(t, z) {
  const katalog = z.katalog.trim();
  if (!sciezkaPoprawna(katalog)) return "Podaj katalog docelowy jako ścieżkę bezwzględną, np. /var/tmp.";
  if (z.rodzaj === "przenies" && (katalog.replace(/(.)\/+$/, "$1")) === t.sciezka) return "Zaznaczone wpisy już są w tym katalogu. Wpisz inny katalog docelowy.";
  if (z.rodzaj === "spakuj" && !parametrPoprawny("nazwa", z.nazwa.trim())) return "Podaj nazwę archiwum bez ukośnika.";
  return null;
}

function formularzOperacjiZbiorczej(t, nazwy) {
  const pl = app.pliki;
  const z = pl.zbiorcza;
  const op = OPERACJE_ZBIORCZE[z.rodzaj];
  const liczbaWpisow = ilosc(nazwy.length, "wpis", "wpisy", "wpisów");
  const powod = powodBlokadyZbiorczej(t, z);
  const trwa = !!z.postep;
  const docelowy = z.katalog.trim();
  const anuluj = h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "zbiorcza|anuluj", disabled: trwa ? true : null, onclick: () => { pl.zbiorcza = null; odswiezWidok(); } }, "Anuluj");
  if (trwa) {
    return h("p", { klasa: "ladowanie eksplorator-pasek-zaznaczonych", rola: "status", klucz: "zbiorcza|postep" }, h("span", { klasa: "ladowanie-kolko" }),
      op.trwa + (z.postep.razem > 1 ? " " + z.postep.numer + " z " + z.postep.razem : "") + "…");
  }
  if (z.potwierdzenie) {
    return h("div", { klasa: "przycisk-rzad eksplorator-pasek-zaznaczonych", klucz: "zbiorcza|potwierdzenie", rola: "group", "aria-label": "Potwierdzenie przeniesienia" },
      h("p", { rola: "alert" }, "Przeniesiesz " + liczbaWpisow + " z katalogu " + t.sciezka + " do " + docelowy + ". Znikną z obecnego katalogu."),
      ostrzezenieKrytycznych((app.pliki.dane ? app.pliki.dane.wpisy : []).filter((w) => nazwy.includes(w.nazwa))),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-niebezpieczny przycisk-maly", klucz: "zbiorcza|potwierdz", onclick: () => wykonajOperacjeZbiorcza(t, nazwy) }, "Tak, przenieś (" + nazwy.length + ")"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "zbiorcza|wroc", onclick: () => { z.potwierdzenie = false; odswiezWidok(); } }, "Wróć"));
  }
  const zatwierdz = () => {
    if (powod) return;
    if (z.rodzaj === "przenies") { z.potwierdzenie = true; odswiezWidok(); return; }
    wykonajOperacjeZbiorcza(t, nazwy);
  };
  const konfliktArchiwum = z.konfliktArchiwum ? h("p", { klasa: "przycisk-rzad", klucz: "zbiorcza|konflikt" },
    h("span", null, "W katalogu " + docelowy + " jest już " + z.konfliktArchiwum.cel.slice(z.konfliktArchiwum.cel.lastIndexOf("/") + 1) + "."),
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-maly", klucz: "zbiorcza|nowa-nazwa", onclick: () => wykonajOperacjeZbiorcza(t, nazwy, "nowa-nazwa") }, "Zapisz jako " + z.konfliktArchiwum.proponowana)) : null;
  return h("form", { klasa: "formularz-zarzadzania eksplorator-pasek-zaznaczonych", klucz: "zbiorcza|" + z.rodzaj, novalidate: true, autocomplete: "off", "aria-label": op.tytul, onsubmit: (e) => { e.preventDefault(); zatwierdz(); } },
    poleTekstowe({ klucz: "zbiorcza-katalog", etykieta: z.rodzaj === "spakuj" ? "Katalog archiwum" : "Katalog docelowy", wartosc: z.katalog, maks: MAKS_DLUGOSC_SCIEZKI,
      zmiana: (v) => { z.katalog = v; z.konfliktArchiwum = null; odswiezWidok(); } }),
    z.rodzaj === "spakuj"
      ? poleTekstowe({ klucz: "zbiorcza-nazwa", etykieta: "Nazwa archiwum", wartosc: z.nazwa, maks: MAKS_DLUGOSC_NAZWY_PLIKU, zmiana: (v) => { z.nazwa = v; z.konfliktArchiwum = null; odswiezWidok(); } })
      : poleWyboru({ klucz: "zbiorcza-konflikt", etykieta: "Gdy nazwa jest zajęta", wartosc: z.konflikt, opcje: [["pomin", "Pomiń ten wpis"], ["nowa-nazwa", "Zapisz pod nową nazwą"]], zmiana: (v) => { z.konflikt = v; odswiezWidok(); } }),
    h("div", { klasa: "przycisk-rzad", klucz: "zbiorcza|przyciski" },
      h("button", { type: "submit", klasa: "przycisk okno-przycisk przycisk-maly", klucz: "zbiorcza|wykonaj", "aria-disabled": powod ? "true" : null, opis: powod || null }, op.przycisk + " (" + nazwy.length + ")"),
      anuluj),
    powod && docelowy ? h("p", { klasa: "przyciszone", klucz: "zbiorcza|powod" }, powod) : null,
    konfliktArchiwum);
}

async function wykonajOperacjeZbiorcza(t, nazwy, konfliktArchiwum) {
  const pl = app.pliki;
  const z = pl.zbiorcza;
  if (!z || z.postep || pl.zajete || powodBlokadyZbiorczej(t, z)) return;
  const op = OPERACJE_ZBIORCZE[z.rodzaj];
  const katalog = z.katalog.trim().replace(/(.)\/+$/, "$1");
  pl.zajete = "zbiorcza";
  pl.komunikat = null;
  z.potwierdzenie = false;
  if (z.rodzaj === "spakuj") {
    z.postep = { numer: 1, razem: 1 };
    odswiezWidok();
    const w = await zapytaniePlikow("/api/pliki/spakuj", { serwer: t.serwer, sciezka: t.sciezka, nazwy, katalog, nazwa: z.nazwa.trim(), konflikt: konfliktArchiwum || "zapytaj" }, CZAS_PAKOWANIA_MS);
    pl.zajete = null;
    z.postep = null;
    if (w.ok && w.dane.status === "konflikt") {
      z.konfliktArchiwum = { cel: w.dane.cel, proponowana: w.dane.proponowana_nazwa };
    } else {
      pl.zbiorcza = null;
      pl.komunikat = w.ok
        ? { ok: true, tekst: "Spakowano " + ilosc(nazwy.length, "wpis", "wpisy", "wpisów") + " do " + w.dane.cel + " (" + bajty(w.dane.rozmiar_b) + ")." }
        : { ok: false, tekst: w.blad || "Nie udało się spakować zaznaczonych wpisów." };
      if (w.ok) { pl.zaznaczone = new Set(); odswiezListe(); }
    }
    odswiezWidok();
    return;
  }
  const nieudane = [];
  const pominiete = [];
  for (const [i, nazwa] of nazwy.entries()) {
    z.postep = { numer: i + 1, razem: nazwy.length };
    odswiezWidok();
    const w = await zapytaniePlikow("/api/pliki/" + z.rodzaj, { serwer: t.serwer, sciezka: polaczSciezke(t.sciezka, nazwa), katalog, konflikt: z.konflikt === "nowa-nazwa" ? "nowa-nazwa" : "zapytaj" }, CZAS_KOPIOWANIA_MS);
    if (!w.ok) nieudane.push(nazwa + ": " + (w.blad || "nie udało się"));
    else if (w.dane.status === "konflikt") pominiete.push(nazwa);
  }
  pl.zajete = null;
  if (pl.zbiorcza === z) pl.zbiorcza = null;
  pl.zaznaczone = new Set();
  const udane = nazwy.length - nieudane.length - pominiete.length;
  const czesci = [op.zrobione + " do " + katalog + ": " + udane + " z " + nazwy.length + "."];
  if (pominiete.length) czesci.push("Pominięto, bo nazwa jest zajęta: " + pominiete.join(", ") + ".");
  if (nieudane.length) czesci.push("Nie udało się: " + nieudane.join("; ") + ".");
  pl.komunikat = { ok: !nieudane.length && !pominiete.length, tekst: czesci.join(" ") };
  odswiezListe();
  odswiezWidok();
}

async function szukajPlikow(serwer, sciezka) {
  const sz = app.pliki.szukanie;
  if (sz.trwa || !sz.wzor.trim()) return;
  sz.trwa = true;
  sz.blad = null;
  odswiezWidok();
  const w = await zapytaniePlikow("/api/pliki/szukaj", { serwer, sciezka, wzor: sz.wzor.trim() }, 90000);
  sz.trwa = false;
  sz.wynik = w.ok ? w.dane : null;
  sz.blad = w.ok ? null : w.blad;
  odswiezWidok();
}

function trescWynikowSzukania(t, wynik) {
  const wyniki = tablica(wynik.wyniki);
  if (!wyniki.length) return pustyKomunikat("Nic nie znaleziono dla „" + wynik.wzor + "”.", "info");
  return h("div", { klasa: "tabela-plikow-ramka", klucz: "wyniki-szukania" },
    h("p", { klasa: "przyciszone" }, "Znaleziono: " + wyniki.length + (wynik.przerwane ? " (pokazano pierwsze wyniki; zawęź szukanie)" : "")),
    h("table", { klasa: "tabela-plikow" },
      h("thead", null, h("tr", null, h("th", { scope: "col" }, "Ścieżka"), h("th", { scope: "col", klasa: "tabela-plikow-kol-liczba" }, "Rozmiar"), h("th", { scope: "col", klasa: "tabela-plikow-kol-data" }, "Zmieniono"))),
      h("tbody", null, wyniki.map((w) => {
        const katalogowy = w.typ === "katalog" || (w.typ === "dowiazanie" && w.cel_katalog);
        const adres = katalogowy ? adresPlikow(t.serwer, w.sciezka) : adresEdycji(t.serwer, w.sciezka);
        return h("tr", { klucz: "wynik|" + w.sciezka },
          h("td", { klasa: "tabela-plikow-kol-nazwa" }, w.nieczytelna
            ? h("span", { klasa: "tabela-plikow-nazwa", opis: "Nazwa zawiera bajty spoza UTF-8, więc strona nie może jej otworzyć." }, ikona(katalogowy ? "katalog" : "plik"), h("span", null, w.sciezka))
            : h("a", { href: adres, klasa: "tabela-plikow-nazwa" }, ikona(katalogowy ? "katalog" : "plik"), h("span", null, w.sciezka))),
          h("td", { klasa: "tabela-plikow-kol-liczba" }, w.typ === "plik" ? bajty(w.rozmiar) : ""),
          h("td", { klasa: "tabela-plikow-kol-data" }, dataGodzina(w.zmieniono) || "—"));
      }))));
}

async function usunPlik(t, nazwa, trwale) {
  const pl = app.pliki;
  if (pl.zajete) return;
  pl.zajete = "usun|" + nazwa;
  pl.komunikat = null;
  odswiezWidok();
  const w = await zapytaniePlikow("/api/pliki/usun", { serwer: t.serwer, sciezka: polaczSciezke(t.sciezka, nazwa), trwale: !!trwale });
  pl.zajete = null;
  if (w.ok) {
    pl.usuwany = null;
    pl.bezKosza = null;
    pl.komunikat = { ok: true, tekst: w.dane.kosz === false ? "Usunięto na stałe: " + nazwa + "." : "Przeniesiono do kosza: " + nazwa + "." };
    odswiezListe();
  } else if (w.kod === "bez-kosza") {
    pl.bezKosza = nazwa;
    pl.komunikat = { ok: false, tekst: "Ten wpis nie trafi do kosza na tym serwerze, więc usunięcie będzie trwałe. Jeśli na pewno chcesz go usunąć, kliknij „Usuń trwale”." };
  } else if (w.blad) {
    pl.komunikat = { ok: false, tekst: w.blad };
  }
  odswiezWidok();
}

async function usunZaznaczone(serwer, katalog, wpisy) {
  const pl = app.pliki;
  if (pl.zajete) return;
  pl.zajete = "zaznaczone";
  pl.komunikat = null;
  odswiezWidok();
  const nieudane = [];
  let trwale = 0;
  for (const wpis of wpisy) {
    const poza = wpis.poza_koszem === true;
    const w = await zapytaniePlikow("/api/pliki/usun", { serwer, sciezka: polaczSciezke(katalog, wpis.nazwa), trwale: poza });
    if (w.ok && poza) trwale += 1;
    if (!w.ok) nieudane.push(wpis.nazwa + (w.kod === "bez-kosza" ? ": nie trafi do kosza — usuń pojedynczo („Usuń trwale”)" : (w.blad ? ": " + w.blad : "")));
  }
  pl.zajete = null;
  pl.usuwanieZaznaczonych = false;
  pl.zaznaczone = new Set();
  const usuniete = wpisy.length - nieudane.length;
  pl.komunikat = nieudane.length
    ? { ok: false, tekst: "Usunięto " + usuniete + " z " + wpisy.length + ". Nie udało się: " + nieudane.join("; ") }
    : { ok: true, tekst: trwale ? "Usunięto: " + usuniete + " (w tym trwale, poza koszem: " + trwale + ")." : "Przeniesiono do kosza: " + usuniete + "." };
  odswiezListe();
  odswiezWidok();
}

async function pobierzZaznaczone(serwer, katalog, nazwy) {
  for (const nazwa of nazwy) {
    await pobierzPlik(serwer, polaczSciezke(katalog, nazwa));
    await new Promise((gotowe) => setTimeout(gotowe, 400));
  }
}

const CZAS_POBIERANIA_PODGLADU_MS = 60000;
export const ROZSZERZENIA_OBRAZOW = /\.(png|jpe?g|gif|webp|avif|bmp)$/i;

async function adresPodgladu(serwer, sciezka) {
  const w = await zapytaniePlikow("/api/pliki/pobierz", { serwer, sciezka, podglad: true });
  return w.ok ? app.adres + "/api/pliki/plik?t=" + encodeURIComponent(w.dane.token) : null;
}

export async function wczytajPodglad(t) {
  const ed = app.edycja;
  const klucz = t.serwer + "|" + t.sciezka;
  if (ed.podglad && ed.podglad.klucz === klucz) return;
  ed.podglad = { klucz, adres: null };
  // Polityka treści strony wpuszcza obrazy tylko jako data:, więc obraz jest pobierany i zamieniany na adres data:.
  const adres = await adresPodgladu(t.serwer, t.sciezka);
  let dane = null;
  if (adres) {
    // Odpowiedź bez końca (zawieszone łącze do innego serwera Danaco) kończy się błędem podglądu, a nie wiecznym ładowaniem.
    const przerwanie = new AbortController();
    const stoper = setTimeout(() => przerwanie.abort(), CZAS_POBIERANIA_PODGLADU_MS);
    try {
      const odp = await fetch(adres, { cache: "no-store", credentials: "omit", referrerPolicy: "no-referrer", signal: przerwanie.signal });
      if (odp.ok) {
        const blob = await odp.blob();
        dane = await new Promise((gotowe) => { const r = new FileReader(); r.onload = () => gotowe(r.result); r.onerror = () => gotowe(null); r.readAsDataURL(blob); });
      }
    } catch (_) {
      dane = null;
    } finally {
      clearTimeout(stoper);
    }
  }
  if (ed.podglad && ed.podglad.klucz === klucz) { ed.podglad.adres = dane; ed.podglad.blad = !dane; odswiezWidok(); }
}

export async function otworzPodgladPdf(t) {
  const okno = window.open("", "_blank");
  const adres = await adresPodgladu(t.serwer, t.sciezka);
  if (okno && adres) okno.location = adres;
  else if (okno) okno.close();
}

export async function wczytajEdycje(t) {
  const ed = app.edycja;
  const klucz = t.serwer + "|" + t.sciezka;
  ed.trwa = klucz;
  if (ed.nowy) {
    ed.nowy = false;
    Object.assign(ed, { trwa: false, klucz, dane: { sciezka: t.sciezka, zmieniono_ns: null, rozmiar: 0, nowy: true }, tresc: "", blad: null, komunikat: null, zmienione: false, konflikt: false, separator: "\n", zgodaSeparator: false, szkic: null });
    ed.szkic = szkicDoPrzywrocenia(t, ed.dane);
    odswiezWidok();
    return;
  }
  const w = await zapytaniePlikow("/api/pliki/tekst", { serwer: t.serwer, sciezka: t.sciezka }, CZAS.limitStan * 5);
  if (ed.trwa !== klucz) return;
  Object.assign(ed, { trwa: false, klucz, dane: w.ok ? w.dane : null, tresc: w.ok ? w.dane.tresc : "", blad: w.ok ? null : w.blad, kodBledu: w.ok ? null : w.kod, komunikat: null, zmienione: false, konflikt: false, szkic: null });
  ed.separator = rozpoznajSeparatorTekstu(ed.tresc);
  ed.zgodaSeparator = false;
  if (w.ok) ed.szkic = szkicDoPrzywrocenia(t, w.dane);
  if (app.trasa && app.trasa.widok === "edycja") odswiezWidok();
}

// Zakończenia wierszy: "\n", "\r\n", "\r" albo "mieszane". Edytor kodu i prosty edytor tekstu pracują na wierszach rozdzielonych
// znakiem \n, więc przy zapisie przywracamy zakończenia, które plik miał przy otwarciu (bajt w bajt).
function rozpoznajSeparatorTekstu(tekst) {
  const crlf = (tekst.match(/\r\n/g) || []).length;
  const cr = (tekst.match(/\r(?!\n)/g) || []).length;
  const lf = (tekst.match(/(?<!\r)\n/g) || []).length;
  if ([crlf, cr, lf].filter((n) => n > 0).length > 1) return "mieszane";
  return crlf > 0 ? "\r\n" : (cr > 0 ? "\r" : "\n");
}

export function trescEdytora() {
  const ed = app.edycja;
  if (ed.instancja) return ed.instancja.edytor.tresc();
  const pole = id("edytor-pliku");
  const tekst = pole ? pole.value : ed.tresc;
  return ed.separator === "\r\n" || ed.separator === "\r" ? tekst.replace(/\r\n?|\n/g, ed.separator) : tekst;
}
