// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h, ikona } from "../../common/dom-tree.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { LABELS } from "../../common/labels.js";
import { changeCount, changedIds, formFieldList, inputField, resetForm, touchChangesView, touchField } from "../../common/form-model.js";
import { hasUnsavedChanges, registerLeaveGuard, setLeaveAsker } from "../../common/leave-guard.js";
import { confirmAction } from "../confirm/confirm.js";

/* ---------- Formularz: sekcje w jednej kolumnie (do 720 px), pole 40 px, etykieta zwykłym pismem ----------
   `formView(form, options)` rysuje sekcje i pola z opisu (`common/form-model.js`: createForm / ensureForm); pasek akcji to osobny klocek `form-actions`.
   Walidacja przy opuszczeniu pola (potem na bieżąco), błąd pod polem (`role="alert"`, `aria-invalid`), zmienione pole ma znacznik `data-zmienione` i dopisek dla czytnika,
   sekcje „zaawansowane” zwijają się pod „Zaawansowane”. `Ctrl+Enter` w dowolnym polu woła `options.onApply` („Zastosuj”). Niezapisane zmiany chroni rejestr `leave-guard`:
   zmiana strony pyta w oknie potwierdzenia, a zamknięcie karty przeglądarki w oknie przeglądarki. */
const FORM_OPEN = new Map();

function formControlId(form, field) {
  return ("form-" + form.key + "-" + field.id).replace(/[^a-zA-Z0-9_-]/g, "-");
}

function formParse(field, raw) {
  if (field.type !== "number") return raw;
  if (raw.trim() === "") return null;
  const number = Number(raw.replace(",", "."));
  return Number.isFinite(number) ? number : raw;
}

/* Ponowne rysowanie po zdarzeniu pola: odroczone, bo „blur” przychodzi także w trakcie usuwania pola z drzewa (uzgadnianie), a zagnieżdżone rysowanie psułoby drzewo. */
function formRedraw() {
  queueMicrotask(odswiezWidok);
}

function formControl(form, field, ids) {
  // Opuszczenie pola przerysowuje formularz tylko wtedy, gdy zmienił się błąd pod polem; poprawny wpis nie zmienia niczego na ekranie, więc przycisk, który właśnie
  // przejmuje wskaźnik („Zastosuj”), nie jest ruszany w połowie kliknięcia.
  const error = form.errors[field.id];
  const generation = form.generation;
  const common = {
    id: ids.control, name: field.id, klucz: "kontrolka|" + field.id + "|" + form.generation, "aria-invalid": error ? "true" : null, "aria-required": field.required ? "true" : null,
    "aria-describedby": [field.hint ? ids.hint : null, error ? ids.error : null].filter(Boolean).join(" ") || null, onblur: () => { if (form.generation === generation && touchChangesView(form, field.id)) formRedraw(); },
  };
  const value = form.values[field.id];
  if (field.type === "switch") {
    return h("input", Object.assign(common, { type: "checkbox", role: "switch", klasa: "form-switch", checked: value ? "" : null, disabled: field.readOnly ? "" : null,
      onchange: (e) => { inputField(form, field.id, e.target.checked); touchField(form, field.id); formRedraw(); } }));
  }
  if (field.type === "select") {
    return h("select", Object.assign(common, { klasa: "form-control", disabled: field.readOnly ? "" : null, onchange: (e) => { inputField(form, field.id, e.target.value); touchField(form, field.id); formRedraw(); } }),
      (field.options || []).map((option) => h("option", { value: String(option.value), selected: String(option.value) === String(value) ? "" : null, klucz: "opcja|" + field.id + "|" + option.value }, option.label)));
  }
  const text = value === null || value === undefined ? "" : String(value);
  const events = { oninput: (e) => { inputField(form, field.id, formParse(field, e.target.value)); formRedraw(); } };
  if (field.type === "textarea") return h("textarea", Object.assign(common, events, { klasa: ["form-control", "form-textarea", field.mono && "mono"], rows: String(field.rows || 4), wartosc: text, readonly: field.readOnly ? "" : null }));
  return h("input", Object.assign(common, events, { type: field.type === "number" ? "text" : (field.type || "text"), inputmode: field.type === "number" ? "decimal" : null, klasa: ["form-control", field.mono && "mono"],
    wartosc: text, readonly: field.readOnly ? "" : null, autocomplete: "off", spellcheck: "false" }));
}

function formField(form, field) {
  const base = formControlId(form, field);
  const ids = { control: base, hint: base + "-hint", error: base + "-error" };
  const changed = changedIds(form).includes(field.id);
  const error = form.errors[field.id];
  const label = h("label", { klasa: "form-label", for: ids.control, klucz: "etykieta|" + field.id }, field.label, field.required ? h("span", { klasa: "form-required", "aria-hidden": "true" }, " *") : null,
    changed ? h("span", { klasa: "tylko-czytnik" }, " (zmieniono)") : null);
  const row = field.type === "switch"
    ? h("div", { klasa: "form-switch-row", klucz: "wiersz|" + field.id }, label, formControl(form, field, ids))
    : [label, formControl(form, field, ids)];
  return h("div", { klasa: ["form-field", field.type === "switch" && "form-field-switch"], klucz: "pole|" + field.id, "data-pole": field.id, "data-zmienione": changed ? "true" : null }, row,
    field.hint ? h("p", { klasa: "form-hint", id: ids.hint, klucz: "podpowiedz|" + field.id }, field.hint) : null,
    error ? h("p", { klasa: "form-error", id: ids.error, rola: "alert", klucz: "blad|" + field.id }, ikona("krytyczne"), h("span", null, error)) : null);
}

function formSection(form, section) {
  const fields = section.fields.map((field) => formField(form, field));
  const body = h("div", { klasa: "form-section-fields", klucz: "pola|" + section.id }, fields);
  if (!section.advanced) {
    return h("section", { klasa: "form-section", klucz: "sekcja|" + section.id, "aria-labelledby": "form-" + form.key + "-" + section.id + "-tytul", "data-sekcja": section.id },
      h("h3", { klasa: "form-section-title", id: "form-" + form.key + "-" + section.id + "-tytul" }, section.title),
      section.description ? h("p", { klasa: "form-section-description" }, section.description) : null, body);
  }
  const memory = form.key + "|" + section.id;
  const hasError = section.fields.some((field) => form.errors[field.id]);
  return h("details", { klasa: "form-advanced", klucz: "sekcja|" + section.id, "data-sekcja": section.id, open: FORM_OPEN.get(memory) || hasError ? "" : null, ontoggle: (e) => { FORM_OPEN.set(memory, e.target.open); } },
    h("summary", null, section.title, h("span", { klasa: "form-advanced-count" }, String(section.fields.length))), body);
}

/* options: { onApply (funkcja bez argumentów; Ctrl+Enter), label (nazwa formularza dla czytnika) }. */
export function formView(form, options) {
  const opts = options || {};
  registerLeaveGuard(form.key, { dirty: () => changeCount(form) > 0, discard: () => { resetForm(form); formRedraw(); } });
  return h("form", {
    klasa: "form", klucz: "formularz|" + form.key, novalidate: "", autocomplete: "off", "aria-label": opts.label || null, "data-form": form.key,
    onsubmit: (e) => e.preventDefault(),
    onkeydown: (e) => { if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && typeof opts.onApply === "function") { e.preventDefault(); opts.onApply(); } },
  }, form.sections.map((section) => formSection(form, section)));
}

/* Pierwsze pole z błędem dostaje fokus po nieudanej próbie zapisu (wołane przez `form-actions`). */
export function focusFirstInvalid(form) {
  const field = formFieldList(form).find((candidate) => form.errors[candidate.id]);
  if (!field) return;
  const control = document.getElementById(formControlId(form, field));
  if (control) {
    const details = control.closest("details");
    if (details) details.open = true;
    control.focus();
  }
}

/* Zmiana strony przy niezapisanych zmianach: okno potwierdzenia (wołane z `historia-przegladarki` przez rejestr `leave-guard`). */
setLeaveAsker((proceed) => {
  confirmAction({
    verb: "Opuść stronę", title: "Opuścić stronę bez zapisu?", risk: { level: "srednie", reason: "Masz niezapisane zmiany w formularzu." },
    reversible: { value: "no", note: "Niezapisane zmiany przepadną." }, danger: true,
  }).then((ok) => { if (ok) proceed(); });
});

window.addEventListener("beforeunload", (e) => {
  if (!hasUnsavedChanges()) return;
  e.preventDefault();
  e.returnValue = "";
});
