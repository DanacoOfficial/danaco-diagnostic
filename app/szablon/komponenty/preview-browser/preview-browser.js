import { app } from "../../wspolne/stale.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { zadanieJson } from "../../wspolne/komunikacja.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { zmienParametryAdresu } from "../../wspolne/trasy.js";
import { bladPobierania, czasZWiekiem, ladowanie } from "../../wspolne/elementy-config.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { plakietka } from "../plakietka/plakietka.js";
import { wylogujLokalnie } from "../logowanie/logowanie.js";
import { KOMUNIKATY_BLEDOW } from "../okno-naprawy/okno-naprawy.js";
import { previewApiClient } from "./preview-browser-api.js";
import {
  PREVIEW_DEVICES,
  previewDate,
  previewDevice,
  previewDuration,
  previewFrameBlocked,
  previewFrameMessage,
  previewFrameSrc,
  previewHistoryAdd,
  previewHistoryLoad,
  previewHostOf,
  previewNormalizeAddress,
  previewPane,
  previewParamsFromSelection,
  previewPingPath,
  previewScale,
  previewSelectionFromAddress,
  previewSelectionFromParams,
  previewShotWidth,
  previewSize,
  previewStatusInfo,
  previewTicketFresh,
  previewTree,
  previewUrlWithPath,
} from "./preview-browser-model.js";

/* ---------- Przeglądarka: szybki podgląd produkcji i stagingu projektów (adres #/przegladarka, parametry ?url=, ?projekt=, ?kandydat=) ----------
   Pakiet na żądanie „preview-browser”: moduły są sklejane w jeden skrypt, więc każda nazwa najwyższego poziomu ma przedrostek „preview”.
   Ramka ładuje stronę przez proxy Diagnostic (bilet w adresie, hasło dokłada serwer); gdy ramka jest niemożliwa, zostaje zrzut z przeglądarki na nexusie. */
const PREVIEW_HISTORY_KEY = "danaco-preview-browser-history";
const PREVIEW_TARGETS_MAX_AGE_MS = 120000;

function previewConnected() {
  return app.tryb === "na-zywo" && !!app.sesja && !!app.adres;
}

const previewClient = previewApiClient({
  request: (path, o) => zadanieJson(app.adres, path, { metoda: o.method, cialo: o.body, limit: o.timeoutMs }).then((r) => ({ network: r.siec, timeout: r.przerwane, status: r.status, data: r.dane })),
});

function previewNewPane(id) {
  return { id, url: null, label: null, key: null, mode: "frame", phase: "idle", error: null, ticket: null, src: null, nonce: 0, startedAt: 0, loadMs: null, probe: null,
    shot: { phase: "idle", data: null, error: null }, note: null, title: "", loadId: 0 };
}

const previewState = {
  targets: { data: null, error: null, loading: false, fetchedAt: 0 },
  query: "", selection: null, appliedParams: null, device: "laptop", wantShot: false, sync: true, listOpen: false,
  history: [], historyIndex: -1, draft: null, error: null, panelWidth: 0, listening: false, loadedStorage: false,
  panes: { left: previewNewPane("left"), right: previewNewPane("right") },
};

/* ---------- Dane ---------- */
function previewHandleError(error) {
  if (error && error.code === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
}

function previewRefresh() {
  if (app.trasa && app.trasa.widok === "przegladarka") odswiezWidok();
}

async function previewLoadTargets(force) {
  const resource = previewState.targets;
  if (resource.loading || !previewConnected()) return;
  if (!force && resource.fetchedAt && Date.now() - resource.fetchedAt < PREVIEW_TARGETS_MAX_AGE_MS) return;
  resource.loading = true;
  const result = await previewClient.targets();
  resource.loading = false;
  resource.fetchedAt = Date.now();
  if (result.ok) Object.assign(resource, { data: result.data, error: null });
  else {
    resource.error = result.error;
    previewHandleError(result.error);
  }
  previewRefresh();
}

function previewStorage(write) {
  try {
    if (write) localStorage.setItem(PREVIEW_HISTORY_KEY, JSON.stringify(previewState.history));
    else previewState.history = previewHistoryLoad(localStorage.getItem(PREVIEW_HISTORY_KEY));
  } catch (_) { /* pamięć przeglądarki bywa niedostępna: historia działa wtedy tylko do końca karty */ }
}

function previewCurrentTree() {
  return previewTree(previewState.targets.data, previewState.query);
}

/* ---------- Ładowanie paneli ---------- */
function previewPaneList() {
  return previewState.selection && previewState.selection.right ? [previewState.panes.left, previewState.panes.right] : [previewState.panes.left];
}

function previewSetPane(pane, target) {
  const fresh = previewNewPane(pane.id);
  fresh.loadId = pane.loadId + 1;
  Object.assign(pane, fresh, { url: target.url, label: target.label, key: target.key || null });
}

function previewDeviceNow() {
  return previewDevice(previewState.device);
}

async function previewPing(framePath) {
  const path = previewPingPath(framePath);
  if (!path) return { blocked: false, reason: null };
  try {
    const response = await fetch(app.adres + path, { cache: "no-store", credentials: "omit", referrerPolicy: "no-referrer" });
    return previewFrameBlocked((name) => response.headers.get(name));
  } catch (_) {
    return { blocked: false, reason: null };
  }
}

async function previewShot(pane, loadId) {
  pane.shot = { phase: "loading", data: null, error: null };
  previewRefresh();
  const result = await previewClient.screenshot(pane.url, previewShotWidth(previewDeviceNow()));
  if (pane.loadId !== loadId) return;
  if (result.ok) pane.shot = { phase: "ready", data: result.data, error: null };
  else {
    pane.shot = { phase: "error", data: null, error: result.error };
    previewHandleError(result.error);
  }
  if (result.ok && result.data.probe) pane.probe = result.data.probe;
  previewRefresh();
}

async function previewLoadPane(pane, forceShot) {
  if (!pane.url || !previewConnected()) return;
  pane.loadId += 1;
  const loadId = pane.loadId;
  Object.assign(pane, { phase: "ticket", error: null, loadMs: null, probe: null, src: null, shot: { phase: "idle", data: null, error: null } });
  if (forceShot || previewState.wantShot) pane.mode = "shot";
  else if (pane.mode === "shot" && !pane.note) pane.mode = "frame";
  previewRefresh();
  if (pane.mode === "shot") {
    pane.phase = "ready";
    await previewShot(pane, loadId);
    return;
  }
  let ticket = pane.ticket;
  if (!previewTicketFresh(ticket && ticket.url === pane.url ? ticket : null, Date.now())) {
    const result = await previewClient.ticket(pane.url);
    if (pane.loadId !== loadId) return;
    if (!result.ok) {
      Object.assign(pane, { phase: "error", error: result.error });
      previewHandleError(result.error);
      previewRefresh();
      return;
    }
    ticket = { url: pane.url, framePath: result.data.frame_path, expiresAt: Date.parse(result.data.valid_until), auth: result.data.auth, credentials: result.data.credentials };
    pane.ticket = ticket;
  }
  const ping = await previewPing(ticket.framePath);
  if (pane.loadId !== loadId) return;
  if (ping.blocked) {
    Object.assign(pane, { mode: "shot", note: ping.reason, phase: "ready" });
    await previewShot(pane, loadId);
    return;
  }
  pane.nonce += 1;
  pane.note = null;
  pane.src = previewFrameSrc(app.adres, ticket.framePath, pane.nonce);
  pane.startedAt = performance.now();
  pane.phase = "ready";
  previewRefresh();
  previewClient.probe(pane.url).then((result) => {
    if (pane.loadId !== loadId) return;
    pane.probe = result.ok ? result.data : { error: result.error };
    if (!result.ok) previewHandleError(result.error);
    previewRefresh();
  });
}

function previewLoadAll(forceShot) {
  for (const pane of previewPaneList()) previewLoadPane(pane, forceShot);
}

/* ---------- Wybór, adres i historia ---------- */
function previewSyncAddress(push) {
  const sel = previewState.selection;
  if (!sel || !sel.left) return;
  if (push) {
    previewState.history = previewHistoryAdd(previewState.history.slice(0, previewState.historyIndex + 1), sel.left.url);
    previewState.historyIndex = previewState.history.length - 1;
    previewStorage(true);
  }
  const params = previewParamsFromSelection(sel, previewCurrentTree());
  previewState.appliedParams = JSON.stringify(params);
  zmienParametryAdresu(params);
}

function previewOpenSelection(selection, push) {
  previewState.selection = selection;
  previewState.error = selection.error || null;
  previewState.draft = null;
  if (!selection.left) {
    previewRefresh();
    return;
  }
  previewSetPane(previewState.panes.left, selection.left);
  if (selection.right) previewSetPane(previewState.panes.right, selection.right);
  previewSyncAddress(push);
  previewLoadAll(false);
}

function previewNavigate(text) {
  const normalized = previewNormalizeAddress(text);
  if (!normalized.ok) {
    previewState.error = normalized.error;
    previewState.draft = text;
    previewRefresh();
    return;
  }
  previewOpenSelection(previewSelectionFromAddress(normalized.url), true);
}

function previewStep(delta) {
  const index = previewState.historyIndex + delta;
  if (index < 0 || index >= previewState.history.length) return;
  previewState.historyIndex = index;
  const selection = previewSelectionFromAddress(previewState.history[index]);
  if (selection) previewOpenSelection(selection, false);
}

function previewCompare(group, candidate) {
  const base = group.production || group.staging;
  if (!base || !candidate.available) return;
  previewOpenSelection({ left: previewPane(base), right: previewPane(candidate), project: group.id }, true);
}

function previewApplyParams(t) {
  const params = t && t.parametry ? t.parametry : {};
  const key = JSON.stringify({ url: params.url || null, projekt: params.projekt || null, kandydat: params.kandydat || null });
  if (key === previewState.appliedParams || !previewState.targets.data) return;
  previewState.appliedParams = key;
  const selection = previewSelectionFromParams(previewTree(previewState.targets.data, ""), params);
  if (selection.left || selection.error) previewOpenSelection(selection, !!selection.left);
}

/* ---------- Komunikaty z ramek: gotowość, adres po nawigacji w ramce, przewijanie razem ---------- */
function previewFrameElement(id) {
  return document.querySelector('iframe[data-preview-pane="' + id + '"]');
}

function previewOnMessage(event) {
  const message = previewFrameMessage(event.data);
  if (!message) return;
  const pane = Object.values(previewState.panes).find((p) => { const el = previewFrameElement(p.id); return el && el.contentWindow === event.source; });
  if (!pane) return;
  if (message.type === "scroll") {
    const other = previewState.selection && previewState.selection.right ? (pane.id === "left" ? previewState.panes.right : previewState.panes.left) : null;
    const el = other && previewState.sync ? previewFrameElement(other.id) : null;
    if (el && el.contentWindow) el.contentWindow.postMessage({ danacoPreviewBrowser: 1, type: "set", fraction: message.fraction }, "*");
    return;
  }
  pane.title = message.title || "";
  const next = message.path ? previewUrlWithPath(pane.url, message.path) : null;
  if (next && next !== pane.url) {
    pane.url = next;
    if (pane.id === "left" && !(previewState.selection && previewState.selection.right)) {
      previewState.selection = { left: Object.assign({}, previewState.selection.left, { url: next, key: null }), right: null };
      previewSyncAddress(true);
    }
  }
  previewRefresh();
}

function previewListen() {
  if (previewState.listening) return;
  previewState.listening = true;
  window.addEventListener("message", previewOnMessage);
  window.addEventListener("resize", () => previewMeasure());
}

/* Skala ramki: urządzenie szersze niż miejsce jest pomniejszane. Szerokość miejsca mierzy się po narysowaniu i odświeża widok tylko przy zmianie. */
function previewMeasure() {
  const area = document.querySelector(".preview-browser-view");
  if (!area) return;
  const width = area.clientWidth;
  if (Math.abs(width - previewState.panelWidth) > 2) {
    previewState.panelWidth = width;
    previewRefresh();
  }
}

/* Pola formularza nie są odtwarzane przy uzgadnianiu widoku (żeby nie gubić wpisywanego tekstu), więc wartości ustawia się tu: adres z wyboru i szerokość urządzenia. */
function previewAfterRender() {
  const input = document.getElementById("preview-address");
  if (input && document.activeElement !== input) {
    const wanted = previewState.draft !== null ? previewState.draft : (previewState.panes.left.url || "");
    if (input.value !== wanted) input.value = wanted;
  }
  const select = document.getElementById("preview-width");
  if (select && select.value !== previewState.device) select.value = previewState.device;
  const search = document.getElementById("preview-search");
  if (search && document.activeElement !== search && search.value !== previewState.query) search.value = previewState.query;
  previewApplySizes();
  previewMeasure();
}

/* ---------- Widok ---------- */
function previewButton(key, text, description, onClick, options) {
  const o = options || {};
  return h("button", { type: "button", klasa: ["przycisk okno-przycisk przycisk-maly", o.variant || "przycisk-obrys"], klucz: key, opis: description, "aria-label": o.label || null, "aria-pressed": o.pressed === undefined ? null : String(o.pressed),
    "aria-disabled": o.disabled ? "true" : null, onclick: () => { if (!o.disabled) onClick(); } }, text);
}

function previewListItem(group, item) {
  const current = previewState.selection && ((previewState.selection.left && previewState.selection.left.key === item.key) || (previewState.selection.right && previewState.selection.right.key === item.key));
  const subtitle = [item.host, previewDate(item.date)].filter(Boolean).join(" · ");
  const actions = [];
  if (item.available) {
    actions.push(previewButton("preview|show|" + item.key, "Pokaż", "Otwiera ten adres w podglądzie po prawej.", () => previewOpenSelection({ left: previewPane(item), right: null, project: group && group.id }, true), { label: "Pokaż: " + item.label + (group ? " (" + group.label + ")" : "") }));
    if (group && item.kind === "candidate" && (group.production || group.staging)) {
      actions.push(previewButton("preview|compare|" + item.key, "Porównaj", "Pokazuje produkcję i tego kandydata obok siebie.", () => previewCompare(group, item), { label: "Porównaj z produkcją: " + item.label + " (" + group.label + ")" }));
    }
  }
  return h("li", { klasa: ["preview-browser-item", current && "preview-browser-item-current", !item.available && "preview-browser-item-unavailable"], klucz: "preview|item|" + item.key, "aria-current": current ? "true" : null },
    h("div", { klasa: "preview-browser-item-head" },
      h("span", { klasa: "preview-browser-item-name" }, item.label),
      item.stateLabel ? plakietka(item.tone, item.stateLabel, null) : null,
      item.auth === "basic" || item.auth === "partial" ? plakietka("info", "Hasło", item.note) : null),
    subtitle ? h("span", { klasa: "preview-browser-item-note k-maly" }, subtitle) : null,
    item.available ? h("span", { klasa: "preview-browser-item-actions" }, actions) : h("span", { klasa: "preview-browser-item-note k-maly" }, item.reason));
}

function previewList(tree) {
  const groups = tree.groups.map((group) => {
    const items = [group.production, group.stagingListed ? group.staging : null, ...group.candidates].filter(Boolean);
    return h("section", { klasa: "preview-browser-group", klucz: "preview|group|" + group.id, "aria-labelledby": "preview-group-" + group.id },
      h("h3", { klasa: "preview-browser-group-title", id: "preview-group-" + group.id }, group.label),
      items.length ? h("ul", { klasa: "preview-browser-items" }, items.map((item) => previewListItem(group, item)))
        : h("p", { klasa: "k-maly preview-browser-empty" }, group.withoutRegistry ? "Brak adresów w konfiguracji Caddy." : "Projekt nie ma adresów produkcji ani stagingu."),
      group.withoutRegistry ? h("p", { klasa: "k-maly preview-browser-empty" }, "Rejestr wydań tego projektu leży na drugim serwerze, więc kandydatów nie widać.") : null,
      group.releasesCount > group.candidates.length + (group.production ? 1 : 0) ? h("p", { klasa: "k-maly preview-browser-empty" }, "Pokazano najnowsze wydania z " + group.releasesCount + ".") : null);
  });
  const others = tree.others.length ? h("section", { klasa: "preview-browser-group", klucz: "preview|group|other", "aria-labelledby": "preview-group-other" },
    h("h3", { klasa: "preview-browser-group-title", id: "preview-group-other" }, "Pozostałe witryny"),
    h("ul", { klasa: "preview-browser-items" }, tree.others.map((item) => previewListItem(null, item)))) : null;
  return [groups, others, tree.total ? null : pustyKomunikat("Nic nie pasuje do wyszukiwania.", "info")];
}

function previewListPanel() {
  const tree = previewCurrentTree();
  return h("aside", { klasa: "preview-browser-list", klucz: "preview|list", "data-open": previewState.listOpen ? "true" : "false" },
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-maly przycisk-obrys preview-browser-list-toggle", klucz: "preview|list|toggle", "aria-expanded": String(previewState.listOpen), "aria-controls": "preview-list-body",
      opis: "Pokazuje albo chowa listę projektów i kandydatów.", onclick: () => { previewState.listOpen = !previewState.listOpen; previewRefresh(); } }, previewState.listOpen ? "Ukryj listę" : "Pokaż listę"),
    h("nav", { klasa: "preview-browser-list-body", id: "preview-list-body", "aria-label": "Projekty i kandydaci", klucz: "preview|list|body" },
      h("h2", { klasa: "tylko-czytnik" }, "Projekty i kandydaci"),
      h("div", { klasa: "pole preview-browser-search" },
        h("label", { for: "preview-search", klasa: "pole-etykieta" }, "Szukaj projektu"),
        h("input", { id: "preview-search", type: "search", klasa: "pole-wejscie", autocomplete: "off", spellcheck: "false", wartosc: previewState.query, klucz: "preview|search", placeholder: "Projekt, wersja albo adres",
          oninput: (e) => { previewState.query = e.target.value; previewRefresh(); } })),
      previewList(tree)));
}

function previewDeviceOptions(current) {
  return PREVIEW_DEVICES.map((d) => h("option", Object.assign({ value: d.id }, d.id === current ? { selected: "" } : {}), d.label + (d.width ? " · " + d.width + " px" : "")));
}

function previewToolbar() {
  const left = previewState.panes.left;
  const comparing = !!(previewState.selection && previewState.selection.right);
  const hasAddress = !!(previewState.selection && previewState.selection.left);
  const draft = previewState.draft !== null ? previewState.draft : (left.url || "");
  return h("div", { klasa: "preview-browser-toolbar", klucz: "preview|toolbar", rola: "group", "aria-label": "Pasek podglądu" },
    h("div", { klasa: "preview-browser-toolbar-row" },
      previewButton("preview|prev", "Poprzedni", "Wraca do poprzedniego adresu z historii paska.", () => previewStep(-1), { label: "Poprzedni adres z historii", disabled: previewState.historyIndex <= 0 }),
      previewButton("preview|next", "Następny", "Przechodzi do następnego adresu z historii paska.", () => previewStep(1), { label: "Następny adres z historii", disabled: previewState.historyIndex >= previewState.history.length - 1 }),
      previewButton("preview|reload", "Przeładuj", "Pobiera obie strony od nowa; niczego nie zmienia na serwerach.", () => { for (const p of previewPaneList()) p.ticket = null; previewLoadAll(false); }, { label: "Przeładuj podgląd", disabled: !hasAddress }),
      h("form", { klasa: "preview-browser-address", klucz: "preview|address-form", onsubmit: (e) => { e.preventDefault(); previewNavigate(e.target.elements.address.value); } },
        h("label", { for: "preview-address", klasa: "tylko-czytnik" }, "Adres strony"),
        h("input", { id: "preview-address", name: "address", type: "text", klasa: "pole-wejscie preview-browser-address-field", wartosc: draft, list: "preview-history", autocomplete: "off", spellcheck: "false", klucz: "preview|address", placeholder: "https://…",
          "aria-invalid": previewState.error && previewState.draft !== null ? "true" : null, oninput: (e) => { previewState.draft = e.target.value; } }),
        h("datalist", { id: "preview-history", klucz: "preview|history" }, previewState.history.slice().reverse().map((a) => h("option", { value: a }))),
        h("button", { type: "submit", klasa: "przycisk okno-przycisk przycisk-maly przycisk-obrys", klucz: "preview|go", opis: "Otwiera wpisany adres, jeśli jest na liście adresów Danaco." }, "Przejdź"))),
    h("div", { klasa: "preview-browser-toolbar-row" },
      h("div", { klasa: "pole preview-browser-short-field" },
        h("label", { for: "preview-width", klasa: "pole-etykieta" }, "Szerokość"),
        h("select", { id: "preview-width", klasa: "pole-wejscie", klucz: "preview|width", onchange: (e) => { previewState.device = e.target.value; previewRefresh(); if (previewState.wantShot) previewLoadAll(true); } }, previewDeviceOptions(previewState.device))),
      h("fieldset", { klasa: "preview-browser-mode", klucz: "preview|mode" },
        h("legend", { klasa: "pole-etykieta" }, "Tryb"),
        previewButton("preview|mode|frame", "Ramka", "Osadza stronę w ramce przez proxy Diagnostic.", () => { previewState.wantShot = false; for (const p of previewPaneList()) p.note = null; previewLoadAll(false); }, { pressed: !previewState.wantShot }),
        previewButton("preview|mode|shot", "Zrzut", "Pokazuje zrzut strony z przeglądarki na danaco-nexus (szerokość 400 albo 1366 px).", () => { previewState.wantShot = true; previewLoadAll(true); }, { pressed: previewState.wantShot })),
      comparing ? h("label", { klasa: "preview-browser-sync", klucz: "preview|sync" },
        h("input", { type: "checkbox", id: "preview-sync", checked: previewState.sync ? "" : null, onchange: (e) => { previewState.sync = e.target.checked; previewRefresh(); } }), " Przewijaj razem") : null,
      comparing ? previewButton("preview|end-compare", "Jeden podgląd", "Wraca do podglądu jednej strony.", () => previewOpenSelection({ left: previewState.selection.left, right: null }, false)) : null),
    previewState.error ? h("div", { klucz: "preview|address-error" }, komunikat("uwaga", previewState.error, null)) : null);
}

function previewStatusLine(pane) {
  const probe = pane.probe;
  const parts = [];
  if (probe && probe.status !== undefined) {
    const info = previewStatusInfo(probe.status);
    parts.push(plakietka(info.tone, info.text, info.description, "preview|code|" + pane.id));
    parts.push(h("span", { klucz: "preview|server-time|" + pane.id }, "Serwer: " + previewDuration(probe.elapsed_ms) + (probe.size_b !== undefined ? " · " + previewSize(probe.size_b) : "")));
  } else if (probe && probe.error) {
    parts.push(plakietka("neutralna", "Brak sondy", probe.error.text, "preview|code|" + pane.id));
  } else if (pane.phase === "ready") {
    parts.push(h("span", { klucz: "preview|probe-pending|" + pane.id }, "Sprawdzam odpowiedź…"));
  }
  if (pane.mode === "frame" && pane.loadMs !== null) parts.push(h("span", { klucz: "preview|load-time|" + pane.id }, "Załadowano w " + previewDuration(pane.loadMs)));
  if (pane.mode === "shot" && pane.shot.data) parts.push(h("span", { klucz: "preview|shot-time|" + pane.id }, "Zrzut: " + previewDuration(pane.shot.data.elapsed_ms) + " · " + pane.shot.data.width + "×" + pane.shot.data.height + " px"));
  if (probe && probe.removed_headers && probe.removed_headers.length) parts.push(h("span", { klasa: "k-maly", klucz: "preview|removed|" + pane.id }, "Proxy zdjęło: " + probe.removed_headers.join(", ") + "."));
  if (probe && probe.credentials_used) parts.push(h("span", { klasa: "k-maly", klucz: "preview|password|" + pane.id }, "Hasło dołożył serwer."));
  if (probe && probe.redirect_blocked) parts.push(h("span", { klasa: "k-maly", klucz: "preview|redirect|" + pane.id }, "Przekierowanie poza listę adresów Danaco zablokowane."));
  return h("p", { klasa: "preview-browser-status", klucz: "preview|status|" + pane.id, rola: "status" }, parts);
}

function previewFrameBox(pane, device) {
  const available = Math.max(200, (previewState.panelWidth || 900) / (previewState.selection && previewState.selection.right ? 2 : 1) - 24);
  const width = device.width || Math.floor(available);
  const scale = previewScale(available, device.width);
  // Wymiary idą w atrybutach danych, a style ustawia `previewAfterRender` przez CSSOM: uzgadnianie widoku kopiuje atrybuty przez setAttribute, a polityka treści
  // strony nie dopuszcza stylów w atrybucie `style`.
  const box = h("div", { klasa: "preview-browser-box", klucz: "preview|box|" + pane.id, "data-box": Math.floor(width * scale) + "x" + Math.floor(device.height * scale) });
  const frame = h("iframe", { klasa: "preview-browser-frame", klucz: "preview|frame|" + pane.id, "data-preview-pane": pane.id, "data-frame": width + "x" + device.height + "x" + scale, src: pane.src,
    title: "Podgląd: " + (pane.label || pane.url), sandbox: "allow-scripts allow-forms allow-popups", referrerpolicy: "no-referrer", loading: "eager", onload: () => previewFrameLoaded(pane) });
  box.appendChild(frame);
  return box;
}

function previewApplySizes() {
  for (const box of document.querySelectorAll(".preview-browser-box[data-box]")) {
    const [width, height] = box.getAttribute("data-box").split("x");
    box.style.width = width + "px";
    box.style.height = height + "px";
  }
  for (const frame of document.querySelectorAll(".preview-browser-frame[data-frame]")) {
    const [width, height, scale] = frame.getAttribute("data-frame").split("x");
    frame.style.width = width + "px";
    frame.style.height = height + "px";
    frame.style.transform = "scale(" + scale + ")";
  }
}

function previewFrameLoaded(pane) {
  if (pane.startedAt && pane.loadMs === null) {
    pane.loadMs = Math.round(performance.now() - pane.startedAt);
    previewRefresh();
  }
}

function previewPaneBody(pane, device) {
  if (pane.phase === "ticket") return ladowanie("Przygotowuję podgląd…", "preview|loading|" + pane.id);
  if (pane.phase === "error") return bladPobierania(pane.error ? pane.error.text : "Nie udało się otworzyć podglądu.", () => previewLoadPane(pane, false), "preview|error|" + pane.id);
  if (pane.mode === "shot") {
    const shot = pane.shot;
    if (shot.phase === "loading") return ladowanie("Robię zrzut na danaco-nexus…", "preview|shot-loading|" + pane.id);
    if (shot.phase === "error") return bladPobierania(shot.error.text, () => previewShot(pane, pane.loadId), "preview|shot-error|" + pane.id);
    if (shot.phase === "ready") {
      const image = h("img", { klasa: "preview-browser-shot", klucz: "preview|shot|" + pane.id, src: shot.data.image, alt: "Zrzut strony " + (pane.label || pane.url) + ", szerokość " + shot.data.width + " px" });
      return h("div", { klasa: "preview-browser-shot-box", klucz: "preview|shot-box|" + pane.id }, image);
    }
    return null;
  }
  return pane.src ? previewFrameBox(pane, device) : null;
}

function previewPaneView(pane, device) {
  const host = previewHostOf(pane.url || "");
  return h("article", { klasa: "preview-browser-pane", klucz: "preview|pane|" + pane.id, "aria-labelledby": "preview-pane-" + pane.id },
    h("header", { klasa: "preview-browser-pane-head" },
      h("h3", { klasa: "preview-browser-pane-title", id: "preview-pane-" + pane.id }, pane.label || host),
      h("a", { href: pane.url, target: "_blank", rel: "noopener noreferrer", klasa: "przycisk okno-przycisk przycisk-maly przycisk-obrys", klucz: "preview|new-tab|" + pane.id, opis: "Otwiera stronę pod prawdziwym adresem w nowej karcie przeglądarki." }, "Otwórz w nowej karcie")),
    h("p", { klasa: "k-maly preview-browser-address-text", klucz: "preview|address-text|" + pane.id }, pane.url),
    pane.note ? komunikat("info", "Pokazuję zrzut zamiast ramki. " + pane.note, null) : null,
    pane.title ? h("p", { klasa: "k-maly", klucz: "preview|title|" + pane.id }, "Tytuł strony: " + pane.title) : null,
    previewStatusLine(pane),
    previewPaneBody(pane, device));
}

function previewPreviewArea() {
  const sel = previewState.selection;
  const device = previewDeviceNow();
  if (!sel || !sel.left) {
    return h("div", { klasa: "preview-browser-placeholder", klucz: "preview|placeholder" }, pustyKomunikat("Wybierz projekt z listy albo wpisz adres strony Danaco.", "info"));
  }
  const panes = previewPaneList();
  return h("div", { klasa: ["preview-browser-panes", panes.length > 1 && "preview-browser-panes-two"], klucz: "preview|panes" }, panes.map((pane) => previewPaneView(pane, device)));
}

export function previewBrowserView(t) {
  const base = {
    tytul: "Przeglądarka", kicker: "Serwery · Łączność", h1: "Przeglądarka", lead: "Podgląd produkcji i stagingu projektów bez wychodzenia z Diagnostic.",
    refresh: () => previewLoadTargets(true), freshness: { at: previewState.targets.fetchedAt || null, source: "manual", connected: previewConnected() },
  };
  if (!previewConnected()) return Object.assign(base, { tresc: [komunikat("info", "Przeglądarka jest dostępna, gdy strona ma połączenie z usługą diagnostyki.")] });
  if (!previewState.loadedStorage) {
    previewState.loadedStorage = true;
    previewStorage(false);
  }
  previewListen();
  previewLoadTargets(false);
  const resource = previewState.targets;
  if (resource.data === null) {
    return Object.assign(base, { tresc: [resource.error ? bladPobierania(resource.error.text, () => previewLoadTargets(true), "preview|error") : ladowanie("Wczytuję projekty i adresy…", "preview|loading")] });
  }
  previewApplyParams(t);
  window.requestAnimationFrame(previewAfterRender);
  const errors = resource.data.errors && resource.data.errors.length ? komunikat("uwaga", "Nie wszystkie pliki Caddy dało się odczytać: " + resource.data.errors.slice(0, 2).join("; ") + ".", null) : null;
  const credentials = resource.data.credentials && resource.data.credentials.previews === false ? komunikat("info", "Serwer nie ma poświadczeń do podglądów za hasłem, więc takie strony zwrócą odmowę dostępu.", null) : null;
  return Object.assign(base, {
    tresc: [errors, credentials, h("div", { klasa: "preview-browser", klucz: "preview|layout" }, previewListPanel(), h("section", { klasa: "preview-browser-view", klucz: "preview|view", "aria-label": "Podgląd" }, h("h2", { klasa: "tylko-czytnik" }, "Podgląd"), previewToolbar(), previewPreviewArea())),
      resource.error ? komunikat("uwaga", "Nie udało się odświeżyć listy: " + resource.error.text) : null,
      h("p", { klasa: "k-maly", klucz: "preview|fetched" }, "Lista: " + (czasZWiekiem(resource.data.fetched_at) || "bieżąca") + ".")],
  });
}
