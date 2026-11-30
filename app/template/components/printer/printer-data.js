// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { serviceConnected } from "../../common/service-connection.js";
import { zadanieJson } from "../../common/communication.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { bindResource, createResource } from "../../common/resource-model.js";
import { wylogujLokalnie } from "../login/login.js";
import { KOMUNIKATY_BLEDOW } from "../repair-window/repair-window.js";
import { PRINTER_OPTIONAL_CODES, printerApiClient } from "./printer-api.js";
import { printerBackups, printerHistoryEntries, printerList, printerQueueJobs } from "./printer-model.js";

/* ---------- Drukarka: dane karty jako zasoby `Resource` (wspolne/resource-model.js) ----------
   Każdy odczyt to jeden zasób ze stanem (loading, refreshing, ready, empty, error); widoki rysują go klockiem `resource-state`. Odczyty idą krótkimi, buforowanymi wywołaniami
   (jedna sesja EWS naraz): stan co najmniej 60 s, kolejka 30 s, reszta przy wejściu na kartę i po zmianie. Nowe odczyty usługi (kolejka, harmonogram i porównanie kopii)
   mogą jeszcze nie istnieć: 404 i 501 daje zasób z `{ unavailable: true }`, a widok pokazuje „jeszcze niedostępne”, nie błąd. */
export const PRINTER_STATUS_MAX_AGE_MS = 60000;
export const PRINTER_HISTORY_MAX_AGE_MS = 300000;
export const PRINTER_QUEUE_MAX_AGE_MS = 30000;


function printerUploadRequest(path, file, onProgress) {
  return new Promise((resolve) => {
    const request = new XMLHttpRequest();
    request.open("POST", app.adres + path);
    if (app.sesja) request.setRequestHeader("Authorization", "Bearer " + app.sesja);
    request.setRequestHeader("Content-Type", "application/octet-stream");
    request.upload.onprogress = (e) => { if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 100)); };
    request.onload = () => {
      let data = null;
      try { data = JSON.parse(request.responseText); } catch (_) { data = null; }
      resolve({ network: true, timeout: false, status: request.status, data });
    };
    request.onerror = () => resolve({ network: false, timeout: false, status: 0, data: null });
    request.send(file);
  });
}

export const printerClient = printerApiClient({
  request: (path, o) => zadanieJson(app.adres, path, { metoda: o.method, cialo: o.body, limit: o.timeoutMs })
    .then((r) => ({ network: r.siec, timeout: r.przerwane, status: r.status, data: r.dane })),
  upload: printerUploadRequest,
});

/* Rysowanie po zmianie stanu zasobu: odroczone do mikrozadania i zbite w jedno, bo zasób może zmienić stan w trakcie budowania widoku. */
let printerRedrawQueued = false;

export function printerRedraw() {
  if (printerRedrawQueued) return;
  printerRedrawQueued = true;
  queueMicrotask(() => {
    printerRedrawQueued = false;
    if (app.trasa && app.trasa.widok === "printer") odswiezWidok();
  });
}

export function printerHandleError(error) {
  if (error && error.code === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
}

/* Zasób z odczytem usługi: `call()` zwraca `{ ok, data | error }` klienta API; błąd zostaje w zasobie z kodem usługi, a wygasła sesja wylogowuje. */
function printerResource(call, options) {
  const opts = options || {};
  const resource = bindResource(createResource({ source: "manual", isEmpty: opts.isEmpty }), async () => {
    const result = await call();
    if (result.ok) return result.data;
    printerHandleError(result.error);
    if (opts.optional && PRINTER_OPTIONAL_CODES.includes(result.error.code)) return { unavailable: true };
    throw Object.assign(new Error(result.error.text), { code: result.error.code });
  }, { onChange: printerRedraw });
  resource.maxAgeMs = opts.maxAgeMs || null;
  return resource;
}

export const printerData = {
  status: printerResource(() => printerClient.status(), { maxAgeMs: PRINTER_STATUS_MAX_AGE_MS }),
  history: printerResource(() => printerClient.statusHistory(24), { maxAgeMs: PRINTER_HISTORY_MAX_AGE_MS, isEmpty: (d) => printerList(d, "samples").length === 0 }),
  queue: printerResource(() => printerClient.queue(), { optional: true, maxAgeMs: PRINTER_QUEUE_MAX_AGE_MS, isEmpty: (d) => !(d && d.unavailable) && printerQueueJobs(d).jobs.length === 0 }),
  backups: printerResource(() => printerClient.backups(), { isEmpty: (d) => printerBackups(d).length === 0 }),
  schedule: printerResource(() => printerClient.backupSchedule(), { optional: true }),
  checklist: printerResource(() => printerClient.restoreChecklist(), { isEmpty: (d) => printerList(d, "steps").length === 0 }),
  presets: printerResource(() => printerClient.presets(), { isEmpty: (d) => printerList(d, "presets").length === 0 }),
  groups: printerResource(() => printerClient.configGroups(), { isEmpty: (d) => printerList(d, "groups").length === 0 }),
  configHistory: printerResource(() => printerClient.configHistory(), { isEmpty: (d) => printerHistoryEntries(d).length === 0 }),
  password: printerResource(() => printerClient.passwordStatus()),
};

const printerPageResources = new Map();

/* Strona ustawień EWS: osobny zasób na ścieżkę. */
export function printerPageResource(path) {
  if (!printerPageResources.has(path)) printerPageResources.set(path, printerResource(() => printerClient.configPage(path)));
  return printerPageResources.get(path);
}

export function printerKnownPages() {
  return printerPageResources;
}

/* Pierwszy odczyt (stan idle) i odczyt starszego niż bufor; zasób w błędzie czeka na „Spróbuj ponownie”, żeby ponowne rysowanie nie pętliło odczytów. */
export function printerEnsure(resource, maxAgeMs) {
  if (!serviceConnected() || resource.pending) return;
  if (resource.state === "idle") { resource.reload(); return; }
  const limit = maxAgeMs === undefined ? resource.maxAgeMs : maxAgeMs;
  if (limit && (resource.state === "ready" || resource.state === "empty") && Date.now() - (resource.fetchedAt || 0) > limit) resource.reload();
}

export function printerReload(resource) {
  if (serviceConnected() && !resource.pending) resource.reload();
}

export function printerFreshness(resource) {
  return { at: resource.fetchedAt, source: resource.source, connected: serviceConnected() && resource.state !== "offline" };
}
