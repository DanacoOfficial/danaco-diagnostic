// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Formularz: opis pól, stan, walidacja i licznik zmian bez DOM (testy w node) ----------
   Pole: { id, type: text | email | number | password | textarea | select | switch, label, hint, required, options: [{ value, label }], min, max, maxLength, pattern (RegExp),
   validate: (value, values) => tekst błędu albo null, readOnly, mono }. Sekcja: { id, title, description, advanced, fields }; sekcje „advanced” zwijają się pod „Zaawansowane”.
   Stan: values (bieżące), initial (zapisane), touched, errors; `generation` rośnie, gdy wartości podmienia program (reset, zapis, nowe dane), żeby pola narysowały się od nowa.
   Walidacja przy opuszczeniu pola (`touchField`), przy zapisie wszystkich (`validateForm`); licznik zmian liczy pola różne od zapisanych. */
import { MESSAGES } from "./labels.js";
import { previewValue } from "./confirm-model.js";

const FORMS = new Map();

function cloneValue(value) {
  return value === undefined ? undefined : JSON.parse(JSON.stringify(value));
}

function sameValue(a, b) {
  return JSON.stringify(a === undefined ? null : a) === JSON.stringify(b === undefined ? null : b);
}

export function formFieldList(form) {
  return form.sections.flatMap((section) => section.fields);
}

function formDefaultValue(field) {
  if (field.type === "switch") return false;
  if (field.type === "number") return null;
  return "";
}

/* Nowy stan formularza z opisu sekcji i wartości zapisanych (brakujące pola dostają wartość domyślną typu). */
export function createForm(key, sections, values) {
  const form = { key, sections, initial: {}, values: {}, touched: {}, errors: {}, generation: 0 };
  for (const field of formFieldList(form)) {
    const value = values && values[field.id] !== undefined ? values[field.id] : formDefaultValue(field);
    form.initial[field.id] = cloneValue(value);
    form.values[field.id] = cloneValue(value);
  }
  return form;
}

/* Stan formularza pamiętany między rysowaniami widoku: nowy przy pierwszym wejściu; przy kolejnych zachowuje wpisane wartości (`keep`), a bez zmian podmienia je na świeże dane. */
export function ensureForm(key, sections, values) {
  const existing = FORMS.get(key);
  if (!existing) {
    const form = createForm(key, sections, values);
    FORMS.set(key, form);
    return form;
  }
  existing.sections = sections;
  if (changeCount(existing) === 0 && values) syncForm(existing, values);
  return existing;
}

export function dropForm(key) {
  FORMS.delete(key);
}

/* Podmiana zapisanych wartości (np. po odczycie z usługi): pola bez zmian użytkownika dostają nowe wartości, pola zmienione zostają. */
export function syncForm(form, values) {
  let replaced = false;
  for (const field of formFieldList(form)) {
    if (!values || values[field.id] === undefined) continue;
    const edited = !sameValue(form.values[field.id], form.initial[field.id]);
    if (!sameValue(values[field.id], form.initial[field.id])) {
      form.initial[field.id] = cloneValue(values[field.id]);
      if (!edited) { form.values[field.id] = cloneValue(values[field.id]); replaced = true; }
    }
  }
  if (replaced) form.generation += 1;
  return replaced;
}

export function setFieldValue(form, id, value) {
  form.values[id] = value;
}

function isBlank(value) {
  return value === null || value === undefined || (typeof value === "string" && value.trim() === "");
}

/* Błąd pola albo null: wymagane, typ (e-mail, liczba), zakres, długość, wzorzec i własna funkcja. Pole tylko do odczytu i puste pole opcjonalne są poprawne. */
export function validateField(form, id) {
  const field = formFieldList(form).find((candidate) => candidate.id === id);
  if (!field || field.readOnly) return null;
  const value = form.values[id];
  if (isBlank(value)) return field.required && field.type !== "switch" ? MESSAGES.required : null;
  if (field.type === "email" && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(value).trim())) return MESSAGES.invalidEmail;
  if (field.type === "number") {
    const number = typeof value === "number" ? value : Number(String(value).replace(",", "."));
    if (!Number.isFinite(number)) return MESSAGES.invalidNumber;
    if (field.min !== undefined && number < field.min) return MESSAGES.tooSmall(field.min);
    if (field.max !== undefined && number > field.max) return MESSAGES.tooLarge(field.max);
  }
  if (field.maxLength !== undefined && String(value).length > field.maxLength) return MESSAGES.tooLong(field.maxLength);
  if (field.pattern && !field.pattern.test(String(value))) return field.patternMessage || MESSAGES.invalidFormat;
  if (typeof field.validate === "function") return field.validate(value, form.values) || null;
  return null;
}

/* Opuszczenie pola: oznacza je jako odwiedzone i ocenia (błąd zostaje do poprawy, a znika od razu po poprawnym wpisie). */
export function touchField(form, id) {
  form.touched[id] = true;
  const error = validateField(form, id);
  if (error) form.errors[id] = error;
  else delete form.errors[id];
  return error;
}

/* Opuszczenie pola jak `touchField`, ale zwraca true tylko wtedy, gdy zmienił się błąd pod polem (czyli wygląd formularza): poprawny wpis nic nie zmienia na ekranie. */
export function touchChangesView(form, id) {
  const before = form.errors[id];
  touchField(form, id);
  return form.errors[id] !== before;
}

/* Zmiana wartości: pole już odwiedzone ocenia się na bieżąco, więc błąd znika, gdy wpis jest poprawny. */
export function inputField(form, id, value) {
  setFieldValue(form, id, value);
  if (form.touched[id]) touchField(form, id);
}

/* Ocena wszystkich pól (zapis): zwraca identyfikator pierwszego błędnego pola albo null. */
export function validateForm(form) {
  let first = null;
  for (const field of formFieldList(form)) {
    form.touched[field.id] = true;
    const error = validateField(form, field.id);
    if (error) { form.errors[field.id] = error; if (first === null) first = field.id; } else delete form.errors[field.id];
  }
  return first;
}

export function errorCount(form) {
  return Object.keys(form.errors).length;
}

export function changedIds(form) {
  return formFieldList(form).filter((field) => !sameValue(form.values[field.id], form.initial[field.id])).map((field) => field.id);
}

export function changeCount(form) {
  return changedIds(form).length;
}

export function isFormDirty(form) {
  return changeCount(form) > 0;
}

/* „Przywróć wartości”: wartości wracają do zapisanych, błędy i odwiedzone pola znikają. */
export function resetForm(form) {
  for (const field of formFieldList(form)) form.values[field.id] = cloneValue(form.initial[field.id]);
  form.touched = {};
  form.errors = {};
  form.generation += 1;
}

/* Po zapisie: bieżące wartości stają się zapisanymi (licznik zmian wraca do zera). */
export function commitForm(form) {
  for (const field of formFieldList(form)) form.initial[field.id] = cloneValue(form.values[field.id]);
  form.touched = {};
  form.errors = {};
  form.generation += 1;
}

/* Tekst wartości do podglądu „było → będzie”: dla listy wyboru etykieta opcji, dla przełącznika „włączone/wyłączone”, dla hasła ukryte znaki. */
export function displayValue(field, value) {
  if (field.type === "password") return isBlank(value) ? "(puste)" : "••••••••";
  if (field.type === "select") {
    const option = (field.options || []).find((candidate) => String(candidate.value) === String(value));
    return option ? option.label : (isBlank(value) ? "(puste)" : String(value));
  }
  return value;
}

/* Wiersze podglądu zmian: tylko pola zmienione, w kolejności formularza, z etykietami i wartościami do wyświetlenia. */
export function formChangeRows(form) {
  const ids = new Set(changedIds(form));
  return formFieldList(form).filter((field) => ids.has(field.id)).map((field) => ({ id: field.id, label: field.label, before: previewValue(displayValue(field, form.initial[field.id])), after: previewValue(displayValue(field, form.values[field.id])) }));
}

/* Zmienione wartości do wysłania: tylko pola, które się różnią od zapisanych. */
export function changedValues(form) {
  const result = {};
  for (const id of changedIds(form)) result[id] = cloneValue(form.values[id]);
  return result;
}
