// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Tabela danych: logika bez DOM dla poprawek etapu D (testy w node) ----------
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
/* ---------- Tabela danych: logika bez DOM (testy w node) ----------
   Puste kolumny (ukrywane automatycznie), grupowanie wierszy funkcją klucza, najgorszy stan grupy, stan rozwiniętych grup w adresie (`?grp=`), układ kolumny działań
   zależny od szerokości okna i rozpoznanie kliknięcia wiersza poza kontrolkami. Nazwy mają przedrostek `dataTable`, bo moduły składają się w jeden skrypt. */

/* Szerokość okna (px), od której kolumna działań pokazuje przycisk z napisem; poniżej jest jedno menu „⋯”. */
export const DATA_TABLE_WIDE_MIN = 1600;

/* Domyślna największa liczba znaków wartości technicznej (hash, wersja, ścieżka) przed obcięciem wielokropkiem. */
export const DATA_TABLE_TECHNICAL_CHARS = 20;

const EMPTY_TEXTS = new Set(["", "—", "–", "-"]);
const CONTROL_SELECTOR = "input, button, select, textarea, img, svg";

/* Czy zawartość komórki jest pusta: brak wartości albo sam znak „—”. Węzeł DOM jest pusty, gdy jego tekst jest pusty lub „—” i nie zawiera kontrolki ani obrazu. */
export function dataTableCellIsEmpty(content) {
  if (content === null || content === undefined || content === false) return true;
  if (typeof content === "string") return EMPTY_TEXTS.has(content.trim());
  if (typeof content === "number" || typeof content === "bigint") return false;
  if (Array.isArray(content)) return content.every(dataTableCellIsEmpty);
  if (typeof content === "object" && typeof content.textContent === "string") {
    const hasControl = typeof content.querySelector === "function" && content.querySelector(CONTROL_SELECTOR);
    const selfControl = typeof content.matches === "function" && content.matches(CONTROL_SELECTOR);
    return !hasControl && !selfControl && EMPTY_TEXTS.has(content.textContent.trim());
  }
  return false;
}

/* Identyfikatory kolumn do ukrycia: wszystkie wiersze mają w nich pustą zawartość. `cells[r][c]` to zawartość komórki wiersza r w kolumnie c.
   Nie ukrywa kolumny głównej, pierwszej (nosi przełącznik rozwijania), kolumny z `keepEmpty: true` ani kolumny bieżącego sortowania; przy braku wierszy nie ukrywa niczego.
   `enabled === false` wyłącza ukrywanie dla całej tabeli. */
export function dataTableEmptyColumns(columns, cells, options) {
  const settings = options || {};
  const hidden = new Set();
  if (settings.enabled === false || !cells.length) return hidden;
  columns.forEach((column, index) => {
    if (index === 0 || column.main || column.keepEmpty === true || column.id === settings.sortKey) return;
    if (cells.every((rowCells) => dataTableCellIsEmpty(rowCells[index]))) hidden.add(column.id);
  });
  return hidden;
}

/* Stany od najgorszego; nazwy po angielsku i polskie odpowiedniki używane w widokach. Nieznany stan jest oceniany jako „unknown” (między informacją a stanem prawidłowym). */
const STATE_ALIASES = { critical: "critical", error: "critical", failed: "critical", krytyczne: "critical", krytyczny: "critical", blad: "critical", down: "critical",
  warning: "warning", warn: "warning", uwaga: "warning", ostrzezenie: "warning",
  info: "info", unknown: "unknown", ok: "ok", up: "ok", neutral: "neutral", neutralna: "neutral" };
export const DATA_TABLE_STATE_ORDER = ["critical", "warning", "info", "unknown", "ok", "neutral"];

export function dataTableNormalizeState(state) {
  if (state === null || state === undefined || state === "") return null;
  return STATE_ALIASES[String(state).toLowerCase()] || "unknown";
}

/* Najgorszy stan z listy stanów (null, gdy żaden wiersz nie ma stanu). */
export function dataTableWorstState(states) {
  let best = null;
  for (const state of states) {
    const normalized = dataTableNormalizeState(state);
    if (normalized === null) continue;
    if (best === null || DATA_TABLE_STATE_ORDER.indexOf(normalized) < DATA_TABLE_STATE_ORDER.indexOf(best)) best = normalized;
  }
  return best;
}

/* Układ wierszy z grupowaniem. Wiersze z tym samym kluczem (kolejność grupy = pierwsze wystąpienie w już posortowanych wierszach) tworzą grupę, gdy jest ich co najmniej `minSize`
   (domyślnie 2); pojedyncze zostają zwykłymi wierszami. Zwraca listę wpisów `{ type: "group", key, rows }` albo `{ type: "row", row }`. Klucz pusty (null, "") = wiersz bez grupy. */
export function dataTableGroupRows(rows, keyOf, minSize) {
  const min = Number.isInteger(minSize) && minSize >= 1 ? minSize : 2;
  const buckets = new Map();
  const order = [];
  rows.forEach((row) => {
    const raw = keyOf(row);
    const key = raw === null || raw === undefined || raw === "" ? null : String(raw);
    if (key === null) { order.push({ type: "row", row }); return; }
    if (!buckets.has(key)) { const entry = { type: "group", key, rows: [] }; buckets.set(key, entry); order.push(entry); }
    buckets.get(key).rows.push(row);
  });
  return order.map((entry) => (entry.type === "group" && entry.rows.length < min ? { type: "row", row: entry.rows[0] } : entry));
}

/* Rozwinięte grupy w adresie (`?grp=`): klucze zakodowane i rozdzielone przecinkami. */
export function dataTableParseOpenGroups(value) {
  if (typeof value !== "string" || !value) return [];
  return value.split(",").filter(Boolean).map((part) => { try { return decodeURIComponent(part); } catch { return part; } });
}

export function dataTableFormatOpenGroups(keys) {
  return keys.length ? keys.map((key) => encodeURIComponent(key)).join(",") : null;
}

export function dataTableToggleGroup(keys, key) {
  return keys.includes(key) ? keys.filter((item) => item !== key) : keys.concat(key);
}

/* Czy grupa jest rozwinięta. Domyślnie zwinięte, a adres (`?grp=`) wymienia rozwinięte; przy `defaultOpen` grupy są domyślnie rozwinięte, a adres wymienia zwinięte.
   Grupa z wierszem rozwiniętym przez `?row=` jest zawsze rozwinięta. */
export function dataTableGroupIsOpen(entry, toggledKeys, openRowId, defaultOpen) {
  const toggled = toggledKeys.includes(entry.key);
  return (defaultOpen ? !toggled : toggled) || (openRowId !== null && openRowId !== undefined && entry.rows.some((row) => row.id === openRowId));
}

/* Wiersze widoczne (nie ukryte w zwiniętej grupie), w kolejności wyświetlania. */
export function dataTableVisibleRows(entries, toggledKeys, openRowId, defaultOpen) {
  return entries.flatMap((entry) => (entry.type === "row" ? [entry.row] : (dataTableGroupIsOpen(entry, toggledKeys, openRowId, defaultOpen) ? entry.rows : [])));
}

/* Czy ukryć kolumnę, po której grupujemy (`groupBy.column`): tylko gdy każdy wpis jest grupą, bo wiersz poza grupą straciłby wartość tej kolumny. */
export function dataTableGroupColumnHidden(entries, columnId) {
  return Boolean(columnId) && entries.length > 0 && entries.every((entry) => entry.type === "group");
}

/* Układ kolumny działań: „button” (przycisk główny z napisem + menu „⋯” z resztą) od `DATA_TABLE_WIDE_MIN` px, inaczej „menu” (jedno menu „⋯”, pierwsza pozycja = akcja główna).
   Wymuszenie przez opcję tabeli: „button” albo „menu”. */
export function dataTableActionsLayout(width, forced) {
  if (forced === "button" || forced === "menu") return forced;
  return width >= DATA_TABLE_WIDE_MIN ? "button" : "menu";
}

/* Akcja niszcząca: oznaczona `danger: true` albo z etykietą usuwania/odłączania/zatrzymywania (np. „Usuń”, „Wyloguj”, „Zatrzymaj”, „Odwołaj”). */
const DESTRUCTIVE_LABEL = /^(usu[ńn]|skasuj|kasuj|wyloguj|odwołaj|odwolaj|odłącz|odlacz|zatrzymaj|wyłącz|wylacz|zakończ|zakoncz|odrzuć|odrzuc|cofnij|wycofaj|zablokuj|unieważnij|uniewaznij|delete|remove|revoke)/i;

export function dataTableIsDestructive(item) {
  return Boolean(item) && (item.danger === true || (typeof item.label === "string" && DESTRUCTIVE_LABEL.test(item.label.trim())));
}

/* Blokada akcji głównej: `disabled: true` albo `attrs["aria-disabled"] === "true"`. Powód (`reason`, tekst) jest widoczny w `title` i dla czytnika (`aria-describedby`);
   bez `reason` blokada nie ma powodu (`reason: null`). */
export function dataTableBlockedState(main) {
  if (!main) return { blocked: false, reason: null };
  const blocked = main.disabled === true || Boolean(main.attrs && main.attrs["aria-disabled"] === "true");
  const reason = blocked && typeof main.reason === "string" && main.reason.trim() ? main.reason.trim() : null;
  return { blocked, reason };
}

/* Czynność zmieniająca stan (nie niszcząca, ale nie do wykonania przypadkowym kliknięciem wiersza): przywracanie, opróżnianie, uruchamianie (też „Uruchom ponownie”), restart, zastosowanie, zatwierdzenie,
   wykonanie, wdrożenie, nadpisanie, zapis, wysłanie, naprawa. Etykieta pasuje od początku, z polskimi znakami i bez; cały wyraz (po nim nie stoi litera ani cyfra). */
const STATE_CHANGING_LABEL = new RegExp("^(?:przywr[oó][cć]|opr[oó][zż]nij|uruchom|restartuj|zrestartuj|zastosuj|zatwierd[zź]|wykonaj|wdr[oó][zż]|nadpisz|zapisz|wy[sś]lij|napraw)(?![\\p{L}\\p{N}])", "iu");

export function dataTableChangesState(item) {
  return Boolean(item) && typeof item.label === "string" && STATE_CHANGING_LABEL.test(item.label.trim());
}

/* Etykiety nawigacyjne (otwierają widok, panel albo formularz, niczego nie zmieniają): Otwórz, Szczegóły, Pokaż, Edytuj, Właściwości, Podgląd, Przeglądaj — z polskimi znakami i bez. */
const NAVIGATION_LABEL = new RegExp("^(?:otw[oó]rz|szczeg[oó][lł]y|poka[zż]|edytuj|w[lł]a[sś]ciwo[sś]ci|podgl[aą]d|przegl[aą]daj)(?![\\p{L}\\p{N}])", "iu");

export function dataTableIsNavigation(item) {
  return Boolean(item) && (item.navigation === true || (typeof item.label === "string" && NAVIGATION_LABEL.test(item.label.trim())));
}

/* Reguła kliknięcia wiersza: wykonuje akcję główną wyłącznie wtedy, gdy (1) jest jawnie oznaczona `rowClick: true`, (2) jest nawigacyjna — `navigation: true` albo etykieta z listy nawigacyjnej,
   (3) nie jest niszcząca (`danger` albo etykieta usuwania), (4) nie zmienia stanu (etykieta z listy czynności, np. „Uruchom”, „Zapisz”; etykieta wygrywa z `navigation: true`) i (5) nie jest zablokowana.
   Bez `rowClick` kliknięcie wiersza nic nie robi; Enter i inne klawisze na wierszu nie wykonują akcji głównej (wiersz nie ma obsługi klawiatury). */
export function dataTableRowClickAllowed(main) {
  return Boolean(main) && main.rowClick === true && dataTableIsNavigation(main) && !dataTableIsDestructive(main) && !dataTableChangesState(main)
    && main.disabled !== true && !(main.attrs && main.attrs["aria-disabled"] === "true");
}

/* Pozycje menu „⋯”: w układzie „menu” akcja główna jest pierwsza, ale akcje niszczące (też główna) trafiają na koniec — nigdy przed pozycjami zwykłymi; kolejność w obu grupach zostaje.
   Pozycje niszczące dostają `danger: true` (kolor „niebezpieczny”). */
export function dataTableMenuItems(main, more, layout) {
  const rest = (more || []).filter(Boolean);
  const all = (layout === "menu" && main ? [main] : []).concat(rest);
  const marked = all.map((item) => (item === main && dataTableIsDestructive(item) && item.danger !== true ? Object.assign({}, item, { danger: true }) : item));
  return marked.filter((item) => item.danger !== true).concat(marked.filter((item) => item.danger === true));
}

const INTERACTIVE = "a, button, input, select, textarea, label, summary, [role='menuitem'], [role='button'], [role='link'], [contenteditable='true'], .action-menu, .data-table-cell-select, .data-table-cell-actions, .data-table-detail";

/* Czy kliknięcie w wiersz ma wykonać akcję główną: nie w kontrolkę, nie przy zaznaczonym tekście, nie przy przytrzymanym Ctrl/Meta/Shift/Alt. */
export function dataTableRowClickRuns(target, selectionText, modifiers) {
  if (!target || typeof target.closest !== "function") return false;
  if (selectionText && String(selectionText).length > 0) return false;
  if (modifiers && (modifiers.ctrlKey || modifiers.metaKey || modifiers.shiftKey || modifiers.altKey)) return false;
  return !target.closest(INTERACTIVE);
}

/* Podpowiedź (`title`) wartości technicznej: jawny tekst kolumny albo tekst komórki. */
export function dataTableCellTitle(content, explicit) {
  if (typeof explicit === "string" && explicit) return explicit;
  if (typeof content === "string") return content;
  if (typeof content === "number") return String(content);
  if (Array.isArray(content)) return content.map((item) => dataTableCellTitle(item, null)).join("");
  if (content && typeof content.textContent === "string") return content.textContent.trim();
  return "";
}
