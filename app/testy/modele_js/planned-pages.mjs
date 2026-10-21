// Strony do zbudowania (jeszcze ich nie ma w programie): NIE trafiają do menu ani do rejestru tras — to tylko lista prac i dane do liczenia układu pełnej mapy.
// Gdy strona powstaje, dostaje trasę z `menu` o tym samym temacie, grupie i kolejności, a wpis stąd znika (lista w specyfikacji nawigacji, rozdz. 2a).
export const PLANNED_PAGES = [
  { label: "Tunel SSH", topic: "serwery", group: "connectivity", order: 2, description: "Stan tunelu SSH i ponowne połączenie." },
  { label: "Przeglądarka", topic: "serwery", group: "connectivity", order: 4, shortcut: "v", description: "Wbudowana przeglądarka: produkcja i przedsionek." },
  { label: "Historia logowań", topic: "serwery", group: "security", order: 5, description: "Kto i skąd logował się na serwer." },
  { label: "Historia czynności", topic: "maintenance", group: null, order: 3, shortcut: "c", description: "Wszystkie czynności i naprawy z wynikiem." },
  { label: "Przywracanie", topic: "maintenance", group: null, order: 6, description: "Przywracanie plików i usług z kopii." },
  { label: "Edytor", topic: "files", group: null, order: 2, description: "Edytor plików serwera z podglądem zmian." },
  { label: "Repozytorium plików", topic: "files", group: null, order: 4, description: "Pliki firmy w jednym repozytorium." },
  { label: "Chmura", topic: "files", group: null, order: 5, description: "Pliki w chmurze: przeglądanie i synchronizacja." },
  { label: "Platformy", topic: "witryny", group: null, order: 2, description: "E-kancelaria, Lex, Nexus i inne platformy firmy." },
  { label: "Usługi", topic: "witryny", group: null, order: 3, description: "Usługi publiczne firmy i ich dostępność." },
  { label: "Sprzedaż", topic: "statistics", group: null, order: 4, description: "Zamówienia i przychody." },
  { label: "Skaner", topic: "office", group: null, order: 3, description: "Skanowanie z drukarki biurowej (eSCL)." },
  { label: "Projekty", topic: "agents", group: null, order: 3, shortcut: "j", description: "Projekty agentów: katalogi, stan i zlecenia." },
  { label: "Repozytoria", topic: "agents", group: null, order: 4, description: "Repozytoria projektów i ich gałęzie." },
  { label: "Git", topic: "agents", group: null, order: 5, shortcut: "i", description: "Zmiany i zatwierdzanie commitów." },
];

// Wysokość kolumn pełnej mapy menu w pozycjach (kolumny według `MENU_LAYOUT`, Serwery jako dwie podkolumny grup); `includePlanned` dolicza strony z `PLANNED_PAGES`.
// Pozycja „Asystent” (okno, bez trasy) w zakładce Ustawienia jest doliczana na stałe.
export function menuColumnHeights(r, includePlanned) {
  const count = (topicId, group) => r.menuRoutes(topicId, group).length + (topicId === "settings" ? 1 : 0)
    + (includePlanned ? PLANNED_PAGES.filter((page) => page.topic === topicId && (group === undefined || page.group === group)).length : 0);
  const result = [];
  for (const column of r.MENU_LAYOUT) {
    if (column[0] === "serwery") for (const groups of r.SERVER_GROUP_COLUMNS) result.push(groups.reduce((sum, group) => sum + count("serwery", group), 0));
    else result.push(column.reduce((sum, topicId) => sum + count(topicId), 0));
  }
  return result;
}
