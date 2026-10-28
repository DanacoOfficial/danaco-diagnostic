/* ---------- Przeglądarka: dane widoków bez DOM (testy w `tests/js_models/preview-browser-model.test.mjs`) ----------
   Drzewo „projekt → produkcja + staging + kandydaci” z odpowiedzi `GET /api/preview-browser/targets`, wybór z adresu strony (`?url=`, `?projekt=`, `?kandydat=`),
   normalizacja adresu z paska, historia paska, szerokości urządzeń, ocena kodu odpowiedzi i walidacja komunikatów ramki. */

export const PREVIEW_DEVICES = [
  { id: "phone", label: "Telefon", width: 400, height: 800 },
  { id: "tablet", label: "Tablet", width: 820, height: 1000 },
  { id: "laptop", label: "Laptop", width: 1366, height: 900 },
  { id: "fit", label: "Pełna szerokość", width: null, height: 900 },
];
export const PREVIEW_SHOT_WIDTHS = [400, 1366];
export const PREVIEW_HISTORY_MAX = 20;
export const PREVIEW_TICKET_MARGIN_S = 60;
export const PREVIEW_MAX_ADDRESS = 2048;

const PREVIEW_STATE_LABELS = { production: "Na produkcji", staging: "Na stagingu", candidate: "Kandydat", released: "Wydany wcześniej", failed: "Nieudany" };
const PREVIEW_STATE_TONES = { production: "ok", staging: "info", candidate: "uwaga", released: "neutralna", failed: "krytyczne" };

export function previewDevice(id) {
  return PREVIEW_DEVICES.find((d) => d.id === id) || PREVIEW_DEVICES[3];
}

/* Zrzut jest robiony w jednej z dwóch szerokości: telefon (400 px) albo komputer (1366 px). */
export function previewShotWidth(device) {
  return device && device.width && device.width <= 600 ? 400 : 1366;
}

/* Adres z paska → pełny adres https albo powód odmowy; host sprawdza dopiero usługa (lista dozwolonych adresów Danaco). */
export function previewNormalizeAddress(text) {
  const raw = typeof text === "string" ? text.trim() : "";
  if (!raw) return { ok: false, error: "Wpisz adres strony." };
  if (raw.length > PREVIEW_MAX_ADDRESS || /[\u0000- \u007f]/.test(raw)) return { ok: false, error: "Adres jest za długi albo zawiera spacje." };
  const withScheme = /^[A-Za-z][A-Za-z0-9+.-]*:\/\//.test(raw) ? raw : "https://" + raw.replace(/^\/\//, "");
  let url;
  try { url = new URL(withScheme); } catch (_) { return { ok: false, error: "To nie jest poprawny adres strony." }; }
  if (url.protocol !== "https:" && url.protocol !== "http:") return { ok: false, error: "Podgląd obsługuje tylko adresy https://." };
  if (url.username || url.password) return { ok: false, error: "Adres nie może zawierać nazwy użytkownika ani hasła." };
  if (url.port && url.port !== "443" && url.port !== "80") return { ok: false, error: "Adres nie może mieć nietypowego portu." };
  if (!/^[a-z0-9-]+(\.[a-z0-9-]+)+$/i.test(url.hostname) || /^\d+(\.\d+){3}$/.test(url.hostname)) return { ok: false, error: "Podaj nazwę strony Danaco, a nie adres IP ani nazwę lokalną." };
  url.protocol = "https:";
  url.port = "";
  url.hash = "";
  return { ok: true, url: url.href };
}

export function previewHostOf(address) {
  try { return new URL(address).hostname.toLowerCase(); } catch (_) { return ""; }
}

function previewItem(fields) {
  return Object.assign({ available: true, reason: null, tone: "neutralna", stateLabel: null, date: null, version: null, auth: "none" }, fields);
}

function previewAuthNote(auth) {
  return auth === "basic" ? "Strona wymaga hasła." : (auth === "partial" ? "Część strony wymaga hasła." : null);
}

function previewReason(state) {
  if (state === "released") return "Dawne wydanie nie ma już adresu podglądu.";
  if (state === "failed") return "Wydanie nie przeszło testu na stagingu.";
  return "Kandydat nie jest teraz na stagingu, więc nie ma adresu podglądu.";
}

/* Drzewo listy po lewej: projekt → produkcja, staging, kandydaci (wydania z rejestru z adresem albo powodem braku), a pod spodem pozostałe witryny Caddy. */
export function previewTree(targets, query) {
  const data = targets && typeof targets === "object" ? targets : {};
  const q = String(query || "").trim().toLowerCase();
  const matches = (...parts) => !q || parts.some((p) => String(p || "").toLowerCase().includes(q));
  const groups = [];
  for (const p of Array.isArray(data.projects) ? data.projects : []) {
    const production = p.production_url ? previewItem({
      key: p.project + "|production", kind: "production", url: p.production_url, label: "Produkcja", host: previewHostOf(p.production_url), version: p.production, state: "production",
      stateLabel: PREVIEW_STATE_LABELS.production, tone: "ok", auth: p.production_auth || "none", note: previewAuthNote(p.production_auth),
    }) : null;
    const staging = p.staging_url ? previewItem({
      key: p.project + "|staging", kind: "staging", url: p.staging_url, label: "Staging", host: previewHostOf(p.staging_url), version: p.staging, state: "staging",
      stateLabel: PREVIEW_STATE_LABELS.staging, tone: "info", auth: p.staging_auth || "none", note: previewAuthNote(p.staging_auth),
    }) : null;
    const candidates = (Array.isArray(p.releases) ? p.releases : []).filter((w) => w.state !== "production" || !production).map((w) => previewItem({
      key: p.project + "|" + w.id, kind: "candidate", id: w.id, url: w.url || null, label: "Wydanie " + (w.version || w.id), host: w.url ? previewHostOf(w.url) : null, version: w.version || w.id,
      commit: w.commit || null, state: w.state, stateLabel: PREVIEW_STATE_LABELS[w.state] || w.state, tone: PREVIEW_STATE_TONES[w.state] || "neutralna", date: w.date || null, source: w.url_source || null,
      available: !!w.url, reason: w.url ? null : previewReason(w.state),
    }));
    if (q && !matches(p.project, ...candidates.map((c) => c.version), production && production.host, staging && staging.host)) continue;
    // Staging jako osobna pozycja tylko wtedy, gdy żaden kandydat z rejestru nie wskazuje tego samego adresu (bez dubli).
    const stagingListed = !!staging && !candidates.some((c) => c.url === staging.url);
    groups.push({ id: p.project, label: p.project, production, staging, stagingListed, candidates, withoutRegistry: !!p.no_registry, staticPreview: p.static_preview_url || null, releasesCount: p.releases_count || 0 });
  }
  const others = (Array.isArray(data.other_sites) ? data.other_sites : []).filter((w) => matches(w.host)).map((w) => previewItem({
    key: "other|" + w.host, kind: "site", url: w.url, label: w.host, host: w.host, auth: w.auth, note: previewAuthNote(w.auth), server: w.server,
  }));
  return { groups, others, total: groups.length + others.length };
}

function previewFlatItems(tree) {
  const items = [];
  for (const g of tree.groups) items.push(...[g.production, g.staging, ...g.candidates].filter(Boolean));
  items.push(...tree.others);
  return items;
}

export function previewPane(item) {
  return { url: item.url, label: item.kind === "candidate" ? item.label : item.label + (item.host ? " · " + item.host : ""), key: item.key };
}

/* Wybór z adresu strony: ?url= (dowolny adres z listy), ?projekt= (produkcja, a bez niej staging) i ?kandydat= (porównanie z produkcją). */
export function previewSelectionFromParams(tree, params) {
  const p = params || {};
  if (p.url) {
    const normalized = previewNormalizeAddress(p.url);
    return normalized.ok ? { left: { url: normalized.url, label: previewHostOf(normalized.url), key: null }, right: null, project: p.projekt || null } : { left: null, right: null, error: normalized.error };
  }
  const group = p.projekt ? tree.groups.find((g) => g.id === p.projekt) : null;
  if (p.projekt && !group) return { left: null, right: null, error: "Nie ma takiego projektu na liście: " + p.projekt + "." };
  if (!group) return { left: null, right: null };
  const primary = group.production || group.staging;
  const candidate = p.kandydat ? group.candidates.find((c) => c.id === p.kandydat || c.version === p.kandydat) : null;
  if (p.kandydat && !candidate) return { left: primary ? previewPane(primary) : null, right: null, project: group.id, error: "Nie ma takiego kandydata w projekcie " + group.id + "." };
  if (candidate && !candidate.available) return { left: primary ? previewPane(primary) : null, right: null, project: group.id, error: candidate.reason };
  if (candidate && primary) return { left: previewPane(primary), right: previewPane(candidate), project: group.id };
  if (candidate) return { left: previewPane(candidate), right: null, project: group.id };
  return { left: primary ? previewPane(primary) : null, right: null, project: group.id, error: primary ? null : "Projekt " + group.id + " nie ma adresu produkcji ani stagingu." };
}

export function previewParamsFromSelection(selection, tree) {
  const sel = selection || {};
  const params = { url: null, projekt: null, kandydat: null };
  if (!sel.left) return params;
  const group = tree && tree.groups.find((g) => [g.production, g.staging, ...g.candidates].some((i) => i && (i.key === sel.left.key || (sel.right && i.key === sel.right.key))));
  if (group) {
    params.projekt = group.id;
    const right = sel.right && sel.right.key ? group.candidates.find((c) => c.key === sel.right.key) : null;
    const leftCandidate = group.candidates.find((c) => c.key === sel.left.key);
    if (right) params.kandydat = right.id;
    else if (leftCandidate) params.kandydat = leftCandidate.id;
    return params;
  }
  params.url = sel.left.url;
  return params;
}

export function previewItemByKey(tree, key) {
  return previewFlatItems(tree).find((i) => i.key === key) || null;
}

export function previewSelectionFromAddress(url) {
  const normalized = previewNormalizeAddress(url);
  return normalized.ok ? { left: { url: normalized.url, label: previewHostOf(normalized.url), key: null }, right: null } : null;
}

/* Historia paska adresu: bez powtórzeń z rzędu, najnowszy na końcu, najwyżej PREVIEW_HISTORY_MAX wpisów. */
export function previewHistoryAdd(history, url) {
  const list = Array.isArray(history) ? history.filter((x) => typeof x === "string") : [];
  if (list[list.length - 1] === url) return list;
  return list.concat(url).slice(-PREVIEW_HISTORY_MAX);
}

export function previewHistoryLoad(text) {
  try {
    const list = JSON.parse(text);
    return Array.isArray(list) ? list.filter((x) => typeof x === "string" && previewNormalizeAddress(x).ok).slice(-PREVIEW_HISTORY_MAX) : [];
  } catch (_) {
    return [];
  }
}

/* Kod odpowiedzi → ton plakietki i opis. */
export function previewStatusInfo(code) {
  if (!Number.isInteger(code) || code < 100) return { tone: "neutralna", text: "Brak odpowiedzi", description: "Strona nie odpowiedziała." };
  if (code >= 500) return { tone: "krytyczne", text: "HTTP " + code, description: "Błąd serwera strony." };
  if (code >= 400) return { tone: "uwaga", text: "HTTP " + code, description: code === 401 || code === 403 ? "Strona odmawia dostępu." : "Strony nie znaleziono albo żądanie jest błędne." };
  if (code >= 300) return { tone: "info", text: "HTTP " + code, description: "Strona przekierowuje na inny adres." };
  return { tone: "ok", text: "HTTP " + code, description: "Strona odpowiada poprawnie." };
}

export function previewDuration(ms) {
  if (!Number.isFinite(ms) || ms < 0) return "—";
  return ms < 1000 ? Math.round(ms) + " ms" : (ms / 1000).toFixed(1).replace(".", ",") + " s";
}

export function previewSize(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) return "—";
  if (bytes < 1024) return bytes + " B";
  return bytes < 1048576 ? (bytes / 1024).toFixed(1).replace(".", ",") + " KB" : (bytes / 1048576).toFixed(1).replace(".", ",") + " MB";
}

/* Bilet jest ważny jeszcze co najmniej minutę. */
export function previewTicketFresh(ticket, nowMs) {
  return !!ticket && typeof ticket.expiresAt === "number" && ticket.expiresAt - nowMs > PREVIEW_TICKET_MARGIN_S * 1000;
}

export function previewFrameSrc(base, framePath, nonce) {
  if (typeof framePath !== "string" || !framePath.startsWith("/api/preview-browser/frame/")) return null;
  const separator = framePath.includes("?") ? "&" : "?";
  return String(base || "") + framePath + (nonce ? separator + "_dpb=" + encodeURIComponent(String(nonce)) : "");
}

export function previewPingPath(framePath) {
  const match = /^(\/api\/preview-browser\/frame\/[A-Za-z0-9_.-]+\/)/.exec(String(framePath || ""));
  return match ? match[1] + "__dpb/ping" : null;
}

/* Ramkę blokuje nagłówek, który ktoś dołożył do odpowiedzi proxy po drodze (np. Caddy przed Diagnostic); wtedy zostaje zrzut. */
export function previewFrameBlocked(getHeader) {
  const frameOptions = String(getHeader("x-frame-options") || "").trim();
  const policy = String(getHeader("content-security-policy") || "");
  if (frameOptions) return { blocked: true, reason: "Nagłówek X-Frame-Options (" + frameOptions + ") dołożony przed Diagnostic blokuje ramkę." };
  const ancestors = /frame-ancestors\s+([^;]*)/i.exec(policy);
  if (ancestors && !/\*|'self'/.test(ancestors[1])) return { blocked: true, reason: "Polityka frame-ancestors dołożona przed Diagnostic blokuje ramkę." };
  return { blocked: false, reason: null };
}

/* Komunikaty od skryptu synchronizacji w ramce (`__dpb/sync.js`): tylko znane typy i poprawne wartości. */
export function previewFrameMessage(data) {
  if (!data || typeof data !== "object" || data.danacoPreviewBrowser !== 1) return null;
  if (data.type === "scroll") return Number.isFinite(data.fraction) ? { type: "scroll", fraction: Math.min(1, Math.max(0, data.fraction)) } : null;
  if (data.type === "ready") {
    // Parametr `_dpb` (odświeżanie ramki) nie należy do adresu strony.
    const clean = typeof data.path === "string" ? data.path.replace(/([?&])_dpb=[^&]*&?/g, "$1").replace(/[?&]$/, "") : null;
    const path = clean && clean.startsWith("/") && clean.length <= PREVIEW_MAX_ADDRESS && !/[\u0000- \u007f]/.test(clean) ? clean : null;
    return { type: "ready", path, title: typeof data.title === "string" ? data.title.slice(0, 200) : "" };
  }
  return null;
}

export function previewUrlWithPath(url, path) {
  try {
    const base = new URL(url);
    const next = new URL(path, base.origin);
    return next.origin === base.origin ? next.href : null;
  } catch (_) {
    return null;
  }
}

/* Skala podglądu: urządzenie szersze niż miejsce jest pomniejszane, nigdy powiększane. */
export function previewScale(availableWidth, deviceWidth) {
  if (!deviceWidth || !availableWidth || availableWidth >= deviceWidth) return 1;
  return Math.max(0.1, Math.floor((availableWidth / deviceWidth) * 1000) / 1000);
}

export function previewStateLabel(state) {
  return PREVIEW_STATE_LABELS[state] || state;
}

export function previewDate(iso) {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ""));
  return match ? match[3] + "." + match[2] + "." + match[1] : null;
}
