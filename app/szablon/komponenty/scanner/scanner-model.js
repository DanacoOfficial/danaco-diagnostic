/* ---------- Skaner: dane widoków bez DOM i bez importów (testy w node: testy/modele_js/scanner-model.test.mjs) ----------
   Możliwości skanera (`GET /api/printer/scan/capabilities`), formularz skanu z walidacją według możliwości, lista skanów z filtrami i sortowaniem,
   magazyn skanów i kroki postępu zadania. Pakiet na żądanie „scanner”: moduły są sklejane w jeden skrypt, więc każda nazwa najwyższego poziomu ma przedrostek „scanner”. */
export const SCANNER_SOURCES = [{ id: "platen", label: "Szyba" }, { id: "adf", label: "Podajnik dokumentów" }];
export const SCANNER_COLORS = [{ id: "RGB24", label: "Kolor" }, { id: "Grayscale8", label: "Odcienie szarości" }, { id: "BlackAndWhite1", label: "Czarno-biały" }];
export const SCANNER_FORMATS = [{ id: "application/pdf", label: "PDF", ext: "pdf" }, { id: "image/jpeg", label: "JPEG", ext: "jpg" }];
export const SCANNER_EXTENSIONS = { pdf: "PDF", jpg: "JPEG", tiff: "TIFF" };
export const SCANNER_DPI_STEPS = [75, 100, 150, 200, 300, 400, 600, 1200];
export const SCANNER_DEFAULT_FORM = { source: "platen", color_mode: "RGB24", resolution_dpi: 300, document_format: "application/pdf", duplex: false };
export const SCANNER_PERIODS = [{ id: "wszystkie", label: "Cały czas" }, { id: "dzis", label: "Dziś" }, { id: "7", label: "7 dni" }, { id: "30", label: "30 dni" }];
export const SCANNER_SORTS = [{ id: "created", label: "Data" }, { id: "name", label: "Nazwa" }, { id: "size", label: "Rozmiar" }, { id: "pages", label: "Strony" }];
export const SCANNER_STORAGE_WARNING_PERCENT = 70;
export const SCANNER_STORAGE_CRITICAL_PERCENT = 90;
export const SCANNER_PAGE_SIZE = 25;
export const SCANNER_MAX_PREVIEW_PAGES = 100000;

const SCANNER_DAY_MS = 86400000;
const SCANNER_DAY = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Warsaw", year: "numeric", month: "2-digit", day: "2-digit" });

function scannerList(value) {
  return Array.isArray(value) ? value : [];
}

function scannerLabel(list, id, fallback) {
  const found = list.find((x) => x.id === id);
  return found ? found.label : (fallback === undefined ? String(id) : fallback);
}

export function scannerSourceLabel(id) {
  return scannerLabel(SCANNER_SOURCES, id);
}

export function scannerColorLabel(id) {
  return scannerLabel(SCANNER_COLORS, id);
}

export function scannerFormatLabel(id) {
  return scannerLabel(SCANNER_FORMATS, id);
}

/* ---------- Możliwości skanera ---------- */
export function scannerCapabilities(raw) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  const inputs = raw.inputs && typeof raw.inputs === "object" && !Array.isArray(raw.inputs) ? raw.inputs : {};
  return {
    model: typeof raw.model === "string" ? raw.model : null, version: typeof raw.version === "string" ? raw.version : null,
    sources: scannerList(raw.sources).filter((s) => SCANNER_SOURCES.some((x) => x.id === s)), duplex: raw.duplex === true,
    feederCapacity: Number.isInteger(raw.feeder_capacity) ? raw.feeder_capacity : null,
    colorModes: scannerList(raw.color_modes), documentFormats: scannerList(raw.document_formats), resolutions: scannerList(raw.resolutions_dpi).filter(Number.isInteger),
    maxArea: raw.max_area && Number.isFinite(raw.max_area.width) && Number.isFinite(raw.max_area.height) ? raw.max_area : null, inputs,
  };
}

/* Wejście skanera dla źródła i dwustronności: szyba, podajnik jednostronny albo dwustronny (gdy skaner nie opisał dwustronnego — jednostronny). */
export function scannerInputKey(source, duplex) {
  if (source !== "adf") return "platen";
  return duplex ? "adf_duplex" : "adf";
}

function scannerInput(caps, source, duplex) {
  const key = scannerInputKey(source, duplex);
  return caps.inputs[key] || caps.inputs[source === "adf" ? "adf" : "platen"] || null;
}

function scannerResolutions(input, caps) {
  if (input && Array.isArray(input.resolutions_dpi) && input.resolutions_dpi.length) return input.resolutions_dpi.filter(Number.isInteger).slice().sort((a, b) => a - b);
  const range = input && input.resolution_range;
  if (range && Number.isFinite(range.min) && Number.isFinite(range.max)) return SCANNER_DPI_STEPS.filter((d) => d >= range.min && d <= range.max);
  return caps.resolutions.length ? caps.resolutions.slice().sort((a, b) => a - b) : [200, 300];
}

/* Dozwolone wartości pól formularza dla bieżącego źródła i dwustronności. */
export function scannerChoices(caps, form) {
  const input = scannerInput(caps, form.source, form.duplex === true);
  const colorModes = input && scannerList(input.color_modes).length ? input.color_modes : caps.colorModes;
  const documentFormats = input && scannerList(input.document_formats).length ? input.document_formats : caps.documentFormats;
  return {
    sources: SCANNER_SOURCES.filter((s) => caps.sources.includes(s.id)),
    colors: SCANNER_COLORS.filter((c) => !colorModes.length || colorModes.includes(c.id)),
    formats: SCANNER_FORMATS.filter((f) => !documentFormats.length || documentFormats.includes(f.id)),
    resolutions: scannerResolutions(input, caps),
    duplexAvailable: form.source === "adf" && caps.duplex,
  };
}

export function scannerDefaultForm(caps) {
  return scannerSettleForm(Object.assign({}, SCANNER_DEFAULT_FORM), caps);
}

function scannerNearest(list, value) {
  return list.reduce((best, x) => (best === null || Math.abs(x - value) < Math.abs(best - value) ? x : best), null);
}

/* Po zmianie jednego pola zostawia inne wartości, jeśli są dozwolone, a niedozwolone zastępuje najbliższą dozwoloną (źródło → pierwsze dostępne, kolor → Kolor albo pierwszy,
   rozdzielczość → najbliższa, format → PDF albo pierwszy); dwustronność znika, gdy źródło jej nie ma. */
export function scannerSettleForm(form, caps) {
  const next = Object.assign({}, SCANNER_DEFAULT_FORM, form);
  if (!caps.sources.includes(next.source)) next.source = caps.sources[0] || "platen";
  if (!(next.source === "adf" && caps.duplex)) next.duplex = false;
  const choices = scannerChoices(caps, next);
  if (!choices.colors.some((c) => c.id === next.color_mode)) next.color_mode = (choices.colors.find((c) => c.id === "RGB24") || choices.colors[0] || SCANNER_COLORS[0]).id;
  if (!choices.resolutions.includes(next.resolution_dpi)) next.resolution_dpi = scannerNearest(choices.resolutions, Number.isFinite(next.resolution_dpi) ? next.resolution_dpi : 300);
  if (!choices.formats.some((f) => f.id === next.document_format)) next.document_format = (choices.formats.find((f) => f.id === "application/pdf") || choices.formats[0] || SCANNER_FORMATS[0]).id;
  return next;
}

/* Błędy pól według możliwości skanera (puste = formularz poprawny); te same reguły sprawdza usługa przed skanowaniem. */
export function scannerFormErrors(form, caps) {
  const errors = {};
  if (!caps.sources.includes(form.source)) errors.source = "Skaner nie ma takiego źródła dokumentów.";
  if (form.duplex === true && form.source !== "adf") errors.duplex = "Skanowanie dwustronne jest możliwe tylko z podajnika dokumentów.";
  else if (form.duplex === true && !caps.duplex) errors.duplex = "Ten skaner nie skanuje dwustronnie.";
  const choices = scannerChoices(caps, form);
  if (!choices.colors.some((c) => c.id === form.color_mode)) errors.color_mode = "Skaner nie obsługuje tego trybu koloru dla wybranego źródła.";
  if (!Number.isInteger(form.resolution_dpi) || !choices.resolutions.includes(form.resolution_dpi)) {
    errors.resolution_dpi = "Dostępne rozdzielczości: " + choices.resolutions.join(", ") + " dpi.";
  }
  if (!choices.formats.some((f) => f.id === form.document_format)) errors.document_format = "Skaner nie zapisuje tego formatu dla wybranego źródła.";
  else if (form.document_format === "image/jpeg" && form.color_mode === "BlackAndWhite1") {
    errors.document_format = "JPEG nie obsługuje trybu czarno-białego. Wybierz PDF albo odcienie szarości.";
  }
  return errors;
}

export function scannerTarget(form) {
  return { color_mode: form.color_mode, resolution_dpi: form.resolution_dpi, document_format: form.document_format, source: form.source, duplex: form.duplex === true };
}

/* Rozmiar obszaru z jednostek 1/300 cala na milimetry. */
export function scannerAreaMillimetres(area) {
  return area ? Math.round((area.width / 300) * 25.4) + " × " + Math.round((area.height / 300) * 25.4) + " mm" : null;
}

function scannerRange(list) {
  if (!list.length) return null;
  return list.length > 3 ? list[0] + "–" + list[list.length - 1] + " dpi (" + list.length + " wartości)" : list.join(", ") + " dpi";
}

/* Wiersze „Możliwości skanera”: [etykieta, wartość]; pola, których skaner nie podał, są pomijane. */
export function scannerCapabilityRows(caps) {
  if (!caps) return [];
  const platen = caps.inputs.platen || null;
  const rows = [
    ["Model", caps.model], ["Wersja eSCL", caps.version],
    ["Źródła", caps.sources.map(scannerSourceLabel).join(", ") || null],
    ["Dwustronnie", caps.sources.includes("adf") ? (caps.duplex ? "tak, z podajnika" : "nie") : null],
    ["Pojemność podajnika", caps.feederCapacity ? caps.feederCapacity + " kartek" : null],
    ["Tryby koloru", SCANNER_COLORS.filter((c) => caps.colorModes.includes(c.id)).map((c) => c.label).join(", ") || null],
    ["Formaty", SCANNER_FORMATS.filter((f) => caps.documentFormats.includes(f.id)).map((f) => f.label).join(", ") || null],
    ["Rozdzielczości", scannerRange(scannerResolutions(platen, caps))],
    ["Największy obszar", scannerAreaMillimetres(caps.maxArea)],
  ];
  return rows.filter((r) => r[1] !== null && r[1] !== undefined && r[1] !== "");
}

/* Stan skanera z `GET /api/printer/scan/status`: etykieta, ton plakietki i opis podajnika. */
export function scannerStatusView(scanner) {
  if (!scanner || typeof scanner !== "object") return { label: "Nieznany", tone: "neutralna", adf: null };
  const tones = { Idle: "ok", Processing: "info", Testing: "info", Stopped: "uwaga", Down: "krytyczne" };
  const adfTones = { ScannerAdfJam: "krytyczne", ScannerAdfDoorOpen: "uwaga", ScannerAdfHatchOpen: "uwaga", ScannerAdfMultipickDetected: "uwaga" };
  return {
    label: typeof scanner.state_label === "string" && scanner.state_label ? scanner.state_label : (scanner.state || "Nieznany"), tone: tones[scanner.state] || "neutralna",
    adf: typeof scanner.adf_label === "string" && scanner.adf_label ? { label: scanner.adf_label, tone: adfTones[scanner.adf_state] || "neutralna" } : null,
  };
}

/* ---------- Lista skanów ---------- */
export function scannerExtension(scan) {
  const match = /\.([a-z]+)$/.exec(scan && typeof scan.name === "string" ? scan.name : "");
  return match ? match[1] : "";
}

export function scannerScans(raw) {
  return scannerList(raw).filter((s) => s && typeof s === "object" && typeof s.name === "string").map((s) => ({
    name: s.name, createdAt: typeof s.created_at === "string" ? s.created_at : null, expiresAt: typeof s.expires_at === "string" ? s.expires_at : null,
    size: Number.isFinite(s.size) ? s.size : null, pages: Number.isInteger(s.pages) ? s.pages : null, format: typeof s.format === "string" ? s.format : null,
    source: typeof s.source === "string" ? s.source : null, color: typeof s.color_mode === "string" ? s.color_mode : null, dpi: Number.isFinite(s.resolution_dpi) ? s.resolution_dpi : null,
    duplex: s.duplex === true, job: typeof s.job === "string" ? s.job : null, number: Number.isInteger(s.number) ? s.number : null, documents: Number.isInteger(s.documents) ? s.documents : null,
    actor: typeof s.actor === "string" ? s.actor : null, sha256: typeof s.sha256 === "string" ? s.sha256 : null,
  }));
}

export function scannerDefaultFilters() {
  return { format: "wszystkie", source: "wszystkie", period: "wszystkie" };
}

function scannerDayOf(ms) {
  return SCANNER_DAY.format(ms);
}

/* Filtry: tekst (nazwa, data, format, źródło, kolor, autor), rozszerzenie, źródło i okres (dziś — dzień kalendarzowy w Warszawie; 7 i 30 dni — od teraz). */
export function scannerFilterScans(scans, query, filters, now) {
  const text = String(query || "").trim().toLowerCase();
  const f = Object.assign(scannerDefaultFilters(), filters || {});
  return scans.filter((scan) => {
    if (f.format !== "wszystkie" && scannerExtension(scan) !== f.format) return false;
    if (f.source !== "wszystkie" && scan.source !== f.source) return false;
    if (f.period !== "wszystkie") {
      const created = scan.createdAt ? Date.parse(scan.createdAt) : NaN;
      if (!Number.isFinite(created)) return false;
      if (f.period === "dzis" ? scannerDayOf(created) !== scannerDayOf(now) : now - created > Number(f.period) * SCANNER_DAY_MS) return false;
    }
    if (!text) return true;
    const haystack = [scan.name, scan.createdAt, SCANNER_EXTENSIONS[scannerExtension(scan)], scan.source ? scannerSourceLabel(scan.source) : "", scan.color ? scannerColorLabel(scan.color) : "", scan.actor]
      .filter(Boolean).join(" ").toLowerCase();
    return haystack.includes(text);
  });
}

/* Liczniki do list rozwijanych filtrów (po pozostałych filtrach nie liczymy: lista pokazuje, ile jest w całości). */
export function scannerFilterOptions(scans) {
  const count = (pick) => scans.reduce((acc, s) => { const key = pick(s); if (key) acc[key] = (acc[key] || 0) + 1; return acc; }, {});
  const formats = count(scannerExtension);
  const sources = count((s) => s.source);
  return {
    formats: [{ id: "wszystkie", label: "Wszystkie", count: scans.length }].concat(Object.keys(SCANNER_EXTENSIONS).filter((e) => formats[e]).map((e) => ({ id: e, label: SCANNER_EXTENSIONS[e], count: formats[e] }))),
    sources: [{ id: "wszystkie", label: "Wszystkie", count: scans.length }].concat(SCANNER_SOURCES.filter((s) => sources[s.id]).map((s) => ({ id: s.id, label: s.label, count: sources[s.id] }))),
  };
}

export function scannerSortScans(scans, sort) {
  const key = sort && SCANNER_SORTS.some((s) => s.id === sort.key) ? sort.key : "created";
  const direction = sort && sort.direction === "asc" ? 1 : -1;
  const value = (s) => (key === "name" ? s.name : (key === "size" ? s.size : (key === "pages" ? s.pages : (s.createdAt || ""))));
  return scans.slice().sort((a, b) => {
    const x = value(a);
    const y = value(b);
    // Brak wartości (nieznana liczba stron) zawsze na końcu, niezależnie od kierunku.
    if ((x === null || x === undefined) !== (y === null || y === undefined)) return x === null || x === undefined ? 1 : -1;
    const order = x < y ? -1 : (x > y ? 1 : 0);
    return (order || (a.name < b.name ? -1 : (a.name > b.name ? 1 : 0))) * direction;
  });
}

/* Kierunek po kliknięciu nagłówka: ta sama kolumna odwraca kierunek, nowa zaczyna od malejącego (data, rozmiar, strony) albo rosnącego (nazwa). */
export function scannerNextSort(current, key) {
  if (current && current.key === key) return { key, direction: current.direction === "asc" ? "desc" : "asc" };
  return { key, direction: key === "name" ? "asc" : "desc" };
}

/* Podgląd: obraz (JPEG), strona PDF albo brak (np. TIFF). */
export function scannerPreviewKind(scan) {
  if (!scan) return "brak";
  const extension = scannerExtension(scan);
  return extension === "jpg" ? "obraz" : (extension === "pdf" ? "pdf" : "brak");
}

export function scannerClampPage(page, pages) {
  const last = Number.isInteger(pages) && pages > 0 ? Math.min(pages, SCANNER_MAX_PREVIEW_PAGES) : 1;
  return Math.max(1, Math.min(last, Number.isInteger(page) ? page : 1));
}

/* Numer strony z adresu (`?panel=<nazwa>`): panel zna tylko nazwę pliku; poprawna nazwa wygląda jak plik skanu. */
export function scannerValidName(name) {
  return typeof name === "string" && /^scan-\d{8}-\d{6}-\d{2,3}\.(pdf|jpg|tiff)$/.test(name);
}

/* ---------- Magazyn skanów ---------- */
export function scannerStorageView(usage) {
  if (!usage || typeof usage !== "object") return null;
  const bytes = Number.isFinite(usage.bytes) ? usage.bytes : 0;
  const quota = Number.isFinite(usage.quota_bytes) && usage.quota_bytes > 0 ? usage.quota_bytes : null;
  const percent = quota ? Math.min(100, Math.round((bytes / quota) * 1000) / 10) : null;
  const tone = percent === null ? "neutralna" : (percent >= SCANNER_STORAGE_CRITICAL_PERCENT ? "krytyczne" : (percent >= SCANNER_STORAGE_WARNING_PERCENT ? "uwaga" : "ok"));
  return {
    count: Number.isInteger(usage.count) ? usage.count : 0, bytes, quota, percent, tone,
    retentionDays: Number.isInteger(usage.retention_days) ? usage.retention_days : null, oldestAt: typeof usage.oldest_at === "string" ? usage.oldest_at : null,
    diskFree: Number.isFinite(usage.disk_free_bytes) ? usage.disk_free_bytes : null, dir: typeof usage.dir === "string" ? usage.dir : null,
  };
}

export function scannerTrashView(trash) {
  if (!trash || typeof trash !== "object") return { known: false, available: false, reason: null };
  return { known: true, available: trash.available === true, reason: typeof trash.reason === "string" ? trash.reason : null };
}

/* ---------- Postęp zadania ---------- */
export const SCANNER_PHASES = [
  { id: "preparing", label: "Przygotowanie" },
  { id: "accepting", label: "Przyjęcie zadania" },
  { id: "downloading", label: "Pobieranie stron" },
  { id: "finishing", label: "Zapis skanów" },
];

/* Kroki zadania skanowania: `progress` to odpowiedź usługi (faza, czasy, limity) albo null, `task` — ostatnie zadanie w tle, `lastPhase` — ostatnia faza widziana
   przez stronę (po błędzie wskazuje krok, na którym zadanie stanęło), `extraSeconds` — sekundy od ostatniego odczytu postępu (licznik bez ponownego pytania usługi). */
export function scannerProgressView(progress, task, lastPhase, extraSeconds) {
  const extra = Number.isFinite(extraSeconds) && extraSeconds > 0 ? extraSeconds : 0;
  const state = !task ? "idle" : (task.state === "running" ? "running" : (task.state === "succeeded" ? "succeeded" : "failed"));
  const phase = progress && SCANNER_PHASES.some((p) => p.id === progress.phase) ? progress.phase : (lastPhase || (state === "running" ? "preparing" : null));
  const activeIndex = phase ? SCANNER_PHASES.findIndex((p) => p.id === phase) : -1;
  const acceptLimit = progress && Number.isFinite(progress.accept_timeout_s) ? progress.accept_timeout_s : null;
  const phaseElapsed = progress && Number.isFinite(progress.phase_elapsed_s) ? progress.phase_elapsed_s + (state === "running" ? extra : 0) : null;
  const documents = progress && Number.isInteger(progress.documents) ? progress.documents : 0;
  const bytes = progress && Number.isFinite(progress.bytes) ? progress.bytes : 0;
  const steps = SCANNER_PHASES.map((p, index) => {
    let status = "pending";
    if (state === "succeeded") status = "done";
    else if (state === "running") status = index < activeIndex ? "done" : (index === activeIndex ? "active" : "pending");
    else if (state === "failed") status = index < activeIndex ? "done" : (index === activeIndex ? "error" : "pending");
    return { id: p.id, label: p.label, status };
  });
  return {
    state, phase, steps, documents, bytes, acceptLimit,
    acceptElapsed: phase === "accepting" && phaseElapsed !== null ? Math.min(phaseElapsed, acceptLimit === null ? phaseElapsed : acceptLimit) : null,
    elapsed: progress && Number.isFinite(progress.elapsed_s) ? progress.elapsed_s + (state === "running" ? extra : 0) : null,
    jobLimit: progress && Number.isFinite(progress.job_timeout_s) ? progress.job_timeout_s : null,
  };
}

/* Wynik zadania: podsumowanie po polsku z liczbą dokumentów albo komunikatem błędu usługi. */
export function scannerTaskSummary(task) {
  if (!task) return null;
  if (task.state === "running") return { tone: "info", text: "Skanowanie trwa." };
  if (task.state === "succeeded") {
    const result = task.result && typeof task.result === "object" ? task.result : {};
    const count = Number.isInteger(result.count) ? result.count : scannerList(result.documents).length;
    const warnings = scannerList(result.warnings).filter((w) => typeof w === "string");
    const names = scannerList(result.documents).map((d) => (d && typeof d.name === "string" ? d.name : null)).filter(Boolean);
    return { tone: warnings.length ? "uwaga" : "ok", count, names, warnings, text: count === 1 ? "Zapisano 1 dokument." : "Zapisano dokumentów: " + count + "." };
  }
  const message = task.error && typeof task.error.message === "string" ? task.error.message : "Skanowanie się nie udało.";
  return { tone: "krytyczne", text: message, interrupted: task.state === "interrupted" };
}

/* Zadanie widoczne na stronie: trwające albo najnowsze z listy zadań usługi (`tasks` od najnowszego). */
export function scannerCurrentTask(running, tasks) {
  if (running && typeof running === "object") return running;
  return scannerList(tasks).find((t) => t && typeof t === "object") || null;
}

export function scannerDuration(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return null;
  const whole = Math.floor(seconds);
  return whole < 60 ? whole + " s" : Math.floor(whole / 60) + " min " + String(whole % 60).padStart(2, "0") + " s";
}
