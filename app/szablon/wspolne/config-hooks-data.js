import { app } from "./stale.js";
import { zadanieJson } from "./komunikacja.js";
import { odswiezWidok } from "./rysowanie-widoku.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi } from "../komponenty/okno-naprawy/okno-naprawy.js";
import { wylogujLokalnie } from "../komponenty/logowanie/logowanie.js";
import { pobierzZasob, wpisZasobu } from "./config-zasoby-dane.js";

/* ---------- Karta „Hooki”: adresy API, słowniki etykiet i wywołania walidacji, prób i odczytu wyniku ---------- */
export const HOOKS_PATH = "/api/danaco-config/hooki";
const HOOKS_VALIDATION_LIMIT_MS = 60000;
const HOOKS_TRIAL_LIMIT_MS = 20000;

export const HOOKS_STATE_LABELS = { enabled: "Włączona", log_only: "Tylko dziennik", disabled: "Wyłączona" };
export const HOOKS_STATE_LEVELS = { enabled: "ok", log_only: "info", disabled: "neutralna" };
export const HOOKS_ACTION_LEVELS = { block: "krytyczne", ask: "uwaga", allow: "ok", add_context: "info", run: "uwaga", notify: "neutralna", log: "neutralna" };
export const HOOKS_PATTERN_TYPES = [
  ["program", "Program"], ["program_subcommand", "Program i podpolecenie"], ["redirect_to", "Przekierowanie do"], ["target_path", "Ścieżka celu"],
  ["regex_text", "Tekst (regex)"], ["mcp_url", "Adres MCP"], ["input_field", "Pole wejścia"],
];
export const HOOKS_CONDITION_FIELDS = [
  ["tool", "Narzędzie"], ["command", "Polecenie"], ["path", "Ścieżka"], ["cwd", "Katalog roboczy"], ["account", "Konto"], ["server", "Serwer"], ["place", "Miejsce"], ["project", "Projekt"],
  ["agent", "Agent"], ["subagent_type", "Typ podagenta"], ["hour", "Godzina"], ["weekday", "Dzień tygodnia"], ["order", "Zlecenie"], ["role", "Rola"],
];
export const HOOKS_CONDITION_OPERATORS = [
  ["equals", "równa się"], ["not_equals", "nie równa się"], ["contains", "zawiera"], ["starts_with", "zaczyna się od"], ["ends_with", "kończy się na"], ["regex", "pasuje do wyrażenia"],
  ["in_list", "jest na liście"], ["greater", "większe niż"], ["less", "mniejsze niż"],
];
export const HOOKS_AGENT_SCOPES = [["all", "Wszyscy"], ["main", "Agent główny"], ["subagents", "Podagenci"]];
export const HOOKS_SERVER_SCOPES = [["", "Oba serwery"], ["danaco-server", "danaco-server"], ["danaco-nexus", "danaco-nexus"]];
export const HOOKS_NOTIFY_LEVELS = [["info", "Informacja"], ["warning", "Ostrzeżenie"], ["critical", "Krytyczne"]];
export const HOOKS_TRIAL_RESULTS = { deny: ["krytyczne", "Zablokuje"], ask: ["uwaga", "Zapyta"], allow: ["ok", "Zezwoli"], none: ["neutralna", "Bez decyzji"] };

export function hooksNewRule() {
  return {
    id: "", name: "", label: "{tool}: ", event: "PreToolUse", tool: "Bash", pattern: { type: "program", values: [] }, release: [], conditions: { join: "and", rows: [] },
    scope: { servers: [], agents: "all" }, action: { type: "block", timeout_s: 5 }, state: "log_only", order: 100, criticality: "normal",
  };
}

function hooksConnected() {
  return !!app.sesja && app.tryb === "na-zywo" && !!app.adres;
}

/* Odczyt karty (reguły, schemat, stan wykonania); pamięć odczytów wspólna z pozostałymi edytorami konfiguracji. */
export function hooksFetch(force) {
  return pobierzZasob(HOOKS_PATH, force);
}

export function hooksEntry() {
  return wpisZasobu(HOOKS_PATH);
}

export function hooksFetchJournal(rule, force) {
  return pobierzZasob(HOOKS_PATH + "/journal?rule=" + encodeURIComponent(rule), force);
}

export function hooksJournalEntry(rule) {
  return wpisZasobu(HOOKS_PATH + "/journal?rule=" + encodeURIComponent(rule));
}

export function hooksFetchScope(force) {
  return pobierzZasob(HOOKS_PATH + "/scope", force);
}

export function hooksScopeEntry() {
  return wpisZasobu(HOOKS_PATH + "/scope");
}

function hooksFailure(r) {
  const b = bladZOdpowiedzi(r);
  if (b.kod === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  return { ok: false, blad: b.komunikat + (b.pomoc ? " " + b.pomoc : ""), kod: b.kod || null };
}

async function hooksRequest(path, body, limit) {
  if (!hooksConnected()) return { ok: false, blad: "Brak połączenia z usługą diagnostyki.", kod: null };
  const r = await zadanieJson(app.adres, path, body === undefined ? { limit } : { metoda: "POST", cialo: body, limit });
  return r.siec && r.dane && r.dane.ok === true ? { ok: true, dane: r.dane } : hooksFailure(r);
}

/* Walidacja bez zapisu: schemat, reguły panelu, moduł oceny reguł, różnice tekstowe, ryzyko i plik potrzeb. */
export function hooksValidate(body) {
  return hooksRequest(HOOKS_PATH + "/validate", body, HOOKS_VALIDATION_LIMIT_MS);
}

export function hooksTrialEvent(body) {
  return hooksRequest(HOOKS_PATH + "/trial", body, HOOKS_TRIAL_LIMIT_MS);
}

export function hooksStartTrial24h(body) {
  return hooksRequest(HOOKS_PATH + "/trial-24h", body, HOOKS_TRIAL_LIMIT_MS);
}

export function hooksReadTrial24h(id) {
  return hooksRequest(HOOKS_PATH + "/trial-24h?id=" + encodeURIComponent(id), undefined, HOOKS_TRIAL_LIMIT_MS);
}

/* Po zapisie, wyłączniku albo wznowieniu odczyty karty są nieaktualne. */
export function hooksRefreshAfterChange() {
  for (const sciezka of [HOOKS_PATH, HOOKS_PATH + "/scope"]) wpisZasobu(sciezka).pobrano = 0;
  odswiezWidok();
}
