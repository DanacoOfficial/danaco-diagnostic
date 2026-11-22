// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { bajty, ilosc } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { factList } from "../fact-list/fact-list.js";
import { plakietka } from "../badge/badge.js";
import { resourceView } from "../resource-state/resource-state.js";
import { mailBulkDomains, mailDeleteDomain } from "./mail-actions.js";
import { mailChange, mailOverview, mailRefreshOverview } from "./mail-api.js";
import { mailActiveForm, mailCreateForm, mailOpenForm } from "./mail-forms.js";
import { mailDomainAddress, mailDomainDimensions, mailDomainFormSections, mailDomainRows, mailDomainText, mailFilteredAddress } from "./mail-model.js";

/* ---------- Poczta, karta „Domeny”: lista domen na `data-table` + `filter-list` (stan, konta, rozmiar, szukaj), usuwanie pustych domen zbiorczo ---------- */
export function mailDomainPill(row) {
  return row.enabled ? plakietka("ok", "Włączona", "Domena przyjmuje pocztę.") : plakietka("uwaga", "Wyłączona", "Domena nie przyjmuje poczty.");
}

function mailDomainFacts(row) {
  return factList({ key: "domena-" + row.id, label: "Szczegóły domeny " + row.name, items: [
    { id: "description", label: "Opis", value: row.description || null },
    { id: "accounts", label: "Konta", value: ilosc(row.accountCount, "konto", "konta", "kont"), href: row.accountCount ? mailFilteredAddress("konta", "domena", row.id) : null, linkLabel: "Pokaż konta" },
    { id: "aliases", label: "Aliasy", value: ilosc(row.aliasCount, "alias", "aliasy", "aliasów") },
    { id: "size", label: "Zajęte", value: bajty(row.size) },
  ] });
}

function mailDomainActions(row) {
  return {
    main: { label: "Rekordy DNS", icon: "strzalka", href: mailDomainAddress(row.id), opis: "Pokazuje rekordy DNS (MX, SPF, DKIM, DMARC), które trzeba ustawić u dostawcy domeny." },
    more: [
      { id: "add-account", label: "Dodaj konto…", onclick: () => mailOpenForm("account", { domain: row.id }), opis: "Otwiera formularz nowego konta w tej domenie." },
      Object.assign({ id: "accounts", label: "Pokaż konta", disabled: !row.accountCount, reason: "Domena nie ma jeszcze kont." }, row.accountCount ? { href: mailFilteredAddress("konta", "domena", row.id) } : {}),
      { id: "delete", label: "Usuń domenę…", danger: true, disabled: row.accountCount > 0, reason: "Domena ma jeszcze " + ilosc(row.accountCount, "konto", "konta", "kont") + ". Usuń je najpierw.", onclick: () => mailDeleteDomain(row) },
    ],
  };
}

function mailDomainTable(visible) {
  return dataTable({
    key: "mail-domains", label: "Domeny pocztowe", rows: visible, defaultSort: "name", select: true, rowLabel: (row) => row.name, emptyText: "Brak domen.",
    columns: [
      { id: "name", label: "Domena", priority: 1, sortable: true, main: true, value: (row) => row.name,
        render: (row) => h("span", { klasa: "poczta-cell-main" }, h("a", { klasa: "poczta-cell-link", href: mailDomainAddress(row.id), opis: "Otwiera stronę domeny: rekordy DNS i usunięcie." }, row.name),
          row.description ? h("span", { klasa: "przyciszone poczta-cell-note" }, row.description) : null) },
      { id: "accounts", label: "Konta", priority: 2, sortable: true, numeric: true, value: (row) => row.accountCount, render: (row) => String(row.accountCount) },
      { id: "size", label: "Zajęte", priority: 3, sortable: true, numeric: true, value: (row) => row.size, render: (row) => bajty(row.size) },
      { id: "state", label: "Stan", priority: 1, sortable: true, value: (row) => row.state, render: mailDomainPill },
    ],
    actions: mailDomainActions,
    bulk: (chosen) => h("button", { type: "button", klasa: "button button-niebezpieczny button-maly", "data-akcja": "mail-bulk-delete-domains", klucz: "zbiorcze|usun",
      opis: "Usuwa zaznaczone domeny jednym potwierdzeniem; domeny z kontami są pominięte.", onclick: () => mailBulkDomains(chosen) }, "Usuń…"),
    expand: { what: "szczegóły domeny", height: 120, load: (row) => Promise.resolve(row), render: (row) => mailDomainFacts(row) },
  });
}

function mailDomainsList(domains) {
  return filterList({
    key: "mail-domains", label: "Filtry domen", items: mailDomainRows(domains), text: mailDomainText, dimensions: mailDomainDimensions(), step: 25, emptyText: "Brak domen.",
    render: (visible) => mailDomainTable(visible),
  });
}

function mailDomainForm() {
  if (!mailActiveForm("domain")) return null;
  return mailCreateForm({
    kind: "domain", title: "Nowa domena", label: "Nowa domena pocztowa", sections: mailDomainFormSections(), values: {},
    confirmTitle: "Dodać domenę?", target: (values) => (values.name ? String(values.name).trim().toLowerCase() : null),
    risk: { level: "niskie", reason: "Domena trafia na serwer pocztowy. Rekordów DNS nie zmieniamy: pokażemy, które trzeba ustawić." }, reversible: { value: "yes", note: "Pustą domenę można usunąć." },
    successMessage: "Domena dodana. Ustaw jej rekordy DNS na stronie domeny.",
    apply: async (values) => {
      const data = await mailChange("domena-dodaj", { nazwa: String(values.name).trim(), opis: values.description ? String(values.description).trim() || null : null });
      mailRefreshOverview();
      return data;
    },
    after: (data) => { location.hash = mailDomainAddress(data.id); },
  });
}

/* Zawartość karty „Domeny”: formularz nowej domeny i lista. */
export function mailDomainsTab() {
  const overview = mailOverview();
  return [
    mailDomainForm(),
    resourceView(overview, {
      key: "mail-domeny", what: "listę domen i kont", emptyWhat: "domen", height: 240, render: (data) => mailDomainsList(data),
      nextStep: { label: "Dodaj domenę", onclick: () => mailOpenForm("domain") },
    }),
  ].filter(Boolean);
}
