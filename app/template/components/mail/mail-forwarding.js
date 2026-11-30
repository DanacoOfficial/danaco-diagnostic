// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { resourceView } from "../resource-state/resource-state.js";
import { section } from "../section/section.js";
import { mailBulkRules, mailBulkTargets, mailDeleteRule, mailDeleteTarget } from "./mail-actions.js";
import { mailChange, mailCloudflare, mailRefreshCloudflare, mailStore } from "./mail-api.js";
import { mailActiveForm, mailCreateForm, mailOpenForm } from "./mail-forms.js";
import {
  mailAddressRows, mailRuleDimensions, mailRuleFormSections, mailRuleRows, mailRuleText, mailTargetFieldId, mailTargetFormSections, mailVerifiedTargets, mailZoneRows, mailZones,
} from "./mail-model.js";

/* ---------- Poczta, karta „Przekazywanie” (Cloudflare): strefy, reguły na `data-table` + `filter-list`, adresy docelowe, formularze reguły i adresu ---------- */
function mailRuleStatePill(row) {
  return row.enabled ? plakietka("ok", "Włączona", "Reguła przekazuje pocztę.") : plakietka("neutralna", "Wyłączona", "Reguła nie działa.");
}

function mailZoneTable(zones) {
  return dataTable({
    key: "mail-zones", label: "Domeny w Cloudflare", rows: zones, rowLabel: (row) => row.name, emptyText: "Brak domen.",
    columns: [
      { id: "zone-name", label: "Domena", priority: 1, main: true, value: (row) => row.name },
      { id: "zone-routing", label: "Przekazywanie", priority: 1, value: (row) => row.routing, render: (row) => plakietka(row.level, row.routing, row.hint) },
      { id: "zone-rules", label: "Reguły", priority: 2, numeric: true, value: (row) => row.rules },
      { id: "zone-catch", label: "Pozostała poczta", priority: 3, value: (row) => row.catchAll },
    ],
  });
}

function mailRuleTable(visible) {
  return dataTable({
    key: "mail-rules", label: "Reguły przekazywania", rows: visible, defaultSort: "address", select: true, rowLabel: (row) => row.address, emptyText: "Brak reguł.",
    columns: [
      { id: "address", label: "Adres", priority: 1, sortable: true, main: true, value: (row) => row.address,
        render: (row) => h("span", { klasa: "poczta-cell-main" }, row.address, row.name ? h("span", { klasa: "przyciszone poczta-cell-note" }, row.name) : null) },
      { id: "target", label: "Dokąd", priority: 1, value: (row) => row.target },
      { id: "zone", label: "Domena", priority: 3, sortable: true, value: (row) => row.zoneName },
      { id: "state", label: "Stan", priority: 2, sortable: true, value: (row) => row.state, render: mailRuleStatePill },
    ],
    actions: (row) => ({ more: [{ id: "delete", label: "Usuń regułę…", danger: true, onclick: () => mailDeleteRule(row), opis: "Usuwa regułę przekazywania. Poczta na ten adres przestanie być przekazywana." }] }),
    bulk: (chosen) => h("button", { type: "button", klasa: "button button-niebezpieczny button-maly", "data-akcja": "mail-bulk-delete-rules", klucz: "zbiorcze|usun", opis: "Usuwa zaznaczone reguły jednym potwierdzeniem.", onclick: () => mailBulkRules(chosen) }, "Usuń…"),
  });
}

function mailTargetTable(rows) {
  return dataTable({
    key: "mail-targets", label: "Adresy docelowe przekazywania", rows, defaultSort: "email", select: true, rowLabel: (row) => row.email, emptyText: "Brak adresów docelowych.",
    columns: [
      { id: "email", label: "Adres", priority: 1, sortable: true, main: true, value: (row) => row.email },
      { id: "verified", label: "Stan", priority: 1, sortable: true, value: (row) => row.state,
        render: (row) => (row.verified ? plakietka("ok", "Potwierdzony", "Adres potwierdził odbiór i może być celem reguł.") : plakietka("uwaga", "Czeka na potwierdzenie", "Właściciel adresu musi kliknąć link z wiadomości od Cloudflare.")) },
    ],
    actions: (row) => ({ more: [{ id: "delete", label: "Usuń adres…", danger: true, onclick: () => mailDeleteTarget(row), opis: "Usuwa adres docelowy. Reguły, które go używają, przestaną przekazywać pocztę na ten adres." }] }),
    bulk: (chosen) => h("button", { type: "button", klasa: "button button-niebezpieczny button-maly", "data-akcja": "mail-bulk-delete-targets", klucz: "zbiorcze|usun", opis: "Usuwa zaznaczone adresy jednym potwierdzeniem.", onclick: () => mailBulkTargets(chosen) }, "Usuń…"),
  });
}

function mailRuleForm(cloudflare) {
  const open = mailActiveForm("rule");
  if (!open) return null;
  const zones = mailZones(cloudflare).filter((zone) => !zone.blad);
  if (!zones.length) return null;
  const existing = mailStore().forms.rule;
  const wanted = existing && zones.some((zone) => zone.id === existing.values.zone) ? existing.values.zone : (open.zone || zones[0].id);
  const zone = zones.find((candidate) => candidate.id === wanted) || zones[0];
  const targets = mailVerifiedTargets(cloudflare, zone);
  return mailCreateForm({
    kind: "rule", title: "Nowa reguła", label: "Nowa reguła przekazywania", sections: mailRuleFormSections(zones, targets), values: { zone: zone.id },
    confirmTitle: "Dodać regułę?", target: (values) => (values.local ? String(values.local).trim() + "@" + zone.nazwa : null),
    risk: { level: "srednie", reason: "Poczta na ten adres będzie przekazywana na wskazane adresy." }, reversible: { value: "yes", note: "Regułę można usunąć." }, successMessage: "Reguła przekazywania dodana.",
    apply: async (values) => {
      const chosen = targets.filter((target) => values[mailTargetFieldId(target)] === true).map((target) => target.email);
      await mailChange("cloudflare/regula-dodaj", { strefa_id: zone.id, adres: String(values.local).trim() + "@" + zone.nazwa, cele: chosen, nazwa: values.name ? String(values.name).trim() || null : null });
      mailRefreshCloudflare();
    },
  });
}

function mailTargetForm(cloudflare) {
  if (!mailActiveForm("address")) return null;
  const accountId = (mailZones(cloudflare).find((zone) => zone.konto_id) || {}).konto_id;
  return mailCreateForm({
    kind: "address", title: "Nowy adres docelowy", label: "Nowy adres docelowy przekazywania", sections: mailTargetFormSections(), values: {},
    confirmTitle: "Dodać adres docelowy?", target: (values) => (values.email ? String(values.email).trim() : null),
    risk: { level: "niskie", reason: "Cloudflare wyśle na ten adres link potwierdzający." }, reversible: { value: "yes", note: "Adres można usunąć." },
    successMessage: "Cloudflare wysłał link potwierdzający. Reguły mogą używać adresu po potwierdzeniu.",
    apply: async (values) => {
      if (!accountId) throw new Error("Brak domeny w Cloudflare, do której można przypisać adres");
      await mailChange("cloudflare/adres-dodaj", { konto_id: accountId, email: String(values.email).trim() });
      mailRefreshCloudflare();
    },
  });
}

function mailForwardingContent(cloudflare) {
  if (!cloudflare.dostepny) return komunikat("uwaga", cloudflare.powod || "Przekazywanie poczty w Cloudflare jest niedostępne.");
  if (!mailZones(cloudflare).length) return pustyKomunikat("Token Cloudflare nie widzi żadnej strefy.", "info");
  const rules = mailRuleRows(cloudflare);
  const targets = mailAddressRows(cloudflare);
  return [
    section({ key: "mail-strefy", title: "Domeny", subtitle: "Domeny bez własnych skrzynek, których pocztę przekazuje Cloudflare." }, mailZoneTable(mailZoneRows(cloudflare))),
    section({ key: "mail-reguly", title: "Reguły", subtitle: "Adres w domenie i adresy, na które trafia jego poczta." },
      filterList({ key: "mail-rules", label: "Filtry reguł", items: rules, text: mailRuleText, dimensions: mailRuleDimensions(cloudflare), step: 25, emptyText: "Ta domena nie ma jeszcze reguł przekazywania.", render: (visible) => mailRuleTable(visible) })),
    section({ key: "mail-adresy", title: "Adresy docelowe", subtitle: "Reguły mogą przekazywać pocztę tylko na potwierdzone adresy." }, mailTargetTable(targets)),
  ];
}

/* Zawartość karty „Przekazywanie”: formularze reguły i adresu oraz strefy, reguły i adresy z Cloudflare. */
export function mailForwardingTab() {
  const resource = mailCloudflare();
  const data = resource.data;
  return [
    data && data.dostepny ? mailRuleForm(data) : null,
    data && data.dostepny ? mailTargetForm(data) : null,
    resourceView(resource, {
      key: "mail-cloudflare", what: "reguły przekazywania", emptyWhat: "stref Cloudflare", height: 240, render: (cloudflare) => mailForwardingContent(cloudflare),
    }),
  ].filter(Boolean);
}

export function mailForwardingActions(data) {
  const ready = !!(data && data.dostepny && mailZones(data).some((zone) => !zone.blad));
  return {
    rule: { id: "add-rule", label: "Dodaj regułę", disabled: !ready, reason: "Najpierw musi być dostępna domena w Cloudflare.", opis: "Otwiera formularz nowej reguły przekazywania.", onclick: () => mailOpenForm("rule") },
    address: { id: "add-address", label: "Dodaj adres docelowy", disabled: !ready, reason: "Najpierw musi być dostępna domena w Cloudflare.", opis: "Otwiera formularz nowego adresu docelowego.", onclick: () => mailOpenForm("address") },
  };
}
