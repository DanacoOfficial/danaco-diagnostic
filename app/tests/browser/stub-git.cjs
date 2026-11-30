// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Strona „Git” w serwerze próbnym API: odczyty `git-*` (`POST /api/zarzadzanie/odczyt`) oraz akcje `git-*` (`/api/akcje/przygotuj`, `/api/akcje/wykonaj`) są przekazywane
// do serwera próbnego Pythona (`tests/git_test_server.py`), który uruchamia prawdziwy kod usługi na tymczasowych repozytoriach. Adres serwera Pythona podaje zmienna
// DANACO_GIT_SERWER; bez niej moduł niczego nie obsługuje. Tokeny akcji wydaje serwer Pythona; moduł pamięta tylko, które z nich do niego należą.
const tokeny = new Set();

function przekaz(sciezka, cialo) {
  return fetch(process.env.DANACO_GIT_SERWER + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cialo) })
    .then(async (odp) => ({ kod: odp.status, dane: await odp.json() }));
}

function obsluz(zadanie, wynik, adres, cialo, tresc, pomocnicy) {
  if (!process.env.DANACO_GIT_SERWER || !cialo) return false;
  const { odpowiedz } = pomocnicy;
  let trasa = null;
  if (adres === "/api/zarzadzanie/odczyt" && typeof cialo.odczyt === "string" && cialo.odczyt.startsWith("git-")) trasa = "/odczyt";
  else if (adres === "/api/akcje/przygotuj" && typeof cialo.akcja === "string" && cialo.akcja.startsWith("git-")) trasa = "/przygotuj";
  else if (adres === "/api/akcje/wykonaj" && tokeny.has(cialo.token)) trasa = "/wykonaj";
  if (!trasa) return false;
  przekaz(trasa, cialo).then(({ kod, dane }) => {
    if (trasa === "/przygotuj" && dane.token) tokeny.add(dane.token);
    if (trasa === "/wykonaj") tokeny.delete(cialo.token);
    odpowiedz(zadanie, wynik, kod, dane);
  }).catch((blad) => odpowiedz(zadanie, wynik, 502, { ok: false, kod: "serwer-niedostepny", komunikat: "Serwer próbny Git nie odpowiada: " + blad.message }));
  return true;
}

module.exports = { obsluz };
