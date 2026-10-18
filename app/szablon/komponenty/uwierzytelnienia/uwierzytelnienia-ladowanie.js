import { ilosc, tablica } from "../../wspolne/formatowanie.js";
import { wpisZarzadzania } from "../../wspolne/zarzadzanie.js";
import { trescObszaruZPakietu } from "../../wspolne/pakiet-na-zadanie.js";

/* Uwierzytelnienia: ocena kafla ze sprawdzenia kluczy GitHub, ładowanie widoku z pakietu „obszary” (README). */
export function kluczTokenowGithub(serwer, test) { return serwer + "|tokeny-github" + (test ? "|test" : ""); }

export function ocenaObszaruUwierzytelnienia(ctx) {
  const w = wpisZarzadzania(kluczTokenowGithub(ctx.nazwa, true));
  const d = w.dane;
  if (!d || !d.sprawdzono) return { poziom: "neutralna", fakt: "Otwórz, aby sprawdzić klucze GitHub" };
  const niewazne = tablica(d.tokeny).filter((t) => t.test && t.test.stan === "niewazny").length;
  if (niewazne) return { poziom: "krytyczne", fakt: ilosc(niewazne, "nieważny klucz GitHub", "nieważne klucze GitHub", "nieważnych kluczy GitHub"), znacznik: { tekst: String(niewazne), poziom: "krytyczne", etykieta: ilosc(niewazne, "nieważny klucz", "nieważne klucze", "nieważnych kluczy") } };
  return { poziom: "ok", fakt: "Klucze GitHub ważne (" + tablica(d.tokeny).length + ")" };
}

export function trescUwierzytelnieniaLadowanie(ctx) { return trescObszaruZPakietu(ctx, "trescUwierzytelnienia", "Uwierzytelnienia", "uwierzytelnienia"); }
