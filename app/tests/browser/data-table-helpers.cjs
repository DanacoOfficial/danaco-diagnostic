// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Pomoc scenariuszy dla klocka data-table (etap D): poniżej 1600 px akcja główna wiersza jest pierwszą pozycją menu „⋯”, od 1600 px — przyciskiem z napisem.
// Pomoc scenariuszy dla klocka data-table: poniżej 1600 px akcja główna wiersza jest pierwszą pozycją menu „⋯”, od 1600 px — przyciskiem z napisem.
// `dtKlikAkcje(lokalizator)` klika akcję główną w obu układach: gdy element jest ukryty w menu, najpierw otwiera menu wiersza.
const MENU_PRZODKA = "xpath=ancestor::div[contains(concat(' ', normalize-space(@class), ' '), ' action-menu ')][1]";

async function dtKlikAkcje(lokalizator) {
  if (await lokalizator.isVisible()) {
    await lokalizator.click();
    return;
  }
  await lokalizator.locator(MENU_PRZODKA).locator(".action-menu-toggle").click();
  await lokalizator.click();
}

// Otwiera panel szczegółów: `otwieracz` to element z `data-panel-opener` (pierwszy w wierszu). W układzie z menu „⋯” atrybut ma przycisk menu (wraca na niego fokus po zamknięciu panelu),
// więc po jego kliknięciu wybierana jest pierwsza pozycja menu (akcja główna); w układzie z przyciskiem z napisem klika się sam przycisk.
async function dtOtworzPanel(otwieracz) {
  const przelacznikMenu = await otwieracz.evaluate((el) => el.classList.contains("action-menu-toggle"));
  await otwieracz.click();
  if (przelacznikMenu) await otwieracz.locator(MENU_PRZODKA).locator('[role="menuitem"]').first().click();
}

// Otwiera menu „⋯” wiersza i zwraca lokalizator jego pozycji (do sprawdzeń układu menu).
async function dtOtworzMenuWiersza(wiersz) {
  await wiersz.locator(".action-menu-toggle").click();
  return wiersz.locator(".action-menu-list [role=menuitem]");
}

module.exports = { dtKlikAkcje, dtOtworzPanel, dtOtworzMenuWiersza };
