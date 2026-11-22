// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy klienta API strony „Chmura” z mockiem transportu w pamięci: ścieżki i parametry żądań, odświeżanie, błędy usługi, adres pobrania i akcje z potwierdzeniem.
import { test } from "node:test";
import assert from "node:assert/strict";
import { CLOUD_ACTIONS, cloudApiClient, cloudDownloadUrl, cloudError } from "../../template/components/cloud/cloud-api.js";

function fakeTransport(responses) {
  const calls = [];
  return {
    calls,
    request: (path, o) => {
      calls.push({ path, method: o.method, body: o.body, timeoutMs: o.timeoutMs });
      return Promise.resolve(responses[path.split("?")[0]] || { network: true, timeout: false, status: 404, data: { ok: false, kod: "nie-ma", komunikat: "Nie ma takiej strony." } });
    },
  };
}

const ok = (data) => ({ network: true, timeout: false, status: 200, data: Object.assign({ ok: true }, data) });

test("odczyty: ścieżki, odświeżanie na żądanie i parametry listy obiektów", async () => {
  const t = fakeTransport({ "/api/cloud/ovh": ok({ dane: {} }), "/api/cloud/cloudflare": ok({}), "/api/cloud/cloudflare/strefa": ok({}), "/api/cloud/huggingface": ok({}), "/api/cloud/obiekty": ok({}), "/api/cloud/magazyny": ok({}), "/api/cloud/limity": ok({}) });
  const client = cloudApiClient(t);
  assert.deepEqual((await client.ovh(false)).data.ok, true);
  await client.ovh(true);
  await client.cloudflare();
  await client.cloudflareZone("a".repeat(32), true);
  await client.huggingface();
  await client.objects("danaco-modele", "modele/a b/", "tok/n=", false);
  await client.objects("danaco-modele", "", null, true);
  await client.storage();
  await client.limits();
  assert.deepEqual(t.calls.map((c) => [c.method, c.path]), [
    ["GET", "/api/cloud/ovh"], ["GET", "/api/cloud/ovh?odswiez=1"], ["GET", "/api/cloud/cloudflare"], ["GET", "/api/cloud/cloudflare/strefa?id=" + "a".repeat(32) + "&odswiez=1"],
    ["GET", "/api/cloud/huggingface"], ["GET", "/api/cloud/obiekty?zasobnik=danaco-modele&prefiks=modele%2Fa+b%2F&token=tok%2Fn%3D"], ["GET", "/api/cloud/obiekty?zasobnik=danaco-modele&odswiez=1"],
    ["GET", "/api/cloud/magazyny"], ["GET", "/api/cloud/limity"],
  ]);
  assert.ok(t.calls[0].timeoutMs >= 60000, "odczyt OVH potrzebuje długiego limitu czasu");
});

test("link pobrania niesie jednorazowy token w adresie, nie klucze dostawcy", async () => {
  const t = fakeTransport({ "/api/cloud/obiekt/pobierz": ok({ token: "t0k/en+x", rozmiar_b: 5, nazwa: "a.bin" }) });
  const result = await cloudApiClient(t).downloadToken("danaco-modele", "modele/a.bin");
  assert.deepEqual(result.data.token, "t0k/en+x");
  assert.deepEqual([t.calls[0].method, t.calls[0].body], ["POST", { zasobnik: "danaco-modele", klucz: "modele/a.bin" }]);
  assert.equal(cloudDownloadUrl("https://diagnostic.example", "t0k/en+x"), "https://diagnostic.example/api/cloud/obiekt/plik?t=t0k%2Fen%2Bx");
});

test("błędy: komunikat usługi ma pierwszeństwo, potem opis kodu, sieć i limit czasu", async () => {
  const brak = { network: true, timeout: false, status: 503, data: { ok: false, kod: "chmura-brak-danych", komunikat: "Brak pliku z kluczami /etc/danaco/secrets/api/ovh.env." } };
  assert.deepEqual(cloudError(brak), { code: "chmura-brak-danych", text: "Brak pliku z kluczami /etc/danaco/secrets/api/ovh.env." });
  assert.deepEqual(cloudError({ network: true, status: 429, data: { ok: false, kod: "chmura-limit" } }).text, "Strona wyczerpała limit zapytań do dostawcy. Spróbuj za chwilę.");
  assert.deepEqual(cloudError({ network: false, timeout: true }), { code: "network", text: "Usługa diagnostyki nie odpowiedziała na czas." });
  assert.deepEqual(cloudError({ network: false, timeout: false }).text, "Nie udało się połączyć z usługą diagnostyki.");
  assert.equal(cloudError({ network: true, status: 404, data: null }).code, "not_found");
  assert.match(cloudError({ network: true, status: 502, data: "html" }).text, /HTTP 502/);
  const client = cloudApiClient(fakeTransport({ "/api/cloud/ovh": brak }));
  const result = await client.ovh();
  assert.deepEqual([result.ok, result.error.code], [false, "chmura-brak-danych"]);
  const sesja = await cloudApiClient(fakeTransport({ "/api/cloud/ovh": { network: true, status: 401, data: { ok: false, kod: "sesja-wygasla", komunikat: "Zaloguj się na stronie diagnostyki." } } })).ovh();
  assert.equal(sesja.error.code, "sesja-wygasla");
});

test("odpowiedź 200 z ok: false to błąd, a 200 bez pola ok przechodzi", async () => {
  const klient = cloudApiClient(fakeTransport({ "/api/cloud/limity": { network: true, status: 200, data: { ok: false, kod: "x", komunikat: "Odmowa." } }, "/api/cloud/magazyny": { network: true, status: 200, data: { dane: 1 } } }));
  assert.equal((await klient.limits()).ok, false);
  assert.equal((await klient.storage()).ok, true);
});

test("akcje z potwierdzeniem: nazwy i cele zgodne z kontraktem usługi", () => {
  assert.deepEqual(CLOUD_ACTIONS.upload("/danaco-server/danaco-cloud/a.bin", "danaco-modele", "modele/a.bin", false),
    { akcja: "cloud.object.upload", cel: { dostawca: "huggingface", zasobnik: "danaco-modele", klucz: "modele/a.bin", sciezka: "/danaco-server/danaco-cloud/a.bin", nadpisz: false } });
  assert.equal(CLOUD_ACTIONS.upload("/x", "bb", "k", 1).cel.nadpisz, true);
  assert.deepEqual(CLOUD_ACTIONS.remove("danaco-modele", ["a", "b"]), { akcja: "cloud.object.delete", cel: { dostawca: "huggingface", zasobnik: "danaco-modele", klucze: ["a", "b"] } });
});

test("akcje DNS: nazwy i cele zgodne z kontraktem usługi (strefa, rekord, pola, sprawdzenie w DNS)", () => {
  const zone = "a".repeat(32);
  const record = "1".repeat(32);
  const fields = { nazwa: "www", wartosc: "203.0.113.5", ttl: 300, proxy: false, priorytet: null, komentarz: null };
  assert.deepEqual(CLOUD_ACTIONS.dnsCreate(zone, "A", fields, true), { akcja: "cloud.dns.create", cel: Object.assign({ strefa_id: zone, typ: "A", sprawdz_dns: true }, fields) });
  assert.deepEqual(CLOUD_ACTIONS.dnsUpdate(zone, record, fields, false), { akcja: "cloud.dns.update", cel: Object.assign({ strefa_id: zone, rekord_id: record, sprawdz_dns: false }, fields) });
  assert.deepEqual(CLOUD_ACTIONS.dnsDelete(zone, record, true), { akcja: "cloud.dns.delete", cel: { strefa_id: zone, rekord_id: record, sprawdz_dns: true } });
  assert.deepEqual(CLOUD_ACTIONS.dnsProxy(zone, record, 1, true), { akcja: "cloud.dns.proxy-toggle", cel: { strefa_id: zone, rekord_id: record, proxy: true, sprawdz_dns: true } });
  assert.equal(CLOUD_ACTIONS.dnsCreate(zone, "A", fields).cel.sprawdz_dns, false);
});

test("cofnięcie DNS przekazuje akcję odwrotną z usługi bez zmian, a historia pyta o strefę", async () => {
  const inverse = { akcja: "cloud.dns.delete", cel: { strefa_id: "a".repeat(32), rekord_id: "1".repeat(32), cofniecie_wpisu: "0123456789abcdef", sprawdz_dns: true } };
  assert.deepEqual(CLOUD_ACTIONS.dnsUndo(inverse), inverse);
  const transport = fakeTransport({ "/api/cloud/dns/historia": ok({ wpisy: [] }) });
  const result = await cloudApiClient(transport).dnsHistory("a".repeat(32));
  assert.equal(result.ok, true);
  assert.equal(transport.calls[0].path, "/api/cloud/dns/historia?strefa=" + "a".repeat(32));
  assert.equal(transport.calls[0].method, "GET");
});
