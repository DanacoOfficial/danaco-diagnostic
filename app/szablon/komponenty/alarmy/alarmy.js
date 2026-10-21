import { ilosc } from "../../wspolne/formatowanie.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { trescObszaruZPakietu } from "../../wspolne/pakiet-na-zadanie.js";
import { pustyKomunikat } from "../komunikat/komunikat.js";
import { alarmyPosortowane, kartaAlarmu } from "../alarm/alarm.js";
import { obszarPolaczony } from "./area-load.js";

/* ---------- Alarmy: ocena kafla i ładowanie widoku z pakietu „obszary” (README); widok jest w `alarms-view.js` ---------- */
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

/* Bez połączenia z usługą pakietu nie da się pobrać: strona pokazuje alarmy z ostatniego zapisanego stanu (karty bez działań) i mówi, czego brakuje. */
export function trescAlarmy(ctx) {
  if (obszarPolaczony()) return trescObszaruZPakietu(ctx, "alarmsAreaContent", "Alarmy", "alarmy");
  const lista = alarmyPosortowane(ctx.st);
  return {
    statystyki: [],
    tresc: [pustyKomunikat("Tabela alarmów, wyciszanie i naprawy są dostępne, gdy strona ma połączenie z usługą diagnostyki. Poniżej alarmy z ostatniego zapisanego stanu.", "info"),
      lista.length ? h("ul", { klasa: "alarmy", klucz: "alarmy-zapisane" }, lista.map((a, i) => kartaAlarmu(a, ctx.nazwa, ctx.st, { pozycja: i, bezDzialan: true }))) : null],
  };
}
