// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { h } from "../../common/dom-tree.js";
import { ensureForm } from "../../common/form-model.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { confirmAction } from "../confirm/confirm.js";
import { formView } from "../form/form.js";
import { applyForm, formActions } from "../form-actions/form-actions.js";
import { section } from "../section/section.js";
import { przyciskKopiuj } from "../button/button.js";
import { mailRedraw, mailStore } from "./mail-api.js";
import { mailAddress, mailIsDirty, mailResetForm, mailTab } from "./mail-model.js";

/* ---------- Poczta: formularze na `form` i jednorazowe hasło ----------
   Formularze tworzenia (konto, domena, reguła, adres docelowy) otwiera akcja ze szkieletu strony; stan „który formularz jest otwarty” trzyma `mailStore().newForm`,
   a wpisane wartości klocek `form` (`ensureForm`). Każde otwarcie ma własny klucz formularza (numer w `mailStore().formSerial`), więc nowy formularz jest pusty.
   Zapis idzie przez okno potwierdzenia z podglądem „było → będzie” (`applyForm`); błąd usługi zostaje w oknie. */
const MAIL_FORM_TABS = { account: "konta", domain: "domeny", rule: "przekazywanie", address: "przekazywanie" };

export function mailFormKey(kind) {
  return "mail-new-" + kind + "-" + mailStore().formSerial;
}

export function mailActiveForm(kind) {
  const open = mailStore().newForm;
  return open && open.kind === kind ? open : null;
}

/* Zamknięcie formularza tworzenia bez zapisu; wpisane dane wymagają zgody. */
export async function mailCloseForm(kind, force) {
  const store = mailStore();
  const form = store.forms[kind];
  if (!force && form && mailIsDirty(form)) {
    const ok = await confirmAction({ verb: "Odrzuć", title: "Odrzucić wpisane dane?", risk: { level: "niskie", reason: "Formularz nie został zapisany." }, reversible: { value: "no", note: "Wpisanych wartości nie da się odzyskać." }, danger: true });
    if (!ok) return;
  }
  if (form) mailResetForm(form);
  if (store.newForm && store.newForm.kind === kind) store.newForm = null;
  store.forms[kind] = null;
  mailRedraw();
}

/* Otwarcie formularza: na karcie, do której należy (z innej karty albo strony przechodzi pod jej adres). */
export function mailOpenForm(kind, extras) {
  const store = mailStore();
  const keep = store.newForm && store.newForm.kind === kind && !(extras && Object.keys(extras).length);
  if (!keep) {
    for (const other of Object.keys(store.forms)) if (store.forms[other]) mailResetForm(store.forms[other]);
    store.formSerial += 1;
    store.forms = {};
    store.newForm = Object.assign({ kind }, extras || {});
  }
  const tab = MAIL_FORM_TABS[kind];
  const here = app.trasa && app.trasa.widok === "poczta" ? mailTab(app.trasa.parametry.karta) : null;
  if (here === tab) {
    odswiezWidok();
    requestAnimationFrame(() => {
      const scope = '[data-form^="mail-new-' + kind + '-"]';
      const field = document.querySelector(scope + ' input:not([type="checkbox"]), ' + scope + " select");
      if (field) field.focus();
    });
  } else {
    location.hash = mailAddress(tab);
  }
}

/* Sekcja z formularzem tworzenia. spec: { kind, sections, values, label, title, confirmTitle, target (wartości → tekst), risk, reversible, successMessage, apply (wszystkie wartości, formularz), after (wynik) }. */
export function mailCreateForm(spec) {
  const store = mailStore();
  const key = mailFormKey(spec.kind);
  const form = ensureForm(key, spec.sections, spec.values);
  store.forms[spec.kind] = form;
  const options = {
    confirmTitle: spec.confirmTitle, target: spec.target ? spec.target(form.values) : null, risk: spec.risk, reversible: spec.reversible, successMessage: spec.successMessage,
    onApply: async () => {
      const result = await spec.apply(form.values, form);
      if (store.newForm && store.newForm.kind === spec.kind) store.newForm = null;
      store.forms[spec.kind] = null;
      if (spec.after) setTimeout(() => spec.after(result), 0);
    },
  };
  const close = h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "mail-form-close", klucz: "zamknij|" + spec.kind, opis: "Zamyka formularz bez zapisu.", onclick: () => mailCloseForm(spec.kind, false) }, "Zamknij");
  return section({ key: key + "-sekcja", title: spec.title, subtitle: spec.subtitle || null, actions: close },
    formView(form, { label: spec.label, onApply: () => applyForm(form, options) }), spec.extra || null, formActions(form, options));
}

/* Hasło pokazane raz po utworzeniu konta albo zmianie hasła; wpisanego przez użytkownika strona nie pokazuje. */
export function mailPasswordSection() {
  const store = mailStore();
  const info = store.password;
  if (!info) return null;
  const body = info.password
    ? [h("p", { klasa: "przyciszone", klucz: "opis" }, "Hasło widać tylko teraz. Skopiuj je i przekaż właścicielowi konta."),
      h("div", { klasa: "poczta-password-row", klucz: "wiersz" },
        h("input", { type: "text", readonly: true, klasa: "field-plikow poczta-password-value", "data-mail-password": "value", wartosc: info.password, "aria-label": "Nowe hasło konta " + info.address, spellcheck: "false", autocomplete: "off", onfocus: (e) => e.target.select() }),
        przyciskKopiuj(info.password, "kopiuj", "Kopiuje nowe hasło do schowka. Strona nie zapisuje go nigdzie indziej.", "Kopiuj hasło"))]
    : h("p", { klasa: "przyciszone", klucz: "wpisane" }, "Hasło, które wpisałeś, zostało ustawione na koncie. Strona go nie pokazuje ani nie zapisuje, a dziennik akcji nie zawiera haseł.");
  const actions = h("div", { klasa: "poczta-actions-row" },
    info.accountId ? h("a", { klasa: "button button-obrys button-maly", href: "#/poczta/konto/" + encodeURIComponent(info.accountId), "data-akcja": "mail-password-account", klucz: "konto", opis: "Otwiera stronę konta." }, "Otwórz konto") : null,
    h("button", { type: "button", klasa: "button button-maly", "data-akcja": "mail-password-done", klucz: "gotowe", opis: "Chowa hasło. Nie da się go potem odczytać.", onclick: () => { store.password = null; odswiezWidok(); } }, "Gotowe"));
  return section({ key: "mail-password", title: info.title, subtitle: info.address, actions }, body);
}

/* Przełącznik „Pokaż hasło” pod polem hasła formularza (pole zmienia typ na tekst, gdy hasło jest odsłonięte). */
export function mailRevealToggle() {
  const store = mailStore();
  return h("button", { type: "button", klasa: "link-akcji poczta-reveal", "data-akcja": "mail-reveal", klucz: "pokaz-haslo", "aria-pressed": store.showPassword ? "true" : "false",
    opis: store.showPassword ? "Ukrywa wpisywane hasło." : "Pokazuje wpisywane hasło, żeby sprawdzić, czy jest poprawne. Hasło będzie też widać w oknie potwierdzenia.",
    onclick: () => { store.showPassword = !store.showPassword; odswiezWidok(); } }, store.showPassword ? "Ukryj hasło" : "Pokaż hasło");
}

/* Pola hasła formularza przechodzą na tekst, gdy hasło jest odsłonięte. */
export function mailRevealSections(sections) {
  const reveal = mailStore().showPassword;
  return reveal ? sections.map((part) => Object.assign({}, part, { fields: part.fields.map((field) => (field.type === "password" ? Object.assign({}, field, { type: "text", mono: true }) : field)) })) : sections;
}
