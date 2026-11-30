// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h, id, ikona } from "../../common/dom-tree.js";
import { LABELS, MESSAGES } from "../../common/labels.js";
import { describeChange, normalizeConfirm, undoToastSpec } from "../../common/confirm-model.js";
import { ryzykoPlakietka } from "../../common/for-areas.js";
import { errorReason } from "../../common/resource-model.js";
import { przywrocDymek, ukryjDymek } from "../tooltip/tooltip.js";
import { powiadom } from "../notification/notification.js";

/* ---------- Jedno okno potwierdzenia dla każdej zmiany stanu ----------
   `confirmAction({ verb, title, target, risk: { level, reason }, reversible: { value: "yes" | "partly" | "no", note }, preview: [{ label, before, after }], facts, danger, onConfirm })`
   zwraca obietnicę: true po potwierdzeniu (i po udanym `onConfirm`, jeśli podano), false po „Anuluj”, Esc albo zamknięciu. Okno pokazuje czasownik na przycisku i „Anuluj”, ryzyko,
   „Czy da się cofnąć” i podgląd „było → będzie”. Akcja o wysokim ryzyku (albo `danger`) ma czerwony przycisk i fokus startuje na „Anuluj”; po zamknięciu fokus wraca na wywołujący element.
   Błąd `onConfirm` zostaje w oknie z komunikatem, a ten sam przycisk próbuje jeszcze raz.
   `password: true` dodaje field „Hasło Danaco Official” (typ password, autouzupełnianie wyłączone, wymagane; Enter w polu potwierdza): `onConfirm` dostaje `{ password }`, a wartość jest czyszczona po każdym zamknięciu
   okna i po nieudanej próbie (wtedy fokus wraca do pola). Opcja wymaga `onConfirm`; hasło nie trafia do adresu, `localStorage` ani do dziennika. Akcje odwracalne jednym kliknięciem nie mają okna: `undoableAction` wykonuje je od razu i daje „Cofnij” w toaście. */
const CONFIRM = { spec: null, resolve: null, opener: null, busy: false, error: null, result: false, ignoreClose: 0, password: "", passwordMissing: false };

function confirmDialog() {
  return id("okno-potwierdzenia");
}

function confirmChanges(rows) {
  if (!rows.length) return null;
  return h("div", { klasa: "confirm-changes", klucz: "confirm|zmiany", "data-confirm": "preview" },
    h("p", { klasa: "k-etykieta" }, LABELS.wasWillBe),
    h("dl", { klasa: "confirm-change-list" }, rows.map((row) => h("div", { klasa: "confirm-change", klucz: "confirm|zmiana|" + (row.id || row.label), etykieta: describeChange(row) },
      h("dt", null, row.label),
      h("dd", null, h("span", { klasa: "confirm-before" }, h("span", { klasa: "tylko-czytnik" }, "było: "), row.before), h("span", { klasa: "confirm-arrow", "aria-hidden": "true" }, "→"),
        h("span", { klasa: "confirm-after" }, h("span", { klasa: "tylko-czytnik" }, "będzie: "), row.after))))));
}

function confirmAssessment(spec) {
  return h("dl", { klasa: "confirm-assessment", klucz: "confirm|ocena" },
    h("div", { klucz: "confirm|ryzyko", "data-confirm": "risk" }, h("dt", null, LABELS.risk), h("dd", null, ryzykoPlakietka(spec.risk.level), spec.risk.reason ? h("p", null, spec.risk.reason) : null)),
    h("div", { klucz: "confirm|cofniecie", "data-confirm": "undoable" }, h("dt", null, LABELS.undoable), h("dd", null, h("p", null, h("strong", null, spec.reversible.label + ". "), spec.reversible.note))));
}

function confirmFinish(result) {
  CONFIRM.result = result;
  const dialog = confirmDialog();
  // Zamknięcie wywołane tutaj kończy się od razu; jego zdarzenie „close” przyjdzie później (po ewentualnym otwarciu nowego okna), więc jest pomijane.
  if (dialog.open) { CONFIRM.ignoreClose += 1; dialog.close(); }
  confirmClosed();
}

function confirmCancel() {
  if (!CONFIRM.busy) confirmFinish(false);
}

async function confirmRun() {
  const spec = CONFIRM.spec;
  if (CONFIRM.busy || !spec) return;
  if (!spec.onConfirm) { confirmFinish(true); return; }
  if (spec.password && !CONFIRM.password) {
    CONFIRM.passwordMissing = true;
    confirmRender();
    confirmFocusPassword();
    return;
  }
  CONFIRM.busy = true;
  CONFIRM.error = null;
  CONFIRM.passwordMissing = false;
  confirmRender();
  try {
    await spec.onConfirm(spec.password ? { password: CONFIRM.password } : {});
    CONFIRM.busy = false;
    confirmFinish(true);
  } catch (error) {
    CONFIRM.busy = false;
    CONFIRM.error = errorReason(error);
    // Po nieudanej próbie hasło nie zostaje w oknie: kolejna próba wymaga wpisania go jeszcze raz.
    if (spec.password) CONFIRM.password = "";
    confirmRender();
    if (spec.password) { confirmFocusPassword(); return; }
    const retry = confirmDialog().querySelector('[data-akcja="confirm"]');
    if (retry) retry.focus();
  }
}

function confirmFocusPassword() {
  const field = confirmDialog().querySelector('[data-confirm="password-input"]');
  if (field) field.focus();
}

/* Pole hasła Danaco Official (`password: true`): typ password, bez autouzupełniania; wartość żyje tylko w stanie okna (`CONFIRM.password`) i trafia do `onConfirm({ password })`. */
function confirmPasswordField(spec) {
  if (!spec.password) return null;
  const missing = CONFIRM.passwordMissing;
  return h("div", { klasa: "field confirm-password", klucz: "confirm|haslo", "data-confirm": "password" },
    h("label", { for: "okno-potwierdzenia-haslo" }, spec.passwordLabel),
    h("input", {
      type: "password", id: "okno-potwierdzenia-haslo", name: "haslo", autocomplete: "off", autocapitalize: "off", autocorrect: "off", spellcheck: "false", required: "", "data-confirm": "password-input",
      "aria-invalid": missing ? "true" : null, "aria-describedby": missing ? "okno-potwierdzenia-haslo-blad" : null, readonly: CONFIRM.busy ? "" : null, wartosc: CONFIRM.password,
      oninput: (event) => {
        CONFIRM.password = event.target.value;
        if (!CONFIRM.passwordMissing) return;
        CONFIRM.passwordMissing = false;
        event.target.removeAttribute("aria-invalid");
        event.target.removeAttribute("aria-describedby");
        const hint = id("okno-potwierdzenia-haslo-blad");
        if (hint) hint.remove();
      },
      onkeydown: (event) => { if (event.key === "Enter") { event.preventDefault(); confirmRun(); } },
    }),
    missing ? h("p", { klasa: "field-blad", id: "okno-potwierdzenia-haslo-blad", rola: "alert", "data-confirm": "password-missing" }, MESSAGES.required) : null);
}

function confirmRender() {
  const spec = CONFIRM.spec;
  const dialog = confirmDialog();
  if (!spec) { dialog.replaceChildren(); return; }
  dialog.setAttribute("aria-busy", CONFIRM.busy ? "true" : "false");
  dialog.setAttribute("data-confirm-state", CONFIRM.busy ? "busy" : (CONFIRM.error ? "error" : "open"));
  const blocked = CONFIRM.busy ? "true" : null;
  dialog.replaceChildren(h("div", { klasa: "window-wnetrze" },
    h("div", { klasa: "window-naglowek" },
      h("div", null, h("p", { klasa: "k-kicker" }, LABELS.confirmation), h("h2", { id: "okno-potwierdzenia-tytul" }, spec.title)),
      h("button", { type: "button", klasa: "button-ikona", etykieta: LABELS.close, "data-akcja": "confirm-close", onclick: confirmCancel }, ikona("zamknij"))),
    h("div", { klasa: "window-tresc" },
      spec.target ? h("p", { klasa: "confirm-target", "data-confirm": "target" }, spec.target) : null,
      spec.facts.length ? h("dl", { klasa: "window-fakty", klucz: "confirm|fakty" }, spec.facts.map((fact) => [h("dt", null, fact[0]), h("dd", { klasa: fact[2] === "mono" ? "mono window-mono" : null }, String(fact[1]))])) : null,
      confirmAssessment(spec), confirmChanges(spec.preview), confirmPasswordField(spec),
      CONFIRM.error ? h("p", { klasa: "field-blad", rola: "alert", klucz: "confirm|blad", "data-confirm": "error" }, ikona("krytyczne"), h("span", null, "Nie udało się: " + CONFIRM.error + ".")) : null),
    h("div", { klasa: "window-stopka" },
      CONFIRM.busy ? h("span", { klasa: "window-odliczanie", rola: "status" }, LABELS.working) : null,
      h("button", { type: "button", klasa: "button window-przycisk button-obrys", "data-akcja": "confirm-cancel", "aria-disabled": blocked, onclick: confirmCancel }, spec.cancelLabel),
      h("button", { type: "button", klasa: ["button window-przycisk", spec.danger ? "button-niebezpieczny" : null], "data-akcja": "confirm", "aria-disabled": blocked, onclick: confirmRun }, spec.verb))));
}

function confirmClosed() {
  const resolve = CONFIRM.resolve;
  const result = CONFIRM.result;
  const opener = CONFIRM.opener;
  // Hasło znika ze stanu razem z oknem (także po „Anuluj”, Esc i zamknięciu), a field znika z drzewa w `replaceChildren` poniżej.
  Object.assign(CONFIRM, { spec: null, resolve: null, opener: null, busy: false, error: null, result: false, password: "", passwordMissing: false });
  // Dymek pokazany na elemencie okna leży w oknie: wraca do dokumentu, zanim `replaceChildren` go stąd wyrzuci (#33).
  ukryjDymek();
  przywrocDymek();
  confirmDialog().replaceChildren();
  confirmDialog().removeAttribute("data-confirm-state");
  confirmDialog().removeAttribute("aria-busy");
  if (opener && opener.isConnected && opener !== document.body) opener.focus();
  if (resolve) resolve(result);
}

export function confirmAction(spec) {
  const dialog = confirmDialog();
  const normalized = normalizeConfirm(spec);
  if (dialog.open) {
    // Poprzednie okno kończy się anulowaniem od razu; jego zdarzenie „close” przyjdzie po otwarciu nowego, więc jest pomijane.
    const previous = CONFIRM.resolve;
    CONFIRM.resolve = null;
    CONFIRM.ignoreClose += 1;
    dialog.close();
    if (previous) previous(false);
  }
  ukryjDymek();
  CONFIRM.spec = normalized;
  CONFIRM.opener = document.activeElement;
  CONFIRM.busy = false;
  CONFIRM.error = null;
  CONFIRM.result = false;
  CONFIRM.password = "";
  CONFIRM.passwordMissing = false;
  const promise = new Promise((resolve) => { CONFIRM.resolve = resolve; });
  confirmRender();
  dialog.showModal();
  // Okno z hasłem zaczyna od pola hasła (bez niego „Potwierdź” nic nie zrobi); akcja niszcząca zawsze zaczyna od „Anuluj”.
  const first = dialog.querySelector(normalized.danger ? '[data-akcja="confirm-cancel"]' : (normalized.password ? '[data-confirm="password-input"]' : '[data-akcja="confirm"]'));
  if (first) first.focus();
  return promise;
}

/* Tylko do odczytu w testach: czy okno jest otwarte. */
export function confirmIsOpen() {
  return confirmDialog().open;
}

/* ---------- Akcja odwracalna jednym kliknięciem: bez okna, z „Cofnij” w toaście ---------- */
function confirmToast(spec, value) {
  const container = id("powiadomienia");
  const toast = h("div", { klasa: "confirm-toast", "data-confirm": "undo-toast" },
    ikona("ok"), h("span", { klasa: "confirm-toast-text" }, spec.message),
    h("button", { type: "button", klasa: "button button-obrys button-maly confirm-toast-undo", "data-akcja": "undo", onclick: async () => {
      toast.remove();
      try { await spec.undo(value); powiadom(spec.doneMessage, "ok"); } catch (error) { powiadom("Nie udało się cofnąć: " + errorReason(error) + ".", "blad"); }
    } }, LABELS.undo));
  container.appendChild(toast);
  setTimeout(() => toast.remove(), spec.ms);
}

export async function undoableAction(spec) {
  const normalized = undoToastSpec(spec);
  const value = await normalized.run();
  confirmToast(normalized, value);
  return value;
}

confirmDialog().addEventListener("cancel", (event) => {
  if (CONFIRM.busy) event.preventDefault();
});

confirmDialog().addEventListener("close", () => {
  if (CONFIRM.ignoreClose > 0) { CONFIRM.ignoreClose -= 1; return; }
  if (CONFIRM.spec) confirmClosed();
});
