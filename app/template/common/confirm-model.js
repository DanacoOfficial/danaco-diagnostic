// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Okno potwierdzenia: opis i normalizacja bez DOM (testy w node) ----------
   Jedno okno dla każdej zmiany stanu: czasownik na przycisku + „Anuluj”, ryzyko, „Czy da się cofnąć” i (gdy są dane) podgląd „było → będzie”.
   Akcje odwracalne jednym kliknięciem nie mają okna: wykonują się od razu, a toast ma „Cofnij” (`undoToastSpec`). */
import { LABELS } from "./labels.js";

export const CONFIRM_RISK_LEVELS = ["niskie", "srednie", "wysokie"];
export const CONFIRM_REVERSIBLE = ["yes", "partly", "no"];

/* Odpowiedź na „Czy da się cofnąć”: tak / częściowo / nie. */
export const REVERSIBLE_LABELS = { yes: "Tak", partly: "Częściowo", no: "Nie" };
const REVERSIBLE_DEFAULT_NOTE = { yes: "Zmianę można cofnąć.", partly: "Zmianę można cofnąć tylko w części.", no: "Tej zmiany nie da się cofnąć." };

function confirmText(value) {
  return typeof value === "string" ? value.trim() : "";
}

/* Wartość do podglądu: puste pole to „(puste)”, wartość logiczna to „włączone/wyłączone”, reszta jako tekst. */
export function previewValue(value) {
  if (value === null || value === undefined || value === "") return "(puste)";
  if (value === true) return "włączone";
  if (value === false) return "wyłączone";
  if (Array.isArray(value)) return value.length ? value.map(previewValue).join(", ") : "(puste)";
  return String(value);
}

/* Wiersze podglądu „było → będzie” z dwóch zestawów wartości: tylko pola, które się różnią (kolejność z `fields`: [{ id, label }]). */
export function changeRows(fields, before, after) {
  const rows = [];
  for (const field of fields) {
    const was = before ? before[field.id] : undefined;
    const will = after ? after[field.id] : undefined;
    if (JSON.stringify(was === undefined ? null : was) === JSON.stringify(will === undefined ? null : will)) continue;
    rows.push({ id: field.id, label: field.label || field.id, before: previewValue(was), after: previewValue(will) });
  }
  return rows;
}

/* Opis wiersza podglądu dla czytnika: „Temat: było Skan, będzie Nowy temat”. */
export function describeChange(row) {
  return row.label + ": było " + row.before + ", będzie " + row.after;
}

/* Normalizuje opis okna: wymaga czasownika, uzupełnia tytuł, ryzyko, odpowiedź o cofnięciu i podgląd. Zwraca obiekt tylko do odczytu przez okno. */
export function normalizeConfirm(spec) {
  const input = spec || {};
  const verb = confirmText(input.verb);
  if (!verb) throw new Error("Okno potwierdzenia wymaga czasownika na przycisku.");
  const level = input.risk && CONFIRM_RISK_LEVELS.includes(input.risk.level) ? input.risk.level : "srednie";
  const reversibleValue = input.reversible && CONFIRM_REVERSIBLE.includes(input.reversible.value) ? input.reversible.value : "no";
  const target = confirmText(input.target);
  const preview = Array.isArray(input.preview) ? input.preview.filter((row) => row && row.before !== row.after) : [];
  const password = input.password === true;
  const onConfirm = typeof input.onConfirm === "function" ? input.onConfirm : null;
  // Hasło trafia wyłącznie do `onConfirm({ password })`, więc okno z hasłem bez tej funkcji nie ma komu go przekazać.
  if (password && !onConfirm) throw new Error("Okno potwierdzenia z hasłem wymaga funkcji `onConfirm`.");
  return {
    verb, title: confirmText(input.title) || (target ? verb + ": " + target : verb), target,
    cancelLabel: LABELS.cancel,
    risk: { level, reason: confirmText(input.risk && input.risk.reason) || null },
    reversible: { value: reversibleValue, label: REVERSIBLE_LABELS[reversibleValue], note: confirmText(input.reversible && input.reversible.note) || REVERSIBLE_DEFAULT_NOTE[reversibleValue] },
    preview, facts: Array.isArray(input.facts) ? input.facts.filter((fact) => fact && fact[1] !== null && fact[1] !== undefined && fact[1] !== "") : [],
    // Akcja o wysokim ryzyku albo oznaczona jako niszcząca ma czerwony przycisk, a fokus startuje na „Anuluj”.
    danger: input.danger === true || level === "wysokie",
    password, passwordLabel: LABELS.ownerPassword,
    onConfirm,
  };
}

/* Opis toastu akcji odwracalnej: komunikat, „Cofnij” i czas, po którym toast znika (cofnięcie możliwe tylko w tym czasie). */
export function undoToastSpec(spec) {
  const input = spec || {};
  if (typeof input.run !== "function" || typeof input.undo !== "function") throw new Error("Akcja odwracalna wymaga funkcji `run` i `undo`.");
  return { message: confirmText(input.message) || "Wykonano", undoLabel: LABELS.undo, doneMessage: confirmText(input.undoneMessage) || "Cofnięto", ms: Number.isFinite(input.ms) ? input.ms : 10000, run: input.run, undo: input.undo };
}
