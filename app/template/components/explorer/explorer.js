// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { CZAS, app } from "../../common/stale.js";
import { id } from "../../common/dom-tree.js";
import { oglos } from "../notification/notification.js";
import { szkicDoPrzywrocenia } from "../editor/editor.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi } from "../repair-window/repair-window.js";
import { wylogujLokalnie } from "../login/login.js";
import { zadanieJson } from "../../common/communication.js";
import { widokZPakietuNaZadanie } from "../../common/on-demand-package.js";

/* ---------- Eksplorator plików: w programie głównym zostają żądania do usługi, lista katalogu i to, czego potrzebują inne części strony;
   widok (pasek akcji, files, filtry, Właściwości, okna potwierdzeń) jest w pakiecie na żądanie „files” (`explorer-view.js`). ---------- */
const PAKIET_PLIKOW = "files";

export function rodzicSciezki(s) {
  const i = s.lastIndexOf("/");
  return i <= 0 ? "/" : s.slice(0, i);
}

export function polaczSciezke(katalog, nazwa) {
  return (katalog === "/" ? "" : katalog) + "/" + nazwa;
}

export function bladApi(r) {
  if (r.siec && r.dane && r.dane.kod === "sesja-wygasla") { wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]); return null; }
  return bladZOdpowiedzi(r).komunikat;
}

export async function zapytaniePlikow(sciezkaApi, cialo, limit) {
  const r = await zadanieJson(app.adres, sciezkaApi, { metoda: "POST", cialo, limit: limit || CZAS.limitAkcja });
  return r.siec && r.dane && r.dane.ok === true ? { ok: true, dane: r.dane } : { ok: false, blad: bladApi(r), kod: r.dane && r.dane.kod };
}

export async function pobierzListe(serwer, sciezka) {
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
  pl.czas = Date.now();
  if (app.trasa && app.trasa.widok === "pliki") odswiezWidok();
}

export function odswiezListe() {
  const t = app.trasa;
  if (t && t.widok === "pliki") pobierzListe(t.serwer, t.sciezka);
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

export function bladKopii(tekst) {
  if (!tekst) return "";
  return /snapshot overflow/i.test(tekst) ? "Zabrakło miejsca na migawkę dysku w trakcie kopiowania." : tekst;
}

/* Widok katalogu z pakietu „files” (rejestr tras wskazuje widok „pliki”; do czasu załadowania pakietu szkielet strony z komunikatem). */
export function widokPliki(t) {
  return widokZPakietuNaZadanie(t, "filesView", { h1: "Pliki", lead: null, noConnection: "Pliki są dostępne, gdy strona ma połączenie z usługą diagnostyki." }, PAKIET_PLIKOW);
}

/* Plik wskazany w adresie (?plik=, np. z elementu ścieżki): przewinięty do widoku i zaznaczony raz na każde wejście w adres (ustawia go widok z pakietu). */
export function przewinDoWskazanegoPliku(t) {
  const pl = app.pliki;
  if (!t || t.widok !== "pliki" || !pl.przewinDo) return;
  const nazwa = pl.przewinDo;
  const znajdz = () => Array.from(document.querySelectorAll(".data-table [data-row]")).find((w) => w.getAttribute("data-row") === nazwa);
  const wiersz = znajdz();
  if (!wiersz) return;
  pl.przewinDo = null;
  wiersz.scrollIntoView({ block: "center" });
  const pole = wiersz.querySelector("input[type=checkbox]");
  if (pole && !pole.checked) pole.click();
  const odswiezone = znajdz();
  const nowePole = odswiezone && odswiezone.querySelector("input[type=checkbox]");
  if (nowePole) nowePole.focus({ preventScroll: true });
  oglos("Zaznaczono " + nazwa + ".");
}

const CZAS_POBIERANIA_PODGLADU_MS = 60000;
export const ROZSZERZENIA_OBRAZOW =/\.(png|jpe?g|gif|webp|avif|bmp)$/i;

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
    // Odpowiedź bez końca (zawieszone łącze do drugiego serwera) kończy się błędem podglądu, a nie wiecznym ładowaniem.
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
