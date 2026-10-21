// Strony do zbudowania (jeszcze ich nie ma w programie): NIE trafiają do menu ani do rejestru tras — to tylko lista prac i dane do liczenia układu pełnej mapy.
// Gdy strona powstaje, dostaje trasę z `menu` o tym samym temacie, grupie i kolejności, a wpis stąd znika (lista w specyfikacji nawigacji, rozdz. 2a).
export const PLANNED_PAGES = [
  // Zbudowane i scalone (mają trasy w rejestrze): Tunel SSH, Historia logowań, Historia czynności, Edytor, Repozytorium plików, Platformy, Usługi, Skaner, Projekty, Repozytoria, Git.
  { label: "Przeglądarka", topic: "serwery", group: "connectivity", order: 4, shortcut: "v", description: "Podgląd produkcji i stagingu." },
  { label: "Przywracanie", topic: "maintenance", group: null, order: 6, description: "Przywracanie plików i usług z kopii." },
  { label: "Chmura", topic: "files", group: null, order: 5, description: "Pliki w chmurze: przeglądanie i synchronizacja." },
  { label: "Sprzedaż", topic: "statistics", group: null, order: 4, description: "Zamówienia i przychody." },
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
