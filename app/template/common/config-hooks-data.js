// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "./stale.js";
import { zadanieJson } from "./communication.js";
import { odswiezWidok } from "./view-rendering.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi } from "../components/repair-window/repair-window.js";
import { wylogujLokalnie } from "../components/login/login.js";
import { pobierzZasob, wpisZasobu } from "./config-resources-data.js";
import { serviceConnected } from "./service-connection.js";

/* ---------- Karta „Hooki”: adresy API, słowniki etykiet i wywołania walidacji, prób i odczytu wyniku ---------- */
export const HOOKS_PATH = "/api/danaco-config/hooki";
const HOOKS_VALIDATION_LIMIT_MS = 60000;
const HOOKS_TRIAL_LIMIT_MS = 20000;

export const HOOKS_STATE_LABELS = { enabled: "Włączona", log_only: "Tylko dziennik", disabled: "Wyłączona" };
export const HOOKS_STATE_LEVELS = { enabled: "ok", log_only: "info", disabled: "neutralna" };
export const HOOKS_ACTION_LEVELS = { block: "krytyczne", ask: "uwaga", allow: "ok", add_context: "info", run: "uwaga", notify: "neutralna", log: "neutralna", set_input: "info" };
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

/* Hooki zainstalowane w polityce zarządzanej i miejscach obu serwerów oraz ich wywołania z 24 godzin (tylko odczyt). */
export function hooksFetchInstalled(force) {
  return pobierzZasob(HOOKS_PATH + "/zainstalowane", force);
}

export function hooksInstalledEntry() {
  return wpisZasobu(HOOKS_PATH + "/zainstalowane");
}

/* Szablony własnych reguł: każdy zaczyna w trybie „Tylko dziennik”, więc po zapisie tylko notuje, co by zrobił. */
export const HOOKS_TEMPLATES = [
  { id: "git-push-force", name: "Wymuszony push w git", opis: "Wymuszone wypchnięcie nadpisuje cudzą historię gałęzi.",
    rule: { event: "PreToolUse", tool: "Bash", label: "{tool}: wymuszony push", pattern: { type: "program_subcommand", values: ["git push --force*", "git push -f", "git push --force-with-lease*"] },
      action: { type: "block", timeout_s: 5 } } },
  { id: "skrypt-z-sieci", name: "Skrypt z sieci prosto do powłoki", opis: "curl albo wget przekazany wprost do sh lub bash uruchamia nieznany kod.",
    rule: { event: "PreToolUse", tool: "Bash", label: "{tool}: skrypt z sieci do powłoki", pattern: { type: "regex_text", regex: "(curl|wget)[^|;]*\\|\\s*(sudo\\s+)?(ba|z)?sh\\b" },
      action: { type: "block", timeout_s: 5 } } },
  { id: "chmod-777", name: "Prawa 777", opis: "chmod 777 daje zapis wszystkim kontom serwera.",
    rule: { event: "PreToolUse", tool: "Bash", label: "{tool}: chmod 777", pattern: { type: "program_subcommand", values: ["chmod 777*", "chmod -R 777*", "chmod a+rwx*"] },
      action: { type: "block", timeout_s: 5 } } },
  { id: "npm-globalnie", name: "Globalna instalacja npm", opis: "Pakiety globalne zmieniają system; programy instaluje się na danaco-nexus.",
    rule: { event: "PreToolUse", tool: "Bash", label: "{tool}: npm install -g", pattern: { type: "program_subcommand", values: ["npm install -g*", "npm i -g*", "npm install --global*"] },
      action: { type: "ask", timeout_s: 5 } } },
  { id: "docker-prune", name: "Czyszczenie Dockera", opis: "docker system prune usuwa zatrzymane kontenery, sieci i obrazy.",
    rule: { event: "PreToolUse", tool: "Bash", label: "{tool}: docker system prune", pattern: { type: "program_subcommand", values: ["docker system prune*", "docker volume prune*"] },
      action: { type: "ask", timeout_s: 5 } } },
  { id: "przekierowanie-etc", name: "Przekierowanie do /etc", opis: "Zapis do plików systemowych z pominięciem repozytorium konfiguracji.",
    rule: { event: "PreToolUse", tool: "Bash", label: "{tool}: zapis do /etc", pattern: { type: "redirect_to", values: ["/etc/*"] }, action: { type: "block", timeout_s: 5 } } },
  { id: "sudo-powiadomienie", name: "Powiadomienie o sudo", opis: "Każde użycie sudo trafia do powiadomień (najwyżej raz na 10 minut).",
    rule: { event: "PreToolUse", tool: "Bash", label: "{tool}: sudo", pattern: { type: "program", values: ["sudo"] }, action: { type: "notify", timeout_s: 5, level: "info", min_interval_s: 600 } } },
];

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
  if (!serviceConnected()) return { ok: false, blad: "Brak połączenia z usługą diagnostyki.", kod: null };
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
  for (const sciezka of [HOOKS_PATH, HOOKS_PATH + "/scope", HOOKS_PATH + "/zainstalowane"]) wpisZasobu(sciezka).pobrano = 0;
  odswiezWidok();
}
