import { STREFA_CZASOWA, app } from "./stale.js";

/* ---------- Formatowanie ---------- */
const formatyLiczb = {};

function formatLiczby(miejsca, stale) {
  const klucz = miejsca + (stale ? "s" : "");
  if (!formatyLiczb[klucz]) {
    formatyLiczb[klucz] = new Intl.NumberFormat("pl-PL", { minimumFractionDigits: stale ? miejsca : 0, maximumFractionDigits: miejsca });
  }
  return formatyLiczb[klucz];
}

/* `stale` wymusza stałą liczbę miejsc po przecinku — w kolumnach liczbowych „12,5 %” obok „13 %” utrudnia porównywanie (A07-22). */
export function liczba(x, miejsca, stale) {
  return Number.isFinite(x) ? formatLiczby(miejsca === undefined ? 1 : miejsca, !!stale).format(x) : null;
}

export function procent(x, miejsca, stale) {
  const t = liczba(x, miejsca, stale);
  return t === null ? null : t + "%";
}

const JEDNOSTKI_BAJTOW = ["B", "KiB", "MiB", "GiB", "TiB", "PiB"];

export function bajty(b) {
  if (!Number.isFinite(b)) return null;
  let v = Math.abs(b);
  let i = 0;
  while (v >= 1024 && i < JEDNOSTKI_BAJTOW.length - 1) { v /= 1024; i += 1; }
  const miejsca = i <= 1 ? 0 : (i === 2 ? (v >= 10 ? 0 : 1) : 1);
  return liczba(v, miejsca) + "\u00a0" + JEDNOSTKI_BAJTOW[i];
}

export function bajtyCzesci(b) {
  const t = bajty(b);
  if (t === null) return null;
  const i = t.lastIndexOf("\u00a0");
  return { wartosc: t.slice(0, i), jednostka: t.slice(i + 1) };
}

const fCzas = new Intl.DateTimeFormat("pl-PL", { timeZone: STREFA_CZASOWA, hour: "2-digit", minute: "2-digit", hourCycle: "h23" });

export const fCzasSek = new Intl.DateTimeFormat("pl-PL", { timeZone: STREFA_CZASOWA, hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" });

export const fDataKrotka = new Intl.DateTimeFormat("pl-PL", { timeZone: STREFA_CZASOWA, day: "numeric", month: "short" });

export const fDzien = new Intl.DateTimeFormat("en-CA", { timeZone: STREFA_CZASOWA, year: "numeric", month: "2-digit", day: "2-digit" });

export function ms(iso) {
  if (typeof iso !== "string") return null;
  const t = Date.parse(iso);
  return Number.isFinite(t) ? t : null;
}

export function godzina(iso, sekundy) {
  const t = ms(iso);
  return t === null ? null : (sekundy ? fCzasSek : fCzas).format(t);
}

export function odniesienie() {
  const t = app.stan ? ms(app.stan.wygenerowano) : null;
  return t === null ? Date.now() : t;
}

/* Dzień kalendarzowy obok danego (`przesuniecie` w dobach) liczony na dacie, nie w milisekundach: doby zmiany czasu mają 23 albo 25 godzin. */
function dzienObok(dzienIso, przesuniecie) {
  const [rok, miesiac, dzien] = dzienIso.split("-").map(Number);
  return new Date(Date.UTC(rok, miesiac - 1, dzien + przesuniecie)).toISOString().slice(0, 10);
}

export function dataGodzina(iso, ref) {
  const t = ms(iso);
  if (t === null) return null;
  // Strona z pliku bywa sprzed dni, więc „dziś” i „wczoraj” mają sens tylko przy połączeniu z usługą (D-38); inaczej data bezwzględna.
  if (app.tryb !== "na-zywo") return fDataKrotka.format(t) + ", " + fCzas.format(t);
  const baza = ref === undefined ? odniesienie() : ref;
  const dzien = fDzien.format(t);
  const dzisiaj = fDzien.format(baza);
  if (dzien === dzisiaj) return "dziś " + fCzas.format(t);
  if (dzien === dzienObok(dzisiaj, -1)) return "wczoraj " + fCzas.format(t);
  if (dzien === dzienObok(dzisiaj, 1)) return "jutro " + fCzas.format(t);
  return fDataKrotka.format(t) + ", " + fCzas.format(t);
}

export function mnoga(n, jedna, kilka, wiele) {
  const k = Math.abs(n);
  if (k === 1) return jedna;
  const j = k % 10;
  const d = k % 100;
  if (j >= 2 && j <= 4 && !(d >= 12 && d <= 14)) return kilka;
  return wiele;
}

export function ilosc(n, jedna, kilka, wiele) {
  return n + " " + mnoga(n, jedna, kilka, wiele);
}

export function wiek(s) {
  if (!Number.isFinite(s) || s < 0) return null;
  const c = Math.floor(s);
  if (c < 60) return c + " s";
  const m = Math.floor(c / 60);
  if (m < 60) return m + " min";
  const g = Math.floor(m / 60);
  if (g < 24) {
    const r = m % 60;
    return g + " godz." + (r ? " " + r + " min" : "");
  }
  const d = Math.floor(g / 24);
  const r = g % 24;
  return d + " " + mnoga(d, "dzień", "dni", "dni") + (r ? " " + r + " godz." : "");
}

export function zKropka(t) {
  return t.endsWith(".") ? t : t + ".";
}

export function wiekOd(iso) {
  const t = ms(iso);
  return t === null ? null : wiek((odniesienie() - t) / 1000);
}

export function pierwszaWielka(t) {
  return t ? t.charAt(0).toUpperCase() + t.slice(1) : t;
}

export function pobierz(obiekt, ...sciezka) {
  let w = obiekt;
  for (const k of sciezka) {
    if (w === null || w === undefined) return undefined;
    w = w[k];
  }
  return w;
}

export function tablica(x) {
  return Array.isArray(x) ? x : [];
}

export function tekstLub(x, domyslnie) {
  return typeof x === "string" && x ? x : domyslnie;
}

export function liczbaLub(x, domyslnie) {
  return Number.isFinite(x) ? x : domyslnie;
}

export function zakres(x, min, max) {
  return Math.max(min, Math.min(max, x));
}

export function bezUslugi(nazwa) {
  return typeof nazwa === "string" ? nazwa.replace(/\.service$/, "") : nazwa;
}
