// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Platformy i usługi firmy w serwerze próbnym API: GET /api/platforms/list, /api/platforms/detail?id=… i /api/platforms/services.
// Odpowiedzi pochodzą z plików platforms-list.json, platforms-services.json i platforms-detail-<id>.json obok stanu, zapisanych przez test z prawdziwego kodu
// zaplecza (tests/platforms_helpers.py: `odpowiedzi`); bez plików moduł niczego nie obsługuje. Warianty (scenariusz.platforms): "blad" (503 stan-niegotowy),
// "wygasla" (401 sesja-wygasla), "pusta" (lista bez platform), "wolna" (odpowiedź po 1,5 s). Licznik: licznik.platforms = { list, details: [id…], services }.
const fs = require("fs");
const path = require("path");

const cache = new Map();

function load(katalog, nazwa) {
  const plik = path.join(katalog, nazwa);
  if (!cache.has(plik)) cache.set(plik, fs.existsSync(plik) ? JSON.parse(fs.readFileSync(plik, "utf8")) : null);
  return cache.get(plik);
}

function obsluz(zadanie, wynik, adres, cialo, tresc, pomocnicy) {
  const { odpowiedz, licznik, scenariusz, katalog } = pomocnicy;
  if (!adres.startsWith("/api/platforms/") || zadanie.method !== "GET") return false;
  const list = load(katalog, "platforms-list.json");
  if (!list) return false;
  licznik.platforms = licznik.platforms || { list: 0, details: [], services: 0 };
  const counter = licznik.platforms;
  const send = (status, data) => {
    if (scenariusz.platforms === "wolna") setTimeout(() => odpowiedz(zadanie, wynik, status, data), 1500);
    else odpowiedz(zadanie, wynik, status, data);
    return true;
  };
  if (scenariusz.platforms === "wygasla") return send(401, { ok: false, kod: "sesja-wygasla", komunikat: "Zaloguj się, żeby zobaczyć stan serwerów." });
  if (scenariusz.platforms === "blad") return send(503, { ok: false, kod: "stan-niegotowy", komunikat: "Usługa dopiero zbiera pierwszy stan. Spróbuj za kilka sekund." });
  if (adres === "/api/platforms/list") {
    counter.list += 1;
    return send(200, scenariusz.platforms === "pusta" ? Object.assign({}, list, { platformy: [], nieprzypisane: { hosty: [], uslugi: [], kontenery: [] } }) : list);
  }
  if (adres === "/api/platforms/services") {
    counter.services += 1;
    return send(200, load(katalog, "platforms-services.json"));
  }
  if (adres === "/api/platforms/detail") {
    const id = new URLSearchParams(zadanie.url.includes("?") ? zadanie.url.split("?")[1] : "").get("id") || "";
    counter.details.push(id);
    const details = /^[a-z0-9-]{1,60}$/.test(id) ? load(katalog, "platforms-detail-" + id + ".json") : null;
    return send(details ? 200 : 404, details || { ok: false, kod: "nie-ma", komunikat: "Nie ma takiej platformy." });
  }
  return false;
}

module.exports = { obsluz };
