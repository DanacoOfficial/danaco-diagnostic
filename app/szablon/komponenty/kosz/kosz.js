import { bajty, ilosc, ms, odniesienie, wiek } from "../../wspolne/formatowanie.js";
import { adresPomocy, adresPulpitu } from "../../wspolne/trasy.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { obszarZPakietuLubBrak } from "../alarmy/area-load.js";

/* ---------- Kosz: ocena kafla i ładowanie widoku z pakietu „obszary” (README); widok (`trash-view.js`) leży w pakiecie, a „Brak strony” zostaje w programie głównym ---------- */
export function ocenaObszaruKosz(ctx) {
  const k = ctx.st.kosz;
  if (!k || typeof k !== "object" || k.dostepne === false) return { poziom: "neutralna", fakt: "Brak danych o koszu" };
  const za = ms(k.nastepne_czyszczenie);
  return { poziom: "info", fakt: (bajty(k.rozmiar_b) || "—") + (Number.isFinite(k.wpisy) ? ", " + ilosc(k.wpisy, "pozycja", "pozycje", "pozycji") : "") + (za !== null && za > odniesienie() ? ", czyszczenie za " + wiek((za - odniesienie()) / 1000) : "") };
}

export function trescKosz(ctx) { return obszarZPakietuLubBrak(ctx, "trashAreaContent", "Kosz", "kosz", "Kosz jest dostępny, gdy strona ma połączenie z usługą diagnostyki."); }

export function widokBrak(t, zdanie) {
  return {
    tytul: "Nie ma takiej strony", kicker: "Błąd adresu", h1: "Nie ma takiej strony",
    lead: zdanie || "Adres nie prowadzi do żadnej strony tego pulpitu. Mógł się zmienić albo zawierać literówkę.",
    akcjePasma: [linkStrzalka("Pulpit", adresPulpitu()), linkStrzalka("Pomoc", adresPomocy())],
    tresc: [],
  };
}
