// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { pobierz } from "../../common/formatting.js";
import { pobierzOdczytZarzadzania, wpisZarzadzania } from "../../common/management.js";
import { kolejnoscSerwerow, wylaczony } from "../../common/servers.js";
import { serviceConnected } from "../../common/service-connection.js";
import { ODCZYT_SESJI_CLAUDE, kluczListySesjiClaude, wierszeSesjiClaude } from "../code-cli-sessions/code-cli-sessions.js";
import { sessionsBuild } from "./sessions-model.js";

/* ---------- Sesje: warstwa danych strony `#/sesje` ----------
   Nie ma własnego wykazu: sesje zapisane i procesy sesji to te same odczyty, co w obszarze „Sesje Claude” (odczyt `sesje-claude` i stan serwera, wspólna pamięć odczytów
   `app.zarzadzanie`), a podagenci, koszt i model sesji pochodzą z odczytu `sesje-dodatki` tego samego mechanizmu (na drugim serwerze przez SSH). Po każdej czynności
   okno potwierdzenia zeruje `pobrano` wszystkich odczytów, więc kolejne rysowanie strony pobiera je od nowa. */
const SESSIONS_READ_EXTRAS = "sesje-dodatki";
const SESSIONS_READ_STEPS = "sesje-kroki";
export const SESSIONS_MAX_AGE_MS = 60000;

export function sessionsServers() {
  return kolejnoscSerwerow().filter((name) => !wylaczony(pobierz(app.stan, "serwery", name)));
}

function sessionsExtrasKey(server) {
  return server + "|" + SESSIONS_READ_EXTRAS;
}

/* Pobiera listy i dodatki wszystkich serwerów, gdy są starsze niż minuta (albo na żądanie); wołane przy każdym rysowaniu widoku. */
export function sessionsEnsure(force) {
  if (!serviceConnected()) return;
  for (const server of sessionsServers()) {
    for (const [read, key] of [[ODCZYT_SESJI_CLAUDE, kluczListySesjiClaude(server)], [SESSIONS_READ_EXTRAS, sessionsExtrasKey(server)]]) {
      const entry = wpisZarzadzania(key);
      if (!entry.trwa && (force || Date.now() - entry.pobrano >= SESSIONS_MAX_AGE_MS)) pobierzOdczytZarzadzania(server, read, {}, key);
    }
  }
}

/* Po zbiorczej czynności (okno zaznaczania nie zeruje odczytów, jak okno pojedynczej czynności) odczyty są pobierane od nowa przy najbliższym rysowaniu. */
export function sessionsInvalidate(results) {
  for (const entry of Object.values(app.zarzadzanie)) entry.pobrano = 0;
  return results;
}

export function sessionsFetchedAt() {
  const times = sessionsServers().map((server) => (app.zarzadzanie[kluczListySesjiClaude(server)] || { pobrano: 0 }).pobrano).filter((t) => t > 0);
  return times.length ? new Date(Math.min(...times)).toISOString() : null;
}

/* Stan pobierania: serwery, których lista sesji jeszcze nie przyszła, błędy list (serwer bez listy) i błędy dodatków (strona działa dalej bez podagentów i kosztów). */
export function sessionsStatus() {
  const loading = [];
  const listErrors = [];
  const extrasErrors = [];
  for (const server of sessionsServers()) {
    const list = app.zarzadzanie[kluczListySesjiClaude(server)];
    const extras = app.zarzadzanie[sessionsExtrasKey(server)];
    if (!list || (!list.dane && !list.blad)) loading.push(server);
    else if (!list.dane) listErrors.push({ server, text: list.blad });
    if (extras && extras.blad && !extras.dane) extrasErrors.push({ server, text: extras.blad });
  }
  return { loading, listErrors, extrasErrors };
}

export function sessionsExtras() {
  const result = {};
  for (const server of sessionsServers()) {
    const entry = app.zarzadzanie[sessionsExtrasKey(server)];
    result[server] = entry && entry.dane ? entry.dane : null;
  }
  return result;
}

/* Wszystkie elementy strony: sesje i podagenci (patrz `sessionsBuild`); wiersze serwerów wyłączonych nie wchodzą. */
export function sessionsDataset() {
  const servers = sessionsServers();
  return Object.assign(sessionsBuild(wierszeSesjiClaude().filter((row) => servers.includes(row.serwer)), sessionsExtras(), Date.now()), { servers });
}

/* Ostatnie kroki sesji albo podagenta (odczyt `sesje-kroki`, same metadane); pobierane raz na minutę, dopóki szczegóły są otwarte. */
export function sessionsStepsKey(item) {
  return item.server + "|" + SESSIONS_READ_STEPS + "|" + item.id;
}

export function sessionsStepsEntry(item) {
  return wpisZarzadzania(sessionsStepsKey(item));
}

export function sessionsStepsSupported(item) {
  return item.kind === "agent" || (item.kind === "session" && !!item.row && !!item.row.zapis);
}

export function sessionsLoadSteps(item, force) {
  if (!serviceConnected() || !sessionsStepsSupported(item)) return;
  const entry = sessionsStepsEntry(item);
  if (entry.trwa || (!force && entry.pobrano && Date.now() - entry.pobrano < SESSIONS_MAX_AGE_MS)) return;
  pobierzOdczytZarzadzania(item.server, SESSIONS_READ_STEPS, item.kind === "agent" ? { agent: item.id } : { session: item.id }, sessionsStepsKey(item));
}
