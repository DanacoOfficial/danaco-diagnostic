import { h } from "../../wspolne/drzewo-dom.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { LABELS, MESSAGES } from "../../wspolne/labels.js";
import { changeCount, changedValues, commitForm, errorCount, formChangeRows, resetForm, validateForm } from "../../wspolne/form-model.js";
import { confirmAction } from "../confirm/confirm.js";
import { focusFirstInvalid } from "../form/form.js";
import { oglos, powiadom } from "../powiadomienie/powiadomienie.js";

/* ---------- Pasek akcji formularza: przyklejony do dołu strony, po lewej licznik zmian, po prawej „Przywróć wartości” i „Zastosuj” ----------
   „Zastosuj” sprawdza wszystkie pola (pierwsze błędne dostaje fokus), a potem otwiera okno potwierdzenia z podglądem „było → będzie”; po potwierdzeniu woła `options.onApply(zmienioneWartości, form)`
   i zapisuje wartości jako bieżące. `Ctrl+Enter` w polu formularza robi to samo. Opcje: onApply (wymagana), target (cel w oknie), confirmTitle, risk, reversible, successMessage. */
export async function applyForm(form, options) {
  const opts = options || {};
  const firstInvalid = validateForm(form);
  if (firstInvalid !== null) {
    odswiezWidok();
    focusFirstInvalid(form);
    oglos(MESSAGES.formErrors(errorCount(form)));
    return false;
  }
  if (changeCount(form) === 0) return false;
  const confirmed = await confirmAction({
    verb: LABELS.apply, title: opts.confirmTitle || "Zastosować zmiany?", target: opts.target || null,
    risk: opts.risk || { level: "niskie", reason: "Zmiana dotyczy ustawień tej strony." },
    reversible: opts.reversible || { value: "yes", note: "„" + LABELS.restoreValues + "” cofa zmiany przed zapisem; po zapisie wpisz poprzednie wartości." },
    preview: formChangeRows(form),
    onConfirm: () => opts.onApply(changedValues(form), form),
  });
  if (!confirmed) return false;
  commitForm(form);
  odswiezWidok();
  powiadom(opts.successMessage || "Zmiany zastosowane.", "ok");
  return true;
}

export function formActions(form, options) {
  const opts = options || {};
  const count = changeCount(form);
  const errors = errorCount(form);
  const idle = count === 0;
  return h("div", { klasa: "form-actions", klucz: "pasek-formularza|" + form.key, "data-form-actions": form.key, rola: "group", "aria-label": "Zapis formularza" },
    h("p", { klasa: ["form-actions-count", !idle && "form-actions-count-changed"], klucz: "licznik", rola: "status", "data-zmiany": String(count) },
      MESSAGES.changeCount(count), errors ? h("span", { klasa: "form-actions-errors" }, " · " + MESSAGES.formErrors(errors)) : null),
    h("div", { klasa: "form-actions-buttons", klucz: "przyciski" },
      h("button", { type: "button", klasa: "przycisk przycisk-obrys", "data-akcja": "restore", klucz: "przywroc", "aria-disabled": idle ? "true" : null, opis: "Przywraca zapisane wartości wszystkich pól.",
        onclick: () => { if (!idle) { resetForm(form); odswiezWidok(); } } }, LABELS.restoreValues),
      h("button", { type: "button", klasa: "przycisk", "data-akcja": "apply", klucz: "zastosuj", "aria-disabled": idle ? "true" : null, "aria-keyshortcuts": "Control+Enter",
        opis: idle ? "Brak zmian do zastosowania." : "Sprawdza pola i pokazuje podgląd zmian do potwierdzenia. Skrót: Ctrl+Enter.", onclick: () => applyForm(form, opts) }, LABELS.apply)));
}
