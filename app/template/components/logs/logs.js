// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { formularzZarzadzania, pobierzOdczytZarzadzania, wpisZarzadzania } from "../../common/management.js";
import { ODCZYTY_PIERWSZE } from "../../common/management-registries.js";
import { obszarZPakietuLubBrak } from "../alerts/area-load.js";

/* ---------- Dzienniki systemowe: pobieranie wpisów i ocena kafla (program główny); widok (tabela z filtrami i panelem wpisu) jest w pakiecie „obszary” (`logs-view.js`) ---------- */
export const POZIOMY_DZIENNIKA = [[7, "Wszystkie wpisy"], [6, "Informacje i ważniejsze"], [5, "Uwagi i ważniejsze"], [4, "Ostrzeżenia i ważniejsze"], [3, "Błędy i ważniejsze"], [2, "Tylko krytyczne"]];

export const FORMULARZ_DZIENNIKA = { jednostka: "", przedzial: "1h", od: "", do: "", poziom: "7", szukaj: "" };

export function daneDziennika(ctx) {
  const w = wpisZarzadzania(ctx.nazwa + "|dzienniki");
  return { w, d: w.dane, f: formularzZarzadzania("dziennik|" + ctx.nazwa, FORMULARZ_DZIENNIKA) };
}

function czasDoUslugi(wartosc) {
  const t = Date.parse(wartosc);
  return Number.isFinite(t) ? new Date(t).toISOString().replace(/\.\d+Z$/, "Z") : null;
}

/* Ustawienia zakresu z formularza (bez `strona`, `kotwica`, `limit`, `offset`); porcje dokłada `logsPortionLoad` (`logs-model.js`, pakiet „obszary”). */
export function parametryDziennika(f) {
  const p = { przedzial: f.przedzial, poziom: Number(f.poziom) };
  if (f.jednostka.trim()) p.jednostka = f.jednostka.trim();
  if (f.szukaj.trim()) p.szukaj = f.szukaj.trim();
  if (f.przedzial === "dowolny") {
    p.od = czasDoUslugi(f.od);
    if (f.do) p.do = czasDoUslugi(f.do);
  }
  return p;
}

export function powodBledowFormularzaDziennika(f) {
  if (f.przedzial === "dowolny" && !czasDoUslugi(f.od)) return "Podaj początek przedziału.";
  if (f.przedzial === "dowolny" && f.do && Date.parse(f.od) >= Date.parse(f.do)) return "Początek przedziału musi być wcześniejszy niż koniec.";
  if (f.jednostka.trim() && !/^[A-Za-z0-9_\\][A-Za-z0-9@._:\\-]{0,119}\.(service|timer|socket|mount|path|target|slice|scope)$/.test(f.jednostka.trim())) return "Nazwa jednostki powinna kończyć się na .service, .timer, .socket albo podobnie.";
  return null;
}

/* Pierwsza porcja (100 najnowszych wpisów); `w.zapytanie` pamięta ustawienia zakresu, z którymi pobrano porcję, żeby kolejne (starsze) obejmowały ten sam zakres. */
export function pobierzDziennikSystemowy(serwer) {
  const f = formularzZarzadzania("dziennik|" + serwer, FORMULARZ_DZIENNIKA);
  const w = wpisZarzadzania(serwer + "|dzienniki");
  if (w.trwa) return;
  w.zapytanie = parametryDziennika(f);
  pobierzOdczytZarzadzania(serwer, "dziennik", Object.assign({ limit: 100 }, w.zapytanie), serwer + "|dzienniki");
}

ODCZYTY_PIERWSZE.dzienniki = (serwer) => pobierzDziennikSystemowy(serwer);

export function ocenaObszaruDzienniki() {
  return { poziom: "neutralna", fakt: "Dziennik systemowy: wpisy, filtry, szukanie" };
}

export function trescDzienniki(ctx) { return obszarZPakietuLubBrak(ctx, "logsAreaContent", "Dzienniki", "dzienniki", "Dzienniki są dostępne, gdy strona ma połączenie z usługą diagnostyki."); }
