// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { CZAS, app } from "./stale.js";
import { dataGodzina, ilosc, ms, pobierz, tablica, tekstLub, wiek, wiekOd } from "./formatting.js";
import { komunikat } from "../components/message/message.js";
import { powodBlokadyNapraw } from "../components/button/button.js";
import { liczbaAlarmow } from "../components/alarm/alarm.js";
import { stanSerwera } from "./for-areas.js";

/* ---------- Serwery: kolejność, ocena, kontekst ---------- */
export function kolejnoscSerwerow() {
  const serwery = app.stan && app.stan.serwery && typeof app.stan.serwery === "object" ? app.stan.serwery : {};
  const k = tablica(app.stan && app.stan.kolejnosc).filter((n) => typeof n === "string" && serwery[n]);
  return k.length ? k : Object.keys(serwery);
}

const NAZWY_SEKCJI_STANU = { procesor: "procesor", pamiec: "pamięć", procesy: "procesy", kontenery: "kontenery", maszyny: "maszyny wirtualne", siec: "sieć", sesje: "sesje Claude", kosz: "kosz", zadania: "zadania zaplanowane" };

function niedostepneSekcje(st) {
  return st ? Object.keys(NAZWY_SEKCJI_STANU).filter((k) => st[k] && typeof st[k] === "object" && st[k].dostepne === false).map((k) => NAZWY_SEKCJI_STANU[k]) : [];
}

export function wylaczony(wpis) {
  return !!wpis && wpis.wylaczony === true;
}

export function werdykt(wpis, st) {
  if (wylaczony(wpis)) return { poziom: "neutralna", ikona: "neutralna", tekst: "Wyłączony", opis: "Diagnostyka nie sprawdza tego serwera." };
  if (!wpis || wpis.osiagalny === false) {
    return { poziom: "krytyczne", ikona: "krytyczne", tekst: "Brak łączności", opis: tekstLub(wpis && wpis.powod, "Serwer nie odpowiada.") };
  }
  const kryt = liczbaAlarmow(st, "krytyczny");
  const ost = liczbaAlarmow(st, "ostrzezenie");
  const brakujace = niedostepneSekcje(st);
  const opisBraku = brakujace.length ? "brak danych: " + brakujace.join(", ") : null;
  if (kryt) {
    return { poziom: "krytyczne", ikona: "krytyczne", tekst: "Wymaga reakcji", opis: [ilosc(kryt, "alarm krytyczny", "alarmy krytyczne", "alarmów krytycznych"), ost ? ilosc(ost, "ostrzeżenie", "ostrzeżenia", "ostrzeżeń") : null, opisBraku].filter(Boolean).join(", ") };
  }
  if (ost || brakujace.length) {
    return { poziom: "uwaga", ikona: "uwaga", tekst: "Wymaga uwagi", opis: [ost ? ilosc(ost, "ostrzeżenie", "ostrzeżenia", "ostrzeżeń") : null, opisBraku].filter(Boolean).join(", ") };
  }
  return { poziom: "ok", ikona: "ok", tekst: "Wszystko w porządku", opis: "Nie ma żadnych alarmów." };
}

export function kontekstSerwera(nazwa) {
  const wpis = pobierz(app.stan, "serwery", nazwa);
  const st = stanSerwera(wpis);
  const niedostepny = !wpis || wpis.osiagalny === false;
  return { nazwa, wpis, st, niedostepny, wylaczony: wylaczony(wpis), blokada: niedostepny ? "Serwer " + nazwa + " nie odpowiada, więc nie można na nim niczego naprawiać." : powodBlokadyNapraw(nazwa) };
}

export function opisSystemu(st) {
  if (!st) return "";
  const czesci = [];
  if (typeof st.system === "string") czesci.push(st.system);
  if (typeof st.jadro === "string") czesci.push("jądro " + st.jadro);
  if (st.rozruch) czesci.push("działa od " + (wiekOd(st.rozruch) || "krótko"));
  return czesci.join(", ");
}

export function znacznikSerwera(nazwa) {
  const wpis = pobierz(app.stan, "serwery", nazwa);
  if (wylaczony(wpis)) return null;
  if (!wpis || wpis.osiagalny === false) return { tekst: "!", poziom: "krytyczne", etykieta: "brak łączności" };
  const st = stanSerwera(wpis);
  const kryt = liczbaAlarmow(st, "krytyczny");
  const ost = liczbaAlarmow(st, "ostrzezenie");
  if (kryt) return { tekst: String(kryt + ost), poziom: "krytyczne", etykieta: ilosc(kryt + ost, "alarm", "alarmy", "alarmów") };
  if (ost) return { tekst: String(ost), poziom: "uwaga", etykieta: ilosc(ost, "ostrzeżenie", "ostrzeżenia", "ostrzeżeń") };
  return null;
}

export function uwagiOStanieSerwera(ctx) {
  if (ctx.wylaczony) return komunikat("info", "Serwer jest wyłączony. Diagnostyka go nie sprawdza i nie zgłasza dla niego alarmów.");
  if (ctx.niedostepny) {
    return komunikat("krytyczne", tekstLub(ctx.wpis && ctx.wpis.powod, "Brak połączenia z serwerem " + ctx.nazwa + ".") + (ctx.st && ctx.st.zebrano ? " Strona pokazuje ostatni znany stan z " + dataGodzina(ctx.st.zebrano) + "." : " Nie ma żadnego zapisanego stanu tego serwera."));
  }
  const t1 = ms(app.stan && app.stan.wygenerowano);
  const t2 = ms(ctx.st && ctx.st.zebrano);
  if (t1 !== null && t2 !== null && (t1 - t2) / 1000 > CZAS.staroscStanuS) {
    return komunikat("uwaga", "Dane tego serwera pochodzą sprzed " + wiek((t1 - t2) / 1000) + ". Usługa diagnostyki na nim mogła przestać zbierać dane.");
  }
  return null;
}
