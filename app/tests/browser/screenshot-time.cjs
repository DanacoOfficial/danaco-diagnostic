// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Stały czas procesu serwera próbnego dla narzędzia zrzutów ekranu: ładowany przez `node --require`, tak że stub-api.cjs
// liczy terminy wpisów kosza, wizyt i tokenów od tej samej chwili co strona w przeglądarce.
const czas = Date.parse(process.env.DANACO_CZAS_STALY);
const PrawdziwaData = Date;
class StalaData extends PrawdziwaData {
  constructor(...argumenty) {
    if (argumenty.length === 0) super(czas);
    else super(...argumenty);
  }
  static now() { return czas; }
}
globalThis.Date = StalaData;
