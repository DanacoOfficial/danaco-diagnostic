// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { czasZWiekiem } from "../../common/elements-config.js";
import { h } from "../../common/dom-tree.js";
import { dataTable } from "../data-table/data-table.js";
import { factList } from "../fact-list/fact-list.js";
import { section } from "../section/section.js";
import { printerConfirm, printerPasswordContext } from "./printer-actions.js";
import { printerData, printerEnsure, printerFreshness, printerReload } from "./printer-data.js";
import { PRINTER_PROTOCOLS, printerLockedPages } from "./printer-model.js";
import { printerBadge, printerCardAddress } from "./printer-ui.js";

/* ---------- Bezpieczeństwo (karta „haslo”): hasło administratora, strony chronione (tylko odczyt) i protokoły, którymi usługa łączy się z drukarką ----------
   Zmiana hasła jest w menu „Więcej ▾” szkieletu (czerwona), przez okno potwierdzenia; panel nigdy nie pokazuje ani nie przyjmuje hasła. */
function printerPasswordFacts(data) {
  const d = data && typeof data === "object" ? data : {};
  const items = [
    { id: "haslo", label: "Hasło w sekretach", value: d.set === true ? printerBadge("ok", "Ustawione", "Usługa ma zapisane hasło administratora.") : printerBadge("uwaga", "Brak", "Usługa nie ma jeszcze zapisanego hasła administratora.") },
    { id: "zmiana", label: "Ostatnia zmiana", value: czasZWiekiem(d.changed_at) || "nieznana" },
  ];
  if (d.last_login_at) items.push({ id: "logowanie", label: "Ostatnie logowanie usługi", value: czasZWiekiem(d.last_login_at) });
  if (Number.isFinite(d.failed_logins)) items.push({ id: "nieudane", label: "Nieudane logowania", value: String(d.failed_logins), state: d.failed_logins > 0 ? { level: "uwaga", text: "Do sprawdzenia" } : { level: "ok", text: "Brak" } });
  if (d.blocked_until) items.push({ id: "blokada", label: "Blokada logowania do", value: czasZWiekiem(d.blocked_until), state: { level: "uwaga", text: "Zablokowane" } });
  return items;
}

function printerPasswordSection() {
  return section({
    key: "bezpieczenstwo-haslo", reference: printerData.password, title: "Hasło administratora", subtitle: "Hasło logowania usługi do strony administracyjnej drukarki.", resource: printerData.password,
    resourceOptions: { what: "stan hasła", emptyWhat: "danych o haśle", height: 160 },
    render: (data) => [
      factList({ key: "haslo", label: "Hasło administratora", items: printerPasswordFacts(data) }),
      h("p", { klasa: "k-maly", klucz: "printer|haslo|opis" }, "Panel nie pokazuje hasła i nie przyjmuje go od użytkownika. Nowe hasło generuje usługa i zapisuje je w sekretach serwera; zmiana jest w menu „Więcej”."),
    ],
  });
}

function printerLockedSection() {
  return section({
    key: "bezpieczenstwo-chronione", reference: printerData.password, title: "Strony chronione", subtitle: "Ustawienia sieci, adresu, resetu fabrycznego i oprogramowania są tylko do odczytu: panel ich nie zmienia.", resource: printerData.groups,
    resourceOptions: { what: "listę stron", emptyWhat: "stron ustawień", height: 160 },
    render: (data) => {
      const pages = printerLockedPages(data).map((p) => Object.assign({ id: p.path }, p));
      return dataTable({
        key: "chronione", label: "Strony ustawień tylko do odczytu", rows: pages, rowLabel: (row) => row.label, emptyText: "Wszystkie strony ustawień można zmieniać z panelu.", defaultSort: "strona",
        columns: [
          { id: "strona", label: "Strona", priority: 1, main: true, sortable: true, value: (row) => row.label },
          { id: "grupa", label: "Grupa", priority: 2, sortable: true, value: (row) => row.group },
          { id: "sciezka", label: "Adres w drukarce", priority: 3, technical: true, title: (row) => row.path, value: (row) => row.path, render: (row) => h("span", { klasa: "mono" }, row.path) },
          { id: "stan", label: "Stan", priority: 1, value: () => "Tylko odczyt", render: () => printerBadge("info", "Tylko odczyt", "Panel pokazuje wartości, ale ich nie zapisuje.") },
        ],
        actions: (row) => ({ main: { label: "Podgląd", rowClick: true, icon: "szewron", opis: "Otwiera tę stronę w karcie Konfiguracja (tylko odczyt).", href: printerCardAddress("konfiguracja", { strona: row.path }) } }),
      });
    },
  });
}

function printerProtocolsSection() {
  return section({ key: "bezpieczenstwo-protokoly", title: "Protokoły", subtitle: "Jak usługa łączy się z drukarką (tylko odczyt); stan łączności pokazuje Przegląd." },
    dataTable({
      key: "protokoly", label: "Protokoły połączenia z drukarką", rows: PRINTER_PROTOCOLS.map((p) => Object.assign({}, p)), rowLabel: (row) => row.name, emptyText: "Brak protokołów.",
      columns: [
        { id: "nazwa", label: "Protokół", priority: 1, main: true, value: (row) => row.name },
        { id: "port", label: "Port", priority: 1, numeric: true, value: (row) => Number(row.port) },
        { id: "uzycie", label: "Do czego", priority: 1, value: (row) => row.use },
        { id: "droga", label: "Droga", priority: 3, value: (row) => row.path },
      ],
    }));
}

export function printerSecurityReload() {
  printerReload(printerData.password);
  printerReload(printerData.groups);
}

export function printerSecurityView() {
  printerEnsure(printerData.password);
  printerEnsure(printerData.groups);
  return {
    refresh: printerSecurityReload, freshness: printerFreshness(printerData.password),
    actions: { more: [{ id: "change-password", label: "Zmień hasło", danger: true, opis: "Ustawia nowe losowe hasło administratora drukarki po potwierdzeniu.", onclick: () => printerConfirm(printerPasswordContext()) }] },
    tresc: [printerPasswordSection(), printerLockedSection(), printerProtocolsSection()],
  };
}
