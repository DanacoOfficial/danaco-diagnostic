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
