// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h, ikona } from "../../common/dom-tree.js";
import { powiadom } from "../notification/notification.js";

/* ---------- Menu „Więcej ▾”: akcje drugorzędne i niszczące w jednym stałym miejscu szkieletu strony ----------
   Akcja niszcząca (`danger`) jest czerwona i zawsze otwiera okno potwierdzenia z ryzykiem (`otworzOknoAkcji`), nigdy nie wykonuje się wprost; robi to wywołujący w `onclick`.
   Opcje: label, items ([{ id, label, onclick albo href, danger, disabled, reason, hint }]), key, compact (przycisk „⋯” z nazwą dla czytnika — menu działań w wierszu tabeli). Stan otwarcia pamięta moduł, więc odświeżenie widoku nie zamyka menu. */
const MENU_STATE = { open: null, ready: false };

function menuElement(button) {
  return button.closest(".action-menu");
}

function setOpen(menu, open) {
  const list = menu.querySelector(".action-menu-list");
  const toggle = menu.querySelector(".action-menu-toggle");
  list.hidden = !open;
  toggle.setAttribute("aria-expanded", open ? "true" : "false");
  menu.classList.toggle("action-menu-open", open);
  MENU_STATE.open = open ? menu.getAttribute("data-klucz") : null;
}

function closeAll() {
  for (const menu of document.querySelectorAll(".action-menu-open")) setOpen(menu, false);
  MENU_STATE.open = null;
}

function prepareListeners() {
  if (MENU_STATE.ready) return;
  MENU_STATE.ready = true;
  document.addEventListener("click", (event) => {
    const target = event.target;
    if (!(target instanceof Element) || !target.closest(".action-menu")) closeAll();
  }, true);
  document.addEventListener("keydown", (event) => {
    const menu = document.querySelector(".action-menu-open");
    if (!menu) return;
    const items = Array.from(menu.querySelectorAll(".action-menu-item:not([aria-disabled])"));
    const index = items.indexOf(document.activeElement);
    if (event.key === "Escape") {
      event.preventDefault();
      setOpen(menu, false);
      menu.querySelector(".action-menu-toggle").focus();
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const next = event.key === "ArrowDown" ? index + 1 : index - 1;
      const target = items[(next + items.length) % items.length];
      if (target) target.focus();
    } else if (event.key === "Tab") {
      setOpen(menu, false);
    }
  });
}

function menuItem(item, menuId) {
  const blocked = item.disabled === true;
  const content = [item.label, item.hint ? h("span", { klasa: "action-menu-hint" }, item.hint) : null];
  const attributes = {
    klasa: ["action-menu-item", item.danger && "action-menu-item-danger"], role: "menuitem", "data-akcja": item.id || null, klucz: menuId + "|" + (item.id || item.label),
    "aria-disabled": blocked ? "true" : null, opis: item.opis || null,
  };
  if (item.href && !blocked) return h("a", Object.assign(attributes, { href: item.href, onclick: () => closeAll() }), content);
  return h("button", Object.assign(attributes, {
    type: "button",
    onclick: () => {
      closeAll();
      if (blocked) powiadom(item.reason || "Ta czynność jest teraz niedostępna.", "info");
      else if (item.onclick) item.onclick();
    },
  }), content);
}

export function actionMenu(options) {
  const items = (options.items || []).filter(Boolean);
  if (!items.length) return null;
  prepareListeners();
  const key = options.key || "wiecej";
  const menuId = "action-menu-" + key;
  const open = MENU_STATE.open === key;
  return h("div", { klasa: ["action-menu", open && "action-menu-open"], klucz: "menu|" + key },
    h("button", {
      type: "button", klasa: ["button button-obrys button-maly action-menu-toggle", options.compact && "action-menu-toggle-compact"], etykieta: options.compact ? options.label : null, "aria-haspopup": "menu", "aria-expanded": open ? "true" : "false", "aria-controls": menuId, "data-akcja": "more",
      onclick: (event) => {
        const menu = menuElement(event.currentTarget);
        const willOpen = menu.querySelector(".action-menu-list").hidden;
        closeAll();
        setOpen(menu, willOpen);
        if (willOpen) {
          const first = menu.querySelector(".action-menu-item:not([aria-disabled])");
          if (first && event.detail === 0) first.focus();
        }
      },
    }, options.compact ? h("span", { klasa: "action-menu-dots", "aria-hidden": "true" }, "⋯") : [options.label, ikona("szewron")]),
    h("ul", { klasa: "action-menu-list", role: "menu", id: menuId, "aria-label": options.label, hidden: open ? null : true },
      items.map((item) => h("li", { role: "none", klucz: menuId + "|li|" + (item.id || item.label) }, menuItem(item, menuId)))));
}
