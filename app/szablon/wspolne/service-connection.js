import { app } from "./stale.js";

/* Połączenie strony z usługą: tryb „na żywo”, sesja i adres (stan strony `app` albo podany obiekt). Zastępuje `printerConnected`, `cloudConnected`, `viewConnected`… */
export function serviceConnected(state = app) {
  return !!state && state.tryb === "na-zywo" && !!state.sesja && !!state.adres;
}
