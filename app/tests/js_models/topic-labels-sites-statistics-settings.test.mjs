// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Nadtytuł (kicker) stron zakładek Witryny, Statystyka i Ustawienia pochodzi z rejestru tras (`topicLabelOfRoute`), nie z tekstu na stałe.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { topicLabelOfRoute } from "../../template/common/route-registry.js";

const KOMPONENTY = new URL("../../template/components/", import.meta.url);

// plik → trasy, których nadtytuł ma pochodzić z rejestru, i oczekiwana zakładka
const STRONY = [
  ["pages/pages-view.js", ["sites", "site"], "Witryny"],
  ["platforms/platforms.js", ["platforms", "company-services"], "Witryny"],
  ["platforms/platforms-details.js", ["platform"], "Witryny"],
  ["visits/visits.js", ["visit", "visits"], "Statystyka"],
  ["sales/sales.js", ["sales", "analytics"], "Statystyka"],
  ["help/help.js", ["help"], "Ustawienia"],
  ["profile/profile.js", ["profile"], "Ustawienia"],
  ["server-addition/server-add.js", ["add-server"], "Ustawienia"],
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
