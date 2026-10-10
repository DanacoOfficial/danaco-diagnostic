import { ilosc, ms, tekstLub, wiekOd } from "../../wspolne/formatowanie.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import { listaStopniowa } from "../lista-stopniowa/lista-stopniowa.js";
import { filtrListy, filtry, pustyPoFiltrze } from "../filtry/filtry.js";
import { blok } from "../blok/blok.js";
import { pustyKomunikat } from "../komunikat/komunikat.js";
import { alarmyPosortowane, kartaAlarmu } from "../alarm/alarm.js";
import { OBSZARY_ALARMOW } from "../../wspolne/dla-obszarow.js";
import { alarmyDzialaniaHistoria, wyciszenieAlarmu } from "../alarmy-dzialania/alarmy-dzialania.js";

/* ---------- Alarmy ---------- */
export function ocenaObszaruAlarmy(ctx) {
  const lista = alarmyPosortowane(ctx.st);
  const kryt = lista.filter((a) => a.poziom === "krytyczny").length;
  const ost = lista.filter((a) => a.poziom === "ostrzezenie").length;
  const info = lista.length - kryt - ost;
  const czesci = [kryt ? ilosc(kryt, "krytyczny", "krytyczne", "krytycznych") : null, ost ? ilosc(ost, "ostrzeżenie", "ostrzeżenia", "ostrzeżeń") : null, info ? ilosc(info, "informacja", "informacje", "informacji") : null].filter(Boolean);
  return {
    poziom: kryt ? "krytyczne" : (ost ? "uwaga" : (info ? "info" : "ok")),
    fakt: czesci.length ? czesci.join(", ") : "Brak alarmów",
    znacznik: kryt ? { tekst: String(kryt + ost), poziom: "krytyczne", etykieta: ilosc(kryt + ost, "alarm", "alarmy", "alarmów") } : (ost ? { tekst: String(ost), poziom: "uwaga", etykieta: ilosc(ost, "ostrzeżenie", "ostrzeżenia", "ostrzeżeń") } : null),
  };
}

export function trescAlarmy(ctx) {
  const lista = alarmyPosortowane(ctx.st);
  const klucz = ctx.nazwa + "|alarmy";
  const f = filtrListy(klucz);
  const listy = ["lista-alarmow"];
  const liczbaPoz = (p) => lista.filter((a) => a.poziom === p).length;
  const wyciszone = lista.filter((a) => wyciszenieAlarmu(a));
  const widoczne = lista.filter((a) => f.grupa === "wszystkie" || (f.grupa === "wyciszone" ? wyciszenieAlarmu(a) : a.poziom === f.grupa));
  const najdluzej = lista.reduce((a, x) => (ms(x.od) !== null && (a === null || ms(x.od) < ms(a.od)) ? x : a), null);
  return {
    statystyki: [
      { etykieta: "Krytyczne", wartosc: String(liczbaPoz("krytyczny")), opis: OPISY.stany.alarm.krytyczny },
      { etykieta: "Ostrzeżenia", wartosc: String(liczbaPoz("ostrzezenie")), opis: OPISY.stany.alarm.ostrzezenie },
      { etykieta: "Informacje", wartosc: String(liczbaPoz("informacja")), opis: OPISY.stany.alarm.informacja },
      { etykieta: "Najdłużej trwający", wartosc: najdluzej ? "od " + (wiekOd(najdluzej.od) || "chwili") : "—", slowna: true, kontekst: najdluzej ? tekstLub(OBSZARY_ALARMOW[najdluzej.obszar], "") : null },
      { etykieta: "Wyciszone", wartosc: String(wyciszone.length), opis: OPISY.alarmyDzialania.wyciszony },
    ],
    tresc: [blok({ klucz: "alarmy" },
      lista.length ? filtry({
        klucz, listy, etykieta: "Poziom alarmów",
        grupy: [
          { wartosc: "wszystkie", tekst: "Wszystkie", liczba: lista.length }, { wartosc: "krytyczny", tekst: "Krytyczne", liczba: liczbaPoz("krytyczny") },
          { wartosc: "ostrzezenie", tekst: "Ostrzeżenia", liczba: liczbaPoz("ostrzezenie") }, { wartosc: "informacja", tekst: "Informacje", liczba: liczbaPoz("informacja") },
          ...(wyciszone.length || f.grupa === "wyciszone" ? [{ wartosc: "wyciszone", tekst: "Wyciszone", liczba: wyciszone.length, opis: "Pokazuje tylko alarmy wyciszone na czas." }] : []),
        ],
      }) : null,
      lista.length
        ? h("div", { klucz: "lista|lista-alarmow", "data-lista": "lista-alarmow" }, listaStopniowa({
          klucz: "lista-alarmow", elementy: widoczne, start: 10, krok: 20,
          buduj: (w, poprzednio) => (w.length
            ? h("ul", { klasa: "alarmy", klucz: "alarmy-lista" }, w.map((a, i) => {
              const el = kartaAlarmu(a, ctx.nazwa, ctx.st, { pozycja: i });
              if (poprzednio !== null && i >= poprzednio) el.classList.add("tabela-nowy-wiersz");
              return el;
            }))
            : h("p", { klasa: "komunikat-pusty" }, pustyPoFiltrze(klucz, listy, f.grupa === "wyciszone" ? "Żaden alarm nie jest teraz wyciszony." : "Brak alarmów tego poziomu."))),
        }))
        : pustyKomunikat("Brak alarmów. Diagnostyka nie widzi żadnego problemu na tym serwerze.")),
    blok({ klucz: "historia-alarmow", kicker: "Dziennik", tytul: "Historia alarmów", podtytul: "Alarmy, które już minęły: od kiedy do kiedy trwały. Dane z obu serwerów, od najnowszego." },
      alarmyDzialaniaHistoria(ctx))],
  };
}
