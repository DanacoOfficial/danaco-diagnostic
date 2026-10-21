import { h } from "../../wspolne/drzewo-dom.js";

/* ---------- Karty strony: jeden komponent (podkreślenie, karta w adresie, przewijany poziomo na telefonie) ----------
   Karta to odnośnik do adresu ze stanem w „?” albo w ścieżce (`aria-current="page"` na bieżącej), więc „wstecz” przeglądarki i udostępnienie linku działają tak samo
   jak przy zwykłej nawigacji. Opcje: label (nazwa nawigacji dla czytnika), items ([{ id, label, address, count }]), active (id), key. */
export function pageTabs(options) {
  const items = options.items || [];
  if (!items.length) return null;
  return h("nav", { klasa: "page-tabs", "aria-label": options.label || "Karty", klucz: options.key || "karty" },
    h("ul", { klasa: "page-tabs-list" }, items.map((item) => h("li", { klucz: "karta|" + item.id },
      h("a", { klasa: "page-tabs-tab", href: item.address, "data-karta": item.id, "aria-current": item.id === options.active ? "page" : null, opis: item.opis || null },
        item.label, item.count === null || item.count === undefined ? null : h("span", { klasa: "page-tabs-count" }, String(item.count)))))));
}

/* Bieżąca karta ma być widać w przewijanym pasku (telefon): przewija tylko pasek, nie stronę. */
export function revealActiveTab(container) {
  for (const list of container.querySelectorAll(".page-tabs-list")) {
    const active = list.querySelector('.page-tabs-tab[aria-current="page"]');
    if (!active || list.scrollWidth <= list.clientWidth) continue;
    list.scrollLeft = Math.max(0, active.offsetLeft - (list.clientWidth - active.offsetWidth) / 2);
  }
}

/* Sąsiednia karta (skróty `[` i `]`): odnośnik poprzedniej albo następnej karty względem bieżącej; bez zawijania. */
export function neighbourTabAddress(container, direction) {
  const tabs = Array.from(container.querySelectorAll(".page-tabs-tab"));
  const index = tabs.findIndex((tab) => tab.getAttribute("aria-current") === "page");
  const target = tabs[index + direction];
  return index >= 0 && target ? target.getAttribute("href") : null;
}
