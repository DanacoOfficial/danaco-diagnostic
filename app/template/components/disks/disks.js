// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { trescObszaruZPakietu } from "../../common/on-demand-package.js";
import { liczbaLub, procent, tablica, tekstLub } from "../../common/formatting.js";
import { OPISY } from "../../common/descriptions.js";
import { gorszy, progi, stopien } from "../../common/ratings.js";
import { ETYKIETY_OCENY_OBSZARU } from "../../common/for-areas.js";
import { ODCZYTY_OBSZAROW } from "../../common/management-registries.js";

/* ---------- Dyski ---------- */
export function dyskiPosortowane(st) {
  return tablica(st.dyski).filter((d) => d && typeof d === "object").slice().sort((a, b) => liczbaLub(b.uzycie_proc, -1) - liczbaLub(a.uzycie_proc, -1));
}

export function ocenaObszaruDyski(ctx) {
  const lista = dyskiPosortowane(ctx.st);
  if (!lista.length) return { poziom: "uwaga", fakt: "Brak danych o dyskach" };
  const pr = progi();
  const d = lista[0];
  const sprzet = poziomZdrowiaDyskow(ctx.st);
  const poziom = gorszy(lista.reduce((a, x) => gorszy(gorszy(a, stopien(x.uzycie_proc, pr.dysk_proc)), stopien(x.inody_proc, pr.inody_proc)), null), sprzet === "ok" ? null : sprzet) || "ok";
  return { poziom, fakt: sprzet === "krytyczne" ? "Macierz RAID albo dysk w złym stanie" : "Najpełniejszy: " + tekstLub(d.punkt, "—") + ", " + (procent(d.uzycie_proc, 0) || "—"), znacznik: poziom === "ok" ? null : { tekst: "!", poziom, etykieta: ETYKIETY_OCENY_OBSZARU[poziom] } };
}

/* Treść obszaru jest w pakiecie „obszary” (`disks-view.js`); do czasu jego załadowania — komunikat, po błędzie — ponowienie. */
export function trescDyski(ctx) { return trescObszaruZPakietu(ctx, "trescDyskowWidok", "Dyski", "dyski"); }

/* ---------- Dyski: montowania i największe katalogi ---------- */
ODCZYTY_OBSZAROW.dyski = "montowania";

Object.assign(OPISY.zarzadzanie.kolumny, {
  montowania: {
    punkt: "Katalog, w którym system plików jest dołączony do drzewa katalogów serwera.",
    zrodlo: "Urządzenie, plik albo usługa, z której pochodzi system plików.",
    typ: "Rodzaj systemu plików, np. ext4, xfs, tmpfs albo overlay.",
    opcje: "Opcje montowania. „Tylko odczyt” oznacza, że nie da się tu zapisywać plików.",
    miejsce: "Ile miejsca zajmuje system plików i ile z niego zostało. Systemy wirtualne nie mają rozmiaru.",
  },
  pomiar: {
    katalog: "Podkatalog wskazanego katalogu, w obrębie tego samego systemu plików.",
    rozmiar: "Miejsce zajęte na dysku przez katalog razem z jego zawartością (jak w poleceniu du).",
    udzial: "Jaką część zmierzonego katalogu zajmuje ten podkatalog.",
  },
});

Object.assign(OPISY.zarzadzanie.przyciski, {
  zmierzKatalog: "Uruchamia w tle pomiar rozmiaru podkatalogów wskazanego katalogu poleceniem du z niskim priorytetem i limitem 90 sekund. Niczego nie zmienia na serwerze; wynik pojawi się na tej stronie.",
});

Object.assign(OPISY.zarzadzanie.pola, {
  sciezkaPomiaru: "Katalog, którego podkatalogi mają zostać zmierzone. Pomiar nie wychodzi poza jego system plików. Podpowiedzi to punkty montowania serwera.",
});

Object.assign(OPISY.zarzadzanie.kolumny.pomiar, {
  dzialania: "Zmierz podkatalogi tego katalogu, otwórz go w eksploratorze albo przenieś do kosza.",
});

Object.assign(OPISY.zarzadzanie.przyciski, {
  zmierzGlebiej: "Mierzy podkatalogi tego katalogu tym samym pomiarem (du, niski priorytet, limit 90 sekund). Niczego nie zmienia na serwerze.",
  zmierzWyzej: "Mierzy katalog nadrzędny zmierzonego katalogu. Niczego nie zmienia na serwerze.",
  otworzZmierzony: "Otwiera ten katalog w eksploratorze plików serwera.",
  usunZmierzony: "Przenosi katalog razem z zawartością do kosza serwera. Wymaga potwierdzenia w oknie. Do czasu czyszczenia kosza można go przywrócić.",
});

/* ---------- Dyski: macierze RAID i zdrowie dysków (tylko odczyt), przedrostek „zdrowie-dyskow” ---------- */
/* Dane idą ze stanu serwera (sekcja zdrowie_dyskow), więc blok nie wymaga osobnego pobierania. Strona niczego nie zmienia na dyskach ani w macierzach; wymianę dysku i odbudowę macierzy wykonuje administrator na serwerze. */
const POZIOMY_ZDROWIA_DYSKOW = { ok: "ok", uwaga: "uwaga", krytyczne: "krytyczne", krytyczny: "krytyczne" };

Object.assign(OPISY.zarzadzanie.kolumny, {
  macierze: {
    macierz: "Macierz RAID: kilka dysków połączonych w jedno urządzenie. RAID 0 daje szybkość i pojemność, ale nie daje żadnej nadmiarowości.",
    stan: "Czy macierz działa w komplecie. Zdegradowana macierz straciła dysk i jest o krok od utraty danych.",
    rozmiar: "Pojemność macierzy.",
    dyski: "Dyski (albo partycje dysków), z których składa się macierz.",
    gdzie: "Punkty montowania, w których macierz jest widoczna. Z menu można otworzyć katalog w eksploratorze plików.",
  },
  zdrowieDyskow: {
    dysk: "Dysk fizyczny z modelem. Dane pochodzą z odczytu stanu dysku (SMART).",
    stan: "Ocena zdrowia dysku na podstawie odczytu stanu, zużycia, błędów nośnika i temperatury.",
    zuzycie: "Jaką część deklarowanej trwałości zużył dysk. Od 80% warto planować wymianę.",
    temperatura: "Aktualna temperatura dysku.",
    bledy: "Liczba nieusuwalnych błędów danych zgłoszonych przez dysk. Każda wartość większa od zera jest sygnałem ostrzegawczym.",
    praca: "Jak długo dysk był włączony.",
  },
});

export function sekcjaZdrowiaDyskow(st) {
  const z = st && st.zdrowie_dyskow;
  return z && typeof z === "object" ? z : null;
}

function poziomZdrowiaDyskow(st) {
  const z = sekcjaZdrowiaDyskow(st);
  if (!z) return "ok";
  const oceny = tablica(z.macierze && z.macierze.lista).map((m) => m && m.ocena).concat(tablica(z.dyski && z.dyski.lista).map((d) => d && d.stan));
  return oceny.reduce((a, o) => gorszy(a, POZIOMY_ZDROWIA_DYSKOW[o] || null), null) || "ok";
}

