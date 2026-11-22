// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { ilosc } from "../../common/formatting.js";
import { plakietka } from "../badge/badge.js";
import { h } from "../../common/dom-tree.js";
import { openDetailPanel } from "../detail-panel/detail-panel.js";
import { COMPONENT_BADGE_LEVELS } from "./platforms-model.js";

/* Nazwa pozycji jako przycisk otwierający panel boczny (zamiast osobnego przycisku „Szczegóły” w wierszu). */
export function platformsPanelOpener(id, text) {
  return h("button", { type: "button", klasa: "platforms-open", "data-akcja": "table-action", "data-panel-opener": id, etykieta: "Szczegóły: " + text, onclick: () => openDetailPanel(id) }, text);
}

/* ---------- Platformy: drobne elementy wspólne dla listy, szczegółów i usług firmy ---------- */
/* Listy faktów składa klocek `fact-list`; tu zostają nazwy stanów i plakietki oceny. */
export const UNIT_STATE_LABELS = { dziala: "Działa", awaria: "Awaria", zatrzymana: "Zatrzymana", uruchamia: "Uruchamia się", zatrzymuje: "Zatrzymuje się" };

export const CONTAINER_STATE_LABELS = { dziala: "Działa", zatrzymany: "Zatrzymany", restartuje: "Restartuje się", wstrzymany: "Wstrzymany", inny: "Inny stan" };

export const RATING_LABELS = { ok: "Działa", warning: "Wymaga uwagi", critical: "Nie działa", unknown: "Brak danych", neutral: "Wyłączona celowo" };

export function certificateText(dni) {
  if (!Number.isFinite(dni)) return null;
  if (dni < 0) return "wygasł";
  return ilosc(Math.floor(dni), "dzień", "dni", "dni");
}

/* Liczba dni do końca certyfikatu; przy ocenie ostrzeżenia albo krytycznej jako plakietka z hostem w opisie. */
export function certificateBadge(certyfikat) {
  if (!certyfikat) return null;
  const poziom = certyfikat.ocena === "critical" ? "krytyczne" : (certyfikat.ocena === "warning" ? "uwaga" : null);
  const tekst = certificateText(certyfikat.min_dni);
  return poziom ? plakietka(poziom, tekst, "Certyfikat wygasa wkrótce: " + certyfikat.host) : tekst;
}

/* Ocena składnika (critical, warning, unknown, ok, neutral) jako plakietka; `tekst` zastępuje domyślną nazwę oceny. */
export function ratingBadge(ocena, tekst, opis) {
  return plakietka(COMPONENT_BADGE_LEVELS[ocena] || "neutralna", tekst || RATING_LABELS[ocena] || RATING_LABELS.unknown, opis || null);
}
