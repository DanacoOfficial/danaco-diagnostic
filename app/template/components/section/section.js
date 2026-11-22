// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { h, ikona } from "../../common/dom-tree.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { resourceFreshness } from "../../common/resource-model.js";
import { referenceTime, showOwnFreshness } from "../../common/freshness-model.js";
import { freshnessIndicator, sharedStateFreshness } from "../freshness/freshness.js";
import { resourceView } from "../resource-state/resource-state.js";

/* ---------- Sekcja strony: tytuł, podtytuł, akcje po prawej, zwijanie, własny zasób i własna świeżość ----------
   `section(options, ...treść)`; opcje: key (wymagany), title, subtitle, level ("h2" albo "h3"), actions (węzły po prawej), collapsible (tytuł jest przyciskiem `aria-expanded`),
   collapsed (stan początkowy zwiniętej sekcji), open + onToggle (sterowanie z zewnątrz, np. stanem w adresie: `open` jest prawdą o rozwinięciu, a kliknięcie tytułu woła `onToggle(nowyStan)` zamiast zapisu w pamięci modułu), resource + render + resourceOptions (treść rysuje `resourceView`; `render(dane)` zwraca węzły), freshness (opis dla wskaźnika sekcji;
   przy `resource` pochodzi z zasobu, a przycisk ⟳ woła `resource.reload`), reference (zasób albo opis świeżości, z którego pochodzi wskaźnik w nagłówku strony, albo "page" — odczyt stanu serwerów;
   z `resource` sekcja pokazuje wtedy własny wskaźnik świeżości i ⟳ tylko gdy jej odczyt różni się od odczytu strony o więcej niż 60 s albo się nie udał; treść nadal rysuje `resourceView`). Stan zwinięcia pamięta moduł, więc odświeżenie widoku go nie zmienia. Zastępuje `blok` i ręczne nagłówki.
   Wskaźnik świeżości sekcji ma `data-akcja="section-refresh"`: ⟳ szkieletu strony (`refresh`) zostaje jeden na stronę. */
const SECTION_COLLAPSED = new Map();

function sectionId(key) {
  return "section-" + String(key).replace(/[^a-zA-Z0-9_-]/g, "-");
}

function sectionCollapsed(options) {
  if (typeof options.open === "boolean") return !options.open;
  return SECTION_COLLAPSED.has(options.key) ? SECTION_COLLAPSED.get(options.key) : options.collapsed === true;
}

function sectionTitle(options, collapsed, ids) {
  const level = options.level === "h3" ? "h3" : "h2";
  if (!options.collapsible) return h(level, { klasa: "section-title", id: ids.title }, options.title);
  return h(level, { klasa: "section-title", id: ids.title },
    h("button", {
      type: "button", klasa: "section-toggle", "aria-expanded": collapsed ? "false" : "true", "aria-controls": ids.body, "data-akcja": "section-toggle", klucz: "przelacznik",
      onclick: () => {
        if (options.onToggle) { options.onToggle(collapsed); return; }
        SECTION_COLLAPSED.set(options.key, !collapsed);
        odswiezWidok();
      },
    }, ikona("szewron", "section-chevron"), h("span", null, options.title)));
}

function sectionFreshness(options) {
  const freshness = options.freshness || (options.resource ? resourceFreshness(options.resource) : null);
  if (!freshness) return null;
  // `reference`: skąd pochodzi wskaźnik strony ("page" albo zasób/opis świeżości); sekcja pokazuje własny wskaźnik tylko przy różnicy > 60 s albo błędzie odczytu.
  if (!options.freshness && options.resource && options.reference !== undefined && options.reference !== null
    && !showOwnFreshness({ ownAt: options.resource.fetchedAt, referenceAt: referenceTime(options.reference, sharedStateFreshness().at), error: options.resource.state === "error" })) return null;
  const refresh = options.refresh || (options.resource && options.resource.reload ? () => options.resource.reload() : false);
  return freshnessIndicator(Object.assign({ key: "swiezosc-sekcji", action: "section-refresh" }, freshness), refresh);
}

export function section(options, ...content) {
  const ids = { title: sectionId(options.key) + "-tytul", body: sectionId(options.key) + "-tresc" };
  const collapsed = options.collapsible ? sectionCollapsed(options) : false;
  const body = options.resource
    ? resourceView(options.resource, Object.assign({ key: options.key }, options.resourceOptions, { render: options.render || (() => content) }))
    : content;
  const tools = [sectionFreshness(options), options.actions || null];
  return h("section", { klasa: ["section", collapsed && "section-collapsed"], klucz: "sekcja|" + options.key, "aria-labelledby": ids.title, "data-section": options.key, "data-zwinieta": collapsed ? "true" : "false" },
    h("div", { klasa: "section-header", klucz: "naglowek" },
      h("div", { klasa: "section-heading", klucz: "tytul" }, sectionTitle(options, collapsed, ids), options.subtitle ? h("p", { klasa: "section-subtitle" }, options.subtitle) : null),
      tools.some(Boolean) ? h("div", { klasa: "section-tools", klucz: "narzedzia" }, tools) : null),
    h("div", { klasa: "section-body", id: ids.body, klucz: "tresc", hidden: collapsed ? "" : null }, body));
}
