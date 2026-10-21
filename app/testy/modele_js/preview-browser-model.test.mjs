// Testy modelu strony „Przeglądarka” bez DOM: drzewo projektów, wybór z adresu, normalizacja adresu, historia, kody odpowiedzi, komunikaty ramki, skala.
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  PREVIEW_DEVICES, PREVIEW_HISTORY_MAX, previewDate, previewDevice, previewDuration, previewFrameBlocked, previewFrameMessage, previewFrameSrc, previewHistoryAdd, previewHistoryLoad,
  previewNormalizeAddress, previewParamsFromSelection, previewPingAddress, previewScale, previewSelectionFromAddress, previewSelectionFromParams, previewShotWidth, previewSize,
  previewStatusInfo, previewTicketFresh, previewTree, previewUrlWithPath,
} from "../../szablon/komponenty/preview-browser/preview-browser-model.js";
import { previewApiClient, previewError } from "../../szablon/komponenty/preview-browser/preview-browser-api.js";

const TARGETS = {
  projekty: [
    {
      projekt: "danaco-group", produkcja: "r1", przedsionek: "r2", produkcja_adres: "https://www.danaco-group.pl/", przedsionek_adres: "https://test.danaco-group.pl/", produkcja_uwierzytelnienie: "brak", przedsionek_uwierzytelnienie: "brak",
      podglad_statyczny_adres: "https://previews.danaco-group.pl/danaco-group/", liczba_wydan: 4,
      wydania: [
        { id: "r1", wersja: "aaaa1111", commit: "a".repeat(40), stan: "na-produkcji", data: "2026-10-01T10:00:00Z", adres: "https://www.danaco-group.pl/", zrodlo_adresu: "produkcja" },
        { id: "r2", wersja: "bbbb2222", commit: "b".repeat(40), stan: "w-przedsionku", data: "2026-10-05T10:00:00Z", adres: "https://test.danaco-group.pl/", zrodlo_adresu: "przedsionek" },
        { id: "r3", wersja: "cccc3333", commit: "c".repeat(40), stan: "kandydat", data: "2026-10-06T09:00:00Z", adres: null },
        { id: "r0", wersja: "0000aaaa", commit: null, stan: "nieudany", data: "2026-09-30T09:00:00Z", adres: null },
      ],
    },
    { projekt: "danaco-nexus-1.0-nexus", produkcja: null, przedsionek: null, produkcja_adres: "https://app.danaco-nexus.pl/", przedsionek_adres: "https://test-app.danaco-nexus.pl/", produkcja_uwierzytelnienie: "brak", przedsionek_uwierzytelnienie: "czesciowe", wydania: [], bez_rejestru: true },
  ],
  inne_witryny: [{ host: "hp.danaco-group.pl", adres: "https://hp.danaco-group.pl/", uwierzytelnienie: "basic", serwer: "danaco-server" }, { host: "danaco-group.pl", adres: "https://danaco-group.pl/", uwierzytelnienie: "brak", serwer: "danaco-server" }],
};

test("normalizacja adresu: https, bez danych logowania, portów i adresów IP", () => {
  assert.deepEqual(previewNormalizeAddress("test.danaco-group.pl/a?x=1#h"), { ok: true, url: "https://test.danaco-group.pl/a?x=1" });
  assert.equal(previewNormalizeAddress("http://www.danaco-group.pl").url, "https://www.danaco-group.pl/");
  assert.equal(previewNormalizeAddress("  https://Test.Danaco-Group.pl  ").url, "https://test.danaco-group.pl/");
  for (const zly of ["", "   ", "ftp://x.example.pl/", "javascript:alert(1)", "https://u:p@x.example.pl/", "https://x.example.pl:8443/", "https://127.0.0.1/", "https://localhost/", "https://x y.pl/", "https://" + "a".repeat(2100) + ".pl", "file:///etc/passwd", "https://[::1]/", null, 5]) {
    assert.equal(previewNormalizeAddress(zly).ok, false, String(zly).slice(0, 30));
    assert.ok(previewNormalizeAddress(zly).error);
  }
});

test("drzewo: produkcja, przedsionek i kandydaci z powodem braku adresu, pozostałe witryny osobno", () => {
  const tree = previewTree(TARGETS, "");
  assert.equal(tree.groups.length, 2);
  const group = tree.groups[0];
  assert.equal(group.production.url, "https://www.danaco-group.pl/");
  assert.equal(group.staging.host, "test.danaco-group.pl");
  assert.deepEqual(group.candidates.map((c) => [c.id, c.state, c.available]), [["r2", "w-przedsionku", true], ["r3", "kandydat", false], ["r0", "nieudany", false]]);
  assert.match(group.candidates[1].reason, /nie jest teraz w przedsionku/);
  assert.match(group.candidates[2].reason, /nie przeszło testu/);
  assert.equal(group.candidates[0].version, "bbbb2222");
  assert.equal(tree.groups[1].withoutRegistry, true);
  assert.equal(tree.groups[1].staging.note, "Część strony wymaga hasła.");
  assert.deepEqual(tree.others.map((o) => o.host), ["hp.danaco-group.pl", "danaco-group.pl"]);
  assert.equal(tree.others[0].note, "Strona wymaga hasła.");
});

test("drzewo: filtr po nazwie projektu, wersji i hoście; puste dane nie psują widoku", () => {
  assert.deepEqual(previewTree(TARGETS, "bbbb").groups.map((g) => g.id), ["danaco-group"]);
  assert.deepEqual(previewTree(TARGETS, "test-app").groups.map((g) => g.id), ["danaco-nexus-1.0-nexus"]);
  assert.deepEqual(previewTree(TARGETS, "hp.").others.map((o) => o.host), ["hp.danaco-group.pl"]);
  assert.equal(previewTree(TARGETS, "nic-takiego").total, 0);
  for (const dane of [null, undefined, {}, { projekty: "x", inne_witryny: 5 }]) assert.equal(previewTree(dane, "").total, 0);
});

test("wybór z adresu strony: url, projekt, kandydat", () => {
  const tree = previewTree(TARGETS, "");
  assert.deepEqual(previewSelectionFromParams(tree, { url: "https://test.danaco-group.pl/x" }).left.url, "https://test.danaco-group.pl/x");
  assert.match(previewSelectionFromParams(tree, { url: "ftp://x" }).error, /https/);
  const project = previewSelectionFromParams(tree, { projekt: "danaco-group" });
  assert.equal(project.left.url, "https://www.danaco-group.pl/");
  assert.equal(project.right, null);
  const compare = previewSelectionFromParams(tree, { projekt: "danaco-group", kandydat: "r2" });
  assert.deepEqual([compare.left.url, compare.right.url], ["https://www.danaco-group.pl/", "https://test.danaco-group.pl/"]);
  assert.equal(previewSelectionFromParams(tree, { projekt: "danaco-group", kandydat: "bbbb2222" }).right.url, "https://test.danaco-group.pl/");
  const noAddress = previewSelectionFromParams(tree, { projekt: "danaco-group", kandydat: "r3" });
  assert.equal(noAddress.right, null);
  assert.match(noAddress.error, /nie jest teraz w przedsionku/);
  assert.match(previewSelectionFromParams(tree, { projekt: "danaco-group", kandydat: "zly" }).error, /Nie ma takiego kandydata/);
  assert.match(previewSelectionFromParams(tree, { projekt: "nie-ma" }).error, /Nie ma takiego projektu/);
  assert.deepEqual(previewSelectionFromParams(tree, {}), { left: null, right: null });
});

test("parametry adresu odtwarzają wybór (projekt, kandydat albo url)", () => {
  const tree = previewTree(TARGETS, "");
  const compare = previewSelectionFromParams(tree, { projekt: "danaco-group", kandydat: "r2" });
  assert.deepEqual(previewParamsFromSelection(compare, tree), { url: null, projekt: "danaco-group", kandydat: "r2" });
  const production = previewSelectionFromParams(tree, { projekt: "danaco-group" });
  assert.deepEqual(previewParamsFromSelection(production, tree), { url: null, projekt: "danaco-group", kandydat: null });
  const free = previewSelectionFromAddress("https://sip-lex.pl/x");
  assert.deepEqual(previewParamsFromSelection(free, tree), { url: "https://sip-lex.pl/x", projekt: null, kandydat: null });
  assert.deepEqual(previewParamsFromSelection(null, tree), { url: null, projekt: null, kandydat: null });
});

test("historia paska: bez powtórzeń z rzędu, limit, odczyt odporny na śmieci", () => {
  let list = [];
  list = previewHistoryAdd(list, "https://a.example.pl/");
  list = previewHistoryAdd(list, "https://a.example.pl/");
  list = previewHistoryAdd(list, "https://b.example.pl/");
  assert.deepEqual(list, ["https://a.example.pl/", "https://b.example.pl/"]);
  for (let i = 0; i < 50; i += 1) list = previewHistoryAdd(list, "https://h" + i + ".example.pl/");
  assert.equal(list.length, PREVIEW_HISTORY_MAX);
  assert.equal(list[list.length - 1], "https://h49.example.pl/");
  assert.deepEqual(previewHistoryLoad(JSON.stringify(["https://a.example.pl/", 5, "javascript:x", "https://127.0.0.1/"])), ["https://a.example.pl/"]);
  for (const zle of ["", "nie json", "{}", "null"]) assert.deepEqual(previewHistoryLoad(zle), []);
});

test("kod odpowiedzi, czas i rozmiar", () => {
  assert.equal(previewStatusInfo(200).tone, "ok");
  assert.equal(previewStatusInfo(301).tone, "info");
  assert.equal(previewStatusInfo(401).tone, "uwaga");
  assert.match(previewStatusInfo(401).description, /odmawia dostępu/);
  assert.equal(previewStatusInfo(502).tone, "krytyczne");
  assert.equal(previewStatusInfo(0).text, "Brak odpowiedzi");
  assert.equal(previewStatusInfo("200").text, "Brak odpowiedzi");
  assert.equal(previewDuration(143), "143 ms");
  assert.equal(previewDuration(1234), "1,2 s");
  assert.equal(previewDuration(NaN), "—");
  assert.equal(previewSize(512), "512 B");
  assert.equal(previewSize(2048), "2,0 KB");
  assert.equal(previewSize(3 * 1048576), "3,0 MB");
  assert.equal(previewDate("2026-10-05T10:00:00Z"), "05.10.2026");
  assert.equal(previewDate(null), null);
});

test("szerokości urządzeń, zrzut 400/1366 i skala", () => {
  assert.deepEqual(PREVIEW_DEVICES.map((d) => d.width), [400, 820, 1366, null]);
  assert.equal(previewDevice("tablet").width, 820);
  assert.equal(previewDevice("nie-ma").id, "fit");
  assert.equal(previewShotWidth(previewDevice("phone")), 400);
  assert.equal(previewShotWidth(previewDevice("tablet")), 1366);
  assert.equal(previewShotWidth(previewDevice("fit")), 1366);
  assert.equal(previewScale(2000, 1366), 1);
  assert.equal(previewScale(683, 1366), 0.5);
  assert.equal(previewScale(500, null), 1);
  assert.ok(previewScale(10, 1366) >= 0.1);
});

test("bilet i adres ramki: ważność, ping, składanie adresu", () => {
  const now = 1_000_000;
  assert.equal(previewTicketFresh({ expiresAt: now + 61_000 }, now), true);
  assert.equal(previewTicketFresh({ expiresAt: now + 59_000 }, now), false);
  assert.equal(previewTicketFresh(null, now), false);
  assert.equal(previewTicketFresh({ expiresAt: "x" }, now), false);
  const frame = "/api/przegladarka/ramka/abc.def/strona?q=1";
  assert.equal(previewFrameSrc("https://d.example.pl", frame, 3), "https://d.example.pl" + frame + "&_dpb=3");
  assert.equal(previewFrameSrc("", "/api/przegladarka/ramka/abc.def/", 0), "/api/przegladarka/ramka/abc.def/");
  assert.equal(previewFrameSrc("https://d.example.pl", "https://obcy.example.org/", 1), null);
  assert.equal(previewFrameSrc("https://d.example.pl", "/api/stan", 1), null);
  assert.equal(previewPingAddress(frame), "/api/przegladarka/ramka/abc.def/__dpb/ping");
  assert.equal(previewPingAddress("/api/stan"), null);
});

test("ramka zablokowana nagłówkiem dołożonym przed Diagnostic", () => {
  const headers = (h) => (name) => h[name] || null;
  assert.equal(previewFrameBlocked(headers({})).blocked, false);
  assert.equal(previewFrameBlocked(headers({ "x-frame-options": "DENY" })).blocked, true);
  assert.match(previewFrameBlocked(headers({ "x-frame-options": "DENY" })).reason, /X-Frame-Options/);
  assert.equal(previewFrameBlocked(headers({ "content-security-policy": "frame-ancestors 'none'" })).blocked, true);
  assert.equal(previewFrameBlocked(headers({ "content-security-policy": "frame-ancestors 'self'" })).blocked, false);
  assert.equal(previewFrameBlocked(headers({ "content-security-policy": "default-src 'self'" })).blocked, false);
});

test("komunikaty z ramki: tylko znane typy, wartości w granicach", () => {
  assert.deepEqual(previewFrameMessage({ danacoPrzegladarka: 1, typ: "przewin", ulamek: 0.5 }), { type: "scroll", fraction: 0.5 });
  assert.equal(previewFrameMessage({ danacoPrzegladarka: 1, typ: "przewin", ulamek: 7 }).fraction, 1);
  assert.equal(previewFrameMessage({ danacoPrzegladarka: 1, typ: "przewin", ulamek: "x" }), null);
  assert.deepEqual(previewFrameMessage({ danacoPrzegladarka: 1, typ: "gotowy", adres: "/a/b?x=1", tytul: "T" }), { type: "ready", path: "/a/b?x=1", title: "T" });
  assert.equal(previewFrameMessage({ danacoPrzegladarka: 1, typ: "gotowy", adres: "//obcy.example.org/", tytul: 5 }).path, "//obcy.example.org/");
  assert.equal(previewFrameMessage({ danacoPrzegladarka: 1, typ: "gotowy", adres: "javascript:1" }).path, null);
  for (const zle of [null, 5, "x", {}, { typ: "przewin", ulamek: 1 }, { danacoPrzegladarka: 2, typ: "przewin", ulamek: 1 }, { danacoPrzegladarka: 1, typ: "inny" }]) assert.equal(previewFrameMessage(zle), null);
});

test("adres po nawigacji w ramce zostaje na tym samym hoście", () => {
  assert.equal(previewUrlWithPath("https://test.danaco-group.pl/a", "/b?x=1"), "https://test.danaco-group.pl/b?x=1");
  assert.equal(previewUrlWithPath("https://test.danaco-group.pl/a", "//obcy.example.org/b"), null);
  assert.equal(previewUrlWithPath("nie adres", "/b"), null);
});

function fakeTransport(responses) {
  const calls = [];
  return { calls, request: (path, o) => { calls.push({ path, method: o.method, body: o.body }); return Promise.resolve(responses[path] || { network: true, timeout: false, status: 404, data: { ok: false, kod: "nie-ma", komunikat: "Nie ma." } }); } };
}

test("klient API: ścieżki, treści żądań i mapowanie błędów", async () => {
  const ok = (data) => ({ network: true, timeout: false, status: 200, data: Object.assign({ ok: true }, data) });
  const t = fakeTransport({
    "/api/przegladarka/cele": ok({ projekty: [] }), "/api/przegladarka/bilet": ok({ bilet: "b", adres_ramki: "/api/przegladarka/ramka/b/" }), "/api/przegladarka/sonda": ok({ kod: 200 }),
    "/api/przegladarka/zrzut": { network: true, timeout: false, status: 409, data: { ok: false, kod: "cel-niedozwolony", komunikat: "x" } },
  });
  const client = previewApiClient(t);
  assert.deepEqual(await client.targets(), { ok: true, data: { ok: true, projekty: [] } });
  assert.equal((await client.ticket("https://a.example.pl/")).data.bilet, "b");
  assert.equal((await client.probe("https://a.example.pl/")).data.kod, 200);
  const shot = await client.screenshot("https://a.example.pl/", 400);
  assert.equal(shot.ok, false);
  assert.equal(shot.error.code, "cel-niedozwolony");
  assert.match(shot.error.text, /lista adresów Danaco|liście adresów Danaco/);
  assert.deepEqual(t.calls.map((c) => [c.method, c.path, c.body]), [
    ["GET", "/api/przegladarka/cele", undefined], ["POST", "/api/przegladarka/bilet", { adres: "https://a.example.pl/" }], ["POST", "/api/przegladarka/sonda", { adres: "https://a.example.pl/" }],
    ["POST", "/api/przegladarka/zrzut", { adres: "https://a.example.pl/", szerokosc: 400 }],
  ]);
});

test("błędy: sieć, limit czasu, kody usługi i nieznana odpowiedź", () => {
  assert.equal(previewError(null).code, "network");
  assert.match(previewError({ network: false, timeout: true }).text, /na czas/);
  assert.equal(previewError({ network: true, status: 403, data: { kod: "brak-dostepu" } }).text, "Przeglądarka jest dostępna tylko dla administratora.");
  assert.equal(previewError({ network: true, status: 500, data: { kod: "inny", komunikat: "Własny komunikat." } }).text, "Własny komunikat.");
  assert.equal(previewError({ network: true, status: 404, data: null }).code, "not_found");
  assert.match(previewError({ network: true, status: 502, data: "x" }).text, /HTTP 502/);
});
