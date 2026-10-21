// Testy klienta API „Sprzedaż” z mockiem transportu w pamięci: ścieżki i parametry zapytań, mapowanie błędów usługi, brak żądań innych niż GET.
import { test } from "node:test";
import assert from "node:assert/strict";
import { salesApiClient, salesError } from "../../szablon/komponenty/sales/sales-api.js";

function fakeTransport(responses) {
  const calls = [];
  return {
    calls,
    request: (path, o) => {
      calls.push({ path, method: o.method, timeoutMs: o.timeoutMs });
      return Promise.resolve(responses[path.split("?")[0]] || { network: true, timeout: false, status: 404, data: { ok: false, kod: "nie-ma", komunikat: "Nie ma takiego zestawienia." } });
    },
  };
}

const ok = (data) => ({ network: true, timeout: false, status: 200, data: Object.assign({ ok: true }, data) });

test("odczyty: ścieżki, parametry i dane bez zmian; wszystkie żądania to GET", async () => {
  const t = fakeTransport({
    "/api/sprzedaz/przeglad": ok({ okres: "7" }), "/api/sprzedaz/transakcje": ok({ razem: 3 }), "/api/sprzedaz/subskrypcje": ok({ zdarzenia: [] }),
    "/api/sprzedaz/zrodla": ok({ zrodla: [] }), "/api/sprzedaz/konwersja": ok({ platformy: [] }),
  });
  const client = salesApiClient(t);
  assert.deepEqual(await client.overview("7", false), { ok: true, data: { ok: true, okres: "7" } });
  await client.overview("30", true);
  await client.transactions({ okres: "30", platforma: "lex", q: "a b", strona: "2", status: "" }, false);
  await client.subscriptions("dzis", false);
  await client.sources();
  await client.conversion("miesiac", true);
  assert.deepEqual(t.calls.map((c) => [c.method, c.path]), [
    ["GET", "/api/sprzedaz/przeglad?okres=7"], ["GET", "/api/sprzedaz/przeglad?okres=30&wymus=1"],
    ["GET", "/api/sprzedaz/transakcje?okres=30&platforma=lex&q=a+b&strona=2"], ["GET", "/api/sprzedaz/subskrypcje?okres=dzis"],
    ["GET", "/api/sprzedaz/zrodla"], ["GET", "/api/sprzedaz/konwersja?okres=miesiac&wymus=1"],
  ]);
  assert.ok(t.calls.every((c) => c.timeoutMs >= 60000));
});

test("błędy usługi: komunikat po polsku i kod; brak klucza oznacza problem klucza", async () => {
  const brakKlucza = { network: true, timeout: false, status: 503, data: { ok: false, kod: "stripe-brak-klucza", komunikat: "Brak klucza Stripe tylko do odczytu." } };
  const client = salesApiClient(fakeTransport({ "/api/sprzedaz/przeglad": brakKlucza }));
  const r = await client.overview("30", false);
  assert.equal(r.ok, false);
  assert.deepEqual(r.error, { code: "stripe-brak-klucza", text: "Brak klucza Stripe tylko do odczytu.", keyProblem: true });
  const inny = salesError({ network: true, timeout: false, status: 502, data: { ok: false, kod: "stripe-odmowa", komunikat: "Stripe odmówił dostępu." } });
  assert.equal(inny.keyProblem, false);
});

test("błędy transportu i nieznane odpowiedzi", () => {
  assert.deepEqual(salesError({ network: false, timeout: true }), { code: "network", text: "Usługa diagnostyki nie odpowiedziała na czas." });
  assert.equal(salesError({ network: false, timeout: false }).text, "Nie udało się połączyć z usługą diagnostyki.");
  assert.equal(salesError(null).code, "network");
  assert.equal(salesError({ network: true, status: 404, data: null }).code, "not_found");
  assert.match(salesError({ network: true, status: 500, data: "x" }).text, /HTTP 500/);
});

test("odpowiedź 200 bez ok: true nie jest sukcesem", async () => {
  const client = salesApiClient(fakeTransport({ "/api/sprzedaz/zrodla": { network: true, timeout: false, status: 200, data: { zrodla: [] } } }));
  const r = await client.sources();
  assert.equal(r.ok, false);
});
