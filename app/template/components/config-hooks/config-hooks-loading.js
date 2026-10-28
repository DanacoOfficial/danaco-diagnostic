import { h } from "../../common/dom-tree.js";
import { bladPobierania, ladowanie } from "../../common/elements-config.js";
import { pakietNaZadanieBlad, pakietNaZadanieGotowy, ponowPakietNaZadanie, zaladujPakietNaZadanie } from "../../common/on-demand-package.js";

/* ---------- Karta „Hooki”: ładowanie na żądanie tym samym mechanizmem co Wydania i Koszty (`GET /api/pakiet?nazwa=hooki`, common/on-demand-package.js).
   Kod karty (config-hooks.js, config-hooks-data.js) nie jest częścią strony głównej; strona pobiera go przy pierwszym wejściu na kartę. ---------- */
export function hooksCardContent(raport) {
  const api = pakietNaZadanieGotowy("hooki");
  if (api) return api.hooksContent(raport);
  zaladujPakietNaZadanie("hooki");
  const blad = pakietNaZadanieBlad("hooki");
  if (blad) return [bladPobierania("Nie udało się wczytać karty Hooki: " + blad, () => ponowPakietNaZadanie("hooki"), "hooks|pakiet-blad")];
  return [h("div", { klucz: "hooks|pakiet" }, ladowanie("Wczytuję kartę Hooki…", "hooks|pakiet-ladowanie"))];
}
