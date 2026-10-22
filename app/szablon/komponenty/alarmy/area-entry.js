import { app } from "../../wspolne/stale.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { pobierzObszarZarzadzania } from "../../wspolne/zarzadzanie.js";
import { errorReason } from "../../wspolne/resource-model.js";
import { resourceView } from "../resource-state/resource-state.js";

/* ---------- Zasób z wpisu odczytu { dane, blad, trwa, pobrano } dla widoków na klockach (obszary serwera i strony Utrzymania) ----------
   Mały moduł osobno od `area-kit.js` (działania zbiorcze, filtry w adresie), bo korzystają z niego różne pakiety widoków, a wspólny moduł dwóch pakietów trafia do programu głównego.
   `area-kit.js` udostępnia te funkcje dalej pod nazwami `areaEntryResource`, `areaEntryView` i `areaSafeId`. */
export function readEntryResource(entry, options) {
  const opts = options || {};
  const hasData = entry.dane !== null && entry.dane !== undefined;
  const connected = app.tryb === "na-zywo";
  let state;
  if (!connected) state = "offline";
  else if (hasData) state = entry.trwa ? "refreshing" : (entry.blad ? "error" : ((opts.isEmpty && opts.isEmpty(entry.dane)) ? "empty" : "ready"));
  else state = entry.blad ? "error" : "loading";
  return {
    state, data: hasData ? entry.dane : null, error: entry.blad ? { message: errorReason(entry.blad), code: null } : null,
    fetchedAt: entry.pobrano ? entry.pobrano : null, source: "auto", isEmpty: opts.isEmpty || (() => false), reload: opts.reload || (() => { pobierzObszarZarzadzania(app.trasa, true); odswiezWidok(); }),
  };
}

/* Widok zasobu z wpisu odczytu: opcje jak w `resourceView` (what, emptyWhat, height, render, nextStep) plus `reload` i `isEmpty`. */
export function entryView(key, entry, options) {
  const resource = readEntryResource(entry, options);
  return resourceView(resource, Object.assign({ key, onRetry: resource.reload }, options));
}

/* Identyfikator wiersza dozwolony w adresie (`?row=`, `?panel=`): tylko znaki z listy trasy, do 150 znaków; powtórzenia dostają kolejny numer (zbiór `used` wspólny dla jednej listy). */
export function safeEntryId(text, used) {
  const base = String(text).replace(/[^A-Za-z0-9_.:@\/+-]/g, "_").slice(0, 150) || "pozycja";
  let id = base;
  if (used) {
    let n = 1;
    while (used.has(id)) { n += 1; id = base + "_" + n; }
    used.add(id);
  }
  return id;
}
