import { app } from "./stale.js";
import { zadanieJson } from "./komunikacja.js";
import { odswiezWidok } from "./rysowanie-widoku.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi } from "../komponenty/okno-naprawy/okno-naprawy.js";
import { wylogujLokalnie } from "../komponenty/logowanie/logowanie.js";
import { pobierzZasob, wpisZasobu } from "./config-zasoby-dane.js";

/* ---------- Karta „Hooki”: adresy API, słowniki etykiet i wywołania sprawdzenia, prób i odczytu wyniku ---------- */
const REGULY_SCIEZKA = "/api/danaco-config/hooki";
const REGULY_LIMIT_SPRAWDZENIA_MS = 60000;
const REGULY_LIMIT_PROBY_MS = 20000;

export const REGULY_ETYKIETY_STANU = { enabled: "Włączona", log_only: "Tylko dziennik", disabled: "Wyłączona" };
export const REGULY_POZIOMY_STANU = { enabled: "ok", log_only: "info", disabled: "neutralna" };
export const REGULY_POZIOMY_AKCJI = { block: "krytyczne", ask: "uwaga", allow: "ok", add_context: "info", run: "uwaga", notify: "neutralna", log: "neutralna" };
export const REGULY_TYPY_WZORCOW = [
  ["program", "Program"], ["program_subcommand", "Program i podpolecenie"], ["redirect_to", "Przekierowanie do"], ["target_path", "Ścieżka celu"],
  ["regex_text", "Tekst (wzorzec)"], ["mcp_url", "Adres narzędzia"], ["input_field", "Pole wejścia"],
];
export const REGULY_POLA_WARUNKOW = [
  ["tool", "Narzędzie"], ["command", "Polecenie"], ["path", "Ścieżka"], ["cwd", "Katalog roboczy"], ["account", "Konto"], ["server", "Serwer"], ["place", "Miejsce"], ["project", "Projekt"],
  ["agent", "Agent"], ["subagent_type", "Typ podagenta"], ["hour", "Godzina"], ["weekday", "Dzień tygodnia"], ["order", "Zlecenie"], ["role", "Rola"],
];
export const REGULY_OPERATORY_WARUNKOW = [
  ["equals", "równa się"], ["not_equals", "nie równa się"], ["contains", "zawiera"], ["starts_with", "zaczyna się od"], ["ends_with", "kończy się na"], ["regex", "pasuje do wyrażenia"],
  ["in_list", "jest na liście"], ["greater", "większe niż"], ["less", "mniejsze niż"],
];
export const REGULY_ZAKRESY_AGENTOW = [["all", "Wszyscy"], ["main", "Agent główny"], ["subagents", "Podagenci"]];
export const REGULY_ZAKRESY_SERWEROW = [["", "Wszystkie serwery"], ["danaco-server", "danaco-server"], ["danaco-nexus", "danaco-nexus"]];
export const REGULY_POZIOMY_POWIADOMIEN = [["info", "Informacja"], ["warning", "Ostrzeżenie"], ["critical", "Krytyczne"]];
export const REGULY_WYNIKI_PROBY = { deny: ["krytyczne", "Zablokuje"], ask: ["uwaga", "Zapyta"], allow: ["ok", "Zezwoli"], none: ["neutralna", "Bez decyzji"] };

export function regulyNowa() {
  return {
    id: "", name: "", label: "{tool}: ", event: "PreToolUse", tool: "Bash", pattern: { type: "program", values: [] }, release: [], conditions: { join: "and", rows: [] },
    scope: { servers: [], agents: "all" }, action: { type: "block", timeout_s: 5 }, state: "log_only", order: 100, criticality: "normal",
  };
}

function regulyPolaczone() {
  return !!app.sesja && app.tryb === "na-zywo" && !!app.adres;
}

/* Odczyt karty (reguły, schemat, stan wykonania); pamięć odczytów wspólna z pozostałymi edytorami konfiguracji. */
export function regulyPobierz(odswiez) {
  return pobierzZasob(REGULY_SCIEZKA, odswiez);
}

export function regulyWpis() {
  return wpisZasobu(REGULY_SCIEZKA);
}

export function regulyPobierzDziennik(regula, odswiez) {
  return pobierzZasob(REGULY_SCIEZKA + "/journal?rule=" + encodeURIComponent(regula), odswiez);
}

export function regulyWpisDziennika(regula) {
  return wpisZasobu(REGULY_SCIEZKA + "/journal?rule=" + encodeURIComponent(regula));
}

/* Hooki zainstalowane w polityce zarządzanej i miejscach wszystkich serwerów oraz ich wywołania z 24 godzin (tylko odczyt). */
export function regulyPobierzZainstalowane(odswiez) {
  return pobierzZasob(REGULY_SCIEZKA + "/zainstalowane", odswiez);
}

export function regulyWpisZainstalowanych() {
  return wpisZasobu(REGULY_SCIEZKA + "/zainstalowane");
}

/* Szablony własnych reguł: każdy zaczyna w trybie „Tylko dziennik”, więc po zapisie tylko notuje, co by zrobił. */
export const REGULY_SZABLONY = [
  { id: "git-push-force", name: "Wymuszone wysłanie zmian w git", opis: "Wymuszone wysłanie nadpisuje cudzą historię gałęzi.",
    rule: { event: "PreToolUse", tool: "Bash", label: "{tool}: wymuszone wysłanie", pattern: { type: "program_subcommand", values: ["git push --force*", "git push -f", "git push --force-with-lease*"] },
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

export function regulyPobierzZasieg(odswiez) {
  return pobierzZasob(REGULY_SCIEZKA + "/scope", odswiez);
}

export function regulyWpisZasiegu() {
  return wpisZasobu(REGULY_SCIEZKA + "/scope");
}

function regulyBlad(odpowiedz) {
  const b = bladZOdpowiedzi(odpowiedz);
  if (b.kod === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  return { ok: false, blad: b.komunikat + (b.pomoc ? " " + b.pomoc : ""), kod: b.kod || null };
}

async function regulyZadanie(sciezka, cialo, limit) {
  if (!regulyPolaczone()) return { ok: false, blad: "Brak połączenia z usługą diagnostyki.", kod: null };
  const odpowiedz = await zadanieJson(app.adres, sciezka, cialo === undefined ? { limit } : { metoda: "POST", cialo, limit });
  return odpowiedz.siec && odpowiedz.dane && odpowiedz.dane.ok === true ? { ok: true, dane: odpowiedz.dane } : regulyBlad(odpowiedz);
}

/* Sprawdzenie bez zapisu: schemat, reguły strony, program oceny reguł, różnice tekstowe, ryzyko i plik potrzeb. */
export function regulySprawdz(cialo) {
  return regulyZadanie(REGULY_SCIEZKA + "/validate", cialo, REGULY_LIMIT_SPRAWDZENIA_MS);
}

export function regulyProbaZdarzenia(cialo) {
  return regulyZadanie(REGULY_SCIEZKA + "/trial", cialo, REGULY_LIMIT_PROBY_MS);
}

export function regulyStartProby24h(cialo) {
  return regulyZadanie(REGULY_SCIEZKA + "/trial-24h", cialo, REGULY_LIMIT_PROBY_MS);
}

export function regulyOdczytajProbe24h(identyfikator) {
  return regulyZadanie(REGULY_SCIEZKA + "/trial-24h?id=" + encodeURIComponent(identyfikator), undefined, REGULY_LIMIT_PROBY_MS);
}

/* Po zapisie, wyłączniku albo wznowieniu odczyty karty są nieaktualne. */
export function regulyOdswiezPoZmianie() {
  for (const sciezka of [REGULY_SCIEZKA, REGULY_SCIEZKA + "/scope", REGULY_SCIEZKA + "/zainstalowane"]) wpisZasobu(sciezka).pobrano = 0;
  odswiezWidok();
}
