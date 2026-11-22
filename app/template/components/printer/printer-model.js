// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
/* ---------- Drukarka: dane widoków bez DOM (materiały, podajniki, warianty, pola konfiguracji, historia) ---------- */
export const PRINTER_MAX_UPLOAD_BYTES = 50 * 1024 * 1024;
export const PRINTER_MAX_COPIES = 99;
export const PRINTER_FILE_TYPES = { pdf: "application/pdf", jpg: "image/jpeg", jpeg: "image/jpeg", tif: "image/tiff", tiff: "image/tiff" };

const PRINTER_CONTROL_CHARS = /[\u0000-\u0008\u000b-\u001f\u007f]/;
const PRINTER_DEFAULT_LOW_LEVEL = 15;
const PRINTER_TRAY_LOW_PERCENT = 10;

const PRINTER_MARKER_KINDS = [
  ["toner", "Tonery"], ["drum", "Bębny"], ["developer", "Zespoły wywołujące"], ["belt", "Pas przenoszący"],
  ["fuser", "Utrwalacz"], ["cleaning", "Czyszczenie"], ["rollers", "Rolki"],
];

const PRINTER_MEDIA_NAMES = {
  iso_a3: "A3", iso_a4: "A4", iso_a5: "A5", iso_a6: "A6", iso_ra3: "RA3", iso_sra3: "SRA3", iso_b4: "B4", iso_b5: "B5",
  iso_c4: "Koperta C4", iso_c5: "Koperta C5", iso_c6: "Koperta C6", iso_dl: "Koperta DL",
  "na_number-10": "Koperta nr 10", "na_number-9": "Koperta nr 9", na_monarch: "Koperta Monarch", na_letter: "Letter", na_legal: "Legal",
};

const PRINTER_MEDIA_TYPES = {
  auto: "Automatycznie", stationery: "Zwykły", "stationery-lightweight": "Cienki", "stationery-heavyweight": "Gruby", "stationery-letterhead": "Firmowy",
  "stationery-preprinted": "Z nadrukiem", "stationery-prepunched": "Dziurkowany", "stationery-recycled": "Ekologiczny", "stationery-colored": "Kolorowy",
  envelope: "Koperta", cardstock: "Karton", labels: "Etykiety", transparency: "Folia", photographic: "Fotograficzny",
};

const PRINTER_STATES = { idle: ["Bezczynna", "ok"], processing: ["Drukuje", "info"], stopped: ["Zatrzymana", "krytyczne"] };

const PRINTER_REASONS = {
  "media-empty": "Brak papieru", "media-low": "Mało papieru", "media-jam": "Zacięcie papieru", "media-needed": "Potrzebny papier",
  "toner-low": "Mało tonera", "toner-empty": "Brak tonera", "marker-supply-low": "Mało materiałów", "marker-supply-empty": "Brak materiałów",
  "marker-waste-almost-full": "Pojemnik na odpady", "marker-waste-full": "Pełny pojemnik", "developer-low": "Zużyty zespół",
  "door-open": "Otwarte drzwiczki", "cover-open": "Otwarta pokrywa", "input-tray-missing": "Brak podajnika", "output-tray-missing": "Brak odbiornika",
  "output-area-full": "Pełny odbiornik", "output-area-almost-full": "Prawie pełny odbiornik", "paused": "Wstrzymana", "shutdown": "Wyłączona",
  "offline": "Bez połączenia", "spool-area-full": "Pełna kolejka", "stopped-partly": "Częściowo zatrzymana", "moving-to-paused": "Wstrzymywanie",
  "fuser-over-temp": "Przegrzany utrwalacz", "fuser-under-temp": "Zimny utrwalacz", "interpreter-resource-unavailable": "Błąd zlecenia",
  "connecting-to-device": "Łączenie", "timed-out": "Brak odpowiedzi", "other": "Inny problem",
};

const PRINTER_JOB_STATES = {
  pending: ["Oczekuje", "info"], "pending-held": ["Wstrzymane", "uwaga"], processing: ["Drukuje", "info"], "processing-stopped": ["Zatrzymane", "uwaga"],
  canceled: ["Anulowane", "uwaga"], aborted: ["Przerwane", "krytyczne"], completed: ["Wydrukowane", "ok"],
};
const PRINTER_JOB_STATE_NUMBERS = { 3: "pending", 4: "pending-held", 5: "processing", 6: "processing-stopped", 7: "canceled", 8: "aborted", 9: "completed" };
const PRINTER_JOB_FINAL = new Set(["canceled", "aborted", "completed"]);

function printerText(value) {
  return typeof value === "string" ? value.trim() : "";
}

function printerNumber(value) {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

export function printerList(data, key) {
  if (Array.isArray(data)) return data;
  if (data && typeof data === "object" && Array.isArray(data[key])) return data[key];
  return [];
}

/* Poziom materiału z IPP: wartości ujemne (-1, -2, -3) oznaczają poziom nieznany albo „jeszcze jest”. */
export function printerMarkerLevel(marker) {
  const level = printerNumber(marker && marker.level);
  const low = printerNumber(marker && marker.low_level);
  const threshold = low !== null && low >= 0 ? low : PRINTER_DEFAULT_LOW_LEVEL;
  if (level === null || level < 0) return { percent: null, tone: "neutralne", text: "Nieznany", threshold };
  const percent = Math.min(100, Math.round(level));
  if (percent <= 0) return { percent, tone: "krytyczne", text: "Pusty", threshold };
  if (percent < threshold) return { percent, tone: "uwaga", text: "Niski", threshold };
  return { percent, tone: "ok", text: "W normie", threshold };
}

export function printerMarkerGroups(markers) {
  const valid = printerList(markers, "markers").filter((m) => m && typeof m === "object" && printerText(m.name));
  const groups = PRINTER_MARKER_KINDS.map(([kind, label]) => ({ kind, label, markers: valid.filter((m) => m.kind === kind) }));
  const known = new Set(PRINTER_MARKER_KINDS.map(([kind]) => kind));
  groups.push({ kind: "other", label: "Pozostałe", markers: valid.filter((m) => !known.has(m.kind)) });
  return groups.filter((g) => g.markers.length);
}

/* Nazwa formatu PWG 5101.1 (np. `iso_a4_210x297mm`): nazwa zwyczajowa i wymiary. */
export function printerMediaLabel(media) {
  const name = printerText(media);
  if (!name) return "Nieznany";
  const match = /^([a-z]+_[a-z0-9-]+?)_([\d.]+)x([\d.]+)(mm|in)$/.exec(name);
  if (!match) return PRINTER_MEDIA_NAMES[name] || name;
  const base = match[1].startsWith("custom_") ? "Format własny" : (PRINTER_MEDIA_NAMES[match[1]] || match[1].replace(/^[a-z]+_/, "").toUpperCase());
  const unit = match[4] === "in" ? "″" : " mm";
  return base + " · " + match[2].replace(".", ",") + " × " + match[3].replace(".", ",") + unit;
}

export function printerMediaTypeLabel(type) {
  const name = printerText(type);
  return name ? (PRINTER_MEDIA_TYPES[name] || name) : "Nieznany";
}

export function printerTrayLevel(tray) {
  const level = printerNumber(tray && tray.level_percent);
  if (level === null || level < 0) return { percent: null, tone: "neutralne", text: "Nieznany" };
  const percent = Math.min(100, Math.round(level));
  if (percent <= 0) return { percent, tone: "krytyczne", text: "Brak papieru" };
  if (percent < PRINTER_TRAY_LOW_PERCENT) return { percent, tone: "uwaga", text: "Mało papieru" };
  return { percent, tone: "ok", text: "W normie" };
}

export function printerStateLabel(state) {
  const known = PRINTER_STATES[state];
  return known ? { text: known[0], tone: known[1] } : { text: "Nieznany", tone: "neutralna" };
}

/* Powód stanu IPP (`printer-state-reasons`): przyrostek -error, -warning, -report wyznacza wagę. */
export function printerReasonLabel(reason) {
  const raw = printerText(reason);
  const suffix = /-(error|warning|report)$/.exec(raw);
  const base = suffix ? raw.slice(0, -suffix[0].length) : raw;
  const tone = suffix ? { error: "krytyczne", warning: "uwaga", report: "info" }[suffix[1]] : "uwaga";
  return { text: PRINTER_REASONS[base] || base || "Nieznany", tone, raw };
}

export function printerActiveReasons(reasons) {
  return printerList(reasons, "state_reasons").filter((r) => typeof r === "string" && r && r !== "none").map(printerReasonLabel);
}

export function printerJobState(state) {
  const name = typeof state === "number" ? PRINTER_JOB_STATE_NUMBERS[state] : printerText(state);
  const known = PRINTER_JOB_STATES[name];
  return { name: name || "unknown", text: known ? known[0] : "Nieznany", tone: known ? known[1] : "neutralna", final: PRINTER_JOB_FINAL.has(name) };
}

/* Stan zlecenia z `GET /api/printer/jobs?id=<id>`: nazwy pól jak w kontrakcie albo jak w atrybutach IPP. */
export function printerJobInfo(data) {
  const d = data && typeof data === "object" ? data : {};
  const state = d.state !== undefined ? d.state : (d.job_state !== undefined ? d.job_state : d["job-state"]);
  const reasons = printerList(d.state_reasons !== undefined ? d.state_reasons : (d.job_state_reasons !== undefined ? d.job_state_reasons : d["job-state-reasons"]), "reasons");
  const impressions = printerNumber(d.impressions_completed !== undefined ? d.impressions_completed : d["job-impressions-completed"]);
  return Object.assign(printerJobState(state), {
    reasons: reasons.filter((r) => typeof r === "string" && r && r !== "none" && r !== "job-incoming").map(printerReasonLabel),
    impressions,
  });
}

const PRINTER_FINISHINGS = { staple: "zszywanie", punch: "dziurkowanie", fold: "składanie", "booklet-maker": "broszura", "saddle-stitch": "zszywanie grzbietowe", trim: "przycinanie" };
const PRINTER_SIDES = { "one-sided": "Jednostronnie", "two-sided-long-edge": "Dwustronnie, długa krawędź", "two-sided-short-edge": "Dwustronnie, krótka krawędź" };

/* Najważniejsze atrybuty wariantu do pokazania przy formularzu (bez surowych kolekcji wykończenia). */
export function printerPresetSummary(preset) {
  const a = preset && preset.attributes && typeof preset.attributes === "object" ? preset.attributes : {};
  const rows = [];
  if (printerText(a.media)) rows.push(["Format", printerMediaLabel(a.media)]);
  if (printerText(a["media-type"])) rows.push(["Rodzaj papieru", printerMediaTypeLabel(a["media-type"])]);
  if (printerText(a.sides)) rows.push(["Strony", PRINTER_SIDES[a.sides] || a.sides]);
  if (printerText(a["media-source"])) rows.push(["Podajnik", a["media-source"] === "auto" ? "Automatycznie" : a["media-source"].replace(/^tray-/, "Podajnik ")]);
  if (printerText(a["output-bin"])) rows.push(["Odbiornik", a["output-bin"] === "auto" ? "Automatycznie" : a["output-bin"].replace(/^mailbox-/, "Skrzynka ")]);
  const finishing = a["finishings-col"];
  const templates = printerList(Array.isArray(finishing) ? finishing : (finishing ? [finishing] : []), "items").map((f) => printerText(f && f["finishing-template"])).filter(Boolean)
    .map((name) => PRINTER_FINISHINGS[name] || name);
  if (templates.length) rows.push(["Wykończenie", templates.join(", ")]);
  rows.push(["Kolor", "Kolorowy"]);
  return rows;
}

export function printerPresetGroups(presets) {
  const groups = [];
  for (const preset of printerList(presets, "presets")) {
    if (!preset || !printerText(preset.id) || !printerText(preset.label)) continue;
    const name = printerText(preset.group) || "Pozostałe";
    let group = groups.find((g) => g.name === name);
    if (!group) {
      group = { name, presets: [] };
      groups.push(group);
    }
    group.presets.push(preset);
  }
  return groups;
}

function printerExtension(name) {
  const match = /\.([A-Za-z0-9]+)$/.exec(String(name || ""));
  return match ? match[1].toLowerCase() : "";
}

export function printerUploadError(file) {
  if (!file || typeof file !== "object") return "Wybierz plik do wydruku.";
  if (!PRINTER_FILE_TYPES[printerExtension(file.name)]) return "Dozwolone są tylko pliki PDF, JPEG i TIFF.";
  if (!(file.size > 0)) return "Plik jest pusty.";
  if (file.size > PRINTER_MAX_UPLOAD_BYTES) return "Plik jest większy niż 50 MB.";
  return null;
}

export function printerServerPathError(path) {
  const value = printerText(path);
  if (!value) return "Wybierz plik albo wpisz ścieżkę pliku na serwerze.";
  if (!value.startsWith("/") || value.length > 4096 || PRINTER_CONTROL_CHARS.test(value) || /(^|\/)\.\.(\/|$)/.test(value)) return "Ścieżka musi być pełną ścieżką pliku na serwerze.";
  if (!PRINTER_FILE_TYPES[printerExtension(value)]) return "Dozwolone są tylko pliki PDF, JPEG i TIFF.";
  return null;
}

export function printerCopies(text) {
  const value = printerText(String(text === undefined || text === null ? "" : text));
  if (!/^\d{1,3}$/.test(value)) return { value: null, error: "Liczba kopii to liczba od 1 do " + PRINTER_MAX_COPIES + "." };
  const number = Number(value);
  if (number < 1 || number > PRINTER_MAX_COPIES) return { value: null, error: "Liczba kopii to liczba od 1 do " + PRINTER_MAX_COPIES + "." };
  return { value: number, error: null };
}

/* ---------- Pola formularzy EWS ---------- */
const PRINTER_HIDDEN_FIELD_TYPES = new Set(["hidden", "password", "submit", "button", "file", "image", "reset"]);

export function printerFieldOptions(field) {
  return printerList(field && field.options, "options")
    .filter((o) => o && (typeof o.value === "string" || typeof o.value === "number"))
    .map((o) => ({ value: String(o.value), label: printerText(o.label) || String(o.value) }));
}

export function printerVisibleFields(page) {
  return printerList(page && page.fields, "fields").filter((f) => f && printerText(f.name) && !PRINTER_HIDDEN_FIELD_TYPES.has(printerText(f.type).toLowerCase()) && !/pin|password|haslo/i.test(f.name));
}

export function printerFieldType(field) {
  const type = printerText(field && field.type).toLowerCase();
  if (type === "select" || type === "select-one") return "select";
  if (["checkbox", "radio", "textarea", "number"].includes(type)) return type;
  return "text";
}

export function printerCheckboxValue(field) {
  const options = printerFieldOptions(field);
  return options.length === 1 ? options[0].value : "on";
}

export function printerFieldInitial(field) {
  const type = printerFieldType(field);
  if (type === "checkbox") {
    const value = field.value === true ? printerCheckboxValue(field) : (field.value === false || field.value === null || field.value === undefined ? "" : String(field.value));
    return value === printerCheckboxValue(field) ? value : "";
  }
  return field.value === null || field.value === undefined ? "" : String(field.value);
}

export function printerFieldError(field, value) {
  const type = printerFieldType(field);
  const text = value === null || value === undefined ? "" : String(value);
  if (type === "checkbox") return text === "" || text === printerCheckboxValue(field) ? null : "Niepoprawna wartość pola wyboru.";
  if (PRINTER_CONTROL_CHARS.test(text) || (type !== "textarea" && /[\r\n]/.test(text))) return "Pole zawiera niedozwolone znaki.";
  if (field.required === true && text.trim() === "") return "To pole jest wymagane.";
  if ((type === "select" || type === "radio") && text !== "" && !printerFieldOptions(field).some((o) => o.value === text)) return "Wybierz jedną z dostępnych opcji.";
  const maxLength = printerNumber(field.maxlength) ?? printerNumber(field.max_length);
  if (maxLength !== null && text.length > maxLength) return "Najwyżej " + maxLength + " znaków.";
  if (type === "number" && text !== "") {
    if (!/^-?\d+(?:[.,]\d+)?$/.test(text.trim())) return "Wpisz liczbę.";
    const number = Number(text.trim().replace(",", "."));
    const min = printerNumber(field.min);
    const max = printerNumber(field.max);
    if ((min !== null && number < min) || (max !== null && number > max)) return "Wpisz liczbę" + (min !== null ? " od " + min : "") + (max !== null ? " do " + max : "") + ".";
  }
  return null;
}

/* ---------- Układ formularza ustawień: sekcje, powiązanie pól „edytowalne przez użytkownika”, pola techniczne ---------- */
// Drukarka oddaje płaską listę pól w kolejności HTML. Pole „Możliwość edytowania przez użytkownika” to osobny checkbox stojący za polem,
// którego dotyczy (nazwa zwykle kończy się na „Editable”); układ łączy je z tym polem zamiast pokazywać jako osobny element.
const PRINTER_FLAG_LABEL = /edytowa\p{L}*\s+przez\s+u[żz]ytkownik|u[żz]ytkownik\p{L}*\s+(mo[żz]e|mog[ąa])\s+edytowa|user[\s-]*edit|editable\s+by\s+user/iu;
const PRINTER_FLAG_NAME = /(?:User)?Editable$|EditableBy\p{L}*$|UserEdit\p{L}*$|AllowUserEdit\p{L}*$/u;
const PRINTER_FLAG_SUFFIX = /(?:UserEditable|EditableByUser|Editable|UserEdit|AllowUserEdit|Allow)$/;
const PRINTER_TECHNICAL_NAME = /^Smtp|ContractId|SelectAll|ViewState|Csrf|Token|[a-z0-9]Guid$|[a-z0-9]Id$|^Id$/;
const PRINTER_MASTER_LABEL = /^(w[łl]ącz|wyłącz|enable|aktywuj|zezwalaj|allow)/iu;
const PRINTER_SECTION_RULES = [
  { id: "sender", title: "Nadawca", pattern: /(?:^|[^\p{L}])(?:od|from|nadawc\p{L}*|wy[śs]wietlan\p{L}*|display\s*name)(?:[^\p{L}]|$)/iu },
  { id: "message", title: "Wiadomość", pattern: /temat|subject|wiadomo[śs]|message|odbiorc|recipient|(?:^|[^\p{L}])(?:do|to|dw|cc|bcc)(?:[^\p{L}]|$)/iu },
  { id: "file", title: "Plik skanu", pattern: /plik|file|kolor|color|jako[śs][ćc]|quality|rozdziel|resolution|dpi|orientacj|skala/iu },
];

export function printerFieldLabel(field) {
  return typeof field.label === "string" && field.label.trim() ? field.label.trim() : field.name;
}

export function printerIsFlagField(field) {
  if (printerFieldType(field) !== "checkbox") return false;
  return PRINTER_FLAG_LABEL.test(printerFieldLabel(field)) || PRINTER_FLAG_NAME.test(field.name);
}

/* Pole techniczne: nazwa z urządzenia zamiast etykiety albo identyfikator (Smtp…, …ContractId); trafia do „Zaawansowane”. */
export function printerIsTechnicalField(field) {
  return printerFieldLabel(field) === field.name || PRINTER_TECHNICAL_NAME.test(field.name);
}

function printerSectionOf(field) {
  const label = printerFieldLabel(field);
  if (printerFieldType(field) === "checkbox" && PRINTER_MASTER_LABEL.test(label)) return { id: "general", title: "Ogólne" };
  const rule = PRINTER_SECTION_RULES.find((r) => r.pattern.test(label));
  return rule ? { id: rule.id, title: rule.title } : null;
}

/* Powiązanie pól „edytowalne przez użytkownika” z polem głównym: po nazwie (SubjectEditable → Subject), a gdy się nie da — z poprzednim
   polem głównym w kolejności z drukarki. Pole bez pary zostaje zwykłym wierszem. */
export function printerPairFlags(fields) {
  const main = fields.filter((f) => !printerIsFlagField(f));
  const byName = new Map(main.map((f) => [f.name, f]));
  const claimed = new Map();
  const standalone = new Set();
  let previous = null;
  for (const field of fields) {
    if (!printerIsFlagField(field)) { previous = field; continue; }
    const base = field.name.replace(PRINTER_FLAG_SUFFIX, "");
    const byBase = base && base !== field.name ? byName.get(base) : null;
    const target = byBase && !claimed.has(byBase.name) ? byBase : (previous && !claimed.has(previous.name) ? previous : null);
    if (target) claimed.set(target.name, field);
    else standalone.add(field.name);
  }
  return { claimed, standalone, flags: new Set(fields.filter((f) => printerIsFlagField(f) && !standalone.has(f.name)).map((f) => f.name)) };
}

/* Układ do narysowania: sekcje z wierszami {field, flag} i osobna lista pól technicznych. Kolejność pól z drukarki zostaje zachowana. */
export function printerFormLayout(fields) {
  const { claimed, flags } = printerPairFlags(fields);
  const sections = [];
  const technical = [];
  let current = null;
  for (const field of fields) {
    if (flags.has(field.name)) continue;
    const row = { field, flag: claimed.get(field.name) || null };
    if (printerIsTechnicalField(field) && !printerIsFlagField(field)) { technical.push(row); continue; }
    const found = printerSectionOf(field);
    if (found) current = found;
    else if (!current) current = { id: "general", title: "Ogólne" };
    let section = sections.find((s) => s.id === current.id);
    if (!section) { section = { id: current.id, title: current.title, rows: [] }; sections.push(section); }
    section.rows.push(row);
  }
  if (sections.length === 1 && sections[0].id === "general") sections[0].title = "Ustawienia";
  return { sections, technical };
}

/* Jedna linia pomocnicza pola: zakres liczby albo limit długości. */
export function printerFieldHint(field) {
  const type = printerFieldType(field);
  if (type === "number") {
    const min = printerNumber(field.min);
    const max = printerNumber(field.max);
    if (min !== null && max !== null) return "Wartość od " + min + " do " + max + ".";
    if (min !== null) return "Wartość co najmniej " + min + ".";
    if (max !== null) return "Wartość najwyżej " + max + ".";
  }
  const maxLength = printerNumber(field.maxlength) ?? printerNumber(field.max_length);
  if ((type === "text" || type === "textarea") && maxLength !== null) return "Najwyżej " + maxLength + " znaków.";
  return null;
}

/* ---------- Grupy stron, historia zmian, lista kontrolna, historia stanu ---------- */
export function printerConfigGroups(data) {
  return printerList(data, "groups").filter((g) => g && typeof g === "object").map((g, index) => ({
    id: printerText(g.id) || "grupa-" + index,
    label: printerText(g.label) || printerText(g.name) || "Grupa " + (index + 1),
    pages: printerList(g.pages, "pages").map((p) => (typeof p === "string" ? { path: p, label: p } : p)).filter((p) => p && printerText(p.path))
      .map((p) => ({ path: p.path, label: printerText(p.label) || p.path, locked: p.locked === true || p.forbidden === true || p.read_only === true })),
  })).filter((g) => g.pages.length);
}

export function printerHistoryChanges(entry) {
  const before = entry && entry.before && typeof entry.before === "object" ? entry.before : {};
  const after = entry && entry.after && typeof entry.after === "object" ? entry.after : (entry && entry.changes && typeof entry.changes === "object" ? entry.changes : {});
  return Array.from(new Set([...Object.keys(before), ...Object.keys(after)])).sort().map((name) => ({ name, before: before[name], after: after[name] }));
}

export function printerHistoryEntries(data) {
  return printerList(data, "entries").filter((e) => e && typeof e === "object" && (printerText(e.id) || printerText(e.entry_id))).map((e) => ({
    id: printerText(e.id) || printerText(e.entry_id),
    at: printerText(e.at) || printerText(e.created_at) || printerText(e.ts) || null,
    actor: printerText(e.actor) || printerText(e.user) || null,
    path: printerText(e.path) || null,
    kind: printerText(e.kind) || printerText(e.action) || "apply",
    reverted: e.reverted === true || !!printerText(e.reverted_by),
    changes: printerHistoryChanges(e),
  }));
}

export function printerChecklistItems(data) {
  return printerList(data, "steps").map((item, index) => {
    if (typeof item === "string") return { id: "krok-" + index, title: item, details: null, commands: [] };
    if (!item || typeof item !== "object") return null;
    const title = printerText(item.title) || printerText(item.label) || printerText(item.name);
    if (!title) return null;
    return {
      id: printerText(item.id) || "krok-" + index, title,
      details: printerText(item.details) || printerText(item.description) || null,
      commands: printerList(item.commands, "commands").filter((c) => typeof c === "string" && c.trim()),
    };
  }).filter(Boolean);
}

export function printerHistorySeries(data) {
  const samples = printerList(data, "samples").filter((s) => s && printerText(s.ts) && !Number.isNaN(Date.parse(s.ts))).sort((a, b) => Date.parse(a.ts) - Date.parse(b.ts));
  return {
    times: samples.map((s) => s.ts),
    levels: samples.map((s) => (s.online === false ? null : printerNumber(s.min_marker_level))),
    offline: samples.map((s) => s.online === false),
  };
}

export function printerBackupSource(source) {
  return source === "scheduled" ? "Automatyczna" : (source === "manual" ? "Ręczna" : "Nieznane");
}

/* ---------- Karty: sześć kart karty Drukarka ---------- */
// Identyfikatory kart to segmenty adresu z rejestru tras (`#/drukarka/<karta>`), więc „stan” to etykieta „Przegląd”, a „haslo” — „Bezpieczeństwo”;
// karta „Skanowanie” nie ma segmentu w rejestrze, więc idzie w adresie jako `?karta=skanowanie` (zgłoszenie do rejestru tras: segment `skanowanie`).
export const PRINTER_CARDS = [
  { id: "stan", label: "Przegląd" }, { id: "drukowanie", label: "Drukowanie" }, { id: "skanowanie", label: "Skanowanie" },
  { id: "konfiguracja", label: "Konfiguracja" }, { id: "kopie", label: "Kopie" }, { id: "haslo", label: "Bezpieczeństwo" },
];
export const PRINTER_QUERY_CARDS = ["skanowanie"];

/* Karta z trasy: segment adresu (`t.karta`) albo, dla kart bez segmentu, `?karta=` na adresie głównym. */
export function printerActiveCard(route) {
  const segment = route && typeof route.karta === "string" ? route.karta : null;
  const query = route && route.parametry && typeof route.parametry.karta === "string" ? route.parametry.karta : null;
  if ((segment === null || segment === "stan") && PRINTER_QUERY_CARDS.includes(query)) return query;
  return PRINTER_CARDS.some((c) => c.id === segment) ? segment : "stan";
}

export function printerCardLabel(id) {
  const card = PRINTER_CARDS.find((c) => c.id === id);
  return card ? card.label : "Przegląd";
}

/* ---------- Przegląd: czas pracy, liczniki, prognoza materiałów ---------- */
/* Czas pracy z sekund IPP (`printer-up-time`): „12 d 4 godz.”, „3 godz. 05 min”, „5 min”. */
export function printerUptime(seconds) {
  const total = printerNumber(seconds);
  if (total === null || total < 0) return null;
  const minutes = Math.floor(total / 60);
  const days = Math.floor(minutes / 1440);
  const hours = Math.floor((minutes % 1440) / 60);
  if (days > 0) return days + " d " + hours + " godz.";
  if (hours > 0) return hours + " godz. " + String(minutes % 60).padStart(2, "0") + " min";
  return Math.max(1, minutes) + " min";
}

/* Dane drukarki z odczytu stanu: model, nazwa, firmware i czas pracy (pole `printer` odczytu IPP) oraz liczniki (`counters`); pola, których drukarka nie podała, są puste. */
export function printerDeviceInfo(status) {
  const d = status && typeof status === "object" && status.printer && typeof status.printer === "object" ? status.printer : {};
  return { name: printerText(d.name) || null, model: printerText(d.model) || null, firmware: printerText(d.firmware) || null, uptime: printerUptime(d.uptime_s), uptimeSeconds: printerNumber(d.uptime_s) };
}

const PRINTER_COUNTERS = [
  ["pages_total", "Strony razem", "Licznik wydrukowanych stron."], ["pages_color", "Strony kolorowe", "Strony wydrukowane w kolorze (Strona wykorzystania)."],
  ["pages_mono", "Strony czarno-białe", "Strony wydrukowane w czerni (Strona wykorzystania)."], ["scans_total", "Skany", "Liczba zeskanowanych stron (Strona wykorzystania)."],
  ["copies_total", "Kopie", "Liczba wykonanych kopii (Strona wykorzystania)."],
];

/* Liczniki do pokazania: „Strony razem” zawsze (puste, gdy brak), pozostałe tylko wtedy, gdy usługa je podała. */
export function printerCounterRows(status) {
  const counters = status && typeof status === "object" && status.counters && typeof status.counters === "object" ? status.counters : {};
  return PRINTER_COUNTERS.map(([key, label, hint]) => ({ key, label, hint, value: printerNumber(counters[key]) }))
    .filter((row) => row.key === "pages_total" || row.value !== null);
}

/* Prognoza materiałów z historii doby (`min_marker_level`): spadek na dobę i dni do końca najniższego materiału. Z historii da się ocenić tylko najniższy poziom,
   więc prognoza dotyczy materiału, który jest teraz najniższy. Za mało próbek (mniej niż 6 albo krócej niż 3 godziny) albo poziom bez spadku: bez liczby dni. */
export const PRINTER_FORECAST_MIN_SAMPLES = 6;
export const PRINTER_FORECAST_MIN_HOURS = 3;

export function printerLowestMarker(markers) {
  let lowest = null;
  for (const marker of printerList(markers, "markers")) {
    const level = printerNumber(marker && marker.level);
    if (level === null || level < 0) continue;
    if (lowest === null || level < lowest.level) lowest = { name: printerText(marker.name) || "Materiał", level: Math.min(100, Math.round(level)) };
  }
  return lowest;
}

export function printerSupplyForecast(markers, history) {
  const lowest = printerLowestMarker(markers);
  if (!lowest) return { state: "unknown", lowest: null, days: null, perDay: null };
  if (lowest.level <= 0) return { state: "empty", lowest, days: 0, perDay: null };
  const series = printerHistorySeries(history);
  const points = [];
  series.times.forEach((ts, index) => { if (series.levels[index] !== null) points.push([Date.parse(ts) / 3600000, series.levels[index]]); });
  if (points.length < PRINTER_FORECAST_MIN_SAMPLES || points[points.length - 1][0] - points[0][0] < PRINTER_FORECAST_MIN_HOURS) return { state: "insufficient", lowest, days: null, perDay: null };
  const n = points.length;
  const meanX = points.reduce((sum, p) => sum + p[0], 0) / n;
  const meanY = points.reduce((sum, p) => sum + p[1], 0) / n;
  const denominator = points.reduce((sum, p) => sum + (p[0] - meanX) ** 2, 0);
  const slopePerHour = denominator > 0 ? points.reduce((sum, p) => sum + (p[0] - meanX) * (p[1] - meanY), 0) / denominator : 0;
  const perDay = -slopePerHour * 24;
  if (perDay < 0.5) return { state: "stable", lowest, days: null, perDay: 0 };
  return { state: "declining", lowest, days: lowest.level / perDay, perDay };
}

export function printerForecastText(forecast) {
  const who = forecast.lowest ? forecast.lowest.name + " (" + forecast.lowest.level + "%)" : null;
  if (forecast.state === "unknown") return { text: "Drukarka nie podała poziomów materiałów.", tone: "neutralna", hint: null };
  if (forecast.state === "empty") return { text: who + " jest pusty.", tone: "krytyczne", hint: "Wymień materiał." };
  if (forecast.state === "insufficient") return { text: "Za mało odczytów, żeby ocenić zużycie (najniższy: " + who + ").", tone: "neutralna", hint: "Prognoza pojawi się po kilku godzinach odczytów." };
  if (forecast.state === "stable") return { text: "Poziom najniższego materiału (" + who + ") prawie się nie zmienia.", tone: "ok", hint: "Szacunek z ostatniej doby." };
  const days = forecast.days < 1 ? "mniej niż doba" : "ok. " + Math.round(forecast.days) + " " + (Math.round(forecast.days) === 1 ? "doba" : "dni");
  return { text: who + " skończy się za " + days + ".", tone: forecast.days < 3 ? "krytyczne" : (forecast.days < 14 ? "uwaga" : "ok"), hint: "Szacunek z ostatniej doby (" + Math.round(forecast.perDay * 10) / 10 + " pp na dobę); nie uwzględnia nagłych zmian." };
}

/* Alarmy do pokazania: alarmy usługi i powody stanu drukarki w jednej liście, od najpoważniejszych. */
const PRINTER_TONE_ORDER = { krytyczne: 0, uwaga: 1, info: 2, neutralna: 3, ok: 4 };

export function printerAlertRows(status) {
  const alerts = printerList(status && status.alerts, "alerts").filter((a) => a && typeof a.message === "string")
    .map((a, index) => ({ id: "alarm-" + (a.id || index), tone: a.severity === "critical" ? "krytyczne" : "uwaga", label: a.severity === "critical" ? "Krytyczny" : "Ostrzeżenie", text: a.message, since: a.since || null, raw: null }));
  const reasons = printerActiveReasons(status && status.state_reasons)
    .map((r) => ({ id: "powod-" + r.raw, tone: PRINTER_TONE_ORDER[r.tone] === undefined ? "neutralna" : r.tone, label: r.text, text: r.raw, since: null, raw: r.raw }));
  return alerts.concat(reasons).sort((a, b) => (PRINTER_TONE_ORDER[a.tone] ?? 3) - (PRINTER_TONE_ORDER[b.tone] ?? 3));
}

/* Materiały: grupy posortowane tak, żeby te z problemem (krytyczne, potem uwaga) były pierwsze, potem kolejność z drukarki; nieznany poziom nie jest problemem. */
export function printerMarkerGroupsByUrgency(markers) {
  const rank = (tone) => (tone === "krytyczne" ? 0 : (tone === "uwaga" ? 1 : 2));
  return printerMarkerGroups(markers).map((g, index) => ({ group: g, index, worst: Math.min(...g.markers.map((m) => rank(printerMarkerLevel(m).tone))) }))
    .sort((a, b) => a.worst - b.worst || a.index - b.index).map((e) => e.group);
}

/* ---------- Kolejka zleceń IPP i historia wydruków ---------- */
/* `GET /api/printer/queue`: `{ jobs: [{ id, name, user, state, pages_done, pages_total, copies, created_at, finished_at }] }`; odpowiedź `unavailable` oznacza, że usługa nie ma jeszcze tego odczytu. */
export function printerQueueJobs(data) {
  if (data && typeof data === "object" && data.unavailable === true) return { unavailable: true, jobs: [] };
  const jobs = printerList(data, "jobs").filter((j) => j && typeof j === "object" && (printerNumber(j.id) !== null || printerText(j.id))).map((j) => {
    const state = printerJobState(j.state !== undefined ? j.state : j.job_state);
    return {
      id: String(j.id), number: printerNumber(j.id), name: printerText(j.name) || printerText(j.file) || "Zlecenie " + j.id, user: printerText(j.user) || printerText(j.actor) || null,
      state, active: !state.final, pagesDone: printerNumber(j.pages_done), pagesTotal: printerNumber(j.pages_total), copies: printerNumber(j.copies),
      createdAt: printerText(j.created_at) || null, finishedAt: printerText(j.finished_at) || null,
    };
  });
  return { unavailable: false, jobs };
}

export const PRINTER_JOB_GROUPS = [{ value: "active", label: "Bieżące" }, { value: "done", label: "Zakończone" }, { value: "failed", label: "Nieudane" }];

export function printerJobGroup(job) {
  if (job.active) return "active";
  return job.state.name === "completed" ? "done" : "failed";
}

export function printerJobProgress(job) {
  if (job.pagesDone === null && job.pagesTotal === null) return null;
  return job.pagesTotal !== null ? (job.pagesDone === null ? 0 : job.pagesDone) + "/" + job.pagesTotal : String(job.pagesDone);
}

/* Zlecenia, które da się anulować, spośród wybranych: tylko bieżące. */
export function printerCancellableJobs(jobs) {
  return jobs.filter((job) => job.active);
}

/* ---------- Konfiguracja: mapa pól znanych stron, indeks do szukania, oś czasu ---------- */
// Mapa pól znanych stron: układ sekcji znanej z urządzenia zamiast heurystyki po etykietach. Strony spoza mapy układa heurystyka (`printerFormLayout`).
// Na razie jedna strona potwierdzona na urządzeniu (zrzut strony): skanowanie do e-mail; kolejne dopisuje się po jednym odczycie strony na urządzeniu.
export const PRINTER_FIELD_MAP = {
  "/hp/device/BasicSend/Index": {
    sections: [
      { id: "general", title: "Ogólne", fields: ["EnableScanToEmail"] },
      { id: "sender", title: "Nadawca", fields: ["FromType", "FromAddress", "FromDisplayName"] },
      { id: "message", title: "Wiadomość", fields: ["Subject", "Message"] },
      { id: "file", title: "Plik skanu", fields: ["FileName", "FileType", "ColorMode", "Quality", "Resolution"] },
    ],
    technical: ["SmtpServerSelectAll", "SmtpServerContractId"],
  },
};

/* Układ strony: z mapy, jeśli strona jest znana i ma wszystkie pola z mapy; pola spoza mapy trafiają do „Zaawansowane”. Inaczej heurystyka. */
export function printerPageLayout(path, fields) {
  const known = PRINTER_FIELD_MAP[path];
  if (!known) return Object.assign(printerFormLayout(fields), { mapped: false });
  const { claimed, flags } = printerPairFlags(fields);
  const byName = new Map(fields.filter((f) => !flags.has(f.name)).map((f) => [f.name, f]));
  const used = new Set();
  const row = (field) => ({ field, flag: claimed.get(field.name) || null });
  const sections = known.sections.map((s) => ({ id: s.id, title: s.title, rows: s.fields.filter((n) => byName.has(n)).map((n) => { used.add(n); return row(byName.get(n)); }) })).filter((s) => s.rows.length);
  const technical = known.technical.filter((n) => byName.has(n)).map((n) => { used.add(n); return row(byName.get(n)); });
  for (const field of byName.values()) if (!used.has(field.name)) technical.push(row(field));
  if (sections.length === 1 && sections[0].id === "general") sections[0].title = "Ustawienia";
  return { sections, technical, mapped: true };
}

/* Indeks do szukania: strony z grup, a dla stron, których pola znamy (z mapy albo z odczytu w tej sesji), także etykiety i nazwy pól. `pageFields`: ścieżka → pola odczytane. */
export function printerPageIndex(groups, pageFields) {
  const index = [];
  for (const group of printerConfigGroups(groups)) {
    for (const page of group.pages) {
      const fields = pageFields && pageFields[page.path] ? pageFields[page.path] : [];
      const mapped = PRINTER_FIELD_MAP[page.path] ? PRINTER_FIELD_MAP[page.path].sections.flatMap((s) => s.fields).concat(PRINTER_FIELD_MAP[page.path].technical) : [];
      const names = Array.from(new Set(fields.map((f) => f.name).concat(mapped)));
      index.push({
        id: page.path, path: page.path, label: page.label, locked: page.locked, group: group.id, groupLabel: group.label,
        fieldLabels: fields.map((f) => printerFieldLabel(f)), fieldNames: names,
        text: [page.label, group.label, page.path].concat(fields.map((f) => printerFieldLabel(f)), names).join(" "),
      });
    }
  }
  return index;
}

/* Pola strony pasujące do szukanego tekstu (etykieta albo nazwa); gdy żadne nie pasuje, wszystkie zostają (szukanie mogło dotyczyć nazwy strony). */
export function printerFilterFields(fields, query) {
  const needle = printerText(query).toLowerCase();
  if (!needle) return { fields, filtered: false, matched: fields.length };
  const matched = fields.filter((f) => printerFieldLabel(f).toLowerCase().includes(needle) || String(f.name).toLowerCase().includes(needle));
  return matched.length ? { fields: matched, filtered: true, matched: matched.length } : { fields, filtered: false, matched: 0 };
}

/* Opis form-model dla strony EWS: sekcje z polami `form` (przełączniki, listy, liczby, tekst) i konwersje wartości w obie strony.
   Pole „Możliwość edytowania przez użytkownika” jest osobnym przełącznikiem tuż za polem, którego dotyczy. */
function printerFormValue(field) {
  const type = printerFieldType(field);
  const initial = printerFieldInitial(field);
  if (type === "checkbox") return initial !== "";
  if (type === "number") { const n = Number(initial.replace(",", ".")); return initial !== "" && Number.isFinite(n) ? n : initial; }
  return initial;
}

function printerFormFieldSpec(field, locked, technical) {
  const type = printerFieldType(field);
  const base = { id: field.name, label: printerFieldLabel(field), hint: printerFieldHint(field) || undefined, readOnly: locked || field.readonly === true || field.disabled === true, mono: technical || undefined };
  if (type === "checkbox") return Object.assign(base, { type: "switch", hint: undefined });
  if (type === "select" || type === "radio") {
    const options = printerFieldOptions(field);
    const current = printerFieldInitial(field);
    if (current !== "" && !options.some((o) => o.value === current)) options.unshift({ value: current, label: current });
    else if (current === "" && !options.some((o) => o.value === "")) options.unshift({ value: "", label: "Nie wybrano" });
    return Object.assign(base, { type: "select", options });
  }
  const maxLength = printerNumber(field.maxlength) ?? printerNumber(field.max_length);
  const common = { required: field.required === true, validate: (value) => printerFieldError(field, value === null || value === undefined ? "" : String(value)) };
  if (type === "number") return Object.assign(base, common, { type: "number", min: printerNumber(field.min) ?? undefined, max: printerNumber(field.max) ?? undefined });
  if (type === "textarea") return Object.assign(base, common, { type: "textarea", mono: true, maxLength: maxLength ?? undefined });
  return Object.assign(base, common, { type: "text", maxLength: maxLength ?? undefined });
}

export function printerFormSections(path, fields, locked) {
  const layout = printerPageLayout(path, fields);
  const specs = (row, technical) => {
    const list = [printerFormFieldSpec(row.field, locked, technical)];
    if (row.flag) list.push(Object.assign(printerFormFieldSpec(row.flag, locked, false), { label: printerFieldLabel(row.field) + ": edycja przez użytkownika", type: "switch" }));
    return list;
  };
  const sections = layout.sections.map((s) => ({ id: s.id, title: s.title, fields: s.rows.flatMap((row) => specs(row, false)) }));
  if (layout.technical.length) sections.push({ id: "advanced", title: "Zaawansowane (pola techniczne)", advanced: true, fields: layout.technical.flatMap((row) => specs(row, true)) });
  return sections;
}

export function printerFormValues(fields) {
  const values = {};
  for (const field of fields) values[field.name] = printerFormValue(field);
  return values;
}

/* Zmienione wartości formularza na zmiany akcji `printer.config.apply`: odznaczony przełącznik to `null` (backend usuwa klucz z formularza), reszta to tekst. */
export function printerFormChanges(fields, changed) {
  const byName = new Map(fields.map((f) => [f.name, f]));
  const changes = {};
  for (const name of Object.keys(changed || {})) {
    const field = byName.get(name);
    if (!field) continue;
    const value = changed[name];
    if (printerFieldType(field) === "checkbox") changes[name] = value ? printerCheckboxValue(field) : null;
    else changes[name] = value === null || value === undefined ? "" : String(value);
  }
  return changes;
}

/* Wiersz osi czasu zmian: krótki opis („3 pola”), strona i autor; szczegóły (było → będzie) w wierszu rozwijanym. */
export function printerTimelineRows(data, pageLabels) {
  return printerHistoryEntries(data).map((entry) => {
    const count = entry.changes.length;
    const names = entry.changes.map((c) => c.name);
    return Object.assign({}, entry, {
      pageLabel: (pageLabels && pageLabels.get(entry.path)) || entry.path || "—",
      summary: count + " " + (count === 1 ? "pole" : (count % 10 >= 2 && count % 10 <= 4 && !(count % 100 >= 12 && count % 100 <= 14) ? "pola" : "pól")),
      names, whenMs: entry.at ? Date.parse(entry.at) : null,
    });
  }).sort((a, b) => (b.whenMs || 0) - (a.whenMs || 0));
}

/* ---------- Kopie: harmonogram, zgodność z bieżącą konfiguracją, porównanie dwóch kopii ---------- */
export function printerBackups(data) {
  return printerList(data, "backups").filter((b) => b && typeof b.id === "string").map((b) => ({
    id: b.id, name: printerText(b.name) || b.id, createdAt: printerText(b.created_at) || null, size: printerNumber(b.size), sha256: printerText(b.sha256) || null,
    source: printerText(b.source) || "unknown", matchesCurrent: b.matches_current === true ? true : (b.matches_current === false ? false : null),
  })).sort((a, b) => (Date.parse(b.createdAt || "") || 0) - (Date.parse(a.createdAt || "") || 0));
}

/* Harmonogram: `GET /api/printer/backups/schedule` (`enabled`, `interval`, `next_at`, `last_at`); bez odczytu usługi widok pokazuje ostatnie kopie z listy. */
export function printerScheduleInfo(data, backups) {
  const available = !!data && typeof data === "object" && data.unavailable !== true;
  const lastScheduled = backups.find((b) => b.source === "scheduled") || null;
  const lastManual = backups.find((b) => b.source === "manual") || null;
  return {
    available, enabled: available && data.enabled === true ? true : (available && data.enabled === false ? false : null),
    interval: available ? printerText(data.interval) || null : null, nextAt: available ? printerText(data.next_at) || null : null, lastAt: available ? printerText(data.last_at) || null : null,
    lastScheduled, lastManual,
  };
}

export function printerBackupCompare(data) {
  if (!data || typeof data !== "object") return null;
  const side = (s) => (s && typeof s === "object" ? { id: printerText(s.id) || null, name: printerText(s.name) || printerText(s.id) || null, createdAt: printerText(s.created_at) || null } : { id: null, name: null, createdAt: null });
  const changes = printerList(data.changes, "changes").filter((c) => c && typeof c === "object").map((c) => ({
    page: printerText(c.page) || printerText(c.path) || "—", field: printerText(c.field) || printerText(c.name) || "—",
    a: c.a === null || c.a === undefined ? "puste" : String(c.a), b: c.b === null || c.b === undefined ? "puste" : String(c.b),
  }));
  return { a: side(data.a), b: side(data.b), changes, identical: data.identical === true || (!changes.length && data.identical !== false) };
}

/* ---------- Bezpieczeństwo ---------- */
export function printerLockedPages(groups) {
  return printerConfigGroups(groups).flatMap((g) => g.pages.filter((p) => p.locked).map((p) => ({ path: p.path, label: p.label, group: g.label })));
}

// Jak usługa łączy się z drukarką (tylko odczyt): protokół, adres i do czego służy; stan łączności pokazuje Przegląd.
export const PRINTER_PROTOCOLS = [
  { id: "ipp", name: "IPP", port: "631", use: "Stan, materiały, podajniki i drukowanie", path: "przez tunel do komputera biurowego" },
  { id: "ews", name: "EWS (HTTP)", port: "8080", use: "Ustawienia, kopie konfiguracji i hasło administratora", path: "przez tunel do komputera biurowego; jedna sesja naraz" },
  { id: "escl", name: "eSCL (HTTP)", port: "80", use: "Skanowanie z serwera", path: "przez tunel do komputera biurowego" },
  { id: "sftp", name: "SFTP", port: "22", use: "Zapis kopii konfiguracji na serwerze", path: "z komputera biurowego na serwer" },
];
