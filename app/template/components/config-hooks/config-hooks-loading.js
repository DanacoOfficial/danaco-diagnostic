// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { pakietNaZadanieBlad, pakietNaZadanieGotowy, ponowPakietNaZadanie, zaladujPakietNaZadanie } from "../../common/on-demand-package.js";
import { stanOdczytu } from "../confirm-adapter/confirm-adapter.js";

/* ---------- Karta „Hooki”: ładowanie na żądanie tym samym mechanizmem co Wydania i Koszty (`GET /api/pakiet?nazwa=hooki`, common/on-demand-package.js).
   Kod karty (config-hooks.js, config-hooks-data.js) nie jest częścią strony głównej; strona pobiera go przy pierwszym wejściu na kartę; stan ładowania i błędu rysuje `resource-state`. ---------- */
export function hooksCardContent(raport) {
  const api = pakietNaZadanieGotowy("hooki");
  if (api) return api.hooksContent(raport);
  zaladujPakietNaZadanie("hooki");
  const blad = pakietNaZadanieBlad("hooki");
  return [stanOdczytu({ dane: null, blad: blad || null, trwa: !blad, pobrano: 0 }, () => ponowPakietNaZadanie("hooki"), "kartę Hooki", "hooks-pakiet")];
}
