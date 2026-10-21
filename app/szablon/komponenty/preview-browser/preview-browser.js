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
  previewPingAddress,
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

/* ---------- Przeglądarka: szybki podgląd produkcji i przedsionka projektów (adres #/przegladarka, parametry ?url=, ?projekt=, ?kandydat=) ----------
   Pakiet na żądanie „preview-browser”: moduły są sklejane w jeden skrypt, więc każda nazwa najwyższego poziomu ma przedrostek „preview”.
   Ramka ładuje stronę przez proxy Diagnostic (bilet w adresie, hasło dokłada serwer); gdy ramka jest niemożliwa, zostaje zrzut z przeglądarki na nexusie. */
const PREVIEW_HISTORY_KEY = "danaco-przegladarka-historia";
const PREVIEW_TARGETS_MAX_AGE_MS = 120000;

function previewConnected() {
  return app.tryb === "na-zywo" && !!app.sesja && !!app.adres;
}

const previewClient = previewApiClient({
  request: (path, o) => zadanieJson(app.adres, path, { metoda: o.method, cialo: o.body, limit: o.timeoutMs }).then((r) => ({ network: r.siec, timeout: r.przerwane, status: r.status, data: r.dane })),
});

function previewNewPane(id) {
  return { id, url: null, loadedUrl: null, label: null, key: null, mode: "frame", phase: "idle", error: null, ticket: null, src: null, nonce: 0, startedAt: 0, loadMs: null, probe: null,
    shot: { phase: "idle", data: null, error: null }, note: null, title: "" };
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
  Object.assign(pane, fresh, { url: target.url, label: target.label, key: target.key || null });
}

function previewDeviceNow() {
  return previewDevice(previewState.device);
}

async function previewPing(frameAddress) {
  const path = previewPingAddress(frameAddress);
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
  if (result.ok && result.data.sonda) pane.probe = result.data.sonda;
  previewRefresh();
}

async function previewLoadPane(pane, forceShot) {
  if (!pane.url || !previewConnected()) return;
  pane.loadId = (pane.loadId || 0) + 1;
  const loadId = pane.loadId;
  Object.assign(pane, { phase: "ticket", error: null, loadMs: null, probe: null, src: null, loadedUrl: pane.url, shot: { phase: "idle", data: null, error: null } });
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
    ticket = { url: pane.url, frameAddress: result.data.adres_ramki, expiresAt: Date.parse(result.data.wazny_do), auth: result.data.uwierzytelnienie, credentials: result.data.poswiadczenia };
    pane.ticket = ticket;
  }
  const ping = await previewPing(ticket.frameAddress);
  if (pane.loadId !== loadId) return;
  if (ping.blocked) {
    Object.assign(pane, { mode: "shot", note: ping.reason, phase: "ready" });
    await previewShot(pane, loadId);
    return;
  }
  pane.nonce += 1;
  pane.note = null;
  pane.src = previewFrameSrc(app.adres, ticket.frameAddress, pane.nonce);
  pane.startedAt = performance.now();
  pane.phase = "ready";
  previewRefresh();
  previewClient.probe(pane.url).then((result) => {
    if (pane.loadId !== loadId) return;
    pane.probe = result.ok ? result.data : { error: result.error };
    previewHandleError(result.ok ? null : result.error);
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
  const tree = previewTree(previewState.targets.data, "");
  const params = t && t.parametry ? t.parametry : {};
  const key = JSON.stringify({ url: params.url || null, projekt: params.projekt || null, kandydat: params.kandydat || null });
  if (key === previewState.appliedParams || !previewState.targets.data) return;
  previewState.appliedParams = key;
  const selection = previewSelectionFromParams(tree, params);
  if (selection.left || selection.error) previewOpenSelection(selection, !!selection.left);
}

/* ---------- Komunikaty z ramek: gotowość, adres po nawigacji w ramce, przewijanie razem ---------- */
function previewFrameElement(id) {
  return document.querySelector('iframe[data-preview-pane="' + id + '"]');
}

function previewOnMessage(event) {
  const message = previewFrameMessage(event.data);
  if (!message) return;
  const entries = Object.values(previewState.panes);
  const pane = entries.find((p) => { const el = previewFrameElement(p.id); return el && el.contentWindow === event.source; });
  if (!pane) return;
  if (message.type === "scroll") {
    const other = previewState.selection && previewState.selection.right ? (pane.id === "left" ? previewState.panes.right : previewState.panes.left) : null;
    const el = other && previewState.sync ? previewFrameElement(other.id) : null;
    if (el && el.contentWindow) el.contentWindow.postMessage({ danacoPrzegladarka: 1, typ: "ustaw", ulamek: message.fraction }, "*");
    return;
  }
  pane.syncReady = true;
  pane.title = message.title || "";
  const next = message.path ? previewUrlWithPath(pane.url, message.path) : null;
  if (next && next !== pane.url) {
    pane.url = next;
    if (pane.id === "left" && !(previewState.selection && previewState.selection.right)) previewSyncAddress(true);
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
  const area = document.querySelector(".preview-browser-podglad");
  if (!area) return;
  const width = area.clientWidth;
  if (Math.abs(width - previewState.panelWidth) > 2) {
    previewState.panelWidth = width;
    previewRefresh();
  }
}

/* Pola formularza nie są odtwarzane przy uzgadnianiu widoku (żeby nie gubić wpisywanego tekstu), więc wartości ustawia się tu: adres z wyboru i szerokość urządzenia. */
function previewAfterRender() {
  const input = document.getElementById("preview-adres");
  if (input && document.activeElement !== input) {
    const wanted = previewState.draft !== null ? previewState.draft : (previewState.panes.left.url || "");
    if (input.value !== wanted) input.value = wanted;
  }
  const select = document.getElementById("preview-szerokosc");
  if (select && select.value !== previewState.device) select.value = previewState.device;
  const search = document.getElementById("preview-szukaj");
  if (search && document.activeElement !== search && search.value !== previewState.query) search.value = previewState.query;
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
    actions.push(previewButton("preview|pokaz|" + item.key, "Pokaż", "Otwiera ten adres w podglądzie po prawej.", () => previewOpenSelection({ left: previewPane(item), right: null, project: group && group.id }, true), { label: "Pokaż: " + item.label + (group ? " (" + group.label + ")" : "") }));
    if (group && item.kind === "candidate" && (group.production || group.staging)) {
      actions.push(previewButton("preview|porownaj|" + item.key, "Porównaj", "Pokazuje produkcję i tego kandydata obok siebie.", () => previewCompare(group, item), { label: "Porównaj z produkcją: " + item.label + " (" + group.label + ")" }));
    }
  }
  return h("li", { klasa: ["preview-browser-pozycja", current && "preview-browser-pozycja-biezaca", !item.available && "preview-browser-pozycja-brak"], klucz: "preview|poz|" + item.key, "aria-current": current ? "true" : null },
    h("div", { klasa: "preview-browser-pozycja-opis" },
      h("span", { klasa: "preview-browser-pozycja-nazwa" }, item.label),
      item.stateLabel ? plakietka(item.tone, item.stateLabel, null) : null,
      item.auth === "basic" || item.auth === "czesciowe" ? plakietka("info", "Hasło", item.note) : null),
    subtitle ? h("span", { klasa: "preview-browser-pozycja-podpis k-maly" }, subtitle) : null,
    item.available ? h("span", { klasa: "preview-browser-pozycja-akcje" }, actions) : h("span", { klasa: "preview-browser-pozycja-powod k-maly" }, item.reason));
}

function previewList(tree) {
  const groups = tree.groups.map((group) => {
    const items = [group.production, group.staging, ...group.candidates].filter(Boolean);
    return h("section", { klasa: "preview-browser-grupa", klucz: "preview|grupa|" + group.id, "aria-labelledby": "preview-grupa-" + group.id },
      h("h3", { klasa: "preview-browser-grupa-tytul", id: "preview-grupa-" + group.id }, group.label),
      items.length ? h("ul", { klasa: "preview-browser-lista-pozycji" }, items.map((item) => previewListItem(group, item)))
        : h("p", { klasa: "k-maly preview-browser-pusta" }, group.withoutRegistry ? "Brak adresów w konfiguracji Caddy." : "Projekt nie ma adresów produkcji ani przedsionka."),
      group.withoutRegistry ? h("p", { klasa: "k-maly preview-browser-pusta" }, "Rejestr wydań tego projektu leży na drugim serwerze, więc kandydatów nie widać.") : null,
      group.releasesCount > group.candidates.length + (group.production ? 1 : 0) ? h("p", { klasa: "k-maly preview-browser-pusta" }, "Pokazano najnowsze wydania z " + group.releasesCount + ".") : null);
  });
  const others = tree.others.length ? h("section", { klasa: "preview-browser-grupa", klucz: "preview|grupa|inne", "aria-labelledby": "preview-grupa-inne" },
    h("h3", { klasa: "preview-browser-grupa-tytul", id: "preview-grupa-inne" }, "Pozostałe witryny"),
    h("ul", { klasa: "preview-browser-lista-pozycji" }, tree.others.map((item) => previewListItem(null, item)))) : null;
  return [groups, others, tree.total ? null : pustyKomunikat("Nic nie pasuje do wyszukiwania.", "info")];
}

function previewListPanel() {
  const tree = previewCurrentTree();
  return h("aside", { klasa: "preview-browser-lista", klucz: "preview|lista", "data-otwarta": previewState.listOpen ? "true" : "false" },
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-maly przycisk-obrys preview-browser-lista-przelacznik", klucz: "preview|lista|przelacznik", "aria-expanded": String(previewState.listOpen), "aria-controls": "preview-lista-tresc",
      opis: "Pokazuje albo chowa listę projektów i kandydatów.", onclick: () => { previewState.listOpen = !previewState.listOpen; previewRefresh(); } }, previewState.listOpen ? "Ukryj listę" : "Pokaż listę"),
    h("nav", { klasa: "preview-browser-lista-tresc", id: "preview-lista-tresc", "aria-label": "Projekty i kandydaci", klucz: "preview|lista|tresc" },
      h("h2", { klasa: "tylko-czytnik" }, "Projekty i kandydaci"),
      h("div", { klasa: "pole preview-browser-szukaj" },
        h("label", { for: "preview-szukaj", klasa: "pole-etykieta" }, "Szukaj projektu"),
        h("input", { id: "preview-szukaj", type: "search", klasa: "pole-wejscie", autocomplete: "off", spellcheck: "false", wartosc: previewState.query, klucz: "preview|szukaj", placeholder: "Projekt, wersja albo adres",
          oninput: (e) => { previewState.query = e.target.value; previewRefresh(); } })),
      previewList(tree)));
}

function previewSelectOptions(items, current) {
  return items.map((item) => h("option", Object.assign({ value: item.id }, item.id === current ? { selected: "" } : {}), item.label + (item.width ? " · " + item.width + " px" : "")));
}

function previewToolbar() {
  const left = previewState.panes.left;
  const comparing = !!(previewState.selection && previewState.selection.right);
  const hasAddress = !!(previewState.selection && previewState.selection.left);
  const draft = previewState.draft !== null ? previewState.draft : (left.url || "");
  return h("div", { klasa: "preview-browser-pasek", klucz: "preview|pasek", rola: "group", "aria-label": "Pasek podglądu" },
    h("div", { klasa: "preview-browser-pasek-wiersz" },
      previewButton("preview|poprzedni", "Poprzedni", "Wraca do poprzedniego adresu z historii paska.", () => previewStep(-1), { label: "Poprzedni adres z historii", disabled: previewState.historyIndex <= 0 }),
      previewButton("preview|nastepny", "Następny", "Przechodzi do następnego adresu z historii paska.", () => previewStep(1), { label: "Następny adres z historii", disabled: previewState.historyIndex >= previewState.history.length - 1 }),
      previewButton("preview|przeladuj", "Przeładuj", "Pobiera obie strony od nowa; niczego nie zmienia na serwerach.", () => { for (const p of previewPaneList()) p.ticket = null; previewLoadAll(false); }, { label: "Przeładuj podgląd", disabled: !hasAddress }),
      h("form", { klasa: "preview-browser-adres", klucz: "preview|adres-formularz", onsubmit: (e) => { e.preventDefault(); previewNavigate(e.target.elements.adres.value); } },
        h("label", { for: "preview-adres", klasa: "tylko-czytnik" }, "Adres strony"),
        h("input", { id: "preview-adres", name: "adres", type: "text", klasa: "pole-wejscie preview-browser-adres-pole", wartosc: draft, list: "preview-historia", autocomplete: "off", spellcheck: "false", klucz: "preview|adres", placeholder: "https://…",
          "aria-invalid": previewState.error && previewState.draft !== null ? "true" : null, oninput: (e) => { previewState.draft = e.target.value; } }),
        h("datalist", { id: "preview-historia", klucz: "preview|historia" }, previewState.history.slice().reverse().map((a) => h("option", { value: a }))),
        h("button", { type: "submit", klasa: "przycisk okno-przycisk przycisk-maly przycisk-obrys", klucz: "preview|przejdz", opis: "Otwiera wpisany adres, jeśli jest na liście adresów Danaco." }, "Przejdź"))),
    h("div", { klasa: "preview-browser-pasek-wiersz" },
      h("div", { klasa: "pole preview-browser-pole-krotkie" },
        h("label", { for: "preview-szerokosc", klasa: "pole-etykieta" }, "Szerokość"),
        h("select", { id: "preview-szerokosc", klasa: "pole-wejscie", klucz: "preview|szerokosc", onchange: (e) => { previewState.device = e.target.value; previewRefresh(); if (previewState.wantShot) previewLoadAll(true); } }, previewSelectOptions(PREVIEW_DEVICES, previewState.device))),
      h("fieldset", { klasa: "preview-browser-tryb", klucz: "preview|tryb" },
        h("legend", { klasa: "pole-etykieta" }, "Tryb"),
        previewButton("preview|tryb|ramka", "Ramka", "Osadza stronę w ramce przez proxy Diagnostic.", () => { previewState.wantShot = false; for (const p of previewPaneList()) p.note = null; previewLoadAll(false); }, { pressed: !previewState.wantShot }),
        previewButton("preview|tryb|zrzut", "Zrzut", "Pokazuje zrzut strony z przeglądarki na danaco-nexus (szerokość 400 albo 1366 px).", () => { previewState.wantShot = true; previewLoadAll(true); }, { pressed: previewState.wantShot })),
      comparing ? h("label", { klasa: "preview-browser-synchronizacja", klucz: "preview|sync" },
        h("input", { type: "checkbox", id: "preview-sync", checked: previewState.sync ? "" : null, onchange: (e) => { previewState.sync = e.target.checked; previewRefresh(); } }), " Przewijaj razem") : null,
      comparing ? previewButton("preview|zakoncz-porownanie", "Jeden podgląd", "Wraca do podglądu jednej strony.", () => previewOpenSelection({ left: previewState.selection.left, right: null }, false)) : null),
    previewState.error ? h("div", { klucz: "preview|blad-adresu" }, komunikat("uwaga", previewState.error, null)) : null);
}

function previewProbeLine(pane) {
  const probe = pane.probe;
  const parts = [];
  if (probe && probe.kod !== undefined) {
    const info = previewStatusInfo(probe.kod);
    parts.push(plakietka(info.tone, info.text, info.description, "preview|kod|" + pane.id));
    parts.push(h("span", { klucz: "preview|czas-serwera|" + pane.id }, "Serwer: " + previewDuration(probe.czas_ms) + (probe.rozmiar_b !== undefined ? " · " + previewSize(probe.rozmiar_b) : "")));
  } else if (probe && probe.error) {
    parts.push(plakietka("neutralna", "Brak sondy", probe.error.text, "preview|kod|" + pane.id));
  } else if (pane.phase === "ready") {
    parts.push(h("span", { klucz: "preview|sonda-trwa|" + pane.id }, "Sprawdzam odpowiedź…"));
  }
  if (pane.mode === "frame" && pane.loadMs !== null) parts.push(h("span", { klucz: "preview|czas-ladowania|" + pane.id }, "Załadowano w " + previewDuration(pane.loadMs)));
  if (pane.mode === "shot" && pane.shot.data) parts.push(h("span", { klucz: "preview|czas-zrzutu|" + pane.id }, "Zrzut: " + previewDuration(pane.shot.data.czas_ms) + " · " + pane.shot.data.szerokosc + "×" + pane.shot.data.wysokosc + " px"));
  if (probe && probe.usuniete_naglowki && probe.usuniete_naglowki.length) parts.push(h("span", { klasa: "k-maly", klucz: "preview|zdjete|" + pane.id }, "Proxy zdjęło: " + probe.usuniete_naglowki.join(", ") + "."));
  if (probe && probe.poswiadczenia_uzyte) parts.push(h("span", { klasa: "k-maly", klucz: "preview|haslo|" + pane.id }, "Hasło dołożył serwer."));
  if (probe && probe.przekierowanie_zablokowane) parts.push(h("span", { klasa: "k-maly", klucz: "preview|przekierowanie|" + pane.id }, "Przekierowanie poza listę adresów Danaco zablokowane."));
  return h("p", { klasa: "preview-browser-stan", klucz: "preview|stan|" + pane.id, rola: "status" }, parts);
}

function previewFrameBox(pane, device) {
  const available = Math.max(200, (previewState.panelWidth || 900) / (previewState.selection && previewState.selection.right ? 2 : 1) - 24);
  const width = device.width || Math.floor(available);
  const scale = previewScale(available, device.width);
  const box = h("div", { klasa: "preview-browser-pudelko", klucz: "preview|pudelko|" + pane.id });
  box.style.width = Math.floor(width * scale) + "px";
  box.style.height = Math.floor(device.height * scale) + "px";
  const frame = h("iframe", { klasa: "preview-browser-ramka", klucz: "preview|ramka|" + pane.id, "data-preview-pane": pane.id, src: pane.src, title: "Podgląd: " + (pane.label || pane.url),
    sandbox: "allow-scripts allow-forms allow-popups", referrerpolicy: "no-referrer", loading: "eager", onload: () => previewFrameLoaded(pane) });
  frame.style.width = width + "px";
  frame.style.height = device.height + "px";
  frame.style.transform = "scale(" + scale + ")";
  box.appendChild(frame);
  return box;
}

function previewFrameLoaded(pane) {
  if (pane.startedAt && pane.loadMs === null) {
    pane.loadMs = Math.round(performance.now() - pane.startedAt);
    previewRefresh();
  }
}

function previewPaneBody(pane, device) {
  if (pane.phase === "ticket") return ladowanie("Przygotowuję podgląd…", "preview|ladowanie|" + pane.id);
  if (pane.phase === "error") return bladPobierania(pane.error ? pane.error.text : "Nie udało się otworzyć podglądu.", () => previewLoadPane(pane, false), "preview|blad|" + pane.id);
  if (pane.mode === "shot") {
    const shot = pane.shot;
    if (shot.phase === "loading") return ladowanie("Robię zrzut na danaco-nexus…", "preview|zrzut-trwa|" + pane.id);
    if (shot.phase === "error") return bladPobierania(shot.error.text, () => previewShot(pane, pane.loadId), "preview|zrzut-blad|" + pane.id);
    if (shot.phase === "ready") {
      const image = h("img", { klasa: "preview-browser-zrzut", klucz: "preview|zrzut|" + pane.id, src: shot.data.obraz, alt: "Zrzut strony " + (pane.label || pane.url) + ", szerokość " + shot.data.szerokosc + " px" });
      return h("div", { klasa: "preview-browser-zrzut-pudelko", klucz: "preview|zrzut-pudelko|" + pane.id }, image);
    }
    return null;
  }
  return pane.src ? previewFrameBox(pane, device) : null;
}

function previewPaneView(pane, device) {
  const host = previewHostOf(pane.url || "");
  return h("article", { klasa: "preview-browser-panel", klucz: "preview|panel|" + pane.id, "aria-labelledby": "preview-panel-" + pane.id },
    h("header", { klasa: "preview-browser-panel-naglowek" },
      h("h3", { klasa: "preview-browser-panel-tytul", id: "preview-panel-" + pane.id }, pane.label || host),
      h("a", { href: pane.url, target: "_blank", rel: "noopener noreferrer", klasa: "przycisk okno-przycisk przycisk-maly przycisk-obrys", klucz: "preview|nowa-karta|" + pane.id, opis: "Otwiera stronę pod prawdziwym adresem w nowej karcie przeglądarki." }, "Otwórz w nowej karcie")),
    h("p", { klasa: "k-maly preview-browser-adres-tekst", klucz: "preview|adres-tekst|" + pane.id }, pane.url),
    pane.note ? komunikat("info", "Pokazuję zrzut zamiast ramki. " + pane.note, null) : null,
    pane.title ? h("p", { klasa: "k-maly", klucz: "preview|tytul|" + pane.id }, "Tytuł strony: " + pane.title) : null,
    previewProbeLine(pane),
    previewPaneBody(pane, device));
}

function previewPreviewArea() {
  const sel = previewState.selection;
  const device = previewDeviceNow();
  if (!sel || !sel.left) {
    return h("div", { klasa: "preview-browser-puste", klucz: "preview|puste" }, pustyKomunikat("Wybierz projekt z listy albo wpisz adres strony Danaco.", "info"));
  }
  const panes = previewPaneList();
  return h("div", { klasa: ["preview-browser-panele", panes.length > 1 && "preview-browser-panele-dwa"], klucz: "preview|panele" }, panes.map((pane) => previewPaneView(pane, device)));
}

export function previewBrowserView(t) {
  const base = {
    tytul: "Przeglądarka", kicker: "Serwery · Łączność", h1: "Przeglądarka", lead: "Podgląd produkcji i przedsionka projektów bez wychodzenia z Diagnostic.",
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
    return Object.assign(base, { tresc: [resource.error ? bladPobierania(resource.error.text, () => previewLoadTargets(true), "preview|blad") : ladowanie("Wczytuję projekty i adresy…", "preview|ladowanie")] });
  }
  previewApplyParams(t);
  window.requestAnimationFrame(previewAfterRender);
  const errors = resource.data.bledy && resource.data.bledy.length ? komunikat("uwaga", "Nie wszystkie pliki Caddy dało się odczytać: " + resource.data.bledy.slice(0, 2).join("; ") + ".", null) : null;
  const credentials = resource.data.poswiadczenia && resource.data.poswiadczenia.previews === false ? komunikat("info", "Serwer nie ma poświadczeń do podglądów za hasłem, więc takie strony zwrócą odmowę dostępu.", null) : null;
  return Object.assign(base, {
    tresc: [errors, credentials, h("div", { klasa: "preview-browser", klucz: "preview|uklad" }, previewListPanel(), h("section", { klasa: "preview-browser-podglad", klucz: "preview|podglad", "aria-label": "Podgląd" }, h("h2", { klasa: "tylko-czytnik" }, "Podgląd"), previewToolbar(), previewPreviewArea())),
      resource.error ? komunikat("uwaga", "Nie udało się odświeżyć listy: " + resource.error.text) : null,
      h("p", { klasa: "k-maly", klucz: "preview|odczyt" }, "Lista: " + (czasZWiekiem(resource.data.pobrano) || "bieżąca") + ".")],
  });
}
