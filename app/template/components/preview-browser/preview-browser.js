// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { h } from "../../common/dom-tree.js";
import { zadanieJson } from "../../common/communication.js";
import { serviceConnected } from "../../common/service-connection.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { zmienParametryAdresu } from "../../common/routes.js";
import { resourceFreshness } from "../../common/resource-model.js";
import { topicLabelOfRoute } from "../../common/route-registry.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { section } from "../section/section.js";
import { rozwijanyBlok } from "../expandable-block/expandable-block.js";
import { resourceView } from "../resource-state/resource-state.js";
import { factList } from "../fact-list/fact-list.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { keyedResource } from "../visits/visits-resources.js";
import { wylogujLokalnie } from "../login/login.js";
import { KOMUNIKATY_BLEDOW } from "../repair-window/repair-window.js";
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

const previewClient = previewApiClient({
  request: (path, o) => zadanieJson(app.adres, path, { metoda: o.method, cialo: o.body, limit: o.timeoutMs }).then((r) => ({ network: r.siec, timeout: r.przerwane, status: r.status, data: r.dane })),
});

function previewNewPane(id) {
  return { id, url: null, label: null, key: null, mode: "frame", phase: "idle", error: null, ticket: null, src: null, nonce: 0, startedAt: 0, loadMs: null, probe: null,
    shot: { phase: "idle", data: null, error: null }, note: null, title: "", loadId: 0 };
}

/* `targets` to `Resource` (keyedResource): lista projektów i adresów z `GET /api/preview-browser/targets`; `listOpen` to null (lista rozwinięta, dopóki nic nie wybrano) albo wybór właściciela. */
const previewState = {
  targets: null,
  selection: null, appliedParams: null, device: "laptop", wantShot: false, sync: true, listOpen: null,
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

async function previewFetchTargets() {
  const result = await previewClient.targets();
  if (result.ok) return result.data;
  previewHandleError(result.error);
  throw Object.assign(new Error(result.error.text), { code: result.error.code });
}

function previewTargetsResource() {
  previewState.targets = keyedResource("preview|targets", previewFetchTargets, { maxAgeMs: PREVIEW_TARGETS_MAX_AGE_MS });
  return previewState.targets;
}

function previewTargetsData() {
  return previewState.targets ? previewState.targets.data : null;
}

function previewStorage(write) {
  try {
    if (write) localStorage.setItem(PREVIEW_HISTORY_KEY, JSON.stringify(previewState.history));
    else previewState.history = previewHistoryLoad(localStorage.getItem(PREVIEW_HISTORY_KEY));
  } catch (_) { /* pamięć przeglądarki bywa niedostępna: historia działa wtedy tylko do końca karty */ }
}

function previewCurrentTree() {
  return previewTree(previewTargetsData(), "");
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
  if (!pane.url || !serviceConnected()) return;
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
  if (key === previewState.appliedParams || !previewTargetsData()) return;
  previewState.appliedParams = key;
  const selection = previewSelectionFromParams(previewTree(previewTargetsData(), ""), params);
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
  const area = document.querySelector("[data-preview-view]");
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
  previewApplySizes();
  previewMeasure();
}

/* ---------- Widok ---------- */
function previewButton(key, text, description, onClick, options) {
  const o = options || {};
  return h("button", { type: "button", klasa: ["button window-przycisk button-maly", o.variant || "button-obrys"], klucz: key, opis: description, "aria-label": o.label || null, "aria-pressed": o.pressed === undefined ? null : String(o.pressed),
    "aria-disabled": o.disabled ? "true" : null, onclick: () => { if (!o.disabled) onClick(); } }, text);
}

/* ---------- Lista projektów i adresów: `filter-list` (szukanie, rodzaj) + `data-table` z wierszem rozwijanym ---------- */
const PREVIEW_KINDS = [["production", "Produkcja"], ["staging", "Staging"], ["candidate", "Wydania"], ["site", "Pozostałe witryny"]];
// Produkcja miała listę w pasku bocznym o ograniczonej wysokości (1532 px całej strony); tabela na całą szerokość dostaje 8 wierszy, reszta przez „Pokaż kolejne”.
const PREVIEW_LIST_STEP = 8;

/* Identyfikator wiersza idzie do adresu (`?row=`), który nie dopuszcza znaku „|” z klucza adresu (`projekt|production`), więc zamiast niego stoi „:”. */
function previewRowId(key) {
  return String(key).replace(/\|/g, ":");
}

function previewRows(tree) {
  const rows = [];
  for (const group of tree.groups) {
    for (const item of [group.production, group.stagingListed ? group.staging : null, ...group.candidates].filter(Boolean)) rows.push({ id: previewRowId(item.key), group, groupLabel: group.label, item, kind: item.kind });
  }
  for (const item of tree.others) rows.push({ id: previewRowId(item.key), group: null, groupLabel: "Pozostałe witryny", item, kind: "site" });
  return rows;
}

function previewIsCurrent(row) {
  const sel = previewState.selection;
  return !!sel && ((!!sel.left && sel.left.key === row.item.key) || (!!sel.right && sel.right.key === row.item.key));
}

function previewShowRow(row) {
  previewOpenSelection({ left: previewPane(row.item), right: null, project: row.group && row.group.id }, true);
}

function previewCanCompare(row) {
  return !!row.group && row.item.kind === "candidate" && !!(row.group.production || row.group.staging);
}

function previewStateCell(row) {
  const item = row.item;
  const parts = [
    item.stateLabel ? plakietka(item.tone, item.stateLabel, null) : null,
    item.auth === "basic" || item.auth === "partial" ? plakietka("info", "Hasło", item.note) : null,
    !item.available && item.reason ? h("span", { klasa: "preview-browser-sub" }, item.reason) : null,
  ].filter(Boolean);
  return parts.length ? h("span", { klasa: "preview-browser-state" }, parts) : "—";
}

function previewColumns() {
  return [
    { id: "project", label: "Projekt", priority: 1, main: true, sortable: true, value: (r) => r.groupLabel, render: (r) => h("span", { klasa: "preview-browser-name" }, r.groupLabel) },
    { id: "target", label: "Adres", priority: 1, sortable: true, value: (r) => r.item.label,
      render: (r) => h("span", { klasa: "preview-browser-target" }, r.item.label, previewIsCurrent(r) ? plakietka("info", "Pokazany", null) : null, r.item.host ? h("span", { klasa: "preview-browser-sub" }, r.item.host) : null) },
    { id: "state", label: "Stan", priority: 1, sortable: true, value: (r) => r.item.stateLabel || "", render: previewStateCell },
    { id: "date", label: "Data", priority: 3, sortable: true, value: (r) => r.item.date || "", render: (r) => (r.item.date ? h("span", { klasa: "preview-browser-nowrap" }, previewDate(r.item.date)) : "—") },
    { id: "version", label: "Wersja", priority: 4, technical: true, sortable: true, value: (r) => r.item.version || "", render: (r) => (r.item.version ? h("span", { klasa: "mono" }, String(r.item.version)) : "—") },
  ];
}

function previewDetailItems(row) {
  const item = row.item;
  return [
    { id: "address", label: "Adres", value: item.url, mono: true, copy: true },
    { id: "version", label: "Wersja", value: item.version ? String(item.version) : null },
    { id: "commit", label: "Commit", value: item.commit, mono: true },
    { id: "date", label: "Data", value: previewDate(item.date) },
    { id: "server", label: "Serwer", value: item.server || null },
    { id: "password", label: "Hasło", value: item.note },
    { id: "reason", label: "Powód braku adresu", value: item.available ? null : item.reason },
  ].filter((entry) => entry.value);
}

function previewListActions(row) {
  if (!row.item.available) return {};
  return {
    main: { label: "Pokaż", icon: "strzalka", rowClick: true, navigation: true, opis: "Otwiera ten adres w podglądzie.", onclick: () => previewShowRow(row) },
    more: previewCanCompare(row) ? [{ id: "compare", label: "Porównaj z produkcją", onclick: () => previewCompare(row.group, row.item) }] : [],
  };
}

function previewListNotes(tree) {
  const notes = [];
  for (const group of tree.groups) {
    const items = [group.production, group.staging, ...group.candidates].filter(Boolean);
    if (!items.length) notes.push(group.id + ": " + (group.withoutRegistry ? "brak adresów w konfiguracji Caddy." : "projekt nie ma adresów produkcji ani stagingu."));
    if (group.withoutRegistry) notes.push(group.id + ": rejestr wydań leży na drugim serwerze, więc kandydatów nie widać.");
    if (group.releasesCount > group.candidates.length + (group.production ? 1 : 0)) notes.push(group.id + ": pokazano najnowsze wydania z " + group.releasesCount + ".");
  }
  return notes.length ? rozwijanyBlok("preview|notes-blok", "Uwagi do listy (" + notes.length + ")", h("ul", { klasa: "preview-browser-notes k-maly", klucz: "preview|notes", "data-preview-notes": "" }, notes.map((text) => h("li", null, text))), false) : null;
}

function previewListSection() {
  const tree = previewCurrentTree();
  const rows = previewRows(tree);
  const open = previewState.listOpen === null ? !(previewState.selection && previewState.selection.left) : previewState.listOpen;
  const kinds = PREVIEW_KINDS.filter(([kind]) => rows.some((r) => r.kind === kind)).map(([value, label]) => ({ value, label }));
  const body = rows.length
    ? filterList({
      key: "przegladarka", items: rows, step: PREVIEW_LIST_STEP, label: "Filtry adresów", emptyText: "Brak adresów do podglądu.",
      text: (r) => [r.groupLabel, r.item.label, r.item.host, r.item.version, r.item.commit].filter(Boolean).join(" "),
      dimensions: [{ id: "rodzaj", label: "Rodzaj", value: (r) => r.kind, options: kinds }],
      render: (visible) => dataTable({
        key: "przegladarka", label: "Projekty i adresy do podglądu", rows: visible, columns: previewColumns(), rowLabel: (r) => r.groupLabel + ": " + r.item.label, actions: previewListActions,
        emptyText: "Żaden adres nie pasuje do filtrów.",
        expand: { what: "szczegółów adresu", height: 120, load: (r) => Promise.resolve(r), render: (r) => factList({ key: "przegladarka-adres-" + r.id, label: "Szczegóły adresu: " + r.item.label, items: previewDetailItems(r) }) },
      }),
    })
    : pustyKomunikat("Brak projektów i adresów w konfiguracji Caddy.", "info");
  return section({ key: "przegladarka-lista", title: "Projekty i adresy", subtitle: "Produkcja, staging i wydania projektów oraz pozostałe witryny Caddy. „Pokaż” otwiera adres w podglądzie.",
    collapsible: true, open, onToggle: (wasCollapsed) => { previewState.listOpen = wasCollapsed; previewRefresh(); } }, body, previewListNotes(tree));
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
        h("input", { id: "preview-address", name: "address", type: "text", klasa: "field-wejscie preview-browser-address-field", wartosc: draft, list: "preview-history", autocomplete: "off", spellcheck: "false", klucz: "preview|address", placeholder: "https://…",
          "aria-invalid": previewState.error && previewState.draft !== null ? "true" : null, oninput: (e) => { previewState.draft = e.target.value; } }),
        h("datalist", { id: "preview-history", klucz: "preview|history" }, previewState.history.slice().reverse().map((a) => h("option", { value: a }))),
        h("button", { type: "submit", klasa: "button window-przycisk button-maly button-obrys", klucz: "preview|go", opis: "Otwiera wpisany adres, jeśli jest na liście adresów Danaco." }, "Przejdź"))),
    h("div", { klasa: "preview-browser-toolbar-row" },
      h("div", { klasa: "field preview-browser-short-field" },
        h("label", { for: "preview-width", klasa: "field-etykieta" }, "Szerokość"),
        h("select", { id: "preview-width", klasa: "field-wejscie", klucz: "preview|width", onchange: (e) => { previewState.device = e.target.value; previewRefresh(); if (previewState.wantShot) previewLoadAll(true); } }, previewDeviceOptions(previewState.device))),
      h("fieldset", { klasa: "preview-browser-mode", klucz: "preview|mode" },
        h("legend", { klasa: "field-etykieta" }, "Tryb"),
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

/* Stan panelu (przygotowanie biletu, zrzut, błąd) to ten sam `resourceView` co stan listy: obiekt w kształcie zasobu, bez własnego pobierania. */
function previewPaneState(pane, state, what, error, retry) {
  const resource = { state, data: null, error: error ? { message: error.text, code: error.code || null } : null, fetchedAt: null, reload: retry || null };
  return resourceView(resource, { key: "preview|pane-state|" + pane.id + "|" + state, what, height: 160, onRetry: retry });
}

function previewPaneBody(pane, device) {
  if (pane.phase === "ticket") return previewPaneState(pane, "loading", "podgląd");
  if (pane.phase === "error") return previewPaneState(pane, "error", "podgląd", pane.error || { text: "Nie udało się otworzyć podglądu." }, () => previewLoadPane(pane, false));
  if (pane.mode === "shot") {
    const shot = pane.shot;
    if (shot.phase === "loading") return previewPaneState(pane, "loading", "zrzut z danaco-nexus");
    if (shot.phase === "error") return previewPaneState(pane, "error", "zrzut", shot.error, () => previewShot(pane, pane.loadId));
    if (shot.phase === "ready") {
      const image = h("img", { klasa: "preview-browser-shot", klucz: "preview|shot|" + pane.id, "data-shot": pane.id, src: shot.data.image, alt: "Zrzut strony " + (pane.label || pane.url) + ", szerokość " + shot.data.width + " px" });
      return h("div", { klasa: "preview-browser-shot-box", klucz: "preview|shot-box|" + pane.id }, image);
    }
    return null;
  }
  return pane.src ? previewFrameBox(pane, device) : null;
}

function previewPaneView(pane, device) {
  const host = previewHostOf(pane.url || "");
  return h("article", { klasa: "preview-browser-pane", klucz: "preview|pane|" + pane.id, "data-pane-view": pane.id, "aria-labelledby": "preview-pane-" + pane.id },
    h("header", { klasa: "preview-browser-pane-head" },
      h("h3", { klasa: "preview-browser-pane-title", id: "preview-pane-" + pane.id }, pane.label || host),
      h("a", { href: pane.url, target: "_blank", rel: "noopener noreferrer", klasa: "button window-przycisk button-maly button-obrys", klucz: "preview|new-tab|" + pane.id, opis: "Otwiera stronę pod prawdziwym adresem w nowej karcie przeglądarki." }, "Otwórz w nowej karcie")),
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

function previewViewSection() {
  return section({ key: "przegladarka-podglad", title: "Podgląd" },
    h("div", { klasa: "preview-browser-view", klucz: "preview|view", "data-preview-view": "" }, previewToolbar(), previewPreviewArea()));
}

/* Treść po wczytaniu listy: komunikaty o danych, lista adresów i podgląd. Wywołuje ją `resourceView`, także przy odświeżeniu i po błędzie (stare dane zostają). */
function previewContent(t, data) {
  previewApplyParams(t);
  window.requestAnimationFrame(previewAfterRender);
  const errors = data.errors && data.errors.length ? komunikat("uwaga", "Nie wszystkie pliki Caddy dało się odczytać: " + data.errors.slice(0, 2).join("; ") + ".", null) : null;
  const credentials = data.credentials && data.credentials.previews === false ? komunikat("info", "Serwer nie ma poświadczeń do podglądów za hasłem, więc takie strony zwrócą odmowę dostępu.", null) : null;
  return [errors, credentials, previewListSection(), previewViewSection()];
}

export function previewBrowserView(t) {
  const base = { tytul: "Przeglądarka", kicker: topicLabelOfRoute("preview-browser"), h1: "Przeglądarka", lead: "Podgląd produkcji i stagingu projektów bez wychodzenia z Diagnostic." };
  if (!serviceConnected()) {
    return Object.assign(base, { freshness: { at: null, source: "manual", connected: false }, tresc: [komunikat("info", "Przeglądarka jest dostępna, gdy strona ma połączenie z usługą diagnostyki.")] });
  }
  if (!previewState.loadedStorage) {
    previewState.loadedStorage = true;
    previewStorage(false);
  }
  previewListen();
  const resource = previewTargetsResource();
  return Object.assign(base, {
    refresh: () => resource.reload(), freshness: resourceFreshness(resource),
    tresc: [resourceView(resource, { key: "przegladarka", what: "listy projektów i adresów", emptyWhat: "projektów i adresów", height: 320, render: (data) => previewContent(t, data) })],
  });
}
