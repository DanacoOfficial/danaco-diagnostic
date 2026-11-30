// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Pomoc → „Naprawy i ryzyko”: stany kolejki napraw opisane w pomocy zgadzają się z Centrum napraw, a tabela czynności zawiera czynności z repairs2.
// Pomoc → „Naprawy i ryzyko”: stany kolejki napraw opisane w pomocy zgadzają się z Centrum napraw, a tabela czynności zawiera czynności nowych akcji napraw.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { STANY_KOLEJKI, ETYKIETY_STANOW_KOLEJKI, POZIOMY_STANOW_KOLEJKI, OPISY_STANOW_KOLEJKI } from "../../template/components/repair-queue/repair-queue-model.js";

const KOD_POMOCY = readFileSync(new URL("../../template/components/help/help.js", import.meta.url), "utf8");
const BLOK = /export const HELP_QUEUE_STATES = \[([\s\S]*?)\n\];/.exec(KOD_POMOCY);
const STANY_POMOCY = BLOK ? Array.from(BLOK[1].matchAll(/\["(\w+)", "([^"]+)", "(\w+)", "([^"]+)"\]/g)).map((m) => ({ id: m[1], etykieta: m[2], poziom: m[3], opis: m[4] })) : [];

test("pomoc opisuje wszystkie stany kolejki w tej samej kolejności", () => {
  assert.deepEqual(STANY_POMOCY.map((s) => s.id), STANY_KOLEJKI);
});

test("nazwy i poziomy stanów w pomocy = Centrum napraw", () => {
  for (const s of STANY_POMOCY) {
    assert.equal(s.etykieta, ETYKIETY_STANOW_KOLEJKI[s.id], s.id);
    assert.equal(s.poziom, POZIOMY_STANOW_KOLEJKI[s.id], s.id);
  }
});

test("opisy stanów w pomocy zaczynają się tak samo jak w Centrum napraw", () => {
  for (const s of STANY_POMOCY) assert.equal(s.opis.slice(0, 25), OPISY_STANOW_KOLEJKI[s.id].slice(0, 25), s.id);
});

test("tabela czynności ma czynności ze strony kolejki i nowych akcji napraw", () => {
  const ids = Array.from(KOD_POMOCY.matchAll(/^  \["([a-z][a-z-]+)", "/gm)).map((m) => m[1]);
  for (const id of ["veeam-job-start", "veeam-difference-storage-create", "veeam-difference-storage-remove", "zombie-reap", "io-throttle", "disk-cleanup-run", "trash-empty", "config-deploy-area", "restart-service", "end-process"]) {
    assert.ok(ids.includes(id), id);
  }
  assert.equal(new Set(ids).size, ids.length, "czynności się nie powtarzają");
});

test("opis kolejki wymienia zatwierdzanie zbiorcze, cofnięcie i „Wymaga decyzji”", () => {
  for (const fraza of ["Zatwierdź zaznaczone", "Cofnij", "Wymaga decyzji", "Zweryfikowana", "Wycofana"]) assert.ok(KOD_POMOCY.includes(fraza), fraza);
});
