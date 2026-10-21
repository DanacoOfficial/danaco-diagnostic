import { pakietNaZadanieBlad, pakietNaZadanieGotowy, ponowPakietNaZadanie, zaladujPakietNaZadanie } from "../../wspolne/pakiet-na-zadanie.js";
import { stanOdczytu } from "../config-podglad-zasobu/config-podglad-zasobu.js";

/* ---------- Karta „Hooki”: ładowanie na żądanie tym samym mechanizmem co Wydania i Koszty (`GET /api/pakiet?nazwa=hooki`, wspolne/pakiet-na-zadanie.js).
   Kod karty (config-hooks.js, config-hooks-data.js) nie jest częścią strony głównej; strona pobiera go przy pierwszym wejściu na kartę; stan ładowania i błędu rysuje `resource-state`. ---------- */
export function hooksCardContent(raport) {
  const api = pakietNaZadanieGotowy("hooki");
  if (api) return api.hooksContent(raport);
  zaladujPakietNaZadanie("hooki");
  const blad = pakietNaZadanieBlad("hooki");
  return [stanOdczytu({ dane: null, blad: blad || null, trwa: !blad, pobrano: 0 }, () => ponowPakietNaZadanie("hooki"), "kartę Hooki", "hooks-pakiet")];
}
