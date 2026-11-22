// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Mock odczytów i czynności strony „Sesje” w serwerze próbnym (stub-api.cjs): odczyty `sesje-dodatki` i `sesje-kroki` (POST /api/zarzadzanie/odczyt) oraz zatrzymanie podagenta (`stop-order`).
// Odpowiedzi czyta z pliku `sessions-api.json` obok stanu (zapisuje go test z wyniku prawdziwego kodu usługi: `sessions_browser_data.py`); odczyt listy sesji i czynności na sesjach obsługuje `stub-sessions.cjs`.
// Warianty w scenariusz.sesje: "ok", "dodatki-server" (odczyt dodatków serwera danaco-server kończy się błędem starszej wersji programu), "dodatki-wszystkie" (błąd na obu serwerach),
// "koszty-brak" (nexus bez agregacji kosztów), "koszty-stare" (nexus z nieaktualnymi kosztami), "kroki-blad" (odczyt kroków kończy się błędem), "pusto" (żadnych podagentów).
// Zatrzymany podagent zmienia stan w kolejnych odczytach do następnego /_scenariusz.
const fs = require("fs");
const path = require("path");

let dane = null;
let wczytano = false;
const zatrzymani = new Map();
const tokeny = new Map();
let numer = 0;

function wczytaj(katalog) {
  if (!wczytano) {
    wczytano = true;
    const plik = path.join(katalog, "sessions-api.json");
    dane = fs.existsSync(plik) ? JSON.parse(fs.readFileSync(plik, "utf8")) : null;
  }
  return dane;
}

function zeruj() {
  wczytano = false;
  dane = null;
  zatrzymani.clear();
  tokeny.clear();
}

function dodatki(d, serwer, nazwa) {
  const kopia = JSON.parse(JSON.stringify(d.dodatki[serwer]));
  if (nazwa === "pusto") kopia.agents = [];
  if (nazwa === "koszty-brak" && serwer === "danaco-nexus") kopia.costs = { available: false, updated: null, stale: true, models: [], sessions: {} };
  if (nazwa === "koszty-stare" && serwer === "danaco-nexus") { kopia.costs.stale = true; kopia.costs.updated = "2026-10-20T08:00:00Z"; }
  for (const a of kopia.agents) {
    if (zatrzymani.has(serwer + "|" + a.id)) Object.assign(a, { state: "zatrzymany", state_label: "Zatrzymany", ended: new Date().toISOString().replace(/\.\d+Z$/, "Z") });
  }
  return kopia;
}

function odczyt(d, l, cialo, scenariusz) {
  const nazwa = scenariusz.sesje || "ok";
  const serwer = cialo.serwer;
  if (!d.dodatki[serwer]) return [400, { ok: false, kod: "serwer-nieznany", komunikat: "Serwera " + serwer + " nie ma na liście." }];
  if (cialo.odczyt === "sesje-dodatki") {
    if (nazwa === "dodatki-wszystkie" || (nazwa === "dodatki-server" && serwer === "danaco-server")) return [400, { ok: false, kod: "zle-zadanie", komunikat: "Nieznany odczyt." }];
    return [200, Object.assign({ ok: true }, dodatki(d, serwer, nazwa))];
  }
  if (nazwa === "kroki-blad") return [409, { ok: false, kod: "nie-ma", komunikat: "Ta sesja nie ma zapisanego przebiegu rozmowy." }];
  const p = cialo.parametry || {};
  const wpis = (d.kroki[serwer] || {})[p.session ? "session|" + p.session : "agent|" + p.agent];
  if (!wpis) return [409, { ok: false, kod: "nie-ma", komunikat: "Ta sesja nie ma zapisanego przebiegu rozmowy." }];
  return [200, Object.assign({ ok: true }, wpis)];
}

function przygotowanie(d, cialo, scenariusz) {
  const opis = ((d.przygotowania[cialo.serwer] || {})[cialo.cel && cialo.cel.agent]);
  if (!opis || zatrzymani.has(cialo.serwer + "|" + cialo.cel.agent)) return [409, { ok: false, kod: "cel-zmienil-sie", komunikat: "Nikt w tym zleceniu już nie pracuje." }];
  const token = "sesje-zlecenia-token-" + (++numer);
  tokeny.set(token, { serwer: cialo.serwer, agent: cialo.cel.agent });
  return [200, Object.assign({ ok: true, token, wygasa_s: scenariusz.wygasa_s }, opis)];
}

function obsluz(zadanie, wynik, adres, cialo, tresc, pomocnicy) {
  const d = wczytaj(pomocnicy.katalog);
  if (!d || !cialo) return false;
  const { odpowiedz, licznik, scenariusz } = pomocnicy;
  licznik.sesje = licznik.sesje || { odczyty: [], przygotowania: [], zatrzymania: [] };
  const l = licznik.sesje;
  let odp = null;
  if (adres === "/api/zarzadzanie/odczyt" && ["sesje-dodatki", "sesje-kroki"].includes(cialo.odczyt)) {
    l.odczyty.push({ odczyt: cialo.odczyt, serwer: cialo.serwer, parametry: cialo.parametry || {} });
    odp = odczyt(d, l, cialo, scenariusz);
  } else if (adres === "/api/akcje/przygotuj" && cialo.akcja === "stop-order") {
    l.przygotowania.push({ serwer: cialo.serwer, cel: cialo.cel });
    odp = przygotowanie(d, cialo, scenariusz);
  } else if (adres === "/api/akcje/wykonaj" && tokeny.has(cialo.token)) {
    const wpis = tokeny.get(cialo.token);
    tokeny.delete(cialo.token);
    l.zatrzymania.push(wpis);
    zatrzymani.set(wpis.serwer + "|" + wpis.agent, true);
    odp = [200, { ok: true, komunikat: "Zatrzymano agentów: 1 z 1.", szczegoly: { wyniki: [{ agent: wpis.agent, ok: true }], czas_s: 0.1 } }];
  }
  if (!odp) return false;
  odpowiedz(zadanie, wynik, odp[0], odp[1]);
  return true;
}

module.exports = { obsluz, zeruj };
