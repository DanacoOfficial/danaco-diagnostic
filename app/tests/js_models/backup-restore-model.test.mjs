// Testy modelu strony Przywracanie bez DOM: filtry listy kopii, oś czasu, macierz dni, ścieżki w kopii, zaznaczanie wielu wpisów, cel akcji i grupy wyników szukania.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../template/components/backup-restore/backup-restore-model.js";

const ZRODLA = [{ id: "veeam", name: "Obraz maszyny (Veeam)", timer: null }, { id: "aio-baza", name: "Baza Danaco AiO", timer: "danaco-aio-backup.timer" }, { id: "nextcloud-core", name: "Nextcloud danaco-core", timer: "danaco-core-cloud-backup.timer" }];
const TERAZ = Date.parse("2026-10-21T12:00:00Z");
const PUNKTY = [
  { id: "veeam:aaa", source: "veeam", created: "2026-10-20T22:14:00Z", kind: "image", type: "increment", corrupt: false, mounted: false, size_bytes: 1000, content: "Obraz całej maszyny (przyrostowa)", names: [] },
  { id: "veeam:bbb", source: "veeam", created: "2026-10-09T03:44:00Z", kind: "image", type: "full", corrupt: true, mounted: true, size_bytes: 5000, content: "Obraz całej maszyny (pełna)", names: [] },
  { id: "aio-baza:2026-10-21T02:34:43Z", source: "aio-baza", created: "2026-10-21T02:34:43Z", kind: "files", type: null, corrupt: false, size_bytes: 114058, content: "1 plik: danaco_aio-Wed.dump", names: ["danaco_aio-Wed.dump"] },
  { id: "aio-baza:2026-10-20T02:30:12Z", source: "aio-baza", created: "2026-10-20T02:30:12Z", kind: "files", type: null, corrupt: false, size_bytes: 114058, content: "1 plik: danaco_aio-Tue.dump", names: ["danaco_aio-Tue.dump"] },
  { id: "nextcloud-core:2026-10-21T02:54:09Z", source: "nextcloud-core", created: "2026-10-21T02:54:09Z", kind: "files", type: null, corrupt: false, size_bytes: 1333893, content: "2 pliki: config-Wed.php, nextcloud-Wed.dump", names: ["config-Wed.php", "nextcloud-Wed.dump"] },
];

test("filtry: źródło, okres, uszkodzone i tekst działają razem", () => {
  const ids = (f) => m.brFilterPoints(PUNKTY, f, ZRODLA, TERAZ).map((p) => p.id);
  assert.equal(ids({}).length, 5);
  assert.deepEqual(ids({ source: "veeam", period: "7" }), ["veeam:aaa"]);
  assert.deepEqual(ids({ source: "veeam", period: "14" }), ["veeam:aaa", "veeam:bbb"]);
  assert.deepEqual(ids({ corrupt: true }), ["veeam:bbb"]);
  assert.deepEqual(ids({ text: "config-wed" }), ["nextcloud-core:2026-10-21T02:54:09Z"]);
  assert.deepEqual(ids({ text: "danaco aio" }), ["aio-baza:2026-10-21T02:34:43Z", "aio-baza:2026-10-20T02:30:12Z"]);
  assert.equal(ids({ period: "7" }).length, 4);
  assert.equal(ids({ source: "wszystkie", period: "nieznany" }).length, 5);
});

test("oś czasu grupuje punkty w dni od najnowszego", () => {
  const grupy = m.brGroupByDay(PUNKTY);
  assert.deepEqual(grupy.map((g) => [g.day, g.points.length]), [["2026-10-21", 2], ["2026-10-20", 2], ["2026-10-09", 1]]);
  assert.equal(grupy[0].points[0].id, "nextcloud-core:2026-10-21T02:54:09Z");
  assert.deepEqual(m.brGroupByDay([]), []);
  const lokalnie = m.brGroupByDay(PUNKTY, (iso) => (iso < "2026-10-21T00:00:00Z" ? "wcześniej" : "dziś"));
  assert.deepEqual(lokalnie.map((g) => g.day), ["dziś", "wcześniej"]);
});

test("macierz dni pokazuje brak kopii w ostatnich 14 dniach", () => {
  const macierz = m.brMatrix(PUNKTY, ZRODLA, TERAZ);
  assert.equal(macierz.days.length, 14);
  assert.equal(macierz.days[13], "2026-10-21");
  assert.equal(macierz.days[0], "2026-10-08");
  const veeam = macierz.rows.find((r) => r.id === "veeam");
  assert.equal(veeam.cells.find((c) => c.day === "2026-10-20").count, 1);
  assert.equal(veeam.cells.find((c) => c.day === "2026-10-09").count, 1);
  assert.equal(veeam.missing, 12);
  assert.equal(macierz.rows.find((r) => r.id === "aio-baza").missing, 12);
  assert.equal(m.brMatrix([], [], TERAZ).rows.length, 0);
});

test("źródła dostają zadanie systemd z timera, a zadania kopii wybiera flaga kopia", () => {
  const zadania = [{ zadanie: "danaco-aio-backup.timer", kopia: true, wynik: "sukces" }, { zadanie: "danaco-trash-cleanup.timer", kopia: false }];
  const polaczone = m.brJoinTasks(ZRODLA, zadania);
  assert.equal(polaczone[1].task.wynik, "sukces");
  assert.equal(polaczone[0].task, null);
  assert.equal(polaczone[2].task, null);
  assert.deepEqual(m.brBackupTasks(zadania).map((z) => z.zadanie), ["danaco-aio-backup.timer"]);
  assert.deepEqual(m.brBackupTasks(null), []);
});

test("najnowszy punkt źródła i suma rozmiarów", () => {
  const najnowsze = m.brLatestBySource(PUNKTY);
  assert.equal(najnowsze["aio-baza"].created, "2026-10-21T02:34:43Z");
  assert.equal(najnowsze.veeam.id, "veeam:aaa");
  assert.equal(m.brTotalBytes(PUNKTY), 1000 + 5000 + 114058 * 2 + 1333893);
  assert.equal(m.brTotalBytes([{ size_bytes: null }]), 0);
});

test("ścieżki w kopii: człony, łączenie, rodzic, okruszki i poprawność", () => {
  assert.deepEqual(m.brSplitPath("/etc/ssh/"), ["etc", "ssh"]);
  assert.equal(m.brJoinPath("/", "etc"), "/etc");
  assert.equal(m.brJoinPath("/etc", "fstab"), "/etc/fstab");
  assert.equal(m.brParentPath("/etc/ssh"), "/etc");
  assert.equal(m.brParentPath("/etc"), "/");
  assert.equal(m.brParentPath("/"), "/");
  assert.deepEqual(m.brCrumbs("/etc/ssh").map((c) => c.path), ["/", "/etc", "/etc/ssh"]);
  assert.deepEqual(m.brCrumbs("/").map((c) => c.name), ["Korzeń kopii"]);
  for (const zla of [null, "etc", "/a/../b", "/a\nb", "/" + "a".repeat(5000)]) assert.equal(m.brValidPath(zla), false, String(zla).slice(0, 20));
  assert.equal(m.brValidPath("/a/b.txt"), true);
  assert.deepEqual(m.brFilterEntries([{ name: "Plik.TXT" }, { name: "inny" }], "txt").map((e) => e.name), ["Plik.TXT"]);
});

test("zaznaczanie dotyczy jednego punktu naraz i ma limit", () => {
  let z = m.brNewSelection();
  z = m.brToggle(z, "p1", "/a");
  z = m.brToggle(z, "p1", "/b");
  assert.deepEqual(z, { point: "p1", paths: ["/a", "/b"] });
  assert.equal(m.brIsSelected(z, "p1", "/a"), true);
  assert.equal(m.brIsSelected(z, "p2", "/a"), false);
  z = m.brToggle(z, "p1", "/a");
  assert.deepEqual(z.paths, ["/b"]);
  z = m.brToggle(z, "p2", "/c");
  assert.deepEqual(z, { point: "p2", paths: ["/c"] });
  z = m.brToggle(z, "p2", "/c");
  assert.deepEqual(z, { point: null, paths: [] });
  let duzo = m.brNewSelection();
  for (let i = 0; i < m.BR_MAX_SELECTION + 5; i += 1) duzo = m.brToggle(duzo, "p", "/p" + i);
  assert.equal(duzo.paths.length, m.BR_MAX_SELECTION);
});

test("zaznacz wszystko w katalogu i odznacz po ponownym użyciu", () => {
  const wpisy = [{ path: "/a", type: "file" }, { path: "/b", type: "directory" }, { path: "/c", type: "other" }];
  const wszystkie = m.brToggleAll(m.brNewSelection(), "p1", wpisy);
  assert.deepEqual(wszystkie.paths, ["/a", "/b"]);
  assert.deepEqual(m.brToggleAll(wszystkie, "p1", wpisy), { point: null, paths: [] });
  assert.deepEqual(m.brToggleAll({ point: "p2", paths: ["/a", "/b"] }, "p1", wpisy).point, "p1");
});

test("cel akcji przywracania ma tylko poprawne pola", () => {
  const zaznaczenie = { point: "veeam:aaa", paths: ["/etc/fstab", "/etc/hosts"] };
  assert.deepEqual(m.brRestoreTarget(zaznaczenie, "obok", "", null), { point: "veeam:aaa", paths: ["/etc/fstab", "/etc/hosts"], mode: "obok" });
  assert.equal(m.brRestoreTarget(zaznaczenie, "obok", "/tmp/odzysk", null).directory, "/tmp/odzysk");
  assert.equal(m.brRestoreTarget(zaznaczenie, "na-miejsce", "/tmp/odzysk", null).directory, undefined);
  assert.equal(m.brRestoreTarget(zaznaczenie, "obok", "wzgledny", null).directory, undefined);
  assert.equal(m.brRestoreTarget(zaznaczenie, "dziwny", "", null).mode, "obok");
  assert.deepEqual(m.brRestoreTarget(zaznaczenie, "na-miejsce", "", { "/etc/fstab": "/etc/fstab", "/x": "/y", "/etc/hosts": "zle" }).targets, { "/etc/fstab": "/etc/fstab" });
  assert.equal(m.brRestoreTarget({ point: null, paths: [] }, "obok", "", null), null);
  assert.equal(m.brSelectionLabel(1), "1 wpis");
  assert.equal(m.brSelectionLabel(3), "3 wpisy");
  assert.equal(m.brSelectionLabel(5), "5 wpisów");
  assert.equal(m.brSelectionLabel(12), "12 wpisów");
  assert.equal(m.brSelectionLabel(22), "22 wpisy");
});

test("punkt obrazu maszyny wymaga otwarcia, punkt plikowy nie, uszkodzony nie jest przeglądany", () => {
  assert.equal(m.brNeedsOpening(PUNKTY[0]), true);
  assert.equal(m.brNeedsOpening(PUNKTY[1]), false);
  assert.equal(m.brNeedsOpening(PUNKTY[2]), false);
  assert.equal(m.brCanBrowse(PUNKTY[1]), false);
  assert.equal(m.brCanBrowse(PUNKTY[2]), true);
  assert.equal(m.brTypeLabel(PUNKTY[0]), "przyrostowa");
  assert.equal(m.brTypeLabel(PUNKTY[1]), "pełna");
  assert.equal(m.brTypeLabel(PUNKTY[2]), "pliki");
  assert.equal(m.brTypeLabel({ kind: "directory" }), "katalog");
  assert.equal(m.brVeeamId("veeam:816bb4df"), "816bb4df");
  assert.equal(m.brVeeamId("aio-baza:2026-10-21T02:34:43Z"), null);
  assert.deepEqual(m.brPointFromId("aio-baza:d:2026-10-13"), { source: "aio-baza", key: "d:2026-10-13" });
  assert.equal(m.brPointFromId("bez"), null);
});

test("wyniki szukania grupują się według kopii od najnowszej", () => {
  const wyniki = [
    { point: "p1", source: "a", created: "2026-10-19T00:00:00Z", path: "/b", name: "b" },
    { point: "p2", source: "a", created: "2026-10-21T00:00:00Z", path: "/z", name: "z" },
    { point: "p1", source: "a", created: "2026-10-19T00:00:00Z", path: "/a", name: "a" },
  ];
  const grupy = m.brSearchGroups(wyniki);
  assert.deepEqual(grupy.map((g) => [g.point, g.results.map((r) => r.path)]), [["p2", ["/z"]], ["p1", ["/a", "/b"]]]);
  assert.equal(m.brSearchValid("a"), false);
  assert.equal(m.brSearchValid(" ab "), true);
  assert.equal(m.brSearchValid(null), false);
});

test("historia przywracań: wiersz z wpisu dziennika", () => {
  const ok = m.brHistoryRow({ time: "t", result: "ok", mode: "na-miejsce", count: 2, point: "p", paths: ["/a"], message: "Przywrócono 2 wpisy." });
  assert.deepEqual([ok.ok, ok.mode, ok.count, ok.message], [true, "na miejsce", 2, "Przywrócono 2 wpisy."]);
  const zle = m.brHistoryRow({ time: "t", result: "odmowa:blad-wykonania", mode: "obok", paths: null });
  assert.deepEqual([zle.ok, zle.mode, zle.count, zle.paths, zle.message], [false, "obok", 0, [], "Nie przywrócono."]);
  assert.equal(m.brResultLabel("ok"), "Przywrócono");
  assert.equal(m.brResultLabel("odmowa:x"), "Nie udało się");
});

test("karty strony i okresy mają bezpieczne wartości domyślne", () => {
  assert.equal(m.brTab("szukanie"), "szukanie");
  assert.equal(m.brTab("cokolwiek"), "kopie");
  assert.equal(m.brTab(undefined), "kopie");
  assert.equal(m.brPeriod("30").days, 30);
  assert.equal(m.brPeriod("x").days, null);
  assert.deepEqual(m.BR_TABS, ["kopie", "przegladanie", "szukanie", "historia"]);
});
