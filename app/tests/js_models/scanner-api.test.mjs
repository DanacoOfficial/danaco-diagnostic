// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy klienta API strony „Skaner” z mockiem transportu w pamięci: ścieżki i parametry odczytów, pliki binarne, błędy kontraktu (503, 409, 422, 404) i nazwy akcji.
import { test } from "node:test";
import assert from "node:assert/strict";
import { SCANNER_ACTIONS, SCANNER_SERVER, scannerApiClient, scannerError } from "../../template/components/scanner/scanner-api.js";

function fakeTransport(responses) {
  const calls = [];
  const answer = (path) => Promise.resolve(responses[path.split("?")[0]] || { network: true, timeout: false, status: 404, data: { ok: false, kod: "nie-ma", komunikat: "Nie ma." } });
  return {
    calls,
    request: (path, o) => { calls.push({ path, method: o.method, kind: "json" }); return answer(path); },
    binary: (path) => { calls.push({ path, method: "GET", kind: "binary" }); return answer(path); },
  };
}

const ok = (data) => ({ network: true, timeout: false, status: 200, data });

test("odczyty: ścieżki z kontraktu, nazwy plików kodowane, strona podglądu w zapytaniu", async () => {
  const t = fakeTransport({
    "/api/printer/scan/capabilities": ok({ ok: true, capabilities: { sources: ["platen"] } }),
    "/api/printer/scan/status": ok({ ok: true, scanner: { state: "Idle" }, running: null, tasks: [] }),
    "/api/printer/scan/tasks": ok({ ok: true, running: null, progress: null, tasks: [] }),
    "/api/printer/scans": ok({ ok: true, scans: [], usage: { count: 0 } }),
    "/api/printer/scans/scan-20261021-080000-001.pdf/preview": { network: true, timeout: false, status: 200, data: null, blob: "BLOB" },
    "/api/printer/scans/scan-20261021-080000-001.pdf": { network: true, timeout: false, status: 200, data: null, blob: "PLIK" },
  });
  const client = scannerApiClient(t);
  assert.deepEqual(await client.capabilities(), { ok: true, data: { sources: ["platen"] } }, "możliwości rozpakowane z klucza capabilities");
  assert.equal((await client.status()).data.scanner.state, "Idle");
  assert.equal((await client.tasks()).data.running, null);
  assert.equal((await client.scans()).data.usage.count, 0);
  assert.deepEqual(await client.preview("scan-20261021-080000-001.pdf", 2), { ok: true, blob: "BLOB" });
  assert.deepEqual(await client.download("scan-20261021-080000-001.pdf"), { ok: true, blob: "PLIK" });
  assert.deepEqual(t.calls.map((c) => [c.kind, c.path]), [
    ["json", "/api/printer/scan/capabilities"], ["json", "/api/printer/scan/status"], ["json", "/api/printer/scan/tasks"], ["json", "/api/printer/scans"],
    ["binary", "/api/printer/scans/scan-20261021-080000-001.pdf/preview?page=2"], ["binary", "/api/printer/scans/scan-20261021-080000-001.pdf"],
  ]);
});

test("zadanie po identyfikatorze: obiekt pod kluczem task rozpakowany", async () => {
  const t = fakeTransport({ "/api/printer/scan/tasks": ok({ ok: true, task: { id: "t1", state: "running" } }) });
  const client = scannerApiClient(t);
  assert.deepEqual((await client.task("t1")).data, { id: "t1", state: "running" });
  assert.equal(t.calls[0].path, "/api/printer/scan/tasks?id=t1");
  const brak = scannerApiClient(fakeTransport({ "/api/printer/scan/capabilities": ok({ ok: true }) }));
  assert.equal((await brak.capabilities()).ok, false, "odpowiedź bez możliwości to błąd, a nie pusty obiekt");
});

test("błędy kontraktu: 503, 409, 422, 404, brak sieci i limit czasu", async () => {
  assert.match(scannerError({ network: true, status: 503, data: { error: "printer_unavailable" } }).text, /Komputer biurowy albo skaner nie odpowiada/);
  assert.equal(scannerError({ network: true, status: 409, data: { kod: "printer_scan_busy" } }).text.startsWith("Skaner jest zajęty"), true);
  assert.deepEqual(scannerError({ network: true, status: 422, data: { ok: false, kod: "printer_scan_preview", komunikat: "Podgląd nie jest możliwy. Pobierz plik." } }), { code: "printer_scan_preview", text: "Podgląd nie jest możliwy. Pobierz plik." });
  assert.equal(scannerError({ network: true, status: 404, data: { kod: "printer_scan_not_found" } }).code, "printer_scan_not_found");
  assert.equal(scannerError({ network: true, status: 404, data: null }).code, "not_found");
  assert.equal(scannerError({ network: true, status: 501, data: null }).code, "not_implemented");
  assert.equal(scannerError({ network: false, timeout: false }).text, "Nie udało się połączyć z usługą diagnostyki.");
  assert.equal(scannerError({ network: false, timeout: true }).text, "Usługa diagnostyki nie odpowiedziała na czas.");
  assert.equal(scannerError({ network: true, status: 418, data: "x" }).code, "unexpected");
  const client = scannerApiClient(fakeTransport({ "/api/printer/scans/scan-20261021-080000-001.pdf/preview": { network: true, timeout: false, status: 422, data: { ok: false, kod: "printer_scan_preview", komunikat: "Podgląd nie jest możliwy." }, blob: null } }));
  assert.deepEqual(await client.preview("scan-20261021-080000-001.pdf", 1), { ok: false, error: { code: "printer_scan_preview", text: "Podgląd nie jest możliwy." } });
});

test("stan skanera niedostępny: zadania w tle zostają w polu partial", async () => {
  const t = fakeTransport({ "/api/printer/scan/status": { network: true, timeout: false, status: 503, data: { ok: false, error: "printer_unavailable", kod: "printer_unavailable", komunikat: "Skaner nie odpowiada.", running: { id: "t9" }, tasks: [{ id: "t9" }] } } });
  const result = await scannerApiClient(t).status();
  assert.equal(result.ok, false);
  assert.equal(result.error.text, "Skaner nie odpowiada.");
  assert.deepEqual(result.partial.running, { id: "t9" });
});

test("akcje: nazwy z kontraktu usługi i cele bez dodatkowych pól", () => {
  assert.equal(SCANNER_SERVER, "danaco-server");
  assert.deepEqual(SCANNER_ACTIONS.start({ source: "adf" }), { akcja: "printer.scan.start", cel: { source: "adf" } });
  assert.deepEqual(SCANNER_ACTIONS.remove(["a.pdf", "b.jpg"]), { akcja: "printer.scan.delete", cel: { names: ["a.pdf", "b.jpg"] } });
});

test("akcje serwera: przygotowanie i wykonanie idą POST-em z serwerem, akcją, celem i tokenem; błąd usługi dostaje polski komunikat", async () => {
  const t = fakeTransport({
    "/api/akcje/przygotuj": ok({ ok: true, token: "tok-1", ryzyko: "niskie" }),
    "/api/akcje/wykonaj": { network: true, timeout: false, status: 410, data: { ok: false, kod: "token-niewazny", komunikat: "Token wygasł." } },
  });
  const client = scannerApiClient(t);
  const prepared = await client.actionPrepare(SCANNER_ACTIONS.remove(["a.pdf"]));
  assert.deepEqual(prepared, { ok: true, data: { ok: true, token: "tok-1", ryzyko: "niskie" } });
  assert.deepEqual(t.calls[0], { path: "/api/akcje/przygotuj", method: "POST", kind: "json" });
  const done = await client.actionExecute("tok-1");
  assert.deepEqual(done, { ok: false, error: { code: "token-niewazny", text: "Token wygasł." } });
});
