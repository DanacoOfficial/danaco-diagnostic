import { app } from "./stale.js";

/* ---------- Połączenie strony z usługą diagnostyki ----------
   Strona ma połączenie, gdy działa w trybie „na żywo”, ma sesję i adres usługi. Jedna definicja zastępuje lokalne predykaty komponentów (`printerConnected`, `cloudConnected`,
   `viewConnected`…). `serviceConnected()` czyta stan strony (`app`); `isServiceConnected(state)` jest tą samą regułą dla podanego obiektu (testy w Node). */
export function isServiceConnected(state) {
  return !!state && state.tryb === "na-zywo" && !!state.sesja && !!state.adres;
}

export function serviceConnected() {
  return isServiceConnected(app);
}
