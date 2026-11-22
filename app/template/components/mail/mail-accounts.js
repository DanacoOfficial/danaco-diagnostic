// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { bajty, dataGodzina, ilosc } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { factList } from "../fact-list/fact-list.js";
import { plakietka } from "../badge/badge.js";
import { resourceView } from "../resource-state/resource-state.js";
import { mailBulkAccounts, mailDeleteAccount, mailToggleAccount } from "./mail-actions.js";
import { mailChange, mailOverview, mailRefreshOverview, mailStore } from "./mail-api.js";
import { mailActiveForm, mailCreateForm, mailOpenForm, mailPasswordSection, mailRevealSections, mailRevealToggle } from "./mail-forms.js";
import {
  MAIL_ACCOUNT_STATES, MAIL_STATE_HINTS, MAIL_STATE_LEVELS, mailAccountAddress, mailAccountDimensions, mailAccountFormSections, mailAccountRows, mailAccountText, mailDomainAddress,
  mailMailboxAddress, mibToBytes,
} from "./mail-model.js";

/* ---------- Poczta, karta „Konta”: lista kont na `data-table` + `filter-list` (stan, domena, rozmiar, szukaj), zaznaczanie z działaniami zbiorczymi ---------- */
const MAIL_STATE_NAMES = Object.fromEntries(MAIL_ACCOUNT_STATES);

export function mailStatePill(state) {
  return plakietka(MAIL_STATE_LEVELS[state], MAIL_STATE_NAMES[state], MAIL_STATE_HINTS[state]);
}

export function mailSizeText(row) {
  return row.limit ? bajty(row.size) + " z " + bajty(row.limit) + " (" + row.usage + "%)" : bajty(row.size);
}

function mailAccountFacts(row) {
  return factList({ key: "konto-" + row.id, label: "Szczegóły konta " + row.address, items: [
    { id: "description", label: "Opis", value: row.description || null },
    { id: "aliases", label: "Aliasy", value: row.aliases.length ? row.aliases.map((alias) => alias.adres + (alias.wlaczony ? "" : " (wyłączony)")).join(", ") : null, hint: row.aliases.length ? ilosc(row.aliases.length, "alias", "aliasy", "aliasów") : null },
    { id: "domain", label: "Domena", value: row.domainName, href: mailDomainAddress(row.domainId), linkLabel: "Rekordy DNS" },
    { id: "created", label: "Utworzone", value: dataGodzina(row.created) || null },
  ] });
}

function mailAccountActions(row) {
  const guard = row.admin ? { disabled: true, reason: "To konto administracyjne: zmieniaj je na jego stronie, po przeczytaniu ostrzeżenia." } : {};
  return {
    main: { label: "Skrzynka", icon: "strzalka", href: mailMailboxAddress(row.id), opis: "Pokazuje wiadomości z tej skrzynki, tylko do odczytu." },
    more: [
      { id: "settings", label: "Ustawienia konta", href: mailAccountAddress(row.id), opis: "Otwiera stronę konta: limit, hasło i aliasy." },
      Object.assign({ id: "toggle", label: row.disabled ? "Włącz konto…" : "Wyłącz konto…", onclick: () => mailToggleAccount(row) }, guard),
      Object.assign({ id: "delete", label: "Usuń konto…", danger: true, onclick: () => mailDeleteAccount(row) }, guard),
    ],
  };
}

function mailAccountTable(visible) {
  return dataTable({
    key: "mail-accounts", label: "Konta pocztowe", rows: visible, defaultSort: "address", select: true, rowLabel: (row) => row.address, emptyText: "Brak kont.",
    columns: [
      { id: "address", label: "Adres", priority: 1, sortable: true, main: true, value: (row) => row.address,
        render: (row) => h("span", { klasa: "poczta-cell-main" }, h("a", { klasa: "poczta-cell-link", href: mailAccountAddress(row.id), opis: "Otwiera stronę konta: limit, hasło i aliasy." }, row.address),
          row.description ? h("span", { klasa: "przyciszone poczta-cell-note" }, row.description) : null) },
      { id: "domain", label: "Domena", priority: 3, sortable: true, value: (row) => row.domainName },
      { id: "size", label: "Zajęte", priority: 2, sortable: true, numeric: true, value: (row) => row.size, render: (row) => mailSizeText(row) },
      { id: "aliases", label: "Aliasy", priority: 4, sortable: true, numeric: true, value: (row) => row.aliases.length, render: (row) => (row.aliases.length ? ilosc(row.aliases.length, "alias", "aliasy", "aliasów") : "—") },
      { id: "state", label: "Stan", priority: 1, sortable: true, value: (row) => row.state, render: (row) => mailStatePill(row.state) },
    ],
    actions: mailAccountActions,
    bulk: (chosen) => [
      h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "mail-bulk-disable", klucz: "zbiorcze|wylacz", opis: "Wyłącza zaznaczone konta jednym potwierdzeniem; konto administracyjne jest pominięte.", onclick: () => mailBulkAccounts("disable", chosen) }, "Wyłącz…"),
      h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "mail-bulk-enable", klucz: "zbiorcze|wlacz", opis: "Włącza zaznaczone konta jednym potwierdzeniem.", onclick: () => mailBulkAccounts("enable", chosen) }, "Włącz…"),
      h("button", { type: "button", klasa: "button button-niebezpieczny button-maly", "data-akcja": "mail-bulk-delete", klucz: "zbiorcze|usun", opis: "Usuwa zaznaczone konta jednym potwierdzeniem; konto administracyjne jest pominięte.", onclick: () => mailBulkAccounts("delete", chosen) }, "Usuń…"),
    ],
    expand: { what: "szczegóły konta", height: 120, load: (row) => Promise.resolve(row), render: (row) => mailAccountFacts(row) },
  });
}

function mailAccountsList(domains) {
  const rows = mailAccountRows(domains);
  return filterList({
    key: "mail-accounts", label: "Filtry kont", items: rows, text: mailAccountText, dimensions: mailAccountDimensions(domains), step: 25, emptyText: "Brak kont.",
    render: (visible) => mailAccountTable(visible),
  });
}

function mailAccountForm(domains) {
  const open = mailActiveForm("account");
  if (!open) return null;
  const store = mailStore();
  const first = domains.length ? domains[0].id : "";
  return mailCreateForm({
    kind: "account", title: "Nowe konto", label: "Nowe konto pocztowe", sections: mailRevealSections(mailAccountFormSections(domains)),
    values: { domain: open.domain && domains.some((domain) => domain.id === open.domain) ? open.domain : first },
    confirmTitle: "Utworzyć konto?", target: (values) => (values.name ? String(values.name).trim() + "@" + ((domains.find((domain) => domain.id === values.domain) || {}).nazwa || "") : null),
    risk: { level: "niskie", reason: "Powstaje nowa skrzynka; dotychczasowe konta się nie zmieniają." }, reversible: { value: "yes", note: "Konto można usunąć." }, successMessage: "Konto utworzone.",
    apply: async (values) => {
      const data = await mailChange("konto-utworz", {
        nazwa: String(values.name).trim(), domena_id: values.domain, opis: values.description ? String(values.description).trim() || null : null, limit_b: mibToBytes(values.limit), haslo: values.password || null,
      });
      store.password = { title: "Konto utworzone", address: data.adres, password: data.haslo, accountId: data.id };
      mailRefreshOverview();
    },
    extra: mailRevealToggle(),
  });
}

/* Zawartość karty „Konta”: jednorazowe hasło, formularz nowego konta i lista. */
export function mailAccountsTab() {
  const overview = mailOverview();
  const domains = overview.data || [];
  return [
    mailPasswordSection(),
    mailAccountForm(domains),
    resourceView(overview, {
      key: "mail-konta", what: "listę domen i kont", emptyWhat: "domen", height: 240, render: (data) => mailAccountsList(data),
      nextStep: { label: "Dodaj domenę", onclick: () => mailOpenForm("domain") },
    }),
  ].filter(Boolean);
}
