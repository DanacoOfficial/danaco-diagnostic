import { h } from "../../wspolne/drzewo-dom.js";
import { bladPobierania, ladowanie } from "../../wspolne/elementy-config.js";
import { pakietNaZadanieBlad, pakietNaZadanieGotowy, ponowPakietNaZadanie, zaladujPakietNaZadanie } from "../../wspolne/pakiet-na-zadanie.js";

/* ---------- Karta „Hooki”: ładowanie na żądanie tym samym mechanizmem co Wydania i Koszty (`GET /api/pakiet?nazwa=hooki`, wspolne/pakiet-na-zadanie.js).
   Kod karty (config-hooks.js, config-hooks-data.js) nie jest częścią strony głównej; strona pobiera go przy pierwszym wejściu na kartę. ---------- */
export function trescKartyRegul(raport) {
  const api = pakietNaZadanieGotowy("hooki");
  if (api) return api.trescRegul(raport);
  zaladujPakietNaZadanie("hooki");
  const blad = pakietNaZadanieBlad("hooki");
  if (blad) return [bladPobierania("Nie udało się wczytać karty Hooki: " + blad, () => ponowPakietNaZadanie("hooki"), "hooki|pakiet-blad")];
  return [h("div", { klucz: "hooki|pakiet" }, ladowanie("Wczytuję kartę Hooki…", "hooki|pakiet-ladowanie"))];
}

/* Dawna nazwa, z której korzysta zakladka-config.js (pakiet W07); po zmianie jej importu na trescKartyRegul ten wiersz można usunąć. */
export function hooksCardContent(raport) {
  return trescKartyRegul(raport);
}
