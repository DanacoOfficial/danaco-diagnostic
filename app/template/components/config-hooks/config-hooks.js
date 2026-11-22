// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { h } from "../../common/dom-tree.js";
import { ilosc, tablica } from "../../common/formatting.js";
import { serweryRaportu, zadaniePodkartyZasobow } from "../../common/config-model.js";
import { nawiguj } from "../../common/browser-history.js";
import { adresDanacoConfig, adresMiejscaConfig } from "../../common/routes.js";
import { podgladZasobu } from "../../common/config-resources-data.js";
import { kontekstZapisuZasobu } from "../../common/config-resources-actions.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import {
  HOOKS_ACTION_LEVELS, HOOKS_AGENT_SCOPES, HOOKS_CONDITION_FIELDS, HOOKS_CONDITION_OPERATORS, HOOKS_NOTIFY_LEVELS, HOOKS_PATTERN_TYPES, HOOKS_SERVER_SCOPES, HOOKS_STATE_LABELS,
  HOOKS_STATE_LEVELS, HOOKS_TEMPLATES, HOOKS_TRIAL_RESULTS, hooksEntry, hooksFetch, hooksFetchInstalled, hooksInstalledEntry, hooksFetchJournal, hooksFetchScope, hooksJournalEntry, hooksNewRule, hooksReadTrial24h, hooksRefreshAfterChange,
  hooksScopeEntry, hooksStartTrial24h, hooksTrialEvent, hooksValidate,
} from "../../common/config-hooks-data.js";
import { blok } from "../block/block.js";
import { dataTable } from "../data-table/data-table.js";
import { komunikat } from "../message/message.js";
import { listaStopniowa } from "../stepped-list/stepped-list.js";
import { potwierdzAkcje, stanOdczytu } from "../confirm-adapter/confirm-adapter.js";
import { plakietka } from "../badge/badge.js";
import { HOOK_LABELS } from "../../common/labels.js";
import { widokRoznic } from "../differences/differences.js";

/* ---------- Karta „Hooki”: reguły hooków jako dane (hook-rules.json): lista z przełącznikami, formularz, podgląd różnic, próby, dziennik i wyłącznik awaryjny ---------- */
const HOOKS_KEY_TTL_MS = 30 * 60 * 1000;
const HOOKS_POLL_MS = 1500;
const HOOKS_POLL_TRIES = 40;
const HOOKS_KICKER = "Danaco Config";
const hooksState = {
  base: null, version: 0, selected: null, rule: null, dirty: false, validation: null, preview: null, previewExpires: 0, busy: false, error: null,
  previewTab: "json", trialTab: "event", trial: { tool: "Bash", text: "", account: "", place: "", agent: "main", busy: false, result: null, error: null },
  trial24: { busy: false, result: null, error: null },
  installed: { server: null, place: "" },
};

function hooksCopy(x) {
  return JSON.parse(JSON.stringify(x));
}

function hooksSlug(text) {
  return String(text).toLowerCase().replace(/ł/g, "l").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 48);
}

/* Reguła w postaci zapisywanej: bez pustych sekcji i bez pól niezwiązanych z typem akcji. */
function hooksCleanRule(rule) {
  const r = hooksCopy(rule);
  if (!r.description) delete r.description;
  r.tool = r.tool ? r.tool : null;
  if (!r.pattern || ((!r.pattern.values || !r.pattern.values.length) && !r.pattern.regex && r.pattern.type !== "input_field")) delete r.pattern;
  else {
    if (r.pattern.type === "regex_text") delete r.pattern.values; else delete r.pattern.regex;
    if (r.pattern.type !== "input_field") delete r.pattern.field;
    if (!r.pattern.negate) delete r.pattern.negate;
  }
  if (!r.release || !r.release.length) delete r.release;
  if (!r.conditions || !r.conditions.rows || !r.conditions.rows.length) delete r.conditions;
  const scope = r.scope || {};
  for (const k of ["servers", "places", "accounts", "projects", "subagent_types"]) if (!scope[k] || !scope[k].length) delete scope[k];
  if (Object.keys(scope).length) r.scope = scope; else delete r.scope;
  const a = r.action;
  const keep = { block: [], allow: [], ask: [], add_context: ["text"], run: ["command", "args", "background", "result_as_context"], notify: ["level", "min_interval_s"], log: [], set_input: ["set"] }[a.type] || [];
  for (const k of Object.keys(a)) if (k !== "type" && k !== "timeout_s" && !keep.includes(k)) delete a[k];
  if (a.type === "set_input" && (!a.set || typeof a.set.run_in_background !== "boolean")) a.set = { run_in_background: true };
  if (a.args && !a.args.length) delete a.args;
  if (!a.background) delete a.background;
  if (!a.result_as_context) delete a.result_as_context;
  if (!r.auto_disable || !Object.keys(r.auto_disable).length) delete r.auto_disable;
  return r;
}

function hooksTouch() {
  hooksState.dirty = true;
  Object.assign(hooksState, { preview: null, validation: null, error: null });
  const znacznik = document.getElementById("config-hooks-niezapisane");
  if (znacznik) znacznik.hidden = false;
  const json = document.getElementById("config-hooks-json");
  if (json && hooksState.rule) json.textContent = JSON.stringify(hooksCleanRule(hooksState.rule), null, 2);
  for (const id of ["config-hooks-wyniki-walidacji", "config-hooks-podglad-zmiany"]) {
    const el = document.getElementById(id);
    if (el) el.hidden = true;
  }
}

function hooksRestructure() {
  hooksState.version += 1;
  hooksTouch();
  odswiezWidok();
}

function hooksSelect(rule) {
  Object.assign(hooksState, { selected: rule ? rule.id : "", rule: rule ? hooksCopy(rule) : hooksNewRule(), dirty: false, validation: null, preview: null, error: null, version: hooksState.version + 1 });
  Object.assign(hooksState.trial, { result: null, error: null });
  Object.assign(hooksState.trial24, { result: null, error: null });
  odswiezWidok();
}

function hooksFromTemplate(template) {
  const rule = Object.assign(hooksNewRule(), hooksCopy(template.rule), { id: template.id, name: template.name, description: template.opis, state: "log_only" });
  Object.assign(hooksState, { selected: "", rule, dirty: true, validation: null, preview: null, error: null, version: hooksState.version + 1 });
  Object.assign(hooksState.trial, { result: null, error: null });
  Object.assign(hooksState.trial24, { result: null, error: null });
  odswiezWidok();
}

function hooksTemplatePicker(key) {
  return h("div", { klasa: "field config-hooks-szablon", klucz: "hooks|szablon-pole|" + key }, h("select", { klucz: "hooks|szablon|" + key + "|" + hooksState.version, etykieta: "Nowa reguła z szablonu",
    opis: "Wypełnia formularz gotową regułą w trybie „Tylko dziennik”; zapis nadal wymaga podglądu i potwierdzenia.",
    onchange: (e) => { const t = HOOKS_TEMPLATES.find((x) => x.id === e.target.value); if (t) hooksFromTemplate(t); } },
  h("option", { value: "" }, "Z szablonu…"), HOOKS_TEMPLATES.map((t) => h("option", { value: t.id }, t.name))));
}

function hooksEmptyRules() {
  return h("div", { klasa: "config-hooks-pusto", klucz: "hooks|brak-regul" },
    h("p", { klasa: "config-hooks-pusto-tytul" }, "Nie ma jeszcze własnych reguł"),
    h("p", { klasa: "przyciszone" }, "Własna reguła działa od następnego zdarzenia, bez restartu sesji. Szablon zaczyna w trybie „Tylko dziennik”: zapisuje w dzienniku, co by zrobił, i niczego nie blokuje, dopóki go nie włączysz."),
    h("div", { klasa: "config-hooks-rzad" }, h("button", { type: "button", klasa: "button window-przycisk", onclick: () => hooksSelect(null), opis: "Otwiera pusty formularz nowej reguły." }, "Dodaj regułę"),
      h("button", { type: "button", klasa: "button window-przycisk button-obrys", onclick: hooksGoHistory, opis: "Historia zapisów reguł: różnice każdej zmiany i cofnięcie przez okno potwierdzenia." }, "Historia i cofanie")),
    h("ul", { klasa: "config-hooks-szablony" }, HOOKS_TEMPLATES.map((t) => h("li", { klucz: "hooks|szablon|" + t.id },
      h("button", { type: "button", klasa: "config-hooks-szablon-przycisk", "data-akcja": "hooks-szablon", "data-szablon": t.id, onclick: () => hooksFromTemplate(t), opis: "Wypełnia formularz tym szablonem w trybie „Tylko dziennik”." },
        h("span", { klasa: "config-hooks-nazwa" }, t.name), h("span", { klasa: "przyciszone" }, t.opis))))));
}

/* ---------- Zainstalowane hooki (polityka zarządzana i miejsca) oraz wywołania z 24 godzin; tylko odczyt, zmiany w edytorach polityki i miejsca ---------- */
function hooksGoPolicy() {
  zadaniePodkartyZasobow.id = "polityka";
  nawiguj(adresDanacoConfig("zasoby"));
}

/* Historia zmian reguł (różnice każdego zapisu i cofnięcie przez okno potwierdzenia) w karcie „Instrukcje i polityka” › Historia z filtrem „Reguły hooków”. */
function hooksGoHistory() {
  zadaniePodkartyZasobow.id = "historia";
  zadaniePodkartyZasobow.rodzaj = "hook-rules";
  nawiguj(adresDanacoConfig("zasoby"));
}

/* Pierwsze 8 hooków, reszta przez wspólne „Pokaż kolejne” (karta Hooki nie przekracza 3500 px). */
function hooksInstalledRows(hooks, place, server) {
  return listaStopniowa({ klucz: "hooks-zainstalowane-" + server + "-" + (place || "polityka"), elements: hooks.map((x, i) => Object.assign({}, x, { id: i + "|" + x.polecenie })), start: 8, krok: 10,
    buduj: (widoczne) => hooksInstalledTable(widoczne, place) });
}

function hooksInstalledTable(rows, place) {
  return dataTable({
    key: "hooks-zainstalowane-" + (place || "polityka"), label: "Zainstalowane hooki", emptyText: "Brak hooków w tym miejscu.", rowLabel: (x) => x.zdarzenie_opis + ": " + x.polecenie,
    rows,
    columns: [
      { id: "zdarzenie", label: "Zdarzenie", priority: 1, main: true, value: (x) => x.zdarzenie_opis, render: (x) => h("span", { title: x.zdarzenie }, x.zdarzenie_opis) },
      { id: "dopasowanie", label: "Dopasowanie", priority: 2, technical: true, value: (x) => x.matcher || "wszystko" },
      { id: "polecenie", label: "Polecenie", priority: 2, technical: true, value: (x) => x.polecenie },
      { id: "limit", label: "Limit", priority: 3, numeric: true, render: (x) => (x.limit_s == null ? "—" : x.limit_s + " s") },
      { id: "zrodlo", label: "Źródło", priority: 3, render: (x) => (x.zrodlo === "polityka" ? "Polityka serwera" : "Miejsce") },
      { id: "stan", label: "Stan", priority: 1, render: (x) => (x.pominiety === "pelny" ? plakietka("neutralna", "Pominięty", "Miejsce wyłącza ten hook przez DANACO_SKIPPED_HOOKS (hooki.json: pomijane).")
        : x.pominiety === "czesciowy" ? plakietka("info", "Częściowo", "Miejsce wyłącza część zasad tego hooka (hooki.json: pomijane).") : plakietka("ok", "Działa", null)) },
      { id: "opis", label: "Opis", priority: 4, render: (x) => h("span", { klasa: "config-hooks-opis" }, x.opis) },
    ],
  });
}

function hooksInstalledSection(server, data) {
  const s = data.serwery[server] || { polityka: [], miejsca: [] };
  const place = s.miejsca.find((m) => m.id === hooksState.installed.place) || null;
  const hooks = place ? place.hooki : s.polityka;
  const change = place
    ? h("a", { klasa: "button button-obrys button-maly", href: adresMiejscaConfig(place.id, true), opis: "Hooki miejsca (pomijane i dodatkowe) zmienia edytor miejsca; zapis idzie zwykłym podglądem i potwierdzeniem." }, "Zmień w edytorze miejsca")
    : h("button", { type: "button", klasa: "button button-obrys button-maly", onclick: hooksGoPolicy, opis: "Hooki polityki serwera, ich limity czasu i wyłączenie zmienia karta „Polityka serwera”." }, "Zmień w polityce serwera");
  return [
    h("div", { klasa: "config-hooks-rzad", klucz: "hooks|zainstalowane-pasek" },
      h("div", { klasa: "config-hooks-segment", rola: "group", "aria-label": "Serwer", klucz: "hooks|zainstalowane-serwer" }, Object.keys(data.serwery).map((x) => h("button", {
        type: "button", "aria-pressed": x === server ? "true" : "false", klucz: "hooks|zainstalowane-serwer|" + x,
        onclick: () => { hooksState.installed.server = x; hooksState.installed.place = ""; odswiezWidok(); } }, x))),
      h("div", { klasa: "field config-hooks-pole-wyboru" }, h("label", { for: "config-hooks-miejsce" }, "Miejsce"),
        h("select", { id: "config-hooks-miejsce", klucz: "hooks|zainstalowane-miejsce|" + server,
          onchange: (e) => { hooksState.installed.place = e.target.value; odswiezWidok(); } },
        h("option", { value: "", selected: place ? null : "" }, "Polityka serwera — " + ilosc(s.polityka.length, "hook", "hooki", "hooków") + ", wszystkie sesje"),
        s.miejsca.map((m) => h("option", { value: m.id, selected: place && place.id === m.id ? "" : null }, m.id + " — " + ilosc(m.hooki.length, "hook", "hooki", "hooków") + (m.z_polityki ? "" : ", bez polityki serwera"))))),
      h("span", { klasa: "config-hooks-do-prawej" }, change)),
    s.blad_polityki ? komunikat("uwaga", "Nie udało się odczytać polityki serwera " + server + ": " + s.blad_polityki, null) : null,
    place && !place.z_polityki ? komunikat("info", "To miejsce nie przejmuje hooków polityki serwera; działają w nim tylko hooki dodatkowe miejsca.", null) : null,
    hooks.length ? hooksInstalledRows(hooks, place && place.id, server) : h("p", { klasa: "przyciszone", klucz: "hooks|zainstalowane-brak" }, "Brak hooków w tym miejscu."),
  ];
}

function hooksStatsSection(server, data) {
  const st = (data.statystyki || {})[server];
  if (!st) return h("p", { klasa: "przyciszone", klucz: "hooks|wywolania-brak-serwera" }, "Serwer " + server + " nie przekazał wywołań hooków.");
  if (st.blad) return komunikat("uwaga", "Wywołania hooków z " + server + " są niedostępne: " + st.blad, null);
  const groups = tablica(st.grupy);
  return [
    h("p", { klasa: "przyciszone", klucz: "hooks|wywolania-opis" }, "Z transkryptów sesji z 24 godzin (" + st.pliki + " plików" + (st.czesciowe ? ", odczyt częściowy" : "") + "). Klient zapisuje wywołanie tylko wtedy, gdy hook coś zwrócił albo zablokował, więc liczby to dolna granica."),
    groups.length ? listaStopniowa({ klucz: "hooks-wywolania-" + server, elements: groups.map((g) => Object.assign({}, g, { id: g.program + "|" + g.zdarzenie })), start: 8, krok: 10, buduj: (widoczne) => dataTable({
      key: "hooks-wywolania-" + server, label: "Wywołania hooków z 24 godzin", rowLabel: (g) => g.program + ": " + g.zdarzenie,
      rows: widoczne,
      columns: [
        { id: "program", label: "Program", priority: 1, main: true, technical: true, value: (g) => g.program },
        { id: "zdarzenie", label: "Zdarzenie", priority: 2, render: (g) => (data.zdarzenia || {})[g.zdarzenie] || g.zdarzenie },
        { id: "wywolania", label: "Wywołania", priority: 1, numeric: true, render: (g) => String(g.wywolania) },
        { id: "blokady", label: "Blokady", priority: 2, numeric: true, render: (g) => (g.blokady ? plakietka("uwaga", String(g.blokady), "Hook zablokował narzędzie albo prompt.") : "0") },
        { id: "bledy", label: "Błędy", priority: 2, numeric: true, render: (g) => (g.bledy ? plakietka("krytyczne", String(g.bledy), "Hook zakończył się błędem (kod wyjścia inny niż 0 i 2).") : "0") },
        { id: "srednio", label: "Średnio", priority: 3, numeric: true, render: (g) => (g.czas_ms_sredni == null ? "—" : g.czas_ms_sredni + " ms") },
        { id: "najdluzej", label: "Najdłużej", priority: 3, numeric: true, render: (g) => (g.czas_ms_maks ? g.czas_ms_maks + " ms" : "—") },
      ],
    }) }) : h("p", { klasa: "przyciszone", klucz: "hooks|wywolania-puste" }, "Brak zapisanych wywołań hooków w ostatnich 24 godzinach."),
  ];
}

function hooksInstalled() {
  const entry = hooksInstalledEntry();
  hooksFetchInstalled(false);
  if (!entry.dane) {
    return blok({ klucz: "config-hooks-zainstalowane", tytul: "Zainstalowane hooki", klasaTytulu: "k-tytul-karty" },
      stanOdczytu(entry, () => hooksFetchInstalled(true), "zainstalowane hooki i wywołania z 24 godzin", "hooks-zainstalowane"));
  }
  const data = entry.dane;
  const servers = Object.keys(data.serwery);
  const server = servers.includes(hooksState.installed.server) ? hooksState.installed.server : (servers.includes(data.serwer) ? data.serwer : servers[0]);
  return [
    blok({ klucz: "config-hooks-zainstalowane", tytul: "Zainstalowane hooki", klasaTytulu: "k-tytul-karty",
      podtytul: "Hooki wbudowane w polityce zarządzanej serwera i w miejscach Code CLI: zdarzenie, dopasowanie, polecenie, limit czasu i źródło.",
    },
    hooksInstalledSection(server, data)),
    blok({ klucz: "config-hooks-wywolania", tytul: "Wywołania w 24 h · " + server, klasaTytulu: "k-tytul-karty" }, hooksStatsSection(server, data)),
  ];
}

function hooksSync(data) {
  if (hooksState.base === data.baza) return;
  const first = hooksState.base === null;
  hooksState.base = data.baza;
  hooksState.version += 1;
  if (hooksState.dirty && !first) return;
  const current = hooksState.selected ? tablica(data.dokument.rules).find((r) => r.id === hooksState.selected) : null;
  if (current) hooksState.rule = hooksCopy(current);
  else if (hooksState.selected !== "") Object.assign(hooksState, { selected: null, rule: null });
}

/* ---------- Pola formularza ---------- */
function hooksKey(name) {
  return "hooks|" + name + "|" + hooksState.version;
}

function hooksText(label, id, value, onInput, extra) {
  const o = extra || {};
  return h("div", { klasa: "field", klucz: hooksKey("pole|" + id) },
    h("label", { for: id }, label),
    h("input", { type: o.type || "text", id, klucz: hooksKey("in|" + id), wartosc: value === undefined || value === null ? "" : String(value), placeholder: o.placeholder || null, min: o.min || null, max: o.max || null,
      readonly: o.readonly ? true : null, klasa: o.mono ? "config-hooks-mono" : null, oninput: (e) => { onInput(e.target.value); if (!o.silent) hooksTouch(); } }));
}

function hooksSelectField(label, id, options, value, onChange) {
  return h("div", { klasa: "field", klucz: hooksKey("pole|" + id) },
    h("label", { for: id }, label),
    h("select", { id, klucz: hooksKey("sel|" + id), onchange: (e) => { onChange(e.target.value); hooksRestructure(); } },
      options.map(([v, t]) => h("option", { value: v, selected: v === value ? true : null, klucz: hooksKey("opt|" + id + "|" + v) }, t))));
}

function hooksSegment(label, items, value, onPick) {
  return h("div", { klasa: "config-hooks-segment", rola: "group", "aria-label": label, klucz: hooksKey("seg|" + label) },
    items.map(([v, t]) => h("button", { type: "button", "aria-pressed": v === value ? "true" : "false", klucz: hooksKey("seg|" + label + "|" + v), onclick: () => { onPick(v); hooksRestructure(); } }, t)));
}

function hooksChips(values, onRemove, name) {
  return h("div", { klasa: "config-hooks-chipy", klucz: hooksKey("chipy|" + name) }, values.map((v, i) => h("span", { klasa: "config-hooks-chip", klucz: hooksKey("chip|" + name + "|" + i) },
    v, h("button", { type: "button", klasa: "config-hooks-chip-usun", etykieta: "Usuń " + v, onclick: () => { onRemove(i); hooksRestructure(); } }, "×"))));
}

function hooksCsv(label, id, list, onChange) {
  return hooksText(label, id, tablica(list).join(", "), (v) => onChange(v.split(/[\s,]+/).filter(Boolean)), { placeholder: "po przecinku", mono: true });
}

/* ---------- Sekcje formularza ---------- */
function hooksIdentity(data) {
  const r = hooksState.rule;
  return h("fieldset", { klasa: "config-hooks-sekcja", klucz: hooksKey("sek|tozsamosc") }, h("legend", null, "Tożsamość"),
    h("div", { klasa: "config-hooks-siatka" },
      hooksText("Nazwa", "config-hooks-name", r.name, (v) => { r.name = v; if (!hooksState.selected) { r.id = hooksSlug(v); const pole = document.getElementById("config-hooks-id"); if (pole) pole.value = r.id; } }),
      hooksText("Identyfikator", "config-hooks-id", r.id, (v) => { r.id = v; }, { mono: true, readonly: !!hooksState.selected })),
    hooksText("Etykieta", "config-hooks-label", r.label, (v) => { r.label = v; }),
    h("div", { klasa: "config-hooks-chipy", "aria-label": "Zmienne etykiety", klucz: hooksKey("zmienne") }, tablica(data.zmienne).map((z) => h("button", { type: "button", klasa: "config-hooks-chip config-hooks-chip-zmienna",
      klucz: hooksKey("zmienna|" + z), opis: "Dopisuje zmienną do etykiety.", onclick: () => { r.label = (r.label || "") + "{" + z + "}"; hooksRestructure(); } }, "{" + z + "}"))),
    hooksText("Opis (powód reguły)", "config-hooks-description", r.description, (v) => { r.description = v; }));
}

function hooksCondition(data) {
  const r = hooksState.rule;
  const events = tablica(data.zdarzenia);
  const p = r.pattern || (r.pattern = { type: "program", values: [] });
  const draftId = "config-hooks-value-draft";
  const addValue = () => {
    const pole = document.getElementById(draftId);
    const v = pole ? pole.value.trim() : "";
    if (!v) return;
    p.values = tablica(p.values).concat(v);
    hooksRestructure();
  };
  return h("fieldset", { klasa: "config-hooks-sekcja", klucz: hooksKey("sek|warunek") }, h("legend", null, "Warunek"),
    h("div", { klasa: "config-hooks-siatka" },
      hooksSelectField("Zdarzenie", "config-hooks-event", events.map((e) => [e.nazwa, e.nazwa + (e.zarejestrowane ? "" : " (bez hooka)")]), r.event, (v) => {
        r.event = v;
        const dozwolone = (events.find((e) => e.nazwa === v) || { akcje: [] }).akcje;
        if (dozwolone.length && !dozwolone.includes(r.action.type)) r.action.type = dozwolone.includes("log") ? "log" : dozwolone[0];
      }),
      hooksText("Narzędzie (dokładnie albo wyrażenie)", "config-hooks-tool", r.tool, (v) => { r.tool = v; }, { mono: true, placeholder: "każde" }),
      hooksSelectField("Wzorzec", "config-hooks-pattern", HOOKS_PATTERN_TYPES, p.type, (v) => { p.type = v; })),
    p.type === "regex_text" ? hooksText("Wyrażenie regularne", "config-hooks-regex", p.regex, (v) => { p.regex = v; }, { mono: true })
      : [hooksChips(tablica(p.values), (i) => { p.values = p.values.filter((_, j) => j !== i); }, "wartosci"),
        h("div", { klasa: "config-hooks-rzad", klucz: hooksKey("nowa-wartosc") },
          h("input", { type: "text", id: draftId, klucz: hooksKey("in|" + draftId), etykieta: "Nowa wartość wzorca", klasa: "config-hooks-mono", placeholder: "wartość wzorca",
            onkeydown: (e) => { if (e.key === "Enter") { e.preventDefault(); addValue(); } } }),
          h("button", { type: "button", klasa: "button button-obrys button-maly", klucz: hooksKey("dodaj-wartosc"), onclick: addValue }, "Dodaj"))],
    p.type === "input_field" ? hooksText("Pole wejścia narzędzia", "config-hooks-field", p.field, (v) => { p.field = v; }, { mono: true }) : null,
    h("label", { klasa: "config-hooks-rzad", klucz: hooksKey("negacja") }, h("input", { type: "checkbox", checked: p.negate ? true : null, klucz: hooksKey("in|negacja"),
      onchange: (e) => { p.negate = e.target.checked; hooksTouch(); } }), "Negacja (reguła działa, gdy wzorzec nie pasuje)"));
}

function hooksReleaseValue(r, type, key) {
  const wpis = tablica(r.release).find((x) => x.type === type);
  return wpis ? (key ? wpis[key] : true) : undefined;
}

function hooksSetRelease(r, type, wpis) {
  r.release = tablica(r.release).filter((x) => x.type !== type).concat(wpis ? [wpis] : []);
}

function hooksRelease() {
  const r = hooksState.rule;
  const minutes = hooksReleaseValue(r, "time", "minutes");
  return h("fieldset", { klasa: "config-hooks-sekcja", klucz: hooksKey("sek|zwolnienie") }, h("legend", null, "Zwolnienie"),
    h("div", { klasa: "config-hooks-siatka" },
      hooksText("Polecenie zwalniające", "config-hooks-release-command", hooksReleaseValue(r, "command", "command"), (v) => hooksSetRelease(r, "command", v.trim() ? { type: "command", command: v.trim() } : null), { mono: true, placeholder: "/blokada-web-on" }),
      hooksText("Czas zwolnienia (min)", "config-hooks-release-time", minutes, (v) => hooksSetRelease(r, "time", Number(v) > 0 ? { type: "time", minutes: Number(v) } : null), { type: "number", min: "1", max: "10080", placeholder: "brak" }),
      hooksSelectField("Hasło", "config-hooks-release-password", [["nie", "Nie zwalnia"], ["tak", "Zwalnia po /haslo"]], hooksReleaseValue(r, "password") ? "tak" : "nie", (v) => hooksSetRelease(r, "password", v === "tak" ? { type: "password" } : null))));
}

function hooksConditionValue(row, text) {
  if (row.operator === "in_list") return text.split(",").map((x) => x.trim()).filter(Boolean);
  return /^-?\d+$/.test(text.trim()) && ["hour", "weekday", "order"].includes(row.field) ? Number(text) : text;
}

function hooksExtraConditions() {
  const r = hooksState.rule;
  const c = r.conditions || (r.conditions = { join: "and", rows: [] });
  const rows = tablica(c.rows);
  return h("fieldset", { klasa: "config-hooks-sekcja", klucz: hooksKey("sek|warunki") }, h("legend", null, "Warunki dodatkowe"),
    rows.map((row, i) => h("div", { klasa: "config-hooks-warunek", klucz: hooksKey("warunek|" + i) },
      hooksSelectField("Pole", "config-hooks-cond-field-" + i, HOOKS_CONDITION_FIELDS.concat(HOOKS_CONDITION_FIELDS.some(([f]) => f === row.field) ? [] : [[row.field, row.field]]), row.field, (v) => { row.field = v; }),
      hooksSelectField("Operator", "config-hooks-cond-op-" + i, HOOKS_CONDITION_OPERATORS, row.operator, (v) => { row.operator = v; }),
      hooksText("Wartość", "config-hooks-cond-value-" + i, Array.isArray(row.value) ? row.value.join(", ") : row.value, (v) => { row.value = hooksConditionValue(row, v); }),
      h("button", { type: "button", klasa: "button button-obrys button-maly", etykieta: "Usuń warunek", klucz: hooksKey("warunek-usun|" + i), onclick: () => { c.rows = rows.filter((_, j) => j !== i); hooksRestructure(); } }, "×"))),
    h("div", { klasa: "config-hooks-rzad", klucz: hooksKey("warunki-sterowanie") },
      hooksSegment("Łączenie warunków", [["and", "I"], ["or", "LUB"]], c.join || "and", (v) => { c.join = v; }),
      h("button", { type: "button", klasa: "button button-obrys button-maly", disabled: rows.length >= 12 ? true : null, klucz: hooksKey("warunek-dodaj"),
        onclick: () => { c.rows = rows.concat({ field: "agent", operator: "equals", value: "main" }); hooksRestructure(); } }, "+ Warunek")));
}

function hooksTouchedPlaces(scope) {
  const entry = hooksScopeEntry();
  if (!entry.dane) return null;
  const p = tablica(entry.dane.miejsca);
  return p.filter((m) => (!tablica(scope.servers).length || m.serwery.some((s) => scope.servers.includes(s)))
    && (!tablica(scope.places).length || scope.places.includes(m.id)) && (!tablica(scope.projects).length || scope.projects.includes(m.id.split("/")[0]))).length;
}

function hooksScope() {
  const r = hooksState.rule;
  const s = r.scope || (r.scope = { servers: [], agents: "all" });
  const touched = hooksTouchedPlaces(s);
  return h("fieldset", { klasa: "config-hooks-sekcja", klucz: hooksKey("sek|zakres") }, h("legend", null, "Zakres"),
    h("div", { klasa: "config-hooks-siatka" },
      hooksSelectField("Serwer", "config-hooks-scope-server", HOOKS_SERVER_SCOPES, tablica(s.servers).length === 1 ? s.servers[0] : "", (v) => { s.servers = v ? [v] : []; }),
      hooksSelectField("Agent", "config-hooks-scope-agents", HOOKS_AGENT_SCOPES, s.agents || "all", (v) => { s.agents = v; }),
      hooksCsv("Miejsca (projekt/miejsce)", "config-hooks-scope-places", s.places, (v) => { s.places = v; }),
      hooksCsv("Konta", "config-hooks-scope-accounts", s.accounts, (v) => { s.accounts = v; }),
      hooksCsv("Projekty", "config-hooks-scope-projects", s.projects, (v) => { s.projects = v; })),
    plakietka("info", touched === null ? "Zasięg: liczę miejsca…" : "Dotknie " + touched + " miejsc", "Liczba miejsc nowego układu objętych serwerem, miejscem i projektem wybranymi powyżej.", hooksKey("zasieg")));
}

function hooksAction(data) {
  const r = hooksState.rule;
  const a = r.action;
  const event = tablica(data.zdarzenia).find((e) => e.nazwa === r.event) || { akcje: [] };
  const labels = Object.fromEntries(tablica(data.akcje).map((x) => [x.id, x.etykieta]));
  const options = (event.akcje.length ? event.akcje : Object.keys(labels)).map((x) => [x, labels[x] || x]);
  return h("fieldset", { klasa: "config-hooks-sekcja", klucz: hooksKey("sek|akcja") }, h("legend", null, "Akcja"),
    h("div", { klasa: "config-hooks-siatka" },
      hooksSelectField("Akcja", "config-hooks-action", options, a.type, (v) => { a.type = v; }),
      hooksText("Limit czasu (s)", "config-hooks-timeout", a.timeout_s, (v) => { a.timeout_s = Number(v); }, { type: "number", min: "1", max: "60" }),
      hooksText("Kolejność", "config-hooks-order", r.order, (v) => { r.order = Number(v); }, { type: "number", min: "1", max: "999" })),
    a.type === "add_context" ? hooksText("Tekst kontekstu", "config-hooks-text", a.text, (v) => { a.text = v; }) : null,
    a.type === "set_input" ? hooksSelectField("Pole run_in_background (Bash, PowerShell)", "config-hooks-set-background",
      [["tak", "Ustaw na prawda — wykonanie w tle"], ["nie", "Ustaw na fałsz — pierwszy plan"]],
      (a.set || {}).run_in_background === false ? "nie" : "tak", (v) => { a.set = { run_in_background: v === "tak" }; }) : null,
    a.type === "run" ? h("div", { klasa: "config-hooks-siatka", klucz: hooksKey("run") },
      hooksText("Polecenie (/usr/local/sbin/…)", "config-hooks-command", a.command, (v) => { a.command = v; }, { mono: true }),
      hooksText("Argumenty", "config-hooks-args", tablica(a.args).join(" "), (v) => { a.args = v.split(/\s+/).filter(Boolean); }, { mono: true }),
      hooksSelectField("Tło", "config-hooks-background", [["nie", "Czeka na wynik"], ["tak", "W tle"]], a.background ? "tak" : "nie", (v) => { a.background = v === "tak"; }),
      hooksSelectField("Wynik jako kontekst", "config-hooks-result-context", [["nie", "Nie"], ["tak", "Tak"]], a.result_as_context ? "tak" : "nie", (v) => { a.result_as_context = v === "tak"; })) : null,
    a.type === "notify" ? h("div", { klasa: "config-hooks-siatka", klucz: hooksKey("notify") },
      hooksSelectField("Poziom", "config-hooks-level", HOOKS_NOTIFY_LEVELS, a.level || "warning", (v) => { a.level = v; }),
      hooksText("Najkrótszy odstęp (s)", "config-hooks-interval", a.min_interval_s, (v) => { a.min_interval_s = Number(v); }, { type: "number", min: "0", max: "86400" })) : null,
    hooksSegment("Stan reguły", Object.entries(HOOKS_STATE_LABELS), r.state, (v) => { r.state = v; }),
    r.action.type === "block" && r.state === "enabled" && !hooksState.selected ? komunikat("info", "Nowa reguła blokująca zaczyna najlepiej od stanu „Tylko dziennik”: zapisuje, co by zablokowała, ale niczego nie blokuje.", null) : null);
}

function hooksSafeguards() {
  const r = hooksState.rule;
  const d = r.auto_disable || (r.auto_disable = {});
  return h("fieldset", { klasa: "config-hooks-sekcja", klucz: hooksKey("sek|zabezpieczenia") }, h("legend", null, "Zabezpieczenia"),
    h("div", { klasa: "config-hooks-siatka" },
      hooksSelectField("Krytyczność", "config-hooks-criticality", [["normal", "Zwykła"], ["guard", "Straż krytyczna (wymaga hasła)"]], r.criticality || "normal", (v) => { r.criticality = v; }),
      hooksText("Autowyłączenie: błędy", "config-hooks-ad-errors", d.errors, (v) => { if (v) d.errors = Number(v); else delete d.errors; }, { type: "number", min: "1", max: "100", placeholder: "5" }),
      hooksText("Autowyłączenie: przekroczenia czasu", "config-hooks-ad-timeouts", d.timeouts, (v) => { if (v) d.timeouts = Number(v); else delete d.timeouts; }, { type: "number", min: "1", max: "100", placeholder: "3" }),
      hooksText("Okno autowyłączenia (min)", "config-hooks-ad-window", d.window_min, (v) => { if (v) d.window_min = Number(v); else delete d.window_min; }, { type: "number", min: "1", max: "1440", placeholder: "60" })));
}

/* ---------- Zapis, podgląd, zmiany szybkie ---------- */
function hooksOpenSave(data, raport, preview, keepEdits) {
  potwierdzAkcje(kontekstZapisuZasobu(raport.serwer_zapisu, preview, () => {
    Object.assign(hooksState, keepEdits ? { base: null } : { dirty: false, preview: null, validation: null, base: null });
    hooksRefreshAfterChange();
  }));
}

async function hooksPreview(data, raport, openAfter, operations) {
  const body = { baza: data.baza, operations };
  Object.assign(hooksState, { busy: true, error: null });
  odswiezWidok();
  const v = await hooksValidate(body);
  if (!v.ok) { Object.assign(hooksState, { busy: false, error: v }); odswiezWidok(); return; }
  hooksState.validation = v.dane;
  if (!v.dane.ok) { hooksState.busy = false; odswiezWidok(); return; }
  const p = await podgladZasobu({ rodzaj: "hook-rules", autor: "danaco_official", ...body });
  hooksState.busy = false;
  if (!p.ok) { hooksState.error = p; odswiezWidok(); return; }
  hooksState.preview = p.dane;
  hooksState.previewExpires = Date.now() + (p.dane.wygasa_s ? p.dane.wygasa_s * 1000 : HOOKS_KEY_TTL_MS);
  odswiezWidok();
  if (openAfter) hooksOpenSave(data, raport, p.dane);
}

async function hooksQuickChange(data, raport, operations) {
  Object.assign(hooksState, { busy: true, error: null });
  odswiezWidok();
  const p = await podgladZasobu({ rodzaj: "hook-rules", autor: "danaco_official", baza: data.baza, operations });
  hooksState.busy = false;
  if (!p.ok) { hooksState.error = p; odswiezWidok(); return; }
  odswiezWidok();
  hooksOpenSave(data, raport, p.dane, true);
}

function hooksToggle(data, raport, rule) {
  const next = rule.state === "enabled" ? "disabled" : "enabled";
  hooksQuickChange(data, raport, [{ op: "state", id: rule.id, state: next }]);
}

/* ---------- Wyłącznik awaryjny i wznowienie reguły ---------- */
function hooksOtherServers(raport) {
  return serweryRaportu(raport).filter((s) => s !== raport.serwer_zapisu);
}

function hooksKillContext(raport, server, on) {
  return {
    serwer: server, akcja: "rules-kill-switch", cel: { stan: on ? "on" : "off" }, kicker: HOOKS_KICKER, tytul: on ? "Wyłączyć wszystkie reguły hooków?" : "Wznowić reguły hooków?",
    przycisk: on ? "Wyłącz reguły" : "Wznów reguły", tytulSukcesu: on ? "Reguły wyłączone" : "Reguły wznowione", tytulBledu: "Nie wykonano zmiany", fakty: [["Serwer", server]],
    coSieStanie: [on ? "Ocena reguł z edytora zostanie wyłączona; stałe zabezpieczenia działają dalej." : "Ocena reguł z edytora znów będzie działać dla włączonych reguł."],
    ryzyko: { poziom: "srednie", powod: "Wyłącznik zmienia działanie wszystkich reguł na tym serwerze." }, cofniecie: "Tak: ten sam przycisk zmienia stan z powrotem.", ostrzezenia: [],
    poSukcesie: hooksRefreshAfterChange,
    dalej: () => hooksOtherServers(raport).map((s) => hooksKillContext(raport, s, on)),
  };
}

function hooksResumeContext(server, rule) {
  return {
    serwer: server, akcja: "rule-resume", cel: { regula: rule }, kicker: HOOKS_KICKER, tytul: "Wznowić regułę?", przycisk: "Wznów regułę", tytulSukcesu: "Reguła wznowiona", tytulBledu: "Nie wykonano zmiany",
    fakty: [["Serwer", server], ["Reguła", rule]], coSieStanie: ["Reguła wyłączona samoczynnie po błędach znów będzie oceniana, od następnego zdarzenia."],
    ryzyko: { poziom: "niskie", powod: "Wznowienie usuwa tylko znacznik samoczynnego wyłączenia." }, cofniecie: "Reguła wyłączy się sama, gdy błędy się powtórzą.", ostrzezenia: [], poSukcesie: hooksRefreshAfterChange,
  };
}

/* ---------- Próby ---------- */
function hooksTrialRule() {
  return hooksState.selected && !hooksState.dirty ? { rule_id: hooksState.selected } : { rule: hooksCleanRule(hooksState.rule) };
}

async function hooksRunTrial() {
  const t = hooksState.trial;
  const r = hooksState.rule;
  const event = { hook_event_name: r.event, agent: t.agent };
  if (t.tool) event.tool_name = t.tool;
  if (t.text) {
    if (r.event === "UserPromptSubmit") event.prompt = t.text;
    else if (/^(Write|Edit|MultiEdit|NotebookEdit)$/.test(t.tool)) event.tool_input = { file_path: t.text };
    else event.tool_input = { command: t.text };
  }
  if (t.account) event.account = t.account;
  if (t.place) event.place = t.place;
  Object.assign(t, { busy: true, error: null, result: null });
  odswiezWidok();
  const odp = await hooksTrialEvent({ ...hooksTrialRule(), event });
  Object.assign(t, { busy: false, result: odp.ok ? odp.dane : null, error: odp.ok ? null : odp });
  odswiezWidok();
}

async function hooksRunTrial24h() {
  const t = hooksState.trial24;
  Object.assign(t, { busy: true, error: null, result: null });
  odswiezWidok();
  const start = await hooksStartTrial24h(hooksTrialRule());
  if (!start.ok) { Object.assign(t, { busy: false, error: start }); odswiezWidok(); return; }
  for (let i = 0; i < HOOKS_POLL_TRIES; i += 1) {
    await new Promise((resolve) => setTimeout(resolve, HOOKS_POLL_MS));
    const odp = await hooksReadTrial24h(start.dane.id);
    if (!odp.ok) { Object.assign(t, { busy: false, error: odp }); odswiezWidok(); return; }
    if (odp.dane.done) { Object.assign(t, { busy: false, result: odp.dane }); odswiezWidok(); return; }
  }
  Object.assign(t, { busy: false, error: { blad: "Próba na transkryptach nie skończyła się w limicie czasu." } });
  odswiezWidok();
}

function hooksTrialPanel() {
  const t = hooksState.trial;
  const r = t.result;
  const field = (label, id, key, extra) => hooksText(label, id, t[key], (v) => { t[key] = v; }, { ...extra, silent: true });
  const eventTab = [
    h("div", { klasa: "config-hooks-siatka", klucz: hooksKey("proba|pola") },
      field("Narzędzie", "config-hooks-trial-tool", "tool", { mono: true }), field("Polecenie, ścieżka albo prompt", "config-hooks-trial-text", "text", { mono: true }),
      field("Konto", "config-hooks-trial-account", "account", { mono: true }), field("Miejsce", "config-hooks-trial-place", "place", { mono: true }),
      h("div", { klasa: "field", klucz: hooksKey("pole|config-hooks-trial-agent") }, h("label", { for: "config-hooks-trial-agent" }, "Agent"),
        h("select", { id: "config-hooks-trial-agent", klucz: hooksKey("sel|config-hooks-trial-agent"), onchange: (e) => { t.agent = e.target.value; } },
          [["main", "Główny"], ["subagent", "Podagent"]].map(([v, text]) => h("option", { value: v, selected: v === t.agent ? true : null, klucz: hooksKey("opt|trial-agent|" + v) }, text))))),
    h("div", { klasa: "config-hooks-rzad", klucz: hooksKey("proba|sprawdz") },
      h("button", { type: "button", klasa: "button button-maly", disabled: t.busy ? true : null, onclick: hooksRunTrial }, t.busy ? "Sprawdzam…" : "Sprawdź")),
    t.error ? komunikat("krytyczne", t.error.blad, null) : null,
    r ? h("div", { klasa: "config-hooks-wynik", klucz: hooksKey("proba|wynik") },
      plakietka(r.matches ? (HOOKS_TRIAL_RESULTS[r.decision] || HOOKS_TRIAL_RESULTS.none)[0] : "neutralna", r.matches ? (HOOKS_TRIAL_RESULTS[r.decision] || HOOKS_TRIAL_RESULTS.none)[1] : "Nie dopasuje", null),
      r.label ? h("pre", { klasa: "config-hooks-kod" }, r.label) : null,
      r.context ? h("pre", { klasa: "config-hooks-kod" }, r.context) : null,
      h("ul", { klasa: "config-hooks-powody" }, tablica(r.reasons).map((p, i) => h("li", { klucz: "powod|" + i }, (p.matched ? "Pasuje: " : "Nie pasuje: ") + p.condition + (p.detail ? " (" + p.detail + ")" : "")))),
      tablica(r.uncertain).length ? komunikat("uwaga", "Niepewne w tej próbie: " + r.uncertain.join(", ") + ".", null) : null) : null,
  ];
  return [h("div", { klasa: "config-hooks-zakladki", rola: "tablist", klucz: "hooks|proba|zakladki" },
    [["event", "Zdarzenie"], ["transcripts", "Transkrypty 24 h"]].map(([k, text]) => h("button", { type: "button", rola: "tab", "aria-selected": hooksState.trialTab === k ? "true" : "false", klucz: "hooks|proba|zakladka|" + k,
      onclick: () => { hooksState.trialTab = k; odswiezWidok(); } }, text))),
  hooksState.trialTab === "event" ? eventTab : hooksTrial24hPanel()];
}

function hooksTrial24hPanel() {
  const t = hooksState.trial24;
  const r = t.result;
  return [
    h("div", { klasa: "config-hooks-rzad", klucz: hooksKey("proba24|start") },
      h("button", { type: "button", klasa: "button button-maly", disabled: t.busy ? true : null, onclick: hooksRunTrial24h }, t.busy ? "Przeglądam transkrypty…" : "Przejrzyj 24 h"),
      r ? [plakietka("neutralna", r.files + " plików · " + r.calls + " wywołań", null), plakietka(r.hits ? "krytyczne" : "ok", r.hits + " trafień", null),
        r.uncertain ? plakietka("uwaga", r.uncertain + " niepewnych", null) : null, r.truncated ? plakietka("uwaga", "Przerwano na limicie", null) : null] : null),
    t.error ? komunikat("krytyczne", t.error.blad, null) : null,
    r && tablica(r.items).length ? dataTable({
      key: "hooks-proba24", label: "Trafienia próby na transkryptach z 24 godzin", rowLabel: (x) => (x.time || "") + " " + (x.session || ""),
      rows: r.items.map((x, i) => Object.assign({}, x, { id: String(i) })),
      columns: [
        { id: "czas", label: "Czas", priority: 1, main: true, render: (x) => x.time || "" },
        { id: "sesja", label: "Sesja", priority: 2, technical: true, value: (x) => x.session || "" },
        { id: "wywolanie", label: "Wywołanie", priority: 1, technical: true, value: (x) => x.fragment || "" },
      ],
    }) : null,
  ];
}

/* ---------- Podgląd: JSON i różnice ---------- */
function hooksDiffRows(text) {
  return String(text || "").split("\n").filter((x, i, all) => i < all.length - (all[all.length - 1] === "" ? 1 : 0)).map((x) => {
    if (x.startsWith("@@")) return { t: "@", x };
    if (x.startsWith("+++") || x.startsWith("---")) return { t: "@", x };
    if (x.startsWith("+")) return { t: "+", x: x.slice(1) };
    if (x.startsWith("-")) return { t: "-", x: x.slice(1) };
    return { t: "=", x: x.slice(1) };
  });
}

function hooksPreviewPanel() {
  const v = hooksState.validation;
  const tab = hooksState.previewTab;
  return [
    h("div", { klasa: "config-hooks-zakladki", rola: "tablist", klucz: "hooks|podglad|zakladki" },
      [["json", "JSON"], ["diff", "Różnice"]].map(([k, text]) => h("button", { type: "button", rola: "tab", "aria-selected": tab === k ? "true" : "false", klucz: "hooks|podglad|zakladka|" + k,
        onclick: () => { hooksState.previewTab = k; odswiezWidok(); } }, text))),
    tab === "json" ? h("pre", { klasa: "config-hooks-kod", id: "config-hooks-json", tabindex: "0", klucz: "hooks|json" }, JSON.stringify(hooksCleanRule(hooksState.rule), null, 2))
      : (v ? widokRoznic({ klucz: "hooks-roznice", etykieta: "Różnice w pliku hook-rules.json", wiersze: hooksDiffRows((v.diff || {})["hook-rules.json"]), pusty: "Plik reguł się nie zmieni." })
        : h("p", { klasa: "przyciszone", klucz: "hooks|brak-roznic" }, "Różnice pojawią się po kliknięciu „Podgląd”.")),
    h("div", { id: "config-hooks-wyniki-walidacji", klucz: "hooks|walidacja", hidden: v ? null : true }, v ? [
      h("div", { klasa: "config-hooks-rzad" }, plakietka(v.ok ? "ok" : "krytyczne", v.ok ? "Walidacja poprawna" : "Błędy walidacji: " + tablica(v.bledy).length, null),
        plakietka(v.ryzyko.poziom === "niskie" ? "ok" : (v.ryzyko.poziom === "srednie" ? "uwaga" : "krytyczne"), "Ryzyko " + v.ryzyko.poziom, v.ryzyko.powod),
        v.engine && !v.engine.dostepny ? plakietka("uwaga", HOOK_LABELS.evaluationUnavailable, v.engine.powod) : null, v.wymaga_hasla ? plakietka("uwaga", "Wymaga hasła", "Zmiana dotyka straży krytycznej.") : null),
      tablica(v.bledy).length ? h("ul", { klasa: "config-hooks-powody" }, v.bledy.map((b, i) => h("li", { klucz: "blad|" + i }, (b.path ? b.path + ": " : "") + b.message))) : null,
      tablica(v.ostrzezenia).length ? h("ul", { klasa: "config-hooks-powody" }, v.ostrzezenia.map((b, i) => h("li", { klucz: "ostrzezenie|" + i }, b))) : null] : null),
  ];
}

/* ---------- Lista, statystyki, dziennik ---------- */
function hooksActionBadge(rule, labels) {
  return plakietka(HOOKS_ACTION_LEVELS[rule.action.type] || "neutralna", labels[rule.action.type] || rule.action.type, null);
}

function hooksRulesList(data, raport) {
  const labels = Object.fromEntries(tablica(data.akcje).map((x) => [x.id, x.etykieta]));
  const rules = tablica(data.dokument.rules);
  const auto = data.stan.auto_disabled || {};
  const counters = data.stan.counters || {};
  return blok({ klucz: "config-hooks-lista", tytul: "Własne reguły", klasaTytulu: "k-tytul-karty",
    akcja: rules.length ? h("div", { klasa: "config-hooks-rzad" }, hooksTemplatePicker("lista"),
      h("button", { type: "button", klasa: "button window-przycisk button-maly", onclick: () => hooksSelect(null), opis: "Otwiera pusty formularz nowej reguły." }, "Nowa reguła")) : null },
  rules.length ? listaStopniowa({ klucz: "hooks-reguly", elements: rules, start: 10, krok: 10, buduj: (widoczne) => dataTable({
    key: "hooks-reguly", label: "Własne reguły hooków", rowLabel: (r) => r.name, rows: widoczne,
    columns: [
      { id: "stan", label: "Stan", priority: 1, render: (r) => {
        const logOnly = r.state === "log_only";
        return h("button", { type: "button", klasa: "config-hooks-przelacznik", rola: "switch", "aria-checked": r.state === "enabled" ? "true" : "false", "data-tryb": logOnly ? "dziennik" : null, "data-akcja": "hooks-toggle",
          etykieta: (logOnly ? "Tryb dziennika: " : (r.state === "enabled" ? "Wyłącz regułę " : "Włącz regułę ")) + r.name, disabled: hooksState.busy ? true : null, klucz: "hooks|przelacznik|" + r.id,
          onclick: () => hooksToggle(data, raport, r) });
      } },
      { id: "nazwa", label: "Nazwa", priority: 1, main: true, render: (r) => [r.name, " ", auto[r.id] ? plakietka("uwaga", "auto", "Wyłączona samoczynnie po błędach albo przekroczeniach czasu.") : null,
        auto[r.id] ? h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "hooks-resume", onclick: () => potwierdzAkcje(hooksResumeContext(raport.serwer_zapisu, r.id)) }, "Wznów") : null] },
      { id: "zdarzenie", label: "Zdarzenie", priority: 2, render: (r) => r.event },
      { id: "akcja", label: "Akcja", priority: 2, render: (r) => hooksActionBadge(r, labels) },
      { id: "trafienia", label: "24 h", priority: 3, numeric: true, render: (r) => String((counters[r.id] || {}).hits_24h || 0) },
    ],
    actions: (r) => ({ main: { label: "Edytuj", rowClick: true, onclick: () => hooksSelect(r), attrs: { "data-akcja": "hooks-select", "aria-current": hooksState.selected === r.id ? "true" : null }, opis: "Otwiera formularz tej reguły." } }),
  }) }) : hooksEmptyRules(),
  h("h3", { klasa: "k-etykieta", klucz: "hooks|stale-tytul" }, "Stałe"),
  listaStopniowa({ klucz: "hooks-stale", elements: tablica(data.stale), start: 8, krok: 10,
    buduj: (widoczne) => h("ul", { klasa: "config-hooks-stale", klucz: "hooks|stale" }, widoczne.map((s) => h("li", { klucz: "hooks|stala|" + s.id }, plakietka("neutralna", "Kod", "Zabezpieczenie w kodzie hooków; poza edytorem."), s.nazwa))) }));
}

function hooksStats(data) {
  const rules = tablica(data.dokument.rules);
  const count = (s) => rules.filter((r) => r.state === s).length;
  const hits = rules.reduce((sum, r) => sum + Number(((data.stan.counters || {})[r.id] || {}).hits_24h || 0), 0);
  const scope = hooksScopeEntry().dane;
  const items = [["Reguły", rules.length], ["Włączone", count("enabled")], ["Tylko dziennik", count("log_only")], ["Wyłączone", count("disabled")], ["Trafienia 24 h", hits]]
    .concat(scope ? Object.entries(scope.serwery || {}).map(([s, n]) => ["Miejsca " + s.replace("danaco-", ""), n]) : []);
  return h("dl", { klasa: "config-hooks-statystyki", klucz: "hooks|statystyki" }, items.map(([l, v]) => h("div", { klasa: "config-hooks-stat", klucz: "hooks|stat|" + l }, h("dt", null, l), h("dd", null, String(v)))));
}

function hooksJournal() {
  if (!hooksState.selected) return null;
  hooksFetchJournal(hooksState.selected, false);
  const entry = hooksJournalEntry(hooksState.selected);
  const items = entry.dane ? tablica(entry.dane.wpisy) : [];
  return blok({ klucz: "config-hooks-dziennik", tytul: "Dziennik prób", klasaTytulu: "k-tytul-karty", podtytul: "Ostatnie trafienia reguły zapisane przez ocenę reguł (w trybie „Tylko dziennik” jako „zablokowałaby”)." },
    entry.blad ? komunikat("uwaga", entry.blad, null) : (items.length ? listaStopniowa({ klucz: "hooks-dziennik-" + hooksState.selected, elements: items.slice(0, 50).map((x, i) => Object.assign({}, x, { id: String(i) })), start: 10, krok: 10, buduj: (widoczne) => dataTable({
      key: "hooks-dziennik-" + hooksState.selected, label: "Dziennik prób reguły", rowLabel: (x) => (x.time || "") + " " + (x.account || ""),
      rows: widoczne,
      columns: [
        { id: "czas", label: "Czas", priority: 1, main: true, render: (x) => x.time || "" },
        { id: "konto", label: "Konto", priority: 2, render: (x) => x.account || "" },
        { id: "wynik", label: "Wynik", priority: 1, render: (x) => x.result || x.decision || "" },
        { id: "szczegoly", label: "Szczegóły", priority: 3, technical: true, value: (x) => String(x.command || x.fragment || x.text || "").slice(0, 160) },
      ],
    }) }) : h("p", { klasa: "przyciszone", klucz: "hooks|dziennik-pusty" }, "Brak wpisów dla tej reguły.")));
}

function hooksBanner(data, raport) {
  const ks = data.stan.kill_switch || {};
  return ks.active ? komunikat("krytyczne", "Wyłącznik awaryjny jest aktywny od " + (ks.since || "?") + ": reguły z edytora nie działają na serwerze " + data.serwer + ". Stałe zabezpieczenia działają.",
    h("button", { type: "button", klasa: "button window-przycisk button-maly", onclick: () => potwierdzAkcje(hooksKillContext(raport, raport.serwer_zapisu || data.serwer, false)) }, "Wznów reguły")) : null;
}

function hooksForm(data, raport) {
  const rule = hooksState.rule;
  const disabled = hooksState.busy ? true : null;
  const operations = () => [{ op: "upsert", rule: hooksCleanRule(rule) }];
  const expired = hooksState.preview && Date.now() > hooksState.previewExpires;
  return [
    h("div", { klasa: "config-hooks-uklad", klucz: "hooks|uklad" },
      hooksRulesList(data, raport),
      blok({ klucz: "config-hooks-formularz", tytul: hooksState.selected ? "Reguła · " + (rule ? rule.name : "") : "Nowa reguła", klasaTytulu: "k-tytul-karty",
        akcja: rule ? plakietka(HOOKS_STATE_LEVELS[rule.state] || "neutralna", HOOKS_STATE_LABELS[rule.state] || rule.state, null) : null },
      rule ? h("form", { klasa: "config-hooks-formularz", novalidate: "", autocomplete: "off", onsubmit: (e) => e.preventDefault(), klucz: hooksKey("formularz") },
        hooksIdentity(data), hooksCondition(data), hooksRelease(), hooksExtraConditions(), hooksScope(), hooksAction(data), hooksSafeguards())
        : h("p", { klasa: "przyciszone", klucz: "hooks|wybierz" }, "Wybierz regułę z listy, dodaj nową albo zacznij od szablonu."))),
    rule ? h("div", { klasa: "config-hooks-dwa", klucz: "hooks|dwa" },
      blok({ klucz: "config-hooks-podglad", tytul: "Podgląd", klasaTytulu: "k-tytul-karty" }, hooksPreviewPanel()),
      blok({ klucz: "config-hooks-proba", tytul: "Próba", klasaTytulu: "k-tytul-karty" }, hooksTrialPanel())) : null,
    rule ? hooksJournal() : null,
    hooksState.error ? komunikat("krytyczne", hooksState.error.blad, null) : null,
    expired ? komunikat("uwaga", "Podgląd wygasł po 30 minutach. Przygotuj go jeszcze raz.", null) : null,
    rule ? h("div", { klasa: "config-hooks-pasek", rola: "region", "aria-label": "Zapis reguły", klucz: "hooks|pasek" },
      h("span", { klasa: "config-hooks-niezapisane", id: "config-hooks-niezapisane", hidden: hooksState.dirty ? null : true }, "Niezapisane zmiany"),
      h("div", { klasa: "config-hooks-rzad config-hooks-do-prawej" },
        hooksState.selected ? h("button", { type: "button", klasa: "button button-obrys", disabled, onclick: () => hooksQuickChange(data, raport, [{ op: "delete", id: hooksState.selected }]) }, "Usuń…") : null,
        h("button", { type: "button", klasa: "button button-obrys", disabled, onclick: () => hooksPreview(data, raport, false, operations()) }, hooksState.busy ? "Sprawdzam…" : "Podgląd"),
        h("button", { type: "button", klasa: "button", disabled,
          onclick: () => (hooksState.preview && !expired ? hooksOpenSave(data, raport, hooksState.preview) : hooksPreview(data, raport, true, operations())) }, "Zapisz…"))) : null,
  ];
}

export function hooksContent(raport) {
  const entry = hooksEntry();
  hooksFetch(false);
  hooksFetchScope(false);
  if (!entry.dane) return [hooksInstalled(), stanOdczytu(entry, () => hooksFetch(true), "reguły hooków", "hooks")];
  const data = entry.dane;
  hooksSync(data);
  return [h("div", { klasa: "config-hooks", klucz: "hooks|korzen" },
    hooksInstalled(),
    komunikat("info", "Własne reguły to dane w pliku hook-rules.json: ocena reguł czyta je przy każdym zdarzeniu, więc zapisana zmiana działa od następnego zdarzenia bez restartu sesji. Stałe zabezpieczenia w kodzie hooków zostają poza edytorem.", null),
    hooksBanner(data, raport),
    hooksStats(data),
    h("div", { klasa: "config-hooks-rzad", klucz: "hooks|narzedzia" },
      !data.engine.dostepny ? plakietka("uwaga", HOOK_LABELS.evaluationUnavailable, data.engine.powod) : null,
      tablica(data.potrzeby && Object.keys(data.potrzeby.events || {})).length ? plakietka("uwaga", "Brakuje rejestracji hooka dla: " + Object.keys(data.potrzeby.events).join(", "), "Plik potrzeb prosi o rejestrację zdarzeń, których nie obsługuje zarejestrowany hook.") : null,
      h("button", { type: "button", klasa: "button window-przycisk button-obrys button-maly config-hooks-do-prawej", onclick: () => potwierdzAkcje(hooksKillContext(raport, raport.serwer_zapisu || data.serwer, true)),
        opis: "Wyłącza wszystkie reguły z edytora na wskazanym serwerze; stałe zabezpieczenia działają dalej." }, "Wyłącz wszystkie")),
    hooksForm(data, raport))];
}
