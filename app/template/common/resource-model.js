// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
/* ---------- Zasób z danymi: jeden obiekt stanu i jedna maszyna stanów (czysta logika bez DOM; testy w node) ----------
   Zastępuje cztery osobne implementacje zasobu (Wydania, Zlecenia, Drukarka, Danaco Config), które współistnieją do przebudowy widoków na klocki.
   Obiekt `Resource`: { state: idle | loading | refreshing | ready | empty | error | offline, data, error, fetchedAt, source }.
   - loading: pierwsze pobranie, brak danych; refreshing: kolejne pobranie, stare dane zostają na ekranie;
   - ready / empty: pobranie się udało (empty, gdy `isEmpty(data)`); error: pobranie się nie udało, stare dane zostają;
   - offline: strona nie ma połączenia z usługą (komunikat pokazuje tylko baner globalny).
   Odpowiedź starsza niż najnowsze żądanie jest odrzucana, więc wolna odpowiedź nie nadpisze nowszej. */
import { MESSAGES } from "./labels.js";

export const RESOURCE_STATES = ["idle", "loading", "refreshing", "ready", "empty", "error", "offline"];

/* Dane puste: brak wartości, pusta tablica, pusty obiekt albo obiekt z jedyną listą `items`/`wpisy` bez elementów. */
export function isEmptyData(data) {
  if (data === null || data === undefined) return true;
  if (Array.isArray(data)) return data.length === 0;
  if (typeof data === "object") return Object.keys(data).length === 0;
  return false;
}

/* options: { source ("auto" | "manual"), isEmpty (funkcja danych), data (dane początkowe), fetchedAt (ms) }. */
export function createResource(options) {
  const opts = options || {};
  const resource = {
    state: "idle", data: null, error: null, fetchedAt: null, source: opts.source || "manual", requestId: 0,
    isEmpty: typeof opts.isEmpty === "function" ? opts.isEmpty : isEmptyData, reload: null,
  };
  if (opts.data !== undefined && opts.data !== null) {
    resource.data = opts.data;
    resource.fetchedAt = opts.fetchedAt === undefined ? null : opts.fetchedAt;
    resource.state = resource.isEmpty(opts.data) ? "empty" : "ready";
  }
  return resource;
}

export function hasData(resource) {
  return resource.data !== null && resource.data !== undefined;
}

/* Rozpoczyna pobranie: zwraca numer żądania. Stare dane zostają (refreshing), bez danych jest loading. */
export function beginLoad(resource) {
  resource.requestId += 1;
  resource.state = hasData(resource) ? "refreshing" : "loading";
  return resource.requestId;
}

/* Kończy pobranie powodzeniem. Zwraca false, gdy odpowiedź jest już nieaktualna (nowsze żądanie albo zmiana na offline). */
export function resolveLoad(resource, requestId, data, now) {
  if (requestId !== resource.requestId) return false;
  resource.data = data;
  resource.error = null;
  resource.fetchedAt = now === undefined ? Date.now() : now;
  resource.state = resource.isEmpty(data) ? "empty" : "ready";
  return true;
}

/* Powód błędu jako krótki tekst bez końcowej kropki: z wyjątku, tekstu albo obiektu `{ message }`. */
export function errorReason(error) {
  const raw = error && typeof error === "object" ? (error.message || error.komunikat || error.powod) : error;
  const text = typeof raw === "string" ? raw.trim().replace(/\.+$/, "") : "";
  return text || MESSAGES.noReason;
}

/* Kończy pobranie błędem; dane z poprzedniego pobrania zostają (widok pokaże je z napisem „dane sprzed N min”). */
export function rejectLoad(resource, requestId, error) {
  if (requestId !== resource.requestId) return false;
  resource.error = { message: errorReason(error), code: error && typeof error === "object" && error.code ? String(error.code) : null };
  resource.state = "error";
  return true;
}

/* Utrata połączenia: komunikat ma tylko baner globalny; dane (jeśli są) zostają. Unieważnia trwające żądania. */
export function goOffline(resource) {
  resource.requestId += 1;
  resource.state = "offline";
}

/* Powrót połączenia: zasób wraca do stanu zgodnego z danymi (ready, empty albo idle, gdy nic nie pobrano). */
export function goOnline(resource) {
  if (resource.state !== "offline") return;
  resource.state = hasData(resource) ? (resource.isEmpty(resource.data) ? "empty" : "ready") : "idle";
}

/* Opis wieku danych: „dane sprzed 8 s”, „dane sprzed 3 min”, „dane sprzed 2 godz.”, „dane sprzed 3 dni”; null, gdy nic nie pobrano. */
export function dataAge(resource, now) {
  if (resource.fetchedAt === null || resource.fetchedAt === undefined) return null;
  const seconds = Math.max(0, Math.round(((now === undefined ? Date.now() : now) - resource.fetchedAt) / 1000));
  if (seconds < 60) return MESSAGES.dataAge(seconds + " s");
  if (seconds < 3600) return MESSAGES.dataAge(Math.floor(seconds / 60) + " min");
  if (seconds < 86400) return MESSAGES.dataAge(Math.floor(seconds / 3600) + " godz.");
  return MESSAGES.dataAge(Math.floor(seconds / 86400) + " dni");
}

/* Opis świeżości dla wskaźnika szkieletu (`freshnessIndicator`): ten sam zasób może być źródłem „odczytu” sekcji. */
export function resourceFreshness(resource) {
  return { at: resource.fetchedAt, source: resource.source, connected: resource.state !== "offline" };
}

/* Pobranie z obsługą stanów: `fetcher()` zwraca dane (albo obietnicę); `onChange(resource)` rysuje widok po każdej zmianie stanu.
   Trwające pobranie nie jest powtarzane (zwraca tę samą obietnicę), chyba że `force`. */
export function loadResource(resource, fetcher, options) {
  const opts = options || {};
  const onChange = typeof opts.onChange === "function" ? opts.onChange : () => {};
  const now = typeof opts.now === "function" ? opts.now : Date.now;
  if (resource.pending && !opts.force) return resource.pending;
  const requestId = beginLoad(resource);
  onChange(resource);
  const pending = Promise.resolve().then(fetcher).then(
    (data) => { if (resolveLoad(resource, requestId, data, now())) onChange(resource); return resource; },
    (error) => { if (rejectLoad(resource, requestId, error)) onChange(resource); return resource; },
  ).finally(() => { if (resource.pending === pending) resource.pending = null; });
  resource.pending = pending;
  return pending;
}

/* Wiąże zasób z funkcją pobrania: `resource.reload()` (przycisk „Spróbuj ponownie” i odświeżanie ręczne) pobiera dane od nowa. */
export function bindResource(resource, fetcher, options) {
  resource.reload = () => loadResource(resource, fetcher, Object.assign({}, options, { force: true }));
  return resource;
}
