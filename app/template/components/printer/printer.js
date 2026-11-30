// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { printerData, printerFreshness } from "./printer-data.js";
import { h } from "../../common/dom-tree.js";
import { topicLabelOfState } from "../../common/route-registry.js";
import { serviceConnected } from "../../common/service-connection.js";
import { PRINTER_CARDS, printerActiveCard, printerCardLabel } from "./printer-model.js";
import { printerBackupsView } from "./printer-backups.js";
import { printerConfigSetPath, printerConfigView } from "./printer-config.js";
import { printerOverviewView } from "./printer-overview.js";
import { printerPrintView } from "./printer-print.js";
import { printerScanView } from "./printer-scan.js";
import { printerSecurityView } from "./printer-security.js";
import { printerCardAddress, printerOffline } from "./printer-ui.js";

/* ---------- Drukarka: karta „Drukarka” (`#/drukarka`, `#/drukarka/<karta>`) ----------
   Sześć kart na szkielecie strony (`zlozWidok`): Przegląd (adres `stan`), Drukowanie, Skanowanie (`?karta=skanowanie`), Konfiguracja, Kopie i Bezpieczeństwo (adres `haslo`).
   Wstecz, okruszki, świeżość z ⟳, akcja główna i „Więcej ▾” daje szkielet; widoki kart zwracają tylko to, co dotyczy ich treści (`refresh`, `freshness`, `actions`, `tresc`).
   Pakiet na żądanie „printer”: moduły są sklejane w jeden skrypt, więc każda nazwa najwyższego poziomu ma przedrostek „printer”. */
const PRINTER_CARD_VIEWS = {
  stan: printerOverviewView, drukowanie: printerPrintView, skanowanie: printerScanView, konfiguracja: printerConfigView, kopie: printerBackupsView, haslo: printerSecurityView,
};

function printerTabs(card) {
  return { label: "Karty strony Drukarka", active: card, items: PRINTER_CARDS.map((c) => ({ id: c.id, label: c.label, address: printerCardAddress(c.id) })) };
}

export function printerView(t) {
  const card = printerActiveCard(t);
  // Strona ustawień z adresu (`?strona=`): link i „wstecz” przeglądarki wracają do tej samej strony formularza.
  printerConfigSetPath(card === "konfiguracja" && t && t.parametry ? t.parametry.strona : null);
  const base = {
    tytul: "Drukarka · " + printerCardLabel(card), kicker: topicLabelOfState(t), h1: "Drukarka", lead: "Przegląd, drukowanie, skanowanie, ustawienia, kopie konfiguracji i bezpieczeństwo drukarki biurowej.",
    tabs: printerTabs(card),
  };
  if (!serviceConnected()) return Object.assign(base, { freshness: printerFreshness(printerData.status), tresc: printerOffline() });
  const content = PRINTER_CARD_VIEWS[card](t);
  return Object.assign(base, {
    refresh: content.refresh, freshness: content.freshness, actions: content.actions || null, statystyki: content.statystyki || null,
    tresc: [h("div", { klasa: "printer-tresc", klucz: "printer|tresc|" + card, "data-karta-tresc": card }, content.tresc)],
  });
}
