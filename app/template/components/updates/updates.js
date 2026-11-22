// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { trescObszaruZPakietu } from "../../common/on-demand-package.js";
import { ilosc, liczbaLub, tablica, tekstLub } from "../../common/formatting.js";
import { OPISY } from "../../common/descriptions.js";
import { alarmyPosortowane } from "../alarm/alarm.js";

/* ---------- Aktualizacje systemu ---------- */
export const ETYKIETY_ZADANIA_AKTUALIZACJI = { sprawdz: "Sprawdzanie aktualizacji", bezpieczenstwa: "Instalacja poprawek bezpieczeństwa", wszystkie: "Instalacja wszystkich aktualizacji" };

export const STANY_ZADANIA_AKTUALIZACJI = { trwa: ["info", "Trwa"], gotowe: ["ok", "Gotowe"], blad: ["krytyczne", "Błąd"] };

export const WYNIKI_AUTOMATYCZNYCH_AKTUALIZACJI = { zainstalowano: "Zainstalowano poprawki", "nic-do-zrobienia": "Nic do zainstalowania", blad: "Zakończył się błędem" };

export const AKCJE_AKTUALIZACJI = ["sprawdz-aktualizacje", "aktualizuj-bezpieczenstwa", "aktualizuj-wszystkie"];

export const KOMUNIKAT_ZAJETEGO_APT = "Trwa inna instalacja, spróbuj za kilka minut.";

export function aktualizacjeSerwera(st) {
  const a = st && st.aktualizacje;
  return a && typeof a === "object" ? a : null;
}

export function liczbyAktualizacji(a) {
  const l = a && a.liczby && typeof a.liczby === "object" ? a.liczby : {};
  return {
    wszystkie: liczbaLub(l.wszystkie, 0), bezpieczenstwa: liczbaLub(l.bezpieczenstwa, 0), wstrzymane: liczbaLub(l.wstrzymane, 0),
    znane: typeof l.wszystkie === "number" && typeof l.bezpieczenstwa === "number",
  };
}

export function zadanieAktualizacji(a) {
  const z = a && a.zadanie && typeof a.zadanie === "object" ? a.zadanie : {};
  return {
    stan: STANY_ZADANIA_AKTUALIZACJI[z.stan] ? z.stan : "brak", rodzaj: z.rodzaj, start: z.start, koniec: z.koniec, przyczyna: tekstLub(z.przyczyna, null),
    wiersze: tablica(z.wiersze).filter((w) => typeof w === "string"),
  };
}

export function restartAktualizacji(a) {
  const r = a && a.restart && typeof a.restart === "object" ? a.restart : {};
  return { potrzebny: r.potrzebny === true, od: r.od, pakiety: tablica(r.pakiety).filter((x) => typeof x === "string") };
}

export function ocenaObszaruAktualizacje(ctx) {
  const a = aktualizacjeSerwera(ctx.st);
  if (!a) return { poziom: "neutralna", fakt: "Brak danych o aktualizacjach" };
  if (a.dostepne === false) return { poziom: "neutralna", fakt: "Nie udało się odczytać" };
  if (!a.zmierzono) return { poziom: "neutralna", fakt: "Sprawdzam aktualizacje" };
  const l = liczbyAktualizacji(a);
  const r = restartAktualizacji(a);
  const ostrzezenia = alarmyPosortowane(ctx.st).filter((x) => x.obszar === "aktualizacje");
  const poziom = ostrzezenia.length ? "uwaga" : (l.bezpieczenstwa || r.potrzebny ? "info" : "ok");
  const fakt = [l.bezpieczenstwa ? ilosc(l.bezpieczenstwa, "poprawka bezpieczeństwa", "poprawki bezpieczeństwa", "poprawek bezpieczeństwa") : "Brak poprawek bezpieczeństwa", r.potrzebny ? "czeka restart" : null].filter(Boolean).join(", ");
  let znacznik = null;
  if (l.bezpieczenstwa) znacznik = { tekst: String(l.bezpieczenstwa), poziom: "uwaga", etykieta: ilosc(l.bezpieczenstwa, "poprawka bezpieczeństwa czeka", "poprawki bezpieczeństwa czekają", "poprawek bezpieczeństwa czeka") };
  else if (r.potrzebny) znacznik = { tekst: "!", poziom: "uwaga", etykieta: "Serwer czeka na ponowne uruchomienie" };
  return { poziom, fakt, znacznik };
}

Object.assign(OPISY.kolumny.aktualizacje, {
  wstrzymanie: "Wstrzymany pakiet zostaje w obecnej wersji, także podczas automatycznych aktualizacji. Wymaga potwierdzenia.",
});

/* Treść obszaru jest w pakiecie „obszary” (`updates-view.js`); do czasu jego załadowania — komunikat, po błędzie — ponowienie. */
export function trescAktualizacje(ctx) { return trescObszaruZPakietu(ctx, "trescAktualizacjiWidok", "Aktualizacje", "aktualizacje"); }
