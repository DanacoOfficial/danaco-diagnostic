// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Strony do zbudowania (jeszcze ich nie ma w programie): NIE trafiają do menu ani do rejestru tras — to tylko lista prac i dane do liczenia układu pełnej mapy.
// Gdy strona powstaje, dostaje trasę z `menu` o tym samym temacie, grupie i kolejności, a wpis stąd znika (lista stron w specyfikacji nawigacji).
export const PLANNED_PAGES = [
  // Wszystkie strony z listy nawigacji z dziesięcioma zakładkami są zbudowane i mają trasy w rejestrze (pierwsza partia: Tunel SSH, Przeglądarka, Historia logowań, Historia czynności, Przywracanie, Edytor, Repozytorium plików, Chmura,
  // Platformy, Usługi, Sprzedaż, Skaner, Projekty, Repozytoria, Git); nowe strony dopisuje się tu, dopóki nie dostaną trasy.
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
