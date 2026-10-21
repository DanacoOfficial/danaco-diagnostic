import { ilosc } from "../../wspolne/formatowanie.js";
import { trescObszaruZPakietu } from "../../wspolne/pakiet-na-zadanie.js";
import { alarmyPosortowane } from "../alarm/alarm.js";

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

export function trescAlarmy(ctx) { return trescObszaruZPakietu(ctx, "alarmsAreaContent", "Alarmy", "alarmy"); }
