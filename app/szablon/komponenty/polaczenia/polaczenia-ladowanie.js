import { app } from "../../wspolne/stale.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { ilosc, tablica } from "../../wspolne/formatowanie.js";
import { ladowanie, bladPobierania } from "../../wspolne/elementy-config.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { pakietNaZadanieBlad, pakietNaZadanieGotowy, ponowPakietNaZadanie, zaladujPakietNaZadanie } from "../../wspolne/pakiet-na-zadanie.js";
import { bladZOdpowiedzi, zadanieUslugi } from "../okno-naprawy/okno-naprawy.js";

/* ---------- Połączenia w programie głównym: wynik ostatniego testu każdego serwera (POST /api/polaczenia/testuj), ocena kafla i ładowanie widoku
   z pakietu na żądanie „obszary” (polaczenia.js). Test niczego nie zmienia na serwerze i nie trafia do dziennika napraw. ---------- */
const LIMIT_TESTU_POLACZEN_MS = 70000;
const testyPolaczen = new Map();

export function wynikTestuPolaczen(serwer) {
  return testyPolaczen.get(serwer) || { dane: null, trwa: false, blad: null, pobrano: 0 };
}

/** Test połączeń serwera; `wymus` — także gdy wynik już jest (przycisk „Testuj ponownie”, wynik naprawy). */
export async function testujPolaczenia(serwer, wymus) {
  const w = wynikTestuPolaczen(serwer);
  if (w.trwa || (!wymus && w.pobrano) || app.tryb !== "na-zywo" || !app.sesja || !app.adres) return;
  testyPolaczen.set(serwer, { ...w, trwa: true, blad: null });
  odswiezWidok();
  const r = await zadanieUslugi("/api/polaczenia/testuj", { serwer }, LIMIT_TESTU_POLACZEN_MS);
  const ok = r.siec && r.dane && r.dane.ok === true;
  testyPolaczen.set(serwer, { dane: ok ? r.dane : w.dane, trwa: false, blad: ok ? null : bladZOdpowiedzi(r).komunikat, pobrano: Date.now() });
  odswiezWidok();
}

export function ocenaObszaruPolaczenia(ctx) {
  const d = wynikTestuPolaczen(ctx.nazwa).dane;
  if (!d) return { poziom: "neutralna", fakt: "Otwórz, aby przetestować połączenia" };
  const zle = tablica(d.polaczenia).filter((p) => p && p.stan !== "ok");
  if (!zle.length) return { poziom: "ok", fakt: "Wszystkie połączenia działają (" + tablica(d.polaczenia).length + ")" };
  const poziom = zle.some((p) => p.stan === "blad") ? "krytyczne" : "uwaga";
  return { poziom, fakt: ilosc(zle.length, "połączenie nie działa", "połączenia nie działają", "połączeń nie działa"), znacznik: { tekst: String(zle.length), poziom, etykieta: ilosc(zle.length, "problem", "problemy", "problemów") } };
}

export function trescPolaczeniaLadowanie(ctx) {
  const api = pakietNaZadanieGotowy("obszary");
  if (api) return api.trescPolaczenia(ctx);
  zaladujPakietNaZadanie("obszary");
  const blad = pakietNaZadanieBlad("obszary");
  return { tresc: [blad ? bladPobierania("Nie udało się wczytać obszaru Połączenia: " + blad, () => ponowPakietNaZadanie("obszary"), "polaczenia|pakiet-blad")
    : h("div", { klucz: "polaczenia|pakiet" }, ladowanie("Wczytuję obszar Połączenia…", "polaczenia|pakiet-ladowanie"))] };
}
