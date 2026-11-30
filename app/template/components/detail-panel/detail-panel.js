// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { h, ikona } from "../../common/dom-tree.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { zmienParametryAdresu } from "../../common/routes.js";
import { LABELS, MESSAGES } from "../../common/labels.js";
import { factList } from "../fact-list/fact-list.js";

/* ---------- Panel szczegółów: szczegół elementu obok listy, bez opuszczania strony ----------
   `detailPanel({ key, items, getId, render })` rysuje panel dla elementu z adresu (`?panel=<id>`); `detailLayout(main, panel)` ustawia go obok treści (od 1200 px kolumna 480 px, między 820 a 1199 px
   nakładka po prawej, poniżej 820 px pełny ekran z pułapką fokusu). `render(element)` zwraca { title, kicker, pageHref (adres istniejącej trasy szczegółów: „Otwórz jako stronę”),
   actions ([{ label, onclick, danger, id }]), facts (pozycje `fact-list`), related ([{ label, href }]) }. Esc i „Zamknij” zamykają panel, a fokus wraca na element, który go otworzył
   (`openDetailPanel(id)` pamięta aktywny element; otwierające elementy mogą mieć `data-panel-opener`). Element, którego już nie ma, daje komunikat „Tej pozycji już nie ma.” i „Zamknij”. */
const PANEL = { opener: null, openerId: null, key: null };
const PANEL_FULLSCREEN = window.matchMedia("(max-width: 819px)");

function panelParams() {
  return app.trasa ? app.trasa.parametry : {};
}

export function openDetailPanel(id) {
  if (panelParams().panel === id) { closeDetailPanel(); return; }
  PANEL.opener = document.activeElement;
  PANEL.openerId = id;
  zmienParametryAdresu({ panel: id });
  odswiezWidok();
  requestAnimationFrame(() => { const heading = document.querySelector("[data-detail-panel] .detail-panel-title"); if (heading) heading.focus(); });
}

export function closeDetailPanel() {
  zmienParametryAdresu({ panel: null });
  odswiezWidok();
  const opener = PANEL.opener && PANEL.opener.isConnected ? PANEL.opener : document.querySelector('[data-panel-opener="' + CSS.escape(PANEL.openerId || "") + '"]');
  if (opener) opener.focus();
}

function panelSection(title, body, key) {
  return h("section", { klasa: "detail-panel-section", klucz: key, "data-sekcja": key }, h("h3", { klasa: "detail-panel-section-title" }, title), body);
}

function panelContent(data, element, options) {
  const sections = [];
  if (data.actions && data.actions.length) {
    sections.push(panelSection(LABELS.whatToDo, h("div", { klasa: "detail-panel-actions" }, data.actions.map((action) => h("button", {
      type: "button", klasa: ["button button-maly", action.danger ? "button-niebezpieczny" : "button-obrys"], klucz: "akcja|" + (action.id || action.label), "data-akcja": action.id || "panel-action", onclick: () => action.onclick(element),
    }, action.label))), "akcje"));
  }
  if (data.facts && data.facts.length) sections.push(panelSection(LABELS.facts, factList({ key: "panel-" + options.key, label: "Fakty: " + data.title, items: data.facts }), "fakty"));
  if (data.related && data.related.length) {
    sections.push(panelSection(LABELS.related, h("ul", { klasa: "detail-panel-related" }, data.related.map((link) => h("li", { klucz: "powiazane|" + link.href }, h("a", { klasa: "arrow-link", href: link.href }, link.label, ikona("strzalka"))))), "powiazane"));
  }
  return sections;
}

export function detailPanel(options) {
  const id = panelParams().panel;
  if (!id) return null;
  const element = options.items.find((item) => String(options.getId(item)) === id) || null;
  const data = element ? options.render(element) : null;
  const title = data ? data.title : id;
  const close = h("button", { type: "button", klasa: "button-ikona detail-panel-close", etykieta: LABELS.close, "data-akcja": "panel-close", klucz: "zamknij", onclick: closeDetailPanel }, ikona("zamknij"));
  return h("div", {
    klasa: "detail-panel", klucz: "panel|" + options.key, "data-detail-panel": options.key, "data-panel-id": id, "data-stan-panelu": element ? "open" : "gone", "aria-labelledby": "detail-panel-" + options.key + "-tytul",
    role: PANEL_FULLSCREEN.matches ? "dialog" : "complementary", "aria-modal": PANEL_FULLSCREEN.matches ? "true" : null,
  },
  h("div", { klasa: "detail-panel-header", klucz: "naglowek" },
    h("div", { klasa: "detail-panel-heading" }, data && data.kicker ? h("p", { klasa: "k-kicker" }, data.kicker) : null, h("h2", { klasa: "detail-panel-title", id: "detail-panel-" + options.key + "-tytul", tabindex: "-1" }, title)),
    h("div", { klasa: "detail-panel-tools" }, data && data.pageHref ? h("a", { klasa: "detail-panel-page", href: data.pageHref, "data-akcja": "panel-page", opis: "Otwiera ten sam element jako osobną stronę." }, LABELS.openAsPage, ikona("strzalka")) : null, close)),
  h("div", { klasa: "detail-panel-body", klucz: "tresc" }, element ? panelContent(data, element, options)
    : [h("p", { klasa: "detail-panel-gone", klucz: "nie-ma", rola: "status" }, MESSAGES.itemGone),
      h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "panel-close-gone", klucz: "zamknij-pusty", onclick: closeDetailPanel }, LABELS.close)]));
}

/* Układ: treść i panel obok siebie; sam panel jest opcjonalny (null, gdy nic nie otwarto). */
export function detailLayout(main, panel) {
  return h("div", { klasa: "detail-panel-layout", klucz: "uklad-panelu", "data-panel-otwarty": panel ? "true" : "false" }, h("div", { klasa: "detail-panel-main", klucz: "tresc" }, main), panel);
}

document.addEventListener("keydown", (event) => {
  const panel = document.querySelector("[data-detail-panel]");
  if (!panel || event.defaultPrevented || document.querySelector("dialog[open], .action-menu-open")) return;
  if (event.key === "Escape") { event.preventDefault(); closeDetailPanel(); return; }
  if (event.key === "Tab" && PANEL_FULLSCREEN.matches) {
    const focusable = Array.from(panel.querySelectorAll("a[href], button:not([disabled])"));
    if (!focusable.length) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (event.shiftKey && (document.activeElement === first || document.activeElement === panel.querySelector(".detail-panel-title"))) { event.preventDefault(); last.focus(); }
    else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
  }
});
