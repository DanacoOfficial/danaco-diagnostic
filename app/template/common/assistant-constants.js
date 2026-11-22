// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* Rozmowa głosowa jak w Nexusie (VoiceMode.tsx): ramka 40 ms, początek mowy po 200 ms, przerywanie głosem po 180 ms, wypełniacz po 4,5 s. Koniec wypowiedzi
   domyślnie po 1,4 s ciszy (0,7 s urywało zdania); próg mowy i czas ciszy zmienia okno ustawień asystenta (ustawieniaAsystentaMikrofon). */
export const ASYST_GLOS = {
  klatkaMs: 40, startMowyMs: 200, koniecCiszyMs: 1400, minMowyMs: 350, maksNagraniaMs: 60000, restartBezMowyMs: 20000,
  przerwanieMs: 180, wypelniaczPoMs: 4500, progPoczatkowy: 0.01, maksProg: 0.02, podpowiedzMikrofonuMs: 5000, maksOczekiwaniaMs: 900000, maksZnakowZadania: 1000, wyprzedzenie: 2, minProg: 0.018, minProgPrzerwania: 0.05, bitrate: 24000, ruchPx: 6,
};
