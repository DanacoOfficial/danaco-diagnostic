// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { ilosc } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { topicLabelOfState } from "../../common/route-registry.js";
import { moznaZmieniacSerwery } from "../server-addition/server-addition.js";
import { dataTable } from "../data-table/data-table.js";
import { factList } from "../fact-list/fact-list.js";
import { filterList } from "../filter-list/filter-list.js";
import { komunikat } from "../message/message.js";
import { przyciskKopiuj } from "../button/button.js";
import { resourceView } from "../resource-state/resource-state.js";
import { section } from "../section/section.js";
import { mailDeleteDomain } from "./mail-actions.js";
import { mailDns, mailOverview } from "./mail-api.js";
import { mailOpenForm } from "./mail-forms.js";
import { MAIL_OFFLINE, mailAddress, mailDomainById, mailFilteredAddress } from "./mail-model.js";

/* ---------- Poczta, strona domeny (#/poczta/domena/<id>): rekordy DNS na `data-table` + `filter-list`, fakty, usunięcie pustej domeny ---------- */
const MAIL_DNS_KINDS = [["mx", "Odbiór poczty (MX)"], ["spf", "Nadawcy (SPF)"], ["dkim", "Podpis (DKIM)"], ["dmarc", "Polityka (DMARC)"], ["dane", "Szyfrowanie połączeń (TLSA)"], ["usluga", "Adresy usług (SRV)"], ["inne", "Pozostałe"]];
const MAIL_DNS_MISSING = { mx: "MX", spf: "SPF", dkim: "DKIM", dmarc: "DMARC" };

function mailDnsRows(data) {
  const known = new Set(MAIL_DNS_KINDS.map(([kind]) => kind));
  return (Array.isArray(data.rekordy) ? data.rekordy : []).map((record, index) => {
    const kind = known.has(record.rodzaj) ? record.rodzaj : "inne";
    return { id: "r" + index, kind, type: record.typ, name: record.nazwa, value: record.wartosc };
  });
}

function mailDnsTable(visible) {
  return dataTable({
    key: "mail-dns", label: "Rekordy DNS", rows: visible, rowLabel: (row) => row.type + " " + row.name, emptyText: "Brak rekordów.",
    columns: [
      { id: "type", label: "Typ", priority: 1, sortable: true, value: (row) => row.type },
      { id: "name", label: "Nazwa", priority: 1, sortable: true, main: true, value: (row) => row.name, render: (row) => h("span", { klasa: "mono window-mono poczta-dns-name" }, row.name) },
      { id: "value", label: "Wartość", priority: 1, value: (row) => row.value,
        render: (row) => h("span", { klasa: "poczta-dns-value" }, h("span", { klasa: "mono window-mono" }, row.value), przyciskKopiuj(row.value, "kopiuj|" + row.id, "Kopiuje wartość rekordu do schowka.", "Kopiuj wartość rekordu " + row.type)) },
    ],
  });
}

function mailDnsContent(data) {
  const rows = mailDnsRows(data);
  const missing = (Array.isArray(data.brakuje) ? data.brakuje : []).map((kind) => MAIL_DNS_MISSING[kind] || kind);
  const present = MAIL_DNS_KINDS.filter(([kind]) => rows.some((row) => row.kind === kind));
  return [
    missing.length ? komunikat("uwaga", "Serwer pocztowy nie podaje rekordów: " + missing.join(", ") + ". Dopisz je w konsoli serwera.") : null,
    rows.length
      ? filterList({
        key: "mail-dns", label: "Filtry rekordów", items: rows, text: (row) => [row.type, row.name, row.value].join(" "), step: 25, emptyText: "Brak rekordów.",
        dimensions: [{ id: "rodzaj", label: "Rodzaj", value: (row) => row.kind, options: present.map(([value, label]) => ({ value, label })) }],
        render: (visible) => mailDnsTable(visible),
      })
      : null,
  ];
}

export function mailDomainPage(t) {
  const base = { tytul: "Domena pocztowa", kicker: topicLabelOfState(t), h1: "Domena pocztowa", lead: null };
  if (!moznaZmieniacSerwery()) return Object.assign(base, { tresc: [komunikat("info", MAIL_OFFLINE)] });
  const overview = mailOverview();
  const row = overview.data ? mailDomainById(overview.data, t.id) : null;
  if (!row) {
    return Object.assign(base, {
      refresh: () => overview.reload(), freshness: { at: overview.fetchedAt, source: "manual", connected: true },
      tresc: [overview.data && (overview.state === "ready" || overview.state === "empty") ? komunikat("info", "Nie ma takiej domeny.", h("p", null, h("a", { href: mailAddress("domeny") }, "Wróć do poczty")))
        : resourceView(overview, { key: "mail-domena-ladowanie", what: "domenę", emptyWhat: "domen", height: 160, render: () => null })],
    });
  }
  const dns = mailDns(row.id);
  return Object.assign(base, {
    tytul: row.name, h1: row.name, h1Dlugi: true, refresh: () => { overview.reload(); dns.reload(); }, freshness: { at: dns.fetchedAt || overview.fetchedAt, source: "manual", connected: true },
    actions: {
      main: { id: "add-account", label: "Dodaj konto", ikona: "plus", opis: "Otwiera formularz nowego konta w tej domenie.", onclick: () => mailOpenForm("account", { domain: row.id }) },
      more: [{ id: "delete-domain", label: "Usuń domenę…", danger: true, disabled: row.accountCount > 0, reason: "Domena ma jeszcze " + ilosc(row.accountCount, "konto", "konta", "kont") + ". Usuń je najpierw.",
        onclick: () => mailDeleteDomain(row, () => { location.hash = mailAddress("domeny"); }), opis: "Usuwa pustą domenę. Przed usunięciem poprosi o potwierdzenie." }],
    },
    tresc: [
      section({ key: "mail-domena-fakty", title: "Podsumowanie" }, factList({ key: "domena-" + row.id, label: "Fakty o domenie " + row.name, items: [
        { id: "name", label: "Domena", value: row.name, mono: true, copy: true },
        { id: "description", label: "Opis", value: row.description || null },
        { id: "accounts", label: "Konta", value: ilosc(row.accountCount, "konto", "konta", "kont"), href: row.accountCount ? mailFilteredAddress("konta", "domena", row.id) : null, linkLabel: "Pokaż konta" },
        { id: "state", label: "Stan", value: row.enabled ? "Przyjmuje pocztę." : "Nie przyjmuje poczty.", state: { level: row.enabled ? "ok" : "uwaga", text: row.enabled ? "Włączona" : "Wyłączona" } },
      ] })),
      section({ key: "mail-domena-dns", title: "Rekordy DNS", subtitle: "Ustaw u dostawcy domeny. Strona niczego tam nie zmienia." },
        resourceView(dns, { key: "mail-dns-zasob", what: "rekordy DNS", emptyWhat: "rekordów DNS", height: 240, render: mailDnsContent })),
    ],
  });
}
