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

export function printerFieldErrors(fields, values) {
  const errors = {};
  for (const field of fields) {
    const error = printerFieldError(field, values[field.name]);
    if (error) errors[field.name] = error;
  }
  return errors;
}

/* Zmiany do akcji `printer.config.apply`: odznaczony checkbox to `null` (backend usuwa klucz z formularza). */
export function printerConfigChanges(fields, values) {
  const changes = {};
  for (const field of fields) {
    const before = printerFieldInitial(field);
    const after = values[field.name] === undefined ? before : String(values[field.name]);
    if (after === before) continue;
    changes[field.name] = printerFieldType(field) === "checkbox" && after === "" ? null : after;
  }
  return changes;
}

export function printerFieldDisplay(field, value) {
  const type = printerFieldType(field);
  if (value === null || value === undefined || value === "") return type === "checkbox" ? "wyłączone" : "puste";
  if (type === "checkbox") return "włączone";
  const option = printerFieldOptions(field).find((o) => o.value === String(value));
  return option ? option.label : String(value);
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

/* Licznik zmian: „1 zmiana”, „2 zmiany”, „5 zmian”; bez zmian: „Brak zmian”. */
export function printerChangesText(count) {
  if (!count) return "Brak zmian";
  const last = count % 10;
  const form = count === 1 ? "zmiana" : (last >= 2 && last <= 4 && !(count % 100 >= 12 && count % 100 <= 14) ? "zmiany" : "zmian");
  return count + " " + form;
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
