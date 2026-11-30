// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy klienta API karty „Drukarka” z mockiem transportu w pamięci: ścieżki i treści żądań z kontraktu, błędy 503/502/501 i błędy usługi, akcje.
import { test } from "node:test";
import assert from "node:assert/strict";
import { PRINTER_ACTIONS, PRINTER_OPTIONAL_CODES, PRINTER_SERVER, printerApiClient, printerError } from "../../template/components/printer/printer-api.js";

function fakeTransport(responses) {
  const calls = [];
  const answer = (path) => Promise.resolve(responses[path.split("?")[0]] || { network: true, timeout: false, status: 404, data: { ok: false, kod: "nie-ma", komunikat: "Nie ma." } });
  return {
    calls,
    request: (path, o) => { calls.push({ path, method: o.method, body: o.body }); return answer(path); },
    upload: (path, file) => { calls.push({ path, method: "UPLOAD", body: file.name }); return answer(path); },
  };
}

const ok = (data) => ({ network: true, timeout: false, status: 200, data });

test("odczyty: ścieżki i parametry z kontraktu, dane bez zmian", async () => {
  const t = fakeTransport({ "/api/printer/status": ok({ online: true, state: "idle" }), "/api/printer/status/history": ok([]), "/api/printer/config/page": ok({ path: "/hp/x", fields: [] }) });
  const client = printerApiClient(t);
  assert.deepEqual(await client.status(), { ok: true, data: { online: true, state: "idle" } });
  await client.statusHistory(24);
  await client.configPage("/hp/device/DefaultPrintOptions/Index");
  await client.job(17);
  assert.deepEqual(t.calls.map((c) => [c.method, c.path]), [
    ["GET", "/api/printer/status"], ["GET", "/api/printer/status/history?hours=24"],
    ["GET", "/api/printer/config/page?path=%2Fhp%2Fdevice%2FDefaultPrintOptions%2FIndex"], ["GET", "/api/printer/jobs?id=17"],
  ]);
});

test("obiekty pod kluczem usługi: job, page, password i validation rozpakowane dla widoku", async () => {
  const t = fakeTransport({
    "/api/printer/jobs": ok({ ok: true, job: { job_id: 17, state: "processing" } }),
    "/api/printer/config/page": ok({ ok: true, page: { path: "/hp/x", fields: [], locked: false } }),
    "/api/printer/password/status": ok({ ok: true, password: { set: true, changed_at: null } }),
    "/api/printer/print/validate": ok({ ok: true, validation: { ok: false, errors: ["Brak A3."], warnings: ["Uwaga."] } }),
  });
  const client = printerApiClient(t);
  assert.deepEqual((await client.job(17)).data, { job_id: 17, state: "processing" });
  assert.deepEqual((await client.configPage("/hp/x")).data, { path: "/hp/x", fields: [], locked: false });
  assert.deepEqual((await client.passwordStatus()).data, { set: true, changed_at: null });
  const v = await client.validatePrint("/k/a.pdf", "a3-simplex", 1);
  assert.deepEqual([v.ok, v.data.ok, v.data.warnings], [true, false, ["Brak A3.", "Uwaga."]]);
});

test("sprawdzenie wydruku: POST z file_id, preset i copies", async () => {
  const t = fakeTransport({ "/api/printer/print/validate": ok({ ok: true, warnings: [] }) });
  const r = await printerApiClient(t).validatePrint("/srv/a.pdf", "a4-duplex", 2);
  assert.equal(r.ok, true);
  assert.deepEqual(t.calls[0], { path: "/api/printer/print/validate", method: "POST", body: { file_id: "/srv/a.pdf", preset: "a4-duplex", copies: 2 } });
});

test("wysłanie pliku: istniejący mechanizm /api/pliki/wyslij na serwerze drukarki, bez nadpisywania", async () => {
  const t = fakeTransport({ "/api/pliki/wyslij": ok({ ok: true, sciezka: "/k/list.pdf", rozmiar: 3 }) });
  const r = await printerApiClient(t).upload({ name: "list ąę.pdf" }, "/k", () => {});
  assert.equal(r.data.sciezka, "/k/list.pdf");
  const params = new URLSearchParams(t.calls[0].path.split("?")[1]);
  assert.deepEqual(Object.fromEntries(params), { serwer: PRINTER_SERVER, katalog: "/k", nazwa: "list ąę.pdf", nadpisz: "0" });
});

test("błędy kontraktu i usługi: 503, 502, 501, {kod, komunikat}, sieć i limit czasu", async () => {
  const t = fakeTransport({
    "/api/printer/status": { network: true, timeout: false, status: 503, data: { error: "printer_unavailable" } },
    "/api/printer/backups": { network: true, timeout: false, status: 502, data: { error: "printer_auth" } },
    "/api/printer/presets": { network: true, timeout: false, status: 501, data: { error: "not_implemented" } },
    "/api/printer/password/status": { network: true, timeout: false, status: 401, data: { ok: false, kod: "sesja-wygasla", komunikat: "Sesja wygasła." } },
    "/api/printer/config/groups": { network: false, timeout: true, status: 0, data: null },
  });
  const c = printerApiClient(t);
  assert.equal((await c.status()).error.code, "printer_unavailable");
  assert.match((await c.status()).error.text, /Komputer biurowy albo drukarka/);
  assert.equal((await c.backups()).error.code, "printer_auth");
  assert.equal((await c.presets()).error.code, "not_implemented");
  assert.deepEqual((await c.passwordStatus()).error, { code: "sesja-wygasla", text: "Sesja wygasła." });
  assert.match((await c.configGroups()).error.text, /nie odpowiedziała na czas/);
  assert.equal((await c.restoreChecklist()).error.code, "nie-ma");
  assert.equal(printerError({ network: true, status: 503, data: "<html>" }).code, "printer_unavailable");
  assert.match(printerError({ network: true, status: 500, data: null }).text, /HTTP 500/);
});

test("odpowiedź 200 z ok: false i kodem jest błędem, bez kodu jest wynikiem (odmowa Validate-Job)", async () => {
  const t = fakeTransport({ "/api/printer/status": ok({ ok: false, kod: "blad-wykonania", komunikat: "Coś poszło nie tak." }), "/api/printer/print/validate": ok({ ok: false, warnings: ["Brak A3."] }) });
  assert.deepEqual(await printerApiClient(t).status(), { ok: false, error: { code: "blad-wykonania", text: "Coś poszło nie tak." } });
  assert.deepEqual(await printerApiClient(t).validatePrint("/a.pdf", "a3", 1), { ok: true, data: { ok: false, warnings: ["Brak A3."] } });
});

test("akcje: nazwy i parametry z kontraktu; hasło nigdy nie jest parametrem; wynik akcji także w `szczegoly`", () => {
  assert.deepEqual(PRINTER_ACTIONS.backupCreate(), { akcja: "printer.backup.create", cel: {} });
  assert.deepEqual(PRINTER_ACTIONS.backupRestore("20261021-052544"), { akcja: "printer.backup.restore", cel: { id: "20261021-052544" } });
  assert.deepEqual(PRINTER_ACTIONS.backupDelete("x"), { akcja: "printer.backup.delete", cel: { id: "x" } });
  assert.deepEqual(PRINTER_ACTIONS.print("/a.pdf", "c5", 1), { akcja: "printer.print", cel: { file_id: "/a.pdf", preset: "c5", copies: 1 } });
  assert.deepEqual(PRINTER_ACTIONS.configApply("/hp/x", { A: null }), { akcja: "printer.config.apply", cel: { path: "/hp/x", changes: { A: null } } });
  assert.deepEqual(PRINTER_ACTIONS.configRevert("e1"), { akcja: "printer.config.revert", cel: { entry_id: "e1" } });
  assert.deepEqual(PRINTER_ACTIONS.passwordChange(), { akcja: "printer.password.change", cel: {} });
  assert.deepEqual(PRINTER_ACTIONS.jobCancel([101, 102]), { akcja: "printer.job.cancel", cel: { job_ids: [101, 102] } });
});

test("nowe odczyty (kolejka, harmonogram i porównanie kopii): ścieżki z kontraktu, obiekty rozpakowane, brak funkcji w usłudze to kod do rozpoznania", async () => {
  const t = fakeTransport({
    "/api/printer/queue": ok({ ok: true, jobs: [{ id: 101 }] }),
    "/api/printer/backups/schedule": ok({ ok: true, schedule: { enabled: true, interval: "tydzień" } }),
    "/api/printer/backups/compare": ok({ ok: true, compare: { identical: true, changes: [] } }),
  });
  const client = printerApiClient(t);
  assert.deepEqual((await client.queue()).data, { ok: true, jobs: [{ id: 101 }] });
  assert.deepEqual((await client.backupSchedule()).data, { enabled: true, interval: "tydzień" });
  assert.deepEqual((await client.backupCompare("20261021-052544", "20261014-030000")).data, { identical: true, changes: [] });
  assert.deepEqual(t.calls.map((c) => c.path), ["/api/printer/queue", "/api/printer/backups/schedule", "/api/printer/backups/compare?a=20261021-052544&b=20261014-030000"]);
  const missing = fakeTransport({ "/api/printer/queue": { network: true, timeout: false, status: 404, data: null }, "/api/printer/backups/schedule": { network: true, timeout: false, status: 501, data: { error: "not_implemented" } } });
  const c2 = printerApiClient(missing);
  assert.ok(PRINTER_OPTIONAL_CODES.includes((await c2.queue()).error.code), "404 bez treści");
  assert.ok(PRINTER_OPTIONAL_CODES.includes((await c2.backupSchedule()).error.code), "501 not_implemented");
  const unknownRoute = printerApiClient(fakeTransport({ "/api/printer/queue": { network: true, timeout: false, status: 404, data: { ok: false, kod: "nie-ma", komunikat: "Nie ma takiej strony." } } }));
  assert.ok(PRINTER_OPTIONAL_CODES.includes((await unknownRoute.queue()).error.code), "nieznana trasa usługi odpowiada kodem `nie-ma`");
  assert.equal(PRINTER_OPTIONAL_CODES.includes("printer_unavailable"), false, "brak łączności z drukarką nie jest brakiem funkcji");
});

test("akcje serwera: przygotowanie wysyła serwer, akcję i cel, wykonanie — sam token", async () => {
  const t = fakeTransport({ "/api/akcje/przygotuj": ok({ ok: true, token: "printer-1" }), "/api/akcje/wykonaj": ok({ ok: true, komunikat: "Zlecenia anulowane." }) });
  const client = printerApiClient(t);
  assert.equal((await client.actionPrepare(PRINTER_ACTIONS.jobCancel([7]))).data.token, "printer-1");
  assert.equal((await client.actionExecute("printer-1")).data.komunikat, "Zlecenia anulowane.");
  assert.deepEqual(t.calls.map((c) => [c.method, c.path, c.body]), [
    ["POST", "/api/akcje/przygotuj", { serwer: PRINTER_SERVER, akcja: "printer.job.cancel", cel: { job_ids: [7] } }], ["POST", "/api/akcje/wykonaj", { token: "printer-1" }],
  ]);
});
