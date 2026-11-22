// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { h } from "../../common/dom-tree.js";
import { LABELS } from "../../common/labels.js";
import { adresPomocy, adresPulpitu } from "../../common/routes.js";
import { ROUTE_LIST, routeAddress } from "../../common/route-registry.js";
import { section } from "../section/section.js";
import { factList } from "../fact-list/fact-list.js";

/* ---------- Widok „Nie ma takiej strony” (404) ----------
   Szkielet strony daje Wstecz i okruszki z rejestru tras. Treść: sekcja „Co możesz zrobić” (fakty: wpisany adres, Pulpit, Pomoc, szukanie) oraz — gdy nazwa z adresu pasuje do tytułu strony
   bez parametrów — sekcja „Podobne strony”. Akcja główna to Pulpit, w „Więcej ▾” Pomoc. Stan widoku nie ma parametrów w adresie; świeżość i ⟳ idą ze szkieletu, bo ten sam widok jest awaryjnym ekranem błędu rysowania. */
const NOT_FOUND_LEAD = "Adres nie prowadzi do żadnej strony tego pulpitu. Mógł się zmienić albo zawierać literówkę.";
const NOT_FOUND_LABELS = { title: "Nie ma takiej strony", kicker: "Błąd adresu", address: "Wpisany adres", dashboard: "Pulpit", help: "Pomoc", search: "Szukanie", similar: "Podobne strony", open: "Otwórz" };

/* Adres, który się nie otworzył: część po „#”, bez znaków sterujących i najwyżej 120 znaków (dane wchodzą do widoku wyłącznie jako tekst). */
export function notFoundAddress(hash) {
  const text = String(hash || "").replace(/[\u0000-\u001f\u007f]/g, "");
  let decoded = text;
  try { decoded = decodeURIComponent(text); } catch (_) { /* adres z błędnym kodowaniem zostaje w postaci surowej */ }
  return decoded.length > 120 ? decoded.slice(0, 117) + "…" : decoded;
}

/* Strony bez parametrów w adresie, których tytuł albo wzorzec zawiera słowo (co najmniej 3 litery) z wpisanego adresu; najwyżej 5. */
export function similarPages(hash, routes) {
  const words = notFoundAddress(hash).toLowerCase().split(/[^a-ząćęłńóśźż0-9]+/).filter((word) => word.length >= 3);
  if (!words.length) return [];
  const found = [];
  for (const route of routes) {
    if (route.pattern === null || route.id === "not-found" || !route.segments.every((part) => part.lit !== undefined) || route.menu === null) continue;
    const text = (String(route.title) + " " + route.pattern).toLowerCase();
    if (words.some((word) => text.includes(word))) found.push({ id: route.id, title: String(route.title), address: routeAddress(route.id) });
  }
  return found.slice(0, 5);
}

export function notFoundView(state, sentence) {
  const address = notFoundAddress(location.hash);
  const similar = similarPages(location.hash, ROUTE_LIST);
  const todo = [
    { id: "address", label: NOT_FOUND_LABELS.address, value: address || "#/", mono: true, copy: true },
    { id: "dashboard", label: NOT_FOUND_LABELS.dashboard, value: "Stan wszystkich serwerów", href: adresPulpitu(), linkLabel: NOT_FOUND_LABELS.open },
    { id: "help", label: NOT_FOUND_LABELS.help, value: "Jak czytać stronę i skróty klawiszowe", href: adresPomocy(), linkLabel: NOT_FOUND_LABELS.open },
    { id: "search", label: NOT_FOUND_LABELS.search, value: "Ctrl+K szuka we wszystkich stronach programu" },
  ];
  return {
    tytul: NOT_FOUND_LABELS.title, kicker: NOT_FOUND_LABELS.kicker, h1: NOT_FOUND_LABELS.title, lead: sentence || NOT_FOUND_LEAD,
    actions: { main: { id: "dashboard", label: NOT_FOUND_LABELS.dashboard, href: adresPulpitu() }, more: [{ id: "help", label: NOT_FOUND_LABELS.help, href: adresPomocy() }] },
    tresc: [
      h("div", { klasa: "not-found", klucz: "nie-ma-strony", "data-widok": "not-found" },
        section({ key: "nie-ma-strony-akcje", title: LABELS.whatToDo }, factList({ key: "nie-ma-strony", label: LABELS.whatToDo, items: todo })),
        similar.length ? section({ key: "nie-ma-strony-podobne", title: NOT_FOUND_LABELS.similar },
          factList({ key: "nie-ma-strony-podobne", label: NOT_FOUND_LABELS.similar, items: similar.map((page) => ({ id: "similar-" + page.id, label: page.title, value: page.address, mono: true, href: page.address, linkLabel: NOT_FOUND_LABELS.open })) })) : null),
    ],
  };
}
