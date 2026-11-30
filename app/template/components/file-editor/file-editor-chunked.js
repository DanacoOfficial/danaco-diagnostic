// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { CZAS, app } from "../../common/stale.js";
import { bajty } from "../../common/formatting.js";
import { h, id, ikona } from "../../common/dom-tree.js";
import { adresObszaru, adresPlikow } from "../../common/routes.js";
import { wierszeRoznic } from "../../common/differences-model.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { createResource } from "../../common/resource-model.js";
import { naglowkiZadania } from "../../common/communication.js";
import { komunikat } from "../message/message.js";
import { widokRoznic } from "../differences/differences.js";
import { confirmAction } from "../confirm/confirm.js";
import { resourceView } from "../resource-state/resource-state.js";
import { bladApi, pobierzPlik, rodzicSciezki, zapytaniePlikow } from "../explorer/explorer.js";
import { nazwaPlikuEdytora, skrotSumy } from "./file-editor-model.js";
import {
  OKNO_DOMYSLNE_B, OKNO_HEX_B, indeksWTekscieLf, indeksZnakuDlaBajtu, komunikatBledu, liczbaZOdstepami, naklada, noweOkno, oknoZLaty, opisLatDlaSerwera, opisZakresu,
  parsujNumerWiersza, parsujPrzesuniecie, planOdczytu, porcjeDoWyslania, sumaLat, trybEdycji, ustawLate, wierszeHex, wyprowadzWiersz, zadanieOdczytu,
} from "./file-editor-chunked-model.js";

/* ---------- Edytor plików w trybie porcjowym (pliki większe niż 2 MiB, do 1 GiB): widok w pakiecie `file-editor`. Przeglądarka trzyma jeden fragment pliku (do 1 MiB)
   i listę łat; odczyt, szukanie i zapis idą przez `/api/file-editor/chunked/*` (nowa treść wysyłana porcjami surowych bajtów). ---------- */
const API = "/api/file-editor/chunked/";
const CZAS_ODCZYTU_MS = CZAS.limitStan * 10;
const MAKS_STANOW = 4;
const STANY = new Map();
let nasluchWyjscia = false;

function nowyStan(klucz) {
  return {
    klucz, faza: "nowy", info: null, wersja: null, rozmiar: 0, okno: null, edytowana: "", lata: [], zajety: false, komunikat: null, blad: null, kodBledu: null,
    szukaj: { wzor: "", wielkosc: false, trafienie: null }, wiersz: "", przesuniecie: "", zewn: null, zapis: null, czas: null, timer: null, zaznacz: null,
  };
}

function stanDla(serwer, sciezka, utworz) {
  const klucz = serwer + "|" + sciezka;
  let s = STANY.get(klucz);
  if (!s && utworz) {
    s = nowyStan(klucz);
    STANY.set(klucz, s);
    while (STANY.size > MAKS_STANOW) {
      const stary = [...STANY.entries()].find(([k, v]) => k !== klucz && !v.lata.length && !v.zapis);
      if (!stary) break;
      zatrzymajSprawdzanie(stary[1]);
      STANY.delete(stary[0]);
    }
    if (!nasluchWyjscia) {
      nasluchWyjscia = true;
      window.addEventListener("beforeunload", (e) => { if ([...STANY.values()].some(maZmiany)) { e.preventDefault(); e.returnValue = ""; } });
    }
  }
  return s || null;
}

function naTrasie(t) {
  return !!(app.trasa && app.trasa.widok === "edycja" && app.trasa.serwer === t.serwer && app.trasa.sciezka === t.sciezka);
}

function odswiezDuzy(t) {
  if (naTrasie(t)) odswiezWidok();
}

function maZmiany(s) {
  return !!(s && (s.lata.length > 0 || (s.okno && s.okno.rodzaj === "text" && s.edytowana !== s.okno.bazowa)));
}

/* Dla pozostałych części edytora (karty, skrót Ctrl+S): czy plik jest w trybie porcjowym i ma niezapisane zmiany. */
export function duzyNiezapisane(serwer, sciezka) {
  return maZmiany(stanDla(serwer, sciezka, false));
}

export function duzyAktywny(t) {
  const s = t ? stanDla(t.serwer, t.sciezka, false) : null;
  return !!(s && s.faza === "gotowy");
}

export function odrzucDuzy(serwer, sciezka) {
  const s = stanDla(serwer, sciezka, false);
  if (!s) return;
  zatrzymajSprawdzanie(s);
  STANY.delete(s.klucz);
}

/* ---------- Żądania ---------- */
function cialoPliku(t, s, dodatkowe) {
  return Object.assign({ serwer: t.serwer, sciezka: t.sciezka }, dodatkowe || {});
}

async function wyslijPorcje(sesja, porcja, limit) {
  const kontroler = new AbortController();
  const zegar = setTimeout(() => kontroler.abort(), limit);
  const adres = app.adres + API + "chunk?sesja=" + encodeURIComponent(sesja) + "&numer=" + porcja.numer + "&lata=" + porcja.lata;
  try {
    const odp = await fetch(adres, {
      method: "POST", headers: Object.assign(naglowkiZadania({}), { "Content-Type": "application/octet-stream" }), body: new TextEncoder().encode(porcja.dane),
      cache: "no-store", credentials: "omit", referrerPolicy: "no-referrer", signal: kontroler.signal,
    });
    let dane = null;
    try { dane = JSON.parse(await odp.text()); } catch (_) { dane = null; }
    const r = { status: odp.status, dane, siec: true, przerwane: false };
    return dane && dane.ok === true ? { ok: true, dane } : { ok: false, blad: bladApi(r), kod: dane && dane.kod, status: odp.status };
  } catch (blad) {
    return { ok: false, blad: blad && blad.name === "AbortError" ? "Wysyłanie porcji trwało zbyt długo." : "Brak połączenia z usługą diagnostyki.", kod: null, status: 0 };
  } finally {
    clearTimeout(zegar);
  }
}

/* ---------- Otwarcie i odczyt fragmentów ---------- */
async function otworzDuzy(t, s) {
  s.faza = "otwieranie";
  s.blad = null;
  const odp = await zapytaniePlikow(API + "open", cialoPliku(t, s), CZAS.limitStan * 5);
  if (!odp.ok) {
    Object.assign(s, { faza: "blad", blad: komunikatBledu(odp.kod, odp.blad), kodBledu: odp.kod || null });
    odswiezDuzy(t);
    return;
  }
  Object.assign(s, { info: odp.dane, wersja: odp.dane.zmieniono_ns, rozmiar: odp.dane.rozmiar, lata: [], okno: null, zewn: null, komunikat: null });
  const wczytano = await czytajOkno(t, s, { przesuniecie: 0, kierunek: "przod", wiersz: 1 });
  if (!wczytano) {
    Object.assign(s, { faza: "blad", blad: s.komunikat ? s.komunikat.tekst : "Nie udało się wczytać pliku.", kodBledu: null, komunikat: null });
    odswiezDuzy(t);
    return;
  }
  s.faza = "gotowy";
  s.czas = Date.now();
  uruchomSprawdzanie(t, s);
  odswiezDuzy(t);
}

function dlugoscOkna(s) {
  return s.okno && s.okno.rodzaj !== "text" ? OKNO_HEX_B : (s.info && s.info.rodzaj !== "text" ? OKNO_HEX_B : OKNO_DOMYSLNE_B);
}

/* Zapamiętuje edycję bieżącego okna jako łatę (albo ją usuwa, gdy treść wróciła do pierwotnej). Fałsz, gdy limity łat nie pozwalają. */
function zachowajOkno(s) {
  if (!s.okno || s.okno.rodzaj !== "text" || trybEdycji(s.info, s.okno).tylko) return true;
  const wynik = ustawLate(s.lata, s.okno, s.edytowana);
  if (wynik.blad) {
    s.komunikat = { ok: false, tekst: wynik.blad };
    return false;
  }
  s.lata = wynik.lata;
  return true;
}

/* Wczytuje fragment: z łaty, gdy miejsce jest już zmienione, inaczej z serwera (okno nie nachodzi na łaty). Zwraca prawdę, gdy okno się zmieniło. */
async function czytajOkno(t, s, o) {
  if (s.zajety) return false;
  if (!o.odrzuc && !zachowajOkno(s)) { odswiezDuzy(t); return false; }
  const przesuniecie = Math.max(0, Math.trunc(o.przesuniecie));
  const plan = planOdczytu(o.odrzuc ? [] : s.lata, przesuniecie, o.kierunek);
  let okno;
  if (plan.zLaty) {
    okno = oknoZLaty(plan.zLaty, s.rozmiar);
  } else {
    s.zajety = true;
    s.komunikat = null;
    odswiezDuzy(t);
    const odp = await zapytaniePlikow(API + "read", cialoPliku(t, s, zadanieOdczytu(plan, przesuniecie, {
      kierunek: o.kierunek, wersja: s.wersja, dlugosc: o.dlugosc || dlugoscOkna(s), wyrownaj: o.wyrownaj, liczWiersze: !!o.licz,
    })), o.limit || CZAS_ODCZYTU_MS);
    s.zajety = false;
    if (!odp.ok) {
      s.komunikat = { ok: false, tekst: komunikatBledu(odp.kod, odp.blad) };
      if (odp.kod === "plik-zmieniony") s.zewn = { zmieniono_ns: null, istnieje: true };
      odswiezDuzy(t);
      return false;
    }
    okno = noweOkno(odp.dane);
    s.rozmiar = odp.dane.rozmiar;
    if (!o.odrzuc && naklada(s.lata, okno)) {
      s.komunikat = { ok: false, tekst: "Wczytany fragment nachodzi na zmieniony fragment. Przejdź do niego przez „Następny” albo „Poprzedni”." };
      odswiezDuzy(t);
      return false;
    }
    if (!okno.wiersz && o.wiersz && okno.przesuniecie === przesuniecie) okno.wiersz = o.wiersz;
    okno.wiersz = wyprowadzWiersz(s.okno, okno) || okno.wiersz || (okno.przesuniecie === 0 ? 1 : null);
  }
  s.okno = okno;
  s.edytowana = okno.startowa;
  s.zaznacz = o.zaznacz || null;
  odswiezDuzy(t);
  if (s.zaznacz) setTimeout(() => zaznaczTrafienie(t, s), 0);
  return true;
}

const idPola = "edytor-porcjowy-pole";

function zaznaczTrafienie(t, s) {
  const z = s.zaznacz;
  const pole = id(idPola);
  if (!z || !pole || !s.okno || s.okno.rodzaj !== "text") return;
  s.zaznacz = null;
  const od = indeksWTekscieLf(s.okno.oryginal, indeksZnakuDlaBajtu(s.okno.oryginal, z.przesuniecie - s.okno.przesuniecie));
  const koniecBajtow = z.przesuniecie - s.okno.przesuniecie + z.dlugosc;
  const kon = indeksWTekscieLf(s.okno.oryginal, indeksZnakuDlaBajtu(s.okno.oryginal, koniecBajtow));
  // Zaznaczenie liczy się na pierwotnym tekście fragmentu; po edycji przed trafieniem przesuwa się razem z nią tylko przy fragmencie bez zmian.
  if (s.edytowana !== s.okno.startowa && s.edytowana !== s.okno.bazowa) return;
  pole.focus({ preventScroll: true });
  pole.setSelectionRange(od, Math.max(od, kon));
  const wiersze = (pole.value.slice(0, od).match(/\n/g) || []).length;
  const wysokosc = parseFloat(getComputedStyle(pole).lineHeight) || 20;
  pole.scrollTop = Math.max(0, wiersze * wysokosc - pole.clientHeight / 3);
  const numery = pole.parentNode && pole.parentNode.querySelector(".editor-numery-wierszy");
  if (numery) numery.scrollTop = pole.scrollTop;
}

function przejdz(t, s, wariant) {
  const okno = s.okno;
  if (!okno || s.zajety) return;
  s.szukaj.trafienie = null;
  if (wariant === "poczatek") czytajOkno(t, s, { przesuniecie: 0, kierunek: "przod", wiersz: 1 });
  else if (wariant === "koniec") czytajOkno(t, s, { przesuniecie: s.rozmiar, kierunek: "tyl" });
  else if (wariant === "nastepny") czytajOkno(t, s, { przesuniecie: okno.przesuniecie + okno.dlugosc, kierunek: "przod", wyrownaj: "znak" });
  else if (wariant === "poprzedni") czytajOkno(t, s, { przesuniecie: okno.przesuniecie, kierunek: "tyl" });
}

async function doWiersza(t, s) {
  const p = parsujNumerWiersza(s.wiersz);
  if (!p.ok) { s.komunikat = { ok: false, tekst: p.blad }; odswiezDuzy(t); return; }
  if (s.zajety) return;
  s.zajety = true;
  s.komunikat = null;
  odswiezDuzy(t);
  const odp = await zapytaniePlikow(API + "line", cialoPliku(t, s, { numer: p.wartosc, zmieniono_ns: s.wersja }), CZAS.limitAkcja);
  s.zajety = false;
  if (!odp.ok) { s.komunikat = { ok: false, tekst: komunikatBledu(odp.kod, odp.blad) }; odswiezDuzy(t); return; }
  if (!odp.dane.znaleziono) {
    s.komunikat = { ok: false, tekst: "Plik ma tylko " + liczbaZOdstepami(odp.dane.razem_wierszy || 0) + " wierszy." };
    odswiezDuzy(t);
    return;
  }
  s.szukaj.trafienie = null;
  czytajOkno(t, s, { przesuniecie: odp.dane.przesuniecie, kierunek: "przod", wyrownaj: "znak", wiersz: p.wartosc });
}

function doPrzesuniecia(t, s) {
  const p = parsujPrzesuniecie(s.przesuniecie);
  if (!p.ok) { s.komunikat = { ok: false, tekst: p.blad }; odswiezDuzy(t); return; }
  s.szukaj.trafienie = null;
  czytajOkno(t, s, { przesuniecie: Math.min(p.wartosc, s.rozmiar), kierunek: "przod", licz: true, limit: CZAS.limitAkcja });
}

/* ---------- Szukanie (na pliku na serwerze, bez niezapisanych zmian) ---------- */
async function szukajDalej(t, s, kierunek) {
  const wzor = s.szukaj.wzor;
  if (!wzor) { s.komunikat = { ok: false, tekst: "Wpisz tekst do znalezienia." }; odswiezDuzy(t); return; }
  if (s.zajety) return;
  const tr = s.szukaj.trafienie;
  const okno = s.okno;
  let od;
  if (tr) od = kierunek === "tyl" ? tr.przesuniecie : tr.przesuniecie + 1;
  else od = kierunek === "tyl" ? (okno ? okno.przesuniecie : s.rozmiar) : (okno ? okno.przesuniecie : 0);
  s.zajety = true;
  s.komunikat = null;
  odswiezDuzy(t);
  const odp = await zapytaniePlikow(API + "search", cialoPliku(t, s, { wzor, od, kierunek: kierunek === "tyl" ? "tyl" : "przod", wielkosc_liter: s.szukaj.wielkosc, zmieniono_ns: s.wersja }), CZAS.limitAkcja);
  s.zajety = false;
  if (!odp.ok) { s.komunikat = { ok: false, tekst: komunikatBledu(odp.kod, odp.blad) }; odswiezDuzy(t); return; }
  const w = odp.dane;
  if (!w.znaleziono) {
    s.komunikat = w.przerwane
      ? { ok: false, tekst: "Szukanie przerwano po limicie czasu (sprawdzono do bajtu " + liczbaZOdstepami(w.nastepne_od) + "). Kliknij „Dalej” albo „Wstecz”, żeby kontynuować." }
      : { ok: true, tekst: tr ? "To było ostatnie trafienie w tym kierunku." : "Nie znaleziono tekstu w pliku." };
    if (w.przerwane) s.szukaj.trafienie = { przesuniecie: w.nastepne_od - (kierunek === "tyl" ? 0 : 1), dlugosc: 0 };
    odswiezDuzy(t);
    return;
  }
  s.szukaj.trafienie = { przesuniecie: w.przesuniecie, dlugosc: w.dlugosc_b };
  const wOknie = okno && okno.rodzaj === "text" && w.przesuniecie >= okno.przesuniecie && w.przesuniecie + w.dlugosc_b <= okno.przesuniecie + okno.dlugosc && !okno.zLaty;
  if (wOknie) {
    s.zaznacz = { przesuniecie: w.przesuniecie, dlugosc: w.dlugosc_b };
    odswiezDuzy(t);
    setTimeout(() => zaznaczTrafienie(t, s), 0);
    return;
  }
  await czytajOkno(t, s, { przesuniecie: w.przesuniecie, kierunek: "przod", licz: true, limit: CZAS.limitAkcja, zaznacz: { przesuniecie: w.przesuniecie, dlugosc: w.dlugosc_b } });
}

/* ---------- Zmiana pliku na serwerze w trakcie edycji ---------- */
function zatrzymajSprawdzanie(s) {
  if (s.timer !== null) { clearInterval(s.timer); s.timer = null; }
}

function uruchomSprawdzanie(t, s) {
  zatrzymajSprawdzanie(s);
  const sekundy = Math.max(5, Number(s.info && s.info.sprawdzanie_s) || 15);
  s.timer = setInterval(async () => {
    if (!naTrasie(t) || s.zajety || s.zapis || document.hidden || s.faza !== "gotowy") return;
    const odp = await zapytaniePlikow("/api/file-editor/state", cialoPliku(t, s, { zmieniono_ns: s.wersja }), CZAS.limitStan * 2);
    if (!odp.ok || odp.dane.zmienione !== true) return;
    if (s.zewn && s.zewn.zmieniono_ns === odp.dane.zmieniono_ns) return;
    s.zewn = { zmieniono_ns: odp.dane.zmieniono_ns, istnieje: odp.dane.istnieje !== false };
    odswiezDuzy(t);
  }, sekundy * 1000);
}

async function przeladuj(t, s) {
  if (maZmiany(s)) {
    const ok = await confirmAction({
      verb: "Wczytaj ponownie", title: "Wczytać plik ponownie?", target: t.sciezka, danger: true,
      risk: { level: "srednie", reason: "Masz niezapisane zmiany: wczytanie wersji z serwera je odrzuci." }, reversible: { value: "no", note: "Niezapisanych zmian nie da się odzyskać." },
    });
    if (!ok) return;
  }
  zatrzymajSprawdzanie(s);
  const miejsce = s.okno ? s.okno.przesuniecie : 0;
  Object.assign(s, { faza: "nowy", lata: [], okno: null, edytowana: "", zewn: null, komunikat: null, zapis: null, szukaj: Object.assign({}, s.szukaj, { trafienie: null }) });
  s.poczatek = miejsce;
  odswiezDuzy(t);
}

/* ---------- Zapis: sesja, porcje, podgląd w oknie potwierdzenia, zapis ---------- */
function komunikatPorcji(odp) {
  return komunikatBledu(odp.kod, odp.blad);
}

function wezlyRoznic(t, s, podglad) {
  const nazwa = nazwaPlikuEdytora(t.sciezka);
  const lista = Array.isArray(podglad.lata) ? podglad.lata : [];
  const elementy = lista.map((l, i) => {
    const wiersze = l.roznice ? wierszeRoznic(String(l.roznice.tekst || "").split("\n")) : [];
    const opis = "Zmiana " + (i + 1) + " z " + lista.length + ": bajty " + liczbaZOdstepami(l.przesuniecie) + " – " + liczbaZOdstepami(l.przesuniecie + l.dlugosc_starego);
    return h("div", { klasa: "file-editor-diff", klucz: "duzy-roznice|" + i, "data-confirm": "diff", "data-chunked": "diff" },
      l.roznice ? widokRoznic({ klucz: "duzy-roznice|" + i, etykieta: opis + " w pliku " + nazwa, wiersze, pusty: "Bez zmian w treści." })
        : h("p", { klasa: "przyciszone" }, opis + ": zmiana jest za duża na podgląd różnic (" + bajty(l.dlugosc_starego) + " → " + bajty(l.dlugosc_nowego) + "); zapis obejmie całą zmianę."),
      l.roznice && l.roznice.przyciete ? h("p", { klasa: "differences-uwaga" }, "Różnice tej zmiany są obcięte; zapis obejmie całą treść.") : null);
  });
  const uwagi = Array.isArray(podglad.ostrzezenia) ? podglad.ostrzezenia : [];
  return [
    podglad.zapis && podglad.zapis.mozliwy === false ? h("p", { klasa: "field-blad", rola: "alert" }, ikona("uwaga"), h("span", null, podglad.zapis.opis)) : null,
    ...elementy,
    uwagi.length ? h("ul", { klasa: "repair-window-lista-ostrzezen" }, uwagi.map((u, i) => h("li", { klucz: "duzy-uwaga|" + i }, ikona("uwaga"), h("span", null, u)))) : null,
  ];
}

function faktyZapisu(t, s, podglad) {
  const suma = sumaLat(s.lata);
  return [
    ["Serwer", t.serwer],
    ["Zmiany", suma.liczba + " fragm. (" + bajty(suma.bajtyNowe) + " nowej treści)"],
    ["Rozmiar", bajty(podglad.rozmiar_przed) + " → " + bajty(podglad.rozmiar_po)],
    skrotSumy(podglad.suma_po) ? ["Suma po zapisie", skrotSumy(podglad.suma_po) + "… (SHA-256)", "mono"] : null,
    ["Poprzednia wersja", podglad.kopia_mozliwa ? "trafi do kosza" : "nie zostanie zachowana"],
  ].filter(Boolean);
}

async function anuluj(sesja) {
  if (sesja) await zapytaniePlikow(API + "cancel", { sesja }, CZAS.limitStan);
}

/* Zapis: „Zapisz” → wysłanie zmian porcjami → podgląd → okno potwierdzenia (hasło dla plików chronionych) → zapis na serwerze docelowym. */
export async function zapiszDuzy(t, kontekst) {
  const s = stanDla(t.serwer, t.sciezka, false);
  if (!s || s.faza !== "gotowy" || s.zajety || s.zapis) return false;
  if (trybEdycji(s.info, s.okno).tylko && !s.lata.length) return false;
  if (!zachowajOkno(s)) { odswiezDuzy(t); return false; }
  if (!s.lata.length) { s.komunikat = { ok: true, tekst: "Brak zmian do zapisania." }; odswiezDuzy(t); return false; }
  s.komunikat = null;
  s.zapis = { faza: "wysylanie", wyslane: 0, razem: 0 };
  odswiezDuzy(t);
  const lata = s.lata.slice();
  const koniec = (tekst) => { s.zapis = null; if (tekst) s.komunikat = { ok: false, tekst }; odswiezDuzy(t); return false; };
  const poczatek = await zapytaniePlikow(API + "begin", cialoPliku(t, s, { zmieniono_ns: s.wersja, lata: opisLatDlaSerwera(lata) }), CZAS.limitStan * 5);
  if (!poczatek.ok) {
    if (poczatek.kod === "plik-zmieniony") s.zewn = { zmieniono_ns: null, istnieje: true };
    return koniec(komunikatBledu(poczatek.kod, poczatek.blad));
  }
  const sesja = poczatek.dane.sesja;
  const porcje = porcjeDoWyslania(lata, poczatek.dane.porcja_maks_b);
  s.zapis.razem = porcje.length;
  for (const porcja of porcje) {
    const odp = await wyslijPorcje(sesja, porcja, CZAS.limitAkcja);
    if (!odp.ok) { await anuluj(sesja); return koniec(komunikatPorcji(odp)); }
    s.zapis.wyslane += 1;
    odswiezDuzy(t);
  }
  s.zapis.faza = "sprawdzanie";
  odswiezDuzy(t);
  const podglad = await zapytaniePlikow(API + "prepare", { sesja }, CZAS.limitAkcja);
  if (!podglad.ok) { await anuluj(sesja); return koniec(komunikatBledu(podglad.kod, podglad.blad)); }
  const p = podglad.dane;
  if (p.konflikt) {
    s.zewn = { zmieniono_ns: p.zmieniono_ns, istnieje: true };
    return koniec(komunikatBledu("plik-zmieniony"));
  }
  if (p.zapis && p.zapis.mozliwy === false) return koniec(p.zapis.opis || "Tego pliku nie można zapisać.");
  if (!p.token) { s.zapis = null; s.komunikat = { ok: true, tekst: "Treść jest taka sama jak w pliku na serwerze, więc nie ma czego zapisywać." }; odswiezDuzy(t); return false; }
  s.zapis.faza = "potwierdzanie";
  odswiezDuzy(t);
  const nazwa = nazwaPlikuEdytora(t.sciezka);
  const bezKopii = p.istnieje !== false && p.kopia_mozliwa === false;
  const haslo = p.wymaga_hasla === true;
  const niebezpieczny = p.ryzyko === "wysokie" || bezKopii;
  let wynik = null;
  const stop = kontekst && kontekst.dodatki ? kontekst.dodatki(() => [wezlyRoznic(t, s, p)]) : () => {};
  const ok = await confirmAction({
    verb: bezKopii ? "Zapisz bez kopii" : "Zapisz", title: "Zapisać zmiany w pliku " + nazwa + "?", target: t.sciezka, danger: niebezpieczny,
    risk: { level: niebezpieczny ? "wysokie" : "niskie", reason: bezKopii ? "Serwer nie odłoży poprzedniej wersji do kosza: zapis jej nie zachowa." : (haslo ? (p.ostrzezenia && p.ostrzezenia[0]) || "Plik jest chroniony." : "Zmienia się treść jednego pliku; poprzednia wersja trafia do kosza serwera.") },
    reversible: bezKopii ? { value: "no", note: "Poprzednia wersja nie zostanie zachowana, więc zmiany nie da się cofnąć." } : { value: "yes", note: "Poprzednia wersja trafia do kosza serwera; odzyskasz ją z kosza." },
    facts: faktyZapisu(t, s, p), password: haslo,
    onConfirm: async ({ password }) => {
      const cialo = { serwer: t.serwer, token: p.token };
      if (haslo) cialo.haslo = password;
      if (bezKopii) cialo.bez_kopii = true;
      s.zapis.faza = "zapisywanie";
      const odp = await zapytaniePlikow(API + "save", cialo, CZAS.limitAkcja * 2);
      if (!odp.ok) {
        if (odp.kod === "zle-haslo" || odp.kod === "haslo-wymagane" || odp.kod === "haslo-zablokowane" || odp.kod === "haslo-nieustawione") throw new Error(komunikatBledu(odp.kod, odp.blad));
        if (odp.kod === "plik-zmieniony") s.zewn = { zmieniono_ns: null, istnieje: true };
        throw new Error(komunikatBledu(odp.kod, odp.blad) + (odp.kod === "plik-zmieniony" ? "" : " Zamknij okno i zapisz jeszcze raz."));
      }
      wynik = odp.dane;
    },
  });
  stop();
  if (!ok || !wynik) {
    await anuluj(sesja);
    s.zapis = null;
    odswiezDuzy(t);
    return false;
  }
  await poZapisie(t, s, wynik);
  return true;
}

async function poZapisie(t, s, w) {
  const miejsce = s.okno ? s.okno.przesuniecie : 0;
  const skrot = skrotSumy(w.suma);
  const komunikatZapisu = {
    ok: w.suma_zgodna === true,
    tekst: w.suma_zgodna === true
      ? "Zapisano. Suma SHA-256 po zapisie zgodna z zatwierdzoną treścią" + (skrot ? " (" + skrot + "…)" : "") + "."
      : "Zapisano, ale suma pliku po zapisie różni się od zatwierdzonej treści: ktoś mógł zmienić plik równocześnie. Sprawdź jego zawartość.",
    zapisano: { kopia: w.kopia && w.kopia.nazwa ? w.kopia.nazwa : null, pominieta: w.kopia_pominieta === true },
  };
  Object.assign(s, { wersja: w.zmieniono_ns, rozmiar: w.rozmiar, lata: [], zapis: null, zewn: null });
  s.info = Object.assign({}, s.info, { zmieniono_ns: w.zmieniono_ns, rozmiar: w.rozmiar });
  app.pliki.klucz = null;
  // Do czasu ponownego odczytu okno zostaje na ekranie jako zapisane (pierwotna treść = to, co poszło na serwer), więc znacznik niezapisanych zmian znika od razu.
  if (s.okno && s.okno.rodzaj === "text") s.okno = Object.assign({}, s.okno, { bazowa: s.edytowana, oryginal: s.edytowana, startowa: s.edytowana });
  const wczytano = await czytajOkno(t, s, { przesuniecie: miejsce, kierunek: "przod", odrzuc: true, wyrownaj: "znak", licz: true, limit: CZAS.limitAkcja });
  if (!wczytano) s.okno = s.okno || noweOkno({ przesuniecie: miejsce, dlugosc: 0, rodzaj: "text", tresc: "" });
  s.komunikat = komunikatZapisu;
  odswiezDuzy(t);
}

/* ---------- Widok ---------- */
function plakietkaDuzego(tekst, klasa, opis) {
  return h("span", { klasa: ["file-editor-badge", klasa], "data-files-editor": klasa.replace("file-editor-", ""), opis: opis || null }, tekst);
}

function przycisk(etykieta, akcja, onclick, opcje) {
  const o = opcje || {};
  return h("button", { type: "button", klasa: ["przycisk przycisk-maly", o.obrys === false ? null : "przycisk-obrys"], "data-akcja": akcja, "data-chunked": akcja, disabled: o.wylaczony ? true : null, onclick, opis: o.opis || null }, etykieta);
}

function numeryWierszyDuzego(okno, tekst) {
  const ile = (tekst.match(/\n/g) || []).length + 1;
  const start = okno.wiersz;
  return Array.from({ length: ile }, (_, i) => String(start + i)).join("\n");
}

function pasekNawigacji(t, s) {
  const okno = s.okno;
  const zajety = s.zajety || !!s.zapis;
  return h("div", { klasa: "file-editor-chunked-pasek", klucz: "duzy-pasek", "data-chunked": "toolbar" },
    h("div", { klasa: "button-rzad" },
      przycisk("Początek", "chunked-first", () => przejdz(t, s, "poczatek"), { wylaczony: zajety || okno.poczatek }),
      przycisk("Poprzedni", "chunked-prev", () => przejdz(t, s, "poprzedni"), { wylaczony: zajety || okno.poczatek }),
      przycisk("Następny", "chunked-next", () => przejdz(t, s, "nastepny"), { wylaczony: zajety || okno.koniec }),
      przycisk("Koniec", "chunked-last", () => przejdz(t, s, "koniec"), { wylaczony: zajety || okno.koniec }),
      h("span", { klasa: "przyciszone file-editor-chunked-zakres", "data-chunked": "range", rola: "status" }, opisZakresu(okno, s.rozmiar), okno.wiersz ? " · od wiersza " + liczbaZOdstepami(okno.wiersz) : "")),
    h("form", { klasa: "file-editor-chunked-formularz", "data-chunked": "goto", onsubmit: (e) => { e.preventDefault(); doWiersza(t, s); } },
      h("label", { klasa: "file-editor-chunked-pole" }, h("span", null, "Wiersz"),
        h("input", { type: "text", inputmode: "numeric", name: "wiersz", autocomplete: "off", "data-chunked": "line-input", wartosc: s.wiersz, oninput: (e) => { s.wiersz = e.target.value; } })),
      przycisk("Idź", "chunked-goto-line", (e) => { e.preventDefault(); doWiersza(t, s); }, { wylaczony: zajety })),
    h("form", { klasa: "file-editor-chunked-formularz", "data-chunked": "offset", onsubmit: (e) => { e.preventDefault(); doPrzesuniecia(t, s); } },
      h("label", { klasa: "file-editor-chunked-pole" }, h("span", null, "Przesunięcie"),
        h("input", { type: "text", name: "przesuniecie", autocomplete: "off", placeholder: "bajty, 0x…, 512K", "data-chunked": "offset-input", wartosc: s.przesuniecie, oninput: (e) => { s.przesuniecie = e.target.value; } })),
      przycisk("Idź", "chunked-goto-offset", (e) => { e.preventDefault(); doPrzesuniecia(t, s); }, { wylaczony: zajety })),
    h("form", { klasa: "file-editor-chunked-formularz", "data-chunked": "search", onsubmit: (e) => { e.preventDefault(); szukajDalej(t, s, "przod"); } },
      h("label", { klasa: "file-editor-chunked-pole file-editor-chunked-pole-szerokie" }, h("span", null, "Szukaj"),
        h("input", { type: "search", name: "wzor", autocomplete: "off", maxlength: "200", "data-chunked": "search-input", wartosc: s.szukaj.wzor, oninput: (e) => { s.szukaj.wzor = e.target.value; s.szukaj.trafienie = null; } })),
      h("label", { klasa: "file-editor-chunked-wielkosc" },
        h("input", { type: "checkbox", name: "wielkosc", "data-chunked": "search-case", checked: s.szukaj.wielkosc ? true : null, onchange: (e) => { s.szukaj.wielkosc = e.target.checked; s.szukaj.trafienie = null; } }),
        h("span", null, "Wielkość liter")),
      przycisk("Dalej", "chunked-search-next", (e) => { e.preventDefault(); szukajDalej(t, s, "przod"); }, { wylaczony: zajety }),
      przycisk("Wstecz", "chunked-search-prev", (e) => { e.preventDefault(); szukajDalej(t, s, "tyl"); }, { wylaczony: zajety })));
}

function poleFragmentu(t, s, tryb, klucz, nazwa) {
  const okno = s.okno;
  if (okno.rodzaj !== "text") {
    return h("div", { klasa: "editor-ramka", klucz: "duzy-hex|" + klucz + "|" + okno.przesuniecie },
      h("pre", { klasa: "file-editor-chunked-hex", id: "edytor-porcjowy-hex", "data-chunked": "hex", tabindex: "0", "aria-label": "Zapis szesnastkowy fragmentu pliku " + nazwa }, wierszeHex(okno.hex).join("\n")));
  }
  const pokazNumery = !!okno.wiersz;
  return h("div", { klasa: "editor-ramka", klucz: "duzy-ramka|" + klucz },
    pokazNumery ? h("pre", { klasa: "editor-numery-wierszy", "aria-hidden": "true", klucz: "duzy-numery|" + klucz, "data-chunked": "gutter" }, numeryWierszyDuzego(okno, s.edytowana)) : null,
    h("textarea", {
      id: idPola, klasa: "editor-pliku", klucz: "duzy-pole|" + klucz + "|" + okno.przesuniecie + "|" + okno.dlugosc + "|" + (s.wersja || ""), spellcheck: "false", autocapitalize: "off", wrap: "off",
      "aria-label": "Fragment pliku " + nazwa, "data-chunked": "textarea", readonly: tryb.tylko ? true : null, wartosc: s.edytowana,
      onscroll: (e) => { const n = e.target.parentNode.querySelector(".editor-numery-wierszy"); if (n) n.scrollTop = e.target.scrollTop; },
      oninput: (e) => {
        const bylo = maZmiany(s);
        s.edytowana = e.target.value;
        const n = e.target.parentNode.querySelector(".editor-numery-wierszy");
        if (n && okno.wiersz) { const tekst = numeryWierszyDuzego(okno, s.edytowana); if (n.textContent !== tekst) n.textContent = tekst; n.scrollTop = e.target.scrollTop; }
        if (bylo !== maZmiany(s)) odswiezDuzy(t);
      },
      onkeydown: (e) => {
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); if (!tryb.tylko) zapiszDuzy(t, s.kontekst); }
        else if (e.key === "Tab" && !e.shiftKey && !tryb.tylko) {
          e.preventDefault();
          e.target.setRangeText("\t", e.target.selectionStart, e.target.selectionEnd, "end");
          const bylo = maZmiany(s);
          s.edytowana = e.target.value;
          if (bylo !== maZmiany(s)) odswiezDuzy(t);
        }
      },
    }));
}

function komunikatyDuzego(t, s, tryb) {
  const wynik = [];
  if (s.komunikat) {
    const k = s.komunikat;
    wynik.push(h("div", { "data-files-editor": "message", "data-chunked": "message" },
      h("p", { klasa: k.ok ? "okno-sukces" : "pole-blad", rola: k.ok ? "status" : "alert" }, ikona(k.ok ? "ok" : "krytyczne"), h("span", null, k.tekst)),
      k.zapisano && k.zapisano.kopia ? h("p", { klasa: "przyciszone" }, "Poprzednia wersja jest w koszu jako ", h("code", null, k.zapisano.kopia), ". ", h("a", { href: adresObszaru(t.serwer, "kosz") }, "Otwórz kosz"), ".") : null,
      k.zapisano && k.zapisano.pominieta ? h("p", { klasa: "przyciszone" }, "Zapisano bez kopii poprzedniej wersji (za zgodą).") : null));
  }
  if (s.zewn) {
    wynik.push(komunikat("uwaga", s.zewn.istnieje === false ? "Plik został usunięty z serwera podczas edycji." : "Plik zmienił się na serwerze podczas edycji" + (maZmiany(s) ? ", a Ty masz niezapisane zmiany. Zapis zostanie odrzucony, dopóki nie wczytasz nowej wersji." : ". Możesz wczytać nową wersję."),
      h("p", { klasa: "button-rzad" },
        przycisk("Wczytaj ponownie", "chunked-reload", () => przeladuj(t, s)),
        przycisk("Zachowaj moje zmiany", "chunked-keep", () => { s.zewn = null; odswiezDuzy(t); }))));
  }
  if (tryb.tylko && tryb.opis) wynik.push(komunikat("info", tryb.opis));
  if (!tryb.tylko && s.info && s.info.ochrona) wynik.push(komunikat("uwaga", "Plik chroniony: zapis wymaga ponownego podania hasła Danaco Official."));
  if (s.zapis) {
    const z = s.zapis;
    const opis = z.faza === "wysylanie" ? "Wysyłam zmiany na serwer: porcja " + z.wyslane + " z " + z.razem + "…"
      : z.faza === "sprawdzanie" ? "Sprawdzam zmiany na serwerze docelowym…" : (z.faza === "zapisywanie" ? "Zapisuję plik na serwerze…" : "Czekam na potwierdzenie zapisu.");
    wynik.push(h("p", { klasa: "loading", rola: "status", "data-chunked": "progress" }, h("span", { klasa: "loading-kolko" }), opis));
  }
  return wynik;
}

function akcjeSzkieletu(t, s, tryb, kontekst) {
  const zapisuje = !!s.zapis;
  const katalog = rodzicSciezki(t.sciezka);
  const main = tryb.tylko && !s.lata.length ? null
    : { id: "save-file", label: zapisuje ? "Zapisuję…" : "Zapisz", disabled: zapisuje || s.zajety, reason: "Trwa operacja na pliku.", onclick: () => zapiszDuzy(t, kontekst),
      opis: "Wysyła zmienione fragmenty na serwer, pokazuje różnice i prosi o potwierdzenie zapisu (Ctrl+S)." };
  const wiecej = [
    { id: "download-file", label: "Pobierz", onclick: () => pobierzPlik(t.serwer, t.sciezka) },
    { id: "to-directory", label: "Do katalogu", href: adresPlikow(t.serwer, katalog) },
  ];
  return { main, more: (kontekst && kontekst.wiecej ? kontekst.wiecej : []).concat(wiecej) };
}

/* Widok trybu porcjowego: zwraca fragment opisu strony (`tresc`, `actions`, `tabs`), który `fileEditorView` dokłada do szkieletu. `kontekst`: `tabs`, `wiecej` (wspólne akcje kart)
   i `dodatki` (okno zapisu z różnicami) z `file-editor.js`. */
export function fileEditorChunkedView(t, baza, kontekst) {
  const s = stanDla(t.serwer, t.sciezka, true);
  s.kontekst = kontekst || null;
  const klucz = t.serwer + "|" + t.sciezka;
  const nazwa = nazwaPlikuEdytora(t.sciezka);
  const katalog = rodzicSciezki(t.sciezka);
  const wspolne = Object.assign({}, baza, { refresh: () => przeladuj(t, s), freshness: { at: s.czas, source: "manual", connected: true } });
  if (s.faza === "nowy") {
    s.faza = "otwieranie";
    const od = s.poczatek || 0;
    s.poczatek = 0;
    otworzDuzy(t, s).then(() => { if (od && s.okno && s.okno.przesuniecie === 0 && s.faza === "gotowy") czytajOkno(t, s, { przesuniecie: od, kierunek: "przod", wyrownaj: "znak", licz: true }); });
  }
  if (s.faza !== "gotowy" || !s.okno) {
    const zasob = createResource({ source: "manual" });
    zasob.reload = () => { s.faza = "nowy"; s.blad = null; odswiezDuzy(t); };
    if (s.faza === "blad") { zasob.state = "error"; zasob.error = { message: s.blad, code: s.kodBledu }; } else zasob.state = "loading";
    return Object.assign(wspolne, {
      tabs: kontekst ? kontekst.tabs : undefined,
      actions: { more: [{ id: "to-directory", label: "Do katalogu", href: adresPlikow(t.serwer, katalog) }] },
      tresc: [h("div", { klasa: "file-editor-stan", klucz: "stan-duzego|" + klucz, "data-files-editor": "state", "data-chunked": "state" }, resourceView(zasob, { key: "plik-duzy", what: "plik", height: 160, onRetry: () => zasob.reload(), render: () => null }))],
    });
  }
  const tryb = trybEdycji(s.info, s.okno);
  const zmiany = sumaLat(s.lata);
  const niezapisane = maZmiany(s);
  const chroniony = !!(s.info && s.info.ochrona);
  return Object.assign(wspolne, {
    tabs: kontekst ? kontekst.tabs : undefined, actions: akcjeSzkieletu(t, s, tryb, kontekst),
    tresc: [h("div", { klasa: "edycja-pliku file-editor-chunked", klucz: "edycja-duzego|" + klucz, "data-files-editor": "page", "data-chunked": "page" },
      h("p", { klasa: "przyciszone file-editor-stan-pliku", klucz: "stan-pliku-wiersz", "data-files-editor": "status" }, bajty(s.rozmiar), " · ",
        plakietkaDuzego("Tryb porcjowy", "file-editor-badge-chunked", "Plik jest większy niż 2 MiB, więc strona wczytuje go fragmentami."),
        niezapisane ? [" · ", h("span", { klasa: "editor-niezapisane", "data-files-editor": "unsaved" }, "niezapisane zmiany" + (zmiany.liczba ? " (" + zmiany.liczba + " fragm.)" : ""))] : null,
        tryb.tylko ? [" · ", plakietkaDuzego("Tylko do odczytu", "file-editor-badge-readonly", tryb.opis)] : null,
        chroniony && !tryb.tylko ? [" · ", plakietkaDuzego("Chroniony hasłem", "file-editor-badge-protected", "Zapis tego pliku wymaga ponownego podania hasła.")] : null),
      komunikatyDuzego(t, s, tryb).map((k, i) => h("div", { klucz: "komunikat-duzego|" + i }, k)),
      pasekNawigacji(t, s),
      s.zajety ? h("p", { klasa: "loading", rola: "status", klucz: "duzy-ladowanie" }, h("span", { klasa: "loading-kolko" }), "Czekam na odpowiedź serwera…") : null,
      poleFragmentu(t, s, tryb, klucz, nazwa),
      h("p", { klasa: "przyciszone", klucz: "duzy-podpowiedz" }, "Szukanie działa na pliku zapisanym na serwerze, bez niezapisanych zmian. Bajty w pliku liczą się od 0."))],
  });
}
