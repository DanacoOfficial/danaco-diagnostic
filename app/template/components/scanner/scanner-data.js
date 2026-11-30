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
import { scannerApiClient } from "./scanner-api.js";
import { scannerScans } from "./scanner-model.js";

/* ---------- Skaner: dane strony jako zasoby `Resource` (wspolne/resource-model.js) ----------
   Możliwości, stan, lista skanów i zadania w tle to cztery zasoby ze stanem (loading, refreshing, ready, empty, error); widoki rysują je klockiem `resource-state`.
   Strona „Skaner” (`#/skaner`) i karta „Skanowanie” na stronie Drukarka (`#/drukarka?karta=skanowanie`) pokazują te same zasoby. */
export const SCANNER_STATUS_MAX_AGE_MS = 30000;
export const SCANNER_SCANS_MAX_AGE_MS = 60000;
export const SCANNER_TASKS_MAX_AGE_MS = 10000;


function scannerBinaryRequest(path, o) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), o.timeoutMs);
  const headers = app.sesja ? { Authorization: "Bearer " + app.sesja } : {};
  return fetch(app.adres + path, { method: "GET", headers, cache: "no-store", credentials: "omit", referrerPolicy: "no-referrer", signal: controller.signal })
    .then(async (response) => {
      if (response.ok) return { network: true, timeout: false, status: response.status, blob: await response.blob(), data: null };
      const text = await response.text();
      let data = null;
      try { data = JSON.parse(text); } catch (_) { data = null; }
      return { network: true, timeout: false, status: response.status, blob: null, data };
    })
    .catch((error) => ({ network: false, timeout: !!error && error.name === "AbortError", status: 0, blob: null, data: null }))
    .finally(() => clearTimeout(timer));
}

export const scannerClient = scannerApiClient({
  request: (path, o) => zadanieJson(app.adres, path, { metoda: o.method, cialo: o.body, limit: o.timeoutMs })
    .then((r) => ({ network: r.siec, timeout: r.przerwane, status: r.status, data: r.dane })),
  binary: scannerBinaryRequest,
});

/* Skaner jest na dwóch stronach: samodzielnej (`scanner`) i jako karta Drukarki (`printer`); zmiana stanu zasobu rysuje tę, na której jest użytkownik. */
let scannerRedrawQueued = false;

export function scannerOnScreen() {
  return !!app.trasa && (app.trasa.widok === "scanner" || app.trasa.widok === "printer");
}

export function scannerRedraw() {
  if (scannerRedrawQueued) return;
  scannerRedrawQueued = true;
  queueMicrotask(() => {
    scannerRedrawQueued = false;
    if (scannerOnScreen()) odswiezWidok();
  });
}

export function scannerHandleError(error) {
  if (error && error.code === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
}

function scannerResource(call, options) {
  const opts = options || {};
  const resource = bindResource(createResource({ source: "manual", isEmpty: opts.isEmpty }), async () => {
    const result = await call();
    if (result.ok) { resource.partial = null; return result.data; }
    scannerHandleError(result.error);
    resource.partial = result.partial || null;
    throw Object.assign(new Error(result.error.text), { code: result.error.code });
  }, { onChange: scannerRedraw });
  resource.maxAgeMs = opts.maxAgeMs || null;
  resource.partial = null;
  return resource;
}

export const scannerData = {
  caps: scannerResource(() => scannerClient.capabilities()),
  status: scannerResource(() => scannerClient.status(), { maxAgeMs: SCANNER_STATUS_MAX_AGE_MS }),
  scans: scannerResource(() => scannerClient.scans(), { maxAgeMs: SCANNER_SCANS_MAX_AGE_MS, isEmpty: (d) => !d || typeof d !== "object" || scannerScans(d.scans).length === 0 && !d.usage }),
  tasks: scannerResource(() => scannerClient.tasks(), { maxAgeMs: SCANNER_TASKS_MAX_AGE_MS }),
};

/* Pierwszy odczyt (stan idle) i odczyt starszego niż bufor; zasób w błędzie czeka na „Spróbuj ponownie”, żeby ponowne rysowanie nie pętliło odczytów. */
export function scannerEnsure(resource) {
  if (!serviceConnected() || resource.pending) return;
  if (resource.state === "idle") { resource.reload(); return; }
  if (resource.maxAgeMs && (resource.state === "ready" || resource.state === "empty") && Date.now() - (resource.fetchedAt || 0) > resource.maxAgeMs) resource.reload();
}

export function scannerReloadResource(resource) {
  if (serviceConnected() && !resource.pending) return resource.reload();
  return Promise.resolve(resource);
}

export function scannerFreshness(resource) {
  return { at: resource.fetchedAt, source: resource.source, connected: serviceConnected() && resource.state !== "offline" };
}
