import { bajty, ilosc, procent } from "../../wspolne/formatowanie.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { ladowanie, bladPobierania } from "../../wspolne/elementy-config.js";
import { pakietNaZadanieBlad, pakietNaZadanieGotowy, ponowPakietNaZadanie, zaladujPakietNaZadanie } from "../../wspolne/pakiet-na-zadanie.js";
import { akcjeUslugi, uslugi } from "../uslugi/uslugi.js";
import { zadaniaZStanu, nazwaZadania } from "../zadania/zadania.js";
import { kontenery, problemKontenera } from "../kontenery/kontenery.js";
import { podsumowaniePorzadku } from "../procesy/procesy.js";
import { aktualizacjeSerwera, liczbyAktualizacji } from "../aktualizacje/aktualizacje.js";

/* ---------- Centrum napraw w programie głównym: propozycje napraw ze stanu serwera i ocena kafla; widok obszaru (centrum-napraw.js) jest w pakiecie
   na żądanie „obszary” (`GET /api/pakiet?nazwa=obszary`), bo strona główna ma budżet bajtów. ---------- */
const PROG_PAMIECI_DOSTEPNEJ = 0.1;
export const PROG_DYSKU_PROC = 90;

function propozycja(o) {
  return { ...o, id: o.akcja + "|" + JSON.stringify(o.cel) };
}

/* Propozycje napraw dla jednego serwera, od najpilniejszych; bez napraw, których serwer i tak by odmówił (np. usługa bez akcji restartu). */
export function propozycjeNapraw(nazwa, st) {
  const wynik = [];
  for (const u of uslugi(st).filter((x) => x.stan === "awaria" && !x.dodatkowa)) {
    if (!akcjeUslugi(u).includes("restart-uslugi")) continue;
    wynik.push(propozycja({
      serwer: nazwa, akcja: "restart-uslugi", cel: { jednostka: u.jednostka }, obszar: "uslugi", poziom: "krytyczne",
      problem: "Usługa " + u.jednostka + " zatrzymała się z błędem.", naprawa: "Uruchom usługę ponownie", ryzyko: u.krytyczna ? "wysokie" : "niskie",
      cofniecie: "Restartu nie trzeba cofać; jeśli usługa znów padnie, przyczynę pokaże jej dziennik.", etykieta: "Restart " + u.jednostka,
    }));
  }
  for (const z of zadaniaZStanu(st).filter((x) => x.wynik === "blad" && x.uruchom_mozliwe && !x.dziala_teraz)) {
    wynik.push(propozycja({
      serwer: nazwa, akcja: "uruchom-zadanie-teraz", cel: { jednostka: z.zadanie }, obszar: "zadania", poziom: "krytyczne",
      problem: "Zadanie " + nazwaZadania(z) + " zakończyło się błędem" + (z.komunikat ? ": " + z.komunikat : "."), naprawa: "Uruchom zadanie ponownie", ryzyko: z.kopia ? "srednie" : "niskie",
      cofniecie: "Uruchomienia nie da się zatrzymać z tej strony; harmonogram się nie zmienia.", etykieta: "Zadanie " + nazwaZadania(z),
    }));
  }
  for (const c of kontenery(st).filter((x) => problemKontenera(x) && (x.stan === "restartuje" || x.zdrowie === "chory"))) {
    wynik.push(propozycja({
      serwer: nazwa, akcja: "restartuj-kontener", cel: { kontener: c.nazwa }, obszar: "kontenery", poziom: "uwaga",
      problem: "Kontener " + c.nazwa + (c.stan === "restartuje" ? " ciągle się restartuje." : " zgłasza zły stan zdrowia."), naprawa: "Uruchom kontener ponownie", ryzyko: "srednie",
      cofniecie: "Tak: kontener można zatrzymać albo uruchomić z obszaru Kontenery.", etykieta: "Kontener " + c.nazwa,
    }));
  }
  const porzadek = podsumowaniePorzadku(st);
  if (porzadek && porzadek.grupy > 0) {
    wynik.push(propozycja({
      serwer: nazwa, akcja: "zakoncz-pozostalosci", cel: { wszystkie: true }, obszar: "procesy", poziom: "uwaga",
      problem: "Po zakończonych sesjach zostały procesy: " + ilosc(porzadek.grupy, "grupa", "grupy", "grup") + ", " + ilosc(porzadek.procesy, "proces", "procesy", "procesów") + ", " + (bajty(porzadek.pamiec_b) || "—") + ".",
      naprawa: "Zakończ wszystkie pozostałości", ryzyko: "niskie", cofniecie: "Nie. Zakończonych procesów nie da się przywrócić (to procesy bez sesji).", etykieta: "Pozostałości po sesjach",
    }));
  }
  const pamiec = st.pamiec || {};
  if (Number(pamiec.razem_b) > 0 && Number(pamiec.dostepne_b) / Number(pamiec.razem_b) < PROG_PAMIECI_DOSTEPNEJ) {
    wynik.push(propozycja({
      serwer: nazwa, akcja: "zwolnij-pamiec-podreczna", cel: {}, obszar: "pamiec", poziom: "uwaga",
      problem: "Dostępnej pamięci zostało " + procent(100 * Number(pamiec.dostepne_b) / Number(pamiec.razem_b)) + ".", naprawa: "Zwolnij pamięć podręczną (cache)", ryzyko: "niskie",
      cofniecie: "Nie trzeba: system sam z czasem wczyta dane z dysku z powrotem.", etykieta: "Pamięć podręczna",
    }));
  }
  const akt = aktualizacjeSerwera(st);
  const l = akt ? liczbyAktualizacji(akt) : null;
  if (l && l.znane && l.bezpieczenstwa > 0) {
    wynik.push(propozycja({
      serwer: nazwa, akcja: "aktualizuj-bezpieczenstwa", cel: {}, obszar: "aktualizacje", poziom: "uwaga",
      problem: "Czeka " + ilosc(l.bezpieczenstwa, "poprawka", "poprawki", "poprawek") + " bezpieczeństwa.", naprawa: "Zainstaluj poprawki bezpieczeństwa", ryzyko: "srednie",
      cofniecie: "Częściowo: pakiet można cofnąć ręcznie do poprzedniej wersji (apt), strona tego nie robi.", etykieta: "Poprawki bezpieczeństwa",
    }));
  }
  return wynik;
}

export function ocenaObszaruCentrumNapraw(ctx) {
  const n = propozycjeNapraw(ctx.nazwa, ctx.st).length;
  return n ? { poziom: "uwaga", fakt: ilosc(n, "naprawa do wykonania", "naprawy do wykonania", "napraw do wykonania"), znacznik: { tekst: String(n), poziom: "uwaga", etykieta: ilosc(n, "naprawa", "naprawy", "napraw") } }
    : { poziom: "ok", fakt: "Nic nie wymaga naprawy" };
}

/* Widok obszaru z pakietu „obszary”; do czasu załadowania — komunikat ładowania (pakiet ładuje się raz na sesję strony). */
export function trescCentrumNaprawLadowanie(ctx) {
  const api = pakietNaZadanieGotowy("obszary");
  if (api) return api.trescCentrumNapraw(ctx);
  zaladujPakietNaZadanie("obszary");
  const blad = pakietNaZadanieBlad("obszary");
  return { tresc: [blad ? bladPobierania("Nie udało się wczytać Centrum napraw: " + blad, () => ponowPakietNaZadanie("obszary"), "centrum-napraw|pakiet-blad")
    : h("div", { klucz: "centrum-napraw|pakiet" }, ladowanie("Wczytuję Centrum napraw…", "centrum-napraw|pakiet-ladowanie"))] };
}
