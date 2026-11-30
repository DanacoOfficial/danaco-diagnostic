// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Trasy `/api/preview-browser/*` w serwerze próbnym (stub-api.cjs): bez zmiennej DANACO_PREVIEW_HARNESS (host:port) nic nie obsługują; ze zmienną przekazują żądania
// 1:1 do prawdziwych tras usługi w `preview_browser_test_server.py` (proxy, bilety, sonda, zrzut), a odpowiedzi odsyłają bez zmian (także binarne i nagłówki).
// Warianty w scenariusz.preview_browser: "unavailable" (503 serwer-niedostepny), "session" (401 sesja-wygasla), "slow" (lista celów po 1,5 s).
const http = require("http");

function obsluz(zadanie, wynik, adres, cialo, tresc, ctx) {
  if (!adres.startsWith("/api/preview-browser/")) return false;
  const cel = process.env.DANACO_PREVIEW_HARNESS;
  const variant = ctx.scenariusz && ctx.scenariusz.preview_browser;
  if (!cel) return false;
  const reply = (status, dane) => ctx.odpowiedz(zadanie, wynik, status, dane);
  if (variant === "unavailable") { reply(503, { ok: false, kod: "serwer-niedostepny", komunikat: "Przeglądarka jest chwilowo niedostępna." }); return true; }
  if (variant === "session") { reply(401, { ok: false, kod: "sesja-wygasla", komunikat: "Zaloguj się." }); return true; }
  const forward = () => {
    const [host, port] = cel.split(":");
    const headers = { Accept: zadanie.headers.accept || "*/*", "Accept-Language": zadanie.headers["accept-language"] || "pl", Origin: zadanie.headers.origin || "null" };
    if (tresc) Object.assign(headers, { "Content-Type": zadanie.headers["content-type"] || "application/json", "Content-Length": Buffer.byteLength(tresc) });
    const local = http.request({ host, port: Number(port), path: zadanie.url, method: zadanie.method, headers }, (answer) => {
      wynik.writeHead(answer.statusCode, answer.headers);
      answer.pipe(wynik);
    });
    local.on("error", () => reply(502, { ok: false, kod: "serwer-niedostepny", komunikat: "Serwer próbny przeglądarki nie odpowiada." }));
    local.end(tresc || undefined);
  };
  if (variant === "slow" && adres === "/api/preview-browser/targets") setTimeout(forward, 1500);
  else forward();
  return true;
}

module.exports = { obsluz };
