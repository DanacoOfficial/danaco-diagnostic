// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Historia logowań w serwerze próbnym API: odczyt „logowania” (POST /api/zarzadzanie/odczyt) liczony prawdziwym kodem usługi na wycinkach dziennika
// (tests/data/login-history) przez `python3 -m testy.login_history_browser_data`; odpowiedzi są pamiętane dla pary serwer + parametry.
// Warianty: scenariusz.logowania = "blad" (odczyt kończy się błędem 502) albo "wolne" (odpowiedź po 1,5 s).
// Licznik: licznik.logowania.odczyty (ciała żądań, w kolejności).
const { execFileSync } = require("child_process");
const path = require("path");

const APLIKACJA = path.join(__dirname, "..", "..");
const ZAPAMIETANE = new Map();

function policz(serwer, parametry) {
  const klucz = serwer + "|" + JSON.stringify(parametry || {});
  if (!ZAPAMIETANE.has(klucz)) {
    const wyjscie = execFileSync("python3", ["-B", "-m", "tests.login_history_browser_data"], {
      cwd: APLIKACJA, env: Object.assign({}, process.env, { PYTHONPATH: APLIKACJA }), input: JSON.stringify({ serwer, parametry: parametry || {} }), encoding: "utf8", maxBuffer: 16 * 1024 * 1024,
    });
    ZAPAMIETANE.set(klucz, JSON.parse(wyjscie));
  }
  return ZAPAMIETANE.get(klucz);
}

function obsluz(zadanie, wynik, adres, cialo, tresc, pomocnicy) {
  if (adres !== "/api/zarzadzanie/odczyt" || !cialo || cialo.odczyt !== "logowania") return false;
  const { odpowiedz, licznik, scenariusz } = pomocnicy;
  licznik.logowania = licznik.logowania || { odczyty: [] };
  licznik.logowania.odczyty.push(cialo);
  const wyslij = () => {
    if (scenariusz.logowania === "blad") return odpowiedz(zadanie, wynik, 502, { ok: false, kod: "serwer-niedostepny", komunikat: "Nie udało się połączyć z serwerem " + cialo.serwer + " przez SSH." });
    const odp = policz(cialo.serwer, cialo.parametry);
    return odpowiedz(zadanie, wynik, odp.ok ? 200 : 400, odp);
  };
  if (scenariusz.logowania === "wolne") setTimeout(wyslij, 1500); else wyslij();
  return true;
}

module.exports = { obsluz };
