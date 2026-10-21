import { formularzZarzadzania, pobierzOdczytZarzadzania, wpisZarzadzania } from "../../wspolne/zarzadzanie.js";
import { ODCZYTY_PIERWSZE } from "../../wspolne/rejestry-zarzadzania.js";
import { obszarZPakietuLubBrak } from "../alarmy/area-load.js";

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

function parametryDziennika(f, strona, kotwica) {
  const p = { przedzial: f.przedzial, poziom: Number(f.poziom), strona: strona || 1 };
  if (f.jednostka.trim()) p.jednostka = f.jednostka.trim();
  if (f.szukaj.trim()) p.szukaj = f.szukaj.trim();
  if (f.przedzial === "dowolny") {
    p.od = czasDoUslugi(f.od);
    if (f.do) p.do = czasDoUslugi(f.do);
  }
  if (kotwica) p.kotwica = kotwica;
  return p;
}

export function powodBledowFormularzaDziennika(f) {
  if (f.przedzial === "dowolny" && !czasDoUslugi(f.od)) return "Podaj początek przedziału.";
  if (f.przedzial === "dowolny" && f.do && Date.parse(f.od) >= Date.parse(f.do)) return "Początek przedziału musi być wcześniejszy niż koniec.";
  if (f.jednostka.trim() && !/^[A-Za-z0-9_\\][A-Za-z0-9@._:\\-]{0,119}\.(service|timer|socket|mount|path|target|slice|scope)$/.test(f.jednostka.trim())) return "Nazwa jednostki powinna kończyć się na .service, .timer, .socket albo podobnie.";
  return null;
}

export function pobierzDziennikSystemowy(serwer, strona, kotwica) {
  const f = formularzZarzadzania("dziennik|" + serwer, FORMULARZ_DZIENNIKA);
  const w = wpisZarzadzania(serwer + "|dzienniki");
  if (w.trwa) return;
  w.zapytanie = { strona: strona || 1 };
  pobierzOdczytZarzadzania(serwer, "dziennik", parametryDziennika(f, strona, kotwica), serwer + "|dzienniki");
}

ODCZYTY_PIERWSZE.dzienniki = (serwer) => pobierzDziennikSystemowy(serwer, 1, null);

export function ocenaObszaruDzienniki() {
  return { poziom: "neutralna", fakt: "Dziennik systemowy: wpisy, filtry, szukanie" };
}

export function trescDzienniki(ctx) { return obszarZPakietuLubBrak(ctx, "logsAreaContent", "Dzienniki", "dzienniki", "Dzienniki są dostępne, gdy strona ma połączenie z usługą diagnostyki."); }
