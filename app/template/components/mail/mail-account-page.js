// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { dataGodzina, ilosc } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { topicLabelOfState } from "../../common/route-registry.js";
import { ensureForm } from "../../common/form-model.js";
import { moznaZmieniacSerwery } from "../server-addition/server-addition.js";
import { dataTable } from "../data-table/data-table.js";
import { factList } from "../fact-list/fact-list.js";
import { komunikat } from "../message/message.js";
import { resourceView } from "../resource-state/resource-state.js";
import { section } from "../section/section.js";
import { formView } from "../form/form.js";
import { applyForm, formActions } from "../form-actions/form-actions.js";
import { mailBulkAliases, mailDeleteAccount, mailDeleteAlias, mailGeneratePassword, mailToggleAccount } from "./mail-actions.js";
import { mailChange, mailOverview, mailRefreshOverview, mailStore } from "./mail-api.js";
import { mailPasswordSection, mailRevealSections, mailRevealToggle } from "./mail-forms.js";
import { mailSizeText } from "./mail-accounts.js";
import {
  MAIL_ACCOUNT_TABS, MAIL_OFFLINE, MAIL_STATE_HINTS, MAIL_STATE_LEVELS, MAIL_ACCOUNT_STATES, bytesToMib, mailAccountAddress, mailChangedIds, mailAccountById, mailAccountTab, mailAddress, mailAliasFormSections,
  mailDomainAddress, mailMailboxAddress, mailSettingsFormSections, mibToBytes,
} from "./mail-model.js";

/* ---------- Poczta, strona konta (#/poczta/konto/<id>): karty „Ustawienia” i „Aliasy”, formularze na `form`, czynności przez okno potwierdzenia ---------- */
const MAIL_ADMIN_NOTICE = "To konto administracyjne serwera pocztowego, którego używa diagnostyka. Zmiana jego hasła, wyłączenie albo usunięcie odetnie diagnostykę od serwera pocztowego: strona Poczta przestanie działać, dopóki konta nie naprawisz w konsoli serwera pocztowego.";
const MAIL_STATE_NAME = Object.fromEntries(MAIL_ACCOUNT_STATES);

function mailAccountFactsSection(row) {
  const toggle = h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "mail-toggle-account", klucz: "przelacz",
    opis: row.disabled ? "Pozwala znowu logować się na to konto." : "Blokuje logowanie na to konto. Poczta nadal dochodzi, a konto można włączyć z powrotem.", onclick: () => mailToggleAccount(row) }, row.disabled ? "Włącz konto…" : "Wyłącz konto…");
  return section({ key: "mail-konto-fakty", title: "Podsumowanie", actions: toggle },
    factList({ key: "konto-" + row.id, label: "Fakty o koncie " + row.address, items: [
      { id: "address", label: "Adres", value: row.address, mono: true, copy: true },
      { id: "description", label: "Opis", value: row.description || null },
      { id: "domain", label: "Domena", value: row.domainName, href: mailDomainAddress(row.domainId), linkLabel: "Rekordy DNS" },
      { id: "size", label: "Zajęte", value: mailSizeText(row) },
      { id: "state", label: "Stan", value: row.disabled ? "Nie może się logować; poczta nadal dochodzi." : "Może się logować i odbierać pocztę.", state: { level: MAIL_STATE_LEVELS[row.state], text: MAIL_STATE_NAME[row.state], hint: MAIL_STATE_HINTS[row.state] } },
      { id: "aliases", label: "Aliasy", value: ilosc(row.aliases.length, "alias", "aliasy", "aliasów") },
      { id: "created", label: "Utworzone", value: dataGodzina(row.created) || null },
    ] }));
}

function mailSettingsSection(row) {
  const key = "mail-settings-" + row.id;
  const form = ensureForm(key, mailRevealSections(mailSettingsFormSections()), { limit: bytesToMib(row.limit), password: "" });
  const store = mailStore();
  const passwordChanged = mailChangedIds(form).includes("password");
  const options = {
    target: row.address, confirmTitle: "Zapisać ustawienia konta?", successMessage: "Ustawienia konta zapisane.",
    risk: row.admin ? { level: "wysokie", reason: MAIL_ADMIN_NOTICE } : (passwordChanged ? { level: "srednie", reason: "Dotychczasowe hasło przestaje działać." } : { level: "niskie", reason: "Zmiana dotyczy tylko limitu skrzynki." }),
    reversible: passwordChanged ? { value: "partly", note: "Limit można zmienić z powrotem; poprzedniego hasła nie da się przywrócić." } : { value: "yes", note: "Limit można zmienić z powrotem." },
    onApply: async (changed) => {
      if (Object.prototype.hasOwnProperty.call(changed, "limit")) {
        const limit = mibToBytes(changed.limit);
        if (Number.isNaN(limit)) throw new Error("Limit musi być liczbą większą od zera");
        await mailChange("konto-limit", { id: row.id, limit_b: limit });
      }
      if (changed.password) {
        const data = await mailChange("konto-haslo", { id: row.id, haslo: changed.password });
        store.password = { title: "Hasło zmienione", address: data.adres, password: data.haslo, accountId: null };
        form.values.password = "";
      }
      mailRefreshOverview();
    },
  };
  return section({ key: "mail-konto-ustawienia", title: "Ustawienia", subtitle: "Limit skrzynki i hasło. Zapis pokaże podgląd zmian do potwierdzenia." },
    formView(form, { label: "Ustawienia konta " + row.address, onApply: () => applyForm(form, options) }), mailRevealToggle(), formActions(form, options));
}

function mailAliasRows(row) {
  return row.aliases.map((alias) => ({ id: alias.adres, address: alias.adres, enabled: alias.wlaczony !== false, alias }));
}

function mailAliasTable(row) {
  return dataTable({
    key: "mail-aliases", label: "Aliasy konta " + row.address, rows: mailAliasRows(row), defaultSort: "alias", select: true, rowLabel: (item) => item.address, emptyText: "To konto nie ma aliasów.",
    columns: [
      { id: "alias", label: "Alias", priority: 1, sortable: true, main: true, value: (item) => item.address },
      { id: "enabled", label: "Stan", priority: 2, sortable: true, value: (item) => (item.enabled ? "włączony" : "wyłączony"), render: (item) => (item.enabled ? "Włączony" : "Wyłączony") },
    ],
    actions: (item) => ({ more: [{ id: "delete", label: "Usuń alias…", danger: true, onclick: () => mailDeleteAlias(row, item.alias), opis: "Usuwa alias " + item.address + ". Poczta wysłana na ten adres przestanie dochodzić." }] }),
    bulk: (chosen) => h("button", { type: "button", klasa: "button button-niebezpieczny button-maly", "data-akcja": "mail-bulk-delete-aliases", klucz: "zbiorcze|usun", opis: "Usuwa zaznaczone aliasy jednym potwierdzeniem.", onclick: () => mailBulkAliases(row, chosen.map((item) => item.alias)) }, "Usuń…"),
  });
}

function mailAliasFormSection(row, domains) {
  const key = "mail-alias-" + row.id;
  const form = ensureForm(key, mailAliasFormSections(domains), { domain: row.domainId });
  const options = {
    target: row.address, confirmTitle: "Dodać alias?", successMessage: "Alias dodany.",
    risk: { level: "niskie", reason: "Poczta wysłana na nowy adres będzie trafiać do tej skrzynki." }, reversible: { value: "yes", note: "Alias można usunąć." },
    onApply: async (changed) => {
      const name = String(form.values.name).trim();
      await mailChange("alias-dodaj", { id: row.id, nazwa: name, domena_id: form.values.domain });
      form.values.name = "";
      mailRefreshOverview();
    },
  };
  return section({ key: "mail-konto-nowy-alias", title: "Nowy alias", subtitle: "Drugi adres, z którego poczta trafia do tej skrzynki." },
    formView(form, { label: "Nowy alias konta " + row.address, onApply: () => applyForm(form, options) }), formActions(form, options));
}

function mailAccountTabs(row, active) {
  return {
    label: "Karty konta " + row.address, active,
    items: MAIL_ACCOUNT_TABS.map((tab) => ({ id: tab.id, label: tab.label, address: mailAccountAddress(row.id, tab.id), count: tab.id === "aliasy" ? row.aliases.length : null })),
  };
}

function mailMissingAccount(overview) {
  if (overview.data && (overview.state === "ready" || overview.state === "empty")) {
    return komunikat("info", "Nie ma takiego konta. Mogło zostać usunięte.", h("p", null, h("a", { href: mailAddress() }, "Wróć do poczty")));
  }
  return resourceView(overview, { key: "mail-konto-ladowanie", what: "konto", emptyWhat: "kont", height: 160, render: () => null });
}

export function mailAccountPage(t) {
  const base = { tytul: "Konto pocztowe", kicker: topicLabelOfState(t), h1: "Konto pocztowe", lead: null };
  if (!moznaZmieniacSerwery()) return Object.assign(base, { tresc: [komunikat("info", MAIL_OFFLINE)] });
  const overview = mailOverview();
  const row = overview.data ? mailAccountById(overview.data, t.id) : null;
  const shell = { refresh: () => overview.reload(), freshness: { at: overview.fetchedAt, source: "manual", connected: moznaZmieniacSerwery() } };
  if (!row) return Object.assign(base, shell, { tresc: [mailMissingAccount(overview)] });
  const tab = mailAccountTab(t.parametry ? t.parametry.karta : null);
  const content = tab === "aliasy"
    ? [section({ key: "mail-konto-aliasy", title: "Aliasy", subtitle: "Dodatkowe adresy tej skrzynki." }, mailAliasTable(row)), mailAliasFormSection(row, overview.data)]
    : [row.admin ? komunikat("krytyczne", MAIL_ADMIN_NOTICE) : null, mailPasswordSection(), mailAccountFactsSection(row), mailSettingsSection(row)];
  return Object.assign(base, shell, {
    tytul: row.address, h1: row.address, h1Dlugi: true, tabs: mailAccountTabs(row, tab),
    actions: {
      main: { id: "open-mailbox", label: "Otwórz skrzynkę", href: mailMailboxAddress(row.id), opis: "Pokazuje wiadomości z tej skrzynki, tylko do odczytu." },
      more: [
        { id: "generate-password", label: "Wygeneruj hasło…", onclick: () => mailGeneratePassword(row), opis: "Ustawia losowe hasło i pokazuje je raz do skopiowania. Dotychczasowe hasło przestaje działać." },
        { id: "delete-account", label: "Usuń konto…", danger: true, onclick: () => mailDeleteAccount(row, () => { location.hash = mailAddress(); }), opis: "Usuwa konto razem z wiadomościami. Przed usunięciem poprosi o potwierdzenie." },
      ],
    },
    tresc: content.filter(Boolean),
  });
}
