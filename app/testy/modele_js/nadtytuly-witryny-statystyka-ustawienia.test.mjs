// Nadtytuł (kicker) stron zakładek Witryny, Statystyka i Ustawienia pochodzi z rejestru tras (`topicLabelOfRoute`), nie z tekstu na stałe.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { topicLabelOfRoute } from "../../szablon/wspolne/route-registry.js";

const KOMPONENTY = new URL("../../szablon/komponenty/", import.meta.url);

// plik → trasy, których nadtytuł ma pochodzić z rejestru, i oczekiwana zakładka
const STRONY = [
  ["strony/strony-view.js", ["sites", "site"], "Witryny"],
  ["platforms/platforms.js", ["platforms", "company-services"], "Witryny"],
  ["platforms/platforms-details.js", ["platform"], "Witryny"],
  ["odwiedziny/odwiedziny.js", ["visit", "visits"], "Statystyka"],
  ["sales/sales.js", ["sales", "analytics"], "Statystyka"],
  ["pomoc/pomoc.js", ["help"], "Ustawienia"],
  ["profil/profil.js", ["profile"], "Ustawienia"],
  ["serwery-dodawanie/server-add.js", ["add-server"], "Ustawienia"],
  ["preview-browser/preview-browser.js", ["preview-browser"], "Serwery"],
];

for (const [plik, trasy, zakladka] of STRONY) {
  test("nadtytuł w " + plik + " to zakładka „" + zakladka + "” z rejestru", () => {
    const kod = readFileSync(new URL(plik, KOMPONENTY), "utf8");
    for (const trasa of trasy) {
      assert.equal(topicLabelOfRoute(trasa), zakladka, trasa);
      assert.ok(kod.includes('topicLabelOfRoute("' + trasa + '")'), plik + ": brak topicLabelOfRoute(\"" + trasa + "\")");
    }
    assert.ok(!new RegExp('kicker: "(Witryny|Statystyka|Ustawienia|Serwery)"').test(kod), plik + ": nadtytuł na stałe");
  });
}
