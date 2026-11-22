// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { bajty, ilosc } from "../../common/formatting.js";
import { trescObszaruZPakietu } from "../../common/on-demand-package.js";
import { akcjeUslugi, uslugi } from "../services/services.js";
import { zadaniaZStanu, nazwaZadania } from "../tasks/tasks.js";
import { kontenery, problemKontenera } from "../containers/containers.js";
import { podsumowaniePorzadku } from "../processes/processes.js";
import { aktualizacjeSerwera, liczbyAktualizacji } from "../updates/updates.js";
import { plakietka } from "../badge/badge.js";
import { przyciskAkcji } from "../button/button.js";
import { otworzOknoAkcji } from "../repair-window/repair-window.js";
import { stanSerweraPoNazwie } from "../../common/for-areas.js";

/* ---------- Centrum napraw w programie głównym: propozycje napraw ze stanu serwera i ocena kafla; widok obszaru (repair-center.js) jest w pakiecie
   na żądanie „obszary” (`GET /api/pakiet?nazwa=obszary`), bo strona główna ma budżet bajtów. ---------- */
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
  /* Zwolnienie pamięci podręcznej nie jest naprawą braku pamięci (pamięć dostępna po nim nie rośnie), więc nie jest tu proponowane;
     zostaje jako ręczna czynność z opisem w obszarze Naprawy. */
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

export function sekcjaKolejki(st) {
  const s = st && st.repair_queue;
  return s && s.enabled === true && Array.isArray(s.ready) ? s : null;
}

export function kontekstPozycjiKolejki(p) {
  const pl = p.plan || {};
  return {
    serwer: p.server, akcja: p.action, cel: p.target, kolejka: p.id, tytul: "Zatwierdzić naprawę?", przycisk: "Zatwierdź", tytulSukcesu: "Naprawa zatwierdzona",
    fakty: [["Serwer", p.server], ["Problem", p.problem]], coSieStanie: [p.name], ryzyko: { poziom: pl.risk || "srednie", powod: p.problem }, ostrzezenia: [],
  };
}

export function liczbaDoZatwierdzenia(nazwy) {
  const s = nazwy.map((n) => sekcjaKolejki(stanSerweraPoNazwie(n))).filter(Boolean);
  return s.length ? String(s.reduce((suma, x) => suma + x.ready.length, 0)) : null;
}

export function przyciskiNaprawyKolejki(a, nazwa, st, ctx, klucz) {
  const n = a.naprawa;
  const s = sekcjaKolejki(st);
  const p = n && s && n.state === "ready" ? s.ready.find((x) => x.id === n.id) : null;
  if (n && n.state !== "ready") return [plakietka("uwaga", "Naprawa w toku", null, klucz + "|naprawa")];
  return p ? [przyciskAkcji({
    klucz: klucz + "|naprawa", tekst: "Zatwierdź naprawę: " + p.name, maly: true, dostepna: !ctx.blokada, powodBlokady: ctx.blokada, opis: "Otwiera okno z poleceniem, kontrolami, cofnięciem i ryzykiem tej naprawy.",
    dziala: () => otworzOknoAkcji(kontekstPozycjiKolejki(p)),
  })] : [];
}

export function ocenaObszaruCentrumNapraw(ctx) {
  const s = sekcjaKolejki(ctx.st);
  const n = s ? s.ready.length : propozycjeNapraw(ctx.nazwa, ctx.st).length;
  const co = s ? " do zatwierdzenia" : " do wykonania";
  return n ? { poziom: "uwaga", fakt: ilosc(n, "naprawa" + co, "naprawy" + co, "napraw" + co), znacznik: { tekst: String(n), poziom: "uwaga", etykieta: ilosc(n, "naprawa", "naprawy", "napraw") } }
    : { poziom: "ok", fakt: "Nic nie wymaga naprawy" };
}

/* Widok obszaru z pakietu „obszary”; do czasu załadowania — komunikat ładowania (pakiet ładuje się raz na sesję strony). */
export function trescCentrumNaprawLadowanie(ctx) { return trescObszaruZPakietu(ctx, "trescCentrumNapraw", "Centrum napraw", "centrum-napraw"); }
